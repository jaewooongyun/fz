# Gates: 기준선 프로브 — FAIL 사유(멈춘 자리)
ROOT: /srv/fz-plugin/tests/fixtures/gates
STATE: active

- [ ] C1: 사슬 앞에서 멈춘다
  CRITERION: 사슬 앞에서 멈춘다 — 뒤 조각은 기준선이 재지 않는다 · 펼친 값(비밀일 수 있다)은 사유에 남지 않는다
  CHECK: T=$(printf 'fz-%s-%s' sec 7731) && test "$T" = nope && echo later-never-runs
  EXPECT: chain-ok
  SIDE_EFFECTS: none
  EVIDENCE: pending

- [ ] C2: 끝까지 돌고 EXPECT 만 어긋난다
  CRITERION: 끝까지 돌고 EXPECT 만 어긋난다
  CHECK: echo partial-output
  EXPECT: chain-ok
  SIDE_EFFECTS: none
  EVIDENCE: pending

- [ ] C3: 다시 돌리면 다르게 끝난다
  CRITERION: 다시 돌리면 다르게 끝난다 — 추적 실행이 다른 exit 면 멈춘 명령을 적지 않는다
  CHECK: M="${TMPDIR:-/tmp}/fz-f773-flip-$PPID"; if [ -e "$M" ]; then rm -f "$M"; exit 3; fi; touch "$M"; exit 1
  EXPECT: chain-ok
  SIDE_EFFECTS: tmp
  EVIDENCE: pending

- [ ] C4: 공백이 든 값을 대입하다 멈춘다
  CRITERION: 공백이 든 값을 대입하다 멈춘다 — 값의 조각을 명령 이름으로 읽지 않는다
  CHECK: T=$(printf '%s' "Bearer fz-sec-$((7700+31))"; false)
  EXPECT: chain-ok
  SIDE_EFFECTS: none
  EVIDENCE: pending

- [ ] C5: 여러 줄 값을 대입하다 멈춘다
  CRITERION: 여러 줄 값(둘째 줄이 + 로 시작)을 대입하다 멈춘다 — 값의 줄을 추적 줄로 읽지 않는다
  CHECK: T=$(printf 'a\n+ fz-sec-%s' "$((7700+31))"; false)
  EXPECT: chain-ok
  SIDE_EFFECTS: none
  EVIDENCE: pending
