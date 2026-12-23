import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from game_ai.memory import MemoryDialogue
from game_ai.memory_flow import Analysis, analyze, classify, fields, validate_value
from game_ai.memory_evaluation import evaluate, profile
from tests.test_memory import WHO, KEY


class FlowTests(unittest.TestCase):
    def test_types_and_no_model_for_exclusions(self):
        for line,kind in [("친구가 모은 건 모래야.", "third"), ("If I could, I'd pick mint.", "hypothetical"),
                          ("I used to prefer tea.", "past"), ("내 별명은 초코가 아니야.", "denial"),
                          ("다른 사람 별명 좀 알려줘.", "third")]:
            result = analyze(line, ["별명"], self.fail)
            self.assertEqual(result.kind, kind)
            self.assertFalse(result.candidate)
        self.assertEqual(classify("이제는 새로운 이름으로 바꿨어."), "change")

    def test_search_names_only(self):
        def call(messages):
            self.assertNotIn("violet", str(messages))
            return "1"
        labels = ["paint", "author"]
        result = analyze("Which tint did I choose?", labels, call)
        self.assertEqual((result.label, result.reason), ("paint", "semantic"))
        self.assertFalse(result.candidate)
        self.assertEqual(analyze("What is my color?", labels, self.fail,
                                 aliases={"paint":["color"]}).reason, "literal")
        self.assertFalse(analyze("What paint and author?", labels, self.fail).label)
        self.assertFalse(analyze("Who am I?", labels, lambda m:"3").label)

    def test_validate_and_conflict(self):
        for raw in ("0", "9|rose", "2|rose", "1|absent", "1|rose|extra", "1|ros"):
            a = analyze("My paint is rose.", ["paint","pet"], lambda m: raw)
            self.assertFalse(a.candidate)
        self.assertTrue(analyze("My paint is rose.", ["paint"], lambda m:"1|rose").candidate)
        self.assertFalse(validate_value("something", "thing"))
        with self.assertRaises(ValueError):
            fields(["color", "COLOR"])
        with self.assertRaises(ValueError):
            profile({"label":["name"],"name":[]})

    def test_staged_write_restart_and_supersession(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)/"state.db"
            proposal = Analysis("change","call me River","name","River")
            with closing(MemoryDialogue(path)) as chat:
                chat.save_memory(KEY,"name","old",0)
                token = chat.stage(KEY,proposal,1)
                t = chat.begin(*KEY[:2], WHO, "", "my name?", 1)
                self.assertNotIn('"old"',str(t.messages))
                self.assertEqual(chat.recall(t,"name",2).status,"memory_missing")
                self.assertFalse(chat.changes(("town","other","one"), 1))
            with closing(MemoryDialogue(path)) as chat:
                token2 = chat.stage(KEY,proposal,2)
                with self.assertRaises(ValueError):
                    chat.resolve_change(KEY,token,3,approve=True)
                self.assertEqual(chat.memory_context(KEY,3)["player_claims"],{})
                chat.resolve_change(KEY,token2,3,approve=False)
                self.assertEqual(chat.memory_context(KEY,3)["player_claims"]["name"],"old")
                token3 = chat.stage(KEY,proposal,4)
                chat.resolve_change(KEY,token3,5,approve=True)
                self.assertEqual(chat.memory_context(KEY,6)["player_claims"]["name"],"River")
                self.assertFalse(chat.changes(KEY,6))

    def test_rollback_and_timeout(self):
        with closing(MemoryDialogue()) as chat:
            chat.save_memory(KEY,"color","blue",0)
            token = chat.stage(KEY, Analysis("change","paint is pink","color","pink"),1)
            chat.db.execute("""CREATE TRIGGER fail BEFORE INSERT ON memories
                          BEGIN SELECT RAISE(ABORT,'stop'); END;""")
            with self.assertRaises(sqlite3.Error):
                chat.resolve_change(KEY,token,2,approve=True)
            self.assertEqual(chat.changes(KEY,2)[0]["token"],token)
            self.assertEqual(chat.memory_context(KEY,2)["player_claims"],{})
            self.assertEqual(chat.memory_context(KEY,86401)["player_claims"]["color"],"blue")
            with self.assertRaises(ValueError):
                chat.resolve_change(KEY,token,86401,approve=True)

    def test_protection_and_prompt(self):
        with closing(MemoryDialogue()) as chat:
            chat.save_memory(KEY,"credits","100",0,kind="game")
            with self.assertRaises(ValueError):
                chat.stage(KEY,Analysis("fact","credits 200","credits","200"),1)
            chat.save_memory(KEY,"name","red",0)
            q="Who am I?"
            route=analyze(q,["name","credits"],lambda m:"1")
            turn=chat.begin(*KEY[:2], WHO, "", q, 3, analysis=route)
            self.assertNotIn("100",turn.messages[0][1])
            self.assertIn("red",turn.messages[0][1])
            with self.assertRaises(ValueError):
                chat.begin(*KEY[:2], WHO, "", "other?", 3, analysis=route)

    def test_evaluation(self):
        case=dict(label="pet",initial="My pet is Sky.",old="Sky",update="My pet is now Sun.",
                  new="Sun",question="My pet?",paraphrase="Who is my companion?",
                  negative="My sister has a cat.")
        def model(messages):
            line=messages[-1][1]
            if line==case["initial"]:return "1|Sky"
            if line==case["update"]:return "1|Sun"
            if "Sun" in messages[0][1]:return "Sun is your pet." if line==case["paraphrase"] else "Sun"
            if "Sky" in messages[0][1]:return "Sky"
            return "Unknown"
        result=evaluate(case,{"pet":["companion"]},WHO,None,model)
        self.assertTrue(result["passed"],result)
        self.assertEqual(len(result["steps"]),11)

