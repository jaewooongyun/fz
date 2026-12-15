# Gates: 재도장 거부(F-1058) — FAIL 뒤 UNRUN
ROOT: /Users/example/dev/fz-plugin/tests/fixtures/gates
STATE: active
Scope: CHECK 가 첫 실행에서 FAIL · 둘째 실행에서 없는 명령(셸 오류 흔적 → UNRUN)을 낸다

- [ ] G1: FAIL 뒤 UNRUN
  CRITERION: 표지 파일이 없으면 g1 bad · 있으면 셸 오류
  CHECK: if [ -f f1058.flag ]; then f1058_no_such_cmd; else touch f1058.flag; echo g1 bad; fi
  EXPECT: g1 ok
  EVIDENCE: pending
