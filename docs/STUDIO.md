# Portable AI Studio: the expert guide

[한국어](STUDIO_KO.md) · **New here? Start with the [step-by-step guide](GUIDE.md).** This one explains the features of the expert version one by one.

The first screen is in English or Korean; switch at the top right. The advanced screens are in Korean. This guide shows each label as it appears, in bold, with its meaning in brackets the first time a section uses it. NPC lines, knowledge and memories can be in Korean or English.

Studio is a program for Windows 10 and 11. It is a separate convenience tool in preparation and is not part of this repository. A finished game needs only the free module from this repository.

The Python examples in this guide show how to use an exported project **with the free module**. They work on computers without Studio.

## The easy version

Describe a character in one line on the left, edit it in the middle and talk to it on the right. Changes are saved by themselves.

- **What they know**: one per line, such as `torch price = 7 gold`. The character finds it even when players ask in other words, and tells it in their own voice.
- **More**: which details to remember about players. The character asks before remembering. Leave it empty to remember nothing.
- **Add to your game**: copy the code. The game sends `npc`, `player` and `text` to `POST /say` and gets the line as text. For values that change, add `"facts": {"torch price": "9 gold"}` to a JSON body. `npc` is a name or an id.
- A mistake comes back with a status other than 200 and a text that says what to fix. When a player speaks again before the answer, the earlier request ends with an empty text.
- While the model is off, characters answer with **When they do not know**.
- **Save the file for release**: with this file, a finished game gets its answers [without Studio](GUIDE.md#6-release-your-game).
- `/say` works only on the computer running Studio. To call from elsewhere, or to let the game approve what is kept, use [game_ai.web](PORTING.md#an-npc-that-remembers-the-player).

## Switching to the expert version

Switch between **Easy** and **Expert** at the top right (쉬운 버전 | 전문가용). Both edit the same characters, and what you changed is saved when you switch. Within the expert version, press **저장** (Save) for the game to use a change. The expert version is in Korean only.

Open **무엇을 하고 싶나요?** (What do you want to do?) above the chat to jump to the right screen. Answer policies, products, outside sources, filter rules, and the fields and aliases for memory all apply to the `/say` calls from your game. For prices by level, send the player's level too, such as `"level": 30`. In `/say`, **제한형** (limited) also finds your fact behind a differently worded question and says it does not know only when none fits. **엄격형** (strict) reads out your answer only when the question matches the registered one. Behaviour patterns do not go through `/say`; connect them with a [game adapter](#connecting-a-python-game-adapter).

## Your first rule test

1. Next to the test chat choose **예시 응답** (Sample response). This mode sends nothing to a model.
2. Choose the **거르개 규칙** (Filter rules) tab on the right. Compare the raw answer about the price of a cloak with the line that replaced it. The sample rule blocks a certain phrase; it does not verify the real price.
3. Switch that rule off. The same raw answer is checked again, so you can compare the last verdict with the current final line. The chat history does not change.
4. Edit the raw answer and press **원답 재검사** (Recheck raw answer). Your rules run in list order and ignore English letter case. If none match, the engine's default Korean and English check runs. The engine first refuses empty answers, forbidden characters and anything over 160 characters.
5. Create a character with **NPC 추가** (Add NPC). Name, role and voice go into the system prompt. The greeting and fallback line are trusted as written, so review them yourself. A rule can apply to everyone or to one character.

## Local model

Enter the port and model name of an OpenAI-compatible chat server you run separately. If the first screen found a model, they are already filled in. **연결 시험** (Test connection) sends one short request; if it succeeds, Studio switches to local model mode and clears the dialogue. The model receives the greeting and up to six recent pairs of questions and final lines. Changing the NPC or response mode clears the dialogue. Times shown are processing times on the Studio server; rechecking a raw answer includes no model time.

## Saving and moving projects

- Click the project name at the top to create, duplicate or open projects. Saving is manual. If another window changed the same saved project first, yours will not overwrite it.
- Projects are stored in `.portable-game-ai/studio/projects.sqlite3` under your home folder. **Help → Open the project folder** takes you there, and the folder stays when you uninstall Studio. Raw answers and chat history are not stored in the database.
- JSON export writes the current settings to a file. Importing creates a separate unsaved project. A project holds up to 100 characters and 100 rules.
- Project files contain model settings, personas and rules, so review them before sharing. This is a local tool for one user; do not expose it on a public server.

## Using an exported project

`game-ai-studio/1` is Studio's project format. It differs from the `convert` folder that `--pack` reads. This example loads the first character and its checker without the Studio server.

```python
import json
from contextlib import closing
from pathlib import Path
from game_ai.speech import Dialogue
from game_ai.project import character

project = json.loads(Path("studio-project.json").read_text(encoding="utf-8"))
npc, checker = character(project, project["npcs"][0]["id"])
with closing(Dialogue()) as chat:
    turn = chat.begin("sample", "guest", npc, "town", "How much is the cloak?", 0,
                      opening=npc.lines[0])
    result = chat.settle(turn, "The cloak is 50 gold.", 1, checker=checker)
    print(result.line, result.status, result.verdict)
```

To use it in a game, your host must pass the checker as shown. The editor does not change game state or deploy to plugins. This example only checks lines; to apply knowledge as well, use the example further below. Action settings, batch evaluation and remote API authentication are not included.

## Knowledge quick start

1. In **지식 관리 → 지식 추가** (Knowledge → Add knowledge), choose the subject and who it applies to, then enter a question and answer. For the same question, an NPC's own entry beats a shared one.
2. In the **지식** (Knowledge) tab on the right, choose price, stock and sellers, places and routes, quests, lore or other. Turn on the NPC-specific setting to adjust that subject for this NPC only. Turning it off deletes the exception and returns to the shared setting.
3. Enter a question under **조회 시험** (Lookup test). Without calling the model it shows the subject detected, the policy applied, the source, and the matching question and answer. The subject buttons change what you are editing; they do not force the test question's subject.
4. **목록 열기 → 대화 시험** (Open list → Dialogue test) puts the chosen question in the input box. Send it to see the final line after filtering. In sample mode only the generated part is replaced with sample text.
5. When satisfied, press **저장** (Save) at the top. The project JSON holds questions, answers and settings, but not the contents or paths of external sources.

| Answer policy | Question matches | Only related evidence | No evidence |
|---|---|---|---|
| Free (자유형) | generate | generate | generate |
| Reference (참고형) | direct answer | generate with the evidence | generate |
| Limited (제한형) | direct answer | asked to answer within the material | fallback line |
| Strict (엄격형) | direct answer | fallback line | fallback line |

Direct answers pass the output check too. If an external source is needed but cannot be read, the NPC's fallback line is used. A direct answer is used only when the questions are equal after tidying letter case, repeated spaces and final punctuation. For other questions, up to three entries in the same subject that share words are used as reference.

In new projects, price, stock and sellers, and quests are strict. The sample village keeps price on reference so you can test rules. Older first-version projects use free, which preserves their behaviour.

**Important**: automatic classification uses the subjects of registered questions plus Korean and English keywords. Mixed intents or unusual wording may land in another subject, and strict applies only to questions classified into that subject. To block every unregistered question, set every subject, including other, to strict. Limited does not guarantee that generated answers are true.

## Importing

A sample CSV is available under **지식 관리 → 파일 가져오기** (Knowledge → Import file). Files are UTF-8 up to 256 KB, a project holds up to 1,500 rows of knowledge, and the whole project JSON may be 384 KB. A question is one line of up to 120 characters and an answer one line of up to 160. These three formats describe the same entry:

```csv
kind,scope,question,answer
price,*,How much is a torch?,A torch is 7 gold.
```

```json
[{"kind":"price","scope":"*","question":"How much is a torch?","answer":"A torch is 7 gold."}]
```

```xml
<facts><fact kind="price" scope="*" question="How much is a torch?" answer="A torch is 7 gold."/></facts>
```

- `question` and `answer` are required. `kind` is price, stock, place, quest, lore or other. `scope` is an asterisk for shared or an NPC id. Omitted columns use the defaults on the import screen.
- The converter's `game-ai-facts/1` JSON also works. NPC ids missing from the project are mapped on screen. Existing questions are kept by default; choosing replace updates the answer and subject of rows with the same target and question. If a file repeats a question for one target, clean it up first.

## External sources

These work only if you name local files when starting Studio. Each option can be used alone.

```powershell
& "$env:LOCALAPPDATA\Programs\Portable AI Studio\Portable AI Studio.exe" --knowledge-db shop.sqlite --live-file snapshot.json
```

- **SQLite, read-only**: reads the four columns of the table `facts(kind, scope, question, answer)` with a fixed query.
- **Plugin JSON**: rereads, on every lookup, a file another program keeps up to date in the JSON format above. Write the finished version to a temporary file and replace it atomically. Studio does not judge its modification time or age.
- One source is used per subject. NPC ids in external sources must match the project JSON. Their questions need automatic classification before lookup, so have the host set the subject when it is ambiguous.

## Applying knowledge policies without the Studio server

```python
import json
from pathlib import Path
from game_ai.project import preview

project = json.loads(Path("studio-project.json").read_text(encoding="utf-8"))
request = dict(npc=project["npcs"][0]["id"], text="How much is a torch?", category="price")
result = preview(project, request)
print(result["knowledge"], result["final"])
```

If the host knows the subject, pass `category` as above; otherwise it is detected. The generation route calls the model, so a local server is needed. Pass external sources with `preview(project, request, sources={"sqlite": "shop.sqlite", "live": "snapshot.json"})`.

## Behaviour pattern editor

1. Open **행동 패턴** (Behaviour patterns) and choose an NPC. Pick an action role: villager, merchant, companion or adventurer. It is independent of the job described for dialogue. The villager sample shown at first enters the project only when you press **이 패턴 적용** (Apply this pattern) or edit a rule. Changing role replaces the rules with that role's defaults.
2. With the default villager, press **평상시** (Ordinary). The player is 2 tiles away, so greeting is chosen. Press **실행 가정** (Assume it ran) and it will not greet again for 30 seconds. Press **+30초** (+30 s) or change the distance to 5 tiles to compare. Confirm numbers with Tab.
3. **규칙 추가** (Add rule) takes a name, action and cooldown. A rule can have up to eight conditions, requiring all or any of them. A rule without conditions is always a candidate. New rules go in front of any enabled unconditional wait rule.
4. Reorder with the arrows and switch single rules off with **사용** (Enabled). **편집 → 복제** (Edit → Duplicate) inserts what you are editing as a new rule. The limit is 50 per NPC. Undo covers the last 30 steps while you edit the current NPC and is lost when you switch NPC or remove the pattern.
5. Under **플러그인 지원 행동** (Actions the plugin supports), switch an action off to test what happens when it is not offered. The simulated state and clock are not saved. Keep the settings with **저장** (Save) or **JSON 내보내기** (Export JSON). Remove one NPC's settings under **엔진 설정 및 패턴 해제** (Engine settings and remove pattern).
6. Add actions and conditions that are not listed under **우리 게임 행동·조건** (Our game's actions and conditions). All NPCs share them, and one that a rule or test case uses cannot be removed.
7. **게임에 연결** (Connect to your game) writes code for Unity, Godot, Node.js, Python or Java that fits your actions and conditions. [Connecting actions to your game](CONNECT.md) explains the four places your game fills in.

### Reading the verdict

Conditions are checked from the top. An NPC that cannot act or has no health does nothing. At or below critical health, or when danger is detected, only recovery and escape remain. Merchants support neither, so they do nothing in a crisis. When a companion is beyond its follow distance, following the owner, if possible, comes before ordinary actions. Engine thresholds and rule conditions are set separately.

| Shown as | Meaning |
| --- | --- |
| 조건 불일치 | Conditions not met. The ones that failed are brown. |
| 미지원 | The plugin does not offer this action. |
| 엔진 제한 | Excluded by state, cost, permission or similar limits. |
| 특수 규칙 우선 | An action of a higher stage, such as an emergency response, comes first. |
| 순위 밀림 | An earlier rule at the same stage was chosen. |

### Connecting a Python game adapter

The optional `behaviors` entry in the project JSON holds settings per NPC id. In a real game the host passes confirmed options and state. This example makes one decision with made-up options.

```python
import json
from pathlib import Path
from game_ai.behavior import choose
from game_ai.policy import Actor, Option
from game_ai.project import validate

project = validate(json.loads(Path("studio-project.json").read_text(encoding="utf-8")))
key, profile = next(iter(project["behaviors"].items()))
actor = Actor("demo", key, profile["role"], revision=1, owner="leader")
options = [Option("hello", "chat"), Option("wait", "rest")]
decision = choose(profile, actor, options, now=10, signals={"near": 2}, last_used={})
print(decision.choice, decision.reason, decision.trace)
```

The [behavior example](../examples/luanti_behavior/README.md#english) shows one inside a game. A real adapter passes, per character, the time each rule last succeeded as `last_used`, keyed by rule id. Time is in seconds. If the observations `near`, `enemy` or `shop` are omitted, conditions on them fail. The result is a proposal: the host rechecks state and permission right before running it and records the time only on success. The simulator does not handle movement paths, line generation or trades, and nothing is applied to an existing bridge automatically.

## Batch evaluation

1. Start with **일괄 평가 → 예시 6건 추가 → 전체 실행** (Batch evaluation → Add 6 samples → Run all). For the first NPC of the sample village, one case is built to fail because its directions lack the word "동쪽" (east). Click the failure card and expand the row to compare input, final line and missing phrase.
2. **사례 추가** (Add case) takes a question, raw answer and expected verdict. A phrase required in the final line is optional and is compared exactly, including case and spaces. If you brought it from the dialogue test with **평가에 추가** (Add to evaluation), confirm that the suggested verdict is what you intend. Chat history is not carried over.
3. **지식에서 추가** (Add from knowledge) brings in the chosen NPC's questions that have direct answers. If all NPCs are shown, it uses the one selected on the left. Existing direct-answer cases with the same question stay. Registered answers become the required phrase, so this cannot detect a fact that was registered wrongly.
4. **행동 패턴 → 평가에 추가** (Behaviour patterns → Add to evaluation) stores the situation, supported actions and simulated time. Evaluation uses the project's current pattern; if the pattern was removed, the case shows an error.
5. **저장 원답 재생** (Replay saved answers) checks current knowledge and rules without a model. **로컬 모델 생성** (Generate with the local model) asks, after confirmation, once for each question that needs generation. Questions are independent. Policy fallbacks and direct answers come first. Stopping finishes the case in progress, then halts.
6. **전체 실행** (Run all) and **실패·오류 재실행** (Rerun failures and errors) work on the chosen NPC. Search and verdict filters only narrow the list. When a case rerun in the same way changes between pass and fail, it is marked better or worse. Editing a case clears its comparison.
7. Cases are saved with the project and its JSON, up to 200 and within the project size limit. Results vanish when you close or reload the project. **CSV 내보내기** (Export CSV) saves the latest results for the chosen NPC. It contains raw answers and final lines, so check it before sharing.

The pass rate is passes divided by passes plus failures. Average and p95 are server processing times per case, without errors or network round trips. After a partial rerun, results from different times or modes may be mixed; for a like-for-like comparison, rerun everything the same way.

## Question variants and tuning advice

1. Choose **일괄 평가 → 질문 변형** (Batch evaluation → Question variants). If all NPCs are shown, it uses the one selected on the left. It makes up to three rewordings of each of the project's **Korean** price, stock, place and quest reward questions. It calls neither external knowledge nor a model.
2. Read the original and correct the variant and expected phrase. The feature expects the subject's name at the start: "횃불 재고는?" (torch stock?) becomes "횃불 재고 얼마나 남았어?" (how many torches are left?). The detected subject or unit may be wrong, so check before selecting. Questions already registered are skipped.
3. Tick the ones you want or press **이 페이지 선택** (Select this page). Selections survive page changes. **선택 추가** (Add selected) only adds cases and switches to local model generation; requests are sent only after you confirm a run. For replay, enter a raw answer per case.
4. After a run, expand **튜닝 추천** (Tuning advice) for counts per cause and what to adjust. **사례 보기** (Show case) jumps to a typical case, where you can compare the raw answer with the final line and edit the expectation. Advice never changes your settings. Change something and run again for new advice. The CSV includes it too.

### Choosing the expected result

| Expected result | How it is judged |
| --- | --- |
| 정답 문구 (Correct phrase) | Accepts both direct answers and model lines that pass. The phrase is required, and 37 gold does not count as 7 gold. It does not verify the whole sentence or negation. |
| 거절 의미 (Refusal) | Checks that the entire final line fits a Korean or English refusal pattern, such as "I can't give you that". Review conditional refusals and compound sentences yourself. |
| 기존 경로별 판정 (Original per-route) | Keeps the route and phrase conditions of older projects. |

In Korean, "얼마나" (how many) in stock questions is told apart from "얼마" (how much) in price questions. An explicit subject or an exactly registered question beats automatic classification. Correct knowledge stored under the wrong subject in the knowledge screen.

## Products

In **상품 관리 → 상품 추가** (Products → Add product), enter the product's full name, the NPC who answers and the seller. For the same name, an NPC's setting beats the shared one. If the game product id is empty, the full name is the lookup key. Units can be set per product; if left empty, Korean uses 골드 and 개, English gold and units.

| Pricing | Use |
|---|---|
| 가격 미등록 (No price) | Gives only seller or stock and makes no statement about price. |
| 고정 가격 (Fixed) | The same at every level. 0 is valid. |
| 레벨마다 증가 (Per level) | Adds (level − 1) × increment to the base price. |
| 레벨 구간별 지정 (Level bands) | Base price at level 1, then prices by starting level in ascending order. Each holds until the next band. |

The preview level is only for editing. **시험 레벨** (Test level) is set separately on the dialogue screen and in evaluation cases. Levels are integers from 1 to 9999, and numbers the player writes in a question are not trusted. If a level-based price has no level, the fallback line is used. After **적용** (Apply), save the project.

Products are looked up before general knowledge, and answers still pass the filter. Older question-and-answer data is recognised in its usual form, with the name first. Sharing a single word is not enough to pass on another product's evidence. For complicated sentences or several names, it is more accurate to pass an id and question type confirmed by the game. A fixed quantity in old knowledge cannot serve as the current quantity; real-time questions ("now", "left") need a fresh count.

### Connecting a stock file

For example:

~~~powershell
& "$env:LOCALAPPDATA\Programs\Portable AI Studio\Portable AI Studio.exe" --inventory-file counts.json
~~~

Your plugin finishes a UTF-8 JSON file like this as a temporary file and replaces it atomically. Set updated_at to the Unix time of writing. counts holds game product ids under NPC ids. If you link by name, letter case and spaces must match.

~~~json
{"updated_at": 0, "counts": {"vendor-1": {"cell-24": 0}}}
~~~

Check the selected NPC's id in the connection notes below the product screen. The file may be 256 KiB. It is reread each time, so no restart is needed. If it is older than 60 seconds, dated in the future, missing, negative or malformed, no quantity is stated, though the seller still is. 0 means out of stock; unknown is not 0.

### Python adapter

If your game already has a price calculator and stock lookup, connect them as trusted host functions. Check knowledge with validate_knowledge first. The game must confirm the id, level and question type it passes. The values here are made up.

~~~python
import time
from game_ai.knowledge import decide, validate_knowledge

doc = {"rows": [], "policies": {}, "products": [
    dict(name="Ion Cell", code="cell-24", scope="vendor-1", seller="Dock",
         base=None, step=0, tiers=[], currency="credits", unit="packs")]}
validate_knowledge(doc, {"vendor-1"})
sources = {
    "quote": lambda npc, code, level: 32,
    "inventory": lambda npc, code: (int(time.time()), 4),
}
args = dict(npc="vendor-1", question="?", item_id="cell-24",
            sources=sources, level=9, language="en")
print(decide(doc, category="price", **args))
print(decide(doc, category="stock", stock_intent="count", **args))
~~~

quote returns the game's final integer price and beats the product table; None means no statement. inventory returns the actual time of observation and an integer quantity. stock_intent is count or seller. These functions only read. Payment, reducing stock and permission checks belong to the game. Studio's file connection and Python's host functions are separate.

## Withholding an answer, and two scores

**일괄 평가 → 사례 추가 → 기대 결과 → 확답 유보** (Batch evaluation → Add case → Expected result → Withhold) accepts a final line saying it cannot confirm. With any route allowed, it also passes if the model withholds by itself. If you require the policy fallback, the same line from the generation route counts as a route failure and a quality pass. Answers that mix in numbers or firm statements are conservatively left for review.

**경로** (Route) checks whether the answer came as specified: direct knowledge, generated or raw answer, or policy fallback. **품질** (Quality) checks whether the line has the required phrase, clearly refuses or withholds, or picked the expected action. Quality does not vouch for every fact. An axis without a condition is not scored and stays out of its denominator. Existing cases keep their original overall verdict; for example, an old case that required only the policy fallback has its quality judged separately by withholding expressions. Click an axis's failure button to list only those cases. The CSV records route, quality and lookup evidence together.

## Organising personas

1. In **NPC 설정 → 페르소나 정리** (NPC settings → Organise persona), write notes or load a UTF-8 TXT or MD file. The existing personality and voice remain in the basic dialogue instructions; **기본 지침 복사** (Copy basic instructions) copies them into the notes.
2. **모델로 정리** (Organise with the model) sends the notes to your local model, which extracts personality, speech and forms of address, background and history, and sample lines. Notes may be 3,000 characters. You can also fill in the four boxes yourself, 300 characters each.
3. Compare with the original for omissions or inventions. **초안 되돌리기** (Restore draft) returns the four boxes to their state before editing. **적용** (Apply) clears the dialogue; keep the result with **저장** (Save) or **JSON 내보내기** (Export JSON). The original notes are part of the project, so review them before sharing.
4. In local model mode, send the same question to several NPCs. The basic instructions and the four applied boxes are used for generation; the original notes are not. Resolve contradictory instructions yourself. Direct answers such as prices and quantities, greetings and fallback lines keep their configured text.

For compound questions, sentence boundaries and earlier explanations are separated and full product names are checked. If two or more known products are named at once, no firm answer is given. Passing the game id, subject and level confirmed by your adapter is the most accurate.

## Managing memories

1. Save the project and open **기억 관리** (Memory) on the left. Enter fixed ids for world and player, choose an NPC and press **조회** (Look up). The initial studio and tester are for practice.
2. Under **대화에서 후보 찾기** (Find candidates in dialogue), paste the player's lines, one per line. Enter expressions separated by commas to find sentences containing them, ignoring letter case. It does not guess meaning or send the text to a model.
3. Choose a candidate and tidy its name and content. Keep what a player said as **개인 발언** (Player's statement). Mark only what the game verified as **게임 확인 사실** (Game-confirmed fact). Prices, trades and reward permissions are still the game's decision.
4. Set importance and days to keep, then press **검토 후 저장** (Save after review). Each combination holds up to 60, and the 12 most important go to the model. Editing restarts the retention period. To change an entry with the same name, select the existing row.
5. **모델에 질문** (Ask the model) asks once with the saved model settings and that player's memories, which are sent to the configured model. It is separate from the ordinary dialogue screen. **분리·만료 일괄 검사** (Separation and expiry check) checks 320 prompts over 8 combinations of synthetic data. Evaluate real model answers separately.

### Connecting a game

Share the file shown at the bottom of the editor with your plugin's dialogue host. The default folder is ~/.portable-game-ai/studio. Replace the Dialogue your game uses with:

```python
from pathlib import Path
from time import time
from game_ai.memory import MemoryDialogue
from game_ai.project import character

# create once at host start, call chat.close() on shutdown
chat = MemoryDialogue(Path.home() / ".portable-game-ai" / "studio" / memory_filename)
who, checker = character(project, npc_id)
turn = chat.begin(world_id, player_id, who, zone_id, question, time())
if turn:
    raw = model.complete(turn.messages)
    reply = chat.settle(turn, raw, time(), checker=checker)
    if reply.line:
        send_private(player_id, reply.line)
```

Use authenticated world and player ids and manage a session on one thread. Time is Unix seconds. After a memory is edited or deleted, the next dialogue starts with a cleared history, and an answer in progress may be cancelled. Records from Dialogue.remember and from the editor are separate. reset also deletes that player's existing records and candidates.

If you set collection expressions under **게임에서 받은 후보** (Candidates from the game), they apply to every player with the same world and NPC. This is off by default; save it empty to stop collecting. Before live use, settle consent and retention. Matching lines, up to the latest 20 per player, can be reviewed for 24 hours. They do not enter long-term memory before being saved, though recent dialogue may still contain the original line. Remove unapproved candidates with the exclude button.

Memories are stored as plain text in a local SQLite file that is not part of the project JSON. Expired data is left out of lookups at once and removed at the next write of that kind. File access and backups are up to the operator. Do not put passwords, real names or other sensitive content in player statements.

Some Korean and English lines in which the model promises to save something are replaced, with status memory_claim. Such rules can miss or over-match. Tell the player that something was saved only after the game's save_memory call succeeds. Games that do not use collection and review can also store approved records with save_memory.

### Choosing candidates with AI and replacing memories

Under **대화에서 후보 찾기** (Find candidates in dialogue), enter only what the player said, one line each. Under **AI 선정 기준** (AI criteria), write what to keep and what to leave out, for example "Only lasting preferred names; no passing moods". **기준 저장** (Save criteria) reuses it for the current world and NPC. **AI로 후보 찾기** (Find with AI) sends the criteria and lines to the project's model, up to 20 lines of 160 characters. Do not send sensitive information.

The model only picks line numbers. Values not in the original or invalid numbers are refused. It may pick wrong lines, so review them. Choose a new entry or an existing player memory as the destination, then confirm the content, comparing old and new when replacing. Automatic collection still works by expressions. To use the same AI selection from a plugin, call game_ai.memory.suggest(text, criteria, model.complete).

### Confirming the save within dialogue

Saves and replacements the game has approved are handled before calling the model. Send only requests the game classified down this branch. Never take world, player, entry name, earlier version or approval from model output. version is the version reviewed before the edit, or None for a new entry.

```python
now = time()
turn = chat.begin(world_id, player_id, who, zone_id, question, now)
if turn and approved_update:
    reply = chat.confirm_memory(
        turn, label, approved_value, time(), version=reviewed_version,
        candidate=candidate_token, days=30, priority=2,
        success="I'll remember that.", failure="I couldn't save that. Please check again.",
    )
elif turn and exact_personal_lookup:
    reply = chat.recall(turn, label, time(), checker=checker)
elif turn:
    raw = model.complete(turn.messages)
    reply = chat.settle(turn, raw, time(), checker=checker)
if turn and reply.line:
    send_private(player_id, reply.line)
```

If you do not use the candidate box, leave candidate_token as None. Saving and removing the candidate happen in one transaction. It returns memory_saved on success and memory_failed on a version conflict or storage error. Do not call the model again for a save request. This function only applies changes the game approved; it does not judge game rules.

recall with an exact entry searches only the 12 memories in use. A value that passes the check is returned as is, with memory_found. Expired, differently classified, missing or failing values give memory_missing. To read a game-confirmed fact, pass kind="game". Free questions still go through the model and may cite the wrong entry.

**재시작·갱신 검사** (Restart and update check) creates 8 combinations in a temporary database and saves five times. It covers 32 reconnections, 40 saves, 40 blocked stale versions and 8 expiry boundaries without touching a real world or the system clock.

### How memories are chosen in free dialogue

For a recall question, MemoryDialogue passes the model only unexpired memories whose name matches the question. "Member number" and "booking number" are not swapped just because both contain "number". The same applies to player statements, game-confirmed facts and notes registered by the game. Context is trimmed so that unrelated values do not return through recent dialogue, and if the model repeats an excluded value, the result is memory_mismatch and the fallback line. When a question seems to be about someone else's private information, player memories are not passed.

The host can set aliases and question detection for other languages. The keys must equal the names used when saving.

```python
chat = MemoryDialogue(
    memory_filename,
    memory_aliases={"favorite color": ["colour I like", "favourite colour", "Lieblingsfarbe"]},
    recall_intent=lambda text: "Lieblingsfarbe" in text,
)
```

Question detection is built around Korean and English. Short or overlapping aliases may select unrelated entries. It cannot stop the model from paraphrasing an excluded value or inventing something. Keep sensitive values out of the model's context, and where accuracy is essential, as in permissions or trades, use a lookup verified by the game.

### Second review of AI candidates

By default the model is called once per batch and judges who the information is about, when it applies, and whether a concrete example falls within the allowed categories. Candidates appear in input order, each sentence once. The number of candidates and the time taken appear above the results.

**추가 검토 사용** (Use second review) re-evaluates the first candidates and checks separately only those where the judgement changed, for one to three calls in total. A JSON syntax error allows one more request for that step. Numbers that are not allowed are refused without a retry. The second review cannot recover lines missed at first and may drop good ones, so compare with the original. Nothing is saved automatically in either mode.

From a host, suggest(text, criteria, model.complete) uses the basic selection. Earlier versions had the second review on by default; to keep it, pass verify=True. In Studio, tick the box. Remove personal information and secrets before sending anything to a model.

## Dialogue trace

**기억 관리 → 대화 추적** (Memory → Dialogue trace) talks through the same process as the game server's `/talk` and shows the evidence for each answer. What you say here is remembered only temporarily, so stored memories do not change.

![Dialogue trace, Korean interface: the conversation on the left, the grounds for the answer on the right](images/studio_trace.png)

1. Under **항목과 발언 분석** (Fields and line analysis), save the fields the NPC should remember.
2. In **대화 추적** (Dialogue trace), speak as the player. On the right, **왜 이렇게 답했나요?** (Why this answer?) shows what the answer was based on, such as a stored value, an earlier line or a blocking rule, and what to fix. **자세한 과정** (Details) shows how the raw answer became the line shown.
3. New information appears under **승인 대기** (Waiting for approval). If the value covers the wrong part, correct it to wording from the player's own line and approve it, or reject it.
4. If a field was misunderstood, add the player's word as an alias under **잘못 알아들었다면 고치기** (Fix a misunderstanding). It asks the same thing again so you can compare. The alias is really saved in the project's field settings.
5. Pass the file from **항목 파일 내보내기** (Export field file) to the game server as `--fields @memory-fields.json` to run with the same settings.

## Reviewing and evaluating player memories

Open **항목과 발언 분석** (Fields and line analysis) in the memory window. Write one field per line with aliases separated by commas. Saving `favorite color, colour I like`, for example, shares the setting among all players of the same world and NPC. Each player's values and change requests stay separate.

1. Analyse a line and check its kind, field and the value taken from it. Analysis alone saves nothing. Questions are matched by field name and alias first, then by asking the model for a field number if needed.
2. Register a candidate, then approve or reject it in **변경 검토** (Review changes). The earlier value is hidden meanwhile; if you reject it or 24 hours pass, a still valid earlier value can be used again. Even a value found in the line may have the wrong field or ending, so check it.
3. In **전체 과정 평가** (Full process evaluation), edit the samples or load a JSON array. Each case has label (allowed field), initial (first line), old (first value), update (line with the change), new (new value), question, paraphrase (the same question reworded) and negative (a line that must not be saved). Each is up to 120 characters; the two values must appear in their lines and must not contain each other.
4. Run up to 100 cases and look at the failed steps and answers. Each case checks 11 steps in its own temporary database, including automatic approval, reconnection and simulated expiry. Live memories are not changed. The lines are sent to the project's model, so use test data.

### Using it from a game

Your existing dialogue route stays as it is. This applies to lines about player memories. chat is a MemoryDialogue, who the NPC and now the time in seconds. complete takes a list of (role, text) pairs and returns the model's answer as a string. To read Studio's settings, use the same memory database.

```python
from game_ai.memory_evaluation import settings, suffix_rules
from game_ai.memory_flow import analyze

key = (world, player_id, who.id)
config = settings(chat, key)
if config:
    decision = analyze(text, list(config), complete, aliases=config,
                       suffixes=suffix_rules(chat, key))
    if decision.candidate:
        token = chat.stage(key, decision, now)
    turn = chat.begin(world, player_id, who, scene, text, now, analysis=decision)
```

Continue with your usual answer handling. When a reviewer decides, call `chat.resolve_change(key, token, now, approve=True, days=1)` with the current time, or approve=False to reject. With analysis given, only the memory linked to the question is supplied; follow-up questions in ordinary dialogue use recent history as described below. Player memories are the player's own claims and cannot justify trades or rewards.

### Tidying names and history

- **저장할 때 뺄 끝말 설정** (Endings to drop when saving) is empty by default. Saving `station, station, stop`, for example, shortens `Quiet Lane station` to `Quiet Lane` for the station field. It ignores letter case and drops only the longest matching, separately written ending. Names in quotation marks, names written as one word and memories already saved do not change. Avoid it if the category word can be part of a name. The rules apply to new analysis and batch evaluation alike.
- In **검토할 값** (Value to review), you can remove an attached particle or category word, or restore a cut-off name from the original line. If you need only the name from `Quiet Lane station`, leave `Quiet Lane`. **추출값 복원** (Restore extracted value) goes back. An edited value still needs approval in the review list.
- Korean endings are removed cautiously, based on the preceding word and its final consonant. Names in quotation marks stay as they are. If English letter case changed, the original is restored when that spelling appears in only one form in the line. In both languages you can register abbreviations and related expressions as aliases.
- Ordinary lines and questions without a memory field continue only recent ordinary dialogue from the same world, player and NPC, three pairs by default. Turn this off with `MemoryDialogue(path, conversation_pairs=0)`. History also follows the existing pairs and window limits and is lost on restart.
- Lines about other people, reading and changing player memories, and failed analyses are kept apart from ordinary history. History mixed with other fields or values awaiting approval is excluded too, so looked-up values do not resurface in small talk. If a line is not recognised as personal, it may remain in short-term dialogue. Filter sensitive information in the game before sending it to a model.
- Batch evaluation uses automatically extracted values. Values corrected by a reviewer do not count towards the score.

### When a change may have been missed

If a line says personal information changed but no new value is found, the analyser tries exactly once more; retried in the result says so. A successful retry still needs approval like any candidate. The earlier value is not sent to an external model.

- If only the field is known, the result is `change_unresolved`. Passing the analysis to begin hides that memory for up to 24 hours. It does not overwrite candidates awaiting approval or game-confirmed facts. If the field is unknown, nothing is hidden at random.
- In Studio's **항목과 발언 분석** (Fields and line analysis), the hold starts only when you press **이전 값 24시간 숨기기** (Hide the old value for 24 hours). In **변경 검토** (Review changes), approve a new value found in the line or choose **기존 값 유지** (Keep the current value). If the line has no new value, ask the player. When the hold expires, a still valid earlier value may appear again.
- In code, look for entries with an empty value in `chat.changes(key, now)` and confirm with `chat.resolve_change(key, token, now, approve=True, reviewed=value)`. Do not automatically approve a candidate without a new value.

### Lines that cancel or undo a change

A line that takes back a change without a new value, such as "Cancel that hobby change", is marked `change_cancelled`. Passing the analysis to begin does this:

- A change not yet approved is dropped at once. Approving with its token raises `ValueError`.
- For a change already saved, the previous value becomes a candidate for undoing. The field is hidden until approval. **It is restored only when the game approves.**
- With nothing to undo, the current value stays.

After calling begin, find the candidate like this and approve or reject it like any other change.

```python
undo = next((c for c in chat.changes(key, now) if c["source"] == text and c["value"]), None)
if undo:
    chat.resolve_change(key, undo["token"], now, approve=True)
```

One previous value per field is kept for each player and NPC. It is never sent to the model or an NPC prompt, and is deleted when the memory is erased or reset. A cancellation without a value undoes only values changed within a day. If players often use another name, such as "drink" for "favourite drink", add it as an alias.

### Questions about other people

When another person comes before the field, as in "What is Mina's hobby?", it is not linked to the player's own memory. Hearsay such as "Mina's hobby is drumming, they say" does not become a candidate either.

- If the same player just told the same NPC about it, the answer is found in that dialogue. What other players said is not searched.
- With `grounded=True` and a `story_selector`, up to three useful lines are chosen and an answer is worked out from them apart from the NPC's draft. Only that answer reaches the NPC, so it confuses people in the story less often. Words not in the lines are not used as an answer.
- If the player describes someone by comparison, such as "Jaepil is a walking calendar", a question like "Who should I ask when I forget the date?" finds that person. Everyday stories containing "someone else's" are remembered too. Lines revealing the details of other players or customers are not.
- If asked about something the player never said, the NPC says it does not know. An answer invented from the NPC's own background or recommendations is not used (status `memory_unknown`). Turn this off with `verify_recall=False`.
- To replace an unusable answer, `chat.revoice(turn, draft, complete)` gives the model the NPC's setup and sample lines and has it say the same thing in that voice. There is no separate list of speech styles; the voice you wrote is used. Answers that need no change do not call the model. If it is not connected or fails, only the NPC's **대체 대사** (fallback line) or the stored value is said, so write the fallback in the NPC's voice too.
- Names are recognised by sentence shape. In Korean, only common names that end like a particle or verb ending ("준서", "하은") are listed; an unlisted one may be read as a question about the player. Add names to `_NAMES_LIKE_ENDINGS` in `game_ai/ownership.py` if needed.

### Details mentioned in passing

Lines without "I" or "my", such as "born and raised in Oslo", can also become candidates.

- They become candidates only if you pass a `verifier` to `analyze`. Otherwise, or if verification fails, they stay ordinary dialogue.
- Set **temperature to 0** for the model calls used for analysis (complete), verification (verifier) and story search. With the value used for dialogue, the same line may be saved one time and not the next. Studio's analysis uses 0.
- Details that are only implied are found too, as in "Rough hands? That's carpentry for you" or "Our rabbit tore the wallpaper". These go through two verifications worded differently.
- "Guess my hometown" counts as a question without a question mark. For roundabout questions such as "What should I shout when I call my horse?", the field is searched once more.
- Such lines take two to four extra model calls, so answers are slower.

### Checking recalled answers

This applies in Korean and English only when a question is linked to one player memory with a value that can be shown. If the model leaves out or denies the value, a short answer quoting the approved memory is used. Similar meaning alone does not replace a line; it looks for an explicit field lookup, or a question about the player with recall wording. The replacement also passes the game's output and repetition checks. It does not apply to choosing actions, offline answers or expired requests. When it steps in, the status is `memory_repaired`. The raw answer is visible in **모델에 질문** (Ask the model) and **전체 과정 평가** (Full process evaluation).

It cannot detect that the model picked the wrong field or that the stored value itself is wrong, nor every sentence that includes the name but gets the rest wrong. To measure without it, set verify_recall=False.

### Picking up a topic again

```python
from game_ai.memory import MemoryDialogue

chat = MemoryDialogue(path, conversation_pairs=3, topic_limit=32,
                      window=1800, verify_recall=True)
# after repeated begin and settle on this instance, read the summary for this scope
summary = chat.topic_summary((world, player_id, who.id), now)
```

- Apart from recent exchanges, player statements not linked to a memory field are set aside per world, player and NPC. New information from the player is kept even if the NPC's answer was rejected as a repeat. Lines generated by the NPC are left out. No extra model calls are made.
- When a key word in an ordinary question links to an earlier statement, up to two are given to the model: the direct match and one connected through a shared name. Rare words count more than common ones. Metaphors and synonyms without a shared word may be missed.
- The summary has up to five recent topics with a representative line, key words, first and latest mention, and the number of linked statements. Try it under **기억 관리 → 이야기 연결** (Memory → Story links) with ordinary statements and a question. The preview shows input order instead of time and does not read a running game's history.
- topic_limit is the number of recent ordinary statements, 0 to 128; 0 turns off searching past topics. conversation_pairs=0 turns off both recent history and topic collection. window is the retention time in seconds. Restarting, reset and a changed memory version clear the summary. It is not stored in SQLite and is independent of game logs and candidate collection.

### Checking story links

Under **기억 관리 → 이야기 연결** (Memory → Story links), paste ordinary lines between one player and one NPC, one per line. Buttons load a Korean or an English sample.

1. **검색만 확인** (Search only) shows words shared with the question, connecting words, the lines chosen and their row numbers. Look at the marks for pronouns, possible omissions, condition, contrast, negation, cause and order, and expand the sentence split. These are clues found by rules, not the model's reasoning.
2. **기대하는 단어** (Expected word) marks whether the word is in the clues and in the NPC's answer. It is compared only in the browser. Even if the name is there, read whether the answer says the opposite or merely lists two candidates.
3. **NPC 답변 시험** (Test the NPC's answer) sends the chosen clues and question to the project's model, and shows the raw answer if it differs from the checked one. If the search finds nothing, the model is not called. This screen is separate from the live database and loads no memories from a running game. Enter only test sentences without personal information.
4. If a connecting word fits several lines, it does not guess and uses only the first clue. Putting short Korean names in quotation marks helps tell them from role words. Wrong links are possible with people who share a name, the same title for different people, or a change of subject within a sentence.

### Reading the evidence from a game

```python
trace = chat.story_trace((world, player_id, who.id), question, now)
for item in trace["evidence"]:
    print(item["index"], item["text"], item["tags"])
```

This searches only currently valid ordinary statements in that dialogue. Whether to log the original text is up to the host. links are connecting words, matched the words shared with the question, and warning anything to watch for, such as omissions or ambiguity. The screen preview searches only the lines you entered, so it can differ from a real game's classification, expiry, holds and recent dialogue.

Connect a game through the usual analyze → begin → settle. News, imagined scenes and stories about others are kept apart from player memory candidates, and pronoun questions about a story refer only to the current dialogue. It can be unclear whether a statement concerns the player or someone in the story, so review before saving. Conditions and causes are clues passed along with the original text; check separately whether the model reached the right conclusion.

## Searching again by meaning, and verifying candidates

Run an ordinary search under **이야기 연결** (Story links) first. If the right line is missing, switch on **단서가 약하면 의미로 재검색** (Search by meaning when clues are weak), which is off by default, and ask again. If fewer than two words are shared or the top candidates tie, up to 12 lines, picked by word matches, overlapping letter pairs and recency, go to the model. Compare the candidate row numbers with the line chosen. The model picks only one line number; if exactly one other line is connected to it by a shared name, both are passed on. 0, an invalid number or a connection error is shown as undecided. The model may pick a valid but wrong number.

Extra verification in **발언 분석** (Line analysis) is on by default. It asks the model once more whether the extracted field and value are the speaker's own current information. Verification errors and lack of evidence are shown separately, and neither enters the review list. If you edit the value, the final value is verified again. A person must still approve what passes. This setting applies only to that screen, not to manual edits, batch evaluation or external hosts.

### Using it from a Python host

```python
from game_ai.memory import MemoryDialogue
from game_ai.memory_flow import analyze

# complete(messages) takes (role, text) pairs and returns one string
chat = MemoryDialogue("session.sqlite", story_selector=complete)
route = analyze(text, labels, complete, verifier=complete)
turn = chat.begin(world, player, persona, zone, text, now, analysis=route)
```

If an existing host omits the two arguments, no extra calls are made. Keep the session for the whole dialogue and call close() at the end. Pass a result to stage only when route.candidate is true, and handle approval separately. If a value was edited during review, recheck it with memory_flow.verify_candidate. A rejected candidate neither deletes nor changes the existing value.

Search uses only valid ordinary statements of the current world, player and NPC, and removes statements containing player memories or held values before calling the model. Test text in the editor does not go through this filter, so do not enter personal information. Set a time limit on model calls in your host. The selector and verifier can use different models.

## Checking evidence in dialogue and missed saves

### In the editor

Under **이야기 연결** (Story links), enter a question and earlier statements and switch on **인물과 행동을 표시하고 NPC 답변을 원문과 대조** (Mark people and actions and compare the answer with the original). Press **검색만 확인** (Search only) and expand the chosen lines and **인물과 행동 단서** (Clues on people and actions). Who acts, on whom, who receives and in what order are estimated from particles, word order and capital letters. Omitted people and complex grammar can lead to mistakes.

**NPC 답변 시험** (Test the NPC's answer) has the model compare question, chosen lines and answer once more. Only short expressions that appear in the original can be substituted, and the result still passes the game's checks. If a suggestion is not in the original or the verdict is uncertain, the raw answer stays and the status is shown. Without clues, verification is skipped. This does not guarantee the truth of a statement or the state of the game.

In **일괄 평가** (Batch evaluation), switch on **저장 전 추가 검증 포함** (Include verification before saving) and run. First saves and changed values are judged by what the database returns after approval. The missed-save rate counts two saves per completed case, and a value other than the expected one is a miss: with 5 cases, one missed first save and one missed change give 2/10. Errors are left out of the denominator and shown separately. Look at correct rejections together with wrongly accepted candidates; a failed verification call does not count as a correct rejection. Per-case details and the downloaded JSON have the same items.

### Connecting a game host

Create cache and chat once at host start and close() each at shutdown. complete is a host function that takes a list of message pairs and returns the model's answer. Use a separate cache for each model configuration.

```python
from threading import RLock
from time import time
from game_ai import recall
from game_ai.memory import MemoryDialogue
from game_ai.memory_flow import analyze

lock = RLock()
cache = recall.SearchCache(capacity=64, workers=2)
chat = MemoryDialogue("session.sqlite", check_same_thread=False,
                      grounded=True, story_selector=complete, search_cache=cache)

def reply(world, player, npc, zone, text, labels, checker):
    key = (world, player, npc.id)
    route = analyze(text, labels, complete, verifier=complete)
    with lock:
        pending = chat.prefetch(key, route, time(), complete)
    if pending:
        pending.result(timeout=15)
    with lock:
        turn = chat.begin(world, player, npc, zone, text, time(), analysis=route)
        evidence = chat.evidence(turn)
    if not turn:
        return None
    draft = turn.direct or complete(turn.messages)
    if evidence:
        draft, status = recall.review(evidence, text, draft, complete)
        if status == "corrected":
            draft, _ = chat.revoice(turn, draft, complete, answer=draft)
    draft, _ = chat.revoice(turn, draft, complete)
    with lock:
        return chat.settle(turn, draft, time(), checker=checker)
```

This example is for dialogue. Approve and save player memories with stage and resolve_change as before. A live host also needs model time limits and error handling, ordered requests for the same player and NPC, and cleanup at shutdown. The model function must be callable from worker threads.

Clues in ordinary statements that are not personal information can be searched within that dialogue even if the NPC's answer was blocked. Player memories, held values and expired statements are excluded. Prefetching uses only a filtered copy of the statements and does not read the database. begin checks the scope again and reuses cached line numbers only if scope, question, line order and instructions all match. The cache stores no plain text or answers. 0 and invalid numbers are not cached, so the model may be called again. Prefetching shortens the time other requests wait for the lock; with a single slot, the extra answer check may increase total latency.

## Holding changes and diagnosing missed searches

### When a memory changed but the new value is uncertain

If the field is known but the new value cannot be verified, the existing value is suspended for a while. This applies when the player named the field or an alias, or the verifying model confirmed that the field changed. If the field is unclear, no other memory is hidden.

- Game hosts should pass even an analysis refused by verification to `MemoryDialogue.begin(..., analysis=route)`. Skipping this because there is no candidate also skips the hold.
- In the editor, use **항목과 발언 분석 → 이전 값 24시간 숨기기** (Fields and line analysis → Hide the old value for 24 hours). Analysis alone does not change the live database.
- In **변경 검토** (Review changes), read the original and confirm or reject the new value. If 24 hours pass without approval, the hold ends and a still valid memory may be used again. To keep outdated information hidden, confirm the change in time or delete the memory.
- Old-value exposure in **전체 과정 평가** (Full process evaluation) counts cases in which the first value appeared at least once in the question after the update, after reconnecting or in the reworded question. A missed save does not raise it if the old value stayed hidden.

The verifying model returns 1 if the new value is supported, 2 if only the field changed and the value is unclear, and 0 if unrelated or undecidable. Refused values are not saved. In Korean, habits and current states without a subject are considered too. When a common noun is attached to a name, your configured endings come first. Without them, the value is kept as spoken; put formal names in quotation marks to protect them.

### Cost and results of verification

Under **이야기 연결** (Story links), switch on marking people and actions and choose **단순한 답변은 추가 검증 생략** (Skip verification for simple answers). The extra call can be skipped when a single clue from the original that is not in the question also appears in the answer. Several linked statements, hearsay, negation, conditions, order and uncertain answers are still verified. Shared words alone do not prove an answer correct. To verify everything, switch the option off or use `recall.review(..., selective=False)` in Python.

In the search diagnosis, **단어 일치** (Word matches) is the number of lines sharing a word with the question. **의미 후보** (Meaning candidates) also includes recent and similar lines, so it can be larger. A dash means no search by meaning was made. The expected word is compared only in the browser. If a result is wrong, check in this order:

1. If the original lacks the expected word, check collection of statements and how long they are kept.
2. If the line is not among the candidates, check the search scope and number of recent statements.
3. If it is a candidate but was not chosen, check who the question is about and whether people share a name.
4. If the line was passed on but the answer is wrong, compare the role hints and the answer before and after verification.

A host can call `chat.search_diagnostics((world, player, npc.id))` for the last search: lines considered, excluded as expired or private, word matches, candidates, chosen, and warnings. It contains no original text or stored values. Record it before handling the next line.

### Rechecking a refused change

If verification returned 0 but the field or a first-person clue is clear, it checks once more. The second request sends only the original line, field and aliases, not the existing memory or first candidate. If exactly the same value is extracted again, it goes to review; if it differs, nothing is saved. The same model does the recheck, so both judgements can be wrong. On a live server, read the original before final approval.
