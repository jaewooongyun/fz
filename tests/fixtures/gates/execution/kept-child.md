# Gates: 출력을 돌린 자식을 남기는 CHECK (F-1398)
ROOT: /srv/fz-plugin/tests/fixtures/gates
STATE: active

- [ ] K1: 자식을 남기고 통과한다
  CRITERION: 통과
  CHECK: sh -c 'echo $$ > kept-k1.pid; exec sleep 77' >/dev/null 2>&1 & while [ ! -s kept-k1.pid ]; do sleep 0.05; done; echo KEPT
  EXPECT: KEPT
  SIDE_EFFECTS: tmp
  TIMEOUT: 20
  EVIDENCE: pending

- [ ] K2: 자식을 남기고 실패한다
  CRITERION: 실패
  CHECK: sh -c 'echo $$ > kept-k2.pid; exec sleep 77' >/dev/null 2>&1 & while [ ! -s kept-k2.pid ]; do sleep 0.05; done; exit 1
  EXPECT: KEPT
  SIDE_EFFECTS: tmp
  TIMEOUT: 20
  EVIDENCE: pending

- [ ] K3: 두 자식이 판정 뒤에 살아 있지 않다
  CRITERION: 끝날 때까지 3초 안에서 기다린다
  CHECK: for i in $(seq 30); do kill -0 $(cat kept-k1.pid) 2>/dev/null || kill -0 $(cat kept-k2.pid) 2>/dev/null || { echo BOTH-GONE; exit 0; }; sleep 0.1; done; exit 1
  EXPECT: BOTH-GONE
  SIDE_EFFECTS: tmp
  TIMEOUT: 20
  EVIDENCE: pending
