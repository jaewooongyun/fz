#!/bin/bash
# modes: default caller=health
# leak-zero-lint — 누수 0 셀의 양성 대조 규칙(경로를 싣는 입력마다 미끼 대조 하나 · 대조 수 ≥ 입력 수)을 판정하는 공용 도우미
#   shim_leak_zero_check(../_shim/shim_env.sh)가 위반 셀을 잡는지와, iso-wrapper 러너의 artifacts-no-real-path 셀이 그 도우미를 부르는지 본다.
#   도우미 함수만 부른다 — GPT CLI · 래퍼 · 홈 파일을 쓰지 않는다(shim_env_setup 도 부르지 않는다).
# 셀(판정 줄은 줄 전체 `CELL <이름> PASS|FAIL` · 실패 사유는 다음 줄 `DETAIL <이름> …`):
#   caught       입력 2 · 대조 1 → 도우미가 `CELL <셀>-controls FAIL` · `DETAIL <셀>-controls …` 두 줄을 내고 1
#   not-caught   입력 2 · 대조 2 → 0 · 출력 없음
#   no-inputs    입력 0 · 대조 0 → 1(판정할 입력이 없는 셀은 통과가 아니다)
#   wired        iso-wrapper/run.sh 가 주석 밖에서 도우미를 source 하고, artifacts-no-real-path 셀 본문(주석 밖)이
#                `shim_leak_zero_check artifacts-no-real-path` 를 부른다
# 끝 — 전부 PASS 면 마지막 줄 LEAK_ZERO_LINT_OK
# exit: 0 전건 통과 · 1 단언 실패 · 3 준비 실패
set -u
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)" || { echo "SETUP 러너 경로 해석 실패"; exit 3; }
[ $# -eq 0 ] || { echo "SETUP 인자를 받지 않는다"; exit 3; }
. "$HERE/../_shim/shim_env.sh" || { echo "SETUP 공용 shim 도우미(../_shim/shim_env.sh)를 읽지 못했다"; exit 3; }
type shim_leak_zero_check >/dev/null 2>&1 || { echo "SETUP 공용 shim 도우미에 shim_leak_zero_check 가 없다"; exit 3; }
IW="$HERE/../iso-wrapper/run.sh"
[ -f "$IW" ] || { echo "SETUP iso-wrapper 러너가 없다"; exit 3; }

fail=0
verdict() {   # $1=셀 · $2=실패 사유(빈 값 = 통과)
  if [ -z "$2" ]; then echo "CELL $1 PASS"; else echo "CELL $1 FAIL"; echo "DETAIL $1 $2"; fail=$((fail + 1)); fi
}
lz() {   # $1=입력 수 · $2=대조 수 → OUT(도우미 stdout) · RC
  OUT="$(shim_leak_zero_check lz-cell "$1" "$2")"; RC=$?
}
has_line() { printf '%s\n' "$OUT" | grep -qx -- "$1"; }
has_head() { printf '%s\n' "$OUT" | grep -q -- "^$1"; }

# caught — 대조 하나 · 입력 둘(한 입력의 바늘 0 은 판정할 수 없다)
lz 2 1; why=""
[ "$RC" = 1 ] || why="rc=$RC(기대 1)"
has_line "CELL lz-cell-controls FAIL" || why="${why:+$why · }FAIL 줄 없음"
has_head "DETAIL lz-cell-controls inputs=2 controls=1 " || why="${why:+$why · }DETAIL 줄 없음"
verdict caught "$why"

# not-caught — 입력마다 대조 하나
lz 2 2; why=""
[ "$RC" = 0 ] || why="rc=$RC(기대 0)"
[ -z "$OUT" ] || why="${why:+$why · }통과인데 출력이 있다"
verdict not-caught "$why"

# no-inputs — 입력 0 은 빈 판정이다
lz 0 0; why=""
[ "$RC" = 1 ] || why="rc=$RC(기대 1)"
has_line "CELL lz-cell-controls FAIL" || why="${why:+$why · }FAIL 줄 없음"
verdict no-inputs "$why"

# wired — iso-wrapper 가 도우미를 source 하고 artifacts-no-real-path 셀 본문이 도우미를 부른다(주석 줄은 세지 않는다)
why=""
grep -v '^[[:space:]]*#' "$IW" | grep -q '^\. "\$HERE/\.\./_shim/shim_env\.sh"' || why="iso-wrapper 가 공용 shim 도우미를 source 하지 않는다"
n="$(sed -n '/^cell_artifacts_no_real_path() {$/,/^}$/p' "$IW" | grep -v '^[[:space:]]*#' | grep -c 'shim_leak_zero_check artifacts-no-real-path ')"
[ "$n" -ge 1 ] 2>/dev/null || why="${why:+$why · }artifacts-no-real-path 셀 본문이 shim_leak_zero_check 를 부르지 않는다(${n:-0}건)"
verdict wired "$why"

[ "$fail" -eq 0 ] || exit 1
echo "LEAK_ZERO_LINT_OK"
exit 0
