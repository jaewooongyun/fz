[원장 경로] /srv/fz-plugin/tests/fixtures/gates/scope/ledger.md
[원장 내용]
# Gates: 검증 범위 — 바뀐 계약 · 핀 · 다른 Step 파일만 고른다
ROOT: /srv/fz-plugin/tests/fixtures/gates
STATE: active
RELEASE_PROCEDURE: 판 끝에 산출물을 옮긴다

- [ ] A1: 알파 게이트
  CHECK: grep -c ok src/alpha.sh src/shared.sh tests/fixtures/gates/case.json tests/fixtures/gates-lock/lock.sh
  EXPECT: ok
  EVIDENCE: pending

- [ ] A2: 베타 게이트
  CHECK: grep -c ok src/beta.sh src/alpha.sh
  EXPECT: ok
  EVIDENCE: pending

- [ ] A3: 핀 게이트
  CHECK: cat scope/table.txt
  EXPECT: row-ok
  PIN: scope/table.txt
  EVIDENCE: pending

각 게이트마다 판정 1행. 통과한 게이트도 표현하라.
