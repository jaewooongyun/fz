[원장 경로] /srv/fz-plugin/tests/fixtures/gates/revise/partial.md
[원장 내용]
# Gates: 앞 revise 기록 — 자기 Step 파일 지문의 뿌리는 원장 IMPL_ROOT 다
ROOT: /srv/fz-plugin/tests/fixtures/gates
IMPL_ROOT: /srv/fz-plugin/tests/fixtures/gates/revise/impl
STATE: active
MEASURE_DIGEST: R1=m2:cfdd18f052478031 R2=m2:d1b2174d0a6dfda7

- [ ] R1: 하나 게이트
  CHECK: grep -c ok revise/one.sh
  EXPECT: 1
  EVIDENCE: pending

- [ ] R2: 둘 게이트
  CHECK: grep -c ok revise/two.sh
  EXPECT: 1
  EVIDENCE: pending

각 게이트마다 판정 1행. 통과한 게이트도 표현하라.
