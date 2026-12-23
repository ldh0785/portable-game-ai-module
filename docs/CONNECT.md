# Connecting actions to your game

How to make characters act on what happens and do what players ask in chat. For talk alone, the [step-by-step guide](GUIDE.md) is enough.

## Who does what

| Where | What it does |
|---|---|
| **The module** (`game_ai`) | Picks one of the actions your game says are possible right now, by your rules. Reads which order a player's line holds, and answers |
| **Your game** (the part you write) | Reports the situation, checks the chosen action again and really moves the character |

The module knows nothing about movement or combat in your game. That is why it fits any game, and also why **walking, fighting or raising a shield has to exist in your game.** Calling the functions you already have is enough.

Choosing an action needs no AI model. A model only reads what players say and answers.

## 1. Write down actions and conditions

Start with what is built in.

- **Actions:** follow, fight, recover, run away, gather, trade, chat, rest and more
- **Conditions:** health, danger, an enemy, distance to a player, distance to the owner, level, money, free bag slots, an open shop

Add what is missing. In Studio this is **전문가용 → 행동 패턴 → 우리 게임 행동·조건** (Expert → Behaviour patterns → Our game's actions and conditions).

![Adding the actions "raise the shield" and "refuel" and the condition "fuel" for a spaceship game](images/studio_own_actions.png)

Every game has its own.

| Game | Actions | Conditions |
|---|---|---|
| Spaceship | raise the shield `shield`, refuel `refuel` | fuel `fuel` (0 to 100%), docked `docked` |
| Restaurant | wash the dishes `wash`, seat guests `serve` | dirty plates `dishes`, guests waiting `waiting` |
| Farm | water the crops `water`, mend the fence `mend` | soil moisture `moisture`, raining `raining` |

An action marked **위급할 때도 할 수 있음** (allowed in an emergency) can be chosen at critical health or in danger. Otherwise recovery and escape come first then.

Without Studio, write it into the project file.

```json
"game": {
  "actions": {"shield": {"name": "raise the shield", "urgent": true}, "refuel": {"name": "refuel", "urgent": false}},
  "numbers": {"fuel": {"name": "fuel", "max": 100, "unit": "%"}},
  "flags": {"docked": "docked"}
}
```

## 2. Set the rules

List what to do when, from the top. The first rule whose conditions match is chosen.

1. In danger: **raise the shield**
2. Fuel at 20% or less and docked: **refuel**
3. More than 8 tiles from the owner: **follow**
4. Always: **rest**

A character that follows a player and takes orders is a **동료** (companion). In **상황 시뮬레이션** (Simulation) on the right, set the fuel to 10 and see what is chosen, without your game.

## 3. Get the code

Press **게임에 연결** (Connect to your game) under **행동 패턴** and choose your engine. The code already holds your actions and conditions.

![Connection code for Unity with blanks for the shield, refuelling, following and waiting](images/studio_code_en.png)

Sending, receiving and the check right before acting are complete. Four blanks remain, which only your game can fill.

| Blank | What goes in | Example (Unity) |
|---|---|---|
| **1. The situation** | Values from your game. Health runs from 0 to 1 | `Pair("fuel", ship.Fuel)` |
| **2. Is it possible?** | True only when it can really be done now | `case "refuel": return ship.Docked;` |
| **3. The real action** | Call a function of your game | `case "refuel": ship.StartRefuel(); break;` |
| **4. Show the line** | A speech bubble or the chat | `bubble.text = line;` |

Two more calls tell the code what happened.

- **`Changed`**: call it when the situation changes, such as a new enemy or lost health. Answers to older questions are dropped.
- **`Finished`**: call it when an order is done. Without it the character keeps doing it.

Blank 3 is called again every half second. If the action is already running, let it carry on instead of starting over.

**Not a programmer?** Press **코딩 AI용 요청문 복사** (Copy a request for a coding AI) and paste it into the coding assistant you use. It holds the code, what to fill in and what must not be changed. Run and check what you get back.

The [Unity](../examples/unity/README.md#english) and [Godot](../examples/godot/README.md#english) examples show the code with every blank filled in, ready to run. Without Studio, follow one of these or the [Luanti one](../examples/luanti_behavior/README.md#english) and call `POST /act` and `POST /say`.

## 4. Orders in chat

The code for a companion already has this. Call `Hear` when a player speaks.

- Add words your players may use to **what can be asked for (`ORDERS`)** and more lines are understood: `["refuel", "gas", "tank"]`
- **An order** is done once. Only what comes with words such as **"from now on", "every day" or "remember"** is kept.
- Name the order that ends the current task `stop`. If a routine is in mind, the character asks whether to drop that too.

**The character asks back only in these cases.**

| The player says | The character |
|---|---|
| "no need to refuel anymore" | stops at once |
| "the tank is full now" | asks "Shall I stop refuelling?" Without an answer nothing changes |
| "fuel got expensive again" | just talks |
| something your game marked as important | confirms once, even when the order is clear |
| the same order for the third time | does it and asks once "Shall I do that by myself from now on?", if an order and a routine share the name |

Name what is hard to undo in `confirm` with `/say`.

```json
{"npc": "Rook", "player": "lea", "text": "sell everything in the store",
 "orders": {"sell_all": "sell everything in the store"}, "confirm": ["sell_all"]}
```

At first `order` is empty and only a question comes back. When the player says "yes, sell it", you get `"order": "sell_all"`.

Lines are sometimes misread. On sentences not used during development, 2 of 20 unclear lines such as "the tank is full now" were taken as an order to stop, and 1 of 37 unrelated lines brought a needless question. Use `confirm` for anything that costs money or items, and check once more in your game.

## 5. Check it

1. Change the situation and see whether the character follows your rules.
2. Bring in an enemy or remove the target in the middle of an action. If the character runs to a target that is gone, `Changed` is missing or blank 2 is always true.
3. Give an order as another player. Anyone but the owner should only get talk.

| What you see | What to do |
|---|---|
| It never does anything | Check whether blank 2 is false for everything and whether health is sent as 0 to 1 |
| It repeats an order forever | Call `Finished` where the task ends |
| It twitches on the spot | Blank 3 starts over on every call |
| A rule matches but is not chosen | Check that the value is sent. A condition without a value does not match |
| It does not understand a line | Add words to what can be asked for |
| `has no behavior rules in this project` | Apply a pattern to this character and save |
