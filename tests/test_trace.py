"""Why a line was said, the settings file Studio exports, and the readiness check."""

import io
import json
import socket
import tempfile
import threading
import unittest
from types import SimpleNamespace
from contextlib import redirect_stdout
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from unittest.mock import patch

from game_ai import Live, Service, doctor, memory_service
from game_ai.memory_flow import Analysis, analyze
from game_ai.remember import load_fields
from game_ai.service import ServiceError
from game_ai import story
from game_ai.speech import clean, pick_fact, related_facts
from tests.test_remember import ASK, FIELDS, Model


class TraceTest(unittest.TestCase):
    def live(self, model=None, **options):
        service = memory_service()
        self.addCleanup(service.close)
        return Live(service, model or Model(), fields=FIELDS, **{"trace": True, **options})

    def say(self, live, text, **more):
        reply = live.talk(dict(ASK, text=text, trace=True, **more))
        self.assertTrue(reply["ok"], reply)
        return reply["result"]

    def test_off_unless_the_server_allows_it(self):
        self.assertEqual(self.live(trace=False).talk(dict(ASK, text="Hi", trace=True))["code"], "trace_off")
        self.assertNotIn("trace", self.live().talk(dict(ASK, text="Hi"))["result"])

    def test_each_source_is_named(self):
        live = self.live(Model(lambda text: "You are from Leeds." if "hometown" in text else "I see."))
        first = self.say(live, "My hometown is Leeds.")
        self.assertEqual((first["trace"]["source"], first["trace"]["heard"]["value"]), ("heard", "Leeds"))
        self.assertEqual(self.say(live, "What is my hometown?")["trace"]["source"], "waiting")
        live.remember(dict({k: ASK[k] for k in ("world", "player", "speaker", "now")}, op="approve",
                           token=first["memory"]["token"]))
        seen = self.say(live, "What is my hometown?")["trace"]
        self.assertEqual((seen["source"], seen["value"]), ("memory", "Leeds"))
        self.assertIn('"hometown": "Leeds"', seen["why"][0])
        self.assertEqual([s["name"] for s in seen["steps"]][0::len(seen["steps"]) - 1], ["draft", "shown"])
        self.assertEqual(self.say(live, "What is my hometown?", player="other")["trace"]["source"], "nothing")
        self.assertNotIn("Leeds", json.dumps(self.say(live, "What is my hometown?", player="third")["trace"]["value"]))

    def test_a_failed_model_and_a_blocked_line_say_what_to_do(self):
        def fail(text):
            raise OSError("down")
        self.assertIn("game_ai.doctor", self.say(self.live(Model(fail)), "Nice weather.")["trace"]["why"][-1])
        got = self.say(self.live(Model(lambda text: "Here, take this potion for free!")), "Nice weather.", checker="en")
        self.assertEqual(got["status"], "blocked")
        self.assertIn(got["verdict"]["reason"], got["trace"]["why"][-1])

    def test_without_memory_and_from_facts(self):
        service = Service()
        self.addCleanup(service.close)
        live = Live(service, Model(), trace=True)
        self.assertEqual(self.say(live, "Hi")["trace"]["source"], "persona")
        got = self.say(live, "Where is the inn?", facts={"Where is the inn?": "By the gate."})
        self.assertEqual((got["answer"], got["trace"]["source"]), ("By the gate.", "facts"))

    def test_player_text_with_braces_is_kept_as_it_is(self):
        from game_ai import trace
        seen = trace.start(None, lines=["{value} {0}"])
        seen["source"] = "story"
        self.assertIn('"{value} {0}"', trace.explain(seen)[0])


class RealChatTest(unittest.TestCase):
    """Problems players' own chat lines showed, 2026-12-23. The lines here are rewritten."""
    live, say = TraceTest.live, TraceTest.say
    FACT = {"Where is the forge?": "The forge is behind the old mill."}

    def test_asking_again_in_other_words_gets_the_fact_again(self):
        live = self.live(Model(lambda text: "The forge is behind the old mill."))
        for text in ("where do i find a forge", "wheres that forge now"):
            got = self.say(live, text, facts=self.FACT)
            self.assertEqual((got["status"], got["trace"]["source"]), ("said", "told"))
        live = self.live(Model(lambda text: "Lovely day."))
        self.assertEqual([self.say(live, t)["status"] for t in ("hey there", "nice hat")], ["said", "repeat"])

    def test_unused_facts_are_pointed_out(self):
        got = self.say(self.live(Model(lambda text: "Who can say.")), "wheres that forge now", facts=self.FACT)
        self.assertIn("behind the old mill", got["trace"]["why"][-1])

    def test_a_question_about_the_character_is_not_answered_with_the_players_story(self):
        for yes in ("너 뭐했니", "넌 뭐하고있었어", "너는 어때", "님 뭐함", "what were u doing", "how about you", "are u new?"):
            self.assertTrue(story.asks_you(yes), yes)
        for no in ("너 종 누가 훔쳤는지 알아?", "너 내가 뭐랬지", "님 어제 용식이 얘기 들었음?", "종 누가 훔쳤다고?",
                   "did you hear who took the bell", "do you remember my town", "what did you say about Rusty"):
            self.assertFalse(story.asks_you(no), no)

    def test_korean_words_without_a_space_still_meet_the_fact(self):
        facts = {"대장간은 어디인가요?": "대장간은 물레방아 뒤에 있습니다."}
        self.assertEqual(related_facts(facts, "근처 대장간어딘지 알아?"), ["대장간은 물레방아 뒤에 있습니다."])
        self.assertEqual(related_facts(facts, "안녕"), [])

    def test_korean_things_with_one_syllable_names_meet_their_fact(self):
        facts = {"빵 얼마예요?": "빵 1개에 2닢이에요.", "강철 검 얼마예요?": "강철 검 1개에 6닢이에요.",
                 "종이 얼마예요?": "종이 1장에 1닢이에요."}
        self.assertEqual(related_facts(facts, "빵 남은거 있음?"), [facts["빵 얼마예요?"]])
        self.assertEqual(related_facts(facts, "검은 있나")[:1], [facts["강철 검 얼마예요?"]])
        self.assertEqual(related_facts(facts, "종이 있어?"), [facts["종이 얼마예요?"]])
        for other in ("나 이제 갈게", "그 사람 좀 이상해", "너 뭐했니"):
            self.assertEqual(related_facts(facts, other), [], other)


class GameFactTest(unittest.TestCase):
    """English lines used to draw facts through "is", "in" and "my", and to be asked back. Found 2026-12-23."""
    live, say = TraceTest.live, TraceTest.say
    FACTS = {"Where is the kiln?": "The kiln is behind the chapel.", "How much is a net?": "The price of a net is 6 pips.",
             "When does the coach leave?": "The coach leaves at noon.", "How do I drive off crows?": "Crows flee from a loud bell.",
             "Where can I dig clay?": "Clay lies in front of the old mine."}

    def test_only_the_asked_fact_is_found(self):
        for text, start in (("how do i get to the kiln", "The kiln"), ("are nets expensive", "The price"),
                            ("what do i do if a crow shows up", "Crows"), ("when's the coach going", "The coach")):
            found = related_facts(self.FACTS, text)
            self.assertEqual(len(found), 1, (text, found))
            self.assertTrue(found[0].startswith(start), (text, found))
        for text in ("my cat's name is Pepper", "what were you doing before i came in", "i am in room six", "back in a minute",
                     "do you remember my town?", "that was a long day"):
            self.assertEqual(related_facts(self.FACTS, text), [], text)
        self.assertEqual(related_facts({"배는 언제 떠나요?": "나루 배는 해 질 녘에 떠납니다."}, "내 이삿날 언제였지"), [])

    def test_a_known_fact_is_told_and_not_asked_back(self):
        live = self.live(Model(lambda text: "Crows flee from a loud bell."))
        got = self.say(live, "what do i do if crows show up", facts=self.FACTS)
        self.assertEqual((got["answer"], got.get("ask")), ("Crows flee from a loud bell.", None))

    def test_a_fact_that_shares_no_word_is_picked_by_number(self):
        asked = []

        def model(answer):
            def complete(messages):
                asked.append(messages)
                if isinstance(answer, Exception):
                    raise answer
                return answer
            return complete
        row = self.FACTS["How do I drive off crows?"]
        self.assertEqual(pick_fact(self.FACTS, "black birds keep pecking at me", model("4")), [row])
        self.assertIn("4. How do I drive off crows?", asked[-1][1][1])
        for answer in ("0", "9", "-1", "none", "", None, OSError("down"), ValueError("bad")):
            self.assertEqual(pick_fact(self.FACTS, "hm?", model(answer)), [], answer)
        asked.clear()
        self.assertEqual(pick_fact({str(i): "x" for i in range(61)}, "hm?", model("1")), [])
        self.assertEqual((pick_fact({}, "hm?", model("1")), asked), ([], []))

    def test_only_a_question_without_a_match_asks_the_model_to_pick(self):
        live = self.live(Model(lambda text: "I see."))
        with patch("game_ai.remember.pick_fact", return_value=[self.FACTS["How do I drive off crows?"]]) as pick:
            for text in ("how do i get to the kiln", "Where is the kiln?", "nice weather today", "what is your name?"):
                self.say(live, text, facts=self.FACTS)
            self.say(live, "where do black birds go?")  # the game sent no facts
            pick.assert_not_called()
            got = self.say(live, "how can someone stop black birds?", facts=self.FACTS)
            pick.assert_called_once()
        self.assertEqual(got["trace"]["facts"], [self.FACTS["How do I drive off crows?"]])

    def test_the_characters_own_name_is_not_taken_from_a_story(self):
        for yes in ("whats your name", "What is your name?", "네 이름이 뭐야", "당신 직업이 뭐예요?"):
            self.assertTrue(story.asks_you(yes), yes)
        for no in ("what is my name", "네 알겠습니다", "who is your brother's friend that stole it"):
            self.assertFalse(story.asks_you(no), no)

    def test_a_right_fact_is_not_replaced_by_a_guessed_field(self):
        chat, key = self.live(Model(lambda text: "")).memory.chat, ("w", "p", "s")
        turn = SimpleNamespace(key=key, facts=(self.FACTS["How do I drive off crows?"],), actions=None, forbid="",
                               language="en", messages=[("user", "i fear crows, what should i carry")])
        chat._expected[key] = "Dawn"
        self.assertEqual(chat._problem(turn, "A loud bell makes crows flee.")[0], "value")
        chat._guessed[key] = True
        self.assertEqual(chat._problem(turn, "A loud bell makes crows flee.")[0], "")
        self.assertEqual(chat._problem(turn, "Take a bell, friend.")[0], "")
        self.assertEqual(chat._problem(turn, "You fear crows, friend.")[0], "value")
        self.assertEqual(chat._problem(turn, "Lovely weather.")[0], "value")


class AnswerFormTest(unittest.TestCase):
    """What other models write instead of "3|value"."""

    def read(self, text, *answers):
        rows = iter(answers)
        return analyze(text, ["hometown", "locker number"], lambda messages: next(rows, "1"))

    def test_forms(self):
        for answer in ("1: Leeds", "1. Leeds", "ID 1|Leeds", "field 1: Leeds"):
            self.assertEqual(self.read("My hometown is Leeds.", answer).value, "Leeds", answer)
        self.assertEqual(self.read("my locker number is fifty seven", "2|57").value, "fifty seven")
        self.assertEqual(self.read("My hometown is Leeds.", "1", "1|Leeds").value, "Leeds")  # asked once more

    def test_a_broken_character_is_not_shown(self):
        self.assertFalse(clean("재\ufffd는 게 있겠어"))


class CorrectionTest(unittest.TestCase):
    live, say = TraceTest.live, TraceTest.say

    def test_a_corrected_value_is_used_or_refused_never_ignored(self):
        who = {k: ASK[k] for k in ("world", "player", "speaker", "now")}
        for value, saved in (("Leed", None), ("My hometown", "My hometown"), ("York", None), ("Leeds", "Leeds")):
            live = self.live()
            token = self.say(live, "My hometown is Leeds.")["memory"]["token"]
            ask = dict(who, op="approve", token=token, value=value)
            with self.subTest(value):
                if saved is None:
                    with self.assertRaises(ServiceError) as caught:
                        live.remember(ask)
                    self.assertEqual(caught.exception.code, "rejected")
                    self.assertEqual(len(live.remember(dict(who, op="list"))["waiting"]), 1)
                else:
                    self.assertEqual(live.remember(ask)["saved"][0]["value"], saved)


class KoreanValueTest(unittest.TestCase):
    def test_a_value_keeps_the_word_it_shares_with_the_field(self):
        def model(messages):
            return "1|쇠북 악단" if "field" in messages[0][1].casefold() else "1"
        found = analyze("소속 악단이 쇠북 악단으로 바뀌었어", ["소속 악단"], model)
        self.assertEqual((found.kind, found.value), ("change", "쇠북 악단"))
        cut = analyze("소속 악단이 쇠북 악단으로 바뀌었어", ["소속 악단"], model, suffixes={"소속 악단": ["악단"]})
        self.assertEqual(cut.value, "쇠북")  # only when the game asks for it

    def test_a_named_person_needs_a_second_yes(self):
        def judge(claim):
            def model(messages):
                system = messages[0][1]
                if messages[-1][1].startswith("채팅:"):
                    return claim
                return "A" if "Read one casual chat line" in system else "1|말벌"
            return model
        text = "분이는 말벌이야, 건드리면 바로 쏘아붙여"
        for claim, value in (("아니요", ""), ("예", "말벌")):
            got = analyze(text, ["싫어하는 벌레"], judge(claim), verifier=judge(claim))
            self.assertEqual(got.value if got.candidate else "", value)


class SettingsFileTest(unittest.TestCase):
    def test_both_shapes_and_mistakes(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "f.json"

            def load(data):
                path.write_text(json.dumps(data), encoding="utf-8")
                return load_fields(path)
            self.assertEqual(load({"home": ["birthplace"]}), dict(fields=["home"], aliases={"home": ["birthplace"]}, suffixes={}))
            self.assertEqual(load({"fields": {"home": []}, "suffixes": {"home": ["town"]}})["suffixes"], {"home": ["town"]})
            for bad in ([], {"home": "x"}, {"fields": {"home": []}, "suffixes": {"job": ["x"]}},
                        {"fields": {"home": []}, "suffixes": {"home": "town"}}):
                with self.subTest(bad), self.assertRaises(ValueError):
                    load(bad)
            with self.assertRaises(ValueError):
                load_fields(Path(folder) / "none.json")




class CheckTest(unittest.TestCase):
    def run_check(self, *args):
        out = io.StringIO()
        with redirect_stdout(out):
            code = doctor.main(["--lang", "en", "--json", "--port", "0", *args])
        return code, {r["check"]: r for r in map(json.loads, out.getvalue().splitlines())}

    def serve(self, status=200):
        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                system = body["messages"][0]["content"]
                said = "어서 오세요." if "한국어" in system else "1|x" if "ield" in system else "OK"
                data = json.dumps(dict(choices=[dict(message=dict(content=said))])).encode()
                self.send_response(status)
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)
        server = HTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        return f"http://127.0.0.1:{server.server_port}/v1/chat/completions"

    def test_a_good_setup(self):
        answers = {line: (label, value) for _, rows in doctor._LINES.values() for line, label, value in rows}

        def right(line, *args, **options):
            label, value = answers[line]
            return Analysis("fact" if label else "statement", line, label, value)
        with tempfile.TemporaryDirectory() as folder, patch("game_ai.doctor.analyze", right):
            code, rows = self.run_check("--model-url", self.serve(), "--model", "m", "--fields", "hometown",
                                        "--db", str(Path(folder) / "m.sqlite"))
            self.assertEqual((code, {r["level"] for r in rows.values()}), (0, {"ok"}), rows)
            self.assertEqual(list(Path(folder).iterdir()), [])  # leaves nothing behind

    def test_a_model_that_misreads_lines_is_named(self):
        rows = self.run_check("--model-url", self.serve(), "--model", "m", "--fields", "hometown")[1]
        self.assertEqual(rows["memory"]["level"], "warn")

    def test_each_failure_names_its_cause(self):
        for status, word in ((404, "address"), (401, "key"), (503, "loading")):
            code, rows = self.run_check("--model-url", self.serve(status), "--model", "m")
            self.assertEqual((code, rows["model"]["level"]), (1, "fail"))
            self.assertIn(word, rows["model"]["text"])
        with socket.socket() as taken:
            taken.bind(("127.0.0.1", 0))
            taken.listen()
            port = str(taken.getsockname()[1])
            code, rows = self.run_check("--port", port)
            self.assertEqual((code, rows["port"]["level"]), (1, "fail"))
        self.assertEqual(self.run_check("--db", "no/such/folder/m.sqlite")[1]["database"]["level"], "fail")


if __name__ == "__main__":
    unittest.main()
