# Gates: 마지막 실행의 초와 까닭(F-1430)
ROOT: /srv/fz-plugin/tests/fixtures/gates
STATE: active
Scope: 떨어진 까닭이 서로 다른 게이트 — 코드가 틀린 것과 시한에 닿은 것을 기록으로 가른다

- [ ] G1: 바로 틀린 게이트
  CRITERION: 표지가 없으면 바로 떨어진다
  CHECK: test -f lastrun/none && echo g1 ok
  EXPECT: g1 ok
  EVIDENCE: pending

- [ ] G2: 시한을 넘긴 게이트
  CRITERION: 명령이 시한 안에 끝나지 않는다
  CHECK: sleep 20; echo g2 ok
  EXPECT: g2 ok
  TIMEOUT: 1
  EVIDENCE: pending

- [ ] G3: 출력을 쥔 자식을 기다리다 시한에 닿은 게이트
  CRITERION: 명령은 끝났는데 자식이 출력을 쥐고 있다
  CHECK: (sleep 20; echo late) & echo started
  EXPECT: g3 ok
  TIMEOUT: 1
  EVIDENCE: pending

- [ ] G4: 통과하는 게이트
  CRITERION: 늘 통과한다
  CHECK: echo g4 ok
  EXPECT: g4 ok
  EVIDENCE: pending
