"""Loopback HTTP transport for hosts that cannot keep a child process (web apps, bots).

    python -m game_ai.web --port 8766 [--token-env GAME_AI_TOKEN]

POST /call with one JSON request returns the same envelope as the JSON-lines bridge.
GET /ops lists operations. With a model (--preset or --model-url) two more paths work:
POST /talk answers one player line as server-sent events (live.py), or as one JSON envelope
with "stream": false. POST /warmup prepares a character before the player speaks. With --fields
the characters also remember those details and what the player told them, and POST /memory lists,
approves and deletes what is kept. Binds 127.0.0.1 unless --host is given; set a token before
exposing it anywhere else. /call runs one request at a time; model calls never hold that lock.
"""

from __future__ import annotations

import argparse
import hmac
import json
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from .live import Live
from .model import PRESETS, ChatModel
from .pack import parse_spec
from .remember import load_fields, memory_service
from .service import LIMIT, Service, ServiceError, failure


class Server(ThreadingHTTPServer):
    request_queue_size = 256  # the default of 5 drops players who speak at the same moment


def make_server(service: Service, host="127.0.0.1", port=8766, token: str | None = None,
                live: Live | None = None):
    class Handler(BaseHTTPRequestHandler):
        server_version = "game-ai"
        timeout = 90  # seconds without a byte; a client that stops sending must not hold a thread forever

        def log_message(self, *args):  # no request lines or player text in logs
            pass

        def _send(self, status, body):
            data = json.dumps(body, ensure_ascii=True).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def _authorized(self):
            if not token:
                return True
            sent = self.headers.get("Authorization", "")
            return hmac.compare_digest(sent.encode(), ("Bearer " + token).encode())

        def do_GET(self):
            if not self._authorized():
                return self._send(401, failure("unauthorized"))
            if self.path != "/ops":
                return self._send(404, failure("not_found"))
            self._send(200, service.call({"op": "ops"}))

        def _refuse(self, status, code, size):
            """Read and drop a body up to 4 x LIMIT so the client gets the answer instead of a reset
            connection (Windows aborts a send the server never read); larger ones are cut off."""
            left = size if size <= 4 * LIMIT else 0
            while left > 0:
                chunk = self.rfile.read(min(left, 65536))
                if not chunk:
                    break
                left -= len(chunk)
            self.close_connection = True
            self._send(status, failure(code))

        def do_POST(self):
            try:
                size = int(self.headers.get("Content-Length", "-1"))
            except ValueError:
                size = -1
            if not self._authorized():
                return self._refuse(401, "unauthorized", size)
            if self.path not in ("/call", "/talk", "/warmup", "/memory"):
                return self._refuse(404, "not_found", size)
            if size < 0:
                return self._send(411, failure("length_required"))
            if size > LIMIT:
                return self._refuse(413, "too_large", size)
            data = self.rfile.read(size)
            if self.path == "/call":
                return self._send(200, service.call_json(data))
            if live is None:
                return self._send(200, failure("no_model"))
            try:
                request = json.loads(data.decode("utf8"))
            except (ValueError, RecursionError):
                return self._send(200, failure("bad_json"))
            if not isinstance(request, dict):
                return self._send(200, failure("bad_request"))
            if self.path in ("/warmup", "/memory"):
                run = live.warmup if self.path == "/warmup" else live.remember
                try:
                    return self._send(200, dict(ok=True, result=run(request)))
                except ServiceError as e:
                    return self._send(200, failure(e.code, e.field))
            if request.get("stream") is False:
                return self._send(200, live.talk(request))
            self._stream(live.events(request))

        def _stream(self, events):
            self.close_connection = True
            try:
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream; charset=utf-8")
                self.send_header("Cache-Control", "no-cache")
                self.send_header("X-Accel-Buffering", "no")  # nginx would hold events back
                self.end_headers()
                for event in events:
                    if event is None:
                        data = ": waiting\n\n"  # keeps proxies open and finds a player who left
                    else:
                        data = f"event: {event['event']}\ndata: {json.dumps(event, ensure_ascii=True)}\n\n"
                    self.wfile.write(data.encode())
                    self.wfile.flush()
            except OSError:
                pass  # the game closed the connection; closing the events cancels the turn
            finally:
                events.close()

    return Server((host, port), Handler)


def add_options(parser):
    """Options shared with game_ai.doctor, so the same command line can be tried first."""
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8766)
    parser.add_argument("--db", default=":memory:", help="SQLite path for approved notes")
    parser.add_argument("--token-env", default="", help="environment variable holding a bearer token")
    parser.add_argument("--pack", action="append", default=[], metavar="NAME=FOLDER",
                        help="a folder game_ai.convert wrote, for requests' \"pack\" field")
    parser.add_argument("--preset", choices=sorted(PRESETS), help="model server or API for /talk")
    parser.add_argument("--model", default="", help="model name for /talk")
    parser.add_argument("--model-url", default="", help="Chat Completions or Claude Messages url")
    parser.add_argument("--key-env", default="", help="environment variable holding the model key")
    parser.add_argument("--no-think", action="store_true", help="ask a local model to skip reasoning")
    parser.add_argument("--fields", default="", help='details to remember, e.g. "hometown,job,pet name", or @file.json '
                        "exported from Studio; needs a model")
    parser.add_argument("--save", choices=("ask", "talk", "auto", "off"), default="ask",
                        help="ask: the game approves each new value; talk: the character asks and the player answers in chat; auto: keep it at once; off: keep nothing new")
    parser.add_argument("--keep-days", type=int, default=30, help="how long an approved value is kept")
    parser.add_argument("--trace", action="store_true",
                        help='development only: a /talk request with "trace": true also returns why the character said it')


def build_model(args):
    if not (args.preset or args.model_url):
        return None
    options = {k: v for k, v in (("url", args.model_url), ("key_env", args.key_env)) if v}
    options["no_think"] = args.no_think
    return (ChatModel.preset(args.preset, args.model, **options) if args.preset
            else ChatModel(args.model, **options))


def memory_options(text):
    """--fields as options for Live: names with commas, or @file.json with aliases."""
    if text.startswith("@"):
        return load_fields(text[1:])
    names = [f.strip() for f in text.split(",") if f.strip()]
    return dict(fields=names) if names else {}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    add_options(parser)
    args = parser.parse_args(argv)
    try:
        memory, model = memory_options(args.fields), build_model(args)
    except ValueError as e:
        parser.error(str(e))
    if memory and model is None:
        parser.error("--fields needs --preset or --model-url")
    if not 1 <= args.keep_days <= 3650:
        parser.error("--keep-days must be 1..3650")
    token = os.environ.get(args.token_env) if args.token_env else None
    if args.host not in {"127.0.0.1", "localhost", "::1"} and not token:
        parser.error("a token is required when binding beyond loopback")
    service = memory_service(args.db) if memory else Service(args.db)
    live = None
    try:
        for spec in args.pack:
            service.add_pack(*parse_spec(spec))
        if model:
            live = Live(service, model, save=args.save, days=args.keep_days, trace=args.trace, **memory)
    except ValueError as e:
        service.close()
        parser.error(str(e))
    server = make_server(service, args.host, args.port, token, live)
    if model and model.local:
        model.load_later()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
        service.close()


if __name__ == "__main__":
    main()
