#!/bin/bash
# gpt-cli: real — --changed 실행이 고른 블록에 §4.5 check-gpt-flags(실제 GPT CLI --help)가 들 수 있다
# @health-scope: harness
# @slow: 트리 사본에서 부분 점검과 선검사를 경우마다 실제로 돈다
# health-check 경로별 검사 선택 fixture (H2-9 · GPT H-015) — 선택 규칙과 부분 실행 표지를 동작으로 본다.
#
# 이 트리의 health-check 를 인자만 바꿔 부른다(대부분 `--select-only` — 검사를 돌리지 않아 빠르다).
#   infra-path-full    `--changed scripts/md_section.py`        → mode=full (공용 인프라) · check 줄 0
#   unknown-path-full  `--changed some/new/thing.yaml`          → mode=full (미분류 = 전체) · check 줄 0
#   doc-path-subset    `--changed <modules 의 system-reminders>` → mode=subset · 문서 lint 4종 · 그 파일 이름을 적은 러너(실행 때 grep)
#                      전부 선택 · 이 러너 자신과 parallel-runners(그 파일을 읽지 않는다)는 미선택. 이름 적은 러너가 0개면 lint 만 단언한다
#   prints-selection   선택 없이 실제 부분 실행 한 번(docs 아래 없는 경로 — 싼 러너만 걸린다) → 선택 줄 · PARTIAL 줄(선택 N개)이
#                      총평 앞에 찍히고 · 고른 검사 행만 있고 · exit 이 총평과 맞는다
#   end-load-elapsed   같은 부분 실행의 MACHINE-LOAD 두 줄 — 끝 줄만 `elapsed=<초>s` 로 끝난다(스크립트 시작부터 벽시계 초 · 관측 칸 · 임계 없음)
#   ship-full         `--ship --changed <같은 문서>`            → mode=full (출하는 언제나 전체)
#   script-path-subset `--changed <출하 게이트 스크립트>`        → mode=subset · 그 스크립트 self-test · 그것을 부르는 출하 범위 러너 ·
#                      health 러너 미선택(health-check 가 적은 이름 목록은 호출이 아니다 · F-861)
#   script-selftest-row `--changed <러너 없는 스크립트>` 실제 부분 실행 → `✅ 바뀐 스크립트 self-test (<이름>)` 행이 찍힌다(F-861)
#   f966-preflight-list-derived   PREFLIGHT 배열의 함수가 모두 전체 실행 본문에서 같은 이름으로 불린다(본문 한 벌) · 이 트리의 --preflight 가
#                      exit 0 · 배열 수만큼 행 · 선검사 표지가 총평 앞(긴 검사 행이 끼면 행 수가 어긋난다)
#   f966-preflight-no-claude-call 같은 실행에서 PATH 앞의 claude 스텁(불리면 표지 파일)을 부르지 않는다
#   f966-preflight-fail-exit1     깨끗한 사본에 계약 위반(미등재 arxiv 인용) → exit 1 · 행 수 = 배열 수(긴 검사를 시작하지 않는다) ·
#                      사본에서 검사기 하나를 지우면 사전조건 부재 exit 2 · 어느 검사도 시작하지 않는다(표 없음)
#   f966-preflight-no-record-pass 깨끗한 git 사본 · 실행별 FZ_RUN_STATE · FZ_HEALTH_FRESH 비움: --preflight 통과 뒤 --plan-reuse 가
#                      'PLAN full reason=no-record' · 같은 트리에 --record-pass 를 명시로 쓴 뒤엔 'PLAN reuse'(양성 대조)
#   f975-preflight-wiring-lint    깨끗한 사본의 러너 하나에 선언 없는 모드 비교를 심으면 --preflight 가 `⛔ health-check 배선 대조` 행 · exit 1
#                      (배열에서 배선 lint 를 빼면 그 행이 없어 FAIL — F-975)
#   f966-preflight-missing-tool-exit2 필수 도구(git)만 뺀 PATH(지금 PATH 의 실행 파일 링크 폴더)에서 --preflight → exit 2 ·
#                      `⛔ 사전조건 부재: git` 한 줄 · 표 행 없음(어느 검사도 시작하지 않는다 · F-980)
#   f966-preflight-derived-from-marker 손 목록 배열(`PREFLIGHT=(chk_…)`)이 없고 선검사 목록이 함수 정의 줄의 `@preflight` 표지에서 나온다 ·
#                      규칙 사본 · diff 파서 함수가 표지를 갖는다 · 이 트리 --preflight 행 수 = 표지 수
#   f966-marker-flip-follows 사본에서 배선 대조 함수의 표지를 빼면 --preflight 에서 그 행이 빠지고 행 수가 하나 준다(목록이 표지를 따른다)
#   f982-preflight-rule-copy-exit1 사본에 ID 정규식 자릿수가 다른 스크립트를 심으면 --preflight 가 `⛔ 규칙 사본 대조`(id-grammar) · exit 1
#   f982-preflight-diff-parser-exit1 사본에 선언 없는 diff 접두사 판정 파일을 심으면 --preflight 가 `⛔ diff 파서 선언` · exit 1
#   f1043-preflight-portability-exit1 사본의 GPT reviewer 리뷰 카탈로그 공유 블록 안에 프레임워크 낱말 행을 심으면 --preflight 가 `⛔ GPT 스킬 이식성` · exit 1(F-1043)
#   f1043-preflight-rows-once     깨끗한 --preflight 에서 @preflight 함수 본문의 행 이름(record · record3 첫 인자)마다 표 행이 정확히 하나(F-1043 ·
#                                 행 수만 보면 한 함수가 두 행 · 다른 함수가 0 행이어도 지나간다)
#   f1078-preflight-ceiling-exit1 사본의 스킬 본문(fz-review)을 상한 넘게 키우면 --preflight 가 `⛔ 제약 부하 상한` · exit 1(F-1078)
#   f982-full-and-preflight-same-fn 두 검사기를 부르는 줄은 각 함수 본문에만 있고(lint_diff_parsers 2줄 · check_rule_copies 1줄) 전체 실행은
#                      그 함수를 이름 한 줄로 부른다 — 선검사와 전체 실행이 같은 함수다
#   f975-wiring-lint-exit-matrix 사본의 배선 검사기 자리에 스텁 다섯(exit 0 · 1 · 표지 없는 2 · UNRUN 2 · UNRUN+traceback 2)을 차례로 두고
#                      --preflight 의 배선 대조 행 표지 · 비고 · exit 를 옛 전체 블록(record3) 판정과 대조한다(전체 진입점은 부르지 않는다 · F-980)
# 출력: 셀마다 `<셀>: PASS|FAIL <근거>` · 끝에 `health-select: PASS|FAIL`
# exit: 0 전건 통과 · 1 셀 FAIL · 2 준비 실패(health-check · python3 부재 — `UNRUN:` 표지)
#   ⛔ 선택기가 없는 트리(기준 트리)는 health-check 가 새 인자를 거부한다(exit 2) — 그것은 준비 실패가 아니라 셀 FAIL 이다.
#      그래서 준비 단계는 선택기 파일의 존재를 보지 않는다.
# ⛔ 문서 경로를 한 낱말로 적지 않는다(폴더 · 이름을 나눠 조립) — 적으면 선택기 규칙 ①(이름)이 이 러너를 그 문서에 기대는 러너로 읽어
#    doc-path-subset 이 자기 자신을 고르고, prints-selection 은 자기 자신을 다시 부른다.
# ⛔ 중첩 재귀 가드: 이 러너가 부르는 health-check 는 FZ_HEALTH_SELECT_FIXTURE=1 로 돈다. 그 안에서 이 러너가 다시 불리면
#    `UNRUN:` 을 내고 exit 2 로 끝낸다 — 돌지 않았으니 통과가 아니다. prints-selection 은 탐침이 health 러너를 끌어오면
#    돌리기 전에 FAIL 로 멈춘다(가드는 그 단언이 빠졌을 때의 그물이다).
set -u
if [ -n "${FZ_HEALTH_SELECT_FIXTURE:-}" ]; then
  echo "UNRUN: 중첩 실행 — 바깥 health-select fixture 가 부른 health-check 안이다"
  exit 2
fi
R="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../../.." && pwd)"
[ -f "$R/scripts/health-check.sh" ] || { echo "UNRUN: SETUP health-check 없음: $R"; exit 2; }
command -v python3 >/dev/null 2>&1 || { echo "UNRUN: SETUP python3 없음"; exit 2; }

SELF_REL="tests/fixtures/health/select/run.sh"
D_DIR=modules D_NAME=system-reminders
DOC="$D_DIR/$D_NAME.md"
PROBE="docs/zz-health-select-probe-$$.md"   # 없는 경로 — 분류는 문자열로만 하므로 문서로 읽힌다
LINTS="lint_contracts.py lint_recurrence.py lint_doc_freshness.py check_single_source.py"

FAILN=0
ok() { echo "$1: PASS $2"; }
no() { echo "$1: FAIL $2"; FAILN=$((FAILN + 1)); }
# run_hc <인자…> → OUT · RC
run_hc() { OUT="$(cd "$R" && FZ_HEALTH_SELECT_FIXTURE=1 bash "$R/scripts/health-check.sh" "$@" 2>&1)"; RC=$?; }
mode_of() { printf '%s\n' "$OUT" | sed -n 's/^HEALTH-SELECT mode=\([a-z]*\) reason=\(.*\)$/\1 \2/p' | head -1; }
checks_of() { printf '%s\n' "$OUT" | sed -n 's/^HEALTH-SELECT check=\([^ ]*\).*/\1/p'; }
last() { printf '%s\n' "$OUT" | tail -1 | cut -c1-160; }

# full 셀 공통 — <셀> <기대 reason 접두> <인자…>
full_case() {
  local name="$1" want="$2" m
  shift 2
  run_hc "$@"
  m="$(mode_of)"
  if [ "$RC" -eq 0 ] && [ "${m%% *}" = full ] && [ -z "$(checks_of)" ]; then
    case "${m#* }" in
      "$want"*) ok "$name" "mode=full reason=${m#* } · check 줄 0" ;;
      *) no "$name" "mode=full 이지만 reason='${m#* }' (기대 ${want}…)" ;;
    esac
  else
    no "$name" "rc=$RC mode='${m:-없음}' check $(checks_of | grep -c .)줄 — $(last)"
  fi
}

full_case infra-path-full "infra:" --changed scripts/md_section.py --select-only
full_case unknown-path-full "unknown:" --changed some/new/thing.yaml --select-only

# ── doc-path-subset
run_hc --changed "$DOC" --select-only
m="$(mode_of)"; sel="$(checks_of)"; why=""; namers=""
[ "$RC" -eq 0 ] || why="$why rc=$RC($(last))"
[ "${m%% *}" = subset ] || why="$why mode='${m:-없음}'"
for l in $LINTS; do
  printf '%s\n' "$sel" | grep -qxF "$l" || why="$why lint 빠짐:$l"
done
for r in "$R"/tests/fixtures/*/*/run.sh "$R"/tests/workflows/*.js; do
  [ -f "$r" ] || continue
  grep -qF -- "$D_NAME.md" "$r" || continue
  rel="${r#"$R"/}"
  namers="$namers $rel"
  printf '%s\n' "$sel" | grep -qxF "$rel" || why="$why 이름 적은 러너 빠짐:$rel"
done
printf '%s\n' "$sel" | grep -qxF "$SELF_REL" && why="$why 자기 자신이 골라졌다(그 문서를 읽지 않는다)"
printf '%s\n' "$sel" | grep -q 'parallel-runners' && why="$why 전체 점검을 세 번 도는 러너가 골라졌다(그 문서를 읽지 않는다)"
if [ -z "$why" ]; then
  ok doc-path-subset "mode=subset · lint 4 · 이름 적은 러너${namers:- 0개(lint 만 단언)} · 선택 $(printf '%s\n' "$sel" | grep -c .)개 · 자기 자신 제외"
else
  no doc-path-subset "${why# }"
fi

# ── prints-selection — 탐침 선택을 먼저 보고(싼가 · health 러너를 안 끄는가) 같은 탐침으로 실제 부분 실행을 한 번 돈다
run_hc --changed "$PROBE" --select-only
PRE="$OUT"; PRE_RC=$RC; PRE_MODE="$(mode_of)"; PRE_SEL="$(checks_of)"
if [ "$PRE_RC" -ne 0 ] || [ "${PRE_MODE%% *}" != subset ]; then
  no prints-selection "탐침 선택 실패 rc=$PRE_RC mode='${PRE_MODE:-없음}' — $(last)"
elif printf '%s\n' "$PRE_SEL" | grep -q '^tests/fixtures/health/'; then
  no prints-selection "탐침이 health 러너를 끌어온다 — 재귀 · 장시간 위험이라 돌리지 않는다: $(printf '%s\n' "$PRE_SEL" | grep '^tests/fixtures/health/' | tr '\n' ' ')"
else
  run_hc --changed "$PROBE"
  n="$(printf '%s\n' "$PRE_SEL" | grep -c .)"
  banner="⛔ 부분 실행(PARTIAL) — 출하 게이트 아님 · 선택 ${n}개"
  why=""
  while IFS= read -r l; do
    printf '%s\n' "$OUT" | grep -qxF -- "$l" || why="$why 선택 줄 없음:${l#HEALTH-SELECT }"
  done < <(printf '%s\n' "$PRE" | grep '^HEALTH-SELECT ')
  for row in "계약 lint" "출처 최신성" "단일 출처 계약" "재발 방지 lint"; do
    printf '%s\n' "$OUT" | grep -qE "^(✅|⛔|⏸) $row " || why="$why 행 없음:$row"
  done
  for row in "workflow 문법" "게이트 self-test" "plugin validate"; do
    printf '%s\n' "$OUT" | grep -qE "^(✅|⛔|⏸) $row " && why="$why 전체 전용 행이 돌았다:$row"
  done
  case "$RC" in
    0) verdict="✅ 전 검사 통과 (exit 0)" ;;
    1) verdict="⛔ 실패한 검사가 있다 (exit 1)" ;;
    2) verdict="⛔ 실행되지 못한 검사" ;;
    *) verdict="" ;;
  esac
  bline="$(printf '%s\n' "$OUT" | grep -nxF -- "$banner" | head -1 | cut -d: -f1)"
  vline=""
  [ -n "$verdict" ] && vline="$(printf '%s\n' "$OUT" | grep -nF -- "$verdict" | head -1 | cut -d: -f1)"
  if [ -z "$bline" ]; then why="$why PARTIAL 줄 없음('$banner')"; fi
  if [ -z "$vline" ]; then why="$why exit $RC 에 맞는 총평 없음"
  elif [ -n "$bline" ] && [ "$bline" -gt "$vline" ]; then why="$why PARTIAL 줄이 총평 뒤"; fi
  if [ -z "$why" ]; then
    ok prints-selection "선택 줄 $((n + 1))개 · '$banner' 가 총평 앞 · 고른 검사 행만 · exit $RC = 총평"
  else
    no prints-selection "${why# } · rc=$RC — $(last)"
  fi
  ml="$(printf '%s\n' "$OUT" | grep '^MACHINE-LOAD ')"
  if [ "$(printf '%s\n' "$ml" | grep -c .)" -eq 2 ] && ! printf '%s\n' "$ml" | head -1 | grep -q 'elapsed=' \
     && printf '%s\n' "$ml" | tail -1 | grep -qE ' elapsed=[0-9]+s$'; then
    ok end-load-elapsed "MACHINE-LOAD 2줄 · 끝 줄만 $(printf '%s\n' "$ml" | tail -1 | grep -oE 'elapsed=[0-9]+s$')"
  else
    no end-load-elapsed "MACHINE-LOAD 두 줄 중 끝 줄만 elapsed=<초>s 로 끝나야 한다 — $(printf '%s' "$ml" | tr '\n' '|')"
  fi
fi

full_case ship-full "ship" --ship --changed "$DOC" --select-only

# ── script-path-subset (F-861) — 스크립트 이름은 나눠 적는다(이 러너가 그 스크립트를 부르는 러너로 읽히지 않게)
S_FILE="scripts/check_release_sync"".sh"
run_hc --changed "$S_FILE" --select-only
m="$(mode_of)"; sel="$(checks_of)"; why=""
[ "$RC" -eq 0 ] || why="$why rc=$RC($(last))"
[ "${m%% *}" = subset ] || why="$why mode='${m:-없음}'"
RR_REL="tests/fixtures/leak-gates/release-range/""run.sh"   # 나눠 적는다 — 붙여 쓰면 선택기가 이 러너를 그 러너(→ 스크립트)를 부르는 러너로 읽는다
for w in "selftest:$S_FILE" "$RR_REL"; do
  printf '%s\n' "$sel" | grep -qxF "$w" || why="$why 빠짐:$w"
done
printf '%s\n' "$sel" | grep -q '^tests/fixtures/health/' && why="$why health 러너가 골라졌다:$(printf '%s\n' "$sel" | grep '^tests/fixtures/health/' | head -1)"
if [ -z "$why" ]; then
  ok script-path-subset "mode=subset · self-test · 출하 범위 러너 · 선택 $(printf '%s\n' "$sel" | grep -c .)개"
else
  no script-path-subset "${why# }"
fi

# ── script-selftest-row (F-861) — 선택만이 아니라 부분 실행이 그 self-test 를 실제로 돌려 행을 남기는가
S2_FILE="scripts/check_unmeasured_handoff"".py"   # 다른 스크립트가 부르지 않는 것 — 부르면 묶음 · 전체로 넓어져 이 셀의 장면이 아니다
run_hc --changed "$S2_FILE" --select-only
sel="$(checks_of)"
if [ "$RC" -ne 0 ] || ! printf '%s\n' "$sel" | grep -qxF "selftest:$S2_FILE" || printf '%s\n' "$sel" | grep -q '^tests/'; then
  no script-selftest-row "선택이 self-test 만이 아니다(러너가 끼면 돌리지 않는다) rc=$RC — $(printf '%s\n' "$sel" | tr '\n' ' ')"
else
  run_hc --changed "$S2_FILE"
  row="$(printf '%s\n' "$OUT" | grep -E "^(✅|⛔|⏸) 바뀐 스크립트 self-test \(${S2_FILE#scripts/}\) " | head -1)"
  case "$row" in
    "✅ "*) ok script-selftest-row "${row%% 0 *} · exit $RC" ;;
    *) no script-selftest-row "self-test 행 없음 · 통과 아님: '${row:-없음}' rc=$RC — $(last)" ;;
  esac
fi

# ── 출하 선검사 (F-966) — health-check --preflight
PF_SH="$R/scripts/health-check.sh"
PF_MOD=modules PF_GONE="lint_recur""rence.py"   # 문서 폴더 · 지울 검사기 경로는 나눠 적는다(머리 ⛔ — 검사기 경로를 적으면 그 파일의 문서 글롭이 이 러너 묶음에 든다)
PF_TMP="$(mktemp -d "${TMPDIR:-/tmp}/fz-preflight.XXXXXX")" || { echo "UNRUN: SETUP 임시 폴더를 만들지 못했다"; exit 2; }
trap 'rm -rf "$PF_TMP"' EXIT
PF_NAMES="$(sed -n 's/^\(chk_[a-z_]*\)() {.*@preflight.*/\1/p' "$PF_SH")"   # 선검사 목록 = 함수 정의 줄 표지(F-966)
PF_N="$(printf '%s\n' "$PF_NAMES" | grep -c .)"
# pf_rows — 표 행 수(끝 MACHINE-LOAD 줄 앞의 ✅ · ⛔ · ⏸ 줄)
pf_rows() { local l; l="$(printf '%s\n' "$OUT" | grep -n '^MACHINE-LOAD .* elapsed=' | tail -1 | cut -d: -f1)"
            [ -n "$l" ] || { echo -1; return; }; printf '%s\n' "$OUT" | head -n "$((l - 1))" | grep -cE '^(✅|⛔|⏸) '; }
# pf_copy <대상> — 이 트리의 추적 · 미추적(무시 제외) 파일을 담는다(지운 추적 파일은 뺀다)
pf_copy() { mkdir -p "$1" && (cd "$R" && git ls-files -co --exclude-standard -z \
              | while IFS= read -r -d '' f; do [ -e "$f" ] && printf '%s\0' "$f"; done | xargs -0 tar cf -) | (cd "$1" && tar xf -); }
pf_run() { local d="$1"; shift; OUT="$(cd "$d" && FZ_HEALTH_SELECT_FIXTURE=1 "$@" bash scripts/health-check.sh --preflight 2>&1)"; RC=$?; }

mkdir -p "$PF_TMP/bin" || { echo "UNRUN: SETUP 스텁 폴더"; exit 2; }
printf '#!/bin/sh\n: > "%s"\necho "9.9.9 (Claude Code)"\n' "$PF_TMP/claude-called" > "$PF_TMP/bin/claude" && chmod 755 "$PF_TMP/bin/claude" \
  || { echo "UNRUN: SETUP claude 스텁"; exit 2; }
pf_run "$R" env PATH="$PF_TMP/bin:$PATH"
why=""
[ "$PF_N" -ge 1 ] || why="$why PREFLIGHT 배열을 읽지 못했다"
for fn in $PF_NAMES; do
  grep -q "^$fn() {" "$PF_SH" || why="$why 정의 없음:$fn"
  [ "$(grep -cx "$fn" "$PF_SH")" -ge 1 ] || why="$why 전체 실행 호출 없음:$fn"
done
[ "$RC" -eq 0 ] || why="$why rc=$RC($(last))"
rows="$(pf_rows)"; [ "$rows" = "$PF_N" ] || why="$why 행 $rows ≠ 배열 $PF_N"
bl="$(printf '%s\n' "$OUT" | grep -n '^⛔ 선검사(PREFLIGHT)' | head -1 | cut -d: -f1)"
vl="$(printf '%s\n' "$OUT" | grep -n '^✅ 전 검사 통과' | head -1 | cut -d: -f1)"
{ [ -n "$bl" ] && [ -n "$vl" ] && [ "$bl" -lt "$vl" ]; } || why="$why 선검사 표지가 총평 앞에 없다"
if [ -z "$why" ]; then ok f966-preflight-list-derived "배열 ${PF_N}개 = 전체 실행 호출 · 행 $rows · 표지가 총평 앞 · exit 0"
else no f966-preflight-list-derived "${why# }"; fi
if [ ! -e "$PF_TMP/claude-called" ] && [ "$RC" -eq 0 ]; then ok f966-preflight-no-claude-call "PATH 앞 claude 스텁 미호출"
else no f966-preflight-no-claude-call "claude 스텁이 불렸다(또는 rc=$RC)"; fi
printf '%s\n' "$OUT" > "$PF_TMP/pf-clean.out"
f1043="$(python3 - "$PF_SH" "$PF_TMP/pf-clean.out" <<'PY'
import re, sys
sh = open(sys.argv[1], encoding="utf-8").read()
rows = [l.split(" ", 1)[1] for l in open(sys.argv[2], encoding="utf-8").read().splitlines() if l[:2] in ("✅ ", "⛔ ", "⏸ ")]
fns = re.findall(r"^(chk_[a-z_]*)\(\) \{.*@preflight", sh, re.M)
names, bad = {}, []
for fn in fns:
    body = sh.split(f"\n{fn}() {{", 1)[1].split("\n}\n", 1)[0]
    m = re.search(r'\brecord3? "([^"$]+)"', body)   # record3 · record(갈래마다 같은 이름) 첫 인자
    (names.__setitem__(m.group(1), 0) if m else bad.append(f"이름없음:{fn}"))
for r in rows:   # 행마다 가장 긴 이름에 배정 — 앞부분이 같은 이름(예: '회귀 오라클' · '회귀 오라클 미실행')을 둘로 세지 않는다
    hit = max((n for n in names if r.startswith(n + " ")), key=len, default=None)
    if hit is not None:
        names[hit] += 1
bad += [f"{n}={c}" for n, c in names.items() if c != 1]
print(f"함수 {len(fns)} · 이름 {len(names)}" if not bad and fns and len(names) == len(fns) else "BAD " + " ".join(bad or ["함수 0"]))
PY
)"
case "$f1043" in
  "함수 "*) ok f1043-preflight-rows-once "$f1043 · 이름마다 행 1" ;;
  *) no f1043-preflight-rows-once "${f1043:-판정기 출력 없음}" ;;
esac

why=""
if ! pf_copy "$PF_TMP/c1"; then no f966-preflight-fail-exit1 "사본을 만들지 못했다"
else
  printf '근거 (arxiv 2401.99999) 실증\n' > "$PF_TMP/c1/$PF_MOD/zz-preflight-probe.md"
  pf_run "$PF_TMP/c1" env
  rows="$(pf_rows)"
  { [ "$RC" -eq 1 ] && [ "$rows" = "$PF_N" ] && printf '%s\n' "$OUT" | grep -qF '⛔ 실패한 검사가 있다 (exit 1)'; } \
    || why="$why 위반: rc=$RC 행 $rows($(last))"
  rm -f "$PF_TMP/c1/$PF_MOD/zz-preflight-probe.md" "$PF_TMP/c1/scripts/$PF_GONE"
  pf_run "$PF_TMP/c1" env
  rows="$(pf_rows)"
  { [ "$RC" -eq 2 ] && [ "$rows" = -1 ] && printf '%s\n' "$OUT" | grep -qF "⛔ 검사 스크립트 부재: scripts/$PF_GONE"; } \
    || why="$why 검사기 부재: rc=$RC 행 $rows($(last))"
  if [ -z "$why" ]; then ok f966-preflight-fail-exit1 "위반 exit 1 · 행 $PF_N(긴 검사 없음) · 검사기 부재 exit 2 · 검사 시작 전"
  else no f966-preflight-fail-exit1 "${why# }"; fi
fi

# f966-preflight-derived-from-marker — 손 목록이 없고 표지가 목록을 만든다(위 첫 실행의 행 수 = 표지 수는 list-derived 가 잰다)
why=""
! grep -qE '^PREFLIGHT=\((chk_|[a-z])' "$PF_SH" || why="$why 손 목록 배열이 남아 있다"
grep -q '^PREFLIGHT=.*@preflight' "$PF_SH" || why="$why PREFLIGHT 가 표지에서 나오지 않는다"
for fn in chk_rule_copies chk_diff_parsers; do printf '%s\n' "$PF_NAMES" | grep -qx "$fn" || why="$why 표지 없음:$fn"; done
if [ -z "$why" ]; then ok f966-preflight-derived-from-marker "손 목록 0 · 표지 ${PF_N}개(규칙 사본 · diff 파서 포함)"
else no f966-preflight-derived-from-marker "${why# }"; fi

# f966-marker-flip-follows — 사본에서 배선 대조 함수의 표지를 뺀다
why=""
if ! pf_copy "$PF_TMP/c5"; then no f966-marker-flip-follows "사본을 만들지 못했다"
else
  python3 - "$PF_TMP/c5/scripts/health-check.sh" <<'PY' || why="$why 표지 빼기 실패"
import sys
p = sys.argv[1]; s = open(p, encoding="utf-8").read()
a = "chk_health_wiring() {   # @preflight\n"
assert s.count(a) == 1
open(p, "w", encoding="utf-8").write(s.replace(a, "chk_health_wiring() {\n"))
PY
  pf_run "$PF_TMP/c5" env
  rows="$(pf_rows)"
  { [ "$RC" -eq 0 ] && [ "$rows" = "$((PF_N - 1))" ] && ! printf '%s\n' "$OUT" | grep -qE '^(✅|⛔|⏸) health-check 배선 대조'; } \
    || why="$why rc=$RC 행 $rows(기대 $((PF_N - 1)))($(last))"
  if [ -z "$why" ]; then ok f966-marker-flip-follows "표지를 빼면 배선 대조 행이 빠진다 · 행 $((PF_N - 1))"
  else no f966-marker-flip-follows "${why# }"; fi
fi

# f982-preflight-rule-copy-exit1 — 사본에 ID 정규식 자릿수가 다른 스크립트를 심는다
why=""
if ! pf_copy "$PF_TMP/c6"; then no f982-preflight-rule-copy-exit1 "사본을 만들지 못했다"
else
  printf '# lint:no-root-anchor — 선검사 시험 탐침(루트를 읽지 않는다)\nimport re\nID = re.compile(r"F-\\d{4,}")\n' > "$PF_TMP/c6/scripts/zz_idgram_probe.py"
  pf_run "$PF_TMP/c6" env
  row="$(printf '%s\n' "$OUT" | grep -E '^(✅|⛔|⏸) 규칙 사본 대조' | head -1)"
  { [ "$RC" -eq 1 ] && case "$row" in "⛔ "*id-grammar*) true ;; *) false ;; esac; } || why="$why rc=$RC 행 '${row:-없음}'($(last))"
  if [ -z "$why" ]; then ok f982-preflight-rule-copy-exit1 "ID 자릿수 위반 → ⛔ 규칙 사본 대조(id-grammar) · exit 1"
  else no f982-preflight-rule-copy-exit1 "${why# }"; fi
fi

# f1043-preflight-portability-exit1 — 사본의 GPT reviewer 리뷰 카탈로그 공유 블록 안에 프레임워크 낱말 행 하나를 심는다(F-1043)
why=""
if ! pf_copy "$PF_TMP/c8"; then no f1043-preflight-portability-exit1 "사본을 만들지 못했다"
elif ! python3 -c 'import sys,pathlib;p=pathlib.Path(sys.argv[1]);e="<!-- shared:"+"catalog-review end -->\n";t=p.read_text(encoding="utf-8");n=t.count(e);p.write_text(t.replace(e,"| 탐침 | SwiftUI ForEach 행이 같은 입력에도 다시 실행되는가 |\n"+e),encoding="utf-8");sys.exit(0 if n==1 else 1)' "$PF_TMP/c8/gpt-skills/fz-reviewer/SKILL.md"; then no f1043-preflight-portability-exit1 "카탈로그 블록 끝 표지가 1번이 아니다"
else
  pf_run "$PF_TMP/c8" env
  row="$(printf '%s\n' "$OUT" | grep -E '^(✅|⛔|⏸) GPT 스킬 이식성' | head -1)"
  { [ "$RC" -eq 1 ] && case "$row" in "⛔ "*) true ;; *) false ;; esac; } || why="$why rc=$RC 행 '${row:-없음}'($(last))"
  if [ -z "$why" ]; then ok f1043-preflight-portability-exit1 "GPT 스킬 본문 프레임워크 낱말 → ⛔ GPT 스킬 이식성 · exit 1"
  else no f1043-preflight-portability-exit1 "${why# }"; fi
fi

# f1078-preflight-ceiling-exit1 — 사본의 fz-review 본문 끝에 글자 4000 자를 붙여 글자÷4 를 동결값 × 1.10 위로 올린다(F-1078)
why=""
if ! pf_copy "$PF_TMP/c9"; then no f1078-preflight-ceiling-exit1 "사본을 만들지 못했다"
elif ! python3 -c 'import sys,pathlib;p=pathlib.Path(sys.argv[1]);p.write_text(p.read_text(encoding="utf-8")+"\n"+"가"*4000+"\n",encoding="utf-8")' "$PF_TMP/c9/skills/fz-review/SKILL.md"; then
  no f1078-preflight-ceiling-exit1 "본문을 키우지 못했다"
else
  pf_run "$PF_TMP/c9" env
  row="$(printf '%s\n' "$OUT" | grep -E '^(✅|⛔|⏸) 제약 부하 상한' | head -1)"
  { [ "$RC" -eq 1 ] && case "$row" in "⛔ "*fz-review*) true ;; *) false ;; esac; } || why="$why rc=$RC 행 '${row:-없음}'($(last))"
  if [ -z "$why" ]; then ok f1078-preflight-ceiling-exit1 "스킬 본문 상한 초과 → ⛔ 제약 부하 상한 · exit 1"
  else no f1078-preflight-ceiling-exit1 "${why# }"; fi
fi

# f982-preflight-diff-parser-exit1 — 사본에 선언 없는 diff 접두사 판정 파일을 심는다(tests 아래 — 스크립트 폴더 lint 와 겹치지 않게)
why=""
if ! pf_copy "$PF_TMP/c7"; then no f982-preflight-diff-parser-exit1 "사본을 만들지 못했다"
else
  mkdir -p "$PF_TMP/c7/tests/zz-dp-probe" && printf 'for line in d:\n    if line.startswith("%s "):\n        pass\n' '+++' > "$PF_TMP/c7/tests/zz-dp-probe/probe.py"   # 접두사는 인자로 — 이 러너가 diff 판정 신호를 갖지 않게
  pf_run "$PF_TMP/c7" env
  row="$(printf '%s\n' "$OUT" | grep -E '^(✅|⛔|⏸) diff 파서 선언' | head -1)"
  { [ "$RC" -eq 1 ] && case "$row" in "⛔ "*) true ;; *) false ;; esac; } || why="$why rc=$RC 행 '${row:-없음}'($(last))"
  if [ -z "$why" ]; then ok f982-preflight-diff-parser-exit1 "선언 없는 diff 접두사 판정 → ⛔ diff 파서 선언 · exit 1"
  else no f982-preflight-diff-parser-exit1 "${why# }"; fi
fi

# f982-full-and-preflight-same-fn — 검사기 호출은 함수 본문에만 · 전체 실행은 이름 한 줄로 부른다
why=""
PF_DP="lint_diff""_parsers.py" PF_RCP="check_rule""_copies.py"   # 검사기 경로는 나눠 적는다(머리 ⛔ — 적으면 그 검사기의 글롭이 이 러너를 묶는다)
[ "$(grep -c "scripts/$PF_DP" "$PF_SH")" = 2 ] || why="$why diff 파서 lint 호출 줄 $(grep -c "scripts/$PF_DP" "$PF_SH")(기대 2 — 함수 본문)"
[ "$(grep -c "scripts/$PF_RCP" "$PF_SH")" = 1 ] || why="$why 규칙 사본 검사 호출 줄 $(grep -c "scripts/$PF_RCP" "$PF_SH")(기대 1)"
for fn in chk_diff_parsers chk_rule_copies; do
  [ "$(grep -cx "$fn" "$PF_SH")" -ge 1 ] || why="$why 전체 실행 호출 없음:$fn"
  grep -q "^$fn() {.*@preflight" "$PF_SH" || why="$why 표지 없음:$fn"
done
if [ -z "$why" ]; then ok f982-full-and-preflight-same-fn "검사기 호출은 함수 본문에만 · 전체 실행은 함수 이름 한 줄 · 둘 다 표지"
else no f982-full-and-preflight-same-fn "${why# }"; fi

# f975-preflight-wiring-lint (F-975) — 심을 러너는 사본에서 글롭으로 고른다(경로를 한 낱말로 적지 않는다) · 심는 비교는 따옴표 이음 줄(배선 lint 규칙)
why=""
if ! pf_copy "$PF_TMP/c3"; then no f975-preflight-wiring-lint "사본을 만들지 못했다"
else
  V="$(cd "$PF_TMP/c3" && ls tests/fixtures/*/*/run.sh | head -1)"
  printf '%s\n' \
    '[ "${1:-}" = --zz-probe ] && exit 0' >> "$PF_TMP/c3/$V"
  pf_run "$PF_TMP/c3" env
  { [ -n "$V" ] && [ "$RC" -eq 1 ] && printf '%s\n' "$OUT" | grep -q '^⛔ health-check 배선 대조'; } || why="$why 러너=${V:-없음} rc=$RC($(last))"
  if [ -z "$why" ]; then ok f975-preflight-wiring-lint "선언 없는 모드를 받는 러너 → 배선 대조 행 실패 · exit 1"
  else no f975-preflight-wiring-lint "${why# }"; fi
fi

# f966-preflight-missing-tool-exit2 (F-980) — 지금 PATH 의 실행 파일을 git 만 빼고 링크한 폴더 하나를 PATH 로 준다(bash · python3 는 남는다)
why="" NG="$PF_TMP/nogit"
if ! python3 - "$NG" "$PATH" <<'PY'
import os, sys
d, path = sys.argv[1], sys.argv[2]
os.makedirs(d, exist_ok=True)
for p in path.split(os.pathsep):
    if not p or not os.path.isdir(p):
        continue
    for n in sorted(os.listdir(p)):
        f, to = os.path.join(p, n), os.path.join(d, n)
        if n == "git" or os.path.lexists(to) or not (os.path.isfile(f) and os.access(f, os.X_OK)):
            continue
        os.symlink(f, to)
PY
then no f966-preflight-missing-tool-exit2 "git 을 뺀 PATH 폴더를 만들지 못했다"
elif [ -e "$NG/git" ] || [ ! -e "$NG/python3" ]; then no f966-preflight-missing-tool-exit2 "PATH 폴더가 git 을 갖거나 python3 이 없다"
else
  pf_run "$R" env PATH="$NG"
  rows="$(pf_rows)"
  extra="$(printf '%s\n' "$OUT" | grep -E '^(✅|⛔|⏸) ' | grep -vxF '⛔ 사전조건 부재: git' | head -1)"
  { [ "$RC" -eq 2 ] && [ "$rows" = -1 ] && printf '%s\n' "$OUT" | grep -qxF '⛔ 사전조건 부재: git' && [ -z "$extra" ]; } \
    || why="$why rc=$RC 행 $rows · 다른 표지 '${extra:-없음}'($(last))"
  if [ -z "$why" ]; then ok f966-preflight-missing-tool-exit2 "git 없는 PATH → 사전조건 부재 exit 2 · 표 없음(검사 시작 전)"
  else no f966-preflight-missing-tool-exit2 "${why# }"; fi
fi

# f975-wiring-lint-exit-matrix (F-980) — 배선 대조가 함수로 옮겨 가도 판정은 옛 전체 블록의 record3 그대로다: 표지 있는 exit 2 만 미실행(⏸ ·
#    선검사 exit 2) · 표지 없는 exit 2 와 traceback 은 실패(⛔ · exit 1). 사본 하나에서 스텁만 바꿔 --preflight 를 다섯 번 돈다
why="" PF_HW="check_health""_wiring.py"
if ! pf_copy "$PF_TMP/c4"; then no f975-wiring-lint-exit-matrix "사본을 만들지 못했다"
elif [ ! -f "$PF_TMP/c4/scripts/$PF_HW" ]; then no f975-wiring-lint-exit-matrix "사본에 배선 검사기가 없다"
else
  for m in "0|ok|0|✅|" "1|bad|1|⛔|zz-probe 배선 위반" "2|plain|1|⛔|UNRUN 표지 없는 exit 2 — 실패로 센다" \
           "2|unrun|2|⏸|미실행 — UNRUN: zz-probe 측정 불가" "2|unrun-tb|1|⛔|exit 2 + traceback — 실패로 센다"; do
    IFS='|' read -r sx kind wx wm wn <<< "$m"
    case "$kind" in
      ok) body='print("배선 일치 (zz-probe)")' ;;
      bad) body='print("✗ zz-probe 배선 위반")' ;;
      plain) body='print("zz-probe 검사기 고장")' ;;
      unrun) body='print("UNRUN: zz-probe 측정 불가")' ;;
      unrun-tb) body='print("UNRUN: zz-probe 측정 불가"); print("Traceback (most recent call last):")' ;;
    esac
    printf '# lint:no-root-anchor — 선검사 판정 행렬 시험용 스텁이다(루트를 읽지 않는다 · 층 방향 허용 표의 쌍 mods/fz-guard 를 남긴다)\nimport sys\n%s\nsys.exit(%s)\n' "$body" "$sx" > "$PF_TMP/c4/scripts/$PF_HW" || { why="$why [$kind] 스텁 쓰기 실패"; continue; }
    pf_run "$PF_TMP/c4" env
    row="$(printf '%s\n' "$OUT" | grep -E '^(✅|⛔|⏸) health-check 배선 대조' | head -1)"
    case "$row" in "$wm "*) ;; *) why="$why [$kind] 행 '${row:-없음}'(기대 $wm)" ;; esac
    [ -z "$wn" ] || case "$row" in *"$wn"*) ;; *) why="$why [$kind] 비고에 '$wn' 없음" ;; esac
    [ "$RC" = "$wx" ] || why="$why [$kind] exit $RC(기대 $wx · $(last))"
  done
  if [ -z "$why" ]; then ok f975-wiring-lint-exit-matrix "exit 0 ✅ · 1 ⛔ · 표지 없는 2 ⛔ · UNRUN 2 ⏸ exit 2 · UNRUN+traceback ⛔ — record3 판정 그대로"
  else no f975-wiring-lint-exit-matrix "${why# }"; fi
fi

why="" C2="$PF_TMP/c2" RS="$PF_TMP/runstate"
pf_git() { GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_NOSYSTEM=1 git -C "$C2" -c user.name=t -c user.email=t@example.invalid \
             -c commit.gpgsign=false -c core.hooksPath=/dev/null "$@"; }
if ! pf_copy "$C2" || ! pf_git init -q || ! pf_git add -A || ! pf_git commit -qm base --no-verify; then
  no f966-preflight-no-record-pass "깨끗한 git 사본을 만들지 못했다"
else
  pf_run "$C2" env -u FZ_HEALTH_FRESH FZ_RUN_STATE="$RS"
  [ "$RC" -eq 0 ] || why="$why 선검사 rc=$RC($(last))"
  p1="$(cd "$C2" && env -u FZ_HEALTH_FRESH FZ_RUN_STATE="$RS" python3 scripts/health_select.py --plan-reuse "$C2" --out "$PF_TMP/d1" 2>&1 | head -1)"
  (cd "$C2" && env -u FZ_HEALTH_FRESH FZ_RUN_STATE="$RS" python3 scripts/health_select.py --record-pass "$C2" --via full >/dev/null 2>&1)
  p2="$(cd "$C2" && env -u FZ_HEALTH_FRESH FZ_RUN_STATE="$RS" python3 scripts/health_select.py --plan-reuse "$C2" --out "$PF_TMP/d2" 2>&1 | head -1)"
  case "$p1" in "PLAN full reason=no-record"*) ;; *) why="$why 선검사 뒤 '$p1'(기대 PLAN full reason=no-record)" ;; esac
  case "$p2" in "PLAN reuse "*) ;; *) why="$why 명시 기록 뒤 '$p2'(기대 PLAN reuse — 양성 대조)" ;; esac
  if [ -z "$why" ]; then ok f966-preflight-no-record-pass "선검사 뒤 no-record · 명시 기록 뒤 reuse"
  else no f966-preflight-no-record-pass "${why# }"; fi
fi

echo
if [ "$FAILN" -eq 0 ]; then echo "health-select: PASS"; exit 0; fi
echo "health-select: FAIL (${FAILN}셀)"
exit 1
