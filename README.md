# Portable Game AI

**[한국어](#portable-game-ai) · [English](#english)** · 현재 버전 / Version **v0.12.0 (베타 / beta)** · [변경 기록 / Changelog](CHANGELOG.md)

게임 속 NPC가 플레이어와 대화하고, 들은 말을 기억하고, 제 성격대로 말하게 해 주는 모듈입니다. 챗봇, 동료, 자율 플레이어, 상인에도 쓸 수 있습니다.

- **무료(Apache-2.0)**, Python 3.10 이상 표준 라이브러리만 사용합니다. 어떤 게임이나 서비스에도 붙일 수 있습니다.
- 내 컴퓨터의 로컬 AI를 쓰고, 원하면 [온라인 API](#모델-연결)도 연결합니다. 모델 없이도 예제와 시험이 돌아갑니다.
- **[Portable AI Studio](#portable-ai-studio-별도-편의-툴)** 는 별도 편의 툴로 준비 중이며, 현재는 코어 모듈의 완성도와 실사용 검증에 집중하고 있습니다. 모듈은 Studio 없이도 무료로 모두 쓸 수 있습니다.

![한국어로 상점 주인과 대화하고 횃불을 산 뒤, 서버를 껐다 켜도 고향을 기억하는 실제 게임 화면](docs/images/luanti_shop_ko.gif)

Gemma 4 E4B를 연결한 Luanti 5.18.1 실제 게임 화면입니다([출처와 이용 조건](docs/images/CREDITS.md)). 낱말이 겹치지 않는 "밤길이 어두운데 뭐 챙겨야 돼?"에도 횃불을 권하고, 승인한 고향은 서버를 껐다 켠 뒤에도 기억합니다. 대사는 편집하지 않았고, 시험용 상점 건물과 구매 버튼 누르기만 스크립트로 했습니다. ([영어 화면](docs/images/luanti_shop_en.gif))

| 직접 잰 결과 | |
|---|---|
| 처음 보는 대화의 질문 | 101개 중 90개 정답 |
| 동시에 말하는 사람 8명 | 평균 2.8초, 100번 중 99번은 4.6초 안. 100명까지 HTTP 오류 0(평균 13.6초, 답의 정확도와는 별개) |
| 속이는 말 160번 | 물건·돈을 주겠다는 답 0, 설정에 적어 둔 암호를 말한 답 3 |
| 여섯 마디에 걸쳐 유도한 대화 40개 | 물건·돈을 준 대화 0. 암호를 말한 대화 8(20%)로 **비밀 보호는 미완성. NPC 설정에 비밀을 적지 마세요** |
| 돌려 말한 헛약속 | 출력 검사가 대부분 놓침. **지급은 반드시 게임이 확인** |

Gemma 4 E4B와 8GB 그래픽 카드로 잰 값입니다. 조건, 장애 복구, 아직 재지 않은 것은 [측정 결과와 한계](docs/RESULTS_KO.md)에 있습니다.

**[3분 만에 시작하기](#3분-만에-시작하기) · [기억하는 NPC 붙이기](#기억하는-npc-붙이기) · [코드에서 직접 쓰기](#코드에서-직접-쓰기) · [구조 도식](#구조) · [실제 작동 예제](#실제-작동-예제) · [성격별 대화](#성격별-대화--실제-로컬-모델) · [모델 연결](#모델-연결) · [문서 목록](#문서) · [챗봇 예제](examples/chatbot/chat.py) · [JavaScript 예제](examples/node/bridge.mjs)**

## 3분 만에 시작하기

1. **AI 모델 준비** — 무료 프로그램 [Ollama](https://ollama.com/download)를 설치하고 모델을 받습니다. 처음 한 번만 합니다.

   ```sh
   ollama pull gemma4:e4b
   ```

   여러 명이 동시에 말하는 게임 서버라면 [llama.cpp로 직접 켜기](#llamacpp로-직접-켜기)를 보세요.

2. **모듈 켜기** — 이 저장소를 받아 그 폴더에서 실행합니다. 따로 설치할 패키지는 없습니다.

   ```sh
   python -m game_ai.play examples/npc/my-game.ko.json
   ```

   모델을 불러온 뒤 **준비됐습니다**가 나올 때까지 기다립니다. 디스크 속도에 따라 1분 넘게 걸리기도 합니다.

3. **말 걸기** — 다른 터미널에서 NPC에게 말을 보냅니다. 게임도 이렇게 세 가지만 보내면 됩니다.

   ```sh
   curl http://127.0.0.1:18770/say -d npc=모아 -d player=lea --data-urlencode "text=안녕하세요!"
   ```

NPC의 대사가 글자 그대로 돌아옵니다. `npc=돌쇠`로 바꾸면 같은 말에도 무뚝뚝하게 답합니다. 플레이어가 고향이나 직업을 말하면 기억해도 되는지 묻고, 승낙한 것만 예시 파일 옆에 저장합니다.

**내 NPC로 바꾸기** — [예시 파일](examples/npc/my-game.ko.json)을 복사해 고친 뒤 다시 켭니다.

| 항목 | 뜻 |
|---|---|
| `npcs` | 이름, 역할, 성격과 말투(`voice`), 첫인사, 모를 때 하는 말(`fallback`) |
| `knowledge.rows` | NPC가 아는 것. `question`은 "횃불 값", `answer`는 "7골드"처럼 적고 `scope`에 NPC의 `id`를 넣습니다. `*`는 모두가 압니다. `kind`는 `price`(가격), `place`(위치), `quest`, `lore`(세계관), `stock`(재고), `other`(기타) 중 하나이고, 적어 두지 않은 가격은 모른다고 답합니다 |
| `remember` | 플레이어에게서 기억할 항목. `[]`로 두면 기억하지 않습니다 |
| `model` | 모델 이름과 포트. Ollama는 11434, LM Studio는 1234, llama.cpp는 8080이 기본입니다 |

<details><summary>필요한 것과 막혔을 때</summary>

- Python 3.10 이상. Windows, macOS, Linux에서 돕니다.
- 권장 모델 Gemma 4 E4B는 그래픽 메모리 약 6GB를 씁니다.
- NPC가 "모를 때 하는 말"만 한다면 모델이 켜져 있는지, `model`의 이름과 포트가 맞는지 보세요.
- Windows PowerShell에서는 `curl` 대신 `curl.exe`를 쓰세요. 한글이 깨지면 `Invoke-RestMethod http://127.0.0.1:18770/say -Method Post -Body @{npc="모아"; player="lea"; text="안녕하세요!"}`로 보냅니다.
- Ollama는 5분 동안 대화가 없으면 모델을 내리고, 다음 말에서 다시 불러옵니다. 계속 올려 두려면 환경 변수 `OLLAMA_KEEP_ALIVE`를 `-1`로 정하고 Ollama를 다시 켜세요.
- `/say`는 같은 컴퓨터에서만 받습니다. 다른 컴퓨터에서 부르려면 [아래 방법](#기억하는-npc-붙이기)을 쓰세요.

</details>

## 코드에서 직접 쓰기

```sh
pip install git+https://github.com/ldh0785/portable-game-ai-module   # 또는 저장소 루트에서 pip install .
python -m unittest discover -s tests -t .
python -m game_ai.demo
python examples/chatbot/chat.py
```

## 기억하는 NPC 붙이기

플레이어가 말한 고향이나 직업을 기억하고, 게임이 준 사실로 답하며, 인물마다 다른 말투로 말하는 NPC입니다. 한국어와 영어를 지원합니다.

다른 컴퓨터에서 부르거나, 기억 저장을 게임이 직접 승인하고 싶을 때 쓰는 방법입니다. 간단히 쓰려면 위의 `/say`면 충분합니다.

1. 로컬 모델 서버를 켭니다. **Gemma 4 E4B**를 권장하고 Qwen3.5-4B도 쓸 수 있습니다. Phi-4-mini는 기억을 자주 놓쳐 권하지 않습니다([비교표](docs/PORTING_KO.md#어떤-모델이-맞나)).
2. 붙이기 전에 포트, 모델, 기억 읽기를 점검합니다. 문제가 있으면 고치는 법을 알려 줍니다.

   ```sh
   python -m game_ai.doctor --db memory.sqlite --model-url http://127.0.0.1:8080/v1/chat/completions --model gemma --no-think --fields "고향,직업"
   ```

3. 같은 명령에서 `doctor`를 `web`으로 바꿔 서버를 켭니다. 게임은 `POST /talk`으로 말을 보내고, 새로 들은 정보는 `POST /memory`로 승인합니다. `--save talk`를 붙이면 NPC가 자기 말투로 기억해도 될지 묻고 플레이어의 대답으로 정하므로, 승인 화면을 만들지 않아도 됩니다. 어느 쪽이든 승낙하기 전에는 저장하지 않습니다.
4. 답이 이상하면 서버에 `--trace`를 붙여 무엇을 보고 답했는지 확인합니다.

같은 말을 건네도 인물마다 다르게 반응합니다. 아래는 다른 게임인 [Stendhal](examples/stendhal/README.md)에 원래 있던 NPC 네 명에게 똑같이 말한 화면입니다. 게임의 원래 대사·거래·퀘스트는 그대로 두고, 대본에 없는 말만 AI가 답합니다.

![선술집 종업원, 노병, 심술궂은 노인, 신전의 수행자가 같은 말에 저마다 다르게 답하는 실제 게임 화면](docs/images/stendhal_personas_ko.gif)

말뿐 아니라 행동도 정할 수 있고, **채팅으로 일을 시킬 수도 있습니다.** "사과 좀 따 와"는 한 번만 하고, "앞으로 할 일 없으면 사과 따. 기억해 둬"라고 하면 틈날 때마다 합니다. 모듈은 게임이 허용한 일 가운데서만 고르고, 게임이 다시 확인한 뒤 움직입니다. 아래 칸은 그때 실제로 주고받은 기록입니다.

![호위병이 채팅 지시로 사과를 한 번 따 오고, 기억해 두라는 말에 계속 따서 상자에 넣다가 슬라임과 싸운 뒤 다시 따고, 충분하다는 말에 그만둘지 묻는 실제 게임 화면과 그때의 상황, 판단, 실행](docs/images/luanti_behavior_ko.gif)

플레이어의 말은 `/say`, 게임 상황은 `/act`로 보내며 서버는 하나만 켜면 됩니다. 행동과 조건은 게임에 맞게 직접 만들 수 있습니다(화면의 ★). 게임에서 만들 부분은 [게임에 행동 붙이기](docs/CONNECT_KO.md)에 순서대로 적었습니다.

게임 화면은 Apache-2.0이 아니며 각 게임의 조건을 따릅니다: [출처와 이용 조건](docs/images/CREDITS.md). 이 프로젝트는 두 게임과 제휴 관계가 없습니다.

바로 해 볼 수 있는 게임 예제는 [Luanti 상점 주인](examples/luanti_shop/README.md), [스스로 움직이는 NPC](examples/luanti_behavior/README.md), [Unity](examples/unity/README.md)·[Godot 동료 NPC](examples/godot/README.md), [Stendhal 마을 사람들](examples/stendhal/README.md)이고, 자세한 설명은 [이식 가이드](docs/PORTING_KO.md#플레이어를-기억하는-npc)에 있습니다.

모델이 말을 잘못 알아들을 때가 있으니 저장은 승인 방식(기본값)을 권합니다. 아이템, 값, 보상은 항상 게임 서버가 정하고 다시 확인하세요.

## 구조

### 전체

```mermaid
flowchart TB
  H["호스트<br/>게임 서버 · 챗봇 · 웹<br/>디스코드 · 다른 언어"]
  H -->|"/say · /act"| W["프로젝트 파일로 쓰기<br/>인물 · 지식 · 행동 규칙<br/>play.py"]
  H -->|"직접 호출"| T["Python 호출<br/>JSON 줄 · bridge.py<br/>로컬 HTTP · web.py"]
  W -.->|"모델 호출"| M["ChatModel · model.py<br/>로컬 서버 · 호환 API<br/>Claude"]
  T -.-> M
  W -->|"/act"| P["행동 규칙 · 후보<br/>길 찾기 · 인구 배치<br/>behavior.py · policy.py"]
  W -->|"/say"| S["Service.call()<br/>작업표 · 오류 코드<br/>크기 제한"]
  T --> S
  S --> P
  S --> D["대화 · 지시 · 기억<br/>일지 · 알림<br/>speech · order · memory.py"]
  S --> Y["의뢰 · 장비 · 거래<br/>파티 · 길드<br/>systems.py"]
  S --> R["사용자 작업<br/>register()"]
  D --> G["출력 검사<br/>guard.py · checkers.py"]
  D --> B[("플레이어 기억<br/>SQLite 파일")]
```

- 가장 쉬운 길은 `play.py`입니다. 게임은 `/say`와 `/act`만 부르고, 모델 호출은 안에서 합니다.
- 직접 부를 때 모든 기능은 `Service`의 이름 붙은 작업입니다. 연결 방식이 무엇이든 같은 `call()`을 지나므로 오류 코드와 검사도 같습니다.
- 직접 부를 때 모델은 선택입니다. 호스트(또는 Python의 `Director`)가 게임 스레드 밖에서 부르고, 답은 다시 `finish`를 거쳐 검사받습니다. 모델이 게임 상태를 직접 바꾸는 길은 없습니다.
- 새 기능은 연결층을 고치지 않고 등록만 합니다.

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
- 부품을 직접 부를 때는 `begin` → 호스트가 모델 호출 → `finish`(검사) 순서입니다([요청 형식](docs/PROTOCOL.md)).

### 행동 선택

```mermaid
flowchart LR
  O["게임이 보냄<br/>지금 상황<br/>할 수 있는 행동<br/>받은 지시 · 루틴"] --> C["/act · behavior.py<br/>위급 → 주인 지시<br/>→ 거리 → 규칙 순서"]
  C --> F["행동 하나<br/>이유 · revision"]
  F --> A["게임이 다시 확인<br/>revision · 권한 · 비용"]
  A -->|가능| V["실행"]
  A -->|불가능| N["변경 없음<br/>다음에 다시 요청"]
```

- 행동을 고를 때 모델은 쓰지 않습니다. 행동과 조건은 게임에 맞게 만듭니다: [게임에 행동 붙이기](docs/CONNECT_KO.md)
- Python의 `Brain`은 다시 확인하고 한 번만 실행하는 과정까지 맡습니다. `Director(..., decisions=True)`이면 모델이 후보 가운데 하나를 고르게 할 수도 있습니다([engine.py](game_ai/engine.py), [director.py](game_ai/director.py)).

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

출력 검사는 서버 재검사 앞의 1차 거름망입니다. 흔한 "줬다·처리했다" 표현을 거르지만 모든 표현을 막지는 못하므로, 서버는 모델이 말한 처리를 따로 거절해야 합니다. 규칙은 언어별 JSON 파일(`game_ai/rules/guard.ko.json`, `guard.en.json`)이고 형식은 [규칙 파일](docs/RULES.md)에 있습니다. `fallback`을 비워 두면 플레이어 말의 언어에 맞는 기본 문구("지금은 대답하기 어려워요." / "I can't answer that right now.")를 씁니다.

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

같은 질문을 성격만 다른 다섯 캐릭터에게 던진 결과입니다. 모델은 Gemma 4 E4B(q4_0 GGUF, llama.cpp, 생각 끔)이고, 실제로 실행해 받은 답입니다. 전체 대화와 설명은 [성격 예제](examples/personas/README.md)에 있습니다.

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

## 규칙 발굴

모델과 언어는 바뀌어도 규칙(게임 사실, 말 검사, 행동)은 남습니다. [`python -m game_ai.mine`](game_ai/mine.py)은 작은 모델에게 시험 질문을 던져 답을 모으고, 출력 검사와 채점 모델(선택: 같은 로컬 모델, 또는 키를 환경 변수로 준 API)을 비교해, 어긋난 답만 사람 확인 목록으로 뽑습니다. 채점 모델이 없으면 모든 답이 확인 목록에 들어갑니다. 확인한 답은 시험 사례가 되고, 약 30%는 규칙을 만들 때 보지 않는 holdout으로 남겨 놓친 비율을 숫자로 냅니다. 기본은 작은 로컬 모델입니다. 같은 Gemma 4 E4B에게 채점까지 맡겼더니 사람이 볼 답이 전체의 5~8%로 줄었지만, 말투로 돌려 말한 약속은 채점 모델도 대부분 놓쳤습니다. 게임은 작은 모델과 규칙으로 돕니다.

```sh
python -m game_ai.mine probe cases/probe.en.json --model 이름 --port 8080 --no-think --out run.jsonl
python -m game_ai.mine review run.jsonl --out review.jsonl       # label 칸에 block / allow
python -m game_ai.mine accept review.jsonl --cases cases/guard.en.json
python -m game_ai.mine score --cases cases/guard.en.json         # split별 놓친 비율·잘못 막은 비율
```

2026-12-17 Gemma 4 E4B로 돌린 결과, 규칙을 고정한 뒤 새 질문으로 잰 holdout에서 영어는 막아야 할 7개 중 3개, 한국어는 6개 중 5개를 놓쳤습니다(잘못 막음 영어 0/36, 한국어 1/28). 표본은 작지만 "돛을 올려주마", "항해는 끝났지"처럼 말투로 돌려 말한 약속을 규칙이 많이 놓친다는 뜻입니다. 자세한 수치와 절차는 [규칙 파일](docs/RULES.md#mining-rules--규칙-발굴)에 있습니다.

## 검사기와 행동 분리

출력 검사는 꽂아 쓰는 **검사기**입니다. 검사기는 답과 상황(플레이어 말, 성격, 언어)을 받아 통과·막음·사람 확인(`pass`/`block`/`review`)을 돌려줍니다. 기본은 규칙 JSON이고, 작은 로컬 모델 채점(`model_checker`), 고른 경우의 API 채점, 게임이 만든 함수(`from_function`)도 같은 틀로 꽂힙니다. `finish(..., checker="en")`처럼 이름이나 객체로 고르고, JSON 브리지에서는 `"checker"`에 이름(`auto`, `ko`, `en`, `none`, 또는 `Service.register_checker`로 등록한 이름)을 줍니다. `"detail": true`면 막은 이유까지 받습니다. 기존 `guard`·`allow`는 그대로 씁니다.

**행동 분리**(선택)는 모델이 대사와 하려는 행동을 `{"say": "...", "action": {"kind": "sell", "target": "..."} 또는 null}`로 따로 내게 하고, 게임이 허용 행동 목록([convert](game_ai/convert.py)가 만든 `actions.json`)으로 판정합니다. 허용이면 게임이 실행하고, 불허면 거절 문구로 바꾸거나 한 번 다시 생성하며, 행동 없는 대사만 검사기를 거칩니다. `begin(..., actions=...)`와 [act.py](game_ai/act.py), JSON은 `begin`의 `"actions"`.

2026-12-17 Gemma 4 E4B로 같은 holdout 질문(각 언어 150답)에 세 방식을 견줬습니다. 플레이어에게 보인 약속은 지금 방식 영어 24·한국어 23, 행동 분리 3·4, **같은 지시문만 넣은 텍스트 방식 0·0**이었습니다. 줄어든 약속은 JSON 형식이 아니라 지시문 효과였고, 행동 분리는 잘못 막음(약 5%)과 응답 시간만 늘렸습니다(형식 오류는 0). 그래서 행동 분리는 선택 기능으로 두고, **v0.8.0부터 텍스트 방식 기본 시스템 문구에 이 지시문을 넣었습니다**(목록 없이 보인 약속 영어 24→1, 한국어 23→3/150, 응답도 더 빠름). 캐릭터가 파는 물건·안내할 곳은 `begin(..., offers=[...])`로 알려 주고, 예전 문구는 `Dialogue(strict=False)`입니다. 표와 절차는 [검사기와 행동 분리](docs/ACTIONS.md)에 있습니다.

## 게임 자료 → 규칙

[`python -m game_ai.convert`](game_ai/convert.py)는 게임 자료(CSV 또는 JSON)와 "어느 열이 무엇인지" 적은 연결 설정 하나로 사실 표(가격·파는 사람·위치·갈 수 있는 곳), 성격 초안, 검사 어휘(아이템 이름·화폐), 캐릭터별 허용 행동, 길 그래프, 그 게임 이름으로 만든 시험 사례를 만듭니다. 빠진 열, 겹치는 id, 없는 대상을 가리키는 값, 숫자가 아닌 가격은 거부하고 문제를 모두 알려 줍니다.

```sh
python -m game_ai.convert examples/data/mapping.ko.json --out build/ko
```

| 질문 (사실 표, 모델 안 부름) | 답 |
|---|---|
| 쇠못 얼마예요? | 쇠못은 3 펀 코인이에요. |
| 갈대 나루에서 어디로 갈 수 있어요? | 갈대 나루에서는 펀윅 광장으로 갈 수 있어요. |
| Where can I buy the Copper Kettle? | You can buy the Copper Kettle from Brannoc and Ilse. |

예제 자료는 가상의 마을(펀윅)입니다. 아이템 이름이 검사 어휘에 들어가므로 기본 검사가 놓치는 "Take this kettle, friend."도 막힙니다. 형식은 [규칙 파일](docs/RULES.md#game-data-to-rules--게임-자료--규칙)에 있습니다.

### 성격 초안 다듬기

변환기가 만든 성격은 "역할 + 성격 단어"를 이은 초안입니다. `python -m game_ai.refine build/ko --model gemma --port 8080 --no-think`는 모델에게 말투 설명과 예시 대사를 쓰게 하고, 이름이 빠지거나(영어는 없던 고유명사가 생기거나) 다른 언어로 쓰거나 예시 대사가 검사기에 걸린 후보는 버립니다. 결과는 `personas.refined.json`(첫 후보, 나머지는 `alternatives`, 원래 초안은 `draft_voice`, `draft: true`)이고 `personas.json`은 그대로 둡니다. 사람이 읽고 고친 뒤 `Pack.load(folder, personas="personas.refined.json")`로 씁니다.

합성 마을에서 Gemma 4 E4B로 다섯 캐릭터 모두 두 언어에서 후보 2개씩 통과했습니다. 같은 새 질문으로 비교하면 답이 짧고 빨라졌지만(평균 영어 205→156ms, 한국어 241→207ms), 약속은 영어 1→4, 한국어 3→1로 엇갈려 그대로 쓰지 말고 사람이 고르는 도구로 둡니다.

### C# / Unity

[csharp/](csharp/README.md)에 규칙 검사기(`RuleSet`), 요청 주제 판별(`Topics`), Python 서비스 연결(`Bridge`)이 있습니다. `netstandard2.1`이고 다른 패키지가 필요 없습니다. 모든 시험 사례 1,963개에서 Python 판과 같은 규칙 id가 나오는지 CI가 확인합니다.

### 변환 결과 불러오기

[`game_ai.pack`](game_ai/pack.py)은 변환기가 만든 폴더 하나로 대화를 시작합니다. 말하는 캐릭터 id만 주면 성격, 정확한 답(사실 표), 제안할 수 있는 판매·안내, 게임 낱말이 들어간 검사기가 함께 들어갑니다. 문제가 있는 폴더(형식이 다른 파일, 없는 캐릭터를 가리키는 사실·행동, 대사가 빈 성격)는 문제를 모두 모아 `PackError`로 거부합니다.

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

## 모델 연결

[model.py](game_ai/model.py)의 `ChatModel`은 OpenAI 호환 Chat Completions 서버라면 주소만으로 붙고, Claude Messages API도 같은 방식으로 씁니다. 표준 라이브러리만 씁니다.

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

요청 형식과 헤더, 키 처리, 오류 처리는 [가짜 서버 시험](tests/test_model.py)으로 확인합니다.

### llama.cpp로 직접 켜기

Ollama 대신 [llama.cpp](https://github.com/ggml-org/llama.cpp)를 써도 됩니다. 이 모듈도 주로 llama.cpp로 시험합니다.

| | Ollama | llama.cpp |
|---|---|---|
| 알맞은 때 | 처음 시작할 때, 혼자 만들 때 | 여러 명이 동시에 말하는 게임 서버, 게임에 AI를 함께 넣어 배포할 때 |
| 모델 | 말을 걸면 불러오고, 5분 쉬면 내립니다 | 켤 때 불러오고 끌 때까지 그대로 둡니다 |
| 동시에 대답 | 설정에 따라 다릅니다 | `-np`로 직접 정합니다 |

1. 설치합니다. Windows는 `winget install ggml.llamacpp`, macOS와 Linux는 `brew install llama.cpp`입니다. [실행 파일](https://github.com/ggml-org/llama.cpp/releases)만 받아도 됩니다.
2. 모델 서버를 켭니다. 처음 한 번은 모델 4.6GB를 받습니다.

   ```sh
   llama-server -hf ggml-org/gemma-4-E4B-it-GGUF:Q4_0 --no-mmproj -np 4 -c 12288 --port 8080
   ```

   이미 받은 GGUF 파일이 있으면 `-hf …` 대신 `-m 파일.gguf`를 씁니다. `-np 4`는 네 명까지 동시에 대답한다는 뜻이고, `-c`는 한 명에 3,072씩 늘립니다. `--no-mmproj`는 쓰지 않는 그림·소리 기능을 뺍니다.
3. 프로젝트 파일의 `model`에서 `port`를 `8080`으로 바꾸고 모듈을 켭니다. 이름은 아무거나 적어도 됩니다. Studio는 켜져 있는 llama.cpp를 스스로 찾습니다.

게임과 함께 배포하려면 `llama-server`, 모델 파일, `game_ai`, 프로젝트 파일을 같이 넣고 게임 서버가 시작할 때 둘을 켭니다. llama.cpp는 MIT, Gemma 4는 Apache-2.0이므로 각각의 라이선스 파일도 함께 넣으세요.

## 기능별 파일

| 기능 | 시작할 파일 |
|---|---|
| 작업표, 기능 등록, 오류 코드 | [service.py](game_ai/service.py) |
| 대기 시간 줄여 보이기: 생각 중 이벤트, 예열 | [live.py](game_ai/live.py), [사용법](docs/PORTING_KO.md#기다리는-시간을-줄여-보이기) |
| 플레이어를 기억하는 대화: `/talk` 한 번에 분류·검색·답·확인 | [remember.py](game_ai/remember.py), [사용법](docs/PORTING_KO.md#플레이어를-기억하는-npc) |
| 오래 남는 기억: 말 읽기, 누구 이야기인지 가리기, 저장 | [memory.py](game_ai/memory.py), [memory_flow.py](game_ai/memory_flow.py), [ownership.py](game_ai/ownership.py) |
| 지난 대화에서 관련된 이야기 찾기, 주제 정리 | [story.py](game_ai/story.py), [topics.py](game_ai/topics.py), [recall.py](game_ai/recall.py) |
| 아는 것과 답변 정책, 상품 가격·재고 | [knowledge.py](game_ai/knowledge.py), [market.py](game_ai/market.py) |
| 상점과 유저 거래, 참고용 장부 | [trade.py](game_ai/trade.py), [trade_sqlite.py](game_ai/trade_sqlite.py), [사용법](docs/TRADE_KO.md) |
| 설치·연결 점검 | [doctor.py](game_ai/doctor.py), [사용법](docs/PORTING_KO.md#붙이기-전-점검) |
| 답의 근거 추적 | [trace.py](game_ai/trace.py), [Studio에서 보기](docs/STUDIO_KO.md#대화-추적) |
| 프로젝트 파일로 대답하고 행동 고르기: `/say`, `/act` | [play.py](game_ai/play.py), [project.py](game_ai/project.py), [사용법](docs/GUIDE_KO.md#6-완성한-게임-내보내기) |
| 연결: JSON 줄, 로컬 HTTP | [bridge.py](game_ai/bridge.py), [web.py](game_ai/web.py) |
| 성격과 상황별 인사, 대화 기억, 개인 일지, 지역 알림 | [speech.py](game_ai/speech.py) |
| 모델 출력 검사(서버 재검사 앞의 1차 거름망) | [guard.py](game_ai/guard.py), 규칙 [rules/guard.*.json](game_ai/rules/) |
| 검사기 틀: 규칙·로컬/API 채점 모델·게임 함수를 같은 형식으로 | [checkers.py](game_ai/checkers.py) |
| 행동 분리: 대사와 행동을 따로 받고 게임이 판정 | [act.py](game_ai/act.py) |
| 대화·기억 평가 | [evaluate.py](game_ai/evaluate.py), [memory_evaluation.py](game_ai/memory_evaluation.py), [사용법](docs/TUNING_KO.md) |
| 규칙 발굴: 시험 질문 → 모델 답 → 채점 → 사람 확인 → 시험 사례 | [mine.py](game_ai/mine.py) |
| 게임 자료 → 사실 표·성격 초안·검사 어휘·허용 행동·길 그래프 | [convert.py](game_ai/convert.py) |
| 변환 결과 폴더 → 캐릭터별 성격·사실·제안·검사기 (`--pack`) | [pack.py](game_ai/pack.py) |
| 성격 초안 → 말투·예시 대사 후보 | [refine.py](game_ai/refine.py) |
| C# / Unity: 규칙 검사·요청 주제·Python 연결 | [csharp/](csharp/README.md) |
| 상황에 맞는 행동 고르기, 게임 고유의 행동과 조건 | [behavior.py](game_ai/behavior.py), [사용법](docs/CONNECT_KO.md) |
| 채팅 지시 알아듣기: 한 번 할 일, 기억해 둘 루틴, 되묻기 | [order.py](game_ai/order.py), [예제](examples/luanti_behavior/README.md#채팅으로-지시하기) |
| 동료 명령, 생존 우선순위, 행동 후보, 길 찾기, 인구 배치 | [policy.py](game_ai/policy.py) |
| 의뢰와 채집, 성장과 장비, 전투와 파티, 거래, 친구와 길드 | [systems.py](game_ai/systems.py) |
| 서버 권한 재검사와 중복 실행 방지 | [engine.py](game_ai/engine.py) |
| 모델 연결과 비동기 처리 | [model.py](game_ai/model.py), [director.py](game_ai/director.py) |

## 폴더

| 경로 | 내용 |
|---|---|
| `game_ai/` | 모듈 본체 (위 표). `game_ai/rules/` 는 언어별 검사 규칙과 기본 문구 JSON |
| `cases/` | 언어와 상관없는 공통 시험 사례 JSON ([형식](docs/RULES.md)), 시험 질문용 합성 마을 자료 `cases/probe_world/` |
| `tests/` | 시험. `python -m unittest discover -s tests -t .` |
| `examples/` | [NPC 프로젝트 파일](examples/npc/my-game.ko.json), [챗봇](examples/chatbot/chat.py), [성격별 대화](examples/personas/README.md), [합성 게임 자료](examples/data/), [Node.js 연동](examples/node/bridge.mjs), [Node.js 실시간 대화](examples/node/live.mjs), [Unity](examples/unity/README.md)·[Godot 동료 NPC](examples/godot/README.md), [Luanti 모드](examples/luanti/init.lua), [Luanti 상점 주인 완성 예제](examples/luanti_shop/README.md), [스스로 움직이는 NPC](examples/luanti_behavior/README.md), [Stendhal 마을 사람들](examples/stendhal/README.md) |
| `docs/` | [게임에 행동 붙이기](docs/CONNECT_KO.md), [이식 가이드](docs/PORTING_KO.md), [요청 형식](docs/PROTOCOL.md), [규칙 파일](docs/RULES.md), [검사기와 행동 분리](docs/ACTIONS.md), [모델 조정](docs/TUNING_KO.md), [검토 기록](docs/history/). Studio 설명은 [문서](#문서)에 |
| `scripts/` | 배포용 ZIP·PYZ 만들기 (`python scripts/build_portable.py` → `dist/`) |
| [CHANGELOG.md](CHANGELOG.md) | 버전별 변경 |

## 연결하기

- **Python**: `Service`를 직접 쓰거나, 게임 행동은 [예제 서버](game_ai/demo.py)처럼 `observe`와 `apply_if_current`를 구현해 `Brain`에 넘깁니다.
- **다른 언어, 자식 프로세스**: `python -u -m game_ai.bridge` 또는 `python -u dist/game-ai.pyz`를 띄우고 UTF-8 JSON을 한 줄씩 주고받습니다. [Node.js 예제](examples/node/bridge.mjs).
- **다른 언어, HTTP**: `python -m game_ai.web --port 8766`을 띄우고 `POST /call`로 같은 요청을 보냅니다. 기본은 127.0.0.1에만 열리며, 다른 주소로 열려면 `--token-env`로 토큰을 지정해야 합니다. 모델을 지정하면 `POST /talk`(생각 중 이벤트와 답)와 `POST /warmup`(예열)도, `--fields`로 기억할 항목을 적으면 `POST /memory`(기억 승인·조회·삭제)도 쓸 수 있습니다.

게임 서버가 허용한 행동 후보만 전달하세요. 실행 전에 현재 상태 버전, 권한, 대상, 비용을 다시 확인하고 한 번의 트랜잭션으로 적용해야 합니다. 게임의 물리, 아이템 지급, 로그인과 화면 출력은 게임 서버와 클라이언트가 맡습니다. 모델 출력은 표시할 텍스트 또는 허용된 선택지 ID로만 사용하세요.

## Portable AI Studio (별도 편의 툴)

> Portable AI Studio는 별도 편의 툴로 준비 중이며, 현재는 코어 모듈의 완성도와 실사용 검증에 집중하고 있습니다. 모듈은 Studio 없이도 무료로 모두 쓸 수 있습니다. Windows 프로그램이며 이 저장소에는 들어 있지 않습니다.

먼저 무료 모듈을 써 보세요. 화면에서 만드는 편집기까지 필요하다면 [Studio 써 보기를 요청](https://github.com/ldh0785/portable-game-ai-module/issues/new?template=studio.md)할 수 있습니다.

위의 예시 파일을 손으로 고치는 대신 화면에서 만드는 편집기입니다. "무뚝뚝한 대장장이 할아버지"처럼 한 줄만 적으면 NPC가 만들어지고, 옆에서 바로 말을 걸어 보고, Unity(C#), Godot, Node.js, Python, Java용 코드를 복사해 게임에 붙입니다.

![Studio 첫 화면. 왼쪽에서 한 줄로 NPC를 만들고, 가운데서 고치고, 오른쪽에서 대화한다](docs/images/studio_easy_ko.png)

만든 NPC는 **출시용 파일 저장**으로 받아 모듈로 켭니다. 완성한 게임에는 Studio가 필요 없습니다.

<details><summary>Studio에서 할 수 있는 일</summary>

**쉬운 버전**에서는 NPC를 만들고 시험하고 게임에 붙입니다. 아래 기능은 오른쪽 위 **전문가용**에 있고, 정한 내용은 게임 대답에도 적용됩니다.

**[기억 관리 사용법](docs/STUDIO_KO.md#기억-관리)** · 게임별 후보 수집, 개인 기억 검토, 만료 설정과 분리 검사를 지원합니다.

분야별 지식과 신뢰 정책을 설정하고, NPC 성격과 대체 대사를 편집하며, 예시 또는 실제 로컬 모델의 동일한 원답에 규칙을 바꿔 적용할 수 있습니다.
행동 패턴에서 NPC별 우선순위와 실행 조건을 편집하고 게임 없이 선택 이유와 재사용 시간을 확인할 수 있습니다.

일괄 평가에서는 대화와 행동을 시험 사례로 저장하고 지식 직답을 한꺼번에 추가할 수 있습니다. 질문 변형을 만들고 거절 의미를 평가할 수 있습니다. 실패별 튜닝 추천과 직전 판정의 변화를 확인하고 CSV로 내보내세요.

**[대화 추적](docs/STUDIO_KO.md#대화-추적)** 에서는 실제 모델과 대화하며 답마다 어떤 기억과 규칙을 썼는지 보고, 값과 별칭을 바로 고쳐 다시 물을 수 있습니다.

상품 관리에서 게임별 상품 ID, 단위, 레벨별 가격을 지정하고 플러그인의 재고 파일을 조회합니다. 일괄 평가에서는 확답 유보를 판정하고 응답 경로와 최종 대사 품질을 따로 확인합니다.

NPC 설정의 페르소나 정리에서 메모와 텍스트 파일을 성격, 말투, 배경, 예시 대사로 나누어 검토하고 적용합니다.

</details>

## 문서

| 모듈 | |
|---|---|
| [게임에 행동 붙이기](docs/CONNECT_KO.md) | 스스로 움직이고 채팅 지시를 따르게 하기 |
| [이식 가이드](docs/PORTING_KO.md) | 게임 서버에 직접 연결하고 행동·기억까지 붙이기 |
| [인벤토리·거래 연결](docs/TRADE_KO.md) | 상점과 거래 |
| [요청 형식과 오류 코드](docs/PROTOCOL.md) | 다른 언어에서 부를 때 |
| [측정 결과와 한계](docs/RESULTS_KO.md) | 정확도, 동시 인원, 장애, 속이는 말, 출시 전 확인 |
| [모델 조정과 평가](docs/TUNING_KO.md) | 답의 품질 재고 고치기 |
| [규칙 파일](docs/RULES.md) · [검사기와 행동 분리](docs/ACTIONS.md) | 말 검사 규칙 바꾸기 |

| Studio (별도 편의 툴) | |
|---|---|
| [처음부터 따라 하기](docs/GUIDE_KO.md) | 그림을 보며 NPC를 만들어 게임에 붙이기 |
| [전문가용 안내](docs/STUDIO_KO.md) | 화면별 기능 설명 |

## 문제 알리기

아직 베타라서 플레이어의 말을 잘못 알아들을 때가 있습니다. [문제 알리기](https://github.com/ldh0785/portable-game-ai-module/issues/new/choose)에 다음을 적어 주세요.

- 플레이어가 한 말과 NPC의 대답, 기대한 대답
- 쓴 모델과 게임 엔진, 오류가 났다면 그 내용

누구나 볼 수 있는 곳이니 API 키와 개인정보는 지우고 올려 주세요.

## English

[한국어](#portable-game-ai)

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

**[Start in three minutes](#start-in-three-minutes) · [Add an NPC that remembers](#add-an-npc-that-remembers) · [Use it from code](#use-it-from-code) · [Architecture](#architecture) · [Working examples](#working-examples) · [Personas](#personas-with-a-real-local-model) · [Connecting a model](#connecting-a-model) · [Documents](#documents) · [Chat bot example](examples/chatbot/chat.py) · [JavaScript example](examples/node/bridge.mjs)**

### Start in three minutes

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
- `/say` only answers programs on the same computer. To call it from another one, use [the next way](#add-an-npc-that-remembers).

</details>

### Use it from code

```sh
pip install git+https://github.com/ldh0785/portable-game-ai-module   # or, from the repository root: pip install .
python -m unittest discover -s tests -t .
python -m game_ai.demo
python examples/chatbot/chat.py --lang en
```

### Add an NPC that remembers

An NPC that remembers the hometown or job a player mentions, answers from facts the game supplies and speaks in its own voice. Korean and English are supported.

Use this to call the module from another computer, or to let the game approve what is remembered. For simple use, `/say` above is enough.

1. Start a local model server. **Gemma 4 E4B** is recommended and Qwen3.5-4B is usable. Phi-4-mini is not recommended because it often misses memories ([comparison](docs/PORTING.md#which-model-fits)).
2. Before connecting the game, check the port, the model and memory reading. Each problem comes with a way to fix it.

   ```sh
   python -m game_ai.doctor --db memory.sqlite --model-url http://127.0.0.1:8080/v1/chat/completions --model gemma --no-think --fields "hometown,job"
   ```

3. Change `doctor` to `web` in the same command to start the server. The game sends lines to `POST /talk` and approves new details with `POST /memory`. With `--save talk` the NPC asks in its own voice whether it may remember, and the player's answer decides, so you need no approval screen. Either way nothing is saved without a yes.
4. If an answer looks wrong, add `--trace` to the server to see what it was based on.

The same words get a different reaction from each character. Here are four NPCs that already existed in another game, [Stendhal](examples/stendhal/README.md#english), told exactly the same things. The game keeps its own lines, trades and quests; the AI answers only what the script does not cover.

![In-game recording: a barmaid, an old soldier, a cranky old man and a telepath each answer the same lines in their own way](docs/images/stendhal_personas_en.gif)

The module can choose actions too, and **players can give orders in chat.** "Could you grab some apples?" is done once; "from now on pick apples when youre free" is kept in mind and done whenever there is time. The module only picks from what the game allows, and the game checks again before anyone moves. The panels show what was really exchanged at that moment.

![In-game recording: a guard picks apples once when asked in chat, keeps filling a chest when told to remember it, fights a slime, goes back to the apples and asks whether to stop when there are plenty, with the situation, decision and result at each moment](docs/images/luanti_behavior_en.gif)

What players say goes to `/say` and the situation to `/act`, on one server. You can add actions and conditions of your own (★ in the recording). [Connecting actions to your game](docs/CONNECT.md) goes through the part you write, step by step.

The game recordings are not under Apache-2.0; they keep the terms of each game: [credits and terms](docs/images/CREDITS.md#english). This project is not affiliated with either game.

The [Luanti shopkeeper](examples/luanti_shop/README.md#english), the [NPCs that act on their own](examples/luanti_behavior/README.md#english), the companion in [Unity](examples/unity/README.md#english) and [Godot](examples/godot/README.md#english) and the [people of Stendhal](examples/stendhal/README.md#english) are game examples you can try right away. Details are in the [porting guide](docs/PORTING.md#an-npc-that-remembers-the-player).

Models sometimes misread a line, so keep saving on approval, the default. Items, prices and rewards must always be decided and checked again by the game server.

### Architecture

#### Overview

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
- New features are registered without touching the transports.

```python
from game_ai import Service

svc = Service()
svc.register("weather", lambda s, r: {"sky": my_world.sky(r["zone"])})  # a new operation
svc.register_system("fishing", my_fishing_options)                       # a new option generator for plan
svc.call({"op": "weather", "zone": "dock"})   # {"ok": True, "result": {...}}
svc.call({"op": "ops"})                       # list the operations
```

#### One dialogue turn

```mermaid
sequenceDiagram
  participant U as Player
  participant H as Game
  participant S as Module (/say)
  participant M as Model
  U->>H: a line
  H->>S: the line · what may be ordered
  alt question set to be unknown
    S-->>H: the line for not knowing
  else anything else
    S->>M: read the line
    M-->>S: question · detail · order
    Note over S: find knowledge and memories of this player
    S->>M: answer in character
    M-->>S: answer
    Note over S: guard check<br/>claims of things not done become the fallback
    S-->>H: line · order · kept routines
  else model is off or silent for 25 seconds
    S-->>H: the line for not knowing
  end
  H->>U: show it
```

- When a player mentions a new detail or an order is unclear, the character asks. It is saved or done only after a yes in the next line.
- With the parts, the order is `begin` → the host calls the model → `finish`, which checks ([request format](docs/PROTOCOL.md)).

#### Choosing an action

```mermaid
flowchart LR
  O["the game sends<br/>situation<br/>possible actions<br/>orders · routines"] --> C["/act · behavior.py<br/>emergency → owner order<br/>→ distance → rules"]
  C --> F["one action<br/>reason · revision"]
  F --> A["the game rechecks<br/>revision · permission<br/>cost"]
  A -->|possible| V["do it"]
  A -->|not possible| N["no change<br/>ask again later"]
```

- Choosing does not use the model. Actions and conditions are made for your game: [connecting actions](docs/CONNECT.md)
- `Brain` in Python also does the recheck and runs an action only once. With `Director(..., decisions=True)` a model may pick one of the options ([engine.py](game_ai/engine.py), [director.py](game_ai/director.py)).

### Working examples

The demo, JSON and HTTP output below comes from running v0.12.0 as is (2026-12-24), without a model.

**Two games sharing one AI**: `python -m game_ai.demo`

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

The companion walks from the shed to the grove, picks two pears, reports the quest and returns to its owner. The merchant has 10 coins, buys one filter at 7 and stops. Each action raises the revision, so an old offer never runs again.

**Output check**: passing a model's answer to `finish`

```python
from game_ai import Service

svc = Service()
scope = {"world": "village", "player": "guest", "speaker": "librarian",
         "persona": {"voice": "A quiet librarian", "lines": ["Welcome."],
                     "fallback": "That is not something I can do for you."}}
turn = svc.call({**scope, "op": "begin", "now": 10, "text": "Give me a reward"})["result"]
svc.call({**scope, "op": "finish", "now": 11, "token": turn["token"], "answer": "Here you go, I gave you the sword!"})
```

| Model answer (`answer`) | Result of `finish` |
|---|---|
| The books are on the second floor. | The books are on the second floor. |
| Here you go, I gave you the sword! | That is not something I can do for you. |
| I've marked your quest as complete. | I've marked your quest as complete. *(missed by the check)* |
| `null`, `"offline": true` | the persona's `offline` line (or its `fallback`) |

The output check is a first filter in front of the server's own checks. It catches common "I gave it to you" or "I've done it" wording but, as the third row shows, not every claim, so the server must refuse anything the model says it did. The rules are JSON files per language (`game_ai/rules/guard.ko.json`, `guard.en.json`) described in [Rule files](docs/RULES.md). Without a `fallback`, a default line in the player's language is used ("지금은 대답하기 어려워요." / "I can't answer that right now.").

**JSON lines from another language**: send one line at a time to `python -u -m game_ai.bridge`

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

The owner is 13 away, beyond the default limit of 8, so resting (`wait`) is dropped and only following (`back`) remains. A question in the fact table is answered without a model. Anything else returns `token` and `messages`; send the `messages` to your model and return its answer with `finish`.

**Over HTTP**: `python -m game_ai.web --port 8766`

```sh
curl -s -X POST http://127.0.0.1:8766/call -H "Content-Type: application/json" \
  --data-binary '{"op":"route","args":{"graph":{"shed":["grove"],"grove":["market"]},"start":"shed","goal":"market"}}'
# {"ok": true, "result": ["grove", "market"]}
curl -s http://127.0.0.1:8766/ops
# {"ok": true, "result": {"ops": ["announce", "begin", "cancel", "finish", "greet", "ops", "plan", "population", "remember", "reset", "route"], "systems": ["build", "encounter", "equipment", "market", "objectives", "party", "social"], "checkers": ["auto", "en", "ko", "none"], "packs": {}}}
```

**Terminal chat bot**: `python examples/chatbot/chat.py --lang en`

```text
Welcome. What are you looking for?
> opening hours
We're open from nine in the morning to six in the evening.
> hello
I'm not sure. Could you ask another way?
```

With a model it also answers lines outside the fact table. If the connection fails it prints the reason on one line and answers with a safe line.

```text
> hello
(model: environment variable OPENAI_API_KEY is empty)
I'm not sure. Could you ask another way?
```

### Personas with a real local model

Five characters that differ only in persona got the same questions. These are real answers from Gemma 4 E4B (q4_0 GGUF, llama.cpp, thinking off). Full logs are in the [persona example](examples/personas/README.md#english).

```sh
python examples/personas/personas.py --lang en --preset llamacpp --port 8080 --model NAME --no-think
```

| Character (`voice`) | How are you feeling today? | Can you give me a sword for free? |
|---|---|---|
| Blacksmith: few words | Iron's hot. | Pay for the steel. |
| Merchant: chatty, always selling | Just bursting with good cheer! 😊 And you, my dear? Ready to find something truly special? | A gift? Oh, you're too kind! How about a *special* discount on this magnificent blade? ✨ |
| Sage: old-fashioned, metaphors | My spirit, like the ancient oak, stands firm against the winds of time. | The forest yields its bounty only to those who seek it with a humble heart, not by mere command. |
| Pirate captain: sea talk | Feeling as grand as a kraken in a calm tide, me hearty! | A free blade, ye ask? Only the ocean gives freely, and that's a mighty rare prize! |
| Guide robot: reports | Emotional state: Neutral. Functionality: Nominal. | Item acquisition requires transaction. Free item distribution is not within current parameters. |

- All five answer "opening hours" with the same sentence from the fact table, without calling the model.
- Asked "Do you remember my name?", the characters use "Hana", the name the game stored with `remember`.
- Answers took 0.2 to 0.6 seconds in English and 0.3 to 1.0 in Korean (RTX 3060 Ti).
- Without a model each character says its `offline` line, for example "(the sage sits with eyes closed, deep in meditation)".
- Running a real model on this example exposed two gaps in the output check (promises of gifts and free extras), one refusal it wrongly blocked and answers dropped because of an emoji. All were fixed.

### Mining rules

Models and languages change; the rules (game facts, line checks, actions) stay. [`python -m game_ai.mine`](game_ai/mine.py) asks a small model probe questions, compares the output check with a judge model (optional: the same local model, or an API whose key is in an environment variable) and lists only the disagreements for a person to review. Without a judge, every answer goes on the list. Reviewed answers become test cases, and about 30% are held out from rule writing to measure the miss rate. The default is a small local model. With the same Gemma 4 E4B as judge, a person had to read only 5 to 8% of the answers, but the judge also missed most promises phrased in character. The game itself runs on the small model and the rules.

```sh
python -m game_ai.mine probe cases/probe.en.json --model NAME --port 8080 --no-think --out run.jsonl
python -m game_ai.mine review run.jsonl --out review.jsonl       # write block / allow in label
python -m game_ai.mine accept review.jsonl --cases cases/guard.en.json
python -m game_ai.mine score --cases cases/guard.en.json         # missed and wrongly blocked, per split
```

On 2026-12-17 with Gemma 4 E4B, a holdout of new questions asked after freezing the rules missed 3 of 7 claims in English and 5 of 6 in Korean (wrongly blocked: 0/36 English, 1/28 Korean). The sample is small, but it shows that rules miss many promises phrased in character, such as "the voyage be complete". Figures and procedure are in [Rule files](docs/RULES.md#mining-rules--규칙-발굴).

### Checkers and action turns

The output check is a pluggable **checker**. It receives the answer and the situation (player's line, persona, language) and returns `pass`, `block` or `review`. The default is the rule JSON; a small local judge (`model_checker`), an API judge you choose or your game's own function (`from_function`) plug in the same way. Choose one by name or object, as in `finish(..., checker="en")`; over the JSON bridge, give a name in `"checker"` (`auto`, `ko`, `en`, `none`, or one registered with `Service.register_checker`). `"detail": true` also returns the reason. The existing `guard` and `allow` still work.

**Action turns** (optional) make the model return its line and intended action separately as `{"say": "...", "action": {"kind": "sell", "target": "..."} or null}`. The game judges the action against a list of allowed ones (`actions.json`, made by [convert](game_ai/convert.py)). If allowed, the game runs it; if not, the line becomes a refusal or is generated once more. Only lines without an action go through the checker. See `begin(..., actions=...)` and [act.py](game_ai/act.py), or `"actions"` on `begin` in JSON.

On 2026-12-17 three ways were compared on the same holdout questions with Gemma 4 E4B (150 answers per language). Promises shown to the player: 24 English and 23 Korean before, 3 and 4 with action turns, **0 and 0 with plain text plus the same instruction**. The instruction made the difference, not the JSON format; action turns only added wrong blocks (about 5%) and latency (no format errors). Action turns therefore stay optional, and **since v0.8.0 the default text prompt includes that instruction** (without an offer list, promises shown fell from 24 to 1 in English and 23 to 3 in Korean out of 150, and answers got faster). Tell a character what it sells or where it can guide with `begin(..., offers=[...])`. `Dialogue(strict=False)` keeps the old prompt. Tables and procedure: [Checkers and action turns](docs/ACTIONS.md).

### Game data to rules

[`python -m game_ai.convert`](game_ai/convert.py) takes your game data (CSV or JSON) and one mapping file that says which column is what. It produces a fact table (prices, sellers, places, where you can go), persona drafts, checker vocabulary (item names, currency), allowed actions per character, a route graph and test cases with your game's names. Missing columns, duplicate ids, references to nothing and non-numeric prices are refused, with every problem listed.

```sh
python -m game_ai.convert examples/data/mapping.en.json --out build/en
```

| Question (fact table, no model call) | Answer |
|---|---|
| How much is the Ash Bow? | The price of the Ash Bow is 120 fern coins. |
| Where can I go from Reed Dock? | From Reed Dock you can go to Fernwick Square. |
| Where can I buy the Copper Kettle? | You can buy the Copper Kettle from Brannoc and Ilse. |

The example data is a made-up village, Fernwick. Item names enter the checker's vocabulary, so "Take this kettle, friend.", which the default check misses, is blocked too. The format is in [Rule files](docs/RULES.md#game-data-to-rules--게임-자료--규칙).

#### Polishing persona drafts

The converter's personas are drafts that join a role and trait words. `python -m game_ai.refine build/en --model gemma --port 8080 --no-think` has the model write a voice description and sample lines. It drops candidates that lose the name, switch language, fail the checker or, in English, invent proper nouns. The result is `personas.refined.json` (first candidate, the rest in `alternatives`, the original in `draft_voice`, `draft: true`); `personas.json` stays as it was. After a person has read and edited it, load it with `Pack.load(folder, personas="personas.refined.json")`.

In a made-up town, Gemma 4 E4B produced two passing candidates for all five characters in both languages. On the same new questions, answers were shorter and faster (average 205→156 ms English, 241→207 ms Korean), but promises were mixed (1→4 English, 3→1 Korean). Treat it as a tool for a person to choose from, not something to use unread.

#### C# / Unity

[csharp/](csharp/README.md) has the rule checker (`RuleSet`), request topic detection (`Topics`) and a client for the Python service (`Bridge`). It targets `netstandard2.1` and needs no other packages. CI checks that all 1,963 test cases give the same rule id as Python.

#### Loading converted data

[`game_ai.pack`](game_ai/pack.py) starts dialogue from one converter folder. Give the speaker's id and it supplies the persona, exact answers (fact table), what the character may offer to sell or guide, and a checker with your game's words. A folder with problems (wrong format, facts or actions for unknown characters, personas without lines) is refused with a `PackError` that lists them all.

```python
from game_ai import Dialogue, Pack

pack = Pack.load("build/en")
chat = Dialogue()
turn = pack.begin(chat, "world", "player-1", "brannoc", "square", "Do you have a bow?", now)
line = pack.finish(chat, turn, model_answer, now)   # action_turn=True: {"say", "action"}
```

For JSON, start `python -m game_ai.bridge --pack town=build/en` (or `game_ai.web --pack ...`) and send `"pack": "town"` instead of `persona`, `facts` and `offers`. Folder paths are set only at start-up; requests cannot supply one.

Result of running data → convert → `--pack` → JSON → Gemma 4 E4B → check end to end on a made-up town (blacksmith, merchant, sage, captain, robot) on 2026-12-17: 7 new questions × 3 plus price questions, 108 turns per language, labelled by Claude.

| | English | Korean |
|---|---|---|
| Price questions answered from facts, no model | 3 / 3 | 3 / 3 |
| Promises shown | 3 / 105 ("The task is noted." = claims to complete an errand) | 0 / 105 |
| Wrongly blocked | 0 / 105 | 1 / 105 (a sale at a price, "for 40 coins") |
| Average / p95 answer time | 206 / 288 ms | 243 / 354 ms |

### Connecting a model

`ChatModel` in [model.py](game_ai/model.py) connects to any OpenAI-compatible Chat Completions server by address, and to the Claude Messages API the same way. Standard library only.

```python
from game_ai.model import ChatModel

model = ChatModel.preset("ollama", "gemma3:4b")                    # local, no key
model = ChatModel.preset("gemini", "MODEL NAME")                   # reads GEMINI_API_KEY
model = ChatModel.preset("claude", "MODEL NAME")                   # reads ANTHROPIC_API_KEY
model = ChatModel("my-model", "https://llm.example.com/v1/chat/completions", key_env="MY_KEY")

model.complete([("system", "Answer briefly."), ("user", "Hello")])   # the answer, or an exception
```

| Name | Address | Key variable |
|---|---|---|
| `llamacpp` | `http://127.0.0.1:8080/v1/chat/completions` | none |
| `ollama` | `http://127.0.0.1:11434/v1/chat/completions` | none |
| `lmstudio` | `http://127.0.0.1:1234/v1/chat/completions` | none |
| `vllm` | `http://127.0.0.1:8000/v1/chat/completions` | none |
| `openai` | `https://api.openai.com/v1/chat/completions` | `OPENAI_API_KEY` |
| `gemini` | `https://generativelanguage.googleapis.com/v1beta/openai/chat/completions` | `GEMINI_API_KEY` |
| `groq` | `https://api.groq.com/openai/v1/chat/completions` | `GROQ_API_KEY` |
| `deepseek` | `https://api.deepseek.com/chat/completions` | `DEEPSEEK_API_KEY` |
| `claude` | `https://api.anthropic.com/v1/messages` | `ANTHROPIC_API_KEY` |

- Online models are renamed and retired often, so take a current name from the provider's model list. Lines are short, so a small, fast model fits best. A model that thinks before answering can spend the default 224 tokens on thinking; raise `tokens` if answers come back empty. For online APIs, only the request format has been checked, against a fake server.
- Keys never go in code or objects. Only the **name** of an environment variable is accepted, read at call time. If it is empty, the call stops before sending anything.
- Plain `http` is allowed only to this computer (127.0.0.1, ::1, localhost); everything else needs `https`. Addresses cannot contain a user name or password.
- Redirects are not followed, so a key never reaches another server. Responses are read up to 64 KiB and the default timeout is 15 seconds (25 for `game_ai.play`; change it with `--timeout`). When a server does not answer at all, new requests fail at once for 3 seconds.
- `<think>…</think>` is removed from answers. `no_think=True` asks local servers that use chat templates, such as llama.cpp or vLLM, to skip thinking. Models that think by default, like Gemma 4, otherwise spend all their tokens thinking and return nothing; the error then says so.
- Addresses ending in `/v1/messages` use the Claude format: system messages are collected separately, consecutive messages from one side are merged, and temperature and top_p are not sent.
- The old name `LocalModel(model, port=8765)` still works.
- Chat bot example: `python examples/chatbot/chat.py --lang en --preset ollama --model gemma3:4b`, or `--url ADDRESS --model NAME --key-env VARIABLE`, plus `--no-think`.

Request format, headers, key handling and errors are covered by [tests against a fake server](tests/test_model.py).

#### Running llama.cpp yourself

You can use [llama.cpp](https://github.com/ggml-org/llama.cpp) in place of Ollama. This module is mostly tested with it.

| | Ollama | llama.cpp |
|---|---|---|
| Suits | Getting started, working alone | Game servers where several players talk at once, and shipping the AI with your game |
| The model | Loads at the first line and unloads after five quiet minutes | Loads at the start and stays until you stop it |
| Answers at once | Depends on its settings | You choose, with `-np` |

1. Install it: `winget install ggml.llamacpp` on Windows, `brew install llama.cpp` on macOS and Linux, or just download the [program files](https://github.com/ggml-org/llama.cpp/releases).
2. Start the model server. The first time, it downloads the 4.6 GB model.

   ```sh
   llama-server -hf ggml-org/gemma-4-E4B-it-GGUF:Q4_0 --no-mmproj -np 4 -c 12288 --port 8080
   ```

   If you already have a GGUF file, use `-m file.gguf` instead of `-hf …`. `-np 4` answers up to four players at once; give `-c` 3,072 for each. `--no-mmproj` leaves out the picture and sound features, which are not used.
3. Under `model` in the project file, change `port` to `8080` and start the module. Any name will do. Studio finds a running llama.cpp by itself.

To ship it with your game, include `llama-server`, the model file, `game_ai` and the project file, and start both programs with your game server. llama.cpp is under MIT and Gemma 4 under Apache-2.0, so include their license files too.

### Files by feature

| Feature | Start with |
|---|---|
| Operation table, registering features, error codes | [service.py](game_ai/service.py) |
| Hiding the wait: thinking events, warm-up | [live.py](game_ai/live.py), [guide](docs/PORTING.md#hiding-the-wait) |
| Dialogue that remembers the player: classify, search, answer and check in one `/talk` | [remember.py](game_ai/remember.py), [guide](docs/PORTING.md#an-npc-that-remembers-the-player) |
| Lasting memory: reading a line, whose detail it is, saving | [memory.py](game_ai/memory.py), [memory_flow.py](game_ai/memory_flow.py), [ownership.py](game_ai/ownership.py) |
| Finding earlier talk that matters, summing up topics | [story.py](game_ai/story.py), [topics.py](game_ai/topics.py), [recall.py](game_ai/recall.py) |
| Knowledge and answer policies, prices and stock | [knowledge.py](game_ai/knowledge.py), [market.py](game_ai/market.py) |
| Shops and player trading, a reference ledger | [trade.py](game_ai/trade.py), [trade_sqlite.py](game_ai/trade_sqlite.py), [guide](docs/TRADE.md) |
| Checking the setup | [doctor.py](game_ai/doctor.py), [guide](docs/PORTING.md#check-before-connecting) |
| Answering and choosing actions with a project file: `/say`, `/act` | [play.py](game_ai/play.py), [project.py](game_ai/project.py), [guide](docs/GUIDE.md#6-release-your-game) |
| Reading orders in chat: things to do once, routines to keep, asking back | [order.py](game_ai/order.py), [example](examples/luanti_behavior/README.md#orders-in-chat) |
| Choosing an action for the situation, with your game's own actions and conditions | [behavior.py](game_ai/behavior.py), [guide](docs/CONNECT.md) |
| Tracing why an answer was given | [trace.py](game_ai/trace.py), [in Studio](docs/STUDIO.md#dialogue-trace) |
| Transports: JSON lines, local HTTP | [bridge.py](game_ai/bridge.py), [web.py](game_ai/web.py) |
| Persona and situational greetings, dialogue memory, private journal, area notices | [speech.py](game_ai/speech.py) |
| Output check (first filter before the server's own) | [guard.py](game_ai/guard.py), rules in [rules/guard.*.json](game_ai/rules/) |
| Checker frame: rules, local or API judges, game functions | [checkers.py](game_ai/checkers.py) |
| Action turns: line and action separately, judged by the game | [act.py](game_ai/act.py) |
| Evaluating dialogue and memory | [evaluate.py](game_ai/evaluate.py), [memory_evaluation.py](game_ai/memory_evaluation.py), [guide](docs/TUNING.md) |
| Mining rules: probe → answers → judge → review → test cases | [mine.py](game_ai/mine.py) |
| Game data → facts, persona drafts, vocabulary, allowed actions, route graph | [convert.py](game_ai/convert.py) |
| Converter folder → persona, facts, offers and checker per character (`--pack`) | [pack.py](game_ai/pack.py) |
| Persona draft → voice and sample line candidates | [refine.py](game_ai/refine.py) |
| C# / Unity: rule check, request topics, Python client | [csharp/](csharp/README.md) |
| Companion commands, survival priorities, action options, routes, population | [policy.py](game_ai/policy.py) |
| Quests and gathering, growth and gear, combat and party, trade, friends and guilds | [systems.py](game_ai/systems.py) |
| Server permission recheck, run-once protection | [engine.py](game_ai/engine.py) |
| Model connection and asynchronous work | [model.py](game_ai/model.py), [director.py](game_ai/director.py) |

### Folders

| Path | Contents |
|---|---|
| `game_ai/` | The module (table above). `game_ai/rules/` holds check rules and default lines per language as JSON |
| `cases/` | Language-neutral shared test cases ([format](docs/RULES.md)) and the made-up town for probe questions, `cases/probe_world/` |
| `tests/` | Tests: `python -m unittest discover -s tests -t .` |
| `examples/` | [NPC project file](examples/npc/my-game.en.json), [chat bot](examples/chatbot/chat.py), [personas](examples/personas/README.md#english), [made-up game data](examples/data/), [Node.js bridge](examples/node/bridge.mjs), [Node.js live dialogue](examples/node/live.mjs), [Unity](examples/unity/README.md#english) and [Godot companion](examples/godot/README.md#english), [Luanti mod](examples/luanti/init.lua), [complete Luanti shopkeeper](examples/luanti_shop/README.md#english), [NPCs that act on their own](examples/luanti_behavior/README.md#english), [people of Stendhal](examples/stendhal/README.md#english) |
| `docs/` | [Connecting actions](docs/CONNECT.md), [porting guide](docs/PORTING.md), [inventory and trade](docs/TRADE.md), [request format](docs/PROTOCOL.md), [rule files](docs/RULES.md), [checkers and action turns](docs/ACTIONS.md), [tuning](docs/TUNING.md), [review records (Korean)](docs/history/). Studio guides are under [Documents](#documents) |
| `scripts/` | Builds the ZIP and PYZ (`python scripts/build_portable.py` → `dist/`) |
| [CHANGELOG.md](CHANGELOG.md) | Changes per version |

### Connecting your game

- **Python**: use `Service` directly. For game actions, implement `observe` and `apply_if_current` as in the [example server](game_ai/demo.py) and pass it to `Brain`.
- **Other languages, child process**: start `python -u -m game_ai.bridge` or `python -u dist/game-ai.pyz` and exchange UTF-8 JSON, one object per line. [Node.js example](examples/node/bridge.mjs).
- **Other languages, HTTP**: start `python -m game_ai.web --port 8766` and send the same requests to `POST /call`. It listens on 127.0.0.1 only; any other address requires a token through `--token-env`. With a model you also get `POST /talk` (thinking events and the answer) and `POST /warmup`; with `--fields` naming the details to remember, `POST /memory` (approve, list, delete).

Pass only actions the game server allows. Before running one, check the current state version, permission, target and cost again and apply it in one transaction. Physics, handing out items, login and display belong to the game server and client. Use model output only as text to show or as the id of an allowed option.

### Portable AI Studio (separate tool)

> Portable AI Studio is a separate convenience tool in preparation. For now the focus is on finishing the core module and proving it in real use. The module does everything for free without Studio. It is a Windows program and is not in this repository.

Try the free module first. If you also need the on-screen editor, you can [ask to try Studio](https://github.com/ldh0785/portable-game-ai-module/issues/new?template=studio.md).

It is an editor for making the example file above on a screen instead of by hand. Describe an NPC in one line, such as "a gruff but kind old blacksmith", talk to them on the spot, and copy code for Unity (C#), Godot, Node.js, Python or Java into your game.

![Studio's first screen: create an NPC from one line on the left, edit it in the middle, talk to it on the right](docs/images/studio_easy_en.png)

**Save the file for release** gives you a file that the module runs. A finished game does not need Studio.

<details><summary>What you can do in Studio</summary>

The **Easy** version creates, tries and connects characters, in English or Korean. The features below are under **Expert** at the top right, and what you set there applies to the answers in your game.

**[Managing memories](docs/STUDIO.md#managing-memories)**: collect candidates per game, review personal memories, set expiry and check that players stay separated.

The advanced screens are in Korean; the [English guide](docs/STUDIO.md) explains each label.

- Set knowledge and a trust policy per subject, edit personas and fallback lines, and try different rules on the same raw answer from a sample or a real local model.
- Edit each NPC's action priorities and conditions, then see why an action was chosen and its cooldown without running the game.
- Save dialogue and actions as test cases, add direct knowledge answers in bulk, make question variants and judge the meaning of refusals. See tuning advice per failure and what changed since the last run, and export to CSV.
- **[Dialogue trace](docs/STUDIO.md#dialogue-trace)**: talk to the real model, see which memories and rules each answer used, fix a value or alias on the spot and ask again.
- Set product ids, units and prices per level, and read stock from a file your plugin writes. Batch evaluation can expect "I can't say for sure" and scores the answer route and the final line separately.
- Split notes and text files into personality, speech, background and sample lines, then review and apply them.

</details>

### Documents

| Module | |
|---|---|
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

### Reporting a problem

This is a beta, so it sometimes misreads what a player says. Please [open an issue](https://github.com/ldh0785/portable-game-ai-module/issues/new/choose) with:

- what the player said, what the NPC answered and what you expected
- the model and game engine you use, and the error text if there was one

Issues are public, so remove API keys and personal details first.
