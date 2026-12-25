#!/usr/bin/env python3
"""verdict_watch.py — 판정 줄 감시 실행기 (F-957 · F-1032).

긴 빌드 · 테스트 명령을 자기 프로세스 그룹으로 띄우고 출력은 로그 파일로 보낸다(파이프가 아니다 — 손자가 쥐면
EOF 를 기다리다 멈춘다). 로그에 판정 줄이 나오면 유예를 재고(그 뒤 새 출력이 오면 다시 잰다), 유예가 지나도
안 끝나면 그 그룹만 끝낸다. 판정을 쓴 뒤 끝나지 않는 러너를 종료 코드로 기다리지 않게 한다.
적용 범위: Bash 로 직접 띄우는 실행만이다. MCP 빌드 도구 호출은 이 도구를 거치지 않는다.

  python3 scripts/verdict_watch.py [--grace 30] [--timeout 3600] [--pass RE] [--fail RE]
                                   [--log PATH] [--workdir DIR] [--clone SRC] -- CMD [ARG ...]

  --clone SRC     SRC 를 <workdir>/clone 에 복제하고 그 안에서 돈다. 복제 뒤 원본을 고쳐도 실행 입력(파일)은
                  그대로다. clonefile 판별이 되면 `/bin/cp -c -R`(APFS 복제), 안 되면 `/bin/cp -R`(일반 복사 — `-c` 는
                  macOS cp 의 복제 플래그다 · PATH 앞 다른 cp 는 쓰지 않는다) — 판별을 상태 줄에 clone=apfs|copy 로
                  적는다. 링크된 워크트리(`.git` 이 파일)는 복제본 `.git` 을 독립 저장소로 만든다 — 공용 폴더 사본에서
                  worktrees/ 와 주 워크트리 몫(HEAD · index · 대문자 의사 ref 등)을 지우고 그 워크트리 관리 폴더를 덮는다.
                  복제본 안 git 쓰기(index · HEAD · ref · config)는 원본에 닿지 않는다. 자식 환경에서 저장소 위치를
                  바꾸는 git 변수(`git rev-parse --local-env-vars`)를 지운다
  {derived_data}  CMD 인자 속 이 낱말을 <workdir>/derived-data 로 바꾼다 — 이 실행 고유 · 원본 밖의 빌드 산출 폴더
                  (예: `-derivedDataPath {derived_data}` · `--target-dir {derived_data}`)
  --workdir DIR   없으면 TMPDIR 아래 새 폴더. 주면 비어 있어야 한다(실행마다 고유). 작업 폴더(복제본 · 산출 · 로그)는
                  남긴다 — 지우는 것은 호출자다
  기본 판정 줄(테스트 러너) — 통과: 명령 전체의 끝 줄 `** TEST SUCCEEDED **` · `** TEST EXECUTE SUCCEEDED **` 만
                  (줄 전체가 그 표지일 때만 — 줄 중간 인용은 판정이 아니다). 시험 명령을 잇는 CMD(`a && b`)는 앞 명령의
                  끝 줄에서 통과로 끝나니 따로 감싸거나 --pass 로 마지막 표지를 준다.
                  실패: 그 FAILED 줄 · `Test run with N tests … failed`(시험 실행 하나의 요약 — 하나라도 실패면 전체가 실패).
                  `Test run with … passed` 는 판정이 아니다 — 시험 실행(묶음 · 대상)마다 나와 뒤에 남은 시험이 있을 수
                  있다(그 뒤 무출력이 유예를 넘으면 거짓 통과). F-957 의 멈춤은 모두 실패한 실행이었다.
                  실패 줄이 하나라도 나오면 판정은 fail. 다른 러너는 --pass · --fail 정규식으로 바꾼다(각각 기본을 대체)

종료 — 위에서부터 먼저 걸린 것:
  124     시간 한도(--timeout) 초과. 판정 줄 · 유예와 무관하게 그룹을 끝낸다       status=timeout
  자식 rc  판정 줄 뒤 유예 안에 자식이 끝났다 — 통과 줄 뒤 비0 종료도 비0          status=exited
  0 | 1   유예가 지나 그룹을 끝냈다 — 판정 줄 결과(통과 0 · 실패 1)                status=killed-after-verdict
          강제 종료 rc(143 류)는 판정이 아니다 — child_rc 칸에만 남는다
  자식 rc  판정 줄 없이 끝났다                                                     status=no-verdict
  128+n   감시기가 신호 n(TERM · INT · HUP)을 받았다 — 그룹을 끝내고 나간다      status=interrupted
  2       설정 오류(인자 · 작업 폴더 · 복제 실패 · 명령 실행 불가)                  status=setup-error
그룹 종료 = 그 그룹에 TERM, 2초 안에 리더가 안 끝나면 KILL, 남은 그룹원(손자)에도 KILL.
마지막 줄(stdout) 꼴 고정 — Monitor 가 기다리는 계약:
  verdict-watch status=<…> verdict=<pass|fail|none> rc=<n> child_rc=<n|-> elapsed=<초>s clone=<apfs|copy|-> log=<경로>

Python 3.9 stdlib 전용.
"""
from __future__ import annotations

import argparse
import ctypes
import ctypes.util
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path

SELF = Path(__file__).resolve()
DEFAULT_GRACE = 30.0
DEFAULT_TIMEOUT = 3600.0
DEFAULT_PASS = r"^\s*\*\* TEST(?: EXECUTE)? SUCCEEDED \*\*\s*$"   # 명령 전체의 끝 줄만 · 줄 전체가 그 표지일 때만 — 시험 실행마다 나오는 `Test run with … passed` 는 뒤에 시험이 남을 수 있고, 줄 중간 인용(앞 실행 로그 · 진단)은 판정이 아니다
DEFAULT_FAIL = r"\*\* TEST(?: EXECUTE)? FAILED \*\*|Test run with \d+ tests?\b.*\bfailed\b"
DD_TOKEN = "{derived_data}"
POLL = 0.05
TERM_WAIT = 2.0
STATUS_RE = re.compile(r"^verdict-watch status=(\S+) verdict=(\S+) rc=(\S+) child_rc=(\S+) "
                       r"elapsed=(\S+)s clone=(\S+) log=(.*)$", re.M)
START_RE = re.compile(r"^verdict-watch start: pid=\S+ cwd=(.*) derived_data=(.*) log=(.*)$", re.M)


class Interrupted(Exception):
    def __init__(self, signum: int):
        super().__init__(signum)
        self.signum = signum


def _on_signal(signum, _frame):
    raise Interrupted(signum)


def can_clonefile(src: Path, dst_dir: Path) -> bool:
    """src 와 dst_dir 이 같은 볼륨이고 dst_dir 에서 clonefile(2) 가 되는가 — `cp -c` 의 rc 0 은 복제의 증거가 아니다."""
    try:
        if os.stat(src).st_dev != os.stat(dst_dir).st_dev:
            return False
        clonefile = ctypes.CDLL(ctypes.util.find_library("c"), use_errno=True).clonefile
    except (OSError, AttributeError):
        return False
    probe, twin = dst_dir / ".clone-probe", dst_dir / ".clone-probe-twin"
    try:
        probe.write_bytes(b"probe")
        return clonefile(bytes(probe), bytes(twin), 0) == 0
    finally:
        for p in (probe, twin):
            if p.exists():
                p.unlink()


def copy_argv(clone: str, src: Path, dst: Path) -> list:
    """복제 명령 — `-c`(macOS cp 의 clonefile 복제)는 판별이 된 때만 싣는다. 판별 밖 cp 에 `-c` 를 주지 않는다.
    cp 는 고정 경로다 — PATH 앞 다른 cp(GNU coreutils 등)는 `-c` 가 다른 뜻이거나 없다(F-1055)."""
    return ["/bin/cp", *(["-c"] if clone == "apfs" else []), "-R", str(src), str(dst)]


GIT_LOCAL_ENV = ("GIT_ALTERNATE_OBJECT_DIRECTORIES", "GIT_CONFIG", "GIT_CONFIG_PARAMETERS", "GIT_CONFIG_COUNT",
                 "GIT_OBJECT_DIRECTORY", "GIT_DIR", "GIT_WORK_TREE", "GIT_IMPLICIT_WORK_TREE", "GIT_GRAFT_FILE",
                 "GIT_INDEX_FILE", "GIT_NO_REPLACE_OBJECTS", "GIT_REPLACE_REF_BASE", "GIT_PREFIX", "GIT_SHALLOW_FILE",
                 "GIT_COMMON_DIR")
PER_WORKTREE = ("index", "logs/HEAD", "rebase-merge", "rebase-apply", "sequencer", "refs/bisect", "refs/worktree",
                "refs/rewritten", "config.worktree")   # config.worktree = 주 워크트리 전용 설정(core.worktree 등) — 링크된 워크트리 것은 관리 폴더에서 덮는다


def child_env() -> dict:
    """복제본에서 도는 자식 환경 — 저장소 위치를 바꾸는 git 변수를 지운다(git 이 하위 모듈로 들어갈 때 지우는
    `git rev-parse --local-env-vars` 목록 · git 이 없으면 고정 목록). 남기면 자식 git 이 원본을 본다(F-1052)."""
    try:
        p = subprocess.run(["git", "rev-parse", "--local-env-vars"], capture_output=True, text=True, timeout=10)
        names = set(p.stdout.split()) if p.returncode == 0 else set()
    except (OSError, subprocess.TimeoutExpired):
        names = set()
    names |= set(GIT_LOCAL_ENV)
    return {k: v for k, v in os.environ.items() if k not in names}


def drop_worktree_setting(g: Path) -> None:
    """복제본 `.git` 에서 원본을 가리키는 작업 트리 설정을 지운다 — 없으면 .git 옆이 작업 트리다(검증 ISSUE-016)."""
    for cfg in ("config", "config.worktree"):
        if (g / cfg).is_file():
            subprocess.run(["git", "config", "--file", str(g / cfg), "--unset-all", "core.worktree"], capture_output=True)


def detach_worktree_git(src: Path, dst: Path, clone: str):
    """원본이 링크된 워크트리(`.git` 이 파일)면 복제본 `.git` 을 독립 저장소로 바꾼다 — 공용 폴더(commondir)
    사본에서 worktrees/ 와 주 워크트리 몫(대문자 의사 ref · index · logs/HEAD · 진행 중 rebase 등)을 지우고 그
    워크트리 관리 폴더(gitdir · commondir · locked 제외)를 덮는다. commondir 이 없으니 복제본 안 git 쓰기는 원본에
    닿지 않는다(F-1052). 공용 폴더가 bare 면 core.bare 를 끈다. `.git` 이 폴더인 원본은 그대로 복제돼 있으니 원본을 가리키는
    작업 트리 설정만 지운다(F-1114). 실패 사유를 돌려준다(성공이면 None)."""
    if (dst / ".git").is_dir():
        drop_worktree_setting(dst / ".git")
    if not (dst / ".git").is_file():
        return None
    m = re.match(r"gitdir:\s*(.+)", (src / ".git").read_text(errors="replace").strip())
    if not m:
        return "원본 .git 파일에 gitdir 줄이 없다"
    admin = (src / m.group(1).strip()).resolve()
    cdir = admin / "commondir"
    common = (admin / cdir.read_text().strip()).resolve() if cdir.is_file() else admin
    if not admin.is_dir() or not common.is_dir():
        return f"워크트리 관리 폴더를 못 찾음: {admin}"
    g = dst / ".git"
    g.unlink()
    cp = subprocess.run(copy_argv(clone, common, g), capture_output=True, text=True)
    if cp.returncode != 0:
        return f"공용 폴더 복제 실패(cp rc {cp.returncode}) — {cp.stderr.strip()[:200]}"
    shutil.rmtree(g / "worktrees", ignore_errors=True)
    for p in [*(e for e in g.iterdir() if re.fullmatch(r"[A-Z_]+", e.name)), *(g / r for r in PER_WORKTREE)]:
        if p.is_dir() and not p.is_symlink():
            shutil.rmtree(p)
        elif p.exists() or p.is_symlink():
            p.unlink()
    for e in admin.iterdir():
        if e.name in ("gitdir", "commondir", "locked"):
            continue
        if e.is_dir() and not e.is_symlink():
            shutil.copytree(e, g / e.name, symlinks=True, dirs_exist_ok=True)
        else:
            shutil.copy2(e, g / e.name, follow_symlinks=False)
    bare = subprocess.run(["git", "config", "--file", str(g / "config"), "--bool", "core.bare"],
                          capture_output=True, text=True)
    if bare.stdout.strip() == "true":
        subprocess.run(["git", "config", "--file", str(g / "config"), "core.bare", "false"], check=True)
    drop_worktree_setting(g)
    return None


def kill_group(proc: subprocess.Popen) -> None:
    """자기가 띄운 그룹만 끝낸다 — TERM · 리더 대기 · 남은 그룹원까지 KILL."""
    for sig, wait in ((signal.SIGTERM, TERM_WAIT), (signal.SIGKILL, None)):
        try:
            os.killpg(proc.pid, sig)
        except (ProcessLookupError, PermissionError):   # 그룹이 이미 비었다(좀비만 남으면 macOS 는 EPERM)
            pass
        try:
            proc.wait(wait)
        except subprocess.TimeoutExpired:
            pass


def child_rc(rc: int) -> int:
    return 128 - rc if rc < 0 else rc


def emit(status, verdict, rc, crc, t0, clone, log) -> int:
    print(f"verdict-watch status={status} verdict={verdict or 'none'} rc={rc} "
          f"child_rc={'-' if crc is None else crc} elapsed={time.monotonic() - t0:.1f}s "
          f"clone={clone or '-'} log={log or '-'}", flush=True)
    return rc


def run(ns: argparse.Namespace, cmd: list) -> int:
    t0 = time.monotonic()

    def setup_error(msg: str, log=None) -> int:
        print(f"verdict-watch: {msg}", file=sys.stderr, flush=True)
        return emit("setup-error", None, 2, None, t0, None, log)

    if ns.grace < 0 or ns.timeout <= 0:
        return setup_error("--grace 는 0 이상 · --timeout 은 0 보다 커야 한다")
    try:
        pass_re, fail_re = re.compile(ns.pass_re), re.compile(ns.fail_re)
    except re.error as e:
        return setup_error(f"판정 정규식 오류 — {e}")
    src = Path(ns.clone).resolve() if ns.clone else None
    if src is not None and not src.is_dir():
        return setup_error(f"--clone 은 폴더여야 한다: {src}")
    if ns.workdir:
        workdir = Path(ns.workdir).resolve()
        if src is not None and (workdir == src or src in workdir.parents):   # 만들기 전에 거른다 — 원본을 건드리지 않는다
            return setup_error("작업 폴더가 복제할 폴더 안에 있다 — 밖에 둔다")
        workdir.mkdir(parents=True, exist_ok=True)
        if any(workdir.iterdir()):
            return setup_error(f"작업 폴더가 비어 있지 않다 — 실행마다 새 폴더를 준다: {workdir}")
    else:
        workdir = Path(tempfile.mkdtemp(prefix="verdict-watch-")).resolve()
        if src is not None and src in workdir.parents:
            return setup_error("TMPDIR 이 복제할 폴더 안에 있다 — --workdir 를 밖에 준다")
    cwd, clone = None, None
    if src is not None:
        clone = "apfs" if can_clonefile(src, workdir) else "copy"
        cwd = workdir / "clone"
        cp = subprocess.run(copy_argv(clone, src, cwd), capture_output=True, text=True)
        if cp.returncode != 0:
            return setup_error(f"복제 실패(cp rc {cp.returncode} · clone={clone}) — {cp.stderr.strip()[:200]}")
        why = detach_worktree_git(src, cwd, clone)
        if why:
            return setup_error(f"링크된 워크트리 분리 실패 — {why}")
    dd = None
    if any(DD_TOKEN in a for a in cmd):
        dd = workdir / "derived-data"
        dd.mkdir()
        cmd = [a.replace(DD_TOKEN, str(dd)) for a in cmd]
    log = Path(ns.log).resolve() if ns.log else workdir / "run.log"
    try:
        with open(log, "wb") as out:
            proc = subprocess.Popen(cmd, cwd=cwd, stdin=subprocess.DEVNULL, stdout=out, stderr=subprocess.STDOUT,
                                    start_new_session=True, env=child_env() if src is not None else None)
    except OSError as e:
        return setup_error(f"명령 실행 불가 — {e}", log)
    print(f"verdict-watch start: pid={proc.pid} cwd={cwd or os.getcwd()} derived_data={dd or '-'} log={log}",
          flush=True)
    for s in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
        signal.signal(s, _on_signal)
    verdict, grace_end, buf = None, None, b""
    deadline = t0 + ns.timeout
    status, rc, crc = None, None, None
    reader = open(log, "rb")
    try:
        while True:
            done = proc.poll()          # 리더 종료를 먼저 보고 읽는다 — 리더가 쓴 것은 이 읽기에 다 들어 있다
            chunk = reader.read()
            if chunk or (done is not None and buf):
                buf += chunk
                lines = buf.split(b"\n")
                buf = lines.pop()
                if done is not None and buf:
                    lines.append(buf)
                    buf = b""
                for raw in lines:
                    line = raw.decode("utf-8", "replace").rstrip("\r")
                    v = "fail" if fail_re.search(line) else "pass" if pass_re.search(line) else None
                    if v:
                        verdict = "fail" if "fail" in (verdict, v) else v
                        print(f"verdict-watch verdict: {v} — {line.strip()[:200]}", flush=True)
                if verdict:
                    grace_end = time.monotonic() + ns.grace     # 판정 줄 · 그 뒤 새 출력마다 유예를 다시 잰다
            if done is not None:
                status, crc = ("exited" if verdict else "no-verdict"), child_rc(done)
                rc = crc
                break
            now = time.monotonic()
            if now >= deadline:
                status, rc = "timeout", 124
                kill_group(proc)
                break
            if grace_end is not None and now >= grace_end:
                status, rc = "killed-after-verdict", (0 if verdict == "pass" else 1)
                kill_group(proc)
                break
            time.sleep(POLL)
    except Interrupted as e:
        status, rc = "interrupted", 128 + e.signum
        kill_group(proc)
    finally:
        if status is None:
            kill_group(proc)
        reader.close()
        for s in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
            signal.signal(s, signal.SIG_DFL)
    if crc is None and proc.returncode is not None:
        crc = child_rc(proc.returncode)
    return emit(status, verdict, rc, crc, t0, clone, log)


def main(argv: list) -> int:
    if argv == ["--self-test"]:
        return self_test()
    if "--" not in argv or argv.index("--") == len(argv) - 1:
        print(__doc__, file=sys.stderr)
        return 2
    i = argv.index("--")
    ap = argparse.ArgumentParser(prog="verdict_watch.py")
    ap.add_argument("--grace", type=float, default=DEFAULT_GRACE)
    ap.add_argument("--timeout", type=float, default=DEFAULT_TIMEOUT)
    ap.add_argument("--pass", dest="pass_re", default=DEFAULT_PASS)
    ap.add_argument("--fail", dest="fail_re", default=DEFAULT_FAIL)
    ap.add_argument("--log")
    ap.add_argument("--workdir")
    ap.add_argument("--clone")
    return run(ap.parse_args(argv[:i]), argv[i + 1:])


# ── self-test — 셀은 CLI 를 서브프로세스로 돈다(옵션 배선까지 본다) · 자식 수명은 5초 상한 ──────────────
FAILV = "Test run with 3 tests in 1 suite failed after 0.1 seconds with 1 issue"
PASSV = "** TEST SUCCEEDED **"
SWIFT_PASSV = "Test run with 2 tests in 1 suite passed after 0.1 seconds."


def _child(*lines, gap=0.0, sleep=0.0, code=0, pre="") -> str:
    return (f"import os,sys,time\n{pre}"
            f"for l in {list(lines)!r}:\n    print(l, flush=True); time.sleep({gap})\n"
            f"time.sleep({sleep})\nsys.exit({code})\n")


def _status(text: str) -> dict:
    m = STATUS_RE.search(text)
    keys = ("status", "verdict", "rc", "child_rc", "elapsed", "clone", "log")
    return dict(zip(keys, m.groups())) if m else {}


def _argv(opts, code, extra=()) -> list:
    return [sys.executable, str(SELF), *opts, "--", sys.executable, "-c", code, *extra]


def _env(tmp: Path, base=None) -> dict:
    """감시기의 기본 작업 폴더(mkdtemp)가 셀 임시 폴더 안에 생기게 한다 — 작업 폴더는 남기는 설계라 밖에 두면 쌓인다."""
    return dict(base or os.environ, TMPDIR=str(tmp))


def _watch(tmp, opts, code, extra=(), env=None):
    t = time.monotonic()
    p = subprocess.run(_argv(opts, code, extra), capture_output=True, text=True, timeout=30, env=_env(tmp, env))
    return p.returncode, _status(p.stdout), time.monotonic() - t, p.stdout + p.stderr


def _gone(pid: int, wait: float = 1.5) -> bool:
    end = time.monotonic() + wait
    while time.monotonic() < end:
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return True
        time.sleep(0.05)
    try:
        os.kill(pid, signal.SIGKILL)    # 셀이 남긴 프로세스를 치운다(판정은 FAIL 그대로)
    except ProcessLookupError:
        pass
    return False


def _wait_line(path: Path, needle: str, wait: float = 10.0) -> bool:
    end = time.monotonic() + wait
    while time.monotonic() < end:
        if path.exists() and needle in path.read_text(errors="replace"):
            return True
        time.sleep(0.02)
    return False


def _expect(st: dict, rc: int, want_rc: int, status: str, verdict: str):
    got = (rc, st.get("rc"), st.get("status"), st.get("verdict"))
    ok = got == (want_rc, str(want_rc), status, verdict)
    return ok, f"rc · 상태 줄 = {got} (기대 {(want_rc, str(want_rc), status, verdict)})"


def c_kill_after_grace(tmp):
    rc, st, el, _ = _watch(tmp, ["--grace", "0.3"], _child("compiling", FAILV, sleep=5))
    ok, why = _expect(st, rc, 1, "killed-after-verdict", "fail")
    return ok and el < 4.5, f"{why} · {el:.1f}s"


def c_kill_after_pass_verdict(tmp):
    rc, st, el, _ = _watch(tmp, ["--grace", "0.3"], _child(PASSV, sleep=5, code=3))
    ok, why = _expect(st, rc, 0, "killed-after-verdict", "pass")
    return ok and st.get("child_rc") != "3", f"{why} · child_rc {st.get('child_rc')}"


def c_kills_process_group(tmp):
    pidf = tmp / "grandchild.pid"
    grand = "import signal, time; signal.signal(signal.SIGTERM, signal.SIG_IGN); time.sleep(5)"   # TERM 을 무시하는 손자
    pre = (f"import subprocess\ng = subprocess.Popen([sys.executable, '-c', {grand!r}])\ntime.sleep(0.2)\n"
           f"open({str(pidf)!r}, 'w').write(str(g.pid))\n")
    rc, st, _, _ = _watch(tmp, ["--grace", "0.3"], _child(FAILV, sleep=5, pre=pre))
    if not pidf.exists():
        return False, "손자 pid 파일 없음"
    gone = _gone(int(pidf.read_text()))
    return rc == 1 and gone, f"rc {rc} · 손자 종료 {gone}"


def c_grace_option_applied(tmp):
    rc1, st1, el1, _ = _watch(tmp, ["--grace", "0.3"], _child(PASSV, sleep=5))
    rc2, st2, _, _ = _watch(tmp, ["--grace", "3"], _child(PASSV, sleep=0.5, code=4))
    a, why1 = _expect(st1, rc1, 0, "killed-after-verdict", "pass")
    b, why2 = _expect(st2, rc2, 4, "exited", "pass")
    return a and b and el1 < 4.5, f"유예 0.3 {why1} {el1:.1f}s · 유예 3 {why2}"


def c_grace_restarts_on_output(tmp):
    rc, st, _, _ = _watch(tmp, ["--grace", "0.8"], _child(PASSV, *(["working"] * 15), gap=0.1, code=6))
    return _expect(st, rc, 6, "exited", "pass")


def c_fail_after_success_line(tmp):
    rc, st, _, _ = _watch(tmp, ["--grace", "3"], _child(PASSV, sleep=0.3, code=1))
    return _expect(st, rc, 1, "exited", "pass")


def c_any_fail_line_wins(tmp):
    rc1, st1, _, _ = _watch(tmp, ["--grace", "0.3"], _child(SWIFT_PASSV, "** TEST FAILED **", sleep=5))
    rc2, st2, _, _ = _watch(tmp, ["--grace", "0.3"], _child(FAILV, PASSV, sleep=5))
    a, why1 = _expect(st1, rc1, 1, "killed-after-verdict", "fail")
    b, why2 = _expect(st2, rc2, 1, "killed-after-verdict", "fail")
    return a and b, f"통과→실패 {why1} · 실패→통과 {why2}"


def c_run_pass_line_not_final(tmp):
    # 시험 실행 하나의 통과 요약 뒤 남은 시험이 유예보다 오래 조용하다 — 거짓 통과(rc 0) 대신 자식 exit 를 기다린다
    rc, st, _, _ = _watch(tmp, ["--grace", "0.3"], _child(SWIFT_PASSV, sleep=1.2, code=7))
    return _expect(st, rc, 7, "no-verdict", "none")


def c_pass_line_anchored(tmp):
    # 줄 중간에 통과 표지를 인용한 진단 줄 — 판정이 아니다(줄 전체가 표지일 때만) · 자식 exit 를 기다린다
    rc, st, _, _ = _watch(tmp, ["--grace", "0.3"], _child("note: previous run printed ** TEST SUCCEEDED ** earlier", "quoted: ** TEST SUCCEEDED **", "** TEST SUCCEEDED ** (previous run)", sleep=1.2, code=7))
    return _expect(st, rc, 7, "no-verdict", "none")


def c_copy_argv(tmp):
    got = (copy_argv("apfs", Path("/s"), Path("/d")), copy_argv("copy", Path("/s"), Path("/d")))
    want = (["/bin/cp", "-c", "-R", "/s", "/d"], ["/bin/cp", "-R", "/s", "/d"])
    return got == want, f"apfs · copy 복제 명령 {got} (기대 {want})"


def c_no_verdict_passthrough(tmp):
    rc1, st1, _, _ = _watch(tmp, ["--grace", "0.2"], _child("compiling", sleep=0.6, code=5))
    rc2, st2, _, _ = _watch(tmp, ["--grace", "0.2"], _child("done"))
    rc3, st3, _, _ = _watch(tmp, ["--grace", "0.2"], _child("dying", pre="import signal\n", sleep=0.1)
                            .replace("sys.exit(0)", "os.kill(os.getpid(), signal.SIGTERM)"))
    a, why1 = _expect(st1, rc1, 5, "no-verdict", "none")
    b, why2 = _expect(st2, rc2, 0, "no-verdict", "none")
    c, why3 = _expect(st3, rc3, 128 + signal.SIGTERM, "no-verdict", "none")   # 신호로 죽은 자식 = 128+n
    return a and b and c, f"{why1} · {why2} · 신호 종료 {why3}"


def c_timeout_124(tmp):
    rc1, st1, el1, _ = _watch(tmp, ["--timeout", "0.5", "--grace", "0.2"], _child("waiting", sleep=5))
    rc2, st2, _, _ = _watch(tmp, ["--timeout", "0.5", "--grace", "10"], _child(PASSV, sleep=5))
    a, why1 = _expect(st1, rc1, 124, "timeout", "none")
    b, why2 = _expect(st2, rc2, 124, "timeout", "pass")
    return a and b and el1 < 4.5, f"{why1} {el1:.1f}s · 판정 뒤 {why2}"


def c_interrupt_kills_group(tmp):
    pidf, log = tmp / "int.pid", tmp / "int.log"
    pre = f"open({str(pidf)!r}, 'w').write(str(os.getpid()))\n"
    p = subprocess.Popen(_argv(["--log", str(log)], _child("ready", sleep=5, pre=pre)), env=_env(tmp),
                         stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    try:
        if not _wait_line(log, "ready"):
            return False, "자식 준비 줄 없음"
        p.send_signal(signal.SIGTERM)
        out, _ = p.communicate(timeout=10)
    finally:
        if p.poll() is None:
            p.kill()
    gone = _gone(int(pidf.read_text()))
    ok, why = _expect(_status(out), p.returncode, 128 + signal.SIGTERM, "interrupted", "none")
    return ok and gone, f"{why} · 자식 종료 {gone}"


def c_setup_errors(tmp):
    src = _src(tmp, "src-guard")
    full = tmp / "full"
    full.mkdir()
    (full / "x").write_text("x")
    cases = {"비지 않은 작업 폴더": ["--workdir", str(full)],
             "원본 안 작업 폴더": ["--clone", str(src), "--workdir", str(src / "wd")],
             "잘못된 정규식": ["--fail", "("],
             "시간 한도 0": ["--timeout", "0"],
             "음수 유예": ["--grace", "-1"]}
    bad = []
    for name, opts in cases.items():
        rc, st, _, _ = _watch(tmp, opts, "print('never')")
        if (rc, st.get("status")) != (2, "setup-error"):
            bad.append(f"{name}: rc {rc} · {st.get('status')}")
    p = subprocess.run([sys.executable, str(SELF), "--grace", "1"], capture_output=True, text=True, timeout=30)
    if p.returncode != 2:
        bad.append(f"명령 없음: rc {p.returncode}")
    if sorted(os.listdir(src)) != ["data.txt"]:
        bad.append(f"거부한 실행이 원본에 남김: {sorted(os.listdir(src))}")
    return not bad, f"설정 오류가 rc 2 · setup-error 가 아닌 경우 {bad}"


def _src(tmp: Path, name: str) -> Path:
    src = tmp / name
    src.mkdir()
    (src / "data.txt").write_text("original")
    return src


def c_clone_cwd(tmp, clone_ok):
    if not clone_ok:
        return None, "clonefile 불가(다른 볼륨 · 미지원 파일시스템) — 복제 셀 판정 불가"
    src, wd = _src(tmp, "src-cwd"), tmp / "wd-cwd"
    code = "import os\nprint('cwd=' + os.getcwd())\nprint('ls=' + ','.join(sorted(os.listdir('.'))))\n"
    rc, st, _, _ = _watch(tmp, ["--clone", str(src), "--workdir", str(wd)], code)
    text = Path(st.get("log", "/nonexistent")).read_text() if st.get("log") else ""
    want = f"cwd={os.path.realpath(wd / 'clone')}"
    left = sorted(os.listdir(wd)) if wd.is_dir() else []
    ok = rc == 0 and want in text and "ls=data.txt" in text and st.get("clone") == "apfs" and left == ["clone", "run.log"]
    return ok, f"rc {rc} · clone={st.get('clone')} · 작업 폴더 {left} · 로그 {text.strip().splitlines()} (기대 {want})"


def c_clone_isolated(tmp, clone_ok):
    if not clone_ok:
        return None, "clonefile 불가 — 복제 셀 판정 불가"
    src, wd, go, log = _src(tmp, "src-iso"), tmp / "wd-iso", tmp / "go", tmp / "iso.log"
    code = (f"import os,time\nprint('ready', flush=True)\nt = time.time()\n"
            f"while not os.path.exists({str(go)!r}) and time.time() - t < 5:\n    time.sleep(0.02)\n"
            f"print('content=' + open('data.txt').read(), flush=True)\n")
    p = subprocess.Popen(_argv(["--clone", str(src), "--workdir", str(wd), "--log", str(log)], code), env=_env(tmp),
                         stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    try:
        if not _wait_line(log, "ready"):
            return False, "자식 준비 줄 없음"
        (src / "data.txt").write_text("changed")       # 복제 뒤 · 실행 중에 원본을 고친다
        go.touch()
        p.communicate(timeout=15)
    finally:
        if p.poll() is None:
            p.kill()
    twin = wd / "clone" / "data.txt"
    seen = "content=original" in log.read_text()
    same_bytes = twin.read_bytes() == b"original"
    control = (src / "data.txt").read_text() == "changed"
    split = os.stat(twin).st_ino != os.stat(src / "data.txt").st_ino
    ok = p.returncode == 0 and seen and same_bytes and control and split
    return ok, f"rc {p.returncode} · 실행이 본 값 원본 {seen} · 복제본 바이트 원본 {same_bytes} · 원본 바뀜 {control} · inode 분리 {split}"


def c_derived_data_arg(tmp, clone_ok):
    if not clone_ok:
        return None, "clonefile 불가 — 복제 셀 판정 불가"
    src = _src(tmp, "src-dd")
    runs = []
    for _ in range(2):                  # --workdir 없이 — 기본 작업 폴더(실행마다 새 폴더)의 고유성을 본다
        rc, st, _, out = _watch(tmp, ["--clone", str(src)], "import sys\nprint('dd=' + sys.argv[1])\n",
                                extra=["{derived_data}"])
        m = START_RE.search(out)
        if rc != 0 or not m:
            return False, f"rc {rc} · 시작 줄 {bool(m)}"
        clone, dd = Path(m.group(1)), Path(m.group(2))
        seen = f"dd={dd}" in Path(st["log"]).read_text()
        runs.append((clone, dd, seen))
    checks = [seen and dd.is_dir() and dd.parent == clone.parent and clone not in dd.parents
              and src not in dd.parents and dd != src for clone, dd, seen in runs]
    unique = runs[0][1] != runs[1][1]
    return all(checks) and unique, f"실행별 {checks} · 두 실행 경로 다름 {unique}"


def c_clone_uses_bin_cp(tmp, clone_ok):
    # PATH 앞 가짜 cp(-c 를 모르는 cp 대역)가 있어도 /bin/cp -c 로 복제한다 — 가짜는 불리지 않는다(F-1055)
    if not clone_ok:
        return None, "clonefile 불가 — 복제 셀 판정 불가"
    shim, spy = tmp / "shim", tmp / "cp.args"
    shim.mkdir()
    (shim / "cp").write_text(f'#!/bin/sh\nprintf "%s\\n" "$@" > "{spy}"\nexit 64\n')
    (shim / "cp").chmod(0o755)
    env = dict(os.environ, PATH=f"{shim}{os.pathsep}{os.environ.get('PATH', '')}")
    rc, st, _, _ = _watch(tmp, ["--clone", str(_src(tmp, "src-spy")), "--workdir", str(tmp / "wd-spy")],
                          "print(open('data.txt').read())", env=env)
    copied = (tmp / "wd-spy" / "clone" / "data.txt").is_file()
    return (rc == 0 and not spy.exists() and st.get("clone") == "apfs" and copied,
            f"rc {rc} · 가짜 cp 불림 {spy.exists()} · clone={st.get('clone')} · 복제본 {copied}")


# ── git 셀(F-1052) — 링크된 워크트리 복제본이 원본 git 관리 폴더에 쓰지 않는다 · 사용자 설정 · 훅은 끈다 ──────
def _git_env(tmp: Path) -> dict:
    e = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    e.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1", GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t",
             GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@t", TMPDIR=str(tmp))
    return e


def _git(cwd, *args, env):
    p = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, timeout=30, env=env)
    if p.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)} rc {p.returncode} — {p.stderr.strip()[:200]}")
    return p.stdout.strip()


def _repo(tmp: Path, name: str, env, bare=False):
    """주 저장소(커밋 c1 · c2)와 c1 에서 가지 side 로 연 링크된 워크트리(s.txt 를 스테이징) — (주, 워크트리, 관리 폴더)."""
    main = tmp / name
    main.mkdir()
    _git(main, "init", "-q", "-b", "main", env=env)
    for i in (1, 2):
        (main / "a.txt").write_text(f"a{i}\n")
        _git(main, "add", "a.txt", env=env)
        _git(main, "commit", "-qm", f"c{i}", env=env)
    if bare:
        hub = tmp / f"{name}.git"
        _git(tmp, "clone", "-q", "--bare", str(main), str(hub), env=env)
        main = hub
    wt = tmp / f"{name}-wt"
    _git(main, "worktree", "add", "-q", "-b", "side", str(wt), "main~1", env=env)
    (wt / "s.txt").write_text("s\n")
    _git(wt, "add", "s.txt", env=env)
    return main, wt, Path(_git(wt, "rev-parse", "--absolute-git-dir", env=env))


def _sig(path: Path):
    return (os.stat(path).st_mtime_ns, path.read_bytes()) if path.exists() else None


GIT_PROBE = ("import subprocess,sys\n"
             "for a in sys.argv[1:]:\n"
             "    p = subprocess.run(a.split('|'), capture_output=True, text=True)\n"
             "    print(f'{a} rc={p.returncode} out=' + p.stdout.strip().replace(chr(10), ' ; '), flush=True)\n"
             "    if p.returncode: sys.exit(p.returncode)\n")


def _probe(tmp, src, wd, cmds, env):
    rc, st, _, out = _watch(tmp, ["--clone", str(src), "--workdir", str(wd)], GIT_PROBE, extra=cmds, env=env)
    log = Path(st["log"]).read_text() if st.get("log") else out
    return rc, log


def _no_git():
    return None if shutil.which("git") else (None, "git 없음 — 판정 불가")


def c_linked_index_untouched(tmp):
    if _no_git():
        return _no_git()
    env = _git_env(tmp)
    _, wt, admin = _repo(tmp, "r", env)
    before = _sig(admin / "index")
    time.sleep(0.05)
    rc, log = _probe(tmp, wt, tmp / "wd", ["git|status|--porcelain"], env)
    after = _sig(admin / "index")
    return rc == 0 and before == after, f"rc {rc} · 원본 관리 폴더 index 불변 {before == after} · {log.strip()[-200:]}"


def c_clone_writes_original_untouched(tmp):
    if _no_git():
        return _no_git()
    env = _git_env(tmp)
    main, wt, admin = _repo(tmp, "r", env)
    keep = {p: _sig(p) for p in (admin / "index", admin / "HEAD", main / ".git" / "packed-refs")}
    side, head_main = _git(main, "rev-parse", "side", env=env), _git(main, "rev-parse", "main", env=env)
    time.sleep(0.05)
    rc, log = _probe(tmp, wt, tmp / "wd", ["git|commit|-qm|in-clone", "git|branch|clone-br",
                                           "git|update-ref|refs/heads/main|HEAD", "git|checkout|-q|--detach"], env)
    same = {str(p.relative_to(tmp)): _sig(p) == v for p, v in keep.items()}
    refs = (_git(main, "rev-parse", "side", env=env) == side and _git(main, "rev-parse", "main", env=env) == head_main
            and not _git(main, "branch", "--list", "clone-br", env=env))
    return rc == 0 and all(same.values()) and refs, f"rc {rc} · 파일 불변 {same} · 원본 ref 불변 {refs} · {log.strip()[-160:]}"


def c_clone_standalone(tmp):
    if _no_git():
        return _no_git()
    env = _git_env(tmp)
    _, wt, _ = _repo(tmp, "r", env)
    rc, _ = _probe(tmp, wt, tmp / "wd", ["git|status|--porcelain"], env)
    g = tmp / "wd" / "clone" / ".git"
    got = (g.is_dir(), (g / "commondir").exists(), (g / "worktrees").exists(), (g / "gitdir").exists())
    return rc == 0 and got == (True, False, False, False), f"rc {rc} · (.git 폴더 · commondir · worktrees · gitdir) {got}"


def c_plain_repo_untouched(tmp):
    if _no_git():
        return _no_git()
    env = _git_env(tmp)
    main, _, _ = _repo(tmp, "r", env)
    before = _sig(main / ".git" / "index")
    time.sleep(0.05)
    rc, log = _probe(tmp, main, tmp / "wd", ["git|status|--porcelain", "git|add|-A"], env)
    same = _sig(main / ".git" / "index") == before
    return rc == 0 and same, f"rc {rc} · 일반 저장소 index 불변 {same} · {log.strip()[-160:]}"


def c_clone_git_status_works(tmp):
    if _no_git():
        return _no_git()
    env = _git_env(tmp)
    _, wt, _ = _repo(tmp, "r", env)
    rc, log = _probe(tmp, wt, tmp / "wd", ["git|status|--porcelain"], env)
    return rc == 0 and "out=A  s.txt" in log, f"rc {rc} · {log.strip()[-200:]}"


def c_clone_inherits_worktree(tmp):
    if _no_git():
        return _no_git()
    env = _git_env(tmp)
    main, wt, _ = _repo(tmp, "r", env)
    want = {"head": _git(wt, "rev-parse", "HEAD", env=env), "ref": _git(wt, "symbolic-ref", "HEAD", env=env),
            "staged": _git(wt, "diff", "--cached", "--name-only", env=env),
            "reflog": _git(wt, "reflog", "--format=%H %gs", "HEAD", env=env).replace("\n", " ; ")}
    cmds = ["git|rev-parse|HEAD", "git|symbolic-ref|HEAD", "git|diff|--cached|--name-only",
            "git|reflog|--format=%H %gs|HEAD"]
    rc, log = _probe(tmp, wt, tmp / "wd", cmds, env)
    got = {k: f"{c} rc=0 out={want[k]}" in log for k, c in zip(want, cmds)}
    differs = want["head"] != _git(main, "rev-parse", "HEAD", env=env)
    return rc == 0 and all(got.values()) and differs and want["reflog"], f"rc {rc} · 같음 {got} · 공용 HEAD 와 다름 {differs}"


def c_git_env_scrubbed(tmp):
    if _no_git():
        return _no_git()
    env = _git_env(tmp)
    main, wt, admin = _repo(tmp, "r", env)
    before = _sig(admin / "index")
    bad = dict(env, GIT_DIR=str(admin), GIT_COMMON_DIR=str(main / ".git"), GIT_INDEX_FILE=str(admin / "index"),
               GIT_WORK_TREE=str(wt))
    time.sleep(0.05)
    rc, log = _probe(tmp, wt, tmp / "wd", ["git|rev-parse|--absolute-git-dir", "git|add|-A"], bad)
    want = f"rc=0 out={os.path.realpath(tmp / 'wd' / 'clone' / '.git')}"
    same = _sig(admin / "index") == before
    return rc == 0 and want in log and same, f"rc {rc} · 자식 git 이 복제본을 봄 {want in log} · 원본 index 불변 {same}"


def c_clone_drops_main_state(tmp):
    # 주 워크트리가 merge 중이어도(MERGE_HEAD) 복제본은 그 워크트리 상태만 받는다
    if _no_git():
        return _no_git()
    env = _git_env(tmp)
    main, wt, _ = _repo(tmp, "r", env)
    (main / ".git" / "MERGE_HEAD").write_text(_git(main, "rev-parse", "HEAD", env=env) + "\n")
    rc, _ = _probe(tmp, wt, tmp / "wd", ["git|status|--porcelain"], env)
    g = tmp / "wd" / "clone" / ".git"
    return rc == 0 and not (g / "MERGE_HEAD").exists(), f"rc {rc} · 복제본 MERGE_HEAD {(g / 'MERGE_HEAD').exists()}"


def c_clone_drops_main_worktree_config(tmp):
    # 주 워크트리 전용 설정(공용 폴더 config.worktree)의 core.worktree 가 복제본에 남으면 복제본 git 이 원본 파일을 읽고 쓴다
    if _no_git():
        return _no_git()
    env = _git_env(tmp)
    main, wt, _ = _repo(tmp, "r", env)
    _git(main, "config", "extensions.worktreeConfig", "true", env=env)
    _git(main, "config", "--worktree", "core.worktree", str(main), env=env)
    rc, log = _probe(tmp, wt, tmp / "wd", ["git|rev-parse|--show-toplevel"], env)
    g = tmp / "wd" / "clone" / ".git"
    top = f"out={(tmp / 'wd' / 'clone').resolve()}"
    return rc == 0 and not (g / "config.worktree").exists() and top in log, \
        f"rc {rc} · 복제본 config.worktree {(g / 'config.worktree').exists()} · {log.strip()[-200:]}"


def c_clone_drops_linked_worktree_config(tmp):
    # 링크된 워크트리 자신의 config.worktree(관리 폴더)에 원본을 가리키는 core.worktree 가 있어도 복제본 git 은 복제 폴더에서 돈다(검증 ISSUE-016)
    if _no_git():
        return _no_git()
    env = _git_env(tmp)
    main, wt, _ = _repo(tmp, "r", env)
    _git(main, "config", "extensions.worktreeConfig", "true", env=env)
    _git(wt, "config", "--worktree", "core.worktree", str(wt), env=env)
    rc, log = _probe(tmp, wt, tmp / "wd", ["git|rev-parse|--show-toplevel"], env)
    top = f"out={(tmp / 'wd' / 'clone').resolve()}"
    return rc == 0 and top in log, f"rc {rc} · {log.strip()[-200:]}"


def c_clone_drops_plain_repo_worktree(tmp):
    # 원본 .git 이 폴더이고 config 에 절대 core.worktree 가 있어도 복제본 최상위는 복제 폴더다(F-1114)
    if _no_git():
        return _no_git()
    env = _git_env(tmp)
    main, _, _ = _repo(tmp, "r", env)
    _git(main, "config", "core.worktree", str(main), env=env)
    rc, log = _probe(tmp, main, tmp / "wd", ["git|rev-parse|--show-toplevel"], env)
    top = f"out={(tmp / 'wd' / 'clone').resolve()}"
    return rc == 0 and top in log, f"rc {rc} · {log.strip()[-200:]}"


def c_bare_common_status_works(tmp):
    # 공용 폴더가 bare 저장소인 워크트리 — 복제본이 작업 트리로 돈다
    if _no_git():
        return _no_git()
    env = _git_env(tmp)
    _, wt, _ = _repo(tmp, "r", env, bare=True)
    rc, log = _probe(tmp, wt, tmp / "wd", ["git|status|--porcelain"], env)
    return rc == 0 and "out=A  s.txt" in log, f"rc {rc} · {log.strip()[-200:]}"


def c_clone_probe_negative(tmp):
    other = Path("/dev")                # 다른 볼륨(devfs) — 같은 볼륨이 아니면 복제가 아니다
    neg = can_clonefile(tmp, other) if other.exists() and os.stat(other).st_dev != os.stat(tmp).st_dev else None
    return (None, "다른 볼륨을 못 찾음 — 판정 불가") if neg is None else (neg is False, f"다른 볼륨 판별 {neg} (기대 False)")


def c_build_doc_contract(tmp):
    doc = SELF.parent.parent / "modules" / "build.md"
    if not doc.exists():
        return False, "modules/build.md 없음"
    text = doc.read_text()
    m = re.search(r"^## 긴 실행 — 백그라운드 · 판정 줄 감시\n(.*?)(?=^## |\Z)", text, re.M | re.S)
    if not m:
        return False, "절 머리 없음"
    sec = m.group(1)
    need = (f"기본 {DEFAULT_GRACE:g}초", f"기본 {DEFAULT_TIMEOUT:g}초", "Bash", "MCP", "run_in_background", "Monitor",
            "killed-after-verdict", "verdict_watch.py", "{derived_data}", "cp -c")
    miss = [n for n in need if n not in sec]
    pointers = text.count("`## 긴 실행")      # 빌드 절차 · 테스트 게이트에서 이 절로 가는 줄
    return not miss and pointers >= 2, f"절에 빠진 낱말 {miss} · 절 밖 가리킴 {pointers}(기대 2 이상)"


CLONE_CELLS = (("f1032-clone-cwd", c_clone_cwd), ("f1032-clone-isolated", c_clone_isolated),
               ("f1032-derived-data-arg", c_derived_data_arg), ("f1055-clone-uses-bin-cp", c_clone_uses_bin_cp))


def c_no_clone_unrun(tmp):
    got = {name: fn(tmp, False)[0] for name, fn in CLONE_CELLS}
    return all(v is None for v in got.values()), f"판별 거짓일 때 셀 결과 {got} (기대 전부 UNRUN)"


CELLS = (("f957-kill-after-grace", c_kill_after_grace),
         ("f957-kill-after-pass-verdict", c_kill_after_pass_verdict),
         ("f957-kills-process-group", c_kills_process_group),
         ("f957-grace-option-applied", c_grace_option_applied),
         ("f957-grace-restarts-on-output", c_grace_restarts_on_output),
         ("f957-fail-after-success-line", c_fail_after_success_line),
         ("f957-any-fail-line-wins", c_any_fail_line_wins),
         ("f957-run-pass-line-not-final", c_run_pass_line_not_final),
         ("f957-pass-line-anchored", c_pass_line_anchored),
         ("f957-no-verdict-passthrough", c_no_verdict_passthrough),
         ("f957-timeout-124", c_timeout_124),
         ("f957-interrupt-kills-group", c_interrupt_kills_group),
         ("f957-setup-errors", c_setup_errors),
         ("f1032-no-clone-unrun", c_no_clone_unrun),
         ("f1032-clone-probe-negative", c_clone_probe_negative),
         ("f1032-copy-argv", c_copy_argv),
         ("f1032-build-doc-contract", c_build_doc_contract),
         ("f1052-linked-worktree-index-untouched", c_linked_index_untouched),
         ("f1052-clone-writes-original-untouched", c_clone_writes_original_untouched),
         ("f1052-clone-standalone-no-commondir", c_clone_standalone),
         ("f1052-plain-repo-index-untouched", c_plain_repo_untouched),
         ("f1052-clone-git-status-works", c_clone_git_status_works),
         ("f1052-clone-inherits-worktree-head-index-reflog", c_clone_inherits_worktree),
         ("f1052-git-env-scrubbed", c_git_env_scrubbed),
         ("f1052-clone-drops-main-worktree-state", c_clone_drops_main_state),
         ("gr2-01-clone-drops-main-worktree-config", c_clone_drops_main_worktree_config),
         ("v-016-clone-drops-linked-worktree-config", c_clone_drops_linked_worktree_config),
         ("f1114-clone-drops-plain-repo-worktree", c_clone_drops_plain_repo_worktree),
         ("f1052-bare-common-status-works", c_bare_common_status_works))


def self_test() -> int:
    results = []
    with tempfile.TemporaryDirectory(prefix="verdict-watch-st-") as d:
        tmp = Path(d).resolve()
        clone_ok = can_clonefile(tmp, tmp)
        cells = list(CELLS) + [(n, (lambda f: lambda t: f(t, clone_ok))(f)) for n, f in CLONE_CELLS]
        for name, fn in cells:
            cell_tmp = tmp / name
            cell_tmp.mkdir()
            try:
                ok, why = fn(cell_tmp)
            except Exception as e:  # noqa: BLE001 — 셀 안의 예상 밖 예외는 그 셀의 FAIL 로 센다(다른 셀은 계속 돈다)
                ok, why = False, f"{type(e).__name__}: {e}"
            mark = "UNRUN" if ok is None else "PASS" if ok else "FAIL"
            results.append(mark)
            print(f"  {mark} {name}" + ("" if mark == "PASS" else f" — {why}"), flush=True)
    passed, unrun = results.count("PASS"), results.count("UNRUN")
    print(f"self-test {passed}/{len(results)} 통과" + (f" · UNRUN {unrun}" if unrun else ""))
    return 1 if "FAIL" in results else 2 if unrun else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
