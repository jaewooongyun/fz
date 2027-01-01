#!/bin/bash
# 게이트 실행 사건 fixture — 판정기가 원장 옆 `gate-events.jsonl` 에 덧붙이는 사건 줄을 임시 원장으로 재생한다.
# 원장 본문은 그대로 두고, CHECK 를 실제로 돌린 운영 판정(기본 실행 · `--only` · `--reverify`)과 STATE 전이만 한 줄씩 남는지 동작으로 본다.
# 게이트 CHECK 는 ROOT 의 카운터 `n.<id>` 를 올리고 `t.<id>` 가 정확히 `ok` 한 줄일 때만 통과한다 — 카운터로 CHECK 가 돌았는지를 따로 본다.
#   first-pass                       새 게이트 `--only G1` PASS → check 한 줄(step · PASS · 계약 = 승인 도장 · 원장 = 정규 경로 해시 · schema · id · at 꼴)
#   fail-then-pass                   FAIL 뒤 고쳐 PASS → check 두 줄(FAIL → PASS · 같은 계약 · 다른 ID) · 강등 줄 없음(첫 FAIL 은 충족이 아니었다)
#   demote                           충족 → `--reverify` FAIL → check(reverify · FAIL) 바로 뒤 demote 한 줄 · 원장 `pending; demoted` ·
#                                    이미 미충족인 게이트가 다시 떨어지면 강등 줄 없음 · 바뀐 STATE 전이마다 state 한 줄 · 거부된 전이는 줄 없음
#   reverify-kind                    kind 는 판정기 실행 모드다 — `--only` · 기본 실행 = step, `--reverify`(`--only` 함께 포함) = reverify
#   contract-revision                승인 뒤 CHECK 를 고치면 실행 거부(exit 3 · CHECK 안 돎 · 줄 없음) → `--finalize --only` 재승인 뒤 줄의 계약이 새 도장
#   event-id-unique                  사건 ID 는 32자 16진이고, 한 번에 쓴 check · demote 쌍과 state 줄을 포함해 전부 다르다
#   session-stamped                  CLAUDE_CODE_SESSION_ID 가 있으면 session 칸(check · state 모두) · 없거나 빈 값이면 키가 없다
#   ledger-same-as-uninstrumented    같은 원장 경로 · 같은 조작을 사건 기록 함수만 비운 판정기 · 그대로인 판정기 · 사건 파일 자리가 폴더라
#                                    기록이 실패하는 판정기로 돌려 조작마다 원장 바이트 · 승인 도장 · 종료 코드 · stdout 이 같다(실패 판은 경고만 · 줄 끝의 마지막 실행 꼬리표는 뺀다 — 걸린 초는 실행마다 다르다)
#   concurrent-append                한 폴더의 원장 8개(게이트 20개씩)를 동시에 돌린다 → 160줄 · 줄마다 JSON · ID 유일 · 원장마다 게이트 20개 한 번씩
#   baseline-and-status-not-counted  `--baseline-probe`(FAIL 게이트의 진단 추적 포함 · 확정 전과 충족 뒤) · `--finalize` · `--status` · 도장 판정(MET) ·
#                                    건너뛴 게이트(ABANDON · 도구 부재) · `--discover` 는 CHECK 가 돌아도 세는 줄이 없다 — 대조로 `--only` 는 줄이 생긴다 ·
#                                    `--finalize` 는 세지 않는 표지(finalize) 한 줄만 남기고 세션이 없으면 session 키가 없다
#   finalize-session-mark            CLAUDE_CODE_SESSION_ID 가 있으면 `--finalize` 표지에 session 칸 · 게이트 · 결과 칸 없음 · 키는 정해진 집합 ·
#                                    세는 사건(check · state · demote)은 0 — 종료 훅이 이 세션이 이어 쓴 원장을 알아보는 표지(F-890)
#   unrun-recorded                   CHECK 출력에 `…: command not found` 가 있으면 통과 출력이어도 check 한 줄(step · UNRUN) · 원장 본문 그대로 · exit 0 아님
#   no-path-leak                     CHECK 가 경로를 찍고 FAIL · 강등 · 전이 · 세션까지 남겨도 사건 파일에 임시 경로 조각 · '/' 가 없고 키는 정해진 집합뿐
# 출력: 장면마다 `<장면>: PASS <설명>` 또는 `<장면>: FAIL <사유>` · 끝에 `events: PASS|FAIL` 과 돈 장면 수
#   f1430-no-output-in-events        check 줄의 새 칸은 초(수) · 종료 값(정수) · 시간 제한(참거짓)뿐이고 CHECK 가 찍은 글은 사건 파일에 없다 · demote 줄에는 붙지 않는다
#   f1430-line-by-line               출력을 파이프로 받아도 앞 게이트의 줄이 뒤 게이트가 도는 동안 나온다
#   f1430-broken-events-file         글자가 깨진 줄, 게이트 · 계약 칸이 글자가 아닌 줄, 초가 수의 범위를 벗어난 줄이 섞여도 판정이 멈추지 않고, 읽을 수 있는 줄의 초는 나온다
#   f1430-big-events-file            다른 원장의 기록이 60MB 쌓여도 `--status` 의 메모리는 그만큼 늘지 않는다
#   f1430-slow-events-skipped        기록을 읽는 시간이 다 되면 초만 빠지고 원장 판정은 그대로다
#   f1430-slow-events-not-budget     기록을 읽는 시간은 게이트의 `--budget` 을 쓰지 않는다
#   f1405-one-deadline               --budget 이 끝나면 러너를 찾는 git 도 러너 파일 읽기도 새로 시작하지 않는다(가짜 시계)
#   f1463-two-writers-keep-all       한 원장의 서로 다른 게이트 20개씩을 두 실행이 함께 재도 40개가 모두 남는다 · 남이 잠금을 쥔 동안 원장을 쓰지 않는다
#   f1463-demotion-survives          한쪽이 떨어뜨린 20개와 다른 쪽이 통과시킨 20개가 모두 남는다
# exit: 0 전건 통과 · 1 단언 실패 · 3 준비 실패(인자 · 파일 · 임시 폴더 · 단언기 고장 · 돈 장면 집합이 기대 집합과 다름)
# ⛔ 장면마다 임시 ROOT. 바깥 FZ_GATES_LEDGER · FZ_GATES_OFF · FZ_GATES_TRACE · FZ_IMPL_ROOT · CLAUDE_CODE_SESSION_ID 는 자식에게 넘기지 않는다.
# usage: run.sh [--scripts <scripts 폴더>]   (기본: 이 fixture 가 든 트리의 scripts/ — health-check 글롭이 인자 없이 부른다)
set -u
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" 2>/dev/null && pwd)"
S="$(cd "$HERE/../../../../scripts" 2>/dev/null && pwd)"
while [ $# -gt 0 ]; do
  case "$1" in
    --scripts) [ $# -ge 2 ] || { echo "SETUP --scripts 에 경로가 없다"; exit 3; }
               S="$(cd "$2" 2>/dev/null && pwd)" || { echo "SETUP --scripts 경로 없음: $2"; exit 3; }; shift 2 ;;
    *) echo "SETUP 알 수 없는 인자: $1"; exit 3 ;;
  esac
done
command -v python3 >/dev/null 2>&1 || { echo "SETUP python3 부재"; exit 3; }
[ -n "$S" ] && [ -f "$S/gate_check.py" ] || { echo "SETUP gate_check.py 없음: ${S:-?}"; exit 3; }

PYTHONDONTWRITEBYTECODE=1 python3 -B - "$S" <<'PY'
import contextlib, fcntl, hashlib, importlib.util, io, json, os, pathlib, re, shutil, subprocess, sys, tempfile, threading, time, traceback
from types import SimpleNamespace
from unittest import mock


def _crash(*exc):   # 단언기 고장은 3 — 미처리 예외의 기본 exit 1 은 '단언 실패' 와 구별되지 않는다
    traceback.print_exception(*exc)
    sys.stdout.flush()
    os._exit(3)


sys.excepthook = _crash
sys.dont_write_bytecode = True

GC = pathlib.Path(sys.argv[1]) / "gate_check.py"
PY = sys.executable
EXPECTED = ("first-pass", "fail-then-pass", "demote", "reverify-kind", "contract-revision", "event-id-unique",
            "session-stamped", "ledger-same-as-uninstrumented", "concurrent-append", "baseline-and-status-not-counted",
            "no-path-leak", "unrun-recorded", "finalize-session-mark", "f1430-no-output-in-events", "f1430-line-by-line", "f1430-broken-events-file", "f1430-big-events-file", "f1430-slow-events-skipped", "f1430-slow-events-not-budget", "f1405-one-deadline",
            "f1463-two-writers-keep-all", "f1463-demotion-survives")
EVENTS = "gate-events.jsonl"
SESSION = "CLAUDE_CODE_SESSION_ID"
ENV = {k: v for k, v in os.environ.items()
       if k not in ("FZ_GATES_LEDGER", "FZ_GATES_OFF", "FZ_GATES_TRACE", "FZ_IMPL_ROOT", SESSION)}
ENV["PYTHONDONTWRITEBYTECODE"] = "1"
KEYS = {"schema", "id", "type", "ledger", "gate", "kind", "contract", "result", "from", "to", "at", "session", "seconds", "exit", "timed_out", "reused"}
ID_RE = re.compile(r"[0-9a-f]{32}\Z")
AT_RE = re.compile(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ\Z")
GATE_LINE = re.compile(r"- \[[ x]\] ([A-Za-z0-9_.-]+):")
# 계측 없는 판 — 같은 판정기에서 사건 기록 함수만 아무것도 하지 않게 바꾸고 CLI 진입점(main) 그대로 돌린다
BARE = ("import importlib.util, sys\n"
        "spec = importlib.util.spec_from_file_location('gate_check_bare', sys.argv[1])\n"
        "m = importlib.util.module_from_spec(spec)\n"
        "spec.loader.exec_module(m)\n"
        "m.append_events = lambda *_a, **_k: None\n"
        "sys.argv = sys.argv[1:]\n"
        "sys.exit(m.main())\n")
NOTE = re.compile(r" \(마지막 실행 \d+\.\d초 · [^()\n]+\)$", re.M)   # 줄 끝의 꼬리표 — 초는 실행마다 다르다
RAN, FAILED = [], []


class Setup(Exception):
    """fixture 자신의 준비 실패 — exit 3."""


def sha12(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:12]


def flat(x):
    return " ⏎ ".join(s.strip() for s in str(x).splitlines() if s.strip())[-300:]


def gate(gid, extra="", pre=""):
    """카운터 `n.<gid>` 를 올리고 `t.<gid>` 가 정확히 `ok` 한 줄일 때만 통과하는 게이트. cwd 는 ROOT 다."""
    return (f"- [ ] {gid}: 사건 게이트 {gid}\n"
            f"  CRITERION: {gid} 를 돌릴 때마다 카운터가 오르고 t.{gid} 가 ok 면 통과한다\n"
            f"  CHECK: {pre}n=$(cat n.{gid} 2>/dev/null || echo 0); n=$((n+1)); echo $n > n.{gid}; "
            f"grep -qx ok t.{gid} && echo \"{gid} ok run=$n\"\n"
            f"  EXPECT: {gid} ok\n"
            f"{extra}"
            f"  EVIDENCE: pending\n")


def shape(r):
    """사건 한 줄의 비교 꼴 — 종류마다 뜻이 있는 칸만."""
    t = r.get("type")
    if t == "state":
        return (t, r.get("from"), r.get("to"))
    if t == "demote":
        return (t, r.get("gate"), r.get("kind"))
    return (t, r.get("gate"), r.get("kind"), r.get("result"))


def read_events(folder, marks=False):
    """(사건 dict 목록, 읽지 못한 줄 목록) — 파일이 없으면 둘 다 빈 목록. 확정 표지(type finalize)는 세는 사건이 아니라 빼고,
    `marks=True` 면 표지만 돌려준다."""
    f = folder / EVENTS
    if not f.is_file():
        return [], []
    recs, bad = [], []
    for ln in f.read_text(encoding="utf-8").splitlines():
        try:
            r = json.loads(ln)
        except ValueError:
            bad.append(ln)
            continue
        if isinstance(r, dict):
            if (r.get("type") == "finalize") == marks:
                recs.append(r)
        else:
            bad.append(ln)
    return recs, bad


class Scene:
    def __init__(self, name, desc, gates=("G1",), extra=None, tail="", pre="", finalize=True):
        self.name, self.desc, self.gates = name, desc, gates
        self.extra, self.tail, self.pre, self.finalize = extra or {}, tail, pre, finalize
        self.why = []

    def __enter__(self):
        if self.name not in EXPECTED:
            raise Setup(f"기대 집합에 없는 장면 {self.name}")
        try:
            self.r = pathlib.Path(os.path.realpath(tempfile.mkdtemp(prefix=f"gate-events.{self.name}.")))
            (self.r / "gates").mkdir()
            for g in self.gates:
                self.set(g, "ok")
            self.led = self.r / "gates" / "plan.md"
            body = "\n".join(gate(g, self.extra.get(g, ""), self.pre) for g in self.gates)
            self.led.write_text(f"# Gates: events {self.name}\nROOT: {self.r}\nSTATE: active\n"
                                f"Scope: 사건 fixture\n\n{body}{self.tail}", encoding="utf-8")
        except OSError as e:
            raise Setup(f"{self.name} 임시 원장 준비 실패: {e}")
        if self.finalize:
            rc, out = self.gc("--finalize")
            if rc != 0:
                raise Setup(f"{self.name} --finalize 실패 rc={rc} {flat(out)}")
        return self

    def __exit__(self, et, ev, tb):
        shutil.rmtree(self.r, ignore_errors=True)
        if et is None:
            RAN.append(self.name)      # 끝까지 돈 장면만 센다 — 중간 예외는 Setup(3) 으로 올라간다
            if self.why:
                FAILED.append(self.name)
                print(f"{self.name}: FAIL " + " · ".join(self.why))
            else:
                print(f"{self.name}: PASS {self.desc}")
        return False

    def need(self, ok, what, detail=""):
        if not ok:
            self.why.append(what + ("" if detail == "" else f" [{flat(detail)}]"))
        return ok

    def run(self, argv, env=None, bare=False):
        """판정기 1회 — (exit, stdout, stderr). `bare` 면 사건 기록 함수를 비운 판으로 돈다."""
        head = [PY, "-B", "-c", BARE, str(GC)] if bare else [PY, "-B", str(GC)]
        try:
            p = subprocess.run(head + list(argv), cwd=str(self.r), env=env or ENV, stdin=subprocess.DEVNULL,
                               capture_output=True, text=True, timeout=120)
        except (OSError, subprocess.TimeoutExpired) as e:
            raise Setup(f"{self.name} 판정기 실행 실패 {list(argv)}: {e}")
        return p.returncode, p.stdout, p.stderr

    def gc(self, *args, env=None):
        rc, so, se = self.run(list(args) + [str(self.led)], env=env)
        return rc, so + se

    def set(self, gid, value):
        (self.r / f"t.{gid}").write_text(value + "\n", encoding="utf-8")

    def count(self, gid="G1"):
        f = self.r / f"n.{gid}"
        return int(f.read_text(encoding="utf-8").strip()) if f.exists() else 0

    def text(self):
        return self.led.read_text(encoding="utf-8")

    def stamp(self, gid="G1"):
        cur = None
        for ln in self.text().splitlines():
            m = GATE_LINE.match(ln)
            if m:
                cur = m.group(1)
            elif cur == gid and ln.startswith("  APPROVED_ORACLE_HASH: "):
                return ln.split(": ", 1)[1].strip()
        return None

    def events(self):
        return read_events(self.led.parent)


try:
    # ── first-pass — 새 게이트의 첫 시도 통과는 check 한 줄 ─────────────────────────────────────
    with Scene("first-pass", "새 게이트 --only G1 PASS → check 한 줄(step · PASS · 계약 = 도장 · 원장 = 정규 경로 해시)") as c:
        rc, out = c.gc("--only", "G1")
        recs, bad = c.events()
        r = recs[0] if recs else {}
        c.need(rc == 0 and c.count() == 1, "--only G1 PASS · CHECK 1회", f"rc={rc} 카운터={c.count()} {out}")
        c.need(not bad and len(recs) == 1, "사건 한 줄", f"줄 {len(recs)} · 못 읽음 {len(bad)}")
        c.need(shape(r) == ("check", "G1", "step", "PASS"), "check · G1 · step · PASS", r)
        c.need(c.stamp() is not None and r.get("contract") == c.stamp(), "계약 = 승인 도장", f"{r.get('contract')} / {c.stamp()}")
        c.need(r.get("ledger") == sha12(os.path.realpath(c.led)), "원장 = 정규 경로의 sha256 앞 12자", r.get("ledger"))
        c.need(r.get("schema") == 1 and bool(ID_RE.match(str(r.get("id", "")))) and bool(AT_RE.match(str(r.get("at", "")))),
               "schema 1 · id 32자 16진 · at UTC 초", r)

    # ── fail-then-pass — 실패 뒤 통과는 서로 다른 사건 두 줄 ─────────────────────────────────────
    with Scene("fail-then-pass", "FAIL 뒤 고쳐 PASS → check 두 줄(FAIL → PASS) · 같은 계약 · 다른 ID · 강등 줄 없음") as c:
        c.set("G1", "bad")
        rc1, o1 = c.gc("--only", "G1")
        c.set("G1", "ok")
        rc2, o2 = c.gc("--only", "G1")
        recs, bad = c.events()
        c.need(rc1 == 1 and rc2 == 0 and c.count() == 2, "FAIL exit 1 → PASS exit 0 · CHECK 2회", f"rc={rc1},{rc2} 카운터={c.count()}")
        c.need(not bad and [shape(r) for r in recs] == [("check", "G1", "step", "FAIL"), ("check", "G1", "step", "PASS")],
               "check FAIL → check PASS(강등 줄 없음)", [shape(r) for r in recs])
        c.need(len(recs) == 2 and recs[0].get("contract") == recs[1].get("contract") == c.stamp(), "두 줄 모두 같은 계약(지금 도장)",
               [r.get("contract") for r in recs])
        c.need(len({r.get("id") for r in recs}) == len(recs), "두 사건의 ID 가 다르다", [r.get("id") for r in recs])

    # ── demote — 충족에서 떨어진 판정과 STATE 전이 ──────────────────────────────────────────────
    with Scene("demote", "충족 → --reverify FAIL → check 뒤 demote 한 줄 · 이미 미충족이면 없음 · 바뀐 전이마다 state 한 줄") as c:
        steps = [("--only", "G1"), ("--set-state", "ready_for_review"), "bad", ("--reverify",),
                 ("--set-state", "closed"), ("--set-state", "active"), ("--reverify",)]
        rcs, demoted = [], None
        for st in steps:
            if isinstance(st, str):
                c.set("G1", st)
                continue
            rc, out = c.gc(*st)
            rcs.append(rc)
            if st == ("--reverify",) and demoted is None:
                demoted = "EVIDENCE: pending; demoted" in c.text()
        recs, bad = c.events()
        c.need(rcs == [0, 0, 1, 1, 0, 1], "exit 순서 PASS · 전이 · 강등 FAIL · closed 거부 · 역행 · 다시 FAIL", rcs)
        c.need(demoted is True, "첫 --reverify 뒤 원장 EVIDENCE: pending; demoted")
        want = [("check", "G1", "step", "PASS"), ("state", "active", "ready_for_review"), ("check", "G1", "reverify", "FAIL"),
                ("demote", "G1", "reverify"), ("state", "ready_for_review", "active"), ("check", "G1", "reverify", "FAIL")]
        c.need(not bad and [shape(r) for r in recs] == want,
               "check PASS · state · check FAIL · demote · state(거부된 closed 없음) · check FAIL(강등 줄 없음)", [shape(r) for r in recs])
        dem = [r for r in recs if r.get("type") == "demote"]
        c.need(len(dem) == 1 and dem[0].get("contract") == c.stamp() and dem[0].get("ledger") == sha12(str(c.led)),
               "강등 줄에 계약 · 원장 식별자", dem)

    # ── reverify-kind — 실행 종류는 판정기의 실행 모드 ───────────────────────────────────────────
    with Scene("reverify-kind", "--only · 기본 실행 = step · --reverify(--only 함께 포함) = reverify — 표지를 넘기는 호출자 없음",
               ("G1", "G2")) as c:
        rcs = [c.gc(*a)[0] for a in (("--only", "G1"), (), ("--reverify",), ("--reverify", "--only", "G2"), ("--only", "G2"))]
        recs, bad = c.events()
        got = [(r.get("gate"), r.get("kind")) for r in recs]
        want = [("G1", "step"), ("G2", "step"), ("G1", "reverify"), ("G2", "reverify"), ("G2", "reverify"), ("G2", "step")]
        c.need(rcs == [0] * 5, "다섯 판정 모두 exit 0", rcs)
        c.need(not bad and got == want, "--only G1 · 기본 실행(G2 만 돎) · --reverify · --reverify --only G2 · --only G2 순 kind", got)

    # ── contract-revision — 재승인 뒤 사건은 새 계약에 묶인다 ────────────────────────────────────
    with Scene("contract-revision", "CHECK 개정 → 실행 거부(줄 없음) → --finalize --only 재승인 → 줄의 계약이 새 도장") as c:
        rc1, o1 = c.gc("--only", "G1")
        s1 = c.stamp()
        body = c.text()
        if body.count("  CHECK: n=") != 1:
            raise Setup(f"{c.name} CHECK 개정 자리를 찾지 못했다")
        c.led.write_text(body.replace("  CHECK: n=", "  CHECK: true && n="), encoding="utf-8")
        rc_bad, o_bad = c.gc("--only", "G1")
        n_bad = c.count()
        rc_fin, o_fin = c.gc("--finalize", "--only", "G1")
        s2 = c.stamp()
        rc2, o2 = c.gc("--only", "G1")
        recs, bad = c.events()
        c.need(rc1 == 0 and rc_bad == 3 and n_bad == 1, "개정 뒤 재승인 전 실행은 exit 3 · CHECK 안 돎", f"rc={rc1},{rc_bad} 카운터={n_bad} {o_bad}")
        c.need(rc_fin == 0 and rc2 == 0 and s1 is not None and s2 is not None and s1 != s2, "재승인 도장이 바뀌고 다시 PASS",
               f"rc={rc_fin},{rc2} 도장 {s1} → {s2}")
        c.need(not bad and [shape(r) for r in recs] == [("check", "G1", "step", "PASS")] * 2, "PASS 두 줄(거부된 실행은 줄 없음)",
               [shape(r) for r in recs])
        c.need([r.get("contract") for r in recs] == [s1, s2], "줄의 계약 = 그때의 승인 도장(옛 → 새)", [r.get("contract") for r in recs])

    # ── event-id-unique — 사건 ID 는 사건마다 다르다 ──────────────────────────────────────────────
    with Scene("event-id-unique", "12개 사건(check · demote 쌍 · state 포함)의 ID 가 32자 16진이고 전부 다르다", ("G1", "G2", "G3")) as c:
        c.set("G3", "bad")
        rcs = [c.gc()[0]]                                   # G1 PASS · G2 PASS · G3 FAIL
        c.set("G3", "ok")
        rcs.append(c.gc("--only", "G3")[0])                 # G3 PASS
        rcs.append(c.gc("--set-state", "ready_for_review")[0])
        c.set("G1", "bad")
        rcs.append(c.gc("--reverify")[0])                   # G1 FAIL + demote · G2 · G3 PASS
        c.set("G1", "ok")
        rcs.append(c.gc("--reverify")[0])                   # 세 게이트 PASS — 같은 게이트의 재시도도 다른 사건이다
        recs, bad = c.events()
        ids = [r.get("id") for r in recs]
        types = [r.get("type") for r in recs]
        c.need(rcs == [1, 0, 0, 1, 0], "판정 exit 순서", rcs)
        c.need(not bad and len(recs) == 12 and types.count("demote") == 1 and types.count("state") == 1,
               "사건 12줄(check 10 · demote 1 · state 1)", f"줄 {len(recs)} · {types}")
        c.need(all(ID_RE.match(str(i)) for i in ids) and len(set(ids)) == len(ids), "ID 32자 16진 · 중복 없음", ids)

    # ── session-stamped — 세션 표지는 환경에 있을 때만 ─────────────────────────────────────────
    with Scene("session-stamped", "CLAUDE_CODE_SESSION_ID 가 있으면 check · state 줄에 session · 없거나 빈 값이면 키 없음") as c:
        sid = "events-fixture-session-0001"
        with_sid = dict(ENV, **{SESSION: sid})
        rcs = [c.gc("--only", "G1", env=with_sid)[0], c.gc("--set-state", "ready_for_review", env=with_sid)[0],
               c.gc("--reverify")[0], c.gc("--reverify", env=dict(ENV, **{SESSION: ""}))[0]]
        recs, bad = c.events()
        c.need(rcs == [0] * 4, "네 판정 모두 exit 0", rcs)
        c.need(not bad and [r.get("type") for r in recs] == ["check", "state", "check", "check"], "check · state · check · check",
               [r.get("type") for r in recs])
        c.need([r.get("session") for r in recs[:2]] == [sid, sid], "세션이 있으면 두 줄 모두 session 칸", [r.get("session") for r in recs])
        c.need(len(recs) == 4 and all("session" not in r for r in recs[2:]), "세션이 없거나 빈 값이면 session 키가 없다", recs[2:])

    # ── ledger-same-as-uninstrumented — 계측 유무 · 기록 실패에도 원장 · 판정이 같다 ─────────────────
    with Scene("ledger-same-as-uninstrumented",
               "같은 원장 · 같은 조작을 기록 끈 판 · 켠 판 · 기록 실패 판으로 돌려 원장 바이트 · 도장 · exit · stdout 이 같다",
               ("G1", "G2")) as c:
        seed = c.text()
        ops = [("--only", "G1"), (), ("bad",), ("--reverify",), ("ok",), (), ("--set-state", "ready_for_review"), ("--reverify",)]

        def play(variant):
            c.led.write_text(seed, encoding="utf-8")
            for p in list(c.r.glob("n.*")) + [c.led.parent / EVENTS]:
                if p.is_dir():
                    shutil.rmtree(p)
                elif p.exists():
                    p.unlink()
            for g in c.gates:
                c.set(g, "ok")
            if variant == "broken":
                (c.led.parent / EVENTS).mkdir()            # 사건 파일 자리가 폴더 — 여는 순간 실패한다
            log, errs = [], []
            for op in ops:
                if op in (("bad",), ("ok",)):
                    c.set("G1", op[0])
                    continue
                rc, so, se = c.run(list(op) + [str(c.led)], bare=(variant == "bare"))
                log.append((op, rc, so, c.text()))
                errs.append(se)
            return log, errs

        bare, bare_err = play("bare")
        bare_events = (c.led.parent / EVENTS).exists()
        inst, inst_err = play("instrumented")
        inst_recs, inst_bad = c.events()
        broken, broken_err = play("broken")
        broken_dir = (c.led.parent / EVENTS).is_dir()
        warned = sum("사건 기록 실패" in e for e in broken_err)
        for name, other in (("켠 판", inst), ("기록 실패 판", broken)):
            for (op, rc_a, so_a, led_a), (_, rc_b, so_b, led_b) in zip(bare, other):
                label = " ".join(op) or "기본 실행"
                c.need(rc_a == rc_b, f"{name} {label}: exit 같음", f"{rc_a} / {rc_b}")
                c.need(NOTE.sub("", so_a) == NOTE.sub("", so_b) and len(NOTE.findall(so_a)) == len(NOTE.findall(so_b)), f"{name} {label}: stdout 같음", f"{so_a[-120:]} / {so_b[-120:]}")
                c.need(led_a == led_b, f"{name} {label}: 원장 바이트 같음", f"{len(led_a)}B / {len(led_b)}B")
        stamps = [[ln for ln in log[-1][3].splitlines() if ln.startswith("  APPROVED_ORACLE_HASH: ")] for log in (bare, inst, broken)]
        c.need(len(stamps[0]) == 2 and stamps[0] == stamps[1] == stamps[2], "세 판의 승인 도장 줄이 같다", stamps)
        c.need([rc for _, rc, _, _ in bare] == [0, 0, 1, 0, 0, 0], "기록 끈 판의 판정 순서(PASS · MET · 강등 · 회복 · 전이 · 재검증)",
               [rc for _, rc, _, _ in bare])
        c.need(not bare_events and not inst_bad and len(inst_recs) == 9, "끈 판은 사건 파일 없음 · 켠 판은 9줄(계측이 살아 있다)",
               f"끈 판 파일 {bare_events} · 켠 판 {len(inst_recs)}줄")
        c.need(broken_dir and warned == 6 and not any("사건 기록 실패" in e for e in inst_err + bare_err),
               "기록 실패 판은 조작 6번 모두 경고(다른 판은 없음)", f"폴더 {broken_dir} · 경고 {warned}")

    # ── concurrent-append — 같은 폴더의 동시 덧붙이기 ─────────────────────────────────────────
    with Scene("concurrent-append", "한 폴더의 원장 8개 × 게이트 20개를 동시에 → 160줄 · 줄마다 JSON · ID 유일 · 원장마다 게이트 20개 한 번씩") as c:
        n_led, n_gate = 8, 20
        ledgers = []
        for i in range(1, n_led + 1):
            p = c.r / "gates" / f"w{i}.md"
            body = "\n".join(f"- [ ] G{k}: 동시 게이트 G{k}\n  CRITERION: 바로 통과한다\n  CHECK: echo G{k}-ok-w{i}\n"
                             f"  EXPECT: G{k}-ok\n  EVIDENCE: pending\n" for k in range(1, n_gate + 1))
            p.write_text(f"# Gates: events concurrent w{i}\nROOT: {c.r}\nSTATE: active\nScope: 동시 덧붙이기\n\n{body}",
                         encoding="utf-8")
            rc, so, se = c.run(["--finalize", str(p)])
            if rc != 0:
                raise Setup(f"{c.name} w{i} --finalize 실패 rc={rc} {flat(so + se)}")
            ledgers.append(p)
        try:
            procs = [subprocess.Popen([PY, "-B", str(GC), str(p)], cwd=str(c.r), env=ENV, stdin=subprocess.DEVNULL,
                                      stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True) for p in ledgers]
            for p in procs:
                p.communicate(timeout=300)
            rcs = [p.returncode for p in procs]
        except (OSError, subprocess.TimeoutExpired) as e:
            raise Setup(f"{c.name} 동시 실행 실패: {e}")
        recs, bad = c.events()
        ids = [r.get("id") for r in recs]
        by_ledger = {}
        for r in recs:
            by_ledger.setdefault(r.get("ledger"), []).append(r.get("gate"))
        want_keys = {sha12(str(p)) for p in ledgers}
        want_gates = sorted(f"G{k}" for k in range(1, n_gate + 1))
        c.need(rcs == [0] * n_led, "여덟 판정 모두 ALL MET", rcs)
        c.need(not bad and len(recs) == n_led * n_gate, f"{n_led * n_gate}줄 · 줄마다 JSON", f"읽음 {len(recs)} · 못 읽음 {len(bad)}")
        c.need(len(set(ids)) == len(ids), "ID 중복 없음", f"{len(ids) - len(set(ids))}개 중복")
        c.need(set(by_ledger) == want_keys and all(sorted(v) == want_gates for v in by_ledger.values()),
               "원장 8개 각각 게이트 20개가 한 번씩", {k: len(v) for k, v in by_ledger.items()})

    # ── baseline-and-status-not-counted — 같은 실행 함수를 써도 기준선 · 읽기는 사건이 아니다 ──────────
    tools = "  SIDE_EFFECTS: tmp\n  TOOLS: fz-events-no-such-tool\n"
    with Scene("baseline-and-status-not-counted",
               "기준선(진단 추적 포함) · --finalize · --status · MET · ABANDON · 도구 부재 · --discover 는 줄 없음 · --only 는 줄",
               ("G1", "G2", "G3", "G4"), extra={"G1": "  SIDE_EFFECTS: tmp\n", "G2": "  SIDE_EFFECTS: tmp\n", "G3": tools,
                                                "G4": "  SIDE_EFFECTS: tmp\n"},
               tail="\nABANDON: G4 사건 fixture — 포기한 게이트는 돌지 않는다\n", finalize=False) as c:
        c.set("G2", "bad")                                   # 기준선 FAIL → 진단 추적(set -x 재실행)까지 돈다
        rc_b1, o_b1 = c.gc("--baseline-probe", "--allow-pass", "G1")
        after_baseline = (c.count("G1"), c.count("G2"), (c.led.parent / EVENTS).exists())
        rc_f, o_f = c.gc("--finalize")
        rc_s, o_s = c.gc("--status")
        quiet = (not c.events()[0], read_events(c.led.parent, marks=True)[0])
        c.set("G2", "ok")
        rc_o, o_o = c.gc("--only", "G1,G2")                  # 대조 — 운영 판정은 줄을 남긴다
        n_only = len(c.events()[0])
        rc_d, o_d = c.gc()                                   # G1 · G2 도장 판정(MET) · G3 도구 부재 · G4 포기
        rc_so, o_so = c.gc("--status", "--only", "G1")
        n_g1 = c.count("G1")
        rc_b2, o_b2 = c.gc("--baseline-probe", "--allow-pass", "G1,G2")
        rc_dc, so_dc, se_dc = c.run(["--discover", str(c.r)])
        recs, bad = c.events()
        c.need(rc_b1 == 0 and after_baseline[0] == 1 and after_baseline[1] >= 2 and "TRACE G2" in o_b1,
               "기준선이 G1 CHECK 를 돌렸고 G2 는 진단 추적까지 돌았다", f"rc={rc_b1} 카운터={after_baseline[:2]} {o_b1}")
        c.need(not after_baseline[2] and quiet[0] and len(quiet[1]) == 1 and "session" not in quiet[1][0],
               "기준선 뒤 사건 파일 없음 · --finalize · --status 뒤 세는 사건 없음 · 세션 없는 finalize 표지 한 줄",
               f"기준선 뒤 {after_baseline[2]} · status 뒤 세는 사건 없음 {quiet[0]} · 표지 {quiet[1]}")
        c.need(rc_f == 0 and rc_s == 1 and rc_o == 0 and n_only == 2, "대조 --only G1,G2 → 2줄", f"rc={rc_f},{rc_s},{rc_o} 줄 {n_only}")
        c.need(rc_d == 1 and "MET   G1" in o_d and "UNRUN G3" in o_d and "ABANDON G4" in o_d and rc_so == 0,
               "기본 실행은 MET · UNRUN · ABANDON 으로 끝났다", f"rc={rc_d},{rc_so} {o_d}")
        c.need(rc_b2 == 0 and c.count("G1") == n_g1 + 1, "충족 뒤 기준선도 CHECK 를 돌렸다", f"rc={rc_b2} 카운터 {n_g1} → {c.count('G1')}")
        c.need(rc_dc == 0, "--discover exit 0", f"rc={rc_dc} {so_dc}{se_dc}")
        c.need(not bad and [shape(r) for r in recs] == [("check", "G1", "step", "PASS"), ("check", "G2", "step", "PASS")],
               "사건은 --only 의 두 줄뿐", [shape(r) for r in recs])

    # ── finalize-session-mark — 확정도 세션 표지를 남긴다(세지 않는 줄) ──────────────────────────────
    with Scene("finalize-session-mark", "세션이 있으면 --finalize 표지 한 줄에 session · 게이트 · 결과 칸 없음 · 세는 사건 0",
               finalize=False) as c:
        sid = "events-fixture-session-0003"
        rc, out = c.gc("--finalize", env=dict(ENV, **{SESSION: sid}))
        marks, bad = read_events(c.led.parent, marks=True)
        recs, _ = c.events()
        c.need(rc == 0 and c.count() == 0, "--finalize exit 0 · CHECK 안 돎", f"rc={rc} 카운터={c.count()} {out}")
        c.need(not bad and len(marks) == 1 and marks[0].get("session") == sid and marks[0].get("ledger") == sha12(str(c.led)),
               "표지 한 줄 · session = 지금 세션 · 원장 = 정규 경로 해시", marks)
        c.need(all(set(m) <= KEYS and not ({"gate", "kind", "result", "contract"} & set(m)) for m in marks),
               "표지 키는 정해진 집합 · 게이트 · 결과 칸 없음", [sorted(m) for m in marks])
        c.need(not recs, "세는 사건(check · state · demote)은 0", [shape(r) for r in recs])

    # ── no-path-leak — 사건 파일에 경로 원문이 없다 ─────────────────────────────────────────────
    with Scene("no-path-leak", "CHECK 가 경로를 찍고 FAIL · 강등 · 전이 · 세션을 남겨도 사건 파일에 경로 조각 · '/' 없음 · 키는 정해진 집합",
               pre="pwd; ls -d \"$PWD/gates\"; ") as c:
        with_sid = dict(ENV, **{SESSION: "events-fixture-session-0002"})
        rcs = [c.gc("--only", "G1", env=with_sid)[0]]
        ev_path = any(ln.startswith("  EVIDENCE: ") and c.r.name in ln for ln in c.text().splitlines())
        rcs.append(c.gc("--set-state", "ready_for_review", env=with_sid)[0])
        c.set("G1", "bad")
        rcs.append(c.gc("--reverify", env=with_sid)[0])
        rcs.append(c.gc("--set-state", "active", env=with_sid)[0])
        raw = (c.led.parent / EVENTS).read_text(encoding="utf-8") if (c.led.parent / EVENTS).is_file() else ""
        recs, bad = c.events()
        pieces = [str(c.r), os.path.realpath(str(c.r)), str(c.led), c.r.name, tempfile.gettempdir(), os.path.expanduser("~")]
        leaked = [p for p in pieces if p and p in raw]
        c.need(rcs == [0, 0, 1, 0], "PASS · 전이 · 강등 FAIL · 역행", rcs)
        c.need(ev_path, "대조 — PASS 뒤 원장 EVIDENCE 에는 경로가 있다(CHECK 가 경로를 찍었다)")
        c.need(not bad and len(recs) == 5, "사건 5줄(check · state · check · demote · state)", [shape(r) for r in recs])
        c.need(not leaked and "/" not in raw, "사건 파일에 경로 조각 · '/' 없음", leaked or ("'/' 있음" if "/" in raw else ""))
        c.need(all(set(r) <= KEYS for r in recs), "키는 정해진 집합뿐", sorted({k for r in recs for k in r} - KEYS))
        c.need(all(r.get("ledger") == sha12(str(c.led)) for r in recs), "원장은 정규 경로의 해시로만", {r.get("ledger") for r in recs})

    # ── unrun-recorded — 셸 오류 흔적이 있는 CHECK 는 통과가 아니라 UNRUN 사건 ──────────────────────
    with Scene("unrun-recorded", "command not found 흔적 → check 한 줄(step · UNRUN) · 원장 본문 그대로 · exit 0 아님",
               pre="echo 'zzfz-tool: command not found'; ") as c:
        before = c.text()
        rc, out = c.gc("--only", "G1")
        recs, bad = c.events()
        c.need(rc != 0 and c.count() == 1, "UNRUN 은 통과가 아니다 · CHECK 1회", f"rc={rc} 카운터={c.count()} {out}")
        c.need(not bad and [shape(r) for r in recs] == [("check", "G1", "step", "UNRUN")], "check · G1 · step · UNRUN 한 줄",
               [shape(r) for r in recs])
        c.need(c.text() == before, "원장 본문 그대로(EVIDENCE pending)")

    # ── f1430-no-output-in-events — 더한 칸에 CHECK 가 찍은 글이 섞이지 않는다 ─────────────────────
    with Scene("f1430-no-output-in-events", "check 줄에 초 · 종료 값 · 시간 제한 · CHECK 가 찍은 글은 없음 · demote 줄에는 새 칸 없음", pre="echo zz-secret-word; ") as c:
        rcs = [c.gc("--only", "G1")[0]]
        c.set("G1", "bad")
        rcs.append(c.gc("--only", "G1")[0])
        recs, bad = c.events()
        raw = (c.led.parent / EVENTS).read_text(encoding="utf-8") if (c.led.parent / EVENTS).is_file() else ""
        checks = [r for r in recs if r["type"] == "check"]
        c.need(rcs == [0, 1] and [r["type"] for r in recs] == ["check", "check", "demote"] and not bad, "PASS 뒤 강등", [shape(r) for r in recs])
        c.need([(r.get("exit"), r.get("timed_out")) for r in checks] == [(0, False), (1, False)], "종료 값 · 시간 제한", checks)
        c.need(all(type(r.get("seconds")) is float and 0 <= r["seconds"] < 60 for r in checks), "초는 수다", checks)
        c.need("zz-secret-word" in c.gc("--only", "G1")[1] and "zz-secret-word" not in raw, "대조 — 찍은 글은 화면에 있고 사건 파일에 없다", raw)
        c.need(not {"seconds", "exit", "timed_out"} & set(recs[-1]), "demote 줄에는 새 칸이 없다", recs[-1])

    # ── f1430-broken-events-file — 사건 파일이 깨져도 원장 판정은 그대로다 ─────────────────────────────
    with Scene("f1430-broken-events-file", "깨진 줄은 건너뛰고 나머지로 마지막 실행을 말한다") as c:
        c.set("G1", "no")
        c.gc("--only", "G1")
        log = c.led.parent / EVENTS
        row = json.loads(log.read_text(encoding="utf-8").splitlines()[-1])
        with open(log, "ab") as fh:
            fh.write(b"\xff\xfe\n" + b"[" * 200_000 + b"\n" + json.dumps(dict(row, gate=["G1"])).encode() + b"\n" + json.dumps(dict(row, ledger="other", seconds=99.0)).encode() + b"\n")
        rc, out = c.gc("--status")
        c.need(rc == 1 and re.search(r"UNMET G1: .* \(마지막 실행 \d+\.\d초 · exit 1\)$", out, re.M) and "99.0초" not in out, "깨진 줄이 섞이면 --status 가 멈추거나 초를 잃는다", f"rc={rc} {out}")
        for took in (10 ** 400, float("nan"), -5):
            with open(log, "a", encoding="utf-8") as fh:
                fh.write(json.dumps(dict(row, seconds=took)) + "\n")
            rc, out = c.gc("--status")
            c.need(rc == 1 and re.search(r"UNMET G1: .* \(마지막 실행 exit 1 · 그 앞에 돈 시간 \d+\.\d초\)$", out, re.M), "초가 깨진 줄 뒤에 판정이 멈추거나 앞서 잰 초를 잃는다", f"rc={rc} {out}")
        log.write_bytes(json.dumps(dict(row, contract={"x": 1})).encode() + b"\n" + json.dumps(dict(row, contract="zz")).encode().replace(b"zz", b"\xff") + b"\n")
        rc, out = c.gc("--finalize")
        c.need(rc == 0, "계약 칸이 깨진 줄이 있으면 확정이 멈춘다", f"rc={rc} {flat(out)}")
        log.write_bytes(b"\xff\xfe\n" + b'{"ledger": \n' + b"".join(json.dumps(dict(row, ledger=x)).encode() + b"\n" for x in (["gone"], "gone")))
        rc, out = c.gc("--finalize")
        c.need(rc == 0 and "F-1221" in out, "이 원장의 사건이 없고 깨진 줄만 섞여도 확정이 멈추지 않고, 다른 원장의 기록은 알린다", f"rc={rc} {flat(out)}")

    # ── f1430-big-events-file — 사건 파일이 커도 판정이 그것을 통째로 담지 않는다 ─────────────────────────────
    with Scene("f1430-big-events-file", "다른 원장의 기록 60MB 가 쌓여도 --status 의 메모리는 그만큼 늘지 않는다") as c:
        c.set("G1", "no")
        c.gc("--only", "G1")
        log, peak = c.led.parent / EVENTS, []
        other = json.dumps(dict(json.loads(log.read_text(encoding="utf-8").splitlines()[-1]), ledger="other")) + "\n"
        for _ in range(2):
            p = subprocess.Popen([sys.executable, "-B", str(GC), "--status", str(c.led)], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL)
            peak.append(os.wait4(p.pid, 0)[2].ru_maxrss * (1 if sys.platform == "darwin" else 1024))
            with open(log, "a", encoding="utf-8") as fh:
                fh.write(other * (60_000_000 // len(other)))
        c.need(peak[1] - peak[0] < 30_000_000, "사건 파일을 통째로 담는다", peak)

    # ── f1430-slow-events-skipped — 종료 훅은 판정기를 20초에 끊는다 ─────────────────────────────
    with Scene("f1430-slow-events-skipped", "기록을 읽는 시간이 다 되어도 판정과 종료 값은 같고 초만 빠진다") as c:
        c.set("G1", "no")
        c.gc("--only", "G1")
        log = c.led.parent / EVENTS
        log.write_text(log.read_text(encoding="utf-8") * 5, encoding="utf-8")
        ticking = "import itertools, types; n = itertools.count(); m.LAST_RUNS_S = 2; m.time = types.SimpleNamespace(**{**vars(m.time), 'monotonic': lambda: next(n)})"   # 볼 때마다 1초 — 몇 줄 읽은 뒤에 시간이 다 된다
        full, late = c.gc("--status"), subprocess.run([PY, "-B", "-c", BARE.replace("m.append_events = lambda *_a, **_k: None", ticking), str(GC), "--status", str(c.led)],
                                                      cwd=str(c.r), env=ENV, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=120)
        c.need(NOTE.search(full[1]) and (late.returncode, late.stdout + late.stderr) == (full[0], NOTE.sub("", full[1])), "시간이 다 되면 판정이 달라지거나 초를 끝까지 읽는다", f"{full} {late.stdout}")

    # ── f1430-slow-events-not-budget — 곁 기록을 읽는 시간은 게이트의 예산이 아니다 ─────────────────────────────
    with Scene("f1430-slow-events-not-budget", "기록을 읽는 데 3초가 걸려도 4초 예산의 게이트는 돈다") as c:
        slow = "import time; m.last_runs = lambda _: time.sleep(3) or {}"
        p = subprocess.run([PY, "-B", "-c", BARE.replace("m.append_events = lambda *_a, **_k: None", slow), str(GC), "--budget", "4", str(c.led)],
                           cwd=str(c.r), env=ENV, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=120)
        c.need(p.returncode == 0 and c.count() == 1, "읽는 시간이 게이트의 예산을 쓴다", p.stdout)

    # ── f1405-one-deadline — 기한은 고르는 일 전체에 하나다 ─────────────────────────────
    with Scene("f1405-one-deadline", "예산이 끝나면 git 도 러너 읽기도 새로 시작하지 않는다", finalize=False) as c:
        spec = importlib.util.spec_from_file_location("gate_check_clock", GC)
        gc = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(gc)
        for k in "abc":
            (c.r / "tests" / k).mkdir(parents=True)
            (c.r / "tests" / k / "run.sh").write_text("true\n", encoding="utf-8")
        real = pathlib.Path.read_text

        def search(budget, git_s, read_s):
            now, asked, opened, said = [0.0], [], [], io.StringIO()

            def git(argv, **_):
                asked.append(argv[3])
                now[0] += git_s
                return SimpleNamespace(returncode=0, stdout={"HEAD": b"base", "tests": b"tests/a/run.sh\0tests/aa-gone/run.sh\0tests/b/run.sh\0tests/c/run.sh", "base": b"x.py\0"}.get(argv[-1], b""))

            def read(path, **k):
                text = real(path, **k)
                opened.append(path.parent.name)
                now[0] += read_s
                return text
            with mock.patch.object(gc, "time", SimpleNamespace(monotonic=lambda: now[0])), mock.patch.object(gc.subprocess, "run", git), mock.patch.object(pathlib.Path, "read_text", read), contextlib.redirect_stdout(said):
                try:
                    gc.model_runners(str(c.r), str(c.r), budget)
                except OSError as e:
                    said.write(type(e).__name__)
            return asked, opened, said.getvalue().strip()
        got = search(3, 2, 0)
        c.need(got == (["rev-parse", "diff"], [], "MODEL-RUNNERS none — 예산이 끝나 돌릴 러너를 찾지 못했다"), "예산이 끝난 뒤에 git 을 새로 부른다", got)
        got = search(6, 0, 3)
        c.need(got[1:] == (["a", "b"], "MODEL-RUNNERS 0 · 실패 0 · 안 돎 — 시간: tests/c · 부르지 않음: tests/a tests/b"), "예산이 끝난 뒤에 러너 파일을 더 읽거나, 모형에서 지운 러너에서 멈춘다", got)

    # ── f1430-line-by-line — 뒤 게이트가 도는 동안 앞 게이트의 줄이 나온다 ─────────────────────────────
    with Scene("f1430-line-by-line", "앞 게이트의 줄을 읽은 뒤에야 뒤 게이트를 놓아준다 — 파이프에 모아 두면 그 줄이 오지 않는다", ("G1", "G2"), finalize=False) as c:
        c.led.write_text(c.text().replace("  CHECK: n=$(cat n.G2", "  CHECK: while [ ! -e go ]; do sleep 0.1; done; n=$(cat n.G2"), encoding="utf-8")
        rc, out = c.gc("--finalize")
        if rc != 0 or "while [ ! -e go ]" not in c.text():
            raise Setup(f"{c.name} 원장 준비 실패 rc={rc} {flat(out)}")
        p = subprocess.Popen([PY, "-B", str(GC), str(c.led)], cwd=str(c.r), env=ENV, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
        seen, early = [], threading.Event()

        def read():
            for ln in p.stdout:
                seen.append(ln)
                if ln.startswith("  PASS  G1"):
                    early.set()
        t = threading.Thread(target=read, daemon=True)
        t.start()
        got = early.wait(20) and p.poll() is None
        (c.r / "go").write_text("", encoding="utf-8")
        p.wait(timeout=60)
        t.join(10)
        c.need(got, "뒤 게이트를 놓아주기 전에 앞 게이트의 줄이 왔다", "".join(seen))
        c.need(p.returncode == 0 and any(ln.startswith("  PASS  G2") for ln in seen), "둘 다 통과", "".join(seen))

    # ── f1463 — 한 원장의 서로 다른 게이트를 두 실행이 함께 잰다 ─────────────────────────────────────
    half = [[f"G{k}" for k in range(1, 21)], [f"G{k}" for k in range(21, 41)]]

    def both(c):
        ps = [subprocess.Popen([PY, "-B", str(GC), "--only", ",".join(h), str(c.led)], cwd=str(c.r), env=ENV, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True) for h in half]
        outs = [p.communicate(timeout=300)[0] for p in ps]
        boxes = dict(re.findall(r"^- \[([ x])\] (G\d+):", c.text(), re.M)[i][::-1] for i in range(40))
        return [p.returncode for p in ps], boxes, outs

    with Scene("f1463-two-writers-keep-all", "두 실행이 20개씩 함께 재도 40개가 모두 충족으로 남는다 · 남이 잠금을 쥔 동안 쓰지 않는다", (*half[0], *half[1])) as c:
        rcs, boxes, outs = both(c)
        c.need(rcs == [0, 0] and sum(v == "x" for v in boxes.values()) == 40, "40개 모두 충족", f"rc {rcs} · 충족 {sum(v == 'x' for v in boxes.values())} {outs[0][-200:]}")
        with open(f"{c.led}.lock", "a") as fh:   # 경합을 운에 맡기지 않는다 — 잠금을 쥔 채 CHECK 가 끝나기를 보고, 놓기 전까지 원장이 그대로인지 잰다
            fcntl.flock(fh, fcntl.LOCK_EX)
            c.set("G1", "bad")
            before, n = c.text(), c.count("G1")
            p = subprocess.Popen([PY, "-B", str(GC), "--only", "G1", str(c.led)], cwd=str(c.r), env=ENV, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            until = time.monotonic() + 30
            while c.count("G1") == n and time.monotonic() < until:
                time.sleep(0.05)
            time.sleep(1)
            waited = c.count("G1") == n + 1 and p.poll() is None and c.text() == before
        c.need(waited and p.wait(timeout=60) == 1 and "- [ ] G1:" in c.text(), "잠금을 놓은 뒤에야 쓴다", f"기다림 {waited} rc={p.returncode}")

    with Scene("f1463-demotion-survives", "한쪽이 떨어뜨린 20개와 다른 쪽이 통과시킨 20개가 모두 남는다", (*half[0], *half[1])) as c:
        if c.gc()[0] != 0:
            raise Setup(f"{c.name} 첫 실행이 모두 통과하지 않았다")
        for g in half[0]:
            c.set(g, "bad")
        rcs, boxes, outs = both(c)
        c.need(rcs == [1, 0] and [g for g, v in boxes.items() if v == " "] == half[0], "떨어진 20개만 미충족", f"rc {rcs} · 미충족 {[g for g, v in boxes.items() if v == ' ']}")
        c.need(c.text().count("EVIDENCE: pending; demoted") == 20, "강등 기록 20줄", c.text().count("EVIDENCE: pending; demoted"))
except Setup as e:
    print(f"SETUP {e}")
    sys.exit(3)

print()
missing, extra = sorted(set(EXPECTED) - set(RAN)), sorted(set(RAN) - set(EXPECTED))
dup = sorted({x for x in RAN if RAN.count(x) > 1})
if missing or extra or dup:
    print(f"SCENES-MISMATCH missing={','.join(missing) or '-'} extra={','.join(extra) or '-'} dup={','.join(dup) or '-'}")
print(f"events: {'FAIL' if FAILED else 'PASS'} scenes={len(RAN)}/{len(EXPECTED)} fail={len(FAILED)}")
sys.exit(3 if (missing or extra or dup) else (1 if FAILED else 0))
PY
