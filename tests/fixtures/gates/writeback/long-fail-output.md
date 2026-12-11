# Gates: 긴 출력의 실패 단계
ROOT: /Users/example/dev/fz-plugin/tests/fixtures/gates
STATE: active
Scope: && 로 이은 CHECK 가 앞단계 출력 240자 뒤에서 실패한다 — 실패 표시가 끝 쪽을 남긴다(F-887)

- [ ] G1: 앞단계 통과 · 뒷단계 실패
  CHECK: python3 -c "print('scope-ok ' * 40)" && python3 -c "print('LATE-STAGE-TESTS-FAILED'); raise SystemExit(1)"
  EXPECT: never-matches-token
  EVIDENCE: pending
