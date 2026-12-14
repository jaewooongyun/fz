# Gates: 증거 없는 게이트 도장(F-1046 음성)
ROOT: /Users/example/dev/fz-plugin/tests/fixtures/gates
STATE: active
APPROVED: yes
Scope: 아직 돌지 않은 게이트를 도장한다 — 재실행 알림이 없어야 한다

- [ ] G1: 확정 뒤 더한 게이트
  CRITERION: G1 이 g1 ok 를 낸다
  CHECK: echo g1 ok
  EXPECT: g1 ok
  EVIDENCE: pending
