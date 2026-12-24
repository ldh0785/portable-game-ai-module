# 상황과 채팅 지시에 따라 움직이는 NPC / NPCs that act on events and on chat orders

[Luanti](https://www.luanti.org/)의 Minetest Game에서 바로 켜 보는 행동 예제입니다. 행동은 규칙으로 고르고, AI 모델은 플레이어의 말을 알아듣고 대답할 때만 씁니다. [English](#english)

![호위병 로크가 채팅으로 부탁받은 사과를 한 번 따 오고, 기억해 두라고 하자 틈날 때마다 따서 상자에 넣고, 슬라임과 싸운 뒤 다시 사과를 따다가, 충분하다는 말에 그만둘지 묻고 멈추는 실제 게임 화면. 아래 칸에 게임이 알려 준 상황, 모듈의 판단과 이유, 게임이 한 일이 나온다](../../docs/images/luanti_behavior_ko.gif)

위는 Luanti 5.18.1 실제 게임 화면이고, 아래 칸은 그때 게임과 모듈이 주고받은 기록입니다. 플레이어가 채팅을 보내는 시점과 슬라임 등장은 스크립트로 했고, NPC의 대답과 행동은 모두 모듈이 정했습니다. 모델은 Gemma 4 E4B입니다. [그림의 출처와 이용 조건](../../docs/images/CREDITS.md)

## 어떻게 움직이나

0.5초마다 이 순서를 되풀이합니다.

| 순서 | 하는 곳 | 하는 일 |
|---|---|---|
| 1 | 게임 | NPC의 체력, 주인과의 거리, 적, 주인의 지시와 **지금 할 수 있는 행동**을 보냅니다 |
| 2 | 모듈 | 규칙을 차례로 살펴 행동 하나와 이유를 돌려줍니다 |
| 3 | 게임 | 그사이 상황이 바뀌었는지 다시 확인하고, 그대로면 걷기·싸우기 같은 동작을 실행합니다 |

게임이 `/act`로 보내는 상황과 받는 답은 이렇게 생겼습니다.

```json
{"npc": "guard", "revision": 3, "now": 100,
 "state": {"hp": 1, "distance": 6, "owner": "Hana", "issuer": "Hana", "command": "farm"},
 "signals": {"near": 6, "enemy": false, "basket": 0},
 "options": [{"id": "rest", "kind": "rest"}, {"id": "farm", "kind": "farm"}], "last_used": {}}
```

```json
{"action": "farm", "rule": "apples", "reason": "command", "revision": 3, "trace": ["..."]}
```

- 규칙은 위에서부터 보고, 조건이 맞는 첫 행동을 고릅니다. 다만 **체력 위기 → 주인의 지시 → 멀어진 주인 따라가기**는 순서와 상관없이 먼저입니다. 지시받은 행동은 규칙의 조건이 안 맞아도 하지만, 그 행동의 규칙이 켜져 있어야 합니다.
- 기억해 둔 루틴은 조건이 붙은 규칙보다 뒤, 쉬기처럼 조건 없는 규칙보다 앞입니다. 그래서 싸움이 나면 싸우고, 끝나면 하던 루틴으로 돌아갑니다.
- **이 게임만의 것:** "상자에 넣기" 행동과 "바구니 속 사과" 조건은 모듈에 없던 것으로, `village.ko.json`의 `game`에 적었습니다. 위 화면의 ★입니다. [내 게임의 행동과 조건 만들기](../../docs/CONNECT_KO.md)
- 모듈은 게임이 보낸 목록에 있는 행동만 고릅니다. 길 찾기와 애니메이션, 피해 계산은 게임이 맡습니다.
- `revision`은 상황이 바뀔 때마다 게임이 올리는 번호입니다. 답의 번호가 지금과 다르면 게임이 버립니다.

## 채팅으로 지시하기

| 이렇게 말하면 | 이렇게 됩니다 |
|---|---|
| "로크, 사과 좀 따 와" | 한 번 하고 끝냅니다 |
| "앞으로 할 일 없으면 사과 따. 기억해 둬" | 루틴으로 저장해 틈날 때마다 합니다. 게임을 껐다 켜도 남습니다 |
| "이제 사과는 안 따도 돼" | 저장한 루틴을 지웁니다 |
| "사과는 이만하면 충분한데" | "사과 따는 거 이제 그만둬?" 하고 묻고, 그러라고 할 때만 지웁니다 |

게임은 말을 보낼 때 시킬 수 있는 일을 함께 보냅니다.

```json
{"npc": "guard", "player": "Hana", "text": "배고픈데 뭐 좀 따다 줘",
 "orders": {"farm": ["사과 따 오기", "과일", "배고파"], "follow": "플레이어 따라가기"},
 "routines": {"farm": "한가할 때 사과 따기"}}
```

```json
{"line": "알았다. 금방 따 온다.", "order": "farm", "routines": []}
```

- `orders`는 지금 시킬 수 있는 일, `routines`는 기억해 두게 할 수 있는 일입니다. 모듈은 이 목록에 있는 것만 돌려줍니다. `routines`의 이름은 행동 이름이나 행동 규칙의 `id`입니다.
- **힌트:** 목록의 첫 글은 무슨 일인지, 뒤는 플레이어가 그 일을 부를 때 쓸 만한 낱말입니다. 놓치는 말이 있으면 힌트를 더하세요.
- **저장은 "앞으로", "매일", "기억해 둬"처럼 말했을 때만** 합니다. 지울 때는 그 일을 직접 가리켜야 합니다. "이제 됐어"처럼 그냥 멈추라고 하면, 멈추면서 루틴도 그만둘지 묻습니다.
- 기억해 둔 일이 답의 `routines`에서 빠지면, 게임은 **지금 하던 같은 일도 멈춰야** 합니다. 모듈은 지금 무엇을 하는 중인지 모릅니다.
- 이 예제는 **주인이 한 말에만** 목록을 붙입니다. 다른 플레이어가 시키면 대화만 합니다.
- 같은 일을 세 번째 시키면 하면서 "앞으로 알아서 할까?" 하고 한 번 묻습니다.
- 말을 잘못 알아들을 수 있습니다. 되돌릴 수 없는 일(아이템 버리기, 돈 쓰기)은 `"confirm": ["이름"]`으로 보내면 NPC가 먼저 확인합니다. 게임에서도 한 번 더 확인하세요.

처음 보는 문장으로 시험한 정확도는 한 번 시키는 말 95%(118줄 중 112줄)이고, 말 한 줄에 드는 시간은 게임을 돌린 컴퓨터에서 1초 안팎이었습니다. "연료통이 꽉 찼네"처럼 애매한 말 20줄 중 2줄은 묻지 않고 루틴을 지웠고, 상관없는 말 37줄 중 1줄에는 괜히 되물었습니다.

## 실행

1. 이 폴더를 `game_ai_behavior`라는 이름으로 월드의 `worldmods`에 복사합니다.
2. 게임 서버의 `minetest.conf`에 적습니다.

   ```ini
   secure.http_mods = game_ai_behavior
   game_ai_behavior.language = ko
   ```

3. 저장소 폴더에서 모듈을 켭니다. 대화와 행동을 모두 맡습니다. 모델은 [3분 만에 시작하기](../../README.md#3분-만에-시작하기)처럼 준비합니다. 모델이 없어도 규칙대로 움직이기는 합니다.

   ```sh
   python -m game_ai.play examples/luanti_behavior/village.ko.json
   ```

4. 평평한 곳에서 `/behavior_village`를 치면 두 NPC가 나타납니다. 로크 근처에서 채팅으로 지시하고 `/slime`으로 적을 부릅니다. `/behavior_village`와 `/slime`에는 `server` 권한이 필요합니다.

## 바꾸기

- **규칙과 조건:** [village.ko.json](village.ko.json)의 `behaviors`입니다. Portable AI Studio에서 이 파일을 열어 전문가용의 **행동 패턴**에서 고쳐도 됩니다. 바꾼 뒤에는 모듈을 다시 켭니다.
- **할 수 있는 행동과 동작:** [init.lua](init.lua)의 `options`와 `ACT`입니다. 채팅으로 시킬 수 있는 일은 `ORDERS`와 `ROUTINES`입니다.
- **다른 게임:** `game_ai.play`는 그대로 쓰고, 게임 쪽에서 1번과 3번을 만듭니다. [게임에 행동 붙이기](../../docs/CONNECT_KO.md)에 순서대로 적었습니다.

## English

A behavior example you can start right away in Minetest Game for [Luanti](https://www.luanti.org/). Rules choose the actions; an AI model is used only to understand what players say and to answer.

![In-game recording: Rook the guard picks apples once when asked in chat, keeps picking them into a chest when told to remember it, fights a slime, goes back to the apples, and asks whether to stop when there are plenty. The panels below show what the game reported, what the module decided and why, and what the game did](../../docs/images/luanti_behavior_en.gif)

The top is real footage from Luanti 5.18.1; the panels show what the game and the module sent each other at that moment. A script timed the chat lines and brought the slime. The module chose every answer and every NPC action, with Gemma 4 E4B as the model. [Credits and terms](../../docs/images/CREDITS.md#english)

### How it works

This repeats every half second.

| Step | Where | What happens |
|---|---|---|
| 1 | Game | Sends the NPC's health, distance to its owner, enemies, the owner's order and **what it can do right now** |
| 2 | Module | Goes through the rules and returns one action and the reason |
| 3 | Game | Checks whether anything changed meanwhile and, if not, does it: walking, fighting and so on |

A situation sent to `/act` and the answer look like this.

```json
{"npc": "guard", "revision": 3, "now": 100,
 "state": {"hp": 1, "distance": 6, "owner": "Emma", "issuer": "Emma", "command": "farm"},
 "signals": {"near": 6, "enemy": false, "basket": 0},
 "options": [{"id": "rest", "kind": "rest"}, {"id": "farm", "kind": "farm"}], "last_used": {}}
```

```json
{"action": "farm", "rule": "apples", "reason": "command", "revision": 3, "trace": ["..."]}
```

- Rules are read from the top and the first match wins. Three things always come first, whatever the order: **critical health, then the owner's order, then following an owner who is too far away**. An order is followed even when the conditions of its rule do not match, as long as that action has a rule that is switched on.
- A kept routine comes after the rules with conditions and before those without, such as resting. So the guard fights when he has to and then returns to his routine.
- **Made for this game:** the action "put them in the chest" and the condition "apples in the basket" are not part of the module. They are written under `game` in `village.en.json` and marked ★ in the recording. [Actions and conditions for your own game](../../docs/CONNECT.md)
- The module only picks from the list the game sent. Pathfinding, animation and damage belong to the game.
- `revision` is a number the game raises whenever the situation changes. An answer with an old number is dropped.

### Orders in chat

| Say this | And this happens |
|---|---|
| "Rook, could you grab some apples?" | He does it once |
| "from now on pick apples when youre free" | It is kept as a routine for his free time, even after a restart |
| "no need to pick apples anymore" | The routine is removed |
| "looks like we have plenty of apples" | He asks whether to stop, and removes it only on a yes |

With each line, the game sends what the player may ask for.

```json
{"npc": "guard", "player": "Emma", "text": "im hungry, get me something",
 "orders": {"farm": ["pick apples", "fruit", "hungry"], "follow": "follow the player"},
 "routines": {"farm": "pick apples when free"}}
```

```json
{"line": "I'll get the apples.", "order": "farm", "routines": []}
```

- `orders` are things to do now, `routines` are things that can be kept in mind. The module only returns names from these lists. A name in `routines` is an action or the `id` of a behavior rule.
- **Hints:** the first text says what the task is, the others are words your players may use for it. When a line is missed, add a hint.
- A routine is **kept only when the player says so**, with words such as "from now on", "every day" or "remember". To remove one, the line has to name it. After a plain "stop", he stops and asks whether to drop the routine too.
- When a kept task is gone from `routines` in the answer, the game should **stop doing that task now too**. The module does not know what the NPC is doing.
- This example sends the lists **only with the owner's lines**. Anyone else can just talk.
- When the same order comes for the third time, he does it and asks once whether to do it by himself from now on.
- A line can be misread. For anything that cannot be undone, such as dropping items or spending money, send `"confirm": ["name"]` and the NPC asks first. Check once more in the game too.

On sentences not used during development, 95% of one-time orders and ordinary lines were read correctly (112 of 118), and a line took about a second on the computer that also ran the game. Of 20 unclear lines such as "the tank is full now", 2 removed a routine without asking, and 1 of 37 unrelated lines brought a needless question.

### Run it

1. Copy this folder into your world's `worldmods` as `game_ai_behavior`.
2. Add this to the game server's `minetest.conf`:

   ```ini
   secure.http_mods = game_ai_behavior
   ```

3. Start the module from the repository folder. It handles both talk and actions. Prepare a model as in [Start in three minutes](../../README.en.md#start-in-three-minutes); without one the NPCs still act by their rules.

   ```sh
   python -m game_ai.play examples/luanti_behavior/village.en.json
   ```

4. On flat ground, type `/behavior_village` to bring the two NPCs. Give orders in chat near Rook and call an enemy with `/slime`. `/behavior_village` and `/slime` need the `server` privilege.

### Change it

- **Rules and conditions:** `behaviors` in [village.en.json](village.en.json). You can also open the file in Portable AI Studio and edit it under behavior patterns in the expert version. Restart the module afterwards.
- **Possible actions and how they look:** `options` and `ACT` in [init.lua](init.lua). What players can ask for in chat is in `ORDERS` and `ROUTINES`.
- **Another game:** keep `game_ai.play` and write steps 1 and 3 in your game. [Connecting actions to your game](../../docs/CONNECT.md) goes through it step by step.
