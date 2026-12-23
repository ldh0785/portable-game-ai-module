"""Reference game ledger. Use a dedicated file, never an existing game's DB."""
from contextlib import closing
import json
import sqlite3
import time

from .trade import LIMIT, SCHEMA, validate

_TABLES = """
CREATE TABLE IF NOT EXISTS wallet(
 world TEXT, player TEXT, currency TEXT, balance INTEGER NOT NULL CHECK(balance>=0),
 PRIMARY KEY(world,player,currency));
CREATE TABLE IF NOT EXISTS bag(
 world TEXT, player TEXT, item TEXT, owned INTEGER NOT NULL CHECK(owned>=0),
 capacity INTEGER NOT NULL CHECK(owned<=capacity), PRIMARY KEY(world,player,item));
CREATE TABLE IF NOT EXISTS shop(
 world TEXT, npc TEXT, item TEXT, currency TEXT NOT NULL, revision TEXT NOT NULL,
 buy INTEGER NOT NULL CHECK(buy>=0), sell INTEGER NOT NULL CHECK(sell>=0),
 stock INTEGER NOT NULL CHECK(stock>=0), PRIMARY KEY(world,npc,item));
CREATE TABLE IF NOT EXISTS receipt(
 world TEXT, player TEXT, token TEXT, intent TEXT NOT NULL, result TEXT NOT NULL,
 PRIMARY KEY(world,player,token));
"""


class SQLiteShop:
    """Per-item capacity, infinite merchant funds, one atomic writer per file."""

    def __init__(self, path):
        if not path or str(path) == ":memory:":
            raise ValueError("use a dedicated database file")
        self.path = path
        with closing(sqlite3.connect(path)) as db:
            db.executescript(_TABLES)

    def __call__(self, world, player, request):
        req = validate(request)
        try:
            with closing(sqlite3.connect(self.path)) as db, db:
                db.row_factory = sqlite3.Row
                db.execute("BEGIN IMMEDIATE" if req["op"] == "commit" else "BEGIN")
                return self._handle(db, (world, player), req)
        except sqlite3.Error as error:
            raise OSError("trade database unavailable") from error

    def _handle(self, db, owner, req):
        op = req["op"]
        if op == "inventory":
            wallet, bag = self._accounts(db, owner, req)
            if not wallet or not bag:
                return dict(schema=SCHEMA, status="unavailable")
            return dict(req, status="ok", owned=bag["owned"], capacity=bag["capacity"],
                        balance=wallet["balance"])
        if op == "offer":
            shop = self._shop(db, owner, req)
            if not shop:
                return dict(schema=SCHEMA, status="unavailable")
            return dict(req, status="ok", currency=shop["currency"], revision=shop["revision"],
                        stock=shop["stock"], unit_price=shop[req["side"]], updated_at=int(time.time()))

        key = (*owner, req["order"])
        intent = json.dumps(req, sort_keys=True)
        old = db.execute("SELECT intent,result FROM receipt WHERE world=? AND player=? AND token=?",
                         key).fetchone()
        if old and (op == "receipt" or old["intent"] == intent):
            return json.loads(old["result"])
        result = dict(schema=SCHEMA, order=req["order"])
        if old or op == "receipt":
            return dict(result, status="conflict" if old else "unknown")

        result.update(self._exchange(db, owner, req))
        db.execute("INSERT INTO receipt VALUES(?,?,?,?,?)", (*key, intent, json.dumps(result)))
        return result

    @staticmethod
    def _accounts(db, owner, req):
        wallet = db.execute("SELECT balance FROM wallet WHERE world=? AND player=? AND currency=?",
                            (*owner, req["currency"])).fetchone()
        bag = db.execute("SELECT owned,capacity FROM bag WHERE world=? AND player=? AND item=?",
                         (*owner, req["item"])).fetchone()
        return wallet, bag

    @staticmethod
    def _shop(db, owner, req):
        return db.execute("SELECT * FROM shop WHERE world=? AND npc=? AND item=?",
                          (owner[0], req["npc"], req["item"])).fetchone()

    def _exchange(self, db, owner, req):
        shop = self._shop(db, owner, req)
        if (not shop or shop["currency"] != req["currency"]
                or shop["revision"] != req["revision"] or shop[req["side"]] != req["unit_price"]):
            return dict(status="rejected", reason="offer_changed")
        wallet, bag = self._accounts(db, owner, req)
        if not wallet or not bag:
            return dict(status="rejected", reason="unavailable")

        delta = req["quantity"] if req["side"] == "buy" else -req["quantity"]
        stock = shop["stock"] - delta
        owned = bag["owned"] + delta
        balance = wallet["balance"] - delta * req["unit_price"]
        for failed, reason in (
            (stock < 0, "sold_out"), (owned < 0, "missing_item"),
            (owned > bag["capacity"], "full"), (balance < 0, "funds"),
            (max(balance, stock, owned) > LIMIT, "overflow"),
        ):
            if failed:
                return dict(status="rejected", reason=reason)

        db.execute("UPDATE wallet SET balance=? WHERE world=? AND player=? AND currency=?",
                   (balance, *owner, req["currency"]))
        db.execute("UPDATE bag SET owned=? WHERE world=? AND player=? AND item=?",
                   (owned, *owner, req["item"]))
        db.execute("UPDATE shop SET stock=? WHERE world=? AND npc=? AND item=?",
                   (stock, owner[0], req["npc"], req["item"]))
        return dict(status="committed", total=abs(delta) * req["unit_price"],
                    owned=owned, balance=balance, stock=stock)

