#!/bin/bash
# fz 플러그인 통합 건강 체크 — `/fz-manage check` 의 실행체
#
# ⛔ 신설 근거 (2026-08-09 감사 ISSUE-010, CRITICAL):
#   `skills/fz-manage/SKILL.md` 의 인라인 블록이 ①`FZ_ROOT` 를 `$0` 에서 유도했고(인라인 블록에서
#   `$0` 은 **셸**이라 `/` 또는 호출자 CWD로 해석) ②세 명령을 status 캡처 없이 순차 실행해
#   **마지막 명령의 exit 이 앞의 실패를 덮었다**. 특히 freshness 는 `--strict` 없이 findings 를
#   출력하며 exit 0 을 내므로 lint 실패가 사라졌다.
#   ⛔ 같은 파일이 "exit code를 판정에 포함한다"고 규정하면서 그 규칙을 위반하고 있었다.
#
# 설계:
#   · 루트는 **자기 위치**에서 해석한다 (`BASH_SOURCE[0]` — `$0` 는 source 시 호출자를 가리킨다)
#   · 각 검사의 exit 을 **개별 캡처**해 표로 보고하고, 하나라도 실패면 **비0**으로 종료한다
#   · lint 의 SKIP(THRESHOLD·SEMANTIC) 건수를 **따로 표기**한다 — ⛔ SKIP 은 PASS 가 아니다
#
# usage: health-check.sh [--strict-freshness] [--realmode-only] [--block <ledgers|gate-selftest|stop-hook>] [--changed <경로>]... [--changed-from <파일>] [--ship] [--select-only] [--preflight]
#   --strict-freshness : 최신성 findings 가 있으면 실패로 취급 (기본: 경고)
#   --realmode-only    : 0.5 실모드 블록만 돌리고 멈춘다 — 배선 fixture 전용, 초록으로 끝나지 않는다(실패 1 · 그 외 2)
#   --block <이름>     : 그 블록 하나만 돌리고 멈춘다 — fixture 전용, 초록으로 끝나지 않는다(실패 1 · 그 외 2)
#                        ledgers = 2.7 게이트 원장(tests/fixtures/health/own-ledgers) · gate-selftest = 2.5 게이트 self-test(tests/fixtures/health/gate-fail-detail)
#                        stop-hook = 2.6 Stop hook 계약(tests/fixtures/health/gate-fail-detail)
#   --changed <경로>   : 바뀐 경로(반복 가능) — scripts/health_select.py 가 검사를 고른다. 전부 문서이거나 얕은 scripts/ 파일 · mods/fz-guard 경로(guard 묶음 · F-1037)면 부분 실행, 아니면 전체
#   --changed-from <파일> : 바뀐 경로 목록 파일(한 줄에 하나 — `git diff --name-only` 출력 그대로 · `--name-status` 면 이동 · 삭제가 있을 때 전체)
#   --ship             : 출하 — 경로와 무관하게 전체 실행(출하 게이트는 언제나 전체다)
#   --select-only      : 선택 결과(HEALTH-SELECT 줄)만 출력하고 exit 0 — 검사를 돌리지 않는다
#   --step             : Step 경계(F-1059) — --changed · --changed-from 과 함께. 선택기가 subset 이면 그대로, full(이동 · 삭제 제외)이면 전체 경로의
#                        정적 행을 그대로 돌고 회귀 오라클만 선택 러너(바꾼 파일 이름을 적은 러너 · 바꾼 러너 · @content-inputs 표지 golden)와
#                        바꾼 스크립트 self-test 로 좁힌다. 고를 시험이 0인 파일이 있으면 그 이름을 대고 exit 2(전체 실행 필요).
#                        좁힌 실행은 통과 기록을 남기지 않는다 — 출하 게이트가 아니다
#   시작 알림(막지 않는다) : 러너를 도는 실행은 다른 러너 · 게이트가 돌고 있으면 `HEALTH-OVERLAP` 줄을, 전체 실행(인자 없음 · --ship)은 작업 트리가
#                        더러우면 `HEALTH-PASS-NOTE` 줄을 표보다 먼저 낸다. 결과 표 바로 뒤 `HEALTH-ROWS rows= pass= other=` 가 표 행 수다
#   --preflight        : 출하 선검사 — PREFLIGHT 배열의 빠른 검사만(문서 lint 는 --contracts-only · claude CLI 미호출) 돌리고 같은 표 · 같은 규칙
#                        (0 통과 · 1 실패 · 2 미실행)으로 끝난다. 통과 기록(health_select --record-pass)을 남기지 않는다 — 출하 게이트가 아니다
#   ⛔ 네 인자가 없으면 이전과 같은 전체 실행이다. 부분 실행은 출하 게이트가 아니다 — 표 아래 `⛔ 부분 실행(PARTIAL)` 줄이 표시다
#   전체 실행의 하네스 메타 러너(머리 `# @health-scope: harness`)는 메타 러너까지 돈 마지막 전체 통과 기록 이후 의존이 바뀌었을 때만 돈다 —
#   건너뛰면 `하네스 러너 재사용` 행이 남는다(4.6 앞 주석 · FZ_HEALTH_FRESH=1 이면 전부 돈다)
#   그 밖의 러너는 24시간 안에 같은 트리 · 같은 환경에서 통과한 기록이 있으면 다시 돌지 않는다 — 회귀 오라클 행에 `같은 트리 재사용 K개` 가 붙고,
#   전체 실행 · 부분 실행 모두 FZ_HEALTH_FRESH=1 이면 실제로 돈다(run_runners.py 머리 § 통과 기록)
# exit: 0=전 검사 통과 / 1=검사 실패 있음 / 2=사전조건 실패
set -u

SELF_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "$SELF_DIR/.." && pwd)"
if [ ! -d "$ROOT/guides" ] || [ ! -d "$ROOT/skills" ]; then
  echo "⛔ 플러그인 루트가 아님: $ROOT" >&2
  exit 2
fi

# ⛔ 인자 루프 — `$1`만 보면 `--bogus --strict-freshness` 가 조용히 non-strict 로 돈다 (ISSUE-010)
STRICT_FRESHNESS=0
REALMODE_ONLY=0
BLOCK=""
HARNESS_SKIP=() HS_BASE="" PASS_AT="" PASS_VIA="full"   # 하네스 메타 러너 건너뛰기(4.6 앞) — 건너뛴 실행의 통과 기록은 다음 기준이 되지 못한다
SELECT=0 SELECT_ONLY=0 SEL_ARGS=() CHANGED=() STEP=0 STEP_NARROW=0 STEP_RUNNERS=() STEP_SELFTESTS=() HAS_FROM=0   # 경로별 선택(H2-9) — 네 인자 중 하나라도 있어야 SELECT=1 이 된다
PREFLIGHT_ONLY=0 FRESH_ARGS=()   # 출하 선검사(F-966) — 문서 lint 에 --contracts-only 를 넘긴다
USAGE="health-check.sh [--strict-freshness] [--realmode-only] [--block <ledgers|gate-selftest|stop-hook>] [--changed <경로>]... [--changed-from <파일>] [--ship] [--step] [--select-only] [--preflight]"
while [ $# -gt 0 ]; do
  case "$1" in
    --strict-freshness) STRICT_FRESHNESS=1; shift ;;
    --realmode-only) REALMODE_ONLY=1; shift ;;
    --block) case "${2:-}" in
               ledgers|gate-selftest|stop-hook) BLOCK="$2"; shift 2 ;;
               *) echo "⛔ --block 은 ledgers · gate-selftest · stop-hook 중 하나다: '${2:-}' (사용법: $USAGE)" >&2; exit 2 ;;
             esac ;;
    --changed) [ $# -ge 2 ] || { echo "⛔ --changed 에 경로가 없다 (사용법: $USAGE)" >&2; exit 2; }
               SELECT=1; CHANGED+=("$2"); shift 2 ;;
    --changed-from) [ $# -ge 2 ] || { echo "⛔ --changed-from 에 파일이 없다 (사용법: $USAGE)" >&2; exit 2; }
                    SELECT=1; HAS_FROM=1; SEL_ARGS+=(--from-file "$2"); shift 2 ;;
    --ship) SELECT=1; SEL_ARGS+=(--ship); shift ;;
    --step) SELECT=1; STEP=1; SEL_ARGS+=(--step); shift ;;
    --select-only) SELECT=1; SELECT_ONLY=1; shift ;;
    --preflight) PREFLIGHT_ONLY=1; FRESH_ARGS=(--contracts-only); shift ;;
    *) echo "⛔ 알 수 없는 인자: $1 (사용법: $USAGE)" >&2; exit 2 ;;
  esac
done
# ⛔ 실모드 단독 실행은 배선 fixture 전용이다 — 경로 선택과 섞으면 어느 쪽이 도는지 호출자가 알 수 없다
if [ "$REALMODE_ONLY" -eq 1 ] && [ "$SELECT" -eq 1 ]; then
  echo "⛔ --realmode-only 는 --changed · --changed-from · --ship · --select-only 와 함께 쓰지 않는다 (사용법: $USAGE)" >&2; exit 2
fi
if [ "$STEP" -eq 1 ] && { [ "${#CHANGED[@]}" -eq 0 ] && [ "$HAS_FROM" -eq 0 ]; }; then
  echo "⛔ --step 은 --changed · --changed-from 과 함께 쓴다 — 그 Step 이 바꾼 경로가 있어야 좁힌다 (사용법: $USAGE)" >&2; exit 2
fi
if [ -n "$BLOCK" ] && { [ "$SELECT" -eq 1 ] || [ "$REALMODE_ONLY" -eq 1 ]; }; then
  echo "⛔ --block 은 단독으로만 쓴다 (사용법: $USAGE)" >&2; exit 2
fi
if [ "$PREFLIGHT_ONLY" -eq 1 ] && { [ "$SELECT" -eq 1 ] || [ "$REALMODE_ONLY" -eq 1 ] || [ -n "$BLOCK" ] || [ "$STRICT_FRESHNESS" -eq 1 ]; }; then
  echo "⛔ --preflight 는 단독으로만 쓴다 (사용법: $USAGE)" >&2; exit 2
fi

NAMES=() CODES=() NOTES=()
LINT_OUT="" SKIP_N=0   # 보고 꼬리가 읽는다 — 부분 실행이 계약 lint 를 건너뛰어도 set -u 에 걸리지 않게
UNRUN=0     # 실행되지 못한 검사 수 — ⛔ 0이 아니면 "전 검사 통과"라 말하지 않는다
record() { NAMES+=("$1"); CODES+=("$2"); NOTES+=("$3"); }
# 실패 상세 — 비고가 '아래 상세' 라고 가리키는 줄을 모은다. report_and_exit 가 실패 · 미실행 때 찍는다(F-394: 가리키는 상세가 비어 있었다 ·
#   F-1041: 미실행 러너의 첫 표지 줄도 여기 있어 미실행만 남은 실행에서도 찍는다)
DETAIL_OUT=""
detail() {   # $1=검사 이름 · $2=상세 줄 — 검사마다 한 번(먼저 실은 것이 이긴다 — 전용 상세는 record3 앞에 싣는다)
  [ -n "$2" ] || return 0
  case "$DETAIL_OUT" in *"[$1]"$'\n'*) return 0 ;; esac
  DETAIL_OUT="${DETAIL_OUT}[$1]"$'\n'"$2"$'\n'
}
# 1분 부하 평균 · 코어 수 — 시작 · 끝 두 줄. 소요 실측(TIMEOUT 산정)을 기계 부하와 함께 읽는다. 못 재면 '?'
#   끝 줄(인자 end)은 스크립트 시작부터의 벽시계 초 `elapsed=<초>s` 를 덧붙인다 — 관측이다(임계 없음 · 수면이 끼면 부푼다 · 판정에 쓰지 않는다)
machine_load() {
  local l c e=""
  l="$(sysctl -n vm.loadavg 2>/dev/null | awk '{print $2}')"; [ -n "$l" ] || l="$(cut -d' ' -f1 /proc/loadavg 2>/dev/null)"
  c="$(sysctl -n hw.ncpu 2>/dev/null || nproc 2>/dev/null)"
  [ "${1:-}" = end ] && e=" elapsed=${SECONDS}s"
  echo "MACHINE-LOAD load=${l:-?} cores=${c:-?}$e"
}
# ⛔ 3분 판정 (F-335 ⑬ · F-575): 표지가 있을 때만 미실행이다 — exit 2 + 줄 맨 앞 `UNRUN`(검사기의 측정 불가) ·
#    exit 3 + 줄 맨 앞 `SETUP`(러너의 준비 실패). 표지 없는 exit 2 · 3 과 traceback 은 실패다 — 검사기가 죽은 것을
#    미실행으로 세탁하지 않는다. 이전 판은 exit 3 을 회귀와 같은 실패로 셌다 — 호스트 부하로 준비 창을 놓친 러너가
#    릴리스 게이트를 실패시켰고 표만으로는 회귀와 부하를 가를 수 없었다(F-575). ⛔ 미실행도 통과가 아니다(아래 총평 규칙).
#    exit 3 술어는 scripts/run_runners.py setup_failure(시간 민감 러너 재시도)와 같다 — 함께 고친다.
# return: 0 통과 · 1 실패 · 2 미실행
classify() {
  [ "$1" -eq 0 ] && return 0
  printf '%s\n' "$2" | grep -qF 'Traceback (most recent call last)' && return 1
  [ "$1" -eq 2 ] && printf '%s\n' "$2" | grep -qE '^UNRUN[: ]' && return 2
  [ "$1" -eq 3 ] && printf '%s\n' "$2" | grep -qE '^SETUP( |:|$)' && return 2
  return 1
}
# record3 <이름> <exit> <출력> <통과 비고> <실패 비고> — classify 결과대로 기록한다(미실행은 UNRUN 을 센다). 비고가 줄을 줄였으면('외 N건') 출력에서 통과 줄만 빼고 상세에 싣는다
record3() {
  local n=""
  classify "$2" "$3"
  case $? in
    0) record "$1" 0 "$4" ;;
    2) UNRUN=$((UNRUN + 1))
       n="미실행 — $(viol "$3" '^(UNRUN[: ]|SETUP( |:|$))' 3) (⛔ PASS 아님)$(printf '%s\n' "$3" | grep -q '^FAIL' && printf ' · 함께 나온 실패: %s' "$(viol "$3" '^FAIL' 3)")"
       record "$1" UNRUN "$n" ;;
    *) local why="" mk=UNRUN
       if [ "$2" -eq 2 ] || [ "$2" -eq 3 ]; then
         [ "$2" -eq 3 ] && mk=SETUP
         printf '%s\n' "$3" | grep -qF 'Traceback (most recent call last)' && why=" · exit $2 + traceback — 실패로 센다" || why=" · $mk 표지 없는 exit $2 — 실패로 센다"
       fi
       n="$5$why"; record "$1" 1 "$n" ;;
  esac
  case "$n" in *' · 외 '*) detail "$1" "$(printf '%s\n' "$3" | grep -vE '^ *(PASS|ok|✅)([ :]|$)|^[^ :]+: PASS$|^ *$')" ;; esac
}

# viol <출력> <위반 줄 패턴(ERE)> [옮길 줄 수=1] — 실패 비고. 앞 줄만 옮기면 고친 뒤에야 다음 위반이 보인다 — 남은 수를 '외 N건' 으로 붙인다(F-1309).
#    패턴은 위반 한 건이 한 줄인 꼴만 잡는다(요약 줄이 섞이면 수가 부푼다). 맞는 줄이 없으면 마지막 줄을 옮긴다
CELL_FAIL='^ *FAIL|^[^ ]+: FAIL|Traceback'   # 자가 시험의 실패 셀 — 끝의 '… self-test: FAIL' 요약 줄은 세지 않는다
viol() {
  local hits rest
  hits="$(printf '%s\n' "$1" | grep -v '^self-test: FAIL' | grep -E -- "$2")" || hits="$(printf '%s\n' "$1" | grep -v '^[[:space:]]*$' | tail -1)"
  hits="$(printf '%s\n' "$hits" | grep .)"
  printf '%s' "$(printf '%s\n' "$hits" | head -"${3:-1}" | tr '\n' ' ' | sed 's/ $//')"
  rest=$(( $(printf '%s\n' "$hits" | grep -c .) - ${3:-1} ))
  [ "$rest" -gt 0 ] && printf ' · 외 %d건' "$rest"
  return 0
}
last_line() { printf '%s\n' "$1" | grep -v '^[[:space:]]*$' | tail -1; }
# self_ok <이름> <self-test exit> <self-test 출력> — 검사기 self-test 가 실패면 본 검사의 답을 믿지 않는다: 그 행을 미실행(판정 불가)으로 적고 1 을 돌려준다.
#    부르는 쪽은 `self_ok … || return 0`(함수) · `if self_ok …; then`(인라인 절). self-test 명령은 호출 자리에 그대로 둔다(배선 검사가 그 줄을 읽는다)
self_ok() {
  [ "$2" -eq 0 ] && return 0
  UNRUN=$((UNRUN + 1))
  record "$1" UNRUN "⛔ 검사기 self-test 실패 — 판정 불가 ($(viol "$3" "$CELL_FAIL"))"
  return 1
}

# ── 공용 검사 블록 (H2-9) — 전체 실행은 각 절 자리에서, 부분 실행(--changed)은 0.1 선택 블록에서 **같은 함수**를 부른다.
#    ⛔ 본문을 두 벌로 두지 않는다 — 한 벌만 고치면 부분 실행의 표가 전체 실행과 다르게 읽힌다.
#    절의 신설 근거 주석은 호출 자리에 남아 있다.
chk_contract_lint() {   # @preflight
  LINT_OUT="$(python3 "$ROOT/scripts/lint_contracts.py" 2>&1)"; LINT_CODE=$?
  SKIP_N="$(printf '%s\n' "$LINT_OUT" | grep -c '^   ⏸' || true)"
  case "$LINT_CODE" in
    0) record "계약 lint"      0 "위반 0건 · SKIP ${SKIP_N}항목" ;;
    1) record "계약 lint"      1 "위반 있음 — 아래 상세" ;;
    *) record "계약 lint" "$LINT_CODE" "⛔ configuration/parse error — 검사기 자체 고장 (PASS도 SKIP도 아님)" ;;
  esac
}
chk_doc_freshness() {   # @preflight
  FRESH_OUT="$(cd "$ROOT" && python3 scripts/lint_doc_freshness.py ${FRESH_ARGS[@]+"${FRESH_ARGS[@]}"} 2>&1)"; FRESH_CODE=$?
  FRESH_N="$(printf '%s\n' "$FRESH_OUT" | grep -oE '총 [0-9]+건' | grep -oE '[0-9]+' || echo 0)"
  if [ "$STRICT_FRESHNESS" -eq 1 ] && [ "${FRESH_N:-0}" -gt 0 ]; then
    record "출처 최신성" 1 "findings ${FRESH_N}건 (--strict-freshness)"
  elif [ "$FRESH_CODE" -eq 1 ]; then
    # 계약 규칙(arxiv 등재 · self-test 수 인용 · fixture 수)은 경고가 아니다 — lint 가 --strict 없이도 exit 1 을 낸다
    record "출처 최신성" 1 "⛔ $(printf '%s\n' "$FRESH_OUT" | grep -E '^⛔ 계약 오류' | tail -1) — 아래 상세"
    detail "출처 최신성" "$(printf '%s\n' "$FRESH_OUT" | awk '/^■ /{p = /^■ (arxiv-unregistered|cited-selftest-count|fixture-case-count) /} p{print} /^$/{p = 0}' | head -60)"   # 범주 블록 전체(F-1067 — -A2 는 첫 항목만 실었다)
  else
    record "출처 최신성" "$FRESH_CODE" "findings ${FRESH_N}건 (경고 — exit 에 미반영 · 계약 오류만 exit 1)"
  fi
}
chk_runners() {   # 인자: 러너 경로들 — 0개면 미실행(전체 실행의 글롭 오타 감지). 부분 실행은 1개 이상일 때만 부른다
  # Step 경계(F-1059) — 전체 글롭 대신 선택기가 고른 러너를 돈다 · 0개(self-test 만 고름)면 미실행 행을 남기지 않는다
  [ "$STEP_NARROW" -eq 1 ] && set -- ${STEP_RUNNERS[@]+"${STEP_RUNNERS[@]}"}
  [ "$STEP_NARROW" -eq 1 ] && [ $# -eq 0 ] && return 0
  # 하네스 러너 재사용 — 전체 실행이 건너뛸 메타 러너(HARNESS_SKIP)를 인자에서 뺀다. 호출 줄은 글롭 그대로 둔다(배선 검사가 그 줄을 본다)
  if [ ${#HARNESS_SKIP[@]} -gt 0 ]; then
    local hs_keep=() hs_r hs_x hs_k
    for hs_r in "$@"; do
      hs_k=1; for hs_x in "${HARNESS_SKIP[@]}"; do [ "$hs_r" = "$hs_x" ] && hs_k=0; done
      [ "$hs_k" -eq 1 ] && hs_keep+=("$hs_r")
    done
    set -- ${hs_keep[@]+"${hs_keep[@]}"}
  fi
  if command -v node >/dev/null 2>&1; then
    T_TOTAL=0 T_FAIL=0 T_BAD="" T_UN=0 T_UNLIST="" T_CLS=0 T_RETRY="" T_LOAD="" T_WHY="" T_REUSED=0
    # 러너 하나를 3분 판정한다 — 출력을 버리면 UNRUN 표지를 볼 수 없다(F-335 ⑬)
    t_one() {
      T_TOTAL=$((T_TOTAL + 1))
      classify "$1" "$2"; T_CLS=$?
      case $T_CLS in
        0) ;;
        2) T_UN=$((T_UN + 1)); T_UNLIST="$T_UNLIST $3" ;;
        *) T_FAIL=$((T_FAIL + 1)); T_BAD="$T_BAD $3" ;;
      esac
    }
    # 실패 · 미실행 러너의 첫 표지 줄(줄 머리 FAIL · UNSUPPORTED · UNRUN · SETUP 또는 `<셀>: FAIL|UNRUN` — 없으면 마지막 빈 줄 아닌 줄)을
    #   상세에 남긴다 —
    #   부하만으로는 회귀 원인이 보고서에 없다(F-1041). 줄은 200자까지
    t_why() {
      local l
      l="$(printf '%s\n' "$2" | grep -m1 -E '^[[:space:]]*(FAIL|UNSUPPORTED|UNRUN|SETUP)([[:space:]:]|$)|^[^[:space:]]+:[[:space:]]+(FAIL|UNRUN)([[:space:]]|$)')" \
        || l="$(printf '%s\n' "$2" | grep -v '^[[:space:]]*$' | tail -1)"
      l="${l#"${l%%[![:space:]]*}"}"
      T_WHY="$T_WHY"$'\n'"  $1: ${l:0:200}"
    }
    # 러너 시간(F-1404) — 상한(FZ_RUNNER_CAP_S · 기본 120초)을 넘은 러너를 이름과 초로 낸다. 경고다 — 판정도 종료 값도 바꾸지 않는다.
    #   까닭 표지 = 러너 머리의 `# @slow: <까닭>`(.js 는 `// @slow:`). 다시 쓴 러너의 초는 실제로 돌았을 때의 값이다. 초는 소수 한 자리라 점을 뗀 수로 견준다.
    #   ⛔ '회귀 오라클' 행에 섞지 않는다 — 그 행은 직렬 · 병렬 실행에서 글자까지 같아야 한다
    local T_CAP="${FZ_RUNNER_CAP_S:-120}" T_OVER="" T_OVERN=0 T_BARE=0 T_NOSEC="" T_MAX=-1 T_MAXN=""
    case "$T_CAP" in *[!0-9]*) T_CAP=120 ;; esac
    t_time() {   # $1=이름 · $2=초 · $3=러너 경로
      local s="${2/./}" why="까닭 적힘"
      case "$s" in ''|*[!0-9]*) T_NOSEC="$T_NOSEC $1"; return 0 ;; esac
      [ "$s" -le "$T_MAX" ] || { T_MAX=$s; T_MAXN="$1 $2초"; }
      [ "$s" -gt "${T_CAP}0" ] || return 0
      head -40 "$3" 2>/dev/null | grep -qE '^(#|//) @slow: [^[:space:]]' || { why="⚠️ 까닭 없음"; T_BARE=$((T_BARE + 1)); }
      T_OVERN=$((T_OVERN + 1)); T_OVER="$T_OVER · $1 $2초($why)"
    }
    # 인자 = 러너 경로(전체 실행은 4.6 의 세 글롭 · 부분 실행은 선택된 러너). scripts/run_runners.py 가 FZ_HEALTH_JOBS(기본 4 · 1 = 옛 직렬) 묶음으로 병렬 실행하고 결과를 입력 순서 파일로 남긴다.
    #   판정 · 보고는 여기서 순서대로 한다(표 형식 불변). ⛔ 결과 파일이 없으면 UNRUN 으로 센다 — 통과로 읽지 않는다.
    #   러너는 자기 임시 공간에서만 쓴다(2026-11-05 실측: 공유 HOME · 고정 임시 경로 · 대상 저장소 git 쓰기 0) — 병렬 전제가 깨지면 FZ_HEALTH_JOBS=1
    local RS=() RR rs_i=0 t_rc t_meta t_name RN
    for r in "$@"; do case "$r" in *.js|*/run.sh) [ -f "$r" ] && RS+=("$r") ;; esac; done
    if [ ${#RS[@]} -gt 0 ]; then
      RR="$(mktemp -d "${TMPDIR:-/tmp}/fz-health-runners.XXXXXX")"
      python3 "$ROOT/scripts/run_runners.py" --jobs "${FZ_HEALTH_JOBS:-4}" --cwd "$ROOT" --out-dir "$RR" -- "${RS[@]}" >/dev/null 2>&1
      for r in "${RS[@]}"; do
        t_out="$(cat "$RR/$rs_i.out" 2>/dev/null || echo 'UNRUN: 러너 결과 없음 — 병렬 실행기가 기록하지 못했다')"
        t_rc="$(cat "$RR/$rs_i.rc" 2>/dev/null || echo 2)"
        t_meta="$(cat "$RR/$rs_i.meta" 2>/dev/null)"; t_name="$(basename "${r%/run.sh}")"
        t_one "$t_rc" "$t_out" "$t_name"; rs_i=$((rs_i + 1))
        t_time "$t_name" "$(printf '%s' "$t_meta" | sed -nE 's/.* seconds=([0-9.]+)$/\1/p')" "$r"
        case " $t_meta " in *" retried=1 "*) T_RETRY="$T_RETRY $t_name" ;; esac
        # 실패 · 미실행 러너는 실행 시작 · 끝의 1분 부하를 상세로 남긴다 — 회귀와 호스트 부하를 가르는 근거(F-575).
        # ⛔ 행 본문에는 넣지 않는다 — 실행마다 값이 달라 같은 판정의 행이 달라진다(parallel-runners 가 직렬 · 병렬 행을 대조한다)
        [ "$T_CLS" -eq 0 ] || T_LOAD="$T_LOAD · $t_name $(printf '%s' "$t_meta" | sed -nE 's/^load_start=([^ ]*) load_end=([^ ]*) .*/\1→\2/p')"
        [ "$T_CLS" -eq 0 ] || t_why "$t_name" "$t_out"
      done
      # 같은 트리의 통과 기록을 다시 쓴 러너(run_runners.py · F-1101) — 수는 행에 적고, 전체 통과 기록의 시각은 그 가운데 가장 이른 실행 시각으로 한다
      [ -f "$RR/reused" ] && read -r T_REUSED PASS_AT < "$RR/reused"
      rm -rf "$RR"
    fi
    # ⛔ 실패와 미실행이 함께 있으면 둘 다 보고한다 — 한 행은 ⛔ 와 ⏸ 를 함께 표시할 수 없어 미실행 행을 따로 둔다
    if [ "$T_TOTAL" -eq 0 ]; then
      UNRUN=$((UNRUN + 1))
      record "회귀 오라클" UNRUN "미실행 — 러너 0개 발견 (경로 오타 의심, ⛔ PASS 아님)"
    else
      RN="${T_RETRY:+ · 준비 실패 뒤 단독 재시도:$T_RETRY}"
      [ "$T_REUSED" -eq 0 ] || RN="$RN · 같은 트리 재사용 ${T_REUSED}개"
      [ "$T_FAIL" -gt 0 ] && record "회귀 오라클" 1 "⛔ ${T_FAIL}/${T_TOTAL} 실패 —$T_BAD$RN"
      if [ "$T_UN" -gt 0 ]; then
        UNRUN=$((UNRUN + 1))
        record "회귀 오라클 미실행" UNRUN "미실행 표지(UNRUN exit 2 · SETUP exit 3) ${T_UN}/${T_TOTAL} —$T_UNLIST · 통과 $((T_TOTAL - T_FAIL - T_UN))$RN (⛔ PASS 아님)"
      fi
      [ "$T_FAIL" -eq 0 ] && [ "$T_UN" -eq 0 ] && record "회귀 오라클" 0 "${T_TOTAL}개 전건 통과$RN"
      local nl=$'\n' t_d="${T_LOAD:+러너 1분 부하(시작→끝) — ${T_LOAD# · }}"
      [ -z "$T_WHY" ] || t_d="${t_d}${t_d:+$nl}러너 첫 표지 줄(F-1041):$T_WHY"
      detail "회귀 오라클" "$t_d"
      RN="상한 ${T_CAP}초 넘음 ${T_OVERN}개$T_OVER"
      [ "$T_OVERN" -gt 0 ] || { RN="${T_NOSEC:+잰 것은 }모두 상한 ${T_CAP}초 안 · 가장 긴 것 $T_MAXN"; [ -n "$T_MAXN" ] || RN="잰 러너가 없다"; }
      [ "$T_BARE" -eq 0 ] || RN="⚠️ 까닭 없는 것 ${T_BARE}개 · $RN"
      record "러너 시간" 0 "$RN · 동시 실행 ${FZ_HEALTH_JOBS:-4}${T_NOSEC:+ · 초 모름:$T_NOSEC}"
    fi
  else
    UNRUN=$((UNRUN + 1))
    record "회귀 오라클" UNRUN "미실행 — node 부재 (⛔ PASS 아님)"
  fi
}
chk_single_source() {   # @preflight
  SS="$(cd "$ROOT" && python3 scripts/check_single_source.py 2>&1)"; SS_CODE=$?
  record3 "단일 출처 계약" "$SS_CODE" "$SS" \
    "$(printf '%s\n' "$SS" | grep -E 'canonical=' | tail -1)" \
    "⛔ $(viol "$SS" '^  ⛔ |^UNRUN')"
}
chk_finding_contracts() {   # @preflight — 문서로 고친 finding 의 계약 표 전체 — 부분 지정(--ids) 없이 표의 모든 행
  FC_OUT="$(cd "$ROOT" && python3 scripts/check_finding_contracts.py --root "$ROOT" 2>&1)"; FC_CODE=$?
  record3 "finding 계약 표 전체" "$FC_CODE" "$FC_OUT" \
    "ID $(printf '%s\n' "$FC_OUT" | grep -c '^ok ') 충족" \
    "⛔ $(viol "$FC_OUT" '^FAIL|^UNRUN' 3)"
}
chk_recurrence() {   # @preflight
  LR_OUT="$( (python3 "$ROOT/scripts/lint_recurrence.py" --self-test && python3 "$ROOT/scripts/lint_recurrence.py" --root "$ROOT") 2>&1)"; LR_CODE=$?
  record3 "재발 방지 lint" "$LR_CODE" "$LR_OUT" \
    "$(printf '%s\n' "$LR_OUT" | grep -E '^lint_recurrence: ' | tail -1) · $(printf '%s\n' "$LR_OUT" | grep -E 'self-test: PASS')" \
    "⛔ $(viol "$LR_OUT" ': FAIL|: UNRUN' 3)"
}
# 퇴역 slash command 참조(H1-3) — 설치 · 활성화되지 않은 명령을 산문 · 표 · 코드 블록이 부르면 실패. 전체 실행 제자리와 출하 선검사가 부른다
chk_ledgers() {   # 2.7 게이트 원장 상태 — 탐색 기준은 호출 CWD(작업 트리에 원장이 있다)
  local out code last own foreign
  out="$(python3 "$ROOT/scripts/gate_check.py" --discover "$PWD" 2>&1)"; code=$?
  last="$(printf '%s\n' "$out" | tail -1)"
  case "$code" in
    0) record "게이트 원장 상태" 0 "$last" ;;
    3)
      # F-265 — 계약 위반 원장 중 이 플러그인 트리 · 이 세션 WORK_DIR(FZ_WORK_DIR) 밖의 것은 다른 티켓의 상태다(플러그인 결함이
      #    아니다). 실패에서 빼고 제외 수를 낸다. 위반 줄 = gate_check --discover 의 `⛔ 계약 위반 <경로>: …`
      read -r own foreign <<<"$(printf '%s\n' "$out" | ROOT="$ROOT" python3 -c '
import os, sys
pre = "\u26d4 계약 위반 "
roots = [os.path.realpath(r) for r in (os.environ["ROOT"], os.environ.get("FZ_WORK_DIR", "")) if r]
own = foreign = 0
for line in sys.stdin:
    if not line.startswith(pre):
        continue
    p = os.path.realpath(line[len(pre):].split(": ", 1)[0])
    if any(p == r or p.startswith(r + os.sep) for r in roots):
        own += 1
    else:
        foreign += 1
print(own, foreign)')"
      if [ "$(( ${own:-0} + ${foreign:-0} ))" -eq 0 ]; then
        record "게이트 원장 상태" 1 "$last — 원장이 계약을 위반한다(위반 줄을 읽지 못해 소유를 가르지 못했다)"
      elif [ "${own:-0}" -gt 0 ]; then
        record "게이트 원장 상태" 1 "$last — 원장이 계약을 위반한다(소유 $own · 다른 티켓 제외 ${foreign:-0})"
      else
        record "게이트 원장 상태" 0 "$last — 계약 위반 ${foreign}건은 다른 티켓 원장이라 판정에서 제외(플러그인 결함 아님 · 제외 ${foreign})"
      fi ;;
    *) record "게이트 원장 상태" "$code" "⛔ 탐색 실행 불가 (PASS도 SKIP도 아님)" ;;
  esac
}

chk_gate_selftest() {
  GATE_OUT="$(cd "${TMPDIR:-/tmp}" && python3 "$ROOT/scripts/gate_check.py" --self-test 2>&1)"; GATE_CODE=$?
  GATE_LAST="$(printf '%s\n' "$GATE_OUT" | tail -1)"
  case "$GATE_CODE" in
    0) record "게이트 self-test"      0 "$GATE_LAST" ;;
    1) record "게이트 self-test"      1 "$GATE_LAST — 아래 상세"
       detail "게이트 self-test" "$(printf '%s\n' "$GATE_OUT" | grep -E '^ *FAIL' | head -20)" ;;
    *) record "게이트 self-test" "$GATE_CODE" "⛔ 매니페스트·fixture 부재 (PASS도 SKIP도 아님)" ;;
  esac
}

# 2.6 Stop hook 계약 — self-test 는 이 머신에서 돌릴 수 없는 셀을 미실행으로 따로 세고 exit 0 으로 끝난다(끝 줄 '… passed · 미실행 N').
#   미실행이 있으면 표지 ✅ · exit 는 그대로 두고 비고 앞에 ⚠️ 를 붙인다(§4.5b 경고 행과 같은 관례 — 막지 않고 보이게 한다)
chk_stop_hook() {
  HOOK_OUT="$(cd "$ROOT" && python3 scripts/gate_stop_hook.py --self-test 2>&1)"; HOOK_CODE=$?
  HOOK_LAST="$(printf '%s\n' "$HOOK_OUT" | tail -1)"
  case "$HOOK_CODE" in
    0) case "$HOOK_LAST" in
         *"· 미실행 "[1-9]*) record "Stop hook 계약" 0 "⚠️ $HOOK_LAST — 이 머신에서 돌리지 못한 셀(통과 아님 · exit 에 미반영 · 사유는 --self-test stderr 의 NOT RUN 줄)" ;;
         *) record "Stop hook 계약"      0 "$HOOK_LAST" ;;
       esac ;;
    1) record "Stop hook 계약"      1 "$HOOK_LAST — 차단이 발화하지 않을 수 있다" ;;
    *) record "Stop hook 계약" "$HOOK_CODE" "⛔ self-test 실행 불가 (PASS도 SKIP도 아님)" ;;
  esac
}

chk_retired_commands() {   # @preflight
  RC_OUT="$(python3 "$ROOT/scripts/check_retired_commands.py" --root "$ROOT" 2>&1)"; RC_CODE=$?
  record3 "퇴역 명령 참조" "$RC_CODE" "$RC_OUT" "$(printf '%s\n' "$RC_OUT" | tail -1)" \
    "⛔ $(viol "$RC_OUT" ' → |^UNRUN' 2)"
}
# health-check 배선 대조(F-529) — 전체 실행은 4.9a 자리에서 부르고 출하 선검사에도 든다(F-975 · 1~2초)
chk_health_wiring() {   # @preflight
  HW_OUT="$(cd "$ROOT" && python3 scripts/check_health_wiring.py 2>&1)"; HW_CODE=$?
  record3 "health-check 배선 대조" "$HW_CODE" "$HW_OUT" \
    "$(printf '%s\n' "$HW_OUT" | head -1)" \
    "⛔ $(viol "$HW_OUT" '✗|^UNRUN' 2)"
}
# fz-guard 원문을 읽는 검사 넷 — 전체 실행은 제 자리(4.9c · 규칙 사본 · 5.2)에서 부르고, 부분 실행은 선택기가 guard:fz-guard 를
#    고르면 넷을 함께 부른다(F-1037 — fz-guard 한 파일만 고친 Step 경계가 전체 실행이 되던 것). 행 이름은 전체 실행과 같다
chk_fz_guard() {   # 5.2 — validate(claude CLI) · self-test (허용 목록은 chk_guard_allowlist)
  if command -v claude >/dev/null 2>&1; then
    FG_VAL="$(bash "$ROOT/scripts/plugin_validate.sh" "$ROOT/mods/fz-guard" 2>&1)"; FG_VAL_CODE=$?
    record3 "fz-guard validate" "$FG_VAL_CODE" "$FG_VAL" "$(printf '%s\n' "$FG_VAL" | tail -1)" "⛔ $(viol "$FG_VAL" 'FAIL|UNRUN' 2)"
  else
    UNRUN=$((UNRUN + 1)); record "fz-guard validate" UNRUN "미실행 — claude CLI 부재 (⛔ PASS 아님)"
  fi
  FG_TEST="$(cd "${TMPDIR:-/tmp}" && python3 "$ROOT/mods/fz-guard/hooks/guard.py" --self-test 2>&1)"; FG_TEST_CODE=$?
  if [ "$FG_TEST_CODE" -eq 0 ]; then
    record "fz-guard self-test" 0 "$(printf '%s\n' "$FG_TEST" | tail -1)"
  else
    record "fz-guard self-test" 1 "⛔ $(viol "$FG_TEST" '^FAIL|Traceback' 2)"
  fi
}
chk_instrument_size() {   # @preflight — A/B 계측기 파일의 줄 상한 — 상한과 예외는 structure-d 의 split-size 셀이 갖는다
  local out code r="$ROOT/tests/fixtures/ab/structure-d/run.sh"
  if [ -f "$r" ]; then out="$(bash "$r" --cells split-size 2>&1)"; code=$?; else out="UNRUN: 검사기가 없다: ${r#"$ROOT"/}"; code=2; fi
  record3 "계측기 줄 상한" "$code" "$out" "$(printf '%s\n' "$out" | head -1 | cut -c1-120)" "⛔ $(printf '%s\n' "$out" | head -1 | cut -c1-200)"
}
chk_guard_tokenizer_copy() {   # @preflight — 4.9c — scripts/ 의 토크나이저 · 읽기 표 · 에이전트 표 판독기와 fz-guard 사본 바이트 대조
  local f bad=""
  for f in shell_tokens.py command_reads.py agent_tables.py; do
    cmp -s "$ROOT/scripts/$f" "$ROOT/mods/fz-guard/hooks/$f" || bad="$bad $f"
  done
  if [ -z "$bad" ]; then
    record "토크나이저 fz-guard 사본" 0 "scripts/ 의 shell_tokens.py · command_reads.py · agent_tables.py 와 바이트 일치"
  else
    record "토크나이저 fz-guard 사본" 1 "⛔ mods/fz-guard/hooks/ 의$bad 가 scripts/ 와 다르다 — cp 로 맞춘다"
  fi
}
chk_rule_copies() {   # @preflight — 같은 규칙 사본 대조(F-982) — fz-guard 상수 · 훅 matcher 를 읽는다
  RC="$(cd "$ROOT" && python3 scripts/check_rule_copies.py 2>&1)"; RC_CODE=$?
  record3 "규칙 사본 대조" "$RC_CODE" "$RC" \
    "$(printf '%s\n' "$RC" | grep -E '^rule-copies' | tail -1)" \
    "⛔ $(viol "$RC" '^VIOLATION|^UNRUN')"
}
chk_diff_parsers() {   # @preflight — 1.5 diff 파서 hunk 상태 선언(F-982 · self-test 선행)
  DP_SELF="$(python3 "$ROOT/scripts/lint_diff_parsers.py" --self-test 2>&1)"; DP_SELF_CODE=$?
  self_ok "diff 파서 선언" "$DP_SELF_CODE" "$DP_SELF" || return 0
  DP_OUT="$(python3 "$ROOT/scripts/lint_diff_parsers.py" 2>&1)"; DP_CODE=$?
  record3 "diff 파서 선언" "$DP_CODE" "$DP_OUT" "선언 누락 0건 · self-test $(last_line "$DP_SELF")" \
    "⛔ $(viol "$DP_OUT" '^  (⛔|⚠️ UNKNOWN) ') — 첫 40행에 \`# diff-parse:\` 1줄"
}
# 값싼 저장소 전체 lint(합쳐 약 2초) — 배출 wave 경계 검사가 선택 full 일 때 전체 실행을 갈음하며 이 검사들을 빠뜨렸다(F-1043 · F-626 재발). 선검사에 넣어 Step 경계 첫 단계에서 돈다
chk_gpt_kinds_lint() {   # @preflight
  GKL="$(cd "$ROOT" && python3 scripts/gpt_kinds.py lint --root "$ROOT" 2>&1)"; GKL_CODE=$?
  record3 "GPT kind 레지스트리 lint" "$GKL_CODE" "$GKL" \
    "$(printf '%s\n' "$GKL" | grep -E '^GPT-KINDS-LINT' | tail -1)" \
    "⛔ $(viol "$GKL" '^LINT ')"
}
chk_gpt_kinds_consumers() {   # @preflight
  GKC="$(cd "$ROOT" && python3 scripts/gpt_kinds.py lint --consumers --allowed-tools --root "$ROOT" 2>&1)"; GKC_CODE=$?
  record3 "GPT 소비자 lint (정문 경유 · allowed-tools)" "$GKC_CODE" "$GKC" \
    "$(printf '%s\n' "$GKC" | grep -E '^GPT-KINDS-CONSUMERS' | tail -1)" \
    "⛔ $(viol "$GKC" '^LINT ')"
}
chk_gpt_kinds_table() {   # @preflight
  GKT="$(cd "$ROOT" && python3 scripts/gpt_kinds.py table --check --root "$ROOT" 2>&1)"; GKT_CODE=$?
  record3 "GPT kind 생성 표 drift" "$GKT_CODE" "$GKT" \
    "$(printf '%s\n' "$GKT" | grep -E '^GPT-KINDS-TABLE' | tail -1)" \
    "⛔ $(viol "$GKT" '^TABLE ')"
}
chk_failure_table() {   # @preflight
  FT="$(cd "$ROOT" && python3 scripts/check_failure_table.py 2>&1)"; FT_CODE=$?
  record3 "실패 처방 표 계약" "$FT_CODE" "$FT" \
    "$(printf '%s\n' "$FT" | grep -E 'expected=' | tail -1)" \
    "⛔ $(viol "$FT" '^  ⛔ |^UNRUN')"
}
chk_wf_advisor_ban() {   # @preflight
  AB="$(cd "$ROOT" && python3 scripts/check_wf_advisor_ban.py 2>&1)"; AB_CODE=$?
  record3 "워크플로 advisor 억제" "$AB_CODE" "$AB" \
    "$(printf '%s\n' "$AB" | grep -E '^advisor-ban' | tail -1)" \
    "⛔ $(viol "$AB" '^VIOLATION|^UNRUN')"
}
chk_gpt_surface() {   # @preflight
  GS="$(cd "$ROOT" && python3 scripts/check_gpt_surface.py 2>&1)"; GS_CODE=$?
  record3 "GPT 표면 계약" "$GS_CODE" "$GS" \
    "$(printf '%s\n' "$GS" | grep -E '^gpt-surface' | tail -1)" \
    "⛔ $(viol "$GS" '^VIOLATION|^UNRUN')"
}
chk_gpt_skill_portability() {   # @preflight
  GP="$(cd "$ROOT" && python3 scripts/check_gpt_skill_portability.py 2>&1)"; GP_CODE=$?
  record3 "GPT 스킬 이식성" "$GP_CODE" "$GP" \
    "$(printf '%s\n' "$GP" | grep -E '^gpt-skill-portability' | tail -1)" \
    "⛔ $(viol "$GP" '^VIOLATION|^UNRUN')"
}
chk_core_neutral() {   # @preflight
  GC="$(cd "$ROOT" && python3 scripts/check_core_neutral.py 2>&1)"; GC_CODE=$?
  record3 "코어 언어 · 도구 중립" "$GC_CODE" "$GC" \
    "$(printf '%s\n' "$GC" | grep -E '^core-neutral' | tail -1)" \
    "⛔ $(viol "$GC" '^VIOLATION|^UNRUN')"
}
chk_unrun_except() {   # @preflight
  UE="$(cd "$ROOT" && python3 scripts/check_unrun_except.py 2>&1)"; UE_CODE=$?
  record3 "넓은 except UNRUN · 성공 꼴 사유" "$UE_CODE" "$UE" \
    "$(printf '%s\n' "$UE" | grep -E '^unrun-except' | tail -1)" \
    "⛔ $(viol "$UE" '^VIOLATION|^UNRUN')"
}
chk_constraint_ceiling() {   # @preflight — 제약 부하 상한(F-1078) — Step 마다 도는 선검사가 상한을 재지 않아 초과가 커밋 여럿 동안 통과했다
  CC2="$(cd "$ROOT" && python3 scripts/measure_constraint_load.py --ceiling tests/fixtures/constraint-ceiling.json 2>&1)"; CC2_CODE=$?
  record3 "제약 부하 상한" "$CC2_CODE" "$CC2" \
    "$(printf '%s\n' "$CC2" | grep -E '^ceiling:' | tail -1)" \
    "⛔ $(viol "$CC2" '^FAIL')"
}
# 이 트리의 문서 · 워크플로 · 스크립트만 읽어 답이 정해지는 검사(하나에 2초 안쪽) — 전체 흐름에 인라인으로 두면 선검사가 부르지 못한다(F-1281).
#    선검사 밖에서 적는 행 · 부르는 lint · check 스크립트는 전부 tests/fixtures/health/gate-fail-detail 의 사유 표와 대조한다
chk_wf_syntax() {   # @preflight
  command -v node >/dev/null 2>&1 || { UNRUN=$((UNRUN + 1)); record "workflow 문법" UNRUN "미실행 — node 부재 (⛔ PASS 아님)"; return 0; }
  WS_SELF="$(node "$ROOT/scripts/check_wf_syntax.js" --self-test 2>&1)"; WS_SELF_CODE=$?
  WS_OUT="$(node "$ROOT/scripts/check_wf_syntax.js" --root "$ROOT" 2>&1)"; WS_CODE=$?
  if [ "$WS_SELF_CODE" -ne 0 ]; then
    record "workflow 문법" 1 "⛔ 검사기 self-test 실패 — $(viol "$WS_SELF" "$CELL_FAIL" 2)"
  elif [ "$WS_CODE" -eq 0 ]; then
    record "workflow 문법" 0 "$(printf '%s\n' "$WS_OUT" | tail -1) · $(printf '%s\n' "$WS_SELF" | tail -1)"
  else
    record "workflow 문법" "$WS_CODE" "⛔ $(viol "$WS_OUT" '^ *FAIL|^UNRUN' 2)"
  fi
}
chk_wf_text() {   # @preflight
  command -v node >/dev/null 2>&1 || { UNRUN=$((UNRUN + 1)); record "문구 배선" UNRUN "미실행 — node 부재 (⛔ PASS 아님)"; return 0; }
  WT_SELF="$(node "$ROOT/scripts/check_wf_text.js" --self-test 2>&1)"; WT_SELF_CODE=$?
  WT_PAR="$(node "$ROOT/scripts/check_wf_text.js" --section-has 'Phase 2: Plan Validation' '불변 입력' '별도 출력' '양쪽 완료' 'schema' "$ROOT/skills/fz-plan/SKILL.md" 2>&1)"; WT_PAR_CODE=$?
  # ⛔ 준비 순서(cp → cmp -s → 복사본 호출)는 워크플로를 부르는 문서 전부를 본다 — 목록과 개수의 정본은 그 시험의 SITES 다
  WT_SITE="$(bash "$ROOT/tests/fixtures/workflow-prep/copy-cmp/run.sh" --tree "$ROOT" --cells sites 2>&1)"; WT_SITE_CODE=$?; WT_SITE_N=$(printf '%s\n' "$WT_SITE" | grep -c '^SITE-OK ')
  if [ "$WT_SELF_CODE" -eq 0 ] && [ "$WT_PAR_CODE" -eq 0 ] && [ "$WT_SITE_CODE" -eq 0 ] && [ "$WT_SITE_N" -gt 0 ]; then
    record "문구 배선" 0 "fz-plan ${WT_PAR%% *} · 준비 사이트 ${WT_SITE_N}곳 · $(printf '%s\n' "$WT_SELF" | tail -1)"
  else
    record "문구 배선" 1 "⛔ $(viol "$WT_SELF"$'\n'"$WT_PAR"$'\n'"$WT_SITE" 'FAIL' 2) (준비 사이트 ${WT_SITE_N}곳)"
  fi
}
chk_model_baseline() {   # @preflight
  MB_OUT="$(bash "$ROOT/scripts/lint-model-explicit.sh" --baseline 2>&1)"; MB_CODE=$?
  record3 "모델·effort 기준선" "$MB_CODE" "$MB_OUT" "$(last_line "$MB_OUT")" "⛔ $(viol "$MB_OUT" '❌' 2)"
}
chk_global_budget() {   # @preflight
  GB_OUT="$(python3 "$ROOT/scripts/check_global_budget.py" --root "$ROOT" 2>&1)"; GB_CODE=$?
  # 통과 비고 = 분모 줄 + 미측정 병렬 수 — 분모만 남기면 '블록 N개 이내' 가 전수처럼 읽힌다
  record3 "동시 스폰 예산" "$GB_CODE" "$GB_OUT" \
    "$(printf '%s\n' "$GB_OUT" | grep -E '^분모' | tail -1) · $(printf '%s\n' "$GB_OUT" | grep -oE 'unmeasured_parallel=[0-9]+' | tail -1)" \
    "⛔ $(viol "$(printf '%s\n' "$GB_OUT" | sed '/unmeasured_parallel=/,/advisor 는/d')" '^      ' 2)"
}
chk_asset_census() {   # @preflight
  AC_OUT="$(python3 "$ROOT/scripts/check_asset_census.py" --root "$ROOT" 2>&1)"; AC_CODE=$?
  record3 "자산 census" "$AC_CODE" "$AC_OUT" "$(printf '%s\n' "$AC_OUT" | grep -E '^분모' | tail -1)" "⛔ $(viol "$AC_OUT" '^      ' 2)"
}
chk_external_commands() {   # @preflight
  EC_OUT="$(python3 "$ROOT/scripts/check_external_commands.py" --root "$ROOT" 2>&1)"; EC_CODE=$?
  record3 "외부 명령 실존" "$EC_CODE" "$EC_OUT" "$(printf '%s\n' "$EC_OUT" | grep -E '^분모' | tail -1)" "⛔ $(viol "$EC_OUT" '^      |^⛔' 2)"
}
chk_readers() {   # @preflight
  RD_SELF="$(python3 "$ROOT/scripts/lint_readers.py" --self-test 2>&1)"; RD_SELF_CODE=$?
  self_ok "판독기 공용" "$RD_SELF_CODE" "$RD_SELF" || return 0
  RD_OUT="$(python3 "$ROOT/scripts/lint_readers.py" --root "$ROOT" 2>&1)"; RD_CODE=$?
  record3 "판독기 공용" "$RD_CODE" "$RD_OUT" "$(last_line "$RD_OUT") · $(last_line "$RD_SELF")" \
    "⛔ $(viol "$RD_OUT" '^(VIOLATION|UNKNOWN)[ :]') — fz_readers 를 쓰거나 첫 40줄에 \`# fz-readers: waived <종류>=<수> — <사유>\`"
}
chk_model_explicit() {   # @preflight
  MODEL_OUT="$(bash "$ROOT/scripts/lint-model-explicit.sh" 2>&1)"; MODEL_CODE=$?
  # 위반 한 건이 한 줄인 꼴만 센다 — 끝의 '… 누락 N건' 요약은 빼고, 수가 어긋난 것(fable 지정 수) · 대상 0개는 그 줄이 위반이다
  record3 "model·effort 명시" "$MODEL_CODE" "$MODEL_OUT" "$(last_line "$MODEL_OUT")" "⛔ $(viol "$MODEL_OUT" '❌ (model 누락|effort 누락|lint-model-explicit: (fable|agent|workflows))' 2)"
}
chk_style_fixture() {   # @preflight
  G8_SELF="$(cd "$ROOT" && python3 scripts/check_g8_style.py --self-test 2>&1)"; G8_SELF_CODE=$?
  self_ok "G8 문체 fixture" "$G8_SELF_CODE" "$G8_SELF" || return 0
  G8_OUT="$(cd "$ROOT" && python3 scripts/check_g8_style.py --fixture-check 2>&1)"; G8_CODE=$?
  record3 "G8 문체 fixture" "$G8_CODE" "$G8_OUT" "$(last_line "$G8_OUT") · self-test $(last_line "$G8_SELF")" "⛔ $(viol "$G8_OUT" '^FAIL')"
}
chk_ab_protocol() {   # @preflight
  ABP_SELF="$(cd "$ROOT" && python3 scripts/check_ab_protocol.py --self-test 2>&1)"; ABP_SELF_CODE=$?
  self_ok "A/B 프로토콜 절" "$ABP_SELF_CODE" "$ABP_SELF" || return 0
  ABP_OUT="$(cd "$ROOT" && python3 scripts/check_ab_protocol.py experiment-log.md 2>&1)"; ABP_CODE=$?
  record3 "A/B 프로토콜 절" "$ABP_CODE" "$ABP_OUT" "$(last_line "$ABP_OUT") · $(last_line "$ABP_SELF")" "⛔ $(viol "$ABP_OUT" '^  (MISSING|RUN-ROW) ')"
}
chk_stage_signatures() {   # @preflight
  local base="$ROOT/tests/fixtures/telemetry/stage-signatures-base.json"
  TS_SELF="$(cd "${TMPDIR:-/tmp}" && python3 "$ROOT/tests/telemetry/stage_signatures_keys.py" --baseline "$base" --self-test 2>&1)"; TS_SELF_CODE=$?
  self_ok "텔레메트리 스테이지 서명" "$TS_SELF_CODE" "$TS_SELF" || return 0
  TS_OUT="$(cd "${TMPDIR:-/tmp}" && python3 "$ROOT/tests/telemetry/stage_signatures_keys.py" --baseline "$base" 2>&1)"; TS_CODE=$?
  record3 "텔레메트리 스테이지 서명" "$TS_CODE" "$TS_OUT" "$(last_line "$TS_OUT") · $(last_line "$TS_SELF")" "$(viol "$TS_OUT" '⛔')"
}
chk_guard_allowlist() {   # @preflight — 채택 표 · Lead 직접 표(modules/native-agents.md) == guard 상수
  FG_AL="$(python3 "$ROOT/mods/fz-guard/hooks/guard.py" --check-allowlist "$ROOT/modules/native-agents.md" 2>&1)"; FG_AL_CODE=$?
  record3 "fz-guard allowlist" "$FG_AL_CODE" "$FG_AL" "$FG_AL" "⛔ $FG_AL"
}
chk_worktree_leak() {   # @preflight — 커밋 훅과 같은 정본 판정을 작업 트리(추가 줄 · 새 파일)에 — 훅은 커밋 때에야 돌아 전체 점검을 마친 뒤에 막았다(F-1282)
  # 읽기만 한다. 자리 · 사유에 든 식별자는 도구가 가린다 — 이 출력이 점검 기록에 남는다. .git 이 있는데 git 이 읽지 못하면 도구가 판정 불가를 낸다
  [ -e "$ROOT/.git" ] || { record "작업 트리 누수" 0 "해당 없음 — 이 트리에 .git 이 없다"; return 0; }
  local tail_line note
  LK_OUT="$(python3 "$ROOT/scripts/leak_rules.py" -C "$ROOT" --worktree --hook-policy 2>&1)"; LK_CODE=$?
  tail_line="$(printf '%s\n' "$LK_OUT" | tail -1)"
  case "$tail_line" in   # 판정 줄 없이 끝난 출력(traceback 등)은 옮기지 않는다 — 가리지 않은 글자다
    LEAK_*|UNRUN:*) ;;
    *) LK_OUT="  ❌ leak_rules.py 가 판정 줄 없이 죽었다(exit $LK_CODE · ${tail_line%%:*})"; LK_CODE=1 ;;   # 죽은 검사기는 미실행이 아니라 실패다(classify 와 같다)
  esac
  note="$tail_line"; case "$LK_OUT" in *"NOTE: 텍스트가"*) note="$note · ⚠️ $(viol "$LK_OUT" '^NOTE: 텍스트가')" ;; esac
  [ "$LK_CODE" -eq 0 ] || detail "작업 트리 누수" "$(printf '%s\n' "$LK_OUT" | grep -E '^(  ❌ |UNRUN)')"
  record3 "작업 트리 누수" "$LK_CODE" "$LK_OUT" "$note" \
    "⛔ $(viol "$LK_OUT" '^  ❌ ' 2) — 커밋 · push 훅이 막는다 · 원문은 leak_rules.py --range HEAD --hook-policy"
}
# 출하 선검사(F-966) — 전체 실행이 제 자리에서 부르는 공용 검사 중 결정적이고 수 초 안에 끝나는 것은 함수 정의 줄 끝 주석에
#    `@preflight` 표지를 단다 — 선검사 목록은 이 파일의 표지에서 뽑는다(손 목록 배열이 없다 · 표지를 빼거나 달면 선검사 행이 따라 바뀐다).
#    선검사와 전체 실행은 같은 함수를 부른다(본문 한 벌). 검사기 파일 부재는 아래 사전조건 검사가 어느 검사보다 먼저 exit 2 로 끝낸다.
#    상한(제약 부하 상한)도 표지 행이다 — Step 경계는 --preflight 만 부르므로 출하 게이트 ④-0 에만 두면 Step 루프에서 빈다(F-1078)
PREFLIGHT=($(sed -n 's/^\(chk_[a-z_]*\)() {.*@preflight.*/\1/p' "$SELF_DIR/$(basename "${BASH_SOURCE[0]}")"))

# 선검사는 서로 기대지 않는다 — 하위 셸로 함께 돌리고 결과를 표지 순서대로 모은다(차례로 돌면 20초 안팎이라 Step 마다 부르기에 길다 · F-966).
#    행을 하나도 적지 않고 끝난 검사는 표에서 사라지지 않고 미실행이 된다
preflight_rows() {
  local d fn i
  d="$(mktemp -d "${TMPDIR:-/tmp}/fz-preflight-rows.XXXXXX")" || { echo "UNRUN: 선검사 결과 폴더를 만들지 못했다" >&2; exit 2; }
  for fn in "${PREFLIGHT[@]}"; do
    ( "$fn"; [ "${#NAMES[@]}" -gt 0 ] && { for i in "${!NAMES[@]}"; do printf 'record %q %q %q\n' "${NAMES[$i]}" "${CODES[$i]}" "${NOTES[$i]}"; done
      printf 'UNRUN=$((UNRUN + %d)); DETAIL_OUT="$DETAIL_OUT"%q\n' "$UNRUN" "$DETAIL_OUT"
      [ "$fn" != chk_contract_lint ] || printf 'LINT_OUT=%q SKIP_N=%q\n' "$LINT_OUT" "$SKIP_N"; echo '# end'; } > "$d/$fn" ) &
  done
  wait
  for fn in "${PREFLIGHT[@]}"; do
    if [ "$(tail -1 "$d/$fn" 2>/dev/null)" = "# end" ]; then . "$d/$fn"; else   # 끝 표지가 없으면 다 적지 못한 파일이다
      UNRUN=$((UNRUN + 1)); record "$fn" UNRUN "⛔ 검사가 결과를 남기지 못하고 끝났다 (PASS 아님)"; fi
  done
  rm -rf "$d"
}

selftest_row() {   # $1 = scripts/ 아래 바뀐 스크립트 — 부분 실행(selftest:) · Step 경계(step-selftest=) 가 같은 함수로 부른다 · 전체 흐름 검사가 아니다(chk_ 아님)
  local st="$1" run
  case "$st" in *.py) run=(python3) ;; *.sh) run=(bash) ;; *) run=(node) ;; esac
  ST_OUT="$(cd "$ROOT" && "${run[@]}" "$st" --self-test 2>&1)"; ST_CODE=$?
  record3 "바뀐 스크립트 self-test (${st#scripts/})" "$ST_CODE" "$ST_OUT" "$(printf '%s\n' "$ST_OUT" | grep -v '^[[:space:]]*$' | tail -1)" \
    "⛔ $(viol "$ST_OUT" "$CELL_FAIL" 2)"
}
report_and_exit() {   # $1 = 부분 실행 표지 줄 — 비면 전체 실행이다(이전 판과 같은 출력)
  echo
  printf "%-22s %-6s %s\n" "검사" "exit" "비고"
  printf "%-22s %-6s %s\n" "──────────────────────" "─────" "────────────────────────────"
  # ⛔ 4R ISSUE-001: UNRUN 행을 exit 0 으로 기록해 **✅ 가 찍혔다**. 미실행은 `-` 로 표기하고
  #    ✅(통과)·⛔(실패)와 **3분** 한다. 총평은 실패·미실행 **양쪽**을 반영한다.
  FAILED=0
  local passed=0
  for i in "${!NAMES[@]}"; do
    code="${CODES[$i]}"
    if [ "$code" = "UNRUN" ]; then mark="⏸"
    elif [ "$code" -ne 0 ]; then mark="⛔"; FAILED=1
    else mark="✅"; passed=$((passed + 1)); fi
    printf "%s %-20s %-6s %s\n" "$mark" "${NAMES[$i]}" "$code" "${NOTES[$i]}"
  done
  # 릴리스 노트가 옮겨 적는 수 — 출력에서 '^✅' 를 세면 표 밖 총평 줄까지 들어간다(F-1222)
  echo "HEALTH-ROWS rows=${#NAMES[@]} pass=$passed other=$(( ${#NAMES[@]} - passed ))"
  machine_load end   # 끝 — exit 분기 앞이라 어느 경로로 끝나도 남는다(소요 elapsed 는 이 줄에만)

  echo
  echo "⛔ SKIP(THRESHOLD·SEMANTIC) ${SKIP_N}항목은 **PASS가 아니다** — Lead가 별도 판정하고 보고에 남긴다."
  # 부분 실행 표지는 총평 **앞**에 둔다 — 초록 총평만 읽고 출하 게이트로 오인하지 않게
  if [ -n "${1:-}" ]; then echo; echo "$1"; fi
  # ⛔ 4R ISSUE-001: FAILED 분기가 먼저 exit 1 을 반환해 UNRUN 총평이 보고되지 않았다.
  #    미실행이 있으면 **먼저** 알린다 — "일부 검사를 못 돌렸다"가 더 근본적인 상태다.
  if [ "$UNRUN" -ne 0 ]; then
    echo
    echo "⛔ 실행되지 못한 검사 ${UNRUN}건 — **전 검사 통과라고 말할 수 없다**"
    [ -n "$DETAIL_OUT" ] && { echo "── 실패 상세 ──"; printf '%s' "$DETAIL_OUT"; }   # 실패가 없어도 — 미실행 원인(러너 첫 표지 줄)이 여기 있다
    [ "$FAILED" -ne 0 ] && { echo "── 계약 lint 전체 출력 ──"; printf '%s\n' "$LINT_OUT"; \
                             echo; echo "⛔ 추가로 실패한 검사도 있다"; }
    echo "(exit 2: 사전조건 미충족)"
    exit 2
  fi
  if [ "$FAILED" -ne 0 ]; then
    echo
    [ -n "$DETAIL_OUT" ] && { echo "── 실패 상세 ──"; printf '%s' "$DETAIL_OUT"; echo; }
    echo "── 계약 lint 전체 출력 ──"
    # ⛔ ISSUE-010: 이전 판은 `── 위반` 마커부터만 출력해 **configuration error·traceback 을 숨겼다**
    #    (마커가 없는 실패는 상세 구획이 빈칸으로 나왔다). 전체를 낸다.
    printf '%s\n' "$LINT_OUT"
    echo
    echo "⛔ 실패한 검사가 있다 (exit 1)"
    exit 1
  fi
  echo "✅ 전 검사 통과 (exit 0)"
  # 전체 실행 통과만 기록한다($1 부분 실행 표지가 빌 때) — 출하 게이트 ④ 가 같은 트리에 전체를 다시 돌지 않게(health_select.py 통과 기록)
  #   Step 경계로 좁힌 실행(F-1059)은 표지가 비어도 기록하지 않는다 — 회귀 오라클을 다 돌지 않았다
  if [ -z "${1:-}" ] && [ "$STEP_NARROW" -ne 1 ]; then python3 "$ROOT/scripts/health_select.py" --record-pass "$ROOT" --via "$PASS_VIA" ${PASS_AT:+--at "$PASS_AT"} || true; fi
  [ -z "${PASS_AT:-}" ] || echo "REUSED-OLDEST $PASS_AT"   # 차이만 돈 통과를 적는 출하 게이트(check_release_sync.sh ④)가 읽는다
  exit 0
}

echo "══════════════════════════════════════════════════════════════"
echo "fz 건강 체크 — root $ROOT"
echo "══════════════════════════════════════════════════════════════"
machine_load     # 시작 — 소요가 기계 부하 때문인지 가른다(F-446 · F-546: TIMEOUT 산정 근거)
# 러너를 도는 실행만 — 겹친 무거운 실행(F-1285)과 남지 않을 통과 기록(F-1317)은 수십 분을 쓰기 전에 알아야 값이 있다. 막지 않는다
if [ "$PREFLIGHT_ONLY$REALMODE_ONLY$SELECT_ONLY" = 000 ] && [ -z "$BLOCK" ]; then
  FULL_NOTE=(); [ "$STEP$HAS_FROM${#CHANGED[@]}" = 000 ] && FULL_NOTE=(--full)
  python3 "$ROOT/scripts/health_select.py" --start-notes "$ROOT" ${FULL_NOTE[@]+"${FULL_NOTE[@]}"} || true
fi

# ── 0. 사전조건 — ⛔ 4R ISSUE-001: python3·lint 스크립트 부재가 "일반 실패"로 분류됐다.
#    도구·자산 부재는 **미실행**이며 실패와 구별해야 한다.
for dep in python3 git; do
  command -v "$dep" >/dev/null 2>&1 || { echo "⛔ 사전조건 부재: $dep" >&2; exit 2; }
done
for f in lint_contracts.py shell_tokens.py shell_comments.py command_reads.py agent_tables.py tree_key.py lang_packs.py tool_roles.py check_core_neutral.py check_moved_lines.py check_citation_context.py wf_recover.py check_adversarial_record.py removal_history.py measure_constraint_load.py lint-model-explicit.sh lint_doc_freshness.py gate_check.py gate_stop_hook.py lint_diff_parsers.py check-gpt-flags.sh check_g8_style.py eject_findings.py new_finding.py check_findings_hygiene.py check_release_closes.py freeze_baseline.py migrate_findings_frontmatter.py check_symptom_anchor.py check_external_commands.py check_global_budget.py check_asset_census.py check_release_sync.sh fz_wf_metrics.py report_stale_findings.py autonomy_decide.py check_failure_table.py check_single_source.py candidate_expiry.py check_wf_advisor_ban.py check_gpt_surface.py check_quality_fixtures.py ab_ledger.py check_ab_protocol.py check_wf_syntax.js check_wf_text.js plugin_validate.sh check_release_notes.py extract_project_rules.py check_project_rules.py review_merge.py review_brief.py plan_divergence.py check_gpt_skill_portability.py md_section.py operating_docs.py ab_ledger_base.py ab_ledger_transcript.py ab_ledger_collect.py ab_ledger_judge.py ab_ledger_gpt.py ab_ledger_selftest.py ab_ledger_selftest_r3.py gpt_kinds.py gpt-call.sh gpt_rounds.py mode_gate.py stage_close.py check_loaded_version.py harness_census.py check_report_regen.py lint_recurrence.py health_select.py check_retired_commands.py run_runners.py check_evidence_slots.py plan_integrity_check.py check_health_wiring.py fz_snapshot.py fz_stop_telemetry.py fz_telemetry_report.py floor_audit.py run_metrics.py check_synthesized.py check_comment_worthy.py intent_route_probe.py check_finding_contracts.py check_unrun_except.py check_rule_copies.py check_marker_leak.py collect_env_axes.py call_set_diff.py check_moved_code.py scope_census.sh collect_weak_unwrap.py check_pr_template.py check_review_diff.py check_unmeasured_handoff.py check_journal_claims.py check_verdict.py verdict_watch.py judge_corpus_diff.py leak_rules.py git_prep.py findings_candidates.py fz_readers.py lint_readers.py agent_concurrency.py adoption_record.py revert_table.py; do
  [ -f "$ROOT/scripts/$f" ] || { echo "⛔ 검사 스크립트 부재: scripts/$f" >&2; exit 2; }
done

# ⛔ `--block <이름>` 은 그 블록 하나만 돌리고 멈춘다 — fixture 전용이며 초록으로 끝나지 않는다(--realmode-only 와 같은 규칙)
if [ -n "$BLOCK" ]; then
  NAMES=() CODES=() NOTES=()
  case "$BLOCK" in
    ledgers) chk_ledgers ;;
    gate-selftest) chk_gate_selftest ;;
    stop-hook) chk_stop_hook ;;
  esac
  code="${CODES[0]}"
  if [ "$code" != 0 ]; then mark="⛔"; else mark="✅"; fi
  printf '%s %s | %s | %s\n' "$mark" "${NAMES[0]}" "$code" "${NOTES[0]}"
  [ -n "$DETAIL_OUT" ] && { echo "── 실패 상세 ──"; printf '%s' "$DETAIL_OUT"; }
  echo "⛔ 부분 실행(--block $BLOCK) — 나머지 검사를 돌리지 않았다 (PASS 아님)"
  [ "$code" = 1 ] && exit 1
  exit 2
fi

# ── 0.0 출하 선검사 (F-966) — `--preflight` 일 때만. PREFLIGHT 배열의 검사만 돌고 부분 실행 표지로 끝난다(통과 기록을 남기지 않는다)
if [ "$PREFLIGHT_ONLY" -eq 1 ]; then
  [ "${#PREFLIGHT[@]}" -gt 0 ] || { echo "⛔ 선검사 표지(@preflight) 0개 — 함수 정의 줄을 읽지 못했다" >&2; exit 2; }
  preflight_rows
  report_and_exit "⛔ 선검사(PREFLIGHT) — 출하 게이트 아님 · 검사 ${#PREFLIGHT[@]}개"
fi

# ── 0.1 경로별 검사 선택 (H2-9 · GPT H-015) — `--changed*` · `--ship` · `--select-only` 가 있을 때만 돈다(없으면 이 블록을 통째로 건너뛴다)
#    선택은 scripts/health_select.py 가 러너 원문에서 매번 계산한다 — 손으로 고치는 '경로 → 검사' 표가 없다(표는 러너가 새 경로를
#    읽기 시작해도 그대로라 조용히 낡는다). mode=full 이면 선택 머리줄만 찍고 아래 전체 실행으로 내려간다. mode=subset 이면
#    고른 검사만 위 공용 함수로 돌리고 같은 표로 보고한 뒤 같은 규칙(0 · 1 · 2)으로 끝난다.
#    ⛔ 부분 실행은 출하 게이트가 아니다 — 총평 앞 PARTIAL 줄이 표시다. 출하는 --ship(= 전체)이다.
#    ⛔ 선택기 출력이 계약(첫 줄 mode · 아는 검사 이름 · 실재 러너 · full 이면 check 줄 0 · subset 이면 1+)을 어기면 exit 2 다 —
#       깨진 선택을 조용히 전체나 부분으로 바꿔 돌리지 않는다.
if [ "$SELECT" -eq 1 ]; then
  SEL_OUT="$(python3 "$ROOT/scripts/health_select.py" ${SEL_ARGS[@]+"${SEL_ARGS[@]}"} -- ${CHANGED[@]+"${CHANGED[@]}"})"; SEL_CODE=$?
  [ "$SEL_CODE" -eq 0 ] || { echo "⛔ 검사 선택기 실패 exit $SEL_CODE — 판정 불가" >&2; exit 2; }
  printf '%s\n' "$SEL_OUT"
  SEL_MODE="$(printf '%s\n' "$SEL_OUT" | sed -n '1s/^HEALTH-SELECT mode=\([a-z]*\) reason=.*/\1/p')"
  SEL_LIST=()
  while IFS= read -r c; do
    [ -n "$c" ] || continue
    case "$c" in
      lint_contracts.py|lint_recurrence.py|lint_doc_freshness.py|check_single_source.py|check_finding_contracts.py) ;;
      tests/workflows/*.js|tests/lib/*.test.js|tests/fixtures/*/*/run.sh|tests/fixtures/*/run.sh)
        [ -f "$ROOT/$c" ] || { echo "⛔ 선택기 출력 계약 위반 — 없는 러너: $c" >&2; exit 2; } ;;
      guard:fz-guard) ;;   # F-1037 — fz-guard 검사 묶음
      selftest:scripts/*.py|selftest:scripts/*.sh|selftest:scripts/*.js)   # F-861 — 바뀐 스크립트의 self-test
        [ -f "$ROOT/${c#selftest:}" ] || { echo "⛔ 선택기 출력 계약 위반 — 없는 스크립트: ${c#selftest:}" >&2; exit 2; } ;;
      *) echo "⛔ 선택기 출력 계약 위반 — 모르는 검사: $c" >&2; exit 2 ;;
    esac
    SEL_LIST+=("$c")
  done < <(printf '%s\n' "$SEL_OUT" | sed -n 's/^HEALTH-SELECT check=\([^ ]*\).*/\1/p')
  STEP_STOP="" STEP_STATIC=0
  while IFS= read -r c; do
    case "$c" in
      "HEALTH-SELECT step-run="*)
        r="${c#HEALTH-SELECT step-run=}"
        case "$r" in tests/workflows/*.js|tests/lib/*.test.js|tests/fixtures/*/*/run.sh|tests/fixtures/*/run.sh) ;;
          *) echo "⛔ 선택기 출력 계약 위반 — 모르는 step 러너: $r" >&2; exit 2 ;; esac
        [ -f "$ROOT/$r" ] || { echo "⛔ 선택기 출력 계약 위반 — 없는 러너: $r" >&2; exit 2; }
        STEP_RUNNERS+=("$ROOT/$r") ;;
      "HEALTH-SELECT step-selftest="*)
        r="${c#HEALTH-SELECT step-selftest=}"
        case "$r" in scripts/*.py|scripts/*.sh|scripts/*.js) ;; *) echo "⛔ 선택기 출력 계약 위반 — 모르는 step self-test: $r" >&2; exit 2 ;; esac
        [ -f "$ROOT/$r" ] || { echo "⛔ 선택기 출력 계약 위반 — 없는 스크립트: $r" >&2; exit 2; }
        STEP_SELFTESTS+=("$r") ;;
      "HEALTH-SELECT step-static=lint_doc_freshness.py --contracts-only") STEP_STATIC=1 ;;   # 좁힌 실행의 정적 행 '출처 최신성' 이 이 검사를 돈다(F-1199)
      "HEALTH-SELECT step-static="*) echo "⛔ 선택기 출력 계약 위반 — 모르는 step 정적 검사: ${c#HEALTH-SELECT step-static=}" >&2; exit 2 ;;
      "HEALTH-SELECT full 좁힘 불가 — "*" · 전체 실행 필요") STEP_STOP="$c" ;;
    esac
  done < <(printf '%s\n' "$SEL_OUT")
  STEP_N=$(( ${#STEP_RUNNERS[@]} + ${#STEP_SELFTESTS[@]} + STEP_STATIC ))
  if [ "$STEP" -eq 0 ] && { [ "$STEP_N" -gt 0 ] || [ -n "$STEP_STOP" ]; }; then
    echo "⛔ 선택기 출력 계약 위반 — --step 없이 step 줄이 있다" >&2; exit 2
  fi
  case "$SEL_MODE" in
    full)   [ "${#SEL_LIST[@]}" -eq 0 ] || { echo "⛔ 선택기 출력 계약 위반 — mode=full 인데 check 줄이 있다" >&2; exit 2; } ;;
    subset) [ "${#SEL_LIST[@]}" -gt 0 ] || { echo "⛔ 선택기 출력 계약 위반 — mode=subset 인데 check 줄이 없다" >&2; exit 2; } ;;
    *) echo "⛔ 선택기 출력 계약 위반 — 첫 줄에 HEALTH-SELECT mode=full|subset 이 없다" >&2; exit 2 ;;
  esac
  [ "$SELECT_ONLY" -eq 1 ] && exit 0
  # ── Step 경계 갈음(F-1059) — full 이면 정적 행은 그대로 · 회귀 오라클만 선택 러너로 좁힌다. 좁힐 것이 없으면 전체 실행이 필요하다(exit 2)
  if [ "$STEP" -eq 1 ] && [ "$SEL_MODE" = full ]; then
    SEL_REASON="$(printf '%s\n' "$SEL_OUT" | sed -n '1s/^HEALTH-SELECT mode=full reason=//p')"
    case "$SEL_REASON" in
      move-or-delete:*|empty) ;;   # 이동 · 삭제는 지금처럼 전체다(F-512)
      *)
        if [ -n "$STEP_STOP" ]; then
          [ "$STEP_N" -eq 0 ] || { echo "⛔ 선택기 출력 계약 위반 — 멈춤 줄과 step 줄이 함께 있다" >&2; exit 2; }
          echo "⛔ Step 경계 갈음 불가 — 전체 health-check 를 돈다 (exit 2)"; exit 2
        fi
        [ "$STEP_N" -gt 0 ] || { echo "⛔ 선택기 출력 계약 위반 — --step full 인데 step 줄 · 멈춤 줄이 없다" >&2; exit 2; }
        STEP_NARROW=1 ;;
    esac
  fi
  if [ "$SEL_MODE" = subset ]; then
    want() { local c; for c in "${SEL_LIST[@]}"; do [ "$c" = "$1" ] && return 0; done; return 1; }
    SEL_RUNNERS=()
    for c in "${SEL_LIST[@]}"; do case "$c" in tests/*) SEL_RUNNERS+=("$ROOT/$c") ;; esac; done
    # 표 순서는 전체 실행과 같다 — 1 계약 lint · 3 출처 최신성 · 4.6 회귀 오라클 · 단일 출처 · 4.8j 재발 방지.
    # ⛔ 고른 러너가 0개면 회귀 오라클 행을 두지 않는다 — '러너 0개 = 미실행' 은 전체 실행의 글롭 오타 감지다
    want lint_contracts.py && chk_contract_lint
    want lint_doc_freshness.py && chk_doc_freshness
    [ "${#SEL_RUNNERS[@]}" -gt 0 ] && chk_runners "${SEL_RUNNERS[@]}"
    want check_single_source.py && chk_single_source
    want check_finding_contracts.py && chk_finding_contracts
    want lint_recurrence.py && chk_recurrence
    want guard:fz-guard && { chk_guard_tokenizer_copy; chk_rule_copies; chk_fz_guard; chk_guard_allowlist; }
    for c in "${SEL_LIST[@]}"; do
      case "$c" in selftest:*) selftest_row "${c#selftest:}" ;; esac
    done
    report_and_exit "⛔ 부분 실행(PARTIAL) — 출하 게이트 아님 · 선택 ${#SEL_LIST[@]}개"
  fi
fi

# ── 0.5 실모드 불변식 (A5-01·A5-03) ───────────────────────────────
# ⛔ self-test 는 **검사기**가 멀쩡한지만 본다 — 트리를 보지 않으면 값 강등이 그대로 통과한다.
#    실측: effort 를 xhigh→high 로 낮추거나 재시도 래퍼 안에 opus 를 늘려도 이전 판 health-check 는 exit 0 이었다.
#    그래서 여섯 검사를 이 트리에 **실모드**로 돌린다(합산 1~2s).
# ⛔ 워크플로 문법은 check_wf_syntax.js(AsyncFunction 파싱)로 본다 — 워크플로 파일은 async 함수 본문이라
#    일반 JS 파서 검사로는 판별력이 0 이다(Node v26 에서 심은 문법 오류도 rc=0).
#    같은 행이 agentType 리터럴의 agents/<이름>.md 실재도 본다(없는 이름은 문법이 멀쩡해 여기서만 걸린다).
# ⛔ `node` 부재는 **문법 실패가 아니라 미실행**이다 (ISSUE-001과 동일 클래스) — 실패로 적으면 "문법이 깨졌다"고
#    오귀속하고, 통과로 적으면 SKIP을 PASS로 만든다.
# ⛔ `--realmode-only` 는 이 블록만 돌리고 멈춘다 — 배선 fixture(tests/fixtures/health/wiring-failure) 전용이며
#    나머지를 안 돌렸으므로 **초록으로 끝나지 않는다**(실패 1 · 그 외 2).
chk_wf_syntax
chk_wf_text
chk_model_baseline
chk_global_budget
chk_asset_census
chk_external_commands
if [ "$REALMODE_ONLY" -eq 1 ]; then
  RM_FAILED=0
  for i in "${!NAMES[@]}"; do
    code="${CODES[$i]}"
    if [ "$code" = "UNRUN" ]; then mark="⏸"; elif [ "$code" -ne 0 ]; then mark="⛔"; RM_FAILED=1; else mark="✅"; fi
    printf '%s %s | %s | %s\n' "$mark" "${NAMES[$i]}" "$code" "${NOTES[$i]}"
  done
  echo "⛔ 부분 실행(--realmode-only) — 나머지 검사를 돌리지 않았다 (PASS 아님)"
  [ "$RM_FAILED" -eq 1 ] && exit 1
  exit 2
fi

# ── 1. 계약 lint (양성 대조 + 통합 fixture 선행 → exit 2 = 검사기 고장)
chk_contract_lint

# ── 1.5 diff 파서 hunk 상태 선언
#    ⛔ 신설 근거: 같은 결함이 한 세션에 4번 났다 — hunk 안팎에서 뜻이 다른 `+`/`-` 접두사를
#       상태 없이 판정. 정답이 같은 디렉터리에 이미 있었는데 3곳이 각자 다시 틀렸다.
#       줄을 잃어도 오류가 나지 않아 변경 규모가 작아진 채로 조용히 지나간다.
#    ⛔ self-test 선행 — 검사기 고장(exit≠0)을 "위반 0건"으로 읽지 않는다. 출하 선검사도 같은 함수를 부른다(F-982)
chk_diff_parsers

# ── 1.6 공용 판독기 우회 (레지스트리 · 대화록 판독 4종)
#    ⛔ 신설 근거: frontmatter 값 · 코드 울타리 · 사람 글 · journal 짝짓기를 스크립트마다 따로 짜서, 한 곳을 고쳐도 다른 곳이
#       옛 규칙으로 남았다(같은 결함 6건). 판독은 scripts/fz_readers.py 한 곳 — 밖에서 새로 짜면 첫 40줄 면제 선언이 있어야 한다.
#    ⛔ self-test 선행 — 검사기 고장(exit≠0)을 "위반 0건"으로 읽지 않는다.
chk_readers

# ── 2. workflow model·effort 명시
chk_model_explicit

# ── 2.5 게이트 판정기 self-test (⛔ 0/1/2 구분 — 2는 매니페스트·fixture 부재)
#    이 검사가 없으면 gate_check.py 가 회귀해도 통합 건강 체크가 통과한다.
#    ⛔ 루트 **밖**에서 돌린다 — self-test 결과는 호출 위치와 무관해야 한다. `cd "$ROOT"` 로 돌리던
#       시절에는 루트 기준 상대 경로가 cwd 로 풀리는 결함(F-338 — 루트 밖이면 verdict-* 11개 FAIL)이 보이지 않았다.
chk_gate_selftest

# ── 2.6 Stop hook 계약 (게이트 2차 계층) ─────────────────────────────
# ⛔ hook 은 등록해야 발동하지만 계약(stdin JSON → exit + stderr)은 **등록 없이**
#    검증된다. 등록은 사용자 소관이므로 여기까지가 닫을 수 있는 경계다.
# ⛔ 미실행 셀이 있는 통과는 비고 앞 ⚠️ 로만 드러낸다 — UNRUN 으로 올리면 그 셀을 돌릴 수 없는 머신에서 health-check 가 늘 exit 2 다(chk_stop_hook)
chk_stop_hook

# ── 2.7 게이트 원장 상태 (차단 항목이 없는 머신의 유일한 노출 경로) ──────────
# ⛔ 미충족은 **실패가 아니다** — 작업 중 원장이 미충족인 것은 정상 상태다. exit 에
#    반영하면 원장 있는 모든 세션에서 이 검사가 빨개져 사람이 health-check 를 안 돌리게
#    된다(`lint_doc_freshness` 선례: findings 가 있어도 exit 0, 건수만 보고).
#    ⛔ 원장 **계약 위반**(exit 3)만 실패다 — fz 가 만든 원장이 자기 계약을 어긴 것은
#    plugin 자산 결함이고 그것이 health-check 의 관심사다.
# ⛔ 탐색 기준은 호출 CWD 다(플러그인 루트가 아니다) — 작업 트리에 원장이 있다.
# ⛔ 다른 티켓 원장의 계약 위반은 노출만 한다(F-265) — chk_ledgers
chk_ledgers

# ── 3. 외부 출처 최신성 (⛔ 기본은 경고 — findings 가 있어도 exit 0 이므로 건수를 따로 본다)
chk_doc_freshness

# ── 4.5 gpt 플래그 호환성
# ⛔ 신설 근거: `check-gpt-flags.sh` 는 review 경로가 거부하는 플래그를 잡는 회귀 게이트인데
#    어느 자동 실행 경로에도 없었다(health-check 참조 0건 · gpt-exec.sh 는 주석만).
#    막으려던 실패 = 공용 인자 배열이 GPT CLI review 모드에 거부돼 exit 2 를 내고
#    호출부가 그것을 "이슈 0건" 으로 읽는 것. CLI 가 플래그 집합을 바꾸면 침묵한다.
# ⛔ exit 2(GPT CLI 부재·help 파싱 실패)는 **PASS 가 아니라 미실행**이다 — §4 와 같은 클래스.
CF_OUT="$(bash "$ROOT/scripts/check-gpt-flags.sh" 2>&1)"; CF_CODE=$?
case "$CF_CODE" in
  0) record "gpt 플래그 호환성" 0 "review 미지원 플래그 0건" ;;
  1) record "gpt 플래그 호환성" 1 "⛔ review 경로에 미지원 플래그 — $(printf '%s\n' "$CF_OUT" | tail -1)" ;;
  *) UNRUN=$((UNRUN + 1))
     record "gpt 플래그 호환성" UNRUN "미실행 — GPT CLI 부재·help 파싱 실패 (⛔ PASS 아님)" ;;
esac

# ── 4.5b GPT 스킬 링크 stale (경고 전용 — F-353)
# ⛔ 신설 근거: 플러그인 업데이트는 setup 을 다시 돌리지 않는다 — 옛 setup 이 남긴 이 플러그인 Claude 스킬 링크·끊어진 소유 링크가
#    사용자 스킬 폴더에 그대로 남아도 알릴 경로가 없었다(실측 22개). 점검은 읽기 전용 `setup-gpt-skills.sh --check` 가 맡는다.
# ⛔ 실패가 아니다 — 대상은 이 트리가 아니라 사용자 홈 상태다(§4.8 과 같은 클래스). 그래서 record 는 늘 0 이고 비고만 다르다:
#    stale 이면 건수·이름과 정리 명령, 점검이 정해진 요약 줄 없이 끝나면 판정 불가(⛔ 깨끗하다는 뜻이 아니다).
#    스크립트 자체의 판정은 §4.6 회귀 오라클의 setup-links 셀이 임시 홈에서 본다.
# ⛔ 판정 불가도 record 0(경고) 이다 — 계획 문언 '경고 행(FAIL 아님)'. 대상이 사용자 홈이라 UNRUN 으로 올리면 이 트리와 무관하게
#    health-check 가 exit 2 가 된다. 스크립트가 깨진 경우는 setup-links 셀이 실패로 잡는다. 소유 판정 불가 링크(unknown)는 건수만 비고에.
#    아직 링크되지 않은 역할 스킬(missing — setup 을 건너뛴 설치)도 건수만 비고에 — review 모드 kind 는 그 역할 없이 돈다(record 는 0 그대로).
SL_OUT="$(bash "$ROOT/scripts/setup-gpt-skills.sh" --check 2>&1)"; SL_CODE=$?
SL_N="$(printf '%s\n' "$SL_OUT" | grep -E '^Check: [0-9]+ stale' | tail -1 | grep -oE '[0-9]+' | head -1)"
SL_U="$(printf '%s\n' "$SL_OUT" | grep -c '^  unknown: ')"; SL_UN=""; [ "$SL_U" -gt 0 ] && SL_UN=" · ⚠️ 소유 판정 불가 ${SL_U}건(끊긴 링크 — setup 이 보존)"
SL_M="$(printf '%s\n' "$SL_OUT" | grep -c '^  missing: ')"; [ "$SL_M" -gt 0 ] && SL_UN="${SL_UN} · ⚠️ 역할 링크 없음 ${SL_M}건(review 모드는 역할 없이 돈다 — bash scripts/setup-gpt-skills.sh)"
if [ "$SL_CODE" -eq 0 ] && [ "${SL_N:-x}" = 0 ]; then
  record "GPT 스킬 링크" 0 "stale 0건${SL_UN}"
elif [ "$SL_CODE" -eq 1 ] && [ "${SL_N:-0}" -gt 0 ]; then
  SL_NAMES="$(printf '%s\n' "$SL_OUT" | sed -n 's/^  stale: \([^ ]*\) .*/\1/p' | head -3 | tr '\n' ' ')"
  [ "$SL_N" -gt 3 ] && SL_NAMES="${SL_NAMES}…"
  record "GPT 스킬 링크" 0 "⚠️ stale ${SL_N}건 (${SL_NAMES% })${SL_UN} — 정리: bash scripts/setup-gpt-skills.sh (경고 — exit 에 미반영)"
else
  record "GPT 스킬 링크" 0 "⚠️ 점검 판정 불가 exit $SL_CODE — $(printf '%s\n' "$SL_OUT" | tail -1) (⛔ 깨끗하다는 뜻 아님 · exit 에 미반영)"
fi

# ── 4.6 회귀 오라클 실행 (tests/) ─────────────────────────────────
# ⛔ 신설 근거: 오라클이 **아무 자동 경로에도 없었다**. `tests/workflows/*.js` 3종 중
#    참조 1곳(s2-cross-merge)뿐이고 d6 등 나머지는 0곳, `tests/fixtures/*/run.sh`
#    7종도 health-check 가 보지 않았다. 아무도 안 돌리는 오라클은 오라클이 아니다 —
#    회귀가 나도 통합 건강 체크가 초록으로 통과한다.
# ⛔ 러너를 **0개 발견**한 경우는 PASS 가 아니라 미실행이다: 경로 오타·디렉터리 이동이
#    "전건 통과" 로 인쇄되는 것이 정확히 막으려는 실패다(0건은 측정 실패를 먼저 의심).
# tests/lib/*.test.js — 라이브러리(가짜 런타임 로더)의 테스트. 라이브러리 파일 자체는 이 글롭 밖이다
# ⛔ 세 글롭은 scripts/health_select.py 의 RUNNER_GLOBS 와 같아야 한다 — 다르면 선택기가 고른 러너를 여기서 모른다
# tests/fixtures/health/mutation-neighbors/run.sh 도 이 글롭으로 돈다 — fallback 을 지나는 기존 셀이 방어를 지운 사본에서 여전히
#   실패하는가를 매번 다시 잰다. fallback 의미를 바꾼 수정이 이웃 셀을 공허 통과로 만들면 SURVIVOR 로 실패한다(F-573)
# tests/fixtures/doc-freshness/run.sh 는 글롭보다 한 단계 얕아 이름으로 붙인다 — 문서 최신성 lint 의 버전 대조 exit(0 · 1 · 2)와
#   기본 실행의 무네트워크를 본다. 선택기 글롭 밖이라 부분 실행은 고르지 않는다(부분 실행은 출하 게이트가 아니다)
# --step 이 좁혔으면(F-1059) 선택 러너만 · 바꾼 스크립트 self-test 행을 더한다 — 정적 행은 위아래 그대로 돈다
# 하네스 메타 러너(머리 `# @health-scope: harness` — 사본에서 health-check 를 다시 돌아 하네스 자체를 시험한다 · 2026-12-16 실측 러너 초의 58%)는
#   메타 러너까지 돈 마지막 전체 통과 기록 이후 그 러너가 기대는 파일이 바뀌었을 때만 돈다(사용자 결정 · health_select.py harness_skip).
#   전체로 분류된 차이(하네스 본체 · 인프라 · 간접 사슬) · 기록 없음 · 이동 · 삭제 · 판정 실패는 전부 돈다. 건너뛴 실행의 통과 기록은 via=full-harness-reuse — 다음 기준이 되지 못해
#   재사용이 기록 하나(24시간)를 넘겨 이어지지 않는다
if [ "$STEP_NARROW" -ne 1 ]; then
  HS_OUT="$(python3 "$ROOT/scripts/health_select.py" --harness-skip "$ROOT" 2>/dev/null)" || HS_OUT=""
  while IFS= read -r l; do
    case "$l" in
      "HARNESS-SKIP tests/fixtures/"*"/run.sh base="*)
        r="${l#HARNESS-SKIP }"; r="${r%% base=*}"
        [ -f "$ROOT/$r" ] && { HARNESS_SKIP+=("$ROOT/$r"); HS_BASE="${l##* base=}"; } ;;
    esac
  done <<< "$HS_OUT"
fi
if [ ${#HARNESS_SKIP[@]} -gt 0 ]; then
  HS_NAMES=""
  for x in "${HARNESS_SKIP[@]}"; do HS_NAMES="$HS_NAMES $(basename "$(dirname "$x")")"; done
  PASS_VIA="full-harness-reuse"
  record "하네스 러너 재사용" 0 "${#HARNESS_SKIP[@]}개 건너뜀 — 기준 ${HS_BASE} 이후 의존 변경 없음:$HS_NAMES"
fi
chk_runners "$ROOT"/tests/workflows/*.js "$ROOT"/tests/lib/*.test.js "$ROOT"/tests/fixtures/*/*/run.sh "$ROOT"/tests/fixtures/doc-freshness/run.sh "$ROOT"/tests/fixtures/rules/run.sh
for st in ${STEP_SELFTESTS[@]+"${STEP_SELFTESTS[@]}"}; do selftest_row "$st"; done

# ── 4.7 G8 문체 게이트 fixture 계약 ────────────────────────────
# ⛔ 신설 근거: `negative-clean.md` 가 "오검출 0/8" 을 기대값으로 적어 두고 **한 번도
#    실행된 적이 없었다**. 기대값은 실행돼야 오라클이다.
# ⛔ 원시 위반 수가 아니라 **계약**을 본다: clean 은 0, defect 는 1건 이상.
#    defect 가 0 이면 검사기가 죽은 것이므로 그것도 실패다(positive control).
chk_style_fixture

# ── 4.8 합성 품질 fixture 계약 ────────────────────────────────
# ⛔ A/B 의 정답 라벨이 diff 밖 줄·축 오타·평문 지침을 품으면 채점이 틀린다.
#    self-test(축 오타·hunk 밖·축 누락 검출)가 먼저 통과해야 실제 세트 판정을 믿는다.
# 비교 실험 경과일 — 막지 않는 정보 행. 저장소 밖 실험 기록의 판정 결과 행 중 가장 늦은 날짜부터 며칠 지났나(기록 없음은 그대로 적는다)
EA_OUT="$(cd "$ROOT" && python3 scripts/check_quality_fixtures.py --experiment-age 2>&1 | tail -1)"
record "비교 실험 경과일 (INFO)" 0 "${EA_OUT:-EXPERIMENT_AGE 판독 실패}"
QF_SELF="$(cd "$ROOT" && python3 scripts/check_quality_fixtures.py --self-test 2>&1)"; QF_SELF_CODE=$?
if self_ok "품질 fixture 계약" "$QF_SELF_CODE" "$QF_SELF"; then
  QF_OUT="$(cd "$ROOT" && python3 scripts/check_quality_fixtures.py --root "$ROOT" 2>&1)"; QF_CODE=$?
  record3 "품질 fixture 계약" "$QF_CODE" "$QF_OUT" "$(last_line "$QF_OUT") · $(last_line "$QF_SELF")" "⛔ $(viol "$QF_OUT" 'VIOLATION|표본 분리 FAIL')"
fi

# ── 4.8a 프로젝트 규칙 원문 색인 (S15) ────────────────────────────
# ⛔ 두 도구의 self-test 가 먼저 통과해야 golden 대조를 믿는다. golden 대조는 fixture 저장소를 복원해
#    추출기를 실제로 돌린다 — 추출기가 바뀌어 golden 이 깨지는 것을 게이트 재실행 전에 본다.
#    루트 밖에서 돌린다(F-338 — 결과가 호출 위치와 무관해야 한다).
PR_SELF="$(cd "${TMPDIR:-/tmp}" && python3 "$ROOT/scripts/extract_project_rules.py" --self-test 2>&1 && python3 "$ROOT/scripts/check_project_rules.py" --self-test 2>&1)"; PR_SELF_CODE=$?
if self_ok "프로젝트 규칙 색인" "$PR_SELF_CODE" "$PR_SELF"; then
  PR_OUT="$(cd "${TMPDIR:-/tmp}" && python3 "$ROOT/scripts/check_project_rules.py" --fixtures "$ROOT/tests/fixtures/quality" 2>&1)"; PR_CODE=$?
  record3 "프로젝트 규칙 색인" "$PR_CODE" "$PR_OUT" "$(last_line "$PR_OUT") · $(printf '%s\n' "$PR_SELF" | grep -E '^self-test' | tr '\n' ' ')" "⛔ $(viol "$PR_OUT" 'FIXTURE FAIL')"
fi

# ── 4.8c 텔레메트리 스테이지 서명 (S16) ──────────────────────────
# ⛔ craft 옵션이 arch 결과에 키(axisCoverage)를 더해도 스테이지 분류가 그대로여야 한다. 서명 표를 고치다
#    기존 서명이 빠지면 과거 run 이 조용히 other 로 집계된다. self-test 가 먼저 통과해야 실제 판정을 믿는다.
chk_stage_signatures

# ── 4.8d 결정론 병합 review_merge (S20) ──────────────────────────
# ⛔ self-test(축 분리 · 후보 보존 · 근거 재실측 · reverse→question · GPT 입력 계약)가 먼저 통과해야 fixture 대조를 믿는다.
RM_SELF="$(cd "${TMPDIR:-/tmp}" && python3 "$ROOT/scripts/review_merge.py" --self-test 2>&1)"; RM_SELF_CODE=$?
if self_ok "결정론 병합 review_merge" "$RM_SELF_CODE" "$RM_SELF"; then
  RM_OUT="$(cd "${TMPDIR:-/tmp}" && python3 "$ROOT/scripts/review_merge.py" --check-fixture "$ROOT/tests/fixtures/peer-review/tier2-merge" 2>&1)"; RM_CODE=$?
  record3 "결정론 병합 review_merge" "$RM_CODE" "$RM_OUT" "$(last_line "$RM_OUT") · $(last_line "$RM_SELF")" "⛔ $(viol "$RM_OUT" 'FIXTURE FAIL')"
fi

# ── 4.8e fz-plan 기계 작업 — 독립 플랜 차이표 plan_divergence (S21) ──
# ⛔ self-test 만 돈다 — 실데이터(GPT 독립 플랜)는 저장소에 없다.
for PS in plan_divergence; do
  PS_OUT="$(cd "${TMPDIR:-/tmp}" && python3 "$ROOT/scripts/$PS.py" --self-test 2>&1)"; PS_CODE=$?
  case "$PS_CODE" in
    0) record "fz-plan 기계 작업 $PS" 0 "$(printf '%s\n' "$PS_OUT" | tail -1)" ;;
    1) record "fz-plan 기계 작업 $PS" 1 "⛔ $(viol "$PS_OUT" '^FAIL') · $(printf '%s\n' "$PS_OUT" | tail -1)" ;;
    *) UNRUN=$((UNRUN + 1))   # ⛔ exit 2 는 측정 불가다 — 실패로도 통과로도 세지 않는다(4.8c 와 같은 규약)
       record "fz-plan 기계 작업 $PS" UNRUN "미실행 exit $PS_CODE — $(printf '%s\n' "$PS_OUT" | tail -1) (⛔ PASS 아님)" ;;
  esac
done

# ── 4.8b A/B 원장 판정기 + 프로토콜 절 ──────────────────────────
# ⛔ 판정기 self-test(SC-3·SC-6·교차 순서·AC-1·AC-5·AC-7·SC-4·SC-7·입력 해시)가 판정을 믿을 전제다.
#    collect→score→judge 통합(원천 파서·증거 사본·원천 재대조·측정값 고정)은
#    tests/fixtures/ab/mini-ledger/run.sh 가 회귀 오라클로 돈다.
ABL_SELF="$(cd "$ROOT" && python3 scripts/ab_ledger.py --self-test 2>&1)"; ABL_CODE=$?
self_ok "A/B 원장 판정기" "$ABL_CODE" "$ABL_SELF" && record "A/B 원장 판정기" 0 "$(last_line "$ABL_SELF")"
chk_ab_protocol

# ── 4.9 발견 레지스트리 도구 self-test ────────────────────────────
# ⛔ 신설 근거: `chk_12` 는 lint_contracts 에 배선했으면서 **새 스크립트 2종의 self-test 는
#    통합 검사에서 한 번도 돌지 않았다**(비대칭). 배선 안 된 검사는 회귀를 못 잡는다.
# ⛔ 스크립트가 없으면 UNRUN 이 아니다 — 위 사전조건이 이미 부재를 exit 2 로 잡는다.
for FS in check_release_notes check_report_regen wf_recover eject_findings new_finding check_findings_hygiene check_release_closes migrate_findings_frontmatter check_symptom_anchor check_external_commands check_global_budget check_asset_census report_stale_findings autonomy_decide check_failure_table check_single_source candidate_expiry check_wf_advisor_ban check_gpt_surface check_gpt_skill_portability lang_packs tool_roles check_core_neutral gpt_kinds mode_gate stage_close gpt_rounds health_select check_retired_commands run_runners check_evidence_slots fz_snapshot fz_stop_telemetry fz_telemetry_report floor_audit lint_contracts lint_doc_freshness run_metrics check_health_wiring check_synthesized check_comment_worthy intent_route_probe check_finding_contracts check_unrun_except check_rule_copies check_marker_leak collect_env_axes call_set_diff check_moved_code collect_weak_unwrap check_pr_template check_review_diff check_unmeasured_handoff check_journal_claims removal_history measure_constraint_load check_verdict check_moved_lines md_section verdict_watch judge_corpus_diff leak_rules git_prep review_brief findings_candidates fz_readers agent_concurrency adoption_record revert_table; do
  FS_OUT="$(cd "$ROOT" && python3 "scripts/$FS.py" --self-test 2>&1)"; FS_CODE=$?
  # 통과 비고 = 분모가 보이는 요약 줄 — 같은 줄에 셈(`N/M` 또는 `N checks, M failed`)이 있는 `self-test …` · `N/M passed` · `… (N/M)` ·
  #   `… 전부 통과`. `^self-test` 만 보던 판은 다른 꼴로 요약하는 도구 다섯을 빈 비고로 통과시켰고, 셈 없는 `self-test PASS` 도 비고로 받았다.
  #   exit 0 인데 요약 줄이 없으면 무엇을 셌는지 모르는 통과라 실패로 센다
  FS_NOTE="$(printf '%s\n' "$FS_OUT" | grep -E '^self-test.*([0-9]+/[0-9]+|[0-9]+ checks, [0-9]+ failed)|[0-9]+/[0-9]+ passed|\([0-9]+/[0-9]+\)$|전부 통과' | tail -1)"
  if [ "$FS_CODE" -eq 0 ] && [ -z "$FS_NOTE" ]; then
    record "레지스트리 도구 self-test ($FS)" 1 "⛔ 분모 없는 통과 — 비고 줄 없음"
  else
    record3 "레지스트리 도구 self-test ($FS)" "$FS_CODE" "$FS_OUT" "$FS_NOTE" \
      "⛔ $(viol "$FS_OUT" "$CELL_FAIL")"
  fi
done

# ── 4.9b 문맥 미열람 인용 검출기 (F-1009) — fz-search 완료 절이 부른다 · 합성 대화록 셀만 돈다
CC_OUT="$(cd "$ROOT" && python3 "scripts/check_citation_context.py" --self-test 2>&1)"; CC_CODE=$?
record3 "문맥 미열람 인용 검출기 self-test" "$CC_CODE" "$CC_OUT" \
  "$(printf '%s\n' "$CC_OUT" | tail -1)" \
  "⛔ $(viol "$CC_OUT" "$CELL_FAIL" 2)"

# ── 4.9c 공용 셸 · JS 토크나이저 (F-458) · 적대 재검토 기록 판정기 (F-329) ─────
# ⛔ 세 소비자(fz-guard · Stop 훅 · check_comment_worthy)가 같은 토크나이저를 부른다. fz-guard 설치본은 하위 플러그인 폴더만
#    복사되므로 mods/fz-guard/hooks/ 에 바이트까지 같은 사본을 둔다 — 어긋나면 두 판정이 갈린다(cmp 로 잰다).
for TS in shell_tokens shell_comments check_adversarial_record; do
  TS_OUT="$(cd "$ROOT" && python3 "scripts/$TS.py" --self-test 2>&1)"; TS_CODE=$?
  record3 "토크나이저 · 적대 기록 self-test ($TS)" "$TS_CODE" "$TS_OUT" \
    "$(printf '%s\n' "$TS_OUT" | tail -1)" \
    "⛔ $(viol "$TS_OUT" "$CELL_FAIL" 2)"
done
chk_guard_tokenizer_copy
chk_instrument_size

# ── 4.9a health-check 배선 대조 (F-529) ─────────────────────────
# ⛔ 위 등록 목록(존재 확인 · self-test 루프)은 손으로 관리한다 — `--self-test` 를 가진 스크립트가 어디서도 안 돌거나
#    루프가 부르는 스크립트가 존재 목록에 없으면 여기서 걸린다. 감지기가 이미 배선된 스크립트를 못 보면 UNRUN 이다(PASS 아님).
chk_health_wiring

# ── 4.9b GPT kind 레지스트리 lint (R-G1 S3) ───────────────────
# ⛔ self-test 는 검사기만 본다 — 실제 레지스트리(scripts/gpt-kinds.json)와 역할 파일(gpt-skills/*/agents)의
#    model · effort 핀은 lint 로 따로 본다. 레지스트리 손상은 exit 11 이다(PASS 아님).
chk_gpt_kinds_lint

# ── 4.9c GPT 소비자 lint · 생성 표 drift (R-G1) ───────────────
# ⛔ 정문 하나(AC-1)를 막는 것은 소비자 lint 다 — 스텝 verify 에서 한 번 돌고 끝나면 그 뒤 회귀를 못 잡는다(아무도 안 돌리는 oracle).
#    생성 표(skills/fz-gpt/SKILL.md)도 레지스트리와 어긋나면 손으로 고친 표가 정본처럼 남는다
chk_gpt_kinds_consumers
chk_gpt_kinds_table

# ── Workflow 계측기 self-test (B6/S5) ─────────────────────────
# ⛔ 이 self-test 가 통합 검사에서 **한 번도 돌지 않던** 때가 있었다(§4.9 가 경고한 비대칭 그대로) — 셀 수는 self-test 가 스스로 찍는다.
#    `--mcp-audit` 판정(일반 · 직접 호출 · 탐색 팔 · 종료 훅 훑기)의 회귀도 여기서 잡힌다.
WM="$(cd "$ROOT" && python3 scripts/fz_wf_metrics.py --self-test 2>&1)"; WM_CODE=$?
record3 "Workflow 계측기 self-test" "$WM_CODE" "$WM" \
  "$(printf '%s\n' "$WM" | grep -E 'SELFTEST_OK' | tail -1)" \
  "⛔ $(viol "$WM" "$CELL_FAIL")"

# ── Workflow 실패 처방 표 계약 (C2) ───────────────────────────
# ⛔ self-test 와 별도로 **실제 표**를 검사한다 — self-test 는 검사기가 살아 있는지만 본다.
chk_failure_table

# ── plan 계약 왕복 (B14 / SC1~SC2) ────────────────────────────
# ⛔ **파일 존재는 계약 복구의 증거가 아니다.** v7 의 done 판정 오라클이
#    `plan_integrity_check.py` **존재**였고, 그것은 왕복이 도는지를 말해주지 않는다.
#    이 검사기는 self-test 가 있는데 통합 검사에서 **한 번도 돌지 않았다**(실측 0건 참조).
PI="$(cd "$ROOT" && python3 scripts/plan_integrity_check.py --self-test tests/fixtures/plan-integrity 2>&1)"; PI_CODE=$?
record3 "plan 계약 왕복" "$PI_CODE" "$PI" \
  "$(printf '%s\n' "$PI" | grep -E 'INTEGRITY_SELFTEST_OK' | tail -1)" \
  "⛔ $(viol "$PI" "$CELL_FAIL")"

# ── 단일 출처 계약 (C4) ───────────────────────────────────────
# ⛔ 정수 단언이다 — "있다/없다" 는 두 벌로 늘어난 것을 놓친다.
chk_single_source
chk_finding_contracts

# ── 워크플로 advisor 억제 계약 (A-ADV) ─────────────────────────
# ⛔ 워커는 세션 advisorModel 을 상속하고 끌 수단이 없다 — OVERRIDE 상수의 금지 문구가 유일한 억제다.
#    파일 단위가 아니라 OVERRIDE **블록 단위**로 본다(주석·다른 문자열은 워커에게 안 실린다).
chk_wf_advisor_ban

# ── GPT 표면 계약 (Track C) ──────────────────────────────────
# ⛔ 보존 규칙 밖 옛 CLI 호칭(Track C)의 **재유입**을 막는다. 허용은 범주 토큰 + `tests/fixtures/gpt-surface-keep.tsv` 뿐이다.
chk_gpt_surface

# ── GPT 스킬 이식성 (S12 · AC-3) ─────────────────────────────
# ⛔ 번들 GPT 스킬이 특정 프레임워크·작성자 관례를 보편 규칙으로 박지 않는다 — 규칙은 런타임 추출, 스택 지식은 조건부 팩.
chk_gpt_skill_portability
# ⛔ 스킬 · 모듈 · 에이전트 · GPT 스킬 본문은 특정 언어의 낱말을 싣지 않는다 — 언어 지식은 modules/domains/<언어>/ 에만 둔다(예외는 neutral-allow.tsv).
chk_core_neutral

# ── 넓은 except 의 UNRUN · 성공 꼴 사유 (F-396) ───────────────
# ⛔ 넓은 except 가 UNRUN 을 내면 내용 이상까지 '판정 불가' 로, 성공 꼴 값 하나(`pass` · `return {}` …)로 끝나면 결함까지 '통과' 로 덮인다 — 넓게 잡는 자리는 `noqa: BLE001 — 사유` 를 적는다.
chk_unrun_except

# ── 제약 부하 상한 (F-139 · F-1078) ──────────────────────────
# ⛔ 스킬 · 에이전트 · 워크플로 본문의 글자÷4 가 동결값 × (1 + headroom) 을 넘지 않는다 — 선검사도 같은 함수를 부른다.
chk_constraint_ceiling

# ── 같은 규칙 사본 대조 (F-476 · F-557 · F-563 · F-481) ──────
# ⛔ 한 규칙의 사본(정규식 리터럴 · 훅 matcher · 스킬 간 블록 · 영속 키 표)이 갈라지면 한쪽만 고쳐진다 — 실제 트리에서 상시 대조한다.
chk_rule_copies

# ── 작업 트리 누수 (F-1282) ───────────────────────────────────
# ⛔ 커밋되지 않은 추가 줄 · 새 파일만 본다 — 이미 커밋된 내용은 출하 게이트가 출하 범위로 본다.
chk_worktree_leak

# ── 릴리즈 동기 검사기 self-test (B1/S7) ──────────────────────
# ⛔ **`--self-test` 만 부른다.** 기본·`--release` 모드는 health-check 를 **자기가 호출하므로**
#    여기서 부르면 무한 재귀가 된다. self-test 경로는 그보다 앞에서 exit 하므로 안전하다.
RS="$(cd "$ROOT" && bash scripts/check_release_sync.sh --self-test 2>&1)"; RS_CODE=$?
record3 "릴리즈 동기 self-test" "$RS_CODE" "$RS" \
  "$(printf '%s\n' "$RS" | grep -E '^self-test' | tail -1)" \
  "⛔ $(viol "$RS" "$CELL_FAIL")"

# ── 범위 census self-test (F-302) ─────────────────────────────
# 좁힌 범위와 저장소 전체를 함께 세는 도구 — 고정 목록 밖 루트 폴더(templates/ 등)가 범위 밖 적중으로 나오는지 임시 저장소로 잰다.
SCN="$(cd "$ROOT" && bash scripts/scope_census.sh --self-test 2>&1)"; SCN_CODE=$?
record3 "범위 census self-test" "$SCN_CODE" "$SCN" \
  "$(printf '%s\n' "$SCN" | grep -E '^self-test' | tail -1)" \
  "⛔ $(viol "$SCN" "$CELL_FAIL|SETUP")"

# ── 4.10 트리 파일 목록 · 해시 도우미 — A/B 판정기가 쓴다 ────────────────────
FB="$(cd "$ROOT" && python3 scripts/freeze_baseline.py --self-test 2>&1)"; FB_CODE=$?
record3 "트리 해시 self-test" "$FB_CODE" "$FB" \
  "$(printf '%s\n' "$FB" | grep -E '^self-test' | tail -1)" \
  "⛔ $(viol "$FB" "$CELL_FAIL")"

# ── 4.8 하네스 정적 부하 추세 (경고 전용) ─────────────────────────
# ⛔ 실패가 아니다. floor 성장은 "고쳐야 할 위반"이 아니라 **관측**이고, exit 에 반영하면
#    릴리즈마다 빨개져 사람이 health-check 자체를 안 돌리게 된다(§3 freshness 와 같은 클래스).
# ⛔ 스크립트 부재·행 2개 미만은 미실행이 아니라 **비교 대상 없음**이다 — 아직 스냅샷을
#    안 찍은 정상 상태이므로 UNRUN 으로 세지 않는다.
if [ -f "$ROOT/scripts/fz_snapshot.py" ]; then
  SNAP_OUT="$(python3 "$ROOT/scripts/fz_snapshot.py" --diff 2>&1)"; SNAP_CODE=$?
  SNAP_WARN="$(printf '%s\n' "$SNAP_OUT" | grep -c '⚠️' || true)"
  # ⛔ "비교 대상 없음"(정상, exit 0 + 안내문)과 "검사기 고장"(exit≠0)은 다른 것이다 — GPT 리뷰(2026-09-06)가
  #    exit 7 이 record 0 으로 덮이는 것을 재현했다. 고장은 §diff 파서와 같은 규약(record 2 + UNRUN)으로 기록한다.
  if [ "$SNAP_CODE" -ne 0 ]; then
    record "정적 부하 추세" 2 "⛔ 검사기 비정상 종료 exit $SNAP_CODE — 판정 불가 ($(printf '%s\n' "$SNAP_OUT" | tail -1))"
    UNRUN=$((UNRUN+1))
  elif printf '%s\n' "$SNAP_OUT" | grep -q '비교 불가'; then
    record "정적 부하 추세" 0 "비교 대상 없음 — $(printf '%s\n' "$SNAP_OUT" | tail -1) (스냅샷 2행 미만, 정상)"
  elif [ "${SNAP_WARN:-0}" -gt 0 ]; then
    record "정적 부하 추세" 0 "⚠️ floor 10% 이상 증가 ${SNAP_WARN}건 — $(printf '%s\n' "$SNAP_OUT" | tail -1)"
  else
    record "정적 부하 추세" 0 "$(printf '%s\n' "$SNAP_OUT" | tail -1)"
  fi
else
  UNRUN=$((UNRUN+1))
  record "정적 부하 추세" UNRUN "미실행 — fz_snapshot.py 부재 (⛔ PASS 아님)"
fi

# ── 4.8h 로드 체크아웃 대조 (경고 전용 · F-507) ───────────────────
# ⛔ 로드본이 뒤처진 것은 이 트리의 결함이 아니라 **배포 상태**다 — exit 에 반영하지 않는다(4.8 과 같은 이유).
#    검사기 고장(self-test 실패)만 판정 불가로 센다. 로드 루트는 사용자마다 달라 env FZ_LOADED_ROOT 로만 받는다.
LV_SELF="$(python3 "$ROOT/scripts/check_loaded_version.py" --self-test 2>&1)"; LV_SELF_CODE=$?
if [ "$LV_SELF_CODE" -ne 0 ]; then
  record "로드본 대조" 2 "⛔ 검사기 self-test 실패 — 판정 불가 ($(printf '%s\n' "$LV_SELF" | tail -1))"
  UNRUN=$((UNRUN+1))
elif [ -n "${FZ_LOADED_ROOT:-}" ]; then
  LV_OUT="$(python3 "$ROOT/scripts/check_loaded_version.py" 2>&1 | head -1)"
  case "$LV_OUT" in
    LOADED_OK*|LOADED_AHEAD*) record "로드본 대조" 0 "$LV_OUT" ;;
    *) record "로드본 대조" 0 "⚠️ $LV_OUT (경고, 실패 아님)" ;;
  esac
else
  record "로드본 대조" 0 "FZ_LOADED_ROOT 미지정 — 대조 생략 · $(printf '%s\n' "$LV_SELF" | tail -1)"
fi

# ── 4.8i 하네스 계측기 self-test (H0) ─────────────────────────────
# ⛔ 모집단 대조기는 원장을 인자로 받는다 — 여기서는 검사기만 본다(원장 대조는 계획 단계 몫).
HM_OUT="$(python3 "$ROOT/scripts/harness_census.py" --self-test 2>&1)"; HM_CODE=$?
record3 "하네스 계측기 self-test" "$HM_CODE" "$HM_OUT" \
  "$(printf '%s\n' "$HM_OUT" | grep -E 'self-test: PASS' | tr '\n' ' ')" \
  "⛔ $(viol "$HM_OUT" "$CELL_FAIL" 2)"

# ── 4.8j 재발 방지 lint (B6) ──────────────────────────────────────
# 종류 목록의 정본은 scripts/lint_recurrence.py LINTS 다 — 여기에 수 · 이름을 적지 않는다(lint 를 더할 때마다 낡는다).
# ⛔ self-test 먼저 — 검사기 고장을 "위반 0"으로 읽지 않는다. 트리 실행의 UNRUN(대상 0개)은 PASS 가 아니다(exit 2).
#    모듈 500줄 초과만 경고(WARN)라 exit 0 이다(F-485) — 다른 lint 의 위반은 실패다.
chk_recurrence
chk_retired_commands

# ── 5. 플러그인 매니페스트
# ⛔ ISSUE-001 (CRITICAL) 정정: 이전 판은 `claude` 부재를 **exit 0으로 기록**해
#    표에 ✅가 찍히고 총평이 "전 검사 통과"로 나왔다 — 플러그인 로딩이 **검증되지 않았는데도**.
#    주석으로 "PASS 아님"이라 적어도 **기계 판정이 PASS라면 그게 판정**이다.
#    이 스크립트가 다른 곳에서 강제하는 "SKIP ≠ PASS"를 스스로 위반하고 있었다.
# ⛔ A5-02: 루트 디렉터리를 대상으로 주면 CLI 가 marketplace 매니페스트만 검증해 스킬·에이전트 frontmatter 가
#    깨져도 통과했다. 대상 선택·경고 판정은 단일 지점 scripts/plugin_validate.sh 가 정한다 — 여기서 CLI 를 직접 부르지 않는다.
if command -v claude >/dev/null 2>&1; then
  VAL_SELF="$(bash "$ROOT/scripts/plugin_validate.sh" --self-test 2>&1)"; VAL_SELF_CODE=$?
  VAL_OUT="$(bash "$ROOT/scripts/plugin_validate.sh" "$ROOT" 2>&1)"; VAL_CODE=$?
  if [ "$VAL_SELF_CODE" -ne 0 ]; then
    record "plugin validate" 1 "⛔ 판정기 self-test 실패 — $(viol "$VAL_SELF" "$CELL_FAIL" 2)"
  elif [ "$VAL_CODE" -eq 0 ]; then
    record "plugin validate" 0 "$(printf '%s\n' "$VAL_OUT" | tail -1) · $(printf '%s\n' "$VAL_SELF" | tail -1)"
  else
    record "plugin validate" "$VAL_CODE" "⛔ $(viol "$VAL_OUT" 'FAIL|UNRUN' 2)"
  fi
else
  UNRUN=$((UNRUN + 1))
  record "plugin validate" UNRUN "미실행 — claude CLI 부재 (⛔ PASS 아님)"
fi

# ── 5.2 fz-guard 하위 플러그인 (mods/fz-guard) — 루트 plugin.json 검증은 하위 매니페스트를 보지 않으므로 따로 돈다. validate(claude CLI) · self-test(합성 케이스) · 허용 목록(채택 표 · Lead 직접 표 == guard 상수).
#    self-test 와 허용 목록은 python3 만 써서 CLI 분기 밖에서 돈다. self-test 는 HOME · 상태 폴더를 임시로 새로 짓는다.
chk_fz_guard
chk_guard_allowlist
# 하위 플러그인 전수 — 위 절들은 이름으로 고정돼 있다. 새 mods/<이름>/ 이 검증 없이 지나가면 공백이다(AE-37)
# ⛔ 이 파일 소스를 grep 하지 않는다(F-563 — 주석에 이름만 있어도 통과했다). 이 실행에서 `<이름> …` 검증 행이
#    UNRUN 이 아닌 값으로 남았는지 본다 — 실제로 돈 검증만 센다
MODS_MISSING=""
for d in "$ROOT"/mods/*/; do
  n="$(basename "$d")" ran=0
  for i in "${!NAMES[@]}"; do
    case "${NAMES[$i]}" in "$n "*) [ "${CODES[$i]}" != UNRUN ] && ran=1 ;; esac
  done
  [ "$ran" = 1 ] || MODS_MISSING="$MODS_MISSING $n"
done
if [ -z "$MODS_MISSING" ]; then
  record "mods 전수 등록" 0 "$(ls -d "$ROOT"/mods/*/ | wc -l | tr -d ' ')개 모두 이 실행에서 검증 행이 있다"
else
  record "mods 전수 등록" 1 "⛔ 이 실행에서 검증이 돌지 않은 하위 플러그인:$MODS_MISSING"
fi

# ── 보고 — --step 이 좁힌 실행은 부분 실행 표지로 끝난다(통과 기록을 남기지 않는다 — 출하 선택기가 같은 트리에 전체를 고르게)
if [ "$STEP_NARROW" -eq 1 ]; then
  report_and_exit "⛔ Step 경계(--step) — 회귀 오라클을 러너 ${#STEP_RUNNERS[@]}개 · 바꾼 스크립트 self-test ${#STEP_SELFTESTS[@]}개로 좁혔다 · 출하 게이트 아님"
fi
report_and_exit
