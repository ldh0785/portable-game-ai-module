"""Transport-independent AI service: one table of named operations.

Every way in (a Python call, JSON lines on stdin, loopback HTTP, a chat bot, a game
plugin) ends in Service.call(request). Add a feature by registering a handler; no
transport changes. A handler gets (service, request) and returns JSON-ready data.

    svc = Service()
    svc.register("weather", lambda s, r: {"sky": my_game.sky(r["zone"])})
    svc.call({"op": "weather", "zone": "dock"})   # {"ok": True, "result": {...}}
"""

from __future__ import annotations

import json
import math
import sqlite3
from threading import RLock
from typing import Any, Callable, Mapping

from . import act
from .checkers import register as _register_checker, resolve
from .pack import Pack
from .policy import Actor, Option, candidates, population, route
from .speech import Cue, Dialogue, Persona
from .systems import (
    Objective,
    build,
    encounter,
    loadout,
    market,
    objectives,
    party_stage,
    social,
)

LIMIT = 262144  # bytes of one encoded request

Handler = Callable[["Service", Mapping[str, Any]], Any]


class ServiceError(ValueError):
    """A request the service understood but refuses. code is stable for hosts."""

    def __init__(self, code: str, field: str | None = None):
        super().__init__(code)
        self.code, self.field = code, field


def check_now(request):
    """A time that is not finite would end up in stored rows and in replies, where JSON cannot carry it."""
    now = request.get("now", 0)
    if isinstance(now, (int, float)):
        try:
            if math.isfinite(now):
                return
        except OverflowError:
            pass
        raise ServiceError("invalid_value", "now")


def failure(code: str, field: Any = None) -> dict:
    out = {"ok": False, "error": "invalid request", "code": code}
    if field is not None:
        out["field"] = str(field)[:64]
    return out


# ---- planning -------------------------------------------------------------------------

# Optional generators for plan. Register more with Service.register_system.
def _objectives(actor, args):
    return objectives(
        actor,
        [Objective(**q) for q in args["tasks"]],
        args.get("completed", []),
        args["graph"],
        args.get("closed", []),
    )


def _build(actor, args):
    step = build(actor.level, **args)
    return [step] if step else []


def _party(actor, args):
    op = party_stage(**args).get(actor.id)
    return [op] if op else []


SYSTEMS: dict[str, Callable[[Actor, Any], Any]] = {
    "objectives": _objectives,
    "market": lambda a, args: market(**args, budget=a.coins),
    "equipment": lambda a, args: loadout(args, a.level, a.coins),
    "build": _build,
    "encounter": lambda a, args: encounter(a, **args),
    "party": _party,
    "social": lambda a, args: social(a, **args),
}


def plan(request, systems: Mapping[str, Callable] = SYSTEMS):
    a = Actor(**request["actor"])
    ops = [Option(**o) for o in request.get("options", [])]
    for name, args in request.get("systems", {}).items():
        if name not in systems:
            raise ServiceError("unsupported_system", name)
        ops.extend(systems[name](a, args))
    chosen = candidates(a, ops, request["now"])
    return dict(
        revision=a.revision,
        ids=[o.id for o in chosen],
        # Generated options carry what the host needs to match them to its own tables.
        choices=[dict(id=o.id, kind=o.kind, target=o.target, cost=o.cost) for o in chosen],
    )


# ---- built-in operations ----------------------------------------------------------------

def _key(r):
    return (r["world"], r["player"], r["speaker"])


META = {"name", "draft", "draft_voice", "alternatives"}


def _pack(s, r):
    """The pack a request names with "pack", or None. Packs are loaded by the host, never by path."""
    if "pack" not in r:
        return None
    name = r["pack"]
    if not isinstance(name, str) or name not in s.packs:
        raise ServiceError("unknown_pack", "pack")
    return s.packs[name]


def _persona(s, r):
    pack = _pack(s, r)
    if pack is not None and "persona" not in r:
        if r["speaker"] not in pack.personas:
            raise ServiceError("unknown_speaker", "speaker")
        return pack.persona(r["speaker"])
    # convert's persona entries may carry name, draft and refine's notes: metadata, not Persona fields
    fields = {k: v for k, v in r["persona"].items() if k not in META}
    return Persona(id=r["speaker"], **fields)


def op_plan(s, r):
    return plan(r, s.systems)


def op_population(s, r):
    return population(**r["args"])


def op_route(s, r):
    return route(**r["args"])


def op_announce(s, r):
    s.chat.announce(**r["args"])
    return True


def op_cancel(s, r):
    # With a token only that turn is cancelled, never a newer one.
    if "token" in r and s.chat.pending.get(_key(r)) != r["token"]:
        return False
    s.turns.pop(_key(r), None)
    s.chat.cancel(_key(r))
    return True


def op_reset(s, r):
    s.turns.pop(_key(r), None)
    s.chat.reset(_key(r))
    return True


def op_remember(s, r):
    s.chat.remember(_key(r), r["label"], r["value"], r["now"])
    return True


def op_greet(s, r):
    return s.chat.greet(r["world"], r["player"], _persona(s, r), r["now"], Cue(**r.get("cue", {})))


def op_begin(s, r):
    key, now = _key(r), r["now"]
    actions = r.get("actions")  # allowed actions: the model answers {"say", "action"}
    offers = r.get("offers")  # the same list for a text turn: what the character can offer
    if offers is not None and (not isinstance(offers, list) or not all(isinstance(a, dict) for a in offers)):
        raise ServiceError("bad_field", "offers")
    if actions is not None and (not isinstance(actions, list) or not all(isinstance(a, dict) for a in actions)):
        raise ServiceError("bad_field", "actions")
    persona, pack, facts = _persona(s, r), _pack(s, r), r.get("facts")
    if pack is not None:
        # "pack" fills what the request leaves out; action_turn: true asks for {"say", "action"}.
        facts = pack.facts(r["speaker"]) if facts is None else facts
        if actions is None and offers is None:
            if r.get("action_turn") is True:
                actions = pack.offers(r["speaker"])
            else:
                offers = pack.offers(r["speaker"]) or None
    turn = s.chat.begin(
        r["world"], r["player"], persona, r.get("zone", ""), r["text"], now,
        opening=r.get("opening", ""), facts=facts, actions=actions, offers=offers,
        # Only an object made in this process (remember.py). JSON cannot carry one.
        **({"analysis": r["analysis"], "related": r.get("related", ())} if hasattr(r.get("analysis"), "candidate") else {}),
    )
    if turn is None:
        return None
    if turn.direct:
        s.turns.pop(key, None)
        return {"answer": s.chat.finish(turn, None, now)}
    s.turns[key] = turn
    if len(s.turns) > s.chat.capacity:
        s.turns = {k: v for k, v in s.turns.items() if k in s.chat.pending}
    return dict(
        token=turn.token,
        expires=turn.expires,
        messages=[dict(role=role, content=text) for role, text in turn.messages],
    )


def op_finish(s, r):
    # checker: auto (default), ko, en, none or a name from Service.register_checker.
    # guard is the older name of the same field. objects adds game nouns to rule checks.
    spec = r.get("checker", r.get("guard", "auto"))
    if not isinstance(spec, str):
        raise ServiceError("bad_field", "checker")
    objects = r.get("objects", ())
    if not isinstance(objects, (list, tuple)) or not all(isinstance(o, str) for o in objects):
        raise ServiceError("bad_field", "objects")
    pack = _pack(s, r)
    if pack is None:
        checker = resolve(spec, objects, s.checkers)
    elif "checker" in r or "guard" in r:
        checker = resolve(spec, (*objects, *pack.objects), s.checkers)
    else:
        checker = pack.checker(objects)
    key = _key(r)
    turn = s.turns.get(key)
    if not turn or turn.token != r["token"]:
        return None
    if turn.actions is not None and not r.get("offline"):
        # retry: true asks for messages for one more model call instead of a refusal.
        reply = act.settle(s.chat, turn, r.get("answer"), r["now"], checker=checker,
                           final=not r.get("retry", False))
        if reply.status != "retry":
            s.turns.pop(key)
        return reply.as_dict()
    s.turns.pop(key)
    # offline: true when the host has no model, so the player is not told to wait.
    reply = s.chat.settle(turn, r.get("answer"), r["now"], checker=checker,
                          offline=bool(r.get("offline", False)))
    if r.get("detail") or turn.actions is not None:
        return dict(answer=reply.line, status=reply.status,
                    verdict=reply.verdict.as_dict() if reply.verdict else None)
    return reply.line


def op_ops(s, r):
    """Capability discovery: which operations and plan systems this service offers."""
    return dict(ops=sorted(s.ops), systems=sorted(s.systems),
                checkers=sorted({"auto", "ko", "en", "none", *s.checkers}),
                packs={name: dict(language=p.language, speakers=list(p.speakers)) for name, p in s.packs.items()})


BUILTIN: dict[str, Handler] = {
    "plan": op_plan,
    "population": op_population,
    "route": op_route,
    "announce": op_announce,
    "cancel": op_cancel,
    "reset": op_reset,
    "remember": op_remember,
    "greet": op_greet,
    "begin": op_begin,
    "finish": op_finish,
    "ops": op_ops,
}


class Service:
    """Holds dialogue state and the operation table. Safe to share between threads."""

    def __init__(self, path=":memory:", *, chat: Dialogue | None = None, builtin=True, packs=None):
        self.chat = chat or Dialogue(path, check_same_thread=False)
        self.turns: dict = {}
        self.ops: dict[str, Handler] = dict(BUILTIN) if builtin else {}
        self.systems: dict[str, Callable] = dict(SYSTEMS)
        self.checkers: dict = {}  # named checkers a request may pick with "checker"
        self.packs: dict[str, Pack] = {}  # convert outputs a request may name with "pack"
        for name, pack in (packs or {}).items():
            self.add_pack(name, pack)
        self.lock = RLock()

    def register(self, name: str, handler: Handler, *, replace=False):
        if not name or not callable(handler):
            raise ValueError("invalid operation")
        if name in self.ops and not replace:
            raise ValueError("operation exists")
        self.ops[name] = handler
        return handler

    def register_system(self, name: str, generator: Callable, *, replace=False):
        """generator(actor, args) -> iterable of Option, used by plan's systems field."""
        if name in self.systems and not replace:
            raise ValueError("system exists")
        self.systems[name] = generator

    def register_checker(self, name: str, checker=None, *, factory=None, replace=False):
        """Name a checker for finish requests: a ready checker(answer, Context) -> Verdict, or
        factory(objects) that builds one with the request's extra nouns."""
        _register_checker(name, checker, factory=factory, replace=replace, registry=self.checkers)

    def add_pack(self, name: str, pack, *, replace=False):
        """Name a game_ai.pack.Pack (or a folder convert wrote) for requests' "pack" field."""
        if not isinstance(name, str) or not name:
            raise ValueError("invalid pack name")
        if name in self.packs and not replace:
            raise ValueError("pack exists")
        self.packs[name] = pack if isinstance(pack, Pack) else Pack.load(pack)
        return self.packs[name]

    def handle(self, request: Mapping[str, Any]):
        """Raw result. Raises on bad input. Use call() at a trust boundary."""
        handler = self.ops.get(request.get("op"))
        if handler is None:
            raise ServiceError("unknown_op")
        with self.lock:
            return handler(self, request)

    def call(self, request: Any) -> dict:
        """Envelope {ok, result} or {ok: False, code, field?}. Never echoes request text."""
        if not isinstance(request, Mapping):
            return failure("bad_request")
        try:
            check_now(request)
            return {"ok": True, "result": self.handle(request)}
        except ServiceError as e:
            return failure(e.code, e.field)
        except KeyError as e:
            return failure("missing_field", e.args[0] if e.args else None)
        except (TypeError, AttributeError, IndexError):
            return failure("bad_field")
        except (ValueError, OverflowError):  # a number no database column or float can hold
            return failure("invalid_value")
        except sqlite3.Error:
            return failure("storage")
        except RecursionError:
            return failure("too_deep")

    def call_json(self, data: bytes | str) -> dict:
        """Decode one UTF-8 JSON request and call it. Shared by every text transport."""
        raw = data.encode() if isinstance(data, str) else data
        if len(raw) > LIMIT:
            return failure("too_large")
        try:
            request = json.loads(raw.decode("utf8"))
        except (ValueError, RecursionError):
            return failure("bad_json")
        return self.call(request)

    def close(self):
        self.chat.close()
