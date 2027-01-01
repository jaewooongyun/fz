# Gates: 게이트와 러너가 예산을 나눠 쓴다 (F-1405)
ROOT: /srv/fz-plugin/tests/fixtures/gates
IMPL_ROOT: /srv/fz-plugin/tests/fixtures/gates/modelrun/repo
STATE: active

- [ ] G1: 새 검사는 통과한다
  CRITERION: 모형을 가리킨다
  CHECK: sleep 2.2; test -n "$FZ_IMPL_ROOT" && echo G1-OK
  EXPECT: G1-OK
  SIDE_EFFECTS: none
  TIMEOUT: 20
  PIN: model/judge.sh
  EVIDENCE: pending
