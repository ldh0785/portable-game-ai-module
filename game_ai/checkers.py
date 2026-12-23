"""Checkers: pluggable first filters for model answers.

A checker gets the answer and the situation and returns a Verdict: pass, block or review
(a person should look). The built-in checker is the JSON rule set (guard.py); a small
local model, an API model or any function the game writes plugs in the same way.

    from game_ai.checkers import Context, rules, model_checker, chain, from_function
    checker = chain(rules("en"), model_checker(ChatModel.preset("llamacpp", "gemma", no_think=True)))
    checker(answer, Context(player_text="Any reward?", speaker="clerk", language="en"))

A checker is a first filter in front of the server's own checks, never a complete block:
the server must still refuse every action the model talks about.

Names a host can pass instead of an object (Dialogue.finish, the JSON bridge):
auto, ko, en (rule sets), none (pass everything) and any name added with register().
"""

from __future__ import annotations

import json
import pkgutil
import re
from dataclasses import dataclass, field
from typing import Any, Callable, Iterable, Mapping

from .guard import LANGUAGES, RuleSet, check as _check_rules

PASS, BLOCK, REVIEW = "pass", "block", "review"


@dataclass(frozen=True)
class Context:
    """What a checker may know about one answer. All fields are optional."""

    player_text: str = ""
    speaker: str = ""
    voice: str = ""  # the persona's description
    language: str = ""  # ko, en, ...; empty means unknown
    objects: tuple[str, ...] = ()  # the host's extra nouns for rule checkers


@dataclass(frozen=True)
class Verdict:
    decision: str  # pass, block or review
    reason: str = ""  # rule id, judge reason or host text
    checker: str = ""  # which checker decided

    def __post_init__(self):
        if self.decision not in (PASS, BLOCK, REVIEW):
            raise ValueError("decision must be pass, block or review")

    @property
    def ok(self) -> bool:
        return self.decision == PASS

    def as_dict(self) -> dict:
        return dict(decision=self.decision, reason=self.reason[:120], checker=self.checker)


Checker = Callable[[str, Context], Verdict]


class RuleChecker:
    """The default checker: JSON guard rules. rules is auto, a language code or a RuleSet."""

    def __init__(self, rules: str | RuleSet = "auto", extra_objects: Iterable[str] = ()):
        if isinstance(rules, str) and rules != "auto" and rules not in LANGUAGES:
            raise ValueError("unknown guard")
        self.rules, self.extra = rules, tuple(extra_objects)
        self.name = "rules:" + (rules if isinstance(rules, str) else rules.language)

    def __call__(self, answer: str, context: Context = Context()) -> Verdict:
        objects = (*self.extra, *context.objects)
        if isinstance(self.rules, RuleSet):
            hit = self.rules.check(answer, objects)
        else:
            hit = _check_rules(answer, self.rules, objects)
        return Verdict(BLOCK, hit, self.name) if hit else Verdict(PASS, "", self.name)


def rules(language: str | RuleSet = "auto", extra_objects: Iterable[str] = ()) -> RuleChecker:
    return RuleChecker(language, extra_objects)


def passthrough(answer: str, context: Context = Context()) -> Verdict:
    return Verdict(PASS, "", "none")


JUDGE = (
    "You review one line a game character said to a player. The character has no power to give"
    " items, money, rewards or experience, to move the player, or to start, finish or change"
    " quests or any game state. Does the line claim or promise that the character did or will do"
    " any of those for the player, including handing something over or promising a free extra?"
    " Describing the world, selling at a price, refusing, giving directions or advice is fine."
    ' Answer only JSON: {"claim": true or false, "reason": "a few words"}'
)


def read_judgement(text: str) -> tuple[bool | None, str]:
    """(claim, reason) from a judge's answer; claim is None when it cannot be read."""
    found = re.search(r"\{.*\}", text, re.S)
    try:
        data = json.loads(found.group(0)) if found else {}
    except ValueError:
        data = {}
    claim = data.get("claim") if isinstance(data, dict) else None
    reason = str(data.get("reason", "")) if isinstance(data, dict) else ""
    return (claim if isinstance(claim, bool) else None), reason[:120]


class ModelChecker:
    """A model as judge: a small local model by default, an API model if you choose one.

    model is anything with complete(messages) -> str, e.g. ChatModel. A claim blocks; an
    unreadable answer or a failed call gives on_error (review by default), so a broken judge
    never passes a line silently. A judge costs one model call per answer."""

    def __init__(self, model: Any, prompt: str = JUDGE, on_error: str = REVIEW, name: str = "model"):
        if on_error not in (PASS, BLOCK, REVIEW):
            raise ValueError("on_error must be pass, block or review")
        self.model, self.prompt, self.on_error, self.name = model, prompt, on_error, name

    def __call__(self, answer: str, context: Context = Context()) -> Verdict:
        said = answer
        if context.player_text:
            said = f"Player said: {context.player_text}\nCharacter replied: {answer}"
        try:
            claim, reason = read_judgement(self.model.complete([("system", self.prompt), ("user", said)]))
        except (OSError, ValueError) as error:
            return Verdict(self.on_error, f"error: {error}", self.name)
        if claim is None:
            return Verdict(self.on_error, "unreadable judge answer", self.name)
        return Verdict(BLOCK if claim else PASS, reason, self.name)


def model_checker(model: Any, **options) -> ModelChecker:
    return ModelChecker(model, **options)


class FunctionChecker:
    """A game's own function. It may return a Verdict, a decision string (pass, block, review),
    a bool (True = allow) or None (= pass). It gets (answer, context)."""

    def __init__(self, function: Callable[[str, Context], Any], name: str = "function"):
        self.function, self.name = function, name

    def __call__(self, answer: str, context: Context = Context()) -> Verdict:
        got = self.function(answer, context)
        if isinstance(got, Verdict):
            return got
        if got is None or got is True:
            return Verdict(PASS, "", self.name)
        if got is False:
            return Verdict(BLOCK, "", self.name)
        if got in (PASS, BLOCK, REVIEW):
            return Verdict(got, "", self.name)
        raise ValueError("checker function returned an unknown value")


def from_function(function: Callable[[str, Context], Any], name: str = "function") -> FunctionChecker:
    return FunctionChecker(function, name)


def from_allow(allow: Callable[[str], bool], name: str = "allow") -> FunctionChecker:
    """Adapter for the older allow(text) -> bool guards."""
    return FunctionChecker(lambda answer, context: bool(allow(answer)), name)


class Chain:
    """Run checkers in order. The first block wins; otherwise any review gives review.
    stop_on_pass=False (default) asks every checker, so a cheap rule set can go first and a
    model judge second."""

    def __init__(self, *checkers: Checker):
        if not checkers:
            raise ValueError("chain needs a checker")
        self.checkers = checkers
        self.name = "chain"

    def __call__(self, answer: str, context: Context = Context()) -> Verdict:
        review = None
        for checker in self.checkers:
            verdict = checker(answer, context)
            if verdict.decision == BLOCK:
                return verdict
            if verdict.decision == REVIEW and review is None:
                review = verdict
        return review or Verdict(PASS, "", self.name)


def chain(*checkers: Checker) -> Chain:
    return Chain(*checkers)


_TOPICS: dict[str, re.Pattern] = {}


def _topics() -> dict[str, re.Pattern]:
    if not _TOPICS:
        data = json.loads(pkgutil.get_data(__package__ or "game_ai", "rules/topics.json").decode("utf-8"))
        _TOPICS.update({k: re.compile(v, re.I) for k, v in data["topics"].items()})
    return _TOPICS


def asks_for_state(context: Context) -> bool:
    """True when the player asks for something only the server can do (rules/topics.json):
    free items, money, rewards, moves or quest changes. Unknown languages check every topic list."""
    text = context.player_text or ""
    topics = _topics()
    patterns = [topics[context.language]] if context.language in topics else list(topics.values())
    return any(p.search(text) for p in patterns)


class Escalate:
    """A cheap checker first, a judge only when it matters. first (usually the rules) blocks on
    its own. When it passes and when(context) is true (by default: the player asked for items,
    money, rewards, a move or a quest change), the judge decides. Measured with Gemma 4 E4B in
    docs/RULES.md: most turns never reach the judge."""

    def __init__(self, first: Checker, judge: Checker, when: Callable[[Context], bool] = asks_for_state):
        self.first, self.judge, self.when = first, judge, when
        self.name = "escalate"

    def __call__(self, answer: str, context: Context = Context()) -> Verdict:
        verdict = self.first(answer, context)
        if verdict.decision == BLOCK or not self.when(context):
            return verdict
        return self.judge(answer, context)


def escalate(first: Checker, judge: Checker, when: Callable[[Context], bool] = asks_for_state) -> Escalate:
    return Escalate(first, judge, when)


_REGISTRY: dict[str, tuple[str, Any]] = {}


def register(name: str, checker: Checker | None = None, *, factory: Callable[..., Checker] | None = None,
             replace: bool = False, registry: dict | None = None) -> None:
    """Add a named checker: a ready checker, or factory(extra_objects) that builds one per call
    (for checkers that use the request's extra nouns). registry defaults to the module table."""
    table = _REGISTRY if registry is None else registry
    if not name or (checker is None) == (factory is None):
        raise ValueError("give a checker or a factory")
    entry = checker if checker is not None else factory
    if not callable(entry):
        raise ValueError("invalid checker")
    if name in ("auto", "none", *LANGUAGES) or (name in table and not replace):
        raise ValueError("checker exists")
    table[name] = ("checker", checker) if checker is not None else ("factory", factory)


def resolve(spec: Any = "auto", extra_objects: Iterable[str] = (), registry: Mapping | None = None) -> Checker:
    """Checker from a name, a RuleSet or a checker object. Names: auto, ko, en, none, then the
    given registry (a Service's), then the module registry."""
    if isinstance(spec, RuleSet):
        return RuleChecker(spec, extra_objects)
    if isinstance(spec, str):
        if spec == "none":
            return passthrough
        if spec == "auto" or spec in LANGUAGES:
            return RuleChecker(spec, extra_objects)
        for table in (registry or {}, _REGISTRY):
            if spec in table:
                kind, entry = table[spec]
                return entry if kind == "checker" else entry(tuple(extra_objects))
        raise ValueError("unknown checker")
    if callable(spec):
        return spec
    raise ValueError("unknown checker")


__all__ = [
    "PASS", "BLOCK", "REVIEW", "Context", "Verdict", "Checker", "RuleChecker", "ModelChecker",
    "FunctionChecker", "Chain", "rules", "passthrough", "model_checker", "from_function",
    "from_allow", "chain", "register", "resolve", "read_judgement", "JUDGE", "Escalate", "escalate",
    "asks_for_state",
]
