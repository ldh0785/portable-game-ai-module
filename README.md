# Portable Game AI

**한국어 · [English](README.en.md)** · 현재 버전 **v0.12.0 (베타)** · [변경 기록](CHANGELOG.md)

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

**[시작하기](#3분-만에-시작하기) · [모델 연결](#모델-연결) · [기억](#기억하는-npc-붙이기) · [행동](#행동과-채팅-지시) · [게임 예제](#게임-예제) · [구조](#구조) · [더 깊이 쓰기](#더-깊이-쓰기) · [문서](#문서)**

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
- `/say`는 같은 컴퓨터에서만 받습니다. 다른 컴퓨터에서 부르려면 [기억하는 NPC 붙이기](#기억하는-npc-붙이기)을 쓰세요.

</details>

## 모델 연결

프로젝트 파일의 `model`에 이름과 포트를 적으면 됩니다. **Gemma 4 E4B**를 권장하고 Qwen3.5-4B도 쓸 수 있습니다. Phi-4-mini는 기억을 자주 놓쳐 권하지 않습니다([모델 비교](docs/PORTING_KO.md#어떤-모델이-맞나)).

| 모델을 켜는 곳 | 알맞은 때 | 연결 |
|---|---|---|
| Ollama | 처음 시작할 때, 혼자 만들 때 | 포트 `11434` |
| LM Studio | 화면에서 모델을 고르고 싶을 때 | 포트 `1234` |
| llama.cpp | 여러 명이 동시에 말하는 서버, 게임과 함께 배포할 때 | 포트 `8080`, [켜는 법](#llamacpp로-직접-켜기) |
| 온라인 API | 로컬 모델을 켤 수 없을 때 | `/say`는 로컬 모델만 씁니다. [`/talk`이나 코드에서 연결](docs/DEVELOPER_KO.md#모델-연결) |

### llama.cpp로 직접 켜기

Ollama 대신 [llama.cpp](https://github.com/ggml-org/llama.cpp)를 써도 됩니다. 이 모듈도 주로 llama.cpp로 시험합니다.

Ollama는 5분 동안 대화가 없으면 모델을 내리지만, llama.cpp는 끌 때까지 그대로 둡니다. 동시에 대답할 인원도 직접 정할 수 있습니다.

1. 설치합니다. Windows는 `winget install ggml.llamacpp`, macOS와 Linux는 `brew install llama.cpp`입니다. [실행 파일](https://github.com/ggml-org/llama.cpp/releases)만 받아도 됩니다.
2. 모델 서버를 켭니다. 처음 한 번은 모델 4.6GB를 받습니다.

   ```sh
   llama-server -hf ggml-org/gemma-4-E4B-it-GGUF:Q4_0 --no-mmproj -np 4 -c 12288 --port 8080
   ```

   이미 받은 GGUF 파일이 있으면 `-hf …` 대신 `-m 파일.gguf`를 씁니다. `-np 4`는 네 명까지 동시에 대답한다는 뜻이고, `-c`는 한 명에 3,072씩 늘립니다. `--no-mmproj`는 쓰지 않는 그림·소리 기능을 뺍니다.
3. 프로젝트 파일의 `model`에서 `port`를 `8080`으로 바꾸고 모듈을 켭니다. 이름은 아무거나 적어도 됩니다. Studio는 켜져 있는 llama.cpp를 스스로 찾습니다.

게임과 함께 배포하려면 `llama-server`, 모델 파일, `game_ai`, 프로젝트 파일을 같이 넣고 게임 서버가 시작할 때 둘을 켭니다. llama.cpp는 MIT, Gemma 4는 Apache-2.0이므로 각각의 라이선스 파일도 함께 넣으세요.

## 기억하는 NPC 붙이기

플레이어가 말한 고향이나 직업을 기억하고, 게임이 준 사실로 답하며, 인물마다 다른 말투로 말하는 NPC입니다. 한국어와 영어를 지원합니다.

다른 컴퓨터에서 부르거나, 기억 저장을 게임이 직접 승인하고 싶을 때 쓰는 방법입니다. 간단히 쓰려면 위의 `/say`면 충분합니다.

1. [모델](#모델-연결)을 켭니다. 아래 명령은 llama.cpp를 8080 포트로 켰을 때의 예입니다.
2. 붙이기 전에 포트, 모델, 기억 읽기를 점검합니다. 문제가 있으면 고치는 법을 알려 줍니다.

   ```sh
   python -m game_ai.doctor --db memory.sqlite --model-url http://127.0.0.1:8080/v1/chat/completions --model gemma --no-think --fields "고향,직업"
   ```

3. 같은 명령에서 `doctor`를 `web`으로 바꿔 서버를 켭니다. 게임은 `POST /talk`으로 말을 보내고, 새로 들은 정보는 `POST /memory`로 승인합니다. `--save talk`를 붙이면 NPC가 자기 말투로 기억해도 될지 묻고 플레이어의 대답으로 정하므로, 승인 화면을 만들지 않아도 됩니다. 어느 쪽이든 승낙하기 전에는 저장하지 않습니다.
4. 답이 이상하면 서버에 `--trace`를 붙여 무엇을 보고 답했는지 확인합니다.

같은 말을 건네도 인물마다 다르게 반응합니다. 아래는 다른 게임인 [Stendhal](examples/stendhal/README.md)에 원래 있던 NPC 네 명에게 똑같이 말한 화면입니다. 게임의 원래 대사·거래·퀘스트는 그대로 두고, 대본에 없는 말만 AI가 답합니다.

![선술집 종업원, 노병, 심술궂은 노인, 신전의 수행자가 같은 말에 저마다 다르게 답하는 실제 게임 화면](docs/images/stendhal_personas_ko.gif)

기억 승인과 요청 형식은 [이식 가이드](docs/PORTING_KO.md#플레이어를-기억하는-npc)에 있습니다.

## 행동과 채팅 지시

말뿐 아니라 행동도 정할 수 있고, **채팅으로 일을 시킬 수도 있습니다.** "사과 좀 따 와"는 한 번만 하고, "앞으로 할 일 없으면 사과 따. 기억해 둬"라고 하면 틈날 때마다 합니다. 모듈은 게임이 허용한 일 가운데서만 고르고, 게임이 다시 확인한 뒤 움직입니다. 아래 칸은 그때 실제로 주고받은 기록입니다.

![호위병이 채팅 지시로 사과를 한 번 따 오고, 기억해 두라는 말에 계속 따서 상자에 넣다가 슬라임과 싸운 뒤 다시 따고, 충분하다는 말에 그만둘지 묻는 실제 게임 화면과 그때의 상황, 판단, 실행](docs/images/luanti_behavior_ko.gif)

플레이어의 말은 `/say`, 게임 상황은 `/act`로 보내며 서버는 하나만 켜면 됩니다. 행동과 조건은 게임에 맞게 직접 만들 수 있습니다(화면의 ★). 게임에서 만들 부분은 [게임에 행동 붙이기](docs/CONNECT_KO.md)에 순서대로 적었습니다.

모델이 말을 잘못 알아들을 때가 있으니 저장은 승인 방식(기본값)을 권합니다. 아이템, 값, 보상은 항상 게임 서버가 정하고 다시 확인하세요.

## 게임 예제

| 예제 | 볼 수 있는 것 |
|---|---|
| [Unity](examples/unity/README.md) · [Godot](examples/godot/README.md) | 바로 켜지는 작은 마을과 동료 NPC. 연결 코드가 들어 있습니다 |
| [Luanti 상점 주인](examples/luanti_shop/README.md) | 대화, 기억 승인, 게임이 확인하는 거래 |
| [Luanti에서 스스로 움직이는 NPC](examples/luanti_behavior/README.md) | 행동 규칙과 채팅 지시 |
| [Stendhal 마을 사람들](examples/stendhal/README.md) | 이미 있는 게임의 NPC에 대본을 그대로 두고 붙이기 |

게임 화면은 Apache-2.0이 아니며 각 게임의 조건을 따릅니다: [출처와 이용 조건](docs/images/CREDITS.md). 이 프로젝트는 두 게임과 제휴 관계가 없습니다.

## 구조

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

대화 한 턴과 행동 선택의 순서는 [개발자 참고](docs/DEVELOPER_KO.md#구조)에 그림으로 있습니다.

## 더 깊이 쓰기

| 하고 싶은 일 | 볼 곳 |
|---|---|
| Python이나 다른 언어에서 직접 부르기 | [코드에서 직접 쓰기](docs/DEVELOPER_KO.md#코드에서-직접-쓰기) · [연결하기](docs/DEVELOPER_KO.md#연결하기) |
| 실행 결과 보기, 성격별 말투 비교 | [실제 작동 예제](docs/DEVELOPER_KO.md#실제-작동-예제) · [성격별 대화](docs/DEVELOPER_KO.md#성격별-대화--실제-로컬-모델) |
| 엑셀이나 JSON 게임 자료를 한꺼번에 넣기 | [게임 자료 → 규칙](docs/DEVELOPER_KO.md#게임-자료--규칙) |
| 말 검사를 내 게임에 맞추기 | [검사기와 행동 분리](docs/DEVELOPER_KO.md#검사기와-행동-분리) · [규칙 발굴](docs/DEVELOPER_KO.md#규칙-발굴) |
| 소스 고치기 | [기능별 파일](docs/DEVELOPER_KO.md#기능별-파일) · [폴더](docs/DEVELOPER_KO.md#폴더) |

## Portable AI Studio (별도 편의 툴)

> Portable AI Studio는 별도 편의 툴로 준비 중이며, 현재는 코어 모듈의 완성도와 실사용 검증에 집중하고 있습니다. 모듈은 Studio 없이도 무료로 모두 쓸 수 있습니다. Windows 프로그램이며 이 저장소에는 들어 있지 않습니다.

먼저 무료 모듈을 써 보세요. 화면에서 만드는 편집기까지 필요하다면 [Studio 써 보기를 요청](https://github.com/ldh0785/portable-game-ai-module/issues/new?template=studio.md)할 수 있습니다.

위의 예시 파일을 손으로 고치는 대신 화면에서 만드는 편집기입니다. "무뚝뚝한 대장장이 할아버지"처럼 한 줄만 적으면 NPC가 만들어지고, 옆에서 바로 말을 걸어 보고, Unity(C#), Godot, Node.js, Python, Java용 코드를 복사해 게임에 붙입니다.

![Studio 첫 화면. 왼쪽에서 한 줄로 NPC를 만들고, 가운데서 고치고, 오른쪽에서 대화한다](docs/images/studio_easy_ko.png)

만든 NPC는 **출시용 파일 저장**으로 받아 모듈로 켭니다. 완성한 게임에는 Studio가 필요 없습니다.

## 문서

| 모듈 | |
|---|---|
| [개발자 참고](docs/DEVELOPER_KO.md) | 코드에서 부르기, 내부 구조, 기능별 파일, 고급 기능 |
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
