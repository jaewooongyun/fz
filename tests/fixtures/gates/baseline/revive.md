# Gates: 기준선 허용 되살림(F-976) — --only 측정 창 안에서 다른 실행이 앞 허용을 철회해 쓴다
ROOT: /srv/fz-plugin/tests/fixtures/gates
STATE: active

- [ ] R1: 구현 전 통과(앞 기록이 허용)
  CRITERION: 구현 전 통과
  CHECK: echo ok
  EXPECT: ok
  SIDE_EFFECTS: none
  EVIDENCE: pending

- [ ] R2: 측정 중 다른 실행의 철회 쓰기를 흉내 낸다
  CRITERION: 측정 창 안에서 다른 실행이 기준선 기록의 허용을 철회한다(행은 그대로)
  CHECK: [ ! -f /srv/fz-plugin/tests/fixtures/gates/baseline/revive.md.baseline.json ] || python3 -c 'import json, sys; p = sys.argv[1]; d = json.load(open(p)); d["allow_pass"] = []; open(p, "w").write(json.dumps(d))' /srv/fz-plugin/tests/fixtures/gates/baseline/revive.md.baseline.json; exit 1
  EXPECT: never
  SIDE_EFFECTS: tmp
  EVIDENCE: pending
