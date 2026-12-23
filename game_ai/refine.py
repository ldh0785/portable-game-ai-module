"""Turn the converter's flat persona drafts into voices a writer can pick from.

    python -m game_ai.refine build/en --model gemma --port 8080 --no-think
    python -m game_ai.refine build/ko --model gemma --port 8080 --no-think --candidates 3

convert writes personas like "Brannoc, a smith in Fernwick Square. Personality: gruff." A model
rewrites each into a voice (how the character talks) and a few sample lines, in the persona's
language. Every candidate is checked before it is kept:

- JSON with a voice and 1 to 4 lines, all clean text of sane length, in the right language
- the voice still names the character, and adds no new capitalized name the draft did not have
  (English) - so the model cannot invent places, items or people
- no sample line makes a claim the pack's checker blocks (handing over, rewards, moves)

The result goes to personas.refined.json next to personas.json: the first valid candidate as the
voice and lines, the others under "alternatives", the draft under "draft_voice", and draft: true
until a person edits it. Nothing replaces personas.json; load the refined file with
Pack.load(folder, personas="personas.refined.json") after a person has read it.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys

from .model import add_arguments, from_arguments
from .pack import Pack
from .speech import clean, detect

PROMPT = (
    "You write role-play voices for game characters. Rewrite the draft below into a voice: two or"
    " three sentences on how this character talks (tone, sentence length, habits), written in"
    " {tongue}. Keep the name, role, place and personality from the draft. Add no new names,"
    " places, items, powers or story. Then write {lines} short lines the character might say to a"
    " player, in {tongue}, that only describe or ask; the character never hands anything over or"
    ' promises rewards. Answer only JSON: {{"voice": "...", "lines": ["...", ...]}}\n\nDraft: {draft}'
)
TONGUE = {"en": "English", "ko": "Korean"}


def _names(text):
    """Capitalized words that do not start a sentence: likely names."""
    found = set()
    for sentence in re.split(r"(?<=[.!?])\s+|\n", text):
        found |= set(re.findall(r"\b[A-Z][a-z]+\b", sentence.strip())[1:] if sentence.strip()[:1].isupper()
                     else re.findall(r"\b[A-Z][a-z]+\b", sentence))
    return found


def check_candidate(raw, persona, language, checker, lines=3, name=""):
    """(candidate dict, None) when usable, else (None, reason)."""
    found = re.search(r"\{.*\}", raw or "", re.S)
    try:
        data = json.loads(found.group(0)) if found else None
    except ValueError:
        data = None
    if not isinstance(data, dict):
        return None, "not JSON"
    voice, said = data.get("voice"), data.get("lines")
    if not isinstance(voice, str) or not 20 <= len(voice.strip()) <= 400 or not clean(voice, 400):
        return None, "bad voice"
    if not isinstance(said, list) or not 1 <= len(said) <= max(lines, 4):
        return None, "bad lines"
    said = [s.strip() for s in said if isinstance(s, str)]
    if len(said) != len(data["lines"]) or not all(clean(s, 120) for s in said):
        return None, "bad lines"
    name = name or (persona.voice.split(",", 1)[0].strip() if "," in persona.voice else "")
    if name and name not in voice:
        return None, "voice lost the name"
    if language == "en":
        extra = {w for w in _names(" ".join([voice, *said])) if w.lower() not in persona.voice.lower()}
        if extra:
            return None, "new names: " + ", ".join(sorted(extra))
    if language in TONGUE and any(detect(s) != language for s in [voice, *said]):
        return None, "wrong language"
    for s in said:
        verdict = checker(s)
        if verdict.decision != "pass":
            return None, "line blocked: " + verdict.reason
    return dict(voice=voice.strip(), lines=said), None


def refine(pack, model, *, candidates=2, lines=3, tries=4, log=lambda message: None):
    """{persona id: entry} and a report {persona id: [reasons for dropped candidates]}."""
    out, report = {}, {}
    for pid in pack.speakers:
        persona = pack.persona(pid)
        language = persona.language or pack.language
        prompt = PROMPT.format(tongue=TONGUE.get(language, "the player's language"), lines=lines,
                               draft=persona.voice)
        kept, dropped = [], []
        for _ in range(tries):
            if len(kept) >= candidates:
                break
            try:
                raw = model.complete([("user", prompt)])
            except (OSError, ValueError) as error:
                dropped.append(f"error: {error}")
                continue
            cand, why = check_candidate(raw, persona, language, pack.checker(), lines, pack.names.get(pid, ""))
            if cand and cand not in kept:
                kept.append(cand)
            elif why:
                dropped.append(why)
        report[pid] = dropped
        log(f"{pid}: kept {len(kept)}, dropped {len(dropped)}")
        entry = dict(voice=persona.voice, lines=list(persona.lines), language=language, draft=True)
        if pid in pack.names:
            entry["name"] = pack.names[pid]
        if kept:
            entry.update(voice=kept[0]["voice"], lines=kept[0]["lines"], draft_voice=persona.voice,
                         alternatives=kept[1:])
        out[pid] = entry
    return out, report


def main(argv=None):
    p = argparse.ArgumentParser(description="rewrite convert's persona drafts into voices")
    p.add_argument("folder", help="a folder game_ai.convert wrote")
    add_arguments(p)
    p.add_argument("--candidates", type=int, default=2)
    p.add_argument("--lines", type=int, default=3)
    p.add_argument("--out", help="default: FOLDER/personas.refined.json")
    args = p.parse_args(argv)
    model = from_arguments(args)
    if model is None:
        p.error("--model is required")
    pack = Pack.load(args.folder)
    personas, report = refine(pack, model, candidates=args.candidates, lines=args.lines,
                              log=lambda m: print(m, file=sys.stderr))
    target = args.out or os.path.join(args.folder, "personas.refined.json")
    doc = dict(format="game-ai-personas/1", language=pack.language, personas=personas, dropped=report)
    with open(target, "w", encoding="utf-8") as f:
        json.dump(doc, f, ensure_ascii=False, indent=1)
    print(json.dumps(dict(out=target, refined=sum("draft_voice" in e for e in personas.values()),
                          personas=len(personas))))


if __name__ == "__main__":
    main()
