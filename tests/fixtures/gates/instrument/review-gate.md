# Gates: 측정 전 적대 검토(INSTRUMENT_REVIEW)
ROOT: /Users/example/dev/fz-plugin/tests/fixtures/gates
STATE: active
Scope: A/B 계측으로 결론을 내는 게이트는 측정 도구 검토가 첫 측정 산출보다 먼저 있어야 CHECK 를 돈다(F-779)

- [ ] G1: 계측 결과가 기준을 넘는다
  CHECK: echo "metric ok"
  EXPECT: metric ok
  INSTRUMENT_REVIEW: instrument/work/review.md before instrument/work/runs/*.json
  EVIDENCE: pending
