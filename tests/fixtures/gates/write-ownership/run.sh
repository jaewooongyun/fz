#!/bin/bash
# @slow: 셀마다 판정기를 실제로 돌려 원장이 바뀌는지 재고, 같은 명령으로 종료 훅을 다시 돌린다
# Stop 훅 소유 판정 fixture (F-377 · F-422) — 원장을 **실제로 쓰는** 판정기 호출만 한 세션은 그 원장의 소유자이고, 읽기 전용
# 호출은 소유로 승격되지 않는지 동작으로 본다. 셀마다 명령을 진짜로 실행해 원장 바이트가 바뀌는지(쓰기의 정답)를 먼저 재고,
# 같은 명령 문자열을 Bash tool_use 로 transcript 에 넣어 훅을 돌린다.
#   write   only-literal · reverify-literal · set-state-literal · default-literal · only-var-abs(`$L` 같은 명령 대입) ·
#           only-var-sourced(env 파일이 G · L 을 준다 — 명령 줄에 'gates' · 'plan.md' · 판정기 이름이 없다, F-422) ·
#           default-var-sourced(플래그 없는 기본 실행 + source) · set-state-cd(`cd …/gates` 뒤 상대명) ·
#           set-state-abbrev(`--set active` — argparse 축약 = `--set-state`) ·
#           deferred-write-before-same-name-func(함수 본문을 같은 이름 함수 정의 전에 불러 본문의 외부 tee 가 쓴다 — 본문에 뒤 함수 호출도 있다) ·
#           deferred-unknown-option-before-same-name-func(같은 꼴의 표 밖 옵션 `cp -N` — 대상을 못 뽑는 본문 쓰기 명령) ·
#           deferred-outside-name-before-same-name-func(같은 꼴의 쓰기 명령 밖 이름 `python3 -c` — 본문의 외부 python3 이 쓴다) ·
#           conditional-def-before-write(돌지 않는 `&&` 뒤의 같은 이름 정의 — 함수가 생기지 않아 뒤의 외부 tee 가 쓴다) ·
#           loop-body-source-env · if-body-source-env(루프 · 조건 몸체 안 `source`/`.` 가 G · L 을 준다 — 셸 예약어 뒤 source, F-916)
#           → 원장이 바뀌고 훅이 막는다(exit 2 · 사유에 `미충족 게이트: <원장>`)
#           source-lead-forms — 예약어(if · then · elif · else · do · while · until · time · !) · 묶음 괄호({ · () 뒤 source 를 훅 판정으로만 본다
#   read    status-literal · status-only(`--status --only`) · status-only-sourced · discover · cat-args(판정기 이름이 인자로만 지나감) ·
#           status-abbrev(`--stat` — argparse 축약 = `--status`) ·
#           source-missing-unrelated(못 읽은 source 뒤 판정기와 무관한 스크립트 — 어휘 밖 옵션) ·
#           stdin-script-args(`python3 -` 의 stdin 스크립트에 판정기 경로 · 변수를 인자로 넘김 — 판정기 호출이 아니다)
#           → 원장 불변 · 훅 통과(exit 0 · `다른 세션의 원장(막지 않음): <원장>`)
#   overblock deferred-call-later-func-overblock — 함수 본문 안 호출이 본문보다 뒤에 정의된 함수를 부른다(감싼 함수는 그 정의 뒤에 부른다) →
#           원장 불변인데 가드 P4 는 대상 미상 쓰기 · 훅은 '대상 미상 쓰기' 로 막는다(과차단 고정 — 본문보다 앞의 정의만 면제한다)
#   tilde   tilde-source-owned — `. ~/env.sh`(셀 HOME 에 실재) 뒤 `"$G" --only S1 "$L"` → 소유로 막되 '대상 미상 쓰기' 가 아니다
#   unknown only-profile-var — 원장 인자가 이 명령 · source 밖(셸 프로필)에서 온 쓰기 → 훅이 '대상 미상 쓰기' 로 전 원장 판정(차단)
#           only-sourced-gone — source 한 env 파일이 훅 전에 지워진 쓰기(`"$G"` · `"$L"` 를 못 푼다) → 같은 '대상 미상 쓰기'
#           deferred-call-undefined-unknown — 함수 본문 안 호출의 이름이 명령 어디에도 정의되지 않았다 → 같은 '대상 미상 쓰기'
#   control control-finalize — `--finalize <원장>` 리터럴(기준 훅도 소유로 본다 — 하네스가 소유를 읽는다는 대조)
#   pair    own-and-foreign — 한 세션이 원장 A 는 `--only` 로 쓰고 B 는 `--status` 로 읽기만 → A 만 막고 B 는 경고
#   session unknown-foreign-index-session · unknown-foreign-events-session — 대상 미상 쓰기로 넓힌 후보 가운데 다른 세션의 쓰기 기록(index.md
#           세션 줄 · gate-events session)만 있는 원장 → 막지 않는 목록(F-890) · unknown-session-marks-kept — 이 세션 표지가 있거나 표지가
#           아닌 원장(`모름` · 다른 원장 해시의 줄)은 후보 그대로 · 확정 표지(type finalize)는 이 세션 것만 표지로 센다 — 다른 세션의
#           확정 표지만 있는 원장도 후보 그대로(앞선 plan 세션의 확정이 '남의 원장' 근거가 되지 않는다)
#   loop    loop-guard — 소유 원장 미충족은 MAX_BLOCKS(1)회 막고 2회째 루프 방어로 통과(불변)
#   scan    scan-cache-*(12셀 · F-904) — 8MiB 이상 transcript 의 소유 판정 캐시: 덧붙인 바이트만 읽는다 · 잘림 · 교체 · 손상 · 쓰기 불가는
#           처음부터 · 반쪽 끝 줄을 이어 붙인다 · source 를 부른 명령은 그 파일의 지금 내용으로 · 뒤늦은 결과 줄 시각을 이어받는다 ·
#           훅 환경이 바뀌면 처음부터 · 세션 cwd 가 바뀌어도(셸이 PWD 를 맞춘다) 이어받고, PWD 를 부르는 줄 · cwd 없는 줄은 지금 값으로 ·
#           가드를 못 불러온 실행은 캐시를 남기지 않는다. 판정(소유 · 노트)은 새 HOME 의 전체 판독과 같아야 하고 읽은 바이트는 transcript 읽기를 감싸 잰다
#   scope   function-scope-guard-hook-agree — 같은 이름 함수 면제의 셸 범위 표(치환 · 서브셸 · 파이프라인 칸 · `&` 목록 안 정의는 밖 호출에
#           닿지 않고, 안쪽 치환 · 서브셸 · 파이프라인 칸 · `&` 명령은 앞 정의를 물려받는다 · 면제를 주는 정의는 목록 첫 명령 · 묶음 안
#           정의뿐이고 `&&` · `||` 뒤 · if · 루프 안 정의는 조건이 참이어도 면제하지 않는다 — 과차단 고정)와 함수 본문 안 호출의 정의 순서
#           표(이름과 무관하게 본문보다 앞의 정의만 함수) · 재귀 함수의 본문 안 자기 호출 행(unset · command 꼴은 외부 명령)을 가드 bash_write 와
#           훅 _bash_write_targets 에 함께 돌려 기대값 · 두 판정의 일치를 본다
#   grid    body-def-grid — 함수 본문 안 이름(쓰기 명령 표 안 · 쓰기 옵션을 든 읽기 명령 · 읽기 표 밖) × 같은 이름 정의 자리(본문 앞 · 본문 뒤
#           호출 앞 · 호출 뒤 · 없음) × 감싼 함수 호출 꼴 × 경유를 실제 bash 의 대상 바이트 변화와 가드 · 훅 판정에 견준다 — 놓침 0 · 불일치 0 ·
#           과차단 = 본문 → 정의 → 호출 칸 전부
#           conditional-def-grid — 같은 이름 정의 자리(목록 · 조건 · 루프 · 묶음) × 조건 참/거짓 × 이름 × 호출 자리 × 구분자를 실제 bash 의
#           대상 변화와 가드 · 훅 판정에 견준다 — 놓침 0 · 불일치 0 · 과차단 = 조건 자리 ∧ (정의 갈래가 돈다 ∨ 같은 갈래 안 호출) 칸 전부
#           judge-pair-large-input — 아무것도 쓰지 않는 1.1MB 명령 하나를 판정 헬퍼 judge_pair 에 넘겨 행 1개가 돌아온다(명령 목록은
#           stdin 으로 넘긴다 — argv 한 칸이면 인자 길이 상한에 걸린다)
# 기준 트리(4.44.0)는 판정기 쓰기 플래그 · 기본 실행 · 변수 경로 · source 를 쓰기로 보지 않아 write 셀이 '다른 세션의 원장' 으로
#   통과한다 → exit 1.
# ⛔ 셀 집합 대조(F-408): 실제로 돈 셀(단언 1개 이상)의 이름 · 횟수가 EXPECTED_CELLS 와 다르면 FAIL — 끝 줄 `CELLS n=<수> ran=<…>`.
# exit: 0 전건 통과 · 1 단언 실패 · 2 중첩 실행(`UNRUN:`) · 3 준비 실패(인자 · 스크립트 · 임시 폴더 · 원장 준비 · 단언기 고장)
#   ⛔ 준비 실패를 1 로 내면 '기준 스크립트 exit 1' 게이트가 결함 재현 없이 통과한다 — 그래서 3 이다(미처리 예외도 3).
# ⛔ 셀마다 임시 cwd · 임시 HOME(루프 방어 상태 파일) · 고유 session_id. 바깥 FZ_GATES_LEDGER · FZ_GATES_OFF · FZ_GATES_TRACE ·
#    FZ_GATES_HOOK_BUDGET_S 는 자식에게 넘기지 않는다 — 넘기면 바깥 원장을 판정하거나 판정을 통째로 건너뛴다.
# usage: run.sh [--scripts <scripts 폴더>]   (기본: 이 fixture 가 든 트리의 scripts/ — health-check 글롭이 인자 없이 부른다)
set -u
_py="$(python3 -c 'import sys; print(sys.executable)' 2>/dev/null)" && PATH="${_py%/*}:$PATH" && export PATH   # HOME 을 바꾸기 전에 해석기를 고정한다 — PATH 의 python3 가 HOME 을 보는 래퍼일 수 있다(F-1385)
if [ -n "${FZ_WRITE_OWNERSHIP_FIXTURE:-}" ]; then
  echo "UNRUN: 중첩 실행 — 바깥 write-ownership 이 도는 중"
  exit 2
fi
S="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../../../scripts" 2>/dev/null && pwd)"
while [ $# -gt 0 ]; do
  case "$1" in
    --scripts) [ $# -ge 2 ] || { echo "SETUP --scripts 에 경로가 없다"; exit 3; }
               S="$(cd "$2" 2>/dev/null && pwd)" || { echo "SETUP --scripts 경로 없음: $2"; exit 3; }; shift 2 ;;
    *) echo "SETUP 알 수 없는 인자: $1"; exit 3 ;;
  esac
done
command -v python3 >/dev/null 2>&1 || { echo "SETUP python3 부재"; exit 3; }
[ -n "$S" ] && [ -f "$S/gate_stop_hook.py" ] && [ -f "$S/gate_check.py" ] \
  || { echo "SETUP gate_stop_hook.py · gate_check.py 없음: ${S:-?}"; exit 3; }

FZ_WRITE_OWNERSHIP_FIXTURE=1 PYTHONDONTWRITEBYTECODE=1 python3 -B - "$S" <<'PY'
import hashlib, json, os, pathlib, shutil, subprocess, sys, tempfile, time, traceback


def _crash(*exc):   # 단언기 고장은 3 — 미처리 예외의 기본 exit 1 은 '단언 실패' 와 구별되지 않는다
    traceback.print_exception(*exc)
    sys.stdout.flush()
    os._exit(3)


sys.excepthook = _crash
sys.dont_write_bytecode = True

SCRIPTS = pathlib.Path(sys.argv[1])
GC, HOOK = SCRIPTS / "gate_check.py", SCRIPTS / "gate_stop_hook.py"
PY = sys.executable
MAX_BLOCKS = 1                    # 훅 루프 방어 계약 값 — 훅 상수를 import 하지 않는다
SCAN_MIN = 8 << 20                # 훅 캐시 문턱 계약 값(계획 S2) — 훅 상수를 import 하지 않는다
# 같은 프로세스에서 owned_ledgers 를 부르고 transcript 에서 돌려받은 바이트를 센다(감싸지 않은 읽기 메서드는 AttributeError — 조용히 덜 세지 않는다)
SCAN_CODE = r'''
import builtins, io, json, os, sys
from pathlib import Path
tp, box, real = sys.argv[2], [0], io.open
class Counted:
    def __init__(s, fh): s.fh = fh
    def n(s, d): box[0] += len(d); return d
    def __iter__(s): return s
    def __next__(s): return s.n(next(s.fh))
    def read(s, *a): return s.n(s.fh.read(*a))
    def readline(s, *a): return s.n(s.fh.readline(*a))
    def seek(s, *a): return s.fh.seek(*a)
    def tell(s): return s.fh.tell()
    def fileno(s): return s.fh.fileno()
    def close(s): return s.fh.close()
    def __enter__(s): return s
    def __exit__(s, *e): s.fh.close()
def op(f, *a, **k):
    fh = real(f, *a, **k)
    try:
        hit = os.fspath(f) == tp
    except TypeError:
        hit = False
    return Counted(fh) if hit else fh
io.open = builtins.open = op
import importlib.util
s = importlib.util.spec_from_file_location("gate_stop_hook", sys.argv[1])
m = importlib.util.module_from_spec(s)
s.loader.exec_module(m)
if os.path.exists(os.path.join(os.environ["HOME"], "tokens-down")):   # 토크나이저를 못 불러온 실행 — 코드 · env 는 그대로라 캐시 키가 같다
    m.shell_tokens = None
owned, note = m.owned_ledgers(tp, [Path(x) for x in json.loads(sys.argv[4])], Path(sys.argv[3]))
print(json.dumps({"owned": None if owned is None else sorted(str(p) for p in owned), "note": note, "read": box[0]}, ensure_ascii=False))
'''
DROP_ENV = ("FZ_GATES_LEDGER", "FZ_GATES_OFF", "FZ_GATES_TRACE", "FZ_GATES_HOOK_BUDGET_S")
G_LINE = 'G="${FZ_PLUGIN_ROOT}/scripts/gate_check.py"'   # fz-code 6.4 블록과 같은 꼴
FAIL, CHECKS, RAN = [], [], []
EXPECTED_CELLS = {
    "only-literal": 1, "reverify-literal": 1, "set-state-literal": 1, "default-literal": 1, "only-var-abs": 1,
    "only-var-sourced": 1, "default-var-sourced": 1, "set-state-cd": 1, "set-state-abbrev": 1, "write-before-same-name-func": 1,
    "status-literal": 1, "status-only": 1, "status-only-sourced": 1, "discover": 1, "cat-args": 1,
    "status-abbrev": 1, "source-missing-unrelated": 1, "stdin-script-args": 1, "tilde-source-owned": 1,
    "only-profile-var": 1, "only-sourced-gone": 1, "control-finalize": 1, "own-and-foreign": 1, "loop-guard": 1,
    "deferred-call-later-func-overblock": 1, "deferred-call-undefined-unknown": 1,
    "deferred-write-before-same-name-func": 1, "deferred-unknown-option-before-same-name-func": 1,
    "deferred-outside-name-before-same-name-func": 1, "function-scope-guard-hook-agree": 1, "body-def-grid": 1,
    "conditional-def-before-write": 1, "conditional-def-grid": 1, "judge-pair-large-input": 1,
    "for-loop-var": 1, "for-loop-prior-value": 1, "for-loop-body-reassign": 1, "for-loop-break-after-done": 1,
    "for-loop-after-done-use": 1, "for-loop-continue-unknown": 1, "for-loop-nested-unknown": 1, "for-loop-glob-unknown": 1,
    "for-loop-charclass-unknown": 1, "for-loop-brace-unknown": 1, "for-loop-source-reassign": 1, "for-loop-multiword-list-unknown": 1,
    "only-charclass-unknown": 1, "for-loop-conditional-reassign": 1, "for-loop-function-reassign": 1,
    "for-loop-plain-body-owned": 1, "for-loop-tilde-home": 1, "for-loop-then-source": 1,
    "cd-tilde-plan-doc": 1, "assign-tilde-owned": 1, "space-path-owned": 1, "redirect-unresolved-unknown": 1,
    "home-reassign-owned": 1, "quoted-pattern-not-unknown": 1,
    "for-loop-cd-inherited-unknown": 1, "for-loop-ifs-unknown": 1,
    "for-loop-option-var": 1, "for-loop-alt-expansion": 1, "for-loop-sourced-ifs-unknown": 1, "var-option-owned": 1,
    "for-loop-stateful-var": 1, "for-loop-stateful-cd": 1, "for-loop-var-head-cd": 1, "for-loop-arith-side-effect": 1,
    "for-loop-dashdash-head": 1, "for-loop-unbound-literal": 1,
    "scan-cache-append-reads-new-bytes": 1, "scan-cache-truncate-full": 1, "scan-cache-partial-line": 1,
    "scan-cache-source-current": 1, "scan-cache-corrupt-full": 1, "scan-cache-late-result": 1,
    "scan-cache-env-change": 1, "scan-cache-unwritable": 1, "scan-cache-cwd-move": 1, "scan-cache-pwd-ref": 1,
    "scan-cache-no-cwd": 1, "scan-cache-tokens-down": 1,
    "loop-body-source-env": 1, "if-body-source-env": 1, "source-lead-forms": 1,
    "unknown-foreign-index-session": 1, "unknown-foreign-events-session": 1, "unknown-session-marks-kept": 1,
}


class Setup(Exception):
    """fixture 자신의 준비 실패 — exit 3."""


def check(cell, ok, what, detail=""):
    detail = " ⏎ ".join(x.strip() for x in str(detail).splitlines() if x.strip())[-400:]     # 한 단언 = 한 줄
    print(("PASS  " if ok else "FAIL  ") + f"{cell}: {what}" + ("" if ok or not detail else f" · {detail}"))
    CHECKS.append(cell)
    if not ok:
        FAIL.append(f"{cell}: {what}")
    return ok


def ledger_text(r):
    def gate(gid, check):
        return (f"- [ ] {gid}: [Step] {gid} 구현\n  CRITERION: {gid} 완료\n  CHECK: {check}\n  EXPECT: ok\n"
                f"  CWD: {r}\n  EVIDENCE: pending\n")
    return (f"# Gates: write-ownership fixture\nROOT: {r}\nSTATE: active\nScope: 판정기 쓰기 호출의 소유\n\n"
            + gate("S1", "echo ok") + "\n" + gate("S2", "test -f impl-S2.done && echo ok") + "\n"
            + gate("S3", "test -f impl-S3.done && echo ok"))


def sha(p):
    try:
        return hashlib.sha256(p.read_bytes()).hexdigest()
    except OSError as e:
        raise Setup(f"원장 읽기 실패: {e}")


class Cell:
    """셀 하나 = 임시 cwd + 임시 HOME + 고유 세션 + 그 세션이 친 Bash 명령(transcript)."""
    n = 0

    def __init__(self, name):
        Cell.n += 1
        self.name, self.session, self.cmds = name, f"wo-{Cell.n}-{name}", []

    def __enter__(self):
        try:
            self.td = tempfile.TemporaryDirectory(prefix="fz-wo-")
            root = pathlib.Path(self.td.name).resolve()
            self.root, self.cwd, self.home, plug = root, root / "w", root / "home", root / "plugin"
            for d in (self.cwd, self.home, plug):
                d.mkdir()
            (plug / "scripts").symlink_to(SCRIPTS, target_is_directory=True)   # ${FZ_PLUGIN_ROOT}/scripts = --scripts
        except OSError as e:
            raise Setup(f"셀 준비 실패: {e}")
        self.env = {k: v for k, v in os.environ.items() if k not in DROP_ENV}
        # 세션의 Bash 명령은 그 세션 id 를 물려받는다 — 판정기가 gate-events 의 session 으로 남긴다(F-890). 바깥 세션 값을 넘기면 셀이 쓴
        # 원장이 '다른 세션의 쓰기 기록' 이 되어 대상 미상 셀이 Claude Code 안에서만 통과로 뒤집힌다
        self.env.update(HOME=str(self.home), FZ_PLUGIN_ROOT=str(plug), PYTHONDONTWRITEBYTECODE="1", CLAUDE_CODE_SESSION_ID=self.session)
        self.k0 = len(CHECKS)
        return self

    def __exit__(self, *exc):
        RAN.append((self.name, sum(1 for x in CHECKS[self.k0:] if x == self.name)))
        self.td.cleanup()

    def ledger(self, rel="TICKET-0000", seed="finalized"):
        """`cwd/rel/gates/plan.md` — seed: finalized(앞선 plan 세션이 확정) · rfr(확정 뒤 ready_for_review) · draft."""
        r = self.cwd / rel
        led = r / "gates" / "plan.md"
        try:
            led.parent.mkdir(parents=True)
            led.write_text(ledger_text(r), encoding="utf-8")
        except OSError as e:
            raise Setup(f"원장 준비 실패: {e}")
        if seed != "draft":
            # 앞선 plan 세션의 확정이다 — 지금 셀의 세션 id 로 확정하면 그 원장에 이 세션 확정 표지가 남는다(세션 id 모름 = 빈 값)
            rc, out = self.run(f"python3 -B '{GC}' --finalize '{led}'", record=False, extra={"CLAUDE_CODE_SESSION_ID": ""})
            if rc != 0:
                raise Setup(f"원장 확정 실패 rc={rc} {out[-200:]}")
        if seed == "rfr":
            t = led.read_text(encoding="utf-8")
            if "\nSTATE: active\n" not in t:
                raise Setup("STATE 줄 없음")
            led.write_text(t.replace("\nSTATE: active\n", "\nSTATE: ready_for_review\n", 1), encoding="utf-8")
        return led.resolve()

    def envfile(self, led, name="cell-env.sh", where=None):
        """원장 · 판정기 경로를 주는 env 파일(`. env.sh && …` 꼴) — 명령 줄에는 그 경로가 없다. where: 놓을 폴더(기본 셀 루트)."""
        p = (where or self.root) / name
        try:
            p.write_text(f"{G_LINE}\nexport L={led}\n", encoding="utf-8")
        except OSError as e:
            raise Setup(f"env 파일 기록 실패: {e}")
        return p

    def run(self, cmd, record=True, extra=None):
        """세션의 Bash 명령 하나 — 실제로 실행하고(record 면) transcript 에 남긴다. → (exit, 결합 출력)"""
        if record:
            self.cmds.append(cmd)
        env = dict(self.env, **(extra or {}))
        try:
            r = subprocess.run(["bash", "-c", cmd], cwd=str(self.cwd), env=env, capture_output=True,
                               stdin=subprocess.DEVNULL, timeout=120)
        except (OSError, subprocess.SubprocessError) as e:
            raise Setup(f"명령 실행 실패: {e} · {cmd[:120]}")
        return r.returncode, (r.stdout + r.stderr).decode("utf-8", "replace")

    def hook(self, session=True):
        """훅 1회 → (exit, 차단 사유 | None, stderr). session=False 면 입력에 session_id 가 없다."""
        tp = self.root / "transcript.jsonl"
        rows = [json.dumps({"type": "assistant", "message": {"content": [
            {"type": "tool_use", "name": "Bash", "input": {"command": c}}]}}, ensure_ascii=False) for c in self.cmds]
        try:
            tp.write_text("\n".join(rows) + "\n", encoding="utf-8")
        except OSError as e:
            raise Setup(f"세션 기록 실패: {e}")
        payload = {"hook_event_name": "Stop", "cwd": str(self.cwd), "session_id": self.session,
                   "transcript_path": str(tp)}
        if not session:
            del payload["session_id"]
        try:
            r = subprocess.run([PY, "-B", str(HOOK)], input=json.dumps(payload).encode(), capture_output=True,
                               env=self.env, timeout=120)
        except (OSError, subprocess.SubprocessError) as e:
            raise Setup(f"훅 실행 실패: {e}")
        err = r.stderr.decode("utf-8", "replace")
        reason = None
        for line in err.splitlines():
            if line.startswith('{"decision"'):
                try:
                    reason = json.loads(line)["reason"]
                except (ValueError, KeyError) as e:
                    raise Setup(f"차단 JSON 파싱 실패: {e} · {line[:200]}")
        return r.returncode, reason, err


def write_cell(name, seed, make_cmds):
    """원장을 실제로 쓰는 명령만 한 세션 → 원장이 바뀌고 훅이 그 원장으로 막는다."""
    with Cell(name) as c:
        led = c.ledger(seed=seed)
        before = sha(led)
        for cmd in make_cmds(c, led):
            c.run(cmd)
        check(name, sha(led) != before, "명령이 원장을 실제로 쓴다(바이트 변화 — 쓰기의 정답)", "")
        rc, reason, err = c.hook()
        check(name, rc == 2 and f"미충족 게이트: {led} — " in (reason or ""),
              "훅이 이 원장의 소유를 읽고 막는다(exit 2 · `미충족 게이트: <원장>`)", f"rc={rc} {err[-300:]}")


def read_cell(name, make_cmds):
    """읽기 전용 호출만 한 세션 → 원장 불변 · 소유가 아니다(훅 통과 · 남의 원장 경고)."""
    with Cell(name) as c:
        led = c.ledger()
        before = sha(led)
        for cmd in make_cmds(c, led):
            c.run(cmd)
        check(name, sha(led) == before, "명령이 원장을 쓰지 않는다(바이트 불변)", "")
        rc, reason, err = c.hook()
        check(name, rc == 0 and reason is None and f"다른 세션의 원장(막지 않음): {led} — " in err,
              "읽기는 소유가 아니다(exit 0 · `다른 세션의 원장(막지 않음): <원장>`)", f"rc={rc} {err[-300:]}")


def guard_bash_write(cmd, env):
    """가드 P4 판정 `bash_write(cmd)` 의 repr — 훅과 같은 쓰기 자리 판독을 쓰는 같은 트리의 가드를 따로 돌린다."""
    guard = HOOK.resolve().parent.parent / "mods" / "fz-guard" / "hooks" / "guard.py"
    if not guard.is_file():
        raise Setup(f"guard.py 없음: {guard}")
    code = ("import importlib.util, sys\ns = importlib.util.spec_from_file_location('fz_guard_sites', sys.argv[1])\n"
            "m = importlib.util.module_from_spec(s)\ns.loader.exec_module(m)\nprint(m.bash_write(sys.argv[2]))")
    try:
        r = subprocess.run([PY, "-B", "-c", code, str(guard), cmd], capture_output=True, env=env, timeout=120)
    except (OSError, subprocess.SubprocessError) as e:
        raise Setup(f"가드 실행 실패: {e}")
    if r.returncode != 0:
        raise Setup(f"가드 실행 실패 rc={r.returncode} {r.stderr.decode('utf-8', 'replace')[-200:]}")
    return r.stdout.decode("utf-8", "replace").strip()


def judge_pair(cmds, env):
    """명령마다 [가드 bash_write, 훅 _bash_write_targets(cwd `/w`)의 대상, 대상 미상 수] — 훅과 그 훅이 쓰기 자리를 빌려 오는 가드를
    한 프로세스에서 나란히 부른다(훅 실행 없이 두 판정만 견준다). 명령 목록은 stdin 의 JSON 으로 넘긴다 — 인자 길이 상한이 목록 크기를 막지 않는다."""
    guard = HOOK.resolve().parent.parent / "mods" / "fz-guard" / "hooks" / "guard.py"
    if not guard.is_file():
        raise Setup(f"guard.py 없음: {guard}")
    code = ("import importlib.util, json, sys\n"
            "def load(name, path):\n"
            "    s = importlib.util.spec_from_file_location(name, path)\n"
            "    m = importlib.util.module_from_spec(s)\n"
            "    s.loader.exec_module(m)\n"
            "    return m\n"
            "g, h = load('fz_guard_sites', sys.argv[1]), load('gate_stop_hook', sys.argv[2])\n"
            "rows = []\n"
            "for c in json.loads(sys.stdin.read()):\n"
            "    unk = []\n"
            "    rows.append([list(g.bash_write(c)), h._bash_write_targets(c, '/w', unk), len(unk)])\n"
            "print(json.dumps(rows))")
    try:
        r = subprocess.run([PY, "-B", "-c", code, str(guard), str(HOOK)], input=json.dumps(cmds).encode("utf-8"), capture_output=True,
                           env=env, timeout=120)
    except (OSError, subprocess.SubprocessError) as e:
        raise Setup(f"판정 실행 실패: {e}")
    lines = r.stdout.decode("utf-8", "replace").strip().splitlines()
    if r.returncode != 0 or not lines:
        raise Setup(f"판정 실행 실패 rc={r.returncode} {r.stderr.decode('utf-8', 'replace')[-200:]}")
    return json.loads(lines[-1])


try:
    # ── write — 원장을 쓰는 판정기 호출(F-377) ───────────────────────────────────────
    write_cell("only-literal", "finalized", lambda c, L: [f'{G_LINE}\npython3 "$G" --only S1 {L}'])
    write_cell("reverify-literal", "finalized", lambda c, L: [f'{G_LINE}\npython3 "$G" --reverify {L}'])
    write_cell("set-state-literal", "rfr", lambda c, L: [f'{G_LINE}\npython3 "$G" --set-state active {L}'])
    write_cell("default-literal", "finalized", lambda c, L: [f'{G_LINE}\npython3 "$G" {L}'])
    write_cell("only-var-abs", "finalized", lambda c, L: [f'{G_LINE}\nL={L}\npython3 "$G" --only S1 "$L"'])
    write_cell("only-var-sourced", "finalized", lambda c, L: [f'. {c.envfile(L)} && python3 "$G" --only S1 "$L"'])
    write_cell("default-var-sourced", "finalized", lambda c, L: [f'. {c.envfile(L)} && python3 "$G" "$L"'])
    # F-916 — 루프 · 조건 몸체 안에서 source 한 env 파일이 G · L 을 준다(셸 예약어 뒤 source). 루프 몸체 source 는 지원 밖 루프라 대상 미상
    #   (그 쓰기가 돌던 폴더 아래 원장 판정) · 조건 몸체는 소유로 막는다 — 둘 다 `미충족 게이트: <원장>` · exit 2
    write_cell("loop-body-source-env", "finalized", lambda c, L: [f'for S in S1; do source {c.envfile(L)}; "$G" --only $S "$L"; done'])
    write_cell("if-body-source-env", "finalized",
               lambda c, L: [(lambda e: f'if [ -f {e} ]; then . {e}; fi; "$G" --only S1 "$L"')(c.envfile(L))])
    write_cell("set-state-cd", "rfr",
               lambda c, L: [f'cd {L.parent} && python3 "${{FZ_PLUGIN_ROOT}}/scripts/gate_check.py" --set-state active plan.md'])
    write_cell("set-state-abbrev", "rfr", lambda c, L: [f'{G_LINE}\npython3 "$G" --set active {L}'])
    # 같은 이름 함수 면제는 정의 뒤 호출만이다 — 정의보다 앞선 `tee` 는 외부 명령이고 원장을 실제로 쓴다(뒤의 정의가 그 쓰기를 가리지 않는다)
    write_cell("write-before-same-name-func", "finalized", lambda c, L: [f"printf '\\n' | tee -a {L} >/dev/null; tee() {{ :; }}"])
    # 함수 본문이 같은 이름 함수의 정의보다 먼저 불리면 본문의 `tee` 도 외부 명령이다 — 같은 본문의 `g`(본문보다 뒤에 정의된 함수)도
    #   면제를 받지 않는다(감싼 함수를 그 정의 뒤에 불러 bash 는 함수를 돌리지만 판정은 쓰기 — 과차단 쪽)
    write_cell("deferred-write-before-same-name-func", "finalized",
               lambda c, L: [f"f() {{ g; printf '\\n' | tee -a {L} >/dev/null; }}; g() {{ :; }}; f; tee() {{ :; }}"])
    # 대상을 못 뽑는 쓰기 명령(표 밖 옵션 `cp -N`)도 같다 — 본문 뒤의 같은 이름 정의는 그 본문 호출을 함수로 만들지 않는다(외부 cp 가 쓴다)
    write_cell("deferred-unknown-option-before-same-name-func", "finalized",
               lambda c, L: [f"cat {L} > src.txt; echo >> src.txt; f() {{ cp -N src.txt {L}; }}; f; cp() {{ :; }}"])
    # 쓰기 명령 밖 이름(인터프리터 `python3 -c`)도 같다 — 본문 뒤의 같은 이름 정의는 본문 호출을 함수로 만들지 않는다(외부 python3 이 쓴다)
    write_cell("deferred-outside-name-before-same-name-func", "finalized",
               lambda c, L: [f"f() {{ python3 -c 'import sys; open(sys.argv[1], \"a\").write(\"\\n\")' {L}; }}; f; python3() {{ :; }}"])
    # 돌지 않는 `&&` 뒤의 같은 이름 정의는 함수를 만들지 않는다 — 뒤의 `tee` 는 외부 명령이고 원장을 실제로 쓴다(조건 안 정의는 면제 근거가 아니다)
    write_cell("conditional-def-before-write", "finalized",
               lambda c, L: [f"false && tee() {{ :; }}; printf '\\n' | tee -a {L} >/dev/null"])

    # ── read — 읽기 전용 호출은 소유로 승격되지 않는다 ─────────────────────────────────
    read_cell("status-literal", lambda c, L: [f'{G_LINE}\npython3 "$G" --status {L}'])
    read_cell("status-only", lambda c, L: [f'{G_LINE}\npython3 "$G" --status --only S1 {L}'])
    read_cell("status-only-sourced", lambda c, L: [f'. {c.envfile(L)} && python3 "$G" --status --only S1 "$L"'])
    read_cell("discover", lambda c, L: [f'{G_LINE}\npython3 "$G" --discover {c.cwd}'])
    read_cell("cat-args", lambda c, L: [f'cat "${{FZ_PLUGIN_ROOT}}/scripts/gate_check.py" {L} >/dev/null'])
    read_cell("status-abbrev", lambda c, L: [f'{G_LINE}\npython3 "$G" --stat {L}'])
    # 못 읽은 source(`~/nope.sh` 는 셀 HOME 에 없다) 뒤의 무관한 스크립트 — 옵션이 판정기 어휘 밖이라 argparse 가 거부할 꼴이다
    read_cell("source-missing-unrelated",
              lambda c, L: ['. ~/nope.sh && python3 $X/tool.py --arm B --ledger $X/l.jsonl'])
    # `python3 -` 는 stdin 의 스크립트를 돌린다 — 뒤의 판정기 경로 · `$T` 는 그 스크립트의 sys.argv 다
    read_cell("stdin-script-args",
              lambda c, L: ["P=/opt/plug; python3 - $P/scripts/gate_check.py $T <<'PY'\nimport sys\nprint(len(sys.argv))\nPY"])

    # ── overblock — 본문보다 뒤에 정의된 함수의 본문 안 호출(과차단 고정) ──────────────────────
    #    함수 본문은 불릴 때 돈다 — 감싼 함수를 g 의 정의 뒤에 부르므로 bash 는 함수 g(`:`)를 돌려 아무것도 쓰지 않는다. 판정은 이름과
    #    무관하게 본문보다 앞의 정의만 면제하므로 가드 P4 는 대상 미상 쓰기 · 훅은 원장 글자를 든 이름 미상 쓰기로 막는다
    with Cell("deferred-call-later-func-overblock") as c:
        led = c.ledger()
        before = sha(led)
        cmd = f"f() {{ g {led}; }}; g() {{ :; }}; f"
        c.run(cmd)
        check(c.name, sha(led) == before, "명령이 원장을 쓰지 않는다(바이트 불변 — 본문의 g 는 함수)", "")
        got = guard_bash_write(cmd, c.env)
        check(c.name, got == "(True, [])", "가드는 본문보다 뒤 정의를 면제하지 않는다(bash_write → (True, []) — 과차단)", got)
        rc, reason, err = c.hook()
        r = reason or ""
        check(c.name, rc == 2 and "대상 미상 쓰기" in r and f"미충족 게이트: {led} — " in r,
              "훅도 같은 명령을 '대상 미상 쓰기' 로 막는다(두 판정이 갈리지 않는다)", f"rc={rc} {err[-300:]}")

    # 같은 이름 함수 면제는 정의가 호출과 같은 셸이나 그 바깥 셸에 있을 때만이다 — `$(…)` · 백틱 · heredoc 본문 치환 · `( … )` 서브셸 ·
    #   파이프라인 칸 · `&` 목록 안 정의는 밖의 호출에 닿지 않고(괄호가 조각 경계를 넘는 꼴 포함), 안쪽 치환 · 서브셸 · 파이프라인 칸 · `&`
    #   명령은 앞에서 정의한 함수를 물려받는다. 앞 글자 길이와
    #   무관하다(`aaa…` 꼴). 명령마다 가드 P4(글자 그대로 · `build` 를 원장 꼴로 바꾼 명령)와 훅 소유 판정(원장 꼴)이 기대값과 같다
    scope_writes = ["rm -rf build; rm() { :; }",
                    "echo aaaaaaaaaaaaaaaaaaaaaaaaaa; rm -rf build; echo `rm() { :; }`",
                    "echo aaaaaaaaaaaaaaaaaaaaaaaaaa; rm -rf build; cat <<EOF\n$(rm() { :; })\nEOF",
                    'echo "$(rm() { :; })"; rm -rf build',
                    "echo `rm() { :; }`; rm -rf build",
                    "(rm() { :; }); rm -rf build",
                    "x=$(rm() { :; }; rm -rf inner); rm -rf build",
                    "(echo x; rm() { :; }); rm -rf build",
                    # 두 명령 이상 파이프라인의 칸 · `&` 로 끝난 목록은 bash 가 서브셸에서 돌린다 — 그 안 정의(묶음 · if · while · for 칸 포함)는
                    #   밖 호출에 닿지 않는다. 파이프 뒤 줄바꿈은 같은 파이프라인이다
                    "rm() { :; } | rm -rf build",
                    "rm() { :; } & wait; rm -rf build",
                    "{ rm() { :; }; } | cat; rm -rf build",
                    "if true; then rm() { :; }; fi | cat; rm -rf build",
                    "cat /dev/null | rm() { :; }; rm -rf build",
                    "touch() { :; } | cat; touch build",
                    "tee() { :; } & wait; echo x | tee -a build",
                    "while true; do rm() { :; }; break; done | cat; rm -rf build",
                    "for x in a; do rm() { :; }; done | cat; rm -rf build",
                    "{ rm() { :; } | cat; }; rm -rf build",
                    "true | { rm() { :; }; }; rm -rf build",
                    "rm() { :; } && true & wait; rm -rf build",
                    "cat /dev/null |\nrm() { :; }; rm -rf build",
                    # `&&` · `||` 뒤와 if · 루프 안 정의는 조건이 돌지 않으면 생기지 않는다 — 면제 근거가 아니다(돌지 않는 조건 · 갈래 뒤 호출은
                    #   외부 명령이 지운다). 조건이 참인 두 줄은 bash 에서는 함수가 지우지 않지만 쓰기로 읽는다(과차단 고정 행)
                    "false && rm() { :; }; rm -rf build",
                    "true || rm() { :; }; rm -rf build",
                    "if false; then rm() { :; }; fi; rm -rf build",
                    "if true; then :; else rm() { :; }; fi; rm -rf build",
                    "while false; do rm() { :; }; done; rm -rf build",
                    "true && { rm() { :; }; }; rm -rf build",
                    "false ||\nrm() { :; }; rm -rf build",
                    "true && rm() { :; }; rm -rf build",
                    "if true; then rm() { :; }; fi; rm -rf build",
                    # 함수 본문 안 호출은 이름과 무관하게(쓰기 명령 tee · rm · touch · mkdir · cp · mv · 그 밖 이름) 같은 이름 함수가 그 본문보다
                    #   앞에 정의됐을 때만 함수다 — 본문이 정의 전에 불리면 외부 명령이 쓴다. 정의 뒤에 불리는 꼴(main · helper 꼴 포함)도 쓰기로
                    #   읽는다(보수 판정 — 과차단 쪽)
                    "f() { rm -rf build; }; f; rm() { :; }",
                    "f() { rm -rf build; }; rm() { :; }; f",
                    "f() { tee -a build; }; f; tee() { :; }",
                    "f() { mkdir -m 700 build; }; f; mkdir() { :; }",
                    "f() { helper build; }; helper() { :; }; f",
                    "f() { helper build; }; f; helper() { :; }",
                    "f() { sed -i '' s/a/b/ build; }; f; sed() { :; }",
                    "f() { python3 -c x build; }; f; python3() { :; }",
                    "f() { unlink build; }; f; unlink() { :; }",
                    # 자기를 부르는 함수 — 본문 안 맨 이름 자기 호출은 함수지만 본문 쓰기는 쓰기 · 명령에 unset 이 있거나 command 로 부르면 외부 명령이다
                    "f() { rm -rf build; f; }; f", "f() { unset -f f; f build; }; f x", "f() { command f build; }; f x"]
    scope_reads = ["rm() { :; }; rm -rf build",
                   "rm() { :; }; (rm -rf build)",
                   'rm() { :; }; echo "$(rm -rf build)"',
                   "rm() { :; }; echo `rm -rf build`",
                   "rm() { :; }; echo aaaaaaaaaaaaaaaaaaaaaaaaaaaa; echo `rm -rf build`",
                   "rm() { :; }; cat <<EOF\n$(rm -rf build)\nEOF",
                   # `&&` · `||` 목록의 첫 명령 · 맨 바깥 묶음은 지금 셸에서 돈다 — 앞의 맨 바깥 정의는 뒤 파이프라인 칸 · `&` 명령이 물려받는다 ·
                   #   앞 목록이 끝나면 다음 목록의 첫 명령 자리다
                   "rm() { :; } && rm -rf build",
                   "rm() { :; } || true; rm -rf build",
                   "rm() { :; } && true | cat; rm -rf build",
                   "rm() { :; } &&\nrm -rf build",
                   "{ rm() { :; }; }; rm -rf build",
                   "true && false; rm() { :; }; rm -rf build",
                   "rm() { :; }; rm -rf build | cat",
                   "rm() { :; }; rm -rf build & wait",
                   "rm() { :; }; { rm -rf build; } | cat",
                   "tee() { :; }; echo x | tee -a build",
                   # 본문보다 앞에 정의된 같은 이름 함수는 본문 안 호출도 면제한다(쓰기 명령 · 그 밖 이름)
                   "rm() { :; }; f() { rm -rf build; }; f",
                   "helper() { :; }; f() { helper build; }; f",
                   # 본문이 읽기만인 재귀 함수 — 본문 안 자기 호출은 그 함수가 불릴 때만 돌고 그때 이름은 그 함수다(unset 없음)
                   'f() { grep -r foo build; [ -n "$1" ] && f; }; f x']
    with Cell("function-scope-guard-hook-agree") as c:
        rows = [(cmd, True) for cmd in scope_writes] + [(cmd, False) for cmd in scope_reads]
        got = judge_pair([cmd for cmd, _ in rows] + [cmd.replace("build", "gates/plan.md") for cmd, _ in rows], c.env)
        for k, (cmd, want) in enumerate(rows):
            lit, (led, targets, unk) = got[k][0], got[len(rows) + k]
            hook = bool(targets) or unk > 0
            ok = lit[0] == want and led[0] == want and hook == want and (want or (lit == [False, []] and led == [False, []]))
            check(c.name, ok, f"{'쓰기' if want else '쓰기 아님'} — 가드 · 훅 같은 판정: {cmd!r}",
                  f"가드={lit} · 가드(원장 꼴)={led} · 훅 대상={targets} · 대상 미상={unk}")

    # ── grid — 함수 본문 안 호출의 정의 순서 격자(body-def-grid) ───────────────────────────────
    #    본문 안 이름(쓰기 명령 표 안 rm · cp / 쓰기 옵션을 든 읽기 명령 sort -o · awk 리다이렉트 · find -delete / 읽기 표 밖 python3 -c ·
    #    bash -c · unlink · PATH 스텁) × 같은 이름 정의 자리(본문 앞 · 본문 뒤 호출 앞 · 호출 뒤 · 없음) × 감싼 함수 호출 꼴(`f` · `$(f)` ·
    #    `f | cat` · `true && f`) × 경유(직접 · f 가 h 를 거쳐 부름). 칸마다 실제 bash 로 대상 바이트 변화를 재고 가드 bash_write · 훅
    #    _bash_write_targets 판정과 견준다 — 실제 bash 가 쓰는 칸 = 호출 뒤 정의 · 정의 없음 · 가드 놓침 0 · 훅 놓침 0 · 두 판정 불일치 0 ·
    #    과차단(쓰지 않는데 쓰기) = 본문 → 정의 → 호출 칸 전부이고 그 밖에는 없다.
    #    만들지 않는 것: PATH · hash · alias 로 바뀌는 이름 풀이 · 호출 사이 재정의 · unset -f · eval 정의 · export -f
    grid_names = [("rm", "rm -f gates/plan.md"), ("cp", "cp src.txt gates/plan.md"),
                  ("sort", "sort -o gates/plan.md gates/plan.md"), ("awk", "awk 'BEGIN { printf \"x\" > \"gates/plan.md\" }'"),
                  ("find", "find gates -name plan.md -delete"),
                  ("python3", "python3 -c 'import sys; open(sys.argv[1], \"a\").write(\"x\")' gates/plan.md"),
                  ("bash", "bash -c 'printf x >> \"$0\"' gates/plan.md"), ("unlink", "unlink gates/plan.md"),
                  ("stubwrite", "stubwrite gates/plan.md")]
    grid_orders = {"def-body-call": "{d}; {w}; {call}", "body-def-call": "{w}; {d}; {call}", "body-call-def": "{w}; {call}; {d}",
                   "no-def": "{w}; {call}"}
    grid_calls = ["f", 'echo "$(f)"', "f | cat", "true && f"]
    grid_vias = ["f() {{ {body}; }}", "h() {{ {body}; }}; f() {{ h; }}"]
    with Cell("body-def-grid") as c:
        stub, target, src, seed = c.root / "bin" / "stubwrite", c.cwd / "gates" / "plan.md", c.cwd / "src.txt", b"b\na\n"
        try:
            stub.parent.mkdir()
            stub.write_text('#!/bin/sh\nprintf x >> "$1"\n', encoding="utf-8")
            stub.chmod(0o755)
            target.parent.mkdir()
            src.write_bytes(b"copy\n")
        except OSError as e:
            raise Setup(f"격자 준비 실패: {e}")
        path = {"PATH": f"{stub.parent}{os.pathsep}{c.env.get('PATH', '')}"}
        rows = []
        for name, body in grid_names:
            for order, shape in grid_orders.items():
                for call in grid_calls:
                    for wrap in grid_vias:
                        cmd = shape.format(d=f"{name}() {{ :; }}", w=wrap.format(body=body), call=call)
                        try:
                            target.write_bytes(seed)
                        except OSError as e:
                            raise Setup(f"격자 대상 준비 실패: {e}")
                        c.run(cmd, record=False, extra=path)
                        rows.append((cmd, order, (target.read_bytes() if target.is_file() else None) != seed))
        got = judge_pair([cmd for cmd, _, _ in rows], c.env)
        oracle, miss_g, miss_h, split, over = [], [], [], [], []
        for (cmd, order, wrote), (g, targets, unk) in zip(rows, got):
            guard, hook = bool(g[0]), bool(targets) or unk > 0
            oracle += [cmd] if wrote != (order in ("body-call-def", "no-def")) else []
            miss_g += [cmd] if wrote and not guard else []
            miss_h += [cmd] if wrote and not hook else []
            split += [cmd] if guard != hook else []
            over += [cmd] if guard and not wrote else []
        want_over = [cmd for cmd, order, _ in rows if order == "body-def-call"]
        check(c.name, not oracle, f"실제 bash 가 쓰는 칸 = 호출 뒤 정의 · 정의 없음({len(rows)}칸)", oracle[:3])
        check(c.name, not miss_g, "가드 놓침 0(실제 bash 가 쓰는 칸은 가드도 쓰기)", miss_g[:3])
        check(c.name, not miss_h, "훅 놓침 0(실제 bash 가 쓰는 칸은 훅도 대상 · 대상 미상)", miss_h[:3])
        check(c.name, not split, "가드 · 훅 판정 불일치 0", split[:3])
        check(c.name, over == want_over, f"과차단 = 본문 → 정의 → 호출 칸 전부({len(want_over)}칸) · 그 밖 0",
              f"뜻밖={[x for x in over if x not in want_over][:3]} · 빠짐={[x for x in want_over if x not in over][:3]}")

    # ── grid — 조건 · 루프 안 정의의 면제 격자(conditional-def-grid) ───────────────────────────────────
    #    같은 이름 정의 자리(`;` 단독 · `&&` 앞/뒤 · `||` 앞/뒤 · if 조건 · then · elif · else · while 조건/몸체 · until 몸체 · for 몸체(값 있음/빈
    #    목록) · 묶음 `{ }` · `&&` 뒤 묶음 · then 안 묶음) × 조건 명령 true/false × 이름(touch · rm · tee · mkdir · cp · mv · sed -i · python3 -c ·
    #    PATH 스텁) × 호출 자리(맨 바깥 뒤 · 같은 갈래 안 뒤 · 뒤의 `$(…)` · 뒤의 파이프라인 칸 · 뒤에 부른 함수 본문) × 구분자(`;` · 줄바꿈).
    #    정의 갈래는 `&&` 뒤 · then · elif · while 몸체 · for · `&&` 뒤 묶음 · then 안 묶음에서 조건이 참일 때, `||` 뒤 · else · until 몸체에서
    #    거짓일 때 돌고, 목록 첫 명령 · `;` 단독 · 묶음 · if · while 조건 목록 안 정의는 늘 돈다. while · until 몸체는 끝의 break 로 한 번만 돈다
    #    (break 가 정의 여부를 가르지 않는다). 칸마다 실제 bash 로 대상의 변화(바이트 · 생김 · 사라짐)를 재고 가드 bash_write · 훅
    #    _bash_write_targets 판정과 견준다 — 실제 bash 가 쓰는 칸 = 정의 갈래가 돌지 않은 갈래 밖 호출 · 가드 놓침 0 · 훅 놓침 0 · 두 판정
    #    불일치 0 · 과차단(쓰지 않는데 쓰기) = 조건 자리(`&&` · `||` 뒤 · if · 루프 안) ∧ (정의 갈래가 돈다 ∨ 같은 갈래 안 호출 — 갈래가 돌지
    #    않으면 그 호출도 돌지 않는다) 칸 전부이고 그 밖에는 없다.
    #    만들지 않는 것: case 갈래(가드는 if 갈래로 펴 같은 규칙 · 훅은 Unknown) · function 키워드 꼴(토크나이저 Unknown — 이미 쓰기) · eval · source ·
    #    alias 로 만든 정의 · 실행 중 값으로
    #    갈리는 조건 · break · continue · exit 로 갈리는 루프 · select · coproc · zsh 의미 · 호출돼야 생기는 본문 안 정의
    cond_names = [("touch", "touch gates/plan.md", None), ("rm", "rm -f gates/plan.md", b"b\na\n"),
                  ("tee", "echo x | tee -a gates/plan.md", b"b\na\n"), ("mkdir", "mkdir gates/plan.md", None),
                  ("cp", "cp src.txt gates/plan.md", b"b\na\n"), ("mv", "mv gates/plan.md gates/old.md", b"b\na\n"),
                  ("sed", "sed -i.bak s/a/b/ gates/plan.md", b"b\na\n"),
                  ("python3", "python3 -c 'import sys; open(sys.argv[1], \"a\").write(\"x\")' gates/plan.md", b"b\na\n"),
                  ("stubwrite", "stubwrite gates/plan.md", b"b\na\n")]
    # 자리 → (조건 자리인가, 정의 갈래가 도는 조건 명령(None = 늘 돈다), 정의 꼴, 정의 뒤 같은 갈래 안 호출 꼴)
    cond_spots = {
        "semi": (False, None, "{c}{s}{d}", "{c}{s}{d}{s}{x}"),
        "and-head": (False, None, "{d} && {c}", "{d} && {x} && {c}"),
        "or-head": (False, None, "{d} || {c}", "{d} && {x} || {c}"),
        "group": (False, None, "{c}{s}{{ {d}{s}}}", "{c}{s}{{ {d}{s}{x}{s}}}"),
        "and-tail": (True, "true", "{c} && {d}", "{c} && {d} && {x}"),
        "or-tail": (True, "false", "{c} || {d}", "{c} || {{ {d}{s}{x}{s}}}"),
        "if-cond": (True, None, "if {d}{s}{c}{s}then :{s}fi", "if {d}{s}{x}{s}{c}{s}then :{s}fi"),
        "then": (True, "true", "if {c}{s}then {d}{s}fi", "if {c}{s}then {d}{s}{x}{s}fi"),
        "elif": (True, "true", "if false{s}then :{s}elif {c}{s}then {d}{s}fi", "if false{s}then :{s}elif {c}{s}then {d}{s}{x}{s}fi"),
        "else": (True, "false", "if {c}{s}then :{s}else {d}{s}fi", "if {c}{s}then :{s}else {d}{s}{x}{s}fi"),
        "while-cond": (True, None, "while {d}{s}{c}{s}do break{s}done", "while {d}{s}{x}{s}{c}{s}do break{s}done"),
        "while-body": (True, "true", "while {c}{s}do {d}{s}break{s}done", "while {c}{s}do {d}{s}{x}{s}break{s}done"),
        "until-body": (True, "false", "until {c}{s}do {d}{s}break{s}done", "until {c}{s}do {d}{s}{x}{s}break{s}done"),
        "for-body": (True, "true", "for v in{f}{s}do {d}{s}done", "for v in{f}{s}do {d}{s}{x}{s}done"),
        "and-group": (True, "true", "{c} && {{ {d}{s}}}", "{c} && {{ {d}{s}{x}{s}}}"),
        "then-group": (True, "true", "if {c}{s}then {{ {d}{s}}}{s}fi", "if {c}{s}then {{ {d}{s}{x}{s}}}{s}fi"),
    }
    cond_calls = {"outer": "{p}{s}{x}", "branch": "{q}", "subst": '{p}{s}echo "$({x})"', "pipe": "{p}{s}{x} | cat",
                  "body": "{p}{s}g() {{ {x}{s}}}{s}g"}
    with Cell("conditional-def-grid") as c:
        stub, gates, src = c.root / "bin" / "stubwrite", c.cwd / "gates", c.cwd / "src.txt"
        target = gates / "plan.md"
        try:
            stub.parent.mkdir()
            stub.write_text('#!/bin/sh\nprintf x >> "$1"\n', encoding="utf-8")
            stub.chmod(0o755)
            src.write_bytes(b"copy\n")
        except OSError as e:
            raise Setup(f"격자 준비 실패: {e}")
        path = {"PATH": f"{stub.parent}{os.pathsep}{c.env.get('PATH', '')}"}

        def state():
            return ("dir", b"") if target.is_dir() else ("file", target.read_bytes()) if target.is_file() else (None, b"")
        rows = []
        for name, call_text, seed in cond_names:
            for spot, (cond, on, plain, branch) in cond_spots.items():
                for cv in ("true", "false"):
                    for call, shape in cond_calls.items():
                        for s in ("; ", "\n"):
                            kw = dict(c=cv, d=f"{name}() {{ :; }}", s=s, x=call_text, f=" a" if cv == "true" else "")
                            cmd = shape.format(p=plain.format(**kw), q=branch.format(**kw), s=s, x=call_text)
                            try:
                                shutil.rmtree(gates, ignore_errors=True)
                                gates.mkdir()
                                if seed is not None:
                                    target.write_bytes(seed)
                                before = state()
                            except OSError as e:
                                raise Setup(f"격자 대상 준비 실패: {e}")
                            c.run(cmd, record=False, extra=path)
                            runs = on is None or cv == on
                            rows.append((cmd, cond, call != "branch" and not runs, state() != before))
        got = judge_pair([cmd for cmd, _, _, _ in rows], c.env)
        oracle, miss_g, miss_h, split, over, want_over = [], [], [], [], [], []
        for (cmd, cond, exp, wrote), (g, targets, unk) in zip(rows, got):
            guard, hook = bool(g[0]), bool(targets) or unk > 0
            oracle += [cmd] if wrote != exp else []
            miss_g += [cmd] if wrote and not guard else []
            miss_h += [cmd] if wrote and not hook else []
            split += [cmd] if guard != hook else []
            over += [cmd] if guard and not wrote else []
            want_over += [cmd] if cond and not exp else []
        check(c.name, not oracle, f"실제 bash 가 쓰는 칸 = 정의 갈래가 돌지 않은 갈래 밖 호출({len(rows)}칸)", oracle[:3])
        check(c.name, not miss_g, "가드 놓침 0(실제 bash 가 쓰는 칸은 가드도 쓰기)", miss_g[:3])
        check(c.name, not miss_h, "훅 놓침 0(실제 bash 가 쓰는 칸은 훅도 대상 · 대상 미상)", miss_h[:3])
        check(c.name, not split, "가드 · 훅 판정 불일치 0", split[:3])
        extra, lack = sorted(set(over) - set(want_over)), sorted(set(want_over) - set(over))
        check(c.name, over == want_over,
              f"과차단 = 조건 자리 ∧ (정의 갈래가 돈다 ∨ 같은 갈래 안 호출) 칸 전부({len(want_over)}칸) · 그 밖 0", f"뜻밖={extra[:3]} · 빠짐={lack[:3]}")

    # ── judge-pair-large-input — 판정 헬퍼는 명령 목록을 stdin 으로 받는다(인자 길이 상한이 목록 크기를 막지 않는다) ──────
    #    아무것도 쓰지 않는 1.1MB 명령 하나 — argv 한 칸이면 Linux 인자 하나 128KiB · macOS 인자 전체 약 1MiB 상한에 걸려 판정 실행이 실패한다.
    with Cell("judge-pair-large-input") as c:
        try:
            got = judge_pair([": " + "x" * 1_100_000], c.env)
        except Setup as e:
            got = f"Setup {e}"
        check(c.name, isinstance(got, list) and len(got) == 1, "1.1MB 명령 하나 → 판정 행 1개(목록은 stdin — 인자 길이 상한 밖)", str(got)[:300])

    # ── source-lead-forms — 명령 자리를 여는 셸 예약어 · 묶음 괄호 뒤의 source(F-916) — 선필터 · 조각 판독이 같은 집합을 본다 ──────
    #    예약어마다 env 파일(G · L)을 source 한 뒤의 판정기 쓰기 → 훅 _bash_write_targets 가 원장을 대상으로 푼다(대상 미상 0). 루프 몸체 source 는
    #    지원 밖 루프라 대상 0 · 대상 미상 1 이상(fail-closed). 명령은 돌리지 않는다(판정만 — `until` 꼴은 실제로 돌면 끝나지 않는다)
    with Cell("source-lead-forms") as c:
        led = c.ledger()
        e = c.envfile(led)
        w = '"$G" --only S1 "$L"'
        forms = {"then": f"if [ -f {e} ]; then . {e}; fi; {w}", "else": f"if false; then :; else . {e}; fi; {w}",
                 "elif": f"if false; then :; elif . {e}; then :; fi; {w}", "if": f"if . {e}; then {w}; fi",
                 "while": f"while . {e}; do {w}; break; done", "until": f"until . {e}; do :; done; {w}",
                 "time": f"time . {e}; {w}", "!": f"! . {e}; {w}", "{": f"{{ . {e}; {w}; }}", "(": f"( . {e} && {w} )",
                 "do": f"while true; do source {e}; {w}; break; done"}
        try:
            got = dict(zip(forms, judge_pair(list(forms.values()), c.env)))
        except Setup as ex:
            got = {"setup": str(ex)}
        bad = [k for k in forms if not (isinstance(got.get(k), list) and got[k][1] == [str(led)] and got[k][2] == 0)]
        check(c.name, not bad, f"예약어 · 괄호 뒤 source 뒤의 쓰기 → 원장이 대상 · 대상 미상 0 ({len(forms)}꼴)", f"어긋남={[(k, got.get(k)) for k in bad][:3]}")
        loop = judge_pair([f"for S in S1; do source {e}; {w}; done"], c.env)[0]
        check(c.name, loop[1] == [] and loop[2] >= 1, "루프 몸체 source(지원 밖 루프) → 대상 0 · 대상 미상 1 이상(fail-closed)", loop)

    # ── tilde — `~` 로 source 한 env 파일이 실재하면 그 대입으로 푼다(소유 · '대상 미상' 아님) ───────────
    with Cell("tilde-source-owned") as c:
        led = c.ledger()
        before = sha(led)
        c.envfile(led, where=c.home)
        c.run('. ~/cell-env.sh && python3 "$G" --only S1 "$L"')
        check(c.name, sha(led) != before, "명령이 원장을 실제로 쓴다(env 파일은 셀 HOME 의 `~/cell-env.sh`)", "")
        rc, reason, err = c.hook()
        r = reason or ""
        check(c.name, rc == 2 and f"미충족 게이트: {led} — " in r, "훅이 이 원장의 소유를 읽고 막는다(exit 2 · `미충족 게이트: <원장>`)",
              f"rc={rc} {err[-300:]}")
        check(c.name, "대상 미상 쓰기" not in err, "`~` source 를 풀었으므로 '대상 미상 쓰기' 가 아니다", err[-300:])

    # ── unknown — 원장 인자를 풀 수 없는 쓰기 → 전 원장 판정(fail-closed) ───────────────────
    with Cell("only-profile-var") as c:
        led = c.ledger()
        before = sha(led)
        c.run(f'{G_LINE}\npython3 "$G" --only S1 "$LEDGER_FROM_PROFILE"', extra={"LEDGER_FROM_PROFILE": str(led)})
        check(c.name, sha(led) != before, "명령이 원장을 실제로 쓴다(값은 셸 프로필 변수 — 명령 · source 밖)", "")
        rc, reason, err = c.hook()
        r = reason or ""
        check(c.name, rc == 2 and "대상 미상 쓰기" in r and f"미충족 게이트: {led} — " in r,
              "원장 인자를 못 푼 쓰기는 '다른 세션의 원장' 이 아니다 — '대상 미상 쓰기' 로 전 원장 판정 · 차단",
              f"rc={rc} {err[-300:]}")
        check(c.name, "FZ_GATES_LEDGER" in r, "사유에 범위를 좁히는 출구(FZ_GATES_LEDGER)", r[-300:])

    with Cell("only-sourced-gone") as c:
        led = c.ledger()
        before = sha(led)
        envf = c.envfile(led)
        c.run(f'. {envf} && python3 "$G" --only S1 "$L"')
        check(c.name, sha(led) != before, "명령이 원장을 실제로 쓴다(env 파일이 G · L 을 준다)", "")
        try:
            envf.unlink()                                  # 세션이 끝나기 전에 임시 env 파일을 지웠다
        except OSError as e:
            raise Setup(f"env 파일 삭제 실패: {e}")
        rc, reason, err = c.hook()
        r = reason or ""
        check(c.name, rc == 2 and "대상 미상 쓰기" in r and f"미충족 게이트: {led} — " in r,
              "source 한 파일이 사라져 못 푼 쓰기도 '다른 세션의 원장' 이 아니다 — '대상 미상 쓰기' · 차단", f"rc={rc} {err[-300:]}")

    # 본문 안 호출이라도 명령 어디에도 정의되지 않은 이름은 읽기 표 밖 명령이다 — 무엇을 쓰는지 모른다(fail-closed 그대로)
    with Cell("deferred-call-undefined-unknown") as c:
        led = c.ledger()
        before = sha(led)
        c.run(f"f() {{ nosuchcmd {led}; }}; f")
        check(c.name, sha(led) == before, "명령이 원장을 쓰지 않는다(없는 명령 — 훅은 그 이름이 무엇을 하는지 모른다)", "")
        rc, reason, err = c.hook()
        r = reason or ""
        check(c.name, rc == 2 and "대상 미상 쓰기" in r and f"미충족 게이트: {led} — " in r,
              "정의 없는 이름의 본문 호출은 이름 미상 쓰기다 — '대상 미상 쓰기' · 차단", f"rc={rc} {err[-300:]}")

    # ── control — 기준 훅도 소유로 보는 꼴(하네스가 소유를 읽는다는 대조) ─────────────────────
    with Cell("control-finalize") as c:
        led = c.ledger(seed="draft")
        before = sha(led)
        c.run(f'{G_LINE}\npython3 "$G" --finalize {led}')
        check(c.name, sha(led) != before, "--finalize 가 원장을 쓴다", "")
        rc, reason, err = c.hook()
        check(c.name, rc == 2 and f"미충족 게이트: {led} — " in (reason or ""), "`--finalize <원장>` 리터럴 → 차단",
              f"rc={rc} {err[-300:]}")

    # ── pair — 한 세션 안에서 쓴 원장만 소유, 읽은 원장은 남의 원장 ───────────────────────
    with Cell("own-and-foreign") as c:
        a = c.ledger("A-own")
        b = c.ledger("B-read")
        c.run(f'{G_LINE}\npython3 "$G" --only S1 {a}')
        c.run(f'{G_LINE}\npython3 "$G" --status --only S1 {b}')
        rc, reason, err = c.hook()
        r = reason or ""
        check(c.name, rc == 2 and f"미충족 게이트: {a} — " in r, "쓴 원장 A 로 막는다", f"rc={rc} {err[-300:]}")
        check(c.name, f"미충족 게이트: {b} — " not in r and f"다른 세션의 원장(막지 않음): {b} — " in r,
              "읽기만 한 원장 B 는 소유가 아니다(경고만)", r[-300:])

    # ── session — 대상 미상 쓰기로 넓힌 후보에서 다른 세션의 쓰기 기록만 있는 원장을 뺀다(F-890) ─────────────────
    #    이 세션은 원장 인자를 못 푸는 쓰기(셸 프로필 변수)로 A 를 쓴다 — 셀 cwd 아래 원장이 전부 후보다. O 는 같은 루트에서 다른 세션이 쓰는 원장이다.
    #    표지 = O 폴더 index.md 의 `세션:` 줄 · O 옆 gate-events 의 session(판정기가 CLAUDE_CODE_SESSION_ID 로 남긴다)
    other_sid = "other-session-f890"
    unknown_write = f'{G_LINE}\npython3 "$G" --only S1 "$LEDGER_FROM_PROFILE"'

    def events_rows(led):
        p = led.with_name("gate-events.jsonl")
        try:
            return [json.loads(x) for x in p.read_text(encoding="utf-8").splitlines() if x.strip()] if p.is_file() else []
        except (OSError, ValueError) as e:
            raise Setup(f"gate-events 읽기 실패: {e}")

    def index_md(led, sid):
        try:
            (led.parent.parent / "index.md").write_text(f"# {led.parent.parent.name} Context Index\n세션: {sid}\n\n## Active Phase: code\n",
                                                        encoding="utf-8")
        except OSError as e:
            raise Setup(f"index.md 기록 실패: {e}")

    def lhash(p):   # 판정기 append_events 의 `ledger` — 정규 경로의 sha256 앞 12자
        return hashlib.sha256(str(p).encode("utf-8")).hexdigest()[:12]

    with Cell("unknown-foreign-index-session") as c:
        a, o = c.ledger("A-own"), c.ledger("O-other")
        index_md(o, other_sid)
        c.run(unknown_write, extra={"LEDGER_FROM_PROFILE": str(a)})
        check(c.name, not any(x.get("session") for x in events_rows(o)) and any(x.get("session") == c.session for x in events_rows(a)),
              "준비: O 의 표지는 index.md 세션 줄뿐(gate-events 에 session 줄 없음) · A 옆 gate-events 는 이 세션 줄", "")
        rc, reason, err = c.hook()
        r = reason or ""
        check(c.name, rc == 2 and f"미충족 게이트: {a} — " in r and "대상 미상 쓰기" in r,
              "이 세션이 대상 미상 쓰기로 쓴 A 는 그대로 막는다", f"rc={rc} {err[-300:]}")
        check(c.name, f"미충족 게이트: {o} — " not in r and f"다른 세션의 원장(막지 않음): {o} — " in r and "다른 세션의 쓰기 기록" in r,
              "index.md 세션 줄이 다른 세션인 O 는 후보에서 빠져 막지 않는 목록(다른 세션의 원장)으로 간다", r[-400:])
        rc2, reason2, err2 = c.hook(session=False)
        check(c.name, rc2 == 2 and f"미충족 게이트: {o} — " in (reason2 or ""),
              "훅 입력에 session_id 가 없으면 빼지 않는다(이 세션을 모른다 — 지금처럼 후보)", f"rc={rc2} {err2[-300:]}")

    # F-890 관측 그대로 — 이 세션 원장은 전부 충족인데, 같은 루트에서 다른 세션이 그 뒤 쓴 미충족 원장이 종료를 막았다
    with Cell("unknown-foreign-events-session") as c:
        a, o = c.ledger("A-own"), c.ledger("O-other")
        try:
            for g in ("S2", "S3"):
                (a.parent.parent / f"impl-{g}.done").write_text("x", encoding="utf-8")   # A 의 CHECK 가 통과할 자리
        except OSError as e:
            raise Setup(f"구현 표지 기록 실패: {e}")
        c.run(f'{G_LINE}\npython3 "$G" "$LEDGER_FROM_PROFILE"', extra={"LEDGER_FROM_PROFILE": str(a)})   # 기본 실행(전 게이트) — 대상 미상 쓰기
        rc_a, out_a = c.run(f"python3 -B '{GC}' --status '{a}'", record=False)
        before = sha(o)
        c.run(f'{G_LINE}\npython3 "$G" --only S1 {o}', record=False, extra={"CLAUDE_CODE_SESSION_ID": other_sid})   # 다른 세션이 그 뒤 O 를 쓴다
        rows = events_rows(o)
        check(c.name, rc_a == 0 and sha(o) != before and not (o.parent.parent / "index.md").exists()
              and any(x.get("session") == other_sid and x.get("ledger") == lhash(o) for x in rows) and all(x.get("session") != c.session for x in rows),
              "준비: A 충족(--status exit 0) · 다른 세션의 판정기 쓰기가 O 를 바꾸고 O 옆 gate-events 에 그 세션(O 경로 해시) 줄만 남긴다 · index.md 없음",
              f"rc_a={rc_a} {out_a[-200:]} rows={rows[:2]}")
        rc, reason, err = c.hook()
        check(c.name, rc == 0 and reason is None and f"다른 세션의 원장(막지 않음): {o} — " in err and "다른 세션의 쓰기 기록" in err,
              "gate-events session 이 다른 세션인 O 로 막지 않는다(exit 0 · `다른 세션의 원장(막지 않음): O`)", f"rc={rc} {err[-400:]}")

    # 표지가 이 세션을 포함하거나(index.md 이 세션 · 다른 세션 index.md + 이 세션 gate-events 줄 — 이어 쓴 원장) 표지가 아니면(`세션: 모름` ·
    #   같은 폴더 다른 원장 해시의 다른 세션 줄) 후보 그대로다. K-shared 의 이 세션 판정기 쓰기는 transcript 에 남기지 않는다 — 직접 소유가
    #   아니라 대상 미상 후보 안에서 '이 세션 기록이 있으면 남긴다' 를 본다
    with Cell("unknown-session-marks-kept") as c:
        a = c.ledger("A-own")
        k_moreum, k_own, k_shared, k_hash = (c.ledger(n) for n in ("K-moreum", "K-own-index", "K-shared", "K-other-hash"))
        # 확정 표지: K-fin-own = 다른 세션 index.md + 이 세션 확정 표지만(확정으로만 이어 쓴 원장) · K-fin-other = 다른 세션 확정 표지만(남의 근거 아님)
        k_fin_own, k_fin_other = c.ledger("K-fin-own", seed="draft"), c.ledger("K-fin-other", seed="draft")
        index_md(k_fin_own, other_sid)
        rc_fo, _ = c.run(f"python3 -B '{GC}' --finalize '{k_fin_own}'", record=False)
        rc_ft, _ = c.run(f"python3 -B '{GC}' --finalize '{k_fin_other}'", record=False, extra={"CLAUDE_CODE_SESSION_ID": other_sid})
        if rc_fo or rc_ft:
            raise Setup(f"확정 표지 준비 실패 rc={rc_fo},{rc_ft}")
        index_md(k_moreum, "모름")
        index_md(k_own, c.session)
        index_md(k_shared, other_sid)
        c.run(f'{G_LINE}\npython3 "$G" --only S1 {k_shared}', record=False)
        alt = k_hash.with_name("alt.md")
        try:
            alt.write_text(k_hash.read_text(encoding="utf-8"), encoding="utf-8")
        except OSError as e:
            raise Setup(f"alt 원장 기록 실패: {e}")
        c.run(f'{G_LINE}\npython3 "$G" --only S1 {alt}', record=False, extra={"CLAUDE_CODE_SESSION_ID": other_sid})
        c.run(unknown_write, extra={"LEDGER_FROM_PROFILE": str(a)})
        hrows, srows = events_rows(k_hash), events_rows(k_shared)
        check(c.name, any(x.get("session") == other_sid and x.get("ledger") == lhash(alt.resolve()) for x in hrows)
              and not any(x.get("ledger") == lhash(k_hash) and x.get("session") for x in hrows) and any(x.get("session") == c.session for x in srows),
              "준비: K-other-hash 옆 gate-events 에 다른 원장(alt.md) 해시의 다른 세션 줄만 · K-shared 옆에 이 세션 줄", (hrows[:1], srows[:1]))
        rc, reason, err = c.hook()
        r = reason or ""
        fin = [(x.get("type"), x.get("session")) for x in events_rows(k_fin_own) + events_rows(k_fin_other)]
        check(c.name, fin == [("finalize", c.session), ("finalize", other_sid)],
              "준비: K-fin-own 옆엔 이 세션 확정 표지 · K-fin-other 옆엔 다른 세션 확정 표지 한 줄씩", fin)
        missing = [str(k) for k in (a, k_moreum, k_own, k_shared, k_hash, k_fin_own, k_fin_other) if f"미충족 게이트: {k} — " not in r]
        check(c.name, rc == 2 and not missing and "다른 세션의 쓰기 기록" not in err,
              "이 세션 표지가 있거나 표지가 아닌 원장 여섯(확정 표지 둘 포함) + A 는 전부 막는다(빼지 않는다)", f"빠짐={missing} rc={rc} {err[-300:]}")

    # ── for — 루프 변수로 넘긴 원장 인자(F-457) ─────────────────────────────────────────
    #    A(· B) 는 세션이 루프로 쓰고, C 는 남의 미충족 원장이다. 푼 경우 C 는 '막지 않음' 이어야 하고(전 원장 판정이면 C 가 막는다),
    #    못 푸는 꼴(break · done 뒤 · continue · 중첩 · glob)은 '대상 미상'(fail-closed) 이어야 한다
    def for_cell(name, make_cmd, owned=None, unknown=False, never=None):
        with Cell(name) as c:
            a, b, cl = c.ledger("A-own"), c.ledger("B-own"), c.ledger("C-foreign")
            c.run(make_cmd(a, b, cl, c))
            rc, reason, err = c.hook()
            r = reason or ""
            if owned is not None:
                want = [{"a": a, "b": b}[k] for k in owned]
                check(name, rc == 2 and all(f"미충족 게이트: {x} — " in r for x in want) and "대상 미상 쓰기" not in err
                      and f"미충족 게이트: {cl} — " not in r,
                      f"루프 값 {owned} 를 소유로 · 대상 미상 0 · 남의 C 는 막지 않는다", f"rc={rc} {err[-300:]}")
            if unknown:
                check(name, rc == 2 and "대상 미상 쓰기" in err, "푸는 법을 모르는 꼴은 '대상 미상 쓰기'(fail-closed)", f"rc={rc} {err[-300:]}")
            if never:
                check(name, never(a, b, cl, r, err), "실제로 쓰지 않은 원장으로 오귀속하지 않는다", f"rc={rc} {err[-300:]}")

    for_cell("for-loop-var", lambda a, b, cl, c: f'{G_LINE}\nfor X in {a} {b}; do python3 "$G" --only S1 "$X"; done', owned="ab")
    for_cell("for-loop-prior-value", lambda a, b, cl, c: f'{G_LINE}\nX={cl}; for X in {a}; do python3 "$G" --only S1 "$X"; done', owned="a")
    # 몸체 재대입 — 셸은 A 를 쓴다. A 소유이거나 대상 미상이면 맞다(C 로 오귀속만 아니면 — GPT r2 #2)
    for_cell("for-loop-body-reassign", lambda a, b, cl, c: f'{G_LINE}\nfor X in {cl}; do X={a}; python3 "$G" --only S1 "$X"; done',
             never=lambda a, b, cl, r, err: "대상 미상 쓰기" in err or (f"미충족 게이트: {a} — " in r and f"미충족 게이트: {cl} — " not in r))
    for_cell("for-loop-break-after-done",
             lambda a, b, cl, c: f'{G_LINE}\nX={cl}; for X in {a} {b}; do break; done; python3 "$G" --only S1 "$X"', unknown=True)
    for_cell("for-loop-after-done-use", lambda a, b, cl, c: f'{G_LINE}\nfor X in {a}; do echo; done; python3 "$G" --only S1 "$X"', unknown=True)
    for_cell("for-loop-continue-unknown",
             lambda a, b, cl, c: f'{G_LINE}\nfor X in {a}; do continue; python3 "$G" --only S1 "$X"; done', unknown=True)
    for_cell("for-loop-nested-unknown",
             lambda a, b, cl, c: f'{G_LINE}\nfor X in {a}; do for Y in z; do python3 "$G" --only S1 "$X"; done; done', unknown=True)
    for_cell("for-loop-glob-unknown",
             lambda a, b, cl, c: f'{G_LINE}\nfor X in {c.cwd}/A-*/gates/plan.md; do python3 "$G" --only S1 "$X"; done', unknown=True)
    # GPT check P2 — 글자 그대로 바인딩하면 어떤 원장과도 안 맞아 소유가 비고 '대상 미상' 도 안 뜬다(fail-open)
    for_cell("for-loop-charclass-unknown",
             lambda a, b, cl, c: f'{G_LINE}\nfor X in {c.cwd}/[A]-own/gates/plan.md; do python3 "$G" --only S1 "$X"; done', unknown=True)
    for_cell("for-loop-brace-unknown",
             lambda a, b, cl, c: f'{G_LINE}\nfor X in {c.cwd}/{{A,B}}-own/gates/plan.md; do python3 "$G" --only S1 "$X"; done', unknown=True)
    for_cell("only-charclass-unknown", lambda a, b, cl, c: f'{G_LINE}\npython3 "$G" --only S1 {c.cwd}/[A]-own/gates/plan.md', unknown=True)
    # 몸체가 source 한 파일이 루프 변수를 바꾸면 셸은 B 를 쓴다 — 루프 값 A 로 오귀속하지 않는다(B 소유이거나 대상 미상)
    for_cell("for-loop-source-reassign",
             lambda a, b, cl, c: f"{G_LINE}\nprintf 'X=%s\\n' {b} > {c.cwd}/x.env; for X in {a}; do . {c.cwd}/x.env; "
                                 f'python3 "$G" --only S1 "$X"; done',
             never=lambda a, b, cl, r, err: "대상 미상 쓰기" in err or (f"미충족 게이트: {b} — " in r and f"미충족 게이트: {a} — " not in r))
    # 따옴표 목록 — ASSIGN_RE 는 첫 단어만 잡는다. 셸은 A · B 를 돈다 → 잘린 값을 목록으로 믿지 않고 대상 미상
    for_cell("for-loop-multiword-list-unknown",
             lambda a, b, cl, c: f'{G_LINE}\nLIST="{a} {b}"; for X in $LIST; do python3 "$G" --only S1 "$X"; done', unknown=True)
    # GPT check 후속 P1 — 조각이 `then X=` 로 시작하는 재대입 · 함수 안 재대입도 셸은 B 를 쓴다(A 로 오귀속 금지)
    not_a = lambda a, b, cl, r, err: "대상 미상 쓰기" in err or (f"미충족 게이트: {b} — " in r and f"미충족 게이트: {a} — " not in r)  # noqa: E731
    for_cell("for-loop-conditional-reassign",
             lambda a, b, cl, c: f'{G_LINE}\nfor X in {a}; do if true; then X={b}; fi; python3 "$G" --only S1 "$X"; done', never=not_a)
    for_cell("for-loop-function-reassign",
             lambda a, b, cl, c: f'{G_LINE}\nf() {{ X={b}; }}; for X in {a}; do f; python3 "$G" --only S1 "$X"; done', never=not_a)
    # 허용 목록(F-458) — 평범한 몸체는 여전히 소유로 푼다(양성 대조: 허용 목록을 더 조이다 지원 꼴을 미상으로 떨어뜨리면 FAIL)
    for_cell("for-loop-plain-body-owned",
             lambda a, b, cl, c: f'{G_LINE}\nfor X in {a}; do echo x; python3 "$G" --only S1 "$X"; done', owned="a")
    # `~` 는 셸처럼 훅의 HOME 으로 푼다(GPT check 후속 2 는 '미상' 으로 막았고, 그 뒤 실 transcript 에서 과차단 · 소유 놓침이 나왔다)
    def home_cell(name, cmd, check_fn, what):
        with Cell(name) as c:
            a, cl = c.ledger("A-own"), c.ledger("C-foreign")
            c.env["HOME"] = str(c.cwd)                 # ~ = cwd — 셸과 훅이 같은 HOME
            c.run(cmd(a, cl, c))
            rc, reason, err = c.hook()
            check(name, check_fn(a, cl, rc, reason or "", err), what, f"rc={rc} {err[-300:]}")
    owned_a = lambda a, cl, rc, r, err: (rc == 2 and f"미충족 게이트: {a} — " in r and "대상 미상 쓰기" not in err  # noqa: E731
                                         and f"미충족 게이트: {cl} — " not in r)
    home_cell("for-loop-tilde-home", lambda a, cl, c: f'{G_LINE}\nfor X in ~/A-own/gates/plan.md; do python3 "$G" --only S1 "$X"; done',
              owned_a, "루프 값 `~/…` 를 HOME 으로 풀어 A 소유 · 대상 미상 0")
    home_cell("assign-tilde-owned", lambda a, cl, c: f'{G_LINE}\nW=~/A-own; python3 "$G" --only S1 "$W/gates/plan.md"',
              owned_a, "`W=~/…` 대입을 HOME 으로 풀어 A 소유(실 transcript 에서 본 꼴)")
    home_cell("cd-tilde-plan-doc", lambda a, cl, c: f'{G_LINE}\nmkdir -p ~/doc; cd ~/doc && printf x > a.md && cp a.md plan.md',
              lambda a, cl, rc, r, err: rc == 0 and "대상 미상 쓰기" not in err,
              "`cd ~/…` 뒤 원장 아닌 plan.md 복사는 대상 미상이 아니다(실 transcript 에서 본 꼴 — 과차단 금지)")
    with Cell("space-path-owned") as c:                 # 리뷰 R6 — 따옴표로 묶은 공백 든 원장 경로
        a, cl = c.ledger("A own"), c.ledger("C-foreign")
        c.run(f'{G_LINE}\npython3 "$G" --only S1 "{a}"')
        rc, reason, err = c.hook()
        check("space-path-owned", owned_a(a, cl, rc, reason or "", err), "공백 든 원장 경로를 소유로 · 대상 미상 0", f"rc={rc} {err[-300:]}")
    with Cell("home-reassign-owned") as c:              # 명령이 HOME 을 바꾸면 `~` 는 그 값이다(훅의 HOME 이 아니다)
        a, cl = c.ledger("A-own"), c.ledger("C-foreign")
        c.run(f'{G_LINE}\nHOME={str(a).rsplit("/gates/", 1)[0]}; python3 "$G" --only S1 ~/gates/plan.md')
        rc, reason, err = c.hook()
        check("home-reassign-owned", owned_a(a, cl, rc, reason or "", err), "명령이 대입한 HOME 으로 `~` 를 풀어 A 소유", f"rc={rc} {err[-300:]}")
    with Cell("quoted-pattern-not-unknown") as c:       # 따옴표 안 리다이렉트는 데이터(검색 패턴) — 대상 미상으로 올리지 않는다
        a, cl = c.ledger("A-own"), c.ledger("C-foreign")
        c.run('grep -n \'cat > "$F/gates/plan.md"\' README.md 2>/dev/null; true')
        rc, reason, err = c.hook()
        check("quoted-pattern-not-unknown", rc == 0 and "대상 미상 쓰기" not in err, "검색 패턴 속 `cat >` 는 쓰기가 아니다 — 남의 C 에 안 막힌다",
              f"rc={rc} {err[-300:]}")
    with Cell("redirect-unresolved-unknown") as c:      # 리다이렉트 대상도 허용 목록 — 못 푼 경로는 소유 아님이 아니라 미상
        a, cl = c.ledger("A-own"), c.ledger("C-foreign")
        c.run(f'printf "x\\n" >> "$NOPE_UNSET/gates/plan.md" 2>/dev/null; true')
        rc, reason, err = c.hook()
        check("redirect-unresolved-unknown", rc == 2 and "대상 미상 쓰기" in err, "못 푼 리다이렉트 대상 → 대상 미상(fail-closed)",
              f"rc={rc} {err[-300:]}")
    for_cell("for-loop-then-source",
             lambda a, b, cl, c: f"{G_LINE}\nprintf 'X=%s\\n' {b} > {c.cwd}/x.env; for X in {a}; do if true; then . {c.cwd}/x.env; fi; "
                                 f'python3 "$G" --only S1 "$X"; done', never=not_a)
    # GPT check 후속 3 — 허용 목록은 `cd` 접두(명령 밖 변수)를 붙인 최종 경로에 걸고, IFS 를 바꾼 명령의 루프는 미상이다
    for_cell("for-loop-cd-inherited-unknown",
             lambda a, b, cl, c: f'{G_LINE}\ncd "$WORK"; for X in A-own/gates/plan.md; do python3 "$G" --only S1 "$X"; done', unknown=True)
    for_cell("for-loop-ifs-unknown",
             lambda a, b, cl, c: f'{G_LINE}\nIFS=:; LIST={a}:{b}; for X in $LIST; do python3 "$G" --only S1 "$X"; done', unknown=True)
    # GPT check 후속 4 — 루프 변수가 옵션 자리 · `${X:+…}` 대체 값 · source 한 파일의 IFS. 셸이 쓴 원장(A · B)을 남의 것으로 보지 않는다
    for_cell("for-loop-option-var",
             lambda a, b, cl, c: f'{G_LINE}\nfor OPT in --reverify; do python3 "$G" "$OPT" {a}; done',
             never=lambda a, b, cl, r, err: "대상 미상 쓰기" in err or f"미충족 게이트: {a} — " in r)
    for_cell("for-loop-alt-expansion",
             lambda a, b, cl, c: f'{G_LINE}\nfor X in {a}; do python3 "$G" --only S1 "${{X:+{b}}}"; done', never=not_a)
    # 확장 뒤 인자 가르기 — 변수로 들어온 옵션은 옵션 자리에서 읽히고 원장 A 를 소유로 푼다(양성)
    for_cell("var-option-owned", lambda a, b, cl, c: f'{G_LINE}\nO=--only; python3 "$G" "$O" S1 {a}', owned="a")
    # GPT check 후속 5 — 몸체가 다른 변수 · 작업 폴더를 바꾸면 반복마다 원장이 다르다(셸은 A · B 둘 다 쓴다)
    both = lambda a, b, cl, r, err: "대상 미상 쓰기" in err or (f"미충족 게이트: {a} — " in r and f"미충족 게이트: {b} — " in r)  # noqa: E731
    top = lambda p: str(p).rsplit("/gates/", 1)[0]  # noqa: E731
    for_cell("for-loop-stateful-var",
             lambda a, b, cl, c: f'{G_LINE}\nD={top(a)}; for X in gates/plan.md gates/plan.md; do python3 "$G" --only S1 "$D/$X"; D={top(b)}; done',
             never=both)
    for_cell("for-loop-stateful-cd",
             lambda a, b, cl, c: f'{G_LINE}\ncd {top(a)}; for X in gates/plan.md gates/plan.md; do python3 "$G" --only S1 "$X"; cd {top(b)}; done',
             never=both)
    # 리뷰 R2 — 명령 머리가 변수(`"$C"` = cd)면 무엇을 부르는지 모른다 · 산술 확장은 인자 자리에서 변수를 바꾼다
    for_cell("for-loop-var-head-cd",
             lambda a, b, cl, c: f'{G_LINE}\nC=cd; cd {top(a)}; for X in gates/plan.md gates/plan.md; do python3 "$G" --only S1 "$X"; "$C" {top(b)}; done',
             never=both)
    # GPT validate 잔여 — `command --` 뒤 변수 머리 · 지원 밖 루프 안에서 루프 변수를 안 쓰는 상대 경로(반복마다 폴더가 다르다)
    for_cell("for-loop-dashdash-head",
             lambda a, b, cl, c: f'{G_LINE}\nC=cd; cd {top(a)}; for X in gates/plan.md gates/plan.md; do python3 "$G" --only S1 "$X"; command -- "$C" {top(b)}; done',
             never=both)
    for_cell("for-loop-unbound-literal",
             lambda a, b, cl, c: f'{G_LINE}\ncd {top(a)}; for i in 1 2; do python3 "$G" --only S1 gates/plan.md; cd {top(b)}; done',
             never=both)
    with Cell("for-loop-arith-side-effect") as c:
        t1, t2 = c.ledger("T1-own"), c.ledger("T2-own")
        c.run(f'{G_LINE}\nD=1; for X in gates/plan.md gates/plan.md; do python3 "$G" --only S1 "{c.cwd}/T$D-own/$X"; : "$((D+=1))"; done')
        rc, reason, err = c.hook()
        r = reason or ""
        check("for-loop-arith-side-effect", "대상 미상 쓰기" in err or (f"미충족 게이트: {t1} — " in r and f"미충족 게이트: {t2} — " in r),
              "산술 확장이 반복마다 원장(T1 · T2)을 바꾼다 — T1 로만 보지 않는다", f"rc={rc} {err[-300:]}")
    for_cell("for-loop-sourced-ifs-unknown",
             lambda a, b, cl, c: f"{G_LINE}\nprintf '%s=:\\nLIST=%s:%s\\n' I''FS {a} {b} > {c.cwd}/i.env; . {c.cwd}/i.env; "
                                 f'for X in $LIST; do python3 "$G" --only S1 "$X"; done', unknown=True)

    # ── loop — 루프 방어 불변 ───────────────────────────────────────────────────────────
    with Cell("loop-guard") as c:
        led = c.ledger()
        c.run(f'{G_LINE}\npython3 "$G" --only S1 {led}')
        shots = [c.hook() for _ in range(MAX_BLOCKS + 1)]
        rcs = [s[0] for s in shots]
        check(c.name, rcs == [2] * MAX_BLOCKS + [0], f"{MAX_BLOCKS}회 막고 {MAX_BLOCKS + 1}회째 루프 방어 통과", rcs)
        check(c.name, "회 막았다" in shots[-1][2], "마지막 통과는 루프 방어 진단", shots[-1][2][-200:])
    # ── scan-cache — 소유 판정 증분 캐시(F-904) ───────────────────────────────────────────
    # 캐시 판독 결과는 새 HOME 의 전체 판독과 같아야 하고, 읽은 바이트(같은 프로세스의 io.open 을 감싸 잰다)는 캐시가 이어받으면 덧붙인 만큼이다.
    def tr_line(obj):
        return (json.dumps(obj, ensure_ascii=False) + "\n").encode("utf-8")

    def iso(t):
        return time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.gmtime(t))

    def tl_write(path, ts=None, cwd="/"):
        ev = {"type": "assistant", "timestamp": iso(ts or time.time()), "message": {"content": [
            {"type": "tool_use", "id": f"w{abs(hash(str(path))) % 10**8}", "name": "Write", "input": {"file_path": str(path), "content": "x"}}]}}
        return tr_line(ev if cwd is None else dict(ev, cwd=str(cwd)))   # 실제 줄은 cwd 가 있다 — None 은 cwd 없는 줄

    def tl_bash(cmd, cwd, ts=None, tid="b1"):
        return tr_line({"type": "assistant", "cwd": str(cwd), "timestamp": iso(ts or time.time()), "message": {"content": [
            {"type": "tool_use", "id": tid, "name": "Bash", "input": {"command": cmd}}]}})

    def tl_result(tid, ts):
        return tr_line({"type": "user", "timestamp": iso(ts), "message": {"content": [
            {"type": "tool_result", "tool_use_id": tid, "content": "ok"}]}})

    FILL = tr_line({"type": "summary", "summary": "가" * 20000})     # 쓰기 사건 없는 줄(선필터가 건너뛴다)

    def filler(n=None):
        return FILL * (n if n is not None else (SCAN_MIN // len(FILL) + 2))   # 캐시 문턱(8MiB) 위

    def scan(c, tp, leds, home, cwd=None, sh=False, **env_extra):
        """owned_ledgers 1회(같은 프로세스) → {owned, note, read}. home 이 캐시 자리 · cwd 는 훅 cwd(기본 c.cwd) ·
        sh 는 훅처럼 셸이 그 cwd 에서 띄운다(셸이 PWD 를 실제 작업 폴더로 맞춘다)."""
        env, hc = dict(c.env, HOME=str(home), **env_extra), str(cwd or c.cwd)
        argv = [PY, "-B", "-c", SCAN_CODE, str(HOOK), str(tp), hc, json.dumps([str(x) for x in leds])]
        r = subprocess.run((["/bin/sh", "-c", '"$@"', "sh"] + argv) if sh else argv,
                           capture_output=True, env=env, timeout=300, cwd=hc if sh else None)
        if r.returncode != 0:
            raise Setup(f"scan 실패 rc={r.returncode} {r.stderr.decode('utf-8', 'replace')[-300:]}")
        return json.loads(r.stdout.decode("utf-8").strip().splitlines()[-1])

    def fresh(c, tp, leds, **env_extra):
        h = pathlib.Path(tempfile.mkdtemp(dir=str(c.root), prefix="fresh-"))
        return scan(c, tp, leds, h, **env_extra)

    def same(a, b):
        return (a["owned"], a["note"]) == (b["owned"], b["note"])

    with Cell("scan-cache-append-reads-new-bytes") as c:
        a, b = c.ledger("A"), c.ledger("B")
        tp, h = c.root / "t.jsonl", c.root / "h"
        tp.write_bytes(filler() + tl_write(a))
        s1 = tp.stat().st_size
        r1 = scan(c, tp, [a, b], h)
        with tp.open("ab") as fh:
            fh.write(tl_write(b) + FILL)
        s2 = tp.stat().st_size
        r2 = scan(c, tp, [a, b], h)
        f2 = fresh(c, tp, [a, b])
        check(c.name, r1["read"] == s1 and r1["owned"] == [str(a)], "첫 Stop 은 전체를 읽고 A 를 소유로 본다", r1)
        check(c.name, r2["read"] == s2 - s1, "두 번째 Stop 은 덧붙인 바이트만 읽는다", f"read={r2['read']} 덧붙임={s2 - s1}")
        check(c.name, same(r2, f2) and r2["owned"] == sorted([str(a), str(b)]), "캐시 판독 = 전체 판독(A · B 소유)", (r2, f2))
        cf = list((h / ".fz" / "stop-hook-scan").glob("*.json"))
        check(c.name, len(cf) == 1 and (cf[0].stat().st_mode & 0o777) == 0o600, "캐시 파일 하나 · 소유자만 읽는다(0600)", cf)

    with Cell("scan-cache-truncate-full") as c:
        a, b = c.ledger("A"), c.ledger("B")
        tp, h = c.root / "t.jsonl", c.root / "h"
        tp.write_bytes(filler() + FILL * 3 + tl_write(a))
        scan(c, tp, [a, b], h)
        tp.write_bytes(filler() + tl_write(b))                    # 같은 inode · 더 작게 — 읽은 끝보다 짧다
        r2, f2 = scan(c, tp, [a, b], h), fresh(c, tp, [a, b])
        check(c.name, r2["read"] == tp.stat().st_size and same(r2, f2) and r2["owned"] == [str(b)], "잘린 transcript 는 처음부터 읽는다", (r2, f2))
        nxt = c.root / "t.next"
        nxt.write_bytes(filler() + FILL * 5 + tl_write(a))       # 다른 파일로 교체(새 inode · 더 크게)
        os.replace(nxt, tp)
        r3, f3 = scan(c, tp, [a, b], h), fresh(c, tp, [a, b])
        check(c.name, r3["read"] == tp.stat().st_size and same(r3, f3) and r3["owned"] == [str(a)], "교체된 transcript 는 처음부터 읽는다", (r3, f3))

    with Cell("scan-cache-partial-line") as c:
        a, b = c.ledger("A"), c.ledger("B")
        tp, h = c.root / "t.jsonl", c.root / "h"
        w = tl_write(b)
        tp.write_bytes(filler() + tl_write(a) + w[:len(w) // 2])  # 끝 줄이 반쯤 쓰였다
        r1, f1 = scan(c, tp, [a, b], h), fresh(c, tp, [a, b])
        check(c.name, r1["read"] == tp.stat().st_size and same(r1, f1) and r1["owned"] == [str(a)], "반쪽 줄은 소유가 아니다(전체 판독과 같다)", (r1, f1))
        s1 = tp.stat().st_size
        with tp.open("ab") as fh:
            fh.write(w[len(w) // 2:])
        r2, f2 = scan(c, tp, [a, b], h), fresh(c, tp, [a, b])
        check(c.name, r2["read"] == tp.stat().st_size - s1, "줄을 마저 쓰면 덧붙인 조각만 읽는다(반쪽을 다시 읽지 않는다)", f"read={r2['read']} 덧붙임={tp.stat().st_size - s1}")
        check(c.name, same(r2, f2) and r2["owned"] == sorted([str(a), str(b)]), "이어 붙인 줄의 쓰기를 소유로 본다(전체 판독과 같다)", (r2, f2))

    with Cell("scan-cache-source-current") as c:
        a, b = c.ledger("A"), c.ledger("B")
        tp, h, envf = c.root / "t.jsonl", c.root / "h", c.root / "cell-env.sh"
        envf.write_text(f"{G_LINE}\nexport L={a}\n", encoding="utf-8")
        tp.write_bytes(filler() + tl_bash(f'echo x; source {envf}; python3 "$G" --only S1 "$L"', c.cwd))
        r1 = scan(c, tp, [a, b], h)
        envf.write_text(f"{G_LINE}\nexport L={b}\n", encoding="utf-8")   # source 한 파일이 바뀌었다 — 덧붙은 바이트는 없다
        r2, f2 = scan(c, tp, [a, b], h), fresh(c, tp, [a, b])
        check(c.name, r1["owned"] == [str(a)] and r2["owned"] == [str(b)], "source 를 부른 명령은 Stop 마다 그 파일의 지금 내용으로 다시 푼다(A → B)", (r1, r2))
        check(c.name, r2["read"] == 0 and same(r2, f2), "덧붙임 없이도 캐시 판독 = 전체 판독", (r2, f2))

    with Cell("scan-cache-corrupt-full") as c:
        a = c.ledger("A")
        tp, h = c.root / "t.jsonl", c.root / "h"
        tp.write_bytes(filler() + tl_write(a))
        scan(c, tp, [a], h)
        cf = list((h / ".fz" / "stop-hook-scan").glob("*.json"))
        for f in cf:
            f.write_text("{손상", encoding="utf-8")
        r2, f2 = scan(c, tp, [a], h), fresh(c, tp, [a])
        check(c.name, cf and r2["read"] == tp.stat().st_size and same(r2, f2) and r2["owned"] == [str(a)], "손상된 캐시는 처음부터 읽는다", (len(cf), r2, f2))
        cf2 = list((h / ".fz" / "stop-hook-scan").glob("*.json"))
        try:
            for f in cf2:                                         # 형식은 맞는데 offset 이 정수가 아니다(seek 가 TypeError 를 낸다)
                d = json.loads(f.read_text(encoding="utf-8"))
                d["offset"] = float(d["offset"])
                f.write_text(json.dumps(d), encoding="utf-8")
        except (OSError, ValueError, KeyError) as e:
            raise Setup(f"캐시 변조 실패: {e}")
        try:
            r3 = scan(c, tp, [a], h)
        except Setup as e:                                        # 훅이 죽었다 — 이 셀의 FAIL 이지 준비 실패가 아니다
            r3 = {"read": -1, "owned": None, "note": str(e)[-200:]}
        check(c.name, cf2 and r3["read"] == tp.stat().st_size and r3["owned"] == [str(a)],
              "형식은 맞고 offset 만 정수가 아닌 캐시도 처음부터 읽는다(훅이 죽지 않는다)", (len(cf2), r3))

    with Cell("scan-cache-late-result") as c:
        a = c.ledger("A")                                          # 방금 확정 — 수정 시각 = 지금
        tp, h = c.root / "t.jsonl", c.root / "h"
        t0 = time.time() - 600
        tp.write_bytes(filler() + tl_bash(f"python3 '{GC}' --only S1 \"$CELL_NOPE\"", c.cwd, ts=t0, tid="u1"))
        r1 = scan(c, tp, [a], h)
        with tp.open("ab") as fh:
            fh.write(tl_result("u1", t0 + 10))                     # 결과가 다음 판독 구간에 온다 — 원장은 그 뒤에 바뀌었다(남의 변경)
        r2, f2 = scan(c, tp, [a], h), fresh(c, tp, [a])
        check(c.name, r1["owned"] == [str(a)] and r2["owned"] == [] and same(r2, f2),
              "뒤늦은 결과 줄의 시각을 이어받아 그 뒤 바뀐 원장을 후보에서 뺀다(전체 판독과 같다)", (r1, r2, f2))
        tp2, h2 = c.root / "t2.jsonl", c.root / "h2"            # 쓰기와 결과가 앞 구간에 다 있다 — 다음 판독은 저장한 결과 시각을 쓴다
        tp2.write_bytes(filler() + tl_bash(f"python3 '{GC}' --only S1 \"$CELL_NOPE\"", c.cwd, ts=t0, tid="u2") + tl_result("u2", t0 + 10))
        r3 = scan(c, tp2, [a], h2)
        with tp2.open("ab") as fh:
            fh.write(FILL)
        r4, f4 = scan(c, tp2, [a], h2), fresh(c, tp2, [a])
        check(c.name, r3["owned"] == [] and r4["owned"] == [] and same(r4, f4) and r4["read"] == len(FILL),
              "앞 구간의 결과 줄 시각을 캐시에서 이어받는다(덧붙인 줄만 읽고 전체 판독과 같다)", (r3, r4, f4))

    with Cell("scan-cache-env-change") as c:
        a, b = c.ledger("A"), c.ledger("B")
        tp, h = c.root / "t.jsonl", c.root / "h"
        tp.write_bytes(filler() + tl_bash(f"python3 '{GC}' --only S1 \"$CELL_LED\"", c.cwd))
        r1 = scan(c, tp, [a, b], h, CELL_LED=str(a))
        r2, f2 = scan(c, tp, [a, b], h, CELL_LED=str(b)), fresh(c, tp, [a, b], CELL_LED=str(b))
        check(c.name, r1["owned"] == [str(a)] and r2["owned"] == [str(b)] and same(r2, f2) and r2["read"] == tp.stat().st_size,
              "환경이 바뀌면 처음부터 다시 푼다(훅 환경 변수로 푸는 원장 인자)", (r1, r2, f2))

    with Cell("scan-cache-unwritable") as c:
        a = c.ledger("A")
        tp, h = c.root / "t.jsonl", c.root / "h"
        (h / ".fz").mkdir(parents=True)
        (h / ".fz" / "stop-hook-scan").write_text("폴더가 아니다", encoding="utf-8")
        tp.write_bytes(filler() + tl_write(a))
        r1, f1 = scan(c, tp, [a], h), fresh(c, tp, [a])
        check(c.name, same(r1, f1) and r1["owned"] == [str(a)] and r1["read"] == tp.stat().st_size, "캐시를 못 써도 판정은 같다", (r1, f1))
    with Cell("scan-cache-cwd-move") as c:
        a, d2 = c.ledger("A"), c.root / "elsewhere"
        d2.mkdir()
        tp, h = c.root / "t.jsonl", c.root / "h"
        tp.write_bytes(filler() + tl_write(a, cwd=c.cwd))
        r1 = scan(c, tp, [a], h, sh=True)
        with tp.open("ab") as fh:
            fh.write(FILL)
        r2, f2 = scan(c, tp, [a], h, cwd=d2, sh=True), fresh(c, tp, [a], cwd=d2, sh=True)
        check(c.name, r1["owned"] == [str(a)] and r2["read"] == len(FILL) and same(r2, f2),
              "세션 cwd 가 바뀐 Stop(셸이 PWD 를 새 cwd 로 맞춘다)도 앞 해석을 이어받아 덧붙인 바이트만 읽는다", (r1, r2, f2))

    with Cell("scan-cache-pwd-ref") as c:
        a, d2 = c.ledger("A"), c.root / "elsewhere"
        d2.mkdir()
        tp, h = c.root / "t.jsonl", c.root / "h"
        tp.write_bytes(filler() + tl_bash('printf x >> "$PWD/gates/plan.md"', c.cwd))
        r1 = scan(c, tp, [a], h, cwd=d2, sh=True)
        with tp.open("ab") as fh:
            fh.write(FILL)
        r2, f2 = scan(c, tp, [a], h, cwd=a.parent.parent, sh=True), fresh(c, tp, [a], cwd=a.parent.parent, sh=True)
        check(c.name, r1["owned"] == [] and f2["owned"] == [str(a)] and same(r2, f2) and r2["read"] == len(FILL),
              "훅의 PWD 를 부르는 줄은 Stop 마다 지금 PWD 로 다시 푼다(두 cwd 에서 판정이 갈리는 장면 · 덧붙인 바이트만 읽는다)", (r1, r2, f2))

    with Cell("scan-cache-no-cwd") as c:
        a, d2 = c.ledger("A"), c.root / "elsewhere"
        d2.mkdir()
        tp, h = c.root / "t.jsonl", c.root / "h"
        tp.write_bytes(filler() + tl_write("gates/plan.md", cwd=None))
        r1 = scan(c, tp, [a], h, cwd=d2)
        with tp.open("ab") as fh:
            fh.write(FILL)
        r2, f2 = scan(c, tp, [a], h, cwd=a.parent.parent), fresh(c, tp, [a], cwd=a.parent.parent)
        check(c.name, r1["owned"] == [] and f2["owned"] == [str(a)] and same(r2, f2) and r2["read"] == len(FILL),
              "cwd 가 없는 줄은 Stop 마다 지금 훅 cwd 로 다시 푼다(두 cwd 에서 판정이 갈리는 장면 · 덧붙인 바이트만 읽는다)", (r1, r2, f2))
    with Cell("scan-cache-tokens-down") as c:
        a = c.ledger("A")
        tp, h = c.root / "t.jsonl", c.root / "h"
        h.mkdir()
        tp.write_bytes(filler() + tl_bash(f"python3 '{GC}' --only S1 '{a}'", c.cwd))
        (h / "tokens-down").write_text("x", encoding="utf-8")
        r1 = scan(c, tp, [a], h)
        (h / "tokens-down").unlink()
        left = list((h / ".fz" / "stop-hook-scan").glob("*.json")) if (h / ".fz" / "stop-hook-scan").is_dir() else []
        r2, f2 = scan(c, tp, [a], h), fresh(c, tp, [a])
        check(c.name, not same(r1, f2) and not left and same(r2, f2) and r2["read"] == tp.stat().st_size,
              "토크나이저를 못 불러온 실행(명령이 전부 대상 미상)은 캐시를 남기지 않아 다음 Stop 이 다시 불러 처음부터 푼다", (r1, len(left), r2, f2))
except Setup as e:
    print(f"SETUP {e}")
    sys.exit(3)

ran = {}
for name, n in RAN:
    ran[name] = ran.get(name, 0) + 1
empty = [name for name, n in RAN if n == 0]
check("cell-set", ran == EXPECTED_CELLS and not empty, "돈 셀 이름 · 횟수 = EXPECTED_CELLS (단언 0개인 셀 없음)",
      f"없음={sorted(set(EXPECTED_CELLS) - set(ran))} · 뜻밖={sorted(set(ran) - set(EXPECTED_CELLS))} · 빈 셀={empty}")
print()
print(f"SUMMARY fail={len(FAIL)}")
for f in FAIL:
    print(f"  FAIL {f}")
print(f"CELLS n={len(RAN)} ran={','.join(name for name, _ in RAN)}")
sys.exit(1 if FAIL else 0)
PY
