#!/bin/bash
# gpt-cli: none — health-check 를 --block gate-selftest · --block stop-hook 으로만 부른다(§4.5 에 닿지 않는다)
# health-check 2.5 게이트 self-test 실패 상세 판정 (F-394) — 실패하면 '아래 상세' 가 가리키는 FAIL 줄이 실제로 찍힌다.
# health-check 2.6 Stop hook 계약 — self-test 가 exit 0 이어도 끝 줄에 '미실행 N' 이 있으면 비고 앞에 ⚠️ 가 붙는다(표지 ✅ · exit 미반영).
#
# 이전 판은 비고에 '아래 상세' 라고 적고 report_and_exit 는 계약 lint 출력만 찍었다 — 어느 케이스가 깨졌는지 보려면
# gate_check --self-test 를 따로 다시 돌려야 했다. 트리 사본의 manifest 를 두 케이스로 줄이고(빨리 돈다) 한쪽 기대값을 틀리게 바꾼다.
# 종료 훅 self-test 는 이 머신에서 돌릴 수 없는 셀을 미실행으로 따로 세고 exit 0 으로 끝난다 — 표지만 보면 미실행이 통과로 읽힌다.
# 사본의 gate_stop_hook.py 를 끝 줄만 찍는 가짜로 바꿔(진짜는 오래 돌고 끝 줄이 머신마다 다르다) 두 끝 줄을 돌린다.
# 셀:
#   f394-gate-fail-lines-shown   기대값이 틀린 사본 → exit 1 · '── 실패 상세 ──' 아래에 그 케이스의 FAIL 줄
#   f394-gate-pass-no-detail     그대로인 사본 → 실패 상세 절이 없다(짝 — 상세가 늘 찍히면 위 셀이 헛돈다)
#   stop-hook-unrun-visible      끝 줄 '… 3/3 passed · 미실행 1' · exit 0 → ✅ 행 · 비고가 '⚠️ <끝 줄> — 이 머신에서 돌리지 못한 셀(…)' · exit 2
#   stop-hook-plain-no-warn      끝 줄 '… 3/3 passed' · exit 0 → ✅ 행 · 비고 = 그 끝 줄 그대로(짝 — ⚠️ 가 늘 붙으면 위 셀이 헛돈다)
#   f1041-summary-four-states    총평 함수(report_and_exit) 본문을 이 트리에서 뽑아 합성 행 네 상태로 부른다 — exit · 실패 상세 · lint 전체 출력 ·
#                                '추가로 실패' 줄 수가 미실행만 2:1:0:0:0 · 실패만 1:1:1:1:0 · 통과 0:0:0:0:0 · 실패+미실행 2:1:1:1:1
#   f1037-validate-needs-cli     fz-guard 묶음 함수(chk_fz_guard)를 뽑아 가짜 훅 · 가짜 validate 로 부른다 — PATH 에 claude 가 없으면
#                                validate 행 UNRUN · 미실행 1 · self-test · allowlist 행 0 / 가짜 claude 가 있으면 validate 행 0 · 미실행 0
# exit: 0 전건 통과 · 1 단언 실패 · 3 준비 실패
set -uo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TREE="$(cd "$HERE/../../../.." && pwd)"
[ -f "$TREE/scripts/health-check.sh" ] || { echo "SETUP health-check.sh 없음: $TREE"; exit 3; }
command -v python3 >/dev/null 2>&1 || { echo "SETUP python3 부재"; exit 3; }

TMP="$(mktemp -d "${TMPDIR:-/tmp}/fz-gate-fail-detail.XXXXXX")" || { echo "SETUP 임시 폴더 실패"; exit 3; }
trap 'rm -rf "$TMP"' EXIT

copy() {   # $1=사본 폴더 · $2=틀리게 바꿀지(1/0)
  mkdir -p "$1/tests/fixtures" "$1/guides" "$1/skills" || return 1
  cp -R "$TREE/scripts" "$1/scripts" && cp -R "$TREE/tests/fixtures/gates" "$1/tests/fixtures/gates" || return 1
  python3 - "$1/tests/fixtures/gates/manifest.json" "$2" <<'PY'
import json, sys
p, broken = sys.argv[1], sys.argv[2] == "1"
d = json.load(open(p, encoding="utf-8"))
d["cases"] = d["cases"][:2]
if broken:
    d["cases"][0]["expect"]["exit"] = 0 if d["cases"][0]["expect"]["exit"] != 0 else 1
json.dump(d, open(p, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
print(d["cases"][0]["id"])
PY
}

fail=0
BAD_ID="$(copy "$TMP/bad" 1)" || { echo "SETUP 사본 준비 실패(bad)"; exit 3; }
copy "$TMP/good" 0 >/dev/null || { echo "SETUP 사본 준비 실패(good)"; exit 3; }

out="$(bash "$TMP/bad/scripts/health-check.sh" --block gate-selftest 2>&1)"; rc=$?
detail="$(printf '%s\n' "$out" | sed -n '/^── 실패 상세 ──$/,$p')"
if [ "$rc" -eq 1 ] && printf '%s\n' "$detail" | grep -Eq "^ *FAIL $BAD_ID"; then
  echo "PASS  f394-gate-fail-lines-shown"
else
  echo "FAIL  f394-gate-fail-lines-shown  — exit $rc · 상세: $(printf '%s' "$detail" | tr '\n' '|' | cut -c1-200) · 출력 끝: $(printf '%s' "$out" | tail -2 | tr '\n' '|')"; fail=$((fail + 1))
fi

out="$(bash "$TMP/good/scripts/health-check.sh" --block gate-selftest 2>&1)"; rc=$?
if [ "$rc" -eq 2 ] && ! printf '%s\n' "$out" | grep -q '^── 실패 상세 ──$'; then
  echo "PASS  f394-gate-pass-no-detail"
else
  echo "FAIL  f394-gate-pass-no-detail  — exit $rc · 출력 끝: $(printf '%s' "$out" | tail -3 | tr '\n' '|')"; fail=$((fail + 1))
fi

# 2.6 — 가짜 종료 훅: $1 = stderr 줄(빈 값이면 없음) · $2 = 끝 줄. 인자와 무관하게 exit 0
fake_hook() {
  { echo 'import sys'
    [ -n "$1" ] && printf 'print(%s, file=sys.stderr)\n' "'$1'"
    printf 'print(%s)\n' "'$2'"; } > "$TMP/good/scripts/gate_stop_hook.py"
}
HOOK_ROW='✅ Stop hook 계약 | 0 | '

fake_hook '  NOT RUN plugin-hook-macos-guard: 합성 사유 — 이 머신에서는 돌릴 수 없다 (⛔ 통과 아님)' 'stop-hook self-test 3/3 passed · 미실행 1'
out="$(bash "$TMP/good/scripts/health-check.sh" --block stop-hook 2>&1)"; rc=$?
if [ "$rc" -eq 2 ] && printf '%s\n' "$out" | grep -qF "${HOOK_ROW}⚠️ stop-hook self-test 3/3 passed · 미실행 1 — 이 머신에서 돌리지 못한 셀(통과 아님 · exit 에 미반영"; then
  echo "PASS  stop-hook-unrun-visible"
else
  echo "FAIL  stop-hook-unrun-visible  — exit $rc · 행: $(printf '%s\n' "$out" | grep -F 'Stop hook 계약' | head -1) · 출력 끝: $(printf '%s' "$out" | tail -2 | tr '\n' '|')"; fail=$((fail + 1))
fi

fake_hook '' 'stop-hook self-test 3/3 passed'
out="$(bash "$TMP/good/scripts/health-check.sh" --block stop-hook 2>&1)"; rc=$?
if [ "$rc" -eq 2 ] && printf '%s\n' "$out" | grep -qxF "${HOOK_ROW}stop-hook self-test 3/3 passed"; then
  echo "PASS  stop-hook-plain-no-warn"
else
  echo "FAIL  stop-hook-plain-no-warn  — exit $rc · 행: $(printf '%s\n' "$out" | grep -F 'Stop hook 계약' | head -1) · 출력 끝: $(printf '%s' "$out" | tail -2 | tr '\n' '|')"; fail=$((fail + 1))
fi

# wave2 S17(F-1041) — 미실행만 남은 상태에 lint 제목 · '추가로 실패' 줄이 새거나 실패+미실행에서 빠져도 위 셀들은 모른다(--block 은 늘 exit 2).
#   총평 함수 하나가 판정하므로 그 본문을 뽑아 합성 행으로 부른다. 첫 인자(부분 실행 표지)를 주면 통과 기록을 쓰지 않는다
RAE_SRC="$(sed -n '/^report_and_exit() {/,/^}$/p' "$TREE/scripts/health-check.sh")"
[ -n "$RAE_SRC" ] || { echo "SETUP report_and_exit 본문을 뽑지 못했다"; exit 3; }
rae() {
  ( eval "$RAE_SRC"; machine_load() { :; }
    ROOT="$TMP"; STEP_NARROW=1; SKIP_N=0; NAMES=(zz-a zz-b); NOTES=(n1 n2); LINT_OUT="LINT-BODY-MARK"; DETAIL_OUT=$'  zz-b: FAIL planted-detail\n'
    case "$1" in
      unrun) CODES=(0 UNRUN); UNRUN=1 ;;
      fail) CODES=(0 1); UNRUN=0 ;;
      pass) CODES=(0 0); UNRUN=0 ;;
      both) CODES=(1 UNRUN); UNRUN=1 ;;
    esac
    report_and_exit "부분 실행 표지(시험)" ) 2>&1
}
rae_got() { local o rc; o="$(rae "$1")"; rc=$?
  printf '%s:%s:%s:%s:%s' "$rc" "$(printf '%s\n' "$o" | grep -c '^── 실패 상세 ──$')" "$(printf '%s\n' "$o" | grep -c '^── 계약 lint 전체 출력 ──$')" \
    "$(printf '%s\n' "$o" | grep -c '^LINT-BODY-MARK$')" "$(printf '%s\n' "$o" | grep -c '^⛔ 추가로 실패한 검사도 있다$')"; }
got="unrun=$(rae_got unrun) fail=$(rae_got fail) pass=$(rae_got pass) both=$(rae_got both)"
if [ "$got" = "unrun=2:1:0:0:0 fail=1:1:1:1:0 pass=0:0:0:0:0 both=2:1:1:1:1" ]; then
  echo "PASS  f1041-summary-four-states"
else
  echo "FAIL  f1041-summary-four-states  — 실제 $got · 기대 unrun=2:1:0:0:0 fail=1:1:1:1:0 pass=0:0:0:0:0 both=2:1:1:1:1"; fail=$((fail + 1))
fi

# wave2 S17(F-1037) — validate 결과가 이 머신에 claude 가 깔렸는지에 달려 있어, 없을 때 미실행으로 남는지를 어느 셀도 고정하지 않았다
FG_SRC="$(sed -n '/^chk_fz_guard() {/,/^}$/p' "$TREE/scripts/health-check.sh")"
[ -n "$FG_SRC" ] || { echo "SETUP chk_fz_guard 본문을 뽑지 못했다"; exit 3; }
FG="$TMP/fg"; FGH="$FG/mods/fz-guard/hooks"; mkdir -p "$FGH" "$FG/scripts" "$FG/modules" "$TMP/fakebin" || { echo "SETUP 가짜 트리 실패"; exit 3; }
# 가짜 훅 경로를 디렉터리 변수로 쓴다 — 전체 경로 낱말을 적으면 선택기가 진짜 guard.py 를 이 러너 묶음에 넣고(경로 낱말 = 부름),
# 그 self-test 표에 든 docs 글롭 문자열 때문에 docs 아래 문서 변경마다 이 health 러너가 골라진다(select prints-selection 재귀 단언)
printf 'import sys\nprint("allowlist ok" if len(sys.argv) > 2 else "fake self-test 1/1 passed")\n' > "$FGH/guard.py"   # 인자 수로 가른다(플래그 낱말을 러너에 두면 배선 검사가 모드로 읽는다)
printf 'echo "validate ok"\n' > "$FG/scripts/plugin_validate.sh"
printf '#!/bin/sh\nexit 0\n' > "$TMP/fakebin/claude"; chmod +x "$TMP/fakebin/claude"
NOCLI_PATH="$(printf '%s' "$PATH" | tr ':' '\n' | while IFS= read -r d; do [ -n "$d" ] && [ ! -x "$d/claude" ] && printf '%s:' "$d"; done)"
fg_rows() {   # $1 = PATH — 행 '<이름>=<코드>' 를 이름 순으로 잇고 끝에 unrun=<N>
  ( eval "$FG_SRC"; ROOT="$FG"; UNRUN=0
    record() { printf '%s=%s\n' "$1" "$2"; }; record3() { printf '%s=%s\n' "$1" "$2"; }
    PATH="$1"; chk_fz_guard; printf 'unrun=%s\n' "$UNRUN" ) 2>&1 | tr '\n' ' '
}
got_no="$(fg_rows "$NOCLI_PATH")"; got_yes="$(fg_rows "$TMP/fakebin:$NOCLI_PATH")"
want_no="fz-guard validate=UNRUN fz-guard self-test=0 fz-guard allowlist=0 unrun=1 "
want_yes="fz-guard validate=0 fz-guard self-test=0 fz-guard allowlist=0 unrun=0 "
if [ "$got_no" = "$want_no" ] && [ "$got_yes" = "$want_yes" ]; then
  echo "PASS  f1037-validate-needs-cli"
else
  echo "FAIL  f1037-validate-needs-cli  — claude 없음: '$got_no' (기대 '$want_no') · 있음: '$got_yes' (기대 '$want_yes')"; fail=$((fail + 1))
fi

echo "$fail 건 실패"
[ "$fail" -eq 0 ] || exit 1
echo "GATE_FAIL_DETAIL_OK"
