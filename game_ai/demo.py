"""Two small hosts using the same AI. Run from the checkout with python -m game_ai.demo."""

from dataclasses import replace
from threading import Lock

from . import Actor, Brain, Dialogue, Option, Persona
from .systems import Objective, market, objectives


class Orchard:
    def __init__(self):
        self.actor = Actor(
            "orchard",
            "helper",
            "companion",
            0,
            owner="keeper",
            zone="shed",
            issuer="keeper",
            command="route/pears",
        )
        self.count = 0
        self.done = False
        self.lock = Lock()

    def observe(self, world, actor):
        a = self.actor
        tasks = [
            Objective("pears", "grove", 2, self.count, claimed=self.done, farming=True)
        ]
        ops = list(objectives(a, tasks, [], {"shed": ["grove"]}))
        ops.append(Option("return", "follow", "keeper"))
        return a, ops

    def apply_if_current(self, world, actor, revision, op):
        with self.lock:
            a, ops = self.observe(world, actor)
            if (a.world, a.id, a.revision) != (world, actor, revision) or op not in ops:
                return False
            if op.kind == "travel":
                a = replace(a, zone=op.target)
            elif op.kind == "farm":
                self.count += 1
            elif op.kind == "quest_turnin":
                self.done = True
            elif op.kind == "follow":
                a = replace(a, zone="shed")
            else:
                return False
            self.actor = replace(a, revision=revision + 1, command="")
            return True


class Station:
    def __init__(self):
        self.actor = Actor("station", "trader", "merchant", 0, coins=10)
        self.stock = 0
        self.lock = Lock()
        self.now = 0

    def observe(self, world, actor):
        offers = market(
            {"filter": self.stock},
            {"filter": 1},
            [("o1", "filter", "buy", 7, 60)],
            self.actor.coins,
        )
        return self.actor, [x for x in offers if self.now < x.expires]

    def apply_if_current(self, world, actor, revision, op):
        with self.lock:
            a, ops = self.observe(world, actor)
            if (
                (a.world, a.id, a.revision) != (world, actor, revision)
                or op not in ops
                or op.kind != "trade_buy"
            ):
                return False
            self.stock += 1
            self.actor = replace(a, revision=revision + 1, coins=a.coins - op.cost)
            return True


def run(game, show=None):
    """Plan and commit up to five steps. show(line) receives a readable trace."""
    brain = Brain(game)
    trace = []
    for now in range(5):
        a = game.actor
        offer = brain.plan(a.world, a.id, now)
        if not offer.choices or not brain.commit(offer, now):
            break
        pick = offer.choices[0]
        trace.append(pick.kind)
        if show:
            show(f"  t={now}  {pick.kind:<13} {pick.target}  (revision {offer.revision})")
    return trace


def main():
    orchard, station = Orchard(), Station()
    print("[orchard] companion 'helper', owner asked: route/pears")
    run(orchard, print)
    print(f"  -> pears {orchard.count}/2, quest done={orchard.done}, back at {orchard.actor.zone}")
    print("[station] merchant 'trader', 10 coins")
    run(station, print)
    print(f"  -> filters {station.stock}, coins {station.actor.coins}")
    chat = Dialogue()
    pilot = Persona(
        "pilot", "Speak briefly about the weather.", ("Look at those clouds!",)
    )
    opening = chat.greet("station", "guest", pilot, 0)
    turn = chat.begin(
        "station",
        "guest",
        pilot,
        "dock",
        "Departure?",
        1,
        opening=opening,
        facts={"Departure?": "Dock closes at sunset."},
    )
    print("[dialogue] pilot")
    print("  pilot: " + opening)
    print("  guest: Departure?")
    print("  pilot: " + chat.finish(turn, None, 2) + "   (verified fact, no model call)")
    chat.close()


if __name__ == "__main__":
    main()
