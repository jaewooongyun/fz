# Gates: 모형에서 기존 러너까지 돌린다 (F-1405)
ROOT: /srv/fz-plugin/tests/fixtures/gates
IMPL_ROOT: /srv/fz-plugin/tests/fixtures/gates/modelrun/repo
STATE: active

- [ ] G1: 새 검사는 통과한다
  CRITERION: 모형을 가리킨다
  CHECK: test -n "$FZ_IMPL_ROOT" && echo G1-OK
  EXPECT: G1-OK
  SIDE_EFFECTS: none
  TIMEOUT: 20
  PIN: model/judge.sh
  EVIDENCE: pending
