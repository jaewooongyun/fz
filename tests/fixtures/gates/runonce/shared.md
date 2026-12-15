# Gates: 러너 결과 나눔(F-1056)
ROOT: /Users/example/dev/fz-plugin/tests/fixtures/gates
STATE: active
Scope: 두 게이트가 같은 러너를 run_runners.py --once 로 부른다 — 한 실행 안에서 한 번만 돌고 각자 EXPECT 로 판정한다

- [ ] G1: 첫 게이트
  CRITERION: 러너 출력이 out a 다
  CHECK: cd "$FZ_IMPL_ROOT" || exit 2; python3 -B "$RR" --once r.sh a
  EXPECT: out a
  SIDE_EFFECTS: tmp
  EVIDENCE: pending

- [ ] G2: 둘째 게이트
  CRITERION: 같은 러너 출력을 다른 기대로 판정한다
  CHECK: cd "$FZ_IMPL_ROOT" || exit 2; python3 -B "$RR" --once r.sh a
  EXPECT: out zzz
  SIDE_EFFECTS: tmp
  EVIDENCE: pending
