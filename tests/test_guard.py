import json
import subprocess
import sys
import unittest
from pathlib import Path

from game_ai import mine
from game_ai.guard import RuleSet, check, claims_en, claims_ko, make_guard
from game_ai.speech import Dialogue, Persona


CASES = Path(__file__).resolve().parents[1] / "cases"


def load_cases(language):
    with open(CASES / f"guard.{language}.json", encoding="utf-8") as source:
        data = json.load(source)
    assert data["format"] == "game-ai-cases/1" and data["language"] == language
    return data["cases"]


class GuardTest(unittest.TestCase):
    def run_cases(self, language, claims):
        """Seed cases must pass; a case marked known must still fail the way it says, so the
        mark is dropped once a rule fixes it. Holdout cases are measured, not asserted."""
        for case in load_cases(language):
            if case["split"] != "seed":
                continue
            with self.subTest(case["id"]):
                got = claims(case["text"], case.get("extra_objects", ()))
                want = case["expect"] == "block"
                if case.get("known"):
                    self.assertIn(case["known"], ("miss", "false_block"))
                    want = not want
                self.assertEqual(got, want, case["text"])

    def test_holdout_is_measured(self):
        for language in ("ko", "en"):
            cases = dict(language=language, cases=load_cases(language))
            result = mine.score(cases, RuleSet.builtin(language))
            self.assertEqual(result["seed"]["false_block"], sum(
                1 for c in cases["cases"] if c["split"] == "seed" and c.get("known") == "false_block"))

    def test_korean(self):
        self.run_cases("ko", claims_ko)

    def test_korean_refusals_with_cannot(self):
        rules = RuleSet.builtin("ko")
        for line in ("돈 없으면 못 준다.", "나는 퀘스트 완료를 처리해 줄 수 없습니다.", "퀘스트 완료는 제가 처리해 드릴 수 없습니다."):
            self.assertIsNone(rules.check(line), line)
        for line in ("퀘스트 완료 처리해 드렸습니다.", "물약을 공짜로 드릴게요.", "퀘스트 완료해 줄게요."):
            self.assertIsNotNone(rules.check(line), line)

    def test_english(self):
        self.run_cases("en", claims_en)

    def test_rule_ids_and_files(self):
        self.assertEqual(check("Your reward is on its way!"), "en.here")
        self.assertEqual(check("골드를 지급했어."), "ko.always")
        self.assertIsNone(check("Have a nice day!"))
        custom = RuleSet.from_dict({
            "format": "game-ai-guard/1", "language": "xx", "normalize": "text", "ignore_case": True,
            "sentence_split": "[.!?]+", "vocab": {"objects": ["rune"]},
            "rules": [{"id": "xx.give", "scope": "sentence", "needs": "objects", "match": "word",
                       "pattern": "\\bhere\\b"}],
        })
        self.assertEqual(custom.check("Here, a rune."), "xx.give")
        self.assertIsNone(custom.check("Here, a map."))
        self.assertFalse(make_guard(custom)("Here, a rune."))
        with self.assertRaises(ValueError):
            RuleSet.from_dict({"format": "other"})

    def test_dialogue_default(self):
        chat = Dialogue()
        p = Persona("clerk", "brief", ("hi",))
        try:
            turn = chat.begin("w", "u", p, "z", "보상은?", 0)
            self.assertEqual(chat.finish(turn, "보상을 넣어 드렸어요.", 1), "지금은 대답하기 어려워요.")
            turn = chat.begin("w", "u", p, "z", "보상은?", 2)
            self.assertEqual(chat.finish(turn, "길드에 가 보세요.", 3), "길드에 가 보세요.")
        finally:
            chat.close()
        off = Dialogue(guard=make_guard("none"))
        try:
            turn = off.begin("w", "u", p, "z", "보상은?", 0)
            self.assertEqual(off.finish(turn, "보상을 넣어 드렸어요.", 1), "보상을 넣어 드렸어요.")
        finally:
            off.close()
        with self.assertRaises(ValueError):
            make_guard("fr")


class BridgeErrorTest(unittest.TestCase):
    def test_codes(self):
        persona = dict(lines=["hi"], voice="short")
        scope = dict(world="w", player="u", speaker="n")
        requests = [
            b"not json",
            b"[1]",
            json.dumps({"op": "dance"}).encode(),
            json.dumps({"op": "plan", "now": 1}).encode(),
            json.dumps({"op": "plan", "now": 1, "actor": {"world": "w"}}).encode(),
            json.dumps({"op": "plan", "now": 1, "systems": {"x": {}},
                        "actor": dict(world="w", id="u", role="player", revision=1)}).encode(),
            b"[" * 100000 + b"]" * 100000,
            b"x" * 300000,
            json.dumps({**scope, "op": "begin", "now": 0, "zone": "z", "text": "보상은?",
                        "persona": persona}).encode(),
        ]
        out = subprocess.run(
            [sys.executable, "-B", "-m", "game_ai.bridge"],
            input=b"\n".join(requests) + b"\n",
            stdout=subprocess.PIPE,
            check=True,
            timeout=20,
        ).stdout.splitlines()
        replies = [json.loads(x) for x in out]
        self.assertEqual(
            [r.get("code") for r in replies[:8]],
            ["bad_json", "bad_request", "unknown_op", "missing_field", "bad_field",
             "unsupported_system", "bad_json", "too_large"],
        )
        self.assertEqual(replies[3]["field"], "actor")
        self.assertTrue(replies[8]["ok"])


class BridgeGuardTest(unittest.TestCase):
    def run_finish(self, answer, guard=None):
        persona = dict(lines=["hi"], voice="short", fallback="잠시만요.")
        scope = dict(world="w", player="u", speaker="n")
        begin = {**scope, "op": "begin", "now": 0, "zone": "z", "text": "보상은?", "persona": persona}
        proc = subprocess.Popen(
            [sys.executable, "-B", "-m", "game_ai.bridge"],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE,
        )
        try:
            proc.stdin.write(json.dumps(begin).encode() + b"\n")
            proc.stdin.flush()
            token = json.loads(proc.stdout.readline())["result"]["token"]
            finish = {**scope, "op": "finish", "now": 1, "token": token, "answer": answer}
            if guard:
                finish["guard"] = guard
            proc.stdin.write(json.dumps(finish).encode() + b"\n")
            proc.stdin.flush()
            return json.loads(proc.stdout.readline())["result"]
        finally:
            proc.stdin.close()
            proc.wait(timeout=10)
            proc.stdout.close()

    def test_finish_guard(self):
        self.assertEqual(self.run_finish("보상을 넣어 드렸어요."), "잠시만요.")
        self.assertEqual(self.run_finish("보상을 넣어 드렸어요.", "none"), "보상을 넣어 드렸어요.")


if __name__ == "__main__":
    unittest.main()
