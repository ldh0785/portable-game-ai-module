"""Regression checks for scoped holds, selective review and retrieval diagnostics."""
import tempfile
import unittest
from pathlib import Path
from contextlib import closing
from unittest.mock import Mock

from game_ai import story, recall
from game_ai.memory import MemoryDialogue
from game_ai.speech import Persona
from game_ai.memory_flow import analyze, Analysis, verify_candidate
from tests.test_story import KEY, WHO, begin


class ReviewTests(unittest.TestCase):
    def test_rejected_named_change_survives_restart_as_hold(self):
        with tempfile.TemporaryDirectory() as root:
            path = Path(root) / "test.sqlite"
            text = "My favorite genre changed to folk."
            route = analyze(text, ["favorite genre"], lambda _: "1|folk", verifier=lambda _: "0")
            self.assertEqual(route.reason, "change_unresolved")
            self.assertFalse(route.candidate)
            with closing(MemoryDialogue(path)) as chat:
                chat.save_memory(KEY, "favorite genre", "jazz", 0)
                chat.save_memory(KEY, "hobby", "chess", 0)
                turn = chat.begin(*KEY[:2], WHO, "", text, 2, analysis=route)
                chat.settle(turn, "Fine.", 3)
            with closing(MemoryDialogue(path)) as chat:
                values = chat.memory_context(KEY, 4)["player_claims"]
                self.assertEqual(values, {"hobby":"chess"})
                question = "What is my favorite genre?"
                route = analyze(question, ["favorite genre"], self.fail)
                turn = chat.begin(*KEY[:2], WHO, "", question, 5, analysis=route)
                self.assertNotIn("jazz", str(turn.messages))
                self.assertNotIn("jazz", chat.settle(turn, "You like jazz.", 6).line)
                self.assertFalse(chat.changes(("town", *KEY[1:]), 6))
                self.assertEqual(chat.memory_context(KEY, 86403)["player_claims"]["favorite genre"], "jazz")

    def test_uncertain_value_is_never_written(self):
        route = Analysis("change", "I switched to Jet.", "favorite genre", "Jet")
        self.assertFalse(verify_candidate(route, lambda _: "0").label)
        held = verify_candidate(route, lambda _: "2")
        self.assertEqual(held.label, "favorite genre")
        self.assertFalse(held.value)
        self.assertFalse(held.candidate)

    def test_explicit_alias_and_model_outage(self):
        a = Analysis("change", "My title changed to Courier.", "rank", "Courier")
        r = verify_candidate(a, Mock(side_effect=OSError()), aliases={"rank":["title"]})
        self.assertEqual(r.reason, "change_unresolved")

    def test_implicit_habit_and_no_private_profile(self):
        a = analyze("매일 주로 구름차를 마셔.", ["즐겨 마시는 음료"], lambda _: "1|구름차",
                    verifier=lambda _: "1")
        self.assertTrue(a.candidate)
        self.assertFalse(analyze("친구가 늘 구름차를 마셔.", ["음료"], self.fail).candidate)
        self.assertEqual(analyze("그 도시의 별칭 좀.", ["음료"], self.fail).kind, "question")

    def test_korean_boundaries(self):
        line = "새로 거주 지역을 연두 지역으로 옮겼어."
        self.assertEqual(analyze(line, ["거주 지역"], lambda _: "1|연두 지역").value, "연두 지역")
        self.assertEqual(analyze(line, ["거주 지역"], lambda _: "1|연두 지역",
                                 suffixes={"거주 지역": ["지역"]}).value, "연두")
        clauses = recall.roles("지수가 은호에게 편지를 보내고 하늘이는 소포를 받았다.")
        self.assertEqual(clauses[0]["recipient"], "은호")
        self.assertEqual(clauses[0]["predicate"], "보내고")
        self.assertEqual(clauses[-1]["object"], "소포")

    def test_skip_only_simple_evidence(self):
        t = dict(evidence=[{"text":"Marin sings."}])
        self.assertEqual(recall.review(t, "Who sings?", "Marin", self.fail)[1],"low_risk")
        model = Mock(return_value="OK")
        for item in [dict(t,flags=["condition"]),dict(t,roles=[{"recipient":"Ren"}]),dict(t,links=["Ren"])]:
            self.assertEqual(recall.review(item, "Who?", "Marin", model)[1], "confirmed")
        self.assertEqual(recall.review(t,"Who?", "Marin", model, selective=False)[1],"confirmed")
        self.assertEqual(model.call_count,4)

    def test_diagnostics_do_not_retain_text_or_cross_scope(self):
        with closing(MemoryDialogue(grounded=True)) as chat:
            chat.settle(begin(chat,"Aster repairs clocks.",1), "Fine.",2)
            turn=begin(chat,"Who repairs clocks?",3)
            data=chat.search_diagnostics(KEY)
            self.assertEqual(data["selected"],1)
            self.assertNotIn("Aster",str(data))
            self.assertFalse(chat.search_diagnostics(("town",*KEY[1:])))
            chat.settle(turn,"Aster.",4)
            begin(chat,"A new topic.",5)
            self.assertFalse(chat.search_diagnostics(KEY))

    def test_recheck_requires_independent_span_agreement(self):
        a = Analysis("change", "My club changed to Mist.", "club", "Mist")
        for name in ("Mist", "mist", "unknown", "0"):
            model = Mock(side_effect=["", "0", name])  # what the words are, the whole claim, the value again
            result = verify_candidate(a, model)
            self.assertEqual(result.candidate, name == "Mist")
            self.assertNotIn('"value"', model.call_args.args[0][-1][1])
            if not result.candidate:
                self.assertEqual(result.reason, "change_unresolved")

    def test_group_event_never_rechecked_as_personal(self):
        a = Analysis("change", "We switched buses to LineFive.", "hometown", "LineFive")
        model = Mock(return_value="0")
        self.assertFalse(verify_candidate(a, model).candidate)
        model.assert_called_once()


class UndoTests(unittest.TestCase):
    FIELD = "favorite genre"

    def cancel(self, text="Cancel that favorite genre change.", reply="0", **kw):
        return analyze(text, [self.FIELD, "hobby"], lambda _: reply, **kw)

    def talk(self, chat, route, now, key=KEY):
        turn = chat.begin(*key[:2], WHO, "", route.text, now, analysis=route)
        chat.settle(turn, "Fine.", now)
        return turn

    def values(self, chat, now=9, key=KEY):
        return chat.memory_context(key, now)["player_claims"]

    def test_withdrawal_is_routed_without_a_value(self):
        for text, label in (("Cancel that favorite genre change.", self.FIELD),
                            ("I take back what I said about changing my hobby.", "hobby"),
                            ("취미 바꾼 건 없던 일로 해 줘.", "취미"), ("취미 바꿨다는 말 철회할게.", "취미")):
            a = analyze(text, [self.FIELD, "hobby", "취미"], lambda _: "0")
            self.assertEqual((a.kind, a.label, a.value, a.reason), ("change", label, "", "change_cancelled"), text)
        for text in ("My hobby party was cancelled.", "The parade was cancelled.", "취미 모임 취소됐어.",
                     "소풍이 취소됐대.", "Should I cancel my hobby change?", "내 친구가 취미 바꾼 거 취소했대.",
                     "취미 바꾼 거 취소하고 싶어.", "취미 장기로 바꿀까 고민 중인데 아직 그대로야."):
            self.assertNotEqual(analyze(text, ["hobby", "취미"], lambda _: "0").reason, "change_cancelled", text)

    def test_cancel_drops_an_unapproved_change(self):
        with closing(MemoryDialogue()) as chat:
            chat.save_memory(KEY, self.FIELD, "jazz", 0)
            token = chat.stage(KEY, Analysis("change", "It is folk now.", self.FIELD, "folk"), 1)
            self.assertNotIn(self.FIELD, self.values(chat, 1))
            self.talk(chat, self.cancel(), 2)
            self.assertEqual(self.values(chat), {self.FIELD: "jazz"})
            with self.assertRaises(ValueError):
                chat.resolve_change(KEY, token, 3, approve=True)

    def test_cancel_after_approval_waits_for_the_host(self):
        other = (KEY[0], "someone-else", KEY[2])
        with tempfile.TemporaryDirectory() as root:
            path = Path(root) / "undo.sqlite"
            with closing(MemoryDialogue(path)) as chat:
                for key in (KEY, other):
                    chat.save_memory(key, self.FIELD, "jazz", 0)
                    chat.save_memory(key, self.FIELD, "folk", 1, version=chat.entries(key, 1)[0]["version"])
            with closing(MemoryDialogue(path)) as chat:
                self.talk(chat, self.cancel(), 2)
                self.assertEqual(chat.entries(KEY, 3)[0]["value"], "folk")
                self.assertFalse(self.values(chat, 3))
                change = chat.changes(KEY, 3)[0]
                self.assertEqual(change["value"], "jazz")
                chat.resolve_change(KEY, change["token"], 3, approve=True)
                self.assertEqual(self.values(chat), {self.FIELD: "jazz"})
                self.assertEqual(self.values(chat, key=other), {self.FIELD: "folk"})

    def test_cancel_without_history_keeps_the_value(self):
        with closing(MemoryDialogue()) as chat:
            chat.save_memory(KEY, self.FIELD, "jazz", 0)
            self.talk(chat, self.cancel(), 1)
            self.assertEqual(self.values(chat), {self.FIELD: "jazz"})
            # An old, settled change is not what a bare cancellation refers to.
            chat.save_memory(KEY, self.FIELD, "folk", 2, version=chat.entries(KEY, 2)[0]["version"])
            self.talk(chat, self.cancel(), 86500)
            self.assertEqual(self.values(chat, 86501), {self.FIELD: "folk"})

    def test_rejected_return_uses_only_a_named_previous_value(self):
        for text, restored in (("My favorite genre went back to jazz.", True),
                               ("My favorite genre went back to opera.", False)):
            with closing(MemoryDialogue()) as chat:
                chat.save_memory(KEY, self.FIELD, "jazz", 0)
                chat.save_memory(KEY, self.FIELD, "folk", 1, version=chat.entries(KEY, 1)[0]["version"])
                value = text.split()[-1].strip(".")
                route = self.cancel(text, "1|" + value, verifier=lambda _: "0")
                self.assertEqual(route.reason, "change_unresolved")
                self.talk(chat, route, 2)
                change = chat.changes(KEY, 3)[0]
                self.assertEqual(change["value"], "jazz" if restored else "")
                self.assertFalse(self.values(chat, 3))

    def test_value_is_never_cut_out_of_another_word(self):
        labels = ["좋아하는 음료", "별명"]
        a = analyze("별명 바꾼 거 무를래, 계속 깍두기 할래.", labels, lambda _: "2|무", verifier=lambda _: "1")
        self.assertFalse(a.candidate)
        a = analyze("별명을 사서로 바꿨어.", labels, lambda _: "2|서", verifier=lambda _: "1")
        self.assertFalse(a.candidate)
        a = analyze("별명은 무야.", labels, lambda _: "2|무", verifier=lambda _: "1")
        self.assertEqual(a.value, "무")
        a = analyze("별명은 도로 약사로 돌아갔어.", labels, lambda _: "2|도로 약사", verifier=lambda _: "1")
        self.assertEqual(a.value, "약사")
        with closing(MemoryDialogue()) as chat:
            chat.save_memory(KEY, "별명", "깍두기", 0)
            chat.stage(KEY, Analysis("change", "별명 도토리로 바꿨어.", "별명", "도토리"), 1)
            self.talk(chat, analyze("별명 바꾼 거 무를래, 계속 깍두기 할래.", labels, lambda _: "2|무"), 2)
            self.assertEqual(self.values(chat), {"별명": "깍두기"})

    def test_short_field_name_only_for_a_withdrawn_change(self):
        labels = ["좋아하는 음료", "별명"]
        a = analyze("음료 바꿨다고 한 거 없던 일로 해 줘.", labels, lambda _: "0")
        self.assertEqual((a.label, a.reason), ("좋아하는 음료", "change_cancelled"))
        for text, fields in (("음료 주문한 거 취소해 줘.", labels), ("음료 취소해 줘.", labels),
                             ("음료 바꾼 거 취소야.", ["좋아하는 음료", "싫어하는 음료"])):
            self.assertNotEqual(analyze(text, fields, lambda _: "0").reason, "change_cancelled", text)

    def test_correction_with_a_new_value(self):
        for text, value in (("I got my hobby wrong, it's chess, not checkers.", "chess"),
                            ("취미 잘못 말했어, 바둑 아니고 장기야.", "장기"),
                            ("아까 취미 잘못 말했어, 바둑 아니고 장기야.", "장기")):
            a = analyze(text, ["hobby", "취미"], lambda _, v=value, t=text: ("2|" if "취미" in t else "1|") + v,
                        verifier=lambda _: "1")
            self.assertTrue(a.candidate, text)
            self.assertEqual((a.kind, a.value), ("change", value))

    def test_forget_and_reset_remove_the_previous_value(self):
        with closing(MemoryDialogue()) as chat:
            for wipe in (lambda: chat.forget(KEY, chat.entries(KEY, 2)[0]["version"]), lambda: chat.reset(KEY)):
                chat.save_memory(KEY, self.FIELD, "jazz", 0)
                chat.save_memory(KEY, self.FIELD, "folk", 1, version=chat.entries(KEY, 1)[0]["version"])
                wipe()
                self.assertFalse(chat.db.execute("SELECT * FROM memory_previous").fetchall())


class OwnershipTests(unittest.TestCase):
    """A field name in a question about someone else must not open the speaker's record."""
    LABELS = ["취미", "좋아하는 간식", "hobby", "favorite snack"]

    def route(self, text):
        return analyze(text, self.LABELS, lambda _: "0")

    def test_someone_else(self):
        for text in ("수아 취미 뭔지 알아?", "수아가 좋아하는 간식 뭐야?", "무진 씨 취미가 뭐예요?",
                     "촌장님은 취미가 뭐예요?", "Kestrel7 취미 뭐야?", "혹시 수아가 자기 취미 뭐라고 했어?",
                     "Do you know Mina's hobby?", "What is the hobby of Mina?", "Does Mina have a hobby?",
                     "What is the guild leader's favorite snack?", "what is PilotD hobby?", "준서 취미 알아?", "Has Mina told you a hobby?", "what hobby is Mina into?",
                     "What's Mina's all-time favorite snack?"):
            result = self.route(text)
            self.assertEqual((result.kind, result.label, result.reason), ("question", "", "no_match"), text)

    def test_speaker(self):
        for text in ("혹시 내 취미 뭐였지?", "취미가 뭐랬더라 내가?", "아까 말한 취미 뭐게?", "요즘 취미가 뭐라고 했지?",
                     "낚시가 취미 맞지?", "선생님, 제 취미가 뭐였죠?", "내가 좋아하는 간식 뭐야?",
                     "What's my hobby?", "What hobby did I mention?", "나한테 취미 있댔잖아 뭐였지?", "Has anyone told you my hobby?", "What's that hobby of mine?", "What hobby is good for me?", "Mina, what's my hobby?",
                     "Did I tell you my favorite snack?", "My hobby is chess, right?"):
            self.assertTrue(self.route(text).label, text)

    def test_saving_own_field_keeps_what_was_told_about_others(self):
        with closing(MemoryDialogue(grounded=True)) as chat:
            for now, text in enumerate(("수아 취미는 드럼이래", "Mina's hobby is drumming."), 1):
                begin(chat, text, now)
            chat.save_memory(KEY, "취미", "바둑", 3)
            chat.save_memory(KEY, "hobby", "chess", 3)
            for question, text in (("수아 취미 뭐랬지?", "수아 취미는 드럼이래"),
                                   ("What is Mina's hobby?", "Mina's hobby is drumming.")):
                trace = chat.story_trace(KEY, question, 4)
                self.assertEqual([e["text"] for e in trace["evidence"]], [text])
            begin(chat, "길드장 취미가 연극이라던데", 4)
            for question in ("수아 취미 뭐랬지?", "PilotB 취미 뭔지 알아?"):
                evidence = str(chat.story_trace(KEY, question, 4)["evidence"])
                self.assertEqual(("드럼" in evidence, "연극" in evidence), ("수아" in question, False))
            version = next(r["version"] for r in chat.entries(KEY, 4) if r["label"] == "취미")
            chat.save_memory(KEY, "취미", "드럼", 5, version=version)
            self.assertFalse(chat.story_trace(KEY, "수아 취미 뭐랬지?", 6)["evidence"])

    def test_hearsay_never_becomes_the_speakers_fact(self):
        for text in ("수아 취미는 드럼이래", "무진 씨 취미는 바둑이래요.", "Mina's hobby is drumming."):
            result = analyze(text, self.LABELS, lambda _: ("1" if "취미" in text else "3") + "|드럼")
            self.assertFalse(result.candidate, text)
        for text, value in (("내 취미는 노래야", "노래"), ("내 취미는 드럼이야", "드럼"), ("내 새 취미는 빨래야", "빨래")):
            self.assertEqual(analyze(text, self.LABELS, lambda _: "1|" + value).value, value, text)


class CasualReportTests(unittest.TestCase):
    """Players often drop the subject. Such a line needs an independent check before storage."""
    LABELS = ["고향", "키우는 동물", "hometown", "pet"]

    def route(self, text, reply, verdict="1"):
        def verifier(messages):
            # One check asks for a letter, the others for 1 or 0.
            return ("A" if verdict == "1" else "B") if "Choose one letter" in messages[0][1] else verdict
        return analyze(text, self.LABELS, lambda _: reply, verifier=verifier)

    def test_dropped_subject(self):
        for text, reply, value in (("태어난 데는 여수고 학교도 거기서 다녔어", "1|여수", "여수"),
                                   ("집에서 고양이 키우는데 말을 안 들어", "2|고양이", "고양이"),
                                   ("born and raised in Oslo", "3|Oslo", "Oslo"),
                                   ("my pet is a ferret and he bites", "4|ferret", "ferret")):
            self.assertEqual(self.route(text, reply).value, value, text)

    def test_rejected_line_stays_conversation(self):
        for text, reply in (("시장에서 고양이 한 마리를 봤어", "2|고양이"), ("some sailor grew up in Oslo", "3|Oslo")):
            result = self.route(text, reply, "0")
            self.assertEqual((result.kind, result.label, result.reason), ("statement", "", "no_match"), text)

    def test_never_stored_without_a_check(self):
        result = analyze("born and raised in Oslo", self.LABELS, lambda _: "3|Oslo")
        self.assertFalse(result.candidate)

    def test_reports_and_other_people_do_not_reach_the_model(self):
        for text in ("길드장은 여수에서 태어나고 자랐다던데", "주인공이 고양이를 키우는 소설을 읽었어", "I heard he was raised in Oslo",
                     "my sister was born in Oslo and she loves it"):
            result = analyze(text, self.LABELS, lambda _: self.fail(text), verifier=lambda _: self.fail(text))
            self.assertFalse(result.candidate, text)

    def test_ended_preference_and_the_food_named_ramyeon(self):
        labels = ["좋아하는 음식", "못 먹는 음식"]
        result = analyze("국수는 이제 질렸다 진짜", labels, lambda _: "2|국수", verifier=lambda _: "1")
        self.assertFalse(result.candidate)
        result = analyze("좋아하는 음식은 라면이야", labels, lambda _: "1|라면", verifier=lambda _: "1")
        self.assertEqual(result.value, "라면")
        self.assertEqual(analyze("비싼 거라면 사지 마", labels, lambda _: "0").kind, "hypothetical")

    def test_date_is_never_cut(self):
        for reply in ("1|21", "1|6월", "1|6월 21일"):
            result = analyze("내 생일은 6월 21일이야", ["생일"], lambda _: reply)
            self.assertEqual(result.value, "6월 21일", reply)


class ImpliedFactTests(unittest.TestCase):
    """The second reading may only propose. Two differently worded checks guard storage."""
    LABELS = ["직업", "키우는 동물", "job", "pet"]

    def route(self, text, implied, letter, claim="아니요"):
        def verifier(messages):
            system = messages[0][1]
            if "Choose one letter" in system:
                return letter
            return claim if system.startswith(("게임 캐릭터", "Read one chat line")) else "0"
        def complete(messages):
            return implied if "tells or implies" in messages[0][1] else "0"
        return analyze(text, self.LABELS, complete, verifier=verifier)

    def test_letter_decides(self):
        text = "우리 집 고양이가 벽지를 다 뜯었어"
        self.assertEqual(self.route(text, "2|고양이", "A").value, "고양이")
        self.assertEqual(self.route(text, "2|고양이", "B", "예").value, "고양이")
        self.assertFalse(self.route(text, "2|고양이", "B").candidate)
        self.assertFalse(self.route(text, "2|고양이", "D", "예").candidate)

    def test_failure_keeps_the_original_route(self):
        result = self.route("시장에서 고양이 한 마리를 봤어", "2|고양이", "B")
        self.assertEqual((result.kind, result.label, result.reason), ("statement", "", "no_match"))

    def test_answer_after_own_question(self):
        self.assertEqual(self.route("손이 거칠지? 목수라서 그래", "1|목수", "A").value, "목수")
        self.assertEqual(self.route("내 직업 뭐야?", "1|직업", "A").kind, "question")

    def test_other_people_never_reach_the_second_reading(self):
        for text in ("우리 이모는 목수로 일하고 있어", "소설 주인공이 고양이를 키우더라", "미나 씨는 목수로 일해요",
                     "오늘은 고양이 한번 안아 봤어"):
            self.assertFalse(self.route(text, "1|목수" if "목수" in text else "2|고양이", "A").candidate, text)

    def test_counter_is_not_part_of_a_name(self):
        self.assertEqual(self.route("오리 세 마리랑 같이 살고 있어", "2|오리 세 마리", "A").value, "오리")


class AskingTests(unittest.TestCase):
    """Chat players drop question marks and ask in roundabout ways."""
    LABELS = ["고향", "탈것 이름", "hometown", "pet"]

    def ask(self, text, *replies):
        left = list(replies)
        return analyze(text, self.LABELS, lambda _: left.pop(0), verifier=lambda _: "0")

    def test_questions_without_a_question_mark(self):
        for text in ("내 고향 어디게", "내 고향 이름 한번 대 봐", "내 고향이 어디냐고", "제 고향 아시죠", "내 고향 어디라고 적어야 돼", "내 고향 어디랬지",
                     "guess my hometown", "bet you forgot my hometown", "what hometown did i tell you"):
            result = self.ask(text)
            self.assertEqual((result.kind, result.reason), ("question", "literal"), text)

    def test_statements_stay_statements(self):
        for text in ("guess what, i moved here", "i guess im from the north", "뭐든 잘 먹는 편이야",
                     "저기 뭐 파는 가게", "내 고향은 봉화야 꼭 기억하세요", "when i was small we had a boat", "you know what i got a ferret"):
            self.assertFalse(story.asks(text), text)

    def test_second_reading_needs_the_speaker(self):
        self.assertEqual(self.ask("제 말을 부를 땐 뭐라고 불러야 하죠?", "0", "2").label, "탈것 이름")
        self.assertEqual(self.ask("다리는 어디로 옮겼대?", "0").reason, "no_match")

    def test_nobodys_record(self):
        for text in ("요즘 인기 있는 동네가 어디예요?", "당신 고향이 어딘데", "which pet sells best in this town", "what do you keep at home?", "guess what Selma has for a pet"):
            result = self.ask(text, "1")
            self.assertEqual((result.label, result.reason), ("", "no_match"), text)

    def test_recalling_a_supplied_value_is_not_a_promise(self):
        who = Persona("guide", "Guide", ("Hello",))
        for answer, status in (("Leeds, if I remember correctly!", "said"),
                               ("Leeds. I saved it for you.", "memory_repaired"),
                               ("Leeds, I'll remember that!", "memory_repaired")):
            with closing(MemoryDialogue(grounded=True)) as chat:
                chat.save_memory(("w", "p", "guide"), "hometown", "Leeds", 0, days=1)
                text = "what is my hometown?"
                turn = chat.begin("w", "p", who, "", text, 1, analysis=Analysis("question", text, "hometown", reason="literal"))
                reply = chat.settle(turn, answer, 2)
                self.assertEqual(reply.status, status, answer)
                self.assertIn("Leeds", reply.line)
                self.assertNotRegex(reply.line, "saved|I'll")
