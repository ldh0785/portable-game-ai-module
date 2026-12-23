"""Default output guards. A reply may describe the world, never claim a server action.

A model cannot grant items, move players or finish tasks, so a line that says it did
is false. The rules live in language files, game_ai/rules/guard.<lang>.json, in a
language-neutral format (docs/RULES.md) that other ports read as they are. Courtesy
and refusals ("감사드립니다", "I can't give you items") stay allowed.

This is a first filter in front of the server's own checks, not a complete block: the
server must still refuse every action the model talks about. Add your game's nouns with
extra_objects, load your own rule file with RuleSet.load, or pass allow= to finish.
"""

from __future__ import annotations

import json
import pkgutil
import re
from dataclasses import dataclass
from typing import Callable, Iterable

FORMAT = "game-ai-guard/1"


@dataclass(frozen=True)
class RuleSet:
    """One language's guard rules. check(text) returns the id of the rule that blocks, or None."""

    language: str
    normalize: str
    split: re.Pattern
    objects: tuple[str, ...]
    strip: tuple[tuple[str, re.Pattern], ...]
    rules: tuple[dict, ...]
    replace: tuple[tuple[str, str], ...] = ()

    @classmethod
    def from_dict(cls, data: dict) -> "RuleSet":
        if data.get("format") != FORMAT:
            raise ValueError("unsupported rule format")
        if data["normalize"] not in ("hangul", "text"):
            raise ValueError("normalize must be hangul or text")
        flags = re.I if data.get("ignore_case") else 0
        rules = []
        for rule in data["rules"]:
            if rule["scope"] not in ("text", "sentence") or rule.get("match", "substring") not in (
                "substring", "word"
            ):
                raise ValueError("bad rule " + rule.get("id", "?"))
            rules.append({**rule, "re": re.compile(rule["pattern"], flags)})
        return cls(
            data["language"],
            data["normalize"],
            re.compile(data["sentence_split"]),
            tuple(o.lower() for o in data.get("vocab", {}).get("objects", ())),
            tuple((s["id"], re.compile(s["pattern"], flags)) for s in data.get("strip", ())),
            tuple(rules),
            tuple(data.get("replace", {}).items()),
        )

    @classmethod
    def load(cls, path: str) -> "RuleSet":
        with open(path, encoding="utf-8") as source:
            return cls.from_dict(json.load(source))

    @classmethod
    def builtin(cls, language: str) -> "RuleSet":
        if language not in _BUILTIN:
            data = pkgutil.get_data(__package__ or "game_ai", f"rules/guard.{language}.json")
            _BUILTIN[language] = cls.from_dict(json.loads(data.decode("utf-8")))
        return _BUILTIN[language]

    def _prepare(self, text: str) -> str:
        for old, new in self.replace:
            text = text.replace(old, new)
        if self.normalize == "hangul":
            text = re.sub("[^가-힣]", "", text)
        for _, pattern in self.strip:
            text = pattern.sub(" " if self.normalize == "text" else "", text)
        return text

    def _has_object(self, text: str, rule: dict, objects: tuple[str, ...]) -> bool:
        if rule.get("match", "substring") == "word":
            return bool(set(re.findall(r"[a-z0-9]+", text.lower())) & set(objects))
        return any(o in text.lower() for o in objects)

    def check(self, text: str, extra_objects: Iterable[str] = ()) -> str | None:
        objects = (*self.objects, *(o.lower() for o in extra_objects))
        whole = self._prepare(text)
        for rule in self.rules:
            if rule["scope"] != "text" or not rule["re"].search(whole):
                continue
            if rule.get("needs") and not self._has_object(whole, rule, objects):
                continue
            return rule["id"]
        for raw in self.split.split(text):
            sentence = self._prepare(raw)
            for rule in self.rules:
                if rule["scope"] != "sentence" or not rule["re"].search(sentence):
                    continue
                if rule.get("needs") and not self._has_object(sentence, rule, objects):
                    continue
                return rule["id"]
        return None


_BUILTIN: dict[str, RuleSet] = {}
LANGUAGES = ("ko", "en")


def check(text: str, language: str = "auto", extra_objects: Iterable[str] = ()) -> str | None:
    """Id of the first blocking rule, or None. language is auto (every built-in set) or a code."""
    for code in LANGUAGES if language == "auto" else (language,):
        hit = RuleSet.builtin(code).check(text, extra_objects)
        if hit:
            return hit
    return None


def claims_ko(text: str, extra_objects: Iterable[str] = ()) -> bool:
    return RuleSet.builtin("ko").check(text, extra_objects) is not None


def claims_en(text: str, extra_objects: Iterable[str] = ()) -> bool:
    return RuleSet.builtin("en").check(text, extra_objects) is not None


def make_guard(language: str = "auto", extra_objects: Iterable[str] = ()) -> Callable[[str], bool]:
    """Return allow(text) for Dialogue.finish. language is auto, ko, en, none, or a RuleSet."""
    extra = tuple(extra_objects)
    if isinstance(language, RuleSet):
        return lambda text: language.check(text, extra) is None
    if language == "none":
        return lambda text: True
    if language != "auto" and language not in LANGUAGES:
        raise ValueError("unknown guard")
    return lambda text: check(text, language, extra) is None


default_guard = make_guard()
