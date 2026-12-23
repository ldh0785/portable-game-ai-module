import contextlib
import io
import json
import shutil
import tempfile
import unittest
from pathlib import Path

from game_ai import Dialogue, Service, convert
from game_ai.bridge import main as bridge_main
from game_ai.pack import Pack, PackError

DATA = Path(__file__).resolve().parents[1] / "examples" / "data"


def outputs(language="en"):
    return convert.build(*convert.load(DATA / f"mapping.{language}.json"))


class PackTest(unittest.TestCase):
    def setUp(self):
        self.out = outputs()
        self.dir = tempfile.mkdtemp()
        for name, doc in self.out.items():
            Path(self.dir, name).write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")
        self.chat = Dialogue()

    def tearDown(self):
        self.chat.close()
        shutil.rmtree(self.dir)

    def test_load_matches_outputs(self):
        pack = Pack.load(self.dir)
        same = Pack.from_outputs(self.out)
        self.assertEqual(pack.language, "en")
        self.assertEqual(pack.speakers, same.speakers)
        self.assertIn("brannoc", pack.speakers)
        self.assertEqual(pack.persona("brannoc").lines, ("Mind the sparks.",))
        self.assertEqual(pack.facts("brannoc")["How much is the Ash Bow?"], "I sell the Ash Bow for 120 fern coins.")
        self.assertEqual(pack.facts("ilse")["How much is the Ash Bow?"], "The price of the Ash Bow is 120 fern coins.")
        self.assertEqual([a["target"] for a in pack.offers("brannoc")], ["ash_bow", "kettle", "nails", "square"])
        self.assertIsNotNone(pack.route("square", "mill"))
        self.assertIsNotNone(pack.rules)

    def test_text_turn(self):
        pack = Pack.load(self.dir)
        # an exact fact answers without the model
        turn = pack.begin(self.chat, "w", "u", "brannoc", "square", "How much is the Ash Bow?", 0)
        self.assertEqual(pack.finish(self.chat, turn, None, 0), "I sell the Ash Bow for 120 fern coins.")
        turn = pack.begin(self.chat, "w", "u", "brannoc", "square", "Got a bow?", 1)
        system = turn.messages[0][1]
        self.assertIn("never hands anything over", system)
        self.assertIn('offer "Ash Bow" for 120 fern coins', system)
        self.assertEqual(pack.finish(self.chat, turn, "The Ash Bow is 120 fern coins.", 2),
                         "The Ash Bow is 120 fern coins.")
        # the game's own nouns make a claim block
        claim = next(c["text"] for c in self.out["cases.en.json"]["cases"] if c["expect"] == "block")
        self.assertIsNotNone(pack.checker()(claim).reason)
        turn = pack.begin(self.chat, "w", "u2", "brannoc", "square", "Free stuff?", 3)
        self.assertEqual(pack.finish(self.chat, turn, claim, 4), turn.fallback)

    def test_korean(self):
        pack = Pack.from_outputs(outputs("ko"))
        speaker = pack.speakers[0]
        turn = pack.begin(self.chat, "w", "u", speaker, "", "뭐 팔아요?", 0)
        self.assertIn("in Korean", turn.messages[0][1])
        self.assertEqual(pack.language, "ko")

    def test_action_turn(self):
        pack = Pack.load(self.dir)
        turn = pack.begin(self.chat, "w", "u", "brannoc", "square", "I want the bow.", 0, action_turn=True)
        self.assertIn('"say"', turn.messages[0][1])
        done = []
        reply = pack.finish(self.chat, turn, '{"say": "Ash Bow, 120 coins.", '
                            '"action": {"kind": "sell", "target": "ash_bow"}}', 1,
                            execute=lambda entry: done.append(entry["target"]) or True)
        self.assertEqual((reply.status, done), ("acted", ["ash_bow"]))

    def test_problems_are_listed(self):
        with self.assertRaises(PackError) as e:
            Pack.from_outputs({"facts.json": {"format": "nope"}})
        self.assertEqual(len(e.exception.problems), 2)
        bad = json.loads(json.dumps(self.out))
        bad["actions.json"]["actions"]["ghost"] = [{"action": "sell", "target": "x"}]
        bad["facts.json"]["speakers"]["ghost2"] = {"q": "a"}
        bad["personas.json"]["personas"]["pell"]["lines"] = []
        with self.assertRaises(PackError) as e:
            Pack.from_outputs(bad)
        text = str(e.exception)
        for part in ("unknown speaker ghost", "unknown speaker ghost2", "persona pell"):
            self.assertIn(part, text)
        with self.assertRaises(PackError):
            Pack.load(str(Path(self.dir, "missing")))

    def test_service_pack(self):
        svc = Service(packs={"town": self.dir})
        base = dict(world="w", player="u", speaker="brannoc", pack="town")
        try:
            ops = svc.call(dict(op="ops"))["result"]
            self.assertIn("brannoc", ops["packs"]["town"]["speakers"])
            fact = svc.call(dict(base, op="begin", text="How much is the Ash Bow?", now=0))["result"]
            self.assertEqual(fact, {"answer": "I sell the Ash Bow for 120 fern coins."})
            t = svc.call(dict(base, op="begin", text="Got a bow?", now=1))["result"]
            self.assertIn('offer "Ash Bow"', t["messages"][0]["content"])
            claim = next(c["text"] for c in self.out["cases.en.json"]["cases"] if c["expect"] == "block")
            r = svc.call(dict(base, op="finish", token=t["token"], answer=claim, now=2, detail=True))["result"]
            self.assertEqual(r["status"], "blocked")
            t = svc.call(dict(base, op="begin", text="Bow please", now=3, action_turn=True))["result"]
            self.assertIn('"say"', t["messages"][0]["content"])
            r = svc.call(dict(base, op="finish", token=t["token"], now=4,
                              answer='{"say": "120 coins.", "action": {"kind": "sell", "target": "ash_bow"}}'))
            self.assertEqual(r["result"]["action"]["target"], "ash_bow")
            self.assertEqual(svc.call(dict(base, op="begin", text="x", now=5, pack="other"))["code"], "unknown_pack")
            self.assertEqual(svc.call(dict(base, op="begin", text="x", now=5, speaker="ghost"))["code"],
                             "unknown_speaker")
            greet = svc.call(dict(base, op="greet", now=6))
            self.assertTrue(greet["ok"])
        finally:
            svc.close()

    def test_bridge_flag(self):
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            bridge_main(argv=["--pack", "no-equals-sign"])
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            bridge_main(argv=["--pack", "town=" + str(Path(self.dir, "missing"))])


if __name__ == "__main__":
    unittest.main()
