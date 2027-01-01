#!/bin/bash
# diff-parse: not-a-diff — `^- ` grep 은 evidence/ci-status.md(markdown 목록 줄)를 본다. diff 줄은 gather.sh · numstat_fallback.awk 소관이다.
# @slow: 셀마다 fork 저장소를 만들어 수집 스크립트를 처음부터 끝까지 돌린다
# gather.sh PR 모드 회귀 판정 — 합성 fork 저장소 + 공용 gh shim(`tests/fixtures/peer-review/_shim/gh`)으로 오프라인 재생한다.
#
# ⛔ 네트워크 0 (EC-31): 원격은 로컬 bare 저장소 **경로** · GIT_ALLOW_PROTOCOL=file · shim 을 PATH 맨 앞 · GH_* env 제거 ·
#    바깥 git 설정(전역 · 시스템) 차단. 셀마다 shim 호출 로그가 비어 있지 않고 거부 0 인지 본다(실 gh 로 새면 로그가 빈다).
# ⛔ gather 는 fetch 하지 않는다(stale-base 계약) — 원격 추적 ref 는 setup 이 로컬 bare 에서 미리 준비한다.
#
# 배치(setup — 모든 셀 공통):
#   base.git  기준 저장소(upstream). main = C2 · experiment = X · refs/pull/<N>/head = P
#   fork.git  갈라진 fork(origin). main = C1 에 멈춤
#   clone     upstream = base.git · origin = fork.git (둘 다 로컬 경로). 로컬 main = C1(stale — 원격보다 1커밋 뒤) ·
#             upstream/main = C2(미리 준비한 원격 추적 ref) · pr-<N> = P(Step 0.5 가 만들었을 ref)
#   C0  루트 커밋 — SHA 앞 4자리가 숫자다(고정 날짜 · 메시지 소금으로 고른다 → 실행마다 같다). main 의 조상
#   X   C0 위 곁가지 — SHA 앞 4자리가 숫자인 둘째 커밋(main 의 조상 아님) · 50줄 추가
#   P   C2 위 PR head — 수정 +2 −1 · 삭제(공백 경로) −3 · 개명+수정 +1 −1 · 순수 개명 · 바이너리 추가 → +3 −5
#       (setup 이 `git diff --numstat C2 P` 합과 대조한다 — 바이너리 `-` 행 · 개명 `=>` 행이 있어야 한다)
# 셀 (--cells numstat):
#   numstat-sha-ancestor   PR 번호 = C0 접두. 기준 gather 의 `git diff --numstat main...<N>` 은 exit 0 · 0바이트(F-135 의 `+0 −0`)
#   numstat-sha-inflated   PR 번호 = X 접두. 기준은 C0..X 범위(+50)를 PR 변경량으로 보고한다(F-350)
#   numstat-meta-mismatch  PR 메타 additions · deletions 가 patch 와 다르다 → GATHER-WARN(F-350 ②). 번호는 충돌 없는 것 —
#                          기준도 합은 맞으므로 이 셀의 기준 실패는 경고 부재 하나로 갈린다
#   numstat-unresolved     대조군 — PR 번호가 어떤 객체 접두도 아니다. 기준도 git 이 exit 128 → awk 폴백으로 통과한다
#                          (기준 실패의 원인이 'PR 번호의 SHA 해석'임을 가른다)
#   numstat-branch-binary-rename  브랜치 모드 회귀 — numstat 출처가 diff.patch 로 바뀌어도 합 = `git diff --numstat` 합(바이너리 · 개명)
# 셀 (--cells base) — F-240: PR 모드 base 는 로컬 존재와 무관하게 base 저장소 원격의 원격 추적 ref 다. PR 번호는 무충돌(N_U)
#   배치: bare 를 `…/base-owner/base-repo.git`(main = C2 · refs/pull/<N>/head = P) · `…/fork-owner/base-repo.git`(main = C1)
#         경로에 둔다 — base 저장소 판별이 원격 URL 의 마지막 두 경로 조각(owner/repo)이라서다. 클론마다 로컬 main = C1(stale) · pr-<N> = P
#   base-stale-local             upstream = base 저장소. 로컬 main(C1)이 있어도 upstream/main(C2)을 고른다 — base/ 원본 · merge-base 가
#                                diff.patch 의 기준과 같다(`git diff <merge-base> pr-<N>` = diff.patch). 기준은 로컬 main 을 써 FAIL
#   base-upstream-not-base-repo  upstream = 멈춘 fork(C1) · origin = base 저장소(C2). PR url 과 URL 이 맞는 origin 을 고른다 —
#                                이름 순(upstream → origin) 만 보는 구현은 upstream/main(C1)을 골라 FAIL
#   base-tracking-stale          base 저장소 원격의 추적 ref 가 원격보다 1커밋 뒤(C1 · 원격 C2 = baseRefOid). 그 ref 를 그대로 쓰고
#                                GATHER-WARN stale(두 sha7) · fetch 0(ref 전체 불변) · ls-remote 대조 '원격보다 뒤' 줄도 함께 난다
#   base-no-match-fallback       PR url 이 어느 원격과도 안 맞는다 → GATHER-NOTE '기준 저장소 대조 실패' + upstream → origin 순회(upstream/main)
#   base-prefixed-remote         `--base upstream/main`(원격 추적 ref 그대로) · 추적 ref 가 1커밋 뒤. 원격을 다시 고르지 않고 사실과 다른
#                                NOTE('upstream/upstream/main 미fetch' · '어느 원격에도') 없이, 브랜치 이름으로 오프라인 신선도를 잰다(GATHER-WARN stale)
# 셀 (--cells freshness) — F-414: 낡은 base · head · 원격 규칙. base 묶음의 bare 2개 · 클론 배치를 함께 쓴다
#   stale-in-surface     base 추적 ref 가 baseRefOid 보다 뒤(clone-stale) → review-surface.md 머리에 '⛔ PR base 팁 불일치'(두 sha7).
#                        대조군: 신선한 클론(clone-up)에선 그 줄이 없다
#   stale-in-behavior    같은 실행의 base-behavior.md 머리에도 같은 줄 — 표준 오류 경고만으로는 산출물을 읽는 렌즈에 닿지 않는다
#   head-mismatch-stops  headRefOid ≠ 로컬 pr-<N> → gather exit 6 · 'headRefOid' 사유 · WORK_DIR 산출물 0
#   remote-rule-aligned  upstream = 멈춘 fork(refs/pull 없음) · origin = base 저장소. fetch_pr_refs.sh 가 PR url 과 맞는 origin 에서
#                        pr-<N> · origin/main 을 받는다 — 이름 순(upstream 먼저)이면 fork 에서 pull/<N>/head 를 못 받아 FAIL
#   head-refspec-forced  pr-<N> 을 P 의 조상이 아닌 X 로 돌려놓고 --remote origin 으로 다시 받는다 → pr-<N> = P(force-push 반영).
#                        `+` 없는 refspec 은 non-fast-forward 거부로 FAIL
# 끝 — 고른 묶음의 기대 셀 집합(expect_of)과 실제로 판정한 셀(RAN)이 정확히 같아야 한다. 셀 블록을 지운 사본은 1(F-408)
# 셀 (--cells shim-fields) — I6: shim 은 gh 2.87.3 `pr view --json` 실제 필드만 받는다
#   shim-fields-real     실제 필드 url · baseRefOid 를 고정 응답 그대로 낸다(--json · -q 둘 다)
#   shim-fields-unknown  실재하지 않는 필드는 실 gh 문구(`Unknown JSON field`)로 거부한다
#   shim-fields-absent   실재 필드라도 고정 응답에 없으면 지어내지 않고 거부한다
#   shim-fields-gather   gather 의 실제 `--json` 요청이 url · baseRefOid 를 포함하고 shim 이 하나도 거부하지 않는다
# 셀 (--cells threads) — F-085: 기존 스레드 수집(existing-threads.json) · 리뷰 대상(target.json). 다른 묶음은 빈 페이지 1개를 기본 응답으로 받는다
#   existing-threads-ok             코멘트 2 · 리뷰 1 → status ok · 정규형 키 · user = login · target.json = {pr, pr-<N>, headRefOid}
#   existing-threads-unavailable    pulls/comments 응답이 없다(shim 거부) → gather exit 0 · status unavailable · GATHER-WARN · comments 0
#   existing-threads-paginate       2페이지 · 겹친 id 1 → 평탄화 · id 로 중복 제거(3건)
#   existing-threads-midpage-fail   첫 페이지만 내고 exit 1 → 부분 결과를 버린다(status unavailable · comments 0)
#   f1257-refetch-reads-head        PR 머리가 옮겨진 뒤의 --threads-only → 파일의 headRefOid = 지금 머리 · 리뷰 대상과 다르다는 줄(같으면 0줄)
#   threads-refresh-delta           gather 뒤 코멘트 1 · 진행 중 봇 요약(codex-review-state status running)이 붙는다 → --threads-only exit 0 ·
#                                   existing-threads.json 만 바뀐다(코멘트 3 · fetchedAt · botRunning 1) · 새 코멘트 id 와 봇 진행 줄을 낸다 · diff.patch 그대로(F-910)
#   f999-recollect-fail-keeps-bytes 재수집 응답이 없다 → --threads-only exit 4 · curate/existing-threads.json 바이트 그대로(F-910 · F-999)
#   f999-threads-under-curate       수집이 스레드를 curate/existing-threads.json 에 쓰고 작업 폴더 바로 아래 옛 파일을 지운다(F-999)
#   f997-repo-flag-both-calls       같은 수집의 gh pr view 두 호출(reviews · statusCheckRollup)이 --repo base-owner/base-repo 를 싣는다(F-997)
#   f997-outside-cwd-threads-only   git 작업 트리 밖 cwd 에서 --threads-only exit 0 · curate/ 에만 쓴다(shim 은 --repo 없이 트리 밖이면 거부)
#   f999-consumer-prefers-curate    check_comment_worthy.threads_of · bots_line — 새 · 옛 자리에 다른 id 를 두면 새 자리를 읽는다
#   f999-consumer-legacy-fallback   옛 자리만 있으면 옛 자리를 읽는다
#   pr-head-tree                    PR 수집이 PR head 고정 트리를 WORK_DIR 밖에 만들고 pr-tree.txt 에 경로를 적는다 — 트리 = swarm-tree-<head> ·
#                                   파일 수 = git ls-tree -r <head>(diff 밖 파일까지) · f.txt = head 내용 · 조상 폴더에 CLAUDE.md · AGENTS.md 없음(F-785 · F-907)
#   pr-tree-rerun-removes-old       같은 WORK_DIR 재수집 → 앞 실행 트리 폴더를 지우고 새 트리를 적는다 · 트리 옆에 다른 파일이 있으면
#                                   swarm-tree-* 만 지우고 부모 · 옆 파일은 남긴다(pr-tree.txt 내용으로 넓게 지우지 않는다)
#   branch-head-tree                브랜치 모드도 트리를 만든다 — 폴더 이름의 '/' 는 '_'(fzprfeature_pr-*)
#   tree-rules-ancestor             TMPDIR 조상에 CLAUDE.md → pr-tree.txt 없음 · GATHER-NOTE · 만든 임시 폴더 정리 · exit 0(F-907)
# 셀 (--cells ci) — F-766: gather PR 모드가 evidence/ci-status.md(ci_status.py)를 쓴다. 다른 묶음의 고정 응답은 빈 rollup 을 낸다
#   배치: W = P 위에 .github/workflows 3개(CI: pull_request · Lint: [push, pull_request] · Deploy: push 만) — 배관 명령으로 만든다.
#         PR 번호 N_W(무충돌) · refs/pull/<N_W>/head = W · 클론 pr-<N_W> = W. rollup = CI 의 CheckRun(잡 이름 ≠ 워크플로 이름) + StatusContext
#   ci-gather-unrun          head 의 Lint 가 rollup 에 없다 → 첫 줄 '미실행 1 · 확인 불가 0 · cross-repo true' · Lint 줄 · Deploy 줄 없음 ·
#                            rollup 은 별도 `pr view --json statusCheckRollup,isCrossRepository` 호출(shim 거부 0)
#   ci-gather-evidence-kept  같은 실행 — Lead 가 먼저 둔 evidence/ 의 다른 파일이 그대로 남는다(이동 루프는 이름 통째 교체라 evidence/ 를 싣지 않는다)
#   ci-gather-no-workflows   head(P)에 .github/workflows 가 없다 → '확인 불가 1'('미실행 0' 의 깨끗한 꼴이 아니다) · GATHER-NOTE · exit 0
#   ci-gather-gh-fail        rollup 응답이 없다(shim 거부) → gather exit 0 · '확인 불가' · cross-repo unknown · GATHER-NOTE
#   ci-branch-clears-stale   브랜치 모드는 rollup 이 없다 — 같은 WORK_DIR 에 남은 옛 ci-status.md 를 지운다
#   rerun-clears-cross-results 같은 WORK_DIR 재수집 — 앞 실행의 gpt-crossmodel-result.json · gpt-da-result.json(+ sidecar)을 치운다 · 다른 파일은 그대로(GPT check P2)
#   ci-gather-ls-tree-fail   head 에 워크플로가 있는데 목록 읽기(git ls-tree)가 실패 → '확인 불가 1'(빈 기대 집합의 '미실행 0' 아님) · GATHER-NOTE · exit 0(F-780 m5)
# exit: 0 전건 통과 · 1 단언 실패(판정 줄 뒤에만) · 3 준비 실패(인자 · 도구 · 저장소 · 전제)
#   ⛔ 판정 줄 없이 끝나면(셸 오류 · 중간 종료) 1 이 아니라 3 으로 낸다 — 1 은 단언 실패만 뜻한다.
# usage: run.sh [--tree <플러그인 트리>] [--cells numstat,base,shim-fields,freshness,threads,ci]   (기본: 이 fixture 가 든 트리 · 전 셀 — health-check 는 인자 없이 부른다)
set -u

DONE=0 fail=0 TMP=""
finish() {
  local rc=$?
  [ -n "$TMP" ] && rm -rf "${TMP:?}"
  if [ "$rc" -ne 0 ] && [ "$rc" -ne 3 ] && [ "$DONE" -ne 1 ]; then
    echo "SETUP 판정 줄 없이 끝났다(exit $rc) — 단언 실패(1)가 아니라 준비 실패 3 으로 낸다"
    exit 3
  fi
  exit "$rc"
}
trap finish EXIT
setup_fail() { echo "SETUP $*"; exit 3; }

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)" || setup_fail "fixture 경로 해석 실패"
TREE="$(cd "$HERE/../../../.." && pwd)" || setup_fail "기본 트리 해석 실패"
ALL_GROUPS="numstat base shim-fields freshness threads ci"
CELLS="$(printf '%s' "$ALL_GROUPS" | tr ' ' ',')"   # ⛔ 쉼표로 잇는다 — want() 가 `,<묶음>,` 으로 찾는다(공백으로 이으면 인자 없는 실행이 0셀)
# 묶음마다 판정해야 하는 셀 — 끝에서 RAN 과 대조한다(원장 CHECK 는 exit 만 보므로 셀 하나를 지워도 통과하던 구멍 · F-408)
expect_of() {
  case "$1" in
    numstat) echo "numstat-sha-ancestor numstat-sha-inflated numstat-meta-mismatch numstat-unresolved numstat-branch-binary-rename" ;;
    base) echo "base-stale-local base-upstream-not-base-repo base-tracking-stale base-no-match-fallback base-prefixed-remote" ;;
    shim-fields) echo "shim-fields-real shim-fields-unknown shim-fields-absent shim-fields-gather" ;;
    freshness) echo "stale-in-surface stale-in-behavior head-mismatch-stops remote-rule-aligned head-refspec-forced" ;;
    threads) echo "existing-threads-ok existing-threads-unavailable existing-threads-paginate existing-threads-midpage-fail threads-refresh-delta f1257-refetch-reads-head f999-recollect-replaces-ids f999-recollect-fail-keeps-bytes f999-threads-under-curate f997-repo-flag-both-calls f997-outside-cwd-threads-only f999-consumer-prefers-curate f999-consumer-legacy-fallback pr-head-tree pr-tree-rerun-removes-old branch-head-tree tree-rules-ancestor" ;;
    ci) echo "ci-gather-unrun ci-gather-evidence-kept ci-gather-no-workflows ci-gather-gh-fail ci-branch-clears-stale ci-gather-ls-tree-fail rerun-clears-cross-results" ;;
  esac
}
while [ $# -gt 0 ]; do
  case "$1" in
    --tree) [ $# -ge 2 ] || setup_fail "--tree 에 경로가 없다"
            TREE="$(cd "$2" 2>/dev/null && pwd)" || setup_fail "--tree 경로 없음: $2"; shift 2 ;;
    --cells) [ $# -ge 2 ] || setup_fail "--cells 에 값이 없다"; CELLS="$2"; shift 2 ;;
    *) setup_fail "알 수 없는 인자: $1" ;;
  esac
done
for g in $(printf '%s' "$CELLS" | tr ',' ' '); do
  case " $ALL_GROUPS " in *" $g "*) ;; *) setup_fail "알 수 없는 셀 묶음: $g (지원: $ALL_GROUPS)" ;; esac
done
want() { case ",$CELLS," in *",$1,"*) return 0 ;; esac; return 1; }

for c in git python3 awk sed; do command -v "$c" >/dev/null 2>&1 || setup_fail "$c 부재"; done
GATHER="$TREE/skills/fz-peer-review/scripts/gather.sh"
FETCH="$TREE/skills/fz-peer-review/scripts/fetch_pr_refs.sh"
SHIM="$HERE/../_shim"
[ -f "$GATHER" ] || setup_fail "gather.sh 없음: $GATHER"
[ -f "$FETCH" ] || setup_fail "fetch_pr_refs.sh 없음: $FETCH"
[ -x "$SHIM/gh" ] || setup_fail "gh shim 없음(실행 불가): $SHIM/gh"
SHIM="$(cd "$SHIM" && pwd)"

TMP="$(mktemp -d "${TMPDIR:-/tmp}/fz-gather-pr-mode.XXXXXX")" || setup_fail "임시 폴더 실패"
mkdir -p "$TMP/home" "$TMP/t" "$TMP/cells" || setup_fail "임시 하위 폴더 실패"
: > "$TMP/gitconfig" || setup_fail "임시 gitconfig 실패"

# ── 격리 (EC-31) ─────────────────────────────────────────────
for v in $(env | sed -n 's/^\(GH_[A-Za-z0-9_]*\)=.*/\1/p'); do unset "$v"; done
unset GITHUB_TOKEN GITHUB_ENTERPRISE_TOKEN GIT_DIR GIT_WORK_TREE GIT_INDEX_FILE GIT_PREFIX GIT_OBJECT_DIRECTORY \
      GIT_ALTERNATE_OBJECT_DIRECTORIES GIT_CEILING_DIRECTORIES
PATH="$(dirname "$(python3 -c 'import sys;print(sys.executable)')"):$PATH"   # HOME 을 읽어 실물을 찾는 python3 대리 실행 파일이 아래 HOME 교체 뒤 깨지지 않게
export HOME="$TMP/home" GIT_CONFIG_GLOBAL="$TMP/gitconfig" GIT_CONFIG_NOSYSTEM=1 GIT_TERMINAL_PROMPT=0 \
       GIT_ALLOW_PROTOCOL=file TMPDIR="$TMP/t" PATH="$SHIM:$PATH"
export GIT_AUTHOR_NAME=f GIT_AUTHOR_EMAIL=f@f.f GIT_COMMITTER_NAME=f GIT_COMMITTER_EMAIL=f@f.f \
       GIT_AUTHOR_DATE="@1767225600 +0000" GIT_COMMITTER_DATE="@1767225600 +0000"
[ "$(command -v gh)" = "$SHIM/gh" ] || setup_fail "PATH 맨 앞 gh 가 shim 이 아니다: $(command -v gh)"
[ -z "$(env | sed -n '/^GH_/p')" ] || setup_fail "GH_* env 가 남았다"

g() { git -C "$1" "${@:2}"; }
SEED="$TMP/seed" BASEG="$TMP/base.git" FORKG="$TMP/fork.git" CL="$TMP/clone"

# $1=폴더 $2=트리 $3=부모(빈 값이면 루트) $4=소금 접두 $5=피할 접두 — SHA 앞 4자리가 숫자([1-9]…)인 커밋을 고른다
pick_numeric() {
  local i=0 c p
  while [ "$i" -lt 400 ]; do
    if [ -n "$3" ]; then c=$(printf '%s %d\n' "$4" "$i" | g "$1" commit-tree "$2" -p "$3") || return 1
    else c=$(printf '%s %d\n' "$4" "$i" | g "$1" commit-tree "$2") || return 1; fi
    p=${c:0:4}
    case "$p" in [1-9][0-9][0-9][0-9]) [ "$p" != "$5" ] && { echo "$c"; return 0; } ;; esac
    i=$((i + 1))
  done
  return 1
}

# ── setup: 시드 → base.git · fork.git → 클론 ──────────────────
{ git init -q -b main "$SEED" && mkdir -p "$SEED/Sources" "$SEED/old" "$SEED/docs"; } || setup_fail "시드 초기화 실패"
printf 'v1\nkeep\n' > "$SEED/f.txt"
printf 'final class LegacyCache {\n    var items: [String] = []\n}\n' > "$SEED/Sources/Legacy Cache.swift"
for i in 1 2 3 4 5 6 7 8 9 10; do printf 'name line %d\n' "$i"; done > "$SEED/old/name.txt"
for i in 1 2 3 4 5; do printf 'doc line %d\n' "$i"; done > "$SEED/docs/a.txt"
g "$SEED" add -A && T0=$(g "$SEED" write-tree) || setup_fail "C0 트리 실패"
C0=$(pick_numeric "$SEED" "$T0" "" "C0 seed" "") || setup_fail "숫자 접두 C0 를 400회 안에 못 골랐다"
N_A=${C0:0:4}
g "$SEED" update-ref refs/heads/main "$C0" || setup_fail "main=C0 실패"
{ printf 'c1\n' > "$SEED/c1.txt" && g "$SEED" add -A && g "$SEED" commit -qm C1; } || setup_fail "C1 실패"
C1=$(g "$SEED" rev-parse HEAD)
{ printf 'v2\nkeep\n' > "$SEED/f.txt" && g "$SEED" commit -qam C2; } || setup_fail "C2 실패"
C2=$(g "$SEED" rev-parse HEAD)
# X — C0 위 곁가지(50줄)
{ g "$SEED" checkout -q -b experiment "$C0" \
  && for i in $(seq 1 50); do printf 'legacy %d\n' "$i"; done > "$SEED/legacy.txt" \
  && g "$SEED" add -A; } || setup_fail "곁가지 준비 실패"
TX=$(g "$SEED" write-tree) || setup_fail "X 트리 실패"
X=$(pick_numeric "$SEED" "$TX" "$C0" "X seed" "$N_A") || setup_fail "숫자 접두 X 를 400회 안에 못 골랐다"
N_B=${X:0:4}
{ g "$SEED" update-ref refs/heads/experiment "$X" && g "$SEED" checkout -q main; } || setup_fail "곁가지 확정 실패"
# P — C2 위 PR head
{ g "$SEED" checkout -q -b pr main \
  && printf 'v3\nkeep\nadded\n' > "$SEED/f.txt" \
  && g "$SEED" rm -q "Sources/Legacy Cache.swift" \
  && mkdir -p "$SEED/new" && g "$SEED" mv old/name.txt new/name.txt \
  && sed -e 's/^name line 5$/name line five/' "$SEED/new/name.txt" > "$SEED/new/name.tmp" && mv "$SEED/new/name.tmp" "$SEED/new/name.txt" \
  && g "$SEED" mv docs/a.txt docs/b.txt \
  && mkdir -p "$SEED/assets" && printf 'PNG\000\001\002bin\000' > "$SEED/assets/logo.bin" \
  && g "$SEED" add -A && g "$SEED" commit -qm P; } || setup_fail "PR head 실패"
P=$(g "$SEED" rev-parse HEAD)
g "$SEED" diff "$C2" "$P" > "$TMP/pr.diff" || setup_fail "pr.diff 생성 실패"
ns=$(g "$SEED" diff --numstat "$C2" "$P") || setup_fail "git numstat 실패"
[ "$(printf '%s\n' "$ns" | awk -F'\t' '{a+=$1; d+=$2} END{print a+0, d+0}')" = "3 5" ] \
  || setup_fail "PR patch 합이 +3 −5 가 아니다(fixture 작성 오류): $(printf '%s' "$ns" | tr '\n\t' '; ')"
printf '%s\n' "$ns" | awk -F'\t' '$1=="-" && $2=="-"{b=1} $3 ~ /=>/{r=1} END{exit !(b && r)}' \
  || setup_fail "PR patch 에 바이너리 · 개명 행이 없다(전제 불성립): $(printf '%s' "$ns" | tr '\n\t' '; ')"

{ git init -q --bare -b main "$BASEG" && git init -q --bare -b main "$FORKG" \
  && g "$SEED" push -q "$BASEG" main experiment \
  && g "$SEED" push -q "$FORKG" "$C1:refs/heads/main"; } || setup_fail "bare 원격 준비 실패"
{ git clone -q -o upstream "$BASEG" "$CL" && g "$CL" remote add origin "$FORKG" && g "$CL" fetch -q origin; } \
  || setup_fail "클론 · fork 원격 실패"
# 충돌 없는 번호 — 클론의 어떤 객체 접두도 아닌 4자리(기준 git 은 exit 128 → 폴백)
N_U=""
for n in 9999 9998 9997 9996 9995 9994 9993 9992 9991 9990; do
  [ -z "$(g "$CL" rev-parse --disambiguate="$n" 2>/dev/null)" ] && { N_U=$n; break; }
done
[ -n "$N_U" ] || setup_fail "충돌 없는 PR 번호를 못 찾았다"
for n in "$N_A" "$N_B" "$N_U"; do
  g "$SEED" push -q "$BASEG" "$P:refs/pull/$n/head" && g "$CL" fetch -q upstream "refs/pull/$n/head:pr-$n" \
    || setup_fail "PR $n ref 준비 실패"
done
g "$CL" reset -q --hard "$C1" || setup_fail "로컬 main 을 stale(C1)로 되돌리기 실패"
# 전제 — 클론에서 N_A · N_B 가 각각 하나의 객체(커밋) 접두이고, 로컬 main 은 원격 추적 ref 보다 뒤다
[ "$(g "$CL" rev-parse --disambiguate="$N_A" 2>/dev/null)" = "$C0" ] || setup_fail "PR 번호 $N_A 가 C0 하나로 풀리지 않는다"
[ "$(g "$CL" rev-parse --disambiguate="$N_B" 2>/dev/null)" = "$X" ] || setup_fail "PR 번호 $N_B 가 X 하나로 풀리지 않는다"
[ -z "$(g "$CL" rev-parse --disambiguate="$N_U" 2>/dev/null)" ] || setup_fail "무충돌 PR 번호 $N_U 가 PR ref 준비 뒤 객체 접두가 됐다"
g "$CL" merge-base --is-ancestor "$C0" main && ! g "$CL" merge-base --is-ancestor "$X" main || setup_fail "C0 조상 · X 비조상 전제 불성립"
[ "$(g "$CL" rev-parse main)" = "$C1" ] && [ "$(g "$CL" rev-parse upstream/main)" = "$C2" ] && [ "$(g "$CL" rev-parse origin/main)" = "$C1" ] \
  || setup_fail "stale 로컬 · 원격 추적 ref 전제 불성립"
case "$(g "$CL" remote get-url upstream) $(g "$CL" remote get-url origin)" in
  /*" "/*) ;; *) setup_fail "원격 URL 이 로컬 경로가 아니다" ;;
esac
# shim 전제(I6) — 실재하지 않는 필드는 거부한다
mkdir -p "$TMP/cells/_probe" && printf '{}\n' > "$TMP/cells/_probe/pr.json"
FZ_GH_SHIM_DIR="$TMP/cells/_probe" FZ_GH_SHIM_PR=1 gh pr view 1 --json baseRepository >/dev/null 2>"$TMP/cells/_probe/err" \
  && setup_fail "shim 이 미지원 필드 baseRepository 를 받았다(I6)"
grep -q 'Unknown JSON field: "baseRepository"' "$TMP/cells/_probe/err" || setup_fail "shim 거부 문구가 실 gh 와 다르다"

echo "INFO  C0=${C0:0:10}(PR $N_A) · X=${X:0:10}(PR $N_B) · 무충돌 PR $N_U · main=${C1:0:7}(stale) · upstream/main=${C2:0:7} · P=${P:0:7}"
echo "INFO  gather: $GATHER"

RAN=""   # 실제로 판정한 셀 이름(판정 줄 `<셀>: …` 의 앞부분) — 끝 줄이 상수가 아니라 돈 셀을 찍는다(F-408)
ran() { case " $RAN " in *" ${1%%:*} "*) ;; *) RAN="${RAN:+$RAN }${1%%:*}" ;; esac; }
ok() { ran "$1"; echo "PASS  $1"; }
no() { ran "$1"; echo "FAIL  $1  — $2"; fail=$((fail + 1)); }
sum_of() { awk -F'\t' '{a+=$1; d+=$2} END{print a+0, d+0}' "$1" 2>/dev/null || echo "? ?"; }

# $1=셀 $2=PR 번호 $3=메타 additions $4=메타 deletions — 셀 폴더에 고정 응답을 쓰고 gather PR 모드를 부른다
run_pr() {
  D="$TMP/cells/$1"
  # PR_DIFF · HEAD_OID · CI_ROLLUP — ci 묶음이 다른 head(W)와 rollup 을 줄 자리(없으면 P · 빈 rollup)
  mkdir -p "$D" && cp "${PR_DIFF:-$TMP/pr.diff}" "$D/pr.diff" || setup_fail "$1 응답 폴더 실패"
  python3 - "$D/pr.json" "$2" "$3" "$4" "$C2" "${HEAD_OID:-$P}" "${CI_ROLLUP:-[]}" <<'PY' || setup_fail "$1 pr.json 실패"
import json, sys
out, n, add, dele, base_oid, head_oid = sys.argv[1], int(sys.argv[2]), int(sys.argv[3]), int(sys.argv[4]), sys.argv[5], sys.argv[6]
json.dump({
    "number": n, "title": "fixture PR %d" % n, "body": "fixture", "baseRefName": "main", "baseRefOid": base_oid,
    "headRefName": "feature/pr", "headRefOid": head_oid, "isCrossRepository": True, "statusCheckRollup": json.loads(sys.argv[7]),
    "headRepositoryOwner": {"login": "fork-owner"}, "url": "https://github.com/base-owner/base-repo/pull/%d" % n,
    "additions": add, "deletions": dele,
    "files": [
        {"path": "f.txt", "additions": 2, "deletions": 1},
        {"path": "Sources/Legacy Cache.swift", "additions": 0, "deletions": 3},
        {"path": "new/name.txt", "additions": 1, "deletions": 1},
        {"path": "docs/b.txt", "additions": 0, "deletions": 0},
        {"path": "assets/logo.bin", "additions": 0, "deletions": 0},
    ],
    "reviews": [], "comments": [], "latestReviews": [], "reviewDecision": "",
}, open(out, "w", encoding="utf-8"))
import os, re
_m = re.match(r"https?://[^/]+/([^/]+)/([^/]+)/pull/", "https://github.com/base-owner/base-repo/pull/%d" % n)
if _m:   # 기존 스레드 수집(F-085)의 기본 응답 — 빈 페이지 하나
    open(os.path.join(os.path.dirname(out), "api-repos-%s-%s-pulls-%d-comments.json" % (_m.group(1), _m.group(2), n)), "w").write("[[]]\n")
PY
  [ -n "${RUN_PR_HOOK:-}" ] && "$RUN_PR_HOOK" "$D"   # 셀 묶음이 기본 응답을 손볼 자리(threads)
  (cd "$CL" && FZ_GH_SHIM_DIR="$D" FZ_GH_SHIM_PR="$2" bash "$GATHER" --work-dir "$D/wd" --target "$2") > "$D/out" 2> "$D/err"
  RC=$?
}
assert_gather() {   # $1=셀 — exit 0 · numstat 합 · 완료 줄
  local c="$1" s
  [ "$RC" -eq 0 ] && ok "$c: gather exit 0" || no "$c: gather exit 0" "exit $RC · $(grep -m1 'GATHER-FAIL' "$D/err" | cut -c1-120)"
  s=$(sum_of "$D/wd/numstat.txt")
  if [ -s "$D/wd/numstat.txt" ] && [ "$s" = "3 5" ]; then ok "$c: numstat 합 = patch 계산값 +3 −5"
  else no "$c: numstat 합 = patch 계산값 +3 −5" "numstat.txt $(wc -c < "$D/wd/numstat.txt" 2>/dev/null | tr -d ' ')바이트 · 합 +${s% *} −${s#* }"; fi
  grep -q '^수집 완료 .* / +3 −5 / ' "$D/out" && ok "$c: 완료 줄 +3 −5" \
    || no "$c: 완료 줄 +3 −5" "$(grep -m1 '^수집 완료' "$D/out" | cut -c1-100)"
}
assert_paths() {   # $1=셀 — 삭제 파일 행이 실제 경로로 귀속된다(F-381 · awk 헤더 키잉)
  if awk -F'\t' '$3=="b/Sources/Legacy Cache.swift" && $1=="0" && $2=="3"{h=1} $3=="/dev/null"{n=1} END{exit !(h && !n)}' "$D/wd/numstat.txt" 2>/dev/null; then
    ok "$1: 삭제 파일 행 = 실제 경로 (b/Sources/Legacy Cache.swift 0 3 · '/dev/null' 행 없음)"
  else
    no "$1: 삭제 파일 행 = 실제 경로" "$(tr '\n\t' '; ' < "$D/wd/numstat.txt" 2>/dev/null | cut -c1-160)"
  fi
}
assert_no_warn() {
  if grep -q '^GATHER-WARN: numstat' "$D/err"; then no "$1: 메타 일치 — numstat GATHER-WARN 없음" "$(grep -m1 '^GATHER-WARN: numstat' "$D/err")"
  else ok "$1: 메타 일치 — numstat GATHER-WARN 없음"; fi
}
assert_shim() {
  if [ ! -s "$D/gh-calls.log" ]; then no "$1: gh shim 경유 (호출 ≥1 · 거부 0)" "shim 호출 0 — 다른 gh 로 샜거나 gh 를 안 불렀다"
  elif grep -q '^UNSUPPORTED' "$D/gh-calls.log"; then no "$1: gh shim 경유 (호출 ≥1 · 거부 0)" "$(grep -m1 '^UNSUPPORTED' "$D/gh-calls.log")"
  else ok "$1: gh shim 경유 (호출 $(grep -c '^CALL' "$D/gh-calls.log") · 거부 0)"; fi
}

if want numstat; then
  run_pr numstat-sha-ancestor "$N_A" 3 5
  assert_gather numstat-sha-ancestor; assert_paths numstat-sha-ancestor; assert_no_warn numstat-sha-ancestor; assert_shim numstat-sha-ancestor

  run_pr numstat-sha-inflated "$N_B" 3 5
  assert_gather numstat-sha-inflated; assert_paths numstat-sha-inflated; assert_no_warn numstat-sha-inflated; assert_shim numstat-sha-inflated

  run_pr numstat-meta-mismatch "$N_U" 99 1
  assert_gather numstat-meta-mismatch
  if grep -q '^GATHER-WARN: numstat(+3 −5) ≠ PR 메타(+99 −1)' "$D/err"; then ok "numstat-meta-mismatch: 메타 불일치 → GATHER-WARN (numstat +3 −5 · 메타 +99 −1)"
  else no "numstat-meta-mismatch: 메타 불일치 → GATHER-WARN" "경고 없음 · $(grep -m1 'GATHER-' "$D/err" | cut -c1-100)"; fi
  assert_shim numstat-meta-mismatch

  run_pr numstat-unresolved "$N_U" 3 5
  assert_gather numstat-unresolved; assert_no_warn numstat-unresolved; assert_shim numstat-unresolved

  # 브랜치 모드 — numstat 출처가 diff.patch(awk)로 바뀌어도 git 의 --numstat 과 합이 같다(바이너리 `-` · 개명 `=>`)
  D="$TMP/cells/numstat-branch-binary-rename"; mkdir -p "$D" || setup_fail "branch 셀 폴더 실패"
  g "$CL" branch -q -f feature/pr "$P" || setup_fail "feature/pr 브랜치 실패"
  bns=$(g "$CL" diff --numstat main...feature/pr) || setup_fail "브랜치 git numstat 실패"
  printf '%s\n' "$bns" | awk -F'\t' '$1=="-" && $2=="-"{b=1} $3 ~ /=>/{r=1} END{exit !(b && r)}' \
    || setup_fail "브랜치 diff 에 바이너리 · 개명 행이 없다(전제 불성립)"
  want_b=$(printf '%s\n' "$bns" | awk -F'\t' '{a+=$1; d+=$2} END{print a+0, d+0}')
  (cd "$CL" && bash "$GATHER" --work-dir "$D/wd" --target feature/pr --base main) > "$D/out" 2> "$D/err"
  RC=$?
  [ "$RC" -eq 0 ] && ok "numstat-branch-binary-rename: gather exit 0" \
    || no "numstat-branch-binary-rename: gather exit 0" "exit $RC · $(grep -m1 'GATHER-FAIL' "$D/err" | cut -c1-120)"
  s=$(sum_of "$D/wd/numstat.txt")
  [ "$s" = "$want_b" ] && ok "numstat-branch-binary-rename: numstat 합 = git diff --numstat 합 (+${s% *} −${s#* } · 바이너리 · 개명 포함)" \
    || no "numstat-branch-binary-rename: numstat 합 = git diff --numstat 합" "numstat +${s% *} −${s#* } · git +${want_b% *} −${want_b#* }"
fi

refs_of() { g "$1" for-each-ref --format='%(refname) %(objectname)'; }

if want base || want freshness; then
  # ── base 묶음 setup — owner/repo 꼴 경로의 bare 2개 · 클론 3개 (전부 준비 실패는 3) ──
  RB="$TMP/b/base-owner/base-repo.git" RF="$TMP/b/fork-owner/base-repo.git"
  { mkdir -p "$TMP/b/base-owner" "$TMP/b/fork-owner" \
    && git init -q --bare -b main "$RB" && git init -q --bare -b main "$RF" \
    && g "$SEED" push -q "$RB" "$C2:refs/heads/main" "$P:refs/pull/$N_U/head" \
    && g "$SEED" push -q "$RF" "$C1:refs/heads/main"; } || setup_fail "base 묶음 bare 원격 실패"
  # $1=클론 $2=upstream URL $3=origin URL $4=refs/pull 을 가진 원격 이름 — 로컬 main = C1(stale) · pr-<N> = P
  mk_clone() {
    git clone -q -o upstream "$2" "$1" && g "$1" remote add origin "$3" && g "$1" fetch -q origin \
      && g "$1" fetch -q "$4" "refs/pull/$N_U/head:pr-$N_U" && g "$1" reset -q --hard "$C1"
  }
  CU="$TMP/b/clone-up" CS="$TMP/b/clone-swap" CT="$TMP/b/clone-stale"
  mk_clone "$CU" "$RB" "$RF" upstream || setup_fail "클론 clone-up 실패"
  mk_clone "$CS" "$RF" "$RB" origin || setup_fail "클론 clone-swap 실패"
  { mk_clone "$CT" "$RB" "$RF" upstream && g "$CT" update-ref refs/remotes/upstream/main "$C1"; } || setup_fail "클론 clone-stale 실패"
  # 전제 — 원격 추적 ref 배치 · 로컬 stale · PR ref · 무충돌 번호 · 원격 URL 이 owner/repo 꼴 로컬 경로
  # $1=클론 $2=기대 upstream/main $3=기대 origin/main
  chk_clone() {
    [ "$(g "$1" rev-parse main)" = "$C1" ] && [ "$(g "$1" rev-parse "pr-$N_U")" = "$P" ] \
      && [ "$(g "$1" rev-parse upstream/main)" = "$2" ] && [ "$(g "$1" rev-parse origin/main)" = "$3" ] \
      && [ -z "$(g "$1" rev-parse --disambiguate="$N_U" 2>/dev/null)" ] || setup_fail "전제 불성립: $(basename "$1")"
  }
  chk_clone "$CU" "$C2" "$C1"; chk_clone "$CS" "$C1" "$C2"; chk_clone "$CT" "$C1" "$C1"
  case "$(g "$CU" remote get-url upstream) $(g "$CS" remote get-url origin) $(g "$CS" remote get-url upstream)" in
    /*/base-owner/base-repo.git" "/*/base-owner/base-repo.git" "/*/fork-owner/base-repo.git) ;;
    *) setup_fail "원격 URL 이 owner/repo 꼴 로컬 경로가 아니다" ;;
  esac
  [ "$(g "$CT" ls-remote --heads upstream main | awk '{print $1}')" = "$C2" ] || setup_fail "clone-stale 의 원격 main 이 C2 가 아니다"
  BASE_URL="https://github.com/base-owner/base-repo/pull/$N_U"

  # $1=셀 $2=클론 $3=PR url $4=baseRefOid [$5…=gather 추가 인자] — 고정 응답(메타 = patch 합 +3 −5)을 쓰고 그 클론에서 gather PR 모드를 부른다
  run_base() {
    D="$TMP/cells/$1" BCL="$2"
    mkdir -p "$D" && cp "$TMP/pr.diff" "$D/pr.diff" || setup_fail "$1 응답 폴더 실패"
    python3 - "$D/pr.json" "$N_U" "$3" "$4" "${HEAD_OID:-$P}" <<'PY' || setup_fail "$1 pr.json 실패"
import json, sys
out, n, url, base_oid, head_oid = sys.argv[1], int(sys.argv[2]), sys.argv[3], sys.argv[4], sys.argv[5]
json.dump({
    "number": n, "title": "fixture PR %d" % n, "body": "fixture", "baseRefName": "main", "baseRefOid": base_oid,
    "headRefName": "feature/pr", "headRefOid": head_oid, "isCrossRepository": True, "statusCheckRollup": [],
    "headRepositoryOwner": {"login": "fork-owner"}, "url": url, "additions": 3, "deletions": 5, "files": [],
    "reviews": [], "comments": [], "latestReviews": [], "reviewDecision": "",
}, open(out, "w", encoding="utf-8"))
import os, re
_m = re.match(r"https?://[^/]+/([^/]+)/([^/]+)/pull/", url)
if _m:   # 기존 스레드 수집(F-085)의 기본 응답 — 빈 페이지 하나
    open(os.path.join(os.path.dirname(out), "api-repos-%s-%s-pulls-%d-comments.json" % (_m.group(1), _m.group(2), n)), "w").write("[[]]\n")
PY
    REFS0=$(refs_of "$BCL") || setup_fail "$1 ref 목록 실패"
    (cd "$BCL" && FZ_GH_SHIM_DIR="$D" FZ_GH_SHIM_PR="$N_U" bash "$GATHER" --work-dir "$D/wd" --target "$N_U" "${@:5}") > "$D/out" 2> "$D/err"
    RC=$?
  }
  # $1=셀 $2=기대 base 이름 $3=기대 merge-base — exit 0 · base-behavior.md 의 선택 · base/ 원본이 그 merge-base 의 내용
  assert_base() {
    local c="$1" got mb n=0 bad="" old
    [ "$RC" -eq 0 ] && ok "$c: gather exit 0" || no "$c: gather exit 0" "exit $RC · $(grep -m1 'GATHER-FAIL' "$D/err" | cut -c1-120)"
    got=$(sed -n 's/^대상 base: `\([^`]*\)`.*/\1/p' "$D/wd/base-behavior.md" 2>/dev/null)
    mb=$(sed -n 's/^대상 base: `[^`]*` (merge-base `\([0-9a-f]*\)`).*/\1/p' "$D/wd/base-behavior.md" 2>/dev/null)
    BMB="$mb"
    [ "$got" = "$2" ] && [ "$mb" = "$3" ] && ok "$c: 선택 base = $2 (merge-base ${3:0:7})" \
      || no "$c: 선택 base = $2 (merge-base ${3:0:7})" "base-behavior.md 대상 base '${got:-없음}' · merge-base '${mb:0:7}'"
    while IFS= read -r old; do
      n=$((n + 1))
      g "$BCL" show "$3:$old" 2>/dev/null | cmp -s - "$D/wd/base/$old" || bad="${bad:+$bad · }$old"
    done < <(awk -F'\t' '$2 != "" {print $2}' "$D/wd/base-manifest.tsv" 2>/dev/null)
    if [ "$n" -gt 0 ] && [ -z "$bad" ]; then ok "$c: base/ 원본 ${n}개 = ${3:0:7} 의 내용"
    else no "$c: base/ 원본 = ${3:0:7} 의 내용" "대상 ${n}개 · 다른 파일: ${bad:-없음} · base/f.txt=$(tr '\n' '|' < "$D/wd/base/f.txt" 2>/dev/null)"; fi
    # base-sha.txt — base/ 를 뜬 커밋 그 자체(F-037). Curate 검사기가 regression 근거 @sha 를 이것과 대조한다
    local bs; bs=$(cat "$D/wd/base-sha.txt" 2>/dev/null)
    [ "$bs" = "$3" ] && ok "$c: base-sha.txt = base/ 를 뜬 merge-base ${3:0:7}" || no "$c: base-sha.txt = base/ 를 뜬 merge-base ${3:0:7}" "base-sha.txt '${bs:0:12}'"
  }
  assert_diff_same_base() {   # base/ 를 뜬 merge-base 와 diff.patch(gh 계산)의 기준이 같다 — F-240 의 증상은 둘이 갈리는 것
    if [ -n "$BMB" ] && g "$BCL" diff "$BMB" "pr-$N_U" 2>/dev/null | cmp -s - "$D/wd/diff.patch"; then
      ok "$1: diff.patch = git diff <base/ 의 merge-base> pr-$N_U (기준 리비전 일치)"
    else
      no "$1: diff.patch = git diff <base/ 의 merge-base> pr-$N_U (기준 리비전 일치)" "merge-base '${BMB:0:7}' 로 계산한 diff 가 gh diff 와 다르다"
    fi
  }
  assert_no_stale_warn() {
    if grep -q '^GATHER-WARN: stale' "$D/err"; then no "$1: baseRefOid 일치 — stale GATHER-WARN 없음" "$(grep -m1 '^GATHER-WARN: stale' "$D/err" | cut -c1-120)"
    else ok "$1: baseRefOid 일치 — stale GATHER-WARN 없음"; fi
  }
  assert_refs_same() {   # gather 는 fetch 하지 않는다 — ref 전체(이름 · 객체)가 전후 같다
    [ "$(refs_of "$BCL")" = "$REFS0" ] && ok "$1: gather 전후 ref 전체 불변 (fetch 0)" || no "$1: gather 전후 ref 전체 불변 (fetch 0)" "gather 가 ref 를 바꿨다"
  }
  assert_note() {   # $1=셀 $2=설명 $3=고정 문자열
    grep -F -q -- "$3" "$D/err" && ok "$1: $2" || no "$1: $2" "기대 '$3' · $(grep -m1 'GATHER-NOTE' "$D/err" | cut -c1-120)"
  }
fi

if want base; then
  run_base base-stale-local "$CU" "$BASE_URL" "$C2"
  assert_base base-stale-local upstream/main "$C2"; assert_diff_same_base base-stale-local
  assert_note base-stale-local "GATHER-NOTE — 기준 저장소 원격 upstream 선택" "원격 'upstream' 이 PR 기준 저장소(base-owner/base-repo)다"
  assert_no_stale_warn base-stale-local; assert_refs_same base-stale-local; assert_shim base-stale-local

  run_base base-upstream-not-base-repo "$CS" "$BASE_URL" "$C2"
  assert_base base-upstream-not-base-repo origin/main "$C2"; assert_diff_same_base base-upstream-not-base-repo
  assert_note base-upstream-not-base-repo "GATHER-NOTE — upstream 이 아니라 URL 이 맞는 origin 선택" "원격 'origin' 이 PR 기준 저장소(base-owner/base-repo)다"
  assert_no_stale_warn base-upstream-not-base-repo; assert_refs_same base-upstream-not-base-repo; assert_shim base-upstream-not-base-repo

  run_base base-tracking-stale "$CT" "$BASE_URL" "$C2"
  assert_base base-tracking-stale upstream/main "$C1"
  w=$(grep -m1 '^GATHER-WARN: stale' "$D/err")
  case "$w" in
    *"upstream/main"*"${C1:0:7}"*"${C2:0:7}"*) ok "base-tracking-stale: GATHER-WARN stale (upstream/main ${C1:0:7} ≠ baseRefOid ${C2:0:7})" ;;
    *) no "base-tracking-stale: GATHER-WARN stale (upstream/main ${C1:0:7} ≠ baseRefOid ${C2:0:7})" "${w:-경고 없음}" ;;
  esac
  assert_refs_same base-tracking-stale
  [ "$(cat "$D/wd/base-sha.txt" 2>/dev/null)" != "$C2" ] && ok "base-tracking-stale: base-sha.txt 는 baseRefOid(${C2:0:7})가 아니라 실제로 쓴 ${C1:0:7} — stale base 대조" \
    || no "base-tracking-stale: base-sha.txt ≠ baseRefOid" "base-sha.txt 가 baseRefOid 다 — 실제로 쓴 커밋을 적지 않았다"
  [ "$(g "$CT" rev-parse upstream/main)" = "$C1" ] && ok "base-tracking-stale: upstream/main = C1 그대로 (fetch 하지 않는다)" \
    || no "base-tracking-stale: upstream/main = C1 그대로" "$(g "$CT" rev-parse --short upstream/main)"
  line=$(grep -m1 '원격보다 뒤' "$D/wd/review-surface.md" 2>/dev/null)
  case "$line" in
    *"${C2:0:7}"*"${C1:0:7}"*) ok "base-tracking-stale: ls-remote 대조 공존 — review-surface.md '원격보다 뒤' (원격 ${C2:0:7} · 로컬 ${C1:0:7})" ;;
    *) no "base-tracking-stale: ls-remote 대조 공존 — review-surface.md '원격보다 뒤'" "${line:-줄 없음}" ;;
  esac
  assert_shim base-tracking-stale

  run_base base-no-match-fallback "$CU" "https://github.com/other-owner/other-repo/pull/$N_U" "$C2"
  assert_base base-no-match-fallback upstream/main "$C2"; assert_diff_same_base base-no-match-fallback
  assert_note base-no-match-fallback "GATHER-NOTE '기준 저장소 대조 실패' → upstream → origin 순회" "GATHER-NOTE: 기준 저장소 대조 실패"
  assert_no_stale_warn base-no-match-fallback; assert_refs_same base-no-match-fallback; assert_shim base-no-match-fallback

  run_base base-prefixed-remote "$CT" "$BASE_URL" "$C2" --base upstream/main
  assert_base base-prefixed-remote upstream/main "$C1"
  assert_note base-prefixed-remote "GATHER-NOTE — 원격 추적 ref 는 원격 선택 생략" "base 'upstream/main' 는 원격 추적 ref 다"
  if grep -qE 'upstream/upstream/main|어느 원격에도' "$D/err"; then
    no "base-prefixed-remote: 사실과 다른 NOTE 없음" "$(grep -m1 -E 'upstream/upstream/main|어느 원격에도' "$D/err" | cut -c1-120)"
  else
    ok "base-prefixed-remote: 사실과 다른 NOTE 없음 ('upstream/upstream/main 미fetch' · '어느 원격에도' 0줄)"
  fi
  w=$(grep -m1 '^GATHER-WARN: stale' "$D/err")
  case "$w" in
    *"upstream/main"*"${C1:0:7}"*"${C2:0:7}"*) ok "base-prefixed-remote: 브랜치 이름으로 오프라인 신선도 대조 — GATHER-WARN stale (${C1:0:7} ≠ ${C2:0:7})" ;;
    *) no "base-prefixed-remote: 브랜치 이름으로 오프라인 신선도 대조 — GATHER-WARN stale" "${w:-경고 없음}" ;;
  esac
  assert_refs_same base-prefixed-remote; assert_shim base-prefixed-remote
fi

if want freshness; then
  head_line() { awk 'NR>1 && NF{print; exit}' "$1" 2>/dev/null; }   # 제목 다음 첫 줄 — "머리에" 의 판정
  # 같은 실행(clone-stale: upstream/main = C1 · baseRefOid = C2)의 두 산출물
  run_base stale-in-surface "$CT" "$BASE_URL" "$C2"
  [ "$RC" -eq 0 ] && ok "stale-in-surface: gather exit 0 (headRefOid = pr-$N_U)" \
    || no "stale-in-surface: gather exit 0" "exit $RC · $(grep -m1 'GATHER-FAIL' "$D/err" | cut -c1-120)"
  for pair in "stale-in-surface review-surface.md" "stale-in-behavior base-behavior.md"; do
    c=${pair%% *} f=${pair#* } line=$(head_line "$D/wd/${pair#* }")
    case "$line" in
      "⛔ PR base 팁 불일치"*"${C1:0:7}"*"${C2:0:7}"*) ok "$c: $f 머리에 PR base 팁 불일치 (${C1:0:7} ≠ ${C2:0:7})" ;;
      *) no "$c: $f 머리에 PR base 팁 불일치" "${line:-줄 없음}" ;;
    esac
  done
  # 대조군 — 신선한 클론(upstream/main = C2 = baseRefOid)에선 그 줄이 없다(늘 찍는 구현을 가른다)
  run_base stale-control "$CU" "$BASE_URL" "$C2"
  for pair in "stale-in-surface review-surface.md" "stale-in-behavior base-behavior.md"; do
    c=${pair%% *} f=${pair#* }
    if [ "$RC" -eq 0 ] && [ -s "$D/wd/$f" ] && ! grep -q '팁 불일치' "$D/wd/$f"; then ok "$c: 대조군 — 신선한 base 면 $f 에 불일치 줄 없음"
    else no "$c: 대조군 — 신선한 base 면 $f 에 불일치 줄 없음" "exit $RC · $(grep -m1 '팁 불일치' "$D/wd/$f" 2>/dev/null | cut -c1-100)"; fi
  done

  HEAD_OID="$C2"   # PR 이 force-push 돼 headRefOid 가 바뀌었는데 로컬 pr-<N> 은 P 에 남은 배치
  run_base head-mismatch-stops "$CU" "$BASE_URL" "$C2"
  unset HEAD_OID
  if [ "$RC" -eq 6 ] && grep -q 'headRefOid' "$D/err" && [ ! -e "$D/wd" ]; then
    ok "head-mismatch-stops: 로컬 pr-$N_U(${P:0:7}) ≠ headRefOid(${C2:0:7}) → exit 6 · 산출물 0"
  else
    no "head-mismatch-stops: 낡은 head → exit 6 · 산출물 0" "exit $RC · wd $([ -e "$D/wd" ] && echo 있음 || echo 없음) · $(grep -m1 'GATHER-' "$D/err" | cut -c1-120)"
  fi
  assert_shim head-mismatch-stops

  # clone-remote — upstream = 멈춘 fork(refs/pull 없음) · origin = base 저장소. pr-<N> 없음 · origin/main 을 C1 로 돌려 fetch 를 드러낸다
  CR="$TMP/b/clone-remote"
  { mk_clone "$CR" "$RF" "$RB" origin && g "$CR" update-ref -d "refs/heads/pr-$N_U" && g "$CR" update-ref refs/remotes/origin/main "$C1"; } \
    || setup_fail "클론 clone-remote 실패"
  [ -z "$(g "$CR" rev-parse --verify -q "refs/heads/pr-$N_U")" ] && [ "$(g "$CR" rev-parse origin/main)" = "$C1" ] \
    && [ "$(g "$CR" rev-parse upstream/main)" = "$C1" ] && [ -z "$(g "$CR" ls-remote upstream "refs/pull/$N_U/head")" ] \
    || setup_fail "전제 불성립: clone-remote"
  run_fetch() {   # $1=셀 [$2…=fetch_pr_refs 추가 인자] — 고정 응답(baseRefName · url · headRefOid)으로 clone-remote 에서 부른다
    D="$TMP/cells/$1"
    mkdir -p "$D" && python3 - "$D/pr.json" "$N_U" "$BASE_URL" "$P" <<'PY2' || setup_fail "$1 pr.json 실패"
import json, sys
json.dump({"number": int(sys.argv[2]), "baseRefName": "main", "url": sys.argv[3], "headRefOid": sys.argv[4]}, open(sys.argv[1], "w", encoding="utf-8"))
PY2
    (cd "$CR" && FZ_GH_SHIM_DIR="$D" FZ_GH_SHIM_PR="$N_U" bash "$FETCH" --target "$N_U" "${@:2}") > "$D/out" 2> "$D/err"
    RC=$?
  }
  run_fetch remote-rule-aligned
  if [ "$RC" -eq 0 ] && [ "$(g "$CR" rev-parse --verify -q "pr-$N_U")" = "$P" ] && [ "$(g "$CR" rev-parse origin/main)" = "$C2" ] \
     && [ "$(g "$CR" rev-parse upstream/main)" = "$C1" ]; then
    ok "remote-rule-aligned: PR url 과 맞는 origin 에서 받는다 (pr-$N_U = ${P:0:7} · origin/main ${C1:0:7} → ${C2:0:7} · upstream/main 불변)"
  else
    no "remote-rule-aligned: PR url 과 맞는 origin 에서 받는다" "exit $RC · pr-$N_U=$(g "$CR" rev-parse --short --verify -q "pr-$N_U" || echo 없음) · origin/main=$(g "$CR" rev-parse --short origin/main) · $(grep -m1 -E 'FETCH-|fatal' "$D/err" | cut -c1-120)"
  fi
  assert_shim remote-rule-aligned

  # 낡은 pr-<N> — P 의 조상이 아닌 커밋(C1 위 곁가지). 원격 선택과 무관하게 --remote origin 으로 refspec 만 가른다
  Y=$(printf 'stale head\n' | g "$CR" commit-tree "$C1^{tree}" -p "$C1") && g "$CR" update-ref "refs/heads/pr-$N_U" "$Y" \
    || setup_fail "pr-$N_U 을 낡은 커밋으로 되돌리기 실패"
  g "$CR" merge-base --is-ancestor "$Y" "$P" && setup_fail "전제 불성립: 낡은 pr-$N_U 이 P 의 조상이다(non-fast-forward 아님)"
  run_fetch head-refspec-forced --remote origin
  if [ "$RC" -eq 0 ] && [ "$(g "$CR" rev-parse "pr-$N_U")" = "$P" ]; then
    ok "head-refspec-forced: non-fast-forward pr-$N_U(${Y:0:7}) → ${P:0:7} 강제 갱신"
  else
    no "head-refspec-forced: non-fast-forward pr-$N_U → P 강제 갱신" "exit $RC · pr-$N_U=$(g "$CR" rev-parse --short "pr-$N_U") · $(grep -m1 -E 'rejected|FETCH-' "$D/err" | cut -c1-120)"
  fi
  assert_shim head-refspec-forced
fi

if want shim-fields; then
  # $1=셀 — 셀마다 응답 폴더를 따로 둔다(거부 셀의 UNSUPPORTED 기록이 다른 셀로 번지지 않게)
  shim_dir() {
    D="$TMP/cells/$1"
    mkdir -p "$D" && python3 - "$D/pr.json" "$N_U" "$C2" <<'PY' || setup_fail "$1 응답 폴더 실패"
import json, sys
json.dump({"number": int(sys.argv[2]), "baseRefName": "main", "baseRefOid": sys.argv[3],
           "url": "https://github.com/base-owner/base-repo/pull/%s" % sys.argv[2]}, open(sys.argv[1], "w", encoding="utf-8"))
PY
  }
  shim() { (cd "$CL" && FZ_GH_SHIM_DIR="$D" FZ_GH_SHIM_PR="$N_U" gh "$@"); }   # 작업 트리 안에서 — shim 은 --repo 없이 트리 밖이면 거부한다(F-997)

  shim_dir shim-fields-real
  out=$(shim pr view "$N_U" --json url,baseRefOid 2>"$D/err"); rc=$?
  q=$(shim pr view "$N_U" --json baseRefOid -q .baseRefOid 2>>"$D/err"); rcq=$?
  if [ "$rc" -eq 0 ] && [ "$rcq" -eq 0 ] && [ "$q" = "$C2" ] \
     && printf '%s' "$out" | python3 -c "import json,sys;d=json.load(sys.stdin);sys.exit(0 if d=={'url':'https://github.com/base-owner/base-repo/pull/$N_U','baseRefOid':'$C2'} else 1)"; then
    ok "shim-fields-real: url · baseRefOid 를 고정 응답 그대로 (--json · -q)"
  else
    no "shim-fields-real: url · baseRefOid 를 고정 응답 그대로 (--json · -q)" "exit $rc/$rcq · $(printf '%s' "$out" | cut -c1-100) · -q=$q · $(head -1 "$D/err")"
  fi
  grep -q '^UNSUPPORTED' "$D/gh-calls.log" && no "shim-fields-real: 실제 필드 요청 거부 0" "$(grep -m1 '^UNSUPPORTED' "$D/gh-calls.log")" \
    || ok "shim-fields-real: 실제 필드 요청 거부 0"

  shim_dir shim-fields-unknown
  shim pr view "$N_U" --json url,baseRepository >/dev/null 2>"$D/err"; rc=$?
  if [ "$rc" -ne 0 ] && grep -q '^Unknown JSON field: "baseRepository"' "$D/err" && grep -q '^UNSUPPORTED Unknown JSON field: "baseRepository"' "$D/gh-calls.log"; then
    ok "shim-fields-unknown: 실재하지 않는 필드 거부 (exit $rc · Unknown JSON field)"
  else
    no "shim-fields-unknown: 실재하지 않는 필드 거부" "exit $rc · $(head -1 "$D/err")"
  fi

  shim_dir shim-fields-absent
  shim pr view "$N_U" --json url,headRefOid >/dev/null 2>"$D/err"; rc=$?
  if [ "$rc" -ne 0 ] && grep -q '지어내지 않는다' "$D/err"; then ok "shim-fields-absent: 고정 응답에 없는 실재 필드는 지어내지 않고 거부 (exit $rc)"
  else no "shim-fields-absent: 고정 응답에 없는 실재 필드는 거부" "exit $rc · $(head -1 "$D/err")"; fi

  run_pr shim-fields-gather "$N_U" 3 5
  req=$(sed -n "s/^CALL pr view $N_U --json \([^ ]*\).*/\1/p" "$D/gh-calls.log" 2>/dev/null | head -1)
  case ",$req," in
    *,url,*) case ",$req," in *,baseRefOid,*) has=1 ;; *) has=0 ;; esac ;;
    *) has=0 ;;
  esac
  [ "$RC" -eq 0 ] && [ "$has" -eq 1 ] && ok "shim-fields-gather: gather --json 요청에 url · baseRefOid ($req)" \
    || no "shim-fields-gather: gather --json 요청에 url · baseRefOid" "exit $RC · 요청 '${req:-없음}'"
  assert_shim shim-fields-gather
fi

if want threads; then
  TH_SLUG="api-repos-base-owner-base-repo-pulls-$N_U-comments"
  th() { python3 -c "import json,sys;d=json.load(open(sys.argv[1]));print(eval(sys.argv[2]))" "$D/wd/curate/existing-threads.json" "$1" 2>/dev/null; }
  th_ok() {
    printf '%s\n' '[[{"id":11,"path":"f.txt","line":2,"original_line":2,"in_reply_to_id":null,"user":{"login":"rev"},"body":"b1","created_at":"t1","node_id":"x"},{"id":12,"path":"f.txt","line":3,"user":{"login":"bot"},"body":"b2"}]]' > "$1/$TH_SLUG.json"
    python3 - "$1/pr.json" <<'PY' || setup_fail "threads pr.json 손질 실패"
import json, sys
d = json.load(open(sys.argv[1], encoding="utf-8"))
d.update({"reviews": [{"id": "PRR_fixtureA", "author": {"login": "rev"}, "state": "COMMENTED", "body": "r1", "submittedAt": "t2"}], "reviewDecision": "REVIEW_REQUIRED"})
json.dump(d, open(sys.argv[1], "w", encoding="utf-8"))
PY
  }
  th_missing() { rm -f "$1/$TH_SLUG.json"; }
  th_pages() { printf '%s\n' '[[{"id":21,"path":"a"},{"id":22,"path":"a"}],[{"id":22,"path":"a"},{"id":23,"path":"b"}]]' > "$1/$TH_SLUG.json"; }
  th_midfail() { printf '%s' '[[{"id":31,"path":"a"}]' > "$1/$TH_SLUG.fail"; }

  RUN_PR_HOOK=th_ok; run_pr existing-threads-ok "$N_U" 3 5
  if [ "$RC" -eq 0 ] && [ "$(th 'd["status"]')" = "ok" ] && [ "$(th '[c["id"] for c in d["comments"]]')" = "[11, 12]" ] \
     && [ "$(th 'sorted(d["comments"][0])')" = "['body', 'created_at', 'id', 'in_reply_to_id', 'line', 'original_line', 'path', 'user']" ] \
     && [ "$(th 'd["comments"][0]["user"]')" = "rev" ] && [ "$(th '[r["id"] for r in d["reviews"]]')" = "['PRR_fixtureA']" ] && [ "$(th 'd["reviewDecision"]')" = "REVIEW_REQUIRED" ] \
     && python3 -c "import json,sys;t=json.load(open(sys.argv[1]));sys.exit(0 if t=={'kind':'pr','ref':'pr-$N_U','sha':'$P'} else 1)" "$D/wd/target.json"; then
    ok "existing-threads-ok: status ok · 코멘트 2(정규형 키 · user=login) · 리뷰 1 · target.json = pr · pr-$N_U · headRefOid"
  else
    no "existing-threads-ok: status ok · 정규형 · target.json" "exit $RC · $(head -c 200 "$D/wd/existing-threads.json" 2>/dev/null) · target $(cat "$D/wd/target.json" 2>/dev/null)"
  fi
  RUN_PR_HOOK=th_missing; run_pr existing-threads-unavailable "$N_U" 3 5
  if [ "$RC" -eq 0 ] && [ "$(th 'd["status"]')" = "unavailable" ] && [ "$(th 'len(d["comments"])')" = "0" ] && grep -q '^GATHER-WARN: existing-threads unavailable' "$D/err"; then
    ok "existing-threads-unavailable: 응답 없음 → gather exit 0 · status unavailable · GATHER-WARN · 코멘트 0"
  else
    no "existing-threads-unavailable: gather 계속 · unavailable" "exit $RC · $(th 'd') · $(grep -m1 GATHER-WARN "$D/err")"
  fi
  RUN_PR_HOOK=th_pages; run_pr existing-threads-paginate "$N_U" 3 5
  if [ "$RC" -eq 0 ] && [ "$(th 'd["status"]')" = "ok" ] && [ "$(th '[c["id"] for c in d["comments"]]')" = "[21, 22, 23]" ]; then
    ok "existing-threads-paginate: 2페이지 평탄화 · 겹친 id 22 중복 제거 → 3건"
  else
    no "existing-threads-paginate: 평탄화 · 중복 제거" "exit $RC · $(th '[c["id"] for c in d["comments"]]')"
  fi
  RUN_PR_HOOK=th_midfail; run_pr existing-threads-midpage-fail "$N_U" 3 5
  if [ "$RC" -eq 0 ] && [ "$(th 'd["status"]')" = "unavailable" ] && [ "$(th 'len(d["comments"])')" = "0" ]; then
    ok "existing-threads-midpage-fail: 중간 페이지 실패 → 부분 결과 버림 · status unavailable · 코멘트 0"
  else
    no "existing-threads-midpage-fail: 부분 결과 버림" "exit $RC · $(th 'd')"
  fi
  # F-910 — 같은 WORK_DIR 에 --threads-only. 첫 수집(th_ok) 뒤 응답에 코멘트 13 · 진행 중 봇 요약을 더한다
  RUN_PR_HOOK=th_ok; run_pr threads-refresh-delta "$N_U" 3 5
  cp "$D/wd/diff.patch" "$D/diff.before"
  printf '%s\n' '[[{"id":11,"path":"f.txt","line":2,"user":{"login":"rev"},"body":"b1"},{"id":12,"path":"f.txt","line":3,"user":{"login":"bot"},"body":"b2"},{"id":13,"path":"f.txt","line":1,"user":{"login":"late-bot"},"body":"b3"}]]' > "$D/$TH_SLUG.json"
  python3 - "$D/pr.json" <<'PY' || setup_fail "threads-refresh pr.json 손질 실패"
import json, sys
d = json.load(open(sys.argv[1], encoding="utf-8"))
d["comments"] = [{"id": "IC_fixtureB", "author": {"login": "codex-bot"}, "createdAt": "t3",
                  "body": '<!-- codex-review-state:v1 {"code_review":{"commit_sha":"x","status":"running"},"security_review":{"status":null}} -->'}]
json.dump(d, open(sys.argv[1], "w", encoding="utf-8"))
PY
  (cd "$CL" && FZ_GH_SHIM_DIR="$D" FZ_GH_SHIM_PR="$N_U" bash "$GATHER" --work-dir "$D/wd" --target "$N_U" --threads-only) > "$D/out2" 2> "$D/err2"
  RC=$?
  if [ "$RC" -eq 0 ] && [ "$(th '[c["id"] for c in d["comments"]]')" = "[11, 12, 13]" ] && [ -n "$(th 'd["fetchedAt"]')" ] \
     && [ "$(th '[b["state"] for b in d["botRunning"]]')" = "['code_review status=running']" ] \
     && [ "$(th '[c["id"] for c in d["conversation"]]')" = "['IC_fixtureB']" ] && grep -q '^  새 comments: 13 ' "$D/out2" && grep -q '봇 리뷰 진행 중 — codex-bot' "$D/out2" && cmp -s "$D/diff.before" "$D/wd/diff.patch"; then
    ok "threads-refresh-delta: --threads-only → 코멘트 3 · fetchedAt · botRunning(code_review running) · 새 코멘트 13 줄 · diff.patch 그대로"
  else
    no "threads-refresh-delta: 재수집 · 차이 · 봇 진행" "exit $RC · $(th '[c["id"] for c in d["comments"]]') · bot $(th 'd.get("botRunning")') · $(head -3 "$D/out2" | tr '\n' '|') $(head -2 "$D/err2")"
  fi
  # F-1257 — 재수집이 지금 PR 머리를 함께 받는다 · 리뷰 대상과 다르면 알린다(같으면 조용하다)
  t_sha="$(python3 -c 'import json,sys;print(json.load(open(sys.argv[1]))["sha"])' "$D/wd/target.json")"
  same_head="$(th 'd["headRefOid"]')"; quiet=$(grep -c 'PR 머리가 옮겨졌다' "$D/out2")
  python3 - "$D/pr.json" <<'PY' || setup_fail "f1257 pr.json 손질 실패"
import json, sys
d = json.load(open(sys.argv[1], encoding="utf-8"))
d["headRefOid"] = "f" * 40
json.dump(d, open(sys.argv[1], "w", encoding="utf-8"))
PY
  (cd "$CL" && FZ_GH_SHIM_DIR="$D" FZ_GH_SHIM_PR="$N_U" bash "$GATHER" --work-dir "$D/wd" --target "$N_U" --threads-only) > "$D/out2h" 2> "$D/err2h"
  RC=$?
  if [ "$RC" -eq 0 ] && [ "$same_head" = "$t_sha" ] && [ "$quiet" -eq 0 ] && [ "$(th 'd["headRefOid"]')" = "$(printf 'f%.0s' $(seq 40))" ] && grep -q "PR 머리가 옮겨졌다 — 리뷰 대상 ${t_sha:0:12} " "$D/out2h"; then
    ok "f1257-refetch-reads-head: --threads-only 가 지금 PR 머리를 싣는다 · 리뷰 대상과 다르면 알리고 같으면 조용하다"
  else
    no "f1257-refetch-reads-head: 머리 대조" "exit $RC · 같은 머리 $same_head · 대상 $t_sha · $(th 'd.get("headRefOid")') · $(tail -2 "$D/out2h" | tr '\n' '|')"
  fi
  # F-999(wave2 S17) — 재수집 응답이 옛 id 와 서로소여도 파일은 새 응답 그대로다(합치면 옛 11 · 12 · 13 이 남는다 — 위 셀은 상위집합이라 못 가린다)
  printf '%s\n' '[[{"id":21,"path":"f.txt","line":4,"user":{"login":"rev2"},"body":"b4"}]]' > "$D/$TH_SLUG.json"
  (cd "$CL" && FZ_GH_SHIM_DIR="$D" FZ_GH_SHIM_PR="$N_U" bash "$GATHER" --work-dir "$D/wd" --target "$N_U" --threads-only) > "$D/out2r" 2> "$D/err2r"
  RC=$?
  if [ "$RC" -eq 0 ] && [ "$(th '[c["id"] for c in d["comments"]]')" = "[21]" ] && grep -Eq '^  새 comments: 21( |$)' "$D/out2r"; then
    ok "f999-recollect-replaces-ids: 서로소 응답(21) 재수집 → 파일 코멘트 [21] 정확히 · 새 코멘트 21 줄"
  else
    no "f999-recollect-replaces-ids: 새 응답으로 교체" "exit $RC · $(th '[c["id"] for c in d["comments"]]') · $(head -3 "$D/out2r" | tr '\n' '|') $(head -2 "$D/err2r")"
  fi
  rm -f "$D/$TH_SLUG.json"; cp "$D/wd/curate/existing-threads.json" "$D/threads.before"
  (cd "$CL" && FZ_GH_SHIM_DIR="$D" FZ_GH_SHIM_PR="$N_U" bash "$GATHER" --work-dir "$D/wd" --target "$N_U" --threads-only) > "$D/out3" 2> "$D/err3"
  RC=$?
  if [ "$RC" -eq 4 ] && cmp -s "$D/threads.before" "$D/wd/curate/existing-threads.json" && grep -q 'GATHER-FAIL(4): 스레드 재수집 실패' "$D/err3" \
     && python3 -c "import json,re,sys;d=json.load(open(sys.argv[1]));sys.exit(not (re.fullmatch(r'\d{4}-\d\d-\d\dT[\d:]{8}Z',d['at']) and d['reason']))" "$D/wd/curate/threads-refetch-failed.json"; then
    ok "f999-recollect-fail-keeps-bytes: 응답 없음 → exit 4 · curate/existing-threads.json 바이트 그대로 · 실패 시각과 사유를 옆 파일에 남긴다(F-1243)"
  else
    no "f999-recollect-fail-keeps-bytes: exit 4 · 옛 파일 유지" "exit $RC · $(grep -m1 GATHER "$D/err3")"
  fi
  # F-999 · F-997 — 수집 자리(curate/) · 옛 자리 지움 · 두 gh pr view 호출의 --repo · 저장소 밖 cwd 의 --threads-only
  mkdir -p "$TMP/cells/f999-threads-under-curate/wd" "$TMP/nogit" \
    && printf '%s\n' '{"status":"ok","comments":[{"id":1}],"reviews":[]}' > "$TMP/cells/f999-threads-under-curate/wd/existing-threads.json" \
    || setup_fail "f999 옛 자리 준비 실패"
  (cd "$TMP/nogit" && git rev-parse --is-inside-work-tree >/dev/null 2>&1) && setup_fail "f997 — 임시 폴더가 git 작업 트리 안이다(저장소 밖 cwd 를 만들 수 없다)"
  RUN_PR_HOOK=th_ok; run_pr f999-threads-under-curate "$N_U" 3 5
  if [ "$RC" -eq 0 ] && [ "$(th 'd["status"]')" = ok ] && [ "$(th '[c["id"] for c in d["comments"]]')" = "[11, 12]" ] && [ ! -e "$D/wd/existing-threads.json" ]; then
    ok "f999-threads-under-curate: 수집 → curate/existing-threads.json(코멘트 11 · 12) · 작업 폴더 바로 아래 옛 파일 지움"
  else
    no "f999-threads-under-curate: curate/ 에 쓰고 옛 자리 지움" "exit $RC · curate $(th '[c["id"] for c in d["comments"]]') · 옛 자리 $([ -e "$D/wd/existing-threads.json" ] && echo 남음 || echo 없음)"
  fi
  rq="--repo base-owner/base-repo"
  if grep -qx "CALL pr view $N_U --json reviews,comments,latestReviews,reviewDecision,headRefOid $rq" "$D/gh-calls.log" \
     && grep -qx "CALL pr view $N_U --json statusCheckRollup,isCrossRepository $rq" "$D/gh-calls.log" && ! grep -q '^UNSUPPORTED' "$D/gh-calls.log"; then
    ok "f997-repo-flag-both-calls: gh pr view 두 호출(reviews · statusCheckRollup) 모두 $rq · 거부 0"
  else
    no "f997-repo-flag-both-calls: 두 호출의 --repo" "$(grep -E '^(CALL pr view|UNSUPPORTED)' "$D/gh-calls.log" | tr '\n' '|' | cut -c1-300)"
  fi
  (cd "$TMP/nogit" && FZ_GH_SHIM_DIR="$D" FZ_GH_SHIM_PR="$N_U" bash "$GATHER" --work-dir "$D/wd" --target "$N_U" --threads-only) > "$D/out2" 2> "$D/err2"
  RC=$?
  if [ "$RC" -eq 0 ] && [ "$(th 'd["status"]')" = ok ] && [ ! -e "$D/wd/existing-threads.json" ] && ! grep -q '^UNSUPPORTED' "$D/gh-calls.log"; then
    ok "f997-outside-cwd-threads-only: 저장소 밖 cwd 에서 --threads-only exit 0 · curate/ 에만 씀 · 거부 0"
  else
    no "f997-outside-cwd-threads-only: 저장소 밖 cwd exit 0" "exit $RC · $(grep -m1 -E 'GATHER|failed' "$D/err2") · $(grep -m1 '^UNSUPPORTED' "$D/gh-calls.log")"
  fi
  CW="$TMP/cells/f999-consumer"; mkdir -p "$CW/both/curate" "$CW/legacy" || setup_fail "f999 소비자 폴더 실패"
  python3 - "$TREE/scripts" "$CW" > "$CW/out" 2>&1 <<'PY'
import json, pathlib, sys
sys.path.insert(0, sys.argv[1])
import check_comment_worthy as ccw
b = pathlib.Path(sys.argv[2])
new = {"status": "ok", "comments": [{"id": 1, "path": "a", "line": 1}], "botRunning": [{"author": "new-bot", "state": "s"}]}
old = {"status": "ok", "comments": [{"id": 2, "path": "a", "line": 1}], "botRunning": [{"author": "old-bot", "state": "s"}]}
(b / "both/curate/existing-threads.json").write_text(json.dumps(new))
(b / "both/existing-threads.json").write_text(json.dumps(old))
(b / "legacy/existing-threads.json").write_text(json.dumps(old))
for k in ("both", "legacy"):
    th, _ = ccw.threads_of(b / k)
    bl = ccw.bots_line(b / k)
    print(k, [c["id"] for c in th or []], "new-bot" in bl, "old-bot" in bl)
PY
  if grep -qx 'both \[1\] True False' "$CW/out"; then ok "f999-consumer-prefers-curate: threads_of · bots_line — 새 · 옛 자리 둘 다 있으면 새 자리(id 1 · new-bot)"
  else no "f999-consumer-prefers-curate: 새 자리 먼저" "$(tr '\n' '|' < "$CW/out" | cut -c1-200)"; fi
  if grep -qx 'legacy \[2\] False True' "$CW/out"; then ok "f999-consumer-legacy-fallback: 옛 자리만 있으면 옛 자리(id 2 · old-bot)"
  else no "f999-consumer-legacy-fallback: 옛 자리 대체" "$(tr '\n' '|' < "$CW/out" | cut -c1-200)"; fi
  # F-785 · F-907 — 위 첫 수집이 만든 PR head 고정 트리
  RUN_PR_HOOK=""; run_pr pr-head-tree "$N_U" 3 5
  PT="$(head -1 "$D/wd/pr-tree.txt" 2>/dev/null)"; anc=""
  p="$PT"; while [ -n "$p" ] && [ "$p" != / ]; do p="$(dirname "$p")"; for r in CLAUDE.md AGENTS.md; do [ -f "$p/$r" ] && anc="$anc $p/$r"; done; done
  nt="$(g "$CL" ls-tree -r --name-only "$P" | wc -l | tr -d ' ')"; nf="-"; [ -n "$PT" ] && [ -d "$PT" ] && nf="$( (cd "$PT" && find . -type f | wc -l) | tr -d ' ')"   # 빈 경로면 cd 가 제자리에 남아 엉뚱한 폴더를 센다
  if [ "$RC" -eq 0 ] && [ "$(basename "$PT")" = "swarm-tree-$P" ] && [ "$nf" = "$nt" ] && [ "$(cat "$PT/f.txt" 2>/dev/null)" = "$(printf 'v3\nkeep\nadded')" ] \
     && case "$PT" in "$D/wd"/*) false ;; *) true ;; esac && [ -z "$anc" ]; then
    ok "pr-head-tree: pr-tree.txt = WORK_DIR 밖 swarm-tree-${P:0:7} · 파일 $nf = ls-tree $nt · 조상 규칙 문서 0"
  else
    no "pr-head-tree: PR head 고정 트리" "exit $RC · pr-tree '${PT}' · 파일 $nf/$nt · 조상 '${anc}' · $(grep -m1 'GATHER-NOTE: head' "$D/err")"
  fi
  # 같은 WORK_DIR 재수집 → 앞 트리 폴더가 지워지고 새 트리를 가리킨다
  (cd "$CL" && FZ_GH_SHIM_DIR="$D" FZ_GH_SHIM_PR="$N_U" bash "$GATHER" --work-dir "$D/wd" --target "$N_U") > "$D/out2" 2> "$D/err2"
  RC=$?; PT2="$(head -1 "$D/wd/pr-tree.txt" 2>/dev/null)"
  # 트리 옆에 다른 파일이 있으면(Lead 가 만든 공용 폴더) 트리 폴더만 지우고 부모 · 옆 파일은 남긴다
  rc1=$RC; d2=n; [ -n "$PT2" ] && [ -d "$PT2" ] && [ ! -e "$(dirname "$PT")" ] && d2=y; KEEP="$(dirname "$PT2")/keep.txt"; [ -n "$PT2" ] && : > "$KEEP"
  (cd "$CL" && FZ_GH_SHIM_DIR="$D" FZ_GH_SHIM_PR="$N_U" bash "$GATHER" --work-dir "$D/wd" --target "$N_U") > "$D/out3" 2> "$D/err3"
  RC=$?
  if [ "$rc1" -eq 0 ] && [ "$RC" -eq 0 ] && [ -n "$PT" ] && [ "$d2" = y ] && [ "$PT2" != "$PT" ] && [ ! -e "$PT2" ] && [ -f "$KEEP" ]; then
    ok "pr-tree-rerun-removes-old: 재수집 → 앞 트리 폴더 제거 · 새 트리 · 옆 파일 있는 부모는 트리만 지운다"
  else
    no "pr-tree-rerun-removes-old: 앞 트리 제거" "exit $rc1/$RC · 첫 재수집(앞 부모 제거 · 새 트리) $d2 · 새 '${PT2}' 남음=$([ -e "$PT2" ] && echo y || echo n) · keep $([ -f "$KEEP" ] && echo y || echo n)"
  fi
  # 브랜치 모드도 트리를 만든다(Tier 3 DA · Curate peer-da 가 같은 pr-tree.txt 를 쓴다) · 이름의 '/' 는 '_'
  D="$TMP/cells/branch-head-tree"; mkdir -p "$D" && g "$CL" branch -q -f feature/pr "$P" || setup_fail "branch-head-tree 준비 실패"
  (cd "$CL" && bash "$GATHER" --work-dir "$D/wd" --target feature/pr --base main) > "$D/out" 2> "$D/err"
  RC=$?; PT="$(head -1 "$D/wd/pr-tree.txt" 2>/dev/null)"
  if [ "$RC" -eq 0 ] && [ "$(basename "$PT")" = "swarm-tree-$P" ] && [ -d "$PT" ] && case "$PT" in */fzprfeature_pr-*/swarm-tree-*) true ;; *) false ;; esac; then
    ok "branch-head-tree: 브랜치 모드 → pr-tree.txt = fzprfeature_pr-*/swarm-tree-${P:0:7}"
  else
    no "branch-head-tree: 브랜치 모드 트리" "exit $RC · pr-tree '${PT}' · $(grep -m1 'GATHER-NOTE: head' "$D/err")"
  fi
  # 임시 폴더 조상에 CLAUDE.md → 트리를 두지 않는다(GATHER-NOTE · pr-tree.txt 없음 · 만든 폴더 정리 · exit 0 — F-907)
  D="$TMP/cells/tree-rules-ancestor"; mkdir -p "$D/rt/t" && : > "$D/rt/CLAUDE.md" || setup_fail "tree-rules-ancestor 준비 실패"
  (cd "$CL" && TMPDIR="$D/rt/t" bash "$GATHER" --work-dir "$D/wd" --target feature/pr --base main) > "$D/out" 2> "$D/err"
  RC=$?
  if [ "$RC" -eq 0 ] && [ ! -e "$D/wd/pr-tree.txt" ] && grep -q 'GATHER-NOTE: head 고정 트리 없음 — 조상 폴더에 규칙 문서' "$D/err" && [ -z "$(ls -A "$D/rt/t")" ]; then
    ok "tree-rules-ancestor: 조상 CLAUDE.md → pr-tree.txt 없음 · GATHER-NOTE · 만든 폴더 정리"
  else
    no "tree-rules-ancestor: 조상 규칙 문서 거부" "exit $RC · pr-tree $([ -e "$D/wd/pr-tree.txt" ] && echo 있음 || echo 없음) · 남은 $(ls -A "$D/rt/t" | tr '\n' ' ') · $(grep -m1 'GATHER-NOTE: head' "$D/err")"
  fi
  RUN_PR_HOOK=""
fi

if want ci; then
  # ── ci 묶음 setup — W = P 위에 워크플로 3개. 배관 명령으로 만든다(SEED 의 index · 작업 트리 불변) · PR 번호 N_W ──
  blob() { printf '%s' "$1" | g "$SEED" hash-object -w --stdin; }
  WF_JOB=$'jobs:\n  build:\n    name: build (ubuntu)\n    runs-on: ubuntu-latest\n    steps:\n      - run: echo ok\n'
  { b_ci=$(blob $'name: CI\non: pull_request\n'"$WF_JOB") \
    && b_lint=$(blob $'name: Lint\non: [push, pull_request]\n'"$WF_JOB") \
    && b_dep=$(blob $'name: Deploy\non:\n  push:\n    branches: [main]\n'"$WF_JOB") \
    && t_wf=$(printf '100644 blob %s\tci.yml\n100644 blob %s\tdeploy.yml\n100644 blob %s\tlint.yml\n' "$b_ci" "$b_dep" "$b_lint" | g "$SEED" mktree) \
    && t_gh=$(printf '040000 tree %s\tworkflows\n' "$t_wf" | g "$SEED" mktree) \
    && t_w=$({ g "$SEED" ls-tree "$P" && printf '040000 tree %s\t.github\n' "$t_gh"; } | g "$SEED" mktree) \
    && W=$(printf 'W\n' | g "$SEED" commit-tree "$t_w" -p "$P"); } || setup_fail "W(워크플로 head) 준비 실패"
  N_W=""
  for n in 9989 9988 9987 9986 9985 9984 9983 9982 9981 9980; do
    [ "$n" != "$N_U" ] && [ -z "$(g "$CL" rev-parse --disambiguate="$n" 2>/dev/null)" ] && { N_W=$n; break; }
  done
  [ -n "$N_W" ] || setup_fail "ci 묶음의 충돌 없는 PR 번호를 못 찾았다"
  { g "$SEED" push -q "$BASEG" "$W:refs/pull/$N_W/head" && g "$CL" fetch -q upstream "refs/pull/$N_W/head:pr-$N_W"; } \
    || setup_fail "PR $N_W ref 준비 실패"
  g "$SEED" diff "$C2" "$W" > "$TMP/pr-w.diff" || setup_fail "pr-w.diff 생성 실패"
  ws=$(g "$SEED" diff --numstat "$C2" "$W" | awk -F'\t' '{a+=$1; d+=$2} END{print a+0, d+0}') || setup_fail "W numstat 실패"
  # 전제 — 워크플로는 W 에만 있다(P 에는 .github 가 없다)
  [ "$(g "$CL" cat-file -t "pr-$N_W:.github/workflows" 2>/dev/null)" = tree ] && ! g "$CL" cat-file -e "pr-$N_U:.github" 2>/dev/null \
    || setup_fail "전제 불성립: .github/workflows 가 W 에만 있어야 한다"
  ci_line() { head -1 "$D/wd/evidence/ci-status.md" 2>/dev/null; }
  ci_seed() { mkdir -p "$1/wd/evidence" && printf 'lead note\n' > "$1/wd/evidence/lead-note.md"; }   # Lead 가 먼저 채운 evidence/
  ci_norollup() {   # rollup 필드를 뺀다 — shim 이 그 요청을 거부한다(gh 실패 재생)
    python3 - "$1/pr.json" <<'PY' || setup_fail "rollup 없는 pr.json 실패"
import json, sys
d = json.load(open(sys.argv[1], encoding="utf-8"))
d.pop("statusCheckRollup", None)
json.dump(d, open(sys.argv[1], "w", encoding="utf-8"))
PY
  }

  # CI 는 돌았다(잡 이름 'build (ubuntu)' ≠ 워크플로 이름) · Lint 는 없다 · Deploy 는 push 전용 · StatusContext 는 대조 밖
  CI_ROLLUP='[{"__typename":"CheckRun","name":"build (ubuntu)","workflowName":"CI","status":"COMPLETED","conclusion":"SUCCESS"},{"__typename":"StatusContext","context":"ci/external","state":"SUCCESS"}]'
  PR_DIFF="$TMP/pr-w.diff" HEAD_OID="$W" RUN_PR_HOOK=ci_seed
  run_pr ci-gather-unrun "$N_W" "${ws% *}" "${ws#* }"
  unset PR_DIFF HEAD_OID CI_ROLLUP; RUN_PR_HOOK=""
  want_line="CI 신호: 미실행 1 · 확인 불가 0 · cross-repo true"
  if [ "$RC" -eq 0 ] && [ "$(ci_line)" = "$want_line" ] \
     && grep -qxF -- "- Lint (.github/workflows/lint.yml) — 미실행(사유 후보: fork · 경로 필터 · 조건)" "$D/wd/evidence/ci-status.md" \
     && ! grep -qE '^- (CI|Deploy) ' "$D/wd/evidence/ci-status.md" \
     && grep -qxF "CALL pr view $N_W --json statusCheckRollup,isCrossRepository --repo base-owner/base-repo" "$D/gh-calls.log"; then
    ok "ci-gather-unrun: head 의 Lint 가 rollup 에 없다 → '$want_line' · Lint 줄 · CI · Deploy 줄 없음 · rollup 은 별도 pr view 호출"
  else
    no "ci-gather-unrun: evidence/ci-status.md 에 미실행 Lint" "exit $RC · 첫 줄 '$(ci_line)' · $(grep -m1 'GATHER-' "$D/err" | cut -c1-100)"
  fi
  assert_shim ci-gather-unrun
  if [ "$RC" -eq 0 ] && [ "$(cat "$D/wd/evidence/lead-note.md" 2>/dev/null)" = "lead note" ] \
     && [ "$(ls -A "$D/wd/evidence" 2>/dev/null | LC_ALL=C sort | tr '\n' ' ')" = "ci-status.md lead-note.md " ]; then
    ok "ci-gather-evidence-kept: Lead 가 먼저 둔 evidence/lead-note.md 그대로 · evidence/ = ci-status.md · lead-note.md (임시 파일 0)"
  else
    no "ci-gather-evidence-kept: evidence/ 의 다른 파일 보존" "exit $RC · evidence/ = $(ls -A "$D/wd/evidence" 2>/dev/null | tr '\n' ' ')"
  fi

  run_pr ci-gather-no-workflows "$N_U" 3 5
  if [ "$RC" -eq 0 ] && [ "$(ci_line)" = "CI 신호: 미실행 0 · 확인 불가 1 · cross-repo true" ] \
     && grep -q '^- 워크플로 폴더 없음' "$D/wd/evidence/ci-status.md" && grep -q '^GATHER-NOTE: CI 신호 확인 불가' "$D/err"; then
    ok "ci-gather-no-workflows: head 에 워크플로 없음 → '확인 불가 1' · GATHER-NOTE · exit 0"
  else
    no "ci-gather-no-workflows: 확인 불가(미실행 0 아님)" "exit $RC · 첫 줄 '$(ci_line)' · $(grep -m1 'GATHER-NOTE: CI' "$D/err" | cut -c1-100)"
  fi
  assert_shim ci-gather-no-workflows

  RUN_PR_HOOK=ci_norollup; run_pr ci-gather-gh-fail "$N_U" 3 5; RUN_PR_HOOK=""
  first=$(ci_line)
  case "$first" in "CI 신호: 미실행 0 · 확인 불가 "[1-9]*" · cross-repo unknown") shape=1 ;; *) shape=0 ;; esac
  if [ "$RC" -eq 0 ] && [ "$shape" -eq 1 ] && grep -q '^GATHER-NOTE: gh pr view statusCheckRollup 실패' "$D/err" && [ -s "$D/wd/numstat.txt" ]; then
    ok "ci-gather-gh-fail: rollup 응답 없음 → gather exit 0 · '$first' · GATHER-NOTE"
  else
    no "ci-gather-gh-fail: gather 계속 · 확인 불가" "exit $RC · 첫 줄 '${first:-없음}' · $(grep -m1 'GATHER-' "$D/err" | cut -c1-100)"
  fi

  cur_seed() { mkdir -p "$1/wd" && for f in gpt-crossmodel-result.json gpt-da-result.json; do printf '{"challenges":[]}\n' > "$1/wd/$f" && printf 's\n' > "$1/wd/$f.session"; done \
    && printf 'GATE-FAIL(12): x\n' > "$1/wd/gpt-crossmodel.wrapper.log" && printf 'keep\n' > "$1/wd/review.json"; }   # 앞 실행의 Curate 결과 + Lead 산출(남아야 한다)
  RUN_PR_HOOK=cur_seed; run_pr rerun-clears-cross-results "$N_U" 3 5; RUN_PR_HOOK=""
  left=$(ls -A "$D/wd" 2>/dev/null | grep -E '^gpt-(crossmodel|da)[-.]' | tr '\n' ' ')
  if [ "$RC" -eq 0 ] && [ -z "$left" ] && [ "$(cat "$D/wd/review.json" 2>/dev/null)" = keep ]; then
    ok "rerun-clears-cross-results: 재수집이 앞 실행 교차 판정 결과 · sidecar · 실패 로그를 치운다 · review.json 은 그대로 · exit 0"
  else
    no "rerun-clears-cross-results: 앞 실행 결과 정리" "exit $RC · 남음 [${left}] · review.json '$(cat "$D/wd/review.json" 2>/dev/null)'"
  fi

  # git ls-tree 만 거부하는 래퍼(나머지는 진짜 git) — head 에 워크플로가 있어도 목록을 못 읽은 자리
  GW="$TMP/gitwrap"; REAL_GIT="$(command -v git)"
  { mkdir -p "$GW" && printf '#!/bin/sh\nfor a in "$@"; do [ "$a" = ls-tree ] && { echo "fatal: shim ls-tree" >&2; exit 128; }; done\nexec "%s" "$@"\n' "$REAL_GIT" > "$GW/git" \
    && chmod +x "$GW/git"; } || setup_fail "ci-gather-ls-tree-fail 래퍼 준비 실패"
  CI_ROLLUP='[]' PR_DIFF="$TMP/pr-w.diff" HEAD_OID="$W"; OLD_PATH="$PATH"; PATH="$GW:$PATH"
  run_pr ci-gather-ls-tree-fail "$N_W" "${ws% *}" "${ws#* }"
  PATH="$OLD_PATH"; unset PR_DIFF HEAD_OID CI_ROLLUP
  first=$(ci_line)
  case "$first" in "CI 신호: 미실행 0 · 확인 불가 "[1-9]*) shape=1 ;; *) shape=0 ;; esac
  if [ "$RC" -eq 0 ] && [ "$shape" -eq 1 ] && grep -q '^GATHER-NOTE: head 워크플로 목록 읽기 실패(git ls-tree)' "$D/err"; then
    ok "ci-gather-ls-tree-fail: 목록 읽기 실패 → '$first' · GATHER-NOTE · exit 0"
  else
    no "ci-gather-ls-tree-fail: 확인 불가(빈 기대 집합 아님)" "exit $RC · 첫 줄 '${first:-없음}' · $(grep -m1 'GATHER-' "$D/err" | cut -c1-100)"
  fi

  # 브랜치 모드 — rollup 이 없다. 같은 WORK_DIR 에 남은 옛 PR 실행의 ci-status.md 를 이번 결과로 남기지 않는다
  D="$TMP/cells/ci-branch-clears-stale"
  { mkdir -p "$D/wd/evidence" && printf 'CI 신호: 미실행 9 · 확인 불가 0 · cross-repo true\n' > "$D/wd/evidence/ci-status.md" \
    && g "$CL" branch -q -f feature/pr "$P"; } || setup_fail "ci-branch-clears-stale 준비 실패"
  (cd "$CL" && bash "$GATHER" --work-dir "$D/wd" --target feature/pr --base main) > "$D/out" 2> "$D/err"
  RC=$?
  if [ "$RC" -eq 0 ] && [ ! -e "$D/wd/evidence/ci-status.md" ]; then
    ok "ci-branch-clears-stale: 브랜치 모드 → 옛 evidence/ci-status.md 제거 · exit 0"
  else
    no "ci-branch-clears-stale: 옛 ci-status.md 제거" "exit $RC · $(head -1 "$D/wd/evidence/ci-status.md" 2>/dev/null)"
  fi
fi

[ -n "$RAN" ] || setup_fail "판정한 셀이 0개 — 셀 선택이 아무것도 고르지 않았다(통과로 읽지 않는다)"
want_set=$(for gr in $(printf '%s' "$CELLS" | tr ',' ' '); do expect_of "$gr"; done | tr ' ' '\n' | grep . | LC_ALL=C sort -u)
got_set=$(printf '%s\n' $RAN | LC_ALL=C sort -u)
if [ "$want_set" = "$got_set" ]; then
  echo "PASS  셀 집합: 판정한 셀 = 고른 묶음의 기대 셀 ($(printf '%s\n' "$want_set" | grep -c .)개)"
else
  echo "FAIL  셀 집합: 판정한 셀 ≠ 고른 묶음의 기대 셀  — 빠짐 [$(comm -23 <(printf '%s\n' "$want_set") <(printf '%s\n' "$got_set") | tr '\n' ' ')] · 남음 [$(comm -13 <(printf '%s\n' "$want_set") <(printf '%s\n' "$got_set") | tr '\n' ' ')]"
  fail=$((fail + 1))
fi
echo
echo "$fail 건 실패"
DONE=1
[ "$fail" -eq 0 ] || exit 1
echo "GATHER_PR_MODE_OK cells=$CELLS ran=$(printf '%s\n' $RAN | grep -c .)($RAN)"
