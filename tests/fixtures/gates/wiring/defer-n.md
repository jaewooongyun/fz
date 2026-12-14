# Gates: 반영률 미룸 — N 분기마다 실제 CLI 첫 줄과 DEFER 목록
ROOT: /srv/fz-plugin/tests/fixtures/gates
STATE: active

- [ ] W2: 미룸 N 분기
  CHECK: bash wiring/defer-n.sh
  EXPECT: DEFER_N_OK
  EVIDENCE: pending
