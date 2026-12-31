#!/usr/bin/env python3
# fz-readers: waived human=5 — `origin` 은 리뷰 이슈의 출처 칸(regression · pre-existing)이다 — 대화록의 사람 글 판별이 아니다
# diff-parse: hunk-state — `@@ -a,b +c,d @@` 헤더로 hunk 범위를 추적하고, hunk 안에서는 남은 줄 수를 세어
#   `+++`·`---` 로 시작하는 소스 행을 파일 헤더로 오인하지 않는다(증거 재실측의 대상 텍스트를 모은다).
"""리뷰 발견의 결정론 병합 (S20 · 정본 `modules/peer-review-gates.md` § MergeContract).

Lead 가 손으로 하던 기계 작업만 한다 — 판정(`include`·`observation`·`exclude`)은 하지 않는다. 단 하나 실리는 exclude 는
Lead 가 입력 observations 로 이미 내린 기각을 옮긴 것이다(아래 Lead 관찰).

  dedup 키     파일 + line_range 겹침 + 축(§3). 축이 다르면 같은 자리라도 별건. craft 항목은 결함과 섞지 않는다
  경로         후보 경로를 diff 경로로 푼다(basename · `./` · git 따옴표 · 탭 꼬리) — 경로 의미는 diff_anchors.py 한 곳이다.
               절대 경로(F-765 — 렌즈 입력의 절대 경로가 같은 자리 그룹을 갈랐다)는 먼저 저장소 상대로 벗긴다: (a) 트리 루트(--repo 의
               realpath · --tree 폴더) 접두 (b) 아니면 diff 경로 중 **경로 구간 단위로** 끝이 맞는 것이 하나뿐일 때 그 경로. 못 벗기면
               그대로 두고 summary.pathWarnings 에 센다(stderr `PATH WARN`) — 같은 basename · 다른 폴더는 합치지 않는다
  보존         ⛔ 후보를 지우지 않는다 — 입력 후보 수 = 출력 후보 수(AC-4). 같은 키는 그룹으로 묶을 뿐이다
  귀속         그룹마다 both · claude_only · gpt_only (GPT 독립 첫 패스와 Claude 렌즈 중 누가 찾았나)
  근거 재실측   증거 속 인용(백틱 구간, 없으면 전문 · 심볼 도구 보고 줄은 뺀다)이 그 파일 hunk 에 공백 정규화 후 **전부** 있으면 evidenceVerified.
               file 이 없거나 diff 에서 경로를 못 푼 후보는 false(hold) + 사유 — 전 파일을 뒤지지 않는다.
               인용 다듬기(F-765): 백틱 `path:line` 은 위치 표기라 인용으로 대조하지 않는다 · 인용은 원문으로 먼저 대조하고, 없으면 줄마다
               앞의 diff 표지 한 글자(`+` · `-`)를 벗긴 꼴, 그래도 없으면 `…` · `...` 로 나눈 조각(3자 이상)이 **순서대로** 모두 있는지 본다.
               트리(--repo R --sha S | --tree DIR — review_brief.open_tree 와 같은 읽기)가 있으면 hunk 에 없는 인용을 (a) 인용 옆 백틱
               `path:line` 이 가리키는 파일 (b) 없으면 후보 파일의 head 원문 전체에서 찾는다 — 찾으면 true · evidenceNote 'head 트리에서 확인(hunk 밖)'.
               트리 인자를 줬는데 열지 못하면 판정 불가(exit 2 — `--tree` 로 다시 부르거나 트리 인자를 빼서 hunk 만 대조를 고른다) ·
               읽다가 트리 밖 symlink 를 만나면 그 인용은 hunk 만 본다(stderr `MERGE WARN` · inputs.headTree.warnings).
               ⛔ 그 두 파일 밖은 보지 않는다(전 트리를 뒤지면 다른 파일의 같은 문자열이 확인으로 오인된다)
  hold 사유     summary.holdReasons — 근거 hold(evidenceVerified false) 후보 하나를 정확히 한 키에 센다(합 = summary.evidenceUnverified ·
               후보의 holdReason 칸). 확신도 hold · question(GPT 뒤집기)은 근거 사유가 아니라 grade 칸이 센다. 위에서부터 첫 해당:
                 pathUnresolved   file 없음 · diff 경로 여럿에 맞음(같은 basename) · 벗기지 못한 절대 경로 — 어느 파일인지 모른다
                 pathNotInDiff    diff 밖 파일 · 트리 없음(또는 못 엶) — head 를 보지 못했다
                 noQuote          3자 이상의 인용이 없다(빈 근거 · 보고 줄뿐 · `path:line` 위치 표기뿐)
                 이하 맞지 않은 첫 인용 하나로 정한다
                 notInHunk        트리 없이 hunk 만 봤는데 없다(트리를 주면 hunk 밖에서 풀릴 수 있다)
                 headFileMissing  트리에서 찾을 파일(인용 옆 `path:line` 의 파일 또는 후보 파일)이 head 에 없다
                 baseQuoteMismatch 인용 옆 출처가 --base-tree 아래 절대 경로인데 그 base 파일 원문에 없다(head 로 풀어 대조하지 않는다 · F-778)
                 evidenceDocQuote 맞지 않은 인용이 --evidence-dir 의 근거 문서에만 있다(코드 근거가 아니다 · 확인으로 바꾸지 않고 따로 센다 · F-778) —
                                  후보 파일 hunk · head 원문에 있으면 바꾸지 않고 실제 사유(headLineMismatch 등)를 둔다(F-794)
                 headLineMismatch 인용 옆 `path:line` 이 가리키는 head 파일은 있는데 인용이 그 원문에 없다
                 quoteMismatch    `path:line` 없는 인용이 hunk 에도 후보 파일 head 원문 전체에도 없다(인용이 코드와 맞지 않는다)
  전제 운반     Claude 입력 최상위 unverifiedPremises 와 reviews[].unverifiedPremises(렌즈 = 그 review 의 agent, 없으면 lens)를 병합본
               최상위 unverifiedPremises[{lens, …원래 칸 전부}] 로 옮긴다(F-763 — 렌즈의 재지 않은 전제가 병합에서 사라졌다). 어디에도 키가
               없으면 병합본에도 키가 없다(0행과 '입력 없음' 을 가른다 — axisCoverage 와 같다) · 배열 아님 · claim 없는 행은 exit 2
  rule-unsourced 후보 설명 · 근거의 산문(백틱 밖)이 규칙 · 지침 · 컨벤션(rule · guideline · convention)을 들면서 저장소 상대 `path:line`
               인용도 ruleRef 도 없으면 limits 에 rule-unsourced 를 더한다(F-768 — 저장소 밖 개인 지침을 프로젝트 규칙으로 든 후보).
               `~` · 절대 경로 인용은 출처로 세지 않는다(저장소 안 파일인지 후보만으로는 모른다). limits 이므로 아래 한정 문구와 같이 cap 된다
  게시 등급     post · hold · suggestion — 미확인 근거는 hold(삭제 아님) · craft 는 ruleRef 가 있고 confidence 80 이상일
               때만 post(확신도가 낮으면 suggestion 채널) · pre-existing 은 suggestion 으로 cap(§7) · confidence 80 미만 결함은 hold
  한정 문구     후보의 limits[{kind, note}] 가 하나라도 있으면 severity 를 suggestion 으로 cap 한다(F-178 — 원 발견자가 단 '최종 상태는
               정상' · '확인 안 한 전제 위' · '근거 약함' 이 통합에서 떨어지고 severity 만 남았다). 원본 severity 는 남고 severityCap 에
               사유를 적는다 · kind 는 final-state-ok · premise-island · weak-evidence · rule-unsourced(병합이 단다) — 모르는 kind 는 거부
               (건너뛰면 cap 이 조용히 빠진다)
  GPT verdict  reverse → disposition question + oracle(§6 — 이종 검증에 삭제 권한을 주지 않는다). 등급은 hold 이고
               보고서에는 question 에만 싣는다 · challenge → Lead 확인 · abstain(판정 보류 — F-153) → reverse 와 같이 question
               (보류는 근거 부족 신호다 — 유지(agree)로 올리지 않는다)
  contested    교차 판정이 갈린 항목은 원본 severity 와 crossVerdicts 를 그대로 둔다(스크립트가 고르지 않는다)
  axisCoverage 축마다 한 행 — Claude(finding · none · not_applicable)와 GPT(axis_coverage: found · none · gap)를
               finding ≡ found > gap > none > not_applicable 로 고른다. 모르는 값은 gap 으로 센다(판정 못 함을 none 에
               묻지 않는다 · F-514). 양쪽 원래 행(값 · 사유)은 그대로 남긴다. 어느 입력에도 축 정보가 없으면 키가 없다.
               기본 실행의 Lead 입력(`issues` 꼴 — Workflow 반환의 `mode` · `reviews` 없음)에 axisCoverage 가 없으면 stderr `AXIS WARN`(F-908 · F-914)
  GPT 원문     GPT 후보의 suggestion · detail(문자열이면 빈 값도)을 그 후보에 그대로 싣는다 — Curate 검사기가 게시 대안을 이 원문과 대조한다(F-899)
  입력 계약     severity 는 네 값 · confidence 는 0-100 숫자(없어도 된다) · id 는 겹치지 않는다(reviews 는 겹친 id 에 렌즈를
               붙여 가른다) · verdict 는 §6 표의 값이고 대상이 Claude 후보에 있다 — 어기면 거부. 알아보지 못하는 형태는 exit 2
  Lead 관찰     Claude 입력 최상위 observations[{id, file, line_range, what, reason}] — 기본 실행의 Lead 가 후보로 올리기 전에 검토하고
               기각한 관찰(F-643 — 머릿속 기각은 산출물에 흔적이 없어 '검토 후 기각' 과 '놓침' 을 가르지 못했다). 후보 claude:<id> 로
               싣고 disposition exclude · disposition_reason(= reason) · observation true 를 단다 — 등급 · 그룹 · 귀속 · verdict 대상 밖이고
               보고서는 report.exclude 에만 싣는다. Curate 커버리지(candidates ⊆ issues ∪ excluded ∪ covers)가 이 후보를 제외 표(E1~E8)로
               끌어올린다. 다섯 칸 중 하나라도 비면 거부 · 배열이 아니면 exit 2 · 관찰이 없으면 출력은 예전 그대로(새 키 없음).
               GPT 후보가 같은 파일의 겹치는 줄을 짚었으면 그 쌍을 summary.observationOverlap 과 stderr 에 알린다(막지 않는다 · F-1447 —
               gpt_only 는 'Lead 가 못 봤다' 로 읽히는데 실제로는 보고 기각한 자리였고, 다시 볼 것은 그 기각 사유였다)
               reason 에 미측정 표지('재지 못' · '측정 안 함' · 'unmeasured')가 있으면 거부 — 잰 결과 없는 기각은 관찰이 아니라
               재지 않은 전제다. 최상위 unverifiedPremises 로 옮긴다(F-1003)
               reason 이 아래 꼴을 주장하면 scope{} 에 잰 범위를 적는다 — 빠지면 거부(SCOPE_CLAIMS · 주장 꼴이 아니면 묻지 않는다)
                 집합이 같다 · '~곳뿐이다'     scope.count = 그 집합의 원소를 센 줄 — 종류의 수가 아니다. 못 세면 기각하지 않고 질문으로 둔다(F-1084)
                 두 경로가 같다 · 갈릴 곳은 X 뿐  scope.entry = 사용자 동작 · 외부 입력이 처음 닿는 함수 `path:line` · 그 파일이 이 diff 안이면
                                              scope.entryNote 로 그 위에 부르는 곳이 없음도 적는다(issues 의 같은 주장도 묻는다 · F-1130)
                 프로브 · 시뮬레이터 실측        scope{claimed, measured, covers: true} — 잰 대상(API · 기기 · 상태)과 주장 대상(F-1336)
               경로를 diff 에서 못 풀면(diff 밖 · 같은 basename 여럿) 거부하지 않고 pathNote 와 stderr 경고를 남긴다(스레드 대조에서 빠진다)
  사전 병합본   --out 의 파일 이름이 merged.json 이면 옆 merged-prethread.json 에 첫 병합본을 고정한다(F-643 — 스레드를 읽은 뒤
               재병합하면 사전 판이 덮였다). 같은 diff 의 고정본이 있으면 덮지 않는다 · 다른 diff 의 것(같은 작업 폴더의 지난 실행)은 바꾼다 ·
               읽지 못하는 고정본은 두고 경고한다(나중 병합을 스레드 전 판으로 세지 않는다). 고정본에는 prethread.diffSha256 · pinnedAt(UTC)이 붙는다 —
               check_comment_worthy 가 스레드를 이 시각 뒤에 다시 받았는지 본다(F-1243).
               렌더러(render_review.py)가 curate/existing-threads.json 과 대조해 '기존 스레드 대비 독립 발견' 표를 그린다

모드
  --claude FILE (--gpt FILE | --gpt-unavailable 사유) --diff FILE [--out FILE] [--repo R --sha S | --tree DIR]   병합
                        (트리를 주면 hunk 밖 인용을 head 에서 대조한다 · 없으면 hunk 만)
  --check-fixture DIR   tests/fixtures/peer-review/tier2-merge — 전건 보존 · 입력 순서가 바뀌어도 같은 그룹 ·
                        후보 수와 그룹 수가 그 폴더의 merge-expect.json 과 같다
  --self-test

exit: 0=병합 · 1=거부(오염된 GPT 입력 · 계약 위반) · 2=측정 실패(⛔ 통과 아님 — GPT 입력도 사유도 없을 때 · 알아보지 못하는 형태 포함)
"""
from __future__ import annotations

import argparse
import collections
import contextlib
import datetime
import functools
import hashlib
import importlib.util
import io
import json
import os
import pathlib
import posixpath
import random
import re
import shutil
import subprocess
import sys
import tempfile
from typing import NamedTuple

OK, REJECT, UNRUN = 0, 1, 2
SEVERITIES = ("critical", "major", "minor", "suggestion")
GRADES = ("post", "hold", "suggestion")
VERDICT_KINDS = ("agree", "supplement", "challenge", "reverse", "abstain")   # §6 · abstain = F-153
CONFIDENCE_FLOOR = 80                      # OVERRIDE 의 보고 하한과 같은 값 — 여기서는 삭제가 아니라 hold 로 쓴다
CRAFT_AXES = ("idiom", "naming", "architecture", "ui_structure", "placement", "design_alternative")   # workflows/peer-review.js 와 같다
AXIS_RANK = {"finding": 3, "found": 3, "gap": 2, "none": 1, "not_applicable": 0}
AXIS_NAME = {3: "finding", 2: "gap", 1: "none", 0: "not_applicable"}
RULE_UNSOURCED = "rule-unsourced"         # 병합이 다는 한정(F-768) — 렌즈 스키마(workflows/peer-review.js LIMITS_PROP)에는 없다
LIMIT_KINDS = ("final-state-ok", "premise-island", "weak-evidence", RULE_UNSOURCED)   # 하나라도 있으면 severity 상한 suggestion(F-178 · 워크플로 이슈 스키마의 limits)
# 근거 hold 사유(C-8 summary.holdReasons) — 정의는 머리말 'hold 사유'
HOLD_REASONS = ("notInHunk", "pathNotInDiff", "pathUnresolved", "quoteMismatch", "headFileMissing", "headLineMismatch", "baseQuoteMismatch",
                "evidenceDocQuote", "noQuote")
HOLD_TEXT = {"notInHunk": "그 파일 hunk 에 없다(트리 없이 hunk 만 봤다)",
             "pathNotInDiff": "diff 밖 파일이라 head 를 보지 못했다(트리 없음)",
             "headFileMissing": "찾을 파일이 head 트리에 없다",
             "headLineMismatch": "인용 옆 `path:line` 이 가리키는 head 파일 원문에 없다",
             "quoteMismatch": "hunk 에도 후보 파일 head 원문 전체에도 없다",
             "baseQuoteMismatch": "인용 옆 출처가 가리키는 base 사본 파일 원문에 없다",
             "evidenceDocQuote": "코드가 아니라 근거 문서(evidence/)에만 있는 글이다"}
HEAD_NOTE = "head 트리에서 확인(hunk 밖)"
BASE_NOTE = "base 사본에서 확인(출처가 base 사본)"
ABS_WHY = "absolute_path_unresolved"      # resolve_file 사유 — 저장소 루트 · diff 경로로 벗기지 못한 절대 경로(diff_anchors 사유와 같은 자리)
ELLIPSIS_RE = re.compile(r"…|\.\.\.")
# 백틱 구간 전체가 `path:line[-line][@sha]` 이면 위치 표기다(인용이 아니다). 경로는 확장자가 있는 파일 꼴 또는 확장자 없는 대문자 머리 이름
# (`Dockerfile` · `Makefile` · `docker/Dockerfile`) — `~` · 절대 경로도 위치 표기로 받는다
# ponytail: 공백 든 경로(`src/My View.swift:1`)는 위치 표기로 못 읽는다 — 인용으로 남아 hold(fail-closed). 공백 경로 출처가 실측되면 넓힌다
CITE_SPAN_RE = re.compile(r"(?P<path>~?(?:[\w./+-]*\w\.[A-Za-z]\w*|(?:[\w./+-]*/)?[A-Z][A-Za-z]+)):(?P<a>\d+)(?:-\d+)?(?:@[0-9a-f]{7,40})?")
# 백틱 밖 출처 — 렌즈 실입력은 `이름.swift:118 \`코드\`` 처럼 위치를 맨 글로 적는다(A8 PR 사본 실측) · URL 의 host:port 는 앞 `/` 로 걸러진다
PLAIN_CITE_RE = re.compile(r"(?<![\w./+~-])(?P<path>[\w./+-]*\w\.[A-Za-z]\w*):(?P<a>\d+)")
# 백틱 밖 파일 이름 없는 줄 표기 `(:40)` · `:40-41` — 같은 줄 앞쪽 마지막 파일 출처와 같은 파일(없으면 후보 파일 · F-794)
BARE_LINE_RE = re.compile(r"(?<![^\s(]):\d+(?:-\d+)?(?![\w:])")
# 규칙 출처로 세는 산문 속 `path:line` — 저장소 상대만(맨 앞 `/` · `~` 는 앞 글자 검사로 막는다 · `..` 는 정규화 뒤 거른다)
SOURCE_CITE_RE = re.compile(r"(?<![\w./+~-])(?!/)(?P<path>[\w./+-]*\w\.[A-Za-z]\w*):\d+")
RULE_WORD_RE = re.compile(r"규칙|지침|컨벤션|(?i:\b(?:rules?|guidelines?|conventions?)\b)")
# 영역 규칙(업무 · 검증 규칙)은 코드가 구현하는 동작이지 프로젝트 규칙 주장이 아니다 — 지우고 RULE_WORD_RE 를 본다(GPT check P2)
# ponytail: 한정어 목록이 상한이다 — 목록 밖 영역 규칙("the limit rule")은 여전히 rule-unsourced(cap suggestion · fail-closed 쪽)
DOMAIN_RULE_RE = re.compile(r"(?i:\b(?:business|validation|domain|pricing|billing|matching|routing|parsing|retry|access|firewall)\s+rules?\b)"
                            r"|(?:업무|비즈니스|검증|도메인|정산|요금|과금|매칭|라우팅|파싱|재시도|접근)\s*규칙")
UNMEASURED_RE = re.compile(r"재지\s*(?:못|않)|못\s*쟀|측정\s*(?:안\s*함|하지\s*(?:못|않))|unmeasured|not\s+measured", re.I)   # F-1003
SCOPE_SET_RE = re.compile(r"범위[가는은]?\s*(?:=|같(?!지)|동일(?!하지))")
SCOPE_ONLY_RE = re.compile(r"(?:곳|경우|때|분기|종류|타입|소비자|호출처|사용처)(?:이|만|은|는|에서|일)?\s*뿐(?!\s*(?:만\s*)?아니)")   # '셋뿐' 은 이미 센 말이라 묻지 않는다
COUNTED_RE = re.compile(r"\d+\s*(?:곳|개|건|행|줄|파일|종|군데)")
SCOPE_SAME_RE = re.compile(r"갈(?:릴|라질|리는)\s*(?:수\s*있는\s*)?(?:곳|자리)|(?:같은|동일한)\s*(?:화면|결과)(?:으?로|에|을|를|이)|두\s*(?:쪽|경로)[^.\n]{0,20}(?:같다|동일(?!하지))|동등(?:하다|성(?!\s*비교))")
# 발견(issues)은 두 경로를 견준 말만 본다 — '같은 화면에 두 번 뜬다' 는 결함 설명이지 동등성 주장이 아니다. 한 건이 병합 전체를 막는다
PATHS_SAME_RE = re.compile(r"갈(?:릴|라질|리는)\s*(?:수\s*있는\s*)?(?:곳|자리)|두\s*(?:쪽|경로)[^.\n]{0,20}(?:같(?:다|고|아|으며|으므로|습니다)|동일(?:하다|하고|해|하며|하므로|합니다)|동등|(?:같은|동일한)\s*(?:화면|결과)(?:으?로|을|를|이))")
PROBE_RE = re.compile(r"프로브(?!가\s*아니|\s*없이)|격리\s*(?:실행|재현|측정)|(?:시뮬레이터|실기기)(?:[^.\n]|\.(?=\d)){0,24}?(?:실측|쟀|측정했|로그|에서 확인|재현|돌려|켜 보|실행해)|런타임\s*실측")   # 코드가 아니라 실행으로 잰 근거
ENTRY_RE = re.compile(r"(?P<path>[\w./+-]*\w\.[A-Za-z]\w*):\d+")
OBS_FIELDS = ("id", "file", "line_range", "what", "reason")   # Lead 관찰(F-643) — 위치가 없으면 기존 스레드와 대조하지 못한다
MERGED_NAME, PRETHREAD_NAME = "merged.json", "merged-prethread.json"   # 피어 리뷰 병합본 고정 경로 · 그 옆 사전 병합본(F-643)
HUNK_RE = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")
QUOTE_RE = re.compile(r"`([^`\n]+)`")
# 워커가 근거에 섞어 쓴 심볼 도구 보고 줄(공백 · 백틱 · 맨 앞 `[` 하나를 걷으면 `symbol tools:` 로 시작) — 인용이 아니라 재실측에서 뺀다.
#   줄 가운데에 그 낱말이 있는 코드 줄은 인용으로 남는다
REPORT_LINE_RE = re.compile(r"[\s`]*\[?[\s`]*symbol tools:")
HERE = os.path.dirname(os.path.abspath(__file__))
ANCHORS = pathlib.Path(HERE) / "diff_anchors.py"


class Unrun(Exception):
    pass


class Reject(Exception):
    pass


@functools.lru_cache(maxsize=None)
def anchors():
    """diff 경로 의미(git 따옴표 8진 · 탭 꼬리 · a/ b/ · basename 해석)는 diff_anchors.py 한 곳에 둔다 — 여기서 다시 짜지 않는다."""
    if not ANCHORS.is_file():
        raise Unrun(f"diff_anchors.py 가 없다 — {ANCHORS}")
    spec = importlib.util.spec_from_file_location("diff_anchors", ANCHORS)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@functools.lru_cache(maxsize=None)
def brief():
    """트리 읽기(open_tree · TreeUnavailable)는 review_brief.py(잎 모듈) 한 곳에 둔다 — 여기서 다시 짜지 않는다. 트리를 줄 때만 부른다.
    - Note: TreeUnavailable 은 review_brief.Unrun 의 하위 클래스다(이 파일의 Unrun 이 아니다) — 받는 곳에서 따로 잡는다."""
    if HERE not in sys.path:
        sys.path.insert(0, HERE)
    try:
        import review_brief
    except ImportError as e:
        raise Unrun(f"review_brief.py 를 불러오지 못했다 — 근거 대조 트리를 열 수 없다: {e}")
    return review_brief


# ── diff → 파일별 hunk 텍스트 ──────────────────────────────────────
SIDE = "\x00"       # hunk 글의 old · new 쪽 구분자 — norm 이 접지 않고 인용 글에 나오지 않는다


class HunkText(str):
    """hunk 글(str 그대로 쓴다) + `.sides` = (old 쪽 줄 norm 목록, new 쪽 줄 norm 목록) — 표지를 벗긴 인용의 줄 머리 대조(F-780 m1)."""
    sides = ((), ())


class MarkedForm(list):
    """diff 표지(`+` · `-`)를 벗긴 대조 꼴 — `.lines` = [(표지 | None, 벗긴 줄 norm)]. hunk 에서만 쓰고, 표지가 붙은 줄은 그 쪽 hunk 줄의
    머리와 맞아야 한다 — 연산자로 시작하는 코드(`-= 2`)가 벗긴 꼴(`= 2`)로 아무 줄에나 맞던 거짓 확인을 막는다(F-780 m1)."""
    lines = ()


def _marked(q: str, pieces: list) -> MarkedForm:
    f = MarkedForm(pieces)
    f.lines = tuple((l[:1] if l[:1] in ("+", "-") else None, norm(l[1:] if l[:1] in ("+", "-") else l)) for l in q.split("\n") if norm(l))
    return f


def _marked_ok(form: MarkedForm, text) -> bool:
    """표지가 붙은 줄마다 그 쪽(`-` old · `+` new) hunk 줄 하나가 그 줄의 말줄임 앞 머리로 시작한다. head 원문(HunkText 아님)이면 거짓."""
    if not isinstance(text, HunkText):
        return False
    old, new = text.sides
    for mark, body in form.lines:
        if mark is None:
            continue
        head = norm(ELLIPSIS_RE.split(body)[0])
        if head and not any(l.startswith(head) for l in (old if mark == "-" else new)):
            return False
    return True


def hunk_text(diff: str) -> dict:
    """파일 경로 → hunk 의 old 쪽(문맥 · 삭제) 글 + `SIDE` + new 쪽(문맥 · 추가) 글. 삭제된 파일은 `--- a/` 경로로 귀속한다.
    두 쪽을 나눠 두는 이유: 삭제 줄과 추가 줄을 diff 순서대로 이으면 어느 판에도 없는 글(두 판에 걸친 인용)이 맞는다 — `quote_found` 는 쪽마다 대조한다.
    헤더 경로는 diff_anchors 와 같게 푼다 — git 은 공백 경로 끝에 탭을 붙이고 비ASCII 경로를 따옴표 8진으로 쓴다."""
    da = anchors()
    files: dict = {}
    cur = old_path = None
    rem_old = rem_new = 0
    for line in diff.split("\n"):
        if rem_old > 0 or rem_new > 0:
            tag = line[:1]
            if tag in ("-", "+", " "):
                if tag in ("-", " "):
                    rem_old -= 1
                if tag in ("+", " "):
                    rem_new -= 1
                if cur is not None:
                    old, new = files.setdefault(cur, ([], []))
                    if tag in ("-", " "):
                        old.append(line[1:])
                    if tag in ("+", " "):
                        new.append(line[1:])
            continue                                 # '\ No newline at end of file' 는 세지 않는다
        if line.startswith("diff --git "):
            cur = old_path = None
            continue
        if line.startswith("--- "):
            p = da.strip_prefix(da.unquote_path(line[4:]))
            old_path = None if p == "/dev/null" else p
            continue
        if line.startswith("+++ "):
            p = da.strip_prefix(da.unquote_path(line[4:]))
            cur = old_path if p == "/dev/null" else p
            continue
        m = HUNK_RE.match(line)
        if m and cur is not None:
            rem_old = int(m.group(2)) if m.group(2) is not None else 1
            rem_new = int(m.group(4)) if m.group(4) is not None else 1
    out = {}
    for f, (o, n) in files.items():
        out[f] = HunkText(norm("\n".join(o)) + SIDE + norm("\n".join(n)))
        out[f].sides = (tuple(norm(x) for x in o), tuple(norm(x) for x in n))
    return out


def norm(s) -> str:
    return re.sub(r"\s+", " ", str(s or "")).strip()


def strip_abs(path: str, root, texts, index=None) -> str | None:
    """절대 경로 → 저장소 상대(F-765). (a) 트리 루트 접두(양쪽 realpath — macOS $TMPDIR 의 /var → /private/var) (b) 아니면 diff 경로 중
    경로 구간 단위로 끝이 맞는 것이 **하나뿐**이고 색인에 더 긴 끝 맞춤이 없을 때 그 경로 — 루트 바로 아래 diff 경로(`Package.swift`)는 색인이
    있을 때만(색인이 더 깊은 같은 이름 파일이 없음을 보였다) (c) 아니면 트리 색인(index) 중 구간 단위로 끝이 맞는 가장 긴 것(폴더 한 구간 이상 —
    다른 워크트리 접두가 붙은 파일).
    못 벗기면 None — 같은 basename · 다른 폴더를 합치지 않는다."""
    if root:
        base = os.path.realpath(root).rstrip("/") + "/"
        for p in dict.fromkeys((path, os.path.realpath(path))):
            if p.startswith(base):
                rel = posixpath.normpath(p[len(base):])
                if rel not in (".", "..") and not rel.startswith("../"):
                    return rel
    full = [f for f in index or () if "/" in f and path.endswith("/" + f)]   # 트리 상대 경로 전체가 끝에 붙어 있다(폴더 한 구간 이상) — 가장 긴 것이 그 파일
    hits = [d for d in texts or () if path.endswith("/" + d)]   # ⛔ "/" + d — 구간 단위(`mysrc/a.swift` 가 `src/a.swift` 로 풀리지 않는다)
    if len(hits) == 1 and ("/" in hits[0] or index) and not any(len(f) > len(hits[0]) for f in full):
        return hits[0]
    if len(hits) > 1:   # 끝 맞춤 후보는 서로의 꼬리다 — 가장 긴 것을 색인이 정확히 담고 더 긴 색인 맞춤이 없을 때만 그것(색인 없으면 모호 · F-780 GPT 008)
        top = max(hits, key=len)
        longer = any(len(f) > len(top) for f in full)
        if not longer:
            return top if top in full else None
    return max(full, key=len) if full else None   # 더 긴 색인 맞춤 — 후보가 하나일 때(위)와 같은 규칙


def resolve_file(c: dict, texts, root=None, index=None) -> str | None:
    """후보 경로를 diff 경로로 푼다 — §3 그룹 키와 근거 재실측이 같은 경로를 본다. 못 풀면 diff_anchors 의 사유를 돌려준다.
    절대 경로는 먼저 strip_abs 로 벗긴다(root = 트리 루트 · 없으면 diff 경로 끝 맞춤만) — 못 벗기면 ABS_WHY(경로는 그대로 둔다).
    fileAsGiven 은 받은 원래 경로다(벗긴 뒤 다시 풀어도 원래 값을 둔다)."""
    if texts is None or not c.get("file"):
        return None
    given = c["file"]
    if isinstance(given, str) and given.startswith("/"):
        rel = strip_abs(given, root, texts, index)
        if rel is None:
            return ABS_WHY
        c["fileAsGiven"], c["file"] = given, rel
    path, why = anchors().resolve_path(c["file"], texts)
    if path is not None and path != c["file"]:
        c.setdefault("fileAsGiven", c["file"])
        c["file"] = path
    return why


def strip_markers(q: str) -> str:
    """줄마다 앞의 diff 표지 한 글자(`+` · `-`)를 벗긴다 — 렌즈가 diff 줄을 접두째 인용한다(F-765).
    벗긴 꼴은 quote_forms 가 MarkedForm 으로 싸서 hunk 의 그 쪽 줄 머리와 맞을 때만 받는다(F-780 m1 — 연산자 머리 코드 `-= 2` 의 거짓 확인)"""
    return "\n".join(l[1:] if l[:1] in ("+", "-") else l for l in q.split("\n"))


def quote_forms(q: str) -> list:
    """인용 하나의 대조 꼴 — [조각 목록, …]. 원문 → diff 표지를 벗긴 꼴 → 각각을 말줄임(`…` · `...`)으로 나눈 조각(3자 이상)의 순서.
    하나라도 맞으면 맞음. 원문이 먼저다(코드 자체가 `+`·`-` 로 시작하거나 `...` 를 담는다). 빈 꼴은 넣지 않는다(빈 목록은 늘 맞는다)."""
    forms = []
    bases = list(dict.fromkeys((q, strip_markers(q))))
    wrap = lambda base, pieces: _marked(q, pieces) if base != q else pieces   # noqa: E731 — 벗긴 꼴은 표지 줄 머리 대조를 함께 든다(F-780 m1)
    for base in bases:
        whole = norm(base)
        if len(whole) >= 3 and [whole] not in forms:
            forms.append(wrap(base, [whole]))
    for base in bases:
        if ELLIPSIS_RE.search(base):
            pieces = [p for p in (norm(x) for x in ELLIPSIS_RE.split(base)) if p]
            short = [p for p in pieces if len(p) < 3]   # 기호만인 짧은 조각(`}` · `)`)은 버린다 · 글자 · 숫자가 든 짧은 조각(`qq`)이 있으면 조각 꼴을 만들지 않는다
            parts = None if any(re.search(r"\w", p) for p in short) else [p for p in pieces if len(p) >= 3] or None
            if parts and parts not in forms:
                forms.append(wrap(base, parts))
    return forms


def in_order(parts: list, text: str) -> bool:
    pos = 0
    for p in parts:
        i = text.find(p, pos)
        if i < 0:
            return False
        pos = i + len(p)
    return True


def quote_found(forms: list, text) -> bool:
    return text is not None and any(f and (not isinstance(f, MarkedForm) or _marked_ok(f, text)) and any(in_order(f, side) for side in text.split(SIDE))
                                    for f in forms)


class Cite(NamedTuple):
    """인용 옆 위치 표기 — path 없으면 None · plain = 백틱 밖 맨 글 · carried = 앞 줄에서 물려받음."""
    path: str | None = None
    plain: bool = False
    carried: bool = False


def quote_spans(evidence, hunk=None) -> list:
    """[(대조 꼴, 출처 Cite, 대안 출처 Cite | None)]. 백틱 구간이 없으면 전문 하나 · 백틱 `path:line` 은 위치 표기다(인용이 아니다) —
    단 그 글자가 후보 파일 hunk 에 그대로 있으면 인용이다(원문 먼저 — `host.name:8080` 같은 코드 · 문서 줄).
    백틱 밖 `이름.확장자:줄` 도 위치 표기로 센다(맨 글 — 약한 표지: 트리에서 파일로 못 풀면 쓰지 않는다) · 파일 이름 없는 `(:N)` 은 같은 줄 앞쪽
    마지막 파일 출처의 파일이다(없으면 후보 파일 · F-794 — 뒤쪽 다른 파일 출처에 귀속되지 않게).
    인용 옆 = 같은 줄에서 가장 가까운 위치 표기(앞뒤 · 거리가 같으면 앞 — 근거 꼴은 인용 바로 앞에 출처를 적는다) · 없으면 그 앞 줄들의
    위치상 마지막 위치 표기(백틱 · 맨 글을 위치순으로 섞어 고른다).
    대안 출처 = 고른 출처가 인용 **뒤**일 때만 — 다음 인용의 출처를 가장 가깝다고 잘못 물었을 수 있다(F-1122)."""
    ev = "\n".join(l for l in str(evidence or "").split("\n") if not REPORT_LINE_RE.match(l))
    ticks = list(QUOTE_RE.finditer(ev))
    if not ticks:
        forms = quote_forms(ev)
        return [(forms, Cite(), None)] if forms else []
    cites, out, cite_ids = [], [], set()
    for m in ticks:
        cm = CITE_SPAN_RE.fullmatch(m.group(1).strip())
        if cm and not (hunk is not None and norm(m.group(1)) in hunk):
            cites.append((m.start(), m.end(), ev.count("\n", 0, m.start()), cm.group("path"), False))
            cite_ids.add(m.start())
    spans_at = [(m.start(), m.end()) for m in ticks]
    for pm in PLAIN_CITE_RE.finditer(ev):           # 백틱 밖 맨 글 출처 — 백틱 안(코드 · 위치 표기)은 위에서 다뤘다
        if not any(s <= pm.start() < e for s, e in spans_at):
            cites.append((pm.start(), pm.end(), ev.count("\n", 0, pm.start()), pm.group("path"), True))
    cites.sort()
    files = list(cites)
    for bm in BARE_LINE_RE.finditer(ev):            # `(:40)` — 같은 줄 앞쪽 마지막 파일 출처를 물려받는다 · 없으면 후보 파일(None · F-794)
        if not any(s <= bm.start() < e for s, e in spans_at):
            ln = ev.count("\n", 0, bm.start())
            prev = [(p, w) for s, e, l2, p, w in files if l2 == ln and e <= bm.start()]
            cites.append((bm.start(), bm.end(), ln, *(prev[-1] if prev else (None, False))))
    cites.sort(key=lambda c: c[0])
    for m in ticks:
        if m.start() in cite_ids:
            continue
        forms = quote_forms(m.group(1))
        if not forms:
            continue
        line = ev.count("\n", 0, m.start())
        same = [(max(s - m.end(), m.start() - e), e > m.start(), p, w) for s, e, ln, p, w in cites if ln == line]
        before = [(p, w) for s, e, ln, p, w in cites if ln < line]
        up = Cite(*before[-1], True) if before else Cite()
        near, alt = up, None
        if same:
            _, after, path, plain = min(same)
            near = Cite(path, plain)
            if after:
                ahead = [(p, w) for s, e, ln, p, w in cites if ln == line and e <= m.start()]
                alt = Cite(*ahead[-1]) if ahead else up
        out.append((forms, near, alt))
    return out


_UNAVAILABLE = object()


def head_text(tree, rel, ctx, space="head"):
    """트리 파일 원문(공백 정규화) · 없으면 None · 트리 밖 symlink 등 TreeUnavailable 이면 _UNAVAILABLE(ctx warns 에 사유). 경로마다 한 번 읽는다.
    space = 캐시 칸 — base 사본은 "base"(같은 상대 경로의 head 원문과 섞이지 않는다)."""
    cache = ctx.setdefault("cache", {})
    key = rel if space == "head" else (space, rel)
    if key not in cache:
        try:
            raw = tree.read_text(rel) if rel else None
            cache[key] = None if raw is None else norm(raw)
        except brief().TreeUnavailable as e:
            ctx.setdefault("warns", []).append(str(e))
            cache[key] = _UNAVAILABLE
    return cache[key]


def under_root(path: str, root) -> str | None:
    """절대 경로가 root 아래면 root 상대 경로(양쪽 realpath — macOS /var → /private/var) · 아니면 None."""
    if not root or not path.startswith("/"):
        return None
    base = os.path.realpath(root).rstrip("/") + "/"
    for p in dict.fromkeys((path, os.path.realpath(path))):
        if p.startswith(base):
            rel = posixpath.normpath(p[len(base):])
            if rel not in (".", "..") and not rel.startswith("../"):
                return rel
    return None


def cite_target(cite: str, tree, texts, ctx):
    """인용 옆 `path:line` 의 경로 → 트리 상대 경로 | None(못 푼다). 절대 경로는 strip_abs · 트리에 없는 상대 경로는 diff 경로로 한 번 푼다."""
    if cite.startswith("~"):
        return None
    if cite.startswith("/"):
        return strip_abs(cite, tree.root, texts, ctx.get("index"))
    rel = posixpath.normpath(cite)
    if rel in (".", "..") or rel.startswith("../"):
        return None
    try:
        if tree.exists(rel):
            return rel
    except brief().TreeUnavailable as e:
        ctx.setdefault("warns", []).append(str(e))
        return rel
    hit, _ = anchors().resolve_path(rel, texts or {})
    if hit:
        return hit
    same = [f for f in ctx.get("index") or () if f.endswith("/" + rel)]   # 이름 · 경로 끝만 적은 출처 — 트리에 하나뿐일 때만(여럿이면 풀지 않는다)
    return same[0] if len(same) == 1 else rel


def check_quote(forms, cite, plain, file, hunk, texts, tree, ctx, carried=False) -> tuple:
    """인용 하나 → (hold 키 | None, head 원문으로 확인했나, 대조한 파일 | None). evidence_verdict 와 계측이 같은 규칙을 쓴다.
    출처가 후보 파일 밖의 파일로 풀리면 **그 파일**(hunk · head)만 본다 — 후보 파일 hunk 에 같은 글자가 있어도 다른 파일을 가리킨
    인용을 확인하지 않는다(적힌 자리에서 찾았을 때만 확인) — 단 같은 줄 출처일 때다. 앞 줄에서 물려받은 출처(carried)는 추정한 귀속이라
    후보 파일 hunk 를 먼저 본다(`출처 a:7 `코드`` 다음 줄 `이 PR: `코드`` 꼴). 트리가 없으면 출처를 풀 수 없어 후보 파일 hunk 만 본다."""
    if carried and quote_found(forms, hunk):
        return None, False, file
    base = ctx.get("base")
    brel = under_root(cite, base.root) if base is not None and cite else None
    if brel is not None:   # 출처가 base 사본 — 그 원문만 본다(같은 상대 경로의 head 로 풀지 않는다 · F-778)
        text = head_text(base, brel, ctx, "base")
        if text not in (None, _UNAVAILABLE) and quote_found(forms, text):
            return None, "base", "base:" + brel
        return "baseQuoteMismatch", False, "base:" + brel
    rel = None
    if tree is not None and cite is not None:
        rel = cite_target(cite, tree, texts, ctx)
        if plain and (rel is None or head_text(tree, rel, ctx) in (None, _UNAVAILABLE)):
            rel = None                                 # 맨 글(`host.name:8080` 등)이 파일로 안 풀리면 출처로 쓰지 않는다
    own = tree is None or (rel is None and (cite is None or plain))
    target = file if own else rel
    if quote_found(forms, hunk if target == file else (texts or {}).get(target)):
        return None, False, target
    if tree is None:
        return "notInHunk", False, target
    text = head_text(tree, target, ctx)
    if text is _UNAVAILABLE:                           # 트리를 못 읽었다 — hunk 만 본 것과 같다
        return ("notInHunk" if hunk is not None else "pathNotInDiff"), False, target
    if text is None:
        return "headFileMissing", False, target
    if quote_found(forms, text):
        return None, True, target
    return ("quoteMismatch" if own else "headLineMismatch"), False, target


def evidence_verdict(cand: dict, texts, path_why, tree=None, ctx=None) -> tuple:
    """(판정, 사유, hold 키). 판정 None = 재실측하지 않았다(fixture). hold 키는 판정이 false 일 때만 — 머리말 'hold 사유' 의 순서로 하나.
    트리가 없으면 인용 구간이 모두 **그 파일** hunk 에 있어야 true. 트리가 있으면 hunk 에 없는 인용을 인용 옆 `path:line` 파일 ·
    없으면 후보 파일의 head 원문에서 찾는다. ⛔ file 이 없으면 false — 전 파일을 뒤지면 다른 파일의 같은 문자열이 확인으로 오인된다."""
    if texts is None:
        return None, None, None
    if not cand.get("file"):
        return False, "file 없음 — 어느 hunk 인지 몰라 재실측하지 않았다", "pathUnresolved"
    if path_why and (path_why != "path_not_in_diff" or tree is None):
        return False, f"경로를 diff 에서 풀지 못했다 — {path_why}", "pathNotInDiff" if path_why == "path_not_in_diff" else "pathUnresolved"
    hunk = None if path_why else texts[cand["file"]]
    quotes = quote_spans(cand.get("evidence"), hunk)
    if not quotes:
        return False, "3자 이상의 인용이 없다", "noQuote"
    ctx = {} if ctx is None else ctx
    fails, via = [], set()
    for forms, cite, alt in quotes:
        key, head, _ = check_quote(forms, cite.path, cite.plain, cand["file"], hunk, texts, tree, ctx, cite.carried)
        if key and alt:                                # 뒤 출처에서 못 찾았다 — 후보 파일 hunk · 앞 출처에 있으면 확인이다(F-1122)
            if quote_found(forms, hunk):
                key = None
            elif alt.path:
                key2, head2, _ = check_quote(forms, alt.path, alt.plain, cand["file"], hunk, texts, tree, ctx, alt.carried)
                key, head = (key, head) if key2 else (None, head2)
        if head:
            via.add(head)
        if key and key != "baseQuoteMismatch" and any(quote_found(forms, d) for d in (ctx.get("docs") or {}).values()):
            own = head_text(tree, cand["file"], ctx) if tree is not None else None
            if not (quote_found(forms, hunk) or (own is not _UNAVAILABLE and quote_found(forms, own))):
                key = "evidenceDocQuote"   # 근거 문서에만 있는 글 — 코드 근거가 아니다(따로 센다 · F-778) · 후보 파일에 있으면 실제 사유를 둔다(F-794)
        if key:
            fails.append(key)
    if not fails:
        return True, (" · ".join(n for v, n in ((True, HEAD_NOTE), ("base", BASE_NOTE)) if v in via) or None), None
    if all(f == "notInHunk" for f in fails):
        return False, f"인용 {len(fails)}/{len(quotes)} 구간이 그 파일 hunk 에 없다", "notInHunk"
    return False, f"인용 {len(fails)}/{len(quotes)} 구간을 확인하지 못했다 — 첫 구간: {HOLD_TEXT[fails[0]]}", fails[0]


# ── 입력 정규화 ────────────────────────────────────────────────────
def spans(line_range) -> list:
    out = []
    for part in re.split(r"[,;]", str(line_range or "")):
        nums = [int(n) for n in re.findall(r"\d+", part)]
        if nums:
            out.append((min(nums), max(nums)))
    return out


def overlap(a: list, b: list) -> bool:
    return any(x[0] <= y[1] and y[0] <= x[1] for x in a for y in b)


def gpt_path(p):
    """GPT 독립 첫 패스는 격리 dir 의 `head/` 스냅샷을 본다 — 접두를 벗겨 레포 상대 경로로 맞춘다."""
    if not p:
        return p
    if "/head/" in p:
        return p.split("/head/", 1)[1]
    return p[len("head/"):] if p.startswith("head/") else p


def candidate(item: dict, source: str, lens) -> dict:
    if not isinstance(item, dict) or item.get("id") in (None, ""):
        raise Reject(f"{source} 후보가 id 를 가진 객체가 아니다 — {str(item)[:80]}")
    cid = f"{source}:{item['id']}"
    sev = item.get("finalSeverity") or item.get("severity")   # finalSeverity 가 확정값이다. crossSeverity 만 있는 옛 반환은 제안이라 원본을 쓴다(§9)
    if sev not in SEVERITIES:
        raise Reject(f"{cid} — severity {sev!r} 는 {' · '.join(SEVERITIES)} 밖이다(없으면 게시 등급을 매길 수 없다)")
    conf = item.get("confidence")
    if conf is not None and (isinstance(conf, bool) or not isinstance(conf, (int, float)) or not 0 <= conf <= 100):
        raise Reject(f"{cid} — confidence {conf!r} 는 0-100 숫자가 아니다(문자열이면 확신도 하한을 조용히 비켜 간다)")
    lim = item.get("limits")
    if lim is not None and (not isinstance(lim, list) or any(not isinstance(x, dict) or x.get("kind") not in LIMIT_KINDS for x in lim)):
        raise Reject(f"{cid} — limits 는 [{{kind: {' · '.join(LIMIT_KINDS)}, note}}] 배열이다(모르는 kind 를 건너뛰면 severity cap 이 조용히 빠진다) — {str(lim)[:80]}")
    ru = rule_unsourced(item)
    if ru is True and not any(x.get("kind") == RULE_UNSOURCED for x in lim or ()):
        lim = list(lim or ()) + [{"kind": RULE_UNSOURCED, "note": "규칙 · 지침 · 컨벤션 위반을 주장하는데 저장소 상대 `path:line` 출처 인용도 "
                                  "ruleRef 도 없다 — 저장소 밖 개인 지침일 수 있다(F-768)"}]   # 새 목록 — 입력 항목을 고치지 않는다
    return {
        "id": cid, "source": source, "lens": lens,
        "file": gpt_path(item.get("file")) if source == "gpt" else item.get("file"),
        "line_range": item.get("line_range"),
        "discoveryAxis": item.get("discoveryAxis") or "unknown",
        "craftAxis": item.get("craftAxis"), "ruleRef": item.get("ruleRef"),
        "severity": sev,
        "origin": item.get("origin"), "confidence": conf,
        "evidence": item.get("evidence"),
        "title": item.get("title") or item.get("description"),
        "crossVerdict": item.get("crossVerdict"), "crossVerdicts": item.get("crossVerdicts"),
        "counterVerdict": item.get("counterVerdict"),
        **({"limits": lim} if lim else {}),
        **({"_ruleCites": ru} if isinstance(ru, list) else {}),   # merge 가 색인과 대조하고 지운다(출력에 남지 않는다)
        # GPT 원문 대안 · 설명 — Curate 검사기가 게시 대안을 이 원문과 대조한다(F-899 · 빈 원문도 싣는다 — '원문 없음' 과 옛 병합본을 가른다)
        **{k: item[k] for k in ("suggestion", "detail") if source == "gpt" and isinstance(item.get(k), str)},
    }


def _same_file(a: str, b) -> bool:
    """같은 파일 — 같거나 한쪽이 다른 쪽의 경로 구간 단위 끝이다(후보 file 이 벗기기 전 절대 경로 · 이름만이어도). 다른 폴더의 같은 이름도
    같다고 보지만 그 쪽은 rule-unsourced 를 다는 방향(cap suggestion · fail-closed)이다."""
    return bool(b) and (a == b or b.endswith("/" + a) or a.endswith("/" + b))


def rule_unsourced(item: dict) -> bool:
    """F-768 — 원본 항목(제목 · 설명 · detail · 근거)의 산문(백틱 밖)이 규칙 · 지침 · 컨벤션을 드는데 출처가 없는가.
    출처 = ruleRef(검증된 규칙 레코드 id) 또는 저장소 상대 `path:line`(백틱 안팎 · `..` 로 루트 밖이 되면 세지 않는다).
    후보 자기 파일을 가리키는 `path:line` 은 위반 자리(근거 꼴 F-775 가 인용마다 앞에 두는 표기)라 출처로 세지 않는다.
    돌려주는 값: True = 출처 없음 · False = 출처 없음 아님(주장 아님 · ruleRef) · 경로 목록 = 그 경로들을 출처로 셌다 — 트리 색인이 있으면
    merge 가 그 경로가 색인에 있는지 다시 본다(F-780 M1 — A/B 대조 팔 3건: head 에 없는 .swift 경로가 출처로 셌다)"""
    if str(item.get("ruleRef") or "").strip():
        return False
    own = posixpath.normpath(str(item["file"])) if item.get("file") else None   # 벗기기 전 값(절대 · 이름만)일 수 있다 — _same_file 이 끝 맞춤으로 본다
    body = "\n".join(str(item.get(k)) for k in ("title", "description", "detail", "evidence") if item.get(k))
    if not RULE_WORD_RE.search(DOMAIN_RULE_RE.sub(" ", QUOTE_RE.sub(" ", body))):    # 백틱 안의 코드 낱말(`let rule = …`) · 영역 규칙은 주장이 아니다
        return False
    cites = []
    for m in SOURCE_CITE_RE.finditer(body):
        rel = posixpath.normpath(m.group("path"))
        if rel not in (".", "..") and not rel.startswith("../") and not _same_file(rel, own):
            cites.append(rel)
    return list(dict.fromkeys(cites)) or True


def _in_index(rel: str, index) -> bool:
    """출처 경로가 트리 색인에 있나 — 저장소 상대 그대로 · 이름만이면 구간 단위 끝 맞춤."""
    return rel in index or any(f.endswith("/" + rel) for f in index)


def premises(doc) -> list | None:
    """렌즈의 재지 않은 전제(F-763) — 최상위 unverifiedPremises 와 reviews[].unverifiedPremises 를 [{lens, …원래 칸}] 로.
    lens = 그 review 의 agent, 없으면 그 review 의 lens, 없으면 행의 lens(최상위 행) · 그래도 없으면 None(키는 늘 있다 —
    limits_preserved 가 (lens, claim) 으로 대조한다). 어디에도 키가 없으면 None — 0행과 구분한다(axis_rows 와 같다)."""
    if not isinstance(doc, dict):
        return None
    rows, seen = [], False
    parts = [(doc, None)] + [(r, r.get("agent") or r.get("lens")) for r in doc.get("reviews") or [] if isinstance(r, dict)]
    for part, lens in parts:
        raw = part.get("unverifiedPremises")
        if raw is None:
            continue
        if not isinstance(raw, list):
            raise Unrun("unverifiedPremises 가 배열이 아니다 — 전제를 0건으로 세지 않는다")
        seen = True
        for p in raw:
            if not isinstance(p, dict) or not isinstance(p.get("claim"), str) or not p["claim"].strip():
                raise Unrun(f"unverifiedPremises 행 형식 오류 — claim 문자열을 가진 객체다: {str(p)[:80]}")
            rows.append({"lens": lens or p.get("lens"), **{k: v for k, v in p.items() if k != "lens"}})
    return rows if seen else None


def probe_gap(scope: dict) -> str | None:
    """실행으로 잰 근거에 기댄 판정이 주장 범위를 덮는가 — 빠진 칸 문구 | None. 관찰(F-1336)과 E8 제외(F-1090)가 함께 쓴다."""
    if not all(str(scope.get(k) or "").strip() for k in ("claimed", "measured")) or not isinstance(scope.get("covers"), bool):
        return "scope{claimed: 주장 범위, measured: 잰 범위(API · 런타임 · 기기 · 상태), covers: true|false} 가 없다"
    return None if scope["covers"] else "scope.covers 가 false 다 — 잰 범위가 주장을 덮지 못한다"


def set_gap(text: str, sc: dict) -> str | None:
    """집합이 같다 · 그것뿐이라는 주장에 센 수(scope.count)가 있는가 — 빠진 칸 문구 | None(F-1084)."""
    only = any(SCOPE_ONLY_RE.search(x) and not COUNTED_RE.search(x) for x in re.split(r"[;\n]|\.\s", text))   # 같은 문장에서 센 수만 센 것이다
    if not (SCOPE_SET_RE.search(text) or only) or re.search(r"\d", str(sc.get("count") or "")):
        return None
    return ("집합이 같다 · 그것뿐이라고 적었는데 scope.count(그 집합의 원소를 센 줄 — 코드 · 응답 견본 · 테스트 데이터)가 없다. "
            "종류를 센 것은 개수가 아니다 · 못 세면 기각하지 않고 질문으로 둔다(F-1084)")


def entry_gap(text: str, sc: dict, texts, same) -> str | None:
    """두 경로가 같다는 주장(same 꼴)에 바깥 진입점(scope.entry)이 있는가 — 빠진 칸 문구 | None. texts = diff 의 {경로: …}(F-1130)."""
    if not same.search(text):
        return None
    m = ENTRY_RE.search(str(sc.get("entry") or ""))
    if not m:
        return "두 경로가 같다고 적었는데 scope.entry(사용자 동작 · 외부 입력이 처음 닿는 함수 `path:line`)가 없다(F-1130)"
    if any(_same_file(m["path"], f) for f in texts or ()) and not str(sc.get("entryNote") or "").strip():
        return (f"scope.entry {m['path']} 는 이 diff 안 파일이다 — 그 함수를 부르는 바깥 함수부터 다시 재거나, 위에 부르는 곳이 없음을 "
                "scope.entryNote 에 적는다(F-1130)")
    return None


def lead_scope(doc, texts) -> None:
    """Lead 입력(issues 최상위)의 동등성 주장 — 관찰과 같은 진입점 칸을 요구한다(F-1130). 렌즈 반환(reviews)은 묻지 않는다."""
    for i in doc.get("issues") or [] if isinstance(doc, dict) else []:
        text = " ".join(str(i.get(k) or "") for k in ("title", "what", "description", "detail")) if isinstance(i, dict) else ""
        if text and (gap := entry_gap(text, i["scope"] if isinstance(i.get("scope"), dict) else {}, texts, PATHS_SAME_RE)):
            raise Reject(f"발견 {i.get('id')} — {gap}")


def observations(doc, texts=None) -> list:
    """Claude 입력 최상위 observations — Lead 가 검토하고 기각한 관찰을 disposition exclude 후보로 옮긴다(F-643). 키가 없으면 []."""
    raw = doc.get("observations") if isinstance(doc, dict) else None
    if raw is None:
        return []
    if not isinstance(raw, list):
        raise Unrun("observations 가 배열이 아니다 — 관찰을 0건으로 세지 않는다")
    out = []
    for o in raw:
        miss = [k for k in OBS_FIELDS if not isinstance(o, dict) or not str(o.get(k) if o.get(k) is not None else "").strip()]
        if not miss and not spans(o["line_range"]):
            miss = ["line_range(줄 번호)"]
        if miss:
            raise Reject(f"관찰 {str(o)[:80]} — {' · '.join(miss)} 가 비었다(observations[{{{', '.join(OBS_FIELDS)}}}] — 기각 사유 · 위치가 없으면 흔적이 아니다)")
        um = UNMEASURED_RE.search(str(o["reason"]))
        if um:
            raise Reject(f"관찰 {o['id']} — reason 이 재지 못한 사유다({um.group(0)!r}). 잰 결과 없는 기각은 관찰이 아니라 재지 않은 전제다 — "
                         "최상위 unverifiedPremises[{claim, …}] 로 옮긴다(F-1003)")
        reason, sc = str(o["reason"]), o["scope"] if isinstance(o.get("scope"), dict) else {}
        probe = probe_gap(sc) if PROBE_RE.search(reason) else None
        gaps = [g for g in (set_gap(reason, sc), entry_gap(reason, sc, texts, SCOPE_SAME_RE), probe and f"실행으로 잰 근거인데 {probe}(F-1336)") if g]
        if gaps:
            raise Reject(f"관찰 {o['id']} — {' · '.join(gaps)}")
        out.append({"id": f"claude:{o['id']}", "source": "claude", "lens": "observation", "observation": True,
                    "file": o["file"], "line_range": o["line_range"], "title": o["what"],
                    "disposition": "exclude", "disposition_reason": o["reason"],
                    **({"scope": o["scope"]} if isinstance(o.get("scope"), dict) else {})})
    return out


def items_of(obj: dict, keys=("issues", "findings")):
    """issues · findings 배열 — 둘 다 없으면 None(0건으로 세지 않는다)."""
    return next((obj[k] for k in keys if isinstance(obj.get(k), list)), None)


def unique(cands: list, qualify: bool = False) -> list:
    """id 가 겹치면 verdict 대상과 그룹 멤버가 모호해진다. reviews 입력은 겹친 id 에 렌즈를 붙여 가르고, 그래도 겹치면 거부한다."""
    n = collections.Counter(c["id"] for c in cands)
    if qualify:
        for c in cands:
            if n[c["id"]] > 1 and c["lens"]:
                src, rest = c["id"].split(":", 1)
                c["id"] = f"{src}:{c['lens']}:{rest}"
        n = collections.Counter(c["id"] for c in cands)
    dup = sorted(i for i, k in n.items() if k > 1)
    if dup:
        raise Reject(f"후보 id 가 겹친다 — {dup}")
    return cands


def claude_candidates(doc) -> list:
    if not isinstance(doc, dict):
        raise Unrun("Claude 입력이 JSON 객체가 아니다")
    items = items_of(doc)
    if items is not None:
        return unique([candidate(i, "claude", str(i.get("id", "")).split(":")[0] or None if isinstance(i, dict) else None) for i in items])
    if isinstance(doc.get("reviews"), list):
        out = []
        for n, r in enumerate(doc["reviews"]):
            got = items_of(r) if isinstance(r, dict) else None
            if got is None:
                raise Unrun(f"reviews[{n}] 에 issues · findings 배열이 없다 — 그 렌즈를 0건으로 세지 않는다")
            out += [candidate(i, "claude", r.get("agent")) for i in got]
        return unique(out, qualify=True)
    raise Unrun("Claude 입력에 issues · findings · reviews 가 없다")


def gpt_candidates(doc) -> tuple:
    if not isinstance(doc, dict):
        raise Unrun("GPT 입력이 JSON 객체가 아니다")
    if doc.get("contaminated") is True or doc.get("contamination"):
        raise Reject(f"GPT 입력에 오염 표시가 있다 — 독립 첫 패스가 아니다: {doc.get('contamination') or 'contaminated: true'}")
    items = items_of(doc, keys=("findings", "issues"))
    if items is None:
        raise Unrun("GPT 입력에 findings · issues 배열이 없다 — 알아보지 못하는 형태를 GPT 0건으로 병합하지 않는다")
    verdicts = doc.get("verdicts") or []
    if not isinstance(verdicts, list):
        raise Unrun("GPT verdicts 가 배열이 아니다")
    # GPT 독립 첫 패스는 craft 를 결함과 다른 배열에 둔다(schemas/gpt_independent_review_schema.json) — 빠뜨리면 craft 지적이 조용히 사라진다.
    #    렌즈 "craft" 로 읽어 id 가 결함과 겹칠 때만 gpt:gpt:X · gpt:craft:X 로 가른다. craftAxis 가 없으면 결함 채널로 섞이므로 거부한다
    craft = doc.get("craft")
    if craft is not None and not isinstance(craft, list):
        raise Unrun("GPT craft 가 배열이 아니다")
    for c in craft or []:
        if not isinstance(c, dict) or not c.get("craftAxis"):
            raise Reject(f"GPT craft 항목에 craftAxis 가 없다 — 결함 채널로 섞지 않는다: {str(c)[:80]}")
    return unique([candidate(i, "gpt", "gpt") for i in items] + [candidate(c, "gpt", "craft") for c in craft or []], qualify=True), verdicts


def gpt_sidecars(gpt_path: str, diff_path: str) -> None:
    """런처(gpt_independent.sh) 산출이면 옆 파일로 판정한다 — 런처는 오염을 본문이 아니라 `.contaminated` 옆 파일로만 남긴다.
    감사가 없으면 런처 밖 입력(/fz-gpt review 등 — 독립성을 주장하지 않는 기존 경로)이라 그대로 받는다."""
    stem = gpt_path[:-5] if gpt_path.endswith(".json") else gpt_path
    if os.path.exists(stem + ".contaminated"):
        raise Reject(f"GPT 독립 첫 패스가 오염으로 끝났다({stem}.contaminated) — 병합하지 않는다")
    if not os.path.exists(stem + ".audit.json"):
        return
    audit = load(stem + ".audit.json")
    if audit.get("exit") != 0 or audit.get("isolationApplied") is not True:
        raise Reject(f"GPT 독립 첫 패스가 통과하지 못했다 — exit {audit.get('exit')} · 격리 {audit.get('isolationApplied')} · {audit.get('note')}")
    want = (audit.get("inputs") or {}).get("diff.patch")
    if not want:
        raise Unrun("런처 감사에 diff 해시가 없다 — 어느 diff 를 봤는지 모르는 GPT 입력으로 판정하지 않는다")
    try:
        got = hashlib.sha256(pathlib.Path(diff_path).read_bytes()).hexdigest()
    except OSError as e:
        raise Unrun(f"diff 를 읽을 수 없다 — {e}")
    if want != got:
        raise Reject(f"stale — GPT 독립 첫 패스가 본 diff({want[:12]})와 병합 diff({got[:12]})가 다르다. 다시 돌리거나 --gpt-unavailable 로 사유를 적는다")


def axis_rows(doc, keys) -> list | None:
    """axisCoverage 행(본문 · reviews[] 렌즈별). 어디에도 없으면 None — 0행과 구분한다."""
    if not isinstance(doc, dict):
        return None
    rows, seen = [], False
    for part, lens in [(doc, None)] + [(r, r.get("agent")) for r in doc.get("reviews") or [] if isinstance(r, dict)]:
        k = next((k for k in keys if part.get(k) is not None), None)
        if k is None:
            continue
        if not isinstance(part[k], list):
            raise Unrun(f"{k} 가 배열이 아니다")
        seen = True
        for row in part[k]:
            if not isinstance(row, dict) or not isinstance(row.get("axis"), str) or not isinstance(row.get("status"), str):
                raise Unrun(f"{k} 행 형식 오류 — axis · status 는 문자열이다: {str(row)[:80]}")
            rows.append({"axis": row["axis"], "status": row["status"], "note": row.get("note"), **({"lens": lens} if lens else {})})
    return rows if seen else None


def merge_axes(claude_rows, gpt_rows) -> list | None:
    """축별 병합 — 판정은 높은 쪽(finding ≡ found > gap > none > not_applicable). 모르는 값은 gap 으로 센다."""
    if claude_rows is None and gpt_rows is None:
        return None
    every = (claude_rows or []) + (gpt_rows or [])
    out = []
    for ax in list(CRAFT_AXES) + sorted({r["axis"] for r in every} - set(CRAFT_AXES)):
        sides = {name: [{k: v for k, v in r.items() if k != "axis"} for r in rows or [] if r["axis"] == ax]
                 for name, rows in (("claude", claude_rows), ("gpt", gpt_rows))}
        ranks = [AXIS_RANK.get(r["status"], 2) for side in sides.values() for r in side]
        out.append({"axis": ax, "status": AXIS_NAME[max(ranks)] if ranks else "gap", **sides})   # 아무도 안 본 축 = gap
    return out


# ── 병합 ───────────────────────────────────────────────────────────
def axis_key(c):
    return ("craft", c["craftAxis"]) if c.get("craftAxis") else ("defect", c["discoveryAxis"])


def group(cands: list) -> list:
    """union-find — 같은 파일 · 같은 축 · 줄 범위가 겹치면 한 그룹. 위치를 모르면 혼자다."""
    parent = list(range(len(cands)))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i
    sp = [spans(c.get("line_range")) for c in cands]
    for i in range(len(cands)):
        for j in range(i + 1, len(cands)):
            a, b = cands[i], cands[j]
            if not a.get("file") or a.get("file") != b.get("file") or axis_key(a) != axis_key(b) or not sp[i] or not sp[j]:
                continue
            if overlap(sp[i], sp[j]):
                parent[find(i)] = find(j)
    buckets: dict = {}
    for i in range(len(cands)):
        buckets.setdefault(find(i), []).append(cands[i])
    return list(buckets.values())


def grade(c: dict) -> str:
    sev = c["effectiveSeverity"]
    if c.get("disposition") == "question":
        return "hold"                                # §6 reverse — oracle 로 판별하기 전에는 게시하지 않는다
    if c["evidenceVerified"] is False:
        return "hold"
    conf = c.get("confidence")
    low = isinstance(conf, (int, float)) and conf < CONFIDENCE_FLOOR
    if c.get("craftAxis"):
        return "post" if c.get("ruleRef") and sev in ("critical", "major", "minor") and not low else "suggestion"
    if sev == "suggestion":
        return "suggestion"
    return "hold" if low else "post"


def merge(claude: list, gpt: list, verdicts: list, texts, gpt_unavailable, axes=None, obs=(), tree=None, premises=None, base=None, docs=None) -> dict:
    """tree = review_brief.open_tree 의 Tree(근거 대조 · 절대 경로의 루트) · premises = premises(Claude 문서) — 둘 다 없으면 예전 그대로.
    base = review_brief.open_partial_tree(gather base/ 사본) · docs = {경로: 근거 문서 글} — 없으면 예전 그대로(F-778)."""
    cands = [dict(c) for c in claude + gpt]
    notes = [dict(o) for o in obs]                   # Lead 관찰 — 판정이 끝났다(exclude). 경로만 풀고 등급 · 그룹 · 귀속에 넣지 않는다
    dup = sorted(i for i, k in collections.Counter(c["id"] for c in cands + notes).items() if k > 1)
    if dup:
        raise Reject(f"관찰 id 가 후보 id 와 겹친다 — {dup}(observations 의 id 는 issues 와 다르게 단다)")
    root = getattr(tree, "root", None) or None
    ctx = {"cache": {}, "warns": [], "base": base, "docs": {k: norm(v) for k, v in (docs or {}).items()}}
    try:
        ctx["index"] = tree.all_files() if tree is not None else None   # 이름 · 경로 끝으로 파일을 찾는 색인(출처 · 절대 경로)
    except brief().TreeUnavailable as e:
        ctx["index"] = None
        ctx["warns"].append(f"트리 색인 실패 — {e}")
    path_warn = 0
    for o in notes:
        why = resolve_file(o, texts, root, ctx["index"])
        path_warn += why == ABS_WHY
        if why:   # 거부하지 않는다(diff 밖 파일의 관찰도 기각 흔적이다) — 그 경로는 스레드 path 와 맞지 않아 대조에서 빠진다는 것을 남긴다
            o["pathNote"] = f"경로를 diff 에서 풀지 못했다({why}) — 기존 스레드 대조에서 빠진다"
    by_id = {c["id"]: c for c in cands}
    for c in cands:
        path_why = resolve_file(c, texts, root, ctx["index"])
        path_warn += path_why == ABS_WHY
        cites = c.pop("_ruleCites", None)
        if cites and ctx["index"] is not None and not any(_in_index(r, ctx["index"]) for r in cites) \
                and not any(x.get("kind") == RULE_UNSOURCED for x in c.get("limits") or ()):
            c["limits"] = list(c.get("limits") or ()) + [{"kind": RULE_UNSOURCED, "note": f"출처로 든 경로가 리뷰 대상 트리에 없다({', '.join(cites[:3])}{f' …외 {len(cites) - 3}건' if len(cites) > 3 else ''}) — "
                                                           "저장소 밖 개인 지침일 수 있다(F-768 · F-780)"}]
        c["effectiveSeverity"] = "suggestion" if c.get("origin") == "pre-existing" or c.get("limits") else c.get("severity")
        if c.get("limits"):
            c["severityCap"] = "limits:" + ",".join(sorted({x["kind"] for x in c["limits"]}))
        c["nonBlocking"] = c.get("origin") == "improvement"
        c["evidenceVerified"], c["evidenceNote"], hold_key = evidence_verdict(c, texts, path_why, tree, ctx)
        if c["evidenceVerified"] is False:
            c["holdReason"] = hold_key
        c["disposition"] = None                      # ⛔ exclude 는 매기지 않는다 — include·observation 도 Lead 판정
        c["leadCheck"] = c.get("crossVerdict") == "contested"
        c["foundBy"] = [c["source"]]
    for v in verdicts:
        kind = v.get("verdict") if isinstance(v, dict) else None
        if kind not in VERDICT_KINDS:
            raise Reject(f"GPT verdict 종류 {kind!r} 는 §6 밖이다 — {' · '.join(VERDICT_KINDS)}")
        c = by_id.get(f"claude:{v.get('target')}")
        if c is None:
            raise Reject(f"GPT verdict 대상 {v.get('target')!r} 가 Claude 후보에 없다 — 조용히 버리지 않는다")
        c["gptVerdict"] = kind
        if kind == "agree":
            c["foundBy"].append("gpt-verdict")
        elif kind == "supplement":
            c["gptNote"] = v.get("note")
        elif kind == "challenge":
            c["leadCheck"] = True
            c["gptNote"] = v.get("note")
        elif kind in ("reverse", "abstain"):
            c["disposition"] = "question"
            c["oracle"] = v.get("oracle") or v.get("note") or "판별 방법 미기재 — Lead 가 적는다"
            if kind == "abstain":
                c["gptNote"] = "GPT 판정 보류 — 근거 부족 신호(유지로 올리지 않는다 · F-153)"
    for c in cands:
        c["grade"] = grade(c)
    groups = sorted(group(cands), key=lambda g: min((m.get("file") or "", (spans(m.get("line_range")) or [(0, 0)])[0][0], m["id"]) for m in g))
    out, gsum = [], []
    for n, g in enumerate(groups, 1):
        srcs = {m["source"] for m in g}
        attr = "both" if {"claude", "gpt"} <= srcs else ("claude_only" if "claude" in srcs else "gpt_only")
        members = sorted(g, key=lambda m: m["id"])
        for m in members:
            m["group"] = n
            m["attribution"] = attr
            out.append(m)
        gsum.append({"group": n, "file": members[0].get("file"), "axis": list(axis_key(members[0])), "attribution": attr,
                     "members": [m["id"] for m in members]})
    if len(out) != len(cands):
        raise Reject(f"후보 보존 위반 — 입력 {len(cands)} ≠ 출력 {len(out)}(AC-4)")
    if any(c.get("disposition") == "exclude" for c in out):
        raise Reject("disposition exclude 는 Lead 전용이다 — 병합이 싣는 exclude 는 Lead 관찰(observations)뿐이다")
    # 보고서는 후보를 한 목록에만 싣는다 — question 은 등급 목록보다 앞선다(post 만 읽는 소비자가 GPT 가 뒤집은 항목을 게시하지 않게)
    report = {g: [c["id"] for c in out if c["grade"] == g and c["disposition"] != "question"] for g in GRADES}
    report |= {"question": [c["id"] for c in out if c["disposition"] == "question"],
               "leadCheck": [c["id"] for c in out if c["leadCheck"]]}
    graded = out
    notes.sort(key=lambda o: (o.get("file") or "", spans(o["line_range"])[0][0], o["id"]))
    out = graded + notes                             # AC-4 — 관찰도 후보로 남는다(Curate 커버리지가 처분을 요구한다)
    if notes:
        report["exclude"] = [o["id"] for o in notes]
    met = [[o["id"], c["id"]] for o in notes for c in graded if c["source"] == "gpt" and o.get("file") == c.get("file")
           and overlap(spans(o["line_range"]), spans(c.get("line_range")))]
    held = collections.Counter(c["holdReason"] for c in graded if c["evidenceVerified"] is False)
    result = {
        "schemaVersion": 1,
        "inputs": {"claude": len(claude), "gpt": len(gpt), "gptVerdicts": len(verdicts), "gptUnavailable": gpt_unavailable,
                   "evidenceChecked": texts is not None, **({"observations": len(notes)} if notes else {}),
                   **({"headTree": {"sha": tree.sha, **({"warnings": list(dict.fromkeys(ctx["warns"]))} if ctx["warns"] else {})}}
                      if tree is not None else {}),
                   **({"baseTree": True} if base is not None else {}), **({"evidenceDocs": len(docs)} if docs else {})},
        "candidates": out,
        "groups": gsum,
        "report": report,
        "summary": {"candidatesIn": len(cands) + len(notes), "candidatesOut": len(out), "groups": len(gsum),
                    "attribution": {a: sum(1 for g in gsum if g["attribution"] == a) for a in ("both", "claude_only", "gpt_only")},
                    "grade": {k: len(report[k]) for k in (*GRADES, "question")},
                    "contested": sum(1 for c in graded if c.get("crossVerdict") == "contested"),
                    "evidenceUnverified": sum(1 for c in graded if c["evidenceVerified"] is False),
                    "holdReasons": {k: held.get(k, 0) for k in HOLD_REASONS},   # 합 = evidenceUnverified(근거 hold 만 — 머리말 'hold 사유')
                    "pathWarnings": path_warn,
                    **({"observations": len(notes)} if notes else {}), **({"observationOverlap": met} if met else {})},
    }
    if axes is not None:
        result["axisCoverage"] = axes
    if premises is not None:
        result["unverifiedPremises"] = premises
    return result


def load(path: str):
    try:
        return json.loads(pathlib.Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise Unrun(f"JSON 을 읽을 수 없다 — {path}: {e}")


def lead_axis_missing(doc) -> bool:
    """기본 실행의 Lead 입력(lead-findings.json — 최상위 `issues` · Workflow 반환의 `mode` · `reviews` 없음)인데 axisCoverage 가 없다(F-908)."""
    return isinstance(doc, dict) and isinstance(doc.get("issues"), list) and not ({"mode", "reviews"} & set(doc)) \
        and axis_rows(doc, ("axisCoverage",)) is None


def run_merge(a) -> int:
    if not a.claude or not a.diff:
        raise Unrun("--claude 와 --diff 가 필요하다(근거 재실측 없이는 게시 등급을 매기지 않는다)")
    if not a.gpt and not (a.gpt_unavailable or "").strip():
        raise Unrun("GPT 독립 입력(--gpt)이 없는데 사유(--gpt-unavailable)도 없다 — 조용히 Claude 단독으로 병합하지 않는다")
    if a.gpt:
        gpt_sidecars(a.gpt, a.diff)
    gpt_doc = load(a.gpt) if a.gpt else None
    gpt, verdicts = gpt_candidates(gpt_doc) if a.gpt else ([], [])
    claude_doc = load(a.claude)
    axes = merge_axes(axis_rows(claude_doc, ("axisCoverage",)), axis_rows(gpt_doc, ("axis_coverage", "axisCoverage")))
    try:
        texts = hunk_text(pathlib.Path(a.diff).read_text(encoding="utf-8", errors="replace"))
    except OSError as e:
        raise Unrun(f"diff 를 읽을 수 없다 — {e}")
    tree = open_head_tree(a)
    base, docs = open_base_side(a)
    lead_scope(claude_doc, texts)
    result = merge(claude_candidates(claude_doc), gpt, verdicts, texts, None if a.gpt else a.gpt_unavailable.strip(), axes,
                   observations(claude_doc, texts), tree=tree, premises=premises(claude_doc), base=base, docs=docs)
    if isinstance(claude_doc.get("eyes"), list) and claude_doc["eyes"]:   # 끝까지 본 새 Claude 눈(fresh · arch) — 0건이 '찾지 못함' 인지 check_synthesized 가 가른다
        result["inputs"]["eyes"] = [str(e).split()[0] for e in claude_doc["eyes"] if str(e).strip()]   # 실행 번호(`fresh wf_…`)는 단계 마감이 읽는다
    elif claude_doc.get("mode") == "workflow" and (claude_doc.get("metrics") or {}).get("stagesCompleted") == 3:   # 깊은 실행 완주(렌즈 셋 · 교차 · 반론)
        result["inputs"]["eyes"] = ["fresh"]
    for w in (result["inputs"].get("headTree") or {}).get("warnings") or []:
        print(f"MERGE WARN — 근거 대조 트리를 읽다 멈췄다 · 그 인용은 hunk 만 본다: {w}", file=sys.stderr)
    if lead_axis_missing(claude_doc):
        print("AXIS WARN — 기본 실행의 Lead 입력에 axisCoverage[{axis, status, note}](craft 6축 + 구조 축 §3 A~E)가 없다 — "
              + ("축 판정이 GPT 행만으로 채워진다" if axis_rows(gpt_doc, ("axis_coverage", "axisCoverage")) else "축 판정 표가 없다")
              + " · lead-findings.json 에 축 행을 더해 다시 병합한다(F-908 · F-914)", file=sys.stderr)
    for c in result["candidates"]:
        if isinstance(c.get("file"), str) and c["file"].startswith("/"):   # resolve_file 이 벗기지 못한 절대 경로만 남는다(= pathWarnings)
            print(f"PATH WARN — {c['id']} `{c['file']}`: 저장소 루트 · diff 경로로 벗기지 못한 절대 경로 — 그룹 · 근거 대조에서 따로 논다", file=sys.stderr)
    text = json.dumps(result, ensure_ascii=False, indent=1) + "\n"
    pin = None
    if a.out:
        pathlib.Path(a.out).write_text(text, encoding="utf-8")
        pin = pin_prethread(pathlib.Path(a.out), result, a.diff)
    else:
        sys.stdout.write(text)
    s = result["summary"]
    print(f"MERGE OK — 후보 {s['candidatesIn']}→{s['candidatesOut']} · 그룹 {s['groups']} · {s['attribution']} · {s['grade']}"
          + (f" · 관찰 {s['observations']}(exclude)" if s.get("observations") else ""), file=sys.stderr)
    for c in result["candidates"]:
        if c.get("observation") and c.get("pathNote"):
            print(f"OBSERVATION WARN — {c['id']} `{c.get('file')}`: {c['pathNote']}", file=sys.stderr)
    at = {c["id"]: c for c in result["candidates"]}
    for o, g in s.get("observationOverlap") or []:
        print(f"OBSERVATION OVERLAP — {g} `{at[g]['file']}:{at[g]['line_range']}` 이 Lead 가 기각한 {o}({at[o]['line_range']}) 와 겹친다 · 그 기각 사유부터 다시 본다", file=sys.stderr)
    if pin:
        print(pin, file=sys.stderr)
    return OK


def open_head_tree(a):
    """Tree | None. 트리 인자가 하나도 없으면 None — hunk 만 본다(Lead 가 고른 길).
    - Important: 트리 인자를 줬는데 열지 못하면(조합 오류 · 커밋 없음 · 받지 않는 폴더) Unrun — 조용히 hunk 만 보면 다른 파일 출처의 인용을
      후보 hunk 가 대신 확인해, 트리를 연 판정보다 느슨해진다(fail-open)."""
    repo, sha, tree = (getattr(a, k, None) for k in ("repo", "sha", "tree"))
    if repo is None and sha is None and tree is None:
        return None
    rb = brief()
    try:
        return rb.open_tree(repo=repo, sha=sha, tree=tree)
    except rb.TreeUnavailable as e:
        raise Unrun(f"근거 대조 트리를 열지 못했다 — {e} · `--tree` 로 다시 부르거나 트리 인자를 빼서 hunk 만 대조한다")


def open_base_side(a):
    """(base Tree | None, {경로: 글} | None) — --base-tree(gather base/ 사본) · --evidence-dir(근거 문서 폴더의 *.md · 한 단계).
    - Important: 줬는데 못 열면 Unrun — 조용히 빼면 base 인용이 head 로 풀려 대조된다(F-778)."""
    base = docs = None
    if getattr(a, "base_tree", None):
        rb = brief()
        try:
            base = rb.open_partial_tree(a.base_tree)
        except rb.TreeUnavailable as e:
            raise Unrun(f"base 사본을 열지 못했다 — {e}")
    if getattr(a, "evidence_dir", None):
        d = pathlib.Path(a.evidence_dir)
        if not d.is_dir():
            raise Unrun(f"근거 문서 폴더(--evidence-dir)가 폴더가 아니다: {d}")
        try:
            docs = {str(p): p.read_text(encoding="utf-8", errors="replace") for p in sorted(d.glob("*.md")) if p.is_file()}
        except OSError as e:
            raise Unrun(f"근거 문서 폴더를 읽지 못했다 — {e}")
    return base, docs


def pin_prethread(out: pathlib.Path, result: dict, diff_path: str):
    """--out 이 merged.json 이면 옆 merged-prethread.json 에 첫 병합본을 고정한다(F-643). 반환: stderr 한 줄 · 해당 없으면 None.
    같은 diff 의 고정본은 덮지 않는다(write-once — 스레드를 읽은 뒤의 재병합이 사전 판을 지우지 않게) · 다른 diff 의 고정본(같은 작업 폴더의
    지난 실행)은 바꾼다 · 읽지 못하는 고정본은 두고 경고한다 — 바꾸면 지금(스레드를 읽었을지 모르는) 병합을 스레드 전 판으로 센다."""
    if out.name != MERGED_NAME:
        return None
    pin = out.with_name(PRETHREAD_NAME)
    try:
        sha = hashlib.sha256(pathlib.Path(diff_path).read_bytes()).hexdigest()
    except OSError as e:
        return f"PRETHREAD WARN — diff 를 다시 읽지 못해 고정하지 않았다({e})"
    verb = "고정"
    if pin.exists():
        try:
            old = json.loads(pin.read_text(encoding="utf-8"))["prethread"]["diffSha256"]
        except (OSError, ValueError, KeyError, TypeError) as e:
            return (f"PRETHREAD WARN — {pin.name} 를 읽지 못해 그대로 두었다({type(e).__name__}) · 렌더러는 스레드 대비 표를 '셀 수 없음' 으로 둔다 — "
                    "지우면 다음 병합이 스레드 전 판으로 고정된다(스레드를 이미 읽었다면 지우지 않는다)")
        if old == sha:
            return f"PRETHREAD 유지 — {pin.name} 는 같은 diff 의 첫 병합본이다(재병합은 덮지 않는다)"
        verb = "교체(다른 diff — 지난 실행의 고정본)"
    doc = dict(result, prethread={"diffSha256": sha, "pinnedAt": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")})
    tmp = pin.with_name(f".{pin.name}.tmp")
    try:
        tmp.write_text(json.dumps(doc, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        tmp.replace(pin)
    except OSError as e:
        return f"PRETHREAD WARN — {pin.name} 를 쓰지 못했다({e}) · 렌더러는 스레드 대비 표를 '셀 수 없음' 으로 둔다"
    return f"PRETHREAD {verb} → {pin}"


def check_fixture(d: pathlib.Path) -> int:
    doc = load(str(d / "stage1-input.json"))
    want = load(str(d / "merge-expect.json"))      # ⛔ 폴더가 자기 기대 수를 든다 — 세기만 하고 대조하지 않으면 0건 · 무병합도 통과한다
    if not isinstance(want, dict) or not all(isinstance(want.get(k), int) for k in ("candidates", "groups")):
        raise Unrun(f"{d / 'merge-expect.json'} 에 candidates · groups 정수가 없다")
    base = claude_candidates(doc)
    runs = []
    rng = random.Random(20260927)                    # 고정 시드 — 같은 입력이면 같은 섞기
    orders = [list(base), list(reversed(base)), rng.sample(base, len(base))]
    for order in orders:
        r = merge(order, [], [], None, "fixture — GPT 입력 없음")
        runs.append((r["summary"]["candidatesOut"], sorted(tuple(g["members"]) for g in r["groups"])))
    n_in = len(base)
    kept = n_in > 0 and n_in == want["candidates"] and all(out == n_in for out, _ in runs)
    stable = all(g == runs[0][1] for _, g in runs)
    grouped = len(runs[0][1]) == want["groups"]
    ok = kept and stable and grouped
    print(f"{'FIXTURE OK  ' if ok else 'FIXTURE FAIL'} {d.name} — 입력 {n_in}(기대 {want['candidates']}) · 출력 {[o for o, _ in runs]} · "
          f"그룹 {len(runs[0][1])}(기대 {want['groups']}) · 입력 순서 {len(orders)}가지에서 {'같은' if stable else '⛔다른'} 그룹")
    return OK if ok else REJECT


# ── self-test ──────────────────────────────────────────────────────
DIFF = ("diff --git a/src/a.swift b/src/a.swift\n--- a/src/a.swift\n+++ b/src/a.swift\n@@ -10,2 +10,4 @@\n"
        " let service = APIClient.shared\n-let x = 1\n+let  x =   2\n++++ literal plus line\n+func load() { service.fetch() }\n"
        "diff --git a/src/b.swift b/src/b.swift\n--- a/src/b.swift\n+++ b/src/b.swift\n@@ -1 +1 @@\n-old\n+new\n")
QDIFF = ("diff --git a/.claude-plugin/plugin.json b/.claude-plugin/plugin.json\n--- a/.claude-plugin/plugin.json\n"
         "+++ b/.claude-plugin/plugin.json\n@@ -1 +1 @@\n-\"1\"\n+\"version\": \"4.42.0\"\n"
         "diff --git a/src/my file.swift b/src/my file.swift\n--- a/src/my file.swift\t\n+++ b/src/my file.swift\t\n"
         "@@ -1 +1 @@\n-old\n+let spaced = 1\n"
         "diff --git \"a/src/\\355\\225\\234.swift\" \"b/src/\\355\\225\\234.swift\"\n--- \"a/src/\\355\\225\\234.swift\"\n"
         "+++ \"b/src/\\355\\225\\234.swift\"\n@@ -1 +1 @@\n-old\n+let hangul = 1\n")   # git 실측 형태 — 공백 경로는 끝에 탭 · 비ASCII 는 따옴표 8진


def issue(i, file="src/a.swift", lr="10-12", axis="structure", sev="major", origin="regression", conf=90, ev="`APIClient.shared`", **kw):
    d = {"id": i, "file": file, "line_range": lr, "discoveryAxis": axis, "severity": sev, "origin": origin,
         "confidence": conf, "evidence": ev, "description": f"d{i}"}
    d.update(kw)
    return d


def self_test() -> int:
    results, not_run = [], []

    def case(name, ok, got=""):
        if ok is None:   # 환경이 없어 돌리지 못한 셀 — 통과로 세지 않는다(F-780 m8)
            not_run.append(name)
            print(f"NOT-RUN  {name} — {got}")
            return
        results.append(ok)
        print(f"{'PASS' if ok else 'FAIL'}  {name}{'' if ok else f' — {got}'}")

    def raises(fn, exc):
        try:
            fn()
        except exc:
            return True
        return False

    texts = hunk_text(DIFF)
    M = lambda claude, gpt=(), verdicts=(), t=texts: merge([candidate(c, "claude", "l") for c in claude],  # noqa: E731
                                                          [candidate(g, "gpt", "gpt") for g in gpt], list(verdicts), t, None)

    def t_group():
        r = M([issue("A1"), issue("A2", axis="runtime_safety")])
        case("axis-separate — 같은 줄이라도 축이 다르면 별건", r["summary"]["groups"] == 2, r["groups"])
        r = M([issue("A1"), issue("Q1", lr="11")])
        case("same-key-group — 같은 파일·겹침·같은 축은 한 그룹, 둘 다 남는다", r["summary"]["groups"] == 1 and r["summary"]["candidatesOut"] == 2, r["groups"])
        r = M([issue(f"X{i}", lr=str(10 + i % 3)) for i in range(7)])
        case("preserve-count — 입력 후보 수 = 출력 후보 수(AC-4)", r["summary"]["candidatesIn"] == r["summary"]["candidatesOut"] == 7, r["summary"])
        base = [issue(f"S{i}", lr=f"{10 + i}-{11 + i}", axis=("structure", "correctness")[i % 2]) for i in range(6)]
        g_a = sorted(tuple(g["members"]) for g in M(base)["groups"])
        g_b = sorted(tuple(g["members"]) for g in M(list(reversed(base)))["groups"])
        case("order — 입력 순서가 바뀌어도 같은 그룹", g_a == g_b, f"{g_a} ≠ {g_b}")

    def t_evidence():
        r = M([issue("E1", ev="`let x = 2`"), issue("E2", axis="correctness", ev="`service.missing()`")])
        e1, e2 = (next(c for c in r["candidates"] if c["id"] == f"claude:{k}") for k in ("E1", "E2"))
        case("evidence — 공백이 달라도 인용이 있으면 verified · post", e1["evidenceVerified"] is True and e1["grade"] == "post", e1)
        case("evidence — 인용이 없으면 false · hold 이고 지우지 않는다", e2["evidenceVerified"] is False and e2["grade"] == "hold" and r["summary"]["candidatesOut"] == 2, e2)
        r = M([issue("R1", ev="`let x = 2`\n`symbol tools: used 3 calls`"),
               issue("R2", axis="correctness", ev="[symbol tools: unavailable - not on the target tree]\n  symbol tools: not used - no code symbols")])
        r1, r2 = (next(c for c in r["candidates"] if c["id"] == f"claude:{k}") for k in ("R1", "R2"))
        case("evidence-report-line — 인용 + 심볼 도구 보고 줄이면 보고 줄은 인용이 아니다(verified · post)",
             r1["evidenceVerified"] is True and r1["grade"] == "post", r1)
        case("evidence-report-line-only — 보고 줄뿐이면 인용 없는 근거와 같다(false · hold)",
             r2["evidenceVerified"] is False and r2["grade"] == "hold" and r2["evidenceNote"] == "3자 이상의 인용이 없다", r2)
        cdiff = hunk_text("diff --git a/src/c.py b/src/c.py\n--- a/src/c.py\n+++ b/src/c.py\n@@ -1 +1 @@\n-old\n"
                          "+log.info(\"symbol tools: used 2 calls\")\n")
        c = M([issue("R3", file="src/c.py", lr="1", ev="`log.info(\"symbol tools: used 2 calls\")`")], t=cdiff)["candidates"][0]
        case("evidence-report-words-in-code — 코드 줄 가운데의 낱말 symbol tools: 는 인용으로 남는다(verified)",
             c["evidenceVerified"] is True, c)
        r = M([issue("H1", ev="`+++ literal plus line`")])
        case("hunk-state — hunk 안의 `+++` 행은 헤더가 아니라 내용이다", r["candidates"][0]["evidenceVerified"] is True, r["candidates"][0])
        c = M([issue("F1", file=None)])["candidates"][0]
        case("no-file — file 없는 후보는 전 파일을 뒤지지 않는다(false · hold · 사유) — 다른 파일의 같은 문자열을 확인으로 오인하지 않는다",
             c["evidenceVerified"] is False and c["grade"] == "hold" and "file 없음" in (c["evidenceNote"] or ""), c)

    def t_paths():
        q = hunk_text(QDIFF)
        case("diff-paths — git 따옴표 8진 · 탭 꼬리 경로를 레포 경로로 푼다(diff_anchors 와 같은 의미)",
             sorted(q) == [".claude-plugin/plugin.json", "src/my file.swift", "src/한.swift"], sorted(q))
        r = M([issue("B1", file="a.swift")], gpt=[issue("G1", file="src/a.swift")])
        b1 = next(c for c in r["candidates"] if c["id"] == "claude:B1")
        case("basename — 후보 경로를 diff 경로로 풀어 같은 자리 GPT 발견과 한 그룹(both) · 근거 확인 · 받은 경로 보존",
             r["summary"]["attribution"] == {"both": 1, "claude_only": 0, "gpt_only": 0} and b1["file"] == "src/a.swift"
             and b1.get("fileAsGiven") == "a.swift" and b1["evidenceVerified"] is True, r["groups"])
        c = merge([candidate(issue("D1", file="./.claude-plugin/plugin.json", lr="1", ev='`"version": "4.42.0"`'), "claude", "l")],
                  [], [], q, None)["candidates"][0]
        case("dot-dir — 선두 ./ 만 벗기고 폴더 이름의 점은 남긴다(diff_anchors.resolve_path)",
             c["file"] == ".claude-plugin/plugin.json" and c["evidenceVerified"] is True, c)

    def t_verdicts():
        r = M([issue("A1")], verdicts=[{"target": "A1", "verdict": "reverse", "oracle": "load() 가 main 에서 불리는지 로그로 본다"}])
        c = r["candidates"][0]
        case("gpt-reverse — question 으로 바꾸고 oracle 을 적는다(삭제 아님)", c["disposition"] == "question" and "oracle" in c and r["summary"]["candidatesOut"] == 1, c)
        case("reverse-grade — question 은 게시 등급 hold · 보고서는 question 에만(post · hold · suggestion 목록에 없다)",
             c["grade"] == "hold" and r["report"]["question"] == ["claude:A1"] and all("claude:A1" not in r["report"][g] for g in GRADES)
             and r["summary"]["grade"]["question"] == 1, (c["grade"], r["report"]))
        r2 = M([issue("A1")], verdicts=[{"target": "A1", "verdict": "abstain", "note": "호출 순서를 재야 갈린다"}])
        c2 = r2["candidates"][0]
        case("f153-gpt-abstain-question — 판정 보류는 유지로 올리지 않고 question 으로(게시 등급 hold · foundBy 에 gpt-verdict 없음)",
             c2["disposition"] == "question" and c2["grade"] == "hold" and "gpt-verdict" not in c2["foundBy"]
             and r2["report"]["question"] == ["claude:A1"] and "보류" in c2.get("gptNote", ""), c2)
        cv = [{"by": "arch", "verdict": "agree"}, {"by": "quality", "verdict": "false_positive"}]
        r = M([issue("C1", sev="minor", crossVerdict="contested", crossVerdicts=cv)])
        c = r["candidates"][0]
        case("contested — 원본 severity · crossVerdicts 보존 · Lead 확인", c["severity"] == "minor" and c["crossVerdicts"] == cv and c["leadCheck"] and c["disposition"] is None, c)
        case("verdict-contract — 대상이 없는 verdict · §6 밖 종류 · 객체가 아닌 verdict 는 거부(조용히 버리지 않는다)",
             raises(lambda: M([issue("A1")], verdicts=[{"target": "ZZ", "verdict": "agree"}]), Reject)
             and raises(lambda: M([issue("A1")], verdicts=[{"target": "A1", "verdict": "approve"}]), Reject)
             and raises(lambda: M([issue("A1")], verdicts=["agree"]), Reject))

    def t_attribution():
        r = M([issue("A1"), issue("A2", file="src/b.swift", lr="1", ev="`new`")],
              gpt=[issue("G1", file="/tmp/fz-gpt-iso/head/src/a.swift", lr="12"), issue("G2", file="head/src/c.swift", lr="5")])
        case("attribution — both · claude_only · gpt_only", r["summary"]["attribution"] == {"both": 1, "claude_only": 1, "gpt_only": 1}, r["summary"]["attribution"])
        g1 = next(c for c in r["candidates"] if c["id"] == "gpt:G1")
        case("gpt-path — 격리 dir 의 head/ 접두를 벗겨 레포 경로로 맞춘다", g1["file"] == "src/a.swift" and g1["attribution"] == "both", g1["file"])

    def t_grades():
        r = M([issue("L1", conf=70), issue("L2", axis="naming", conf=60, craftAxis="naming"), issue("L3", conf=95),
               issue("L4", axis="placement", conf=60, craftAxis="placement", ruleRef="R3")])
        grades = {c["id"]: c["grade"] for c in r["candidates"]}
        case("confidence-grading — 확신도 낮은 결함 hold · 낮은 craft 는 규칙 인용이 있어도 suggestion 채널 · 높은 결함 post(삭제 없음)",
             grades == {"claude:L1": "hold", "claude:L2": "suggestion", "claude:L3": "post", "claude:L4": "suggestion"}, grades)
        r = M([issue("K1", craftAxis="naming", ruleRef="R3"), issue("K2")])
        case("craft-channel — craft 는 같은 자리·축의 결함과 섞지 않는다 · ruleRef 있으면 post",
             r["summary"]["groups"] == 2 and next(c for c in r["candidates"] if c["id"] == "claude:K1")["grade"] == "post", r["groups"])
        r = M([issue("P1", origin="pre-existing")])
        c = r["candidates"][0]
        case("pre-existing — severity 를 suggestion 으로 cap(§7) · 원본 severity 는 남는다", c["effectiveSeverity"] == "suggestion" and c["severity"] == "major" and c["grade"] == "suggestion", c)
        r = M([issue("Z1", disposition="exclude")])
        case("no-exclude — 입력이 무엇이든 exclude 를 매기지 않는다", all(c["disposition"] != "exclude" for c in r["candidates"]), r["candidates"])

    def t_limits():
        # F-178 — 원 발견자의 한정 문구가 통합을 지나도 severity 를 묶는다
        r = M([issue("H1", limits=[{"kind": "final-state-ok", "note": "사용자가 보는 최종 화면은 같다"}]), issue("H2"),
               issue("H3", sev="critical", limits=[{"kind": "premise-island", "note": "SDK 동작 가정"},
                                                                     {"kind": "weak-evidence", "note": "한 줄 인용뿐"}])])
        got = {c["id"]: (c["severity"], c["effectiveSeverity"], c["grade"], c.get("severityCap")) for c in r["candidates"]}
        case("f178-limits-cap-severity — limits 가 있으면 effectiveSeverity suggestion · 원본 severity 와 cap 사유가 남는다 · 없는 후보는 그대로",
             got == {"claude:H1": ("major", "suggestion", "suggestion", "limits:final-state-ok"), "claude:H2": ("major", "major", "post", None),
                     "claude:H3": ("critical", "suggestion", "suggestion", "limits:premise-island,weak-evidence")}, got)
        bad = [[{"kind": "looks-fine", "note": "x"}], [{"note": "kind 없음"}], {"kind": "final-state-ok"}, ["final-state-ok"]]
        case("f178-limits-bad-kind-rejected — 모르는 kind · kind 누락 · 배열 아님은 거부(cap 이 조용히 빠지지 않는다)",
             all(raises(lambda b=b: candidate(issue("B1", limits=b), "claude", "l"), Reject) for b in bad), bad)

    def t_inputs():
        case("input-contract — severity 네 값 밖 · confidence 비숫자 · 0-100 밖 · id 없음은 거부 · confidence 생략은 받는다",
             raises(lambda: candidate(issue("V1", sev="high"), "claude", "l"), Reject)
             and raises(lambda: candidate(issue("V2", conf="85"), "claude", "l"), Reject)
             and raises(lambda: candidate(issue("V3", conf=850), "claude", "l"), Reject)
             and raises(lambda: candidate(issue(None), "claude", "l"), Reject)
             and not raises(lambda: candidate(issue("V4", conf=None), "claude", "l"), Reject))
        try:
            got = sorted(c["id"] for c in claude_candidates(
                {"reviews": [{"agent": "arch", "findings": [issue("Q1")]}, {"agent": "quality", "issues": [issue("Q1", lr="40")]}]}))
        except (Reject, Unrun) as e:
            got = repr(e)
        case("reviews — findings 키 리뷰도 읽는다 · 렌즈 간 같은 id 는 렌즈를 붙여 가른다", got == ["claude:arch:Q1", "claude:quality:Q1"], got)
        case("reviews-contract — issues · findings 가 없는 리뷰는 exit 2 · 같은 렌즈 안 id 중복은 거부",
             raises(lambda: claude_candidates({"reviews": [{"agent": "arch", "verdict": "pass"}]}), Unrun)
             and raises(lambda: claude_candidates({"reviews": [{"agent": "arch", "issues": [issue("Q1"), issue("Q1")]}]}), Reject))
        g, _ = gpt_candidates({"issues": [issue("X1")], "craft": [issue("X1", axis="naming", craftAxis="naming"), issue("K9", craftAxis="placement")]})
        case("gpt-craft — craft 배열도 읽는다 · 결함과 id 가 겹칠 때만 렌즈로 가른다 · craft 는 craft 채널",
             sorted(c["id"] for c in g) == ["gpt:K9", "gpt:craft:X1", "gpt:gpt:X1"] and [axis_key(c)[0] for c in g if c["id"] == "gpt:K9"] == ["craft"],
             sorted(c["id"] for c in g))
        case("gpt-craft-axis — craftAxis 가 없는 craft 항목은 거부 · craft 가 배열이 아니면 exit 2",
             raises(lambda: gpt_candidates({"issues": [], "craft": [issue("K1")]}), Reject)
             and raises(lambda: gpt_candidates({"issues": [], "craft": {"x": 1}}), Unrun))
        case("gpt-shape — findings · issues 배열이 없는 GPT 입력은 exit 2(GPT 0건으로 병합하지 않는다)",
             raises(lambda: gpt_candidates({"result": {"findings": [issue("G1")]}}), Unrun) and raises(lambda: gpt_candidates([issue("G1")]), Unrun))
        # 근거 재실측은 evidence 를 읽는다 — GPT 스키마가 그 필드를 받지 않으면 GPT 항목은 늘 hold 다(리뷰 G1: craft 에 evidence 가 없었다)
        sch = json.loads((pathlib.Path(__file__).resolve().parent.parent / "schemas" / "gpt_independent_review_schema.json").read_text(encoding="utf-8"))
        need = {k: "evidence" in sch["properties"][k]["items"]["required"] for k in ("issues", "craft")}
        case("schema-contract — GPT 독립 리뷰 스키마의 issues · craft 둘 다 evidence 를 필수로 받는다", all(need.values()), need)

    def t_fixture():
        with tempfile.TemporaryDirectory(prefix="fz-review-merge-fx-") as tmp:
            def fx(name, issues, expect):
                d = pathlib.Path(tmp) / name
                d.mkdir()
                (d / "stage1-input.json").write_text(json.dumps({"issues": issues}), encoding="utf-8")
                if expect is not None:
                    (d / "merge-expect.json").write_text(json.dumps(expect), encoding="utf-8")
                with contextlib.redirect_stdout(io.StringIO()):
                    try:
                        return check_fixture(d)
                    except Unrun:
                        return UNRUN
            pair = [issue("F1"), issue("F2", lr="11")]
            case("fixture — 0건 입력 · 기대와 다른 그룹 수는 거부 · 기대 파일이 없으면 exit 2",
                 fx("empty", [], {"candidates": 0, "groups": 0}) == REJECT and fx("mismatch", pair, {"candidates": 2, "groups": 2}) == REJECT
                 and fx("noexpect", pair, None) == UNRUN)
            case("⛔ 양성 대조 — 후보 수 · 그룹 수가 기대와 같으면 FIXTURE OK", fx("ok", pair, {"candidates": 2, "groups": 1}) == OK)

    def t_cli():
        me = pathlib.Path(__file__).resolve()
        with tempfile.TemporaryDirectory(prefix="fz-review-merge-") as tmp:
            t = pathlib.Path(tmp)
            (t / "claude.json").write_text(json.dumps({"issues": [issue("A1")]}), encoding="utf-8")
            (t / "diff.patch").write_text(DIFF, encoding="utf-8")
            (t / "gpt-bad.json").write_text(json.dumps({"contaminated": True, "findings": [issue("G1")]}), encoding="utf-8")
            (t / "gpt-shape.json").write_text(json.dumps({"result": {"findings": [issue("G1")]}}), encoding="utf-8")
            base_args = [sys.executable, str(me), "--claude", str(t / "claude.json"), "--diff", str(t / "diff.patch")]
            rc = subprocess.run(base_args, capture_output=True, text=True).returncode
            case("gpt-missing — GPT 입력도 사유도 없으면 exit 2", rc == UNRUN, f"exit {rc}")
            rc = subprocess.run(base_args + ["--gpt-unavailable", "quota 소진"], capture_output=True, text=True).returncode
            case("gpt-unavailable — 사유가 있으면 Claude 단독으로 병합한다", rc == OK, f"exit {rc}")
            rc = subprocess.run(base_args + ["--gpt", str(t / "gpt-bad.json")], capture_output=True, text=True).returncode
            case("gpt-contaminated — 오염 표시가 붙은 GPT 입력은 거부(exit 1)", rc == REJECT, f"exit {rc}")
            rc = subprocess.run(base_args + ["--gpt", str(t / "gpt-shape.json")], capture_output=True, text=True).returncode
            case("gpt-shape-cli — 알아보지 못하는 GPT 입력은 exit 2", rc == UNRUN, f"exit {rc}")
            # Tier 1(Workflow 없음) — Lead 가 쓰는 발견 모양(modules/fz-gpt-subcommands-aux.md § review — Lead 순서 4)을 그대로 받는다
            (t / "lead-findings.json").write_text(json.dumps({"issues": [{"id": "L1", "severity": "minor", "file": "src/a.swift", "line_range": "10-12",
                                                                        "discoveryAxis": "correctness", "title": "t", "evidence": "`let x = 2`"}]}), encoding="utf-8")
            p = subprocess.run([sys.executable, str(me), "--claude", str(t / "lead-findings.json"), "--diff", str(t / "diff.patch"),
                                "--gpt-unavailable", "tier1 시험", "--out", str(t / "tier1.json")], capture_output=True, text=True)
            got = json.loads((t / "tier1.json").read_text(encoding="utf-8"))["candidates"] if p.returncode == OK else p.stderr[-200:]
            case("tier1-shape — 문서가 정한 Lead 발견 모양을 병합한다(근거 재실측 verified)",
                 p.returncode == OK and len(got) == 1 and got[0]["evidenceVerified"] is True, got)
            (t / "lead-zero.json").write_text(json.dumps({"issues": [], "eyes": ["fresh wf_" + "0" * 8 + "-" + "0" * 3]}), encoding="utf-8")   # 워크플로로 띄운 눈은 실행 번호가 붙는다
            p = subprocess.run([sys.executable, str(me), "--claude", str(t / "lead-zero.json"), "--diff", str(t / "diff.patch"),
                                "--gpt-unavailable", "GPT 끔", "--out", str(t / "zero.json")], capture_output=True, text=True)
            q = subprocess.run([sys.executable, str(me.with_name("check_synthesized.py")), str(t / "zero.json")], capture_output=True, text=True)
            case("fresh-eye-zero-closes — 새 Claude 눈이 끝난 0건은 병합본만으로 완결이다", (p.returncode, q.returncode) == (OK, OK), (p.stderr[-200:], q.stderr[-200:]))
            got = []
            for k in (3, 2):   # 깊은 실행 반환 — 세 단계를 완주했으면 완결 · 하나라도 빠졌으면 0건은 완결이 아니다
                (t / "wf-zero.json").write_text(json.dumps({"mode": "workflow", "issues": [], "reviews": [{"agent": f"a{i}", "issues": []} for i in range(3)], "metrics": {"stagesCompleted": k}}), encoding="utf-8")
                p = subprocess.run([sys.executable, str(me), "--claude", str(t / "wf-zero.json"), "--diff", str(t / "diff.patch"),
                                    "--gpt-unavailable", "GPT 끔", "--out", str(t / "zero.json")], capture_output=True, text=True)
                got += [p.returncode, subprocess.run([sys.executable, str(me.with_name("check_synthesized.py")), str(t / "zero.json")], capture_output=True, text=True).returncode]
            case("workflow-zero-closes — 완주한 깊은 실행의 0건은 완결 · 단계가 빠졌으면 판정 불가", got == [OK, OK, OK, UNRUN], got)
            # 런처 옆 파일 — 본문은 멀쩡해도 옆 파일이 실패를 말하면 병합하지 않는다
            good = hashlib.sha256((t / "diff.patch").read_bytes()).hexdigest()
            def arm(name, audit=None, contaminated=False):
                (t / f"{name}.json").write_text(json.dumps({"issues": [issue("G1")], "craft": []}), encoding="utf-8")
                if audit is not None:
                    (t / f"{name}.audit.json").write_text(json.dumps(audit), encoding="utf-8")
                if contaminated:
                    (t / f"{name}.contaminated").write_text("{}", encoding="utf-8")
                return subprocess.run(base_args + ["--gpt", str(t / f"{name}.json")], capture_output=True, text=True).returncode
            ok_audit = {"exit": 0, "isolationApplied": True, "inputs": {"diff.patch": good}}
            case("sidecar-ok — 감사 통과 · diff 해시 일치면 병합한다", arm("arm-ok", ok_audit) == OK)
            case("sidecar-plain — 감사가 없는 GPT 입력(런처 밖)은 기존대로 받는다", arm("arm-plain") == OK)
            case("sidecar-contaminated — .contaminated 옆 파일이 있으면 거부(exit 1)", arm("arm-bad", ok_audit, contaminated=True) == REJECT)
            case("sidecar-failed — 감사 exit≠0(시간 초과 · 6축 후검사 등)이면 거부",
                 arm("arm-timeout", dict(ok_audit, exit=16, note="시간 초과")) == REJECT)
            case("sidecar-isolation — 격리 미적용이면 거부", arm("arm-iso", dict(ok_audit, isolationApplied=False)) == REJECT)
            case("sidecar-running — 런처가 감사를 끝내지 못한 run(exit null · 'running' 선기록)은 거부",
                 arm("arm-running", {"exit": None, "note": "running"}) == REJECT)
            case("sidecar-stale — GPT 가 본 diff 해시가 병합 diff 와 다르면 거부",
                 arm("arm-stale", dict(ok_audit, inputs={"diff.patch": "0" * 64})) == REJECT)
            case("sidecar-nohash — 감사에 diff 해시가 없으면 exit 2", arm("arm-nohash", {"exit": 0, "isolationApplied": True}) == UNRUN)

    def t_axes():
        # F-514 — GPT 의 gap(판정 못 함)이 병합에서 사라지면 Claude 의 none 만 남아 '위반 없음'으로 읽힌다
        six = lambda tag, **over: [{"axis": a, "status": over.get(a, "none"), "note": f"{tag}-{a}"} for a in CRAFT_AXES]  # noqa: E731
        C = lambda **over: axis_rows({"issues": [], "axisCoverage": six("c", **over)}, ("axisCoverage",))  # noqa: E731
        G = lambda **over: axis_rows({"findings": [], "axis_coverage": six("g", **over)}, ("axis_coverage", "axisCoverage"))  # noqa: E731
        at = lambda rows, a: next(r for r in rows if r["axis"] == a)  # noqa: E731
        m = merge_axes(C(), G(architecture="gap"))
        case("axis-gap-over-none GPT gap 은 Claude none 에 묻히지 않는다", at(m, "architecture")["status"] == "gap", at(m, "architecture"))
        arch = at(m, "architecture")
        case("axis-gap-reasons-kept 두 쪽 원래 값 · 사유가 남는다",
             arch["claude"] == [{"status": "none", "note": "c-architecture"}] and arch["gpt"] == [{"status": "gap", "note": "g-architecture"}], arch)
        m = merge_axes(C(idiom="finding"), G(idiom="gap"))
        case("axis-found-over-gap 발견은 gap 보다 높다", at(m, "idiom")["status"] == "finding", at(m, "idiom"))
        case("axis-none-both-none 둘 다 none 이면 none", at(m, "naming")["status"] == "none" and len(m) == len(CRAFT_AXES), m)
        m = merge_axes(C(), G(ui_structure="partial"))
        ui = at(m, "ui_structure")
        case("axis-unknown-value-kept 모르는 값은 원문 그대로 · 병합은 gap(none 으로 낮추지 않는다)",
             ui["status"] == "gap" and ui["gpt"][0]["status"] == "partial", ui)
        lens = axis_rows({"reviews": [{"agent": "arch", "issues": [], "axisCoverage": six("c", naming="finding")}]}, ("axisCoverage",))
        m = merge_axes(lens, G(naming="found"))
        nm = at(m, "naming")
        case("axis-finding-equals-found finding ≡ found — 한 축 한 행 · 렌즈 · 원래 값 보존",
             nm["status"] == "finding" and [r["status"] for r in nm["claude"] + nm["gpt"]] == ["finding", "found"]
             and nm["claude"][0].get("lens") == "arch" and [r["axis"] for r in m].count("naming") == 1
             and at(merge_axes(C(), G(naming="found")), "naming")["status"] == "finding", nm)
        alone = at(merge_axes(C(design_alternative="not_applicable"), None), "design_alternative")
        masked = at(merge_axes(C(design_alternative="not_applicable"), G(design_alternative="gap")), "design_alternative")
        case("axis-not-applicable-kept 한쪽만이면 not_applicable 그대로 · gap 을 가리지는 않는다",
             alone["status"] == "not_applicable" and alone["gpt"] == [] and masked["status"] == "gap", f"{alone} · {masked}")
        plain = M([issue("A1")])
        case("axis-missing-input-unchanged 축 정보가 없으면 키가 없다(옛 출력 그대로)",
             "axisCoverage" not in plain and merge_axes(None, None) is None and axis_rows({"issues": []}, ("axisCoverage",)) is None, list(plain))
        me = pathlib.Path(__file__).resolve()
        with tempfile.TemporaryDirectory(prefix="fz-review-merge-axes-") as tmp:
            t = pathlib.Path(tmp)
            (t / "diff.patch").write_text(DIFF, encoding="utf-8")
            (t / "c.json").write_text(json.dumps({"issues": [issue("A1")], "axisCoverage": six("c")}), encoding="utf-8")
            (t / "g.json").write_text(json.dumps({"findings": [], "axis_coverage": six("g", architecture="gap")}), encoding="utf-8")
            (t / "bad.json").write_text(json.dumps({"issues": [], "axisCoverage": {"architecture": "none"}}), encoding="utf-8")
            argv = [sys.executable, str(me), "--diff", str(t / "diff.patch")]
            p = subprocess.run(argv + ["--claude", str(t / "c.json"), "--gpt", str(t / "g.json"), "--out", str(t / "o.json")], capture_output=True, text=True)
            got = json.loads((t / "o.json").read_text(encoding="utf-8")).get("axisCoverage") if p.returncode == OK else p.stderr[-160:]
            case("axis-cli-wired CLI 병합 결과에 GPT axis_coverage 의 gap 이 실린다",
                 isinstance(got, list) and at(got, "architecture")["status"] == "gap", got)
            p = subprocess.run(argv + ["--claude", str(t / "bad.json"), "--gpt-unavailable", "시험"], capture_output=True, text=True)
            case("axis-bad-shape-exit2 axisCoverage 가 배열이 아니면 exit 2", p.returncode == UNRUN and "Traceback" not in p.stderr, p.stderr[-160:])

    # F-643 — Lead 가 후보로 올리기 전에 기각한 관찰 · 스레드를 읽기 전 첫 병합본
    obs_in = [{"id": "O1", "file": "a.swift", "line_range": "33", "what": "w-o1", "reason": "도달 경로 없음"},
              {"id": "O2", "file": "src/b.swift", "line_range": 1, "what": "w-o2", "reason": "기존 관례와 같다"}]

    def t_observations():
        claude = [candidate(issue("A1"), "claude", "l")]
        gpt = [candidate(issue("G1", file="src/b.swift", lr="1", ev="`new`"), "gpt", "gpt")]   # O2 와 같은 자리 — 관찰이 그룹에 들면 귀속이 both 로 바뀐다
        plain = merge(claude, gpt, [], texts, None)
        r = merge(claude, gpt, [], texts, None, obs=observations({"issues": [], "observations": obs_in}))
        o1 = next((c for c in r["candidates"] if c["id"] == "claude:O1"), {})
        case("f643-observation-exclude-candidate — 관찰은 disposition exclude + 사유 후보(경로는 diff 경로로) · report.exclude 에만 · 등급 · 그룹 · 귀속 밖",
             o1.get("disposition") == "exclude" and o1.get("disposition_reason") == "도달 경로 없음" and o1.get("observation") is True
             and o1.get("file") == "src/a.swift" and "grade" not in o1 and r["report"].get("exclude") == ["claude:O1", "claude:O2"]
             and all(o1.get("id") not in r["report"][g] for g in (*GRADES, "question")) and r["groups"] == plain["groups"]
             and r["summary"]["attribution"] == plain["summary"]["attribution"] == {"both": 0, "claude_only": 1, "gpt_only": 1}
             and r["summary"]["candidatesIn"] == r["summary"]["candidatesOut"] == len(r["candidates"]) == 4
             and r["summary"].get("observations") == r["inputs"].get("observations") == 2, (o1, r["report"], r["summary"]))
        same = [merge(claude, gpt, [], texts, None, obs=observations(d)) for d in ({"issues": []}, {"issues": [], "observations": []})]
        case("f643-no-observation-unchanged — 관찰 키가 없거나 빈 배열이면 출력이 예전 그대로(report.exclude · observations 키 없음)",
             same[0] == same[1] == plain and "exclude" not in plain["report"] and "observations" not in plain["summary"]
             and "observations" not in plain["inputs"], (list(plain["report"]), list(plain["summary"])))
        bad = [[dict(obs_in[0], reason=" ")], [{k: v for k, v in obs_in[0].items() if k != "file"}], [dict(obs_in[0], line_range="끝 부분")], ["O1"]]
        case("f643-observation-contract — 빈 칸 · 줄 번호 없음 · 객체 아님은 거부 · 배열이 아니면 exit 2 · issues id 와 겹침 · 관찰을 겨눈 verdict 는 거부",
             all(raises(lambda b=b: observations({"observations": b}), Reject) for b in bad)
             and raises(lambda: observations({"observations": {"O1": obs_in[0]}}), Unrun)
             and raises(lambda: merge([candidate(issue("O1"), "claude", "l")], [], [], texts, None, obs=observations({"observations": obs_in[:1]})), Reject)
             and raises(lambda: merge(claude, [], [{"target": "O1", "verdict": "agree"}], texts, None, obs=observations({"observations": obs_in[:1]})), Reject))
        um = [dict(obs_in[0], reason=x) for x in ("재지 못했다 — 시뮬 없음", "측정 안 함", "unmeasured on device")]
        case("f1003-merge-unmeasured-reject — observations reason 의 미측정 표지('재지 못' · '측정 안 함' · 'unmeasured')는 거부 · 잰 기각 사유는 그대로",
             all(raises(lambda o=o: observations({"observations": [o]}), Reject) for o in um)
             and len(observations({"observations": obs_in})) == len(obs_in))
        one = lambda o, **kw: observations({"observations": [dict(obs_in[0], **o, **kw)]}, texts)   # noqa: E731
        ok = lambda o, **kw: not raises(lambda: one(o, **kw), Reject)   # noqa: E731
        same_set = {"reason": "보드는 card · list 밴드만 만든다 → 필터 범위 = 옛 범위"}
        got = [ok(same_set), ok(same_set, scope={"count": "종류만 봤다"}), ok({"reason": "값이 갈리는 경우는 nil 일 때뿐이다"}),
               ok(same_set, scope={"count": "밴드 2 : 1 — splitGroups 가 bands 를 그대로 돌려준다"}),
               ok({"reason": "부르는 곳뿐 아니라 정의 3곳뿐이다(전수 grep)"}), ok({"reason": "표시 분기 셋뿐이고 모두 같은 비율을 쓴다"}), ok({"reason": "도달 경로 없음"}),
               ok({"reason": "값이 갈리는 경우는 nil 일 때뿐이다. 호출은 2건이다"}), ok({"reason": "두 분기의 범위가 같지 않다"}), ok({"reason": "이 경우뿐 아니라 다른 화면도 그렇다"})]
        case("f1084-set-claim-needs-count — '범위가 같다' · '~때뿐이다' 로 기각하면 원소를 센 scope.count 가 있어야 한다(숫자 없는 칸은 아니다) · "
             "같은 문장에서 이미 센 말 · 부정문 · 다른 사유는 묻지 않는다", got == [False, False, False, True, True, True, True, False, True, True], got)
        eq = {"reason": "안쪽 링크와 바깥 링크가 갈릴 수 있는 곳은 앞 분기의 가로챔이다"}
        lead = lambda **kw: not raises(lambda: lead_scope({"issues": [dict(issue("L9"), description="두 경로가 결국 같은 화면으로 간다", **kw)]}, texts), Reject)   # noqa: E731
        plain = [raises(lambda x=x: lead_scope({"issues": [dict(issue("L9"), description=x)]}, texts), Reject)
                 for x in ("같은 화면에 배너가 두 번 뜬다", "View 의 동등성 비교가 없어 매번 다시 그린다", "두 경로가 서로 같지 않은 값을 쓴다", "두 경로가 같은 캐시를 동시에 쓴다",
                           "두 경로가 동일한 상태를 덮어쓴다", "두 경로가 동일하지 않은 값을 쓴다")]
        case("f1130-plain-finding-not-equivalence — 결함을 설명하는 '같은 화면' · 동등성 비교 · 부정문은 두 경로가 같다는 주장이 아니다", plain == [False] * 6, plain)
        said = [bool(PATHS_SAME_RE.search(x)) for x in ("두 경로가 결국 같다", "두 쪽의 값이 같으므로 하나를 지운다", "두 경로는 동일합니다", "두 경로가 동일한 결과를 낸다")]
        case("f1130-equivalence-forms — 서술어로 끝난 '같다 · 동일하다' 와 같은 결과를 낸다는 말은 동등성 주장이다", all(said), said)
        got = [ok(eq), ok(eq, scope={"entry": "HomeFlow.parse"}), ok(eq, scope={"entry": "src/a.swift:11 parse(_:)"}), lead(),
               ok(eq, scope={"entry": "src/Root.swift:348 handle(_:)"}),
               ok(eq, scope={"entry": "src/a.swift:11 parse(_:)", "entryNote": "시스템이 직접 부른다 — 위 호출자 0(git grep)"}),
               lead(scope={"entry": "src/Root.swift:348"}), ok({"reason": "설정값이 같아 중복이다"}), ok({"reason": "두 경로가 동일하지 않은 값을 쓰는 것은 의도다"})]
        case("f1130-equivalence-needs-entry — 두 경로가 같다는 관찰 · Lead 발견은 진입점 `path:line` 이 있어야 하고, 그 파일이 diff 안이면 위 호출자가 없다는 "
             "entryNote 까지다 · 바깥 진입점 · 다른 사유는 통과", got == [False] * 4 + [True] * 5, got)
        pr = {"reason": "macOS 프로브에서 부모 크기를 따라간다"}
        sc = {"claimed": "iOS 화면 배치", "measured": "macOS 레이아웃 엔진"}
        got = [ok(pr), ok(pr, scope=sc), ok(pr, scope=dict(sc, covers=False)), ok(pr, scope=dict(sc, covers=True)), ok({"reason": "PR 본문은 시뮬레이터 실행 결과를 적었다"}),
               ok({"reason": "프로브 없이 코드로 확인했다"}), ok({"reason": "시뮬레이터(iOS 26.4) 재현에서 차이 없음"}), ok({"reason": "시뮬레이터에서 돌려 보니 차이 없음"}), ok({"reason": "프로브가 아니라 코드로 확인했다"})]
        case("f1336-observation-probe-scope — 프로브로 기각한 관찰은 잰 대상과 주장 대상을 나란히 적고 덮는지 밝힌다 · 프로브가 아닌 언급은 묻지 않는다 · 런타임 판을 적은 문장도 잰 것이다",
             got == [False, False, False, True, True, True, False, False, True], got)
        far = dict(obs_in[0], id="O3", file="nowhere.swift")
        r = merge(claude, [], [], texts, None, obs=observations({"observations": [obs_in[0], far]}))
        notes = {c["id"]: c.get("pathNote") for c in r["candidates"] if c.get("observation")}
        me = pathlib.Path(__file__).resolve()
        with tempfile.TemporaryDirectory(prefix="fz-review-merge-far-") as tmp:
            (pathlib.Path(tmp) / "d.patch").write_text(DIFF, encoding="utf-8")
            (pathlib.Path(tmp) / "c.json").write_text(json.dumps({"issues": [], "observations": [far]}), encoding="utf-8")
            p = subprocess.run([sys.executable, str(me), "--claude", str(pathlib.Path(tmp) / "c.json"), "--diff", str(pathlib.Path(tmp) / "d.patch"),
                                "--gpt-unavailable", "시험"], capture_output=True, text=True)
        case("f643-observation-unresolved-path-noted — diff 에서 못 푼 관찰 경로는 거부하지 않고 pathNote 를 남기고 stderr 에 경고한다(푼 경로엔 없다)",
             notes.get("claude:O1") is None and "path_not_in_diff" in (notes.get("claude:O3") or "") and p.returncode == OK
             and "OBSERVATION WARN — claude:O3" in p.stderr, (notes, p.returncode, p.stderr[-200:]))

    def t_observation_overlap():
        me = pathlib.Path(__file__).resolve()
        ob = lambda i, f, lr: dict(obs_in[0], id=i, file=f, line_range=lr)   # noqa: E731
        with tempfile.TemporaryDirectory(prefix="fz-review-merge-overlap-") as tmp:
            t = pathlib.Path(tmp)
            (t / "d.patch").write_text(DIFF, encoding="utf-8")
            (t / "g.json").write_text(json.dumps({"findings": [issue("G1", lr="10-12"), issue("G2", file="lib/a.swift", lr="10-12"), issue("G3", file="a.swift", lr="10-12")]}), encoding="utf-8")

            def cli(obs):
                (t / "c.json").write_text(json.dumps({"issues": [issue("A1")], **({"observations": obs} if obs is not None else {})}), encoding="utf-8")
                p = subprocess.run([sys.executable, str(me), "--claude", str(t / "c.json"), "--gpt", str(t / "g.json"), "--diff", str(t / "d.patch")], capture_output=True, text=True)
                said = [ln.split(" — ")[1].split(" `")[0] + " " + ln.split("기각한 ")[1].split("(")[0] for ln in p.stderr.splitlines() if ln.startswith("OBSERVATION OVERLAP")]
                return p.returncode, (json.loads(p.stdout)["summary"].get("observationOverlap", "없음") if p.returncode == OK else p.stderr[-300:]), said
            got = [cli([ob("O1", "src/a.swift", "12-14")]), cli([ob("O1", "src/a.swift", "13-14"), ob("O2", "src/a.swift", "2, 11")]), cli([ob("O1", "src/a.swift", "13-20")]),
                   cli([ob("O1", "nowhere/a.swift", "10-12")]), cli(None)]
        case("f1447-observation-overlap — Lead 가 기각한 자리를 GPT 가 다시 짚으면 요약과 stderr 에 쌍을 낸다(막지 않는다) · 떨어진 줄 · 이름만 같은 다른 폴더 · 관찰 없음은 내지 않는다",
             got == [(OK, [["claude:O1", "gpt:G1"], ["claude:O1", "gpt:G3"]], ["gpt:G1 claude:O1", "gpt:G3 claude:O1"]),
                     (OK, [["claude:O2", "gpt:G1"], ["claude:O2", "gpt:G3"]], ["gpt:G1 claude:O2", "gpt:G3 claude:O2"]), (OK, "없음", []), (OK, "없음", []), (OK, "없음", [])], got)

    def t_observation_curate():
        # 커버리지(scripts/check_comment_worthy.py — 고치지 않았다)가 병합본의 관찰 후보를 제외 표로 끌어올린다
        me = pathlib.Path(__file__).resolve()
        with tempfile.TemporaryDirectory(prefix="fz-review-merge-obs-") as tmp:
            t = pathlib.Path(tmp)
            (t / "diff.patch").write_text(DIFF, encoding="utf-8")
            (t / "tier.txt").write_text("TIER=1 (fixture)\n", encoding="utf-8")   # 검사기는 tier.txt 가 없으면 판정 불가(exit 2)다 — 위반(exit 1)을 보려면 Tier 가 있어야 한다
            (t / "lead.json").write_text(json.dumps({"issues": [issue("L1", ev="`let x = 2`")], "observations": obs_in[:1]}), encoding="utf-8")
            p = subprocess.run([sys.executable, str(me), "--claude", str(t / "lead.json"), "--diff", str(t / "diff.patch"),
                                "--gpt-unavailable", "tier1 시험", "--out", str(t / "merged.json")], capture_output=True, text=True)
            rv = {"verdict": "v", "target": {"kind": "pr", "ref": "pr-1", "sha": "abc1234def5678"}, "candidates": ["merged.json"], "issues": [],
                  "excluded": [{"id": "claude:L1", "what": "w", "code": "E3", "reason": "측정값 없는 설계 선호"}]}

            (t / "existing-threads.json").write_text(json.dumps({"status": "ok", "comments": [], "fetchedAt": "2099-01-01T00:00:00Z"}), encoding="utf-8")   # 첫 병합 뒤 재수집(F-1243)

            def curate(excluded):
                (t / "review.json").write_text(json.dumps(dict(rv, excluded=excluded), ensure_ascii=False), encoding="utf-8")
                return subprocess.run([sys.executable, str(me.parent / "check_comment_worthy.py"), str(t / "review.json")], capture_output=True, text=True)
            lost = curate(rv["excluded"])
            kept = curate(rv["excluded"] + [{"id": "claude:O1", "what": "w-o1", "code": "E1", "reason": "도달 경로 없음", "cannotJudge": "서버 응답 순서라 코드로 정해지지 않는다",
                                             "scope": {"forms": ["parse("], "overloads": 1}}])
            case("f643-curate-coverage-forces-exclusion — 병합본의 관찰을 excluded 에 두지 않으면 Curate 검사가 사라진 후보로 거부(exit 1) · 두면 통과",
                 p.returncode == OK and "관찰 1(exclude)" in p.stderr and lost.returncode == 1 and "claude:O1" in lost.stdout + lost.stderr
                 and kept.returncode == 0, (p.returncode, p.stderr[-200:], lost.returncode, (lost.stdout + lost.stderr)[-200:], kept.returncode))

    def t_prethread():
        me = pathlib.Path(__file__).resolve()
        diff2 = DIFF.replace("+new", "+newer")
        with tempfile.TemporaryDirectory(prefix="fz-review-merge-pre-") as tmp:
            t = pathlib.Path(tmp)
            (t / "diff.patch").write_text(DIFF, encoding="utf-8")
            (t / "diff2.patch").write_text(diff2, encoding="utf-8")
            (t / "o").mkdir()
            pin = t / PRETHREAD_NAME

            def run(lead, diff="diff.patch", out="merged.json"):
                (t / "lead.json").write_text(json.dumps(lead), encoding="utf-8")
                argv = [sys.executable, str(me), "--claude", str(t / "lead.json"), "--diff", str(t / diff), "--gpt-unavailable", "시험"]
                return subprocess.run(argv + (["--out", str(t / out)] if out else []), capture_output=True, text=True)

            def sha(s):
                return hashlib.sha256(s.encode("utf-8")).hexdigest()
            p1 = run({"issues": [issue("L1")], "observations": obs_in[:1]})
            first = pin.read_bytes() if pin.is_file() else b""
            doc = json.loads(first) if first else {}
            merged = json.loads((t / "merged.json").read_text(encoding="utf-8")) if p1.returncode == OK else {}
            case("f643-prethread-pinned — --out merged.json 이면 첫 병합본(관찰 포함)을 merged-prethread.json 에 고정 · diff 해시 · 고정 줄",
                 p1.returncode == OK and doc.get("candidates") == merged.get("candidates") and len(doc.get("candidates") or []) == 2
                 and (doc.get("prethread") or {}).get("diffSha256") == sha(DIFF) and "PRETHREAD 고정" in p1.stderr, (p1.returncode, p1.stderr[-200:]))
            case("f1243-pin-time — 고정본에 고정 시각(UTC · pinnedAt)이 붙는다 — 스레드를 그 뒤에 다시 받았는지 검사기가 본다",
                 bool(re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ", str((doc.get("prethread") or {}).get("pinnedAt")))), doc.get("prethread"))
            p2 = run({"issues": [issue("L1"), issue("L2", axis="correctness")]})   # 스레드를 읽은 뒤의 재병합 — 후보가 바뀌었다
            now = json.loads((t / "merged.json").read_text(encoding="utf-8")) if p2.returncode == OK else {}
            case("f643-prethread-write-once — 같은 diff 재병합은 고정본을 바이트 그대로 둔다(merged.json 만 새 판) · 유지 줄",
                 p2.returncode == OK and pin.read_bytes() == first and [c["id"] for c in now.get("candidates", [])] == ["claude:L1", "claude:L2"]
                 and "PRETHREAD 유지" in p2.stderr, (p2.returncode, p2.stderr[-200:]))
            p3 = run({"issues": [issue("L1")]}, diff="diff2.patch")
            got = json.loads(pin.read_text(encoding="utf-8")) if pin.is_file() else {}
            case("f643-prethread-new-diff-replaced — 다른 diff(같은 작업 폴더의 지난 실행)의 고정본은 바꾼다 · 교체 줄",
                 p3.returncode == OK and (got.get("prethread") or {}).get("diffSha256") == sha(diff2) and "교체" in p3.stderr, (p3.returncode, p3.stderr[-200:]))
            p4 = run({"issues": [issue("L1")]}, out="o/other.json")
            p5 = run({"issues": [issue("L1")]}, out=None)
            case("f643-prethread-other-out-none — --out 이름이 merged.json 이 아니거나 stdout 이면 옆 파일을 만들지 않는다",
                 p4.returncode == p5.returncode == OK and sorted(q.name for q in (t / "o").iterdir()) == ["other.json"]
                 and "PRETHREAD" not in p4.stderr + p5.stderr, (p4.returncode, p5.returncode, p4.stderr[-120:]))
            pin.write_text("{깨짐", encoding="utf-8")
            p6 = run({"issues": [issue("L1")]})
            case("f643-prethread-unreadable-kept — 읽지 못하는 고정본은 두고 경고한다(지금 병합을 스레드 전 판으로 세지 않는다)",
                 p6.returncode == OK and pin.read_text(encoding="utf-8") == "{깨짐" and "PRETHREAD WARN" in p6.stderr, (p6.returncode, p6.stderr[-200:]))

    # F-765 — 절대 경로 · 말줄임 · diff 접두 · 다른 파일 줄 인용 · hold 사유. 트리는 git_prep.py tree 꼴 폴더(git 없이 만든다)
    tree_sha = "a" * 40
    head_files = {"src/a.swift": "import Foundation\n\nlet helper = makeHelper()\n" + "\n" * 6
                  + "let service = APIClient.shared\nlet  x =   2\n+++ literal plus line\nfunc load() { service.fetch() }\n",
                  "src/b.swift": "new\n", "src/c.swift": "struct Cache {\n    func purge() { store.removeAll() }\n}\n"}

    def head_dir(tmp) -> pathlib.Path:
        d = pathlib.Path(tmp) / f"swarm-tree-{tree_sha}"
        for rel, body in head_files.items():
            (d / rel).parent.mkdir(parents=True, exist_ok=True)
            (d / rel).write_text(body, encoding="utf-8")
        return d

    def T(claude, tree, t=texts, verdicts=()):
        return merge([candidate(c, "claude", "l") for c in claude], [], list(verdicts), t, None, tree=tree)

    def by(r, k):
        return next(c for c in r["candidates"] if c["id"] == f"claude:{k}")

    def ev_of(r, *ks):
        return [(by(r, k)["evidenceVerified"], by(r, k).get("holdReason")) for k in ks]

    def t_f765_paths():
        absp = "/home/someone/work/repo/src/a.swift"
        r = M([issue("P1"), issue("P2", file=absp, lr="11")])
        p2 = by(r, "P2")
        rel_ok = (r["summary"]["groups"] == 1 and p2["file"] == "src/a.swift" and p2.get("fileAsGiven") == absp
                  and p2["evidenceVerified"] is True and r["summary"]["pathWarnings"] == 0)
        # (a) 트리 루트 접두 — diff 끝 맞춤이 둘(a.swift · src/a.swift)이라 (b) 로는 못 푸는 경로 · 후보 경로는 realpath 전 $TMPDIR 꼴
        amb = hunk_text(DIFF + "diff --git a/a.swift b/a.swift\n--- a/a.swift\n+++ b/a.swift\n@@ -1 +1 @@\n-old\n+top\n")
        with tempfile.TemporaryDirectory(prefix="fz-review-merge-tree-") as tmp:
            tree = brief().open_tree(tree=str(head_dir(tmp)))
            under = str(pathlib.Path(tmp) / f"swarm-tree-{tree_sha}" / "src" / "a.swift")
            ra = T([issue("P3"), issue("P4", file=under, lr="11")], tree, t=amb)
            rn = T([issue("P3"), issue("P4", file=under, lr="11")], None, t=amb)
        root_ok = (ra["summary"]["groups"] == 1 and by(ra, "P4")["file"] == "src/a.swift" and ra["summary"]["pathWarnings"] == 0
                   and rn["summary"]["groups"] == 2 and by(rn, "P4")["file"] == under and rn["summary"]["pathWarnings"] == 1)
        case("f765-abs-rel-one-group — 절대 경로를 diff 경로 끝 맞춤(구간 단위 · 하나뿐) · 트리 루트 접두로 벗겨 같은 자리 상대 경로 후보와 한 그룹 · 받은 경로 보존",
             rel_ok and root_ok, (r["groups"], p2, ra["groups"], rn["summary"]["pathWarnings"]))
        r = M([issue("S1"), issue("S2", file="/home/someone/work/mysrc/a.swift"), issue("S3", file="/home/someone/other/a.swift")])
        me = pathlib.Path(__file__).resolve()
        with tempfile.TemporaryDirectory(prefix="fz-review-merge-pw-") as tmp:
            t = pathlib.Path(tmp)
            (t / "diff.patch").write_text(DIFF, encoding="utf-8")
            (t / "c.json").write_text(json.dumps({"issues": [issue("S1"), issue("S2", file="/home/someone/work/mysrc/a.swift"),
                                                            issue("S3", file="/home/someone/other/a.swift")]}), encoding="utf-8")
            p = subprocess.run([sys.executable, str(me), "--claude", str(t / "c.json"), "--diff", str(t / "diff.patch"), "--gpt-unavailable", "시험"],
                               capture_output=True, text=True)
        case("f765-same-basename-not-merged — 같은 basename · 다른 폴더 절대 경로(`mysrc/a.swift` 포함)는 합치지 않고 그대로 · pathWarnings · stderr PATH WARN",
             r["summary"]["groups"] == 3 and by(r, "S2")["file"] == "/home/someone/work/mysrc/a.swift" and by(r, "S3")["file"] == "/home/someone/other/a.swift"
             and ev_of(r, "S2", "S3") == [(False, "pathUnresolved")] * 2 and r["summary"]["pathWarnings"] == 2
             and p.returncode == OK and p.stderr.count("PATH WARN") == 2, (r["groups"], r["summary"]["pathWarnings"], p.stderr[-300:]))

    def t_f780_rule_cite_in_tree():
        kinds = lambda r, k: [x["kind"] for x in by(r, k).get("limits") or ()]   # noqa: E731
        rows = [issue("RC1", description="팀 컨벤션 위반 — `docs/missing-rules.md:3`"), issue("RC2", description="팀 컨벤션 위반 — `src/c.swift:2`"),
                issue("RC3", description="팀 컨벤션 위반 — " + " ".join(f"`docs/none{i}.md:{i}`" for i in range(1, 5)))]
        with tempfile.TemporaryDirectory(prefix="fz-review-merge-rc-") as tmp:
            r = T(rows, brief().open_tree(tree=str(head_dir(tmp))))
        r0 = M(rows)
        got = (kinds(r, "RC1"), kinds(r, "RC2"), kinds(r0, "RC1"), any("_ruleCites" in c for c in r["candidates"] + r0["candidates"]))
        case("f780-rule-cite-must-exist-in-tree — 규칙 주장의 출처 경로가 리뷰 대상 트리 색인에 없으면 rule-unsourced · 있으면 없음 · 트리가 없으면 예전처럼 출처로 센다 · "
             "임시 칸은 출력에 남지 않는다(F-780 M1)",
             got == ([RULE_UNSOURCED], [], [], False), got)
        note = [x["note"] for x in by(r, "RC3").get("limits") or ()]
        case("rule-cite-list-says-how-many-left", len(note) == 1 and "docs/none3.md …외 1건)" in note[0], note)

    def t_f780_nested_diff_paths():
        nested = hunk_text("".join(f"diff --git a/{d} b/{d}\n--- a/{d}\n+++ b/{d}\n@@ -1 +1 @@\n-o\n+let q = 1\n" for d in ("src/a.swift", "vendor/src/a.swift")))
        idx = ["src/a.swift", "vendor/src/a.swift"]
        got = (strip_abs("/wt/vendor/src/a.swift", None, nested, idx), strip_abs("/wt/src/a.swift", None, nested, idx),
               strip_abs("/wt/vendor/src/a.swift", None, nested, None), strip_abs("/wt/x/vendor/src/a.swift", None, nested, idx + ["x/vendor/src/a.swift"]))
        case("f780-nested-diff-paths-longest-index-match — diff 경로가 서로의 꼬리(src/a.swift · vendor/src/a.swift)면 색인이 정확히 담은 가장 긴 것 · "
             "색인이 없으면 모호(None) · 더 긴 색인 맞춤이 있으면 그것(F-780 GPT 008)",
             got == ("vendor/src/a.swift", "src/a.swift", None, "x/vendor/src/a.swift"), got)

    def t_f778_base_side():
        with tempfile.TemporaryDirectory(prefix="fz-review-merge-base-") as tmp:
            tree = brief().open_tree(tree=str(head_dir(tmp)))
            bdir = pathlib.Path(tmp) / "base"
            (bdir / "src").mkdir(parents=True)
            (bdir / "src" / "a.swift").write_text("let old = legacy()\nlet service = APIClient.shared\n", encoding="utf-8")
            base = brief().open_partial_tree(str(bdir))
            docs = {"evidence/base-patterns.md": "- 기존 관례: `helper.register(cache)` 를 먼저 부른다\n"}
            bcite = f"`{bdir}/src/a.swift:1` `let old = legacy()`"
            mis = f"`{bdir}/src/a.swift:1` `func load() {{ service.fetch() }}`"   # head 에만 있는 글 — base 출처로 적었다
            rows = [issue("B1", ev=bcite), issue("B2", ev=mis), issue("B3", ev="`helper.register(cache)`")]
            BT = lambda b=None, d=None: merge([candidate(c, "claude", "l") for c in rows], [], [], texts, None, tree=tree, base=b, docs=d)   # noqa: E731
            r_on, r_off = BT(base, docs), BT()
        on = [(by(r_on, k)["evidenceVerified"], by(r_on, k).get("holdReason") or by(r_on, k).get("evidenceNote")) for k in ("B1", "B2", "B3")]
        off = [(by(r_off, k)["evidenceVerified"], by(r_off, k).get("holdReason")) for k in ("B1", "B2", "B3")]
        case("f778-base-copy-cite — 출처가 --base-tree 아래 절대 경로면 그 base 원문으로 확인(note) · base 에 없으면 baseQuoteMismatch(같은 상대 경로의 head 로 풀지 않는다) · "
             "근거 문서에만 있는 인용은 evidenceDocQuote(확인 아님) · 둘 다 없으면 예전 그대로(F-778)",
             on == [(True, BASE_NOTE), (False, "baseQuoteMismatch"), (False, "evidenceDocQuote")]
             and off == [(False, "headLineMismatch"), (True, None), (False, "quoteMismatch")]
             and r_on["inputs"].get("baseTree") is True and r_on["inputs"].get("evidenceDocs") == 1
             and r_on["summary"]["holdReasons"]["baseQuoteMismatch"] == 1 and r_on["summary"]["holdReasons"]["evidenceDocQuote"] == 1,
             (on, off))
        with tempfile.TemporaryDirectory(prefix="fz-review-merge-bcli-") as tmp:
            t2 = pathlib.Path(tmp)
            (t2 / "c.json").write_text(json.dumps({"issues": [issue("C1")]}), encoding="utf-8")
            (t2 / "d.patch").write_text(DIFF, encoding="utf-8")
            argv = [sys.executable, __file__, "--claude", str(t2 / "c.json"), "--gpt-unavailable", "시험", "--diff", str(t2 / "d.patch")]
            pb = subprocess.run(argv + ["--base-tree", str(t2 / "no-such-base")], capture_output=True, text=True)
            pd = subprocess.run(argv + ["--evidence-dir", str(t2 / "no-such-evidence")], capture_output=True, text=True)
        case("f778-base-side-cli-unrun — --base-tree · --evidence-dir 를 줬는데 못 열면 판정 불가(exit 2 — 빼고 병합하지 않는다)",
             pb.returncode == UNRUN and pd.returncode == UNRUN and "base 사본" in pb.stderr and "근거 문서 폴더" in pd.stderr,
             (pb.returncode, pb.stderr[-160:], pd.returncode, pd.stderr[-160:]))
        with tempfile.TemporaryDirectory(prefix="fz-review-merge-bok-") as tmp:
            t3 = pathlib.Path(tmp)
            (t3 / "base" / "src").mkdir(parents=True)
            (t3 / "base" / "src" / "a.swift").write_text("let old = legacy()\n", encoding="utf-8")
            (t3 / "ev").mkdir()
            (t3 / "ev" / "base-patterns.md").write_text("- 기존 관례: `helper.register(cache)` 를 먼저 부른다\n", encoding="utf-8")
            rows = [issue("S1", ev=f"`{t3}/base/src/a.swift:1` `let old = legacy()`"), issue("S2", ev="`helper.register(cache)`")]
            (t3 / "c.json").write_text(json.dumps({"issues": rows}), encoding="utf-8")
            (t3 / "d.patch").write_text(DIFF, encoding="utf-8")
            argv = [sys.executable, __file__, "--claude", str(t3 / "c.json"), "--gpt-unavailable", "시험", "--diff", str(t3 / "d.patch"), "--out", str(t3 / "o.json")]

            def cli(*extra):   # 성공 경로 — 인자가 merge() 까지 가야 판정이 바뀐다
                p = subprocess.run(argv + list(extra), capture_output=True, text=True)
                doc = json.loads((t3 / "o.json").read_text(encoding="utf-8")) if p.returncode == OK else {"candidates": []}
                got = [(c.get("evidenceVerified"), c.get("holdReason") or c.get("evidenceNote"))
                       for k in ("S1", "S2") for c in doc["candidates"] if c.get("id") == f"claude:{k}"]
                inp = doc.get("inputs") or {}
                return p.returncode, got, inp.get("baseTree"), inp.get("evidenceDocs")
            on, off = cli("--base-tree", str(t3 / "base"), "--evidence-dir", str(t3 / "ev")), cli()
        case("f778-base-side-cli-wired — CLI 성공 경로: --base-tree · --evidence-dir 를 주면 base 사본 출처 인용이 base 원문으로 확인(note)되고 근거 문서 전용 인용은 "
             "evidenceDocQuote · 빼면 둘 다 그 판정이 아니다(인자를 merge 로 넘기지 않는 CLI 를 잡는다 · verify-gates C3)",
             on[0] == OK and on[1] == [(True, BASE_NOTE), (False, "evidenceDocQuote")] and on[2] is True and on[3] == 1
             and off[0] == OK and len(off[1]) == 2 and off[1] != on[1] and not off[2], (on, off))

    def t_f780_marked():
        r = M([issue("K1", ev="`-= 2`"), issue("K2", ev="`+let x = 2`"), issue("K3", ev="`-let x = 1`"), issue("K4", ev="`+let x = 1`")])
        got = [by(r, k).get("evidenceVerified") for k in ("K1", "K2", "K3", "K4")]
        case("f780-marked-quote-line-head — 표지를 벗긴 인용은 그 쪽 hunk 줄 머리와 맞아야 한다: 연산자 머리 코드(`-= 2`) · 쪽이 틀린 줄(`+` 인데 삭제 줄)은 "
             "확인 아님 · `+`/`-` 줄 그대로 인용은 확인(F-780 m1)",
             got == [False, True, True, False], got)

    def t_f765_quotes():
        r = M([issue("E1", ev="`let service = APIClient.shared … service.fetch() }`"),
               issue("E2", ev="`service.fetch() … let service = APIClient.shared`"),
               issue("E3", ev="`let service ... func load()`")])
        case("f765-ellipsis-ordered — 말줄임(… · ...)으로 나눈 조각이 순서대로 다 있으면 verified · 순서가 뒤집히면 hold(notInHunk)",
             ev_of(r, "E1", "E2", "E3") == [(True, None), (False, "notInHunk"), (True, None)], ev_of(r, "E1", "E2", "E3"))
        r = M([issue("E4", ev="`let service = APIClient.shared … qq`"), issue("E5", ev="`let service = APIClient.shared … }`")])
        case("f765-ellipsis-short-piece — 말줄임 조각 중 글자 · 숫자가 든 3자 미만 조각이 있으면 조각 꼴을 만들지 않는다 · 기호만인 짧은 조각(`}`)은 버린다"
             "(실입력 PR 사본의 짧은 조각 9 모두 기호)",
             ev_of(r, "E4", "E5") == [(False, "notInHunk"), (True, None)], ev_of(r, "E4", "E5"))
        tx = {"Package.swift": "x", "src/a.swift": "y"}
        ix = ["Package.swift", "Packages/Foo/Package.swift", "src/a.swift"]
        got = [strip_abs("/home/someone/wt/Packages/Foo/Package.swift", None, tx, ix), strip_abs("/home/someone/wt/Package.swift", None, tx, ix),
               strip_abs("/home/someone/wt/Packages/Foo/Package.swift", None, tx, None), strip_abs("/home/someone/wt/src/a.swift", None, tx, None)]
        case("f765-abs-root-basename — 색인이 있으면 더 깊은 같은 이름 파일이 먼저 · 색인 없이 루트 바로 아래 diff 경로로 basename 을 합치지 않는다",
             got == ["Packages/Foo/Package.swift", "Package.swift", None, "src/a.swift"], got)
        r = M([issue("D1", ev="`+func load() { service.fetch() }`"), issue("D2", ev="`-let x = 1`"),
               issue("D3", ev="+let  x =   2\n++++ literal plus line"), issue("D4", ev="`+let x = 3`")])
        case("f765-diff-prefix-stripped — 줄 앞 diff 표지(+ · -) 한 글자를 벗겨 대조한다(백틱 인용 · 여러 줄 전문) · 벗겨도 없는 인용은 hold",
             ev_of(r, "D1", "D2", "D3", "D4") == [(True, None)] * 3 + [(False, "notInHunk")], ev_of(r, "D1", "D2", "D3", "D4"))

    def t_f765_tree():
        cite_ev = "`src/c.swift:2` `func purge() { store.removeAll() }`"
        amb2 = hunk_text("".join(f"diff --git a/{d}/a.swift b/{d}/a.swift\n--- a/{d}/a.swift\n+++ b/{d}/a.swift\n@@ -1 +1 @@\n-o\n+let q = 1\n"
                                 for d in ("x", "y")))
        with tempfile.TemporaryDirectory(prefix="fz-review-merge-head-") as tmp:
            tree = brief().open_tree(tree=str(head_dir(tmp)))
            under = str(pathlib.Path(tmp) / f"swarm-tree-{tree_sha}" / "src" / "c.swift")
            ro = T([issue("O1", ev=cite_ev), issue("O2", axis="correctness", ev="`func purge() { store.removeAll() }` (`src/c.swift:2`)")], tree)
            ru = T([issue("U1", file="src/c.swift", lr="2", ev="`store.removeAll()`"),
                    issue("U2", file=under, lr="2", axis="correctness", ev="`store.removeAll()`")], tree)
            rp = T([issue("N1", file=None), issue("N2", file="a.swift", lr="1", ev="`let q = 1`"),
                    issue("N3", file="/elsewhere/z/a.swift", lr="1", ev="`let q = 1`")], tree, t=amb2)
            rg = T([issue("G1", file="src/gone.swift", lr="3", ev="`let ghost = 1`"), issue("G2", ev="`src/gone.swift:3` `let ghost = 1`")], tree)
            rl = T([issue("L1", ev="`src/c.swift:2` `func purge() { store.clear() }`"),
                    issue("L2", axis="correctness", ev="`func purge() { store.clear() }`")], tree)
            rq = T([issue("Q1", ev=""), issue("Q2", ev="`ab`"), issue("Q3", ev="`src/c.swift:2`"),
                    issue("Q4", ev="[symbol tools: unavailable]")], tree)
        rno = M([issue("O1", ev=cite_ev), issue("U1", file="src/c.swift", lr="2", ev="`store.removeAll()`")])
        o1 = by(ro, "O1")
        case("f765-other-file-cite-verified — hunk 에 없는 인용을 옆 백틱 `path:line` 이 가리키는 다른 파일 head 원문에서 찾으면 verified · note(트리 없으면 hold)",
             o1["evidenceVerified"] is True and o1["evidenceNote"] == HEAD_NOTE and by(ro, "O2")["evidenceVerified"] is True
             and o1["grade"] == "post" and ro["inputs"].get("headTree") == {"sha": tree_sha} and ev_of(rno, "O1") == [(False, "notInHunk")],
             (o1, ev_of(rno, "O1")))
        u1, u2 = by(ru, "U1"), by(ru, "U2")
        case("f765-unchanged-file-cite-via-tree — diff 밖(바뀌지 않은) 파일 후보는 트리가 있으면 그 파일 head 원문에서 대조(트리 루트 절대 경로도 벗긴다) · 없으면 pathNotInDiff",
             u1["evidenceVerified"] is True and u1["evidenceNote"] == HEAD_NOTE and u2["evidenceVerified"] is True and u2["file"] == "src/c.swift"
             and u2.get("fileAsGiven") == under and ev_of(rno, "U1") == [(False, "pathNotInDiff")], (u1, u2, ev_of(rno, "U1")))
        case("f765-path-unresolved-hold — file 없음 · diff 경로 여럿에 맞음 · 벗기지 못한 절대 경로는 트리가 있어도 head 를 뒤지지 않고 pathUnresolved",
             ev_of(rp, "N1", "N2", "N3") == [(False, "pathUnresolved")] * 3 and rp["summary"]["holdReasons"]["pathUnresolved"] == 3,
             ev_of(rp, "N1", "N2", "N3"))
        case("f765-head-file-missing-hold — 찾을 파일(후보 파일 · 인용 옆 `path:line` 파일)이 head 트리에 없으면 headFileMissing",
             ev_of(rg, "G1", "G2") == [(False, "headFileMissing")] * 2, ev_of(rg, "G1", "G2"))
        case("f765-head-line-mismatch-hold — 인용 옆 `path:line` 파일은 head 에 있는데 인용이 그 원문에 없으면 headLineMismatch(옆 표기 없는 같은 인용은 quoteMismatch)",
             ev_of(rl, "L1", "L2") == [(False, "headLineMismatch"), (False, "quoteMismatch")], ev_of(rl, "L1", "L2"))
        # 위치 표기 꼴이라도 그 글자가 후보 파일 hunk 에 그대로 있으면 코드 인용이다(원문 먼저 — 예전처럼 verified)
        cfg = hunk_text("diff --git a/src/cfg.py b/src/cfg.py\n--- a/src/cfg.py\n+++ b/src/cfg.py\n@@ -1 +1 @@\n-HOST = 1\n+HOST = example.com:8080\n")
        rc = M([issue("C1", file="src/cfg.py", lr="1", ev="`example.com:8080`")], t=cfg)
        case("f765-no-quote-hold — 빈 근거 · 3자 미만 · `path:line` 위치 표기뿐 · 보고 줄뿐이면 noQuote(트리가 있어도) · 위치 표기 꼴이 hunk 에 그대로 있으면 인용(verified)",
             ev_of(rq, "Q1", "Q2", "Q3", "Q4") == [(False, "noQuote")] * 4 and ev_of(rc, "C1") == [(True, None)]
             and all(by(rq, k)["evidenceNote"] == "3자 이상의 인용이 없다" for k in ("Q1", "Q2", "Q3", "Q4")),
             (ev_of(rq, "Q1", "Q2", "Q3", "Q4"), ev_of(rc, "C1")))

        # 실입력 꼴(A8 PR 사본 실측) — 렌즈는 출처를 백틱 밖 맨 글(`이름.swift:118 \`코드\``)로 · 다른 워크트리 절대 경로로 적는다
        purge = "`func purge() { store.removeAll() }`"
        other = "/Users/someone/wt-other"
        with tempfile.TemporaryDirectory(prefix="fz-review-merge-plain-") as tmp:
            d = head_dir(tmp)
            for rel, body in {"x/d.swift": "let dup = 1\n", "y/d.swift": "let dup = 1\n", "top.swift": "let top = 1\n"}.items():
                (d / rel).parent.mkdir(parents=True, exist_ok=True)
                (d / rel).write_text(body, encoding="utf-8")
            tree = brief().open_tree(tree=str(d))
            rpl = T([issue("P1", ev=f"c.swift:2 {purge}"), issue("P2", axis="correctness", ev=f"see src/c.swift:2 — {purge}"),
                     issue("P3", file="src/c.swift", lr="2", axis="quality", ev="example.com:8080 `store.removeAll()`"),
                     issue("P4", file="src/c.swift", lr="2", axis="tests", ev="https://example.com:8080/x `store.removeAll()`")], tree)
            ram = T([issue("D1", file="src/c.swift", lr="2", ev="d.swift:1 `let dup = 1`"),
                     issue("D2", file="src/c.swift", lr="2", axis="correctness", ev="`d.swift:1` `let dup = 1`")], tree)
            rab = T([issue("A1", file=f"{other}/src/c.swift", lr="2", ev="`store.removeAll()`"),
                     issue("A2", axis="correctness", ev=f"`{other}/src/c.swift:2` {purge}"),
                     issue("A3", file="/elsewhere/top.swift", lr="1", axis="quality", ev="`let top = 1`")], tree)
        rpn = M([issue("P1", ev=f"c.swift:2 {purge}")])
        case("f765-plain-basename-cite-via-tree — 백틱 밖 `이름.확장자:줄` · `경로:줄` 출처를 트리 색인으로 풀어 그 파일 head 에서 대조(verified · note) · "
             "파일로 안 풀리는 맨 글(host:port · URL)은 출처로 쓰지 않고 자기 파일 · 트리 없으면 notInHunk",
             ev_of(rpl, "P1", "P2", "P3", "P4") == [(True, None)] * 4 and by(rpl, "P1")["evidenceNote"] == HEAD_NOTE
             and ev_of(rpn, "P1") == [(False, "notInHunk")], (ev_of(rpl, "P1", "P2", "P3", "P4"), ev_of(rpn, "P1")))
        case("f765-basename-ambiguous-not-resolved — 같은 이름 파일이 트리에 둘이면 출처를 풀지 않는다(맨 글은 자기 파일 quoteMismatch · 백틱은 headFileMissing · verified 아님)",
             ev_of(ram, "D1", "D2") == [(False, "quoteMismatch"), (False, "headFileMissing")], ev_of(ram, "D1", "D2"))
        a1 = by(rab, "A1")
        case("f765-abs-path-tree-suffix — 트리 루트 밖 · diff 밖 절대 경로(다른 워크트리)는 트리 상대 경로 전체가 끝에 붙으면 벗긴다(후보 file · 인용 옆 출처) · "
             "루트 basename 하나만 겹치면 벗기지 않는다(pathUnresolved)",
             a1["file"] == "src/c.swift" and a1.get("fileAsGiven") == f"{other}/src/c.swift"
             and ev_of(rab, "A1", "A2", "A3") == [(True, None), (True, None), (False, "pathUnresolved")], (a1, ev_of(rab, "A1", "A2", "A3")))

        # hold 사유 합 — 트리 없음 · 있음 두 병합으로 일곱 키를 모두 지난다. 확신도 hold · question 은 근거 사유가 아니다
        def sums(r):
            held = [c for c in r["candidates"] if c.get("evidenceVerified") is False]
            hr = r["summary"]["holdReasons"]
            return (sum(hr.values()) == r["summary"]["evidenceUnverified"] == len(held)
                    and dict(collections.Counter(c["holdReason"] for c in held)) == {k: v for k, v in hr.items() if v})
        rn = M([issue("H1", ev="`not in any hunk`"), issue("H2", file="src/c.swift", lr="2", ev="`store.removeAll()`"), issue("H3", file=None),
                issue("H4", ev=""), issue("H5", conf=70), issue("H6", axis="correctness")],
               verdicts=[{"target": "H6", "verdict": "reverse", "oracle": "o"}])
        with tempfile.TemporaryDirectory(prefix="fz-review-merge-sum-") as tmp:
            tree = brief().open_tree(tree=str(head_dir(tmp)))
            rt = T([issue("G1", file="src/gone.swift", lr="3", ev="`let ghost = 1`"), issue("L1", ev="`src/c.swift:2` `func purge() { store.clear() }`"),
                    issue("L2", axis="correctness", ev="`func purge() { store.clear() }`"), issue("N3", file="/elsewhere/z/a.swift"),
                    issue("Q1", ev=""), issue("O1", ev=cite_ev), issue("H5", conf=70)], tree)
        zero = {k: 0 for k in HOLD_REASONS}
        want_n = dict(zero, notInHunk=1, pathNotInDiff=1, pathUnresolved=1, noQuote=1)
        want_t = dict(zero, headFileMissing=1, headLineMismatch=1, quoteMismatch=1, pathUnresolved=1, noQuote=1)
        hold_n = len(rn["report"]["hold"]) + len(rn["report"]["question"])
        case("f765-hold-reasons-sum — 근거 hold 하나는 정확히 한 키(합 = evidenceUnverified · 후보 holdReason 과 같다) · 일곱 키 전부 도달 · 확신도 hold · question 은 세지 않는다",
             rn["summary"]["holdReasons"] == want_n and rt["summary"]["holdReasons"] == want_t and sums(rn) and sums(rt)
             and hold_n == sum(want_n.values()) + 2 and by(rn, "H5").get("holdReason") is None,
             (rn["summary"]["holdReasons"], rt["summary"]["holdReasons"], hold_n))

    def t_f775_adversarial():
        # F-775 적대 검토(GPT) 지적 — 출처 짝짓기 · 다른 파일 출처 · hunk 두 판
        ev = "`src/a.swift:10` 앞 줄\nOther.swift:3 도 봤다 · `src/b.swift:1`\n`let x = 9`"
        got = [q[1].path for q in quote_spans(ev)]
        case("f765-cite-position-order — 앞 줄들의 출처는 위치상 마지막 것(백틱 · 맨 글 섞임) — 목록에 넣은 순서가 아니다", got == ["src/b.swift"], got)
        tie = "`src/z.swift:1` — `let alpha = 1` — `src/b.swift:2` `let beta = 2`"
        got = [q[1].path for q in quote_spans(tie)]
        case("f765-same-line-tie-preceding — 같은 줄 앞뒤 출처가 같은 거리면 앞 출처(이름순이 아니다)", got == ["src/z.swift", "src/b.swift"], got)
        dock = hunk_text("diff --git a/Dockerfile b/Dockerfile\n--- a/Dockerfile\n+++ b/Dockerfile\n@@ -1 +1 @@\n-FROM a\n+RUN make build\n")
        rd = M([issue("K1", file="Dockerfile", lr="1", ev="`Dockerfile:1` `RUN make build`")], t=dock)
        case("f765-extensionless-cite — 확장자 없는 파일 출처(`Dockerfile:1`)는 위치 표기다 — 인용으로 읽어 hold 하지 않는다",
             ev_of(rd, "K1") == [(True, None)] and [q[1].path for q in quote_spans("`Dockerfile:1` `RUN make build`")] == ["Dockerfile"], ev_of(rd, "K1"))
        sides = hunk_text("diff --git a/src/s.swift b/src/s.swift\n--- a/src/s.swift\n+++ b/src/s.swift\n@@ -1 +1 @@\n-let old = 1\n+let new = 2\n")
        rs = M([issue("H1", file="src/s.swift", lr="1", ev="`let old = 1 let new = 2`"),
                issue("H2", file="src/s.swift", lr="1", axis="correctness", ev="`let old … let new`"),
                issue("H3", file="src/s.swift", lr="1", axis="quality", ev="`let old = 1`")], t=sides)
        case("f765-hunk-sides-not-joined — 삭제 줄과 추가 줄에 걸친 인용(말줄임 조각 포함)은 hunk 에 없다 · 삭제 줄 하나는 있다",
             ev_of(rs, "H1", "H2", "H3") == [(False, "notInHunk"), (False, "notInHunk"), (True, None)], ev_of(rs, "H1", "H2", "H3"))
        with tempfile.TemporaryDirectory(prefix="fz-review-merge-adv-") as tmp:
            tree = brief().open_tree(tree=str(head_dir(tmp)))
            rx = T([issue("X1", ev="`src/c.swift:2` `APIClient.shared`"),
                    issue("X2", axis="correctness", ev="`src/a.swift:10` `APIClient.shared`"),
                    issue("X3", axis="quality", ev="`src/b.swift:1` `new`"),
                    issue("X4", axis="tests", ev="`src/c.swift:2` `func purge() { store.removeAll() }`\n이 PR: `APIClient.shared`")], tree)
        case("f765-other-file-cite-not-rescued — 같은 줄에서 다른 실재 파일을 가리킨 인용은 후보 파일 hunk 에 같은 글자가 있어도 확인하지 않는다(headLineMismatch) · "
             "제 파일 출처 · 다른 diff 파일 hunk 는 확인 · 앞 줄에서 물려받은 출처는 후보 파일 hunk 를 먼저 본다(X4)",
             ev_of(rx, "X1", "X2", "X3", "X4") == [(False, "headLineMismatch"), (True, None), (True, None), (True, None)], ev_of(rx, "X1", "X2", "X3", "X4"))

    def t_f775_producer_form():
        # 생산자(렌즈 스키마) 문구가 이 병합기가 대조하는 꼴을 적고 있는가 — 소비자 계약을 생산자 쪽에서 읽어 대조한다(F-775 · F-774 꼴)
        src = (pathlib.Path(__file__).resolve().parent.parent / "workflows" / "peer-review.js")
        js = src.read_text(encoding="utf-8") if src.is_file() else ""
        m = re.search(r"const EVIDENCE_FORM = ((?:'[^']*'\s*\+?\s*)+)", js)
        form = "".join(re.findall(r"'([^']*)'", m.group(1))) if m else ""
        sample = "`src/a.swift:10` `let service = APIClient.shared`"
        case("f775-producer-evidence-form-stated — 렌즈 스키마 evidence 설명(EVIDENCE_FORM)이 병합기가 읽는 꼴(인용 앞 `path:line` · 백틱 안 원문 그대로 · "
             "심볼 · 패턴은 백틱 밖)을 적고, 그 꼴로 쓴 근거를 병합기가 출처 · 인용으로 나눈다",
             all(k in form for k in ("`path:line`", "원문 그대로", "백틱 밖")) and quote_spans(sample, None)[0][1].path == "src/a.swift",
             (src.is_file(), form[:80], quote_spans(sample, None)))

    def t_f765_tree_io():
        me = pathlib.Path(__file__).resolve()
        with tempfile.TemporaryDirectory(prefix="fz-review-merge-tio-") as tmp:
            t = pathlib.Path(tmp)
            good = head_dir(tmp)
            bad = t / "head"
            bad.mkdir()
            (t / "diff.patch").write_text(DIFF, encoding="utf-8")
            (t / "c.json").write_text(json.dumps({"issues": [issue("O1", ev="`src/c.swift:2` `store.removeAll()`")]}), encoding="utf-8")
            argv = [sys.executable, str(me), "--claude", str(t / "c.json"), "--diff", str(t / "diff.patch"), "--gpt-unavailable", "시험"]

            def run(*extra):
                p = subprocess.run(argv + ["--out", str(t / "o.json"), *extra], capture_output=True, text=True)
                doc = json.loads((t / "o.json").read_text(encoding="utf-8")) if p.returncode == OK else {}
                c = (doc.get("candidates") or [{}])[0]
                return p, c.get("evidenceVerified"), (doc.get("inputs") or {}).get("headTree")
            p1, v1, h1 = run("--tree", str(good))
            p2, v2, h2 = run("--tree", str(bad))
            p3, v3, h3 = run("--repo", str(t))                       # --sha 없음 — 조합 오류도 TreeUnavailable(판정 불가)
            rows = [(p1.returncode, v1, h1), (p2.returncode, v2, h2), (p3.returncode, v3, h3)]
            git = shutil.which("git")
            repo_ok = None
            if git:   # --repo R --sha S — 같은 내용의 커밋에서 읽는다(git 이 없으면 아래 셀이 미실행)
                g = t / "repo"
                for rel, body in head_files.items():
                    (g / rel).parent.mkdir(parents=True, exist_ok=True)
                    (g / rel).write_text(body, encoding="utf-8")
                env = dict(os.environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@e", GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@e")
                for cmd in (["init", "-q"], ["add", "-A"], ["-c", "commit.gpgsign=false", "commit", "-qm", "t"]):
                    subprocess.run([git, "-C", str(g), *cmd], capture_output=True, env=env)
                sha = subprocess.run([git, "-C", str(g), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
                p4, v4, h4 = run("--repo", str(g), "--sha", sha)
                repo_ok = p4.returncode == OK and v4 is True and (h4 or {}).get("sha") == sha
                rows.append((p4.returncode, v4, h4))
        case("f765-tree-cli-wired — --tree · --repo/--sha 를 주면 head 대조(inputs.headTree.sha) · 트리 인자를 줬는데 못 열면 판정 불가(exit 2 · hunk 만으로 낮추지 않는다)",
             rows[0] == (OK, True, {"sha": tree_sha}) and rows[1] == (UNRUN, None, None) and rows[2] == (UNRUN, None, None)
             and all("근거 대조 트리를 열지 못했다" in x.stderr for x in (p2, p3)) and "MERGE WARN" not in p1.stderr, (rows, p2.stderr[-200:]))
        case("f765-repo-sha-cli-wired — --repo R --sha S 로 같은 내용 커밋을 열면 head 대조(headTree.sha = S) · git 이 없으면 미실행(통과로 세지 않는다)",
             repo_ok, "git 없음" if repo_ok is None else rows[3:])
        with tempfile.TemporaryDirectory(prefix="fz-review-merge-esc-") as tmp:
            d = head_dir(tmp)
            (pathlib.Path(tmp) / "outside.swift").write_text("let leaked = 1\n", encoding="utf-8")
            (d / "src" / "esc.swift").symlink_to(pathlib.Path(tmp) / "outside.swift")
            tree = brief().open_tree(tree=str(d))
            r = T([issue("X1", file="src/esc.swift", lr="1", ev="`let leaked = 1`"), issue("X2", ev="`src/esc.swift:1` `let leaked = 1`")], tree)
        case("f765-tree-read-unavailable-fallback — 읽다가 트리 밖 symlink(TreeUnavailable)면 그 인용은 hunk 만 본 것과 같다(통과로 바꾸지 않는다) · headTree.warnings",
             ev_of(r, "X1", "X2") == [(False, "pathNotInDiff"), (False, "notInHunk")] and len((r["inputs"]["headTree"]).get("warnings") or []) >= 1,
             (ev_of(r, "X1", "X2"), r["inputs"].get("headTree")))

    def t_f763():
        prem = {"unverifiedPremises": [{"lens": "lead", "claim": "top claim", "why": "w0", "howToMeasure": "h0"}],
                "reviews": [{"agent": "arch", "issues": [issue("A1")],
                             "unverifiedPremises": [{"claim": "c1", "why": "w1", "howToMeasure": "h1", "affects": ["A1"], "source": "comment"}]},
                            {"lens": "quality", "issues": [issue("Q1", lr="40")], "unverifiedPremises": [{"claim": "c2", "why": "w2", "howToMeasure": "h2"}]},
                            {"agent": "ux", "issues": []}]}
        want = [{"lens": "lead", "claim": "top claim", "why": "w0", "howToMeasure": "h0"},
                {"lens": "arch", "claim": "c1", "why": "w1", "howToMeasure": "h1", "affects": ["A1"], "source": "comment"},
                {"lens": "quality", "claim": "c2", "why": "w2", "howToMeasure": "h2"}]
        me = pathlib.Path(__file__).resolve()
        with tempfile.TemporaryDirectory(prefix="fz-review-merge-prem-") as tmp:
            t = pathlib.Path(tmp)
            (t / "diff.patch").write_text(DIFF, encoding="utf-8")

            def run(doc, out):
                (t / "c.json").write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")
                p = subprocess.run([sys.executable, str(me), "--claude", str(t / "c.json"), "--diff", str(t / "diff.patch"),
                                    "--gpt-unavailable", "시험", "--out", str(t / out)], capture_output=True, text=True)
                return p.returncode, (json.loads((t / out).read_text(encoding="utf-8")) if p.returncode == OK else {})
            rc, got = run(prem, "merged.json")
            rc0, none = run({"reviews": [{"agent": "arch", "issues": [issue("A1")]}]}, "none.json")
            rce, empty = run({"reviews": [{"agent": "arch", "issues": [issue("A1")], "unverifiedPremises": []}]}, "empty.json")
            rows = got.get("unverifiedPremises") or []
            rv = {"candidates": ["merged.json"], "unverifiedPremises": [{"lens": x["lens"], "claim": x["claim"]} for x in rows]}
            kept = brief().limits_preserved(rv, t)
            lost = brief().limits_preserved(dict(rv, unverifiedPremises=rv["unverifiedPremises"][1:]), t)
        bad = [{"unverifiedPremises": {"claim": "x"}, "issues": []}, {"reviews": [{"agent": "a", "issues": [], "unverifiedPremises": [{"why": "no claim"}]}]}]
        case("f763-premises-carried — Claude 최상위 · reviews[] 전제를 병합본 unverifiedPremises 로(lens = agent → review lens → 행 lens) · 키 없음 = 키 없음 · "
             "빈 배열 = 빈 배열 · limits_preserved 로 대조된다",
             rc == rc0 == rce == OK and [(x.get("lens"), x.get("claim")) for x in rows] == [("lead", "top claim"), ("arch", "c1"), ("quality", "c2")]
             and "unverifiedPremises" not in none and empty.get("unverifiedPremises") == [] and kept == [] and len(lost) == 1
             and all(raises(lambda b=b: premises(b), Unrun) for b in bad), (rc, rows, list(none), kept, lost))
        case("f763-premise-fields-preserved — 전제 행의 원래 칸(claim · why · howToMeasure · affects · 모르는 칸)이 그대로 + lens",
             rows == want, rows)

    def t_f768():
        items = [issue("R1", description="프로젝트 규칙 위반 — 강제 언래핑 금지", ev="`let x = 2`"),
                 issue("R2", description="violates the naming convention", ev="`let x = 2` — see `docs/style.md:12`"),
                 issue("R3", description="team guideline says so", ev="`let x = 2`", craftAxis="naming", ruleRef="R3"),
                 issue("R4", description="the `rules` local shadows a field", ev="`let x = 2`"),
                 issue("R5", description="개인 지침 위반", ev="`let x = 2` · `~/notes/rules.md:3`"),
                 issue("R6", description="Rules say no", ev="`let x = 2` (/Users/someone/notes/style.md:3)"),
                 issue("R7", title="컨벤션 위반", description="d", ev="`let x = 2` · ../outside/rules.md:4")]
        r = M(items)
        got = {k: ([x["kind"] for x in by(r, k).get("limits") or []], by(r, k)["effectiveSeverity"], by(r, k)["grade"])
               for k in ("R1", "R2", "R3", "R4", "R5", "R6", "R7")}
        mark = ([RULE_UNSOURCED], "suggestion", "suggestion")
        want = {"R1": mark, "R2": ([], "major", "post"), "R3": ([], "major", "post"), "R4": ([], "major", "post"), "R5": mark, "R6": mark, "R7": mark}
        own = M([issue("R9", description="프로젝트 규칙 위반 — 강제 언래핑 금지", ev="`src/a.swift:11` `let x = 2`"),
                 issue("R10", file="/home/someone/wt/src/a.swift", description="프로젝트 규칙 위반", ev="`src/a.swift:11` `let x = 2`"),
                 issue("R11", file="a.swift", description="프로젝트 규칙 위반", ev="`src/a.swift:11` `let x = 2`")])
        gown = [[x["kind"] for x in by(own, k).get("limits") or []] for k in ("R9", "R10", "R11")]
        dom = M([issue("R12", description="This reverses the business rule and accepts charges above the limit", ev="`src/a.swift:11` `let x = 2`"),
                 issue("R13", description="업무 규칙이 뒤집혀 한도를 넘는 결제를 받는다", ev="`src/a.swift:11` `let x = 2`"),
                 issue("R14", description="violates the team convention and the business rule", ev="`src/a.swift:11` `let x = 2`")])
        gdom = [[x["kind"] for x in by(dom, k).get("limits") or []] for k in ("R12", "R13", "R14")]
        case("f768-domain-rule-not-project-rule — 업무 · 검증 규칙(business rule · 업무 규칙)을 말하는 correctness 지적은 규칙 출처 없음으로 깎지 않는다 · "
             "같은 문장에 팀 컨벤션 주장이 있으면 그대로 단다(GPT check P2)",
             gdom == [[], [], [RULE_UNSOURCED]], gdom)
        case("f768-own-file-cite-not-source — 근거 꼴의 위반 자리 표기(후보 자기 파일 `path:line` — 후보 file 이 벗기기 전 절대 · 이름만이어도)는 규칙 출처가 아니다",
             gown == [[RULE_UNSOURCED]] * 3, gown)
        pre = candidate(issue("R8", description="규칙", limits=[{"kind": RULE_UNSOURCED, "note": "x"}]), "claude", "l")
        case("f768-rule-unsourced — 규칙 · 지침 · 컨벤션(rule · guideline · convention) 주장 + 저장소 상대 `path:line` · ruleRef 없음 → limits rule-unsourced(cap suggestion) · "
             "백틱 안 코드 낱말 · ruleRef · 상대 인용은 표시 안 함 · `~` · 절대 · 루트 밖 인용은 출처 아님",
             got == want and by(r, "R1")["severityCap"] == "limits:rule-unsourced" and "limits" not in items[0]
             and [x["kind"] for x in pre["limits"]] == [RULE_UNSOURCED], got)

    def t_f794():
        pad = " · 이 사이에 설명 글이 길게 들어가 앞 출처와 뒤 인용의 거리를 벌린다(실입력 L3 꼴 — 약 150자)" * 2
        ev = f"`APIClient.shared` (src/a.swift:10){pad} · `makeHelper()` (:3) · `store.removeAll()` (src/c.swift:2)"
        docs = {"evidence/notes.md": "- `makeHelper()` 를 먼저 부른다\n"}
        with tempfile.TemporaryDirectory(prefix="fz-review-merge-f794-") as tmp:
            tree = brief().open_tree(tree=str(head_dir(tmp)))
            r = merge([candidate(c, "claude", "l") for c in (issue("B1", ev=ev), issue("B2", axis="correctness", ev="`makeHelper()` (src/c.swift:2)"))],
                      [], [], texts, None, tree=tree, docs=docs)
        cites = [q[1].path for q in quote_spans(ev)] + [q[1].path for q in quote_spans("`makeHelper()` (:3) · `x = 1` (src/c.swift:2)")]
        two = "`APIClient.shared` · 부른 쪽 src/c.swift:2 가 그대로 남는다"                  # 인용은 후보 파일 hunk 에 있고 가까운 출처는 뒤의 다른 파일
        mid = f"src/a.swift:3 은 {pad} `makeHelper()` · src/c.swift:2 도 같은 순서다"   # 앞 출처 원문에 있고 뒤 출처가 더 가깝다
        gone = mid.replace("makeHelper", "noSuchCall")
        with tempfile.TemporaryDirectory(prefix="fz-review-merge-f1122-") as tmp:
            tree = brief().open_tree(tree=str(head_dir(tmp)))
            r2 = merge([candidate(c, "claude", "l") for c in (issue("T1", ev=two), issue("T2", file="src/b.swift", lr="1", ev=mid),
                                                              issue("T3", ev=gone), issue("T4", ev="src/c.swift:2 `APIClient.shared`"))], [], [], texts, None, tree=tree)
        got = ev_of(r2, "T1", "T2", "T3", "T4")
        case("f1122-following-cite-not-binding — 다파일 근거 한 문단에서 인용이 후보 파일 hunk 나 앞 출처 파일에 있으면 뒤 출처에 묶어 실패시키지 않는다 · "
             "어디에도 없는 인용 · 앞에 적은 다른 파일 출처는 그대로 실패", [g[0] for g in got] == [True, True, False, False], got)
        case("f794-bare-line-cite — 파일 이름 없는 `(:N)` 은 같은 줄 앞쪽 마지막 파일 출처(없으면 후보 파일)다 — 뒤쪽 다른 파일 출처에 귀속하지 않아 "
             "후보 파일 head 에 있는 인용을 확인한다",
             cites == ["src/a.swift", "src/a.swift", "src/c.swift", None, "src/c.swift"] and ev_of(r, "B1") == [(True, None)]
             and by(r, "B1")["evidenceNote"] == HEAD_NOTE, (cites, ev_of(r, "B1"), by(r, "B1").get("evidenceNote")))
        case("f794-doc-quote-needs-absent-from-candidate — 다른 파일 출처에 없는 인용이 근거 문서에도 있지만 후보 파일 head 에 있으면 evidenceDocQuote 로 "
             "바꾸지 않고 실제 사유(headLineMismatch)를 둔다",
             ev_of(r, "B2") == [(False, "headLineMismatch")], ev_of(r, "B2"))

    def t_f899_f908():
        g = issue("R1", suggestion="hide the ad view instead", detail="the hidden ad still receives touches")
        got = [{k: c.get(k) for k in ("suggestion", "detail")} for c in (candidate(g, "gpt", "gpt"), candidate(g, "claude", "l"),
                                                                           candidate(issue("R2", suggestion=" "), "gpt", "gpt"))]
        case("f899-gpt-original-carried — GPT 후보의 suggestion · detail 원문을 병합 후보에 싣는다(빈 원문도 — 옛 병합본과 가른다 · Claude 후보는 키 없음)",
             got == [{"suggestion": "hide the ad view instead", "detail": "the hidden ad still receives touches"},
                     {"suggestion": None, "detail": None}, {"suggestion": " ", "detail": None}], got)
        me = pathlib.Path(__file__).resolve()
        with tempfile.TemporaryDirectory(prefix="fz-review-merge-f908-") as tmp:
            t = pathlib.Path(tmp)
            (t / "diff.patch").write_text(DIFF, encoding="utf-8")
            six = [{"axis": a, "status": "none", "note": "-"} for a in CRAFT_AXES]
            (t / "g.json").write_text(json.dumps({"findings": [], "axis_coverage": six}), encoding="utf-8")
            docs = {"lead": {"issues": [issue("A1")]}, "lead-axes": {"issues": [issue("A1")], "axisCoverage": six},
                    "workflow": {"reviews": [{"agent": "arch", "issues": [issue("A1")]}]}}
            err = {}
            for name, d in docs.items():
                (t / f"{name}.json").write_text(json.dumps(d), encoding="utf-8")
                p = subprocess.run([sys.executable, str(me), "--claude", str(t / f"{name}.json"), "--gpt", str(t / "g.json"), "--diff", str(t / "diff.patch")],
                                   capture_output=True, text=True)
                err[name] = (p.returncode, p.stderr.count("AXIS WARN"), "GPT 행만으로" in p.stderr)
        case("f908-lead-input-axis-warn — 기본 실행의 Lead 입력(issues 꼴)에 axisCoverage 가 없으면 stderr AXIS WARN(GPT 행만으로 채워진다) · "
             "축 행이 있거나 Workflow 반환(reviews)이면 없다",
             err == {"lead": (OK, 1, True), "lead-axes": (OK, 0, False), "workflow": (OK, 0, False)}, err)

    for t in (t_group, t_evidence, t_paths, t_verdicts, t_attribution, t_grades, t_limits, t_inputs, t_fixture, t_cli, t_axes,
              t_observations, t_observation_overlap, t_observation_curate, t_prethread, t_f765_paths, t_f778_base_side, t_f780_nested_diff_paths, t_f780_marked, t_f780_rule_cite_in_tree, t_f765_quotes, t_f765_tree, t_f765_tree_io, t_f775_adversarial, t_f775_producer_form, t_f763, t_f768,
              t_f794, t_f899_f908):
        try:
            t()
        except Exception as e:   # ⛔ 케이스 안의 예외는 FAIL 로 센다 — 크래시로 끝나면 몇 건이 안 돌았는지 모른다
            case(f"{t.__name__} — 예외", False, repr(e))
    print(f"self-test {sum(results)}/{len(results)} passed" + (f" · 미실행 {len(not_run)}" if not_run else ""))
    return REJECT if not all(results) else UNRUN if not_run else OK


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--claude")
    ap.add_argument("--gpt")
    ap.add_argument("--gpt-unavailable", metavar="사유")
    ap.add_argument("--diff")
    ap.add_argument("--out")
    ap.add_argument("--repo", metavar="R", help="근거 대조 트리 — 저장소(git 루트) · --sha 와 함께")
    ap.add_argument("--sha", metavar="S", help="근거 대조 트리 — 리뷰 대상 커밋")
    ap.add_argument("--tree", metavar="DIR", help="근거 대조 트리 — git_prep.py tree 산출 폴더(swarm-tree-<40hex>)")
    ap.add_argument("--base-tree", metavar="DIR", help="base 사본(gather base/) — 출처가 이 폴더 아래 절대 경로인 인용을 base 원문으로 대조한다(F-778)")
    ap.add_argument("--evidence-dir", metavar="DIR", help="근거 문서 폴더(evidence/) — 그 문서에만 있는 인용을 evidenceDocQuote 로 따로 센다(F-778)")
    ap.add_argument("--check-fixture", metavar="DIR")
    ap.add_argument("--self-test", action="store_true")
    a = ap.parse_args()
    try:
        if a.self_test:
            return self_test()
        if a.check_fixture:
            return check_fixture(pathlib.Path(a.check_fixture).expanduser())
        return run_merge(a)
    except Reject as e:
        print(f"REJECT: {e}", file=sys.stderr)
        return REJECT
    except Unrun as e:
        print(f"UNRUN: {e}", file=sys.stderr)
        return UNRUN


if __name__ == "__main__":
    sys.exit(main())
