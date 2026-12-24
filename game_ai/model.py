"""Optional chat model client. Call on Workers, never on a game thread.

ChatModel talks to any OpenAI-compatible Chat Completions server (llama.cpp, Ollama,
LM Studio, vLLM, hosted APIs) or to the Claude Messages API. Keys are read from an
environment variable at call time and never stored in the object or in code.

    ChatModel.preset("ollama", "gemma3:4b")
    ChatModel.preset("openai", "MODEL NAME")                  # reads OPENAI_API_KEY
    ChatModel("my-model", "https://llm.example.com/v1/chat/completions", key_env="MY_KEY")
"""

import ipaddress
import json
import os
import re
import ssl
import threading
import time
from dataclasses import dataclass, replace
from http.client import HTTPConnection, HTTPException, HTTPSConnection
from urllib.parse import urlsplit

# name: (url, environment variable holding the key or "")
PRESETS = {
    "llamacpp": ("http://127.0.0.1:8080/v1/chat/completions", ""),
    "ollama": ("http://127.0.0.1:11434/v1/chat/completions", ""),
    "lmstudio": ("http://127.0.0.1:1234/v1/chat/completions", ""),
    "vllm": ("http://127.0.0.1:8000/v1/chat/completions", ""),
    "openai": ("https://api.openai.com/v1/chat/completions", "OPENAI_API_KEY"),
    "gemini": (
        "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions",
        "GEMINI_API_KEY",
    ),
    "groq": ("https://api.groq.com/openai/v1/chat/completions", "GROQ_API_KEY"),
    "deepseek": ("https://api.deepseek.com/chat/completions", "DEEPSEEK_API_KEY"),
    "claude": ("https://api.anthropic.com/v1/messages", "ANTHROPIC_API_KEY"),
}
LIMIT = 65536  # response bytes
CLAUDE_VERSION = "2023-06-01"
OLLAMA = 11434  # its port
LOADING = 900  # seconds a local server may take to read a model from a slow disk
_loads, _loads_lock = set(), threading.Lock()
RETRY = 3  # seconds before a server that went silent is tried again
_answered, _silent, _silent_lock = {}, {}, threading.Lock()  # (host, port) -> monotonic time
_THINK = re.compile(r"<think>.*?</think>\s*", re.S)


def _loopback(host):
    if host == "localhost":
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def strip_thinking(text):
    """Drop <think>...</think> blocks some reasoning models put before the answer."""
    text = _THINK.sub("", text)
    if "<think>" in text:  # unterminated: the answer never came
        text = text.split("<think>", 1)[0]
    return text.strip()


@dataclass(frozen=True)
class ChatModel:
    model: str
    url: str = PRESETS["llamacpp"][0]
    key_env: str = ""  # name of the environment variable, never the key itself
    timeout: float = 15
    tokens: int = 224
    temperature: float | None = 0.32  # None leaves the server default
    top_p: float | None = 0.80
    no_think: bool = False  # ask local servers to skip reasoning; <think> is always removed
    reasoning: str = ""  # reasoning_effort for APIs that take it (none, low, medium, high)
    style: str = ""  # "openai" or "claude"; empty picks from the url

    def __post_init__(self):
        if not self.model:
            raise ValueError("model name required")
        parts = urlsplit(self.url)
        if parts.scheme not in ("http", "https") or not parts.hostname:
            raise ValueError("url must be http(s)://host/path")
        if parts.scheme == "http" and not _loopback(parts.hostname):
            raise ValueError("plain http only for loopback; use https")
        if parts.username or parts.password:
            raise ValueError("put keys in key_env, not in the url")
        style = self.style or ("claude" if parts.path.rstrip("/").endswith("/v1/messages") else "openai")
        if style not in ("openai", "claude"):
            raise ValueError("style must be openai or claude")
        object.__setattr__(self, "style", style)

    @classmethod
    def preset(cls, name, model, **options):
        """Known server or API by name. Options override timeout, tokens, url, key_env..."""
        if name not in PRESETS:
            raise ValueError("unknown preset; choose from " + ", ".join(PRESETS))
        url, key_env = PRESETS[name]
        options.setdefault("url", url)
        options.setdefault("key_env", key_env)
        return cls(model, **options)

    def _key(self):
        if not self.key_env:
            return ""
        key = os.environ.get(self.key_env, "").strip()
        if not key:
            raise ValueError(f"environment variable {self.key_env} is empty")
        return key

    def _request(self, messages):
        key = self._key()
        if self.style == "claude":
            system = "\n\n".join(c for r, c in messages if r == "system")
            turns = []
            for role, content in messages:
                if role == "system":
                    continue
                role = "assistant" if role == "assistant" else "user"
                if turns and turns[-1]["role"] == role:
                    turns[-1]["content"] += "\n\n" + content
                else:
                    turns.append(dict(role=role, content=content))
            if not turns or turns[0]["role"] != "user":
                turns.insert(0, dict(role="user", content="(start)"))
            if turns[-1]["role"] != "user":
                raise ValueError("last message must come from the user")
            body = dict(model=self.model, max_tokens=self.tokens, messages=turns)
            if system:
                body["system"] = system
            headers = {"anthropic-version": CLAUDE_VERSION}
            if key:
                headers["x-api-key"] = key
            return body, headers
        body = dict(
            model=self.model,
            messages=[dict(role=r, content=c) for r, c in messages],
            max_tokens=self.tokens,
            stream=False,
        )
        if self.temperature is not None:
            body["temperature"] = self.temperature
        if self.top_p is not None:
            body["top_p"] = self.top_p
        reasoning = self.reasoning
        if not reasoning and self.no_think and self.local and urlsplit(self.url).port == OLLAMA:
            reasoning = "none"  # Ollama ignores chat_template_kwargs
        if reasoning:  # OpenAI, Gemini and other OpenAI-compatible APIs
            body["reasoning_effort"] = reasoning
        if self.no_think:  # llama.cpp, vLLM and similar chat templates
            body["chat_template_kwargs"] = {"enable_thinking": False}
        return body, ({"Authorization": "Bearer " + key} if key else {})

    @property
    def local(self):
        """The server runs on this machine, so extra calls cost no money."""
        return _loopback(urlsplit(self.url).hostname)

    def warm(self, messages):
        """Let the server read these messages now, so a later request with the same start skips them."""
        body, headers = self._request(messages)
        self._post(dict(body, max_tokens=1), headers)

    def load(self):
        """Wait until a local server has the model in memory, however slow the disk.

        Ollama loads on the first request and starts over when that request hangs up. With a
        normal timeout a slow load would never finish. The second request is as long as a real
        turn: after "Hi" alone the first real one still took 12 s on Ollama 0.40, now 0.2 s."""
        patient = replace(self, timeout=LOADING, tokens=16)
        for system in ("", "You are a character in a game. " * 60):
            patient._send(*patient._request([("system", system)] * bool(system) + [("user", "Hello there!")]))

    @property
    def loading(self):
        """load_later() is still at work."""
        return (self.url, self.model) in _loads

    def load_later(self):
        """Start load() in the background, once at a time."""
        key = self.url, self.model
        with _loads_lock:
            if key in _loads:
                return
            _loads.add(key)

        def run():
            try:
                self.load()
            except (OSError, ValueError, HTTPException):
                pass  # the next request that times out tries again
            finally:
                with _loads_lock:
                    _loads.discard(key)

        threading.Thread(target=run, name="model load", daemon=True).start()

    def _post(self, body, headers):
        """One turn asks the model several times. When the server is silent, only the first wait is
        spent: the rest fail at once until it answers again. A server that is merely busy still
        answers someone, so one slow request never shuts the others out."""
        parts = urlsplit(self.url)
        server, start = (parts.hostname, parts.port), time.monotonic()
        with _silent_lock:
            if server in _silent:
                if start < _silent[server]:
                    raise ConnectionError("the model server is not answering")
                _silent[server] = start + self.timeout + RETRY  # this request finds out for everyone
        try:
            return self._send(body, headers)
        except (TimeoutError, ConnectionRefusedError) as exc:
            with _silent_lock:
                if _answered.get(server, 0) < start:
                    _silent[server] = time.monotonic() + RETRY
            if self.local and isinstance(exc, TimeoutError):
                self.load_later()
            raise

    def _send(self, body, headers):
        parts = urlsplit(self.url)
        path = (parts.path or "/") + ("?" + parts.query if parts.query else "")
        if parts.scheme == "https":
            conn = HTTPSConnection(
                parts.hostname, parts.port, timeout=self.timeout, context=ssl.create_default_context()
            )
        else:
            conn = HTTPConnection(parts.hostname, parts.port, timeout=self.timeout)
        try:  # http.client never follows redirects, so the key cannot leak to another host
            conn.request(
                "POST",
                path,
                json.dumps(body).encode(),
                {"Content-Type": "application/json", **headers},
            )
            res = conn.getresponse()
            data = res.read(LIMIT + 1)
            with _silent_lock:
                _answered[parts.hostname, parts.port] = time.monotonic()
                _silent.pop((parts.hostname, parts.port), None)
            if res.status != 200:
                raise ValueError(f"model unavailable (HTTP {res.status})")
            if len(data) > LIMIT:
                raise ValueError("response too large")
            return json.loads(data)
        finally:
            conn.close()

    def complete(self, messages):
        """messages: (role, text) pairs. Returns the answer text or raises ValueError/OSError."""
        data = self._post(*self._request(messages))
        try:
            if self.style == "claude":
                if data.get("stop_reason") == "refusal":
                    raise ValueError("model refused")
                text = "".join(b["text"] for b in data["content"] if b.get("type") == "text")
            else:
                message = data["choices"][0]["message"]
                text = message.get("content") or ""
                reasoned = bool(message.get("reasoning_content") or message.get("reasoning"))
        except (AttributeError, IndexError, KeyError, TypeError):
            raise ValueError("unexpected response shape") from None
        text = strip_thinking(str(text))
        if not text and self.style == "openai" and reasoned:
            raise ValueError("the model spent its tokens thinking; set no_think=True or raise tokens")
        if not text:
            raise ValueError("empty answer")
        return text

    def choose(self, offer):
        """No world mutations, free-form targets, generated code or command parsing."""
        if not offer.choices:
            return None
        options = [dict(id=x.id, kind=x.kind, utility=x.utility) for x in offer.choices]
        answer = self.complete(
            [
                ("system", "Return exactly one listed id and nothing else."),
                ("user", json.dumps(options)),
            ]
        )
        return answer if any(x.id == answer for x in offer.choices) else None


class LocalModel(ChatModel):
    """v0.4 name kept: a Chat Completions server on 127.0.0.1:port."""

    def __init__(self, model, port=8765, timeout=15, tokens=224, temperature=0.32, top_p=0.80):
        super().__init__(
            model,
            f"http://127.0.0.1:{port}/v1/chat/completions",
            timeout=timeout,
            tokens=tokens,
            temperature=temperature,
            top_p=top_p,
        )

    @property
    def port(self):
        return urlsplit(self.url).port


def add_arguments(parser):
    """--model, --preset, --url, --key-env, --port, --no-think for command-line hosts."""
    parser.add_argument("--model", help="model name; without it there is no model")
    parser.add_argument("--preset", choices=sorted(PRESETS), help="known server or API")
    parser.add_argument("--url", help="any OpenAI-compatible or Claude Messages endpoint")
    parser.add_argument("--key-env", help="environment variable that holds the API key")
    parser.add_argument("--port", type=int, help="local port, replaces the preset's port")
    parser.add_argument("--no-think", action="store_true", help="ask local servers to skip reasoning")
    return parser


def from_arguments(args):
    """ChatModel from add_arguments() results, or None without --model."""
    if not args.model:
        return None
    options = dict(no_think=args.no_think)
    if args.url:
        options["url"] = args.url
    elif args.port:
        options["url"] = f"http://127.0.0.1:{args.port}/v1/chat/completions"
    if args.key_env:
        options["key_env"] = args.key_env
    return ChatModel.preset(args.preset or "llamacpp", args.model, **options)
