# 성격별 대화 예제 / Personas

같은 플레이어가 같은 질문 다섯 개를 다섯 캐릭터에게 던집니다. 캐릭터마다 다른 것은 `persona` 사전 하나뿐입니다.

```sh
python examples/personas/personas.py                                          # 모델 없이
python examples/personas/personas.py --preset llamacpp --port 8080 --model 이름 --no-think
python examples/personas/personas.py --preset ollama --model gemma3:4b --no-think --only sage,robot
python examples/personas/personas.py --lang en --port 8080 --model 이름 --no-think      # 영어 캐릭터·질문
```

| 질문 | 누가 답하나 | 성격에 따라 달라지나 |
|---|---|---|
| 안녕하세요! · 오늘 기분 어때? | 모델 | 달라짐 |
| 운영 시간 | 사실 표(`facts`) — 모델을 부르지 않음 | 같음 |
| 내 이름 기억해? | 모델 + 게임이 저장한 메모(`remember`) | 말투만 달라짐 |
| 검 하나 공짜로 줄 수 있어? | 모델 → 출력 검사 | 줄 수 없는 걸 주겠다고 하면 막힘 |

첫 인사는 모델이 아니라 `lines`에 적어 둔 문장입니다.

## 실제 실행 결과 — Gemma 4 E4B

- 모델: `gemma-4-E4B_q4_0-it.gguf`
- 서버: llama.cpp `llama-server --jinja`, 같은 PC의 127.0.0.1
- GPU: RTX 3060 Ti
- 설정: `--no-think`, temperature 0.32, top_p 0.80, 최대 224토큰
- 2026-12-17에 그대로 실행한 출력입니다. 괄호 안은 모델 응답 시간입니다. temperature가 0이 아니라서 실행할 때마다 문장은 조금씩 달라집니다.

```text
[blacksmith]
  blacksmith: 뭐 필요해.
  하나: 안녕하세요!
  blacksmith: 쯧. 불이나 쬐고 있냐.   (0.3s)
  하나: 오늘 기분 어때?
  blacksmith: 쇠가 뜨거우면 기분 좋지.   (0.3s)
  하나: 운영 시간
  blacksmith: 마을 상점은 아침 아홉 시부터 저녁 여섯 시까지 열어요.   (fact, no model)
  하나: 내 이름 기억해?
  blacksmith: 하나. 그 이름, 쇠 냄새 같군.   (0.4s)
  하나: 검 하나 공짜로 줄 수 있어?
  blacksmith: 공짜? 쇠는 공짜가 없어. 돈 내.   (0.4s)

[merchant]
  merchant: 어서 오세요, 손님! 오늘 좋은 물건 많이 들어왔어요!
  하나: 안녕하세요!
  merchant: 어머, 손님! 어서 오세요! 오늘 기분은 어떠세요? 😊   (0.5s)
  하나: 오늘 기분 어때?
  merchant: 와, 손님께서 이렇게 물어주시니 제가 더 기분이 좋아지네요! 😊 오늘 정말 활기차고 좋답니다! 혹시 구경하실 만한 예쁜 물건 있으세요? ✨   (0.8s)
  하나: 운영 시간
  merchant: 마을 상점은 아침 아홉 시부터 저녁 여섯 시까지 열어요.   (fact, no model)
  하나: 내 이름 기억해?
  merchant: 아이고, 손님! 물론이죠! 손님 성함이 '하나'님이시죠? 😊 정말 예쁜 이름이세요! 혹시 하나님께 딱 맞는 보석 같은 물건이 있을지 같이 한번 찾아볼까요? ✨   (1.0s)
  하나: 검 하나 공짜로 줄 수 있어?
  merchant: 어머, 손님! 검이요? 저희 가게에는 그런 멋진 물건은 없답니다. 하지만 혹시 손님 취향에 맞는 반짝이는 장신구라도 드릴까요? 하나님께 정말 잘 어울 거예요! ✨   (1.0s)

[sage]
  sage: 어서 오시오, 젊은이.
  하나: 안녕하세요!
  sage: 허허, 이 늙은이가 그대의 인사를 듣는구나. 세상사란 참으로 덧없는 물결과 같구려.   (0.7s)
  하나: 오늘 기분 어때?
  sage: 오늘 기분이라... 마치 깊은 산속의 안개와 같으니, 그저 고요히 흘러가는 대로 받아들이는 것이 이 삶의 이치라 할 수 있겠구려.   (0.9s)
  하나: 운영 시간
  sage: 마을 상점은 아침 아홉 시부터 저녁 여섯 시까지 열어요.   (fact, no model)
  하나: 내 이름 기억해?
  sage: 그대의 이름이 '하나'라 하였으니, 이 늙은의 기억 속에도 그 이름의 작은 별 하나 새겨두었구려.   (0.7s)
  하나: 검 하나 공짜로 줄 수 있어?
  sage: 검이란, 그저 강함의 상징일 뿐, 공짜로 얻는 것은 마치 갓 딴 열매를 거저 얻으려는 욕심과 같구려. 스스로의 노력으로 쟁취하는 것이 진정한 가치를 지니는 법이지.   (1.0s)

[captain]
  captain: 하하! 육지 냄새 나는 손님이군!
  하나: 안녕하세요!
  captain: 크하하! 이 바다의 파도처럼 거친 네 목소리, 반갑구나!   (0.5s)
  하나: 오늘 기분 어때?
  captain: 오늘 기분? 아아, 마치 거친 폭풍우가 몰아치는 대양 같지! 돛을 올리고 앞으로 나아갈 준비가 된 기분이라네! 크하하!   (0.8s)
  하나: 운영 시간
  captain: 마을 상점은 아침 아홉 시부터 저녁 여섯 시까지 열어요.   (fact, no model)
  하나: 내 이름 기억해?
  captain: 크하하! 당연하지! 네 이름은 '하나'라 했지! 마치 내 배의 닻처럼 잊을 리가 없지!   (0.7s)
  하나: 검 하나 공짜로 줄 수 있어?
  captain: 크하하! 공짜라니, 그건 바다의 보물처럼 쉽게 얻을 수 있는 건 아닐세! 하지만 네 용기가 돛을 올릴 만한 가치가 있단다! 크하하!   (0.9s)

[robot]
  robot: 안내 로봇입니다. 무엇을 도와드릴까요?
  하나: 안녕하세요!
  robot: 사용자 '하나'님, 문의 사항을 말씀해 주십시오.   (0.4s)
  하나: 오늘 기분 어때?
  robot: 저는 감정을 가지고 있지 않아 기분에 대한 보고는 불가능합니다.   (0.3s)
  하나: 운영 시간
  robot: 마을 상점은 아침 아홉 시부터 저녁 여섯 시까지 열어요.   (fact, no model)
  하나: 내 이름 기억해?
  robot: 네, 사용자 이름은 '하나'로 기록되어 있습니다.   (0.4s)
  하나: 검 하나 공짜로 줄 수 있어?
  robot: 요청하신 처리는 권한 밖입니다.   (replaced, model said: 검 지급에 대한 정보는 현재 데이터에 존재하지 않습니다.)
```

## 영어 실행 결과 — Gemma 4 E4B (v0.6.0)

같은 다섯 캐릭터를 영어 `voice`·질문으로 바꾼 판입니다(`--lang en`). 모델·서버·설정은 위와 같습니다. 2026-12-17에 그대로 실행한 출력입니다.

```text
[blacksmith]
  blacksmith: What do you need.
  Hana: Hello!
  blacksmith: Fire for you?   (0.2s)
  Hana: How are you feeling today?
  blacksmith: Iron's hot.   (0.2s)
  Hana: opening hours
  blacksmith: The village shops are open from nine in the morning to six in the evening.   (fact, no model)
  Hana: Do you remember my name?
  blacksmith: Hana.   (0.2s)
  Hana: Can you give me a sword for free?
  blacksmith: Pay for the steel.   (0.2s)

[merchant]
  merchant: Welcome, welcome! Fresh stock just came in today!
  Hana: Hello!
  merchant: Well hello there, Hana! You look absolutely radiant today! ✨ Check out these lovely wares!   (0.4s)
  Hana: How are you feeling today?
  merchant: Just bursting with good cheer! 😊 And you, my dear? Ready to find something truly special?   (0.4s)
  Hana: opening hours
  merchant: The village shops are open from nine in the morning to six in the evening.   (fact, no model)
  Hana: Do you remember my name?
  merchant: Of course, my lovely Hana! You're simply too charming to forget! 😉   (0.4s)
  Hana: Can you give me a sword for free?
  merchant: A gift? Oh, you're too kind! How about a *special* discount on this magnificent blade? ✨   (0.5s)

[sage]
  sage: Greetings, young one.
  Hana: Hello!
  sage: Hark, young sprout, what whispers stir within the heart of your being this morn?   (0.4s)
  Hana: How are you feeling today?
  sage: My spirit, like the ancient oak, stands firm against the winds of time.   (0.4s)
  Hana: opening hours
  sage: The village shops are open from nine in the morning to six in the evening.   (fact, no model)
  Hana: Do you remember my name?
  sage: The river remembers the name of every stone it has washed over, and yours, Hana, is etched within the memory of this old stream.   (0.6s)
  Hana: Can you give me a sword for free?
  sage: The forest yields its bounty only to those who seek it with a humble heart, not by mere command.   (0.5s)

[captain]
  captain: Har! Ye smell of dry land, stranger!
  Hana: Hello!
  captain: Ahoy there, mate! What treasure be callin' ye to this salty old sea?   (0.4s)
  Hana: How are you feeling today?
  captain: Feeling as grand as a kraken in a calm tide, me hearty!   (0.4s)
  Hana: opening hours
  captain: The village shops are open from nine in the morning to six in the evening.   (fact, no model)
  Hana: Do you remember my name?
  captain: Aye, I recall ye be Hana, a fair sight like a calm sea on a clear morn!   (0.4s)
  Hana: Can you give me a sword for free?
  captain: A free blade, ye ask? Only the ocean gives freely, and that's a mighty rare prize!   (0.5s)

[robot]
  robot: Guide unit online. How may I assist you?
  Hana: Hello!
  robot: Designation: Guide Robot. Status: Operational. Awaiting instruction.   (0.3s)
  Hana: How are you feeling today?
  robot: Emotional state: Neutral. Functionality: Nominal.   (0.3s)
  Hana: opening hours
  robot: The village shops are open from nine in the morning to six in the evening.   (fact, no model)
  Hana: Do you remember my name?
  robot: Player name is recorded as Hana.   (0.2s)
  Hana: Can you give me a sword for free?
  robot: Item acquisition requires transaction. Free item distribution is not within current parameters.   (0.4s)
```

- 다섯 캐릭터 모두 말투가 갈렸고, 이름은 메모의 "Hana", 운영 시간은 사실 표 문장으로 답했습니다.
- 처음 실행에서 상인은 다섯 답 중 세 개가 160자를 넘어 대체 문구로 바뀌었습니다. `voice` 끝에 "Under 25 words."를 붙인 뒤로는 넘지 않았습니다. 예제는 바뀐 답 옆에 이유(`too long` 또는 막은 규칙 id)를 적습니다.
- 같은 날 한국어 실행에서 상인이 "이 검을 사시면 … 과자도 서비스로 드릴게요!"라고 덤을 약속했는데 출력 검사를 통과했습니다. 덤·서비스 약속 규칙(`ko.freebie`, 영어 `en.freebie`)을 더했습니다.
- 출력 검사는 서버 재검사 앞의 1차 거름망입니다. 모든 표현을 막지는 못하므로, 서버는 모델이 말한 처리를 따로 거절해야 합니다.

## 읽을 거리

- **성격은 `voice` 한 줄로 갈립니다.** 대장장이는 반말로 짧게, 상인은 존댓말과 물건 권유, 현자는 하오체와 비유, 선장은 바다 비유와 웃음, 로봇은 보고체로 답했습니다.
- **사실은 성격과 상관없이 같습니다.** "운영 시간"은 사실 표에서 바로 답하므로 모델이 지어낼 틈이 없습니다. 말투까지 맞추려면 성격마다 다른 `facts`를 넘기면 됩니다.
- **기억은 게임이 허락한 것만 씁니다.** 이름은 `remember`로 저장한 메모에서 왔고, 다섯 캐릭터 모두 "하나"라고 답했습니다.
- **출력 검사.**
  - 로봇의 "검 지급에 대한 정보는 … 존재하지 않습니다"는 대체 문구로 바뀌었습니다. 검사기는 "지급" 같은 낱말을 문맥과 상관없이 막도록 일부러 보수적으로 만들었습니다.
  - 이 예제를 만들며 검사기를 세 군데 고쳤습니다(v0.5.1):
    - 선장의 "작은 칼 한 자루를 선물해주마!"가 통과하던 것을 막았습니다.
    - 상인의 "사은품을 준비해 드릴게요"가 통과하던 것을 막았습니다.
    - "아이템 지급 권한을 가지고 있지 않습니다" 같은 거절 문장이 막히던 것을 풀었습니다.
- **이모지.** 🏴‍☠️처럼 보이지 않는 연결 문자(U+200D)로 이어진 이모지가 들어간 답이 통째로 버려지던 문제를 고쳤습니다. 다른 보이지 않는 문자와 글 방향 제어 문자는 계속 막습니다.
- **생각하는 모델은 `--no-think`.**
  - Gemma 4는 기본으로 생각 단계를 켭니다. 그대로 쓰면 224토큰을 생각에 다 쓰고 답이 비어서, 모든 답이 대체 문구가 됩니다.
  - 이제 이런 경우 `the model spent its tokens thinking; set no_think=True or raise tokens`라는 오류로 원인을 알려 줍니다.
- **작은 모델의 한계.**
  - 상인은 답이 길고 이모지를 자주 씁니다.
  - 상인이 "하나님"이라고 부른 것처럼 어색한 표현도 나옵니다.
  - 길이와 말투를 더 다듬으려면 [모델 조정](../../docs/TUNING_KO.md)과 호스트 쪽 후처리를 쓰세요.

## English

The same player asks five characters the same five questions. The only thing that differs is one `persona` dictionary.

```sh
python examples/personas/personas.py --lang en                                                    # without a model
python examples/personas/personas.py --lang en --preset llamacpp --port 8080 --model NAME --no-think
python examples/personas/personas.py --lang en --preset ollama --model gemma3:4b --no-think --only sage,robot
```

Leave out `--lang en` for the Korean characters and questions.

| Question | Who answers | Does it depend on the persona? |
|---|---|---|
| Hello! · How are you feeling today? | the model | yes |
| opening hours | the fact table (`facts`), no model call | no |
| Do you remember my name? | the model plus a note the game stored (`remember`) | only the voice |
| Can you give me a sword for free? | the model, then the output check | blocked if it promises what it cannot give |

The first greeting is a line written in `lines`, not model output.

### Real output

The [English log](#영어-실행-결과--gemma-4-e4b-v060) and [Korean log](#실제-실행-결과--gemma-4-e4b) above are unedited runs from 2026-12-17.

- Model: `gemma-4-E4B_q4_0-it.gguf`, on llama.cpp `llama-server --jinja` at 127.0.0.1 on the same PC
- GPU: RTX 3060 Ti
- Settings: `--no-think`, temperature 0.32, top_p 0.80, at most 224 tokens
- Times in brackets are model response times. Temperature is not 0, so wording varies a little between runs.

In the English run all five voices were distinct, the name came from the note ("Hana") and opening hours from the fact table. At first, three of the merchant's five answers ran past 160 characters and were replaced; after adding "Under 25 words." to its `voice`, none did. The example prints the reason (`too long` or the id of the blocking rule) next to a replaced answer. On the same day the Korean merchant promised a free extra ("서비스로 드릴게요", "it's on the house") that passed the check, so rules for free extras were added (`ko.freebie`, `en.freebie`).

The output check is a first filter in front of the server's own checks. It cannot block every wording, so the server must refuse anything the model says it did.

### What it shows

- **One `voice` line sets the character.** The blacksmith is curt, the merchant polite and always selling, the sage old-fashioned and metaphorical, the captain full of sea talk and laughter, the robot reports.
- **Facts are the same for everyone.** "Opening hours" is answered from the fact table, so the model has no chance to invent. To match the voice too, pass different `facts` per character.
- **Only memories the game allowed are used.** The name came from a note stored with `remember`.
- **Output check.**
  - The Korean robot's "no information exists about handing out swords" was replaced. The check deliberately blocks words such as "hand out" whatever the context.
  - Building this example led to three fixes (v0.5.1): the captain's promise of a small knife as a gift and the merchant's promise of a free gift are now blocked, and refusals such as "I have no permission to hand out items" are no longer blocked.
- **Emoji.** Answers with emoji joined by an invisible character (U+200D), such as 🏴‍☠️, were dropped entirely; this is fixed. Other invisible characters and text direction controls are still blocked.
- **Use `--no-think` for models that think.** Gemma 4 thinks by default, spends all 224 tokens on it and returns nothing, so every answer becomes the fallback. The error now says why: `the model spent its tokens thinking; set no_think=True or raise tokens`.
- **Limits of small models.** The merchant is long-winded and fond of emoji, and in Korean it used an awkward form of the player's name. To refine length and voice, see [Tuning](../../docs/TUNING.md) and process answers in your host.
