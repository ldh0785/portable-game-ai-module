"""Integration boundaries for optional grounded dialogue."""
import unittest
from contextlib import closing
from dataclasses import replace
from unittest.mock import Mock

from game_ai import recall, story
from game_ai.memory import MemoryDialogue
from game_ai.memory_evaluation import evaluate
from game_ai.memory_flow import Analysis, _described, analyze
from tests.test_story import KEY, WHO, begin


class GroundedTests(unittest.TestCase):
    def test_cache_only_valid_numbers_and_scoped(self):
        messages = [("system", "select"), ("user", '{"lines":{"1":"sample"}}')]
        model = Mock(side_effect=["999", "1", "1"])
        with closing(recall.SearchCache(1)) as cache:
            self.assertEqual(cache.select(KEY, messages, model), "999")
            self.assertFalse(cache.items)
            self.assertEqual(cache.select(KEY, messages, model), "1")
            self.assertEqual(cache.select(KEY, messages, self.fail), "1")
            cache.select(("other", *KEY[1:]), messages, model)
            self.assertEqual(len(cache.items), 1)
            self.assertEqual((cache.hits, cache.calls), (1, 3))
            self.assertNotIn("sample", str(cache.items))

    def test_story_survives_unrelated_profile_changes(self):
        with closing(MemoryDialogue(grounded=True)) as chat:
            def rows(now):
                return [r[1] for r in chat._story_rows(KEY, now)]
            def tell(text, now, chat=chat):
                chat.settle(begin(chat, text, now), "Fine.", now)
            tell("Roland the gardener took the painting.", 1)
            tell("A parade passed the Amber gate.", 2)
            self.assertEqual(len(rows(3)), 2)
            token = chat.stage(KEY, Analysis("fact", "My pet is a goldfish.", "pet", "goldfish"), 4)
            self.assertEqual(len(rows(4)), 2)
            chat.resolve_change(KEY, token, 5, approve=True)
            self.assertEqual(len(rows(5)), 2)
            # A line that repeats a profile value is hidden and never returns.
            version = chat.save_memory(KEY, "color", "Amber", 6)
            self.assertEqual(rows(6), ["Roland the gardener took the painting."])
            version = chat.save_memory(KEY, "color", "Green", 7, version=version)
            self.assertEqual(rows(7), ["Roland the gardener took the painting."])
            chat.forget(KEY, version)
            self.assertEqual(rows(8), ["Roland the gardener took the painting."])
            self.assertFalse(chat._story_rows(("town", "someone-else", WHO.id), 8))

    def test_outdated_values_never_return_as_story(self):
        from game_ai.memory import _repeats_profile
        with closing(MemoryDialogue(grounded=True)) as chat:
            chat.settle(begin(chat, "The Amber gate and the Green tower stand.", 1), "Fine.", 1)
            # Both writes happen before the next turn.
            version = chat.save_memory(KEY, "color", "Amber", 2)
            chat.save_memory(KEY, "color", "Red", 2, version=version)
            self.assertFalse(chat._story_rows(KEY, 3))
        self.assertTrue(_repeats_profile("굴은 못 먹어.", {"굴"}, ()))
        self.assertFalse(_repeats_profile("동굴에 굴뚝이 있어.", {"굴"}, ()))
        self.assertTrue(_repeats_profile("im in my old guild.", (), {"guild name"}))
        self.assertFalse(_repeats_profile("The guild hall burned down.", (), {"guild name"}))

    def test_prefetch_does_not_share_private_rows(self):
        with closing(recall.SearchCache()) as cache, closing(MemoryDialogue(
                search_cache=cache, story_selector=self.fail, grounded=True)) as chat:
            chat.settle(begin(chat, "Nia helps others.", 1), "Fine.", 1)
            q = "Who is generous?"
            a = Analysis("question", q, reason="no_match")
            job = chat.prefetch(KEY, a, 2, lambda messages: "1")
            job.result(timeout=3)
            turn = chat.begin(*KEY[:2], WHO, "square", q, 2, analysis=a)
            self.assertEqual(cache.hits, 2)  # The chosen line and the answer read from it.
            self.assertIn("Nia", str(chat.evidence(turn)))
            chat.settle(turn, "Nia", 3)
            self.assertIsNone(chat.evidence(turn))
            chat.save_memory(KEY, "nickname", "Nia", 4)
            self.assertFalse(chat.story_trace(KEY, q, 5)["evidence"])

    def ask_story(self, lines, question, *replies):
        left = list(replies)
        rows = [(i, text, []) for i, text in enumerate(lines)]
        return story.inspect(rows, question, selector=lambda _: left.pop(0), enhanced=True)

    def test_several_lines_and_an_unprompted_answer(self):
        lines = ["태식이가 문을 열었어", "날씨 좋다", "전리품은 문 연 사람이 가져갔어"]
        trace = self.ask_story(lines, "전리품 누가 가져갔어?", "1, 3", "문 연 사람", "태식이")
        self.assertEqual([e["index"] for e in trace["evidence"]], [1, 3])
        self.assertEqual(trace["answer"], "태식이")
        self.assertEqual(recall.review(trace, "q", "태식이가 가져갔대.", self.fail), ("태식이가 가져갔대.", "present"))
        self.assertEqual(recall.review(trace, "q", "보람이가 가져갔대.", self.fail), ("태식이", "corrected"))

    def test_answers_outside_the_lines_are_dropped(self):
        lines = ["Wade lent his ladder to Pippa."]
        self.assertIsNone(self.ask_story(lines, "who has it?", "1", "Hugo")["answer"])
        self.assertEqual(self.ask_story(lines, "who built it?", "1", "NONE")["answer"], "")
        self.assertIsNone(self.ask_story(lines, "is it back?", "1")["answer"])
        for reply in ("9", "1 because", "", None):
            self.assertFalse(self.ask_story(lines, "who has it?", reply)["evidence"], reply)

    def test_somebody_elses_thing_is_not_mine(self):
        lines = ["옆집 아저씨가 도베르만을 키워"]
        trace = self.ask_story(lines, "우리 집에 무슨 동물 있댔지?", "1", "NONE")
        self.assertEqual((trace["evidence"], trace["warning"]), ([], "unconfirmed"))
        with closing(MemoryDialogue(grounded=True, story_selector=self.fail)) as chat:
            chat.settle(begin(chat, "The bandit boss fights with chains.", 1), "Fine.", 1)
            q = "what do i fight with?"
            turn = chat.begin(*KEY[:2], WHO, "square", q, 2,
                              analysis=Analysis("question", q, "weapon", reason="semantic"))
            self.assertNotIn("chains", str(turn.messages))
        self.assertTrue(story.asks_event("which fruit did i end up buying?"))
        self.assertFalse(story.asks_event("where did i say i was from?"))

    def test_short_korean_name_keeps_its_ending(self):
        lines = ["길동이는 길을 반대로 알려 주고 분이는 걸어 다니는 지도야"]
        self.assertEqual(self.ask_story(lines, "길은 누구한테 물어?", "1", "분")["answer"], "분이")

    def test_other_people_stay_out_of_the_prompt(self):
        with closing(recall.SearchCache()) as cache:
            replies = ["1", "Winnie"]
            with closing(MemoryDialogue(search_cache=cache, grounded=True,
                                        story_selector=lambda _: replies.pop(0))) as chat:
                chat.settle(begin(chat, "Barney is a megaphone and Winnie is a safe.", 1), "Fine.", 1)
                q = "who can keep a secret?"
                turn = chat.begin(*KEY[:2], WHO, "square", q, 2, analysis=Analysis("question", q, reason="no_match"))
                self.assertIn("Winnie", str(turn.messages))
                self.assertNotIn("Barney", str(turn.messages))
                # Naming a remembered answer is not a promise to save it.
                self.assertEqual(chat.settle(turn, "I remember Winnie can!", 3).status, "said")

    def test_plain_talk_about_other_people_is_kept(self):
        with closing(MemoryDialogue(grounded=True)) as chat:
            told = ["재필이는 걸어 다니는 달력이야, 남의 기념일까지 다 외워",
                    "말자는 다른 사람 말이라면 다 받아 줘",
                    "Horace always thinks another person has the bigger slice",
                    "wait no its the other way around, yellow is strength"]
            for i, line in enumerate(told, 1):
                chat.settle(begin(chat, line, i * 9), "Fine.", i * 9 + 1)
            self.assertEqual([row[1] for row in chat._live_topics(KEY, 40)], told)
            for i, line in enumerate(("Another player named Daria lives in Oslo.", "다른 손님은 어부래"), 5):
                chat.settle(begin(chat, line, i * 9), "Fine.", i * 9 + 1)
            self.assertEqual(len(chat._live_topics(KEY, 60)), 4)

    def test_a_compared_person_is_not_the_speakers_record(self):
        for line, value in (("Vera is a mountain goat.", "Vera"), ("Boris is like a chimney.", "Boris")):
            route = analyze(line, ["mount name"], lambda _: "1|" + value, verifier=lambda _: "1")
            self.assertEqual((route.kind, route.value), ("statement", ""), line)
        liked = Analysis("fact", "pizza is the best thing ever", "favorite dish", "pizza")
        self.assertIs(_described(liked, ["favorite dish"], None), liked)
        route = analyze("My mount is Vera", ["mount"], lambda _: "1|Vera", verifier=lambda _: "1")
        self.assertEqual((route.kind, route.value), ("fact", "Vera"))

    def test_advice_looks_for_opposites_and_names_the_person(self):
        seen = []
        def reader(messages):
            seen.append(messages[0][1])
            return ["1, 2", "Nadine"][len(seen) - 1]
        rows = [(i, t, []) for i, t in enumerate(["Rupert is a trumpet.", "Nadine is a clam."])]
        trace = story.inspect(rows, "who can i trust with a secret?", selector=reader, enhanced=True)
        self.assertEqual(trace["answer"], "Nadine")
        self.assertIn("opposite kind", seen[0])
        self.assertIn("never the animal", seen[1])
        self.assertTrue(story.asks_advice("날짜 까먹었을 때 누구한테 물어보면 돼?"))
        self.assertFalse(story.asks_advice("where should i go?"))
        self.assertFalse(story.asks_advice("who built the mill?"))

    def test_unknown_details_are_never_made_up(self):
        turn_fallback = "I can't answer that right now."
        def ask(q, label, reply, saved=(), **options):
            with closing(MemoryDialogue(grounded=True, **options)) as chat:
                for a, b in saved:
                    chat.save_memory(KEY, a, b, 1, days=1)
                turn = chat.begin(*KEY[:2], WHO, "square", q, 2,
                                  analysis=Analysis("question", q, label, reason="literal"))
                return chat.settle(turn, reply, 3), str(turn.messages)
        for reply in ("You were a shepherd.", "You should check out the market!"):
            said, prompt = ask("what was my job?", "job", reply)
            self.assertEqual((said.line, said.status), (turn_fallback, "memory_unknown"))
            self.assertIn("never the visitor", prompt)
        for reply in ("I don't know, friend.", "You never told me!", "모른다 친구.", "그건 제가 알지 못합니다.",
                      "말씀하신 적이 없습니다."):
            self.assertEqual(ask("what was my job?", "job", reply)[0].line, reply)
        self.assertEqual(ask("what can't i eat?", "food", "못 먹는 음식은 새우잖아.")[0].status, "memory_unknown")
        self.assertEqual(ask("what was my job?", "job", "A baker!", [("job", "baker")])[0].status, "said")
        self.assertEqual(ask("what was my job?", "job", "A shepherd.", verify_recall=False)[0].status, "said")
        self.assertEqual(ask("what was my job?", "job", "No matching record.")[0].status, "memory_unknown")
        for q in ("im so bored, what should i do?", "나 너무 심심한데 뭐 하지?"):
            self.assertEqual(ask(q, "hobby", "Try some tea!")[0].line, "Try some tea!")
        self.assertEqual(ask("what should i never eat?", "allergy", "Peaches!")[0].status, "memory_unknown")
        # Another field's saved value still counts as a leak.
        self.assertEqual(ask("what was my job?", "job", "Moonring.", [("guild", "Moonring")])[0].status,
                         "memory_mismatch")

    def test_which_kind_of_question_reaches_the_fields(self):
        route = analyze("우리 집에 무슨 동물 있댔지?", ["직업", "키우는 동물"], lambda _: "2")
        self.assertEqual((route.label, route.reason), ("키우는 동물", "semantic"))

    def test_replaced_lines_follow_the_persona(self):
        who = replace(WHO, voice="Old pirate. Tone: gruff pirate slang", lines=("Arr, welcome aboard!",),
                      fallback="Arr, not now.")
        def ask(draft, reply, saved=(), answer="", kind="question"):
            seen = []
            def model(messages):
                seen.append(messages)
                if reply is None:
                    raise OSError()
                return reply
            with closing(MemoryDialogue(grounded=True)) as chat:
                for a, b in saved:
                    chat.save_memory(KEY, a, b, 1, days=1)
                route = (Analysis("question", "what was my job?", "job", reason="literal") if kind == "question"
                         else Analysis("statement", "nice weather", reason="no_match"))
                turn = chat.begin(*KEY[:2], who, "square", route.text, 2, analysis=route)
                line, status = chat.revoice(turn, draft, model, answer=answer)
                return chat.settle(turn, line, 3).line, status, seen
        line, status, seen = ask("You were a shepherd.", "Arr, I know not yer trade!")
        self.assertEqual((line, status), ("Arr, I know not yer trade!", "revoiced"))
        self.assertIn("gruff pirate slang", seen[0][0][1])
        self.assertIn("Arr, welcome aboard!", seen[0][0][1])
        self.assertNotIn("shepherd", str(seen))
        baker = [("job", "baker")]
        self.assertEqual(ask("I don't know.", "A baker, ye be!", baker)[:2], ("A baker, ye be!", "revoiced"))
        self.assertEqual(ask("The answer is Mabel.", "'Twas Mabel, arr!", answer="Mabel", kind="talk")[0], "'Twas Mabel, arr!")
        self.assertEqual(ask("I'll remember that!", "Aye, heard ye.", kind="talk")[0], "Aye, heard ye.")
        self.assertEqual(ask("No clue.", "Baker, my friend!", baker)[1], "revoiced")
        self.assertEqual(ask("No clue.", "Ye can not be but a baker!", baker)[:2], ("Ye can not be but a baker!", "revoiced"))
        # A usable line costs no extra call.
        self.assertEqual(ask("I don't know, matey.", None)[1:], ("", []))
        self.assertEqual(ask("Ye be a baker!", None, baker)[1:], ("", []))
        # A bad rewrite falls back to the game's own line or the bare value.
        for bad in (None, "", "A cook, ye be!", "Baker is my trade!", "I am a baker.", "Me not know baker.", "I don't know, a baker?", "I'll save that note, baker."):
            self.assertEqual(ask("I don't know.", bad, baker)[:2], ("baker", ""), bad)
        for bad in (None, "You were a sailor!"):
            self.assertEqual(ask("You were a shepherd.", bad)[0], "Arr, not now.", bad)

    def test_a_food_to_avoid_is_never_recommended(self):
        for q, value, label, good, bad in (
                ("what can't i eat?", "peanuts", "food allergy", "No peanuts for you!", "Peanuts suit you well."),
                ("제가 못 먹는 음식 뭐죠?", "땅콩", "못 먹는 음식", "땅콩은 못 드시죠.", "고객님께는 땅콩이 맞습니다.")):
            for reply, want in ((good, good), (bad, value)):
                with closing(MemoryDialogue(grounded=True)) as chat:
                    chat.save_memory(KEY, label, value, 1, days=1)
                    turn = chat.begin(*KEY[:2], WHO, "square", q, 2, analysis=Analysis("question", q, label, reason="literal"))
                    line, _ = chat.revoice(turn, "The weather is nice.", lambda _: reply)
                    self.assertEqual(chat.settle(turn, line, 3).line, want)

    def ask(self, q, label, value, draft, *replies):
        """Return the shown line, and the requests sent to say it again."""
        sent, replies = [], list(replies)
        with closing(MemoryDialogue(grounded=True)) as chat:
            chat.save_memory(KEY, label, value, 1, days=1)
            turn = chat.begin(*KEY[:2], WHO, "square", q, 2, analysis=Analysis("question", q, label, reason="literal"))
            line, _ = chat.revoice(turn, draft, lambda m: sent.append(m[1][1]) or replies.pop(0))
            return chat.settle(turn, line, 3).line, sent

    def test_a_wrong_guess_is_never_confirmed(self):
        for q, label, value, draft, good in (
                ("my birthday is March 9, right?", "birthday", "March 19", "Yes, March 19 is correct.", "No, it is March 19."),
                ("i told you i was a baker, didnt i?", "job", "paramedic", "Yeah, you are a paramedic.", "No, a paramedic."),
                ("내 고향 안동 맞지?", "고향", "영주", "네, 영주 맞아요.", "아니에요, 영주예요.")):
            line, sent = self.ask(q, label, value, draft, good)
            self.assertEqual(line, good)
            self.assertIn("guessed wrong", sent[0])
        # The right guess, an open question and a request to recall are no wrong guesses.
        for q, label, value, draft in (
                ("my birthday is March 19, right?", "birthday", "March 19", "Yes, March 19."),
                ("Do you remember my birthday?", "birthday", "March 19", "Yes, March 19."),
                ("내 고향 어디게?", "고향", "영주", "네, 영주잖아요.")):
            self.assertEqual(self.ask(q, label, value, draft), (draft, []))

    def test_prompt_field_names_are_never_spoken(self):
        for draft in ("For personal recall, your pet is a rabbit.", "You mentioned a rabbit in your player_claims.",
                      "Your claims say rabbit."):
            self.assertEqual(self.ask("what pet do i have?", "pet", "rabbit", draft, "You keep a rabbit.")[0], "You keep a rabbit.")

    def test_the_name_of_a_pet_is_not_the_visitors_name(self):
        for bad in ("Your name is Biscuit.", "You are called Biscuit, my friend."):
            self.assertEqual(self.ask("do you remember my cats name?", "pet name", "Biscuit", "No idea.", bad)[0], "Biscuit")
        self.assertEqual(self.ask("whats my name?", "name", "Rowan", "No idea.", "Your name is Rowan.")[0], "Your name is Rowan.")

    def test_private_and_profile_never_prefetch(self):
        with closing(recall.SearchCache()) as cache, closing(MemoryDialogue(
                search_cache=cache, story_selector=self.fail, grounded=True)) as chat:
            for route in [Analysis("question","My hometown?", "town", reason="literal"),
                          Analysis("fact","A new town.", "town", "town")]:
                self.assertIsNone(chat.prefetch(KEY, route, 1, self.fail))

    def test_statement_survives_failed_npc_answer(self):
        with closing(MemoryDialogue(grounded=True)) as chat:
            chat.settle(begin(chat, "Ari runs the workshop.", 1), "I have saved it.", 2)
            self.assertTrue(chat.story_trace(KEY, "Which workshop?", 3)["evidence"])
            self.assertFalse(chat.story_trace(("world2", *KEY[1:]), "Which workshop?", 3)["evidence"])

    def test_roles_and_contrast(self):
        ko = recall.roles("나리가 도윤에게 편지를 보냈다.")[0]
        self.assertEqual((ko["subject"], ko["recipient"], ko["object"]), ("나리","도윤","편지"))
        en = recall.roles("Lina gave a pin to Mira, but kept the key.")
        self.assertEqual(en[0]["subject"], "Lina")
        self.assertEqual(en[0]["recipient"], "Mira")
        self.assertTrue(any("contrast" in p.get("qualifiers", []) for p in en))

    def test_review_is_extractive(self):
        trace = dict(evidence=[dict(text="Anika saw the parcel.")])
        for result in ["invented", "nika", "parcel", "Anika!", 7]:
            self.assertEqual(recall.review(trace, "Who saw the parcel?", "Unsure", lambda _: result),
                             ("Unsure", "invalid"))
        self.assertEqual(recall.review(trace, "Who?", "Unsure", lambda _: "Anika"),
                         ("Anika", "corrected"))
        for output in ["OK", "NONE"]:
            self.assertEqual(recall.review(trace, "Who?", "Unsure", lambda _: output)[0], "Unsure")

    def test_storage_metrics_count_rejected_update(self):
        case = dict(label="pet", initial="My pet is Sky.", old="Sky", update="My pet is now Sun.",
                    new="Sun", question="My pet?", paraphrase="Who is my companion?",
                    negative="My sister has a cat.")
        def model(messages):
            line = messages[-1][1]
            if line == case["initial"]:
                return "1|Sky"
            if line == case["update"]:
                return "1|Sun"
            if line.startswith("{"):
                return "1" if "Sky" in line else "0"
            return "Sky"
        metrics = evaluate(case, {"pet":["companion"]}, WHO, None, model, verify=True)["metrics"]
        self.assertEqual(metrics, dict(initial=True, update=False, missed=1,
                                      rejected=True, false_accept=False))
