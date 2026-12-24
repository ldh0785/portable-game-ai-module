"""Broken input at the edges: every request gets an answer, and one bad line never ends the service."""

import http.client
import io
import json
import threading
import time
import unittest

from game_ai.bridge import serve_lines
from game_ai.live import Live
from game_ai.remember import memory_service
from game_ai.service import Service
from game_ai.web import make_server

KEY = dict(world="w", player="p", speaker="s")
PERSONA = dict(voice="Baker", lines=["Hi!"])
BAD = [None, True, -1, 1e308, float("nan"), float("inf"), 10**400, "", "\ud800", "x" * 5000, "\0", [], [None], [[]], {}, {"a": None}]
REQUESTS = [
    dict(op="plan", actor=dict(id="a", level=5, zone="shed", coins=5), options=[dict(id="x", kind="k", base=1)], now=1.0),
    dict(op="population", args=dict(online=3, capacity=10)),
    dict(op="route", args=dict(graph={"a": ["b"]}, start="a", goal="b")),
    dict(KEY, op="cancel", token="t"),
    dict(KEY, op="reset"),
    dict(KEY, op="remember", label="home", value="x", now=1.0),
    dict(KEY, op="greet", persona=PERSONA, now=1.0),
    dict(KEY, op="begin", persona=PERSONA, text="hello", now=1.0, facts={"a": "b"}, actions=[dict(id="sell", label="x")]),
    dict(KEY, op="finish", token="t", answer="hi", now=2.0, objects=["x"]),
]


def places(value, path=()):
    yield path
    items = value.items() if isinstance(value, dict) else enumerate(value) if isinstance(value, list) else ()
    for key, child in items:
        yield from places(child, path + (key,))


def broken(request):
    """The request with each of its values replaced by each bad one."""
    for path in places(request):
        for bad in BAD:
            if not path:
                yield bad
                continue
            copy = json.loads(json.dumps(request))
            spot = copy
            for key in path[:-1]:
                spot = spot[key]
            spot[path[-1]] = bad
            yield copy


class Model:
    local = True

    def complete(self, messages):
        return "Hello there."

    def warm(self, messages):
        pass


class BoundaryTest(unittest.TestCase):
    def test_every_broken_request_is_answered_in_valid_json(self):
        service, tried = Service(), 0
        self.addCleanup(service.close)
        for request in REQUESTS:
            for bad in broken(request):
                reply = service.call(bad)
                json.dumps(reply, allow_nan=False)
                self.assertTrue(reply["ok"] or reply["code"], bad)
                tried += 1
        self.assertGreater(tried, 700)

    def test_the_bridge_survives_a_number_too_large_for_the_database(self):
        lines = [json.dumps(dict(KEY, op="reset", world=10**400)), json.dumps(dict(op="ops"))]
        out, service = io.BytesIO(), Service()
        self.addCleanup(service.close)
        serve_lines(service, io.BytesIO("\n".join(lines).encode()), out)
        first, second = map(json.loads, out.getvalue().splitlines())
        self.assertEqual(first["code"], "invalid_value")
        self.assertTrue(second["ok"])

    def test_http_answers_broken_bodies(self):
        service = memory_service(":memory:")
        server = make_server(service, port=0, live=Live(service, Model(), fields=["hometown"]))
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(service.close)
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)

        def post(path, body):
            conn = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=10)
            conn.request("POST", path, body)
            reply = json.loads(conn.getresponse().read())
            conn.close()
            return reply

        for body in (b"[" * 100000, b"\xff\xfe", b"", b"nul"):
            for path in ("/call", "/talk", "/memory"):
                self.assertEqual(post(path, body)["code"], "bad_json")
        warm = dict(KEY, persona=dict(voice="Baker", lines=[]))
        self.assertEqual(post("/warmup", json.dumps(warm))["code"], "bad_field")
        for now in (10**400, float("inf")):
            line = dict(KEY, persona=PERSONA, text="hi", now=now, stream=False)
            self.assertEqual(post("/talk", json.dumps(line))["code"], "invalid_value")
            self.assertFalse(post("/memory", json.dumps(dict(KEY, op="list", now=now)))["ok"])

    def test_turns_of_players_who_left_do_not_pile_up(self):
        service = Service()
        self.addCleanup(service.close)
        for i in range(service.chat.capacity + 300):
            service.call(dict(KEY, op="begin", player=f"p{i}", persona=PERSONA, text="hello", now=time.time()))
        self.assertLessEqual(len(service.turns), service.chat.capacity + 1)


if __name__ == "__main__":
    unittest.main()
