# 다른 게임 서버에 AI 붙이기

[English](PORTING.md)

Python 3.10 이상 표준 라이브러리로 동작하는 [공통 모듈](../game_ai)입니다. 이동·대화·거래 등 다음 행동을 고르는 규칙과 서버에 연결하는 절차를 제공합니다. 게임이 보유한 캐릭터, 물리, UI, 보상, 던전 규칙은 게임 서버가 담당합니다.

NPC 대화만 붙일 거라면 [3분 만에 시작하기](../README.md#3분-만에-시작하기)가 가장 쉽습니다. 이 문서는 서버에서 직접 연결하거나 행동·거래까지 붙일 때 봅니다.

## 먼저 실행해 보기

저장소 루트에서 실행합니다. 모델이나 DB 서버가 없어도 됩니다.

```sh
python -m game_ai.demo
python -m unittest discover -s tests -t .
python -m game_ai.evaluate game_ai/sample.jsonl 0.7
```

[Orchard와 Station](../game_ai/demo.py)은 같은 Brain을 씁니다. 농장에서는 동료가 창고를 떠나 배 두 개를 따고 의뢰를 보고한 뒤 돌아옵니다. 정거장에서는 상인이 예산 10에서 가격 7의 필터를 한 개 사고 지출을 멈춥니다. 물건과 지도 이름은 예제에서만 정합니다.

### 다른 프로젝트로 옮기기

`python scripts/build_portable.py`를 실행하면 `dist/game-ai.zip`과 `dist/game-ai.pyz`가 생깁니다. Python 게임은 ZIP을 풀고 portable을 가져오세요. 다른 언어의 게임에서는 `python -u dist/game-ai.pyz`를 자식 프로세스로 실행해 JSON을 한 줄씩 교환합니다. 둘 다 Python 3.10 이상이 필요합니다. [Node.js 예제](../examples/node/bridge.mjs)는 저장소 루트에서 `node examples/node/bridge.mjs`로 실행합니다.

## 서버가 제공할 두 함수

1. `observe(world, actor)`는 서버가 읽은 Actor와 지금 가능한 Option 목록을 돌려줍니다. 월드와 캐릭터 ID를 분리합니다. 허용 여부, 비용, 예약자, 만료 시각, 소유자, 목표를 클라이언트 입력에서 그대로 가져오면 안 됩니다.
2. `apply_if_current(world, actor, revision, op)`는 서버의 잠금 또는 트랜잭션 안에서 상태 버전과 행동 권한을 다시 검사합니다. 대상, 거래 상대, 슬롯, 비용, 재사용 시간, 파티 상태까지 확인해 한 번만 실행하고 버전을 올립니다. 실패하면 변경 없이 False를 돌려줍니다. 월드 이탈, 재접속이나 ID 재사용 때도 예전 제안을 무효화하세요.

```python
from game_ai import Brain
from game_ai.demo import Station

host = Station()
brain = Brain(host, ttl=3, critical_hp=0.25, follow_distance=8)
offer = brain.plan("station", "trader", now=0)
assert brain.commit(offer, now=1)
assert not brain.commit(offer, now=1)  # 같은 거래를 재실행할 수 없음
```

시간은 초 단위입니다. 저장 메모의 시간은 서버의 Unix 초를 씁니다. 주기는 게임의 tick에 맞게 환산합니다. Option의 id는 그 제안 안에서 유일해야 합니다. 실제 인자와 Offer는 서버에 두고 모델에는 선택지만 보냅니다. HP는 0부터 1, 거리 단위는 게임이 정의합니다. 위험 회피와 회복, 동료의 검증된 소유자 명령, 주인과의 거리, 목표, 일반 점수 순으로 후보군을 좁힙니다. 회복 수단이 없을 때 위험한 일반 행동으로 되돌아가지 않습니다.

## 기능별 연결 지점

| 기능 영역 | 공통 구현 | 게임마다 공급하거나 실행할 부분 |
|---|---|---|
| runtime, planner | engine.Brain, Actor, Option, Director | 생성·제거, 세션 소유권, 버전과 실행자 |
| companion | owner, issuer, command, follow, assist, preferences | 소유권 DB, 동료 설정 UI, 소유자만 명령 허용 |
| player, persona | 목표·선호도 점수, Persona와 Cue | 가상 플레이어 이름·일과·성향, 행동 결과 반영 |
| population | population으로 지역별 남은 수용량 분배 | 접속자 수, 스폰 지점, 안전한 퇴장 시각 |
| navigation, travel, service | route, objectives와 이동 후보 | 허용된 단방향 경로, 이동 비용, 충돌·포탈과 실제 이동 |
| combat | encounter, 회복·후퇴·지원과 소환 후보 | 유효 대상, 사거리, 판정, 애니메이션, 스킬 실행 |
| build, inventory | build, loadout, 슬롯·예산 검사 | 직업 성장표, 장비 비교, 실제 강화·장착·소모 |
| quest, farm | Objective와 objectives로 선행·시작·진행·채집·완료 선택 | 의뢰 카운터와 보상 트랜잭션, 확정된 진행도 |
| party | party_stage로 역할별 배정, 예약·보상·raid 후보 | 개별 던전 단계, 입장, 퍼즐, 보상 소유권 |
| guild, friend | social의 시간대·초대·기여 한도와 길드 선택 | 관계 DB, 차단·동의, 모집 채널, 정산 |
| fm, market | market, merchant 전용 후보와 재고 목표 | 주문 만료, 시세 자료, 상점 개설과 실제 교환 |
| npc | Dialogue.greet, begin, finish, cancel, reset | 대화 대상 판별, 입력창·상점·기존 퀘스트 UI |
| llm | ChatModel(로컬 서버·외부 API·Claude), Workers, poll, split, 직접 사실 답과 검수 함수 | 어휘·별칭·검색 색인, 언어별 품질 규칙, 모델 운용 |
| journal, notice | remember, announce, news로 기억·개인 일지·지역 공지 | 공개 가능한 이벤트, TTL, 지역 및 수신 범위 |
| ops | Audit 순환 집계 | 운영 알림, 신고 검토 절차, 지표 내보내기 |

게임별 콘텐츠, 언어별 지식 색인과 관리 화면은 포함하지 않습니다. 먼저 읽기 전용 관찰 모드로 결과를 검증한 후 행동을 활성화하세요.

## 대화와 기억

```python
from game_ai import Dialogue, Persona, Cue

d = Dialogue()  # 지속할 때는 서버 전용 SQLite 경로를 전달
p = Persona("post", "짧고 정중한 배달원", ("받는 분 성함부터 확인하겠습니다.",),
            cues={"today": "오늘 배송은 잘 마치셨나요?"})
key = ("world-a", "user-17", p.id)
d.remember(key, "관심사", "우표", 100)
d.announce("world-a", "dock", "정기선 도착", 200)
opening = d.greet(*key[:2], p, 101, Cue(today="delivery-8"))
turn = d.begin(*key[:2], p, "dock", "배 시간", 102,
               opening=opening, facts={"배 시간": "오후 두 시입니다."})
assert d.finish(turn, None, 102) == "오후 두 시입니다."
d.reset(key)
d.close()
```

- 사물은 kind를 object로 지정하고 None이면 원래 동작으로 넘깁니다. 대화 가능 여부는 게임이 판정합니다. 여러 역할의 대사를 한 목록에 섞지 마세요.
- 일반 첫마디는 최근 문구를 피해 고릅니다. 상황 소재는 기본 네 번에 한 번, 같은 종류는 열두 번 간격입니다. 당일 완료와 성장의 첫 반응에는 예외가 있습니다. 당일/성장/진행 ID에는 해당 사건을 구분하는 문자열을 넣고, 오래된 완료 목록은 전달하지 않습니다. 인기도 기준은 기본 100과 -10입니다.
- 최근 문답은 기본 여섯 쌍, 1,800초 동안 메모리에 둡니다. 같은 상대 재방문 시 직전 답변을 다시 보여 줍니다. SQLite에는 서버가 remember로 넣은 요약만 최대 12개씩 보관합니다. 기본 유효기간은 30일이며 만료된 행은 조회에서 제외하고 다음 저장 때 정리합니다. 서버가 보낸 일지와 소문은 별도 메모리 큐에 있습니다. reset은 해당 대화와 요약을 지우며 원본 사건과 공지는 지우지 않습니다.
- facts는 서버가 확인한 질문과 답의 사전입니다. 자동 검색이 필요하면 호스트가 검색 결과를 먼저 검증한 뒤 넣으세요. 정확한 질문 일치 시 모델을 호출하지 않습니다. 다르게 물으면 관련된 사실을 모델에 보여 주므로, 한 문장에는 숫자의 뜻을 하나만 담으세요(값과 재고를 섞으면 모델이 뒤바꿔 말합니다). 그 외에는 출력 길이·제어문자·반복을 검사하고 finish의 allow로 게임 고유의 사실·금칙어도 검사하세요. 클라이언트의 표시 문법은 별도로 이스케이프합니다.
- 같은 대화의 나중 요청은 이전 결과를 무효화합니다. 창 닫기, 이동, 로그아웃 시 cancel을 호출하고 전송 직전 세션도 확인하세요. 상태는 한 어댑터 스레드에서 관리하고 잠재적으로 느린 DB 쓰기는 게임 tick 밖에서 처리합니다.

## 새 기능 붙이기와 게임 밖에서 쓰기

모든 기능은 [Service](../game_ai/service.py)의 이름 붙은 작업입니다. Python 호출, JSON 줄([bridge](../game_ai/bridge.py)), 로컬 HTTP([web](../game_ai/web.py))는 모두 `Service.call()`을 지나는 연결층이라, 기능을 하나 등록하면 세 방식에서 바로 쓸 수 있습니다.

```python
from game_ai import Service
from game_ai.policy import Option

svc = Service("ai.db")                     # 승인된 메모를 파일에 보관
svc.register("shop_hours", lambda s, r: my_shop.hours(r["shop"]))
svc.register_system("fishing", lambda actor, args: [Option("fish/" + args["spot"], "farm", args["spot"])])
svc.call({"op": "ops"})                    # 쓸 수 있는 작업과 plan 생성기 목록
```

- 처리 함수는 `(service, request)`를 받아 JSON으로 바꿀 수 있는 값을 돌려줍니다. 잘못된 값이면 `ValueError`나 `ServiceError("코드")`를 던지면 연결 방식과 상관없이 같은 오류 코드가 나갑니다.
- 챗봇·디스코드 봇·웹 상담처럼 게임이 없는 곳에서는 대화 작업만 씁니다. world는 서버나 채널, player는 사용자, speaker는 봇 이름입니다. [터미널 챗봇 예제](../examples/chatbot/chat.py)의 `input()`과 `print()`만 각 서비스의 메시지 처리로 바꾸면 됩니다.
- 모델 답은 기본 검사기([guard](../game_ai/guard.py))를 지납니다. 한국어·영어에서 "보상을 넣어 드렸어요", "I gave you the sword"처럼 할 수 없는 처리를 했다는 말을 막고, "감사드립니다", "알려 줄게", "I'll show you" 같은 말은 통과시킵니다. `make_guard("ko", ["부적"])`처럼 게임 고유 명사를 더하거나, `Dialogue(guard=...)`·`finish`의 `guard` 값으로 바꿀 수 있습니다.

## 기다리는 시간을 줄여 보이기

```sh
python -m game_ai.web --model-url http://127.0.0.1:8080/v1/chat/completions --model gemma --no-think
```

**생각 중 이벤트** — `POST /talk`에 `begin`과 같은 내용을 보내면 서버가 다음 순서로 이벤트를 보냅니다(SSE).

| 이벤트 | 게임이 할 일 |
|---|---|
| `thinking_start` | 고개를 끄덕이는 동작이나 `...` 말풍선을 켭니다 |
| `thinking_end` | 동작을 끕니다. 실패하거나 취소돼도 반드시 한 번 옵니다 |
| `done` | `answer`를 보여 줍니다. `status`와 허용된 `action`이 함께 옵니다 |
| `cancelled` | 플레이어가 새로 말해 이 답이 필요 없어졌습니다. 아무것도 표시하지 않습니다 |
| `error` | `code`를 보고 처리합니다 |

사실 표로 바로 답하는 질문은 생각 이벤트 없이 `done`만 옵니다. 모델이 응답하지 않으면 NPC의 대체 대사가 `done`으로 옵니다(`status`는 `model_error`). 연결을 끊으면 그 대화는 취소됩니다. 스트림을 읽지 못하는 엔진은 `"stream": false`를 넣어 답을 한 번에 받고, 생각 표시는 말을 건 순간 게임에서 켜세요.

**예열** — 플레이어가 NPC에게 다가오면 `POST /warmup`에 같은 내용(`text` 제외)을 보냅니다. 바로 응답하고 뒤에서 NPC 설정을 모델에 미리 읽힙니다. 로컬 Gemma 4 E4B에서 긴 설정(문장 200개)의 첫 대답이 0.92초에서 0.41초로 줄었습니다. 짧은 설정은 효과가 없어 자동으로 건너뜁니다.

| 응답 | 뜻 |
|---|---|
| `started` / `fresh` | 시작함 / 2분 안에 이미 함 |
| `short` | 설정이 짧아 효과가 없음 |
| `busy` | 답을 기다리는 플레이어가 있음. 잠시 뒤 다시 부르세요 |
| `remote` | 호출할 때마다 돈이 드는 외부 API라 하지 않음 |

기준 길이는 `Live(warm_min=...)`로 바꿀 수 있습니다. 아주 느린 PC라면 낮춰서 직접 재 보세요.

기억 검색처럼 모델을 여러 번 부르는 자체 대화 과정이 있으면 `Live(service, model, reply=내함수, prompts=예열할_문구_함수)`로 연결합니다. 이벤트 순서와 취소는 같습니다.

생성 중인 글자를 그대로 흘려보내는 기능은 넣지 않았습니다. 검사에서 막힐 대사가 먼저 화면에 뜨고, 답이 한 줄이라 앞당겨지는 시간도 0.16초뿐입니다.

연결 예제: [C#·Unity](../csharp/README.md), [Node.js](../examples/node/live.mjs), [Luanti](../examples/luanti/init.lua). 대화·기억 승인·거래 확인까지 들어간 완성 예제는 [Luanti 상점 주인](../examples/luanti_shop/README.md)입니다. 이미 있는 NPC의 대본은 그대로 두고 붙이는 예제는 [Stendhal](../examples/stendhal/README.md)입니다.

## 플레이어를 기억하는 NPC

기억할 항목 이름만 적어 주면 됩니다. 게임은 지금처럼 `/talk`만 부르고, 말 분류·지난 이야기 찾기·저장값 확인·말투 맞추기는 서버가 알아서 합니다.

```sh
python -m game_ai.web --db memory.sqlite --model-url http://127.0.0.1:8080/v1/chat/completions --model gemma --no-think --fields "고향,직업,반려동물 이름,별명"
```

Python에서는 `Live(memory_service("memory.sqlite"), model, fields=["고향", "직업"])`입니다. 별칭과 끝말까지 정한 설정 파일은 `--fields @memory-fields.json`으로 넘깁니다. Studio의 **기억 관리 → 대화 추적 → 항목 파일 내보내기**가 이 파일을 만듭니다. 언어마다 항목 이름을 다르게 쓰려면 요청에 `"fields": ["hometown", "job"]`을 넣습니다.

플레이어가 새 정보를 말하면 `done`에 `memory`가 함께 옵니다.

```json
{"answer": "춘천에서 왔군!", "status": "said", "memory": {"label": "고향", "value": "춘천", "saved": false, "token": "..."}}
```

| `--save` | 동작 |
|---|---|
| `ask` (기본) | 게임이 `POST /memory`로 승인해야 저장됩니다. 플레이어에게 "기억해 둘까?"를 묻거나 게임 규칙으로 승인하세요 |
| `talk` | NPC가 자기 말투로 "기억해 둬도 되겠수?"라고 묻고, 플레이어의 다음 말로 정합니다. 게임에 승인 버튼이나 명령어를 만들 필요가 없습니다 |
| `auto` | 바로 저장합니다. 가장 간단하지만 잘못 알아들은 말도 저장될 수 있습니다 |
| `off` | 새로 저장하지 않고, 이미 저장한 값만 씁니다 |

`talk`에서는 물어본 응답의 `done`에 `ask`(`label`, `value`)가 함께 옵니다. "응", "sure"처럼 승낙하면 저장하고 NPC가 기억하겠다고 답하며, 그 응답의 `memory.saved`가 `true`입니다. 거절하거나 3분 안에 답하지 않거나 딴말을 하면 저장하지 않습니다. 바뀌었다고만 하면 지금은 무엇인지 묻습니다. 새 정보와 질문을 한 줄에 함께 말하면 질문에 먼저 답하느라 묻지 않으며, 이때는 `ask`처럼 `token`으로 승인할 수 있습니다. 대답하는 턴은 모델을 한두 번 더 부를 수 있습니다.

바뀐 것은 알았지만 새 값을 확신하지 못하면 `memory.value`가 빈 문자열로 옵니다. 플레이어에게 새 값을 물어 `approve`에 `"value": "쇠북 악단"`처럼 함께 보내세요. 값 없이 승인하면 `rejected`로 거절되니, 옛값을 지우려면 `forget`을 쓰세요. 값은 말한 그대로 저장하므로 "연두 지역"에서 "지역"을 떼려면 설정 파일의 `suffixes`에 적습니다. 그때까지 NPC는 옛값 대신 모른다고 답합니다. 승인 전에는 새 값도 쓰지 않으므로, 승인 창은 말한 직후에 띄우는 편이 자연스럽습니다.

`POST /memory`에는 `world`, `player`, `speaker`와 `op`를 보냅니다: `list`(저장값과 승인 대기), `approve`·`reject`(`token`), `forget`(`label`), `reset`(전부 삭제). 플레이어가 자기 기억을 보고 지울 수 있게 연결해 두세요. 저장한 값은 `--keep-days`(기본 30일) 뒤에 사라집니다.

기억은 플레이어와 NPC의 짝마다 따로입니다. 플레이어가 말한 값은 플레이어의 주장일 뿐이니 보상이나 권한 판단에 쓰지 마세요. `pack`·`actions`·`offers`가 있는 요청은 아직 기억 없이 처리됩니다.

여러 명이 동시에 말한다면 모델 서버의 동시 처리 칸을 늘리세요. llama-server는 `-np 4 -c 12288`(한 칸에 3,072토큰)입니다. Gemma 4 E4B와 8GB 그래픽 카드에서 네 명이 동시에 말할 때 평균 2.3초가 1.7초로 줄었고, 그래픽 메모리는 약 180MiB 더 썼습니다. 성격 설정이 길면 `-c`도 함께 늘리세요. 동시에 처리하면 같은 말에도 모델 판단이 가끔 달라집니다.

플레이어가 새 정보를 말하면 NPC는 "모른다"고 하지 않고 자기 말투로 받아 줍니다. 말투를 입히지 못한 드문 경우에는 플레이어가 말한 값을 그대로 되뇌고 `status`가 `memory_heard`가 됩니다.

확실하지 않으면 NPC가 자기 말투로 한 번 되묻습니다. "딸 이름은 봄이야"처럼 "봄"인지 "봄이"인지 가릴 수 없는 이름은 "봄이"로 저장해 두고 어느 쪽인지 묻고, 무엇을 묻는지 모르겠는 본인 질문은 무슨 뜻인지 묻습니다. 되물은 응답에는 `ask`(`label`, `options`)가 함께 오며, 플레이어의 다음 말(3분 안)을 그 답으로 읽습니다. 연달아 두 번 묻지는 않습니다. 되묻는 말은 `voice`와 `lines`에 적은 성격·직업·말버릇을 따라가므로, 말끝뿐 아니라 그 인물다운 대사를 두세 개 적어 두면 더 뚜렷해집니다. 이름 확인은 "딸 이름"처럼 "이름"으로 끝나는 항목에만 합니다.

`/talk`의 `facts`는 질문과 답의 짝입니다. 플레이어의 질문과 낱말이 겹치면 바로 찾고, 하나도 겹치지 않으면("어디에 누우면 돼?" ↔ "잠은 …에서 잡니다") 모델에게 몇 번째 사실이 맞는지 번호만 고르게 합니다. 모델이 사실을 새로 지어내 넣지는 못합니다. 이때만 모델을 한 번 더 불러 약 0.4~0.9초가 늘고(질문처럼 들리는 잡담도 포함), 기억을 켠 `/talk`에서 사실이 60개 이하일 때만 합니다. 사실이 더 많으면 그 장소나 NPC에 맞는 것만 골라 보내세요.

항목 이름은 플레이어가 실제로 쓰는 말로 짓는 편이 잘 맞습니다. 처음 보는 항목 10종으로 잰 결과 기억 질문의 약 97%를 맞혔습니다. "저를 초대하시려면 어느 단체로 공문을 보내셔야 할까요?"처럼 장면으로 돌려 묻는 어려운 질문만 모으면 약 85%이고, 나머지는 모른다고 하거나 되묻거나 드물게 다른 항목을 답합니다. 중요한 값은 `/memory`의 `list`를 화면에 보여 주는 편이 확실합니다.

### 붙이기 전 점검

서버를 켤 때 쓸 명령에서 `web`만 `doctor`로 바꿔 먼저 실행하세요.

```sh
python -m game_ai.doctor --db memory.sqlite --model-url http://127.0.0.1:8080/v1/chat/completions --model gemma --no-think --fields "고향,직업" --players 4
```

Python, 포트, 기억 파일, 모델 연결과 속도, 한국어 답, 기억 읽기, 긴 지시문, 동시 대화를 확인하고 문제마다 고치는 법을 알려 줍니다. 모델을 예순 번쯤 짧게 부르므로 유료 API라면 그만큼 요금이 듭니다. 문제가 있으면 종료 코드가 1입니다. `--json`은 한 줄에 하나씩 JSON으로 냅니다.

### 어떤 모델이 맞나

같은 한·영 대화 240턴을 모델만 바꿔 1회씩 돌린 결과입니다(2026-12-23, 저장 `auto`, llama.cpp Q4, 8GB 그래픽 카드, 동시 4명). 규칙을 고칠 때 본 자료라 새 대화에서는 조금 낮을 수 있습니다.

| 모델 | 기억 질문 한국어 / 영어 | 새 정보 저장 한국어 / 영어 | 잘못 저장 | 답 시간 보통 / 느릴 때(p95) | 권장 |
|---|---|---|---|---|---|
| Gemma 4 E4B | 49/50 · 46/51 | 16/16 · 14/15 | 2 | 1.7초 / 3.0초 | 기본으로 권장 |
| Qwen3.5-4B | 41/50 · 46/51 | 15/16 · 13/15 | 2 | 2.4초 / 4.3초 | 쓸 수 있음. 한국어 기억과 남의 비유 구분이 약함 |
| Phi-4-mini | 22/50 · 29/51 | 5/16 · 8/15 | 2 | 0.9초 / 1.6초 | 지원 대상 아님. 기억의 절반 이상을 놓침 |

다른 모델은 위의 `doctor`로 먼저 확인하세요. 한·영 시험 문장 18개를 읽혀 보고, 기억에 맞지 않는 모델이면 `기억 읽기`가 `주의`로 나옵니다. 크기가 비슷해도(셋 다 약 40억급) 차이가 크니 크기만 보고 고르지 마세요.

### 왜 그렇게 답했는지 보기

개발하는 동안만 서버에 `--trace`를 붙이고 `/talk` 요청에 `"trace": true`를 넣으면 `done`에 `trace`가 옵니다. `why`는 무엇을 근거로 답했고 무엇을 고치면 되는지 알려 주는 문장이고, `source`는 근거의 종류, `steps`는 모델 원답부터 표시한 대사까지의 변화입니다. 플레이어가 한 말과 저장된 값이 들어 있으니 운영 서버에서는 켜지 마세요. 게임 없이 확인하려면 [Studio의 대화 추적](STUDIO_KO.md#대화-추적)을 씁니다.

## 모델 선택과 다른 언어의 서버

[Director](../game_ai/director.py)에 Brain과 Dialogue를 넘깁니다. 모델이 없으면 규칙 선택과 준비 대사를 씁니다. 모델을 쓰려면 `game_ai.model.ChatModel.preset("ollama", "모델 이름")`처럼 만든 객체를 전달합니다. 프리셋은 llamacpp, ollama, lmstudio, vllm, openai, gemini, groq, deepseek, claude이고, 다른 OpenAI 호환 주소는 `ChatModel("이름", "https://.../v1/chat/completions", key_env="키 변수 이름")`로 붙입니다. 키는 환경 변수에서 호출할 때 읽습니다. 예전 `LocalModel("이름", port=8765)`도 그대로 됩니다. 모델 서버의 실행과 비용은 호스트 담당입니다. decisions=True를 지정해야 선택 모델도 호출합니다. 대화와 판단은 각각 별도 작업자를 사용합니다. 기본 판단 간격은 5초입니다.

begin_action과 begin_reply가 반환한 작업을 저장하고 다음 tick에서 finish_action 또는 finish_reply를 호출합니다. 행동 결과 None은 대기, False는 폐기입니다. 대화 결과는 (완료 여부, 표시할 문장)이며 완료된 None은 화면에 보내지 않습니다. 대기 시간이 지나면 결과를 무시합니다. 종료할 때 Director.close와 Dialogue.close를 각각 호출합니다. 모델 통신 중인 스레드는 HTTP 시간 제한까지 살아 있을 수 있습니다.

Python을 직접 넣기 어려운 서버는 [JSON 줄 단위 연동](PROTOCOL.md)을 사용하세요. 처음에는 결정을 기록만 하고, 지도 한 곳에서 수량 중복·오래된 응답·세션 취소를 점검한 뒤 실행 권한을 엽니다. [검증된 범위와 조정 기록](TUNING_KO.md)도 함께 확인하세요.
