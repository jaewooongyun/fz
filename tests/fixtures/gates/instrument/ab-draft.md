# Gates: A/B 측정 원장 초안
ROOT: /Users/example/dev/fz-plugin/tests/fixtures/gates
STATE: active
Scope: CRITERION 에 A/B 가 있는데 INSTRUMENT_REVIEW 선언이 없는 초안

- [ ] G1: 처치 팔이 대조 팔보다 낫다
  CRITERION: A/B 세 팔의 인용 실패율이 처치에서 낮다
  CHECK: echo "metric ok"
  EXPECT: metric ok
  EVIDENCE: pending
