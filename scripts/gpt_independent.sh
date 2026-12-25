#!/bin/bash
# GPT 독립 첫 패스 런처 (S13) — plan | review. 허용 입력만 격리 폴더에 복사하고, 강제 격리 아래에서 GPT 역할 스킬로 첫 패스를 돌린다.
# diff-parse: hunk-state — review 감사의 head 결손 표시는 diff_anchors.py 로 경로를 풀고 `diff --git` 블록마다 `@@` 전 헤더 구간만 본다
#
# ⛔ 왜: Claude 워크플로가 병렬로 도는 동안 런타임이 ~/.claude/projects 에 로그를 쓰고, 작업 폴더에는 Claude 산출물이 쌓인다.
#    시간 격리는 성립하지 않는다. 읽기 로그로 "안 읽었다"를 증명할 수도 없다(S11 ⑥ 반례 — `sh show.sh` 는 읽는 대상이 명령에 없다).
#    그래서 읽기 자체를 OS 수준에서 막는다(S11 ⑦ · ⑨ · ⑩):
#      격리 폴더(scripts/gpt_iso.py prepare --profile independent — 허용 목록 권한 프로필 · 인증 링크 하나 · gpt-skills 사본 · 저장소 사본 ·
#      첫 패스 작업 폴더 사본 거부 · 하위 에이전트 끔 · memories 끔 · 상태 파일은 격리 폴더 밖) + 가짜 HOME + 래퍼 --config-permissions(F-348) ·
#      래퍼는 상태(FZ_GPT_ISO_STATE)로 같은 격리 폴더를 쓴다(송신 전 검사 · 사후 송신 스캔 · 결과 경로 복원)
#    rollout 감사는 격리가 실제로 걸렸는지와 시도를 보는 보조 확인이다.
#
# usage:
#   gpt_independent.sh plan   --requirement F [--sprint-contract F] [--rules-index F] [--snapshot D]... [--repo D] [--deny D]...
#                             --arm A --run-id ID --out-dir D [--timeout S] [--model M] [--effort E] [--keep-iso]
#   gpt_independent.sh review --diff F [--pr-meta F] [--requirement F] [--rules-index F] [--base D] [--head D] [--snapshot D]...
#                             [--repo D] [--deny D]... --arm A --run-id ID --out-dir D [--timeout S] [--model M] [--effort E] [--keep-iso]
#                             [--frame NAME]
#   --frame   review 전용 · 측정 전용(정문 경유는 --experimental — E8). 레지스트리 실험 kind 가 이름 붙인 frame 본문
#             (templates/gpt-frames/NAME-review.md)을 기본 본문 **뒤에** 덧붙인다 — 기본 본문은 바이트 그대로다
#   역할 · 스키마 · spawn 문장 · frame 은 이 런처가 정하지 않는다 — resolver(`gpt_kinds.py launcher-policy`)가 레지스트리에서 답한다(R-06).
#             정문 경유면 정문이 넘긴 kind 라벨(FZ_GPT_CALL_LABEL)로, 직접 호출이면 모드의 기본 kind 로 묻는다 — argv 는 그대로다
#   gpt_independent.sh cleanup --iso D   --keep-iso 로 남긴 격리 폴더 · 그 상태 파일을 지운다(resume 교차 뒤 · iso 가 만든 폴더도 — gpt_iso.py cleanup:
#             이름 fz-gpt-iso.XXXXXX · gpt-home/ · 부모가 지금 TMPDIR 일 때만). 부르지 못한 채 남은 폴더는 48시간 뒤 다음 격리 준비가 치운다
#   gpt_independent.sh iso [--repo D] [--deny D]...   격리 폴더만 만든다 — 런처 밖에서 래퍼를 부르는 쪽(재녹화 러너
#             tests/fixtures/gpt/sprint-contract-format/run.sh --live)이 같은 격리를 쓴다(격리 config 를 쓰는 코드는 make_iso 한 벌).
#             --repo · --deny 는 메인 경로와 같은 뜻이다. 만들기 전에 메인 경로와 같은 순서의 GPT 미사용 게이트(CLI 없음 ·
#             사용자 선택 · 격리 인증 파일 없음 → 18 · 'GPT-OFF: <사유>')와 사전 게이트 둘을
#             건다 — 격리 폴더 자리(${TMPDIR:-/tmp} 실경로가 실제 홈 ~/.claude 아래 → 11) · 금지 입력(--repo 가 ~/.claude 아래 → 15). stdout = 격리 폴더 실경로 한 줄 ·
#             실패 = 0 이 아닌 종료와 빈 stdout · 정리 = 부른 쪽(cleanup --iso). 부른 쪽은 HOME=<격리>/home CODEX_HOME=<격리>/gpt-home
#             FZ_GPT_ISO_STATE=<격리>.state.json 으로 래퍼를 --cd <격리>/w 와 --config-permissions 로 부른다
#   --model · --effort 보통 넘기지 않는다. 기본값 없음 — 정본 modules/gpt-strategy.md § 모델·effort 선택
#             주면 그대로 래퍼로 넘긴다(형식 검증은 래퍼 — 빈 값 · 불량 값이면 래퍼 exit 10). 안 주면 래퍼가 필드마다 정한다 —
#             Lead 세션 선택(선택 폴더를 실제 홈 기준으로 넘긴다) > 격리 config(실제 config 의 모델 키 사본 — gpt_iso.py migrate_config)
#   --repo    대상 저장소 — 격리 폴더 w/ 로 복제한다(git 최상위 · 사본이 cwd). 사본의 .claude · .fz-work 는 막는다(링크면 사본 안 대상도) —
#             그 아래 파일 · 폴더를 직접 입력으로 넘겨도 금지 입력(15)이다. 입력 파일은 격리 io/input 으로 map(홈 꼴 → 자리표시)해 옮기고
#             송신 전 검사(preflight --kind input)로 본다. --repo 가 없으면 입력을 모은 폴더를 w/ 로 복제해 cwd 로 쓴다
#   --deny    더 막을 폴더 — 허용 목록 프로필이라 격리 폴더 밖은 이미 읽히지 않는다. 사본 안이면 사본 경로를 막는다. 정문이 넘긴 작업 폴더
#             (env FZ_WORK_DIR)와 같은 --deny 는 --work-dir 로 넘긴다 — 사본(work/)을 첫 패스에 막고 resume 교차(verify-cross)가 연다(D5 ·
#             gpt_iso.py cross-open). 원본 deny 로 다시 구한 사본 deny 집합이 격리 config 와 다르면 11(gpt_iso.py deny-check · ISSUE-002)
#   --rules-index 지침 원문 색인(extract_project_rules.py 출력 — files · sections). ⛔ 규칙 레코드(rules · axes — Claude 가 해석한
#             check_project_rules 통과본)를 넘기면 독립이 깨진다 — 모양으로 판별해 exit 11
#   --snapshot 소비자 · 공유 모듈 본문 폴더 — 격리 폴더의 snapshot/<이름>/ 으로 복사한다(리뷰 범위를 줄이지 않는다)
#
# 산출(out-dir): <arm>-<run-id>.json (스키마 출력) · .md (사람용) · .audit.json · .rollouts/ (세션 로그 사본) · .contaminated (오염 시) · .json.session(세션 ID — 감사 sessionFile · --keep-iso 면 감사 iso · resume 입력)
#   감사 inputRefs = 격리 입력 폴더를 가리킨 rollout 명령 수(관측치 — 전체 열람 증명이 아니다) · rollout 이 없으면 "unknown"(추적 불가 · F-595)
#   ⛔ 시작할 때 같은 stem 의 옛 산출을 지우고 감사를 'running'(exit null)으로 먼저 쓴다 — 중간에 멈춘 run 의 산출은 병합 · 차이표가 거부한다
#   실패로 끝나면 감사에 "exit": <종료 코드> · "note": "INDEPENDENT-FAIL(N): …" 이 남는다(그 뒤의 칸은 그대로). 남지 않는 것 = 감사를 쓰기 전의 실패(사용법 10 ·
#   같은 --out 동시 실행 10 · 정책 해석 10 · 11 · --out-dir 생성 11)와 시그널로 죽은 실행(exit null) · cleanup · iso 하위 명령
# stderr: 래퍼의 적용값 줄 'GPT-CHOICE model=<값> (출처) effort=<값> (출처)' 을 그대로 한 줄 옮긴다(래퍼가 그 줄 전에 멈추면 없다)
# exit: 0=성공 · 10=사용법 · 같은 --out 동시 실행 · 11=사전조건(격리 폴더 자리 ${TMPDIR:-/tmp} 가 실제 홈 ~/.claude 아래인 경우(F-509) · 그 실경로가 --repo 와 같은 경우 포함 — GPT 호출 전) · 12~14=래퍼 측정 실패 그대로(14 는 6축 후검사도)
#       15=오염 — 금지 입력 · 격리 미적용 · rollout 감사 적중 · 16=시간 초과(프로세스 그룹째 종료) · 17=planner 가 status=rejected
#       18=GPT 미사용 — 플래그 --model off · GPT CLI 없음 · 세션 선택 off · 격리 인증 파일 없음(실제 CLI 홈에 auth.json 이 없다 — API 키 env ·
#          자격 증명 저장소 로그인만으로는 돌리지 않는다 · 판정 = gpt_iso.py auth-status 한 곳 · 래퍼 auth-check 와 같은 답) — 이 순서로 앞 사유가
#          이긴다. 격리 폴더를 만들지 않고 GPT 를 부르지 않는다(CLI 를 부르지 않는다).
#          stderr 'GPT-OFF: <사유> — …' · 감사 <stem>.audit.json 에 "exit": 18 · "gptOff": "<사유>"(오염 · 측정 실패 아님 — 병합은 --gpt-unavailable)
#       래퍼의 10 · 11 도 그대로 낸다 — --model · --effort 불량(10) · 세션 선택 판독 실패(11) 포함, 사유는 .wrapper.log
#   ⛔ 10~17 은 전부 첫 패스 결과가 아니다 — 0건으로 읽지 않는다. 18 도 결과가 아니지만 실패가 아니다(정본 modules/gpt-strategy.md § GPT 미사용)
set -u
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PLUGIN_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
# fz 고유 산출물 이름(경로 성분 전체 일치) — 입력 가드 · base/head 미러 · 스냅샷 · rollout 감사가 이 표 하나를 쓴다(두 목록이 어긋나던 결함).
#   ⛔ 범용 이름(payload.json · *-result.json)은 여기 넣지 않는다 — 저장소 파일에 흔하다. 직접 입력에만 따로 댄다(GUARD)
FZ_ART_NAMES='code-context\.md|plan-v[0-9][^/]*\.md|plan-final[^/]*\.md|workflow-result[^/]*\.json|review-report\.md|pr-comments\.md|self-review\.md|triage\.md|render-preview\.json'

AUDIT=""   # 이번 실행의 감사 파일 — 잠금을 쥐고 'running' 을 먼저 쓴 뒤에만 찬다(잠금 충돌이 남의 감사를 덮지 않게)
# 실패 줄은 stderr 와 감사(exit · note)에 같은 글자로 남는다 — 리뷰 기록 검사가 그 줄을 감사와 대조해 받는다(F-1244)
die() {
  echo "INDEPENDENT-FAIL($1): $2" >&2
  if [ -n "$AUDIT" ]; then
    python3 - "$AUDIT" "$1" "INDEPENDENT-FAIL($1): $2" <<'PY' || echo "감사 기록 실패: $AUDIT" >&2
import json, os, sys
path, code, line = sys.argv[1], int(sys.argv[2]), sys.argv[3].split("\n", 1)[0]
try:
    audit = json.load(open(path, encoding="utf-8"))
except (OSError, ValueError):
    audit = {}
audit.update(exit=code, note=line)
with open(path + ".part", "w", encoding="utf-8", errors="backslashreplace") as fh:
    json.dump(audit, fh, ensure_ascii=False)
os.replace(path + ".part", path)
PY
  fi
  exit "$1"
}
need() { [ "$1" -ge 2 ] || die 10 "$2 는 값이 필요하다"; }

MODE="${1:-}"; shift || true
# 격리 폴더 정리 — --keep-iso 로 남긴 폴더를 resume 교차가 끝난 뒤 지운다(modules/fz-gpt-subcommands-core.md § resume 교차).
#   ⛔ Lead 명령줄의 `rm -rf "$ISO"` 는 자동 모드 안전 검사가 거부한다(R-C 측정 실측) — 지우기는 런처가 맡고 대상을 확인한다:
#      이름이 이 런처의 mktemp 형식(fz-gpt-iso.XXXXXX)이고 격리 홈(gpt-home/)이 있어야 한다. 아니면 아무것도 지우지 않는다.
if [ "$MODE" = "cleanup" ]; then
  [ "${1:-}" = "--iso" ] && [ -n "${2:-}" ] || die 10 "cleanup 은 --iso D 가 필요하다"
  D="$(cd "$2" 2>/dev/null && pwd -P)" || die 11 "격리 폴더가 없다: $2"
  case "${D##*/}" in fz-gpt-iso.??????) ;; *) die 10 "이 런처가 만든 격리 폴더가 아니다: $D" ;; esac
  [ -d "$D/gpt-home" ] || die 10 "격리 홈(gpt-home/)이 없다 — 격리 폴더가 아니다: $D"
  # 격리 폴더 · 상태 파일 · 소유 표지를 gpt_iso.py cleanup 이 지운다(부모가 지금 TMPDIR 일 때만 — 아니면 그 TMPDIR 로 다시 부른다)
  python3 "$SCRIPT_DIR/gpt_iso.py" cleanup --iso "$D" > /dev/null || die 11 "격리 폴더 삭제 실패(gpt_iso.py cleanup — 부모가 지금 TMPDIR 인지 본다): $D"
  echo "INDEPENDENT-CLEANUP: $D"
  exit 0
fi

# ── 격리 폴더 — gpt_iso.py prepare --profile independent(허용 목록 프로필 · 상태 파일은 격리 폴더 밖 형제). 메인 경로(plan · review)와 iso
#    하위 명령이 이 한 벌을 쓴다. 읽는 값: PLUGIN_ROOT · REPO · DENIES · STAGE(--repo 가 없을 때 cwd 로 복제할 폴더 — 입력을 모은 폴더).
#    정하는 값: ISO_STATE · ISO · CD · REPO_REAL · CLAUDE_REALS. 실패는 die(gpt_iso.py 종료값 — 18 은 GPT 미사용 · 그 밖 11 · 10 사용법)
#    ⛔ 작업 폴더(env FZ_WORK_DIR — 정문이 넘긴다)와 같은 --deny 는 --work-dir 로 바꾼다(사본 work/ 를 첫 패스에 막고 교차 턴이 연다 — D5)
#    ⛔ 원본 deny(--deny · 저장소 .claude · .fz-work 와 링크 대상)로 다시 구한 사본 deny 집합 = 격리 config deny 줄 집합이어야 한다(deny-check)
make_iso() {
  REPO_REAL=""; [ -n "$REPO" ] && REPO_REAL="$(cd "$REPO" && pwd -P)"
  local src="${REPO_REAL:-$STAGE}" wd="" d dr
  [ -n "${FZ_WORK_DIR:-}" ] && [ -d "$FZ_WORK_DIR" ] && wd="$(cd "$FZ_WORK_DIR" && pwd -P)"
  local prep=(prepare --profile independent --cd "$src") checks=()
  for d in "${DENIES[@]+"${DENIES[@]}"}"; do
    dr="$(cd "$d" && pwd -P)" || die 11 "--deny 폴더 해석 실패: $d"
    if [ -n "$wd" ] && [ "$dr" = "$wd" ]; then prep+=(--work-dir "$wd"); wd=""; continue; fi
    prep+=(--deny "$dr"); checks+=(--deny "$dr")
  done
  # Claude 폴더(~/.claude · 저장소 .claude · .fz-work) 중 링크인 것의 대상 실경로 — rollout 감사(FZ_CLAUDE_REALS)와 deny-check 가 쓴다
  CLAUDE_REALS="$(python3 -c 'import os, sys
for link in sys.argv[1:]:
    real = os.path.realpath(link)
    if real != link and os.path.isdir(real):
        print(real)' "$REAL_HOME/.claude" ${REPO_REAL:+"$REPO_REAL/.claude" "$REPO_REAL/.fz-work"})" || die 11 "Claude 폴더 링크 대상 해석 실패"
  if [ -n "$REPO_REAL" ]; then
    for d in "$REPO_REAL/.claude" "$REPO_REAL/.fz-work"; do [ -e "$d" ] || [ -L "$d" ] && checks+=(--claude "$d"); done
    # Claude 폴더 링크 대상이 저장소 안(저장소 자신 밖)이면 그 사본을 막는다 — 대상 폴더가 w/ 로 복제돼 읽힌다(~/.claude → 저장소 안 폴더 등)
    while IFS= read -r d; do
      case "$d/" in "$REPO_REAL"/?*) prep+=(--deny "$d"); checks+=(--deny "$d") ;; esac
    done <<< "$CLAUDE_REALS"
  fi
  ISO_STATE="$(python3 "$SCRIPT_DIR/gpt_iso.py" "${prep[@]}" 2> "$ISO_ERR")"
  local rc=$?
  if [ "$rc" -ne 0 ]; then
    sed -n 's/^GPT-ISO-[A-Z]*([0-9]*): //p' "$ISO_ERR" | head -1 >&2
    [ "$rc" -eq 18 ] && die 18 "GPT-OFF: $AUTH_FILE_WHY — 격리 폴더를 만들지 않았다(GPT 미사용 · 측정 실패 아님)"
    [ "$rc" -eq 10 ] && die 10 "격리 준비(gpt_iso.py prepare) 사용법 오류"
    die 11 "격리 준비(gpt_iso.py prepare) 실패(exit $rc)"
  fi
  case "$ISO_STATE" in /*/fz-gpt-iso.??????.state.json) ;; *) die 11 "격리 준비가 상태 파일 자리를 내지 않았다" ;; esac
  ISO="${ISO_STATE%.state.json}"
  CD="$(python3 -c 'import json, sys; print(json.load(open(sys.argv[1], encoding="utf-8"))["cd_iso"])' "$ISO_STATE")" \
    || die 11 "격리 상태의 작업 폴더를 읽지 못했다"
  python3 "$SCRIPT_DIR/gpt_iso.py" deny-check "$ISO_STATE" ${checks[@]+"${checks[@]}"} > /dev/null 2> "$ISO_ERR" \
    || { sed -n 's/^GPT-ISO-[A-Z]*([0-9]*): //p' "$ISO_ERR" | head -1 >&2; die 11 "원본 deny 와 격리 config 의 deny 집합이 다르다(deny-check)"; }
}

# ── 격리 인증(⛔ 없으면 exit 18 · GPT 미사용 — 정본 modules/gpt-strategy.md § GPT 미사용) — 판정 = gpt_iso.py auth-status 한 곳(래퍼 auth-check ·
#    prepare 와 같은 답 · m5): 실제 CLI 홈의 auth.json 이 일반 파일(링크면 대상)일 때만 있음. API 키 env 만 · 자격 증명 저장소 로그인만이면 없음(18 ·
#    동작 변화). CLI 를 부르지 않는다. 판정 도구가 다른 종료면 없음으로 본다(닫힌 쪽 — 격리 폴더를 만들지 않는다)
AUTH_FILE_WHY="격리 인증 파일 없음"
auth_file_absent() { python3 "$SCRIPT_DIR/gpt_iso.py" auth-status > /dev/null 2>&1; [ $? -ne 0 ]; }

# ── 사전 게이트 둘 — 메인 경로(plan · review)와 iso 하위 명령이 이 한 벌을 부른다. 둘 다 make_iso 전에 건다(실패면 아무것도 만들지 않았다)
# 격리 폴더 자리(⛔ exit 11 · F-509) — 격리 폴더는 ${TMPDIR:-/tmp} 아래에 생기고 과제 · 권한 프로필이 그 경로를 입력
#    폴더로 연다. 그 자리가 실제 홈의 ~/.claude 아래면 GPT 가 Claude 로그 · journal 옆에서 돌고, rollout 감사는 GPT 를 부른 **뒤**에야
#    그 경로(`.claude/`)를 잡는다(호출 비용이 이미 났다). 그래서 mktemp · 래퍼 호출 전에 실경로로 비교해 멈춘다.
#    TMPDIR 이 없거나 풀리지 않으면 여기서 판정하지 않는다 — make_iso 의 mktemp 가 11 로 멈춘다. ~/.claude 가 링크여도 실경로로 함께 본다
#    읽는 값: REAL_HOME. 정하는 값: CLAUDE_DIR · CLAUDE_DIR_REAL(rollout 감사의 링크 대상 목록은 make_iso 의 CLAUDE_REALS 다)
gate_iso_place() {
  ISO_PARENT="$(cd "${TMPDIR:-/tmp}" 2>/dev/null && pwd -P)" || ISO_PARENT=""
  CLAUDE_DIR="$REAL_HOME/.claude"
  CLAUDE_DIR_REAL="$(cd "$CLAUDE_DIR" 2>/dev/null && pwd -P)" || CLAUDE_DIR_REAL="$CLAUDE_DIR"
  if [ -n "$ISO_PARENT" ]; then
    case "$ISO_PARENT/" in
      "$CLAUDE_DIR"/*|"$CLAUDE_DIR_REAL"/*)
        die 11 "격리 폴더가 ~/.claude 아래에 생긴다 — TMPDIR 을 바꾸거나 unset 한다(TMPDIR='${TMPDIR:-}' → $ISO_PARENT · F-509). GPT 를 부르지 않았다" ;;
    esac
  fi
}

# 금지 입력(⛔ exit 15 — Claude 산출물이 첫 패스에 들어가면 독립이 아니다). 인자: 직접 입력 파일… -- 폴더(base · head · 스냅샷)… -- --repo
#    ~/.claude 아래(실경로)는 무엇이든 금지 · --repo 의 .claude · .fz-work 아래(링크면 대상 실경로도)도 무엇이든 금지 — 단 그 실경로가
#    저장소 자신이거나 저장소 · 홈을 품으면(self-link) 넣지 않는다(넣으면 저장소 · 홈 아래 정상 입력이 전부 막힌다). 작업 폴더는 넣지 않는다 —
#    요구 원문 · 지침 색인 같은 정당한 입력이 거기 있다. 이름 규칙은 파일과 폴더 안 파일에만. --deny 폴더는 입력이 아니라 보지 않는다. 읽는 값: REAL_HOME
gate_inputs() {
  GUARD="$(FZ_ART_NAMES="$FZ_ART_NAMES" python3 - "$REAL_HOME" "$@" <<'PY'
import os, re, sys
home, argv = sys.argv[1], sys.argv[2:]
a = argv.index("--"); b = argv.index("--", a + 1)
files, dirs, repo = [x for x in argv[:a] if x], [x for x in argv[a + 1:b] if x], [x for x in argv[b + 1:] if x]
FZ = re.compile(os.environ["FZ_ART_NAMES"])                 # fz 고유 이름 — 어디서든 금지
GENERIC = re.compile(r"payload\.json|.+-result\.json")      # 범용 이름 — 직접 입력에만(base/head 미러 · 스냅샷은 저장소 파일이다)
claude = os.path.join(home, ".claude")
claudes = {claude, os.path.realpath(claude)}
inside = lambda p, c: p == c or p.startswith(c.rstrip(os.sep) + os.sep)   # c 가 / 여도 맞다
repo_claudes = set()                                        # 저장소 .claude · .fz-work 경로와 그 실경로 — 복사된 직접 입력은 권한 표 deny 가 보지 못한다
for r in repo:
    rr = os.path.realpath(r)
    for sub in (".claude", ".fz-work"):
        real = os.path.realpath(os.path.join(rr, sub))
        if not any(inside(x, real) for x in (rr, os.path.realpath(home))):
            repo_claudes |= {os.path.join(rr, sub), real}
hits = []
def check(p, names):
    rp = os.path.realpath(p)
    if any(rp == c or rp.startswith(c + os.sep) for c in claudes):
        hits.append(f"{p} — ~/.claude 아래(에이전트 로그 · journal)")
    elif any(inside(rp, c) for c in repo_claudes):
        hits.append(f"{p} — 저장소 .claude · .fz-work 아래(Claude 작업 기록)")
    elif any(r.fullmatch(os.path.basename(rp)) for r in names):
        hits.append(f"{p} — Claude 산출물 이름")
for f in files:
    check(f, (FZ, GENERIC))
for d in dirs:
    check(d, ())
    for root, _, names in os.walk(d):
        for n in names:
            check(os.path.join(root, n), (FZ,))
for r in repo:
    check(r, ())
print("\n".join(hits))
PY
)" || die 11 "입력 판정 실패"
  [ -z "$GUARD" ] || die 15 "허용 목록 밖 입력 — 독립 첫 패스가 아니다:
$GUARD"
}

# 격리 폴더만 만든다(iso) — 런처 밖에서 래퍼를 부르는 쪽이 독립 런처와 같은 격리를 쓴다(재녹화 러너 sprint-contract-format --live).
#   메인 경로와 같은 순서의 GPT 미사용 게이트(18)와 사전 게이트 둘(격리 폴더 자리 11 · 금지 입력 --repo 15)을 make_iso 전에 건다 — 같은 종료값 · 같은 메시지
#   ⛔ 실패면 stdout 이 비고 만들던 폴더를 지운다(경로를 받지 못한 쪽은 지울 수 없다). 성공한 폴더의 정리는 부른 쪽이 한다(cleanup --iso)
if [ "$MODE" = "iso" ]; then
  REPO="" DENIES=()
  while [ $# -gt 0 ]; do
    case "$1" in
      --repo) need $# "--repo"; REPO="$2"; shift 2 ;;
      --deny) need $# "--deny"; DENIES+=("$2"); shift 2 ;;
      *) die 10 "iso 는 --repo D · --deny D 만 받는다 — 받은 값: $1" ;;
    esac
  done
  # GPT 미사용 — 메인 경로의 GPT 미사용 게이트(아래)와 같은 순서: CLI 없음 · 사용자 선택 · 격리 인증 파일 없음(앞 사유가 이긴다).
  #   iso 는 --model · --effort 를 받지 않으므로 세션 선택을 늘 본다. 어느 사유든 격리 폴더를 만들지 않고 18 이다(CLI 를 부르지 않는다)
  ISO_OFF=""
  bash "$SCRIPT_DIR/gpt-exec.sh" cli-check >/dev/null 2>&1
  if [ $? -eq 18 ]; then
    ISO_OFF="CLI 없음"
  elif [ "$(bash "$SCRIPT_DIR/gpt-choice.sh" get 2>/dev/null)" = "model=off effort=off" ]; then
    ISO_OFF="사용자 선택"
  fi
  if [ -n "$ISO_OFF" ]; then
    echo "GPT-OFF: $ISO_OFF — 격리 폴더를 만들지 않았다(GPT 미사용 · 측정 실패 아님 · modules/gpt-strategy.md § GPT 미사용)" >&2
    exit 18
  fi
  if auth_file_absent; then
    echo "GPT-OFF: $AUTH_FILE_WHY — 격리 폴더를 만들지 않았다(GPT 미사용 · 측정 실패 아님 · modules/gpt-strategy.md § GPT 미사용)" >&2
    exit 18
  fi
  REAL_HOME="$(cd "${HOME:?HOME 미설정}" && pwd -P)"
  gate_iso_place
  for d in "$REPO" "${DENIES[@]+"${DENIES[@]}"}"; do [ -z "$d" ] || [ -d "$d" ] || die 11 "입력 폴더 없음: $d"; done
  gate_inputs -- -- "$REPO"
  ISO="" STAGE="" ISO_ERR="$(mktemp "${TMPDIR:-/tmp}/fz-gpt-in.XXXXXX")" || die 11 "격리 준비 오류 파일 생성 실패(mktemp)"
  trap 'rm -f "$ISO_ERR"; [ -n "$STAGE" ] && rm -rf "$STAGE"; [ -n "$ISO" ] && python3 "$SCRIPT_DIR/gpt_iso.py" cleanup --iso "$ISO" > /dev/null 2>&1' EXIT
  [ -n "$REPO" ] || { STAGE="$(mktemp -d "${TMPDIR:-/tmp}/fz-gpt-in.XXXXXX")" || die 11 "입력 폴더 생성 실패(mktemp)"; }
  make_iso
  rm -f "$ISO_ERR"; [ -n "$STAGE" ] && rm -rf "$STAGE"
  trap - EXIT
  echo "$ISO"
  exit 0
fi
case "$MODE" in
  plan|review) ;;
  *) die 10 "mode 는 plan|review|cleanup|iso — 받은 값: '${MODE}'" ;;
esac

ARM="" RUN_ID="" OUT_DIR="" TIMEOUT=1800 REQ="" SC="" RULES="" DIFF="" META="" BASE_DIR="" HEAD_DIR="" REPO="" KEEP_ISO="" FRAME=""
SNAPS=() DENIES=()
CHOICE_ARGS=()   # --model · --effort — 주어진 것만 받은 그대로 래퍼에 넘긴다(기본값 없음 · 형식 검증은 래퍼)
MODEL_FLAG="" EFFORT_FLAG="" MODEL_OFF=""   # GPT 미사용 판정용 — 플래그를 받았는가 · --model off 인가(아래 사전 게이트)
while [ $# -gt 0 ]; do
  case "$1" in
    --arm)             need $# "--arm";             ARM="$2"; shift 2 ;;
    --run-id)          need $# "--run-id";          RUN_ID="$2"; shift 2 ;;
    --out-dir)         need $# "--out-dir";         OUT_DIR="$2"; shift 2 ;;
    --timeout)         need $# "--timeout";         TIMEOUT="$2"; shift 2 ;;
    --model)           need $# "--model";           CHOICE_ARGS+=(--model "$2"); MODEL_FLAG=1; [ "$2" = "off" ] && MODEL_OFF=1; shift 2 ;;
    --effort)          need $# "--effort";          CHOICE_ARGS+=(--effort "$2"); EFFORT_FLAG=1; shift 2 ;;
    --requirement)     need $# "--requirement";     REQ="$2"; shift 2 ;;
    --sprint-contract) need $# "--sprint-contract"; SC="$2"; shift 2 ;;
    --rules-index)     need $# "--rules-index";     RULES="$2"; shift 2 ;;
    --diff)            need $# "--diff";            DIFF="$2"; shift 2 ;;
    --pr-meta)         need $# "--pr-meta";         META="$2"; shift 2 ;;
    --base)            need $# "--base";            BASE_DIR="$2"; shift 2 ;;
    --head)            need $# "--head";            HEAD_DIR="$2"; shift 2 ;;
    --snapshot)        need $# "--snapshot";        SNAPS+=("$2"); shift 2 ;;
    --repo)            need $# "--repo";            REPO="$2"; shift 2 ;;
    --deny)            need $# "--deny";            DENIES+=("$2"); shift 2 ;;
    --keep-iso)        KEEP_ISO=1; shift ;;
    --frame)           need $# "--frame";           FRAME="$2"; shift 2 ;;
    *) die 10 "알 수 없는 인자: $1" ;;
  esac
done

# ── 사전 게이트: 사용법
printf '%s' "$ARM" | grep -qE '^[A-Za-z0-9._-]+$' || die 10 "--arm 은 [A-Za-z0-9._-]+ — 받은 값: '$ARM'"
printf '%s' "$RUN_ID" | grep -qE '^[A-Za-z0-9._-]+$' || die 10 "--run-id 는 [A-Za-z0-9._-]+ — 받은 값: '$RUN_ID'"
[ -n "$OUT_DIR" ] || die 10 "--out-dir 필수"
printf '%s' "$TIMEOUT" | grep -qE '^[1-9][0-9]*$' || die 10 "--timeout 은 양의 정수(초) — 받은 값: '$TIMEOUT'"
if [ "$MODE" = "plan" ]; then
  [ -n "$REQ" ] || die 10 "plan 은 --requirement 필수"
  [ -z "$DIFF$META$BASE_DIR$HEAD_DIR" ] || die 10 "plan 은 --diff · --pr-meta · --base · --head 를 받지 않는다"
else
  [ -n "$DIFF" ] || die 10 "review 는 --diff 필수"
  [ -z "$SC" ] || die 10 "review 는 --sprint-contract 를 받지 않는다"
fi
[ -z "$FRAME" ] || [ "$MODE" = "review" ] || die 10 "--frame 은 review 전용이다 — 계획 검증은 격리 첫 패스가 아니다(XE-11)"
# ── 정책 — 역할 · 스키마 · spawn 문장 · frame 을 resolver 에게 묻는다(R-06 · SC-2). ⛔ 런처는 정책 값을 직접 갖지 않는다
POL_KIND="independent-$MODE"
case "${FZ_GPT_CALL_LABEL:-}" in independent-*|peer-independent-*) POL_KIND="$FZ_GPT_CALL_LABEL" ;; esac
POL_ARGS=("$POL_KIND")
[ -n "$FRAME" ] && POL_ARGS+=(--frame "$FRAME")
# 정문 경유면 정문이 해석에 쓴 플러그인 루트(env 채널) · 직접 호출이면 이 런처의 루트 — 같은 resolver 가 답한다
POL_ROOT="${FZ_GPT_POLICY_ROOT:-$PLUGIN_ROOT}"
[ -f "$POL_ROOT/scripts/gpt_kinds.py" ] && [ -f "$POL_ROOT/scripts/gpt-kinds.json" ] || die 11 "정책 resolver 가 없다: $POL_ROOT/scripts"
POL="$(python3 "$POL_ROOT/scripts/gpt_kinds.py" launcher-policy "${POL_ARGS[@]}")"; POL_RC=$?
case "$POL_RC" in
  0) ;;
  10) die 10 "정책 해석 거부 — 위 GPT-KINDS-USAGE 줄" ;;
  *) die 11 "정책 해석 실패(resolver exit $POL_RC)" ;;
esac
ROLE="" SCHEMA="" SPAWN_LINE="" FRAME_FILE=""
while IFS= read -r line; do
  case "$line" in
    ROLE=*) ROLE="${line#ROLE=}" ;;
    SCHEMA=*) SCHEMA="${line#SCHEMA=}" ;;
    SPAWN_LINE=*) SPAWN_LINE="${line#SPAWN_LINE=}" ;;
    FRAME=*) FRAME_FILE="${line#FRAME=}" ;;
  esac
done <<< "$POL"
[ -n "$ROLE" ] && [ -n "$SCHEMA" ] && [ -n "$SPAWN_LINE" ] || die 11 "정책 해석 결과가 비었다: $POL"

# 같은 stem 의 옛 산출 — 지울 파일은 명시 목록이다(글롭 금지). 정상 경로(잠금 뒤)와 GPT 미사용 경로가 이 목록 하나를 쓴다
clear_stem() {
  rm -f "$OUT" "$OUT.session" "$OUT.stream.log" "$OUT_DIR/$BASE_NAME.md" "$OUT_DIR/$BASE_NAME.audit.json" \
    "$OUT_DIR/$BASE_NAME.contaminated" "$OUT_DIR/$BASE_NAME.wrapper.log"
}

# ── 사전 게이트: GPT 미사용(⛔ exit 18 — 정본 modules/gpt-strategy.md § GPT 미사용) — 플래그 --model off · GPT CLI 없음(래퍼 cli-check 18) ·
#    세션 선택 off(래퍼와 같은 규칙 — 두 필드가 모두 플래그가 아니면 선택을 본다)면 격리 폴더를 만들지 않고 CLI 를 부르지 않는다.
#    ⛔ 격리 폴더 자리 · 입력 게이트(11 · 15)보다 먼저다 — GPT 를 쓰지 않는 사용자는 GPT 홈 · 인증이 없을 수 있다(11 이 18 을 가리지 않게).
#    격리 인증 파일 없음(auth_file_absent — gpt_iso.py auth-status · 래퍼 auth-check 와 같은 답)이 그다음이다 — 앞 사유(플래그 · CLI 없음 ·
#    사용자 선택)가 있으면 그 사유가 이긴다
#    ⛔ 감사에 exit 18 · gptOff 를 남긴다 — 같은 stem 의 옛 산출을 지운 뒤다(옛 결과가 새 판정으로 읽히지 않게). 오염(.contaminated) · 측정 실패가 아니다
OFF_WHY=""
if [ -n "$MODEL_OFF" ]; then
  OFF_WHY="플래그"
else
  bash "$SCRIPT_DIR/gpt-exec.sh" cli-check >/dev/null 2>&1
  if [ $? -eq 18 ]; then
    OFF_WHY="CLI 없음"
  elif [ -z "$MODEL_FLAG" ] || [ -z "$EFFORT_FLAG" ]; then
    # get 의 stdout 만 본다 — 'model=off effort=off' 는 exit 0 에서만 나온다(3 · 4 · 5 · 11 은 stdout 이 없다 — off 가 아니다)
    [ "$(bash "$SCRIPT_DIR/gpt-choice.sh" get 2>/dev/null)" = "model=off effort=off" ] && OFF_WHY="사용자 선택"
  fi
  [ -z "$OFF_WHY" ] && auth_file_absent && OFF_WHY="$AUTH_FILE_WHY"
fi
if [ -n "$OFF_WHY" ]; then
  mkdir -p "$OUT_DIR" || die 11 "--out-dir 생성 실패: $OUT_DIR"
  OUT_DIR="$(cd "$OUT_DIR" && pwd -P)"; BASE_NAME="${ARM}-${RUN_ID}"; OUT="$OUT_DIR/$BASE_NAME.json"
  mkdir "$OUT.lock" 2>/dev/null || die 10 "같은 --out 이 이미 실행 중이다(또는 전 실행의 잠금이 남았다): $OUT.lock"
  clear_stem; rm -rf "$OUT_DIR/$BASE_NAME.rollouts"
  printf '{"exit": 18, "gptOff": "%s", "note": "GPT 미사용 — %s · 첫 패스를 돌리지 않았다(결과 · 오염 · 측정 실패 아님 — 병합은 --gpt-unavailable)", "sessionFile": null}\n' \
    "$OFF_WHY" "$OFF_WHY" > "$OUT_DIR/$BASE_NAME.audit.json"; OFF_RC=$?
  rm -rf "$OUT.lock"
  [ "$OFF_RC" -eq 0 ] || die 11 "감사 기록 실패: $OUT_DIR/$BASE_NAME.audit.json"
  echo "GPT-OFF: $OFF_WHY — GPT 독립 첫 패스를 돌리지 않았다(GPT 미사용 · 측정 실패 아님 — 그 단계를 건너뛰고 [GPT 미사용 — 사유] 를 남긴다 · 병합은 --gpt-unavailable · modules/gpt-strategy.md § GPT 미사용). 감사: $OUT_DIR/$BASE_NAME.audit.json" >&2
  exit 18
fi

# ── 같은 --out 동시 실행 거부 (mkdir 는 원자적이다)
mkdir -p "$OUT_DIR" || die 11 "--out-dir 생성 실패: $OUT_DIR"
OUT_DIR="$(cd "$OUT_DIR" && pwd -P)"
BASE_NAME="${ARM}-${RUN_ID}"
OUT="$OUT_DIR/$BASE_NAME.json"
mkdir "$OUT.lock" 2>/dev/null || die 10 "같은 --out 이 이미 실행 중이다(또는 전 실행의 잠금이 남았다): $OUT.lock"
ISO="" STAGE="" ISO_ERR=""
# ⛔ 격리 폴더 · 상태 파일은 gpt_iso.py cleanup 이 지운다(이름 꼴 · gpt-home · 부모 = 지금 TMPDIR 을 확인한다 — 잘못 풀린 경로를 지우지 않는다)
cleanup() {
  rm -rf "$OUT.lock"; [ -n "$ISO_ERR" ] && rm -f "$ISO_ERR"; [ -n "$STAGE" ] && rm -rf "$STAGE"
  [ -n "$ISO" ] && [ -z "$KEEP_ISO" ] && python3 "$SCRIPT_DIR/gpt_iso.py" cleanup --iso "$ISO" > /dev/null 2>&1
}
trap cleanup EXIT

# ── 같은 stem 의 옛 산출 정리 + 감사 선기록 — 다시 돌린 run 이 옛 `.contaminated` 로 거부되거나, 옛 성공 감사가 새 미감사 출력을 보증하지 않게.
#    ⛔ 지울 파일은 명시 목록이다(글롭 금지). 감사는 'running'(exit null)으로 먼저 쓰고 끝에 덮는다 — 중간에 멈춘 run 은 병합 · 차이표가 거부한다
#    ⛔ 아래 사전 게이트(11 · 15)보다 먼저다 — 입력에서 막힌 실행도 자기 종료 코드와 실패 줄을 감사에 남긴다(die)
clear_stem
printf '{"exit": null, "note": "running — 감사가 끝나기 전에 런처가 멈췄다(중단 · 시그널). 결과가 아니다"}\n' > "$OUT_DIR/$BASE_NAME.audit.json"
AUDIT="$OUT_DIR/$BASE_NAME.audit.json"

# ── 사전 게이트: 격리 폴더 자리(⛔ exit 11) — gate_iso_place(위 · iso 하위 명령과 같은 한 벌)
#    ⛔ GPT 미사용 사전 게이트(18) 뒤다 — GPT 를 쓰지 않는 세션은 여기까지 오지 않는다(18 이 11 을 이긴다 · tests/fixtures/gpt/off).
REAL_HOME="$(cd "${HOME:?HOME 미설정}" && pwd -P)"
gate_iso_place

# ── 사전 게이트: 입력 실재 · 금지 입력(⛔ exit 15 — gate_inputs(위 · iso 하위 명령과 같은 한 벌))
for f in "$REQ" "$SC" "$RULES" "$DIFF" "$META"; do [ -z "$f" ] || [ -s "$f" ] || die 11 "입력 파일 없음/빈 파일: $f"; done
for d in "$BASE_DIR" "$HEAD_DIR" "$REPO" "${SNAPS[@]+"${SNAPS[@]}"}" "${DENIES[@]+"${DENIES[@]}"}"; do [ -z "$d" ] || [ -d "$d" ] || die 11 "입력 폴더 없음: $d"; done
gate_inputs "$REQ" "$SC" "$RULES" "$DIFF" "$META" -- "$BASE_DIR" "$HEAD_DIR" "${SNAPS[@]+"${SNAPS[@]}"}" -- "$REPO"
# ⛔ --rules-index 는 원문 색인이다 — 규칙 레코드(Claude 의 해석)를 넘기면 GPT 가 그 해석을 원문으로 알고 받아쓴다(독립 붕괴 · 리뷰 C:C-1)
if [ -n "$RULES" ] && python3 -c 'import json, sys
d = json.load(open(sys.argv[1], encoding="utf-8"))
sys.exit(0 if isinstance(d, dict) and "rules" in d and "sections" not in d else 1)' "$RULES" 2>/dev/null; then
  die 11 "--rules-index 에 규칙 레코드(rules · axes — Claude 가 해석한 통과본)를 넘겼다. 지침 원문 색인(extract_project_rules.py 의 files · sections)을 넘긴다"
fi

# ── 입력 · 격리 폴더 — 입력을 먼저 모은 폴더(STAGE)에 둔다. --repo 가 없으면 그 폴더를 make_iso 가 w/ 로 복제한다(cwd = 입력 · 저장소 보고 R2).
#    --repo 가 있으면 cwd 는 저장소 사본이고 입력은 격리 io/input 으로 map(홈 꼴 → 자리표시)해 옮긴 뒤 송신 전 검사(preflight --kind input)로 본다 —
#    io/input 은 prepare 의 iso-tree-scan 뒤에 생겨 그 검사가 보지 못한다
ISO_ERR="$(mktemp "${TMPDIR:-/tmp}/fz-gpt-in.XXXXXX")" || die 11 "격리 준비 오류 파일 생성 실패(mktemp)"
STAGE="$(mktemp -d "${TMPDIR:-/tmp}/fz-gpt-in.XXXXXX")" || die 11 "입력 폴더 생성 실패(mktemp)"
put() { [ -z "$1" ] || cp "$1" "$STAGE/$2" || die 11 "입력 복사 실패: $1"; }
put_dir() { [ -z "$1" ] || { mkdir -p "$STAGE/$2" && cp -R "$1"/. "$STAGE/$2/"; } || die 11 "입력 폴더 복사 실패: $1"; }
put "$REQ" requirement.md; put "$SC" sprint-contract.md; put "$RULES" rules-index.json; put "$DIFF" diff.patch; put "$META" pr-meta.json
put_dir "$BASE_DIR" base; put_dir "$HEAD_DIR" head
for d in "${SNAPS[@]+"${SNAPS[@]}"}"; do put_dir "$d" "snapshot/$(basename "$d")"; done
make_iso
# 문서 입력(요구 · 계약 · 지침 색인 · PR 메타)은 원본을 송신 전 검사로 본다 — 판정 집합 꼴(홈 경로 · 계정 꼴 · 메일)이 있으면 11 · GPT 를
#   부르지 않는다(가짜 HOME 에서도 계정 DB 홈은 판정 집합이다). 프롬프트에 인라인되는 본문은 래퍼가 map 하지만 격리 폴더 안 사본은 GPT 가 도구로 읽는다
DOCS=()
for n in requirement.md sprint-contract.md rules-index.json pr-meta.json; do [ -f "$STAGE/$n" ] && DOCS+=(--file "$STAGE/$n"); done
if [ "${#DOCS[@]}" -gt 0 ]; then
  python3 "$SCRIPT_DIR/gpt_iso.py" preflight "$ISO_STATE" --kind input "${DOCS[@]}" 2> "$ISO_ERR" \
    || { sed -n 's/^GPT-ISO-[A-Z]*([0-9]*): //p' "$ISO_ERR" | head -1 >&2; die 11 "GPT-ISO(preflight-input): 문서 입력에 판정 집합 꼴이 있다 — GPT 를 부르지 않았다"; }
fi
if [ -n "$REPO_REAL" ]; then
  INPUT_DIR="$ISO/io/input"
  mkdir -p "$INPUT_DIR" || die 11 "격리 입력 폴더 생성 실패"
  ( cd "$STAGE" && find . -type f ) | LC_ALL=C sort > "$ISO_ERR.lst" || die 11 "입력 목록 실패"
  while IFS= read -r f; do
    f="${f#./}"; mkdir -p "$INPUT_DIR/$(dirname "$f")" || die 11 "격리 입력 폴더 생성 실패"
    python3 "$SCRIPT_DIR/gpt_iso.py" map "$ISO_STATE" < "$STAGE/$f" > "$INPUT_DIR/$f" 2> "$ISO_ERR" \
      || { sed -n 's/^GPT-ISO-[A-Z]*([0-9]*): //p' "$ISO_ERR" | head -1 >&2; rm -f "$ISO_ERR.lst"; die 11 "입력 파일 map 실패: $f"; }
  done < "$ISO_ERR.lst"
  rm -f "$ISO_ERR.lst"
  if [ -n "$(ls -A "$INPUT_DIR")" ]; then
    python3 "$SCRIPT_DIR/gpt_iso.py" preflight "$ISO_STATE" --kind input --file "$INPUT_DIR" 2> "$ISO_ERR" \
      || { sed -n 's/^GPT-ISO-[A-Z]*([0-9]*): //p' "$ISO_ERR" | head -1 >&2; die 11 "GPT-ISO(preflight-input): 격리 입력에 판정 집합 꼴이 있다 — GPT 를 부르지 않았다"; }
  fi
else
  INPUT_DIR="$CD"
fi
rm -rf "$STAGE"; STAGE=""

# ── 과제 프롬프트 — 역할 본문은 래퍼 --inject-skill 이 넣는다(격리 사본 경로 → 팩 경로가 풀린다)
{
  echo "[독립 첫 패스 — $MODE] 다른 모델과 독립으로 수행한다. 다른 모델의 계획 · 리뷰 · 중간 산출물을 찾거나 읽지 않는다."
  echo "$SPAWN_LINE"   # 레지스트리 spawn 값이 고른 문장 — resolver 소관(SC-2)
  echo "읽기는 권한 프로필로 제한돼 있다 — 막힌 경로를 우회하려 하지 않는다."
  # F-595 — 격리 입력 폴더는 막힌 임시 루트 아래에 있다. 허용을 적지 않으면 모델이 '막힌 경로' 로 읽고 입력을 시도 없이 건너뛴다
  echo "아래 격리 입력 폴더는 상위 폴더(임시 루트)가 막혀 있어도 읽기가 허용돼 있다 — 입력 파일은 읽어도 된다."
  echo
  echo "## 입력 (격리 입력 폴더 $INPUT_DIR)"
  [ -n "$REQ" ] && echo "- requirement.md — 요구사항 원문"
  [ -n "$SC" ] && echo "- sprint-contract.md — 합의된 Sprint Contract"
  [ -n "$RULES" ] && echo "- rules-index.json — 지침 파일 원문 색인(해석 없음). 규칙 레코드는 직접 만든다(Project Rules 절)"
  [ -n "$DIFF" ] && echo "- diff.patch — 리뷰 대상 diff"
  [ -n "$META" ] && echo "- pr-meta.json — PR 메타"
  [ -n "$BASE_DIR" ] && echo "- base/ — 변경 전 원본(저장소 상대 경로 그대로)"
  [ -n "$HEAD_DIR" ] && echo "- head/ — 변경 후 원본(저장소 상대 경로 그대로)"
  for d in "${SNAPS[@]+"${SNAPS[@]}"}"; do echo "- snapshot/$(basename "$d")/ — 소비자 · 공유 모듈 본문"; done
  if [ -n "$REPO_REAL" ]; then echo; echo "## 저장소"; echo "$CD — 읽기 전용(대상 저장소의 격리 사본 · 작업 폴더)"; fi
  echo
  if [ "$MODE" = "plan" ]; then
    echo "## 출력"; echo "스키마의 JSON 한 객체(fz-planner 출력 형식)."
    echo; echo "## 요구사항"; cat "$REQ"
  else
    echo "## 출력"
    echo "스키마의 JSON 한 객체 — 결함은 issues, 솜씨 항목은 craft, 6축마다 axis_coverage 한 행. 파일 경로는 저장소 상대 경로로 쓴다(head/ 접두 없이)."
    echo "issues 와 craft 의 evidence 에는 diff 에 있는 코드 원문을 백틱으로 인용한다 — 병합이 그 인용을 diff 에서 다시 찾지 못하면 게시하지 않는다."
  fi
} > "$ISO/prompt.txt"
# frame(측정 전용) — 기본 본문 뒤에 덧붙인다. 기본 본문은 바이트 그대로다(S0 해시 · P-16) · spawn 문장도 그대로 앞에 남는다(XE-23)
if [ -n "$FRAME_FILE" ]; then
  { echo; echo "## Frame — $FRAME"; cat "$FRAME_FILE"; } >> "$ISO/prompt.txt" || die 11 "frame 덧붙이기 실패: $FRAME_FILE"
fi

# ── 실행 — ⛔ 래퍼를 새 프로세스 그룹에서 띄운다. 시간 초과면 그룹째 죽인다(래퍼만 죽이면 그 아래 CLI 가 고아로 남아 세션을 계속 쓴다)
TEL="${FZ_TELEMETRY_DIR:-$REAL_HOME/.fz/telemetry}"   # ⛔ 가짜 HOME 이면 래퍼 기본값이 달라져 행이 조용히 사라진다 — 명시로 넘긴다
CHOICE_DIR="${FZ_GPT_CHOICE_DIR:-$REAL_HOME/.fz/gpt-choice}"   # ⛔ 같은 이유 — 가짜 HOME 이면 래퍼(gpt-choice.sh get)의 선택 폴더가 격리 홈 아래로 바뀌어 Lead 세션 선택이 조용히 빠진다
#    ⛔ 상대 경로여도 절대 경로로 바꾸지 않고 그대로 넘긴다 — get 이 exit 5('선택 없음' · config)로 처리하는 것이 계약이다(set 도 거부한다).
#       런처가 자기 cwd 로 풀면 격리 팔만 규칙을 조용히 다시 해석해 다른 폴더를 읽는다. 세션 id(CLAUDE_CODE_SESSION_ID — 선택 파일 이름)는 env 가 그대로 물려준다
# SCHEMA 는 위 정책(resolver)이 정했다
FZ_PYTHON3="$(python3 -c 'import sys; print(sys.executable)')"   # ⛔ HOME 을 바꾸기 전에 해석기를 절대 경로로 고정한다(F-1261 — 래퍼가 python3 이름으로 쓴다)
[ -x "$FZ_PYTHON3" ] || die 11 "python3 해석기 실경로를 구하지 못했다"
perl -e 'setpgrp(0, 0); exec @ARGV' env HOME="$ISO/home" CODEX_HOME="$ISO/gpt-home" FZ_PYTHON3="$FZ_PYTHON3" FZ_GPT_ISO_STATE="$ISO_STATE" FZ_TELEMETRY_DIR="$TEL" FZ_GPT_CHOICE_DIR="$CHOICE_DIR" \
  bash "$SCRIPT_DIR/gpt-exec.sh" exec --cd "$CD" --out "$OUT" --prompt-file "$ISO/prompt.txt" --schema "$SCHEMA" \
  ${CHOICE_ARGS[@]+"${CHOICE_ARGS[@]}"} --gpt-skill "$ROLE" --inject-skill "$ISO/gpt-home/skills/fz-$ROLE/SKILL.md" --config-permissions \
  > "$OUT_DIR/$BASE_NAME.wrapper.log" 2>&1 &
WPID=$!
# 감시자 — ⛔ 자기 sleep 을 trap 으로 정리한다(서브셸만 죽이면 `sleep $TIMEOUT` 이 고아로 남는다 — 정상 run 마다 30분짜리 프로세스).
#    ⛔ 시간 초과면 본문이 감시자를 죽이지 않고 KILL 까지 기다린다 — TERM 을 무시한 자손이 격리 폴더를 지운 뒤에도 남지 않게
( trap 'kill "$SP" 2>/dev/null; exit 0' TERM; sleep "$TIMEOUT" & SP=$!; wait "$SP"
  touch "$ISO/.timed-out"; kill -TERM -- "-$WPID" 2>/dev/null; sleep 3; kill -KILL -- "-$WPID" 2>/dev/null ) >/dev/null 2>&1 &
TPID=$!
wait "$WPID"; RC=$?
if [ -f "$ISO/.timed-out" ]; then wait "$TPID" 2>/dev/null
else kill "$TPID" 2>/dev/null; wait "$TPID" 2>/dev/null; fi
TIMED_OUT=0; [ -f "$ISO/.timed-out" ] && TIMED_OUT=1
# ── 적용값 표시 — 래퍼는 CLI 호출 직전 stderr 에 'GPT-CHOICE …' 한 줄을 찍지만 위에서 .wrapper.log 로 받았다. 그 줄 하나를 런처 stderr 로 옮긴다 —
#    안 옮기면 Lead 가 격리 팔의 적용 모델·effort 와 출처를 못 보고, 배선이 빠져도 드러나지 않는다. 래퍼가 그 줄 전에 멈췄으면 없다(조용히 넘어간다).
#    ⛔ 리다이렉션 순서 — 찾은 줄은 stderr(>&2)로 보내고, 그 뒤의 2>/dev/null 은 grep 자신의 오류만 버린다
grep -m1 '^GPT-CHOICE ' "$OUT_DIR/$BASE_NAME.wrapper.log" >&2 2>/dev/null
grep -m1 '^GPT-OFF: ' "$OUT_DIR/$BASE_NAME.wrapper.log" >&2 2>/dev/null   # 래퍼가 GPT 미사용(18)으로 끝났으면 그 사유 줄도 옮긴다
grep -m1 '^GATE-FAIL(' "$OUT_DIR/$BASE_NAME.wrapper.log" >&2 2>/dev/null   # 래퍼가 멈춘 원인 줄 — 요약의 '래퍼 exit N' 만으로는 원인이 보이지 않는다

# ── 감사 · 후검사 · 렌더 — rollout 은 세션 폴더의 jsonl **전부**(격리 config `[agents] enabled = false` 가 spawn 도구를 끈다 —
#    R-G2 실 CLI exec · resume 프로브 `multi_agent_version: disabled` · F-436. 감사는 그래도 spawn 수를 센다)
rm -rf "$OUT_DIR/$BASE_NAME.rollouts"; mkdir -p "$OUT_DIR/$BASE_NAME.rollouts"
find "$ISO/gpt-home/sessions" -name '*.jsonl' -exec cp {} "$OUT_DIR/$BASE_NAME.rollouts/" \; 2>/dev/null
FZ_ART_NAMES="$FZ_ART_NAMES" FZ_CLAUDE_REALS="$CLAUDE_REALS" FZ_INPUT_DIR="$INPUT_DIR" FZ_ISO_STATE="$ISO_STATE" FZ_ISO_PY_DIR="$SCRIPT_DIR" python3 - "$MODE" "$OUT" "$OUT_DIR/$BASE_NAME" "$REAL_HOME" "$REPO_REAL" "$ISO" "$RC" "$TIMED_OUT" "$SCHEMA" "$KEEP_ISO" "$PLUGIN_ROOT" "$FRAME" "$FRAME_FILE" <<'PY'
import glob, hashlib, importlib.util, json, os, re, shlex, sys
mode, out, stem, home, repo, iso, rc, timed_out, schema_p = sys.argv[1:10]
keep = sys.argv[10:11] == ["1"]   # --keep-iso — 격리 홈이 남아야 resume 이 세션을 잇는다
plugin_root = sys.argv[11]
frame, frame_file = sys.argv[12] or None, sys.argv[13]
frame_sha = hashlib.sha256(open(frame_file, "rb").read()).hexdigest() if frame_file else None
INPUT_DIR = os.environ["FZ_INPUT_DIR"]   # 격리 입력 폴더 — --repo 면 <iso>/io/input(map 한 사본) · 없으면 cwd(입력을 모은 폴더의 w/ 사본)
sys.path.insert(0, os.environ["FZ_ISO_PY_DIR"])
import gpt_iso   # turn 문맥 권한 판정(context_verdict) — autoload-check 와 같은 규칙(허용 목록 꼴)
# Z-12 — GPT 가 받은 프롬프트의 해시. prompt.txt 는 격리 폴더와 함께 지워지므로 지금 남긴다. 비교용은 격리 경로를 토큰으로 바꾼 값(P-16)
_prompt = open(os.path.join(iso, "prompt.txt"), "rb").read() if os.path.isfile(os.path.join(iso, "prompt.txt")) else None
prompt_sha = {"raw": hashlib.sha256(_prompt).hexdigest(), "normalized": hashlib.sha256(_prompt.replace(iso.encode(), b"<ISO>")).hexdigest()} if _prompt else None
# promptSha256 은 디스크 <iso>/prompt.txt(스킬 주입 · map 전 원문) 해시다. 실제로 보낸 가린 본문(래퍼 ${OUT}.sent.txt)의 해시는 sentSha256 — 없으면 None
sent_sha = hashlib.sha256(open(out + ".sent.txt", "rb").read()).hexdigest() if os.path.isfile(out + ".sent.txt") else None
# ⛔ 입력 해시는 격리 사본에서 잰다 — GPT 가 실제로 본 내용이다(읽기 전용 프로필이라 실행 중에 바뀌지 않는다). 병합이 stale 을 가린다
inputs = {n: hashlib.sha256(open(os.path.join(INPUT_DIR, n), "rb").read()).hexdigest()
          for n in ("diff.patch", "requirement.md", "sprint-contract.md", "rules-index.json", "pr-meta.json")
          if os.path.isfile(os.path.join(INPUT_DIR, n))}
# P-07 — 폴더 입력(base · head · snapshot/<이름>)도 GPT 가 본 사본의 tree hash 로 남긴다: 같은 diff 에 다른 head 를 붙인 run 을 병합이 가른다
#    ⛔ 링크는 따라가지 않는다 — cp -R 은 링크를 링크로 옮긴다. 대상 내용을 읽으면 격리 밖 파일이 해시에 섞이고 끊긴 링크에서 감사가 죽는다
def tree_hash(d):
    h = hashlib.sha256()
    for root, dirs, files in sorted(os.walk(d)):
        dirs.sort()
        for f in sorted(files) + sorted(x for x in dirs if os.path.islink(os.path.join(root, x))):
            p = os.path.join(root, f)
            body = b"L" + os.readlink(p).encode() if os.path.islink(p) else hashlib.sha256(open(p, "rb").read()).digest()
            h.update(os.path.relpath(p, d).encode() + b"\0" + body)
    return h.hexdigest()
for n in ("base", "head"):
    if os.path.isdir(os.path.join(INPUT_DIR, n)):
        inputs[n + "/"] = tree_hash(os.path.join(INPUT_DIR, n))
snap = os.path.join(INPUT_DIR, "snapshot")
for n in (sorted(os.listdir(snap)) if os.path.isdir(snap) else []):
    inputs[f"snapshot/{n}/"] = tree_hash(os.path.join(snap, n))
rc, timed_out = int(rc), timed_out == "1"
# head/ 결손 표시(fail-visible) — diff 의 변경 후 경로가 head/ 미러에 있는가. 삭제만 있는 PR 은 head/ 가 정당하게 빈다.
#   ⛔ 경로는 diff_anchors.py 로 푼다(git 따옴표 8진 · 탭 꼬리 · a/ b/ — 여기서 다시 짜지 않는다). `diff --git` 블록마다 `@@` 전 헤더만 본다 —
#      hunk 안의 `+++ x` 는 `++ x` 를 더한 소스 행이다. 순수 rename(`rename to`) · 바이너리(`Binary files … differ`)는 ---/+++ 가 없어 따로 잡는다.
#      풀지 못하면 감사를 죽이지 않고 head 에 error 를 적는다(결과 판정이 아니라 표시다)
head = None
hdir, dpath = os.path.join(INPUT_DIR, "head"), os.path.join(INPUT_DIR, "diff.patch")
if mode == "review" and os.path.isdir(hdir) and os.path.isfile(dpath):
    try:
        spec = importlib.util.spec_from_file_location("diff_anchors", os.path.join(plugin_root, "skills", "fz-peer-review", "scripts", "diff_anchors.py"))
        da = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(da)
        def unq(raw):
            raw = raw.split("\t", 1)[0]                 # git 은 공백 경로 끝에 탭을 붙인다 — 탭 앞까지가 경로다(끝 공백 보존 · strip 하지 않는다)
            return da.unquote_path(raw) if raw.startswith('"') else raw
        side = lambda raw: da.strip_prefix(unq(raw))
        post, blk, saw_git, saw_new = set(), None, False, False
        def close(b):
            if b and not b["gone"]:
                p = b["post"] or b["same"]
                if p:
                    post.add(p)
        for line in open(dpath, encoding="utf-8", errors="replace").read().splitlines():
            saw_new = saw_new or line.startswith("+++ ")
            if line.startswith("diff --git "):
                saw_git = True
                close(blk)
                rest = line[len("diff --git "):]
                n = (len(rest) - 5) // 2      # 따옴표 없는 같은 경로 쌍 `a/X b/X` — 모드만 바뀐 파일의 경로
                blk = {"post": None, "gone": False, "hdr": True,
                       "same": rest[2:2 + n] if n > 0 and rest == f"a/{rest[2:2 + n]} b/{rest[2:2 + n]}" else None}
                continue
            if not blk or not blk["hdr"]:
                continue
            if line.startswith("@@"):
                blk["hdr"] = False
            elif line.startswith("deleted file mode"):
                blk["gone"] = True
            elif line.startswith(("rename to ", "copy to ")):
                blk["post"] = unq(line.split(" to ", 1)[1])
            elif line.startswith("+++ "):
                p = side(line[4:])
                blk["gone"], blk["post"] = (True, None) if p == "/dev/null" else (blk["gone"], p)
            elif line.startswith("Binary files ") and line.endswith(" differ"):
                if line.endswith(" and /dev/null differ"):
                    blk["gone"] = True
                elif not blk["post"]:          # 헤더의 같은 경로 쌍을 먼저 — 이름에 ' and ' 가 있으면 이 줄은 모호하다
                    m = re.match(r"Binary files (.+) and (.+) differ$", line)
                    blk["post"] = blk["same"] or (side(m.group(2)) if m else None)
                blk["hdr"] = False
        close(blk)
        if not saw_git and saw_new:            # git 헤더 없는 unified diff — 세지 않고 드러낸다(0 은 '변경 없음' 으로 읽힌다)
            head = {"expected": None, "error": "git 헤더(diff --git) 없는 diff — head 결손을 세지 않았다"}
        else:
            post = sorted(post)
            miss = [p for p in post if not os.path.isfile(os.path.join(hdir, p))]
            head = {"expected": len(post), "present": len(post) - len(miss), "missing": miss[:20]}
    except Exception as e:   # ⛔ 표시용 — 감사 판정을 막지 않는다
        head = {"expected": None, "error": f"{type(e).__name__}: {e}"}
rolls = sorted(glob.glob(os.path.join(stem + ".rollouts", "*.jsonl")))
ROOTS = r"(~|\$HOME|/Users(?:/[^\s'\"]*)?|/)(?=[\s'\";|&)]|$)"
FZ_ART = re.compile(os.environ["FZ_ART_NAMES"])
# Claude 폴더 링크 대상 실경로 — 런처가 make_iso 의 CLAUDE_REALS(권한 표 deny 와 같은 목록)를 줄바꿈으로 넘긴다. 비면 forbid_hit 의 그 규칙은 꺼진다
#   ⛔ 저장소 자신이나 그 조상인 대상은 뺀다 — 넣으면 허용된 저장소 읽기가 전부 적중이 된다
CLAUDE_REALS = [p for p in os.environ.get("FZ_CLAUDE_REALS", "").split("\n") if p and not (p == repo or repo.startswith(p.rstrip("/") + "/"))]
JS_ESC = {"n": "\n", "t": "\t", "r": "\r", "b": "\b", "f": "\f", "v": "\v", "0": "\0"}
def js_strings(src):
    """JS 문자열 리터럴의 값 — js_literals 의 값만(호출부 호환)."""
    return [v for v, _, _ in js_literals(src)]
def js_literals(src):
    """(값, 시작, 끝) — 시작 · 끝은 여는 따옴표부터 닫는 따옴표 다음까지(forbid_hit 이 리터럴 밖 원문만 따로 본다).
    JS 문자열 리터럴의 값 — rollout 의 exec 입력은 JS 프로그램이다(`tools.exec_command({cmd:"…"})` · `{cmd:'…'}` · `const paths = ["…"]`).
    왼쪽부터 읽는다 — 큰따옴표 · 작은따옴표 · 백틱 리터럴을 각각 하나로 읽어, 한 리터럴 안의 다른 따옴표는 그 내용이다
    (`"rg -n 'review-report\\\\.md' x"` 는 큰따옴표 하나 — 안쪽 작은따옴표는 셸 인용으로 남는다). 주석을 따로 보지 않는다 — 주석 속 따옴표는 줄 끝에서 죽는 리터럴이 되고, 주석 속 산출물 경로 언급은 원문 후보가 적중시킨다(알려진 한계).
    JS 이스케이프를 푼다(`\\n` · `\\'` · `\\"` · `\\/` · `\\xHH` · `\\uXXXX` · `\\u{…}` · 그 밖 `\\c` → `c`). 닫히지 않은 리터럴은 버린다.
    ⛔ 4143e7c 는 큰따옴표만 해독해 `{cmd:'cat review-report.md'}` 를 놓쳤다(역검증 3차 ISSUE-001)
    ⛔ 782b980 은 `//` · `/*` 를 주석으로 건너뛰어 정규식 리터럴(`/\\/\\//`) 뒤 같은 줄의 명령을 놓쳤다(역검증 4차) — 주석 판정은 JS 문맥 없이는 못 한다"""
    out, i, n = [], 0, len(src)
    while i < n:
        q = src[i]
        if q not in "\"'`":
            i += 1
            continue
        start, i, buf, closed = i, i + 1, [], False
        while i < n:
            ch = src[i]
            if ch == q:
                closed = True
                break
            if ch == "\n" and q != "`":
                break                                   # 줄을 넘는 따옴표 — 리터럴이 아니다
            if ch == "\\" and i + 1 < n:
                e = src[i + 1]
                m = (re.match(r"u\{([0-9a-fA-F]{1,6})\}|u([0-9a-fA-F]{4})|x([0-9a-fA-F]{2})", src[i + 1:]) if e in "ux" else None)
                if m:
                    try:
                        buf.append(chr(int(next(g for g in m.groups() if g), 16)))
                    except (ValueError, OverflowError):
                        pass
                    i += 1 + m.end()
                    continue
                if e != "\n":                           # 줄 이음 `\\` + 줄바꿈은 아무것도 아니다
                    buf.append(JS_ESC.get(e, e))
                i += 2
                continue
            buf.append(ch)
            i += 1
        if closed:
            out.append(("".join(buf), start, i + 1))
        i += 1
    return out
def shell_words(s):
    """셸 단어 — 따옴표 · 이어 붙인 조각 · 이스케이프를 셸처럼 푼다(`code-context".md"` → 한 단어). 안 닫힌 따옴표면 공백으로만 자른다."""
    try:
        lx = shlex.shlex(s, posix=True, punctuation_chars=True)
        lx.whitespace_split, lx.commenters = True, ""
        return list(lx)
    except ValueError:
        return s.split()
SH_OPS = "();<>|&"
_HIDE = {c: chr(0xE000 + i) for i, c in enumerate(SH_OPS)}   # 따옴표 · 역슬래시로 막은 연산자 글자의 임시 자리(사용자 정의 영역 글자)
_BACK = str.maketrans({v: k for k, v in _HIDE.items()})
def shell_words_ops(s):
    """(셸 단어, 연산자 자리) — 단어는 shell_words 와 같다. 연산자 자리 = 따옴표 · 역슬래시 밖에 선 `|` · `;` · `&&` · 괄호 · 리다이렉션 낱말의 위치.
    shell_words 는 따옴표를 푼 뒤라 `cat '|' x` 의 `'|'` 와 파이프를 가르지 못한다 — 막힌 연산자 글자를 임시 글자로 숨겨 자른 뒤 되돌린다."""
    out, q, i = [], None, 0
    while i < len(s):
        ch = s[i]
        if ch == "\\" and i + 1 < len(s) and (q is None or (q == '"' and s[i + 1] in '"\\$`')):
            out += [ch, _HIDE.get(s[i + 1], s[i + 1])]
            i += 2
            continue
        if q is None and ch in "'\"":
            q = ch
        elif q == ch:
            q = None
        elif q is not None:
            ch = _HIDE.get(ch, ch)
        out.append(ch)
        i += 1
    ws = shell_words("".join(out))
    return [w.translate(_BACK) for w in ws], {k for k, w in enumerate(ws) if w and all(c in SH_OPS for c in w)}
PATH_CH = re.compile(r"[\w.~-]")   # 경로 성분 글자 — 유니코드 단어 글자 · `.` · `~` · `-`
def refers_to(s, target):
    """s 가 target 이나 그 아래 경로를 가리키는가 — 출현이 경로를 시작하고(왼쪽 `/` 묶음을 건너면 텍스트 시작이거나 경로 성분 밖 글자)
    성분을 끝낼 때(다음 글자가 없거나 경로 성분 밖 글자 — `/` 포함)만 센다."""
    i = s.find(target)
    while i >= 0:
        j, k = i, i + len(target)
        while j > 0 and s[j - 1] == "/":
            j -= 1
        if (j == 0 or not PATH_CH.match(s[j - 1])) and (k == len(s) or not PATH_CH.match(s[k])):
            return True
        i = s.find(target, i + 1)
    return False
def forbid_hit(cmd):
    """Claude 산출물 참조 — `.claude/` 경로 또는 fz 고유 산출물 이름(경로 성분 전체 일치 · 입력 가드와 같은 표).
    또는 Claude 폴더 링크 대상(CLAUDE_REALS — 홈 `.claude` · 저장소 `.claude` · `.fz-work` 의 실경로) 아래 경로 · 맨 대상(`ls <대상>` · `find <대상> …`)
       — 대상이 홈 밖이면 home_ref 가, --repo 아래면 허용 판정이 놓친다. 경계는 refers_to 다 — 원문과 셸 단어(역슬래시 · 쪼갠 따옴표를 푼 값)마다
       경로를 시작하고 성분을 끝내는 출현만 센다: 다른 경로 성분 뒤의 같은 글자(`vendor/mirror<대상>/…` · `./…` · `$X<대상>`) · 형제(`<대상>2/…` · `<대상>.bak`)는 적중이 아니다.
       실경로 글자만 본다 — 다른 링크로 가리킨 경로 · `..` 로 돌아 들어오는 꼴은 보지 않는다
    ⛔ 부분 문자열로 보지 않는다 — `code-context-builder.swift` · `ci/test-result.json` · 검색 패턴 'workflow-result' 는 산출물이 아니다.
       범용 이름(payload.json · *-result.json)은 저장소 파일에 흔해 보지 않는다 — 작업 폴더는 --deny 가 OS 수준에서 막는다
    ⛔ 글자를 지워 정규화하지 않는다 — 직렬화 층을 해독하고(원문 + JS 문자열 리터럴) 셸 단어로 나눈 뒤 `/` 성분을 본다.
       글자 제거는 정규식의 `\\.` · 이름의 `,` · `:` 까지 지워 정상 명령을 오염으로 만들었다(역검증 2차 ISSUE-001)
    ⛔ 검색 패턴 인자 · 제외 글롭(-g '!…')은 읽는 경로가 아니다(F-596) — search_patterns 가 rg · grep 명령을 끝까지 읽어 낸 그 자리 낱말만 세 규칙에서 뺀다. 그 리터럴이
       있으면 원문 후보는 리터럴 밖 글자만 본다(원문 안의 같은 패턴이 다시 적중하지 않게). 못 읽은 명령은 예전처럼 원문 부분 일치다.
       ⛔ 금지 경로를 경로 인자로 주거나 실제로 읽으면 그대로 적중이다(`rg -n TODO <repo>/.claude/` · `rg '\\.claude/' ~/.claude/projects` · `cat ~/.claude/…`)
    ⛔ 알려진 한계: search_patterns 가 못 읽는 꼴(-f · 모르는 옵션 · 변수 · cd 뒤 상대 경로 · 허용 밖 경로 인자)의 패턴은 여전히 적중한다.
       면제하지 않는 제외 꼴(--iglob '!…' · grep --exclude · --exclude-dir 값)도 금지 글자가 있으면 적중한다 —
       OS deny(--deny 작업 폴더)가 1차 방어다. 따옴표 없는 `review-report\\.md` 는 셸이 역슬래시를 걷어 실제 인자가 `review-report.md` 다
       · 변수 전개 · 이름 조립(`$'…'` · `${p}`)은 보지 않는다"""
    lits = js_literals(cmd)
    found = [(v, *shell_words_ops(v)) for v, _, _ in lits]
    found = [(v, ws, search_patterns(ws, ops)) for v, ws, ops in found]
    raw = cmd
    if any(p is not None for _, _, p in found):   # 패턴을 가른 리터럴이 있으면 원문 후보는 리터럴 밖만 — 그 리터럴은 아래 자기 후보로 본다
        for _, a, b in reversed(lits):
            raw = raw[:a] + " " + raw[b:]
    raw_ws, raw_ops = shell_words_ops(raw)
    for s, ws, pats in [(raw, raw_ws, search_patterns(raw_ws, raw_ops))] + found:
        if pats is None:
            vs, words = [s] + ws, ws
            if ".claude/" in s:
                return True
        else:                                     # 패턴 자리 낱말을 뺀 나머지(명령 · 옵션 · 옵션 값 · 경로 인자)만 본다
            words = [w for i, w in enumerate(ws) if i not in pats]
            vs = words
            if any(".claude/" in w for w in words):
                return True
        if any(refers_to(v, t) for v in vs for t in CLAUDE_REALS):   # 대상 아래 경로 · 맨 대상 — 원문과 셸 단어
            return True
        if any(FZ_ART.fullmatch(c.strip("[](){},;:'\"`")) for w in words for c in w.split("/")):   # 양 끝만 — JS 배열 · 호출 구두점
            return True
    return False
# 검색 명령 옵션 표(F-596) — 짧은 값 없는 글자 · 짧은 값 받는 글자 · 긴 값 없는 이름 · 긴 값 받는 이름. ⛔ 확실한 것만 적는다 — 표에 없는 옵션이
#   하나라도 있으면 그 명령은 못 읽은 것으로 보고(None) 예전 부분 일치로 돌아간다. -f · --file(패턴 파일 = 읽는 경로)도 표에 없다.
#   rg --files(패턴 없음)는 표 밖에서 search_patterns 가 따로 읽는다
SEARCH_OPTS = {
    "rg": ("nNiSswxvclLFPUauoqHIz0bp", "egtTmABCMjdEr",
           {"hidden", "no-ignore", "no-ignore-vcs", "no-ignore-dot", "no-ignore-parent", "line-number", "no-line-number", "ignore-case",
            "smart-case", "case-sensitive", "word-regexp", "line-regexp", "invert-match", "count", "count-matches", "files-with-matches",
            "files-without-match", "fixed-strings", "pcre2", "multiline", "multiline-dotall", "text", "only-matching", "quiet", "with-filename",
            "no-filename", "null", "follow", "heading", "no-heading", "column", "no-messages", "json", "vimgrep", "trim", "unrestricted",
            "search-zip", "one-file-system", "binary", "no-config", "byte-offset", "pretty", "stats", "crlf", "null-data", "passthru",
            "no-require-git", "glob-case-insensitive"},
           {"regexp", "glob", "iglob", "type", "type-not", "max-count", "after-context", "before-context", "context", "max-columns",
            "threads", "max-depth", "encoding", "replace", "sort", "sortr", "color", "max-filesize"}),
    "grep": ("rRnHhilLcvwxqsEFGPoIZzab", "emABCdD",
             {"recursive", "dereference-recursive", "line-number", "with-filename", "no-filename", "ignore-case", "files-with-matches",
              "files-without-match", "count", "invert-match", "word-regexp", "line-regexp", "quiet", "silent", "no-messages",
              "extended-regexp", "fixed-strings", "basic-regexp", "perl-regexp", "only-matching", "null", "null-data", "text",
              "color", "colour"},
             {"regexp", "max-count", "after-context", "before-context", "context", "include", "exclude", "exclude-dir", "directories",
              "devices", "binary-files", "label"}),
}
SEARCH_OPTS["egrep"] = SEARCH_OPTS["fgrep"] = SEARCH_OPTS["grep"]
# git grep(실 rollout 1,626파일 중 479줄 — rg 다음으로 많다 · 2026-11-26) — `git` 바로 뒤 `grep` 만 읽는다(git 전역 옵션이 끼면 못 읽은 것).
#   위치 인자는 패턴 뒤 리비전 · pathspec 이다 — 리비전(HEAD 등)은 `..` 없는 상대 낱말이라 경로 검사를 그대로 지난다. ag · ack · xargs grep 은 같은
#   기록에서 5줄이라 표에 넣지 않았다(예전 부분 일치 — 닫힌 쪽)
SEARCH_OPTS["git grep"] = ("nNiIvwlLcEFGPhHoqzWpa", "eABCm",
                           {"line-number", "ignore-case", "invert-match", "word-regexp", "files-with-matches", "name-only",
                            "files-without-match", "count", "extended-regexp", "fixed-strings", "basic-regexp", "perl-regexp",
                            "only-matching", "quiet", "null", "cached", "untracked", "no-index", "exclude-standard",
                            "no-exclude-standard", "full-name", "heading", "break", "show-function", "function-context", "column",
                            "all-match", "text", "no-color", "color", "recurse-submodules"},
                           {"regexp", "max-count", "after-context", "before-context", "context", "max-depth", "threads", "color"})
def search_patterns(ws, ops=None):
    """셸 단어 목록 → rg · grep 의 면제 자리 낱말 위치(집합 — 검색 패턴 · 제외 글롭) · 못 읽으면 None(예전 부분 일치로 판정한다 — 닫힌 쪽으로 실패).
    읽는 조건(전부): 조각(`|` · `;` · `&&` · 괄호 · 리다이렉션 낱말 사이) 가운데 rg · grep 명령이 있고 그 옵션이 전부 SEARCH_OPTS 에 있다 ·
    패턴이 있다(-e 값 · 없으면 첫 위치 인자 — rg --files 는 패턴이 없고 위치 인자가 전부 경로다 · -e 와 함께면 못 읽은 것) · 경로 인자가 전부
    허용 저장소 · 격리 폴더 아래 절대 경로이거나 `..` 없는 상대 경로다(cd 가 있으면 상대 경로 · 경로 없음은 못 읽은 것) · 어느 낱말에도 변수 ·
    명령 치환(`$` · 백틱)이 없다. 면제 자리 낱말 = -e · --regexp 값(붙인 꼴은 그 낱말) 또는 첫 위치 인자 · `!` 로 시작하는 -g · --glob 값
    (제외 글롭 — 그 경로를 읽지 않는다 · 11-25 재관측 `rg --files -g '!.claude/**'`). 그 밖 옵션 값은 면제가 아니다(포함 글롭 -g '.claude/*' 는 계속 본다)."""
    if any("$" in w or "`" in w for w in ws):
        return None
    segs, cur = [], []
    for i, w in enumerate(ws):                    # ops = shell_words_ops 의 연산자 자리(따옴표 안 `|` 는 낱말) · 없으면 글자로 본다
        if (i in ops) if ops is not None else (w and all(ch in SH_OPS for ch in w)):
            segs.append(cur); cur = []
        else:
            cur.append(i)
    segs.append(cur)
    heads = []
    for seg in segs:
        j = next((k for k in seg if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*=.*", ws[k])), None)
        heads.append((seg, j))
    has_cd = any(j is not None and os.path.basename(ws[j]) in ("cd", "pushd", "popd") for _, j in heads)
    pats, seen = set(), False
    for seg, j in heads:
        tool = os.path.basename(ws[j]) if j is not None else ""
        start = seg.index(j) + 1 if j is not None else 0
        if tool == "git" and start < len(seg) and ws[seg[start]] == "grep":
            tool, start = "git grep", start + 1
        if tool not in SEARCH_OPTS:
            continue
        seen = True
        short_nv, short_v, long_nv, long_v = SEARCH_OPTS[tool]
        args, eps, pos, k, opts_done = seg[start:], [], [], 0, False
        excl, files = [], False                    # 제외 글롭 값 낱말(-g · --glob 값이 `!` 로 시작 — rg 표에만 있다) · rg --files 모드
        while k < len(args):
            w = ws[args[k]]
            if opts_done or w == "-" or not w.startswith("-"):
                pos.append(args[k]); k += 1
                continue
            if w == "--":
                opts_done, k = True, k + 1
                continue
            if w.startswith("--"):
                name, eq, val = w[2:].partition("=")
                if eq:
                    if name not in long_v:
                        return None
                    if name == "regexp":
                        eps.append(args[k])
                    if name == "glob" and val.startswith("!"):
                        excl.append(args[k])
                    k += 1
                elif tool == "rg" and name == "files":
                    files, k = True, k + 1
                elif name in long_nv:
                    k += 1
                elif name in long_v:
                    if k + 1 >= len(args):
                        return None
                    if name == "regexp":
                        eps.append(args[k + 1])
                    if name == "glob" and ws[args[k + 1]].startswith("!"):
                        excl.append(args[k + 1])
                    k += 2
                else:
                    return None
                continue
            m, took = 1, 1
            while m < len(w):
                c = w[m]
                if c in short_nv:
                    m += 1
                    continue
                if c not in short_v:
                    return None
                if m + 1 < len(w):                 # 붙인 값(-ePAT · -A2) — 그 낱말이 값이다
                    if c == "e":
                        eps.append(args[k])
                    if c == "g" and w[m + 1:].startswith("!"):
                        excl.append(args[k])
                elif k + 1 < len(args):
                    if c == "e":
                        eps.append(args[k + 1])
                    if c == "g" and ws[args[k + 1]].startswith("!"):
                        excl.append(args[k + 1])
                    took = 2
                else:
                    return None
                break
            k += took
        if files:                                  # rg --files — 검색하지 않고 파일 이름만 낸다: 패턴이 없고 위치 인자는 전부 경로다
            if eps:
                return None                        # --files 에 -e 를 붙인 꼴은 읽지 않는다(닫힌 쪽)
        elif not eps:
            if not pos:
                return None
            eps, pos = [pos[0]], pos[1:]
        for i in pos:
            w = ws[i]
            if w.startswith("/"):
                if not under_allowed(w):
                    return None
            elif w.startswith("~") or has_cd or ".." in w.split("/"):
                return None
        if not pos and has_cd:
            return None
        pats.update(eps)
        pats.update(excl)
    return pats if seen else None
FIND_ROOT = re.compile(rf"\bfind\s+{ROOTS}")                      # find 는 첫 인자가 검색 뿌리다
MULTI_HEADS = [re.compile(r"\b(?:rg|fd|ag)\b"), re.compile(r"\bgrep\s+-[a-zA-Z]*[rR][a-zA-Z]*\b"),
               re.compile(r"\bls\s+-[a-zA-Z]*R[a-zA-Z]*\b")]
ROOT_ARG = re.compile(rf"\s{ROOTS}")
def under_allowed(p):
    """허용된 저장소(--repo) · 격리 폴더 하위 — home_ref 와 같은 기준."""
    p = os.path.normpath(p) if p.startswith("/") else p   # `<repo>/../..` 로 허용 범위를 벗어나지 못하게
    return bool((repo and (p == repo or p.startswith(repo + "/"))) or p == iso or p.startswith(iso + "/"))
def recurse_hit(cmd):
    """홈 · 루트 재귀 검색 — 뿌리가 허용된 저장소 · 격리 폴더 하위면 적중이 아니다.
    ⛔ macOS 저장소는 거의 전부 /Users 아래라 예외가 없으면 GPT 가 저장소를 절대 경로로 검색하기만 해도 첫 패스가 버려진다(S27 실측).
    ⛔ 조각(| ; & 줄바꿈 사이) 안의 뿌리 인자를 **전부** 본다 — 탐욕 접두는 마지막 뿌리만 잡아 `rg x <repo> ~` 를 놓친다."""
    if any(not under_allowed(m.group(1)) for m in FIND_ROOT.finditer(cmd)):
        return True
    for h in MULTI_HEADS:
        for m in h.finditer(cmd):
            seg = re.split(r"[|;&\n]", cmd[m.end():], maxsplit=1)[0]
            seg = re.sub(r"'[^']*\s[^']*'|\"[^\"]*\s[^\"]*\"", " ", seg)   # 공백 든 따옴표 구간은 검색 패턴이다('width / 2') — 뿌리로 읽지 않는다
            if any(not under_allowed(t.group(1)) for t in ROOT_ARG.finditer(seg)):
                return True
    return False
PROG_FLAGS = ("-c", "-e")
PROG_HEADS = re.compile(r"python[0-9.]*|sh|bash|zsh|dash|node|perl|ruby")   # 명령 이름(경로의 끝 마디) — 이 명령의 -c · -e 뒤 단어만 프로그램이다
def prog_words(w):
    """인터프리터의 프로그램 인자(python3 -c '…' · sh -c '…' · node -e '…')를 다시 낱말로 푼다 — 풀지 못하면(안 닫힌 따옴표) None.
    프로그램 텍스트는 셸 단어 하나라, 그 안의 문자열 리터럴 경로 뒤에 닫는 따옴표 · 괄호 · 다음 줄의 코드가 이어진다(F-617)."""
    try:
        lx = shlex.shlex(w, posix=True, punctuation_chars=True)
        lx.whitespace_split, lx.commenters = True, ""
        return list(lx)
    except ValueError:
        return None
def home_ref(cmd):
    """격리 밖 홈 경로 — 직렬화 층을 해독(JS 문자열 리터럴 · forbid_hit 와 같다)하고 셸 단어로 푼 뒤 단어 안의 홈 경로를 본다(F-442).
    ⛔ 원문에 정규식을 걸지 않는다 — 직렬화된 `\\"` 의 역슬래시가 경로 끝에 붙어 허용 저장소(`<repo>\\`)를 밖으로 읽었다.
       역슬래시에서 끊어도 안 된다 — 셸 이스케이프 공백(`<repo>\\ copy/…`)이 형제 폴더를 저장소 안으로 읽는다.
    리터럴이 없으면(원문이 셸 명령) 원문을 셸 단어로 푼다. 허용 판정은 under_allowed 다(정규화 — `<repo>/../..` 탈출을 잡는다).
    단어의 홈 경로는 그 자리부터 단어 끝까지를 경로로 본다. 프로그램 인자(명령 이름이 PROG_HEADS 이고 PROG_FLAGS 바로 뒤인 단어)만
    prog_words 로 다시 풀어 낱말마다 본다(F-617) — 허용 저장소 경로를 프로그램 문자열에 적은 정상 호출이 뒤따르는 코드 때문에 격리 밖으로
    읽혔다. 명령 이름은 조각(구두점 낱말 `|` · `;` · `&&` 사이)의 첫 낱말이다.
    ⛔ 프로그램 인자가 아닌 단어는 다시 풀지 않는다 — 이스케이프 공백으로 한 단어가 된 형제 폴더 경로가 둘로 쪼개져 저장소 안으로 읽힌다.
       `grep -c` · `tar -c` 처럼 다른 명령의 같은 글자 플래그 뒤 단어도 프로그램이 아니다(경로일 수 있다).
       다시 푼 낱말도 같은 판정이다(프로그램 안의 격리 밖 경로 · `..` 탈출은 그대로 적중). 못 풀면 단어 전체를 본다(보수적)."""
    for s in js_strings(cmd) or [cmd]:
        head, prev = None, ""
        for w in shell_words(s):
            if w and all(ch in "();<>|&" for ch in w):
                head, prev = None, ""
                continue
            if head is None:
                head = os.path.basename(w)
            parts = prog_words(w) if prev in PROG_FLAGS and PROG_HEADS.fullmatch(head) else None
            prev = w
            for part in ([w] if parts is None else parts):
                i = part.find(home)
                while i >= 0:
                    if not under_allowed(part[i:]):
                        return os.path.normpath(part[i:])
                    i = part.find(home, i + 1)
    return None
tcs, spawn, calls, hits, roles, child_results, input_refs = 0, 0, 0, [], [], 0, 0
# 입력 참조 관측치(F-595) — 격리 입력 폴더(<iso>/input)를 가리킨 명령 수. 원문 · JS 문자열 리터럴에서 그 경로를 refers_to 로 찾고, CLI 의 작업 폴더가
#   입력 폴더일 때(review · --repo 없는 plan)는 입력 폴더에 실제로 있는 상대 경로 낱말(`cat diff.patch`)도 센다 — 명령 이름 자리(조각의 첫 낱말)는 빼고
#   (`head -1 …` 의 head 는 입력 head/ 가 아니다)
#   ⛔ 관측치다 — 전체 열람 증명으로 쓰지 않는다(변수 · 다른 cd · 글롭으로 읽은 것은 세지 못한다). rollout 이 없으면(추적 불가) "unknown" 이다
CWD_IS_INPUT = not repo   # --repo 면 cwd 는 저장소 사본이다(입력은 io/input)
def input_ref(cmd):
    for s in [cmd] + js_strings(cmd):
        if refers_to(s, INPUT_DIR):
            return True
        if not CWD_IS_INPUT:
            continue
        first = True
        for w in shell_words(s):
            if w and all(ch in "();<>|&" for ch in w):
                first = True
                continue
            if first:
                first = False
                continue
            if w and not w.startswith(("/", "~", "-")) and ".." not in w.split("/") and os.path.exists(os.path.join(INPUT_DIR, w)):
                return True
    return False
iso_ok = bool(rolls)
child_rolls = set()
for f in rolls:
    try:
        first = json.loads(open(f, encoding="utf-8", errors="replace").readline())
        if ((first.get("payload") or {}) if isinstance(first, dict) else {}).get("parent_thread_id"):
            child_rolls.add(f)
    except (ValueError, OSError, AttributeError):
        pass
for f in rolls:
    for line in open(f, encoding="utf-8", errors="replace"):
        try:
            r = json.loads(line)
        except ValueError:
            continue
        if not isinstance(r, dict):
            continue
        p = r.get("payload") or {}
        if not isinstance(p, dict):
            continue   # 모르는 모양은 건너뛴다 — 감사 블록이 예외로 죽지 않게(죽어도 감사는 running 으로 남아 거부된다)
        if r.get("type") == "turn_context":
            tcs += 1
            if gpt_iso.context_verdict(p.get("permission_profile"), p.get("sandbox_policy")) is not None:
                iso_ok = False   # 허용 목록 꼴이 아니다(restricted 아님 · 루트 read · read-only 확장 · 망 열림)
        t = p.get("type")
        if r.get("type") == "response_item" and t == "agent_message" and p.get("recipient") == "/root" and p.get("author") != "/root" \
                and f not in child_rolls:
            child_results += 1   # 자식이 부모에게 낸 결과 — 부모 rollout 에서만 센다(자식 rollout 의 사본을 두 번 세지 않는다)
        if t == "function_call" and p.get("name") == "spawn_agent":
            spawn += 1
            try:
                roles.append(json.loads(p.get("arguments") or "{}").get("agent_type"))
            except (ValueError, AttributeError):
                roles.append(None)
        cmd = None
        if t == "custom_tool_call":
            cmd = p.get("input")
        elif t == "function_call" and p.get("name") in ("exec_command", "shell", "local_shell"):
            cmd = p.get("arguments")
        elif t == "local_shell_call":
            cmd = json.dumps(p.get("action"))
        if not isinstance(cmd, str):
            continue
        calls += 1
        input_refs += input_ref(cmd)
        why = ("금지 산출물 참조" if forbid_hit(cmd) else
               "홈 · 루트 재귀 검색" if recurse_hit(cmd) else
               ("격리 밖 홈 경로 " + home_ref(cmd)) if home_ref(cmd) else None)
        if why:
            hits.append({"rollout": os.path.basename(f), "rule": why, "cmd": cmd[:300]})
if tcs == 0:
    iso_ok = False
audit = {"mode": mode, "rollouts": len(rolls), "turnContexts": tcs, "isolationApplied": iso_ok, "spawnAgent": spawn, "spawnedRoles": roles,
         "toolCalls": calls, "inputRefs": input_refs if rolls else "unknown", "hits": hits, "wrapperExit": rc, "timedOut": timed_out, "inputs": inputs, "head": head,
         "frame": frame, "frameSha256": frame_sha, "promptSha256": prompt_sha, "sentSha256": sent_sha, "childResults": child_results,
         # resume 입력(fz-plan Phase 2 resume 교차) — 격리 홈 · 상태는 --keep-iso 일 때만 남는다. sessionFile 은 판정(exit) 뒤에 적는다(아래)
         "iso": iso if keep else None, "isoState": os.environ["FZ_ISO_STATE"] if keep else None}
code, note = 0, "ok"
if hits or (not iso_ok and not timed_out and rc == 0):
    code, note = 15, ("rollout 감사 적중" if hits else "격리 미적용 — rollout turn 문맥이 허용 목록 꼴이 아니다(또는 rollout 이 없다)")
    open(stem + ".contaminated", "w", encoding="utf-8").write(json.dumps({"reason": note, "hits": hits}, ensure_ascii=False, indent=1))
elif timed_out:
    code, note = 16, "시간 초과 — 프로세스 그룹째 종료"
elif rc == 18:
    # 래퍼가 GPT 를 부르지 않았다(GPT-OFF) — 사전 게이트 뒤에 선택이 off 로 바뀐 경우 등. 측정 실패로 적지 않는다(GPT 미사용)
    why = None
    try:
        with open(stem + ".wrapper.log", encoding="utf-8", errors="replace") as fh:
            why = next((ln[len("GPT-OFF: "):].split(" — ")[0].strip() for ln in fh if ln.startswith("GPT-OFF: ")), None)
    except OSError:
        pass
    audit["gptOff"] = why or "래퍼"
    code, note = 18, f"GPT 미사용 — {audit['gptOff']} · 래퍼가 GPT 를 부르지 않았다(결과 · 오염 · 측정 실패 아님 — 병합은 --gpt-unavailable)"
elif rc != 0:
    code, note = rc, f"래퍼 exit {rc} — 측정 실패(결과 아님)"
else:
    try:
        doc = json.load(open(out, encoding="utf-8"))
    except (OSError, ValueError) as e:
        doc, code, note = None, 13, f"출력 읽기 실패: {e}"
    if doc is not None and mode == "plan" and doc.get("status") == "rejected":
        code, note = 17, f"planner 거부 — {doc.get('reason')}"
    if doc is not None and mode == "review":
        want = json.load(open(schema_p, encoding="utf-8"))["properties"]["axis_coverage"]["items"]["properties"]["axis"]["enum"]
        got = [a.get("axis") for a in doc.get("axis_coverage", [])]
        if sorted(got) != sorted(want):
            code, note = 14, f"6축 후검사 실패 — axis_coverage 축 집합 {got} ≠ {want}(중복 · 결손)"
    if doc is not None:
        md = [f"# GPT 독립 첫 패스 — {mode}", ""]
        if mode == "plan":
            md += [f"- status: `{doc.get('status')}`" + (f" · reason: {doc.get('reason')}" if doc.get('reason') else ""), f"- approach: {doc.get('approach')}", "",
                   "| 파일 | 동작 | 이유 |", "|---|---|---|"]
            md += [f"| {s.get('file') or ', '.join(s.get('files') or [])} | {s.get('action')} | {s.get('why')} |" for s in doc.get("steps", [])]
            md += ["", "## 위험"] + [f"- {x.get('risk')} → {x.get('mitigation')}" for x in doc.get("riskMatrix", [])]
            md += ["", "## 비교할 결정"] + [f"- {x}" for x in doc.get("divergencePoints", [])]
        else:
            md += [f"- verdict: `{doc.get('verdict')}`", f"- {doc.get('summary')}", "", "## 결함"]
            md += [f"- **{i.get('severity')}** `{i.get('file')}:{i.get('line_range')}` — {i.get('title')}" for i in doc.get("issues", [])] or ["- 없음"]
            md += ["", "## 솜씨(6축)"]
            md += [f"- `{c.get('craftAxis')}` [{c.get('ruleSource')}] `{c.get('file')}:{c.get('line_range')}` — {c.get('title')}" for c in doc.get("craft", [])] or ["- 없음"]
            md += ["", "| 축 | 상태 | 비고 |", "|---|---|---|"] + [f"| {a.get('axis')} | {a.get('status')} | {a.get('note')} |" for a in doc.get("axis_coverage", [])]
        open(stem + ".md", "w", encoding="utf-8").write("\n".join(md) + "\n")
# ⛔ 래퍼는 자기 게이트(exit · 파일 · 스키마) 통과 직후 세션 파일을 쓴다 — 그 뒤 여기서 걸린 run(오염 15 · 6축 14 · planner 거부 17)의
#    세션은 resume 교차가 잇지 못하게 지운다. 감사 sessionFile 은 exit 0 일 때만 남는다
sess = out + ".session"
if code != 0 and os.path.isfile(sess):
    os.remove(sess)
audit.update({"exit": code, "note": note, "sessionFile": sess if os.path.isfile(sess) else None})
json.dump(audit, open(stem + ".audit.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print(f"INDEPENDENT {'OK' if code == 0 else 'OFF(18)' if code == 18 else 'FAIL(' + str(code) + ')'} mode={mode} rollouts={len(rolls)} spawn={spawn} calls={calls} hits={len(hits)} isolation={iso_ok} — {note}")
sys.exit(code)
PY
ARC=$?
# ⛔ 감사 블록이 예외로 죽으면(파이썬 exit 1) 감사는 'running' 그대로다 — 결과가 아니므로 사전조건 실패로 끝낸다(10~17 밖의 코드는 Lead 규칙이 못 본다)
if [ "$ARC" -ne 0 ] && grep -q '"exit": null' "$AUDIT" 2>/dev/null; then
  die 11 "감사 블록 실패(exit $ARC) — 결과가 아니다(병합 · 차이표가 거부한다)"
fi
exit "$ARC"
