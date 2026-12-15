#!/usr/bin/env python3
# lint:no-root-anchor — 러너 경로와 작업 폴더를 인수로 받는다(플러그인 루트를 해석하지 않는다)
"""run_runners.py — health-check 회귀 러너(run.sh)를 묶음 병렬로 돌리고 결과를 **입력 순서대로** 파일에 남긴다.

왜: health-check 1,058초 중 94.7% 가 러너 106개를 한 줄로 도는 "회귀 오라클" 한 행이었다(2026-11-05 계측). 러너들은
자기 임시 공간에서만 쓰도록 이미 격리돼 있다(실측: 공유 HOME · 고정 임시 경로 · 대상 저장소 git 쓰기 0 — 프로세스 정리는 run 태그로만).
그래서 실행만 병렬로 하고, 판정 · 보고는 호출자(health-check `chk_runners`)가 지금처럼 순서대로 한다 — 표 형식은 그대로다.

계약
  --jobs N        동시 실행 수(1 이면 직렬 · 옛 동작과 같다). 기본 4
  --cwd DIR       러너를 돌릴 작업 폴더(health-check 는 플러그인 루트)
  --out-dir DIR   러너마다 `<i>.rc` · `<i>.out` · `<i>.meta`(i = 입력 순서 0부터)를 쓴다. 러너가 아무것도 못 남기면 rc 2 + `UNRUN:` 표지
                  meta 한 줄 = `load_start=<1분 부하> load_end=<1분 부하> solo=0|1 retried=0|1 first_rc=<첫 시도 rc>`(못 재면 '?')
  -- RUNNER...    `bash RUNNER` 로 돈다. 실행 전후 러너 바이트가 다르면 rc 2 + `UNRUN:` 로 남긴다(F-948 — bash 는 스크립트를 읽어 가며
                  실행해서 도는 러너를 고치면 거짓 문법 오류가 난다 · 고친 뒤 배치를 다시 돈다).
                  ⛔ 실행기는 대상 트리에 사본 · 표지 파일을 쓰지 않는다 — 트리를 복사 · 순회하는 러너와 경합한다(F-1042 · 같은 폴더 사본에서
                  rsync 가 사라진 파일에 exit 23)
  ⛔ 결과 파일은 러너마다 반드시 하나씩 생긴다 — 실행기 예외 · 러너 부재도 rc 2 + `UNRUN:` 로 남긴다(조용히 빠지면 통과로 읽힌다)
  시간 민감 러너(머리 4KB 에 `# runner: timing-sensitive` 줄) — 병렬 묶음이 다 끝난 뒤 하나씩 돈다. 준비 실패(SETUP 표지 exit 3)면
  한 번만 다시 돌고 출력 첫 줄에 `RETRY:` 를 단다. 판정 실패(exit 1 등)는 다시 돌리지 않는다 — 실제 회귀를 재시도로 통과시키지 않는다(F-575:
  준비 창이 초 단위인 러너가 부하 평균 약 190 에서 준비를 놓쳐 릴리스 게이트를 실패시켰다 · 대상 단언은 직접 실행 3회 모두 맞았다)
exit: 0 = 전부 실행(결과는 rc 파일이 말한다) · 2 = 인자 오류(⛔ 통과 아님)

--once RUNNER [ARG...] (F-1056) — 게이트 CHECK 가 러너를 부르는 꼴. `bash RUNNER ARG...` 를 지금 폴더에서 돌리고 출력 · 종료 코드를 그대로 낸다.
  환경 `FZ_RUNNER_CACHE`(gate_check 가 부작용 없는 게이트에 실행마다 새 폴더로 준다)가 있으면 키(러너 실경로 · 러너 내용 · 인자 · 실경로 cwd ·
  cwd 트리 내용 지문 · 환경 지문 — 휘발 변수 제외)가 같은 결과를 한 번만 만들고 다시 쓴다. 출력은 stdout · stderr 를 합쳐 싣는다.
  기록 소요가 `FZ_GATE_TIMEOUT`(그 게이트의 시간 한도)을 넘으면 다시 돈다 — 짧은 한도 게이트가 긴 실행 결과를 공짜로 받지 않는다.
  트리 지문을 못 재면(저장소 아님 · 트리 밖 링크) 나누지 않고 그냥 돈다.

Python 3.9 stdlib 전용.
"""
from __future__ import annotations

import argparse
import concurrent.futures
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import threading
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from gate_check import GATE_TIMEOUT_ENV, RUNNER_CACHE_ENV, item_digest, tree_fingerprint   # noqa: E402 — 같은 지문 함수(F-1056)

OK, UNRUN = 0, 2
TIMING_MARK = re.compile(r"^# runner: timing-sensitive\b", re.M)
SETUP_MARK = re.compile(r"^SETUP( |:|$)", re.M)
TRACEBACK = "Traceback (most recent call last)"


def load_avg() -> str:
    """1분 부하 평균 — 못 재면 '?'. 실패가 코드 회귀인지 호스트 부하인지 가르는 근거다(F-575)."""
    try:
        return f"{os.getloadavg()[0]:.2f}"
    except (OSError, AttributeError):
        return "?"


def timing_sensitive(runner: str) -> bool:
    try:
        with open(runner, encoding="utf-8", errors="replace") as fh:
            return bool(TIMING_MARK.search(fh.read(4096)))
    except OSError:
        return False


def setup_failure(rc: int, out: str) -> bool:
    """준비 실패 = exit 3 + 줄 맨 앞 SETUP 표지 + traceback 없음.

    - Important: health-check `classify` 의 exit 3 규칙과 같은 술어다 — 한쪽만 고치면 재시도 대상과 미실행 분류가 갈린다.
    """
    return rc == 3 and bool(SETUP_MARK.search(out)) and TRACEBACK not in out


def _bytes(path: str):
    try:
        with open(path, "rb") as fh:
            return fh.read()
    except OSError:
        return None


def _exec(runner: str, cwd: str):
    try:
        if not os.path.isfile(os.path.join(cwd, runner)):   # 실행(bash · cwd=cwd)과 같은 기준으로 찾는다 — 프로세스 cwd 가 아니다
            return UNRUN, f"UNRUN: 러너 없음 — {runner}\n"
        before = _bytes(os.path.join(cwd, runner))
        p = subprocess.run(["bash", runner], cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        out = p.stdout.decode("utf-8", "replace")
        if _bytes(os.path.join(cwd, runner)) != before:
            return UNRUN, f"UNRUN: 러너가 실행 중 바뀌었다 — {runner} (F-948 · 고친 뒤 배치를 다시 돈다)\n" + out
        return p.returncode, out
    except Exception as e:   # noqa: BLE001 — 실행기 예외도 결과로 남긴다 — 빠진 러너는 통과처럼 보인다
        return UNRUN, f"UNRUN: 실행기 예외 — {type(e).__name__}: {e}\n"


def run_one(i: int, runner: str, cwd: str, out_dir: str) -> None:
    solo = timing_sensitive(os.path.join(cwd, runner))
    l0 = load_avg()
    rc, out = _exec(runner, cwd)
    first, retried = rc, 0
    if solo and setup_failure(rc, out):
        why = next((ln.strip() for ln in out.splitlines() if SETUP_MARK.match(ln)), "")
        rc, out = _exec(runner, cwd)
        retried = 1
        out = f"RETRY: 첫 시도 준비 실패(exit 3 · {why}) — 단독으로 한 번 다시 돌렸다(F-575)\n" + out
    l1 = load_avg()
    with open(os.path.join(out_dir, f"{i}.out"), "w", encoding="utf-8") as fh:
        fh.write(out)
    with open(os.path.join(out_dir, f"{i}.meta"), "w", encoding="utf-8") as fh:
        fh.write(f"load_start={l0} load_end={l1} solo={int(solo)} retried={retried} first_rc={first}\n")
    with open(os.path.join(out_dir, f"{i}.rc"), "w", encoding="utf-8") as fh:
        fh.write(str(rc))


def run_all(runners, jobs: int, cwd: str, out_dir: str) -> None:
    todo = list(enumerate(runners))
    solo = [a for a in todo if timing_sensitive(os.path.join(cwd, a[1]))]
    with concurrent.futures.ThreadPoolExecutor(max_workers=max(1, jobs)) as ex:
        list(ex.map(lambda a: run_one(a[0], a[1], cwd, out_dir), [a for a in todo if a not in solo]))
    for i, r in solo:   # 병렬 묶음이 다 끝난 뒤 하나씩 — 결과 파일 번호는 입력 순서 그대로다
        run_one(i, r, cwd, out_dir)


ONCE_VOLATILE = {GATE_TIMEOUT_ENV, RUNNER_CACHE_ENV, "PWD", "OLDPWD", "SHLVL", "_"}   # 게이트마다 · 셸마다 달라지는 값 — 키에서 뺀다


def once_key(runner: str, args: list):
    """`--once` 결과 키 — 못 재면 None(나누지 않는다)."""
    cwd = os.path.realpath(os.getcwd())
    tree, body = tree_fingerprint(cwd), item_digest(runner)
    if tree is None or body in (None, "absent"):
        return None
    env = sorted((k, v) for k, v in os.environ.items() if k not in ONCE_VOLATILE)
    raw = json.dumps([os.path.realpath(runner), body, list(args), cwd, tree, env], ensure_ascii=False)
    return hashlib.sha256(raw.encode("utf-8", "surrogateescape")).hexdigest()[:24]


def run_once(runner: str, args: list) -> int:
    cache = os.environ.get(RUNNER_CACHE_ENV, "").strip()
    key = once_key(runner, args) if cache and os.path.isdir(cache) else None
    if key is None:
        return subprocess.run(["bash", runner, *args], stdin=subprocess.DEVNULL).returncode
    rec = os.path.join(cache, key + ".json")
    try:
        limit = float(os.environ.get(GATE_TIMEOUT_ENV) or "inf")
    except ValueError:
        limit = 0.0   # 한도를 못 읽으면 재사용하지 않는다
    try:
        with open(rec, encoding="utf-8") as fh:
            got = json.load(fh)
        if float(got["seconds"]) <= limit:
            sys.stdout.write(got["out"])
            sys.stdout.flush()
            return int(got["rc"])
    except (OSError, ValueError, KeyError, TypeError):
        pass
    t0 = time.monotonic()
    p = subprocess.run(["bash", runner, *args], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    out = p.stdout.decode("utf-8", "replace")
    sys.stdout.write(out)
    sys.stdout.flush()
    tmp = f"{rec}.{os.getpid()}.tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump({"rc": p.returncode, "out": out, "seconds": time.monotonic() - t0}, fh, ensure_ascii=False)
    os.replace(tmp, rec)
    return p.returncode


def self_test() -> int:
    passed = total = 0

    def case(name, ok, detail=""):
        nonlocal passed, total
        total += 1
        passed += bool(ok)
        print(f"{name}: {'PASS' if ok else 'FAIL'}" + ("" if ok else f" — {detail}"))

    with tempfile.TemporaryDirectory() as t:
        bodies = {"pass": "echo ok; exit 0", "fail": "echo bad; exit 1", "unrun": "echo 'UNRUN: 측정 불가'; exit 2",
                  "crash": "kill -9 $$"}
        rs = []
        for k, b in bodies.items():
            p = os.path.join(t, f"{k}.sh")
            open(p, "w").write("#!/bin/bash\n" + b + "\n")
            rs.append(p)
        rs.append(os.path.join(t, "absent.sh"))

        def read(d):
            return [(open(os.path.join(d, f"{i}.rc")).read(), open(os.path.join(d, f"{i}.out")).read()) for i in range(len(rs))]
        res = {}
        for j in (1, 4):
            d = os.path.join(t, f"o{j}")
            os.mkdir(d)
            run_all(rs, j, t, d)
            res[j] = read(d)
        case("same-results", res[1] == res[4], "jobs=1 과 jobs=4 의 (rc, 출력) 순서열이 다르다")
        rc = [int(x[0]) for x in res[4]]
        case("classification", rc[0] == 0 and rc[1] == 1 and rc[2] == 2 and rc[3] != 0 and rc[-1] == 2, rc)
        case("absent-is-unrun", res[4][-1][1].startswith("UNRUN:"), res[4][-1])
        # 상대 러너 경로는 --cwd 기준이다 — 존재 · 시간 민감 표지 확인이 프로세스 cwd 로 풀리면 있는 러너가 '러너 없음'(UNRUN)이 된다
        #   일반 러너 둘과 섞어 jobs=3 — 시간 민감 러너는 둘의 끝 표지가 있어야 통과한다(run_all 이 프로세스 cwd 로 풀면 병렬 묶음에 들어가 겹친다)
        rm = os.path.join(t, "rel")
        os.makedirs(rm)
        for k in ("p1", "p2"):
            open(os.path.join(rm, f"{k}.sh"), "w").write(f'#!/bin/bash\nsleep 0.5\n: > "{rm}/done-{k}"\n')
        open(os.path.join(rm, "x.sh"), "w").write("#!/bin/bash\n# runner: timing-sensitive — 합성\n"
                                                  f'[ -f "{rm}/done-p1" ] && [ -f "{rm}/done-p2" ] || {{ echo "병렬 묶음과 겹쳤다"; exit 1; }}\necho ok\n')
        d = os.path.join(t, "orel")
        os.mkdir(d)
        run_all(["rel/x.sh", "rel/p1.sh", "rel/p2.sh"], 3, t, d)
        got = (open(os.path.join(d, "0.rc")).read(), open(os.path.join(d, "0.meta")).read())
        case("relative-runner-anchored-to-cwd", os.getcwd() != t and got[0] == "0" and " solo=1 " in got[1], got)
        # 동시 실행 장벽 — 세 러너가 각자 표지를 남기고 셋이 다 모일 때까지 기다린다(최대 10초). 동시에 떠 있어야만 exit 0 이다.
        # ⛔ 벽시계 비교(병렬 + 0.8초 < 직렬)는 health-check 가 러너를 병렬로 도는 부하 속에서 같은 트리에서도 흔들렸다(S21 GPT verify-gates)
        bar = os.path.join(t, "barrier")
        os.mkdir(bar)
        brs = []
        for k in ("b1", "b2", "b3"):
            p = os.path.join(t, f"{k}.sh")
            open(p, "w").write(f'#!/bin/bash\n: > "{bar}/{k}"\nfor i in $(seq 100); do [ "$(ls "{bar}" | wc -l)" -ge 3 ] && exit 0; sleep 0.1; done\nexit 1\n')
            brs.append(p)
        d = os.path.join(t, "ob")
        os.mkdir(d)
        run_all(brs, 3, t, d)
        brc = [open(os.path.join(d, f"{i}.rc")).read() for i in range(3)]
        case("parallel-concurrent", brc == ["0", "0", "0"], f"장벽 rc {brc} — 세 러너가 동시에 떠 있지 않았다")
        case("one-file-per-runner", all(os.path.isfile(os.path.join(t, "o4", f"{i}.rc")) for i in range(len(rs))))
        metas = [open(os.path.join(t, "o4", f"{i}.meta")).read() for i in range(len(rs))]
        case("r3-f575-load-per-runner", all(re.match(r"load_start=\d+\.\d+ load_end=\d+\.\d+ ", m) for m in metas), metas)
        # 시간 민감 러너 — 병렬 러너 둘이 다 끝난 뒤(끝 표지) 혼자(잠금 폴더) 돌아야 첫 단언을 넘는다. 넘으면 flaky 는 첫 시도만 준비 실패,
        # judge 는 판정 실패(exit 1 — 다시 돌리지 않는다). 표지 없는 러너의 준비 실패도 다시 돌리지 않는다
        sd = os.path.join(t, "solo")
        os.mkdir(sd)
        solo_chk = (f'[ -f "{sd}/done-p1" ] && [ -f "{sd}/done-p2" ] || {{ echo "병렬 묶음과 겹쳤다"; exit 1; }}\n'
                    f'mkdir "{sd}/lock" 2>/dev/null || {{ echo "다른 시간 민감 러너와 겹쳤다"; exit 1; }}\nsleep 0.3\nrmdir "{sd}/lock"\n')
        sbodies = {"p1": f'sleep 0.5\n: > "{sd}/done-p1"', "p2": f'sleep 0.5\n: > "{sd}/done-p2"',
                   "flaky": "# runner: timing-sensitive — 합성\n" + solo_chk
                            + f'[ -f "{sd}/cnt" ] && exit 0\n: > "{sd}/cnt"\necho "SETUP 준비 동기화 실패(합성)"\nexit 3',
                   "judge": "# runner: timing-sensitive — 합성\n" + solo_chk + "echo 판정 실패\nexit 1",
                   "plain-setup": 'echo "SETUP 합성 준비 실패"\nexit 3'}
        srs = []
        for k in ("flaky", "p1", "judge", "p2", "plain-setup"):
            p = os.path.join(t, f"s-{k}.sh")
            open(p, "w").write("#!/bin/bash\n" + sbodies[k] + "\n")
            srs.append(p)
        d = os.path.join(t, "os")
        os.mkdir(d)
        run_all(srs, 4, t, d)
        got = [(open(os.path.join(d, f"{i}.rc")).read(), open(os.path.join(d, f"{i}.meta")).read(), open(os.path.join(d, f"{i}.out")).read())
               for i in range(len(srs))]
        case("r3-f575-timing-solo-retry-noted",
             got[0][0] == "0" and " solo=1 retried=1 first_rc=3" in got[0][1] and got[0][2].startswith("RETRY: 첫 시도 준비 실패")
             and got[2][0] == "1" and " solo=1 retried=0 first_rc=1" in got[2][1]
             and got[4][0] == "3" and " solo=0 retried=0 first_rc=3" in got[4][1] and [got[1][0], got[3][0]] == ["0", "0"], got)
        # F-948 — 러너가 준비 표지를 남기고 기다리는 동안 원본을 바꾸면 그 결과는 UNRUN 이다(바뀐 본문의 rc 를 판정으로 쓰지 않는다)
        ed = os.path.join(t, "edit")
        os.mkdir(ed)
        src = os.path.join(ed, "run.sh")
        open(src, "w").write(f': > "{t}/edit-ready"\nfor i in $(seq 100); do [ -e "{t}/edit-go" ] && break; sleep 0.05; done\n'
                             "echo end-original\nexit 1\n")
        d = os.path.join(t, "oedit")
        os.mkdir(d)
        th = threading.Thread(target=run_all, args=(["edit/run.sh"], 1, t, d))
        th.start()
        for _ in range(100):
            if os.path.exists(os.path.join(t, "edit-ready")):
                break
            threading.Event().wait(0.05)
        open(src, "w").write("echo edited\n")
        open(os.path.join(t, "edit-go"), "w").close()
        th.join(30)
        got = tuple(open(os.path.join(d, f"0.{k}")).read() if os.path.exists(os.path.join(d, f"0.{k}")) else "" for k in ("rc", "out"))
        case("f948-changed-midrun-unrun", got[0] == "2" and got[1].startswith("UNRUN: 러너가 실행 중 바뀌었다 — edit/run.sh"), got)
        # F-948(wave2 S17) — 대상 트리(cwd)에는 실행 중에도 · 끝난 뒤에도 새 경로가 없다. 위 셀은 출력 폴더를 cwd 안에 둬 이 몫을 못 잰다 —
        # 대기 표지 · 출력은 트리 밖에 두고, 두 러너가 기다리는 동안 · 끝난 뒤의 트리 목록을 시작 목록과 견준다
        tg, sy, o2 = (os.path.join(t, "f948w", x) for x in ("target", "sync", "out"))
        for x in (os.path.join(tg, "edit"), os.path.join(tg, "keep"), sy, o2):
            os.makedirs(x)
        for nm in ("edit", "keep"):
            open(os.path.join(tg, nm, "run.sh"), "w").write(
                f': > "{sy}/{nm}-ready"\nfor i in $(seq 200); do [ -e "{sy}/go" ] && break; sleep 0.05; done\necho end-original\nexit 0\n')

        def ls():
            return sorted(os.path.relpath(os.path.join(r, f), tg) for r, ds, fs in os.walk(tg) for f in ds + fs)
        b0 = ls()
        th = threading.Thread(target=run_all, args=(["edit/run.sh", "keep/run.sh"], 2, tg, o2))
        th.start()
        for _ in range(200):
            if all(os.path.exists(os.path.join(sy, f"{nm}-ready")) for nm in ("edit", "keep")):
                break
            threading.Event().wait(0.05)
        rdy = all(os.path.exists(os.path.join(sy, f"{nm}-ready")) for nm in ("edit", "keep"))
        mid = ls()
        open(os.path.join(tg, "edit", "run.sh"), "a").write("# edited\n")
        open(os.path.join(sy, "go"), "w").close()
        th.join(30)
        end = ls()
        rcs = [open(os.path.join(o2, f"{i}.rc")).read() if os.path.exists(os.path.join(o2, f"{i}.rc")) else "" for i in (0, 1)]
        case("f948-no-tree-write-midrun — 두 러너가 기다리는 동안 · 끝난 뒤 대상 트리에 새 경로 0 · 바뀐 러너만 UNRUN(2) · 다른 러너 0",
             rdy and mid == b0 and end == b0 and rcs == ["2", "0"], (rdy, sorted(set(mid) - set(b0)), sorted(set(end) - set(b0)), rcs))
        # F-1056 — `--once`: 같은 키는 한 번만 돈다. 호출 수 = 저장소 밖 카운터 파일에서 러너 이름이 나온 수
        od = os.path.join(t, "once")
        repos = [os.path.join(od, "repo"), os.path.join(od, "repo2")]
        cnt = os.path.join(od, "cnt")
        for rp in repos:
            os.makedirs(rp)
            for k in ("r1", "r2"):
                open(os.path.join(rp, f"{k}.sh"), "w").write(
                    f'#!/bin/bash\necho {k} >> "$ONCE_CNT"\necho "out {k} $*"\nsleep "${{ONCE_SLEEP:-0}}"\nexit 3\n')
            git = ["git", "-C", rp, "-c", "core.hooksPath=/dev/null", "-c", "user.name=t", "-c", "user.email=t@example.invalid"]
            for cmd in (["init", "-q"], ["add", "-A"], ["commit", "-qm", "base"]):
                subprocess.run(git + cmd, capture_output=True, stdin=subprocess.DEVNULL, timeout=30)
        repo, me = repos[0], os.path.abspath(__file__)
        caches = iter(range(10))

        def fresh():
            d = os.path.join(od, f"cache{next(caches)}")
            os.mkdir(d)
            if os.path.exists(cnt):
                os.remove(cnt)
            return d

        def once(cache, *args, cwd=repo, env=None):
            e = dict(os.environ, ONCE_CNT=cnt, FZ_RUNNER_CACHE=cache, FZ_GATE_TIMEOUT="60")
            e.update(env or {})
            r = subprocess.run([sys.executable, "-B", me, "--once", *args], cwd=cwd, env=e, capture_output=True, text=True,
                               stdin=subprocess.DEVNULL, timeout=60)
            return r.returncode, r.stdout

        def calls(k):
            return open(cnt).read().split().count(k) if os.path.exists(cnt) else 0
        c = fresh()
        a, b = once(c, "r1.sh", "x"), once(c, "r1.sh", "x")
        case("f1056-once-replays-output-and-rc", a == b == (3, "out r1 x\n") and calls("r1") == 1, (a, b, calls("r1")))
        c = fresh()
        once(c, "r1.sh", "x")
        once(c, "r1.sh", "x")                                     # 같은 키 — 다시 쓴다
        once(c, "r1.sh", "y")                                     # 인자
        once(c, os.path.join(repo, "r1.sh"), "x", cwd=repos[1])   # 같은 러너 · 다른 cwd(트리)
        open(os.path.join(repo, "new.txt"), "w").write("y\n")
        once(c, "r1.sh", "x")                                     # 트리 내용
        once(c, "r1.sh", "x", env={"ZZ_F1056": "1"})              # 환경
        once(c, "r1.sh", "x")                                     # 바뀐 트리 그대로 — 다시 쓴다
        case("f1056-once-key-has-args-cwd-tree-env", calls("r1") == 5, f"호출 {calls('r1')} (기대 5 — 첫 · 인자 · cwd · 트리 · 환경)")
        os.remove(os.path.join(repo, "new.txt"))
        c = fresh()
        slow = {"ONCE_SLEEP": "0.3"}
        once(c, "r2.sh", env=slow)
        once(c, "r2.sh", env=dict(slow, FZ_GATE_TIMEOUT="0.1"))   # 기록 소요(≥0.3초) > 한도 0.1초 — 다시 돈다
        once(c, "r2.sh", env=slow)                                 # 새 기록 · 한도 60초 — 다시 쓴다
        case("f1056-once-timeout-guard-reruns", calls("r2") == 2, f"호출 {calls('r2')} (기대 2)")
        c = fresh()
        for k in ("r1.sh", "r2.sh", "r1.sh", "r2.sh"):
            once(c, k, "x")
        case("f1056-once-distinct-runners-each-once", (calls("r1"), calls("r2")) == (1, 1), (calls("r1"), calls("r2")))
        c = fresh()
        once(c, "r1.sh", "x")
        once(c, "../repo/r1.sh", "x")
        case("f1056-once-path-spellings-share", calls("r1") == 1, f"호출 {calls('r1')} (기대 1 — 같은 러너의 두 경로 표기)")
    print(f"self-test {passed}/{total} passed")
    return OK if passed == total else 1


def main() -> int:
    if sys.argv[1:2] == ["--once"]:   # 러너 인자가 `-` 로 시작해도 되게 argparse 앞에서 가른다
        if len(sys.argv) < 3:
            print("UNRUN: --once 에 러너가 없다", file=sys.stderr)
            return UNRUN
        return run_once(sys.argv[2], sys.argv[3:])
    ap = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    ap.add_argument("--jobs", type=int, default=4)
    ap.add_argument("--cwd")
    ap.add_argument("--out-dir")
    ap.add_argument("--self-test", action="store_true")
    ap.add_argument("runners", nargs="*")
    a = ap.parse_args()
    if a.self_test:
        return self_test()
    if not (a.cwd and a.out_dir and os.path.isdir(a.cwd) and os.path.isdir(a.out_dir)) or a.jobs < 1:
        print("UNRUN: --cwd · --out-dir(있는 폴더) · --jobs ≥ 1 이 필요하다", file=sys.stderr)
        return UNRUN
    run_all(a.runners, a.jobs, a.cwd, a.out_dir)
    return OK


if __name__ == "__main__":
    sys.exit(main())
