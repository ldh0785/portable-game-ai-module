"""Answers a game with a project file, written by hand or made in Studio. It can ship with the game:

    python -m game_ai.play village.json

The game sends who speaks to whom and what was said, as a form or as JSON, and gets the line back as text:

    curl http://127.0.0.1:18770/say -d npc=Moa -d player=lea --data-urlencode "text=Hello!"

Characters, what they know and what they remember come from the project.

With "orders", the orders this player may give right now, the answer is JSON and names the one that was given:

    {"npc": "Rook", "player": "lea", "text": "grab some apples?", "orders": {"farm": "pick apples"}}
    {"line": "On my way!", "order": "farm"}        # "order" is null when the line was no order

An order is done once. "routines" lists what the player may ask for from now on ("remember to pick apples").
The answer then names the ones this player has asked for, and an empty "text" only reads them:

    {"npc": "Rook", "player": "lea", "text": "from now on, pick apples", "routines": {"apples": "pick apples"}}
    {"line": "Consider it done.", "order": null, "routines": ["apples"]}

"confirm" lists the names of orders and routines that matter. The character then asks first, and the order
comes with the player's "yes": {..., "text": "sell it all", "orders": {"sell": "sell everything"}, "confirm": ["sell"]}

POST /act picks what a character does next by the behavior rules in the project, without the model
(examples/luanti_behavior shows a whole game).
"""

from __future__ import annotations

import argparse
import json
import locale
import re
import sqlite3
import sys
import threading
import time
from dataclasses import replace
from http.client import HTTPException
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs

from . import story
from .behavior import choose
from .doctor import model_advice
from .knowledge import decide
from .live import Live
from .memory import _PERSON
from .memory_evaluation import settings, suffix_rules
from .order import check_orders, read_order, read_routine
from .policy import Actor, Option
from .project import character, model_of, validate
from .remember import memory_service
from .speech import answers, fact_for, pick_fact, related_facts

REMEMBER = dict(ko=["고향", "직업", "좋아하는 음식"], en=["hometown", "job", "favorite food"])
WORLD = "game"
LIMIT = 512 * 1024
TIMEOUT = 25  # seconds for the model. The connection code in the docs gives up after 30, so the fallback still arrives.


def tidy(text, limit):
    """One printable line without the characters no game line may hold."""
    text = "".join(c if c.isprintable() else " " for c in str(text))
    return " ".join(re.sub("[#<>\ufffd]", " ", text).split())[:limit].strip()


def told(question, answer):
    """A fact the model can retell: "torch price" and "7 gold" say little apart."""
    return answer if question.rstrip("?？!. ").casefold() in answer.casefold() else f"{question}{' ' if re.search('[가-힣]', question) else ': '}{answer}"[:160]


class SayError(ValueError):
    def __init__(self, status, text):
        super().__init__(text)
        self.status = status


def read_body(raw, kind):
    """The body of /say: JSON, or a form as curl and Unity send it."""
    for code in ("utf8", *(("mbcs",) if sys.platform == "win32" else ())):  # a Windows console sends its own code page
        try:
            text = raw.decode(code)
            if "json" in (kind or "") or text.lstrip().startswith("{"):
                data = json.loads(text)
            else:
                data = {k: v[-1] for k, v in parse_qs(text, keep_blank_values=True, encoding=code, errors="strict",
                                                      max_num_fields=20).items()}
            break
        except (ValueError, RecursionError):
            continue
    else:
        raise SayError(400, "Send npc, player and text as a form or as JSON in UTF-8.")
    if not isinstance(data, dict):
        raise SayError(400, "Send npc, player and text.")
    return data


def fields_of(project, npc_id):
    """What this character remembers about players, unless an expert set it for the character alone."""
    if "remember" in project:
        return project["remember"]
    return REMEMBER[next((n["language"] for n in project["npcs"] if n["id"] == npc_id), "en")]


def find(project, wanted):
    """The character with this id or name."""
    wanted = str(wanted).strip()
    npc = next((n for n in project["npcs"] if wanted == n["id"] or wanted.casefold() == n["name"].strip().casefold()), None)
    if npc is None:
        raise SayError(404, f'No character is called "{wanted[:40]}". There are: ' + ", ".join(n["name"] for n in project["npcs"]))
    return npc


def act(project, ask):
    """One of the actions the game offers, picked by this character's behavior rules, with the reason.

    ask: npc, state (fields of policy.Actor such as hp, distance, owner, issuer, command), options (id, kind,
    target...), and optionally signals (near, enemy, shop), routines, last_used, now, revision, world."""
    npc = find(project, ask.get("npc", ""))
    profile = project.get("behaviors", {}).get(npc["id"])
    if profile is None:
        raise SayError(404, f'{npc["name"]} has no behavior rules in this project.')
    try:
        actor = Actor(str(ask.get("world") or WORLD), npc["id"], profile["role"], ask.get("revision", 0), **ask.get("state", {}))
        got = choose(profile, actor, [Option(**option) for option in ask.get("options", ())], ask.get("now", int(time.time())),
                     signals=ask.get("signals"), last_used=ask.get("last_used"), routines=tuple(ask.get("routines") or ()),
                     game=project.get("game"))
    except (TypeError, ValueError, AttributeError) as exc:
        raise SayError(400, str(exc)) from None
    names = {rule["id"]: rule["name"] for rule in profile["rules"]}
    return dict(action=got.choice.id if got.choice else None, rule=got.rule, reason=got.reason, revision=actor.revision,
                trace=[dict(row, name=names[row["id"]]) for row in got.trace])


class Game:
    """Answers lines for one project. Settings may change between lines."""

    def __init__(self):
        self.lock, self.open = threading.Lock(), None

    def _live(self, path, model, fields):
        """The conversation goes on when a character changes. Without fields nothing is kept on disk, but
        the character still follows the talk and finds facts asked for in other words."""
        key = (str(path) if fields else ":memory:", model, tuple(fields or sum(REMEMBER.values(), [])), bool(fields))
        with self.lock:
            if self.open is None or self.open[0] != key:
                if self.open and self.open[0][0] == key[0]:
                    service = self.open[1].service
                    service.chat.story_selector = None  # it held the previous model
                else:
                    service = memory_service(key[0])
                self.open = (key, Live(service, model, fields=list(key[2]), save="talk" if key[3] else "off"))
            return self.open[1]

    def _ruled(self, project, npc, text, given, sources, level, known, path, model):
        """The answer policy, products and outside sources: (exact answer, must it be the fallback, the only fact
        to answer with). Adds related facts from outside sources to known."""
        doc = project.get("knowledge")
        if not doc or not text or fact_for(given, text) or related_facts(given, text):
            return "", False, None  # the game itself just said it
        try:
            info = decide(doc, npc["id"], text, sources, level=level, language=npc["language"])
        except ValueError:
            raise SayError(400, '"level" must be a whole number from 1 to 9999.') from None
        if info["route"] == "fact":
            return info["evidence"][0]["answer"], False, None
        if info["route"] == "fallback":
            # "Where is my hometown?" is for the character's memory, not for the rules about places.
            mine = _PERSON.search(text) and not (info["kind"] in ("price", "stock") and story.question(text))
            if mine:
                return "", False, None
            # "Unknown" is only true when no fact answers it: "how much to sleep here?" is "room price".
            if info["reason"] in ("missing", "item_mismatch") and info["source"] == "project":
                rows = {q: a for q, a in known.items() if q and a}
                said = fact_for(rows, text)
                if said or info["mode"] == "strict":  # strict: registered questions only, whatever their category
                    return said, not said, None
                if len(rows) > 60:
                    near = related_facts(rows, text, 60)
                    rows = {q: a for q, a in rows.items() if a in near}
                fields = project.get("remember")
                live = self._live(path, model, sum(REMEMBER.values(), []) if fields is None else fields)
                judge = live.memory.judge.complete
                found = pick_fact(rows, text, judge)
                fact = next(((q, a) for q, a in rows.items() if found == [a]), None)
                if fact and answers(fact, text, judge):
                    return "", False, fact
            return "", True, None
        known.update({r["question"]: r["answer"] for r in info["evidence"]})
        return "", False, None

    def remembered(self, player, npc, forget=None, world=WORLD):
        """What the character keeps about a player, for Studio's screens."""
        live = self.open and self.open[1]
        if not live:
            return []
        key = dict(world=world, player=player, speaker=npc)
        if forget:
            live.remember(dict(key, op="forget", label=forget))
        return live.remember(dict(key, op="list"))["saved"]

    def say(self, project, path, model, data, sources=None):
        """(line, status), for callers that send no orders."""
        reply = self.respond(project, path, model, data, sources)
        return reply["line"], reply["status"]

    def respond(self, project, path, model, data, sources=None):
        """dict(line, status, order, routines). Raises SayError with a text the developer can act on."""
        for name in ("npc", "player", *(() if data.get("routines") and data.get("text") in (None, "") else ("text",))):
            if not isinstance(data.get(name), (str, int)) or not str(data[name]).strip():
                raise SayError(400, f'"{name}" is missing. Send npc, player and text.')
        npc = find(project, data["npc"])
        facts = data.get("facts") or {}
        if not isinstance(facts, dict) or not all(isinstance(v, (str, int, float)) for v in facts.values()):
            raise SayError(400, '"facts" must be an object such as {"torch": "7 gold"}.')
        known = {r["question"]: r["answer"] for r in project.get("knowledge", {}).get("rows", ()) if r["scope"] in ("*", npc["id"])}
        given = {tidy(k, 120): tidy(v, 160) for k, v in facts.items()}
        text = tidy(data.get("text", ""), 120)
        try:
            orders, routines = (check_orders(data.get(k) or {}) for k in ("orders", "routines"))
        except ValueError as exc:
            raise SayError(400, str(exc)) from None
        confirm = data.get("confirm") or []
        if not isinstance(confirm, list) or not all(isinstance(k, str) for k in confirm):
            raise SayError(400, '"confirm" must be a list of order ids such as ["sell_all"].')
        exact, ruled, only = self._ruled(project, npc, text, given, sources, data.get("level"), known, path, model)
        if (orders or routines) and (exact or ruled):  # an answer policy is about questions, not about orders
            judge = replace(model, temperature=0).complete
            if read_routine(text, routines, judge, routines)[0] in ("keep", "drop") or read_order(text, orders, judge):
                exact, ruled = "", False
        known.update(given)
        # A bare "7 gold" would be a cold reply, so the character tells even an exact match in their own words.
        known = {f"{q} / {q}": told(q, a) for q, a in known.items() if q and a}
        if only:
            known = {f"{text} / {only[0]}": told(*only)}
        if exact:
            known[text] = exact  # an expert asked for this answer word for word
        who, checker = character(project, npc["id"])
        fields = project.get("remember")
        usual = REMEMBER[npc["language"]]
        live = self._live(path, model, sum(REMEMBER.values(), []) if fields is None else fields)
        name = "studio:" + npc["id"]
        live.service.register_checker(name, checker, replace=True)
        key = dict(world=tidy(data.get("world") or WORLD, 64), player=tidy(data["player"], 64), speaker=npc["id"])
        if not key["player"] or not key["world"]:
            raise SayError(400, '"player" must hold letters or numbers.')
        with live.service.lock:
            rule = (WORLD if key["world"] == "studio-trial" else key["world"], key["player"], npc["id"])
            own, ends = settings(live.service.chat, rule), suffix_rules(live.service.chat, rule)
        if own and fields != []:  # fields, other names for them and endings to drop, from the expert screen
            usual = list(own)
            live.memory.aliases = {**(live.memory.aliases or {}), **own}
            live.memory.suffixes = {**(live.memory.suffixes or {}), **ends}
        else:
            usual = fields or usual
        if data.get("forget"):
            live.service.call(dict(key, op="reset"))
            live.memory.clear(tuple(key.values()))
            return dict(line="", status="reset", order=None, routines=[])
        if not text and routines and not data.get("text"):
            return dict(line="", status="routines", order=None, routines=live.memory.kept(tuple(key.values()), routines))
        if not text:
            raise SayError(400, '"text" holds nothing to answer.')
        if ruled:
            return dict(line=who.fallback, status="fallback", order=None, routines=live.memory.kept(tuple(key.values()), routines))
        reply = live.talk(dict(
            key, text=text, orders=orders, routines=routines, confirm=data.get("confirm") or (), fields=usual, zone="", opening=who.lines[0], facts=known, checker=name, stream=False, now=time.time(),
            persona=dict(voice=who.voice, lines=list(who.lines), fallback=who.fallback, language=who.language)))
        if not reply["ok"]:
            raise SayError(500, "The line could not be answered: " + str(reply.get("code")))
        result = reply["result"] or {}  # None: the player already said something newer
        line = re.sub("[\U0001f000-\U0001faff\ufe0f\u200d]", "", result.get("answer") or "")  # few game fonts have emoji
        return dict(line=" ".join(line.split()), status=result.get("status", "replaced"), order=result.get("order"),
                    routines=result.get("routines", []))


def wants_json(data):
    return "orders" in data or "routines" in data


def spoken(data, reply):
    """What /say sends back: the bare line, or JSON when the game sent orders or routines."""
    if not wants_json(data):
        return reply["line"]
    names = ("line", "order", "routines") if "routines" in data else ("line", "order")
    return json.dumps({k: reply[k] for k in names}, ensure_ascii=False)


class Door(BaseHTTPRequestHandler):
    """The game's door. No token: only this computer can reach it, and web pages are turned away by allowed().
    Subclasses give answer(data) for /say and act(data) for /act."""
    away = "Check the project and the model."

    def setup(self):
        super().setup()
        self.connection.settimeout(90)

    def log_message(self, *args):
        pass

    def send(self, status, value, mime="text/plain"):
        self.send_response(status)
        self.send_header("Content-Type", mime + "; charset=utf-8")
        self.send_header("Content-Length", str(len(value)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", "default-src 'self'; frame-ancestors 'none'; base-uri 'none'")
        self.end_headers()
        self.wfile.write(value)

    def allowed(self):
        port = self.server.server_port
        host = self.headers.get("Host")
        return host in (f"127.0.0.1:{port}", f"localhost:{port}") and self.headers.get("Origin", "http://" + host) == "http://" + host

    def refuse(self, status, value, mime="text/plain"):
        """Read a small body first: Windows aborts a send the server never read, and the answer is lost."""
        size = self.headers.get("Content-Length", "")
        if size.isascii() and size.isdigit() and int(size) <= 4 * LIMIT:
            self.rfile.read(int(size))
        self.close_connection = True
        self.send(status, value, mime)

    def do_POST(self):
        if not self.allowed():
            return self.refuse(403, b"Only programs on this computer may call this.")
        if self.path not in ("/say", "/act"):
            return self.refuse(404, b"Send lines to /say and situations to /act.")
        size = self.headers.get("Content-Length", "")
        if not (size.isascii() and size.isdigit() and int(size) <= LIMIT):
            return self.refuse(413, b"Send a body with Content-Length, up to 512 KB.")
        try:
            data = read_body(self.rfile.read(int(size)), self.headers.get("Content-Type"))
            if self.path == "/act":
                return self.send(200, json.dumps(self.act(data), ensure_ascii=False).encode(), "application/json")
            return self.send(200, self.answer(data).encode(), "application/json" if wants_json(data) else "text/plain")
        except SayError as exc:
            return self.send(exc.status, str(exc).encode(errors="replace"))
        except (ValueError, TypeError, sqlite3.Error):
            return self.send(500, self.away.encode())


class Server(ThreadingHTTPServer):
    request_queue_size = 256  # the default of 5 drops players who speak at the same moment
    allow_reuse_address = sys.platform != "win32"  # Windows would let two programs share the port


def add_sources(parser):
    parser.add_argument("--knowledge-db", type=Path, help="read-only SQLite facts table")
    parser.add_argument("--live-file", type=Path, help="plugin-maintained JSON snapshot")
    parser.add_argument("--inventory-file", type=Path, help="read-only per-NPC stock snapshot")


def sources_of(args):
    return {k: v for k, v in (("sqlite", args.knowledge_db), ("live", args.live_file), ("inventory", args.inventory_file)) if v}


def make_server(project, memory, port=18770, sources=None, timeout=TIMEOUT):
    """Serve /say and /act for a checked project. memory is the file that keeps what players told."""
    game, model = Game(), replace(model_of(validate(project)["model"]), timeout=timeout)

    class Handler(Door):
        def act(self, data):
            return act(project, data)

        def answer(self, data):
            return spoken(data, game.respond(project, memory, model, data, sources))

    server = Server(("127.0.0.1", port), Handler)
    server.game = game
    return server


def ready(model):
    """Load the model before the first player speaks, and tell the developer how it went."""
    korean = str(locale.getlocale()[0]).lower().startswith("ko")
    print("모델을 불러오는 중입니다. 처음에는 몇 분 걸릴 수 있습니다." if korean else
          "Loading the model. The first time may take a few minutes.", flush=True)
    try:
        model.load()
    except (OSError, ValueError, HTTPException) as exc:
        print(model_advice(exc, model)[not korean], flush=True)
    else:
        print("준비됐습니다." if korean else "Ready.", flush=True)


def main(argv=None):
    parser = argparse.ArgumentParser(description="Answer a game with a project file such as examples/npc/my-game.en.json.")
    parser.add_argument("project", type=Path, help="the project JSON, written by hand or saved from Studio")
    parser.add_argument("--port", type=int, default=18770)
    parser.add_argument("--memory", type=Path, help="where to keep what players told (default: next to the project)")
    parser.add_argument("--timeout", type=float, default=TIMEOUT,
                        help="seconds to wait for the model before the character uses the fallback line (default: %(default)s)")
    add_sources(parser)
    args = parser.parse_args(argv)
    if not 1 <= args.timeout <= 600:
        parser.error("--timeout must be from 1 to 600")
    try:
        project = json.loads(args.project.read_text(encoding="utf-8-sig"))
        server = make_server(project, args.memory or args.project.with_suffix(".sqlite3"), args.port, sources_of(args), args.timeout)
    except (OSError, ValueError) as exc:
        parser.exit(1, f"{args.project}: {exc}\n")
    with server:
        print(f"http://127.0.0.1:{server.server_port}/say", flush=True)
        threading.Thread(target=ready, args=(model_of(project["model"]),), daemon=True).start()
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
