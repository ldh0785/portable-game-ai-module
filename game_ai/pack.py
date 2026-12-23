"""Load what game_ai.convert wrote and use it in a dialogue.

    pack = Pack.load("build/en")          # the folder convert --out wrote
    chat = Dialogue()
    turn = pack.begin(chat, "world", "player-1", "brannoc", "square", "How much is the bow?", now)
    ...ask your model with turn.messages...
    line = pack.finish(chat, turn, answer, now)

For each speaker the pack gives the persona, its exact-answer facts, the offers it may make
(sell and guide, shown to the model; action_turn=True asks for {"say", "action"} instead) and a
rule checker that knows the game's nouns. Pack.from_outputs takes convert.build's result
without writing files. Over JSON, start the bridge or web server with --pack name=folder and
send "pack": name instead of persona, facts and offers (docs/PROTOCOL.md).

The pack only reads files with fixed names in one folder. The host still owns which speakers
exist, and the server still checks every action before it happens.
"""

from __future__ import annotations

import json
import os
from typing import Any, Mapping

from . import act
from .checkers import RuleChecker
from .guard import LANGUAGES, RuleSet
from .policy import route as _route
from .speech import Persona

FILES = {
    "personas.json": "game-ai-personas/1",
    "facts.json": "game-ai-facts/1",
    "actions.json": "game-ai-actions/1",
    "routes.json": "game-ai-routes/1",
    "objects.json": "game-ai-objects/1",
}
PERSONA_FIELDS = {"voice", "lines", "kind", "cues", "fallback", "offline", "language"}


class PackError(ValueError):
    """Every problem found while loading, not just the first."""

    def __init__(self, problems):
        self.problems = list(problems)
        super().__init__("; ".join(self.problems))


class Pack:
    def __init__(self, language: str, personas: Mapping[str, Persona], facts: Mapping[str, Mapping[str, str]],
                 actions: Mapping[str, list], graph: Mapping[str, list], objects=(), rules: RuleSet | None = None):
        self.language = language
        self.personas = dict(personas)
        self.speaker_facts = {k: dict(v) for k, v in facts.items()}
        self.actions = {k: [dict(a) for a in v] for k, v in actions.items()}
        self.graph = {k: list(v) for k, v in graph.items()}
        self.objects = tuple(objects)
        self.rules = rules
        self.names: dict[str, str] = {}  # display names from personas.json, when given
        self._checker = (RuleChecker(rules) if rules is not None
                         else RuleChecker(language if language in LANGUAGES else "auto", self.objects))

    # ---- loading ---------------------------------------------------------------------------

    @classmethod
    def load(cls, folder: str, personas: str = "personas.json") -> "Pack":
        """Read a folder convert wrote. personas.json is required, the rest optional.
        personas= reads another persona file instead, e.g. the personas.refined.json a person
        has checked (game_ai.refine)."""
        if os.path.basename(personas) != personas or not personas.endswith(".json"):
            raise PackError(["personas must be a .json file name in the folder"])
        out, problems = {}, []
        names = [n for n in FILES if n != "personas.json"] + [personas]
        try:
            names += [n for n in os.listdir(folder) if n.startswith("guard.") and n.endswith(".json")]
        except OSError:
            raise PackError([f"cannot read folder {folder!r}"]) from None
        for name in names:
            path = os.path.join(folder, name)
            if not os.path.isfile(path):
                continue
            try:
                with open(path, encoding="utf-8") as f:
                    out["personas.json" if name == personas else name] = json.load(f)
            except (OSError, ValueError) as e:
                problems.append(f"{name}: cannot read ({e.__class__.__name__})")
        if problems:
            raise PackError(problems)
        return cls.from_outputs(out)

    @classmethod
    def from_outputs(cls, out: Mapping[str, Any]) -> "Pack":
        """Build from {file name: parsed JSON}, as convert.build returns it."""
        problems = []
        for name, fmt in FILES.items():
            if name in out and (not isinstance(out[name], Mapping) or out[name].get("format") != fmt):
                problems.append(f"{name}: format must be {fmt}")
        if "personas.json" not in out:
            problems.append("personas.json is missing")
        if problems:
            raise PackError(problems)
        doc = out["personas.json"]
        language = doc.get("language") or "auto"
        personas, names = {}, {}
        for pid, p in (doc.get("personas") or {}).items():
            if not isinstance(p, Mapping):
                problems.append(f"persona {pid}: not an object")
                continue
            fields = {k: v for k, v in p.items() if k in PERSONA_FIELDS}
            lines = fields.get("lines")
            if not isinstance(fields.get("voice"), str) or not fields["voice"].strip():
                problems.append(f"persona {pid}: voice is required")
            if not isinstance(lines, list) or not lines or not all(isinstance(x, str) and x.strip() for x in lines):
                problems.append(f"persona {pid}: lines must be a nonempty list of text")
                continue
            fields["lines"] = tuple(lines)
            if isinstance(p.get("name"), str) and p["name"].strip():
                names[pid] = p["name"].strip()
            fields.setdefault("language", language if language != "auto" else "")
            try:
                personas[pid] = Persona(id=pid, **fields)
            except TypeError:
                problems.append(f"persona {pid}: bad fields")
        if not personas and not problems:
            problems.append("personas.json has no personas")

        facts = (out.get("facts.json") or {}).get("speakers") or {}
        actions = (out.get("actions.json") or {}).get("actions") or {}
        graph = (out.get("routes.json") or {}).get("graph") or {}
        objects = (out.get("objects.json") or {}).get("objects") or []
        for speaker, table in facts.items():
            if speaker != "*" and speaker not in personas:
                problems.append(f"facts.json: unknown speaker {speaker}")
            if not isinstance(table, Mapping) or not all(isinstance(k, str) and isinstance(v, str)
                                                         for k, v in table.items()):
                problems.append(f"facts.json: {speaker} must map text to text")
        for speaker, allowed in actions.items():
            if speaker not in personas:
                problems.append(f"actions.json: unknown speaker {speaker}")
            if not isinstance(allowed, list) or not all(isinstance(a, Mapping) and a.get("action") in act.KINDS_TEXT
                                                        and a.get("target") for a in allowed):
                problems.append(f"actions.json: {speaker} has an entry without a known action and target")
        if not all(isinstance(o, str) for o in objects):
            problems.append("objects.json: objects must be text")

        rules = None
        guard_name = f"guard.{language}.json"
        if guard_name in out:
            try:
                rules = RuleSet.from_dict(out[guard_name])
            except (KeyError, TypeError, ValueError) as e:
                problems.append(f"{guard_name}: {e.__class__.__name__}")
        if problems:
            raise PackError(problems)
        pack = cls(language, personas, facts, actions, graph, objects, rules)
        pack.names = names
        return pack

    # ---- per speaker -----------------------------------------------------------------------

    @property
    def speakers(self) -> tuple[str, ...]:
        return tuple(self.personas)

    def persona(self, speaker: str) -> Persona:
        if speaker not in self.personas:
            raise KeyError(speaker)
        return self.personas[speaker]

    def facts(self, speaker: str) -> dict:
        """Shared facts, then the speaker's own on top (same as convert.facts_for)."""
        return {**self.speaker_facts.get("*", {}), **self.speaker_facts.get(speaker, {})}

    def offers(self, speaker: str) -> list:
        return [dict(a) for a in self.actions.get(speaker, [])]

    def checker(self, extra_objects=()):
        """Rule checker with the game's nouns (the merged guard convert wrote), plus extra_objects."""
        if not extra_objects:
            return self._checker
        if self.rules is not None:
            return RuleChecker(self.rules, extra_objects)
        return RuleChecker(self._checker.rules, (*self.objects, *extra_objects))

    def route(self, start: str, goal: str, closed=()):
        return _route(self.graph, start, goal, closed)

    # ---- dialogue --------------------------------------------------------------------------

    def begin(self, chat, world, player, speaker, zone, text, now, *, action_turn=False, **kw):
        """chat.begin with this speaker's persona, facts and offers. action_turn=True: the model
        answers {"say", "action"} and finish goes through act.settle."""
        kw.setdefault("facts", self.facts(speaker))
        offers = self.offers(speaker)
        if action_turn:
            kw.setdefault("actions", offers)
        elif offers:
            kw.setdefault("offers", offers)
        return chat.begin(world, player, self.persona(speaker), zone, text, now, **kw)

    def finish(self, chat, turn, answer, now, **kw):
        """The line to show (text turns) or an act.ActReply (action turns), checked with this
        pack's checker unless checker= is given."""
        kw.setdefault("checker", self._checker)
        if turn is not None and turn.actions is not None:
            return act.settle(chat, turn, answer, now, **kw)
        return chat.finish(turn, answer, now, **kw)


def parse_spec(spec: str) -> tuple[str, str]:
    """name=folder from a command line."""
    name, sep, folder = spec.partition("=")
    if not sep or not name or not folder:
        raise ValueError("--pack needs name=folder")
    return name, folder


__all__ = ["Pack", "PackError", "parse_spec", "FILES"]
