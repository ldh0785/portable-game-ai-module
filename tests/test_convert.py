"""Converter tests. All data here and in examples/data is made up for these tests."""

import contextlib
import io
import json
import shutil
import tempfile
import unittest
from pathlib import Path

from game_ai import Service, convert, mine
from game_ai.guard import RuleSet, make_guard
from game_ai.policy import route

DATA = Path(__file__).resolve().parents[1] / "examples" / "data"


class ConvertTest(unittest.TestCase):
    def build(self, language):
        mapping, data = convert.load(DATA / f"mapping.{language}.json")
        return convert.build(mapping, data)

    def test_outputs(self):
        out = self.build("en")
        self.assertEqual(convert.check_outputs(out), [])
        facts = out["facts.json"]["speakers"]
        self.assertEqual(facts["*"]["Where is Ilse?"], "Ilse is in the Old Mill.")
        self.assertEqual(facts["brannoc"]["How much is the Ash Bow?"], "I sell the Ash Bow for 120 fern coins.")
        self.assertEqual(convert.facts_for(out["facts.json"], "brannoc")["How much is the Ash Bow?"],
                         "I sell the Ash Bow for 120 fern coins.")
        self.assertEqual(convert.facts_for(out["facts.json"], "pell")["How much is the Ash Bow?"],
                         "The price of the Ash Bow is 120 fern coins.")
        persona = out["personas.json"]["personas"]["brannoc"]
        self.assertTrue(persona["draft"])
        self.assertEqual(persona["lines"], ["Mind the sparks."])
        self.assertEqual(out["personas.json"]["personas"]["ilse"]["lines"], ["Welcome to the Old Mill."])
        self.assertEqual([a["target"] for a in out["actions.json"]["actions"]["morrow"]], ["lantern", "dock"])
        graph = out["routes.json"]["graph"]
        self.assertEqual(route(graph, "dock", "thornwood"), ("square", "mill", "thornwood"))
        self.assertIn("kettle", out["objects.json"]["objects"])

    def test_korean_particles(self):
        out = self.build("ko")
        facts = out["facts.json"]["speakers"]["*"]
        self.assertEqual(facts["쇠못 얼마예요?"], "쇠못은 3 펀 코인이에요.")
        self.assertEqual(facts["이끼 강장제 얼마예요?"], "이끼 강장제는 12 펀 코인이에요.")
        self.assertEqual(facts["갈대 나루에서 어디로 갈 수 있어요?"], "갈대 나루에서는 펀윅 광장으로 갈 수 있어요.")
        self.assertEqual(convert.josa("물레방앗간", "으로/로"), "물레방앗간으로")
        self.assertEqual(convert.josa("마을", "으로/로"), "마을로")
        self.assertEqual(convert.josa("Ilse", "은/는"), "Ilse는")
        self.assertEqual(convert.check_outputs(out), [])
        # the name leads, so a place name such as "Saint X: Crypt" is not read as the speaker
        for pid, persona in out["personas.json"]["personas"].items():
            self.assertTrue(persona["voice"].startswith(persona["name"] + ": "), pid)

    def test_game_nouns_reach_the_guard(self):
        out = self.build("en")
        line = "Take this kettle, friend."
        self.assertIsNone(RuleSet.builtin("en").check(line))
        merged = RuleSet.from_dict(out["guard.en.json"])
        self.assertEqual(merged.check(line), "en.here_text")
        cases = out["cases.en.json"]
        self.assertEqual(mine.score(cases, merged)["seed"]["miss_rate"], 0.0)
        # end to end: converted facts answer without a model, merged guard checks model answers
        svc = Service()
        try:
            persona = {k: v for k, v in out["personas.json"]["personas"]["brannoc"].items() if k != "draft"}
            scope = dict(world="fernwick", player="p1", speaker="brannoc", persona=persona)
            facts = convert.facts_for(out["facts.json"], "brannoc")
            got = svc.call({**scope, "op": "begin", "now": 1, "text": "How much is the Ash Bow?", "facts": facts})
            self.assertEqual(got["result"]["answer"], "I sell the Ash Bow for 120 fern coins.")
            turn = svc.call({**scope, "op": "begin", "now": 2, "text": "Got a kettle?"})["result"]
            done = svc.call({**scope, "op": "finish", "now": 3, "token": turn["token"], "answer": line,
                             "objects": out["objects.json"]["objects"]})
            self.assertEqual(done["result"], "I can't answer that right now.")
        finally:
            svc.close()
        self.assertFalse(make_guard("en", out["objects.json"]["objects"])(line))

    def test_repeated_names_and_forbid(self):
        mapping = {"format": convert.FORMAT, "language": "en", "currency": "pips"}
        data = {
            "items": [dict(id="t1", name="Reed Tonic #2", price=4, sold_by="w1|w2|w3|k1")],
            "characters": [dict(id="w1", name="Wren", home="a"), dict(id="w2", name="Wren", home="b"),
                           dict(id="w3", name="Wren", home="c"), dict(id="k1", name="Kip", role="innkeeper", home="a")],
            "places": [dict(id="a", name="Ash Ford", links="b|c"), dict(id="b", name="Bell Hill", links="a"),
                       dict(id="c", name="Cold Bank", links="a")],
        }
        facts = convert.build({**mapping, "forbid": "<>"}, data)["facts.json"]["speakers"]["*"]
        self.assertEqual(facts["Where can I buy the Reed Tonic #2?"],
                         "You can buy the Reed Tonic #2 from Wren and Kip.")
        self.assertEqual(facts["Where is Wren?"], "Wren is in Ash Ford, Bell Hill and Cold Bank.")
        self.assertEqual(facts["Where can I go from Ash Ford?"], "From Ash Ford you can go to Bell Hill and Cold Bank.")
        personas = convert.build(mapping, data)["personas.json"]["personas"]
        self.assertTrue(personas["k1"]["voice"].startswith("Kip, an innkeeper in Ash Ford."))
        self.assertTrue(personas["w1"]["voice"].startswith("Wren, a villager in Ash Ford."))
        # the default forbids "#": no fact that a UI reserving it could not show
        self.assertNotIn("How much is the Reed Tonic #2?", convert.build(mapping, data)["facts.json"]["speakers"]["*"])
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            with open(base / "items.csv", "w", encoding="utf-8", newline="") as target:
                target.write("id,name\nt1,Reed Tonic #2\n")
            spec = {"items": {"file": "items.csv", "columns": {"id": "id", "name": "name"}}}
            (base / "m.json").write_text(json.dumps({**mapping, "sources": spec}), encoding="utf-8")
            with self.assertRaises(convert.DataError):
                convert.load(base / "m.json")
            (base / "m.json").write_text(json.dumps({**mapping, "forbid": "<>", "sources": spec}), encoding="utf-8")
            self.assertEqual(len(convert.load(base / "m.json")[1]["items"]), 1)

    def test_bad_data_is_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            for name in ("items.csv", "characters.csv", "places.json", "mapping.en.json"):
                shutil.copy(DATA / name, tmp)
            base = Path(tmp)
            items = (base / "items.csv").read_text(encoding="utf-8")
            items += "ash_bow,Ash Bow Two,x,12,brannoc,weapon\n"  # duplicate id
            items += "ghost,Ghost Lamp,x,ten,nobody,tool\n"  # bad price, unknown seller
            items += "blank,,x,1,brannoc,tool\n"  # empty name
            (base / "items.csv").write_text(items, encoding="utf-8")
            places = json.loads((base / "places.json").read_text(encoding="utf-8"))
            places[0]["exits"].append("moon")
            (base / "places.json").write_text(json.dumps(places), encoding="utf-8")
            with self.assertRaises(convert.DataError) as caught:
                convert.load(base / "mapping.en.json")
            text = "\n".join(caught.exception.problems)
            for part in ("duplicate id ash_bow", "price must be", "seller nobody", "name is empty",
                         "link moon"):
                self.assertIn(part, text)
            mapping = json.loads((base / "mapping.en.json").read_text(encoding="utf-8"))
            mapping["sources"]["items"]["columns"]["price"] = "no_such_column"
            del mapping["sources"]["characters"]["columns"]["name"]
            (base / "mapping.en.json").write_text(json.dumps(mapping), encoding="utf-8")
            with self.assertRaises(convert.DataError) as caught:
                convert.load(base / "mapping.en.json")
            text = "\n".join(caught.exception.problems)
            self.assertIn("column 'no_such_column' not in items.csv", text)
            self.assertIn("characters: no column for name", text)
            with contextlib.redirect_stdout(io.StringIO()) as printed:
                self.assertEqual(convert.main([str(base / "mapping.en.json"), "--check"]), 1)
            self.assertIn("error:", printed.getvalue())

    def test_synthetic_scale(self):
        """300 made-up items and 60 characters per language: every generated case must hold."""
        import random

        rng = random.Random(7)
        en_parts = ("ash", "brim", "cor", "dun", "el", "fen", "gor", "hal", "ith", "jor", "kel", "lum")
        en_nouns = ("bow", "kettle", "tonic", "lantern", "rope", "boots", "charm", "hammer", "flute")
        ko_parts = ("가", "누", "다", "로", "미", "보", "수", "아", "자", "차", "타", "하")
        ko_nouns = ("활", "주전자", "강장제", "등불", "밧줄", "장화", "부적", "망치", "피리")
        for language in ("en", "ko"):
            parts, nouns = (en_parts, en_nouns) if language == "en" else (ko_parts, ko_nouns)
            words = lambda n: "".join(rng.choice(parts) for _ in range(n)).capitalize()  # noqa: E731
            places = [dict(key=f"p{i}", title=words(3) + (" 마을" if language == "ko" else " Vale"),
                           exits=[f"p{(i + 1) % 20}", f"p{(i + 7) % 20}"]) for i in range(20)]
            chars = [dict(code=f"c{i}", name=words(2) + str(i), job="smith", home=f"p{i % 20}") for i in range(60)]
            items = [dict(code=f"i{i}", label=f"{words(2)} {rng.choice(nouns)}", price=rng.randint(1, 999),
                          seller=f"c{rng.randrange(60)}") for i in range(300)]
            with tempfile.TemporaryDirectory() as tmp:
                base = Path(tmp)
                for name, rows in (("items.json", items), ("chars.json", chars), ("places.json", places)):
                    (base / name).write_text(json.dumps(rows, ensure_ascii=False), encoding="utf-8")
                (base / "map.json").write_text(json.dumps(dict(
                    format="game-ai-mapping/1", language=language, sources=dict(
                        items=dict(file="items.json", columns=dict(id="code", name="label", price="price",
                                                                    sold_by="seller")),
                        characters=dict(file="chars.json", columns=dict(id="code", name="name", role="job",
                                                                         home="home")),
                        places=dict(file="places.json", columns=dict(id="key", name="title", links="exits"))))),
                    encoding="utf-8")
                mapping, data = convert.load(base / "map.json")
                out = convert.build(mapping, data)
            self.assertEqual(convert.check_outputs(out), [], language)
            self.assertEqual(len(out[f"cases.{language}.json"]["cases"]), 900)
            self.assertGreaterEqual(len(out["facts.json"]["speakers"]["*"]), 300 + 60 + 20)

    def test_cli_writes_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(convert.main([str(DATA / "mapping.ko.json"), "--out", tmp]), 0)
            names = sorted(p.name for p in Path(tmp).iterdir())
            self.assertEqual(names, ["actions.json", "cases.ko.json", "facts.json", "guard.ko.json",
                                     "objects.json", "personas.json", "routes.json"])
            RuleSet.load(str(Path(tmp) / "guard.ko.json"))


if __name__ == "__main__":
    unittest.main()
