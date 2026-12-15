# Gates: 재검증 재사용(F-1056)
ROOT: /Users/example/dev/fz-plugin/tests/fixtures/gates
STATE: active
Scope: 같은 계약 · 같은 트리 지문 위 마지막 PASS 인 게이트는 --reverify 가 다시 돌리지 않는다

- [ ] G1: 재사용 대상
  CRITERION: 러너 출력이 out a 다
  CHECK: set -e; cd "$FZ_IMPL_ROOT" || exit 2; bash r.sh a
  EXPECT: out a
  SIDE_EFFECTS: tmp
  EVIDENCE: pending
