"""Pure game-neutral subsystems. Feed only server-approved, in-scope data."""

from collections import Counter, deque
from dataclasses import dataclass

from .policy import Option, route


@dataclass(frozen=True)
class Objective:
    id: str
    zone: str
    required: int
    progress: int = 0
    started: bool = True
    claimed: bool = False
    prerequisites: tuple[str, ...] = ()
    level: int = 1
    farming: bool = False


def objectives(actor, quests, completed, graph, closed=()):
    for q in quests:
        if (
            q.claimed
            or q.id in completed
            or q.level > actor.level
            or not set(q.prerequisites) <= set(completed)
        ):
            continue
        if q.required < 0 or q.progress < 0:
            raise ValueError("negative quest counter")
        if actor.zone != q.zone:
            path = route(graph, actor.zone, q.zone, closed)
            if path:
                yield Option("route/" + q.id, "travel", path[0], max(0, 10 - len(path)))
            continue
        if not q.started:
            kind = "quest_accept"
        elif q.progress >= q.required:
            kind = "quest_turnin"
        else:
            kind = "farm" if q.farming else "quest_step"
        yield Option("task/" + q.id, kind, q.id, requires_level=q.level)


def loadout(items, level, budget):
    """Best affordable improvement per slot. Host rechecks cost after each step."""
    best = {}
    for item in items:
        if (
            item["level"] > level
            or not 0 <= item["cost"] <= budget
            or item["gain"] <= 0
        ):
            continue
        slot = item["slot"]
        if slot not in best or item["gain"] > best[slot]["gain"]:
            best[slot] = item
    return [
        Option("equip/" + i["id"], "equip", i["id"], i["gain"], i["cost"])
        for i in best.values()
    ]


def build(level, learned, steps):
    for minimum, kind, key in steps:
        if kind not in {"level_skill", "advance", "upgrade"}:
            raise ValueError("invalid build step")
        if key not in learned:
            return (
                None
                if level < minimum
                else Option("build/" + key, kind, key, requires_level=minimum)
            )
    return None


def encounter(actor, targets, heals, abilities):
    """Adapter provides legal targets, normalized threat and usable ability estimates.
    Repeated heals, targets or ability keys are used once, so the plan never sees duplicate IDs."""
    seen = set()
    if actor.hp < 0.65:
        for heal in heals:
            if heal not in seen:
                seen.add(heal)
                yield Option("heal/" + heal, "recover", actor.id)
    for target, threat, distance in targets:
        for key, kind, reach, priority, ready_at in abilities:
            if kind not in {"fight", "summon", "buff", "assist"}:
                raise ValueError("invalid ability")
            if ("use", key, target) in seen:
                continue
            if 0 <= distance <= reach:
                seen.add(("use", key, target))
                yield Option(
                    "use/" + key + "/" + target,
                    kind,
                    target,
                    min(20, threat + priority),
                    ready_at=ready_at,
                )


def party_stage(members, required_roles, assignments, completed):
    """Map required roles to distinct available members, then issue each next task."""
    grouped = {}
    for who, role in sorted(members.items()):
        grouped.setdefault(role, deque()).append(who)
    selected = []
    for role in required_roles:
        if not grouped.get(role):
            return {}
        selected.append(grouped[role].popleft())
    if not selected:
        return {}
    remaining = [task for task in assignments if task not in completed]
    return {
        who: Option("party/" + task, "party_step", task, reserved_for=who)
        for who, task in zip(selected, remaining)
    }


def market(stock, desired, orders, budget):
    """Never invent prices. An order is (id, item, side for bot, price, expiry)."""
    for key, item, side, price, expires in orders:
        if price <= 0 or item not in desired:
            continue
        count = stock.get(item, 0)
        if side == "buy" and count < desired[item] and price <= budget:
            yield Option(
                "buy/" + key,
                "trade_buy",
                item,
                cost=price,
                requires_slot=True,
                expires=expires,
            )
        elif side == "sell" and count > desired[item]:
            yield Option("sell/" + key, "trade_sell", item, expires=expires)


def social(actor, hour, windows, invitations, contributions, cap):
    """Local game hour. A window may wrap midnight. Invitations are pre-authorized."""
    if not 0 <= hour < 24:
        raise ValueError("invalid hour")
    if not any(a <= hour < b if a <= b else hour >= a or hour < b for a, b in windows):
        return
    for kind, who in invitations:
        if kind in {"friend", "party_join", "guild_join", "guild_recruit"}:
            yield Option(kind + "/" + who, kind, who)
    if actor.guild and contributions < cap:
        yield Option("guild/" + actor.guild, "guild_task", actor.guild)


class Audit:
    """Bounded operational counters, no chat or user identifiers."""

    def __init__(self, limit=256):
        self.events = deque(maxlen=limit)

    def record(self, outcome):
        if outcome not in {
            "accepted",
            "stale",
            "invalid",
            "timeout",
            "fallback",
            "offline",
            "review",
        }:
            raise ValueError("unknown outcome")
        self.events.append(outcome)

    def summary(self):
        return dict(Counter(self.events))
