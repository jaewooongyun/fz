# Gates: IMPL_ROOT 가 없고 실행 폴더가 저장소의 하위 폴더인 원장 (F-1393)
ROOT: /srv/fz-plugin/tests/fixtures/gates/model/sub/base
STATE: active

- [ ] K1: 하위 폴더에서 돌고 판정 도우미는 폴더 밖에 있다
  CRITERION: 새 글이 있다
  CHECK: bash run.sh && echo K1-OK
  EXPECT: K1-OK
  SIDE_EFFECTS: tmp
  TIMEOUT: 20
  CWD: /srv/fz-plugin/tests/fixtures/gates/model/sub/base/app
  PIN: app/run.sh, tools/judge.sh
  EVIDENCE: pending
