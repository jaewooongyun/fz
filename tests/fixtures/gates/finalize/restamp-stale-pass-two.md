# Gates: 재도장 뒤 재실행 알림(F-1046)
ROOT: /Users/example/dev/fz-plugin/tests/fixtures/gates
STATE: active
APPROVED: yes
Scope: 통과 증거가 지금 계약에 서명되지 않은 [x] 게이트를 다시 도장한다(계약을 고친 뒤의 꼴)

- [x] G1: 계약을 고친 뒤 재도장하는 게이트
  CRITERION: G1 이 g1 ok 를 낸다
  CHECK: echo g1 ok
  EXPECT: g1 ok
  EVIDENCE: sig=000000000000; exit=0; cwd=/Users/example/dev/fz-plugin/tests/fixtures/gates; env=000000000000; output=g1 ok

- [x] G2: 계약을 고친 뒤 재도장하는 게이트
  CRITERION: G2 이 g2 ok 를 낸다
  CHECK: echo g2 ok
  EXPECT: g2 ok
  EVIDENCE: sig=000000000000; exit=0; cwd=/Users/example/dev/fz-plugin/tests/fixtures/gates; env=000000000000; output=g2 ok

- [ ] G3: 계약을 고친 뒤 재도장하는 게이트
  CRITERION: G3 이 g3 ok 를 낸다
  CHECK: echo g3 ok
  EXPECT: g3 ok
  EVIDENCE: pending
