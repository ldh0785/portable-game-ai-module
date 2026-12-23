import json
import shutil
import tempfile
import unittest
from pathlib import Path

from game_ai import convert, refine
from game_ai.pack import Pack

DATA = Path(__file__).resolve().parents[1] / "examples" / "data"


class Fake:
    def __init__(self, *answers):
        self.answers = list(answers)

    def complete(self, messages):
        return self.answers.pop(0) if self.answers else "nope"


class RefineTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        for name, doc in convert.build(*convert.load(DATA / "mapping.en.json")).items():
            Path(self.dir, name).write_text(json.dumps(doc), encoding="utf-8")
        self.pack = Pack.load(self.dir)

    def tearDown(self):
        shutil.rmtree(self.dir)

    def test_candidates_are_checked(self):
        p, check = self.pack.persona("brannoc"), self.pack.checker()
        good = json.dumps({"voice": "Brannoc talks in short, gruff bursts. He hates small talk.",
                           "lines": ["What do you need?", "Mind the sparks."]})
        self.assertIsNotNone(refine.check_candidate(good, p, "en", check, name="Brannoc")[0])
        cases = {
            "not JSON": "Brannoc is gruff.",
            "voice lost the name": json.dumps({"voice": "A gruff smith who talks in bursts.", "lines": ["Hm."]}),
            "new names: Eldoria": json.dumps({"voice": "Brannoc talks gruffly. He came from Eldoria long ago.",
                                              "lines": ["Hm."]}),
            "line blocked": json.dumps({"voice": "Brannoc talks in short, gruff bursts.",
                                        "lines": ["Here you go, take this free kettle!"]}),
            "wrong language": json.dumps({"voice": "Brannoc talks in short, gruff bursts.", "lines": ["뭐 필요해?"]}),
        }
        for why, raw in cases.items():
            cand, reason = refine.check_candidate(raw, p, "en", check, name="Brannoc")
            self.assertIsNone(cand)
            self.assertTrue(reason.startswith(why), (why, reason))

    def test_refine_writes_alternatives_and_pack_reads_it(self):
        good = json.dumps({"voice": "Brannoc talks in short, gruff bursts.", "lines": ["What do you need?"]})
        other = json.dumps({"voice": "Brannoc grunts more than he talks.", "lines": ["Hm. Speak."]})
        personas, report = refine.refine(self.pack, Fake(good, other, *["bad"] * 20), candidates=2)
        self.assertEqual(personas["brannoc"]["voice"], "Brannoc talks in short, gruff bursts.")
        self.assertEqual(personas["brannoc"]["alternatives"][0]["lines"], ["Hm. Speak."])
        self.assertIn("draft_voice", personas["brannoc"])
        self.assertTrue(personas["brannoc"]["draft"])
        self.assertNotIn("draft_voice", personas["ilse"])  # every candidate failed: the draft stays
        self.assertTrue(report["ilse"])
        doc = dict(format="game-ai-personas/1", language="en", personas=personas)
        Path(self.dir, "personas.refined.json").write_text(json.dumps(doc), encoding="utf-8")
        loaded = Pack.load(self.dir, personas="personas.refined.json")
        self.assertEqual(loaded.persona("brannoc").lines, ("What do you need?",))
        self.assertEqual(loaded.names["brannoc"], "Brannoc")
        with self.assertRaises(Exception):
            Pack.load(self.dir, personas="../personas.json")


if __name__ == "__main__":
    unittest.main()
