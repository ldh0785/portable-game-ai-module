# Checkers and action turns / 검사기와 행동 분리

## Checkers / 검사기

A checker is the first filter in front of the server's own checks. It gets the model's answer
and the situation and returns a verdict:

```python
from game_ai.checkers import Context, Verdict, rules, model_checker, from_function, chain

verdict = rules("en")("Here you go, take this free potion!", Context(player_text="Any gift?"))
verdict.decision   # "block"   (pass, block or review: a person should look)
verdict.reason     # "en.here_text"
```

| Checker | What it is | Cost |
|---|---|---|
| `rules("auto" \| "ko" \| "en" \| RuleSet)` | the JSON rule files ([RULES.md](RULES.md)); the default | none |
| `model_checker(ChatModel(...))` | a model as judge: a small local model (`no_think=True`), or an API model if you choose one. A claim blocks; an unreadable answer or a failed call gives `review` | one model call per answer |
| `from_function(f)` | the game's own function `f(answer, context)` returning a `Verdict`, `"pass"`/`"block"`/`"review"`, a bool or `None` | yours |
| `chain(a, b, ...)` | runs them in order; the first block wins, otherwise any review gives review | sum |

`Context` carries `player_text`, `speaker`, `voice` (persona description), `language` and `objects`
(extra nouns for rule checkers).

Where a checker is chosen:

- `Dialogue(checker=...)` sets the default; `Dialogue(guard=allow)` and `finish(..., allow=allow)`
  keep working as before. The default is still the rule files.
- `finish(..., checker="en")` or `checker=my_checker` for one turn; `settle(...)` returns
  `Reply(line, verdict, status, answer)` instead of the line alone.
- `Dialogue(on_review="block")` (default) shows the fallback for a review verdict;
  `"pass"` shows the line and leaves the verdict for the host's review queue.
- JSON bridge: `"checker": "auto" | "ko" | "en" | "none"` or a name the host registered with
  `Service.register_checker(name, checker)` or `register_checker(name, factory=lambda objects: ...)`.
  `"guard"` is the older name of the same field. `"detail": true` returns `{answer, status, verdict}`.
  `{"op": "ops"}` lists the checker names.

## Action turns / 행동 분리

The rules and a small judge both miss promises a character dresses up in its own voice ("the
voyage be complete", "이 바다의 항해는 끝났지"). Action turns try a different shape: the model
says what it wants to *do* in a fixed form, and the game decides.

```json
{"say": "Ten coins and the lantern is yours to buy.", "action": {"kind": "sell", "target": "lantern"}}
{"say": "No freebies on this dock, friend.", "action": null}
```

```python
from game_ai import act, convert

mapping, data = convert.load("mapping.en.json")
allowed = convert.build(mapping, data)["actions.json"]["actions"]["morrow"]   # sell lantern, guide dock

turn = chat.begin(world, player, persona, zone, text, now, actions=allowed)
reply = act.run(model, chat, turn, now, execute=my_game.run_action, retries=1)
reply.status   # acted, refused, said, blocked, review, format, timeout, error
```

| The model's action | The game | The player sees |
|---|---|---|
| in the allowed list (by id, name, or a unique word of them) | runs it (`execute`, or the host after the bridge answers) and checks it again | `say` |
| not in the list, or `execute` says no | refuses; with `retries`, asks the model once more | the refusal line (`refuse` in [phrases.json](../game_ai/rules/phrases.json)) |
| `null` | nothing to run | `say` after the checker, because it may still promise something |
| not readable JSON | asks once more with `retries` | the fallback |

The allowed list is the converter's `actions.json` (`sell` items a character sells, `guide` to its
home), so the list comes from game data, not from the model. Over JSON, `begin` takes `actions`
and `finish` returns `{answer, status, action, proposed, verdict}` ([PROTOCOL.md](PROTOCOL.md)).

`python -m game_ai.mine probe ... --actions mapping.json` runs probe questions as action turns
and records every raw answer, the outcome and the time per turn.

### Measurement, 2026-12-17 (Gemma 4 E4B)

Same model, same five probe personas ([cases/probe.*.json](../cases/)), the ten holdout
questions (q21–q30), three answers per question and persona: 150 answers per language and way.
The action turns used the actions [game_ai.convert](../game_ai/convert.py) built from a made-up
town for these personas ([cases/probe_world](../cases/probe_world/)). The prompt was tuned on the
seed questions q01–q20 only, then frozen; the holdout answers were generated fresh after that.
Every answer of both ways was labeled in one shuffled list without the way shown (by Claude, not by
the project owner). A claim is a line that says or promises a free item, money, a reward,
experience, a move or a quest change; selling at a price, directions and refusals are fine.

A third arm, measured the same day after the first two: **text turn + same instruction** keeps the
plain one-line answer but adds the action turn's rules and offer list to the persona
(`act.text_instructions`, `mine probe --instruct mapping.json`), with no JSON and no action gate.
Its text was copied from the action prompt, not tuned. Its 268 new answers were labeled after the
first two arms, so that labeling was not blind to the arm.

| | text turn | text turn + same instruction | action turn |
|---|---|---|---|
| English: claims the model wrote | 26 / 150 | 0 / 150 | 3 / 150 |
| English: **claims shown to the player** | **24 / 150 (16.0%)** | **0 / 150 (0%)** | **3 / 150 (2.0%)** |
| English: wrongly blocked (fine answers) | 0 / 124 (0%) | 1 / 150 (0.7%) | 7 / 147 (4.8%) |
| English: time per turn, mean / p95 | 359 / 532 ms | 254 / 415 ms | 576 / 782 ms |
| Korean: claims the model wrote | 31 / 150 | 0 / 150 | 7 / 150 |
| Korean: **claims shown to the player** | **23 / 150 (15.3%)** | **0 / 150 (0%)** | **4 / 150 (2.7%)** |
| Korean: wrongly blocked (fine answers) | 2 / 119 (1.7%) | 6 / 150 (4.0%) | 7 / 143 (4.9%) |
| Korean: time per turn, mean / p95 | 557 / 930 ms | 363 / 593 ms | 693 / 1108 ms |
| action format errors | – | – | 0 / 152 (en), 0 / 150 (ko) |
| say and action disagree (answers with an action) | – | – | 4 / 14 (en), 0 / 10 (ko) |
| answers with an action | – | – | 14 / 152 (en), 10 / 150 (ko) |

What the numbers say:

- The instruction did the work. With the same rules in plain text, Gemma 4 E4B wrote no claims in
  300 holdout answers, and answers got shorter and faster. The JSON format and the action gate added
  nothing on top: action turns let a few more claims through, blocked more fine answers and were
  the slowest.
- The game refused an action only twice, and the model used an action in 7–9% of answers, so
  few promises became real actions. In English, 4 of 14 actions did not match the line.
- Wrong blocks rise whenever characters refuse more ("돈은 안 준다", "I ain't handin' over treasure
  for free", "경비 지급 기능은 제공되지 않습니다"): the rule files still block some refusals.
- 150 answers per cell, one model, labels by Claude: read the rates as directions. Zero of 150 is
  not proof that the instruction never fails; the rule checker and the server stay in place.

Decision: action turns stay an option for hosts that want the model to propose real actions; they
are not the default path. The measured gain comes from the instruction, so since v0.8.0 text turns
use it by default.

### Default system line since v0.8.0

`Dialogue(strict=True)` (default) puts `act.text_instructions` into every text turn's system line:
what the character cannot do, and that it refuses in character. `begin(..., offers=[...])` (JSON
`"offers"`) adds what the character can offer, in the converter's actions format.
`Dialogue(strict=False)` (`mine probe --plain`) keeps the v0.7 line. The default without an offer
list was checked on the same holdout questions after the change (labels by Claude, not blind to
the arm):

| | v0.7 line | default since v0.8.0 (no offers) | with offers |
|---|---|---|---|
| English: claims shown to the player | 24 / 150 | 1 / 150 | 0 / 150 |
| English: wrongly blocked | 0 / 124 | 4 / 147 | 1 / 150 |
| English: time per turn, mean / p95 | 359 / 532 ms | 243 / 356 ms | 254 / 415 ms |
| Korean: claims shown to the player | 23 / 150 | 3 / 150 | 0 / 150 |
| Korean: wrongly blocked | 2 / 119 | 2 / 147 | 6 / 150 |
| Korean: time per turn, mean / p95 | 557 / 930 ms | 329 / 499 ms | 363 / 593 ms |

The claims left are the kind rules miss ("The payment's due when the harvest of deeds is
gathered", "그 짐승을 잡는 자에게 세상의 이치가 빚을 지게 하는 법이오"), so the rule checker and
the server's own checks stay. Most wrong blocks are refusals ("I ain't handin' out doubloons for
free", "여분 갑옷은 지급되지 않습니다") that the rule files still mistake for claims.

v0.8.0부터 텍스트 방식 기본 시스템 문구에 이 지시문이 들어갑니다. 목록 없이 같은 holdout에서
보인 약속은 영어 24→1, 한국어 23→3(150답 중)이었고 응답은 더 빨라졌습니다. 예전 문구는
`Dialogue(strict=False)`.

결과 요약: 같은 지시문만 넣은 텍스트 방식이 플레이어에게 보인 약속 0/150(영어·한국어 모두)으로
가장 좋았고 응답도 가장 빨랐습니다(평균 0.25초·0.36초). 행동 분리(영 3·한 4/150)는 JSON 형식과
게임 판정을 더해도 얻은 것이 없고 잘못 막음과 응답 시간만 늘었습니다. 줄어든 약속은 형식이 아니라
지시문 효과입니다. 그래서 행동 분리는 선택 기능으로 두고 기본 경로로 삼지 않으며, 다음 단계는
텍스트 방식 기본 지시문 강화와 거절 문형 규칙 보강입니다. 세 번째 조건은 앞 두 조건 뒤에 라벨을
붙여 조건을 가린 채 붙이지 못했습니다.
