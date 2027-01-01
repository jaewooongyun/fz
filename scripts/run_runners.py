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
                  meta 한 줄 = `load_start=<1분 부하> load_end=<1분 부하> solo=0|1 retried=0|1 first_rc=<첫 시도 rc> reused=0|1 at=<실제로 돈 시각> seconds=<걸린 초>`
                  (부하를 못 재거나 돌지 않았으면 '?' · 다시 쓴 러너의 초는 실제로 돌았을 때의 값이다). 다시 쓴 러너가 있으면 `reused` 파일에 `<수> <그 가운데 가장 이른 실행 시각>` 한 줄
  -- RUNNER...    `bash RUNNER` 로 돈다(`.js` 는 `node` — 없으면 rc 2 + `UNRUN:`). 실행 전후 러너 바이트가 다르면 rc 2 + `UNRUN:` 로 남긴다(F-948 — bash 는 스크립트를 읽어 가며
                  실행해서 도는 러너를 고치면 거짓 문법 오류가 난다 · 고친 뒤 배치를 다시 돈다).
                  ⛔ 실행기는 대상 트리에 사본 · 표지 파일을 쓰지 않는다 — 트리를 복사 · 순회하는 러너와 경합한다(F-1042 · 같은 폴더 사본에서
                  rsync 가 사라진 파일에 exit 23)
  ⛔ 결과 파일은 러너마다 반드시 하나씩 생긴다 — 실행기 예외 · 러너 부재도 rc 2 + `UNRUN:` 로 남긴다(조용히 빠지면 통과로 읽힌다)
  시간 민감 러너(머리 4KB 에 `# runner: timing-sensitive` 줄) — 병렬 묶음이 다 끝난 뒤 하나씩 돈다. 준비 실패(SETUP 표지 exit 3)면
  한 번만 다시 돌고 출력 첫 줄에 `RETRY:` 를 단다. 판정 실패(exit 1 등)는 다시 돌리지 않는다 — 실제 회귀를 재시도로 통과시키지 않는다(F-575:
  준비 창이 초 단위인 러너가 부하 평균 약 190 에서 준비를 놓쳐 릴리스 게이트를 실패시켰다 · 대상 단언은 직접 실행 3회 모두 맞았다)
  묶음이 끝나면 `RUNNERS <수> · rc≠0 <수>: <이름>(rc <값>) … · 다시 씀 <수>: <이름> …` 한 줄을 낸다 — 손으로 부른 사람이 결과 파일을 열지 않고도 실패를 본다(F-1413)
exit: 0 = 전부 실행(결과는 rc 파일이 말한다 — 실패한 러너가 있어도 0 이다) · 2 = 인자 오류(⛔ 통과 아님)

--once RUNNER [ARG...] (F-1056) — 게이트 CHECK 가 러너를 부르는 꼴. `bash RUNNER ARG...` 를 지금 폴더에서 돌리고 출력 · 종료 코드를 그대로 낸다.
  환경 `FZ_RUNNER_CACHE`(gate_check 가 부작용 없는 게이트에 실행마다 새 폴더로 준다)가 있으면 열쇠(러너의 부른 경로 · 실경로 · 내용 · 인자 ·
  작업 폴더 · HEAD 커밋 · 트리 지문 · 환경 변수 — 휘발 변수 제외)가 같은 결과를 한 번만 만들고 다시 쓴다. 출력은 stdout · stderr 를 합쳐 싣는다.
  기록 소요가 `FZ_GATE_TIMEOUT`(그 게이트의 시간 한도)을 넘으면 다시 돈다 — 짧은 한도 게이트가 긴 실행 결과를 공짜로 받지 않는다.
  이 러너의 기록이 하나도 없으면 열쇠를 재지 않고 바로 돈다. 트리 지문을 못 재면(저장소 아님 · 트리 밖 링크) 나누지 않고 그냥 돈다.

통과 기록(F-1101) — 묶음 실행과 `--once` 가 함께 쓴다. 같은 열쇠로 통과한 러너는 다시 돌지 않고 그때의 출력을 낸다(`Passes`).
  대상   작업 폴더의 저장소가 추적하는 `tests/**/run.sh` 를 그 경로로 인자 없이 부를 때만(링크면 실제 파일도 추적해야 한다 — 추적하지 않는 본문은 지문에 없다). `--once` 는 결과 폴더를 받은 게이트이고 `FZ_IMPL_ROOT` 가 다른 트리를
         가리키지 않을 때만이다(가리키면 러너가 그 트리를 재야 한다). 대상이 아니면 기록이 없던 때와 똑같이 돈다.
         인자 · 밖에 있는 러너와 링크는 트리 밖 입력을 지문이 덮지 못하고,
         메타 러너(머리 `# @health-scope: harness`)는 자기 건너뛰기 규칙이 있다
  열쇠   러너의 부른 경로 · 실경로 · 내용 · 작업 폴더 실경로 · HEAD 커밋 · 트리 지문 · 러너가 받는 환경 변수 전체(셸마다 다른 둘 제외) · 환경 지문
         ⛔ 부르는 쪽 사정인 변수(CALLER_ENV)는 대상 러너에게 넘기지 않는다 — 넘기면 열쇠에 없는 값이 결과를 바꾼다
  적기   rc 0 · 재시도 없음 · 도는 동안 트리가 바뀌지 않음. 묶음은 시작할 때의 HEAD 커밋과 트리 지문을 끝난 뒤와 견주고, `--once` 는 끝난 뒤에 한 번 재며
         지문이 덮는 것의 ctime 이 모두 시작보다 앞인지 본다(시작 때 재면 러너의 시간을 쓰고, 도는 중에 재면 바뀐 뒤의 트리를 시작 트리로 적는다).
         실패 · 미실행은 적지 않고, 게이트의 시간 한도가 다 됐으면 통과도 적지 않는다
  읽기   실제로 돈 지 24시간 안 · `FZ_HEALTH_FRESH` · `FZ_RUNNER_FRESH` 없음 · `--once` 는 결과 폴더를 받은 게이트이고 기록 소요가 한도 안일 때
         두 변수는 읽기만 끈다 — 방금 실제로 돈 통과는 그대로 적는다. 앞의 것은 전체 통과 기록까지 끄고(health_select.py), 뒤의 것은 여기만 끈다
  알림   묶음은 meta 의 `reused=1`, `--once` 는 `REUSED runner=<경로> ran_at=<시각>` 한 줄 — 판정기가 `FZ_RUNNER_NOTICE` 로 파일을 대면 거기에만 적고(적지 못해도 출력에 내지 않는다), 사람이 부르면 stderr 에 낸다
  기록을 읽고 쓰는 데 실패하면 없는 것으로 보고 돈다 — 러너의 판정은 바뀌지 않는다. `--once` 는 기록을 찾고 견주는 데 게이트 시간 한도의 1/4 까지, 적기에 남은 시간만 쓰고
  넘기면 버린다(`within`) — 지문 · 환경 · 쓰기 가운데 무엇이 느려도 게이트가 시간을 잃지 않는다
  남는 틈  러너가 읽는 홈 폴더 설정 · 시스템 도구의 판 · git 이 무시하는 파일 · 저장소의 가지 이름과 태그와 원격 참조와 설정은 열쇠에 없다.
         git 이 같다고 하는데 본문만 다른 파일(clean 필터)은 크기까지 같으면 보지 못한다. 묶음은 도는 동안 고쳤다가 끝나기 전에 되돌린 파일도
         보지 못한다(양 끝만 견준다) — `FZ_HEALTH_FRESH=1` 이면 전부 실제로 돈다

Python 3.9 stdlib 전용.
"""
from __future__ import annotations

import argparse
import concurrent.futures
import contextlib
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from unittest import mock
import types

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from tree_key import (GATE_TIMEOUT_ENV, HARNESS_SCOPE, PASS_MAX_AGE_S, RUNNER_CACHE_ENV, RUNNER_FRESH_ENV, RUNNER_NOTICE_ENV,   # noqa: E402 — 같은 지문 함수(F-1056)
                      changed_since, env_fingerprint, item_digest, tree_fingerprint)

OK, UNRUN = 0, 2
FRESH_ENV = ("FZ_HEALTH_FRESH", RUNNER_FRESH_ENV)
SHELL_ENV = {"SHLVL", "_"}   # 셸마다 달라지는 값
CALLER_ENV = {"PWD", "OLDPWD", "FZ_IMPL_ROOT", "FZ_WORK_DIR", "FZ_HEALTH_JOBS", GATE_TIMEOUT_ENV, RUNNER_CACHE_ENV, RUNNER_NOTICE_ENV, *FRESH_ENV}   # PWD 가 없으면 bash 가 실경로로 채운다
ONCE_VOLATILE = {"PWD", "OLDPWD", *SHELL_ENV, GATE_TIMEOUT_ENV, RUNNER_CACHE_ENV, RUNNER_NOTICE_ENV}   # 게이트마다 · 셸마다 달라지는 값 — 한 실행 안의 열쇠에서 뺀다
TARGET_RE = re.compile(r"tests/(?:.+/)?run\.sh")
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


def _git(cwd: str, *args) -> str:
    try:
        r = subprocess.run(["git", "-C", cwd, *args], capture_output=True, stdin=subprocess.DEVNULL, timeout=60)
    except (OSError, subprocess.SubprocessError):
        return ""
    return r.stdout.decode("utf-8", "surrogateescape") if r.returncode == 0 else ""


def targets(runners, cwd: str) -> dict:
    """통과 기록의 대상 {러너: 저장소 안 경로} — 조건은 파일 머리. 부른 경로가 추적 경로여야 한다: 저장소 밖에 둔 링크는 `$0` 옆의 밖 파일을 읽는다."""
    top = os.path.realpath(_git(cwd, "rev-parse", "--show-toplevel").rstrip("\n") or os.devnull)
    known = set(_git(top, "ls-files", "-z").split("\0")) if os.path.isdir(top) else ()
    tracked = [x for x in known if TARGET_RE.fullmatch(x) and os.path.relpath(os.path.realpath(os.path.join(top, x)), top) in known]
    out = {}
    for r in runners:
        p = _abs(r, cwd)
        rel = next((x for x in tracked if p.endswith("/" + x) and os.path.realpath(p[:-len(x)]) == top), None)
        if rel and not HARNESS_SCOPE.search((_bytes(p) or b"").decode("utf-8", "replace")):
            out[r] = rel
    return out


def child_env(target: bool):
    """러너에게 줄 환경 — 대상이 아니면 None(물려준다)."""
    return {k: v for k, v in os.environ.items() if k not in CALLER_ENV} if target else None


def _root(path: str):
    """이 폴더를 품은 저장소의 실경로 — 없으면 None. git 을 부르지 않는다."""
    path = os.path.realpath(path)
    while not os.path.exists(os.path.join(path, ".git")):
        path, below = os.path.dirname(path), path
        if path == below:
            return None
    return path


def _listed(top: str, *rels) -> bool:
    """색인이 이 경로를 모두 추적하는가 — git 을 부르지 않고 색인 파일의 `이름 길이 2바이트 · 이름 · NUL` 을 찾는다. 읽지 못하는 꼴(경로를 줄여 적는 판 4 등)은 거짓이다.
    환경이 git 의 색인이나 저장소를 바꿔 놓았으면(커밋 훅 등) 여기서 읽는 색인이 git 이 쓰는 것이 아니므로 역시 거짓이다."""
    if any(os.environ.get(k) for k in ("GIT_INDEX_FILE", "GIT_DIR", "GIT_WORK_TREE")):
        return False
    home = os.path.join(top, ".git")
    if os.path.isfile(home):   # 작업 트리 · 서브모듈
        home = os.path.join(top, os.fsdecode(_bytes(home) or b"").partition("gitdir:")[2].strip())
    raw = _bytes(os.path.join(home, "index")) or b""
    names = [os.fsencode(x) for x in rels]
    return raw[4:8] in (b"\0\0\0\2", b"\0\0\0\3") and all(len(n) < 0xFFF and len(n).to_bytes(2, "big") + n + b"\0" in raw for n in names)


def looks_target(runner: str, cwd: str) -> bool:
    """`targets` 와 같은 조건을 git 없이 본다 — `--once` 는 이것으로 러너에게 줄 환경을 정해 바로 띄우고, 적을 때 `targets` 로 확인한다. 대상이 아닌데 맞다고 하면
    러너가 부르는 쪽의 `FZ_IMPL_ROOT` · `FZ_WORK_DIR` 를 잃어 다른 트리를 잰다."""
    p, impl, top = _abs(runner, cwd), os.environ.get("FZ_IMPL_ROOT"), _root(cwd)
    rel = next((p[m.start():] for m in re.finditer(r"(?<=/)tests/", p) if TARGET_RE.fullmatch(p, m.start()) and os.path.realpath(p[:m.start()]) == top), None)
    return (rel is not None and (not impl or os.path.realpath(impl) == top)   # 다른 트리를 재라는 게이트는 그 값을 받아야 한다
            and _listed(top, rel, os.path.relpath(os.path.realpath(p), top)) and not HARNESS_SCOPE.search((_bytes(p) or b"").decode("utf-8", "replace")))


def snapshot(cwd: str, since=None):
    """(HEAD 커밋, 트리 지문) — 못 재면 None · `since` 뒤에 바뀌었어도 None. 트리 지문은 내용만 보므로 메시지만 고친 커밋은 HEAD 로 가른다."""
    head, tree = _git(cwd, "rev-parse", "HEAD").strip(), tree_fingerprint(cwd, since=since)
    return (head, tree) if head and tree else None


def within(seconds: float, job):
    """`job` 을 그 시간 안에서만 기다린다 — 시간이 없거나 넘기거나 실패하면 None. 느린 걸음이 git 인지 폴더 훑기인지 쓰기인지 가리지 않는다."""
    got = []
    if seconds <= 0:
        return None

    def go():
        with contextlib.suppress(Exception):   # 기록은 덤이다 — 실패가 러너의 출력과 판정에 닿지 않는다
            got.append(job())
    t = threading.Thread(target=go, daemon=True)   # 남겨 두고 끝낼 수 있다 — 적기는 임시 파일을 바꿔 넣는 것이라 반쯤 적힌 기록이 없다
    t.start()
    t.join(min(seconds, threading.TIMEOUT_MAX))
    return got[0] if got else None


def _abs(runner: str, cwd: str) -> str:
    p = os.path.join(cwd, runner)
    short = os.path.normpath(p)
    with contextlib.suppress(OSError):   # 운영체제가 두 경로를 같은 폴더로 열 때만 접는다 — `링크/..` · `없는 폴더/..` · `파일/..` 를 글자로 접으면 다른 러너가 돈다
        if os.path.samefile(os.path.dirname(p), os.path.dirname(short)):
            return short
    return p


def _mark(runner: str, cwd: str) -> str:
    """기록 파일 이름의 앞머리 — 이 러너의 기록이 있는지를 지문을 재지 않고 안다."""
    return hashlib.sha256(_abs(runner, cwd).encode("utf-8", "surrogateescape")).hexdigest()[:12] + "-"


def _recorded(runner: str, cwd: str, *dirs) -> bool:
    mark = _mark(runner, cwd)
    for d in dirs:
        with contextlib.suppress(OSError):
            if any(x.startswith(mark) for x in os.listdir(d)):
                return True
    return False


def _key(runner: str, cwd: str, state, *rest):
    """기록의 열쇠(파일 이름) — 못 재면 None(다시 쓰지 않는다). 부른 경로도 넣는다: 링크로 한 본문을 나눠 쓰는 두 러너는 `$0` 이 다르다.
    상대 경로와 절대 경로는 열쇠가 같으므로 대상 러너는 늘 절대 경로로 돌린다."""
    p = _abs(runner, cwd)
    body = item_digest(p) if state else None
    if body in (None, "absent"):
        return None
    raw = json.dumps([p, os.path.realpath(p), body, cwd, state, *rest], ensure_ascii=False)
    return _mark(runner, cwd) + hashlib.sha256(raw.encode("utf-8", "surrogateescape")).hexdigest()[:32]


def _load(path: str, limit: float):
    """기록 {rc, at, seconds, out} — 없거나 깨졌거나 소요가 한도를 넘으면 None."""
    try:
        with open(path, encoding="utf-8") as fh:
            got = json.load(fh)
        return got if float(got["seconds"]) <= limit and isinstance(got["out"], str) and isinstance(got["rc"], int) and isinstance(got["at"], int) else None
    except (OSError, ValueError, KeyError, TypeError):
        return None


def _save(path: str, until: float = float("inf"), **rec) -> None:
    """`until`(monotonic 초)이 지났으면 바꿔 넣지 않는다 — 기한 뒤에 적힌 통과가 남지 않게."""
    with contextlib.suppress(OSError, ValueError):   # 적지 못하면 다음에 다시 돈다
        os.makedirs(os.path.dirname(path), exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=os.path.dirname(path), suffix=".tmp")
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(rec, fh, ensure_ascii=False)
        os.replace(tmp, path) if time.monotonic() < until else os.unlink(tmp)


def pass_dir() -> str:
    return os.path.join(os.environ.get("FZ_RUN_STATE") or os.path.expanduser("~/.fz/runs"), "runner-pass")


class Passes:
    """하루 동안 사는 통과 기록(F-1101 · 계약은 파일 머리).

    - Important: `state` 는 러너가 시작할 때의 `snapshot` 이다. 묶음은 시작할 때 재고 `put` 이 다시 재어 다르면 적지 않는다. `--once` 는 끝난 뒤에
      '시작 뒤로 바뀌지 않았다' 를 확인한 값을 준다(`write`).
    """

    def __init__(self, rel: dict, cwd: str, state):
        self.rel, self.cwd, self.state = rel, cwd, state
        self.env = child_env(True)
        self.keyed = [env_fingerprint() if state else None, sorted((k, v) for k, v in self.env.items() if k not in SHELL_ENV)]
        self.fresh = any(os.environ.get(k) for k in FRESH_ENV)
        self.dir = pass_dir()

    def _path(self, runner):
        key = _key(runner, self.cwd, self.state, *self.keyed) if runner in self.rel else None
        return key and os.path.join(self.dir, key + ".json")

    def get(self, runner, limit: float = float("inf")):
        path = None if self.fresh else self._path(runner)
        got = path and _load(path, limit)
        return got if got and 0 <= time.time() - got["at"] <= PASS_MAX_AGE_S else None

    def put(self, runner, **rec) -> None:
        if runner in self.rel and snapshot(self.cwd) == self.state:
            self.write(runner, **rec)

    def write(self, runner, **rec) -> None:
        path = self._path(runner)
        if path is None:
            return
        _save(path, runner=self.rel[runner], **rec)
        with contextlib.suppress(OSError):   # 읽지 않을 기록은 쓸 때 치운다 — 다른 실행이 먼저 치웠을 수 있다
            for e in os.scandir(self.dir):
                if time.time() - e.stat().st_mtime > PASS_MAX_AGE_S:
                    os.unlink(e.path)


def _exec(runner: str, cwd: str, env=None):
    try:
        if not os.path.isfile(os.path.join(cwd, runner)):   # 실행(bash · cwd=cwd)과 같은 기준으로 찾는다 — 프로세스 cwd 가 아니다
            return UNRUN, f"UNRUN: 러너 없음 — {runner}\n"
        tool = "node" if runner.endswith(".js") else "bash"
        if not shutil.which(tool):
            return UNRUN, f"UNRUN: {tool} 없음 — {runner} 를 돌리지 못했다\n"
        before = _bytes(os.path.join(cwd, runner))
        p = subprocess.run([tool, runner if env is None else _abs(runner, cwd)], cwd=cwd, env=env, stdin=subprocess.DEVNULL,
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT)   # 입력을 막는다 — 기록을 나눠 쓰는 `--once` 와 같은 조건이다
        out = p.stdout.decode("utf-8", "replace")
        if _bytes(os.path.join(cwd, runner)) != before:
            return UNRUN, f"UNRUN: 러너가 실행 중 바뀌었다 — {runner} (F-948 · 고친 뒤 배치를 다시 돈다)\n" + out
        return p.returncode, out
    except Exception as e:   # noqa: BLE001 — 실행기 예외도 결과로 남긴다 — 빠진 러너는 통과처럼 보인다
        return UNRUN, f"UNRUN: 실행기 예외 — {type(e).__name__}: {e}\n"


def write_result(out_dir: str, i: int, rc: int, out: str, **meta) -> None:
    for ext, body in (("out", out), ("meta", " ".join(f"{k}={v}" for k, v in meta.items()) + "\n"), ("rc", str(rc))):
        with open(os.path.join(out_dir, f"{i}.{ext}"), "w", encoding="utf-8") as fh:
            fh.write(body)


def run_one(i: int, runner: str, out_dir: str, passes: Passes) -> None:
    env = passes.env if runner in passes.rel else None
    solo = timing_sensitive(os.path.join(passes.cwd, runner))
    l0, at, t0 = load_avg(), int(time.time()), time.monotonic()
    rc, out = _exec(runner, passes.cwd, env)
    first, retried = rc, 0
    if solo and setup_failure(rc, out):
        why = next((ln.strip() for ln in out.splitlines() if SETUP_MARK.match(ln)), "")
        rc, out = _exec(runner, passes.cwd, env)
        retried = 1
        out = f"RETRY: 첫 시도 준비 실패(exit 3 · {why}) — 단독으로 한 번 다시 돌렸다(F-575)\n" + out
    l1, took = load_avg(), time.monotonic() - t0
    if rc == 0 and not retried:
        passes.put(runner, rc=0, at=at, seconds=took, out=out)
    write_result(out_dir, i, rc, out, load_start=l0, load_end=l1, solo=int(solo), retried=retried, first_rc=first, reused=0, at=at, seconds=f"{took:.1f}")


def run_all(runners, jobs: int, cwd: str, out_dir: str) -> None:
    cwd = os.path.realpath(cwd)
    rel = targets(runners, cwd)
    passes, todo, reused = Passes(rel, cwd, snapshot(cwd) if rel else None), [], []
    for i, r in enumerate(runners):
        got = passes.get(r)
        if got:
            reused.append(got["at"])
            write_result(out_dir, i, 0, got["out"], load_start="?", load_end="?", solo=0, retried=0, first_rc=0, reused=1, at=got["at"], seconds=f"{float(got['seconds']):.1f}")
        else:
            todo.append((i, r))
    if reused:
        with open(os.path.join(out_dir, "reused"), "w", encoding="utf-8") as fh:
            fh.write(f"{len(reused)} {min(reused)}\n")
    solo = [a for a in todo if timing_sensitive(os.path.join(cwd, a[1]))]
    with concurrent.futures.ThreadPoolExecutor(max_workers=max(1, jobs)) as ex:
        list(ex.map(lambda a: run_one(*a, out_dir, passes), [a for a in todo if a not in solo]))
    for a in solo:   # 병렬 묶음이 다 끝난 뒤 하나씩 — 결과 파일 번호는 입력 순서 그대로다
        run_one(*a, out_dir, passes)


def summary(runners, out_dir: str) -> str:
    """묶음 결과 한 줄(F-1413) — 결과 파일이 없는 러너도 실패로 부른다. 이름은 `폴더/파일` 에서 `/run.sh` 를 뗀 것이다."""
    bad, old = [], []
    for i, r in enumerate(runners):
        name = "/".join(r.split("/")[-3:]).removesuffix("/run.sh")
        rc, meta = ((_bytes(os.path.join(out_dir, f"{i}.{x}")) or b"").decode("utf-8", "replace").strip() for x in ("rc", "meta"))
        if rc != "0":
            bad.append(f"{name}(rc {rc or '없음'})")
        if " reused=1 " in meta:
            old.append(name)
    return f"RUNNERS {len(runners)} · rc≠0 {len(bad)}" + (": " + " ".join(bad) if bad else "") + (f" · 다시 씀 {len(old)}: {' '.join(old)}" if old else "")


def run_once(runner: str, args: list) -> int:
    began, cwd, cache = time.monotonic(), os.getcwd(), os.environ.get(RUNNER_CACHE_ENV, "").strip()
    target = not args and looks_target(runner, cwd)
    try:
        limit = float(os.environ.get(GATE_TIMEOUT_ENV) or "inf")
    except ValueError:
        limit = 0.0   # 한도를 못 읽으면 재사용하지 않는다

    def places(state):
        """(이 실행의 기록 자리, 하루 기록) — 열쇠를 못 재면 (None, …). 대상이 아니면 쓰지 않을 환경 지문을 재지 않는다."""
        rel = targets([runner], cwd) if target and state else {}
        key = _key(runner, cwd, state, args, sorted((k, v) for k, v in os.environ.items() if k not in ONCE_VOLATILE))
        return key and os.path.join(cache, key + ".json"), Passes(rel, cwd, state) if rel else None

    def look():
        """다시 쓸 결과 — (이 실행의 것, 하루 기록). 이 러너의 기록이 하나도 없으면 지문을 재지 않는다."""
        if not _recorded(runner, cwd, cache, *([pass_dir()] if target and not fresh else [])):
            return None
        rec, passes = places(snapshot(cwd))
        got = rec and _load(rec, limit)
        return got, None if got or not passes else (passes.get(runner, limit), passes.rel[runner])
    if not (cache and os.path.isdir(cache)):   # 나눌 곳이 없다 — 기록이 없던 때와 똑같이 돈다
        return subprocess.run(["bash", runner, *args], stdin=subprocess.DEVNULL).returncode
    fresh = any(os.environ.get(k) for k in FRESH_ENV)
    got, day = within(limit / 4, look) or (None, None)
    (old, name), note = day or (None, None), os.environ.get(RUNNER_NOTICE_ENV)
    if got and note:
        with contextlib.suppress(OSError):
            open(note, "a", encoding="utf-8").close()   # 빈 알림 — 이 실행 안에서 앞 게이트의 결과를 받았다(초가 검사의 길이가 아니다)
    if old:
        line = f"runner={name} ran_at={time.strftime('%Y-%m-%dT%H:%M:%S', time.localtime(old['at']))}"
        if note:
            with contextlib.suppress(OSError), open(note, "a", encoding="utf-8") as fh:
                fh.write(line + "\n")
        else:
            print(f"REUSED {line}", file=sys.stderr)
    if got or old:
        sys.stdout.write((got or old)["out"])
        return (got or old)["rc"]
    t0, since = time.monotonic(), time.time()
    p = subprocess.run(["bash", _abs(runner, cwd) if target else runner, *args], stdin=subprocess.DEVNULL, env=child_env(target), stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    out = p.stdout.decode("utf-8", "replace")
    sys.stdout.write(out)
    sys.stdout.flush()
    until = began + limit - 1   # 1초는 시작과 끝의 여유
    done = dict(rc=p.returncode, at=int(since), seconds=time.monotonic() - t0, out=out, until=until)

    def keep():
        if changed_since([_abs(runner, cwd)], since):
            return
        rec, passes = places(snapshot(cwd, since))
        if rec:
            _save(rec, **done)
        if passes and p.returncode == 0:
            passes.write(runner, **done)
    within(until - time.monotonic(), keep)
    return p.returncode


def self_test() -> int:
    for k in ("FZ_IMPL_ROOT", "FZ_WORK_DIR"):   # 합격 검사가 부르면 켜져 있다 — 시험이 만든 저장소가 아니라 그 트리를 보게 된다
        os.environ.pop(k, None)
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
        # 묶음 한 줄(F-1413) — 실패 · 미실행 · 결과 없음을 이름으로 부른다. 종료 값은 그대로 0 이다(결과는 rc 파일이 말한다)
        here = os.path.abspath(__file__)

        def batch(name, *runners):
            d = os.path.join(t, name)
            os.mkdir(d)
            r = subprocess.run([sys.executable, "-B", here, "--jobs", "4", "--cwd", t, "--out-dir", d, "--", *runners], capture_output=True, text=True, stdin=subprocess.DEVNULL)
            return r.returncode, r.stdout, d
        names = [os.path.relpath(x, t) for x in rs]
        b = batch("osum", *names)
        case("f1413-summary-names-missing", b[0] == 0 and re.fullmatch(r"RUNNERS 5 · rc≠0 4: fail\.sh\(rc 1\) unrun\.sh\(rc 2\) crash\.sh\(rc -?\d+\) absent\.sh\(rc 2\)\n", b[1]), b[:2])
        os.unlink(os.path.join(b[2], "0.rc"))
        case("f1413-summary-no-result-is-not-pass", summary(names, b[2]).startswith("RUNNERS 5 · rc≠0 5: pass.sh(rc 없음) "), summary(names, b[2]))
        write_result(b[2], 0, 0, "ok\n", load_start="?", load_end="?", solo=0, retried=0, first_rc=0, reused=1, at=1, seconds="1.0")
        case("f1413-summary-names-reused", summary(names, b[2]).endswith(" · 다시 씀 1: pass.sh"), summary(names, b[2]))
        b = batch("opass", "pass.sh")
        case("f1413-summary-all-pass", b[:2] == (0, "RUNNERS 1 · rc≠0 0\n"), b[:2])
        # `.js` 러너는 node 로 돈다 — 없으면 미실행이다
        open(os.path.join(t, "j.js"), "w").write("console.log('js ' + process.argv.length); process.exit(4)\n")
        want = (4, "js 2\n") if shutil.which("node") else (UNRUN, "UNRUN: node 없음 — j.js 를 돌리지 못했다\n")
        with mock.patch.object(shutil, "which", lambda x: None):
            gone = _exec("j.js", t)
        case("f1413-js-runs", _exec("j.js", t) == want and gone == (UNRUN, "UNRUN: node 없음 — j.js 를 돌리지 못했다\n"), (_exec("j.js", t), gone))
        case("one-file-per-runner", all(os.path.isfile(os.path.join(t, "o4", f"{i}.rc")) for i in range(len(rs))))
        metas = [open(os.path.join(t, "o4", f"{i}.meta")).read() for i in range(len(rs))]
        secs = [float(re.search(r" seconds=(\d+\.\d)\n$", open(os.path.join(t, *x)).read()).group(1)) for x in (("orel", "1.meta"), ("o4", "0.meta"))]
        case("f1404-seconds-recorded", 0.5 <= secs[0] < 60 and secs[1] < 0.5 + secs[0], secs)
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
        # F-1101 — 통과 기록. 러너가 실제로 돈 횟수를 저장소 밖 표지로 센다
        pd = os.path.join(t, "pass")
        repo, cnt, state = (os.path.join(pd, x) for x in ("repo", "cnt", "state"))
        heads = {"ok": "", "bad": "", "meta": "# @health-scope: harness\n", "flaky": "# runner: timing-sensitive — 합성\n", "edit": "", "amend": "", "common": "", "where": "", "stdin": "", "drag": ""}
        ends = {"bad": "exit 1", "flaky": f'[ -e "{pd}/once" ] || {{ : > "{pd}/once"; echo "SETUP: 준비 실패"; exit 3; }}',
                "edit": f'[ -e "{pd}/quiet" ] || echo x >> "{repo}/a.txt"', "common": '[ "$(basename "$(dirname "$0")")" != lnk-b ]', "where": '[ "${0:0:1}" = / ]', "stdin": "! read -r _", "drag": f': > "{pd}/slow-git"',
                "amend": f'[ -e "{pd}/quiet" ] || git -C "{repo}" -c core.hooksPath=/dev/null -c user.name=t -c user.email=t@example.invalid commit -q --amend -m midrun'}
        for k, h in heads.items():
            os.makedirs(os.path.join(repo, "tests", k))
            open(os.path.join(repo, "tests", k, "run.sh"), "w").write(f'#!/bin/bash\n{h}echo {k} >> "{cnt}"\necho "out {k} ${{FZ_IMPL_ROOT:-none}}"\n{ends.get(k, "exit 0")}\n')
        for k in ("lnk-a", "lnk-b"):   # 한 본문을 나눠 쓰는 두 러너 — 자기 폴더(`$0`)에 따라 결과가 갈린다
            os.makedirs(os.path.join(repo, "tests", k))
            os.symlink("../common/run.sh", os.path.join(repo, "tests", k, "run.sh"))
        open(os.path.join(repo, "a.txt"), "w").write("1\n")
        open(os.path.join(repo, "README.md"), "w").write("한 줄\n두 줄\n")
        open(os.path.join(repo, "RE-tests"), "w").write("옛 이름\n")
        git = ["git", "-C", repo, "-c", "core.hooksPath=/dev/null", "-c", "user.name=t", "-c", "user.email=t@example.invalid"]
        for cmd in (["init", "-q"], ["add", "-A"], ["commit", "-qm", "base"]):
            subprocess.run(git + cmd, capture_output=True, stdin=subprocess.DEVNULL, timeout=30)
        clean, last = {k: v for k, v in os.environ.items() if k not in CALLER_ENV}, [""]

        def ran(*names, **env):
            out = last[0] = tempfile.mkdtemp(dir=pd)
            open(cnt, "w").close()
            subprocess.run([sys.executable, "-B", me, "--jobs", "2", "--cwd", repo, "--out-dir", out, "--", *[f"tests/{n}/run.sh" for n in names]],
                           env=dict(clean, FZ_RUN_STATE=state, **env), input=b"x\n", timeout=60)
            return sorted(open(cnt).read().split()), [open(os.path.join(out, f"{i}.{x}")).read() for i in range(len(names)) for x in ("rc", "out", "meta")]
        a, b = ran("ok", "bad"), ran("ok", "bad")
        when = [re.search(r" at=(\d+) seconds=", x[1][2]) for x in (a, b)]
        case("f1101-only-passes-are-reused", a[0] == ["bad", "ok"] and b[0] == ["bad"] and [b[1][0], b[1][3]] == ["0", "1"] and b[1][1] == "out ok none\n"
             and " reused=0 " in a[1][2] and " reused=1 " in b[1][2] and all(when) and when[0][1] == when[1][1], (a, b))
        caller = dict(FZ_IMPL_ROOT="/x", FZ_WORK_DIR="/y", FZ_HEALTH_JOBS="9", PWD="/zz")
        got = [ran("ok", **caller), ran("ok", ZZ_X="1"), ran("ok", FZ_ZZ_X="1"), ran("ok", FZ_HEALTH_FRESH="1", **caller), ran("ok", FZ_RUNNER_FRESH="1", **caller)]
        case("f1101-env-in-key-caller-env-withheld", [g[0] for g in got] == [[], ["ok"], ["ok"], ["ok"], ["ok"]] and got[3][1][1] == got[4][1][1] == "out ok none\n", got)
        got = []
        for k in FRESH_ENV:   # 읽지 않고 돈 통과도 적는다 — 바로 뒤의 점검이 다시 쓴다
            open(os.path.join(repo, "a.txt"), "a").write("fresh\n")
            got += [ran("ok", **{k: "1"})[0], ran("ok")[0]]
        case("f1101-fresh-run-still-records", got == [["ok"], [], ["ok"], []], got)
        open(os.path.join(repo, "a.txt"), "w").write("1\n")
        got = [ran("ok")[0]]
        subprocess.run(git + ["commit", "-q", "--amend", "-m", "other"], capture_output=True, stdin=subprocess.DEVNULL, timeout=30)
        got.append(ran("ok")[0])
        case("f1101-commit-in-key", got == [[], ["ok"]], got)
        case("f1101-meta-runner-always-runs", [ran("meta")[0], ran("meta")[0]] == [["meta"], ["meta"]])
        a = ran("flaky", FZ_IMPL_ROOT="/x")
        case("f1101-retried-pass-not-recorded", " retried=1 " in a[1][2] and a[1][0] == "0" and a[1][1].endswith("out flaky none\n") and ran("flaky")[0] == ["flaky"], a)
        ran("edit")
        open(os.path.join(repo, "a.txt"), "w").write("1\n")
        open(os.path.join(pd, "quiet"), "w").close()
        case("f1101-tree-changed-midrun-not-recorded", ran("edit")[0] == ["edit"])
        os.remove(os.path.join(pd, "quiet"))
        base = _git(repo, "rev-parse", "HEAD").strip()
        ran("amend")   # 도는 동안 HEAD 만 바뀐다 — 시작한 커밋의 통과로 적지 않는다
        open(os.path.join(pd, "quiet"), "w").close()
        subprocess.run(git + ["reset", "-q", "--soft", base], capture_output=True, stdin=subprocess.DEVNULL, timeout=30)
        case("f1101-commit-changed-midrun-not-recorded", ran("amend")[0] == ["amend"] and ran("amend")[0] == [])
        a, b = ran("lnk-a", "lnk-b"), ran("lnk-a", "lnk-b")
        case("f1101-linked-runners-keep-own-record", [x[1][k] for x in (a, b) for k in (0, 3)] == ["0", "1"] * 2, (a, b))
        ran("ok", "edit")

        def age(name, ago, **put):
            for e in os.scandir(os.path.join(state, "runner-pass")):
                got = json.load(open(e.path))
                if got["runner"] == f"tests/{name}/run.sh":
                    json.dump(dict(got, at=got["at"] - ago, **put), open(e.path, "w"))
            return got["at"]
        age("edit", 500, seconds=77.7)
        a = ran("ok", "bad", "edit")
        case("f1404-seconds-reused", " reused=1 " in a[1][8] and a[1][8].endswith(" seconds=77.7\n"), a)
        when = [int(re.search(r" at=(\d+) seconds=", a[1][k])[1]) for k in (2, 8)]
        case("f1101-batch-writes-reused-count-and-earliest", a[0] == ["bad"] and when[1] <= when[0] - 400 and open(os.path.join(last[0], "reused")).read() == f"2 {when[1]}\n", (a, when))
        age("ok", PASS_MAX_AGE_S + 60)
        case("f1101-day-old-record-not-read", ran("ok")[0] == ["ok"] and not os.path.exists(os.path.join(last[0], "reused")))

        def gate(*args, **env):
            open(cnt, "w").close()
            e = {**clean, "FZ_RUN_STATE": state, "FZ_RUNNER_CACHE": tempfile.mkdtemp(dir=pd), "FZ_GATE_TIMEOUT": "60", **env}
            r = subprocess.run([sys.executable, "-B", me, "--once", *args], cwd=repo, env=e, capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=60)
            return open(cnt).read().split(), r.returncode, r.stdout, r.stderr
        a = gate("tests/ok/run.sh")
        case("f1101-gate-reads-batch-record", a[:3] == ([], 0, "out ok none\n") and a[3].startswith("REUSED runner=tests/ok/run.sh ran_at="), a)
        # 읽을 기록이 없으면 러너가 git 보다 먼저 돈다 · 끝난 뒤 한 번 재므로 도는 동안 고쳤다가 되돌린 트리도 적지 않는다(G603 · G107)
        order, hold = os.path.join(pd, "order"), os.path.join(pd, "hold")
        os.mkdir(hold)
        open(os.path.join(hold, "git"), "w").write(f'#!/bin/bash\necho git >> "{order}"\nexec "{shutil.which("git")}" "$@"\n')
        os.chmod(os.path.join(hold, "git"), 0o755)
        turn = {"calm": "", "undo": f'cp "{repo}/a.txt" "{pd}/keep"; echo x >> "{repo}/a.txt"; cat "{pd}/keep" > "{repo}/a.txt"'}
        for k, body in turn.items():
            os.makedirs(os.path.join(repo, "tests", k))
            open(os.path.join(repo, "tests", k, "run.sh"), "w").write(f'#!/bin/bash\necho {k} >> "{cnt}"\necho run >> "{order}"\n{body}\n')
        os.makedirs(os.path.join(repo, "tests", "hid"))
        os.symlink("../../hid.sh", os.path.join(repo, "tests", "hid", "run.sh"))   # 추적하는 링크 · 추적하지 않는 본문(G105)
        for cmd in (["add", "tests"], ["commit", "-qm", "turn"]):
            subprocess.run(git + cmd, capture_output=True, stdin=subprocess.DEVNULL, timeout=30)
        open(os.path.join(repo, "hid.sh"), "w").write(f'echo hid >> "{cnt}"\n')
        path = {"PATH": hold + os.pathsep + os.environ["PATH"]}
        got = [[gate(f"tests/{k}/run.sh", **path)[0] for _ in "12"] for k in ("calm", "undo", "hid")]
        case("g603-runs-before-fingerprint-and-records-only-still-trees", got == [[["calm"], []], [["undo"]] * 2, [["hid"]] * 2] and open(order).read().startswith("run\ngit\n"), (got, open(order).read()[:40]))
        os.remove(os.path.join(repo, "hid.sh"))
        subprocess.run(git + ["reset", "-q", "--hard", "HEAD~1"], capture_output=True, stdin=subprocess.DEVNULL, timeout=30)
        _save(os.path.join(pd, "late", "r.json"), until=time.monotonic() - 1, rc=0)
        case("g107-no-replace-past-deadline", os.listdir(os.path.join(pd, "late")) == [])
        note = os.path.join(pd, "note")   # 판정기가 댄 파일에만 적는다 — CHECK 출력에 섞이면 증거로 읽힌다. 적지 못해도 같다
        got = [gate("tests/ok/run.sh", FZ_RUNNER_NOTICE=x) for x in (note, os.path.join(pd, "none", "note"))]
        case("f1101-notice-goes-to-the-judge-not-the-output", got == [([], 0, "out ok none\n", "")] * 2 and re.fullmatch(r"runner=tests/ok/run\.sh ran_at=\S+\n", open(note).read()), (got, open(note).read()))
        got = [gate("tests/where/run.sh")[1], ran("where", FZ_HEALTH_FRESH="1")[1][0]]
        case("f1101-recorded-target-called-by-absolute-path", got == [0, "0"], got)
        case("f1101-batch-runner-gets-no-stdin", ran("stdin")[1][0] == "0")
        for k, to in (("alias", "tests/ok/run.sh"), ("tests", "tests"), ("root", "")):   # 저장소 밖에 둔 링크 — 러너 · 폴더 · 루트
            os.symlink(os.path.join(repo, to), os.path.join(pd, k))
        got = [gate(os.path.join(pd, k))[0] for k in ("alias", "tests/ok/run.sh", "root/tests/ok/run.sh") for _ in "12"]
        case("f1101-outside-alias-always-runs", got == [["ok"]] * 5 + [[]], got)   # 루트의 다른 이름으로 부르면 `$0` 옆도 저장소 안이다
        open(os.path.join(repo, "a.txt"), "a").write("late\n")
        a = gate("tests/ok/run.sh", FZ_GATE_TIMEOUT="0.9")
        case("f1101-no-bookkeeping-past-gate-deadline", a[:2] == (["ok"], 0) and ran("ok")[0] == ["ok"], a)
        a = gate("tests/ok/run.sh", FZ_RUNNER_CACHE="", FZ_IMPL_ROOT=repo)
        case("f1101-gate-without-cache-runs-as-before", a[:3] == (["ok"], 0, f"out ok {repo}\n") and gate("tests/where/run.sh", FZ_RUNNER_CACHE="")[1] == 1, a)   # 읽지도 적지도 않으니 환경도 부른 경로도 그대로 준다
        open(os.path.join(repo, "a.txt"), "a").write("gate\n")
        a = gate("tests/ok/run.sh", FZ_IMPL_ROOT=repo)
        case("f1101-batch-reads-gate-record", a[:3] == (["ok"], 0, "out ok none\n") and ran("ok")[0] == [], a)
        got = [gate("tests/ok/run.sh", FZ_IMPL_ROOT=pd, **e)[:3] for e in ({}, {}, {"FZ_RUNNER_CACHE": ""})]   # 다른 트리를 재라는 게이트 — 그 값을 받고 늘 돈다
        case("f1101-other-tree-gate-gets-impl-root", got == [(["ok"], 0, f"out ok {pd}\n")] * 3, got)
        # 기록 대상이 아닌 러너는 부르는 쪽의 환경을 그대로 받는다 — 추적하지 않는 것 · 이름 끝만 같은 추적 파일이 있는 것 · 하네스 러너 · 다른 체크아웃의 러너
        other = os.path.join(pd, "other")
        subprocess.run(["git", "clone", "-q", repo, other], capture_output=True, stdin=subprocess.DEVNULL, timeout=30)
        for k in ("side/tests/new", "tests/new"):
            os.makedirs(os.path.join(repo, k))
            shutil.copy(os.path.join(repo, "tests", "ok", "run.sh"), os.path.join(repo, k, "run.sh"))
        subprocess.run(git + ["add", "side"], capture_output=True, stdin=subprocess.DEVNULL, timeout=30)
        got = [gate(x, FZ_IMPL_ROOT=y)[2].split()[-1] for x, y in (("tests/new/run.sh", repo), ("tests/meta/run.sh", repo), (os.path.join(other, "tests/ok/run.sh"), other), ("tests/ok/run.sh", repo))]
        subprocess.run(git + ["rm", "-rqf", "--cached", "side"], capture_output=True, stdin=subprocess.DEVNULL, timeout=30)
        for k in ("side", "tests/new"):
            shutil.rmtree(os.path.join(repo, k))
        case("f1101-ineligible-runner-keeps-caller-env", got == [repo, repo, other, "none"], got)
        tree = os.path.join(pd, "tree")   # 딸린 작업 트리 — 색인이 저장소의 .git 안에 있다
        subprocess.run(git + ["worktree", "add", "-q", "--detach", tree], capture_output=True, stdin=subprocess.DEVNULL, timeout=30)
        got = [looks_target("tests/ok/run.sh", x) for x in (repo, tree, pd)]
        subprocess.run(git + ["update-index", "--index-version", "4"], capture_output=True, stdin=subprocess.DEVNULL, timeout=30)
        got.append(looks_target("tests/ok/run.sh", repo))
        subprocess.run(git + ["update-index", "--index-version", "2"], capture_output=True, stdin=subprocess.DEVNULL, timeout=30)
        with mock.patch.dict(os.environ, {"GIT_INDEX_FILE": os.path.join(pd, "other.index")}):   # git 이 쓰는 색인이 .git/index 가 아니다
            got.append(looks_target("tests/ok/run.sh", repo))
        subprocess.run(git + ["worktree", "remove", "--force", tree], capture_output=True, stdin=subprocess.DEVNULL, timeout=30)
        case("f1101-tracked-read-from-the-index-file", got == [True, True, False, False, False], got)
        far = os.path.join(pd, "far", "tests", "ok")   # `링크/..` 는 링크가 가리킨 곳의 윗폴더다 — 글자로 접으면 저장소의 같은 이름 러너를 돌린다
        os.makedirs(far)
        open(os.path.join(far, "run.sh"), "w").write(f'#!/bin/bash\necho far >> "{cnt}"\n')
        os.symlink(os.path.join(pd, "far", "tests"), os.path.join(repo, "lnk"))
        got = [gate("lnk/../tests/ok/run.sh")[0], gate("lnk/../tests/ok/run.sh")[0]]
        os.remove(os.path.join(repo, "lnk"))
        case("f1101-dotdot-after-link-runs-what-the-os-opens", got == [["far"]] * 2, got)
        got = [gate(x)[:2] for x in ("none/../tests/ok/run.sh", "a.txt/../tests/ok/run.sh", "tests/ok/run.sh/../run.sh")]   # 운영체제가 열지 못하는 경로다 — 접으면 있는 러너가 대신 통과한다
        case("f1101-dotdot-after-missing-or-file-fails", all(x[0] == [] and x[1] in (126, 127) for x in got), got)
        # 준비와 적기는 게이트의 시간 안에서만 한다 — 준비가 느린 장면(claude --version)과 적기가 느린 장면(러너가 돈 뒤의 git)
        t0 = time.monotonic()
        got = [within(9, lambda: 7), within(0.1, lambda: time.sleep(9)), within(0, lambda: 7), within(9, lambda: 1 / 0)]
        case("f1101-within-waits-only-that-long", got == [7, None, None, None] and time.monotonic() - t0 < 5, (got, time.monotonic() - t0))
        shim, took = os.path.join(pd, "shim"), []
        os.mkdir(shim)
        for k, body in (("claude", f'[ -e "{pd}/slow-claude" ] && exec sleep 25; echo 1'), ("git", f'[ -e "{pd}/slow-git" ] && exec sleep 25; exec "{shutil.which("git")}" "$@"')):
            open(os.path.join(shim, k), "w").write(f"#!/bin/bash\n{body}\n")
            os.chmod(os.path.join(shim, k), 0o755)
        for k, runner in (("claude", "ok"), ("git", "drag")):
            if k == "claude":
                open(os.path.join(pd, "slow-claude"), "w").close()
            t0 = time.monotonic()
            a = gate(f"tests/{runner}/run.sh", FZ_GATE_TIMEOUT="6", FZ_RUNNER_FRESH="1", PATH=shim + os.pathsep + os.environ["PATH"])
            took.append((a[0], a[1], time.monotonic() - t0))
            os.remove(os.path.join(pd, f"slow-{k}"))
        t0 = time.monotonic()   # 기록 폴더를 훑는 것이 느린 장면
        r = subprocess.run([sys.executable, "-B", "-c", f"import sys, time; sys.path.insert(0, {os.path.dirname(me)!r}); import run_runners as r; r._recorded = lambda *a: time.sleep(25); sys.exit(r.run_once('tests/ok/run.sh', []))"],
                           cwd=repo, env={**clean, "FZ_RUN_STATE": state, "FZ_RUNNER_CACHE": tempfile.mkdtemp(dir=pd), "FZ_GATE_TIMEOUT": "6"}, capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=60)
        took.append((["ok"] * (r.stdout == "out ok none\n"), r.returncode, time.monotonic() - t0))
        case("f1101-slow-bookkeeping-costs-no-gate-time", [x[:2] for x in took] == [(["ok"], 0), (["drag"], 0), (["ok"], 0)] and max(x[2] for x in took) < 15, took)
        # 지문은 훑는 도중에도 기한을 본다 — 폴더 하나를 연 순간 기한이 지난 장면
        import tree_key as judge
        real, seen, new = (os.scandir, judge.time), [], os.path.join(repo, "new", "in", "side")
        os.makedirs(new)
        got = []
        for _ in "12":
            seen.clear()
            os.scandir, judge.time = lambda p: seen.append(p) or real[0](p), types.SimpleNamespace(monotonic=lambda: 100.0 * len(seen))
            try:
                got.append((tree_fingerprint(repo, 50.0), len(seen)))
            finally:
                os.scandir, judge.time = real
            shutil.rmtree(os.path.join(repo, "new"), ignore_errors=True)
        case("f1101-fingerprint-stops-midway-at-deadline", got == [(None, 1)] * 2, got)
        # 지문을 재는 git 은 색인을 새로 쓰지 않는다 — 시각만 바뀐 파일은 보통의 git status 가 색인에 적는다
        index = os.path.join(repo, ".git", "index")
        os.utime(os.path.join(repo, "tests", "ok", "run.sh"), (1, 1))
        before = _bytes(index)
        case("f1101-fingerprint-leaves-index", tree_fingerprint(repo) is not None and _bytes(index) == before)
        def sh(*cmd):
            subprocess.run(git + list(cmd), capture_output=True, stdin=subprocess.DEVNULL, timeout=30)

        def lines(sep):   # 줄 끝만 다른 본문 — `text=auto` 라 색인은 같다
            open(os.path.join(repo, "README.md"), "w", newline="").write(f"한 줄{sep}두 줄{sep}")
            sh("add", "README.md")
        fps, plain = {}, os.path.join(repo, "tests", "common", "run.sh")   # 바뀐 적 없는 파일이라 git 이 말해 주지 않으면 재지 않는다
        info, sub, bad = (os.path.join(repo, x) for x in (".git/info", "sub", "tests/bad"))
        open(os.path.join(info, "exclude"), "a").write("*.pyc\n")
        open(os.path.join(info, "attributes"), "w").write("README.md text=auto\n")
        subprocess.run(["git", "init", "-q", sub], stdin=subprocess.DEVNULL, timeout=30)
        subprocess.run([*git[:2], sub, *git[3:], "commit", "-q", "--allow-empty", "-m", "s"], stdin=subprocess.DEVNULL, timeout=30)
        sh("add", "sub")
        sh("commit", "-qm", "sub")
        shutil.rmtree(bad)
        for k, change, undo in (
                ("지운 파일이 남긴 폴더", lambda: os.mkdir(bad), lambda: os.rmdir(bad)),
                ("무시 파일만 든 폴더", lambda: (os.mkdir(repo + "/tests/ig"), open(repo + "/tests/ig/x.pyc", "w").close()), lambda: shutil.rmtree(repo + "/tests/ig")),
                ("이름의 대소문자", lambda: os.rename(repo + "/README.md", repo + "/Readme.md"), lambda: os.rename(repo + "/Readme.md", repo + "/README.md")),
                ("윗폴더 이름의 대소문자", lambda: os.rename(repo + "/tests/common", repo + "/tests/Common"), lambda: os.rename(repo + "/tests/Common", repo + "/tests/common")),
                ("줄 끝", lambda: lines("\r\n"), lambda: lines("\n")),
                ("비운 서브모듈", lambda: (os.rename(sub, pd + "/sub"), os.mkdir(sub)), lambda: (os.rmdir(sub), os.rename(pd + "/sub", sub))),
                ("빈 폴더", lambda: os.makedirs(os.path.join(repo, "tests", "e", "empty")), lambda: os.removedirs(os.path.join(repo, "tests", "e", "empty"))),
                ("실행 비트 — core.fileMode=false", lambda: (subprocess.run(git + ["config", "core.fileMode", "false"]), os.chmod(plain, 0o755)),
                 lambda: (subprocess.run(git + ["config", "core.fileMode", "true"]), os.chmod(plain, 0o644)))):
            before = tree_fingerprint(repo)
            change()
            fps[k] = (tree_fingerprint(repo), before)
            undo()
            fps[k + " · 되돌림"] = (tree_fingerprint(repo) == before, True)
        case("f1101-fingerprint-sees-what-status-hides", all(a and (a != b if isinstance(a, str) else a == b) for a, b in fps.values()), fps)
        sh("checkout", "--", "tests/bad")
        # 작업 트리의 이름 바꿈(` R 새 이름 · 옛 이름`) 바로 뒤에 온 파일도 잰다. 옛 이름을 상태 줄로 읽으면 첫 글자는 이름 바꿈이고 넷째 글자부터는 폴더다
        os.rename(repo + "/RE-tests", repo + "/s.md")
        sh("add", "-N", "s.md")
        got, body = [], open(plain).read()
        for x in ("# 1\n", "# 2\n"):
            open(plain, "w").write(body + x)
            got.append(tree_fingerprint(repo))
        open(plain, "w").write(body)
        sh("reset", "-q")
        os.rename(repo + "/s.md", repo + "/RE-tests")
        case("f1101-fingerprint-reads-file-after-worktree-rename", None not in got and got[0] != got[1], got)
        inner = os.path.join(repo, "nested")
        subprocess.run(["git", "init", "-q", inner], stdin=subprocess.DEVNULL, timeout=30)
        open(os.path.join(inner, "x"), "w").write("1\n")
        got = [tree_fingerprint(repo)]
        shutil.rmtree(inner)
        os.symlink(cnt, os.path.join(repo, "outside"))
        for cmd in (["add", "outside"], ["commit", "-qm", "link"]):   # 커밋된 링크는 `git status` 에 나오지 않는다
            subprocess.run(git + cmd, capture_output=True, stdin=subprocess.DEVNULL, timeout=30)
        got += [tree_fingerprint(repo), tree_fingerprint(os.path.join(repo, "tests"))]
        subprocess.run(git + ["reset", "-q", "--hard", "HEAD~1"], capture_output=True, stdin=subprocess.DEVNULL, timeout=30)
        case("f1101-fingerprint-none-for-nested-repo-and-outside-link", got == [None] * 3 and tree_fingerprint(repo), got)
        # 결과 폴더가 없는 게이트는 지문을 재지 않는다 — 환경 지문이 부르는 `claude --version` 을 센다
        sb = os.path.join(pd, "bin")
        os.mkdir(sb)
        open(os.path.join(sb, "claude"), "w").write(f'#!/bin/bash\necho x >> "{pd}/asked"\necho 1.0\n')
        os.chmod(os.path.join(sb, "claude"), 0o755)
        asked = []
        for args, env in (([], {"FZ_RUNNER_CACHE": ""}), (["arg"], {}), ([], {})):   # 결과 폴더 없음 · 대상 아님 · 대상
            gate("tests/ok/run.sh", *args, PATH=sb + os.pathsep + os.environ["PATH"], **env)
            asked.append(os.path.exists(os.path.join(pd, "asked")))
        case("f1101-no-cache-no-fingerprint", asked == [False, False, True], asked)
        ext = os.path.join(pd, "ext.sh")
        open(ext, "w").write(f'#!/bin/bash\necho ext >> "{cnt}"\necho "ext ${{FZ_IMPL_ROOT:-none}}"\n')
        got = [gate(*x, FZ_IMPL_ROOT="/x") for x in (["tests/ok/run.sh", "arg"], ["tests/ok/run.sh", "arg"], [ext], [ext])]
        case("f1101-args-and-outside-runners-always-run", [g[0] for g in got] == [["ok"], ["ok"], ["ext"], ["ext"]] and got[2][2] == "ext /x\n", got)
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
    print(summary(a.runners, a.out_dir))
    return OK


if __name__ == "__main__":
    sys.exit(main())
