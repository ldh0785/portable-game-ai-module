# Unity 동료 NPC / A companion NPC in Unity

[Unity](https://unity.com/) 6에서 바로 켜 보는 작은 마을입니다. 동료 로크는 채팅으로 시킨 일을 하고, 기억해 두라는 일은 틈날 때마다 하고, 적이 오면 싸웁니다. [English](#english)

![로크가 채팅으로 부탁받은 사과를 한 번 따 오고, 기억해 두라고 하자 틈날 때마다 따서 상자에 넣고, 슬라임과 싸운 뒤 다시 사과를 따다가, 그만 따라는 말에 멈추는 실제 게임 화면](../../docs/images/unity_village_ko.gif)

Unity 6.3에서 빌드한 실제 게임 화면입니다. 오른쪽 칸은 게임과 모듈이 주고받은 내용입니다. 말하는 시점과 슬라임 등장은 스크립트로 했고, NPC의 대답과 행동은 모두 모듈이 정했습니다. 모델은 Gemma 4 E4B입니다.

## 실행

1. 저장소 폴더에서 모듈을 켭니다. 모델은 [3분 만에 시작하기](../../README.md#3분-만에-시작하기)처럼 준비합니다. 모델이 없어도 규칙대로 움직이기는 합니다.

   ```sh
   python -m game_ai.play examples/luanti_behavior/village.ko.json
   ```

2. Unity Hub에서 이 폴더를 **Add project from disk**로 추가해 엽니다. 빈 장면에서 그대로 재생(▶)을 누르면 마을이 만들어집니다.

**WASD**로 걷고, **Enter**를 눌러 말하고, **F2**로 슬라임을 부릅니다. 키가 안 들으면 게임 화면을 한 번 클릭하세요. 게임의 언어는 컴퓨터 언어를 따릅니다. 빌드한 게임은 `-ko`나 `-en`을 붙여 켜면 바뀝니다.

| 이렇게 말하면 | 이렇게 됩니다 |
|---|---|
| "로크, 사과 좀 따 줄래?" | 한 번 하고 끝냅니다 |
| "앞으로 한가하면 사과 따. 기억해 둬" | 틈날 때마다 합니다. 게임을 껐다 켜도 남습니다 |
| "이제 사과 그만 따" | 그만둡니다 |
| "난 부산에서 왔어" | 기억해도 되는지 묻고, 나중에 떠올립니다 |

## 내 게임에 쓰기

| 파일 | 하는 일 |
|---|---|
| [Guard.cs](Assets/Guard.cs) | 동료의 판단. Portable AI Studio가 만든 **Unity 연결 코드**에 `[Blank 1]`~`[Blank 4]`를 채운 것입니다 |
| [Villager.cs](Assets/Villager.cs) | 주인이 없는 NPC의 판단 |
| [Person.cs](Assets/Person.cs), [Slime.cs](Assets/Slime.cs), [Village.cs](Assets/Village.cs) | 걷기, 적, 마을과 화면. 내 게임에 이미 있는 부분입니다 |

내 게임에는 `Guard.cs`만 가져가서 빈칸 네 군데를 내 게임의 함수로 바꾸면 됩니다. 순서는 [게임에 행동 붙이기](../../docs/CONNECT_KO.md)에 있습니다. 규칙과 인물은 [village.ko.json](../luanti_behavior/village.ko.json)에 있고, Luanti·Godot 예제와 같은 파일입니다.

모듈이 꺼져 있으면 게임은 멈추지 않고 계속되며, Unity Console에 `no answer from http://127.0.0.1:18770`이라고 나옵니다.

## English

A small village you can start right away in [Unity](https://unity.com/) 6. Rook, your companion, does what you ask in chat, keeps doing what you tell him to remember, and fights when an enemy comes.

![In-game recording: Rook picks apples once when asked in chat, keeps filling the chest when told to do it from now on, fights a slime, goes back to the apples, and stops when told to stop picking](../../docs/images/unity_village_en.gif)

This is real footage of a build made with Unity 6.3. The panel on the right shows what the game and the module sent each other. A script timed the chat lines and brought the slime. The module chose every answer and every NPC action, with Gemma 4 E4B as the model.

### Run it

1. Start the module from the repository folder. Prepare a model as in [Start in three minutes](../../README.en.md#start-in-three-minutes); without one the NPCs still act by their rules.

   ```sh
   python -m game_ai.play examples/luanti_behavior/village.en.json
   ```

2. In Unity Hub, add this folder with **Add project from disk** and open it. Press Play (▶) in the empty scene and the village builds itself.

Walk with **WASD**, press **Enter** to talk and **F2** to bring a slime. If the keys do nothing, click the game view once. The game follows the language of your computer. A built game takes `-ko` or `-en`.

| Say this | And this happens |
|---|---|
| "Rook, could you pick some apples?" | He does it once |
| "from now on, pick apples whenever you're free" | He does it in his free time, even after a restart |
| "stop picking apples now" | He stops |
| "I'm from Lisbon" | He asks whether to remember it, and recalls it later |

### Use it in your game

| File | What it does |
|---|---|
| [Guard.cs](Assets/Guard.cs) | The companion's mind: the **Unity connection code** Portable AI Studio writes, with `[Blank 1]` to `[Blank 4]` filled in |
| [Villager.cs](Assets/Villager.cs) | The mind of an NPC without an owner |
| [Person.cs](Assets/Person.cs), [Slime.cs](Assets/Slime.cs), [Village.cs](Assets/Village.cs) | Walking, the enemy, the village and the screen: parts your game already has |

Take `Guard.cs` and replace the four blanks with functions of your own game. [Connecting actions to your game](../../docs/CONNECT.md) goes through it step by step. The rules and characters are in [village.en.json](../luanti_behavior/village.en.json), the same file the Luanti and Godot examples use.

When the module is off, the game keeps running and the Unity Console says `no answer from http://127.0.0.1:18770`.
