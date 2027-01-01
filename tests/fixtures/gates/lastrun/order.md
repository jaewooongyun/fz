# Gates: 근거가 바뀐 게이트의 차례(F-1420)
ROOT: /srv/fz-plugin/tests/fixtures/gates
STATE: active
Scope: 같은 파일을 근거로 삼는 충족 게이트 — 원장 차례와 걸린 시간의 차례가 다르다

- [ ] G1: 느린 게이트
  CRITERION: 파일에 good 이 있다
  CHECK: sleep 1; grep -qx good lastrun/src.txt && echo g1 ok
  EXPECT: g1 ok
  EVIDENCE: pending

- [ ] G2: 빠른 게이트
  CRITERION: 파일에 good 이 있다
  CHECK: grep -qx good lastrun/src.txt && echo g2 ok
  EXPECT: g2 ok
  EVIDENCE: pending

- [ ] G3: 빠른 게이트 하나 더
  CRITERION: 파일에 good 이 있다
  CHECK: sleep 0.3; grep -qx good lastrun/src.txt && echo g3 ok
  EXPECT: g3 ok
  EVIDENCE: pending
