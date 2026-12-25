#!/usr/bin/env python3
# lint:no-root-anchor — 입력은 `--projects-root` · `--ledger` · `--rules-file` 인자로만 받는다. 이 파일 위치는 형제 모듈 import 에만 쓴다
"""findings_candidates.py — fz-findings 엔트리 **후보**를 읽기 전용으로 낸다. 엔트리를 쓰지 않는다 — 엔트리로 올릴지는 Lead 가
레지스트리 README §3 의 C1 · C2 를 채울 수 있을 때만 정한다.

⛔ **어떤 경로로도 파일을 쓰지 않는다**(self-test 의 임시 폴더 제외). 후보는 stdout 에만 낸다.

하위 명령
  friction  세션 하나의 하네스 비용 후보 — 대화록(T11 · T12 · T14 반복) + `--wf` 로 준 Workflow run 의 실행 지표(T14 순차)
  sweep     규칙 원장의 세대 교체 제거 시험 후보 — 출처 · 관측 세대 · 상태 · 강한 말투

공통 출력 — 후보 한 줄:
  후보 | <범위> | <트리거> | <원인 키> | <비용 값> <단위> | <증거> | <규칙 위치>
  범위      friction: `session` · `run <runId>` / sweep: `R<n>`
  트리거    friction: `T11` · `T12` · `T14` · `T12+T14` / sweep: 사유들을 ` · ` 로
            (출처 미상 · 관측 세대 미상 · 현 세대와 다름 · 의심 상태 · 강한 말투 · 줄 판독 불가)
  원인 키   T11 은 맞은 낱말 · T12 는 `<도구> · <거부 글 첫 마디>` · T14 반복은 명령 앞 80자 · T14 순차는 쌍 수와 stage ·
            T14 전경은 `전경 한도 걸림 · <도구> <N>초 한도` · `긴 전경 호출 · <도구>` · sweep 은 요지 앞 60자
  비용      friction: 횟수(`회`) 또는 초(`초`) / sweep: `-`
  증거      대화록 줄 번호(`L<n>` · 여럿은 ` · `) · run 의 에이전트 라벨과 시각(UTC 시:분:초) · sweep 은 칸 값과 규칙 파일 줄
  규칙 위치 T12 는 훅 거부 글의 첫 마디(예 `fz-guard P4`) · sweep 은 `줄 <줄 칸>` · 나머지는 `미확인 — Lead 가 채운다`
  후보가 없으면 `후보 0` 한 줄. 칸 안의 `|` 는 `\\|` 로 적는다.
  friction 은 끝에 T13 줄을 늘 낸다 — `T13 미측정 — …`(같은 게이트의 반복은 run 여러 개에 걸친다 · 이 도구는 세션 하나를 본다).
  friction 은 후보 줄 뒤 · 기록 신호 대조 앞에 시간 줄 셋을 늘 낸다 — 경계 뒤 사건만(F-1031 · F-1033):
    `구간 시간 — 벽시계 <분> · 모델 <분> · 도구 <분> · 사용자 <분> · 기타 <분>`  시각 단 사건 사이 간격을 뒤 사건의 종류에 붙인다 —
        assistant = 모델 · 도구 결과 = 도구(AskUserQuestion 답은 사용자) · 사람 프롬프트 = 사용자 · 그 밖(작업 알림 · 메타 · 요약) = 기타.
        파이프라인 완료 보고의 시간 한 줄이 이 값을 옮긴다(skills/fz/references/details.md § 파이프라인 완료 보고)
    `전경 한도 걸림 <n>건 · 정체 <초>초 · <줄> · 긴 호출 상위 3: <도구> <초>초 <줄> …`  결과에 TIMEOUT_RX 문구가 있고 호출 길이가
        그 한도(N초)−2 이상인 호출(F-1031 — 문구는 출력 뒤에도 붙는다 · 문구를 인용한 출력은 길이로 가른다: 40세션 29건 = 머리 14 · 뒤 11 ·
        인용 4) · 상위 3 = AskUserQuestion(사용자 답 대기)을 뺀 호출 → 결과 길이 순
    `조회 직렬 묶음 <n>개 · 호출 합 <k> · <첫 줄>~<끝 줄>(<수>) … · 설명 없는 Bash <m>/<N>`  F-1033 측정 규칙 그대로 — Bash · Read 이고
        도구 5초 미만 · Read 이거나 설명(없으면 명령)이 조회 동사(LOOKUP_DESC)로 시작 · 앞 호출 끝에서 30초 안에 시작한 호출이 4개 이상 이어진 묶음(앞 호출이 끝나기 전에 시작한 호출 —
        한 메시지의 병렬 호출 — 은 직렬이 아니라 묶음을 끊는다)
  friction 은 T13 줄 앞에 기록 신호 대조(F-793) 줄을 늘 낸다 — 계수는 run_metrics.record_signals(end 의 FINDINGS_NUDGE 와 같은 함수):
    `⚠️ RECORD_GAP <신호> <n>줄 — …`  경계 뒤 신호가 있는데 레지스트리 entries/ 에 그 뒤 쓴 파일이 0 — 신호 종류마다 한 줄
    `RECORD_GAP 0 — …`               신호 없음 · 또는 경계 뒤 쓴 엔트리가 있음(재관측 절을 붙인 기존 엔트리도 센다)
    `RECORD_GAP 미측정 — …`          대화록 판독 불가 · 신호 줄의 시각 판독 불가 · 레지스트리 없음 · 레지스트리 조회 실패
    신호 = 검사기 UNRUN · GPT issues>0 · 사용자의 비용 · 필요성 불평(fz_readers.cost_complaint · F-1275)
    경계 = --since(ISO 8601) · 없으면 대화록 첫 사건 시각 — 줄에 경계와 그 출처를 밝힌다. 레지스트리 = --findings-root · 없으면 env FZ_FINDINGS_ROOT
    --since-phase4(F-972) = 이 시도의 시작 — 마지막 Phase 4 승인 답 시각과 마지막 `/fz` 프롬프트(사람이 친 `/fz` · `/fz:fz` 슬래시 명령 ·
      같은 uuid 는 첫 줄만) 시각 중 늦은 것. 질문 없이 다시 시작한 시도(자율 모드 · 재요청)는 `/fz` 프롬프트가 경계다.
      승인 = header 'Phase 4' 질문의 원본 답이 선택지 라벨과 글자 그대로 같고
      NOT_APPROVAL(커스텀 · 취소 · 거절 · 중단 · cancel · reject · abort)에 걸리지 않을 때(fz-guard record_answer 와 같은 기준).
      둘 다 없으면 대화록 첫 사건을 경계로 쓰고 `경계: 대화록 시작(Phase 4 승인 없음)` 한 줄 · --since 와 함께 주면 exit 2
  경계(--since · --since-phase4)를 주면 T11 · T12 · T14 반복 후보와 시간 줄도 경계 시각 이후 사건만 본다(F-972 · F-1029) — 경계가 없으면
    대화록 전체. 경계가 있는데 시각 없는 사람 프롬프트 · 도구 호출이 있으면 `경계 판정 불가 — 시각 없는 줄 <n>개(후보 · 시간 줄에서 뺐다)` 한 줄

  friction 은 후보나 RECORD_GAP 경고가 있으면 `기록 처분 필요 — …` 한 줄을 더 낸다 — 완료 보고에 `적음 F-<번호>` 또는 `안 적음 — <사유>` 를
    적는다. 앞서 후보를 낸 friction 뒤로 턴이 넘어갔는데 그 줄이 없으면 `⚠️ 기록 처분 누락 — …`(F-1275 · 막지 않는다)

friction 판정
  사람 프롬프트 = 공용 판별 fz_readers.human_prompt 가 돌려준 사람이 친 글 — user 메시지와 작업 중 끼어든 queued_command 첨부를
            origin 으로 가른다(작업 알림 · peer 는 하네스 · 압축 요약 · 스킬 본문 주입은 사람 글 아님 · 슬래시 명령은 인자만)
  T11  사람 프롬프트의 비용 낱말(T11_WORDS) — 낱말 하나 = 후보 하나 · 비용 = 맞은 프롬프트 수
       기록 지시문은 뺀다(F-1029) — finding 범주 낱말(fz_readers.DIRECTIVE_WORDS: 실수 · 홀 · 병목 · 하네스 · 잘못된 판단) 둘 이상을 담은 문장의 낱말은
       불만이 아니다('실수, 홀, 과한 하네스 … 기록해줘'). 문장 = `.` · `?` · `!` 뒤 공백 · 줄바꿈으로 끊은 토막
  T12  도구 결과가 `PreToolUse:<도구> hook error:` 로 시작하고, 그 호출 **다음**의 같은 도구 · 같은 입력(키 정렬 JSON · 공백 정규화)
       호출이 오류 없는 결과로 돈 경우. 원인 키 = (도구, 거부 글 첫 마디 — 앞의 `[훅 명령]` 은 건너뛴다). 증거 = 거부 줄 · 재실행 줄.
       재실행 없음 · 다른 도구나 다른 입력의 재시도 · 다음 같은 호출도 실패면 후보 아님
  T3   Step 산출물 검사(F-1089) — 앞 커밋(또는 경계) 뒤로 `check_evidence_slots.py --step-artifact` 호출 없이 들어간 `git commit` 마다
       센 한 행(검사를 한 번도 부르지 않은 시도는 행 없음) · 비용 = 그런 커밋 수 · 증거 = 커밋 줄 · 한 호출 안은 적힌 순서(F-1109) ·
       리뷰 · validate 수리 커밋은 세지 않는다(F-1115)
  T14  반복 — Bash 명령(공백 정규화)이 같은 것 3회 이상 · 비용 = 횟수
  T14  전경(F-1031) — 시간 한도에 걸린 전경 호출마다 한 행(아래 `전경 한도 걸림` 판정과 같다 · 비용 = 호출 길이 초) ·
       걸림 밖 LONG_AGENT_SEC(10분 · T14 순차와 같은 임계) 이상 전경 호출 상위 3 행(AskUserQuestion 제외 · 길이 순). 경계 뒤 호출만
       순차 — `--wf` run 마다 현재 시도(attempt None · last) 에이전트 중 10분 이상 돈 것을 같은 stage 끼리 시작 순으로 놓고, 뒤 것이
       앞 것이 끝난 뒤 시작한 이웃 쌍. 비용 = 쌍마다 min(두 길이) 초의 합(병렬이었다면 아꼈을 상한 — 둘이 독립인지는 모른다).
       stage 를 모르면(`?`) journal 라벨의 앞 토막(`:` 앞 · 없으면 첫 `-` 앞)까지 같아야 묶는다 — `stage1-impl` → `stage3-revise`
       같은 의존 순차를 빼려는 것이다(실측: 한 세션 run 18 후보 중 10 이 그 꼴)
       run 하나 = 후보 하나. run 폴더는 fz_wf_metrics.resolve 와 같은 glob 식으로 찾는다 — 0 · 둘 이상이면 미판정
  T12+T14  T12 의 재실행이 Bash 이고 그 명령이 T14 반복 명령과 같으면 한 후보(증거 합집합 · 비용 = 반복 횟수)

sweep 판정 — 머리 칸이 정확히 `R | 줄 | 규칙 요지 | 출처 | 들어온 날 | 관측 세대 | 층 | 상태 | 근거` 인 표의 행마다 사유를 모은다
  출처 미상       출처 칸이 비었거나 `-` 거나 `미상` 을 담음
  관측 세대 미상  관측 세대 칸이 비었거나 `-` 거나 `미상` · `미측정` 을 담음
  현 세대와 다름  위가 아니고 `--current-gen` 을 줬는데 칸에 그 id 가 없음(이전 세대라고 쓰지 않는다 — 순서를 모른다)
  의심 상태       상태 칸에 `잘못된 하네스 의심`
  강한 말투       `--rules-file` 을 줬을 때 줄 칸(`16` · `17-22` · 쉼표나 ` · ` 로 여럿)의 줄들에 STRONG_WORDS 중 하나
  줄 판독 불가    `--rules-file` 을 줬는데 줄 칸을 줄 번호로 못 읽거나 파일 밖 줄을 가리킴(강한 말투를 재지 못했다)
  사유가 하나라도 있는 행만 원장 순서대로 낸다.

사용
  findings_candidates.py friction --session <세션 id> [--projects-root R] [--wf <runId>]... [--since ISO | --since-phase4] [--findings-root R]
  findings_candidates.py sweep --ledger <원장.md> [--current-gen <모델 id>] [--rules-file <규칙 파일>]
  findings_candidates.py --self-test
  --projects-root 기본값은 run_metrics.DEFAULT_PROJECTS — 대화록은 run_metrics.transcript_of 로 찾는다

exit: 0 판정(후보 0 포함) · 1 self-test 실패 · 2 판정 불가(대화록 없음 · run 폴더 0 또는 둘 이상 · run 의 에이전트 0 · 시도 경계 모호 ·
      원장 머리 불일치 · 원장 행 칸 수 다름 · 원장 · 규칙 파일을 못 읽음 · 인자 오류 — ⛔ 후보 0 이 아니다)
Python 3.9 stdlib 전용.
"""
from __future__ import annotations

import argparse
import collections
import glob
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
OK, FAIL, UNRUN = 0, 1, 2

# ── friction ────────────────────────────────────────────────────────────────
# T11 비용 낱말 — (원인 키, 정규식). 정규식 합은 `오래|몇 ?시간|과한|과하|느려|또 |왜 이렇게` 다
T11_WORDS = (("오래", re.compile(r"오래")), ("몇 시간", re.compile(r"몇 ?시간")), ("과한", re.compile(r"과한")),
             ("과하", re.compile(r"과하")), ("느려", re.compile(r"느려")), ("또", re.compile(r"또 ")),
             ("왜 이렇게", re.compile(r"왜 이렇게")))
HOOK_ERROR = re.compile(r"PreToolUse:(\S+) hook error:[ \t]*(.*)", re.S)
HOOK_NODE = re.compile(r"(.+?)(?:\s+\(|:|\n|$)")   # 첫 마디 — ` (` · `:` · 줄 끝 앞까지(`fz-guard P4 (…): …` → `fz-guard P4`)
REPEAT_MIN = 3
KEY_SHOWN = 80
NODE_SHOWN = 60
LONG_AGENT_SEC = 600
UNCHECKED = "미확인 — Lead 가 채운다"
T14_NO_WF_LINE = "T14 순차 미측정 — --wf 없음(Workflow 를 돌린 세션이면 run 마다 --wf 를 준다)"
T13_LINE = "T13 미측정 — 같은 게이트의 반복은 run 여러 개에 걸친다(run_metrics 행의 gate_issues) · 이 도구는 세션 하나를 본다"
FZ_COMMAND = re.compile(r"<command-name>/fz(?::fz)?</command-name>|\A\s*/fz(?::fz)?(?:\s|\Z)")   # `/fz:fz-code` 같은 하위 스킬은 아니다
TIMEOUT_RX = re.compile(r"Command did not complete within its (\d+)s timeout")   # 전경 명령이 한도에 걸려 백그라운드로 넘어간 표지(F-1031)
LOOKUP_DESC = re.compile(r"(Read|Find|List|Show|Inspect|Locate|Check|Search|Outline|Extract|Look|Print|Count|Diff|Fetch)", re.I)   # F-1033 측정 규칙
BURST_TOOL_SEC, BURST_GAP_SEC, BURST_MIN = 5, 30, 4

# ── sweep ───────────────────────────────────────────────────────────────────
LEDGER_HEADER = ("R", "줄", "규칙 요지", "출처", "들어온 날", "관측 세대", "층", "상태", "근거")
STRONG_WORDS = ("⛔", "반드시", "금지", "CRITICAL", "MUST")
SUSPECT_STATE = "잘못된 하네스 의심"
GIST_SHOWN = 60
LINE_PART = re.compile(r"(\d+)(?:\s*[-–]\s*(\d+))?")
RULE_CELL = re.compile(r":?-+:?")


def _siblings():
    """형제 모듈(run_metrics · fz_wf_metrics) — 대화록 · run 판독을 다시 짓지 않고 빌려 쓴다.
    ⛔ import 가 플러그인 트리에 __pycache__ 를 쓰지 않게 먼저 막는다(run_metrics.py · gpt_rounds.py 관례)."""
    sys.dont_write_bytecode = True
    if str(SCRIPT_DIR) not in sys.path:
        sys.path.insert(0, str(SCRIPT_DIR))
    import fz_wf_metrics
    import run_metrics
    return run_metrics, fz_wf_metrics


def _readers():
    """형제 모듈 fz_readers — 울타리 · 사람 글 · journal 판독의 한 곳(`_siblings` 와 같은 바이트코드 보호)."""
    sys.dont_write_bytecode = True
    if str(SCRIPT_DIR) not in sys.path:
        sys.path.insert(0, str(SCRIPT_DIR))
    import fz_readers
    return fz_readers


def _cell(value) -> str:
    return " ".join(str(value).split()).replace("|", "\\|")


def emit(cands) -> None:
    """공통 출력 — 후보 한 줄씩, 없으면 `후보 0`."""
    if not cands:
        print("후보 0")
        return
    for c in cands:
        print("후보 | " + " | ".join(_cell(x) for x in c))


def _lines(numbers) -> str:
    return " · ".join(f"L{n}" for n in sorted(set(numbers)))


def _text(content) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "\n".join(str(b.get("text") or "") for b in content if isinstance(b, dict) and b.get("type") == "text")
    return ""


def norm_input(value) -> str:
    """같은 입력인가의 비교 키 — 키 정렬 JSON. `command` 문자열만 공백을 정규화한다(T14 반복 키와 같은 규칙) —
    다른 값(Write 내용의 들여쓰기 등)의 공백은 뜻이 있어 그대로 비교한다."""
    if isinstance(value, dict) and isinstance(value.get("command"), str):
        value = dict(value, command=_readers().squash_command(value["command"]))   # 셸 명령 비교 키 — 공용 판독기(F-847 ①)
    return json.dumps(value, sort_keys=True, ensure_ascii=False)


def bash_command(name, inp):
    if name == "Bash" and isinstance(inp, dict) and isinstance(inp.get("command"), str):
        return _readers().squash_command(inp["command"]) or None
    return None


def read_transcript(path):
    """대화록 → (사람 프롬프트 [(줄, 글)], 도구 호출 [(줄, id, 이름, 입력)], 도구 결과 {id: (줄, 오류인가, 글)}, 사건 [(줄, 시각 글, 종류)]).
    줄 번호는 1부터. 같은 id 의 호출 · 결과가 두 번 적히면 처음 것만 센다 — 사람 프롬프트도 같은 uuid 는 첫 줄만(재개 사본).
    사건 = 시각 단 줄 — 종류는 모델(assistant) · 도구(도구 결과 — AskUserQuestion 답은 사용자) · 사용자(사람 프롬프트) · 기타(시간 줄이 쓴다).
    못 읽으면 OSError 를, 판독 불가 줄이 하나라도 있거나 읽은 줄이 0 이면
    ValueError 를 올린다(호출자가 exit 2 — 빠진 줄에 유일한 프롬프트 · 결과가 있었을 수 있어 깨끗한 0 과 가른다)."""
    prompts, uses, results, seen, events, names, said = [], [], {}, set(), [], {}, set()
    bad = parsed = 0
    human_prompt = _readers().human_prompt
    with open(path, "r", encoding="utf-8", errors="replace") as fh:
        for n, line in enumerate(fh, 1):
            if not line.strip():
                continue
            try:
                ev = json.loads(line)
            except ValueError:
                ev = None
            if not isinstance(ev, dict):
                bad += 1
                continue
            parsed += 1
            msg = ev.get("message")
            content = msg.get("content") if isinstance(msg, dict) else None
            kind = "기타"
            if ev.get("type") == "assistant" and isinstance(content, list):
                kind = "모델"
                for k, b in enumerate(content):
                    if isinstance(b, dict) and b.get("type") == "tool_use":
                        uid = b.get("id") or f"anon-{n}-{k}"
                        if uid not in seen:
                            seen.add(uid)
                            names[uid] = b.get("name")
                            uses.append((n, uid, b.get("name"), b.get("input")))
            elif ev.get("type") == "user":
                blocks = [b for b in content if isinstance(b, dict) and b.get("type") == "tool_result"] \
                    if isinstance(content, list) else []
                for b in blocks:
                    tid = b.get("tool_use_id")
                    if tid not in results:
                        results[tid] = (n, b.get("is_error") is True, _text(b.get("content")))
                if blocks:
                    kind = "사용자" if any(names.get(b.get("tool_use_id")) == "AskUserQuestion" for b in blocks) else "도구"
            hp = human_prompt(ev)   # user 메시지 · 작업 중 끼어든 queued_command 첨부 — 작업 알림도 같은 꼴로 오므로 origin 으로 가른다
            if hp:
                kind, uuid = "사용자", ev.get("uuid")
                if hp[1].strip() and (uuid is None or uuid not in said):
                    prompts.append((n, hp[1]))
                if uuid is not None:
                    said.add(uuid)
            if ev.get("timestamp"):
                events.append((n, ev["timestamp"], kind))
    if bad or not parsed:
        raise ValueError(f"판독 불가 줄 {bad}건 · 읽은 줄 {parsed}건")
    return prompts, uses, results, events


def hook_node(rest: str) -> str:
    """훅 거부 글의 첫 마디. `[<훅 명령>]: <글>` 꼴이면 명령(경로)은 마디가 아니라 건너뛴다."""
    rest = rest.strip()
    if rest.startswith("["):
        end = rest.find("]")
        if end >= 0:
            rest = rest[end + 1:].lstrip(" \t:")
    m = HOOK_NODE.match(rest)
    node = m.group(1).strip() if m else ""
    return node[:NODE_SHOWN] or "미상"


def friction_candidates(prompts, uses, results) -> list:
    """세션 신호(T11 · T12 · T14 반복 · T12+T14) → 후보 튜플(범위, 트리거, 원인 키, 비용, 증거, 규칙 위치) 목록."""
    cands = []
    # T11 — 낱말마다 맞은 프롬프트 줄
    t11 = collections.OrderedDict((label, []) for label, _ in T11_WORDS)
    for n, text in prompts:
        body = _readers().directive_free(text)
        for label, rx in T11_WORDS:
            if rx.search(body):
                t11[label].append(n)
    for label, lines in t11.items():
        if lines:
            cands.append(("session", "T11", label, f"{len(lines)} 회", _lines(lines), UNCHECKED))
    # T14 반복 — 정규화 Bash 명령 → 호출 줄
    norms = [norm_input(inp) for _, _, _, inp in uses]
    bash = collections.OrderedDict()
    for n, _, name, inp in uses:
        cmd = bash_command(name, inp)
        if cmd:
            bash.setdefault(cmd, []).append(n)
    repeats = collections.OrderedDict((c, ls) for c, ls in bash.items() if len(ls) >= REPEAT_MIN)
    # T12 — 훅 거부 뒤 **다음** 같은 도구 · 같은 입력 호출이 오류 없이 돌았다
    t12 = collections.OrderedDict()   # (도구, 마디) → [[거부 줄, 재실행 줄]]
    merged = {}                       # 반복 명령 → (증거 줄, [마디]) — T12+T14
    for i, (_, uid, name, inp) in enumerate(uses):
        r = results.get(uid)
        m = HOOK_ERROR.match(r[2].lstrip()) if r else None
        if not m:
            continue
        j = next((k for k in range(i + 1, len(uses))
                  if uses[k][0] > r[0] and uses[k][2] == name and norms[k] == norms[i]), None)
        if j is None:
            continue
        rr = results.get(uses[j][1])
        if rr is None or rr[1] or HOOK_ERROR.match(rr[2].lstrip()):
            continue
        node = hook_node(m.group(2))
        pair = [r[0], uses[j][0]]
        cmd = bash_command(name, inp)
        if cmd in repeats:
            lines, nodes = merged.setdefault(cmd, (set(), []))
            lines.update(pair)
            if node not in nodes:
                nodes.append(node)
        else:
            t12.setdefault((name, node), []).append(pair)
    for (name, node), pairs in t12.items():
        cands.append(("session", "T12", f"{name} · {node}", f"{len(pairs)} 회",
                      _lines(x for p in pairs for x in p), node))
    for cmd, lines in repeats.items():
        if cmd in merged:
            more, nodes = merged[cmd]
            cands.append(("session", "T12+T14", cmd[:KEY_SHOWN], f"{len(lines)} 회", _lines(set(lines) | more),
                          " · ".join(nodes)))
        else:
            cands.append(("session", "T14", cmd[:KEY_SHOWN], f"{len(lines)} 회", _lines(lines), UNCHECKED))
    return cands


def _agent(a) -> str:
    label = a.get("label") or a["file"][:-len(".jsonl")]
    return f"{label} {a['first']:%H:%M:%S}–{a['last']:%H:%M:%S} {int(a['dur'])}초"


def _family(a) -> str:
    """stage 를 모르는 에이전트의 묶음 키 — 라벨 앞 토막. 라벨이 없으면 파일 이름 통째라 다른 에이전트와 묶이지 않는다."""
    label = a.get("label")
    if not label:
        return a["file"]
    return label.split(":", 1)[0] if ":" in label else label.split("-", 1)[0]


def serial_candidate(wf_id: str, wf: dict):
    """T14 순차 — 같은 stage · 현재 시도 · 10분 이상 에이전트의 이웃 순차 쌍. 쌍이 없으면 None."""
    groups = collections.defaultdict(list)
    for a in wf["agents"]:
        if a.get("attempt") in (None, "last") and a.get("dur") is not None and a["dur"] >= LONG_AGENT_SEC:
            groups[a["stage"] if a["stage"] != "?" else "?:" + _family(a)].append(a)
    pairs = []
    for stage in sorted(groups):
        xs = sorted(groups[stage], key=lambda a: a["first"])
        pairs += [(stage, p, q) for p, q in zip(xs, xs[1:]) if q["first"] >= p["last"]]
    if not pairs:
        return None
    cost = sum(min(p["dur"], q["dur"]) for _, p, q in pairs)
    stages = sorted({s for s, _, _ in pairs})
    return (f"run {wf_id}", "T14", f"같은 stage 순차 쌍 {len(pairs)}개({', '.join(stages)}) · 독립 여부 미상",
            f"{int(round(cost))} 초", " · ".join(f"{s} {_agent(p)} → {_agent(q)}" for s, p, q in pairs), UNCHECKED)


# fz_wf_metrics.read_wf 오류 중 T14 순차 판정(에이전트 · 시각 · 시도)과 무관한 것 — 그 밖의 오류는 run 을 미측정으로 낸다
WF_TIMING_IRRELEVANT = ("토큰 unavailable",)


PHASE4_HEADER = "Phase 4"
NOT_APPROVAL = re.compile(r"커스텀|취소|거절|중단|cancel|reject|abort", re.I)   # mods/fz-guard/hooks/guard.py 와 같은 기준(F-972)


def phase4_approval_epoch(rm, path):
    """이 대화록의 마지막 Phase 4 승인 답 시각(epoch) — 없으면 None(F-972).
    승인 = header 'Phase 4' AskUserQuestion 의 원본 답(같은 tool_use_id 의 첫 tool_result · is_error 아님 · 답 맵 toolUseResult.answers)이
    그 질문 선택지 라벨과 글자 그대로 같고 NOT_APPROVAL 에 걸리지 않는다 — fz-guard record_answer 와 같은 기준(답 키 = 질문 본문 · 없으면 header).
    커스텀 · 거절 · 판독 불가 · 도구 거절 답은 승인이 아니다. 긴 질문은 답 키가 잘려 온다 — 찾기는 fz_readers.answer_of(F-1063)."""
    asks, seen, last, answer_of = {}, set(), None, _readers().answer_of
    with open(path, encoding="utf-8", errors="replace") as fh:
        for line in fh:
            if "AskUserQuestion" not in line and "tool_result" not in line:
                continue
            try:
                ev = json.loads(line)
            except ValueError:
                continue
            msg = ev.get("message") if isinstance(ev, dict) else None
            content = msg.get("content") if isinstance(msg, dict) else None
            for b in content if isinstance(content, list) else []:
                if not isinstance(b, dict):
                    continue
                if ev.get("type") == "assistant" and b.get("type") == "tool_use" and b.get("name") == "AskUserQuestion":
                    qs = [q for q in (b.get("input") or {}).get("questions") or [] if isinstance(q, dict) and q.get("header") == PHASE4_HEADER]
                    if qs:
                        asks.setdefault(b.get("id"), qs[0])   # run_metrics.record_signals 와 같은 규칙 — 첫 tool_use 만
                elif ev.get("type") == "user" and b.get("type") == "tool_result" and b.get("tool_use_id") in asks:
                    uid = b["tool_use_id"]
                    if uid in seen:
                        continue                            # 재개 사본 — 같은 답을 다시 싣는다(F-981 과 같은 규칙)
                    seen.add(uid)
                    q = asks[uid]
                    answers = (ev.get("toolUseResult") or {}).get("answers") if isinstance(ev.get("toolUseResult"), dict) else None
                    if b.get("is_error") or not isinstance(answers, dict):
                        continue
                    a = answer_of(answers, q.get("question"), PHASE4_HEADER)
                    labels = [o.get("label") for o in q.get("options") or [] if isinstance(o, dict)]
                    at = rm._epoch(ev["timestamp"]) if ev.get("timestamp") else None
                    if isinstance(a, str) and a in labels and not NOT_APPROVAL.search(a) and at is not None:
                        last = at
    return last


def fz_prompt_epoch(rm, path):
    """이 대화록의 마지막 `/fz` 프롬프트 시각(epoch) — 공용 판별 human_prompt 가 사람 글로 본 줄의 원문이 FZ_COMMAND 에 맞는 것.
    같은 uuid 는 첫 줄만 센다(재개 사본이 뒤 시각으로 다시 실어도 경계를 옮기지 않는다) · 압축 요약 · 메타는 human_prompt 가 뺀다.
    없으면 None(F-972 — 질문 없이 다시 시작한 시도의 경계)."""
    human_prompt, seen, last = _readers().human_prompt, set(), None
    with open(path, encoding="utf-8", errors="replace") as fh:
        for line in fh:
            if "/fz" not in line:
                continue
            try:
                ev = json.loads(line)
            except ValueError:
                continue
            hp = human_prompt(ev)
            if not hp or not FZ_COMMAND.search(hp[0]):
                continue
            uid = ev.get("uuid")
            if uid is not None:
                if uid in seen:
                    continue
                seen.add(uid)
            at = rm._epoch(ev["timestamp"]) if ev.get("timestamp") else None
            if at is not None and (last is None or at > last):
                last = at
    return last


def timed_calls(ep, uses, results) -> list:
    """시각을 아는 호출 — (줄, 이름, 시작, 길이 · 결과 없으면 None, 결과 글, 입력). 시간 줄 · 전경 후보가 같은 목록을 본다."""
    calls = []
    for n, uid, name, inp in uses:
        a, r = ep.get(n), results.get(uid)
        if a is None:
            continue
        b = ep.get(r[0]) if r else None
        calls.append((n, name, a, max(0.0, b - a) if b is not None else None, r[2] if r else "", inp if isinstance(inp, dict) else {}))
    return calls


def fg_hits(calls) -> list:
    """전경 한도 걸림 — 결과에 TIMEOUT_RX 문구가 있고 호출 길이가 그 한도(N초)−2 이상(문구를 인용한 짧은 호출은 아니다)."""
    return [c for c in calls if c[3] is not None and any(c[3] >= int(m.group(1)) - 2 for m in TIMEOUT_RX.finditer(c[4]))]


def fg_candidates(calls) -> list:
    """T14 전경 후보(F-1031) — 한도 걸림마다 한 행 · 걸림 밖 LONG_AGENT_SEC 이상 전경 호출 상위 3 행(10분 넘는 일을 전경에서 기다렸다)."""
    hits = fg_hits(calls)
    rows = [("session", "T14", f"전경 한도 걸림 · {c[1]} {max(int(m.group(1)) for m in TIMEOUT_RX.finditer(c[4]))}초 한도",
             f"{c[3]:.0f} 초", f"L{c[0]}", UNCHECKED) for c in hits]
    seen = {c[0] for c in hits}
    long = sorted((c for c in calls if c[0] not in seen and c[3] is not None and c[3] >= LONG_AGENT_SEC and c[1] != "AskUserQuestion"),
                  key=lambda c: -c[3])[:3]
    return rows + [("session", "T14", f"긴 전경 호출 · {c[1]}", f"{c[3]:.0f} 초", f"L{c[0]}", UNCHECKED) for c in long]


COMMIT_RX = re.compile(r"(?:^|[;&|(])\s*git(?:\s+-[Cc]\s+\S+)*\s+commit\b(?!-)", re.M)   # 명령 자리의 git commit — 인용 · 패턴 속 낱말은 앞이 구분자가 아니다
STEP_ART_RX = re.compile(r"check_evidence_slots\.py\b(?:[^\n;&|\\]|\\.|\\\n)*--step-artifact\b")   # 한 명령 안 — `;` · `&&` 를 넘지 않는다(F-1109)
INIT_RX = re.compile(r"\bgit(?:\s+-[Cc]\s+\S+)*\s+init\b")   # 같은 명령에서 만든 임시 저장소 — 그 커밋은 작업 트리 커밋이 아니다


# 리뷰 단계의 시작 · 새 계획 · 구현의 시작(F-1115) — 명령 자리의 호출만 본다(패턴 · 문서 속 낱말은 앞이 구분자가 아니다)
CMD_HEAD = r"(?:^|[;&|(])\s*(?:\w+=\S*\s+)*(?:(?:bash|sh|python3)\s+)?[^\s;&|()]*"
REVIEW_RX = re.compile(CMD_HEAD + r"(?:gpt-call\.sh[\"']?\s+(?:review|validate|independent-review|final)\b"
                       r"|run_metrics\.py[\"']?\s+start\s+[^\n;&|]*--skill\s+fz-(?:peer-)?review\b)", re.M)
BUILD_RX = re.compile(CMD_HEAD + r"(?:gpt-call\.sh[\"']?\s+(?:independent-plan|verify|verify-cross)(?![\w-])"
                      r"|run_metrics\.py[\"']?\s+start\s+[^\n;&|]*--skill\s+fz-(?:plan|code|fix)\b)", re.M)
STEP_FILE = r"[^\s\"'|;&<>]*\bcode/step-[\w.-]+\.md"
STEP_WRITE_RX = re.compile(r"(?:>\s*|\btee\s+(?:-a\s+)?)[\"']?(" + STEP_FILE + ")")
STEP_PY_RX = re.compile(r"[\"'](" + STEP_FILE + r")[\"']\s*(?:,\s*[\"'][wax]|\)\s*\.write_)")   # python 의 open(…, "w") · Path(…).write_text


def _step_events(name, inp) -> list:
    """호출 하나 → 적힌 자리 순 [(종류, 값)] — 검사(art) · 커밋(commit) · 리뷰 시작(review) · 계획 · 구현 시작(build) · Step 산출물 쓰기(step)."""
    inp = inp if isinstance(inp, dict) else {}
    if name in ("Write", "Edit"):
        path = str(inp.get("file_path") or "")
        return [("step", path)] if re.fullmatch(STEP_FILE, path) else []
    if name in ("Skill", "Workflow"):
        call = str(inp.get("skill") or inp.get("name") or "").rsplit(":", 1)[-1]
        if call in ("fz-review", "fz-peer-review", "peer-review"):
            return [("review", "")]
        return [("build", "")] if call in ("fz", "fz-plan", "fz-code", "fz-fix") else []
    cmd = bash_command(name, inp) or ""
    rows = [(m.start(), kind, "") for kind, rx in (("art", STEP_ART_RX), ("review", REVIEW_RX), ("build", BUILD_RX)) for m in rx.finditer(cmd)]
    rows += [(m.start(), "step", m.group(1)) for rx in (STEP_WRITE_RX, STEP_PY_RX) for m in rx.finditer(cmd)]
    if not INIT_RX.search(cmd):
        rows += [(m.start(), "commit", "") for m in COMMIT_RX.finditer(cmd)]
    return [(kind, value) for _, kind, value in sorted(rows)]


def step_artifact_candidates(uses) -> list:
    """T3 후보(F-1089) — 이 시도에서 `--step-artifact` 를 한 번이라도 불렀는데, 앞 커밋(또는 경계) 뒤로 그 검사 호출 없이 들어간
    `git commit` 이 있으면 한 행(비용 = 그런 커밋 수 · 증거 = 그 커밋 줄). Step 산출물 칸 검사는 Lead 가 산출물을 쓰고 부를 때만 발화한다 —
    횟수 대조는 뒤늦게 몰아 돌린 재검사가 수를 채워 생략을 가린다(실대화록: 생략 3 → 1). 검사를 한 번도 부르지 않은 시도는 행이 없다.
    한 호출 안에서도 적힌 자리 순으로 본다 — 커밋 뒤에 적힌 검사는 그 커밋을 검사한 것이 아니다(F-1109).
    커밋이 있은 뒤 시작한 리뷰 · validate 단계의 커밋은 앞 커밋 뒤로 새 Step 산출물을 썼을 때만 Step 커밋이다 — 나머지는 리뷰 수리다
    (F-1115 · 실대화록: 14건 중 리뷰 수리 8). 커밋 전에 시작한 리뷰는 단계를 바꾸지 않는다 — 리뷰 뒤에 몰아 하는 Step 커밋은 그대로 센다."""
    events = [(n, kind, value) for n, _, name, inp in uses for kind, value in _step_events(name, inp)]
    if not any(kind == "art" for _, kind, _ in events):
        return []
    bare, files = [], set()
    seen = fresh = committed = review = False
    for n, kind, value in events:
        if kind == "art":
            seen = True
        elif kind == "step":
            fresh, files = fresh or value not in files, files | {value}
        elif kind == "review":
            review = review or committed
        elif kind == "build":
            review = committed = False
        else:
            if not seen and (fresh or not review):
                bare.append(n)
            seen, fresh, committed = False, False, True
    return [("session", "T3", "Step 산출물 검사 없이 커밋", f"{len(bare)} 건", _lines(bare), UNCHECKED)] if bare else []


def time_lines(rm, since, uses, results, events) -> list:
    """시간 줄 셋(F-1031 · F-1033) — `uses` 는 경계 뒤로 거른 호출 · `events` 는 read_transcript 의 사건 전부(경계는 여기서 본다)."""
    ep = {n: rm._epoch(stamp) for n, stamp, _ in events}
    acc = collections.OrderedDict((k, 0.0) for k in ("모델", "도구", "사용자", "기타"))
    prev = since
    for n, _, kind in events:   # 사건 사이 간격 → 뒤 사건의 종류
        at = ep.get(n)
        if at is None or (since is not None and at < since):
            continue
        if prev is not None:
            acc[kind] += max(0.0, at - prev)
        prev = at if prev is None else max(prev, at)
    if prev is None:
        out = ["구간 시간 미측정 — 시각 단 사건 없음"]
    else:
        out = [f"구간 시간 — 벽시계 {sum(acc.values()) / 60:.1f}분 · " + " · ".join(f"{k} {v / 60:.1f}분" for k, v in acc.items())]
    calls = timed_calls(ep, uses, results)
    hits = fg_hits(calls)
    top = sorted((c for c in calls if c[3] is not None and c[1] != "AskUserQuestion"), key=lambda c: -c[3])[:3]
    out.append(f"전경 한도 걸림 {len(hits)}건 · 정체 {sum(c[3] for c in hits):.0f}초" + (f" · {_lines(c[0] for c in hits)}" if hits else "")
               + " · 긴 호출 상위 3: " + (" · ".join(f"{c[1]} {c[3]:.0f}초 L{c[0]}" for c in top) or "없음"))
    runs, cur, prev_end, blind, bash = [], [], None, 0, 0   # F-1033 — 끝 시각이 확인된 호출 뒤에만 잇는다
    known = True
    for n, name, a, d, _, inp in calls:
        ended, d = d is not None, d or 0.0
        if name == "Bash":
            bash += 1
            blind += not str(inp.get("description") or "").strip()
        desc = " ".join(str(inp.get("description") or inp.get("command") or inp.get("file_path") or "").split())
        ok = name in ("Bash", "Read") and d < BURST_TOOL_SEC and (name == "Read" or LOOKUP_DESC.match(desc) is not None)
        if ok and cur and known and 0 <= a - prev_end < BURST_GAP_SEC:   # 음수 = 앞 호출과 겹친 병렬 호출
            cur.append(n)
        else:
            if len(cur) >= BURST_MIN:
                runs.append(cur)
            cur = [n] if ok else []
        prev_end, known = max(prev_end or 0.0, a + d), ended   # 더 일찍 시작해 아직 도는 호출의 끝도 본다
    if len(cur) >= BURST_MIN:
        runs.append(cur)
    out.append(f"조회 직렬 묶음 {len(runs)}개 · 호출 합 {sum(map(len, runs))}" + "".join(f" · L{r[0]}~L{r[-1]}({len(r)})" for r in runs)
               + f" · 설명 없는 Bash {blind}/{bash}")
    return out


def first_event_epoch(rm, path):
    """대화록 첫 사건 시각(epoch) — 시각을 단 첫 줄. 없으면 None."""
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            for line in fh:
                try:
                    ev = json.loads(line)
                except ValueError:
                    continue
                if isinstance(ev, dict) and ev.get("timestamp"):
                    return rm._epoch(ev["timestamp"])
    except OSError:
        return None
    return None


def record_gap_lines(rm, path, since, src, findings_root) -> list:
    """기록 신호 대조(F-793) — run_metrics.record_signals 로 센 경계 뒤 신호가 있는데 레지스트리 entries/ 에 그 뒤 쓴 파일이 0 이면 신호마다
    경고 한 줄. 판정 · exit 와 무관하다(막지 않는다)."""
    counts, why = rm.record_signals(path, since)
    label = (f"경계 {time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(since))}({src})" if since is not None else f"경계 미상({src})")
    if counts is None:
        return [f"RECORD_GAP 미측정 — {why} · {label}"]
    if not sum(counts.values()):
        return [f"RECORD_GAP 0 — 기록 신호 없음 · {label}"]
    summary = rm.signal_summary(counts)
    try:
        written = rm.entries_written_since(findings_root, since)
    except OSError as e:   # 읽을 수 없는 엔트리 · 폴더 — 0개로 세지 않는다
        return [f"RECORD_GAP 미측정 — 기록 신호 {summary} · 레지스트리 조회 실패({type(e).__name__}) · {label}"]
    if written is None:
        return [f"RECORD_GAP 미측정 — 기록 신호 {summary} · 레지스트리 entries/ 없음(--findings-root · FZ_FINDINGS_ROOT) · {label}"]
    if written:
        return [f"RECORD_GAP 0 — 기록 신호 {summary} · 경계 뒤 쓴 엔트리 {written}개 · {label}"]
    return [f"⚠️ RECORD_GAP {k} {v}줄 — 경계 뒤 레지스트리 신규 엔트리 0 · {label} — 그 신호를 fz-findings 에 적었는가(막지 않는다 · F-793)"
            for k, v in counts.items() if v]


FRICTION_RX = re.compile(r"findings_candidates\.py[\"']?\s+friction\b")
CAND_LINE = re.compile(r"^후보 \| ", re.M)
DISPOSED_RX = re.compile(r"(?<!안 )적음[\s:—-]*F-\d{3,}|안 적음\s*[:—-]\s*(?!<)\S")   # `<사유>` 꼴 예시를 그대로 옮긴 줄은 처분이 아니다


def disposal_lines(path, prompts, uses, results, n_cands, gaps) -> list:
    """기록 처분 줄(F-1275) — 이번에 후보 · 경고를 냈으면 완료 보고에 옮길 한 줄의 꼴을 요구하고, 앞서 후보를 낸 friction 뒤로 턴이
    넘어갔는데(사람 프롬프트가 왔다) 그 뒤 Lead 글에 처분 줄이 없으면 누락 경고를 낸다. 막지 않는다."""
    out = []
    warned = sum(line.startswith("⚠️ RECORD_GAP") for line in gaps)
    if n_cands or warned:
        out.append(f"기록 처분 필요 — 후보 {n_cands} · 경고 {warned} · 완료 보고에 한 줄을 적는다: `적음 F-<번호>` 또는 `안 적음 — <사유>`(F-1275)")
    ran = [results[uid][0] for _, uid, name, inp in uses
           if uid in results and FRICTION_RX.search(bash_command(name, inp) or "") and CAND_LINE.search(results[uid][2])]
    if not ran or not any(n > ran[-1] for n, _ in prompts):
        return out
    with open(path, encoding="utf-8", errors="replace") as fh:
        for n, line in enumerate(fh, 1):
            if n <= ran[-1] or "적음" not in line:
                continue
            ev = json.loads(line)   # read_transcript 가 이미 전 줄을 읽었다
            if ev.get("type") == "assistant" and DISPOSED_RX.search(_text((ev.get("message") or {}).get("content"))):
                return out
    return out + [f"⚠️ 기록 처분 누락 — L{ran[-1]} 의 friction 이 후보를 냈는데 그 뒤 보고에 `적음 F-<번호>` · `안 적음 — <사유>` 줄이 없다(F-1275)"]


def cmd_friction(args) -> int:
    try:
        rm, wfm = _siblings()
    except ImportError as exc:
        print(f"UNRUN: 형제 모듈 import 실패 — {exc} (⛔ 후보 0 이 아니다)")
        return UNRUN
    root = os.path.expanduser(args.projects_root or rm.DEFAULT_PROJECTS)
    if not rm.SID_RE.fullmatch(args.session or ""):
        print(f"UNRUN: 세션 id 꼴이 아니다 — {args.session!r} (⛔ 후보 0 이 아니다)")
        return UNRUN
    since = None
    if args.since is not None and args.since_phase4:
        print("UNRUN: --since 와 --since-phase4 는 함께 주지 않는다 — 경계가 둘이다 (⛔ 후보 0 이 아니다)")
        return UNRUN
    if args.since is not None:
        since = rm._epoch(args.since)
        if since is None:
            print(f"UNRUN: --since 꼴이 아니다 — {args.since!r} · ISO 8601 시각을 준다 (⛔ 후보 0 이 아니다)")
            return UNRUN
    path = rm.transcript_of(args.session, root)
    if path is None:
        print(f"UNRUN: 대화록 없음 — 세션 {args.session} · 루트 {root} (⛔ 후보 0 이 아니다)")
        return UNRUN
    try:
        prompts, uses, results, events = read_transcript(path)
    except OSError as exc:
        print(f"UNRUN: 대화록을 못 읽었다 — {type(exc).__name__} (⛔ 후보 0 이 아니다)")
        return UNRUN
    except ValueError as exc:
        print(f"UNRUN: 대화록 판독 불완전 — {exc} (⛔ 후보 0 이 아니다)")
        return UNRUN
    runs = []
    for wf_id in dict.fromkeys(args.wf):
        if not rm.WF_RE.fullmatch(wf_id):
            print(f"UNRUN: runId 꼴이 아니다 — {wf_id!r} (⛔ 후보 0 이 아니다)")
            return UNRUN
        # fz_wf_metrics.resolve 와 같은 glob 식 — 그 함수는 첫 결과만 돌려주므로 후보 수를 먼저 센다(0 · 둘 이상 = 미판정)
        hits = [h for h in glob.glob(os.path.join(root, "*", args.session, "subagents", "workflows", wf_id)) if os.path.isdir(h)]
        if len(hits) != 1:
            why = "없다" if not hits else f"{len(hits)}개 — 모호"
            print(f"UNRUN: run 폴더 {wf_id} 가 {why} (⛔ 후보 0 이 아니다)")
            return UNRUN
        folder = wfm.resolve(root, args.session, wf_id)
        wf = wfm.read_wf(folder)
        if not wf["agents"]:
            print(f"UNRUN: run {wf_id} 의 에이전트 기록 0건 (⛔ 후보 0 이 아니다)")
            return UNRUN
        if wf["attempt_ambiguous"]:   # read_wf 의 errors 도 같은 판정을 내지만 사유를 먼저 분명히 보인다
            print(f"UNRUN: run {wf_id} 시도 경계 모호 — {wf['attempt_ambiguous']} · 현재 시도를 못 가른다 (⛔ 후보 0 이 아니다)")
            return UNRUN
        broken = [e for e in wf["errors"] if not e.startswith(WF_TIMING_IRRELEVANT) and not e.endswith(".meta.json 파싱 실패")]
        broken += [f"{a['file']} 시각 없음" for a in wf["agents"] if a.get("attempt") in (None, "last") and a.get("dur") is None]
        # 미반환 · 순서 결손은 read_wf 가 journal 을 한 번 읽어 공용 판독기(fz_readers.journal_order)로 낸 값이다
        pending, disorder = wf["journal_pending"] or 0, wf["journal_disorder"] or []
        if disorder:   # 시작 · 결과가 짝지어지지 않으면 어느 에이전트가 돌아왔는지부터 모른다
            more = f" … 외 {len(disorder) - 3}건" if len(disorder) > 3 else ""
            print(f"UNRUN: run {wf_id} journal 순서 결손 — {' · '.join(disorder[:3])}{more} (⛔ 후보 0 이 아니다)")
            return UNRUN
        if pending:   # 돌아오지 않은 에이전트가 쌍 사이에 끼면 지금 잡힌 쌍도 사라진다 — 후보도 0 도 말할 수 없다
            print(f"UNRUN: run {wf_id} 미반환 에이전트 {pending}개 — 돌아온 뒤의 순서를 모른다 (⛔ 후보 0 이 아니다)")
            return UNRUN
        if not wf.get("journal_ids_match") and all(a.get("attempt") is None for a in wf["agents"]):
            broken.append("journal 의 시작 · 결과 행이 에이전트 기록과 1:1 이 아니다")   # 재시도 run 은 위 시도 경계 판정이 본다
        if broken:
            print(f"UNRUN: run {wf_id} 시각 비교 증거 결손 — {' · '.join(broken)} (⛔ 후보 0 이 아니다)")
            return UNRUN
        runs.append((wf_id, wf))
    note = None
    if args.since_phase4:   # 이 시도의 시작 — 마지막 Phase 4 승인 · 마지막 /fz 프롬프트 중 늦은 것(F-972 · 질문 없는 재시도)
        try:
            picks = [(at, src) for at, src in ((phase4_approval_epoch(rm, path), "마지막 Phase 4 승인"),
                                               (fz_prompt_epoch(rm, path), "마지막 /fz 프롬프트")) if at is not None]
        except OSError as exc:
            print(f"UNRUN: 대화록을 못 읽었다 — {type(exc).__name__} (⛔ 후보 0 이 아니다)")
            return UNRUN
        if picks:
            since, src = max(picks)
        else:
            note = "경계: 대화록 시작(Phase 4 승인 없음)"
    elif since is not None:
        src = "--since"
    blind = 0
    if since is not None:   # 후보 · 시간 줄도 경계 뒤 사건만(F-972 · F-1029) — 시각 없는 줄은 앞뒤를 모른다 · 뺀 수를 밝힌다
        at = {n: rm._epoch(stamp) for n, stamp, _ in events}
        blind = sum(at.get(x[0]) is None for x in prompts + uses)
        prompts = [x for x in prompts if at.get(x[0]) is not None and at[x[0]] >= since]
        uses = [x for x in uses if at.get(x[0]) is not None and at[x[0]] >= since]
    cands = friction_candidates(prompts, uses, results)
    cands += fg_candidates(timed_calls({n: rm._epoch(stamp) for n, stamp, _ in events}, uses, results))
    cands += step_artifact_candidates(uses)
    for wf_id, wf in runs:
        c = serial_candidate(wf_id, wf)
        if c:
            cands.append(c)
    emit(cands)
    if blind:
        print(f"경계 판정 불가 — 시각 없는 줄 {blind}개(후보 · 시간 줄에서 뺐다)")
    if not args.wf:
        print(T14_NO_WF_LINE)
    if note:
        print(note)
    for line in time_lines(rm, since, uses, results, events):
        print(line)
    if since is None:
        since, src = first_event_epoch(rm, path), "대화록 첫 사건"
    gaps = record_gap_lines(rm, path, since, src, args.findings_root or os.environ.get("FZ_FINDINGS_ROOT"))
    for line in gaps + disposal_lines(path, prompts, uses, results, len(cands), gaps):
        print(line)
    print(T13_LINE)
    return OK


# ── sweep ───────────────────────────────────────────────────────────────────

def _row_cells(line: str):
    s = line.strip()
    if not s.startswith("|"):
        return None
    s = s[1:]
    if s.endswith("|") and not s.endswith("\\|"):
        s = s[:-1]
    return [p.strip().replace("\\|", "|") for p in re.split(r"(?<!\\)\|", s)]


def read_ledger(text: str) -> list:
    """원장 → [(줄 번호, 칸 9개)] 원장 순서. 머리 칸이 LEDGER_HEADER 와 정확히 같은 표만 읽는다.
    그런 표가 없거나 행의 칸 수가 다르면 ValueError(호출자가 exit 2)."""
    raw = text.splitlines()   # 코드 울타리 안 줄은 빈 줄로 읽는다 — 울타리 안 예시 표는 원장이 아니다(판독 = fz_readers.fence_mask)
    lines = ["" if inside else ln for ln, inside in zip(raw, _readers().fence_mask(raw))]
    rows, found, i = [], False, 0
    while i < len(lines):
        head = _row_cells(lines[i])
        rule = _row_cells(lines[i + 1]) if i + 1 < len(lines) else None
        if head is not None and tuple(head) == LEDGER_HEADER and rule and all(RULE_CELL.fullmatch(c) for c in rule):
            found, i = True, i + 2
            while i < len(lines) and lines[i].strip().startswith("|"):
                cells = _row_cells(lines[i])
                if len(cells) != len(LEDGER_HEADER):
                    raise ValueError(f"{i + 1}행 칸 수 {len(cells)} ≠ {len(LEDGER_HEADER)}")
                rows.append((i + 1, cells))
                i += 1
            continue
        i += 1
    if not found:
        raise ValueError("머리 칸이 `" + " | ".join(LEDGER_HEADER) + "` 인 표가 없다")
    return rows


def _unknown(value: str, extra=()) -> bool:
    return value in ("", "-") or "미상" in value or any(x in value for x in extra)


def line_numbers(cell: str, total: int):
    """줄 칸 → 줄 번호 목록. 못 읽거나 파일 밖이면 None."""
    out = []
    for part in re.split(r"\s*(?:,|·)\s*", cell.strip()):
        m = LINE_PART.fullmatch(part)
        if not m:
            return None
        lo = int(m.group(1))
        hi = int(m.group(2) or lo)
        if not 1 <= lo <= hi <= total:
            return None
        out += range(lo, hi + 1)
    return out or None


MODEL_TOKEN = re.compile(r"[\w.\-/:@\[\]]+")   # run_metrics.MODEL_CHARS 와 같은 문자(`:` · `@` · `[]` 포함)


def row_reasons(cells, current_gen, rules):
    """행 하나 → (사유 목록, 증거 목록)."""
    _, line_cell, _, src, _, gen, _, state, _ = cells
    reasons, evidence = [], []
    if _unknown(src):
        reasons.append("출처 미상")
        evidence.append(f"출처={src or '빈칸'}")
    if _unknown(gen, extra=("미측정",)):
        reasons.append("관측 세대 미상")
        evidence.append(f"관측 세대={gen or '빈칸'}")
    elif current_gen is not None and current_gen not in MODEL_TOKEN.findall(gen):
        reasons.append("현 세대와 다름")
        evidence.append(f"관측 세대={gen} · 현 세대={current_gen}")
    if SUSPECT_STATE in state:
        reasons.append("의심 상태")
        evidence.append(f"상태={state}")
    if rules is not None:
        nums = line_numbers(line_cell, len(rules))
        if nums is None:
            reasons.append("줄 판독 불가")
            evidence.append(f"줄={line_cell or '빈칸'}")
        else:
            hits = [(n, [w for w in STRONG_WORDS if w in rules[n - 1]]) for n in nums]
            hits = [(n, ws) for n, ws in hits if ws]
            if hits:
                reasons.append("강한 말투")
                evidence.append(" · ".join(f"L{n} {' '.join(ws)}" for n, ws in hits))
    return reasons, evidence


def cmd_sweep(args) -> int:
    if args.current_gen is not None and not args.current_gen.strip():
        print("UNRUN: --current-gen 이 비었다 (⛔ 후보 0 이 아니다)")
        return UNRUN
    try:
        text = Path(args.ledger).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        print(f"UNRUN: 원장을 못 읽었다 — {type(exc).__name__} (⛔ 후보 0 이 아니다)")
        return UNRUN
    rules = None
    if args.rules_file is not None:
        try:
            rules = Path(args.rules_file).read_text(encoding="utf-8").splitlines()
        except (OSError, UnicodeDecodeError) as exc:
            print(f"UNRUN: 규칙 파일을 못 읽었다 — {type(exc).__name__} (⛔ 후보 0 이 아니다)")
            return UNRUN
    try:
        rows = read_ledger(text)
    except ValueError as exc:
        print(f"UNRUN: 원장 표 판독 불가 — {exc} (⛔ 후보 0 이 아니다)")
        return UNRUN
    cands = []
    for _, cells in rows:
        reasons, evidence = row_reasons(cells, args.current_gen, rules)
        if reasons:
            r = cells[0] if cells[0].startswith("R") else f"R{cells[0]}"
            cands.append((r, " · ".join(reasons), cells[2][:GIST_SHOWN], "-", " · ".join(evidence), f"줄 {cells[1]}"))
    emit(cands)
    return OK


# ── self-test ───────────────────────────────────────────────────────────────

def self_test() -> int:
    """셀마다 `  ok   <이름>` · 실패는 `  FAIL <이름>: <사유>` · 끝에 `self-test N/M passed`. CLI 는 subprocess 로 실제로 돌린다."""
    import datetime
    import tempfile

    passed, failed = [], []
    sid = "sess-probe"
    hook = "PreToolUse:Bash hook error: guard-x P1 (rule-a): 이 명령은 막혔다"
    t0 = datetime.datetime(2026, 9, 11, tzinfo=datetime.timezone.utc)

    def put(path, text):   # ⛔ 이 도구의 유일한 쓰기 — self-test 의 임시 폴더에 fixture 를 합성한다
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(text)

    def jl(rows):
        return "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows)

    def ts(sec):
        return (t0 + datetime.timedelta(seconds=sec)).strftime("%Y-%m-%dT%H:%M:%SZ")

    def human(text, **kw):
        return dict({"type": "user", "message": {"role": "user", "content": text}}, **kw)

    def use(uid, name, inp):
        return {"type": "assistant", "message": {"role": "assistant", "content": [
            {"type": "tool_use", "id": uid, "name": name, "input": inp}]}}

    def res(uid, text, err=False):
        return {"type": "user", "message": {"role": "user", "content": [
            {"type": "tool_result", "tool_use_id": uid, "content": text, "is_error": err}]}}

    def transcript(tmp, rows, proj="proj-a"):
        put(os.path.join(tmp, proj, sid + ".jsonl"), jl(rows))

    def wf(tmp, wf_id, agents, journal=None, proj="proj-a"):
        """agents = [(agentId, 역할, 시작 초, 끝 초, 라벨)] — read_agent 가 읽는 agent-*.jsonl · read_journal 이 읽는 journal.jsonl."""
        folder = os.path.join(tmp, proj, sid, "subagents", "workflows", wf_id)
        for aid, role, a, b, _ in agents:
            put(os.path.join(folder, f"agent-{aid}.jsonl"), jl([
                {"type": "user", "timestamp": ts(a), "message": {"role": "user", "content": f"[역할] {role}"}},
                {"type": "assistant", "timestamp": ts(b), "message": {
                    "role": "assistant", "id": f"m-{aid}", "stop_reason": "end_turn",
                    "content": [{"type": "text", "text": "끝"}], "usage": {"output_tokens": 1}}}]))
        if journal is None:
            journal = [ev for aid, _, _, _, lab in agents for ev in (
                {"type": "started", "key": f"k-{aid}", "agentId": aid, "label": lab},
                {"type": "result", "key": f"k-{aid}", "agentId": aid, "result": {"ok": True}})]
        put(os.path.join(folder, "journal.jsonl"), jl(journal))

    def run(args, env=None, pyc_prefix=None):
        """pyc_prefix 를 주면 바이트코드 환경 변수를 빼고 캐시 자리를 그 폴더로 돌린다 — 이 도구 스스로 막는지 본다."""
        e = dict(os.environ if env is None else env)
        if pyc_prefix is None:
            e["PYTHONDONTWRITEBYTECODE"] = "1"
        else:
            e.pop("PYTHONDONTWRITEBYTECODE", None)
            e["PYTHONPYCACHEPREFIX"] = pyc_prefix
        p = subprocess.run([sys.executable, str(Path(__file__).resolve()), *args], capture_output=True, text=True,
                           env=e, timeout=120)
        return p.returncode, p.stdout + p.stderr

    def friction(tmp, *extra, env=None):
        return run(["friction", "--session", sid, "--projects-root", tmp, *extra], env)

    def cands_of(out):
        return [line.split(" | ")[1:] for line in out.splitlines() if line.startswith("후보 | ")]

    def no_verdict(out):   # 판정 불가 — 후보 줄도 `후보 0` 도 없다(⛔ 후보 0 으로 읽히지 않게)
        return not cands_of(out) and "후보 0" not in out.splitlines()

    def expect(cond, why):
        if not cond:
            raise AssertionError(why)

    def snapshot(root):
        snap = []
        for dirpath, dirnames, filenames in os.walk(root):
            for name in dirnames + filenames:
                p = os.path.join(dirpath, name)
                st = os.stat(p)
                snap.append((os.path.relpath(p, root), st.st_size, st.st_mtime_ns))
        return sorted(snap)

    plug = 'python3 "$FZ_PLUGIN_ROOT"/scripts/run_metrics.py sweep'   # 플러그인 scripts/ 실행 파일(이 도구가 import 하는 형제라 늘 있다)

    def sig(uid, cmd, text, sec):   # Bash 호출 + 시각 단 결과(sec 가 글이면 그 글을 시각 칸에 그대로)
        return [use(uid, "Bash", {"command": cmd}), dict(res(uid, text), timestamp=sec if isinstance(sec, str) else ts(sec))]

    def registry(tmp, *aged):   # entries/ 만 있는 레지스트리 · aged = (파일 이름, ts 초) — mtime 을 그 시각으로
        root = os.path.join(tmp, "reg")
        os.makedirs(os.path.join(root, "entries"), exist_ok=True)
        for name, sec in aged:
            p = os.path.join(root, "entries", name)
            put(p, "---\nid: F-001\n---\n")
            at = (t0 + datetime.timedelta(seconds=sec)).timestamp()
            os.utime(p, (at, at))
        return root

    def warns_of(out):
        return [line for line in out.splitlines() if line.startswith("⚠️ RECORD_GAP")]

    impact = "영향 범위 분석가(plan-impact 렌즈)"   # [옛 이름] 옛 실행 기록의 글 꼴 — fz_wf_metrics stage S2-impact
    edge = "경계 케이스 발굴자(plan-edge-case 렌즈)"  # [옛 이름] stage S2-edge

    # ── friction 셀 ──
    def c_t11(tmp):
        transcript(tmp, [human("왜 이리 오래 걸려", origin={"kind": "human"}),
                         {"type": "assistant", "message": {"content": [{"type": "text", "text": "오래 걸렸다"}]}},
                         human("또 오래 걸리네 오래")])
        code, out = friction(tmp)
        got = [c for c in cands_of(out) if c[1] == "T11"]
        expect(code == 0, f"exit {code}: {out[-200:]}")
        expect(["session", "T11", "오래", "2 회", "L1 · L3", UNCHECKED] in got, f"오래 후보 없음/다름: {got}")
        expect(["session", "T11", "또", "1 회", "L3", UNCHECKED] in got and len(got) == 2, f"T11 후보 {got}")

    def c_meta_excluded(tmp):
        transcript(tmp, [human("오래 걸린다", isMeta=True),
                         human("과한 알림", origin={"kind": "task-notification"}),
                         human("<command-message>왜 이렇게 느려</command-message>"),
                         human("오래 걸린 이전 대화 요약", isCompactSummary=True),
                         use("t1", "Bash", {"command": "ls"}), res("t1", "또 오래 걸림"),
                         human("조금 느려", origin={"kind": "human"})])
        code, out = friction(tmp)
        got = [c[2] for c in cands_of(out) if c[1] == "T11"]
        expect(code == 0 and got == ["느려"], f"T11 원인 키 {got} (기대 ['느려'] — 메타 · 알림 · 태그 · 요약 · 도구 결과 제외)")
        expect([c[4] for c in cands_of(out) if c[1] == "T11"] == ["L7"], f"증거 줄 {out}")

    def c_queued_human(tmp):   # F-838 — 작업 중 끼어든 사람 프롬프트는 attachment queued_command 로 온다
        def queued(text, kind):
            return {"type": "attachment", "attachment": {"type": "queued_command", "prompt": text, "origin": {"kind": kind}}}
        transcript(tmp, [queued("왜 이렇게 느려", "human"),
                         queued("<task-notification>오래 걸린 작업 끝</task-notification>", "task-notification"),
                         queued("또 오래 걸려", "peer")])
        code, out = friction(tmp)
        got = sorted((c[2], c[4]) for c in cands_of(out) if c[1] == "T11")
        expect(code == 0 and got == [("느려", "L1"), ("왜 이렇게", "L1")], f"queued T11 {got} (기대 사람 queued 만)")

    def c_skill_base_excluded(tmp):   # F-847 — origin 없는 스킬 본문 주입(옛 CLI)은 사람 글이 아니다 · 공용 판별과 같은 규칙
        transcript(tmp, [human("Base directory for this skill: /x\n\n# 스킬\n또 오래 걸리는 단계를 건너뛴다"),
                         human("조금 느려")])
        code, out = friction(tmp)
        got = sorted(c[2] for c in cands_of(out) if c[1] == "T11")
        expect(code == 0 and got == ["느려"], f"스킬 본문 T11 {got} (기대 ['느려'] — 스킬 본문의 낱말은 세지 않는다)")

    def c_command_args(tmp):   # F-838 — 슬래시 명령 인자는 `<command-args>` 안이 사람 글이다
        transcript(tmp, [human("<command-message>fz:fz</command-message>\n<command-name>/fz:fz</command-name>\n"
                               "<command-args>또 오래 걸리면 안 돼</command-args>", origin={"kind": "human"}),
                         human("<command-message>오래</command-message>", origin={"kind": "human"})])
        code, out = friction(tmp)
        got = sorted((c[2], c[4]) for c in cands_of(out) if c[1] == "T11")
        expect(code == 0 and got == [("또", "L1"), ("오래", "L1")], f"command-args T11 {got} (기대 인자 안만)")

    def c_t12(tmp):
        transcript(tmp, [human("시작"),
                         use("t1", "Bash", {"command": "ls  -la", "description": "목록"}), res("t1", hook, True),
                         use("t2", "Bash", {"description": "목록", "command": "ls -la"}), res("t2", "ok"),
                         use("t3", "Write", {"file_path": "a.txt", "content": "x"}),
                         res("t3", "PreToolUse:Write hook error: [python3 hook.py]: BLOCK(guard_y): 막힘", True),
                         use("t4", "Write", {"file_path": "a.txt", "content": "x"}), res("t4", "ok")])
        code, out = friction(tmp)
        got = [c for c in cands_of(out) if c[1] == "T12"]
        expect(code == 0, f"exit {code}")
        expect(["session", "T12", "Bash · guard-x P1", "1 회", "L3 · L4", "guard-x P1"] in got, f"Bash 후보 {got}")
        expect(["session", "T12", "Write · BLOCK(guard_y)", "1 회", "L7 · L8", "BLOCK(guard_y)"] in got, f"Write 후보 {got}")

    def c_t12_no_rerun(tmp):
        transcript(tmp, [use("t1", "Bash", {"command": "rm x"}), res("t1", hook, True), human("알겠다"),
                         use("t2", "Bash", {"command": "ls"}), res("t2", "ok")])
        code, out = friction(tmp)
        expect(code == 0 and cands_of(out) == [] and "후보 0" in out.splitlines(), f"후보가 나왔다: {out}")

    def c_t12_other_input(tmp):
        transcript(tmp, [use("t1", "Bash", {"command": "ls"}), res("t1", hook, True),
                         use("t2", "Bash", {"command": "ls -a"}), res("t2", "ok"),
                         use("t3", "Write", {"file_path": "a", "content": "x"}),
                         res("t3", "PreToolUse:Write hook error: guard-x P2: 막힘", True),
                         use("t4", "Edit", {"file_path": "a", "content": "x"}), res("t4", "ok"),
                         use("t5", "Bash", {"command": "pwd"}), res("t5", hook, True),
                         use("t6", "Bash", {"command": "pwd"}), res("t6", "Exit code 1", True)])
        code, out = friction(tmp)
        expect(code == 0 and [c for c in cands_of(out) if c[1].startswith("T12")] == [],
               f"다른 입력 · 다른 도구 · 실패 재실행이 후보가 됐다: {out}")

    def c_t14_repeat(tmp):
        transcript(tmp, [use("b1", "Bash", {"command": "git  status"}), res("b1", "ok"),
                         use("b2", "Bash", {"command": "git status"}), res("b2", "ok"),
                         use("b3", "Bash", {"command": " git status\n"}), res("b3", "ok")])
        code, out = friction(tmp)
        expect(code == 0 and cands_of(out) == [["session", "T14", "git status", "3 회", "L1 · L3 · L5", UNCHECKED]],
               f"T14 반복 후보 {cands_of(out)}")

    def c_t14_twice(tmp):
        transcript(tmp, [use("b1", "Bash", {"command": "git status"}), res("b1", "ok"),
                         use("b2", "Bash", {"command": "git  status"}), res("b2", "ok")])
        code, out = friction(tmp)
        expect(code == 0 and cands_of(out) == [] and "후보 0" in out.splitlines(), f"2회가 후보가 됐다: {out}")

    def c_t12_t14_merged(tmp):
        transcript(tmp, [use("m1", "Bash", {"command": "make test"}), res("m1", hook, True),
                         use("m2", "Bash", {"command": "make test"}), res("m2", "ok"),
                         use("m3", "Bash", {"command": "make  test"}), res("m3", "ok")])
        code, out = friction(tmp)
        expect(code == 0 and cands_of(out) == [["session", "T12+T14", "make test", "3 회", "L1 · L2 · L3 · L5", "guard-x P1"]],
               f"합친 후보 {cands_of(out)}")

    def c_t14_serial(tmp):
        transcript(tmp, [human("시작")])
        wf(tmp, "wf_alpha", [("a1", impact, 0, 600, "탐색 1"), ("a2", impact, 600, 1500, "탐색 2"),
                             ("a3", impact, 1800, 2700, "탐색 3")])
        code, out = friction(tmp, "--wf", "wf_alpha")
        got = [c for c in cands_of(out) if c[0].startswith("run ")]
        expect(code == 0 and len(got) == 1 and T14_NO_WF_LINE not in out, f"exit {code} · run 후보 {got} · {out[-300:]}")
        c = got[0]
        expect(c[:2] == ["run wf_alpha", "T14"] and c[2].startswith("같은 stage 순차 쌍 2개(S2-impact)"), f"칸 {c}")
        expect(c[3] == "1500 초", f"비용 {c[3]} (기대 min(600,900)+min(900,900)=1500 초)")
        expect(all(x in c[4] for x in ("탐색 1", "탐색 2", "탐색 3", "600초", "900초")) and c[5] == UNCHECKED, f"증거 {c}")

    def c_t14_overlap(tmp):
        transcript(tmp, [human("시작")])
        wf(tmp, "wf_over", [("a1", impact, 0, 900, "x1"), ("a2", impact, 600, 1500, "x2")])
        wf(tmp, "wf_b599", [("a1", impact, 0, 599, "y1"), ("a2", impact, 600, 1200, "y2")])
        wf(tmp, "wf_b600", [("a1", impact, 0, 600, "z1"), ("a2", impact, 600, 1200, "z2")])
        code, out = friction(tmp, "--wf", "wf_over", "--wf", "wf_b599", "--wf", "wf_b600")
        got = [(c[0], c[3]) for c in cands_of(out) if c[0].startswith("run ")]
        expect(code == 0 and got == [("run wf_b600", "600 초")], f"run 후보 {got} (기대 wf_b600 600 초만)")

    def c_t14_other_stage(tmp):
        transcript(tmp, [human("시작")])
        wf(tmp, "wf_stage", [("a1", impact, 0, 600, "s1"), ("a2", edge, 700, 1300, "s2")])
        wf(tmp, "wf_retry", [("a1", impact, 0, 600, "r1"), ("a2", impact, 700, 1300, "r2")], journal=[
            {"type": "started", "key": "k1", "agentId": "a1", "label": "r1"},
            {"type": "failed", "key": "k1", "agentId": "a1"},
            {"type": "started", "key": "k1", "agentId": "a2", "label": "r2"},
            {"type": "result", "key": "k1", "agentId": "a2", "result": {"ok": True}}])
        code, out = friction(tmp, "--wf", "wf_stage", "--wf", "wf_retry")
        expect(code == 0 and [c for c in cands_of(out) if c[0].startswith("run ")] == [],
               f"다른 stage · 이전 시도 쌍이 후보가 됐다: {out}")

    def c_t14_unknown_stage_family(tmp):   # stage 미상(`?`) — 의존 순차(stage1-impl → stage3-revise)는 빼고 같은 라벨 앞 토막만 묶는다
        transcript(tmp, [human("시작")])
        wf(tmp, "wf_chain", [("a1", "구현자", 0, 600, "stage1-impl"), ("a2", "수정자", 700, 1300, "stage3-revise")])
        wf(tmp, "wf_items", [("b1", "구현자", 0, 600, "convert:in-1"), ("b2", "구현자", 700, 1300, "convert:in-2")])
        code, out = friction(tmp, "--wf", "wf_chain", "--wf", "wf_items")
        runs = [c for c in cands_of(out) if c[0].startswith("run ")]
        expect(code == 0 and [c[0] for c in runs] == ["run wf_items"], f"stage 미상 묶음 {runs}")
        expect("?:convert" in runs[0][2] and runs[0][3] == "600 초", f"원인 키 · 비용 {runs}")

    def c_t14_ambiguous_attempt(tmp):
        transcript(tmp, [human("시작")])
        wf(tmp, "wf_amb", [("a1", impact, 0, 600, "m1")], journal=[
            {"type": "started", "key": "k1", "agentId": "a1", "label": "m1"},
            {"type": "failed", "key": "k1", "agentId": "a1"}])
        code, out = friction(tmp, "--wf", "wf_amb")
        expect(code == 2 and no_verdict(out) and "시도 경계 모호" in out, f"exit {code}: {out}")

    def c_record_gap_warns(tmp):   # F-793 — 신호 종류마다 단독 입력 → 그 종류의 경고 한 줄(경계 = 대화록 첫 사건)
        reg = registry(tmp)
        for text, kind in (("UNRUN: 판정 불가\n", "UNRUN"), ("GATE-PASS contract_ok issues=3 verdict=revise\n", "GPT issues>0")):
            transcript(tmp, [human("시작", timestamp=ts(0)), *sig("s1", plug, text, 10)])
            code, out = friction(tmp, "--findings-root", reg)
            w = warns_of(out)
            expect(code == 0 and len(w) == 1 and w[0].startswith(f"⚠️ RECORD_GAP {kind} 1줄 — ") and "(대화록 첫 사건)" in w[0]
                   and out.splitlines()[-1] == T13_LINE, f"{kind} 단독: exit {code} · {out}")

    def c_record_gap_non_entry_names(tmp):   # F-986 — 경계 뒤 바뀐 것이 .md 이름 폴더 · 문법 밖 이름(notes.md · 두 자리 ID — 네 자리는 F-1001 뒤 정상 ID)뿐이면 새 엔트리 0 → 경고 그대로
        reg = registry(tmp)
        at = (t0 + datetime.timedelta(seconds=20)).timestamp()
        for name in ("F-902-dir.md", "notes.md", "F-90-two-digits.md"):
            p = os.path.join(reg, "entries", name)
            if name == "F-902-dir.md":
                os.makedirs(p)
            else:
                put(p, "---\nid: F-902\n---\n")
            os.utime(p, (at, at))
        transcript(tmp, [human("시작", timestamp=ts(0)), *sig("s1", plug, "UNRUN: 판정 불가\n", 10)])
        code, out = friction(tmp, "--findings-root", reg)
        w = warns_of(out)
        expect(code == 0 and len(w) == 1 and w[0].startswith("⚠️ RECORD_GAP UNRUN 1줄 — "), f"엔트리 아닌 이름만: exit {code} · {out}")

    def c_record_gap_quiet(tmp):   # F-793 — 경계 뒤 쓴 엔트리가 있으면 경고 없음
        reg = registry(tmp, ("F-001-a.md", 20))
        transcript(tmp, [human("시작", timestamp=ts(0)), *sig("s1", plug, "UNRUN: 판정 불가\n", 10)])
        code, out = friction(tmp, "--findings-root", reg)
        expect(code == 0 and not warns_of(out) and "RECORD_GAP 0 — 기록 신호 UNRUN 1줄 · 경계 뒤 쓴 엔트리 1개" in out, f"exit {code}: {out}")

    def c_record_gap_ignores(tmp):   # F-793 — 경계 직전 · issues=0 · 러너 run.sh · self-test · 플러그인 밖 명령은 0 · 양성 대조는 1
        reg = registry(tmp)
        rows = [human("시작", timestamp=ts(0)), *sig("p0", plug, "UNRUN: 직전\n", 99),
                *sig("p1", plug, "GATE-PASS contract_ok issues=0 verdict=accept\n", 150),
                *sig("p2", "bash tests/fixtures/x/run.sh; " + plug, "UNRUN: 러너\n", 150),
                *sig("p3", plug + " --self-test", "UNRUN: 시험\n", 150),
                *sig("p4", "python3 /opt/other/scripts/zz_not_plugin_tool.py", "UNRUN: 밖\n", 150),
                *sig("p5", "python3 /opt/other/bin/tool", "UNRUN: 밖\n", 150)]
        transcript(tmp, rows)
        code, out = friction(tmp, "--since", ts(100), "--findings-root", reg)
        expect(code == 0 and not warns_of(out) and "RECORD_GAP 0 — 기록 신호 없음" in out and "(--since)" in out, f"걸러야 할 신호: {out}")
        transcript(tmp, rows + sig("p6", plug, "UNRUN: 진짜\n", 150))
        code, out = friction(tmp, "--since", ts(100), "--findings-root", reg)
        expect(code == 0 and len(warns_of(out)) == 1 and warns_of(out)[0].startswith("⚠️ RECORD_GAP UNRUN 1줄"), f"양성 대조: {out}")

    def c_record_gap_gpt_log_read(tmp):   # GPT 판정 줄은 로그를 읽은 결과도 센다 · 시험 명령은 빼고 · UNRUN 은 플러그인 명령만
        reg = registry(tmp)
        log = "tail -5 /x/review/gpt-review.log"
        transcript(tmp, [human("시작", timestamp=ts(0)),
                         *sig("g1", log, "GATE-PASS contract_ok issues=4 verdict=revise\n", 10),
                         *sig("g2", plug + " --self-test", "GATE-PASS contract_ok issues=2 verdict=revise\n", 10),
                         *sig("g3", log, "UNRUN: 로그 속 줄\n", 10)])
        code, out = friction(tmp, "--findings-root", reg)
        w = warns_of(out)
        expect(code == 0 and len(w) == 1 and w[0].startswith("⚠️ RECORD_GAP GPT issues>0 1줄 — "), f"exit {code}: {out}")

    def c_record_gap_unreadable_entry(tmp):   # 읽을 수 없는 엔트리는 0개로 세지 않는다 — 미측정 한 줄 · 경고 없음
        if os.geteuid() == 0:   # root 는 잠긴 폴더도 읽는다
            return
        reg = registry(tmp)
        lock = os.path.join(tmp, "locked")
        os.makedirs(lock)
        put(os.path.join(lock, "real.md"), "---\nid: F-009\n---\n")
        os.symlink(os.path.join(lock, "real.md"), os.path.join(reg, "entries", "F-009-x.md"))
        transcript(tmp, [human("시작", timestamp=ts(0)), *sig("s1", plug, "UNRUN: 판정 불가\n", 10)])
        os.chmod(lock, 0)
        try:
            code, out = friction(tmp, "--findings-root", reg)
        finally:
            os.chmod(lock, 0o755)
        expect(code == 0 and not warns_of(out) and "RECORD_GAP 미측정 — 기록 신호 UNRUN 1줄 · 레지스트리 조회 실패(PermissionError)" in out,
               f"exit {code}: {out}")

    def c_record_gap_unreadable_entries_dir(tmp):   # F-793 — entries/ 폴더를 읽지 못하면 조회 실패다 · 0개로 세어 경고하지 않는다
        if os.geteuid() == 0:   # root 는 잠긴 폴더도 읽는다
            return
        reg = registry(tmp)
        transcript(tmp, [human("시작", timestamp=ts(0)), *sig("s1", plug, "UNRUN: 판정 불가\n", 10)])
        os.chmod(os.path.join(reg, "entries"), 0)
        try:
            code, out = friction(tmp, "--findings-root", reg)
        finally:
            os.chmod(os.path.join(reg, "entries"), 0o755)
        expect(code == 0 and not warns_of(out) and "RECORD_GAP 미측정 — 기록 신호 UNRUN 1줄 · 레지스트리 조회 실패(PermissionError)" in out,
               f"exit {code}: {out}")

    def c_record_gap_registry_eio(tmp):   # F-793 — 순회 지점 EIO · EACCES(주입)는 미측정 한 줄 — in-process 라 옛 pathlib 순회는 주입을 보지 못한다
        import errno
        rm, _ = _siblings()
        reg = registry(tmp)
        transcript(tmp, [human("시작", timestamp=ts(0)), *sig("s1", plug, "UNRUN: 판정 불가\n", 10)])
        path = os.path.join(tmp, "proj-a", sid + ".jsonl")
        real = os.scandir
        for code, kind in ((errno.EIO, "OSError"), (errno.EACCES, "PermissionError")):
            def bad(p=".", _code=code):
                if os.fspath(p).endswith(os.sep + "entries"):
                    raise OSError(_code, os.strerror(_code))
                return real(p)
            os.scandir = bad
            try:
                lines = record_gap_lines(rm, path, rm._epoch(ts(0)), "시험", reg)
            finally:
                os.scandir = real
            expect(len(lines) == 1 and lines[0].startswith(f"RECORD_GAP 미측정 — 기록 신호 UNRUN 1줄 · 레지스트리 조회 실패({kind})"), f"{kind}: {lines}")

    def c_record_gap_external_script(tmp):   # F-980 · S6 — 플러그인과 basename 이 같은 외부 절대 경로의 UNRUN 은 세지 않는다(friction 진입점)
        reg = registry(tmp)
        ext = f"python3 {tmp}/elsewhere/scripts/run_metrics.py sweep"
        transcript(tmp, [human("시작", timestamp=ts(0)), *sig("e1", ext, "UNRUN: 판정 불가\n", 10), *sig("p1", plug, "UNRUN: 판정 불가\n", 20)])
        code, out = friction(tmp, "--findings-root", reg)
        w = warns_of(out)
        expect(code == 0 and len(w) == 1 and "UNRUN 1줄" in w[0], f"exit {code}: {out}")

    def c_record_gap_shared(tmp):   # F-793 — end 와 friction 이 같은 계수 함수를 부른다(주입한 값이 두 출력에 나온다)
        import contextlib
        import io
        rm, _ = _siblings()
        reg = registry(tmp)
        transcript(tmp, [human("시작", timestamp=ts(0))])
        path = os.path.join(tmp, "proj-a", sid + ".jsonl")
        orig = rm.record_signals
        rm.record_signals = lambda *a, **k: ({"PROBE-SIG": 7}, "")
        try:
            nudge = rm.signal_nudge("fz-code", path, rm._epoch(ts(0)), {"FZ_FINDINGS_ROOT": reg}) or ""
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                code = cmd_friction(argparse.Namespace(session=sid, projects_root=tmp, wf=[], since=None, since_phase4=False, findings_root=reg))
        finally:
            rm.record_signals = orig
        expect(code == 0 and "기록 신호 PROBE-SIG 7줄" in nudge and "⚠️ RECORD_GAP PROBE-SIG 7줄" in buf.getvalue(),
               f"end: {nudge!r} · friction: {buf.getvalue()}")

    def ask(uid, header="Phase 4", labels=("진행", "중단"), question="이대로 진행할까요?"):
        return use(uid, "AskUserQuestion", {"questions": [{"question": question, "header": header, "multiSelect": False,
                                                            "options": [{"label": x, "description": ""} for x in labels]}]})

    def answer(uid, label, sec, question="이대로 진행할까요?", err=False, parsed=True):
        row = dict(res(uid, f'Your questions have been answered: "{question}"="{label}".', err), timestamp=ts(sec))
        if parsed:
            row["toolUseResult"] = {"questions": [], "answers": {question: label}}
        return row

    gpt_sig = "GATE-PASS contract_ok issues=2 verdict=revise\n"

    def c_since_phase4_blob_first(tmp):   # F-972 · F-981 — 승인 답의 시각 없는 api-request-blob 사본이 원본보다 먼저 와도 원본 답이 승인이다
        reg = registry(tmp)
        blob = {"type": "api-request-blob", "message": {"content": [
            {"type": "tool_result", "tool_use_id": "q1", "content": 'Your questions have been answered: "이대로 진행할까요?"="진행".'}]}}
        transcript(tmp, [human("시작", timestamp=ts(0)), *sig("s0", plug, "UNRUN: 판정 불가\n", 5), ask("q1"), blob, answer("q1", "진행", 10),
                         *sig("s1", plug, gpt_sig, 20)])
        code, out = friction(tmp, "--since-phase4", "--findings-root", reg)
        w = warns_of(out)
        expect(code == 0 and len(w) == 1 and w[0].startswith("⚠️ RECORD_GAP GPT issues>0 1줄") and "(마지막 Phase 4 승인)" in w[0],
               f"blob 먼저: exit {code} · {out}")

    def c_since_phase4(tmp):   # F-972 — 한 세션 두 시도: 앞 시도의 UNRUN 은 경계 밖 · 마지막 승인 뒤 GPT 신호 1 · 뒤 다른 header 질문은 경계가 아니다
        reg = registry(tmp)
        transcript(tmp, [human("시작", timestamp=ts(0)), ask("q1"), answer("q1", "진행", 10), *sig("s1", plug, "UNRUN: 판정 불가\n", 20),
                         ask("q2"), answer("q2", "진행", 30), *sig("s2", plug, gpt_sig, 40),
                         ask("q3", header="r3 처분", labels=("기록만",)), answer("q3", "기록만", 50)])
        code, out = friction(tmp, "--since-phase4", "--findings-root", reg)
        w = warns_of(out)
        expect(code == 0 and len(w) == 1 and w[0].startswith("⚠️ RECORD_GAP GPT issues>0 1줄") and "(마지막 Phase 4 승인)" in w[0]
               and ts(30)[:19] in w[0], f"경계 = 마지막 승인: exit {code} · {out}")
        code, out = friction(tmp, "--findings-root", reg)
        expect(code == 0 and len(warns_of(out)) == 2 and "(대화록 첫 사건)" in out, f"플래그 없이(대화록 첫 사건): {out}")

    def c_since_phase4_cancelled(tmp):   # F-972 — 승인 → 신호 → 뒤 Phase 4 질문에 커스텀 · 다른 id · 판독 불가 · 도구 거절 · '중단' → 경계는 앞 승인
        reg = registry(tmp)
        transcript(tmp, [human("시작", timestamp=ts(0)), *sig("s0", plug, "UNRUN: 앞\n", 5), ask("q1"), answer("q1", "진행", 10),
                         *sig("s1", plug, "UNRUN: 판정 불가\n", 20),
                         ask("q2"), answer("q2", "범위를 줄여서 다시", 30),
                         ask("q3"), answer("qx", "진행", 40),
                         ask("q4"), answer("q4", "진행", 50, parsed=False),
                         ask("q5"), answer("q5", "진행", 60, err=True),
                         ask("q6"), answer("q6", "중단", 70)])
        code, out = friction(tmp, "--since-phase4", "--findings-root", reg)
        w = warns_of(out)
        expect(code == 0 and len(w) == 1 and w[0].startswith("⚠️ RECORD_GAP UNRUN 1줄") and ts(10)[:19] in w[0], f"경계 = 앞 승인(10초): {out}")

    def c_since_phase4_resumed_copy(tmp):   # F-972 · F-981 — 재개 사본이 같은 id 의 질문 · 답을 뒤 시각으로 다시 실어도 경계는 첫 답(10초)
        reg = registry(tmp)
        transcript(tmp, [human("시작", timestamp=ts(0)), ask("q1"), answer("q1", "진행", 10), *sig("s1", plug, "UNRUN: 판정 불가\n", 20),
                         ask("q1"), answer("q1", "진행", 30)])
        code, out = friction(tmp, "--since-phase4", "--findings-root", reg)
        w = warns_of(out)
        expect(code == 0 and len(w) == 1 and w[0].startswith("⚠️ RECORD_GAP UNRUN 1줄") and ts(10)[:19] in w[0], f"재개 사본: {out}")

    def c_since_phase4_absent(tmp):   # F-972 — 승인 없음(자율 모드 등) → 경계 줄 + 대화록 시작 기준
        reg = registry(tmp)
        transcript(tmp, [human("시작", timestamp=ts(0)), *sig("s1", plug, "UNRUN: 판정 불가\n", 20)])
        code, out = friction(tmp, "--since-phase4", "--findings-root", reg)
        expect(code == 0 and "경계: 대화록 시작(Phase 4 승인 없음)" in out.splitlines() and len(warns_of(out)) == 1
               and "(대화록 첫 사건)" in out, f"승인 없음: {out}")

    def c_since_phase4_conflict(tmp):   # F-972 — --since 와 함께 → exit 2(경계가 둘)
        transcript(tmp, [human("시작", timestamp=ts(0))])
        code, out = friction(tmp, "--since-phase4", "--since", ts(0))
        expect(code == 2 and "함께 주지 않는다" in out and no_verdict(out), f"exit {code}: {out}")

    def c_record_gap_boundary(tmp):   # F-793 — 같은 고정 시각 자료로 end(시도 시작) · friction(기본값과 다른 --since) 경계를 지나게 한다
        rm, _ = _siblings()
        reg = registry(tmp, ("F-001-old.md", -100))
        path = os.path.join(tmp, "proj-a", sid + ".jsonl")
        env = {"FZ_FINDINGS_ROOT": reg}

        def both(sec):
            nudge = rm.signal_nudge("fz-code", path, rm._epoch(ts(sec)), env) or ""
            return nudge, friction(tmp, "--since", ts(sec), "--findings-root", reg)[1]
        transcript(tmp, [human("시작", timestamp=ts(0)), *sig("b1", plug, "UNRUN: 판정 불가\n", 100)])
        n, out = both(101)
        expect("FINDINGS_NUDGE" not in n and not warns_of(out) and "RECORD_GAP 0 — 기록 신호 없음" in out, f"직전 신호: {n} · {out}")
        n, out = both(99)
        expect(n.count("FINDINGS_NUDGE fz-code — 기록 신호 UNRUN 1줄") == 1 and len(warns_of(out)) == 1 and "(--since)" in out,
               f"직후 신호: {n} · {out}")
        old = os.path.join(reg, "entries", "F-001-old.md")
        at = (t0 + datetime.timedelta(seconds=200)).timestamp()
        os.utime(old, (at, at))   # 기존 엔트리에 재관측 절을 붙였다
        n, out = both(99)
        expect("FINDINGS_NUDGE" not in n and not warns_of(out) and "경계 뒤 쓴 엔트리 1개" in out, f"재관측 갱신 뒤: {n} · {out}")
        transcript(tmp, [human("시작", timestamp=ts(0)), *sig("b1", plug, "UNRUN: 판정 불가\n", "시각-깨짐")])
        n, out = both(99)
        expect("RECORD_SIGNALS 미측정 fz-code — 신호 줄의 시각 판독 불가" in n and "RECORD_GAP 미측정 — 신호 줄의 시각 판독 불가" in out,
               f"시각 손상: {n} · {out}")

    def tuse(uid, name, inp, sec):
        return dict(use(uid, name, inp), timestamp=ts(sec))

    def tres(uid, text, sec, err=False):
        return dict(res(uid, text, err), timestamp=ts(sec))

    def tsig(uid, cmd, text, sec, err=False):   # 시각 단 Bash 호출 + 결과 — 경계 셀용(sig 는 호출에 시각이 없다)
        return [tuse(uid, "Bash", {"command": cmd}, sec), tres(uid, text, sec, err)]

    def fzp(args, sec, **kw):   # 사람이 친 `/fz:fz <인자>` 슬래시 명령
        return human(f"<command-message>fz:fz</command-message>\n<command-name>/fz:fz</command-name>\n<command-args>{args}</command-args>",
                     timestamp=ts(sec), **kw)

    def queued_at(text, sec=None):
        row = {"type": "attachment", "attachment": {"type": "queued_command", "prompt": text, "origin": {"kind": "human"}}}
        return dict(row, timestamp=ts(sec)) if sec is not None else row

    def c_f972_two_attempts(tmp):   # F-972 — 한 세션 두 시도: 앞 시도의 T11 · T12 · T14 · 기록 신호는 뒤 시도 경계 밖 · 경계 없이는 전부(대조)
        reg = registry(tmp)
        first = [fzp("첫 요청", 0), ask("q1"), answer("q1", "진행", 10), human("조금 느려", timestamp=ts(11)),
                 tuse("d1", "Bash", {"command": "make test"}, 12), tres("d1", hook, 13, err=True),
                 tuse("d2", "Bash", {"command": "make test"}, 14), tres("d2", "ok", 15),
                 *[x for k in range(3) for x in tsig(f"g{k}", "git status", "clean", 16 + k)], *tsig("s1", plug, "UNRUN: 판정 불가\n", 25)]
        second = [fzp("다시 해줘", 30), ask("q2"), answer("q2", "진행", 40), *tsig("e1", "ls", "a", 41)]
        transcript(tmp, first + second)
        code, out = friction(tmp, "--since-phase4", "--findings-root", reg)
        expect(code == 0 and cands_of(out) == [] and "후보 0" in out.splitlines() and not warns_of(out)
               and f"경계 {ts(40)}(마지막 Phase 4 승인)" in out, f"뒤 시도 경계: exit {code} · {out}")
        code, out = friction(tmp, "--findings-root", reg)
        got = sorted(c[1] for c in cands_of(out))
        expect(code == 0 and got == ["T11", "T12", "T14"] and len(warns_of(out)) == 1, f"경계 없이(대조): {got} · {out}")

    def c_f972_no_question_retry(tmp):   # F-972 — 질문 없이 다시 시작한 시도: 마지막 /fz 프롬프트가 승인보다 늦으면 그것이 경계 · 뒤 신호는 센다
        reg = registry(tmp)
        rows = [fzp("첫 요청", 0), ask("q1"), answer("q1", "진행", 10), human("또 느려", timestamp=ts(15)),
                *tsig("s1", plug, "UNRUN: 판정 불가\n", 20), fzp("이어서 해줘", 30)]
        transcript(tmp, rows)
        code, out = friction(tmp, "--since-phase4", "--findings-root", reg)
        expect(code == 0 and cands_of(out) == [] and not warns_of(out) and f"경계 {ts(30)}(마지막 /fz 프롬프트)" in out,
               f"질문 없는 재시도: exit {code} · {out}")
        transcript(tmp, rows + [*tsig("s2", plug, "UNRUN: 뒤 시도\n", 40), human("또 느려", timestamp=ts(41))])
        code, out = friction(tmp, "--since-phase4", "--findings-root", reg)
        w = warns_of(out)
        expect(code == 0 and len(w) == 1 and w[0].startswith("⚠️ RECORD_GAP UNRUN 1줄") and f"경계 {ts(30)}(마지막 /fz 프롬프트)" in w[0]
               and sorted(c[4] for c in cands_of(out) if c[1] == "T11") == ["L10", "L10"], f"뒤 시도 신호(양성): {out}")

    def c_f972_t11_boundary(tmp):   # F-972 — T11 은 경계 앞 프롬프트를 세지 않는다 · 경계 뒤 사람 프롬프트 · queued 는 센다
        transcript(tmp, [human("앞 시도가 느려", timestamp=ts(0)), ask("q1"), answer("q1", "진행", 10),
                         human("이번엔 과한 대기", timestamp=ts(20)), queued_at("왜 이렇게 오래 걸려", 25)])
        code, out = friction(tmp, "--since-phase4")
        got = sorted((c[2], c[4]) for c in cands_of(out) if c[1] == "T11")
        expect(code == 0 and got == [("과한", "L4"), ("오래", "L5"), ("왜 이렇게", "L5")], f"경계 뒤 T11 만: {got} · {out}")
        code, out = friction(tmp)
        expect(("느려", "L1") in [(c[2], c[4]) for c in cands_of(out)], f"경계 없이(대조): {out}")

    def c_f972_t12_t14_boundary(tmp):   # F-972 — T12 쌍 · T14 반복은 경계 뒤 호출만(앞 2 + 뒤 3 → 3 회 · 앞 거부 쌍은 후보 아님)
        rows = [human("시작", timestamp=ts(0)), tuse("d1", "Bash", {"command": "make a"}, 1), tres("d1", hook, 2, err=True),
                tuse("d2", "Bash", {"command": "make a"}, 3), tres("d2", "ok", 4),
                *[x for k in range(2) for x in tsig(f"p{k}", "git status", "c", 5 + k)], ask("q1"), answer("q1", "진행", 10),
                *[x for k in range(3) for x in tsig(f"n{k}", "git status", "c", 11 + k)],
                tuse("w1", "Write", {"file_path": "/x", "content": "y"}, 20), tres("w1", hook.replace("Bash", "Write"), 21, err=True),
                tuse("w2", "Write", {"file_path": "/x", "content": "y"}, 22), tres("w2", "written", 23)]
        transcript(tmp, rows)
        code, out = friction(tmp, "--since-phase4")
        got = sorted((c[1], c[2], c[3]) for c in cands_of(out))
        expect(code == 0 and got == [("T12", "Write · guard-x P1", "1 회"), ("T14", "git status", "3 회")], f"경계 뒤 T12 · T14: {got} · {out}")
        code, out = friction(tmp)
        got = sorted((c[1], c[2], c[3]) for c in cands_of(out))
        expect(("T14", "git status", "5 회") in got and ("T12", "Bash · guard-x P1", "1 회") in got, f"경계 없이(대조): {got}")

    def c_f972_compact_resume(tmp):   # F-972 — 압축 요약 · 시각 없는 요청 사본 · 같은 uuid 의 재개 사본은 경계를 옮기지 않고 T11 도 아니다
        reg = registry(tmp)
        fz = fzp("왜 이렇게 오래 걸렸는지 봐줘", 0, uuid="u-fz1")
        summary = human("<command-name>/fz:fz</command-name> 왜 이렇게 오래 — 이전 대화 요약", isCompactSummary=True, timestamp=ts(30))
        blob = {"type": "api-request-blob", "message": {"role": "user", "content": fz["message"]["content"]}}
        transcript(tmp, [fz, ask("q1"), answer("q1", "진행", 10), *tsig("s1", plug, "UNRUN: 판정 불가\n", 20), summary, blob,
                         dict(fz, timestamp=ts(40)), human("또 느려", timestamp=ts(50))])
        code, out = friction(tmp, "--since-phase4", "--findings-root", reg)
        w = warns_of(out)
        expect(code == 0 and len(w) == 1 and w[0].startswith("⚠️ RECORD_GAP UNRUN 1줄") and f"경계 {ts(10)}(마지막 Phase 4 승인)" in w[0],
               f"경계 = 승인(10초): {out}")
        got = sorted(c[2] for c in cands_of(out) if c[1] == "T11")
        expect(got == ["느려", "또"], f"요약 · 사본 낱말 제외 · 뒤 프롬프트만: {got}")

    def c_boundary_unstamped(tmp):   # 경계가 있는데 시각 없는 호출 · 프롬프트 — 앞뒤를 모른다 · 뺀 수를 밝힌다(조용히 0 으로 읽히지 않게)
        transcript(tmp, [human("시작", timestamp=ts(0)), ask("q1"), answer("q1", "진행", 10), human("또 느려"), use("u1", "Bash", {"command": "ls"})])
        code, out = friction(tmp, "--since-phase4")
        expect(code == 0 and "경계 판정 불가 — 시각 없는 줄 3개(후보 · 시간 줄에서 뺐다)" in out.splitlines(), f"시각 없는 줄: {out}")

    def c_f1029_directive(tmp):   # F-1029 — finding 범주 낱말 둘 이상을 담은 문장(기록 지시문)의 낱말은 T11 아님 · 다른 문장 · 범주 하나뿐인 불만은 센다
        transcript(tmp, [human("하면서 실수, 홀, 병목, 과한 하네스 등등 개선할 가치가 있는것들은 finding 기록해줘"),
                         queued_at("진행하면서 쓸때없이 오래 걸린 부분 (병목), 또는 과한 하네서가 있거나 실수, 홀 등은 기록해줘"),
                         human("이거 과하게 물어보는거 같아. 실수, 홀, 과한 하네스는 기록해줘"),
                         human("병목이 뭔지 왜 이렇게 오래걸리는지 분석해줘")])
        code, out = friction(tmp)
        got = sorted((c[2], c[4]) for c in cands_of(out) if c[1] == "T11")
        expect(code == 0 and got == [("과하", "L3"), ("오래", "L4"), ("왜 이렇게", "L4")], f"지시문 제외: {got} · {out}")

    def c_f793_t5(tmp):   # F-793 T5 — UNRUN 머리 줄 없는 플러그인 검사기 exit 2 는 1줄 · UNRUN 머리와 함께면 한 번 · 플러그인 밖 · exit 1 은 0
        reg = registry(tmp)
        transcript(tmp, [human("시작", timestamp=ts(0)), *tsig("x1", plug, "Exit code 2\n⛔ 판정 불가 — 입력 없음", 5, err=True)])
        code, out = friction(tmp, "--findings-root", reg)
        w = warns_of(out)
        expect(code == 0 and len(w) == 1 and w[0].startswith("⚠️ RECORD_GAP UNRUN 1줄"), f"머리 없는 exit 2: {out}")
        transcript(tmp, [human("시작", timestamp=ts(0)), *tsig("x1", plug, "Exit code 2\nUNRUN: 판정 불가", 5, err=True),
                         *tsig("x2", "grep -q x y", "Exit code 2\n", 6, err=True), *tsig("x3", plug, "Exit code 1\n⛔ 위반", 7, err=True),
                         *tsig("x4", plug, "로그 인용: Exit code 2\n끝", 8)])
        code, out = friction(tmp, "--findings-root", reg)
        w = warns_of(out)
        expect(code == 0 and len(w) == 1 and w[0].startswith("⚠️ RECORD_GAP UNRUN 1줄"), f"중복 · 밖 · exit 1 · 본문 인용 제외: {out}")

    def c_f1031_timeout_line(tmp):   # F-1031 — 한도 표지가 머리 · 출력 뒤 어디든 호출이 한도에 닿으면 걸림 · 인용(짧은 호출)은 아님 · 상위 3 은 AskUserQuestion 을 뺀다
        th = "Command did not complete within its 600s timeout and was moved to the background (ID: b1)."
        transcript(tmp, [human("시작", timestamp=ts(0)),
                         {"type": "assistant", "timestamp": ts(60), "message": {"content": [{"type": "text", "text": "본다"}]}},
                         tuse("a1", "Bash", {"command": "make test"}, 60), tres("a1", th, 660),
                         tuse("a2", "Bash", {"command": "grep -n x log"}, 720), tres("a2", f"12: {th}", 722),
                         dict(ask("q1"), timestamp=ts(780)), answer("q1", "진행", 1500),
                         tuse("a3", "Agent", {"prompt": "x"}, 1560), tres("a3", "done", 1680),
                         tuse("a4", "Bash", {"command": "make long"}, 1690), tres("a4", f"part 1\n{th}", 2290)])
        code, out = friction(tmp)
        lines = out.splitlines()
        expect(code == 0 and "전경 한도 걸림 2건 · 정체 1200초 · L3 · L11 · 긴 호출 상위 3: Bash 600초 L3 · Bash 600초 L11 · Agent 120초 L9" in lines,
               f"한도 걸림 줄: {out}")
        expect("구간 시간 — 벽시계 38.2분 · 모델 4.1분 · 도구 22.0분 · 사용자 12.0분 · 기타 0.0분" in lines, f"구간 시간 줄: {out}")
        expect(lines[-1] == T13_LINE, f"T13 줄이 끝이 아니다: {out}")

    th6 = "Command did not complete within its 600s timeout and was moved to the background (ID: b1)."
    th2 = "Command did not complete within its 120s timeout and was moved to the background (ID: b2)."

    def fg_rows(out):
        return [c for c in cands_of(out) if c[1] == "T14" and ("전경" in c[2])]

    def c_f1031_limit_row(tmp):   # F-1031 — 한도 걸림 1건 → T14 후보 행(원인 키 = 도구 · 한도 · 비용 = 호출 길이) · 요약 줄도 그대로
        transcript(tmp, [human("시작", timestamp=ts(0)), tuse("a1", "Bash", {"command": "make test"}, 10), tres("a1", th2, 130)])
        code, out = friction(tmp)
        expect(code == 0 and fg_rows(out) == [["session", "T14", "전경 한도 걸림 · Bash 120초 한도", "120 초", "L2", UNCHECKED]], f"걸림 행: {out}")
        expect(any(ln.startswith("전경 한도 걸림 1건 · 정체 120초 · L2") for ln in out.splitlines()), f"요약 줄: {out}")

    def c_f1031_long_row(tmp):   # 한도 표지 없는 10분 넘는 전경 호출 → 후보 행 · 10분 미만은 행 없음
        transcript(tmp, [human("시작", timestamp=ts(0)), tuse("a1", "Agent", {"prompt": "x"}, 10), tres("a1", "done", 710),
                         tuse("a2", "Bash", {"command": "make"}, 720), tres("a2", "ok", 1310)])
        code, out = friction(tmp)
        expect(code == 0 and fg_rows(out) == [["session", "T14", "긴 전경 호출 · Agent", "700 초", "L2", UNCHECKED]], f"긴 호출 행: {out}")

    def t3_rows(out):
        return [c for c in cands_of(out) if c[1] == "T3"]

    art = "python3 scripts/check_evidence_slots.py --step-artifact code/step-1.md"

    def c_f1089_commit_row(tmp):   # F-1089 — 커밋 3 · 검사 1 → T3 한 행(차이 2 · 증거 = 커밋 줄 셋)
        transcript(tmp, [human("시작", timestamp=ts(0)), tuse("a1", "Bash", {"command": art}, 10), tres("a1", "ok", 11),
                         tuse("a2", "Bash", {"command": "git -C /w commit -q -F m.txt"}, 20), tres("a2", "ok", 21),
                         tuse("a3", "Bash", {"command": "git add x\ngit commit -m 'a'"}, 30), tres("a3", "ok", 31),
                         tuse("a4", "Bash", {"command": "cd /w && git commit -q -F n.txt"}, 40), tres("a4", "ok", 41)])
        code, out = friction(tmp)
        expect(code == 0 and t3_rows(out) == [["session", "T3", "Step 산출물 검사 없이 커밋", "2 건", "L6 · L8", UNCHECKED]], f"T3 행: {out}")

    def c_f1089_late_recheck_row(tmp):   # 커밋 둘 뒤에 검사를 셋 몰아 돌려도(횟수는 검사가 많다) 검사 없이 들어간 둘째 커밋은 행에 남는다
        transcript(tmp, [human("시작", timestamp=ts(0)), tuse("a1", "Bash", {"command": art}, 10), tres("a1", "ok", 11),
                         tuse("a2", "Bash", {"command": "git commit -q -F m.txt"}, 20), tres("a2", "ok", 21),
                         tuse("a3", "Bash", {"command": "git commit -q -F n.txt"}, 30), tres("a3", "ok", 31),
                         tuse("a4", "Bash", {"command": art}, 40), tres("a4", "ok", 41),
                         tuse("a5", "Bash", {"command": art}, 50), tres("a5", "ok", 51)])
        code, out = friction(tmp)
        expect(code == 0 and t3_rows(out) == [["session", "T3", "Step 산출물 검사 없이 커밋", "1 건", "L6", UNCHECKED]], f"늦은 재검사: {out}")

    def c_f1089_no_row(tmp):   # 같은 수 · 검사 0 시도 · 인용 · 패턴 속 'git commit' · commit-tree · 같은 명령에서 init 한 임시 저장소 커밋 → T3 행 없음
        transcript(tmp, [human("시작", timestamp=ts(0)), tuse("a1", "Bash", {"command": art}, 10), tres("a1", "ok", 11),
                         tuse("a2", "Bash", {"command": "git commit -q -F m.txt"}, 20), tres("a2", "ok", 21),
                         tuse("a3", "Bash", {"command": "grep -n 'git commit' notes.md"}, 30), tres("a3", "ok", 31),
                         tuse("a4", "Bash", {"command": "echo git commit-tree"}, 40), tres("a4", "ok", 41),
                         tuse("a5", "Bash", {"command": "git commit-tree HEAD^{tree}"}, 50), tres("a5", "ok", 51),
                         tuse("a6", "Bash", {"command": "git -C r init -q && git -C r -c user.name=t commit -qm b"}, 60), tres("a6", "ok", 61)])
        code, out = friction(tmp)
        expect(code == 0 and t3_rows(out) == [], f"같은 수 · 인용: {out}")
        transcript(tmp, [human("시작", timestamp=ts(0)), tuse("b1", "Bash", {"command": "git commit -m x"}, 10), tres("b1", "ok", 11),
                         tuse("b2", "Bash", {"command": "git commit -m y"}, 20), tres("b2", "ok", 21)])
        code, out = friction(tmp)
        expect(code == 0 and t3_rows(out) == [], f"검사 0 시도: {out}")

    def chain(*cmds):   # 시각 단 Bash 호출 여럿 — 10초 간격 · 첫 줄은 사람 프롬프트라 k 번째 호출은 L(2k)
        rows = [human("시작", timestamp=ts(0))]
        for k, c in enumerate(cmds, 1):
            rows += tsig(f"c{k}", c, "ok", 10 * k)
        return rows

    def c_f1109_order(tmp):   # F-1109 — 한 호출에서 커밋 뒤에 적힌 검사는 다음 커밋의 것이다: 첫 커밋(L2)이 미검사 · 둘째는 아님 · 검사가 먼저면 행 없음
        transcript(tmp, chain(f"git commit -q -F a.txt && {art}", "git commit -q -F b.txt"))
        code, out = friction(tmp)
        expect(code == 0 and t3_rows(out) == [["session", "T3", "Step 산출물 검사 없이 커밋", "1 건", "L2", UNCHECKED]], f"커밋 뒤 검사: {out}")
        transcript(tmp, chain(f"{art} && git commit -q -F a.txt", art, "git commit -q -F b.txt"))
        code, out = friction(tmp)
        expect(code == 0 and t3_rows(out) == [], f"검사 뒤 커밋(대조): {out}")

    gpt_review = 'W=/w; bash "$W/scripts/gpt-call.sh" review --cd "$W" --out r.md'

    def c_f1115_repair(tmp):   # F-1115 — 커밋이 있은 뒤의 리뷰 · validate 수리 커밋은 T3 행이 아니다
        transcript(tmp, chain(art, "git commit -q -F s1.txt", gpt_review, "git commit -q -F fix1.txt",
                              "cd /w && bash scripts/gpt-call.sh validate --cd /w", "git commit -q -F fix2.txt"))
        code, out = friction(tmp)
        expect(code == 0 and t3_rows(out) == [], f"리뷰 수리 커밋: {out}")

    def c_f1115_step_kept(tmp):   # F-1115 — Step 커밋은 계속 센다: 리뷰 글자만 인용한 명령 뒤 · 리뷰 단계에서 새 산출물을 쓴 Step · 커밋 전에 한 리뷰 뒤
        transcript(tmp, chain(art, "git commit -q -F s1.txt", "grep -n 'gpt-call.sh review' notes.md", "git commit -q -F s2.txt",
                              gpt_review, "cat > /d/code/step-3.md <<'E'\n# S3\nE", "git commit -q -F s3.txt", "git commit -q -F fix.txt"))
        code, out = friction(tmp)
        expect(code == 0 and t3_rows(out) == [["session", "T3", "Step 산출물 검사 없이 커밋", "2 건", "L8 · L14", UNCHECKED]], f"Step 커밋: {out}")
        for write in ("tee /d/code/step-3.md < draft.md", "python3 - <<'E'\nopen('/d/code/step-3.md', 'w').write(t)\nE",
                      "python3 - <<'E'\nPath(\"/d/code/step-3.md\").write_text(t)\nE"):   # 다른 꼴로 쓴 산출물도 산출물이다
            transcript(tmp, chain(art, "git commit -q -F s1.txt", gpt_review, write, "git commit -q -F s3.txt"))
            code, out = friction(tmp)
            expect([r[4] for r in t3_rows(out)] == ["L10"], f"{write[:24]}: {out}")
        transcript(tmp, chain(gpt_review, "git commit -q -F s1.txt", art, "git commit -q -F s2.txt"))
        code, out = friction(tmp)
        expect([r[4] for r in t3_rows(out)] == ["L4"], f"커밋 전에 한 리뷰: {out}")

    def c_f1063_long_question(tmp):   # F-1063 — 321자 질문의 답 키가 앞 239자 + … 로 잘려 와도 경계 = 그 승인 시각 · 다른 질문의 잘린 키는 승인이 아니다
        reg, q = registry(tmp), "이대로 진행할까요? " + "가" * 310
        for key, at, why in ((q[:239] + "…", 40, "잘린 키"), ("다른 질문…", 10, "다른 질문")):
            row = answer("q2", "진행", 40)
            row["toolUseResult"]["answers"] = {key: "진행"}
            transcript(tmp, [human("시작", timestamp=ts(0)), ask("q1"), answer("q1", "진행", 10), ask("q2", question=q), row,
                             *tsig("s1", plug, "UNRUN: 판정 불가\n", 50)])
            code, out = friction(tmp, "--since-phase4", "--findings-root", reg)
            expect(len(q) == 321 and code == 0 and f"경계 {ts(at)}(마지막 Phase 4 승인)" in out, f"{why}({len(q)}자): {out}")

    grumble = "겨우 이거하는데 왜이렇게 오래걸린거야? 이해가 안가네"

    def c_f1275_signal(tmp):   # F-1275 — 비용 불평 프롬프트는 기록 신호다(재개 사본은 한 번) · 엔트리를 쓰면 조용하고 · 화면 얘기는 신호가 아니다
        reg = registry(tmp)
        row = human(grumble, timestamp=ts(20), uuid="u-1")
        transcript(tmp, [human("설명 문구는 필요없어. 왜 이렇게 작성했는지도 알려줘", timestamp=ts(5)), row, dict(row, timestamp=ts(30))])
        code, out = friction(tmp, "--findings-root", reg)
        expect(code == 0 and [w.split(" — ")[0] for w in warns_of(out)] == ["⚠️ RECORD_GAP 사용자 불평 1줄"], f"불평 신호: {out}")
        code, out = friction(tmp, "--since", ts(35), "--findings-root", reg)
        expect(code == 0 and not warns_of(out), f"경계 앞 불평: {out}")
        code, out = friction(tmp, "--findings-root", registry(tmp, ("F-002-new.md", 60)))
        expect(code == 0 and not warns_of(out) and "기록 신호 사용자 불평 1줄 · 경계 뒤 쓴 엔트리 1개" in out, f"엔트리 쓴 뒤: {out}")

    def c_f1275_disposal(tmp):   # F-1275 — 후보를 낸 friction 은 처분 한 줄을 요구하고, 그 줄 없이 다음 턴이 오면 누락 경고 · 적었거나 후보 0 이면 조용하다
        def said(text):
            return {"type": "assistant", "timestamp": ts(40), "message": {"content": [{"type": "text", "text": text}]}}

        run_line = "python3 scripts/findings_candidates.py friction --session x"
        cand, zero = "후보 | session | T11 | 오래 | 1 회 | L1 | 미확인", "후보 0"
        for result, report, missing in ((cand, "끝났다.", True), (cand, "안 적음: 사유는 나중에", False), (cand, "안 적음 — <사유>", True), (cand, "- 적음 F-1234", False),
                                        (cand, "적음 여부는 다음에 정한다", True), (zero, "끝났다.", False)):
            transcript(tmp, [human("시작", timestamp=ts(0)), *tsig("f1", run_line, result, 30), said(report), human("다음", timestamp=ts(50))])
            code, out = friction(tmp)
            expect(code == 0 and ("⚠️ 기록 처분 누락 — L3" in out) is missing and "기록 처분 필요" not in out, f"{result[:6]} · {report}: {out}")
        transcript(tmp, [human(grumble, timestamp=ts(0)), *tsig("f1", run_line, cand, 30)])
        code, out = friction(tmp, "--findings-root", registry(tmp))
        expect(code == 0 and "기록 처분 필요 — 후보 1 · 경고 1" in out and "누락" not in out and out.splitlines()[-1] == T13_LINE, f"처분 요구 줄: {out}")

    def c_f1031_no_row(tmp):   # 걸림 0 · 짧은 호출 · 한도 문구를 인용한 짧은 호출 · 긴 사용자 답 대기 → 전경 행 없음 · `후보 0`
        transcript(tmp, [human("시작", timestamp=ts(0)), tuse("a1", "Bash", {"command": "grep -n x log"}, 10), tres("a1", f"3: {th6}", 12),
                         dict(ask("q1"), timestamp=ts(20)), answer("q1", "진행", 2000),
                         tuse("a2", "Bash", {"command": "ls"}, 2010), tres("a2", "x", 2011)])
        code, out = friction(tmp)
        expect(code == 0 and not fg_rows(out) and "후보 0" in out.splitlines(), f"행 없음: {out}")

    def c_f1031_multi_top3(tmp):   # 걸림 2건은 행마다 · 걸림 밖 긴 호출 5건은 길이 순 상위 3 · 걸림 호출을 긴 호출로 두 번 내지 않는다
        rows, t = [human("시작", timestamp=ts(0))], 10
        th15 = th6.replace("600s", "1500s")   # 가장 긴 호출이 걸림이다 — 걸림을 긴 호출에서 빼지 않으면 상위 3 에 끼어든다
        for uid, name, d, text in (("h1", "Bash", 1500, th15), ("l1", "Agent", 650, "a"), ("l2", "Bash", 900, "b"), ("h2", "Bash", 120, th2),
                                   ("l3", "Agent", 610, "c"), ("l4", "Bash", 1200, "d"), ("l5", "Agent", 800, "e")):
            rows += [tuse(uid, name, {"command": "x"} if name == "Bash" else {"prompt": "x"}, t), tres(uid, text, t + d)]
            t += d + 5
        transcript(tmp, rows)
        code, out = friction(tmp)
        got = [(c[2], c[3], c[4]) for c in fg_rows(out)]
        want = [("전경 한도 걸림 · Bash 1500초 한도", "1500 초", "L2"), ("전경 한도 걸림 · Bash 120초 한도", "120 초", "L8"),
                ("긴 전경 호출 · Bash", "1200 초", "L12"), ("긴 전경 호출 · Bash", "900 초", "L6"), ("긴 전경 호출 · Agent", "800 초", "L14")]
        expect(code == 0 and got == want, f"행 {got} (기대 {want}) · {out}")

    def c_f1033_burst_line(tmp):   # F-1033 — 측정 규칙 그대로: Bash · Read · 5초 미만 · 조회 동사 설명 · 앞 끝에서 30초 안 · 4개 이상 이어진 묶음
        rows, clock = [human("시작", timestamp=ts(0))], [10]

        def call(uid, name, inp, d=1, gap=5):
            clock[0] += gap
            rows.extend([tuse(uid, name, inp, clock[0]), tres(uid, "x", clock[0] + d)])
            clock[0] += d
        call("r1", "Read", {"file_path": "/a"})
        call("r2", "Bash", {"command": "sed -n 1p a", "description": "Show first line"})
        call("r3", "Bash", {"command": "ls", "description": "List files"})
        call("r4", "Read", {"file_path": "/b"})
        call("r5", "Bash", {"command": "find . -name x"})                       # 설명 없음 — 명령이 조회 동사(find)로 시작
        call("b1", "Bash", {"command": "make", "description": "Build app"})     # 조회 아님 — 묶음을 끊는다
        for k in range(3):
            call(f"r{6 + k}", "Read", {"file_path": f"/c{k}"})                  # 3개 — 묶음 아님
        call("r9", "Read", {"file_path": "/f"}, gap=40)                          # 30초 넘게 떨어짐
        call("s1", "Bash", {"command": "cat a", "description": "Read slow"}, d=9)   # 5초 넘음
        transcript(tmp, rows)
        code, out = friction(tmp)
        line = next((x for x in out.splitlines() if x.startswith("조회 직렬 묶음")), "")
        expect(code == 0 and line == "조회 직렬 묶음 1개 · 호출 합 5 · L2~L10(5) · 설명 없는 Bash 1/5", f"묶음 줄: {line!r} · {out}")

    def c_f1033_parallel_not_serial(tmp):   # 한 메시지에서 함께 띄운 Read 5개(시작이 앞 호출 끝보다 이르다)는 직렬 묶음이 아니다
        rows = [human("시작", timestamp=ts(0))]
        rows += [tuse(f"p{k}", "Read", {"file_path": f"/p{k}"}, 20) for k in range(5)]
        rows += [tres(f"p{k}", "x", 21 + k * 0.2) for k in range(5)]
        transcript(tmp, rows)
        code, out = friction(tmp)
        line = next((x for x in out.splitlines() if x.startswith("조회 직렬 묶음")), "")
        expect(code == 0 and line == "조회 직렬 묶음 0개 · 호출 합 0 · 설명 없는 Bash 0/0", f"병렬 묶음 줄: {line!r} · {out}")

    def c_f1033_unfinished_not_serial(tmp):   # 끝 시각이 없는 함께 띄운 Read 5개 · 오래 도는 호출과 겹친 짧은 Read 5개는 직렬 묶음이 아니다
        reads = lambda t: [tuse(f"p{k}", "Read", {"file_path": f"/p{k}"}, t + k * 2) for k in range(5)]
        done = lambda t: [tres(f"p{k}", "x", t + 1 + k * 2) for k in range(5)]
        slow = [tuse("s", "Bash", {"command": "make", "description": "Build app"}, 10), tres("s", "x", 100)]
        for name, rows in (("끝 없음", reads(20)), ("겹침", slow + [r for pair in zip(reads(20), done(20)) for r in pair])):
            transcript(tmp, [human("시작", timestamp=ts(0))] + rows)
            code, out = friction(tmp)
            line = next((x for x in out.splitlines() if x.startswith("조회 직렬 묶음")), "")
            expect(code == 0 and line.startswith("조회 직렬 묶음 0개"), f"{name}: {line!r} · {out}")

    def c_t13_unmeasured(tmp):
        transcript(tmp, [human("시작")])
        code, out = friction(tmp)
        expect(code == 0 and out.splitlines()[-1] == T13_LINE and "후보 0" in out.splitlines(), f"후보 0 때 T13 줄: {out}")
        expect(T14_NO_WF_LINE in out.splitlines(), f"--wf 없는데 T14 순차 미측정 줄이 없다: {out}")
        transcript(tmp, [human("오래 걸린다")])
        code, out = friction(tmp)
        expect(code == 0 and cands_of(out) and out.splitlines()[-1] == T13_LINE, f"후보 있을 때 T13 줄: {out}")

    def c_no_transcript(tmp):
        put(os.path.join(tmp, "proj-a", "other-session.jsonl"), jl([human("오래")]))
        code, out = friction(tmp)
        expect(code == 2 and no_verdict(out) and "대화록 없음" in out, f"exit {code}: {out}")
        code, out = run(["friction", "--session", "../proj-a/other-session", "--projects-root", tmp])
        expect(code == 2 and no_verdict(out), f"세션 id 꼴 아님 exit {code}: {out}")

    def c_wf_ambiguous(tmp):
        transcript(tmp, [human("시작")])
        for proj in ("proj-a", "proj-b"):
            wf(tmp, "wf_dup", [("a1", impact, 0, 600, "d1")], proj=proj)
        code, out = friction(tmp, "--wf", "wf_dup")
        expect(code == 2 and no_verdict(out) and "2개 — 모호" in out, f"두 프로젝트 exit {code}: {out}")
        code, out = friction(tmp, "--wf", "wf_none")
        expect(code == 2 and no_verdict(out) and "없다" in out, f"없는 run exit {code}: {out}")

    def c_no_writes(tmp):
        transcript(tmp, [human("오래"), use("b1", "Bash", {"command": "ls"}), res("b1", hook, True),
                         use("b2", "Bash", {"command": "ls"}), res("b2", "ok")])
        wf(tmp, "wf_alpha", [("a1", impact, 0, 600, "w1"), ("a2", impact, 600, 1500, "w2")])
        put(os.path.join(tmp, "ledger.md"), LEDGER_FIXTURE)
        put(os.path.join(tmp, "rules.md"), RULES_FIXTURE)
        cache = SCRIPT_DIR / "__pycache__"
        before = (snapshot(tmp), snapshot(cache) if cache.is_dir() else [])
        # 바이트코드 막기도 이 도구가 한다 — 환경 변수 없이 돌리고 캐시 자리(PYTHONPYCACHEPREFIX)를 따로 둔 폴더로 돌려,
        # 형제 모듈(run_metrics · fz_wf_metrics · fz_wf_view)의 .pyc 가 어디에도 안 생기는지 본다(표준 라이브러리 .pyc 는 셈 밖)
        with tempfile.TemporaryDirectory(prefix="fzcand-pyc-") as pyc:
            code1, out1 = run(["friction", "--session", sid, "--projects-root", tmp, "--wf", "wf_alpha"], pyc_prefix=pyc)
            code2, out2 = run(["sweep", "--ledger", os.path.join(tmp, "ledger.md"), "--current-gen", "model-b",
                               "--rules-file", os.path.join(tmp, "rules.md")], pyc_prefix=pyc)
            sibling_pyc = sorted(f for _, _, fs in os.walk(pyc) for f in fs
                                 if f.startswith(("run_metrics.", "fz_wf_metrics.", "fz_wf_view.", "findings_candidates.")))
        after = (snapshot(tmp), snapshot(cache) if cache.is_dir() else [])
        expect(code1 == 0 and cands_of(out1) and code2 == 0 and cands_of(out2), f"후보가 나와야 한다: {out1} {out2}")
        expect(before[0] == after[0], f"임시 폴더가 바뀌었다: {sorted(set(after[0]) ^ set(before[0]))}")
        expect(before[1] == after[1], f"scripts/__pycache__ 가 바뀌었다: {sorted(set(after[1]) ^ set(before[1]))}")
        expect(not sibling_pyc, f"형제 모듈 바이트코드가 쓰였다: {sibling_pyc}")

    def c_projects_root(tmp):
        home = os.path.join(tmp, "home")
        alt = os.path.join(tmp, "alt")
        put(os.path.join(home, ".claude", "projects", "proj-h", sid + ".jsonl"), jl([human("조금 느려")]))
        put(os.path.join(alt, "proj-x", sid + ".jsonl"), jl([human("오래 걸린다")]))
        env = dict(os.environ, HOME=home)
        code, out = run(["friction", "--session", sid, "--projects-root", alt], env)
        keys = [c[2] for c in cands_of(out) if c[1] == "T11"]
        expect(code == 0 and keys == ["오래"], f"--projects-root 루트를 안 읽었다: {keys} · {out}")
        code, out = run(["friction", "--session", sid], env)
        keys = [c[2] for c in cands_of(out) if c[1] == "T11"]
        expect(code == 0 and keys == ["느려"], f"기본 루트(~/.claude/projects)를 안 읽었다: {keys} · {out}")

    # ── sweep 셀 ──
    def sweep(tmp, ledger, *extra):
        put(os.path.join(tmp, "ledger.md"), ledger)
        return run(["sweep", "--ledger", os.path.join(tmp, "ledger.md"), *extra])

    def c_header_mismatch(tmp):
        code, out = sweep(tmp, LEDGER_FIXTURE.replace("| 규칙 요지 |", "| 규칙 요약 |", 1))
        expect(code == 2 and no_verdict(out), f"머리 칸 다름 exit {code}: {out}")
        code, out = sweep(tmp, LEDGER_FIXTURE.replace(" 근거 |", "", 1))
        expect(code == 2 and no_verdict(out), f"머리 칸 하나 빠짐 exit {code}: {out}")
        code, out = sweep(tmp, "# 빈 원장\n\n표가 없다.\n")
        expect(code == 2, f"표 없음 exit {code}")
        code, out = sweep(tmp, LEDGER_FIXTURE)
        expect(code == 0 and cands_of(out), f"대조(맞는 머리) exit {code}: {out}")

    def c_multi_reason(tmp):
        code, out = sweep(tmp, LEDGER_FIXTURE)
        got = [c for c in cands_of(out) if c[0] == "R2"]
        expect(code == 0 and len(got) == 1, f"R2 줄 {got}")
        expect(got[0][1] == "출처 미상 · 관측 세대 미상 · 의심 상태" and got[0][2] == "사유 여럿인 규칙"
               and got[0][3] == "-" and got[0][5] == "줄 2", f"R2 칸 {got[0]}")

    def c_state_only(tmp):
        code, out = sweep(tmp, LEDGER_FIXTURE)
        got = [c for c in cands_of(out) if c[0] == "R3"]
        expect(code == 0 and len(got) == 1 and got[0][1] == "의심 상태" and "상태=잘못된 하네스 의심" in got[0][4],
               f"R3 {got}")

    def c_current_gen(tmp):
        def reasons(*extra):
            code, out = sweep(tmp, LEDGER_FIXTURE, *extra)
            expect(code == 0, f"exit {code}: {out}")
            return {c[0]: c[1] for c in cands_of(out)}
        none, same, other = reasons(), reasons("--current-gen", "model-a"), reasons("--current-gen", "model-b")
        expect("R1" not in none and "R1" not in same, f"세대 미지정 · 일치인데 R1 이 나왔다: {none} {same}")
        expect(other.get("R1") == "현 세대와 다름", f"불일치 R1 {other}")
        prefix = reasons("--current-gen", "model")   # 앞머리만 같은 id(`model` ⊂ `model-a`)는 일치가 아니다
        expect(prefix.get("R1") == "현 세대와 다름", f"앞머리 일치 R1 {prefix}")
        code, out = sweep(tmp, LEDGER_FIXTURE.replace("| model-a | 전역 | 유지 | 근거 a |", "| model-a:1@v2 | 전역 | 유지 | 근거 a |", 1),
                          "--current-gen", "model-a:1@v2")   # `:` · `@` 든 id 는 통째로 같다
        expect(code == 0 and "R1" not in {c[0] for c in cands_of(out)}, f"`:`·`@` id 가 다르게 읽혔다: {out}")
        expect(none.get("R5") == same.get("R5") == other.get("R5") == "관측 세대 미상", f"미측정 R5 {none} {same} {other}")

    def c_strong_words(tmp):
        code, out = sweep(tmp, LEDGER_FIXTURE)
        expect(code == 0 and not [c for c in cands_of(out) if "강한 말투" in c[1]], f"--rules-file 없이 강한 말투: {out}")
        put(os.path.join(tmp, "rules.md"), RULES_FIXTURE)
        code, out = sweep(tmp, LEDGER_FIXTURE, "--rules-file", os.path.join(tmp, "rules.md"))
        got = {c[0]: (c[1], c[4]) for c in cands_of(out) if "강한 말투" in c[1]}
        expect(code == 0 and set(got) == {"R6", "R7"}, f"강한 말투 행 {got} (기대 R6 · R7 — 줄 범위 밖 낱말은 세지 않는다)")
        expect(got["R6"] == ("강한 말투", "L3 ⛔") and got["R7"] == ("강한 말투", "L5 MUST"), f"증거 {got}")

    def c_strong_each(tmp):   # 강한 말투 낱말 다섯 — 낱말마다 한 줄 · 한 행. ⛔ 낱말은 STRONG_WORDS 에서 가져오지 않는다(빼면 기대값도 같이 줄어 셀이 못 잡는다)
        words = ("⛔", "반드시", "금지", "CRITICAL", "MUST")
        put(os.path.join(tmp, "rules5.md"), "".join(f"{w} 줄\n" for w in words))
        head = LEDGER_FIXTURE.split("| R1 |")[0]
        rows = "".join(f"| R{20 + n} | {n} | 낱말 {n} | 기록 | 2026-01-01 | model-a | 전역 | 유지 | 근거 |\n" for n in range(1, len(words) + 1))
        code, out = sweep(tmp, head + rows, "--rules-file", os.path.join(tmp, "rules5.md"))
        got = {c[0]: c[4] for c in cands_of(out) if "강한 말투" in c[1]}
        want = {f"R{20 + n}": f"L{n} {w}" for n, w in enumerate(words, 1)}
        expect(code == 0 and got == want, f"강한 말투 낱말별 {got} (기대 {want})")

    def c_control_row(tmp):
        code, out = sweep(tmp, LEDGER_FIXTURE)
        expect(code == 0 and "R1" not in [c[0] for c in cands_of(out)], f"사유 없는 R1 이 나왔다: {out}")
        clean = "\n".join(ln for ln in LEDGER_FIXTURE.splitlines() if not ln.startswith("| R") or ln.startswith("| R |")
                          or ln.startswith("| R1 "))
        code, out = sweep(tmp, clean + "\n")
        expect(code == 0 and out.splitlines() == ["후보 0"], f"깨끗한 원장 출력 {out!r}")

    def c_ledger_unchanged(tmp):
        put(os.path.join(tmp, "ledger.md"), LEDGER_FIXTURE)
        put(os.path.join(tmp, "rules.md"), RULES_FIXTURE)
        paths = [os.path.join(tmp, "ledger.md"), os.path.join(tmp, "rules.md")]
        before = [Path(p).read_bytes() for p in paths]
        code, out = run(["sweep", "--ledger", paths[0], "--current-gen", "model-b", "--rules-file", paths[1]])
        expect(code == 0 and cands_of(out), f"exit {code}: {out}")
        expect([Path(p).read_bytes() for p in paths] == before, "원장 · 규칙 파일 바이트가 바뀌었다")

    def c_row_unreadable(tmp):
        put(os.path.join(tmp, "rules.md"), RULES_FIXTURE)
        bad_line = LEDGER_FIXTURE.replace("| R1 | 1 |", "| R1 | - |", 1).replace("| R7 | 5 |", "| R7 | 99 |", 1)
        code, out = sweep(tmp, bad_line, "--rules-file", os.path.join(tmp, "rules.md"))
        got = {c[0]: c[1] for c in cands_of(out)}
        expect(code == 0 and got.get("R1") == "줄 판독 불가" and got.get("R7") == "줄 판독 불가", f"줄 판독 불가 {got}")
        code, out = sweep(tmp, LEDGER_FIXTURE.replace("| R1 | 1 |", "| R1 | 1 | 칸 하나 더 |", 1))
        expect(code == 2 and no_verdict(out), f"칸 수 다른 행 exit {code}: {out}")

    def c_ledger_fenced(tmp):   # 코드 울타리 안 예시 표뿐인 파일은 원장이 아니다(판정 불가) · 울타리 밖 표는 그대로 읽는다
        code, out = sweep(tmp, "예시:\n\n```markdown\n" + LEDGER_FIXTURE + "```\n")
        expect(code == 2 and no_verdict(out), f"울타리 안 표가 원장으로 읽혔다 exit {code}: {out}")
        code, out = sweep(tmp, "````markdown\n```\n" + LEDGER_FIXTURE + "```\n````\n")   # 긴 울타리 안의 짧은 울타리 줄은 닫지 않는다
        expect(code == 2 and no_verdict(out), f"긴 울타리 안 표가 원장으로 읽혔다 exit {code}: {out}")
        code, out = sweep(tmp, "~~~\n| 예시 | 아님 |\n~~~\n\n" + LEDGER_FIXTURE)
        expect(code == 0 and cands_of(out), f"울타리 밖 원장을 못 읽었다 exit {code}: {out}")
        indented = "".join("    " + ln + "\n" for ln in LEDGER_FIXTURE.splitlines())
        code, out = sweep(tmp, "1. 예시:\n\n    ```markdown\n" + indented + "    ```\n")   # 목록 안 네 칸 들여쓴 울타리(F-847 ③)
        expect(code == 2 and no_verdict(out), f"목록 안 울타리 표가 원장으로 읽혔다 exit {code}: {out}")
        code, out = sweep(tmp, "```인라인``` 코드는 울타리가 아니다\n\n" + LEDGER_FIXTURE)   # 정보 문자열에 백틱 — 여는 줄이 아니다
        expect(code == 0 and cands_of(out), f"줄 첫머리 인라인 코드 뒤 원장을 못 읽었다 exit {code}: {out}")

    def c_malformed_transcript(tmp):   # 판독 불가 줄 · 빈 대화록은 깨끗한 0 이 아니다
        put(os.path.join(tmp, "proj-a", sid + ".jsonl"), jl([human("시작")]) + "{깨진 줄\n")
        code, out = friction(tmp)
        expect(code == 2 and no_verdict(out) and "판독 불완전" in out, f"깨진 줄 exit {code}: {out}")
        put(os.path.join(tmp, "proj-a", sid + ".jsonl"), "")
        code, out = friction(tmp)
        expect(code == 2 and no_verdict(out), f"빈 대화록 exit {code}: {out}")

    def c_t12_parallel(tmp):   # 같은 응답의 병렬 호출은 거부 결과를 보기 전에 나갔다 — 재실행이 아니다
        both = {"type": "assistant", "message": {"role": "assistant", "content": [
            {"type": "tool_use", "id": "p1", "name": "Bash", "input": {"command": "make"}},
            {"type": "tool_use", "id": "p2", "name": "Bash", "input": {"command": "make"}}]}}
        transcript(tmp, [both, res("p1", hook, True), res("p2", "ok")])
        code, out = friction(tmp)
        expect(code == 0 and [c for c in cands_of(out) if c[1].startswith("T12")] == [], f"병렬 호출이 재실행이 됐다: {out}")

    def c_t12_write_whitespace(tmp):   # Write 내용의 들여쓰기만 달라도 다른 입력이다
        transcript(tmp, [use("w1", "Write", {"file_path": "a.py", "content": "if x:\n    y\n"}),
                         res("w1", "PreToolUse:Write hook error: guard-x P2: 막힘", True),
                         use("w2", "Write", {"file_path": "a.py", "content": "if x:\n  y\n"}), res("w2", "ok")])
        code, out = friction(tmp)
        expect(code == 0 and [c for c in cands_of(out) if c[1].startswith("T12")] == [],
               f"들여쓰기만 다른 Write 가 같은 입력이 됐다: {out}")

    def c_t14_unlabeled(tmp):   # 라벨 없는 stage 미상 에이전트끼리 파일 이름 앞 토막(`agent`)으로 묶이지 않는다
        transcript(tmp, [human("시작")])
        wf(tmp, "wf_nolab", [("c1", "구현자", 0, 600, None), ("c2", "수정자", 700, 1300, None)])
        code, out = friction(tmp, "--wf", "wf_nolab")
        expect(code == 0 and [c for c in cands_of(out) if c[0].startswith("run ")] == [], f"라벨 없는 에이전트가 묶였다: {out}")

    def c_wf_untimed(tmp):   # 현재 시도 에이전트의 시각이 없으면 run 은 미측정이다(그 에이전트를 빼고 0 을 내지 않는다)
        transcript(tmp, [human("시작")])
        wf(tmp, "wf_untimed", [("a1", impact, 0, 600, "u1"), ("a2", impact, 600, 1500, "u2"), ("a3", impact, 1600, 2300, "u3")])
        folder = os.path.join(tmp, "proj-a", sid, "subagents", "workflows", "wf_untimed")
        put(os.path.join(folder, "agent-a2.jsonl"), "")   # 빈 파일 — read_wf 는 토큰 unavailable 만 낸다(형식 위반 없음)
        code, out = friction(tmp, "--wf", "wf_untimed")
        expect(code == 2 and no_verdict(out) and "agent-a2.jsonl 시각 없음" in out, f"시각 없는 run exit {code}: {out}")

    def c_t12_newline(tmp):   # 줄바꿈은 셸 명령 구분자다 — `echo 1⏎pwd` 와 `echo 1 pwd` 는 다른 명령
        transcript(tmp, [use("n1", "Bash", {"command": "echo 1\npwd"}), res("n1", hook, True),
                         use("n2", "Bash", {"command": "echo 1 pwd"}), res("n2", "ok")])
        code, out = friction(tmp)
        expect(code == 0 and [c for c in cands_of(out) if c[1].startswith("T12")] == [], f"줄바꿈만 다른 명령이 재실행이 됐다: {out}")

    def c_t12_quoted(tmp):   # 따옴표 안 공백은 인자를 가른다 — 공백만 다른 따옴표 명령은 재실행이 아니다
        transcript(tmp, [use("q1", "Bash", {"command": 'echo "a  b"'}), res("q1", hook, True),
                         use("q2", "Bash", {"command": 'echo "a b"'}), res("q2", "ok")])
        code, out = friction(tmp)
        expect(code == 0 and [c for c in cands_of(out) if c[1].startswith("T12")] == [], f"따옴표 공백만 다른 명령이 재실행이 됐다: {out}")

    def c_t11_pasted(tmp):   # 붙여 넣은 블록으로 시작하는 사람 글 — 블록 밖 글은 읽고 블록 안 글은 읽지 않는다
        transcript(tmp, [{"type": "attachment", "attachment": {"type": "queued_command", "origin": {"kind": "human"},
                          "prompt": '<pasted_content id="p1">이 작업은 오래 걸렸다</pasted_content> 왜 이렇게 느려'}}])
        code, out = friction(tmp)
        got = sorted(c[2] for c in cands_of(out) if c[1] == "T11")
        expect(code == 0 and got == ["느려", "왜 이렇게"], f"붙여 넣은 글 밖 T11 {got} (기대 블록 밖 낱말만)")

    def c_wf_pending(tmp):   # 미반환 에이전트가 있으면 쌍이 잡혔어도 미측정 · 재시도 없는데 journal 이 1:1 이 아니어도 미측정
        transcript(tmp, [human("시작")])
        wf(tmp, "wf_pend", [("a1", impact, 0, 300, "p1")], journal=[{"type": "started", "key": "k1", "agentId": "a1", "label": "p1"}])
        code, out = friction(tmp, "--wf", "wf_pend")
        expect(code == 2 and no_verdict(out) and "미반환 에이전트 1개" in out, f"미반환 run exit {code}: {out}")
        wf(tmp, "wf_pend2", [("b1", impact, 0, 600, "q1"), ("b2", impact, 600, 1300, "q2")], journal=[
            {"type": "started", "key": "k1", "agentId": "b1", "label": "q1"}, {"type": "result", "key": "k1", "agentId": "b1", "result": {"ok": True}},
            {"type": "started", "key": "k2", "agentId": "b2", "label": "q2"}])
        code, out = friction(tmp, "--wf", "wf_pend2")
        expect(code == 2 and no_verdict(out) and "미반환 에이전트 1개" in out, f"쌍이 잡힌 미반환 run exit {code}: {out}")
        wf(tmp, "wf_nojn", [("c1", impact, 0, 600, "r1"), ("c2", impact, 600, 1300, "r2")], journal=[])
        code, out = friction(tmp, "--wf", "wf_nojn")
        expect(code == 2 and no_verdict(out) and "1:1 이 아니다" in out, f"빈 journal run exit {code}: {out}")

    def c_t12_multiline_quoted(tmp):   # F-847 ① — 여러 줄 인용의 가운데 줄 · 줄 끝 이스케이프 공백만 다른 명령은 다른 명령이다
        for a, b in (('echo "a\n  x  y\nb"', 'echo "a\nx y\nb"'), ("cat a\\ \nls", "cat a\\\nls")):
            transcript(tmp, [use("m1", "Bash", {"command": a}), res("m1", hook, True),
                             use("m2", "Bash", {"command": b}), res("m2", "ok")])
            code, out = friction(tmp)
            expect(code == 0 and [c for c in cands_of(out) if c[1].startswith("T12")] == [],
                   f"공백만 다른 여러 줄 명령이 재실행이 됐다 {a!r}: {out}")

    def c_t11_pasted_args(tmp):   # F-847 ⑤ — 블록 안에 인용된 `<command-args>` 는 명령 인자가 아니고 · 명령 인자 안 블록 낱말은 세지 않는다
        transcript(tmp, [{"type": "attachment", "attachment": {"type": "queued_command", "origin": {"kind": "human"},
                          "prompt": '<pasted_content id="p2">로그 <command-args>오래</command-args></pasted_content> 왜 이렇게 느려'}}])
        code, out = friction(tmp)
        got = sorted(c[2] for c in cands_of(out) if c[1] == "T11")
        expect(code == 0 and got == ["느려", "왜 이렇게"], f"블록 안 명령 인자 인용 T11 {got} (기대 블록 밖 낱말만)")
        transcript(tmp, [human("<command-message>fz:fz</command-message>\n<command-name>/fz:fz</command-name>\n"
                               '<command-args>또 <pasted_content id="p3">이 작업은 오래 걸렸다</pasted_content></command-args>',
                               origin={"kind": "human"})])
        code, out = friction(tmp)
        got = sorted(c[2] for c in cands_of(out) if c[1] == "T11")
        expect(code == 0 and got == ["또"], f"명령 인자 안 블록 T11 {got} (기대 블록 밖 인자 낱말만)")

    def c_wf_journal_disorder(tmp):   # F-847 ② 배선 — agentId 집합은 맞아도 key 가 다르거나 결과가 시작보다 앞서면 미측정
        transcript(tmp, [human("시작")])
        for wf_id, seq in (("wf_keyx", [("started", "k1", "d1"), ("result", "k9", "d1"), ("started", "k2", "d2"), ("result", "k2", "d2")]),
                           ("wf_early", [("result", "k1", "d1"), ("started", "k1", "d1"), ("started", "k2", "d2"), ("result", "k2", "d2")])):
            wf(tmp, wf_id, [("d1", impact, 0, 600, "j1"), ("d2", impact, 600, 1300, "j2")], journal=[
                dict({"type": t, "key": k, "agentId": a}, **({"result": {"ok": True}} if t == "result" else {"label": "j1" if a == "d1" else "j2"}))
                for t, k, a in seq])
            code, out = friction(tmp, "--wf", wf_id)
            expect(code == 2 and no_verdict(out) and "같은 key 의 시작이 없다" in out, f"순서 결손 run {wf_id} exit {code}: {out}")

    def c_wf_token_unavailable(tmp):   # 토큰만 못 읽은 run(반환은 있고 완결 턴 usage 없음)은 시각 비교와 무관 — 판정을 낸다
        transcript(tmp, [human("시작")])
        wf(tmp, "wf_tok", [("a1", impact, 0, 600, "t1"), ("a2", impact, 600, 1300, "t2")])
        folder = os.path.join(tmp, "proj-a", sid, "subagents", "workflows", "wf_tok")
        put(os.path.join(folder, "agent-a2.jsonl"), jl([
            {"type": "user", "timestamp": ts(600), "message": {"role": "user", "content": f"[역할] {impact}"}},
            {"type": "user", "timestamp": ts(1300), "message": {"role": "user", "content": "계속"}}]))
        code, out = friction(tmp, "--wf", "wf_tok")
        expect(code == 0 and [c[0] for c in cands_of(out) if c[0].startswith("run ")] == ["run wf_tok"], f"토큰 unavailable run exit {code}: {out}")

    for name, fn in (("friction-t11", c_t11),
                     ("friction-meta-excluded", c_meta_excluded),
                     ("friction-queued-human", c_queued_human),
                     ("friction-command-args", c_command_args),
                     ("friction-skill-base-excluded", c_skill_base_excluded),
                     ("friction-t12", c_t12),
                     ("friction-t12-no-rerun", c_t12_no_rerun),
                     ("friction-t12-other-input", c_t12_other_input),
                     ("friction-t14-repeat", c_t14_repeat),
                     ("friction-t14-twice", c_t14_twice),
                     ("friction-t12-t14-merged", c_t12_t14_merged),
                     ("friction-t14-serial", c_t14_serial),
                     ("friction-t14-overlap", c_t14_overlap),
                     ("friction-t14-other-stage", c_t14_other_stage),
                     ("friction-t14-unknown-stage-family", c_t14_unknown_stage_family),
                     ("friction-t14-ambiguous-attempt", c_t14_ambiguous_attempt),
                     ("friction-malformed-transcript", c_malformed_transcript),
                     ("friction-t12-parallel", c_t12_parallel),
                     ("friction-t12-write-whitespace", c_t12_write_whitespace),
                     ("friction-t14-unlabeled", c_t14_unlabeled),
                     ("friction-wf-untimed", c_wf_untimed),
                     ("friction-t12-newline", c_t12_newline),
                     ("friction-t12-quoted", c_t12_quoted),
                     ("friction-t11-pasted", c_t11_pasted),
                     ("friction-t11-pasted-args", c_t11_pasted_args),
                     ("friction-t12-multiline-quoted", c_t12_multiline_quoted),
                     ("friction-wf-journal-disorder", c_wf_journal_disorder),
                     ("sweep-strong-each-word", c_strong_each),
                     ("friction-wf-pending", c_wf_pending),
                     ("friction-wf-token-unavailable", c_wf_token_unavailable),
                     ("sweep-ledger-fenced", c_ledger_fenced),
                     ("friction-t13-unmeasured", c_t13_unmeasured),
                     ("f972-two-attempts-boundary", c_f972_two_attempts), ("f972-no-question-retry", c_f972_no_question_retry),
                     ("f972-t11-boundary", c_f972_t11_boundary), ("f972-t12-t14-boundary", c_f972_t12_t14_boundary),
                     ("f972-compact-resume-boundary", c_f972_compact_resume), ("friction-boundary-unstamped", c_boundary_unstamped),
                     ("f1029-directive-not-t11", c_f1029_directive), ("f793-t5-counted", c_f793_t5),
                     ("f1031-fg-timeout-line", c_f1031_timeout_line),
                     ("f1031-fg-limit-candidate-row", c_f1031_limit_row), ("f1031-fg-long-candidate-row", c_f1031_long_row),
                     ("f1031-no-hit-no-row", c_f1031_no_row), ("f1089-commit-without-step-artifact-row", c_f1089_commit_row), ("f1089-no-row-equal-quoted-none", c_f1089_no_row), ("f1089-late-recheck-still-row", c_f1089_late_recheck_row), ("f1031-candidate-rows-multi-top3", c_f1031_multi_top3), ("f1033-serial-burst-line", c_f1033_burst_line),
                     ("f1033-parallel-not-serial", c_f1033_parallel_not_serial), ("f1033-unfinished-not-serial", c_f1033_unfinished_not_serial),
                     ("f1109-check-after-commit-in-one-call", c_f1109_order), ("f1115-review-repair-no-row", c_f1115_repair),
                     ("f1115-step-commit-still-counted", c_f1115_step_kept), ("f1063-long-question-cut-key", c_f1063_long_question),
                     ("f1275-complaint-is-signal", c_f1275_signal), ("f1275-disposal-line", c_f1275_disposal),
                     ("record-gap-warns", c_record_gap_warns),
                     ("record-gap-quiet-with-entry", c_record_gap_quiet),
                     ("record-gap-ignores-non-plugin-and-selftest", c_record_gap_ignores),
                     ("record-gap-gpt-log-read", c_record_gap_gpt_log_read),
                     ("record-gap-unreadable-entry", c_record_gap_unreadable_entry),
                     ("record-gap-unreadable-entries-dir", c_record_gap_unreadable_entries_dir),
                     ("record-gap-registry-eio", c_record_gap_registry_eio),
                     ("record-gap-external-script", c_record_gap_external_script),
                     ("record-gap-shared-counter", c_record_gap_shared),
                     ("record-gap-boundary", c_record_gap_boundary),
                     ("record-gap-since-phase4", c_since_phase4), ("record-gap-since-phase4-blob-first", c_since_phase4_blob_first),
                     ("record-gap-non-entry-names", c_record_gap_non_entry_names),
                     ("record-gap-since-phase4-cancelled", c_since_phase4_cancelled),
                     ("record-gap-since-phase4-resumed-copy", c_since_phase4_resumed_copy),
                     ("record-gap-since-phase4-absent", c_since_phase4_absent),
                     ("record-gap-since-phase4-conflict", c_since_phase4_conflict),
                     ("friction-no-transcript", c_no_transcript),
                     ("friction-wf-ambiguous", c_wf_ambiguous),
                     ("friction-no-writes", c_no_writes),
                     ("friction-projects-root", c_projects_root),
                     ("sweep-header-mismatch", c_header_mismatch),
                     ("sweep-multi-reason", c_multi_reason),
                     ("sweep-state-only", c_state_only),
                     ("sweep-current-gen", c_current_gen),
                     ("sweep-strong-words", c_strong_words),
                     ("sweep-control-row", c_control_row),
                     ("sweep-ledger-unchanged", c_ledger_unchanged),
                     ("sweep-row-unreadable", c_row_unreadable)):
        with tempfile.TemporaryDirectory(prefix="fzcand-") as tmp:
            try:
                fn(tmp)
                passed.append(name)
                print(f"  ok   {name}")
            except AssertionError as exc:
                failed.append(name)
                print(f"  FAIL {name}: {exc}")
            except Exception as exc:  # noqa: BLE001 — fixture 하나가 터져도 뒤 셀을 돌리고 그 셀은 실패로 센다
                failed.append(name)
                print(f"  FAIL {name}: ⛔ 예외 {type(exc).__name__}: {exc}")
    total = len(passed) + len(failed)
    print(f"self-test {len(passed)}/{total} passed")
    return OK if not failed else FAIL


# 합성 원장 — R1 깨끗 · R2 사유 여럿 · R3 상태만 · R5 관측 세대 미측정 · R6 · R7 강한 말투(규칙 파일 줄 3 · 5) · R8 줄 범위 밖 낱말
LEDGER_FIXTURE = """# 규칙 원장 (합성)

머리말 문단.

| R | 줄 | 규칙 요지 | 출처 | 들어온 날 | 관측 세대 | 층 | 상태 | 근거 |
|---|---|---|---|---|---|---|---|---|
| R1 | 1 | 깨끗한 규칙 | 기록 a | 2026-01-01 | model-a | 전역 | 유지 | 근거 a |
| R2 | 2 | 사유 여럿인 규칙 | - | 2026-01-02 | 미상 | 전역 | 잘못된 하네스 의심 | 근거 b |
| R3 | 1 | 상태만 의심인 규칙 | 기록 c | 2026-01-03 | model-a | 전역 | 잘못된 하네스 의심 | 근거 c |
| R5 | 2 | 세대를 안 잰 규칙 | 기록 e | 2026-01-05 | 미측정 | 전역 | 유지 | 근거 e |
| R6 | 3 | 금지 꼴 규칙 | 기록 f | 2026-01-06 | model-a | 전역 | 유지 | 근거 f |
| R7 | 5 | 영어 강조 규칙 | 기록 g | 2026-01-07 | model-a | 전역 | 유지 | 근거 g |
| R8 | 1-2 | 범위 밖 낱말 규칙 | 기록 h | 2026-01-08 | model-a | 전역 | 유지 | 근거 h |

꼬리 문단.
"""
RULES_FIXTURE = "평범한 줄 하나\n평범한 줄 둘\n⛔ 이렇게 하지 않는다\n여기는 보통\nYou MUST do it\n이 줄은 반드시 금지 낱말을 담는다\n"


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description="fz-findings 엔트리 후보(읽기 전용) — friction · sweep")
    ap.add_argument("--self-test", action="store_true")
    sub = ap.add_subparsers(dest="cmd")
    f = sub.add_parser("friction", help="세션 하나의 하네스 비용 후보(T11 · T12 · T14)")
    f.add_argument("--session", required=True, help="세션 id — 대화록 <루트>/*/<세션 id>.jsonl")
    f.add_argument("--projects-root", default=None, help="대화록 루트 — 기본 run_metrics.DEFAULT_PROJECTS")
    f.add_argument("--wf", action="append", default=[], metavar="RUN_ID", help="이 세션의 Workflow run(wf_*) — 여러 번 준다")
    f.add_argument("--since", default=None, metavar="ISO", help="경계 시각 — 후보 · 시간 줄 · 기록 신호 대조가 이 뒤만 본다 · 기본 대화록 첫 사건(후보 · 시간 줄은 전체)")
    f.add_argument("--since-phase4", action="store_true", help="경계 = 이 시도의 시작 — 마지막 Phase 4 승인 · /fz 프롬프트 중 늦은 것(F-972 · --since 와 함께 쓰지 않는다)")
    f.add_argument("--findings-root", default=None, metavar="DIR", help="레지스트리 루트(entries/) — 기본 env FZ_FINDINGS_ROOT")
    s = sub.add_parser("sweep", help="규칙 원장의 세대 교체 제거 시험 후보")
    s.add_argument("--ledger", required=True, help="규칙 원장 Markdown")
    s.add_argument("--current-gen", default=None, help="현 세대 모델 id — 관측 세대 칸에 없으면 `현 세대와 다름`")
    s.add_argument("--rules-file", default=None, help="규칙 파일 — 줄 칸의 줄들에서 강한 말투를 본다")
    return ap


def main() -> int:
    ap = build_parser()
    args = ap.parse_args()
    if args.self_test:
        return self_test()
    if args.cmd == "friction":
        return cmd_friction(args)
    if args.cmd == "sweep":
        return cmd_sweep(args)
    ap.print_usage()
    return UNRUN


if __name__ == "__main__":
    sys.exit(main())
