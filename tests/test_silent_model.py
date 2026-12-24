"""A model server that stops answering must cost a player one wait, not one per question asked of it."""

import json
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest.mock import patch

from game_ai import model as module
from game_ai.model import ChatModel


class SilentTest(unittest.TestCase):
    def setUp(self):
        self.asked, self.mode, self.free = 0, "ok", threading.Event()
        test = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                said = self.rfile.read(int(self.headers["Content-Length"])).decode()
                test.asked += 1
                if test.mode == "hang" or "slow" in said:
                    test.free.wait(5)
                    return
                data = json.dumps({"choices": [{"message": {"content": "Hello."}}]}).encode()
                self.send_response(200)
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def log_message(self, *args):
                pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.model = ChatModel("m", f"http://127.0.0.1:{self.server.server_port}/v1/chat/completions", timeout=0.5)
        for p in (patch.object(ChatModel, "load_later", lambda self: None), patch.object(module, "RETRY", 0.4)):
            p.start()
            self.addCleanup(p.stop)
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.addCleanup(self.free.set)

    def ask(self, text="hi"):
        return self.model.complete([("user", text)])

    def test_silence_costs_one_wait_and_ends_by_itself(self):
        self.mode = "hang"
        start = time.monotonic()
        for _ in range(4):
            with self.assertRaises(OSError):
                self.ask()
        self.assertLess(time.monotonic() - start, 1)
        self.assertEqual(self.asked, 1)
        self.mode = "ok"
        time.sleep(0.5)
        self.assertEqual(self.ask(), "Hello.")
        self.assertEqual(self.ask(), "Hello.")

    def test_one_slow_answer_does_not_shut_others_out(self):
        errors = []

        def slow():
            try:
                self.ask("slow")
            except OSError as exc:
                errors.append(exc)

        waiting = threading.Thread(target=slow)
        waiting.start()
        time.sleep(0.2)
        self.assertEqual(self.ask(), "Hello.")
        waiting.join()
        self.assertEqual(len(errors), 1)
        self.assertEqual(self.ask(), "Hello.")


if __name__ == "__main__":
    unittest.main()
