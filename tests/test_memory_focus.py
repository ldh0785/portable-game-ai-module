import unittest
from contextlib import closing

from game_ai.memory import MemoryDialogue, suggest
from tests.test_memory import KEY, WHO


class FocusTests(unittest.TestCase):
    def test_expired_and_recent(self):
        with closing(MemoryDialogue()) as chat:
            chat.save_memory(KEY, "승차 번호", "10001", 0, days=1)
            chat.save_memory(KEY, "좌석 번호", "20002", 0, days=2)
            chat.remember(KEY, "이 손님의 등록번호", "30003", 0)
            def ask(q, now):
                return chat.begin(*KEY[:2], WHO, "", q, now)
            t = ask("내 승차 번호가 뭐야?", 86395)
            self.assertIn("10001", str(t.messages))
            chat.settle(t, "10001", 86396)
            t = ask("내 좌석 번호가 뭐야?", 86400)
            self.assertNotIn("10001", str(t.messages))
            chat.settle(t, "20002", 86400)
            t = ask("내 승차 번호 기억해?", 86401)
            for code in ("10001", "20002", "30003"):
                self.assertNotIn(code, str(t.messages))
            self.assertEqual(chat.settle(t, "20002", 86402).status, "memory_mismatch")
            t = ask("내 등록 번호를 알려 줘", 86403)
            self.assertIn("30003", str(t.messages))
            t = ask("다른 손님 등록 번호가 뭐야?", 86404)
            self.assertNotIn("30003", str(t.messages))

    def test_english_alias_and_custom_intent(self):
        with closing(MemoryDialogue(memory_aliases={"preferred color": ["colour", "Farbe"]},
                                    recall_intent=lambda s: "Farbe" in s)) as chat:
            chat.save_memory(KEY, "preferred color", "purple", 0)
            chat.save_memory(KEY, "color code", "X-3", 0)
            for question in ("What's my colour?", "Meine Farbe"):
                t = chat.begin(*KEY[:2], WHO, "", question, 0)
                self.assertIn("purple", str(t.messages))
                self.assertNotIn("X-3", str(t.messages))
            t = chat.begin(*KEY[:2], WHO, "", "Where is my locker code?", 1)
            self.assertNotIn("X-3", str(t.messages))

    def test_short_history(self):
        with closing(MemoryDialogue()) as chat:
            t = chat.begin(*KEY[:2], WHO, "", "내 별명은 솔이야.", 1)
            chat.settle(t, "반가워요.", 1)
            t = chat.begin(*KEY[:2], WHO, "", "내 별명 기억나?", 2)
            self.assertIn("솔이야", str(t.messages))

    def test_single_pass_default(self):
        calls = []
        def model(messages):
            calls.append(messages)
            return '[3,1,3]'
        hits = suggest("alpha\nbeta\nalpha\ngamma", "criterion", model)
        self.assertEqual(hits, ["alpha", "gamma"])
        self.assertEqual(len(calls), 1)
        self.assertIn("criterion", calls[0][0][1])
        self.assertNotIn("gamma", calls[0][0][1])
        self.assertIn("gamma", calls[0][1][1])

    def test_empty_selection_stops(self):
        def run(verify):
            responses = iter(["[]"])
            return suggest("line", "topic", lambda _: next(responses), verify=verify)
        self.assertEqual(run(False), [])
        self.assertEqual(run(True), [])

    def test_invalid_json_retry_is_bounded(self):
        calls = []
        def model(messages):
            calls.append(messages)
            return '[{"2"}]' if len(calls) == 1 else '[2]'
        self.assertEqual(suggest("one\ntwo", "goal", model), ["two"])
        self.assertEqual(len(calls), 2)
        self.assertNotIn('[{"2"}]', str(calls[-1]))
        replies = iter(["bad", "bad"])
        with self.assertRaises(ValueError):
            suggest("one", "goal", lambda _: next(replies))
        replies = iter(["[9]"])
        with self.assertRaises(ValueError):
            suggest("one", "goal", lambda _: next(replies))

    def test_disputed_only(self):
        calls = []
        answers = iter(('[1,3]', '["3"]', '[1]'))
        def complete(messages):
            calls.append(messages[-1][1])
            return next(answers)
        self.assertEqual(suggest("first\nsecond\nthird", "topic", complete, verify=True), ["first", "third"])
        self.assertNotIn("second", calls[1])
        self.assertNotIn("third", calls[2])
        self.assertIn("first", calls[2])

    def test_review_cannot_add(self):
        def run(second):
            replies = iter(("[1,3]", second, "[]"))
            return suggest("first\nsecond\nthird", "topic", lambda _: next(replies), verify=True)
        self.assertEqual(run("[3]"), ["third"])
        with self.assertRaises(ValueError):
            run("[2]")
        self.assertEqual(suggest("first", "topic", lambda _: "[1]", verify=False), ["first"])

