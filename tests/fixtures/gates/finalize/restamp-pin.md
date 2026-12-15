# Gates: 재도장 거부(F-1058) — PIN 만 바뀜
ROOT: /Users/example/dev/fz-plugin/tests/fixtures/gates
STATE: active
Scope: CHECK 는 그대로 · 핀 파일 내용만 바꾼다

- [ ] G1: 핀 파일을 읽는 게이트
  CRITERION: 핀 파일 첫 줄이 pin ok 다
  CHECK: head -1 finalize/restamp-pin.txt
  EXPECT: pin ok
  PIN: finalize/restamp-pin.txt
  EVIDENCE: pending
