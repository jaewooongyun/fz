# Gates: 재도장 거부(F-1058) — 사건 없음 · 강등 표지
ROOT: /Users/example/dev/fz-plugin/tests/fixtures/gates
STATE: active
APPROVED: yes
Scope: 사건 파일이 없는 옛 원장 — EVIDENCE 강등 표지와 도장으로 보충한다

- [ ] G1: 강등된 게이트
  CRITERION: G1 의 출력이 g1 ok 다
  CHECK: echo g1 ok
  EXPECT: g1 ok
  APPROVED_ORACLE_HASH: deadbeef0000
  EVIDENCE: pending; demoted
