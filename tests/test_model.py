"""ChatModel against fake loopback servers: OpenAI-compatible and Claude Messages."""

import json
import os
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest.mock import patch

from game_ai.model import PRESETS, ChatModel, LocalModel, strip_thinking


class Fake:
    """Records the last request and answers with a canned JSON body."""

    def __init__(self, reply, status=200):
        fake = self
        self.reply, self.status, self.seen = reply, status, None

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                size = int(self.headers["Content-Length"])
                fake.seen = dict(
                    path=self.path,
                    headers={k.lower(): v for k, v in self.headers.items()},
                    body=json.loads(self.rfile.read(size)),
                )
                data = fake.reply if isinstance(fake.reply, bytes) else json.dumps(fake.reply).encode()
                self.send_response(fake.status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def log_message(self, *args):
                pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.port = self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def url(self, path):
        return f"http://127.0.0.1:{self.port}{path}"

    def close(self):
        self.server.shutdown()
        self.server.server_close()


def openai_reply(text):
    return {"choices": [{"message": {"role": "assistant", "content": text}}]}


class ChatModelTest(unittest.TestCase):
    def serve(self, reply, status=200):
        fake = Fake(reply, status)
        self.addCleanup(fake.close)
        return fake

    def test_a_slow_load_is_not_hung_up_on(self):
        """Like Ollama: the first request loads the model, and hanging up cancels the load."""
        ready, hung_up, first = threading.Event(), threading.Event(), threading.Semaphore(1)

        class Loading(BaseHTTPRequestHandler):
            def do_POST(self):
                self.rfile.read(int(self.headers["Content-Length"]))
                if not ready.is_set() and first.acquire(blocking=False):
                    self.connection.settimeout(1)
                    try:
                        gone = self.connection.recv(1) == b""
                    except TimeoutError:
                        gone = False
                    first.release()
                    if gone:
                        hung_up.set()
                        return
                    ready.set()
                ready.wait(5)
                data = json.dumps(openai_reply("Hello")).encode()
                self.send_response(200)
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                try:
                    self.wfile.write(data)
                except OSError:
                    pass

            def log_message(self, *args):
                pass

        server = ThreadingHTTPServer(("127.0.0.1", 0), Loading)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        model = ChatModel("m", f"http://127.0.0.1:{server.server_port}/v1/chat/completions", timeout=0.3)
        with self.assertRaises(TimeoutError):
            model.complete([("user", "hi")])
        self.assertTrue(hung_up.wait(2))
        self.assertTrue(ready.wait(5), "nobody waited for the load")
        for _ in range(20):
            if not any(t.name == "model load" for t in threading.enumerate()):
                break
            time.sleep(0.05)
        self.assertEqual(model.complete([("user", "hi")]), "Hello")

    def test_no_think_reaches_ollama(self):
        def effort(**options):
            return ChatModel.preset("ollama", "m", **options)._request([("user", "hi")])[0].get("reasoning_effort")

        self.assertEqual(effort(no_think=True), "none")
        self.assertEqual(effort(no_think=True, reasoning="low"), "low")
        self.assertIsNone(effort())
        self.assertNotIn("reasoning_effort", ChatModel("m", no_think=True)._request([("user", "hi")])[0])

    def test_openai_style_with_key_from_environment(self):
        fake = self.serve(openai_reply("<think>hmm</think>\n안녕하세요."))
        model = ChatModel("m", fake.url("/v1/chat/completions"), key_env="TEST_GAME_AI_KEY", no_think=True)
        with patch.dict(os.environ, {"TEST_GAME_AI_KEY": "k-123"}):
            self.assertEqual(model.complete([("system", "s"), ("user", "hi")]), "안녕하세요.")
        self.assertEqual(fake.seen["path"], "/v1/chat/completions")
        self.assertEqual(fake.seen["headers"]["authorization"], "Bearer k-123")
        body = fake.seen["body"]
        self.assertEqual(body["messages"][1], {"role": "user", "content": "hi"})
        self.assertEqual(body["chat_template_kwargs"], {"enable_thinking": False})
        self.assertEqual((body["temperature"], body["top_p"], body["max_tokens"]), (0.32, 0.8, 224))
        self.assertNotIn("reasoning_effort", body)
        self.assertNotIn("k-123", repr(model))

    def test_reasoning_effort(self):
        fake = self.serve(openai_reply("ok"))
        ChatModel("m", fake.url("/v1/chat/completions"), reasoning="none").complete([("user", "hi")])
        self.assertEqual(fake.seen["body"]["reasoning_effort"], "none")

    def test_missing_key_fails_before_any_request(self):
        fake = self.serve(openai_reply("x"))
        model = ChatModel("m", fake.url("/v1/chat/completions"), key_env="TEST_GAME_AI_UNSET")
        with patch.dict(os.environ, {}, clear=False):
            os.environ.pop("TEST_GAME_AI_UNSET", None)
            with self.assertRaisesRegex(ValueError, "TEST_GAME_AI_UNSET"):
                model.complete([("user", "hi")])
        self.assertIsNone(fake.seen)

    def test_claude_style_moves_system_and_merges_turns(self):
        fake = self.serve(
            {"content": [{"type": "text", "text": "어서 "}, {"type": "text", "text": "오세요."}],
             "stop_reason": "end_turn"}
        )
        model = ChatModel("claude-opus-5-5", fake.url("/v1/messages"), key_env="TEST_GAME_AI_KEY")
        self.assertEqual(model.style, "claude")
        messages = [("system", "a"), ("system", "b"), ("assistant", "hello"), ("user", "q1"), ("user", "q2")]
        with patch.dict(os.environ, {"TEST_GAME_AI_KEY": "k-9"}):
            self.assertEqual(model.complete(messages), "어서 오세요.")
        seen = fake.seen
        self.assertEqual(seen["headers"]["x-api-key"], "k-9")
        self.assertEqual(seen["headers"]["anthropic-version"], "2023-06-01")
        self.assertNotIn("authorization", seen["headers"])
        self.assertEqual(seen["body"]["system"], "a\n\nb")
        self.assertEqual(
            seen["body"]["messages"],
            [{"role": "user", "content": "(start)"}, {"role": "assistant", "content": "hello"},
             {"role": "user", "content": "q1\n\nq2"}],
        )
        self.assertNotIn("temperature", seen["body"])

    def test_claude_refusal_and_bad_answers_raise(self):
        for reply in (
            {"content": [], "stop_reason": "refusal"},
            {"content": [{"type": "text", "text": "<think>never closed"}]},
            {"unexpected": True},
        ):
            fake = self.serve(reply)
            with self.assertRaises(ValueError):
                ChatModel("c", fake.url("/v1/messages")).complete([("user", "hi")])

    def test_reasoning_only_answer_says_why(self):
        fake = self.serve({"choices": [{"message": {"content": "", "reasoning_content": "Thinking..."},
                                        "finish_reason": "length"}]})
        with self.assertRaisesRegex(ValueError, "no_think"):
            ChatModel("m", fake.url("/v1/chat/completions")).complete([("user", "hi")])

    def test_http_errors_and_oversized_answers(self):
        fake = self.serve({"error": "busy"}, status=503)
        with self.assertRaisesRegex(ValueError, "503"):
            ChatModel("m", fake.url("/v1/chat/completions")).complete([("user", "hi")])
        fake = self.serve(b"x" * 70000)
        with self.assertRaisesRegex(ValueError, "too large"):
            ChatModel("m", fake.url("/v1/chat/completions")).complete([("user", "hi")])

    def test_url_rules(self):
        for url in (
            "http://example.com/v1/chat/completions",  # plain http off loopback
            "ftp://127.0.0.1/x",
            "https://user:secret@example.com/v1/chat/completions",
            "not a url",
        ):
            with self.assertRaises(ValueError, msg=url):
                ChatModel("m", url)
        ChatModel("m", "http://localhost:9/v1/chat/completions")
        ChatModel("m", "http://[::1]:9/v1/chat/completions")
        self.assertEqual(ChatModel("m", "https://example.com/v1/chat/completions").style, "openai")

    def test_presets(self):
        self.assertEqual(set(PRESETS), {"llamacpp", "ollama", "lmstudio", "vllm", "openai", "gemini",
                                        "groq", "deepseek", "claude"})
        for name in PRESETS:
            ChatModel.preset(name, "m")
        claude = ChatModel.preset("claude", "claude-opus-5-5")
        self.assertEqual((claude.style, claude.key_env), ("claude", "ANTHROPIC_API_KEY"))
        ollama = ChatModel.preset("ollama", "gemma3:4b", tokens=64)
        self.assertEqual((ollama.key_env, ollama.tokens), ("", 64))
        with self.assertRaises(ValueError):
            ChatModel.preset("nope", "m")

    def test_local_model_compatible(self):
        fake = self.serve(openai_reply("buy/o1"))
        model = LocalModel("m", port=fake.port)
        self.assertEqual((model.port, model.style), (fake.port, "openai"))
        self.assertEqual(model.complete([("user", "hi")]), "buy/o1")
        self.assertIsInstance(model, ChatModel)

    def test_strip_thinking(self):
        self.assertEqual(strip_thinking("<think>a\nb</think>\n\n답"), "답")
        self.assertEqual(strip_thinking("답 <think>cut"), "답")
        self.assertEqual(strip_thinking("plain"), "plain")


if __name__ == "__main__":
    unittest.main()
