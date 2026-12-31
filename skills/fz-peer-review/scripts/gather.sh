#!/bin/bash
# diff-parse: hunk-state — base 목록 파서가 `in_hunk` 를 추적한다. 변경 규모 셈은
#   `numstat_fallback.awk` 에 위임(그쪽도 hunk-state).
# Gather 의 결정론 구간을 한 번에 수집한다 — Lead 의 순차 도구 호출을 줄인다.
#
# 왜 스크립트인가: 병목이 fan-out 이 아니라 **Lead 의 순차 작업**이라는 실측이 있다
# (agent 0콜 실행도 분 단위가 걸렸다). 렌즈에는 Bash 가 없으므로
# (`agent-team-guide.md` — 워크플로 워커의 1차 방어는 tools 허용 목록이다)
# 병렬화 대신 **Lead 쪽 호출 횟수**를 줄이는 것이 남은 레버다.
#
# ⛔ 이 스크립트가 하지 않는 것 — 판단이 필요한 수집:
#   · old-new-pairs   변경 *함수* 단위로 자르려면 언어 파싱이 필요하다
#   · producer-consumer / caller-analysis / convention-samples  심볼 탐색(Serena) 영역
#   · semantic-mapping  의미 대응은 사람·모델 판단
#   위 항목은 Lead 가 채운다. 스크립트는 **원재료**까지만 만든다.
#
# usage:
#   gather.sh --work-dir DIR --target (PR번호|브랜치) [--base BRANCH] [--pr N]   --pr = 코드 호스트를 조회하지 못해 브랜치(pr-N)로 받아 둔 PR 의 번호
#   gather.sh --work-dir DIR --target PR번호 --threads-only   기존 스레드만 다시 받아 curate/existing-threads.json 을 바꾸고 앞 판과의 차이를 낸다(F-910 ·
#             Curate 0단계 · 게시 직전). 실패면 exit 4 · 옛 파일을 그대로 둔다 — 다른 산출물은 건드리지 않는다
#
# ⛔ 깊이 인자를 받지 않는다. 이 스크립트는 깊이와 무관하게 **원재료만** 만들고,
#    무엇을 읽을지는 Lead 가 근거 표(modules/peer-review-tiers.md § 근거 표)로 고른다.
#
# exit: 0 성공 / 2 사용법 / 3 대상 해석 실패 / 4 수집 실패 / 5 base 원본 전건 실패 / 6 낡은 head(로컬 pr-N ≠ PR headRefOid)
#   ⛔ 5 는 산출물을 **남긴다** — diff 는 유효하고 origin 근거만 없다. 진행 여부는 호출자 판단.
#   ⛔ 6 은 남기지 않는다 — 다시 fetch 하면 풀리는 실패다.
#   ⛔ 실패 시 부분 산출물을 남기지 않는다 — 반쯤 찬 WORK_DIR 은 "수집했는데 없었다"로 오독된다.
set -uo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

die() {
  echo "GATHER-FAIL($1): $2" >&2
  [ -n "${STAGE_DIR:-}" ] && rm -rf "$STAGE_DIR"
  [ -n "${INCOMING:-}" ] && rm -rf "$INCOMING"
  exit "$1"
}

WORK_DIR="" TARGET="" BASE="" PR_NO="" THREADS_ONLY=false
while [ $# -gt 0 ]; do
  case "$1" in
    --work-dir) [ $# -ge 2 ] || die 2 "--work-dir 는 값이 필요하다"; WORK_DIR="$2"; shift 2 ;;
    --target)   [ $# -ge 2 ] || die 2 "--target 은 값이 필요하다";   TARGET="$2";   shift 2 ;;
    --base)     [ $# -ge 2 ] || die 2 "--base 는 값이 필요하다";     BASE="$2";     shift 2 ;;
    --pr)       [[ "${2:-}" =~ ^[0-9]+$ ]] || die 2 "--pr 은 PR 번호가 필요하다"; PR_NO="$2"; shift 2 ;;
    --threads-only) THREADS_ONLY=true; shift ;;
    *) die 2 "알 수 없는 인자: $1" ;;
  esac
done
[ -n "$WORK_DIR" ] || die 2 "--work-dir 필수"
[ -n "$TARGET" ]   || die 2 "--target 필수"

# ⛔ staging 에 모으고 마지막에 옮긴다. 중간 실패가 WORK_DIR 을 오염시키지 않는다.
STAGE_DIR="$(mktemp -d "${TMPDIR:-/tmp}/fz-gather.XXXXXX")" || die 4 "임시 디렉터리 생성 실패"

is_pr=false
[[ "$TARGET" =~ ^[0-9]+$ ]] && is_pr=true

# ── diff + 메타 ──────────────────────────────────────────────
if $THREADS_ONLY; then   # 스레드만 다시 센다(F-910) — owner/repo 는 앞 수집의 pr-meta.json 에서 읽는다
  $is_pr || die 2 "--threads-only 는 PR 번호 대상만 받는다"
  cp "$WORK_DIR/pr-meta.json" "$STAGE_DIR/pr-meta.json" 2>/dev/null || die 3 "--threads-only — ${WORK_DIR}/pr-meta.json 이 없다(gather 를 먼저 돌린다)"
elif $is_pr; then
  no_gh="fetch_pr_refs.sh --target ${TARGET} --base <base 브랜치> 로 받은 뒤 --target pr-${TARGET} --base <원격>/<base 브랜치> --pr ${TARGET} 로 다시 부른다"
  command -v gh >/dev/null 2>&1 || die 3 "PR 번호를 받았으나 gh 가 없다 — ${no_gh}"
  gh pr view "$TARGET" --json baseRefName,headRefName,title,body,additions,deletions,files,url,baseRefOid,headRefOid \
     > "$STAGE_DIR/pr-meta.json" 2>/dev/null || die 3 "PR $TARGET 조회 실패 — gh auth status 를 본다. 로그인할 수 없으면 ${no_gh}"
  BASE="${BASE:-$(python3 -c "import json,sys;print(json.load(open('$STAGE_DIR/pr-meta.json'))['baseRefName'])" 2>/dev/null)}"
  gh pr diff "$TARGET" > "$STAGE_DIR/diff.patch" 2>/dev/null || die 3 "PR $TARGET diff 실패"
  python3 - "$STAGE_DIR" <<'PY' || die 4 "requirements 생성 실패"
import json, sys, os
d = json.load(open(os.path.join(sys.argv[1], 'pr-meta.json')))
with open(os.path.join(sys.argv[1], 'requirements.md'), 'w', encoding='utf-8') as fh:
    fh.write("# 요구사항\n\n## 제목\n%s\n\n## 본문\n%s\n" % (d.get('title', ''), d.get('body') or '(없음)'))
PY
else
  if [ -z "$BASE" ]; then
    case "$TARGET" in
      feature/*) BASE="develop" ;;
      hotfix/*)  BASE="main" ;;
      *) die 3 "base 를 결정할 수 없다 — --base 로 지정하라 (⛔ 추측하지 않는다)" ;;
    esac
  fi
  git rev-parse --verify "$BASE" >/dev/null 2>&1 || die 3 "base '$BASE' 를 찾을 수 없다"
  # F-566 — 세 점 diff 는 merge-base 가 없으면 실패하는데 stderr 를 버려 'diff 실패' 만 남았다. 사유를 먼저 가른다
  git merge-base "$BASE" "$TARGET" >/dev/null 2>&1 \
    || die 3 "merge-base 없음 — '$BASE' 와 '$TARGET' 의 공통 조상을 찾지 못했다(이력 재작성 · 얕은 클론 · 다른 저장소) — --base 를 확인하라"
  git diff "${BASE}...${TARGET}" > "$STAGE_DIR/diff.patch" 2>/dev/null || die 3 "diff 실패"
  printf '# 요구사항\n\n(브랜치 입력 — PR 메타 없음. Lead 가 티켓에서 채운다)\n' > "$STAGE_DIR/requirements.md"
fi

# ── 기존 스레드 (F-085) · 리뷰 대상 (R3-004) ────────────────────
# existing-threads.json — PR 리뷰 코멘트(path · line) · 리뷰 · 대화 코멘트. 실패해도 gather 는 계속한다(status unavailable + GATHER-WARN) —
#   "스레드가 없다" 와 "못 읽었다" 를 가른다. `--paginate --slurp` 가 한 페이지라도 실패하면(exit≠0) 부분 결과를 버린다.
#   브랜치 대상은 status not-a-pr. Curate 검사기(scripts/check_comment_worthy.py)가 같은 path ±3줄 스레드와 대조한다
#   ⛔ 자리는 `curate/existing-threads.json` 이다(F-999) — Lead 가 Analyze(lead-findings 전)에 작업 폴더 바로 아래 산출물을 열 때
#      스레드 본문이 섞이지 않게. 옛 자리(작업 폴더 바로 아래)는 수집 · 재수집이 지운다. 소비자는 새 자리를 먼저 · 없으면 옛 자리를 읽는다
#   ⛔ `gh pr view` 는 `--repo` 를 싣는다(F-997) — 저장소 밖 cwd 에서 `--threads-only` 를 돌리면 gh 가 저장소를 못 정해 실패했다
# target.json — {kind: pr|branch, ref, sha} · 코드 호스트를 조회하지 못해 브랜치로 받아 둔 PR 이면 pr(번호 — `--pr`)도 적는다. 슬롯 검사기 · Curate 검사기가 Serena 트리 @sha · evidence @sha 를 이 sha 와 대조한다
TH_ERR=""
TH_AT="$(date -u +%Y-%m-%dT%H:%M:%SZ)"   # fetchedAt — 받기 직전에 잰다(F-910 · 재수집 판과 gather 판을 가른다)
if $is_pr; then
  OR="$(python3 -c "import json,re,sys;u=json.load(open(sys.argv[1])).get('url') or '';m=re.match(r'https?://[^/]+/([^/]+)/([^/]+)/pull/',u);print(m.group(1)+'/'+m.group(2) if m else '')" "$STAGE_DIR/pr-meta.json" 2>/dev/null)"
  if [ -z "$OR" ]; then
    TH_ERR="PR url 에서 owner/repo 를 읽지 못했다"
  elif ! gh api "repos/$OR/pulls/$TARGET/comments" --paginate --slurp > "$STAGE_DIR/.threads-comments.json" 2>/dev/null; then
    TH_ERR="gh api pulls/$TARGET/comments 실패 — 부분 페이지는 버린다"
  elif ! gh pr view "$TARGET" --json reviews,comments,latestReviews,reviewDecision,headRefOid --repo "$OR" > "$STAGE_DIR/.threads-reviews.json" 2>/dev/null; then
    TH_ERR="gh pr view reviews 실패"
  fi
fi
python3 - "$STAGE_DIR" "$is_pr" "$TH_ERR" "$TARGET" "$TH_AT" "$PR_NO" <<'PY' || die 4 "existing-threads · target 기록 실패"
import json, os, re, subprocess, sys
st, is_pr, err, target, at, pr_no = sys.argv[1], sys.argv[2] == "true", *sys.argv[3:]


def load(name):
    with open(os.path.join(st, name), encoding="utf-8") as fh:
        return json.load(fh)


def login(x):
    return (x or {}).get("login") if isinstance(x, dict) else None


def bot_running(rows):
    """봇 요약 댓글의 구조 표지가 아직 끝나지 않았다고 적은 것(F-910) — codex-review-state 의 status running · coderabbit-qa-agent-state 의
    terminal=false. 진행 중이면 스레드가 더 붙는다 — 렌더가 '스레드 대조 불완전' 줄을 그린다(check_comment_worthy.threads_of)"""
    out = []
    for x in rows:
        b = x.get("body") or ""
        for m in re.finditer(r"<!-- codex-review-state:v\d+ (\{.*?\}) -->", b, re.S):
            try:
                s = json.loads(m.group(1))
            except ValueError:
                continue
            out += [{"author": x.get("author"), "marker": "codex-review-state", "state": k + " status=running"}
                    for k, v in (s.items() if isinstance(s, dict) else ()) if isinstance(v, dict) and v.get("status") == "running"]
        if re.search(r"<!-- coderabbit-qa-agent-state [^>]*\bterminal=false\b", b):
            out.append({"author": x.get("author"), "marker": "coderabbit-qa-agent-state", "state": "terminal=false"})
    return out


if not is_pr:
    th = {"status": "not-a-pr", "comments": [], "reviews": [], "reviewDecision": None}
    r = subprocess.run(["git", "rev-parse", "--verify", target + "^{commit}"], capture_output=True, text=True)
    tgt = {"kind": "branch", "ref": target, "sha": r.stdout.strip() or None, **({"pr": int(pr_no)} if pr_no else {})}
else:
    tgt = {"kind": "pr", "ref": "pr-" + target, "sha": load("pr-meta.json").get("headRefOid")}
    th = None
    if not err:
        try:
            pages, rv = load(".threads-comments.json"), load(".threads-reviews.json")
            if not isinstance(pages, list):
                raise ValueError("pulls/comments 응답이 배열이 아니다")
            flat = [c for p in pages for c in p] if all(isinstance(p, list) for p in pages) else pages
            seen, comments = set(), []
            for c in flat:
                if isinstance(c, dict) and c.get("id") not in seen:
                    seen.add(c.get("id"))
                    row = {k: c.get(k) for k in ("id", "path", "line", "original_line", "in_reply_to_id")}
                    row.update({"user": login(c.get("user")), "body": c.get("body"), "created_at": c.get("created_at")})
                    comments.append(row)
            reviews = [{"id": x.get("id"), "author": login(x.get("author")), "state": x.get("state"), "body": x.get("body"), "submittedAt": x.get("submittedAt")}
                       for x in rv.get("reviews") or [] if isinstance(x, dict)]
            conversation = [{"id": x.get("id"), "author": login(x.get("author")), "body": x.get("body"), "createdAt": x.get("createdAt")}
                            for x in rv.get("comments") or [] if isinstance(x, dict)]
            th = {"status": "ok", "comments": comments, "reviews": reviews, "conversation": conversation, "reviewDecision": rv.get("reviewDecision"),
                  "fetchedAt": at, "botRunning": bot_running(conversation + reviews),
                  "headRefOid": rv.get("headRefOid")}   # 스레드를 받은 때의 PR 머리 — 리뷰 대상과 다르면 Curate 검사기가 거부한다(F-1257)
        except (OSError, ValueError, AttributeError, TypeError) as e:
            err = "응답 해석 실패 — " + type(e).__name__
    if th is None:
        th = {"status": "unavailable", "reason": err, "comments": [], "reviews": [], "reviewDecision": None, "fetchedAt": at}
        print("GATHER-WARN: existing-threads unavailable — %s (gather 는 계속한다 · Curate 는 스레드 대조 불가로 적는다)" % err, file=sys.stderr)
with open(os.path.join(st, "existing-threads.json"), "w", encoding="utf-8") as fh:
    json.dump(th, fh, ensure_ascii=False, indent=1)
with open(os.path.join(st, "target.json"), "w", encoding="utf-8") as fh:
    json.dump(tgt, fh, ensure_ascii=False)
PY
rm -f "$STAGE_DIR/.threads-comments.json" "$STAGE_DIR/.threads-reviews.json"
if $THREADS_ONLY; then   # 앞 판과 차이를 내고 성공일 때만 바꾼다 — 실패한 재수집이 옛 스레드를 '없음' 으로 덮지 않게
  TH_OLD="$WORK_DIR/curate/existing-threads.json"; [ -f "$TH_OLD" ] || TH_OLD="$WORK_DIR/existing-threads.json"   # F-999 — 옛 자리 판과도 차이를 낸다
  python3 - "$TH_OLD" "$STAGE_DIR/existing-threads.json" "$WORK_DIR/target.json" "$WORK_DIR/curate" <<'PY' || die 4 "스레드 재수집 실패 — 옛 existing-threads.json 을 그대로 둔다"
import json, os, sys
try:
    old = json.load(open(sys.argv[1], encoding="utf-8"))
except (OSError, ValueError):
    old = {}
new = json.load(open(sys.argv[2], encoding="utf-8"))
if new.get("status") != "ok":   # 스레드 파일은 그대로 두고 받으려다 실패했다는 기록만 옆에 남긴다 — Curate 검사기가 막지 않고 WARN 으로 드러낸다
    if os.path.isdir(sys.argv[4]):
        with open(os.path.join(sys.argv[4], "threads-refetch-failed.json"), "w", encoding="utf-8") as fh:
            json.dump({"at": new.get("fetchedAt"), "reason": new.get("reason")}, fh, ensure_ascii=False)
    sys.exit(1)
key = {"comments": lambda c: c.get("id"), "reviews": lambda r: (r.get("author"), r.get("submittedAt"), r.get("state")),
       "conversation": lambda c: (c.get("author"), c.get("createdAt"))}
print("스레드 재수집 — %s → %s · " % (old.get("fetchedAt") or "앞 판 시각 없음", new.get("fetchedAt"))
      + " · ".join("%s %d→%d" % (k, len(old.get(k) or []), len(new.get(k) or [])) for k in key))
for k, f in key.items():
    seen = {f(x) for x in old.get(k) or [] if isinstance(x, dict)}
    for x in new.get(k) or []:
        if f(x) not in seen:
            print("  새 %s: %s" % (k, " · ".join(str(x.get(n)) for n in ("id", "path", "line", "user", "author", "state", "submittedAt", "createdAt") if x.get(n) is not None)))
for b in new.get("botRunning") or []:
    print("  ⚠️ 봇 리뷰 진행 중 — %s %s %s" % (b.get("author"), b.get("marker"), b.get("state")))
try:
    want = json.load(open(sys.argv[3], encoding="utf-8")).get("sha")
except (OSError, ValueError, AttributeError):
    want = None
if want and new.get("headRefOid") and want != new["headRefOid"]:
    print("  ⚠️ PR 머리가 옮겨졌다 — 리뷰 대상 %s → 지금 %s · 카드를 쓰기 전에 retarget_review.py 로 대상을 옮길 수 있는지 본다" % (want[:12], new["headRefOid"][:12]))
PY
  mkdir -p "$WORK_DIR/curate" && cp "$STAGE_DIR/existing-threads.json" "$WORK_DIR/curate/.existing-threads.json.$$" \
    && mv "$WORK_DIR/curate/.existing-threads.json.$$" "$WORK_DIR/curate/existing-threads.json" \
    || { rm -f "$WORK_DIR/curate/.existing-threads.json.$$"; die 4 "curate/existing-threads.json 교체 실패"; }
  rm -f "$WORK_DIR/existing-threads.json" "$WORK_DIR/curate/threads-refetch-failed.json"   # F-999 — 옛 자리 · 앞 실패 기록
  rm -rf "$STAGE_DIR"
  exit 0
fi

[ -s "$STAGE_DIR/diff.patch" ] || die 4 "diff 가 비어 있다 — 대상이 맞는지 확인하라"

# ── base 원본 (origin 판정 근거) ──────────────────────────────
# ⛔ base 쪽 경로(`--- a/…`)를 읽는다. `+++ b/…` 는 두 경우에 **틀린다**:
#   · 삭제 파일은 `+++ /dev/null` 이라 목록에 아예 안 잡힌다 — 삭제가 핵심인 PR 에서
#     origin 판정의 근거가 통째로 빈다
#   · rename 은 새 경로가 base 에 없어 `git show` 가 조용히 실패한다
# ⛔ 경로를 평탄화하지 않는다. `/`→`_` 는 `a_b/c` 와 `a/b_c` 를 한 파일로 만든다.
#   디렉터리 구조를 그대로 미러링한다.
mkdir -p "$STAGE_DIR/base"
python3 - "$STAGE_DIR/diff.patch" > "$STAGE_DIR/base-manifest.tsv" <<'PY' || die 4 "diff 파싱 실패"
import ast, sys

def unquote(p):
    """core.quotePath 로 이스케이프된 경로를 되돌린다 (`"a/f\\303\\251o"`)."""
    if len(p) >= 2 and p.startswith('"') and p.endswith('"'):
        try:
            s = ast.literal_eval(p)
        except (ValueError, SyntaxError):
            return p[1:-1]
        try:
            return s.encode("latin-1").decode("utf-8")
        except (UnicodeEncodeError, UnicodeDecodeError):
            return s
    return p


def side_path(raw, side):
    p = unquote(raw.strip())
    if p == "/dev/null":
        return None
    return p[2:] if p.startswith(side + "/") else p


def safe(p):
    """base/ 밖으로 쓰지 못하게 막는다. git 경로는 리포 상대이지만 입력을 신뢰하지 않는다."""
    if not p or p.startswith("/"):
        return None
    return None if any(seg in ("..", "") for seg in p.split("/")) else p


def from_header(rest):
    """`---` 가 없는 블록(순수 rename·바이너리)용 휴리스틱.
    ⚠️ 공백이 든 경로는 모호하다 — 마지막 ` b/` 로 자른다."""
    if not (rest.startswith("a/") or rest.startswith('"a/')):
        return None
    idx = rest.rfind(" b/")
    if idx < 0:
        idx = rest.rfind(' "b/')
    return side_path(rest[:idx], "a") if idx >= 0 else None


entries, cur, in_hunk = [], None, False
with open(sys.argv[1], encoding="utf-8", errors="replace") as fh:
    for line in fh:
        line = line.rstrip("\n")
        if line.startswith("diff --git "):
            if cur:
                entries.append(cur)
            cur = {"old": None, "new": None, "status": "modified",
                   "header": line[len("diff --git "):]}
            in_hunk = False
            continue
        if cur is None:
            continue
        # ⛔ hunk 안의 `--- a/x` 는 `-- a/x` 를 **삭제한 소스 행**이다 (diff 를 담은 diff).
        #    상태를 안 보면 남의 파일 경로를 base 목록에 넣는다.
        if line.startswith("@@"):
            in_hunk = True
            continue
        if in_hunk:
            continue
        if line.startswith("new file mode"):
            cur["status"] = "added"
        elif line.startswith("deleted file mode"):
            cur["status"] = "deleted"
        elif line.startswith("rename from "):
            cur["old"] = line[len("rename from "):].strip()
            cur["status"] = "renamed"
        elif line.startswith("rename to "):
            cur["new"] = line[len("rename to "):].strip()
        elif line.startswith("--- "):
            cur["old"] = side_path(line[4:], "a")
        elif line.startswith("+++ "):
            cur["new"] = side_path(line[4:], "b")
if cur:
    entries.append(cur)

for e in entries:
    old = e["old"]
    if old is None and e["status"] != "added":
        old = from_header(e["header"])
    print("%s\t%s\t%s" % (e["status"], safe(old) or "", safe(e["new"]) or ""))   # 새 경로도 같은 가드 — head/ 스냅샷이 쓴다
PY

# ⛔ PR 경로의 `baseRefName` 은 **원격 브랜치 이름**이다. 로컬 같은 이름 브랜치는 체크아웃용이라 뒤처져 있거나
#    (F-240 실측: 로컬 `develop` 이 8커밋 뒤 → base/ 13파일이 diff(GitHub 이 계산한 merge-base)와 다른 리비전에서 떠졌다)
#    아예 없다(실측: `feature/x` 로컬 부재 → `git show` 25건 전부 실패 → base 원본 0/25).
#    그래서 로컬 존재와 무관하게 **base 저장소 원격의 원격 추적 ref** 를 먼저 쓴다.
#    base 저장소 = PR `url` 의 owner/repo(`gh pr view --json` 실제 필드). 원격 URL(`git remote get-url`)을 같은 꼴로
#    정규화해 맞는 원격을 고른다 — https · ssh · scp 꼴(`git@host:o/r`) · 로컬 경로 모두 마지막 두 경로 조각(소문자).
#    맞는 원격이 없으면 GATHER-NOTE 를 남기고 upstream → origin → 나머지 원격 순으로 찾는다. 어디에도 없으면 이름 그대로.
# ⛔ fetch 하지 않는다(아래 신선도 절과 같은 계약). 고른 ref 가 PR `baseRefOid` 와 다르면 GATHER-WARN 만 낸다 —
#    base/ · review-surface 는 그 ref 기준으로 모인다. 최신으로 모으려면 base 를 fetch 한 뒤 재수집한다.
#    회귀: tests/fixtures/peer-review/gather-pr-mode/ (--cells base,shim-fields)
#    원격 규칙(repo_key · remote_for_pr_url)은 `repo_key.sh` 한 곳에 둔다 — Step 0.5 의 fetch_pr_refs.sh 와 같은 원격을 고른다(F-414 ②).
. "$HERE/repo_key.sh" || die 4 "repo_key.sh 를 읽지 못했다: $HERE/repo_key.sh"
PR_STALE_LINE=""   # base 팁 불일치 — 표준 오류만으로는 산출물을 읽는 렌즈에 닿지 않는다(F-414 ①)
if $is_pr; then
  BASE_IN="$BASE" PR_BASE_NAME="" PR_URL="" PR_BASE_OID="" PR_HEAD_OID="" PR_REPO="" base_rem="" base_found="" pre_branch=""
  read -r PR_BASE_NAME PR_URL PR_BASE_OID PR_HEAD_OID < <(python3 -c "import json,sys;d=json.load(open(sys.argv[1]));print(*[d.get(k) or '-' for k in ('baseRefName','url','baseRefOid','headRefOid')])" "$STAGE_DIR/pr-meta.json" 2>/dev/null) || true
  case "$PR_URL" in */pull/[0-9]*) PR_REPO=$(repo_key "${PR_URL%/pull/*}") || PR_REPO="" ;; esac
  # --base 가 이미 `<원격>/<브랜치>` 꼴이고 그 원격 추적 ref 가 있으면 원격을 다시 고르지 않는다 — 신선도는 브랜치 이름으로 대조
  case "$BASE_IN" in
    */*) git remote get-url "${BASE_IN%%/*}" >/dev/null 2>&1 \
           && git rev-parse --verify -q "refs/remotes/${BASE_IN}" >/dev/null && pre_branch="${BASE_IN#*/}" ;;
  esac
  if [ -z "$pre_branch" ] && [ -n "$PR_REPO" ]; then
    base_rem=$(remote_for_pr_url "$PR_URL") || base_rem=""
  fi
  if [ -n "$pre_branch" ]; then
    echo "GATHER-NOTE: base '$BASE' 는 원격 추적 ref 다 — 원격 선택을 건너뛴다" >&2
  elif [ -n "$base_rem" ] && git rev-parse --verify "${base_rem}/${BASE}" >/dev/null 2>&1; then
    echo "GATHER-NOTE: base '$BASE' → '${base_rem}/${BASE}' 로 해석 — 원격 '${base_rem}' 이 PR 기준 저장소(${PR_REPO})다" >&2
    BASE="${base_rem}/${BASE}"
  else
    if [ -n "$base_rem" ]; then
      echo "GATHER-NOTE: 기준 저장소 원격 '${base_rem}' 에 '${base_rem}/${BASE}' 가 없다(미fetch) — upstream → origin 순으로 찾는다" >&2
    else
      echo "GATHER-NOTE: 기준 저장소 대조 실패 — PR url(${PR_REPO:-해석 불가})과 맞는 원격이 없다. upstream → origin 순으로 찾는다" >&2
    fi
    for rem in upstream origin $(git remote 2>/dev/null); do
      if git rev-parse --verify "${rem}/${BASE}" >/dev/null 2>&1; then
        echo "GATHER-NOTE: base '$BASE' → '${rem}/${BASE}' 로 해석" >&2
        BASE="${rem}/${BASE}" base_found=1
        break
      fi
    done
    [ -n "$base_found" ] || echo "GATHER-NOTE: 어느 원격에도 '<원격>/${BASE}' 가 없다 — '${BASE}' 를 그대로 쓴다(로컬이면 뒤처졌을 수 있다)" >&2
  fi
  # 신선도 — 고른 ref 의 팁을 PR 이 가리키는 base 팁(baseRefOid)과 대조한다. --base 로 다른 브랜치를 주면 대조하지 않는다
  #   (`<원격>/<브랜치>` 꼴은 브랜치 이름으로 본다)
  if [ "${pre_branch:-$BASE_IN}" = "$PR_BASE_NAME" ]; then
    if [[ "$PR_BASE_OID" =~ ^[0-9a-f]{40}([0-9a-f]{24})?$ ]]; then
      base_tip=$(git rev-parse --verify "${BASE}^{commit}" 2>/dev/null) || base_tip=""
      if [ -n "$base_tip" ] && [ "$base_tip" != "$PR_BASE_OID" ]; then
        echo "GATHER-WARN: stale base — '${BASE}'=${base_tip:0:7} ≠ PR baseRefOid ${PR_BASE_OID:0:7}. 마지막 fetch 뒤 base 가 움직였을 수 있다 — fetch 하지 않는다(base/ · review-surface 는 '${BASE}' 기준). 최신으로 모으려면 base 를 fetch 한 뒤 재수집하라" >&2
        PR_STALE_LINE="⛔ PR base 팁 불일치 — '${BASE}'=${base_tip:0:7} ≠ PR baseRefOid ${PR_BASE_OID:0:7}. 이 산출물은 '${BASE}' 기준으로 모였다 — base 를 fetch 한 뒤 재수집을 권한다."
      fi
    else
      echo "GATHER-NOTE: pr-meta.json 에 baseRefOid 가 없다 — base 팁 대조 생략" >&2
    fi
  fi
fi

# ── 변경 규모 ────────────────────────────────
# ⛔ numstat 의 **유일한 출처**는 diff.patch 다(PR · 브랜치 모두). `git diff --numstat "${BASE}...${TARGET}"` 를 쓰지 않는다 —
#    PR 경로의 TARGET 은 PR 번호이고 git 은 그것을 SHA 접두로 푼다: 조상 커밋이면 exit 0 · 0바이트(F-135 — 완료 줄 `+0 −0`),
#    다른 커밋이면 엉뚱한 범위(F-350 — 9파일 PR 이 1361파일). exit 0 이라 `||` 폴백도 돌지 않았다.
#    최종 BASE 해석(위 원격 접두) 뒤에 둔다(AE-34). 셈 규칙과 근거는 `numstat_fallback.awk` 안에.
#    회귀: tests/fixtures/peer-review/numstat-fallback/ · gather-pr-mode/ (--cells numstat)
awk -f "$HERE/numstat_fallback.awk" "$STAGE_DIR/diff.patch" > "$STAGE_DIR/numstat.txt" || die 4 "numstat 계산 실패"
# ⛔ PR 메타와 교차 대조한다(F-350) — 두 도구가 같은 PR 을 다르게 보면 둘 중 하나는 틀린 diff 다.
#    경고만 하고 진행한다(gh 응답 시점 · force-push 차이일 수 있다 — 판단은 읽는 사람에게).
if $is_pr; then
  ns_sum=$(awk -F'\t' '{a+=$1; d+=$2} END{print a+0, d+0}' "$STAGE_DIR/numstat.txt")
  meta_sum=$(python3 -c "import json,sys;d=json.load(open(sys.argv[1]));a,b=d.get('additions'),d.get('deletions');print('%d %d'%(a,b) if isinstance(a,int) and isinstance(b,int) else '')" "$STAGE_DIR/pr-meta.json" 2>/dev/null)
  if [ -z "$meta_sum" ]; then
    echo "GATHER-NOTE: pr-meta.json 에 additions·deletions 가 없다 — numstat 대조 생략" >&2
  elif [ "$meta_sum" != "$ns_sum" ]; then
    echo "GATHER-WARN: numstat(+${ns_sum% *} −${ns_sum#* }) ≠ PR 메타(+${meta_sum% *} −${meta_sum#* }) — diff.patch 와 gh 메타가 갈렸다. 완료 줄은 numstat 을 본다" >&2
  fi
fi

# ── base 신선도 (원격 대조) ──────────────────────────────────
# ⛔ `remote/branch` 로컬 ref 는 **마지막 fetch 시점**이지 원격의 현재가 아니다.
#    실측(F-089): 수십 커밋 stale 인 base 로 "0커밋 앞섬" 이 나왔다 — 리뷰 표면이 통째로 틀린다.
# ⛔ `git fetch` 는 하지 않는다. 로컬 ref 를 바꾸면 이미 뜬 diff 와 수집 대상이 어긋난다 —
#    대조만 하고 판단은 읽는 사람에게 넘긴다.
# ⚠️ 보조 검사다. ls-remote 실패(오프라인·권한)는 GATHER-NOTE 로 남기고 통과시킨다 —
#    fail-closed 로 만들면 네트워크 없는 환경에서 수집 자체가 죽는다.
#    `GIT_TERMINAL_PROMPT=0` 은 자격증명 프롬프트로 Gather 가 멈추는 것을 막는다.
BASE_STALE=0 BASE_REMOTE_SHA="" BASE_LOCAL_SHA=""
case "$BASE" in
  */*)
    base_rem="${BASE%%/*}"
    base_br="${BASE#*/}"
    if git config --get "remote.${base_rem}.url" >/dev/null 2>&1; then
      if ls_heads=$(GIT_TERMINAL_PROMPT=0 git ls-remote --heads "$base_rem" "$base_br" 2>/dev/null) && [ -n "$ls_heads" ]; then
        # ⛔ `--heads <패턴>` 은 `refs/heads/x/main` 도 물어온다 — 정확히 일치하는 ref 만 고른다.
        BASE_REMOTE_SHA=$(printf '%s\n' "$ls_heads" | awk -v r="refs/heads/$base_br" '$2==r{print $1; exit}')
        BASE_LOCAL_SHA=$(git rev-parse "$BASE" 2>/dev/null)
        if [ -n "$BASE_REMOTE_SHA" ] && [ -n "$BASE_LOCAL_SHA" ] && [ "$BASE_REMOTE_SHA" != "$BASE_LOCAL_SHA" ]; then
          BASE_STALE=1
        fi
      else
        echo "GATHER-NOTE: '${base_rem}' ls-remote 실패 — 원격 대조 생략" >&2
      fi
    fi
    ;;
esac

# `git diff A...B` 는 **merge-base** 기준이다. BASE 팁이 앞서 있으면 팁의 내용은
# diff 가 비교한 원본이 아니다 — 해석되는 경우에만 merge-base 로 바꾼다.
BASE_REF="$BASE"
HEAD_REF="$TARGET"
if $is_pr; then
  # PR 번호로는 로컬 head 를 알 수 없다. 스킬 Gather Step 0.5 가 만드는 `pr-{N}` 을 먼저 보고,
  # 없으면 fetch 된 `refs/pull/{N}/head` 를 본다. 둘 다 없으면 merge-base 를 못 구한다.
  for cand in "pr-${TARGET}" "refs/pull/${TARGET}/head"; do
    if git rev-parse --verify "$cand" >/dev/null 2>&1; then HEAD_REF="$cand"; break; fi
  done
  [ "$HEAD_REF" = "$TARGET" ] && HEAD_REF=""
  # ⛔ 로컬 head 가 PR 의 현재 head 와 다르면 멈춘다(F-414 ③) — diff.patch 는 gh 가 준 현재 PR 인데
  #    merge-base · review-surface · head/ 는 낡은 로컬 ref 에서 떠진다. 경고로 넘기면 두 리비전이 한 산출물에 섞인다.
  if [ -n "$HEAD_REF" ]; then
    if [[ "$PR_HEAD_OID" =~ ^[0-9a-f]{40}([0-9a-f]{24})?$ ]]; then
      head_tip=$(git rev-parse --verify "${HEAD_REF}^{commit}" 2>/dev/null) || head_tip=""
      [ "$head_tip" = "$PR_HEAD_OID" ] || die 6 "낡은 head — '${HEAD_REF}'=${head_tip:0:7} ≠ PR headRefOid ${PR_HEAD_OID:0:7}. fetch_pr_refs.sh 로 pr-${TARGET} 을 다시 받은 뒤 재수집하라"
    else
      echo "GATHER-NOTE: pr-meta.json 에 headRefOid 가 없다 — head 대조 생략" >&2
    fi
  fi
fi
# ⛔ `A...B` 는 **merge-base** 기준이다. base 팁이 분기 후 앞서 있으면 팁의 내용은
#    diff 가 비교한 원본이 아니다 — PR 경로에서도 반드시 맞춘다.
#    실측: base 팁 ≠ merge-base 였다. 팁을 읽으면 origin 판정이
#    "regression" 을 "pre-existing" 으로, 또는 그 반대로 뒤집는다.
if [ -n "$HEAD_REF" ]; then
  mb=$(git merge-base "$BASE" "$HEAD_REF" 2>/dev/null) && [ -n "$mb" ] && BASE_REF="$mb"
fi
# base-sha.txt — base/ 를 실제로 떠 온 커밋(merge-base · 해석 실패면 base 팁). target.json 과 같은 자리 · PR · 브랜치 · --base 세 경로 공통.
#   Curate 검사기가 regression 이슈의 base_evidence @sha 와 review.json meta.base_sha 를 이것과 대조한다(F-037 — 낡은 로컬 develop 근거 차단)
git rev-parse --verify "${BASE_REF}^{commit}" > "$STAGE_DIR/base-sha.txt" 2>/dev/null || die 4 "base-sha 기록 실패 — '${BASE_REF}' 를 커밋으로 풀지 못했다"
# repo-root.txt — Curate 검사기가 스냅샷(바뀐 파일만) 밖 식별자를 대상 sha 전체 트리에서 찾는다. 못 적으면 그 대조는 미검증이 된다(통과 아님)
git rev-parse --show-toplevel > "$STAGE_DIR/repo-root.txt" 2>/dev/null || rm -f "$STAGE_DIR/repo-root.txt"

# ── 리뷰 표면 진단 (stale merge-base) ────────────────────────
# ⛔ `diff` 는 merge-base 기준이라, base 가 분기 후 앞서 나가면 **이미 base 에 있는 변경**이
#    diff 에 다시 나타난다. 그러면 리뷰어는 이미
#    리뷰·머지된 코드를 다시 본다.
#    실측: base 가 분기점보다 수십 커밋 앞. head 3커밋 중 **2개가 이미 base 에 있어**
#    diff 가 실제 리뷰 표면의 2.9배로 보였다.
# ⚠️ `git cherry` 는 patch-id 로 판정하며 **머지 커밋을 제외**한다. 스쿼시·리베이스로 해시가
#    바뀐 동일 패치는 잡지만, 내용이 조금이라도 다르면 `+` 로 남는다 — 놓침이 있는 도구다.
{
  printf '# 리뷰 표면

'
  [ -n "$PR_STALE_LINE" ] && printf '%s\n\n' "$PR_STALE_LINE"
  if [ "$BASE_STALE" -eq 1 ]; then
    printf '⛔ 로컬 base 가 원격보다 뒤다 — 원격 %s · 로컬 %s. fetch 후 재수집을 권한다.

' "${BASE_REMOTE_SHA:0:7}" "${BASE_LOCAL_SHA:0:7}"
  fi
  if [ "$BASE_REF" != "$BASE" ] && [ -n "$HEAD_REF" ]; then
    ahead=$(git rev-list --count "${BASE_REF}..${BASE}" 2>/dev/null || echo "?")
    printf 'base 팁이 분기점(`%s`)보다 **%s커밋 앞서** 있다.

' "${BASE_REF:0:10}" "$ahead"
    dup=$(git cherry "$BASE" "$HEAD_REF" 2>/dev/null | grep -c '^-' || true)
    new=$(git cherry "$BASE" "$HEAD_REF" 2>/dev/null | grep -c '^+' || true)
    if [ "${dup:-0}" -gt 0 ]; then
      printf '⛔ **head 커밋 %s개가 이미 base 에 있다** (patch-id 일치). 신규는 %s개다 —
' "$dup" "$new"
      printf 'diff 가 그만큼 부풀려져 있다. 아래 `-` 커밋은 리뷰 대상이 아니다.

'
      printf '```
'
      git cherry -v "$BASE" "$HEAD_REF" 2>/dev/null | cut -c1-100
      printf '```

'
      printf '⭐ 리뷰 표면만 보려면: `git show <+ 커밋>` 또는 base 를 현재 팁으로 rebase 후 재수집.
'
    else
      printf '중복 커밋은 없다 (`git cherry` 기준). diff 전체가 리뷰 대상이다.
'
    fi
  else
    printf '분기점 == base 팁 (또는 head ref 미해석). 중복 진단을 하지 않았다.
'
  fi
  # head 축(F-149) — base..head 커밋의 티켓 키가 대상 키(PR 제목 · 브랜치 이름)와 다르면 적는다. `git cherry` 는 base 에 이미 있는
  #   커밋만 잡아, 미머지 부모 PR 위에 쌓인 스택은 0건 → '전체가 리뷰 대상' 이 된다. ⛔ 자동으로 빼지 않는다(F-089 와 같은 원칙)
  if [ -n "$HEAD_REF" ]; then
    if $is_pr; then
      ref_title="$(python3 -c 'import json, sys; print(json.load(open(sys.argv[1])).get("title") or "")' "$STAGE_DIR/pr-meta.json" 2>/dev/null)"
    else
      ref_title="$TARGET"
    fi
    git log --format='%h%x09%s' "${BASE_REF}..${HEAD_REF}" 2>/dev/null | python3 -c '
import re, sys
pat = re.compile(r"\b[A-Z][A-Z0-9]{1,9}-[0-9]+\b")
ref = pat.findall(sys.argv[1])
rows = [ln.rstrip("\n").split("\t", 1) for ln in sys.stdin if ln.strip()]
print("\n## head 축 — 커밋 티켓 대조 (F-149)\n")
if not ref:
    print("대상 티켓 키 없음(PR 제목 · 브랜치 이름) — 커밋별 대조를 하지 않았다.")
    sys.exit(0)
other = []
for r in rows:
    h, s = (r + [""])[:2]
    keys = set(pat.findall(s))
    if keys and ref[0] not in keys:
        other.append((h, s))
if other:
    print("⚠️ **다른 티켓 커밋 %d개** — 대상 키 `%s` · base..head 커밋 %d개. 스택 PR 이면 아래 커밋은 부모 PR 몫일 수 있다(자동으로 빼지 않는다)." % (len(other), ref[0], len(rows)))
    for h, s in other:
        print("- %s %s" % (h, s[:90]))
else:
    print("다른 티켓 커밋 없음 — 대상 키 `%s` · base..head 커밋 %d개." % (ref[0], len(rows)))
' "$ref_title"
  fi
} > "$STAGE_DIR/review-surface.md"

# ── 이동 리팩토링 드리프트 (조건부) ──────────────────────────
# ⛔ 동등성과 드리프트는 **다른 축**이다. 다중집합 차가 "값 표현식 변화 0" 을 보여도
#    이동이 만든 **문서·구조 드리프트**는 거기 안 나타난다.
#    실측(PR): 동등성 통과 후 Lead 단독 리뷰가 이슈 0건을 냈으나 3렌즈가
#    `origin: regression` 3건을 찾았다 — 새 파일 헤더가 그 파일에 없는 심볼을 가리켰고(A4),
#    분리 후 기능이 5개 지점에 흩어졌다(Q2).
#
# ⛔ **판정 대상은 `git cherry` 의 `+` 커밋분이다.** 중복 커밋을 포함하면 오탐이 난다 —
#    실측: 한 개명 PR 이 "이동" 으로 잡혔는데, 그 신규 파일은 이미 base 에 머지된
#    OBS-25 분이었고 리뷰 대상 커밋만 보면 `new file mode` 가 **0건**이다.
DRIFT_RANGE=""
if [ -n "$HEAD_REF" ]; then
  # `+` = base 에 없는 커밋. 하나면 그 커밋, 여럿이면 merge-base..head 를 그대로 쓴다.
  plus=$(git cherry "$BASE" "$HEAD_REF" 2>/dev/null | awk '$1=="+"{print $2}')
  cnt=$(printf '%s\n' "$plus" | grep -c . || true)
  if [ "${cnt:-0}" -eq 1 ]; then DRIFT_RANGE="$(printf '%s' "$plus")^!"
  elif [ "${cnt:-0}" -gt 1 ]; then DRIFT_RANGE="${BASE_REF}..${HEAD_REF}"
  fi
fi

if [ -n "$DRIFT_RANGE" ] && git show "$DRIFT_RANGE" >/dev/null 2>&1; then
  git show "$DRIFT_RANGE" > "$STAGE_DIR/.drift-src.patch" 2>/dev/null || true
  if [ -f "$HERE/move_drift.py" ] && [ -s "$STAGE_DIR/.drift-src.patch" ]; then
    python3 "$HERE/move_drift.py" "$STAGE_DIR/.drift-src.patch" "$DRIFT_RANGE" --files "$STAGE_DIR/numstat.txt" \
      > "$STAGE_DIR/evidence-move-drift.md" 2>/dev/null || rm -f "$STAGE_DIR/evidence-move-drift.md"
  fi
  rm -f "$STAGE_DIR/.drift-src.patch"
fi

# ── 리뷰 표면 patch (중복 커밋 제외) ────────────────────────────
# ⛔ DRIFT_RANGE 를 그대로 쓰면 안 된다 — `cnt>=2` 일 때 그 값은 `merge-base..head` 이고
#    이는 `git diff base...head`(위 diff 수집 단계)와 **정의상 같은 범위**다(3-dot = merge-base..B).
#    필터가 0인데 "중복 제외" 라 라벨하면 렌즈가 이미 머지된 변경을 **신규로 확신**한다.
#    ⭐ `+` 커밋만 골라 각각의 patch 를 잇는다 — 그것이 실제 리뷰 표면이다.
#    실증: 자체 리뷰 반론자가 독립 프로브로 `cmp -s diff.patch review-surface.patch` = IDENTICAL 재현(2026-09-01).
if [ "${dup:-0}" -gt 0 ] && [ -n "${plus:-}" ]; then
  : > "$STAGE_DIR/review-surface.patch"
  rs_ok=1
  while IFS= read -r sha; do
    [ -n "$sha" ] || continue
    git diff "${sha}^!" >> "$STAGE_DIR/review-surface.patch" 2>/dev/null || { rs_ok=0; break; }
  done <<< "$plus"
  if [ "$rs_ok" -eq 1 ] && [ -s "$STAGE_DIR/review-surface.patch" ]; then
    # ⛔ 필터가 실제로 걸렸는지 검산한다 — 동일하면 라벨이 거짓이 된다
    if cmp -s "$STAGE_DIR/diff.patch" "$STAGE_DIR/review-surface.patch"; then
      rm -f "$STAGE_DIR/review-surface.patch"
      echo "⚠️  review-surface.patch 가 diff.patch 와 동일 — 필터 0건이라 만들지 않았다(전량이 리뷰 표면)"
    else
      rs_files=$(command grep -c '^diff --git' "$STAGE_DIR/review-surface.patch" 2>/dev/null || echo '?')
      echo "  review-surface.patch — 중복 ${dup}커밋 제외, 신규 ${cnt:-?}커밋분 (${rs_files}파일)"
    fi
  else
    rm -f "$STAGE_DIR/review-surface.patch"
    echo "⚠️  review-surface.patch 생성 실패 — 렌즈는 diff.patch 전량을 받는다(부풀림 잔존)"
  fi
fi

saved=0 expected=0 missing=""
# ⛔ `IFS=$'\t' read -r a b c` 를 쓰지 않는다 — **탭은 IFS 공백**이라 연속 탭이 하나로
#    합쳐진다. `added\t\tfresh.txt` 가 `old=fresh.txt` 로 읽혀 신규 파일이 전부
#    "base 에서 못 읽었다"로 보고된다 (경고가 노이즈가 되어 무시된다).
#    빈 칸을 보존하려면 줄을 통째로 읽고 직접 자른다.
while IFS= read -r row; do
  status="${row%%$'\t'*}"
  rest="${row#*$'\t'}"
  old="${rest%%$'\t'*}"
  [ -n "$old" ] && [ "$old" != "$row" ] || continue
  expected=$((expected+1))
  out="$STAGE_DIR/base/$old"
  mkdir -p "$(dirname "$out")" 2>/dev/null || { missing="${missing}"$'\n'"- \`${old}\` (${status} — 디렉터리 생성 실패)"; continue; }
  if git show "${BASE_REF}:${old}" > "$out" 2>/dev/null; then
    saved=$((saved+1))
  else
    rm -f "$out"
    missing="${missing}"$'\n'"- \`${old}\` (${status})"
  fi
done < "$STAGE_DIR/base-manifest.tsv"

# ── head 원본 (GPT 독립 첫 패스 입력 — S13) ─────────────────────
# ⛔ 새 경로(`+++ b/…` · rename to)를 head ref 에서 읽는다 — 독립 리뷰는 저장소를 보지 않고 이 스냅샷을 본다.
#    삭제 파일은 head 에 없으므로 대상이 아니다. 경로 가드는 base/ 와 같다(manifest 의 새 경로 열도 safe() 를 거쳤다).
# ⚠️ PR 인데 `pr-{N}` 이 없으면 head ref 를 모른다 — 수집하지 않고 GATHER-NOTE 로 남긴다(실패가 아니다)
mkdir -p "$STAGE_DIR/head"
hsaved=0 hexpected=0
if [ -n "$HEAD_REF" ]; then
  while IFS= read -r row; do
    status="${row%%$'\t'*}"
    new="${row##*$'\t'}"
    [ "$status" != "deleted" ] && [ -n "$new" ] && [ "$new" != "$row" ] || continue
    hexpected=$((hexpected+1))
    out="$STAGE_DIR/head/$new"
    mkdir -p "$(dirname "$out")" 2>/dev/null || continue
    if git show "${HEAD_REF}:${new}" > "$out" 2>/dev/null; then hsaved=$((hsaved+1)); else rm -f "$out"; fi
  done < "$STAGE_DIR/base-manifest.tsv"
else
  echo "GATHER-NOTE: head ref 를 해석하지 못해 head/ 스냅샷을 만들지 않았다(PR 이면 pr-${TARGET} 을 fetch)" >&2
fi

{
  printf '# base 원본\n\n'
  [ -n "$PR_STALE_LINE" ] && printf '%s\n\n' "$PR_STALE_LINE"
  printf '대상 base: `%s`' "$BASE"
  if [ "$BASE_REF" != "$BASE" ]; then
    printf ' (merge-base `%s`)' "$BASE_REF"
  else
    # ⛔ 주석의 *부재*를 "팁을 읽었다"는 신호로 쓰지 않는다 — 읽는 사람은 그 규칙을 모른다.
    printf ' — ⚠️ **브랜치 팁 기준**(merge-base 해석 실패 — PR 이면 `pr-%s` 미fetch). base 가 분기 후 앞서 있으면 여기 원본은 diff 가 비교한 것이 아니다' "$TARGET"
  fi
  printf '\n\n수집: %d / %d개\n\n' "$saved" "$expected"
  printf '원본은 `base/` 아래에 **리포지토리 경로 그대로** 있다. 변경 목록·상태는 `base-manifest.tsv`.\n'
  printf '신규 파일(`added`)은 base 에 없으므로 애초에 대상이 아니다 — 위 분모에서도 빠진다.\n'
  if [ -n "$missing" ]; then
    printf '\n## ⛔ 수집 실패 — origin 판정 근거 없음\n\n'
    printf '아래 파일은 base 에 있어야 하는데 읽지 못했다. **regression / pre-existing 을 판정할 수 없다**\n'
    printf '(base ref 미fetch 등). 이 파일들의 issue 는 origin 을 단정하지 말고 `미지정`으로 둔다.\n%s\n' "$missing"
  fi
} > "$STAGE_DIR/base-behavior.md"

# ── 위험 판정 (무엇을 더 볼지 고르는 근거) ────────────────────
if [ -f "$HERE/../../../scripts/risk_scan.py" ]; then
  # --head: 형제 관례 대조(F-516) — head/ 가 있으면 evidence-convention.md 를 함께 쓴다(렌즈 evidencePaths 입력)
  python3 "$HERE/../../../scripts/risk_scan.py" "$STAGE_DIR/diff.patch" --json --head "$STAGE_DIR/head" --convention-md "$STAGE_DIR/evidence-convention.md" \
    > "$STAGE_DIR/risk.json" 2>/dev/null \
    || echo '{"risk":null,"note":"risk_scan 실패 — 위험 신호를 모른다"}' > "$STAGE_DIR/risk.json"
fi

# ── 커밋 ─────────────────────────────────────────────────────
# ⛔ 두 문제를 같이 막는다.
#   ① `cp -R` 중간 실패 → WORK_DIR 에 반쯤 찬 산출물. 값비싼 복사(TMPDIR→WORK_DIR,
#      파일시스템이 다를 수 있다)를 WORK_DIR **안**의 숨은 디렉터리로 먼저 하고,
#      실패하면 그것만 지운다. 그다음은 같은 파일시스템 rename 이라 항목별로 원자적이다.
#   ② 이전 실행의 잔여물 → 이번에 안 덮은 파일이 이번 결과처럼 보인다.
#      특히 `base/` 는 트리라서 덮어쓰기로는 옛 파일이 남는다.
#      이 스크립트가 만든 이름만 지운다 — WORK_DIR 의 다른 산출물은 건드리지 않는다.
mkdir -p "$WORK_DIR" || die 4 "WORK_DIR 생성 실패: $WORK_DIR"
INCOMING="$WORK_DIR/.gather-incoming.$$"
rm -rf "$INCOMING"
mkdir -p "$INCOMING" || die 4 "수신 디렉터리 생성 실패"
cp -R "$STAGE_DIR"/. "$INCOMING"/ || die 4 "산출물 복사 실패"

moved=0
for a in "$INCOMING"/*; do
  [ -e "$a" ] || break            # glob 미매치 — 복사가 비었다
  name="$(basename "$a")"
  [ "$name" = existing-threads.json ] && continue   # F-999 — 아래에서 curate/ 로 따로 옮긴다(curate/ 를 통째로 바꾸지 않는다)
  rm -rf "$WORK_DIR/$name"        # 이전 실행 잔여물 제거 (이 스크립트 소유 이름만)
  mv "$a" "$WORK_DIR/$name" || die 4 "이동 실패: $name"
  moved=$((moved+1))
done
[ "$moved" -gt 0 ] || die 4 "옮길 산출물이 없다 — 수집이 비었다"
if [ -f "$INCOMING/existing-threads.json" ]; then   # F-999 — 스레드 본문은 curate/ 아래 이 파일 하나만(같은 파일시스템 mv) · 옛 자리는 지운다
  mkdir -p "$WORK_DIR/curate" && mv "$INCOMING/existing-threads.json" "$WORK_DIR/curate/existing-threads.json" \
    || die 4 "이동 실패: curate/existing-threads.json"
  rm -f "$WORK_DIR/existing-threads.json"
fi
# 새 수집 = 새 실행 — 앞 실행의 하류 교차 판정 결과(Curate peer-da · 깊은 실행 DA · WORK_DIR 바로 아래)를 치운다. 남기면 검사기가 같은 이슈 id 의
#   옛 판정을 지금 카드의 출처로 받고, 이번에 건너뛴 정당한 unavailable 을 옛 판정과 대조해 막는다(GPT check P2 · F-764 · 회귀: gather-pr-mode --cells ci)
for f in gpt-crossmodel-result.json gpt-da-result.json; do
  rm -f "$WORK_DIR/$f" "$WORK_DIR/$f.session" "$WORK_DIR/$f.stream.log"
done
rm -f "$WORK_DIR/gpt-crossmodel.wrapper.log"   # 앞 실행의 실패 줄이 이번 '못 돌렸다' 의 근거가 되지 않게(F-1244)

# ── CI 신호 (F-766 · PR 만) ──────────────────────────────────
# fork PR 은 pull_request 워크플로가 조용히 돌지 않을 수 있다 — 검사 목록에 실패가 없어 리뷰가 'CI 통과' 로 읽혔다.
#   판정은 ci_status.py 가 한다(기대 = head 의 pull_request 워크플로 · 관측 = statusCheckRollup CheckRun 의 workflowName).
#   여기는 입력만 모은다 — rollup 은 따로 부른다(위 pr-meta.json 요청 · 산출물을 바꾸지 않는다) · 워크플로는 head/ 와 같은
#   `git show <head ref>:<경로>` 로 임시 폴더에 꺼낸다(head/ 스냅샷 · 그 수에 섞지 않는다).
# ⛔ 어떤 실패도 gather 를 멈추지 않는다 — '확인 불가' 꼴을 쓰고 GATHER-NOTE 를 남긴다('미실행 0' 으로 쓰지 않는다).
#    입력이 없으면 ci_status.py 가 스스로 '확인 불가' 로 적는다. 이 블록이 직접 쓰는 꼴은 ci_status.py 자체가 실패했을 때뿐이다.
# ⛔ 워크플로 일부만 꺼냈으면 폴더째 버린다 — 줄어든 기대 집합은 '미실행 0' 을 거짓으로 만든다.
# ⛔ evidence/ 는 Lead 가 채우는 폴더다 — 위 이동 루프(이름 통째 교체)에 싣지 않고 이 파일 하나만 임시 이름 → mv 로 바꾼다.
#    회귀: tests/fixtures/peer-review/gather-pr-mode/ (--cells ci)
CI_OUT="$WORK_DIR/evidence/ci-status.md"
if $is_pr; then
  CI_WHY="" CI_TMP="$(mktemp -d "${TMPDIR:-/tmp}/fz-gather-ci.XXXXXX")" || CI_TMP=""
  if [ -n "$CI_TMP" ]; then
    gh pr view "$TARGET" --json statusCheckRollup,isCrossRepository ${OR:+--repo "$OR"} > "$CI_TMP/pr.json" 2>/dev/null \
      || { rm -f "$CI_TMP/pr.json"; echo "GATHER-NOTE: gh pr view statusCheckRollup 실패 — CI 신호는 '확인 불가' 로 적는다" >&2; }
    if [ -n "$HEAD_REF" ] && [ "$(git cat-file -t "${HEAD_REF}:.github/workflows" 2>/dev/null)" = "tree" ]; then
      mkdir -p "$CI_TMP/workflows"
      # 목록을 파일로 받고 종료 코드를 본다 — 프로세스 치환은 ls-tree 실패를 빈 목록으로 삼켜 빈 폴더(기대 0 · '미실행 0')를 남겼다(F-780 m5)
      git ls-tree -z "${HEAD_REF}:.github/workflows" > "$CI_TMP/ls-tree" 2>/dev/null || {
        rm -rf "$CI_TMP/workflows" "$CI_TMP/ls-tree"
        echo "GATHER-NOTE: head 워크플로 목록 읽기 실패(git ls-tree) — 기대 집합을 모른다(CI 신호 '확인 불가')" >&2; }
      [ -f "$CI_TMP/ls-tree" ] && while IFS= read -r -d '' ent; do
        wf="${ent#*$'\t'}"
        case "${ent%%$'\t'*}" in "100644 blob "*|"100755 blob "*) ;; *) continue ;; esac
        case "$wf" in *.yml|*.yaml) ;; *) continue ;; esac
        git show "${HEAD_REF}:.github/workflows/${wf}" > "$CI_TMP/workflows/$wf" 2>/dev/null && continue
        rm -rf "$CI_TMP/workflows"
        echo "GATHER-NOTE: head 워크플로 읽기 실패(${wf}) — 일부만으로 대조하지 않는다(CI 신호 '확인 불가')" >&2
        break
      done < "$CI_TMP/ls-tree"
    fi
    python3 "$HERE/ci_status.py" --pr-json "$CI_TMP/pr.json" --workflows "$CI_TMP/workflows" --out "$CI_TMP/ci-status.md" \
      >/dev/null 2>"$CI_TMP/err" || CI_WHY="ci_status.py exit $? — $(head -1 "$CI_TMP/err" 2>/dev/null | cut -c1-120)"
    [ -n "$CI_WHY" ] || [ -s "$CI_TMP/ci-status.md" ] || CI_WHY="ci_status.py 가 산출물을 쓰지 않았다"
  else
    CI_WHY="임시 폴더 생성 실패"
  fi
  mkdir -p "$WORK_DIR/evidence" 2>/dev/null
  if [ -z "$CI_WHY" ]; then
    cp "$CI_TMP/ci-status.md" "$CI_OUT.$$" 2>/dev/null || CI_WHY="evidence/ 로 복사 실패"
  fi
  if [ -n "$CI_WHY" ]; then
    printf 'CI 신호: 미실행 0 · 확인 불가 1 · cross-repo unknown\n\n기준: 대조하지 않았다(판정기 실패)\n\n## 미실행\n\n(없음)\n\n## 확인 불가\n\n- ci_status.py — 확인 불가(%s)\n' \
      "$CI_WHY" > "$CI_OUT.$$" 2>/dev/null
  fi
  if mv "$CI_OUT.$$" "$CI_OUT" 2>/dev/null; then
    ci_head="$(head -1 "$CI_OUT")"
    case "$ci_head" in
      *"확인 불가 0 ·"*) ;;
      *) echo "GATHER-NOTE: CI 신호 확인 불가 — '${ci_head}'${CI_WHY:+ · $CI_WHY} (evidence/ci-status.md · gather 는 계속한다)" >&2 ;;
    esac
  else
    rm -f "$CI_OUT.$$" "$CI_OUT"
    echo "GATHER-NOTE: evidence/ci-status.md 를 쓰지 못했다 — CI 신호 없음(gather 는 계속한다)" >&2
  fi
  [ -n "$CI_TMP" ] && rm -rf "$CI_TMP"
else
  rm -f "$CI_OUT"   # 브랜치 대상 — rollup 이 없다. 같은 WORK_DIR 에 남은 옛 PR 실행의 CI 신호를 이번 결과로 읽지 않게
fi

# ── head 고정 트리 (F-785 · F-907 · PR · 브랜치 둘 다) ────────
# GPT 독립 첫 패스 `--repo` 와 Curate · 깊은 실행 peer-da `--cd` 가 diff 밖 파일을 읽는 리뷰 head 전체 트리 — 작업 트리는 리뷰 head 가 아닐 수 있다.
# ⛔ WORK_DIR 밖에 둔다 — 안이면 독립 패스의 `--deny WORK_DIR` 에 트리가 같이 막힌다.
# ⛔ 조상 폴더 어디에도 CLAUDE.md · AGENTS.md 가 없는 곳 — peer-da 역할 스킬이 그것을 대상 규칙으로 읽는다(gpt-call.sh 도 10 으로 거부한다).
# 실패는 gather 를 멈추지 않는다 — pr-tree.txt 없이 GATHER-NOTE. 경로는 pr-tree.txt 한 줄이다.
# 같은 WORK_DIR 재수집은 앞 실행이 만든 트리(pr-tree.txt 가 가리키는 swarm-tree-<sha>)를 지운다 — 실행마다 저장소 전체 사본이 쌓이지 않게.
# ⛔ 지우는 것은 swarm-tree-* 폴더 하나 · 부모는 비었을 때만(rmdir) — pr-tree.txt 는 Lead 가 고쳐 쓸 수 있는 파일이다
OLD_PT="$(head -1 "$WORK_DIR/pr-tree.txt" 2>/dev/null)"
case "$OLD_PT" in /*/swarm-tree-[0-9a-f]*) [ -d "$OLD_PT" ] && rm -rf "$OLD_PT" && rmdir "$(dirname "$OLD_PT")" 2>/dev/null ;; esac
rm -f "$WORK_DIR/pr-tree.txt"
PT_WHY="" PT=""
[ -n "$HEAD_REF" ] || PT_WHY="로컬 head ref 가 없다(pr-${TARGET} · refs/pull/${TARGET}/head)"
[ -n "$PT_WHY" ] || PT_SHA="$(git rev-parse --verify "${HEAD_REF}^{commit}" 2>/dev/null)" || PT_WHY="head 커밋을 풀지 못했다"
[ -n "$PT_WHY" ] || PT_INTO="$(mktemp -d "${TMPDIR:-/tmp}/fzpr${TARGET//[^A-Za-z0-9._-]/_}-XXXXXX")" || PT_WHY="임시 폴더 생성 실패"
[ -n "$PT_WHY" ] || PT="$(python3 "$HERE/../../../scripts/git_prep.py" tree --repo "$(git rev-parse --show-toplevel)" --sha "$PT_SHA" --into "$PT_INTO" 2>&1)" \
  || PT_WHY="git_prep.py tree 실패 — $(printf '%s' "$PT" | tail -1 | cut -c1-120)"
if [ -z "$PT_WHY" ]; then
  p="$PT"; while [ "$p" != / ] && [ -n "$p" ]; do p="$(dirname "$p")"; for r in CLAUDE.md AGENTS.md; do [ -f "$p/$r" ] && PT_WHY="조상 폴더에 규칙 문서 $p/$r — TMPDIR 을 바꾼다(F-907)"; done; done
fi
case "$PT" in "$WORK_DIR"/*) PT_WHY="트리가 WORK_DIR 안이다 — --deny WORK_DIR 에 막힌다" ;; esac
if [ -z "$PT_WHY" ]; then
  printf '%s\n' "$PT" > "$WORK_DIR/pr-tree.txt"
else
  [ -n "${PT_INTO:-}" ] && rm -rf "$PT_INTO"
  echo "GATHER-NOTE: head 고정 트리 없음 — ${PT_WHY} (GPT 독립 첫 패스는 --repo 없이 바뀐 파일만 본다 · peer-da 트리는 modules/peer-review-curate.md § 2 대로 만든다 · gather 는 계속한다)" >&2
fi

# ⛔ base 원본 **전건 실패**는 exit 0 으로 넘기지 않는다. origin(regression vs pre-existing)
#    판정 근거가 통째로 없는데 스크립트가 성공을 반환하면, 리뷰는 근거 없이 진행된다.
#    실측: 0/25 인데 exit 0 이었다. 부분 실패는 경고(base-behavior.md)로 남기고 통과시킨다 —
#    일부 신규 경로가 base 에 없는 것은 정상이기 때문이다.
if [ "$expected" -gt 0 ] && [ "$saved" -eq 0 ]; then
  echo "GATHER-FAIL(5): base 원본 0/${expected} — origin 판정 근거가 없다." >&2
  echo "  base ref '$BASE' 가 이 리포에서 해석되는지 확인하라 (PR 이면 remote 접두)." >&2
  echo "  산출물은 남긴다 — diff 는 유효하므로 origin 없이 진행할지는 호출자가 판단한다." >&2
  exit 5
fi
rmdir "$INCOMING" 2>/dev/null
rm -rf "$STAGE_DIR"

added=$(awk '{a+=$1} END{print a+0}' "$WORK_DIR/numstat.txt")
deleted=$(awk '{d+=$2} END{print d+0}' "$WORK_DIR/numstat.txt")
echo "수집 완료 — base=$BASE / +$added −$deleted / base 원본 ${saved}/${expected}개 · head 원본 ${hsaved}/${hexpected}개"
echo "  diff.patch · requirements.md · base-behavior.md · base/ · head/ · base-manifest.tsv · review-surface.md · review-surface.patch(중복 커밋 시) · numstat.txt · risk.json · evidence-convention.md(head/ 가 있을 때) · curate/existing-threads.json(Curate 전 열지 않음) · target.json · base-sha.txt · evidence/ci-status.md(PR) · pr-tree.txt(PR head 고정 트리 경로)"
python3 - "$WORK_DIR/risk.json" <<'PY'
import json, sys
r = json.load(open(sys.argv[1], encoding="utf-8"))
for name, d in (r.get("detail") or {}).items():
    print(f"  ⭐ 위험 · 관점 신호 {name} — {d.get('label')}")
if r.get("risk") is None:
    print("  ⚠️  risk_scan 실패 — 위험 · 관점 신호를 모른다(0건 아님)")
PY
[ -f "$WORK_DIR/evidence-move-drift.md" ] && echo "  ⭐ evidence-move-drift.md — 이동 리팩토링 감지. 동등성과 **별개 축**이다"
$is_pr && [ -f "$WORK_DIR/evidence/ci-status.md" ] && echo "  $(head -1 "$WORK_DIR/evidence/ci-status.md") — evidence/ci-status.md"
grep -q '⛔ \*\*head 커밋' "$WORK_DIR/review-surface.md" 2>/dev/null && \
  echo "⚠️  중복 커밋 감지 — review-surface.md 를 먼저 읽어라. diff 가 부풀려져 있다"
echo "⛔ Lead 가 채울 것: old-new-pairs · producer-consumer · caller-analysis · convention-samples · semantic-mapping · open-observations — 깊이별 요구는 modules/peer-review-tiers.md § 근거 표"
