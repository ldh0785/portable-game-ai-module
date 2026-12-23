"""Live turns: event order, checked text only, cancellation, warm-up, SSE and the engine clients."""

import http.client
import json
import shutil
import subprocess
import threading
import time
import unittest
from pathlib import Path

from game_ai.live import Live
from game_ai.model import ChatModel
from game_ai.service import Service
from game_ai.web import make_server

ROOT = Path(__file__).resolve().parents[1]
ASK = dict(world="w", player="p", speaker="baker", text="Hello there",
           persona=dict(voice="Baker", lines=["Hi!"], fallback="Not now."))


class Model:
    local = True

    def __init__(self, answer="Fresh bread!", wait=0.0):
        self.answer, self.wait, self.warmed = answer, wait, []

    def complete(self, messages):
        time.sleep(self.wait)
        if isinstance(self.answer, Exception):
            raise self.answer
        return self.answer

    def warm(self, messages):
        self.warmed.append(messages)


class LiveTest(unittest.TestCase):
    def live(self, model=None, **options):
        service = Service()
        self.addCleanup(service.close)
        return Live(service, model or Model(), **options)

    def run_events(self, live, request=ASK):
        return [e for e in live.events(request) if e]

    def names(self, events):
        return [e["event"] for e in events]

    def test_order(self):
        events = self.run_events(self.live())
        self.assertEqual(self.names(events), ["thinking_start", "thinking_end", "done"])
        self.assertEqual((events[-1]["event"], events[-1]["answer"], events[-1]["status"]),
                         ("done", "Fresh bread!", "said"))

    def test_a_rejected_line_never_reaches_the_screen(self):
        events = self.run_events(self.live(Model("I gave you 100 gold coins.")))
        self.assertNotIn("gold", json.dumps(events))
        self.assertEqual((events[-1]["answer"], events[-1]["status"]), ("Not now.", "blocked"))

    def test_model_failure_still_ends_thinking_and_answers(self):
        for error in (OSError(), ValueError("empty answer")):
            events = self.run_events(self.live(Model(error)))
            self.assertEqual(self.names(events), ["thinking_start", "thinking_end", "done"])
            self.assertEqual((events[-1]["answer"], events[-1]["status"]), ("Not now.", "model_error"))

    def test_a_known_fact_needs_no_thinking(self):
        events = self.run_events(self.live(), dict(ASK, facts={"Hello there": "Nine to six."}))
        self.assertEqual(self.names(events), ["done"])
        self.assertEqual(events[0]["answer"], "Nine to six.")

    def test_bad_request_is_one_error(self):
        self.assertEqual(self.run_events(self.live(), {"text": "hi"}),
                         [dict(event="error", code="missing_field", field="world")])

    def test_newer_line_cancels_the_older_one(self):
        live = self.live(Model(wait=0.15))
        first = live.events(ASK)
        self.assertEqual(next(first)["event"], "thinking_start")
        second = self.run_events(live, dict(ASK, text="Something else"))
        self.assertEqual(self.names([e for e in first if e]), ["thinking_end", "cancelled"])
        self.assertEqual(second[-1]["event"], "done")

    def test_leaving_cancels_only_that_turn(self):
        live = self.live(Model(wait=0.1))
        old = live.events(ASK)
        next(old)
        new = live.events(dict(ASK, text="Second"))
        next(new)
        old.close()  # must not cancel the newer turn
        self.assertEqual(self.names([e for e in new if e])[-1], "done")
        gone = live.events(dict(ASK, text="Third"))
        next(gone)
        gone.close()
        self.assertFalse(live.service.chat.pending)

    def test_custom_reply(self):
        def boom(request):
            raise RuntimeError("host bug")
        self.assertEqual(self.run_events(self.live(reply=lambda r: "Hi " + r["text"]))[-1]["answer"], "Hi Hello there")
        self.assertEqual(self.names(self.run_events(self.live(reply=lambda r: None)))[-1], "cancelled")
        self.assertEqual(self.run_events(self.live(reply=boom))[-1], dict(event="error", code="reply_failed"))

    def test_waiting_ticks(self):
        events = list(self.live(Model(wait=0.12), beat=0.03).events(ASK))
        self.assertIn(None, events)

    def test_talk_without_a_stream(self):
        out = self.live(Model("빵이 👩‍🍳 있어")).talk(ASK)
        self.assertEqual(out["result"]["answer"], "빵이 👩‍🍳 있어")
        self.assertEqual(self.live().talk({})["code"], "missing_field")

    def wait_for(self, check):
        for _ in range(100):
            if check():
                return
            time.sleep(0.01)
        self.fail("timed out")

    def test_warmup_reads_what_the_turn_will_send(self):
        model = Model()
        live = self.live(model)
        long = dict(ASK, persona=dict(ASK["persona"], voice="Baker. " + "Knows every street of the town. " * 120))
        self.assertEqual(live.warmup(ASK), dict(status="short"))
        self.assertEqual(live.warmup(long), dict(status="started"))
        self.wait_for(lambda: model.warmed)
        self.assertEqual(live.warmup(long), dict(status="fresh"))
        begun = live.service.call(dict(long, op="begin", now=1))["result"]["messages"][0]["content"]
        self.assertTrue(begun.startswith(model.warmed[0][0][1]))
        self.assertGreater(len(model.warmed[0][0][1]), 3000)

    def test_warmup_never_delays_players_or_costs_money(self):
        long = dict(ASK, persona=dict(ASK["persona"], voice="Baker. " * 900))
        live = self.live(Model(wait=0.1))
        turn = live.events(ASK)
        next(turn)
        self.assertEqual(live.warmup(long), dict(status="busy"))
        list(turn)
        self.assertEqual(live.warmup(long), dict(status="started"))
        paid = self.live(ChatModel("m", "https://llm.example.com/v1/chat/completions"))
        self.assertEqual(paid.warmup(long), dict(status="remote"))

    def test_failed_warmup_can_run_again(self):
        model = Model()
        model.warm = lambda m: (_ for _ in ()).throw(OSError())
        live = self.live(model)
        long = dict(ASK, persona=dict(ASK["persona"], voice="Baker. " * 900))
        self.assertEqual(live.warmup(long)["status"], "started")
        self.wait_for(lambda: not live._warm)


class WebTest(unittest.TestCase):
    def serve(self, model=None, **options):
        service = Service()
        live = Live(service, model, **options) if model else None
        server = make_server(service, port=0, live=live)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(service.close)
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        return server.server_address[1], live

    def post(self, port, path, body):
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
        self.addCleanup(conn.close)
        conn.request("POST", path, body if isinstance(body, bytes) else json.dumps(body))
        return conn, conn.getresponse()

    def test_stream(self):
        port, _ = self.serve(Model("안녕!", wait=0.2))
        clock = time.monotonic()
        _, reply = self.post(port, "/talk", ASK)
        self.assertTrue(reply.getheader("Content-Type").startswith("text/event-stream"))
        self.assertEqual(reply.readline(), b"event: thinking_start\n")
        self.assertLess(time.monotonic() - clock, 0.15)  # before the model answered
        body = reply.read().decode()
        self.assertEqual(json.loads(body.split("event: done\ndata: ")[1])["answer"], "안녕!")

    def test_plain_reply_warmup_and_errors(self):
        port, _ = self.serve(Model())
        read = lambda path, body: json.loads(self.post(port, path, body)[1].read())
        self.assertEqual(read("/talk", dict(ASK, stream=False))["result"]["answer"], "Fresh bread!")
        self.assertEqual(read("/warmup", ASK), dict(ok=True, result=dict(status="short")))
        self.assertEqual(read("/warmup", {})["code"], "missing_field")
        self.assertEqual(read("/talk", b"{")["code"], "bad_json")
        self.assertEqual(read("/talk", b"[]")["code"], "bad_request")
        bare, _ = self.serve()
        self.assertEqual(json.loads(self.post(bare, "/talk", ASK)[1].read())["code"], "no_model")

    def test_many_players_at_once(self):
        port, _ = self.serve(Model(wait=0.05))
        go, out = threading.Barrier(80), []

        def player(i):
            go.wait()
            try:
                out.append(json.loads(self.post(port, "/talk", dict(ASK, player=f"p{i}", stream=False))[1].read())["ok"])
            except OSError as e:
                out.append(e)

        threads = [threading.Thread(target=player, args=(i,)) for i in range(80)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual(out, [True] * 80)

    def test_closing_the_connection_cancels(self):
        port, live = self.serve(Model(wait=0.6), beat=0.05)
        conn, reply = self.post(port, "/talk", ASK)
        reply.readline()
        self.assertTrue(live.service.chat.pending)
        reply.close()
        conn.close()
        for _ in range(40):
            if not live.service.chat.pending:
                return
            time.sleep(0.01)
        self.fail("still pending")

    @unittest.skipUnless(shutil.which("node"), "node not found")
    def test_node_client(self):
        port, _ = self.serve(Model("안녕! Fresh bread.", wait=0.05))
        script = (f'import {{ talk, warmup }} from "{(ROOT / "examples/node/live.mjs").as_uri()}";'
                  "const log = [];const url = process.argv[1], ask = JSON.parse(process.argv[2]);"
                  "log.push((await warmup(url, ask)).result.status);"
                  "const on = { thinkingStart: () => log.push('start'), thinkingEnd: () => log.push('end'),"
                  "done: e => log.push(e.status, e.answer), error: c => log.push(c) };"
                  "await talk(url, ask, on);await talk('http://127.0.0.1:1', ask, on);console.log(JSON.stringify(log));")
        run = subprocess.run(["node", "--input-type=module", "-e", script, f"http://127.0.0.1:{port}", json.dumps(ASK)],
                             capture_output=True, text=True, encoding="utf8", timeout=30)
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertEqual(json.loads(run.stdout), ["short", "start", "end", "said", "안녕! Fresh bread.", "unreachable"])


if __name__ == "__main__":
    unittest.main()
