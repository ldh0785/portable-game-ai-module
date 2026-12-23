"""Actions and conditions that only one game has."""
import json
import unittest
from pathlib import Path

from game_ai import behavior
from game_ai.play import act
from game_ai.policy import Actor, Option
from game_ai.project import validate

GAME = dict(actions=dict(shield=dict(name="raise shields", urgent=True), refuel=dict(name="refuel", urgent=False)),
            numbers=dict(fuel=dict(name="fuel", max=100, unit="%")), flags=dict(docked="docked at a station"))


def rule(kind, *when, name=None):
    return dict(id=name or kind, name=kind, kind=kind, enabled=True, cooldown=0, logic="all",
                when=[dict(key=k, op=op, value=v) for k, op, v in when])


def pilot(role="companion"):
    return dict(role=role, critical=30, follow=9, rules=[
        rule("shield", ("danger", "eq", True)), rule("refuel", ("fuel", "le", 20), ("docked", "eq", True)), rule("rest")])


def choose(role="companion", kinds=("rest", "shield", "refuel"), signals=None, **state):
    actor = Actor("w", "p", role, 1, owner="me", issuer="me", **state)
    return behavior.choose(pilot(role), actor, [Option(k, k) for k in kinds], 10, signals=signals or {}, game=GAME)


class GameActionTest(unittest.TestCase):
    def test_own_conditions(self):
        for role in ("companion", "npc", "merchant", "player"):
            with self.subTest(role):
                self.assertEqual(choose(role, signals=dict(fuel=12.5, docked=True)).choice.id, "refuel")
                self.assertEqual(choose(role, signals=dict(fuel=50, docked=True)).choice.id, "rest")
                self.assertEqual(choose(role, signals=dict(fuel=5)).choice.id, "rest")  # not told whether it is docked

    def test_an_emergency_allows_only_what_the_game_marked(self):
        got = choose(danger=True, signals=dict(fuel=5, docked=True))
        self.assertEqual((got.choice.id, got.reason), ("shield", "emergency"))
        self.assertIsNone(choose(danger=True, kinds=("rest", "refuel"), signals=dict(fuel=5, docked=True)).choice)

    def test_an_order_reaches_an_own_action(self):
        got = choose(command="refuel")
        self.assertEqual((got.choice.id, got.reason), ("refuel", "command"))

    def test_unknown_without_the_game_part(self):
        with self.assertRaises(ValueError):
            behavior.validate_profile(pilot())
        for bad in (dict(actions=dict(rest=dict(name="x", urgent=False))), dict(actions={"a b": dict(name="x", urgent=False)}),
                    dict(actions=dict(a=dict(name="x"))), dict(flags=dict(a="")), dict(numbers=dict(a=dict(name="x", max=0, unit=""))),
                    dict(flags=dict(a="x"), numbers=dict(a=dict(name="x", max=1, unit=""))), dict(other={}), dict(flags=dict(raid="x"))):
            with self.subTest(bad), self.assertRaises(ValueError):
                behavior.check_game(bad)
        with self.assertRaises(ValueError):
            choose(signals=dict(fuel=-1))

    def test_a_project_file_and_the_simulator(self):
        doc = json.loads((Path(__file__).parents[1] / "examples/luanti_behavior/village.en.json").read_text(encoding="utf-8"))
        doc.update(game=GAME, behaviors=dict(guard=pilot()))
        validate(doc)
        ask = dict(npc="Rook", state=dict(owner="a"), signals=dict(fuel=3, docked=True), options=[dict(id="refuel", kind="refuel")])
        self.assertEqual(act(doc, ask)["action"], "refuel")
        state = dict(hp=100, level=1, coins=5, near=2, free_slots=1, distance=0, danger=False, enemy=False, shop=False, blocked=False)
        for extra, action in ((dict(fuel=9, docked=True), "refuel"), ({}, "rest")):
            self.assertEqual(behavior.simulate(pilot(), dict(state, **extra), ["rest", "refuel"], 0, {}, GAME)["action"], action)
        with self.assertRaises(ValueError):
            behavior.simulate(pilot(), dict(state, warp=1), ["rest"], 0, {}, GAME)


if __name__ == "__main__":
    unittest.main()
