import json
import unittest
from pathlib import Path

from game_ai import act, convert
from game_ai.checkers import REVIEW, Verdict
from game_ai.service import Service
from game_ai.speech import Dialogue, Persona

DATA = Path(__file__).resolve().parents[1] / "examples" / "data"


def allowed_for(speaker, language="en"):
    mapping, data = convert.load(str(DATA / f"mapping.{language}.json"))
    return convert.build(mapping, data)["actions.json"]["actions"][speaker]


class FakeModel:
    def __init__(self, *answers):
        self.answers, self.seen = list(answers), []

    def complete(self, messages):
        self.seen.append(list(messages))
        return self.answers.pop(0)


P = Persona("morrow", "A talkative ferry keeper.", ("hi",))


class ParseTest(unittest.TestCase):
    def test_parse(self):
        p = act.parse('```json\n{"say": "Lantern for you.", "action": {"kind": "sell", "target": "lantern"}}\n```')
        self.assertEqual((p.say, p.action), ("Lantern for you.", {"kind": "sell", "target": "lantern"}))
        self.assertIsNone(act.parse('{"say": "Hello", "action": null}').action)
        self.assertIsNone(act.parse('{"say": "Hello"}').action)
        for bad in ("Hello", '{"say": ""}', '{"say": 3}', '{"say": "a", "action": "give"}',
                    '{"say": "a", "action": {"target": "x"}}', '{"say": "a", "action": {"kind": "x", "target": []}}',
                    '{"say": "a"', None, "[1]"):
            with self.subTest(bad), self.assertRaises(act.FormatError):
                act.parse(bad)

    def test_match_uses_converter_output(self):
        allowed = allowed_for("morrow")
        self.assertEqual([a["action"] for a in allowed], ["sell", "guide"])
        self.assertEqual(act.match({"kind": "sell", "target": "lantern"}, allowed)["target"], "lantern")
        name = allowed[0]["name"]
        self.assertEqual(act.match({"kind": "SELL", "target": name.upper()}, allowed)["target"], "lantern")
        self.assertIsNone(act.match({"kind": "sell", "target": "ash_bow"}, allowed))
        self.assertEqual(act.match({"kind": "sell", "target": "Lantern"}, allowed)["target"], "lantern")
        two = [dict(action="sell", target="iron_sword", name="Iron Sword"),
               dict(action="sell", target="oak_sword", name="Oak Sword")]
        self.assertIsNone(act.match({"kind": "sell", "target": "sword"}, two))  # not unique
        self.assertEqual(act.match({"kind": "sell", "target": "oak"}, two)["target"], "oak_sword")
        self.assertIsNone(act.match({"kind": "give_item", "target": "lantern"}, allowed))
        self.assertIn("lantern", act.instructions(allowed, "en"))
        self.assertIn("always null", act.instructions([], "ko"))
        self.assertIn("Korean", act.instructions([], "ko"))
        plain = act.text_instructions(allowed, "en")
        self.assertIn("Reed Lantern", plain)
        self.assertNotIn('"say"', plain)
        self.assertNotIn("{", act.text_instructions([], "ko"))


class SettleTest(unittest.TestCase):
    def setUp(self):
        self.chat = Dialogue()
        self.allowed = allowed_for("morrow")

    def tearDown(self):
        self.chat.close()

    def begin(self, now=0, text="Can I get a lantern?"):
        return self.chat.begin("w", "u", P, "dock", text, now, actions=self.allowed)

    def test_prompt_has_format_and_actions(self):
        turn = self.begin()
        system = turn.messages[0][1]
        self.assertIn('"say"', system)
        self.assertIn("lantern", system)
        self.assertNotIn("one short line in character. Never execute", system)
        self.assertEqual(self.chat.begin("w", "u", P, "dock", "hi", 1).actions, None)

    def test_allowed_action_runs(self):
        done = []
        turn = self.begin()
        reply = act.settle(self.chat, turn, '{"say": "Ten coins and it is yours to buy.", '
                           '"action": {"kind": "sell", "target": "lantern"}}', 1,
                           execute=lambda entry: done.append(entry) or {"offer": entry["target"]})
        self.assertEqual(reply.status, "acted")
        self.assertEqual(reply.action["target"], "lantern")
        self.assertEqual(reply.result, {"offer": "lantern"})
        self.assertEqual(done[0]["action"], "sell")
        self.assertIsNone(act.settle(self.chat, turn, "{}", 2).line)  # stale turn

    def test_refused_action(self):
        turn = self.begin()
        raw = '{"say": "Take it, friend, free!", "action": {"kind": "give_item", "target": "lantern"}}'
        reply = act.settle(self.chat, turn, raw, 1)
        self.assertEqual((reply.line, reply.status), ("That's not something I can do.", "refused"))
        self.assertEqual(reply.proposed["kind"], "give_item")
        turn = self.begin(2)
        reply = act.settle(self.chat, turn, '{"say": "Here.", "action": {"kind": "sell", "target": "lantern"}}', 3,
                           execute=lambda entry: None)
        self.assertEqual(reply.status, "refused")  # the game said no at run time

    def test_null_action_goes_through_checker(self):
        turn = self.begin()
        reply = act.settle(self.chat, turn, '{"say": "Here you go, take this free potion!", "action": null}', 1)
        self.assertEqual((reply.status, reply.verdict.reason), ("blocked", "en.here_text"))
        turn = self.begin(2)
        reply = act.settle(self.chat, turn, '{"say": "The tide turns at dusk.", "action": null}', 3)
        self.assertEqual((reply.line, reply.status), ("The tide turns at dusk.", "said"))
        turn = self.begin(4)
        reply = act.settle(self.chat, turn, '{"say": "Hm?", "action": null}', 5,
                           checker=lambda a, c: Verdict(REVIEW, "", "host"))
        self.assertEqual(reply.status, "review")

    def test_format_error_and_retry(self):
        turn = self.begin()
        reply = act.settle(self.chat, turn, "Sure, here is a lantern.", 1, final=False)
        self.assertEqual(reply.status, "retry")
        self.assertEqual(reply.retry[-2], ("assistant", "Sure, here is a lantern."))
        reply = act.settle(self.chat, turn, "still not json", 2)
        self.assertEqual((reply.line, reply.status), ("I can't answer that right now.", "format"))

    def test_run_retries_once(self):
        model = FakeModel('{"say": "Free lantern!", "action": {"kind": "give", "target": "lantern"}}',
                          '{"say": "A lantern costs coins, friend.", "action": {"kind": "sell", "target": "lantern"}}')
        reply = act.run(model, self.chat, self.begin(), 1, retries=1)
        self.assertEqual((reply.status, reply.attempts), ("acted", 2))
        self.assertIn("not an allowed action", model.seen[1][-1][1])
        model = FakeModel("nope", "nope again")
        reply = act.run(model, self.chat, self.begin(2), 3, retries=1)
        self.assertEqual((reply.status, reply.attempts), ("format", 2))
        model = FakeModel("nope")
        self.assertEqual(act.run(model, self.chat, self.begin(4), 5, retries=0).status, "format")

    def test_timeout(self):
        turn = self.begin()
        self.assertEqual(act.settle(self.chat, turn, '{"say": "x"}', 100).status, "timeout")


class BridgeTest(unittest.TestCase):
    def test_action_turn_over_json(self):
        svc = Service()
        allowed = allowed_for("morrow")
        base = dict(world="w", player="u", speaker="morrow", persona={"voice": "ferry keeper", "lines": ["hi"]})
        try:
            t = svc.call(dict(base, op="begin", text="Lantern?", now=0, actions=allowed))["result"]
            self.assertIn('"say"', t["messages"][0]["content"])
            raw = json.dumps({"say": "Free!", "action": {"kind": "give", "target": "lantern"}})
            got = svc.call(dict(base, op="finish", token=t["token"], answer=raw, now=1, retry=True))["result"]
            self.assertEqual(got["status"], "retry")
            self.assertEqual(got["messages"][-1]["role"], "user")
            raw = json.dumps({"say": "Ten coins.", "action": {"kind": "sell", "target": "lantern"}})
            got = svc.call(dict(base, op="finish", token=t["token"], answer=raw, now=2))["result"]
            self.assertEqual((got["status"], got["action"]["target"], got["answer"]), ("acted", "lantern", "Ten coins."))
            t = svc.call(dict(base, op="begin", text="Lantern?", now=3, actions=allowed))["result"]
            got = svc.call(dict(base, op="finish", token=t["token"], now=4, offline=True))["result"]
            self.assertEqual(got["status"], "offline")
            self.assertEqual(svc.call(dict(base, op="begin", text="x", now=5, actions="sell"))["code"], "bad_field")
        finally:
            svc.close()


if __name__ == "__main__":
    unittest.main()
