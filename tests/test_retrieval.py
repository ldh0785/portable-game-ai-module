"""Scope, bounded selection and grounding contracts for optional model calls."""
import json
import unittest
from contextlib import closing
from unittest.mock import Mock

from game_ai import story, topics
from game_ai.memory import MemoryDialogue
from game_ai.memory_flow import Analysis, analyze, verify_candidate
from tests.test_story import KEY, WHO, begin


def rows(*lines):
    return [(i, line, topics.keywords(line)) for i, line in enumerate(lines)]


class RetrievalTests(unittest.TestCase):
    def test_indirect_query_copies_only_selected_source(self):
        items = rows("Ari calms both sides.", "An old bell rang.")
        trace = story.inspect(items, "Who is the peacemaker?", selector=lambda _: "1")
        self.assertEqual(trace["method"], "semantic")
        self.assertEqual(story.context(trace)["earlier_conversation"], items[0][1])

    def test_selection_cannot_add_unseen_text(self):
        items = rows(*(f"Entry number {i}" for i in range(60)))
        for answer in ("1", "99", "1,2", "new text", "", "0", None):
            model = Mock(return_value=answer)
            t = story.inspect(items, "Unrelated?", selector=model)
            self.assertFalse(t["evidence"])
            payload = json.loads(model.call_args.args[0][1][1])
            self.assertLessEqual(len(payload["lines"]), 12)
            self.assertNotIn("1", payload["lines"])

    def test_no_private_or_empty_query_calls(self):
        for items, query in [(rows("X"), "Another player?"), ([], "Who?")]:
            self.assertFalse(story.inspect(items, query, selector=self.fail)["evidence"])

    def test_selector_sees_only_current_live_public_scope(self):
        model = Mock(return_value="1")
        with closing(MemoryDialogue(story_selector=model, window=20)) as chat:
            chat.save_memory(KEY, "field", "Hidden", 0)
            for i, text in enumerate(["Expired note", "Hidden value", "Public note"]):
                chat.settle(begin(chat, text, i*10), "Reply "+str(i), i*10)
            self.assertFalse(chat.story_trace(("city","other",WHO.id), "Who?", 21)["evidence"])
            chat.story_trace(KEY, "Who?", 21)
            self.assertIn("Public note", str(model.call_args))
            self.assertNotIn("Hidden", str(model.call_args))
            self.assertNotIn("Expired", str(model.call_args))

    def test_unverified_guess_does_not_replay_chat(self):
        model = Mock(side_effect=ValueError())
        with closing(MemoryDialogue(story_selector=model)) as chat:
            chat.settle(begin(chat, "Ari lives nearby.", 1), "Okay.", 1)
            turn = begin(chat, "Who dances?", 2)
            model.assert_called_once()
            self.assertNotIn("Ari", str(turn.messages))

    def test_field_check_and_rejection(self):
        for answer, expected in [("1", True), ("0", False), ("yes", False), (None, False)]:
            r = analyze("My specialty is weaving.", ["specialty"], lambda _: "1|weaving",
                        verifier=lambda _: answer)
            self.assertEqual(r.candidate, expected)
            if not expected:
                self.assertFalse(r.label or r.value)

    def test_verifier_error_and_invalid_span(self):
        a = Analysis("fact", "I collect stamps.", "profession", "stamps")
        self.assertEqual(verify_candidate(a, Mock(side_effect=OSError())).reason, "verification_error")
        b = Analysis("fact", "I collect stamps.", "profession", "writer")
        self.assertEqual(verify_candidate(b, self.fail).reason, "invalid_value")
