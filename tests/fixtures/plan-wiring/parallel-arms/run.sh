#!/bin/bash
# modes: --capture caller=manual last-pass=7b89bd4 result=출력 == verify-default.golden.json(2026-11-05 배선 감사)
# golden 갱신 출처(F-047): d565033 = cli_argv 4원소(같은 판 구현 50a3d1f 의 출력 — 손 판정 아님)
# fz-plan 배선 러너 (S23) — `--gpt-independent` 경로의 순서 · Phase 2 resume 교차 · 기본 verify 불변을 본다.
#
# ① 순서 — 독립 플랜 기동(gpt_independent.sh plan) < Workflow 호출 < 합치기(plan_divergence.py) · `### 실행 절차 (Lead)` 블록 안에서 잰다
#    (기본 경로인 light 절이 개요 바로 뒤에 있어 합치기 토큰을 먼저 담는다 — 그 절은 ④ 가 본다)
# ② Phase 2 절에 resume 교차(resume --session-file)와 병렬 계약 네 토큰이 있다(check_wf_text --section-has)
# ③ 기본 verify 불변 — core 모듈 § verify 의 bash 블록을 고정 입력 · 가짜 CLI 로 **실제로 돌려** CLI 인자(프롬프트 포함)를
#    verify-default.golden.json 과 바이트 단위로 대조한다.
# ④ light 도 독립 플랜 기본 on(S13 · 2026-11-10) — light 절 · 2.7 · Phase 2 문구(셀 r3-light-independent-plan-launched ·
#    r3-light-verify-cross-resumes · r3-light-no-gpt-independent-off)
# ⑤ light 재생 — light_replay.py: 차이표 → P_VERIFY → 정문 verify-cross → 가짜 CLI 인자 · 둘째 라운드 10 → verify 폴백(F-578) golden 은 S23 직전 모듈에서 `--capture` 로 잡았고, verify 가 본문을
#    `--inject-skill` 로 넘기게 된 판(F-335 ㉒ — 프롬프트 앞 마커 줄 · `---` 만 달라졌다)에서 `bash run.sh --capture modules/fz-gpt-subcommands-core.md` 로 다시 잡았다
#    (`bash run.sh --capture <(git show <기준>:modules/fz-gpt-subcommands-core.md)`). fz-discover --deep 도 같은 verify 를 쓴다.
# ⛔ 실제 GPT CLI · 사용자 홈을 건드리지 않는다 — PATH 앞에 공용 도우미(tests/fixtures/gpt/_shim/shim_env.sh)의 홈 밖 shim 사본 · HOME 은 임시 폴더 ·
#    CLI 홈 미끼 인증. 래퍼는 CLI 를 env -i 로 띄우므로 ③ 은 shim 지시를 지시 파일에 먼저 쓰고 · ⑤ 는 export 된 도우미 변수로 같은 사본을 쓴다.
#    ③ 의 CLI 인자에는 격리 폴더 자리(-C · -o · --output-schema · 주입 스킬 사본)가 들어 <ISO> 로 정규화한다 — golden 은 래퍼 격리 배선 뒤 --capture 로 다시 잡는다
#    FZ_GPT_CHOICE_DIR 는 unset — 선택 폴더가 임시 HOME 아래로 정해져 Lead 세션의 GPT 모델·effort 선택이 argv(golden)로 새지 않는다.
set -u
R="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../../.." && pwd)"
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# ⛔ mktemp 결과를 따로 받는다 — `cd "$(mktemp -d)"` 는 mktemp 가 실패해도 `cd ""` 가 성공해(bash 3.2) 현재 폴더를 지운다
T0="$(mktemp -d)" || { echo "mktemp 실패" >&2; exit 2; }; T="$(cd "$T0" && pwd -P)"; trap 'rm -rf "$T"' EXIT
# 공용 shim 도우미 — shim 사본(홈 밖) · 로컬 자동 로드 표 · 지시 파일(SHIM_* export — ⑤ light_replay.py 의 capture.Env 도 읽는다)
. "$R/tests/fixtures/gpt/_shim/shim_env.sh" || { echo "공용 shim 도우미를 읽지 못했다" >&2; exit 2; }
shim_env_setup "$T/shim" || { echo "공용 shim 도우미 준비 실패" >&2; exit 2; }

capture() {   # $1 = core 모듈 파일 → stdout 에 정규화한 CLI 인자 JSON(실패면 빈 출력 · exit 1)
  local src="$1" w="$T/cap"; rm -rf "$w"; mkdir -p "$w/repo" "$w/home" "$w/home/.fz/runs" "$w/tel" "$w/wd" "$w/codex/skills/fz-architect"
  git -C "$w/repo" init -q 2>/dev/null
  # 고정 본문은 Tier 2a 자리($CODEX_HOME/skills/fz-architect)에 둔다 — 정문(gpt-call.sh)의 resolver 가 그 경로를 고른다.
  #   옛 모듈(호출부가 get_gpt_skill_path 를 부르던 판)을 --capture 할 때도 같은 파일을 가리켜 두 판의 마커 줄이 같은 경로를 적는다
  printf '# fz-architect — 고정 본문(러너 전용)\n' > "$w/codex/skills/fz-architect/SKILL.md"
  # 래퍼 격리 준비는 CLI 홈 auth.json(합성 미끼)을 요구하고 로컬 자동 로드 표에 shim 판 행이 없으면 자동 로드 시험을 돈다 — 아래 호출이
  #   FZ_RUN_STATE 를 지우므로 표는 임시 HOME 의 기본 자리(~/.fz/runs)에 도우미 표 사본으로 둔다
  { printf '{}\n' > "$w/codex/auth.json" && cp "$SHIM_RUN_STATE/gpt-autoload.local.json" "$w/home/.fz/runs/"; } || return 1
  { echo 'get_gpt_skill_path() { echo "$STUB_SKILL"; }'
    echo 'P_VERIFY="$W/p_verify.txt"; PLAN_CONTENT="PLAN-FIXED"; AFFECTED_SYMBOLS="SYM-FIXED"; REVIEW_FILE="$W/review.json"'
    python3 - "$src" <<'PY'
import sys
s = open(sys.argv[1], encoding="utf-8").read()
i = s.index("## verify -- 계획 검증")
j = s.index("```bash\n", i) + len("```bash\n")
print(s[j:s.index("\n```", j)])
PY
  } > "$w/verify.sh" || return 1
  local ok_json='{"schemaVersion":"1.1","review_id":"fixture","timestamp":"2026-09-29T00:00:00Z","review_type":"plan_validation","issues":[],"summary":{"total_issues":0,"by_severity":{"critical":0,"major":0,"minor":0,"suggestion":0},"by_category":""},"verdict":"approved","overall_feedback":"ok","strengths":[],"catalogHits":[]}'
  # 정문이 래퍼를 부르고 래퍼는 CLI 를 env -i 로 띄운다 — shim 지시(argv 캡처 · 출력)는 부르기 전에 shim 옆 지시 파일에 쓴다(공용 도우미 ·
  #   지시의 출처는 이 한 줄이다 — 아래 env 줄에 FZ_SHIM_* 를 다시 두지 않는다)
  ( export FZ_SHIM_CAPTURE="$w/argv.json" FZ_SHIM_OUTPUT="$ok_json"; shim_env_write "$SHIM_ENV_FILE" ) || return 1
  # 호출자 = fz-plan Phase 2(core § verify 호출자 표 — ARTIFACT=plan · 작업 폴더). 라운드 원장 · 발견 색인이 임시 폴더에만 남게
  #   바깥 셸의 run-state(FZ_RUN_STATE · 세션 id) · 계열 env 를 지운다
  env -u FZ_GPT_CHOICE_DIR -u FZ_RUN_STATE -u CLAUDE_CODE_SESSION_ID -u FZ_GPT_ARTIFACT -u FZ_GPT_RECALL -u FZ_GPT_ARTIFACT_VERSION -u FZ_WORK_DIR \
    CODEX_HOME="$w/codex" HOME="$w/home" PATH="$SHIM_BIN:$PATH" W="$w" STUB_SKILL="$w/codex/skills/fz-architect/SKILL.md" FZ_PLUGIN_ROOT="$R" GIT_ROOT="$w/repo" \
    ARTIFACT=plan WORK_DIR="$w/wd" \
    FZ_TELEMETRY_DIR="$w/tel" bash "$w/verify.sh" > "$w/log" 2>&1 || { cat "$w/log" >&2; return 1; }
  python3 - "$w/argv.json" "$w" "$R" <<'PY'
import json, os, sys
argv, w, r = json.load(open(sys.argv[1], encoding="utf-8")), sys.argv[2], sys.argv[3]
sys.dont_write_bytecode = True
sys.path.insert(0, os.path.join(r, "tests", "fixtures", "gpt", "kinds-resolve"))
from capture import ISO_RE  # noqa: E402 — 래퍼 격리 폴더 꼴(<ISO>) 정규화 한 곳(kinds-resolve capture · ⑤ light_replay 와 같다)
print(json.dumps([ISO_RE.sub("<ISO>", a).replace(w, "<W>").replace(r, "<R>") for a in argv], ensure_ascii=False, indent=1))
PY
}

if [ "${1:-}" = "--capture" ]; then capture "$2"; exit $?; fi

fail=0
ok() { echo "PASS  $1"; }
no() { echo "FAIL  $1"; fail=1; }
P=skills/fz-plan/SKILL.md

# ① 순서 — 실행 절차 (Lead) 블록([s, e) 줄)의 첫 등장만 센다. 블록이 없으면 s=0 이라 세 값이 비어 FAIL 이다
read -r s e < <(python3 - "$R/$P" <<'PY'
import re, sys
L = open(sys.argv[1], encoding="utf-8").read().split("\n")
s = next((i for i, l in enumerate(L, 1) if re.match(r"^### 실행 절차 \(Lead\)\s*$", l)), 0)
e = next((i for i, l in enumerate(L, 1) if i > s and re.match(r"^#{2,3} ", l)), len(L) + 1) if s else 0
print(s, e)
PY
)
first_in() { /usr/bin/grep -nF -- "$2" "$R/$1" 2>/dev/null | cut -d: -f1 | awk -v s="$s" -v e="$e" '$1 > s && $1 < e { print; exit }'; }
a="$(first_in "$P" 'gpt-call.sh independent-plan')"; b="$(first_in "$P" "Workflow({ scriptPath: '{2.5에서 정한 경로}'")"; c="$(first_in "$P" 'plan_divergence.py')"
if [ -n "$a" ] && [ -n "$b" ] && [ -n "$c" ] && [ "$a" -lt "$b" ] && [ "$b" -lt "$c" ]; then
  ok "$P: 독립 플랜 기동($a) < Workflow($b) < 합치기($c)"
else
  no "$P: 순서가 틀렸거나 토큰이 없다 — 기동 '${a:-없음}' · Workflow '${b:-없음}' · 합치기 '${c:-없음}'"
fi

# ② Phase 2 — resume 교차 + 병렬 계약
node "$R/scripts/check_wf_text.js" --section-has 'Phase 2: Plan Validation' 'resume --session-file' '불변 입력' '별도 출력' '양쪽 완료' 'schema' "$R/$P" > /dev/null 2>&1 \
  && ok "$P: Phase 2 에 resume 교차 · 병렬 계약 네 토큰" || no "$P: Phase 2 절에 resume 교차 또는 병렬 계약 토큰이 없다"

# ③ 기본 verify 불변 — 가짜 CLI 로 잡은 인자가 golden 과 같다
got="$(capture "$R/modules/fz-gpt-subcommands-core.md")"
if [ -z "$got" ]; then
  no "기본 verify: 가짜 CLI 로 돌리지 못했다(블록 추출 · 래퍼 실행 실패)"
elif [ "$got" = "$(cat "$HERE/verify-default.golden.json")" ]; then
  ok "기본 verify: CLI 인자(프롬프트 포함)가 golden 과 바이트 단위로 같다"
else
  no "기본 verify: CLI 인자가 golden 과 다르다 — $(diff <(printf '%s\n' "$got") "$HERE/verify-default.golden.json" | head -4 | tr '\n' ' ')"
fi

# ④ light 문구 — light 절(`## light 모드` · `### light 모드` ~ 다음 제목)을 뽑아 본다
light="$(python3 - "$R/$P" <<'PY'
import re, sys
t = open(sys.argv[1], encoding="utf-8").read()
m = re.search(r"^#{2,3} light 모드.*?(?=^#{2,3} )", t, re.S | re.M)
print(m.group(0) if m else "")
PY
)"
has() { printf '%s' "$1" | /usr/bin/grep -qF -- "$2"; }
if [ -n "$light" ] && has "$light" '2.7 GPT 독립 플랜은 full 과 같이 기본으로 띄운다' && has "$light" 'Phase 1 을 시작할 때 백그라운드로' \
   && ! /usr/bin/grep -qF '2.7 독립 플랜도 없다' "$R/$P" && /usr/bin/grep -qF '2.7. **GPT 독립 플랜 (light · full 기본' "$R/$P"; then
  ok "r3-light-independent-plan-launched"
else no "r3-light-independent-plan-launched — light 절 · 2.7 머리에 '독립 플랜 기본(light · full)' 문구가 없거나 옛 문구가 남았다"; fi
if has "$light" 'Phase 2 resume 교차(`verify-cross`)' && has "$light" 'plan_divergence.py --claude {WORK_DIR}/plan/steps.json' \
   && /usr/bin/grep -qF '2.7 독립 플랜을 띄웠으면(light · full 기본) `verify` 자리를 **resume 교차**가 맡는다 — 4.5 차이표' "$R/$P"; then
  ok "r3-light-verify-cross-resumes"
else no "r3-light-verify-cross-resumes — light 절 또는 Phase 2 에 resume 교차 · 차이표 입력 문구가 없다"; fi
if has "$light" '끄기 `--no-gpt-independent` · 두 모드 공통' && has "$light" '끈 run 은 기본 `verify`' \
   && /usr/bin/grep -qF -- '[--no-gpt-independent]' "$R/$P"; then
  ok "r3-light-no-gpt-independent-off"
else no "r3-light-no-gpt-independent-off — light 의 끄기 플래그 · 끈 run 의 기본 verify 문구가 없다"; fi

# ⑤ light 재생 — 통과 줄은 light_replay.py 가 낸다
python3 -B "$HERE/light_replay.py" || fail=1

echo
[ "$fail" = 0 ] && echo "plan-wiring parallel-arms: 전건 통과" || echo "plan-wiring parallel-arms: 실패"
exit "$fail"
