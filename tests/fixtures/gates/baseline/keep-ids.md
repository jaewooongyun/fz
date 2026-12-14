# Gates: 기준선 허용 철회 뒤 원장 id 유지(F-976 · F-980) — --only 측정 창 안에서 실제 전체 탐침이 철회를 쓴다
ROOT: /srv/fz-plugin/tests/fixtures/gates
STATE: active
CURRENT_RELEASE: R-A

- [ ] K1: 구현 전 통과(앞 기록이 허용 — 전체 탐침이 철회)
  CRITERION: 구현 전 통과
  CHECK: echo ok
  EXPECT: ok
  SIDE_EFFECTS: none
  EVIDENCE: pending

- [ ] K2: 측정 창 안에서 실제 전체 탐침을 한 번 돌린다
  CRITERION: 측정 창 안에서 다른 실행(실제 CLI 전체 탐침 · 허용 인자 없음)이 기준선 기록을 쓴다
  CHECK: [ -n "${FZ_SC_INNER:-}" ] || FZ_SC_INNER=1 python3 -B "$FZ_GC" --baseline-probe /srv/fz-plugin/tests/fixtures/gates/baseline/keep-ids.md >/dev/null 2>&1; exit 1
  EXPECT: never
  SIDE_EFFECTS: tmp
  EVIDENCE: pending

- [ ] D1: 다음 판으로 미룬 게이트
  CHECK: echo not-yet
  EXPECT: shipped
  SIDE_EFFECTS: none
  EVIDENCE: pending

- [ ] X1: 범위에서 뺀 게이트
  CHECK: echo dropped
  EXPECT: dropped
  SIDE_EFFECTS: none
  EVIDENCE: pending

DEFER: D1 R-B 다음 판에서 구현한다
ABANDON: X1 범위에서 뺐다
