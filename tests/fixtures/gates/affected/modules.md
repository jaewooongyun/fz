# Gates: 모듈 이름 영향 게이트
ROOT: /srv/fz-plugin/tests/fixtures/gates
STATE: active
Scope: 점으로 이은 패키지 모듈 이름 — -m · import · from-import · from 패키지 import 하위 모듈 (F-1214)

- [ ] G1: -m 으로 부르는 패키지 모듈
  CHECK: python3 -m pa.qux 2>/dev/null; echo g1 ok
  EXPECT: g1 ok
  EVIDENCE: pending

- [ ] G2: import 로 부르는 패키지 모듈
  CHECK: python3 -c 'import pb.qux' 2>/dev/null; echo g2 ok
  EXPECT: g2 ok
  EVIDENCE: pending

- [ ] G3: 패키지 모듈에서 이름을 가져오는 게이트
  CHECK: python3 -c 'from pc.qux import X' 2>/dev/null; echo g3 ok
  EXPECT: g3 ok
  EVIDENCE: pending

- [ ] G4: 패키지에서 하위 모듈을 가져오는 게이트
  CHECK: python3 -c 'from pd import qux' 2>/dev/null; echo g4 ok
  EXPECT: g4 ok
  EVIDENCE: pending

- [ ] G5: 무관한 게이트
  CHECK: echo g5 ok
  EXPECT: g5 ok
  EVIDENCE: pending

- [ ] G6: -m 으로 부르는 패키지
  CHECK: python3 -m pe 2>/dev/null; echo g6 ok
  EXPECT: g6 ok
  EVIDENCE: pending

- [ ] G7: 패키지를 import 만 하는 게이트
  CHECK: python3 -c 'import pf' 2>/dev/null; echo g7 ok
  EXPECT: g7 ok
  EVIDENCE: pending
