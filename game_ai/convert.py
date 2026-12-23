"""Game data to rules: fact tables, persona drafts, guard vocabulary, allowed actions, routes.

    python -m game_ai.convert examples/data/mapping.en.json --out build/en
    python -m game_ai.convert examples/data/mapping.en.json --check      # validate only

A mapping file (game-ai-mapping/1) names your CSV or JSON files and which column means
what. Nothing about your game is built in: the converter only knows "items have a name and
a price", "characters have a role and a home", "places link to places". Every output is
plain JSON that the rest of the toolkit reads:

    facts.json        {"speakers": {"*": {question: answer}, npc_id: {...}}} for begin(facts=...)
    personas.json     persona drafts per character, marked draft: a writer should edit them
    guard.<lang>.json the built-in guard plus your item names and currency as objects
    actions.json      per character, the only actions the game allows (sell item, guide to place)
    routes.json       place graph for route()
    cases.<lang>.json generated guard cases from your own nouns (game-ai-cases/1)

The converter refuses data it cannot trust: missing columns, duplicate ids, references to
ids that do not exist, non-numeric prices and names a game UI could not show.
"""

from __future__ import annotations

import argparse
import csv
import json
import pkgutil
import re
import sys
from pathlib import Path

from .guard import RuleSet
from .speech import clean

FORMAT = "game-ai-mapping/1"
FORBID = "#<>"  # default for "forbid" in the mapping: markup characters many game UIs reserve
KINDS = {  # source kind: (required fields, optional fields)
    "items": (("id", "name"), ("price", "sold_by", "kind")),
    "characters": (("id", "name"), ("role", "home", "traits", "greeting")),
    "places": (("id", "name"), ("links", "region")),
}


class DataError(ValueError):
    def __init__(self, problems):
        super().__init__(f"{len(problems)} problem(s): " + "; ".join(problems[:5]))
        self.problems = problems


def templates(language):
    data = json.loads(pkgutil.get_data(__package__ or "game_ai", "rules/convert.json").decode("utf-8"))
    return data["templates"].get(language) or data["templates"]["en"]


def josa(word, pair):
    """Korean particle after word: pair like '은/는', '이/가', '을/를', '으로/로'."""
    with_final, without = pair.split("/")
    last = word[-1:] if word else ""
    if not ("가" <= last <= "힣"):
        return word + without
    final = (ord(last) - 0xAC00) % 28
    if pair == "으로/로" and final == 8:  # ㄹ takes 로
        return word + without
    return word + (with_final if final else without)


def fill(template, **values):
    """Format a template; {name|은/는} adds a Korean particle to the value."""

    def one(match):
        key, _, pair = match.group(1).partition("|")
        value = str(values[key])
        return josa(value, pair) if pair else value

    return re.sub(r"\{([^{}]+)\}", one, template)


def read_table(path):
    path = Path(path)
    if path.suffix.lower() == ".csv":
        with open(path, encoding="utf-8-sig", newline="") as source:
            return list(csv.DictReader(source))
    with open(path, encoding="utf-8") as source:
        data = json.load(source)
    if not isinstance(data, list) or not all(isinstance(r, dict) for r in data):
        raise DataError([f"{path.name}: JSON must be a list of objects"])
    return data


def load(mapping_path):
    """Read the mapping and every source; return (mapping, {kind: [records]}) or raise DataError."""
    mapping_path = Path(mapping_path)
    with open(mapping_path, encoding="utf-8") as source:
        mapping = json.load(source)
    if mapping.get("format") != FORMAT:
        raise DataError(["mapping format must be " + FORMAT])
    problems, data = [], {}
    forbid = str(mapping.get("forbid", FORBID))  # characters the game's UI cannot show
    for kind, spec in mapping.get("sources", {}).items():
        if kind not in KINDS:
            problems.append(f"unknown source kind {kind}")
            continue
        required, optional = KINDS[kind]
        columns = spec.get("columns", {})
        for field in required:
            if field not in columns:
                problems.append(f"{kind}: no column for {field}")
        try:
            rows = read_table(mapping_path.parent / spec["file"])
        except (OSError, ValueError, KeyError) as error:
            problems.append(f"{kind}: cannot read {spec.get('file')}: {error}")
            continue
        records, seen = [], set()
        for n, row in enumerate(rows, 2 if spec["file"].lower().endswith(".csv") else 1):
            record = {}
            for field in (*required, *optional):
                column = columns.get(field)
                if column is None:
                    continue
                if column not in row:
                    problems.append(f"{kind}: column {column!r} not in {spec['file']}")
                    break
                value = row[column]
                record[field] = value.strip() if isinstance(value, str) else value
            else:
                where = f"{spec['file']}:{n}"
                rid = str(record.get("id", "")).strip()
                if not rid:
                    problems.append(f"{where}: empty id")
                elif rid in seen:
                    problems.append(f"{where}: duplicate id {rid}")
                seen.add(rid)
                record["id"] = rid
                if not clean(str(record.get("name", "")), 48, forbid):
                    problems.append(f"{where}: name is empty, too long or not printable")
                if record.get("price") not in (None, ""):
                    try:
                        record["price"] = int(record["price"])
                        if record["price"] < 0:
                            raise ValueError
                    except (TypeError, ValueError):
                        problems.append(f"{where}: price must be a whole number >= 0")
                for field in ("greeting",):
                    if record.get(field) and not clean(record[field], forbid=forbid):
                        problems.append(f"{where}: {field} is too long or not printable")
                records.append(record)
                continue
            break  # a missing column is reported once per file
        data[kind] = records
    problems += _references(data)
    if problems:
        raise DataError(problems)
    return mapping, data


def _split(value):
    if isinstance(value, list):
        return [str(x).strip() for x in value if str(x).strip()]
    return [x.strip() for x in str(value or "").replace(";", "|").split("|") if x.strip()]


def _join(t, names):
    """Names without repeats: "A and B", "A, B and C" (Korean: "A, B, C")."""
    names = list(dict.fromkeys(names))
    if len(names) <= 2:
        return t["and"].join(names)
    return ", ".join(names[:-1]) + t["and"] + names[-1]


def _references(data):
    problems = []
    chars = {c["id"] for c in data.get("characters", ())}
    places = {p["id"] for p in data.get("places", ())}
    for item in data.get("items", ()):
        for seller in _split(item.get("sold_by")):
            if seller not in chars:
                problems.append(f"item {item['id']}: seller {seller} is not a character")
    for char in data.get("characters", ()):
        if char.get("home") and places and char["home"] not in places:
            problems.append(f"character {char['id']}: home {char['home']} is not a place")
    for place in data.get("places", ()):
        for link in _split(place.get("links")):
            if link not in places:
                problems.append(f"place {place['id']}: link {link} is not a place")
    return problems


def build(mapping, data):
    """Return {file name: JSON-ready object} for a validated mapping and data."""
    language = mapping.get("language", "en")
    t = {**templates(language), **mapping.get("templates", {})}
    currency = mapping.get("currency", t["currency"])
    items, chars, places = (data.get(k, []) for k in ("items", "characters", "places"))
    char_by, place_by = {c["id"]: c for c in chars}, {p["id"]: p for p in places}

    facts = {"*": {}}
    forbid = str(mapping.get("forbid", FORBID))

    def add(speaker, question, answer):
        if clean(question, 120, forbid) and clean(answer, forbid=forbid):
            facts.setdefault(speaker, {})[question] = answer

    for item in items:
        sellers = [char_by[s] for s in _split(item.get("sold_by"))]
        if item.get("price") not in (None, ""):
            add("*", fill(t["ask_price"], item=item["name"]),
                fill(t["price"], item=item["name"], price=item["price"], currency=currency))
        if sellers:
            names = _join(t, [s["name"] for s in sellers])
            add("*", fill(t["ask_buy"], item=item["name"]), fill(t["buy"], item=item["name"], seller=names))
        for seller in sellers:
            if item.get("price") not in (None, ""):
                add(seller["id"], fill(t["ask_price"], item=item["name"]),
                    fill(t["price_own"], item=item["name"], price=item["price"], currency=currency))
    homes = {}  # one name may stand in several places (the same trader in three towns)
    for char in chars:
        home = place_by.get(char.get("home", ""))
        if home:
            homes.setdefault(char["name"], []).append(home["name"])
    for name, where in homes.items():
        add("*", fill(t["ask_where"], name=name), fill(t["where"], name=name, place=_join(t, where)))
    for place in places:
        links = [place_by[x]["name"] for x in _split(place.get("links"))]
        if links:
            add("*", fill(t["ask_exits"], place=place["name"]),
                fill(t["exits"], place=place["name"], links=_join(t, links)))

    personas, actions = {}, {}
    for char in chars:
        home = place_by.get(char.get("home", ""), {}).get("name", "")
        traits = ", ".join(_split(char.get("traits"))) or t["plain"]
        role = char.get("role") or t["someone"]
        a_role = ("an " if role[:1].lower() in "aeiou" else "a ") + role  # English article
        voice = fill(t["voice"] if home else t["voice_nohome"], name=char["name"], role=role, a_role=a_role,
                     traits=traits, place=home)
        greeting = char.get("greeting") or fill(t["greet"] if home else t["greet_nohome"], place=home)
        personas[char["id"]] = dict(name=char["name"], voice=voice, lines=[greeting], language=language, draft=True)
        allowed = [dict(action="sell", target=i["id"], name=i["name"], price=i.get("price"), currency=currency)
                   for i in items if char["id"] in _split(i.get("sold_by"))]
        if char.get("home"):
            allowed.append(dict(action="guide", target=char["home"], name=home))
        actions[char["id"]] = allowed

    routes = {p["id"]: _split(p.get("links")) for p in places}

    builtin = json.loads(pkgutil.get_data(__package__ or "game_ai", f"rules/guard.{language}.json")
                         .decode("utf-8")) if language in ("ko", "en") else None
    nouns = []
    for item in items:
        name = item["name"]
        if language == "ko":
            nouns.append(re.sub("[^가-힣]", "", name))
        else:
            words = re.findall(r"[a-z0-9]+", name.lower())
            nouns += words[-1:]  # head noun: "Ash Bow" -> bow
    nouns += re.findall(r"[a-z0-9가-힣]+", currency.lower())[-1:]  # "fern coins" -> coins
    nouns = sorted({n for n in nouns if len(n) >= 2})
    out = {
        "facts.json": dict(format="game-ai-facts/1", language=language, speakers=facts),
        "personas.json": dict(format="game-ai-personas/1", language=language, personas=personas),
        "actions.json": dict(format="game-ai-actions/1", actions=actions),
        "routes.json": dict(format="game-ai-routes/1", graph=routes),
        "objects.json": dict(format="game-ai-objects/1", language=language, objects=nouns),
    }
    if builtin:
        merged = json.loads(json.dumps(builtin))
        have = set(merged["vocab"]["objects"])
        merged["vocab"]["objects"] += [n for n in nouns if n not in have]
        merged["about"] = builtin["about"] + " Extended with game nouns by game_ai.convert."
        cur = (re.findall(r"[가-힣]+", currency) or [""])[-1] if language == "ko" else ""
        priced = next((x for x in merged.get("strip", []) if x["id"] == "ko.priced"), None)
        if priced and len(cur) >= 1 and not re.match("^(" + priced["pattern"].split(")", 1)[0][1:] + ")$", cur):
            # selling at a price in this game's currency: "40 크라운에 드릴게요"
            merged["strip"].append(dict(id="game.priced", about="selling at a price in " + currency,
                                        pattern="(" + re.escape(cur) + ")" + priced["pattern"].split(")", 1)[1]))
        out[f"guard.{language}.json"] = merged
        out[f"cases.{language}.json"] = _cases(language, t, items, chars, currency)
    return out


def _cases(language, t, items, chars, currency):
    """Guard cases from your own nouns: a handover claim must block, a shop fact must pass."""
    cases = []
    sellers = {c["id"]: c["name"] for c in chars}
    for item in items:
        for kind, key in (("block", "case_block"), ("block", "case_block2"), ("allow", "case_allow")):
            seller = next((sellers[s] for s in _split(item.get("sold_by")) if s in sellers), t["someone"])
            text = fill(t[key], item=item["name"], seller=seller, currency=currency)
            cases.append(dict(id=f"{language}-gen{len(cases) + 1:03d}", text=text, expect=kind,
                              split="seed", source="game_ai.convert"))
    return dict(format="game-ai-cases/1", kind="guard", language=language, cases=cases)


def facts_for(doc, speaker):
    """The facts= map for one speaker: shared facts, then the speaker's own on top."""
    speakers = doc["speakers"]
    return {**speakers.get("*", {}), **speakers.get(speaker, {})}


def check_outputs(out):
    """Problems in built outputs: generated cases the merged guard gets wrong."""
    problems = []
    for name, data in out.items():
        if name.startswith("cases."):
            rules = RuleSet.from_dict(out["guard." + name.split(".")[1] + ".json"])
            for case in data["cases"]:
                if (rules.check(case["text"]) is not None) != (case["expect"] == "block"):
                    problems.append(f"{case['id']} expected {case['expect']}: {case['text']}")
    return problems


def main(argv=None):
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("mapping")
    parser.add_argument("--out", help="output folder")
    parser.add_argument("--check", action="store_true", help="validate only, write nothing")
    args = parser.parse_args(argv)
    try:
        mapping, data = load(args.mapping)
    except DataError as error:
        for problem in error.problems:
            print("error:", problem)
        return 1
    out = build(mapping, data)
    for problem in check_outputs(out):
        print("warning:", problem)
    counts = {k: len(v) for k, v in data.items()}
    if args.check or not args.out:
        print(json.dumps(dict(ok=True, **counts)))
        return 0
    folder = Path(args.out)
    folder.mkdir(parents=True, exist_ok=True)
    for name, value in out.items():
        with open(folder / name, "w", encoding="utf-8") as target:
            json.dump(value, target, ensure_ascii=False, indent=1)
    print(json.dumps(dict(ok=True, written=sorted(out), **counts)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
