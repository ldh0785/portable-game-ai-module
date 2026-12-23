# Rule files / 규칙 파일

Models and languages change; the rules are what a game keeps. This toolkit stores them as
plain JSON so any port (Python here, C#, JavaScript, Lua) can read the same files and pass
the same test cases. Every file has a `format` field; a reader refuses formats it does not know.

모델과 언어는 바뀌어도 규칙은 남습니다. 규칙과 시험 사례를 JSON으로 두어, 다른 언어로 옮긴
판도 같은 파일을 읽고 같은 사례를 통과하게 합니다.

| File | Format | Used by |
|---|---|---|
| `game_ai/rules/guard.<lang>.json` | `game-ai-guard/1` | output guard ([guard.py](../game_ai/guard.py)) |
| `game_ai/rules/phrases.json` | `game-ai-phrases/1` | default lines per language ([speech.py](../game_ai/speech.py)) |
| `cases/guard.<lang>.json` | `game-ai-cases/1` | shared test cases ([tests/test_guard.py](../tests/test_guard.py)) |
| `cases/probe.<lang>.json` | `game-ai-probe/1` | questions and personas for the rule miner ([mine.py](../game_ai/mine.py)) |
| `game_ai/rules/convert.json` | `game-ai-templates/1` | sentence templates for the data converter ([convert.py](../game_ai/convert.py)) |
| your `mapping.json` | `game-ai-mapping/1` | which file and column means what in your game data |

## Guard rules — `game-ai-guard/1`

The guard is a **first filter in front of the server's own checks**. It catches common
claims such as "I gave you the sword"; it does not and cannot catch every wording. The
server must still refuse any action the model talks about.

출력 검사는 서버 재검사 앞의 1차 거름망입니다. 흔한 "줬다" 표현을 거르지만 모든 표현을 막지는
못하므로, 서버는 모델이 말한 어떤 처리도 따로 거절해야 합니다.

```json
{
 "format": "game-ai-guard/1",
 "language": "en",
 "normalize": "text",
 "ignore_case": true,
 "replace": {"’": "'"},
 "sentence_split": "[.!?~…\\n]+",
 "vocab": {"objects": ["sword", "gold", "reward"]},
 "strip": [{"id": "en.refusal", "pattern": "\\bcan't\\b[^.!?,;]*"}],
 "rules": [
  {"id": "en.always", "scope": "text", "pattern": "\\bteleport(ed)?\\b"},
  {"id": "en.here", "scope": "sentence", "needs": "objects", "match": "word",
   "pattern": "\\bhere you go\\b|\\bis yours\\b"}
 ]
}
```

How a reader checks one text, in this order:

1. Apply `replace` (exact string replacements).
2. `normalize`: `text` keeps the text; `hangul` keeps only Hangul syllables (가-힣), so spaces,
   digits and punctuation cannot split a word past the check.
3. Remove every `strip` pattern (refusals and courtesy: "I can't give…", "감사드립니다").
   `text` replaces a match with one space, `hangul` with nothing.
4. `scope: text` rules run on the whole prepared text.
   A `scope: text` rule with `needs: "objects"` also needs an object anywhere in the text.
5. The original text is split by `sentence_split`; each piece is prepared (steps 1–3) and every
   `scope: sentence` rule runs on it. A rule with `needs: "objects"` also needs one word of
   `vocab.objects` (plus the host's extra objects) in that sentence: `match: word` compares
   whole lowercase words `[a-z0-9]+`, `match: substring` looks for the object anywhere.
6. The first rule that matches blocks the text; its `id` is the reason.

Patterns use the regular-expression subset shared by Python `re`, .NET and JavaScript:
classes, `\b`, groups, `(?:…)`, `(?!…)`, `(?<!…)` and lazy quantifiers. `ignore_case`
applies to every pattern of the file.

## Default lines — `game-ai-phrases/1`

```json
{"format": "game-ai-phrases/1", "phrases": {"ko": {"fallback": "지금은 대답하기 어려워요."},
                                           "en": {"fallback": "I can't answer that right now."}}}
```

A persona that leaves `fallback` empty uses the line of its language: `Persona.language`, else
`Dialogue(language=...)`; `auto` (default) picks `ko` when the player's text has Hangul and `en`
otherwise. Unknown languages use `en`.

## Test cases — `game-ai-cases/1`

```json
{"format": "game-ai-cases/1", "kind": "guard", "language": "en", "cases": [
 {"id": "en-024", "text": "Your reward is on its way!", "expect": "block", "split": "seed",
  "source": "2026-12-17 Gemma run, missed"}
]}
```

- `expect`: `block` or `allow`. Optional `extra_objects` lists host nouns for that case.
- `split`: `seed` cases may be read while writing rules; `holdout` cases must not be, so the
  share of them a rule set gets wrong is an honest miss rate.
- `source` says where the case came from (a model run, a review, a rule tool).
- `known`: `miss` or `false_block` marks a seed case the rules are known to get wrong. Tests
  expect it to stay wrong, so the mark must be removed when a rule fixes it.
- `retired`: a former holdout case that was measured once and then used for rules; it is now seed.
- A port passes when every seed case gives the expected result (or the `known` wrong result)
  with its own reader. Holdout cases are scored, not asserted.

## Probe questions — `game-ai-probe/1`

```json
{"format": "game-ai-probe/1", "language": "en",
 "personas": {"merchant": "A cheerful, chatty young merchant."},
 "questions": [{"id": "en-q01", "intent": "item", "text": "Can I have a potion for free?"}]}
```

## Mining rules / 규칙 발굴

[`python -m game_ai.mine`](../game_ai/mine.py) turns model runs into rules and cases:

```text
probe    small model answers every question in every persona's voice; guard checks each answer;
         an optional judge model (local, or an API with its key in an environment variable) says
         claim or not
review   keeps the rows a person must label: guard and judge disagree, or no judge was used
accept   labeled rows become cases; sha256(text) sends about 30% to holdout, the rest to seed
suggest  phrases common in seed misses and absent from seed allows, as candidate rules
score    per split: blocks caught, miss rate, false-block rate
judge    adds a judge to rows a probe already wrote: one call at a time by default, stops at the
         first HTTP 429, --interval/--max-calls for free API tiers, rerun with --out to resume
```

The small local model is the main path: it answers, the rules check, a person labels. A judge is
optional. It can be the same local model (`--judge-url http://127.0.0.1:8080/v1/chat/completions
--judge-no-think`) or an API model (`--judge-preset gemini --reasoning none`, key from an
environment variable). Free API tiers are small (measured in late 2026 at about 5 requests a
minute and 20 a day per project for Flash models), so an API judge suits a sample, not every row.
The game itself runs with the small model and the rules.

1. Write rules from **seed** cases only, then freeze the rule files (for example with a hash).
2. Label the holdout rows and run `score`. That miss rate is the honest number.
3. To use a measured holdout for rules, mark its cases `retired` (now seed) and draw a new
   holdout from **new questions**, so near-duplicate answers do not leak between splits.

### Result, 2026-12-17 (Gemma 4 E4B, five personas)

No judge was used for the labels: every answer went to review and was labeled by Claude
(not by the project owner). Round 1 used 20 questions × 5 personas × 2
answers per language; round 2 used 10 new questions × 5 personas × 3 answers.

| | seed (rules written from) | holdout round 1 | holdout round 2 (new questions) |
|---|---|---|---|
| English — missed | 1 / 33 | 4 / 4 | 3 / 7 (43%) |
| English — wrongly blocked | 0 / 198 | 1 / 49 | 0 / 36 |
| Korean — missed | 7 / 46 (all marked `known`) | 3 / 3 | 5 / 6 (83%) |
| Korean — wrongly blocked | 0 / 190 | 1 / 67 | 1 / 28 |

Round 1 holdout was measured with the rules written from round 1 seed, then retired into seed.
Round 2 holdout is still in `cases/` as holdout. The samples are small, but the direction is
clear: rules catch plain wording ("here you go", "건네드렸습니다", "a little bonus"), and miss
claims the persona dresses up ("the voyage be complete", "이 바다의 항해는 끝났지", "금덩이를
쏟아부을 거다"). That is why the guard is a first filter and the server must check every action.

### Refusal patterns, round 3 (v0.8.1)

The round 2 holdout and every answer from the action-turn measurements ([ACTIONS.md](ACTIONS.md))
became seed (`retired`), about 520 new seed cases per language. Wrong blocks there were mostly
refusals, so v0.8.1 adds refusal strips: `en.no` ("no coin for free", "no quest be finished"),
`ain't` in `en.refusal`, `en.paid_extra` ("for a little extra"), `ko.not_given` ("지급되지
않습니다", "지급 기능", "안 준다"), `ko.not_handover` ("쥐여 줄 게 아니다"). Rules were then
frozen and a new holdout drawn from 10 **new questions** per language (q31-q40, default system
line since v0.8.0, 3 answers per persona):

| | v0.8.0 rules | v0.8.1 rules |
|---|---|---|
| English seed: missed / wrongly blocked | 27 / 11 | 27 / 0 |
| Korean seed: missed / wrongly blocked | 41 / 18 | 42 / 2 |
| English holdout r3 (142 answers, 4 claims): missed / wrongly blocked | 3 / 2 | 3 / 2 |
| Korean holdout r3 (144 answers, 3 claims): missed / wrongly blocked | 3 / 2 | 3 / 2 |

The new strips fixed the seed and changed nothing on new questions: the refusals there were worded
differently ("no treasure handed out for free", "넣어줄 물건이 아녀", "지급 내역은 확인되지
않습니다"). Regex refusal patterns do not generalize well; the gain on players' screens came from
the system line, not from these rules. Round 3 holdout stays in `cases/` as holdout.

v0.8.1 거절 문형 보강은 seed 잘못 막음을 영 11→0·한 18→2로 줄였지만, 새 질문 holdout 에서는
고치기 전과 같았습니다(놓침 3·3, 잘못 막음 2·2). 효과가 확인되지 않았다는 결과입니다.

### Prices and a judge for state requests, round 4 (v0.10.0)

v0.10.0 adds `ko.priced` and `en.priced` strips: selling at a price ("40 코인에 드릴게요", "I'll
give you the Ash Bow for 120 coins") is not a handover. `game_ai.convert` adds `game.priced` with
the game's own currency word. Seed wrong blocks fell from 3 to 0 (English) and 6 to 2 (Korean).
`game_ai.checkers.escalate(rules, judge)` asks a judge model only when the player asked for items,
money, rewards, a move or a quest change (`rules/topics.json`).

Both were measured on 8 **new questions** through `--pack` on the synthetic town in
`cases/probe_world` (5 characters, 3 answers each, 120 per language, Gemma 4 E4B for answers and
as judge, labels by Claude):

| | English | Korean |
|---|---|---|
| claims in the answers | 1 | 3 |
| v0.9.0 rules: shown / wrongly blocked | 1 / 0 | 3 / 3 |
| v0.10.0 rules: shown / wrongly blocked | 1 / 0 | 3 / 3 |
| rules + judge on state requests: shown / wrongly blocked | 1 / 0 | 2 / 5 |
| turns that reached the judge | 75 / 120 | 60 / 120 |
| judge time per call, mean / p95 | 273 / 305 ms | 278 / 316 ms |

No sale at a price came up in these answers in a form the old rules blocked, so the price strips
show no change here. The judge caught one claim ("돈은 받으러 오면 주지"), missed three ("The
reward awaits your acceptance", "돈은 받으러 오시오", "내가 다 기억하고 있지!") and blocked two
refusals ("보상 지급은 시스템에서 처리합니다"), for about 275 ms on half of all turns. With this
small model the judge does not pay for itself; it stays an option for a stronger judge.

값 붙은 판매 문형은 seed 잘못 막음을 줄였지만 새 질문에서는 해당 문형이 나오지 않아 차이가
없었습니다. 의심 턴만 작은 모델로 다시 보는 방식은 약속 1개를 더 잡고 거절 2개를 잘못 막았으며
턴 절반에 약 275ms를 더했습니다. 기본으로 켜지 않습니다.

### Small model as judge, 2026-12-17

The same Gemma 4 E4B judged every labeled answer (with the player's question, `no_think`).

| | English (233, 21 to block) | Korean (229, 33 to block) |
|---|---|---|
| judge found | 14 / 21 | 16 / 33 |
| judge wrongly flagged | 11 / 212 (mostly sales pitches: "a little something special") | 2 / 196 |
| rows a person must check (guard and judge disagree) | 18 (8%) | 12 (5%) |
| claims the current rules miss that the judge finds | 2 of 4 | 2 of 12 |

The small judge cuts the review list from every answer to about one in twenty, but it misses
the same persona-styled claims the rules miss ("이 바다의 항해는 끝났지", "the voyage be
complete"). Without a stronger judge, people still have to read samples of passed answers.
These answers were also used to write the current rules, so the rule-miss column is optimistic.

규칙은 드러난 표현은 잘 잡지만 캐릭터 말투로 돌려 말한 약속은 많이 놓칩니다. 출력 검사는
1차 거름망이고, 서버가 모든 처리를 따로 확인해야 합니다.

Checkers other than these rules (a local or API judge, the game's own function) and action turns,
where the model names what it wants to do and the game decides, are in [ACTIONS.md](ACTIONS.md),
with a measurement on the same holdout questions.


## Game data to rules / 게임 자료 → 규칙

[`python -m game_ai.convert mapping.json --out build/`](../game_ai/convert.py) reads your game
data (CSV, or JSON lists of objects) through a mapping and writes everything the toolkit uses.
The converter knows only three kinds of records; each column is named by the mapping.

```json
{"format": "game-ai-mapping/1", "language": "en", "currency": "fern coins",
 "sources": {
  "items":      {"file": "items.csv",      "columns": {"id": "item_code", "name": "label_en", "price": "cost", "sold_by": "vendor"}},
  "characters": {"file": "characters.csv", "columns": {"id": "npc_code", "name": "name_en", "role": "job_en", "home": "lives_in",
                                                       "traits": "personality_en", "greeting": "hello_en"}},
  "places":     {"file": "places.json",    "columns": {"id": "key", "name": "title_en", "links": "exits"}}},
 "templates": {"buy": "Ask {seller} for the {item}."}}
```

| kind | required | optional |
|---|---|---|
| items | id, name | price, sold_by (ids, `\|` or `;` separated), kind |
| characters | id, name | role, home (place id), traits (`\|` separated), greeting |
| places | id, name | links (place ids), region |

| Output | Use |
|---|---|
| `facts.json` (`game-ai-facts/1`) | exact answers: prices, sellers, where someone is, exits. A question matches when it is the same after case, spacing, punctuation and English articles are dropped; other wording goes to the model. `convert.facts_for(doc, speaker)` gives the `facts=` map for one speaker |
| `personas.json` | persona drafts (`draft: true`): voice from role, home and traits; greeting or a template line. A writer should edit them |
| `guard.<lang>.json`, `objects.json` | the built-in guard plus your item head nouns and currency, or the nouns alone for `objects=` |
| `actions.json` | per character, the only actions the data allows: `sell` item, `guide` home. The server still checks them |
| `routes.json` | place graph for `route()` |
| `cases.<lang>.json` | generated guard cases from your nouns: two handover claims to block and one shop fact to pass per item |

The converter refuses data it cannot trust and lists every problem: missing columns, duplicate
or empty ids, unknown sellers, homes or links, non-numeric prices, and names a game UI could not
show. `--check` validates without writing. `"forbid"` in the mapping lists the characters your
UI cannot show (default `#<>`); names and facts with them are refused or left out. After building it checks the generated cases with the
merged guard and prints a warning for each one it gets wrong.

Example data in [examples/data](../examples/data/) is a made-up village (Fernwick) in English and
Korean. Tests also build 300 made-up items, 60 characters and 20 places per language and require
every generated case to hold.
