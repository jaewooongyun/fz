#!/bin/bash
# F-964 기준선 기록 잠금 — 실제 CLI(gate_check --baseline-probe) 두 개가 같은 원장의 기록(<원장>.baseline.json)을 겹쳐 쓴다.
#    측정(CHECK)은 잠금 밖이고 앞 기록 재읽기 · 병합 · 원자 교체는 원장 정규 경로 옆 고정 잠금(<원장>.baseline.lock) 안이다.
# 셀:
#   baseline-only-concurrent       --only A ∥ --only B — 두 CHECK 가 서로의 표지를 기다리는 제한 장벽(최대 20초)이라 둘 다 잰 뒤에야 쓴다
#                                  → 기록에 A · B 두 행(잠금 · 병합이 없으면 둘 다 측정 전에 읽은 앞 기록에 자기 행만 얹어 한 행이 사라진다)
#   baseline-full-only-concurrent  전체(A 만 든 원장을 읽은 뒤) ∥ 원장에 X 를 더하고 --only X → 두 행(전체가 모르는 X 행을 남긴다)
#   baseline-lock-required         러너가 잠금을 쥔 채 전체 · --only 를 각각 부른다 → 측정 표지는 나오고 기록은 풀기 전까지 원본 바이트 그대로 ·
#                                  푼 뒤 쓴다('병합은 두고 잠금만 뺀' 변이를 잡는다). 잠금 파일을 열 수 없거나(그 자리가 폴더) 앞 기록이
#                                  깨졌으면 exit 2 · 원본 바이트 그대로
# 출력: 셀마다 `PASS <셀>` 또는 `FAIL <셀> — 사유` · 끝에 `gates-lock-baseline: PASS|FAIL`
# exit: 0 전건 통과 · 1 셀 FAIL · 2 준비 실패(`UNRUN:`)
set -u
R="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../../.." && pwd)"
GC="$R/scripts/gate_check.py"
[ -f "$GC" ] || { echo "UNRUN: SETUP gate_check 없음: $R"; exit 2; }
command -v python3 >/dev/null 2>&1 || { echo "UNRUN: SETUP python3 없음"; exit 2; }
WORK="$(mktemp -d "${TMPDIR:-/tmp}/fz-gates-lock.XXXXXX")" || { echo "UNRUN: SETUP 임시 폴더"; exit 2; }
trap 'touch "$WORK"/c*/release 2>/dev/null; rm -rf "$WORK"' EXIT
export PYTHONDONTWRITEBYTECODE=1
FAILN=0
ok() { echo "PASS $1"; }
no() { echo "FAIL $1 — $2"; FAILN=$((FAILN + 1)); }

# ledger <폴더> — 머리를 쓴다(ROOT = 그 폴더 — 원장은 ROOT 하위여야 한다 · 게이트는 gate 로 덧붙인다). 측정 표지는 <폴더>/m 아래
ledger() {
  mkdir -p "$1/m" && printf '# Gates: 기준선 잠금 시험\nROOT: %s\nSTATE: active\n\n' "$1" > "$1/plan.md" \
    || { echo "UNRUN: SETUP 원장 $1"; exit 2; }
}
# gate <폴더> <id> [<기다릴 표지>] — CHECK 는 자기 표지를 남기고(있으면) 상대 표지를 최대 20초 기다린 뒤 끝난다. 결과는 FAIL(EXPECT 불일치)이다
gate() {
  local wait_cmd=""
  [ -z "${3:-}" ] || wait_cmd="i=0; while [ ! -e $1/m/$3 ] && [ \$i -lt 200 ]; do sleep 0.1; i=\$((i+1)); done; "
  printf -- '- [ ] %s: 기준선 잠금 게이트 %s\n  CRITERION: 기준선 잠금 게이트 %s\n  CHECK: touch %s/m/%s && %secho measured-%s\n  EXPECT: implemented\n  SIDE_EFFECTS: tmp\n  TIMEOUT: 60\n  EVIDENCE: pending\n\n' \
    "$2" "$2" "$2" "$1" "$2" "$wait_cmd" "$2" >> "$1/plan.md" || { echo "UNRUN: SETUP 게이트 $2"; exit 2; }
}
rows() {   # $1=원장 → 기록의 행 id(정렬 · 공백 구분) · 읽지 못하면 '?'
  python3 -c 'import json,sys; print(" ".join(sorted(json.load(open(sys.argv[1], encoding="utf-8"))["gates"])))' "$1.baseline.json" 2>/dev/null || echo "?"
}
wait_for() {   # $1=파일 — 최대 20초
  local i=0; while [ ! -e "$1" ] && [ "$i" -lt 200 ]; do sleep 0.1; i=$((i + 1)); done; [ -e "$1" ]
}

# ── baseline-only-concurrent
C="$WORK/c1"; ledger "$C"; gate "$C" A B; gate "$C" B A
python3 "$GC" --baseline-probe "$C/plan.md" --only A > "$C/a.out" 2>&1 & pa=$!
python3 "$GC" --baseline-probe "$C/plan.md" --only B > "$C/b.out" 2>&1 & pb=$!
wait "$pa"; ra=$?; wait "$pb"; rb=$?
got="$(rows "$C/plan.md")"
if [ "$ra" = 0 ] && [ "$rb" = 0 ] && [ "$got" = "A B" ]; then ok baseline-only-concurrent
else no baseline-only-concurrent "exit A=$ra B=$rb · 행 '$got'(기대 'A B') — $(tail -1 "$C/a.out") / $(tail -1 "$C/b.out")"; fi

# ── baseline-full-only-concurrent — 전체가 원장을 읽은 뒤(A 측정 시작) X 를 더한다
C="$WORK/c2"; ledger "$C"; gate "$C" A X
python3 "$GC" --baseline-probe "$C/plan.md" > "$C/full.out" 2>&1 & pf=$!
if wait_for "$C/m/A"; then
  gate "$C" X
  python3 "$GC" --baseline-probe "$C/plan.md" --only X > "$C/x.out" 2>&1; rx=$?
else rx="A 측정 표지 없음"; fi
wait "$pf"; rf=$?
got="$(rows "$C/plan.md")"
if [ "$rf" = 0 ] && [ "$rx" = 0 ] && [ "$got" = "A X" ]; then ok baseline-full-only-concurrent
else no baseline-full-only-concurrent "exit 전체=$rf X=$rx · 행 '$got'(기대 'A X') — $(tail -1 "$C/full.out")"; fi

# ── baseline-lock-required
C="$WORK/c3"; ledger "$C"; gate "$C" A
LOCK="$(python3 -c 'import os,sys; print(os.path.realpath(sys.argv[1]))' "$C/plan.md").baseline.lock"
REC="$C/plan.md.baseline.json"
SEED='{"schema": 1, "allow_pass": ["Z"], "gates": {"Z": {"result": "FAIL"}}}'
why=""
held_run() {   # $1=라벨 · 나머지=probe 인자 — 잠금을 쥔 채 probe 를 부르고, 측정 뒤에도 기록이 그대로인지 · 푼 뒤 쓰는지
  local label="$1" hp pp rp; shift
  rm -f "$C/held" "$C/release" "$C/m/A"; printf '%s\n' "$SEED" > "$REC" && cp "$REC" "$C/seed.bak" || { why="$why · $label: 씨앗 기록"; return; }
  python3 - "$LOCK" "$C/held" "$C/release" <<'PY' &
import fcntl, os, sys, time
fd = os.open(sys.argv[1], os.O_CREAT | os.O_RDWR, 0o644)
fcntl.flock(fd, fcntl.LOCK_EX)
open(sys.argv[2], "w").close()
for _ in range(600):
    if os.path.exists(sys.argv[3]):
        break
    time.sleep(0.05)
PY
  hp=$!
  wait_for "$C/held" || { why="$why · $label: 잠금을 쥐지 못했다"; touch "$C/release"; wait "$hp"; return; }
  python3 "$GC" --baseline-probe "$C/plan.md" "$@" > "$C/held.out" 2>&1 & pp=$!
  if ! wait_for "$C/m/A"; then why="$why · $label: 측정 표지가 나오지 않았다"
  else
    sleep 1.5   # 잠금이 없으면 측정 직후(수 ms) 쓴다
    cmp -s "$REC" "$C/seed.bak" || why="$why · $label: 잠금을 쥔 동안 기록이 바뀌었다"
    kill -0 "$pp" 2>/dev/null || why="$why · $label: 잠금을 쥔 동안 probe 가 끝났다"
  fi
  touch "$C/release"; wait "$hp"; wait "$pp"; rp=$?
  [ "$rp" = 0 ] || why="$why · $label: 푼 뒤 exit $rp($(tail -1 "$C/held.out"))"
  [ "$(rows "$C/plan.md")" = "A Z" ] || why="$why · $label: 푼 뒤 행 '$(rows "$C/plan.md")'(기대 'A Z')"
}
held_run "전체"
held_run "--only" --only A
# 잠금 파일을 열 수 없다(그 자리가 폴더) — exit 2 · 원본 그대로
printf '%s\n' "$SEED" > "$REC"; cp "$REC" "$C/seed.bak"; mv "$LOCK" "$LOCK.f" 2>/dev/null; mkdir -p "$LOCK"
python3 "$GC" --baseline-probe "$C/plan.md" > "$C/dir.out" 2>&1; rd=$?
[ "$rd" = 2 ] && cmp -s "$REC" "$C/seed.bak" || why="$why · 잠금 불가: exit $rd(기대 2) · 원본 $(cmp -s "$REC" "$C/seed.bak" && echo 그대로 || echo 바뀜)"
rmdir "$LOCK"
# 앞 기록이 깨졌다 — 전체 탐침도 exit 2 · 원본 그대로
printf '{\n' > "$REC"; cp "$REC" "$C/seed.bak"
python3 "$GC" --baseline-probe "$C/plan.md" > "$C/bad.out" 2>&1; rb=$?
[ "$rb" = 2 ] && cmp -s "$REC" "$C/seed.bak" || why="$why · 깨진 앞 기록: exit $rb(기대 2) · 원본 $(cmp -s "$REC" "$C/seed.bak" && echo 그대로 || echo 바뀜)"
if [ -z "$why" ]; then ok baseline-lock-required; else no baseline-lock-required "${why# · }"; fi

echo
if [ "$FAILN" -eq 0 ]; then echo "gates-lock-baseline: PASS"; exit 0; fi
echo "gates-lock-baseline: FAIL (${FAILN}셀)"; exit 1
