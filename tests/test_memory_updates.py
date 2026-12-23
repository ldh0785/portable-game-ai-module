import tempfile
import unittest
from contextlib import closing

from game_ai.memory import MemoryDialogue
from tests.test_memory import KEY, WHO


class UpdateTests(unittest.TestCase):
    def test_negation(self):
        with closing(MemoryDialogue(checker="none")) as chat:
            for i, line in enumerate(("기억하고 있지 않습니다.", "저장하지 않았어요.",
                                      "기억하지 못해요.", "I don't remember.", "I haven't saved it.")):
                turn = chat.begin(*KEY[:2], WHO, "", "기억해?", i)
                self.assertEqual(chat.settle(turn, line, i).line, line)
            for line in ("기억하지 못해요. 이제 저장할게요.", "I don't remember. I'll save it.",
                         "기억해 둘게요.", "I’ve saved it.", "기억하고 있어요."):
                turn = chat.begin(*KEY[:2], WHO, "", "기억해?", 10)
                self.assertEqual(chat.settle(turn, line, 10).status, "memory_claim")

    def test_update_receipt(self):
        with closing(MemoryDialogue()) as chat:
            version = chat.save_memory(KEY, "tag", "old", 0)
            turn = chat.begin(*KEY[:2], WHO, "", "new", 1)
            result = chat.confirm_memory(turn, "tag", "new", 1, version=version)
            self.assertEqual(result.status, "memory_saved")
            self.assertEqual(chat.settle(turn, "old", 1).status, "stale")
            turn = chat.begin(*KEY[:2], WHO, "", "which", 2)
            self.assertNotIn('"old"', str(turn.messages))
            self.assertIn('"new"', str(turn.messages))
            self.assertEqual(chat.confirm_memory(turn, "tag", "bad", 2, version=version).status,
                             "memory_failed")
            self.assertEqual(chat.entries(KEY, 2)[0]["value"], "new")


    def test_candidate_transaction(self):
        with closing(MemoryDialogue()) as chat:
            chat.configure(KEY, ["remember"])
            turn = chat.begin(*KEY[:2], WHO, "", "remember me", 0)
            token = chat.inbox(KEY, 0)[0]["token"]
            chat.db.execute("""CREATE TRIGGER fail BEFORE INSERT ON memories
                               BEGIN SELECT RAISE(ABORT,'failure'); END;""")
            self.assertEqual(chat.confirm_memory(turn, "tag", "me", 1, candidate=token).status,
                             "memory_failed")
            self.assertFalse(chat.entries(KEY, 1))
            self.assertEqual(chat.inbox(KEY, 1)[0]["token"], token)
            chat.db.execute("DROP TRIGGER fail")
            chat.save_memory(KEY, "tag", "me", 2, candidate=token)
            self.assertFalse(chat.inbox(KEY, 2))
            with self.assertRaises(ValueError):
                chat.save_memory(KEY, "other", "me", 2, candidate=token)

    def test_recall_and_timeout(self):
        with closing(MemoryDialogue()) as chat:
            chat.remember(KEY, "other", "private", 0)
            chat.save_memory(KEY, "tag", "value", 0, days=1)
            def ask(now):
                return chat.begin(*KEY[:2], WHO, "", "tag?", now)
            for i in range(2):
                self.assertEqual(chat.recall(ask(i), "tag", i).line, "value")
            self.assertEqual(chat.recall(ask(2), "tag", 2, kind="game").status, "memory_missing")
            self.assertEqual(chat.confirm_memory(ask(3), "tag", "other", 80).status, "timeout")
            self.assertEqual(chat.recall(ask(86400), "tag", 86400).status, "memory_missing")

    def test_suggestions(self):
        from game_ai.memory import suggest
        for output in ('[true]', '[0]', '[-1]', '[3]', '["new"]', '{}', 'invalid'):
            with self.assertRaises(ValueError):
                suggest("one\ntwo", "test", lambda _: output)
        self.assertEqual(suggest("one\ntwo", "test", lambda _: "[2,2]"), ["two"])
        with closing(MemoryDialogue()) as chat:
            chat.set_criteria(KEY, "fruit")
            self.assertEqual(chat.criteria(("town", "another", "one")), "fruit")
            self.assertNotEqual(chat.criteria(("city", "guest", "one")), "fruit")

    def test_persistence(self):
        from game_ai.memory import durability
        self.assertEqual(durability(), dict(reopen=32, update=40, expired=8, conflict=40))
