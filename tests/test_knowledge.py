"""Synthetic data only. No model server, game, or external network needed."""
import json
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from game_ai.knowledge import classify, parse_rows
from game_ai.project import preview
from tests.sample import sample


def row(q="횃불 얼마예요?", a="7골드예요.", scope="*", kind="price"):
    return dict(question=q, answer=a, scope=scope, kind=kind)


def project(mode="strict", source="project"):
    p = sample()
    p["knowledge"] = dict(rows=[row()], policies={"*": {"price": dict(mode=mode, source=source)}})
    return p


def ask(text="횃불 얼마예요?", npc="one"):
    return dict(npc=npc, text=text)


class KnowledgeTests(unittest.TestCase):
    def test_formats_and_auto_classification(self):
        expected = [row()]
        for fmt, content in [
            ("csv", "\ufeffquestion,answer\r\n횃불 얼마예요?,7골드예요."),
            ("json", json.dumps(expected)),
            ("json", json.dumps(dict(format="game-ai-facts/1", speakers={"*": {"횃불 얼마예요?": "7골드예요."}}))),
            ("xml", '<facts><fact question="횃불 얼마예요?" answer="7골드예요."/></facts>'),
        ]:
            self.assertEqual(parse_rows(content, fmt), expected)
        self.assertEqual(parse_rows('[{"question":"Hi","answer":"Hey"}]', "json", "one", "lore"),
                         [row("Hi", "Hey", "one", "lore")])
        for question, kind in [("How much is the bow?", "price"), ("Where can I buy rope?", "stock"),
                               ("정원 어디 있어요?", "place"), ("Can I claim a reward?", "quest"),
                               ("도시의 전설", "lore"), ("안녕하세요", "other")]:
            self.assertEqual(classify(question), kind)

    def test_bad_imports(self):
        for fmt, data in [
            ("csv", "question,answer,question\nx,y,z"),
            ("xml", '<!DOCTYPE test><facts/>'),
            ("xml", '<facts><fact>'),
            ("json", json.dumps([row(), row("횃불   얼마예요!!")])),
            ("json", json.dumps([row(a="")])),
            ("json", json.dumps([row(kind="unknown")])),
            ("csv", "name,answer\nx,y"), ("json", "x" * 262145),
        ]:
            with self.assertRaises(ValueError):
                parse_rows(data, fmt)

    @patch("game_ai.project.ChatModel.complete", side_effect=AssertionError("unexpected model call"))
    def test_strict_no_model_and_guard(self, model):
        p = project()
        self.assertEqual(preview(p, ask("횃불 얼마예요！"))["final"], "7골드예요.")
        missing = preview(p, dict(ask("망토 가격은?"), raw="50골드입니다."))
        self.assertEqual((missing["status"], missing["raw"]), ("fallback", ""))
        self.assertEqual(missing["final"], p["npcs"][0]["fallback"])
        p["knowledge"]["rows"] = [row(a="90닢입니다.")]
        self.assertEqual(preview(p, ask())["rule"], "값 확인")
        self.assertEqual(preview(p, dict(ask("how about that?"), category="price"))["status"], "fallback")
        model.assert_not_called()

    def test_scope_and_policy_override(self):
        p = project()
        doc = p["knowledge"]
        doc["rows"].append(row(a="10골드입니다.", scope="two"))
        self.assertEqual(preview(p, ask(npc="two"))["final"], "10골드입니다.")
        self.assertEqual(preview(p, ask())["final"], "7골드예요.")
        doc["policies"]["one"] = {"price": dict(mode="free", source="project")}
        result = preview(p, dict(ask(), raw="다른 답"))
        self.assertEqual(result["final"], "다른 답")
        self.assertEqual(result["knowledge"]["evidence"], [])
        self.assertEqual(preview(p, ask(npc="two"))["knowledge"]["scope"], "*")

    @patch("game_ai.project.ChatModel.complete", return_value="답변")
    def test_reference_and_limited(self, model):
        p = project("limited")
        p["knowledge"]["rows"].extend([row("횃불 재고", "재고 비공개", kind="stock"),
                                      row("횃불 가격표", "전용 정보", scope="two")])
        result = preview(p, ask("횃불은 얼마야?"))
        self.assertEqual(result["knowledge"]["evidence"], [row()])
        prompt = model.call_args.args[0][0][1]
        self.assertIn("7골드", prompt)
        self.assertNotIn("전용 정보", prompt)
        self.assertNotIn("재고 비공개", prompt)
        self.assertEqual(preview(p, ask("망토 얼마야?"))["status"], "fallback")
        self.assertEqual(model.call_count, 1)
        self.assertEqual(preview(project("reference"), ask("망토 가격"))["final"], "답변")
        self.assertEqual(model.call_count, 2)

    def test_readonly_sqlite_and_plugin_reload(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "facts.sqlite"
            live = Path(folder) / "snapshot.json"
            sources = dict(sqlite=path, live=live)
            with closing(sqlite3.connect(path)) as db, db:
                db.execute("CREATE TABLE facts(kind,scope,question,answer)")
                db.execute("INSERT INTO facts VALUES ('price','*','횃불 얼마예요?','6골드')")
            before = path.read_bytes()
            self.assertEqual(preview(project(source="sqlite"), ask(), sources)["final"], "6골드")
            self.assertEqual(before, path.read_bytes())
            p = project(source="live")
            for answer in ("8골드", "9골드"):
                live.write_text(json.dumps([row(a=answer)]), encoding="utf8")
                self.assertEqual(preview(p, ask(), sources)["final"], answer)
            live.write_text("partial", encoding="utf8")
            self.assertEqual(preview(p, ask(), sources)["knowledge"]["reason"], "unavailable")
            self.assertEqual(preview(p, ask())["status"], "fallback")

