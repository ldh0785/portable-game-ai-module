"""Story retrieval uses only synthetic, same-scope dialogue."""
import unittest
from contextlib import closing

from game_ai import story, topics
from game_ai.memory import MemoryDialogue
from game_ai.memory_flow import analyze
from game_ai.speech import Persona

WHO = Persona("one", "Be concise.", ("Hello.",), language="en")
KEY = ("city", "guest", WHO.id)
LINES = ["Daria leads the guild called Silverleaf.",
         "A cold wind blows through the street.",
         "Silverleaf operates from Oakbridge, but Sapphire operates from Thistle."]
QUERY = "Where does the guild led by Daria operate?"


def inspect(lines, query):
    return story.inspect([(i, s, topics.keywords(s)) for i, s in enumerate(lines)], query)


def begin(chat, line, stamp):
    route = analyze(line, ["profession", "residence"], lambda _: "0")
    return chat.begin(*KEY[:2], WHO, "square", line, stamp, analysis=route)


class StoryTests(unittest.TestCase):
    def test_two_hops_are_ordered_and_bounded(self):
        trace = inspect(LINES + ["Oakbridge borders another town."], QUERY)
        self.assertEqual(trace["links"], ["silverleaf"])
        self.assertEqual([r["index"] for r in trace["evidence"]], [1, 3])
        self.assertIn("contrast", trace["flags"])
        self.assertNotIn("wind", story.context(trace)["earlier_conversation"])

    def test_korean_link_and_case_markers(self):
        lines = ["나린이 맡은 정원은 이슬뜰이야.", "이슬뜰의 정원사는 해솔이고 별빛뜰의 정원사는 보람이야."]
        trace = inspect(lines, "나린이 맡은 정원의 정원사는 누구야?")
        self.assertIn("이슬뜰", trace["links"])
        self.assertEqual(len(trace["evidence"]), 2)

    def test_competing_links_are_not_guessed(self):
        trace = inspect(LINES + ["Silverleaf offers classes."], QUERY)
        self.assertEqual(trace["warning"], "multiple")
        self.assertEqual(len(trace["evidence"]), 1)

    def test_generic_terms_are_not_names(self):
        for lines, q in [
            (["호수에서 작가가 쉬었어.", "정원에서 작가가 책을 썼어."], "호수에서 누가 쉬었지?"),
            (["Only a lamp was lit.", "Only a bell was heard."], "Was a lamp lit?"),
        ]:
            trace = inspect(lines, q)
            self.assertFalse(trace["links"])
            self.assertEqual(len(trace["evidence"]), 1)

    def test_ordered_pair_has_explicit_reference(self):
        lines = ["The mural shows a swan and an owl."]
        for word, position in [("former", "first"), ("latter", "second")]:
            trace = inspect(lines, "On the mural, what color is the " + word + "?")
            self.assertIn(position, story.context(trace)["reference"])

    def test_private_question_rejects_even_a_matching_scene(self):
        trace = inspect(LINES, "Where does another player named Daria live?")
        self.assertEqual(trace["warning"], "private")
        self.assertFalse(story.context(trace))

    def test_named_visitor_does_not_select_my_profile(self):
        route = analyze("What was visitor Noel's nickname?", ["nickname"], self.fail)
        self.assertEqual(route.reason, "no_match")
        self.assertFalse(route.label)

    def test_pronouns_and_recent_reference(self):
        lines = ["At the market a woman bought yarn and a man bought paper."]
        r = inspect(lines, "What did she buy at the market?")
        self.assertIn("reference", r["flags"])
        self.assertEqual(r["evidence"][0]["text"], lines[0])
        self.assertEqual(inspect(lines, "What about it?")["warning"], "recent")
        self.assertFalse(inspect([], "What about it?")["evidence"])

    def test_profile_separation(self):
        for s in ["The author changed the route after reading a map.",
                  "신문에 따르면 다온 선수가 다른 팀으로 이적했대.",
                  "A café serves cider when it rains and pear juice when it clears."]:
            result = analyze(s, ["profession", "occupation"], self.fail)
            self.assertFalse(result.candidate)
            self.assertEqual(result.reason, "no_match")
        own = analyze("I changed my profession to Pilot.", ["profession"], lambda _: "1|Pilot")
        self.assertTrue(own.candidate)
        self.assertFalse(analyze("My friend works as a pilot.", ["job"], self.fail).candidate)

    def test_dialogue_scope_expiry_and_no_assistant_text(self):
        with closing(MemoryDialogue(window=20, conversation_pairs=1)) as chat:
            for i, line in enumerate(LINES):
                chat.settle(begin(chat, line, i), "Hearsay " + str(i), i)
            trace = chat.story_trace(KEY, QUERY, 4)
            self.assertEqual(trace["links"], ["silverleaf"])
            self.assertNotIn("Hearsay", str(trace))
            self.assertIn("Oakbridge", str(begin(chat, QUERY, 5).messages))
            for k in [("else", "guest", "one"), ("city", "b", "one"), ("city", "guest", "two")]:
                self.assertFalse(chat.story_trace(k, QUERY, 6)["evidence"])
            self.assertFalse(chat.story_trace(KEY, QUERY, 25)["evidence"])

    def test_personal_values_never_become_links(self):
        with closing(MemoryDialogue()) as chat:
            chat.save_memory(KEY, "profession", "Silverleaf", 0)
            for i, line in enumerate(LINES, 1):
                chat.settle(begin(chat, line, i), "Comment " + str(i), i)
            self.assertNotIn("Silverleaf", str(chat.story_trace(KEY, QUERY, 5)))
            self.assertNotIn("Silverleaf", str(begin(chat, "What did she choose?", 6).messages))

    def test_conditions_and_roles(self):
        for text, expected in [
            ("If the road closes, use the ferry instead.", {"condition", "contrast"}),
            ("They walked because the car broke down.", {"cause"}),
            ("첫 번째는 나왔지만 두 번째는 오지 않았다.", {"order", "negative", "contrast"}),
            ("눈이 오면 연기하지만 아니면 출발해.", {"condition", "contrast"})]:
            self.assertTrue(expected <= set(story.signals(text)))


class RevisionTests(unittest.TestCase):
    def trace(self, lines, query, pick="1"):
        rows = [(i, s, topics.keywords(s)) for i, s in enumerate(lines)]
        return story.inspect(rows, query, selector=lambda _: pick, enhanced=True)

    def test_later_correction_is_passed_with_the_first_statement(self):
        for lines, query, new in (
                (["The parade starts at noon.", "Nice hat.", "The parade was moved to dusk."], "When is the parade?", "dusk"),
                (["행진은 정오에 시작한대.", "모자 멋지다.", "행진 시간이 해질녘으로 바뀌었대."], "행진 언제야?", "해질녘"),
                (["행진은 정오래.", "아 아니다 해질녘이래."], "언제 시작해?", "해질녘")):
            t = self.trace(lines, query)
            self.assertTrue(t["revised"])
            self.assertIn(new, story.context(t)["latest_statement"])
            self.assertIn(lines[0], story.context(t)["earlier_conversation"])

    def test_unrelated_change_is_not_linked(self):
        t = self.trace(["The baker sells rye bread.", "The tailor now makes boots instead of hats."], "What does the baker sell?")
        self.assertFalse(t["revised"])
        self.assertNotIn("boots", str(story.context(t)))

    def test_correction_belongs_to_the_most_similar_line(self):
        for lines, query, wrong in (
                (["Felix baked the bread.", "Nora closed the shutters.", "Turns out Ida baked the bread."], "Who closed the shutters?", "Ida"),
                (["노라 씨가 덧문을 닫았대요.", "이안 씨가 구운 빵은 사실 탔대요."], "덧문은 누가 닫았어요?", "이안"),
                (["노라가 덧문을 닫았대.", "잠깐 물 좀 마시고 올게."], "덧문은 누가 닫았어?", "물 좀")):
            t = self.trace(lines, query, "2" if "bread" in lines[0] else "1")
            self.assertFalse(t["revised"])
            self.assertNotIn(wrong, str(story.context(t)))

    def test_new_value_without_a_change_word_is_linked(self):
        t = self.trace(["The garden gate closes at eight.", "The garden gate closes at ten."], "When does it close?")
        self.assertTrue(t["revised"])

    def test_question_about_the_earlier_state(self):
        lines = ["The owl lives in the barn.", "The owl moved to the chapel."]
        for pick in "12":
            t = self.trace(lines, "Where did it live before?", pick)
            self.assertTrue(t["earlier"] and t["revised"])
            self.assertIn("barn", story.context(t)["earlier_conversation"])
            self.assertNotIn("latest_statement", story.context(t))
        self.assertFalse(story.asks_earlier("전에 말한 색이 뭐였지?"))
        self.assertTrue(story.asks_earlier("부엉이가 전에 살던 곳은?"))

    def test_corrections_stay_in_the_conversation(self):
        from game_ai.memory_flow import analyze
        for text in ("The feast got moved from the hall to the barn.", "아니다 내가 거꾸로 들었네, 왼쪽이 출구고 오른쪽이 입구래"):
            a = analyze(text, ["color", "handle"], lambda _: "0")
            self.assertEqual((a.kind, a.reason), ("statement", "no_match"))
        for text in ("The lantern stall moved to the pier.", "등불 가게를 부두로 옮겼대요"):
            value = "pier" if "pier" in text else "부두"
            a = analyze(text, ["color", "handle"], lambda _: "1|" + value, verifier=lambda _: "0")
            self.assertEqual((a.kind, a.reason, a.value), ("statement", "no_match", ""))
        a = analyze("I changed my mind to blue.", ["color"], lambda _: "1|blue", verifier=lambda _: "0")
        self.assertNotEqual(a.kind, "statement")
        self.assertFalse(story.question("아 아니다 열쇠 빨간 상자에 있더라"))
        self.assertTrue(story.question("열쇠가 어느 상자에 있더라"))
        a = analyze("I never said my color was red.", ["color", "handle"], lambda _: "0")
        self.assertEqual(a.reason, "excluded")
        # A named field stays under review instead of becoming a story.
        a = analyze("I changed my color.", ["color", "handle"], lambda _: "1")
        self.assertEqual(a.reason, "change_unresolved")


class ActionAnswerTest(unittest.TestCase):
    def test_a_bare_verb_keeps_its_object(self):
        from game_ai.story import _with_object
        told = ["Greta has a daughter Odile who keeps the old lighthouse and sings"]
        self.assertEqual(_with_object("keeps", "what does Greta's daughter do?", told), "keeps the old lighthouse")
        self.assertEqual(_with_object("Odile", "who keeps the lighthouse?", told), "Odile")
        self.assertEqual(_with_object("fisherman", "what does he do?", ["he is a fisherman"]), "fisherman")
