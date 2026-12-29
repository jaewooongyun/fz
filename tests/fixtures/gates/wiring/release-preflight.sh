#!/bin/bash
# check_release_sync.sh 의 ④-0′ 출하 선검사 · ④ health-check 블록을 글자 그대로 뽑아 스텁 트리에서 돌린다(F-978 · F-980)
#   전체 검사를 '돌지 않았다' 는 출력 문구가 아니라 스텁이 호출마다 쌓는 표지 수로 잰다 — 선검사 · 전체 호출 표지를 따로 둔다
set -u
S="${FZ_IMPL_ROOT:?FZ_IMPL_ROOT 가 비었다}/scripts/check_release_sync.sh"
BLOCK=$(awk '/^# ④-0′ 출하 선검사/{p=1} p{print} p && /^rm -f "\$HLOG\.delta"$/{exit}' "$S")
case "$BLOCK" in *fz-release-preflight*"bash scripts/health-check.sh --preflight"*'rm -f "$HLOG.delta"') ;;
  *) echo "④-0′ · ④ 블록을 찾지 못했다"; exit 1 ;; esac
W=$(mktemp -d) || exit 1
trap 'rm -rf "$W"' EXIT
mkdir -p "$W/tree/scripts" "$W/bin" || exit 1
cat > "$W/tree/scripts/health-check.sh" <<'STUB'
if [ "${1:-}" = --preflight ]; then
  echo pf >> "$MARK/pf"; ls "$TMPDIR"/fz-release-preflight.* 2>/dev/null | wc -l | tr -d ' ' >> "$MARK/pf-logs"
  echo "MACHINE-LOAD load=1 cores=1 elapsed=1s"; exit "${PFX:-0}"
fi
echo full >> "$MARK/full"; [ -z "${OLDEST:-}" ] || echo "REUSED-OLDEST $OLDEST"; exit 0
STUB
cat > "$W/tree/scripts/health_select.py" <<'STUB'
import os, sys
if "DELTA" not in os.environ:
    sys.exit(1)
if "--record-pass" in sys.argv:
    open(os.environ["MARK"] + "/recorded", "w").write(" ".join(sys.argv[3:]))
else:
    print("PLAN delta base=x file=f" + (" at=" + os.environ["BASE"] if os.environ.get("BASE") else ""))
STUB
printf '#!/bin/bash\ncase "$*" in *fz-release-preflight*) [ -n "${MKFAIL:-}" ] && exit 1 ;; esac\nexec /usr/bin/mktemp "$@"\n' > "$W/bin/mktemp" && chmod +x "$W/bin/mktemp" || exit 1
n() { [ -f "$1" ] && grep -c . "$1" || echo 0; }
# scenario <이름> <선검사 exit> <mktemp 실패 1|빈칸> <선검사 호출 수> <전체 호출 수> <남는 선검사 로그 수> <출력에 있어야 할 글자>
scenario() {
  rm -rf "$W/mark" "$W/tmp"; mkdir "$W/mark" "$W/tmp" || exit 1
  local out
  out=$(cd "$W/tree" && BLOCK="$BLOCK" MARK="$W/mark" TMPDIR="$W/tmp" PFX="$2" MKFAIL="$3" PATH="$W/bin:$PATH" bash -c '
    note() { echo "NOTE $1"; }; unrun_note() { echo "UNRUN $1"; }; finish() { echo FINISH; exit 0; }
    ROOT_DIR=$PWD; HLOG=$(/usr/bin/mktemp "$TMPDIR/hlog.XXXXXX") || exit 9
    eval "$BLOCK"; echo END' 2>&1)
  local pf full left
  pf=$(n "$W/mark/pf"); full=$(n "$W/mark/full"); left=$(ls "$W/tmp"/fz-release-preflight.* 2>/dev/null | grep -c .)
  [ "$pf" = "$4" ] && [ "$full" = "$5" ] && [ "$left" = "$6" ] && case "$out" in *"$7"*) true ;; *) false ;; esac \
    || { printf '%s: 선검사 %s · 전체 %s · 남은 로그 %s (기대 %s · %s · %s)\n%s\n' "$1" "$pf" "$full" "$left" "$4" "$5" "$6" "$out"; exit 1; }
}
scenario log-mktemp-fail 0 1 0 0 0 "UNRUN 출하 선검사 로그 임시 파일을 만들지 못했다"
scenario pass 0 "" 1 1 0 "health-check exit 0"
[ "$(cat "$W/mark/pf-logs")" = 1 ] || { echo "pass: 선검사 도는 동안 로그 파일이 없었다"; exit 1; }
scenario fail 1 "" 1 0 1 "NOTE 출하 선검사 실패"
scenario unrun 2 "" 1 0 1 "UNRUN 출하 선검사 exit 2"
# 차이만 돈 통과의 시각 — 조상 통과와 점검이 다시 쓴 러너 가운데 가장 이른 실행 시각으로 적는다(F-1101) · <조상>:<다시 쓴 러너>:<적을 값>
for c in "::" ":123:123" "99:123:99" "99::99" "1000:123:123"; do
  IFS=: read -r b o want <<< "$c"
  DELTA=1 BASE=$b OLDEST=$o scenario "delta-$c" 0 "" 1 1 0 "health-check 차이만"
  [ "$(cat "$W/mark/recorded")" = "--via delta${want:+ --at $want}" ] || { echo "delta-$c: 기록 인자 $(cat "$W/mark/recorded")"; exit 1; }
done
echo PREFLIGHT_WIRING_OK
