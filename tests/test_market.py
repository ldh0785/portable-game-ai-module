"""Fictional shops only. No model, server or game installation required."""
import json
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import Mock

from game_ai.knowledge import decide
from game_ai.project import preview, validate
from tests.test_knowledge import project, row


def product(**fields):
    return dict(name="바람 전지", scope="*", base=12, step=0, tiers=[], seller="부품점") | fields


class MarketTests(unittest.TestCase):
    def setUp(self):
        self.p = project("limited")
        self.doc = self.p["knowledge"]
        self.doc["products"] = [product()]

    def ask(self, text, **kwargs):
        return decide(self.doc, "one", text, **kwargs)

    def answer(self, text, **kwargs):
        return self.ask(text, **kwargs)["evidence"][0]["answer"]

    def test_partial_legacy_and_catalog(self):
        self.doc["rows"] = [row("바람 결정 얼마예요?", "90닢")]
        for q in ("바람 가루 가격", "바람 전지팩 가격", "작은 바람 전지 가격"):
            self.assertEqual(self.ask(q)["route"], "fallback", q)
        self.doc["products"].append(product(name="작은 바람 전지", base=1))
        self.assertIn("1골드", self.answer("작은 바람 전지는 얼마예요?"))
        self.assertEqual(self.ask("바람 전지와 작은 바람 전지 가격")["reason"], "ambiguous")

    def test_linear_and_tiers(self):
        self.doc["products"] = [product(step=3)]
        self.assertEqual(self.ask("바람 전지 100레벨 가격")["reason"], "level")
        self.assertIn("18골드", self.answer("바람 전지 100레벨 가격", level=3))
        self.doc["products"] = [product(tiers=[dict(level=5,price=50),dict(level=10,price=80)])]
        validate(self.p)
        for level,price in [(1,12),(4,12),(5,50),(9,50),(10,80),(9999,80)]:
            self.assertIn(str(price)+"골드",self.answer("바람 전지 가격",level=level))

    def test_overrides_and_units(self):
        self.doc["products"].append(product(scope="one", currency="크레딧", base=0))
        self.assertIn("0크레딧",self.answer("바람 전지 몇 크레딧?"))
        self.assertIn("12골드",decide(self.doc,"two","바람 전지 가격")["evidence"][0]["answer"])

    def test_english_adapter(self):
        self.p["npcs"][0]["language"]="en"
        self.doc["products"]=[product(name="Ion Cell", currency="credits", unit="packs", code="c1")]
        quote=Mock(return_value=32)
        inventory=Mock(return_value=(int(time.time()), 4))
        def ask(text):
            return preview(self.p,dict(text=text,npc="one",level=9),dict(quote=quote,inventory=inventory))
        self.assertEqual(ask("How much is the Ion Cell?")["final"],"Ion Cell costs 32 credits.")
        quote.assert_called_once_with("one","c1",9)
        self.assertEqual(ask("Ion Cell stock?")["final"],"Ion Cell has 4 packs in stock.")
        inventory.assert_called_once_with("one","c1")
        quote.return_value=None
        self.assertEqual(ask("Ion Cell price?")["status"],"fallback")

    def test_host_ids_without_language_parsing(self):
        self.doc["products"] = [product(code="cell-24",unit="상자")]
        sources = {"inventory":lambda npc,code: (int(time.time()), 3)}
        opts = dict(sources=sources, category="stock", stock_intent="count", item_id="cell-24")
        self.assertIn("3상자", self.answer("?", **opts))
        opts["item_id"] = "missing"
        self.assertEqual(self.ask("바람 전지", **opts)["route"], "fallback")

    def test_live_and_seller(self):
        self.assertIn("부품점",self.answer("바람 전지 어디서 사나요?"))
        self.assertEqual(self.ask("바람 전지 재고는?")["route"],"fallback")
        with tempfile.TemporaryDirectory() as tmp:
            f=Path(tmp)/"counts.json"
            opts={"inventory":f}
            for age,value,reason in [(0,3,"inventory"),(0,0,"inventory"),(61,5,"stale"),
                                     (-100,2,"stale"),(0,-1,"no_inventory"),(0,True,"no_inventory")]:
                data=dict(updated_at=int(time.time())-age,counts={"one":{"바람 전지":value}})
                f.write_text(json.dumps(data),encoding="utf8")
                r=self.ask("바람 전지 지금 몇 개 남았어?",sources=opts)
                self.assertEqual(r["reason"],reason)
                if reason=="inventory":
                    self.assertIn(str(value)+"개",r["evidence"][0]["answer"])
            f.write_text("{",encoding="utf8")
            self.assertEqual(self.ask("바람 전지 품절?",sources=opts)["route"],"fallback")

    def test_sales_not_counts(self):
        self.doc["rows"]=[row("별 가루 판매처는?","해변",kind="stock")]
        self.doc["policies"]["*"]["stock"]=dict(mode="reference",source="project")
        self.assertEqual(self.ask("별 가루 재고는?")["route"],"fallback")
        self.assertEqual(self.ask("별 가루 어디서 사요?")["evidence"][0]["answer"],"해변")

    def test_invalid_inputs(self):
        for invalid in [dict(step=True),dict(scope="missing"),dict(base=-1),dict(unit=""),
                        dict(tiers=[dict(level=1,price=3)]),dict(step=1,tiers=[dict(level=2,price=1)])]:
            self.doc["products"]=[product(**invalid)]
            with self.assertRaises(ValueError):
                validate(self.p)
        self.doc["products"]=[product(),product()]
        with self.assertRaises(ValueError):
            validate(self.p)

