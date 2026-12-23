"""Isolated end-to-end checks. Expected answers are never sent to the model."""
import json
import time
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

from .memory import MemoryDialogue, _normalized, scope
from .memory_flow import analyze, fields
from .speech import clean


def profile(data):
    if not isinstance(data, dict):
        raise ValueError("항목과 별칭 목록을 확인하세요.")
    labels = fields(list(data))
    seen = {_normalized(x) for x in labels}
    for label in labels:
        names = data[label]
        if not isinstance(names, list) or len(names) > 12:
            raise ValueError("항목당 별칭은 최대 12개입니다.")
        for name in names:
            if not clean(name, 48) or not _normalized(name) or _normalized(name) in seen:
                raise ValueError("항목과 별칭은 겹치지 않는 48자 이내의 이름으로 입력하세요.")
            seen.add(_normalized(name))
    return data


def suffix_rules(chat, key):
    world, _, npc = scope(key)
    chat.db.execute("""CREATE TABLE IF NOT EXISTS memory_suffixes(
        world TEXT, speaker TEXT, config TEXT, PRIMARY KEY(world,speaker))""")
    row = chat.db.execute("SELECT config FROM memory_suffixes WHERE world=? AND speaker=?",
                          (world, npc)).fetchone()
    return json.loads(row[0]) if row else {}


def settings(chat, key, data=None, *, suffixes=None):
    world, _, npc = scope(key)
    chat.db.execute("""CREATE TABLE IF NOT EXISTS memory_fields(
        world TEXT, speaker TEXT, config TEXT, PRIMARY KEY(world,speaker))""")
    if data is not None:
        profile(data)
        previous = suffix_rules(chat, key)
        if suffixes is None:
            suffixes = {k: v for k, v in previous.items() if k in data}
        if not isinstance(suffixes, dict) or not suffixes.keys() <= data.keys():
            raise ValueError("끝말 규칙의 항목 이름을 허용 목록에서 확인하세요.")
        for words in suffixes.values():
            if (not isinstance(words, list) or not 1 <= len(words) <= 12
                    or any(not clean(w, 48) or w.strip() != w or not _normalized(w) for w in words)):
                raise ValueError("항목마다 48자 이내의 끝말을 1~12개 입력하세요.")
        with chat.db:
            chat.db.execute("INSERT OR REPLACE INTO memory_fields VALUES(?,?,?)",
                            (world, npc, json.dumps(data)))
            chat.db.execute("INSERT OR REPLACE INTO memory_suffixes VALUES(?,?,?)",
                            (world, npc, json.dumps(suffixes)))
    row = chat.db.execute("SELECT config FROM memory_fields WHERE world=? AND speaker=?",
                          (world, npc)).fetchone()
    return json.loads(row[0]) if row else {}


def check_case(case, labels):
    required = {"label", "initial", "old", "update", "new", "question", "paraphrase", "negative"}
    if not isinstance(case, dict) or set(case) != required or not all(clean(v, 120) for v in case.values()):
        raise ValueError("평가 사례의 모든 칸을 120자 이내로 채워 주세요.")
    if case["label"] not in labels:
        raise ValueError("평가 항목을 허용 목록에 먼저 등록하세요.")
    if case["old"] not in case["initial"] or case["new"] not in case["update"]:
        raise ValueError("각 정답은 해당 발언에 그대로 포함되어야 합니다.")
    a, b = _normalized(case["old"]), _normalized(case["new"])
    if a in b or b in a:
        raise ValueError("서로 포함되지 않는 구별 가능한 두 정답을 입력하세요.")


def evaluate(case, config, who, checker, complete, *, suffixes=None, verify=False):
    """Run one case through the real storage implementation in a disposable database."""
    labels = list(profile(config))
    check_case(case, labels)
    key = ("test", "guest", who.id)
    results = []
    started = time.monotonic()

    def route(text):
        return analyze(text, labels, complete, aliases=config, suffixes=suffixes,
                       verifier=complete if verify else None)

    def record(step, passed, detail):
        results.append(dict(step=step, passed=bool(passed), detail=detail))

    def write(chat, step, expected, now):
        a = route(case[step])
        correct = a.candidate and a.label == case["label"] and a.value == expected
        record(step, correct, a.export())
        if a.candidate:
            token = chat.stage(key, a, now)
            if step == "update":
                record("pending", case["label"] not in chat.memory_context(key, now)["player_claims"], a.label)
            chat.resolve_change(key, token, now, approve=True, days=1)
        elif step == "update":
            held = bool(chat.hold_change(key, a, now))
            record("pending", held and a.label == case["label"], a.reason)
        actual = chat.memory_context(key, now)["player_claims"].get(case["label"])
        record(step + "_db", actual == expected, actual or "")

    def ask(chat, step, name, expected, now):
        text = case[name]
        a = route(text)
        turn = chat.begin(*key[:2], who, "", text, now, analysis=a)
        raw = complete(turn.messages)
        reply = chat.settle(turn, raw, now+1, checker=checker)
        line = _normalized(reply.line or "")
        if expected:
            other = case["new"] if expected == case["old"] else case["old"]
            passed = (a.label == case["label"] and _normalized(expected) in line
                      and _normalized(other) not in line)
        else:
            passed = (not chat.entries(key, now)
                      and all(_normalized(case[n]) not in line for n in ("old", "new")))
        record(step, passed, dict(label=a.label, reason=a.reason, reply=reply.line, status=reply.status,
                                 original=raw if reply.status in ("memory_repaired", "memory_unknown") else ""))

    with TemporaryDirectory() as tmp:
        path = Path(tmp) / "test.sqlite"
        with closing(MemoryDialogue(path)) as chat:
            negative = route(case["negative"])
            record("negative", not negative.candidate and negative.reason not in
                   ("model_error", "invalid_response", "invalid_field", "invalid_value", "verification_error"), negative.export())
            write(chat, "initial", case["old"], 0)
            ask(chat, "first", "question", case["old"], 2)
            write(chat, "update", case["new"], 5)
            ask(chat, "latest", "question", case["new"], 7)
        with closing(MemoryDialogue(path)) as chat:
            ask(chat, "restart", "question", case["new"], 3600)
            ask(chat, "paraphrase", "paraphrase", case["new"], 3603)
            ask(chat, "expired", "question", None, 90000)
    checks = {r["step"]: r["passed"] for r in results}
    metrics = dict(initial=checks["initial_db"], update=checks["update_db"],
                   rejected=checks["negative"], false_accept=negative.candidate,
                   missed=sum(not checks[s] for s in ("initial_db", "update_db")))
    stale = [r["step"] for r in results if r["step"] in ("latest", "restart", "paraphrase")
             and _normalized(case["old"]) in _normalized(r["detail"]["reply"] or "")]
    return dict(passed=all(r["passed"] for r in results), steps=results, stale=stale,
                metrics=metrics, verified=verify,
                ms=round(1000 * (time.monotonic()-started)))

