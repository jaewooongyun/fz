#!/usr/bin/env python3
# lint:no-root-anchor — 플러그인 루트를 참조하지 않는다. 인자로 받은 diff 파일과 저장소만 읽는다.
# diff-parse: hunk-state — 파일 헤더(`---` · `+++`)는 `diff --git` 뒤 첫 `@@` 전에서만 읽는다. hunk 안의 `--- …` 는 '-- ' 로 시작하는 삭제 줄이다
"""check_review_diff.py — 리뷰에 넘길 diff 를 뜬다(`--write` · `--write-fix`). 이미 있는 diff 가 신규 · 지운 파일을 빠뜨렸는지도 대조한다(F-270 · F-724).

뜨기: 지금 작업 트리를 임시 인덱스로 트리 하나에 담고(추적하지 않는 신규 · 지운 · 옮긴 파일 포함 · .gitignore 와 `--out` · `--work-dir` 폴더 제외 — 만든 쪽의 계획과
기록이 보는 쪽에 섞이지 않는다. 사용자의 인덱스와 파일은 건드리지 않는다. 신규 파일 내용은 `.git/objects` 에 참조 없는 객체로 남고 git 이 치운다) 기준과 그 트리를 비교한다. 손으로 이어 붙이지 않으므로 빠뜨릴 자리가 없다.
  --write      <out>/diff.patch(앞 것은 diff.prev.patch) · <out>/diff.tree(그때의 작업 트리 — `--end` 여도 작업 트리다) · <out>/diff.base(첫 줄 = 바탕, 둘째 줄 =
               검토 대상의 끝: `--end` 커밋이나 `WORKTREE`)를 쓴다
               열린 리뷰(diff.tree 가 있고 마감이 남긴 diff.closed 가 없고 fix.patch 나 판정 파일이 있다)에서 다시 부르면 diff.tree 와 diff.base 를 지키고 처음 바탕부터 다시
               뜬다 — 덮으면 앞에서 고친 줄이 처음 diff 에 섞여 재확인 대상에서 사라진다(F-1470). 끝이 다르거나 바탕 기록이 없으면 바꾸지 않고 2 로 끝난다
  --new        열린 리뷰를 두고 새 리뷰를 시작한다(--write 와 함께). 앞 fix.patch 는 fix.prev.patch 로 옮기고 판정 파일은 건드리지 않는다.
               앞 리뷰를 닫지는 않는다 — 그 리뷰의 재확인이 남긴 지적은 마감이 계속 처분을 묻는다
  --write-fix  <out>/diff.tree 뒤로 바뀐 것만 <out>/fix.patch 에 쓴다 — 리뷰가 본 뒤 고친 줄이다. 바뀐 것이 없으면 빈 파일이다.
               바뀐 파일 이름을 한 줄로 낸다 — 눈이 읽는 동안 고친 자리다(F-1213)
  --check-fix  쓰지 않고 <out>/fix.patch 가 지금 고친 줄과 같은지만 본다. 고친 줄이 있는데 파일이 없거나 다르면 1 — 마감이 고친 줄을 빠뜨리지 않는다(F-1394)

쓰기 범위: `--write` 는 `<work-dir>/plan/write-scope.txt` 밖의 파일을 `WRITE-SCOPE outside=N of M — …` 한 줄로 알린다. 알리기만 한다 — 고치는 동안 까닭이 생긴
파일도 밖으로 나오므로 exit code 는 바꾸지 않는다. 그 파일이 없으면 `plan/` 폴더가 있을 때만 미판정 줄을 낸다.

왜: `git diff` 는 추적하지 않는 신규 파일을 내지 않는다. 리뷰 diff 가 신규 파일을 빠뜨려 변경의 60% 가 검증 대상에서
누락됐다. fz-review 1단계는 신규 파일을 `git diff --no-index /dev/null {file}` 로 덧붙이라고 하지만 덧붙였는지 보는 검사가 없었다.

대조: 저장소 `git status --porcelain -z --untracked-files=all` 의 `??` 경로 집합 ⊆ diff 의 신규 파일 집합. 신규 파일은
`--- /dev/null` 다음 `+++ b/<경로>`, 또는 헤더의 `new file mode`(빈 파일 · 바이너리는 `---`/`+++` 짝이 없다)로 센다.
개수만 비교하면 다른 파일이 수를 채운다 — 경로로 본다. git 이 따옴표로 감싼 경로(`"b/\355…"` — core.quotePath)는 풀어서 비교한다.
리뷰 산출물(diff 파일 자신 · `--work-dir`)은 untracked 쪽에서 뺀다 — WORK_DIR 이 저장소 안이면 검사기가 자기 입력을 요구한다.
삭제 대조(F-724): 같은 status 의 삭제 경로(` D` · `D ` — 개명의 원래 경로는 세지 않는다) ⊆ diff 의 삭제 파일(`deleted file mode` ·
`+++ /dev/null`). `git add -N . ; git diff` 꼴은 삭제를 인덱스에 올려 diff 에서 지운다 — wave 다섯 곳의 리뷰 입력 빌더가 이 꼴로 삭제를 빠뜨렸다.

사용: check_review_diff.py --write --repo DIR --out DIR [--work-dir DIR] [--base REF(기본 HEAD)] [--end COMMIT(작업 트리 대신)] [--new]
      check_review_diff.py --write-fix|--check-fix --repo DIR --out DIR [--work-dir DIR]
      check_review_diff.py --diff FILE --repo DIR [--work-dir DIR] | --self-test
exit(뜨기): 0 썼다(`review-diff: files=N …` · 변경 0 이면 `files=0` 줄을 낸다) · 2 뜨지 못했다(git 저장소 아님 · 기준 없음 · 앞 트리 없음 · 열린 리뷰의 끝이 다르거나 바탕 기록이 없음)
exit(--check-fix): 0 같다 · 1 다르거나 없다 · 2 견주지 못했다(뜨기의 2 와 같은 까닭)
exit(대조): 0 신규 · 삭제 파일 전부 포함 · 1 빠진 신규 · 삭제 파일 있음(경로 출력) · 2 대조 불가(diff 를 못 읽음 · git 저장소 아님 — ⛔ 통과 아님)
"""
import argparse
import codecs
import contextlib
import glob
import io
import os
import re
import shutil
import subprocess
import sys
import tempfile
from unittest import mock


class GitFail(Exception):
    pass


GIT_TIMEOUT = 300   # 큰 저장소의 add -A 도 끝날 만큼 — 멈춘 git 을 무한히 기다리지 않는다


def _run(repo, *args, env=None):
    try:
        return subprocess.run(["git", "-C", repo, *args], stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env, timeout=GIT_TIMEOUT)
    except subprocess.TimeoutExpired:
        raise GitFail(f"git {args[0]} 이 {GIT_TIMEOUT}초 안에 끝나지 않았다")


def status_sets(repo):
    """(untracked 경로 집합, 지운 경로 집합) · git 이 아니거나 끝나지 않으면 (None, None). -z 의 개명 · 복사(R · C)는 다음 항목이 원래 경로다 — 건너뛴다."""
    try:
        p = _run(repo, "status", "--porcelain", "-z", "--untracked-files=all")
    except GitFail:
        return None, None
    if p.returncode != 0:
        return None, None
    ents, unt, gone, i = p.stdout.decode("utf-8", "surrogateescape").split("\0"), set(), set(), 0
    while i < len(ents):
        e = ents[i]
        i += 1
        if len(e) < 4:
            continue
        xy, path = e[:2], e[3:]
        if xy == "??":
            unt.add(path)
        elif "D" in xy:
            gone.add(path)
        if xy[0] in "RC":
            i += 1
    return unt, gone


def untracked(repo):
    return status_sets(repo)[0]


def deleted_in_diff(text, repo):
    """지운 파일 경로 집합 — 헤더 `deleted file mode` · `--- a/<경로>` 뒤 `+++ /dev/null`."""
    out, header, cur, old = set(), False, None, None
    top = os.path.realpath(repo)
    for line in text.split("\n"):
        if line.startswith("diff --git "):
            header, old = True, None
            cur = _git_b(line[len("diff --git "):].rstrip("\t"))
            continue
        if line.startswith("@@"):
            header = False
        if not header:
            continue
        if line.startswith("deleted file mode ") and cur:
            out.add(_norm(cur, top))
        elif line.startswith("--- "):
            q = _unquote(line[4:].strip())
            old = q[2:] if q.startswith("a/") else q
        elif line.startswith("+++ ") and line[4:].strip() == "/dev/null" and old and old != "/dev/null":
            out.add(_norm(old, top))
    return out


def _unquote(p):
    """git C-quote 를 푼다 — core.quotePath=true 면 비ASCII 경로가 `"b/\\355…"` 로 나온다(status -z 는 날 경로다)."""
    if len(p) >= 2 and p[0] == p[-1] == '"':
        return codecs.escape_decode(p[1:-1].encode("utf-8"))[0].decode("utf-8", "surrogateescape")
    return p


def _norm(path, top):
    """diff 헤더 경로 → 저장소 상대 경로. 절대경로(--no-index 에 절대경로를 준 경우)는 저장소 상대로 편다."""
    path = _unquote(path.strip())
    path = path[2:] if path.startswith("b/") else path
    if not path.startswith("/") and not os.path.lexists(os.path.join(top, path)) and os.path.lexists("/" + path):
        path = "/" + path                       # `diff --git` 줄은 절대경로의 첫 / 를 뺀다
    if path.startswith("/"):
        path = os.path.relpath(os.path.realpath(path), top)
    return os.path.normpath(path[2:] if path.startswith("./") else path)


def _git_b(rest):
    """`diff --git a/X b/X` 의 b 쪽 — 신규 파일은 a 와 b 가 같아 공백이 든 경로도 반으로 가른다. 못 가르면 None."""
    if rest.startswith('"'):
        m = re.match(r'("(?:\\.|[^"\\])*") ("(?:\\.|[^"\\])*")$', rest)
        return m.group(2) if m else None
    n = (len(rest) - 1) // 2
    return rest[n + 1:] if len(rest) % 2 == 1 and rest[n] == " " and rest[2:n] == rest[n + 3:] else None


BINARY_NEW = re.compile(r"^Binary files /dev/null and (.+) differ$")


def new_in_diff(text, repo):
    """신규 파일 경로 집합 — `--- /dev/null` 뒤 `+++ b/<경로>` · 헤더 `new file mode` · `Binary files /dev/null and …`."""
    out, prev_null, header, cur, newmode = set(), False, False, None, False
    top = os.path.realpath(repo)

    def flush():
        if newmode and cur:
            out.add(_norm(cur, top))

    for line in text.split("\n"):
        if line.startswith("diff --git "):
            flush()
            header, prev_null, newmode = True, False, False
            cur = _git_b(line[len("diff --git "):].rstrip("\t"))
            continue
        if line.startswith("@@"):
            header = False
        if not header:
            continue
        if line.startswith("new file mode "):
            newmode = True
            continue
        m = BINARY_NEW.match(line)
        if m:
            out.add(_norm(m.group(1), top))
            continue
        if line.startswith("--- "):
            prev_null = line[4:].strip() == "/dev/null"
            continue
        if line.startswith("+++ ") and prev_null:
            out.add(_norm(line[4:], top))
        prev_null = False
    flush()
    return out


def run(diff, repo, out=sys.stdout, work_dir=None):
    try:
        with open(diff, encoding="utf-8", errors="replace") as fh:
            text = fh.read()
    except OSError as e:
        print(f"UNRUN: diff 를 읽지 못했다 — {e} (⛔ 통과 아님)", file=out)
        return 2
    want, gone = status_sets(repo)
    if want is None:
        print(f"UNRUN: git 저장소가 아니다 — {repo} (⛔ 통과 아님)", file=out)
        return 2
    top = os.path.realpath(repo)
    skip = [os.path.realpath(diff)] + ([os.path.realpath(work_dir)] if work_dir else [])
    generated = {w for w in want if any(q == s or q.startswith(s + os.sep)
                                        for q in [os.path.realpath(os.path.join(top, w))] for s in skip)}
    want -= generated
    have = new_in_diff(text, repo)
    missing = sorted(want - have)
    for m in missing:
        print(f"MISSING {m} — untracked 신규 파일이 diff 에 없다(`git diff --no-index /dev/null {m}` 를 덧붙인다)", file=out)
    lost = sorted(gone - deleted_in_diff(text, repo))
    for m in lost:
        print(f"MISSING-DELETED {m} — 지운 파일이 diff 에 없다(`git add -N . ; git diff` 꼴은 삭제를 빠뜨린다 — `git diff HEAD` 로 다시 뜬다 · F-724)", file=out)
    print(f"review-diff: untracked={len(want)} diff-new={len(have)} missing={len(missing)} deleted={len(gone)} missing-deleted={len(lost)} "
          f"generated-excluded={len(generated)}", file=out)
    return 1 if missing or lost else 0


def _git(repo, *args, env=None):
    p = _run(repo, *args, env=env)
    if p.returncode != 0:
        raise GitFail(f"git {args[0]} rc {p.returncode} — {p.stderr.decode('utf-8', 'replace').strip()[-200:]}")
    return p.stdout


def snapshot(repo, skip_dirs):
    """작업 트리 전체의 트리 id. 진짜 인덱스를 복사해 쓰므로 바뀌지 않은 파일은 다시 읽지 않는다. skip_dirs = 담지 않을 폴더(저장소 밖이면 그대로 둔다)."""
    top = os.path.realpath(_git(repo, "rev-parse", "--show-toplevel").decode().rstrip("\n"))
    index = _git(top, "rev-parse", "--path-format=absolute", "--git-path", "index").decode().rstrip("\n")
    rels = [os.path.relpath(os.path.realpath(d), top) for d in skip_dirs if d]
    if os.curdir in rels:
        raise GitFail("산출물 · 작업 폴더가 저장소 루트다 — 빼면 변경 전부가 빠진다. 폴더를 하나 정한다")
    # git 이 무시하는 폴더는 add 가 원래 담지 않는다 — 그런 폴더를 제외 경로로 적으면 git add 가 exit 1 을 낸다
    skip = [f":(exclude,top,literal){r}" for r in rels
            if r.split(os.sep)[0] != os.pardir and _run(top, "check-ignore", "-q", "--", r).returncode != 0]
    with tempfile.TemporaryDirectory(prefix="fz-review-index-") as d:
        tmp = os.path.join(d, "index")
        if os.path.exists(index):
            shutil.copyfile(index, tmp)
        env = dict(os.environ, GIT_INDEX_FILE=tmp)
        _git(top, "add", "-A", "--", ".", *skip, env=env)
        return top, _git(top, "write-tree", env=env).decode().strip()


def scope_note(work_dir, rows, repo):
    """승인한 쓰기 범위(`plan/write-scope.txt`) 밖의 파일을 알리는 한 줄. 계획이 없는 작업이면 빈 문자열. `rows` = 바뀐 파일마다 (종류, 경로들 — 옮겼으면 옛 경로 · 새 경로)."""
    if not work_dir or not os.path.isdir(os.path.join(work_dir, "plan")):
        return ""
    from check_evidence_slots import WRITE_SCOPE, scope_paths   # 여기서만 싣는다 — 이 파일은 계획 없는 저장소에서도 홀로 돈다
    try:
        scope = scope_paths(work_dir, (WRITE_SCOPE,))
    except OSError as e:   # 이 줄은 알림이다 — 이미 뜬 diff 를 실패로 만들지 않는다
        return f"WRITE-SCOPE 미판정 — {WRITE_SCOPE} 를 읽지 못했다({type(e).__name__})"
    if scope is None:
        return f"WRITE-SCOPE 미판정 — {WRITE_SCOPE} 없음"
    touched = {q for _, p in rows for q in p}
    top = repo.rstrip("/") + "/"
    def rel(s):   # 절대 경로 · 링크로 연 경로 · `./` 로 적은 항목도 같은 파일이다
        if os.path.isabs(s):
            s = os.path.join(os.path.realpath(os.path.dirname(s)), os.path.basename(s))
        return os.path.normpath(s[len(top):] if s.startswith(top) else s)
    given, scope = scope, [rel(s) for s in scope]
    # 같은 경로 · 폴더 항목 아래 · 한쪽이 다른 쪽의 끝부분(모노레포 접두 차이 — 적힌 그대로 저장소에 있는 항목은 그 파일이지 이름이 같은 다른 파일이 아니다)
    #   이번에 지우거나 옮긴 파일의 항목도 그 파일이고, 저장소 밖 절대 경로는 아무 파일도 가리지 않는다
    #   절대 경로로 적은 항목은 접두가 이미 정해져 끝부분으로 맞추지 않는다
    loose = [s for g, s in zip(given, scope) if s not in touched and not os.path.isabs(g) and not os.path.exists(os.path.join(repo, s))]
    def covered(p):
        return any(p == s or p.startswith(s + "/") for s in scope) or any(p.endswith("/" + s) or s.endswith("/" + p) for s in loose)
    # 파일마다 하나 — 옮긴 파일은 새 경로가 범위 안이어도 옛 경로를 본다(그 자리를 지운 것이다 · 복사는 원본을 두고 간다)
    outside = [bad[0] for k, p in rows for bad in [[q for q in reversed(p if k[0] == "R" else p[-1:]) if not covered(q)]] if bad]
    if not outside:
        return ""
    rest = len(outside) - 10
    return f"WRITE-SCOPE outside={len(outside)} of {len(rows)} — {' · '.join(outside[:10])}" + (f" · 생략 {rest}" if rest > 0 else "")


def first_tree(out_dir):
    """--write 가 남긴 트리 — 고친 줄은 여기서부터 센다."""
    try:
        return open(os.path.join(out_dir, "diff.tree"), encoding="utf-8").read().strip()
    except OSError as e:
        raise GitFail(f"앞 트리가 없다 — --write 를 먼저 돌린다({e})")


def review_open(out_dir):
    """앞에서 뜬 기준에 기대는 것(고친 줄 · 눈의 판정)이 이미 있고 마감하지 않았는가."""
    there = lambda *names: any(glob.glob(os.path.join(glob.escape(out_dir), n)) for n in names)   # noqa: E731
    return there("diff.tree") and not there("diff.closed") and there("fix.patch", "self-review.md", "gpt-review*", "gpt-validate*")


def diff_body(repo, out_dir, base, end, work_dir):
    """(저장소 뿌리, 작업 트리의 id, 견준 끝 트리의 id, diff 글) — 못 뜨면 GitFail."""
    top, work = snapshot(repo, [out_dir, work_dir])
    tree = _git(top, "rev-parse", "--verify", f"{end}^{{tree}}").decode().strip() if end else work
    # hunk 머리의 이름은 git 기본 규칙(0열 문장)으로 고정한다 — `*.py diff=python` 이면 앞의 def 가 적혀 되돌림 표가 0열 표 안의 줄을 시험으로 읽는다
    return top, work, tree, _git(top, "-c", "core.quotePath=false", "-c", "diff.python.xfuncname=^[A-Za-z_$].*$", "diff", "--no-ext-diff", "--no-color",
                                 "--src-prefix=a/", "--dst-prefix=b/", base, tree)


def check_fix(repo, out_dir, end=None, out=sys.stdout, work_dir=None):
    """fix.patch 가 지금 고친 줄과 같은가 — 아무것도 쓰지 않는다."""
    try:
        body = diff_body(repo, out_dir, first_tree(out_dir), end, work_dir)[3]
    except GitFail as e:
        print(f"UNRUN: 고친 줄을 견주지 못했다 — {e} (⛔ 통과 아님)", file=out)
        return 2
    try:
        same = open(os.path.join(out_dir, "fix.patch"), "rb").read() == body
    except OSError:
        same = not body
    print(f"fix-patch: {'지금 고친 줄과 같다' if same else '지금 고친 줄과 다르다 — --write-fix 로 다시 뜨고 재확인 대상을 다시 잰다'}", file=out)
    return 0 if same else 1


def write(repo, out_dir, base="HEAD", end=None, fix=False, out=sys.stdout, work_dir=None, new=False):
    os.makedirs(out_dir, exist_ok=True)
    at = lambda name: os.path.join(out_dir, name)   # noqa: E731
    kept = not new and review_open(out_dir)
    try:
        if fix:
            base = first_tree(out_dir)
        else:
            start, stop = (_git(repo, "rev-parse", "--verify", f"{r}^{{}}").decode().strip() if r else "WORKTREE" for r in (base, end))
            if kept:
                try:
                    with open(at("diff.base"), encoding="utf-8") as fh:
                        first, was = fh.read().split()
                except (OSError, ValueError):
                    raise GitFail("열린 리뷰인데 그 바탕 기록(diff.base)이 없다 — 처음 바탕을 되살릴 수 없다. 새 리뷰면 `--new`")
                if was != stop:
                    raise GitFail(f"열린 리뷰의 끝은 {was[:12]} 인데 {stop[:12]} 을 받았다 — 다른 대상이다. 새 리뷰면 `--new`")
                print("review-base: 열린 리뷰다 — 처음 기준을 지킨다" + (f"(받은 바탕 {start[:12]} 대신 처음 바탕 {first[:12]})" if first != start else "")
                      + ". 새 리뷰면 `--new`", file=out)
                start = first
            base = start
        top, work, tree, body = diff_body(repo, out_dir, base, end, work_dir)
        names = _git(top, "-c", "core.quotePath=false", "diff", "--name-status", "-z", base, tree)
    except GitFail as e:
        print(f"UNRUN: diff 를 뜨지 못했다 — {e} (⛔ 통과 아님)", file=out)
        return 2
    path = at("fix.patch" if fix else "diff.patch")
    if not fix:
        if os.path.exists(path):
            os.replace(path, at("diff.prev.patch"))
        if not kept:   # 새 리뷰 — 앞 리뷰의 닫힘과 고친 줄이 이 기준에 붙지 않는다
            if os.path.exists(at("fix.patch")):
                os.replace(at("fix.patch"), at("fix.prev.patch"))
            for name, text in (("diff.base", f"{start}\n{stop}\n"), ("diff.tree", work + "\n")):
                with open(at(name), "w", encoding="utf-8") as fh:
                    fh.write(text)
            with contextlib.suppress(FileNotFoundError):
                os.remove(at("diff.closed"))
    with open(path, "wb") as fh:
        fh.write(body)
    left, rows = iter(names.decode("utf-8", "replace").split("\0")), []
    for kind in left:   # `종류 \0 경로 \0` — 이름 바꾸기 · 복사(R · C)는 경로가 둘이다
        if kind:
            rows.append((kind, [next(left) for _ in range(2 if kind[0] in "RC" else 1)]))
    kinds = [k for k, _ in rows]
    print(f"review-diff: files={len(kinds)} new={kinds.count('A')} deleted={kinds.count('D')} → {path}", file=out)
    if fix and kinds:   # 눈이 읽는 동안 고쳤으면 그 눈의 지적은 옛 줄을 본 것일 수 있다
        print(f"⚠️ 리뷰 diff 를 뜬 뒤 바뀐 파일: {' · '.join(p[-1] for _, p in rows)} — 이 파일의 지적은 지금 줄과 다시 대 본다(F-1213)", file=out)
    note = "" if fix else scope_note(work_dir, rows, top)
    if note:
        print(note, file=out)
    return 0


def base_cells(check, d):
    """F-1470 · F-1426 — 기준을 언제 지키고 언제 새로 뜨는가. 사용자의 git 설정과 훅은 읽지 않는다."""
    env = {"GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1", **{f"GIT_{w}_{k}": v for w in ("AUTHOR", "COMMITTER") for k, v in (("NAME", "t"), ("EMAIL", "t@example.invalid"))}}
    made = []

    def put(path, text, how="w"):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, how, encoding="utf-8") as fh:
            fh.write(text)

    def files(folder):
        return {n: open(os.path.join(folder, n), encoding="utf-8").read() for n in sorted(os.listdir(folder))}

    def begin(*left, **kw):
        """한 번 뜬 리뷰 — (저장소, 산출 폴더, 그때의 파일). left = 그 뒤 폴더에 남은 기록."""
        made.append(1)
        repo, rv = (os.path.join(d, f"base{len(made)}", n) for n in ("repo", "review"))
        put(os.path.join(repo, "a.txt"), "one\n")
        for args in (["init", "-q"], ["add", "-A"], ["commit", "-qm", "c1"]):
            _git(repo, *args)
        put(os.path.join(repo, "a.txt"), "seen\n", "a")
        rc = write(repo, rv, out=open(os.devnull, "w"), **kw)
        for n in left:
            put(os.path.join(rv, n), "지적 하나\n")
        return repo, rv, files(rv) if rc == 0 else {}

    def again(repo, rv, **kw):
        out = io.StringIO()
        return write(repo, rv, out=out, **kw), files(rv), out.getvalue()
    with mock.patch.dict(os.environ, env):
        repo, rv, first = begin()
        head = _git(repo, "rev-parse", "HEAD").decode()
        _git(repo, "tag", "-a", "v1", "-m", "v1")
        ends = [again(repo, os.path.join(d, f"end{i}"), **kw)[1]["diff.base"] for i, kw in enumerate(({"base": "v1"}, {"end": "HEAD"}))]
        check("f1426-base-recorded", first.get("diff.base") == f"{head}WORKTREE\n" and ends == [f"{head}WORKTREE\n", head + head], (first, ends))
        put(os.path.join(repo, "a.txt"), "more\n", "a")
        rc, now, _ = again(repo, rv)
        check("f1470-no-record-overwrites", rc == 0 and now["diff.tree"] != first["diff.tree"] and "+more" in now["diff.patch"], now)

        repo, rv, first = begin()   # 눈의 판정이 아직 파일로 없어도 고친 줄을 떴으면 열린 리뷰다
        put(os.path.join(repo, "a.txt"), "fixed\n", "a")
        write(repo, rv, fix=True, out=open(os.devnull, "w"))
        put(os.path.join(repo, "a.txt"), "again\n", "a")
        rc, now, _ = again(repo, rv)
        fixes = again(repo, rv, fix=True)[1]["fix.patch"]
        check("f1470-rewrite-keeps-fix-lines", rc == 0 and now["diff.tree"] == first["diff.tree"] and "+again" in now["diff.patch"]
              and "+fixed" in fixes and "+again" in fixes and "+seen" not in fixes, (now, fixes))
        _git(repo, "commit", "-qam", "c2")
        rc, now, said = again(repo, rv)
        check("f1470-rewrite-keeps-first-base", rc == 0 and now["diff.base"] == first["diff.base"] and "+seen" in now["diff.patch"] and "처음 바탕" in said, (now, said))

        kept = []
        for name in ("self-review.md", "gpt-review.md", "gpt-review-ab12.json", "gpt-validate-1.json", "notes.md"):
            repo, rv, first = begin(name)
            put(os.path.join(repo, "a.txt"), "more\n", "a")
            kept.append(again(repo, rv)[1]["diff.tree"] == first["diff.tree"])
        check("f1470-verdict-only-keeps", kept == [True] * 4 + [False], kept)

        repo, rv, first = begin("gpt-review.md", end="HEAD")
        _git(repo, "commit", "-qam", "c2")
        was = files(rv)
        got = [again(repo, rv, **kw) for kw in ({"end": "HEAD"}, {})] + [again(repo, rv, end="HEAD~1")[:1]]
        check("f1470-other-end-refused", [g[0] for g in got] == [2, 2, 0] and all(g[1] == was and "`--new`" in g[2] for g in got[:2]), got)

        repo, rv, first = begin("gpt-review.md")
        os.remove(os.path.join(rv, "diff.base"))
        rc, now, said = again(repo, rv)
        check("f1470-no-base-refused", rc == 2 and now == {k: v for k, v in {**first, "gpt-review.md": "지적 하나\n"}.items() if k != "diff.base"} and "`--new`" in said, (rc, now, said))

        fresh = []
        for left, argv in ((("self-review.md", "fix.patch", "diff.closed"), []), (("self-review.md", "fix.patch"), ["--new"])):
            repo, rv, first = begin(*left)
            _git(repo, "commit", "-qam", "c2")
            put(os.path.join(repo, "a.txt"), "next\n", "a")
            with contextlib.redirect_stdout(io.StringIO()):
                rc = main(["--write", *argv, "--repo", repo, "--out", rv])
            now = files(rv)
            fresh.append((rc, now["diff.base"] != first["diff.base"], now["diff.tree"] != first["diff.tree"], "+seen" in now["diff.patch"], sorted(now), now["self-review.md"]))
        want = (0, True, True, False, ["diff.base", "diff.patch", "diff.prev.patch", "diff.tree", "fix.prev.patch", "self-review.md"], "지적 하나\n")
        check("f1470-closed-starts-fresh", fresh[0] == want, fresh[0])
        check("f1470-new-flag-overwrites", fresh[1] == want, fresh[1])


def self_test():
    listing = bool(os.environ.get("FZ_SELFTEST_LIST"))
    passed, fails = 0, []

    class Sink:
        def __init__(self):
            self.text = ""

        def write(self, s):
            self.text += s

    def check(name, cond, got):
        nonlocal passed
        if cond:
            passed += 1
            if listing:
                print(f"PASS {name}")
        else:
            fails.append(name)
            print(f"FAIL {name}: {got}")

    env = dict(os.environ, GIT_AUTHOR_NAME="fixture-user", GIT_AUTHOR_EMAIL="t@t", GIT_COMMITTER_NAME="fixture-user", GIT_COMMITTER_EMAIL="t@t")
    with tempfile.TemporaryDirectory(prefix="fz-review-diff-") as d:
        base_cells(check, d)
        repo = os.path.join(d, "repo")
        os.makedirs(os.path.join(repo, "c"))
        with open(os.path.join(repo, "a.txt"), "w") as fh:
            fh.write("a\n")
        with open(os.path.join(repo, "gone.txt"), "w") as fh:
            fh.write("g\n")
        for args in (["init", "-q"], ["add", "a.txt", "gone.txt"], ["commit", "-q", "-m", "base"]):
            subprocess.run(["git"] + args, cwd=repo, env=env, check=True, stdout=subprocess.DEVNULL)
        os.remove(os.path.join(repo, "gone.txt"))
        for rel in ("b.txt", "c/d.txt"):
            with open(os.path.join(repo, rel), "w") as fh:
                fh.write("new\n")
        with open(os.path.join(repo, "a.txt"), "w") as fh:
            fh.write("a2\n")

        def diff_of(*news):
            parts = [subprocess.run(["git", "-C", repo, "diff"], stdout=subprocess.PIPE).stdout.decode()]
            for n in news:
                parts.append(subprocess.run(["git", "-C", repo, "diff", "--no-index", "/dev/null", n],
                                            stdout=subprocess.PIPE).stdout.decode())
            p = os.path.join(d, "diff-%d.patch" % len(news))
            with open(p, "w") as fh:
                fh.write("".join(parts))
            return p

        s1, s2, s3 = Sink(), Sink(), Sink()
        rc1 = run(diff_of("b.txt"), repo, s1)
        rc2 = run(diff_of("b.txt", "c/d.txt"), repo, s2)
        rc3 = run(diff_of(), d, s3)
        check("f270-untracked-missing", rc1 == 1 and "MISSING c/d.txt" in s1.text and "MISSING b.txt" not in s1.text and rc2 == 0,
              f"{rc1} {rc2} {s1.text.strip()}")
        fake = os.path.join(d, "hunk.patch")
        with open(fake, "w") as fh:
            fh.write("diff --git a/a.txt b/a.txt\n--- a/a.txt\n+++ b/a.txt\n@@ -1,2 +1,2 @@\n--- /dev/null\n+++ b/c/d.txt\n")
        check("hunk-lines-not-headers", new_in_diff(open(fake).read(), repo) == set(), new_in_diff(open(fake).read(), repo))
        # 빈 파일 · 바이너리(---/+++ 짝 없음) · 따옴표 경로(비ASCII) · 공백 경로 — 덧붙였으면 MISSING 이 아니다
        with open(os.path.join(repo, "empty.txt"), "w"):
            pass
        with open(os.path.join(repo, "img.png"), "wb") as fh:
            fh.write(b"\x89PNG\x00\x01")
        for rel in ("\ud55c\uae00.txt", "c/a b.txt"):
            with open(os.path.join(repo, rel), "w") as fh:
                fh.write("x\n")
        news = ("b.txt", "c/d.txt", "empty.txt", "img.png", "\ud55c\uae00.txt", "c/a b.txt")
        s5 = Sink()
        rc5 = run(diff_of(*news), repo, s5)
        check("f270-headerless-new-files", rc5 == 0 and "MISSING" not in s5.text, f"{rc5} {s5.text.strip()}")
        # WORK_DIR 이 저장소 안 — 검사기 입력(diff 파일)과 리뷰 산출물을 신규 소스로 요구하지 않는다
        wd = os.path.join(repo, "TICKET-1")
        os.makedirs(os.path.join(wd, "review"))
        os.makedirs(os.path.join(wd, "plan"))
        with open(os.path.join(wd, "plan", "plan-final.md"), "w") as fh:
            fh.write("plan\n")
        inside = os.path.join(wd, "review", "diff.patch")
        with open(diff_of(*news)) as src, open(inside, "w") as dst:
            dst.write(src.read())
        s6, s7 = Sink(), Sink()
        rc6 = run(inside, repo, s6, work_dir=wd)
        rc7 = run(inside, repo, s7)
        check("f270-workdir-artifacts-excluded", rc6 == 0 and "generated-excluded=2" in s6.text
              and rc7 == 1 and "MISSING TICKET-1/plan/plan-final.md" in s7.text and "review/diff.patch" not in s7.text,
              f"{rc6} {s6.text.strip()} / {rc7} {s7.text.strip()}")
        # F-724 — wave 리뷰 입력 빌더 꼴: add -N . 뒤 diff 는 삭제를 잃는다 · git diff HEAD 는 담는다
        sub = lambda *a: subprocess.run(["git", "-C", repo] + list(a), stdout=subprocess.PIPE, stderr=subprocess.DEVNULL).stdout.decode()
        sub("add", "-N", ".")
        lossy = sub("diff")
        sub("reset", "-q")
        full = sub("diff", "HEAD") + "".join(subprocess.run(["git", "-C", repo, "diff", "--no-index", "/dev/null", n],
                                                              stdout=subprocess.PIPE).stdout.decode() for n in news)
        p1, p2 = os.path.join(d, "lossy.patch"), os.path.join(d, "full.patch")
        open(p1, "w").write(lossy)
        open(p2, "w").write(full)
        s8, s9 = Sink(), Sink()
        rc8, rc9 = run(p1, repo, s8, work_dir=wd), run(p2, repo, s9, work_dir=wd)
        check("f724-deleted-file-missing — add -N . ; git diff 는 지운 gone.txt 를 잃어 1 · git diff HEAD 는 0",
              "gone.txt" not in deleted_in_diff(lossy, repo) and "gone.txt" in deleted_in_diff(full, repo) and rc8 == 1 and "MISSING-DELETED gone.txt" in s8.text and rc9 == 0 and "missing-deleted=0" in s9.text,
              f"{rc8} {s8.text.strip()[-200:]} / {rc9} {s9.text.strip()[-200:]}")
        s4 = Sink()
        check("unreadable-or-not-repo-unrun", rc3 == 2 and run(os.path.join(d, "none.patch"), repo, s4) == 2, f"{rc3} {s3.text}")
        # 뜨기 — 신규 · 삭제 · 바이너리 · 비ASCII · 옮긴 파일이 한 번에 들어가고, 인덱스 · 산출물 폴더는 그대로다. add -N 이 올라간 인덱스에서도 같다
        out_dir = os.path.join(wd, "review")
        before = sub("status", "--porcelain", "-z")
        s10, s11, s12, s13 = Sink(), Sink(), Sink(), Sink()
        rc10 = write(repo, out_dir, out=s10)
        text10 = open(os.path.join(out_dir, "diff.patch"), encoding="utf-8").read()
        rc_check = run(os.path.join(out_dir, "diff.patch"), repo, Sink(), work_dir=out_dir)
        sub("add", "-N", ".")
        rc11 = write(repo, out_dir, out=s11)
        text11 = open(os.path.join(out_dir, "diff.patch"), encoding="utf-8").read()
        sub("reset", "-q")
        check("write-covers-everything", rc10 == 0 and rc_check == 0 and text10 == text11 and "b/한글.txt" in text10 and "review/diff" not in text10
              and "gone.txt" in deleted_in_diff(text10, repo) and before == sub("status", "--porcelain", "-z")
              and os.path.exists(os.path.join(out_dir, "diff.prev.patch")), f"{rc10} {rc_check} {rc11} {s10.text} {text10[:300]}")
        rc12 = write(repo, out_dir, fix=True, out=s12)
        empty = open(os.path.join(out_dir, "fix.patch"), encoding="utf-8").read()
        with open(os.path.join(repo, "b.txt"), "a") as fh:
            fh.write("fixed\n")
        write(repo, out_dir, fix=True, out=s13)
        fixed = open(os.path.join(out_dir, "fix.patch"), encoding="utf-8").read()
        check("write-fix-only-later-lines", rc12 == 0 and empty == "" and "files=0" in s12.text and "+fixed" in fixed and "+new" not in fixed
              and "files=1" in s13.text, f"{rc12} {s12.text} {fixed[:200]}")
        check("f1213-later-files-listed", "바뀐 파일: b.txt —" in s13.text
              and "⚠️" not in s12.text, f"{s12.text} {s13.text}")
        # F-1394 — 마감이 보는 낡음: 방금 뜬 것 · 뜬 뒤 더 고친 것 · 파일이 없는 것
        dry = lambda: check_fix(repo, out_dir, out=Sink())   # noqa: E731
        with contextlib.redirect_stdout(Sink()):
            cli = [main([how, "--repo", repo, "--out", out_dir]) for how in ("--check-fix", "--write-fix", "--check-fix")]
        check("write-and-check-from-the-command-line", cli == [0, 0, 0], cli)
        got = [dry()]
        with open(os.path.join(repo, "b.txt"), "a") as fh:
            fh.write("again\n")
        got.append(dry())
        os.remove(os.path.join(out_dir, "fix.patch"))
        got += [dry(), os.path.exists(os.path.join(out_dir, "fix.patch"))]
        check("f1394-stale-fix-patch-seen", got == [0, 1, 1, False], got)
        # 작업 폴더의 계획 · 기록은 diff 에도 고친 줄에도 섞이지 않는다 · --end 뒤의 --write-fix 는 그 뒤에 고친 것만 낸다
        s17, s18 = Sink(), Sink()
        write(repo, out_dir, out=s17, work_dir=wd)
        body17 = open(os.path.join(out_dir, "diff.patch"), encoding="utf-8").read()
        with open(os.path.join(wd, "plan", "plan-final.md"), "a") as fh:
            fh.write("later\n")
        write(repo, out_dir, fix=True, out=s18, work_dir=wd)
        check("work-dir-left-out", "TICKET-1/" not in body17 and "b/한글.txt" in body17 and "files=0" in s18.text, f"{s17.text} {s18.text}")
        # .gitignore 에 든 작업 폴더 — 실제 저장소의 흔한 배치다. 제외 경로로 적으면 git add 가 거부한다
        ig = os.path.join(repo, "IGNORED")
        os.makedirs(os.path.join(ig, "plan"))
        with open(os.path.join(ig, "plan", "x.md"), "w") as fh:
            fh.write("p\n")
        with open(os.path.join(repo, ".git", "info", "exclude"), "a") as fh:
            fh.write("IGNORED/\n")
        s22, s23 = Sink(), Sink()
        rc22 = write(repo, os.path.join(ig, "review"), out=s22, work_dir=ig)
        rc23 = write(repo, os.path.join(ig, "review"), fix=True, out=s23, work_dir=ig)
        body22 = open(os.path.join(ig, "review", "diff.patch"), encoding="utf-8").read() if rc22 == 0 else ""
        check("ignored-work-dir", rc22 == 0 and rc23 == 0 and "IGNORED/" not in body22 and "b/한글.txt" in body22 and "files=0" in s23.text, f"{rc22} {s22.text} {s23.text}")
        global GIT_TIMEOUT
        keep, GIT_TIMEOUT = GIT_TIMEOUT, 0.0001
        try:
            rc24, sets24 = write(repo, os.path.join(d, "slow"), out=Sink()), status_sets(repo)
        finally:
            GIT_TIMEOUT = keep
        check("git-timeout-is-unrun", rc24 == 2 and sets24 == (None, None), f"{rc24} {sets24}")
        s19, s20 = Sink(), Sink()
        ended = os.path.join(d, "ended")   # 끝이 다른 대상은 다른 폴더의 리뷰다
        write(repo, ended, base="HEAD", end="HEAD", out=s19, work_dir=wd)
        write(repo, ended, fix=True, out=s20, work_dir=wd)
        check("fix-after-end-starts-from-work-tree", "files=0" in s19.text and "files=0" in s20.text, f"{s19.text} {s20.text}")
        s21 = Sink()
        check("work-dir-is-repo-root-unrun", write(repo, out_dir, out=s21, work_dir=repo) == 2 and "저장소 루트" in s21.text, s21.text)
        # 승인한 쓰기 범위 밖 파일 — 알리기만 한다(exit 0). 바뀐 파일 셋 가운데 무엇이 밖으로 나오는지로 가른다
        def scoped(body, plan=True, read="", fix=False):
            sd = os.path.join(d, "scoped")
            if not fix:   # 고침 diff 는 앞에서 뜬 트리가 있어야 한다
                shutil.rmtree(sd, ignore_errors=True)
                os.makedirs(os.path.join(sd, "plan") if plan else sd)
            for name, text in (("write-scope.txt", body), ("read-scope.txt", read)):
                if text:
                    with open(os.path.join(sd, "plan", name), "w", encoding="utf-8") as fh:
                        fh.write(text)
            s = Sink()
            rc = write(repo, os.path.join(sd, "review"), fix=fix, out=s, work_dir=sd)
            return rc, [ln for ln in s.text.splitlines() if ln.startswith("WRITE-SCOPE")]

        names = sorted(new_in_diff(body22, repo) | deleted_in_diff(body22, repo) | {"a.txt"})
        every = "\n".join(names) + "\n"
        rc_all, all_in = scoped(every)
        check("write-scope-inside", rc_all == 0 and not all_in, f"{names} {all_in}")
        rc_one, one = scoped(every.replace("a.txt\n", ""))
        check("write-scope-outside", rc_one == 0 and one == [f"WRITE-SCOPE outside=1 of {len(names)} — a.txt"], f"{rc_one} {one}")
        rc_dir, folder = scoped("c/\n")
        under = sum(n.startswith("c/") for n in names)
        check("write-scope-folder", rc_dir == 0 and under > 0 and len(folder) == 1 and f"outside={len(names) - under} of" in folder[0] and "c/d.txt" not in folder[0],
              f"{rc_dir} {under} {folder}")
        rc_same, same = scoped(every.replace("a.txt\n", "c/a.txt\n"))   # c/a.txt 가 저장소에 없으면 접두 차이로 보고, 있으면 다른 파일이다
        os.makedirs(os.path.join(repo, "c"), exist_ok=True)
        with open(os.path.join(repo, "c", "a.txt"), "w", encoding="utf-8") as fh:
            fh.write("x\n")
        rc_twin, twin = scoped(every.replace("a.txt\n", "c/a.txt\n"))
        os.unlink(os.path.join(repo, "c", "a.txt"))
        check("write-scope-same-name-elsewhere", (rc_same, rc_twin) == (0, 0) and not same and len(twin) == 1 and twin[0].endswith("— a.txt"), f"{same} {twin}")
        top = subprocess.run(["git", "-C", repo, "rev-parse", "--show-toplevel"], capture_output=True, text=True).stdout.strip()
        spelled = [scoped(every.replace("a.txt\n", x + "\n", 1))[1] for x in (top + "/a.txt", "./a.txt")]
        check("write-scope-absolute-or-dot-entry", spelled == [[], []], str(spelled))
        gone = scope_note(os.path.join(d, "scoped"), [("D", ["m/zz.md"]), ("M", ["zz.md"])], repo) if scoped("m/zz.md\n") else None   # m/zz.md 는 저장소에 없다 = 이번에 지웠다
        check("write-scope-deleted-entry-hides-nothing", gone == "WRITE-SCOPE outside=1 of 2 — zz.md", str(gone))
        moved = scope_note(os.path.join(d, "scoped"), [("R100", ["m/zz.md", "n/zz.md"]), ("M", ["zz.md"])], repo)   # m/zz.md 를 n/zz.md 로 옮겼다
        check("write-scope-moved-entry-hides-nothing", moved == "WRITE-SCOPE outside=2 of 2 — n/zz.md · zz.md", str(moved))
        froms = [scope_note(os.path.join(d, "scoped"), [(k, ["old/a.py", "m/zz.md"])], repo) for k in ("R100", "C100")]
        check("write-scope-move-out-of-scope", froms == ["WRITE-SCOPE outside=1 of 1 — old/a.py", ""], str(froms))
        attr = os.path.join(d, "attr")   # `diff=python` 저장소에서도 hunk 머리는 0열 문장이다
        os.makedirs(attr)
        for rel, body in ((".gitattributes", "*.py diff=python\n"), ("a.py", "def self_test():\n    pass\n\n\nLIMITS = {\n" + "".join(f'    "k{i}": {i},\n' for i in range(9)) + "}\n")):
            with open(os.path.join(attr, rel), "w", encoding="utf-8") as fh:
                fh.write(body)
        for cmd in (["init", "-q"], ["add", "-A"], ["-c", "core.hooksPath=/dev/null", "-c", "user.name=t", "-c", "user.email=t@example.invalid", "commit", "-qm", "b"]):
            subprocess.run(["git", "-C", attr, *cmd], capture_output=True, stdin=subprocess.DEVNULL, timeout=30)
        with open(os.path.join(attr, "a.py"), "a+", encoding="utf-8") as fh:
            fh.seek(0)
            s = fh.read().replace('"k7": 7', '"k7": 70')
            fh.truncate(0)
            fh.write(s)
        rc = write(attr, os.path.join(d, "attr-out"), out=Sink())
        with open(os.path.join(d, "attr-out", "diff.patch"), encoding="utf-8") as fh:
            head = [ln for ln in fh if ln.startswith("@@")]
        check("hunk-head-is-column-zero", rc == 0 and len(head) == 1 and head[0].rstrip().endswith("@@ LIMITS = {"), str(head))
        mv, plan = os.path.join(d, "mv"), os.path.join(d, "mv-work", "plan")   # 옛 경로는 diff 의 이름 바꿈 행에서 온다 — 부르는 쪽까지 잇는다
        os.makedirs(plan)
        with open(os.path.join(plan, "write-scope.txt"), "w", encoding="utf-8") as fh:
            fh.write("m/zz.md\n")
        os.makedirs(os.path.join(mv, "m"))
        with open(os.path.join(mv, "m", "zz.md"), "w", encoding="utf-8") as fh:
            fh.write("옮길 글\n" * 5)
        for args in (["init", "-q"], ["add", "."], ["commit", "-q", "-m", "base"], ["mv", "m", "n"]):
            subprocess.run(["git"] + args, cwd=mv, env=env, check=True, stdout=subprocess.DEVNULL)
        with open(os.path.join(mv, "zz.md"), "w", encoding="utf-8") as fh:   # 옛 경로와 끝이 같은 새 파일
            fh.write("다른 글\n")
        sm = Sink()
        write(mv, os.path.join(d, "mv-work", "review"), out=sm, work_dir=os.path.join(d, "mv-work"))
        check("write-scope-moved-entry-from-diff", "WRITE-SCOPE outside=2 of 2 — n/zz.md · zz.md" in sm.text, sm.text)
        link = os.path.join(d, "linked")
        os.symlink(top, link)
        check("write-scope-linked-absolute-entry", scoped(every.replace("a.txt\n", link + "/a.txt\n", 1))[1] == [], str(scoped(every.replace("a.txt\n", link + "/a.txt\n", 1))[1]))
        away = scoped(every.replace("a.txt\n", "/no-such-worktree/x/a.txt\n", 1))[1]
        deep = scoped(every.replace("a.txt\n", top + "/c/a.txt\n", 1))[1]   # 저장소 안 절대 경로지만 그 자리에 파일이 없다
        both = scoped(every.replace("a.txt\n", top + "/c/a.txt\nc/a.txt\n", 1))[1]   # 같은 파일을 상대 경로로도 적었으면 그 줄은 앞처럼 맞춘다
        check("write-scope-absolute-entry-is-not-a-suffix", deep == away and len(deep) == 1 and not both, f"{deep} {both}")
        check("write-scope-outside-absolute-hides-nothing", away == [f"WRITE-SCOPE outside=1 of {len(names)} — a.txt"], str(away))
        rc_none, none = scoped(None)
        check("write-scope-missing", rc_none == 0 and none == ["WRITE-SCOPE 미판정 — plan/write-scope.txt 없음"], f"{rc_none} {none}")
        os.makedirs(os.path.join(d, "unread", "plan"))
        with open(os.path.join(d, "unread", "plan", "write-scope.txt"), "w", encoding="utf-8") as fh:
            fh.write(every)
        os.chmod(fh.name, 0)
        su = Sink()
        rc_un = write(repo, os.path.join(d, "unread", "review"), out=su, work_dir=os.path.join(d, "unread"))
        check("write-scope-unreadable-is-a-note", os.geteuid() == 0 or rc_un == 0 and "WRITE-SCOPE 미판정 — plan/write-scope.txt 를 읽지 못했다(PermissionError)" in su.text, f"{rc_un} {su.text}")
        check("write-scope-no-plan-is-silent", scoped(None, plan=False) == (0, []), str(scoped(None, plan=False)))
        check("write-scope-read-scope-is-not-write", scoped(None, read=every) == (0, none), str(scoped(None, read=every)))
        _, mono = scoped("".join(f"mono/{n}\n" for n in names))   # 범위가 저장소 위 폴더 기준으로 적혔다
        check("write-scope-prefix-difference", mono == [], str(mono))
        scoped(every)
        extra = [os.path.join(repo, f"extra{i:02d}.txt") for i in range(12)]
        for p in extra:
            with open(p, "w", encoding="utf-8") as fh:
                fh.write("x\n")
        in_fix, many = scoped(None, fix=True), scoped(every)[1]
        for p in extra:
            os.unlink(p)
        check("write-scope-fix-is-silent", in_fix == (0, []), str(in_fix))   # 고치는 동안의 파일은 고침 diff 가 스스로 보인다
        check("write-scope-long-list-says-how-many-left", len(many) == 1 and "outside=12 of" in many[0] and many[0].endswith("extra09.txt · 생략 2"), str(many))
        s14, s15, s16 = Sink(), Sink(), Sink()
        fresh = os.path.join(d, "fresh")
        rcs = (write(d, fresh, out=s14), write(repo, fresh, fix=True, out=s15), write(repo, fresh, base="no-such-ref", out=s16))
        check("write-unrun", rcs == (2, 2, 2) and "앞 트리가 없다" in s15.text and not os.path.exists(os.path.join(fresh, "diff.patch")), rcs)
    print(f"self-test {passed}/{passed + len(fails)} passed")
    return 0 if not fails else 1


def main(argv):
    if argv[:1] == ["--self-test"]:
        return self_test()
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    how = ap.add_mutually_exclusive_group(required=True)
    how.add_argument("--diff", help="이미 뜬 diff — 빠진 파일을 대조한다")
    how.add_argument("--write", action="store_true", help="<out>/diff.patch 를 뜬다")
    how.add_argument("--write-fix", action="store_true", help="마지막 --write 뒤로 바뀐 것만 <out>/fix.patch 에 뜬다")
    how.add_argument("--check-fix", action="store_true", help="<out>/fix.patch 가 지금 고친 줄과 같은지 본다(쓰지 않는다)")
    ap.add_argument("--out", help="뜬 diff 를 둘 폴더")
    ap.add_argument("--base", default="HEAD", help="비교 기준(--write · 기본 HEAD)")
    ap.add_argument("--end", help="작업 트리 대신 이 커밋까지(--write)")
    ap.add_argument("--new", action="store_true", help="열린 리뷰를 두고 새 기준으로 시작한다(--write)")
    ap.add_argument("--repo", required=True)
    ap.add_argument("--work-dir", help="작업 폴더 — 저장소 안이면 뜨는 diff 와 untracked 대조에서 뺀다")
    a = ap.parse_args(argv)
    if a.write or a.write_fix or a.check_fix:
        if not a.out:
            ap.error("--write · --write-fix · --check-fix 에는 --out 이 있어야 한다")
        if a.check_fix:
            return check_fix(a.repo, a.out, end=a.end, work_dir=a.work_dir)
        return write(a.repo, a.out, base=a.base, end=a.end, fix=a.write_fix, work_dir=a.work_dir, new=a.new)
    return run(a.diff, a.repo, work_dir=a.work_dir)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
