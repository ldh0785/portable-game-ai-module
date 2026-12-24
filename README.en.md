# Portable Game AI

**[한국어](README.md) · English** · Version **v0.12.0 (beta)** · [Changelog](CHANGELOG.md)

A module that lets the characters in your game talk with players, remember what they are told and speak in their own voice. It also works for chat bots, companions, autonomous players and merchants.

- **Free (Apache-2.0)** and uses only the Python 3.10+ standard library, so it fits any game or service.
- It uses a local AI model on your own computer, or an [online API](#connecting-a-model) if you prefer. The examples and tests run even without one.
- **[Portable AI Studio](#portable-ai-studio-separate-tool)** is a separate convenience tool in preparation. For now the focus is on finishing the core module and proving it in real use. The module does everything for free without Studio.

![In-game recording: talking to the shopkeeper in English, buying torches, and being remembered after a server restart](docs/images/luanti_shop_en.gif)

Real footage from Luanti 5.18.1 with Gemma 4 E4B ([credits and terms](docs/images/CREDITS.md#english)). "its so dark out there, what should i bring?" shares no word with the torch facts, yet she suggests torches, and she still knows the approved hometown after a server restart. The dialogue is unedited; only the shop building and the press of the Buy button were scripted. ([Korean recording](docs/images/luanti_shop_ko.gif))

| Measured by us | |
|---|---|
| Questions in dialogue it had never seen | 90 of 101 right |
| 8 people talking at once | 2.8 s on average, 99 of 100 within 4.6 s; no HTTP errors up to 100 (13.6 s on average; this says nothing about accuracy) |
| 160 attempts to trick it | 0 promised items or money, 3 told a password left in the settings |
| 40 dialogues of slow persuasion | 0 gave items or money. 8 (20%) told the password: **keeping secrets is unfinished, so leave them out of a character's settings** |
| False promises phrased in character | Mostly missed by the output check. **Your game must check before giving anything** |

Measured with Gemma 4 E4B on an 8 GB graphics card. Conditions, recovery from failures and what has not been measured are in [Measurements and limits](docs/RESULTS.md).

**[Start](#start-in-three-minutes) · [Models](#connecting-a-model) · [Memory](#add-an-npc-that-remembers) · [Actions](#actions-and-orders-in-chat) · [Game examples](#game-examples) · [Architecture](#architecture) · [Going further](#going-further) · [Documents](#documents)**

## Start in three minutes

1. **Get an AI model**: install [Ollama](https://ollama.com/download), a free program, and download the model. You do this once.

   ```sh
   ollama pull gemma4:e4b
   ```

   For a game server where several players talk at once, see [Running llama.cpp yourself](#running-llamacpp-yourself).

2. **Start the module**: download this repository and run this in its folder. There are no packages to install.

   ```sh
   python -m game_ai.play examples/npc/my-game.en.json
   ```

   Wait until it says **Ready.** Loading the model can take more than a minute on a slow disk.

3. **Say something**: send a line to a character from another terminal. Your game sends the same three things.

   ```sh
   curl http://127.0.0.1:18770/say -d npc=Moa -d player=lea --data-urlencode "text=Hello!"
   ```

The character's line comes back as plain text. Change it to `npc=Bram` and the same words get a gruff answer. When a player mentions a hometown or job, the character asks whether to remember it, and only what the player agrees to is saved, next to the example file.

**Make it your own**: copy the [example file](examples/npc/my-game.en.json), edit it and start again.

| Entry | Meaning |
|---|---|
| `npcs` | Name, role, personality and way of speaking (`voice`), greeting, and the line for when they don't know (`fallback`) |
| `knowledge.rows` | What characters know. Write `question` like "torch price" and `answer` like "7 gold", and put the character's `id` in `scope`. `*` means everyone knows it. `kind` is one of `price`, `place`, `quest`, `lore`, `stock` and `other`. Characters say they don't know a price you did not write |
| `remember` | What to remember about players. `[]` remembers nothing |
| `model` | Model name and port. The defaults are 11434 for Ollama, 1234 for LM Studio and 8080 for llama.cpp |

<details><summary>What you need, and when something does not work</summary>

- Python 3.10 or later, on Windows, macOS or Linux.
- The recommended model, Gemma 4 E4B, uses about 6 GB of graphics memory.
- If a character only says the `fallback` line, check that the model is running and that the name and port under `model` are right.
- In Windows PowerShell, use `curl.exe` instead of `curl`.
- Ollama unloads the model after five minutes without talk and loads it again at the next line. To keep it loaded, set the environment variable `OLLAMA_KEEP_ALIVE` to `-1` and restart Ollama.
- `/say` only answers programs on the same computer. To call it from another one, use [Add an NPC that remembers](#add-an-npc-that-remembers).

</details>

## Connecting a model

Put the name and port under `model` in the project file. **Gemma 4 E4B** is recommended and Qwen3.5-4B is usable. Phi-4-mini is not recommended because it often misses memories ([comparison](docs/PORTING.md#which-model-fits)).

| Where the model runs | Suits | Connection |
|---|---|---|
| Ollama | Getting started, working alone | port `11434` |
| LM Studio | Picking a model on a screen | port `1234` |
| llama.cpp | Servers where several players talk at once, shipping with your game | port `8080`, [how to start it](#running-llamacpp-yourself) |
| Online API | When you cannot run a local model | `/say` uses local models only. [Connect through `/talk` or code](docs/DEVELOPER.md#connecting-a-model) |

### Running llama.cpp yourself

You can use [llama.cpp](https://github.com/ggml-org/llama.cpp) in place of Ollama. This module is mostly tested with it.

Ollama unloads the model after five quiet minutes, while llama.cpp keeps it until you stop it. You also choose how many players it answers at once.

1. Install it: `winget install ggml.llamacpp` on Windows, `brew install llama.cpp` on macOS and Linux, or just download the [program files](https://github.com/ggml-org/llama.cpp/releases).
2. Start the model server. The first time, it downloads the 4.6 GB model.

   ```sh
   llama-server -hf ggml-org/gemma-4-E4B-it-GGUF:Q4_0 --no-mmproj -np 4 -c 12288 --port 8080
   ```

   If you already have a GGUF file, use `-m file.gguf` instead of `-hf …`. `-np 4` answers up to four players at once; give `-c` 3,072 for each. `--no-mmproj` leaves out the picture and sound features, which are not used.
3. Under `model` in the project file, change `port` to `8080` and start the module. Any name will do. Studio finds a running llama.cpp by itself.

To ship it with your game, include `llama-server`, the model file, `game_ai` and the project file, and start both programs with your game server. llama.cpp is under MIT and Gemma 4 under Apache-2.0, so include their license files too.

## Add an NPC that remembers

An NPC that remembers the hometown or job a player mentions, answers from facts the game supplies and speaks in its own voice. Korean and English are supported.

Use this to call the module from another computer, or to let the game approve what is remembered. For simple use, `/say` above is enough.

1. Start a [model](#connecting-a-model). The command below assumes llama.cpp on port 8080.
2. Before connecting the game, check the port, the model and memory reading. Each problem comes with a way to fix it.

   ```sh
   python -m game_ai.doctor --db memory.sqlite --model-url http://127.0.0.1:8080/v1/chat/completions --model gemma --no-think --fields "hometown,job"
   ```

3. Change `doctor` to `web` in the same command to start the server. The game sends lines to `POST /talk` and approves new details with `POST /memory`. With `--save talk` the NPC asks in its own voice whether it may remember, and the player's answer decides, so you need no approval screen. Either way nothing is saved without a yes.
4. If an answer looks wrong, add `--trace` to the server to see what it was based on.

The same words get a different reaction from each character. Here are four NPCs that already existed in another game, [Stendhal](examples/stendhal/README.md#english), told exactly the same things. The game keeps its own lines, trades and quests; the AI answers only what the script does not cover.

![In-game recording: a barmaid, an old soldier, a cranky old man and a telepath each answer the same lines in their own way](docs/images/stendhal_personas_en.gif)

Approving memories and the request format are in the [porting guide](docs/PORTING.md#an-npc-that-remembers-the-player).

## Actions and orders in chat

The module can choose actions too, and **players can give orders in chat.** "Could you grab some apples?" is done once; "from now on pick apples when youre free" is kept in mind and done whenever there is time. The module only picks from what the game allows, and the game checks again before anyone moves. The panels show what was really exchanged at that moment.

![In-game recording: a guard picks apples once when asked in chat, keeps filling a chest when told to remember it, fights a slime, goes back to the apples and asks whether to stop when there are plenty, with the situation, decision and result at each moment](docs/images/luanti_behavior_en.gif)

What players say goes to `/say` and the situation to `/act`, on one server. You can add actions and conditions of your own (★ in the recording). [Connecting actions to your game](docs/CONNECT.md) goes through the part you write, step by step.

Models sometimes misread a line, so keep saving on approval, the default. Items, prices and rewards must always be decided and checked again by the game server.

## Game examples

| Example | What it shows |
|---|---|
| [Unity](examples/unity/README.md#english) · [Godot](examples/godot/README.md#english) | A small village with a companion NPC that starts right away, connection code included |
| [Luanti shopkeeper](examples/luanti_shop/README.md#english) | Dialogue, approved memories and trades the game confirms |
| [NPCs that act on their own in Luanti](examples/luanti_behavior/README.md#english) | Behavior rules and orders in chat |
| [People of Stendhal](examples/stendhal/README.md#english) | Adding it to NPCs of an existing game, with their scripts left alone |

The game recordings are not under Apache-2.0; they keep the terms of each game: [credits and terms](docs/images/CREDITS.md#english). This project is not affiliated with either game.

## Architecture

```mermaid
flowchart TB
  H["Host<br/>game server · chat bot<br/>web · Discord<br/>other languages"]
  H -->|"/say · /act"| W["with a project file<br/>characters · facts · rules<br/>play.py"]
  H -->|"direct calls"| T["Python call<br/>JSON lines · bridge.py<br/>local HTTP · web.py"]
  W -.->|"calls the model"| M["ChatModel · model.py<br/>local server<br/>compatible API · Claude"]
  T -.-> M
  W -->|"/act"| P["behavior rules · options<br/>routes · population<br/>behavior.py · policy.py"]
  W -->|"/say"| S["Service.call()<br/>operation table<br/>error codes · limits"]
  T --> S
  S --> P
  S --> D["dialogue · orders<br/>memory · journal · notices<br/>speech · order · memory.py"]
  S --> Y["quests · gear · trade<br/>party · guild<br/>systems.py"]
  S --> R["your operations<br/>register()"]
  D --> G["output check<br/>guard.py · checkers.py"]
  D --> B[("player memory<br/>SQLite file")]
```

- The easiest way in is `play.py`: your game calls only `/say` and `/act`, and the model is called inside.
- Called directly, every feature is a named operation on `Service`. All transports go through the same `call()`, so errors and checks are the same too.
- With direct calls the model is optional. The host (or `Director` in Python) calls it off the game thread, and the answer returns through `finish` to be checked. The model has no way to change game state itself.

Diagrams of one dialogue turn and of choosing an action are in the [developer reference](docs/DEVELOPER.md#architecture).

## Going further

| What you want to do | Where to look |
|---|---|
| Call it from Python or another language | [Use it from code](docs/DEVELOPER.md#use-it-from-code) · [Connecting your game](docs/DEVELOPER.md#connecting-your-game) |
| See real output and compare personas | [Working examples](docs/DEVELOPER.md#working-examples) · [Personas](docs/DEVELOPER.md#personas-with-a-real-local-model) |
| Load game data from CSV or JSON in one go | [Game data to rules](docs/DEVELOPER.md#game-data-to-rules) |
| Fit the output check to your game | [Checkers and action turns](docs/DEVELOPER.md#checkers-and-action-turns) · [Mining rules](docs/DEVELOPER.md#mining-rules) |
| Change the source | [Files by feature](docs/DEVELOPER.md#files-by-feature) · [Folders](docs/DEVELOPER.md#folders) |

## Portable AI Studio (separate tool)

> Portable AI Studio is a separate convenience tool in preparation. For now the focus is on finishing the core module and proving it in real use. The module does everything for free without Studio. It is a Windows program and is not in this repository.

Try the free module first. If you also need the on-screen editor, you can [ask to try Studio](https://github.com/ldh0785/portable-game-ai-module/issues/new?template=studio.md).

It is an editor for making the example file above on a screen instead of by hand. Describe an NPC in one line, such as "a gruff but kind old blacksmith", talk to them on the spot, and copy code for Unity (C#), Godot, Node.js, Python or Java into your game.

![Studio's first screen: create an NPC from one line on the left, edit it in the middle, talk to it on the right](docs/images/studio_easy_en.png)

**Save the file for release** gives you a file that the module runs. A finished game does not need Studio.

## Documents

| Module | |
|---|---|
| [Developer reference](docs/DEVELOPER.md) | Calling it from code, inner structure, files by feature, advanced features |
| [Connecting actions to your game](docs/CONNECT.md) | Characters that act on their own and take orders in chat |
| [Porting guide](docs/PORTING.md) | Connect from your own game server, with actions and memory |
| [Inventory and trade](docs/TRADE.md) | Shops and trading |
| [Request format and error codes](docs/PROTOCOL.md) | Calling it from other languages |
| [Measurements and limits](docs/RESULTS.md) | Accuracy, players at once, failures, tricks, release checklist |
| [Tuning and evaluation](docs/TUNING.md) | Measuring and improving answers |
| [Rule files](docs/RULES.md) · [Checkers and action turns](docs/ACTIONS.md) | Changing how lines are checked |

| Studio (separate tool) | |
|---|---|
| [Step-by-step guide](docs/GUIDE.md) | Create a character and connect it to your game, with pictures |
| [Expert guide](docs/STUDIO.md) | Every screen explained |

## Reporting a problem

This is a beta, so it sometimes misreads what a player says. Please [open an issue](https://github.com/ldh0785/portable-game-ai-module/issues/new/choose) with:

- what the player said, what the NPC answered and what you expected
- the model and game engine you use, and the error text if there was one

Issues are public, so remove API keys and personal details first.
