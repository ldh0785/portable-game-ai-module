import unittest

from game_ai.behavior import choose, simulate, validate_profile
from game_ai.policy import Actor, Option, candidates
from game_ai.project import validate
from tests.sample import sample


def rule(kind, *conditions):
    return dict(id=kind, kind=kind, name=kind, enabled=True, cooldown=0, logic="all",
                when=[dict(key=k, op=op, value=v) for k, op, v in conditions])


def profile(*rules, role="npc"):
    return dict(role=role, critical=25, follow=8, rules=list(rules))


class BehaviorTests(unittest.TestCase):
    def setUp(self):
        self.actor = Actor("world", "one", "npc", 1)
        self.state = dict(hp=100, level=1, coins=5, near=2, free_slots=1, distance=0,
                          danger=False, enemy=False, shop=False, blocked=False)
        self.chat = rule("chat", ("near", "le", 4))
        self.p = profile(self.chat, rule("rest"))

    def test_opt_in_and_host_capabilities(self):
        chat = Option("hi", "chat")
        self.assertFalse(candidates(self.actor, [chat], 0))
        self.assertIs(choose(self.p, self.actor, [chat], 0, signals=self.state).choice, chat)
        for o in [Option("a", "chat", permitted=False), Option("b", "chat", cost=1),
                  Option("c", "chat", ready_at=1), Option("d", "fight")]:
            self.assertIsNone(choose(self.p, self.actor, [o], 0, signals=self.state).choice)

    def test_missing_and_any(self):
        self.chat["when"].append(dict(key="danger", op="eq", value=False))
        options = [Option(k, k) for k in ("chat", "rest")]
        self.assertEqual(choose(self.p, self.actor, options, 0).rule, "rest")
        self.chat["logic"] = "any"
        self.assertEqual(choose(self.p, self.actor, options, 0).rule, "chat")

    def test_cooldown(self):
        self.chat["cooldown"] = 30
        for now, expected in [(34, "rest"), (35, "chat")]:
            d = simulate(self.p, self.state, ["chat", "rest"], now, {"chat": 5})
            self.assertEqual(d["action"], expected)
            self.assertEqual(d["trace"][0]["remaining"], 35-now)

    def test_tiers(self):
        p = profile(rule("rest"), rule("retreat"), rule("recover"), rule("follow"), role="companion")
        options = [r["kind"] for r in p["rules"]]
        for updates, action in [({}, "rest"), (dict(distance=9), "follow"),
                                (dict(danger=True), "retreat"), (dict(hp=25), "recover"),
                                (dict(blocked=True), None), (dict(hp=0), None)]:
            self.assertEqual(simulate(p, self.state | updates, options, 0, {})["action"], action)

    def test_unavailable(self):
        self.chat["enabled"] = False
        d = simulate(self.p, self.state, [], 0, {})
        self.assertEqual([r["state"] for r in d["trace"]], ["off", "unsupported"])
        self.assertIsNone(d["action"])

    def test_invalid(self):
        for p in [profile(rule("fight")), profile(rule("rest"), rule("rest")),
                  profile(rule("rest", ("danger", "eq", 1))), profile(rule("move", ("hp", "lt", 101))),
                  profile(rule("chat", ("near", "eval", 2))), profile(rule("chat", ("near", "gt", True)))]:
            with self.assertRaises(ValueError):
                validate_profile(p)
        with self.assertRaises(ValueError):
            validate(sample() | dict(behaviors={"bad": self.p}))

