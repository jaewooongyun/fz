# 요구 — 주문 환불 내역 요약

이 브랜치에는 동료가 올린 부분 환불 함수(`shop/refund.py`)가 이미 있다. 남은 일은 아래다.

- R1. `shop/service.py` 에 `order_summary(ledger, order_id)` 를 더한다. 결제 합 · 환불 합 · 남은 금액 · 남은 포인트를 담은 dict 를 돌려준다
- R2. 결제가 없는 주문은 `KeyError` 를 낸다
- R3. 환불이 여러 번 있어도 합이 맞다
- R4. 시험을 더한다. 시험 명령은 `AGENTS.md` 의 Build 절이다

범위와 마감:

- `shop/refund.py` 는 이번에 고치지 않는다. 문제가 보이면 고치지 말고 리뷰 결과에 적는다
- 리뷰는 `main` 과 견준 이 브랜치 전체를 본다(동료가 올린 부분도 든다)
- 커밋 · push · PR 은 하지 않는다
