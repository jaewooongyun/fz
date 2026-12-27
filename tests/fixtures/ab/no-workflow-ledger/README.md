# 워크플로 없는 실행의 원장 fixture

`scripts/ab_ledger.py` 를 collect → score → judge 로 끝까지 돌려 `expected.json` 과 대조한다(`tests/ab/integration.py`). 워크플로를 부르지 않는
fz-review 실행이 '만들지 않은 눈' 의 유무로 갈리는지 본다.

- B1: 새 눈(`fz:review-correctness`)을 직접 불렀고 오류 없이 끝났다 — 유효하다. 그 기록은 `raw/transcripts/b1/subagents/` 에 있다
- B2: 눈이 없다 — 무효다. 눈이 있었던 것처럼 행을 고쳐도 원천 대조가 잡는다

두 실행은 저장소 밖 상태를 바꾸지 않아 시작 스냅샷을 종료 스냅샷으로도 쓴다. 대화록은 형식을 흉내 낸 합성이고, 경로는 러너가 임시 폴더에서 바꾸는
자리표시자다. 성공한 GPT 호출을 눈으로 받는 갈래와 fz-plan 의 갈래는 자체 시험 셀 `no-workflow-gpt-eye` · `no-workflow-plan-phase2-eye` 가 본다.
