import unittest

from game_ai.market import matching


class PersonaEditorTests(unittest.TestCase):
    def test_compound(self):
        for name, question in [
            ("수리 키트", "저는 80레벨입니다. 수리 키트 가격은?"),
            ("연료", "가방이 텅 비었는데요, 연료 몇 개 남았나요?"),
            ("공구", "방금 왔는데 공구 재고는?"),
            ("ion pack", "I am level 7. How much is the Ion Pack?"),
            ("tea", "Hello, tea price?"),
        ]:
            with self.subTest(question=question):
                self.assertEqual(matching({name},question),{name})

    def test_preserve_ambiguity(self):
        self.assertFalse(matching({"연료"}, "들렀어요. 고급 연료 가격은?"))
        self.assertFalse(matching({"tea"}, "Hello, blue tea price?"))
        self.assertEqual(len(matching({"망치","연료"}, "망치 가격은? 연료도 얼마야?")),2)

