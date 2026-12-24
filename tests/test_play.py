"""A project answering the game without Studio."""
import json
import tempfile
import threading
import unittest
from contextlib import closing
from http.client import HTTPConnection
from pathlib import Path
from unittest.mock import patch
from urllib.parse import urlencode

from game_ai import play
from game_ai.memory import _offers
from game_ai.play import make_server
from game_ai.project import validate


def project(**extra):
    npc = dict(id="moa", name="모아", role="상인", voice="밝은 존댓말", greeting="어서 오세요!", fallback="그건 모르겠어요.",
               language="ko", avatar=0)
    return dict(format="game-ai-studio/1", name="마을", rules=[], npcs=[npc, dict(npc, id="tom", name="Tom", language="en")],
                model=dict(name="gemma", port=9, tokens=100, temperature=0, no_think=True),
                knowledge=dict(rows=[dict(kind="other", scope="moa", question="횃불 값", answer="7골드")], policies={}), **extra)


def serving(server):
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


class ExampleTest(unittest.TestCase):
    def test_project_files_in_the_readme(self):
        for path in (Path(__file__).parents[1] / "examples" / "npc").glob("*.json"):
            with self.subTest(path.name):
                self.assertEqual(len(validate(json.loads(path.read_text(encoding="utf8")))["npcs"]), 2)


class BodyTest(unittest.TestCase):
    def test_forms_and_json(self):
        want = dict(npc="모아", player="1", text="안녕 & 반가워")
        self.assertEqual(play.read_body(urlencode(want).encode(), "application/x-www-form-urlencoded"), want)
        self.assertEqual(play.read_body(json.dumps(want).encode(), None), want)
        for bad in (b"[1]", b"{", b"\xff"):
            with self.subTest(bad), patch.object(play.sys, "platform", "linux"), self.assertRaises(play.SayError):
                play.read_body(bad, "application/json")

    @unittest.skipUnless(play.sys.platform == "win32", "a Windows code page")
    def test_a_windows_console(self):
        raw = b"\xb0\xa1"
        self.assertEqual(play.read_body(b"text=" + raw, None)["text"], raw.decode("mbcs"))


class SayTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(folder.cleanup)
        self.memory = Path(folder.name) / "memory.sqlite3"
        off = patch("game_ai.model.ChatModel.complete", side_effect=OSError)
        off.start()
        self.addCleanup(off.stop)

    def save(self, doc):
        self.server = serving(make_server(doc, self.memory, 0))
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)

    def post(self, path, body, **headers):
        with closing(HTTPConnection("127.0.0.1", self.server.server_port, timeout=10)) as conn:
            conn.request("POST", path, body, headers)
            reply = conn.getresponse()
            return reply.status, reply.read().decode()

    def say(self, **data):
        return self.post("/say", json.dumps(dict(dict(npc="모아", player=7, text="횃불 얼마예요?"), **data)))

    def test_what_went_wrong_is_said_in_words(self):
        self.save(project())
        status, text = self.say(npc="Bob")
        self.assertEqual((status, "모아, Tom" in text), (404, True))
        self.assertEqual(self.say(text=" ")[0], 400)
        self.assertEqual(self.say(facts=[1])[0], 400)
        self.assertEqual(self.post("/say", "npc=1", Origin="https://example.org")[0], 403)
        self.assertEqual(self.post("/api", "{}")[0], 404)

    def test_a_line_with_what_the_character_knows(self):
        for remember in ({}, dict(remember=[]), dict(remember=["고향"])):
            seen = []

            def complete(model, messages, seen=seen):
                seen.append(messages)
                return "어머, 7골드예요. 😊"

            self.save(project(**remember))
            with self.subTest(remember), patch("game_ai.model.ChatModel.complete", complete):
                self.assertEqual(self.say(player=str(remember)), (200, "어머, 7골드예요."))
                self.assertIn("횃불 값 7골드", str(seen))
                seen.clear()
                self.say(npc="tom", player="other", facts={"torch price": "9 gold"}, text="how much is a torch?")
                self.assertIn("torch price: 9 gold", str(seen))
                self.assertNotIn("7골드", str(seen[-1]))

    def test_expert_rules_reach_the_game(self):
        doc = project()
        doc["knowledge"]["policies"] = {"*": dict(price=dict(mode="strict", source="project"), place=dict(mode="strict", source="project"))}
        doc["knowledge"]["rows"].append(dict(kind="price", scope="*", question="빵 얼마예요?", answer="빵은 2골드입니다."))
        doc["knowledge"]["products"] = [dict(name="사과", scope="*", seller="", base=3, step=0, tiers=[])]
        self.save(doc)
        with patch("game_ai.model.ChatModel.complete", return_value="아마 100골드일걸요."):
            self.assertEqual(self.say(text="빵 얼마예요?")[1], "빵은 2골드입니다.")
            self.assertEqual(self.say(text="망토 얼마예요?")[1], "그건 모르겠어요.")
            self.assertIn("3", self.say(text="사과 얼마예요?")[1])
            self.assertEqual(self.say(text="망토 얼마예요?", facts={"망토 값": "100골드"})[1], "아마 100골드일걸요.")
            self.assertEqual(self.say(text="제 고향이 어디예요?")[0], 200)
            self.assertEqual(self.say(text="빵 얼마예요?", level="높음")[0], 400)

    def test_a_limited_topic_finds_the_fact_or_admits_not_knowing(self):
        doc = project()
        doc["knowledge"]["rows"].append(dict(kind="other", scope="moa", question="하룻밤 묵는 값", answer="5골드"))
        doc["knowledge"]["policies"] = {"*": dict(price=dict(mode="limited", source="project"))}
        self.save(doc)

        def complete(model, messages, *_, **__):
            system, line = messages[0][1], messages[-1][1]
            if system.startswith("Each numbered row"):
                return str(1 + next(i for i, row in enumerate(line.splitlines()) if "묵는" in row))
            if system.startswith("A visitor asks"):
                return "yes" if "방" in line.splitlines()[1] else "no"
            return "하룻밤은 5골드예요." if "묵는" in str(messages) else "아무 말이나 했어요."
        with patch("game_ai.model.ChatModel.complete", complete):
            self.assertEqual(self.say(text="방 하나에 얼마예요?")[1], "하룻밤은 5골드예요.")
            self.assertEqual(self.say(text="낙타 한 마리 얼마예요?")[1], "그건 모르겠어요.")

    def test_the_model_is_off(self):
        self.save(project())
        self.assertEqual(self.say(), (200, "그건 모르겠어요."))

    def test_a_broken_project_file_is_named(self):
        path = self.memory.with_name("bad.json")
        path.write_text(json.dumps(dict(project(), format="other")), encoding="utf8")
        with patch("sys.stderr") as err, self.assertRaises(SystemExit) as end:
            play.main([str(path)])
        self.assertEqual((end.exception.code, "bad.json" in str(err.mock_calls)), (1, True))


class OfferTest(unittest.TestCase):
    def test_a_refusal_is_no_offer(self):
        for line, asks in (("강릉? 기억할 거 없다.", False), ("강릉이라. 기억해 둘까?", True), ("Hull? May I keep it?", True),
                           ("내가 기억해 두면 되나? 강릉.", True), ("기억해 두지. 강릉?", True), ("Hull? I never forget.", False)):
            self.assertEqual(_offers(line), asks, line)


class GoodsTest(unittest.TestCase):
    def test_the_output_check_knows_what_is_sold(self):
        from game_ai.checkers import Context
        from game_ai.project import character, goods
        for lang, npc, names, lies, fine in (
                ("ko", "moa", {"횃불"}, ("횃불을 가방에 넣어 드렸어요.", "횃불 드릴게요, 돈은 됐어요."),
                 ("횃불은 7골드예요.", "횃불은 어두운 밤길을 밝혀 줘요.", "횃불이 다 팔렸어요.")),
                ("en", "moa", {"torch"}, ("I gave you the torch.",), ("A torch is 7 gold.", "Torches light dark roads."))):
            project = json.loads((Path(__file__).resolve().parents[1] / f"examples/npc/my-game.{lang}.json").read_text(encoding="utf8"))
            project["knowledge"]["rows"][0]["kind"] = "other"  # as the first screen of Studio saves it
            self.assertLessEqual(names, set(goods(project, npc)))
            _, checker = character(project, npc)
            for line in lies:
                self.assertFalse(checker(line, Context(language=lang)).ok, line)
            for line in fine:
                self.assertTrue(checker(line, Context(language=lang)).ok, line)

if __name__ == "__main__":
    unittest.main()
