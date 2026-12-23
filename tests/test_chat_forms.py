"""Ways of speaking that broke memory in the 480-turn Korean and English run of 2026-12-23."""

import unittest

from game_ai import memory_service, ownership, story
from game_ai.memory import _ERRAND
from game_ai.speech import Persona
from game_ai.memory_flow import amends, analyze, classify, plans


class FormTest(unittest.TestCase):
    def test_a_question_with_again_is_not_a_change(self):
        for text in ("whats my major again", "what's my major again"):
            self.assertEqual((classify(text), amends(text, ["major"])), ("question", ""))
        self.assertEqual(amends("my guild is back to Foxes again", ["guild"]), "return")

    def test_an_afterthought_does_not_hide_the_question(self):
        self.assertEqual(classify("케이크를 며칠에 받으러 와야 할까요, 제 생일이요"), "question")

    def test_void_means_cancel(self):
        self.assertEqual(amends("아까 별명 바꾼다고 한 거 무효야", ["별명"]), "cancel")
        self.assertEqual(amends("별명은 없던 셈 쳐", ["별명"]), "cancel")

    def test_only_thinking_of_a_change_keeps_the_saved_value(self):
        for text, label in (("별명 새우로 바꿔볼까 싶긴 한데 아직은 아냐", "별명"),
                            ("thinking of changing my nickname to Comet, haven't done it", "nickname")):
            with self.subTest(text=text):
                found = analyze(text, [label], lambda m: "1|새우" if "새우" in text else "1|Comet", verifier=lambda m: "1")
                self.assertEqual((found.candidate, found.reason), (False, "excluded"))
        for text in ("I just changed my nickname, might regret it", "별명 바꿨어, 고민 많이 했지"):
            self.assertFalse(plans(text), text)

    def test_a_named_player_is_someone_else(self):
        self.assertTrue(ownership.other_owner("Mina42 고향 좀 알려줘", ("고향",), question=True))
        self.assertFalse(ownership.other_owner("pls 고향 좀 알려줘", ("고향",), question=True))
        self.assertFalse(ownership.other_owner("저 무슨 알레르기 있다고 했죠?", ("알레르기",), question=True))

    def test_asking_what_to_do_is_not_about_the_profile(self):
        self.assertTrue(_ERRAND.search("where do i post a parcel?"))
        for text in ("where do i live?", "where do i come from?", "what do i drink?"):
            self.assertFalse(_ERRAND.search(text), text)

    def test_events_with_they_and_i(self):
        found = analyze("they were out of plums so i got pears", ["job"], lambda m: "0", verifier=lambda m: "0")
        self.assertEqual((found.kind, found.reason), ("statement", "no_match"))
        found = analyze("약국 주인 아들이 화가 준서인데 준서 여자친구는 무용수래", ["직업"], lambda m: "0", verifier=lambda m: "0")
        self.assertEqual((found.kind, found.reason), ("statement", "no_match"))

    def test_the_adjective_describes_the_fan(self):
        found = analyze("im a big Rusty Otters fan, my favorite team", ["favorite team"], lambda m: "1|big Rusty Otters", verifier=lambda m: "1")
        self.assertEqual(found.value, "Rusty Otters")

    def test_corrections_that_share_no_word(self):
        self.assertTrue(story._same_slot("the market opens on wednesday", "oops i misread it, its friday"))
        self.assertTrue(story._same_slot("장은 수요일에 서", "아 잘못 봤네, 금요일이래"))
        self.assertFalse(story._same_slot("the market opens on friday", "yes, friday"))
        self.assertFalse(story._same_slot("the boat is red", "it leaves on friday"))

    def test_a_plain_question_keeps_every_story_line(self):
        service = memory_service()
        self.addCleanup(service.close)
        chat, key = service.chat, ("w", "p", "guide")
        chat.save_memory(key, "hobby", "chess", 10)
        rows = [(1, "they said the ferry leaves at five", ""), (2, "captain says fog, so its nine now", "")]
        self.assertEqual(chat._about_owner(key, rows, "when does the ferry actually go?", 20), rows)
        self.assertEqual(chat._about_owner(key, rows, "what is Mina's hobby?", 20), [])

    def test_the_fields_own_verb_is_enough(self):
        from game_ai.memory_flow import _does_it, _stems
        self.assertEqual(_stems("배우는 악기"), {"배우", "배워"})
        self.assertEqual(_stems("응원하는 팀"), {"응원하", "응원해"})
        self.assertEqual(_stems("즐겨 마시는 음료"), {"마시", "마셔"})
        yes = [("저는 북극곰을 응원해요", "응원하는 팀", "북극곰"), ("피리를 배우러 다녀요", "배우는 악기", "피리"),
               ("그건 관두고 이제 해금 배워", "배우는 악기", "해금"), ("나는 녹차를 자주 마셔", "즐겨 마시는 음료", "녹차")]
        no = [("민수가 피리를 배워", "배우는 악기", "피리"), ("피리를 배우고 싶어", "배우는 악기", "피리"),
              ("피리를 배우던 때가 있었지", "배우는 악기", "피리"), ("언젠가 피리를 배우려고", "배우는 악기", "피리"),
              ("옆집 애는 피리를 배운대", "배우는 악기", "피리"), ("오늘 녹차를 마셔 봤어", "즐겨 마시는 음료", "녹차"),
              ("피리를 배우지 않아", "배우는 악기", "피리"), ("피리를 배우면 어떨까", "배우는 악기", "피리")]
        for text, label, value in yes:
            self.assertTrue(_does_it(text, label, value), text)
        for text, label, value in no:
            self.assertFalse(_does_it(text, label, value), text)

    def test_the_second_reading_trusts_it_too(self):
        found = analyze("피리를 배우러 다녀요", ["배우는 악기"], lambda m: "1|피리", verifier=lambda m: "0")
        self.assertEqual((found.label, found.value), ("배우는 악기", "피리"))

    def test_a_one_syllable_field_is_a_whole_word(self):
        from game_ai.memory import _matches
        self.assertFalse(_matches("키", "우리 집에서 난초 키워"))
        self.assertTrue(_matches("키", "내 키가 몇이랬지"))

    def test_a_field_name_is_not_a_trigger_word(self):
        for text, label, value in (("My wish is to climb a volcano.", "wish", "climb a volcano"),
                                   ("new wish, i want to open a cafe now", "wish", "open a cafe"),
                                   ("취미로 옛날 우표를 모아요", "모으는 것", "옛날 우표"),
                                   ("my teacher is Nora Bell, kind lady", "teacher", "Nora Bell"),
                                   ("저를 가르치신 스승님 성함은 강이든이에요", "스승 이름", "강이든")):
            with self.subTest(text=text):
                found = analyze(text, [label], lambda m: "1|" + value, verifier=lambda m: "1" if "new wish" in text else "0")
                self.assertEqual((found.candidate, found.value), (True, value))
        self.assertFalse(analyze("wish it would rain", ["wish"], lambda m: "1|rain", verifier=lambda m: "1").candidate)
        self.assertFalse(analyze("my teacher is strict", ["teacher"], lambda m: "1|strict", verifier=lambda m: "0").candidate)
        for text in ("maybe my wish is silly", "I wish my teacher was kinder"):
            self.assertFalse(analyze(text, ["wish", "teacher"], lambda m: "1|silly", verifier=lambda m: "0").candidate, text)

    def test_numbers_in_words(self):
        from game_ai.memory_flow import _numeral, _source_value
        self.assertEqual([_numeral(w) for w in ("백칠십오", "이십", "만이천", "육십사")], [175, 20, 12000, 64])
        self.assertEqual(_source_value("키가 백칠십오로 늘었어요", "175"), "백칠십오")
        self.assertEqual(_source_value("키는 백칠십이야", "170"), "백칠십")

    def test_where_they_are_this_minute(self):
        for text in ("im on the train right now", "나 지금 지하철 안이야"):
            self.assertFalse(analyze(text, ["ride", "타는 것"], lambda m: "1|train" if "train" in text else "2|지하철",
                                     verifier=lambda m: "1").candidate, text)

    def test_a_subject_is_not_the_speakers(self):
        def says(m):
            return "yes" if "Claim" in m[-1][1] else "B"
        self.assertFalse(analyze("the old bridge collapsed, take the ferry", ["neighborhood"], lambda m: "1|old bridge", verifier=says).candidate)

    def test_questions_about_named_people_and_own_verbs(self):
        self.assertEqual(analyze("수호 여자친구는 뭐 하는 사람이야?", ["직업"], lambda m: "0").kind, "question")
        self.assertFalse(ownership.other_owner("Do you remember what I ride?", ("ride",), question=True))

    def test_one_rare_word_can_save_a_missed_line(self):
        rows = [(0, "the lantern parade is at seven", ""), (1, "no wait, they moved it to eight", "")]
        def reads(m):
            return "0" if "Lines:" in m[-1][1] else "eight"
        found = story.inspect(rows, "what time is the parade?", selector=reads, enhanced=True)
        self.assertEqual((found["answer"], len(found["evidence"])), ("eight", 2))
        picked = story.inspect(rows, "what time is the parade?", selector=lambda m: "2" if "Lines:" in m[-1][1] else "eight", enhanced=True)
        self.assertEqual((len(picked["evidence"]), picked["revised"]), (2, True))
        lost = story.inspect(rows, "what time is the parade?", selector=lambda m: "0" if "Lines:" in m[-1][1] else "NONE", enhanced=True)
        self.assertEqual(lost["evidence"], [])

    def test_scenes_about_the_speaker_reach_the_search(self):
        fields = ["신발 치수", "길드"]
        for text in ("장화를 선물하신다면 몇 짜리로 사시겠어요?", "저한테 맞는 신을 사 주시려면 몇 호를 고르셔야 할까요?"):
            asked = []

            def reads(m):
                asked.append(m[0][1])
                return "1" if m[0][1].startswith("A player asks a game character about themselves, often") else "0"
            self.assertEqual((analyze(text, fields, reads).label, len(asked)), ("신발 치수", 1), text)
        self.assertEqual(analyze("나 어디 길드원이게?", fields, lambda m: "2").label, "길드")
        self.assertEqual(analyze("내가 여기 뭐 타고 왔을까, 늘 타는 거 있잖아", ["탈것"], lambda m: "1").kind, "question")

    def test_a_past_event_is_not_a_scene(self):
        for text in ("나 무슨 색 모자 골랐게?", "제가 뭘 시켰는지 아세요?", "who do i ask if i need the ladder?", "where do i mail a letter?", "제가 무슨 꽃을 사 왔죠?"):
            asked = []
            analyze(text, ["키", "직업"], lambda m: asked.append(m[0][1]) or "0")
            self.assertFalse([a for a in asked if a.startswith("A player asks a game character about themselves, often")], text)

    def test_confirming_with_a_negative_question(self):
        self.assertEqual(analyze("형제 수 셋이라고 하지 않았나요?", ["형제 수"], lambda m: "0").label, "형제 수")

    def test_advice_and_relatives_are_not_scenes(self):
        for text in ("저는 오늘 뭘 먹으면 좋을까요?", "저한테 어떤 색이 어울릴까요?", "제 친구는 뭘 좋아할까요?", "저희 이모는 어디 사람일까요?",
                     "제가 어느 길로 가야 빠를까요?", "which color would look good on me?", "What does my friend like to eat?", "when should i come back?"):
            asked = []
            analyze(text, ["좋아하는 색", "고향"], lambda m: asked.append(m[0][1]) or "0")
            self.assertFalse([a for a in asked if a.startswith("A player asks a game character about themselves, often")], text)

    def test_a_plural_keeps_its_ending(self):
        found = analyze("I am afraid of spiders.", ["fear"], lambda m: "1|spider", verifier=lambda m: "1")
        self.assertEqual(found.value, "spiders")

    def test_a_person_not_their_nickname(self):
        self.assertEqual(story._named("달팽이", "심부름이 느린 사람은 누구였죠?", ["하민 씨는 달팽이고 서우 씨는 번개예요"]), "하민")
        self.assertEqual(story._named("snail", "who is slow?", ["Mira is a snail and Theo is an arrow"]), "Mira")
        self.assertEqual(story._named("뱃사공", "누가 노를 저어요?", ["수아 씨 동생은 뱃사공이에요"]), "뱃사공")

    def test_a_shared_pronoun_is_no_correction(self):
        lines = ["장터가 수요일에 선다던데요", "아 제가 잘못 봤어요, 금요일이에요", "책은 제가 빌렸고 지금은 다시 태오 씨가 봐요"]
        rows = [(i, t, "") for i, t in enumerate(lines)]
        found = story.inspect(rows, "장터는 무슨 요일에 서죠?", enhanced=True)
        self.assertEqual([e["index"] for e in found["evidence"]], [1, 2])

    def test_asked_twice_answered_twice(self):
        service = memory_service()
        self.addCleanup(service.close)
        chat = service.chat
        who = Persona("guide", "Guide", ("Hi",), fallback="No idea.", language="en")
        chat.save_memory(("w", "p", "guide"), "hobby", "chess", 10)
        for now in (20, 21):
            found = analyze("what is my hobby?", ["hobby"], lambda m: "1")
            turn = chat.begin("w", "p", who, "z", "what is my hobby?", now, analysis=found)
            self.assertEqual(chat.settle(turn, "You love chess.", now).line, "You love chess.")

    def test_which_of_the_two(self):
        self.assertTrue(story.asks_who("which of the two should go?"))
        self.assertFalse(story.asks_who("which of the two boats is faster?"))


if __name__ == "__main__":
    unittest.main()
