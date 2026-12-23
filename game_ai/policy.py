"""Pure policies. An Option is a capability produced by a trusted game adapter."""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
from typing import Mapping, Sequence


@dataclass(frozen=True)
class Actor:
    world: str
    id: str
    role: str  # companion, player, merchant, npc, object
    revision: int  # increase on every decision-relevant change
    owner: str = ""
    hp: float = 1  # normalized, 0 means incapacitated
    danger: bool = False
    distance: float = 0  # distance to owner in configured units
    party: str = ""
    guild: str = ""
    level: int = 1
    free_slots: int = 1
    coins: int = 0
    zone: str = ""
    goal: str = ""
    command: str = ""  # exact option ID
    issuer: str = ""
    preferences: Mapping[str, int] = field(default_factory=dict)
    blocked: bool = False


@dataclass(frozen=True)
class Option:
    id: str
    kind: str
    target: str = ""
    utility: int = 0  # tie breaker, bounded by policy
    cost: int = 0
    requires_level: int = 1
    requires_slot: bool = False
    permitted: bool = True
    ready_at: int = 0  # server time, seconds
    expires: int | None = None
    reserved_for: str = ""


@dataclass(frozen=True)
class Offer:
    world: str
    actor: str
    revision: int
    deadline: int
    choices: tuple[Option, ...]


# Each game exports ONLY actions actually legal in its current state.
# Lower-priority choices never displace an emergency or a verified owner command.
BASE = {
    "recover": 15,
    "retreat": 5,
    "follow": 25,
    "assist": 55,
    "buff": 52,
    "fight": 49,
    "summon": 46,
    "loot": 54,
    "farm": 40,
    "travel": 29,
    "move": 28,
    "interact": 32,
    "quest_accept": 48,
    "quest_step": 56,
    "quest_turnin": 67,
    "party_join": 34,
    "party_step": 65,
    "party_reward": 66,
    "raid": 58,
    "trade_buy": 35,
    "trade_sell": 36,
    "shop_open": 28,
    "shop_close": 30,
    "guild_join": 30,
    "guild_task": 39,
    "guild_recruit": 27,
    "friend": 26,
    "chat": 24,
    "rest": 17,
    "equip": 51,
    "upgrade": 38,
    "level_skill": 44,
    "advance": 62,
    "deposit": 21,
    "return_home": 23,
}
SOCIAL = {
    "guild_recruit",
    "guild_join",
    "friend",
    "shop_open",
    "shop_close",
    "trade_buy",
    "trade_sell",
    "party_join",
}
MARKET = {
    "shop_open",
    "shop_close",
    "trade_buy",
    "trade_sell",
    "deposit",
    "chat",
    "rest",
}


# Only explicitly configured, host-approved NPC actions. Ordinary callers keep the passive default.
NPC_ACTIONS = frozenset({"recover", "retreat", "chat", "rest", "move", "interact", "return_home"})


def candidates(
    actor: Actor,
    options: Sequence[Option],
    now: int,
    *,
    follow_distance: float = 8,
    critical_hp: float = 0.25,
    allow_npc: bool = False,
    extra: Mapping[str, bool] | None = None,
) -> tuple[Option, ...]:
    """extra: the game's own kinds of action, and whether each may be used in an emergency."""
    extra = extra or {}
    if not 0 < critical_hp <= 1 or follow_distance < 0:
        raise ValueError("invalid limits")  # checked first so bad settings fail at once
    if (
        actor.blocked
        or (actor.role not in {"companion", "player", "merchant"} and not (allow_npc and actor.role == "npc"))
        or not 0 < actor.hp <= 1
    ):
        return ()
    if actor.role == "companion" and not actor.owner:
        return ()
    seen, ranks = set(), []
    for op in options:
        if not op.id or op.id in seen:
            raise ValueError("empty or duplicate capability")
        seen.add(op.id)
        if op.kind not in BASE and op.kind not in extra or not op.permitted or op.ready_at > now:
            continue
        if op.expires is not None and op.expires <= now:
            continue
        if op.cost < 0 or op.cost > actor.coins or actor.level < op.requires_level:
            continue
        if op.requires_slot and actor.free_slots <= 0:
            continue
        if op.reserved_for and op.reserved_for != actor.id:
            continue
        k = op.kind
        if actor.role == "npc" and k not in NPC_ACTIONS and k not in extra:
            continue
        if actor.role == "merchant" and k not in MARKET and k not in extra:
            continue
        if k in {"follow", "assist"} and actor.role != "companion":
            continue
        if actor.role == "companion" and k in SOCIAL:
            continue
        if k in {"party_step", "party_reward", "raid"} and not actor.party:
            continue
        if k in {"guild_task", "guild_recruit"} and not actor.guild:
            continue
        if (k == "party_join" and actor.party) or (k == "guild_join" and actor.guild):
            continue
        urgent = actor.hp <= critical_hp or actor.danger
        if urgent and k not in {"recover", "retreat"} and not extra.get(k):
            continue
        if k == "follow" and op.target != actor.owner:
            continue
        tier = 0
        if urgent:
            tier = (
                5 if extra.get(k) or k == ("recover" if actor.hp <= critical_hp else "retreat") else 4
            )
        elif (
            actor.role == "companion"
            and actor.issuer == actor.owner
            and actor.command == op.id
        ):
            tier = 3
        elif k == "follow" and actor.distance > follow_distance:
            tier = 2
        elif actor.goal and (actor.goal == k or actor.goal == op.id):
            tier = 1
        bonus = op.utility + actor.preferences.get(k, 0)
        score = BASE.get(k, 30) + max(-20, min(20, bonus))
        if actor.free_slots == 0 and k in {"deposit", "trade_sell"}:
            score += 60
        ranks.append((tier, score, op))
    ranks.sort(key=lambda x: (-x[0], -x[1], x[2].id))
    # Always isolate mandatory actions, even when the optional chooser is enabled.
    return tuple(o for tier, score, o in ranks if tier == ranks[0][0])


def route(
    graph: Mapping[str, Sequence[str]], start: str, goal: str, closed=()
) -> tuple[str, ...] | None:
    """Shortest permitted path, excluding start. () when already there, None when unreachable."""
    blocked = set(closed)
    queue, prev = deque([start]), {start: None}
    while queue:
        here = queue.popleft()
        if here == goal:
            result = []
            while here != start:
                result.append(here)
                here = prev[here]
            return tuple(reversed(result))
        for dst in graph.get(here, ()):
            if dst not in blocked and dst not in prev:
                prev[dst] = here
                queue.append(dst)
    return None


def population(capacity: Mapping[str, int], humans: Mapping[str, int], pool: int):
    """Water-fill least occupied zones. The host owns bot IDs and despawn safety."""
    if pool < 0 or any(n < 0 for n in (*capacity.values(), *humans.values())):
        raise ValueError("negative population")
    slots = {z: max(0, cap - humans.get(z, 0)) for z, cap in capacity.items()}
    out = dict.fromkeys(slots, 0)
    for _ in range(min(pool, sum(slots.values()))):
        zone = min(
            (z for z in slots if out[z] < slots[z]),
            key=lambda z: (out[z] + humans.get(z, 0), z),
        )
        out[zone] += 1
    return out
