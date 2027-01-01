#!/usr/bin/env python3
# diff-parse: not-a-diff
# lint:no-root-anchor — 잴 트리는 --repo 로 받는다.
"""revert_table.py — 고친 줄을 하나씩 되돌린 사본에서 이름을 댄 셀이 떨어지는지 보고 `| 더한 줄 | 시험 | 본 결과 |` 표를 낸다(F-1400).

  revert_table.py --repo <트리> --rows <목록.json> [--final '<명령>'] [--fresh]
  revert_table.py --self-test

목록은 `[{"file", "old", "new", "cell", "test"?}]` 이다. `old`(지금 글)를 `new`(되돌린 글)로 바꾼다. `old` 는 그 파일에 한 번만 있어야 한다 — 같은 줄이 둘이면 앞뒤 줄을 함께 적는다.
`test` 가 없으면 그 파일의 시험이다: `--self-test` 가 있는 스크립트면 그것, 러너면 자기 자신. 준 `test` 는 그 파일을 불러야 한다 — 행마다 상관없는 큰 시험을 돌면 몇 시간이 된다.
느린 합격 검사는 `--final` 에 한 번만 둔다. 되돌리지 않은 사본에서 끝에 한 번 돌고, 줄마다의 근거로는 쓰지 않는다.

- 시작할 때 트리를 한 번 떠 두고 그 사본에서만 잰다. 뜨는 사이에 원본이 바뀌면 2 로 멈춘다
- 넷씩 함께 돌고, 묶음마다 그 시험을 되돌리지 않은 사본에서도 함께 돈다. 그것이 떨어지면 되돌려서 떨어진 것인지 알 수 없어 표를 내지 않는다
- 결과는 `<목록>.cache.json` 에 두고 행 · 시험 명령 · 사본의 내용 · 시험에 준 환경 · 이 스크립트가 모두 같을 때만 다시 쓴다. 되돌리지 않은 사본은 늘 다시 돈다.
  트리 밖 파일(HOME 의 설정)을 읽는 시험이면 그 변화를 모르므로 `--fresh` 로 돈다

exit: 0 모든 행이 이름을 댄 셀에서 떨어졌고 `--final` 도 통과 · 1 그러지 못한 행이 있음 · 2 재지 못함(목록 오류 · 되돌리지 않은 사본이 떨어짐 · 뜨는 사이에 바뀜)
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import tree_key   # noqa: E402

BATCH, TEST_S, FINAL_S = 4, 600, 3600
SKIP = (".git", "__pycache__")
ME = tree_key.item_digest(os.path.abspath(__file__))   # 판정하는 코드가 바뀌면 앞 결과를 다시 쓰지 않는다


class Stop(Exception):
    """재지 못했다 — exit 2."""


def test_env() -> dict:
    return {k: os.environ[k] for k in ("PATH", "HOME", "LANG", "TMPDIR") if k in os.environ}


def spot(folder, name) -> str:
    """그 항목 자신의 자리 — 링크여도 가리키는 파일이 아니다."""
    return os.path.join(os.path.realpath(folder), name)


def digest(root, own=()) -> str:
    """폴더의 내용 지문 — 사본과 원본을 같은 함수로 잰다. 뜨지 않는 것(SKIP · own = 이 도구가 쓰는 파일의 자리)은 재지 않는다."""
    out = []
    for d, ds, fs in os.walk(root):
        ds[:] = sorted(x for x in ds if x not in SKIP)
        for n in sorted([x for x in fs if x not in SKIP] + [x for x in ds if os.path.islink(os.path.join(d, x))]):   # 딸린 작업 트리의 `.git` 은 파일이다
            p = os.path.join(d, n)
            if spot(d, n) not in own:
                out.append(f"{os.path.relpath(p, root)}={tree_key.item_digest(p)}")
    return tree_key.sha("\n".join(out))


def sh(cmd, cwd, limit):
    """(종료 값 | None = 시간을 넘김, 출력) — 시간을 넘기면 자식까지 끝낸다."""
    p = subprocess.Popen(["bash", "-c", cmd], cwd=cwd, env=test_env(), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, start_new_session=True)
    try:
        out, rc = p.communicate(timeout=limit)[0], p.returncode
    except subprocess.TimeoutExpired:
        os.killpg(p.pid, signal.SIGKILL)
        out, rc = p.communicate()[0], None
    return rc, out.decode("utf-8", "replace")


def failed_cells(out) -> list:
    return [ln.strip() for ln in out.splitlines() if re.match(r"\s*(?:FAIL\b|✗|⛔)|.*: FAIL\b", ln)]


def names_cell(line, cell) -> bool:
    """실패 줄이 그 셀의 것인가 — 줄 앞의 이름으로만 본다. 다른 셀의 설명에 나온 이름은 세지 않는다."""
    n = re.escape(cell)
    return bool(re.match(rf"(?:FAIL\b|✗|⛔)[\s:]*(?:\[{n}\]|{n}):?(?:\s|$)|{n}(?: — .*)?: FAIL\b", line))


def pick_test(row, root) -> str:
    """그 행의 시험 명령. 그 파일을 부르지 않는 시험은 받지 않는다 — 명령이나 명령이 부르는 파일의 글에 이름이 있어야 한다."""
    rel, base = row["file"], os.path.basename(row["file"])
    body = open(os.path.join(root, rel), encoding="utf-8", errors="replace").read()
    run = {".py": "python3 -B", ".js": "node", ".sh": "bash"}.get(os.path.splitext(base)[1])
    if not row.get("test"):
        if run and base != "run.sh" and "--self-test" in body:
            return f"{run} {rel} --self-test"
        if run and rel.startswith("tests/"):
            return f"{run} {rel}"
        raise Stop(f"{rel}: 자체 시험이 없다 — 행에 `test` 를 적는다")
    name = re.compile(r"(?<![\w-])" + re.escape(base[:-3] if base.endswith(".py") else base) + r"(?![\w-])")
    texts = [row["test"]]
    for w in re.findall(r"[\w./+@-]+", row["test"]):
        p = os.path.join(root, w)
        if os.path.isfile(p):
            texts.append("\n".join(ln for ln in open(p, encoding="utf-8", errors="replace").read().splitlines() if not ln.lstrip().startswith(("#", "//"))))
    if not any(name.search(t) for t in texts):
        raise Stop(f"{rel}: 준 시험 `{row['test']}` 이 이 파일을 부르지 않는다 — 느린 합격 검사는 --final 에 둔다")
    return row["test"]


def line_said(text, row) -> str:
    """`더한 줄` 칸에 적을 글 — 되돌리면 없어지는 첫 줄. 표의 칸을 깨는 글자(`|` · 백틱)가 있으면 그 사이의 가장 긴 조각이다."""
    a = text.index(row["old"])
    lo, hi = text.rfind("\n", 0, a) + 1, text.find("\n", a + len(row["old"]))
    now = text[lo:hi if hi >= 0 else len(text)]
    left = (text[lo:a] + row["new"] + text[a + len(row["old"]):hi if hi >= 0 else len(text)]).splitlines()
    gone = [ln for ln in now.splitlines() if ln.strip() and ln not in left] or [now]
    return max(re.split(r"[|`]", gone[0]), key=len).strip()


def load_rows(path, root) -> list:
    try:
        rows = json.load(open(path, encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise Stop(f"목록을 못 읽었다 — {path}: {type(e).__name__}")
    if not isinstance(rows, list) or not rows:
        raise Stop("목록이 비었거나 배열이 아니다")
    out, bad = [], []
    for i, r in enumerate(rows, 1):
        if not isinstance(r, dict) or not all(isinstance(r.get(k), str) for k in ("file", "old", "new", "cell")) or not r["old"] or not re.fullmatch(r"[\w./-]+", r["cell"]):
            bad.append(f"{i}행: file · old · new · cell 이 글자여야 한다(old 는 비우지 않는다 · cell 은 시험이 찍는 이름 하나)")
            continue
        p = os.path.join(root, r["file"])
        rel = os.path.relpath(os.path.realpath(p), os.path.realpath(root))
        if rel != r["file"] or rel.startswith(".."):   # 절대 경로와 링크는 사본이 아닌 파일을 고치게 된다
            bad.append(f"{i}행 {r['file']}: 트리 밖이나 링크를 가리킨다 — 트리 안 진짜 파일의 상대 경로로 적는다")
            continue
        text = open(p, encoding="utf-8", newline="").read() if os.path.isfile(p) else None
        n = text.count(r["old"]) if text is not None else -1
        if n != 1:
            bad.append(f"{i}행 {r['file']}: " + ("파일이 없다" if n < 0 else f"old 가 {n}번 나온다 — 앞뒤 줄을 함께 적어 하나로 만든다" if n else "old 가 없다"))
            continue
        try:
            out.append(dict(r, cmd=pick_test(r, root), said=line_said(text, r)))
        except Stop as e:
            bad.append(f"{i}행 {e}")
    if bad:
        raise Stop("\n".join(bad))
    return out


def measure(src, cmd, row=None, limit=None):
    """사본 하나를 새로 떠서(행이 있으면 그 줄을 되돌리고) 시험을 돈다."""
    with tempfile.TemporaryDirectory(prefix="fz-revert-") as td:
        t = os.path.join(td, "t")
        shutil.copytree(src, t, symlinks=True)
        if row:
            p = os.path.join(t, row["file"])
            s = open(p, encoding="utf-8", newline="").read()
            with open(p, "w", encoding="utf-8", newline="") as fh:
                fh.write(s.replace(row["old"], row["new"]))
        return sh(cmd, t, limit or TEST_S)


def judge(row, rc, out):
    """(표에 적을 낱말, 표 아래에 적을 까닭) — 이름을 댄 셀이 떨어진 것만 `실패` 다. 나머지에는 그 낱말을 쓰지 않는다: 표를 읽는 쪽이 그 낱말로 센다."""
    bad = failed_cells(out)
    if rc is None:
        return "시간을 넘김", f"{TEST_S}초"
    if rc and any(names_cell(ln, row["cell"]) for ln in bad):
        return f"실패 — rc {rc}", ""
    if rc == 0:
        return "못 잡음 — 통과했다", ""
    return ("다른 셀에서 떨어짐", " / ".join(ln[:120] for ln in bad[:3])) if bad else ("셀을 내기 전에 죽음", (out.strip().splitlines() or [""])[-1][:200])


def table(repo, rows_path, final=None, fresh=False) -> int:
    with tempfile.TemporaryDirectory(prefix="fz-revert-src-") as td:
        src, cache_path = os.path.join(td, "s"), rows_path + ".cache.json"
        own = {spot(*os.path.split(x)) for x in (rows_path, cache_path)}   # 목록을 트리 안에 두어도 이 도구가 쓴 파일이 다음 지문을 바꾸지 않게 한다
        shutil.copytree(repo, src, symlinks=True, ignore=lambda d, names: [n for n in names if n in SKIP or spot(d, n) in own])
        whole = digest(src)
        if digest(repo, own) != whole:
            raise Stop("트리를 뜨는 사이에 바뀌었다 — 고치는 일이 끝난 뒤에 다시 부른다")
        rows = load_rows(rows_path, src)
        if os.path.exists(os.path.join(repo, ".git")):   # git 으로 파일을 세는 시험이 있다 — 원본의 저장소를 건드리지 않게 새로 만든다
            for a in (["init", "-q"], ["config", "gc.auto", "0"], ["config", "maintenance.auto", "false"], ["add", "-A"],   # 배경 정리가 돌면 사본을 뜨는 사이에 파일이 사라진다
                      ["-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c", "core.hooksPath=/dev/null", "commit", "-qm", "base"]):
                subprocess.run(["git", "-C", src, *a], check=True, capture_output=True, stdin=subprocess.DEVNULL)
        try:
            cache = {} if fresh else json.load(open(cache_path, encoding="utf-8"))
        except (OSError, ValueError):
            cache = {}
        for r in rows:
            r["key"] = tree_key.sha(json.dumps([r["file"], r["old"], r["new"], r["cell"], r["cmd"], whole, test_env(), ME], ensure_ascii=False, sort_keys=True))
            got = cache.get(r["key"]) if isinstance(cache, dict) else None
            r["got"] = got if isinstance(got, list) and [type(x) for x in got] == [str, str] else None
        todo = [r for r in rows if not r["got"]]
        batches = [todo[i:i + BATCH] for i in range(0, len(todo), BATCH)]
        rest = {r["cmd"] for r in rows} - {r["cmd"] for r in todo}   # 다시 쓰는 행만 있는 시험도 되돌리지 않은 사본에서 한 번 돈다
        plans = [(b, sorted({r["cmd"] for r in b})) for b in batches] + [([], sorted(rest)[i:i + BATCH]) for i in range(0, len(rest), BATCH)]
        for batch, controls in plans:
            with ThreadPoolExecutor(2 * BATCH) as ex:
                plain = [(c, ex.submit(measure, src, c)) for c in controls]
                mine = [(r, ex.submit(measure, src, r["cmd"], r)) for r in batch]
                red = [(c, *f.result()) for c, f in plain]
                for r, f in mine:
                    r["got"] = list(judge(r, *f.result()))
            red = [f"`{c}` — {'시간을 넘김' if rc is None else f'rc {rc}'} {' / '.join(failed_cells(out)[:3]) or (out.strip().splitlines() or [''])[-1][:200]}" for c, rc, out in red if rc != 0]
            if red:
                raise Stop("되돌리지 않은 사본에서 이미 떨어진다 — 표를 내지 않는다\n" + "\n".join(red))
        again = [r for r in rows if r not in todo]
        with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=os.path.dirname(os.path.abspath(cache_path)), delete=False) as fh:
            json.dump({r["key"]: r["got"] for r in rows if r["got"][0].startswith("실패")}, fh, ensure_ascii=False)   # 잡지 못한 줄은 다시 돈다 — 기계가 바빠 시간을 넘긴 것일 수 있다
        os.replace(fh.name, cache_path)   # 캐시 자리가 링크여도 가리키는 파일을 덮지 않는다
        print("| 더한 줄 | 시험 | 본 결과 |\n|---|---|---|")
        for r in rows:
            print(f"| `{r['file']}` — {r['said']} | `{r['cmd'].replace('|', chr(92) + '|')}` 의 {r['cell'].replace('|', chr(92) + '|')} | {r['got'][0]} |")
        missed = [(i, r) for i, r in enumerate(rows, 1) if not r["got"][0].startswith("실패")]
        print(f"\n되돌린 줄 {len(rows)} · 셀이 잡은 줄 {len(rows) - len(missed)}" + (f" · 앞 결과를 다시 쓴 줄 {len(again)}: {' · '.join(r['cell'] for r in again)}" if again else ""))
        for i, r in missed:
            print(f"  ✗ {i}행 {r['cell']}: {r['got'][0]}" + (f" ({r['got'][1]})" if r["got"][1] else ""))
        bad_end = False
        if final:
            at = time.monotonic()
            rc, out = measure(src, final, limit=FINAL_S)
            bad_end = rc != 0
            print(f"끝 검사 `{final}`: {'통과' if rc == 0 else '시간을 넘김' if rc is None else f'떨어짐 rc {rc}'} · {time.monotonic() - at:.0f}초")
            if bad_end:
                print("\n".join(out.strip().splitlines()[-10:]))
        return 1 if missed or bad_end else 0


# ── 자체 시험 ──────────────────────────────────────────────────────
SAMPLE = {
    "scripts/a.py": '''import os, sys
from b import top


def f(x):
    if x < 0:
        return 0
    if x > top():
        return top()
    return x


if "--self-test" in sys.argv:
    with open(os.path.join(os.environ["TMPDIR"], "log"), "a") as fh:
        fh.write("own\\n")
    bad = 0
    for name, got, want in (("neg", f(-1), 0), ("top — neg 도 부른다", f(99), 9), ("mid", f(3), 3)):
        bad |= got != want
        print("FAIL " if got != want else "PASS ", name)
    sys.exit(bad)
''',
    "scripts/b.py": "def top():\n    return 9\n",
    "scripts/c.py": "X = 1\nX = 1\n",
    "tests/big/run.sh": 'echo big >> "$TMPDIR/log"\n[ ! -e red ] || { echo "FAIL big"; exit 1; }\necho PASS big\n',
}
NEG = {"file": "scripts/a.py", "old": "    if x < 0:\n        return 0\n", "new": "", "cell": "neg"}
TOP = {"file": "scripts/a.py", "old": "    if x > top():\n        return top()\n", "new": "", "cell": "top"}


def self_test() -> int:
    import contextlib
    import io
    from unittest import mock
    done = []

    def scene(name, rows, want, has=(), lacks=(), log=None, edit=None, before=None, runs=1, env=None, inside=False, **kw):
        """표본 트리 하나에서 `runs` 번 부른다 — 마지막 출력과 종료 값 · 시험이 돈 횟수(log)를 본다. edit 는 마지막 실행 앞에 트리를 고친다 · inside 면 목록을 트리 안에 둔다."""
        with tempfile.TemporaryDirectory() as td:
            repo, tmp = os.path.join(td, "repo"), os.path.join(td, "tmp")
            os.mkdir(tmp)
            for k, v in SAMPLE.items():
                os.makedirs(os.path.dirname(os.path.join(repo, k)), exist_ok=True)
                open(os.path.join(repo, k), "w", encoding="utf-8").write(v)
            listing = os.path.join(repo if inside else td, "rows.json")
            json.dump(rows, open(listing, "w", encoding="utf-8"), ensure_ascii=False)
            keep = {k: os.environ.get(k) for k in ("TMPDIR", "LANG")}
            os.environ["TMPDIR"] = tmp
            try:
                if before:
                    before(repo)
                for n in range(runs):
                    if n == runs - 1:
                        if edit:
                            edit(repo)
                        os.environ.update(env or {})
                        open(os.path.join(tmp, "log"), "w").close()
                    out = io.StringIO()
                    with contextlib.redirect_stdout(out):
                        try:
                            rc = table(repo, listing, **kw)
                        except Stop as e:
                            rc = 2
                            print(e)
                        except Exception as e:   # 시험이 이름을 찍기 전에 죽지 않게 한다
                            rc = repr(e)
                text, ran = out.getvalue(), open(os.path.join(tmp, "log")).read().split()
            finally:
                for k, v in keep.items():
                    os.environ.pop(k, None) if v is None else os.environ.update({k: v})
            why = [f"rc {rc} ≠ {want}"] if rc != want else []
            why += [f"없음 {x!r}" for x in has if x not in text] + [f"있음 {x!r}" for x in lacks if x in text]
            why += [f"돈 횟수 {ran} ≠ {log}"] if log is not None and sorted(ran) != sorted(log) else []
            done.append((name, why, text))
            return text

    def write(rel, text, mode="w"):
        def go(repo):
            with open(os.path.join(repo, rel), mode, encoding="utf-8") as fh:
                fh.write(text)
        return go

    good = scene("f1400-own-test-only", [NEG, TOP], 0, ["되돌린 줄 2 · 셀이 잡은 줄 2", "python3 -B scripts/a.py --self-test"], ["big"], ["own"] * 3)
    scene("f1400-foreign-test-refused", [dict(NEG, test="bash tests/big/run.sh")], 2, ["이 파일을 부르지 않는다"], ["| 더한 줄"], [])
    scene("f1400-no-test-refused", [{"file": "scripts/b.py", "old": "9", "new": "8", "cell": "top"}], 2, ["행에 `test` 를 적는다"], log=[])
    scene("f1400-final-runs-once", [NEG, TOP], 0, ["끝 검사 `bash tests/big/run.sh`: 통과"], log=["own"] * 3 + ["big"], final="bash tests/big/run.sh")
    scene("f1400-final-red-fails", [NEG], 1, ["끝 검사 `bash tests/big/run.sh`: 떨어짐 rc 1", "셀이 잡은 줄 1"], before=write("red", ""), final="bash tests/big/run.sh")
    scene("f1400-red-control-stops", [NEG], 2, ["되돌리지 않은 사본에서 이미 떨어진다", "FAIL  mid"], ["| 더한 줄"], before=write("scripts/a.py", SAMPLE["scripts/a.py"].replace("f(3), 3", "f(3), 4")))
    scene("f1400-linked-worktree", [NEG], 0, ["셀이 잡은 줄 1"], before=write(".git", "gitdir: /nowhere\n"))
    scene("f1400-no-background-gc", [dict(NEG, test='[ "$(git config gc.auto)$(git config maintenance.auto)" = 0false ] && python3 -B scripts/a.py --self-test')], 0,
          ["셀이 잡은 줄 1"], before=write(".git", "gitdir: /nowhere\n"))
    scene("f1400-control-per-batch", [NEG, TOP] * 2 + [NEG], 0, ["되돌린 줄 5"], log=["own"] * 7)
    scene("f1400-reuse-named", [NEG, TOP], 0, ["앞 결과를 다시 쓴 줄 2: neg · top"], log=["own"], runs=2)
    scene("f1400-reuse-listing-in-tree", [NEG, TOP], 0, ["앞 결과를 다시 쓴 줄 2"], log=["own"], runs=2, inside=True)
    scene("f1400-fresh-runs-all", [NEG, TOP], 0, lacks=["다시 쓴"], log=["own"] * 3, runs=2, fresh=True)
    scene("f1400-reuse-indirect-change-reruns", [NEG, TOP], 0, lacks=["다시 쓴"], log=["own"] * 3, runs=2, edit=write("scripts/b.py", "# 부르는 파일만 바뀌었다\n", "a"))
    scene("f1400-reuse-other-env-reruns", [NEG, TOP], 0, lacks=["다시 쓴"], log=["own"] * 3, runs=2, env={"LANG": "C"})
    def broken_cache(body):
        def go(repo):
            p = os.path.join(os.path.dirname(repo), "rows.json.cache.json")
            old = json.load(open(p, encoding="utf-8"))
            with open(p, "w", encoding="utf-8") as fh:
                json.dump(body(old), fh)
        return go
    for body in (list, lambda old: {k: [1, 2] for k in old}):
        scene("f1400-broken-cache-reruns", [NEG, TOP], 0, lacks=["다시 쓴"], log=["own"] * 3, runs=2, edit=broken_cache(body))
    with mock.patch.dict(globals()):
        scene("f1400-reuse-other-judge-reruns", [NEG, TOP], 0, lacks=["다시 쓴"], log=["own"] * 3, runs=2, edit=lambda repo: globals().update(ME="고친 판"))
    real, seen = digest, []

    def moving(root, own=()):   # 사본을 다 뜬 뒤, 원본을 다시 재기 전에 원본이 바뀐다
        if seen:
            write("scripts/b.py", "# 뜨는 사이\n", "a")(root)
        seen.append(root)
        return real(root, own)
    with mock.patch.dict(globals(), digest=moving):
        scene("f1400-source-moved-stops", [NEG], 2, ["트리를 뜨는 사이에 바뀌었다"], ["| 더한 줄"], [])
    wrong = scene("f1400-wrong-cell-not-counted", [dict(TOP, cell="neg"), dict(NEG, cell="mid")], 1, ["다른 셀에서 떨어짐", "셀이 잡은 줄 0", "FAIL  top"])
    crash = scene("f1400-crash-not-counted", [dict(NEG, new="    raise SystemError('실패 neg')\n")], 1, ["셀을 내기 전에 죽음"])
    quiet = scene("f1400-still-passes-not-counted", [dict(NEG, old="    return x\n", new="    return x + 0\n", cell="mid")], 1, ["못 잡음"])
    late = dict(NEG, new="    import time\n    time.sleep(30)\n")
    with mock.patch.dict(globals(), TEST_S=3):
        scene("f1400-timeout-not-counted", [late], 1, ["시간을 넘김", "셀이 잡은 줄 0"], lacks=["다시 쓴"], runs=2)
    scene("f1400-row-not-unique", [{"file": "scripts/c.py", "old": "X = 1\n", "new": "", "cell": "x", "test": "python3 scripts/c.py"}], 2, ["old 가 2번 나온다"])

    def outside(repo):
        os.symlink(os.path.join(repo, "scripts/a.py"), os.path.join(repo, "scripts/link.py"))
        os.symlink("a.py", os.path.join(repo, "scripts/peer.py"))
        with open(os.path.join(os.path.dirname(repo), "rows.json"), "w", encoding="utf-8") as fh:
            json.dump([dict(NEG, file=x) for x in (os.path.realpath(os.path.join(repo, "scripts/a.py")), "scripts/link.py", "scripts/peer.py", "../rows.json", "scripts/../scripts/a.py")] + [dict(NEG, cell="neg other"), dict(NEG, cell="[neg]")], fh)

    def linked_cache(repo):
        os.symlink("scripts/c.py", os.path.join(repo, "rows.json.cache.json"))
    scene("f1400-row-outside-refused", [NEG], 2, ["1행 /", "2행 scripts/link.py: 트리 밖", "3행 scripts/peer.py: 트리 밖", "4행 ../rows.json: 트리 밖", "5행 scripts/../scripts/a.py: 트리 밖", "6행: file", "7행: file"], ["| 더한 줄"], [], before=outside)
    scene("f1400-linked-cache-target-kept", [dict(NEG, test="grep -q '^X = 1' scripts/c.py && python3 -B scripts/a.py --self-test")], 0, ["앞 결과를 다시 쓴 줄 1"], runs=2, before=linked_cache, inside=True)
    scene("f1400-many-line-old", [{"file": "scripts/a.py", "old": "        return 0\n    if x > top():\n", "new": "        return 1\n    if x > top():\n", "cell": "neg"}], 0, ["` — return 0 |"])

    # 만든 표를 그것을 읽는 검사기가 받는가 — 셀이 잡지 못한 표는 받지 않아야 한다
    import check_evidence_slots as slots
    runs = "".join(f"@@ -0,0 +{n},2 @@\n" + "".join(f"+{x}\n" for x in r["old"].splitlines()) for n, r in ((6, NEG), (8, TOP)))
    patch = f"diff --git a/scripts/a.py b/scripts/a.py\n--- a/scripts/a.py\n+++ b/scripts/a.py\n{runs}"
    reads = []
    for text in (good, wrong, crash, quiet):
        with tempfile.TemporaryDirectory() as td:
            os.makedirs(os.path.join(td, "code"))
            open(os.path.join(td, "code", "step-1.md"), "w", encoding="utf-8").write("## 되돌리면 실패하는 시험\n\n" + text)
            open(os.path.join(td, "d.patch"), "w", encoding="utf-8").write(patch)
            with contextlib.redirect_stdout(io.StringIO()):
                reads.append(slots.revert_table_check(td, os.path.join(td, "d.patch")))
    done.append(("f1400-table-accepted", [] if reads == [0, 1, 1, 1] else [f"검사기의 답 {reads} ≠ [0, 1, 1, 1]"], good))
    hits = [names_cell(x, "neg") for x in ("FAIL  neg", "FAIL [neg] 설명", "FAIL neg: 설명", "neg — 설명: FAIL", "FAIL neg.other — 설명", "FAIL neg/other", "FAIL neg:other 설명", "FAIL neg]other", "FAIL [neg]other", "FAIL other — neg 도 부른다")] + [names_cell("FAILURE during startup", "URE"), bool(failed_cells("FAILURE during startup"))]
    done.append(("f1400-longer-name-not-counted", [] if hits == [True] * 4 + [False] * 8 else [f"{hits}"], ""))
    bad = [d for d in done if d[1]]
    for name, why, text in done:
        print(f"{'FAIL' if why else 'PASS'}  {name}" + (f" — {'; '.join(why)}\n{text}" if why else ""))
    print(f"self-test {len(done) - len(bad)}/{len(done)} passed")
    return 1 if bad else 0


def main() -> int:
    if sys.argv[1:] == ["--self-test"]:
        return self_test()
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--repo", required=True)
    ap.add_argument("--rows", required=True)
    ap.add_argument("--final")
    ap.add_argument("--fresh", action="store_true")
    a = ap.parse_args()
    try:
        return table(os.path.abspath(a.repo), os.path.abspath(a.rows), a.final, a.fresh)
    except Stop as e:
        print(f"재지 못함: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
