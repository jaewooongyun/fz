#!/usr/bin/env python3
# lint:no-root-anchor — 잴 폴더는 부르는 쪽이 준다. 플러그인 루트를 참조하지 않는다.
"""tree_key.py — 통과 기록의 열쇠가 되는 지문과 그 기록이 함께 쓰는 이름.

판정기(gate_check.py `--reverify` 재사용) · 러너 실행기(run_runners.py) · 점검 선택기(health_select.py)가 같은 함수로 잰다 — 세 도구는 서로를 부르지 않고 이 파일만 부른다.
⛔ 표준 라이브러리만 쓴다. 다른 scripts/ 모듈을 부르면 러너 실행기가 판정기를 통째로 싣게 된다.
"""
from __future__ import annotations

import hashlib
import os
import re
import shutil
import stat
import subprocess
import time

HASH_LEN = 12                  # sha256 앞 N자
RUNNER_CACHE_ENV, GATE_TIMEOUT_ENV, RUNNER_FRESH_ENV = "FZ_RUNNER_CACHE", "FZ_GATE_TIMEOUT", "FZ_RUNNER_FRESH"
RUNNER_NOTICE_ENV = "FZ_RUNNER_NOTICE"   # `run_runners.py --once` 가 통과 기록을 다시 쓴 사실을 적을 파일. CHECK 의 출력에 섞으면 EXPECT 가 그 글을 증거로 읽는다(F-1101)
PASS_MAX_AGE_S = 24 * 3600   # ponytail: 트리 밖 환경은 기록에 묶지 않고 하루 안 기록만 쓴다 — 묶어야 하면 env 지문을 기록에 더한다
HARNESS_SCOPE = re.compile(r"^# @health-scope:[ \t]*harness[ \t]*$", re.M)   # 러너 머리 표지 — 사본에서 하네스를 다시 도는 메타 러너


def sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:HASH_LEN]


def path_fingerprint() -> str:
    entries = os.environ.get("PATH", "").split(os.pathsep)
    return f"{sha(os.pathsep.join(entries))}/{len(entries)} entries"


def item_digest(path, root=None):
    """파일 하나의 지문 — lstat 유형 · 실행 비트 · (링크면 대상 문자열) · 내용(링크는 따라 읽는다). 없으면 'absent'.

    `root` 를 주면 그 밖을 가리키는 링크는 None(지문 없음)이다 — 트리 밖 내용은 트리 지문이 묶지 못한다.
    - Important: 트리 지문(`tree_fingerprint` · `--reverify` 재사용 · `run_runners.py --once`)과 측정 지문이 같은 함수를 쓴다(F-1056 · F-1053).
    """
    try:
        st = os.lstat(path)
    except FileNotFoundError:
        return "absent"
    except OSError:
        return None
    parts = [str(stat.S_IFMT(st.st_mode))]
    if stat.S_ISLNK(st.st_mode):
        real = os.path.realpath(path)
        if root is not None and os.path.commonpath([real, os.path.realpath(root)]) != os.path.realpath(root):
            return None
        parts.append(os.readlink(path))
    try:
        parts.append(str(bool(os.stat(path).st_mode & 0o111)))
        h = hashlib.sha256()
        if os.path.isfile(path):
            with open(path, "rb") as fh:
                for chunk in iter(lambda: fh.read(1 << 20), b""):
                    h.update(chunk)
        parts.append(h.hexdigest())
    except OSError:
        parts.append("dangling")
    return sha("|".join(parts))


def changed_since(paths, since) -> bool:
    """그 시각(epoch 초) 뒤에 바뀐 것이 있는가 — ctime 으로 본다(내용 · 이름 · 권한을 되돌려도 남는다). 링크는 가리키는 것도 본다. 없는 경로는 건너뛴다 — 지운 흔적은 윗폴더에 있다."""
    for p in dict.fromkeys(paths):
        for look in (os.lstat, os.stat):
            try:
                if look(p).st_ctime > since - 0.02:   # 파일 시각이 몇 밀리초 거칠게 적히는 커널이 있다
                    return True
            except OSError:
                pass
    return False


def tree_fingerprint(cwd, deadline=None, since=None):
    """`cwd` 가 든 git 작업 트리의 내용 지문 — HEAD 트리 해시 + 바뀐 · 새 파일마다 `item_digest` + 추적 파일의 이름 · 크기와 새 폴더의 이름. 못 재면 None.

    None = 저장소 아님 · 커밋 없음 · git 실패 · 트리 밖을 가리키는 링크(추적 중이든 새 파일이든) · 바뀐 서브모듈이나 안쪽 저장소(내용을 git 이 말해 주지 않는다) ·
    `deadline`(monotonic 초)을 넘김 · `since`(epoch 초)를 주었는데 그 뒤에 바뀐 것이 있음. 무시(ignored) 파일은 넣지 않는다.
    `since` 는 끝난 뒤에 한 번 재고 '그때도 이 내용이었다' 를 말하려는 부르는 쪽의 것이다 — 덮는 것(파일 · 폴더 · HEAD · 색인)의 ctime 으로 본다.
    내용을 다 잰 뒤에 보므로 재는 동안 바뀐 것도 걸린다. 무시 파일만 생긴 폴더도 바뀐 것으로 본다(재사용을 한 번 놓칠 뿐이다).
    색인 플래그(assume-unchanged · skip-worktree)가 붙은 파일은 `git status` 가 바뀐 것을 숨기므로 플래그와 내용을 따로 잰다(F-1104).
    """
    def left():
        return 60.0 if deadline is None else min(60.0, deadline - time.monotonic())

    def git(*args):
        if left() <= 0:
            return None
        try:
            r = subprocess.run(["git", "-C", str(cwd), *args], capture_output=True, stdin=subprocess.DEVNULL, timeout=left(),
                               env=dict(os.environ, GIT_OPTIONAL_LOCKS="0"))   # 재기만 한다 — 대상 저장소의 색인을 잠그거나 새로 쓰지 않는다
        except (OSError, subprocess.SubprocessError):
            return None
        return r.stdout.decode("utf-8", "surrogateescape") if r.returncode == 0 else None
    top = (git("rev-parse", "--show-toplevel") or "").strip()
    head = (git("rev-parse", "HEAD^{tree}") or "").strip()
    if not top or not head:
        return None
    # 셋 다 꼭대기에서 부른다 — `ls-files` 는 부른 폴더 아래만 낸다
    status = git("-C", top, "-c", "core.fileMode=true", "status", "--porcelain=v1", "-z", "--no-renames", "--untracked-files=all", "--ignore-submodules=none")
    staged, tags = git("-C", top, "ls-files", "-s", "-z"), git("-C", top, "ls-files", "-v", "-z")
    fresh = git("-C", top, "ls-files", "-o", "--directory", "--exclude-standard", "-z")
    if None in (status, staged, tags, fresh):
        return None
    hidden = [e for e in tags.split("\0") if len(e) > 2 and (e[0].islower() or e[0] == "S")]
    tracked = [(e[:6], e.split("\t", 1)[1]) for e in staged.split("\0") if "\t" in e]
    if any(mode == "120000" and item_digest(os.path.join(top, rel), top) is None for mode, rel in tracked):
        return None
    parts, paths = [], [top]
    for e in status.split("\0"):
        if len(e) < 4:
            continue
        p = os.path.join(top, e[3:])
        d = None if os.path.isdir(p) and not os.path.islink(p) else item_digest(p, top)
        if d is None or left() <= 0:
            return None
        parts.append(f"{e[3:]}={d}")
        paths.append(p)
    # 여기부터 둘은 `git status` 가 말하지 않는 것이다 — 폴더(비었거나 무시 파일만 든 새 폴더 · 지운 파일이 남긴 폴더) · 이름의 대소문자 ·
    #   줄 끝이나 필터 때문에 색인과 다른 본문(크기로 본다) · 비운 서브모듈
    for e in fresh.split("\0"):
        for d, _, _ in os.walk(os.path.join(top, e)) if e.endswith("/") else ():
            if left() <= 0:
                return None
            parts.append(os.path.relpath(d, top) + "/")
            paths.append(d)

    def listing(d):
        try:
            return {x.name: x for x in os.scandir(os.path.join(top, d))}
        except OSError:
            while d and not os.path.isdir(os.path.join(top, d)):
                d = os.path.dirname(d)
            return d   # 폴더가 없다 — 남아 있는 가장 가까운 윗폴더
    seen, names = {}, {rel for _, rel in tracked}
    for rel in list(names):   # 윗폴더도 — 이름의 대소문자만 바뀐 폴더를 git 은 말하지 않는다
        while (rel := os.path.dirname(rel)) and rel not in names:
            names.add(rel)
    for rel in names:
        if left() <= 0:
            return None
        d, name = os.path.split(rel)
        if d not in seen:
            seen[d] = listing(d)
        x = seen[d].get(name) if isinstance(seen[d], dict) else seen[d]
        try:
            if isinstance(x, os.DirEntry):
                x = len(os.listdir(x.path)) > 0 if x.is_dir(follow_symlinks=False) else x.stat(follow_symlinks=False).st_size
        except OSError:
            return None
        parts.append(f"{rel}#{x}")
    for e in hidden:
        d = item_digest(os.path.join(top, e[2:]), top)
        if d is None or left() <= 0:
            return None
        parts.append(f"{e}={d}")
    if since is not None:
        ref = (git("rev-parse", "--symbolic-full-name", "HEAD") or "").strip()
        kept = git("-C", top, "rev-parse", *[x for n in ("HEAD", "index", "packed-refs", "reftable/tables.list", ref) if n for x in ("--git-path", n)])
        if kept is None or changed_since([os.path.join(top, x) for x in [*paths, *names, *kept.splitlines()]], since):
            return None

    def fp(text):   # 경로 바이트 그대로(surrogateescape) — UTF-8 아닌 이름도 잰다 · UTF-8 입력이면 sha() 와 같은 값(GR2-06 · 공용 sha 는 엄격 그대로)
        return hashlib.sha256(text.encode("utf-8", "surrogateescape")).hexdigest()[:HASH_LEN]
    return fp(head + "|" + fp(staged) + "|" + "|".join(sorted(parts)))   # 색인(ls-files -s)도 — 스테이징만 바뀌어도 지문이 달라진다(GR2-04)


def env_fingerprint() -> str:
    """실행 환경 지문 — 증거의 provenance 축.

    ⛔ 승인 도장(`oracle_hash`)과 **분리한다.** 두 해시의 목적이 다르다.

    | 해시 | 무엇을 묶나 | 환경 |
    |------|------------|:----:|
    | 승인 도장 | 사람·GPT 가 승인한 oracle | ⛔ 제외 |
    | 증거 서명 | 이 결과가 **어느 환경에서** 나왔나 | ✅ 포함 |
    """
    return sha(f"{os.environ.get('SHELL', '/bin/sh')}|{path_fingerprint()}|claude={cli_version()}")[:HASH_LEN]


_CLI_CACHE: dict = {}


def cli_version() -> str:
    """`claude --version` 첫 줄(없으면 `none` · 못 읽으면 `?`) — 증거 지문에 묶는다(F-629).
    health-check 가 CLI 로 재는 항목(plugin validate · plugin test)은 CLI 판이 바뀌면 같은 트리에서도 결과가 바뀐다 — 판이 지문에
    없으면 기준선과 끝 검증의 차이를 트리 탓으로 읽는다. 지문은 증거에 기록된 값으로 재계산하므로 이미 찍힌 증거는 그대로다.
    PATH 마다 한 번만 부른다."""
    key = os.environ.get("PATH", "")
    if key not in _CLI_CACHE:
        exe = shutil.which("claude")
        try:
            r = subprocess.run([exe, "--version"], stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=10) if exe else None
            _CLI_CACHE[key] = "none" if r is None else ((r.stdout or "").strip().splitlines() or ["?"])[0][:60]
        except (OSError, subprocess.SubprocessError):
            _CLI_CACHE[key] = "?"
    return _CLI_CACHE[key]
