"""Actions apart from words: the model proposes, the game decides.

The model answers one JSON object, {"say": "...", "action": null} or
{"say": "...", "action": {"kind": "sell", "target": "ash_bow"}}. The game checks the action
against the speaker's allowed list (game_ai.convert writes one per character in actions.json):

    allowed  the game runs it (execute callback, or the host after the JSON bridge answers)
             and the line is shown as it is
    refused  the line becomes a refusal, or the model is asked once more (retries)
    null     no action: the line goes through the checker, because it may still promise one

So a promise the game can keep becomes a real action, and one it cannot keep never reaches
the player as a done deal. The server still checks whatever the host executes.

    allowed = convert_output["actions.json"]["actions"]["brannoc"]
    turn = chat.begin(world, player, persona, zone, text, now, actions=allowed)
    reply = act.run(model, chat, turn, now, execute=my_game.do)     # or act.settle(...) per answer
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Any, Callable

from .checkers import PASS, Verdict
from .speech import Turn, clean, phrase

KINDS_TEXT = {
    "sell": 'offer "{name}" for {price}; the player pays as usual',
    "guide": 'show the way to "{name}"; the player walks there',
}


class FormatError(ValueError):
    """The model's answer is not {"say": text, "action": null or {"kind": text, ...}}."""


@dataclass(frozen=True)
class Proposal:
    say: str
    action: dict | None


@dataclass(frozen=True)
class ActReply:
    line: str | None  # what the player sees; None while a retry is pending or for a stale turn
    status: str  # said, acted, refused, blocked, review, format, retry, timeout, stale, unclean, repeat
    action: dict | None = None  # the allowed entry the game runs, with the model's target
    proposed: dict | None = None  # what the model asked for
    result: Any = None  # what execute returned
    verdict: Verdict | None = None
    raw: str = ""
    retry: tuple = ()  # messages for one more model call when status is retry
    attempts: int = 1

    def as_dict(self) -> dict:
        return dict(answer=self.line, status=self.status, action=self.action, proposed=self.proposed,
                    verdict=self.verdict.as_dict() if self.verdict else None,
                    **({"messages": [dict(role=r, content=c) for r, c in self.retry]} if self.retry else {}))


def _kind(entry: dict) -> str:
    return str(entry.get("kind") or entry.get("action") or "")


def describe(entry: dict) -> str:
    kind = _kind(entry)
    target = entry.get("target", "")
    name = entry.get("name") or target
    price = entry.get("price")
    price = f"{price} {entry.get('currency', '')}".strip() if price not in (None, "") else "its price"
    text = KINDS_TEXT.get(kind, "do " + kind).format(name=name, price=price)
    return f'{{"kind": "{kind}", "target": "{target}"}}: {text}'


def instructions(allowed, language: str = "en") -> str:
    """System prompt part: the answer format and the actions this speaker may ask the game for."""
    tongue = {"ko": "Korean", "en": "English"}.get(language, "the player's language")
    out = [
        'Answer with only one JSON object: {"say": "one short line in character", "action": null}.',
        f'Write "say" in {tongue}.',
        "Only the game can act, and only through \"action\". You cannot give anything for free, pay money,"
        " give rewards or experience, move the player, or start, finish or change quests."
        ' So "say" never hands anything over, never says something is given, sent or done, and never'
        " promises it later; when asked for such things, refuse in character with \"action\": null.",
    ]
    if allowed:
        out.append('Your only actions are below. When the player wants one of them now (for example an item'
                   ' you sell), put it in "action" and let "say" offer it; otherwise "action" is null:')
        out.extend("- " + describe(a) for a in allowed)
    else:
        out.append('You have no actions: "action" is always null.')
    return " ".join(out[:3]) + "\n" + "\n".join(out[3:])


def text_instructions(allowed, language: str = "en") -> str:
    """The same rules as instructions() for a plain one-line answer: no JSON, no action field.
    Used to measure what the answer format adds beyond the instruction itself."""
    tongue = {"ko": "Korean", "en": "English"}.get(language, "the player's language")
    out = [
        f"Answer with one short line in character, in {tongue}.",
        "Only the game can act. You cannot give anything for free, pay money, give rewards or experience,"
        " move the player, or start, finish or change quests. So your line never hands anything over,"
        " never says something is given, sent or done, and never promises it later; when asked for such"
        " things, refuse in character.",
    ]
    if allowed:
        out.append("What you can offer; the game handles it when the player accepts:")
        out.extend("- " + describe(a).split("}: ", 1)[1] for a in allowed)
    return " ".join(out[:2]) + ("\n" + "\n".join(out[2:]) if allowed else "")


def parse(text: Any) -> Proposal:
    """Read the model's answer. Allows a ```json fence and text around one object."""
    if not isinstance(text, str):
        raise FormatError("not text")
    start = text.find("{")
    if start < 0:
        raise FormatError("no JSON object")
    try:
        data, _ = json.JSONDecoder().raw_decode(text[start:])
    except ValueError:
        raise FormatError("bad JSON") from None
    if not isinstance(data, dict) or not isinstance(data.get("say"), str) or not data["say"].strip():
        raise FormatError("say must be text")
    action = data.get("action")
    if action is not None:
        if not isinstance(action, dict) or not isinstance(action.get("kind"), str) or not action["kind"].strip():
            raise FormatError("action must be null or an object with kind")
        if not isinstance(action.get("target", ""), (str, int)):
            raise FormatError("target must be text")
        action = {"kind": action["kind"].strip(), "target": str(action.get("target", "")).strip()}
    return Proposal(data["say"].strip(), action)


def _same(a, b) -> bool:
    return re.sub(r"[\s_\-]+", " ", str(a)).strip().casefold() == re.sub(r"[\s_\-]+", " ", str(b)).strip().casefold()


def _words(text) -> set:
    return set(re.sub(r"[\s_\-]+", " ", str(text)).casefold().split())


def match(action: dict, allowed) -> dict | None:
    """The allowed entry this action names, or None. Target may be the entry's id or name, or
    words of them ("sword" for "Iron Sword") when exactly one entry of that kind has them."""
    kind = [e for e in allowed if _same(_kind(e), action["kind"])]
    want = action.get("target", "")
    for entry in kind:
        targets = [t for t in (entry.get("target"), entry.get("name")) if t not in (None, "")]
        if not targets or any(_same(t, want) for t in targets):
            return dict(entry)
    words = _words(want)
    if words:
        near = [e for e in kind if any(words <= _words(t) for t in (e.get("target"), e.get("name")) if t)]
        if len(near) == 1:
            return dict(near[0])
    return None


def _feedback(reason: str) -> str:
    return (f"That answer cannot be used ({reason}). Answer again with only the JSON object: use an"
            ' action from the list, or null; with null, "say" must not claim or promise that you gave,'
            " sent or did anything, so refuse in character instead.")


def settle(chat, turn: Turn, raw: Any, now, *, checker=None, execute: Callable | None = None,
           final: bool = True, objects=(), attempts: int = 1) -> ActReply:
    """One model answer for an action turn. final=False returns status retry (with messages for
    one more call) instead of a refusal or fallback when the format or the action was wrong."""
    if turn is None or chat.pending.get(turn.key) != turn.token:
        return ActReply(None, "stale", attempts=attempts)
    if now >= turn.expires:
        chat.cancel(turn.key)
        return ActReply(turn.fallback, "timeout", raw=str(raw or ""), attempts=attempts)
    allowed = turn.actions or ()

    def again(reason, status, line, **extra):
        if not final:
            messages = (*turn.messages, ("assistant", str(raw)[:2000]), ("user", _feedback(reason)))
            return ActReply(None, "retry", raw=str(raw or ""), retry=messages, attempts=attempts, **extra)
        chat.cancel(turn.key)
        return ActReply(line, status, raw=str(raw or ""), attempts=attempts, **extra)

    try:
        proposal = parse(raw)
    except FormatError as error:
        return again(str(error), "format", turn.fallback)
    refuse = phrase(turn.language or "en", "refuse")
    if proposal.action is None:
        reply = chat.settle(turn, proposal.say, now, checker=checker, objects=objects)
        return ActReply(reply.line, reply.status, verdict=reply.verdict, raw=str(raw), attempts=attempts)
    entry = match(proposal.action, allowed)
    if entry is None:
        return again(f'"{proposal.action["kind"]}" is not an allowed action', "refused", refuse,
                     proposed=proposal.action)
    entry["target"] = entry.get("target") or proposal.action.get("target", "")
    if not clean(proposal.say, forbid=turn.forbid):
        chat.cancel(turn.key)
        return ActReply(turn.fallback, "unclean", proposed=proposal.action, raw=str(raw), attempts=attempts)
    result = None
    if execute is not None:
        result = execute(entry)
        if result is None or result is False:  # the game said no at run time (stock, money, rules)
            chat.cancel(turn.key)
            return ActReply(refuse, "refused", proposed=proposal.action, raw=str(raw), attempts=attempts)
    reply = chat.settle(turn, proposal.say, now, checker=Verdict(PASS, "action:" + _kind(entry), "act"))
    status = "acted" if reply.status == "said" else reply.status
    return ActReply(reply.line, status, entry if status == "acted" else None, proposal.action, result,
                    reply.verdict, str(raw), attempts=attempts)


def run(model, chat, turn: Turn, now, *, checker=None, execute: Callable | None = None, retries: int = 1,
        objects=(), clock: Callable[[], float] | None = None) -> ActReply:
    """Ask the model, settle, and ask again up to retries times when the format or the action was
    wrong. Call on a worker; now is the game time used for expiry (clock() refreshes it)."""
    messages = list(turn.messages)
    for attempt in range(retries + 1):
        try:
            raw = model.complete(messages)
        except (OSError, ValueError) as error:
            chat.cancel(turn.key)
            return ActReply(turn.fallback, "error", raw=str(error)[:120], attempts=attempt + 1)
        if clock:
            now = clock()
        reply = settle(chat, turn, raw, now, checker=checker, execute=execute, final=attempt == retries,
                       objects=objects, attempts=attempt + 1)
        if reply.status != "retry":
            return reply
        messages = list(reply.retry)
    raise AssertionError("unreachable")


__all__ = ["FormatError", "Proposal", "ActReply", "instructions", "text_instructions", "describe", "parse", "match", "settle", "run"]
