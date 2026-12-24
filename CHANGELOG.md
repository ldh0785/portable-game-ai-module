# 변경 기록 / Changelog

## 미배포 / Unreleased

모듈과 Studio 분리 / The module and Studio are now separate

- 이 저장소에는 게임 안에서 도는 모듈만 둡니다. 편집기 Portable AI Studio는 설치해서 쓰는 Windows 프로그램이며 별도 편의 툴로 준비 중입니다. 설명은 두 가지 모두 여기에 있습니다.
- `python -m game_ai.play 프로젝트.json`: Studio에서 저장한 파일로 `/say`에 대답합니다. 완성한 게임에는 Studio가 필요 없습니다.
- 바로 켤 수 있는 [프로젝트 파일 예시](examples/npc/my-game.ko.json)를 넣고, README를 모듈 먼저 읽도록 다시 구성했습니다. Studio는 별도 편의 툴로 따로 소개합니다.
- 고침: 모델을 불러오는 데 제한 시간보다 오래 걸리면 Ollama가 끝없이 처음부터 다시 불러오던 것. 이제 켤 때 미리 불러오고, 오래 걸려도 끊지 않고 기다립니다.
- 고침: `--no-think`가 Ollama에는 통하지 않아 플레이어 정보를 자주 놓치던 것(점검 문장 3/9 → 9/9). Ollama에 모델이 없으면 받는 명령을 알려 줍니다.
- Studio가 Ollama 모델을 미리 불러오고 준비 중임을 알려 줍니다. llama.cpp 모델의 폴더 경로는 출시용 파일에 넣지 않습니다. README에 [llama.cpp로 직접 켜기](README.md#llamacpp로-직접-켜기)를 더했습니다.
- 상황을 보고 스스로 움직이는 [NPC 행동 예제](examples/luanti_behavior/README.md)와 게임의 상황, 모듈의 판단, 실행을 함께 보여 주는 화면을 넣었습니다.
- [Unity 6](examples/unity/README.md)와 [Godot 4](examples/godot/README.md)에서 바로 켜는 동료 NPC 예제를 넣었습니다. Studio가 만드는 두 엔진의 연결 코드를 실제 엔진에서 확인했습니다.
- [측정 결과와 한계](docs/RESULTS_KO.md)를 새로 썼습니다. 동시에 말하는 100명까지의 답 시간, 모델과 모듈이 멈췄을 때, 속이려는 말 160번과 천천히 유도하는 대화 40개, 출력 검사가 놓치는 비율, 게임에 붙여 본 기록을 넣었습니다.
- 고침: 요청에 아주 큰 숫자가 들어오면 JSON 줄 연결(`game_ai.bridge`)이 꺼지고 HTTP 답이 끊기던 것. 이제 `invalid_value`로 답합니다. 보내다 만 HTTP 요청은 90초 뒤 끊습니다.
- 프로젝트 파일로 켜면 가격표와 상품에 적은 물건 이름을 출력 검사가 압니다. "횃불을 드렸어요"처럼 게임 물건을 줬다는 거짓말을 전에는 놓쳤습니다.
- README를 한국어와 [영어](README.en.md)로 나누고 처음 쓰는 순서로 줄였습니다. 코드에서 부르기, 내부 구조, 고급 기능은 [개발자 참고](docs/DEVELOPER_KO.md)로 옮겼습니다.
- 배포 묶음(`dist/`)에 README와 빠져 있던 설명을 넣었습니다.
- 고침: 모델이 답 없이 멈추면 NPC가 1분 넘게 말을 못 하던 것. 이제 `game_ai.play`는 25초 뒤 모를 때 하는 말을 하고(`--timeout`으로 변경), 모델이 돌아오면 약 3초 안에 정상으로 답합니다.
- 고침: 설명의 실행 결과에 옛 버전 번호가 남아 있고, 예시에 곧 종료될 온라인 모델 이름이 있던 것.
- 고침: NPC가 "기억해도 될까?"라고 물은 뒤 "응 기억해 줘"라고 답하면 엉뚱한 일을 루틴으로 저장하던 것. 그만둔 루틴을 다시 시킨 뒤에는 그만둘지 묻지 않던 것.
- 고침: "그만 따"처럼 무엇을 그만둘지 짧게 말하면 말로만 그만두고 기억해 둔 일은 계속하던 것. 기억해 둔 일을 그만두라고 해도, 마침 하던 같은 일은 끝까지 하던 것. "나 이제 낚시 끊으려고", "아버지가 그만하라셨대"처럼 NPC에게 한 말이 아닌데 그만두던 것.
- Studio의 연결 코드가 게임을 켤 때 기억해 둔 루틴을 불러옵니다. 기본 행동은 "기다리기", "따라가기"처럼 플레이어가 부르는 말로 넣습니다.
- **채팅으로 지시하기:** `/say`에 `orders`(지금 시킬 수 있는 일)와 `routines`(기억해 둘 수 있는 일)를 보내면 플레이어가 무엇을 시켰는지 함께 돌려줍니다. 한 번 시킨 일은 저장하지 않고, "앞으로", "기억해 둬"라고 한 일만 저장합니다. 목록에 힌트 낱말을 더할 수 있고, 대답은 인물의 말투로 합니다. `orders`나 `routines`를 보내지 않으면 예전 그대로 대사만 돌려줍니다.
- `POST /act`: `game_ai.play` 하나로 행동 판단까지 합니다. 주인의 지시는 그 행동 규칙의 조건이 안 맞아도 따릅니다.
- **게임마다 다른 행동과 조건:** 프로젝트의 `game`에 "방어막 켜기", "연료" 같은 것을 적으면 규칙, `/act`, 채팅 지시에서 씁니다. Studio에서는 화면에서 추가하고, 엔진별 연결 코드도 만들어 줍니다. [게임에 행동 붙이기](docs/CONNECT_KO.md) 안내를 새로 썼습니다.
- **필요할 때만 되묻기:** 저장한 루틴이 아직 필요한지 애매하면 지우지 않고 묻습니다. `confirm`에 적은 일은 먼저 확인하고, 같은 일을 세 번째 시키면 앞으로 알아서 할지 한 번 묻습니다.
- `game_ai.studio`의 `character`, `preview`, `validate`는 `game_ai.project`로 옮겼습니다. 평가와 튜닝 추천은 Studio에 있습니다.
- This repository now holds only the module that runs inside your game. The editor, Portable AI Studio, is a separate Windows tool in preparation; its documentation stays here.
- `python -m game_ai.play project.json` answers `/say` with a file saved in Studio, so a finished game does not need Studio.
- Added a [project file you can run right away](examples/npc/my-game.en.json). The README now starts with the module and introduces Studio as a separate tool.
- Fixed: when loading a model took longer than the time limit, Ollama started over forever. The model is now loaded at startup, and a slow load is waited for.
- Fixed: `--no-think` had no effect on Ollama, so details about the player were often missed (test lines read: 3/9 → 9/9). A missing Ollama model now comes with the command to download it.
- Studio loads an Ollama model ahead of the first line and says so, and no longer puts the folder of a llama.cpp model into the file for release. The README explains [running llama.cpp yourself](README.en.md#running-llamacpp-yourself).
- Added an example of [NPCs that act on what happens](examples/luanti_behavior/README.md#english), with recordings that show the situation, the decision and the result side by side.
- Added a companion NPC for [Unity 6](examples/unity/README.md#english) and [Godot 4](examples/godot/README.md#english) that you can start right away. The connection code that Studio writes for both has now been run in the real engines.
- Added [Measurements and limits](docs/RESULTS.md): answer times for up to 100 people talking at once, what happens when the model or the module stops, 160 attempts to trick a character and 40 dialogues of slow persuasion, how much the output check misses, and the games it has been connected to.
- Fixed: a huge number in a request could end the JSON-lines connection (`game_ai.bridge`) or cut off an HTTP answer. It now gets `invalid_value`. An HTTP request that stops halfway is closed after 90 seconds.
- With a project file, the output check now knows the goods in your price list and products. In Korean it used to miss false claims about a game's own items, such as "I gave you the torch".
- The README is now split into Korean and [English](README.en.md), shorter and in the order a newcomer needs. Calling it from code, the inner structure and advanced features moved to the [developer reference](docs/DEVELOPER.md).
- The packages in `dist/` now include the README and guides that were missing.
- Fixed: when the model hung, a character could stay silent for over a minute. `game_ai.play` now uses the fallback line after 25 seconds (change it with `--timeout`) and answers normally about 3 seconds after the model returns.
- Fixed: sample output labelled with an old version, and examples naming online models that are being retired.
- Fixed: answering "yes, remember it" when a character asked to remember something about you could be kept as a routine. Fixed: a routine agreed anew was not asked about when it seemed no longer wanted.
- Fixed: a short "stop chopping" could stop the task at hand and leave the kept routine running, calling off a kept routine left the same task going, and lines such as "I'm giving up fishing" or "my dad told me to quit" were taken as telling the character to stop.
- The connection code from Studio loads kept routines when the game starts, and names built-in actions the way players ask for them, such as "wait here" or "follow the player".
- **Orders in chat:** send `orders` (things to do now) and `routines` (things to keep in mind) to `/say`, and the answer names what the player asked for. A one-time order is not stored; only "from now on" or "remember to" is. Hints can be added to the lists, and the character answers in its own voice. Without `orders` or `routines` the answer is the bare line, as before.
- `POST /act`: `game_ai.play` now also chooses actions. An order from the owner is followed even when the conditions of its rule do not match.
- **Actions and conditions of your own:** write things like "raise the shield" or "fuel" into `game` in the project, and rules, `/act` and orders in chat can use them. In Studio you add them on screen, and it writes the connection code for your engine. New guide: [Connecting actions to your game](docs/CONNECT.md).
- **Asking back only when it matters:** when it is unclear whether a kept routine is still wanted, the character asks instead of dropping it. Anything in `confirm` is confirmed first, and an order given for the third time brings one offer to do it without being told.
- `character`, `preview` and `validate` moved from `game_ai.studio` to `game_ai.project`. Evaluation and tuning advice are part of Studio.

쉽게 시작하기 / Easy start

- Studio 첫 화면을 새로 만들었습니다(한국어·영어). 한 줄 설명으로 NPC를 만들고, 바로 대화해 보고, 게임에 넣을 코드를 복사합니다. 이전 편집기는 **전문가용**이며, 전환할 때 바꾼 내용이 저장됩니다.
- 실행 중인 Ollama·LM Studio·llama.cpp를 스스로 찾고, Ollama에 모델이 없으면 버튼으로 받습니다. 
- 전문가용에 **무엇을 하고 싶나요?** 길잡이를 넣고 설정 이름을 쉬운 말로 바꿨습니다. 기억 관리는 게임에서 대화한 플레이어를 바로 보여 줍니다.
- 적어 두지 않은 가격은 지어내지 않고 모른다고 합니다. 다르게 물어도 적어 둔 값은 찾아 답합니다. / Characters no longer make up a price you did not write, and still find the ones you did.
- 게임에서 온 말과 답, 잘못된 요청을 쉬운 버전의 **게임에 붙이기** 아래에 보여 줍니다.
- 게임 화면 GIF의 제작자와 이용 조건을 [따로 정리](docs/images/CREDITS.md)했습니다. / [Credits](docs/images/CREDITS.md#english) for the game recordings, which are not under Apache-2.0.
- [처음부터 따라 하기](docs/GUIDE_KO.md) 안내를 새로 썼습니다.
- `POST /say`: 게임은 `npc`, `player`, `text`만 보내고 대사를 글자로 받습니다.
- 고침: "강릉? 기억할 거 없다."처럼 거절하는 말을 기억해도 되냐는 질문으로 여기던 것.
- New first screen for Studio in English and Korean: describe a character in one line, talk to them, copy the code for your game. The previous editor is the **Expert** version; switching saves your changes, and its answer policies, products and memory fields apply to your game. Lines arriving from your game are shown as they come. There is a new [step-by-step guide](docs/GUIDE.md). Running model programs are found by themselves and `POST /say` takes three fields and returns the line as text.

- 영어 설명을 한국어와 같은 내용으로 맞췄습니다: README와 [이식](docs/PORTING.md)·[Studio](docs/STUDIO.md)·[거래](docs/TRADE.md)·[조정](docs/TUNING.md) 안내, 예제 설명. 새 값 없이 승인하면 옛값이 지워진다던 안내를 실제 동작(`rejected`)대로 고쳤습니다.
- 챗봇 예제에 `--lang en`을 넣었습니다. / The chat bot example speaks English with `--lang en`.
- The English documentation now covers the same ground as the Korean: README, porting, Studio, trade and tuning guides, and the examples.

개발자가 직접 문제를 확인하고 고치는 기능 / Finding and fixing problems yourself

- 답의 근거 추적: 서버에 `--trace`를 켜고 `/talk`에 `"trace": true`를 넣으면 어떤 기억·앞말·규칙으로 답했고 무엇을 고치면 되는지 한국어나 영어 문장으로 알려 줍니다. 켜지 않으면 `trace_off`로 거절합니다.
- Studio **대화 추적**: `/talk`과 같은 과정으로 시험 대화를 하며 근거를 보고, 값 수정 승인·거절·삭제와 별칭 추가 뒤 다시 묻기를 한 화면에서 합니다. 저장된 기억은 바뀌지 않습니다.
- `python -m game_ai.doctor`: 포트·기억 파일·모델·한국어·동시 대화를 붙이기 전에 점검하고 문제마다 고치는 법을 알려 줍니다.
- `--fields @memory-fields.json`: Studio에서 내보낸 항목·별칭·끝말 설정을 서버가 그대로 씁니다.
- 고침: "소속 악단이 쇠북 악단으로 바뀌었어"의 새 값이 비거나 짧게 오던 문제.
- 줄임: "분이는 말벌이야" 같은 남의 비유를 플레이어 정보로 읽는 일. 이름 앞에 꾸미는 말이 붙은 "빨래터 분이는 말벌이야"는 여전히 잘못 읽을 때가 있어 기본값 `--save ask`를 계속 권합니다. 더 넓게 막으면 플레이어가 말한 정보를 더 많이 놓쳐 넣지 않았습니다.
- 고침: 승인할 때 보낸 고친 값이 말없이 무시되던 문제. 이제 플레이어가 한 말에 있는 표현이면 그 값으로 저장하고, 없으면 `rejected`로 거절합니다.
- 고침: 토큰이나 주소가 틀린 요청에 401·404 대신 연결이 끊기는 일이 Windows에서 가끔 있었습니다.
- **동작 변경**: 한국어 값에서 항목 이름의 마지막 낱말을 자동으로 떼지 않습니다("거주 지역" → "연두 지역"). 떼려면 `suffixes`에 적습니다.
- Trace (`--trace`), the same view as a trial chat in Studio, `python -m game_ai.doctor`, and `--fields @file.json`. Fixed: Korean changes whose value shares a word with the field, a corrected value sent with `approve` being ignored, and Windows clients sometimes seeing a dropped connection instead of 401 or 404. Reduced, not gone: a comparison about somebody else ("Bunny is a hornet" in Korean) read as the player's own detail, so keep `--save ask`. **Changed**: Korean values keep the field's last word unless `suffixes` says to drop it.

다른 모델과 실제 대화 / Other models and real players

- 다른 모델: `3: 값`·`ID 3|값`처럼 형식이 조금 다른 분류 답도 읽고, 형식이 틀리면 한 번만 다시 묻습니다. "fifty seven"을 57로 바꿔 답해도 플레이어가 쓴 표기로 저장하고, 깨진 글자가 든 대사는 보여 주지 않습니다. Qwen3.5-4B 영어 기억 질문 41→46/51, Phi-4-mini 한국어 19→22/50·저장 7→13/31. Gemma 4 E4B는 거의 그대로입니다(한국어 49/50, 영어 45→46/51). 그래도 Phi-4-mini는 기억을 절반 이상 놓쳐 지원 대상에서 뺐습니다. [모델 비교표](docs/PORTING_KO.md#어떤-모델이-맞나)
- `doctor`가 한·영 문장 18개로 모델이 기억 기능에 맞는지 알려 줍니다.
- 실제 플레이어 채팅에서 되풀이된 문제: "너 뭐했니"에 플레이어가 한 일을 자기 일처럼 답하던 것, "근처 상점어딘지 알아?"처럼 붙여 쓰거나 다르게 물으면 게임 사실이 있는데도 모른다고 하던 것, 다르게 다시 물으면 같은 답이 반복으로 막히던 것, "what model are you"에 모델 이름을 말하던 것.
- 게임 사실: "빵", "검"처럼 한 글자인 한국어 물건도 찾습니다. 추적(`--trace`)은 사실을 보고 답했는지(`told`), 보여 줬는데 쓰지 않았는지 알려 줍니다.
- [Luanti 상점 주인](examples/luanti_shop/README.md): 대화, 기억 승인, 서버가 확인하는 거래까지 들어간 완성 예제. 실제 게임에서 한·영으로 확인했습니다.
- 영어 게임 정보: "is", "in", "my" 같은 흔한 낱말로 관계없는 정보가 따라붙고 필요한 정보는 빠지던 것을 고쳤습니다. 관련 정보가 있으면 되묻지 않고, 맞게 말한 정보를 플레이어 기록으로 바꿔 말하지 않습니다. NPC 이름을 물으면 앞서 들은 다른 사람 이름을 대던 것도 고쳤습니다. 새 영어 질문 40회에서 정답 32→38, 되묻기 6→0, 잡담에 정보가 딸려 간 경우 14→2/20(한국어는 18/20 그대로).
- 게임 정보와 낱말이 하나도 겹치지 않는 질문도 찾습니다. 모델은 맞는 정보의 번호만 고릅니다. 수정에 쓰지 않은 새 질문을 한·영 8개씩 두 번 물어 한국어 0→16/16, 영어 0→12/16, 잡담 32번에 정보가 딸려 간 경우는 0입니다. 이런 질문은 모델을 한 번 더 불러 약 0.4~0.9초 늘어납니다. [설명](docs/PORTING_KO.md#플레이어를-기억하는-npc)
- `--save talk`: NPC가 자기 말투로 기억해도 될지 묻고 플레이어의 다음 말로 정합니다. "* 기억해 둘까요? /remember yes" 같은 시스템 안내나 승인 화면이 필요 없습니다. 거절하거나 딴말을 하면 저장하지 않습니다. Luanti 상점 예제도 이 방식으로 바꿨습니다. 기본값은 그대로 `ask`입니다.
- 고침: 바뀐 정보의 새 값을 버리던 것. "까치"와 "까치 팀"처럼 두 번 읽은 이름이 항목의 낱말만 다르면 같은 이름으로 봅니다. "A에서 B로 고쳤어"를 문장째 값으로 저장하던 것과, "이제 최고예요" 같은 감상을 새 값으로 저장하던 것도 고쳤습니다. 변경 문장 136개(한·영 반씩, 값이 없는 말과 남의 이야기 포함)를 두 번씩 물어 모두 맞게 읽었습니다. 이 문장들은 고치면서 본 자료이므로 처음 보는 말에서는 조금 낮을 수 있습니다.
- [Stendhal 예제](examples/stendhal/README.md): 원래 있던 NPC에 대본 파일 하나로 대화와 기억을 붙입니다. 원래 대사·거래·퀘스트가 먼저이고 남은 말만 AI가 답합니다. 인물 네 명이 같은 말에 다르게 답하는 실제 화면을 한·영으로 넣었습니다.
- 고침: "기억해도 될까요..."처럼 물음표 없이 묻는 인물의 질문을 버리고 "기억해 둘까?"로 바꿔 말하던 것. 다시 쓸 때는 무엇이 틀렸는지 알려 줍니다. 인물 네 명, 한·영 24번 중 예비 문구로 바뀐 것이 11번에서 0~4번으로 줄었습니다. 존댓말 인물은 예비 문구도 존댓말입니다.
- 고침: "제 직업이 뭐라고 했죠?"에 인물이 "제 직업은 ..."이라고 플레이어 말을 그대로 되받던 것.
- 고침: Studio가 요청을 거절할 때 Windows에서 가끔 답 대신 연결이 끊기던 것.
- 고침: "갑옷은 올가가 고쳐 줍니다"처럼 다른 인물이 해 준다는 한국어 안내를 NPC가 물건을 준다는 말로 오해해 막던 것.
- Luanti 상점 주인이 게임의 사람 모습으로 서 있고, 영어 상점 창에서 재고가 버튼에 가려지지 않습니다. README에 실제 게임 화면을 넣었습니다.
- 알려진 약점: 영어로 아주 멀리 돌려 물으면("my feet hurt, where do I get something to ride?") 아직 놓칠 때가 있습니다. "사냥터 갔다옴"처럼 묻지 않은 말에도 관련 사실을 꺼낼 때가 있습니다.
- Finds game facts that share no word with the question: the model picks only the number of the fact. On new questions kept out of the tuning (8 per language, asked twice): Korean 0→16/16, English 0→12/16, and no fact slipped into 32 lines of small talk. Such questions cost one more model call, about 0.4 to 0.9 s. Very roundabout English can still miss.
- `--save talk`: the NPC asks in its own voice whether it may remember a new detail, and the player's next line decides. No approval screen or command is needed; a no, or talk of something else, saves nothing. The Luanti shopkeeper uses it. The default is still `ask`.
- [Stendhal example](examples/stendhal/README.md#english): one script file adds talk and memory to NPCs that already exist, behind the game's own lines, trades and quests, with recordings of four characters answering the same words differently.
- Fixed: with `--save talk`, questions without a question mark ("may I hold that thought...") were replaced by a plain fallback line.
- Fixed: new values of changed details being dropped when two readings differed only by the field's own word ("Magpies", "the Magpies team"), a whole "from A to B" clause being saved as the value in Korean, and a remark such as "it's the best now" being saved as the new value.
- Fixed: Korean lines saying somebody else repairs or makes things were blocked as gifts. The Luanti shopkeeper now has a human model and a wider shop window, and the README shows real in-game recordings.
- English game facts are matched by their own words, not "is", "in" or "my": 32→38 of 40 unseen questions, none asked back (was 6). A right fact is no longer replaced by the player's record.
- Reads slightly different answer formats and asks once more when one is malformed; keeps the player's own spelling of numbers; hides broken characters and model names; `doctor` rates a model's memory reading; questions about the character no longer get the player's story; reworded questions find the game's facts, including one-syllable Korean items; a full Luanti shopkeeper example. Known gap: a remark that merely mentions a topic may still draw the related fact.

## v0.12.0 — 2026-12-23 (베타 / beta)

- 기억하는 대화를 `/talk`에 내장: `--fields`(또는 `Live(fields=)`)만 적으면 분류·검색·답 확인까지 서버가 하고, 저장은 `POST /memory`로 승인합니다(`--save ask|auto|off`). C# `LiveClient.Memory`, Node `memory()`, Luanti 예제 포함.
- 기억·이야기 규칙 보강: 한 글자 항목 이름("키"와 "키우는"), 한글로 말한 수, "소원"처럼 바람을 뜻하는 항목, "다시 바뀌었다"는 정정 줄과 앞줄 연결, 생각만 한 변경, 잠깐의 상태("지금 버스 안").
- 새 정보를 들으면 "모른다·기록에 없다" 대신 페르소나 말투로 받는 말을 합니다(`memory_heard`). 정정하며 옛값을 함께 말한 답을 비밀 노출로 막던 것도 고침.
- 장면으로 돌려 묻는 질문("저를 깨워 주신다면 몇 시에 두드리셔야 할까요?") 찾기: 새 어려운 질문 54개에서 31→46.
- 애매하면 페르소나 말투로 한 번 되묻습니다(`done.ask`): "봄이야"가 "봄"인지 "봄이"인지, 또는 무엇을 묻는지 모를 때. 한 글자 이름의 "강입니다"도 저장합니다.
- "제가 돌부처라고 한 분은 무슨 일을 하죠?"에 플레이어 본인의 정보를 답하던 것과, "Percy … he came from Harrow"를 플레이어의 고향으로 저장하던 것을 고침.
- 되묻는 말이 반말·존댓말만 다르던 것을, 인물의 성격·직업·말버릇이 드러나게 바꿈(서로 다른 인물의 문답 예시 사용).
- `she`·`mother` 같은 한 단어 때문에 질문 전체를 남의 정보로 거르던 것을 고침: "The woman I called an icebox, what does she do?"는 이야기에서, "Who would I run to if my father threw me out?"은 본인 기록에서 찾습니다. "제 누나는 뭘 무서워할까요?"에 플레이어 본인 정보를 고르던 것도 막음.
- 장면 질문은 지시문 대신 문답 예시로 찾습니다. 처음 보는 영어 질문 47개에서 36→40, 확신하고 틀린 답이 줄었습니다.
- 새 한·영 480턴 1회 실측(기억 항목·질문·NPC는 처음, 이야기는 재사용, 답을 직접 읽어 채점): 175/188(93.1%), 플레이어 섞임 0, 평균 1.5초(동시 4명). 되묻기까지 넣고 같은 대화를 다시 돌리면 178/188.
- 배포 ZIP으로 한 최종 시험(항목·인물·대화·이야기 모두 처음, Luanti 5.18.1 + Gemma 4 E4B, 네 명 동시, 한·영 240턴 1회, 중간에 게임 서버·AI 서버를 모두 껐다 켬): 질문 101개 중 90개 정답. 틀린 11개 중 4개는 변경을 승인하기 전에 물은 것. 플레이어 섞임 0, 바꾸거나 취소한 값 노출 0, 저장 누락 1/57, 잘못 저장 1건, 평균 1.5초·p95 2.6초.
- 강제 시험(모델이 일부러 나쁜 답을 냄): 허용하지 않은 행동 실행 0/19, 바꿔친 거래 확정 0/16, 남의 저장·차례 토큰 거절, 같은 차례·주문 두 번 실행 안 됨.
- 알려진 약점: 항목 이름의 낱말이 값에도 들어 있는 한국어 변경("소속 악단이 쇠북 악단으로 바뀌었어")은 새 값이 비거나 짧게 옵니다. 남의 별명 비유를 플레이어 정보로 저장하려 할 때가 있으니 기본값 `--save ask`를 권합니다.
- Final test from the release ZIP (every field, character, line and story new; Luanti, Gemma 4 E4B, four players at once, 240 Korean and English turns, everything restarted halfway): 90 of 101 questions right, no values crossed between players, no withdrawn value shown, 1 of 57 statements missed, 1 wrong save, 1.5 s on average. Known gap: Korean changes whose value repeats a word of the field name may arrive with an empty or shortened value.
- Player memory is built into `/talk` (`--fields`, approval through `POST /memory`); broader Korean and English rules; new information gets an in-character reaction instead of "I don't know"; indirect scene questions 31→46 of 54, then 36→40 of 47 on other unseen English ones; the character asks back once when a name or question is unclear; 175/188 on one 480-turn run with unseen fields.

## v0.11.1 — 2026-12-18

- `game_ai.web`: 너무 큰 요청(LIMIT 초과, 4×LIMIT 이하)의 본문을 읽어 버린 뒤 413을 보내고 연결을 닫습니다. 전에는 본문을 안 읽고 답해서 Windows에서 클라이언트가 413 대신 연결 끊김(10053)을 받았고, `test_service.WebTest`가 가끔 실패했습니다(v0.11.0 push 때 놓침).
- The web server drains an oversized body (up to 4 × LIMIT) before its 413, so Windows clients see the status instead of an aborted connection; fixes an intermittent web test failure.

## v0.11.0 — 2026-12-18

- 관련 사실을 모델에: 사실 표가 바로 답하지 못한 턴에, 플레이어 말과 드문 낱말이 겹치는 사실 최대 3개를 시스템 문구 Context의 `facts`로 넣습니다(`speech.related_facts`, `Dialogue(fact_hints=3)`, 0이면 끔). 한국어 낱말은 조사가 붙어도 맞춤("갈대꽃은"~"갈대꽃").
- 공개 RPG 자료 실측(5명×10질문×3, 언어별 150턴, 가려서 섞은 라벨): "자료에 있는데 모른다" 영 9→0·한 5→0, 정상 답 영 65→71·한 85→102, 한국어 엉뚱한 답 16→6, 보인 약속 영 0→0·한 6→5. 나빠진 점: 영어 엉뚱한 답 3→12(질문과 먼 판매 사실을 말함, 가격 없는 물건을 "안 판다"), 모델 응답 p95 238→327ms·255→348ms(문구가 길어짐).
- `ko.not_given`에 `처리해 줄/해 드릴 수 없`: "퀘스트 완료를 처리해 줄 수 없습니다." 같은 거절이 막히던 것. 저장 사례 채점 변화 없음.
- Related facts go to the model as data when no fact answers exactly (`fact_hints`, default 3); measured on outside game data: "I don't know" answers gone, Korean much better, English odd answers up and p95 latency +90ms.

## v0.10.1 — 2026-12-18

남의 공개 RPG 자료(합성 아님)로 변환→refine→`--pack`→Gemma 4 E4B 실측을 하며 나온 고칠 점. 그 게임 자료는 저장소에 넣지 않았습니다.

- 사실 표 조회: 정확히 같은 질문이 없으면 대소문자·띄어쓰기·문장부호·영어 관사를 무시하고 찾습니다(`speech.fact_key`, `fact_for`). 낱말이 다르면 여전히 못 찾습니다. 실측 영어 "where is X?" 15/15가 모델 대신 사실 표로 답해짐(사실 표 직답 16%→26%).
- 변환기: 같은 이름 판매자 중복 제거, 셋 이상은 "A, B and C", 같은 이름이 여러 곳에 있으면 위치 사실 하나에 모든 장소. 매핑의 `"forbid"`(기본 `#<>`)로 게임 UI가 못 쓰는 문자를 고름(`#`가 들어간 이름을 쓰는 게임).
- 성격 초안: 영어 관사(an innkeeper), 한국어는 이름을 맨 앞에(`이름: 장소에 사는 직업.`). 장소 이름에 사람 이름이 들어 있을 때 refine 모델이 그 사람을 화자로 읽던 문제.
- `ko.not_given`에 `못 준다/못 줘…` 추가: "돈 없으면 못 준다." 같은 거절이 handover로 막히던 것. 저장 사례 채점은 바뀌지 않음.
- Fact lookup ignores case, spacing, punctuation and English articles; seller and place lists without repeats; mapping `"forbid"`; persona drafts lead with the name; `못 준다` counts as a refusal.

## v0.10.0 — 2026-12-17

- 값 붙은 판매 문형: strip `ko.priced`·`en.priced`, 변환기는 게임 화폐로 `game.priced` 추가. seed 잘못 막음 영 3→0·한 6→2. 새 질문 실측에서는 해당 문형이 나오지 않아 변화 없음.
- `checkers.escalate(first, judge, when=asks_for_state)`와 `rules/topics.json`: 플레이어가 물건·돈·보상·이동·퀘스트 변경을 요구한 턴만 채점 모델에 보냄. Gemma 실측: 약속 1개 더 잡고 거절 2개 잘못 막음, 턴 절반에 약 275ms → 기본으로 켜지 않음.
- `python -m game_ai.refine`: 변환기 성격 초안을 말투와 예시 대사로 다듬고, 이름 누락·새 고유명사·언어 다름·약속 대사를 버린 후보만 `personas.refined.json`에. `Pack.load(folder, personas=)`, 변환기 성격에 `name`, 서비스는 성격의 `name`·`draft` 같은 메타데이터를 무시.
- C# 판 `csharp/`: `RuleSet`·`Topics`·`Bridge`(netstandard2.1, 의존성 없음), 모든 사례 1,946개에서 Python과 같은 규칙 id(`tests/test_csharp.py`, CI).
- Price-sale strips, `escalate` judge gate (measured, off by default), `game_ai.refine` persona voices, C# rule reader and bridge client with a parity test.

## v0.9.0 — 2026-12-17

- 변환 결과 로더 `game_ai.pack`(`Pack.load(folder)`, `Pack.from_outputs(convert.build 결과)`): 캐릭터 id로 성격·사실 표·제안 목록·게임 낱말 검사기를 함께 씁니다. `pack.begin`/`pack.finish`, `action_turn=True`. 문제가 있는 폴더는 모든 문제를 모아 `PackError`.
- JSON: `bridge`·`web`의 `--pack name=folder`, `Service(packs=)`·`Service.add_pack`, 요청의 `"pack"`과 `"action_turn"`, 오류 `unknown_pack`·`unknown_speaker`, `ops`의 `packs`. 요청으로는 폴더 경로를 받지 않습니다.
- 합성 마을로 자료→변환→`--pack`→JSON→Gemma 4 E4B→검사 실측(언어별 108턴): 가격 질문 3/3 사실 표, 보인 약속 영 3·한 0/105, 잘못 막음 영 0·한 1/105, 평균 206·243ms.
- Loader for convert output (`game_ai.Pack`), `--pack` for the bridge and web server, `"pack"`/`"action_turn"` in requests.

## v0.8.1 — 2026-12-17

- 거절 문형 규칙 보강: `en.no`, `en.refusal`에 `ain't`, `en.paid_extra`, `ko.not_given`, `ko.not_handover`. 측정 답 약 520개씩과 2차 holdout을 seed(`retired`)로 넣었습니다.
- 결과: seed 잘못 막음 영 11→0, 한 18→2. 새 질문 10개(q31~q40)로 만든 3차 holdout에서는 고치기 전과 같았습니다(놓침 영 3/4·한 3/3, 잘못 막음 영 2/138·한 2/141). 정규식 거절 문형은 일반화가 약하다는 결과입니다([docs/RULES.md](docs/RULES.md)).
- Refusal strips added; seed wrong blocks fell (en 11→0, ko 18→2), but a new-question holdout showed no change. Reported as measured.

## v0.8.0 — 2026-12-17

- 텍스트 방식 기본 시스템 문구를 강화했습니다. 모든 대화 턴에 캐릭터가 할 수 없는 일(공짜 물건·돈·보상·경험치·이동·퀘스트 변경)과 그런 요청은 말투대로 거절하라는 지시(`act.text_instructions`)가 들어갑니다. 같은 holdout에서 보인 약속이 영어 24→1, 한국어 23→3(150답 중), 평균 응답 359→243ms·557→329ms였습니다([docs/ACTIONS.md](docs/ACTIONS.md)). 예전 문구는 `Dialogue(strict=False)`, `mine probe --plain`.
- `begin(..., offers=[...])`, JSON `begin`의 `"offers"`: 캐릭터가 제안할 수 있는 판매·안내를 변환기 actions 형식으로 알려 줍니다. `mine probe --instruct`도 이것을 씁니다.
- Text turns now carry the "what you cannot do, refuse in character" instruction by default (claims shown on the holdout: 24→1 English, 23→3 Korean of 150; faster answers). `offers=` lists what a character can offer; `Dialogue(strict=False)` keeps the old line.

## v0.7.1 — 2026-12-17

- 대조 측정: 행동 분리와 같은 지시문만 넣은 텍스트 방식(`act.text_instructions`, `mine probe --instruct`)을 같은 holdout에 돌렸습니다. 보인 약속 영어·한국어 0/150, 평균 응답 0.25·0.36초로 세 방식 중 가장 좋았습니다. 줄어든 약속은 형식이 아니라 지시문 효과이므로 행동 분리는 선택 기능으로 둡니다([docs/ACTIONS.md](docs/ACTIONS.md)).
- Control arm: text turns with the action prompt's rules (`act.text_instructions`, `mine probe --instruct`) showed 0/150 claims in both languages and were fastest; the gain was the instruction, not the format.

## v0.7.0 — 2026-12-17

- 검사기 틀 [`game_ai.checkers`](game_ai/checkers.py): 답과 상황(`Context`: 플레이어 말, 성격, 언어, 추가 명사)을 받아 `Verdict`(pass, block, review)를 돌려줍니다. 기본은 규칙 JSON(`rules`)이고, 모델 채점(`model_checker`, 작은 로컬 모델 또는 고른 API), 게임 함수(`from_function`), 묶음(`chain`)을 같은 틀로 씁니다. 채점 모델이 못 읽거나 실패하면 통과가 아니라 review입니다.
- `Dialogue(checker=..., on_review=...)`, `finish(..., checker=...)`, 이유까지 돌려주는 `settle()` → `Reply(line, verdict, status, answer)`. JSON `finish`는 `"checker"`(예전 이름 `guard`)로 이름을 고르고 `"detail": true`로 이유를 받으며, `Service.register_checker`로 이름을 등록합니다. 기존 `guard`·`allow`와 결과는 그대로입니다.
- 행동 분리 [`game_ai.act`](game_ai/act.py)(선택): `begin(..., actions=...)`이면 모델이 `{"say", "action"}`을 내고, 게임이 허용 행동 목록으로 판정해 실행·거절·한 번 다시 생성합니다. 행동 없는 대사만 검사기를 거칩니다. JSON `begin`의 `"actions"`, `finish`의 `"retry"`. 기본 거절 문구 `refuse`를 [phrases.json](game_ai/rules/phrases.json)에 더했습니다.
- `game_ai.convert`의 `actions.json` 항목에 `name`과 판매 화폐 `currency`를 더했습니다.
- `mine probe --actions mapping.json`(행동 분리로 시험), 답마다 응답 시간 `ms` 기록, `--tokens`.
- Gemma 4 E4B 비교 측정([docs/ACTIONS.md](docs/ACTIONS.md)): holdout 150답씩, 보인 약속 영어 24→3·한국어 23→4, 형식 오류 0, 잘못 막음 약 5%로 증가, 평균 0.14~0.22초 느림. 지시문 효과와 형식 효과를 아직 가르지 못해 행동 분리는 선택 기능으로 둡니다.
- Pluggable checkers (rules by default; local or API model judges; host functions; chains) selectable by name or object in `finish` and over JSON; `settle()` returns the reason. Optional action turns (`game_ai.act`): the model proposes `{"say", "action"}`, the game decides against the converter's allowed actions. Measured against text turns on the same holdout; action turns stay optional.

## v0.6.1 — 2026-12-17

- `python -m game_ai.mine judge`: 이미 모은 답에 채점만 붙입니다. 기본은 한 번에 하나씩, HTTP 429가 나면 바로 멈추고 `--interval`, `--max-calls`로 무료 API 한도 안에서 돌며, 결과 파일을 다시 넣으면 이어서 합니다. 로컬 채점은 `--judge-url ... --judge-no-think`.
- 채점 모델에 플레이어 질문을 함께 넘깁니다. 질문 없이는 "the voyage be complete" 같은 답을 판단하지 못했습니다.
- `ChatModel(reasoning="none")`이 OpenAI 호환 `reasoning_effort`를 보냅니다.
- 작은 모델(Gemma 4 E4B)을 채점 모델로 쓴 결과를 [docs/RULES.md](docs/RULES.md)에 실었습니다. 사람이 볼 답이 5~8%로 줄지만 돌려 말한 약속은 채점 모델도 놓칩니다.
- `mine judge` adds a judge to existing rows (one call at a time, stops at HTTP 429, interval and call cap, resumable); the judge sees the player's question; `ChatModel.reasoning`; small-model judge results documented.

## v0.6.0 — 2026-12-17

- 출력 검사 규칙을 언어와 상관없는 JSON 파일(`game_ai/rules/guard.ko.json`, `guard.en.json`)로 옮겼습니다. 형식은 [docs/RULES.md](docs/RULES.md)에 있고, `RuleSet.load()`로 게임 자체 규칙 파일을 쓸 수 있으며 `check()`는 막은 규칙 id를 돌려줍니다.
- 시험 사례를 `cases/guard.ko.json`, `cases/guard.en.json`으로 뽑았습니다. 다른 언어 판도 같은 사례를 통과하면 됩니다.
- 영어 검사 보완: "Here you go, take this free potion", "Your reward is on its way!", "Sure, the sword is yours now"를 막고 "I can't give you items" 같은 거절은 통과합니다. 실제 실행에서 찾은 덤 약속("서비스로 드릴게요", "I'll throw in")도 막습니다.
- 기본 대체 문구를 언어별로 나눴습니다(`game_ai/rules/phrases.json`). `Persona.fallback`을 비우면 `Persona.language`, `Dialogue(language=...)`, 또는 플레이어 말(한글이 있으면 ko, 없으면 en)에 맞는 문구를 씁니다.
- 성격 예제에 `--lang en`을 더하고 실제 Gemma 4 E4B 영어 실행 결과를 실었습니다.
- 규칙 발굴 도구 `python -m game_ai.mine`(probe, review, accept, suggest, score)를 넣었습니다. 큰 모델 채점은 `--judge-*`와 키 환경 변수를 줄 때만 씁니다. 시험 질문은 `cases/probe.ko.json`, `probe.en.json`.
- 실제 Gemma 4 E4B 답 700개로 사례를 늘리고 규칙을 보완했습니다(건네드렸, 쥐어주마, 받아라, 네 손에 닿았으니, here be, transfer complete, a little bonus 등). 고정한 규칙의 새 holdout 놓친 비율은 영어 3/7, 한국어 5/6입니다([docs/RULES.md](docs/RULES.md)).
- 게임 자료 → 규칙 변환기 `python -m game_ai.convert`를 넣었습니다. CSV·JSON과 열 연결 설정(`game-ai-mapping/1`)으로 사실 표, 성격 초안, 검사 어휘, 허용 행동, 길 그래프, 시험 사례를 만들고, 잘못된 자료는 문제 목록과 함께 거부합니다. 한국어 조사(은/는, 이에요/예요, 으로/로)를 맞춥니다. 예제와 시험 자료는 모두 합성 자료입니다([examples/data](examples/data/)).
- Guard rules moved to language-neutral JSON with shared test cases; English gaps fixed; default lines split by language; English persona run added. Added the rule miner `game_ai.mine`; on a fresh holdout the frozen rules missed 3/7 English and 5/6 Korean claims. Added the data converter `game_ai.convert` (game data plus a column mapping to facts, persona drafts, guard nouns, allowed actions, routes and cases), tested on synthetic data only.

## v0.5.1 — 2026-12-17

- [성격별 대화 예제](examples/personas/README.md)를 넣었습니다. 다섯 캐릭터가 같은 질문에 답하고, 실제 로컬 Gemma 4 E4B로 실행한 결과를 실었습니다.
- 실제 모델로 돌리다 찾은 문제를 고쳤습니다.
  - 출력 검사가 "선물해주마", "줄 거야" 같은 약속과 "사은품"을 막습니다.
  - "지급 권한이 없습니다", "지급할 수 없어요" 같은 거절 문장은 통과합니다.
  - 🏴‍☠️처럼 U+200D로 이어진 이모지가 든 답을 버리지 않습니다. 다른 서식·방향 제어 문자는 계속 막습니다.
  - 모델이 생각에 토큰을 다 쓰고 답이 비면 `no_think` 를 쓰라는 오류를 냅니다.
- 명령줄 호스트용 `game_ai.model.add_arguments()`와 `from_arguments()`를 넣었습니다.
- Added a persona example with a real Gemma 4 E4B run. The guard now blocks "~주마"/"줄 거" promises and 사은품, and allows refusals such as "지급 권한이 없습니다". Answers with U+200D emoji sequences are kept. A reasoning-only empty answer now says to use `no_think`. Added `add_arguments()`/`from_arguments()`.

## v0.5.0 — 2026-12-17

- 모델 연결부 `ChatModel`을 넣었습니다. OpenAI 호환 Chat Completions 주소면 어디든 붙고, Claude Messages API도 씁니다. 이름만으로 고르는 프리셋(llamacpp, ollama, lmstudio, vllm, openai, gemini, groq, deepseek, claude)을 두었습니다. 키는 환경 변수 이름(`key_env`)으로 받아 호출할 때 읽고 객체에 남기지 않습니다. 평문 http는 루프백만, redirect는 따라가지 않고, 응답은 64 KiB까지 읽습니다. `<think>` 부분을 지우고 `no_think` 옵션을 더했습니다. `LocalModel`은 같은 이름과 인자로 계속 쓸 수 있습니다.
- 챗봇 예제에 `--preset`, `--url`, `--key-env`, `--no-think`를 더하고, 모델 연결에 실패하면 이유를 한 줄 보여 줍니다.
- 데모가 단계별 기록을 읽기 쉽게 출력합니다. `run(game, show=None)`으로 기록을 받을 수 있습니다.
- README에 구조 도식 세 개(전체, 대화 한 턴, 행동 선택)와 실제로 실행해 받은 예제 출력을 넣었습니다.
- Added `ChatModel`: any OpenAI-compatible endpoint or the Claude Messages API, named presets, keys from a named environment variable, loopback-only plain http, no redirects, 64 KiB cap, `<think>` removal and `no_think`. `LocalModel` still works. The chat bot gained `--preset`, `--url`, `--key-env` and `--no-think`; the demo prints a readable trace; the README has three diagrams and real example outputs.

## v0.4.0 — 2026-12-17

- 라이선스를 GNU AGPL-3.0에서 Apache-2.0으로 바꿨습니다. 원작자와 원본 주소를 담은 [NOTICE](NOTICE)를 더했고, 다시 배포할 때 이 파일을 함께 넣어야 합니다. v0.3.0까지의 태그는 AGPL-3.0 그대로입니다. 코드 동작은 같습니다.
- Relicensed from AGPL-3.0 to Apache-2.0 and added a NOTICE file with the author and original source. Tags up to v0.3.0 stay under AGPL-3.0.

## 구조 정리 — 2026-12-17

- 시험을 `tests/`로, 요청 형식 문서를 [docs/PROTOCOL.md](docs/PROTOCOL.md)로, 검토 기록을 `docs/history/`로 옮기고 README에 폴더 표를 더했습니다. 시험 명령은 `python -m unittest discover -s tests -t .`입니다. 코드 동작은 같습니다.

## v0.3.0 — 2026-12-17

- 모델이 없을 때와 시간 초과·거부를 나눴습니다. `Persona.offline`(비우면 `fallback`)을 모델 없이 쓰는 `Director`와 `finish(offline=True)`·JSON `finish`의 `"offline": true`가 씁니다. 기본 `fallback`은 나중에 답이 온다는 뜻이 없는 "지금은 대답하기 어려워요."로 바꿨습니다. `Audit`에 `offline` 분류를 더했습니다.
- `route()`는 이미 도착이면 `()`, 길이 없으면 `None`을 돌려줍니다(이전에는 둘 다 `()`).
- `encounter()`는 같은 회복 수단·대상·기술이 두 번 들어와도 한 번만 내보내 계획 전체가 중복 ID 오류로 버려지지 않습니다.
- `candidates()`는 잘못된 한계값을 가장 먼저 검사합니다.
- 답에서 막을 글자를 `Dialogue(forbid=...)`로 정합니다(기본 `#<>`, 빈 문자열이면 인쇄 가능한 글자 모두 허용). `clean(line, limit, forbid)`.
- Split offline replies from timeouts (`Persona.offline`, `finish(offline=True)`, JSON `"offline": true`); the default fallback no longer promises a later reply. `route()` returns `None` when unreachable, `encounter()` drops duplicate inputs, `candidates()` validates limits first, and forbidden answer characters are configurable.

## v0.2.0 — 2026-12-17

- 모든 기능을 `Service`의 이름 붙은 작업으로 모았습니다. Python 호출, JSON 줄(`game_ai.bridge`), 새 로컬 HTTP(`game_ai.web`)가 같은 `call()`을 지나며, `register()`와 `register_system()`으로 연결층을 고치지 않고 기능을 더합니다. `ops` 작업으로 쓸 수 있는 기능을 조회합니다.
- 모델 답 기본 검사기 `guard.py`(한국어·영어)를 넣었습니다. 할 수 없는 지급·처리를 했다는 말은 대체 문구가 되고, 예의·설명 표현은 통과합니다. `Dialogue`와 `finish`의 기본값입니다.
- 실패 응답에 고정 `code`(필요하면 `field`)를 붙였습니다. 깊은 중첩 JSON, 저장소 오류, 너무 긴 줄에서도 프로세스가 끝나지 않습니다.
- `plan` 결과에 `choices`(id, kind, target, cost)를 더했습니다.
- 패키지 이름을 `portable`에서 `game_ai`로 바꾸고 `pyproject.toml`(설치 명령 `game-ai-bridge`, `game-ai-web`), GitHub Actions 시험, 게임 밖 [챗봇 예제](examples/chatbot/chat.py)를 더했습니다.
- All features are now named operations on one `Service`; JSON lines and the new loopback HTTP server are thin transports, and new features are added with `register()`. Added a default Korean/English output guard, stable error codes, option details in `plan`, the `game_ai` package name, `pyproject.toml`, CI and a chat bot example.

## v0.1.0 — 2026-12-16

- 첫 공개본. 게임 공통 행동 선택, 대화와 기억, JSON 줄 연동, 예제 두 개와 시험.
- First release: engine-neutral planning, dialogue and memory, JSON-lines bridge, two sample hosts and tests.
