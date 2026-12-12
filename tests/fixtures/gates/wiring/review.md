# Gates: fz-review 배선 — 바뀐 파일 수집 줄을 글자 그대로 돌린다
ROOT: /srv/fz-plugin/tests/fixtures/gates
STATE: active

- [ ] W1: 수집 줄 실행
  CHECK: bash wiring/review-collect.sh
  EXPECT: WIRING_OK
  EVIDENCE: pending
