# Gates: 재도장 거부(F-1058) — 첫 실행 FAIL · 둘째 실행 PASS
ROOT: /Users/example/dev/fz-plugin/tests/fixtures/gates
STATE: active
Scope: CHECK 가 첫 실행에서 표지 파일을 만들고 FAIL 한다 — 같은 계약의 다음 실행은 PASS 다

- [ ] G1: 표지 파일로 두 번째에 통과
  CRITERION: 표지 파일이 있으면 g1 ok 다
  CHECK: test -f f1058.flag && echo g1 ok || { touch f1058.flag; echo g1 bad; }
  EXPECT: g1 ok
  EVIDENCE: pending
