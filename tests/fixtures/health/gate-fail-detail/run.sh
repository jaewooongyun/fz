#!/bin/bash
# gpt-cli: none — health-check 를 --block · --preflight 로만 부르고, 전체 실행은 시작 줄 뒤 사전조건에서 멈추게 한다(§4.5 에 닿지 않는다)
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
#                                validate 행 UNRUN · 미실행 1 · self-test 행 0 / 가짜 claude 가 있으면 validate 행 0 · 미실행 0
#   f1222-rows-line-in-table-only  총평 함수의 HEALTH-ROWS 줄 = 표 행 수 — 비고가 ✅ 로 시작하는 줄을 품고 총평 ✅ 줄이 뒤따라도 그대로다
#   f1281-static-lint-in-preflight 이름이 lint · check 인 스크립트를 트리에 대고 부르는 자리와 표의 행을 적는 자리(이름 무관)는 @preflight 함수 안에만 있다 —
#                                밖이면 아래 두 사유 표에 있어야 한다 · 표지를 뺀 사본 · 인라인으로 옮긴 사본에서는 이 대조가 그 스크립트 · 그 행을 든다
#   f1309-model-lint-other-count 모델 · effort 누락과 fable 수 어긋남이 겹친 트리 → 그 행이 위반 문장 둘 + '외 2건'(끝의 위치 줄이나 요약 줄이 아니다)
#   preflight-rows-three-way     검사기가 `UNRUN` + exit 2 로 끝나면 미실행 · self-test 가 실패하면 본 검사를 돌지 않고 미실행이고 비고가 실패 셀을 옮긴다(요약 줄은 세지 않는다)
#   f1281-readers-violation-preflight · f1282-worktree-leak-preflight · f1309-other-violations-count
#                                git 사본 하나에 판독기 키 낱말 스크립트 · 허용 밖 메일 꼴(추적 파일 한 줄 · 새 파일 본문 · 새 파일 이름) · 상한 넘는 스킬 둘을 심고 선검사 한 번 —
#                                세 행이 ⛔ · exit 1 · 상한 행에 '외 N건'(N = 측정기 FAIL 줄 − 1) · 출력 어디에도 식별자 원문이 없다 · core.splitIndex 여도 .git 이 그대로다. 심기 전에는 세 행이 ✅ 다
#   worktree-leak-binary-and-broken-git  누수 행 함수를 뽑아 부른다 — .git 없음 = 해당 없음 · 미추적 PNG = 통과 + ⚠️ · 손상된 .git · 판정 줄 없이 죽은 도구 = 미실행
#   f966-parallel-rows-in-order-and-dead-row  선검사는 함께 돌아도 표지 순서 · 글자 그대로 모이고 결과 없이 죽은 검사는 미실행 행이 된다
#   f1199-gate-manifest-only-step  게이트 fixture 목록만 바꾼 Step(--step) — 선택기의 step-static 줄을 셸이 받아 '출처 최신성' 행이 실제로 돌고(낡은 셀 수를
#                                심어 ⛔) Step 표지로 끝난다. 사본은 선택 블록과 그 행만 남긴다(회귀 오라클 · GPT CLI 를 부르는 절을 돌지 않게)
#   f1317-dirty-full-run-note    새 파일 하나를 둔 git 사본에서 전체 실행을 시작하면 표보다 먼저 '이 통과는 기록되지 않는다' 줄 · 깨끗하면(짝) 없다 · 선검사도 없다
#   f1285-overlap-start-line     무관한 가짜 러너가 도는 동안 시작하면 HEALTH-OVERLAP 줄(세는 규칙과 조용한 짝은 health_select.py 자가 시험)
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
fnsrc() { sed -n "/^$1() {/,/^}\$/p" "$TREE/scripts/health-check.sh"; }
RAE_SRC="$(fnsrc report_and_exit)"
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
FG_SRC="$(fnsrc chk_fz_guard)
$(fnsrc viol)"
[ -n "$(fnsrc chk_fz_guard)" ] && [ -n "$(fnsrc viol)" ] || { echo "SETUP chk_fz_guard · viol 본문을 뽑지 못했다"; exit 3; }
FG="$TMP/fg"; FGH="$FG/mods/fz-guard/hooks"; mkdir -p "$FGH" "$FG/scripts" "$FG/modules" "$TMP/fakebin" || { echo "SETUP 가짜 트리 실패"; exit 3; }
# 가짜 훅 경로를 디렉터리 변수로 쓴다 — 전체 경로 낱말을 적으면 선택기가 진짜 guard.py 를 이 러너 묶음에 넣고(경로 낱말 = 부름),
# 그 self-test 표에 든 docs 글롭 문자열 때문에 docs 아래 문서 변경마다 이 health 러너가 골라진다(select prints-selection 재귀 단언)
printf 'print("fake self-test 1/1 passed")\n' > "$FGH/guard.py"
printf 'echo "validate ok"\n' > "$FG/scripts/plugin_validate.sh"
printf '#!/bin/sh\nexit 0\n' > "$TMP/fakebin/claude"; chmod +x "$TMP/fakebin/claude"
NOCLI_PATH="$(printf '%s' "$PATH" | tr ':' '\n' | while IFS= read -r d; do [ -n "$d" ] && [ ! -x "$d/claude" ] && printf '%s:' "$d"; done)"
fg_rows() {   # $1 = PATH — 행 '<이름>=<코드>' 를 이름 순으로 잇고 끝에 unrun=<N>
  ( eval "$FG_SRC"; ROOT="$FG"; UNRUN=0
    record() { printf '%s=%s\n' "$1" "$2"; }; record3() { printf '%s=%s\n' "$1" "$2"; }
    PATH="$1"; chk_fz_guard; printf 'unrun=%s\n' "$UNRUN" ) 2>&1 | tr '\n' ' '
}
got_no="$(fg_rows "$NOCLI_PATH")"; got_yes="$(fg_rows "$TMP/fakebin:$NOCLI_PATH")"
want_no="fz-guard validate=UNRUN fz-guard self-test=0 unrun=1 "
want_yes="fz-guard validate=0 fz-guard self-test=0 unrun=0 "
if [ "$got_no" = "$want_no" ] && [ "$got_yes" = "$want_yes" ]; then
  echo "PASS  f1037-validate-needs-cli"
else
  echo "FAIL  f1037-validate-needs-cli  — claude 없음: '$got_no' (기대 '$want_no') · 있음: '$got_yes' (기대 '$want_yes')"; fail=$((fail + 1))
fi

# F-1222 — 노트가 옮겨 적는 수. 비고 하나가 '✅ …' 줄을 품게 하고 총평 뒤에도 ✅ 줄을 더 붙인다
rows_out="$( ( eval "$RAE_SRC"; machine_load() { :; }
  ROOT="$TMP"; STEP_NARROW=1; SKIP_N=0; UNRUN=0; LINT_OUT=""; DETAIL_OUT=""
  NAMES=(zz-a zz-b zz-c); CODES=(0 0 0); NOTES=(n1 $'첫 줄\n✅ 표 밖 줄' n3); report_and_exit "표지(시험)" ) 2>&1; echo "✅ 뒤에 붙은 줄")"
got="$(printf '%s\n' "$rows_out" | grep '^HEALTH-ROWS ')|$(printf '%s\n' "$rows_out" | grep -c '^✅')|$(rae fail | grep '^HEALTH-ROWS ')|$(rae both | grep '^HEALTH-ROWS ')"
if [ "$got" = "HEALTH-ROWS rows=3 pass=3 other=0|6|HEALTH-ROWS rows=2 pass=1 other=1|HEALTH-ROWS rows=2 pass=0 other=2" ]; then
  echo "PASS  f1222-rows-line-in-table-only"
else
  echo "FAIL  f1222-rows-line-in-table-only  — $got"; fail=$((fail + 1))
fi

# F-1281 — 선검사 밖에서 도는 lint · check 호출 = 표의 사유. 이름은 나눠 적지 않는다(이 표가 계약이다)
if python3 - "$TREE/scripts/health-check.sh" <<'PY'
import re, sys
src = open(sys.argv[1], encoding="utf-8").read()
OUTSIDE = {   # 선검사 밖에 두는 사유
    "check-gpt-flags.sh": "GPT CLI 를 부른다",
    "check_loaded_version.py": "이 트리가 아니라 사용자 로드본을 본다",
    "check_quality_fixtures.py": "합성 저장소를 되살려 5초 넘게 걸린다",
    "check_project_rules.py": "합성 저장소를 되살려 3초 넘게 걸린다",
}
ROWS = {   # 선검사 밖에서 적는 행의 사유 — 새 절을 전체 흐름에 바로 적으면 여기서 걸린다: @preflight 함수로 만들거나 사유를 적는다
    "자가 시험만 돈다(이 트리의 위반을 재지 않는다)": [
        "게이트 self-test", "Stop hook 계약", "바뀐 스크립트 self-test (${st#scripts/})", "fz-plan 기계 작업 $PS", "A/B 원장 판정기", "레지스트리 도구 self-test ($FS)",
        "문맥 미열람 인용 검출기 self-test", "토크나이저 · 적대 기록 self-test ($TS)", "Workflow 계측기 self-test", "plan 계약 왕복", "릴리즈 동기 self-test",
        "범위 census self-test", "baseline 동결기 self-test", "하네스 계측기 self-test", "fz-guard self-test", "fz-compact guard"],
    "앞서야 하는 자가 시험이나 합성 저장소 복원이 3초를 넘는다": ["품질 fixture 계약", "프로젝트 규칙 색인", "결정론 병합 review_merge"],
    "러너를 돈다(수십 분)": ["회귀 오라클", "회귀 오라클 미실행", "하네스 러너 재사용"],
    "GPT CLI · Claude CLI 를 부른다": ["gpt 플래그 호환성", "plugin validate", "fz-compact validate", "fz-compact test", "fz-guard validate"],
    "이 트리가 아니라 사용자 상태 · 저장소 밖 기록을 본다": ["게이트 원장 상태", "GPT 스킬 링크", "로드본 대조", "비교 실험 경과일 (INFO)", "정적 부하 추세"],
    "막지 않는 정보 행 — 실패로 끝나는 값이 없다": ["baseline manifest 실재"],
    "같은 실행의 다른 행이 다 있어야 답이 나온다": ["mods 전수 등록"],
    "선검사 행을 모으다 결과가 없는 검사를 적는다": ["$fn"],
}
ROW = re.compile(r'\b(?:record3?|self_ok)\s+"([^"]+)"')
CALL = re.compile(r"scripts/((?:lint|check)[-_][\w-]+\.(?:py|sh|js))([^|)\n]*)")

def lines(text):
    body = re.sub(r"^chk_\w+\(\) \{.*@preflight.*\n(?:.*\n)*?\}$", "", text, flags=re.M)
    return [ln for ln in body.split("\n") if not ln.lstrip().startswith("#")]

def outside(text):
    return {m[1] for ln in lines(text) for m in CALL.finditer(ln) if "--self-test" not in m[2]}

def rows(text):
    return {m[1] for ln in lines(text) for m in ROW.finditer(ln)} - {"$1"}

def inlined(text, name):   # 함수를 지우고 그 본문을 호출 자리에 붙인 사본
    f = re.search(rf"^{name}\(\) \{{.*\n((?:.*\n)*?)\}}$", text, re.M)
    return text.replace(f[0], "").replace(f"\n{name}\n", "\n" + f[1]) if f else text

got, got_rows, why = outside(src), rows(src), [n for names in ROWS.values() for n in names]
unmarked = outside(src.replace("chk_readers() {   # @preflight", "chk_readers() {", 1)) - got
inline = outside(inlined(src, "chk_model_explicit")) - got
unmarked_row = rows(src.replace("chk_guard_allowlist() {   # @preflight", "chk_guard_allowlist() {", 1)) - got_rows
inline_row = rows(inlined(src, "chk_stage_signatures")) - got_rows
bad = {"표에 없는 바깥 호출": sorted(got - set(OUTSIDE)), "낡은 사유": sorted(set(OUTSIDE) - got),
       "표지 뺀 사본": sorted(unmarked ^ {"lint_readers.py"}), "인라인 사본": sorted(inline ^ {"lint-model-explicit.sh"}),
       "사유 없는 바깥 행": sorted(got_rows - set(why)), "낡은 행 사유": sorted(set(why) - got_rows) + sorted({n for n in why if why.count(n) > 1}),
       "표지 뺀 사본의 행": sorted(unmarked_row ^ {"fz-guard allowlist"}), "인라인 사본의 행": sorted(inline_row ^ {"텔레메트리 스테이지 서명"})}
bad = {k: v for k, v in bad.items() if v}
print(bad or "", end="\n" if bad else "")
sys.exit(1 if bad else 0)
PY
then echo "PASS  f1281-static-lint-in-preflight"; else echo "FAIL  f1281-static-lint-in-preflight"; fail=$((fail + 1)); fi

# F-1281 · F-1282 · F-1309 · F-1317 · F-1285 — git 사본 하나. 사용자 git 설정 · 규칙 파일을 끊어 결과가 머신과 무관하다
G="$TMP/git"; mkdir -p "$G" "$TMP/empty" || { echo "SETUP 사본 폴더"; exit 3; }
unset FZ_NEUTRALIZE_RULES; export GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_NOSYSTEM=1
(cd "$TREE" && { git ls-files -co --exclude-standard -z 2>/dev/null || find . -type f -print0; } \
  | while IFS= read -r -d '' f; do [ -e "$f" ] && printf '%s\0' "$f"; done | xargs -0 tar cf -) | (cd "$G" && tar xf -) || { echo "SETUP git 사본"; exit 3; }
g() { git -C "$G" -c user.name=t -c user.email=t@example.invalid -c commit.gpgsign=false "$@"; }
g init -q --template="$TMP/empty" && g add -A && g commit -qm base || { echo "SETUP git 사본 커밋"; exit 3; }
pf() { out="$(cd "$G" && bash scripts/health-check.sh --preflight 2>&1)"; rc=$?; }
row() { printf '%s\n' "$out" | grep -E "^(✅|⛔|⏸) $1 "; }
pf; clean="$(row '판독기 공용' | cut -c1-1)$(row '작업 트리 누수' | cut -c1-1)$(row '제약 부하 상한' | cut -c1-1)"
MAIL="$(printf '%s@%s' zzprobe mail-probe.io)"   # 이 러너도 같은 규칙으로 검사받는다 — 식별자 꼴을 글자 그대로 적지 않는다
KEY="human""Turn"
printf '# lint:no-root-anchor — 선검사 시험 탐침(루트를 읽지 않는다)\nX = {"%s": 1}\n' "$KEY" > "$G/scripts/zz_reader_probe.py"
printf '\n%s\n' "$MAIL" >> "$G/README.md"; printf '%s\n' "$MAIL" > "$G/zz-new-note.txt"; printf '깨끗\n' > "$G/zz-$MAIL.txt"   # 이름에만 든 식별자
for s in $(ls "$G/skills" | sed -n '2p;5p'); do printf '\n%06000d\n' 0 >> "$G/skills/$s/SKILL.md"; done
over="$(cd "$G" && python3 scripts/measure_constraint_load.py --ceiling tests/fixtures/constraint-ceiling.json | grep -c '^FAIL')"
g config core.splitIndex true   # 색인을 새로 쓰면 .git 에 sharedindex 파일이 생기는 설정 — 검사가 저장소를 바꾸면 목록이 달라진다
gitdir() { g rev-parse HEAD; find "$G/.git" -type f | sort; cksum < "$G/.git/index"; }
before="$(gitdir)"; pf; after="$(gitdir)"
if [ "$rc" -eq 1 ] && [ "$clean" = "✅✅✅" ] && row '판독기 공용' | grep -q '^⛔ .*zz_reader_probe'; then echo "PASS  f1281-readers-violation-preflight"
else echo "FAIL  f1281-readers-violation-preflight  — exit $rc · 심기 전 '$clean' · $(row '판독기 공용')"; fail=$((fail + 1)); fi
leak_detail="$(printf '%s\n' "$out" | sed -n '/^\[작업 트리 누수\]$/,/^\[\|^$/p')"
if [ "$rc" -eq 1 ] && [ "$clean" = "✅✅✅" ] && row '작업 트리 누수' | grep -q '^⛔ .*README.md:' && printf '%s\n' "$leak_detail" | grep -q 'zz-new-note.txt:1' && printf '%s\n' "$leak_detail" | grep -q '<비공개>.*경로 이름' \
   && ! printf '%s\n' "$out" | grep -qF "$MAIL" && [ "$before" = "$after" ]; then echo "PASS  f1282-worktree-leak-preflight"
else echo "FAIL  f1282-worktree-leak-preflight  — exit $rc · 심기 전 '$clean' · $(row '작업 트리 누수') · 상세 $(printf '%s' "$leak_detail" | tr '\n' '|') · 색인 · 객체 그대로 $([ "$before" = "$after" ] && echo 예 || echo 아니오)"; fail=$((fail + 1)); fi
# 미추적 바이너리는 막지 않고 알린다 · .git 이 깨졌으면 '해당 없음' 이 아니라 미실행이다 · 도구가 판정 줄 없이 죽으면 그 글자를 옮기지 않는다
fn_row() {   # $1 = 트리 · $2 = 검사 함수 — 그 함수가 적는 행 '<코드>|<비고>'
  ( eval "$(sed -n '/^CELL_FAIL=/p;/^last_line() /p' "$TREE/scripts/health-check.sh"; for f in classify record3 viol self_ok "$2"; do fnsrc "$f"; done)"
    ROOT="$1"; UNRUN=0; record() { printf '%s|%s\n' "$2" "$3"; }; detail() { :; }; "$2" ); }
leak_cell() { fn_row "$1" chk_worktree_leak; }
L="$TMP/leak"; mkdir -p "$L/scripts" && cp "$TREE/scripts/leak_rules.py" "$L/scripts/" || { echo "SETUP 누수 사본"; exit 3; }
l0="$(leak_cell "$L")"; git -C "$L" init -q --template="$TMP/empty"; printf '\211PNG\0' > "$L/shot.png"; l1="$(leak_cell "$L")"
printf 'broken\n' > "$L/.git/HEAD"; l2="$(leak_cell "$L")"; printf 'raise SystemExit("%s: 원문")\n' boom > "$L/scripts/leak_rules.py"; l3="$(leak_cell "$L")"
case "$l0#$l1#$l2#$l3" in
  "0|해당 없음"*"#0|LEAK_CLEAN "*"⚠️ NOTE: "*"shot.png"*"#UNRUN|미실행 — UNRUN: "*"#1|⛔ "*"leak_rules.py 가 판정 줄 없이 죽었다(exit 1 · boom)"*) echo "PASS  worktree-leak-binary-and-broken-git" ;;
  *) echo "FAIL  worktree-leak-binary-and-broken-git  — [$l0] [$l1] [$l2] [$l3]"; fail=$((fail + 1)) ;;
esac
if [ "$over" -ge 2 ] && row '제약 부하 상한' | grep -q "^⛔ .*FAIL .* 외 $((over - 1))건"; then echo "PASS  f1309-other-violations-count"
else echo "FAIL  f1309-other-violations-count  — 측정기 FAIL $over 줄 · $(row '제약 부하 상한')"; fail=$((fail + 1)); fi

# F-1309 — 위반 넷(model 1 · effort 2 · fable 수). 이 lint 의 끝 줄은 요약이거나 fable 자리 줄이라 끝 줄만 옮기면 앞 위반이 사라진다
M="$TMP/model"; mkdir -p "$M/scripts" "$M/workflows" && cp "$TREE/scripts/lint-model-explicit.sh" "$M/scripts/" || { echo "SETUP 모델 사본"; exit 3; }
printf "agent('p', { agentType: 'a', effort: 'low' })\nagent('p', { agentType: 'a', model: 'fable' })\nagent('p', { agentType: 'a', model: 'fable' })\n" > "$M/workflows/a.js"
got="$(fn_row "$M" chk_model_explicit)"
case "$got" in "1|⛔ ❌ model 누락: "*"a.js:1 ❌ effort 누락: "*"a.js:2 · 외 2건") echo "PASS  f1309-model-lint-other-count" ;;
  *) echo "FAIL  f1309-model-lint-other-count  — $got"; fail=$((fail + 1)) ;; esac

# 검사기를 가짜로 바꾼 트리 — 미실행(exit 2 + UNRUN)과 자가 시험 실패가 행마다 같은 꼴로 적히는가
S="$TMP/shared"; mkdir -p "$S/scripts" "$S/tests/telemetry" || { echo "SETUP 가짜 검사기"; exit 3; }
for f in check_global_budget check_asset_census check_external_commands; do printf 'print("UNRUN: 잰 대상 0")\nraise SystemExit(2)\n' > "$S/scripts/$f.py"; done
printf 'echo "UNRUN: 잰 대상 0"; exit 2\n' > "$S/scripts/lint-model-explicit.sh"
for f in scripts/lint_diff_parsers scripts/lint_readers scripts/check_g8_style scripts/check_ab_protocol tests/telemetry/stage_signatures_keys; do
  printf 'import pathlib, sys\npathlib.Path(__file__).with_suffix(".n").open("a").write("x")\nprint("PASS  aa\\n  FAIL zz-cell\\nself-test: FAIL (1/2)")\nsys.exit(1)\n' > "$S/$f.py"; done
bad=""
for c in chk_model_baseline chk_global_budget chk_asset_census chk_external_commands; do
  got="$(fn_row "$S" "$c")"; [ "$got" = "UNRUN|미실행 — UNRUN: 잰 대상 0 (⛔ PASS 아님)" ] || bad="$bad [$c $got]"; done
for c in chk_diff_parsers chk_readers chk_style_fixture chk_ab_protocol chk_stage_signatures; do
  got="$(fn_row "$S" "$c")"; [ "$got" = "UNRUN|⛔ 검사기 self-test 실패 — 판정 불가 (  FAIL zz-cell)" ] || bad="$bad [$c $got]"; done
cp "$TREE/scripts/check_g8_style.py" "$S/scripts/"   # 진짜 검사기 — 이 트리에는 견본이 없다
got="$(fn_row "$S" chk_style_fixture)"; case "$got" in "UNRUN|미실행 — UNRUN: fixture 부재: "*) ;; *) bad="$bad [chk_style_fixture $got]" ;; esac
n="$(cat "$S"/scripts/*.n "$S"/tests/telemetry/*.n | wc -c | tr -d ' ')"; [ "$n" = 5 ] || bad="$bad [자가 시험 실패 뒤 본 검사가 돌았다 $n/5]"
if [ -z "$bad" ]; then echo "PASS  preflight-rows-three-way"; else echo "FAIL  preflight-rows-three-way  —$bad"; fail=$((fail + 1)); fi

# F-966 — 함께 돌린 검사의 행은 표지 순서대로 모이고(늦게 끝난 것이 먼저다) 글자 · 상세 · lint 출력이 그대로다. 결과 없이 죽은 검사는 행이 빠지지 않고 미실행이다
got="$( eval "$(sed -n '/^record() /p' "$TREE/scripts/health-check.sh"; fnsrc detail; fnsrc preflight_rows)"
  NAMES=() CODES=() NOTES=() UNRUN=0 DETAIL_OUT="" LINT_OUT="" SKIP_N=0 PREFLIGHT=(chk_contract_lint chk_dead chk_mute chk_cut chk_red)
  chk_contract_lint() { sleep 0.3; LINT_OUT=$'한 줄\n둘 $HOME'; SKIP_N=4; record "계약 가" 0 "'따옴표' \"둘\" \$x \`y\`"; }
  chk_dead() { exit 0; }
  chk_mute() { :; }
  chk_cut() { record "잘림" 0 "끝까지 적지 못했다"; echo() { :; }; }   # 파일 끝을 쓰지 못한 검사
  chk_red() { UNRUN=$((UNRUN + 1)); record "나" UNRUN "멈춤"; record "다" 1 "실패"; detail "다" "상세 글"; false; }
  preflight_rows
  for i in "${!NAMES[@]}"; do printf '%s=%s=%s;' "${NAMES[$i]}" "${CODES[$i]}" "${NOTES[$i]}"; done; printf '%s;%s;%s;%s' "$UNRUN" "$SKIP_N" "$LINT_OUT" "$DETAIL_OUT" )"
want="계약 가=0='따옴표' \"둘\" \$x \`y\`;chk_dead=UNRUN=⛔ 검사가 결과를 남기지 못하고 끝났다 (PASS 아님);chk_mute=UNRUN=⛔ 검사가 결과를 남기지 못하고 끝났다 (PASS 아님);chk_cut=UNRUN=⛔ 검사가 결과를 남기지 못하고 끝났다 (PASS 아님);나=UNRUN=멈춤;다=1=실패;4;4;한 줄"$'\n''둘 $HOME;[다]'$'\n''상세 글'
if [ "$got" = "$want" ]; then echo "PASS  f966-parallel-rows-in-order-and-dead-row"; else echo "FAIL  f966-parallel-rows-in-order-and-dead-row  — $got"; fail=$((fail + 1)); fi

# F-1199 — 셀 하나를 더한 목록만 바꾼 경로로 넘긴다. 남기는 부분: 처음 ~ 선택 블록 · 출처 최신성 호출 한 줄 · 보고
g checkout -q -- . && g clean -fdq || { echo "SETUP Step 사본"; exit 3; }
python3 - "$G" <<'PY' || { echo "SETUP Step 사본"; exit 3; }
import json, pathlib, sys
root = pathlib.Path(sys.argv[1]); m = root / "tests/fixtures/gates/manifest.json"; d = json.loads(m.read_text(encoding="utf-8"))
m.write_text(json.dumps(dict(d, cases=d["cases"] + [dict(d["cases"][0], name="zz-added")])), encoding="utf-8")
hc = root / "scripts/health-check.sh"; src = hc.read_text(encoding="utf-8")
a, b = src.index("# ── 0.5 실모드 불변식"), src.index("# ── 보고 — --step 이 좁힌 실행은")
assert src[a:b].count("\nchk_doc_freshness\n") == 1   # 전체 흐름이 부르는 바로 그 줄만 남긴다
hc.write_text(src[:a] + "chk_doc_freshness\n" + src[b:], encoding="utf-8")
PY
out="$(cd "$G" && bash scripts/health-check.sh --step --changed tests/fixtures/gates/manifest.json 2>&1)"; rc=$?
if [ "$rc" -eq 1 ] && row '출처 최신성' | grep -q '^⛔ .*계약 오류' && printf '%s\n' "$out" | grep -q '^⛔ Step 경계(--step) — ' \
   && ! printf '%s\n' "$out" | grep -q '선택기 출력 계약 위반'; then echo "PASS  f1199-gate-manifest-only-step"
else echo "FAIL  f1199-gate-manifest-only-step  — exit $rc · $(printf '%s' "$out" | tail -4 | tr '\n' '|' | cut -c1-400)"; fail=$((fail + 1)); fi

# 사전조건 목록의 파일 하나를 지운 채 커밋한다 — 전체 실행이 시작 줄까지 내고 표 앞에서 exit 2 로 멈춘다
g checkout -q -- . && g clean -fdq && g rm -q scripts/shell_tokens.py && g commit -qm stop || { echo "SETUP 멈춤 사본"; exit 3; }
start() { out="$(cd "$G" && bash scripts/health-check.sh "$@" 2>&1)"; rc=$?; }
note() { printf '%s\n' "$out" | grep -c '이 통과는 기록되지 않는다 · 커밋 뒤에 돌리면 출하 게이트가 다시 쓴다'; }
start; n_clean="$rc:$(note)"; printf 'x\n' > "$G/zz-untracked.txt"
start; n_dirty="$rc:$(note)"; table="$(printf '%s\n' "$out" | grep -c '^HEALTH-ROWS ')"; start --ship; n_ship="$rc:$(note)"; start --preflight; n_pf="$rc:$(note)"
if [ "$n_clean $n_dirty $n_ship $n_pf $table" = "2:0 2:1 2:1 2:0 0" ]; then echo "PASS  f1317-dirty-full-run-note"
else echo "FAIL  f1317-dirty-full-run-note  — 깨끗 $n_clean · 더러움 $n_dirty · --ship $n_ship · --preflight $n_pf · 표 $table (기대 2:0 2:1 2:1 2:0 0)"; fail=$((fail + 1)); fi

# 가짜 러너는 부모를 끊고(고아) 띄운다 — 이 시험을 부른 점검 · 게이트와 같은 묶음으로 세지 않게. stop 파일로 스스로 끝난다
H="$TMP/other/tests/fixtures/zz/hold"; mkdir -p "$H" || { echo "SETUP 가짜 러너"; exit 3; }
printf 'touch "$1/up"; i=0; while [ ! -e "$1/stop" ] && [ $i -lt 600 ]; do sleep 0.1; i=$((i + 1)); done\n' > "$H/run.sh"
( bash "$H/run.sh" "$H" >/dev/null 2>&1 & ); i=0; while [ ! -e "$H/up" ] && [ $i -lt 100 ]; do sleep 0.1; i=$((i + 1)); done
[ -e "$H/up" ] || { echo "SETUP 가짜 러너가 뜨지 않았다"; exit 3; }
start; touch "$H/stop"
if printf '%s\n' "$out" | grep -qE '^HEALTH-OVERLAP 다른 러너 · 게이트 실행 [1-9][0-9]*개가 돌고 있다'; then echo "PASS  f1285-overlap-start-line"
else echo "FAIL  f1285-overlap-start-line  — $(printf '%s' "$out" | tr '\n' '|' | cut -c1-300)"; fail=$((fail + 1)); fi

echo "$fail 건 실패"
[ "$fail" -eq 0 ] || exit 1
echo "GATE_FAIL_DETAIL_OK"
