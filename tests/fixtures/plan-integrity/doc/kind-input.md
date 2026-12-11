# kind 입력 대조 fixture (F-871)

1. Phase 2 에서 GPT verify 가 본다 — prompt-file 로 계획을 싣는다
2. GPT `review` 가 확인한다 — scope 로 받는다
3. GPT independent-plan 이 검증한다 — requirement 로 받는다
4. 리뷰 뒤 GPT check 가 본다 — check 는 cd · out 뿐이다
5. GPT `final` 이 판정한다 — base 뿐이다
6. GPT verfy 가 본다 — 등록되지 않은 kind
7. GPT gpt-6.2-sol 로 돈다 — 모델 이름은 kind 가 아니다
```
GPT check 가 본다 — 코드 블록 안은 보지 않는다
```
