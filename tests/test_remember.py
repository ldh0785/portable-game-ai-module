"""Live with memory: one request per line does the whole turn, and the game decides what is kept."""

import http.client
import json
import threading
import time
import unittest

from game_ai.memory import _ASKING, _not_mine
from game_ai.memory_flow import _now_is, _same_name, analyze
from game_ai import Live, memory_service
from game_ai.service import Service, ServiceError
from game_ai.web import make_server

ASK = dict(world="w", player="p", speaker="guide", now=1000,
           persona=dict(voice="Harbor guide", lines=["Hello."], fallback="Not now.", language="en"))
FIELDS = ["hometown", "pet name"]


class Model:
    """Sorts by the words of the line, and says whatever `line` returns as the character."""
    local = True

    def __init__(self, line=lambda text: "I see."):
        self.line, self.asked, self.lock = line, [], threading.Lock()

    def complete(self, messages):
        system, text = messages[0][1], messages[-1][1]
        with self.lock:
            self.asked.append((system, text))
        if system.startswith("Harbor guide"):
            return self.line(text)
        if system.startswith("Map one current self-report"):
            for city in ("Leeds", "York"):
                if city in text:
                    return "1|" + city
            return "0"
        return "1" if "hometown" in text else "0"


class Voiced(Model):
    """Also answers the request to say a line in character."""
    def complete(self, messages):
        if messages[0][1].startswith("You voice one line"):
            return self.line(messages[-1][1])
        return super().complete(messages)


class RememberTest(unittest.TestCase):
    def live(self, model=None, **options):
        service = memory_service()
        self.addCleanup(service.close)
        return Live(service, model or Model(), fields=FIELDS, **options)

    def say(self, live, text, **more):
        reply = live.talk(dict(ASK, text=text, **more))
        self.assertTrue(reply["ok"], reply)
        return reply["result"]

    def manage(self, live, op, **more):
        return live.remember(dict({k: ASK[k] for k in ("world", "player", "speaker", "now")}, op=op, **more))

    def test_the_game_approves_a_new_value(self):
        live = self.live()
        note = self.say(live, "My hometown is Leeds.")["memory"]
        self.assertEqual((note["label"], note["value"], note["saved"]), ("hometown", "Leeds", False))
        self.assertEqual(self.manage(live, "list")["saved"], [])
        kept = self.manage(live, "approve", token=note["token"])
        self.assertEqual([(e["label"], e["value"]) for e in kept["saved"]], [("hometown", "Leeds")])
        self.assertEqual(kept["waiting"], [])
        self.assertNotIn("memory", self.say(live, "My hometown is Leeds."))  # known already

    def test_a_saved_value_answers_later(self):
        live = self.live(Model(lambda text: "You are from Leeds." if "hometown" in text else "I see."), save="auto")
        self.assertEqual(self.say(live, "My hometown is Leeds.")["memory"], dict(label="hometown", value="Leeds", saved=True))
        self.assertIn("Leeds", self.say(live, "What is my hometown?")["answer"])
        self.assertTrue(any("Leeds" in system for system, text in live.model.asked if system.startswith("Harbor guide")))

    def test_reject_forget_reset_and_off(self):
        live = self.live()
        note = self.say(live, "My hometown is Leeds.")["memory"]
        self.assertEqual(self.manage(live, "reject", token=note["token"]), dict(saved=[], waiting=[]))
        note = self.say(live, "My hometown is York.")["memory"]
        self.manage(live, "approve", token=note["token"])
        self.assertEqual(self.manage(live, "forget", label="hometown")["saved"], [])
        with self.assertRaises(ServiceError) as gone:
            self.manage(live, "forget", label="hometown")
        self.assertEqual(gone.exception.code, "not_found")
        self.assertEqual(self.manage(live, "reset"), dict(saved=[], waiting=[]))
        off = self.live(save="off")
        self.assertNotIn("memory", self.say(off, "My hometown is Leeds."))

    def test_players_and_characters_are_apart(self):
        live = self.live(save="auto")
        self.say(live, "My hometown is Leeds.")
        self.assertEqual(live.remember(dict(ASK, player="q", op="list"))["saved"], [])
        self.assertEqual(live.remember(dict(ASK, speaker="cook", op="list"))["saved"], [])

    def test_a_replaced_line_is_still_remembered(self):
        slow = Model()
        slow.complete, real = (lambda m: (time.sleep(0.05), real(m))[1]), slow.complete
        live = self.live(slow, save="auto")
        first = live.events(dict(ASK, text="My hometown is Leeds."))
        self.assertEqual(next(first)["event"], "thinking_start")
        self.assertEqual(self.say(live, "Nice weather today!")["status"], "said")
        self.assertEqual([e["event"] for e in first if e][-1], "cancelled")
        self.assertEqual(self.manage(live, "list")["saved"][0]["value"], "Leeds")
        self.assertEqual(live.memory._last, {})

    def test_model_failure_shows_the_fallback(self):
        def fail(text):
            raise OSError()
        result = self.say(self.live(Model(fail)), "Nice weather today!")
        self.assertEqual((result["answer"], result["status"]), ("Not now.", "model_error"))

    def test_bad_requests(self):
        live = self.live()
        self.assertEqual(live.talk({"text": "hi"})["code"], "missing_field")
        self.assertEqual(live.talk(dict(ASK, text="hi", fields="hometown"))["code"], "bad_field")
        self.assertEqual(live.talk(dict(ASK, text="hi", now="soon"))["code"], "bad_field")
        self.assertFalse(live.talk(dict(ASK, text="hi", persona=5))["ok"])
        # "analysis" from outside is ignored: only this process can pass one.
        self.assertTrue(live.talk(dict(ASK, text="hi", analysis={"candidate": True}))["ok"])
        for op, code in (("fly", "unknown_op"), ("approve", "missing_field")):
            with self.assertRaises(ServiceError) as bad:
                self.manage(live, op)
            self.assertEqual(bad.exception.code, code)
        with self.assertRaises(ServiceError):
            self.manage(live, "approve", token="no-such")
        plain = Service()
        self.addCleanup(plain.close)
        with self.assertRaises(ValueError):
            Live(plain, Model(), fields=FIELDS)
        with self.assertRaises(ServiceError):
            Live(plain, Model()).remember(dict(ASK, op="list"))

    def test_new_information_is_never_answered_with_i_do_not_know(self):
        voiced = []

        def line(text):
            voiced.append(text)
            return "Leeds, eh? Fine place." if "Message to say" in text else "I have no record of that."
        reply = self.say(self.live(Voiced(line)), "My hometown is Leeds.")
        self.assertEqual((reply["answer"], reply["memory"]["value"]), ("Leeds, eh? Fine place.", "Leeds"))
        self.assertIn("Oh, is that so? Leeds", voiced[-1])
        # The voice fails too: say the word back, never the character's "I do not know".
        for wrong in ("I don't know that.", "I have noted it."):
            reply = self.say(self.live(Voiced(lambda text: wrong)), "My hometown is Leeds.")
            self.assertEqual((reply["answer"], reply["status"]), ("Leeds", "memory_heard"))
        # A question still gets the honest answer.
        self.assertEqual(self.say(self.live(Voiced(lambda text: "I don't know that.")), "What is my hometown?")["answer"], "I don't know that.")

    def test_saying_back_a_correction_is_no_leak(self):
        live = self.live(Voiced(lambda text: "Leeds Bridge, then, and not Leeds."), save="auto")
        self.say(live, "My hometown is Leeds.")
        self.assertEqual(self.say(live, "Let me correct my hometown: York, not Leeds.")["status"], "said")

    def test_over_http(self):
        live = self.live()
        server = make_server(live.service, port=0, live=live)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)

        def post(path, body):
            conn = http.client.HTTPConnection("127.0.0.1", server.server_address[1], timeout=10)
            try:
                conn.request("POST", path, json.dumps(body))
                return json.loads(conn.getresponse().read())
            finally:
                conn.close()

        note = post("/talk", dict(ASK, text="My hometown is Leeds.", stream=False))["result"]["memory"]
        out = post("/memory", dict(ASK, op="approve", token=note["token"]))
        self.assertEqual(out["result"]["saved"][0]["value"], "Leeds")
        self.assertEqual(post("/memory", dict(ASK, op="fly"))["code"], "unknown_op")
        self.assertEqual(post("/memory", {})["code"], "missing_field")


class AskInTalkTest(unittest.TestCase):
    """save="talk": the character asks, the player's next line settles it."""
    def setUp(self):
        self.lines = []

    def live(self, consent="other"):
        case = self

        class Voice(Model):
            def complete(self, messages):
                system = messages[0][1]
                if "voice one game character for a single line" in system and "Task:" in messages[-1][1]:
                    task = messages[-1][1].split("Task: ")[1]
                    case.lines.append(task)
                    return ("Leeds! May I remember that?" if "ask if you may" in task else "And what is it now?" if "what it is now" in task
                            else "I will remember that, friend." if "you will remember it" in task else "Then I will leave it be.")
                if "may I remember this about you" in system:
                    return consent
                return super().complete(messages)
        service = memory_service()
        self.addCleanup(service.close)
        return Live(service, Voice(lambda text: "I see."), fields=FIELDS, save="talk")

    def say(self, live, text, now):
        return live.talk(dict(ASK, text=text, now=now))["result"]

    def saved(self, live):
        return live.remember(dict({k: ASK[k] for k in ("world", "player", "speaker")}, now=ASK["now"] + 50, op="list"))["saved"]

    def test_yes_saves_and_the_character_says_so(self):
        for yes in ("sure", "Yes!", "응", "네, 그러세요"):
            live = self.live()
            first = self.say(live, "My hometown is Leeds.", ASK["now"])
            self.assertEqual((first["answer"], first["status"], first["ask"]["value"]), ("Leeds! May I remember that?", "said", "Leeds"))
            self.assertEqual(self.saved(live), [])
            then = self.say(live, yes, ASK["now"] + 5)
            self.assertEqual((then["answer"], then["memory"]["saved"], then.get("ask")), ("I will remember that, friend.", True, None), yes)
            self.assertEqual(self.saved(live)[0]["value"], "Leeds")

    def test_no_and_other_talk_save_nothing(self):
        for line in ("no thanks", "아니 됐어", "lovely weather", "what is a torch?"):
            live = self.live()
            self.say(live, "My hometown is Leeds.", ASK["now"])
            self.say(live, line, ASK["now"] + 5)
            self.assertEqual(self.saved(live), [], line)
            self.say(live, "yes", ASK["now"] + 9)  # no longer an answer to anything
            self.assertEqual(self.saved(live), [], line)

    def test_a_shrug_is_read_by_the_model_and_a_late_yes_counts_for_nothing(self):
        live = self.live("yes")
        self.say(live, "My hometown is Leeds.", ASK["now"])
        self.say(live, "suit yourself", ASK["now"] + 5)
        self.assertEqual(self.saved(live)[0]["value"], "Leeds")
        live = self.live()
        self.say(live, "My hometown is Leeds.", ASK["now"])
        self.say(live, "yes", ASK["now"] + 400)
        self.assertEqual(self.saved(live), [])

    def test_a_wistful_question_needs_no_question_mark(self):
        for line, asks in (("…석공이시군요... 기억해도 될까요...", True), ("군산이라. 기억해 둘 필요 있겠나.", True), ("Hull? May I keep it?", True),
                           ("석공이라. 기록해 두겠다.", False), ("Hull. I will remember that.", False)):
            self.assertEqual(bool(_ASKING.search(line)), asks, line)

    def test_the_players_own_my_is_not_echoed(self):
        question = "제 직업이 뭐라고 했죠?"
        self.assertEqual(_not_mine("…제 직업은 제빵사라고 하셨지요.", question), "…직업은 제빵사라고 하셨지요.")
        for line in ("제 직업은 점쟁이지요.", "제가 알기로 제빵사라고 하셨죠.", "손님 직업은 제빵사라고 하셨어요."):
            self.assertEqual(_not_mine(line, question), line)

    def test_other_players_cannot_answer(self):
        live = self.live()
        self.say(live, "My hometown is Leeds.", ASK["now"])
        live.talk(dict(ASK, player="somebody else", text="yes", now=ASK["now"] + 5))
        self.assertEqual(self.saved(live), [])


class NewValueTest(unittest.TestCase):
    def test_two_readings_of_one_name(self):
        text = "응원하는 팀이 바뀌었어요, 이제 까치 팀이에요"
        self.assertEqual(_same_name(text, "응원하는 팀", "까치", "까치 팀"), "까치 팀")
        self.assertEqual(_same_name("now its the Magpies", "favorite team", "Magpies", "the Magpies."), "Magpies")
        for other in ("너구리 팀", "0", "2", "", "까치산"):
            self.assertEqual(_same_name(text, "응원하는 팀", "까치", other), "", other)

    def test_what_the_wording_settles(self):
        for sure, text, label, value in (
                (True, "탈것 이름을 회오리에서 구슬로 고쳤어", "탈것 이름", "구슬"), (True, "My dorm floor has changed to two.", "dorm floor", "two"),
                (True, "회의 요일이 바뀌었는데요, 이제 화요일이에요", "회의 요일", "화요일"), (True, "My guild has changed, it's the Blue Sails now.", "guild", "Blue Sails"),
                (False, "친구 회의 요일이 바뀌었어요, 이제 화요일이에요", "회의 요일", "화요일"), (False, "회의 요일 바꿀까 고민이야, 이제 화요일?", "회의 요일", "화요일"),
                (False, "My sister's guild has changed to the Blue Sails.", "guild", "Blue Sails")):
            self.assertIs(_now_is(text, label, value), sure, text)

    def test_a_remark_is_no_new_value(self):
        text = "저녁 메뉴가 바뀌었어요, 이제 최고예요"
        for judge, value in (("B", ""), ("A", "최고")):
            found = analyze(text, ["저녁 메뉴"], lambda m: "1|최고", verifier=lambda m: judge)
            self.assertEqual((found.kind, found.label, found.value), ("change", "저녁 메뉴", value))


if __name__ == "__main__":
    unittest.main()
