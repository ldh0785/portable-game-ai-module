import json
import threading
import unittest
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor

from game_ai.policy import Option
from game_ai.service import Service
from game_ai.web import make_server


class ServiceTest(unittest.TestCase):
    def setUp(self):
        self.svc = Service()

    def tearDown(self):
        self.svc.close()

    def test_register_and_discover(self):
        self.svc.register("echo_zone", lambda s, r: {"zone": r["zone"]})
        self.assertEqual(self.svc.call({"op": "echo_zone", "zone": "dock"}),
                         {"ok": True, "result": {"zone": "dock"}})
        self.assertIn("echo_zone", self.svc.call({"op": "ops"})["result"]["ops"])
        with self.assertRaises(ValueError):
            self.svc.register("echo_zone", lambda s, r: None)
        self.svc.register("echo_zone", lambda s, r: 1, replace=True)
        self.assertEqual(self.svc.call({"op": "echo_zone"})["result"], 1)

    def test_custom_plan_system(self):
        self.svc.register_system("fishing", lambda a, args: [Option("fish/" + args["spot"], "farm", args["spot"])])
        out = self.svc.call({
            "op": "plan", "now": 1, "systems": {"fishing": {"spot": "pier"}},
            "actor": dict(world="w", id="u", role="player", revision=2),
        })
        self.assertEqual(out["result"]["choices"], [dict(id="fish/pier", kind="farm", target="pier", cost=0)])

    def test_error_codes(self):
        cases = [
            ([1], "bad_request"),
            ({"op": "dance"}, "unknown_op"),
            ({"op": "plan", "now": 1}, "missing_field"),
            ({"op": "plan", "now": 1, "actor": {"world": "w"}}, "bad_field"),
            ({"op": "finish", "world": "w", "player": "u", "speaker": "n", "now": 0,
              "token": "x", "guard": "fr"}, "invalid_value"),
        ]
        for request, code in cases:
            self.assertEqual(self.svc.call(request)["code"], code, request)
        self.assertEqual(self.svc.call_json(b"{"), {"ok": False, "error": "invalid request", "code": "bad_json"})
        self.assertEqual(self.svc.call_json(b"[" * 100000)["code"], "bad_json")
        self.assertEqual(self.svc.call_json(b" " * 300000)["code"], "too_large")
        self.assertEqual(self.svc.call({"op": "plan", "now": 1})["field"], "actor")

    def test_chat_without_a_game(self):
        """A plain chat bot: no actors, zones or plans, only the dialogue operations."""
        persona = dict(voice="friendly helper", lines=["Hi! Ask me anything."], kind="npc")
        scope = dict(world="discord-guild-1", player="user-42", speaker="helper")
        hello = self.svc.call({**scope, "op": "greet", "now": 0, "persona": persona})
        self.assertEqual(hello["result"], "Hi! Ask me anything.")
        turn = self.svc.call({**scope, "op": "begin", "now": 1, "persona": persona, "text": "What can you do?"})
        self.assertEqual(turn["result"]["messages"][-1], {"role": "user", "content": "What can you do?"})
        done = self.svc.call({**scope, "op": "finish", "now": 2, "token": turn["result"]["token"],
                              "answer": "I can chat and remember notes you allow."})
        self.assertEqual(done["result"], "I can chat and remember notes you allow.")

    def test_threads(self):
        persona = dict(voice="v", lines=["hi"])

        def talk(i):
            scope = dict(world="w", player=f"u{i}", speaker="n")
            t = self.svc.call({**scope, "op": "begin", "now": 0, "persona": persona, "text": "hey"})
            return self.svc.call({**scope, "op": "finish", "now": 1, "token": t["result"]["token"],
                                  "answer": f"answer {i}"})["result"]

        with ThreadPoolExecutor(8) as pool:
            self.assertEqual(sorted(pool.map(talk, range(32))), sorted(f"answer {i}" for i in range(32)))


class WebTest(unittest.TestCase):
    def setUp(self):
        self.svc = Service()
        self.server = make_server(self.svc, port=0, token="secret")
        self.url = "http://127.0.0.1:%d" % self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.svc.close()

    def post(self, body, token="secret", path="/call"):
        req = urllib.request.Request(self.url + path, data=body, method="POST")
        if token:
            req.add_header("Authorization", "Bearer " + token)
        try:
            with urllib.request.urlopen(req, timeout=5) as res:
                return res.status, json.loads(res.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read())

    def test_call_and_auth(self):
        body = json.dumps({"op": "route", "args": {"graph": {"a": ["b"]}, "start": "a", "goal": "b"}}).encode()
        self.assertEqual(self.post(body), (200, {"ok": True, "result": ["b"]}))
        self.assertEqual(self.post(body, token=None)[0], 401)
        self.assertEqual(self.post(body, path="/other")[0], 404)
        self.assertEqual(self.post(b"x" * 300000)[0], 413)
        status, reply = self.post(b"{")
        self.assertEqual((status, reply["code"]), (200, "bad_json"))
        req = urllib.request.Request(self.url + "/ops", headers={"Authorization": "Bearer secret"})
        with urllib.request.urlopen(req, timeout=5) as res:
            self.assertIn("finish", json.loads(res.read())["result"]["ops"])


if __name__ == "__main__":
    unittest.main()
