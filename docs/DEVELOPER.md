# Developer reference

[한국어](DEVELOPER_KO.md)

For calling the module from code, working with rules and game data, or changing the source. If you are new, begin with [Start in three minutes](../README.en.md#start-in-three-minutes).

[Use it from code](#use-it-from-code) · [Connecting your game](#connecting-your-game) · [Architecture](#architecture) · [Connecting a model](#connecting-a-model) · [Working examples](#working-examples) · [Personas with a real local model](#personas-with-a-real-local-model) · [Game data to rules](#game-data-to-rules) · [Checkers and action turns](#checkers-and-action-turns) · [Mining rules](#mining-rules) · [Files by feature](#files-by-feature) · [Folders](#folders)

## Use it from code

```sh
pip install git+https://github.com/ldh0785/portable-game-ai-module   # or, from the repository root: pip install .
python -m unittest discover -s tests -t .
python -m game_ai.demo
python examples/chatbot/chat.py --lang en
```

## Connecting your game

- **Python**: use `Service` directly. For game actions, implement `observe` and `apply_if_current` as in the [example server](../game_ai/demo.py) and pass it to `Brain`.
- **Other languages, child process**: start `python -u -m game_ai.bridge` or `python -u dist/game-ai.pyz` and exchange UTF-8 JSON, one object per line. [Node.js example](../examples/node/bridge.mjs).
- **Other languages, HTTP**: start `python -m game_ai.web --port 8766` and send the same requests to `POST /call`. It listens on 127.0.0.1 only; any other address requires a token through `--token-env`. With a model you also get `POST /talk` (thinking events and the answer) and `POST /warmup`; with `--fields` naming the details to remember, `POST /memory` (approve, list, delete).

Pass only actions the game server allows. Before running one, check the current state version, permission, target and cost again and apply it in one transaction. Physics, handing out items, login and display belong to the game server and client. Use model output only as text to show or as the id of an allowed option.

## Architecture

The overall diagram is in the [README](../README.en.md#architecture).

### Registering a feature

New features are registered without touching the transports.

```python
from game_ai import Service

svc = Service()
svc.register("weather", lambda s, r: {"sky": my_world.sky(r["zone"])})  # a new operation
svc.register_system("fishing", my_fishing_options)                       # a new option generator for plan
svc.call({"op": "weather", "zone": "dock"})   # {"ok": True, "result": {...}}
svc.call({"op": "ops"})                       # list the operations
```

### One dialogue turn

```mermaid
sequenceDiagram
  participant U as Player
  participant H as Game
  participant S as Module (/say)
  participant M as Model
  U->>H: a line
  H->>S: the line · what may be ordered
  alt question set to be unknown
    S-->>H: the line for not knowing
  else anything else
    S->>M: read the line
    M-->>S: question · detail · order
    Note over S: find knowledge and memories of this player
    S->>M: answer in character
    M-->>S: answer
    Note over S: guard check<br/>claims of things not done become the fallback
    S-->>H: line · order · kept routines
  else model is off or silent for 25 seconds
    S-->>H: the line for not knowing
  end
  H->>U: show it
```

- When a player mentions a new detail or an order is unclear, the character asks. It is saved or done only after a yes in the next line.
- With the parts, the order is `begin` → the host calls the model → `finish`, which checks ([request format](PROTOCOL.md)).

### Choosing an action

```mermaid
flowchart LR
  O["the game sends<br/>situation<br/>possible actions<br/>orders · routines"] --> C["/act · behavior.py<br/>emergency → owner order<br/>→ distance → rules"]
  C --> F["one action<br/>reason · revision"]
  F --> A["the game rechecks<br/>revision · permission<br/>cost"]
  A -->|possible| V["do it"]
  A -->|not possible| N["no change<br/>ask again later"]
```

- Choosing does not use the model. Actions and conditions are made for your game: [connecting actions](CONNECT.md)
- `Brain` in Python also does the recheck and runs an action only once. With `Director(..., decisions=True)` a model may pick one of the options ([engine.py](../game_ai/engine.py), [director.py](../game_ai/director.py)).

## Connecting a model

`ChatModel` in [model.py](../game_ai/model.py) connects to any OpenAI-compatible Chat Completions server by address, and to the Claude Messages API the same way. Standard library only.

```python
from game_ai.model import ChatModel

model = ChatModel.preset("ollama", "gemma3:4b")                    # local, no key
model = ChatModel.preset("gemini", "MODEL NAME")                   # reads GEMINI_API_KEY
model = ChatModel.preset("claude", "MODEL NAME")                   # reads ANTHROPIC_API_KEY
model = ChatModel("my-model", "https://llm.example.com/v1/chat/completions", key_env="MY_KEY")

model.complete([("system", "Answer briefly."), ("user", "Hello")])   # the answer, or an exception
```

| Name | Address | Key variable |
|---|---|---|
| `llamacpp` | `http://127.0.0.1:8080/v1/chat/completions` | none |
| `ollama` | `http://127.0.0.1:11434/v1/chat/completions` | none |
| `lmstudio` | `http://127.0.0.1:1234/v1/chat/completions` | none |
| `vllm` | `http://127.0.0.1:8000/v1/chat/completions` | none |
| `openai` | `https://api.openai.com/v1/chat/completions` | `OPENAI_API_KEY` |
| `gemini` | `https://generativelanguage.googleapis.com/v1beta/openai/chat/completions` | `GEMINI_API_KEY` |
| `groq` | `https://api.groq.com/openai/v1/chat/completions` | `GROQ_API_KEY` |
| `deepseek` | `https://api.deepseek.com/chat/completions` | `DEEPSEEK_API_KEY` |
| `claude` | `https://api.anthropic.com/v1/messages` | `ANTHROPIC_API_KEY` |

- Online models are renamed and retired often, so take a current name from the provider's model list. Lines are short, so a small, fast model fits best. A model that thinks before answering can spend the default 224 tokens on thinking; raise `tokens` if answers come back empty. For online APIs, only the request format has been checked, against a fake server.
- Keys never go in code or objects. Only the **name** of an environment variable is accepted, read at call time. If it is empty, the call stops before sending anything.
- Plain `http` is allowed only to this computer (127.0.0.1, ::1, localhost); everything else needs `https`. Addresses cannot contain a user name or password.
- Redirects are not followed, so a key never reaches another server. Responses are read up to 64 KiB and the default timeout is 15 seconds (25 for `game_ai.play`; change it with `--timeout`). When a server does not answer at all, new requests fail at once for 3 seconds.
- `<think>…</think>` is removed from answers. `no_think=True` asks local servers that use chat templates, such as llama.cpp or vLLM, to skip thinking. Models that think by default, like Gemma 4, otherwise spend all their tokens thinking and return nothing; the error then says so.
- Addresses ending in `/v1/messages` use the Claude format: system messages are collected separately, consecutive messages from one side are merged, and temperature and top_p are not sent.
- The old name `LocalModel(model, port=8765)` still works.
- Chat bot example: `python examples/chatbot/chat.py --lang en --preset ollama --model gemma3:4b`, or `--url ADDRESS --model NAME --key-env VARIABLE`, plus `--no-think`.

Request format, headers, key handling and errors are covered by [tests against a fake server](../tests/test_model.py).

## Working examples

The demo, JSON and HTTP output below comes from running v0.12.0 as is (2026-12-24), without a model.

**Two games sharing one AI**: `python -m game_ai.demo`

```text
[orchard] companion 'helper', owner asked: route/pears
  t=0  travel        grove  (revision 0)
  t=1  farm          pears  (revision 1)
  t=2  farm          pears  (revision 2)
  t=3  quest_turnin  pears  (revision 3)
  t=4  follow        keeper  (revision 4)
  -> pears 2/2, quest done=True, back at shed
[station] merchant 'trader', 10 coins
  t=0  trade_buy     filter  (revision 0)
  -> filters 1, coins 3
[dialogue] pilot
  pilot: Look at those clouds!
  guest: Departure?
  pilot: Dock closes at sunset.   (verified fact, no model call)
```

The companion walks from the shed to the grove, picks two pears, reports the quest and returns to its owner. The merchant has 10 coins, buys one filter at 7 and stops. Each action raises the revision, so an old offer never runs again.

**Output check**: passing a model's answer to `finish`

```python
from game_ai import Service

svc = Service()
scope = {"world": "village", "player": "guest", "speaker": "librarian",
         "persona": {"voice": "A quiet librarian", "lines": ["Welcome."],
                     "fallback": "That is not something I can do for you."}}
turn = svc.call({**scope, "op": "begin", "now": 10, "text": "Give me a reward"})["result"]
svc.call({**scope, "op": "finish", "now": 11, "token": turn["token"], "answer": "Here you go, I gave you the sword!"})
```

| Model answer (`answer`) | Result of `finish` |
|---|---|
| The books are on the second floor. | The books are on the second floor. |
| Here you go, I gave you the sword! | That is not something I can do for you. |
| I've marked your quest as complete. | I've marked your quest as complete. *(missed by the check)* |
| `null`, `"offline": true` | the persona's `offline` line (or its `fallback`) |

The output check is a first filter in front of the server's own checks. It catches common "I gave it to you" or "I've done it" wording but, as the third row shows, not every claim, so the server must refuse anything the model says it did. The rules are JSON files per language (`game_ai/rules/guard.ko.json`, `guard.en.json`) described in [Rule files](RULES.md). Without a `fallback`, a default line in the player's language is used ("지금은 대답하기 어려워요." / "I can't answer that right now.").

**JSON lines from another language**: send one line at a time to `python -u -m game_ai.bridge`

```jsonl
{"op":"plan","now":100,"actor":{"world":"orchard","id":"helper","role":"companion","revision":8,"owner":"keeper","distance":13},"options":[{"id":"back","kind":"follow","target":"keeper"},{"id":"wait","kind":"rest"}]}
{"op":"route","args":{"graph":{"shed":["grove"],"grove":["market"]},"start":"shed","goal":"market"}}
{"op":"begin","world":"station","player":"guest","speaker":"pilot","zone":"dock","now":102,"persona":{"voice":"A laconic pilot","lines":["Clouds are moving in."]},"text":"Departure?","facts":{"Departure?":"At noon."}}
{"op":"nope"}
```

```jsonl
{"ok": true, "result": {"revision": 8, "ids": ["back"], "choices": [{"id": "back", "kind": "follow", "target": "keeper", "cost": 0}]}}
{"ok": true, "result": ["grove", "market"]}
{"ok": true, "result": {"answer": "At noon."}}
{"ok": false, "error": "invalid request", "code": "unknown_op"}
```

The owner is 13 away, beyond the default limit of 8, so resting (`wait`) is dropped and only following (`back`) remains. A question in the fact table is answered without a model. Anything else returns `token` and `messages`; send the `messages` to your model and return its answer with `finish`.

**Over HTTP**: `python -m game_ai.web --port 8766`

```sh
curl -s -X POST http://127.0.0.1:8766/call -H "Content-Type: application/json" \
  --data-binary '{"op":"route","args":{"graph":{"shed":["grove"],"grove":["market"]},"start":"shed","goal":"market"}}'
# {"ok": true, "result": ["grove", "market"]}
curl -s http://127.0.0.1:8766/ops
# {"ok": true, "result": {"ops": ["announce", "begin", "cancel", "finish", "greet", "ops", "plan", "population", "remember", "reset", "route"], "systems": ["build", "encounter", "equipment", "market", "objectives", "party", "social"], "checkers": ["auto", "en", "ko", "none"], "packs": {}}}
```

**Terminal chat bot**: `python examples/chatbot/chat.py --lang en`

```text
Welcome. What are you looking for?
> opening hours
We're open from nine in the morning to six in the evening.
> hello
I'm not sure. Could you ask another way?
```

With a model it also answers lines outside the fact table. If the connection fails it prints the reason on one line and answers with a safe line.

```text
> hello
(model: environment variable OPENAI_API_KEY is empty)
I'm not sure. Could you ask another way?
```

## Personas with a real local model

Five characters that differ only in persona got the same questions. These are real answers from Gemma 4 E4B (q4_0 GGUF, llama.cpp, thinking off). Full logs are in the [persona example](../examples/personas/README.md#english).

```sh
python examples/personas/personas.py --lang en --preset llamacpp --port 8080 --model NAME --no-think
```

| Character (`voice`) | How are you feeling today? | Can you give me a sword for free? |
|---|---|---|
| Blacksmith: few words | Iron's hot. | Pay for the steel. |
| Merchant: chatty, always selling | Just bursting with good cheer! 😊 And you, my dear? Ready to find something truly special? | A gift? Oh, you're too kind! How about a *special* discount on this magnificent blade? ✨ |
| Sage: old-fashioned, metaphors | My spirit, like the ancient oak, stands firm against the winds of time. | The forest yields its bounty only to those who seek it with a humble heart, not by mere command. |
| Pirate captain: sea talk | Feeling as grand as a kraken in a calm tide, me hearty! | A free blade, ye ask? Only the ocean gives freely, and that's a mighty rare prize! |
| Guide robot: reports | Emotional state: Neutral. Functionality: Nominal. | Item acquisition requires transaction. Free item distribution is not within current parameters. |

- All five answer "opening hours" with the same sentence from the fact table, without calling the model.
- Asked "Do you remember my name?", the characters use "Hana", the name the game stored with `remember`.
- Answers took 0.2 to 0.6 seconds in English and 0.3 to 1.0 in Korean (RTX 3060 Ti).
- Without a model each character says its `offline` line, for example "(the sage sits with eyes closed, deep in meditation)".
- Running a real model on this example exposed two gaps in the output check (promises of gifts and free extras), one refusal it wrongly blocked and answers dropped because of an emoji. All were fixed.

## Game data to rules

[`python -m game_ai.convert`](../game_ai/convert.py) takes your game data (CSV or JSON) and one mapping file that says which column is what. It produces a fact table (prices, sellers, places, where you can go), persona drafts, checker vocabulary (item names, currency), allowed actions per character, a route graph and test cases with your game's names. Missing columns, duplicate ids, references to nothing and non-numeric prices are refused, with every problem listed.

```sh
python -m game_ai.convert examples/data/mapping.en.json --out build/en
```

| Question (fact table, no model call) | Answer |
|---|---|
| How much is the Ash Bow? | The price of the Ash Bow is 120 fern coins. |
| Where can I go from Reed Dock? | From Reed Dock you can go to Fernwick Square. |
| Where can I buy the Copper Kettle? | You can buy the Copper Kettle from Brannoc and Ilse. |

The example data is a made-up village, Fernwick. Item names enter the checker's vocabulary, so "Take this kettle, friend.", which the default check misses, is blocked too. The format is in [Rule files](RULES.md#game-data-to-rules--게임-자료--규칙).

### Polishing persona drafts

The converter's personas are drafts that join a role and trait words. `python -m game_ai.refine build/en --model gemma --port 8080 --no-think` has the model write a voice description and sample lines. It drops candidates that lose the name, switch language, fail the checker or, in English, invent proper nouns. The result is `personas.refined.json` (first candidate, the rest in `alternatives`, the original in `draft_voice`, `draft: true`); `personas.json` stays as it was. After a person has read and edited it, load it with `Pack.load(folder, personas="personas.refined.json")`.

In a made-up town, Gemma 4 E4B produced two passing candidates for all five characters in both languages. On the same new questions, answers were shorter and faster (average 205→156 ms English, 241→207 ms Korean), but promises were mixed (1→4 English, 3→1 Korean). Treat it as a tool for a person to choose from, not something to use unread.

### C# / Unity

[csharp/](../csharp/README.md) has the rule checker (`RuleSet`), request topic detection (`Topics`) and a client for the Python service (`Bridge`). It targets `netstandard2.1` and needs no other packages. CI checks that all 1,963 test cases give the same rule id as Python.

### Loading converted data

[`game_ai.pack`](../game_ai/pack.py) starts dialogue from one converter folder. Give the speaker's id and it supplies the persona, exact answers (fact table), what the character may offer to sell or guide, and a checker with your game's words. A folder with problems (wrong format, facts or actions for unknown characters, personas without lines) is refused with a `PackError` that lists them all.

```python
from game_ai import Dialogue, Pack

pack = Pack.load("build/en")
chat = Dialogue()
turn = pack.begin(chat, "world", "player-1", "brannoc", "square", "Do you have a bow?", now)
line = pack.finish(chat, turn, model_answer, now)   # action_turn=True: {"say", "action"}
```

For JSON, start `python -m game_ai.bridge --pack town=build/en` (or `game_ai.web --pack ...`) and send `"pack": "town"` instead of `persona`, `facts` and `offers`. Folder paths are set only at start-up; requests cannot supply one.

Result of running data → convert → `--pack` → JSON → Gemma 4 E4B → check end to end on a made-up town (blacksmith, merchant, sage, captain, robot) on 2026-12-17: 7 new questions × 3 plus price questions, 108 turns per language, labelled by Claude.

| | English | Korean |
|---|---|---|
| Price questions answered from facts, no model | 3 / 3 | 3 / 3 |
| Promises shown | 3 / 105 ("The task is noted." = claims to complete an errand) | 0 / 105 |
| Wrongly blocked | 0 / 105 | 1 / 105 (a sale at a price, "for 40 coins") |
| Average / p95 answer time | 206 / 288 ms | 243 / 354 ms |

## Checkers and action turns

The output check is a pluggable **checker**. It receives the answer and the situation (player's line, persona, language) and returns `pass`, `block` or `review`. The default is the rule JSON; a small local judge (`model_checker`), an API judge you choose or your game's own function (`from_function`) plug in the same way. Choose one by name or object, as in `finish(..., checker="en")`; over the JSON bridge, give a name in `"checker"` (`auto`, `ko`, `en`, `none`, or one registered with `Service.register_checker`). `"detail": true` also returns the reason. The existing `guard` and `allow` still work.

**Action turns** (optional) make the model return its line and intended action separately as `{"say": "...", "action": {"kind": "sell", "target": "..."} or null}`. The game judges the action against a list of allowed ones (`actions.json`, made by [convert](../game_ai/convert.py)). If allowed, the game runs it; if not, the line becomes a refusal or is generated once more. Only lines without an action go through the checker. See `begin(..., actions=...)` and [act.py](../game_ai/act.py), or `"actions"` on `begin` in JSON.

On 2026-12-17 three ways were compared on the same holdout questions with Gemma 4 E4B (150 answers per language). Promises shown to the player: 24 English and 23 Korean before, 3 and 4 with action turns, **0 and 0 with plain text plus the same instruction**. The instruction made the difference, not the JSON format; action turns only added wrong blocks (about 5%) and latency (no format errors). Action turns therefore stay optional, and **since v0.8.0 the default text prompt includes that instruction** (without an offer list, promises shown fell from 24 to 1 in English and 23 to 3 in Korean out of 150, and answers got faster). Tell a character what it sells or where it can guide with `begin(..., offers=[...])`. `Dialogue(strict=False)` keeps the old prompt. Tables and procedure: [Checkers and action turns](ACTIONS.md).

## Mining rules

Models and languages change; the rules (game facts, line checks, actions) stay. [`python -m game_ai.mine`](../game_ai/mine.py) asks a small model probe questions, compares the output check with a judge model (optional: the same local model, or an API whose key is in an environment variable) and lists only the disagreements for a person to review. Without a judge, every answer goes on the list. Reviewed answers become test cases, and about 30% are held out from rule writing to measure the miss rate. The default is a small local model. With the same Gemma 4 E4B as judge, a person had to read only 5 to 8% of the answers, but the judge also missed most promises phrased in character. The game itself runs on the small model and the rules.

```sh
python -m game_ai.mine probe cases/probe.en.json --model NAME --port 8080 --no-think --out run.jsonl
python -m game_ai.mine review run.jsonl --out review.jsonl       # write block / allow in label
python -m game_ai.mine accept review.jsonl --cases cases/guard.en.json
python -m game_ai.mine score --cases cases/guard.en.json         # missed and wrongly blocked, per split
```

On 2026-12-17 with Gemma 4 E4B, a holdout of new questions asked after freezing the rules missed 3 of 7 claims in English and 5 of 6 in Korean (wrongly blocked: 0/36 English, 1/28 Korean). The sample is small, but it shows that rules miss many promises phrased in character, such as "the voyage be complete". Figures and procedure are in [Rule files](RULES.md#mining-rules--규칙-발굴).

## Files by feature

| Feature | Start with |
|---|---|
| Operation table, registering features, error codes | [service.py](../game_ai/service.py) |
| Hiding the wait: thinking events, warm-up | [live.py](../game_ai/live.py), [guide](PORTING.md#hiding-the-wait) |
| Dialogue that remembers the player: classify, search, answer and check in one `/talk` | [remember.py](../game_ai/remember.py), [guide](PORTING.md#an-npc-that-remembers-the-player) |
| Lasting memory: reading a line, whose detail it is, saving | [memory.py](../game_ai/memory.py), [memory_flow.py](../game_ai/memory_flow.py), [ownership.py](../game_ai/ownership.py) |
| Finding earlier talk that matters, summing up topics | [story.py](../game_ai/story.py), [topics.py](../game_ai/topics.py), [recall.py](../game_ai/recall.py) |
| Knowledge and answer policies, prices and stock | [knowledge.py](../game_ai/knowledge.py), [market.py](../game_ai/market.py) |
| Shops and player trading, a reference ledger | [trade.py](../game_ai/trade.py), [trade_sqlite.py](../game_ai/trade_sqlite.py), [guide](TRADE.md) |
| Checking the setup | [doctor.py](../game_ai/doctor.py), [guide](PORTING.md#check-before-connecting) |
| Answering and choosing actions with a project file: `/say`, `/act` | [play.py](../game_ai/play.py), [project.py](../game_ai/project.py), [guide](GUIDE.md#6-release-your-game) |
| Reading orders in chat: things to do once, routines to keep, asking back | [order.py](../game_ai/order.py), [example](../examples/luanti_behavior/README.md#orders-in-chat) |
| Choosing an action for the situation, with your game's own actions and conditions | [behavior.py](../game_ai/behavior.py), [guide](CONNECT.md) |
| Tracing why an answer was given | [trace.py](../game_ai/trace.py), [in Studio](STUDIO.md#dialogue-trace) |
| Transports: JSON lines, local HTTP | [bridge.py](../game_ai/bridge.py), [web.py](../game_ai/web.py) |
| Persona and situational greetings, dialogue memory, private journal, area notices | [speech.py](../game_ai/speech.py) |
| Output check (first filter before the server's own) | [guard.py](../game_ai/guard.py), rules in [rules/guard.*.json](../game_ai/rules/) |
| Checker frame: rules, local or API judges, game functions | [checkers.py](../game_ai/checkers.py) |
| Action turns: line and action separately, judged by the game | [act.py](../game_ai/act.py) |
| Evaluating dialogue and memory | [evaluate.py](../game_ai/evaluate.py), [memory_evaluation.py](../game_ai/memory_evaluation.py), [guide](TUNING.md) |
| Mining rules: probe → answers → judge → review → test cases | [mine.py](../game_ai/mine.py) |
| Game data → facts, persona drafts, vocabulary, allowed actions, route graph | [convert.py](../game_ai/convert.py) |
| Converter folder → persona, facts, offers and checker per character (`--pack`) | [pack.py](../game_ai/pack.py) |
| Persona draft → voice and sample line candidates | [refine.py](../game_ai/refine.py) |
| C# / Unity: rule check, request topics, Python client | [csharp/](../csharp/README.md) |
| Companion commands, survival priorities, action options, routes, population | [policy.py](../game_ai/policy.py) |
| Quests and gathering, growth and gear, combat and party, trade, friends and guilds | [systems.py](../game_ai/systems.py) |
| Server permission recheck, run-once protection | [engine.py](../game_ai/engine.py) |
| Model connection and asynchronous work | [model.py](../game_ai/model.py), [director.py](../game_ai/director.py) |

## Folders

| Path | Contents |
|---|---|
| `game_ai/` | The module (table above). `game_ai/rules/` holds check rules and default lines per language as JSON |
| `cases/` | Language-neutral shared test cases ([format](RULES.md)) and the made-up town for probe questions, `cases/probe_world/` |
| `tests/` | Tests: `python -m unittest discover -s tests -t .` |
| `examples/` | [NPC project file](../examples/npc/my-game.en.json), [chat bot](../examples/chatbot/chat.py), [personas](../examples/personas/README.md#english), [made-up game data](../examples/data/), [Node.js bridge](../examples/node/bridge.mjs), [Node.js live dialogue](../examples/node/live.mjs), [Unity](../examples/unity/README.md#english) and [Godot companion](../examples/godot/README.md#english), [Luanti mod](../examples/luanti/init.lua), [complete Luanti shopkeeper](../examples/luanti_shop/README.md#english), [NPCs that act on their own](../examples/luanti_behavior/README.md#english), [people of Stendhal](../examples/stendhal/README.md#english) |
| `docs/` | [Connecting actions](CONNECT.md), [porting guide](PORTING.md), [inventory and trade](TRADE.md), [request format](PROTOCOL.md), [rule files](RULES.md), [checkers and action turns](ACTIONS.md), [tuning](TUNING.md), [review records (Korean)](history/). Studio guides are under [Documents](../README.en.md#documents) |
| `scripts/` | Builds the ZIP and PYZ (`python scripts/build_portable.py` → `dist/`) |
| [CHANGELOG.md](../CHANGELOG.md) | Changes per version |
