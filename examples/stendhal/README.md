# 원래 있던 NPC에 자유 대화와 기억 붙이기 / Free talk and memory for NPCs that already exist

공개 2D 온라인 RPG [Stendhal](https://stendhalgame.org/)의 NPC에 대화와 기억을 붙이는 예제입니다. [English](#english)

- 게임을 다시 빌드하지 않습니다. 대본 파일 하나만 넣습니다.
- 원래 대사·상점·퀘스트가 항상 먼저입니다. 게임 대본이 답하지 못한 말만 AI로 갑니다.
- 물건값은 게임의 상점 표에서 읽습니다. AI는 말만 하며 물건이나 퀘스트를 움직이지 못합니다.
- AI 서버가 꺼져 있으면 인물별 예비 대사로 답하고, 원래 대본은 그대로 됩니다.

## 같은 말, 다른 사람

![네 인물에게 같은 말을 건넨 실제 게임 화면. 선술집 종업원은 위로하고, 노병은 무뚝뚝하고, 노인은 놀리고, 수행자는 몽롱하게 답한다](../../docs/images/stendhal_personas_ko.gif)

네 플레이어가 동시에 같은 말을 했습니다. 기억해도 될지 묻는 말도 인물마다 다릅니다.

| 플레이어 | 마거릿(선술집 종업원) | 하윤(은퇴한 노병) | 모노게네스(심술궂은 노인) | 이오(신전의 수행자) |
|---|---|---|---|---|
| 저 좀 응원해 주세요 | 어머, 힘내세요! 제가 응원해 드릴게요. | 응원 같은 건 없다. | 응원이라니, 그런 걸 해줄 순 없지. 히히히. | …응원이라… 그 마음의 떨림이 느껴지나 보군요. |
| 제 직업은 제빵사예요 | 어머, 제빵사시군요! 제가 기억해 두면 될까요? | 제빵사라는 거, 내가 기억해 두면 되나? | 히히히, 제빵사라... 기억해 두누? | …제빵사라... 기억해도 괜찮으시겠습니까... |
| 제 직업이 뭐라고 했죠? | 어머, 손님 직업은 제빵사시라고 들었어요. | 제빵사다. | 제빵사라 했구먼. | …직업은 제빵사라고 하셨지요. |

## 대화, 거래, 기억

![선술집에서 맥주값을 묻고 원래 대본으로 맥주를 산 뒤, 서버를 껐다 켜도 고향을 기억하는 실제 게임 화면](../../docs/images/stendhal_tavern_ko.gif)

"맥주 얼마예요?"는 AI가, "buy beer"와 "yes"는 원래 게임 대본이 처리합니다. 뒷부분은 게임 서버와 AI 서버를 껐다 켠 다음입니다.

두 화면 모두 Gemma 4 E4B를 연결한 Stendhal 1.49입니다. 대사는 편집하지 않았습니다. 플레이어 이동, 채팅 입력, 시작 돈은 스크립트로 했고 화면은 필요한 부분만 잘라 붙였습니다. 그림은 [Stendhal](https://github.com/arianne/stendhal)의 것이며 게임과 각 그림의 이용 조건을 따릅니다([제작자와 조건](../../docs/images/CREDITS.md)). 게임 파일은 이 저장소에 들어 있지 않습니다.

## 실행

1. [Stendhal 서버](https://stendhalgame.org/wiki/Host_a_Stendhal_Server)를 준비하고 [game_ai.lua](game_ai.lua)를 서버의 `data/script/region/`에 복사합니다.
2. 모델 서버를 켜고, 이 저장소 폴더에서 AI 서버를 켭니다. 모델 주소와 이름은 쓰는 것으로 바꾸세요.

   ```sh
   python -m game_ai.web --db stendhal.sqlite --model-url http://127.0.0.1:8080/v1/chat/completions --model gemma --no-think --save talk --fields "고향,직업,좋아하는 음식"
   ```

3. `runserver`에 설정을 붙여 게임 서버를 켭니다.

   ```sh
   runserver.bat -Dgame_ai.language=ko
   ```

   AI 서버 주소가 다르면 `-Dgame_ai.url=127.0.0.1:8766`처럼 적습니다.

4. NPC 앞에서 "안녕하세요"나 "hi"로 말을 겁니다. 대화는 "bye"로 끝냅니다.

게임 자체는 영어라서 거래와 퀘스트 말은 영어 그대로입니다("buy beer", "yes").

## 다른 NPC로 바꾸기

[game_ai.lua](game_ai.lua) 위쪽 `PEOPLE`에 게임 속 이름으로 한 칸을 더 적으면 됩니다. `voice`에는 성격과 말투, `line`에는 대표 대사, `fallback`에는 모를 때 할 말을 적습니다. `shop`은 게임의 상점 이름, `facts`는 그 인물이 아는 질문과 답입니다.

## 확인한 것과 한계

- 한국어·영어 각각 네 명이 동시에 네 NPC와 대화해, 여덟 명 모두 직업을 저장하고 다시 맞게 들었습니다. 원래 초보 안내·거래 대본도 그대로 이어졌습니다.
- 게임 대본에 있는 낱말로 시작하는 말은 대본이 먼저 답합니다. 예/아니요를 기다리며 딴말을 막는 NPC도 원래대로 막습니다.
- "늑대한테 지고 검까지 잃어버렸어요"에 "그게 무슨 소리냐"처럼 딴청을 부리는 답이 가끔 나옵니다.

## English

This attaches free talk and memory to the NPCs of [Stendhal](https://stendhalgame.org/), an open source 2D online RPG.

- The game is not rebuilt. You add one script file.
- The game's own lines, shops and quests always come first. Only what the script has no answer for goes to the AI.
- Prices are read from the game's shop table. The AI only talks; it cannot move an item or a quest.
- With the AI server off, each character uses their own fallback line and the original script works as before.

### Same words, different people

![In-game recording: four characters answer the same lines. The barmaid comforts, the old soldier is gruff, the old man mocks, the telepath is dreamy](../../docs/images/stendhal_personas_en.gif)

Four players said the same things at the same time. Even the question whether they may remember something differs.

| Player | Margaret, barmaid | Hayunn, retired soldier | Monogenes, cranky old man | Io, telepath |
|---|---|---|---|---|
| could you cheer me up a bit? | Why don't you have a nice drink, dear? | A soldier's job is to stand tall, recruit. | Hee hee hee, you'll have to find your own cheer. | A gentle melody might soothe the echoes in your mind... |
| I work as a baker. | A baker, dear? Can I jot that down for you? | Baker, recruit? You want me to file that away? | Hee hee hee, a baker, you say? Hee hee, should I keep that? | A baker... may I hold that thought... ? |
| what do i do for a living? | You say you work as a baker, dear. | Your job is baker, recruit. | You are a baker. | ...The scent of warm bread clings to your spirit, you are a baker... |

### Talk, trade, memory

![In-game recording: asking the price of beer, buying it through the original script, and being remembered after a server restart](../../docs/images/stendhal_tavern_en.gif)

The AI answers "how much for a beer?"; the game's own script handles "buy beer" and "yes". The last part is after both the game server and the AI server were restarted.

Both recordings are Stendhal 1.49 with Gemma 4 E4B. The dialogue is unedited. Moving the players, typing the chat and the starting money were scripted, and the pictures are cropped to the parts that matter. The graphics belong to [Stendhal](https://github.com/arianne/stendhal) and follow the terms of the game and of each picture ([authors and terms](../../docs/images/CREDITS.md#english)). No game file is included in this repository.

### Run it

1. Set up a [Stendhal server](https://stendhalgame.org/wiki/Host_a_Stendhal_Server) and copy [game_ai.lua](game_ai.lua) to its `data/script/region/`.
2. Start your model server, then the AI server from this repository's folder. Change the model address and name to yours.

   ```sh
   python -m game_ai.web --db stendhal.sqlite --model-url http://127.0.0.1:8080/v1/chat/completions --model gemma --no-think --save talk --fields "hometown,job,favorite food"
   ```

3. Start the game server with `runserver`. If the AI server is elsewhere, add `-Dgame_ai.url=127.0.0.1:8766`.
4. Say "hi" to an NPC, and "bye" to leave.

### Other NPCs

Add an entry to `PEOPLE` at the top of [game_ai.lua](game_ai.lua) under the character's name in the game: `voice` for personality and speech, `line` for a typical line, `fallback` for what they say when they do not know. `shop` is a shop name from the game, `facts` are questions the character knows the answers to.

### Checked, and limits

- In Korean and in English, four players talked to four NPCs at once. All eight had their job saved and told back correctly, and the original tutorial and trade scripts carried on.
- Lines that match the game's script are answered by the script. An NPC that insists on a yes or no still insists.
- Now and then a character shrugs off what was said, such as "Hee hee hee, a wolf, you say?".
