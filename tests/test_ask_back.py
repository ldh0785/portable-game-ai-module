"""Asking back: names that end like a copula, and questions nobody could follow."""
import unittest

from game_ai import Live, memory_service
from game_ai.memory import _asks_back
from game_ai.memory_flow import analyze, name_forms, unclear


class Model:
    """Answers extraction with `field`, and every spoken line with `line`."""
    def __init__(self, extract, line):
        self.extract, self.line, self.asked = extract, line, 0

    def complete(self, messages):
        system = messages[0][1]
        if "has to ask back" in system:
            self.asked += 1
            return self.line
        if "Fields:" in system or "Details:" in messages[-1][1]:
            return self.extract
        return "1" if "Return only 1" in system or "only 1 if" in system else "그렇군요."


PERSONA = dict(voice="시장 할머니", lines=["왔어?"], fallback="그건 나도 몰라.", language="ko")


class AskBackTest(unittest.TestCase):
    def talk(self, live, text, now):
        reply = live.talk(dict(world="w", player="p", speaker="n", persona=PERSONA, text=text, now=now))
        return reply.get("result") or reply

    def test_name_forms(self):
        for text, value, forms in (("딸 이름은 봄이야", "봄", ("봄이", "봄")), ("딸 이름은 봄이야", "봄이", ("봄이", "봄")),
                                   ("딸 이름은 봄이예요", "봄", ("봄이",)), ("딸 이름은 봄입니다", "봄", ()),
                                   ('딸 이름은 "봄"이야', "봄", ()), ("딸 이름은 하영이야", "하영", ()),
                                   ("딸 이름은 유나야", "유나", ())):
            self.assertEqual(name_forms(text, "딸 이름", value), forms, text)
        self.assertEqual(name_forms("별명은 곰이야", "별명", "곰"), ())

    def test_name_is_settled_by_the_answer(self):
        for answer, kept in (("그냥 봄이요", "봄"), ("봄이 맞아", "봄이"), ("응", "봄이"), ("외자예요", "봄")):
            with self.subTest(answer):
                service = memory_service()
                live = Live(service, Model("1|봄", '이름이 "봄이"야, 아니면 "봄"이야?'), fields=["딸 이름"], save="auto")
                first = self.talk(live, "우리 딸 이름은 봄이야", 100)
                self.assertEqual(first["status"], "said")
                self.assertEqual(first["ask"]["options"], ("봄이", "봄"))
                self.talk(live, answer, 105)
                key = ("w", "p", "n")
                self.assertEqual([r["value"] for r in service.chat.entries(key, 106)], [kept])
                service.close()

    def test_somebody_elses_hometown(self):
        """The verifier says yes to everything here. Percy's hometown is still not the player's."""
        answers = lambda m: "1|Harrow" if "Fields" in m[0][1] or m[-1][1].startswith("Old") else "A"
        found = analyze("Old Percy is a walking map, he came from Harrow", ["hometown"], answers, verifier=lambda m: "A")
        self.assertFalse(found.candidate)

    def test_a_shared_day_is_not_a_scene(self):
        turns = []
        found = analyze("Where did we go on the first day?", ["school"], lambda m: turns.append(m) or "0")
        self.assertFalse(found.label or unclear(found) or any("describing a scene" in m[0][1] for m in turns))

    def test_somebody_i_told_about_reaches_the_story(self):
        for text in ("The woman I called an icebox, what does she do?", "That man I told you about, where does he live?"):
            found = analyze(text, ["job"], lambda m: "1")
            self.assertEqual((found.kind, found.reason, found.label), ("question", "no_match", ""), text)

    def test_relatives_in_the_scene_and_relatives_asked_about(self):
        reads = lambda m: "1" if "describing a scene" in m[0][1] else "0"
        self.assertEqual(analyze("Who would I run to if my father threw me out?", ["favorite uncle"], reads).label, "favorite uncle")
        for text in ("What does my mother like to cook?", "when is my sister's birthday?", "Where does my father work?",
                     "Tell me what my brother does", "What did my mother say to him?", "제 누나는 뭘 무서워할까요?", "저희 엄마는 뭘 잘 드실까요?"):
            self.assertEqual(analyze(text, ["favorite uncle", "recipe"], lambda m: "1").label, "", text)

    def test_one_syllable_with_a_polite_ending(self):
        found = analyze("제 딸 이름은 강입니다", ["딸 이름"], lambda m: "1|강", verifier=lambda m: "1")
        self.assertEqual((found.candidate, found.value), (True, "강"))

    def test_a_good_line_in_an_odd_shape_is_kept(self):
        for line, kept in (('그 이름, "봄이"인가, "봄"인가.', '그 이름, "봄이"인가, "봄"인가.'),
                           ('봄이냥? 아니면 그냥 "봄"이냥?', '"봄이"냥? 아니면 그냥 "봄"이냥?'),
                           ("봄이든 봄이든, 돈이 될 거냐?", "")):
            self.assertEqual(_asks_back(line, ("봄이", "봄")), kept)

    def test_bad_line_still_names_both(self):
        service = memory_service()
        live = Live(service, Model("1|봄", "봄이래, 아니면 봄이래?"), fields=["딸 이름"], save="auto")
        self.assertEqual(self.talk(live, "우리 딸 이름은 봄이야", 100)["answer"], "봄이? 봄?")
        service.close()

    def test_unclear_question_asks_once(self):
        service = memory_service()
        model = Model("0", "응? 뭘 말하는 거야?")
        live = Live(service, model, fields=["딸 이름", "취미"], save="auto")
        self.assertEqual(self.talk(live, "나 어디 가면 뭐부터 하게?", 100)["answer"], "응? 뭘 말하는 거야?")
        self.assertNotIn("ask", self.talk(live, "나 어디 가면 뭐부터 하냐고?", 105))
        self.assertEqual(model.asked, 1)
        service.close()


if __name__ == "__main__":
    unittest.main()
