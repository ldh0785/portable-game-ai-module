import unittest

from game_ai import Persona
from game_ai.director import Director
from game_ai.policy import Actor, candidates
from game_ai.service import Service
from game_ai.speech import Dialogue, clean
from game_ai.systems import encounter


class OfflineReplyTest(unittest.TestCase):
    def test_no_model_says_offline_not_wait(self):
        chat = Dialogue()
        p = Persona("n", "brief", ("hello",), fallback="wait", offline="no model")
        d = Director(None, chat)
        job = d.begin_reply("w", "u", p, "z", "hi?", 0)
        self.assertEqual(d.finish_reply(job, 1), (True, "no model"))
        self.assertEqual(d.audit.summary(), {"offline": 1})
        # trusted facts still answer without a model
        job = d.begin_reply("w", "u", p, "z", "time?", 2, facts={"time?": "noon"})
        self.assertEqual(d.finish_reply(job, 3), (True, "noon"))

    def test_timeout_keeps_fallback(self):
        chat = Dialogue()
        p = Persona("n", "brief", ("hello",), fallback="wait", offline="no model")
        turn = chat.begin("w", "u", p, "z", "hi?", 0, ttl=5)
        self.assertEqual(chat.finish(turn, "late answer", 9), "wait")

    def test_service_offline_flag(self):
        s = Service()
        persona = dict(voice="brief", lines=["hi"], fallback="wait", offline="no model")
        base = dict(world="w", player="u", speaker="n", persona=persona)
        t = s.call(dict(op="begin", text="hi?", now=0, **base))
        self.assertTrue(t["ok"], t)
        r = s.call(dict(op="finish", token=t["result"]["token"], now=1, offline=True, **base))
        self.assertEqual(r["result"], "no model")


class CleanupTest(unittest.TestCase):
    def test_forbid_is_configurable(self):
        self.assertFalse(clean("a <b>"))
        self.assertTrue(clean("a <b>", forbid=""))
        self.assertTrue(clean("ahoy \U0001f3f4\u200d\u2620\ufe0f"))  # emoji joined by U+200D
        self.assertFalse(clean("a\u202eb"))  # bidi override stays rejected
        self.assertFalse(clean("a\u200bb"))  # zero-width space stays rejected
        chat = Dialogue(forbid="")
        p = Persona("n", "brief", ("hello",))
        turn = chat.begin("w", "u", p, "z", "hi", 0)
        self.assertEqual(chat.finish(turn, "x < y #1", 1, allow=lambda _: True), "x < y #1")

    def test_encounter_dedupes(self):
        actor = Actor("w", "a", "player", 1, hp=0.5)
        ops = list(encounter(actor, [("t", 5, 1), ("t", 5, 1)], ["potion", "potion"],
                             [("slash", "fight", 2, 1, 0), ("slash", "fight", 2, 1, 0)]))
        self.assertEqual([o.id for o in ops], ["heal/potion", "use/slash/t"])
        candidates(actor, ops, 0)  # no duplicate-ID error

    def test_limits_checked_first(self):
        blocked = Actor("w", "a", "player", 1, hp=0.5, blocked=True)
        with self.assertRaises(ValueError):
            candidates(blocked, (), 0, critical_hp=0)


if __name__ == "__main__":
    unittest.main()
