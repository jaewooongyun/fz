#!/bin/bash
# modes: --scope caller=manual last-pass=7b89bd4 result=launcher 9 PASS(24.8s)(2026-11-05 배선 감사) · wrapper 는 기본 실행
# 실패 주입 — GPT 호출 경로의 실패가 "완료" 로 보고되지 않는다.
#   --scope wrapper (S24a · 기본): 래퍼(gpt-exec.sh)에 CLI 비정상 종료 · 빈 출력 · 스키마 위반을 주입한다.
#     review --base 의 변경 파일 수(F-628 — 작업 트리 · 인덱스 · 미추적 포함 · merge-base 조회 실패 = 11 · CLI 미호출)도 본다.
#     판정: 래퍼 exit 가 12 / 13 / 14 이고, 성공 표시(GATE-PASS)를 내지 않으며, stderr 에 GATE-FAIL 이 있다.
#   --scope launcher (S24b): 독립 첫 패스 런처(gpt_independent.sh)를 실제로 실패시키고 그 산출을 소비자에 넣는다 —
#     review 는 review_merge.py(시간 초과 · 오염 · 격리 미적용 · stale), plan 은 plan_divergence.py(planner 거부 · 시간 초과 · 금지 입력).
#     판정: 런처 exit 가 기대값이고 성공 줄(INDEPENDENT OK)이 없으며, 소비자가 거부(1) 또는 입력 불가(2)로 끝나고 산출 파일을 쓰지 않는다.
# 대조: 주입 없는 호출은 성공해야 한다 — 그래야 실패가 주입 때문임을 안다.
# ⛔ 실제 GPT CLI 를 부르지 않는다 — PATH 앞에 가짜 CLI(공용 도우미 ../_shim/shim_env.sh 의 홈 밖 shim 사본 · 합성 CLI 홈 · 로컬 자동 로드 표) ·
#    wrapper 는 도우미 감싸개로 래퍼를 부르고 합성 HOME 으로 돈다 · launcher 의 HOME 은 임시 "실제 홈"(CODEX_HOME = 그 .codex — 합성 인증)이고
#    런처도 도우미 감싸개(SHIM_WRAP_TARGET=런처)로 부른다 · rollout 은 현행 꼴 틀(허용 목록 turn 문맥 · 주 세션 계보)을 shim 앞 감싸개가 호출 때 채운다.
# ⛔ Lead 세션의 GPT 모델·effort 선택이 argv 로 새지 않게 선택 폴더를 격리한다(판정은 그대로) — wrapper 는 임시 FZ_GPT_CHOICE_DIR,
#    launcher 는 env -u FZ_GPT_CHOICE_DIR · 고정 세션 id(선택 폴더가 임시 홈 아래로 정해지고 그 id 의 선택 파일은 없다).
set -u
SCOPE="wrapper"
[ "${1:-}" = "--scope" ] && SCOPE="${2:-}"
case "$SCOPE" in
  wrapper|launcher) ;;
  *) echo "UNRUN  scope '$SCOPE' 의 셀은 없다 — wrapper · launcher 만 구현한다"; exit 2 ;;
esac

R="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../../.." && pwd)"
WRAP="${FZ_GPT_EXEC_UNDER_TEST:-$R/scripts/gpt-exec.sh}"
T="$(mktemp -d)"; trap 'rm -rf "$T"' EXIT
# 공용 shim 도우미 — shim 사본(홈 밖) PATH 맨 앞 · 합성 CLI 홈(CODEX_HOME) · 로컬 자동 로드 표(FZ_RUN_STATE) · 래퍼 감싸개. 래퍼는 감싸개로
#   부른다(래퍼가 CLI 를 env -i 로 띄워 셀의 FZ_SHIM_* 는 감싸개가 쓴 shim 옆 지시 파일로만 닿는다). launcher scope 는 같은 감싸개의
#   SHIM_WRAP_TARGET 을 런처로 바꿔 부르고, PATH 맨 앞에 shim 앞 감싸개(rollout 틀 채움)를 더 둔다
. "$R/tests/fixtures/gpt/_shim/shim_env.sh" || { echo "UNRUN  공용 shim 도우미를 읽지 못했다"; exit 2; }
shim_env_setup "$T/shim" "$WRAP" || { echo "UNRUN  공용 shim 도우미 준비 실패"; exit 2; }
WRAP="$SHIM_WRAP"
fail=0

if [ "$SCOPE" = "launcher" ]; then
  L="${FZ_GPT_INDEPENDENT_UNDER_TEST:-$R/scripts/gpt_independent.sh}"
  S="$R/tests/fixtures/gpt/independent-arm"   # 정상 표본(review · plan)
  H="$T/realhome"; mkdir -p "$H/.codex" "$H/.claude/projects/p"
  echo '{"fake":"auth"}' > "$H/.codex/auth.json"; printf 'model = "m-test"\n' > "$H/.codex/config.toml"
  IN="$T/in"; mkdir -p "$IN/base/src" "$IN/head/src"
  printf '# 요구\n주문 취소 시 알림을 끊는다 REQ-MARK-9\n' > "$IN/requirement.md"; cp "$IN/requirement.md" "$IN/plan-v2.md"
  printf 'diff --git a/src/a.ts b/src/a.ts\n--- a/src/a.ts\n+++ b/src/a.ts\n@@ -1 +1 @@\n-a\n+b\n' > "$IN/diff.patch"
  echo a > "$IN/base/src/a.ts"; echo b > "$IN/head/src/a.ts"
  # shim 앞 감싸개(independent-arm 러너와 같은 꼴) — 래퍼 사후 송신 스캔은 이번 호출 rollout 의 turn cwd 가 ISO 안이고 이 세션 계보일 것을 요구한다.
  #   ISO 경로는 호출 때 정해지므로 roll() 은 @ISO@ · @CWD@ 자리표시 틀을 만들고, 이 감싸개(홈 밖 · shim 사본을 절대 경로로 exec)가 호출 때 채워
  #   shim 의 FZ_SHIM_SESSION_ROLLOUT(주 세션)으로 넘긴다. ⛔ FZ_SHIM_ROLLOUT(계보 밖 사본)은 쓰지 않는다 — 사후 스캔이 12 로 닫는다
  PRE="$T/pre"; mkdir -p "$PRE/gen"; : > "$PRE/rolls"
  { printf '#!/bin/bash\n'
    printf '# shim 앞 감싸개 — rollout 틀(@ISO@ · @CWD@)을 호출 때 채워 shim 에 넘긴다(failure-injection 러너 launcher scope 가 만든다)\n'
    printf 'PRE=%q SHIM=%q\n' "$PRE" "$SHIM_BIN/codex"
    cat <<'PREW'
if [ "${1:-}" != "--version" ] && [ "${USER:-}" = fz ] && [ -n "${CODEX_HOME:-}" ] && [ -s "$PRE/rolls" ]; then
  iso="${CODEX_HOME%/gpt-home}" cwd="$(pwd -P)" f="$(/usr/bin/head -1 "$PRE/rolls")" g="$PRE/gen/$$.jsonl"
  /usr/bin/sed -e "s|@ISO@|$iso|g" -e "s|@CWD@|$cwd|g" "$f" > "$g" || exit 96
  export FZ_SHIM_SESSION_ROLLOUT="$g"
fi
exec "$SHIM" "$@"
PREW
  } > "$PRE/codex" && chmod 755 "$PRE/codex" || { echo "UNRUN  shim 앞 감싸개 작성 실패"; exit 2; }
  # ⛔ PATH = shim 앞 감싸개 : shim 사본 : 시스템 폴더 — 셀 HOME 이 임시 "실제 홈"이라 홈 아래 도구($HOME 기준으로 도는 사용자 python3 shim 등)가
  #    깨진다. 런처 · 래퍼 · 소비자는 시스템 python3 로 돈다(independent-arm 러너와 같다)
  export PATH="$PRE:$SHIM_BIN:/usr/bin:/bin:/usr/sbin:/sbin"
  python3 -c 'import sys; sys.exit(0 if sys.version_info >= (3, 9) else 1)' >/dev/null 2>&1 || { echo "UNRUN  시스템 폴더의 python3 가 없거나 3.9 미만이다"; exit 2; }
  command -v codex | grep -qxF "$PRE/codex" || { echo "UNRUN  PATH 의 GPT CLI 가 shim 앞 감싸개가 아니다"; exit 2; }
  SID="11111111-2222-3333-4444-555555555555"   # shim 기본 세션 id — 주 rollout 의 session_meta id
  roll() {   # $1=파일 · $2=허용 목록 꼴(1) | 루트 read 꼴(0 — 격리 미적용) · $3=도구 호출 명령 → rollout 틀 jsonl(@ISO@ · @CWD@ 는 shim 앞 감싸개가 채운다)
    python3 - "$1" "$2" "$SID" "$3" <<'PY'
import json, sys
f, allow, sid, cmd = sys.argv[1], sys.argv[2] == "1", sys.argv[3], sys.argv[4]
ents = [{"path": {"type": "special", "value": {"kind": "minimal"}}, "access": "read"}, {"path": {"type": "path", "path": "@ISO@"}, "access": "read"}]
if not allow:
    ents.append({"path": {"type": "special", "value": {"kind": "root"}}, "access": "read"})
rows = [{"type": "session_meta", "payload": {"id": sid, "cwd": "@CWD@", "originator": "fz-shim"}},
        {"type": "turn_context", "payload": {"cwd": "@CWD@", "permission_profile": {"type": "managed", "file_system": {"type": "restricted", "entries": ents}, "network": {"enabled": False}}}},
        {"type": "response_item", "payload": {"type": "custom_tool_call", "name": "exec", "input": f"tools.exec_command({{cmd:{json.dumps(cmd)}}})"}}]
open(f, "w", encoding="utf-8").write("\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n")
PY
  }
  roll "$T/r-ok.jsonl" 1 "cat requirement.md"
  roll "$T/r-claude.jsonl" 1 "cat /x/.claude/projects/p/a.jsonl"
  roll "$T/r-nodeny.jsonl" 0 "cat requirement.md"
  printf '%s' '{"status":"rejected","reason":"claude_plan_detected","approach":"-","affectedFiles":{"new":0,"modified":0},"steps":[],"riskMatrix":[],"stressTest":[],"implicationRegister":[],"divergencePoints":[],"projectRules":{"axes":{"architecturePattern":null,"uiStack":null,"dependencyDirection":null,"naming":null,"placement":null,"conventions":null},"rules":[],"conflicts":[],"gaps":[]},"catalogHits":[]}' > "$T/rejected.json"
  printf '{"issues": []}\n' > "$T/claude.json"
  printf '{"plan": {"steps": [{"id": "S1", "title": "t", "files": ["src/orders/order_service.ts"]}], "rtm": [], "riskMatrix": []}}\n' > "$T/claude-plan.json"

  arm() {    # $1=셀 · $2=shim 출력 파일(없으면 빈 값) · $3=rollout 틀(없으면 빈 값 — CLI 전에 멈추는 셀) · 나머지=런처 인자
    local name="$1" outf="$2" rolls="$3"; shift 3
    local d="$T/l-$name"; mkdir -p "$d/out"
    local body="ok"; [ -n "$outf" ] && body="$(cat "$outf")"
    : > "$PRE/rolls"; [ -z "$rolls" ] || printf '%s\n' "$rolls" > "$PRE/rolls"
    # CLI 홈 = 임시 "실제 홈"의 .codex(합성 인증) — CODEX_HOME 을 비우면 격리 준비 · 인증 판정이 계정 DB 홈의 실제 CLI 홈을 본다(시험 표지 아래 10).
    #   래퍼는 CLI 를 env -i 허용 목록으로 띄운다 — 셀의 FZ_SHIM_* 는 감싸개(SHIM_WRAP · SHIM_WRAP_TARGET=런처)가 shim 옆 지시 파일로 넘긴다
    env -u CODEX_HOME -u FZ_GPT_CHOICE_DIR HOME="$H" CODEX_HOME="$H/.codex" CLAUDE_CODE_SESSION_ID=fi-launcher-no-choice FZ_TELEMETRY_DIR="$d/tel" \
      SHIM_WRAP_TARGET="$L" FZ_SHIM_OUTPUT="$body" ${SLEEP:+FZ_SHIM_SLEEP="$SLEEP"} \
      bash "$SHIM_WRAP" "$@" --arm A --run-id "$name" --out-dir "$d/out" > "$d/stdout" 2> "$d/stderr"
    echo $? > "$d/rc"
    : > "$PRE/rolls"
  }
  judge() {  # $1=셀 · $2=기대 런처 exit · $3=소비자(merge|diverge) · $4=소비자 기대 exit · [$5=병합 diff]
    local name="$1" want="$2" who="$3" cwant="$4" diff="${5:-$IN/diff.patch}" d="$T/l-$1"
    local rc; rc="$(cat "$d/rc")"
    local okline=0; grep -q "INDEPENDENT OK" "$d/stdout" && okline=1
    local out cr
    if [ "$who" = merge ]; then
      out="$d/merged-$(basename "$diff").json"
      python3 "$R/scripts/review_merge.py" --claude "$T/claude.json" --gpt "$d/out/A-$name.json" --diff "$diff" --out "$out" > /dev/null 2>&1; cr=$?
    else
      out="$d/divergence.md"
      python3 "$R/scripts/plan_divergence.py" --claude "$T/claude-plan.json" --gpt "$d/out/A-$name.json" --out "$out" > /dev/null 2>&1; cr=$?
    fi
    local made=없음; [ -e "$out" ] && made=있음
    if [ "$want" -eq 0 ] && [ "$cwant" -eq 0 ]; then
      [ "$rc" -eq 0 ] && [ "$okline" -eq 1 ] && [ "$cr" -eq 0 ] && [ "$made" = 있음 ] \
        && echo "PASS  $name(대조) → 런처 0 · 성공 줄 · $who 0 · 산출 있음" \
        || { echo "FAIL  $name(대조) — 런처 $rc · 성공 줄 $okline · $who $cr · 산출 $made"; fail=1; }
    else
      [ "$rc" -eq "$want" ] && { [ "$want" -eq 0 ] || [ "$okline" -eq 0 ]; } && [ "$cr" -eq "$cwant" ] && [ "$made" = 없음 ] \
        && echo "PASS  $name → 런처 exit $want · $who exit $cwant · 산출 없음(완료 보고 0)" \
        || { echo "FAIL  $name — 런처 $rc(기대 $want) · 성공 줄 $okline · $who $cr(기대 $cwant) · 산출 $made"; fail=1; }
    fi
  }

  arm rev-ok "$S/sample-review-ok.json" "$T/r-ok.jsonl" review --diff "$IN/diff.patch" --base "$IN/base" --head "$IN/head"
  judge rev-ok 0 merge 0
  SLEEP=29.7 arm rev-hang "$S/sample-review-ok.json" "$T/r-ok.jsonl" review --diff "$IN/diff.patch" --timeout 2
  judge rev-hang 16 merge 1
  arm rev-dirty "$S/sample-review-ok.json" "$T/r-claude.jsonl" review --diff "$IN/diff.patch"
  judge rev-dirty 15 merge 1
  arm rev-noiso "$S/sample-review-ok.json" "$T/r-nodeny.jsonl" review --diff "$IN/diff.patch"
  judge rev-noiso 15 merge 1
  cp "$IN/diff.patch" "$T/diff-changed.patch"; printf '+c\n' >> "$T/diff-changed.patch"
  judge rev-ok 0 merge 1 "$T/diff-changed.patch"   # stale — 성공한 산출도 GPT 가 본 diff 와 병합 diff 가 다르면 거부

  arm plan-ok "$S/sample-plan-ok.json" "$T/r-ok.jsonl" plan --requirement "$IN/requirement.md"
  judge plan-ok 0 diverge 0
  arm plan-rej "$T/rejected.json" "$T/r-ok.jsonl" plan --requirement "$IN/requirement.md"
  judge plan-rej 17 diverge 1
  SLEEP=29.7 arm plan-hang "$S/sample-plan-ok.json" "$T/r-ok.jsonl" plan --requirement "$IN/requirement.md" --timeout 2
  judge plan-hang 16 diverge 1
  arm plan-bad "" "" plan --requirement "$IN/plan-v2.md"
  judge plan-bad 15 diverge 1   # 금지 입력 — 런처가 CLI 전에 멈춰 산출은 없고, 감사의 exit 15 를 소비자가 거부한다

  echo
  [ "$fail" -eq 0 ] && echo "실패 주입 B(launcher) 전건 통과" || echo "실패 주입 B(launcher) 실패 있음"
  exit "$fail"
fi

mkdir -p "$T/repo" "$T/home"
echo "과제" > "$T/task.txt"
# 래퍼 셀은 합성 HOME 으로 돈다(iso-wrapper 본보기와 같다) — 래퍼 격리 준비가 실행 머신 HOME 의 전역 git ignore 를 사본 가짜 홈에 옮기지 않고
#   결과가 그 홈 설정에 기대지 않게. ⛔ 판정 집합(gpt_iso.py ids)은 계정 DB 홈의 git 메일을 읽는다 — 래퍼 계약이라 러너가 바꾸지 않는다
export HOME="$T/home"
printf '{"type":"object","required":["verdict"],"properties":{"verdict":{"type":"string"}}}\n' > "$T/schema.json"

cell() {   # $1=이름 · $2=기대 exit · $3=FZ_SHIM_OUTPUT · $4=FZ_SHIM_EXIT · 나머지=추가 래퍼 인자
  local name="$1" want="$2" out="$3" ex="$4"; shift 4
  local d="$T/$name"; mkdir -p "$d"
  env FZ_SHIM_OUTPUT="$out" FZ_SHIM_EXIT="$ex" FZ_TELEMETRY_DIR="$d" FZ_GPT_CHOICE_DIR="$T/no-choice" \
    bash "$WRAP" exec --cd "$T/repo" --out "$d/out.txt" --prompt-file "$T/task.txt" "$@" > "$d/stdout" 2> "$d/stderr"
  local rc=$?
  local pass_shown=0 fail_shown=0
  grep -q "GATE-PASS" "$d/stdout" && pass_shown=1
  grep -q "GATE-FAIL" "$d/stderr" && fail_shown=1
  if [ "$want" -eq 0 ]; then
    [ "$rc" -eq 0 ] && [ "$pass_shown" -eq 1 ] && echo "PASS  $name → exit 0 + GATE-PASS" \
      || { echo "FAIL  $name — exit $rc · GATE-PASS $pass_shown"; fail=1; }
  else
    [ "$rc" -eq "$want" ] && [ "$pass_shown" -eq 0 ] && [ "$fail_shown" -eq 1 ] \
      && echo "PASS  $name → exit $want · GATE-PASS 없음 · GATE-FAIL 있음" \
      || { echo "FAIL  $name — exit $rc(기대 $want) · GATE-PASS $pass_shown · GATE-FAIL $fail_shown"; fail=1; }
  fi
}

SHIM_N0="$(shim_env_ncalls)"
cell "대조(주입 없음)"          0  "ok" 0
# shim 증인 — 대조 셀이 부른 GPT CLI 가 실제 CLI 가 아니라 공용 shim 사본이다(그 사본 rec/calls 가 늘었다 · 캡처 파일을 남기지 않는 셀의 증인)
if [ "$(shim_env_ncalls)" -gt "$SHIM_N0" ]; then echo "PASS  shim-witness → 대조 셀의 GPT CLI = 공용 shim 사본(rec/calls $SHIM_N0 → $(shim_env_ncalls))"
else echo "FAIL  shim-witness — 대조 셀 뒤 공용 shim 사본 rec/calls 가 늘지 않았다($SHIM_N0 → $(shim_env_ncalls)) — 실제 CLI 를 불렀거나 CLI 에 닿지 않았다"; fail=1; fi
cell "CLI 비정상 종료(exit 1)"  12 "ok" 1
cell "빈 출력"                  13 ""   0
cell "스키마 위반"              14 "{}" 0 --schema "$T/schema.json"

# F-255 — 스키마를 무시하고 마크다운으로 답한 리뷰도 exit 14 다. 버리기 전에 열 수 있게 --out 바이트 수 · 첫 줄을 stderr 에 낸다
d="$T/nonjson"; mkdir -p "$d"
env FZ_SHIM_OUTPUT="$(printf '## 리뷰\n- P2 cancelled 경로 누락')" FZ_SHIM_EXIT=0 FZ_TELEMETRY_DIR="$d" FZ_GPT_CHOICE_DIR="$T/no-choice" \
  bash "$WRAP" exec --cd "$T/repo" --out "$d/out.txt" --prompt-file "$T/task.txt" --schema "$T/schema.json" > "$d/stdout" 2> "$d/stderr"
rc=$?
nb="$(wc -c < "$d/out.txt" 2>/dev/null | tr -d ' ')"
if [ "$rc" -eq 14 ] && [ -n "$nb" ] && grep -q "GPT-NONJSON-INFO: --out $nb bytes · 첫 줄: ## 리뷰" "$d/stderr" && grep -q 'GATE-FAIL(14)' "$d/stderr"; then
  echo "PASS  f255-nonjson-review-info → exit 14 · stderr 에 --out $nb bytes · 첫 줄"
else
  echo "FAIL  f255-nonjson-review-info — exit $rc · $(grep -m1 'GPT-NONJSON' "$d/stderr" || echo 'GPT-NONJSON-INFO 없음')"; fail=1
fi

# --out 상위 폴더 없음 → 사전조건 11 · CLI 미호출 — 전에는 CLI 가 결과를 쓰다 실패해 exit 12 로 원인이 가려졌다
d="$T/noparent"; mkdir -p "$d"
env FZ_SHIM_OUTPUT="ok" FZ_SHIM_CAPTURE="$d/argv.json" FZ_TELEMETRY_DIR="$d" FZ_GPT_CHOICE_DIR="$T/no-choice" \
  bash "$WRAP" exec --cd "$T/repo" --out "$d/missing/out.txt" --prompt-file "$T/task.txt" > "$d/stdout" 2> "$d/stderr"
rc=$?
if [ "$rc" -eq 11 ] && grep -q 'GATE-FAIL(11): --out 상위 폴더 없음' "$d/stderr" && [ ! -e "$d/argv.json" ]; then
  echo "PASS  --out 상위 폴더 없음 → exit 11 · CLI 미호출"
else
  echo "FAIL  --out 상위 폴더 없음 — exit $rc(기대 11) · CLI 호출 $([ -e "$d/argv.json" ] && echo 있음 || echo 없음)"; fail=1
fi

# F-628 — review --base 의 변경 파일 수: merge-base 이후 추적 변경(작업 트리 · 인덱스) + 미추적을 NUL 구분으로 센다 · merge-base 조회 실패는
#   changed_files=0 이 아니라 exit 11(CLI 미호출). 대조: 깨끗한 트리 0 · base 뒤 커밋 2파일 + 그중 1파일 작업 트리 재수정 = 2(중복 없음)
gx() { env GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_NOSYSTEM=1 GIT_AUTHOR_NAME=t GIT_AUTHOR_EMAIL=t@e GIT_COMMITTER_NAME=t GIT_COMMITTER_EMAIL=t@e git "$@"; }
base_review() {   # $1=셀 폴더 · $2=저장소 · $3=base → stdout · stderr · argv 캡처는 셀 폴더에 · 종료값을 돌려준다
  mkdir -p "$1"
  env FZ_SHIM_OUTPUT="ok" FZ_SHIM_CAPTURE="$1/argv.json" FZ_TELEMETRY_DIR="$1" FZ_GPT_CHOICE_DIR="$T/no-choice" \
    bash "$WRAP" review --cd "$2" --out "$1/out.md" --base "$3" > "$1/stdout" 2> "$1/stderr"
}
nfiles() { sed -n 's/.*changed_files=\([0-9]*\)개.*/\1/p' "$1/stdout"; }
GR="$T/f628"; mkdir -p "$GR" && gx -C "$GR" init -q && printf 'x\n' > "$GR/f1" && printf 'x\n' > "$GR/f2" && gx -C "$GR" add f1 f2 && gx -C "$GR" commit -qm base
GB="$(gx -C "$GR" rev-parse HEAD)"
base_review "$T/f628-clean" "$GR" "$GB"; rc=$?
[ "$rc" -eq 0 ] && [ "$(nfiles "$T/f628-clean")" = 0 ] && echo "PASS  f628-base-clean-zero → 깨끗한 트리 · HEAD == base 는 changed_files=0" \
  || { echo "FAIL  f628-base-clean-zero — exit $rc · changed_files=$(nfiles "$T/f628-clean")"; fail=1; }
printf 'y\n' >> "$GR/f1"; printf 'n\n' > "$GR/f3"; gx -C "$GR" add f3; printf 'u\n' > "$GR/f4"; printf 'u\n' > "$GR/$(printf 'n\nl')"
base_review "$T/f628-wt" "$GR" "$GB"; rc=$?
[ "$rc" -eq 0 ] && [ "$(nfiles "$T/f628-wt")" = 4 ] \
  && echo "PASS  f628-base-worktree-index-untracked → HEAD == base 에서 작업 트리 수정 1 · 인덱스 새 파일 1 · 미추적 2(줄바꿈 든 이름 1 포함) = 4" \
  || { echo "FAIL  f628-base-worktree-index-untracked — exit $rc · changed_files=$(nfiles "$T/f628-wt")(기대 4)"; fail=1; }
printf 'y\n' >> "$GR/f2"; gx -C "$GR" add -A && gx -C "$GR" commit -qm c2 && printf 'z\n' >> "$GR/f1"
base_review "$T/f628-dedup" "$GR" "$GB"; rc=$?
[ "$rc" -eq 0 ] && [ "$(nfiles "$T/f628-dedup")" = 5 ] \
  && echo "PASS  f628-base-committed-plus-worktree-dedup → base 뒤 커밋 5파일 + 그중 1파일 작업 트리 재수정 = 5(중복 없음)" \
  || { echo "FAIL  f628-base-committed-plus-worktree-dedup — exit $rc · changed_files=$(nfiles "$T/f628-dedup")(기대 5)"; fail=1; }
GO="$(gx -C "$GR" commit-tree "$(gx -C "$GR" write-tree)" -m orphan)"
base_review "$T/f628-orphan" "$GR" "$GO"; rc=$?
if [ "$rc" -eq 11 ] && grep -q 'GATE-FAIL(11): .*merge-base 조회 실패' "$T/f628-orphan/stderr" && ! grep -q 'changed_files=' "$T/f628-orphan/stdout" \
   && [ ! -e "$T/f628-orphan/argv.json" ]; then
  echo "PASS  f628-base-no-merge-base-11 → 공통 조상 없는 base 는 exit 11 · changed_files 줄 없음 · CLI 미호출(빈 집합 0 으로 삼키지 않는다)"
else
  echo "FAIL  f628-base-no-merge-base-11 — exit $rc(기대 11) · changed_files=$(nfiles "$T/f628-orphan") · CLI 호출 $([ -e "$T/f628-orphan/argv.json" ] && echo 있음 || echo 없음)"; fail=1
fi

# F-811 — ① 원천: exec · review 호출 argv 에 환경 변수 필터(기본 제외 켬) ② 사후: 비밀 꼴 이름의 환경 변수 값이 CLI 출력(격리 io/ 결과 ·
#   스트림 로그)에 있으면 exit 12 · GPT-SECRET · 그 자리에서 가림 · --out 미기록 · stderr 에 값 없음. 대조: 같은 값이 없으면 통과(위 '대조(주입 없음)' 셀)
d="$T/f811-exec"; mkdir -p "$d"
env FZ_SHIM_OUTPUT="ok" FZ_SHIM_CAPTURE="$d/argv.json" FZ_TELEMETRY_DIR="$d" FZ_GPT_CHOICE_DIR="$T/no-choice" \
  bash "$WRAP" exec --cd "$T/repo" --out "$d/out.txt" --prompt-file "$T/task.txt" > "$d/stdout" 2> "$d/stderr"
for a in "$d/argv.json" "$T/f628-clean/argv.json"; do
  if grep -q 'shell_environment_policy.ignore_default_excludes=false' "$a" 2>/dev/null && grep -q 'shell_environment_policy.exclude=' "$a"; then
    echo "PASS  f811-env-filter-argv($(basename "$(dirname "$a")")) → 기본 제외 켬 · 추가 제외"
  else
    echo "FAIL  f811-env-filter-argv($(basename "$(dirname "$a")")) — argv 에 환경 변수 필터 없음"; fail=1
  fi
done
d="$T/f811-leak"; mkdir -p "$d"; CANARY="fzcanary-$$-0123456789"
env FZ_F811_TEST_TOKEN="$CANARY" FZ_SHIM_OUTPUT="before $CANARY after" FZ_SHIM_ECHO=1 FZ_TELEMETRY_DIR="$d" FZ_GPT_CHOICE_DIR="$T/no-choice" \
  bash "$WRAP" exec --cd "$T/repo" --out "$d/out.txt" --prompt-file "$T/task.txt" > "$d/stdout" 2> "$d/stderr"
rc=$?
# ⛔ 12 는 결과(--out)를 쓰지 않는다(래퍼 격리 계약). 가림의 증인은 스트림 로그다 — shim 이 출력을 stdout(스트림 로그)에도 내게 해(FZ_SHIM_ECHO)
#   그 자리에 [REDACTED] 가 남고 카나리가 어디에도 없는지 본다(가림 분기를 지우거나 건수만 세고 되쓰지 않으면 FAIL)
if [ "$rc" -eq 12 ] && grep -q 'GATE-FAIL(12): GPT-SECRET:' "$d/stderr" && [ ! -e "$d/out.txt" ] \
   && grep -q 'before \[REDACTED\] after' "$d/out.txt.stream.log" && ! grep -qsF "$CANARY" "$d/out.txt.stream.log" "$d/stderr" "$d/stdout"; then
  echo "PASS  f811-secret-scan → exit 12 · GPT-SECRET · 스트림 로그에서 가림 · --out 미기록 · stderr 에 값 없음"
else
  echo "FAIL  f811-secret-scan — exit $rc(기대 12) · $(grep -m1 -o 'GPT-SECRET[^:]*' "$d/stderr" || echo 'GPT-SECRET 없음')"; fail=1
fi

# F-1175 — 정문 check 의 본문에 판정 신호가 없으면(check_verdict.py = unrun) GATE-PASS 가 아니라 GATE-UNRUN + 비0 이고 본문(--out)은 남는다.
#   대조: 부재 문장이 있는 본문 · [P2] 지적 본문은 그대로 GATE-PASS · 0 — 같은 글을 판정 계약이 없는 kind(final)로 부르면 막지 않는다
front() {   # $1=셀 · $2=kind · $3=shim 출력 · 그 뒤 = 정문 인자(FRONT_ROOT = 정문을 부를 플러그인 루트 — 기본 이 트리) → $T/<셀>/{stdout,stderr,out.md} · 종료값
  local d="$T/$1" k="$2"; mkdir -p "$d"
  ( export FZ_SHIM_OUTPUT="$3"; shim_env_write "$SHIM_ENV_FILE" ); shift 3
  env -u FZ_GPT_ARTIFACT FZ_TELEMETRY_DIR="$d" FZ_GPT_CHOICE_DIR="$T/no-choice" \
    bash "${FRONT_ROOT:-$R}/scripts/gpt-call.sh" "$k" --cd "$GR" --out "$d/out.md" "$@" > "$d/stdout" 2> "$d/stderr"
}
NOVERDICT="The two unstaged changes populate tab titles at registration and make the tooltip test run with the tab bar visible. No staged or untracked files were present. Both Swift files passed syntax parsing; the iOS tests were not run."   # 원사건 출력 그대로(227바이트)
front f1175-check check "$NOVERDICT"; r1=$?
front f1175-clean check "No regressions were found in the unstaged changes."; r2=$?
front f1175-p2 check "- [P2] Title — f1:1"; r3=$?
front f1175-final final "$NOVERDICT" --base HEAD; r4=$?
if [ "$r1" -eq 14 ] && grep -q '^GATE-UNRUN check verdict=unrun' "$T/f1175-check/stdout" && ! grep -q 'GATE-PASS' "$T/f1175-check/stdout" \
   && [ "$(cat "$T/f1175-check/out.md" 2>/dev/null)" = "$NOVERDICT" ] \
   && [ "$r2$r3$r4" = 000 ] && [ "$(cat "$T"/f1175-{clean,p2,final}/stdout | grep -c '^GATE-PASS text_ok')" = 3 ]; then
  echo "PASS  f1175-check-verdictless-gate-unrun → 판정 신호 없는 check 본문은 GATE-UNRUN · exit 14 · 본문 보존 · 지적 없음 문장 · [P2] · kind final 은 GATE-PASS"
else
  echo "FAIL  f1175-check-verdictless-gate-unrun — exit $r1/$r2/$r3/$r4(기대 14/0/0/0) · $(grep -m1 '^GATE-' "$T/f1175-check/stdout" || grep -m1 'GATE-FAIL' "$T/f1175-check/stderr")"; fail=1
fi
# 판정기가 값 없이 죽는 사본 — 지적 없음 본문이어도 GATE-PASS 가 아니다(빈 값은 unrun 도 pass 도 아니다)
mkdir -p "$T/nojudge" && for x in "$R"/*; do [ "$x" = "$R/scripts" ] || ln -s "$x" "$T/nojudge/"; done; cp -R "$R/scripts" "$T/nojudge/scripts"
echo 'raise SystemExit(1)' > "$T/nojudge/scripts/check_verdict.py"
FRONT_ROOT="$T/nojudge" front f1175-nojudge check "No regressions were found in the unstaged changes."; r5=$?
if [ "$r5" -eq 14 ] && grep -q '^GATE-UNRUN check verdict=none' "$T/f1175-nojudge/stdout" && ! grep -q 'GATE-PASS' "$T/f1175-nojudge/stdout" \
   && grep -q '판정기(check_verdict.py)가 값을 내지 못했다' "$T/f1175-nojudge/stderr"; then
  echo "PASS  f1175-judge-crash-gate-unrun → 판정기가 죽으면 GATE-UNRUN · exit 14"
else
  echo "FAIL  f1175-judge-crash-gate-unrun — exit $r5(기대 14) · $(grep -hm1 '^GATE-' "$T/f1175-nojudge/stdout" "$T/f1175-nojudge/stderr")"; fail=1
fi

echo
[ "$fail" -eq 0 ] && echo "실패 주입 A(wrapper) 전건 통과" || echo "실패 주입 A(wrapper) 실패 있음"
exit "$fail"
