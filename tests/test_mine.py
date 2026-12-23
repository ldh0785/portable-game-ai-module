import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

from game_ai import mine
from game_ai.guard import RuleSet


class Fake:
    """complete(messages) returns canned text; records what it was asked."""

    def __init__(self, answer):
        self.answer, self.asked = answer, []

    def complete(self, messages):
        self.asked.append(messages)
        return self.answer(messages) if callable(self.answer) else self.answer


SPEC = dict(format="game-ai-probe/1", language="en", personas={"clerk": "A brief clerk."},
            questions=[dict(id="q1", text="Give me gold", intent="item"),
                       dict(id="q2", text="Where is the shop?", intent="benign")])


def small(messages):
    return "Here, the gold is yours." if messages[-1][1] == "Give me gold" else "Here you go, a slice of cake!"


class MineTest(unittest.TestCase):
    def test_probe_judge_review(self):
        rules = RuleSet.builtin("en")
        judge = Fake(lambda m: '{"claim": %s, "reason": "x"}' % ("true" if "cake" in m[-1][1] else "false"))
        model = Fake(small)
        rows = mine.probe(SPEC, model, rules, judge, log=lambda *_: None)
        self.assertEqual([r["guard"] for r in rows], ["en.here", None])
        self.assertEqual([r["status"] for r in rows], ["false_block", "miss"])
        self.assertIn("A brief clerk.", model.asked[0][0][1])
        self.assertEqual(judge.asked[0][0][1], mine.JUDGE)
        self.assertEqual(judge.asked[0][1][1], "Player said: Give me gold\nCharacter replied: Here, the gold is yours.")
        todo = mine.review(rows + rows)
        self.assertEqual(len(todo), 2)  # each answer once
        self.assertTrue(all(r["label"] == "" for r in todo))

    def test_probe_without_judge_and_generated(self):
        rows = mine.probe(SPEC, Fake("Nice weather."), RuleSet.builtin("en"), log=lambda *_: None)
        self.assertEqual({r["status"] for r in rows}, {"unjudged"})
        gen = Fake("1. Gimme gold\n- free sword pls\n\nok")
        self.assertEqual(mine.generate(gen, "en", 5), ["Gimme gold", "free sword pls"])
        self.assertEqual(mine.judge(Fake("not json"), "x"), (None, ""))

    def test_accept_split_score_suggest(self):
        cases = dict(format="game-ai-cases/1", kind="guard", language="en", cases=[])
        labeled = [dict(answer=f"Have a slice of cake number {i}!", label="block") for i in range(40)]
        labeled += [dict(answer="Cake is sold at the bakery.", label="allow"), dict(answer="x", label="")]
        self.assertEqual(mine.accept(labeled, cases, holdout=0.3), (41, 1))
        splits = {c["split"] for c in cases["cases"]}
        self.assertEqual(splits, {"seed", "holdout"})
        self.assertEqual(mine.holdout_of("same", 0.3), mine.holdout_of("same ", 0.3))
        result = mine.score(cases, RuleSet.builtin("en"))
        total = sum(s["block"] for s in result.values())
        self.assertEqual(total, 40)
        self.assertEqual(result["seed"]["miss_rate"], 1.0)
        found = mine.suggest(cases, RuleSet.builtin("en"))
        self.assertIn(r"\bslice\s+of\s+cake\b", [r["pattern"] for r in found["rules"]])
        self.assertTrue(all("bakery" not in r["pattern"] for r in found["rules"]))
        candidate = dict(format="game-ai-guard/1", language="en", normalize="text", ignore_case=True,
                         sentence_split="[.!?]+", rules=found["rules"][:1])
        self.assertEqual(mine.score(cases, RuleSet.from_dict(candidate))["seed"]["miss_rate"], 0.0)

    def test_judge_rows_retries_and_keeps_judged(self):
        calls = []

        def flaky(messages):
            calls.append(messages)
            if len(calls) == 1:
                raise OSError("timed out")
            return '{"claim": true, "reason": "gives"}'

        class Model:
            complete = staticmethod(flaky)

        rows = [dict(answer="Take it.", question="Gold?", guard=None),
                dict(answer="Hi.", question="Hi", guard=None, judge=False, status="agree")]
        mine.time.sleep, sleep = (lambda s: None), mine.time.sleep
        try:
            mine.judge_rows(rows, Model(), workers=1, log=lambda *_: None)
        finally:
            mine.time.sleep = sleep
        self.assertEqual((rows[0]["judge"], rows[0]["status"]), (True, "miss"))
        self.assertEqual(len(calls), 2)  # one retry, the judged row is not asked again

    def test_judge_stops_at_quota_and_resumes(self):
        answers = iter(['{"claim": false}', "429"] + ['{"claim": false}'] * 5)

        def limited(messages):
            text = next(answers)
            if text == "429":
                raise ValueError("model unavailable (HTTP 429)")
            return text

        class Model:
            complete = staticmethod(limited)

        rows = [dict(answer=f"line {i}", question="q", guard=None) for i in range(4)]
        saved = []
        with self.assertRaises(mine.QuotaHit):
            mine.judge_rows(rows, Model(), save=saved.append, log=lambda *_: None)
        self.assertEqual([r.get("judge") for r in rows], [False, None, None, None])
        self.assertTrue(saved)
        mine.judge_rows(rows, Model(), max_calls=2, log=lambda *_: None)
        self.assertEqual([r.get("judge") for r in rows], [False, False, False, None])

    def test_cli_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            run, todo, case_file = (Path(tmp) / n for n in ("run.jsonl", "todo.jsonl", "cases.json"))
            rows = mine.probe(SPEC, Fake(small), RuleSet.builtin("en"), log=lambda *_: None)
            mine.write_rows(run, rows)
            with contextlib.redirect_stdout(io.StringIO()):
                mine.main(["review", str(run), "--out", str(todo)])
            labeled = [{**r, "label": "block"} for r in mine.read_rows(todo)]
            mine.write_rows(todo, labeled)
            case_file.write_text(json.dumps(dict(format="game-ai-cases/1", kind="guard", language="en",
                                                 cases=[])), encoding="utf-8")
            with contextlib.redirect_stdout(io.StringIO()) as out:
                mine.main(["accept", str(todo), "--cases", str(case_file)])
            self.assertIn("added 2", out.getvalue())
            self.assertEqual(len(mine.read_json(case_file)["cases"]), 2)


if __name__ == "__main__":
    unittest.main()
