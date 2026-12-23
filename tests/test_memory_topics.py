"""End-to-end safeguards for change detection, grounded replies and session topics."""
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from game_ai.memory import MemoryDialogue
from game_ai.memory_flow import analyze, Analysis
from game_ai.speech import Persona
from game_ai.topics import keywords, select

WHO = Persona("one", "Short and friendly.", ("Hello.",), language="en")
KEY = ("town", "visitor", WHO.id)


def begin(chat, text, now, reply="0", player="visitor"):
    decision = analyze(text, ["color", "handle"], lambda _: reply)
    return chat.begin("town", player, WHO, "zone", text, now, analysis=decision)


class TopicTests(unittest.TestCase):
    def test_retry_only_on_changes(self):
        answers = iter(["0", "1|Amber"])
        a = analyze("I switched to Amber.", ["color"], lambda _: next(answers))
        self.assertTrue(a.candidate and a.retried)
        self.assertEqual(a.value, "Amber")
        responses = iter(["0"])
        self.assertFalse(analyze("Lovely morning.", ["color"], lambda _: next(responses)).retried)
        self.assertFalse(analyze("My friend moved to Rose.", ["color"], self.fail).candidate)

    def test_unresolved_review_restart(self):
        with tempfile.TemporaryDirectory() as folder:
            db = Path(folder) / "state.db"
            with closing(MemoryDialogue(db)) as chat:
                chat.save_memory(KEY, "color", "Blue", 0)
                begin(chat, "I changed my color to Green.", 1)
                item, = chat.changes(KEY, 2)
                self.assertEqual(item["value"], "")
                self.assertNotIn("Blue", str(begin(chat, "My color?", 3).messages))
                self.assertFalse(chat.changes(("town","neighbor","one"), 2))
            with closing(MemoryDialogue(db)) as chat:
                with self.assertRaises(ValueError):
                    chat.resolve_change(KEY, item["token"], 4, approve=True, reviewed="Yellow")
                chat.resolve_change(KEY, item["token"], 4, approve=True, reviewed="Green")
                self.assertEqual(chat.memory_context(KEY, 5)["player_claims"], {"color":"Green"})

    def test_holds_never_override_game_or_existing_change(self):
        with closing(MemoryDialogue()) as chat:
            chat.save_memory(KEY, "color", "Blue", 0, kind="game")
            begin(chat, "I changed my color.", 1)
            self.assertFalse(chat.changes(KEY, 1))
            chat.save_memory(KEY, "handle", "July", 1)
            tok = chat.stage(KEY, Analysis("change","Call me Juniper","handle","Juniper"), 2)
            begin(chat, "I changed my handle.", 3)
            self.assertEqual(chat.changes(KEY, 3)[0]["token"], tok)

    def test_english_correction_and_gate(self):
        with closing(MemoryDialogue()) as chat:
            chat.save_memory(KEY, "color", "Blue", 0)
            t = begin(chat, "My color?", 1)
            result = chat.settle(t, "I don't know.", 2)
            self.assertEqual(result.status, "memory_repaired")
            self.assertIn("Blue", result.line)
            t = begin(chat, "My color?", 3)
            blocked = chat.settle(t, "I never said Blue.", 4, allow=lambda line: False)
            self.assertNotIn("Blue", blocked.line)
            self.assertEqual(blocked.status, "blocked")
            t = begin(chat, "My color?", 5)
            self.assertEqual(chat.settle(t, "Green", 6, offline=True).status, "offline")
            t = begin(chat, "My color?", 7)
            self.assertEqual(chat.settle(t, "Green", 100).status, "timeout")

    def test_no_repair_for_other_player_or_unknown(self):
        with closing(MemoryDialogue()) as chat:
            chat.save_memory(KEY, "color", "Blue", 0)
            for text in ("What's his color?", "My handle?", "How is the weather?"):
                t = begin(chat, text, 1)
                self.assertNotIn("Blue", str(t.messages))
                self.assertNotIn("Blue", chat.settle(t, "Unknown.", 2).line)
        with closing(MemoryDialogue(verify_recall=False)) as chat:
            chat.save_memory(KEY, "color", "Blue", 0)
            self.assertEqual(chat.settle(begin(chat, "My color?", 1), "Green", 2).line, "Green")

    def test_topic_summary_is_scoped_and_expires(self):
        with closing(MemoryDialogue(window=50, conversation_pairs=1)) as chat:
            for i, text in enumerate(("A lantern with an Amber label.", "Nice weather.", "Cloudy sky.")):
                t = begin(chat, text, i)
                chat.settle(t, "Answer " + str(i), i)
            summary = chat.topic_summary(KEY, 5)
            self.assertEqual(len(summary), 3)
            self.assertNotIn("Answer", str(summary))
            self.assertNotIn("Amber", str(begin(chat, "The lantern?", 5, player="guest").messages))
            self.assertIn("Amber", str(begin(chat, "What was on the lantern?", 6).messages))
            self.assertNotIn("Amber", str(begin(chat, "What was on the lantern?", 55).messages))
            self.assertFalse(chat.topic_summary(KEY, 55))

    def test_no_cross_topic_and_no_profile_replay(self):
        with closing(MemoryDialogue()) as chat:
            chat.save_memory(KEY, "color", "Rose", 0)
            t = begin(chat, "The paper says Rose.", 1)
            chat.settle(t, "Interesting.", 1)
            self.assertFalse(chat.topic_summary(KEY, 1))
            t = begin(chat, "The bronze tower glows.", 2)
            chat.settle(t, "What a sight.", 2)
            self.assertNotIn("bronze", str(begin(chat, "My color?", 3).messages))
            chat.reset(KEY)
            self.assertFalse(chat.topic_summary(KEY, 4))

    def test_korean_and_ties(self):
        rows = [(1, "연못에 파란 연꽃", keywords("연못에 파란 연꽃")),
                (2, "모자에 빨간 깃털", keywords("모자에 빨간 깃털"))]
        self.assertIn("연꽃", select(rows, "연못은 어때?"))
        self.assertFalse(select(rows, "연못 모자"))
        self.assertFalse(select(rows, "어떤 바다?"))

    def test_summary_groups_revisited_subject(self):
        with closing(MemoryDialogue()) as chat:
            for i, line in enumerate(("The piano is red.", "Clouds gather.", "A quiet piano.")):
                t = begin(chat, line, i)
                chat.settle(t, "Reply " + str(i), i)
            summary = chat.topic_summary(KEY, 5)
            self.assertEqual(len(summary), 2)
            self.assertEqual(summary[0]["count"], 2)
            self.assertEqual(summary[0]["topics"][0], "piano")
            self.assertEqual(summary[0]["excerpt"], "A quiet piano.")

    def test_no_personal_retrieval_on_small_talk(self):
        for text in ("여름 같아?", "어디부터 볼까요?", "Where should we start?", "Is it foggy?", "What is your handle?", "Where does she live?"):
            decision = analyze(text, ["handle"], self.fail)
            self.assertFalse(decision.label)
        with closing(MemoryDialogue()) as chat:
            chat.save_memory(KEY, "color", "Blue", 0)
            t = begin(chat, "Which way?", 1, reply="1")
            self.assertEqual(chat.settle(t, "Go east.", 1).line, "Go east.")

    def test_repeated_reply_does_not_drop_new_player_topic(self):
        with closing(MemoryDialogue(conversation_pairs=1)) as chat:
            t = begin(chat, "The train is silver.", 1)
            chat.settle(t, "Wonderful.", 1)
            t = begin(chat, "The carriage has brass fixtures.", 2)
            self.assertEqual(chat.settle(t, "Wonderful.", 2).status, "repeat")
            t = begin(chat, "The rain is falling.", 3)
            chat.settle(t, "Yes.", 3)
            t = begin(chat, "What was on the carriage?", 4)
            self.assertIn("brass", str(t.messages))
            self.assertNotIn("Wonderful.", str(t.messages))

    def test_named_subject_beats_shared_terms(self):
        lines = ["In the old valley there was an oak.", "A willow near the brook."]
        rows = [(i, t, keywords(t)) for i, t in enumerate(lines)]
        self.assertEqual(select(rows, "What was on the willow in the old valley?"), lines[1])
        lines = ["유리병 문구는 초록빛", "기차 옆에 놓인 물건은 은빛"]
        rows = [(i, t, keywords(t)) for i, t in enumerate(lines)]
        self.assertEqual(select(rows, "기차에 문구는 뭐였지?"), lines[1])

