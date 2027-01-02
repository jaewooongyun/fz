#!/usr/bin/env python3
# diff-parse: not-a-diff — `startswith("-")` 는 셸 명령 단어가 옵션인지 가르는 데만 쓴다(기록 신호 계수). diff 를 파싱하지 않는다
"""run_metrics.py — 스킬 실행 1회(시도 1회)를 한 줄로 남기는 기록기.

무엇을 남기나: 그 실행의 방식(base · deep) · 실효 model · effort · 시작과 끝 · 완료 여부.
  Workflow 를 쓰지 않는 실행은 journal 을 남기지 않는다 — 이 행이 그 시간을 잰다. 옛 행의 mode 는 light · full 이고 그대로 둔다(바꾸기 전과 뒤를 갈라 본다).
⛔ 프롬프트 · 트랜스크립트 본문 · 파일 본문 · 토큰 수는 담지 않는다. 행 키는 ROW_KEYS 밖으로 나가지 않는다.
⛔ 기록기는 스킬 실행을 깨지 않는다 — 기록 실패는 stderr `RUN_METRICS_UNAVAILABLE <사유>` + exit 0(`--strict` 면 1 · 테스트용).

저장 — ${FZ_RUN_STATE:-~/.fz/runs}/<pipeline_id>/
  runs.jsonl                    끝난 시도 1회 = 1행(append 전용 · 한 줄을 write 1회 + fsync · flock 안에서)
  open/<run_id>.<attempt>.json  시작했고 아직 끝나지 않은 시도의 표지
  .lock                         읽기-수정-쓰기 전부를 감싸는 flock
  pipeline_id = sha1(realpath(WORK_DIR))[:12] · WORK_DIR 이 없으면 sess-<세션 id 앞 12자> · 그것도 없으면 adhoc-<sha1(cwd)[:12]>
  run_id      = sha1(pipeline_id + skill)[:12] — 같은 WORK_DIR 의 같은 스킬은 다시 돌려도 같다(재개는 attempt 로 가른다)
읽는 쪽은 `fz_telemetry_report.py` 다(--runs-root · --runs-json · 리포트 「실행 기록」 절). 기본 경로 · schema · 상태 · 오래 열린 시도의
  기준은 두 파일에 같은 이름(DEFAULT_RUN_STATE · RUN_SCHEMA · RUN_STATUSES · RUN_OPEN_STALE_HOURS)으로 둔다 — 한쪽 이름을 grep 하면 다른 쪽이 보인다.

사용:
  run_metrics.py start --skill S [--deep] [--work-dir W] [--reuse-open]
  run_metrics.py end   --skill S [--work-dir W] --status completed|interrupted|failed [--workflow-run-id wf_x]
                       [--gate-issues GATE=N ...] [--findings gpt=N,claude=N,convergent=N]
  run_metrics.py sweep [--older-than-hours N]
  run_metrics.py handoff --from S --work-dir W --next S
  공통 옵션: --projects-root DIR(기본 ~/.claude/projects — model · effort 판독) · --strict
  run_metrics.py --self-test

start  end 없이 남은 앞 시도의 표지를 status interrupted 1행으로 먼저 닫고 다음 attempt 의 표지를 연다.
       attempt = 1 + 그 run_id 의 끝난 행 수(번호가 비어 있으면 최대 attempt + 1). stdout `RUN <run_id> attempt <n>`.
       --reuse-open 이면 그 run_id 의 가장 새 열린 표지를 닫지 않고 그 시도를 그대로 쓴다(표지를 바꾸지 않는다 ·
       stdout `RUN <run_id> attempt <n> reused`) — 같은 실행 안에서 다시 불리는 호출자(피어 리뷰 근거 슬롯 검사)의 재호출이
       새 실행으로 세어지지 않게 한다. 단 둘 다 맞을 때만이다: 연 지 RUN_OPEN_STALE_HOURS 미만(sweep 과 같은 시각 기준) ·
       표지의 session_id 가 이번 호출의 세션과 같다(어느 한쪽 세션을 모르면 세션은 보지 않고 나이만 본다). 아니면 보통 start 와
       같다 — 그 표지를 interrupted 로 닫고 이번 호출의 값으로 다음 attempt 를 연다. 더 오래된 열린 표지는 어느 쪽이든 닫는다.
       열린 표지가 없으면 보통 start 와 같다.
end    열린 표지를 1행으로 닫는다. model = 세션 트랜스크립트의 마지막 assistant message.model ·
       effort = mode_gate.lead_effort 의 override(있으면) 또는 value. 트랜스크립트를 못 읽으면 둘 다 unknown(추측하지 않는다).
       같은 시도에 두 번 부르면 두 번째는 `RUN <run_id> already ended` 이고 행을 더 쓰지 않는다.
sweep  RUN_OPEN_STALE_HOURS(24) 시간보다 오래 열린 표지를 interrupted 로 닫는다. 아무도 닫지 않은 표지는 리포터가 「열린 채 남은 시도」로 센다.
자동으로 닫은 interrupted 행의 ended_at 은 null 이다 — 멈춘 시각을 모르므로 닫은 시각을 끝으로 쓰지 않는다.

handoff 단계 경계 인계 판정(기본 꺼짐 · 읽기 전용) — /fz 가 승인된 체인의 다음 단계를 시작하기 직전에 부른다. env FZ_STAGE_HANDOFF 가 정확히
        fresh 이고 넷이 모두 참일 때만 stdout `HANDOFF next=<--next> work_dir=<--work-dir 그대로> mode=fresh` 한 줄이다 —
        ① 그 작업 폴더의 가장 최근 행(runs.jsonl 마지막 행 · append 순서)이 completed ② 그 행의 skill 이 --from
        ③ 그 행의 session_id 가 지금 CLAUDE_CODE_SESSION_ID(어느 한쪽이 비면 거짓) ④ 그 작업 폴더에 열린 표지가 없다.
        그 밖(미설정 · 빈 값 · bg 등 미지원 값 · 행 없음 · 작업 폴더 없음)은 0줄 · exit 0. 모르는 --from · --next 는 기록 불가와 같다(stderr 한 줄).
        행 · 표지를 쓰지 않으므로 같은 행에서 다시 부르면 같은 줄이다(멱등 · 아무것도 시작하지 않는다). end 는 이 줄을 내지 않는다.
        인계 절차는 modules/stage-handoff.md.

Harness 칸(experiment-log.md §5.4 손 기록을 대신한다 — 판정은 fz_telemetry_report.py 리포트의 harness):
  --gate-issues GATE=N   그 시도에서 Gate 하나가 찾은 이슈 수. 여러 번 준다 → 행 gate_issues {GATE: N}.
                         GATE 는 마지막 `=` 앞(공백 · 괄호 허용 · 64자 이하) · 같은 GATE 두 번은 인자 오류
                         0 은 그 Gate 가 돌았을 때만 적는다 · 돌지 않은 Gate 는 `GATE=-`(행에 null — 미실행) · 적지 않으면 미기록
                         fz-review 가 이 인자 없이 끝나면 작업 폴더 review/self-review.md 의 `## Harness Metrics` 표를 읽어 채운다.
                         리뷰 계열(fz-review · fz-peer-review)이 끝내 Gate 칸 없이 completed 로 끝나면 stderr 에 GATE_ISSUES_MISSING 한 줄(막지 않는다)
  기록 트리거(F-793)    fz-peer-review completed 는 작업 폴더 merged.json 의 GPT 단독 후보(summary.attribution.gpt_only)를 세고, 그 수가 1 이상인데
                         레지스트리(env FZ_FINDINGS_ROOT 의 entries/*.md)에 이 시도 시작 뒤 쓴 파일이 0 이면 stderr 에 FINDINGS_NUDGE 한 줄(막지 않는다).
                         0건 재측정은 기록이 남지 않아 '미측정' 으로 적는다(검사기 exit 2 는 아래 기록 신호가 UNRUN 으로 센다) · 레지스트리 env · entries/ 가 없으면 내지 않는다(레지스트리 없는 사용자)
                         모든 스킬의 end 는 기록 신호(record_signals — 이 시도 시작 뒤 대화록의 플러그인 검사기 `UNRUN` 머리 줄(머리 줄 없는 exit 2 는 1줄) ·
                         GPT 정문 `GATE-PASS contract_ok issues=N`(N>0) 줄)를 세고, 1 이상인데 그 뒤 쓴 entries/*.md 가 0 이면
                         FINDINGS_NUDGE 한 줄 · 재지 못하면 RECORD_SIGNALS 미측정 한 줄(막지 않는다 · findings_candidates friction 과 같은 계수)
  --findings gpt=N,claude=N,convergent=N
                         교차 검증 발견 수 → 행 findings {gpt_unique_findings, claude_unique_findings,
                         convergent_findings, total_findings}. 셋 다 준다 — total 은 셋의 합으로 계산하고 받지 않는다
  ⛔ 주지 않으면 그 키가 행에 없다(0 으로 채우지 않는다 — 이슈 0 은 기록이고 키 없음은 미기록이다).
     start · sweep 이 자동으로 닫은 interrupted 행에는 두 키가 없다. 선택 키라 schema 는 그대로다
     (옛 리포터는 모르는 키를 무시하고, 새 리포터는 키 없는 옛 행을 미기록으로 읽는다).

exit: 0 기록 · no-op · 기록 불가(기본) / 1 기록 불가(--strict) · self-test 실패 / 2 인자 오류
Python 3.9 stdlib 전용.
"""
from __future__ import annotations

import argparse
import contextlib
import fcntl
import functools
import hashlib
import json
import os
import re
import stat
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

try:
    import fz_readers     # 사람 글 · 비용 불평 판독(F-1275)
except ImportError:       # 형제 파일 없이 복사된 사본 — 기록 신호는 미측정이다
    fz_readers = None
try:
    import shell_tokens   # 공용 셸 토크나이저(F-458) — 기록 신호의 명령 자리 판정(F-990)
except ImportError:       # 형제 파일 없이 복사된 사본 — 근사 파서로 돌아가지 않고 단어 언급으로 센다(_plugin_command)
    shell_tokens = None

SCRIPT_DIR = Path(__file__).resolve().parent
PLUGIN_ROOT = SCRIPT_DIR.parent

RUN_SCHEMA = 1                          # fz_telemetry_report.py 와 같은 이름 · 같은 값 — 읽는 쪽은 이 schema 의 행만 센다
DEFAULT_RUN_STATE = "~/.fz/runs"        # 사용자 중립 기본값 — 개인 경로는 env FZ_RUN_STATE 로 (fz_telemetry_report.py 와 같은 이름 · 같은 값)
RUN_OPEN_STALE_HOURS = 24.0             # sweep 기본값 · start --reuse-open 의 재사용 한도 · 리포터의 '오래 열린 시도' 기준 — fz_telemetry_report.py 와 같은 이름 · 같은 값
RUN_STATUSES = ("completed", "interrupted", "failed")   # fz_telemetry_report.py 와 같은 이름 · 같은 값
DEFAULT_PROJECTS = "~/.claude/projects"
RUNS_FILE = "runs.jsonl"
OPEN_DIR = "open"
LOCK_FILE = ".lock"
LOCK_WAIT_SEC = 10.0                    # 넘으면 기록 불가로 물러난다 — 스킬을 기다리게 하지 않는다
TAIL_BYTES = 4_000_000                  # mode_gate.last_transcript_effort 와 같은 꼬리 크기 · active_minutes 는 여기서 시작해 두 배씩 넓힌다
UNKNOWN = "unknown"
TS_FORMAT = "%Y-%m-%dT%H:%M:%SZ"
STAGE_HANDOFF_ENV = "FZ_STAGE_HANDOFF"   # 단계 인계 스위치(기본 꺼짐) — handoff 는 값이 정확히 HANDOFF_MODE 일 때만 판정한다
HANDOFF_MODE = "fresh"                    # 지원 값은 하나다 — bg 자동 시작은 이 판에 없다(미지원 값은 꺼짐과 같다 · modules/stage-handoff.md)

# 행 키 허용 집합 — 이 밖의 키는 쓰지 않는다(원장 게이트가 그 밖의 키를 거부한다)
ROW_KEYS = ("schema", "run_id", "attempt", "pipeline_id", "skill", "mode", "started_at",
            "ended_at", "status", "model", "effort", "active_min", "session_id", "work_dir", "workflow_run_id", "plugin_root",
            "plugin_version", "plugin_sha", "plugin_dirty", "gate_issues", "findings", "plan_steps", "plan_files")
# 일의 크기 — 작업 폴더 plan/steps.json 의 Step 수와 겹치지 않는 쓰기 파일 수. 계획이 승인한 크기다(계획이 읽은 파일 · 실제로 바뀐 파일은 아니다).
#   구현 · 리뷰는 시작할 때(그 실행이 채택한 승인본) · 계획은 끝낼 때(그 실행이 쓴 승인본) 읽는다. 다른 스킬과 자동으로 닫히는 행은 채우지 않는다.
PLAN_SIZE_AT_START = ("fz-code", "fz-review")
PLAN_SIZE_AT_END = ("fz-plan",)
# --findings 의 부분 이름 → 행 findings 키. 키 이름은 experiment-log.md §5.4 · fz_telemetry_report.HARNESS_FINDINGS 와 같다
FINDINGS_PARTS = {"gpt": "gpt_unique_findings", "claude": "claude_unique_findings", "convergent": "convergent_findings"}
FINDINGS_TOTAL = "total_findings"
GATE_MAX = 64
COUNT_RE = re.compile(r"[0-9]{1,6}")
MODEL_CHARS = frozenset("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789._:@/[]-")

SKILL_RE = re.compile(r"[a-z0-9][a-z0-9_-]{0,63}")
SID_RE = re.compile(r"[0-9A-Za-z][0-9A-Za-z-]{0,127}")
WF_RE = re.compile(r"wf_[0-9A-Za-z_-]{1,64}")
MARKER_RE = re.compile(r"([0-9a-f]{12})[.]([0-9]+)[.]json")
SHA_RE = re.compile(r"[0-9a-f]{40}")


class Unavailable(Exception):
    """기록할 수 없다 — main 이 stderr 한 줄 + exit 0 으로 바꾼다(스킬 실행은 계속된다)."""


# ── 식별자 ──────────────────────────────────────────────────────────────────
def now_iso() -> str:
    return datetime.now(timezone.utc).strftime(TS_FORMAT)


def state_root(env) -> Path:
    return Path(os.path.expanduser(env.get("FZ_RUN_STATE") or DEFAULT_RUN_STATE))


def session_of(env) -> str:
    sid = env.get("CLAUDE_CODE_SESSION_ID") or ""
    return sid if SID_RE.fullmatch(sid) else ""


def real_work_dir(work_dir):
    return os.path.realpath(os.path.expanduser(work_dir)) if work_dir else None


def pipeline_id(work_dir, env) -> str:
    wd = real_work_dir(work_dir)
    if wd:
        return hashlib.sha1(wd.encode("utf-8")).hexdigest()[:12]
    sid = session_of(env)
    if sid:
        return "sess-" + sid[:12]
    return "adhoc-" + hashlib.sha1(os.getcwd().encode("utf-8")).hexdigest()[:12]


def canonical_skill(name: str, flag: str = "--skill") -> str:
    """`--skill` 정규형 = `skills/` 디렉터리 이름 [F-532]. `plan` 처럼 접두가 빠진 이름은 `fz-plan` 으로 보정한다.

    run_id 가 이 값으로 계산되므로 별칭끼리 한 시도가 된다(예전에는 `plan` 과 `fz-plan` 이 다른 run_id 라 열린 표지를 서로 못 봤다).
    모르는 이름은 기록하지 않는다 — 추측해 새 칸을 만들면 집계가 다시 갈린다.
    flag 는 모르는 이름 오류가 가리킬 인자 이름이다 — handoff 는 `--from` · `--next` 를 넘긴다(기본 `--skill`).
    """
    skills = SCRIPT_DIR.parent / "skills"
    known = {p.name for p in skills.iterdir() if (p / "SKILL.md").is_file()} if skills.is_dir() else set()
    if not known or name in known:
        return name
    if f"fz-{name}" in known:
        return f"fz-{name}"
    raise Unavailable(f"unknown {flag} {name} — skills/ 디렉터리 이름이어야 한다(예: fz-plan)")


def _epoch(value):
    try:
        return datetime.fromisoformat(str(value).replace("Z", "+00:00")).timestamp()
    except ValueError:
        return None


def _asked(lines, since: float, until: float):
    """기록 줄들의 (가장 이른 시각, {답이 없는 질문 id: 시각}, [(물은 시각, 답한 시각), …]) — 기다림은 시도(since ~ until)와 겹친 것만 담는다. 시도 시작(since)을 덮은 뒤에는 질문과 답이 든 줄만 푼다 — 이른 시각은 더 찾지 않는다."""
    asks, waits, first = {}, [], None
    for line in lines:
        if first is not None and first <= since and b'"AskUserQuestion"' not in line and not (asks and b'"tool_result"' in line):
            continue
        try:
            event = json.loads(line)
        except ValueError:
            continue
        t = _epoch(event.get("timestamp")) if isinstance(event, dict) else None
        if t is None:
            continue
        first = t if first is None else min(first, t)
        message = event.get("message")
        content = message.get("content") if isinstance(message, dict) else None
        for c in content if isinstance(content, list) else []:
            if not isinstance(c, dict):
                continue
            if c.get("type") == "tool_use" and c.get("name") == "AskUserQuestion" and t <= until:
                asks[c.get("id")] = t
            elif c.get("type") == "tool_result" and c.get("tool_use_id") in asks:
                asked = asks.pop(c["tool_use_id"])
                if t > since:
                    waits.append((asked, t))
    return first, asks, waits


def active_minutes(path: Path, started_at, ended_at):
    """시도 구간의 활성 분 = (ended_at − started_at) − 그 구간 안 사용자 대기의 합집합. 판정할 수 없으면 None(추측하지 않는다).

    사용자 대기 = 세션 트랜스크립트의 `AskUserQuestion` tool_use 시각 → 같은 `tool_use_id` 의 tool_result 시각.
    대기는 이 시도의 구간으로 잘라 더한다(같은 세션의 다른 시도의 대기를 빼지 않는다). 아래는 None 이다:
    시각 이상 · 시도 안에서 답이 없는 질문 · 기록 전체가 시도 시작보다 늦게 시작함(다른 세션이 연 시도).
    기록을 처음부터 한 줄씩 읽는다 — 긴 단계일수록 끝 4MB 로는 모자라고(F-1465), 통째로 담으면 기록만큼 메모리를 쓴다.
    """
    a, b = _epoch(started_at), _epoch(ended_at)
    if a is None or b is None or b < a:
        return None
    with open(path, "rb") as fh:
        first, asks, waits = _asked(fh, a, b)
    if first is None or first > a:
        return None
    if any(a <= t <= b for t in asks.values()):
        return None
    total, cur = 0.0, None
    for x, y in sorted((max(x, a), min(y, b)) for x, y in waits):
        if cur is not None and x <= cur[1]:
            cur[1] = max(cur[1], y)
            continue
        if cur is not None:
            total += cur[1] - cur[0]
        cur = [x, y]
    if cur is not None:
        total += cur[1] - cur[0]
    return round(((b - a) - total) / 60.0, 1)


def plan_size(work_dir) -> dict:
    """{WORK_DIR}/plan/steps.json → {"plan_steps": n, "plan_files": m}. 작업 폴더 · 파일이 없거나 읽지 못하면 {} — 0 으로 적지 않는다."""
    wd = real_work_dir(work_dir)
    if not wd:
        return {}
    try:
        d = json.loads((Path(wd) / "plan" / "steps.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    steps = d.get("steps") if isinstance(d, dict) else d
    if not isinstance(steps, list):
        return {}
    files = {plan_file(f) for s in steps if isinstance(s, dict) and isinstance(s.get("files"), list)
             for f in s["files"] if isinstance(f, str)} - {""}
    return {"plan_steps": len(steps), "plan_files": len(files)}


WORK_DIR_MARKS = ("{FZ_WORK_DIR}", "{WORK_DIR}", "$WORK_DIR", "${WORK_DIR}", "$FZ_WORK_DIR", "${FZ_WORK_DIR}")


def plan_file(raw: str) -> str:
    """Step files 항목 → 저장소 쓰기 경로(계획 무결성 검사의 경로 정규화를 쓴다 — `경로 (설명)` · `경로 — 설명` 꼴). 작업 폴더 산출물은 "" ."""
    if any(raw.strip().startswith(m) for m in WORK_DIR_MARKS):
        return ""
    if SCRIPT_DIR.as_posix() not in sys.path:
        sys.path.insert(0, SCRIPT_DIR.as_posix())
    import plan_integrity_check
    return plan_integrity_check.norm_path(raw)


def plan_size_fields(value) -> dict:
    """표지에 실린 값 · 읽은 값에서 음이 아닌 정수 칸만 남긴다(bool 은 int 의 하위형이라 따로 거른다)."""
    if not isinstance(value, dict):
        return {}
    return {k: value[k] for k in ("plan_steps", "plan_files") if type(value.get(k)) is int and value[k] >= 0}


def run_id_of(pid: str, skill: str) -> str:
    return hashlib.sha1((pid + skill).encode("utf-8")).hexdigest()[:12]


def is_model_id(value) -> bool:
    """합성 엔트리(`<synthetic>` · `<fallback>`)는 모델이 아니다 — 꺾쇠가 MODEL_CHARS 밖이라 걸러진다."""
    return isinstance(value, str) and 0 < len(value) <= 100 and value[0].isalnum() and set(value) <= MODEL_CHARS


# ── 저장 ────────────────────────────────────────────────────────────────────
@contextlib.contextmanager
def locked(pdir: Path):
    """pipeline 폴더의 .lock 에 배타 flock. LOCK_WAIT_SEC 안에 못 잡으면 Unavailable."""
    pdir.mkdir(parents=True, exist_ok=True)
    fd = os.open(str(pdir / LOCK_FILE), os.O_RDWR | os.O_CREAT, 0o644)
    try:
        deadline = time.monotonic() + LOCK_WAIT_SEC
        while True:
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                if time.monotonic() >= deadline:
                    raise Unavailable(f"lock busy over {LOCK_WAIT_SEC:.0f}s: {pdir / LOCK_FILE}")
                time.sleep(0.02)
        yield
    finally:
        os.close(fd)   # 닫으면 flock 도 풀린다


def read_rows(pdir: Path, run_id=None) -> list:
    """그 run_id 의 끝난 행(없으면 그 작업 폴더의 모든 스킬). 깨진 줄은 건너뛴다(집계기가 센다). 파일 없음은 0행 · 그 밖의 읽기 실패는 올린다."""
    try:
        text = (pdir / RUNS_FILE).read_text(encoding="utf-8", errors="replace")
    except FileNotFoundError:
        return []
    rows = []
    for line in text.split("\n"):   # 줄 경계는 \n 하나(append_row) — splitlines 는 값 안의 U+2028 도 자른다(F-1207)
        try:
            row = json.loads(line)
        except ValueError:
            continue
        if isinstance(row, dict) and run_id in (None, row.get("run_id")):
            rows.append(row)
    return rows


def last_row(pdir: Path):
    """runs.jsonl 의 마지막 비어 있지 않은 줄(JSON 객체) · 없거나 깨졌으면 None — handoff 는 깨진 마지막 줄 앞의 옛 행으로 넘기지 않는다
    (modules/stage-handoff.md: 가장 최근 행을 읽지 못하면 지금 세션에서 잇는다)."""
    try:
        lines = [x for x in (pdir / RUNS_FILE).read_text(encoding="utf-8", errors="replace").split("\n") if x.strip()]   # 줄 경계는 \n 하나(append_row) — splitlines 는 값 안의 U+2028 도 자른다
        row = json.loads(lines[-1]) if lines else None
    except (FileNotFoundError, ValueError):
        return None
    return row if isinstance(row, dict) else None


def attempts_of(rows) -> list:
    return [r["attempt"] for r in rows if type(r.get("attempt")) is int]


def append_row(pdir: Path, row: dict) -> None:
    """한 줄을 O_APPEND write 1회 + fsync 로 붙인다 — 동시 실행에서 줄이 섞이지 않는다(호출자가 lock 을 쥔다)."""
    data = (json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n").encode("utf-8")
    fd = os.open(str(pdir / RUNS_FILE), os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o644)
    try:
        written = os.write(fd, data)
        if written != len(data):
            raise OSError(f"short write {written}/{len(data)}")
        os.fsync(fd)
    finally:
        os.close(fd)


def open_markers(pdir: Path, run_id=None) -> list:
    """[(attempt, run_id, path)] — attempt 오름차순. run_id 를 주면 그 run 의 표지만."""
    folder = pdir / OPEN_DIR
    if not folder.is_dir():
        return []
    found = []
    for path in folder.iterdir():
        m = MARKER_RE.fullmatch(path.name)
        if m and (run_id is None or m.group(1) == run_id):
            found.append((int(m.group(2)), m.group(1), path))
    return sorted(found, key=lambda t: (t[0], t[1]))


def write_marker(pdir: Path, marker: dict) -> None:
    folder = pdir / OPEN_DIR
    folder.mkdir(parents=True, exist_ok=True)
    final = folder / f"{marker['run_id']}.{marker['attempt']}.json"
    tmp = folder / f".{final.name}.tmp"
    tmp.write_text(json.dumps(marker, ensure_ascii=False, sort_keys=True), encoding="utf-8")
    os.replace(str(tmp), str(final))


def read_marker(path: Path) -> dict:
    """표지 → dict. 깨졌으면 빈 dict 에 파일 mtime 을 started_at 으로 — 그래도 행은 남긴다."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        data = None
    if not isinstance(data, dict):
        data = {}
    if not isinstance(data.get("started_at"), str):
        with contextlib.suppress(OSError):
            data["started_at"] = datetime.fromtimestamp(path.stat().st_mtime, timezone.utc).strftime(TS_FORMAT)
    return data


# ── 실효 model · effort ─────────────────────────────────────────────────────
def last_model(path: Path):
    """트랜스크립트 꼬리에서 마지막 assistant message.model. 없으면 None. 읽기 실패(OSError)는 올린다."""
    with open(path, "rb") as fh:
        fh.seek(0, os.SEEK_END)
        size = fh.tell()
        fh.seek(max(0, size - TAIL_BYTES))
        chunk = fh.read().decode("utf-8", errors="replace")
    for line in reversed(chunk.splitlines()):
        if '"assistant"' not in line or '"model"' not in line:
            continue
        try:
            event = json.loads(line)
        except ValueError:
            continue
        if not isinstance(event, dict) or event.get("type") != "assistant" or not isinstance(event.get("message"), dict):
            continue
        model = event["message"].get("model")
        if is_model_id(model):
            return model
    return None


def lead_effort_of(env, sid: str, projects: Path) -> str:
    """effort 판정의 정본은 형제 mode_gate.lead_effort 다 — 복제하지 않고 import 한다."""
    try:
        sys.dont_write_bytecode = True        # 플러그인 트리에 __pycache__ 를 남기지 않는다
        if str(SCRIPT_DIR) not in sys.path:
            sys.path.insert(0, str(SCRIPT_DIR))
        import mode_gate
        effort = mode_gate.lead_effort(dict(env, CLAUDE_CODE_SESSION_ID=sid), projects=projects)
    except Exception:  # noqa: BLE001 — effort 판독 실패는 unknown 이지 기록 실패가 아니다
        return UNKNOWN
    value = (effort.get("override") or effort.get("value")) if isinstance(effort, dict) else None
    return value if isinstance(value, str) and value else UNKNOWN


def transcript_of(sid: str, projects_root: str):
    """세션 트랜스크립트 경로 — 없으면 None."""
    if not sid:
        return None
    for path in sorted(Path(os.path.expanduser(projects_root)).glob(f"*/{sid}.jsonl")):
        return path
    return None


def model_and_effort(env, sid: str, projects_root: str):
    """(model, effort). 세션 id 가 없거나 트랜스크립트를 못 찾거나 못 읽으면 둘 다 unknown — 추측하지 않는다."""
    if not sid:
        return UNKNOWN, UNKNOWN
    projects = Path(os.path.expanduser(projects_root))
    for path in sorted(projects.glob(f"*/{sid}.jsonl")):
        try:
            model = last_model(path)
        except OSError:
            continue
        return model or UNKNOWN, lead_effort_of(env, sid, projects)
    return UNKNOWN, UNKNOWN


def tree_dirty(root) -> "bool | None":
    """추적 파일에 커밋 안 된 변경이 있나 — git 을 못 읽으면 None. F-196: HEAD SHA 만으로는 미커밋 변경을 덮지 못한다."""
    with contextlib.suppress(OSError, subprocess.SubprocessError):
        proc = subprocess.run(["git", "-C", str(root), "status", "--porcelain", "--untracked-files=no"],
                              capture_output=True, text=True, timeout=5, stdin=subprocess.DEVNULL)
        if proc.returncode == 0:
            return bool(proc.stdout.strip())
    return None


@functools.lru_cache(maxsize=1)
def plugin_info() -> tuple:
    """(plugin_root, plugin_version, plugin_sha|None, plugin_dirty|None).

    sha 는 plugin_root 가 git 작업 트리의 꼭대기일 때만 낸다 — 플러그인을 품은 상위 레포의 HEAD 를 빌리지 않는다.
    dirty 는 sha 를 냈을 때만 잰다 — 그 행의 측정이 HEAD 그대로였는지(F-196).
    """
    version = None
    with contextlib.suppress(OSError, ValueError, AttributeError):
        value = json.loads((PLUGIN_ROOT / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8")).get("version")
        version = value if isinstance(value, str) else None
    sha = None
    with contextlib.suppress(OSError, subprocess.SubprocessError):
        proc = subprocess.run(["git", "-C", str(PLUGIN_ROOT), "rev-parse", "--show-toplevel", "HEAD"],
                              capture_output=True, text=True, timeout=5)
        lines = proc.stdout.splitlines()
        if (proc.returncode == 0 and len(lines) == 2 and SHA_RE.fullmatch(lines[1])
                and os.path.realpath(lines[0]) == os.path.realpath(str(PLUGIN_ROOT))):
            sha = lines[1]
    return str(PLUGIN_ROOT), version, sha, (tree_dirty(PLUGIN_ROOT) if sha else None)


# ── 행 ──────────────────────────────────────────────────────────────────────
def active_of(sid, projects_root, started_at, ended_at):
    """close_marker 의 active_min — 끝 시각이 없거나(자동 닫음) 트랜스크립트를 못 읽으면 None."""
    if not ended_at:
        return None
    path = transcript_of(sid, projects_root)
    if path is None:
        return None
    try:
        return active_minutes(path, started_at, ended_at)
    except OSError:
        return None


def close_marker(pdir: Path, path: Path, run_id: str, attempt: int, status: str, ended_at, env, projects_root,
                 workflow_run_id=None, sid=None, skill=None, gate_issues=None, findings=None, plan_sizes=None):
    """열린 표지 1개 → 행 1개 append → 표지 삭제. 같은 (run_id, attempt) 행이 이미 있으면 표지만 지우고 None.

    호출자가 lock 을 쥔다. append 뒤 삭제 전에 죽으면 다음 호출이 이미 있는 행을 보고 표지만 지운다(중복 행 없음).
    gate_issues · findings 는 end 가 받은 Harness 칸이다 — None 이면 그 키를 행에 두지 않는다(자동으로 닫는 경로는 넘기지 않는다).
    plan_sizes 도 end 만 넘긴다(일의 크기 — plan_steps · plan_files).
    """
    if attempt in attempts_of(read_rows(pdir, run_id)):
        path.unlink(missing_ok=True)
        return None
    marker = read_marker(path)
    sid = sid or (marker.get("session_id") if isinstance(marker.get("session_id"), str) else "")
    sid = sid if SID_RE.fullmatch(sid or "") else ""
    model, effort = model_and_effort(env, sid, projects_root)
    root, version, sha, dirty = plugin_info()
    row = {
        "schema": RUN_SCHEMA,
        "run_id": run_id,
        "attempt": attempt,
        "pipeline_id": pdir.name,
        "skill": marker.get("skill") or skill or UNKNOWN,
        "mode": marker.get("mode") or UNKNOWN,
        "started_at": marker.get("started_at"),
        "ended_at": ended_at,
        "status": status,
        "model": model,
        "effort": effort,
        "active_min": active_of(sid, projects_root, marker.get("started_at"), ended_at),
        "session_id": sid or None,
        "work_dir": marker.get("work_dir"),
        "workflow_run_id": workflow_run_id,
        "plugin_root": root,
        "plugin_version": version,
        "plugin_sha": sha,
        "plugin_dirty": dirty,
        "gate_issues": gate_issues,
        "findings": findings,
    }
    for optional in ("workflow_run_id", "plugin_sha", "plugin_dirty", "gate_issues", "findings"):
        if row[optional] is None:
            del row[optional]
    row.update(plan_size_fields(plan_sizes))
    row = {k: row[k] for k in ROW_KEYS if k in row}
    append_row(pdir, row)
    path.unlink(missing_ok=True)
    return row


# ── 명령 ────────────────────────────────────────────────────────────────────
def reusable(path: Path, sid: str) -> bool:
    """`start --reuse-open` 이 이 열린 표지를 그대로 써도 되나 — 둘 다 맞을 때만 그렇다.

    연 지 RUN_OPEN_STALE_HOURS 미만(시각은 sweep 과 같은 marker_epoch) · 표지의 session_id 가 이번 호출의 세션과 같다
    (어느 한쪽 세션을 모르면 세션은 보지 않고 나이만 본다). 같은 작업 폴더면 run_id 가 다시 같으므로(피어 리뷰는 PR 마다 폴더가
    고정이다) 버려진 시도의 표지를 다른 세션이나 며칠 뒤의 호출이 이어 쓰면 옛 모드 · 추천 · 시작 시각이 새 실행의 행에 실린다.
    """
    marker = read_marker(path)
    theirs = marker.get("session_id") if isinstance(marker.get("session_id"), str) else ""
    if sid and theirs and sid != theirs:
        return False
    return marker_epoch(path, marker) > time.time() - RUN_OPEN_STALE_HOURS * 3600.0


def cmd_start(args, env) -> int:
    pid = pipeline_id(args.work_dir, env)
    rid = run_id_of(pid, args.skill)
    pdir = state_root(env) / pid
    with locked(pdir):
        reuse = open_markers(pdir, rid) if args.reuse_open else []
        keep = reuse[-1][2] if reuse and reusable(reuse[-1][2], session_of(env)) else None   # 가장 새 표지만 후보다
        for attempt, _, path in open_markers(pdir, rid):   # end 없이 끝난 앞 시도 — 이번 start 는 재개다
            if path == keep:
                continue
            if close_marker(pdir, path, rid, attempt, "interrupted", None, env, args.projects_root, skill=args.skill):
                print(f"RUN {rid} attempt {attempt} interrupted")
        if keep is not None:   # 같은 실행 안의 재호출 — 열린 시도를 그대로 쓴다(닫고 번호를 올리면 재호출이 새 실행으로 세어진다)
            print(f"RUN {rid} attempt {reuse[-1][0]} reused")
            return 0
        rows = read_rows(pdir, rid)
        attempt = 1 + max([len(rows)] + attempts_of(rows))
        marker = {"run_id": rid, "attempt": attempt, "skill": args.skill, "mode": "deep" if args.deep else "base", "started_at": now_iso(),
                  "session_id": session_of(env) or None, "work_dir": real_work_dir(args.work_dir)}
        if args.skill in PLAN_SIZE_AT_START:
            size = plan_size(args.work_dir)
            if size:
                marker["plan_size"] = size
        write_marker(pdir, marker)
    print(f"RUN {rid} attempt {attempt}")
    return 0


def cmd_end(args, env) -> int:
    pid = pipeline_id(args.work_dir, env)
    rid = run_id_of(pid, args.skill)
    pdir = state_root(env) / pid
    with locked(pdir):
        markers, unstarted = open_markers(pdir, rid), False
        if not markers:
            done = attempts_of(read_rows(pdir, rid))
            if not done:
                other = open_elsewhere(env, args.skill, pid)
                if other:
                    raise Unavailable(f"no open run for --skill {args.skill} (run {rid}) — start 는 다른 키에 열려 있다: {other} "
                                      "— start 와 같은 --work-dir 로 end 하라(자동으로 닫지 않는다 · F-758)")
                # 시작을 부르지 않은 실행도 한 행 남긴다(F-1194) — 방식 · 걸린 시간은 모른다(mode unknown 은 리포트에서 따로 센다)
                print(f"START_MISSING {args.skill} (run {rid}) — start was not recorded · 끝 시각만 남긴다(mode {UNKNOWN})", file=sys.stderr)
                write_marker(pdir, {"run_id": rid, "attempt": 1, "skill": args.skill, "mode": UNKNOWN, "started_at": now_iso(),
                                    "session_id": session_of(env) or None, "work_dir": real_work_dir(args.work_dir)})
                markers, unstarted = open_markers(pdir, rid), True
            else:
                print(f"RUN {rid} already ended (attempt {max(done)})")
                return 0
        for attempt, _, path in markers[:-1]:   # start 가 앞 표지를 닫으므로 보통 없다
            close_marker(pdir, path, rid, attempt, "interrupted", None, env, args.projects_root, skill=args.skill)
        attempt, _, path = markers[-1]
        gates = args.gate_issues
        since = None if unstarted else _epoch(read_marker(path).get("started_at"))   # 시작을 모르면 경계도 모른다 — 지금 시각을 경계로 쓰면 앞서 한 일이 0 으로 세어진다
        if gates is None and args.skill == "fz-review" and args.status == "completed" and since is not None:   # 이번 시도가 끝까지 돌아 쓴 표만
            gates = gate_table_counts(args.work_dir, since) or None
        if gates:
            gates = canonical_gates(args.skill, gates)
        if gates is None and args.skill in REVIEW_SKILLS and args.status == "completed":
            print(f"GATE_ISSUES_MISSING {args.skill} — Gate 칸 없이 끝났다(리포트 Gate 기여도의 기록 덮임에서 빠진다 · 막지 않는다)",
                  file=sys.stderr)
        try:   # 막지 않는 안내 — 레지스트리 조회 실패(권한 등)는 미측정 한 줄로 두고 아래 기록 닫기로 간다
            if args.skill == "fz-peer-review" and args.status == "completed":
                note = findings_nudge(args.work_dir, since, env)
                if note:
                    print(note, file=sys.stderr)
            note = signal_nudge(args.skill, transcript_of(session_of(env), args.projects_root), since, env)
        except OSError as e:
            note = f"RECORD_SIGNALS 미측정 {args.skill} — 레지스트리 조회 실패({type(e).__name__}) · 기록 신호를 손으로 대조한다(F-793 · 막지 않는다)"
        if note:
            print(note, file=sys.stderr)
        sizes = (plan_size(args.work_dir) if args.skill in PLAN_SIZE_AT_END
                 else read_marker(path).get("plan_size") if args.skill in PLAN_SIZE_AT_START else None)
        row = close_marker(pdir, path, rid, attempt, args.status, now_iso(), env, args.projects_root,
                           args.workflow_run_id, session_of(env), skill=args.skill,
                           gate_issues=gates, findings=args.findings, plan_sizes=sizes)
    print(f"RUN {rid} attempt {attempt} {args.status}" if row else f"RUN {rid} already ended (attempt {attempt})")
    return 0


def findings_nudge(work_dir, since, env):
    """피어 리뷰 기록 트리거 대조(F-793) — 문장 규칙만으로는 두 번(F-708 · F-793) 그 턴에 적지 않았다. GPT 단독 후보가 있는데
    이 시도 시작(since · epoch) 뒤 레지스트리 entries/ 에 쓴 파일이 0 이면 경고 한 줄. 레지스트리(FZ_FINDINGS_ROOT/entries)가 없으면 내지 않는다."""
    wd = real_work_dir(work_dir)
    try:
        gpt_only = json.loads(Path(wd, "merged.json").read_text(encoding="utf-8"))["summary"]["attribution"]["gpt_only"] if wd else None
    except (OSError, ValueError, KeyError, TypeError):
        gpt_only = None
    if not isinstance(gpt_only, int) or gpt_only < 1:
        return None
    root = env.get("FZ_FINDINGS_ROOT")
    if since is None or registry_entries(root) is None:   # 레지스트리 없는 사용자 — fz-guard FR 과 같이 env 가 있을 때만
        return None
    if entries_written_since(root, since):   # 같은 계수 함수 — 끊어진 링크에서 죽지 않는다
        return None
    return (f"FINDINGS_NUDGE fz-peer-review — GPT 단독 후보 {gpt_only}(merged.json) · 0건 재측정 미측정 · 레지스트리 신규 엔트리 "
            "0(이 시도 시작 뒤 쓴 entries/*.md) — 이번 실행의 기록 트리거를 fz-findings 에 적었는가(F-793 · 막지 않는다)")


SIGNAL_UNRUN = re.compile(r"^UNRUN\b", re.M)
SIGNAL_GPT = re.compile(r"^GATE-PASS contract_ok issues=(\d+)", re.M)
SIGNAL_EXIT2 = re.compile(r"Exit code 2(?:\n|\Z)")   # Bash 가 비영 exit 결과 앞에 붙이는 머리 — UNRUN 머리 줄 없는 검사기 exit 2 를 1줄로 센다(T5 · F-793)
SCRIPT_PATH = re.compile(r"((?:.*/)?)scripts/([\w.-]+\.(?:py|sh))")   # 단어 전체가 scripts/ 실행 파일 경로 — 앞 칸 = 경로 머리
DURATION = re.compile(r"^\d+(?:\.\d+)?[smhd]?$")   # timeout 의 시간 인자
SHELLS = {"bash", "sh", "zsh", "dash", "source", "."}
PY_OPT_ARG = {"-W", "-X", "--check-hash-based-pycs"}   # 값을 받는 python 옵션 — 다음 단어는 스크립트가 아니다(F-990)
TIMEOUT_OPT_ARG = {"-s", "-k", "--signal", "--kill-after"}   # timeout 은 공용 래퍼 표에 없다 — 여기서 벗긴다
DECLARE = {"export", "local", "readonly", "declare"}
VARREF = re.compile(r"\$\{?(\w+)\}?")   # 단어 전체가 변수 하나
ENTRY_SLUG = re.compile(r"^(F-\d{3,}[a-z]?)-[a-z0-9-]+$")   # check_findings_hygiene.SLUG 와 같은 문법 — 엔트리 파일 이름(.md 앞)
SIGNAL_KINDS = ("UNRUN", "GPT issues>0", "사용자 불평")


def _is_plugin_script(word):
    """단어가 이 플러그인 scripts/ 실행 파일인가 — 글자 그대로의 절대 경로(~ 포함)는 플러그인 루트 실경로 아래일 때만 ·
    변수 · 명령 치환($FZ_PLUGIN_ROOT · $SUB)으로 시작하는 경로와 상대 경로는 basename 으로 본다."""
    m = SCRIPT_PATH.fullmatch(word)
    if not m or not (PLUGIN_ROOT / "scripts" / m.group(2)).is_file():
        return False
    if m.group(1).startswith(("/", "~")):
        where = os.path.realpath(os.path.expanduser(m.group(1) + "scripts"))
        return os.path.dirname(where) == os.path.realpath(PLUGIN_ROOT)
    return True


def _word_value(w, paths):
    """단어 값 — 펼쳐지는 `$L` 한 단어는 앞 대입(paths)이 담은 스크립트 경로로 본다."""
    m = VARREF.fullmatch(w.text) if w.expands else None
    return paths.get(m.group(1), w.text) if m else w.text


def _mentions_plugin_script(text):
    """명령 자리를 모를 때(토크나이저가 못 읽은 꼴) — 따옴표를 지운 단어 중 플러그인 스크립트가 하나라도 있는가."""
    return any(_is_plugin_script(w) for w in re.findall(r"[^\s();<>|&]+", text.replace('"', "").replace("'", "")))


def _runs_plugin_script(c, paths):
    """명령 하나(shell_tokens.Cmd)가 플러그인 scripts/ 실행 파일을 실행하는가 — 명령 자리나 인터프리터의 첫 인자만 본다(F-988).
    예약어 · 앞 대입 · 리다이렉트 · 공용 래퍼(env · nohup …)는 토크나이저가 벗겼다. timeout 은 공용 표에 없어 여기서 벗기고,
    python 의 값 받는 옵션(`-W 값`)은 값까지 건너뛰고(F-990), 셸 -c 뒤 문자열은 안쪽 명령으로 다시 판정한다.
    경로를 인자로 읽기만 하는 명령(grep · sed · cat …)은 실행이 아니다."""
    ws, i = [c.name] + list(c.args), 0
    while i < len(ws) and os.path.basename(ws[i].text) == "timeout":
        i += 1
        while i < len(ws) and (ws[i].text.startswith("-") or DURATION.match(ws[i].text)):
            i += 1 + (ws[i].text in TIMEOUT_OPT_ARG)
    if i >= len(ws):
        return False
    head, rest = _word_value(ws[i], paths), ws[i + 1:]
    name = os.path.basename(head)
    if name in SHELLS or re.fullmatch(r"python[\d.]*", name):
        j = 0
        while j < len(rest):
            t = rest[j].text
            if not t.startswith("-") or t == "-":
                return _is_plugin_script(_word_value(rest[j], paths))
            if name in SHELLS and re.fullmatch(r"-[a-z]*c", t):
                return j + 1 < len(rest) and _plugin_command(rest[j + 1].text)
            if name not in SHELLS and t in ("-c", "-m"):
                return False   # 코드 문자열 · 모듈 — 스크립트 파일이 아니다
            j += 1 + (t in PY_OPT_ARG)
        return False
    return _is_plugin_script(head)


def _plugin_command(cmd: str) -> bool:
    """플러그인 scripts/ 실행 파일을 실행한 명령인가 — self-test · 러너 run.sh 는 시험 출력이라 뺀다.
    단어 · 연산자 · 치환 경계와 명령 자리는 공용 셸 토크나이저(shell_tokens · F-458)가 정한다(F-990) — 따옴표 안 `;` 는 글자이고
    `$( … )` 안쪽 명령은 깊이 +1 명령으로 나온다. 대입만 있는 명령은 스크립트 경로를 담은 변수를 기억한다(다른 값을 대입하면 잊는다).
    ⛔ 토크나이저가 못 읽은 꼴(Unknown · 확신 없는 명령)은 명령 자리를 모른다 — 그 토막에 플러그인 스크립트 단어가 있으면 센다(기록
    넛지는 막지 않는다 · 놓치는 쪽보다 더 세는 쪽이 싸다). 외부 절대 경로는 그때도 세지 않는다."""
    if "--self-test" in cmd or "run.sh" in cmd:
        return False
    toks = shell_tokens.lex(cmd) if shell_tokens is not None else None
    if toks is None or shell_tokens.is_unknown(toks):
        return _mentions_plugin_script(cmd)
    paths, seg = {}, []
    for t in toks + [None]:
        if t is not None and not isinstance(t, shell_tokens.Op):
            seg.append(t)
            continue
        for c in shell_tokens.commands(seg) if seg else []:
            if c.unsure and _mentions_plugin_script(cmd[seg[0].start:seg[-1].end]):
                return True
            if c.name is not None and not c.unsure and _runs_plugin_script(c, paths):
                return True
        words = [w for w in seg if isinstance(w, shell_tokens.Word)]
        names = words[1:] if words[:1] and not words[0].quoted and words[0].text in DECLARE else words
        if names and all(w.assign for w in names):   # 대입만 있는 명령 — 스크립트 경로를 담은 변수를 기억한다
            for w in names:
                k, v = w.text.split("=", 1)
                v = _word_value(w._replace(text=v), paths)
                if SCRIPT_PATH.fullmatch(v):
                    paths[k] = v
                else:
                    paths.pop(k, None)
        seg = []
    return False


def _result_text(content) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "\n".join(str(b.get("text") or "") for b in content if isinstance(b, dict) and b.get("type") == "text")
    return ""


def record_signals(transcript, since):
    """기록 신호 계수 한 곳(F-793) — end 의 FINDINGS_NUDGE 와 findings_candidates friction 의 RECORD_GAP 이 같이 부른다.
    대화록 원본 사건(type user — 같은 결과를 싣는 시각 없는 api-request-blob 사본은 읽지 않고 · 같은 tool_use_id 는 첫 줄만 · F-981)의 도구 결과에서 (가) 플러그인 scripts/ 실행 파일을 부른 Bash 명령의 `UNRUN` 머리 줄(머리 줄 없이 `Exit code 2` 로 시작한 결과 = 검사기 판정 불가는 1줄 · T5) (나) `GATE-PASS contract_ok issues=N`(N>0) 줄 —
    (나) 는 명령을 가리지 않는다(백그라운드 GPT 의 판정 줄은 로그로만 와서 tail · cat · Read 로 읽는다) · 둘 다 --self-test · 러너 run.sh
    시험 출력은 뺀다 — 과 (다) 하네스 비용 · 필요성을 불평한 사람 프롬프트(fz_readers.cost_complaint · 같은 uuid 는 첫 줄만 · F-1275)를,
    사건 시각이 since(epoch) 이상인 것만 센다.
    → ({종류: 줄 수}, "") · 미측정이면 (None, 사유) — 대화록 없음 · 못 읽음 · 판독 불가 줄 · 신호 줄의 시각 판독 불가 · 신호가 있는데 경계 없음."""
    if transcript is None:
        return None, "대화록 없음"
    if fz_readers is None:
        return None, "공용 판독기 없음"
    cmds, hits, seen = {}, [], set()
    try:
        with open(transcript, encoding="utf-8", errors="replace") as fh:
            for line in fh:
                if '"tool_use"' not in line and '"tool_result"' not in line and '"user"' not in line and '"queued_command"' not in line:
                    continue   # 명령 · 결과 · 사람 글이 없는 줄은 풀지 않는다(긴 대화록) — 신호 없는 첫 결과도 그 id 를 등록해야 사본을 거른다(F-993)
                try:
                    ev = json.loads(line)
                except ValueError:
                    return None, "판독 불가 줄"
                said = fz_readers.human_prompt(ev)
                if said and ("uuid", ev.get("uuid")) not in seen:
                    if ev.get("uuid") is not None:
                        seen.add(("uuid", ev["uuid"]))
                    if fz_readers.cost_complaint(said[1]):
                        hits.append((None, ev.get("timestamp"), {"사용자 불평": 1}))
                msg = ev.get("message") if isinstance(ev, dict) else None
                content = msg.get("content") if isinstance(msg, dict) else None
                for b in content if isinstance(content, list) else []:
                    if not isinstance(b, dict):
                        continue
                    if b.get("type") == "tool_use" and b.get("name") == "Bash" and isinstance(b.get("input"), dict):
                        cmds.setdefault(b.get("id"), str(b["input"].get("command") or ""))
                    elif b.get("type") == "tool_result" and ev.get("type") == "user":   # F-981 — 원본 사건만(시각 없는 api-request-blob 사본 제외)
                        uid = b.get("tool_use_id")
                        if uid is not None and uid in seen:
                            continue   # 재개 사본 — 같은 결과를 다시 싣는다
                        seen.add(uid)
                        text = _result_text(b.get("content"))
                        n = {"UNRUN": len(SIGNAL_UNRUN.findall(text)) or int(SIGNAL_EXIT2.match(text) is not None),
                             "GPT issues>0": sum(int(m.group(1)) > 0 for m in SIGNAL_GPT.finditer(text))}
                        if any(n.values()):
                            hits.append((b.get("tool_use_id"), ev.get("timestamp"), n))
    except OSError as e:
        return None, f"대화록을 못 읽었다({type(e).__name__})"
    counts = dict.fromkeys(SIGNAL_KINDS, 0)
    for uid, stamp, n in hits:
        cmd = cmds.get(uid, "")
        if "--self-test" in cmd or "run.sh" in cmd:
            continue   # 시험 출력
        if not _plugin_command(cmd):
            n.pop("UNRUN", None)
        if not any(n.values()):
            continue
        at = _epoch(stamp) if stamp else None
        if at is None:
            return None, "신호 줄의 시각 판독 불가"
        if since is None:
            return None, "경계 시각 없음"
        if at >= since:
            for kind, v in n.items():
                counts[kind] += v
    return counts, ""


def signal_summary(counts) -> str:
    return " · ".join(f"{k} {v}줄" for k, v in counts.items() if v)


def registry_entries(root):
    """레지스트리 entries/ 폴더 경로 · 레지스트리가 없으면(env 없음 · 경로 없음 · 폴더 아님) None. 그 밖의 조회 실패(권한 · EIO)는 OSError 로
    올린다 — `Path.is_dir()` 는 3.14 에서 모든 OSError 를 False 로 삼켜 조회 실패를 '레지스트리 없음'으로 만든다(F-793)."""
    if not root:
        return None
    entries = Path(root, "entries")
    try:
        return entries if stat.S_ISDIR(os.stat(entries).st_mode) else None
    except (FileNotFoundError, NotADirectoryError):
        return None


def entries_written_since(root, since):
    """레지스트리 엔트리(이름 문법 F-NNN[a-z]-slug.md 인 파일 — .md 이름 폴더 · 문법 밖 이름은 아니다 · F-986) 가운데 mtime 이
    since(epoch) 이상인 수 — 재관측 절을 붙인 기존 엔트리도 센다. 레지스트리가 없으면 None.
    사라진 파일(끊어진 링크 · 그 사이 지움)은 없는 엔트리로 건너뛰고, 그 밖의 조회 실패(폴더 · 엔트리 권한 등)는 OSError 로 올린다 —
    호출자가 미측정으로 낸다. 순회는 os.scandir 다(glob 은 폴더를 읽지 못해도 빈 목록을 낸다 · F-793)."""
    entries = registry_entries(root)
    if entries is None:
        return None
    n = 0
    with os.scandir(entries) as it:
        for e in it:
            if not (e.name.endswith(".md") and ENTRY_SLUG.match(e.name[:-3])):
                continue
            try:
                n += e.is_file() and e.stat().st_mtime >= since
            except FileNotFoundError:   # 끊어진 링크 · 그 사이 지워진 파일 — 없는 엔트리다
                continue
    return n


def signal_nudge(skill, transcript, since, env):
    """기록 신호 대조(F-793) — 이 시도 시작(since) 뒤 기록 신호가 있는데 레지스트리 entries/ 에 그 뒤 쓴 파일이 0 이면 FINDINGS_NUDGE 한 줄 ·
    신호를 재지 못하면 RECORD_SIGNALS 미측정 한 줄. 레지스트리(FZ_FINDINGS_ROOT/entries)가 없으면 내지 않는다."""
    root = env.get("FZ_FINDINGS_ROOT")
    if registry_entries(root) is None:
        return None
    counts, why = record_signals(transcript, since)
    if counts is None:
        return f"RECORD_SIGNALS 미측정 {skill} — {why} · 기록 신호를 손으로 대조한다(F-793 · 막지 않는다)"
    if not sum(counts.values()) or entries_written_since(root, since):
        return None
    return (f"FINDINGS_NUDGE {skill} — 기록 신호 {signal_summary(counts)}(이 시도 시작 뒤 대화록) · 레지스트리 신규 엔트리 0"
            "(이 시도 시작 뒤 쓴 entries/*.md) — 그 신호를 fz-findings 에 적었는가(F-793 · 막지 않는다)")


def open_elsewhere(env, skill: str, pid: str) -> str:
    """같은 세션 · 같은 스킬의 열린 표지가 다른 실행 키 아래 있는가(F-758) — start 는 --work-dir 없이 · end 는 있게 부르면 키가 갈린다.
    세션을 모르면 대조하지 않는다(다른 세션 표지를 가리키면 엉뚱한 안내가 된다)."""
    sid = session_of(env)
    if not sid:
        return ""
    found = []
    for path in sorted(state_root(env).glob("*/open/*.json")):
        if path.parent.parent.name == pid:
            continue
        try:
            m = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if isinstance(m, dict) and m.get("session_id") == sid and m.get("skill") == skill:
            found.append(f"RUN {m.get('run_id')} (work_dir={m.get('work_dir') or '없음'})")
    return " · ".join(found)


def marker_epoch(path: Path, marker: dict) -> float:
    with contextlib.suppress(TypeError, ValueError):
        return datetime.strptime(marker.get("started_at"), TS_FORMAT).replace(tzinfo=timezone.utc).timestamp()
    return path.stat().st_mtime


def cmd_sweep(args, env) -> int:
    root = state_root(env)
    cutoff = time.time() - args.older_than_hours * 3600.0
    closed = 0
    pdirs = sorted(p for p in root.iterdir() if (p / OPEN_DIR).is_dir()) if root.is_dir() else []
    for pdir in pdirs:
        with locked(pdir):
            for attempt, rid, path in open_markers(pdir):
                if marker_epoch(path, read_marker(path)) > cutoff:
                    continue
                if close_marker(pdir, path, rid, attempt, "interrupted", None, env, args.projects_root):
                    closed += 1
    print(f"SWEEP closed {closed}")
    return 0


def cmd_handoff(args, env) -> int:
    """단계 경계 인계 판정(머리 docstring handoff) — 읽기만 한다. 넷이 모두 참일 때만 stdout 한 줄 · 그 밖은 0줄 · exit 0.

    가장 최근 행 = 그 작업 폴더 runs.jsonl 의 마지막 행(append 순서)이다. 작업 폴더의 행은 pipeline_id(그 폴더 실경로의 해시)
    한 폴더에 모이므로 다른 pipeline 폴더는 보지 않는다. 줄의 work_dir 은 받은 인자 그대로다 — /fz 가 다음 명령에 옮겨 쓴다.
    세션은 둘 다 있고 같아야 한다 — reusable(한쪽을 모르면 나이만 본다)과 다르다: 모르는 세션의 완료 행으로는 넘기지 않는다.
    모르는 --from · --next 는 Unavailable 로 올린다(stderr 한 줄 · stdout 0줄) — 오류가 받은 인자를 가리킨다(canonical_skill 의 flag).
    """
    if env.get(STAGE_HANDOFF_ENV) != HANDOFF_MODE:   # 미설정 · 빈 값 · 미지원 값(bg 포함) — 아무것도 읽지 않는다
        return 0
    frm, nxt = canonical_skill(args.from_skill, "--from"), canonical_skill(args.next_skill, "--next")
    sid = session_of(env)
    wd = real_work_dir(args.work_dir)
    if not sid or not wd or not os.path.isdir(wd):
        return 0
    pdir = state_root(env) / pipeline_id(args.work_dir, env)
    if not pdir.is_dir():   # 그 작업 폴더의 기록이 없다 — locked 는 폴더를 만들므로 먼저 본다
        return 0
    with locked(pdir):   # end 의 행 append · 표지 삭제와 엇갈려 읽지 않는다
        last = None if open_markers(pdir) else last_row(pdir)   # ④ 새 시도가 열려 있다 · 마지막 줄이 깨졌다 — 옛 completed 로 넘기지 않는다
    if not last or last.get("status") != "completed" or last.get("skill") != frm or last.get("session_id") != sid:   # ① ② ③
        return 0
    print(f"HANDOFF next={nxt} work_dir={args.work_dir} mode={HANDOFF_MODE}")
    return 0


COMMANDS = {"start": cmd_start, "end": cmd_end, "sweep": cmd_sweep, "handoff": cmd_handoff}


# ── 인자 ────────────────────────────────────────────────────────────────────
def _matching(pattern, what: str):
    def check(value: str) -> str:
        if not pattern.fullmatch(value):
            raise argparse.ArgumentTypeError(f"{what} 형식이 아니다: {value!r}")
        return value
    return check


def _hours(value: str) -> float:
    try:
        hours = float(value)
    except ValueError:
        raise argparse.ArgumentTypeError(f"시간 수가 아니다: {value!r}")
    if hours < 0:
        raise argparse.ArgumentTypeError(f"0 이상이어야 한다: {value!r}")
    return hours


def _gate_issue(value: str) -> tuple:
    """`GATE=N` → (GATE, N) · `GATE=-` → (GATE, None)(미실행). 마지막 `=` 에서 가른다 — Gate 이름에는 공백 · 괄호가 들어간다."""
    gate, sep, count = value.rpartition("=")
    gate, count = " ".join(gate.split()), count.strip()
    if not sep or not gate or len(gate) > GATE_MAX or not gate.isprintable() or not (count == "-" or COUNT_RE.fullmatch(count)):
        raise argparse.ArgumentTypeError(f"GATE=N|-(이름 {GATE_MAX}자 이하 · N 은 0 이상 정수 · - 는 미실행) 형식이 아니다: {value!r}")
    return gate, None if count == "-" else int(count)


REVIEW_SKILLS = ("fz-review", "fz-peer-review")   # Gate 칸을 남기는 리뷰 계열
GATE_TABLE = ("review", "self-review.md")         # fz-review 산출물 — `## Harness Metrics` 의 `| Gate | 이슈 발견 | … |` 표


# fz-review 의 게이트 이름 목록 — skills/fz-review/SKILL.md § Harness Metrics 표와 같다. 판정이 10회 기록을 기다리므로 이름이 갈라지면 닿지 못한다.
GATE_NAMES = {"fz-review": ("4-K Transformation", "Zero-Exception Thread", "Parameter Presence", "Wrapper Scope Minimality",
                            "Default-Deny violation", "Confident Error (cross-model 불일치)")}


def canonical_gate(skill: str, name: str) -> str:
    """갈라진 게이트 이름을 목록의 이름으로 — 머리의 `Gate <숫자>` 를 떼고, 낱말 둘 이상이 목록 이름 하나의 앞부분과 같으면 그 이름이다.
    낱말 하나(`4`)는 4-K 의 앞부분이지만 다른 게이트(Gate 4)라 합치지 않는다. 모르는 이름은 그대로 둔다."""
    name = re.sub(r"^Gate (?=\d)", "", name)
    words = re.findall(r"\w+", name.lower())
    hits = [g for g in GATE_NAMES.get(skill, ()) if len(words) > 1 and re.findall(r"\w+", g.lower())[:len(words)] == words]
    return hits[0] if len(hits) == 1 else name


def canonical_gates(skill: str, gates: dict) -> dict:
    """행 하나의 {Gate: N | None} 를 목록 이름으로 모은다. 같은 이름이 되면 건수를 더하고, 미실행(None)은 실행한 쪽에 진다."""
    out = {}
    for gate, n in gates.items():
        key = canonical_gate(skill, gate)
        old = out.get(key)
        out[key] = n if old is None else old if n is None else old + n
    return out


def gate_table_counts(work_dir, since) -> dict:
    """fz-review 산출물의 Harness Metrics 표 → {Gate: N | None}. 표가 없거나 건수 칸 하나라도 정수 · `-` 가 아니면 {}(채우지 않는다).
    since(epoch) 뒤에 고친 표만 읽는다 — 같은 작업 폴더의 앞 시도가 남긴 표를 이번 실행의 근거로 세지 않는다."""
    wd = real_work_dir(work_dir)
    if not wd:
        return {}
    table = Path(wd).joinpath(*GATE_TABLE)
    try:
        if table.stat().st_mtime < since:
            return {}
        text = table.read_text(encoding="utf-8")
    except (OSError, ValueError):
        return {}
    m = re.search(r"^## Harness Metrics[ \t]*$(.*?)(?=^## |\Z)", text, re.M | re.S)
    rows = [[c.strip() for c in ln.strip().strip("|").split("|")] for ln in (m.group(1) if m else "").splitlines() if ln.lstrip().startswith("|")]
    if len(rows) < 3 or rows[0][:2] != ["Gate", "이슈 발견"]:
        return {}
    out = {}
    for row in rows[2:]:
        if len(row) < 2 or not row[0] or len(row[0]) > GATE_MAX or row[0] in out:
            return {}
        if row[1] == "-":
            out[row[0]] = None
        elif COUNT_RE.fullmatch(row[1]):
            out[row[0]] = int(row[1])
        else:
            return {}
    return out


class _GateIssues(argparse.Action):
    """여러 번 받은 `--gate-issues` 를 {GATE: N} 로 모은다. 같은 GATE 가 두 번이면 어느 값인지 모르므로 인자 오류다."""

    def __call__(self, parser, namespace, values, option_string=None):
        gate, count = values
        found = dict(getattr(namespace, self.dest) or {})
        if gate in found:
            parser.error(f"{option_string} 에 같은 Gate 가 두 번 있다: {gate!r}")
        found[gate] = count
        setattr(namespace, self.dest, found)


def _findings(value: str) -> dict:
    """`gpt=N,claude=N,convergent=N` → 행 findings. 셋 다 받아야 하고 total 은 받지 않고 합으로 계산한다."""
    parts = {}
    for item in value.split(","):
        key, sep, count = item.partition("=")
        key = key.strip()
        if not sep or key not in FINDINGS_PARTS or key in parts or not COUNT_RE.fullmatch(count.strip()):
            raise argparse.ArgumentTypeError(
                f"gpt=N,claude=N,convergent=N 형식이 아니다(total 은 합으로 계산하므로 받지 않는다): {value!r}")
        parts[key] = int(count)
    if set(parts) != set(FINDINGS_PARTS):
        raise argparse.ArgumentTypeError(f"gpt · claude · convergent 셋을 다 준다 — 빠진 것 {sorted(set(FINDINGS_PARTS) - set(parts))}")
    row = {FINDINGS_PARTS[key]: parts[key] for key in FINDINGS_PARTS}
    row[FINDINGS_TOTAL] = sum(parts.values())
    return row


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description="스킬 실행 기록기 — 시도 1회 = runs.jsonl 1행")
    ap.add_argument("--self-test", action="store_true")
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--projects-root", default=DEFAULT_PROJECTS, help="세션 트랜스크립트 루트(model · effort 판독)")
    common.add_argument("--strict", action="store_true", help="기록 불가를 exit 1 로 낸다(테스트용)")
    sub = ap.add_subparsers(dest="cmd")
    skill = _matching(SKILL_RE, "스킬 이름")
    s = sub.add_parser("start", parents=[common], help="스킬 첫 단계 — WORK_DIR 이 정해진 직후")
    s.add_argument("--skill", required=True, type=skill)
    s.add_argument("--deep", action="store_true", help="사용자가 --deep 을 말한 실행(행 mode = deep · 없으면 base)")
    s.add_argument("--work-dir")
    s.add_argument("--reuse-open", action="store_true",
                   help="그 run_id 의 가장 새 열린 시도를 닫지 않고 그대로 쓴다(같은 실행 안에서 다시 부르는 호출자) — "
                        f"연 지 {RUN_OPEN_STALE_HOURS:g}시간 미만이고 세션 id 가 같을 때만(한쪽 세션을 모르면 나이만 본다) · 아니면 보통 start")
    e = sub.add_parser("end", parents=[common], help="완료 보고 직전")
    e.add_argument("--skill", required=True, type=skill)
    e.add_argument("--work-dir")
    e.add_argument("--status", required=True, choices=RUN_STATUSES)
    e.add_argument("--workflow-run-id", type=_matching(WF_RE, "workflow runId(wf_…)"))
    e.add_argument("--gate-issues", type=_gate_issue, action=_GateIssues, metavar="GATE=N",
                   help="Gate 하나의 이슈 수 — 여러 번 준다(experiment-log.md §5.4 · 주지 않으면 미기록)")
    e.add_argument("--findings", type=_findings, metavar="gpt=N,claude=N,convergent=N",
                   help="교차 검증 발견 수 — total 은 합으로 계산한다(주지 않으면 미기록)")
    w = sub.add_parser("sweep", parents=[common], help="오래 열린 표지를 interrupted 로 닫는다")
    w.add_argument("--older-than-hours", type=_hours, default=RUN_OPEN_STALE_HOURS)
    h = sub.add_parser("handoff", parents=[common], help=f"단계 경계 인계 판정 — env {STAGE_HANDOFF_ENV}={HANDOFF_MODE} 일 때만 · 읽기 전용")
    h.add_argument("--from", dest="from_skill", required=True, type=skill, help="승인된 체인의 앞 단계 스킬")
    h.add_argument("--work-dir", required=True)
    h.add_argument("--next", dest="next_skill", required=True, type=skill, help="다음 단계 스킬")
    return ap


# ── self-test ───────────────────────────────────────────────────────────────
CANARY = "CANARY-7f3a-본문"   # 가짜 트랜스크립트의 프롬프트 · 본문에만 둔다 — 행에 나타나면 본문 복제다
STRIP_ENV = ("CLAUDE_CODE_EFFORT_LEVEL", "CLAUDE_EFFORT", "FZ_RUN_STATE", "CLAUDE_CODE_SESSION_ID", STAGE_HANDOFF_ENV)   # 인계 스위치 — 바깥 값이 셀에 새지 않게


def self_test() -> int:
    """case 마다 `<case>: PASS|FAIL <why>` 한 줄, 끝에 `run_metrics self-test: PASS|FAIL (k/n)`. case 마다 임시 FZ_RUN_STATE."""
    with tempfile.TemporaryDirectory(prefix="fz-run-metrics-st-") as td:
        base = Path(td)
        sid = "selftest-session-0001"
        projects = base / "projects"
        (projects / "-selftest").mkdir(parents=True)
        (projects / "-selftest" / f"{sid}.jsonl").write_text(
            json.dumps({"type": "user", "message": {"role": "user", "content": CANARY}}, ensure_ascii=False) + "\n"
            + json.dumps({"type": "assistant", "effort": "high",
                          "message": {"id": "m1", "model": "claude-selftest-model",
                                      "content": [{"type": "text", "text": CANARY}],
                                      "usage": {"input_tokens": 11, "output_tokens": 13}}}, ensure_ascii=False) + "\n"
            + json.dumps({"type": "assistant", "message": {"id": "m2", "model": "<synthetic>", "content": []}}) + "\n",
            encoding="utf-8")
        me = str(Path(__file__).resolve())

        def env_for(state, session=sid):
            env = {k: v for k, v in os.environ.items() if k not in STRIP_ENV}
            env.update({"FZ_RUN_STATE": str(state), "CLAUDE_CODE_SESSION_ID": session, "PYTHONDONTWRITEBYTECODE": "1"})
            if not session:   # 세션 id 를 모르는 호출 — 빈 값으로 두지 않고 변수를 뺀다
                del env["CLAUDE_CODE_SESSION_ID"]
            return env

        def argv(*args, strict=True):
            return [sys.executable, "-B", me, *args, "--projects-root", str(projects)] + (["--strict"] if strict else [])

        def cli(state, *args, strict=True, session=sid):
            proc = subprocess.run(argv(*args, strict=strict), env=env_for(state, session), capture_output=True, text=True,
                                  timeout=120, stdin=subprocess.DEVNULL)
            return proc.returncode, proc.stdout, proc.stderr

        def start(state, skill, wd, *extra, strict=True):
            return cli(state, "start", "--skill", skill, 
                       "--work-dir", str(wd), *extra, strict=strict)

        def end(state, skill, wd, strict=True):
            return cli(state, "end", "--skill", skill, "--work-dir", str(wd), "--status", "completed", strict=strict)

        def rows_of(state):
            rows, bad = [], 0
            for path in sorted(Path(state).glob(f"*/{RUNS_FILE}")):
                for line in path.read_text(encoding="utf-8").splitlines():
                    try:
                        row = json.loads(line)
                    except ValueError:
                        bad += 1
                        continue
                    if isinstance(row, dict):
                        rows.append(row)
                    else:
                        bad += 1
            return rows, bad

        def c_concurrent():
            st, wd, n = base / "s-concurrent", base / "wd-concurrent", 8
            errors = []
            names = sorted(p.name for p in (SCRIPT_DIR.parent / "skills").iterdir() if (p / "SKILL.md").is_file())[:n]   # 정규화(F-532)는 모르는 이름을 거부한다
            for phase, extra in (("start", ()),
                                 ("end", ("--status", "completed"))):
                procs = [subprocess.Popen(argv(phase, "--skill", names[i], "--work-dir", str(wd), *extra),
                                          env=env_for(st), stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                          text=True, stdin=subprocess.DEVNULL) for i in range(n)]
                for proc in procs:
                    _, err = proc.communicate(timeout=120)
                    if proc.returncode != 0:
                        errors.append(f"{phase} rc={proc.returncode} {err.strip()[-120:]}")
            rows, bad = rows_of(st)
            left = list(st.glob(f"*/{OPEN_DIR}/*.json"))
            run_ids = {r.get("run_id") for r in rows}
            pipelines = {r.get("pipeline_id") for r in rows}
            ok = (not errors and bad == 0 and len(rows) == n and len(run_ids) == n and len(pipelines) == 1 and not left
                  and all(r.get("attempt") == 1 and r.get("status") == "completed" for r in rows))
            return ok, f"rows={len(rows)} bad_lines={bad} run_ids={len(run_ids)} open={len(left)} errors={errors[:2]}"

        def c_duplicate_end():
            st, wd = base / "s-dup", base / "wd-dup"
            first, second, third = start(st, "fz-search", wd), end(st, "fz-search", wd), end(st, "fz-search", wd)
            rows, bad = rows_of(st)
            ok = ((first[0], second[0], third[0]) == (0, 0, 0) and "already ended" in third[1] and bad == 0
                  and len(rows) == 1 and rows[0].get("status") == "completed")
            return ok, f"rc={first[0]},{second[0]},{third[0]} rows={len(rows)} third={third[1].strip()!r} {third[2].strip()[-120:]}"

        def c_interrupted():
            st, wd = base / "s-int", base / "wd-int"
            first, second = start(st, "fz-search", wd), start(st, "fz-search", wd)
            rows, _ = rows_of(st)
            row = rows[0] if len(rows) == 1 else {}
            reopened = list(st.glob(f"*/{OPEN_DIR}/*.2.json"))
            got = [(r.get("attempt"), r.get("status")) for r in rows]
            ok = ((first[0], second[0]) == (0, 0) and len(rows) == 1 and row.get("status") == "interrupted"
                  and row.get("attempt") == 1 and row.get("ended_at") is None and len(reopened) == 1
                  and re.search(r"^RUN [0-9a-f]{12} attempt 2$", second[1], re.M) is not None)
            return ok, f"rc={first[0]},{second[0]} rows={got} open2={len(reopened)} out={second[1].strip()!r}"

        def c_write_failure():
            notes, ok = [], True
            blocker = base / "blocker"
            blocker.write_text("x", encoding="utf-8")
            roots = [("not-a-dir", blocker / "runs")]
            ro = base / "ro-root"
            if os.geteuid() != 0:   # root 는 0o555 폴더에도 쓴다 — 그때는 not-a-dir · append 만 판정한다
                ro.mkdir()
                ro.chmod(0o555)
                roots.append(("read-only", ro))
            try:
                for label, state in roots:
                    soft = start(state, "fz-search", base / "wd-wf", strict=False)
                    hard = start(state, "fz-search", base / "wd-wf", strict=True)
                    ok = (ok and soft[0] == 0 and hard[0] == 1
                          and all("RUN_METRICS_UNAVAILABLE" in res[2] for res in (soft, hard)))
                    notes.append(f"{label}: rc={soft[0]} strict rc={hard[0]}")
                state, wd = base / "s-append", base / "wd-append"
                opened = start(state, "fz-search", wd)
                for folder in state.glob(f"*/{OPEN_DIR}"):
                    (folder.parent / RUNS_FILE).mkdir()   # runs.jsonl 자리에 폴더 — end 의 읽기 · append 가 실패한다
                soft = end(state, "fz-search", wd, strict=False)
                ok = ok and opened[0] == 0 and soft[0] == 0 and "RUN_METRICS_UNAVAILABLE" in soft[2]
                notes.append(f"append: start rc={opened[0]} end rc={soft[0]}")
            finally:
                if ro.exists():
                    ro.chmod(0o755)
            return ok, " · ".join(notes)

        def c_no_body_copy():
            st, wd = base / "s-body", base / "wd-body"
            first = start(st, "fz-search", wd)
            second = end(st, "fz-search", wd)
            rows, _ = rows_of(st)
            row = rows[0] if len(rows) == 1 else {}
            extra = sorted(set(row) - set(ROW_KEYS))
            blob = json.dumps(row, ensure_ascii=False)
            ok = ((first[0], second[0]) == (0, 0) and len(rows) == 1 and not extra and CANARY not in blob
                  and row.get("model") == "claude-selftest-model" and row.get("effort") == "high")
            return ok, (f"rows={len(rows)} extra={extra} model={row.get('model')!r} "
                        f"effort={row.get('effort')!r} canary_copied={CANARY in blob}")

        def c_mode_base_deep():
            st, wd = base / "s-mode", base / "wd-mode"
            outs = [start(st, "fz-review", wd), end(st, "fz-review", wd), start(st, "fz-review", wd, "--deep"), end(st, "fz-review", wd)]
            got = [r.get("mode") for r in sorted(rows_of(st)[0], key=lambda r: r["attempt"])]
            old = cli(st, "start", "--skill", "fz-review", "--mode", "light", "--work-dir", str(wd))
            return all(o[0] == 0 for o in outs) and got == ["base", "deep"] and old[0] == 2, f"modes={got} 옛 인자 rc={old[0]}(기대 2)"

        def c_resume_attempt():
            st, wd = base / "s-resume", base / "wd-resume"
            outs = [start(st, "fz-search", wd), end(st, "fz-search", wd), start(st, "fz-search", wd), end(st, "fz-search", wd)]
            rows, _ = rows_of(st)
            got = sorted((r.get("attempt"), r.get("status")) for r in rows if type(r.get("attempt")) is int)
            run_ids = {r.get("run_id") for r in rows}
            ok = (all(o[0] == 0 for o in outs) and len(rows) == 2 and len(run_ids) == 1
                  and got == [(1, "completed"), (2, "completed")]
                  and re.search(r"^RUN [0-9a-f]{12} attempt 2$", outs[2][1], re.M) is not None)
            return ok, f"rc={[o[0] for o in outs]} rows={got} run_ids={len(run_ids)}"

        def c_reuse_open():
            st, wd = base / "s-reuse", base / "wd-reuse"
            outs = [start(st, "fz-search", wd), start(st, "fz-search", wd, "--reuse-open")]
            first = sorted(p.name for p in st.glob(f"*/{OPEN_DIR}/*.json"))
            rows, _ = rows_of(st)
            kept = (len(first) == 1 and first[0].endswith(".1.json") and not rows
                    and re.search(r"^RUN [0-9a-f]{12} attempt 1 reused$", outs[1][1], re.M) is not None)
            outs += [end(st, "fz-search", wd), start(st, "fz-search", wd, "--reuse-open")]   # 열린 시도가 없으면 보통 start 와 같다
            after = sorted(p.name for p in st.glob(f"*/{OPEN_DIR}/*.json"))
            rows, _ = rows_of(st)
            ok = (all(o[0] == 0 for o in outs) and kept and len(after) == 1 and after[0].endswith(".2.json")
                  and [(r.get("attempt"), r.get("status")) for r in rows] == [(1, "completed")])
            return ok, f"rc={[o[0] for o in outs]} open={first} → {after} rows={len(rows)} out={outs[1][1].strip()!r}"

        def reuse_full(st, wd, session=sid):   # 앞 시도(light)와 다른 값의 --reuse-open — 새 시도가 열리면 이 값이 표지에 실린다
            return cli(st, "start", "--skill", "fz-search", "--deep",
                       "--work-dir", str(wd), "--reuse-open", session=session)

        def age_marker(st, attempt, hours):   # 열린 표지의 started_at 을 hours 시간 전으로 되돌린다
            for path in st.glob(f"*/{OPEN_DIR}/*.{attempt}.json"):
                marker = json.loads(path.read_text(encoding="utf-8"))
                marker["started_at"] = datetime.fromtimestamp(time.time() - hours * 3600.0, timezone.utc).strftime(TS_FORMAT)
                path.write_text(json.dumps(marker), encoding="utf-8")

        def state_of(st):   # ([(attempt, mode, session_id)] 열린 표지, [(attempt, status, mode)] 끝난 행)
            marks = [json.loads(p.read_text(encoding="utf-8")) for p in sorted(st.glob(f"*/{OPEN_DIR}/*.json"))]
            rows, _ = rows_of(st)
            return ([(m.get("attempt"), m.get("mode"), m.get("session_id")) for m in marks],
                    [(r.get("attempt"), r.get("status"), r.get("mode")) for r in rows])

        def reopened(outs, st, session=sid):   # 앞 시도는 interrupted 1행 · 이번 호출의 값으로 attempt 2 가 열렸다
            got = state_of(st)
            ok = (all(o[0] == 0 for o in outs) and got == ([(2, "deep", session or None)], [(1, "interrupted", "base")])
                  and re.search(r"^RUN [0-9a-f]{12} attempt 1 interrupted\nRUN [0-9a-f]{12} attempt 2$", outs[-1][1], re.M) is not None)
            return ok, f"rc={[o[0] for o in outs]} open={got[0]} rows={got[1]} out={outs[-1][1].strip()!r}"

        def c_reuse_open_other_session():
            st, wd = base / "s-reuse-other", base / "wd-reuse-other"
            other = "selftest-session-0002"   # 같은 작업 폴더를 다른 세션이 다시 연다 — 버려진 앞 시도를 이어 쓰지 않는다
            return reopened([start(st, "fz-search", wd), reuse_full(st, wd, session=other)], st, session=other)

        def c_reuse_open_stale():
            st, wd = base / "s-reuse-stale", base / "wd-reuse-stale"
            outs = [start(st, "fz-search", wd)]
            age_marker(st, 1, RUN_OPEN_STALE_HOURS + 1)   # 같은 세션이어도 sweep 기준보다 오래 열린 표지는 버려진 시도다
            outs.append(reuse_full(st, wd))
            return reopened(outs, st)

        def c_reuse_open_no_session():
            st, wd = base / "s-reuse-nosess", base / "wd-reuse-nosess"
            outs = [start(st, "fz-search", wd), reuse_full(st, wd, session="")]   # 호출 쪽 세션 모름 · 새 표지 → 나이만 본다
            fresh = re.search(r"^RUN [0-9a-f]{12} attempt 1 reused$", outs[1][1], re.M) is not None
            age_marker(st, 1, RUN_OPEN_STALE_HOURS + 1)
            outs.append(reuse_full(st, wd, session=""))   # 세션 모름 · 오래된 표지 → 닫고 새 시도(세션 없는 표지)
            stale, why = reopened(outs, st, session="")
            outs.append(reuse_full(st, wd))   # 표지 쪽 세션 모름 · 새 표지 → 그대로 쓴다
            again = (outs[-1][0] == 0 and state_of(st) == ([(2, "deep", None)], [(1, "interrupted", "base")])
                     and re.search(r"^RUN [0-9a-f]{12} attempt 2 reused$", outs[-1][1], re.M) is not None)
            return fresh and stale and again, f"fresh={fresh} stale={stale} again={again} {why} last={outs[-1][1].strip()!r}"

        def c_reuse_open_newest():
            st, wd = base / "s-reuse-newest", base / "wd-reuse-newest"
            outs = [start(st, "fz-search", wd)]
            for path in st.glob(f"*/{OPEN_DIR}/*.1.json"):   # 같은 run 의 열린 표지 둘 — 가장 새 것만 후보 · 나머지는 보통 start 처럼 닫는다
                marker = dict(json.loads(path.read_text(encoding="utf-8")), attempt=2)
                path.with_name(path.name[:-len(".1.json")] + ".2.json").write_text(json.dumps(marker), encoding="utf-8")
            outs.append(start(st, "fz-search", wd, "--reuse-open"))
            got = state_of(st)
            ok = (all(o[0] == 0 for o in outs) and got == ([(2, "base", sid)], [(1, "interrupted", "base")])
                  and re.search(r"^RUN [0-9a-f]{12} attempt 1 interrupted\nRUN [0-9a-f]{12} attempt 2 reused$", outs[1][1], re.M) is not None)
            return ok, f"rc={[o[0] for o in outs]} open={got[0]} rows={got[1]} out={outs[1][1].strip()!r}"

        def c_harness_fields():
            st, wd = base / "s-harness", base / "wd-harness"
            gate_b = "Confident Error (cross-model 불일치)"
            done = "--status", "completed"
            outs = [start(st, "fz-review", wd),
                    cli(st, "end", "--skill", "fz-review", "--work-dir", str(wd), *done, "--gate-issues", "Gate A=0",
                        "--gate-issues", f"{gate_b}=3", "--findings", "gpt=2, claude=1, convergent=4"),
                    start(st, "fz-plan", wd), end(st, "fz-plan", wd), start(st, "fz-code", wd)]
            bad = [cli(st, "end", "--skill", "fz-code", "--work-dir", str(wd), *done, *extra) for extra in (
                ("--gate-issues", "A=1", "--gate-issues", "A=2"), ("--gate-issues", "A=-1"), ("--gate-issues", "=1"),
                ("--findings", "gpt=1,claude=2"), ("--findings", "gpt=1,claude=2,convergent=3,total=6"))]
            rows, _ = rows_of(st)
            by_skill = {r.get("skill"): r for r in rows}
            review, plan = by_skill.get("fz-review", {}), by_skill.get("fz-plan", {})
            want_findings = {"gpt_unique_findings": 2, "claude_unique_findings": 1, "convergent_findings": 4, "total_findings": 7}
            ok = (all(o[0] == 0 for o in outs) and [b[0] for b in bad] == [2] * len(bad) and len(rows) == 2
                  and review.get("gate_issues") == {"Gate A": 0, gate_b: 3} and review.get("findings") == want_findings
                  and "gate_issues" not in plan and "findings" not in plan and "fz-code" not in by_skill)
            return ok, (f"rc={[o[0] for o in outs]} bad rc={[b[0] for b in bad]} rows={len(rows)} "
                        f"gate_issues={review.get('gate_issues')} findings={review.get('findings')} "
                        f"plain keys={sorted(set(plan) & {'gate_issues', 'findings'})}")

        def c_skill_alias():
            st = base / "st-alias"
            wd = base / "wd-alias"
            wd.mkdir()
            r1 = start(st, "plan", wd)
            r2 = end(st, "fz-plan", wd)
            rows = [json.loads(ln) for f in st.glob("*/runs.jsonl") for ln in f.read_text().splitlines() if ln.strip()]
            ok = r1[0] == 0 and r2[0] == 0 and len(rows) == 1 and rows[0]["skill"] == "fz-plan"
            return ok, f"rc={r1[0]},{r2[0]} rows={[r.get('skill') for r in rows]}"

        def c_unknown_skill():
            st = base / "st-unknown"
            wd = base / "wd-unknown"
            wd.mkdir()
            rc, _, err = start(st, "no-such-skill", wd)
            ok = rc == 1 and "RUN_METRICS_UNAVAILABLE" in err and "unknown --skill" in err and not list(st.glob("*/open/*"))
            return ok, f"rc={rc} err={err.strip()[:120]}"

        def c_end_key_split():
            # F-758 — start 를 --work-dir 없이 · end 를 --work-dir 로 부르면 키가 갈린다. 안내에 start 의 RUN id 가 나온다
            st = base / "st-split"
            wd = base / "wd-split"
            wd.mkdir()
            r1 = cli(st, "start", "--skill", "fz-plan", )
            rid = r1[1].split()[1] if r1[1].startswith("RUN ") else "?"
            rc, _, err = end(st, "fz-plan", wd)
            st2 = base / "st-split-none"
            wd2 = base / "wd-split-none"
            wd2.mkdir()
            rc2, _, err2 = end(st2, "fz-plan", wd2)
            ok = (r1[0] == 0 and rc == 1 and rid in err and "다른 키에 열려 있다" in err and "work_dir=없음" in err
                  and rc2 == 0 and "start was not recorded" in err2 and "다른 키" not in err2)
            return ok, f"start={r1[1].strip()[:60]} rc={rc} err={err.strip()[:160]} | none rc={rc2} err={err2.strip()[:80]}"

        def c_end_without_start():
            # F-1194 — 시작을 부르지 않은 리뷰의 end 도 한 행을 남긴다(UNAVAILABLE 0) · 두 번째 end 는 새 행을 만들지 않는다 · 언제 쓴 표인지 모르니
            # 폴더에 남은 Harness Metrics 표는 싣지 않는다 · 기록 신호는 '엔트리 0' 이 아니라 미측정이다
            st, wd = base / "st-nostart", base / "wd-nostart"
            (wd / "review").mkdir(parents=True)
            (wd / "review" / "self-review.md").write_text("## Harness Metrics\n| Gate | 이슈 발견 | 상세 |\n|---|---|---|\n| Zero-Exception Thread | 2 | x |\n", encoding="utf-8")
            r1, r2 = end(st, "fz-review", wd), end(st, "fz-review", wd)
            rows, _ = rows_of(st)
            row = rows[0] if len(rows) == 1 else {}
            ok = (r1[0] == r2[0] == 0 and "RUN_METRICS_UNAVAILABLE" not in r1[2] + r2[2] and "START_MISSING" in r1[2] and "already ended" in r2[1]
                  and row.get("status") == "completed" and row.get("mode") == UNKNOWN and "gate_issues" not in row and "FINDINGS_NUDGE" not in r1[2])
            return ok, f"rc={r1[0]},{r2[0]} rows={len(rows)} row={ {k: row.get(k) for k in ('status', 'mode', 'gate_issues')} } err={r1[2].strip()[:200]}"

        def c_active_min():
            t = base / "active.jsonl"
            def ev(ts, content, role="assistant"):
                return json.dumps({"type": role, "timestamp": ts, "message": {"role": role, "content": content}})
            t.write_text("\n".join([
                ev("2026-01-01T09:59:00Z", [{"type": "text", "text": "x"}]),
                ev("2026-01-01T10:05:00Z", [{"type": "tool_use", "id": "q1", "name": "AskUserQuestion", "input": {}}]),
                ev("2026-01-01T10:15:00Z", [{"type": "tool_result", "tool_use_id": "q1", "content": "a"}], "user"),
                ev("2026-01-01T10:28:00Z", [{"type": "tool_use", "id": "q2", "name": "AskUserQuestion", "input": {}}]),
                ev("2026-01-01T10:45:00Z", [{"type": "tool_result", "tool_use_id": "q2", "content": "b"}], "user"),
                ev("2026-01-01T10:50:00Z", [{"type": "tool_use", "id": "q3", "name": "AskUserQuestion", "input": {}}]),
            ]) + "\n")
            a = active_minutes(t, "2026-01-01T10:00:00Z", "2026-01-01T10:30:00Z")   # 30 − (10 + 2) = 18
            b = active_minutes(t, "2026-01-01T10:40:00Z", "2026-01-01T10:48:00Z")   # 8 − 5 = 3
            c = active_minutes(t, "2026-01-01T10:40:00Z", "2026-01-01T11:00:00Z")   # q3 미응답 → None
            d = active_minutes(t, "2026-01-01T10:30:00Z", "2026-01-01T10:00:00Z")   # 시각 이상 → None
            return (a, b, c, d) == (18.0, 3.0, None, None), f"got {(a, b, c, d)}"

        def c_active_long():
            # F-1465 — 시도 시작이 끝 4MB 밖에 있는 긴 기록도 잰다 · 기록 전체가 시작보다 늦으면 비운다 · 기록을 통째로 담지 않는다
            import tracemalloc
            t = base / "active-long.jsonl"
            ev = lambda ts, *content: json.dumps({"type": "user", "timestamp": ts, "message": {"role": "user", "content": list(content)}}) + "\n"   # noqa: E731
            pad = ev("2026-01-01T10:20:00Z", {"type": "text", "text": "x" * 1_000_000})
            t.write_text(ev("2026-01-01T09:59:00Z") + ev("2026-01-01T10:05:00Z", {"type": "tool_use", "id": "q", "name": "AskUserQuestion", "input": {}})
                         + ev("2026-01-01T10:15:00Z", {"type": "tool_result", "tool_use_id": "q", "content": "a"}) + pad * 11)
            tracemalloc.start()
            got = active_minutes(t, "2026-01-01T10:00:00Z", "2026-01-01T10:30:00Z"), active_minutes(t, "2026-01-01T09:30:00Z", "2026-01-01T10:30:00Z")
            peak = tracemalloc.get_traced_memory()[1]
            tracemalloc.stop()
            old = [_asked(t.read_bytes().splitlines(), _epoch(s), _epoch(e))[1:] for s, e in (("2026-01-01T10:20:00Z", "2026-01-01T10:30:00Z"), ("2026-01-01T09:30:00Z", "2026-01-01T10:00:00Z"))]   # 시도 앞 · 뒤에 묻고 답한 것
            ask = lambda ts, k: json.dumps({"timestamp": f"2026-01-01T{ts}:00Z", "message": {"id": k, "content": [{"type": "tool_use", "id": k, "name": "AskUserQuestion"}]}}).encode()   # noqa: E731
            left = _asked([ask("09:10", "m1"), ask("09:20", "m2"), *(ev("2026-01-01T10:05:00Z", {"type": "tool_result", "tool_use_id": k}).encode() for k in ("m2", "m1")), ask("10:40", "m3")],
                          _epoch("2026-01-01T10:00:00Z"), _epoch("2026-01-01T10:30:00Z"))[1:]   # 시작을 가로지른 둘(먼저 물은 것의 답이 나중에 온다) · 시도 뒤의 것
            return t.stat().st_size > 2 * TAIL_BYTES > peak and got == (20.0, None) and old == [({}, [])] * 2 and (left[0], len(left[1])) == ({}, 2), f"got {got} 메모리 {peak} 시도 밖 물음 {old} {left}"

        def c_plugin_dirty():
            # F-196 — 행이 HEAD SHA 를 적으면 미커밋 여부도 같이 적는다(임시 git 트리로 깨끗함 · 바뀜 두 값을 잰다)
            repo = base / "dirty-repo"
            repo.mkdir()
            git = ["git", "-C", str(repo), "-c", "core.hooksPath=/dev/null", "-c", "user.name=t", "-c", "user.email=t@example.invalid"]
            (repo / "a.txt").write_text("a\n", encoding="utf-8")
            for cmd in (["init", "-q"], ["add", "-A"], ["commit", "-qm", "base"]):
                subprocess.run(git + cmd, check=True, capture_output=True, stdin=subprocess.DEVNULL, timeout=30)
            clean = tree_dirty(repo)
            (repo / "a.txt").write_text("b\n", encoding="utf-8")
            changed = tree_dirty(repo)
            gone = tree_dirty(base / "no-such-repo")
            st, wd = base / "s-dirty", base / "wd-dirty"
            outs = [start(st, "fz-search", wd), end(st, "fz-search", wd)]
            rows, _ = rows_of(st)
            row = rows[0] if len(rows) == 1 else {}
            paired = ("plugin_sha" not in row) or isinstance(row.get("plugin_dirty"), bool)
            ok = (clean, changed, gone) == (False, True, None) and all(o[0] == 0 for o in outs) and paired
            return ok, f"clean={clean} changed={changed} gone={gone} sha={'plugin_sha' in row} dirty={row.get('plugin_dirty')!r}"

        def c_task_size():
            st = base / "s-size"
            def put(wd, obj):
                (wd / "plan").mkdir(parents=True, exist_ok=True)
                (wd / "plan" / "steps.json").write_text(obj if isinstance(obj, str) else json.dumps(obj), encoding="utf-8")
            three = {"steps": [{"files": ["a.py", "b.md"]}, {"files": ["b.md (설명이 붙은 같은 파일)", "c.sh"]},
                               {"files": ["./a.py", "{FZ_WORK_DIR}/code/step-1.md"]}]}   # 설명 붙은 경로 · 작업 폴더 산출물
            wd_code, wd_plan, wd_none, wd_bad, wd_int, wd_other = (base / f"wd-size-{x}" for x in ("code", "plan", "none", "bad", "int", "other"))
            for wd in (wd_code, wd_plan, wd_none, wd_bad, wd_int, wd_other):
                wd.mkdir()
            outs = []
            put(wd_code, three)                                             # 구현 — 시작 때 읽는다(뒤에 바뀐 승인본은 세지 않는다)
            outs += [start(st, "fz-code", wd_code)]
            put(wd_code, {"steps": [{}] * 9})
            outs += [end(st, "fz-code", wd_code)]
            outs += [start(st, "fz-plan", wd_plan)]                         # 계획 — 끝낼 때 읽는다(시작 때는 아직 없다)
            put(wd_plan, three)
            outs += [end(st, "fz-plan", wd_plan)]
            outs += [start(st, "fz-review", wd_none), end(st, "fz-review", wd_none)]   # 파일 없음 — 키 없음
            put(wd_bad, "{not json")
            outs += [start(st, "fz-code", wd_bad), end(st, "fz-code", wd_bad)]         # 못 읽음 — 키 없음
            put(wd_int, three)
            outs += [start(st, "fz-code", wd_int), start(st, "fz-code", wd_int), end(st, "fz-code", wd_int)]   # 자동으로 닫힌 앞 시도 — 키 없음
            put(wd_other, three)
            outs += [start(st, "fz-search", wd_other), end(st, "fz-search", wd_other)]  # 다른 스킬 — 키 없음
            rows, _ = rows_of(st)
            by = {(r.get("work_dir"), r.get("attempt")): r for r in rows}
            size = lambda wd, a=1: {k: by.get((os.path.realpath(wd), a), {}).get(k) for k in ("plan_steps", "plan_files")}
            got = [size(wd_code), size(wd_plan), size(wd_none), size(wd_bad), size(wd_int, 1), size(wd_int, 2), size(wd_other)]
            want = [{"plan_steps": 3, "plan_files": 3}, {"plan_steps": 3, "plan_files": 3}] + [{"plan_steps": None, "plan_files": None}] * 3 \
                + [{"plan_steps": 3, "plan_files": 3}, {"plan_steps": None, "plan_files": None}]
            ok = all(o[0] == 0 for o in outs) and len(rows) == 7 and got == want
            return ok, f"rows={len(rows)} got={got} rcs={[o[0] for o in outs]}"

        def c_gate_issues_roundtrip():
            st = base / "s-gates"
            wd_a, wd_b, wd_c, wd_d = (base / f"wd-gates-{x}" for x in "abcd")
            for wd in (wd_a, wd_b, wd_c, wd_d):
                wd.mkdir()
            wd_e = base / "wd-gates-e"
            wd_e.mkdir()
            (wd_e / "review").mkdir()
            (wd_e / "review" / "self-review.md").write_text("## Harness Metrics\n| Gate | 이슈 발견 | 상세 |\n|---|---|---|\n| A | 4 | x |\n",
                                                           encoding="utf-8")   # 앞 시도가 남긴 표 — 시작보다 먼저 고쳤다
            old = time.time() - 3600
            os.utime(wd_e / "review" / "self-review.md", (old, old))
            (wd_c / "review").mkdir()
            (wd_c / "review" / "self-review.md").write_text(
                "# 리뷰\n\n## Harness Metrics\n| Gate | 이슈 발견 | 상세 |\n|------|:---------:|------|\n| 4-K Transformation | 2 | x |\n"
                "| Zero-Exception Thread | 0 | - |\n| Parameter Presence | - | 돌지 않음 |\n\n## 다음\n", encoding="utf-8")
            (wd_d / "review").mkdir()
            (wd_d / "review" / "self-review.md").write_text("## Harness Metrics\n| Gate | 이슈 발견 | 상세 |\n|---|---|---|\n| A | {N} | x |\n",
                                                           encoding="utf-8")
            pending = {wd_c: (wd_c / "review" / "self-review.md").read_text(encoding="utf-8"),
                       wd_d: (wd_d / "review" / "self-review.md").read_text(encoding="utf-8")}
            for wd in pending:   # 이번 시도의 표는 시작 뒤에 쓴다 — 시작 전 표는 앞 시도의 것으로 본다(초 단위 시각에 기대지 않게 시작 뒤 다시 쓴다)
                (wd / "review" / "self-review.md").unlink()

            def end_after_write(wd):
                (wd / "review" / "self-review.md").write_text(pending[wd], encoding="utf-8")
                future = time.time() + 2
                os.utime(wd / "review" / "self-review.md", (future, future))
                return end(st, "fz-review", wd)
            outs = [start(st, "fz-review", wd_a),
                    cli(st, "end", "--skill", "fz-review", "--work-dir", str(wd_a), "--status", "completed",
                        "--gate-issues", "Gate A=0", "--gate-issues", "Gate B=3", "--gate-issues", "Gate C=-"),
                    start(st, "fz-search", wd_b), end(st, "fz-search", wd_b),
                    start(st, "fz-review", wd_c), end_after_write(wd_c),
                    start(st, "fz-review", wd_d), end_after_write(wd_d),
                    start(st, "fz-review", wd_e), end(st, "fz-review", wd_e)]
            rows, _ = rows_of(st)
            by = {(r.get("work_dir"), r.get("skill")): r for r in rows}
            got = [by.get((os.path.realpath(wd), sk), {}).get("gate_issues", "absent")
                   for wd, sk in ((wd_a, "fz-review"), (wd_b, "fz-search"), (wd_c, "fz-review"), (wd_d, "fz-review"), (wd_e, "fz-review"))]
            want = [{"Gate A": 0, "Gate B": 3, "Gate C": None}, "absent",
                    {"4-K Transformation": 2, "Zero-Exception Thread": 0, "Parameter Presence": None}, "absent", "absent"]
            bad_arg = cli(st, "end", "--skill", "fz-review", "--work-dir", str(wd_a), "--status", "completed", "--gate-issues", "Gate A=x",
                          strict=False)[0]
            return got == want and bad_arg == 2, f"got={got} bad_arg={bad_arg} rcs={[o[0] for o in outs]}"

        def c_canonical_gate():   # 실제 기록에 있던 갈래 — 합칠 것과 합치면 안 되는 것(`4` · `4-J` · 다른 스킬)
            pairs = [("fz-review", "4-K", "4-K Transformation"), ("fz-review", "Default-Deny", "Default-Deny violation"),
                     ("fz-review", "Confident-Error", "Confident Error (cross-model 불일치)"), ("fz-review", "Zero-Exception-Thread", "Zero-Exception Thread"),
                     ("fz-review", "Wrapper-Scope", "Wrapper Scope Minimality"), ("fz-review", "4", "4"), ("fz-review", "Gate 4", "4"),
                     ("fz-review", "4-J", "4-J"), ("fz-review", "Gate A", "Gate A"), ("fz-peer-review", "Gate 4.7-S", "4.7-S"),
                     ("fz-fix", "Default-Deny", "Default-Deny")]
            got = [canonical_gate(s, n) for s, n, _ in pairs]
            merged = canonical_gates("fz-review", {"Default-Deny": None, "Default-Deny violation": 2, "4-K": 1, "4-K Transformation": 3, "4": None})
            doc = (SCRIPT_DIR.parent / "skills" / "fz-review" / "SKILL.md").read_text(encoding="utf-8")
            table = re.findall(r"^\| ([^|]+?) \| \{N\} \|", doc, re.M)
            return (got == [w for _, _, w in pairs] and merged == {"Default-Deny violation": 2, "4-K Transformation": 4, "4": None}
                    and tuple(table) == GATE_NAMES["fz-review"]), f"got={got} merged={merged} table={table}"

        def c_gate_missing_note():
            st = base / "s-gate-note"
            wd = base / "wd-gate-note"
            wd.mkdir()
            notes = []
            for skill, extra in (("fz-review", ()), ("fz-peer-review", ()), ("fz-review", ("--gate-issues", "G=1")), ("fz-search", ())):
                start(st, skill, wd)
                rc, _, err = cli(st, "end", "--skill", skill, "--work-dir", str(wd), "--status", "completed", *extra)
                notes.append((rc, err.count("GATE_ISSUES_MISSING")))
            start(st, "fz-review", wd)
            rc, _, err = cli(st, "end", "--skill", "fz-review", "--work-dir", str(wd), "--status", "interrupted")
            notes.append((rc, err.count("GATE_ISSUES_MISSING")))
            want = [(0, 1), (0, 1), (0, 0), (0, 0), (0, 0)]
            return notes == want, f"notes={notes}"

        def c_findings_nudge():   # F-793 — GPT 단독 후보 1 · 레지스트리 새 파일 0 → 한 줄 · 새 파일 1 · GPT 단독 0 · 레지스트리 env 없음이면 없음
            st, reg = base / "s-nudge", base / "reg-nudge"
            (reg / "entries").mkdir(parents=True)
            got = []
            for name, gpt_only, write in (("a", 1, False), ("b", 1, True), ("c", 0, False), ("d", 1, None)):
                wd = base / f"wd-nudge-{name}"
                wd.mkdir()
                (wd / "merged.json").write_text(json.dumps({"summary": {"attribution": {"gpt_only": gpt_only}}}), encoding="utf-8")
                start(st, "fz-peer-review", wd)
                if write:
                    (reg / "entries" / "F-001-x.md").write_text("---\nid: F-001\n---\n", encoding="utf-8")
                proc = subprocess.run(argv("end", "--skill", "fz-peer-review", "--work-dir", str(wd), "--status", "completed"),
                                      env={k: v for k, v in dict(env_for(st), FZ_FINDINGS_ROOT=str(reg)).items() if write is not None or k != "FZ_FINDINGS_ROOT"},
                                      capture_output=True, text=True, timeout=120,
                                      stdin=subprocess.DEVNULL)
                got.append((proc.returncode, proc.stderr.count("FINDINGS_NUDGE"), "신규 엔트리 0(" in proc.stderr))
            return got == [(0, 1, True), (0, 0, False), (0, 0, False), (0, 0, False)], f"got={got}"

        def c_findings_nudge_signals():   # F-793 — 이 시도 시작 뒤 플러그인 검사기 UNRUN 줄 · GPT issues>0 줄 + 새 엔트리 0 → 신호 수를 담은 한 줄
            st, reg, sid2 = base / "s-signal", base / "reg-signal", "selftest-session-0002"
            (reg / "entries").mkdir(parents=True)
            got = []
            for name, shift, write in (("a", 1, False), ("b", -3600, False), ("c", 1, True)):
                wd = base / f"wd-signal-{name}"
                wd.mkdir()
                cli(st, "start", "--skill", "fz-code", 
                    "--work-dir", str(wd), session=sid2)
                at = (datetime.now(timezone.utc).timestamp() + shift)
                stamp = datetime.fromtimestamp(at, timezone.utc).strftime(TS_FORMAT)
                rows = [{"type": "assistant", "message": {"content": [
                            {"type": "tool_use", "id": "u1", "name": "Bash", "input": {"command": 'python3 "$FZ_PLUGIN_ROOT"/scripts/run_metrics.py sweep'}},
                            {"type": "tool_use", "id": "u2", "name": "Bash", "input": {"command": 'python3 "$FZ_PLUGIN_ROOT"/scripts/validate-gpt-output.py out.json'}}]}},
                        {"type": "user", "timestamp": stamp, "message": {"content": [
                            {"type": "tool_result", "tool_use_id": "u1", "content": "UNRUN: 판정 불가\n"},
                            {"type": "tool_result", "tool_use_id": "u2", "content": "GATE-PASS contract_ok issues=2 verdict=revise\n"}]}}]
                (projects / "-selftest" / f"{sid2}.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows),
                                                                    encoding="utf-8")
                if write:
                    (reg / "entries" / "F-002-y.md").write_text("---\nid: F-002\n---\n", encoding="utf-8")
                proc = subprocess.run(argv("end", "--skill", "fz-code", "--work-dir", str(wd), "--status", "completed"),
                                      env=dict(env_for(st, sid2), FZ_FINDINGS_ROOT=str(reg)), capture_output=True, text=True,
                                      timeout=120, stdin=subprocess.DEVNULL)
                got.append((proc.returncode, proc.stderr.count("FINDINGS_NUDGE"),
                            "FINDINGS_NUDGE fz-code — 기록 신호 UNRUN 1줄 · GPT issues>0 1줄(" in proc.stderr))
            return got == [(0, 1, True), (0, 0, False), (0, 0, False)], f"got={got}"

        def c_end_survives_bad_entry():   # 레지스트리 entries/ 조회가 end 의 닫기를 막지 않는다 — 끊어진 링크는 없는 엔트리 · 읽을 수 없는 엔트리는 미측정 한 줄(0개로 세지 않는다)
            got = []
            for k, (name, want) in enumerate((("gone", "FINDINGS_NUDGE fz-code"),
                                              ("locked", "RECORD_SIGNALS 미측정 fz-code — 레지스트리 조회 실패(PermissionError)"))):
                if name == "locked" and os.geteuid() == 0:   # root 는 잠긴 폴더도 읽는다
                    continue
                st, reg, sid3 = base / f"s-entry-{name}", base / f"reg-entry-{name}", f"selftest-session-000{3 + k}"
                lock = reg / "locked"
                (reg / "entries").mkdir(parents=True)
                lock.mkdir()
                (lock / "real.md").write_text("---\nid: F-009\n---\n", encoding="utf-8")
                (reg / "entries" / "F-009-x.md").symlink_to(reg / "nowhere.md" if name == "gone" else lock / "real.md")
                wd = base / f"wd-entry-{name}"
                wd.mkdir()
                cli(st, "start", "--skill", "fz-code", 
                    "--work-dir", str(wd), session=sid3)
                stamp = datetime.fromtimestamp(datetime.now(timezone.utc).timestamp() + 1, timezone.utc).strftime(TS_FORMAT)
                rows = [{"type": "assistant", "message": {"content": [
                            {"type": "tool_use", "id": "u1", "name": "Bash", "input": {"command": 'python3 "$FZ_PLUGIN_ROOT"/scripts/run_metrics.py sweep'}}]}},
                        {"type": "user", "timestamp": stamp, "message": {"content": [
                            {"type": "tool_result", "tool_use_id": "u1", "content": "UNRUN: 판정 불가\n"}]}}]
                (projects / "-selftest").mkdir(parents=True, exist_ok=True)
                (projects / "-selftest" / f"{sid3}.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows),
                                                                    encoding="utf-8")
                if name == "locked":
                    lock.chmod(0o000)
                try:
                    proc = subprocess.run(argv("end", "--skill", "fz-code", "--work-dir", str(wd), "--status", "completed"),
                                          env=dict(env_for(st, sid3), FZ_FINDINGS_ROOT=str(reg)), capture_output=True, text=True,
                                          timeout=120, stdin=subprocess.DEVNULL)
                finally:
                    lock.chmod(0o755)
                got.append((name, proc.returncode == 0 and " completed" in proc.stdout and want in proc.stderr,
                            f"rc={proc.returncode} err={proc.stderr[-200:]!r}"))
            return all(g[1] for g in got), f"got={got}"

        def c_record_signals_user_only():   # F-981 — 같은 도구 결과를 시각 없는 api-request-blob 사본에도 싣는 대화록에서 원본(type user)만 센다
            path = base / "t-user-only.jsonl"
            stamp = datetime.fromtimestamp(datetime.now(timezone.utc).timestamp(), timezone.utc).strftime(TS_FORMAT)
            result = {"type": "tool_result", "tool_use_id": "u1", "content": "GATE-PASS contract_ok issues=3 verdict=revise\n"}
            rows = [{"type": "assistant", "message": {"content": [
                        {"type": "tool_use", "id": "u1", "name": "Bash", "input": {"command": "cat review/gpt-validate.log"}}]}},
                    {"type": "user", "timestamp": stamp, "message": {"content": [result]}},
                    {"type": "api-request-blob", "message": {"content": [result]}}]
            path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
            counts, why = record_signals(str(path), 0.0)
            return counts == {**dict.fromkeys(SIGNAL_KINDS, 0), "GPT issues>0": 1} and why == "", f"counts={counts} why={why!r}"

        def c_record_signals_blob_first():   # F-981 — 시각 없는 api-request-blob 사본이 원본(type user)보다 먼저 와도 원본의 시각으로 센다
            path = base / "t-blob-first.jsonl"
            stamp = datetime.fromtimestamp(datetime.now(timezone.utc).timestamp(), timezone.utc).strftime(TS_FORMAT)
            result = {"type": "tool_result", "tool_use_id": "u1", "content": "GATE-PASS contract_ok issues=3 verdict=revise\n"}
            rows = [{"type": "assistant", "message": {"content": [
                        {"type": "tool_use", "id": "u1", "name": "Bash", "input": {"command": "cat review/gpt-validate.log"}}]}},
                    {"type": "api-request-blob", "message": {"content": [result]}},
                    {"type": "user", "timestamp": stamp, "message": {"content": [result]}}]
            path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
            counts, why = record_signals(str(path), 0.0)
            return counts == {**dict.fromkeys(SIGNAL_KINDS, 0), "GPT issues>0": 1} and why == "", f"counts={counts} why={why!r}"

        def c_findings_nudge_entries_dir_locked():   # F-793 — entries/ 를 읽지 못하면 조회 실패(OSError)다 · 신규 0 으로 세어 경고하지 않는다
            if os.geteuid() == 0:   # root 는 잠긴 폴더도 읽는다 — 주입 셀(registry-eio-unmeasured)이 같은 경로를 잰다
                return True, "root 건너뜀"
            reg, path = base / "reg-locked-dir", base / "t-locked-dir.jsonl"
            (reg / "entries").mkdir(parents=True)
            stamp = datetime.fromtimestamp(datetime.now(timezone.utc).timestamp() + 1, timezone.utc).strftime(TS_FORMAT)
            rows = [{"type": "assistant", "message": {"content": [
                        {"type": "tool_use", "id": "u1", "name": "Bash", "input": {"command": 'python3 "$FZ_PLUGIN_ROOT"/scripts/run_metrics.py sweep'}}]}},
                    {"type": "user", "timestamp": stamp, "message": {"content": [
                        {"type": "tool_result", "tool_use_id": "u1", "content": "UNRUN: 판정 불가\n"}]}}]
            path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
            (reg / "entries").chmod(0o000)
            try:
                try:
                    got = signal_nudge("fz-code", str(path), datetime.now(timezone.utc).timestamp(), {"FZ_FINDINGS_ROOT": str(reg)})
                except OSError as e:
                    got = type(e).__name__
            finally:
                (reg / "entries").chmod(0o755)
            return got == "PermissionError", f"got={got!r}"

        def c_registry_eio_unmeasured():   # F-793 — 경로 조회(stat ELOOP) · 순회(scandir EIO · EACCES) 실패는 두 nudge 에서 OSError(0 경고 · 무음 아님) · stat ENOENT · ENOTDIR 은 부재(nudge 없음)
            import errno
            reg, path, wd = base / "reg-eio", base / "t-eio.jsonl", base / "wd-eio"
            (reg / "entries").mkdir(parents=True)
            wd.mkdir()
            (wd / "merged.json").write_text(json.dumps({"summary": {"attribution": {"gpt_only": 1}}}), encoding="utf-8")
            stamp = datetime.fromtimestamp(datetime.now(timezone.utc).timestamp() + 1, timezone.utc).strftime(TS_FORMAT)
            rows = [{"type": "assistant", "message": {"content": [
                        {"type": "tool_use", "id": "u1", "name": "Bash", "input": {"command": 'python3 "$FZ_PLUGIN_ROOT"/scripts/run_metrics.py sweep'}}]}},
                    {"type": "user", "timestamp": stamp, "message": {"content": [
                        {"type": "tool_result", "tool_use_id": "u1", "content": "UNRUN: 판정 불가\n"}]}}]
            path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
            env = {"FZ_FINDINGS_ROOT": str(reg)}
            since = datetime.now(timezone.utc).timestamp()
            got = []
            for name, code in (("stat", errno.ELOOP), ("scandir", errno.EIO), ("scandir", errno.EACCES),
                               ("stat", errno.ENOENT), ("stat", errno.ENOTDIR)):
                real = getattr(os, name)

                def bad(p=".", *a, _real=real, _code=code, **k):
                    if os.fspath(p).endswith(os.sep + "entries"):
                        raise OSError(_code, os.strerror(_code))
                    return _real(p, *a, **k)
                for fn, call in (("signal", lambda: signal_nudge("fz-code", str(path), since, env)),
                                 ("findings", lambda: findings_nudge(str(wd), since, env))):
                    setattr(os, name, bad)
                    try:
                        try:
                            r = call()
                        except OSError as e:
                            r = f"OSError {errno.errorcode.get(e.errno)}"
                    finally:
                        setattr(os, name, real)
                    got.append((name, fn, r))
            want = [("stat", "signal", "OSError ELOOP"), ("stat", "findings", "OSError ELOOP"),
                    ("scandir", "signal", "OSError EIO"), ("scandir", "findings", "OSError EIO"),
                    ("scandir", "signal", "OSError EACCES"), ("scandir", "findings", "OSError EACCES"),
                    ("stat", "signal", None), ("stat", "findings", None), ("stat", "signal", None), ("stat", "findings", None)]
            return got == want, f"got={got}"

        def c_entries_gone_link_skips_one():   # 끊어진 링크는 없는 엔트리로 건너뛰고 같은 순회의 다른 엔트리는 계속 센다
            reg = base / "reg-gone-one"
            (reg / "entries").mkdir(parents=True)
            (reg / "entries" / "F-001-x.md").symlink_to(reg / "nowhere.md")
            (reg / "entries" / "F-002-y.md").write_text("---\nid: F-002\n---\n", encoding="utf-8")
            n = entries_written_since(str(reg), datetime.now(timezone.utc).timestamp() - 60)
            return n == 1, f"n={n}"

        def c_record_signals_resume_dup_once():   # 재개 사본(같은 tool_use_id 결과 두 줄)은 한 번 · id 가 다른 두 호출은 각각
            path = base / "t-dup.jsonl"
            stamp = datetime.fromtimestamp(datetime.now(timezone.utc).timestamp() + 1, timezone.utc).strftime(TS_FORMAT)
            plug = 'python3 "$FZ_PLUGIN_ROOT"/scripts/run_metrics.py sweep'

            def call(uid, issues):
                use = {"type": "assistant", "message": {"content": [{"type": "tool_use", "id": uid, "name": "Bash", "input": {"command": plug}}]}}
                res = {"type": "user", "timestamp": stamp, "message": {"content": [
                    {"type": "tool_result", "tool_use_id": uid, "content": f"GATE-PASS contract_ok issues={issues}\n"}]}}
                return [use, res]
            u1 = call("u1", 2)
            rows = u1 + [u1[1]] + call("u2", 1)
            path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
            counts, why = record_signals(str(path), datetime.now(timezone.utc).timestamp() - 60)
            return counts == {**dict.fromkeys(SIGNAL_KINDS, 0), "GPT issues>0": 2}, f"counts={counts} why={why!r}"

        def c_record_signals_external_script():   # F-980 · S6 — 플러그인과 basename 이 같은 외부 절대 경로 · 경로를 읽기만 한 명령의 UNRUN 은 0 · 명령 자리의 플러그인 스크립트는 1씩(end 진입점)
            reg, path = base / "reg-ext", base / "t-ext.jsonl"
            (reg / "entries").mkdir(parents=True)
            stamp = datetime.fromtimestamp(datetime.now(timezone.utc).timestamp() + 1, timezone.utc).strftime(TS_FORMAT)
            cmds = {"x1": f"python3 {base}/elsewhere/scripts/run_metrics.py sweep",
                    "x2": 'python3 "$FZ_PLUGIN_ROOT"/scripts/run_metrics.py sweep',
                    "x3": f"python3 {PLUGIN_ROOT}/scripts/run_metrics.py sweep",
                    "x4": 'python3 "$(pwd)/scripts/run_metrics.py" sweep',   # 명령 치환 — 플러그인 판에서 부른 것으로 센다
                    "x5": f"({base}/elsewhere/scripts/run_metrics.py sweep)",   # 붙은 서브셸 괄호 뒤 외부 절대 경로 — 세지 않는다
                    "x6": f'python3 "{base}/my dir/scripts/run_metrics.py" sweep',   # 따옴표 안 공백이 든 외부 절대 경로 — 세지 않는다(F-985)
                    "x7": f"echo $({base}/elsewhere/scripts/run_metrics.py sweep)",   # 명령 치환 안에서 실행한 외부 절대 경로 — 세지 않는다(F-985)
                    "x8": f"echo it's; python3 {base}/elsewhere/scripts/run_metrics.py sweep",   # 짝 없는 따옴표(shlex 불가) — 공백 분할로 읽어 외부 경로 · 세지 않는다
                    "x9": f'bash -c "cd /tmp && {base}/elsewhere/scripts/run_metrics.py sweep"',   # 안쪽 스크립트 단어 — 연산자 뒤 토막이 외부 절대 경로 · 세지 않는다
                    "x10": f'bash -c "{base}/elsewhere/setup.sh && scripts/run_metrics.py sweep"',   # 절대 경로 명령으로 시작하는 안쪽 스크립트 뒤 상대 경로 — 센다
                    "x11": f'python3 "{base}/a & b/scripts/run_metrics.py" sweep',   # 따옴표 안 외부 경로에 공백과 연산자 — 한 단어 · 세지 않는다(F-988)
                    "x12": f'X="$(python3 "{base}/my dir/scripts/run_metrics.py" sweep)"',   # 따옴표 안 치환 안에 겹친 따옴표 — 세지 않는다(F-988)
                    "x13": f'echo $("{base}/my dir/scripts/run_metrics.py" sweep)',   # 치환 안 명령 자리의 따옴표 외부 경로 — 세지 않는다(F-988)
                    "x14": "grep UNRUN scripts/run_metrics.py",   # 경로를 인자로 읽기만 한다 — 세지 않는다(F-988)
                    "x15": 'sed -n 1,5p "$FZ_PLUGIN_ROOT"/scripts/run_metrics.py',   # 같다 — 세지 않는다
                    "x16": "PYTHONDONTWRITEBYTECODE=1 timeout 60 python3 -B scripts/run_metrics.py sweep",   # VAR=값 · 감싸는 명령 · 옵션 뒤 첫 인자 — 센다
                    "x17": 'cd /tmp\n"$FZ_PLUGIN_ROOT/scripts/run_metrics.py" sweep',   # 줄바꿈 뒤 명령 자리 — 센다
                    "x18": "for a in 1; do python3 scripts/run_metrics.py sweep; done",   # 셸 키워드 뒤 명령 자리 — 센다
                    "x19": "env -u FZ_X python3 scripts/run_metrics.py sweep",   # 감싸는 명령 옵션의 값을 건너뛴다 — 센다
                    "x20": 'L="$FZ_PLUGIN_ROOT/scripts/run_metrics.py"; python3 "$L" sweep',   # 대입한 스크립트 경로 변수로 실행 — 센다
                    "x21": "echo $(python3 scripts/run_metrics.py sweep)",   # 치환 안에서 실행 — 센다
                    "x22": ">/tmp/fz-log python3 scripts/run_metrics.py sweep",   # 명령 앞 리다이렉트와 대상 — 센다
                    "x23": "echo it's; python3 scripts/run_metrics.py sweep"}   # 짝 없는 따옴표(대체 분할) 뒤 명령 자리 — 센다
            rows = []
            for uid, cmd in cmds.items():
                rows += [{"type": "assistant", "message": {"content": [{"type": "tool_use", "id": uid, "name": "Bash", "input": {"command": cmd}}]}},
                         {"type": "user", "timestamp": stamp, "message": {"content": [
                             {"type": "tool_result", "tool_use_id": uid, "content": "UNRUN: 판정 불가\n"}]}}]
            path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
            got = signal_nudge("fz-code", str(path), datetime.now(timezone.utc).timestamp() - 60, {"FZ_FINDINGS_ROOT": str(reg)})
            counted = {k for k, c in cmds.items() if _plugin_command(c)}   # 총계만 보면 서로 상쇄하는 두 오판이 숨는다 — 명령별로 대조한다
            want = {"x2", "x3", "x4", "x10", "x16", "x17", "x18", "x19", "x20", "x21", "x22", "x23"}
            return bool(got) and "UNRUN 12줄" in got and counted == want, f"got={got!r} extra={sorted(counted - want)} missing={sorted(want - counted)}"

        def c_f990_plugin_command_cells():   # F-990 — 공용 토크나이저로 명령 자리 · 셀마다 되돌리면 FAIL
            cells = {"printf '%s\\n' ';' 'scripts/run_metrics.py'": False,   # 따옴표 안 ';' 는 글자 — 인자일 뿐이다
                     "2>&1 python3 scripts/run_metrics.py sweep": True,   # 명령 앞 fd 리다이렉트
                     'L=scripts/run_metrics.py; L=/dev/stdin; python3 "$L"': False,   # 다시 대입하면 잊는다
                     'P=scripts/run_metrics.py; L="$P"; python3 "$L" sweep': True,   # 변수에서 변수로
                     "python3 -W ignore scripts/run_metrics.py sweep": True}   # 값을 받는 python 옵션
            got = {c: _plugin_command(c) for c in cells}
            return got == cells, f"diff={ {c: g for c, g in got.items() if g != cells[c]} }"

        def c_f985_substitution_boundary():   # F-985 — 치환 경계: 따옴표 공백 외부 경로 0 · 치환 안 외부 실행 0 · 경로를 만드는 치환 1
            cells = {f'python3 "{base}/my dir/scripts/run_metrics.py" sweep': False,
                     f"$({base}/elsewhere/scripts/run_metrics.py sweep)": False,
                     "$(pwd)/scripts/run_metrics.py sweep": True}
            got = {c: _plugin_command(c) for c in cells}
            return got == cells, f"diff={ {c: g for c, g in got.items() if g != cells[c]} }"

        def c_f993_first_result_registers():   # F-993 — 같은 tool_use_id 의 신호 없는 첫 결과도 그 id 를 등록한다 · 두 순서
            stamp = datetime.fromtimestamp(datetime.now(timezone.utc).timestamp() + 1, timezone.utc).strftime(TS_FORMAT)
            use = {"type": "assistant", "message": {"content": [{"type": "tool_use", "id": "u1", "name": "Bash",
                                                                 "input": {"command": 'python3 "$FZ_PLUGIN_ROOT"/scripts/run_metrics.py sweep'}}]}}

            def res(text):
                return {"type": "user", "timestamp": stamp, "message": {"content": [{"type": "tool_result", "tool_use_id": "u1", "content": text}]}}
            got = []
            for k, (first, copy) in enumerate((("ok\n", "UNRUN: 판정 불가\n"), ("UNRUN: 판정 불가\n", "ok\n"))):
                path = base / f"t-f993-{k}.jsonl"
                path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in (use, res(first), res(copy))), encoding="utf-8")
                got.append(record_signals(str(path), datetime.now(timezone.utc).timestamp() - 60)[0])
            want = [{**dict.fromkeys(SIGNAL_KINDS, 0), "UNRUN": n} for n in (0, 1)]
            return got == want, f"got={got}"

        def c_f1207_rows_u2028():   # F-1207 — 값 안의 U+2028 은 줄 경계가 아니다: 그 행 뒤의 반복 end 가 끝난 시도를 찾는다(start was not recorded 가 아니다)
            st, wd = base / "s-u2028", base / "wd-u2028\u2028x"
            wd.mkdir()
            key = ("--skill", "fz-plan", "--work-dir", str(wd))
            outs = [cli(st, "start", *key), cli(st, "end", *key, "--status", "completed"), cli(st, "end", *key, "--status", "completed")]
            return [o[0] for o in outs] == [0, 0, 0] and "already ended (attempt 1)" in outs[2][1], f"{outs}"

        def c_guard_reads_marker():   # F-1396 — 폴더를 변수로 댄 리뷰 시작을, 가드는 start 가 실제로 쓴 표지에서 안다
            st, hook = base / "s-guard", SCRIPT_DIR.parent / "mods" / "fz-guard" / "hooks" / "guard.py"
            tr = base / "guard-cli.jsonl"
            tr.write_text('{"entrypoint": "cli"}\n', encoding="utf-8")
            env = {k: v for k, v in env_for(st).items() if not k.startswith("FZ_") or k == "FZ_RUN_STATE"}

            def send(pid, ev, **kw):
                row = {"session_id": sid, "transcript_path": str(tr), "cwd": str(base), "hook_event_name": ev, "prompt_id": pid, **kw}
                return subprocess.run([sys.executable, "-B", str(hook)], input=json.dumps(row), env=env, capture_output=True, text=True, timeout=60).stdout

            def turn(pid, cmd, wd):                    # 명령을 가드가 본 뒤 그 시작이 실제로 돈다
                send(pid, "UserPromptSubmit", prompt="이어서 해줘")
                send(pid, "PreToolUse", tool_name="Skill", tool_input={"skill": "fz:fz-review"})
                send(pid, "PreToolUse", tool_name="Bash", tool_input={"command": cmd})
                rc = start(st, "fz-review", wd)[0]
                return rc, '"block"' in send(pid, "Stop", last_assistant_message="리뷰 끝")
            begin = 'python3 scripts/run_metrics.py start --skill fz-review --work-dir "$W"'
            got = [turn("p1", f'{begin}; scripts/gpt-call.sh review --cd x', base / "wd-one"), turn("p2", begin, base / "wd-one"), turn("p3", begin, base / "wd-two")]
            return got == [(0, False), (0, False), (0, True)], str(got)

        def c_stage_handoff():   # 단계 인계(기본 꺼짐) — fresh · 가장 최근 행 completed · --from 같음 · 같은 세션 · 열린 시도 없음일 때만 한 줄 · 멱등 · end 는 내지 않는다
            st, wd = base / "s-handoff", base / "wd-handoff"
            wd.mkdir()
            plan = ("--skill", "fz-plan", "--work-dir", str(wd))

            def call(value, *args, session=sid):   # value None = 변수 없음(STRIP_ENV 가 바깥 값을 뺐다)
                env = env_for(st, session)
                if value is not None:
                    env[STAGE_HANDOFF_ENV] = value
                return subprocess.run(argv(*args), env=env, capture_output=True, text=True, timeout=120, stdin=subprocess.DEVNULL)

            def ask(value, frm="fz-plan", w=wd, session=sid):
                proc = call(value, "handoff", "--from", frm, "--work-dir", str(w), "--next", "fz-code", session=session)
                return proc.returncode, proc.stdout
            outs = [call("fresh", "start", *plan),
                    call("fresh", "end", *plan, "--status", "completed")]   # 스위치가 켜져도 end 는 HANDOFF 를 내지 않는다
            got = {"unset": ask(None), "empty": ask(""), "bg": ask("bg"), "fresh": ask("fresh"), "again": ask("fresh"),
                   "other-skill": ask("fresh", frm="fz-code"), "other-session": ask("fresh", session="selftest-session-0009"),
                   "no-session": ask("fresh", session=""), "no-dir": ask("fresh", w=base / "wd-handoff-none")}
            typo = call("fresh", "handoff", "--from", "fz-plan", "--work-dir", str(wd), "--next", "fz-nope-skill")   # 모르는 이름 — 오류가 받은 인자를 가리킨다
            outs.append(call("fresh", "start", *plan))
            got["open"] = ask("fresh")   # 새 시도가 열렸다 — 옛 completed 로 넘기지 않는다
            outs.append(call("fresh", "end", *plan, "--status", "failed"))
            got["failed"] = ask("fresh")   # 가장 최근 행이 failed — 앞의 completed 로 넘기지 않는다
            outs.append(call("fresh", "start", *plan))
            outs.append(call("fresh", "end", *plan, "--status", "completed"))
            runs_file = next(st.rglob(RUNS_FILE))
            with open(runs_file, "a", encoding="utf-8") as fh:
                fh.write('{"broken\n')
            got["broken-last"] = ask("fresh")   # 마지막 줄이 깨졌다 — 그 앞의 completed 로 넘기지 않는다
            wd2 = base / "wd-handoff\u2028x"   # GPT validate ISSUE-012 — 값 안의 U+2028 은 줄 경계가 아니다(append_row 는 그대로 쓴다)
            wd2.mkdir()
            outs.append(call("fresh", "start", "--skill", "fz-plan", "--work-dir", str(wd2)))
            outs.append(call("fresh", "end", "--skill", "fz-plan", "--work-dir", str(wd2), "--status", "completed"))
            got["u2028"] = ask("fresh", w=wd2)
            line = f"HANDOFF next=fz-code work_dir={wd} mode=fresh\n"
            want = {k: (0, line if k in ("fresh", "again") else "") for k in got}
            want["u2028"] = (0, f"HANDOFF next=fz-code work_dir={wd2} mode=fresh\n")
            typo_ok = typo.returncode == 1 and not typo.stdout and "unknown --next fz-nope-skill" in typo.stderr
            ok = all(o.returncode == 0 for o in outs) and not any("HANDOFF" in o.stdout for o in outs) and got == want and typo_ok
            return ok, (f"rc={[o.returncode for o in outs]} outs={[o.stdout.strip() for o in outs]} typo={typo.returncode} "
                        f"{typo.stderr.strip()[-120:]!r} diff={ {k: v for k, v in got.items() if v != want[k]} }")

        cases = (("concurrent", c_concurrent), ("duplicate-end", c_duplicate_end), ("interrupted", c_interrupted),
                 ("write-failure", c_write_failure), ("no-body-copy", c_no_body_copy), ("mode-base-deep", c_mode_base_deep),
                 ("resume-attempt", c_resume_attempt), ("reuse-open", c_reuse_open),
                 ("reuse-open-other-session", c_reuse_open_other_session), ("reuse-open-stale", c_reuse_open_stale),
                 ("reuse-open-no-session", c_reuse_open_no_session), ("reuse-open-newest", c_reuse_open_newest),
                 ("harness-fields", c_harness_fields), ("skill-alias", c_skill_alias),
                 ("unknown-skill", c_unknown_skill), ("end-key-split", c_end_key_split), ("f1194-end-without-start-leaves-row", c_end_without_start), ("f1402-active-long-transcript", c_active_long), ("active-min", c_active_min),
                 ("plugin-dirty", c_plugin_dirty), ("task-size", c_task_size), ("gate-issues-roundtrip", c_gate_issues_roundtrip),
                 ("canonical-gate", c_canonical_gate), ("gate-missing-note", c_gate_missing_note), ("findings-nudge", c_findings_nudge),
                 ("findings-nudge-signal-lines", c_findings_nudge_signals), ("end-survives-bad-entry", c_end_survives_bad_entry),
                 ("record-signals-user-events-only", c_record_signals_user_only), ("record-signals-blob-first", c_record_signals_blob_first),
                 ("findings-nudge-entries-dir-locked", c_findings_nudge_entries_dir_locked),
                 ("registry-eio-unmeasured", c_registry_eio_unmeasured), ("entries-gone-link-skips-one", c_entries_gone_link_skips_one),
                 ("record-signals-resume-dup-once", c_record_signals_resume_dup_once),
                 ("record-signals-external-script", c_record_signals_external_script),
                 ("f990-plugin-command-cells", c_f990_plugin_command_cells), ("f985-substitution-boundary", c_f985_substitution_boundary),
                 ("f993-first-result-registers", c_f993_first_result_registers), ("stage-handoff", c_stage_handoff),
                 ("f1207-rows-u2028-repeat-end", c_f1207_rows_u2028), ("f1396-guard-reads-real-marker", c_guard_reads_marker))
        passed = 0
        for name, fn in cases:
            try:
                ok, why = fn()
            except Exception as exc:  # noqa: BLE001 — case 하나의 고장은 그 case 의 FAIL 이다
                ok, why = False, f"{type(exc).__name__}: {exc}"
            print(f"{name}: PASS" if ok else f"{name}: FAIL {why}")
            passed += 1 if ok else 0
    verdict = "PASS" if passed == len(cases) else "FAIL"
    print(f"run_metrics self-test: {verdict} ({passed}/{len(cases)})")
    return 0 if verdict == "PASS" else 1


# ── 실행 ────────────────────────────────────────────────────────────────────
def main(argv=None) -> int:
    parser = build_parser()
    args = parser.parse_args(sys.argv[1:] if argv is None else argv)   # 인자 오류는 argparse 가 exit 2
    if args.self_test:
        return self_test()
    if not args.cmd:
        parser.print_usage(sys.stderr)
        return 2
    try:
        if getattr(args, "skill", None):
            args.skill = canonical_skill(args.skill)
        return COMMANDS[args.cmd](args, os.environ)
    except Unavailable as exc:
        why = str(exc)
    except Exception as exc:  # noqa: BLE001 — 기록기는 스킬 실행을 깨지 않는다(권한 · 디스크 오류 · 예상 밖 결함 모두)
        why = f"{type(exc).__name__}: {exc}"
    print(f"RUN_METRICS_UNAVAILABLE {why}", file=sys.stderr)
    return 1 if getattr(args, "strict", False) else 0


if __name__ == "__main__":
    sys.exit(main())
