import sqlite3
import tempfile
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path

from game_ai.market import inventory
from game_ai.trade import SCHEMA, Trading
from game_ai.trade_sqlite import SQLiteShop


def request(op, **args):
    return dict(schema=SCHEMA, op=op, **args)


OFFER = request("offer", npc="shop", item="fruit", side="buy")
BUY = dict(OFFER, op="commit", quantity=1, currency="coin", revision="v1",
           unit_price=7, order="abc")
BAG = request("inventory", item="fruit", currency="coin")
CHECK = request("receipt", order="abc")


class TradingTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "demo.db"
        self.shop = SQLiteShop(self.path)
        self.a, self.b = [Trading("town", p, self.shop) for p in ("a", "b")]
        self.sql("""
            INSERT INTO wallet VALUES ('town','a','coin',20),('town','b','coin',20);
            INSERT INTO bag VALUES ('town','a','fruit',0,2),('town','b','fruit',0,2);
            INSERT INTO shop VALUES ('town','shop','fruit','coin','v1',7,4,1);
        """)

    def sql(self, script):
        with closing(sqlite3.connect(self.path)) as db:
            db.executescript(script)

    def test_last_item(self):
        with ThreadPoolExecutor(2) as pool:
            results = list(pool.map(lambda session: session.commit(BUY), [self.a, self.b]))
        self.assertCountEqual([r["status"] for r in results], ["committed", "rejected"])
        self.assertIn("sold_out", [r.get("reason") for r in results])
        self.assertEqual(self.a.read(OFFER)["stock"], 0)
        self.assertEqual(sum(s.read(BAG)["owned"] for s in (self.a, self.b)), 1)
        self.assertEqual(sum(s.read(BAG)["balance"] for s in (self.a, self.b)), 33)

    def test_lost_response(self):
        def lost(*args):
            self.shop(*args)
            raise TimeoutError()

        with self.assertRaises(TimeoutError):
            Trading("town", "a", lost).commit(BUY)
        reopened = Trading("town", "a", SQLiteShop(self.path))
        self.assertEqual(reopened.read(CHECK)["total"], 7)
        self.assertEqual(reopened.read(CHECK), reopened.commit(BUY))
        self.assertEqual(reopened.read(BAG)["balance"], 13)
        self.assertEqual(self.b.read(CHECK)["status"], "unknown")
        self.assertEqual(Trading("elsewhere", "a", self.shop).read(CHECK)["status"], "unknown")
        self.assertEqual(self.a.commit(dict(BUY, quantity=2))["status"], "conflict")

    def test_atomic_rollback(self):
        self.sql("""CREATE TRIGGER fail BEFORE INSERT ON receipt
                    BEGIN SELECT RAISE(ABORT,'outage'); END;""")
        with self.assertRaises(OSError):
            self.a.commit(BUY)
        self.assertEqual(self.a.read(CHECK)["status"], "unknown")
        self.assertEqual(self.a.read(BAG)["balance"], 20)
        self.assertEqual(self.a.read(BAG)["owned"], 0)
        self.assertEqual(self.a.read(OFFER)["stock"], 1)

    def test_sell(self):
        sell = dict(BUY, side="sell", unit_price=4, order="sell")
        self.assertEqual(self.a.commit(sell)["reason"], "missing_item")
        self.a.commit(BUY)
        self.assertEqual(self.a.commit(sell)["reason"], "missing_item")
        self.assertEqual(self.a.commit(dict(sell, order="next"))["balance"], 17)
        self.assertEqual(self.a.read(OFFER)["stock"], 1)

    def test_limits(self):
        self.sql("UPDATE shop SET stock=10")
        self.assertEqual(self.a.commit(dict(BUY, quantity=3))["reason"], "full")
        self.sql("UPDATE wallet SET balance=1")
        self.assertEqual(self.b.commit(BUY)["reason"], "funds")
        for key, value in (("currency", "other"), ("revision", "v0"), ("unit_price", 0)):
            order = dict(BUY, order=key)
            order[key] = value
            self.assertEqual(self.a.commit(order)["reason"], "offer_changed")

    def test_read_boundary(self):
        with self.assertRaises(ValueError):
            self.a.read(BUY)
        for changes in (dict(player="b"), dict(quantity=True), dict(quantity=-2),
                        dict(quantity=2**63), dict(unit_price=1.1), dict(order=""),
                        dict(schema="bad"), dict(side="gift")):
            with self.assertRaises(ValueError):
                self.a.commit(dict(BUY, **changes))

    def test_native_callback(self):
        row = dict(OFFER, currency="token", unit_price=8, stock=0, revision="2",
                   updated_at=int(time.time()), status="ok")

        def native(world, player, req):
            self.assertEqual((world, player, req), ("town", "a", OFFER))
            return row

        session = Trading("town", "a", native)
        sources = session.sources("token")
        self.assertEqual(sources["quote"]("shop", "fruit", 1), 8)
        self.assertEqual(inventory(sources["inventory"], "shop", "fruit"), (0, "inventory"))
        self.assertIsNone(session.sources("coin")["quote"]("shop", "fruit", 1))
        row["updated_at"] -= 61
        self.assertIsNone(sources["quote"]("shop", "fruit", 1))
        self.assertIsNone(inventory(sources["inventory"], "shop", "fruit")[0])

