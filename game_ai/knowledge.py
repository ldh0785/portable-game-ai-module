"""Studio knowledge sources and response policies. No external dependencies."""
import csv
import io
import json
import re
import sqlite3
import unicodedata
import xml.etree.ElementTree as ET
from contextlib import closing
from pathlib import Path

from .speech import clean
from . import market

KINDS = {"price": "가격", "stock": "재고·판매처", "place": "위치·길", "quest": "퀘스트",
         "lore": "세계관", "other": "기타"}
MODES = ("free", "reference", "limited", "strict")
SOURCES = ("project", "sqlite", "live")
MAX_ROWS = 1500
MAX_IMPORT = 256 * 1024
PATTERNS = {
    "price": r"가격|얼마(?!나)|비용|시세|판매가|구매가|금액|몇\s*(?:골드|원|닢)|가격표|(?:숙박|입장|이용|수리|치료|통행|식사|참가|수업|배|차)비(?![가-힣]{2})|금화|골드|시가|값|싸요|비싸|\b(?:costs?|price|prices|how much|worth|gold)\b",
    "stock": r"재고|수량|몇\s*개\s*남|얼마나\s*남|판매\s*여부|판매하|판매\s*중|판매자|누가\s*팔|남은|어디서\s*사|파나요|판매처|팔아|남았|품절|\b(?:stock|sell|sells|buy|available|left)\b",
    "quest": r"퀘스트|임무|의뢰|보상|심부름|\b(?:quests?|rewards?|mission|task)\b",
    "place": r"어디|위치|가려면|가는\s*길|어딨|어딜|방향|\b(?:where|way|location|directions|route)\b",
    "lore": r"역사|전설|세계관|유래|이야기|\b(?:history|legend|story|lore)\b",
}


def classify(text):
    # "얼마나" describes degree or quantity, not necessarily a price.
    # Keep explicit price and cost questions ahead of generic quantity words.
    if not re.search(r"가격|비용|구매가|판매가|시세|값|\b(?:price|costs?)\b", text, re.I):
        if re.search(r"재고|수량|몇\s*개\s*남|\bhow much (?:stock|inventory)\b", text, re.I):
            return "stock"
        if re.search(r"보상|\brewards?\b", text, re.I):
            return "quest"
    return next((k for k, pattern in PATTERNS.items() if re.search(pattern, text, re.I)), "other")


def key(text):
    # Preserve numbers, signs and word boundaries. Never equate "1" with "10".
    return " ".join(unicodedata.normalize("NFC", text).casefold().split()).rstrip("?!？。！").strip()


def _check(condition, msg):
    if not condition:
        raise ValueError(msg)


def check_rows(rows, ids=None):
    _check(isinstance(rows, list) and len(rows) <= MAX_ROWS, f"지식은 최대 {MAX_ROWS}개입니다.")
    seen = {}
    for i, row in enumerate(rows, 1):
        prefix = f"지식 {i}행 · "
        _check(isinstance(row, dict) and set(row) == {"kind", "scope", "question", "answer"}, prefix + "열 이름을 확인하세요.")
        _check(isinstance(row["kind"], str) and row["kind"] in KINDS, prefix + "분류가 올바르지 않습니다.")
        scope = row["scope"]
        _check(clean(scope, 48) and (scope == "*" or ids is None or scope in ids), prefix + "존재하지 않는 NPC입니다.")
        _check(clean(row["question"], 120) and key(row["question"]), prefix + "질문은 한 줄 1~120자입니다. # < > 제외")
        _check(clean(row["answer"]), prefix + "답변은 한 줄 1~160자입니다. # < > 제외")
        token = scope, key(row["question"])
        if token in seen:
            raise ValueError(prefix + f"{seen[token]}행과 대상과 질문이 같습니다. 하나만 남겨 주세요.")
        seen[token] = i
    return rows


def validate_knowledge(doc, ids):
    _check(isinstance(doc, dict) and set(doc) in ({"rows", "policies"}, {"rows", "policies", "products"}), "지식 설정을 확인하세요.")
    check_rows(doc["rows"], ids)
    market.validate_products(doc.get("products", []), ids)
    policies = doc["policies"]
    _check(isinstance(policies, dict), "정책 형식이 잘못되었습니다.")
    for scope, mapping in policies.items():
        _check((scope == "*" or scope in ids) and isinstance(mapping, dict), "정책 대상 NPC를 확인하세요.")
        for kind, rule in mapping.items():
            _check(kind in KINDS and isinstance(rule, dict) and set(rule) == {"mode", "source"}
                   and rule["mode"] in MODES and rule["source"] in SOURCES, "분류 또는 신뢰 정책을 확인하세요.")


def parse_rows(content, fmt, default_scope="*", default_kind="auto"):
    """Only parse data, never resolve filenames or external XML resources."""
    _check(isinstance(content, str) and len(content.encode()) <= MAX_IMPORT, "UTF-8 기준 256KB 이하 파일을 선택하세요.")
    content = content.lstrip("\ufeff")
    try:
        if fmt == "csv":
            reader = csv.DictReader(io.StringIO(content, newline=""), strict=True)
            fields = reader.fieldnames or []
            _check(len(set(fields)) == len(fields), "CSV에 같은 열 이름이 반복됩니다.")
            rows = list(reader)
        elif fmt == "json":
            rows = json.loads(content)
            if isinstance(rows, dict) and rows.get("format") == "game-ai-facts/1":
                tables = rows.get("speakers")
                _check(isinstance(tables, dict) and all(isinstance(t, dict) for t in tables.values()),
                       "facts.json의 speakers 항목을 확인하세요.")
                rows = [dict(scope=s, question=q, answer=a) for s, t in tables.items() for q, a in t.items()]
        elif fmt == "xml":
            _check("<!" not in content and "\x00" not in content, "XML 선언문 중 DTD·엔티티·주석은 지원하지 않습니다.")
            root = ET.fromstring(content)
            _check(root.tag == "facts" and all(node.tag == "fact" and not len(node) for node in root),
                   "XML은 facts 아래에 fact 요소를 넣으세요.")
            rows = [node.attrib for node in root]
        else:
            raise ValueError("CSV, JSON, XML 파일을 선택하세요.")
    except (csv.Error, ET.ParseError, json.JSONDecodeError) as exc:
        raise ValueError("파일 문법을 확인하세요. " + str(exc)[:100]) from exc
    _check(isinstance(rows, list) and 0 < len(rows) <= MAX_ROWS, f"1~{MAX_ROWS}행의 지식이 필요합니다.")
    for i, row in enumerate(rows, 1):
        _check(isinstance(row, dict) and isinstance(row.get("question"), str), f"{i}행 · question 열이 필요합니다.")
        row["scope"] = row.get("scope") or default_scope
        row["kind"] = row.get("kind") or (classify(row["question"]) if default_kind == "auto" else default_kind)
    return check_rows(rows)


def external_rows(source, path):
    """Read an explicitly configured local snapshot or a fixed read-only table."""
    if not path:
        raise ValueError("연결 설정 없음")
    path = Path(path).resolve(strict=True)
    if source == "live":
        with path.open("rb") as f:
            data = f.read(MAX_IMPORT + 1)
        _check(len(data) <= MAX_IMPORT, "파일 용량 초과")
        return parse_rows(data.decode("utf-8-sig"), "json")
    _check(source == "sqlite", "지원하지 않는 연결")
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True, timeout=1)) as db:
        db.execute("PRAGMA query_only=ON")
        db.execute("PRAGMA trusted_schema=OFF")
        db.row_factory = sqlite3.Row
        rows = db.execute("SELECT kind,scope,question,answer FROM facts LIMIT ?", (MAX_ROWS + 1,))
        return check_rows([dict(r) for r in rows])


def _visible(rows, npc):
    out = {}
    for scope in ("*", npc):
        for r in rows:
            if r["scope"] == scope:
                out[key(r["question"])] = r
    return out


def _related(rows, question, kind):
    def tokens(text):
        text = text.casefold()
        if kind in PATTERNS:
            text = re.sub(PATTERNS[kind], " ", text)
        words = re.findall(r"[^\W_]+", text)
        return {re.sub(r"(?<=[가-힣])(?:은|는|이|가|을|를|의|에서)$", "", w)
                for w in words if len(w) > 1 and w not in
                {"the", "is", "of", "to", "for", "do", "it", "are", "알려줘", "알려주세요", "예요", "나요"}}
    terms = tokens(question)
    matches = [(len(terms & tokens(r["question"])), i, r) for i, r in enumerate(rows) if r["kind"] == kind]
    matches.sort(key=lambda x: (-x[0], x[1]))
    return [r for score, _, r in matches if score][:3]


def decide(doc, npc, question, sources=None, category=None, level=None, language="ko", *,
           item_id=None, stock_intent=None):
    """Resolve a validated knowledge document. The host can supply a trusted category."""
    _check(stock_intent in (None, "count", "seller"), "재고 조회 유형을 확인하세요.")
    _check(level is None or market.number(level, 1, 9999), "레벨은 1~9999 정수입니다.")
    visible = _visible(doc["rows"], npc)
    token = key(question)
    exact = visible.get(token)
    kind = category or (exact["kind"] if exact else classify(question))
    if not category and not exact and kind == "other":
        for item in doc.get("products", []):
            if item["scope"] in ("*", npc) and item.get("currency") and re.search(
                    r"(?:몇|\d)\s*" + re.escape(item["currency"]), question, re.I):
                kind = "price"
                break
    _check(isinstance(kind, str) and kind in KINDS, "질문 분류를 확인하세요.")
    if kind in ("price", "stock"):
        answer = market.resolve(doc.get("products", []), npc, question, kind, level, sources,
                                language, item_id, stock_intent)
        if answer:
            return answer
    policies = doc["policies"]
    own = policies.get(npc, {})
    policy = own.get(kind, policies.get("*", {}).get(kind, {"mode": "free", "source": "project"}))
    mode, source = policy["mode"], policy["source"]
    info = dict(kind=kind, mode=mode, source=source, scope=npc if kind in own else "*",
                route="generate", evidence=[], reason="free")
    realtime = kind == "stock" and market.intent(question) == "count" and re.search(
        r"현재|실시간|지금|남[았아은]|품절|몇\s*개|\b(?:now|current|live|left)\b", question, re.I)
    if mode == "free":
        return dict(info, route="fallback", reason="no_inventory") if realtime else info
    if source != "project":
        try:
            visible = _visible(external_rows(source, (sources or {}).get(source)), npc)
        except (OSError, ValueError, sqlite3.Error, RecursionError):
            return dict(info, route="fallback", reason="unavailable")
    exact = visible.get(token)
    if realtime:
        # Keep the registered reference available for inspection, never send it to the model.
        reference = [r for r in visible.values() if r["kind"] == "stock"
                     and market.intent(r["question"]) == "count" and market.subject(r["question"])
                     and market.matching([market.subject(r["question"])], question)]
        return dict(info, route="fallback", reason="no_inventory", evidence=reference[:1])
    if exact and exact["kind"] == kind:
        return dict(info, route="fact", reason="exact", evidence=[exact])
    if mode == "strict":
        return dict(info, route="fallback", reason="missing")
    if kind in ("price", "stock"):
        indexed = [(market.subject(r["question"]),r) for r in visible.values() if r["kind"] == kind]
        names = {name for name,_ in indexed if name}
        hits = market.matching(names, question)
        if len(hits) > 1:
            return dict(info, route="fallback", reason="ambiguous")
        matches = [r for name,r in indexed if name in hits and
                   (kind != "stock" or market.intent(r["question"]) == market.intent(question))][:3]
        if not matches and (kind == "stock" and market.intent(question) == "count"):
            return dict(info, route="fallback", reason="no_inventory")
        if not matches and (any(n in market.norm(question) for n in names) or _related(visible.values(), question, kind)):
            return dict(info, route="fallback", reason="item_mismatch")
    else:
        matches = _related(visible.values(), question, kind)
    if not matches and mode == "limited":
        return dict(info, route="fallback", reason="missing")
    return dict(info, evidence=matches, reason="related" if matches else "no_match")

