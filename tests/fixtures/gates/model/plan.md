# Gates: 고친 모형에서 본 통과 (F-1393)
ROOT: /srv/fz-plugin/tests/fixtures/gates
IMPL_ROOT: /srv/fz-plugin/tests/fixtures/gates/model/old
STATE: active

- [ ] P1: PIN 스크립트가 구현 트리를 읽는다
  CRITERION: 새 글이 있다
  CHECK: bash model/judge.sh && echo P1-OK
  EXPECT: P1-OK
  SIDE_EFFECTS: tmp
  TIMEOUT: 20
  PIN: model/judge.sh
  EVIDENCE: pending

- [ ] P2: 구현 트리 안에서 돈다
  CRITERION: 새 글이 있다
  CHECK: grep -q new f.txt && echo P2-OK
  EXPECT: P2-OK
  SIDE_EFFECTS: tmp
  TIMEOUT: 20
  CWD: /srv/fz-plugin/tests/fixtures/gates/model/old
  PIN: model/judge.sh
  EVIDENCE: pending

- [ ] P3: PIN 이 없는 게이트
  CRITERION: 늘 통과
  CHECK: echo P3-OK
  EXPECT: P3-OK
  SIDE_EFFECTS: tmp
  TIMEOUT: 20
  EVIDENCE: pending
