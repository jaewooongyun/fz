#!/usr/bin/env python3
# lint:no-root-anchor — 플러그인 루트를 참조하지 않는다. 잴 트리는 호출자가 넘긴다.
"""freeze_baseline.py — git 이 보는 트리 파일 목록과 내용 해시. A/B 판정기(ab_ledger.py · ab_ledger_collect.py)가 import 한다.

⛔ 파일 목록은 직접 걷지 않고 `git ls-files --cached --others --exclude-standard` 를 쓴다 —
   git 이 이미 "이 트리에 속한 파일" 을 권위 있게 정의하고 `.gitignore` 도 해석한다.
   직접 walk 하면 제외 규칙을 재구현하게 되고, 그 재구현이 어긋나는 순간 해시가 비결정적이 된다.

  python3 scripts/freeze_baseline.py --self-test      0 통과 · 1 실패 · 2 사용법

Python 3.9 stdlib 전용.
"""
from __future__ import annotations

import hashlib
import pathlib
import subprocess
import sys


def git(root: pathlib.Path, *args):
    """git 호출. 실패는 None — 빈 결과가 아니라 판정 불가다."""
    try:
        r = subprocess.run(["git", "-C", str(root), *args],
                           capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.SubprocessError):
        return None
    return r.stdout if r.returncode == 0 else None


def tree_files(root: pathlib.Path, exclude=()):
    """git 이 보는 트리 파일 목록 (추적 + 미추적 비무시).

    exclude = 뺄 경로(루트 상대). git 을 부르지 못하면 None.
    """
    out = git(root, "ls-files", "--cached", "--others", "--exclude-standard")
    if out is None:
        return None
    # ⛔ 작업 트리에서 지운(아직 커밋하지 않은) 추적 파일은 트리에 없다 — 목록에 넣으면 해시가 '읽기 실패' 로 통째로 None 이 된다
    #    (실측 2026-09-26: 지운 fixture 1개 때문에 A/B C arm 원본 해시가 None — 모든 C run 이 미완주로 판정됐다)
    ex = set(exclude) | set((git(root, "ls-files", "--deleted") or "").splitlines())
    return sorted(set(l for l in out.splitlines() if l.strip() and l not in ex))


def hash_file(p: pathlib.Path):
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def collect_hashes(root: pathlib.Path, files):
    """경로 → sha256. 읽기 실패는 **따로 돌려준다** — 조용히 빼면 분모가 줄어든다."""
    got, unread = {}, []
    for rel in files:
        fp = root / rel
        try:
            got[rel] = hash_file(fp)
        except OSError as e:
            unread.append(f"{rel}: {type(e).__name__}")
    return got, unread


def self_test():
    """실제 git 저장소에서 잰다 — 목록에 무엇이 들고 빠지는지, 못 잰 것이 빈 결과로 읽히지 않는지."""
    import tempfile

    with tempfile.TemporaryDirectory() as tmp:
        r, plain = pathlib.Path(tmp, "r"), pathlib.Path(tmp, "plain")
        plain.mkdir()
        subprocess.run(["git", "init", "-q", str(r)], capture_output=True)
        for name, text in (("kept.md", "K\n"), ("gone.md", "G\n"), (".gitignore", "ignored.md\n"), ("ignored.md", "I\n")):
            (r / name).write_text(text, encoding="utf-8")
        git(r, "add", "kept.md", "gone.md", ".gitignore")
        (r / "gone.md").unlink()
        (r / "new.md").write_text("N\n", encoding="utf-8")
        got, unread = collect_hashes(r, ["kept.md", "nope.md"])
        cells = [
            ("추적 · 미추적은 들고 무시 · 지운 파일은 빠진다", tree_files(r) == [".gitignore", "kept.md", "new.md"]),
            ("exclude 로 준 경로는 빠진다", tree_files(r, exclude=("kept.md",)) == [".gitignore", "new.md"]),
            ("git 저장소가 아니면 빈 목록이 아니라 None", tree_files(plain) is None),
            ("해시는 내용의 sha256", got == {"kept.md": hashlib.sha256(b"K\n").hexdigest()}),
            ("읽지 못한 파일은 따로 돌려준다", unread == ["nope.md: FileNotFoundError"]),
        ]
    bad = [n for n, ok in cells if not ok]
    print(f"self-test {len(cells) - len(bad)}/{len(cells)} 통과")
    for n in bad:
        print(f"  FAIL {n}")
    return 1 if bad else 0


if __name__ == "__main__":
    if sys.argv[1:] != ["--self-test"]:
        print("usage: freeze_baseline.py --self-test", file=sys.stderr)
        sys.exit(2)
    sys.exit(self_test())
