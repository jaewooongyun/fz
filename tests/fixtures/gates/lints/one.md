# Gates: 한 게이트 원장 — 셀이 CHECK · EXPECT 를 갈아 끼운다
ROOT: /srv/fz-plugin/tests/fixtures/gates
STATE: active

- [ ] G1: 한 게이트
  CRITERION: 출력에 기대 글자가 있다
  CHECK: echo fine
  EXPECT: fine
  SIDE_EFFECTS: none
  EVIDENCE: pending
