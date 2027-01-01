#!/bin/bash
# gpt-cli: none — 사본 저장소의 scripts/health-check.sh 는 exit 0 스텁이다(실제 health-check · GPT CLI 에 닿지 않는다)
# diff-parse: not-a-diff — 이 러너는 diff 를 읽지 않는다. 출하 게이트 사본을 돌려 종료 코드와 출력 줄(고정 글자)만 본다
# modes: default caller=health
# @slow: 셀마다 저장소와 태그를 만들어 출하 게이트를 처음부터 끝까지 돌린다
# 출하 게이트 --release 회귀 — 누수 축(커밋마다 신원 · 메시지 · 추가 줄 · 태그의 tagger · 주석 · 태그 없는 첫 출하)과 판정 불가
#   전파를 실제 진입점으로 돌려 종료 코드와 실패한 축의 줄을 단언한다.
#
# ⛔ 진입점은 자기 파일의 부모 폴더를 루트로 삼는다(저장소 인자가 없다). 그래서 --tree 의 출하 게이트 · 누수 규칙 정본 · 노트 표
#    검사기와 그것이 import 하는 형제 모듈을 임시 저장소의 scripts/ 에 복사하고 그 사본을 돌린다. ④ health-check 는 exit 0
#    스텁으로 대신한다 — 사본에서 실제 health-check 를 돌면 이 러너가 다시 불린다. 진입점이 복사 목록 밖의 형제 스크립트를
#    부르거나 사본이 그런 모듈을 import 하면 준비 실패(UNRUN)다 — 사본에 없으면 모든 셀이 누수와 무관한 축으로 실패한다.
# ⛔ 임시 저장소는 누수 밖 축(버전 3곳 · CHANGELOG 최상단 절과 finding 표 · README · 노트 · 가이드 2개 · 실험 등록 표 ·
#    실행 비트)이 통과할 파일을 갖춘다 — 빠지면 다른 축의 불일치로도 exit 1 이 나 누수 셀이 판별력을 잃는다. 깨끗한 대조 셀이
#    먼저 0 에 닿고, 음성 셀은 대조 저장소에서 한 가지만 바꾼다. exit 1 · 2 셀은 실패한 축의 줄 글자도 단언한다(종료 코드만
#    보면 다른 축의 실패로도 통과한다).
# ⛔ 음성 토큰(회사 꼴 메일 · 키 꼴 · 홈 경로 · 대역 밖 자리표시자 번호)은 쪼개 적고 실행할 때 잇는다 — 이 파일이 누수 규칙 ·
#    커밋 훅에 걸리지 않게. 비공개 규칙 파일(합성 회사 이름 한 줄)은 저장소 밖에 둔다 — 안에 두면 전문 검사가 규칙 줄 자체를 잡는다.
# ⛔ git 은 격리한다 — 전역 · 시스템 설정과 기본 무시 · 속성 파일을 끊고(진입점이 부르는 git 도) 훅 · 서명을 끄고 신원은 합성
#    noreply 다. 커밋 · 태그는 mktemp 임시 저장소에만 만든다. 진입점의 임시 로그도 그 안에 실행마다 따로 둔다(병렬 러너 · 셀끼리
#    겹치지 않는다).
# 셀(기대 exit):
#   1·2 rel-cross-hit-exit1(원천에만 있는 낱말을 더한 커밋 — 낱말은 출력하지 않는다) · rel-cross-no-corpus-exit2(원천 목록 설정 없음 — 건너뛰지 않는다)
#   0   rel-clean(기준 주석 태그) · rel-no-tag-clean-exit0(v* 태그 없는 첫 출하) · rel-lightweight-tag-clean-exit0
#   0→1 rel-rules-empty-builtin-only — 빈 규칙 파일은 내장 규칙만(이름에만 비공개 이름이 든 noreply 신원 통과) · 규칙 파일이면 적중 ·
#       env 에 비공개 규칙 파일이 있어도 명시한 --rules(빈 파일)가 앞선다
#   0→1 rel-new-hook-nonexec-exit1 — 기준 태그 뒤에 새로 생긴 훅: 0755 면 통과 · 0644 면 모드 축 불일치
#   1   rel-corp-author-exit1 · rel-commit-message-exit1 · rel-tagger-corp-exit1 · rel-tag-annotation-exit1 ·
#       rel-intermediate-commit-exit1(중간 커밋이 더하고 다음 커밋이 지운 줄 — 범위 두 끝 비교는 깨끗하다) ·
#       rel-merge-commit-first-parent-exit1(기준 태그 쪽 옆 가지를 들인 병합 — 첫 부모와의 차이) ·
#       rel-head-tagged-uses-prior(HEAD 의 태그를 빼고 직전 태그 뒤를 본다) · rel-no-tag-modebit-exit1(0644 셔뱅 파일) ·
#       rel-no-finding-table-exit1(최상단 절에 finding 표도 '닫은 finding 없음' 표지도 없다 — 출하는 표 필수 모드로 부른다) ·
#       rel-changelog-internal-id-exit1(최상단 절의 finding 표에 내부 추적 번호 — 공개 CHANGELOG 에 적지 않는다)
#   2   rel-mixed-violation-and-unrun-exit2(위반 + 판정 불가) · rel-binary-or-utf16-added-exit2(바이너리 · UTF-16 · 커밋한 latin-1) ·
#       rel-untracked-undecodable-exit2 · rel-describe-fail-exit2(닿지 않는 v* 태그만) · rel-release-no-rules-arg-exit2 ·
#       rel-rules-file-missing-exit2 · rel-unknown-arg-exit2 ·
#       rel-unreachable-old-tag-exit2(HEAD 에서 닿지 않는 커밋을 가리키는 로컬 태그 — 그 커밋은 어느 축도 보지 않았다) ·
#       rel-head-moved-exit2(④ 스텁이 검사 중 커밋한다 — 끝의 HEAD 가 시작과 다르다) ·
#       rel-tree-changed-exit2(④ 스텁이 검사 중 출하 노트를 고친다 · 커밋 안 함 — 끝에서 커밋 축을 다시 대조한다 · 출하 축이 ④ 앞이라서) ·
#       rel-preflight-unrun-exit2(④-0′ 출하 선검사가 exit 2 — 검사기 부재 · ④ 스텁을 돌지 않는다 · F-966)
#   1   rel-release-note-untracked-exit1(그 판의 노트가 인덱스에 없다 — 커밋 축) · rel-health-check-fail-exit1(④ 스텁이 exit 1) ·
#       rel-ceiling-fail-fast-exit1(④-0 제약 부하 상한 초과 — ④ 스텁을 돌지 않는다 · F-853) ·
#       rel-preflight-fail-fast-exit1(④-0′ 출하 선검사 실패 — 긴 health-check 를 돌지 않는다 · F-966) ·
#       rel-cross-hit-exit1 · rel-describe-fail-exit2 는 출하 축(커밋 · 누수 · findings)이 ④ 보다 먼저 돌고 실패면 ④ 스텁을 돌지 않는다(F-1120)
#   0   gate-selftest-hostile-global-config-exit0(서명을 강제하는 전역 git 설정 아래의 출하 게이트 self-test) ·
#       host-config-params-ignored(부모 git 의 -c 설정을 물려받은 자식 실행 — 자식은 앞의 두 셀만 돈다) ·
#       rel-preflight-pass-enters-full(④-0′ 선검사 통과 — 소요를 찍고 ④ 로 들어간다 · F-966)
#   1·2·1·0 rel-preflight-full-run-count(F-966 · F-980 — ④ 스텁의 전체 실행이 남긴 호출 표지 수: 선검사 exit 1 · exit 2 · 상한 실패면 0회 ·
#       통과면 1회 — 출력 줄이 아니라 실제 호출을 센다)
#   0·1 post-steps(F-955 — 통과 실행은 판 번호를 채운 출하 뒤 단계를 순서대로 · 실패 실행은 목록 없음 · 앞 셀 출력을 다시 읽는다)
#   0   post-steps-union-set(F-967 — 9단계 = 판이 바뀐 플러그인 ∪ 설치본이 뒤처진 하위 플러그인 · 같은 판 · 높은 판 · 미설치 제외 · 중복 없이 ·
#       FZ_INSTALLED_PLUGINS 가 CLAUDE_CONFIG_DIR 기록을 이긴다) · post-steps-lookup-error(깨진 기록 · 일부 판정 불가 — 아는 이름 +
#       '손으로 고른다' 줄) · post-steps-checked-ref(기준 태그의 조상에 더 높은 로컬 태그 — 9 · 10단계가 검사한 커밋을 읽는다)
#       · post-steps-ref-is-checked-sha(9단계가 설치본 조회기에 넘긴 --ref 를 python3 스텁으로 기록해 검사한 SHA 와 글자 그대로 대조 —
#       기준 태그 · HEAD 를 넘기면 FAIL · F-980)
#   설치 기록은 빈 합성 기록(FZ_INSTALLED_PLUGINS) · health 통과 기록(FZ_RUN_STATE)은 WORK 안이다 — 이 머신의 실제 상태를 읽지 않는다
# 출력: 셀마다 `PASS <셀>` 또는 `FAIL <셀> — 사유` + 그 셀이 돌린 진입점 출력과 진입점이 남긴 실패 로그(③-b · ④)의 끝 20줄씩
#   (들여씀). 전건 통과면 `RELEASE_RANGE_OK …`
# exit: 0 전건 통과 · 1 단언 실패 · 2 준비 실패(`UNRUN:` — 인자 · 도구 · 대상 부재 · 사본에 빠진 형제 스크립트 · 임시 저장소)
# usage: run.sh [--tree <플러그인 트리>]   (기본: 이 러너가 든 트리 — health-check 는 인자 없이 부른다)
set -u
TREE="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../../.." 2>/dev/null && pwd)"
while [ $# -gt 0 ]; do
  case "$1" in
    --tree) [ $# -ge 2 ] || { echo "UNRUN: --tree 에 경로가 없다"; exit 2; }
            TREE="$(cd "$2" 2>/dev/null && pwd)" || { echo "UNRUN: --tree 경로가 없다: $2"; exit 2; }; shift 2 ;;
    *) echo "UNRUN: 알 수 없는 인자: $1 (사용: run.sh [--tree <플러그인 트리>])"; exit 2 ;;
  esac
done
[ -n "$TREE" ] || { echo "UNRUN: 플러그인 트리를 정하지 못했다"; exit 2; }
for c in git python3; do command -v "$c" >/dev/null 2>&1 || { echo "UNRUN: $c 부재 — 픽스처를 만들 수 없다"; exit 2; }; done
# 사본으로 돌릴 것 — 출하 게이트 · 누수 규칙 정본 · ③-b 노트 표 검사기와 그것이 import 하는 형제 모듈
SRCS="check_release_sync.sh leak_rules.py check_release_notes.py md_section.py health_select.py check_health_wiring.py check_loaded_version.py"
# ④-0 빠른 대조(F-853)의 제약 부하 측정기 — 옛 트리(--tree)엔 그 단계가 없어도 파일은 있다. 필요한지는 아래 의존 대조가 가른다
[ -f "$TREE/scripts/measure_constraint_load.py" ] && SRCS="$SRCS measure_constraint_load.py"
# 형제 모듈은 있으면 복사한다 — 공용 판독기가 생기기 전 옛 트리(--tree)엔 없다. 필요한지는 아래 의존 대조가 가른다
for s in command_reads.py fz_readers.py fz_readers_selftest.py fz_wf_metrics.py fz_wf_metrics_selftest.py fz_wf_view.py gate_check.py lang_packs.py operating_docs.py shell_tokens.py tree_key.py; do [ -f "$TREE/scripts/$s" ] && SRCS="$SRCS $s"; done
for s in $SRCS; do [ -f "$TREE/scripts/$s" ] || { echo "UNRUN: 대상 부재 — scripts/$s"; exit 2; }; done
# SRCS 가 진입점의 실제 의존과 맞는가 — 진입점 코드 줄이 부르는 `scripts/<이름>.py|sh` 와 사본 모듈이 import 하는 형제 모듈이
#    SRCS(+ ④ 스텁) 밖이면 준비 실패다. 진입점이 새 도우미를 부르게 되면 여기서 멈춘다(SRCS 에 더한다). 실제 health-check 는
#    스텁으로 바뀌므로 스캔하지 않는다
PYTHONIOENCODING=utf-8 python3 -c 'import os, re, sys
d, srcs = sys.argv[1], sys.argv[2].split()
have, need = set(srcs) | {sys.argv[3]}, set()
for s in srcs:
    with open(os.path.join(d, s), encoding="utf-8", errors="surrogateescape") as f:
        for ln in f:
            if s.endswith(".sh") and not ln.lstrip().startswith(("#", "echo ", "printf ")):   # 출력하는 글자는 호출이 아니다(F-955 출하 뒤 단계)
                need.update(re.findall(r"scripts/([\w.-]+\.(?:py|sh))\b", ln))
            m = re.match(r"\s*(?:from\s+(\w+)\s+import\b|import\s+([\w ,]+))", ln)
            for mod in ([m.group(1)] if m and m.group(1) else re.findall(r"\w+", m.group(2)) if m else []):
                if os.path.isfile(os.path.join(d, mod + ".py")):
                    need.add(mod + ".py")
miss = sorted(need - have)
if miss:
    print("UNRUN: 진입점 사본에 빠진 형제 스크립트 — " + " ".join(miss) + " (SRCS 에 더한다)")
    sys.exit(2)' "$TREE/scripts" "$SRCS" health-check.sh \
  || { rc=$?; [ "$rc" = 2 ] || echo "UNRUN: 진입점의 형제 스크립트 의존을 확인하지 못했다(python3 exit $rc)"; exit 2; }

# 바깥 git 환경(훅이 건 GIT_DIR · GIT_INDEX_FILE 등)이 임시 저장소의 git 을 바깥 저장소로 돌리지 않게 끊는다. 비공개 규칙은 --rules 로만 준다
unset GIT_DIR GIT_WORK_TREE GIT_INDEX_FILE GIT_OBJECT_DIRECTORY GIT_ALTERNATE_OBJECT_DIRECTORIES GIT_COMMON_DIR GIT_NAMESPACE GIT_PREFIX FZ_NEUTRALIZE_RULES
# 부모 git 이 `-c` 로 넘긴 설정도 끊는다 — 남으면 셀 저장소의 로컬 설정(core.fileMode)을 덮어 실행 비트 축이 갈린다
unset GIT_CONFIG_PARAMETERS GIT_CONFIG_COUNT
WORK="$(mktemp -d "${TMPDIR:-/tmp}/fz-relrange.XXXXXX")" && [ -n "$WORK" ] && [ -d "$WORK" ] \
  || { echo "UNRUN: 임시 폴더를 만들지 못했다"; exit 2; }
trap 'rm -rf "$WORK"' EXIT
mkdir -p "$WORK/out" "$WORK/tmp" "$WORK/xdg" || { echo "UNRUN: 임시 폴더 준비 실패"; exit 2; }
# 이 러너의 git 과 진입점이 부르는 git 모두 전역 · 시스템 설정과 기본 무시 · 속성 파일(XDG)을 읽지 않는다 — 색 · 외부 diff · 무시 규칙이
#    판정을 바꾸지 않게. 바이트코드를 쓰지 않는다(임시 저장소에 생긴 파일은 누수 축이 미추적 파일로 읽는다). 임시 파일도 WORK 안이다
#    (진입점의 임시 로그는 실행마다 WORK/tmp/<출력 이름> — gate)
export GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_NOSYSTEM=1 GIT_TERMINAL_PROMPT=0 GIT_CEILING_DIRECTORIES="$WORK" \
  XDG_CONFIG_HOME="$WORK/xdg" PYTHONDONTWRITEBYTECODE=1 PYTHONIOENCODING=utf-8 TMPDIR="$WORK/tmp"
# 출하 뒤 9단계의 설치본 조회(F-967)와 ④ 의 health 통과 기록은 이 머신의 상태다 — 빈 합성 설치 기록과 WORK 안 상태 폴더로 끊는다
export FZ_INSTALLED_PLUGINS="$WORK/inst-empty.json" FZ_RUN_STATE="$WORK/runstate"
printf '{"version": 2, "plugins": {}}\n' > "$FZ_INSTALLED_PLUGINS" || { echo "UNRUN: 합성 설치 기록을 만들지 못했다"; exit 2; }

# 합성 신원 — 신원 축의 허용 꼴(noreply)이다. 셀의 적중은 주입한 것에서만 나온다
SID="0+fz-relrange@users.noreply.github.com"
# 음성 토큰 — 쪼개 적고 실행할 때 잇는다. 비공개 규칙은 합성 회사 이름 하나다(빈 규칙 파일 = 내장 규칙만)
CORPN="qzrel""corp"; CORPM="dev@${CORPN}.test"; HOMEP="/Us""ers/alice"; KEYP="AB""C-4821"; OOBP="TK""T-4821"
RULES_CORP="$WORK/rules-corp.txt" RULES_EMPTY="$WORK/rules-empty.txt"
# ⑩ 교차 축의 합성 원천 — 저장소 밖 폴더에 낙타 꼴 낱말 하나(쪼개 적는다)
XWORD="Qzrel""Secret""Panel""View"; XLIST="$WORK/corpus.txt"
{ mkdir -p "$WORK/corpus" && printf '%s\n' "원천 $XWORD" > "$WORK/corpus/n.md" && printf '%s\n' "$WORK/corpus" > "$XLIST"; } \
  || { echo "UNRUN: 원천 목록을 만들지 못했다"; exit 2; }
{ printf '%s\n' '# 합성 비공개 규칙(시험용) — 한 줄 한 정규식' "(?i)$CORPN" > "$RULES_CORP" && : > "$RULES_EMPTY"; } \
  || { echo "UNRUN: 규칙 파일을 만들지 못했다"; exit 2; }

npass=0 nfail=0 WHY="" SHOW="" LOGD="" RUNL="" GATE_NR="" GRC="" OUT="" R="" C1="" HEADC="" GX_ANAME="" GX_AMAIL="" GX_CMAIL=""
die() { echo "UNRUN: 픽스처 준비 실패 — $* (⛔ 통과 아님)"; exit 2; }
# 격리 git — 훅 · 서명을 끈다. 신원은 GX_ANAME · GX_AMAIL · GX_CMAIL(빈 값 = 합성 noreply). 주석 태그의 tagger 는 committer 값이다
gx() {
  GIT_AUTHOR_NAME="${GX_ANAME:-fz-relrange}" GIT_AUTHOR_EMAIL="${GX_AMAIL:-$SID}" \
    GIT_COMMITTER_NAME=fz-relrange GIT_COMMITTER_EMAIL="${GX_CMAIL:-$SID}" \
    git -c core.hooksPath=/dev/null -c commit.gpgsign=false -c tag.gpgsign=false "$@"
}
# 실패면 준비 실패(exit 2). ⛔ $( ) 안에서 부르지 않는다 — exit 가 서브셸에 갇힌다
gi() { gx "$@" >/dev/null 2>&1 || die "git $*"; }
put() {   # $1=저장소 안 경로 · 나머지=줄 — 폴더를 만들고 줄마다 개행으로 쓴다
  local rel="$1" p="$R/$1"; shift
  mkdir -p "$(dirname "$p")" && printf '%s\n' "$@" > "$p" || die "쓰기 $rel"
}
raw() {   # $1=저장소 안 경로 · $2=utf16|latin1|binary — UTF-8 로 읽지 못하는 파일(UTF-16 은 BOM 없이 — 글자 사이에 NUL 이 낀다)
  python3 -c 'import sys
data = {"utf16": "plain text\n".encode("utf-16-le"), "latin1": "café\n".encode("latin-1"), "binary": bytes(range(256))}[sys.argv[2]]
open(sys.argv[1], "wb").write(data)' "$R/$1" "$2" || die "쓰기 $1"
}
cl_section() {   # $1=판 · $2=날짜 — CHANGELOG 절 하나(제목 + '닫은 finding 없음.' 표지 — 공개 CHANGELOG 에 내부 추적 번호를 적지 않는다)
  printf '### v%s (%s) — 출하\n\n닫은 finding 없음.\n\n' "$1" "$2"
}
version_files() {   # $1=1.0.0|1.1.0 — 버전 3곳 · CHANGELOG(최상단 절 = 그 판) · 그 판의 노트(없음 표지)
  local v="$1"
  put .claude-plugin/plugin.json "{\"name\": \"relfix\", \"version\": \"$v\"}"
  put .claude-plugin/marketplace.json "{\"name\": \"relfix\", \"plugins\": [{\"name\": \"relfix\", \"source\": \"./\", \"version\": \"$v\"}]}"
  put "docs/releases/v$v.md" "# v$v — 출하 노트" '' "닫은 finding 없음." '' '| 항목 | 종류 | 무엇 | 유지 지표 | 재검토일 |' '|---|---|---|---|---|'    # 공개 노트에는 내부 추적 번호를 적지 않는다(F-759 규약 — Closes 는 관리자 메모)
  { printf '# Changelog\n\n'
    [ "$v" = 1.0.0 ] || cl_section 1.1.0 2026-01-02
    cl_section 1.0.0 2026-01-01; } > "$R/CHANGELOG.md" || die "쓰기 CHANGELOG.md"
}
base_repo() {   # $1=셀 — 전역 R 에 v1.0.0 산출물 전부를 커밋한 저장소(전역 C1 · 태그 없음)
  local s
  R="$WORK/$1"
  gi -c init.defaultBranch=main init -q "$R"
  [ -d "$R/.git" ] || die "$1 저장소가 만들어지지 않았다"
  gi -C "$R" config core.fileMode true
  gi -C "$R" config fz.neutralizeRules "$RULES_CORP"   # ⑨ 훅 규칙 축(F-784) — 출하 저장소는 커밋 · push 훅이 비공개 규칙을 본다
  gi -C "$R" config fz.maintainer true
  gi -C "$R" config fz.privateCorpus "$XLIST"   # ⑩ 교차 축(F-951②)
  mkdir -p "$R/scripts" || die "mkdir $1/scripts"
  # 셔뱅 파일은 실행 비트를 준다 — 태그 없는 저장소의 모드 축이 추적 셔뱅 파일의 실행 비트(인덱스 · 작업 트리)를 절대 기준으로 본다
  for s in $SRCS; do cp "$TREE/scripts/$s" "$R/scripts/$s" && chmod 755 "$R/scripts/$s" || die "사본 scripts/$s"; done
  put scripts/health-check.sh '#!/bin/bash' '# 출하 게이트 ④ 의 시험용 스텁 — 실제 health-check 를 돌리지 않는다' 'exit 0'
  chmod 755 "$R/scripts/health-check.sh" || die "chmod scripts/health-check.sh"
  put .gitignore '__pycache__/' '*.pyc'
  put README.md '# relfix' '' '출하 게이트 회귀 픽스처다.'
  put guides/skill-authoring.md '# 스킬 작성'
  put guides/model-guide.md '# 모델 가이드'
  put experiment-log.md '# 실험 로그' '' '## 등록 실험' '' '| 실험 | 절 | 상태 | 결정 기한 | 닫은 날 | 사유 |' '|---|---|---|---|---|---|' \
    '| EXP-1 | §5.9 | 중단 | - | 2026-01-01 | 시험용 |'
  put docs/releases/_TEMPLATE.md '# v{버전} — {한 줄 요약}' '' '닫은 finding 은 Closes: 줄로 적는다.'
  version_files 1.0.0
  gi -C "$R" add -A
  gi -C "$R" commit -qm "v1.0.0"
  C1="$(gx -C "$R" rev-parse HEAD)" && [ -n "$C1" ] || die "$1 첫 커밋 이름"
}
commit() {   # $1=메시지 · $2=author 메일 · $3=committer 메일 · $4=author 이름(빈 값 = 합성) — 작업 트리 전부를 커밋. 전역 HEADC
  GX_AMAIL="${2:-}" GX_CMAIL="${3:-}" GX_ANAME="${4:-}"
  gi -C "$R" add -A
  gi -C "$R" commit -qm "$1"
  GX_AMAIL="" GX_CMAIL="" GX_ANAME=""
  HEADC="$(gx -C "$R" rev-parse HEAD)" && [ -n "$HEADC" ] || die "커밋 이름"
}
tag_v100() {   # $1=annotated|lightweight · $2=가리킬 커밋 · $3=주석(빈 값 = 기본) · $4=tagger 메일(빈 값 = 합성) — 기준 태그 v1.0.0
  if [ "$1" = annotated ]; then
    GX_CMAIL="${4:-}"; gi -C "$R" tag -a -m "${3:-v1.0.0 출하}" v1.0.0 "$2"; GX_CMAIL=""
  else
    gi -C "$R" tag v1.0.0 "$2"
  fi
}
tagged_repo() {   # $1=셀 — 대조 저장소: C1 + 주석 태그 v1.0.0 + 작업 트리를 v1.1.0 으로 올림(커밋은 셀이 한다)
  base_repo "$1"; tag_v100 annotated "$C1"; version_files 1.1.0
}
gate() {   # $1=저장소 · $2=출력 이름 · 나머지=진입점 인자 — 저장소의 사본 진입점을 돌린다. 출력 OUT · 종료 코드 GRC.
           #    진입점의 임시 로그(③-b · ④ 가 실패하면 남는다)는 실행마다 WORK/tmp/<출력 이름> 이다 — verdict 가 실패 셀에서 덤프한다
  local repo="$1" td="$WORK/tmp/$2"; OUT="$WORK/out/$2.txt"; shift 2
  mkdir -p "$td" || die "임시 폴더 tmp/${td##*/}"
  SHOW="$SHOW$OUT"$'\n'; LOGD="$LOGD$td"$'\n'
  (cd "$repo" && TMPDIR="$td" FZ_NEUTRALIZE_RULES="${GATE_NR:-}" bash scripts/check_release_sync.sh "$@") > "$OUT" 2>&1
  GRC=$?
}
want() {   # $1=기대 exit · 나머지=출력(OUT)에 있어야 할 글자(앞이 '!' 면 없어야 할 글자) — 어긋남은 WHY 에 덧붙인다
  local rc="$1" n; shift
  [ "$GRC" = "$rc" ] || WHY="$WHY · ${RUNL:+$RUNL }exit $GRC (기대 $rc)"
  for n in "$@"; do
    case "$n" in
      '!'*) ! /usr/bin/grep -qF -- "${n#!}" "$OUT" || WHY="$WHY · ${RUNL:+$RUNL }없어야 할 줄: ${n#!}" ;;
      *) /usr/bin/grep -qF -- "$n" "$OUT" || WHY="$WHY · ${RUNL:+$RUNL }없는 줄: $n" ;;
    esac
  done
}
verdict() {   # $1=셀 — WHY 가 비었으면 PASS · 아니면 FAIL + 사유 + 그 셀이 돌린 진입점 출력의 끝 20줄 + 진입점이 남긴 임시 로그의
              #    끝 20줄. WHY · SHOW · LOGD 를 비운다
  if [ -z "$WHY" ]; then
    echo "PASS $1"; npass=$((npass + 1))
  else
    echo "FAIL $1 —${WHY# ·}"; nfail=$((nfail + 1))
    printf '%s' "$SHOW" | while IFS= read -r f; do
      [ -f "$f" ] || continue
      echo "    ── ${f##*/}"; tail -n 20 "$f" | sed 's/^/    /'
    done
    # 통과한 검사의 로그는 진입점이 지운다 — 남은 파일은 실패 note 가 가리키는 로그다(러너가 끝나면 WORK 와 함께 지워진다)
    printf '%s' "$LOGD" | while IFS= read -r d; do
      for f in "$d"/*; do
        [ -f "$f" ] || continue
        echo "    ── 남은 로그 ${d##*/}/${f##*/}"; tail -n 20 "$f" | sed 's/^/    /'
      done
    done
  fi
  WHY="" SHOW="" LOGD=""
}
finish() {   # 끝 줄을 내고 끝낸다 — 자식 실행(host-config-params-ignored)은 앞의 두 셀 뒤에 부른다
  if [ "$nfail" -eq 0 ] && [ "$npass" -gt 0 ]; then
    echo "RELEASE_RANGE_OK (셀 ${npass}개 — 출하 게이트 사본의 --release 종료 코드와 실패한 축의 줄)"
    exit 0
  fi
  echo "release-range: 실패 ${nfail}건 · 통과 ${npass}건"
  exit 1
}

# ── 대조 — 아래 음성 셀은 이 저장소들에서 한 가지만 바꾼다. 인자 셀 셋은 rel-clean 저장소를 그대로 쓴다 ──
tagged_repo rel-clean; commit "v1.1.0"; RCLEAN="$R"
gate "$R" rel-clean --release --rules "$RULES_CORP"
want 0 "  누수 축 기준: v1.0.0" "LEAK_CLEAN range:HEAD files=" "LEAK_CLEAN commits:v1.0.0..HEAD commits=1 annotated=1 lightweight=0 files=" \
  "LEAK_CLEAN cross:v1.0.0..HEAD commits=1 " "  ✅ health-check exit 0" "RELEASE_SYNC_OK ("
verdict rel-clean

# ⑩ 교차 축 — 같은 깨끗한 저장소에서 원천 설정만 뺀다(돌린 뒤 되돌린다): 건너뛰지 않고 판정 불가
gi -C "$RCLEAN" config --unset fz.privateCorpus
gate "$RCLEAN" rel-cross-no-corpus-exit2 --release --rules "$RULES_CORP"
want 2 "교차 축 — 비공개 원천 목록이 없다" "!RELEASE_SYNC_OK" "!LEAK_CLEAN cross:"
verdict rel-cross-no-corpus-exit2
gi -C "$RCLEAN" config fz.privateCorpus "$XLIST"

# ⑨ 훅 규칙 축(F-784) — 같은 깨끗한 저장소에서 훅 설정만 뺀다(돌린 뒤 되돌린다 — 아래 인자 셀이 이 저장소를 그대로 쓴다)
gi -C "$RCLEAN" config --unset fz.neutralizeRules
gate "$RCLEAN" rel-hook-rules-unwired --release --rules "$RULES_CORP"
want 1 "  ❌ 훅 규칙 축: 비공개 규칙이 없다"
verdict rel-hook-rules-unwired
gi -C "$RCLEAN" config fz.neutralizeRules "$RULES_CORP"

# 태그 없는 첫 출하 — 루트부터 커밋마다 + 작업 트리 전문(⑦ 은 돌지 않는다) · 실행 비트는 절대 기준
base_repo rel-no-tag-clean-exit0; version_files 1.1.0; commit "v1.1.0"
gate "$R" rel-no-tag-clean-exit0 --release --rules "$RULES_CORP"
want 0 "  누수 축 기준: 직전 v* 태그 없음 — 루트부터 커밋마다 + 작업 트리 전문" "  ℹ️ 직전 v* 태그 없음 — 실행 비트를 절대 기준으로 본다" \
  "LEAK_CLEAN commits:HEAD commits=2 annotated=0 lightweight=0 with-tree files=" "! range:HEAD" "LEAK_CLEAN cross:HEAD commits=2 " "RELEASE_SYNC_OK ("
verdict rel-no-tag-clean-exit0
[ -z "${FZ_RELRANGE_CHILD:-}" ] || finish   # 자식 실행은 여기까지다 — 실행 비트를 절대 기준으로 보는 셀까지 돌면 충분하다

# 가벼운 기준 태그 — tagger · 주석 칸이 없다. 빈 값을 위반으로도 판정 불가로도 읽지 않고 세기만 한다
base_repo rel-lightweight-tag-clean-exit0; tag_v100 lightweight "$C1"; version_files 1.1.0; commit "v1.1.0"
gate "$R" rel-lightweight-tag-clean-exit0 --release --rules "$RULES_CORP"
want 0 "  누수 축 기준: v1.0.0" "commits:v1.0.0..HEAD commits=1 annotated=0 lightweight=1 " "RELEASE_SYNC_OK ("
verdict rel-lightweight-tag-clean-exit0

# 빈 규칙 파일 = 내장 규칙만 — 이름에만 합성 회사 이름이 든 신원(메일은 noreply)이 통과한다. 같은 저장소에 규칙 파일을 주면 그 신원이
#    비공개 규칙으로만 걸린다(신원 메일 적중 없음) — 빈 파일 쪽의 0 이 규칙을 읽지 않은 결과임을 가른다. env FZ_NEUTRALIZE_RULES 에
#    비공개 규칙 파일이 있어도 명시한 --rules(빈 파일)가 앞선다 — env 가 앞서면 그 신원이 걸려 1 이 된다
tagged_repo rel-rules-empty-builtin-only; commit "v1.1.0" "" "" "$CORPN dev"; S12="${HEADC:0:12}"
RUNL="빈 규칙:"; gate "$R" rel-rules-empty-builtin-only.empty --release --rules "$RULES_EMPTY"
want 0 "LEAK_CLEAN commits:v1.0.0..HEAD " "rules=0(--rules)" "RELEASE_SYNC_OK ("
RUNL="비공개 규칙:"; gate "$R" rel-rules-empty-builtin-only.corp --release --rules "$RULES_CORP"
want 1 "  ❌ 신원 $S12 author: 비공개 규칙" "!신원 메일"
RUNL="env 비공개 규칙 + 인자 빈 규칙:"; GATE_NR="$RULES_CORP"; gate "$R" rel-rules-empty-builtin-only.env --release --rules "$RULES_EMPTY"; GATE_NR=""
want 0 "rules=0(--rules)" "RELEASE_SYNC_OK ("
RUNL=""; verdict rel-rules-empty-builtin-only

# ── 위반(1) — 커밋마다 축 · 태그 축 ──
# 회사 도메인 메일로 커밋했다(author · committer) — 신원 정책(noreply 만 통과)과 비공개 규칙이 함께 잡는다
tagged_repo rel-corp-author-exit1; commit "v1.1.0" "$CORPM" "$CORPM"; S12="${HEADC:0:12}"
gate "$R" rel-corp-author-exit1 --release --rules "$RULES_CORP"
want 1 "  ❌ 신원 $S12 author: 신원 메일 — " "  ❌ 신원 $S12 author: 비공개 규칙" "  ❌ 신원 $S12 committer: 신원 메일 — " \
  "릴리즈 동기 불일치 1건"
verdict rel-corp-author-exit1

tagged_repo rel-commit-message-exit1; commit "v1.1.0 — 정리 $KEYP"; S12="${HEADC:0:12}"
gate "$R" rel-commit-message-exit1 --release --rules "$RULES_CORP"
want 1 "  ❌ 메시지 $S12:1: 티켓 키 꼴 — " "릴리즈 동기 불일치 1건"
verdict rel-commit-message-exit1

# ⑩ 교차 축 — 원천에만 있는 낱말을 더한 커밋은 적중이다. 자리(해시 · 경로:줄)만 내고 낱말은 내지 않는다
tagged_repo rel-cross-hit-exit1; put notes/x.md "새 $XWORD"; commit "v1.1.0"; S12="${HEADC:0:12}"
gate "$R" rel-cross-hit-exit1 --release --rules "$RULES_CORP"
want 1 "  ❌ 교차 $S12 notes/x.md:1: " "릴리즈 동기 불일치 1건" "!$XWORD" \
  "  ⏭ 출하 축(커밋 · 누수 · findings) 실패 · 판정 불가 1건 — health-check 를 돌지 않고 끝낸다(F-1120)" "!✅ health-check exit 0"
verdict rel-cross-hit-exit1

base_repo rel-tagger-corp-exit1; tag_v100 annotated "$C1" "" "$CORPM"; version_files 1.1.0; commit "v1.1.0"
gate "$R" rel-tagger-corp-exit1 --release --rules "$RULES_CORP"
want 1 "  ❌ tagger v1.0.0: 신원 메일 — " "  ❌ tagger v1.0.0: 비공개 규칙" "릴리즈 동기 불일치 1건"
verdict rel-tagger-corp-exit1

base_repo rel-tag-annotation-exit1; tag_v100 annotated "$C1" "v1.0.0 출하 — 중립 $OOBP"; version_files 1.1.0; commit "v1.1.0"
gate "$R" rel-tag-annotation-exit1 --release --rules "$RULES_CORP"
want 1 "  ❌ 주석 v1.0.0:1: 자리표시자 번호 — " "릴리즈 동기 불일치 1건"
verdict rel-tag-annotation-exit1

# 중간 커밋 — 첫 커밋이 더한 줄을 다음 커밋이 지웠다. HEAD 트리는 깨끗하다(대조: 범위 두 끝 비교는 0) — 커밋마다 봐야 잡힌다
tagged_repo rel-intermediate-commit-exit1
put notes.md "작업 경로 $HOMEP/notes"; commit "v1.1.0 작업"; CA="$HEADC"
rm -f "$R/notes.md"; commit "작업 메모 정리"; CB="$HEADC"
gate "$R" rel-intermediate-commit-exit1 --release --rules "$RULES_CORP"
ENDS="$WORK/out/rel-intermediate-commit-exit1.ends.txt"; SHOW="$SHOW$ENDS"$'\n'
python3 "$R/scripts/leak_rules.py" -C "$R" --rules="$RULES_CORP" --range=v1.0.0..HEAD > "$ENDS" 2>&1 \
  || WHY="$WHY · 범위 두 끝 비교(--range=v1.0.0..HEAD)가 0 이 아니다 — HEAD 트리가 깨끗하지 않아 중간 커밋 축을 가르지 못한다"
want 1 "  ❌ 추가 줄 ${CA:0:12} notes.md:1: 개인 홈 경로 — " "!추가 줄 ${CB:0:12} " "commits:v1.0.0..HEAD commits=2 " \
  "릴리즈 동기 불일치 1건"
verdict rel-intermediate-commit-exit1

# 병합 커밋 — 기준 태그를 옆 가지 커밋에 둬 그 커밋은 범위 밖이다. 적중은 병합 커밋의 첫 부모 대비 diff 에서만 나온다
#    (둘째 부모 대비 · 병합을 건너뛰면 0 이다)
base_repo rel-merge-commit-first-parent-exit1
MAINB="$(gx -C "$R" symbolic-ref --short HEAD)" && [ -n "$MAINB" ] || die "기본 브랜치 이름"
gi -C "$R" checkout -q -b side
put side.md "문의 $CORPM"; commit "옆 가지"; SIDE="$HEADC"
tag_v100 annotated "$SIDE"
gi -C "$R" checkout -q "$MAINB"
version_files 1.1.0; commit "v1.1.0"
gi -C "$R" merge -q --no-ff --no-edit -m "옆 가지 병합" side
MERGE="$(gx -C "$R" rev-parse HEAD)" && [ -n "$MERGE" ] || die "병합 커밋 이름"
gate "$R" rel-merge-commit-first-parent-exit1 --release --rules "$RULES_CORP"
want 1 "  ❌ 추가 줄 ${MERGE:0:12} side.md:1: 메일 주소 — " "!${SIDE:0:12}" "commits:v1.0.0..HEAD commits=2 " \
  "릴리즈 동기 불일치 1건"
verdict rel-merge-commit-first-parent-exit1

# HEAD 에 v* 태그가 붙어도 그 태그를 빼고 직전 태그 뒤의 커밋을 본다 — 자기 자신과 비교하면 범위가 비어 공허하게 0 이다
tagged_repo rel-head-tagged-uses-prior; put notes.md "작업 경로 $HOMEP/notes"; commit "v1.1.0"; S12="${HEADC:0:12}"
gi -C "$R" tag v1.1.0
gate "$R" rel-head-tagged-uses-prior --release --rules "$RULES_CORP"
want 1 "  누수 축 기준: v1.0.0" "  ❌ 추가 줄 $S12 notes.md:1: 개인 홈 경로 — " "commits:v1.0.0..HEAD commits=1 annotated=1 lightweight=1 " \
  "릴리즈 동기 불일치 1건"
verdict rel-head-tagged-uses-prior

# 태그 없는 첫 출하 + 0644 셔뱅 파일 — 실행 비트를 절대 기준으로 본다(커밋 · 인덱스 · 작업 트리 모두 실행 가능해야 한다).
#    작업 트리와 인덱스에서만 고치고 커밋하지 않은 것도 불일치다 — 출하되는 커밋에는 0644 가 남아 있다
base_repo rel-no-tag-modebit-exit1; version_files 1.1.0
put tools/run.sh '#!/bin/bash' 'echo ok'; chmod 644 "$R/tools/run.sh" || die "chmod tools/run.sh"; commit "v1.1.0"
RUNL="커밋 0644:"; gate "$R" rel-no-tag-modebit-exit1.committed --release --rules "$RULES_CORP"
want 1 "  ℹ️ 직전 v* 태그 없음 — 실행 비트를 절대 기준으로 본다" \
  "  ❌ 실행 비트가 없다(HEAD 100644 · 인덱스 100644 · 작업 트리): tools/run.sh — " "릴리즈 동기 불일치 1건"
chmod 755 "$R/tools/run.sh" || die "chmod tools/run.sh"; gi -C "$R" add -A
RUNL="고침 미커밋:"; gate "$R" rel-no-tag-modebit-exit1.uncommitted --release --rules "$RULES_CORP"
want 1 "  ❌ 실행 비트가 없다(HEAD 100644): tools/run.sh — " "릴리즈 동기 불일치 1건"
RUNL=""; verdict rel-no-tag-modebit-exit1

# 기준 태그 뒤에 새로 생긴 훅 — 새 파일은 `create mode` 줄이라 모드 변경 대조에 잡히지 않는다. 0755 면 통과하고 0644 면 불일치다
#    (git 은 실행 비트가 없는 훅을 조용히 건너뛴다). 같은 저장소에서 모드만 바꿔 1 이 훅이 생겨서가 아니라 모드 때문임을 가른다
tagged_repo rel-new-hook-nonexec-exit1
put .githooks/post-checkout '#!/bin/bash' 'exit 0'; chmod 755 "$R/.githooks/post-checkout" || die "chmod .githooks/post-checkout"
commit "v1.1.0"
RUNL="0755:"; gate "$R" rel-new-hook-nonexec-exit1.exec --release --rules "$RULES_CORP"
want 0 "RELEASE_SYNC_OK ("
chmod 644 "$R/.githooks/post-checkout" || die "chmod .githooks/post-checkout"; commit "훅 모드"
RUNL="0644:"; gate "$R" rel-new-hook-nonexec-exit1.nonexec --release --rules "$RULES_CORP"
want 1 "  ❌ v1.0.0 뒤 새로 생긴 훅에 실행 비트가 없다(100644): .githooks/post-checkout — " "릴리즈 동기 불일치 1건"
# 작업 트리에서만 고치고 커밋하지 않았다 — 출하되는 커밋의 훅은 여전히 0644 다
chmod 755 "$R/.githooks/post-checkout" || die "chmod .githooks/post-checkout"
RUNL="고침 미커밋:"; gate "$R" rel-new-hook-nonexec-exit1.uncommitted --release --rules "$RULES_CORP"
want 1 "  ❌ v1.0.0 뒤 새로 생긴 훅에 실행 비트가 없다(100644 · 커밋 HEAD" "릴리즈 동기 불일치 1건"
RUNL=""; verdict rel-new-hook-nonexec-exit1

# ── 판정 불가(2) — 위반이 함께 있어도 2 가 앞선다 ──
# 위반(⑧ 신원) + 판정 불가(⑦ 미추적 latin-1 파일) — 최종 exit 2 · 끝 줄이 둘 다 센다
tagged_repo rel-mixed-violation-and-unrun-exit2; commit "v1.1.0" "$CORPM" "$CORPM"; S12="${HEADC:0:12}"; raw l1.txt latin1
gate "$R" rel-mixed-violation-and-unrun-exit2 --release --rules "$RULES_CORP"
want 2 "  ❌ 신원 $S12 author: 신원 메일 — " "UNRUN: UTF-8 로 읽지 못했다: l1.txt" \
  "  ⚠️ 중립화 축 미판정(정본 모듈 exit 2) — 판정 불가(⛔ 통과 아님)" \
  "릴리즈 동기 판정 불가 1건 · 불일치 1건 — 판정 불가가 앞선다(⛔ 통과 아님)"
verdict rel-mixed-violation-and-unrun-exit2

# 범위 커밋이 더한 파일 — UTF-16 · 바이너리(git 이 바이너리로 본다 — numstat 분기)와 latin-1(git 은 텍스트로 보지만 추가 줄의
#    UTF-8 디코드가 실패한다 — 디코드 분기). 어느 쪽도 건너뛰지 않고 판정 불가다
tagged_repo rel-binary-or-utf16-added-exit2; raw u16.txt utf16; raw blob.bin binary; raw l1.txt latin1; commit "v1.1.0"; S12="${HEADC:0:12}"
gate "$R" rel-binary-or-utf16-added-exit2 --release --rules "$RULES_CORP"
want 2 "바이너리로 본 파일이다: u16.txt" "바이너리로 본 파일이다: blob.bin" "UNRUN: $S12: UTF-8 로 읽지 못했다: l1.txt:1 — " \
  "  ⚠️ 커밋마다 축 미판정(정본 모듈 exit 2) — 판정 불가(⛔ 통과 아님)" "판정 불가가 앞선다(⛔ 통과 아님)"
verdict rel-binary-or-utf16-added-exit2

# 미추적 파일 — latin-1(UTF-8 디코드 실패) · BOM 없는 UTF-16(NUL). ⑦ 이 건너뛰지 않고 판정 불가다
tagged_repo rel-untracked-undecodable-exit2; commit "v1.1.0"; raw l1.txt latin1; raw u16.txt utf16
gate "$R" rel-untracked-undecodable-exit2 --release --rules "$RULES_CORP"
want 2 "UNRUN: UTF-8 로 읽지 못했다: l1.txt" "UNRUN: NUL 바이트가 있다(UTF-16 · 바이너리): u16.txt" \
  "  ⚠️ 중립화 축 미판정(정본 모듈 exit 2) — 판정 불가(⛔ 통과 아님)" "판정 불가가 앞선다(⛔ 통과 아님)"
verdict rel-untracked-undecodable-exit2

# v* 태그가 있는데 HEAD 에서 닿지 않는다(옆 이력의 커밋) — 첫 출하로 읽지 않고 판정 불가다(누수 축은 돌지 않는다)
base_repo rel-describe-fail-exit2; version_files 1.1.0; commit "v1.1.0"
T0="$(gx -C "$R" hash-object -t tree -w /dev/null)" && [ -n "$T0" ] || die "빈 트리 객체"
O1="$(gx -C "$R" commit-tree "$T0" -m "옆 이력")" && [ -n "$O1" ] || die "닿지 않는 커밋"
gi -C "$R" tag v0.9.0 "$O1"
gate "$R" rel-describe-fail-exit2 --release --rules "$RULES_CORP"
want 2 "  ⚠️ 누수 축의 기준 태그를 정하지 못했다 — " "판정 불가가 앞선다(⛔ 통과 아님)" "!LEAK_" \
  "health-check 를 돌지 않고 끝낸다(F-1120)" "!✅ health-check exit 0"
verdict rel-describe-fail-exit2

# 최상단 절에 finding 표도 '닫은 finding 없음' 표지도 없다 — 대조 저장소에서 CHANGELOG 의 최상단 절만 표 없는 본문으로 바꾼다.
#    기본 모드의 표 검사는 표 없는 절을 통과시킨다. 출하 진입점이 표 필수 모드로 부르지 않으면 이 셀이 exit 0 으로 실패한다
tagged_repo rel-no-finding-table-exit1
{ printf '# Changelog\n\n### v1.1.0 (2026-01-02) — 출하\n\n표 없이 본문만 적은 절이다.\n\n'
  cl_section 1.0.0 2026-01-01; } > "$R/CHANGELOG.md" || die "쓰기 CHANGELOG.md"
commit "v1.1.0"
gate "$R" rel-no-finding-table-exit1 --release --rules "$RULES_CORP"
want 1 "CHANGELOG v1.1.0 절에 finding 표(또는 '닫은 finding 없음' 표지)가 없거나 표에 빈 칸이 있다"
verdict rel-no-finding-table-exit1

# 최상단 절에 내부 추적 번호가 든 finding 표 — 칸이 다 찼어도 공개 CHANGELOG 에는 번호를 적지 않는다(노트와 같은 규약)
tagged_repo rel-changelog-internal-id-exit1
{ printf '# Changelog\n\n### v1.1.0 (2026-01-02) — 출하\n\n| ID | 판정 | 근거 | 검증 절차 |\n|---|---|---|---|\n| F-902 | 해결 | 픽스처 셀 | `bash run.sh` |\n\n'
  cl_section 1.0.0 2026-01-01; } > "$R/CHANGELOG.md" || die "쓰기 CHANGELOG.md"
commit "v1.1.0"
gate "$R" rel-changelog-internal-id-exit1 --release --rules "$RULES_CORP"
want 1 "CHANGELOG v1.1.0 절에 내부 추적 번호가 있다" "!finding 표(또는"
verdict rel-changelog-internal-id-exit1

# ── 인자 — 대조 저장소(rel-clean)에 인자 하나만 바꿔 준다. 축에 닿기 전에 2 로 끝난다(버전 줄이 없다) ──
# --rules 없음 — env FZ_NEUTRALIZE_RULES 에 규칙 파일이 있어도 그것으로 추정하지 않는다
GATE_NR="$RULES_CORP"; gate "$RCLEAN" rel-release-no-rules-arg-exit2 --release; GATE_NR=""
want 2 "❌ --release 는 --rules <파일> 을 명시로 요구한다" "!버전: plugin="
verdict rel-release-no-rules-arg-exit2

gate "$RCLEAN" rel-rules-file-missing-exit2 --release --rules "$WORK/absent-rules.txt"
want 2 "❌ --rules 파일이 없다: " "!버전: plugin="
verdict rel-rules-file-missing-exit2

gate "$RCLEAN" rel-unknown-arg-exit2 --release --rules "$RULES_CORP" --bogus
want 2 "❌ 알 수 없는 인자: --bogus" "!버전: plugin="
verdict rel-unknown-arg-exit2

# ── 커밋 축 · ④ health-check — 대조 저장소에서 한 가지만 바꾼다 ──
# 그 판의 노트가 인덱스에 없다 — 작업 트리에는 있어 노트를 읽는 축은 통과한다. 커밋 축만 잡는다(`commit` 은 add -A 라 쓰지 않는다)
tagged_repo rel-release-note-untracked-exit1; commit "v1.1.0"
gi -C "$R" rm -q --cached docs/releases/v1.1.0.md
gi -C "$R" commit -qm "노트 빼기"
gate "$R" rel-release-note-untracked-exit1 --release --rules "$RULES_CORP"
want 1 "  ❌ docs/releases/v1.1.0.md 이 untracked — 릴리즈 문서가 커밋되지 않았다" "!RELEASE_SYNC_OK ("
verdict rel-release-note-untracked-exit1

# ④ health-check 가 실패한다 — 스텁을 exit 1 로 바꿔 커밋한다. 게이트가 그 종료 코드를 버리면 exit 0 이 나 이 셀이 실패한다
tagged_repo rel-health-check-fail-exit1
put scripts/health-check.sh '#!/bin/bash' '# 출하 게이트 ④ 의 시험용 스텁 — 실패하는 health-check(선검사는 통과)' \
  '[ "${1:-}" = --preflight ] && exit 0' 'echo "stub: 1건 실패"' 'exit 1'
commit "v1.1.0"
gate "$R" rel-health-check-fail-exit1 --release --rules "$RULES_CORP"
want 1 "health-check 실패 (로그: " "!RELEASE_SYNC_OK ("
verdict rel-health-check-fail-exit1

# 검사 중 HEAD 이동 — ④ 스텁이 빈 커밋을 만든다. 게이트가 끝에서 HEAD 를 다시 대조하지 않으면 검사하지 않은 커밋의 SHA 를 출하 뒤
#    단계에 싣고 exit 0 이 나 이 셀이 실패한다
tagged_repo rel-head-moved-exit2
put scripts/health-check.sh '#!/bin/bash' '# 출하 게이트 ④ 의 시험용 스텁 — 검사 중 HEAD 를 옮긴다(선검사는 통과)' \
  '[ "${1:-}" = --preflight ] && exit 0' \
  'git -c commit.gpgsign=false -c user.name=stub -c user.email=stub@example.invalid commit -q --allow-empty -m moved >/dev/null 2>&1 || exit 3' 'exit 0'
commit "v1.1.0"
gate "$R" rel-head-moved-exit2 --release --rules "$RULES_CORP"
want 2 "검사 중 HEAD 가 바뀌었다(시작 " "!RELEASE_SYNC_OK (" "!출하 뒤 단계"
verdict rel-head-moved-exit2

# 검사 중 작업 트리 변경 — ④ 스텁이 출하 노트를 고친다(커밋 안 함 · HEAD 그대로). 출하 축은 ④ 앞에서 돌므로(F-1120) 끝에서 커밋 축을
#    다시 대조하지 않으면 검사하지 않은 노트로 exit 0 이 나 이 셀이 실패한다
tagged_repo rel-tree-changed-exit2
put scripts/health-check.sh '#!/bin/bash' '# 출하 게이트 ④ 의 시험용 스텁 — 검사 중 출하 노트를 고친다(선검사는 통과)' \
  '[ "${1:-}" = --preflight ] && exit 0' 'printf "추가\n" >> docs/releases/v1.1.0.md || exit 3' 'exit 0'
commit "v1.1.0"
gate "$R" rel-tree-changed-exit2 --release --rules "$RULES_CORP"
want 2 "검사 중 출하 노트 · 버전 파일이 바뀌었다(커밋 축 재대조 불일치)" "!RELEASE_SYNC_OK (" "!출하 뒤 단계"
verdict rel-tree-changed-exit2

# ④-0 제약 부하 상한(F-853) — 동결 파일에 없는 스킬이 생겼다. 1초 대조가 실패하면 ④ 스텁(긴 health-check 자리)을 돌지 않고 끝낸다
tagged_repo rel-ceiling-fail-fast-exit1
put skills/x/SKILL.md '---' 'name: x' '---' '# x' '본문'
put tests/fixtures/constraint-ceiling.json '{"headroom_pct": 10, "skills_floor": {}, "skills_body": {}, "agents": {}, "workflows": {}}'
commit "v1.1.0"
gate "$R" rel-ceiling-fail-fast-exit1 --release --rules "$RULES_CORP"
want 1 "제약 부하 상한 초과 — health-check 를 돌지 않고 끝낸다: FAIL skills_" "!✅ health-check exit 0" "!RELEASE_SYNC_OK ("
verdict rel-ceiling-fail-fast-exit1

# ④-0′ 출하 선검사(F-966) — 사본 저장소의 health-check 스텁이 --preflight 에만 정해진 exit 를 내고, 전체 실행이면 통과한다(배선 오라클).
#    선검사가 실패 · 미실행이면 ④ 스텁(긴 health-check 자리)을 돌지 않는다 — '✅ health-check exit 0' 줄이 없어야 한다
tagged_repo rel-preflight-fail-fast-exit1
put scripts/health-check.sh '#!/bin/bash' '# 출하 게이트 ④-0′ 시험용 스텁 — 선검사 실패' \
  'if [ "${1:-}" = --preflight ]; then echo "⛔ 출처 최신성          1      ⛔ 계약 오류(스텁)"; echo "⛔ 실패한 검사가 있다 (exit 1)"; exit 1; fi' 'exit 0'
commit "v1.1.0"
gate "$R" rel-preflight-fail-fast-exit1 --release --rules "$RULES_CORP"
want 1 "출하 선검사 실패 — health-check 를 돌지 않고 끝낸다: ⛔ 출처 최신성" "!✅ health-check exit 0" "!RELEASE_SYNC_OK ("
verdict rel-preflight-fail-fast-exit1

tagged_repo rel-preflight-unrun-exit2
put scripts/health-check.sh '#!/bin/bash' '# 출하 게이트 ④-0′ 시험용 스텁 — 선검사 사전조건 부재(검사기 없음)' \
  'if [ "${1:-}" = --preflight ]; then echo "⛔ 검사 스크립트 부재: scripts/zz_probe_lint.py" >&2; exit 2; fi' 'exit 0'
commit "v1.1.0"
gate "$R" rel-preflight-unrun-exit2 --release --rules "$RULES_CORP"
want 2 "출하 선검사 exit 2 — health-check 를 돌지 않고 끝낸다: ⛔ 검사 스크립트 부재: scripts/zz_probe_lint.py" "!✅ health-check exit 0" "!RELEASE_SYNC_OK ("
verdict rel-preflight-unrun-exit2

# F-978 — 선검사가 실패 · 미실행이면 그 출력 전체(stdout · stderr · 끝 개행까지)를 남긴 로그가 있고 출하 실패 출력이 그 경로를 가리킨다
for pf in "1 rel-preflight-fail-log-kept" "2 rel-preflight-unrun-log-kept"; do
  pfc="${pf%% *}"; pfn="${pf#* }"
  tagged_repo "$pfn"
  put scripts/health-check.sh '#!/bin/bash' "# 출하 게이트 ④-0′ 시험용 스텁 — 선검사 exit $pfc · 여러 줄 출력" \
    "if [ \"\${1:-}\" = --preflight ]; then echo \"pf-out-1\"; echo \"⛔ 검사 스크립트 부재: scripts/zz_probe_lint.py\" >&2; echo \"⛔ 출처 최신성          1      ⛔ 계약 오류(스텁)\"; echo \"pf-err-2\" >&2; printf 'pf-tail\n\n'; exit $pfc; fi" 'exit 0'
  commit "v1.1.0"
  gate "$R" "$pfn" --release --rules "$RULES_CORP"
  want "$pfc" "health-check 를 돌지 않고 끝낸다: " "(로그: " "!✅ health-check exit 0" "!RELEASE_SYNC_OK ("
  pflog="$(sed -n 's/.*(로그: \([^)]*\)).*/\1/p' "$OUT" | head -1)"
  printf 'pf-out-1\n⛔ 검사 스크립트 부재: scripts/zz_probe_lint.py\n⛔ 출처 최신성          1      ⛔ 계약 오류(스텁)\npf-err-2\npf-tail\n\n' > "$WORK/pf-want.txt" || die "쓰기 pf-want"
  if [ -z "$pflog" ] || [ ! -f "$pflog" ]; then WHY="$WHY · 로그 경로 없음(${pflog:-빈 값})"
  elif ! cmp -s "$pflog" "$WORK/pf-want.txt"; then WHY="$WHY · 로그 내용이 스텁 출력 전체와 다르다"; fi
  verdict "$pfn"
done

tagged_repo rel-preflight-pass-enters-full
put scripts/health-check.sh '#!/bin/bash' '# 출하 게이트 ④-0′ 시험용 스텁 — 선검사 통과 · 전체 실행 통과' \
  'if [ "${1:-}" = --preflight ]; then echo "MACHINE-LOAD load=1 cores=1 elapsed=3s"; exit 0; fi' 'exit 0'
commit "v1.1.0"
gate "$R" rel-preflight-pass-enters-full --release --rules "$RULES_CORP"
want 0 "  ✅ 출하 선검사 — elapsed=3s" "  ✅ health-check exit 0" "RELEASE_SYNC_OK ("
verdict rel-preflight-pass-enters-full

# F-978 — 선검사가 통과하면 그 로그를 지우고 ④ 로 간다(전체 검사 1회) · 선검사 로그 임시 파일만 못 만들면 선검사도 ④ 도 돌지 않고 측정 실패(exit 2)
tagged_repo rel-preflight-pass-log-removed
put scripts/health-check.sh '#!/bin/bash' '# 출하 게이트 ④-0′ 시험용 스텁 — 선검사 통과 · 전체 실행 통과' \
  'if [ "${1:-}" = --preflight ]; then echo "MACHINE-LOAD load=1 cores=1 elapsed=3s"; exit 0; fi' 'exit 0'
commit "v1.1.0"
gate "$R" rel-preflight-pass-log-removed --release --rules "$RULES_CORP"
want 0 "  ✅ 출하 선검사 — elapsed=3s" "  ✅ health-check exit 0" "RELEASE_SYNC_OK ("
for left in "$WORK/tmp/rel-preflight-pass-log-removed"/fz-release-preflight.*; do
  [ -e "$left" ] && WHY="$WHY · 통과한 선검사 로그가 남았다: ${left##*/}"
done
verdict rel-preflight-pass-log-removed

tagged_repo rel-preflight-log-mktemp-fail-unrun
put scripts/health-check.sh '#!/bin/bash' '# 출하 게이트 ④-0′ 시험용 스텁 — 선검사가 불리면 표지를 남긴다' \
  'if [ "${1:-}" = --preflight ]; then echo ran > "$TMPDIR/preflight-ran"; exit 0; fi' 'exit 0'
commit "v1.1.0"
MKSTUB="$WORK/mktemp-stub"; mkdir -p "$MKSTUB" || die "mktemp 스텁 폴더"
printf '%s\n' '#!/bin/bash' 'case "$*" in *fz-release-preflight*) exit 1 ;; esac' 'exec /usr/bin/mktemp "$@"' > "$MKSTUB/mktemp" && chmod +x "$MKSTUB/mktemp" || die "mktemp 스텁"
OLDPATH="$PATH"; PATH="$MKSTUB:$PATH"
gate "$R" rel-preflight-log-mktemp-fail-unrun --release --rules "$RULES_CORP"
PATH="$OLDPATH"
want 2 "출하 선검사 로그 임시 파일을 만들지 못했다 (측정 실패)" "!✅ health-check exit 0" "!✅ 출하 선검사" "!RELEASE_SYNC_OK ("
[ -e "$WORK/tmp/rel-preflight-log-mktemp-fail-unrun/preflight-ran" ] && WHY="$WHY · 로그 파일 없이 선검사를 돌았다"
verdict rel-preflight-log-mktemp-fail-unrun

# F-980 — 긴 health-check 를 '돌지 않았다' 는 출력 줄이 아니라 호출 수로 잰다. ④ 스텁의 전체 실행(--preflight 아닌 호출)이 실행별
#    임시 폴더에 표지 한 줄을 붙인다. 선검사 exit 1 · exit 2 · 상한 실패면 0회 · 선검사 통과면 정확히 1회(재시도 · 이중 호출도 잡는다)
fr_stub() {   # $1=선검사 exit
  put scripts/health-check.sh '#!/bin/bash' "# 출하 게이트 ④ 시험용 스텁 — 선검사 exit $1 · 전체 실행은 호출 표지를 남긴다" \
    "if [ \"\${1:-}\" = --preflight ]; then exit $1; fi" 'echo full >> "$TMPDIR/full-runs"' 'exit 0'
}
for fr in "1 1 pf1" "2 2 pf2" "1 0 ceiling" "0 0 pass"; do
  read -r frx fpx frk <<< "$fr"; frn="rel-preflight-full-run-count-$frk"; RUNL="[$frk]"
  tagged_repo "$frn"; fr_stub "$fpx"
  if [ "$frk" = ceiling ]; then
    put skills/x/SKILL.md '---' 'name: x' '---' '# x' '본문'
    put tests/fixtures/constraint-ceiling.json '{"headroom_pct": 10, "skills_floor": {}, "skills_body": {}, "agents": {}, "workflows": {}}'
  fi
  commit "v1.1.0"
  gate "$R" "$frn" --release --rules "$RULES_CORP"
  want "$frx"
  frc=0; [ -f "$WORK/tmp/$frn/full-runs" ] && frc="$(/usr/bin/grep -c . "$WORK/tmp/$frn/full-runs")"
  frw=0; [ "$frk" = pass ] && frw=1
  [ "$frc" = "$frw" ] || WHY="$WHY · $RUNL 전체 실행 ${frc}회(기대 ${frw}회)"
done
RUNL=""
verdict rel-preflight-full-run-count

# HEAD 에서 닿지 않는 커밋을 가리키는 로컬 태그(이름이 v* 가 아니어도) — 그 커밋은 범위 밖이라 어느 축도 보지 않았다. 태그를 올리면
#    그 이력째 나간다. 깨끗하다고 읽지 않고 판정 불가다(그 커밋의 홈 경로 줄은 위반으로도 세지 못한다 — 보지 않았다)
tagged_repo rel-unreachable-old-tag-exit2; commit "v1.1.0"
printf '작업 경로 %s/notes\n' "$HOMEP" > "$WORK/orphan.txt" || die "쓰기 orphan.txt"
OB="$(gx -C "$R" hash-object -w "$WORK/orphan.txt")" && [ -n "$OB" ] || die "옛 이력 blob"
OT="$(printf '100644 blob %s\tnotes.md\n' "$OB" | gx -C "$R" mktree)" && [ -n "$OT" ] || die "옛 이력 트리"
OC="$(gx -C "$R" commit-tree "$OT" -m "옛 이력")" && [ -n "$OC" ] || die "옛 이력 커밋"
gi -C "$R" tag old-snapshot "$OC"
gate "$R" rel-unreachable-old-tag-exit2 --release --rules "$RULES_CORP"
want 2 "태그가 검사 범위 밖의 커밋 1개를 가리킨다: old-snapshot" "판정 불가가 앞선다(⛔ 통과 아님)" "!RELEASE_SYNC_OK ("
verdict rel-unreachable-old-tag-exit2

# ── 호스트 git 설정 ──
# 출하 게이트 self-test 는 호스트의 git 설정을 읽지 않는다 — 서명을 강제하고 서명 프로그램이 실패하는 설정을 전역 설정 파일 ·
#    부모 git 의 `-c` 주입(GIT_CONFIG_PARAMETERS) · 환경 변수 설정(GIT_CONFIG_COUNT) 세 길로 함께 줘도 통과한다. 어느 한 길이라도
#    끊지 않으면 self-test 의 임시 저장소 커밋이 서명에서 죽는다
HOSTILE="$WORK/hostile.gitconfig"
printf '[commit]\n\tgpgsign = true\n[tag]\n\tgpgsign = true\n[gpg]\n\tprogram = false\n' > "$HOSTILE" || die "쓰기 hostile.gitconfig"
ST_OUT="$WORK/out/gate-selftest-hostile.txt"; SHOW="$SHOW$ST_OUT"$'\n'
(cd "$TREE" && GIT_CONFIG_GLOBAL="$HOSTILE" GIT_CONFIG_PARAMETERS="'commit.gpgsign=true' 'gpg.program=false'" \
  GIT_CONFIG_COUNT=2 GIT_CONFIG_KEY_0=commit.gpgsign GIT_CONFIG_VALUE_0=true GIT_CONFIG_KEY_1=gpg.program GIT_CONFIG_VALUE_1=false \
  bash scripts/check_release_sync.sh --self-test) > "$ST_OUT" 2>&1; ST_RC=$?
[ "$ST_RC" = 0 ] || WHY="$WHY · 적대적 git 설정(전역 파일 + 부모 git 주입 + 환경 변수 설정) 아래의 출하 게이트 self-test 가 exit $ST_RC (기대 0)"
verdict gate-selftest-hostile-global-config-exit0

# 부모 git 의 설정을 물려받은 실행 — core.filemode=false 를 두 길(`-c` 주입 GIT_CONFIG_PARAMETERS · 환경 변수 설정 GIT_CONFIG_COUNT)로
#    함께 밀어 넣어도 결과가 같아야 한다. 어느 한 길이라도 끊지 않으면 남은 길이 값을 넣는다(끊지 않으면 셀 저장소의
#    core.fileMode 를 덮어 태그 없는 첫 출하의 실행 비트 축이 갈린다). 자식은 앞의 두 셀만 돌고 끝난다
CH_OUT="$(FZ_RELRANGE_CHILD=1 GIT_CONFIG_PARAMETERS="'core.filemode=false'" GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0=core.filemode GIT_CONFIG_VALUE_0=false \
  bash "${BASH_SOURCE[0]}" --tree "$TREE" 2>&1)"; CH_RC=$?
[ "$CH_RC" = 0 ] || WHY="$WHY · 부모 git 설정을 물려받은 자식 실행이 exit $CH_RC (기대 0) — $(printf '%s' "$CH_OUT" | /usr/bin/grep -m 3 '^FAIL' | tr '\n' ' ' | cut -c1-300)"
verdict host-config-params-ignored

# ── 출하 뒤 단계(F-955) — 앞 셀의 출력을 다시 읽는다(게이트를 다시 돌지 않는다). 통과 실행(rel-clean)은 판 번호를 채운 목록을
#    순서대로 내고 판이 바뀐 플러그인만 update 하며, 실패 실행(rel-health-check-fail-exit1)은 목록을 내지 않는다 ──
OUT="$WORK/out/rel-clean.txt"; SHOW="$SHOW$OUT"$'\n'; GRC=0
XSHA="$(gx -C "$RCLEAN" rev-parse HEAD)" || XSHA="?"
want 0 "출하 뒤 단계 v1.1.0 · 검사한 커밋 $XSHA — " "  1. git push origin $XSHA:refs/heads/main" "  2. git tag v1.1.0 $XSHA && git push origin v1.1.0" \
  "git ls-remote origin main v1.1.0" "(보고용 — exit 1 · 2 여도 멈추지 않는다)" "--strict   → 첫 줄 LOADED_OK" "--notes-file docs/releases/v1.1.0.md --verify-tag" \
  "--release-body v1.1.0 " "  0. python3 scripts/check_release_closes.py " "--expect-ref $XSHA   → exit 0 (⛔ push 전에" "메모에 Closes 가 없어도 돈다" "닫을 것이 0 이면 5 만 건너뛴다" \
  "eject_findings.py --root <레지스트리> --note <관리자 메모> --version v1.1.0" "merge --ff-only v1.1.0" \
  "  9. claude plugin update relfix@relfix   (설치한 머신만" "check_loaded_version.py --loaded-root" "!git push --tags" "!/Us""ers/"
PS_ORDER="$(/usr/bin/grep -n -E '^  (0|1|9|10)\. ' "$OUT" | cut -d: -f1 | tr '\n' ' ')"
case "$PS_ORDER" in *" "*" "*" "*" ") set -- $PS_ORDER; [ "$1" -lt "$2" ] && [ "$2" -lt "$3" ] && [ "$3" -lt "$4" ] || WHY="$WHY · 단계 순서가 어긋났다($PS_ORDER)" ;;
  *) WHY="$WHY · 단계 0 · 1 · 9 · 10 줄을 다 찾지 못했다($PS_ORDER)" ;; esac
OUT="$WORK/out/rel-health-check-fail-exit1.txt"; SHOW="$SHOW$OUT"$'\n'; GRC=1
want 1 "!출하 뒤 단계 "
verdict post-steps

# ── 9단계 목록(F-967) — 판이 바뀐 플러그인 ∪ 이 머신 설치본이 검사한 커밋의 판보다 낮은 하위 플러그인(mods/<이름>) ──
subs_put() {   # $1=본체 판 · 나머지=이름:판 — 하위 plugin.json 과 marketplace(본체 + 하위 항목 — ①-b 판 동기)를 쓴다
  local main="$1" e n items=""; shift
  for e in "$@"; do
    n="${e%%:*}"
    put "mods/$n/.claude-plugin/plugin.json" "{\"name\": \"$n\", \"version\": \"${e#*:}\"}"
    items="$items, {\"name\": \"$n\", \"source\": \"./mods/$n\", \"version\": \"${e#*:}\"}"
  done
  put .claude-plugin/marketplace.json "{\"name\": \"relfix\", \"plugins\": [{\"name\": \"relfix\", \"source\": \"./\", \"version\": \"$main\"}$items]}"
}
inst_put() {   # $1=파일 · 나머지=이름:판(첫 인자가 '{' 면 깨진 기록) — 합성 설치 기록(키 = 이름@relfix)
  local f="$1" e body=""; shift
  if [ "${1:-}" = "{" ]; then printf '{\n' > "$f" || die "쓰기 ${f##*/}"; return 0; fi
  for e in "$@"; do body="$body${body:+, }\"${e%%:*}@relfix\": [{\"scope\": \"user\", \"version\": \"${e#*:}\"}]"; done
  printf '{"version": 2, "plugins": {%s}}\n' "$body" > "$f" || die "쓰기 ${f##*/}"
}
steps9() {   # OUT 의 9단계 이름 줄(꺾쇠 자리표시자 줄 제외)의 이름을 정렬해 한 줄로
  /usr/bin/grep -E '^  9\. claude plugin update [^<]' "$OUT" | sed -E 's/^  9\. claude plugin update ([^ ]+) .*/\1/' | sort | tr '\n' ' '
}

# 한 사본에 여섯 경우 — pchg 판 바뀜만 · plag 뒤처짐만 · pboth 둘 다 · psame 같은 판 · phigh 높은 판 · pnone 미설치. CLAUDE_CONFIG_DIR
#    기록은 plag 만 다르다(같은 판) — 그 기록을 읽으면 plag 가 빠진다
base_repo post-steps-union-set
subs_put 1.0.0 pchg:0.1.0 plag:0.3.0 pboth:0.1.0 psame:0.1.0 phigh:0.1.0 pnone:0.1.0; commit "subs"
tag_v100 annotated "$HEADC"; version_files 1.1.0
subs_put 1.1.0 pchg:0.2.0 plag:0.3.0 pboth:0.2.0 psame:0.1.0 phigh:0.1.0 pnone:0.1.0; commit "v1.1.0"; RSUB="$R"
inst_put "$WORK/inst-union.json" pchg:0.2.0 plag:0.2.0 pboth:0.1.0 psame:0.1.0 phigh:0.5.0
mkdir -p "$WORK/ccd/plugins" || die "mkdir ccd/plugins"
inst_put "$WORK/ccd/plugins/installed_plugins.json" pchg:0.2.0 plag:0.3.0 pboth:0.1.0 psame:0.1.0 phigh:0.5.0
FZ_INSTALLED_PLUGINS="$WORK/inst-union.json" CLAUDE_CONFIG_DIR="$WORK/ccd" gate "$RSUB" post-steps-union-set --release --rules "$RULES_CORP"
want 0 "RELEASE_SYNC_OK (" "!손으로 고른다"
got="$(steps9)"; [ "$got" = "pboth@relfix pchg@relfix plag@relfix relfix@relfix " ] \
  || WHY="$WHY · 9단계 이름 '$got'(기대 pboth pchg plag relfix — 판 바뀜 ∪ 뒤처짐 · 같은 판 · 높은 판 · 미설치 제외 · plag 가 없으면 CLAUDE_CONFIG_DIR 기록을 읽었다)"
n9="$(/usr/bin/grep -cE '^  9\. ' "$OUT")"; [ "$n9" = 4 ] || WHY="$WHY · 9단계 줄 ${n9}개(기대 4 — 중복 없이)"
verdict post-steps-union-set

# 같은 사본 — 깨진 기록(읽기 실패)과 일부 판정 불가(plag 판 'abc' · psame 뒤처짐)
inst_put "$WORK/inst-broken.json" "{"
RUNL="[깨진 기록]"
FZ_INSTALLED_PLUGINS="$WORK/inst-broken.json" gate "$RSUB" post-steps-lookup-broken --release --rules "$RULES_CORP"
want 0 "RELEASE_SYNC_OK (" "(설치본 대조 불가: 설치 기록을 읽지 못했다" "— 손으로 고른다 · claude plugin list 로 확인 · 설치한 머신만)"
got="$(steps9)"; [ "$got" = "pboth@relfix pchg@relfix relfix@relfix " ] || WHY="$WHY · $RUNL 9단계 이름 '$got'(기대 판이 바뀐 셋)"
inst_put "$WORK/inst-partial.json" plag:abc psame:0.0.1
RUNL="[일부 판정 불가]"
FZ_INSTALLED_PLUGINS="$WORK/inst-partial.json" gate "$RSUB" post-steps-lookup-partial --release --rules "$RULES_CORP"
want 0 "RELEASE_SYNC_OK (" "(설치본 대조 불가: plag@relfix 설치 판 'abc' 대조 불가" "— 손으로 고른다"
got="$(steps9)"; [ "$got" = "pboth@relfix pchg@relfix psame@relfix relfix@relfix " ] \
  || WHY="$WHY · $RUNL 9단계 이름 '$got'(기대 판이 바뀐 셋 + 아는 뒤처짐 psame)"
RUNL=""
verdict post-steps-lookup-error

# 기준 태그(v1.0.0)의 조상 커밋에 더 높은 로컬 태그 v9.0.0(pref 0.9.0 · pnew 0.1.0) — 검사 범위가 덮는 커밋이라 누수 축은 통과하고 describe 는
#    가까운 v1.0.0 을, 판 정렬(최신 태그)은 v9.0.0 을 고른다. 검사한 커밋 기준이면 pnew 만 뒤처졌다(pref 는 같은 판)
base_repo post-steps-checked-ref
subs_put 1.0.0 pref:0.9.0 pnew:0.1.0; commit "old"; gi -C "$R" tag v9.0.0 "$HEADC"
subs_put 1.0.0 pref:0.2.0 pnew:0.3.0; commit "subs"; tag_v100 annotated "$HEADC"; version_files 1.1.0
subs_put 1.1.0 pref:0.2.0 pnew:0.3.0; commit "v1.1.0"
inst_put "$WORK/inst-ref.json" pref:0.2.0 pnew:0.2.0
FZ_INSTALLED_PLUGINS="$WORK/inst-ref.json" gate "$R" post-steps-checked-ref --release --rules "$RULES_CORP"
XSHA="$(gx -C "$R" rev-parse HEAD)" || XSHA="?"
want 0 "RELEASE_SYNC_OK (" "check_loaded_version.py --loaded-root <로드 체크아웃> --release-ref $XSHA --strict" "!손으로 고른다"
got="$(steps9)"; [ "$got" = "pnew@relfix relfix@relfix " ] \
  || WHY="$WHY · 9단계 이름 '$got'(기대 pnew relfix — 검사한 커밋 기준. 최신 태그 v9.0.0 을 읽으면 pref 가 끼고 pnew 가 빠진다)"
# 대조 — 같은 기록을 v9.0.0 으로 읽으면 결과가 갈린다(이 사본이 조회 ref 를 가르는 사본인지)
ctl="$(FZ_INSTALLED_PLUGINS="$WORK/inst-ref.json" python3 "$R/scripts/check_loaded_version.py" --lagging-names --release-repo "$R" --ref v9.0.0 2>&1)"
[ "$ctl" = "pref@relfix" ] || WHY="$WHY · 대조 실패: v9.0.0 기준 이름 '$ctl'(기대 pref@relfix — 사본이 조회 ref 를 가르지 못한다)"
verdict post-steps-checked-ref

# F-980 — 9단계 조회 ref 를 결과(이름 목록)가 아니라 넘긴 인자 자체로 잰다. 기준 태그와 검사한 커밋이 같은 판을 갖는 사본에선 목록이
#    같아 post-steps-checked-ref 가 가르지 못한다. PATH 앞 python3 스텁이 조회기 호출 인자를 기록하고 진짜 python3 로 넘긴다
tagged_repo post-steps-ref-is-checked-sha; commit "v1.1.0"
inst_put "$WORK/inst-sha.json"
XSHA="$(gx -C "$R" rev-parse HEAD)" && BSHA="$(gx -C "$R" rev-parse 'v1.0.0^{commit}')" || die "ref-is-checked-sha 커밋 이름"
[ "$XSHA" != "$BSHA" ] || die "ref-is-checked-sha 기준 태그와 검사 커밋이 같다"
PYSTUB="$WORK/py-stub"; REALPY="$(command -v python3)" && mkdir -p "$PYSTUB" || die "python3 스텁 폴더"
printf '%s\n' '#!/bin/bash' 'case "$*" in *"/check_loaded_version.py --lagging-names "*) printf "%s\n" "$*" >> "$CLV_ARGS" ;; esac' \
  "exec \"$REALPY\" \"\$@\"" > "$PYSTUB/python3" && chmod +x "$PYSTUB/python3" || die "python3 스텁"
OLDPATH="$PATH"; PATH="$PYSTUB:$PATH"
CLV_ARGS="$WORK/clv-args.txt" FZ_INSTALLED_PLUGINS="$WORK/inst-sha.json" gate "$R" post-steps-ref-is-checked-sha --release --rules "$RULES_CORP"
PATH="$OLDPATH"
want 0 "RELEASE_SYNC_OK ("
calls=0; [ -f "$WORK/clv-args.txt" ] && calls="$(/usr/bin/grep -c . "$WORK/clv-args.txt")"
gref="$( [ -f "$WORK/clv-args.txt" ] && sed -n 's/.* --ref \([^ ]*\).*/\1/p' "$WORK/clv-args.txt" | head -1)"
[ "$calls" = 1 ] || WHY="$WHY · 조회기 호출 ${calls}회(기대 1회)"
[ "$gref" = "$XSHA" ] || WHY="$WHY · 조회 --ref '${gref}'(기대 검사한 SHA — 기준 태그 커밋과 다르다)"
verdict post-steps-ref-is-checked-sha

finish
