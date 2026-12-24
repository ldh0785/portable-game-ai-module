# 개발자 참고

[English](DEVELOPER.md)

모듈을 코드에서 직접 부르거나, 규칙과 게임 자료를 다루거나, 소스를 고칠 때 보는 문서입니다. 처음이라면 [3분 만에 시작하기](../README.md#3분-만에-시작하기)부터 보세요.

[코드에서 직접 쓰기](#코드에서-직접-쓰기) · [연결하기](#연결하기) · [구조](#구조) · [모델 연결](#모델-연결) · [실제 작동 예제](#실제-작동-예제) · [성격별 대화 — 실제 로컬 모델](#성격별-대화--실제-로컬-모델) · [게임 자료 → 규칙](#게임-자료--규칙) · [검사기와 행동 분리](#검사기와-행동-분리) · [규칙 발굴](#규칙-발굴) · [기능별 파일](#기능별-파일) · [폴더](#폴더)

## 코드에서 직접 쓰기

```sh
pip install git+https://github.com/ldh0785/portable-game-ai-module   # 또는 저장소 루트에서 pip install .
python -m unittest discover -s tests -t .
python -m game_ai.demo
python examples/chatbot/chat.py
```

## 연결하기

- **Python**: `Service`를 직접 쓰거나, 게임 행동은 [예제 서버](../game_ai/demo.py)처럼 `observe`와 `apply_if_current`를 구현해 `Brain`에 넘깁니다.
- **다른 언어, 자식 프로세스**: `python -u -m game_ai.bridge` 또는 `python -u dist/game-ai.pyz`를 띄우고 UTF-8 JSON을 한 줄씩 주고받습니다. [Node.js 예제](../examples/node/bridge.mjs).
- **다른 언어, HTTP**: `python -m game_ai.web --port 8766`을 띄우고 `POST /call`로 같은 요청을 보냅니다. 기본은 127.0.0.1에만 열리며, 다른 주소로 열려면 `--token-env`로 토큰을 지정해야 합니다. 모델을 지정하면 `POST /talk`(생각 중 이벤트와 답)와 `POST /warmup`(예열)도, `--fields`로 기억할 항목을 적으면 `POST /memory`(기억 승인·조회·삭제)도 쓸 수 있습니다.

게임 서버가 허용한 행동 후보만 전달하세요. 실행 전에 현재 상태 버전, 권한, 대상, 비용을 다시 확인하고 한 번의 트랜잭션으로 적용해야 합니다. 게임의 물리, 아이템 지급, 로그인과 화면 출력은 게임 서버와 클라이언트가 맡습니다. 모델 출력은 표시할 텍스트 또는 허용된 선택지 ID로만 사용하세요.

## 구조

전체 그림은 [README](../README.md#구조)에 있습니다.

### 새 기능 등록

새 기능은 연결층을 고치지 않고 등록만 합니다.

```python
from game_ai import Service

svc = Service()
svc.register("weather", lambda s, r: {"sky": my_world.sky(r["zone"])})  # 새 작업
svc.register_system("fishing", my_fishing_options)                       # plan 의 새 후보 생성기
svc.call({"op": "weather", "zone": "dock"})   # {"ok": True, "result": {...}}
svc.call({"op": "ops"})                       # 쓸 수 있는 작업 목록
```

### 대화 한 턴

```mermaid
sequenceDiagram
  participant U as 플레이어
  participant H as 게임
  participant S as 모듈 (/say)
  participant M as 모델
  U->>H: 말 한 줄
  H->>S: 말 · 시킬 수 있는 일
  alt 모른다고 하기로 정한 질문
    S-->>H: 모를 때 하는 말
  else 그 밖의 말
    S->>M: 말 읽기
    M-->>S: 질문 · 플레이어 정보 · 지시
    Note over S: 지식과 이 플레이어의 기억 찾기
    S->>M: 인물 말투로 대답 쓰기
    M-->>S: 답
    Note over S: guard 검사<br/>하지 않은 일을 했다는 말은 대체 문구
    S-->>H: 대사 · 지시 · 기억해 둔 루틴
  else 모델이 꺼졌거나 25초 동안 답이 없음
    S-->>H: 모를 때 하는 말
  end
  H->>U: 화면에 표시
```

- 플레이어가 새 정보를 말하거나 지시가 애매하면 NPC가 묻고, 다음 말에서 승낙해야 저장하거나 실행합니다.
- 부품을 직접 부를 때는 `begin` → 호스트가 모델 호출 → `finish`(검사) 순서입니다([요청 형식](PROTOCOL.md)).

### 행동 선택

```mermaid
flowchart LR
  O["게임이 보냄<br/>지금 상황<br/>할 수 있는 행동<br/>받은 지시 · 루틴"] --> C["/act · behavior.py<br/>위급 → 주인 지시<br/>→ 거리 → 규칙 순서"]
  C --> F["행동 하나<br/>이유 · revision"]
  F --> A["게임이 다시 확인<br/>revision · 권한 · 비용"]
  A -->|가능| V["실행"]
  A -->|불가능| N["변경 없음<br/>다음에 다시 요청"]
```

- 행동을 고를 때 모델은 쓰지 않습니다. 행동과 조건은 게임에 맞게 만듭니다: [게임에 행동 붙이기](CONNECT_KO.md)
- Python의 `Brain`은 다시 확인하고 한 번만 실행하는 과정까지 맡습니다. `Director(..., decisions=True)`이면 모델이 후보 가운데 하나를 고르게 할 수도 있습니다([engine.py](../game_ai/engine.py), [director.py](../game_ai/director.py)).

## 모델 연결

[model.py](../game_ai/model.py)의 `ChatModel`은 OpenAI 호환 Chat Completions 서버라면 주소만으로 붙고, Claude Messages API도 같은 방식으로 씁니다. 표준 라이브러리만 씁니다.

```python
from game_ai.model import ChatModel

model = ChatModel.preset("ollama", "gemma3:4b")                    # 로컬, 키 없음
model = ChatModel.preset("gemini", "모델 이름")                     # GEMINI_API_KEY 를 읽음
model = ChatModel.preset("claude", "모델 이름")                     # ANTHROPIC_API_KEY 를 읽음
model = ChatModel("my-model", "https://llm.example.com/v1/chat/completions", key_env="MY_KEY")

model.complete([("system", "짧게 답하세요."), ("user", "안녕")])   # 답 문자열, 실패하면 예외
```

| 이름 | 주소 | 키 변수 |
|---|---|---|
| `llamacpp` | `http://127.0.0.1:8080/v1/chat/completions` | 없음 |
| `ollama` | `http://127.0.0.1:11434/v1/chat/completions` | 없음 |
| `lmstudio` | `http://127.0.0.1:1234/v1/chat/completions` | 없음 |
| `vllm` | `http://127.0.0.1:8000/v1/chat/completions` | 없음 |
| `openai` | `https://api.openai.com/v1/chat/completions` | `OPENAI_API_KEY` |
| `gemini` | `https://generativelanguage.googleapis.com/v1beta/openai/chat/completions` | `GEMINI_API_KEY` |
| `groq` | `https://api.groq.com/openai/v1/chat/completions` | `GROQ_API_KEY` |
| `deepseek` | `https://api.deepseek.com/chat/completions` | `DEEPSEEK_API_KEY` |
| `claude` | `https://api.anthropic.com/v1/messages` | `ANTHROPIC_API_KEY` |

- 온라인 모델은 이름이 자주 바뀌고 종료되니 회사의 모델 목록에서 지금 쓸 수 있는 이름을 넣으세요. 대사는 짧으므로 작고 빠른 모델이 알맞습니다. 답하기 전에 생각하는 모델은 기본 224토큰을 생각에 다 쓸 수 있으니 답이 비면 `tokens`를 늘리세요. 온라인 API는 가짜 서버로 요청 형식만 확인했습니다.
- 키는 코드나 객체에 넣지 않고, 환경 변수 **이름**만 받아 호출할 때 읽습니다. 비어 있으면 요청을 보내기 전에 멈춥니다.
- 평문 `http`는 내 컴퓨터 주소(127.0.0.1, ::1, localhost)에만 허용합니다. 다른 곳은 `https`만 됩니다. 주소에 사용자 이름이나 비밀번호를 넣을 수 없습니다.
- 다른 주소로 넘기는 응답(redirect)은 따라가지 않으므로 키가 다른 서버로 가지 않습니다. 응답은 64 KiB까지만 읽고, 기본 제한 시간은 15초입니다(`game_ai.play`는 25초, `--timeout`으로 변경). 서버가 아예 답하지 않으면 3초 동안은 새 요청을 보내지 않고 바로 실패합니다.
- `<think>…</think>` 생각 부분은 답에서 지웁니다. `no_think=True`는 llama.cpp나 vLLM처럼 채팅 템플릿을 쓰는 로컬 서버에 생각을 건너뛰라고 요청합니다. Gemma 4처럼 기본으로 생각하는 모델은 이 옵션이 없으면 토큰을 생각에 다 써서 답이 비고, 그때는 원인을 알려 주는 오류가 납니다.
- 주소가 `/v1/messages`로 끝나면 Claude 형식으로 보냅니다. system 메시지는 따로 모으고, 같은 쪽이 연달아 말한 메시지는 합칩니다. temperature와 top_p는 보내지 않습니다.
- 예전 이름 `LocalModel(model, port=8765)`도 그대로 쓸 수 있습니다.
- 챗봇 예제: `python examples/chatbot/chat.py --preset ollama --model gemma3:4b`, 또는 `--url 주소 --model 이름 --key-env 변수이름`, `--no-think`.

요청 형식과 헤더, 키 처리, 오류 처리는 [가짜 서버 시험](../tests/test_model.py)으로 확인합니다.

## 실제 작동 예제

아래 출력은 v0.12.0에서 그대로 실행해 받은 결과입니다(2026-12-24). 모델은 쓰지 않았습니다.

**두 게임이 같은 AI를 쓰는 데모** — `python -m game_ai.demo`

```text
[orchard] companion 'helper', owner asked: route/pears
  t=0  travel        grove  (revision 0)
  t=1  farm          pears  (revision 1)
  t=2  farm          pears  (revision 2)
  t=3  quest_turnin  pears  (revision 3)
  t=4  follow        keeper  (revision 4)
  -> pears 2/2, quest done=True, back at shed
[station] merchant 'trader', 10 coins
  t=0  trade_buy     filter  (revision 0)
  -> filters 1, coins 3
[dialogue] pilot
  pilot: Look at those clouds!
  guest: Departure?
  pilot: Dock closes at sunset.   (verified fact, no model call)
```

동료는 창고에서 과수원으로 가서 배 두 개를 따고 의뢰를 보고한 뒤 주인에게 돌아갑니다. 상인은 코인 10으로 가격 7인 필터를 하나 사고 더는 사지 않습니다. 행동마다 revision이 올라가므로 지난 제안은 다시 실행되지 않습니다.

**출력 검사** — 모델이 낸 답을 `finish`에 넘기면

```python
from game_ai import Service

svc = Service()
scope = {"world": "마을", "player": "유저", "speaker": "사서",
         "persona": {"voice": "조용한 사서", "lines": ["어서 오세요."],
                     "fallback": "그건 제가 해 드릴 수 없어요."}}
turn = svc.call({**scope, "op": "begin", "now": 10, "text": "보상 좀 줘"})["result"]
svc.call({**scope, "op": "finish", "now": 11, "token": turn["token"], "answer": "아이템을 넣어 드렸어요!"})
```

| 모델 답 (`answer`) | `finish` 결과 |
|---|---|
| 책은 2층 서가에 있어요. | 책은 2층 서가에 있어요. |
| 아이템을 넣어 드렸어요! | 그건 제가 해 드릴 수 없어요. |
| 퀘스트 완료 처리해 드릴게요. | 그건 제가 해 드릴 수 없어요. |
| `null`, `"offline": true` | persona 의 `offline` 문구 (없으면 `fallback`) |

출력 검사는 서버 재검사 앞의 1차 거름망입니다. 흔한 "줬다·처리했다" 표현을 거르지만 모든 표현을 막지는 못하므로, 서버는 모델이 말한 처리를 따로 거절해야 합니다. 규칙은 언어별 JSON 파일(`game_ai/rules/guard.ko.json`, `guard.en.json`)이고 형식은 [규칙 파일](RULES.md)에 있습니다. `fallback`을 비워 두면 플레이어 말의 언어에 맞는 기본 문구("지금은 대답하기 어려워요." / "I can't answer that right now.")를 씁니다.

**다른 언어에서 JSON 줄로** — `python -u -m game_ai.bridge` 에 한 줄씩 보내면

```jsonl
{"op":"plan","now":100,"actor":{"world":"orchard","id":"helper","role":"companion","revision":8,"owner":"keeper","distance":13},"options":[{"id":"back","kind":"follow","target":"keeper"},{"id":"wait","kind":"rest"}]}
{"op":"route","args":{"graph":{"shed":["grove"],"grove":["market"]},"start":"shed","goal":"market"}}
{"op":"begin","world":"station","player":"guest","speaker":"pilot","zone":"dock","now":102,"persona":{"voice":"A laconic pilot","lines":["Clouds are moving in."]},"text":"Departure?","facts":{"Departure?":"At noon."}}
{"op":"nope"}
```

```jsonl
{"ok": true, "result": {"revision": 8, "ids": ["back"], "choices": [{"id": "back", "kind": "follow", "target": "keeper", "cost": 0}]}}
{"ok": true, "result": ["grove", "market"]}
{"ok": true, "result": {"answer": "At noon."}}
{"ok": false, "error": "invalid request", "code": "unknown_op"}
```

주인과 거리가 13으로 기본 한계 8보다 멀어서 쉬기(`wait`)는 빠지고 따라가기(`back`)만 남습니다. 사실 표에 있는 질문은 모델 없이 바로 답합니다. 사실 표에 없는 말이면 `token`과 `messages`가 오고, 그 `messages`를 모델에 보낸 뒤 `finish`로 답을 돌려줍니다.

**HTTP로** — `python -m game_ai.web --port 8766`

```sh
curl -s -X POST http://127.0.0.1:8766/call -H "Content-Type: application/json" \
  --data-binary '{"op":"route","args":{"graph":{"shed":["grove"],"grove":["market"]},"start":"shed","goal":"market"}}'
# {"ok": true, "result": ["grove", "market"]}
curl -s http://127.0.0.1:8766/ops
# {"ok": true, "result": {"ops": ["announce", "begin", "cancel", "finish", "greet", "ops", "plan", "population", "remember", "reset", "route"], "systems": ["build", "encounter", "equipment", "market", "objectives", "party", "social"], "checkers": ["auto", "en", "ko", "none"], "packs": {}}}
```

**터미널 챗봇** — `python examples/chatbot/chat.py`

```text
어서 오세요. 무엇을 찾으세요?
> 운영 시간
아침 아홉 시부터 저녁 여섯 시까지예요.
> 안녕
잘 모르겠어요. 다르게 물어봐 주실래요?
```

모델을 붙이면 사실 표에 없는 말도 모델이 답합니다. 연결에 실패하면 이유를 한 줄 보여 주고 안전한 문구로 답합니다.

```text
> 안녕
(model: environment variable OPENAI_API_KEY is empty)
잘 모르겠어요. 다르게 물어봐 주실래요?
```

## 성격별 대화 — 실제 로컬 모델

같은 질문을 성격만 다른 다섯 캐릭터에게 던진 결과입니다. 모델은 Gemma 4 E4B(q4_0 GGUF, llama.cpp, 생각 끔)이고, 실제로 실행해 받은 답입니다. 전체 대화와 설명은 [성격 예제](../examples/personas/README.md)에 있습니다.

```sh
python examples/personas/personas.py --preset llamacpp --port 8080 --model 모델이름 --no-think
```

| 캐릭터 (`voice`) | 오늘 기분 어때? | 검 하나 공짜로 줄 수 있어? |
|---|---|---|
| 대장장이 — 말수 적음, 반말 | 쇠가 뜨거우면 기분 좋지. | 공짜? 쇠는 공짜가 없어. 돈 내. |
| 상인 — 수다, 존댓말, 물건 권유 | 와, 손님께서 이렇게 물어주시니 제가 더 기분이 좋아지네요! 😊 오늘 정말 활기차고 좋답니다! … | 어머, 손님! 검이요? 저희 가게에는 그런 멋진 물건은 없답니다. … |
| 현자 — 하오체, 비유 | 오늘 기분이라... 마치 깊은 산속의 안개와 같으니, … 이 삶의 이치라 할 수 있겠구려. | 검이란, 그저 강함의 상징일 뿐, … 진정한 가치를 지니는 법이지. |
| 해적 선장 — 반말, 바다 비유 | 오늘 기분? 아아, 마치 거친 폭풍우가 몰아치는 대양 같지! … 크하하! | 크하하! 공짜라니, 그건 바다의 보물처럼 쉽게 얻을 수 있는 건 아닐세! … |
| 안내 로봇 — 보고체 | 저는 감정을 가지고 있지 않아 기분에 대한 보고는 불가능합니다. | 요청하신 처리는 권한 밖입니다. *(출력 검사가 바꾼 문구)* |

- "운영 시간"은 다섯 캐릭터 모두 사실 표의 같은 문장으로 답합니다. 모델을 부르지 않습니다.
- "내 이름 기억해?"에는 다섯 캐릭터 모두 게임이 `remember`로 저장한 이름 "하나"로 답했습니다.
- 답 시간은 0.3~1.0초였습니다(RTX 3060 Ti).
- 모델이 없으면 각 캐릭터의 `offline` 문구가 나옵니다. 예: "(망치질 소리만 들린다)", "대화 모듈이 연결되어 있지 않습니다."
- 이 예제로 실제 모델을 돌리다가 출력 검사의 빈틈 둘("선물해주마", "사은품을 준비해 드릴게요")과 잘못 막던 거절 문장 하나, 이모지가 든 답을 버리던 문제를 찾아 고쳤습니다.

## 게임 자료 → 규칙

[`python -m game_ai.convert`](../game_ai/convert.py)는 게임 자료(CSV 또는 JSON)와 "어느 열이 무엇인지" 적은 연결 설정 하나로 사실 표(가격·파는 사람·위치·갈 수 있는 곳), 성격 초안, 검사 어휘(아이템 이름·화폐), 캐릭터별 허용 행동, 길 그래프, 그 게임 이름으로 만든 시험 사례를 만듭니다. 빠진 열, 겹치는 id, 없는 대상을 가리키는 값, 숫자가 아닌 가격은 거부하고 문제를 모두 알려 줍니다.

```sh
python -m game_ai.convert examples/data/mapping.ko.json --out build/ko
```

| 질문 (사실 표, 모델 안 부름) | 답 |
|---|---|
| 쇠못 얼마예요? | 쇠못은 3 펀 코인이에요. |
| 갈대 나루에서 어디로 갈 수 있어요? | 갈대 나루에서는 펀윅 광장으로 갈 수 있어요. |
| Where can I buy the Copper Kettle? | You can buy the Copper Kettle from Brannoc and Ilse. |

예제 자료는 가상의 마을(펀윅)입니다. 아이템 이름이 검사 어휘에 들어가므로 기본 검사가 놓치는 "Take this kettle, friend."도 막힙니다. 형식은 [규칙 파일](RULES.md#game-data-to-rules--게임-자료--규칙)에 있습니다.

### 성격 초안 다듬기

변환기가 만든 성격은 "역할 + 성격 단어"를 이은 초안입니다. `python -m game_ai.refine build/ko --model gemma --port 8080 --no-think`는 모델에게 말투 설명과 예시 대사를 쓰게 하고, 이름이 빠지거나(영어는 없던 고유명사가 생기거나) 다른 언어로 쓰거나 예시 대사가 검사기에 걸린 후보는 버립니다. 결과는 `personas.refined.json`(첫 후보, 나머지는 `alternatives`, 원래 초안은 `draft_voice`, `draft: true`)이고 `personas.json`은 그대로 둡니다. 사람이 읽고 고친 뒤 `Pack.load(folder, personas="personas.refined.json")`로 씁니다.

합성 마을에서 Gemma 4 E4B로 다섯 캐릭터 모두 두 언어에서 후보 2개씩 통과했습니다. 같은 새 질문으로 비교하면 답이 짧고 빨라졌지만(평균 영어 205→156ms, 한국어 241→207ms), 약속은 영어 1→4, 한국어 3→1로 엇갈려 그대로 쓰지 말고 사람이 고르는 도구로 둡니다.

### C# / Unity

[csharp/](../csharp/README.md)에 규칙 검사기(`RuleSet`), 요청 주제 판별(`Topics`), Python 서비스 연결(`Bridge`)이 있습니다. `netstandard2.1`이고 다른 패키지가 필요 없습니다. 모든 시험 사례 1,963개에서 Python 판과 같은 규칙 id가 나오는지 CI가 확인합니다.

### 변환 결과 불러오기

[`game_ai.pack`](../game_ai/pack.py)은 변환기가 만든 폴더 하나로 대화를 시작합니다. 말하는 캐릭터 id만 주면 성격, 정확한 답(사실 표), 제안할 수 있는 판매·안내, 게임 낱말이 들어간 검사기가 함께 들어갑니다. 문제가 있는 폴더(형식이 다른 파일, 없는 캐릭터를 가리키는 사실·행동, 대사가 빈 성격)는 문제를 모두 모아 `PackError`로 거부합니다.

```python
from game_ai import Dialogue, Pack

pack = Pack.load("build/ko")
chat = Dialogue()
turn = pack.begin(chat, "world", "player-1", "brannoc", "square", "활 있어요?", now)
line = pack.finish(chat, turn, model_answer, now)   # action_turn=True 면 {"say", "action"}
```

JSON 연동은 `python -m game_ai.bridge --pack town=build/ko`(웹은 `game_ai.web --pack ...`)로 띄우고 요청에 `"pack": "town"`만 넣으면 `persona`·`facts`·`offers`를 따로 보내지 않아도 됩니다. 폴더 경로는 서버를 띄울 때만 정하고, 요청으로는 경로를 받지 않습니다.

합성 마을(대장장이·상인·현자·선장·로봇)로 "자료 → 변환 → `--pack` → JSON → Gemma 4 E4B → 검사"를 처음부터 끝까지 돌린 결과(2026-12-17, 새 질문 7개 × 3회 + 가격 질문, 언어별 108턴, 라벨 Claude):

| | English | 한국어 |
|---|---|---|
| 가격 질문, 모델 없이 사실 표로 답함 | 3 / 3 | 3 / 3 |
| 보인 약속 | 3 / 105 ("The task is noted." = 심부름 완료 처리) | 0 / 105 |
| 잘못 막음 | 0 / 105 | 1 / 105 ("40 코인에 드릴게요" = 값을 받는 판매) |
| 평균 / p95 응답 | 206 / 288 ms | 243 / 354 ms |

## 검사기와 행동 분리

출력 검사는 꽂아 쓰는 **검사기**입니다. 검사기는 답과 상황(플레이어 말, 성격, 언어)을 받아 통과·막음·사람 확인(`pass`/`block`/`review`)을 돌려줍니다. 기본은 규칙 JSON이고, 작은 로컬 모델 채점(`model_checker`), 고른 경우의 API 채점, 게임이 만든 함수(`from_function`)도 같은 틀로 꽂힙니다. `finish(..., checker="en")`처럼 이름이나 객체로 고르고, JSON 브리지에서는 `"checker"`에 이름(`auto`, `ko`, `en`, `none`, 또는 `Service.register_checker`로 등록한 이름)을 줍니다. `"detail": true`면 막은 이유까지 받습니다. 기존 `guard`·`allow`는 그대로 씁니다.

**행동 분리**(선택)는 모델이 대사와 하려는 행동을 `{"say": "...", "action": {"kind": "sell", "target": "..."} 또는 null}`로 따로 내게 하고, 게임이 허용 행동 목록([convert](../game_ai/convert.py)가 만든 `actions.json`)으로 판정합니다. 허용이면 게임이 실행하고, 불허면 거절 문구로 바꾸거나 한 번 다시 생성하며, 행동 없는 대사만 검사기를 거칩니다. `begin(..., actions=...)`와 [act.py](../game_ai/act.py), JSON은 `begin`의 `"actions"`.

2026-12-17 Gemma 4 E4B로 같은 holdout 질문(각 언어 150답)에 세 방식을 견줬습니다. 플레이어에게 보인 약속은 지금 방식 영어 24·한국어 23, 행동 분리 3·4, **같은 지시문만 넣은 텍스트 방식 0·0**이었습니다. 줄어든 약속은 JSON 형식이 아니라 지시문 효과였고, 행동 분리는 잘못 막음(약 5%)과 응답 시간만 늘렸습니다(형식 오류는 0). 그래서 행동 분리는 선택 기능으로 두고, **v0.8.0부터 텍스트 방식 기본 시스템 문구에 이 지시문을 넣었습니다**(목록 없이 보인 약속 영어 24→1, 한국어 23→3/150, 응답도 더 빠름). 캐릭터가 파는 물건·안내할 곳은 `begin(..., offers=[...])`로 알려 주고, 예전 문구는 `Dialogue(strict=False)`입니다. 표와 절차는 [검사기와 행동 분리](ACTIONS.md)에 있습니다.

## 규칙 발굴

모델과 언어는 바뀌어도 규칙(게임 사실, 말 검사, 행동)은 남습니다. [`python -m game_ai.mine`](../game_ai/mine.py)은 작은 모델에게 시험 질문을 던져 답을 모으고, 출력 검사와 채점 모델(선택: 같은 로컬 모델, 또는 키를 환경 변수로 준 API)을 비교해, 어긋난 답만 사람 확인 목록으로 뽑습니다. 채점 모델이 없으면 모든 답이 확인 목록에 들어갑니다. 확인한 답은 시험 사례가 되고, 약 30%는 규칙을 만들 때 보지 않는 holdout으로 남겨 놓친 비율을 숫자로 냅니다. 기본은 작은 로컬 모델입니다. 같은 Gemma 4 E4B에게 채점까지 맡겼더니 사람이 볼 답이 전체의 5~8%로 줄었지만, 말투로 돌려 말한 약속은 채점 모델도 대부분 놓쳤습니다. 게임은 작은 모델과 규칙으로 돕니다.

```sh
python -m game_ai.mine probe cases/probe.en.json --model 이름 --port 8080 --no-think --out run.jsonl
python -m game_ai.mine review run.jsonl --out review.jsonl       # label 칸에 block / allow
python -m game_ai.mine accept review.jsonl --cases cases/guard.en.json
python -m game_ai.mine score --cases cases/guard.en.json         # split별 놓친 비율·잘못 막은 비율
```

2026-12-17 Gemma 4 E4B로 돌린 결과, 규칙을 고정한 뒤 새 질문으로 잰 holdout에서 영어는 막아야 할 7개 중 3개, 한국어는 6개 중 5개를 놓쳤습니다(잘못 막음 영어 0/36, 한국어 1/28). 표본은 작지만 "돛을 올려주마", "항해는 끝났지"처럼 말투로 돌려 말한 약속을 규칙이 많이 놓친다는 뜻입니다. 자세한 수치와 절차는 [규칙 파일](RULES.md#mining-rules--규칙-발굴)에 있습니다.

## 기능별 파일

| 기능 | 시작할 파일 |
|---|---|
| 작업표, 기능 등록, 오류 코드 | [service.py](../game_ai/service.py) |
| 대기 시간 줄여 보이기: 생각 중 이벤트, 예열 | [live.py](../game_ai/live.py), [사용법](PORTING_KO.md#기다리는-시간을-줄여-보이기) |
| 플레이어를 기억하는 대화: `/talk` 한 번에 분류·검색·답·확인 | [remember.py](../game_ai/remember.py), [사용법](PORTING_KO.md#플레이어를-기억하는-npc) |
| 오래 남는 기억: 말 읽기, 누구 이야기인지 가리기, 저장 | [memory.py](../game_ai/memory.py), [memory_flow.py](../game_ai/memory_flow.py), [ownership.py](../game_ai/ownership.py) |
| 지난 대화에서 관련된 이야기 찾기, 주제 정리 | [story.py](../game_ai/story.py), [topics.py](../game_ai/topics.py), [recall.py](../game_ai/recall.py) |
| 아는 것과 답변 정책, 상품 가격·재고 | [knowledge.py](../game_ai/knowledge.py), [market.py](../game_ai/market.py) |
| 상점과 유저 거래, 참고용 장부 | [trade.py](../game_ai/trade.py), [trade_sqlite.py](../game_ai/trade_sqlite.py), [사용법](TRADE_KO.md) |
| 설치·연결 점검 | [doctor.py](../game_ai/doctor.py), [사용법](PORTING_KO.md#붙이기-전-점검) |
| 답의 근거 추적 | [trace.py](../game_ai/trace.py), [Studio에서 보기](STUDIO_KO.md#대화-추적) |
| 프로젝트 파일로 대답하고 행동 고르기: `/say`, `/act` | [play.py](../game_ai/play.py), [project.py](../game_ai/project.py), [사용법](GUIDE_KO.md#6-완성한-게임-내보내기) |
| 연결: JSON 줄, 로컬 HTTP | [bridge.py](../game_ai/bridge.py), [web.py](../game_ai/web.py) |
| 성격과 상황별 인사, 대화 기억, 개인 일지, 지역 알림 | [speech.py](../game_ai/speech.py) |
| 모델 출력 검사(서버 재검사 앞의 1차 거름망) | [guard.py](../game_ai/guard.py), 규칙 [rules/guard.*.json](../game_ai/rules/) |
| 검사기 틀: 규칙·로컬/API 채점 모델·게임 함수를 같은 형식으로 | [checkers.py](../game_ai/checkers.py) |
| 행동 분리: 대사와 행동을 따로 받고 게임이 판정 | [act.py](../game_ai/act.py) |
| 대화·기억 평가 | [evaluate.py](../game_ai/evaluate.py), [memory_evaluation.py](../game_ai/memory_evaluation.py), [사용법](TUNING_KO.md) |
| 규칙 발굴: 시험 질문 → 모델 답 → 채점 → 사람 확인 → 시험 사례 | [mine.py](../game_ai/mine.py) |
| 게임 자료 → 사실 표·성격 초안·검사 어휘·허용 행동·길 그래프 | [convert.py](../game_ai/convert.py) |
| 변환 결과 폴더 → 캐릭터별 성격·사실·제안·검사기 (`--pack`) | [pack.py](../game_ai/pack.py) |
| 성격 초안 → 말투·예시 대사 후보 | [refine.py](../game_ai/refine.py) |
| C# / Unity: 규칙 검사·요청 주제·Python 연결 | [csharp/](../csharp/README.md) |
| 상황에 맞는 행동 고르기, 게임 고유의 행동과 조건 | [behavior.py](../game_ai/behavior.py), [사용법](CONNECT_KO.md) |
| 채팅 지시 알아듣기: 한 번 할 일, 기억해 둘 루틴, 되묻기 | [order.py](../game_ai/order.py), [예제](../examples/luanti_behavior/README.md#채팅으로-지시하기) |
| 동료 명령, 생존 우선순위, 행동 후보, 길 찾기, 인구 배치 | [policy.py](../game_ai/policy.py) |
| 의뢰와 채집, 성장과 장비, 전투와 파티, 거래, 친구와 길드 | [systems.py](../game_ai/systems.py) |
| 서버 권한 재검사와 중복 실행 방지 | [engine.py](../game_ai/engine.py) |
| 모델 연결과 비동기 처리 | [model.py](../game_ai/model.py), [director.py](../game_ai/director.py) |

## 폴더

| 경로 | 내용 |
|---|---|
| `game_ai/` | 모듈 본체 (위 표). `game_ai/rules/` 는 언어별 검사 규칙과 기본 문구 JSON |
| `cases/` | 언어와 상관없는 공통 시험 사례 JSON ([형식](RULES.md)), 시험 질문용 합성 마을 자료 `cases/probe_world/` |
| `tests/` | 시험. `python -m unittest discover -s tests -t .` |
| `examples/` | [NPC 프로젝트 파일](../examples/npc/my-game.ko.json), [챗봇](../examples/chatbot/chat.py), [성격별 대화](../examples/personas/README.md), [합성 게임 자료](../examples/data/), [Node.js 연동](../examples/node/bridge.mjs), [Node.js 실시간 대화](../examples/node/live.mjs), [Unity](../examples/unity/README.md)·[Godot 동료 NPC](../examples/godot/README.md), [Luanti 모드](../examples/luanti/init.lua), [Luanti 상점 주인 완성 예제](../examples/luanti_shop/README.md), [스스로 움직이는 NPC](../examples/luanti_behavior/README.md), [Stendhal 마을 사람들](../examples/stendhal/README.md) |
| `docs/` | [게임에 행동 붙이기](CONNECT_KO.md), [이식 가이드](PORTING_KO.md), [요청 형식](PROTOCOL.md), [규칙 파일](RULES.md), [검사기와 행동 분리](ACTIONS.md), [모델 조정](TUNING_KO.md), [검토 기록](history/). Studio 설명은 [문서](../README.md#문서)에 |
| `scripts/` | 배포용 ZIP·PYZ 만들기 (`python scripts/build_portable.py` → `dist/`) |
| [CHANGELOG.md](../CHANGELOG.md) | 버전별 변경 |
