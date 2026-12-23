# 말하고 기억하고 물건을 파는 상점 주인 / A shopkeeper who talks, remembers and sells

[Luanti](https://www.luanti.org/)의 Minetest Game에 그대로 넣어 쓰는 완성 예제입니다. [English](#english)

- 가까이에서 채팅하면 상점 주인이 자기 말투로 답합니다. 값과 재고는 게임이 매번 새로 알려 줍니다.
- 플레이어가 고향·직업·좋아하는 음식을 말하면 상점 주인이 자기 말투로 기억해도 될지 묻습니다. "네"처럼 답하면 저장하고, 거절하거나 딴말을 하면 저장하지 않습니다. 게임을 껐다 켜도 남습니다.
- 물건은 오른쪽 클릭으로 여는 창에서만 삽니다. 거리·재고·돈·가방 공간은 게임 서버가 다시 확인하므로, AI가 무슨 말을 해도 물건이 움직이지 않습니다.
- AI 서버가 꺼져 있어도 상점 창은 그대로 됩니다.

![한국어로 상점 주인과 대화하고 횃불을 산 뒤, 서버를 껐다 켜도 고향을 기억하는 실제 게임 화면](../../docs/images/luanti_shop_ko.gif)

Gemma 4 E4B를 연결한 Luanti 5.18.1 실제 게임 화면입니다. 낱말이 겹치지 않는 "밤길이 어두운데 뭐 챙겨야 돼?"에도 횃불을 권하고, 승인한 고향은 서버를 껐다 켠 뒤에도 기억합니다. 대사는 편집하지 않았고, 시험용 상점 건물과 구매 버튼 누르기만 스크립트로 했습니다.

그림 속 블록과 아이템은 [Minetest Game](https://github.com/luanti-org/minetest_game)의 것이며 CC BY-SA 3.0을 따릅니다. [출처와 이용 조건](../../docs/images/CREDITS.md)

## 실행

1. `examples/luanti`를 `game_ai_live`라는 이름으로, `examples/luanti_shop`을 `game_ai_shop`이라는 이름으로 월드의 `worldmods`에 복사합니다.
2. 게임 서버의 `minetest.conf`에 적습니다.

   ```ini
   secure.http_mods = game_ai_live
   game_ai_shop.language = ko
   ```

3. 모델 서버를 켜고, 저장소 폴더에서 AI 서버를 켭니다. 모델 주소와 이름은 쓰는 것으로 바꾸세요.

   ```sh
   python -m game_ai.web --db shop.sqlite --model-url http://127.0.0.1:8080/v1/chat/completions --model gemma --no-think --save talk --fields "고향,직업,좋아하는 음식"
   ```

4. 게임에서 `/shopkeeper`를 치면 서 있는 자리에 상점 주인이 생깁니다(`server` 권한 필요).

| 하는 일 | 방법 |
|---|---|
| 말하기 | 5칸 안에서 채팅 |
| 물건 사기 | 상점 주인을 오른쪽 클릭 |
| 기억 승인·거절 | 상점 주인의 질문에 채팅으로 대답. 서버를 `--save talk` 없이 켰다면 `/remember yes`, `/remember no` (새 값을 물으면 `/remember yes 새 값`) |
| 기억 보기·지우기 | `/remember list`, `/remember forget 고향` |

## 내 서버에 맞추기

[init.lua](init.lua) 위쪽의 `GOODS`(물건·값·재고), `COIN`(화폐), `PERSONA`(이름·성격·말투), `FIELDS`(기억할 항목)만 바꾸면 됩니다.

사실 문장에는 숫자의 뜻을 하나씩만 담으세요. "횃불 4개에 금덩이 1개이고, 19번 더 팔 수 있어요"처럼 값과 재고를 한 문장에 섞었더니 Gemma 4 E4B가 둘을 자주 뒤섞었습니다. "횃불 값은 4개에 금덩이 1개예요. 재고가 있어서 살 수 있어요."로 바꾼 뒤에는 한국어·영어 48번 모두 값을 맞게 말했습니다. 그래도 정확한 값은 상점 창이 기준입니다.

Luanti 5.18.1에서 두 명이 동시에 접속해 한국어와 영어로 대화, 승인·거절·삭제, 서버를 껐다 켠 뒤의 기억, 돈 부족·품절·먼 거리·조작한 요청 거절을 확인했습니다.

## English

A complete example you can drop into Minetest Game on [Luanti](https://www.luanti.org/).

- Chat nearby and the shopkeeper answers in character. The game supplies prices and stock afresh each time.
- When a player mentions their hometown, job or favorite food, she asks in her own words whether she may remember it. "Sure" saves it; a no, or talk of something else, does not. Memories survive a restart.
- Goods are bought only in the window opened by right-clicking. The game server checks distance, stock, money and bag space again, so no item moves whatever the AI says.
- The shop window works even when the AI server is off.

![In-game recording: talking to the shopkeeper in English, buying torches, and being remembered after a server restart](../../docs/images/luanti_shop_en.gif)

Real footage from Luanti 5.18.1 with Gemma 4 E4B. "its so dark out there, what should i bring?" shares no word with the torch facts, yet she suggests torches, and she still knows the approved hometown after a server restart. The dialogue is unedited; only the shop building and the press of the Buy button were scripted.

Blocks and items in the picture come from [Minetest Game](https://github.com/luanti-org/minetest_game), under CC BY-SA 3.0. [Credits and terms](../../docs/images/CREDITS.md#english)

### Run it

1. Copy `examples/luanti` to the world's `worldmods` as `game_ai_live`, and `examples/luanti_shop` as `game_ai_shop`.
2. Add to the game server's `minetest.conf`:

   ```ini
   secure.http_mods = game_ai_live
   game_ai_shop.language = en
   ```

3. Start your model server, then the AI server from the repository folder. Change the model address and name to yours.

   ```sh
   python -m game_ai.web --db shop.sqlite --model-url http://127.0.0.1:8080/v1/chat/completions --model gemma --no-think --save talk --fields "hometown,job,favorite food"
   ```

4. Type `/shopkeeper` in the game and the shopkeeper appears where you stand (needs the `server` privilege).

| To | Do this |
|---|---|
| Talk | Chat within 5 tiles |
| Buy | Right-click the shopkeeper |
| Approve or reject a memory | Answer her in chat. If the server runs without `--save talk`: `/remember yes`, `/remember no` (if asked for the new value, `/remember yes NEW VALUE`) |
| See or delete memories | `/remember list`, `/remember forget hometown` |

### Fitting it to your server

Change only `GOODS` (items, prices, stock), `COIN` (currency), `PERSONA` (name, personality, voice) and `FIELDS` (what to remember) at the top of [init.lua](init.lua).

Keep one kind of number per fact. With price and stock in one sentence ("4 for 1 gold lump, 19 left"), Gemma 4 E4B often mixed them up. After changing it to "The price of 4 torches is 1 gold lump. In stock.", it gave the right price in all 48 trials in Korean and English. The shop window is still the authority on prices.

On Luanti 5.18.1, with two players connected at once, we checked in Korean and English: dialogue, approving, rejecting and deleting memories, memory after a restart, and refusal of purchases without enough money, out of stock, from too far away or with a forged request.
