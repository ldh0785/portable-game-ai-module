"""One conversation turn as events a game can act on while the model works.

    thinking_start   play a thinking motion or show "..."
    thinking_end     stop it (sent once for every thinking_start, whatever happens)
    done             the line, its status and, for action turns, the allowed action
    cancelled        a newer line or a cancel replaced this turn; show nothing
    error            the request could not be answered; code says why

Every turn ends with exactly one of done, cancelled or error. The line comes whole,
after the checker passed it. Raw model tokens are not forwarded: a rejected line would already
be on screen, and with one short line the first token leads the whole by only 0.16 s (measured
2026-12-23), a tenth of a turn that also searches memory.

    live = Live(Service(), ChatModel.preset("llamacpp", "gemma"))
    for event in live.events(request):      # the fields of "begin", plus those of "finish"
        ...
    live.warmup(request)                    # when the player walks up to the character

Long-term memory needs only the field names (remember.py); the calls above stay the same:

    live = Live(memory_service("memory.sqlite"), model, fields=["hometown", "job"])

A host with its own turn (memory, retrieval, several model calls) passes reply=its function:
reply(request) returns a line, a dict with "answer", or None when the turn was replaced.
"""

from __future__ import annotations

import queue
import threading
import time

from . import trace
from .model import ChatModel
from .service import Service, ServiceError, _pack, _persona, failure
from .speech import detect

SHORT = 520  # tokens; llama.cpp did not reuse a shorter Gemma prompt (measured 2026-12-23)
FINISH = ("checker", "guard", "objects", "pack")


def _tokens(text):
    """A rough size: about five Latin letters or two Korean, Chinese or Japanese ones per token."""
    wide = sum(ord(ch) > 0x2E7F for ch in text)
    return wide * 0.55 + (len(text) - wide) / 5.5


class Live:
    """Safe to share between threads. Holds no player text after a turn ends."""

    def __init__(self, service: Service, model: ChatModel | None = None, *, reply=None, prompts=None,
                 beat=2.0, warm_for=120, warm_min=SHORT, warm_remote=False,
                 fields=None, save="ask", days=30, aliases=None, suffixes=None, trace=False):
        """reply(request) replaces the built-in begin, model, finish turn. prompts(request) returns
        the message lists warmup should read, for hosts with their own reply. warm_min is the
        smallest system text worth warming, in tokens. warm_remote also warms paid APIs, which charge for the call.
        fields turns on long-term memory for these profile fields; save, days, aliases and suffixes (words
        to drop from the end of a value, by field) belong to it. trace lets a request ask why (trace.py)."""
        if model is None and reply is None:
            raise ValueError("a model or a reply function is required")
        self.service, self.model, self.reply, self.prompts = service, model, reply, prompts
        self.beat, self.warm_for = beat, warm_for
        self.warm_min, self.warm_remote = warm_min, warm_remote
        self.trace, self.memory = trace, None
        if fields:
            if model is None or reply is not None:
                raise ValueError("fields need a model and the built-in turn")
            from .remember import Remember
            self.memory = Remember(service, model, fields, save=save, days=days, aliases=aliases, suffixes=suffixes)
        self._lock = threading.Lock()
        self._talking = 0
        self._warm: dict = {}

    # ---- one turn ---------------------------------------------------------------------

    def _call(self, request):
        envelope = self.service.call(request)
        if not envelope["ok"]:
            raise ServiceError(envelope["code"], envelope.get("field"))
        return envelope["result"]

    def _start(self, request):
        """(finished line or None, job that returns one, cancel)."""
        if self.reply:
            return None, lambda: self.reply(request), lambda: None
        if request.get("trace") and not self.trace:
            raise ServiceError("trace_off", "trace")  # saved values must not reach a client by accident
        if self.memory and not (request.get("actions") or request.get("offers") or request.get("pack")
                                or request.get("action_turn")):
            job, cancel = self.memory.start(request)
            return None, job, cancel
        if request.get("orders") or request.get("routines"):
            raise ServiceError("no_memory", "orders")  # read by remember.py, and not next to actions, offers or a pack
        clock = time.monotonic()
        request = {"now": time.time(), **request}
        turn = self._call({**request, "op": "begin"})
        language = (request.get("persona") or {}).get("language") or detect(str(request.get("text", "")))
        if turn is None:
            return dict(answer=None, status="native"), None, None
        if "answer" in turn:
            done = dict(answer=turn["answer"], status="fact")
            if request.get("trace"):
                done["trace"] = trace.finish(dict(trace.start(), source="facts"), done, language)
            return done, None, None
        scope = {k: request[k] for k in ("world", "player", "speaker")}
        seen = trace.start() if request.get("trace") else None

        def job():
            failed = False
            try:
                answer = self.model.complete([(m["role"], m["content"]) for m in turn["messages"]])
            except (OSError, ValueError):
                answer, failed = None, True  # the persona's fallback line is shown
            result = self._call({**{k: request[k] for k in FINISH if k in request}, **scope, "op": "finish",
                                 "token": turn["token"], "answer": answer, "detail": True,
                                 "now": request["now"] + time.monotonic() - clock})
            result = self._result(result)
            if failed and result:
                result = dict(result, status="model_error")
            if seen and result:
                trace.step(seen, "draft", answer)
                result = dict(result, trace=trace.finish(seen, result, language))
            return result

        return None, job, lambda: self.service.call({**scope, "op": "cancel", "token": turn["token"]})

    @staticmethod
    def _result(value):
        return dict(answer=value, status="said") if isinstance(value, str) else value

    def events(self, request):
        """Yield the events of one turn. None means nothing happened for a while: a transport can
        use it to notice a closed connection. Closing the generator early cancels the turn."""
        try:
            ready, job, cancel = self._start(request)
        except ServiceError as e:
            yield dict(event="error", code=e.code, **({"field": e.field} if e.field else {}))
            return
        clock = time.monotonic()
        if job:
            box = queue.Queue()

            def work():
                try:
                    box.put((True, self._result(job())))
                except ServiceError as e:
                    box.put((False, e.code))
                except Exception:  # a host's reply may raise anything; the game must still hear back
                    box.put((False, "reply_failed"))
                finally:
                    with self._lock:
                        self._talking -= 1

            with self._lock:
                self._talking += 1
            threading.Thread(target=work, daemon=True).start()
            settled = False
            try:
                yield dict(event="thinking_start")
                while True:
                    try:
                        ok, ready = box.get(timeout=self.beat)
                        break
                    except queue.Empty:
                        yield None
                settled = True
            finally:
                if not settled:
                    cancel()
            yield dict(event="thinking_end", ms=round((time.monotonic() - clock) * 1000))
            if not ok:
                yield dict(event="error", code=ready)
                return
            if ready is None:
                yield dict(event="cancelled")
                return
        yield dict(ready, event="done", ms=round((time.monotonic() - clock) * 1000))

    def talk(self, request):
        """The same turn for engines that cannot read a stream: one envelope, result null when a
        newer line replaced this one."""
        for event in self.events(request):
            if event and event["event"] in ("done", "cancelled", "error"):
                break
        kind = event.pop("event")
        if kind == "error":
            return failure(event["code"], event.get("field"))
        if kind == "cancelled":
            return dict(ok=True, result=None)
        return dict(ok=True, result=event)

    def remember(self, request):
        """What is kept for one player and character: list, approve, reject, forget, reset."""
        if self.memory is None:
            raise ServiceError("no_memory")
        return self.memory.manage(request)

    # ---- warm-up ----------------------------------------------------------------------

    def _prompts(self, request):
        if self.prompts:
            return list(self.prompts(request))
        if self.reply:
            return []
        persona, pack = _persona(self.service, request), _pack(self.service, request)
        actions, offers = request.get("actions"), request.get("offers")
        if pack is not None and actions is None and offers is None:
            if request.get("action_turn") is True:
                actions = pack.offers(request["speaker"])
            else:
                offers = pack.offers(request["speaker"]) or None
        chat = self.service.chat
        language = persona.language or chat.language
        if language == "auto":
            language = detect(persona.lines[0])
        return [[("system", chat.prefix(persona, language, actions, offers)), ("user", ".")]]

    def warmup(self, request):
        """Read this character's system text into the model's cache in the background. Call it from
        a trigger zone as often as you like. Returns why nothing was started, if so:
        fresh (done lately), short (nothing to gain), busy (a player is waiting for a line) or
        remote (a paid API)."""
        if self.model is None:
            return dict(status="unsupported")
        if not (self.model.local or self.warm_remote):
            return dict(status="remote")
        try:
            prompts = [p for p in self._prompts(request) if _tokens(p[0][1]) >= self.warm_min]
        except KeyError as e:
            raise ServiceError("missing_field", e.args[0] if e.args else None) from None
        except (AttributeError, TypeError, IndexError):
            raise ServiceError("bad_field") from None
        except ValueError:
            raise ServiceError("invalid_value") from None
        if not prompts:
            return dict(status="short")
        now = time.monotonic()
        with self._lock:
            if self._talking:
                return dict(status="busy")
            self._warm = {k: t for k, t in self._warm.items() if now - t < self.warm_for}
            todo = [p for p in prompts if hash(p[0][1]) not in self._warm]
            if not todo:
                return dict(status="fresh")
            for p in todo:
                self._warm[hash(p[0][1])] = now

        def work():
            for p in todo:
                try:
                    self.model.warm(p)
                except (OSError, ValueError):
                    with self._lock:
                        self._warm.pop(hash(p[0][1]), None)

        threading.Thread(target=work, daemon=True).start()
        return dict(status="started")
