# Gates: 앞 revise 기록 — 계약 · 자기 Step 파일 지문이 같으면 다시 싣지 않는다
ROOT: /srv/fz-plugin/tests/fixtures/gates
STATE: active

- [ ] R1: 하나 게이트
  CHECK: grep -c ok revise/one.sh
  EXPECT: 1
  EVIDENCE: pending

- [ ] R2: 둘 게이트
  CHECK: grep -c ok revise/two.sh
  EXPECT: 1
  EVIDENCE: pending
