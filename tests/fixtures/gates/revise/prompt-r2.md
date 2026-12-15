[원장 경로] /srv/fz-plugin/tests/fixtures/gates/revise/partial.md
[원장 내용]
# Gates: 앞 revise 기록 — 계약 · 자기 Step 파일 지문이 같으면 다시 싣지 않는다
ROOT: /srv/fz-plugin/tests/fixtures/gates
STATE: active
MEASURE_DIGEST: R2=m2:5f8789744e819590

- [ ] R2: 둘 게이트
  CHECK: grep -c ok revise/two.sh
  EXPECT: 1
  EVIDENCE: pending

각 게이트마다 판정 1행. 통과한 게이트도 표현하라.
