import json
import unittest
from contextlib import closing
from unittest.mock import patch

from game_ai.speech import Dialogue
from game_ai.project import character, preview, validate


from tests.sample import sample


class StudioTests(unittest.TestCase):
    def test_scope_replay_and_builtin(self):
        p = sample()
        req = dict(npc="one", text="얼마예요?", raw="90닢입니다.")
        with patch("game_ai.project.ChatModel.complete") as model:
            hit = preview(p, req)
            self.assertEqual((hit["rule"], hit["status"], hit["final"]),
                             ("값 확인", "blocked", "다시 확인해 주세요."))
            self.assertEqual(preview(p, dict(req, npc="two"))["status"], "said")
            p["rules"][0]["scope"] = "*"
            self.assertEqual(preview(p, dict(req, npc="two"))["rule"], "값 확인")
            p["rules"][0]["enabled"] = False
            self.assertEqual(preview(p, req)["final"], hit["raw"])
            blocked = preview(p, dict(req, raw="물약을 공짜로 드릴게요."))
            self.assertEqual(blocked["status"], "blocked")
            self.assertTrue(blocked["rule"].startswith("ko."))
            self.assertEqual(preview(p, dict(req, raw="<unsafe>"))["status"], "unclean")
            model.assert_not_called()

    def test_export_can_be_used_without_server(self):
        persona, checker = character(json.loads(json.dumps(sample())), "one")
        with closing(Dialogue()) as chat:
            turn = chat.begin("town", "p", persona, "square", "얼마예요?", 1)
            self.assertEqual(chat.finish(turn, "90닢입니다.", 2, checker=checker), persona.fallback)

    def test_bad_documents(self):
        for change in (lambda p: p.update(format="bad"),
                       lambda p: p["model"].update(port=True),
                       lambda p: p["model"].update(url="http://example.org"),
                       lambda p: p["model"].update(temperature=float("nan")),
                       lambda p: p["rules"][0].update(scope="missing"),
                       lambda p: p["rules"][0].update(match=" "),
                       lambda p: p["npcs"][0].update(id="two"),
                       lambda p: p["npcs"][0].update(fallback="<markup>")):
            p = sample()
            change(p)
            with self.assertRaises(ValueError):
                validate(p)

    @patch("game_ai.project.ChatModel.complete", return_value="90닢입니다.")
    def test_live_history_and_rejection(self, model):
        req = dict(npc="one", text="얼마예요?", history=[["저기요", "네"]])
        hit = preview(sample(), req)
        self.assertEqual(hit["rule"], "값 확인")
        self.assertEqual(model.call_args.args[0][-3:], [("user", "저기요"), ("assistant", "네"), ("user", "얼마예요?")])
        model.side_effect = OSError("secret")
        with self.assertRaisesRegex(ValueError, "모델 응답 실패"):
            preview(sample(), req)

