#!/usr/bin/env python3
"""verdict_watch.py — 판정 줄 감시 실행기 (F-957 · F-1032).

긴 빌드 · 테스트 명령을 자기 프로세스 그룹으로 띄우고 출력은 로그 파일로 보낸다(파이프가 아니다 — 손자가 쥐면
EOF 를 기다리다 멈춘다). 로그에 판정 줄이 나오면 유예를 재고(그 뒤 새 출력이 오면 다시 잰다), 유예가 지나도
안 끝나면 그 그룹만 끝낸다. 판정을 쓴 뒤 끝나지 않는 러너를 종료 코드로 기다리지 않게 한다.
적용 범위: Bash 로 직접 띄우는 실행만이다. MCP 빌드 도구 호출은 이 도구를 거치지 않는다.

  python3 scripts/verdict_watch.py [--grace 30] [--timeout 3600] [--pass RE] [--fail RE]
                                   [--log PATH] [--workdir DIR] [--clone SRC] -- CMD [ARG ...]

  --clone SRC     SRC 를 <workdir>/clone 에 복제하고 그 안에서 돈다. 복제 뒤 원본을 고쳐도 실행 입력(파일)은
                  그대로다. clonefile 판별이 되면 `cp -c -R`(APFS 복제), 안 되면 `cp -R`(일반 복사 — `-c` 는 macOS cp
                  의 복제 플래그다) — 판별을 상태 줄에 clone=apfs|copy 로 적는다. 링크된 워크트리(`.git` 이 파일)는
                  복제본도 원본 저장소 메타데이터를 가리킨다 — 실행 중 커밋하면 복제본 안 git 값(HEAD 등)도 바뀌고,
                  복제본 안 git 명령(`git status` 등)은 원본 워크트리 index 에 쓴다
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
    """복제 명령 — `-c`(macOS cp 의 clonefile 복제)는 판별이 된 때만 싣는다. 판별 밖 cp 에 `-c` 를 주지 않는다."""
    return ["cp", *(["-c"] if clone == "apfs" else []), "-R", str(src), str(dst)]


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
    dd = None
    if any(DD_TOKEN in a for a in cmd):
        dd = workdir / "derived-data"
        dd.mkdir()
        cmd = [a.replace(DD_TOKEN, str(dd)) for a in cmd]
    log = Path(ns.log).resolve() if ns.log else workdir / "run.log"
    try:
        with open(log, "wb") as out:
            proc = subprocess.Popen(cmd, cwd=cwd, stdin=subprocess.DEVNULL, stdout=out,
                                    stderr=subprocess.STDOUT, start_new_session=True)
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
    want = (["cp", "-c", "-R", "/s", "/d"], ["cp", "-R", "/s", "/d"])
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


def c_clone_uses_cp_c(tmp, clone_ok):
    if not clone_ok:
        return None, "clonefile 불가 — 복제 셀 판정 불가"
    shim, spy = tmp / "shim", tmp / "cp.args"
    shim.mkdir()
    real_cp = shutil.which("cp")
    (shim / "cp").write_text(f'#!/bin/sh\nprintf "%s\\n" "$@" > "{spy}"\nexec "{real_cp}" "$@"\n')
    (shim / "cp").chmod(0o755)
    env = dict(os.environ, PATH=f"{shim}{os.pathsep}{os.environ.get('PATH', '')}")
    rc, _, _, _ = _watch(tmp, ["--clone", str(_src(tmp, "src-spy")), "--workdir", str(tmp / "wd-spy")],
                         "print('ok')", env=env)
    args = spy.read_text().split("\n") if spy.exists() else []
    return rc == 0 and "-c" in args, f"rc {rc} · cp 인자 {args[:3]}"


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
               ("f1032-derived-data-arg", c_derived_data_arg), ("f1032-clone-uses-cp-c", c_clone_uses_cp_c))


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
         ("f1032-build-doc-contract", c_build_doc_contract))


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
