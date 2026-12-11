# Gates: 검증 범위 — CWD 가 부모 폴더 이름을 준다
ROOT: /srv/fz-plugin/tests/fixtures/gates
STATE: active

- [ ] C1: 폴더 게이트
  CWD: /srv/fz-plugin/tools/gamma
  CHECK: bash run.sh
  EXPECT: ok
  EVIDENCE: pending
