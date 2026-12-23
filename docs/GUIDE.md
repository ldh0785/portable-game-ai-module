# Step-by-step guide

[한국어](GUIDE_KO.md)

Steps 1 to 3 need no programming. Only step 4, connecting your game, asks you to paste some code once.

| Step | What you do |
|---|---|
| [1. Start Studio](#1-start-studio) | Install and open it |
| [2. Create a character](#2-create-a-character) | Describe them in one line |
| [3. Talk to them](#3-talk-to-them) | Adjust until you like them |
| [4. Add them to your game](#4-add-them-to-your-game) | Copy and paste the code |
| [5. Go into detail](#5-go-into-detail) | Use the expert version only when you need it |
| [6. Release your game](#6-release-your-game) | Run the characters without Studio |

Stuck? See [When something does not work](#when-something-does-not-work).

## 1. Start Studio

Studio is a program for Windows 10 and 11. It is sold separately (release in preparation) and is not part of this repository. A finished game needs only the free module from this repository.

To try it first, get the [free demo](https://github.com/ldh0785/portable-game-ai-module/releases). It has the Easy version with room for 2 characters that you can connect to your game, and no limit on time or talk. The file for a finished game is saved with the full version. What you make carries over to the full version.

1. Double-click the `PortableAIStudio-Setup` file to install it. It needs neither administrator rights nor Python.
2. Open **Portable AI Studio** from the Start menu. When you close its window, the characters stop answering.

A green dot and **AI Connected** at the top mean you are ready. If you do not see them, follow the page: install Ollama, a free program, then press **Download the model**. You only do this once.

## 2. Create a character

Describe the character in one line on the left and press **Create with AI**.

> a cheerful, chatty old innkeeper

After a few seconds the name, personality and greeting are filled in. Change anything you do not like. It is saved by itself.

![Create on the left, edit in the middle, talk on the right](images/studio_easy_en.png)

**Getting good results**

- **Personality and way of speaking** matters most. "Calls everyone 'dear' and keeps it short" works far better than "friendly".
- Under **What they know**, write what this character must answer correctly, one `question = answer` per line.

  ```text
  room price = 5 gold a night
  bath = in the back yard
  ```

  A player who asks "how much to stay here?" still gets the right answer, in the character's own words.
- A character says they do not know a **price** you did not write (the box below turns this off). Places and stories may still be made up, so write down whatever must not be wrong.

## 3. Talk to them

Talk on the right as if you were a player. Say "I come from Bristol" and the character asks whether to remember it. Answer "sure" and it appears next to **Remembered**, above the text box. Click it to forget it.

This is only a trial and never mixes with what your game's players said. Choose what is remembered under **More**.

## 4. Add them to your game

1. Under **Add to your game**, choose your engine or language.
2. Follow the steps shown, press **Copy code** and paste it.
3. Run your game and speak to the character.

![The steps and the code, with the lines from the game below](images/studio_connect_en.png)

When the box below the code turns green and says **Your game is connected**, it works. It shows what came from the game and what the character said. When it is red, it also says what to fix.

Your game sends three things.

| Name | Meaning | Example |
|---|---|---|
| `npc` | The name of the character spoken to | `Moa` |
| `player` | An ID for the player. It must differ between people, or their memories mix | `lea` |
| `text` | What the player said, read up to 120 letters | `Hello!` |

Your engine is not listed? Anything that can send text to a web address works. Send the three fields to `http://127.0.0.1:18770/say` and the character's line comes back as text.

**When a value keeps changing in your game**, send its current value along. It comes before what you wrote in Studio.

```json
{"npc": "Moa", "player": "lea", "text": "how much is a torch?", "facts": {"torch price": "9 gold"}}
```

## 5. Go into detail

Press **Expert** at the top right. You keep editing the same characters, and your changes are saved when you switch. The expert version is in Korean only. Open **무엇을 하고 싶나요?** (What do you want to do?) at the top and choose a task to open the right screen.

![The expert version's task list](images/studio_expert_en.png)

| When | Choose |
|---|---|
| A character makes up places or quests | **모르는 건 지어내지 않게** (Do not make things up) → choose the category and set it to **제한형** (limited) |
| You have dozens of facts | **아는 것 한꺼번에 넣기** (Add many facts) → a CSV file |
| Something must never be said | **특정 말 막기** (Block words) |
| You wonder why they said that | **왜 그렇게 답했는지 보기** (See why) |
| A player wants to be forgotten | **플레이어 기억 보고 고치기** (Player memories) |

Within the expert version, press **저장** (Save) at the top right for the game to use a change. Every feature is explained in the [expert guide](STUDIO.md).

## 6. Release your game

Studio answers while you make the game, but the finished game does not need it. The free module `game_ai` answers at the same address in the same way, so **your game's code stays as it is**.

1. At the bottom of **Add to your game**, press **Save the file for release** to get `my-game.json`.
2. Put that file and the `game_ai` folder of this repository with your game server. The module runs on Python 3.10 or later and needs no other packages.
3. Start your AI model, then run:

   ```sh
   python -m game_ai.play my-game.json
   ```

What players tell the characters is kept in `my-game.sqlite3` next to the file. If Studio is open on the same computer, close it first, because both use the same address.

## When something does not work

| What you see | What to do |
|---|---|
| Studio says it could not start | Restart the computer and open it again. If that does not help, send us the log file named on the screen |
| Studio opens in your web browser | You can use it as it is. With Microsoft Edge WebView2 installed, it opens in its own window |
| No AI model is found | Start Ollama. The page changes by itself once it is found. A running [llama.cpp](../README.md#running-llamacpp-yourself) works too |
| The character only says **When they do not know** | Look at the AI status at the top. If it is connected, write the answer under **What they know** |
| Nothing shows up when you speak in the game | Is Studio open? Are the game and Studio on the same computer? Is the number in the address (18770) the same as in the code on the page? |
| `No character is called …` | The game sent a different name. Use one of the names listed |
| The answer is empty | The same player spoke again before the answer came. Just do not show empty lines |
| Only the first answer is slow | The model is being loaded. Once **Getting ready to talk** at the top is gone, answers come faster |
| The way of speaking drifts | Write the tone and favourite words under **Personality and way of speaking** |

## Giving an NPC orders in chat

Send what players may ask for as `orders` with `/say`, and what the player asked for comes back as `order`. Your game then does it.

```json
{"npc": "Rook", "player": "lea", "text": "could you grab some apples?", "orders": {"farm": ["pick apples", "fruit", "hungry"]}}
```

```json
{"line": "I'll get the apples.", "order": "farm"}
```

[Connecting actions to your game](CONNECT.md) shows `routines`, which keep what a player asks for from now on, and how characters act on their own. Studio writes the connection code for you.

## Opening your game to many players

`/say` only accepts calls from the same computer. Run `game_ai.play` on the same computer as your game server and it can talk with every player who connects. To call it from another computer, or to have your game approve what is saved, see the [porting guide](PORTING.md).
