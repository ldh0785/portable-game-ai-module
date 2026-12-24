# Godot 동료 NPC / A companion NPC in Godot

[Godot](https://godotengine.org/) 4에서 바로 켜 보는 작은 마을입니다. 동료 로크는 채팅으로 시킨 일을 하고, 기억해 두라는 일은 틈날 때마다 하고, 적이 오면 싸웁니다. [English](#english)

![로크가 채팅으로 부탁받은 사과를 한 번 따 오고, 기억해 두라고 하자 틈날 때마다 따서 상자에 넣고, 슬라임과 싸운 뒤 다시 사과를 따다가, 충분하다는 말에 그만둘지 묻고 멈추는 실제 게임 화면](../../docs/images/godot_village_ko.gif)

Godot 4.8 실제 게임 화면입니다. 오른쪽 칸은 게임과 모듈이 주고받은 내용입니다. 말하는 시점과 슬라임 등장은 스크립트로 했고, NPC의 대답과 행동은 모두 모듈이 정했습니다. 모델은 Gemma 4 E4B입니다.

## 실행

1. 저장소 폴더에서 모듈을 켭니다. 모델은 [3분 만에 시작하기](../../README.md#3분-만에-시작하기)처럼 준비합니다. 모델이 없어도 규칙대로 움직이기는 합니다.

   ```sh
   python -m game_ai.play examples/luanti_behavior/village.ko.json
   ```

2. Godot에서 이 폴더의 `project.godot`를 열고 실행(F5)합니다.

**WASD**로 걷고, **Enter**를 눌러 말하고, **F2**로 슬라임을 부릅니다. 게임의 언어는 컴퓨터 언어를 따릅니다. 바꾸려면 `godot --path . -- --ko`처럼 켭니다.

| 이렇게 말하면 | 이렇게 됩니다 |
|---|---|
| "로크, 사과 좀 따 줄래?" | 한 번 하고 끝냅니다 |
| "앞으로 한가하면 사과 따. 기억해 둬" | 틈날 때마다 합니다. 게임을 껐다 켜도 남습니다 |
| "사과는 이만하면 충분한데" | 그만둘지 묻고, 그러라고 하면 그만둡니다 |
| "난 부산에서 왔어" | 기억해도 되는지 묻고, 나중에 떠올립니다 |

## 내 게임에 쓰기

| 파일 | 하는 일 |
|---|---|
| [guard.gd](guard.gd) | 동료의 판단. Portable AI Studio가 만든 **Godot 연결 코드**에 `[Blank 1]`~`[Blank 4]`를 채운 것입니다 |
| [villager.gd](villager.gd) | 주인이 없는 NPC의 판단 |
| [person.gd](person.gd), [slime.gd](slime.gd), [main.gd](main.gd) | 걷기, 적, 마을과 화면. 내 게임에 이미 있는 부분입니다 |

내 게임에는 `guard.gd`만 가져가서 빈칸 네 군데를 내 게임의 함수로 바꾸면 됩니다. 순서는 [게임에 행동 붙이기](../../docs/CONNECT_KO.md)에 있습니다. 규칙과 인물은 [village.ko.json](../luanti_behavior/village.ko.json)에 있고, Luanti 예제와 같은 파일입니다.

모듈이 꺼져 있으면 게임은 멈추지 않고 계속되며, Godot 출력 창에 `no answer from http://127.0.0.1:18770`이라고 나옵니다.

## English

A small village you can start right away in [Godot](https://godotengine.org/) 4. Rook, your companion, does what you ask in chat, keeps doing what you tell him to remember, and fights when an enemy comes.

![In-game recording: Rook picks apples once when asked in chat, keeps filling the chest when told to do it from now on, fights a slime, goes back to the apples, and asks whether to stop when there are plenty](../../docs/images/godot_village_en.gif)

This is real footage from Godot 4.8. The panel on the right shows what the game and the module sent each other. A script timed the chat lines and brought the slime. The module chose every answer and every NPC action, with Gemma 4 E4B as the model.

### Run it

1. Start the module from the repository folder. Prepare a model as in [Start in three minutes](../../README.en.md#start-in-three-minutes); without one the NPCs still act by their rules.

   ```sh
   python -m game_ai.play examples/luanti_behavior/village.en.json
   ```

2. Open `project.godot` in this folder with Godot and run it (F5).

Walk with **WASD**, press **Enter** to talk and **F2** to bring a slime. The game follows the language of your computer. To choose it yourself, start with `godot --path . -- --en`.

| Say this | And this happens |
|---|---|
| "Rook, could you pick some apples?" | He does it once |
| "from now on, pick apples whenever you're free" | He does it in his free time, even after a restart |
| "looks like we have plenty of apples" | He asks whether to stop, and stops on a yes |
| "I'm from Lisbon" | He asks whether to remember it, and recalls it later |

### Use it in your game

| File | What it does |
|---|---|
| [guard.gd](guard.gd) | The companion's mind: the **Godot connection code** Portable AI Studio writes, with `[Blank 1]` to `[Blank 4]` filled in |
| [villager.gd](villager.gd) | The mind of an NPC without an owner |
| [person.gd](person.gd), [slime.gd](slime.gd), [main.gd](main.gd) | Walking, the enemy, the village and the screen: parts your game already has |

Take `guard.gd` and replace the four blanks with functions of your own game. [Connecting actions to your game](../../docs/CONNECT.md) goes through it step by step. The rules and characters are in [village.en.json](../luanti_behavior/village.en.json), the same file the Luanti example uses.

When the module is off, the game keeps running and the Godot output says `no answer from http://127.0.0.1:18770`.
