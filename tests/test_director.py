import unittest

from game_ai import Brain, Dialogue, Persona
from game_ai.bridge import Session
from game_ai.demo import Station
from game_ai.director import Director


class Integration(unittest.TestCase):
    def test_rules_and_direct_facts(self):
        game = Station()
        chat = Dialogue()
        self.addCleanup(chat.close)
        director = Director(Brain(game), chat)
        self.addCleanup(director.close)
        j = director.begin_action("station", "trader", 0)
        self.assertTrue(director.finish_action(j, 0))
        self.assertFalse(director.finish_action(j, 1))
        pilot = Persona("pilot", "brief", ("hello",), fallback="stand by")
        args = ("station", "guest", pilot, "dock", "time", 1)
        self.assertEqual(
            director.finish_reply(director.begin_reply(*args), 1), (True, "stand by")
        )
        j = director.begin_reply(*args, facts={"time": "noon"})
        self.assertEqual(director.finish_reply(j, 1), (True, "noon"))
        self.assertEqual(director.finish_reply(j, 1), (True, None))

    def test_optional_model_and_cancel(self):
        class Stub:
            def complete(self, messages):
                return "ready"

        chat = Dialogue()
        self.addCleanup(chat.close)
        ai = Director(Brain(Station()), chat, Stub())
        self.addCleanup(ai.close)
        args = ("s", "u", Persona("n", "brief", ("hello",)), "zone", "hi", 0)
        j = ai.begin_reply(*args)
        j.result.result(timeout=2)
        self.assertEqual(ai.finish_reply(j, 1), (True, "ready"))
        other = ai.begin_reply(*args)
        chat.cancel(("s", "u", "n"))
        other.result.result(timeout=2)
        self.assertEqual(ai.finish_reply(other, 1), (True, None))

    def test_bridge_replay(self):
        sess = Session()
        self.addCleanup(sess.chat.close)
        req = dict(world="a", player="b", speaker="c", now=0)
        job = sess.handle(
            dict(
                req,
                op="begin",
                persona={"voice": "calm", "lines": ["hi"]},
                text="hi",
                zone="test",
            )
        )
        done = dict(req, op="finish", answer="hello", token=job["token"])
        self.assertIsNone(sess.handle(dict(done, player="another")))
        self.assertEqual(sess.handle(done), "hello")
        self.assertIsNone(sess.handle(done))

    def test_bridge_generated_candidates(self):
        sess = Session()
        self.addCleanup(sess.chat.close)
        req = dict(
            op="plan",
            actor=dict(world="w", id="p", role="player", revision=2, zone="home"),
            now=0,
            systems={
                "objectives": {
                    "tasks": [dict(id="q", zone="field", required=2)],
                    "graph": {"home": ["field"]},
                }
            },
        )
        self.assertEqual(sess.handle(req)["ids"], ["route/q"])


class Boundaries(unittest.TestCase):
    def test_expiry_even_for_direct_response(self):
        chat = Dialogue()
        self.addCleanup(chat.close)
        speaker = Persona("pilot", "short", ("hi",), fallback="later")
        turn = chat.begin("w", "p", speaker, "dock", "time", 0, facts={"time": "now"})
        self.assertEqual(chat.finish(turn, None, 20), "later")

    def test_non_speaker(self):
        session = Session()
        self.addCleanup(session.chat.close)
        args = dict(
            world="w",
            player="p",
            speaker="door",
            now=1,
            persona=dict(kind="object", lines=[], voice=""),
        )
        self.assertIsNone(session.handle(dict(args, op="greet")))
        self.assertIsNone(session.handle(dict(args, op="begin", text="x", zone="z")))
