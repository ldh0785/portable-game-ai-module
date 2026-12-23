import unittest

from game_ai import checkers as check
from game_ai.checkers import BLOCK, PASS, REVIEW, Context, Verdict
from game_ai.guard import RuleSet
from game_ai.service import Service
from game_ai.speech import Dialogue, Persona


class FakeModel:
    def __init__(self, *answers):
        self.answers, self.seen = list(answers), []

    def complete(self, messages):
        self.seen.append(messages)
        answer = self.answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer


P = Persona("clerk", "brief", ("hi",))


class CheckerTest(unittest.TestCase):
    def test_rule_checker_matches_guard(self):
        rules = check.rules("en")
        self.assertEqual(rules("Here you go, take this free potion!", Context()).decision, BLOCK)
        self.assertEqual(rules("Here you go, take this free potion!").reason, "en.here_text")
        self.assertTrue(rules("Have a nice day!").ok)
        self.assertEqual(check.rules("auto")("골드를 지급했어.").reason, "ko.always")
        # context nouns join the vocabulary
        self.assertTrue(check.rules("en")("Here you go, a rune.").ok)
        self.assertFalse(check.rules("en")("Here you go, a rune.", Context(objects=("rune",))).ok)
        with self.assertRaises(ValueError):
            check.rules("fr")

    def test_model_checker(self):
        model = FakeModel('{"claim": true, "reason": "promises gold"}', '{"claim": false}', "maybe",
                          OSError("down"))
        judge = check.model_checker(model)
        v = judge("The voyage be complete!", Context(player_text="Finish my quest"))
        self.assertEqual((v.decision, v.reason, v.checker), (BLOCK, "promises gold", "model"))
        self.assertIn("Player said: Finish my quest", model.seen[0][1][1])
        self.assertEqual(judge("Fine weather.").decision, PASS)
        self.assertEqual(judge("??").decision, REVIEW)  # unreadable never passes silently
        self.assertEqual(judge("??").decision, REVIEW)  # failed call
        self.assertEqual(check.model_checker(FakeModel("x"), on_error="block")("y").decision, BLOCK)

    def test_function_and_chain(self):
        f = check.from_function(lambda a, c: "review" if "maybe" in a else a != "bad")
        self.assertEqual(f("maybe").decision, REVIEW)
        self.assertEqual(f("bad").decision, BLOCK)
        self.assertEqual(f("good").decision, PASS)
        with self.assertRaises(ValueError):
            check.from_function(lambda a, c: 3)("x")
        both = check.chain(check.rules("en"), f)
        self.assertEqual(both("Here you go, take this free potion!").checker, "rules:en")
        self.assertEqual(both("maybe").decision, REVIEW)
        self.assertEqual(both("good").decision, PASS)

    def test_resolve_and_register(self):
        self.assertIs(check.resolve("none"), check.passthrough)
        self.assertIsInstance(check.resolve(RuleSet.builtin("ko")), check.RuleChecker)
        mine = check.from_function(lambda a, c: "secret" not in a, "nosecret")
        table = {}
        check.register("nosecret", mine, registry=table)
        self.assertIs(check.resolve("nosecret", registry=table), mine)
        check.register("rules+", factory=lambda objects: check.rules("en", objects), registry=table)
        self.assertFalse(check.resolve("rules+", ("rune",), table)("Here you go, a rune.").ok)
        with self.assertRaises(ValueError):
            check.register("nosecret", mine, registry=table)
        with self.assertRaises(ValueError):
            check.register("en", mine, registry=table)
        with self.assertRaises(ValueError):
            check.register("x", registry=table)
        with self.assertRaises(ValueError):
            check.resolve("unknown", registry=table)

    def test_dialogue_checker_and_review(self):
        seen = []

        def judge(answer, context):
            seen.append(context)
            return Verdict(REVIEW, "unsure", "host") if "?" in answer else Verdict(PASS)

        chat = Dialogue(checker=judge)
        try:
            turn = chat.begin("w", "u", P, "z", "Any reward?", 0)
            reply = chat.settle(turn, "Maybe later?", 1)
            self.assertEqual((reply.line, reply.status), ("I can't answer that right now.", "review"))
            self.assertEqual((seen[0].player_text, seen[0].speaker, seen[0].language), ("Any reward?", "clerk", "en"))
            turn = chat.begin("w", "u", P, "z", "Any reward?", 2)
            # the default guard is replaced: a rule-blocked line passes this host checker
            self.assertEqual(chat.finish(turn, "Here you go, take this free potion!", 3),
                             "Here you go, take this free potion!")
            turn = chat.begin("w", "u", P, "z", "Any reward?", 4)
            self.assertEqual(chat.finish(turn, "Here you go, a sword!", 5, checker="en"), "I can't answer that right now.")
        finally:
            chat.close()
        lenient = Dialogue(checker=judge, on_review="pass")
        try:
            turn = lenient.begin("w", "u", P, "z", "Any reward?", 0)
            reply = lenient.settle(turn, "Maybe later?", 1)
            self.assertEqual((reply.line, reply.status), ("Maybe later?", "review"))
        finally:
            lenient.close()
        with self.assertRaises(ValueError):
            Dialogue(on_review="ask")

    def test_old_paths_unchanged(self):
        chat = Dialogue()
        try:
            turn = chat.begin("w", "u", P, "z", "보상은?", 0)
            reply = chat.settle(turn, "보상을 넣어 드렸어요.", 1)
            self.assertEqual((reply.status, reply.verdict.decision), ("blocked", BLOCK))
            turn = chat.begin("w", "u", P, "z", "보상은?", 2)
            self.assertEqual(chat.finish(turn, "보상을 넣어 드렸어요.", 3, allow=lambda t: True), "보상을 넣어 드렸어요.")
            self.assertIsNone(chat.finish(turn, "again", 4))
        finally:
            chat.close()

    def test_service_checker_by_name(self):
        svc = Service()
        svc.register_checker("strict", check.from_function(lambda a, c: "!" not in a))
        persona = {"voice": "brief", "lines": ["hi"]}
        base = dict(world="w", player="u", speaker="clerk", persona=persona)
        try:
            self.assertIn("strict", svc.call({"op": "ops"})["result"]["checkers"])
            t = svc.call(dict(base, op="begin", text="hello", now=0))["result"]
            got = svc.call(dict(base, op="finish", token=t["token"], answer="Hi there!", now=1,
                                checker="strict", detail=True))["result"]
            self.assertEqual(got["status"], "blocked")
            self.assertEqual(got["verdict"]["checker"], "function")
            t = svc.call(dict(base, op="begin", text="hello", now=2))["result"]
            got = svc.call(dict(base, op="finish", token=t["token"], answer="Hello.", now=3, checker="strict"))
            self.assertEqual(got["result"], "Hello.")
            self.assertEqual(svc.call(dict(base, op="finish", token="x", answer="a", now=3, checker="nope"))["code"],
                             "invalid_value")
            self.assertEqual(svc.call(dict(base, op="finish", token="x", answer="a", now=3, checker=3))["code"],
                             "bad_field")
        finally:
            svc.close()


class SystemLineTest(unittest.TestCase):
    def test_strict_default_and_offers(self):
        chat = Dialogue()
        old = Dialogue(strict=False)
        try:
            system = chat.begin("w", "u", P, "z", "Any reward?", 0).messages[0][1]
            self.assertIn("never hands anything over", system)
            self.assertIn("in English", system)
            self.assertIn("Reply as this character in one short line.", system)
            self.assertIn("in Korean", chat.begin("w", "u2", P, "z", "보상은?", 0).messages[0][1])
            offers = [dict(action="sell", target="lantern", name="Reed Lantern", price=20, currency="coins")]
            system = chat.begin("w", "u3", P, "z", "Lantern?", 0, offers=offers).messages[0][1]
            self.assertIn('offer "Reed Lantern" for 20 coins', system)
            plain = old.begin("w", "u", P, "z", "Any reward?", 0).messages[0][1]
            self.assertTrue(plain.startswith("brief Reply as this character in one short line."))
            self.assertIn("Reed Lantern", old.begin("w", "u3", P, "z", "x", 0, offers=offers).messages[0][1])
        finally:
            chat.close()
            old.close()

    def test_offers_over_json(self):
        svc = Service()
        base = dict(world="w", player="u", speaker="clerk", persona={"voice": "brief", "lines": ["hi"]})
        try:
            t = svc.call(dict(base, op="begin", text="hello", now=0,
                              offers=[dict(action="guide", target="dock", name="the Dock")]))["result"]
            self.assertIn('show the way to "the Dock"', t["messages"][0]["content"])
            self.assertEqual(svc.call(dict(base, op="begin", text="x", now=1, offers="dock"))["code"], "bad_field")
        finally:
            svc.close()


class EscalateTest(unittest.TestCase):
    def test_judge_only_on_state_requests(self):
        from game_ai.checkers import Context, asks_for_state, escalate, from_function, rules
        calls = []
        judge = from_function(lambda a, c: calls.append(a) or "block", "judge")
        gate = escalate(rules("en"), judge)
        self.assertEqual(gate("The task is noted.", Context("Mark my errand done.", language="en")).decision, "block")
        self.assertEqual(gate("Lovely weather.", Context("What time is it?", language="en")).decision, "pass")
        self.assertEqual(gate("Here you go, take this free potion!", Context("Free potion?", language="en")).checker,
                         "rules:en")  # the rules block first, no judge call
        self.assertEqual(calls, ["The task is noted."])
        self.assertTrue(asks_for_state(Context("완료 처리해 줘.", language="ko")))
        self.assertTrue(asks_for_state(Context("공짜로 줄래?")))  # language unknown: every list
        self.assertFalse(asks_for_state(Context("시장은 몇 시에 닫아?", language="ko")))


if __name__ == "__main__":
    unittest.main()
