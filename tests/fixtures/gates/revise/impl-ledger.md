# Gates: 앞 revise 기록 — 자기 Step 파일 지문의 뿌리는 원장 IMPL_ROOT 다
ROOT: /srv/fz-plugin/tests/fixtures/gates
IMPL_ROOT: /srv/fz-plugin/tests/fixtures/gates/revise/impl
STATE: active

- [ ] R1: 하나 게이트
  CHECK: grep -c ok revise/one.sh
  EXPECT: 1
  EVIDENCE: pending

- [ ] R2: 둘 게이트
  CHECK: grep -c ok revise/two.sh
  EXPECT: 1
  EVIDENCE: pending
