# Gates: 기준선 프로브 — 추적은 남은 예산으로만
ROOT: /srv/fz-plugin/tests/fixtures/gates
STATE: active

- [ ] T1: 남은 예산이 추적 상한보다 작다
  CRITERION: 남은 예산이 추적 상한보다 작으면 추적을 돌리지 않고 그렇게 적는다
  CHECK: sleep 1 && false
  EXPECT: never
  SIDE_EFFECTS: none
  TIMEOUT: 10
  EVIDENCE: pending
