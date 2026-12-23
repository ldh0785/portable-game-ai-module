# 게임별 인벤토리와 거래 연결

[English](TRADE.md)

게임 플러그인이 인증한 월드와 플레이어마다 Trading 객체를 만듭니다. NPC에는 가격과 재고를 읽는 함수만 전달합니다. 거래 확정 권한과 원장은 게임에 둡니다.

## 1. 먼저 예제 실행

저장소 또는 배포 ZIP을 푼 폴더에서 다음 명령을 실행합니다.

```sh
python -m examples.trading.demo
```

임시 SQLite 파일에서 잔액 20으로 시작해 7에 하나를 사고 4에 팔면 잔액이 17이 됩니다. [예제](../examples/trading/demo.py)는 상품별 수용량과 무제한 상점 자금을 가정합니다. 기존 게임 DB에 예제 테이블을 만들지 마세요.

## 2. 게임 API 연결

```python
from game_ai.trade import Trading
from game_ai.project import preview

def on_question(world_id, player_id, project, question, game_backend):
    session = Trading(world_id, player_id, game_backend)
    return preview(project, question, sources=session.sources("coin"))
```

game_backend(world, player, request)는 요청 사전 하나를 받아 응답 사전 하나를 돌려주는 함수입니다. 다른 언어의 플러그인은 인증된 채널에서 같은 JSON을 주고받도록 이 함수를 구현하세요. 기본 웹 서비스에는 거래 쓰기 경로가 열리지 않습니다. 게임의 메인 스레드에서만 가능한 작업은 플러그인이 해당 스레드로 전달해야 합니다.

| 연결할 값 | 게임별 구현 |
|---|---|
| world, player | 서버가 인증한 고정 ID를 사용합니다. 채팅이나 요청 본문의 이름을 신뢰하지 않습니다. |
| npc, item | 팩의 상인과 상품 코드를 게임 상점 및 아이템 ID로 매핑합니다. 귀속·강화 상태가 다르면 별도 코드를 사용합니다. |
| owned, balance | 거래 가능한 실제 수량과 사용 가능한 통화 잔액을 읽습니다. 잠긴 슬롯과 예약 금액은 제외합니다. |
| unit_price, revision | 캐릭터 레벨·평판·할인·세금을 게임에서 계산합니다. 조건이 달라지면 견적 버전을 갱신합니다. |
| stock | 상점의 판매 가능 수량입니다. 재고 0과 조회 실패를 구분합니다. |
| 수용량 | 게임이 슬롯, 무게, 묶음, 중첩 상한을 확정 시점에 다시 검사합니다. |

sources의 통화와 팩의 가격 표시 단위를 맞추세요. 다른 통화, 미래 시각, 60초가 지난 견적은 대화에 쓰지 않습니다. 각 조회는 독립적이며 가격이나 수량을 예약하지 않습니다.

## 3. game-ai-trade/1 요청과 응답

모든 요청과 응답에 schema 값으로 game-ai-trade/1을 넣습니다. 요청에는 op와 아래 필드만 허용합니다. ID와 revision은 공백으로 시작하거나 끝나지 않는 출력 가능한 문자열 1~128자입니다. 금액과 수량은 음수가 아닌 64비트 부호 있는 정수입니다. quantity는 1 이상이며 합계도 같은 범위여야 합니다. JSON 수치 정밀도가 낮은 환경에서는 게임이 안전하게 표현할 수 있는 범위로 제한하세요.

| op | 요청 필드 | 정상 응답 |
|---|---|---|
| inventory | item, currency | status=ok, item, currency, owned, balance |
| offer | npc, item, side | status=ok, npc, item, side, currency, unit_price, stock, revision, updated_at(Unix 초) |
| commit | npc, item, side, order, quantity, unit_price, currency, revision | order, status=committed, total |
| receipt | order | 저장된 거래 결과 또는 order, status=unknown |

side는 플레이어 기준 buy 또는 sell입니다. 조회 불가는 unavailable, 확정 거절은 rejected와 reason, 같은 주문 ID에 다른 내용은 conflict로 응답합니다. 하나의 주문은 한 상품과 한 통화만 다룹니다. 여러 품목의 동시 결제, 물물교환, 경매, 플레이어 간 교환은 이 버전의 범위 밖입니다.

## 4. 거래 확정과 장애 처리

1. session.read로 견적을 받고 게임 화면에 상품, 수량, 단가, 통화와 합계를 보여 줍니다.
2. 게임이 확인한 주문에만 고유한 order를 발급하고 session.commit을 호출합니다. 모델 출력이나 클라이언트가 보낸 가격을 결제 근거로 쓰지 마세요.
3. 게임에서 권한과 거리, 견적, 잔액, 재고, 수용량을 다시 검사합니다. 게임 원장에서 차감·지급·재고·영수증을 함께 확정하거나 함께 취소합니다. 원자적 처리가 어려우면 게임별 예약·복구 절차가 필요합니다.
4. 월드·플레이어·주문 ID 조합마다 확정과 거절을 저장합니다. 응답을 잃거나 검증에 실패하면 receipt로 확인합니다. unknown은 처리 여부가 불명확합니다. 임의 환불이나 새 주문을 만들지 말고 같은 내용과 같은 ID로만 재시도합니다. 견적이 바뀌어 거절된 경우에는 다시 확인받고 새 ID를 씁니다.

SQLite 예제는 한 파일 안에서 이 절차를 구현합니다. 다른 게임의 원장과 이 파일을 동시에 사용하면 두 저장소 간 원자성이 보장되지 않습니다. 실제 게임에서는 해당 게임의 거래 API를 구현한 어댑터로 교체하세요.

