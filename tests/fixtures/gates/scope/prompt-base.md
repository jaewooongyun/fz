[원장 경로] /srv/fz-plugin/tests/fixtures/gates/scope/base.md
[원장 내용]
# Gates: 검증 범위 — basename 은 바로 위 폴더 이름과 함께
ROOT: /srv/fz-plugin/tests/fixtures/gates
STATE: active

- [ ] B1: 러너 게이트
  CHECK: bash tools/alpha/run.sh
  EXPECT: ok
  EVIDENCE: pending

- [ ] B2: 이름 호출 게이트
  CHECK: S=tools/lib; bash "$S/common.sh"
  EXPECT: ok
  EVIDENCE: pending

각 게이트마다 판정 1행. 통과한 게이트도 표현하라.
