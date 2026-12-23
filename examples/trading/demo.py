"""Run from the source root with python -m examples.trading.demo."""
from contextlib import closing
from pathlib import Path
import sqlite3
import tempfile

from game_ai.trade import SCHEMA, Trading
from game_ai.trade_sqlite import SQLiteShop


def main():
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "shop.db"
        shop = SQLiteShop(path)
        with closing(sqlite3.connect(path)) as db:
            db.executescript("""
                INSERT INTO shop VALUES ('town','stall','fruit','coin','v1',7,4,2);
                INSERT INTO wallet VALUES ('town','guest','coin',20);
                INSERT INTO bag VALUES ('town','guest','fruit',0,5);
            """)
        session = Trading("town", "guest", shop)
        bag = dict(schema=SCHEMA, op="inventory", item="fruit", currency="coin")
        print(session.read(bag))
        for side in ("buy", "sell"):
            offer = dict(schema=SCHEMA, op="offer", npc="stall", item="fruit", side=side)
            price = session.read(offer)
            if price["status"] != "ok":
                return
            # The demo simulates confirmation. A game waits for its own purchase UI.
            order = dict(offer, op="commit", order="demo-" + side, quantity=1,
                         currency=price["currency"], revision=price["revision"],
                         unit_price=price["unit_price"])
            result = session.commit(order)
            print(result)
            assert session.read(dict(schema=SCHEMA, op="receipt", order=order["order"])) == result
            print(session.read(bag))


if __name__ == "__main__":
    main()

