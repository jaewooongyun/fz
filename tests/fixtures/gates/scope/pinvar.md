# Gates: 검증 범위 — 계산할 수 없는 핀
ROOT: /srv/fz-plugin/tests/fixtures/gates
STATE: active

- [ ] V1: 변수 핀 게이트
  CHECK: cat scope/table.txt
  EXPECT: row-ok
  ENV: FZ_SCOPE_UNSET_ROOT
  PIN: ${FZ_SCOPE_UNSET_ROOT}/scope/table.txt
  EVIDENCE: pending
