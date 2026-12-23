import unittest

from game_ai.knowledge import classify, decide
from tests.test_knowledge import project, row




class TuningTests(unittest.TestCase):
    def test_category(self):
        for text, kind in [
            ("횃불 지금 재고 얼마나 남았어?", "stock"), ("횃불 몇 개 남았어?", "stock"),
            ("횃불 가격은 얼마야?", "price"), ("횃불 재고 할인 가격은 얼마야?", "price"),
            ("How much stock is left?", "stock"), ("How much gold?", "price"),
            ("등대 임무 보상이 얼마야?", "quest"), ("여기서 얼마나 멀어?", "other"),
            ("항구까지 가려면 얼마나 걸려?", "place"), ("재고는 얼마나 돼?", "stock")
        ]:
            with self.subTest(text=text):
                self.assertEqual(classify(text), kind)

    def test_lookup_priority(self):
        doc = project("limited")["knowledge"]
        doc["rows"].append(row("횃불 재고는?", "4개", kind="stock"))
        doc["policies"]["*"]["stock"] = dict(mode="limited", source="project")
        text = "횃불 지금 재고 얼마나 남았어?"
        self.assertEqual(decide(doc,"one",text)["evidence"][0]["answer"],"4개")
        self.assertEqual(decide(doc,"one",text,category="price")["kind"],"price")
        doc["rows"].append(row(text,"7골드"))
        self.assertEqual(decide(doc,"one",text)["kind"],"price")

