[원장 경로] /srv/fz-plugin/tests/fixtures/gates/scope/prefix.md
[원장 내용]
# Gates: 검증 범위 — 부모 폴더 이름은 경로 칸 경계로
ROOT: /srv/fz-plugin/tests/fixtures/gates
STATE: active

- [ ] P1: 접두어만 겹치는 러너 게이트
  CHECK: bash tools/alpha-extra/run.sh
  EXPECT: ok
  EVIDENCE: pending

- [ ] P2: 같은 러너 게이트
  CHECK: bash tools/alpha/run.sh
  EXPECT: ok
  EVIDENCE: pending

각 게이트마다 판정 1행. 통과한 게이트도 표현하라.
