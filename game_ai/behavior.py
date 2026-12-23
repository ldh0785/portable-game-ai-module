"""Opt-in behavior profiles for Studio. Select only options supplied by a trusted host."""
import re
from dataclasses import dataclass
from typing import Mapping

from .policy import Actor, BASE, MARKET, NPC_ACTIONS, SOCIAL, Option, candidates
from .speech import clean

ACTIONS = {
    "recover": "회복", "retreat": "도주", "follow": "주인 추적", "assist": "전투 지원",
    "buff": "강화", "fight": "공격", "loot": "전리품 줍기", "farm": "채집",
    "move": "이동", "travel": "지역 이동", "return_home": "귀환", "interact": "상호작용",
    "chat": "말 걸기", "rest": "대기", "shop_open": "상점 열기", "shop_close": "상점 닫기",
    "trade_buy": "구매", "trade_sell": "판매", "deposit": "보관",
    "quest_accept": "퀘스트 수락", "quest_step": "퀘스트 진행", "quest_turnin": "퀘스트 완료 요청",
}
ROLES = {
    "npc": NPC_ACTIONS, "merchant": MARKET,
    "companion": set(ACTIONS) - SOCIAL,
    "player": set(ACTIONS) - {"follow", "assist"},
}
# Public schema used by the condition editor and the simulator.
NUMBERS = {
    "hp": ("체력", 100, "%"), "distance": ("주인과 거리", 1000, "칸"),
    "near": ("플레이어 거리", 1000, "칸"), "level": ("레벨", 9999, ""),
    "coins": ("보유 금액", 1000000000, ""), "free_slots": ("빈 가방 칸", 9999, "칸"),
}
FLAGS = {"danger": "위험 감지", "enemy": "적 발견", "shop": "상점 영업 중"}
COMPARE = {"le": lambda a, b: a <= b, "ge": lambda a, b: a >= b, "eq": lambda a, b: a == b,
           "lt": lambda a, b: a < b, "gt": lambda a, b: a > b}


_ID = re.compile(r"[A-Za-z][A-Za-z0-9_]{0,31}")
_TAKEN = {*BASE, *ACTIONS, *NUMBERS, *FLAGS, "blocked", "constructor", "prototype", "toString", "valueOf", "hasOwnProperty"}


def check_game(game):
    """What only this game has, in the "game" part of a project:

    {"actions": {"shield": {"name": "raise shields", "urgent": true}},      urgent: allowed in an emergency too
     "numbers": {"fuel": {"name": "fuel", "max": 100, "unit": "%"}}, "flags": {"docked": "docked at a station"}}
    """
    _need(isinstance(game, dict) and set(game) <= {"actions", "numbers", "flags"}, "게임 고유 항목을 확인하세요.")
    seen = set()
    for part in ("actions", "numbers", "flags"):
        rows = game.get(part, {})
        _need(isinstance(rows, dict) and len(rows) <= 50, "게임 고유 항목은 종류마다 최대 50개입니다.")
        for key, row in rows.items():
            _need(isinstance(key, str) and _ID.fullmatch(key), "ID는 영문으로 시작하는 영문·숫자·밑줄 32자 이내입니다.")
            _need(key not in _TAKEN and key not in seen, f"이미 쓰고 있는 ID입니다: {key}")
            seen.add(key)
            if part == "flags":
                row = dict(name=row)
            _need(isinstance(row, dict) and set(row) == {"actions": {"name", "urgent"}, "numbers": {"name", "max", "unit"},
                                                         "flags": {"name"}}[part], "게임 고유 항목을 확인하세요.")
            _need(clean(row["name"], 40), "이름은 1~40자입니다.")
            _need(type(row.get("urgent", False)) is bool and _number(row.get("max", 1), 10**9, 1)
                  and (row.get("unit", "") == "" or clean(row["unit"], 8)), "최댓값과 단위를 확인하세요.")
    return game


def schema(game=None):
    game = check_game(game or {})
    own = {k: v["name"] for k, v in game.get("actions", {}).items()}
    return dict(actions={**ACTIONS, **own}, roles={k: [*(a for a in ACTIONS if a in v), *own] for k, v in ROLES.items()},
                numbers={**NUMBERS, **{k: (v["name"], v["max"], v["unit"]) for k, v in game.get("numbers", {}).items()}},
                flags={**FLAGS, **game.get("flags", {})})


def _need(ok, message="행동 설정 형식을 확인하세요."):
    if not ok:
        raise ValueError(message)


def _number(x, maximum, minimum=0):
    return type(x) is int and minimum <= x <= maximum


def validate_profile(profile, game=None):
    known = schema(game)
    _need(isinstance(profile, dict) and set(profile) == {"role", "critical", "follow", "rules"})
    role = profile["role"]
    _need(isinstance(role, str) and role in ROLES, "행동 역할을 확인하세요.")
    _need(_number(profile["critical"], 100, 1) and _number(profile["follow"], 1000), "위기 체력과 추적 거리를 확인하세요.")
    rules = profile["rules"]
    _need(isinstance(rules, list) and len(rules) <= 50, "행동 규칙은 최대 50개입니다.")
    seen = set()
    for r in rules:
        _need(isinstance(r, dict) and set(r) == {"id", "name", "kind", "enabled", "cooldown", "logic", "when"})
        _need(clean(r["id"], 48) and r["id"] not in seen and clean(r["name"], 40), "규칙 ID 또는 이름을 확인하세요.")
        seen.add(r["id"])
        _need(isinstance(r["kind"], str) and r["kind"] in known["roles"][role], "역할에서 지원하지 않는 행동입니다.")
        _need(type(r["enabled"]) is bool and _number(r["cooldown"], 86400), "재사용 시간은 0~86400초입니다.")
        _need(r["logic"] in ("all", "any") and isinstance(r["when"], list) and len(r["when"]) <= 8)
        for c in r["when"]:
            _need(isinstance(c, dict) and set(c) == {"key", "op", "value"})
            key, op, value = c["key"], c["op"], c["value"]
            _need(isinstance(key, str) and isinstance(op, str))
            if key in known["numbers"]:
                _need(op in COMPARE and _number(value, known["numbers"][key][1]), "조건의 비교 값이 범위를 벗어났습니다.")
            else:
                _need(key in known["flags"] and op == "eq" and type(value) is bool, "조건 항목을 확인하세요.")


@dataclass(frozen=True)
class Decision:
    choice: Option | None
    rule: str | None
    trace: list
    reason: str


def choose(profile, actor: Actor, options, now: int, *, signals=None, last_used=None, routines=(), game=None):
    """Rank by engine tier, rule order, then engine score. Never execute or grant an action.

    last_used maps rule IDs to the time of the last confirmed execution for this actor.
    routines names rules or actions the player told the NPC to keep in mind: they come before the first rule without
    conditions ("nothing to do: rest"), and still after every rule that waits for something to happen.
    signals holds what the game observes: near, enemy, shop, and the numbers and flags of game (check_game).
    Missing signals do not match.
    """
    validate_profile(profile, game)
    own = game or {}
    numbers, flags = ("near", *own.get("numbers", ())), ("enemy", "shop", *own.get("flags", ()))
    _need(actor.role == profile["role"], "게임의 역할과 행동 설정이 다릅니다.")
    if routines:
        rules = profile["rules"]
        kept = {r["id"] for r in rules if r["id"] in routines or r["kind"] in routines}
        idle = next((i for i, r in enumerate(rules) if r["enabled"] and not r["when"] and r["id"] not in kept), len(rules))
        late = [r for r in rules[idle:] if r["id"] in kept]
        profile = dict(profile, rules=[*rules[:idle], *late, *(r for r in rules[idle:] if r["id"] not in kept)])
    signals = signals or {}
    last_used = last_used or {}
    values = {k: getattr(actor, k) for k in ("distance", "coins", "level", "free_slots", "danger")}
    values["hp"] = round(actor.hp * 100, 8)
    for k in (*numbers, *flags):
        if k in signals:
            value = signals[k]
            _need((type(value) in (float, int) and 0 <= value < float("inf")) if k in numbers
                  else type(value) is bool, "관측값을 확인하세요.")
            values[k] = value
    by_kind = {}
    for option in options:
        by_kind.setdefault(option.kind, []).append(option)
    # An order from the owner does not wait for the conditions of its rule, only for a rule that allows it.
    told = next((o.kind for o in options if actor.command == o.id), "") if (
        actor.role == "companion" and actor.command and actor.owner and actor.issuer == actor.owner) else ""
    trace, active = [], {}
    for rule in profile["rules"]:
        kind = rule["kind"]
        checks = [c["key"] in values and COMPARE[c["op"]](values[c["key"]], c["value"]) for c in rule["when"]]
        matches = not checks or (all(checks) if rule["logic"] == "all" else any(checks))
        last = last_used.get(rule["id"])
        remaining = 0 if last is None else max(0, last + rule["cooldown"] - now)
        if not rule["enabled"]:
            state = "off"
        elif not matches and kind != told:
            state = "miss"
        elif remaining:
            state = "cooldown"
        elif kind not in by_kind:
            state = "unsupported"
        else:
            state = "candidate"
            active[kind] = by_kind[kind]
        trace.append(dict(id=rule["id"], state=state, checks=checks, remaining=remaining))

    critical = profile["critical"] / 100
    def legal(items):
        return candidates(actor, items, now, critical_hp=critical, follow_distance=profile["follow"], allow_npc=True,
                          extra={k: v["urgent"] for k, v in own.get("actions", {}).items()})

    ranked = legal([o for group in active.values() for o in group])
    selected = None
    winner = None
    for row, rule in zip(trace, profile["rules"]):
        if row["state"] != "candidate":
            continue
        kind = rule["kind"]
        option = next((o for o in ranked if o.kind == kind), None)
        if option is None:
            row["state"] = "tier" if legal(active[kind]) else "denied"
        elif selected is None:
            selected, winner = option, row["id"]
            row["state"] = "chosen"
        else:
            row["state"] = "lower"

    if actor.blocked or not 0 < actor.hp <= 1:
        reason = "blocked"
    elif actor.role == "companion" and not actor.owner:
        reason = "owner"
    elif actor.hp <= critical or actor.danger:
        reason = "emergency" if selected else "unsafe"
    elif not selected:
        reason = "empty"
    elif actor.role == "companion" and actor.command == selected.id and actor.issuer == actor.owner:
        reason = "command"
    elif selected.kind == "follow" and actor.distance > profile["follow"]:
        reason = "follow"
    elif actor.goal and actor.goal in (selected.kind, selected.id):
        reason = "goal"
    elif winner in routines or selected.kind in routines:
        reason = "routine"
    else:
        reason = "order"
    return Decision(selected, winner, trace, reason)


def simulate(profile, state, supported, elapsed, last_used, game=None):
    """One deterministic decision on synthetic options, independent of any running game."""
    validate_profile(profile, game)
    known = schema(game)
    _need(isinstance(state, dict) and {*NUMBERS, *FLAGS, "blocked"} <= set(state) <= {*known["numbers"], *known["flags"], "blocked"})
    for key in state:  # the game's own values may be left out
        if key in known["numbers"]:
            _need(_number(state[key], known["numbers"][key][1]), "시험 수치를 확인하세요.")
        else:
            _need(type(state[key]) is bool)
    _need(isinstance(supported, list) and all(isinstance(k, str) and k in known["actions"] for k in supported))
    _need(_number(elapsed, 10**9) and isinstance(last_used, Mapping)
          and all(_number(t, elapsed) for t in last_used.values()), "시험 시간을 확인하세요.")
    role = profile["role"]
    actor = Actor("studio", "test", role, 0, owner="owner" if role == "companion" else "",
                  hp=state["hp"] / 100, **{k: state[k] for k in
                  ("level", "coins", "free_slots", "distance", "danger", "blocked")})
    options = [Option(k, k, target=actor.owner if k == "follow" else "") for k in sorted(set(supported))]
    d = choose(profile, actor, options, elapsed, signals=state, last_used=last_used, game=game)
    return dict(action=d.choice.kind if d.choice else None, rule=d.rule, reason=d.reason, trace=d.trace)

