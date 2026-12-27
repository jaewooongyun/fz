#!/usr/bin/env python3
# diff-parse: hunk-state — `--diff` 의 새 쪽 경로는 `diff --git` 뒤 머리 구간(첫 `@@` · `+++` 전)에서만 읽는다. 정규식 · 경로 풀이는 diff_anchors 의 것을 쓴다
"""review_brief.py — 피어 리뷰 브리프(관점 · 의도 글)의 목표 구조 닻 · 출처 경계를 기계로 판정하고 목표 참조 코드를 꺼낸다 (G1 · G5 · D3 · F-768).

왜: 사용자 노트의 `## 목표 구조` 는 두 모델이 같은 원천으로 받아야 하고(G1), 닻 경로는 리뷰 대상 커밋에 실재해야 하며(G5 — 없으면
'노트 낡음'), Lead 가 Workflow 에 넘기는 의도 글은 저장소 밖 개인 노트 경로를 실으면 안 된다(F-768). 셋 다 손 판정이면 빠진다 — 한 기계로 잰다.

부명령:
  check    --perspective P [--intent I] (--repo R --sha S | --tree DIR) --out F
           닻(레거시 포함)을 target SHA 의 **전체 트리**에서 확인 · 의도 글의 저장소 밖 경로 · 목표 절 대칭 → brief-check.json(C-4).
           트리 = `--repo R --sha S`(먼저 `cat-file -e S^{commit}` — 실패는 exit 2, 낡은 닻으로 낮추지 않는다) 또는
           `--tree DIR`(`git_prep.py tree` 산출 `swarm-tree-<40hex>` 만 — 다 푼 뒤에만 그 이름으로 옮긴다). `--tree` 는 git archive 를 푼
           폴더라 저장소 판과 다른 자리가 있다: export-ignore 경로는 없고 · 서브모듈은 빈 폴더 · symlink 는 따라가 읽고 · 대소문자를
           가리지 않는 파일 시스템이면 대소문자만 다른 경로도 있다고 답한다 — 기본은 `--repo --sha` 다.
           ⛔ Gather 의 `head/` · `target-ref/tree/` 는 바뀐 파일 · 닻만 든 부분 집합이라 받지 않는다(이름으로 거부)
  recent   --repo R --base REF [--months 6] --out F
           REF 커밋 시각 기준 N개월 창의 추가 파일(C-5) — 로그는 REF 에서만(PR 자기 커밋 제외) · 경로마다 첫 추가 시각.
           이름 바꾸기는 추가로 세지 않는다(`--find-renames` 고정 — 사용자 설정 diff.renames 와 무관)
  snapshot --perspective P (--repo R --sha S | --tree DIR) [--recent TSV] [--diff PATCH] --out OUTDIR
           목표 절의 닻(레거시 줄 제외) → `OUTDIR/tree/<경로>` · `--recent` 면 최근 추가 파일 본문도 같은 SHA 에서(C-5b).
           목표 절이 없으면 본문을 꺼내지 않는다(OUTDIR 에는 recent-additions.tsv 만 남는다 — 절 없으면 지금과 같다 · G1).
           상한 파일 400 · 합계 20MB · 파일당 1MB 초과 건너뜀 — 멈추거나 건너뛰면 `OUTDIR/TRUNCATED` 에 사유 · 수
  --self-test

공용 함수(잎 모듈 — ⛔ 소비자 check_evidence_slots · check_comment_worthy · render_review · review_merge · gpt_kinds 를 import 하지 않는다):
  open_tree(repo, sha, tree) → Tree(exists · size · read_bytes · read_text · list_files · all_files · sha · root) · parse_target(text) · brief_status(work_dir, tier) ·
  intent_echo_ok(work_dir) · limits_preserved(review, work_dir)

exit: check 0 ok(낡은 닻 · 닻 없는 줄은 stderr `NOTE-STALE` 한 줄) · 1 reject(저장소 밖 경로 · 대칭 누락) · 2 판정 불가(트리 · SHA 없음 ·
      인자 오류 — --out 에 verdict `unrun` 을 쓴다 · ⛔ 통과 아님)
      recent · snapshot 0 성공 · 2 판정 불가(얕은 이력 · git 실패 · 입력을 못 읽음 — recent 는 출력 파일을 만들지 않는다)
      --self-test 0 전건 통과 · 1 실패 · 2 미실행(git 부재 · 임시 저장소 준비 실패 — ⛔ 통과 아님)
Python 3.9 stdlib 전용.
"""
from __future__ import annotations

import argparse
import calendar
import datetime as dt
import hashlib
import importlib.util
import io
import json
import os
import posixpath
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
if SCRIPT_DIR not in sys.path:
    sys.path.insert(0, SCRIPT_DIR)
import md_section  # noqa: E402 — 형제 모듈(절 추출 공용 · F-335 ⑰)

OK, REJECT, UNRUN = 0, 1, 2


def is_deep(tier) -> bool:
    """tier.txt 숫자 → 깊은 실행인가. 새 폴더는 1 · 3 이고 옛 폴더의 2(세 렌즈만)도 깊은 실행으로 읽는다."""
    return tier is not None and tier >= 2


SCHEMA = 1
PERSPECTIVE, INTENT, TARGET_JSON, WORKFLOW_RESULT = "review-perspective.md", "intent-context.md", "target.json", "workflow-result.json"
BRIEF_CHECK = os.path.join("evidence", "brief-check.json")
RECENT_TSV, UNRUN_SUFFIX = os.path.join("target-ref", "recent-additions.tsv"), ".unrun"   # recent 산출 자리(SKILL) · 실패 표지 접미
TARGET_H = re.compile(r"^##[ \t]+목표 구조[ \t]*$", re.M)   # 제목 줄 끝까지 — `## 목표 구조 메모` 는 다른 절이다
BULLET = re.compile(r"^[ \t]*[-*+][ \t]+(.*?)\s*$")
ANCHOR_KEY = re.compile(r"(?:닻|(?i:anchor))[ \t]*:")
TICK = re.compile(r"[ \t]*`([^`\n]+)`")
TICK_SEP = re.compile(r"[ \t]*[·,]")                       # 닻 사이 구분 — ` · ` (쉼표도 받는다)
LINE_SUFFIX = re.compile(r":\d+(?:-\d+)?$")
LEGACY = ("레거시", "legacy")
TREE_NAME = re.compile(r"swarm-tree-([0-9a-f]{40})")
SHA_RE = re.compile(r"[0-9a-fA-F]{7,64}")
REF_RE = re.compile(r"[^\s-]\S*")                          # 옵션 꼴('-' 시작) · 공백 든 ref 는 git 에 넘기지 않는다
PATH_SPLIT = re.compile(r"[\s`'\"()<>\[\]{}|,;=]+")
HOME_PATH = re.compile(r"~[\w.-]*/")                       # `~/…` · `~user/…` — 맨 `~` 는 범위 표기(`C-1 ~ C-12`)라 경로가 아니다
LINE_END = re.compile(r"[ \t\r]*(?:\n|\Z)")
MAX_FILES, MAX_BYTES, MAX_FILE = 400, 20 * 1024 * 1024, 1024 * 1024
DIFF_ANCHORS = os.path.join(SCRIPT_DIR, "diff_anchors.py")


class Unrun(Exception):
    """판정 불가 — CLI 는 exit 2 로 바꾼다. ⛔ 통과로도 '낡음' 으로도 읽지 않는다."""


class TreeUnavailable(Unrun):
    """대상 트리를 읽을 수 없다(저장소 · 커밋 없음 · 받지 않는 폴더 · 폴더 밖 symlink) — 소비자는 exit 2 로 바꾼다."""


def say(msg: str) -> None:
    print(f"review_brief: {msg}", file=sys.stderr)


def inside(path: str, root: str) -> bool:
    """두 경로 모두 realpath 를 거친 뒤에 부른다($TMPDIR 의 /var → /private/var 처럼 한쪽만 풀면 전부 밖이 된다)."""
    return path == root or path.startswith(root.rstrip(os.sep) + os.sep)


def norm_rel(path) -> str | None:
    """저장소 상대 경로 정규화 — 절대 경로 · 루트 밖(`..`) · 빈 경로는 None(트리 안에 없다). exists · 읽기 · snapshot 대상 경로가 함께 쓴다."""
    if not isinstance(path, str):
        return None
    p = path.strip()
    if not p or p.startswith("/") or "\0" in p:
        return None
    n = posixpath.normpath(p)
    if n in (".", "..") or n.startswith("../"):
        return None
    return n


def file_sha(path: str) -> str | None:
    """파일 바이트의 sha256 hex · 없거나 못 읽으면 None. check 의 inputs 와 brief_status 가 같은 함수를 쓴다."""
    try:
        with open(path, "rb") as fh:
            return hashlib.sha256(fh.read()).hexdigest()
    except OSError:
        return None


def load_json(path: str):
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return None


def write_atomic(path: str, data: str) -> None:
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".review-brief-", dir=os.path.dirname(os.path.abspath(path)))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(data)
        os.replace(tmp, path)
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise


# ── 트리 읽기 ─────────────────────────────────────────────────────
GIT_ISOLATE = ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_OBJECT_DIRECTORY", "GIT_ALTERNATE_OBJECT_DIRECTORIES", "GIT_COMMON_DIR")


def git_env() -> dict:
    """부모 환경에서 저장소를 바꾸는 GIT_* 를 뺀 환경 — 훅 · 다른 저장소 안에서 불려도 `-C <repo>` 저장소만 읽는다(scripts/removal_history.py 선례)."""
    return {k: v for k, v in os.environ.items() if k not in GIT_ISOLATE}


def _walk_error(e):
    raise TreeUnavailable(f"트리 폴더를 다 읽지 못했다 — {e}")


class Tree:
    """target SHA 의 전체 트리. `sha` = 그 커밋(40자) · 경로는 저장소 상대(norm_rel 를 거친다).
    - Important: 없음(False · None · [])과 못 읽음(TreeUnavailable)을 섞지 않는다 — 구현마다 읽기 실패는 TreeUnavailable 로 올린다."""
    sha: str | None = None
    root: str = ""

    def exists(self, rel) -> bool:          # 파일 · 폴더 모두
        raise NotImplementedError

    def size(self, rel) -> int | None:      # 파일(blob)만 — 폴더 · 서브모듈 · 없음은 None
        raise NotImplementedError

    def read_bytes(self, rel) -> bytes | None:
        raise NotImplementedError

    def list_files(self, rel) -> list:      # 폴더면 그 아래 파일 전부(재귀) · 파일이면 [rel] · 없으면 []
        raise NotImplementedError

    def all_files(self) -> list:            # 트리 전체 파일(저장소 상대) — 이름 · 경로 끝으로 파일을 찾는 색인(review_merge F-765)
        raise NotImplementedError

    def read_text(self, rel) -> str | None:
        b = self.read_bytes(rel)
        return None if b is None else b.decode("utf-8", "replace")


class _RepoTree(Tree):
    def __init__(self, repo: str, sha: str):
        if not isinstance(sha, str) or not SHA_RE.fullmatch(sha):
            raise TreeUnavailable(f"--sha 는 16진 7~64자다(리비전 식 · 옵션 꼴 아님): {sha!r}")
        if not isinstance(repo, str) or not os.path.isdir(repo):
            raise TreeUnavailable(f"저장소 폴더가 없다: {repo!r}")
        self.repo = repo
        if self._git("cat-file", "-e", f"{sha}^{{commit}}").returncode != 0:
            raise TreeUnavailable(f"{repo} 에 커밋 {sha} 가 없다 — 판정 불가(낡은 닻이 아니다 · git_prep.py fetch 로 가져온 뒤 다시)")
        full = self._git("rev-parse", "--verify", "--quiet", f"{sha}^{{commit}}")
        top = self._git("rev-parse", "--show-toplevel")
        if full.returncode != 0 or top.returncode != 0:
            raise TreeUnavailable(f"커밋 · 저장소 루트를 풀지 못했다: {repo}")
        self.root = os.path.realpath(repo)
        if os.path.realpath(top.stdout.decode("utf-8", "surrogateescape").strip()) != self.root:
            raise TreeUnavailable(f"--repo 는 git 루트여야 한다(경로 기준이 루트다): {repo}")
        self.sha = full.stdout.decode().strip()   # 짧은 --sha 도 40자로 — brief_status 가 target.json sha 와 같음으로 대조한다

    def _git(self, *args, stdin: bytes | None = None):
        try:
            return subprocess.run(["git", "--literal-pathspecs", "-C", self.repo, *args], input=stdin, env=git_env(),
                                  stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        except OSError as e:
            raise TreeUnavailable(f"git 을 돌리지 못했다 — {e}")

    def _info(self, rel):
        """(oid, 종류 blob · tree · submodule, 크기 | None) · 없으면 None. ⛔ git 실패 · 못 읽는 응답은 TreeUnavailable."""
        n = norm_rel(rel)
        if n is None or "\n" in n:
            return None
        r = self._git("cat-file", "--batch-check", stdin=f"{self.sha}:{n}\n".encode("utf-8", "surrogateescape"))
        line = r.stdout.decode("utf-8", "replace").strip()
        if r.returncode != 0:
            raise TreeUnavailable(f"git cat-file 실패(rc {r.returncode}) — {n} 판정 불가")
        if line.endswith(" missing"):
            return None
        parts = line.split()
        if len(parts) == 3 and parts[1] in ("blob", "tree") and parts[2].isdigit():
            return parts[0], parts[1], int(parts[2])
        if len(parts) == 3 and parts[1] == "commit":       # gitlink — 그 커밋이 이 저장소에 있으면 commit 으로 답한다
            return parts[0], "submodule", None
        if len(parts) == 2 and parts[1] == "submodule":   # gitlink — 그 커밋이 없으면 submodule 로 답한다
            return parts[0], "submodule", None
        raise TreeUnavailable(f"git cat-file 응답을 읽지 못했다 — {n}: {line[:80]!r}")

    def exists(self, rel) -> bool:
        return self._info(rel) is not None

    def _blob(self, rel):
        i = self._info(rel)
        return (i[0], i[2]) if i and i[1] == "blob" else None

    def size(self, rel):
        b = self._blob(rel)
        return None if b is None else b[1]

    def read_bytes(self, rel):
        b = self._blob(rel)
        if b is None:
            return None
        r = self._git("cat-file", "blob", b[0])
        if r.returncode != 0:
            raise TreeUnavailable(f"git cat-file blob 실패(rc {r.returncode}) — {rel}")
        return r.stdout

    def list_files(self, rel) -> list:
        n = norm_rel(rel)
        if n is None:
            return []
        r = self._git("ls-tree", "-r", "-z", "--name-only", self.sha, "--", n)   # -z — 따옴표 8진 인용 없이
        if r.returncode != 0:
            raise TreeUnavailable(f"git ls-tree 실패(rc {r.returncode}) — {n}")
        names = [x.decode("utf-8", "surrogateescape") for x in r.stdout.split(b"\0") if x]
        return [x for x in names if x == n or x.startswith(n + "/")]

    def all_files(self) -> list:
        r = self._git("ls-tree", "-r", "-z", "--name-only", self.sha)
        if r.returncode != 0:
            raise TreeUnavailable(f"git ls-tree 실패(rc {r.returncode}) — 색인 판정 불가")
        return [x.decode("utf-8", "surrogateescape") for x in r.stdout.split(b"\0") if x]


class _DirTree(Tree):
    def __init__(self, path: str):
        p = os.path.normpath(path) if isinstance(path, str) and path else ""
        m = TREE_NAME.fullmatch(os.path.basename(p))
        if not m:
            raise TreeUnavailable(f"--tree 는 git_prep.py tree 산출 폴더(swarm-tree-<40hex>)만 받는다 — head/ · target-ref/tree/ 는 부분 집합이다: {path!r}")
        if os.path.islink(p) or not os.path.isdir(p):
            raise TreeUnavailable(f"--tree 가 폴더가 아니거나 symlink 다: {path}")
        self.root = os.path.realpath(p)
        self.sha = m.group(1)

    def _path(self, rel):
        """실제 경로 · 없으면 None. 실제 위치가 트리 폴더 밖(symlink)이면 TreeUnavailable — 접근하는 경로마다 본다."""
        n = norm_rel(rel)
        if n is None:
            return None
        p = os.path.join(self.root, n)
        if not inside(os.path.realpath(p), self.root):
            raise TreeUnavailable(f"{n} 이 트리 폴더 밖을 가리킨다(symlink) — 판정 불가")
        try:
            os.lstat(p)
        except (FileNotFoundError, NotADirectoryError):
            return None
        except OSError as e:                      # 권한 · I/O — 없음이 아니라 못 읽음
            raise TreeUnavailable(f"{n} 를 조회하지 못했다 — {e}") from e
        return p

    def exists(self, rel) -> bool:
        p = self._path(rel)
        if p is None:
            return False
        try:
            os.stat(p)
        except (FileNotFoundError, NotADirectoryError):
            return False                          # 끊긴 symlink
        except OSError as e:
            raise TreeUnavailable(f"{rel} 를 조회하지 못했다 — {e}") from e
        return True

    def size(self, rel):
        p = self._path(rel)
        return os.path.getsize(p) if p is not None and os.path.isfile(p) else None

    def read_bytes(self, rel):
        p = self._path(rel)
        if p is None or not os.path.isfile(p):
            return None
        try:
            with open(p, "rb") as fh:
                return fh.read()
        except OSError as e:
            raise TreeUnavailable(f"{rel} 을 읽지 못했다 — {e}") from e

    def all_files(self) -> list:
        out = []
        for d, dirs, files in os.walk(self.root, onerror=_walk_error):   # symlink 폴더는 따라가지 않는다(os.walk 기본) — 트리 밖을 색인하지 않는다
            rel = os.path.relpath(d, self.root)
            out += [f if rel == "." else f"{rel}/{f}".replace(os.sep, "/") for f in files if not os.path.islink(os.path.join(d, f))]
        return sorted(out)

    def list_files(self, rel) -> list:
        p = self._path(rel)
        if p is None:
            return []
        if os.path.isfile(p) or os.path.islink(p):     # git 은 symlink 를 항목 하나로 본다 — 시작점 폴더 symlink 도 내려가지 않는다
            return [norm_rel(rel)]
        out = []
        for dirpath, dirnames, filenames in os.walk(p, onerror=_walk_error):   # followlinks=False — 하위 폴더 symlink 는 내려가지 않는다
            dirnames.sort()
            for f in sorted(filenames):
                r = os.path.relpath(os.path.join(dirpath, f), self.root).replace(os.sep, "/")
                q = self._path(r)
                if q is not None and os.path.isfile(q):
                    out.append(r)
        return sorted(out)                        # 전체 경로 순 — 저장소 판(ls-tree)과 같은 순서라 snapshot 상한이 같은 파일을 고른다


class _PartialDirTree(_DirTree):
    """부분 사본 폴더(gather base/ — 바뀐 파일의 base 판만) — 있는 파일의 원문만 읽는다. 이름 제약이 없다: 전체 트리가 아니라
    '없음' 을 판정에 쓰지 않는 자리(출처가 이 폴더를 가리킨 인용의 확인)에만 쓴다 · sha 없음."""
    def __init__(self, path: str):
        p = os.path.normpath(path) if isinstance(path, str) and path else ""
        if not p or os.path.islink(p) or not os.path.isdir(p):
            raise TreeUnavailable(f"부분 사본이 폴더가 아니거나 symlink 다: {path!r}")
        self.root = os.path.realpath(p)
        self.sha = None


def open_partial_tree(path) -> Tree:
    """부분 사본 폴더(review_merge --base-tree). 못 열면 TreeUnavailable."""
    return _PartialDirTree(path)


def open_tree(repo=None, sha=None, tree=None) -> Tree:
    """`--repo R --sha S` 또는 `--tree DIR` 중 하나. 받지 못하면 TreeUnavailable(⛔ 낡음 · 통과로 바꾸지 않는다)."""
    if tree is not None and repo is None and sha is None:
        return _DirTree(tree)
    if tree is None and repo is not None and sha is not None:
        return _RepoTree(repo, sha)
    raise TreeUnavailable("트리 읽기는 (--repo R --sha S) 또는 --tree DIR 중 하나다")


# ── 목표 절 ───────────────────────────────────────────────────────
def target_block(text: str) -> str | None:
    """`## 목표 구조` 절 — 제목 줄 + 본문, 끝 공백 제거. 없으면 None. 대칭 판정의 원문이다."""
    s = md_section.section((text or "").replace("\r\n", "\n"), TARGET_H, keep_heading=True)   # CRLF 관점 파일도 같은 절(F-780 m4)
    return None if s is None else s.rstrip()


def anchors_of(text: str) -> list:
    """`닻:` · `anchor:` 바로 뒤 백틱 경로 사슬(` · ` 로 잇는다)만 닻이다 — 규칙 문장 안의 백틱 낱말은 닻이 아니다. 끝 `:줄` 은 뗀다."""
    out = []
    for k in ANCHOR_KEY.finditer(text):
        pos = k.end()
        while True:
            m = TICK.match(text, pos)
            if not m:
                break
            a = LINE_SUFFIX.sub("", m.group(1).strip())
            if a and a not in out:
                out.append(a)
            pos = m.end()
            s = TICK_SEP.match(text, pos)
            if not s:
                break
            pos = s.end()
    return out


def parse_target(perspective_text: str) -> dict:
    """{declared, rules: [{line, text, legacy, anchors}]} — 글머리 한 줄 = 한 규칙(C-2). `line` = 관점 파일의 1-기준 줄 번호.

    글머리 아래 들여 쓴 줄은 그 규칙에 잇는다(빈 줄 · 들여 쓰지 않은 글에서 끊는다). legacy = `레거시` · `legacy` 로 시작하는 줄."""
    perspective_text = (perspective_text or "").replace("\r\n", "\n")   # CRLF 관점 파일도 목표 절을 찾는다(F-780 m4 · 줄 번호는 그대로)
    m = TARGET_H.search(perspective_text)
    if not m:
        return {"declared": False, "rules": []}
    head_line = perspective_text.count("\n", 0, m.start()) + 1
    body = md_section.section(perspective_text, TARGET_H) or ""
    rules, cur = [], None
    for i, raw in enumerate(body.split("\n")):
        if i == 0:                      # 제목 줄의 나머지(빈 글)
            continue
        b = BULLET.match(raw)
        if b:
            cur = {"line": head_line + i, "text": b.group(1)}
            rules.append(cur)
        elif cur is not None and raw.strip() and raw[:1] in " \t":
            cur["text"] += " " + raw.strip()
        else:
            cur = None
    for r in rules:
        r["legacy"] = r["text"].lstrip("*_ \t").lower().startswith(LEGACY)
        r["anchors"] = anchors_of(r["text"])
    return {"declared": True, "rules": rules}


def contains_block(intent: str, block: str) -> bool:
    """block 이 의도 글에 줄 단위로 글자 그대로 있는가 — 줄 머리에서 시작해 줄 끝(뒤 공백 허용)에서 끝나야 한다."""
    start = 0
    while True:
        i = intent.find(block, start)
        if i < 0:
            return False
        if (i == 0 or intent[i - 1] == "\n") and LINE_END.match(intent, i + len(block)):
            return True
        start = i + 1


def out_of_repo(text: str, root: str) -> list:
    """의도 글의 저장소 밖 경로 토큰 — 절대 경로(두 마디 이상 · root 밖 · 이 기기에 실재) · `~/…` · `$HOME/…` · `..` 마디가 루트를 벗어나는 상대 경로.

    `://` 가 든 토큰(URL)은 건너뛴다. 한 마디 절대 꼴(`/fz-peer-review` — 슬래시 명령)은 경로가 아니다. 저장소 안 경로(CLAUDE.md 포함)는 허용.
    절대 꼴은 실재할 때만 센다 — 렌즈가 읽을 수 없는 꼴(API 라우트 `/v1/users/me`)은 지침이 흘러들 통로가 아니다(F-768 의 개인 지침은 실재했다)."""
    root = os.path.realpath(root)
    out = []
    for raw in PATH_SPLIT.split((text or "").replace("${HOME}", "$HOME")):   # `{}` 가 토큰을 끊기 전에 한 꼴로
        t = raw.rstrip(",:;!?")
        if t.endswith(".") and not t.endswith(".."):
            t = t[:-1]
        t = LINE_SUFFIX.sub("", t)
        if not t or "://" in t:
            continue
        bad = False
        if t.startswith("~"):
            bad = bool(HOME_PATH.match(t))
        elif t.startswith("$HOME/"):
            bad = True
        elif t.startswith("/"):
            if t.startswith("//") or len([s for s in t.split("/") if s]) < 2:
                continue
            real = os.path.realpath(t)
            bad = not inside(real, root) and os.path.exists(real)
        elif "/" in t and ".." in t.split("/"):
            bad = not inside(os.path.normpath(os.path.join(root, t)), root)
        if bad and t not in out:
            out.append(t)
    return out


def check_doc(perspective_text: str, intent_text: str | None, tree: Tree) -> dict:
    """C-4 판정 본문(inputs 제외). 닻 확인은 tree.exists — TreeUnavailable 은 그대로 올린다."""
    tgt = parse_target(perspective_text)
    anchors, stale, unanchored = [], [], []
    for r in tgt["rules"]:
        if not r["anchors"]:
            unanchored.append(r["line"])
        for a in r["anchors"]:
            ok = tree.exists(a)
            anchors.append({"line": r["line"], "path": a, "exists": ok})
            if not ok and a not in stale:
                stale.append(a)
    if intent_text is not None and not tgt["declared"] and parse_target(intent_text)["declared"]:
        symmetry = "intent-only"   # 의도 글에만 목표 절 — Workflow 는 목표 선례를 쓰고 GPT 관점에는 없다(GPT check P2)
    elif not tgt["declared"] or intent_text is None:
        symmetry = "n/a"
    else:
        symmetry = "ok" if contains_block(intent_text, target_block(perspective_text)) else "missing"
    oor = out_of_repo(intent_text, tree.root) if intent_text is not None else []
    reasons = []
    if oor:
        reasons.append(f"의도 글에 저장소 밖 경로 {len(oor)}개 — {' · '.join(oor[:5])} (개인 노트는 경로가 아니라 내용을 관점 파일 절로 옮긴다)")
    if symmetry == "missing":
        reasons.append("관점 파일의 `## 목표 구조` 절이 의도 글에 글자 그대로 없다 — 두 모델 입력 대칭 누락(G1)")
    if symmetry == "intent-only":
        reasons.append("의도 글에만 `## 목표 구조` 절이 있고 관점 파일에는 없다 — Claude 렌즈만 목표 선례를 받는다(두 모델 입력 대칭 누락 · 옛 의도 글 재사용)")
    return {"schemaVersion": SCHEMA, "targetDeclared": tgt["declared"], "anchors": anchors, "stale": stale,
            "unanchored": unanchored, "symmetry": symmetry, "outOfRepoPaths": oor,
            "verdict": "reject" if reasons else "ok", "reasons": reasons}


# ── 소비자 공용 판정 ─────────────────────────────────────────────
def _tier(tier):
    if tier is None:
        return None
    if isinstance(tier, bool) or not isinstance(tier, int):
        raise TypeError(f"tier 는 int 또는 None 이다(tier.txt 를 int 로 읽어 넘긴다): {tier!r}")
    return tier


def brief_status(work_dir, tier) -> tuple:
    """(required, ok, reasons) — 정문 슬롯 검사 · Curate 검사기 · render 가 함께 부른다.

    required = review-perspective.md 에 목표 절이 있거나 tier ≥ 2. tier None(tier.txt 못 읽음)은 목표 절이 있을 때만 required.
    required 면 evidence/brief-check.json 이 verdict ok 이고 inputs 해시가 지금 파일과 같아야 한다(perspective · intent ·
    target.json sha 가 있으면 targetSha). intent 대조는 tier ≥ 2 와 None 에서 한다 — Tier 0/1 에 남은 intent-context.md 는 보지 않는다.
    - Important: tier ≥ 2 인데 intent-context.md 가 없으면 not ok. 깨진 JSON 은 예외가 아니라 not ok 다.
    """
    tier = _tier(tier)
    w = str(work_dir)
    ppath, ipath = os.path.join(w, PERSPECTIVE), os.path.join(w, INTENT)
    try:
        with open(ppath, encoding="utf-8", errors="replace") as fh:
            ptext = fh.read()
    except OSError:
        ptext = None
    declared = ptext is not None and parse_target(ptext)["declared"]
    big = is_deep(tier)
    if not (declared or big):
        return False, True, []
    reasons = []
    if ptext is None:
        reasons.append(f"{PERSPECTIVE} 가 없다 — Tier ≥ 2 리뷰는 관점 파일 · 브리프 검사가 필수다")
    if big and not os.path.isfile(ipath):
        reasons.append(f"Tier ≥ 2 인데 {INTENT} 가 없다 — Workflow 에 넘긴 의도 글을 그대로 저장한다")
    doc = load_json(os.path.join(w, BRIEF_CHECK))
    if not isinstance(doc, dict):
        reasons.append(f"{BRIEF_CHECK} 가 없거나 못 읽었다 — review_brief.py check 를 돌린다")
        return True, False, reasons
    if doc.get("verdict") != "ok":
        reasons.append(f"brief-check verdict={doc.get('verdict')!r}(ok 아님) — {' · '.join(map(str, doc.get('reasons') or []))[:200]}")
    inputs = doc.get("inputs") if isinstance(doc.get("inputs"), dict) else {}
    if ptext is not None and inputs.get("perspectiveSha") != file_sha(ppath):
        reasons.append("관점 파일 해시가 brief-check 와 다르다 — 검사 뒤 review-perspective.md 가 바뀌었다(check 를 다시 돈다)")
    if tier is None or big:
        if inputs.get("intentSha") != file_sha(ipath):
            reasons.append("의도 글 해시가 brief-check 와 다르다 — 검사한 intent-context.md 가 지금 파일이 아니다(check --intent 로 다시 돈다)")
    tpath = os.path.join(w, TARGET_JSON)
    tgt = load_json(tpath) if os.path.exists(tpath) else None
    if not isinstance(tgt, dict) or not tgt.get("sha"):   # 없거나 sha 가 없으면 대조를 건너뛰지 않는다(F-780 M5)
        reasons.append(f"{TARGET_JSON} 가 없거나 sha 가 없다 — 검사한 트리가 리뷰 대상인지 볼 수 없다(gather 의 target.json)")
    else:
        if str(tgt["sha"]).lower() != str(inputs.get("targetSha") or "").lower():
            reasons.append(f"brief-check 트리 {str(inputs.get('targetSha'))[:12]} ≠ 리뷰 대상 {str(tgt['sha'])[:12]} — 대상 SHA 로 다시 검사한다")
    return True, not reasons, reasons


def intent_echo_ok(work_dir) -> tuple:
    """(ok, reasons) — workflow-result.json `inputEcho.intentContext` 가 intent-context.md 와 바이트로 같은가. 키 없음 = 옛 실행(not ok)."""
    w = str(work_dir)
    try:
        with open(os.path.join(w, INTENT), "rb") as fh:
            want = fh.read()
    except OSError:
        return False, [f"{INTENT} 를 읽지 못했다 — Workflow 가 받은 의도 글과 대조할 수 없다"]
    doc = load_json(os.path.join(w, WORKFLOW_RESULT))
    if not isinstance(doc, dict):
        return False, [f"{WORKFLOW_RESULT} 가 없거나 못 읽었다 — Workflow 반환을 그대로 저장한다"]
    echo = doc.get("inputEcho")
    got = echo.get("intentContext") if isinstance(echo, dict) else None
    if not isinstance(got, str):
        return False, [f"{WORKFLOW_RESULT} 에 inputEcho.intentContext 가 없다 — 입력 결속 전 옛 실행이다"]
    try:
        same = got.encode("utf-8") == want
    except UnicodeEncodeError:
        same = False
    if not same:
        return False, [f"Workflow 가 받은 intentContext 와 {INTENT} 바이트가 다르다 — 검사한 의도 글이 렌즈에 간 글이 아니다"]
    return True, []


LIMIT_KEYS = (("axisCoverage", ("axis",)), ("unverifiedPremises", ("lens", "claim")))


def merged_docs(review, work_dir) -> tuple:
    """이번 실행 병합본 — review `candidates`(WORK_DIR 상대 이름 목록)가 가리키는 JSON 중 `groups` 키가 있는 것만(목록 밖 옛 merged*.json 은 보지 않는다).
    반환 (docs: [(rel, doc)], unread: [rel]) — 못 읽은 후보를 어떻게 다룰지(위반 · 판정 불가)는 소비자가 정한다(검사기 · render)."""
    docs, unread = [], []
    srcs = review.get("candidates") if isinstance(review, dict) else None
    for rel in srcs if isinstance(srcs, list) else []:
        if not isinstance(rel, str) or not rel:
            continue
        doc = load_json(os.path.join(str(work_dir), rel))
        if doc is None:
            unread.append(rel)
        elif isinstance(doc, dict) and "groups" in doc:
            docs.append((rel, doc))
    return docs, unread


AXIS_JUDGED = ("finding", "found", "none", "not_applicable")   # 이 밖의 축 status(gap · 모르는 값)는 판정 안 한 축으로 센다


def axis_unjudged(row: dict) -> bool:
    """판정 안 한 축 — 병합 status 가 gap(모르는 값 포함)이거나 한 모델이라도 gap. 병합은 높은 쪽을 고르므로(finding > gap)
    한 모델이 발견하면 다른 모델의 gap 이 status 에서 사라진다 — 그 축도 한쪽은 판정하지 않았다. 검사기(limits_preserved) · 렌더러가 같은 함수를 쓴다."""
    return row.get("status") not in AXIS_JUDGED or any(isinstance(x, dict) and x.get("status") not in AXIS_JUDGED
                                                       for side in ("claude", "gpt") for x in row.get(side) or [])


def limits_preserved(review, work_dir) -> list:
    """판정 한계 보존(C-7) — review.json 에 axisCoverage · unverifiedPremises 키가 있으면 병합본 행이 빠짐없이 있어야 한다. 위반 문구 목록.

    병합본 = review `candidates`(WORK_DIR 상대)가 가리키는 파일 중 `groups` 키가 있는 JSON. 키가 없으면 위반 아님(render 가 병합본에서 읽는다).
    행 대조 — axisCoverage 는 `axis`, unverifiedPremises 는 (`lens`, `claim`). 빈 배열 · 일부 누락 = 키마다 위반 한 줄.
    - Throws: 후보 원본을 못 읽으면 Unrun(판정 불가) — merged_fill 과 같은 분류다(못 읽음을 위반 exit 1 로 섞지 않는다 · F-780 m10)."""
    if not isinstance(review, dict):
        return ["review.json 이 객체가 아니다 — 판정 한계 보존을 볼 수 없다"]
    keys = [(k, f) for k, f in LIMIT_KEYS if k in review]
    if not keys:
        return []
    merged, unread = merged_docs(review, work_dir)
    out = []
    if unread:
        raise Unrun(f"후보 원본 {' · '.join(unread)} 을 읽지 못했다 — 판정 한계 보존을 볼 수 없다")
    for key, fields in keys:
        have = review[key]
        if not isinstance(have, list):
            out.append(f"{key}: review.json 값이 배열이 아니다")
            continue
        got = {json.dumps([r.get(f) for f in fields], ensure_ascii=False) for r in have if isinstance(r, dict)}
        want, unjudged = [], set()
        for rel, doc in merged:
            rows = doc.get(key)
            if rows is None:
                continue
            if not isinstance(rows, list):
                out.append(f"{key}: 병합본 {rel} 값이 배열이 아니다")
                continue
            for r in rows:
                k = json.dumps([r.get(f) for f in fields], ensure_ascii=False) if isinstance(r, dict) else json.dumps(r, ensure_ascii=False)
                if k not in want:
                    want.append(k)
                if key == "axisCoverage" and isinstance(r, dict) and axis_unjudged(r):
                    unjudged.add(r.get("axis"))
        missing = [k for k in want if k not in got]
        if missing:
            shape = "빈 배열" if not have else "일부 누락"
            out.append(f"{key}: 병합본 행 {len(want)}개 중 {len(missing)}개가 review.json 에 없다({shape}) — 예: {missing[0][:120]}")
        mine = {}
        for r in have:
            if isinstance(r, dict):
                mine.setdefault(r.get("axis"), []).append(axis_unjudged(r))
        erased = sorted(str(a) for a in unjudged if a in mine and not any(mine[a]))
        if erased:
            out.append(f"{key}: 병합본에서 판정 안 한 축(병합 gap 또는 한 모델 gap) {len(erased)}개를 review.json 이 판정한 축으로 줄였다 — 예: {erased[0]} · "
                       "모델별 행(claude · gpt)을 그대로 둔다(F-763 — 머리 줄 '판정 안 한 축' 수가 줄어든다)")
    return out


# ── recent ────────────────────────────────────────────────────────
def months_back(t: dt.datetime, n: int) -> dt.datetime:
    y, m = divmod(t.year * 12 + (t.month - 1) - n, 12)
    m += 1
    return t.replace(year=y, month=m, day=min(t.day, calendar.monthrange(y, m)[1]))


def iso(ts: float) -> str:
    """UTC 한 시간대 — 문자열 순서 = 시각 순서."""
    return dt.datetime.fromtimestamp(ts, dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def recent_additions(repo: str, base: str, months: int) -> tuple:
    """(머리 줄, [(iso, 경로)] 날짜 내림) — 실패는 Unrun. 기준 시각 = base 커밋 시각 · 창 [기준 - N개월, 기준] · 로그는 base 에서만."""
    def git(*args):
        try:
            r = subprocess.run(["git", "-C", repo, *args], env=git_env(), stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        except OSError as e:
            raise Unrun(f"git 을 돌리지 못했다 — {e}")
        if r.returncode != 0:
            raise Unrun(f"git {args[0]} 실패(exit {r.returncode}) — {r.stderr.decode('utf-8', 'replace').strip()[:200]}")
        return r.stdout
    if not isinstance(base, str) or not REF_RE.fullmatch(base):
        raise Unrun(f"--base 는 ref 이름 · SHA 다(옵션 꼴 아님): {base!r}")
    if months < 1:
        raise Unrun(f"--months 는 1 이상이다: {months}")
    if git("rev-parse", "--is-shallow-repository").strip() != b"false":
        raise Unrun("얕은 이력(shallow) 저장소다 — 창 안 추가 파일을 다 볼 수 없다(0건이 아니라 판정 불가 · 이력을 받은 뒤 다시)")
    sha = git("rev-parse", "--verify", "--quiet", f"{base}^{{commit}}").decode().strip()
    until_ts = int(git("log", "-1", "--format=%ct", sha).strip())
    until = dt.datetime.fromtimestamp(until_ts, dt.timezone.utc)
    since = months_back(until, months)
    since_ts = int(since.timestamp())
    out = git("log", "--find-renames", "--diff-filter=A", "--name-only", "-z", "--format=%x01%ct",
              f"--since={since.isoformat()}", f"--until={until.isoformat()}", sha, "--")
    first: dict = {}
    for chunk in out.split(b"\x01")[1:]:
        head, _, rest = chunk.partition(b"\0")
        try:
            ts = int(head.strip())
        except ValueError:
            raise Unrun(f"git log 출력 형식을 모른다: {head[:40]!r}")
        if not since_ts <= ts <= until_ts:        # 시계가 어긋난 커밋 — git 의 거르기에 기대지 않는다
            continue
        if rest.startswith(b"\n"):
            rest = rest[1:]
        for p in rest.split(b"\0"):
            if p:
                path = p.decode("utf-8", "surrogateescape")
                first[path] = min(first.get(path, ts), ts)
    rows = sorted(((iso(ts), p) for p, ts in first.items()), key=lambda r: r[1])
    rows.sort(key=lambda r: r[0], reverse=True)
    header = f"# window={months}m base={sha} since={iso(since_ts)} until={iso(until_ts)}"
    return header, rows


# ── snapshot ──────────────────────────────────────────────────────
def _diff_anchors():
    if not os.path.isfile(DIFF_ANCHORS):
        raise Unrun(f"diff_anchors.py 가 없다 — {DIFF_ANCHORS}")
    spec = importlib.util.spec_from_file_location("diff_anchors", DIFF_ANCHORS)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def changed_paths(diff_text: str) -> list:
    """diff 의 새 쪽 경로(`+++ b/…`) — 머리 구간(`diff --git` 뒤 첫 `@@` 전)에서만 읽는다. hunk 안 `+++ x` 는 추가 줄이다."""
    da = _diff_anchors()
    out, header = [], False
    for line in diff_text.splitlines():
        if da.DIFF_GIT_RE.match(line):
            header = True
        elif header and da.HUNK_RE.match(line):   # `+++` 없는 머리(바이너리 · 모드만)는 `@@` 에서 닫는다
            header = False
        elif header and da.NEW_HDR_RE.match(line):
            header = False
            p = da.strip_prefix(da.unquote_path(da.NEW_HDR_RE.match(line).group(1)))
            if p != "/dev/null" and p not in out:
                out.append(p)
    return out


def read_recent(path: str) -> list:
    """recent-additions.tsv → [(iso, 경로)] — `#` 머리 · 탭 없는 줄은 건너뛴다."""
    rows = []
    with open(path, encoding="utf-8", errors="surrogateescape") as fh:
        for line in fh.read().split("\n"):
            if not line or line.startswith("#") or "\t" not in line:
                continue
            date, p = line.split("\t", 1)
            rows.append((date.strip(), p))
    return rows


def _shared(a: list, b: list) -> int:
    n = 0
    for x, y in zip(a, b):
        if x != y:
            break
        n += 1
    return n


def snapshot(perspective_text: str, tree, out_dir: str, recent=None, changed=None,
             max_files: int = MAX_FILES, max_bytes: int = MAX_BYTES, max_file: int = MAX_FILE) -> dict:
    """닻(레거시 제외) 먼저 · 그 뒤 최근 추가 파일(바뀐 파일과 공유하는 경로 접두 마디 수 내림 → 날짜 내림)을 `out_dir/tree/` 로 꺼낸다.

    - Important: out_dir 의 `tree/` · `TRUNCATED` 만 지우고 다시 쓴다(recent-additions.tsv 는 그대로). 목표 절이 없으면 본문을 꺼내지 않는다.
    - Returns: {declared, copied, bytes, skippedLarge, stop, remaining}."""
    tdir, trunc = os.path.join(out_dir, "tree"), os.path.join(out_dir, "TRUNCATED")
    if os.path.isdir(tdir) and not os.path.islink(tdir):
        shutil.rmtree(tdir)
    elif os.path.lexists(tdir):
        os.unlink(tdir)
    if os.path.lexists(trunc):
        os.unlink(trunc)
    tgt = parse_target(perspective_text)
    res = {"declared": tgt["declared"], "copied": 0, "bytes": 0, "skippedLarge": [], "stop": None, "remaining": 0}
    if not tgt["declared"]:
        return res
    os.makedirs(out_dir, exist_ok=True)
    stage = tempfile.mkdtemp(prefix=".tree-", dir=out_dir)   # 다 쓴 뒤 tree/ 로 바꾼다 — 복사 도중 실패해도 부분 tree/ 가 남지 않는다(F-780 M6)
    try:
        _fill_snapshot(tgt, tree, stage, res, recent, changed, max_files, max_bytes, max_file)
        os.replace(stage, tdir)
    except BaseException:
        shutil.rmtree(stage, ignore_errors=True)
        raise
    if res["stop"] or res["skippedLarge"]:
        lines = [f"사유: {res['stop']} 에서 멈췄다" if res["stop"] else "사유: 멈추지 않았다(아래 파일만 건너뜀)",
                 f"복사 {res['copied']} · 합계 {res['bytes']} 바이트 · 남은 후보 {res['remaining']} · 파일당 {max_file} 바이트 초과 건너뜀 {len(res['skippedLarge'])}"]
        lines += [f"건너뜀: {p}" for p in res["skippedLarge"][:50]]
        write_atomic(trunc, "\n".join(lines) + "\n")
    return res


def _fill_snapshot(tgt, tree, tdir, res, recent, changed, max_files, max_bytes, max_file):
    """snapshot 의 본문 — 닻 · 최근 추가 후보를 tdir 에 쓴다(res 를 채운다). 실패는 그대로 올린다(호출자가 임시 폴더를 지운다)."""
    queue = []
    for r in tgt["rules"]:
        if r["legacy"]:
            continue
        for a in r["anchors"]:
            if tree.exists(a):
                queue.extend(tree.list_files(a))
    if recent:
        segs = [c.split("/") for c in changed or []]
        rows = sorted(recent, key=lambda r: r[0], reverse=True)
        rows.sort(key=lambda r: -max((_shared(r[1].split("/"), c) for c in segs), default=0))
        queue.extend(p for _, p in rows)
    seen = set()
    for i, p in enumerate(queue):
        n = norm_rel(p)
        if n is None or n in seen:
            continue
        seen.add(n)
        size = tree.size(n)
        if size is None:                 # 그 SHA 에 없는 파일 · 폴더 · 서브모듈
            continue
        if size > max_file:
            res["skippedLarge"].append(n)
            continue
        if res["copied"] >= max_files:
            res["stop"] = f"파일 수 상한 {max_files}"
        elif res["bytes"] + size > max_bytes:
            res["stop"] = f"합계 상한 {max_bytes} 바이트"
        if res["stop"]:
            res["remaining"] = len({q for q in (norm_rel(x) for x in queue[i:]) if q and q not in seen}) + 1
            break
        data = tree.read_bytes(n)
        if data is None:
            continue
        dest = os.path.join(tdir, n)
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        with open(dest, "wb") as fh:
            fh.write(data)
        res["copied"] += 1
        res["bytes"] += len(data)


# ── CLI ───────────────────────────────────────────────────────────
class Usage(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):   # argparse 의 exit 2 대신 — check 는 --out 에 unrun 을 남긴다
        raise Usage(message)


def unrun_doc(reason: str, psha=None, isha=None) -> dict:
    return {"schemaVersion": SCHEMA, "targetDeclared": None, "anchors": [], "stale": [], "unanchored": [], "symmetry": None,
            "outOfRepoPaths": [], "inputs": {"perspectiveSha": psha, "intentSha": isha, "targetSha": None},
            "verdict": "unrun", "reasons": [reason]}


def tree_args(a):
    return dict(repo=a.repo, sha=a.sha, tree=a.tree)


def cmd_check(a) -> int:
    psha = file_sha(a.perspective)
    isha = file_sha(a.intent) if a.intent else None
    try:
        with open(a.perspective, encoding="utf-8", errors="replace") as fh:
            ptext = fh.read()
        itext = None
        if a.intent:
            with open(a.intent, encoding="utf-8", errors="replace") as fh:
                itext = fh.read()
        tree = open_tree(**tree_args(a))
        doc = check_doc(ptext, itext, tree)
    except (Unrun, OSError) as e:
        say(f"판정 불가 — {e}")
        write_atomic(a.out, json.dumps(unrun_doc(str(e), psha, isha), ensure_ascii=False, indent=1) + "\n")
        return UNRUN
    doc["inputs"] = {"perspectiveSha": psha, "intentSha": isha, "targetSha": tree.sha}
    keys = ("schemaVersion", "targetDeclared", "anchors", "stale", "unanchored", "symmetry", "outOfRepoPaths", "inputs", "verdict", "reasons")
    write_atomic(a.out, json.dumps({k: doc[k] for k in keys}, ensure_ascii=False, indent=1) + "\n")
    if doc["stale"] or doc["unanchored"]:
        where = doc["stale"][:5] + ([f"줄 {','.join(map(str, doc['unanchored']))}"] if doc["unanchored"] else [])
        print(f"NOTE-STALE: 낡은 닻 {len(doc['stale'])} · 닻 없는 줄 {len(doc['unanchored'])} — 그 규칙은 근거로 쓰지 않는다({' · '.join(where)})",
              file=sys.stderr)
    print(f"brief-check: {doc['verdict']} · 목표 절 {'있음' if doc['targetDeclared'] else '없음'} · 닻 {len(doc['anchors'])} · 낡음 {len(doc['stale'])} · "
          f"대칭 {doc['symmetry']} · 저장소 밖 경로 {len(doc['outOfRepoPaths'])}")
    for r in doc["reasons"]:
        say(f"reject — {r}")
    return REJECT if doc["verdict"] == "reject" else OK


def cmd_recent(a) -> int:
    for stale in (a.out, a.out + UNRUN_SUFFIX):   # 실패한 재실행이 옛 TSV 를 남기면 소비자가 '있을 때' 넘긴다(F-780 M6)
        if os.path.lexists(stale):
            os.unlink(stale)
    try:
        header, rows = recent_additions(a.repo, a.base, a.months)
    except Unrun as e:
        say(f"판정 불가 — {e}")
        write_atomic(a.out + UNRUN_SUFFIX, f"review_brief: 판정 불가 — {e}\n")   # 검사기가 conventionBasis recent unavailable 의 note 와 대조한다(F-780 M3)
        return UNRUN
    write_atomic(a.out, header + "\n" + "".join(f"{d}\t{p}\n" for d, p in rows))
    print(f"recent: {len(rows)}개 · {header[2:]}")
    return OK


def cmd_snapshot(a) -> int:
    for stale in (os.path.join(a.out, "tree"), os.path.join(a.out, "TRUNCATED")):   # 트리를 열기 전 실패도 옛 tree/ 를 남기지 않는다(F-780 M6)
        if os.path.isdir(stale) and not os.path.islink(stale):
            shutil.rmtree(stale)
        elif os.path.lexists(stale):
            os.unlink(stale)
    try:
        with open(a.perspective, encoding="utf-8", errors="replace") as fh:
            ptext = fh.read()
        unmeasured = bool(a.recent) and not os.path.exists(a.recent) and os.path.exists(a.recent + UNRUN_SUFFIX)   # 앞 단계(recent)가 이력을 재지 못했다 — 트리 꺼내기는 그와 무관하다
        if unmeasured:
            print(f"snapshot: 최근 추가 목록 없음 — {os.path.basename(a.recent)}{UNRUN_SUFFIX} 의 사유로 재지 못했다")
        recent = read_recent(a.recent) if a.recent and not unmeasured else None
        changed = None
        if a.diff:
            with open(a.diff, encoding="utf-8", errors="replace") as fh:
                changed = changed_paths(fh.read())
        one_mode = (a.tree is not None and a.repo is None and a.sha is None) or (a.tree is None and a.repo is not None and a.sha is not None)
        if not one_mode:
            raise TreeUnavailable("트리 읽기는 (--repo R --sha S) 또는 --tree DIR 중 하나다")
        declared = parse_target(ptext)["declared"]
        tree = open_tree(**tree_args(a)) if declared else None   # 목표 절이 없으면 트리를 읽지 않는다
        res = snapshot(ptext, tree, a.out, recent, changed)
    except (Unrun, OSError) as e:
        say(f"판정 불가 — {e}")
        return UNRUN
    if not res["declared"]:
        print("snapshot: 목표 절 없음 — 본문을 꺼내지 않는다(recent-additions.tsv 만 남는다)")
        return OK
    print(f"snapshot: 복사 {res['copied']} · {res['bytes']} 바이트"
          + (f" · TRUNCATED({res['stop'] or '건너뜀'} · 1MB 초과 {len(res['skippedLarge'])})" if res["stop"] or res["skippedLarge"] else ""))
    return OK


def build_parser():
    ap = Parser(prog="review_brief.py", description="피어 리뷰 브리프 판정 · 최근 추가 · 목표 참조 스냅숏")
    ap.add_argument("--self-test", action="store_true")
    sub = ap.add_subparsers(dest="cmd")

    def tree_opts(p):
        p.add_argument("--repo")
        p.add_argument("--sha")
        p.add_argument("--tree")
    c = sub.add_parser("check")
    c.add_argument("--perspective", required=True)
    c.add_argument("--intent")
    tree_opts(c)
    c.add_argument("--out", required=True)
    r = sub.add_parser("recent")
    r.add_argument("--repo", required=True)
    r.add_argument("--base", required=True)
    r.add_argument("--months", type=int, default=6)
    r.add_argument("--out", required=True)
    s = sub.add_parser("snapshot")
    s.add_argument("--perspective", required=True)
    tree_opts(s)
    s.add_argument("--recent")
    s.add_argument("--diff")
    s.add_argument("--out", required=True)
    return ap


def main(argv: list) -> int:
    try:
        a = build_parser().parse_args(argv)
    except Usage as e:
        say(f"인자 오류 — {e}")
        if argv[:1] == ["check"] and "--out" in argv[:-1]:
            out = argv[argv.index("--out") + 1]
            try:
                write_atomic(out, json.dumps(unrun_doc(f"인자 오류 — {e}"), ensure_ascii=False, indent=1) + "\n")
            except OSError:
                pass
        return UNRUN
    if a.self_test:
        return self_test()
    try:   # 출력 경로에 못 쓰면 — check 의 exit 1(reject)로 읽히지 않게 판정 불가로
        if a.cmd == "check":
            return cmd_check(a)
        if a.cmd == "recent":
            return cmd_recent(a)
        if a.cmd == "snapshot":
            return cmd_snapshot(a)
    except OSError as e:
        say(f"판정 불가 — 출력을 쓰지 못했다: {e}")
        return UNRUN
    say("부명령은 check · recent · snapshot 중 하나다(또는 --self-test)")
    return UNRUN


# ── self-test ─────────────────────────────────────────────────────
def self_test() -> int:
    if not shutil.which("git"):
        print("self-test 미실행 — git 이 없다 (⛔ 통과 아님)")
        return UNRUN
    me = [sys.executable, os.path.abspath(__file__)]
    results: list = []

    def cell(name, ok, detail):   # 셀 줄은 이름만 — 대조 내용은 다음 줄에 들여 쓴다
        results.append(bool(ok))
        print(f"{'PASS' if ok else 'FAIL'} {name}\n    {detail}")

    with tempfile.TemporaryDirectory(prefix="fz-review-brief-") as tmp_root:
        d = os.path.realpath(tmp_root)
        env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        env.update(HOME=os.path.join(d, "home"), GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1", GIT_TERMINAL_PROMPT="0",
                   GIT_ALLOW_PROTOCOL="file", GIT_CEILING_DIRECTORIES=os.path.dirname(d),
                   GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@example.invalid", GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@example.invalid")
        repo = os.path.join(d, "repo")

        def git(*args, cwd=repo, date=None):
            e = dict(env, **({"GIT_AUTHOR_DATE": date, "GIT_COMMITTER_DATE": date} if date else {}))
            p = subprocess.run(["git", "-C", cwd, *args], env=e, stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True)
            if p.returncode != 0:
                raise RuntimeError(f"git {' '.join(args)} — {p.stderr.strip()}")
            return p.stdout.strip()

        def put(path, text):
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(text)

        def run(*args):
            p = subprocess.run(me + list(args), cwd=d, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True)
            return p.returncode, p.stdout, p.stderr

        def jload(path):
            got = load_json(path)
            return got if isinstance(got, dict) else {}

        try:
            os.makedirs(repo)
            git("init", "-q")
            files0 = {"CLAUDE.md": "# rules\n", "README.md": "readme\n", "legacy/Old.swift": "class Old {}\n",
                      "mod/Target/Ref.swift": "struct Ref {}\n", "mod/Target/Sub/Inner.swift": "struct Inner {}\n", "skills/x/y.md": "y\n"}
            for rel, text in files0.items():
                put(os.path.join(repo, rel), text)
            for rel, date in ((None, "2025-01-10T00:00:00+00:00"), ("feat/Out.swift", "2025-12-14T12:00:00+00:00"),
                              ("feat/In.swift", "2025-12-16T12:00:00+00:00"), ("feat/Recent.swift", "2026-06-15T12:00:00+00:00")):
                if rel:
                    put(os.path.join(repo, rel), f"// {rel}\n")
                git("add", "-A")
                git("commit", "-q", "-m", rel or "init", date=date)
            base = git("rev-parse", "HEAD")
            put(os.path.join(repo, "feat/PrOwn.swift"), "// pr\n")
            git("add", "-A")
            git("commit", "-q", "-m", "pr", date="2026-06-16T12:00:00+00:00")
            head = git("rev-parse", "HEAD")
            # 전체 트리 표본 — git_prep.py tree 산출과 같은 이름 · 내용(base 를 통째로 푼다)
            arc = subprocess.run(["git", "-C", repo, "archive", base], env=env, stdout=subprocess.PIPE, check=True).stdout
            swarm = os.path.join(d, "trees", f"swarm-tree-{base}")
            os.makedirs(swarm)
            with tarfile.open(fileobj=io.BytesIO(arc)) as tf:
                tf.extractall(swarm)
            # 작업 트리는 커밋과 다르게 — 닻 파일을 지우고 커밋 안 된 파일을 둔다(전체 트리는 작업 트리가 아니라 SHA 다)
            os.remove(os.path.join(repo, "mod/Target/Ref.swift"))
            put(os.path.join(repo, "wt_only/New.swift"), "// untracked\n")
            # Gather 의 head/ 꼴 — 바뀐 파일만
            put(os.path.join(d, "head", "feat/PrOwn.swift"), "// pr\n")
            # 폴더 밖을 가리키는 symlink 가 든 트리
            put(os.path.join(d, "outside", "Target", "Ref.swift"), "struct Leak {}\n")
            esc = os.path.join(d, "trees2", "swarm-tree-" + "a" * 40)
            os.makedirs(esc)
            os.symlink(os.path.join(d, "outside"), os.path.join(esc, "mod"))
        except (RuntimeError, OSError, subprocess.CalledProcessError, tarfile.TarError) as e:
            print(f"self-test 미실행 — 임시 저장소 준비 실패: {e} (⛔ 통과 아님)")
            return UNRUN

        P_OK = ("# 리뷰 관점\n\n## 요청 원문\n새 화면 리뷰\n\n## 목표 구조\n"
                "- 화면 상태는 `Store` 한 곳에 둔다 — 닻: `mod/Target/Ref.swift:3` · `mod/Target/Sub/`\n"
                "- 레거시: 옛 배치는 따르지 않는다 — 닻: `legacy/Old.swift`\n\n## 리뷰 요청 관점\n배치\n")
        BLOCK = target_block(P_OK)
        INTENT_OK = "리뷰 의도\n\n" + BLOCK + "\n\n끝\n"
        P_NONE = "## 요청 원문\n리뷰\n\n- 그냥 목록 — 닻: `x/y.swift`\n"
        P_STALE = P_OK.replace("## 리뷰 요청 관점", "- 새 모듈 — 닻: `mod/Gone/Missing.swift`\n\n## 리뷰 요청 관점")
        P_UNANCH = "## 목표 구조\n- 닻 없는 규칙\n- 규칙 — 닻: `README.md`\n"
        P_FULL = "## 목표 구조\n- 규칙 — 닻: `mod/Target/Ref.swift` · `wt_only/New.swift`\n"
        pdir = os.path.join(d, "p")
        files = {}
        for name, text in (("ok", P_OK), ("none", P_NONE), ("stale", P_STALE), ("unanch", P_UNANCH), ("full", P_FULL)):
            files[name] = os.path.join(pdir, f"{name}.md")
            put(files[name], text)

        def check(persp, intent_text=None, *tree, out=None):
            out = out or os.path.join(d, "out", f"c{len(results)}-{os.urandom(3).hex()}.json")
            args = ["check", "--perspective", files[persp]]
            if intent_text is not None:
                ip = out + ".intent.md"
                put(ip, intent_text)
                args += ["--intent", ip]
            args += list(tree or ("--repo", repo, "--sha", base)) + ["--out", out]
            rc, so, se = run(*args)
            return rc, jload(out), se

        # 1 절 없음
        rc, doc, se = check("none", "리뷰 의도\n")
        cell("brief-no-section", rc == 0 and doc.get("targetDeclared") is False and doc.get("anchors") == [] and doc.get("symmetry") == "n/a"
             and doc.get("verdict") == "ok", f"rc={rc} declared={doc.get('targetDeclared')} anchors={doc.get('anchors')} symmetry={doc.get('symmetry')}")

        # 2 닻 실재(작업 트리에서 지운 닻도 SHA 에 있으면 실재) · 규칙 문장의 백틱 낱말은 닻 아님 · `:줄` 뗌 · 레거시 닻도 확인
        rc, doc, se = check("ok", INTENT_OK)
        want = [{"line": 7, "path": "mod/Target/Ref.swift", "exists": True}, {"line": 7, "path": "mod/Target/Sub/", "exists": True},
                {"line": 8, "path": "legacy/Old.swift", "exists": True}]
        inp = doc.get("inputs") or {}
        cell("brief-anchor-ok", rc == 0 and doc.get("anchors") == want and doc.get("stale") == [] and doc.get("unanchored") == []
             and doc.get("symmetry") == "ok" and doc.get("verdict") == "ok" and "NOTE-STALE" not in se and inp.get("targetSha") == base
             and inp.get("perspectiveSha") == hashlib.sha256(P_OK.encode()).hexdigest() and inp.get("intentSha") == hashlib.sha256(INTENT_OK.encode()).hexdigest(),
             f"rc={rc} anchors={doc.get('anchors')} symmetry={doc.get('symmetry')} targetSha={str(inp.get('targetSha'))[:12]}")

        # 3 낡은 닻
        rc, doc, se = check("stale", INTENT_OK.replace(BLOCK, target_block(P_STALE)))
        cell("brief-anchor-stale", rc == 0 and doc.get("stale") == ["mod/Gone/Missing.swift"] and doc.get("verdict") == "ok"
             and any(ln.startswith("NOTE-STALE") for ln in se.splitlines()), f"rc={rc} stale={doc.get('stale')} stderr={se.strip()[:80]!r}")

        # 4 닻 없는 줄
        rc, doc, se = check("unanch")
        cell("brief-unanchored", rc == 0 and doc.get("unanchored") == [2] and doc.get("stale") == [] and doc.get("symmetry") == "n/a"
             and any(ln.startswith("NOTE-STALE") for ln in se.splitlines()), f"rc={rc} unanchored={doc.get('unanchored')} stderr={se.strip()[:60]!r}")

        # 5 저장소 밖 경로(`~/…` · 실재하는 절대) → reject — 저장소 밖 개인 지침 파일은 실재한다(F-768)
        outside_abs = os.path.join(d, "outside", "notes.md")
        put(outside_abs, "# 개인 지침\n")
        rc, doc, se = check("ok", INTENT_OK + f"참고: ~/notes/plan.md 와 {outside_abs} 를 봤다\n")
        oor = doc.get("outOfRepoPaths") or []
        cell("brief-intent-out-of-repo-reject", rc == 1 and doc.get("verdict") == "reject" and "~/notes/plan.md" in oor and outside_abs in oor,
             f"rc={rc} outOfRepoPaths={oor}")

        # 5b 실재하지 않는 절대 꼴(API 라우트)은 경로가 아니다 · `$HOME/…` · `${HOME}/…` 는 `~/…` 와 같다
        rc1, doc1, _ = check("ok", INTENT_OK + "엔드포인트 `/v1/users/me` 와 /api/v2/items 를 부른다\n")
        rc2, doc2, _ = check("ok", INTENT_OK + "참고 $HOME/notes/a.md · ${HOME}/notes/b.md\n")
        cell("brief-api-route-not-path", rc1 == 0 and doc1.get("outOfRepoPaths") == [], f"rc={rc1} outOfRepoPaths={doc1.get('outOfRepoPaths')}")
        cell("brief-home-var-reject", rc2 == 1 and doc2.get("outOfRepoPaths") == ["$HOME/notes/a.md", "$HOME/notes/b.md"],
             f"rc={rc2} outOfRepoPaths={doc2.get('outOfRepoPaths')}")

        # 6 상대 경로가 루트를 벗어남 → reject · 루트 안 `..` · `main..HEAD` 는 아님
        rc, doc, se = check("ok", INTENT_OK + "참고 ../../private/notes.md · 같은 저장소 mod/../README.md · 범위 main..HEAD\n")
        cell("brief-out-of-repo-relative-reject", rc == 1 and doc.get("outOfRepoPaths") == ["../../private/notes.md"],
             f"rc={rc} outOfRepoPaths={doc.get('outOfRepoPaths')}")

        # 7 저장소 안 CLAUDE.md(realpath 안 푼 꼴 포함) · 여러 마디 상대 경로 · 맨 `~`(범위 표기) → ok
        raw_repo = os.path.join(tmp_root, "repo")
        rc, doc, se = check("ok", INTENT_OK + f"규칙: {repo}/CLAUDE.md · {raw_repo}/CLAUDE.md · skills/x/y.md · 범위 C-1 ~ C-12\n")
        cell("brief-repo-internal-claude-md-ok", rc == 0 and doc.get("verdict") == "ok" and doc.get("outOfRepoPaths") == [],
             f"rc={rc} verdict={doc.get('verdict')} outOfRepoPaths={doc.get('outOfRepoPaths')}")

        # 8 대칭 누락 — 절이 없거나, 절 마지막 줄 뒤에 글이 붙음(줄 정렬)
        rc1, doc1, _ = check("ok", "리뷰 의도만\n")
        rc2, doc2, _ = check("ok", "앞\n" + BLOCK + " 덧붙인 글\n")
        cell("brief-symmetry-missing", rc1 == 1 and doc1.get("symmetry") == "missing" and doc1.get("verdict") == "reject"
             and rc2 == 1 and doc2.get("symmetry") == "missing", f"rc={rc1},{rc2} symmetry={doc1.get('symmetry')},{doc2.get('symmetry')}")
        rc3, doc3, _ = check("none", "앞\n" + BLOCK + "\n")
        rc4, doc4, _ = check("none", "리뷰 의도만\n")
        cell("brief-symmetry-intent-only — 의도 글에만 `## 목표 구조` 절이 있고 관점 파일에는 없으면 reject(Claude 렌즈만 목표 선례를 받는다 · GPT check P2) · "
             "둘 다 없으면 n/a 통과",
             rc3 == 1 and doc3.get("symmetry") == "intent-only" and doc3.get("verdict") == "reject" and rc4 == 0 and doc4.get("symmetry") == "n/a",
             f"rc={rc3},{rc4} symmetry={doc3.get('symmetry')},{doc4.get('symmetry')}")

        # 9 전체 트리(SHA) — 작업 트리에서 지운 닻은 실재 · 작업 트리에만 있는 파일은 낡음 · head/ 에 없는 닻도 실재
        rc1, doc1, _ = check("full")
        rc2, doc2, _ = check("full", None, "--tree", swarm)
        ex = lambda doc: [(x.get("path"), x.get("exists")) for x in doc.get("anchors") or []]  # noqa: E731
        want = [("mod/Target/Ref.swift", True), ("wt_only/New.swift", False)]
        cell("brief-tree-full-not-head", rc1 == 0 and rc2 == 0 and ex(doc1) == want and ex(doc2) == want
             and not os.path.exists(os.path.join(d, "head", "mod/Target/Ref.swift")) and not os.path.exists(os.path.join(repo, "mod/Target/Ref.swift"))
             and (doc2.get("inputs") or {}).get("targetSha") == base, f"repo={ex(doc1)} tree={ex(doc2)}")

        # 10 --tree 는 swarm-tree-<40hex> 만 · 폴더 밖 symlink 도 판정 불가 · 남아 있던 ok 를 unrun 으로 덮는다
        out10 = os.path.join(d, "out", "name.json")
        put(out10, json.dumps({"verdict": "ok"}))
        rc1, doc1, _ = check("ok", None, "--tree", os.path.join(d, "head"), out=out10)
        rc2, doc2, _ = check("full", None, "--tree", esc)
        cell("brief-tree-name-required", rc1 == 2 and doc1.get("verdict") == "unrun" and rc2 == 2 and doc2.get("verdict") == "unrun",
             f"head/ rc={rc1} verdict={doc1.get('verdict')} · symlink 밖 rc={rc2}")

        # 11 없는 SHA — 낡은 닻이 아니라 판정 불가
        rc, doc, se = check("ok", None, "--repo", repo, "--sha", "0" * 40)
        cell("brief-repo-bad-sha-unrun", rc == 2 and doc.get("verdict") == "unrun" and doc.get("stale") == [] and "NOTE-STALE" not in se,
             f"rc={rc} verdict={doc.get('verdict')} stale={doc.get('stale')}")

        # 12 슬래시 명령은 경로가 아니다
        rc, doc, se = check("ok", INTENT_OK + "`/fz-peer-review` 로 돌린다\n")
        cell("brief-slash-command-not-path", rc == 0 and doc.get("verdict") == "ok" and doc.get("outOfRepoPaths") == [],
             f"rc={rc} outOfRepoPaths={doc.get('outOfRepoPaths')}")

        # ── brief_status · intent_echo_ok · limits_preserved — 임시 WORK_DIR 에 직접
        def wdir(name, persp_text, intent_text=None, run_check=True, check_intent=True, target=base):
            w = os.path.join(d, "w", name)
            os.makedirs(os.path.join(w, "evidence"))
            put(os.path.join(w, PERSPECTIVE), persp_text)
            if intent_text is not None:
                put(os.path.join(w, INTENT), intent_text)
            if target:
                put(os.path.join(w, TARGET_JSON), json.dumps({"kind": "pr", "ref": "pr-1", "sha": target}))
            if run_check:
                args = ["check", "--perspective", os.path.join(w, PERSPECTIVE)]
                if intent_text is not None and check_intent:
                    args += ["--intent", os.path.join(w, INTENT)]
                run(*args, "--repo", repo, "--sha", base, "--out", os.path.join(w, BRIEF_CHECK))
            return w

        w = wdir("hash", P_OK, INTENT_OK)
        s0 = brief_status(w, 2)
        put(os.path.join(w, PERSPECTIVE), P_OK + "\n덧붙인 줄\n")
        s1 = brief_status(w, 2)
        put(os.path.join(w, PERSPECTIVE), P_OK)
        put(os.path.join(w, INTENT), INTENT_OK + "바뀐 의도\n")
        s2 = brief_status(w, 2)
        put(os.path.join(w, INTENT), INTENT_OK)
        put(os.path.join(w, TARGET_JSON), json.dumps({"sha": head}))
        s3 = brief_status(w, 2)
        cell("brief-status-hash-mismatch", s0 == (True, True, []) and s1[1] is False and any("관점 파일 해시" in r for r in s1[2])
             and s2[1] is False and s3[1] is False, f"원본={s0[:2]} 관점 바뀜={s1[:2]} 의도 바뀜={s2[:2]} 대상 SHA 다름={s3[:2]}")

        w = wdir("t01", P_NONE, run_check=False)
        got = [brief_status(w, t) for t in (0, 1, None)]
        cell("brief-not-required-tier01-without-target", got == [(False, True, [])] * 3, f"tier 0 · 1 · None → {[g[:2] for g in got]}")

        w = wdir("t2", P_NONE)
        s_no = brief_status(w, 2)
        w2 = wdir("t2b", P_NONE, "의도 글\n")
        s_yes = brief_status(w2, 2)
        cell("brief-required-tier2-no-intent", s_no[0] is True and s_no[1] is False and any(INTENT in r for r in s_no[2]) and s_yes == (True, True, []),
             f"intent 없음={s_no[:2]} · intent 있음={s_yes[:2]}")

        w = wdir("t1", P_OK, "옛 실행의 의도 글\n", check_intent=False)
        s1, s2, sn = brief_status(w, 1), brief_status(w, 2), brief_status(w, None)
        cell("brief-tier01-stale-intent-ignored", s1 == (True, True, []) and s2[1] is False and sn[1] is False,
             f"tier1={s1[:2]} · tier2={s2[:2]} · tier None(의도 대조 — 판정 불가 쪽)={sn[:2]}")

        w = wdir("echo", P_OK, INTENT_OK, run_check=False)
        put(os.path.join(w, WORKFLOW_RESULT), json.dumps({"inputEcho": {"intentContext": INTENT_OK + "다른 글"}}, ensure_ascii=False))
        e1 = intent_echo_ok(w)
        put(os.path.join(w, WORKFLOW_RESULT), json.dumps({"inputEcho": {"intentContext": INTENT_OK}}, ensure_ascii=False))
        e2 = intent_echo_ok(w)
        cell("intent-echo-mismatch", e1[0] is False and e2 == (True, []), f"다름={e1[0]} · 같음={e2[0]}")

        put(os.path.join(w, WORKFLOW_RESULT), json.dumps({"reviews": []}))
        e1 = intent_echo_ok(w)
        os.remove(os.path.join(w, WORKFLOW_RESULT))
        e2 = intent_echo_ok(w)
        cell("intent-echo-missing-key", e1[0] is False and e2[0] is False, f"키 없음={e1[0]} · 파일 없음={e2[0]}")

        w = wdir("limits", P_NONE, run_check=False)
        axes = [{"axis": "naming", "status": "gap"}, {"axis": "idiom", "status": "none"}]
        prem = [{"lens": "arch", "claim": "c1"}, {"lens": "quality", "claim": "c2"}]
        put(os.path.join(w, "merged.json"), json.dumps({"groups": [], "candidates": [], "axisCoverage": axes, "unverifiedPremises": prem}))
        put(os.path.join(w, "synthesized-issues.json"), json.dumps({"issues": [], "axisCoverage": [{"axis": "other", "status": "gap"}]}))
        cands = ["merged.json", "synthesized-issues.json"]
        v1 = limits_preserved({"candidates": cands, "axisCoverage": []}, w)
        cell("limits-empty-array-violation", len(v1) == 1 and v1[0].startswith("axisCoverage") and "빈 배열" in v1[0], f"{v1}")
        v2 = limits_preserved({"candidates": cands, "axisCoverage": axes, "unverifiedPremises": [prem[0], {"lens": "arch", "claim": "c2"}]}, w)
        cell("limits-partial-violation", len(v2) == 1 and v2[0].startswith("unverifiedPremises") and "1개" in v2[0], f"{v2}")
        v3 = limits_preserved({"candidates": cands}, w)
        v4 = limits_preserved({"candidates": cands, "axisCoverage": axes, "unverifiedPremises": prem}, w)
        cell("limits-key-absent-ok", v3 == [] and v4 == [], f"키 없음={v3} · 전부 있음={v4}")

        # ── recent
        r1 = os.path.join(d, "r", "base.tsv")
        rc, so, se = run("recent", "--repo", repo, "--base", base, "--out", r1)
        try:
            with open(r1, encoding="utf-8") as fh:
                lines = fh.read().splitlines()
        except OSError:
            lines = []
        paths = [ln.split("\t")[1] for ln in lines[1:] if "\t" in ln]
        cell("recent-window-boundary", rc == 0 and paths == ["feat/Recent.swift", "feat/In.swift"] and lines[:1] ==
             [f"# window=6m base={base} since=2025-12-15T12:00:00Z until=2026-06-15T12:00:00Z"],
             f"rc={rc} 머리={lines[:1]} 행={paths}")
        r2 = os.path.join(d, "r", "head.tsv")
        rc2, _, _ = run("recent", "--repo", repo, "--base", head, "--out", r2)
        try:
            with open(r2, encoding="utf-8") as fh:
                at_head = fh.read()
        except OSError:
            at_head = ""
        cell("recent-base-excludes-pr", rc == 0 and "feat/PrOwn.swift" not in paths and rc2 == 0 and "\tfeat/PrOwn.swift" in at_head,
             f"base 기준 PR 파일 {'없음' if 'feat/PrOwn.swift' not in paths else '있음'} · head 기준 {'있음' if 'feat/PrOwn.swift' in at_head else '없음'}")
        shallow = os.path.join(d, "shallow")
        try:
            git("clone", "-q", "--depth", "1", "file://" + repo, shallow, cwd=d)
            is_shallow = git("rev-parse", "--is-shallow-repository", cwd=shallow)
        except RuntimeError as e:
            is_shallow = f"clone 실패 — {e}"
        r3 = os.path.join(d, "r", "shallow.tsv")
        rc3, _, se3 = run("recent", "--repo", shallow, "--base", "HEAD", "--out", r3)
        cell("recent-shallow-unrun", is_shallow == "true" and rc3 == 2 and not os.path.exists(r3),
             f"shallow={is_shallow} rc={rc3} 출력 파일 {'있음' if os.path.exists(r3) else '없음'}")

        # ── snapshot
        s1d = os.path.join(d, "snap1")
        put(os.path.join(s1d, "tree", "stale.txt"), "옛 실행\n")
        put(os.path.join(s1d, "recent-additions.tsv"), "# 그대로\n")
        rc, so, se = run("snapshot", "--perspective", files["ok"], "--repo", repo, "--sha", base, "--out", s1d)

        def body(root, rel):
            try:
                with open(os.path.join(root, "tree", rel), encoding="utf-8") as fh:
                    return fh.read()
            except OSError:
                return None
        cell("snapshot-anchor-copied", rc == 0 and body(s1d, "mod/Target/Ref.swift") == files0["mod/Target/Ref.swift"]
             and body(s1d, "mod/Target/Sub/Inner.swift") == files0["mod/Target/Sub/Inner.swift"] and body(s1d, "legacy/Old.swift") is None
             and body(s1d, "stale.txt") is None and os.path.isfile(os.path.join(s1d, "recent-additions.tsv"))
             and not os.path.exists(os.path.join(s1d, "TRUNCATED")), f"rc={rc} {so.strip()[:80]} {se.strip()[:80]}")

        s2d = os.path.join(d, "snap2")
        patch = os.path.join(d, "pr.patch")
        put(patch, "diff --git a/mod/Target/Ref.swift b/mod/Target/Ref.swift\n--- a/mod/Target/Ref.swift\n+++ b/mod/Target/Ref.swift\n"
                   "@@ -1 +1 @@\n-struct Ref {}\n+struct Ref { var a = 1 }\n")
        rc, so, se = run("snapshot", "--perspective", files["ok"], "--repo", repo, "--sha", base, "--recent", r1, "--diff", patch, "--out", s2d)
        s3d = os.path.join(d, "snap3")
        rc3, _, _ = run("snapshot", "--perspective", files["none"], "--repo", repo, "--sha", base, "--recent", r1, "--out", s3d)
        cell("snapshot-recent-bodies", rc == 0 and body(s2d, "feat/Recent.swift") == "// feat/Recent.swift\n" and body(s2d, "feat/In.swift") == "// feat/In.swift\n"
             and body(s2d, "feat/Out.swift") is None and rc3 == 0 and not os.path.exists(os.path.join(s3d, "tree")),
             f"rc={rc} {so.strip()[:80]} · 목표 절 없음 rc={rc3} tree/ {'있음' if os.path.exists(os.path.join(s3d, 'tree')) else '없음'}")

        rows = read_recent(r1)
        t = open_tree(tree=swarm)
        s4d, s5d = os.path.join(d, "snap4"), os.path.join(d, "snap5")
        a = snapshot(P_OK, t, s4d, rows, ["mod/Target/Ref.swift"], max_files=2)
        b = snapshot(P_OK, t, s5d, rows, None, max_file=5)

        def trunc(root):
            try:
                with open(os.path.join(root, "TRUNCATED"), encoding="utf-8") as fh:
                    return fh.read()
            except OSError:
                return ""
        cell("snapshot-truncated", a["copied"] == 2 and a["stop"] and "파일 수 상한 2" in trunc(s4d) and a["remaining"] >= 1
             and b["copied"] == 0 and len(b["skippedLarge"]) == 4 and "초과 건너뜀 4" in trunc(s5d),
             f"상한 2 → 복사 {a['copied']} 남음 {a['remaining']} · 파일당 5바이트 → 건너뜀 {len(b['skippedLarge'])}")

        # F-780 M6 — 실패한 실행이 옛 · 부분 산출물을 남기지 않는다
        class Flaky:   # 두 번째 읽기에서 실패하는 트리
            def __init__(self, tr):
                self.tr, self.n = tr, 0

            def __getattr__(self, k):
                return getattr(self.tr, k)

            def read_bytes(self, p):
                self.n += 1
                if self.n == 2:
                    raise TreeUnavailable("시험 — 두 번째 읽기 실패")
                return self.tr.read_bytes(p)
        s6d = os.path.join(d, "snap6")
        snapshot(P_OK, t, s6d, rows, None)
        had = os.path.isdir(os.path.join(s6d, "tree"))
        try:
            snapshot(P_OK, Flaky(t), s6d, rows, None)
            raised = False
        except TreeUnavailable:
            raised = True
        left = sorted(os.listdir(s6d))
        s7d = os.path.join(d, "snap7")
        put(os.path.join(s7d, "tree", "old.txt"), "옛 실행\n")
        rc7, _, _ = run("snapshot", "--perspective", files["ok"], "--tree", os.path.join(d, "no-such-tree"), "--out", s7d)
        r_out = os.path.join(d, "recent-fail.tsv")
        put(r_out, "# 옛 실행\n")
        rc8, _, _ = run("recent", "--repo", os.path.join(d, "not-a-repo"), "--base", "HEAD", "--out", r_out)
        unrun = open(r_out + UNRUN_SUFFIX, encoding="utf-8").read() if os.path.exists(r_out + UNRUN_SUFFIX) else ""
        cell("f780-failed-run-leaves-no-stale-output — snapshot 이 복사 도중 실패하면 tree/ 도 임시 폴더도 남지 않는다 · 트리를 열기 전 실패도 옛 tree/ 를 지운다 · "
             "recent 실패는 옛 TSV 를 지우고 판정 불가 줄을 .unrun 에 남긴다(F-780 M6)",
             had and raised and "tree" not in left and not any(x.startswith(".tree-") for x in left)
             and rc7 == UNRUN and not os.path.exists(os.path.join(s7d, "tree"))
             and rc8 == UNRUN and not os.path.exists(r_out) and unrun.startswith("review_brief: 판정 불가 — "),
             f"had={had} raised={raised} left={left} rc7={rc7} rc8={rc8} unrun={unrun[:60]!r}")
        s9d = os.path.join(d, "snap9")
        rc9, so9, _ = run("snapshot", "--perspective", files["ok"], "--repo", repo, "--sha", base, "--recent", r_out, "--out", s9d)
        rc10, _, _ = run("snapshot", "--perspective", files["ok"], "--repo", repo, "--sha", base, "--recent", os.path.join(d, "never.tsv"), "--out", s9d)
        cell("snapshot-after-recent-unrun — 앞 단계가 .unrun 을 남겼으면 트리는 꺼내고, 아무 표지 없이 없는 목록은 판정 불가다", rc9 == 0 and "재지 못했다" in so9 and rc10 == UNRUN,
             f"rc9={rc9} rc10={rc10} {so9.strip()[:80]}")
        w = wdir("m5", P_OK, INTENT_OK, target=None)
        s_m5 = brief_status(w, 2)
        cell("f780-brief-without-target-json — 브리프가 필수인데 target.json(sha)이 없으면 not ok — 대상 sha 대조를 건너뛰지 않는다(F-780 M5)",
             s_m5[0] is True and s_m5[1] is False and any(TARGET_JSON in r for r in s_m5[2]), str(s_m5))
        crlf = P_OK.replace("\n", "\r\n")
        lf_t, cr_t = parse_target(P_OK), parse_target(crlf)
        cell("f780-crlf-perspective — CRLF 관점 파일도 목표 절 · 규칙 · 줄 번호 · 절 원문이 LF 와 같다(F-780 m4)",
             cr_t["declared"] and cr_t == lf_t and target_block(crlf) == target_block(P_OK), f"lf={len(lf_t['rules'])} cr={len(cr_t['rules'])}")

        # 색인(review_merge F-765 출처 풀기) — 작업 트리가 아니라 SHA · 두 꼴이 같은 목록 · 폴더 밖 symlink 는 담지 않는다
        want = sorted(list(files0) + ["feat/Out.swift", "feat/In.swift", "feat/Recent.swift"])
        ra, da, ea = open_tree(repo=repo, sha=base).all_files(), open_tree(tree=swarm).all_files(), open_tree(tree=esc).all_files()
        cell("tree-all-files", sorted(ra) == want and da == want and ea == [],
             f"repo {len(ra)} · dir {len(da)} · 기대 {len(want)} · symlink 트리 {ea[:3]}")

        # Tree 계약 — 못 읽음 ≠ 없음 · 부모 GIT_DIR 격리 · 서브모듈 있음 · 폴더 판 순서 · symlink 폴더 · 읽기 오류(S4 type-design 리뷰)
        other = os.path.join(d, "other")
        os.makedirs(other)
        git("init", "-q", cwd=other)
        saved = os.environ.get("GIT_DIR")
        os.environ["GIT_DIR"] = os.path.join(repo, ".git")
        try:
            try:
                open_tree(repo=other, sha=base)
                leaked = True
            except TreeUnavailable:
                leaked = False
        finally:
            if saved is None:
                os.environ.pop("GIT_DIR", None)
            else:
                os.environ["GIT_DIR"] = saved
        cell("tree-git-env-isolated", not leaked, "부모 GIT_DIR 가 다른 저장소를 가리켜도 --repo 저장소만 읽는다(그 커밋 없음 → 판정 불가)")
        gone = open_tree(repo=repo, sha=base)
        gone.repo = os.path.join(d, "gone")
        raised = []
        for f in (lambda: gone.exists("CLAUDE.md"), lambda: gone.size("CLAUDE.md"), lambda: gone.list_files("legacy"), lambda: gone.all_files()):
            try:
                f()
                raised.append(False)
            except TreeUnavailable:
                raised.append(True)
        ok_tree = open_tree(repo=repo, sha=base)
        cell("tree-git-failure-unrun", all(raised) and ok_tree.exists("nope.swift") is False and ok_tree.size("nope.swift") is None
             and ok_tree.list_files("nope") == [] and norm_rel("a\0b") is None, f"git 실패 → 판정 불가 {raised} · 없는 경로는 False · None · []")
        tree_oid = git("write-tree")
        git("update-index", "--add", "--cacheinfo", f"160000,{base},vendor/sub")
        sub_tree = git("write-tree")
        sub_commit = git("commit-tree", sub_tree, "-p", base, "-m", "sub")
        git("read-tree", tree_oid)
        st = open_tree(repo=repo, sha=sub_commit)
        cell("tree-submodule-exists", st.exists("vendor/sub") is True and st.size("vendor/sub") is None and st.read_bytes("vendor/sub") is None,
             "gitlink(160000)은 있음 · 파일(blob)은 아니다 — 폴더 판(archive 의 빈 폴더)과 같은 답")
        lay = os.path.join(swarm, "zz-layout")
        for rel in ("d/b.swift", "d/a_sub/x.swift"):
            put(os.path.join(lay, rel), "x\n")
        os.symlink(os.path.join(lay, "d"), os.path.join(lay, "alias"))
        locked, lockf = os.path.join(lay, "locked"), os.path.join(lay, "secret.swift")
        put(os.path.join(locked, "z.swift"), "x\n")
        put(lockf, "x\n")
        os.symlink(os.path.join(locked, "z.swift"), os.path.join(lay, "lnk"))   # 트리 안 · 못 여는 폴더 안 파일을 가리키는 symlink
        os.chmod(locked, 0)
        os.chmod(lockf, 0)
        dt_ = open_tree(tree=swarm)
        try:
            order = dt_.list_files("zz-layout/d")
            alias = dt_.list_files("zz-layout/alias")
            walk_raised = read_raised = False
            try:
                dt_.all_files()
            except TreeUnavailable:
                walk_raised = True
            try:
                dt_.read_bytes("zz-layout/secret.swift")
            except TreeUnavailable:
                read_raised = True
            exists_raised = []
            for rel in ("zz-layout/locked/z.swift", "zz-layout/lnk"):
                try:
                    dt_.exists(rel)
                    exists_raised.append(False)
                except TreeUnavailable:
                    exists_raised.append(True)
            exists_raised = all(exists_raised)
        finally:
            os.chmod(locked, 0o755)
            os.chmod(lockf, 0o644)
            shutil.rmtree(lay)
        cell("tree-dir-contract", order == ["zz-layout/d/a_sub/x.swift", "zz-layout/d/b.swift"] and alias == ["zz-layout/alias"]
             and (walk_raised and read_raised and exists_raised or os.geteuid() == 0),
             f"순서 {order} · symlink 폴더 {alias} · 못 읽는 폴더 판정 불가 {walk_raised} · 못 읽는 파일 판정 불가 {read_raised} · "
             f"못 여는 폴더 안 경로 판정 불가 {exists_raised}")

    passed = sum(results)
    print(f"self-test {passed}/{len(results)} passed")
    return OK if passed == len(results) else REJECT


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
