import tempfile
import unittest
from contextlib import closing

from game_ai.memory import MemoryDialogue, audit, candidates, project_path
from game_ai.speech import Persona


KEY = ("town", "guest", "one")
WHO = Persona("one", "Guide", ("Hi",), language="ko")


class MemoryTests(unittest.TestCase):
    def test_cues(self):
        self.assertEqual(candidates("좋아\n내 별명은 별\n내 별명은 별"), ["내 별명은 별"])
        self.assertEqual(candidates("Hello\nMY HOBBY is chess", ["my hobby"]), ["MY HOBBY is chess"])
        with self.assertRaises(ValueError):
            candidates("test", [""])

    def test_priority_and_scope(self):
        with closing(MemoryDialogue()) as m:
            m.save_memory(KEY, "name", "A", 0, priority=3, days=1)
            for i in range(12):
                m.save_memory(KEY, str(i), "X", 0, kind="game")
            context = m.memory_context(KEY, 1)
            self.assertEqual(context["player_claims"], {"name":"A"})
            self.assertEqual(len(context["game_records"]), 11)
            self.assertEqual(m.entries(("town","other","one"), 1), [])
            self.assertEqual(len(m.memory_context(KEY, 86400)["game_records"]), 12)
            m.reset(KEY)
            self.assertFalse(m.entries(KEY, 1))

    def test_capture_and_guard(self):
        with closing(MemoryDialogue()) as m:
            for i, text in enumerate(("기억해 둘게.", "기억해 두겠습니다.", "I'll remember that.", "저장했습니다.")):
                turn = m.begin(*KEY[:2], WHO, "", "기억해 줘", i)
                self.assertEqual(m.settle(turn, text, i).status, "memory_claim")
            self.assertFalse(m.inbox(KEY, 4))
            m.configure(KEY, ["기억해"])
            for i in range(24):
                m.begin(*KEY[:2], WHO, "", f"기억해 {i}", 5)
            self.assertEqual(len(m.inbox(KEY, 6)), 20)
            self.assertFalse(m.entries(KEY, 6))
            self.assertFalse(m.inbox(KEY, 86405))
            m.reset(KEY)
            self.assertFalse(m.inbox(KEY, 6))

    def test_invalidation(self):
        with tempfile.TemporaryDirectory() as d:
            path = project_path(d, "a"*24)
            with closing(MemoryDialogue(path)) as a, closing(MemoryDialogue(path)) as b:
                v = b.save_memory(KEY, "tag", "private", 0)
                t = a.begin(*KEY[:2], WHO, "", "hello", 1)
                self.assertIn("private", t.messages[0][1])
                a.settle(t, "private", 1)
                t = a.begin(*KEY[:2], WHO, "", "again", 2)
                b.forget(KEY, v)
                self.assertEqual(a.settle(t, "private", 3).status, "stale")
                self.assertNotIn("private", str(a.begin(*KEY[:2], WHO, "", "now", 4).messages))
                with self.assertRaises(ValueError):
                    b.save_memory(KEY, "tag", "old", 5, version=v)

    def test_audit(self):
        self.assertEqual(sum(row["passed"] for row in audit()), 8)

