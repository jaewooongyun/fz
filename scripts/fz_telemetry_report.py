#!/usr/bin/env python3
"""fz_telemetry_report.py — 이미 기록된 데이터만 읽어 하네스 부하 리포트를 만드는 집계기.

⛔ 이 스크립트는 **새로 기록하지 않는다.** 입력 5종은 전부 다른 주체가 이미 쓴 것이다:
  1. 트랜스크립트 `~/.claude/projects/**/*.jsonl` — Claude Code가 쓴다
  2. 워크플로 journal `…/subagents/workflows/wf_*/journal.jsonl` — Workflow 도구가 쓴다
  3. fz-findings `entries/F-*.md` frontmatter — 사람이 쓴다
  4. `measure_constraint_load.py` 표1 — 호출 시 계산된다(정적)
  5. 실행 기록 `${FZ_RUN_STATE:-~/.fz/runs}/*/runs.jsonl` — `run_metrics.py` 가 쓴다(스킬 실행 시도 1회 = 1행 ·
     gate_issues · findings 칸은 §8 Gate 기여도 판정 = JSON `harness` — experiment-log.md §5.4 손 기록을 대신한다 ·
     work_dir 칸은 §9 명명 산출물 생산률 = JSON `artifacts` · `--artifact-rate` — 그 폴더에 `skills/*/SKILL.md` 가 이름 붙인 파일이 있는가 · F-598)
중복 소스를 만들지 않는 것이 계측의 1차 제약이다(plan §2).

한계(정직성):
  · 비용은 **공식 단가 × usage 계산치**이며 실청구가 아니다. 캐시 쓰기는 `usage.cache_creation` 의 5m·1h
    분해로 계산한다. 분해가 없는 옛 기록과 분해가 합계보다 모자란 몫만 1h 단가로 보고 `assumed_1h` 로 따로 센다.
  · advisor 는 최상위 usage 에 없다. 호출 수는 `server_tool_use`(name=advisor) id, usage 는
    `usage.iterations[]` 의 `advisor_message` 로 따로 센다 — iterations 만 세면 호출을 덜 센다(fz_wf_metrics.py 머리말).
  · 지연은 직전 `user` 엔트리와 `assistant` 엔트리의 timestamp 차분이다. 사용자 입력 대기가
    섞일 수 있어 30분 초과는 잘랐다. 도구 실행 시간은 포함하지 않는다.
  · 워크플로 wall-time은 `agent-*.jsonl` 마다 첫 · 끝 timestamp 를 읽은 최소~최대 차라 근사다(재시도 run 은 앞 시도까지 넣는다 · `[근사]` 표기).
  · 스테이지 판별은 started 줄 라벨 → 형제 meta.json agentType → result **키 집합** 휴리스틱 순이다. 셋 다 못 가르면 `unknown` 이고 그 키 집합은 부록에 전수 열거한다.

Python 3.9 stdlib 전용.
"""
from __future__ import annotations
# fz-readers: waived journal=1 — _read_journal 이 이벤트 종류로 단계 라벨 · 결과 줄을 모은다(시작 · 결과 짝 순서 판정은 fz_readers.journal_order · 이 종류의 재발 방어는 셀)
import argparse
import collections
import datetime
import glob
import json
import os
import re
import statistics
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fz_readers  # noqa: E402 — 형제 모듈(frontmatter · 울타리 판독의 한 곳)

# ── 단가 $/M: (input, cache_write_1h, cache_read, output, cache_write_5m) ─────
# 출처: platform.claude.com/docs/en/about-claude/pricing (2026-09-06 확인 · 2026-11-06 재대조 · Opus 5.6 · Sonnet 5.6 행은 2026-12-23 대조:
#    5m 쓰기 = 입력 ×1.25, 1h 쓰기 = 입력 ×2, 캐시 읽기는 Fable 5.1·Fable 5.2 ×0.025 · Opus 5.6·5.5 · Sonnet 5.6·5.5 ×0.05 · 나머지 ×0.1.
#    Fable 5.2 행은 2026-11-16 대조 — 옛 모델 행은 그 모델로 돈 옛 세션의 단가라 남긴다).
# ⛔ 5m 쓰기 열은 **맨 뒤**에 붙였다 — 인덱스 0~3 을 읽는 계산(`call_cost`)과 옛 호출부를 깨지 않으려는 것이다.
# ⛔ Haiku 5.5 는 프롬프트가 100K 토큰을 넘으면 단가가 5배다(같은 페이지). 아래 행은 100K 이하 단가뿐이다 —
#    fz 는 haiku 를 쓰지 않아 구간 분기를 두지 않았다. 쓰게 되면 `call_cost` 에서 입력 합계로 가른다.
# ⛔ evidence/usage_agg.py 의 표와 다르다 — 그 표는 Fable 5.1 캐시읽기를 1.0 으로,
#    Sonnet 5 를 3/6/0.3/15 로 적어 두었다. 정본은 아래(계약 §Step1).
PRICES = {
    "claude-fable-5-2": (8.0, 16.0, 0.2, 40.0, 10.0),
    "claude-fable-5-1": (10.0, 20.0, 0.25, 50.0, 12.5),
    "claude-fable-5": (10.0, 20.0, 1.0, 50.0, 12.5),
    "claude-opus-5-6": (4.0, 8.0, 0.2, 20.0, 5.0),
    "claude-opus-5-5": (4.0, 8.0, 0.2, 20.0, 5.0),  # whats-new-opus-5-5 (2026-09-25 대조) — 1h 쓰기 = 입력 ×2
    "claude-opus-5": (5.0, 10.0, 0.5, 25.0, 6.25),
    "claude-sonnet-5-6": (2.0, 4.0, 0.1, 10.0, 2.5),
    "claude-sonnet-5-5": (2.0, 4.0, 0.1, 10.0, 2.5),  # 캐시 읽기 ×0.05 (2026-11-06 pricing 각주 2)
    "claude-sonnet-5": (2.0, 4.0, 0.2, 10.0, 2.5),
    "claude-haiku-5-5": (0.1, 0.2, 0.01, 0.5, 0.125),  # 프롬프트 100K 이하 구간
    "claude-opus-4-8": (5.0, 10.0, 0.5, 25.0, 6.25),
}

# ⛔ usage 가 비어 있거나 컨텍스트 0인 합성 엔트리는 표에서 뺀다 — 모델 행이 아니다.
EXCLUDED_MODELS = ("<synthetic>", "<fallback>", "?")

# ── journal result 키 집합 → 스테이지 (계약 Step 4 STAGE_SIGNATURES) ──────────
# 판정 = 필수 키 집합의 **부분집합 포함**. 앞에 놓인 것이 먼저 이긴다(구체적인 것 우선). 보고 경로에서는 classify_stage(§2b)의 (c) 폴백이다 — 라벨 · agentType 이 먼저 가른다.
STAGE_SIGNATURES = (
    (("issues", "overall_assessment", "strengths"), "review1"),
    (("finding_id", "refuted", "reason"), "counter"),
    (("challenges", "missedIssues"), "counter"),
    (("adjustments", "additions"), "cross"),
    (("files", "summary", "buildExpectation"), "changeset"),
    (("issues", "verdict"), "verify"),
)

# 워크플로 이름 정규화 — 인라인 스크립트는 `<name>-wf_<id>.js` 로 저장된다.
RE_WF_SUFFIX = re.compile(r"-wf_[0-9a-f]{8}-[0-9a-f]{3}$")
RE_WF_DIR = re.compile(r"Transcript dir:\s*(\S+)")
RE_WF_SCRIPT = re.compile(r"Script file:\s*(\S+)")
RE_INLINE_NAME = re.compile(r"name:\s*['\"]([^'\"]+)['\"]")

DEFAULT_RUN_STATE = "~/.fz/runs"  # 사용자 중립 기본값 — 개인 경로는 env FZ_RUN_STATE 로 (run_metrics.py 와 같은 이름 · 같은 값)
DEFAULT_TELEMETRY_DIR = "~/.fz/telemetry"  # 사용자 중립 기본값 — 개인 경로는 env FZ_TELEMETRY_DIR 로 (governance:146)
DEFAULT_FINDINGS_DIR = os.environ.get("FZ_FINDINGS_DIR", "")  # 비우면 §4 findings 절은 "미설정"으로 표기 (개인 레지스트리 경로는 배포물에 두지 않는다)
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
DEFAULT_PLUGIN_ROOT = os.path.dirname(SCRIPT_DIR)  # 자기 위치에서 해석 (N6 앵커)


# ── 유틸 ────────────────────────────────────────────────────────────────────
def parse_day(s):
    """YYYY-MM-DD → UTC 자정 datetime."""
    y, m, d = (int(x) for x in s.split("-"))
    return datetime.datetime(y, m, d, tzinfo=datetime.timezone.utc)


def safe_day(s):
    """`YYYY-MM-DD` 이고 달력에 있는 날만 datetime — 아니면 None(날짜 없음으로 센다). 형식만 보고 넘기면 2026-02-30 한 건이
    리포트를 ValueError 로 통째 멈췄다(F-843)."""
    if not re.match(r"^\d{4}-\d{2}-\d{2}$", str(s or "")):
        return None
    try:
        return parse_day(s)
    except ValueError:
        return None


def parse_ts(value):
    if not isinstance(value, str):
        return None
    try:
        return datetime.datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None


def pct(values_sorted, p):
    """정렬된 리스트의 p분위. ⛔ 빈 리스트는 None — 0 으로 채우면 '측정됨'으로 읽힌다."""
    if not values_sorted:
        return None
    return values_sorted[min(len(values_sorted) - 1, int(len(values_sorted) * p))]


def med(values):
    return statistics.median(values) if values else None


def fmt(value, digits=1, dash="n/a"):
    if value is None:
        return dash
    if isinstance(value, float):
        return ("%%.%df" % digits) % value
    return str(value)


_ID_SUFFIX = re.compile(r"(-\d{8})?(\[1m\])?")


def price_for(model):
    """정확 일치 → 날짜·`[1m]` 접미만 흡수. 그 외 미등록 id 는 None.

    ⛔ 최장 접두 일치로 되돌리지 말 것 — `claude-opus-5-5` 가 `claude-opus-5` 행($5/$25)에
       조용히 흡수돼 입력·출력·1h 쓰기 ×1.25, 캐시 읽기 ×2.5 로 과다 계상됐다(2026-09-25 실측).
       새 자식 모델은 None(단가 미등록)으로 드러나야 PRICES 에 행이 추가된다.
    """
    if model in PRICES:
        return PRICES[model]
    for key in sorted(PRICES, key=len, reverse=True):
        if model.startswith(key) and _ID_SUFFIX.fullmatch(model[len(key):]):
            return PRICES[key]
    return None


def cache_write_split(usage):
    """(5m, 1h, assumed_1h, warn) — 캐시 쓰기 토큰을 TTL 로 가른다.

    정본은 합계 T=`cache_creation_input_tokens` 다. a=5m · b=1h 는 `usage.cache_creation` 의 분해이고,
    키가 없으면 '누락'(None), 0 은 '명시적 0' 으로 구분한다.
      · 둘 다 누락 → 분해가 없는 옛 기록이다. T 전체를 1h 로 보고 경고하지 않는다
      · 그 밖 → a·b 를 그대로 쓰고 모자란 몫 max(0, T−a−b) 를 1h 로 본다(assumed_1h)
      · 키 하나만 누락이거나 a+b≠T 면 경고 1 — 초과합(a+b>T)은 분해를 그대로 쓴다
    """
    total = usage.get("cache_creation_input_tokens", 0) or 0
    split = usage.get("cache_creation")
    a = split.get("ephemeral_5m_input_tokens") if isinstance(split, dict) else None
    b = split.get("ephemeral_1h_input_tokens") if isinstance(split, dict) else None
    if a is None and b is None:
        return 0, 0, total, 0
    warn = 1 if (a is None or b is None or (a or 0) + (b or 0) != total) else 0
    a, b = a or 0, b or 0
    return a, b, max(0, total - a - b), warn


def call_cost(price, usage):
    """(비용 $, assumed_1h 토큰, 경고 수) — 한 요청(또는 advisor iteration)의 usage 를 단가로 환산한다."""
    tin = usage.get("input_tokens", 0) or 0
    cr = usage.get("cache_read_input_tokens", 0) or 0
    out = usage.get("output_tokens", 0) or 0
    w5, w1, assumed, warn = cache_write_split(usage)
    cost = (tin * price[0] + (w1 + assumed) * price[1] + cr * price[2] + out * price[3] + w5 * price[4]) / 1e6
    return cost, assumed, warn


def advisor_summary(agg):
    """advisor 호출 수(tool id) · 결과 수 · usage 관측 호출 · 비용 미측정 호출 · 모델별 usage."""
    by_model = collections.defaultdict(lambda: collections.Counter())
    observed = 0
    for iters in agg.adv_iters.values():
        for it in iters:
            observed += 1
            row = by_model[it.get("model") or "?"]
            row["calls"] += 1
            row["input"] += it.get("input_tokens", 0) or 0
            row["cache_write"] += it.get("cache_creation_input_tokens", 0) or 0
            row["cache_read"] += it.get("cache_read_input_tokens", 0) or 0
            row["output"] += it.get("output_tokens", 0) or 0
            price = price_for(it.get("model") or "?")
            if price:
                row["cost_micro"] += int(round(call_cost(price, it)[0] * 1e6))
            else:
                row["unpriced"] += 1
    calls = len(agg.adv_call_ids)
    return {
        "calls": calls,
        "results": len(agg.adv_result_ids),
        "usage_observed": observed,
        # ⛔ 0 으로 쓰지 않는다 — 호출은 있는데 usage 가 없는 몫(옛 기록 · iterations 누락)이다
        "usage_missing": max(0, calls - observed),
        "by_model": {m: dict(c) for m, c in sorted(by_model.items())},
    }


def norm_wf_name(raw):
    """`/a/b/code-pair.js` · `foo-wf_00000000-004.js` · `foo` → 공통 이름."""
    if not raw:
        return "?"
    name = os.path.basename(str(raw).rstrip("/"))
    if name.endswith(".js"):
        name = name[:-3]
    return RE_WF_SUFFIX.sub("", name)


def tool_result_text(block):
    """tool_result content 는 문자열이거나 [{type:text,text:…}] 다."""
    content = block.get("content")
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = []
        for item in content:
            if isinstance(item, dict) and isinstance(item.get("text"), str):
                parts.append(item["text"])
        return "\n".join(parts)
    return ""


# ── 1. 트랜스크립트 집계 ────────────────────────────────────────────────────
class TranscriptAgg(object):
    """assistant 메시지의 usage·timestamp·attributionSkill·isSidechain 집계.

    ⛔ 중복 제거는 **파일 단위**로 `message.id` 를 본다. 같은 메시지가 세션 파일과
       sidechain 파일에 각각 나타나는 경우가 있어 전역 dedup 을 걸면 worker 행이 사라진다
       (evidence/latency_agg.py 와 같은 범위 — report.md §2.1 이 그 값으로 나왔다).
    """

    def __init__(self):
        self.by_model = collections.defaultdict(lambda: collections.Counter())
        self.lat = collections.defaultdict(list)
        self.ctx = collections.defaultdict(list)
        self.cost_per_call = collections.defaultdict(list)
        self.unpriced = collections.Counter()  # 단가 미등록 모델 → 호출 수 (비용 표에서 빠진 몫)
        self.by_skill = collections.defaultdict(lambda: collections.Counter())
        self.skill_lat = collections.defaultdict(list)
        self.skill_effort = collections.defaultdict(lambda: collections.Counter())
        self.wf_calls = collections.Counter()
        self.wf_id_to_name = {}
        self.n_files = 0
        self.n_files_with_msgs = 0
        self.n_msgs = 0
        self.effort_all = collections.Counter()
        # advisor — 호출·결과는 블록 id(전역 고유), usage 는 요청 키별 가장 긴 iterations 목록
        self.adv_call_ids = set()
        self.adv_result_ids = set()
        self.adv_iters = {}
        # 질문(1b) — 호출 id(전역 고유)로 한 번만 센다. 원문은 담지 않는다(유형 · 시각 · 문항별 답 종류만)
        self.q_calls = {}                              # 호출 id → {session, at, types, bad, in_window, dups}
        self.q_results = {}                            # 호출 id → {at, kinds} — 먼저 읽은 답 하나
        self.q_prompts = collections.defaultdict(set)  # 세션 → 사용자 입력 줄 시각(턴 경계 · 메인 줄만)
        self.q_sessions = set()                        # 기간 안 메인 줄이 있는 세션 — 비면 자료 없음(관측된 0 과 가른다)
        self.unreadable_files = 0                      # 열지 못한 기록 파일
        # Lead(메인 줄)의 MCP 호출(9b 확장) — 호출 id 로 한 번만 · 이름 · 세션 · 시각 · 결과 종류만(본문은 담지 않는다)
        self.mcp_calls = {}                            # 호출 id → {session, at, name, in_window}
        self.mcp_results = {}                          # 호출 id → success | empty | error — 결과가 없는 호출은 판독 불가

    def add_file(self, path, since, until):
        self.n_files += 1
        entries = []
        session = os.path.splitext(os.path.basename(path))[0]   # 줄에 sessionId 가 없을 때만 쓴다
        try:
            handle = open(path, "r", errors="replace")
        except OSError:
            self.unreadable_files += 1
            return
        with handle:
            for line in handle:
                if not line.startswith("{"):
                    continue
                try:
                    obj = json.loads(line)
                except ValueError:
                    continue
                if obj.get("type") not in ("user", "assistant"):
                    continue
                stamp = parse_ts(obj.get("timestamp"))
                if stamp is not None:   # 질문은 기간 밖 줄도 본다 — 기간은 호출 시각으로 자르고, 기간 안 질문의 답 · 턴 경계는 그 밖에 있을 수 있다
                    self._scan_questions(obj, stamp, since <= stamp < until, session)
                    self._scan_mcp(obj, stamp, since <= stamp < until, session)
                if stamp is None or stamp < since or stamp >= until:
                    continue
                entries.append((stamp, obj))
        if not entries:
            return
        used = False
        prev_user = None
        seen_ids = set()
        seen_tool_ids = set()
        for stamp, obj in entries:
            if obj.get("type") == "user":
                prev_user = stamp
                self._scan_tool_results(obj)
                continue
            # ⛔ 하나의 assistant 메시지가 **content 블록마다 한 줄씩** 기록된다 —
            #    thinking·text·tool_use 가 같은 `message.id` 를 공유하고 `usage` 도 매 줄
            #    반복된다(실측: code-pair Workflow 호출 11건 중 5건이 그 메시지의 두 번째
            #    이후 줄에 있다). 그래서 축마다 dedup 키가 다르다:
            #      · usage/지연 → `message.id` (줄 반복을 한 번으로)
            #      · tool_use  → 블록 `id` (⛔ message.id 로 거르면 블록이 통째로 사라진다)
            self._scan_workflow_calls(obj, seen_tool_ids)
            # ⛔ advisor 도 message.id 중복 건너뛰기보다 **먼저** 본다 — 호출 블록이 같은 메시지의
            #    두 번째 이후 줄에 있으면 아래 `continue` 가 통째로 버린다(tool_use 와 같은 이유).
            self._scan_advisor(obj)
            message = obj.get("message") or {}
            usage = message.get("usage") or {}
            if not usage:
                continue
            key_id = message.get("id") or obj.get("requestId")
            if key_id is not None:
                if key_id in seen_ids:
                    continue
                seen_ids.add(key_id)
            model = message.get("model") or "?"
            if model in EXCLUDED_MODELS:
                continue
            used = True
            self.n_msgs += 1
            side = "worker" if obj.get("isSidechain") else "main"
            self._accumulate(model, side, obj, usage, stamp, prev_user)
        if used:
            self.n_files_with_msgs += 1

    def _scan_advisor(self, obj):
        message = obj.get("message") or {}
        content = message.get("content")
        if isinstance(content, list):
            for block in content:
                if not isinstance(block, dict):
                    continue
                if block.get("type") == "server_tool_use" and block.get("name") == "advisor" and block.get("id"):
                    self.adv_call_ids.add(block["id"])
                elif block.get("type") == "advisor_tool_result" and block.get("tool_use_id"):
                    self.adv_result_ids.add(block["tool_use_id"])
        iters = [it for it in ((message.get("usage") or {}).get("iterations") or [])
                 if isinstance(it, dict) and it.get("type") == "advisor_message"]
        key = obj.get("requestId") or message.get("id")
        # 같은 요청의 줄마다 iterations 가 반복된다 — 요청 키로 한 번만, 가장 긴 목록을 남긴다
        if iters and key is not None and len(iters) > len(self.adv_iters.get(key, ())):
            self.adv_iters[key] = iters

    def _scan_questions(self, obj, stamp, in_window, fallback_session):
        """질문 도구 호출 · 그 답 · 사용자 입력 줄(턴 경계)을 모은다(1b).

        ⛔ 같은 호출 id 의 두 번째 이후 기록(세션 재개 · compact 뒤 재기록)은 dups 로만 센다 — 호출 · 세션 · 시각은 처음 읽은 것이다.
           답도 처음 읽은 것 하나다. 서브에이전트 줄(isSidechain)의 입력은 그 워커의 작업 지시라 턴 경계가 아니다.
        """
        session = obj.get("sessionId") or fallback_session
        main = not obj.get("isSidechain")
        if in_window and main:
            self.q_sessions.add(session)
        content = (obj.get("message") or {}).get("content")
        blocks = [b for b in content if isinstance(b, dict)] if isinstance(content, list) else []
        if main and fz_readers.human_prompt(obj) is not None:   # 턴 경계 = 사람이 친 입력 — 작업 알림 · 하네스 감싸개는 아니다(판독 = fz_readers 한 곳)
            self.q_prompts[session].add(stamp)
        if obj.get("type") == "user":
            for block in blocks:
                call_id = block.get("tool_use_id")
                if (block.get("type") == "tool_result" and isinstance(call_id, str) and call_id in self.q_calls
                        and call_id not in self.q_results):
                    self.q_results[call_id] = {"at": stamp, "kinds": answer_kinds(
                        obj.get("toolUseResult"), block.get("is_error"), len(self.q_calls[call_id]["types"]))}
            return
        for block in blocks:
            call_id = block.get("id")
            if block.get("type") != "tool_use" or block.get("name") != QUESTION_TOOL or not isinstance(call_id, str):
                continue
            if call_id in self.q_calls:
                self.q_calls[call_id]["dups"] += 1
                continue
            payload = block.get("input")
            items = payload.get("questions") if isinstance(payload, dict) else None
            bad = not (isinstance(items, list) and items and all(isinstance(item, dict) for item in items))
            self.q_calls[call_id] = {"session": session, "at": stamp, "types": ["other"] if bad else [question_type(i) for i in items],
                                     "bad": bad, "in_window": in_window, "dups": 0}

    def _scan_mcp(self, obj, stamp, in_window, fallback_session):
        """Lead(메인 줄)의 `mcp__` 호출과 그 결과 종류. 서브에이전트 줄은 워커 점검(fz_wf_metrics --mcp-audit)의 몫이라 세지 않는다."""
        if obj.get("isSidechain"):
            return
        content = (obj.get("message") or {}).get("content")
        blocks = [b for b in content if isinstance(b, dict)] if isinstance(content, list) else []
        if obj.get("type") == "user":
            for block in blocks:
                call_id = block.get("tool_use_id")
                if (block.get("type") == "tool_result" and isinstance(call_id, str) and call_id in self.mcp_calls
                        and call_id not in self.mcp_results):
                    self.mcp_results[call_id] = lead_mcp_kind(self.mcp_calls[call_id]["name"], block.get("is_error"), block.get("content"))
            return
        for block in blocks:
            call_id, name = block.get("id"), block.get("name")
            if (block.get("type") == "tool_use" and isinstance(call_id, str) and isinstance(name, str) and name.startswith("mcp__")
                    and call_id not in self.mcp_calls):
                self.mcp_calls[call_id] = {"session": obj.get("sessionId") or fallback_session, "at": stamp, "name": name,
                                           "in_window": in_window}

    def _accumulate(self, model, side, obj, usage, stamp, prev_user):
        tin = usage.get("input_tokens", 0) or 0
        cw = usage.get("cache_creation_input_tokens", 0) or 0
        cr = usage.get("cache_read_input_tokens", 0) or 0
        out = usage.get("output_tokens", 0) or 0
        think = ((usage.get("output_tokens_details") or {}).get("thinking_tokens", 0)) or 0
        key = (model, side)
        counter = self.by_model[key]
        counter["msgs"] += 1
        counter["in"] += tin
        counter["cache_w"] += cw
        counter["cache_r"] += cr
        counter["out"] += out
        counter["think"] += think
        self.ctx[key].append(tin + cw + cr)
        w5, w1, _, _ = cache_write_split(usage)
        counter["cache_w_5m"] += w5
        counter["cache_w_1h"] += w1
        price = price_for(model)
        if price:
            cost, assumed, warn = call_cost(price, usage)
            counter["cache_w_assumed_1h"] += assumed
            counter["cache_w_warn"] += warn
            counter["cost_micro"] += int(round(cost * 1e6))
            self.cost_per_call[key].append(cost)
        else:
            self.unpriced[model] += 1
        latency = None
        if prev_user is not None:
            delta = (stamp - prev_user).total_seconds()
            if 0 < delta < 1800:
                latency = delta
                self.lat[key].append(delta)

        effort = obj.get("effort") or "-"
        self.effort_all[effort] += 1
        skill = obj.get("attributionSkill") or "-"
        sk = self.by_skill[skill]
        sk["msgs"] += 1
        sk["out"] += out
        sk["think"] += think
        sk["cache_r"] += cr
        sk["cache_w"] += cw
        if side == "worker":
            sk["worker_msgs"] += 1
        self.skill_effort[skill][effort] += 1
        if latency is not None:
            self.skill_lat[skill].append(latency)

    def _scan_workflow_calls(self, obj, seen_tool_ids):
        content = (obj.get("message") or {}).get("content")
        if not isinstance(content, list):
            return
        for block in content:
            if not isinstance(block, dict) or block.get("type") != "tool_use":
                continue
            if block.get("name") != "Workflow":
                continue
            block_id = block.get("id")
            if block_id is not None:
                if block_id in seen_tool_ids:
                    continue
                seen_tool_ids.add(block_id)
            payload = block.get("input") or {}
            script = payload.get("script") or ""
            found = RE_INLINE_NAME.search(script) if script else None
            if payload.get("scriptPath"):
                name = norm_wf_name(payload.get("scriptPath"))
            elif found:
                name = norm_wf_name(found.group(1))
            else:
                name = norm_wf_name(payload.get("name") or "?")
            self.wf_calls[name] += 1

    def _scan_tool_results(self, obj):
        """Workflow 기동 응답에서 `wf_<id>` ↔ 스크립트 파일명을 잇는다.

        ⛔ 계약이 적은 `…/workflows/scripts/<name>-wf_<id>.js` 형제 파일은 **scriptPath 로
           띄운 워크플로에는 존재하지 않는다**(인라인 스크립트만 저장된다). 실측상
           code-pair·peer-review 가 정확히 그 경우여서, 그 경로만 쓰면 스테이지 카운트가
           달린 wf 폴더들의 이름이 전부 미해결로 남는다. 기동 응답 본문의
           `Transcript dir:` + `Script file:` 짝이 54/54 를 덮는다(실측).
        """
        content = (obj.get("message") or {}).get("content")
        if not isinstance(content, list):
            return
        for block in content:
            if not isinstance(block, dict) or block.get("type") != "tool_result":
                continue
            text = tool_result_text(block)
            if "Transcript dir:" not in text:
                continue
            dir_m = RE_WF_DIR.search(text)
            script_m = RE_WF_SCRIPT.search(text)
            if dir_m and script_m:
                wf_id = os.path.basename(dir_m.group(1).rstrip("/"))
                self.wf_id_to_name[wf_id] = norm_wf_name(script_m.group(1))


def collect_transcripts(projects_root, since, until):
    agg = TranscriptAgg()
    pattern = os.path.join(projects_root, "**", "*.jsonl")
    # ⛔ recursive glob 유지 — subagents/**/agent-*.jsonl 이 worker 행의 유일한 출처다.
    for path in sorted(glob.glob(pattern, recursive=True)):
        agg.add_file(path, since, until)
    return agg


# ── 1b. 질문 (AskUserQuestion 호출 · 답 짝) ─────────────────────────────────
# 위 트랜스크립트 훑기에서 질문 도구 호출과 그 답(tool_result)의 짝을 읽는다 — 실행 행에 칸을 더하지 않아 이미 쌓인 기록에도 그대로 쓴다.
# ⛔ 질문 · 답 · 선택지 문구는 담지 않는다 — 호출마다 유형 · 시각 · 문항별 답 종류만 남기고, 리포트에는 유형 · 수 · 분만 낸다.
# 유형 표(머리표 → 유형)는 이 한 곳이 정본이다. 머리표는 질문 도구 header 칸의 글자 그대로이고, 정한 줄은 아래다:
#   승인 `Phase 4`       modules/fz-pipeline-proposal.md § AskUserQuestion 선택지
#   모드 `모드`          modules/mode-gate.md § 질문 형식
#   작업 폴더 `작업 폴더`  modules/context-artifacts.md § Work Dir Resolution
# 표에 없는 머리표는 other(그 밖)다. 문항은 제 머리표를 따르고, 호출은 표에 있는 첫 문항의 유형을 따른다(승인 · 모드 질문에 GPT 질문이 붙는다).
QUESTION_TOOL = "AskUserQuestion"
QUESTION_HEADERS = {"Phase 4": "approval", "모드": "mode", "작업 폴더": "work_dir",
                    # 정지 질문 — 질문으로 끝나는 정지 규칙의 정본 머리표(modules/fz-pipeline-proposal.md · lead-action-default.md ·
                    #   skills/fz-modernize · skills/fz-code). 크기 정지 = 승인된 범위 안에서 크기만 넘음 · 범위 이탈 = 범위도 벗어남
                    "범위 확인": "scope", "크기 정지": "size_stop", "범위 이탈": "scope_exit", "마찰 정지": "friction"}
QUESTION_TYPES = ("approval", "mode", "work_dir", "scope", "size_stop", "scope_exit", "friction", "other")
QUESTION_TYPE_TEXT = {"approval": "승인", "mode": "모드", "work_dir": "작업 폴더", "scope": "범위 확인", "size_stop": "크기 정지",
                      "scope_exit": "범위 이탈", "friction": "마찰 정지", "other": "그 밖"}
STOP_TYPES = ("scope", "size_stop", "scope_exit", "friction")
# 문항별 답 종류 — 첫 선택지 비율의 분모는 first + other_option(단일 선택이고 답이 선택지 라벨 하나로 복원된 문항)뿐이다
ANSWER_KINDS = ("first", "other_option", "multi", "custom", "unanswered", "unreadable")
ANSWER_KIND_TEXT = {"first": "첫 선택지", "other_option": "다른 선택지", "multi": "다중 선택", "custom": "직접 입력",
                    "unanswered": "미응답", "unreadable": "판독 실패"}
# 실행에 넣지 못한 질문 — 실행 밖 = 실행 사이 · 마지막 실행 뒤 · 실행 기록이 없는 세션
UNATTRIBUTED = ("overlap", "open_end", "before_first", "outside")
UNATTRIBUTED_TEXT = {"overlap": "겹친 실행", "open_end": "끝 없는 중단 행", "before_first": "첫 실행 앞", "outside": "실행 밖"}


def question_type(item):
    header = item.get("header") if isinstance(item, dict) else None
    return QUESTION_HEADERS.get(header.strip(), "other") if isinstance(header, str) else "other"


def call_type(types):
    return next((t for t in types if t != "other"), "other")


def answer_kinds(result, is_error, n):
    """답 기록 하나 → 문항별 답 종류 n 개. 원문은 여기서 버린다 — 돌려주는 것은 종류 이름뿐이다.

    답은 tool_result 줄의 `toolUseResult` 다(questions 와 answers — answers 는 질문 본문 → 고른 라벨 · 다중 선택은 라벨을 `, ` 로 잇는다).
    거부 · 오류(is_error)는 미응답이고, 꼴을 알아보지 못한 답(문자열 본문뿐인 기록 · 문항 수가 다른 답)은 판독 실패다.
    """
    if not isinstance(result, dict):
        return ["unanswered" if is_error else "unreadable"] * n
    answers, items = result.get("answers"), result.get("questions")
    if not isinstance(answers, dict) or not isinstance(items, list) or len(items) != n:
        return ["unreadable"] * n
    kinds = []
    for item in items:
        if not isinstance(item, dict):
            kinds.append("unreadable")
            continue
        text = item.get("question")
        answer = answers.get(text) if isinstance(text, str) else None
        labels = [o.get("label") for o in item.get("options") or [] if isinstance(o, dict)]
        if answer is not None and not isinstance(answer, str):
            kinds.append("unreadable")
        elif answer is None:
            kinds.append("unanswered")
        elif item.get("multiSelect"):
            kinds.append("multi")
        elif answer in labels:
            kinds.append("first" if answer == labels[0] else "other_option")
        else:
            kinds.append("custom")
    return kinds


def _first_ratio(answers):
    den = answers["first"] + answers["other_option"]
    return round(answers["first"] / den, 3) if den else None


def _wait_stats(waits):
    waits = sorted(waits)
    return {"waits_n": len(waits), "wait_median_min": round(med(waits), 1) if waits else None,
            "wait_p90_min": round(pct(waits, 0.9), 1) if waits else None, "wait_total_min": round(sum(waits), 1) if waits else None}


def run_spans(rows):
    """실행 키 (run_id, attempt) → (시작, 끝 | None, 열린 한도 | None).

    끝 없는 중단 행(ended_at 없음)은 같은 run_id 의 다음 시도가 시작할 때까지 열려 있다고 본다(그 start 가 앞 시도를 닫는다) —
    다음 시도가 없으면 한도도 None(끝을 모른다). 질문 귀속과 게이트 사건 귀속이 이 한 벌을 쓴다."""
    starts = collections.defaultdict(list)
    for row in rows:
        starts[row.get("run_id")].append(_run_ts(row.get("started_at")))
    out = {}
    for row in rows:
        start, end = _run_ts(row.get("started_at")), _run_ts(row.get("ended_at"))
        if end is not None and end < start:
            end = None
        bound = None if end is not None else min((s for s in starts[row.get("run_id")] if s > start), default=None)
        out[(row.get("run_id"), row.get("attempt"))] = (start, end, bound)
    return out


def span_covers(span, at):
    start, end, bound = span[:3]
    return start <= at and (at <= end if end is not None else (bound is None or at < bound))


def attribute_questions(calls, prompts, rows):
    """호출 id → (귀속, 실행 키). 실행 키 = (run_id, attempt) · 귀속이 아니면 None.

    귀속은 둘뿐이다: run — 그 세션에서 정확히 한 실행의 started_at ~ ended_at 안 · mode_turn — 모드 질문 뒤 그 세션의 첫 실행 시작이
    같은 턴이다(사이에 사용자 입력 줄이 없다 · 모드 질문은 시작 기록보다 먼저 온다). 나머지는 UNATTRIBUTED 넷 가운데 하나다.
    끝 없는 중단 행(ended_at 없음)은 같은 run_id 의 다음 시도가 시작할 때까지 열려 있다고 본다(그 start 가 앞 시도를 닫는다) —
    다음 시도가 없으면 끝을 모른다. 그런 행이 덮는 질문은 끝 없는 중단 행으로, 두 실행이 덮는 질문은 겹친 실행으로 센다.
    """
    span_of = run_spans(rows)
    spans = collections.defaultdict(list)   # 세션 → [(시작, 끝 | None, 열린 한도 | None, 실행 키)]
    for row in rows:
        sid = row.get("session_id")
        if not isinstance(sid, str) or not sid:
            continue
        key = (row.get("run_id"), row.get("attempt"))
        spans[sid].append(span_of[key] + (key,))
    out = {}
    for call_id, call in calls.items():
        at, mine = call["at"], spans.get(call["session"], [])
        if call_type(call["types"]) == "mode":
            nxt = min((sp for sp in mine if sp[0] >= at), key=lambda sp: sp[0], default=None)
            if nxt is not None and not any(at < p <= nxt[0] for p in prompts.get(call["session"], ())):
                out[call_id] = ("mode_turn", nxt[3])
                continue
        hits = [sp for sp in mine if span_covers(sp, at)]
        if len(hits) > 1:
            out[call_id] = ("overlap", None)
        elif hits:
            out[call_id] = ("run", hits[0][3]) if hits[0][1] is not None else ("open_end", None)
        elif mine and at < min(sp[0] for sp in mine):
            out[call_id] = ("before_first", None)
        else:
            out[call_id] = ("outside", None)
    return out


def fix_to_code(rows):
    """같은 세션에서 fz-fix 실행 뒤에 fz-code 실행이 시작된 수 — 질문이 아니라 실행 행으로 세는 전환(3개 파일 규칙). 세션 없는 행은 세지 않는다."""
    by_session = collections.defaultdict(list)
    for row in rows:
        if isinstance(row.get("session_id"), str) and row["session_id"] and _run_ts(row.get("started_at")) is not None:
            by_session[row["session_id"]].append(row)
    n = 0
    for mine in by_session.values():
        mine.sort(key=lambda r: _run_ts(r["started_at"]))
        n += sum(1 for a, b in zip(mine, mine[1:]) if a.get("skill") == "fz-fix" and b.get("skill") == "fz-code")
    return n


def stop_rule_counts(q, rows):
    """정지 규칙 발동 — 정지 질문 유형별 호출 수(정본 머리표) · 수정에서 구현으로 전환 수. 세션 기록이 없으면 질문 수는 None."""
    by_type = q.get("by_type") if isinstance(q, dict) else None
    out = {t: (by_type[t]["calls"] if by_type else None) for t in STOP_TYPES}
    out["fix_to_code"] = fix_to_code(rows) if rows is not None else None
    return out


def summarize_questions(agg, rows=None, window_rows=None):
    """1b 의 호출 · 답 → 유형별 호출 · 문항 · 대기(분) · 답 종류와 실행 귀속. 원문은 없다 — 유형 · 수 · 분만 낸다.

    세션 수준의 수와 대기는 귀속 없이 낸다(기간은 호출 시각). 대기 = 호출 시각 → 답 기록 시각이고 답이 없는 호출은 대기 밖이다.
    ⛔ 기간 안 세션 기록이 없으면 measured False · 수는 None 이다 — 관측된 0 과 가른다.
    rows 는 실행 기록 행(기간 무관 — 기간 앞에 시작한 실행도 귀속 대상이다)이고, None 이면 실행 기록이 없어 귀속은 None(미측정)이다.
    """
    out = {"measured": bool(agg.q_sessions), "sessions": len(agg.q_sessions), "unreadable_files": agg.unreadable_files}
    if not agg.q_sessions:
        out.update(dict.fromkeys(("sessions_with_questions", "calls", "items", "duplicates", "waits", "by_type", "answers",
                                  "first_ratio", "attribution")))
        return out
    calls = {call_id: call for call_id, call in agg.q_calls.items() if call["in_window"]}
    by_type = {t: {"calls": 0, "items": 0, "waits": [], "answers": dict.fromkeys(ANSWER_KINDS, 0)} for t in QUESTION_TYPES}
    waits = []
    for call_id, call in calls.items():
        result = agg.q_results.get(call_id)
        kinds = ["unreadable"] if call["bad"] else (result["kinds"] if result else ["unanswered"] * len(call["types"]))
        slot = by_type[call_type(call["types"])]
        slot["calls"] += 1
        if result is not None and result["at"] >= call["at"]:
            wait = (result["at"] - call["at"]).total_seconds() / 60.0
            slot["waits"].append(wait)
            waits.append(wait)
        for item_type, kind in zip(call["types"], kinds):
            by_type[item_type]["items"] += 1
            by_type[item_type]["answers"][kind] += 1
    for slot in by_type.values():
        slot.update(_wait_stats(slot.pop("waits")))
        slot["first_ratio"] = _first_ratio(slot["answers"])
    answers = {kind: sum(by_type[t]["answers"][kind] for t in QUESTION_TYPES) for kind in ANSWER_KINDS}
    out.update({
        "sessions_with_questions": len({call["session"] for call in calls.values()}),
        "calls": len(calls),
        "items": sum(slot["items"] for slot in by_type.values()),
        "duplicates": sum(call["dups"] for call in calls.values()),
        "waits": _wait_stats(waits),
        "by_type": by_type,
        "answers": answers,
        "first_ratio": _first_ratio(answers),
        "attribution": None,
    })
    if rows is None:
        return out
    attributed = attribute_questions(calls, agg.q_prompts, rows)
    counts = collections.Counter(kind for kind, _ in attributed.values())
    row_of = {(row.get("run_id"), row.get("attempt")): row for row in rows}
    groups = {}
    for call_id, (kind, key) in attributed.items():
        if key is None:
            continue
        row = row_of[key]
        group = groups.setdefault((str(row.get("skill")), str(row.get("mode"))),
                                  {"runs": set(), "calls": 0, "types": dict.fromkeys(QUESTION_TYPES, 0)})
        group["runs"].add(key)
        group["calls"] += 1
        group["types"][call_type(calls[call_id]["types"])] += 1
    window = rows if window_rows is None else window_rows   # 귀속은 기간 무관 행으로 · 수는 기간 안 행으로(옛 실행을 세지 않는다)
    out["stop_rules"] = stop_rule_counts(out, window)
    out["attribution"] = {
        "rows_without_session": sum(1 for row in rows if not (isinstance(row.get("session_id"), str) and row.get("session_id"))),
        "in_run": counts["run"],
        "mode_turn": counts["mode_turn"],
        "unattributed": {kind: counts[kind] for kind in UNATTRIBUTED},
        "by_skill_mode": [{"skill": skill, "mode": mode, "runs": len(group["runs"]), "calls": group["calls"], "types": group["types"]}
                          for (skill, mode), group in sorted(groups.items())],
    }
    return out


def render_question_section(q):
    """§10 줄 목록 — q 는 summarize_questions 결과. 유형 · 수 · 분만 적는다."""
    lines = ["## 10. 질문 (세션 기록)", ""]
    lines.append("> 트랜스크립트의 `%s` 호출과 그 답(tool_result)의 짝이다(기간은 호출 시각). 같은 호출 id 는 한 번만 센다 — 세션 재개 · "
                 "compact 뒤의 재기록은 뺐다. 유형은 질문 머리표(header)로 가른다: %s · 그 밖은 표에 없는 머리표다. 문항은 제 머리표를 따르고, "
                 "호출은 표에 있는 첫 문항의 유형을 따른다. 대기는 호출 시각부터 답 기록 시각까지다. 질문 · 답 · 선택지 문구는 담지 않는다."
                 % (QUESTION_TOOL, " · ".join("%s `%s`" % (QUESTION_TYPE_TEXT[t], h) for h, t in QUESTION_HEADERS.items())))
    lines.append("")
    if not q["measured"]:
        lines.append("자료 없음 — 기간 안에 읽은 세션 기록이 없다(⛔ 질문 0 이 아니다 · 열지 못한 기록 파일 %d)." % q["unreadable_files"])
        lines.append("")
        return lines
    lines.append("세션 %d(질문 있는 세션 %d) · 호출 %d · 문항 %d · 재기록으로 뺀 호출 줄 %d%s" % (
        q["sessions"], q["sessions_with_questions"], q["calls"], q["items"], q["duplicates"],
        (" · 열지 못한 기록 파일 %d(미측정)" % q["unreadable_files"]) if q["unreadable_files"] else ""))
    lines.append("")
    lines.append("| 유형 | 호출 | 문항 | 대기 중앙값 | 대기 p90 | 대기 합 | %s | 첫 선택지 비율 |" % " | ".join(ANSWER_KIND_TEXT[k] for k in ANSWER_KINDS))
    lines.append("|---" * (7 + len(ANSWER_KINDS)) + "|")
    rows = [(QUESTION_TYPE_TEXT[t], q["by_type"][t], q["by_type"][t], q["by_type"][t]["answers"], q["by_type"][t]["first_ratio"])
            for t in QUESTION_TYPES]
    rows.append(("합", {"calls": q["calls"], "items": q["items"]}, q["waits"], q["answers"], q["first_ratio"]))
    for label, count, wait, answers, ratio in rows:
        lines.append("| %s | %d | %d | %s | %s | %s | %s | %s |" % (
            label, count["calls"], count["items"],
            *((fmt(wait[k]) + "분") if wait[k] is not None else "n/a" for k in ("wait_median_min", "wait_p90_min", "wait_total_min")),
            " | ".join(str(answers[k]) for k in ANSWER_KINDS),
            (fmt(100.0 * ratio, 0) + "%") if ratio is not None else "n/a"))
    lines.append("")
    lines.append("> 첫 선택지 비율의 분모는 단일 선택이고 답이 선택지 가운데 하나로 복원된 문항(첫 선택지 + 다른 선택지)뿐이다. 다중 선택 · "
                 "직접 입력 · 미응답(거부 · 오류 · 답 기록 없음) · 판독 실패는 분모 밖에 따로 센다.")
    lines.append("")
    lines.append("### 10b. 실행 귀속")
    lines.append("")
    att = q["attribution"]
    if att is None:
        lines.append("실행 기록 없음 — 귀속 미측정(0 이 아니다). 위 표는 귀속 없이 낸 세션 수준의 수다.")
        lines.append("")
        return lines
    lines.append("> 위 표는 귀속 없이 낸 세션 수준의 수다. 실행에 넣는 것은 둘뿐이다: 그 세션에서 정확히 한 실행의 started_at ~ ended_at 안 "
                 "질문, 그리고 실행 시작과 같은 턴(사이에 사용자 입력 줄이 없다)에 시작보다 먼저 온 모드 질문. 끝 없는 중단 행은 같은 "
                 "실행의 다음 시도가 시작할 때까지 열려 있다고 본다.")
    lines.append("")
    unattributed = att["unattributed"]
    lines.append("귀속 %d(실행 구간 안 %d · 같은 턴의 모드 질문 %d) · 귀속 불가 %d: %s" % (
        att["in_run"] + att["mode_turn"], att["in_run"], att["mode_turn"], sum(unattributed.values()),
        " · ".join("%s %d" % (UNATTRIBUTED_TEXT[k], unattributed[k]) for k in UNATTRIBUTED))
                 + (" — 세션 id 없는 실행 행 %d 은 대조하지 못했다(미측정)" % att["rows_without_session"] if att["rows_without_session"] else ""))
    lines.append("")
    lines.append("| 스킬 | 모드 | 질문 든 실행 | 호출 | %s |" % " | ".join(QUESTION_TYPE_TEXT[t] + " 질문" for t in QUESTION_TYPES))
    lines.append("|---" * (4 + len(QUESTION_TYPES)) + "|")
    for group in att["by_skill_mode"]:
        lines.append("| %s | %s | %d | %d | %s |" % (group["skill"], group["mode"], group["runs"], group["calls"],
                                                   " | ".join(str(group["types"][t]) for t in QUESTION_TYPES)))
    if not att["by_skill_mode"]:
        lines.append("| - | - | 0 | 0 | %s |" % " | ".join("0" for _ in QUESTION_TYPES))
    lines.append("")
    st = q.get("stop_rules")
    if st:
        lines += ["### 10c. 정지 규칙 발동", "",
                  "> 질문으로 끝나는 정지를 정본 머리표로 센다. 머리표 선택은 모델의 판단이라 관측값이고, 질문 없이 멈춘 경우는 잡지 못한다. "
                  "발동 0 회는 '필요 없다' 와 '지키지 않았다' 를 가르지 못한다 — 결정의 입력으로만 쓴다.", "",
                  "정지 질문 호출: " + " · ".join("%s %s" % (QUESTION_TYPE_TEXT[t], "n/a" if st[t] is None else st[t]) for t in STOP_TYPES)
                  + " — 크기 정지는 승인된 범위 안에서 크기만 넘은 경우 · 범위 이탈은 범위도 벗어난 경우다",
                  "수정에서 구현으로 전환(같은 세션 · 실행 행): %s" % ("n/a" if st["fix_to_code"] is None else st["fix_to_code"]),
                  "최소 쓰기 범위 규칙: 관측할 사건이 없어 재지 못한다 — 재검토일에 소유자가 판단한다", ""]
    return lines


# ── 2. 워크플로 journal ─────────────────────────────────────────────────────
OVERTURN_WORDS = {"refute", "false_positive"}
UPHOLD_WORDS = {"uphold", "agree"}
ADJUST_WORDS = {"adjust"}


def count_verdicts(result):
    """result 트리를 걸어 판정 어휘를 (overturn, uphold, adjust) 로 센다.

    `refuted` bool 과 `verdict` 문자열을 같은 축에 놓는다. 값이 위 세 집합에 없으면 세지 않는다
    (예: verify 의 `verdict: "issues"`). 한 판정 = 1 카운트, 중첩 깊이 무관.
    """
    ov = up = ad = 0
    stack = [result]
    while stack:
        node = stack.pop()
        if isinstance(node, dict):
            if node.get("refuted") is True:
                ov += 1
            elif node.get("refuted") is False:
                up += 1
            verdict = node.get("verdict")
            if isinstance(verdict, str):
                if verdict in OVERTURN_WORDS:
                    ov += 1
                elif verdict in UPHOLD_WORDS:
                    up += 1
                elif verdict in ADJUST_WORDS:
                    ad += 1
            stack.extend(node.values())
        elif isinstance(node, list):
            stack.extend(node)
    return ov, up, ad


def classify_result(result):
    """result dict → (stage, 기여도 카운터). 미매치는 ('other', keys) — 서명 단계 표지다. 보고 경로는 classify_stage(§2b)가 이를 unknown 으로 바꾼다."""
    if not isinstance(result, dict):
        return "other", None
    keys = set(result.keys())
    for required, stage in STAGE_SIGNATURES:
        if set(required).issubset(keys):
            return stage, None
    return "other", tuple(sorted(keys))


def collect_journals(projects_root, since, until, wf_id_to_name):
    """wf 폴더별 실행 1건. 기간 판정은 journal.jsonl mtime(근사)."""
    rows = {}
    unknown = collections.Counter()
    pattern = os.path.join(projects_root, "*", "*", "subagents", "workflows", "wf_*", "journal.jsonl")
    for journal in sorted(glob.glob(pattern)):
        folder = os.path.dirname(journal)
        wf_id = os.path.basename(folder)
        try:
            mtime = datetime.datetime.fromtimestamp(os.path.getmtime(journal), datetime.timezone.utc)
        except OSError:
            continue
        if mtime < since or mtime >= until:
            continue
        name = wf_id_to_name.get(wf_id)
        if not name:
            name = _name_from_sibling_script(folder, wf_id) or ("unnamed:" + wf_id)
        row = rows.setdefault(
            name,
            {
                "runs": 0,
                "walls": [],
                "stages": collections.Counter(),
                "stage_verdicts": {},  # stage → {overturn, uphold, adjust} — §8.2 "스테이지 X 제거 후보" 판정의 분모 (GPT 리뷰 2026-09-06)
                "issues": 0,
                "overturn": 0,   # refuted=true · verdict refute · verdict false_positive — 판정 어휘 표준화
                "uphold": 0,     # verdict uphold · agree
                "adjust": 0,     # verdict adjust
                "adjustments": 0,
                "additions": 0,
                "results": 0,
                "stage_judgments": {},  # stage → {판정 칸…, additions} — 교차·counter 만, additions 는 판정 밖 (F-462)
            },
        )
        row["runs"] += 1
        wall = _wall_seconds(folder)
        if wall is not None:
            row["walls"].append(wall)
        _read_journal(journal, row, unknown)
    return rows, unknown


def _name_from_sibling_script(folder, wf_id):
    """`<session>/workflows/scripts/<name>-wf_<id>.js` 폴백.

    journal 은 `<session>/subagents/workflows/wf_<id>/`, 스크립트는
    `<session>/workflows/scripts/` 로 **서브트리가 다르다**(계약의 경로는 부정확 — 실측 정정).
    """
    session_dir = os.path.dirname(os.path.dirname(os.path.dirname(folder)))
    for candidate in glob.glob(os.path.join(session_dir, "workflows", "scripts", "*" + wf_id + ".js")):
        return norm_wf_name(candidate)
    return None


WALL_TAIL_BYTES = 64 * 1024   # 끝 기록 시각을 찾는 꼬리 창 — 그 안에 시각 있는 줄이 없으면 2배씩 넓힌다


def _line_stamp(raw):
    """JSONL 한 줄(bytes)의 최상위 timestamp → epoch 초. 잘린 줄 · 시각 없는 줄은 None."""
    try:
        obj = json.loads(raw)
    except ValueError:
        return None
    stamp = parse_ts(obj.get("timestamp")) if isinstance(obj, dict) else None
    return stamp.timestamp() if stamp is not None else None


def _agent_span(path):
    """agent 기록 하나의 (첫 기록 시각, 끝 기록 시각) epoch 초. 앞에서 첫 시각 줄 · 꼬리 창에서 마지막 시각 줄만 읽는다."""
    with open(path, "rb") as handle:
        first = next((s for s in map(_line_stamp, handle) if s is not None), None)
        if first is None:
            return None
        size = handle.seek(0, os.SEEK_END)
        window = WALL_TAIL_BYTES
        while True:
            start = max(0, size - window)
            handle.seek(start)
            for raw in reversed(handle.read().split(b"\n")):
                stamp = _line_stamp(raw)
                if stamp is not None:
                    return first, stamp
            if start == 0:
                return first, first
            window *= 2


def _wall_seconds(folder):
    """wf 폴더의 wall(초) — agent 기록마다 첫 · 끝 timestamp 를 읽어 min(첫) ~ max(끝).

    mtime 차분은 파일마다 마지막으로 쓴 시각만 보므로 첫 에이전트가 돈 구간이 빠진다. 재시도 run 은 앞 시도의
    agent 까지 넣어 길게 잡는다(fz_wf_metrics 의 wall 은 마지막 시도만). 기록 시각이 있는 agent 가 없으면 None.
    """
    firsts, lasts = [], []
    for path in glob.glob(os.path.join(folder, "agent-*.jsonl")):
        try:
            span = _agent_span(path)
        except OSError:
            continue
        if span is not None:
            firsts.append(span[0])
            lasts.append(span[1])
    if not firsts:
        return None
    return max(lasts) - min(firsts)


def _read_journal(journal, row, unknown):
    # ⛔ result 줄에는 분류 근거가 없다 — `started` 줄이 agentId · label 을, 형제 `agent-<agentId>.meta.json` 이
    #    agentType 을 든다. result 만 읽으면 키 집합 추측만 남는다(F-462). started 는 같은 에이전트의 result 보다
    #    먼저 쓰이고, 재시도는 새 agentId 로 started 를 다시 쓴다(실표본 tests/fixtures/wf-metrics/journal-replay).
    folder = os.path.dirname(journal)
    labels_by_agent = {}
    labels_by_key = {}   # agentId 가 빠진 result 의 폴백 — key 는 재시도에도 같다
    agent_types = {}
    try:
        handle = open(journal, "r", errors="replace")
    except OSError:
        return
    with handle:
        for line in handle:
            if not line.startswith("{"):
                continue
            try:
                obj = json.loads(line)
            except ValueError:
                continue
            if obj.get("type") == "started":
                label = obj.get("label")
                if isinstance(label, str):
                    if isinstance(obj.get("agentId"), str):
                        labels_by_agent[obj["agentId"]] = label
                    if isinstance(obj.get("key"), str):
                        labels_by_key[obj["key"]] = label
                continue
            if obj.get("type") != "result":
                continue
            row["results"] += 1
            result = obj.get("result")
            agent_id = obj.get("agentId")
            label = labels_by_agent.get(agent_id) if isinstance(agent_id, str) else None
            if label is None and isinstance(obj.get("key"), str):
                label = labels_by_key.get(obj["key"])
            stage, unknown_keys = classify_stage(result, label, _agent_type(folder, agent_id, agent_types))
            row["stages"][stage] += 1
            if unknown_keys is not None:
                unknown[unknown_keys] += 1
            if not isinstance(result, dict):
                continue
            issues = result.get("issues")
            if isinstance(issues, list):
                row["issues"] += len(issues)
            # ⛔ 판정은 최상위에만 있지 않다 — `challenges[].verdict`(peer-review counter)·
            #    `adjustments[].verdict`(교차)·top-level `refuted`(refute 스테이지) 세 형태를
            #    실측했다(2026-09-06: refuted 33 · uphold/refute 23 · agree/adjust/false_positive 226).
            #    최상위 `refuted` 만 세면 peer-review 의 counter 기여도가 0 으로 찍힌다(측정 실패).
            judgments = count_judgments(stage, result)
            if judgments is None:
                overturn, uphold, adjust = count_verdicts(result)
            else:
                # 교차·counter 는 형태별 판정에서 합계를 낸다 — peer delta 교차는 verdict 문자열이 없어 트리 걷기로는
                # (0, 0, 0) 이고(F-462), additions 원소는 판정이 아니다. agree·uphold → uphold · false_positive·refute → overturn.
                overturn = judgments.get("false_positive", 0) + judgments.get("refute", 0)
                uphold = judgments.get("agree", 0) + judgments.get("uphold", 0)
                adjust = judgments["adjust"]
                sj = row["stage_judgments"].setdefault(stage, dict.fromkeys(JUDGMENT_FIELDS[stage] + ("additions",), 0))
                for field, value in judgments.items():
                    sj[field] += value
            row["overturn"] += overturn
            row["uphold"] += uphold
            row["adjust"] += adjust
            # ⛔ 합계만 남기면 "교차가 뒤집고 counter 가 유지"와 그 반대가 같은 숫자가 된다 — 스테이지 키를 보존한다.
            sv = row["stage_verdicts"].setdefault(stage, {"overturn": 0, "uphold": 0, "adjust": 0})
            sv["overturn"] += overturn
            sv["uphold"] += uphold
            sv["adjust"] += adjust
            for field in ("adjustments", "additions"):
                value = result.get(field)
                if isinstance(value, list):
                    row[field] += len(value)
            if stage == "counter":      # counter 의 새 지적 — 판정 칸 밖 additions (F-462) · review-live missedFindings · peer-review missedIssues
                row["additions"] += sum(len(result[k]) for k in ("missedFindings", "missedIssues") if isinstance(result.get(k), list))


# ── 2b. 스테이지 판별 · 교차/counter 판정 (F-462) ─────────────────────────────
# 판별 순서: (a) started 줄 라벨 줄기 → (b) 형제 meta.json agentType → (c) STAGE_SIGNATURES → (d) unknown.
# ⛔ 키 서명만으로는 실 review-live · peer-review · plan-lean2 결과를 못 가른다(2026-11-01 실 journal 49건):
#    search 렌즈 `{findings}` · counter `{challenges, missedFindings}` · plan-lean2 결과가 other 로 샜고,
#    peer delta 교차는 cross 로 잡혀도 판정이 (0, 0, 0) 이었다.
# ⛔ 라벨은 **정확 일치**만 쓴다 — `stage1-*`→렌즈 · `stage2-*`→교차 같은 접두 규칙 금지. code-pair 는
#    stage1-impl(changeset) · stage2-review*(verify), plan-collaborative 는 stage1-draft · stage2-impact 로 같은 접두를
#    다른 뜻에 쓴다(workflows/*.js label 실측). 표에 없는 라벨은 다음 단계로 넘어간다.
# ⛔ 라벨을 바꾸면 그 결과는 unknown 이 아니라 (c) 서명 스테이지(review1 · cross)로 조용히 빠진다 —
#    tests/fixtures/telemetry/stage-class 의 label-drift 칸이 표의 라벨이 workflows/*.js 에 그대로 있는지 본다.
# ⛔ `review1` 은 라벨 없는 journal 의 Stage 1 렌즈가 (c) 에서 받는 이름이다 — 라벨이 있으면 같은 형태가 `lens` 다.
#    (c) 에서 `lens` 로 바꾸지 않는다: 그 서명이 렌즈에만 붙는지 확인되지 않았고, (c) 는 옛 journal 을 옛 이름대로
#    두는 단계다. 라벨 있는 실행과 없는 실행이 섞인 기간이면 §3 · §3b · §3c 에서 두 행으로 갈린다.
LABEL_STAGE = {
    "stage1-arch": "lens",
    "stage1-quality": "lens",
    "stage1-correctness": "lens",
    "stage1-symbolic": "lens",
    "stage1-pattern": "lens",
    "stage2-arch-on-peers": "cross",
    "stage2-quality-on-peers": "cross",
    "stage2-sym-on-pat": "cross",
    "stage2-pat-on-sym": "cross",
    "stage3-counter": "counter",
    "stage3-merge": "merge",
    # ⬇ 2026-11-05 label 규약(F-531) — 워크플로 label 은 이 표의 키 또는 `<키>:<세부>` 다. 스테이지명은 예전 키 서명 판정이 붙이던 이름을 따른다
    "r1-paths": "discover-paths",
    "r2-paths": "discover-paths",
    "landscape": "discover-landscape",
    "merge": "merge",
    "lens": "lens",
    "cost": "discover-cost",
    "swarm": "swarm",
}
# 지운 워크플로(plan-lean2 · plan-collaborative · code-pair · review-live)의 라벨 — 옛 실행을 읽을 때만 쓴다. 새 라벨을 여기에 넣지 않는다
RETIRED_LABEL_STAGE = {
    "stage2-arch-on-quality": "cross",
    "stage2-quality-on-arch": "cross",
    "lean2-full": "plan-full",
    "lean2-edge": "plan-edge",
    "lean2-impact-arch": "plan-impact",
    "lean2-merge": "plan-merge",
    "stage1-impl": "changeset",
    "stage2-review-arch": "verify",
    "stage2-review-quality": "verify",
    "stage2-review": "verify",
    "stage3-revise": "changeset",
    "stage0-direction": "plan-direction",
    "stage0-rebuttal": "plan-direction",
    "stage0-final": "plan-direction",
    "stage1-draft": "plan-full",
    "stage2-impact": "plan-impact",
    "stage2-edge": "plan-edge",
    "stage2-arch": "plan-impact",
    "stage3-impact-on-edge": "cross",
    "stage3-edge-on-impact": "cross",
    "stage4-integrate": "plan-merge",
    "stage5-recheck": "verify",
}
# agentType 은 스크립트가 넘길 때만 `workflow-subagent` 가 아니다. 한 스테이지에만 쓰이는 것만 둔다 —
# review-arch·quality·correctness(렌즈·교차 겸용) · plan-structure · plan-edge-case · plan-impact(여러 워크플로의
# 분석·교차 겸용)는 스테이지를 정하지 못한다.
AGENT_TYPE_STAGE = {
    "fz:review-counter": "counter",
    "fz:plan-merge": "plan-merge",
}
# 교차·counter 판정 칸. additions 는 판정이 아니라 새 지적이라 칸 밖에 따로 센다.
JUDGMENT_FIELDS = {
    "cross": ("agree", "adjust", "false_positive"),
    "counter": ("uphold", "adjust", "refute"),
}
# search 교차의 동의 어휘는 `confirmed` 다(workflows/search-cross-verify.js CrossSchema verdict enum).
# ⛔ 공용 UPHOLD_WORDS 에 넣지 않는다 — count_verdicts 트리 걷기를 쓰는 다른 스테이지의 의미가 바뀐다. search 분기에서만 넓힌다.
SEARCH_UPHOLD_WORDS = UPHOLD_WORDS | {"confirmed"}
RE_AGENT_ID = re.compile(r"^[A-Za-z0-9_-]+$")


def label_stem(label):
    """`judge:8811b9` → `judge`. 라벨이 없거나 문자열이 아니면 None."""
    if not isinstance(label, str):
        return None
    return label.split(":", 1)[0].strip() or None


def _agent_type(folder, agent_id, cache):
    """`<folder>/agent-<agentId>.meta.json` 의 agentType. 없거나 못 읽으면 None — 분류는 다음 단계로 넘어간다."""
    if not isinstance(agent_id, str) or not RE_AGENT_ID.match(agent_id):
        return None
    if agent_id not in cache:
        cache[agent_id] = None
        try:
            with open(os.path.join(folder, "agent-%s.meta.json" % agent_id), "r", errors="replace") as handle:
                meta = json.load(handle)
        except (OSError, ValueError):
            meta = None
        if isinstance(meta, dict) and isinstance(meta.get("agentType"), str):
            cache[agent_id] = meta["agentType"]
    return cache[agent_id]


def classify_stage(result, label=None, agent_type=None):
    """(stage, 미매치 키) — (a) 라벨 줄기 → (b) agentType → (c) 키 서명(`classify_result`) → (d) `unknown`.

    미매치 키는 (d) 에서만 채운다(dict 아닌 result 는 `<타입명>` 한 원소). ⛔ (d) 를 `other` 로 되돌리지 말 것 —
    `other` 는 '분류했는데 기타' 로 읽혀 분류 실패가 보이지 않는다(F-462). `classify_result` 의 'other' 는
    서명 단계 안의 미매치 표지로 남는다(tests/telemetry/stage_signatures_keys.py 가 그 값으로 판별 불가 쌍을 가른다).
    """
    stem = label_stem(label)
    stage = LABEL_STAGE.get(stem) or RETIRED_LABEL_STAGE.get(stem)
    if stage is None and isinstance(agent_type, str):
        stage = AGENT_TYPE_STAGE.get(agent_type)
    if stage is not None:
        return stage, None
    stage, keys = classify_result(result)
    if stage != "other":
        return stage, None
    if keys is None:
        keys = ("<%s>" % type(result).__name__,)
    return "unknown", keys


def _list_or_empty(value):
    return value if isinstance(value, list) else []


def _scalar_ids(values):
    """스칼라 id 집합 — bool · None · 컨테이너는 뺀다."""
    return {v for v in values if isinstance(v, (str, int)) and not isinstance(v, bool)}


def _vocab_counts(items, upheld, overturned, uphold_words=UPHOLD_WORDS):
    """[{verdict}] → {upheld, adjust, overturned}. 어휘 밖 값은 세지 않는다(기본 어휘는 `count_verdicts` 와 같다)."""
    out = {upheld: 0, "adjust": 0, overturned: 0}
    for item in _list_or_empty(items):
        verdict = item.get("verdict") if isinstance(item, dict) else None
        if not isinstance(verdict, str):
            continue
        if verdict in uphold_words:
            out[upheld] += 1
        elif verdict in ADJUST_WORDS:
            out["adjust"] += 1
        elif verdict in OVERTURN_WORDS:
            out[overturned] += 1
    return out


def count_judgments(stage, result):
    """교차·counter result → {판정 칸…, additions}. 다른 스테이지 · dict 아님은 None.

    교차 세 형태(2026-11-01 실 journal):
      · review-live 쌍 `adjustments[{id, newSeverity, note, verdict}]` — verdict 를 공용 어휘로 센다
      · peer-review delta `{reviewedIds, adjustments, rejections}` — verdict 문자열이 없다. 규칙은
        workflows/peer-review.js `expandCross` 와 같다: agree = reviewedIds(중복 제거) 중 adjustments ·
        rejections 의 id 에 없는 것 · adjust = len(adjustments) · false_positive = len(rejections). 차집합이라 음수가 없다.
      · search 쌍 `reviewed[{id, note, verdict}]` — 동의 어휘가 `confirmed` 다(SEARCH_UPHOLD_WORDS)
    counter: `challenges[].verdict` uphold · refute + 옛 refute 워커의 최상위 `refuted` bool.
    additions = len(additions) (+ counter 는 len(missedFindings) · peer-review 는 len(missedIssues)) — 판정 칸에 섞지 않는다.
    """
    if stage not in JUDGMENT_FIELDS or not isinstance(result, dict):
        return None
    if stage == "counter":
        out = _vocab_counts(result.get("challenges"), "uphold", "refute")
        if result.get("refuted") is True:
            out["refute"] += 1
        elif result.get("refuted") is False:
            out["uphold"] += 1
        out["additions"] = sum(len(_list_or_empty(result.get(k))) for k in ("additions", "missedFindings", "missedIssues"))
        return out
    if isinstance(result.get("reviewedIds"), list):
        adjusted, rejected = _list_or_empty(result.get("adjustments")), _list_or_empty(result.get("rejections"))
        judged = _scalar_ids(e.get("id") for e in adjusted + rejected if isinstance(e, dict))
        out = {
            "agree": len(_scalar_ids(result["reviewedIds"]) - judged),
            "adjust": len(adjusted),
            "false_positive": len(rejected),
        }
    elif isinstance(result.get("reviewed"), list):
        out = _vocab_counts(result["reviewed"], "agree", "false_positive", SEARCH_UPHOLD_WORDS)
    else:
        out = _vocab_counts(result.get("adjustments"), "agree", "false_positive")
    out["additions"] = len(_list_or_empty(result.get("additions")))
    return out


# ── 3. fz-findings frontmatter ──────────────────────────────────────────────
OWNER_DEFAULT = "plugin"   # 머리말 owner 가 없는 엔트리의 귀속(레지스트리 README §4 — 없으면 플러그인 귀속)
CLASS_ALIAS = {"추가": "affordance"}   # 옛 class 이름 → 정규값(0.60.x 까지 `추가` 가 정규값이었다 — 갱신 안 한 엔트리를 같은 칸으로 센다)
# cost 첫 토막 — 숫자 + 단위(레지스트리 README §4 · 분 · 초 · 턴 · K토큰 · 회 · 개입). 못 읽으면 0 이 아니라 unparsed 다.
RE_COST_HEAD = re.compile(r"^\s*(\d{1,9}(?:\.\d+)?)\s*(분|초|턴|K토큰|회|개입)")   # 정수부 9자리까지 — 넘으면 못 읽은 cost(합이 넘칠 수 없다)


def _entry_class(meta):
    """frontmatter `class:`(hole · miss · works · retired · drag · affordance · obsolescence) — 없으면 `-` · 옛 별칭은 정규값으로."""
    value = meta.get("class") or "-"   # 값 = 주석 · 감싼 따옴표를 걷은 전체(fz_readers — census · recheck_of 와 같은 판독)
    return CLASS_ALIAS.get(value, value)


def _num(value):
    """합계 표기 — 정수면 int, 아니면 소수 둘째 자리까지(JSON · Markdown 이 같은 값을 쓴다)."""
    return int(value) if value == int(value) else round(value, 2)


def _cost_summary(rows):
    """창 안 `cost:` 행 → (owner, gap_type, 단위)별 합 · 건수 + 하네스 마찰 분 · 포인터 충돌 · unparsed.

    rows = [(엔트리 id, owner, gap_type, cost 값)] — **파일 이름 순**이어야 한다(같은 포인터의 대표 = 첫 토막을 읽은 행 중 첫 엔트리).
    ⛔ `@` 뒤 실행 포인터가 같은 행은 한 번만 센다(같은 run 을 두 엔트리가 세는 경우 — README §4). 대표와 owner · gap_type ·
       값 · 단위 중 하나라도 다르면 `conflicts` 에 (포인터, 엔트리 id 목록)으로 남긴다 — 어느 쪽이 맞는지 정하지 않는다.
    ⛔ 첫 토막을 못 읽은 cost 는 0 으로 더하지 않고 `unparsed` 로 센다. `harness_minutes` = 분 합 + 초 합 ÷ 60(다른 단위는 섞지 않는다).
    """
    groups, by_pointer, unparsed = {}, {}, 0
    for fid, owner, gap, raw in rows:
        head = RE_COST_HEAD.match(raw)
        if not head:
            unparsed += 1
            continue
        value, unit = float(head.group(1)), head.group(2)
        pointer = " ".join(raw.partition("@")[2].split())   # 공백 정리 — 줄 맞춤 공백 차이로 같은 run 이 둘로 갈리지 않는다
        sig = (owner, gap, value, unit)
        if pointer:
            seen = by_pointer.get(pointer)
            if seen is not None:
                seen["ids"].append(fid)
                if sig != seen["sig"]:
                    seen["conflict"] = True
                continue
            by_pointer[pointer] = {"sig": sig, "ids": [fid], "conflict": False}
        group = groups.setdefault((owner, gap, unit), [0.0, 0])
        group[0] += value
        group[1] += 1
    minutes = sum(s for (_, _, unit), (s, _) in groups.items() if unit == "분")
    seconds = sum(s for (_, _, unit), (s, _) in groups.items() if unit == "초")
    return {
        "groups": [{"owner": o, "gap_type": g, "unit": u, "sum": _num(s), "n": n}
                   for (o, g, u), (s, n) in sorted(groups.items(), key=lambda kv: (kv[0][0] != OWNER_DEFAULT,) + kv[0])],
        "harness_minutes": _num(minutes + seconds / 60.0),
        "conflicts": [{"pointer": p, "ids": s["ids"]} for p, s in sorted(by_pointer.items()) if s["conflict"]],
        "unparsed": unparsed,
    }


def collect_findings(findings_dir, since, until, ledger_path=None):
    """`---` 블록에서 date·detector·stage·status·gap_type·harness_verdict·owner·class·cost 만 읽는다.

    owner 는 대기열 스냅샷을 귀속별로 나눌 때와 cost 합의 귀속에만 쓴다(`backlog["owner"]` — 없으면 OWNER_DEFAULT · 합 = backlog n).
    ⛔ 재발 간선 · 뿌리 · 트랙 D 후보(failure_class)는 owner 와 무관하게 센다 — 귀속이 달라도 같은 재발이다.
    ⛔ frontmatter `class:` 의 분포 키는 `entry_class` 다 — 이 파일의 `class` 는 재발 계열(failure_class) 뜻이다(트랙 D).
       창 안 → `entry_class` · 대기열 → `backlog["entry_class"]`. cost 는 창 안 엔트리만 `_cost_summary` 로 합한다(`cost`).

    ⛔ harness_verdict 는 **읽기만** 한다. 없으면 detector 로 추정:
       user→missed · self→caught · 그 외→external. 추정치는 표에 `(추정)` 로 표기한다.
    """
    out = {
        "n": 0,
        "total_files": 0,
        "skipped_no_frontmatter": 0,
        "unreadable": [],        # 읽기 실패 — frontmatter 없음과 섞지 않는다(미측정)
        "by_month": collections.Counter(),
        "detector": collections.Counter(),
        "stage": collections.Counter(),
        "status": collections.Counter(),
        "gap_type": collections.Counter(),
        "verdict": collections.Counter(),
        "verdict_estimated": 0,
        "axis": collections.Counter(),
        "entry_class": collections.Counter(),   # frontmatter class 분포(창 안) — 옛 `추가` 는 affordance
        # 대기열 스냅샷 — 기간 창과 무관하게 entries 전체(미반영 재고). 나이는 until 기준.
        "backlog": {"n": 0, "weighted": 0, "axis": collections.Counter(), "axis_age60": collections.Counter(),
                    "age": collections.Counter(), "recurs_edges": 0, "recurs_roots": collections.Counter(),
                    "owner": collections.Counter(),   # 귀속별 대기 — 값은 건수만(합 = n)
                    "entry_class": collections.Counter()},
        "enumeration_error": None,
    }
    names, cost_rows, cost_undated = [], [], 0
    if not findings_dir:
        # ⛔ 빈 경로를 그대로 열거하면 현재 폴더를 훑는다(옛 glob("F-*.md") 가 그랬다) — 미설정으로 밝힌다
        out["enumeration_error"] = "미설정 (--findings-dir · FZ_FINDINGS_DIR 비어 있음)"
    else:
        try:
            # ⛔ glob 금지 — 권한 오류를 예외 없이 빈 목록으로 돌려줘 '0건' 이 된다(F-271). scandir 은 던진다.
            names = sorted(e.name for e in os.scandir(findings_dir)
                           if e.name.startswith("F-") and e.name.endswith(".md"))
        except OSError as e:
            out["enumeration_error"] = "%s: %s" % (type(e).__name__, e)
    for name in names:
        path = os.path.join(findings_dir, name)
        out["total_files"] += 1
        try:
            meta = fz_readers.frontmatter(open(path, encoding="utf-8", errors="replace").read())
        except OSError as e:
            out["unreadable"].append("%s %s" % (name, type(e).__name__))
            continue
        if meta is None:
            # ⛔ 읽지 못한 파일을 세지 않으면 분모가 조용히 줄어든다.
            out["skipped_no_frontmatter"] += 1
            continue
        day = meta.get("date")
        stamp = safe_day(day)
        axis = str(meta.get("axis") or "-")
        backlog = out["backlog"]
        backlog["n"] += 1
        backlog["owner"][str(meta.get("owner") or OWNER_DEFAULT)] += 1
        backlog["entry_class"][_entry_class(meta)] += 1
        bundle = str(meta.get("bundle_size") or "")
        backlog["weighted"] += int(bundle) if bundle.isdigit() else 1
        backlog["axis"][axis] += 1
        if stamp is None:
            backlog["age"]["(date 없음)"] += 1
        else:
            days = (until - stamp).days
            backlog["age"]["<30" if days < 30 else "30-59" if days < 60 else "60+"] += 1
            if days >= 60:
                backlog["axis_age60"][axis] += 1
        root = re.match(r"^\[?\s*(F-\d{3,}[a-z]?)", str(meta.get("recurs_of") or ""))
        if root:
            backlog["recurs_edges"] += 1
            backlog["recurs_roots"][root.group(1)] += 1
        if stamp is not None and (stamp < since or stamp >= until):
            continue
        out["n"] += 1
        out["axis"][axis] += 1
        out["entry_class"][_entry_class(meta)] += 1
        cost = str(meta.get("cost") or "").strip()
        if cost and stamp is None:   # 날짜 없는 cost 는 어느 창 합에도 넣지 않는다 — 같은 포인터의 날짜 있는 cost 를 밀어내지 않게 따로 센다
            cost_undated += 1
        elif cost:   # 칸 없음 · 빈 칸은 cost 없음이다(unparsed 아님)
            cost_rows.append((str(meta.get("id") or name[:-3]), str(meta.get("owner") or OWNER_DEFAULT),
                              str(meta.get("gap_type") or "-"), cost))
        if stamp is not None:
            out["by_month"][str(day)[:7]] += 1
        else:
            out["by_month"]["(date 없음)"] += 1
        detector = str(meta.get("detector") or "-").split()[0] if meta.get("detector") else "-"
        detector = detector.rstrip(",")
        out["detector"][detector] += 1
        for stage in _as_list(meta.get("stage")):
            out["stage"][stage] += 1
        out["status"][str(meta.get("status") or "-")] += 1
        out["gap_type"][str(meta.get("gap_type") or "-")] += 1
        verdict = meta.get("harness_verdict")
        if verdict:
            out["verdict"][str(verdict)] += 1
        else:
            out["verdict_estimated"] += 1
            if detector == "user":
                out["verdict"]["missed(추정)"] += 1
            elif detector == "self":
                out["verdict"]["caught(추정)"] += 1
            else:
                out["verdict"]["external(추정)"] += 1
    out["cost"] = _cost_summary(cost_rows)
    out["cost"]["undated"] = cost_undated
    # 열거가 실패했으면 배출도 재지 않는다 — 부모 폴더 추정이 엉뚱한 APPLIED.md 를 읽는다
    root = None if out["enumeration_error"] else os.path.dirname(os.path.normpath(findings_dir))
    out["outflow"] = _collect_outflow(root, since, until)
    out["track_d"] = _collect_track_d(None if out["enumeration_error"] else findings_dir)
    td = out["track_d"]
    td["unregistered"], td["ledger_state"] = [], "미판정(원장 경로 없음)"
    if ledger_path and not out["enumeration_error"]:
        try:
            with open(ledger_path, encoding="utf-8") as handle:
                td["unregistered"], td["ledger_state"] = unregistered_candidates(td["candidates"], handle.read()), None
        except OSError as e:
            td["ledger_state"] = "미판정(원장 읽기 실패 %s)" % type(e).__name__
    return out


RE_RECUR_PHRASE = re.compile(r"(F-\d{3,}[a-z]?)[^\n]{0,40}재발|재발[^\n]{0,40}(F-\d{3,}[a-z]?)")
RE_REOBS_HEAD = re.compile(r"^#{2,3}\s*재관측\b")
RE_DAY = re.compile(r"\d+-\d+-\d+")     # 숫자 덩어리 전체 — 부분 문자열(`2026-11-301` 의 `2026-11-30`)을 날짜로 뽑지 않는다 · 판정은 `_calendar_day`


def _calendar_day(s):
    """`YYYY-MM-DD` 이고 달력에 있으면 s, 아니면 None — `2026-11-31` 은 관측일이 아니다."""
    try:
        return s if re.fullmatch(r"\d{4}-\d{2}-\d{2}", s) and datetime.date.fromisoformat(s) else None
    except ValueError:
        return None


def _reobs_days(body):
    """(본문 `## 재관측 … YYYY-MM-DD …` 절 머리의 날짜 집합, 달력에 없는 날짜 목록) — 펜스 밖 머리 줄만(인용한 예시는 관측이 아니다)."""
    days, bad = set(), []
    for _, line in fz_readers.unfenced_lines(body):   # 울타리 판독 = fz_readers 한 곳(위생 검사 · 노트 검사와 같다)
        if RE_REOBS_HEAD.match(line):
            for d in RE_DAY.findall(line):
                if _calendar_day(d):
                    days.add(d)
                else:
                    bad.append(d)
    return days, bad


def _collect_track_d(findings_dir):
    """트랙 D 후보 — 같은 `failure_class`(README §4) 묶음의 서로 다른 관측일 수. 기간 창과 무관하다.

    관측일 = 구성원의 `date` ∪ 본문 `## 재관측 … YYYY-MM-DD` 절 머리의 날짜(README §4 작성 규칙 — 같은 클래스 재관측은
    새 ID 대신 절로 적는다. 절을 세지 않으면 규칙을 지킬수록 승격 계수가 굶는다).

    관측일은 세션 수가 아니다 — 자정을 넘긴 한 세션은 2일, 같은 날 별개 세션 둘은 1일이다.
    ⛔ `recurs_of` 는 묶지 않는다(같은 축이어도 원인이 다를 수 있다) — 클래스가 다른 간선만 `related` 로 보인다.
    ⛔ 본문 '재발' 언급도 잇지 않는다 — 클래스가 다른 대상을 가리키는 엔트리 수만 `unlinked` 로 센다.
    """
    out = {"candidates": [], "related": [], "unlinked": 0, "unmeasured": [], "chain_mismatch": []}
    if not findings_dir:
        return out
    members = {}
    arc = os.path.join(os.path.dirname(os.path.normpath(findings_dir)), ".archive")
    for folder, archived in ((findings_dir, False), (arc, True)):
        try:
            names = sorted(e.name for e in os.scandir(folder) if re.match(r"^F-\d{3,}", e.name) and e.name.endswith(".md"))
        except FileNotFoundError:
            continue                       # archive 가 없는 레지스트리 — 빈 것이 맞다
        except OSError as e:
            out["unmeasured"].append("%s 열거 %s" % (os.path.basename(folder), type(e).__name__))
            continue
        for name in names:
            path = os.path.join(folder, name)
            try:                           # 한 번만 읽는다 — 못 읽은 엔트리는 frontmatter 없음과 섞지 않고 미측정으로 센다
                text = open(path, encoding="utf-8", errors="replace").read()
            except OSError as e:
                out["unmeasured"].append("%s %s" % (name, type(e).__name__))
                continue
            meta = fz_readers.frontmatter(text)
            if meta is None:
                continue
            fid = re.match(r"^F-\d{3,}[a-z]?", name).group(0)
            if archived and fid in members:
                continue                   # 같은 번호가 live 에도 있으면 live 가 이긴다 — archive 가 덮으면 live 묶음이 사라진다
            body = fz_readers.frontmatter_body(text)
            day = str(meta.get("date") or "")
            reobs, bad = _reobs_days(body)
            if day and not _calendar_day(day):
                bad.insert(0, "date: " + day)
            if bad:                        # ⛔ 틀린 날짜는 관측일에서 빼고 미측정으로 알린다 — 조용히 세거나 버리지 않는다
                out["unmeasured"].append("%s 날짜 형식 틀림 %s" % (name, " · ".join(bad)))
            root = re.match(r"^\[?\s*(F-\d{3,}[a-z]?)", str(meta.get("recurs_of") or ""))
            members[fid] = {"class": str(meta.get("failure_class") or ""), "archived": archived,
                            "day": _calendar_day(day),
                            "reobs": reobs,
                            "recurs_of": root.group(1) if root else None,
                            "refs": {a or b for a, b in RE_RECUR_PHRASE.findall(body)} - {fid}}
    groups = collections.defaultdict(list)
    for fid, m in members.items():
        if m["class"]:
            groups[m["class"]].append(fid)
        cls_of = lambda other: members.get(other, {}).get("class")  # noqa: E731
        if m["recurs_of"] and cls_of(m["recurs_of"]) != m["class"]:
            out["related"].append({"id": fid, "recurs_of": m["recurs_of"]})
            if m["class"] and cls_of(m["recurs_of"]):   # 두 클래스를 다 알 때만 정렬 후보다
                out["chain_mismatch"].append({"id": fid, "class": m["class"], "recurs_of": m["recurs_of"],
                                              "target_class": cls_of(m["recurs_of"])})
        if any(cls_of(ref) != m["class"] or not m["class"] for ref in m["refs"]):
            out["unlinked"] += 1
    for cls, ids in groups.items():
        days = {members[i]["day"] for i in ids if members[i]["day"]} | {d for i in ids for d in members[i]["reobs"]}
        if len(days) >= 2 and any(not members[i]["archived"] for i in ids):
            out["candidates"].append({"class": cls, "days": len(days), "members": [
                {"id": i, "date": members[i]["day"] or "-", "archived": members[i]["archived"]}
                for i in sorted(ids, key=lambda i: (members[i]["day"] or "", i))]})
    out["candidates"].sort(key=lambda c: (-c["days"], c["class"]))
    return out


def ledger_track_d_ids(ledger_text):
    """원장 `### D-` 절이 인용한 F-ID — 묶음의 ID 하나라도 여기 있으면 등재다."""
    ids = set()
    for sec in re.split(r"^### ", ledger_text, flags=re.M)[1:]:
        if sec.startswith("D-"):
            ids.update(re.findall(r"\bF-\d{3,}[a-z]?\b", sec))
    return ids


def unregistered_candidates(candidates, ledger_text):
    cited = ledger_track_d_ids(ledger_text)
    return [c for c in candidates if not any(m["id"] in cited for m in c["members"])]


def track_d_unregistered(findings_dir, ledger_path):
    """릴리스 대조(check_release_closes) 가 빌려 쓰는 공개 함수 — (미등재 후보 목록, 미판정 사유 | None)."""
    td = _collect_track_d(findings_dir)
    if td["unmeasured"]:
        return [], "일부 미측정 — " + " · ".join(td["unmeasured"])
    try:
        with open(ledger_path, encoding="utf-8") as handle:
            text = handle.read()
    except OSError as e:
        return [], "원장 읽기 실패 %s" % type(e).__name__
    return unregistered_candidates(td["candidates"], text), None


def normalize_findings_dir(path):
    """레지스트리 루트를 받으면 entries/ 로 바꾼다(F-313) — (경로, NOTE 또는 None).

    ⛔ 정규화는 CLI 층에서만 한다. collect_findings 는 받은 폴더를 그대로 연다(빈 결과로 끝내지 않는다).
    """
    is_entry = lambda e: re.match(r"^F-\d{3,}", e.name) and e.name.endswith(".md")  # noqa: E731
    sub = os.path.join(path, "entries") if path else ""
    try:
        if not path or any(is_entry(e) for e in os.scandir(path)) or not os.path.isdir(sub):
            return path, None
    except OSError:
        return path, None   # 받은 폴더를 못 읽으면 collect_findings 가 같은 오류로 열거 실패(미측정)를 낸다
    try:
        if not any(is_entry(e) for e in os.scandir(sub)):
            return path, None
    except OSError:
        pass   # entries/ 를 못 읽으면 그쪽을 넘긴다 — 루트를 열면 엔트리 0 이 '마찰 0 분' 으로 찍혔다(F-844)
    return sub, "NOTE findings-dir → entries/ (%s)" % sub


# APPLIED 4열 행(배출 · 수동)의 넷째 칸 머리 → 처리 값. 레거시 6열 대장은 다섯째 칸(`applied` 등)을 그대로 쓴다.
# ⛔ 앞에서부터 접두 매칭이다 — `applied-outside`(사용자가 CLAUDE.md · 메모리에 반영)는 `applied` **앞**에 둔다. 뒤에 두면 `applied` 로 센다.
OUTFLOW_KIND = (("works", "works"), ("subsumed", "subsumed"), ("rejected", "rejected"), ("expired", "expired"),
                ("applied-outside", "applied-outside"), ("applied", "applied"),
                ("릴리즈", "closes"), ("CORRECTION", "correction"))


def _collect_outflow(root, since, until):
    """배출 흐름 — `.archive/` 의 axis 분포 + APPLIED 대장 행의 처리 값 분포(전체 · 창 안).

    ⛔ 창 안 집계는 첫 칸이 날짜인 행만 센다 — 릴리즈 배출 행의 첫 칸은 버전이라 날짜를 모른다(`undated_rows` 로 따로 센다).
    도구 대 그 밖의 배출 비율은 archive 에 axis 가 있는 엔트리로만 낸다 — axis 없는 옛 배출본은 `-` 로 남긴다.
    """
    out = {"archived": 0, "axis": collections.Counter(), "kind": collections.Counter(),
           "kind_in_window": collections.Counter(), "undated_rows": 0, "error": None, "unreadable": []}
    if root is None:
        out["error"] = "미측정 (entries 열거 실패 · 미설정)"
        return out
    arc = os.path.join(root, ".archive")
    if os.path.isdir(arc):
        try:
            names = sorted(e.name for e in os.scandir(arc) if e.name.startswith("F-") and e.name.endswith(".md"))
        except OSError as e:
            out["error"] = "archive %s: %s" % (type(e).__name__, e)
            names = []
        for name in names:
            out["archived"] += 1
            try:
                meta = fz_readers.frontmatter(open(os.path.join(arc, name), encoding="utf-8", errors="replace").read()) or {}
            except OSError as e:
                out["unreadable"].append("archive %s %s" % (name, type(e).__name__))   # axis 를 '-' 로 지어내지 않는다
                continue
            out["axis"][str(meta.get("axis") or "-")] += 1
    applied = os.path.join(root, "APPLIED.md")
    try:
        text = open(applied, encoding="utf-8").read()
    except OSError:
        return out
    for _, line in fz_readers.unfenced_lines(text):   # 울타리 안 예시 행은 대장 행이 아니다
        cells = [c.strip() for c in line.split("|")]
        if len(cells) < 6 or not re.match(r"^\*{0,2}F-\d{3,}", cells[2]):
            continue
        if len(cells) == 6:              # 4열: 날짜·버전 | slug | 근거 | 처리
            kind = next((k for head, k in OUTFLOW_KIND if cells[4].startswith(head)), "other")
        else:                            # 레거시 대장: 날짜 | ID | class | 한 줄 | 처리 | 반영처
            kind = cells[5].strip("`") if len(cells) > 6 else "other"
        out["kind"][kind] += 1
        day = safe_day(cells[1])
        if day is not None:
            if since <= day < until:
                out["kind_in_window"][kind] += 1
        else:
            out["undated_rows"] += 1
    return out


def _as_list(value):
    if value is None:
        return []
    text = str(value).strip()
    if text.startswith("[") and text.endswith("]"):
        text = text[1:-1]
    return [part.strip().strip("'\"") for part in text.split(",") if part.strip()]


def _read_frontmatter(path):
    """엔트리 파일 → frontmatter dict 또는 None(못 읽음 · frontmatter 없음 · 안 닫힘). 판독 규칙은 fz_readers 한 곳이다.

    ⛔ 템플릿 시절 `class: hole   # hole | miss …` 꼴 주석이 값에 섞여 있었다(2026-10-29 실측 51줄) — 주석은 공용 판독이 걷는다."""
    try:
        with open(path, "r", errors="replace") as handle:
            return fz_readers.frontmatter(handle.read())
    except OSError:
        return None


# ── 4. 정적 부하 (measure_constraint_load.py 표1 파싱) ───────────────────────
RE_LOAD_ROW = re.compile(r"^([A-Za-z][\w-]*)\s+(\d+)\s+(\d+)\s+(\d+)\s+(\d+)%\s*$")


def parse_constraint_table(text):
    """표1 행: `skill  refs  floor(글자÷4)  ceil(글자÷4)  floor%`. 열 폭 고정이 아니라 공백 분해."""
    rows = {}
    in_table = False
    for line in text.splitlines():
        if line.startswith("■ 표1"):
            in_table = True
            continue
        if in_table and line.startswith("■"):
            break
        if not in_table:
            continue
        match = RE_LOAD_ROW.match(line.strip())
        if match:
            rows[match.group(1)] = {
                "refs": int(match.group(2)),
                "floor": int(match.group(3)),
                "ceil": int(match.group(4)),
                "floor_pct": int(match.group(5)),
            }
    return rows


def collect_static_load(plugin_root):
    """실패는 `n/a` 로 흘린다 — 플러그인이 없는 머신에서도 리포트는 나와야 한다."""
    script = os.path.join(plugin_root, "scripts", "measure_constraint_load.py")
    if not os.path.isfile(script):
        return {}, "measure_constraint_load.py 없음: " + script
    try:
        proc = subprocess.run(
            [sys.executable, script, plugin_root],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=180,
        )
    except Exception as exc:  # noqa: BLE001 — 리포트가 도구 실패로 죽으면 안 된다
        return {}, "실행 실패: %s" % exc
    text = proc.stdout.decode("utf-8", "replace")
    rows = parse_constraint_table(text)
    if not rows:
        return {}, "표1 파싱 0행 (exit %d) — ⛔ 측정 실패 의심" % proc.returncode
    return rows, None


def read_last_snapshot(telemetry_dir):
    """snapshots.tsv 직전 행(dict). 없으면 None."""
    path = os.path.join(telemetry_dir, "snapshots.tsv")
    if not os.path.isfile(path):
        return None
    try:
        with open(path, "r", errors="replace") as handle:
            lines = [ln.rstrip("\n") for ln in handle if ln.strip()]
    except OSError:
        return None
    if len(lines) < 2:
        return None
    header = lines[0].split("\t")
    return dict(zip(header, lines[-1].split("\t")))


# ── 4b. 실행 기록 (run_metrics.py 가 쓴 runs.jsonl) ──────────────────────────
RUN_SCHEMA = 1                                           # run_metrics.py 와 같은 이름 · 같은 값
RUN_STATUSES = ("completed", "interrupted", "failed")    # run_metrics.py 와 같은 이름 · 같은 값
RUN_OPEN_STALE_HOURS = 24.0                              # run_metrics.py 와 같은 이름 · 같은 값 — 그쪽에서는 sweep 기본값이자 start --reuse-open 의 재사용 한도다
RUN_REQUIRED = ("run_id", "attempt", "skill", "mode", "status", "started_at")


def fz_owned_skill(name):
    """F-312 — fz 플러그인이 소유한 스킬 귀속인가(`fz:` 네임스페이스 · 네임스페이스 없는 `fz` · `fz-*`).
    호스트 프로젝트 스킬(`shop:…`) · 다른 플러그인(`koreanizer` 등)은 fz 감사의 대상이 아니다."""
    s = str(name)
    return s.split(":", 1)[0] == "fz" if ":" in s else (s == "fz" or s.startswith("fz-"))


def skill_scope(by_skill, all_skills=False):
    """(스킬 표에 넣을 이름, 범위 머리). 기본은 fz 소유만 — 호스트 · 다른 플러그인 · 미귀속(`-`)을 섞으면 fz 감사가
    호스트 사용량으로 오염된다(F-312: 미귀속 14,327 행이 표 맨 위였다). ⛔ 뺀 것은 숫자로 남긴다 — 포함 + 제외 + 미귀속 = 전체."""
    msgs = {n: by_skill[n]["msgs"] for n in by_skill}
    un = msgs.get("-", 0)
    if all_skills:
        names = list(msgs)
        excluded = []
    else:
        names = [n for n in msgs if n != "-" and fz_owned_skill(n)]
        excluded = sorted((n for n in msgs if n != "-" and not fz_owned_skill(n)), key=lambda n: (-msgs[n], n))
    inc = [n for n in names if n != "-"]
    return names, {
        "filter": "all" if all_skills else "fz",
        "included_skills": len(inc),
        "included_msgs": sum(msgs[n] for n in inc),
        "excluded_skills": len(excluded),
        "excluded_msgs": sum(msgs[n] for n in excluded),
        "excluded_top": excluded[:5],
        "unattributed_msgs": un,
        "total_msgs": sum(msgs.values()),
    }


def skill_routes(plugin_root=None):
    """스킬마다 도달 경로(F-148) — 'manual-only'(`disable-model-invocation: true` — 자동 로드만 막고 수동 호출은 된다 ·
    guides/skill-authoring.md) · 'agent-preload'(`user-invocable: false` 또는 agents/*.md `skills:` 경유) · 'auto'.
    사용 0 을 '미사용' 으로 읽어도 되는 것은 auto 뿐이다 — 다른 경로의 0 은 그 경로에서의 0 이다(재관측 F-503)."""
    root = plugin_root or DEFAULT_PLUGIN_ROOT
    preload = set()
    for f in sorted(glob.glob(os.path.join(root, "agents", "*.md"))):
        try:
            text = open(f, encoding="utf-8").read()
        except OSError:
            continue
        close = fz_readers.frontmatter_close(text)   # 목록 값(`skills:` 아래 `- 항목`)은 머리 범위 안에서 읽는다
        head = text[:close[0]] if close else ""
        m = re.search(r"^skills:\s*\n((?:\s+-\s*\S+\s*\n?)+)", head, re.M)
        preload |= {x.split(":")[-1] for x in re.findall(r"-\s*(\S+)", m.group(1))} if m else set()
    out = {}
    for f in sorted(glob.glob(os.path.join(root, "skills", "*", "SKILL.md"))):
        name = os.path.basename(os.path.dirname(f))
        try:
            fm = fz_readers.frontmatter(open(f, encoding="utf-8").read()) or {}
        except OSError:
            continue
        if fm.get("disable-model-invocation") == "true":
            out[name] = "manual-only"
        elif fm.get("user-invocable") == "false" or name in preload:
            out[name] = "agent-preload"
        else:
            out[name] = "auto"
    return out


def skill_table_lines(rows):
    """스킬별 부하 표 — 경로 열과 '사용 0' 표기(F-148). auto 가 아닌 경로의 0 은 미사용 판정 불가다."""
    lines = ["| 스킬 | 경로 | 호출 | 출력 tok | thinking% | 캐시읽기 tok | 지연 중앙값 | 지연 p90 | 워커 비율 | effort 분포 |",
             "|---|---|---|---|---|---|---|---|---|---|"]
    for row in rows:
        effort = " · ".join("%s:%d" % (k, v) for k, v in sorted(row["effort"].items(), key=lambda kv: -kv[1]))
        route = row.get("route") or "?"
        calls = "{:,}".format(row["msgs"])
        if not row["msgs"]:
            calls = "0" if route == "auto" else "0 (이 경로의 0 — 미사용 판정 불가)"
        lines.append("| %s | %s | %s | %s | %s | %s | %s | %s | %s | %s |" % (
            row["skill"], route, calls, "{:,}".format(row["output"]),
            (fmt(row["thinking_pct"], 0) + "%") if row["thinking_pct"] is not None else "n/a",
            "{:,}".format(row["cache_read"]),
            (fmt(row["latency_median_s"]) + "s") if row["latency_median_s"] is not None else "n/a",
            (fmt(row["latency_p90_s"]) + "s") if row["latency_p90_s"] is not None else "n/a",
            (fmt(row["worker_pct"], 0) + "%") if row["worker_pct"] is not None else "n/a",
            effort or "-"))
    return lines


def canonical_run_skill(name):
    """run_metrics.canonical_skill 과 같은 규칙 — 과거 행의 별칭(plan → fz-plan)을 집계에서만 합친다(행 파일은 고치지 않는다) [F-532]."""
    s = str(name)
    skills = os.path.join(DEFAULT_PLUGIN_ROOT, "skills")
    if not os.path.isfile(os.path.join(skills, s, "SKILL.md")) and os.path.isfile(os.path.join(skills, "fz-" + s, "SKILL.md")):
        return "fz-" + s
    return s
# Harness 판정의 실행 수 경계 — experiment-log.md §5.4 "10건 → 이슈 0건 Gate = Neutral 후보"
HARNESS_MIN_RUNS = 10
# 행 findings 객체의 키 — run_metrics.py FINDINGS_PARTS · FINDINGS_TOTAL 과 같은 이름(§5.4 의 이름 그대로)
HARNESS_FINDINGS = ("gpt_unique_findings", "claude_unique_findings", "convergent_findings", "total_findings")


def _run_ts(value):
    """ISO 시각 → aware datetime. 시간대 없는 값은 UTC 로 읽는다 — aware 와 섞어 비교하면 TypeError 다."""
    when = parse_ts(value)
    if when is not None and when.tzinfo is None:
        when = when.replace(tzinfo=datetime.timezone.utc)
    return when


def collect_runs(runs_root, since=None, until=None):
    """`<runs_root>/*/runs.jsonl` → {rows, unreadable, files, open, open_stale}. since/until(aware datetime)이 있으면 started_at 이 그 안인 행만.

    ⛔ 못 읽은 것은 버리지 않고 센다 — 깨진 줄 · 모르는 schema · 필수 키 없음 · started_at 판독 실패 · 열리지 않는 파일.
       unreadable 은 기간과 무관하다(기간을 판정할 수 없는 행이다).
    open 은 `<runs_root>/*/open/*.json` 표지 수다 — start 뒤 end 가 불리지 않은 시도(지금 상태 · 기간 무관)이고, open_stale 은 그중
    표지 mtime 이 RUN_OPEN_STALE_HOURS 보다 오래된 것이다. 표지는 세기만 하고 닫지 않는다(이 스크립트는 기록하지 않는다).
    """
    out = {"rows": [], "unreadable": 0, "files": 0, "open": 0, "open_stale": 0}
    for path in sorted(glob.glob(os.path.join(runs_root, "*", "runs.jsonl"))):
        out["files"] += 1
        try:
            with open(path, "r", encoding="utf-8", errors="replace") as handle:
                lines = handle.read().splitlines()
        except OSError:
            out["unreadable"] += 1
            continue
        for line in lines:
            if not line.strip():
                continue
            try:
                row = json.loads(line)
            except ValueError:
                out["unreadable"] += 1
                continue
            if (not isinstance(row, dict) or type(row.get("schema")) is not int or row["schema"] != RUN_SCHEMA
                    or any(key not in row for key in RUN_REQUIRED)):
                out["unreadable"] += 1
                continue
            row["skill"] = canonical_run_skill(row["skill"])
            started = _run_ts(row.get("started_at"))
            if started is None:
                out["unreadable"] += 1
                continue
            if (since is not None and started < since) or (until is not None and started >= until):
                continue
            out["rows"].append(row)
    out["rows"].sort(key=lambda r: _run_ts(r.get("started_at")))
    now = datetime.datetime.now(datetime.timezone.utc).timestamp()
    for marker in sorted(glob.glob(os.path.join(runs_root, "*", "open", "*.json"))):
        out["open"] += 1
        try:
            age = now - os.stat(marker).st_mtime
        except OSError:
            continue
        if age > RUN_OPEN_STALE_HOURS * 3600.0:
            out["open_stale"] += 1
    return out


def summarize_runs(collected):
    """스킬 · 모드별 실행 · 완료 · 중단 · 실패 수와 완료 행 wall 중앙값(분). 중단 행은 끝 시각을, 모드 unknown 행(시작을 부르지 않은 실행 · 깨진 표지)은 시작 시각을 몰라 wall 에 넣지 않는다."""
    groups = {}
    for row in collected["rows"]:
        group = groups.setdefault((str(row.get("skill")), str(row.get("mode"))),
                                  {"n": 0, "completed": 0, "interrupted": 0, "failed": 0, "walls": []})
        group["n"] += 1
        status = row.get("status")
        if status in RUN_STATUSES:
            group[status] += 1
        if status == "completed" and row.get("mode") != "unknown":
            start, end = _run_ts(row.get("started_at")), _run_ts(row.get("ended_at"))
            if start is not None and end is not None and end >= start:
                group["walls"].append((end - start).total_seconds() / 60.0)
    by_skill_mode = []
    for (skill, mode), group in sorted(groups.items()):
        walls = group["walls"]
        by_skill_mode.append({
            "skill": skill,
            "mode": mode,
            "n": group["n"],
            "completed": group["completed"],
            "interrupted": group["interrupted"],
            "failed": group["failed"],
            "wall_median_min": round(med(walls), 1) if walls else None,
        })
    return {"n": len(collected["rows"]), "by_skill_mode": by_skill_mode, "unreadable": collected["unreadable"],
            "open": collected["open"], "open_stale": collected["open_stale"], "task_size": summarize_task_size(collected["rows"])}


TASK_SIZE_BUCKETS = ((0, 3, "Step 0-3"), (4, 8, "Step 4-8"), (9, None, "Step 9+"))


def summarize_task_size(rows):
    """일의 크기(run_metrics.py 의 plan_steps · plan_files) — 모드별 분포와 Step 수 구간별 완료 · 중단 · 실패.

    두 칸이 계획이 승인한 크기다(계획이 읽은 파일 · 실제로 바뀐 파일은 아니다). 두 칸 가운데 하나라도 없거나 음이 아닌 정수가 아니면 미측정으로 따로 센다."""
    by_mode, buckets, unmeasured = {}, {}, 0
    for row in rows:
        steps, files = row.get("plan_steps"), row.get("plan_files")
        if not (type(steps) is int and type(files) is int and steps >= 0 and files >= 0):
            unmeasured += 1
            continue
        mode = by_mode.setdefault(str(row.get("mode")), {"steps": [], "files": []})
        mode["steps"].append(steps)
        mode["files"].append(files)
        label = next(lab for lo, hi, lab in TASK_SIZE_BUCKETS if steps >= lo and (hi is None or steps <= hi))
        bucket = buckets.setdefault(label, {"n": 0, "completed": 0, "interrupted": 0, "failed": 0})
        bucket["n"] += 1
        if row.get("status") in RUN_STATUSES:
            bucket[row["status"]] += 1
    return {"measured": sum(b["n"] for b in buckets.values()), "unmeasured": unmeasured,
            "by_mode": [{"mode": m, "n": len(v["steps"]), "steps_median": med(v["steps"]), "steps_max": max(v["steps"]),
                         "files_median": med(v["files"]), "files_max": max(v["files"])} for m, v in sorted(by_mode.items())],
            "by_size": [dict(buckets[lab], bucket=lab) for _, _, lab in TASK_SIZE_BUCKETS if lab in buckets]}


def _harness_count(value):
    return type(value) is int and value >= 0   # bool 은 type 이 int 가 아니라 걸러진다


def harness_verdict(runs, issues):
    """Gate 하나의 판정 — 실행 HARNESS_MIN_RUNS 미만은 preliminary(판정 보류) · 이상에서 이슈 0 = neutral-candidate · 이슈 있음 = load-bearing."""
    if runs < HARNESS_MIN_RUNS:
        return "preliminary"
    return "neutral-candidate" if issues == 0 else "load-bearing"


HARNESS_REVIEW_SKILLS = ("fz-review", "fz-peer-review")   # run_metrics.py REVIEW_SKILLS 와 같은 값
# Gate 칸을 채울 기계 출처 — None 이면 출처 보류(산출물에 Gate 별 수를 기계가 읽을 표가 없어 Lead 가 손으로 넘긴다)
HARNESS_GATE_SOURCE = {"fz-review": "작업 폴더 review/self-review.md 의 Harness Metrics 표(run_metrics.py end 가 읽는다)",
                       "fz-peer-review": None}
HARNESS_REVIEW_SIGNAL = "게이트 기록 덮임"   # guides/harness-engineering.md §11 신호 표의 행 — 그 행의 재검토 칸이 보류 Gate 의 재검토일이다


def harness_review_date(plugin_root):
    """하네스 가이드 신호 표에서 '게이트 기록 덮임' 행의 재검토 날짜(YYYY-MM-DD) — 행 · 날짜가 없으면 None."""
    try:
        text = open(os.path.join(plugin_root, "guides", "harness-engineering.md"), encoding="utf-8").read()
    except (OSError, UnicodeDecodeError):
        return None
    for line in text.splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")] if line.lstrip().startswith("|") else []
        if cells and cells[0] == HARNESS_REVIEW_SIGNAL:
            return cells[-1] if safe_day(cells[-1]) else None   # 달력에 없는 날은 날짜 없음(F-843 과 같은 규칙)
    return None


def summarize_harness(rows, review_date=None):
    """run_metrics.py 행의 gate_issues · findings → experiment-log.md §5.4 계약의 판정(손 기록을 대신한다).

    ⛔ Gate 의 실행 수는 그 Gate 를 적은 행 수다 — 적지 않은 행은 이슈 0 이 아니라 미기록이다. Gate 는 (스킬, 이름)으로 가른다.
    값이 null 인 Gate(`GATE=-`)는 미실행이다 — 기록이지만 실행으로 세지 않는다. 리뷰 계열 행의 Gate 칸 기록 덮임과, 판정 보류 Gate 의
    재검토일(review_date — 하네스 가이드 신호 표 · 없으면 None)을 함께 낸다.
    findings 합도 findings 를 적은 행만 더한다 — 그런 행이 없으면 합은 0 이 아니라 None 이다.
    형식이 깨진 칸(정수 아님 · 음수 · total 이 세 값의 합과 다름)은 malformed 로 세고 판정에 넣지 않는다.
    """
    import run_metrics   # 갈라진 게이트 이름을 모으는 한 곳(canonical_gates) — 맨 위에서 부르면 A/B 계측기 지문 밖 파일이 함께 적재된다
    gates = {}
    sums = dict.fromkeys(HARNESS_FINDINGS, 0)
    finding_runs = malformed = 0
    review_rows = review_with = 0
    for row in rows:
        issues = row.get("gate_issues")
        review_rows += 1 if row.get("skill") in HARNESS_REVIEW_SKILLS else 0
        if issues is not None:
            if (isinstance(issues, dict) and issues
                    and all(isinstance(gate, str) and gate and (n is None or _harness_count(n)) for gate, n in issues.items())):
                review_with += 1 if row.get("skill") in HARNESS_REVIEW_SKILLS else 0
                for gate, n in run_metrics.canonical_gates(str(row.get("skill")), issues).items():
                    slot = gates.setdefault((str(row.get("skill")), gate), [0, 0, 0])
                    if n is None:
                        slot[2] += 1
                        continue
                    slot[0] += 1
                    slot[1] += n
            else:
                malformed += 1
        found = row.get("findings")
        if found is not None:
            if (isinstance(found, dict) and all(_harness_count(found.get(key)) for key in HARNESS_FINDINGS)
                    and found["total_findings"] == sum(found[key] for key in HARNESS_FINDINGS[:3])):
                finding_runs += 1
                for key in HARNESS_FINDINGS:
                    sums[key] += found[key]
            else:
                malformed += 1
    by_gate = [{"skill": skill, "gate": gate, "runs": runs, "issues": issues, "verdict": harness_verdict(runs, issues), "unrun": unrun,
                "review_date": review_date if harness_verdict(runs, issues) == "preliminary" else None}
               for (skill, gate), (runs, issues, unrun) in sorted(gates.items())]
    findings = {"runs": finding_runs}
    findings.update((key, sums[key] if finding_runs else None) for key in HARNESS_FINDINGS)
    return {"min_runs": HARNESS_MIN_RUNS, "gates": by_gate, "findings": findings, "malformed": malformed,
            "coverage": {"review_rows": review_rows, "with_gates": review_with}, "review_date": review_date,
            "sources": dict(HARNESS_GATE_SOURCE)}


def render_harness_section(harness):
    """§8 줄 목록 — harness 는 summarize_harness 결과."""
    lines = ["## 8. Gate 기여도 (Harness Metrics)", ""]
    lines.append("> `run_metrics.py end --gate-issues` 로 남긴 Gate별 이슈 수다(기간은 §7 과 같다). Gate 를 적은 행만 그 Gate 의 "
                 "실행으로 센다 — 적지 않은 행은 이슈 0 이 아니라 미기록이다. 실행 %d 미만은 preliminary(판정 보류), 그 이상에서 "
                 "이슈 0 은 neutral-candidate · 이슈가 있으면 load-bearing 이다(experiment-log.md §5.4)." % harness["min_runs"])
    lines.append("")
    cov = harness.get("coverage") or {"review_rows": 0, "with_gates": 0}
    lines.append("리뷰 계열(%s) Gate 칸 기록 덮임: %d / %d 행%s — 칸 없는 행은 미기록이다(이슈 0 이 아니다)." % (
        " · ".join(HARNESS_REVIEW_SKILLS), cov["with_gates"], cov["review_rows"],
        " (%d%%)" % round(100.0 * cov["with_gates"] / cov["review_rows"]) if cov["review_rows"] else ""))
    for skill, src in sorted((harness.get("sources") or {}).items()):
        lines.append("- Gate 칸 출처 %s: %s" % (skill, src or "출처 보류 — 산출물에 Gate 별 수를 기계가 읽을 표가 없어 Lead 가 `--gate-issues` 로 손으로 넘긴다"))
    lines.append("")
    lines.append("| 스킬 | Gate | 실행 | 이슈 합 | 판정 | 미실행 | 재검토일 |")
    lines.append("|---|---|---|---|---|---|---|")
    for row in harness["gates"]:
        due = (row.get("review_date") or "날짜 없음") if row["verdict"] == "preliminary" else "-"
        lines.append("| %s | %s | %d | %d | %s | %d | %s |" % (row["skill"], row["gate"].replace("|", "\\|"), row["runs"], row["issues"],
                                                             row["verdict"], row.get("unrun", 0), due))
    if not harness["gates"]:
        lines.append("| - | - | 0 | n/a | 기록 없음 | 0 | - |")
    lines.append("")
    found = harness["findings"]
    if found["runs"]:
        lines.append("교차 검증 발견(`--findings` 를 적은 실행 %d): gpt_unique %d · claude_unique %d · convergent %d · total %d" % (
            found["runs"], found["gpt_unique_findings"], found["claude_unique_findings"], found["convergent_findings"],
            found["total_findings"]))
    else:
        lines.append("교차 검증 발견: 기록 없음(`--findings` 를 적은 실행 0 — 발견 0 과 다르다)")
    lines.append("")
    if harness["malformed"]:
        lines.append("형식이 깨진 Harness 칸 %d — 위 표와 합에 넣지 않았다(미측정)." % harness["malformed"])
        lines.append("")
    return lines


def render_runs_section(runs):
    """§7 줄 목록 — runs 는 summarize_runs 결과."""
    lines = ["## 7. 실행 기록", ""]
    lines.append("> `run_metrics.py` 가 남긴 스킬 실행 시도 1회 = 1행이다(기간은 started_at 기준). wall 은 완료 행의 "
                 "started_at ~ ended_at 차분이고, 중단 행은 끝 시각을 몰라 wall 에 넣지 않는다.")
    lines.append("")
    lines.append("| 스킬 | 모드 | 실행 | 완료 | 중단 | 실패 | wall 중앙값 |")
    lines.append("|---|---|---|---|---|---|---|")
    for row in runs["by_skill_mode"]:
        lines.append("| %s | %s | %d | %d | %d | %d | %s |" % (
            row["skill"], row["mode"], row["n"], row["completed"], row["interrupted"], row["failed"],
            (fmt(row["wall_median_min"]) + "분") if row["wall_median_min"] is not None else "n/a"))
    if not runs["by_skill_mode"]:
        lines.append("| - | - | 0 | 0 | 0 | 0 | n/a |")
    lines.append("")
    if runs["open"]:
        lines.append("열린 채 남은 시도 %d(그중 %d시간 넘은 것 %d) — start 뒤 end 가 불리지 않은 시도다(지금 상태 · 기간 무관). "
                     "위 표의 완료 · 중단 · 실패 어디에도 들어 있지 않다." % (runs["open"], int(RUN_OPEN_STALE_HOURS), runs["open_stale"]))
        lines.append("")
    if runs["unreadable"]:
        lines.append("읽지 못한 행 %d — 깨진 줄 · 모르는 schema · 필수 키 없는 행은 위 표에 없다(미측정)." % runs["unreadable"])
        lines.append("")
    size = runs.get("task_size") or {"measured": 0, "unmeasured": 0, "by_mode": [], "by_size": []}
    lines += ["### 7b. 일의 크기", "",
              "> `plan_steps` · `plan_files` 는 계획이 승인한 크기다(Step 수 · 겹치지 않는 쓰기 파일 수). 구현 · 리뷰는 시작 때, 계획은 끝낼 때 "
              "작업 폴더의 `plan/steps.json` 을 읽는다. 계획이 읽은 파일 수와 실제로 바뀐 파일 수는 재지 않는다.", "",
              "| 모드 | 실행 | Step 중앙값 | Step 최대 | 파일 중앙값 | 파일 최대 |", "|---|---|---|---|---|---|"]
    for row in size["by_mode"]:
        lines.append("| %s | %d | %s | %d | %s | %d |" % (row["mode"], row["n"], fmt(row["steps_median"]), row["steps_max"],
                                                       fmt(row["files_median"]), row["files_max"]))
    if not size["by_mode"]:
        lines.append("| - | 0 | n/a | n/a | n/a | n/a |")
    lines += ["", "| 크기 구간 | 실행 | 완료 | 중단 | 실패 | 완료 비율 |", "|---|---|---|---|---|---|"]
    for row in size["by_size"]:
        lines.append("| %s | %d | %d | %d | %d | %s |" % (row["bucket"], row["n"], row["completed"], row["interrupted"], row["failed"],
                                                       "%d%%" % round(100.0 * row["completed"] / row["n"])))
    if not size["by_size"]:
        lines.append("| - | 0 | 0 | 0 | 0 | n/a |")
    lines += ["", "크기 칸이 없는 행(미측정) %d — 작업 폴더 · 계획 단계 파일이 없거나 크기를 재지 않는 스킬 · 자동으로 닫힌 행이다. 0 Step 으로 세지 않는다."
              % size["unmeasured"], ""]
    return lines


# ── 4c. 명명 산출물 생산률 (F-598) ─────────────────────────────────────────────
# 산문 지시의 실행률 — SKILL.md 가 `{WORK_DIR}/…` 로 이름 붙인 파일이 그 스킬 실행 폴더(실행 기록 work_dir)에 실제로 있는가.
# ⛔ 경로는 원문에서 정적으로 뽑는다 — 스킬마다 산출물 목록 절이 따로 없어 읽기 · 쓰기를 가르지 않는다(표 머리에 적는다).
# ⛔ 0% 를 그대로 실패로 치지 않는다(F-598 주의 — 0 은 측정 실패일 수 있다): 같은 스킬의 다른 명명 파일이 같은 폴더들에 있어야
#    (대조 — `fz_wf_metrics.py --mcp-audit` 의 Read 대조와 같은 관용) 0% 가 실패다. 대조도 0 이면 미판정이다.
# 판정 경계: 엔트리 "0% 가 두 판 넘게 이어지면 실패" — 리포터는 지난 판을 기억하지 않으므로 판 = 측정 폴더 하나로 읽는다(두 판 넘게 = 3 이상).
ARTIFACT_FAIL_MIN_FOLDERS = 3
RE_NAMED_ARTIFACT = re.compile(r"\{WORK_DIR\}/((?:\$?\{[^{}\s]*\}|[A-Za-z0-9_.*/-])+)")   # `${WORK_DIR}/` 도 맞는다 · `{a|b}` 는 중괄호 한 덩어리
ARTIFACT_VERDICT_TEXT = {"ok": "-", "FAIL": "**FAIL**", "no-control": "0% — 대조 없음(미판정)",
                         "preliminary": "0%% — 폴더 %d 미만(판정 보류)" % ARTIFACT_FAIL_MIN_FOLDERS, "unmeasured": "미측정"}


def _artifact_glob(raw):
    """원문 경로 → work_dir 기준 glob. `{…}` · `${…}` · 홀로 선 대문자(`step-N.md`)는 `*` 다.
    파일이 아닌 것(마지막 조각에 확장자 없음 = 폴더)과 이름 전체가 와일드카드인 것(`*.md` — 아무 파일에나 맞아 거짓 100%)은 None."""
    path = re.sub(r"\$?\{[^{}]*\}", "*", raw.rstrip("."))
    path = re.sub(r"\*+", "*", re.sub(r"(?<![A-Za-z0-9])[A-Z](?![A-Za-z0-9])", "*", path))
    stem, dot, ext = path.rsplit("/", 1)[-1].rpartition(".")
    if not dot or not re.fullmatch(r"[A-Za-z0-9]+", ext) or not re.search(r"[A-Za-z0-9]", stem):
        return None
    return path


def named_artifacts(plugin_root):
    """{스킬: [glob]} — `<plugin_root>/skills/<스킬>/SKILL.md` 가 `{WORK_DIR}/…` 로 이름 붙인 파일 경로(중복 없이)."""
    out = {}
    for spec in sorted(glob.glob(os.path.join(plugin_root, "skills", "*", "SKILL.md"))):
        try:
            with open(spec, encoding="utf-8") as handle:
                text = handle.read()
        except OSError:
            continue
        paths = {_artifact_glob(raw) for raw in RE_NAMED_ARTIFACT.findall(text)} - {None}
        if paths:
            out[os.path.basename(os.path.dirname(spec))] = sorted(paths)
    return out


def collect_artifact_rates(rows, plugin_root):
    """실행 기록 행 → 스킬 · 명명 경로별 생산률. 분모 = (스킬, work_dir) 폴더 중 그 스킬의 completed 행이 있고 지금 남아 있는 것.

    ⛔ 재지 못한 것은 0% 가 아니라 미측정이다 — work_dir 없는 행 · 사라진 폴더 · 완료 행 없는 폴더는 분모에서 빼고 센다.
       사양(SKILL.md)이 있는데 기간 안 실행 기록이 없는 스킬은 `unmeasured_skills` 다.
    """
    specs = named_artifacts(plugin_root)
    folders = collections.defaultdict(dict)                  # 스킬 → {realpath: 완료 행 있음}
    no_work_dir = collections.Counter()
    for row in rows:
        skill = str(row.get("skill"))
        if skill not in specs:
            continue
        work_dir = row.get("work_dir")
        if not isinstance(work_dir, str) or not work_dir:
            no_work_dir[skill] += 1
            continue
        key = os.path.realpath(os.path.expanduser(work_dir))
        folders[skill][key] = folders[skill].get(key, False) or row.get("status") == "completed"
    skills, fails = [], []
    for skill in sorted(set(folders) | set(no_work_dir)):
        seen = folders[skill]
        gone = sorted(wd for wd in seen if not os.path.isdir(wd))
        measured = sorted(wd for wd, done in seen.items() if done and wd not in gone)
        produced = {path: sum(1 for wd in measured if glob.glob(os.path.join(glob.escape(wd), path)))
                    for path in specs[skill]}
        control = max(produced, key=lambda p: (produced[p], p)) if measured and max(produced.values()) else None
        paths = []
        for path in specs[skill]:
            got = produced[path]
            if not measured:
                verdict = "unmeasured"
            elif got:
                verdict = "ok"
            elif control is None:
                verdict = "no-control"
            elif len(measured) < ARTIFACT_FAIL_MIN_FOLDERS:
                verdict = "preliminary"
            else:
                verdict = "FAIL"
                fails.append((skill, path))
            paths.append({"path": path, "produced": got if measured else None,
                          "rate": round(100.0 * got / len(measured), 1) if measured else None, "verdict": verdict})
        paths.sort(key=lambda p: (p["rate"] is None, p["rate"] or 0.0, p["path"]))
        skills.append({"skill": skill, "folders": len(measured), "no_work_dir": no_work_dir[skill], "gone": len(gone),
                       "not_completed": sum(1 for wd, done in seen.items() if not done and wd not in gone),
                       "control": control, "paths": paths})
    ran = {s["skill"] for s in skills}
    return {"specs": len(specs), "skills": skills, "fails": fails, "min_folders": ARTIFACT_FAIL_MIN_FOLDERS,
            "unmeasured_skills": sorted(s for s in specs if s not in ran)}


def artifact_rate_verdict(rates):
    """(exit, 줄) — 1 FAIL 있음 · 2 잰 폴더 0(미측정 — 통과 아님) · 0 그 밖."""
    if rates["fails"]:
        return 1, "ARTIFACT_RATE_FAIL %d — %s" % (len(rates["fails"]), " · ".join("%s:%s" % f for f in rates["fails"]))
    if not any(s["folders"] for s in rates["skills"]):
        return 2, "ARTIFACT_RATE_UNRUN — 잰 실행 폴더가 0 이다(사양 %d · 실행 기록 · work_dir 를 먼저 의심하라 — ⛔ 통과 아님)" % rates["specs"]
    return 0, "ARTIFACT_RATE_OK — 실행 폴더 %d 에서 FAIL 0" % sum(s["folders"] for s in rates["skills"])


def render_artifact_section(rates):
    """§9 줄 목록 — rates 는 collect_artifact_rates 결과."""
    lines = ["## 9. 명명 산출물 생산률 (F-598)", ""]
    lines.append("> 실행 기록(기간은 §7 과 같다)의 work_dir 에 스킬 SKILL.md 가 `{WORK_DIR}/…` 로 이름 붙인 파일이 있는 폴더 비율이다. "
                 "분모 = (스킬, work_dir) 폴더 중 그 스킬의 완료 행이 있고 지금 남아 있는 것. 경로는 원문에서 읽기 · 쓰기를 가르지 않고 "
                 "뽑았다(`{…}` · 홀로 선 대문자 = 와일드카드 · 폴더와 이름 전체가 와일드카드인 것은 뺀다). 지금의 SKILL.md 로 지난 실행을 재므로 "
                 "최근에 더한 경로는 낮게 나온다. 0%% 는 같은 스킬의 다른 명명 파일이 같은 폴더들에 있고(대조) 폴더가 %d 이상일 때만 "
                 "FAIL 이다 — 대조가 없으면 미판정이다." % rates["min_folders"])
    lines.append("> 도구 호출률은 여기서 재지 않는다 — `scripts/fz_wf_metrics.py --mcp-audit` 가 워크플로 실행마다 Serena 심볼 읽기 도구 "
                 "호출을 대조(Read)와 함께 판정하고, 그 exit 1(`MCP_WIRING_SUSPECT` 등)이 배선 의심이다.")
    lines.append("")
    lines.append("| 스킬 | 명명 경로 | 있음 | 측정 폴더 | 생산률 | 판정 |")
    lines.append("|---|---|---|---|---|---|")
    for skill in rates["skills"]:
        for row in skill["paths"]:
            lines.append("| %s | `%s`%s | %s | %d | %s | %s |" % (
                skill["skill"], row["path"], " (대조)" if row["path"] == skill["control"] else "",
                "n/a" if row["produced"] is None else row["produced"], skill["folders"],
                "n/a" if row["rate"] is None else fmt(row["rate"]) + "%", ARTIFACT_VERDICT_TEXT[row["verdict"]]))
    if not rates["skills"]:
        lines.append("| - | - | n/a | 0 | n/a | 미측정 |")
    lines.append("")
    for skill in rates["skills"]:
        if skill["no_work_dir"] or skill["gone"] or skill["not_completed"]:
            lines.append("- %s 분모 밖(미측정): work_dir 없는 행 %d · 사라진 폴더 %d · 완료 행 없는 폴더 %d" % (
                skill["skill"], skill["no_work_dir"], skill["gone"], skill["not_completed"]))
    if not rates["specs"]:
        lines.append("- 사양 없음 — `skills/*/SKILL.md` 에서 `{WORK_DIR}/…` 경로를 하나도 못 찾았다(미측정)")
    if rates["unmeasured_skills"]:
        lines.append("- 기간 안 실행 기록 없음(미측정 — 0%% 가 아니다): %s" % " · ".join(rates["unmeasured_skills"]))
    lines.append("")
    lines.append(artifact_rate_verdict(rates)[1])
    lines.append("")
    return lines


# ── 5. 렌더링 ───────────────────────────────────────────────────────────────
# ── 4d. 선언 도구 호출률 · 심볼 도구 점검 기록 (F-598 도구 축) ────────────────────────────
TOOL_RATE_MIN_WORKERS = 3
RE_PLUGIN_MCP = re.compile(r"^mcp__plugin_[^_]+_([^_]+)__")   # 설치 방식만 다른 두 이름(mcp__x__ · mcp__plugin_y_x__)을 하나로 센다


def _tool_key(name):
    return RE_PLUGIN_MCP.sub(r"mcp__\1__", name)


def declared_tools(plugin_root):
    """agents/*.md 머리말 `tools:` → {fz:<이름>: {정규화한 도구}}."""
    out = {}
    for f in sorted(glob.glob(os.path.join(plugin_root, "agents", "*.md"))):
        try:
            with open(f, encoding="utf-8") as fh:
                text = fh.read()
        except OSError:
            continue
        t = (fz_readers.frontmatter(text) or {}).get("tools")
        if t:
            out["fz:" + os.path.basename(f)[:-3]] = {_tool_key(x.strip()) for x in t.split(",") if x.strip()}
    return out


def collect_tool_rates(projects_root, plugin_root, since, until):
    """워크플로 워커 기록(meta 의 agentType)마다 선언 도구 중 한 번이라도 부른 것 — {종류: {workers, called{도구: 워커 수}}}.
    기간은 기록 파일 수정 시각으로 자른다. 선언 밖 도구는 세지 않는다. 판정하지 않는다(INFO — 안 쓴 선언 도구가 곧 결함은 아니다)."""
    declared, per = declared_tools(plugin_root), {}
    lo, hi = since.timestamp(), until.timestamp()
    for meta in glob.glob(os.path.join(projects_root, "*", "*", "subagents", "workflows", "wf_*", "agent-*.meta.json")):
        tr = meta[: -len(".meta.json")] + ".jsonl"
        try:
            with open(meta, encoding="utf-8") as fh:
                kind = json.load(fh).get("agentType")
            if kind not in declared or not lo <= os.path.getmtime(tr) < hi:
                continue
            names = set()
            with open(tr, encoding="utf-8", errors="replace") as fh:
                for line in fh:
                    if '"tool_use"' not in line:
                        continue
                    try:
                        content = ((json.loads(line).get("message") or {}).get("content")) or []
                    except ValueError:
                        continue
                    names.update(_tool_key(b.get("name", "")) for b in content if isinstance(b, dict) and b.get("type") == "tool_use")
        except (OSError, ValueError, AttributeError):
            continue
        rec = per.setdefault(kind, {"workers": 0, "called": {}})
        rec["workers"] += 1
        for n in names & declared[kind]:
            rec["called"][n] = rec["called"].get(n, 0) + 1
    unused = sorted((k, t, r["workers"]) for k, r in per.items() if r["workers"] >= TOOL_RATE_MIN_WORKERS
                    for t in declared[k] if not r["called"].get(t))
    return {"per": per, "unused": unused, "declared_kinds": len(declared)}


def sweep_summary(runs_root, since, until):
    """Stop 훅 심볼 도구 점검 기록(`mcp-sweep.jsonl`)의 기간 합 — 기록이 없으면 None(0 으로 쓰지 않는다)."""
    path = os.path.join(runs_root, "mcp-sweep.jsonl")
    try:
        with open(path, encoding="utf-8") as fh:
            lines = fh.read().splitlines()
    except OSError:
        return None
    tot, n = {}, 0
    for ln in lines:
        try:
            rec = json.loads(ln)
            at = datetime.datetime.strptime(rec["at"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=datetime.timezone.utc)
        except (ValueError, KeyError, TypeError):
            continue
        if since <= at < until:
            n += 1
            for k, v in (rec.get("summary") or {}).items():
                tot[k] = tot.get(k, 0) + (v if isinstance(v, int) else 0)
    return {"records": n, **tot}


def render_tool_lines(tools, sweep):
    lines = ["", "## 9b. 선언 도구 호출률 · 심볼 도구 점검 (F-598 · INFO — 막지 않는다)", ""]
    for k in sorted(tools["per"]):
        r = tools["per"][k]
        lines.append("- %s 워커 %d — %s" % (k, r["workers"], " · ".join("%s %d" % (t.split("__")[-1], c) for t, c in sorted(r["called"].items())) or "선언 도구 호출 0"))
    lines.append("TOOL_RATE 워커 종류 %d/%d · 워커 %d 이상인데 한 번도 안 부른 선언 도구 %d%s" % (
        len(tools["per"]), tools["declared_kinds"], TOOL_RATE_MIN_WORKERS, len(tools["unused"]),
        (" — " + " · ".join("%s:%s" % (k, t.split("__")[-1]) for k, t, _ in tools["unused"][:6])) if tools["unused"] else ""))
    if sweep is None:
        lines.append("MCP_SWEEP 기록 없음 — Stop 훅 훑기 기록(mcp-sweep.jsonl)을 읽지 못했다(⛔ 0 이 아니다)")
    else:
        lines.append("MCP_SWEEP 기록 %d · 의심 %d · 미판정 %d · 사용 %d%s" % (
            sweep["records"], sweep.get("suspect", 0), sweep.get("undecided", 0), sweep.get("used", 0),
            " — 의심은 `fz_wf_metrics.py --mcp-audit` 낱말 표(modules/symbol-tools-audit.md)로 본다" if sweep.get("suspect") else ""))
    return lines


def build_payload(args, agg, wf_rows, unknown, findings, static_rows, static_err, last_snapshot, runs, harness):
    models = []
    for key in sorted(agg.by_model, key=lambda k: -agg.by_model[k]["out"]):
        counter = agg.by_model[key]
        lat_sorted = sorted(agg.lat[key])
        ctx_sorted = sorted(agg.ctx[key])
        costs = sorted(agg.cost_per_call[key])
        models.append(
            {
                "model": key[0],
                "side": key[1],
                "msgs": counter["msgs"],
                "input": counter["in"],
                "cache_write": counter["cache_w"],
                "cache_write_5m": counter["cache_w_5m"],
                "cache_write_1h": counter["cache_w_1h"],
                "cache_write_assumed_1h": counter["cache_w_assumed_1h"],
                "cache_write_warn": counter["cache_w_warn"],
                "cache_read": counter["cache_r"],
                "output": counter["out"],
                "thinking": counter["think"],
                "thinking_pct": round(100.0 * counter["think"] / counter["out"], 1) if counter["out"] else None,
                "cost_total_usd": round(counter["cost_micro"] / 1e6, 2) if counter["cost_micro"] else None,
                "cost_median_usd": round(med(costs), 4) if costs else None,
                "latency_median_s": round(med(lat_sorted), 1) if lat_sorted else None,
                "latency_p90_s": round(pct(lat_sorted, 0.9), 1) if lat_sorted else None,
                "latency_n": len(lat_sorted),
                "ctx_median": int(med(ctx_sorted)) if ctx_sorted else None,
                "ctx_p90": int(pct(ctx_sorted, 0.9)) if ctx_sorted else None,
                "unpriced": price_for(key[0]) is None,
            }
        )

    skills = []
    routes = skill_routes(os.path.expanduser(getattr(args, "plugin_root", None) or DEFAULT_PLUGIN_ROOT))   # 보고 대상 플러그인(정적 부하 · 원장과 같은 루트)
    skill_names, scope = skill_scope(agg.by_skill, getattr(args, "all_skills", False))
    for name in sorted(skill_names, key=lambda s: -agg.by_skill[s]["msgs"]):
        counter = agg.by_skill[name]
        lat_sorted = sorted(agg.skill_lat[name])
        skills.append(
            {
                "skill": name,
                "msgs": counter["msgs"],
                "output": counter["out"],
                "thinking_pct": round(100.0 * counter["think"] / counter["out"], 1) if counter["out"] else None,
                "cache_read": counter["cache_r"],
                "cache_write": counter["cache_w"],
                "latency_median_s": round(med(lat_sorted), 1) if lat_sorted else None,
                "latency_p90_s": round(pct(lat_sorted, 0.9), 1) if lat_sorted else None,
                "worker_pct": round(100.0 * counter["worker_msgs"] / counter["msgs"], 1) if counter["msgs"] else None,
                "effort": dict(agg.skill_effort[name]),
                "route": routes.get(name.split(":")[-1]),
            }
        )
    seen = {n.split(":")[-1] for n in skill_names}
    for name in sorted(r for r in routes if r not in seen and fz_owned_skill(r)):   # 사용 0 인 fz 스킬도 행으로 둔다(경로와 함께)
        skills.append({"skill": name, "msgs": 0, "output": 0, "thinking_pct": None, "cache_read": 0, "cache_write": 0,
                       "latency_median_s": None, "latency_p90_s": None, "worker_pct": None, "effort": {}, "route": routes[name]})

    workflows = []
    names = set(wf_rows) | set(agg.wf_calls)
    for name in sorted(names, key=lambda n: (-agg.wf_calls.get(n, 0), -wf_rows.get(n, {}).get("runs", 0), n)):
        row = wf_rows.get(name, {})
        walls = sorted(row.get("walls", []))
        workflows.append(
            {
                "workflow": name,
                "calls_transcript": agg.wf_calls.get(name, 0),
                "journal_runs": row.get("runs", 0),
                "wall_median_min": round(med(walls) / 60.0, 1) if walls else None,
                "wall_n": len(walls),
                "results": row.get("results", 0),
                "stages": dict(row.get("stages", {})),
                "stage_verdicts": {k: dict(v) for k, v in sorted(row.get("stage_verdicts", {}).items())},
                "stage_judgments": {k: dict(v) for k, v in sorted(row.get("stage_judgments", {}).items())},
                "issues": row.get("issues", 0),
                "overturn": row.get("overturn", 0),
                "uphold": row.get("uphold", 0),
                "adjust": row.get("adjust", 0),
                "adjustments": row.get("adjustments", 0),
                "additions": row.get("additions", 0),
            }
        )

    static = []
    for skill in sorted(static_rows):
        entry = dict(static_rows[skill])
        entry["skill"] = skill
        entry["delta_pct"] = None
        if last_snapshot:
            previous = last_snapshot.get("floor_" + skill)
            if previous and previous.isdigit() and int(previous) > 0:
                entry["delta_pct"] = round(100.0 * (entry["floor"] - int(previous)) / int(previous), 1)
        static.append(entry)

    return {
        "window": {"since": args.since, "until": args.until, "until_exclusive": args.until_exclusive},
        "denominators": {
            "transcript_files": agg.n_files,
            "transcript_files_with_messages": agg.n_files_with_msgs,
            "assistant_messages": agg.n_msgs,
            "journal_runs": sum(r.get("runs", 0) for r in wf_rows.values()),
            "journal_results": sum(r.get("results", 0) for r in wf_rows.values()),
            "findings": findings["n"],
        },
        "models": models,
        "unpriced_models": dict(agg.unpriced),
        "advisor": advisor_summary(agg),
        "skills": skills,
        "skill_scope": scope,
        "workflows": workflows,
        "effort_all": dict(agg.effort_all),
        "findings": {
            "n": findings["n"],
            "total_files": findings["total_files"],
            "skipped_no_frontmatter": findings["skipped_no_frontmatter"],
            "unreadable": findings["unreadable"],
            "by_month": dict(findings["by_month"]),
            "detector": dict(findings["detector"]),
            "stage": dict(findings["stage"]),
            "status": dict(findings["status"]),
            "gap_type": dict(findings["gap_type"]),
            "harness_verdict": dict(findings["verdict"]),
            "harness_verdict_estimated": findings["verdict_estimated"],
            "axis": dict(findings["axis"]),
            "entry_class": dict(findings["entry_class"]),
            "cost": findings["cost"],
            "backlog": {k: (dict(v) if isinstance(v, collections.Counter) else v) for k, v in findings["backlog"].items()},
            "outflow": {k: (dict(v) if isinstance(v, collections.Counter) else v) for k, v in findings["outflow"].items()},
            "track_d": findings["track_d"],
            "enumeration_error": findings["enumeration_error"],
        },
        "static_load": static,
        "static_load_error": static_err,
        "unknown_result_shapes": [
            {"keys": list(keys), "n": count} for keys, count in sorted(unknown.items(), key=lambda kv: -kv[1])
        ],
        "snapshot_baseline": last_snapshot.get("date") if last_snapshot else None,
        "runs": runs,
        "harness": harness,
    }


def render_markdown(payload):
    lines = []
    win = payload["window"]
    lines.append("# fz 하네스 계측 리포트 — %s ~ %s" % (win["since"], win["until"]))
    lines.append("")
    lines.append(
        "집계 대상: 트랜스크립트 %d파일(메시지 있는 파일 %d) · assistant 메시지 %d건 · "
        "워크플로 journal %d실행 · findings %d/%d건 (frontmatter 없음 %d · 읽기 실패 %d)."
        % (
            payload["denominators"]["transcript_files"],
            payload["denominators"]["transcript_files_with_messages"],
            payload["denominators"]["assistant_messages"],
            payload["denominators"]["journal_runs"],
            payload["denominators"]["findings"],
            payload["findings"]["total_files"],
            payload["findings"]["skipped_no_frontmatter"],
            len(payload["findings"]["unreadable"]),
        )
    )
    lines.append(
        "기간 경계는 `%s 00:00Z` 이상 `%s 00:00Z` 미만(UTC)이다 — `--until` 은 그날을 포함한다."
        % (win["since"], win["until_exclusive"])
    )
    lines.append("")

    lines.append("## 1. 모델·역할별 비용과 지연")
    lines.append("")
    lines.append("| 모델·역할 | 호출 | 호출당 비용 중앙값 | 총비용 | 지연 중앙값 | 지연 p90 | 컨텍스트 중앙값 | thinking |")
    lines.append("|---|---|---|---|---|---|---|---|")
    for row in payload["models"]:
        lines.append(
            "| %s %s | %s | %s | %s | %s | %s | %s | %s |"
            % (
                row["model"],
                row["side"],
                "{:,}".format(row["msgs"]),
                ("$" + fmt(row["cost_median_usd"], 3)) if row["cost_median_usd"] is not None else "n/a",
                ("$" + "{:,.0f}".format(row["cost_total_usd"])) if row["cost_total_usd"] is not None else "n/a",
                (fmt(row["latency_median_s"]) + "s") if row["latency_median_s"] is not None else "n/a",
                (fmt(row["latency_p90_s"]) + "s") if row["latency_p90_s"] is not None else "n/a",
                ("{:,}K".format(row["ctx_median"] // 1000)) if row["ctx_median"] is not None else "n/a",
                (fmt(row["thinking_pct"], 0) + "%") if row["thinking_pct"] is not None else "n/a",
            )
        )
    lines.append("")
    if payload.get("unpriced_models"):
        lines.append("⚠️ 단가 미등록 모델: " + " · ".join(
            "%s×%s" % (m, "{:,}".format(n)) for m, n in sorted(payload["unpriced_models"].items())
        ) + " — 비용 표에서 빠졌다(n/a). `PRICES` 에 행을 추가하라.")
        lines.append("")
    lines.append(
        "> 비용은 공식 단가 × usage **계산치이며 실청구가 아니다**. 캐시 쓰기는 5m·1h 분해로 계산하고, "
        "분해가 없거나 모자란 몫만 1h 단가로 본다(assumed_1h %s tok · 분해 불일치 경고 %s건). "
        "지연은 직전 user 엔트리와의 timestamp 차분(30분 초과 절단)이라 도구 실행 시간을 포함하지 않는다." % (
            "{:,}".format(sum(r.get("cache_write_assumed_1h") or 0 for r in payload["models"])),
            "{:,}".format(sum(r.get("cache_write_warn") or 0 for r in payload["models"])))
    )
    lines.append("")
    adv = payload.get("advisor") or {}
    if adv.get("calls") or adv.get("usage_observed"):
        lines.append("### advisor (최상위 usage 밖 — 메인 비용에 들어 있지 않다)")
        lines.append("")
        lines.append("호출 %s · 완료 결과 %s · usage 관측 %s · **usage 미측정 %s**" % (
            adv["calls"], adv["results"], adv["usage_observed"], adv["usage_missing"]))
        lines.append("")
        lines.append("| advisor 모델 | 관측 호출 | 입력 tok | 캐시읽기 tok | 출력 tok | 비용 |")
        lines.append("|---|---|---|---|---|---|")
        for m, r in adv["by_model"].items():
            cost = ("$%.2f" % (r["cost_micro"] / 1e6)) if r.get("cost_micro") else "n/a"
            lines.append("| %s | %s | %s | %s | %s | %s |" % (
                m, r.get("calls", 0), "{:,}".format(r.get("input", 0)), "{:,}".format(r.get("cache_read", 0)),
                "{:,}".format(r.get("output", 0)), cost))
        lines.append("")

    lines.append("## 2. 스킬별 부하")
    lines.append("")
    sc = payload.get("skill_scope")
    if sc:
        # F-312 — 표가 무엇을 뺐는지 머리에 숫자로 둔다. 포함 + 제외 + 미귀속 = 전체 메시지
        lines.append("범위: %s — 포함 %d 스킬 · %s 메시지 / 제외(호스트 · 다른 플러그인) %d 스킬 · %s 메시지%s / 미귀속 `-` %s 메시지 — 합 %s = 전체 %s"
                     % ("fz 소유만(전체는 --all-skills)" if sc["filter"] == "fz" else "전체(--all-skills)",
                        sc["included_skills"], "{:,}".format(sc["included_msgs"]), sc["excluded_skills"], "{:,}".format(sc["excluded_msgs"]),
                        (" (예: %s)" % " · ".join(sc["excluded_top"])) if sc["excluded_top"] else "",
                        "{:,}".format(sc["unattributed_msgs"]) if sc["filter"] == "fz" else "0(표에 포함)",
                        "{:,}".format(sc["included_msgs"] + sc["excluded_msgs"] + sc["unattributed_msgs"]),
                        "{:,}".format(sc["total_msgs"])))
        lines.append("")
    lines.extend(skill_table_lines(payload["skills"]))
    lines.append("")

    lines.append("## 3. 워크플로별 실행과 스테이지 기여도")
    lines.append("")
    lines.append("| 워크플로 | 호출(트랜스크립트) | journal 실행 | wall-time 중앙값 [근사] | result | issues | overturn | uphold | adjust | additions |")
    lines.append("|---|---|---|---|---|---|---|---|---|---|")
    for row in payload["workflows"]:
        lines.append(
            "| %s | %d | %d | %s | %d | %d | %d | %d | %d | %d |"
            % (
                row["workflow"],
                row["calls_transcript"],
                row["journal_runs"],
                (fmt(row["wall_median_min"]) + "분 (n=%d)" % row["wall_n"]) if row["wall_median_min"] is not None else "n/a",
                row["results"],
                row["issues"],
                row["overturn"],
                row["uphold"],
                row["adjust"],
                row["additions"],
            )
        )
    lines.append("")
    lines.append(
        "> 호출 수는 트랜스크립트의 `Workflow` tool_use 이고, 나머지는 journal 이다. wall-time 은 "
        "`agent-*.jsonl` 기록 시각(첫 timestamp 최소 ~ 끝 timestamp 최대) 차라 근사다(재시도 run 은 앞 시도까지 넣는다). 스테이지 카운트는 **뒤집음 판정이 아니라 카운트**다 — "
        "`overturn`(refuted=true·refute·false_positive) 은 검증 스테이지가 낸 **판정 건수**이지 그 판정이 옳았다는 뜻이 아니다. overturn 이 0 에 수렴하는 스테이지가 제거 A/B 후보다(`guides/skill-testing.md §8.2`)."
    )
    lines.append("")
    lines.append("### 3b. 스테이지별 판정 (제거 후보 판정의 분모)")
    lines.append("")
    lines.append("| 워크플로 | 스테이지 | result | overturn | uphold | adjust |")
    lines.append("|---|---|---|---|---|---|")
    for row in payload["workflows"]:
        for stage, sv in sorted((row.get("stage_verdicts") or {}).items()):
            lines.append("| %s | %s | %d | %d | %d | %d |" % (
                row["workflow"], stage, row["stages"].get(stage, 0), sv["overturn"], sv["uphold"], sv["adjust"]))
    lines.append("")
    lines.append("### 3c. 교차·counter 판정 (additions 는 판정 밖)")
    lines.append("")
    lines.append("| 워크플로 | 스테이지 | agree·uphold | adjust | false_positive·refute | additions |")
    lines.append("|---|---|---|---|---|---|")
    for row in payload["workflows"]:
        for stage, sj in sorted((row.get("stage_judgments") or {}).items()):
            lines.append("| %s | %s | %d | %d | %d | %d |" % (
                row["workflow"], stage, sj.get("agree", sj.get("uphold", 0)), sj.get("adjust", 0),
                sj.get("false_positive", sj.get("refute", 0)), sj.get("additions", 0)))
    lines.append("")
    lines.append("> peer-review delta 교차는 verdict 문자열이 없어 agree 를 `reviewedIds` 중 adjustments · rejections 의 id 에 없는 것의 수로 낸다"
                 "(workflows/peer-review.js `expandCross` 와 같은 규칙). search 교차의 `confirmed` 는 agree 다. counter 의 additions 는 `missedFindings` 를 포함한다.")
    lines.append(">")
    lines.append("> `review1` 은 started 라벨이 없는 journal 의 Stage 1 렌즈와 같은 형태다(라벨이 있으면 `lens`). "
                 "라벨 있는 실행과 없는 실행이 섞인 기간이면 §3 · §3b · §3c 에서 두 행으로 갈린다.")
    lines.append("")

    lines.append("## 4. fz-findings")
    lines.append("")
    findings = payload["findings"]
    lines.append("월별 건수: " + (" · ".join("%s %d" % kv for kv in sorted(findings["by_month"].items())) or "0건"))
    lines.append("")
    lines.append("| 축 | 분포 |")
    lines.append("|---|---|")
    for label, key in (("detector", "detector"), ("stage", "stage"), ("status", "status"), ("gap_type", "gap_type"), ("harness_verdict", "harness_verdict"), ("axis", "axis")):
        dist = findings[key]
        lines.append("| %s | %s |" % (label, " · ".join("%s %d" % kv for kv in sorted(dist.items(), key=lambda kv: -kv[1])) or "-"))
    lines.append("")
    if findings.get("enumeration_error"):   # 레지스트리를 못 읽었으면 0 분 · 0 건이 아니라 미측정이다
        lines.append("class 분포 · cost: 미측정 — entries 열거 실패(%s)" % findings["enumeration_error"])
    else:
        class_dist = lambda d: " · ".join("%s %d" % kv for kv in sorted(d.items(), key=lambda kv: (-kv[1], kv[0]))) or "-"  # noqa: E731
        lines.append("class 분포(`entry_class` · 옛 `추가` = affordance): 창 안 %s — 대기열 %s" % (
            class_dist(findings["entry_class"]), class_dist(findings["backlog"]["entry_class"])))
        cost = findings["cost"]
        lines.append("하네스 마찰 분 %s(`cost` 첫 토막 · 분 + 초÷60 · 같은 실행 포인터는 한 번) · 포인터 충돌 %d · 못 읽은 cost %d" % (
            cost["harness_minutes"], len(cost["conflicts"]), cost["unparsed"]))
        lines.append("cost 묶음(owner/gap_type/단위 합(건수)): %s" % (
            " · ".join("%s/%s/%s %s(%d)" % (g["owner"], g["gap_type"], g["unit"], g["sum"], g["n"]) for g in cost["groups"]) or "-"))
        if cost.get("undated"):
            lines.append("date 없는 cost %d건 — 어느 창 합에도 넣지 않는다" % cost["undated"])
    lines.append("")
    lines.append(
        "> `harness_verdict` 는 frontmatter 에 있으면 그대로 쓰고, 없으면 detector 로 추정한다"
        "(user→missed · self→caught · 그 외→external). 추정 %d건." % findings["harness_verdict_estimated"]
    )
    lines.append("")
    if findings.get("enumeration_error"):
        lines.append("> ⛔ entries 열거 실패 — 아래 수치는 0 이 아니라 **미측정**이다: %s" % findings["enumeration_error"])
    unread = findings["unreadable"] + findings["outflow"].get("unreadable", [])
    if unread:
        lines.append("> ⛔ 엔트리 읽기 실패 %d — 그 엔트리는 아래 분포에 없다(미측정): %s" % (len(unread), " · ".join(unread[:8])))
        lines.append("")
    backlog, outflow = findings["backlog"], findings["outflow"]
    age = backlog["age"]
    lines.append("### 대기열 스냅샷 (미반영 전체 · 기간 무관)")
    lines.append("")
    lines.append("대기 %d건(묶음 가중 %d) · 나이 " % (backlog["n"], backlog["weighted"])
                 + " · ".join("%s %d" % (k, age.get(k, 0)) for k in ("<30", "30-59", "60+", "(date 없음)")))
    owners = backlog.get("owner") or {}
    lines.append("귀속(`owner` · 없으면 %s): " % OWNER_DEFAULT
                 + (" · ".join("%s %d" % kv for kv in sorted(owners.items(), key=lambda kv: (kv[0] != OWNER_DEFAULT, -kv[1], kv[0]))) or "-")
                 + " — 합 %d = 대기 %d" % (sum(owners.values()), backlog["n"]))
    lines.append("")
    lines.append("| axis | 대기 | 60일+ | 배출 |")
    lines.append("|---|---|---|---|")
    for axis in sorted(set(backlog["axis"]) | set(outflow["axis"]), key=lambda a: -backlog["axis"].get(a, 0)):
        lines.append("| %s | %d | %d | %d |" % (axis, backlog["axis"].get(axis, 0), backlog["axis_age60"].get(axis, 0),
                                              outflow["axis"].get(axis, 0)))
    lines.append("")
    roots = sorted(backlog["recurs_roots"].items(), key=lambda kv: -kv[1])
    lines.append("재발 간선(`recurs_of`) %d · 뿌리: %s" % (backlog["recurs_edges"], " · ".join("%s %d" % kv for kv in roots) or "-"))
    tool_out = outflow["axis"].get("tool", 0)
    other_out = sum(v for k, v in outflow["axis"].items() if k not in ("tool", "works", "-"))
    lines.append("배출 %d건(axis 없는 옛 배출 %d) · 도구 %d 대 그 밖 %d · works %d" % (
        outflow["archived"], outflow["axis"].get("-", 0), tool_out, other_out, outflow["axis"].get("works", 0)))
    lines.append("처리 값(APPLIED 행): " + (" · ".join("%s %d" % kv for kv in sorted(outflow["kind"].items(), key=lambda kv: -kv[1])) or "-")
                 + " — 창 안 " + (" · ".join("%s %d" % kv for kv in sorted(outflow["kind_in_window"].items())) or "0")
                 + " · 날짜 없는 릴리즈 행 %d" % outflow["undated_rows"])
    lines.append("")
    lines.append("> ⭐ 판단·절차 갈래(axis ≠ tool)가 대기에 쌓이고 배출이 tool 로만 일어나면, 릴리즈 `Closes:` 밖의 출구"
                 "(README §1 수동 배출)가 돌지 않는 것이다.")
    lines.append("")
    track = findings["track_d"]
    lines.append("### 트랙 D 후보 (같은 failure_class · 관측일 2+ · live 1+ · 기간 무관)")
    lines.append("")
    lines.append("> 관측일은 엔트리 `date` 의 서로 다른 날 수다 — 세션 수가 아니다(자정을 넘긴 한 세션은 2일 · 같은 날 별개 세션 둘은 1일)."
                 " 별개 세션은 Lead 가 엔트리의 세션 · 맥락 줄로 확인해 이 줄과 함께 인용한다.")
    lines.append("")
    if track["unmeasured"]:
        lines.append("> ⛔ 일부 미측정 — 아래 목록은 빠진 엔트리가 있을 수 있다: " + " · ".join(track["unmeasured"]))
        lines.append("")
    for cand in track["candidates"]:
        lines.append("- `%s` — 트랙 D 후보(관측일 %d · 별개 세션 미확인): %s" % (cand["class"], cand["days"], " · ".join(
            "%s %s%s" % (m["id"], m["date"], "(archive)" if m["archived"] else "") for m in cand["members"])))
    if not track["candidates"]:
        lines.append("- 없음")
    lines.append("")
    lines.append("관련(`recurs_of` · 클래스 다름 · 원인 다를 수 있음 · 세지 않음) %d: %s" % (
        len(track["related"]), " · ".join("%s → %s" % (r["id"], r["recurs_of"]) for r in track["related"]) or "-"))
    lines.append("본문 '재발' 언급 미계수 %d — 클래스가 다른 엔트리를 가리켜 잇지 않았다" % track["unlinked"])
    chain = track.get("chain_mismatch") or []
    lines.append("recurs_of 사슬 — 클래스 불일치(정렬 후보) %d: %s" % (len(chain), " · ".join(
        "%s(%s) → %s(%s)" % (c["id"], c["class"], c["recurs_of"], c["target_class"]) for c in chain) or "-"))
    if track.get("ledger_state"):
        lines.append("트랙 D 후보 — 원장 미등재: %s" % track["ledger_state"])
    else:
        unreg = track.get("unregistered") or []
        lines.append("트랙 D 후보 — 원장 미등재 %d: %s" % (len(unreg), " · ".join(
            "`%s`(%s)" % (c["class"], " · ".join(m["id"] for m in c["members"])) for c in unreg) or "-"))
    lines.append("")

    lines.append("## 5. 정적 부하 (floor / ceiling)")
    lines.append("")
    if payload["static_load_error"]:
        lines.append("`n/a` — %s" % payload["static_load_error"])
    else:
        baseline = payload["snapshot_baseline"]
        lines.append("| 스킬 | refs | floor(글자÷4) | ceil(글자÷4) | floor% | 직전 스냅샷 대비 |")
        lines.append("|---|---|---|---|---|---|")
        for row in sorted(payload["static_load"], key=lambda r: -r["floor"]):
            delta = "n/a"
            if row["delta_pct"] is not None:
                delta = ("%+.1f%%" % row["delta_pct"]) + (" ⚠️" if row["delta_pct"] >= 10 else "")
            lines.append(
                "| %s | %d | %s | %s | %d%% | %s |"
                % (row["skill"], row["refs"], "{:,}".format(row["floor"]), "{:,}".format(row["ceil"]), row["floor_pct"], delta)
            )
        lines.append("")
        lines.append("> 직전 스냅샷 기준일: %s" % (baseline or "없음 (snapshots.tsv 미생성)"))
    lines.append("")

    lines.append("## 6. 부록 — 분모와 미해결 형태")
    lines.append("")
    lines.append("| 분모 | 값 |")
    lines.append("|---|---|")
    warn = []
    for label, key in (
        ("트랜스크립트 파일", "transcript_files"),
        ("메시지 있는 파일", "transcript_files_with_messages"),
        ("assistant 메시지", "assistant_messages"),
        ("워크플로 journal 실행", "journal_runs"),
        ("journal result 줄", "journal_results"),
        ("fz-findings 항목", "findings"),
    ):
        value = payload["denominators"][key]
        mark = ""
        if value == 0:
            mark = " ⛔ 0건 — 측정 실패를 먼저 의심하라 (경로·기간·권한)"
            warn.append(label)
        lines.append("| %s | %s%s |" % (label, "{:,}".format(value), mark))
    lines.append("")
    if warn:
        lines.append("⛔ 0건 분모: %s — 이 값들이 0인 리포트는 '부하 없음'이 아니라 **측정 실패**일 수 있다." % ", ".join(warn))
        lines.append("")
    lines.append("전체 effort 분포: " + (" · ".join("%s:%d" % kv for kv in sorted(payload["effort_all"].items(), key=lambda kv: -kv[1])) or "-"))
    lines.append("")
    lines.append("미매치 result 키 집합 (스테이지 `unknown` · `unknown_result_shapes` — 다음 어댑터 확장 입력):")
    lines.append("")
    if payload["unknown_result_shapes"]:
        for entry in payload["unknown_result_shapes"]:
            lines.append("- `%s` — %d건" % (", ".join(entry["keys"]), entry["n"]))
    else:
        lines.append("- 없음")
    lines.append("")
    lines.extend(render_runs_section(payload["runs"]))
    lines.extend(render_harness_section(payload["harness"]))
    if payload.get("artifacts") is not None:
        lines.extend(render_artifact_section(payload["artifacts"]))
    if "symbol_use" in payload:   # 9b 확장 — 9절 바로 뒤
        lines.extend(render_symbol_use_lines(payload["symbol_use"]))
    if payload.get("questions") is not None:
        lines.extend(render_question_section(payload["questions"]))
    lines.extend(render_outcome_section(payload.get("outcomes")))
    return "\n".join(lines) + "\n"


# ── 9b 확장 — Lead 심볼 도구 호출 · 결과 · MCP 서버별 수 · 영향 스캔 차이율 · 호출 유무 대조(탐색) ──────────
def _wf_metrics():
    """워커 점검과 같은 분류기(접두 · 심볼 읽기 도구 허용 목록 · 결과 판독기)를 쓴다 — 이 리포터에 사본을 두지 않는다."""
    if SCRIPT_DIR not in sys.path:
        sys.path.insert(0, SCRIPT_DIR)
    import fz_wf_metrics
    return fz_wf_metrics


def lead_mcp_kind(name, is_error, content):
    """결과 종류 — 심볼 읽기 호출은 심볼 판독기(빈 JSON 도 빈 결과), 그 밖은 외부 MCP 판독기. success · empty · error."""
    wfm = _wf_metrics()
    kind = wfm.symbol_result_kind(is_error, content) if wfm.is_symbol_call(name) else wfm.mcp_result_kind(is_error, content)
    return {"ok": "success", "content": "success"}.get(kind, kind)


SYMBOL_UNDETERMINED_TOP = 0.4   # 판정 불가 비율이 이 이상이면 그 줄을 절 맨 위에 둔다(절반에 가까우면 숨기지 않는다)


def tools_languages(work_dir):
    """작업 폴더 상태 줄의 `(languages: …)` → 하나면 그 언어 · 여럿이면 '여럿' · 못 읽으면 '모름'."""
    try:
        first = open(os.path.join(work_dir, "evidence", "tools.md"), encoding="utf-8").readline()
    except (OSError, UnicodeDecodeError):
        return "모름"
    m = re.search(r"\(languages: ([^)]*)\)", first)
    langs = [x.strip() for x in (m.group(1).split(",") if m else []) if x.strip()]
    return langs[0] if len(langs) == 1 else ("여럿" if langs else "모름")


def impact_scan_diffs(rows):
    """작업 폴더 evidence/impact-scan.md(fz-plan Gate 1 의 영향 스캔 대조 표) → 언어별 {행, 다른 행, 못 잰 행}. 한쪽에만 있는 자리가 하나라도 있으면 다른 행이다. 못 잰 행은 행 수에 넣지 않는다 — 뒤 세 칸이 `-` 인 행과, 두 쪽이 함께 찾은 행이 없는 표의 0(옛 꼴)이다."""
    from check_evidence_slots import impact_scan_rows   # 마감 검사와 같은 판독 — 부를 때만 싣는다
    out = {}
    for wd in sorted({r["work_dir"] for r in rows if isinstance(r.get("work_dir"), str) and r["work_dir"]}):
        try:
            text = open(os.path.join(wd, "evidence", "impact-scan.md"), encoding="utf-8").read()
        except (OSError, UnicodeDecodeError):
            continue
        cells, problem = impact_scan_rows(text)
        if problem:
            continue
        slot = out.setdefault(tools_languages(wd), {"rows": 0, "differ": 0, "unmeasured": 0})
        body = [c for c in cells if len(c) == 5 and re.fullmatch(r"\d+", c[1])]
        nums = [c for c in body if all(re.fullmatch(r"\d+", x) for x in c[2:])]
        control = any(int(c[1]) and int(c[2]) for c in nums)   # 양성 대조가 없는 표의 0 은 빈 답일 수 있다
        done = [c for c in nums if control or int(c[2])]
        slot["rows"] += len(done)
        slot["differ"] += sum(1 for c in done if int(c[3]) or int(c[4]))
        slot["unmeasured"] += len(nums) - len(done) + sum(1 for c in body if c[2:] == ["-"] * 3)
    return out


def summarize_symbol_use(agg, rows, all_rows):
    """Lead 의 심볼 읽기 호출(실행 창 안 · 같은 세션) · 결과 종류 · 다른 MCP 의 서버별 수 · 영향 스캔 차이율 · 호출 유무 대조.

    대조는 탐색이다 — 관찰 비교라 인과를 말하지 않는다. (스킬, 크기 구간, 호출 유무)마다 표본 수와 결과 신호(완료 수 · 첫 시도 통과)를
    함께 낸다. 세션 기록이 없으면 measured False · 수는 None(관측된 0 과 가른다)."""
    out = {"measured": bool(agg.q_sessions)}
    if not agg.q_sessions:
        return out
    wfm = _wf_metrics()
    calls = {cid: c for cid, c in agg.mcp_calls.items() if c["in_window"]}
    sym = {cid: c for cid, c in calls.items() if wfm.is_symbol_call(c["name"])}
    kinds = collections.Counter(agg.mcp_results.get(cid, "unreadable") for cid in sym)
    servers = collections.Counter(c["name"].split("__")[1] for cid, c in calls.items() if cid not in sym and c["name"].count("__") >= 2)
    key = lambda r: (r.get("run_id"), r.get("attempt"))
    span_of = run_spans(all_rows)
    by_session = collections.defaultdict(list)
    for r in rows:
        if isinstance(r.get("session_id"), str) and r["session_id"]:
            by_session[r["session_id"]].append(r)
    per_run, unattributed_ids = collections.Counter(), set()
    for cid, c in sym.items():
        hits = [r for r in by_session.get(c["session"], []) if span_covers(span_of[key(r)], c["at"])]
        if len(hits) == 1:
            per_run[key(hits[0])] += 1
        else:
            unattributed_ids.add(cid)
    unattributed = len(unattributed_ids)
    groups = {}
    no_session = unread_session = 0
    for r in rows:
        if not (isinstance(r.get("session_id"), str) and r["session_id"]):
            no_session += 1
            continue
        if r["session_id"] not in agg.q_sessions:   # 그 세션 기록을 읽지 못했다 — 호출 없음이 아니라 미측정이다(대조 밖)
            unread_session += 1
            continue
        steps = r.get("plan_steps")
        size = next(lab for lo, hi, lab in TASK_SIZE_BUCKETS if steps >= lo and (hi is None or steps <= hi)) if type(steps) is int and steps >= 0 else "크기 미측정"
        groups.setdefault((str(r.get("skill")), size, per_run[key(r)] > 0), []).append(r)
    contrast = []
    for (skill, size, used), grp in sorted(groups.items()):
        oc = summarize_outcomes(grp, all_rows)
        contrast.append({"skill": skill, "size": size, "symbol": used, "n": len(grp),
                         "completed": sum(1 for r in grp if r.get("status") == "completed"),
                         "first_pass": oc["first_pass"], "gates": oc["gates"]})
    n_sym = len(sym)
    undet = len(unattributed_ids | {cid for cid in sym if cid not in agg.mcp_results})   # 한 호출이 두 사유를 가져도 한 번
    out.update({"lead_symbol_calls": n_sym, "runs_with_symbol": sum(1 for r in rows if per_run[key(r)] > 0), "runs": len(rows),
                "kinds": {k: kinds[k] for k in ("success", "empty", "error", "unreadable")}, "unattributed": unattributed,
                "rows_without_session": no_session, "rows_session_unread": unread_session, "servers": dict(sorted(servers.items())),
                "undetermined": undet,
                "undetermined_ratio": round(undet / n_sym, 3) if n_sym else None,
                "impact_scan": impact_scan_diffs(rows), "contrast": contrast})
    return out


def render_symbol_use_lines(su):
    lines = ["### 9b. Lead 심볼 도구 호출과 대조 (9b 확장 · 대조는 탐색)", ""]
    if su is None:
        return lines + ["실행 기록 없음 — Lead 심볼 호출을 실행 창에 맞출 수 없어 미측정(0 이 아니다).", ""]
    if not su.get("measured"):
        return lines + ["세션 기록 없음 — Lead 심볼 호출 미측정(0 이 아니다).", ""]
    k, n = su["kinds"], su["lead_symbol_calls"]
    undet = ("판정 불가 %d/%d (%s) — 결과 판독 불가 %d · 실행 귀속 불가 %d(겹치면 한 번) · 세션 id 없는 실행 %d · 기록을 읽지 못한 세션의 실행 %d" % (
        su["undetermined"], n, "%d%%" % round(100 * su["undetermined_ratio"]) if su["undetermined_ratio"] is not None else "n/a",
        k["unreadable"], su["unattributed"], su["rows_without_session"], su.get("rows_session_unread", 0)))
    top = su["undetermined_ratio"] is not None and su["undetermined_ratio"] >= SYMBOL_UNDETERMINED_TOP
    if top:
        lines += ["⚠️ " + undet + " — 절반에 가까워 아래 수를 읽을 때 먼저 본다", ""]
    lines.append("Lead 심볼 읽기 호출(기간 안) %d — 실행 창 안(같은 세션) %d · 호출이 있는 실행 %d/%d · 결과: 성공 %d · 빈 결과 %d · 오류 %d · 판독 불가 %d" % (
        n, n - su["unattributed"], su["runs_with_symbol"], su["runs"], k["success"], k["empty"], k["error"], k["unreadable"]))
    if not top:
        lines.append(undet)
    lines.append("그 밖의 MCP 호출(서버 접두별 — 기록에 나온 접두를 그대로 센다): " + (
        " · ".join("%s %d" % (srv, c) for srv, c in su["servers"].items()) if su["servers"] else "없음(설치되지 않았거나 호출 0)"))
    scan = su["impact_scan"]
    lines.append("영향 스캔 대조 표(evidence/impact-scan.md)의 두 결과가 다른 행: " + (
        " · ".join("%s %d/%d%s" % (lang, v["differ"], v["rows"], "(못 잰 행 %d)" % v["unmeasured"] if v["unmeasured"] else "") for lang, v in sorted(scan.items())) if scan else "표 없음"))
    lines += ["", "> 아래는 탐색이다 — 관찰 비교라 인과를 말하지 않는다. 같은 스킬 · 같은 크기 구간 안에서 Lead 심볼 호출이 있던 실행과 없던 실행을 "
              "표본 수와 함께 나란히 둔다.", "",
              "| 스킬 | 크기 구간 | Lead 심볼 호출 | 실행 | 완료 | 첫 시도 통과 / 게이트 |", "|---|---|---|---|---|---|"]
    for g in su["contrast"]:
        lines.append("| %s | %s | %s | %d | %d | %d / %d |" % (g["skill"], g["size"], "있음" if g["symbol"] else "없음", g["n"],
                                                             g["completed"], g["first_pass"], g["gates"]))
    if not su["contrast"]:
        lines.append("| - | - | - | 0 | 0 | 0 / 0 |")
    return lines + [""]


# ── 결과 신호 · 후속 수정 근사 ────────────────────────────────────────────────
GATE_EVENTS_FILE = "gate-events.jsonl"     # scripts/gate_check.py EVENTS_NAME 과 같은 이름 — 원장 옆(작업 폴더 gates/)
LEDGER_ABANDON = re.compile(r"^ABANDON: ([A-Za-z0-9_.-]+)[ \t]+\S", re.M)
LEDGER_DEMOTED = re.compile(r"^[ \t]*EVIDENCE: pending; demoted[ \t]*$", re.M)   # gate_check.py DEMOTED_EVIDENCE
FOLLOWUP_DAYS = 14
FOLLOWUP_SKILLS = ("fz-fix", "fz-code")


def read_gate_events(gates_dir):
    """작업 폴더 gates/ 의 사건 줄 목록 — 사건 파일이 없거나 못 읽으면 None(미측정). 꼴이 틀린 줄은 버린다."""
    path = os.path.join(gates_dir, GATE_EVENTS_FILE)
    try:
        lines = open(path, encoding="utf-8").read().splitlines()
    except (OSError, UnicodeDecodeError):
        return None
    out = []
    for line in lines:
        try:
            ev = json.loads(line)
        except ValueError:
            continue
        if isinstance(ev, dict) and isinstance(ev.get("id"), str) and _run_ts(ev.get("at")) is not None:
            out.append(ev)
    return out


def summarize_outcomes(rows, all_rows, now=None):
    """결과 신호(게이트 사건) · 후속 수정 근사. rows = 기간 안 실행 행 · all_rows = 기간 무관 행(귀속 후보 · 후속 실행).

    사건은 ID 로 한 번만 센다. 귀속은 같은 작업 폴더의 실행 구간(run_spans) 가운데 사건 시각을 덮는 것 — 사건에 세션이 있으면 같은
    세션만 — 이 정확히 하나일 때다. 기간 밖 실행에 귀속된 사건은 세지 않는다. 첫 시도는 (원장, 게이트, 계약) 의 첫 check 사건이다.
    포기는 원장의 `ABANDON:` 줄(원장 상태)이고, 사건 파일이 없는 옛 원장은 첫 시도를 역산하지 않고 강등 흔적만 읽는다."""
    now = now or datetime.datetime.now(datetime.timezone.utc)
    key = lambda row: (row.get("run_id"), row.get("attempt"))
    in_window = {key(row) for row in rows}
    span_of = run_spans(all_rows)
    out = dict.fromkeys(("dirs_events", "dirs_legacy", "dirs_no_ledger", "gates", "first_pass", "demoted", "abandoned",
                         "legacy_demoted", "unattributed", "duplicate_ids", "first_unattributed"), 0)
    seen, first, demoted = set(), {}, set()
    for wd in sorted({row["work_dir"] for row in rows if isinstance(row.get("work_dir"), str) and row["work_dir"]}):
        gates_dir = os.path.join(wd, "gates")
        texts = []
        for ledger in sorted(glob.glob(os.path.join(gates_dir, "*.md"))):
            try:
                texts.append(open(ledger, encoding="utf-8").read())
            except (OSError, UnicodeDecodeError):
                continue
        out["abandoned"] += sum(len(set(LEDGER_ABANDON.findall(t))) for t in texts)
        events = read_gate_events(gates_dir)
        if events is None:
            if texts:
                out["dirs_legacy"] += 1
                out["legacy_demoted"] += sum(len(LEDGER_DEMOTED.findall(t)) for t in texts)
            else:
                out["dirs_no_ledger"] += 1
            continue
        out["dirs_events"] += 1
        cands = [row for row in all_rows if row.get("work_dir") == wd]
        for ev in sorted(events, key=lambda e: _run_ts(e["at"])):
            if ev["id"] in seen:
                out["duplicate_ids"] += 1
                continue
            seen.add(ev["id"])
            at, sid = _run_ts(ev["at"]), ev.get("session")
            hits = [row for row in cands if (not sid or row.get("session_id") == sid) and span_covers(span_of[key(row)], at)]
            owner = key(hits[0]) if len(hits) == 1 else None
            if ev.get("type") == "check":
                # 첫 시도는 귀속과 무관하게 가장 이른 check 다 — 귀속하지 못한 첫 시도 뒤의 통과를 첫 시도로 세지 않는다
                first.setdefault((ev.get("ledger"), ev.get("gate"), ev.get("contract")), (ev.get("result"), owner))
            if owner is None:
                out["unattributed"] += 1
                continue
            if ev.get("type") == "demote" and owner in in_window:
                demoted.add((ev.get("ledger"), ev.get("gate"), ev["id"]))
    mine_first = [res for res, owner in first.values() if owner in in_window]
    out["first_unattributed"] = sum(1 for _, owner in first.values() if owner is None)
    out["gates"], out["first_pass"], out["demoted"] = len(mine_first), sum(1 for res in mine_first if res == "PASS"), len(demoted)
    out["followup"] = followup_fixes(rows, all_rows, now)
    return out


def followup_fixes(rows, all_rows, now):
    """완료로 끝난 구현(fz-code) 실행 뒤 FOLLOWUP_DAYS 안에 같은 작업 폴더에서 새로 시작한 수정 · 구현 실행 수.

    같은 실행의 재시도(같은 run_id 의 앞 시도가 중단 · 실패로 끝난 다음 시도)는 뺀다. 창이 아직 안 끝난 시작점은 따로 센다."""
    status_of = {(row.get("run_id"), row.get("attempt")): row.get("status") for row in all_rows}
    window = datetime.timedelta(days=FOLLOWUP_DAYS)
    out = dict.fromkeys(("starts", "with_followup", "followups", "open_window", "no_work_dir"), 0)
    for row in rows:
        t0 = _run_ts(row.get("ended_at"))
        if row.get("skill") != "fz-code" or row.get("status") != "completed" or t0 is None:
            continue
        wd = row.get("work_dir")
        if not isinstance(wd, str) or not wd:
            out["no_work_dir"] += 1
            continue
        if t0 + window > now:
            out["open_window"] += 1
            continue
        n = 0
        for other in all_rows:
            started = _run_ts(other.get("started_at"))
            if other.get("work_dir") != wd or other.get("skill") not in FOLLOWUP_SKILLS or not (t0 < started <= t0 + window):
                continue
            prev = status_of.get((other.get("run_id"), other.get("attempt", 0) - 1)) if type(other.get("attempt")) is int else None
            if prev in ("interrupted", "failed"):
                continue
            n += 1
        out["starts"] += 1
        out["followups"] += n
        out["with_followup"] += 1 if n else 0
    return out


def render_outcome_section(oc):
    if oc is None:
        return ["## 11. 결과 신호 (게이트 실행 사건)", "", "실행 기록 없음 — 결과 신호 · 후속 수정 미측정(0 이 아니다).", ""]
    lines = ["## 11. 결과 신호 (게이트 실행 사건)", "",
             "> 실행 기록의 작업 폴더에서 원장 옆 사건 파일(`gates/%s`)을 읽는다. 사건은 고유 ID 로 한 번만 세고 세션 ID 와 시각으로 실행에 "
             "귀속한다(세션 없는 사건은 시각이 들어맞는 실행이 하나일 때만). CHECK 실패 수와 리뷰가 찾은 이슈 수는 분모가 달라 합치지 않는다. "
             "되돌림(revert)은 이 자료로 잴 수 없다 — 대상 저장소 이력을 읽어야 하고 이번 범위 밖이다." % GATE_EVENTS_FILE, "",
             "| 항목 | 값 |", "|---|---|",
             "| 작업 폴더 — 사건 있음 · 옛 원장(미측정) · 원장 없음 | %d · %d · %d |" % (oc["dirs_events"], oc["dirs_legacy"], oc["dirs_no_ledger"]),
             "| 첫 시도 통과 / 게이트 | %d / %d%s |" % (oc["first_pass"], oc["gates"],
                                                    " (%d%%)" % round(100.0 * oc["first_pass"] / oc["gates"]) if oc["gates"] else ""),
             "| 강등(충족에서 떨어진 판정) | %d |" % oc["demoted"],
             "| 포기(원장의 ABANDON) | %d |" % oc["abandoned"],
             "| 옛 원장의 강등 흔적 | %d |" % oc["legacy_demoted"],
             "| 귀속 불가 사건 · 겹친 ID | %d · %d |" % (oc["unattributed"], oc["duplicate_ids"]),
             "| 첫 시도가 귀속 불가라 뺀 게이트 | %d |" % oc.get("first_unattributed", 0), ""]
    fu = oc["followup"]
    lines += ["### 11b. 후속 수정 근사", "",
              "> 완료로 끝난 구현 실행 뒤 %d일 안에 같은 작업 폴더에서 새로 시작한 수정 · 구현 실행 수다. 같은 실행의 재시도(중단 · 실패 뒤 다음 시도)는 "
              "뺀다. %d일이 아직 지나지 않은 시작점은 따로 센다." % (FOLLOWUP_DAYS, FOLLOWUP_DAYS), "",
              "| 시작점(창 닫힘) | 후속 있음 | 후속 실행 | 창 안 끝남 | 작업 폴더 없음 |", "|---|---|---|---|---|",
              "| %d | %d | %d | %d | %d |" % (fu["starts"], fu["with_followup"], fu["followups"], fu["open_window"], fu["no_work_dir"]), ""]
    return lines


# ── 6. 실행 ─────────────────────────────────────────────────────────────────
def run_report(args):
    since = parse_day(args.since)
    until_incl = parse_day(args.until)
    until = until_incl + datetime.timedelta(days=1)  # `--until` 은 그날을 포함한다
    args.until_exclusive = until.strftime("%Y-%m-%d")

    agg = collect_transcripts(os.path.expanduser(args.projects_root), since, until)
    wf_rows, unknown = collect_journals(os.path.expanduser(args.projects_root), since, until, agg.wf_id_to_name)
    findings = collect_findings(os.path.expanduser(args.findings_dir), since, until,
                                os.path.join(os.path.expanduser(args.plugin_root), "modules", "promotion-ledger.md"))
    static_rows, static_err = collect_static_load(os.path.expanduser(args.plugin_root))
    telemetry_dir = os.path.expanduser(args.telemetry_dir)
    last_snapshot = read_last_snapshot(telemetry_dir)
    collected_runs = collect_runs(os.path.expanduser(args.runs_root), since, until)
    runs = summarize_runs(collected_runs)
    harness = summarize_harness(collected_runs["rows"], harness_review_date(os.path.expanduser(args.plugin_root)))

    payload = build_payload(args, agg, wf_rows, unknown, findings, static_rows, static_err, last_snapshot, runs, harness)
    payload["artifacts"] = collect_artifact_rates(collected_runs["rows"], os.path.expanduser(args.plugin_root))
    all_runs = collect_runs(os.path.expanduser(args.runs_root))   # 귀속은 기간 무관 행으로 — 기간 앞에 시작한 실행의 질문도 넣는다
    payload["questions"] = summarize_questions(agg, all_runs["rows"] if all_runs["files"] else None, collected_runs["rows"])
    payload["outcomes"] = summarize_outcomes(collected_runs["rows"], all_runs["rows"]) if all_runs["files"] else None   # 실행 기록 없음 = 미측정
    payload["symbol_use"] = summarize_symbol_use(agg, collected_runs["rows"], all_runs["rows"]) if all_runs["files"] else None

    if args.out:
        out_path = os.path.expanduser(args.out)
    else:
        out_path = os.path.join(telemetry_dir, "reports", args.until + (".json" if args.json else ".md"))
    parent = os.path.dirname(out_path)
    if parent:
        os.makedirs(parent, exist_ok=True)
    text = json.dumps(payload, ensure_ascii=False, indent=2) + "\n" if args.json else render_markdown(payload)
    with open(out_path, "w") as handle:
        handle.write(text)
    print("리포트: %s (%d bytes)" % (out_path, len(text.encode("utf-8"))))
    return 0


# ── 7. self-test ────────────────────────────────────────────────────────────
SELFTEST_ASSISTANT = {
    "type": "assistant",
    "timestamp": "2026-08-01T00:00:20Z",
    "effort": "xhigh",
    "attributionSkill": "fz:fz-code",
    "isSidechain": False,
    "message": {
        "id": "msg_1",
        "model": "claude-opus-5",
        "usage": {
            "input_tokens": 1000,
            "cache_creation_input_tokens": 2000,
            "cache_read_input_tokens": 400000,
            "output_tokens": 4000,
            "output_tokens_details": {"thinking_tokens": 1000},
        },
        "content": [{"type": "tool_use", "id": "toolu_1", "name": "Workflow", "input": {"scriptPath": "/x/code-pair.js"}}],
    },
}


def _write_selftest_agent(folder, name, stamps, last_size=0):
    """agent 기록 하나 — 첫 줄은 작업 지시, 그 뒤는 도구 결과 user 줄이고 줄마다 stamps 의 timestamp 를 단다.
    last_size 를 주면 마지막 도구 결과를 그 길이로 늘린다(꼬리 창보다 긴 끝 줄)."""
    with open(os.path.join(folder, name), "w") as handle:
        for i, stamp in enumerate(stamps):
            content = "작업 지시" if i == 0 else [{"type": "tool_result", "tool_use_id": "t%d" % i,
                                                   "content": "x" * last_size if last_size and i == len(stamps) - 1 else "ok"}]
            handle.write(json.dumps({"type": "user", "timestamp": stamp, "message": {"content": content}}) + "\n")


def _write_selftest_tree(base):
    projects = os.path.join(base, "projects", "-proj")
    session = os.path.join(projects, "sess")
    os.makedirs(os.path.join(session, "subagents", "workflows", "wf_aaaaaaaa-bbb"), exist_ok=True)
    entries = [
        {"type": "user", "timestamp": "2026-08-01T00:00:00Z", "message": {"content": "hi"}},
        SELFTEST_ASSISTANT,
        {
            "type": "user",
            "timestamp": "2026-08-01T00:00:30Z",
            "message": {
                "content": [
                    {
                        "type": "tool_result",
                        "tool_use_id": "t1",
                        "content": "Workflow launched.\nTranscript dir: %s/subagents/workflows/wf_aaaaaaaa-bbb\nScript file: /x/code-pair.js\n" % session,
                    }
                ]
            },
        },
        {  # 같은 message.id 의 두 번째 줄 — usage 는 1회만, tool_use 블록도 1회만 센다
            "type": "assistant",
            "timestamp": "2026-08-01T00:00:40Z",
            "message": SELFTEST_ASSISTANT["message"],
        },
        {  # 같은 message.id 인데 **다른** tool_use 블록 — ⛔ 이건 세야 한다
            "type": "assistant",
            "timestamp": "2026-08-01T00:00:45Z",
            "message": {
                "id": "msg_1",
                "model": "claude-opus-5",
                "usage": SELFTEST_ASSISTANT["message"]["usage"],
                "content": [{"type": "tool_use", "id": "toolu_2", "name": "Workflow", "input": {"scriptPath": "/x/peer-review.js"}}],
            },
        },
        {  # 기간 밖
            "type": "assistant",
            "timestamp": "2026-06-01T00:00:00Z",
            "message": {"id": "msg_old", "model": "claude-opus-5", "usage": {"output_tokens": 9999}},
        },
        {  # 합성 행 — 표에서 제외
            "type": "assistant",
            "timestamp": "2026-08-01T00:01:00Z",
            "message": {"id": "msg_syn", "model": "<synthetic>", "usage": {"output_tokens": 5}},
        },
    ]
    with open(os.path.join(projects, "sess.jsonl"), "w") as handle:
        for entry in entries:
            handle.write(json.dumps(entry) + "\n")

    wf_dir = os.path.join(session, "subagents", "workflows", "wf_aaaaaaaa-bbb")
    with open(os.path.join(wf_dir, "journal.jsonl"), "w") as handle:
        handle.write(json.dumps({"type": "started", "key": "k", "agentId": "a1"}) + "\n")
        handle.write(json.dumps({"type": "result", "key": "k", "agentId": "a1", "result": {"issues": [1, 2], "overall_assessment": "x", "strengths": []}}) + "\n")
        handle.write(json.dumps({"type": "result", "key": "k2", "agentId": "a2", "result": {"finding_id": "F1", "refuted": True, "reason": "r"}}) + "\n")
        handle.write(json.dumps({"type": "result", "key": "k3", "agentId": "a3", "result": {"adjustments": [{"id": "A1", "verdict": "adjust"}, {"id": "A2", "verdict": "agree"}], "additions": [1, 2]}}) + "\n")
        # peer-review counter 형태 — 판정이 challenges[] 안에 중첩된다(최상위 refuted 없음)
        handle.write(json.dumps({"type": "result", "key": "k5", "agentId": "a5", "result": {"challenges": [{"target": "A1", "verdict": "refute", "note": ""}, {"target": "A2", "verdict": "uphold", "note": ""}], "missedIssues": [{"id": "CT-1"}]}}) + "\n")
        handle.write(json.dumps({"type": "result", "key": "k4", "agentId": "a4", "result": {"zzz": 1, "yyy": 2}}) + "\n")
    _write_selftest_agent(wf_dir, "agent-a1.jsonl", ["2026-08-01T00:00:00Z", "2026-08-01T00:05:00Z"])
    _write_selftest_agent(wf_dir, "agent-a2.jsonl", ["2026-08-01T00:05:00Z", "2026-08-01T00:10:00Z"])
    stamp = parse_day("2026-08-01").timestamp() + 3600
    os.utime(os.path.join(wf_dir, "journal.jsonl"), (stamp, stamp))

    findings_dir = os.path.join(base, "findings")
    os.makedirs(findings_dir, exist_ok=True)
    with open(os.path.join(findings_dir, "F-001-x.md"), "w") as handle:
        handle.write("---\nid: F-001\ndate: 2026-08-12\nstatus: open\nstage: [discover, plan]\ngap_type: scope-gap\ndetector: user\n---\n\n# F-001\n")
    with open(os.path.join(findings_dir, "F-002-y.md"), "w") as handle:
        handle.write("---\nid: F-002\ndate: 2026-08-13\nstatus: open\nstage: [review]\ngap_type: not-fired\ndetector: gpt 교차검증\nharness_verdict: caught\n"
                     "axis: tool\nrecurs_of: F-001\nbundle_size: 3\n---\n\n# F-002\n")
    # 측정 필드(2026-10-29) — 창 밖 엔트리 1(스냅샷에만) · 주석 섞인 값 · archive 2 · APPLIED 세 형식
    with open(os.path.join(findings_dir, "F-003-z.md"), "w") as handle:
        handle.write("---\nid: F-003\ndate: 2026-06-01\nstatus: open\nclass: hole            # hole | miss\n  ---\naxis: review\nowner: wave-kit\n---\n\n# F-003\n")
    archive = os.path.join(base, ".archive")
    os.makedirs(archive, exist_ok=True)
    with open(os.path.join(archive, "F-090-gone.md"), "w") as handle:
        handle.write("---\nid: F-090\ndate: 2026-08-01\nstatus: open\naxis: works\n---\n\n# F-090\n")
    with open(os.path.join(archive, "F-091-old.md"), "w") as handle:
        handle.write("---\nid: F-091\ndate: 2026-07-01\nstatus: open\n---\n\n# F-091\n")
    with open(os.path.join(base, "APPLIED.md"), "w") as handle:
        handle.write("# APPLIED\n\n| 날짜 | ID | failure_class | 한 줄 | 처리 | 반영처 |\n|---|---|---|---|---|---|\n"
                     "| 2026-08-24 | F-080 | x | y | `applied` | z |\n\n"
                     "| 9.9.9 | F-091-old | `v9.9.9.md` | 릴리즈 `Closes:` 로 배출 |\n\n"
                     "| 2026-08-20 | F-090-gone | triage-x | works — 근거 |\n"
                     "| 2026-08-22 | F-092-local | main abc1234 | applied — scripts/x.py |\n"
                     "| 2026-08-23 | F-093-stale | 관측 부족 | expired — 수동 처분(--dispose) |\n")
    return os.path.join(base, "projects"), findings_dir


SELFTEST_RAW = "zq7-원문"   # 질문 · 선택지 · 답 · 그 밖 머리표에 넣는 표지 — 리포트 · JSON · 판독 상태 어디에도 나오면 안 된다


def _write_question_fixture(base):
    """질문 판독(1b) 자료 — 세션 qs1 의 호출 qa ~ qj(기간 밖 qz), 같은 호출의 재기록(같은 파일 · 재개한 세션 qs1b),
    서브에이전트 입력 줄, 그리고 qs1 의 실행 행(겹침 · 끝 없는 중단 · 재개로 닫힌 앞 시도)과 다른 세션 · 세션 id 없는 긴 실행 행.
    (projects, runs) 를 돌려준다."""
    projects = os.path.join(base, "projects", "-q")
    os.makedirs(os.path.join(projects, "qs1", "subagents"))

    def at(hms, day="2026-08-10"):
        return "%sT%sZ" % (day, hms)

    def item(header, multi=False):
        return {"question": "%s %s?" % (SELFTEST_RAW, header), "header": header, "multiSelect": multi,
                "options": [{"label": SELFTEST_RAW + "-첫", "description": SELFTEST_RAW}, {"label": SELFTEST_RAW + "-둘", "description": ""}]}

    def prompt(hms, sid="qs1", **extra):
        return dict({"type": "user", "timestamp": at(hms), "sessionId": sid, "message": {"content": SELFTEST_RAW + " 요청"}}, **extra)

    def ask(hms, cid, items, sid="qs1", day="2026-08-10"):
        return {"type": "assistant", "timestamp": at(hms, day), "sessionId": sid, "message": {"id": "m-" + cid, "content": [
            {"type": "tool_use", "id": cid, "name": "AskUserQuestion", "input": {"questions": items}}]}}

    def reply(hms, cid, items, picks=None, sid="qs1", result=None, is_error=None):
        """picks — 문항마다 선택지 번호 · 번호 튜플(다중 선택) · 문자열(직접 입력). picks 가 없으면 result 를 그대로 싣는다."""
        if picks is not None:
            labels = [[o["label"] for o in i["options"]] for i in items]
            result = {"questions": items, "answers": {i["question"]: (", ".join(labels[n][k] for k in p) if isinstance(p, tuple) else
                                                                     labels[n][p] if isinstance(p, int) else p)
                                                      for n, (i, p) in enumerate(zip(items, picks))}}
        block = {"type": "tool_result", "tool_use_id": cid, "content": "answered"}
        if is_error:
            block["is_error"] = True
        return {"type": "user", "timestamp": at(hms), "sessionId": sid, "message": {"content": [block]}, "toolUseResult": result}

    qa, qb, qc = [item("작업 폴더")], [item("모드"), item("GPT 모델")], [item("Phase 4")]
    qd, qe, qf, qg = [item(SELFTEST_RAW, multi=True)], [item("Phase 4")], [item("모드")], [item("모드")]
    qh, qi, qj = [item("확인")], [item("Phase 4")], [item("확인")]
    lines = [
        prompt("09:00:00"),
        ask("09:00:10", "qa", qa), reply("09:01:10", "qa", qa, [0]),                    # 작업 폴더 · 첫 실행 앞
        ask("09:02:00", "qb", qb), reply("09:05:00", "qb", qb, [1, 0]),                 # 모드 + GPT 문항 · 같은 턴의 q1 시작(09:05:30)
        ask("09:10:00", "qc", qc), reply("09:12:00", "qc", qc, ["직접 쓴 " + SELFTEST_RAW]),   # 승인 · 직접 입력 · q1 안
        ask("09:15:00", "qd", qd), reply("09:16:00", "qd", qd, [(0, 1)]),               # 그 밖 · 다중 선택 · q1 안
        ask("09:20:00", "qe", qe), reply("09:20:30", "qe", qe, result="거부 " + SELFTEST_RAW, is_error=True),   # 승인 · 거부
        ask("09:25:00", "qf", qf),                                                       # 모드 · 답 기록 없음 · 다음 시작 전에 입력 줄이 있다
        ask("09:35:00", "qg", qg), reply("09:36:00", "qg", qg, [0]),                    # 모드 · q1 끝(09:30) 뒤 · 다음 시작 전에 입력 줄
        prompt("09:40:00"),
        ask("09:50:00", "qc", qc), reply("09:51:00", "qc", qc, [0]),                    # compact 뒤 재기록 — 호출 · 답 모두 처음 것만
        ask("10:15:00", "qh", qh), reply("10:17:00", "qh", qh, [0]),                    # q2 · q3 가 겹친 구간
        ask("11:40:00", "qi", qi), reply("11:41:00", "qi", qi, [0]),                    # q6 시도 2 안 — 시도 1 은 시도 2 시작으로 닫혔다
        ask("13:30:00", "qj", qj), reply("13:31:00", "qj", qj, result=None),            # 끝 없는 중단 행 q4 뒤 · 답 꼴 판독 실패
        ask("10:00:00", "qz", [item("Phase 4")], day="2026-07-01"),                      # 기간 밖
    ]
    with open(os.path.join(projects, "qs1.jsonl"), "w", encoding="utf-8") as handle:
        handle.write("".join(json.dumps(line, ensure_ascii=False) + "\n" for line in lines))
    with open(os.path.join(projects, "qs1", "subagents", "agent-w.jsonl"), "w", encoding="utf-8") as handle:   # 워커 작업 지시 — 턴 경계 아님
        handle.write(json.dumps(prompt("09:03:00", isSidechain=True), ensure_ascii=False) + "\n")
    with open(os.path.join(projects, "qs1b.jsonl"), "w", encoding="utf-8") as handle:   # 재개한 세션 — qb 의 호출 · 답이 다시 실린다
        handle.write("".join(json.dumps(line, ensure_ascii=False) + "\n" for line in (
            ask("09:02:00", "qb", qb, sid="qs1b"), reply("09:05:00", "qb", qb, [1, 0], sid="qs1b"), prompt("12:00:00", sid="qs1b"))))
    runs = os.path.join(base, "runs")
    os.makedirs(os.path.join(runs, "p1"))
    plan = [("q1", 1, "fz-code", "full", "completed", "09:05:30", "09:30:00", "qs1"),
            ("q2", 1, "fz-plan", "light", "completed", "10:00:00", "10:30:00", "qs1"),
            ("q3", 1, "fz-search", "light", "completed", "10:10:00", "10:40:00", "qs1"),
            ("q6", 1, "fz-review", "light", "interrupted", "11:00:00", None, "qs1"),
            ("q6", 2, "fz-review", "light", "completed", "11:30:00", "11:50:00", "qs1"),
            ("q4", 1, "fz-fix", "light", "interrupted", "13:00:00", None, "qs1"),
            ("q9", 1, "fz-plan", "full", "completed", "08:00:00", "15:00:00", "other-session"),
            ("q8", 1, "fz-fix", "light", "completed", "09:00:00", "14:00:00", None)]   # 세션 id 없음 — 대조 밖으로 센다
    with open(os.path.join(runs, "p1", "runs.jsonl"), "w", encoding="utf-8") as handle:
        for run_id, attempt, skill, mode, status, start, end, sid in plan:
            handle.write(json.dumps({"schema": 1, "run_id": run_id, "attempt": attempt, "skill": skill, "mode": mode, "status": status,
                                     "started_at": at(start), "ended_at": at(end) if end else None, "session_id": sid}) + "\n")
    return os.path.join(base, "projects"), runs


def self_test():
    checks = []

    def check(name, got, want):
        checks.append((name, got == want, got, want))

    check("표1 파싱", parse_constraint_table("■ 표1: x\nskill refs floor ceil pct\n---\nfz-review 25 57105 63440 90%\ncode-auditor 1 0 0 0%\n\n■ 표2\nnope 1 2 3 4%\n"),
          {"fz-review": {"refs": 25, "floor": 57105, "ceil": 63440, "floor_pct": 90},
           "code-auditor": {"refs": 1, "floor": 0, "ceil": 0, "floor_pct": 0}})
    check("스테이지 review1", classify_result({"issues": [], "overall_assessment": "", "strengths": []})[0], "review1")
    check("스테이지 counter", classify_result({"finding_id": "F", "refuted": False, "reason": "", "corrected_line": 1})[0], "counter")
    check("스테이지 cross", classify_result({"adjustments": [], "additions": []})[0], "cross")
    check("스테이지 changeset", classify_result({"files": [], "summary": "", "buildExpectation": ""})[0], "changeset")
    check("스테이지 verify", classify_result({"issues": [], "verdict": "ok"})[0], "verify")
    check("스테이지 other", classify_result({"zzz": 1})[0], "other")
    # 보고 경로 classify_stage (F-462) — 라벨 줄기 → agentType → 키 서명 → unknown
    check("라벨 줄기 — `:` 뒤 접미를 뗀다", label_stem("judge:8811b9"), "judge")
    check("라벨 렌즈가 키 서명보다 먼저", classify_stage({"issues": [], "overall_assessment": "", "strengths": []}, "stage1-arch")[0], "lens")
    check("라벨 search 렌즈 {findings}", classify_stage({"findings": []}, "stage1-symbolic")[0], "lens")
    check("라벨 search 교차 {reviewed}", classify_stage({"reviewed": [], "additions": []}, "stage2-pat-on-sym")[0], "cross")
    check("라벨 접미 붙은 정확 일치", classify_stage({"stepAmendments": []}, "lean2-merge:8811b9")[0], "plan-merge")
    check("접두 규칙 없음 — code-pair stage2-review 는 키 서명(verify)", classify_stage({"issues": [], "verdict": "ok"}, "stage2-review")[0], "verify")
    check("접두 규칙 없음 — code-pair stage1-impl 은 키 서명(changeset)",
          classify_stage({"files": [], "summary": "", "buildExpectation": ""}, "stage1-impl")[0], "changeset")
    check("agentType — 라벨이 표에 없을 때", classify_stage({"challenges": [], "missedFindings": []}, "judge:1", "fz:review-counter")[0], "counter")
    check("agentType 기본값은 단서가 아니다", classify_stage({"zzz": 1}, None, "workflow-subagent"), ("unknown", ("zzz",)))
    check("라벨 없는 옛 journal 은 키 서명", classify_stage({"adjustments": [], "additions": []})[0], "cross")
    check("미매치 = unknown + 키 집합", classify_stage({"zzz": 1}), ("unknown", ("zzz",)))
    check("dict 아님 = unknown + 타입", classify_stage("x"), ("unknown", ("<str>",)))
    check("판정 peer delta — agree 는 reviewedIds 중 판정 안 된 id",
          count_judgments("cross", {"reviewedIds": ["A", "B", "C", "D"], "adjustments": [{"id": "B"}], "rejections": [{"id": "C"}], "additions": [1]}),
          {"agree": 2, "adjust": 1, "false_positive": 1, "additions": 1})
    # workflows/peer-review.js expandCross 와 같은 값 — reviewedIds 중복 · reviewedIds 밖 판정 id(X) · 조정과 기각 양쪽의 id(B)
    check("판정 peer delta — expandCross 와 같은 agree",
          count_judgments("cross", {"reviewedIds": ["A", "A", "B"], "adjustments": [{"id": "B"}, {"id": "X"}], "rejections": [{"id": "B"}]}),
          {"agree": 1, "adjust": 2, "false_positive": 1, "additions": 0})
    check("판정 search 교차 — 동의 어휘 confirmed",
          count_judgments("cross", {"reviewed": [{"id": "S1", "verdict": "confirmed"}, {"id": "S2", "verdict": "false_positive"}], "additions": []}),
          {"agree": 1, "adjust": 0, "false_positive": 1, "additions": 0})
    check("판정 counter — missedFindings 는 additions",
          count_judgments("counter", {"challenges": [{"target": "A", "verdict": "uphold"}, {"target": "B", "verdict": "refute"}], "missedFindings": [1, 2]}),
          {"uphold": 1, "adjust": 0, "refute": 1, "additions": 2})
    check("판정 counter — peer-review missedIssues 도 additions",
          count_judgments("counter", {"challenges": [{"target": "A", "verdict": "uphold"}], "missedIssues": [1, 2, 3]}),
          {"uphold": 1, "adjust": 0, "refute": 0, "additions": 3})
    check("판정 — 교차·counter 밖 스테이지는 None", count_judgments("lens", {"issues": []}), None)
    meta_dir = tempfile.mkdtemp(prefix="fz-telemetry-meta-")
    with open(os.path.join(meta_dir, "agent-m1.meta.json"), "w") as handle:
        json.dump({"agentType": "fz:review-counter", "description": "stage3-counter"}, handle)
    check("meta.json agentType 읽기", _agent_type(meta_dir, "m1", {}), "fz:review-counter")
    check("meta.json 없음 = None", _agent_type(meta_dir, "m2", {}), None)
    check("agentId 경로 문자 거부", _agent_type(meta_dir, "../m1", {}), None)
    check("이름 정규화 scriptPath", norm_wf_name("/a/b/code-pair.js"), "code-pair")
    check("이름 정규화 인라인", norm_wf_name("fz-gap-audit-4axes-wf_00000000-005.js"), "fz-gap-audit-4axes")
    check("단가 접두 일치", price_for("claude-opus-5-20260801"), PRICES["claude-opus-5"])
    check("단가 미등록", price_for("claude-unknown-9"), None)
    for mid in ("claude-opus-5-5", "claude-opus-5-5[1m]", "claude-opus-5-5-20260922", "claude-opus-5-5-20260922[1m]"):
        check("단가 Opus 5.5 " + mid, price_for(mid), (4.0, 8.0, 0.2, 20.0, 5.0))
    check("단가 자식 id 는 부모로 흡수 안 함", price_for("claude-opus-5-99"), None)   # 없는 판 — 실제로 나올 판 이름을 쓰면 행을 더할 때 깨진다
    check("단가 opus-5-6·sonnet-5-6 등록", (price_for("claude-opus-5-6[1m]"), price_for("claude-sonnet-5-6")),
          ((4.0, 8.0, 0.2, 20.0, 5.0), (2.0, 4.0, 0.1, 10.0, 2.5)))
    ua = TranscriptAgg()
    ua._accumulate("claude-unknown-9", "main", {}, {"input_tokens": 1, "output_tokens": 1}, None, None)
    ua._accumulate("claude-unknown-9", "main", {}, {"input_tokens": 1, "output_tokens": 1}, None, None)
    check("단가 미등록 호출 수 집계", dict(ua.unpriced), {"claude-unknown-9": 2})
    check("Fable 5.1 캐시읽기 단가", PRICES["claude-fable-5-1"][2], 0.25)
    for mid in ("claude-fable-5-2", "claude-fable-5-2[1m]"):   # 입력 · 1h 쓰기 · 캐시 읽기 · 출력 · 5m 쓰기 — pricing 표 그대로
        check("단가 Fable 5.2 " + mid, price_for(mid), (8.0, 16.0, 0.2, 40.0, 10.0))
    check("단가 sonnet-5-5·haiku-5-5 등록", (price_for("claude-sonnet-5-5"), price_for("claude-haiku-5-5")),
          ((2.0, 4.0, 0.1, 10.0, 2.5), (0.1, 0.2, 0.01, 0.5, 0.125)))
    sa = TranscriptAgg()
    sa._accumulate("claude-opus-5-5", "main", {}, {"cache_creation_input_tokens": 100, "cache_creation": {
        "ephemeral_5m_input_tokens": 40, "ephemeral_1h_input_tokens": 60}}, None, None)
    sc = sa.by_model[("claude-opus-5-5", "main")]
    check("캐시 쓰기 5m·1h 분리 계산", (sc["cache_w_5m"], sc["cache_w_1h"], sc["cache_w_assumed_1h"], sc["cache_w_warn"], sc["cost_micro"]),
          (40, 60, 0, 0, 680))   # 40×$5 + 60×$8 (per MTok) = $680e-6
    opus = PRICES["claude-opus-5-5"]
    def _cw(total, split):
        usage = {"cache_creation_input_tokens": total}
        if split is not None:
            usage["cache_creation"] = split
        cost, assumed, warn = call_cost(opus, usage)
        return int(round(cost * 1e6)), assumed, warn
    check("캐시 쓰기 breakdown 없음·0·부분·불일치", [
        _cw(100, None),                                                              # 옛 기록: 전부 1h
        _cw(100, {"ephemeral_5m_input_tokens": 40}),                                 # 1h 키 누락: 모자란 60 은 1h
        _cw(0, {"ephemeral_5m_input_tokens": 0, "ephemeral_1h_input_tokens": 0}),    # 명시적 0
        _cw(100, {"ephemeral_5m_input_tokens": 30, "ephemeral_1h_input_tokens": 50}),  # 합 부족: 20 은 1h
        _cw(100, {"ephemeral_5m_input_tokens": 60, "ephemeral_1h_input_tokens": 60}),  # 초과합: 분해 그대로
    ], [(800, 100, 0), (680, 60, 1), (0, 0, 0), (710, 20, 1), (780, 0, 1)])
    adv_dir = tempfile.mkdtemp(prefix="fz-telemetry-advisor-")
    adv_path = os.path.join(adv_dir, "s.jsonl")
    it = [{"type": "message", "input_tokens": 5}, {"type": "advisor_message", "model": "claude-fable-5-1",
          "input_tokens": 1000, "cache_read_input_tokens": 0, "output_tokens": 10}]
    rows = [   # r1: 요청 1의 세 줄 — iterations 반복 · 호출 블록은 두 번째 줄(message.id 중복으로 usage 가 건너뛰어지는 줄)
        {"type": "assistant", "timestamp": "2026-11-06T00:00:01Z", "requestId": "r1", "message": {"id": "m1", "model": "claude-opus-5-5",
         "usage": {"input_tokens": 5, "iterations": it}, "content": [{"type": "thinking", "thinking": ""}]}},
        {"type": "assistant", "timestamp": "2026-11-06T00:00:02Z", "requestId": "r1", "message": {"id": "m1", "model": "claude-opus-5-5",
         "usage": {"input_tokens": 5, "iterations": it}, "content": [{"type": "server_tool_use", "id": "srv1", "name": "advisor", "input": {}}]}},
        {"type": "assistant", "timestamp": "2026-11-06T00:00:03Z", "requestId": "r1", "message": {"id": "m1", "model": "claude-opus-5-5",
         "usage": {"input_tokens": 5, "iterations": it}, "content": [{"type": "advisor_tool_result", "tool_use_id": "srv1", "content": {}}]}},
        # requestId 없음 → message.id m2 로 폴백
        {"type": "assistant", "timestamp": "2026-11-06T00:00:04Z", "message": {"id": "m2", "model": "claude-opus-5-5",
         "usage": {"input_tokens": 5, "iterations": it}, "content": [{"type": "server_tool_use", "id": "srv2", "name": "advisor", "input": {}}]}},
        # m3: 호출은 있는데 iterations 가 없다(usage 미측정 1)
        {"type": "assistant", "timestamp": "2026-11-06T00:00:05Z", "message": {"id": "m3", "model": "claude-opus-5-5",
         "usage": {"input_tokens": 5}, "content": [{"type": "server_tool_use", "id": "srv3", "name": "advisor", "input": {}}]}},
    ]
    with open(adv_path, "w") as handle:
        handle.write("\n".join(json.dumps(r) for r in rows) + "\n")
    aa = TranscriptAgg()
    aa.add_file(adv_path, parse_ts("2026-11-05T00:00:00Z"), parse_ts("2026-11-07T00:00:00Z"))
    ad = advisor_summary(aa)
    fb = ad["by_model"].get("claude-fable-5-1", {})
    check("advisor iterations 집계·요청 id 중복 제거", (ad["usage_observed"], fb.get("calls"), fb.get("input"), fb.get("cost_micro")),
          (2, 2, 2000, 21000))   # r1·m2 각 1회 · 1000×$10 + 10×$50 = $10500e-6 씩
    check("advisor 호출 수=server_tool_use id", (ad["calls"], ad["results"]), (3, 1))
    check("advisor id 폴백·usage 미측정", (sorted(aa.adv_iters), ad["usage_missing"]), (["m2", "r1"], 1))
    import shutil as _sh
    _sh.rmtree(adv_dir, ignore_errors=True)

    base = tempfile.mkdtemp(prefix="fz-telemetry-selftest-")
    projects_root, findings_dir = _write_selftest_tree(base)
    runs_root = os.path.join(base, "runs")
    os.makedirs(os.path.join(runs_root, "p1", "open"), exist_ok=True)
    with open(os.path.join(runs_root, "p1", "runs.jsonl"), "w") as handle:   # 행 2 · 깨진 줄 1 · 모르는 schema 1
        handle.write(json.dumps({"schema": 1, "run_id": "r1", "attempt": 1, "skill": "fz-plan", "mode": "light", "status": "completed",
                                 "started_at": "2026-08-01T00:00:00Z", "ended_at": "2026-08-01T00:10:00Z"}) + "\n")
        handle.write(json.dumps({"schema": 1, "run_id": "r1", "attempt": 2, "skill": "fz-plan", "mode": "light", "status": "interrupted",
                                 "started_at": "2026-08-02T00:00:00Z", "ended_at": None}) + "\n")
        handle.write("{깨진 줄\n")
        handle.write(json.dumps({"schema": 99, "run_id": "r9", "attempt": 1, "skill": "fz-plan", "mode": "light", "status": "completed",
                                 "started_at": "2026-08-01T00:00:00Z"}) + "\n")
    for marker in ("aaaaaaaaaaaa.1.json", "bbbbbbbbbbbb.1.json"):   # 열린 표지 2 — bbbb 는 24시간 넘게 열린 것
        with open(os.path.join(runs_root, "p1", "open", marker), "w") as handle:
            handle.write("{}")
    stale_epoch = parse_day("2026-08-01").timestamp()
    os.utime(os.path.join(runs_root, "p1", "open", "bbbbbbbbbbbb.1.json"), (stale_epoch, stale_epoch))
    args = argparse.Namespace(
        since="2026-07-24",
        until="2026-09-06",
        until_exclusive="2026-09-07",
        projects_root=projects_root,
        findings_dir=findings_dir,
        plugin_root=os.path.join(base, "no-such-plugin"),
        telemetry_dir=os.path.join(base, "telemetry"),
        runs_root=runs_root,
        out=os.path.join(base, "telemetry", "reports", "out.md"),
        json=False,
    )
    rc = run_report(args)
    check("run_report exit", rc, 0)
    with open(args.out, encoding="utf-8") as fh:
        md148 = fh.read()
    # F-148 배선 — 사용 0 행 · 경로 열은 --plugin-root 의 스킬에서 온다(스킬 없는 루트면 경로 붙은 사용 0 행이 없다)
    check("r3-f148-routes-follow-plugin-root", ("| auto | 0 |" in md148, "| manual-only | 0 (" in md148), (False, False))

    since = parse_day(args.since)
    until = parse_day(args.until) + datetime.timedelta(days=1)
    agg = collect_transcripts(projects_root, since, until)
    check("dedup+기간+합성 제외 후 메시지 1건", agg.n_msgs, 1)
    check("워크플로 호출 — 같은 블록 id 반복은 1건", agg.wf_calls.get("code-pair"), 1)
    check("워크플로 호출 — 같은 message.id 의 다른 블록도 센다", agg.wf_calls.get("peer-review"), 1)
    check("wf_id→이름 해석", agg.wf_id_to_name.get("wf_aaaaaaaa-bbb"), "code-pair")
    wf_rows, unknown = collect_journals(projects_root, since, until, agg.wf_id_to_name)
    check("journal 이름 join", "code-pair" in wf_rows, True)
    check("issues 합", wf_rows["code-pair"]["issues"], 2)
    check("overturn — top-level refuted + 중첩 refute", wf_rows["code-pair"]["overturn"], 2)
    check("uphold — 중첩 agree + uphold", wf_rows["code-pair"]["uphold"], 2)
    check("adjust — 중첩 adjust", wf_rows["code-pair"]["adjust"], 1)
    check("stage_verdicts — counter 스테이지 키 보존", wf_rows["code-pair"]["stage_verdicts"].get("counter", {}).get("overturn"), 2)
    check("stage_verdicts — cross 스테이지 adjust", wf_rows["code-pair"]["stage_verdicts"].get("cross", {}).get("adjust"), 1)
    check("adjustments", wf_rows["code-pair"]["adjustments"], 2)
    check("count_verdicts 단위", count_verdicts({"a": [{"refuted": False}, {"verdict": "false_positive"}], "verdict": "issues"}), (1, 1, 0))
    check("additions", wf_rows["code-pair"]["additions"], 3)   # 교차 additions 2 + peer-review counter missedIssues 1
    check("wall-time 10분", round(wf_rows["code-pair"]["walls"][0] / 60.0), 10)
    # wall 은 agent 기록의 timestamp 로 잰다 — mtime 은 파일에 마지막으로 쓴 시각뿐이라 첫 에이전트가 돈 구간이 빠진다
    wall_root = tempfile.mkdtemp(prefix="fz-telemetry-wall-")
    wall_dirs = {}
    for key in ("two", "one", "none", "long"):
        wall_dirs[key] = os.path.join(wall_root, key)
        os.makedirs(wall_dirs[key])
    _write_selftest_agent(wall_dirs["two"], "agent-w1.jsonl", ["2026-08-01T00:00:00Z", "2026-08-01T00:05:00Z"])
    _write_selftest_agent(wall_dirs["two"], "agent-w2.jsonl", ["2026-08-01T00:05:00Z", "2026-08-01T00:10:00Z"])
    for name in ("agent-w1.jsonl", "agent-w2.jsonl"):
        os.utime(os.path.join(wall_dirs["two"], name), (1785000000, 1785000000))
    _write_selftest_agent(wall_dirs["one"], "agent-w1.jsonl", ["2026-08-01T00:00:00Z", "2026-08-01T00:01:00Z", "2026-08-01T00:03:00Z"])
    for name, epoch in (("agent-w1.jsonl", 1785000000), ("agent-w2.jsonl", 1785000600)):
        with open(os.path.join(wall_dirs["none"], name), "w") as handle:
            handle.write("{}\n")
        os.utime(os.path.join(wall_dirs["none"], name), (epoch, epoch))
    _write_selftest_agent(wall_dirs["long"], "agent-w1.jsonl", ["2026-08-01T00:00:00Z", "2026-08-01T00:07:00Z"],
                          last_size=WALL_TAIL_BYTES + 4096)
    check("wall — agent 기록 시각 차(mtime 아님)", _wall_seconds(wall_dirs["two"]), 600.0)
    check("wall — agent 1개면 그 기록의 첫~끝 구간", _wall_seconds(wall_dirs["one"]), 180.0)
    check("wall — 기록 시각 있는 agent 가 없으면 None", _wall_seconds(wall_dirs["none"]), None)
    check("wall — 끝 줄이 꼬리 창보다 길어도 끝 기록 시각을 읽는다", _wall_seconds(wall_dirs["long"]), 420.0)
    _sh.rmtree(wall_root, ignore_errors=True)
    check("미매치 형태 1종", list(unknown), [("yyy", "zzz")])
    findings = collect_findings(findings_dir, since, until)
    check("findings 2건", findings["n"], 2)
    if os.geteuid() != 0:                  # root 는 권한 0 파일도 읽는다
        locked = os.path.join(findings_dir, "F-004-locked.md")
        with open(locked, "w") as handle:
            handle.write("---\nid: F-004\ndate: 2026-08-01\n---\n")
        os.chmod(locked, 0)
        try:
            locked_run = collect_findings(findings_dir, since, until)
        finally:
            os.chmod(locked, 0o644)
            os.remove(locked)
        check("읽기 실패 = 미측정(frontmatter 없음과 섞지 않는다)",
              (len(locked_run["unreadable"]), locked_run["skipped_no_frontmatter"]), (1, findings["skipped_no_frontmatter"]))
    check("detector user", findings["detector"]["user"], 1)
    check("detector 첫 토큰만", findings["detector"]["gpt"], 1)
    check("stage 리스트 분해", findings["stage"]["discover"], 1)
    check("harness_verdict 읽기", findings["verdict"]["caught"], 1)
    check("harness_verdict 추정", findings["verdict"]["missed(추정)"], 1)
    check("주석 섞인 값 정리", _read_frontmatter(os.path.join(findings_dir, "F-003-z.md"))["class"], "hole")
    with tempfile.TemporaryDirectory() as d_fm:   # F-847 ④ ⑥ — 한 칸 주석 · 짝이 아닌 양끝 따옴표 · 빈 값(공용 판독)
        p_fm = os.path.join(d_fm, "F-099-q.md")
        with open(p_fm, "w", encoding="utf-8") as fh:
            fh.write('---\nclass: hole # 메모\ntitle: "A" 와 "B"\nstatus:\n---\n')
        check("값 규칙 — 한 칸 주석 · 짝 아닌 따옴표 · 빈 값", _read_frontmatter(p_fm), {"class": "hole", "title": '"A" 와 "B"', "status": ""})
    check("창 안 axis", (findings["axis"]["tool"], findings["axis"]["-"]), (1, 1))
    backlog, outflow = findings["backlog"], findings["outflow"]
    check("스냅샷은 창 밖도 센다", backlog["n"], 3)
    check("묶음 가중(1+3+1)", backlog["weighted"], 5)
    check("60일+ 와 그 axis", (backlog["age"]["60+"], backlog["axis_age60"]["review"]), (1, 1))
    check("재발 간선 · 뿌리", (backlog["recurs_edges"], backlog["recurs_roots"]["F-001"]), (1, 1))
    check("d1-owner-split — 대기열 귀속별(owner 없음 = plugin · 합 = 대기)", (dict(backlog["owner"]), sum(backlog["owner"].values())),
          ({OWNER_DEFAULT: 2, "wave-kit": 1}, backlog["n"]))
    check("archive axis(없으면 -)", (outflow["archived"], outflow["axis"]["works"], outflow["axis"]["-"]), (2, 1, 1))
    check("APPLIED 세 형식 처리 값(4열 applied · expired 포함)", dict(outflow["kind"]), {"applied": 2, "closes": 1, "works": 1, "expired": 1})
    check("창 안 처리 값 · 날짜 없는 행", (dict(outflow["kind_in_window"]), outflow["undated_rows"]), ({"applied": 2, "works": 1, "expired": 1}, 1))
    unset = collect_findings("", since, until)
    check("빈 경로 = 미설정(현재 폴더를 훑지 않는다)", (unset["total_files"], unset["enumeration_error"][:3], unset["outflow"]["archived"]), (0, "미설정", 0))
    gone = collect_findings(os.path.join(base, "없는-폴더"), since, until)
    check("열거 실패 = 미측정 표시", gone["enumeration_error"] is not None and gone["outflow"]["error"] is not None, True)
    static_rows, static_err = collect_static_load(args.plugin_root)
    check("정적 부하 n/a", static_rows == {} and static_err is not None, True)
    runs = collect_runs(runs_root, since, until)
    check("실행 기록 — 읽은 행 2 · 못 읽은 행 2(깨진 줄 · schema 99)", (len(runs["rows"]), runs["unreadable"]), (2, 2))
    check("실행 기록 — 열린 표지 2 · 24시간 넘은 것 1", (runs["open"], runs["open_stale"]), (2, 1))
    check("실행 기록 — 스킬·모드 묶음 · wall 은 완료 행만", summarize_runs(runs)["by_skill_mode"],
          [{"skill": "fz-plan", "mode": "light", "n": 2, "completed": 1, "interrupted": 1, "failed": 0, "wall_median_min": 10.0}])
    lost = {"rows": [{"skill": "fz-fix", "mode": "unknown", "status": "completed", "started_at": "2026-08-01T00:00:00Z", "ended_at": "2026-08-01T00:00:00Z"}],
            "unreadable": 0, "open": 0, "open_stale": 0}
    check("실행 기록 — 시작을 모르는 행(mode unknown)은 완료로 세되 wall 은 n/a(0분이 아니다)",
          [(g["completed"], g["wall_median_min"]) for g in summarize_runs(lost)["by_skill_mode"]], [(1, None)])
    late = collect_runs(runs_root, parse_day("2026-08-02"), until)
    check("실행 기록 — 기간 밖 행은 빠지고 못 읽은 행 · 열린 표지는 그대로 센다", (len(late["rows"]), late["unreadable"], late["open"]), (1, 2, 2))
    sized = [{"mode": "light", "status": "completed", "plan_steps": 2, "plan_files": 3},
             {"mode": "light", "status": "interrupted", "plan_steps": 5, "plan_files": 7},
             {"mode": "full", "status": "failed", "plan_steps": 10, "plan_files": 20},
             {"mode": "full", "status": "completed"},                                        # 칸 없음 — 미측정
             {"mode": "light", "status": "completed", "plan_steps": True, "plan_files": 1}]   # bool 은 정수가 아니다 — 미측정
    ts = summarize_task_size(sized)
    check("일의 크기 — 모드별 분포 · Step 구간별 완료 · 중단 · 실패 · 칸 없는 행은 미측정",
          (ts["measured"], ts["unmeasured"], [(m["mode"], m["n"], m["steps_median"], m["steps_max"], m["files_max"]) for m in ts["by_mode"]],
           [(b["bucket"], b["n"], b["completed"], b["interrupted"], b["failed"]) for b in ts["by_size"]]),
          (3, 2, [("full", 1, 10, 10, 20), ("light", 2, 3.5, 5, 7)],
           [("Step 0-3", 1, 1, 0, 0), ("Step 4-8", 1, 0, 1, 0), ("Step 9+", 1, 0, 0, 1)]))
    # 결과 신호 · 후속 수정 — 사건 파일 있는 폴더 A · 옛 원장 폴더 B
    oa, ob = os.path.join(base, "oc-a"), os.path.join(base, "oc-b")
    for d in (oa, ob):
        os.makedirs(os.path.join(d, "gates"))
    open(os.path.join(oa, "gates", "plan.md"), "w").write("# Gates\n\n- [ ] G9: x\n  EVIDENCE: pending\nABANDON: G9 범위 밖\n")
    open(os.path.join(ob, "gates", "plan.md"), "w").write("# Gates\n\n- [ ] G1: x\n  EVIDENCE: pending; demoted\nABANDON: G2 범위 밖\n")
    ev = lambda i, t, gate, at, sid=None, res=None: json.dumps(dict({"schema": 1, "id": i * 32, "type": t, "ledger": "l1", "gate": gate,
                                                                     "kind": "step", "contract": "k1", "at": at},
                                                                    **({"session": sid} if sid else {}), **({"result": res} if res else {})))
    open(os.path.join(oa, "gates", GATE_EVENTS_FILE), "w").write("\n".join([
        ev("a", "check", "G1", "2026-11-01T10:30:00Z", "s1", "PASS"),
        ev("b", "check", "G2", "2026-11-01T10:40:00Z", "s1", "FAIL"),
        ev("c", "check", "G2", "2026-11-01T10:50:00Z", "s1", "PASS"),
        ev("c", "check", "G2", "2026-11-01T10:50:00Z", "s1", "PASS"),            # 같은 ID 두 줄 — 한 번만
        ev("d", "demote", "G1", "2026-11-05T10:30:00Z", "s2"),                    # 끝 없는 중단 행(다음 시도 전까지 열림)에 귀속
        ev("e", "check", "G3", "2026-11-05T13:30:00Z", None, "PASS"),             # 세션 없음 · 두 실행이 덮음 — 귀속 불가
        ev("f", "check", "G4", "2026-11-05T13:30:00Z", "s3", "PASS"),             # 같은 시각이어도 세션이 하나로 좁힌다
        "not json"]) + "\n")
    row = lambda rid, att, skill, sid, st, en, status, wd: {"run_id": rid, "attempt": att, "skill": skill, "mode": "light", "session_id": sid,
                                                           "started_at": st, "ended_at": en, "status": status, "work_dir": wd}
    oc_rows = [row("c1", 1, "fz-code", "s1", "2026-11-01T10:00:00Z", "2026-11-01T12:00:00Z", "completed", oa),
               row("f1", 1, "fz-fix", "s2", "2026-11-05T10:00:00Z", None, "interrupted", oa),
               row("f1", 2, "fz-fix", "s2", "2026-11-05T13:00:00Z", "2026-11-05T14:00:00Z", "completed", oa),   # 중단 뒤 재시도 — 후속 아님
               row("v1", 1, "fz-review", "s3", "2026-11-05T13:15:00Z", "2026-11-05T13:45:00Z", "completed", oa),
               row("c1", 2, "fz-code", "s1", "2026-11-30T10:00:00Z", "2026-11-30T11:00:00Z", "completed", oa),  # 14일 밖
               row("c2", 1, "fz-code", "s4", "2026-12-01T10:00:00Z", "2026-12-05T10:00:00Z", "completed", ob)]  # 창 안 끝남
    oc = summarize_outcomes(oc_rows, oc_rows, now=_run_ts("2026-12-09T00:00:00Z"))
    check("결과 신호 — 첫 시도 통과 2/3 · 강등 1 · 사건 있는 폴더 1 · 옛 원장 1",
          (oc["first_pass"], oc["gates"], oc["demoted"], oc["dirs_events"], oc["dirs_legacy"]), (2, 3, 1, 1, 1))
    check("사건 ID 중복 제거 — 같은 ID 두 줄은 한 번(정상 재시도는 다른 ID 라 G2 는 FAIL 이 첫 시도)", oc["duplicate_ids"], 1)
    check("귀속 후보 둘이면 귀속 불가 — 세션 없는 사건이 두 실행 구간에 걸친다", oc["unattributed"], 1)
    check("포기는 원장 상태 — 폴더마다 ABANDON 줄(사건 파일 유무와 무관)", oc["abandoned"], 2)
    check("옛 원장 미측정 — 사건 파일 없는 원장은 첫 시도를 역산하지 않고 강등 흔적만", (oc["legacy_demoted"], oc["gates"]), (1, 3))
    fu = oc["followup"]
    check("후속 수정 — 완료 구현 뒤 14일 안 새 수정 1 · 14일 밖 제외 · 창 안 끝난 시작점 따로",
          (fu["starts"], fu["with_followup"], fu["followups"], fu["open_window"]), (1, 1, 1, 2))   # 창 안 끝남 = 11-30 의 둘째 시도 · c2
    check("재시도 제외 — 중단 뒤 같은 실행의 다음 시도는 후속으로 세지 않는다(세면 2)", fu["followups"], 1)
    check("결과 신호 — 기간 밖 실행에 귀속된 사건은 세지 않는다",
          summarize_outcomes(oc_rows[3:], oc_rows, now=_run_ts("2026-12-09T00:00:00Z"))["gates"], 1)
    check("결과 신호 — 실행 기록 없음은 미측정 한 줄(0 표를 찍지 않는다)",
          (render_outcome_section(None)[2].startswith("실행 기록 없음"), any("| 0 / 0 |" in ln for ln in render_outcome_section(None))), (True, False))
    oc_c = os.path.join(base, "oc-c")
    os.makedirs(os.path.join(oc_c, "gates"))
    open(os.path.join(oc_c, "gates", GATE_EVENTS_FILE), "w").write("\n".join([
        ev("p", "check", "G7", "2026-11-03T10:30:00Z", None, "FAIL"),     # 두 실행이 덮어 귀속 불가 — 그래도 이것이 첫 시도다
        ev("q", "check", "G7", "2026-11-03T10:45:00Z", "x1", "PASS")]) + "\n")
    rows_c = [row("rx", 1, "fz-code", "x1", "2026-11-03T10:00:00Z", "2026-11-03T11:00:00Z", "completed", oc_c),
              row("ry", 1, "fz-plan", "x2", "2026-11-03T10:00:00Z", "2026-11-03T11:00:00Z", "completed", oc_c)]
    occ = summarize_outcomes(rows_c, rows_c, now=_run_ts("2026-12-09T00:00:00Z"))
    check("결과 신호 — 귀속하지 못한 첫 시도 뒤의 통과는 첫 시도 통과로 세지 않는다",
          (occ["first_pass"], occ["gates"], occ["first_unattributed"]), (0, 0, 1))
    check("결과 신호 — 리포트 §11 · 되돌림은 잴 수 없다는 머리말", ("## 11. 결과 신호" in "\n".join(render_outcome_section(oc)),
                                                         "되돌림(revert)은 이 자료로 잴 수 없다" in "\n".join(render_outcome_section(oc))), (True, True))
    no_runs = collect_runs(os.path.join(base, "없는-runs"))
    check("실행 기록 — 루트 없음 = 0행 · 열린 표지 0", (no_runs["rows"], no_runs["open"]), ([], 0))
    # Harness 판정(experiment-log.md §5.4) — A 는 10회 이슈 0 · B 는 10회 이슈 있음 · C 는 9회(경계 바로 아래) · 다른 스킬의 같은 이름 A 는 따로
    found3 = {"gpt_unique_findings": 1, "claude_unique_findings": 2, "convergent_findings": 3, "total_findings": 6}
    h_rows = [{"skill": "fz-review", "gate_issues": dict({"A": 0, "B": i % 2}, **({"C": 0} if i < 9 else {})), "findings": found3}
              for i in range(10)]
    h_rows += [{"skill": "fz-review"},                                                            # 칸 없는 행 — 미기록
               {"skill": "fz-plan", "gate_issues": {"A": 4}},
               {"skill": "fz-review", "gate_issues": {"A": -1}},                                  # 음수
               {"skill": "fz-review", "gate_issues": {"A": True}},                                # bool
               {"skill": "fz-review", "findings": dict(found3, total_findings=7)}]                # total ≠ 합
    harness = summarize_harness(h_rows)
    check("Harness — Gate 별 실행 · 이슈 · 판정(10회 0건 · 10회 있음 · 9회 · 다른 스킬)",
          [(g["skill"], g["gate"], g["runs"], g["issues"], g["verdict"]) for g in harness["gates"]],
          [("fz-plan", "A", 1, 4, "preliminary"), ("fz-review", "A", 10, 0, "neutral-candidate"),
           ("fz-review", "B", 10, 5, "load-bearing"), ("fz-review", "C", 9, 0, "preliminary")])
    check("Harness — findings 합은 적은 행만 · 깨진 칸은 malformed", (harness["findings"], harness["malformed"]),
          ({"runs": 10, "gpt_unique_findings": 10, "claude_unique_findings": 20, "convergent_findings": 30, "total_findings": 60}, 3))
    alias_h = summarize_harness([{"skill": "fz-review", "gate_issues": {n: 1}} for n in ("Default-Deny", "Default-Deny violation")])
    check("Harness — 갈라진 이름은 한 게이트로 센다", [(g["gate"], g["runs"], g["issues"]) for g in alias_h["gates"]],
          [("Default-Deny violation", 2, 2)])
    empty_h = summarize_harness([{"skill": "fz-review"}])
    check("Harness — 기록 없음은 0 이 아니라 None", (empty_h["gates"], empty_h["findings"]),
          ([], {"runs": 0, "gpt_unique_findings": None, "claude_unique_findings": None, "convergent_findings": None, "total_findings": None}))
    check("Harness — 판정 경계(9 · 10)", [harness_verdict(9, 0), harness_verdict(10, 0), harness_verdict(10, 1)],
          ["preliminary", "neutral-candidate", "load-bearing"])
    cov_rows = [{"skill": "fz-review", "gate_issues": {"G": 0}}, {"skill": "fz-review", "gate_issues": {"G": None, "H": 2}},
                {"skill": "fz-peer-review"}, {"skill": "fz-review"}, {"skill": "fz-plan", "gate_issues": {"G": 1}}]
    cov = summarize_harness(cov_rows, "2027-01-31")
    check("기록 덮임 — 리뷰 계열 행 중 Gate 칸을 적은 행(미실행 null 도 기록 · 칸 없음은 미기록 · 리뷰 밖 스킬은 분모 밖)",
          (cov["coverage"], [(g["skill"], g["gate"], g["runs"], g["unrun"]) for g in cov["gates"]]),
          ({"review_rows": 4, "with_gates": 2}, [("fz-plan", "G", 1, 0), ("fz-review", "G", 1, 1), ("fz-review", "H", 1, 0)]))
    cov_md = "\n".join(render_harness_section(cov))
    check("출처 보류 표기 — 기계 출처가 없는 리뷰 경로(fz-peer-review)는 출처 보류 · 있는 경로는 출처를 적는다",
          ("Gate 칸 출처 fz-peer-review: 출처 보류" in cov_md, "Gate 칸 출처 fz-review: 작업 폴더 review/self-review.md" in cov_md,
           "기록 덮임: 2 / 4 행 (50%)" in cov_md), (True, True, True))
    check("보류 재검토일 — preliminary Gate 에 가이드 신호 표의 재검토일 · 판정 난 Gate 는 -",
          ([g["review_date"] for g in cov["gates"]], "| fz-review | G | 1 | 0 | preliminary | 1 | 2027-01-31 |" in cov_md,
           summarize_harness(h_rows, "2027-01-31")["gates"][1]["review_date"]), (["2027-01-31"] * 3, True, None))
    no_due = summarize_harness(cov_rows, None)
    guide = os.path.join(base, "guide-root")
    os.makedirs(os.path.join(guide, "guides"))
    open(os.path.join(guide, "guides", "harness-engineering.md"), "w").write(
        "| 신호 | 출처 | 쓰는 결정 | 기준선 | 재검토 |\n|---|---|---|---|---|\n| 게이트 기록 덮임 | x | y | z | 2027-01-31 |\n")
    guide_no = os.path.join(base, "guide-root-no")
    os.makedirs(os.path.join(guide_no, "guides"))
    open(os.path.join(guide_no, "guides", "harness-engineering.md"), "w").write("| 게이트 기록 덮임 | x | y | z | 소유자가 정함 |\n")
    guide_bad = os.path.join(base, "guide-root-bad")
    os.makedirs(os.path.join(guide_bad, "guides"))
    open(os.path.join(guide_bad, "guides", "harness-engineering.md"), "w").write("| 게이트 기록 덮임 | x | y | z | 2027-02-30 |\n")
    check("보류 날짜 없음 — 가이드 표에 날짜가 없거나 달력에 없는 날이거나 가이드가 없으면 None · 리포트는 '날짜 없음'",
          (harness_review_date(guide), harness_review_date(guide_no), harness_review_date(os.path.join(base, "없음")), harness_review_date(guide_bad),
           "| fz-review | H | 1 | 2 | preliminary | 0 | 날짜 없음 |" in "\n".join(render_harness_section(no_due))),
          ("2027-01-31", None, None, None, True))
    check("정지 질문 유형 — 정본 머리표 넷(범위 확인 · 크기 정지 · 범위 이탈 · 마찰 정지)을 유형으로 가르고 변형 머리표는 그 밖",
          [question_type({"header": h}) for h in ("범위 확인", "크기 정지", "범위 이탈", "마찰 정지", "크기정지", " 크기 정지 ")],
          ["scope", "size_stop", "scope_exit", "friction", "other", "size_stop"])
    sq = {"by_type": {t: {"calls": c} for t, c in zip(QUESTION_TYPES, (1, 1, 0, 2, 3, 1, 4, 9))}}
    check("범위 안 크기 정지 — 크기 정지(범위 안)와 범위 이탈을 따로 세고 세션 기록이 없으면 n/a",
          (stop_rule_counts(sq, []), stop_rule_counts({"by_type": None}, None)),
          ({"scope": 2, "size_stop": 3, "scope_exit": 1, "friction": 4, "fix_to_code": 0},
           {"scope": None, "size_stop": None, "scope_exit": None, "friction": None, "fix_to_code": None}))
    ft = [{"session_id": "a", "skill": "fz-fix", "started_at": "2026-08-01T10:00:00Z"},
          {"session_id": "a", "skill": "fz-code", "started_at": "2026-08-01T11:00:00Z"},
          {"session_id": "b", "skill": "fz-code", "started_at": "2026-08-01T09:00:00Z"},
          {"session_id": "b", "skill": "fz-fix", "started_at": "2026-08-01T10:00:00Z"},
          {"session_id": "c", "skill": "fz-fix", "started_at": "2026-08-01T10:00:00Z"},
          {"session_id": "d", "skill": "fz-code", "started_at": "2026-08-01T11:00:00Z"},
          {"skill": "fz-fix", "started_at": "2026-08-01T10:00:00Z"}, {"skill": "fz-code", "started_at": "2026-08-01T11:00:00Z"}]
    check("수정에서 구현으로 전환 — 같은 세션에서 fz-fix 다음 fz-code 만(역순 · 다른 세션 · 세션 없는 행은 세지 않는다)", fix_to_code(ft), 1)

    # --json 경로도 실제로 실행한다 — 한 번도 안 돈 직렬화는 검증된 것이 아니다.
    args_json = argparse.Namespace(**vars(args))
    args_json.json = True
    args_json.out = os.path.join(base, "telemetry", "reports", "out.json")
    check("run_report --json exit", run_report(args_json), 0)
    with open(args_json.out) as handle:
        payload = json.load(handle)
    check("JSON 왕복 — 워크플로 항목", payload["workflows"][0]["workflow"], "code-pair")
    check("JSON 왕복 — 미매치 형태", payload["unknown_result_shapes"][0]["keys"], ["yyy", "zzz"])
    check("JSON 모델 행 unpriced 필드(등록 모델=False)", payload["models"][0].get("unpriced"), False)
    check("JSON unpriced_models 필드(fixture=없음)", payload.get("unpriced_models"), {})
    md = render_markdown(dict(payload, unpriced_models={"claude-unknown-9": 2}))
    # F-312 — fz 감사 표에 호스트 프로젝트 · 다른 플러그인 · 미귀속이 섞이지 않는다. 뺀 것은 머리에 숫자로 남는다
    bs = collections.defaultdict(collections.Counter)
    for n, m in (("fz:fz-code", 10), ("fz-review", 2), ("shop:create-order", 5), ("koreanizer", 3), ("-", 7)):
        bs[n]["msgs"] = m
    names312, sc312 = skill_scope(bs)
    names312_all, _ = skill_scope(bs, True)
    check("f312-host-skill-excluded", (sorted(names312), sorted(names312_all)),
          (["fz-review", "fz:fz-code"], ["-", "fz-review", "fz:fz-code", "koreanizer", "shop:create-order"]))
    head312 = [ln for ln in render_markdown(dict(payload, skill_scope=sc312)).split("\n") if ln.startswith("범위:")]
    check("f312-excluded-count-header",
          (sc312["included_msgs"] + sc312["excluded_msgs"] + sc312["unattributed_msgs"] == sc312["total_msgs"] == 27, len(head312),
           bool(head312) and "제외(호스트 · 다른 플러그인) 2 스킬 · 8 메시지 (예: shop:create-order · koreanizer)" in head312[0]
           and "미귀속 `-` 7 메시지 — 합 27 = 전체 27" in head312[0]),
          (True, 1, True))
    check("단가 미등록 경고 줄", "단가 미등록 모델: claude-unknown-9×2" in md, True)
    check("단가 미등록 없으면 경고 줄 없음", "단가 미등록 모델" in render_markdown(payload), False)
    check("d1-owner-split-rendered — 대기열 스냅샷에 귀속 줄", "귀속(`owner` · 없으면 plugin): plugin 2 · wave-kit 1 — 합 3 = 대기 3" in md, True)
    check("JSON 왕복 — 분모", payload["denominators"]["assistant_messages"], 1)
    check("JSON 왕복 — 실행 기록 n · unreadable · open", (payload["runs"]["n"], payload["runs"]["unreadable"], payload["runs"]["open"]), (2, 2, 2))
    check("JSON 왕복 — harness(칸 없는 실행 기록 = Gate 0 · findings None)",
          (payload["harness"]["gates"], payload["harness"]["findings"]["runs"], payload["harness"]["findings"]["total_findings"]),
          ([], 0, None))
    md_h = render_markdown(dict(payload, harness=harness))
    check("리포트 §8 — 판정 행 · 깨진 칸 줄", ("| fz-review | A | 10 | 0 | neutral-candidate |" in md_h,
                                        "형식이 깨진 Harness 칸 3" in md_h), (True, True))

    with open(args.out) as handle:
        text = handle.read()
    check("리포트에 §3 표 존재", "## 3. 워크플로별 실행과 스테이지 기여도" in text, True)
    check("리포트에 §7 실행 기록", "## 7. 실행 기록" in text, True)
    check("리포트 §7 — 열린 채 남은 시도", "열린 채 남은 시도 2(그중 24시간 넘은 것 1)" in text, True)
    check("일의 크기 — 리포트 §7b 절과 미측정 줄(크기 칸 없는 실행 기록 2행)", ("### 7b. 일의 크기" in text, "크기 칸이 없는 행(미측정) 2 " in text),
          (True, True))
    check("리포트에 §8 Gate 기여도 · 기록 없음", ("## 8. Gate 기여도 (Harness Metrics)" in text, "| - | - | 0 | n/a | 기록 없음 |" in text),
          (True, True))
    check("리포트에 0건 경고 문구 없음(분모>0)", "측정 실패를 먼저 의심하라" in text, False)
    check("모델에게 지시하는 문장 0", ("반드시 " in text) or ("하라." in text), False)

    # 트랙 D 배출 신호(S2) — 루트 정규화 · recurs_of 사슬 · 원장 미등재 · live 우선 · 계수 규칙 불변
    import tempfile as _tf
    with _tf.TemporaryDirectory() as td:
        reg = os.path.join(td, "reg")

        def put(folder, fid, day, cls, extra=""):
            os.makedirs(os.path.join(reg, folder), exist_ok=True)
            with open(os.path.join(reg, folder, "%s-x.md" % fid), "w", encoding="utf-8") as h:
                h.write("---\nid: %s\ndate: %s\nfailure_class: %s\nstatus: open\n%s---\n\n# %s\n" % (fid, day, cls, extra, fid))

        for row in (("entries", "F-101", "2026-10-01", "reg-a"), ("entries", "F-102", "2026-10-02", "reg-a"),
                    ("entries", "F-103", "2026-10-01", "unreg-b"), ("entries", "F-104", "2026-10-03", "unreg-b"),
                    ("entries", "F-105", "2026-10-04", "same-day"), ("entries", "F-106", "2026-10-04", "same-day"),
                    ("entries", "F-107", "2026-10-05", "chain-x", "recurs_of: F-101\n"),
                    ("entries", "F-108", "2026-10-06", "live-c"), ("entries", "F-109", "2026-10-07", "live-c"),
                    (".archive", "F-108", "2026-09-01", "zombie-z"), (".archive", "F-110", "2026-09-02", "zombie-z")):
            put(*row)
        ent = os.path.join(reg, "entries")
        check("findings-dir-registry-root-normalized", (normalize_findings_dir(reg)[0], normalize_findings_dir(ent)),
              (ent, (ent, None)))
        tdd = _collect_track_d(ent)
        check("track-d-recurs-chain-listed", [(c["id"], c["class"], c["target_class"]) for c in tdd["chain_mismatch"]],
              [("F-107", "chain-x", "reg-a")])
        ledger = os.path.join(td, "ledger.md")
        with open(ledger, "w", encoding="utf-8") as h:
            h.write("# 원장\n\n### D-1: reg-a (트랙 D 관측 #1)\n\n- 관측 #1: **F-101**\n\n### 배출 기록\n\n- F-103 은 산문 언급이다\n")
        unreg, why = track_d_unregistered(ent, ledger)
        check("track-d-unregistered-listed", (sorted(c["class"] for c in unreg), why), (["live-c", "unreg-b"], None))
        live_c = next((c for c in tdd["candidates"] if c["class"] == "live-c"), None)
        check("track-d-live-wins-over-archive",
              (live_c and [(m["id"], m["archived"]) for m in live_c["members"]], any(c["class"] == "zombie-z" for c in tdd["candidates"])),
              ([("F-108", False), ("F-109", False)], False))
        check("track-d-count-rule-unchanged", sorted((c["class"], c["days"]) for c in tdd["candidates"]),
              [("live-c", 2), ("reg-a", 2), ("unreg-b", 2)])
        # 재관측 절 관측일(ISSUE-004) — 엔트리 1 + 다른 날 재관측 절 1 = 관측일 2 · 같은 날 절은 1 · 펜스 안 절은 세지 않는다
        put("entries", "F-111", "2026-10-08", "reobs-one", "")
        with open(os.path.join(ent, "F-111-x.md"), "a", encoding="utf-8") as h:
            h.write("\n## 재관측 2 — 다시 봤다 (2026-10-09 · 별개 세션)\n\n- x\n")
        put("entries", "F-112", "2026-10-08", "reobs-same-day", "")
        with open(os.path.join(ent, "F-112-x.md"), "a", encoding="utf-8") as h:
            h.write("\n## 재관측 2026-10-08\n\n- 같은 날\n")
        put("entries", "F-113", "2026-10-08", "reobs-fenced", "")
        with open(os.path.join(ent, "F-113-x.md"), "a", encoding="utf-8") as h:
            # 네 백틱 펜스 안에 세 백틱 예시 — 안쪽 ``` 는 펜스를 닫지 않는다
            h.write("\n```\n## 재관측 2026-10-09\n```\n\n````markdown\n```\n## 재관측 2026-10-10\n```\n## 재관측 2026-10-11\n````\n")
        put("entries", "F-114", "2026-10-08", "reobs-inline-tick", "")   # F-847 ③ — 인라인 ```코드``` 줄은 울타리를 열지 않는다
        with open(os.path.join(ent, "F-114-x.md"), "a", encoding="utf-8") as h:
            h.write("\n```cfg``` 는 인라인 코드다 — 울타리가 아니다\n\n## 재관측 2 (2026-10-09)\n")
        got = {c["class"]: c["days"] for c in _collect_track_d(ent)["candidates"]}
        check("track-d-reobs-section-adds-day — 절 날짜 = 관측일 · 같은 날 · 펜스 안은 더하지 않는다 · 인라인 백틱 뒤 절은 센다",
              (got.get("reobs-one"), got.get("reobs-same-day"), got.get("reobs-fenced"), got.get("reobs-inline-tick")), (2, None, None, 2))
        for fid in ("F-111", "F-112", "F-113", "F-114"):
            os.remove(os.path.join(ent, "%s-x.md" % fid))
        # 달력에 없는 날짜(ISSUE-1241) — 재관측 절 · frontmatter date 어느 쪽이든 관측일로 세지 않고 미측정으로 알린다
        put("entries", "F-114", "2026-10-08", "reobs-bad-day", "")
        with open(os.path.join(ent, "F-114-x.md"), "a", encoding="utf-8") as h:
            h.write("\n## 재관측 2026-11-31\n\n- 없는 날\n")
        put("entries", "F-115", "2026-11-31", "date-bad-day", "")
        with open(os.path.join(ent, "F-115-x.md"), "a", encoding="utf-8") as h:
            h.write("\n## 재관측 2026-12-01\n\n- 있는 날\n")
        put("entries", "F-116", "2026-10-08", "reobs-long-token", "")
        with open(os.path.join(ent, "F-116-x.md"), "a", encoding="utf-8") as h:
            h.write("\n## 재관측 2026-11-301\n\n- 긴 토큰\n\n## 재관측 12026-11-30\n\n- 앞이 긴 토큰\n")
        tdb = _collect_track_d(ent)
        got = {c["class"]: c["days"] for c in tdb["candidates"]}
        check("track-d-invalid-day-not-counted — 없는 날 · 긴 숫자 토큰은 관측일이 아니고 미측정으로 남는다",
              (got.get("reobs-bad-day"), got.get("date-bad-day"), got.get("reobs-long-token"),
               any("F-114" in u and "2026-11-31" in u for u in tdb["unmeasured"]),
               any("F-115" in u and "date: 2026-11-31" in u for u in tdb["unmeasured"]),
               any("F-116" in u and "2026-11-301" in u and "12026-11-30" in u for u in tdb["unmeasured"])),
              (None, None, None, True, True, True))
        for fid in ("F-114", "F-115", "F-116"):
            os.remove(os.path.join(ent, "%s-x.md" % fid))
        # D1 — owner 를 단 판과 지운 판: 귀속 칸만 다르고 트랙 D 후보(failure_class · 관측일 · 구성원) · 재발 간선 · 뿌리는 같다
        def cut(o):
            return (sorted((c["class"], c["days"], sorted(m["id"] for m in c["members"])) for c in o["track_d"]["candidates"]),
                    o["backlog"]["recurs_edges"], dict(o["backlog"]["recurs_roots"]), o["backlog"]["n"])
        span = (parse_day("2026-09-01"), parse_day("2026-11-01"))
        bare = collect_findings(ent, *span)
        put("entries", "F-107", "2026-10-05", "chain-x", "recurs_of: F-101\nowner: wave-kit\n")
        put("entries", "F-102", "2026-10-02", "reg-a", "owner: wave-kit\n")
        owned = collect_findings(ent, *span)
        check("d1-owner-split-keeps-recurrence — owner 는 귀속 칸만 바꾼다(트랙 D 후보 · 재발 계수 불변 · 합 = 대기)",
              (cut(owned) == cut(bare), dict(bare["backlog"]["owner"]), dict(owned["backlog"]["owner"])),
              (True, {OWNER_DEFAULT: 9}, {OWNER_DEFAULT: 7, "wave-kit": 2}))

    # S4 — 처분 값 applied-outside(고칠 곳이 CLAUDE.md · 메모리라 사용자가 반영) · eject 처분 종류와 배출 머리 교차
    # F-1001 — 네 자리 번호. F-100 과 F-1000 을 함께 둔다 — 앞 세 자리만 읽으면 둘이 한 구성원으로 접힌다
    with tempfile.TemporaryDirectory() as t:
        for fid, day, cls, extra in (("F-100", "2026-10-01", "four-a", ""), ("F-1000", "2026-10-02", "four-a", ""),
                                     ("F-1001", "2026-10-03", "four-b", "recurs_of: F-1000\n")):
            with open(os.path.join(t, fid + "-x.md"), "w", encoding="utf-8") as h:
                h.write("---\nid: %s\ndate: %s\nfailure_class: %s\n%s---\n# x\n" % (fid, day, cls, extra))
        td4 = _collect_track_d(t)
        check("f1001-four-digit-members", ([[m["id"] for m in c["members"]] for c in td4["candidates"]], td4["related"]),
              ([["F-100", "F-1000"]], [{"id": "F-1001", "recurs_of": "F-1000"}]))
        check("f1001-four-digit-ledger-ids", ledger_track_d_ids("# 원장\n\n### D-1: x\n\n- 관측 **F-1001** · F-100\n"), {"F-1001", "F-100"})

    with tempfile.TemporaryDirectory() as t:
        window_o = (parse_day("2026-10-01"), parse_day("2026-11-01"))

        def applied_rows(kinds):
            with open(os.path.join(t, "APPLIED.md"), "w", encoding="utf-8") as h:
                h.write("# APPLIED\n\n" + "".join("| 2026-10-%02d | F-%03d-x | 근거 | %s — 수동 처분(--dispose) |\n" % (i + 2, 301 + i, k)
                                                  for i, k in enumerate(kinds)))
            return _collect_outflow(t, *window_o)

        flow = applied_rows(["applied-outside"])
        check("outflow-applied-outside — 4열 `applied-outside — …` 행은 제 이름으로 센다 · applied 0(접두 매칭 순서)",
              (dict(flow["kind"]), dict(flow["kind_in_window"]), flow["kind"].get("applied", 0)),
              ({"applied-outside": 1}, {"applied-outside": 1}, 0))
        kinds = ()
        try:
            import importlib.util
            sys.dont_write_bytecode = True   # 형제 모듈을 읽어도 플러그인 트리에 __pycache__ 를 남기지 않는다
            spec = importlib.util.spec_from_file_location(
                "fz_findings_eject", os.path.join(os.path.dirname(os.path.realpath(__file__)), "eject_findings.py"))
            eject = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(eject)
            kinds = tuple(eject.DISPOSE_KINDS)
        except (ImportError, OSError, AttributeError, SyntaxError) as e:
            print("eject_findings.py 읽기 실패 — %s: %s" % (type(e).__name__, e))
        flow = applied_rows(kinds)
        check("outflow-dispose-kinds-cross — eject DISPOSE_KINDS 값마다 그 값으로 시작하는 넷째 칸 행이 그 값 자체로 분류된다",
              (len(kinds) > 0, dict(flow["kind"])), (True, {k: 1 for k in kinds}))

    # S5 — finding class 분포(entry_class) · cost 첫 토막 합(하네스 마찰 분) — 고정 창 2026-10-01 ~ 2026-10-31
    window_c = (parse_day("2026-10-01"), parse_day("2026-11-01"))

    def entry_tree(root, rows):
        """rows = [(id, date, 추가 frontmatter 줄)] → <root>/entries/F-NNN-x.md"""
        ent = os.path.join(root, "entries")
        os.makedirs(ent, exist_ok=True)
        for fid, day, extra in rows:
            with open(os.path.join(ent, "%s-x.md" % fid), "w", encoding="utf-8") as h:
                h.write("---\nid: %s\ndate: %s\nstatus: open\n%s---\n\n# %s\n" % (fid, day, extra, fid))
        return ent

    def cost_groups(found):
        return {(g["owner"], g["gap_type"], g["unit"]): (g["sum"], g["n"]) for g in found["cost"]["groups"]}

    with tempfile.TemporaryDirectory() as t:
        got = collect_findings(entry_tree(t, [
            ("F-201", "2026-10-02", "class: drag\n"), ("F-202", "2026-10-03", "class: affordance\n"),
            ("F-203", "2026-10-04", "class: obsolescence\n"), ("F-204", "2026-10-05", "class: 추가\n"),
            ("F-205", "2026-10-06", "class: hole\n"), ("F-206", "2026-09-01", "class: drag\n"),   # F-206 창 밖 — 대기열에만
            ("F-207", "2026-10-07", "")]), *window_c)
        check("findings-class-counts-alias — 새 class 셋 · 옛 `추가`→affordance · 창 밖 제외 · 대기열은 전체",
              (dict(got["entry_class"]), dict(got["backlog"]["entry_class"])),
              ({"drag": 1, "affordance": 2, "obsolescence": 1, "hole": 1, "-": 1},
               {"drag": 2, "affordance": 2, "obsolescence": 1, "hole": 1, "-": 1}))
    with tempfile.TemporaryDirectory() as t:
        got = collect_findings(entry_tree(t, [
            ("F-211", "2026-10-02", "cost: 12분 · 3턴 @ wf_a\n"), ("F-212", "2026-10-03", "cost: 90초\n"),
            ("F-213", "2026-10-04", "cost: 30초 @ wf_b\n"), ("F-214", "2026-10-05", "cost: 1.5분\n"),
            ("F-215", "2026-10-06", "cost: 2턴 @ wf_c\n"), ("F-216", "2026-10-07", "cost: 4K토큰\n"),
            ("F-217", "2026-09-15", "cost: 100분\n")]), *window_c)   # F-217 창 밖 — 합에 들지 않는다
        check("findings-cost-units — 단위별 합 · 분 · 초 섞임 · harness_minutes = 분 + 초/60(턴 · K토큰은 섞지 않는다) · 창 밖 제외",
              (cost_groups(got), got["cost"]["harness_minutes"], got["cost"]["unparsed"]),
              ({("plugin", "-", "분"): (13.5, 2), ("plugin", "-", "초"): (120, 2), ("plugin", "-", "턴"): (2, 1),
                ("plugin", "-", "K토큰"): (4, 1)}, 15.5, 0))
    with tempfile.TemporaryDirectory() as t:
        same = "owner: user-claude-md\ngap_type: overcost\n"
        got = collect_findings(entry_tree(t, [
            ("F-221", "2026-10-02", same + "cost: 7분 @ run 2871 / S3\n"),
            ("F-222", "2026-10-03", same + "cost: 7분 @  run 2871   /  S3\n"),   # 공백만 다른 같은 포인터
            ("F-223", "2026-10-04", same + "cost: 7분\n"), ("F-224", "2026-10-05", same + "cost: 7분\n")]), *window_c)
        check("findings-cost-pointer-dedupe — 같은 포인터 · 같은 귀속 · 같은 값은 한 번 · 포인터 없는 cost 는 엔트리마다",
              (cost_groups(got), got["cost"]["conflicts"], got["cost"]["harness_minutes"]),
              ({("user-claude-md", "overcost", "분"): (21, 3)}, [], 21))
    with tempfile.TemporaryDirectory() as t:
        by_owner = collect_findings(entry_tree(os.path.join(t, "owner"), [
            ("F-230", "2026-10-02", "cost: 많음 @ wf_x\n"),                    # 첫 토막을 못 읽은 행은 대표가 아니다
            ("F-231", "2026-10-03", "owner: memory\ncost: 5분 @ wf_x\n"), ("F-232", "2026-10-04", "cost: 5분 @ wf_x\n")]), *window_c)
        by_value = collect_findings(entry_tree(os.path.join(t, "value"), [
            ("F-241", "2026-10-02", "cost: 5분 @ wf_y\n"), ("F-242", "2026-10-03", "cost: 6분 @ wf_y\n")]), *window_c)
        check("findings-cost-conflict — 같은 포인터 다른 owner → 충돌 1 · 같은 포인터 다른 값 → 충돌 1 · 대표(첫 토막 읽은 첫 파일)만 합",
              (by_owner["cost"]["conflicts"], cost_groups(by_owner), by_value["cost"]["conflicts"], cost_groups(by_value)),
              ([{"pointer": "wf_x", "ids": ["F-231", "F-232"]}], {("memory", "-", "분"): (5, 1)},
               [{"pointer": "wf_y", "ids": ["F-241", "F-242"]}], {("plugin", "-", "분"): (5, 1)}))
    with tempfile.TemporaryDirectory() as t:
        got = collect_findings(entry_tree(t, [
            ("F-251", "2026-10-02", "cost: 미측정 — 행마다 다르다\n"), ("F-252", "2026-10-03", "cost: 10 minutes @ wf_z\n"),
            ("F-253", "2026-10-04", ""), ("F-254", "2026-10-05", "cost:\n"), ("F-255", "2026-10-06", "cost: 3분\n")]), *window_c)
        check("findings-cost-unparsed — 못 읽은 cost 는 unparsed(합에 0 으로 들지 않는다) · cost 없음 · 빈 칸은 unparsed 아님",
              (got["cost"]["unparsed"], cost_groups(got), got["cost"]["harness_minutes"]), (2, {("plugin", "-", "분"): (3, 1)}, 3))
    with tempfile.TemporaryDirectory() as t:
        got = collect_findings(entry_tree(t, [
            ("F-261", "2026-10-02", "cost: 4분\n"), ("F-262", "2026-10-03", "owner: cc\ngap_type: serial\ncost: 6분\n"),
            ("F-263", "2026-10-04", "gap_type: overcost\ncost: 1회\n")]), *window_c)
        check("findings-cost-owner-default — owner 없음 → plugin · gap_type 없음 → `-`",
              cost_groups(got), {("plugin", "-", "분"): (4, 1), ("plugin", "overcost", "회"): (1, 1), ("cc", "serial", "분"): (6, 1)})
    with tempfile.TemporaryDirectory() as t:
        got = collect_findings(entry_tree(t, [
            ("F-280", "", "cost: 9분 @ wf_u\n"), ("F-281", "2026-10-02", "cost: 4분 @ wf_u\n"),
            ("F-282", "2026-10-03", "cost: %s분\n" % ("9" * 400)), ("F-283", "2026-10-04", "cost: 1234567890분\n"),
            ("F-284", "2026-10-05", "class: obsolescence  # 메모\n"), ("F-285", "2026-10-06", "class: # 메모\n")]), *window_c)
        check("findings-cost-undated-overflow — date 없는 cost 는 창 합 밖 · 같은 포인터의 날짜 있는 cost 가 대표 · 정수부 10자리 이상은 unparsed"
              " · class 는 `#` 앞까지",
              (cost_groups(got), got["cost"]["conflicts"], got["cost"]["undated"], got["cost"]["unparsed"],
               got["entry_class"].get("obsolescence"), got["entry_class"].get("-")),
              ({("plugin", "-", "분"): (4, 1)}, [], 1, 2, 1, 5))
    with tempfile.TemporaryDirectory() as t:
        got = collect_findings(entry_tree(t, [
            ("F-290", "2026-02-30", "cost: 7분 @ wf_v\n"), ("F-291", "2026-10-02", 'class: "obsolescence" # 메모\n')]), *window_c)
        with open(os.path.join(t, "APPLIED.md"), "w", encoding="utf-8") as h:
            h.write("# APPLIED\n\n| 2026-02-30 | F-292-x | 근거 | applied — 수동 |\n")
        flow = _collect_outflow(t, *window_c)
        check("findings-bad-calendar-date — 달력에 없는 date 는 날짜 없음으로 센다(리포트가 멈추지 않는다 · F-843) · class 따옴표는 벗긴다",
              (got["backlog"]["age"].get("(date 없음)"), got["cost"]["undated"], got["entry_class"].get("obsolescence"), flow["undated_rows"]),
              (1, 1, 1, 1))
    if os.geteuid() != 0:   # root 는 권한 0 폴더도 읽는다 — 이 경우를 만들 수 없다
        with tempfile.TemporaryDirectory() as t:
            reg, ent = os.path.join(t, "reg"), os.path.join(t, "reg", "entries")
            os.makedirs(ent)
            with open(os.path.join(ent, "F-001-x.md"), "w", encoding="utf-8") as h:
                h.write("---\nid: F-001\ndate: 2026-10-02\nstatus: open\n---\n")
            os.chmod(ent, 0)
            try:
                path, note = normalize_findings_dir(reg)
                err = collect_findings(path, *window_c)["enumeration_error"]
            finally:
                os.chmod(ent, 0o700)
            check("findings-dir-root-entries-unreadable — entries/ 를 못 읽으면 entries/ 를 넘겨 열거 실패(미측정)로 낸다 · 루트를 열어 0 을 쓰지 않는다(F-844)",
                  (path, note is not None, err is not None), (ent, True, True))
    # 실제 리포트 생성 경로(main → run_report) — JSON findings.entry_class · findings.cost · Markdown 두 줄 · 기존 대기열 · 재발 키 불변
    import contextlib
    import io
    with tempfile.TemporaryDirectory() as t:
        ent = entry_tree(t, [
            ("F-271", "2026-10-02", "class: drag\nowner: user-claude-md\ngap_type: overcost\ncost: 12분 @ wf_r\n"),
            ("F-272", "2026-10-03", "class: 추가\ncost: 30초 @ wf_r\nrecurs_of: F-271\n"),   # 같은 포인터 다른 귀속 · 값 → 충돌
            ("F-273", "2026-10-04", "class: obsolescence\ncost: 90초\n"), ("F-274", "2026-10-05", "cost: 약 3분\n"),
            ("F-275", "2026-09-01", "class: hole\ncost: 50분\n")])
        cli = ["--findings-dir", ent, "--projects-root", os.path.join(t, "proj"), "--plugin-root", os.path.join(t, "no-plugin"),
               "--telemetry-dir", os.path.join(t, "telemetry"), "--runs-root", os.path.join(t, "runs"),
               "--since", "2026-10-01", "--until", "2026-10-31"]
        with contextlib.redirect_stdout(io.StringIO()):
            codes = (main(cli + ["--json", "--out", os.path.join(t, "r.json")]), main(cli + ["--out", os.path.join(t, "r.md")]))
        with open(os.path.join(t, "r.json"), encoding="utf-8") as h:
            fj = json.load(h)["findings"]
        with open(os.path.join(t, "r.md"), encoding="utf-8") as h:
            md_lines = h.read().split("\n")
        check("findings-report-json-md — 실제 리포트의 JSON entry_class · cost · Markdown 두 줄 · 기존 대기열 · 재발 키 불변",
              (codes, fj["entry_class"], fj["backlog"]["entry_class"],
               fj["cost"], sorted(fj["backlog"]),
               (fj["backlog"]["recurs_edges"], fj["backlog"]["recurs_roots"], fj["backlog"]["owner"], fj["n"]),
               "class 분포(`entry_class` · 옛 `추가` = affordance): 창 안 - 1 · affordance 1 · drag 1 · obsolescence 1"
               " — 대기열 - 1 · affordance 1 · drag 1 · hole 1 · obsolescence 1" in md_lines,
               "하네스 마찰 분 13.5(`cost` 첫 토막 · 분 + 초÷60 · 같은 실행 포인터는 한 번) · 포인터 충돌 1 · 못 읽은 cost 1" in md_lines,
               "cost 묶음(owner/gap_type/단위 합(건수)): plugin/-/초 90(1) · user-claude-md/overcost/분 12(1)" in md_lines),
              ((0, 0), {"drag": 1, "affordance": 1, "obsolescence": 1, "-": 1},
               {"drag": 1, "affordance": 1, "obsolescence": 1, "-": 1, "hole": 1},
               {"groups": [{"owner": "plugin", "gap_type": "-", "unit": "초", "sum": 90, "n": 1},
                           {"owner": "user-claude-md", "gap_type": "overcost", "unit": "분", "sum": 12, "n": 1}],
                "harness_minutes": 13.5, "conflicts": [{"pointer": "wf_r", "ids": ["F-271", "F-272"]}], "unparsed": 1, "undated": 0},
               ["age", "axis", "axis_age60", "entry_class", "n", "owner", "recurs_edges", "recurs_roots", "weighted"],
               (1, {"F-271": 1}, {"user-claude-md": 1, OWNER_DEFAULT: 4}, 4), True, True, True))
        miss = [os.path.join(t, "no-entries") if x == ent else x for x in cli]
        main(miss + ["--out", os.path.join(t, "miss.md")])
        with open(os.path.join(t, "miss.md"), encoding="utf-8") as h:
            miss_lines = h.read().split("\n")
        check("findings-md-unmeasured — 레지스트리를 못 읽으면 class · cost 줄은 미측정(0 분 · 0 건으로 쓰지 않는다)",
              (any(ln.startswith("class 분포 · cost: 미측정") for ln in miss_lines), any(ln.startswith("하네스 마찰 분") for ln in miss_lines)),
              (True, False))

    # F-148 — 도달 경로 열 · auto 가 아닌 경로의 0 은 미사용 판정 불가
    with tempfile.TemporaryDirectory() as t:
        for name, head in (("a", ""), ("b", "disable-model-invocation: true\n"), ("c", "user-invocable: false\n"), ("d", "")):
            os.makedirs(os.path.join(t, "skills", name))
            with open(os.path.join(t, "skills", name, "SKILL.md"), "w", encoding="utf-8") as fh:
                fh.write("---\nname: %s\n%s---\n본문\n" % (name, head))
        os.makedirs(os.path.join(t, "agents"))
        with open(os.path.join(t, "agents", "x.md"), "w", encoding="utf-8") as fh:
            fh.write("---\nname: x\nskills:\n  - d\n---\n본문\n")
        routes = skill_routes(t)
        base = {"output": 0, "thinking_pct": None, "cache_read": 0, "latency_median_s": None, "latency_p90_s": None, "worker_pct": None, "effort": {}}
        rows = [dict(base, skill=n, msgs=m, route=routes.get(n)) for n, m in (("a", 0), ("b", 0), ("c", 3))]
        tbl = {ln.split(" | ")[0].lstrip("| "): ln for ln in skill_table_lines(rows)[2:]}
        check("r3-f148-route-annotated — 사용 표에 도달 경로 열 · manual-only · agent-preload 의 0 은 미사용 판정 불가로 적는다",
              (routes, "| auto | 0 |" in tbl["a"], "| manual-only | 0 (이 경로의 0 — 미사용 판정 불가) |" in tbl["b"], "| agent-preload | 3 |" in tbl["c"]),
              ({"a": "auto", "b": "manual-only", "c": "agent-preload", "d": "agent-preload"}, True, True, True))
    # F-847 — 머리 값은 공용 판독(fz_readers.frontmatter) — 따옴표 · 주석을 걷고, 닫히지 않은 머리는 머리가 아니다
    with tempfile.TemporaryDirectory() as t:
        for name, doc in (("q", '---\nname: q\ndisable-model-invocation: "true"  # 수동 전용\n---\n'), ("u", "---\nname: u\nuser-invocable: false\n")):
            os.makedirs(os.path.join(t, "skills", name))
            with open(os.path.join(t, "skills", name, "SKILL.md"), "w", encoding="utf-8") as fh:
                fh.write(doc)
        check("f847-route-shared-frontmatter — 따옴표 · 주석 값 · 닫히지 않은 머리", skill_routes(t), {"q": "manual-only", "u": "auto"})

    # F-598 — 명명 산출물 생산률. s1 = 섞인 폴더 · s2 = 실행 기록 없음 · s3 = work_dir 없음 + 사라진 폴더 · s4 = 대조 없는 0% · s5 = 폴더 2
    import contextlib
    import io
    with tempfile.TemporaryDirectory() as t:
        specs = {"s1": "스크립트가 쓴다 `${WORK_DIR}/gen/stamp.json` · 보고서 {WORK_DIR}/out/report-{light|deep}.md\n"
                       "사전 캐싱 {WORK_DIR}/cache/pre.md · [--risks {WORK_DIR}/code/step-N.md]...\n"
                       "폴더 {WORK_DIR}/evidence/ · {WORK_DIR}/review · 아무 파일 {WORK_DIR}/*.md\n",
                 "s2": "{WORK_DIR}/only.md\n", "s3": "{WORK_DIR}/x.md\n", "s4": "{WORK_DIR}/never.md\n",
                 "s5": "{WORK_DIR}/a.md · {WORK_DIR}/b.md\n"}
        for name, body in specs.items():
            os.makedirs(os.path.join(t, "skills", name))
            with open(os.path.join(t, "skills", name, "SKILL.md"), "w", encoding="utf-8") as fh:
                fh.write("---\nname: %s\n---\n%s" % (name, body))
        wd = os.path.join(t, "wd")
        files = {"A": ["gen/stamp.json", "out/report-light.md"], "B": ["gen/stamp.json", "out/report-deep.md"],
                 "C": ["gen/stamp.json", "code/step-3.md"], "D": ["gen/stamp.json"],
                 "E": ["gen/stamp.json", "cache/pre.md"],           # E 는 완료 행이 없다 — 여기 pre.md 는 세지 않는다
                 "F": [], "G": [], "H": [], "I": ["a.md"], "J": []}
        for folder, names in files.items():
            os.makedirs(os.path.join(wd, folder))
            for rel in names:
                os.makedirs(os.path.dirname(os.path.join(wd, folder, rel)), exist_ok=True)
                open(os.path.join(wd, folder, rel), "w").close()
        plan = [("s1", "A", "interrupted"), ("s1", "A", "completed"), ("s1", "B", "completed"), ("s1", "C", "completed"),
                ("s1", "D", "completed"), ("s1", "E", "interrupted"), ("s3", None, "completed"), ("s3", "gone", "completed"),
                ("s4", "F", "completed"), ("s4", "G", "completed"), ("s4", "H", "completed"),
                ("s5", "I", "completed"), ("s5", "J", "completed")]
        runs_dir = os.path.join(t, "runs", "p1")
        os.makedirs(runs_dir)
        with open(os.path.join(runs_dir, "runs.jsonl"), "w", encoding="utf-8") as fh:
            for i, (skill, folder, status) in enumerate(plan):
                fh.write(json.dumps({"schema": 1, "run_id": "r%d" % i, "attempt": 1, "skill": skill, "mode": "light", "status": status,
                                     "started_at": "2026-08-10T00:00:00Z", "work_dir": os.path.join(wd, folder) if folder else None}) + "\n")
        rates = collect_artifact_rates(collect_runs(os.path.join(t, "runs"))["rows"], t)
        by = {s["skill"]: s for s in rates["skills"]}
        cut = {s: {p["path"]: (p["produced"], p["rate"], p["verdict"]) for p in by[s]["paths"]} for s in by}
        check("f598-artifact-extract — `{…}` · 홀로 선 대문자 = 와일드카드 · 폴더와 이름 전체 와일드카드는 뺀다",
              named_artifacts(t)["s1"], ["cache/pre.md", "code/step-*.md", "gen/stamp.json", "out/report-*.md"])
        check("f598-artifact-rate-mixed — 있는 폴더 · 없는 폴더가 섞인 생산률(분모 = 완료 폴더 · 같은 폴더 두 시도는 1 · 미완료 폴더는 밖)",
              (cut["s1"], by["s1"]["folders"], by["s1"]["not_completed"]),
              ({"cache/pre.md": (0, 0.0, "FAIL"), "code/step-*.md": (1, 25.0, "ok"), "gen/stamp.json": (4, 100.0, "ok"),
                "out/report-*.md": (2, 50.0, "ok")}, 4, 1))
        check("f598-artifact-positive-control — 스크립트가 늘 만드는 파일은 100% 이고 그 스킬의 대조로 잡힌다",
              (cut["s1"]["gen/stamp.json"][1], by["s1"]["control"]), (100.0, "gen/stamp.json"))
        s3_lines = [ln for ln in render_artifact_section(rates) if ln.startswith("| s3 |")]
        check("f598-artifact-unmeasured — 실행 기록 없음 · work_dir 없음 · 사라진 폴더는 0% 가 아니라 미측정",
              ("s2" in rates["unmeasured_skills"], (by["s3"]["folders"], by["s3"]["no_work_dir"], by["s3"]["gone"]), cut["s3"],
               s3_lines, "s2" in by),
              (True, (0, 1, 1), {"x.md": (None, None, "unmeasured")}, ["| s3 | `x.md` | n/a | 0 | n/a | 미측정 |"], False))
        check("f598-artifact-zero-needs-control — 대조 없는 0%% 는 미판정 · 폴더 %d 미만의 0%% 는 판정 보류" % ARTIFACT_FAIL_MIN_FOLDERS,
              (cut["s4"], cut["s5"], rates["fails"]),
              ({"never.md": (0, 0.0, "no-control")}, {"b.md": (0, 0.0, "preliminary"), "a.md": (1, 50.0, "ok")}, [("s1", "cache/pre.md")]))
        # F-598 도구 축 — 선언 도구 호출률(워커 3 · Read 셋 다 · Grep 0) · 기간 밖 워커 · 선언 밖 도구 · sweep 기록 기간 합
        os.makedirs(os.path.join(t, "agents"))
        with open(os.path.join(t, "agents", "lens.md"), "w", encoding="utf-8") as fh:
            fh.write("---\nname: lens\ntools: Read, Grep, mcp__plugin_context7_context7__query-docs, mcp__context7__query-docs\n---\n")
        wfd = os.path.join(t, "proj", "-p", "sess", "subagents", "workflows", "wf_x")
        os.makedirs(wfd)
        def worker(i, tools_, when):
            base = os.path.join(wfd, "agent-w%d" % i)
            with open(base + ".meta.json", "w", encoding="utf-8") as fh:
                json.dump({"agentType": "fz:lens"}, fh)
            with open(base + ".jsonl", "w", encoding="utf-8") as fh:
                fh.write(json.dumps({"type": "assistant", "message": {"content": [{"type": "tool_use", "name": n, "input": {}} for n in tools_]}}) + "\n")
            os.utime(base + ".jsonl", (when, when))
        aug = parse_day("2026-08-10").timestamp()
        for i, tl in enumerate((["Read", "mcp__context7__query-docs"], ["Read", "Bash"], ["Read"])):
            worker(i, tl, aug)
        worker(9, ["Grep"], parse_day("2026-09-10").timestamp())   # 기간 밖 — 세지 않는다
        with open(os.path.join(t, "runs", "mcp-sweep.jsonl"), "w", encoding="utf-8") as fh:
            fh.write(json.dumps({"at": "2026-08-11T00:00:00Z", "summary": {"used": 2, "suspect": 1, "undecided": 0}}) + "\n"
                     + json.dumps({"at": "2026-09-11T00:00:00Z", "summary": {"used": 5, "suspect": 4, "undecided": 1}}) + "\n")
        tr = collect_tool_rates(os.path.join(t, "proj"), t, parse_day("2026-08-01"), parse_day("2026-09-01"))
        sw = sweep_summary(os.path.join(t, "runs"), parse_day("2026-08-01"), parse_day("2026-09-01"))
        check("f598-tool-rate-declared-calls — 종류별 선언 도구 호출 워커 수(두 이름 하나로) · 워커 3 이상 미호출 선언 도구 · 기간 밖 · 선언 밖 제외 · sweep 기간 합",
              (tr["per"]["fz:lens"]["workers"], tr["per"]["fz:lens"]["called"], tr["unused"], sw["records"], sw["suspect"],
               sweep_summary(os.path.join(t, "없는-runs"), parse_day("2026-08-01"), parse_day("2026-09-01"))),
              (3, {"Read": 3, "mcp__context7__query-docs": 1}, [("fz:lens", "Grep", 3)], 1, 1, None))
        window = ["--artifact-rate", "--plugin-root", t, "--projects-root", os.path.join(t, "proj"), "--since", "2026-08-01", "--until", "2026-08-31"]
        with contextlib.redirect_stdout(io.StringIO()) as out:
            codes = (main(window + ["--runs-root", os.path.join(t, "runs")]),
                     main(window + ["--runs-root", os.path.join(t, "없는-runs")]))
        check("f598-artifact-rate-mode-exit — CLI --artifact-rate: FAIL 있음 1 · 잰 폴더 0 은 2(통과 아님) · 도구 · sweep 줄",
              (codes, "ARTIFACT_RATE_FAIL 1" in out.getvalue(), "ARTIFACT_RATE_UNRUN" in out.getvalue(),
               "안 부른 선언 도구 1 — fz:lens:Grep" in out.getvalue(), "MCP_SWEEP 기록 1 · 의심 1" in out.getvalue(), "MCP_SWEEP 기록 없음" in out.getvalue()),
              ((1, 2), True, True, True, True, True))

    # 9b 확장 — Lead 심볼 호출 · 결과 종류 · 서버별 수 · 영향 스캔 차이율 · 호출 유무 대조(탐색)
    with tempfile.TemporaryDirectory() as t:
        lp = os.path.join(t, "projects", "-l")
        os.makedirs(lp)
        ts = lambda hms: "2026-08-10T%sZ" % hms
        use = lambda hms, cid, name, sid="ls1", **x: dict({"type": "assistant", "timestamp": ts(hms), "sessionId": sid, "message": {
            "id": "m-" + cid, "content": [{"type": "tool_use", "id": cid, "name": name, "input": {}}]}}, **x)
        res = lambda hms, cid, body, sid="ls1": {"type": "user", "timestamp": ts(hms), "sessionId": sid, "message": {
            "content": [{"type": "tool_result", "tool_use_id": cid, "content": [{"type": "text", "text": body}]}]}}
        S = "mcp__plugin_fz_serena__"
        lines = [use("10:05:00", "c1", S + "find_symbol"), res("10:05:30", "c1", '[{"name": "X"}]'),
                 use("10:06:00", "c2", S + "find_referencing_symbols"), res("10:06:30", "c2", "[]"),
                 use("10:07:00", "c3", S + "get_symbols_overview"), res("10:07:30", "c3", "Error executing tool: boom"),
                 use("10:08:00", "c4", S + "find_symbol"),                                                  # 결과 없음 — 판독 불가
                 use("10:09:00", "c5", "mcp__codegraph__codegraph_explore"), res("10:09:30", "c5", "x"),
                 use("10:10:00", "c6", S + "activate_project"), res("10:10:30", "c6", "ok"),                # 준비 호출 — 심볼 호출 아님
                 use("10:11:00", "c7", S + "find_symbol", isSidechain=True),                               # 워커 줄 — 워커 점검 몫
                 use("12:00:00", "c8", S + "find_symbol"), res("12:00:30", "c8", "[1]")]                    # 실행 창 밖 — 귀속 불가
        with open(os.path.join(lp, "ls1.jsonl"), "w", encoding="utf-8") as fh:
            fh.write("\n".join(json.dumps(x, ensure_ascii=False) for x in lines) + "\n")
        with open(os.path.join(lp, "ls2.jsonl"), "w", encoding="utf-8") as fh:
            fh.write(json.dumps({"type": "user", "timestamp": ts("10:01:00"), "sessionId": "ls2", "message": {"content": "x"}}) + "\n")
        wd_a = os.path.join(t, "wd-a")
        os.makedirs(os.path.join(wd_a, "evidence"))
        open(os.path.join(wd_a, "evidence", "tools.md"), "w").write("Serena: active /x @abc1234 (languages: python) · 꼬리\n")
        open(os.path.join(wd_a, "evidence", "impact-scan.md"), "w").write(
            "| 심볼 | 글자 검색 | 심볼 도구 | 글자 검색에만 | 심볼 도구에만 |\n|---|---|---|---|---|\n| `Foo` | 3 | 3 | 0 | 0 |\n| `Bar` | 2 | 4 | 0 | 2 |\n")
        row = lambda rid, sid, wd: {"run_id": rid, "attempt": 1, "skill": "fz-plan", "mode": "light", "session_id": sid, "status": "completed",
                                    "started_at": ts("10:00:00"), "ended_at": ts("11:00:00"), "plan_steps": 3, "work_dir": wd}
        su_rows = [row("a", "ls1", wd_a), row("b", "ls2", os.path.join(t, "wd-b")), row("c", None, os.path.join(t, "wd-c"))]
        sagg = collect_transcripts(os.path.join(t, "projects"), parse_day("2026-08-01"), parse_day("2026-09-01"))
        su = summarize_symbol_use(sagg, su_rows, su_rows)
        check("Lead 심볼 호출 — 실행 창 안 메인 줄의 심볼 읽기 호출만(워커 줄 · 준비 호출 제외) · 실행 귀속 · 호출 있는 실행 1/3",
              (su["lead_symbol_calls"], su["runs_with_symbol"], su["runs"], su["unattributed"]), (5, 1, 3, 1))
        check("심볼 호출 결과 분류 — 성공 · 빈 결과(빈 JSON) · 오류(Serena 오류 머리말) · 판독 불가(결과 없음)",
              su["kinds"], {"success": 2, "empty": 1, "error": 1, "unreadable": 1})
        su_md = "\n".join(render_symbol_use_lines(su))
        check("MCP 서버별 호출 — 기록에 나온 서버 접두를 그대로 센다(심볼 읽기 밖) · 없으면 '없음'",
              (su["servers"], "codegraph 1" in su_md, "없음(설치되지 않았거나 호출 0)" in "\n".join(render_symbol_use_lines(dict(su, servers={})))),
              ({"codegraph": 1, "plugin_fz_serena": 1}, True, True))
        check("영향 스캔 차이율 — 언어별 두 결과가 다른 행(언어는 그 작업 폴더 상태 줄)", (su["impact_scan"], "python 1/2" in su_md),
              ({"python": {"rows": 2, "differ": 1, "unmeasured": 0}}, True))
        wd_u = os.path.join(t, "wd-u")
        os.makedirs(os.path.join(wd_u, "evidence"))
        open(os.path.join(wd_u, "evidence", "impact-scan.md"), "w").write(
            "| 심볼 | 글자 검색 | 심볼 도구 | 글자 검색에만 | 심볼 도구에만 |\n|---|---|---|---|---|\n| `a|b` | 3 | 2 | 1 | 0 |\n| `Foo` | 7 | - | - | - |\n| `Bar` | - | - | - | - |\n")
        scan = impact_scan_diffs([{"work_dir": wd_u}])
        check("영향 스캔 못 잰 행 — 비교한 행과 따로 세어 보고 줄에 낸다 · 이름에 `|` 가 든 행도 읽는다", (
            scan, "모름 1/1(못 잰 행 1)" in "\n".join(render_symbol_use_lines(dict(su, impact_scan=scan)))),
              ({"모름": {"rows": 1, "differ": 1, "unmeasured": 1}}, True))
        old, got = "| 심볼 | 글자 검색 | 심볼 도구 | 글자 검색에만 | 심볼 도구에만 |\n|---|---|---|---|---|\n| `Foo` | 7 | 0 | 7 | 0 |\n", []
        for text in (old + "\n심볼 도구 대체: 켜지 않은 언어\n", old + "| `Bar` | 3 | 3 | 0 | 0 |\n"):
            open(os.path.join(wd_u, "evidence", "impact-scan.md"), "w").write(text)
            got.append(impact_scan_diffs([{"work_dir": wd_u}])["모름"])
        check("영향 스캔 옛 꼴의 0 — 두 쪽이 함께 찾은 행이 없으면 못 잰 행 · 있으면 비교한 행", got,
              [{"rows": 0, "differ": 0, "unmeasured": 1}, {"rows": 2, "differ": 1, "unmeasured": 0}])
        open(os.path.join(wd_u, "evidence", "impact-scan.md"), "w").write(old + "\n```\n| `Ex` | 5 | 5 | 0 | 0 |\n```\n")
        check("영향 스캔 표가 둘로 나뉜 문서 — 코드 블록 속 보기 행이 양성 대조가 되지 않게 세지 않는다", impact_scan_diffs([{"work_dir": wd_u}]), {})
        check("심볼 도구 대조 — 탐색 표시 · 스킬 · 크기 구간 · 호출 유무별 표본 수 · 판정 불가 40% 이상은 맨 위 · 기록 없음은 미측정",
              ([(g["skill"], g["size"], g["symbol"], g["n"], g["completed"]) for g in su["contrast"]], su["rows_without_session"],
               render_symbol_use_lines(su)[2].startswith("⚠️ 판정 불가 2/5 (40%)"), "아래는 탐색이다" in su_md,
               summarize_symbol_use(TranscriptAgg(), su_rows, su_rows), render_symbol_use_lines(None)[2].startswith("실행 기록 없음")),
              ([("fz-plan", "Step 0-3", False, 1, 1), ("fz-plan", "Step 0-3", True, 1, 1)], 1, True, True, {"measured": False}, True))

        unread = summarize_symbol_use(sagg, su_rows + [row("d", "ls9", os.path.join(t, "wd-d"))], su_rows)
        check("심볼 도구 대조 — 기록을 읽지 못한 세션의 실행은 미측정(호출 없음 쪽에 넣지 않는다)",
              (unread["rows_session_unread"], [(g["symbol"], g["n"]) for g in unread["contrast"]]), (1, [(False, 1), (True, 1)]))
        one = TranscriptAgg()
        one.q_sessions = {"s"}
        one.mcp_calls = {"k1": {"session": "s", "at": _run_ts(ts("13:00:00")), "name": S + "find_symbol", "in_window": True}}
        both = summarize_symbol_use(one, [], [])
        check("심볼 도구 대조 — 결과 없음 · 실행 밖을 함께 가진 호출도 판정 불가는 한 번(비율 100% 를 넘지 않는다)",
              (both["undetermined"], both["undetermined_ratio"], both["kinds"]["unreadable"], both["unattributed"]), (1, 1.0, 1, 1))

    # 1b 질문 — 세션 기록의 호출 · 답 짝 → 유형별 수 · 대기 · 첫 선택지 · 실행 귀속(원문 없음)
    with tempfile.TemporaryDirectory() as t:
        qprojects, qruns = _write_question_fixture(t)
        qagg = collect_transcripts(qprojects, parse_day("2026-08-01"), parse_day("2026-09-01"))
        qrows = collect_runs(qruns)["rows"]
        qs = summarize_questions(qagg, qrows)
        old_pair = [{"session_id": "old", "skill": "fz-fix", "started_at": "2026-07-01T10:00:00Z", "run_id": "o1", "attempt": 1},
                    {"session_id": "old", "skill": "fz-code", "started_at": "2026-07-01T11:00:00Z", "run_id": "o2", "attempt": 1}]
        check("정지 규칙 수는 기간 안 실행 행만 — 기간 앞 수정에서 구현으로 전환은 세지 않는다(귀속은 기간 무관 행으로)",
              (summarize_questions(qagg, qrows + old_pair, qrows)["stop_rules"]["fix_to_code"] - qs["stop_rules"]["fix_to_code"],
               summarize_questions(qagg, qrows + old_pair)["stop_rules"]["fix_to_code"] - qs["stop_rules"]["fix_to_code"]), (0, 1))
        tn = TranscriptAgg()
        for n_, ev in enumerate(({"type": "user", "sessionId": "t", "message": {"content": "<task-notification>\n<task-id>x</task-id>\n</task-notification>"}},
                                 {"type": "user", "sessionId": "t", "origin": {"kind": "task-notification"}, "message": {"content": "끝났다"}},
                                 {"type": "user", "sessionId": "t", "isSidechain": True, "message": {"content": "워커 작업 지시"}},
                                 {"type": "user", "sessionId": "t", "message": {"content": "이어서 해줘"}}), 1):
            tn._scan_questions(ev, n_, True, "t")
        check("턴 경계 = 사람이 친 입력만 — 작업 알림(감싸개 · origin) · 워커 줄은 모드 질문과 실행 시작 사이를 끊지 않는다",
              sorted(tn.q_prompts["t"]), [4])
        qatt = attribute_questions({k: c for k, c in qagg.q_calls.items() if c["in_window"]}, qagg.q_prompts, qrows)
        qt = qs["by_type"]
        check("질문 유형별 수 — 머리표로 가른 호출 · 문항(문항은 제 머리표 · 호출은 표에 있는 첫 문항 · 기간 밖 호출 제외)",
              ({t_: (qt[t_]["calls"], qt[t_]["items"]) for t_ in QUESTION_TYPES}, qs["calls"], qs["items"]),
              ({"approval": (3, 3), "mode": (3, 3), "work_dir": (1, 1), "other": (3, 4), **{t_: (0, 0) for t_ in STOP_TYPES}}, 10, 11))
        check("질문 대기 — 호출 시각부터 답 기록 시각까지의 분(유형별 · 합) · 답 기록 없는 호출은 대기 밖",
              ({t_: (qt[t_]["waits_n"], qt[t_]["wait_median_min"], qt[t_]["wait_p90_min"], qt[t_]["wait_total_min"]) for t_ in QUESTION_TYPES},
               qs["waits"]),
              ({"approval": (3, 1.0, 2.0, 3.5), "mode": (2, 2.0, 3.0, 4.0), "work_dir": (1, 1.0, 1.0, 1.0), "other": (3, 1.0, 2.0, 4.0),
                **{t_: (0, None, None, None) for t_ in STOP_TYPES}},
               {"waits_n": 9, "wait_median_min": 1.0, "wait_p90_min": 3.0, "wait_total_min": 12.5}))
        check("첫 선택지 — 분모는 단일 선택 · 선택지로 복원된 답뿐이고 다중 선택 · 직접 입력 · 미응답 · 판독 실패는 따로 센다",
              (qs["answers"], qs["first_ratio"], {t_: qt[t_]["first_ratio"] for t_ in QUESTION_TYPES}),
              ({"first": 5, "other_option": 1, "multi": 1, "custom": 1, "unanswered": 2, "unreadable": 1}, 0.833,
               {"approval": 1.0, "mode": 0.5, "work_dir": 1.0, "other": 1.0, **{t_: None for t_ in STOP_TYPES}}))
        check("모드 질문 귀속 — 실행 시작과 같은 턴의 모드 질문만 그 실행에 넣는다(입력 줄이 끼면 아니다 · 워커 작업 지시는 턴 경계가 아니다)",
              (qatt.get("qb"), qatt.get("qf"), qatt.get("qg"), qs["attribution"]["mode_turn"]),
              (("mode_turn", ("q1", 1)), ("run", ("q1", 1)), ("outside", None), 1))
        check("겹친 실행 귀속 불가 — 두 실행 구간 · 끝 없는 중단 행 · 첫 실행 앞은 귀속 불가로 따로(다음 시도가 닫은 앞 시도 · 다른 세션 실행은 겹침이 아니다 · 세션 id 없는 행은 따로 센다)",
              (qatt.get("qh"), qatt.get("qj"), qatt.get("qa"), qatt.get("qi"), qs["attribution"]["in_run"], qs["attribution"]["rows_without_session"],
               qs["attribution"]["unattributed"], qs["attribution"]["by_skill_mode"]),
              (("overlap", None), ("open_end", None), ("before_first", None), ("run", ("q6", 2)), 5, 1,
               {"overlap": 1, "open_end": 1, "before_first": 1, "outside": 1},
               [{"skill": "fz-code", "mode": "full", "runs": 1, "calls": 5,
                 "types": {"approval": 2, "mode": 2, "work_dir": 0, "other": 1, **{t_: 0 for t_ in STOP_TYPES}}},
                {"skill": "fz-review", "mode": "light", "runs": 1, "calls": 1,
                 "types": {"approval": 1, "mode": 0, "work_dir": 0, "other": 0, **{t_: 0 for t_ in STOP_TYPES}}}]))
        check("질문 중복 제거 — 같은 호출 id 의 재기록(compact 뒤 · 재개한 세션)은 한 번만 · 세션과 답은 처음 읽은 것",
              (qs["calls"], qs["duplicates"], qs["sessions"], qs["sessions_with_questions"], qt["approval"]["answers"]["custom"]),
              (10, 2, 2, 1, 1))
        qargs = argparse.Namespace(since="2026-08-01", until="2026-08-31", until_exclusive="2026-09-01", projects_root=qprojects,
                                   findings_dir="", plugin_root=os.path.join(t, "no-plugin"), telemetry_dir=os.path.join(t, "tel"),
                                   runs_root=qruns, out=os.path.join(t, "tel", "q.md"), json=False)
        qnoruns = argparse.Namespace(**dict(vars(qargs), runs_root=os.path.join(t, "없는-runs"), out=os.path.join(t, "tel", "q-noruns.md")))
        with contextlib.redirect_stdout(io.StringIO()):
            qcodes = (run_report(qargs), run_report(argparse.Namespace(**dict(vars(qargs), json=True, out=os.path.join(t, "tel", "q.json")))),
                      run_report(qnoruns))
        with open(qargs.out, encoding="utf-8") as fh:
            qmd = fh.read()
        with open(os.path.join(t, "tel", "q.json"), encoding="utf-8") as fh:
            qjson = fh.read()
        with open(qnoruns.out, encoding="utf-8") as fh:
            qmd_noruns = fh.read()
        qstate = json.dumps([qagg.q_calls, qagg.q_results, sorted(qagg.q_sessions)], ensure_ascii=False, default=str)
        check("질문 원문 미노출 — 리포트 · JSON · 판독 상태 어디에도 질문 · 답 · 선택지 문구와 표 밖 머리표가 없다(유형 · 수 · 분만)",
              (qcodes, SELFTEST_RAW in qmd, SELFTEST_RAW in qjson, SELFTEST_RAW in qstate, "## 10. 질문 (세션 기록)" in qmd,
               (json.loads(qjson).get("questions") or {}).get("calls")),
              ((0, 0, 0), False, False, False, True, 10))
        q_lines = qmd.split("\n")
        check("질문 리포트 §10 — 유형 표 · 귀속 줄 · 스킬별 귀속 표 · 실행 기록 없음은 귀속 미측정",
              ("| 그 밖 | 3 | 4 | 1.0분 | 2.0분 | 4.0분 | 2 | 0 | 1 | 0 | 0 | 1 | 100% |" in q_lines,
               "| 합 | 10 | 11 | 1.0분 | 3.0분 | 12.5분 | 5 | 1 | 1 | 1 | 2 | 1 | 83% |" in q_lines,
               "귀속 6(실행 구간 안 5 · 같은 턴의 모드 질문 1) · 귀속 불가 4: 겹친 실행 1 · 끝 없는 중단 행 1 · 첫 실행 앞 1 · 실행 밖 1"
               " — 세션 id 없는 실행 행 1 은 대조하지 못했다(미측정)" in q_lines,
               "| fz-code | full | 1 | 5 | 2 | 2 | 0 | 0 | 0 | 0 | 0 | 1 |" in q_lines,
               "실행 기록 없음 — 귀속 미측정(0 이 아니다). 위 표는 귀속 없이 낸 세션 수준의 수다." in qmd_noruns.split("\n"),
               "### 10b. 실행 귀속" in qmd_noruns and "귀속 불가" in qmd_noruns),
              (True, True, True, True, True, False))
        missing = TranscriptAgg()
        missing.add_file(os.path.join(t, "없는-기록.jsonl"), parse_day("2026-08-01"), parse_day("2026-09-01"))
        empty_q = summarize_questions(missing, qrows)
        check("질문 자료 없음 — 세션 기록을 못 읽음(None · 열지 못한 파일 수)과 관측된 0(질문 없는 세션)을 가른다",
              (empty_q["measured"], empty_q["calls"], empty_q["attribution"], empty_q["unreadable_files"],
               (payload.get("questions") or {}).get("measured"), (payload.get("questions") or {}).get("calls"),
               any(ln.startswith("자료 없음 — ") and "열지 못한 기록 파일 1" in ln for ln in render_question_section(empty_q))),
              (False, None, None, 1, True, 0, True))
    failed = [c for c in checks if not c[1]]          # 모든 단언 뒤에 센다 — 앞에서 세면 뒤 단언의 FAIL 이 exit 0 으로 빠진다(r3 8.5 2차)
    for name, ok, got, want in checks:
        print("%s %s%s" % ("PASS" if ok else "FAIL", name, "" if ok else "  got=%r want=%r" % (got, want)))
    print("%d/%d passed" % (len(checks) - len(failed), len(checks)))
    return 1 if failed else 0



# ── /fz-plan Lead 구간 분리 (plan-final S9c) ───────────────────────────────
# ⛔ 왜 필요한가: 워크플로 wall 만 재면 **Lead 자체 생성 시간이 보이지 않는다.** 실측(2026-09-11):
#    45분 넘은 `/fz-plan` 3건 중 Workflow 를 쓴 건은 **0건**이었다 — 시간은 Lead 생성(29~45분)과
#    GPT 호출(11회 24분)에 있었다. 층을 나누지 않으면 어느 레버가 유효한지 판정할 수 없다.
# ⛔ 구간을 못 가르면 `unavailable` + exit 1 이다 — 0 으로 쓰지 않는다.
PLAN_DOC_RE = re.compile(r"plan-(?:v\d+|final|light)\.md")
GPT_CALL_RE = re.compile(r"codex exec|gpt-exec\.sh")
GATE_CALL_RE = re.compile(r"gpt-call\.sh")   # 정문 호출도 GPT 호출이다(R-G1 S5 · XE-19) — 위 줄은 보존 행이라 따로 둔다


def _seg_events(path):
    """한 트랜스크립트에서 (/fz-plan 시작, plan 문서 기록, GPT 호출 구간) 을 뽑는다."""
    start = None
    end = None
    doc_writes = []
    gpt_spans = []
    pending = {}
    with open(path, "r", encoding="utf-8", errors="replace") as fh:
        for line in fh:
            if '"type"' not in line:
                continue
            try:
                ev = json.loads(line)
            except ValueError:
                continue
            if not isinstance(ev, dict):
                continue
            ts = ev.get("timestamp")
            when = None
            if ts:
                try:
                    when = datetime.datetime.fromisoformat(str(ts).replace("Z", "+00:00"))
                except ValueError:
                    when = None
            msg = ev.get("message")
            if not isinstance(msg, dict):
                continue
            content = msg.get("content")
            if ev.get("type") == "user":
                if isinstance(content, str) and "<command-name>" in content:
                    if "/fz:fz-plan" in content:
                        if start is None and when:
                            start = when
                    elif start is not None and end is None and when:
                        end = when
                if isinstance(content, list):
                    for b in content:
                        if isinstance(b, dict) and b.get("type") == "tool_result":
                            got = pending.pop(b.get("tool_use_id"), None)
                            if got and when:
                                gpt_spans.append((got, when))
            elif ev.get("type") == "assistant" and isinstance(content, list):
                if start is None or end is not None:
                    continue
                for b in content:
                    if not (isinstance(b, dict) and b.get("type") == "tool_use"):
                        continue
                    blob = json.dumps(b.get("input", {}), ensure_ascii=False)
                    if PLAN_DOC_RE.search(blob) and when:
                        doc_writes.append(when)
                    if (GPT_CALL_RE.search(blob) or GATE_CALL_RE.search(blob)) and when:
                        pending[b.get("id")] = when
    return start, end, doc_writes, gpt_spans


def plan_segments(projects_root, session_prefix):
    """세션의 `/fz-plan` 1회를 3구간으로 분리해 인쇄한다. 성공 시 LEAD_SEGMENTS_OK."""
    root = os.path.expanduser(projects_root)
    hits = sorted(glob.glob(os.path.join(root, "*", f"{session_prefix}*.jsonl")))
    if not hits:
        print(f"FAIL: 세션 트랜스크립트를 찾지 못했다: {session_prefix} (root={root}) — unavailable")
        return 1
    start, end, docs, gpt = _seg_events(hits[0])
    if start is None:
        print(f"FAIL: 이 세션에 /fz-plan 호출이 없다: {session_prefix} — unavailable")
        return 1
    if not docs:
        print("FAIL: plan 문서 기록(plan-v*/final/light.md)을 찾지 못해 구간을 가를 수 없다 — unavailable")
        return 1
    first_doc = min(docs)
    last_doc = max(docs)
    gpt_total = sum((b - a).total_seconds() for a, b in gpt)
    last_gpt = max((b for _, b in gpt), default=None)
    seg1 = (first_doc - start).total_seconds()
    seg3 = (last_doc - last_gpt).total_seconds() if last_gpt and last_doc > last_gpt else None
    span = ((end or last_doc) - start).total_seconds()
    print(f"/fz-plan 구간 분리 — session {session_prefix} (전체 {span / 60:.0f}분)")
    print(f"  ① Lead 초기 생성 (호출 → 첫 plan 문서): {seg1 / 60:.1f}분")
    print(f"  ② GPT 호출 대기 합 ({len(gpt)}회): {gpt_total / 60:.1f}분")
    if seg3 is None:
        print("  ③ 피드백 통합: unavailable (마지막 GPT 이후 plan 기록 없음)")
    else:
        print(f"  ③ 피드백 통합 (마지막 GPT → 마지막 plan 기록): {seg3 / 60:.1f}분")
    other = span - seg1 - gpt_total - (seg3 or 0)
    print(f"  ④ 나머지(탐색·게이트·대화): {other / 60:.1f}분")
    if len(gpt) == 0:
        print("  ⚠️ GPT 호출 0건 — ② 는 측정값이 아니라 부재다")
    print(f"LEAD_SEGMENTS_OK ({3 if seg3 is not None else 2}/3 구간 산출)")
    return 0


def main(argv):
    parser = argparse.ArgumentParser(description="fz 하네스 계측 집계기 (기록 없음, 집계만)")
    parser.add_argument("--since", default=None, help="YYYY-MM-DD (기본: until-30일)")
    parser.add_argument("--until", default=None, help="YYYY-MM-DD, 그날을 포함 (기본: 오늘)")
    parser.add_argument("--out", default=None, help="출력 경로 (기본: <telemetry>/reports/<until>.md)")
    parser.add_argument("--json", action="store_true", help="같은 내용을 JSON 으로")
    parser.add_argument("--projects-root", default="~/.claude/projects")
    parser.add_argument("--findings-dir", default=DEFAULT_FINDINGS_DIR)
    parser.add_argument("--plugin-root", default=DEFAULT_PLUGIN_ROOT)
    parser.add_argument(
        "--telemetry-dir",
        default=os.environ.get("FZ_TELEMETRY_DIR", DEFAULT_TELEMETRY_DIR),
        help="저장 루트 (env FZ_TELEMETRY_DIR)",
    )
    parser.add_argument(
        "--runs-root",
        default=os.environ.get("FZ_RUN_STATE") or DEFAULT_RUN_STATE,
        help="실행 기록 루트 — run_metrics.py 가 쓰는 <루트>/<pipeline>/runs.jsonl (env FZ_RUN_STATE)",
    )
    parser.add_argument("--runs-json", action="store_true",
                        help="실행 기록 행(started_at 순 · 기간 무관)을 stdout JSON 으로 내고 끝낸다 — 다른 집계는 하지 않는다")
    parser.add_argument("--all-skills", action="store_true",
                        help="스킬 표에 호스트 프로젝트 · 다른 플러그인 · 미귀속까지 넣는다(기본: fz 소유만 — F-312)")
    parser.add_argument("--artifact-rate", action="store_true",
                        help="F-598 — 기간 안 실행 폴더에서 SKILL.md 가 이름 붙인 파일의 생산률(리포트 §9)만 stdout 에 내고 끝낸다 · "
                             "exit 1 FAIL(0%% · 대조 있음 · 폴더 " + str(ARTIFACT_FAIL_MIN_FOLDERS) + " 이상) · 2 잰 폴더 0 · 0 그 밖")   # argparse 가 help 를 % 로 한 번 더 포맷한다 — %% 를 남긴다
    parser.add_argument("--self-test", action="store_true")
    parser.add_argument("--plan-segments", metavar="SESSION_PREFIX",
                        help="세션의 /fz-plan 1회를 Lead 생성·GPT 대기·피드백 통합으로 분리 (plan-final S9c)")
    args = parser.parse_args(argv)

    if args.self_test:
        return self_test()
    args.findings_dir, note = normalize_findings_dir(os.path.expanduser(args.findings_dir))
    if note:
        print(note, file=sys.stderr)
    if args.runs_json:
        print(json.dumps(collect_runs(os.path.expanduser(args.runs_root))["rows"], ensure_ascii=False, indent=1))
        return 0
    if args.plan_segments:
        return plan_segments(args.projects_root, args.plan_segments)
    if args.until is None:
        args.until = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d")
    if args.since is None:
        args.since = (parse_day(args.until) - datetime.timedelta(days=30)).strftime("%Y-%m-%d")
    args.until_exclusive = ""
    if args.artifact_rate:
        rows = collect_runs(os.path.expanduser(args.runs_root), parse_day(args.since),
                            parse_day(args.until) + datetime.timedelta(days=1))["rows"]
        rates = collect_artifact_rates(rows, os.path.expanduser(args.plugin_root))
        since, until = parse_day(args.since), parse_day(args.until) + datetime.timedelta(days=1)
        tools = collect_tool_rates(os.path.expanduser(args.projects_root), os.path.expanduser(args.plugin_root), since, until)
        sweep = sweep_summary(os.path.expanduser(args.runs_root), since, until)
        print("\n".join(render_artifact_section(rates) + render_tool_lines(tools, sweep)))
        return artifact_rate_verdict(rates)[0]
    return run_report(args)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
