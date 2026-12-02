# Gates: 측정 전 검토 없이 기준선 프로브가 측정을 먼저 돌리지 않는다
ROOT: /srv/fz-plugin/tests/fixtures/gates
STATE: active
Scope: SIDE_EFFECTS tmp 인 측정 게이트도 INSTRUMENT_REVIEW 를 못 채우면 기준선이 CHECK 를 돌리지 않는다(F-779 · GPT check P2)

- [ ] G1: 계측 결과가 기준을 넘는다
  CRITERION: 계측 결과가 기준을 넘는다
  CHECK: touch /srv/fz-plugin/tests/fixtures/gates/instrument/work/baseline-ran && echo metric ok
  EXPECT: metric ok
  SIDE_EFFECTS: tmp
  INSTRUMENT_REVIEW: instrument/work/review.md before instrument/work/runs/*.json
  EVIDENCE: pending
