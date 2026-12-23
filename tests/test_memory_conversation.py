"""Bilingual field extraction and separation of short dialogue from profile data."""
from contextlib import closing
import unittest


from game_ai.memory import MemoryDialogue
from game_ai.memory_evaluation import settings, suffix_rules
from game_ai.memory_flow import Analysis, analyze, classify
from game_ai.speech import Persona


GUIDE = Persona("guide", "Guide", ("Hi",), language="en")
KEY = ("world", "a", GUIDE.id)


class ConversationTests(unittest.TestCase):
    def test_korean_copula_and_preserved_name(self):
        for source, raw, expected in [
            ("내 별칭은 보리야.", "보리야", "보리"),
            ("내 별칭은 가람이야!", "가람이야", "가람"),
            ("내 별칭은 마야예요.", "마야예요", "마야"),
            ("내 별칭은 노을이에요.", "노을이에요", "노을"),
            ("내 별칭은 ‘소라야’야.", "소라야", "소라야"),
            ("사쿠야 등장!", "사쿠야", "사쿠야"),
            ("내 별칭은 마야야.", "마야", "마야"),
        ]:
            with self.subTest(source=source):
                result = analyze(source, ["별칭"], lambda m: "1|" + raw)
                self.assertEqual(result.value, expected)
                self.assertTrue(result.candidate)

    def test_original_english_spelling_only(self):
        pick = lambda text: analyze(text, ["handle"], lambda m: "1|blue bird")
        self.assertEqual(pick("I go by Blue Bird.").value, "Blue Bird")
        self.assertFalse(pick("I go by Blue Bird or BLUE BIRD.").candidate)
        self.assertFalse(pick("I go by Blue Birdsong.").candidate)
        self.assertFalse(pick("I go by Bird.").candidate)

    def test_question_variants_and_alias_input(self):
        for text in ("What’s my handle", "Where did we meet", "내 호칭이 뭐더라"):
            self.assertEqual(classify(text), "question")
        def choose(messages):
            self.assertIn("tag", str(messages))
            return "1"
        route = analyze("What do I go by?", ["handle"], choose, aliases={"handle": ["tag"]})
        self.assertEqual(route.label, "handle")
        self.assertEqual(classify("My neighbour goes by T."), "third")
        self.assertEqual(classify("It isn’t my name"), "denial")

    def begin(self, chat, q, now=1, key=KEY, route=None):
        who = Persona(key[2], "Guide", ("Hi",), language="en")
        return chat.begin(*key[:2], who, "", q, now,
                          analysis=route or analyze(q, ["handle"], lambda m: "0"))

    def test_context_boundaries(self):
        with closing(MemoryDialogue(conversation_pairs=2, window=10)) as chat:
            for i, word in enumerate(("Sunrise", "Dusk", "Twilight")):
                turn = self.begin(chat, word, i)
                self.assertEqual(chat.settle(turn, "Nice " + word, i).status, "said")
            for key in (("else", "a", "guide"), ("world", "b", "guide"), ("world", "a", "x")):
                self.assertNotIn("Twilight", str(self.begin(chat, "Continue?", 3, key).messages))
            prompt = str(self.begin(chat, "Continue?", 4).messages)
            self.assertIn("Twilight", prompt)
            self.assertIn("Dusk", prompt)
            self.assertNotIn("Sunrise", prompt)
            self.assertNotIn("Twilight", str(self.begin(chat, "Continue?", 12).messages))

    def test_unconfirmed_and_profile_turns_never_replayed(self):
        with closing(MemoryDialogue()) as chat:
            chat.save_memory(KEY, "handle", "SecretRain", 0)
            t = self.begin(chat, "My handle?", 1)
            chat.settle(t, "SecretRain", 1)
            t = self.begin(chat, "Tell a tale.", 2)
            self.assertNotIn("SecretRain", str(t.messages))
            chat.settle(t, "A ship sailed.", 2)
            t = self.begin(chat, "What is my handle?", 3)
            self.assertNotIn("ship sailed", str(t.messages))
            self.assertIn("SecretRain", str(t.messages))
            pending = Analysis("change", "Call me GreySky", "handle", "GreySky")
            chat.stage(KEY, pending, 4)
            t = self.begin(chat, pending.text, 4, route=pending)
            chat.settle(t, "Hello GreySky.", 4)
            t = self.begin(chat, "And then?", 5)
            self.assertNotIn("GreySky", str(t.messages))
            self.assertNotIn("SecretRain", str(t.messages))

    def test_optional_suffixes_respect_name_boundaries(self):
        for value, expected in [
            ("Quiet Lane Station", "Quiet Lane"),
            ("Quiet Lane Bus Station", "Quiet Lane"),
            ("Quiet Busstation", "Quiet Busstation"),
            ("Station", "Station"),
            ("푸른길 역", "푸른길"),
            ("푸른길역", "푸른길역"),
        ]:
            raw = lambda m: "1|" + value
            name = "station"
            rules = {name: ["station", "bus station", "역"]}
            a = analyze("I use " + value, [name], raw, suffixes=rules)
            self.assertEqual(a.value, expected)
            b = analyze("I use “" + value + "”", [name], raw, suffixes=rules)
            self.assertEqual(b.value, value)
            self.assertEqual(analyze("I use " + value, [name], raw).value, value)

    def test_suffixes_are_scoped_and_atomic(self):
        with closing(MemoryDialogue()) as chat:
            config = {"station": []}
            rules = {"station": ["station"]}
            settings(chat, KEY, config, suffixes=rules)
            self.assertEqual(suffix_rules(chat, ("world", "b", "guide")), rules)
            self.assertEqual(suffix_rules(chat, ("else", "a", "guide")), {})
            with self.assertRaises(ValueError):
                settings(chat, KEY, {"color": []}, suffixes=rules)
            self.assertEqual(settings(chat, KEY), config)
            settings(chat, KEY, config, suffixes={})
            self.assertEqual(suffix_rules(chat, KEY), {})

    def test_internal_guidance_is_not_dialogue(self):
        with closing(MemoryDialogue()) as chat:
            for language, sentence in [
                ("en", "player_claims holds what this visitor told you about themselves."),
                ("ko", "요청한 항목이 없을 때 다른 항목의 값으로 대체하지 마세요."),
            ]:
                who = Persona("guide", "Guide", ("Hi",), language=language)
                t = chat.begin(*KEY[:2], who, "", "Hello", 1)
                self.assertIn(sentence, t.messages[0][1])
                result = chat.settle(t, sentence, 1)
                self.assertEqual(result.status, "memory_instruction")
                self.assertNotIn(sentence, result.line)
                self.assertFalse(chat.recent.get(KEY))

    def test_disabled_and_failed_reply(self):
        with self.assertRaises(ValueError):
            MemoryDialogue(conversation_pairs=-1)
        for pairs in (0, 3):
            with closing(MemoryDialogue(conversation_pairs=pairs)) as chat:
                t = self.begin(chat, "Sapphire")
                chat.settle(t, "Good", 1, offline=bool(pairs))
                self.assertNotIn("Sapphire", str(self.begin(chat, "Continue?", 2).messages))

    def test_expiry_and_pending_hide_old_value(self):
        with closing(MemoryDialogue()) as chat:
            chat.save_memory(KEY, "handle", "SecretRain", 0, days=1)
            t = self.begin(chat, "SecretRain is blue.", 1)
            chat.settle(t, "Got it.", 1)
            self.assertNotIn("SecretRain", str(self.begin(chat, "What color?", 2).messages))
            chat.stage(KEY, Analysis("fact", "I am GreySky", "handle", "GreySky"), 3)
            t = self.begin(chat, "My handle?", 4)
            self.assertEqual(chat.settle(t, "SecretRain", 4).status, "memory_mismatch")
            self.assertNotIn("SecretRain", str(self.begin(chat, "My handle?", 90000).messages))
