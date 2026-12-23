"""Read-only shop answers. Never infer level or live counts from a player's text."""
import json
import re
import time
import unicodedata
from pathlib import Path

from .speech import clean


def norm(value):
    return " ".join(unicodedata.normalize("NFC", value).casefold().split())


def number(value, minimum=0, maximum=10**9):
    return type(value) is int and minimum <= value <= maximum


def validate_products(rows, ids):
    if not isinstance(rows, list) or len(rows) > 500:
        raise ValueError("상품은 최대 500개입니다.")
    seen, codes = set(), set()
    for i, row in enumerate(rows, 1):
        if not isinstance(row, dict) or set(row) - {"currency", "unit", "code"} != {"name","scope","seller","base","step","tiers"}:
            raise ValueError("상품 열을 확인하세요.")
        name, scope = row["name"], row["scope"]
        if not (clean(name, 60) and clean(scope, 48) and (scope == "*" or scope in ids)
                and (row["seller"] == "" or clean(row["seller"], 48))):
            raise ValueError(f"상품 {i} · 이름, 판매처와 적용 대상을 확인하세요.")
        token = scope, norm(name)
        if token in seen:
            raise ValueError(f"상품 {i} · 같은 대상에 이름이 중복됩니다.")
        for field, limit in (("currency", 16), ("unit", 16), ("code", 64)):
            if field in row and not clean(row[field], limit):
                raise ValueError(f"상품 {i} · 화폐, 수량 단위, 게임 ID를 확인하세요.")
        code = scope, row.get("code", name)
        if code in codes:
            raise ValueError(f"상품 {i} · 게임 ID가 중복됩니다.")
        codes.add(code)
        seen.add(token)
        tiers = row["tiers"]
        if not (isinstance(tiers, list) and len(tiers) <= 32 and number(row["step"])
                and (number(row["base"]) or row["base"] is None)
                and not (row["step"] and tiers)
                and (row["base"] is not None or not (row["step"] or tiers))):
            raise ValueError("기본가와 레벨별 증가액 또는 구간 가격을 확인하세요.")
        last = 1
        for tier in tiers:
            if not (isinstance(tier, dict) and set(tier) == {"level","price"}
                    and number(tier["level"], last+1, 9999) and number(tier["price"])):
                raise ValueError("구간은 2레벨부터 오름차순으로 입력하세요.")
            last = tier["level"]


def price(product, level):
    if product["base"] is None:
        return None
    if level is None and (product["step"] or product["tiers"]):
        return None
    if level is not None and not number(level, 1, 9999):
        raise ValueError("레벨은 1~9999 정수입니다.")
    value = product["base"] + product["step"] * ((level or 1) - 1)
    for tier in product["tiers"]:
        if level >= tier["level"]:
            value = tier["price"]
    return value


def inventory(path, npc, name):
    """A trusted plugin atomically replaces this UTF-8 snapshot. Zero is a known count."""
    if not path:
        return None, "no_inventory"
    try:
        if callable(path):
            stamp, value = path(npc, name)
        else:
            with Path(path).open("rb") as f:
                raw = f.read(262145)
            if len(raw) > 262144:
                raise ValueError()
            data = json.loads(raw.decode("utf-8-sig"))
            stamp, value = data["updated_at"], data["counts"][npc][name]
        if not number(stamp, 0, 10**12) or not 0 <= int(time.time()) - stamp <= 60:
            return None, "stale"
        if number(value):
            return value, "inventory"
    except (KeyError, OSError, TypeError, ValueError, RecursionError):
        pass
    return None, "no_inventory"


def intent(text):
    if re.search(r"재고|수량|남[아았은]|몇\s*개|품절|\b(?:stock|left|quantity|available)\b", text, re.I):
        return "count"
    return "seller"


def subject(text):
    """Recognize conventional item-first questions in legacy knowledge rows."""
    text = norm(text)
    start = re.match(r"(?:how much (?:is |does )?|where can i buy |who sells |price of |stock of )(?:the )?(.+)", text)
    if start:
        return re.sub(r" cost$", "", start[1].rstrip("?"))
    match = re.search(r"가격|얼마|값|몇\s*골드|재고|수량|몇\s*개|판매처|판매자|어디서|파나요|팔아|남았|품절|\b(?:price|cost|stock|left|available)\b", text)
    if not match:
        return ""
    stem = text[:match.start()].strip()
    stem = re.sub(r"(?:\s+(?:현재|지금|남은|하나에|기본|하나|한 개|좀))+$", "", stem)
    return re.sub(r"(?<=[가-힣])(?:은|는|의)$", "", stem)


def item_clause(text, name):
    """Ignore a lead-in only at a clause boundary, never inside the item name."""
    pos = text.find(name)
    before = text[:pos]
    prefix = re.split(r"(?<!\d)[.!?。！？,，;；:]\s*|[.!?。！？,，;；:]\s+|"
                      r"(?:인데요|인데|입니다만|하지만|거든요|왔는데|싶은데|그리고)\s+", before)[-1]
    return prefix + text[pos:]


def matching(names, question):
    """Prefer a full, bounded name. Reject multiple separate items."""
    text = norm(question)
    hits = []
    for name in names:
        if name not in text:
            continue
        pattern = r"(?<!\w)" + re.escape(name) + r"(?=(?:은|는|을|를|이|가|의|도|만|랑|과|와|에|인데|이랑)?(?:[^\w]|$))"
        for m in re.finditer(pattern, text):
            hits.append((m.start(), m.end(), name))
    hits.sort(key=lambda x:(x[0],-x[1]))
    chosen, end = set(), -1
    for left, right, name in hits:
        if left >= end:
            chosen.add(name)
            end = right
    if len(chosen) == 1:
        # Avoid resolving a shorter suffix ("potion") inside another item ("blue potion").
        name = next(iter(chosen))
        stem = subject(item_clause(text, name))
        if stem.startswith(name+" "):
            tail = stem[len(name):].strip()
            if not re.fullmatch(r"(?:\d+레벨|가격이|지금|기본|현재|하나|한 개|하나에|하나 사려면|한 개 사려면|구매|오늘|남은|기본 판매|지금 구매|살 때|한 병에|한 병|좀)", tail):
                return set()
        if stem.endswith(" "+name):
            prefix = stem[:-len(name)].strip()
            if prefix not in {"현재", "지금", "혹시", "여기", "오늘", "상점에서", "the"}:
                return set()
    return chosen


def resolve(products, npc, question, kind, level, sources, language="ko", item_id=None, stock_intent=None):
    visible = {norm(r["name"]):r for scope in ("*",npc) for r in products if r["scope"] == scope}
    if item_id is not None:
        hits = {k for k,r in visible.items() if r.get("code",r["name"]) == item_id}
        if not hits:
            return dict(kind=kind, mode="catalog", source="catalog", scope=npc,
                        route="fallback", evidence=[], reason="item_mismatch")
    else:
        hits = matching(visible, question)
    if not hits:
        token = norm(question)
        if any(n in token for n in visible):
            return dict(kind=kind, mode="catalog", source="catalog", scope=npc,
                        route="fallback", evidence=[], reason="item_mismatch")
        return None
    info = dict(kind=kind, mode="catalog", source="catalog", scope=npc, route="fallback", evidence=[])
    if len(hits) != 1:
        return dict(info, reason="ambiguous")
    item = visible[hits.pop()]
    name = item["name"]
    english = language == "en"
    code = item.get("code", name)
    currency = item.get("currency", "gold" if english else "골드")
    unit = item.get("unit", "units" if english else "개")
    info["scope"] = item["scope"]
    if kind == "price":
        quote = (sources or {}).get("quote")
        value = price(item, level)
        if quote is not None:
            try:
                value = quote(npc, code, level)
            except (OSError, ValueError):
                value = None
            if not number(value, 0, 10**14):
                return dict(info, reason="no_price")
        if value is None:
            return dict(info, reason="level" if item["base"] is not None else "no_price")
        dynamic = quote is None and (item["step"] or item["tiers"])
        prefix = f"{level}레벨 기준 " if dynamic else ""
        answer = f"{name} 가격은 {prefix}{value}{currency}입니다."
        if english:
            suffix = f" at level {level}" if dynamic else ""
            answer = f"{name} costs {value} {currency}{suffix}."
        reason = "quote" if quote is not None else "dynamic" if dynamic else "fixed"
    elif (stock_intent or intent(question)) == "seller":
        if not item["seller"]:
            return dict(info, reason="no_seller")
        answer, reason = f"{name} 판매처는 {item['seller']}입니다.", "seller"
        if english:
            answer = f"{name} is sold by {item['seller']}."
    else:
        info["source"] = "inventory"
        count, reason = inventory((sources or {}).get("inventory"), npc, code)
        if count is None:
            return dict(info, reason=reason)
        answer = f"{name} 현재 재고는 {count}{unit}입니다."
        if english:
            answer = f"{name} has {count} {unit} in stock."
    return dict(info, route="fact", reason=reason, evidence=[
        dict(scope=item["scope"], question=question, kind=kind, answer=answer)])

