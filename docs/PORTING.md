# Adding AI to your game server

[한국어](PORTING_KO.md)

A [shared module](../game_ai) that runs on the Python 3.10+ standard library. It supplies rules for choosing the next action (moving, talking, trading and more) and the steps to connect them to a server. Characters, physics, UI, rewards and dungeon rules remain the game server's job.

If you only want NPCs that talk, [Start in three minutes](../README.en.md#start-in-three-minutes) is the easiest way. This guide is for connecting from your own server, or adding actions and trade.

## Try it first

Run from the repository root. No model or database server is needed.

```sh
python -m game_ai.demo
python -m unittest discover -s tests -t .
python -m game_ai.evaluate game_ai/sample.jsonl 0.7
```

[Orchard and Station](../game_ai/demo.py) share one Brain. On the farm, a companion leaves the shed, picks two pears, reports the quest and returns. At the station, a merchant with a budget of 10 buys one filter at 7 and stops spending. Item and map names exist only in the example.

### Moving it to another project

`python scripts/build_portable.py` creates `dist/game-ai.zip` and `dist/game-ai.pyz`. For a Python game, unpack the ZIP and import `game_ai`. From another language, run `python -u dist/game-ai.pyz` as a child process and exchange JSON one line at a time. Both need Python 3.10 or later. Run the [Node.js example](../examples/node/bridge.mjs) from the repository root with `node examples/node/bridge.mjs`.

## The two functions your server supplies

1. `observe(world, actor)` returns the Actor read by the server and the Options possible now. Keep world and character ids separate. Never take permission, cost, reservation holder, expiry, owner or goal straight from client input.
2. `apply_if_current(world, actor, revision, op)` checks the state version and permission again inside the server's lock or transaction. It verifies target, trade partner, slot, cost, cooldown and party state, runs the action exactly once and raises the version. On failure it returns False and changes nothing. Invalidate old offers when a character leaves the world, reconnects or an id is reused.

```python
from game_ai import Brain
from game_ai.demo import Station

host = Station()
brain = Brain(host, ttl=3, critical_hp=0.25, follow_distance=8)
offer = brain.plan("station", "trader", now=0)
assert brain.commit(offer, now=1)
assert not brain.commit(offer, now=1)  # the same trade cannot run twice
```

Time is in seconds. Stored notes use the server's Unix time. Convert intervals to your game's tick. An Option's id must be unique within its offer. Keep real arguments and Offers on the server and send the model only the choices. HP runs from 0 to 1; the game defines the unit of distance. Candidates are narrowed in this order: avoiding danger and recovering, verified owner commands for companions, distance to the owner, goals, then general score. With no way to recover, it does not fall back to a dangerous ordinary action.

## Where each feature connects

| Area | Shared code | What your game supplies or runs |
|---|---|---|
| runtime, planner | engine.Brain, Actor, Option, Director | spawning and removal, session ownership, versions, executor |
| companion | owner, issuer, command, follow, assist, preferences | ownership database, companion settings UI, owner-only commands |
| player, persona | goal and preference scores, Persona and Cue | virtual players' names, routines and leanings, results of actions |
| population | population shares remaining capacity between areas | online count, spawn points, safe times to leave |
| navigation, travel, service | route, objectives and movement options | allowed one-way paths, travel cost, collision, portals and real movement |
| combat | encounter, options to recover, retreat, assist and summon | valid targets, range, hit checks, animation, skills |
| build, inventory | build, loadout, slot and budget checks | class growth tables, gear comparison, real upgrades, equipping and consumption |
| quest, farm | Objective and objectives choose prerequisites, start, progress, gathering, completion | quest counters, reward transactions, confirmed progress |
| party | party_stage assigns roles; reservation, reward and raid options | each dungeon's stages, entry, puzzles, reward ownership |
| guild, friend | social: hours, invitations, contribution limits, guild choice | relationship database, blocking and consent, recruiting channels, settlement |
| fm, market | market, merchant-only options and stock goals | order expiry, price data, opening shops and real exchange |
| npc | Dialogue.greet, begin, finish, cancel, reset | who can be talked to, input box, shops, existing quest UI |
| llm | ChatModel (local server, external API, Claude), Workers, poll, split, direct fact answers and check functions | vocabulary, aliases, search index, quality rules per language, running the model |
| journal, notice | remember, announce, news: memory, private journal, area notices | events that may be public, TTL, area and audience |
| ops | Audit rolling totals | operator alerts, report review, exporting metrics |

Game content, language-specific knowledge indexes and admin screens are not included. Verify results in a read-only observing mode before enabling actions.

## Dialogue and memory

```python
from game_ai import Dialogue, Persona, Cue

d = Dialogue()  # pass a server-only SQLite path to persist
p = Persona("post", "A brief, polite courier", ("May I check the recipient's name first?",),
            cues={"today": "Did today's delivery go well?"})
key = ("world-a", "user-17", p.id)
d.remember(key, "interest", "stamps", 100)
d.announce("world-a", "dock", "The ferry has arrived", 200)
opening = d.greet(*key[:2], p, 101, Cue(today="delivery-8"))
turn = d.begin(*key[:2], p, "dock", "ferry time", 102,
               opening=opening, facts={"ferry time": "It leaves at two in the afternoon."})
assert d.finish(turn, None, 102) == "It leaves at two in the afternoon."
d.reset(key)
d.close()
```

- For objects, set kind to object; None means "carry on with the original behaviour". The game decides whether something can be talked to. Do not mix lines from several roles in one list.
- Ordinary openings avoid recent lines. Situational topics appear once in four by default, and the same kind only every twelve. The first reaction to something finished today or to growth is exempt. Give today, growth and progress ids a string that identifies the event, and do not pass old lists of completed things. Fame thresholds default to 100 and -10.
- Recent exchanges stay in memory: six pairs for 1,800 seconds by default. Returning to the same character shows the last answer again. SQLite keeps only summaries the server passes to `remember`, at most 12. They last 30 days by default; expired rows are left out of lookups and removed at the next save. Journals and rumours sent by the server live in a separate in-memory queue. `reset` clears that dialogue and its summaries, not the original events or notices.
- `facts` is a dictionary of questions and answers confirmed by the server. If you need automatic search, let the host verify results before adding them. An exact question match does not call the model. Differently worded questions show related facts to the model, so put only one kind of number in a sentence (the model swaps price and stock when they are mixed). Everything else is checked for length, control characters and repetition; use `allow` on `finish` to check your game's own facts and banned words too. Escape the client's display markup separately.
- A later request in the same dialogue invalidates the earlier result. Call `cancel` when the window closes, the player moves or logs out, and check the session again right before sending. Manage state on one adapter thread and do potentially slow database writes outside the game tick.

## Adding features and using it outside games

Every feature is a named operation on [Service](../game_ai/service.py). Python calls, JSON lines ([bridge](../game_ai/bridge.py)) and local HTTP ([web](../game_ai/web.py)) all go through `Service.call()`, so a feature registered once works in all three.

```python
from game_ai import Service
from game_ai.policy import Option

svc = Service("ai.db")                     # keeps approved notes in a file
svc.register("shop_hours", lambda s, r: my_shop.hours(r["shop"]))
svc.register_system("fishing", lambda actor, args: [Option("fish/" + args["spot"], "farm", args["spot"])])
svc.call({"op": "ops"})                    # lists operations and plan generators
```

- A handler takes `(service, request)` and returns a value that converts to JSON. For bad input raise `ValueError` or `ServiceError("code")`; every transport then returns the same error code.
- Without a game (chat bot, Discord bot, web support), use only the dialogue operations: world is the server or channel, player the user, speaker the bot's name. Replace `input()` and `print()` in the [terminal chat bot](../examples/chatbot/chat.py) with your service's message handling.
- Model answers pass the default checker ([guard](../game_ai/guard.py)). In Korean and English it blocks claims of things the bot cannot do ("I gave you the sword") and passes ordinary lines ("I'll show you"). Add your game's nouns with `make_guard("en", ["amulet"])`, or replace it with `Dialogue(guard=...)` or the `guard` value on `finish`.

## Hiding the wait

```sh
python -m game_ai.web --model-url http://127.0.0.1:8080/v1/chat/completions --model gemma --no-think
```

**Thinking events**: send `POST /talk` the same content as `begin` and the server sends events (SSE) in this order.

| Event | What the game does |
|---|---|
| `thinking_start` | Start a nodding animation or a `...` bubble |
| `thinking_end` | Stop it. Always arrives exactly once, even on failure or cancellation |
| `done` | Show `answer`. `status` and any allowed `action` come with it |
| `cancelled` | The player said something new and this answer is no longer needed. Show nothing |
| `error` | Handle it by `code` |

Questions answered straight from the fact table send only `done`. If the model does not respond, the NPC's fallback line arrives as `done` (`status` is `model_error`). Dropping the connection cancels that dialogue. For engines that cannot read a stream, send `"stream": false` to get the answer at once, and start the thinking animation in the game the moment the player speaks.

**Warm-up**: when a player approaches an NPC, send `POST /warmup` the same content without `text`. It returns at once and feeds the NPC's setup to the model in the background. With a long setup (200 sentences) on local Gemma 4 E4B, the first answer dropped from 0.92 to 0.41 seconds. Short setups do not benefit and are skipped automatically.

| Response | Meaning |
|---|---|
| `started` / `fresh` | Started / already done within 2 minutes |
| `short` | The setup is too short to benefit |
| `busy` | A player is waiting for an answer. Call again shortly |
| `remote` | Skipped, because an external API charges per call |

Change the minimum length with `Live(warm_min=...)`. On a very slow PC, lower it and measure.

If you have your own dialogue process that calls the model several times, such as memory search, connect it with `Live(service, model, reply=your_function, prompts=function_returning_prompts_to_warm)`. Event order and cancellation stay the same.

Streaming the text as it is generated is deliberately left out. Lines the check would block would appear first, and since answers are one line it gains only 0.16 seconds.

Connection examples: [C# and Unity](../csharp/README.md), [Node.js](../examples/node/live.mjs), [Luanti](../examples/luanti/init.lua). The [Luanti shopkeeper](../examples/luanti_shop/README.md#english) is a complete example with dialogue, memory approval and checked trades. For NPCs that already have a script of their own, see the [Stendhal example](../examples/stendhal/README.md#english).

## An NPC that remembers the player

Just name the details to remember. The game still calls only `/talk`; the server classifies the line, finds earlier stories, checks stored values and matches the character's voice.

```sh
python -m game_ai.web --db memory.sqlite --model-url http://127.0.0.1:8080/v1/chat/completions --model gemma --no-think --fields "hometown,job,pet name,nickname"
```

In Python: `Live(memory_service("memory.sqlite"), model, fields=["hometown", "job"])`. Pass a settings file with aliases and endings as `--fields @memory-fields.json`; Studio writes it from **기억 관리 → 대화 추적 → 항목 파일 내보내기** (Memory → Dialogue trace → Export field file). To use different field names per language, put `"fields": ["고향", "직업"]` in the request.

When the player tells something new, `done` includes `memory`.

```json
{"answer": "So you come from Bristol!", "status": "said", "memory": {"label": "hometown", "value": "Bristol", "saved": false, "token": "..."}}
```

| `--save` | Behaviour |
|---|---|
| `ask` (default) | Saved only when the game approves through `POST /memory`. Ask the player "Shall I remember that?" or approve by your own rules |
| `talk` | The NPC asks in its own voice, "May I remember that, love?", and the player's next line decides. The game needs no approval button or command |
| `auto` | Saved at once. Simplest, but misheard lines may be saved too |
| `off` | Saves nothing new and uses only values already stored |

With `talk`, the reply that asks carries `ask` (`label`, `value`) in `done`. An assent such as "sure" saves the value, the NPC says it will remember, and that reply has `memory.saved` set to `true`. A no, no answer within 3 minutes, or talk of something else saves nothing. If the player only says that something changed, the NPC asks what it is now. When one line holds both a new detail and a question, the question is answered and nothing is asked; the game can still approve with the `token`, as in `ask`. The turn that answers may cost one or two more model calls.

If a change was noticed but its new value is uncertain, `memory.value` is an empty string. Ask the player and send the value along with `approve`, as in `"value": "the Iron Drum band"`. Approving without a value is refused as `rejected`; to erase the old value use `forget`. Values are stored as spoken, so to drop "district" from "Lime district", list it under `suffixes` in the settings file. Until then the NPC says it does not know rather than giving the old value. New values are not used before approval either, so it feels most natural to ask right after the line.

`POST /memory` takes `world`, `player`, `speaker` and `op`: `list` (stored and waiting), `approve` or `reject` (`token`), `forget` (`label`), `reset` (delete everything). Let players see and delete their own memories. Stored values disappear after `--keep-days` (30 by default).

Memories are separate for each pair of player and NPC. A value is only the player's claim, so never use it to decide rewards or permissions. Requests with `pack`, `actions` or `offers` are currently handled without memory.

If several players talk at once, give the model server more slots. For llama-server that is `-np 4 -c 12288` (3,072 tokens each). With Gemma 4 E4B on an 8 GB card and four players talking at once, the average fell from 2.3 to 1.7 seconds for about 180 MiB more video memory. Raise `-c` too if personas are long. With parallel slots the model occasionally judges the same line differently.

When a player tells something new, the NPC acknowledges it in its own voice instead of saying "I don't know". In the rare case where the voice cannot be applied, it repeats the player's value and `status` is `memory_heard`.

When unsure, the NPC asks back once in its own voice. In Korean, some names can be spelled two ways from one sentence ("봄" or "봄이"); one spelling is stored and the NPC asks which is right. It also asks what the player means when a question about themselves is unclear. Such answers carry `ask` (`label`, `options`), and the player's next line within 3 minutes is read as the reply. It never asks twice in a row. The question follows the personality, job and habits in `voice` and `lines`, so two or three lines typical of the character make it more distinct. Name checks apply only to Korean fields ending in "이름" (name).

`facts` in `/talk` are pairs of question and answer. A fact that shares a word with the player's question is found at once. When none does ("where can I lie down?" ↔ "sleep"), the model is asked only for the number of the fact that fits, so it cannot make one up. That one extra model call adds about 0.4 to 0.9 seconds (also to small talk phrased as a question), and it happens only in `/talk` with memory on and at most 60 facts. With more, send just those that suit the place or the NPC.

Name fields with the words players really use. On ten kinds of field it had not seen before, about 97% of memory questions were answered correctly. On a set of only hard, roundabout questions ("If someone wanted to invite me, which organisation should they write to?") it was about 85%; the rest got "I don't know", a question back or, rarely, a different field. For values that matter, showing `list` from `/memory` on screen is more reliable.

### Check before connecting

Take the command you will start the server with, change `web` to `doctor` and run it first.

```sh
python -m game_ai.doctor --db memory.sqlite --model-url http://127.0.0.1:8080/v1/chat/completions --model gemma --no-think --fields "hometown,job" --players 4
```

It checks Python, the port, the memory file, the model connection and speed, Korean answers, memory reading, long prompts and simultaneous dialogue, and says how to fix each problem. It makes about sixty short model calls, which a paid API will charge for. The exit code is 1 if there is a problem. `--json` prints one JSON object per line.

### Which model fits

The same 240 Korean and English turns, run once per model (2026-12-23, `--save auto`, llama.cpp Q4, 8 GB graphics card, four players at once). The rules were tuned on this material, so expect slightly lower figures on new dialogue.

| Model | Memory questions Korean / English | New details saved Korean / English | Wrongly saved | Answer time typical / slow (p95) | Advice |
|---|---|---|---|---|---|
| Gemma 4 E4B | 49/50 · 46/51 | 16/16 · 14/15 | 2 | 1.7 s / 3.0 s | Recommended default |
| Qwen3.5-4B | 41/50 · 46/51 | 15/16 · 13/15 | 2 | 2.4 s / 4.3 s | Usable. Weaker at Korean memory and at telling comparisons about other people apart |
| Phi-4-mini | 22/50 · 29/51 | 5/16 · 8/15 | 2 | 0.9 s / 1.6 s | Not supported. Misses about half of the memories |

Check any other model with `doctor` first. It has the model read 18 Korean and English test sentences and marks `기억 읽기` (memory reading) as `주의` (caution) if the model does not suit. Size alone is no guide: all three have roughly 4 billion parameters.

### Seeing why it answered that way

During development only, add `--trace` to the server and `"trace": true` to a `/talk` request; `done` then includes `trace`. `why` says what the answer was based on and what to change, `source` is the kind of evidence, and `steps` shows how the raw model answer became the line shown. It contains what the player said and stored values, so never enable it on a live server. To check without a game, use [Studio's dialogue trace](STUDIO.md#dialogue-trace).

## Choosing a model, and servers in other languages

Pass Brain and Dialogue to [Director](../game_ai/director.py). Without a model it uses rule choices and prepared lines. To use one, pass an object such as `game_ai.model.ChatModel.preset("ollama", "model name")`. Presets are llamacpp, ollama, lmstudio, vllm, openai, gemini, groq, deepseek and claude; for any other OpenAI-compatible address use `ChatModel("name", "https://.../v1/chat/completions", key_env="KEY_VARIABLE")`. Keys are read from the environment at call time. The old `LocalModel("name", port=8765)` still works. Running the model server and its cost are the host's responsibility. The model chooses actions only with `decisions=True`. Dialogue and decisions use separate workers. The default decision interval is 5 seconds.

Keep the job returned by `begin_action` or `begin_reply` and call `finish_action` or `finish_reply` on a later tick. For an action, None means still waiting and False means discarded. A dialogue result is (finished, line to show); a finished None is not shown. Results after the time limit are ignored. On shutdown call `Director.close` and `Dialogue.close` separately. A thread waiting on the model may live until the HTTP time limit.

For servers that cannot embed Python, use [JSON lines](PROTOCOL.md). Start by only logging decisions, check duplicated quantities, stale answers and cancelled sessions on one map, then allow execution. See also [what has been verified and how to tune](TUNING.md).
