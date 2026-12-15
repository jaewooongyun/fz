# Gates: 재도장 거부(F-1058) — 같은 폴더 둘째 원장
ROOT: /Users/example/dev/fz-plugin/tests/fixtures/gates
STATE: active
Scope: G1 은 확정 뒤 FAIL 을 보고 CHECK 를 고쳐 다시 찍는다 · G2 는 함께 확정된 이웃 게이트

- [ ] G1: 재도장 대상
  CRITERION: G1 의 출력이 g1 ok 다
  CHECK: echo g1 bad
  EXPECT: g1 ok
  EVIDENCE: pending

- [ ] G2: 이웃 게이트
  CRITERION: G2 의 출력이 g2 ok 다
  CHECK: echo g2 ok
  EXPECT: g2 ok
  EVIDENCE: pending
