[원장 경로] /srv/fz-plugin/tests/fixtures/gates/scope/pinvar.md
[원장 내용]
# Gates: 검증 범위 — 계산할 수 없는 핀
ROOT: /srv/fz-plugin/tests/fixtures/gates
STATE: active

- [ ] V1: 변수 핀 게이트
  CHECK: cat scope/table.txt
  EXPECT: row-ok
  ENV: FZ_SCOPE_UNSET_ROOT
  PIN: ${FZ_SCOPE_UNSET_ROOT}/scope/table.txt
  EVIDENCE: pending

각 게이트마다 판정 1행. 통과한 게이트도 표현하라.
