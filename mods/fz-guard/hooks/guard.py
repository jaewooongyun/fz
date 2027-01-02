#!/usr/bin/env python3
# fz-readers: waived shell=1 — `${이름:+…}` 대체어를 원문에서 찾기 전에 heredoc 본문만 지운다(그 꼴은 shell_tokens 가 읽기를 포기한다)
"""fz-guard — fz 규칙을 도구 호출 자리에서 기계로 강제하는 classic command 훅 (표준 라이브러리만).

규칙
  P4  F-368 · F-384 · F-451 · F-119 · F-553 — `/fz`(또는 Skill fz — 실행된 뒤의 PostToolUse · F-895) 호출 뒤 Phase 4 승인 전에는 쓰기 도구 · Workflow ·
      쓰는 Bash(리다이렉트 · tee · sed -i · 인터프리터 heredoc)를 deny 한다. 레지스트리 entries/ 와 Phase 0 의
      WORK_DIR 초기화({cwd}/{티켓 · NOTASK-날짜[-이름]}/index.md)는 막지 않는다.
      승인 = AskUserQuestion 의 header 가 'Phase 4' 인 질문에 제시한 선택지 라벨(커스텀 · 취소류 제외)로 답한 것.
      창은 연 prompt 안에서만 판정한다 — 승인 없이 그 턴을 끝내면 Stop 을 1회 막는다. 셋 다 interactive(entrypoint=cli)에서만 발화한다.
      질문 없이 긴 답(LONG_ANSWER 자 이상)으로 끝낸 턴은 Stop 에 경고를 따로 싣는다(F-451 · 차단 아님).
  AG  F-058 · F-119 — fz 세션 표지(/fz · /fz-* · /fz:* · Skill fz*)가 선 세션에서 Agent · Task 의 subagent_type 이
      채택 목록 · Lead 가 직접 띄우는 fz 에이전트 목록(modules/native-agents.md 두 표 — 접두 포함 이름 완전 일치) 밖이면 경고한다
      (systemMessage · 막지 않는다 · prompt · 에이전트 종류마다 1회).
  FR  F-518 · F-565 — 같은 prompt_id 에서 메모리에 fz 교훈을 쓰고 레지스트리 entries/F-*.md 가 이 턴에 쓰이지 않았으면 Stop 을
      1회 막는다. 쓰기 도구의 성공 기록이 없으면 FZ_FINDINGS_ROOT/entries/ 항목의 파일 시각(턴 시작 이후)으로 한 번 더 본다 — 스크립트 ·
      Bash 리다이렉트로 쓴 항목도 센다. FZ_FINDINGS_ROOT 가 없으면 FR 은 돌지 않는다(레지스트리를 가진 머신만 켠다).
      ponytail: 다른 세션이 같은 때 쓴 항목도 이 턴 기록으로 센다.
      교훈 토큰은 마크다운 링크 · 백틱을 지운 본문에서 찾는다(링크만 든 MEMORY.md 는 교훈이 아니다).
      F-708 — fz 세션에서 PR 코멘트 · 리뷰를 가져온 턴(`gh api …/pulls|issues/N/comments|reviews` · `gh pr view --comments` ·
      GitHub MCP 코멘트 · 리뷰 읽기)이 레지스트리 쓰기도 'finding 해당 없음' 줄도 없이 끝나도 같은 조건으로 1회 막는다.
  GP  F-094 · F-297 · F-1411 — fz-review 를 부른 턴이 이 리뷰의 GPT 호출도 '[외부: GPT]' · '[GPT 미사용 — 사유]' 줄도 없이 끝나면 Stop 을
      1회 막는다(interactive 한정). 호출은 리뷰가 새로 열릴 때까지 다음 턴에도 이어진다(새 리뷰의 기준 = mark_review). fz 플러그인 파일에 옛 모델 호칭을 넣는 쓰기는 모드와 무관하게 deny 한다 —
      판별식은 그 저장소의 scripts/check_gpt_surface.py 를 불러 그대로 쓴다(못 부르면 이 판정만 건너뛴다).
      /fz 창이 연 prompt 에서 skills/fz-review/SKILL.md 를 Read 해 도는 fz-review 도 리뷰 턴이다(PostToolUse Read ·
      다른 경로 Read 는 상태를 열기 전에 돌아간다 — 모든 Read 에 훅이 붙는 비용을 잠금 · 저장 0 으로 둔다).
      하위 에이전트(입력에 agent_id)의 Read 는 분석 대상을 읽은 것이라 세지 않는다(F-769).
  WF  F-1233 — Workflow 를 띄우기 전에 scriptPath(절대 경로)의 실경로 폴더(작업 폴더 — modules/workflow-contract.md 0단계 사본 자리)에서 evidence/tools.md 첫 줄이
      '[Serena 미사용' 으로 시작하면 끔 신호(args 직렬화 · args.contextPath 파일 본문의 '[symbol tools: off')가
      있어야 한다 — 하나도 없으면 deny 한다(사유 = 붙일 자리 · 줄 꼴 · 규칙 출처 modules/tool-status.md § 워커 심볼 도구 · 경로 · 사용자 값은
      찍지 않는다). 상태 · 잠금 · fz 세션 표지와 무관한 무상태 판정이라 잠금 앞(CW 와 같은 자리)에서 돌고, 그래서 P4 보다 먼저다.
      scriptPath 없음(name 호출) · 상대 경로 · 기록 없음 · 첫 줄이 미사용이 아님 · 읽기 오류는 통과다(진단 없음).
  EX  F-1217 — 바깥으로 나가는 입력(WebFetch · WebSearch · context7 MCP 두 이름공간)의 글자 값 전부(중첩 포함)를 원문 · %-풀기 · 쿼리 `+`
      풀기 · 소문자 꼴로 보고, 홈 경로($HOME · pwd 홈 · 실경로) · 하이픈으로 편 홈 · 경로 맥락의 계정 낱말 · git 전역 메일이 있으면 deny 한다
      (사유 = 종류 · 개수뿐 · 값은 찍지 않는다). 비공개 규칙(env FZ_NEUTRALIZE_RULES · ~/.fz/private-rules.txt)이 맞으면 ask 한다. 규칙 파일이
      없으면 통과 · 깨진 줄은 빼고 경고한다. 모든 세션에서 상태 · 잠금 없이 잠금 앞에서 판정하고 끝낸다. 홈 · 편 홈 · 메일 정규식은 정본
      scripts/leak_rules.py 의 사본이다(check_rule_copies.py guard-egress 가 대조한다).
  보호 경로 F-024 — env FZ_GUARD_PROTECTED(os.pathsep 구분) · <상태 폴더>/protected(줄마다 경로 · # 주석) 가 있으면 그 아래에서
      도는 Bash(cwd · `git -C` · 경로 인자)와 대상을 모르는 Bash(못 읽는 명령 · 확장이 든 cd · pushd · git -C 대상)를 ask 한다
      (거부 아님 · 사유 표시 · P4 deny 를 덮지 않는다). 기본은 비어 있어 아무 일도 하지 않는다 · 상태 파일을 열지 않는다.
  T-pitfall F-610 · F-654 · F-673 · F-727 · F-735 · F-772 · F-782 — 적어 둔 셸 함정 꼴이 든 Bash 에 경고한다(systemMessage · prompt · 꼴마다 1회):
      근거 명령(grep 류 · rg · find · git grep) 뒤 칸의 `| head` · 지금 아무것도 맞추지 않거나 펼침을 품은 따옴표 밖 글롭(zsh 는 무매칭이면
      명령 전체를 끊는다) · 서브셸 밖 `cd X &&`(세션 작업 폴더가 바뀐다 · 호출마다 폴더가 되돌아가는 하위 에이전트에는 내지 않는다) 등. 막는 꼴의 정본은 PITFALL_STOP 이다 — 결과가
      정해진 실패는 그 명령의 첫 호출만, 저장소 명령의 zsh 수식어는 늘 막는다. 꼴 판정(pitfall_hits)은 상태 · 잠금 없이 읽기 Bash 조기 반환 앞에서
      돌고, 맞은 명령만 끄기 판정 · 잠금 · 상태 경로로 간다. 끄기 이름은 T-PITFALL 이다.
      못 읽는 명령은 판정 불가 = 경고 없이 통과다.
  THREADS F-1182 · F-1249 — 피어 리뷰 작업 폴더에서 Lead 발견이 아직 없을 때 팀원 스레드 본문을 여는 Read · Grep · Bash 를 deny 한다.
      상태 · 잠금 없이 잠금 앞에서 판정한다(threads_opened_early). 못 푸는 경로 · 못 읽는 명령은 통과다.

상태 정리(F-564) — UserPromptSubmit 마다 마지막 기록이 STALE_DAYS 지난 다른 세션의 상태 · 잠금을 지운다(사건 1회에 최대 PRUNE_MAX).

사건은 훅 입력에서 상태로 기록한다 — ⛔ transcript 는 비동기로 기록돼 현재 사건이 아직 없을 수 있다(공식 훅 문서).
transcript 에서는 굳은 사실 하나만 읽는다: 첫 줄들의 entrypoint(cli=interactive · sdk-cli=headless · 그 밖=불명).

상태   ${FZ_RUN_STATE:-~/.fz/runs}/fz-guard/<session_id>.json — 세션별 잠금(<session_id>.lock · fcntl.flock)으로
       읽기 · 병합 · 판정 · 저장을 직렬화하고 mkstemp + os.replace 로 원자 교체한다. 플러그인 폴더 안이면 쓰지 않는다
끄기   env FZ_GUARD_DISABLE=P4,AG,FR,GP,CW,LG,WF,EX,T-PITFALL,THREADS|all · 파일 플래그 <상태 폴더>/disable(내용 = 규칙 목록 · 비면 all) — 매 실행 확인
실패   ⛔ 입력 · 의존성 · 잠금 · 상태 오류는 전부 exit 0 · 결정 없음(fail-open). 진단은 stderr `fz-guard diag:` 로만 낸다

모드
  (인자 없음)                훅 — stdin JSON 하나 → stdout 결정 JSON(없으면 빈 출력) · exit 0
  --self-test                합성 입력 케이스마다 `PASS <case>` 줄
  --check-allowlist FILE     native-agents.md 채택 표 == ALLOW_AGENTS · Lead 직접 표 == LEAD_DIRECT_AGENTS 인가
                             (0 일치 · 1 불일치 — Lead 직접 표 없음 포함 · 2 채택 표 없음)
  --make-synthetic BYTES OUT --with-marker|--no-marker   큰 transcript 합성(첫 줄들에 entrypoint 를 둘지)
  --bench FILE               entrypoint 판정 소요 — `mode=<…> elapsed_ms=<n>`
"""
from __future__ import annotations

import argparse
import collections
import contextlib
import fcntl
import fnmatch
import glob
import hashlib
import importlib.util
import io
import itertools
import json
import os
import pathlib
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.parse

try:                                               # 공용 토크나이저(F-458) — 설치본은 이 폴더의 사본을 읽는다(-I 로 돌아도)
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import shell_tokens
    from command_reads import EXPANSION, PLUGIN_READ, READ
    from shell_tokens import _SCOPE_LEAD, _deep, write_sites   # 쓰기 자리 판독 — 종료 훅과 같은 코드
except Exception:                                   # noqa: BLE001 — 권한 · 구문 오류도 같다(ImportError 만 잡으면 훅이 죽는다)
    PLUGIN_READ, write_sites = {}, lambda *a, **k: None   # 막는 까닭 글과 판독이 이름을 찾는다 — 부재에서 훅이 죽지 않게 한다
    shell_tokens = None                            # 판정은 보수 쪽(쓰기 대상 미상 · GPT 호출 아님)으로 끝난다 — 정규식으로 돌아가지 않는다

HERE = pathlib.Path(__file__).resolve().parent
PLUGIN_ROOT = HERE.parent
RULES = ("P4", "AG", "FR", "GP", "CW", "LG", "WF", "EX", "T-PITFALL", "THREADS")
WRITE_EXACT = {"Write", "Edit", "MultiEdit", "NotebookEdit"}
SERENA_WRITE = re.compile(r"^mcp__.*serena__(replace_symbol_body|insert_after_symbol|insert_before_symbol|replace_content|"
                          r"replace_in_files|rename_symbol|safe_delete_symbol)$")
# 서버 이름은 사용자가 등록한 이름이라(xcode · Xcode · plugin_<이름>_<서버> …) 묻지 않고 도구 이름으로 판정한다.
#   hooks.json 두 matcher 도 같은 꼴이다 — 가변 자리는 `.*` 만 쓴다(scripts/check_rule_copies.py `_expand` 가 펼친다)
XCODE_WRITE = re.compile(r"^mcp__.*__Xcode(Write|Update|MV|RM|MakeDir)$")
AGENT_TOOLS = {"Agent", "Task"}
# modules/native-agents.md 채택 표와 같아야 한다 — `--check-allowlist` 가 대조한다(health-check 5.2)
ALLOW_AGENTS = {"pr-review-toolkit:silent-failure-hunter", "pr-review-toolkit:type-design-analyzer", "pr-review-toolkit:code-simplifier"}
# 스킬이 Lead 에게 Agent 도구로 직접 띄우라고 적은 읽기 전용 fz 에이전트(정의의 tools: 에 쓰기 도구가 없다) —
#   modules/native-agents.md 「Lead 가 직접 띄우는 fz 에이전트」 표와 같아야 한다(`--check-allowlist` 가 대조한다)
LEAD_DIRECT_AGENTS = {"fz:review-correctness", "fz:arch-lens", "fz:plan-structure"}
PHASE4_HEADER = "Phase 4"
NOT_APPROVAL = re.compile(r"커스텀|취소|거절|중단|cancel|reject|abort", re.I)
# F-565 — F-ID 는 그 자체로 교훈 기록이다. fz 이름(fz-findings 포함)만 든 본문은 교훈 단서어가 함께 있어야 교훈이다 — 스킬 이름 ·
#   경로를 적은 토픽 파일마다 Stop 을 1회 막던 오탐을 줄인다. ponytail: 단서어 없이 적은 fz 교훈은 놓친다(1회 알림 상실) — 놓친 사례가
#   나오면 그 낱말을 LESSON_CUE 에 더한다(F-518 원래 사례 '교훈 · 미뤘다' 는 셀이 지킨다)
FINDING_ID = re.compile(r"F-\d{3,}")
FZ_NAME = re.compile(r"fz-")
LESSON_CUE = re.compile(r"교훈|놓[쳤친치]|결함|실패|오탐|누락|회귀|버그|틀렸|잘못|빠뜨|미뤘|lesson|missed|defect|regress|bug", re.I)
LINK_OR_CODE = re.compile(r"\[[^\]\n]*\]\([^)\n]*\)|`[^`\n]*`")   # F-565 — 링크 · 백틱 안의 스킬 이름은 교훈이 아니다
# modules/context-artifacts.md Work Dir Resolution — 같은 날 다른 작업은 NOTASK-날짜 뒤에 짧은 이름을 붙인다(빈 접미 · 하이픈 머리는 아니다)
WORKDIR_NAME = re.compile(r"^(?:[A-Z]{2,6}-\d{2,5}|NOTASK-\d{8}(?:-[A-Za-z0-9][A-Za-z0-9._-]{0,63})?)$")
REVIEW_SKILLS = {"fz-review", "fz:fz-review"}
PEER_SKILLS = {"fz-peer-review", "fz:fz-peer-review"}   # F-708 면제 — 기존 스레드 대비 독립 발견은 렌더러 표(F-643)가 잰다
REVIEW_SKILL_FILE = re.compile(r"(^|/)skills/fz-review/SKILL\.md$")   # F-094 — /fz 안에서 Read 로 도는 fz-review
PEER_SKILL_FILE = re.compile(r"(^|/)skills/fz-peer-review/SKILL\.md$")   # F-708 면제 — /fz 안에서 Read 로 도는 fz-peer-review(리뷰 M4)
GPT_MARK = re.compile(r"\[외부:\s*GPT\]|\[GPT 미사용")
UNRESOLVED = re.compile(r"[*?\[{~]")                # 글롭 · 중괄호 · 물결 — 셸이 바꾸는 꼴은 경로로 읽지 않는다
QUIET = {"/dev/null", "/dev/stdout", "/dev/stderr", "/dev/tty"}
MEMORY_PATH = re.compile(r"(^|/)\.claude/projects/[^/]+/memory/[^/]+\.md$")
ENTRY_NAME = re.compile(r"^F-\d{3,}[a-z]?[^/]*\.md$")
COMMAND_NAME = re.compile(r"^\s*<command-name>\s*(\S+?)\s*</command-name>")
PATH_KEYS = ("file_path", "notebook_path", "relative_path", "path", "filePath", "sourcePath", "destinationPath")
TEXT_KEYS = ("content", "new_string", "new_source", "body", "repl", "new_content")
PREFIX_BYTES, PREFIX_LINES = 4 << 20, 400        # ⛔ 하드 캡 — 큰 transcript 를 끝까지 읽지 않는다(entrypoint 가 없어도)
LOCK_TIMEOUT = 3.0
KEEP_PROMPTS = 64
STALE_DAYS, PRUNE_MAX = 7, 200                    # F-564 — 이 날수보다 오래 기록이 없는 세션 상태를 지운다
LONG_ANSWER = 1500                                # F-451 — 승인을 묻기 전 답이 이 글자 수 이상이면 경고
ENTRY_SCAN = 5000                                 # F-518 — Stop 이 entries/ 에서 보는 이름 수 상한(훅 시간 제한 10초)
MTIME_SLACK = 1.0                                 # F-518 — 초 단위로 잘리는 파일 시각을 턴 시작과 견줄 때의 여유(초)

WARN_UNDECIDED = "FZ-GUARD-WARN P4-UNDECIDED"
WARN_INCOMPLETE = "FZ-GUARD-WARN STATE-INCOMPLETE"
WARN_LONG = "FZ-GUARD-WARN P4-LONG-ANSWER"
WARN_PITFALL = "FZ-GUARD-WARN T-PITFALL"
PITFALL_EVIDENCE = frozenset(("grep", "egrep", "fgrep", "rg", "ag", "ack", "find"))   # 근거를 찾는 명령 — `git grep` 은 하위 명령으로 본다
PITFALL_GLOB = re.compile(r"[*?\[]")
GLOB_DIRS = 1000                                   # `**/` 를 잴 때 여는 폴더 수 상한 — 넘으면 재지 못한 것으로 둔다
HEREDOC_MAX = 64                                   # 원문의 `<<` 가 이보다 많으면 heredoc 을 걷지 않는다 — 끝 표지 없는 `<<` 마다 끝까지 훑어 제곱이 된다
DECLARE = frozenset(("export", "local", "readonly", "typeset", "declare"))   # 인자 `이름=값` 이 대입이다 — zsh 는 그 값의 글롭을 펴지 않는다
ZSH_SPLIT = re.compile(r"sh_?word_?split|\bemulate\s|\bset\s+-y\b", re.I)   # zsh 가 낱말을 나누게 하는 옵션 — 보이면 틀린 결과를 단정하지 않는다
# 결과가 정해진 실패를 막는 법 — once = 처음 한 번(같은 명령을 그대로 다시 내면 통과한다 · 오탐 출구 · F-1239 · F-1234 · F-1266) ·
# always = 늘(`${이름}:` 로 언제나 고칠 수 있다 · F-1172). 여기 없는 꼴은 알리기만 한다
PITFALL_STOP = {"glob-none": "once", "py-long-utf8": "once", "var-nonascii": "once", "zsh-nosplit-sure": "once", "zsh-modifier-repo": "always"}
COUNTED = re.compile(r"\bwc\s+-l\b|\bgrep\s+(?:-\S+\s+)*-[A-Za-z]*c\b|--count\b")   # F-1181 — 같은 명령이 개수를 함께 낸다
FG_LIMIT = 600_000                                 # Bash 전경 상한(ms) — 넘으면 백그라운드로 넘어가기까지 턴이 묶인다(F-1153)
WAIT_TOTAL, WAIT_FOR = 60, 5                       # 전경 기다림(초) — sleep 을 합친 값 · for 반복 안의 한 번(F-1403)
FG_QUICK = ("--preflight", "--select-only", "--help")   # health-check.sh 의 짧은 모드
# gate_check.py 의 CHECK 를 돌리지 않는(또는 고른 게이트만 도는) 모드 — 여기 없는 옵션(--reverify · --budget …)은 원장 전체를 돈다
GATE_QUICK = ("--only", "--status", "--confirm", "--set-state", "--from-plan", "--discover", "--cross-session", "--oracle-fields", "--finalize",
              "--verdict-check", "--affected-by", "--verify-scope", "--criterion-drift", "--scenario-check", "--help", "-h")
PITFALL_TEXT = {   # 꼴 → 경고 한 마디(%s = 그 명령의 근거 낱말) — 처방은 Coverage Gate 5항 · F-673 · F-654 와 같다
    "head": "`%s … | head` 는 근거 목록을 잘라 전수로 읽힌다 — 자르지 말고 개수(`wc -l`)를 먼저 본다(F-727 ②)",
    "glob": "글롭 `%s` 가 맞출 파일이 없을 수 있다 — zsh 는 무매칭이면 명령 전체를 끊는다 · 있을지 모르는 경로는 `find … -name` 으로 찾는다(F-673 · F-727 ③)",
    "glob-none": "글롭 `%s` 가 지금 맞추는 파일이 없다 — zsh 는 명령 전체를 끊어 0건처럼 보인다 · 경로를 고치거나 `find … -name` 으로 찾고, 옵션 값이면 따옴표로 감싼다(F-1062 · F-1239)",
    "zsh-nosplit-sure": "zsh 는 공백 든 `%s` 를 한 인자로 넘긴다 — 목록은 배열 `L=(a b)` 나 `${=L}` 로 쓴다(F-1234)",
    "zsh-modifier-repo": "zsh 가 `%s` 의 `:글자` 를 수식어로 풀어 저장소 명령의 인자가 깨진다 — `${이름}:` 로 감싼다(F-1172)",
    "fg-long": "%s 를 전경으로 띄우면 최대 10분 턴이 묶인다 — `run_in_background: true` 로 띄우고 예상 소요와 제한 값을 알린다(F-1153)",
    "fg-wait": "%s 로 전경에서 기다리는 동안 아무 일도 하지 못한다 — 기다릴 명령을 `run_in_background: true` 로 띄우면 끝날 때 알림이 온다 · 그동안 다음 일을 하고 결과는 알림 뒤에 읽는다(F-1403)",
    "cd": "`%s &&` 는 세션 작업 폴더를 바꾼다 — 절대 경로 · 도구의 폴더 인자(`git -C`) · `( cd … && … )` 로 쓴다(F-610 · F-654)",
    "shared-rm": "`rm … %s` 는 공용 임시 폴더를 글롭으로 지운다 — 다른 세션이 쓰는 같은 이름 폴더까지 지운다 · 내가 만든 경로(mktemp 가 돌려준 값)만 지우고, GPT 격리 폴더는 `gpt_independent.sh cleanup --iso <폴더>` 로 지운다(F-640)",
    "tracked-census": "`%s` 의 개수 · 파일 목록은 추적 파일만 센다 — 커밋하지 않은 새 파일이 있는 트리면 `--untracked` 를 붙이고, 수를 알릴 때 센 집합(추적만 · 미추적 포함)을 함께 적는다(F-611)",
    "subscript": "zsh 는 `%s[` 를 배열 첨자로 읽는다(`\"$f[^0-9]\"` → bad math expression · 0건처럼 보인다) — 변수 뒤에 글자를 붙일 때는 `${…}` 로 감싼다(F-745 ①)",
    "zsh-modifier": "zsh 는 `%s` 를 변수 수식어로 푼다(`\"$SHA:refs/…\"` 의 `:r` = 확장자 떼기 → refspec 이 깨진다) — 변수 뒤에 `:` 를 붙일 때는 `${…}` 로 감싼다(F-772)",
    "zsh-cond-alt": "zsh 는 따옴표 없는 대체어 `%s` 를 낱말로 나누지 않는다(`${X:+--flag \"$X\"}` 가 `--flag <값>` 한 인자로 넘어가 argparse 가 거부한다) — "
                    "플래그와 값을 `${X:+--flag} ${X:+\"$X\"}` 처럼 따로 쓴다(F-1096)",
    "zsh-nosplit": "zsh 는 따옴표 없는 `%s` 도 낱말로 나누지 않는다(`for a in $L` 가 한 번만 돌고 · `$G --opt` 가 exit 127) — 목록은 배열 · `${=L}` 로, 명령은 함수 · `bash -c` 로 쓴다(F-735)",
    "py-long-utf8": "`%s` 소스에 1000바이트가 넘는 비 ASCII 줄이 있는데 coding 선언이 없다 — 이 python 은 그 줄을 읽다 멀티바이트를 갈라 `SyntaxError: Non-UTF-8 code` 를 낸다(파일 · `-X utf8` 도 같다) · 첫 줄에 `# -*- coding: utf-8 -*-` 를 둔다(F-791 ②)",
    "silent-count": "`%s … 2>/dev/null` 을 개수로만 읽으면 실패(없는 경로 · 문법 오류 · 권한)도 0건으로 읽힌다 — `; echo rc=$?` 로 exit 를 함께 찍거나 있다고 아는 대조 하나를 같은 명령으로 센다(F-799)",
    "uniq-locale": "`%s` 는 macOS 기본 로캘에서 서로 다른 한글을 같다고 본다 — 한글 · CJK 를 세거나 중복을 지우거나 awk 의 == · != 로 견줄 때는 `LC_ALL=C` 를 앞에 붙인다(F-821 · F-389)",
    "var-nonascii": "`%s` — 변수 바로 뒤에 한글이 붙어 있다. zsh 는 한글까지 이름으로 읽어 빈 값을, bash 3.2 는 첫 바이트를 먹어 깨진 글자를 낸다 — `${이름}` 으로 감싼다(F-857)",
    "cache-root": "`%s` — 플러그인 루트를 설치 캐시 글롭으로 정했다. 캐시는 세션이 실제로 읽는 판보다 낡을 수 있다(F-855: 캐시 0.57.0 · 저장소 0.61.0) — 스킬 주입 헤더 `Base directory for this skill:` 의 `../..` 를 루트로 쓴다",
    "meta-dump": "`%s` — 시뮬레이터 도구 출력 사전을 통째로 출력한다. udid · 경로 · 계정 원문이 그대로 나간다 — 구조는 키 이름 · 값의 타입 · 길이만 내고, 값은 허용 키를 이름으로 골라(`d['키']` · `d.get('키')`) 낸다(F-942)",
    "subst-rc": "`%s` — 같은 명령에서 명령 치환 뒤에 온 `$?` 는 앞 명령이 아니라 그 치환의 종료 코드다(실패가 0 으로 찍힌다) — `rc=$?` 를 먼저 받고 `$rc` 를 쓴다(F-1392)",
    "runner-tail": "`%s … | tail` 은 러너 판정을 끝 줄에 맡긴다 — 파이프 끝 exit 가 러너 실패를 가리고 끝 줄은 다른 셀의 PASS 일 수 있다 · 출력은 파일로 받고 rc 와 FAIL 수로 판정한다(F-782)",
}
# F-942 — 시뮬레이터 도구(명령 어디든) · 그 출력을 받는 파이썬(`-c` · heredoc)의 print 가 사전을 통째로 낸다
SIM_TOOL = re.compile(r"(?:^|[\s;&|(/'\"\[,])(?:axe|simctl|devicectl|lldb)\b")
# F-857 — 작은따옴표 밖 `$이름` 바로 뒤 비 ASCII(2026-12-10 실측: zsh 는 `"$v한글"` 을 빈 값 · bash 3.2 는 깨진 바이트로 낸다)
VAR_NONASCII = re.compile(r"(?<!\\)\$[A-Za-z_][A-Za-z0-9_]*[^\x00-\x7f]")
SH_CODE = re.compile(r'(?:[^"#]+|"(?:[^"\\]|\\.)*"|"|(?<=\S)#)*')   # 셸 한 줄에서 주석 앞까지 — 큰따옴표 안 `#` 는 주석이 아니다
# F-791 ② — coding 선언 · 1000바이트 넘는 비 ASCII 줄(3.9.6 실측: 848바이트 통과 · 1028바이트 SyntaxError)
CODING_DECL = re.compile(r"coding[:=]\s*[-\w.]+")
PY_LONG_LINE = 1000
PY_LONG_SEEN: dict = {}   # python 이름 → 긴 한글 줄을 못 읽는가(`_py_long_fails` 가 한 번만 잰다)
# F-799 — 근거 명령의 stderr 를 버리고 개수만 읽는 꼴(`… 2>/dev/null | wc -l` · `grep -c … 2>/dev/null`) · exit 를 함께 찍으면 조용하다
SILENT_COUNT = re.compile(r"\b(grep|egrep|fgrep|rg|find)\b[^|;&\n]*2>\s*/dev/null[^;&\n]*\|\s*wc\s+-l"
                          r"|\b(grep|egrep|fgrep|rg)\s(?:[^|;&\n]*\s)?-[A-Za-z]*c[A-Za-z]*\s[^|;&\n]*2>\s*/dev/null")
RC_SEEN = re.compile(r"\$\?|pipestatus|PIPESTATUS|\brc=")
C_LOCALE = re.compile(r"\bLC_(?:ALL|COLLATE)=C\b")
AWK_NONASCII_CMP = re.compile(r'[!=]=\s*"[^"\n]*[^\x00-\x7f]|"[^"\n]*[^\x00-\x7f][^"\n]*"\s*[!=]=')   # 한글이 연산자 어느 쪽에 있어도 같은 함정이다
# F-855 — 플러그인 루트 변수에 설치 캐시 경로를 넣는 꼴(글롭 · ls 로 판을 고른다)
CACHE_ROOT = re.compile(r"\b(?:FZ_)?PLUGIN_ROOT=[^;&|\n]*plugins/cache/[^;&|\s)\"']*\*")
SHARED_TMP = re.compile(r"""^["']?(?:/tmp/|/private/tmp/|/var/folders/|\$\{?TMPDIR\}?/?)""")   # F-640 — 여러 세션이 함께 쓰는 임시 폴더
# F-745 ① — 작은따옴표 밖 `$이름[` (중괄호 없는 변수 바로 뒤 `[`) — zsh 배열 첨자. `${이름}[` · `${a[1]}` · `$((…))` 는 걸리지 않는다
ZSH_SUBSCRIPT = re.compile(r"(?<!\\)\$[A-Za-z_][A-Za-z0-9_]*\[")
# F-772 — 작은따옴표 밖 `$이름:` 바로 뒤 글자가 zsh 수식어(h t r e l u q Q a A c P x s S)면 zsh 가 수식어로 푼다. `${이름}:` · `$이름:/` · `$이름:8080` 은 걸리지 않는다
ZSH_MODIFIER = re.compile(r"(?<!\\)\$[A-Za-z_][A-Za-z0-9_]*:[htrelquQaAcPsgf&]")   # zsh 5.9 실측: x · S 는 적용 안 됨 · g · f · & 는 적용됨
# F-782 — 러너(fixture run.sh · --self-test) 출력을 tail 로 잘라 판정하는 꼴. 같은 명령에 pipefail · PIPESTATUS · pipestatus 가 있으면 rc 를 따로 잡은 것으로 본다
# F-735 — zsh 가 나누지 않는 자리: 명령 자리의 맨 변수(`$G --x`) · `set -- $a` · `for x in $L`(목록이 맨 변수 하나). 원문 그대로(따옴표 · 중괄호 수식 없음)만 본다
ZSH_BARE_VAR = re.compile(r"\$(?:[A-Za-z_][A-Za-z0-9_]*|\{[A-Za-z_][A-Za-z0-9_]*\})")
ZSH_FOR_BARE = re.compile(r"(?:^|[;&|({\s])for\s+[A-Za-z_][A-Za-z0-9_]*\s+in\s+(\$(?:[A-Za-z_][A-Za-z0-9_]*|\{[A-Za-z_][A-Za-z0-9_]*\}))\s*(?:;|\n|do\b)")
PIPEFAIL_SET = re.compile(r"\bset\s+(?:-\w+\s+)*-o\s+pipefail\b|\bsetopt\s+pipe_?fail\b", re.I)   # runner-tail — tail 앞에서만 센다
PIPESTATUS_READ = re.compile(r"pipestatus|PIPESTATUS")                                                  # runner-tail — tail 뒤에서만 센다
P4_DENY = ("fz-guard P4 (F-368): this session ran /fz and the Phase 4 approval has not been given. Show the pipeline and ask "
           "the user with AskUserQuestion (header 'Phase 4') before writing files or starting a Workflow. Writes to the "
           "fz-findings registry entries/ are allowed. Plugin scripts allowed before approval, each as its own Bash call: %s. "
           "Autonomous runs start the CLI with FZ_AUTONOMY=autonomous.")
P4_STOP = ("fz-guard P4 (F-368): /fz ran in this session but the turn is ending without the Phase 4 approval. Ask the user "
           "with AskUserQuestion (header 'Phase 4' - options = the pipeline choices) before going on.")
FR_STOP = ("fz-guard FR (F-518): this turn wrote an fz lesson to a memory file but wrote no registry entry "
           "(fz-findings/entries/F-*.md). Record the finding in the registry this turn, or state in the reply why it is not one.")
PC_STOP = ("fz-guard FR (F-708): this fz turn read PR comments or reviews but wrote no registry entry (fz-findings/entries/F-*.md). "
           "A comment you judged correct that your own checks missed is a finding - record it this turn, or write the line "
           "'finding 해당 없음 — <reason>' in the reply.")
# F-708 — PR 코멘트 · 리뷰를 읽는 명령 · 도구(읽기만 — 같은 경로의 게시(-X POST · --input · 필드)는 pr_comment_reads 가 뺀다)
PR_COMMENTS = re.compile(r"\bgh\b[^|;&\n]*?\b(?:api\b[^|;&\n]*?(?:pulls|issues)/\d+/(?:comments|reviews)\b"
                         r"|pr\s+view\b[^|;&\n]*(?:--comments\b|--json\b[^|;&\n]*\b(?:comments|reviews)\b))")   # 1차 거르기 — 판정은 pr_comment_reads
LG_STOP = ("fz-guard LG (F-860): the settings language is %s but this reply is %d%% Korean (%d letters outside code, URLs and "
           "paths). Write the reply again in the settings language. Disable: FZ_GUARD_DISABLE=LG.")
LG_MIN, LG_RATIO = 200, 0.30                       # F-860 — 잰 글자 수 하한 · 한글 비율 하한(엔트리 출구의 30%)
LG_KOREAN = frozenset(("korean", "한국어"))
LG_STRIP = re.compile(r"```.*?```|`[^`\n]*`|https?://\S+|(?<!\S)\S*/\S*", re.S)   # 코드 블록 · 인라인 코드 · URL · 경로(/ 든 낱말)
EN_REQUEST = re.compile(r"영어로|영문으로|\bin english\b", re.I)                   # 이번 입력이 영어 답을 명시
CW_DENY = ("fz-guard CW (F-1030): the check `%s` is joined to the outward write `%s` with ';', a newline or '||' - the write still "
           "runs when the check fails. Chain them as `check && write`, end the check with `|| exit 1`, or put `set -e` before a plain "
           "check. Disable: FZ_GUARD_DISABLE=CW.")
CW_OPEN, CW_CLOSE = frozenset(("if", "while", "until", "for", "select", "case")), frozenset(("fi", "done", "esac"))
CW_COND = frozenset(("if", "elif", "while", "until"))
CW_JOIN = frozenset(("&&", "||", "|", "|&"))
PR_COMMENT_TOOLS = re.compile(r"^mcp__.*github.*__get_pull_request_(?:comments|reviews)$")
NO_FINDING = re.compile(r"finding\s*해당\s*없음")


def peer_prs(st: dict, sid: str, text) -> None:
    """피어 리뷰 명령 인자(`/fz-peer-review 1234` · Skill args)의 PR 번호를 지문에 미리 올린다 — 남의 PR 이라 F-708 이 묻지 않는다."""
    if not isinstance(text, str):
        return
    m = re.search(r"<command-args>(.*?)</command-args>", text, re.S)
    for n in re.findall(r"(?:^|[\s#/])(\d{1,6})(?=$|[\s,])", m.group(1) if m else text):
        fp = f"{sid}:PC:pr{n}"
        if fp not in st["fingerprints"]:
            st["fingerprints"].append(fp)


def mark_pr_comments(turn: dict, nums) -> None:
    """F-708 — 이 턴이 읽은 PR 번호를 모은다. 번호를 못 읽으면 "?" — Stop 이 (세션, PR) 마다 한 번만 묻는다(같은 PR 을 다시 읽는 턴은 묻지 않는다)."""
    have = turn.get("prComments") if isinstance(turn.get("prComments"), list) else []
    turn["prComments"] = sorted(set(have) | ({str(n) for n in nums if n} or {"?"}))
GP_STOP = ("fz-guard GP (F-094): this turn ran fz-review but this review shows no GPT review - no `gpt-call.sh review` or `validate` call and no "
           "'[외부: GPT]' or '[GPT 미사용 — <reason>]' line in the reply. Run the GPT review, or write the skip line with its reason.")
PP_ASK = "fz-guard 보호 경로(F-024): 이 명령이 보호 경로에 닿는다 — 분석 작업이 대상 시스템에서 명령을 돌리기 전에 확인한다 · "
GP_DENY = ("fz-guard GP (F-297): this write puts the retired model name into an fz plugin file outside the keep rules of "
           "scripts/check_gpt_surface.py. In fz the model is called GPT. Lines: ")
# F-1233 — WF: 상태 기록 첫 줄 머리(modules/tool-status.md 의 첫 줄 꼴) · 워커 입력의 끔 신호 줄 머리(같은 모듈 § 워커 심볼 도구)
WF_SERENA_OFF = "[Serena 미사용"
WF_OFF_LINE = "[symbol tools: off"
WF_DENY = ("fz-guard WF (F-1233): the status record of this work (evidence/tools.md) starts with '[Serena 미사용 — <reason>]' but the "
           "worker input carries no off signal - without it the worker calls Serena before it reads its context. Append the line "
           "'[symbol tools: off — <reason>]' to the end of the contextPath file or of the prompt argument, then start the Workflow "
           "again (rule: modules/tool-status.md § 워커 심볼 도구).")
# F-1217 — EX: 바깥으로 나가는 입력(웹 가져오기 · 웹 검색 · context7 MCP). 도구 판정은 이 두 상수다(hooks.json matcher 는 거친 필터)
EX_TOOLS = {"WebFetch", "WebSearch"}
EX_MCP = re.compile(r"^mcp__(context7|plugin_context7_context7)__")
# 누수 규칙 정본(scripts/leak_rules.py)의 홈 경로 · 하이픈으로 편 홈 · 메일 정규식 사본이다 — fz-guard 는 따로 설치되는 플러그인이라 정본을
#   부르지 못한다. 원문 · 플래그는 정본과 글자 그대로다. ⛔ 정본을 고치면 여기도 고친다 — scripts/check_rule_copies.py guard-egress 가
#   이름(EX_ + 정본 이름) · 원문 · 플래그를 대조한다. ⛔ 대소문자 무시 플래그를 더하지 않는다 — 계정 자리의 부정 클래스(ASCII 밖 글자)가
#   대소문자 무시에서 `s` · `k` 도 함께 뺀다(긴 s · 켈빈 기호로 접힌다 — 그 글자가 든 계정을 놓친다). 대소문자는 EX_ROOT_CASE 가 루트 낱말만 맞춘다
EX_HOME_RE = re.compile(r"/(?:Users|home)/(?!\.[^./])"
                        r"(\.+(?=[/\s\"'<>:,;)\]`|\x80-\U0010ffff]|$)"
                        r"|[^/\s\"'<>:,;)\]`|\x80-\U0010ffff]*[^./\s\"'<>:,;)\]`|\x80-\U0010ffff])")
EX_HOME_SLUG_RE = re.compile(r"(?<![A-Za-z0-9-])-(?:Users|home)-([A-Za-z0-9._]*[A-Za-z0-9_])")
EX_MAIL_RE = re.compile(r"(?<![A-Za-z0-9._%+-])[A-Za-z0-9._%+-]+@((?:[A-Za-z0-9-]+\.)+[A-Za-z]{2,})")
EX_ROOT_CASE = re.compile(r"(?<=[/-])(users|home)(?=[/-])", re.I)   # `/USERS/` · `-HOME-` → 정본 대소문자(Users · home) — 위 두 사본 앞에서 바꾼다
EX_RULES_HOME = (".fz", "private-rules.txt")      # HOME 아래 비공개 규칙 파일 기본 자리(env FZ_NEUTRALIZE_RULES 와 함께 본다)
EX_SCAN = 1 << 20                                  # 한 입력에서 보는 글자 수 상한 — 훅 시간 제한(10초) 안에 끝나게
EX_DECODE = 3                                      # %-풀기 겹 수 상한(두 겹 인코딩 `%252F` 까지 푼다)
EX_DENY = ("fz-guard EX (F-1217): this %s input carries %s. Outbound tools send their input to a third party, so take those values "
           "out (or write a placeholder) and call again. The values are not shown here.")
EX_ASK = "fz-guard EX(F-1217): 이 %s 입력이 비공개 규칙 %d개에 맞는다 — 회사 · 제품 이름을 바깥으로 보내는지 확인한다(규칙 원문 · 맞은 값은 싣지 않는다)"
WARN_EX_RULES = "FZ-GUARD-WARN EX-RULES"
EX_GIT_TIMEOUT = 3


class LockTimeout(Exception):
    pass


# ── 판정 재료 ──────────────────────────────────────────────────────
def write_tool(name: str) -> bool:
    return name in WRITE_EXACT or bool(SERENA_WRITE.match(name)) or bool(XCODE_WRITE.match(name))


def p4_tool(name: str) -> bool:
    return write_tool(name) or name == "Workflow"


def wf_off_check(ti: dict):
    """WF(F-1233) — 끔 신호 없는 Workflow 인가. True = deny 대상(부르는 쪽이 decision("deny", WF_DENY) 로 감싼다) · 통과면 None.
    상태 · 잠금 · fz 세션 표지를 보지 않는 무상태 판정이라 run() 이 잠금 앞(CW 와 같은 자리 · handle 의 P4 보다 먼저)에서 부른다.
    작업 폴더 = scriptPath(절대 경로)의 실경로 폴더(modules/workflow-contract.md 0단계 사본 자리) · 상태 기록 = 그 폴더 evidence/tools.md 첫 줄.
    끔 신호 = args 직렬화 · args.contextPath 파일 본문의 WF_OFF_LINE 중 하나.
    scriptPath 없음(name 호출) · 상대 경로 · 기록 없음 · 첫 줄이 미사용이 아님 → None. ⛔ 읽기 오류도 None 이다(진단 없음 · 훅은 세션을 막지 않는다).
    ⛔ 인자 이름만으로는 통과시키지 않는다 — 그 인자를 읽는 워크플로가 없으면 워커는 끔 신호를 못 받는다."""
    try:
        script = ti.get("scriptPath")
        if not isinstance(script, str) or not os.path.isabs(script):
            return None
        with open(os.path.join(os.path.dirname(os.path.realpath(script)), "evidence", "tools.md"), encoding="utf-8") as f:
            if not f.readline().startswith(WF_SERENA_OFF):
                return None
        args = ti.get("args")
        if WF_OFF_LINE in json.dumps(args, ensure_ascii=False):
            return None
        ctx = args.get("contextPath") if isinstance(args, dict) else None
        if isinstance(ctx, str) and ctx:
            with open(ctx, encoding="utf-8") as f:
                if WF_OFF_LINE in f.read():
                    return None
        return True
    except Exception:                              # noqa: BLE001 — 기록 없음 · 읽기 오류 · 모르는 꼴은 통과(fail-open · 진단 없음)
        return None


def egress_tool(name) -> bool:
    """EX(F-1217) 대상 — 바깥으로 입력을 보내는 도구(웹 가져오기 · 웹 검색 · context7 MCP 두 이름공간)."""
    return isinstance(name, str) and (name in EX_TOOLS or bool(EX_MCP.match(name)))


def _ex_strings(ti) -> list:
    """tool_input 의 글자 값 전부(중첩 사전 · 목록 포함 · 키는 보지 않는다). 합쳐 EX_SCAN 자까지만 본다."""
    out, stack, left = [], [ti], EX_SCAN
    while stack and left > 0:
        v = stack.pop()
        if isinstance(v, str):
            out.append(v[:left])
            left -= len(v)
        elif isinstance(v, dict):
            stack.extend(v.values())
        elif isinstance(v, (list, tuple)):
            stack.extend(v)
    return out


def _ex_forms(s: str) -> set:
    """판정할 꼴 — 원문 · %-풀기 · 쿼리 `+` 풀기(겹마다 둘 다 · EX_DECODE 겹까지). `+` 를 공백으로 바꾸지 않은 꼴도 남긴다(메일의 `+`)."""
    forms, edge = {s}, {s}
    for _ in range(EX_DECODE):
        nxt = set()
        for f in edge:
            if "%" in f or "+" in f:
                nxt |= {urllib.parse.unquote(f), urllib.parse.unquote_plus(f)}
        edge = nxt - forms
        if not edge:
            break
        forms |= edge
    return forms


def _ex_homes(env) -> list:
    """홈 경로 꼴(소문자 · 끝 `/` 없음) — $HOME 값 · `~` 가 기대는 계정 DB 홈(pwd) · 그 둘의 실경로(/var ↔ /private/var).
    마디가 둘 미만인 값(`/` · `/root`)은 사람을 드러내지 않고 흔한 경로와 겹쳐 뺀다."""
    raw = [env.get("HOME") or ""]
    try:
        import pwd
        raw.append(pwd.getpwuid(os.getuid()).pw_dir)
    except Exception:                              # noqa: BLE001 — 계정 DB 가 없는 환경은 $HOME 만 본다
        pass
    out = []
    for h in raw:
        for q in ((h, os.path.realpath(h)) if h else ()):
            q = q.rstrip("/").lower()
            if q.count("/") >= 2 and q not in out:
                out.append(q)
    return out


def _ex_accounts(homes) -> set:
    """계정 낱말(소문자) — 홈 꼴의 끝 마디 · 로그인 이름. 경로 맥락(`/Users/<계정>` · `-Users-<계정>`)에서만 본다 — 낱말 하나만으로는 막지 않는다."""
    names = {h.rsplit("/", 1)[-1] for h in homes}
    try:
        import pwd
        names.add(pwd.getpwuid(os.getuid()).pw_name.lower())
    except Exception:                              # noqa: BLE001 — 계정 DB 가 없는 환경은 홈 끝 마디만 계정 낱말로 본다
        pass
    return {n for n in names if len(n) >= 2 and n not in ("home", "users")}


def _ex_mail(env) -> tuple:
    """(git 전역 메일(소문자), 못 읽은 까닭) — `git config --global` 을 훅 env 로 부른다(HOME · XDG · GIT_CONFIG_GLOBAL 을 git 이 푼다).
    설정에 메일이 없으면(git 이 1 로 끝난다) 둘 다 빈 글자다 — 견줄 것이 없는 것은 못 읽은 것이 아니다(F-1434)."""
    try:
        r = subprocess.run(["git", "config", "--global", "--get", "user.email"], capture_output=True, text=True, timeout=EX_GIT_TIMEOUT,
                           env=dict(env), stdin=subprocess.DEVNULL)
    except Exception as err:                       # noqa: BLE001 — git 없음 · 시간 초과는 메일 판정만 건너뛴다
        return "", f"git 전역 메일을 읽지 못했다({type(err).__name__})"
    mail = r.stdout.strip().lower() if r.returncode == 0 else ""
    return mail if "@" in mail else "", "" if r.returncode in (0, 1) else f"git 전역 메일을 읽지 못했다(git exit {r.returncode})"


def _ex_rules(env, cwd) -> tuple:
    """(비공개 규칙 목록, 경고 목록). 자리 = env FZ_NEUTRALIZE_RULES(상대 경로는 훅 cwd 기준 · `~` 는 $HOME) · $HOME/.fz/private-rules.txt.
    꼴은 정본 leak_rules.load_rules 와 같다 — 한 줄 한 정규식 · 빈 줄 · `#` 줄 건너뜀 · BOM · 줄 끝 공백 · 탭 걷기.
    없는 파일은 건너뛴다. 못 읽는 파일 · 정규식 오류 줄은 빼고 경고한다(경고에 경로 · 규칙 원문을 싣지 않는다 — 자리 이름 · 줄 번호 · 오류 종류만)."""
    home = env.get("HOME") or ""
    spots = []
    e = env.get("FZ_NEUTRALIZE_RULES") or ""
    if e:
        e = home + e[1:] if e.startswith("~/") and home else e
        if not os.path.isabs(e):
            e = os.path.join(cwd, e) if isinstance(cwd, str) and os.path.isabs(cwd) else ""
        spots.append(("FZ_NEUTRALIZE_RULES", e))
    if home:
        spots.append(("~/" + "/".join(EX_RULES_HOME), os.path.join(home, *EX_RULES_HOME)))
    rules, warns, seen = [], [], set()
    for label, p in spots:
        if not p or p in seen or not os.path.exists(p):
            continue
        seen.add(p)
        try:
            with open(p, encoding="utf-8-sig") as fh:
                lines = fh.read().split("\n")
        except (OSError, UnicodeDecodeError) as err:
            warns.append(f"{label} 파일을 읽지 못했다({type(err).__name__})")
            continue
        for n, ln in enumerate(lines, 1):
            if not ln.strip() or ln.lstrip().startswith("#"):
                continue
            try:
                rules.append(re.compile(ln.rstrip(" \t")))
            except re.error as err:
                warns.append(f"{label} {n}번째 줄 정규식 오류({err.msg})")
    return rules, warns


def _ex_has(low: str, needle: str, tail: str) -> bool:
    """needle 이 low 에 있고 바로 뒤가 영숫자 · tail 글자가 아닌가(`/users/a` 가 `/users/ab` 에 맞지 않게)."""
    i = low.find(needle)
    while i >= 0:
        j = i + len(needle)
        if j >= len(low) or not (low[j].isalnum() or low[j] in tail):
            return True
        i = low.find(needle, i + 1)
    return False


def egress_check(ti: dict, env, cwd, tool: str):
    """EX(F-1217) — 바깥으로 나가는 입력의 글자 값(중첩 포함)을 꼴마다(원문 · %-풀기 · `+` 풀기 · 소문자) 본다. 반환 = 결정 dict | None.
    deny: 홈 경로($HOME · pwd 홈 · 실경로) · 하이픈으로 편 홈 · 경로 맥락의 계정 낱말 · git 전역 메일 — 사유 = 종류 · 값 개수만(값은 싣지 않는다).
    ask: 비공개 규칙이 맞았다(사용자가 일부러 회사 제품을 찾을 수 있다). 규칙 파일 경고와 메일을 못 읽은 까닭은 systemMessage 로 붙인다(결정이 없어도 낸다).
    상태 · 잠금을 보지 않는다 — run() 이 잠금 앞에서 부르고 그 자리에서 끝낸다."""
    strings = _ex_strings(ti)
    rules, warns = _ex_rules(env, cwd)
    if not strings:
        return {"systemMessage": f"{WARN_EX_RULES} — " + " · ".join(warns) + " — 그 규칙 없이 판정했다"} if warns else None
    homes = _ex_homes(env)
    slugs = list(dict.fromkeys(g for h in homes for g in (h.replace("/", "-"), re.sub(r"[^a-z0-9]", "-", h))))
    accts = _ex_accounts(homes)
    forms_of = [_ex_forms(s) for s in strings]
    mail, unread = _ex_mail(env) if any("@" in f for fs in forms_of for f in fs) else ("", "")
    warns += [unread] if unread else []
    kinds, priv = {}, set()
    for fs in forms_of:
        hit = set()
        for f in fs:
            low = f.lower()
            if any(_ex_has(low, h, "._-") for h in homes):
                hit.add("the local home path")
            if any(_ex_has(low, g, "._") for g in slugs):
                hit.add("the home path slug")
            cased = EX_ROOT_CASE.sub(lambda m: "Users" if m.group(1).lower() == "users" else "home", f)
            if any(m.group(1).lower() in accts for rx in (EX_HOME_RE, EX_HOME_SLUG_RE) for m in rx.finditer(cased)):
                hit.add("the account name in a path")
            if mail and any(m.group(0).lower() == mail for m in EX_MAIL_RE.finditer(f)):
                hit.add("the git global mail")
            priv |= {i for i, rx in enumerate(rules) if rx.search(f)}
        for k in hit:
            kinds[k] = kinds.get(k, 0) + 1
    out = None
    if kinds:
        what = " · ".join(f"{k} (in {n} value{'s' if n > 1 else ''})" for k, n in sorted(kinds.items()))
        if priv:
            what += f" · {len(priv)} private rule match{'es' if len(priv) > 1 else ''}"
        out = decision("deny", EX_DENY % (tool, what))
    elif priv:
        out = decision("ask", EX_ASK % (tool, len(priv)))
    if warns:
        out = {**(out or {}), "systemMessage": f"{WARN_EX_RULES} — " + " · ".join(warns) + " — 그것 없이 판정했다"}
    return out


def egress_verdict(inp: dict, env) -> tuple:
    """EX 한 번 — (stdout, stderr). 상태 · 잠금 · 상태 폴더 쓰기 없이 끝난다(잠금 시간 초과 통과 경로를 타지 않는다).
    끄기 = 규칙 키 EX · all(끄기 플래그 판정은 다른 규칙과 같다). ⛔ 판정 오류는 결정 없이 통과(fail-open · 진단만)."""
    try:
        off, why = disabled_rules(env, state_dir(env))
        if "EX" in off:
            return "", (f"fz-guard diag: {why}" if why else "")
        ti = inp.get("tool_input") if isinstance(inp.get("tool_input"), dict) else {}
        out = egress_check(ti, env, inp.get("cwd"), inp.get("tool_name"))
    except Exception as e:                         # noqa: BLE001 — 훅은 세션을 막지 않는다
        return "", f"fz-guard diag: EX 판정 오류 {type(e).__name__} — 통과(fail-open)"
    return (json.dumps(out, ensure_ascii=False) if out else ""), ""


def autonomous(env) -> bool:
    """scripts/autonomy_decide.py normalize_mode 와 같은 정규화(strip · lower) — 표기 차이로 /fz 는 자율 · 가드는 interactive 로 갈리지 않게."""
    return (env.get("FZ_AUTONOMY") or "").strip().lower() == "autonomous"


def first_token(prompt) -> str:
    """사용자 입력의 첫 토큰. 슬래시 명령이 `<command-name>/fz</command-name>` 꼴로 와도 푼다."""
    if not isinstance(prompt, str):
        return ""
    m = COMMAND_NAME.match(prompt)
    if m:
        return m.group(1) if m.group(1).startswith("/") else "/" + m.group(1)
    parts = prompt.strip().split(None, 1)
    return parts[0] if parts else ""


def opens_window(token: str) -> bool:
    return token in ("/fz", "/fz:fz")          # ⛔ /fz-code · /fz:fz-plan 같은 직접 호출은 명시 모드라 Phase 4 를 묻지 않는다


def fz_marker(name: str) -> bool:
    name = name[1:] if name.startswith("/") else name
    return name == "fz" or name.startswith("fz-") or name.startswith("fz:")


# F-1182 · F-1249 — 피어 리뷰 작업 폴더에서 Lead 발견을 쓰기 전에 기존 스레드 본문을 여는 읽기
THREADS_FILE = "existing-threads.json"
THREADS_AFTER = ("review/lead-findings.json", "merged-prethread.json", "merged.json", "workflow-result.json", "review.json")   # 하나라도 있으면 발견이 끝났다
THREADS_FILTERS = frozenset("grep egrep fgrep rg sed awk jq".split())   # 첫 피연산자가 패턴 · 프로그램이다
THREADS_READERS = THREADS_FILTERS | frozenset("cat head tail less more nl cut sort uniq tac strings fold column diff bat python python3 node ruby perl".split())
TURN_OFF = "끄기: 파일 `${FZ_RUN_STATE:-~/.fz/runs}/fz-guard/disable` 에 `%s` 를 적는다 · CLI 를 켜기 전이면 env FZ_GUARD_DISABLE=%s"   # env 는 켤 때 값만 훅에 닿는다
THREADS_DENY = ("fz-guard: 기존 스레드 본문은 Lead 발견을 쓰고 병합한 뒤에 연다 — 먼저 보면 그 뒤의 발견을 독립 발견으로 셀 수 없다(F-1182). "
                "`review/lead-findings.json` 을 쓰고 `review_merge.py` 로 합친 다음, Curate 를 시작하며 `gather.sh --threads-only` 로 다시 받아 읽는다. " + TURN_OFF % ("THREADS", "THREADS"))


NAMES_ONLY = r"-[bBhHinoprRsvwxEFGPSUzZ]*[lcq]|--(?:files|count|quiet|silent)"


def _search_globs(words: list, rg: bool) -> tuple:
    """검색 명령의 인자에서 파일 고르는 옵션(`--include` · `--exclude` · rg `-g`)을 뺀 것 · 그 옵션이 스레드 파일을 빼는가."""
    rest, keep, drop, it = [], [], [], iter(words)
    for w in it:
        m = re.match(r"--(include|exclude|i?glob)(?:=(.*))?$" + (r"|-(g)(.*)$" if rg else ""), w)
        if not m:
            rest.append(w)
            continue
        kind = m[1] or "glob"
        v = m[2] if m[1] else m[4] or None
        v = next(it, "") if v is None else v
        out = kind == "exclude" or v.startswith("!")
        (drop if out else keep).append(fnmatch.fnmatch(THREADS_FILE, os.path.basename(v.lstrip("!"))))
    return rest, any(drop) or bool(keep) and not any(keep)


def _opened_threads(tool: str, ti: dict, cur: str) -> list:
    """이 도구 입력이 본문을 여는 스레드 파일들(실제로 있는 것만). Bash 는 내용을 내는 명령의 인자 · 입력 · heredoc 만 보고(패턴 자리는 빼고 글롭은 편다),
    변수는 같은 명령 안에서 한 번 대입한 글자 값만 푼다. 본문을 내는 검색이 `curate` 폴더를 훑는 것도 여는 것이다 — 작업 폴더 전체를 훑는 검색은 아니다.
    ⛔ 못 푸는 경로 · 못 읽는 명령은 빼고, ls · 존재 확인 · 수집 스크립트는 여는 것이 아니다."""
    text = ti.get({"Read": "file_path", "Grep": "path"}.get(tool, "command"))
    if not isinstance(text, str) or THREADS_FILE not in text and "curate" not in text + cur and not (tool == "Bash" and PITFALL_GLOB.search(text)):
        return []

    def swept(q):                                  # curate 폴더를 통째로 훑으면 그 안의 스레드 파일
        f = os.path.join(q, THREADS_FILE)
        return [f] if os.path.basename(os.path.normpath(q)) == "curate" and os.path.isfile(f) else []
    if tool != "Bash":
        q = os.path.join(cur, text)
        if tool == "Grep" and ti.get("output_mode") != "content":
            return []                              # 다른 출력 모드는 파일 이름 · 개수만 낸다
        if os.path.basename(q) == THREADS_FILE:
            return [q] if os.path.isfile(q) else []
        return swept(q) if tool == "Grep" and fnmatch.fnmatch(THREADS_FILE, str(ti.get("glob") or "*")) else []
    toks = shell_tokens.lex(text) if shell_tokens is not None else None
    cmds = shell_tokens.commands(toks, shells=True) if toks is not None else None
    if cmds is None or shell_tokens.is_unknown(cmds):
        return []
    var, found = {n: v for n, (v, _) in _literals(text, toks).items()}, []

    def path(t):                                   # 풀린 절대 경로 · 못 풀면 None
        t = os.path.expanduser(re.sub(r"\$\{?([A-Za-z_]\w*)\}?", lambda m: var.get(m[1], m[0]), t))
        return None if not t or "$" in t or "`" in t or "\n" in t else os.path.join(cur, t)
    for ws, _, _ in shell_tokens.simple_commands(toks):   # `이름=값 bash -c '…'` — 넘긴 본문도 같은 눈으로 본다
        ts = [w.text for w in ws or () if not w.assign]
        k = next((i for i, x in enumerate(ts) if re.fullmatch(r"-[A-Za-z]*c", x)), 0) if ts and os.path.basename(ts[0]) in ("bash", "sh", "zsh") else 0
        if k and k + 1 < len(ts):
            found += _opened_threads(tool, {"command": "".join(f"{n}={shlex.quote(v)}; " for n, v in var.items()) + ts[k + 1]}, cur)
    for c in cmds:
        name = os.path.basename(c.name.text) if c.name is not None and not c.deferred else ""
        words = [w.text for w in c.args]
        if name == "cd" and words:
            cur = path(words[0]) or cur
            continue
        if name not in THREADS_READERS:
            continue
        rec = name == "rg" or name.endswith("grep") and any(re.match(r"-[A-Za-z]*[rR]|--(?:dereference-)?recursive$", w) for w in words)
        skipped = False
        if name == "rg" or name.endswith("grep"):
            if any(re.match(NAMES_ONLY if name == "rg" else NAMES_ONLY + r"|-[bBhHinoprRsvwxEFGPSUzZ]*L", w) for w in words):
                continue                           # 파일 이름 · 개수만 낸다
            words, skipped = _search_globs(words, name == "rg")
        if name in THREADS_FILTERS and not any(re.match(r"-[A-Za-z]*f$|-[A-Za-z]*e.|--(?:regexp|expression|file|from-file)\b", w) for w in words):
            k = next((i for i, w in enumerate(words) if not w.startswith("-")), len(words))
            words = words[:k] + words[k + 1:]      # 패턴에 적힌 이름은 여는 파일이 아니다
        src = words + [r.target.text for r in c.redirs if r.op == "<" and r.target is not None]
        code = "\n".join([w for w in words if "(" in w] + [r.heredoc["body"] for r in c.redirs if r.heredoc])
        src += re.findall(r"""["']([^"'\n]*/[^"'\n]*|existing-threads\.json)["']""", code)
        hits = [q for q in map(path, src) if q]
        found += [f for q in hits if fnmatch.fnmatch(THREADS_FILE, os.path.basename(q)) for f in glob.glob(os.path.join(os.path.dirname(q), THREADS_FILE))]
        if rec and not skipped:
            here = [] if any(not w.startswith("-") for w in words) or re.search(r"\|\s*rg\b", text) else [cur]   # 자리를 안 적으면 지금 폴더를 훑는다
            found += [f for q in hits + here for f in swept(q)]
        if THREADS_FILE in "\n".join(src + [code]):   # 폴더를 인자로 받아 코드가 이름을 붙인다
            found += [f for q in hits for f in (os.path.join(q, THREADS_FILE), os.path.join(q, "curate", THREADS_FILE)) if os.path.isfile(f)]
    return found


def threads_opened_early(inp: dict, env) -> bool:
    """Lead 발견 전에 스레드 파일을 여는 PreToolUse(Read · Grep · Bash)인가. 작업 폴더 = target.json 이 있는 폴더(스레드 파일은 그 아래 curate/ · 옛 자리는
    바로 아래). 상태 · 잠금을 열지 않는다. ⛔ 오류는 통과다 — 훅은 세션을 막지 않는다."""
    tool, ti = inp.get("tool_name"), inp.get("tool_input")
    if inp.get("hook_event_name") != "PreToolUse" or tool not in ("Read", "Grep", "Bash") or not isinstance(ti, dict):
        return False
    try:
        for q in _opened_threads(tool, ti, str(inp.get("cwd") or "/")):
            d = os.path.dirname(os.path.normpath(q))
            d = os.path.dirname(d) if os.path.basename(d) == "curate" else d
            if os.path.isfile(os.path.join(d, "target.json")) and not any(os.path.exists(os.path.join(d, x)) for x in THREADS_AFTER) \
                    and "THREADS" not in disabled_rules(env, state_dir(env))[0]:
                return True
    except Exception:                              # noqa: BLE001 — 읽지 못한 입력으로 세션을 막지 않는다
        return False
    return False


def paths_of(ti: dict) -> list:
    return [ti[k] for k in PATH_KEYS if isinstance(ti.get(k), str) and ti[k]]


def text_of(ti: dict) -> str:
    parts = [ti[k] for k in TEXT_KEYS if isinstance(ti.get(k), str)]
    parts += [e["new_string"] for e in ti.get("edits") or [] if isinstance(e, dict) and isinstance(e.get("new_string"), str)]
    return "\n".join(parts)


def in_registry(path: str, env, cwd=None) -> bool:
    """fz-findings 레지스트리 entries/ 아래인가 — FZ_FINDINGS_ROOT 가 있으면 그 아래, 없으면 경로의 `fz-findings/entries/`.
    상대 경로는 훅 입력의 cwd(셸이 `cd` 한 자리)로 편다 — 훅 프로세스의 cwd 로 펴면 그 자리가 entries/ 일 때 남의 상대 경로까지 면제된다."""
    # ⛔ 정규화 뒤 판정한다 — `…/fz-findings/entries/../../src/a.js` 가 면제로 새지 않게
    # ponytail: 어휘 정규화(normpath)만 — entries/ 안의 심볼릭 링크가 밖을 가리키는 경우는 못 막는다, 필요하면 realpath 양쪽 대조
    p = os.path.expanduser(path)
    p = os.path.normpath(os.path.join(cwd, p) if isinstance(cwd, str) and cwd.startswith("/") else os.path.abspath(p))
    root = env.get("FZ_FINDINGS_ROOT")
    if root:
        base = os.path.normpath(os.path.abspath(os.path.expanduser(root))) + "/entries/"
        if p.startswith(base):
            return True
    return "/fz-findings/entries/" in p


def registry_entry(path: str, env) -> bool:
    return in_registry(path, env) and bool(ENTRY_NAME.match(os.path.basename(path)))


def entry_since(env, since, limit=ENTRY_SCAN) -> bool:
    """FR(F-518) — FZ_FINDINGS_ROOT/entries/ 에 턴 시작(since) 뒤 고쳐진 항목(F-NNN….md)이 있는가. 쓰기 방법(쓰기 도구 · 스크립트 ·
    Bash 리다이렉트)과 무관하게 파일 시각으로 본다. 턴 시작을 모르거나 entries/ 를 못 열면 False — 기록을 볼 수 없으니 막는다(루트가 없으면
    on_stop 이 FR 을 돌리지 않는다 — 여기 루트 검사는 직접 부를 때의 방어다).
    시각을 못 읽는 항목(깨진 링크 등) 하나는 건너뛰고 뒤 항목을 계속 본다 — 그 항목 때문에 이 턴에 쓴 항목을 놓치지 않는다.
    ponytail: 다른 세션이 같은 때 쓴 항목도 이 턴의 기록으로 센다(거짓 통과 — FR 은 1회 알림이라 거짓 차단이 더 방해된다) ·
    앞 limit 개 이름만 본다(넘으면 못 본 항목은 기록 없음 — 거짓 차단 1회)"""
    root = env.get("FZ_FINDINGS_ROOT")
    if not root or not isinstance(since, (int, float)):
        return False
    try:
        with os.scandir(os.path.join(os.path.expanduser(root), "entries")) as it:
            for i, e in enumerate(it):
                if i >= limit:
                    break
                try:
                    if ENTRY_NAME.match(e.name) and e.stat().st_mtime >= since - MTIME_SLACK:
                        return True
                except OSError:
                    continue
    except OSError:
        return False
    return False


def workdir_index(path: str, cwd) -> bool:
    """F-553 — /fz Phase 0 의 WORK_DIR 초기화는 Phase 4 보다 먼저다: {cwd}/{티켓 · NOTASK-날짜[-이름]}/index.md 만 허용한다."""
    if not isinstance(cwd, str) or not cwd:
        return False
    base = os.path.normpath(os.path.abspath(os.path.expanduser(cwd)))
    p = os.path.normpath(os.path.join(base, os.path.expanduser(path)))   # ⛔ `..` 를 접은 뒤 판정한다
    d = os.path.dirname(p)
    return os.path.basename(p) == "index.md" and bool(WORKDIR_NAME.match(os.path.basename(d))) and os.path.dirname(d) == base


def workdir_dir(path: str, cwd) -> bool:
    """F-553 — Phase 0 의 WORK_DIR 폴더 {cwd}/{티켓 · NOTASK-날짜[-이름]} 그 자체. mkdir 대상으로만 면제한다(rm 대상은 면제가 아니다)."""
    if not isinstance(cwd, str) or not cwd:
        return False
    base = os.path.normpath(os.path.abspath(os.path.expanduser(cwd)))
    p = os.path.normpath(os.path.join(base, os.path.expanduser(path)))
    return bool(WORKDIR_NAME.match(os.path.basename(p))) and os.path.dirname(p) == base


def exempt(path: str, env, cwd) -> bool:
    return in_registry(path, env, cwd) or workdir_index(path, cwd)


def review_events(cmd) -> list:
    """명령 자리에서 도는 리뷰 사건을 적힌 차례로 낸다 — ("gpt", 작업 폴더) = `gpt-call.sh review | independent-review | validate` ·
    ("close", "") = `stage_close.py review` · `run_metrics.py end --skill fz-review` · ("start", 작업 폴더) = `run_metrics.py start --skill fz-review`
    (`--reuse-open` 은 이어 쓰기라 뺀다)(F-094 · F-1411). 폴더를 글자로 모르면 "" 다.

    grep · echo 인자나 heredoc 본문에 든 언급은 호출이 아니다 — 문자열 검색으로 세면 읽기만 한 턴이 GP 계약을 통과한다.
    명령 자리는 공용 해석기(shell_tokens.commands)가 정한다 — 예약어 · 환경 대입 · 래퍼와 그 옵션 · `bash 스크립트` 를 벗기고, 표 밖
    래퍼 옵션(`command -v` · `bash -n` · `bash -c`)이면 명령 자리를 모른다. 치환 안도 본다. 함수 정의 본문 · 함수에 붙은 리다이렉트는
    정의만 되고 실행되지 않는다(호출 아님).
    ⛔ 못 읽으면(표 밖 꼴 · 명령 자리 미상 · 토크나이저 없음) 사건이 아니다 — 문자열 판정으로 돌아가지 않는다(F-458).
    """
    if not isinstance(cmd, str) or shell_tokens is None or not re.search(r"gpt-call|stage_close|run_metrics", cmd):
        return []
    toks = shell_tokens.lex(cmd)
    cmds = shell_tokens.commands(toks, shells=True)
    if shell_tokens.is_unknown(cmds):
        return []
    known = {} if re.search(r"\bunset\b|\bprintf\s+-v\b", cmd) else _literals(cmd, toks)   # 지우거나 대입 말고 다른 길로 바꾼 변수의 값은 모른다

    def folder(text, use=0) -> str:
        m = re.fullmatch(r"\$\{?(\w+)\}?(/.*)?", text)
        if m:
            value, at = known.get(m[1], ("", 0))
            marks = [1 if t.text == "(" else -1 for t in toks if isinstance(t, shell_tokens.Op) and t.text in ("(", ")") and at < t.start < use]
            text = "" if at not in top or min(itertools.accumulate(marks), default=0) < 0 else value + (m[2] or "")   # 함수 · 치환 · 괄호 안에서 대입한 값은 밖에 없다
        return os.path.normpath(text) if text.startswith("/") and "$" not in text else ""

    whole = list(shell_tokens.simple_commands(toks))
    beside = {id(w): ws for ws, _, _ in whole for w in ws}   # 명령 이름 → 그 이름이 든 단순 명령의 단어들
    top = {w.start for ws, _, depth in whole if not depth for w in ws}
    out = []
    for c in cmds:
        if c.name is None or c.deferred or c.unsure:
            continue
        name, rest = _script_call(c)
        opt = lambda k: ["", *(x[len(k) + 1:] if x.startswith(k + "=") else y for x, y in zip(rest, [*rest[1:], ""]) if x == k or x.startswith(k + "="))][-1]   # 두 번 적으면 뒤의 것이 이긴다
        if name == "gpt-call.sh" and rest[:1] and rest[0] in ("review", "independent-review", "validate") and rest[1:2] not in (["-h"], ["--help"]):
            own = [w.text.partition("=")[2] for w in beside.get(id(c.name), ()) if w.start < c.name.start and w.text.startswith("FZ_WORK_DIR=") and "env" not in c.via]
            own += [opt("--work-dir")] if opt("--work-dir") else []   # 인자가 환경 변수를 이긴다(gpt-call.sh)
            out.append(("gpt", folder(own[-1]) if own and "$" not in own[-1] else ""))     # 호출 바로 앞이나 인자에 글자로 적힌 폴더만 — 변수 · env 는 그 자리의 값을 모른다 · 도움말은 모델을 부르지 않는다
        elif name == "stage_close.py" and "review" in rest or name == "run_metrics.py" and rest[:1] == ["end"] and opt("--skill") in ("fz-review", "review"):
            out.append(("close", ""))
        elif name == "run_metrics.py" and rest[:1] == ["start"] and opt("--skill") in ("fz-review", "review") and "--reuse-open" not in rest:
            out.append(("start", folder(opt("--work-dir"), c.name.start)))
    return out


def _script_call(c) -> tuple:
    """명령 하나가 부르는 스크립트의 (이름, 나머지 인자) — 인터프리터를 벗긴다. 인터프리터 옵션 뒤가 스크립트다 · `bash -n` 은 구문만 본다."""
    words = [w.text for w in ([c.name] if c.name is not None else []) + list(c.args)]
    if words and re.fullmatch(r"python3?(?:\.\d+)?|bash|sh|zsh", os.path.basename(words[0])):
        i = 1 + _script_at(words[1:], not os.path.basename(words[0]).startswith("python"))
        words = [] if "-n" in words[:i] else words[i:]
    return (os.path.basename(words[0]), words[1:]) if words else ("", [])


def gpt_review_invoked(cmd) -> bool:
    """이 명령이 GPT 리뷰(review · independent-review · validate)를 부르는가 — 판정은 review_events."""
    return any(k == "gpt" for k, _ in review_events(cmd))


def mark_review(st: dict, kind: str, folder: str) -> None:
    """F-1411 — 지금 리뷰의 폴더와 그 리뷰에서 GPT 를 불렀는지를 세션 상태에 둔다. 리뷰 하나가 여러 턴에 걸치면 뒤 턴에는 호출이 없기 때문이다.
    폴더는 시작 명령에서도 받는다 — GPT 호출에는 폴더가 적히지 않은 때가 있다.
    새 리뷰가 열리면 지운다: 마감을 부른 뒤의 시작 · 지금 리뷰와 다른 폴더의 시작(사용자가 `/fz` · `/fz-review` 를 친 때는 handle 이 지운다).
    ⛔ 시작만으로는 지우지 않는다 — 리뷰 도중에 시작을 다시 부르는 일이 잦다. 폴더를 모르면 같은 리뷰로 본다."""
    had = st.get("gptReview") or {}
    if kind == "start" and (had.get("closed") or folder and had.get("dir") and os.path.realpath(folder) != os.path.realpath(had["dir"])):   # 표지의 폴더는 실제 경로다
        had = {}
    st["gptReview"] = {"dir": folder or had.get("dir") or "", "called": kind == "gpt" or bool(had.get("called")), "closed": kind == "close"}


def review_folder(env, sid: str) -> str:
    """이 세션이 가장 나중에 쓴 열린 리뷰 표지(`run_metrics.py start --skill fz-review`)의 작업 폴더 · 없거나 못 읽으면 ""."""
    rows = []
    for f in state_dir(env).parent.glob("*/open/*.json"):
        with contextlib.suppress(OSError, ValueError, AttributeError):
            m = json.loads(f.read_text(encoding="utf-8"))
            if m.get("session_id") == sid and m.get("skill") == "fz-review":
                rows.append((f.stat().st_mtime_ns, str(m.get("work_dir") or "")))
    return max(rows, default=(0, ""))[1]


def settle_review(st: dict, env, sid: str) -> None:
    """F-1396 — 폴더를 글자로 모르는 시작이 든 명령을, 그 명령이 돈 뒤 표지에 적힌 폴더로 다시 판정한다. 다음 리뷰 사건 앞과 Stop 에서 부른다.
    표지가 없으면 이어 온 판정 그대로다."""
    had, events = st.pop("gptTodo", None) or (None, [])
    if events:
        folder, st["gptReview"] = review_folder(env, sid), had
        for kind, d in events:
            mark_review(st, kind, d or (folder if kind == "start" else ""))


PR_ENDPOINT = re.compile(r"(?:^|/)(?:pulls|issues)/(\d+)/(?:comments|reviews)(?:$|[/?])")


def pr_comment_reads(cmd):
    """명령 자리에서 PR 코멘트 · 리뷰를 읽는 gh 호출의 PR 번호 목록(번호를 못 읽으면 "?") · 없으면 None (F-708).
    `gh api …/pulls|issues/N/comments|reviews` · `gh pr view [N] … --comments` 만 센다 — echo · grep 인자나 heredoc 본문의 언급은 읽기가 아니다
    (GPT 리뷰 P2). ⛔ 못 읽으면(표 밖 꼴 · 토크나이저 없음) 읽기가 아니다 — 막는 규칙이라 보수 쪽은 '안 막음' 이다."""
    if not isinstance(cmd, str) or "gh" not in cmd or shell_tokens is None or not PR_COMMENTS.search(cmd):
        return None
    cmds = shell_tokens.commands(shell_tokens.lex(cmd), shells=True)
    if shell_tokens.is_unknown(cmds):
        return None
    got = []
    for c in cmds:
        if c.name is None or c.deferred or c.unsure or os.path.basename(c.name.text) != "gh":
            continue
        a = [w.text for w in c.args]
        while len(a) >= 2 and a[0] in ("-R", "--repo"):
            a = a[2:]
        if a[:1] == ["api"]:
            writes = any(w in ("--input", "-f", "-F", "--field", "--raw-field") or w.startswith(("--field=", "--raw-field=", "--input="))
                         for w in a) or any(x in ("-X", "--method") and y.upper() != "GET" for x, y in zip(a, a[1:])) \
                or any(w.startswith("--method=") and w.split("=", 1)[1].upper() != "GET" for w in a)
            m = next((PR_ENDPOINT.search(w) for w in a[1:] if not w.startswith("-") and PR_ENDPOINT.search(w)), None)
            if m and not writes:                   # 게시(-X POST · --input · 필드)는 읽기가 아니다(리뷰 M4)
                got.append(m.group(1))
        elif a[:2] == ["pr", "view"] and ("--comments" in a or any(
                x == "--json" and re.search(r"\b(?:comments|reviews)\b", y) for x, y in zip(a, a[1:]))):
            got.append(next((w for w in a[2:] if w.isdigit()), "?"))
    return got or None


def _glob_pattern(raw: str):
    """단어 원문에서 따옴표 · 이스케이프 밖 글롭 문자가 있으면 glob 패턴(따옴표 안 글자는 escape), 없으면 None.
    `Word.quoted` 는 단어 일부만 따옴표여도 참이라(`"./dir/"*.md`) 단어 단위로는 따옴표 밖 글롭을 가르지 못한다."""
    out, q, i, live = [], None, 0, False
    while i < len(raw):
        ch = raw[i]
        if ch == "\\" and i + 1 < len(raw) and (q is None or (q == '"' and raw[i + 1] in '"\\$`')):
            out.append(glob.escape(raw[i + 1]))
            i += 2
            continue
        if q is None and ch in "'\"":
            q = ch
        elif q == ch:
            q = None
        elif q is None and ch in "*?[":
            live = True
            out.append(ch)
        else:
            out.append(glob.escape(ch))
        i += 1
    return "".join(out) if live else None


MOVERS = {"cd", "pushd", "popd"}
CASE_MAX = 8                                       # 한 명령에서 펴는 case 복합문 수 상한 — 넘으면 원문 그대로(Unknown → 대상 미상 쓰기)


def _case_flat(s: str, p: int):
    """s[p:] 에서 시작하는 case 복합문 하나를 if 갈래로 편 글 — `case` → `if :` · `in` → `; then :;` · 패턴 머리 → `: 패턴 …;` · `;;` → ` ;` ·
    `esac` → `fi`. 본문 글자는 그대로 둔다(본문 명령은 다시 읽혀 각자 판정된다). 못 읽으면(뒤 글이 표 밖 꼴 · 패턴이 단어가 아니다 · 명령 자리의
    esac · 맨 바깥 `;;` 가 없다) None."""
    if s[p:p + 4] != "case" or s[p + 4:p + 5] not in (" ", "\t"):
        return None
    base, W, Op = p + 4, shell_tokens.Word, shell_tokens.Op
    toks = shell_tokens.lex(s[base:])
    if shell_tokens.is_unknown(toks) and toks.why == "case":
        toks = shell_tokens.lex(s[base:base + toks.pos])   # 다음 case 는 다음 차례 — 이 복합문의 esac 가 그 앞에 있어야 한다
    if shell_tokens.is_unknown(toks) or len(toks) < 2 or not isinstance(toks[0], W) or not (
            isinstance(toks[1], W) and toks[1].text == "in" and not toks[1].quoted):
        return None
    edits, k = [(p, base, "if :"), (base + toks[1].start, base + toks[1].end, "; then :;")], 2   # 빈 then 은 `fi` 를 명령으로 읽는다

    def at(t, text):
        edits.append((base + t.start, base + t.end, text))
    while True:
        while k < len(toks) and isinstance(toks[k], Op) and toks[k].text == "\n":
            k += 1
        if k >= len(toks):
            return None
        if isinstance(toks[k], W) and toks[k].text == "esac" and not toks[k].quoted:
            at(toks[k], "fi")
            break
        if isinstance(toks[k], Op) and toks[k].text == "(":
            at(toks[k], " ")
            k += 1
        if k >= len(toks) or not isinstance(toks[k], W):
            return None
        edits.append((base + toks[k].start, base + toks[k].start, ": "))
        k += 1
        while k + 1 < len(toks) and isinstance(toks[k], Op) and toks[k].text == "|" and isinstance(toks[k + 1], W):
            at(toks[k], " ")
            k += 2
        if k >= len(toks) or not (isinstance(toks[k], Op) and toks[k].text == ")"):
            return None
        at(toks[k], ";")
        k, depth, lead = k + 1, 0, True                # 본문 — 맨 바깥 `;;` 또는 명령 자리의 esac 까지
        while True:
            if k >= len(toks):
                return None
            t = toks[k]
            if isinstance(t, Op) and t.text == ";;" and depth == 0:
                at(t, " ;")
                k += 1
                break
            if isinstance(t, Op):
                depth += {"(": 1, ")": -1}.get(t.text, 0)
                lead = t.text != ")"
            elif isinstance(t, W) and lead and depth == 0 and t.text == "esac" and not t.quoted:
                break                                  # 마지막 갈래의 `;;` 없음 — 바깥 고리가 esac 를 닫는다
            else:
                lead = isinstance(t, W) and lead and not t.quoted and t.text in _SCOPE_LEAD
            k += 1
    for a, b, text in sorted(edits, reverse=True):
        s = s[:a] + text + s[b:]
    return s


def _uncase(cmd: str) -> str:
    """P4 만의 읽기 — `case 단어 in 패턴) 명령;; … esac` 를 if 갈래로 편 글(_case_flat). 토크나이저는 case 를 Unknown 으로 둔다(패턴의 `|` ·
    `)` 는 파이프 · 닫는 괄호가 아니다). 복합문 자체는 쓰기가 아니고 갈래 본문 명령은 제자리에서 각자 판정을 받는다 — 어느 갈래의 쓰기든 쓰기 ·
    갈래 안 정의는 if 안 정의처럼 면제 근거가 아니다 · 단어 · 패턴의 치환도 판정한다. 펴지 못하면(백틱 · heredoc 이 든 명령 — 그 안 위치는
    원문 좌표가 아니다 · `;&` · `;;&` · 중첩 case · 본문 첫 자리 함수 정의 · esac 없음) 원문을 돌려준다 → Unknown → 대상 미상 쓰기.
    ⛔ write_sites 는 원문을 받는다 — gate_stop_hook 의 원장 소유 판정은 case 를 지금처럼 Unknown(대상 미상)으로 읽는다."""
    if shell_tokens is None or "case" not in cmd or "`" in cmd or "<<" in cmd:
        return cmd
    out = cmd
    for _ in range(CASE_MAX + 1):                  # 마지막 차례는 CASE_MAX 개를 편 뒤 남은 case 가 없는지 본다 — 남았으면 상한 밖
        toks = shell_tokens.lex(out)
        if not (shell_tokens.is_unknown(toks) and toks.why == "case"):
            return out
        out = _case_flat(out, toks.pos)
        if out is None:
            return cmd
    return cmd


def bash_write(cmd, cwd=None) -> tuple:
    """(쓰는가, 대상 경로 목록). 대상을 모르면 목록이 비어 면제 판정을 하지 않는다.

    ⛔ 계약: 읽기 표(READ · PLUGIN_READ) 밖 이름은 대상 미상 쓰기다 — 쓰기 꼴을 나열해 막지 않는다(차단 목록은 라운드마다 샜다 · F-458).
    쓰기 자리는 write_sites 가 정한다. 대상이 펼쳐지거나(`$X` · 글롭 · 따옴표 든 ~) 치환 · 함수 본문 안이거나, 명령 어딘가에서 폴더를
    옮기면(cd · pushd · popd · `-C`) 상대 대상은 미상이다. Phase 0 의 `mkdir -p {cwd}/{티켓 · NOTASK-날짜[-이름]}` 는 쓰기로 세지 않는다.
    `case … esac` 복합문은 if 갈래로 펴서 본문 명령을 각자 판정한다(_uncase).
    ⛔ 못 읽으면(표 밖 꼴 · 명령 자리 미상 · 토크나이저 없음) 대상 미상 쓰기다 — P4 창 안에서는 막힌다. 정규식으로 돌아가지 않는다.
    """
    if not isinstance(cmd, str) or not cmd.strip():
        return False, []
    cmd = _uncase(cmd)
    sites = write_sites(cmd, forward=True)         # F-851 — 전달 함수 본문은 부른 자리의 인자로 판정한다(P4 만)
    if sites is None:
        return True, []                            # 못 읽었다 · 토크나이저가 없다 — 대상 미상 쓰기(정규식으로 돌아가지 않는다)
    moved = any(c.name is not None and os.path.basename(c.name.text) in MOVERS for c in shell_tokens.commands(shell_tokens.lex(cmd))) or any(
        t.startswith(("-C", "--chdir")) for t, _d in shell_tokens.all_words(cmd))   # 붙여 쓴 `-Cmods` 도 옮긴다(`grep -C3` 도 세지만 과차단 쪽이다)
    targets, unknown, by_cmd = [], False, {}
    for w, c in sites:
        by_cmd.setdefault(id(c), (c, []))[1].append(w)
    for c, ws in by_cmd.values():
        redir = [w for w in ws if w is not None and any(w is r.target for r in c.redirs)]
        real = [w for w in ws if (w is None or w.expands or w.text not in QUIET) and not any(w is x for x in redir)]
        if c.name is not None and os.path.basename(c.name.text) == "mkdir" and real and all(
                w is not None and not w.expands and not c.depth and (w.text.startswith("/") or not moved) and workdir_dir(w.text, cwd) for w in real):
            ws = redir                             # Phase 0 WORK_DIR 폴더(F-553) — 면제는 mkdir 피연산자만 · 같은 명령의 리다이렉트는 따로 판정한다
        for w in ws:
            if w is None:
                unknown = True                     # 읽기 표 밖 — 대상 미상 쓰기
                continue
            if w.text in QUIET and not w.expands:
                continue                           # 절대 경로 장치 — 치환 · cd 깊이와 무관하게 쓰기가 아니다(`$(ls x 2>/dev/null)`)
            text = os.path.expanduser(w.text) if w.text.startswith("~/") and not w.quoted else w.text   # 따옴표 없는 앞머리 ~/ 는 셸이 HOME 으로 편다
            if c.depth or c.deferred or w.expands or not text or UNRESOLVED.search(text) or (moved and not text.startswith("/")):
                unknown = True
            else:
                targets.append(text)
    return bool(targets) or unknown, ([] if unknown else targets)


def fz_root(path: str, cwd):
    """경로 위쪽에서 `.claude-plugin/plugin.json` 이름이 fz 인 폴더 — 하위 플러그인(mods/fz-guard)에서 멈추지 않고 끝까지 올라간다."""
    base = cwd if isinstance(cwd, str) and cwd else os.getcwd()
    p = pathlib.Path(os.path.normpath(os.path.join(base, os.path.expanduser(path))))
    for d in p.parents:
        pj = d / ".claude-plugin" / "plugin.json"
        try:
            if pj.is_file() and json.loads(pj.read_text(encoding="utf-8")).get("name") == "fz":
                return d, p
        except (OSError, ValueError, AttributeError):
            continue
    return None, p


def wording_hits(ti: dict, cwd) -> list:
    """F-297 — fz 플러그인 파일에 넣는 줄 중 보존 규칙 밖 옛 모델 호칭. 판별식 · 제외 · 경계 · 보존 행은 그 저장소의
    scripts/check_gpt_surface.py 를 불러 그대로 쓴다(사본을 두면 두 곳이 어긋난다)."""
    text = text_of(ti)
    if not text:
        return []
    hits = []
    for path in paths_of(ti):
        root, p = fz_root(path, cwd)
        if root is None:
            continue
        try:
            spec = importlib.util.spec_from_file_location("fz_gpt_surface", str(root / "scripts" / "check_gpt_surface.py"))
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            rel = p.relative_to(root).as_posix()
            if rel.startswith(tuple(mod.EXCLUDE_PREFIX)) or rel in mod.BOUNDARY or not rel.endswith(tuple(mod.SUFFIXES)):
                continue
            keep = set()
            kf = root / "tests" / "fixtures" / "gpt-surface-keep.tsv"
            if kf.is_file():
                keep = {mod.norm(ln.split("\t", 1)[1]) for ln in kf.read_text(encoding="utf-8").split("\n")
                        if "\t" in ln and ln.split("\t", 1)[0] == rel}
            hits += [mod.norm(ln) for ln in text.split("\n") if mod.TOKEN.search(ln) and mod.residual(ln) and mod.norm(ln) not in keep]
        except Exception:                          # noqa: BLE001 — 판별식을 못 부르면 이 규칙만 건너뛴다(fail-open · P4 는 계속 판정)
            continue
    return hits


def turn_of(st: dict, pid) -> dict:
    return st["turns"].setdefault(pid, {"memoryLesson": False, "registryWrite": False, "writes": []})


def prune(sdir: pathlib.Path, sid: str) -> None:
    """F-564 — 상태는 세션마다 생긴다. 마지막 기록(json mtime · 없으면 lock mtime)이 STALE_DAYS 지난 다른 세션의 json · lock 을 지운다.
    ⛔ lock 은 처음 만든 뒤 쓰지 않아 mtime 이 낡는다 — 살아 있는 세션 판정에 lock mtime 을 쓰지 않는다. 플래그 `disable` 은 건드리지 않는다.
    ponytail: 7일 넘게 쉰 세션이 다시 돌며 잡은 잠금을 지울 수 있다 — 그 세션의 다음 사건은 새 잠금 파일을 만든다"""
    cutoff = time.time() - STALE_DAYS * 86400
    stems = sorted({p.stem for p in sdir.iterdir() if p.suffix in (".json", ".lock")} - {sid})
    gone = 0
    for stem in stems:
        if gone >= PRUNE_MAX:
            break
        j, lk = sdir / f"{stem}.json", sdir / f"{stem}.lock"
        try:
            ref = j if j.exists() else lk
            if ref.stat().st_mtime >= cutoff:
                continue
        except OSError:
            continue
        for f in (j, lk):
            with contextlib.suppress(OSError):
                f.unlink()
        gone += 1


def session_mode(transcript) -> str:
    """interactive | headless | unknown — 접두(PREFIX_BYTES · PREFIX_LINES)의 entrypoint 만 본다."""
    try:
        with open(transcript, "rb") as f:
            head = f.read(PREFIX_BYTES)
    except (OSError, TypeError, ValueError):
        return "unknown"
    for line in head.split(b"\n")[:PREFIX_LINES]:
        if b'"entrypoint"' not in line:
            continue
        try:
            row = json.loads(line)
        except ValueError:
            continue
        ep = row.get("entrypoint") if isinstance(row, dict) else None
        if ep == "cli":
            return "interactive"
        if ep == "sdk-cli":
            return "headless"
        if ep:
            return "unknown"
    return "unknown"


def parse_answers(resp):
    """AskUserQuestion 답 맵(질문 본문 → 라벨). 객체 · 직렬화 문자열 두 꼴 · 알아보지 못하면 None."""
    if isinstance(resp, str):
        try:
            resp = json.loads(resp)
        except ValueError:
            return None
    if isinstance(resp, dict) and isinstance(resp.get("answers"), dict):
        return resp["answers"]
    return None


def disabled_rules(env, sdir: pathlib.Path) -> tuple:
    """(끈 규칙, 진단). ⛔ 끄기는 탈출구다 — 플래그가 있는데 못 읽거나 모르는 값이면 전부 끈다(조용히 켜 두면 사용자가 갇힌다)."""
    raw = env.get("FZ_GUARD_DISABLE", "") or ""
    flag = sdir / "disable"
    try:
        if flag.exists():
            raw += "," + (flag.read_bytes().decode("utf-8").strip() or "all")
    except (OSError, UnicodeDecodeError) as e:
        return set(RULES), f"끄기 플래그 {flag} 를 읽지 못했다({type(e).__name__}) — 전부 끈다"
    tokens = {t.strip().upper() for t in re.split(r"[,\s]+", raw) if t.strip()}
    unknown = sorted(tokens - set(RULES) - {"ALL"})
    if unknown:
        return set(RULES), f"끄기 값 {unknown} 를 모른다({' · '.join(RULES)} · all) — 전부 끈다"
    return (set(RULES) if "ALL" in tokens else tokens), ""


def _git_sub(args) -> str:
    """`git [전역 옵션] 하위 명령` 의 하위 명령 글자 — 값을 받는 전역 옵션은 값까지 건너뛴다(_git_dirs 와 같은 표)."""
    i = 0
    while i < len(args):
        t = args[i].text
        if not t.startswith("-"):
            return t
        i += 2 if t in ("-C", "-c", "--git-dir", "--work-tree", "--namespace", "--config-env") else 1
    return ""


GREP_COUNT_LONG = frozenset(("--count", "--files-with-matches", "--files-without-match", "--name-only"))
GREP_VALUE_LONG = frozenset(("--max-depth", "--max-count", "--context", "--after-context", "--before-context", "--threads",
                             "--regexp", "--file"))       # `=` 없이 쓰면 다음 단어가 값
GREP_ALL_FILES = frozenset(("--untracked", "--no-index", "--cached"))   # 미추적까지 보거나 · 일부러 인덱스만 본다
REV_LIKE = re.compile(r"^(?:HEAD|FETCH_HEAD|ORIG_HEAD|@|[0-9a-f]{7,40}|refs/\S+|origin/\S+|v\d\S*|\S*(?:\.\.|[~^]|@\{)\S*)$")


def _tracked_census(args) -> bool:
    """`git … grep` 인자가 개수 · 파일 목록(-c · -l · -L · --count · --name-only …)을 내는데 작업 트리를 추적 파일만으로 본다 (F-611).
    `--untracked` · `--no-index` · `--cached` · 리비전(패턴 뒤 `--` 앞 위치 인자 · 리비전 꼴 낱말)이면 아니다. 짧은 옵션 묶음은 글자마다 읽고
    값을 받는 글자(e f m A B C)는 남은 글자 · 없으면 다음 단어를 값으로 먹는다 — `-O` 의 값은 붙여 쓰는 선택값이다.
    ponytail: 긴 옵션 축약(`--cou`)은 보지 않는다 — git 이 받지만 드물다."""
    a = [x.text for x in args]
    i = next((k for k, w in enumerate(a) if w == "grep"), len(a)) + 1
    count, pattern_given, pos, dashdash = False, False, [], False
    while i < len(a):
        w = a[i]
        i += 1
        if w == "--":
            dashdash = True
            break
        if w in GREP_ALL_FILES:
            return False
        if w.startswith("--"):
            name = w.split("=", 1)[0]
            count = count or name in GREP_COUNT_LONG
            pattern_given = pattern_given or name in ("--regexp", "--file")
            if name in GREP_VALUE_LONG and "=" not in w:
                i += 1
            continue
        if w.startswith("-") and len(w) > 1:
            for k, ch in enumerate(w[1:]):
                count = count or ch in "clL"
                if ch in "efmABCO":
                    pattern_given = pattern_given or ch in "ef"
                    if ch != "O" and k == len(w) - 2:
                        i += 1                     # 묶음 끝의 값 글자 — 다음 단어가 값
                    break
            continue
        pos.append(w)
    trees = pos[0 if pattern_given else 1:]
    if trees and (dashdash or any(REV_LIKE.match(x) for x in trees)):
        return False                               # 리비전을 읽는 grep — 추적 파일만이 의도다
    return count


ZSH_COND_HEAD = re.compile(r"\$\{[A-Za-z_][A-Za-z0-9_]*:?[-+]")
HEREDOC_BODY = re.compile(r"<<-?[ \t]*(?:(?P<q>['\"])(?P<a>[^'\"\n]+)(?P=q)|(?P<e>\\?)(?P<b>[^\s'\"\\;&|()<>`$]+))[^\n]*\n(?:.*?\n)?[ \t]*(?:(?P=a)|(?P=b))[ \t]*(?=\n|$)", re.S)


def _zsh_cond_alt(src: str):
    """F-1096 — 작은따옴표 · 큰따옴표 밖 `${이름:+…}` · `${이름:-…}` 대체어 원문 중 대체어 안 큰따옴표 밖 공백이 있는 첫 것 · 없으면 None.
    bash 는 그 공백에서 낱말을 나누고 zsh 는 한 낱말로 넘긴다. 원문으로 읽는다 — 대체어 안에 따옴표가 있으면 lexer 가 명령을
    parameter-complex 로 포기해 낱말 판정이 비기 때문이다. heredoc 본문은 셸이 낱말을 나누지 않으니 지우고 본다."""
    if src.count("<<") > HEREDOC_MAX:
        return None                                # 본문을 걷지 못하면 셸이 펴는 글자인지 모른다 — 판정하지 않는다
    src = HEREDOC_BODY.sub("<<H", src)
    i, n, sq, dq = 0, len(src), False, False
    while i < n:
        ch = src[i]
        if sq:
            sq, i = ch != "'", i + 1
            continue
        if ch == "\\":
            i += 2
            continue
        if ch == "'" and not dq:
            sq, i = True, i + 1
            continue
        if ch == '"':
            dq, i = not dq, i + 1
            continue
        m = None if dq else ZSH_COND_HEAD.match(src, i)
        if not m:
            i += 1
            continue
        j, depth, idq, isq, gap = m.end(), 1, False, False, False
        while j < n and depth:
            c = src[j]
            if isq:                                # F-1110 — 홑따옴표 안은 공백 · 괄호도 글자다
                isq, j = c != "'", j + 1
                continue
            if c == "\\":
                j += 2
                continue
            if c == '"':
                idq = not idq
            elif c == "'" and not idq:
                isq = True
            elif not idq and c == "{" and src[j - 1] == "$":
                depth += 1
            elif not idq and c == "}":
                depth -= 1
            elif not idq and c.isspace():
                gap = True
            j += 1
        if gap and depth == 0:
            return src[i:j]
        i = j
    return None


def _literals(src: str, toks) -> dict:
    """{이름: (값, 대입 자리)} — 이 원문에서 글자 값으로 한 번만 대입한 변수. 두 번 이상 대입(export · local 의 인자 포함) · `+=` · for · read 로
    다시 묶인 이름과 대입 전에 쓴 이름은 뺀다 — 그 자리의 값을 모른다. `export 이름=값` 과 `이름=값 bash -c '…'` 도 대입이다."""
    first = {}                                     # 이름마다 처음 쓴 자리
    for m in re.finditer(r"\$\{?([A-Za-z_][A-Za-z0-9_]*)", src):
        first.setdefault(m[1], m.start())
    got, times = {}, collections.Counter(re.findall(r"\b(?:for|read(?:\s+-\w+)*)\s+([A-Za-z_][A-Za-z0-9_]*)", src))
    for ws, _, _ in shell_tokens.simple_commands(toks):
        head = next((w.text for w in ws or () if not w.assign), "")
        known = not head or head in DECLARE or head in ("bash", "sh", "zsh") and any(w.text == "-c" for w in ws)
        for w in ws or ():
            if not w.assign:
                continue
            n, _, v = w.text.partition("=")
            times[n.rstrip("+")] += 2 if n.endswith("+") else 1
            if known and not w.expands and isinstance(w.start, int):
                raw = src[w.start:w.end].partition("=")[2]
                got[n] = (os.path.expanduser(v) if raw.startswith("~/") else v, w.start)
    return {n: v for n, v in got.items() if times[n] == 1 and first.get(n, v[1]) >= v[1]}


# F-1093 — 여러 값을 이어 내는 것이 글자로 보이는 치환(`$(seq 1 9)` · `$(git diff --name-only)` · `$(… tr '\\n' ' ')` · python `' '.join` · `print(*…)`)
#   seq · jot · git 은 치환의 마지막 칸일 때만이다 — `$(seq 1 9 | wc -l)` 은 한 값이다
LIST_SUBST = re.compile(r"""\$\([^)]*?(?:(?:\b(?:seq|jot)\s[^|)]*|\bgit\s[^|)]*(?:--name-only|\bls-files)\b[^|)]*)\)["']?\Z|\btr\s+\S+\s+['"]\s['"]|['"]\s['"]\.join\(|print\(\*)""", re.S)


def _nosplit_certain(src: str, toks, cwd) -> bool:
    """F-1234 — zsh 가 나누지 않아 틀린 결과가 정해진 꼴인가: 공백 든 글자 값 하나를 for 목록으로 돌거나,
    그 값 전체는 파일이 아닌데 조각은 있는 파일인 변수를 따옴표 없이 인자로 준다. `echo $D` 처럼 한 인자로 넘어가도 되는 자리는 아니다.
    셸 옵션을 바꾸는 명령(`setopt sh_word_split`)이면 단정하지 않는다."""
    if ZSH_SPLIT.search(src):
        return False
    spaced = {n: v for n, (v, _) in _literals(src, toks).items() if len(v.split()) > 1}
    m = ZSH_FOR_BARE.search(_no_quoted_text(src))
    if m and m.group(1).strip("${}") in spaced:
        return True

    def there(x):
        return os.path.exists(x if x.startswith("/") else os.path.join(cwd, x)) if x.startswith("/") or isinstance(cwd, str) and cwd.startswith("/") else False
    for x in shell_tokens.commands(toks):
        for a in x.args if not x.unsure and x.name is not None else ():
            raw = src[a.start:a.end] if isinstance(a.start, int) and isinstance(a.end, int) else ""
            v = spaced.get(raw.strip("${}")) if ZSH_BARE_VAR.fullmatch(raw) else None
            if v and not there(v) and any(map(there, v.split())):
                return True
    return False


def _no_quoted_text(src: str) -> str:
    """작은따옴표 글자와 따옴표(`'이름'` · `\\이름`) heredoc 본문을 뺀 원문 — 그 본문을 셸이 돌리는 경우는 `_run_sources` 가 따로 낸다(F-1151).
    heredoc 이 HEREDOC_MAX 를 넘어 본문을 걷지 못하면 빈 글이다 — 셸이 펴지 않는 글자를 편 것으로 읽지 않는다."""
    if src.count("<<") > HEREDOC_MAX:
        return ""
    src = HEREDOC_BODY.sub(lambda m: "<<H" if m["q"] or m["e"] else m[0], src)
    return re.sub(r"'[^']*'", "''", src)


def _zsh_nosplit(src: str, toks):
    """zsh 가 나누지 않는 자리의 맨 변수 원문 — 없으면 None. src = toks 의 원문(명령 · 스크립트 본문).
    자리: 명령 자리 맨 변수 · `set -- $a` · 맨 변수 하나인 for 목록(F-735) · 같은 원문에서 공백 든 글자 값을 따로 대입한 변수의
    따옴표 없는 인자(F-1019 재관측 3 — 앞에 붙인 대입 `V="a b" cmd $V` 는 두 셸 모두 옛 값으로 펼치므로 보지 않는다).
    `이름=(…)` 배열로 둔 변수는 뺀다(zsh 배열은 원소로 펼친다)."""
    arrays = set(re.findall(r"(?:^|[\s;&|(])([A-Za-z_][A-Za-z0-9_]*)=\(", src))

    def raw(w):
        return src[w.start:w.end] if isinstance(w.start, int) and isinstance(w.end, int) else ""

    def bare(w):
        return ZSH_BARE_VAR.fullmatch(raw(w)) and raw(w).strip("${}") not in arrays
    single = {n for n, (v, _) in _literals(src, toks).items() if v and not re.search(r"\s", v)}   # F-1151 — 나눌 공백이 없다
    spaced = {}
    for ws, _, _ in shell_tokens.simple_commands(toks):
        if ws and all(w.assign for w in ws):
            for w in ws:
                n, _, v = w.text.partition("=")
                if isinstance(w.start, int) and (LIST_SUBST.search(src[w.start:w.end]) if w.expands and isinstance(w.end, int) else re.search(r"\s", v)):
                    spaced[n] = w.start
    for x in shell_tokens.commands(toks):
        if x.unsure or x.name is None:
            continue
        if x.name.expands and bare(x.name) and raw(x.name).strip("${}") not in single:
            return raw(x.name)
        if x.name.text == "set" and x.args and x.args[0].text == "--":
            w = next((a for a in x.args[1:] if bare(a)), None)
            if w is not None:
                return raw(w)
        w = next((a for a in x.args if bare(a) and isinstance(a.start, int)
                  and spaced.get(raw(a).strip("${}"), a.start) < a.start), None)
        if w is not None:
            return raw(w)
    m = ZSH_FOR_BARE.search(_no_quoted_text(src))
    if m and m.group(1).strip("${}") not in arrays:
        return m.group(1)
    return None


def _script_at(words: list, shell: bool) -> int:
    """인터프리터 인자 가운데 스크립트(또는 표준 입력 `-` · `-s`)의 자리 — 값을 받는 옵션(셸 `-o 이름` · 묶음 `-euo 이름` · python `-X` · `-W`)은
    그 값까지 건너뛴다. 없으면 len(words)."""
    i = 0
    while i < len(words) and words[i] not in ("-", "-s") and words[i][:1] in ("-", "+"):
        i += 2 if (re.fullmatch(r"[-+][A-Za-z]*[oO]", words[i]) if shell else words[i] in ("-X", "-W")) else 1
    return i


def _run_sources(toks, cwd, runner: str, ext: str = "") -> list:
    """같은 명령이 runner(이름 정규식)로 돌리는 소스마다 (이름, 본문, 부른 명령) — 표준 입력으로 받는 heredoc, 아니면 첫 파일 인자(끝이 ext):
    같은 명령의 따옴표 heredoc 이 `>` 로 쓴 본문 · 없으면 디스크 파일(256KiB 까지 · 못 읽으면 뺀다).
    셸은 따옴표 heredoc(`<<'EOF'`)만 본다 — 따옴표가 없으면 쓰는 셸이 `$x` 를 먼저 펼쳐 본문이 달라진다."""
    cs, written, out = shell_tokens.commands(toks), {}, []
    for x in cs:
        hd = next((r.heredoc for r in x.redirs if r.heredoc and r.heredoc.get("quoted")), None)
        for r in x.redirs if hd else ():
            if r.op in (">", ">|", ">>") and r.target is not None:
                written[os.path.normpath(r.target.text)] = hd.get("body") or ""
    for x in cs:
        if x.unsure or x.name is None or x.name.expands or not re.fullmatch(runner, os.path.basename(x.name.text)):
            continue
        a = next(iter(x.args[_script_at([w.text for w in x.args], ext != ".py"):]), None)
        if a is None or a.text in ("-", "-s"):
            out += [(os.path.basename(x.name.text), r.heredoc.get("body") or "", x.name.text) for r in x.redirs
                    if r.heredoc and (r.heredoc.get("quoted") or ext == ".py")]
            continue
        if not a.text.endswith(ext):
            continue
        body = written.get(os.path.normpath(a.text))   # 변수가 든 경로는 쓴 자리와 글자가 같을 때만 안다
        if body is None:
            if a.expands or not a.text.startswith("/") and not (isinstance(cwd, str) and cwd.startswith("/")):
                continue
            try:
                with open(os.path.join(cwd or "/", a.text), encoding="utf-8", errors="replace") as fh:
                    body = fh.read(262144)
            except OSError:
                continue
        out.append((os.path.basename(a.text), body, x.name.text))
    return out


def _py_long_fails(py: str) -> bool:
    """이 python 이 긴 한글 줄을 못 읽는가 — 판 번호로 짐작하지 않고 합성 줄 하나를 먹여 본다(3.9.6 은 실패 · 3.14.3 은 정상). 못 재면 False 다 —
    결과가 정해진 꼴만 막는다. ⛔ 이 판정은 명령이 승인되기 전에 돈다 — PATH 의 이름과 시스템 폴더의 python 만 부르고, 명령이 적은 다른 경로는 부르지 않는다."""
    if py not in PY_LONG_SEEN:
        at = os.path.normpath(py) if "/" in py else py    # `/usr/bin/../../tmp/x` 는 시스템 폴더가 아니다
        exe = shutil.which(at) if "/" not in py or os.path.dirname(at) in ("/usr/bin", "/usr/local/bin", "/opt/homebrew/bin") else None
        try:
            PY_LONG_SEEN[py] = bool(exe) and b"Non-UTF-8" in subprocess.run([exe, "-"], input=("x = '" + "가" * 700 + "'\n").encode(), capture_output=True, timeout=3).stderr
        except (OSError, subprocess.SubprocessError):
            PY_LONG_SEEN[py] = False
    return PY_LONG_SEEN[py]


def _zsh_script_nosplit(toks, cwd):
    """F-1019 — 같은 명령이 zsh 로 돌리는 스크립트(`source` · `.` · `zsh`) 본문에서 `_zsh_nosplit`. `bash` · `sh` 로 돌리면 그 셸이 나눈다 — 보지 않는다."""
    for name, body, _ in _run_sources(toks, cwd, r"source|\.|zsh"):
        bt = shell_tokens.lex(body)
        w = None if shell_tokens.is_unknown(bt) else _zsh_nosplit(body, bt)
        if w:
            return f"{name} 본문 {w}"
    return None


def _glob_miss(path: str) -> str:
    """절대 경로 글롭을 zsh 뜻으로 재서 맞추는 파일이 없으면 'glob-none' · 폴더가 GLOB_DIRS 를 넘어 다 못 봤으면 'glob' · 맞거나 재지 않는 꼴이면 ''.
    `[^x]` 는 `[!x]` 로 바꾸고 `**/` 는 여러 단계로 편다. 파이썬 glob 이 모르는 꼴(`[[:digit:]]` · `***/` · 둘째 `**/`)은 재지 않는다."""
    path = path.replace("[^", "[!")
    head, deep, tail = path.partition("**/")
    if "[[:" in path or deep and head.endswith("*") or "**/" in tail:
        return ""
    for n, d in enumerate(glob.iglob(head + deep, recursive=True) if deep else ("",)):
        if n >= GLOB_DIRS:
            return "glob"
        if next(glob.iglob(glob.escape(d) + tail if deep else path), None) is not None:
            return ""
    return "glob-none"


def _pitfall_hits(cmd: str, cwd) -> list:
    toks = shell_tokens.lex(cmd)
    cond = _zsh_cond_alt(cmd) if os.path.basename(os.environ.get("SHELL") or "") == "zsh" else None   # F-1096 — 원문 판정이라 lexer 포기 꼴도 본다
    if shell_tokens.is_unknown(toks):
        return [("zsh-cond-alt", cond)] if cond else []   # 그 밖은 판정 불가 = 통과(경고 없음)
    segs, cur, depth, at = [], [], 0, 0            # 맨 바깥 단순 명령마다 (토큰, 뒤 연산자, 서브셸 깊이) — commands() 는 `( … )` 안도 깊이 0 으로 낸다
    for t in toks:
        if isinstance(t, shell_tokens.Op):
            if cur:
                segs.append((cur, t.text, at))
            cur = []
            depth = depth + 1 if t.text == "(" else max(0, depth - 1) if t.text == ")" else depth
        else:
            if not cur:
                at = depth
            cur.append(t)
    if cur:
        segs.append((cur, "", at))
    zsh = os.path.basename(os.environ.get("SHELL") or "") == "zsh"   # F-735 · F-772 — bash 에서는 맞는 코드다(셋째 검증 #8)
    hits, pipe, moved, runners = [], [], False, []
    heads, counts, ops = [], [], set()              # ops = 이 파이프라인의 옵션 아닌 인자(치환 안 명령 포함) — 개수가 같은 대상을 센 것인지 가른다
    lits = {n: v for n, v in _literals(cmd, toks).items() if re.fullmatch(r"[\w./+@%,:=-]+", v[0])}   # 글롭 · 공백 없는 값만 편다
    for k, (ts, op, at) in enumerate(segs):
        top = [c for c in shell_tokens.commands(ts) if c.depth == 0][:1]
        c = top[0] if top and top[0].name is not None and not top[0].unsure else None
        name = os.path.basename(c.name.text) if c and not c.name.expands else ""
        pipe.append("git grep" if name == "git" and _git_sub(c.args) == "grep" else name if name in PITFALL_EVIDENCE else "")
        begin = ts[0].start if len(pipe) == 1 else begin
        ops |= {a.text for x in shell_tokens.commands(ts) for a in x.args if not a.text.startswith("-")}
        if name == "head" and any(pipe[:-1]):
            heads.append((next(x for x in pipe[:-1] if x), ops))
        args = [a.text for a in c.args] if c else []
        if (name == "uniq" or name == "sort" and any(re.fullmatch(r"-[A-Za-z]*u[A-Za-z]*", a) for a in args)
                or name == "awk" and any(AWK_NONASCII_CMP.search(a) for a in args)) \
                and not C_LOCALE.search(cmd) and not any(k == "uniq-locale" for k, _ in hits):
            hits.append(("uniq-locale", name if name == "awk" else " ".join([name] + args[:1])))   # F-821 · F-389 — awk 의 첫 인자는 프로그램 전체일 수 있다
        # 러너 = `./run.sh` · `bash|sh|zsh …/run.sh` · `--self-test` 인자 — `cat dry-run.sh` 같은 낱말 끝 일치는 러너가 아니다(셋째 검증 #10)
        runners.append(name if name == "run.sh" else args[0] if name in ("bash", "sh", "zsh") and args and os.path.basename(args[0]) == "run.sh"
                       else "--self-test" if "--self-test" in args else "")
        at_tail = c.name.start if c and name == "tail" and isinstance(c.name.start, int) else None
        if at_tail is not None and any(runners[:-1]) and not (PIPEFAIL_SET.search(cmd[:at_tail]) or PIPESTATUS_READ.search(cmd[at_tail:])):
            hits.append(("runner-tail", next(x for x in runners[:-1] if x)))
        if op not in ("|", "|&"):
            if COUNTED.search(cmd[begin:ts[-1].end]):
                counts.append(ops)
            pipe, runners, ops = [], [], set()
        if name == "rm":                           # F-640 — 공용 임시 폴더 아래 따옴표 밖 글롭(펼침 앞머리 포함)
            for a in c.args:
                raw = cmd[a.start:a.end] if isinstance(a.start, int) and isinstance(a.end, int) else a.text
                if SHARED_TMP.match(raw) and _glob_pattern(EXPANSION.sub("", raw)) is not None:
                    hits.append(("shared-rm", raw))
                    break
        if name in ("cd", "pushd") and op == "&&" and at == 0:
            hits.append(("cd", " ".join([name] + [a.text for a in c.args])))
        # F-751 — 글롭 축은 치환 안 단순 명령의 인자도 본다(zsh 무매칭은 치환만 끊어 변수가 조용히 빈다) · head 축의 치환 제외는 그대로
        inner = [x for x in shell_tokens.commands(ts) if x.depth > 0 and x.name is not None and not x.unsure
                 and os.path.basename(x.name.text) != "[["]
        ends = next((o for _, o, _ in segs[k:] if o not in ("|", "|&")), "")   # 파이프라인을 닫는 연산자 — `ls *.x | grep -q . || …` 도 받는 갈래다
        caught = ends == "||" or name in ("[", "[[", "test") or getattr(ts[0], "text", "") in ("if", "elif", "while", "until") or any(
            isinstance(t, shell_tokens.Op) and t.text == "||" for t in _deep(ts))   # 무매칭 실패를 받는 갈래가 있다 — 있는지 묻는 글롭은 맞는 답을 낸다
        for w in [a for cc in ([c] if c and name != "[[" else []) + inner for a in cc.args if not (a.assign and cc.name.text in DECLARE)]:
            raw = cmd[w.start:w.end] if isinstance(w.start, int) and isinstance(w.end, int) else w.text
            names = [x.strip("${}") for x in EXPANSION.findall(raw)]
            known = bool(names) and isinstance(w.start, int) and all(n in lits and lits[n][1] < w.start for n in names)
            if known:                              # F-1181 — 같은 명령에서 정한 경로 변수는 값으로 바꿔 실제로 잰다
                raw = EXPANSION.sub(lambda m: lits[m.group(0).strip("${}")][0], raw)
            bare = EXPANSION.sub("", w.text)
            pat = _glob_pattern(EXPANSION.sub("", raw))
            if pat is None or "{" in bare or w.text.startswith("~") and not (pat.startswith("~/") and not w.expands):
                continue                           # 따옴표 · 이스케이프 안 글롭 · 중괄호 펼침 · `~user` 는 보지 않는다(셸이 다르게 푼다)
            if pat.startswith("~/"):
                pat = os.path.join(os.path.expanduser("~"), pat[2:])   # F-791 — `~/…` 는 HOME 아래로 펴서 잰다
            if w.expands and not known:
                hits.append(("glob", w.text))      # 펼친 값을 모른다 — 맞출 파일이 있는지 잴 수 없다
                continue
            base = None if moved else cwd if isinstance(cwd, str) and cwd.startswith("/") else None
            path = pat if pat.startswith("/") else os.path.join(glob.escape(base), pat) if base else None
            miss = _glob_miss(path) if path is not None else ""
            if miss:                               # zsh 는 풀어쓴(NFD) 한글 이름에도 맞춘다 — ASCII 밖 글자가 든 무매칭은 단정하지 않는다
                hits.append(("glob" if caught and not w.text.startswith("-") or not pat.isascii() else miss, w.text))
        moved = moved or name in ("cd", "pushd", "popd")   # 이동 뒤 상대 글롭은 어디서 풀리는지 모른다 — 재지 않는다
        # F-611 — 추적 파일만 보는 집계(맨 바깥 · 명령 치환 안 — `n=$(git grep -l x | wc -l)` 이 흔한 꼴이다)
        if not any(k == "tracked-census" for k, _ in hits) and any(
                os.path.basename(x.name.text) == "git" and _git_sub(x.args) == "grep" and _tracked_census(x.args)
                for x in ([c] if c else []) + inner):
            hits.append(("tracked-census", "git grep"))
    hits += [("head", x) for x, o in heads if not any(n and (n <= o or o <= n) for n in counts)]   # F-1181 — 같은 대상의 개수를 함께 냈으면 조용하다
    if any(k == "glob-none" for k, _ in hits) and (not zsh or bash_write(cmd, cwd)[0]):   # 같은 명령이 먼저 만들 수도 있으면 막지 않는다
        hits = [("glob" if k == "glob-none" else k, w) for k, w in hits]
    for t in _deep(toks):                          # 모든 깊이 — 치환 안 단어도 원문 좌표를 쓴다
        if isinstance(t, shell_tokens.Word) and isinstance(t.start, int) and isinstance(t.end, int):
            m = ZSH_SUBSCRIPT.search(re.sub(r"'[^']*'", "", cmd[t.start:t.end]))
            if m:
                hits.append(("subscript", m.group(0)[:-1]))
                break
    if zsh:                                        # F-735 · F-1019 — 모든 깊이(치환 안 포함) · 같은 명령이 zsh 로 돌리는 스크립트 본문
        w = _zsh_nosplit(cmd, toks) or _zsh_script_nosplit(toks, cwd)
        if w:
            hits.append(("zsh-nosplit-sure" if _nosplit_certain(cmd, toks, cwd) else "zsh-nosplit", w))
        if cond:
            hits.append(("zsh-cond-alt", cond))
    if zsh:                                        # F-772 — 셸이 펴는 글자에서만 본다 · 저장소 명령의 인자를 먼저 찾는다(F-1172)
        def modifier(ws):
            return next((m for w in ws if isinstance(w, shell_tokens.Word) and isinstance(w.start, int) and isinstance(w.end, int)
                         for m in [ZSH_MODIFIER.search(_no_quoted_text(cmd[w.start:w.end]))] if m and m.group(0) in w.text), None)   # 백틱 안 좌표는 원문 좌표가 아니다
        repo = modifier([a for x in shell_tokens.commands(toks) if x.name is not None and os.path.basename(x.name.text) in ("gh", "git") for a in x.args])
        m = repo or modifier(_deep(toks))
        if m:
            hits.append(("zsh-modifier-repo" if repo else "zsh-modifier", m.group(0)))
    m = VAR_NONASCII.search(_no_quoted_text(" ".join(cmd[t.start:t.end] for t in toks)))   # F-857 — 셸 둘 다 깨진다 · 토큰만 이으면 주석이 빠진다
    if m:
        hits.append(("var-nonascii", m.group(0)))
    else:                                                                   # 같은 명령이 셸로 돌리는 본문(주석 · 작은따옴표 안 제외)
        for name, body, _ in _run_sources(toks, cwd, "bash|sh|zsh", ".sh"):
            for i, line in enumerate(body.splitlines(), 1):
                mm = VAR_NONASCII.search(SH_CODE.match(re.sub(r"'[^']*'", "", line)).group(0))
                if mm:
                    hits.append(("var-nonascii", f"{name}:{i} {mm.group(0)}"))
                    break
    for name, body, py in _run_sources(toks, cwd, r"python3?(?:\.\d+)?", ".py"):   # F-791 ② · F-925 — `-c` 는 파일로 읽지 않아 깨지지 않는다(3.9.6 실측)
        lines = body.splitlines()
        if not any(CODING_DECL.search(ln) for ln in lines[:2]) and any(len(ln.encode("utf-8")) >= PY_LONG_LINE and not ln.isascii() for ln in lines) \
                and _py_long_fails(py):
            hits.append(("py-long-utf8", name))
            break
    if SIM_TOOL.search(cmd):                                                # F-942 — 시뮬레이터 도구 출력 사전 통째 출력
        for x in shell_tokens.commands(toks):
            if x.unsure or x.name is None or not re.fullmatch(r"python3?(?:\.\d+)?", os.path.basename(x.name.text)):
                continue
            srcs = [x.args[i + 1].text for i, a in enumerate(x.args[:-1]) if a.text == "-c"] + \
                [(r.heredoc or {}).get("body") or "" for r in x.redirs]
            d = next((d for d in map(_py_whole_dump, srcs) if d), "")
            if d:
                hits.append(("meta-dump", d))
                break
    given = [("-c", w.text, None) for x in shell_tokens.commands(toks) if x.name is not None and re.fullmatch("bash|sh|zsh", os.path.basename(x.name.text))
             for w in [_sh_inline(os.path.basename(x.name.text), x.args)] if w and not w.expands]   # 큰따옴표 본문은 바깥 셸이 먼저 푼다 — 바깥 낱말로 잰다
    w = _subst_rc(cmd, toks) or next((f"{name}: {got}" for name, body, _ in [*given, *_run_sources(toks, cwd, "bash|sh|zsh", ".sh")]
                                      for got in [_subst_rc(body, shell_tokens.lex(body))] if got), "")
    if w:
        hits.append(("subst-rc", w))                                      # F-1392 — 명령과 같은 명령이 셸로 돌리는 본문
    m = CACHE_ROOT.search(cmd)
    if m:
        hits.append(("cache-root", m.group(0)[:60]))                       # F-855
    m = SILENT_COUNT.search(cmd)
    if m and not RC_SEEN.search(cmd):
        hits.append(("silent-count", m.group(1) or m.group(2)))             # F-799
    return hits


def _sh_inline(shell, args):
    """셸 호출의 `-c` 본문 낱말 — 없으면 None. 스크립트 이름이나 `--` 뒤의 `-c` 는 그 스크립트의 인자다.
    묶음 속 `o` 는 셸마다 다르다 — bash · sh 는 `o` 마다 뒤 낱말 하나를 값으로 쓰고(`-oc pipefail`), zsh 는 붙은 글자가 값이고 없으면 뒤 낱말이다(`-opipefail`)."""
    i, inline = 0, False
    while i < len(args) and args[i].text[:1] in ("-", "+") and args[i].text != "--":
        t = args[i].text
        flags = t[1:] if re.fullmatch(r"[-+][a-zA-Z]+", t) else ""
        if shell == "zsh" and "o" in flags[:-1]:
            flags = flags[:flags.index("o")]   # `o` 뒤에 붙은 글자는 옵션 이름이다
        inline = inline or t[0] == "-" and "c" in flags
        i += 2 if t in ("--rcfile", "--init-file") else 1 + sum(map(flags.count, "o" if shell == "zsh" else "oO"))
    rest = args[i + (args[i].text == "--"):] if i < len(args) else []
    return rest[0] if inline and rest else None   # 본문은 옵션이 모두 끝난 뒤의 첫 낱말이다


def _subst_rc(src: str, toks) -> str:
    """F-1392 — 명령 치환 뒤에 `$?` 가 온 첫 낱말의 글(40자) · 없거나 못 읽으면 ''."""
    if shell_tokens.is_unknown(toks):
        return ""
    return next((t.text[:40] for t in _deep(toks) if isinstance(t, shell_tokens.Word) and t.rc_late), "")


def _py_whole_dump(src: str) -> str:
    """F-942 — 파이썬 소스의 `print(…)` 중 사전을 통째로 내는 것의 인자 원문(40자) · 없으면 ''.
    통째 = 인자(`json.dumps(…)` 를 벗긴 첫 인자)가 맨 이름이거나 `.items()` · `.values()` 를 품는다. `x['키']` · `x.get(…)` · `x.keys()` 는 고른 것이다."""
    for m in re.finditer(r"\bprint\(", src):
        i, depth = m.end(), 1
        while i < len(src) and depth:
            depth += {"(": 1, ")": -1}.get(src[i], 0)
            i += 1
        arg = src[m.end():i - 1].strip()
        inner = re.match(r"json\.dumps\((.*)\)\s*$", arg, re.S)
        if inner:
            arg = inner.group(1).strip()
        if re.fullmatch(r"[A-Za-z_]\w*\s*(?:,.*)?", arg, re.S) or re.search(r"\.(?:items|values)\(\)", arg):
            return arg[:40]
    return ""


def pitfall_hits(cmd, cwd) -> list:
    """T-pitfall — 적어 둔 셸 함정 꼴 [(꼴, 근거 낱말)]. ⛔ 상태 · 잠금 없는 순수 판정이다(읽기 Bash 조기 반환 앞에서 모든 Bash 에 돈다).
    꼴: head — 맨 바깥 파이프라인에서 근거 명령 뒤 칸의 head(치환 안 `$(… | head -1)` 은 고르기라 보지 않는다) ·
        glob — 따옴표 밖 글롭이 지금 아무것도 맞추지 않거나 펼침을 품었다 · cd — 서브셸 밖 cd · pushd 바로 뒤 `&&` ·
        shared-rm — 맨 바깥 rm 이 공용 임시 폴더(/tmp · /private/tmp · /var/folders · $TMPDIR) 아래를 따옴표 밖 글롭으로 지운다(F-640) ·
        tracked-census — 맨 바깥 `git grep` 이 개수 · 파일 목록을 내는데 `--untracked` · `--no-index` 가 없다(F-611) ·
        zsh-modifier — 작은따옴표 밖 `$이름:<수식어 글자>`(F-772) · zsh-nosplit — 명령 자리 맨 변수 · `set -- $a` · 맨 변수 하나인 for 목록(F-735) · 같은 명령에서 공백 값을 따로 대입한 변수의 인자 · 같은 명령이 source · . · zsh 로 돌리는 스크립트 본문(F-1019) · zsh-cond-alt — 따옴표 밖 `${이름:+…}` · `${이름:-…}` 대체어의 따옴표 밖 공백(원문 판정 · lexer 포기 꼴 포함 · F-1096) · runner-tail — 맨 바깥 파이프라인에서 러너(run.sh · --self-test) 뒤 칸의
        tail 인데 같은 명령에 pipefail · PIPESTATUS · pipestatus 가 없다(F-782) · uniq-locale — `uniq` · `sort -u` · 한글을 ==·!= 로 견주는 `awk` 에 `LC_ALL=C` 가 없다(F-821 · F-389) ·
        var-nonascii — 작은따옴표 밖 `$이름` 바로 뒤 비 ASCII(명령 · 같은 명령이 bash · sh · zsh 로 돌리는 heredoc · `X.sh` 본문 — F-857) · py-long-utf8 — python 이 돌리는 heredoc · 파일에
        coding 선언 없이 1000바이트 넘는 비 ASCII 줄(F-791 ②) · cache-root — 플러그인 루트 변수에 설치 캐시 경로(F-855) · silent-count — 근거 명령의 stderr 를 버리고 개수만 읽는데 exit 를 찍지 않는다(F-799).
        subst-rc — 한 낱말 안이나 같은 명령의 앞 낱말에서 돈 명령 치환 뒤에 온 `$?`(대입만 이어진 `x=$(a) rc=$?` 는 뺀다 · 모든 깊이 · 같은 명령이 bash · sh · zsh 로 돌리는 본문 — F-1392).
        meta-dump — 시뮬레이터 도구(axe · simctl · devicectl · lldb)가 든 명령의 파이썬(`-c` · heredoc) print 가 사전을 통째로 낸다(F-942).
    ⛔ 못 읽은 명령 · 판정 중 오류는 빈 목록이다 — 판정 불가 = 통과(막을지 경고만 할지는 `pitfall_warn` 이 꼴로 정한다)."""
    if shell_tokens is None or not isinstance(cmd, str):
        return []
    try:
        return _pitfall_hits(cmd, cwd)
    except Exception:                              # noqa: BLE001 — 훅은 세션을 막지 않는다
        return []


def settings_language(env, cwd) -> str:
    """유효 `language` 설정 — local(`<cwd>/.claude/settings.local.json`) > project(`<cwd>/.claude/settings.json`) > user(`~/.claude/settings.json`).
    못 읽은 파일 · 값 없는 파일은 건너뛴다. 관리(enterprise) 설정 · cwd 가 프로젝트 하위 폴더인 경우는 보지 않는다."""
    home = pathlib.Path(env.get("HOME") or os.path.expanduser("~"))
    files = [pathlib.Path(cwd) / ".claude" / n for n in ("settings.local.json", "settings.json")] if isinstance(cwd, str) and cwd.startswith("/") else []
    for f in files + [home / ".claude" / "settings.json"]:
        try:
            v = json.loads(f.read_text(encoding="utf-8")).get("language")
        except (OSError, ValueError, AttributeError):
            continue
        if isinstance(v, str) and v.strip():
            return v.strip()
    return ""


def language_drift(text: str, env, cwd):
    """F-860 — (설정 언어, 한글 %, 잰 글자 수) · 표류가 아니면 None. 지금은 Korean · 한국어 설정만 판정한다(다른 언어 = 판정 못 함 = None).
    잰 글자 = 코드 블록 · 인라인 코드 · URL · 경로를 지운 본문의 isalpha 글자. 글자가 LG_MIN 미만이거나 한글 비율이 LG_RATIO 이상이면 None."""
    lang = settings_language(env, cwd)
    if lang.lower() not in LG_KOREAN:
        return None
    letters = [ch for ch in LG_STRIP.sub(" ", text) if ch.isalpha()]
    ko = sum(1 for ch in letters if "\uac00" <= ch <= "\ud7a3" or "\u1100" <= ch <= "\u11ff" or "\u3130" <= ch <= "\u318f")
    if len(letters) < LG_MIN or ko / len(letters) >= LG_RATIO:
        return None
    return lang, int(100 * ko / len(letters)), len(letters)


def _cw_check(c) -> str:
    """F-1030 검사 꼴이면 그 이름 · 아니면 ''. 꼴: test · [ · [[ · cmp · diff · grep -q · python 의 assert · sys.exit
    (`-c` 인자 · heredoc 본문) · check_* · lint_* 스크립트(직접 · python · bash · sh · zsh 로)."""
    n = os.path.basename(c.name.text)
    a = [w.text for w in c.args]
    if n in ("test", "[", "[[", "cmp", "diff"):
        return n
    if n in ("grep", "egrep", "fgrep") and any(re.fullmatch(r"-[A-Za-z]*q[A-Za-z]*|--quiet|--silent", x) for x in a):
        return f"{n} -q"
    first = os.path.basename(next((x for x in a if not x.startswith("-")), ""))
    if re.fullmatch(r"python3?(?:\.\d+)?", n):
        src = " ".join(a) + " " + " ".join((r.heredoc or {}).get("body") or "" for r in c.redirs)
        if re.search(r"\bassert\b|\bsys\.exit\(", src):
            return f"{n} assert"
    if n in ("python", "python3", "bash", "sh", "zsh") and re.match(r"(?:check|lint)_", first):
        return first
    return n if re.match(r"(?:check|lint)_", n) else ""


def _cw_write(c) -> str:
    """F-1030 바깥 쓰기 꼴이면 그 원문 앞머리 · 아니면 ''. 꼴: git push · gh pr create/edit/comment/merge/review ·
    gh issue create/comment · gh api 쓰기(-X · --method 가 POST · PUT · PATCH · DELETE, 또는 메서드 없이 -f · -F · --field · --raw-field · --input)."""
    n = os.path.basename(c.name.text)
    a = [w.text for w in c.args]
    if n == "git" and _git_sub(c.args) == "push":
        return "git push"
    if n != "gh" or len(a) < 2:
        return ""
    if a[0] == "pr" and a[1] in ("create", "edit", "comment", "merge", "review") or a[0] == "issue" and a[1] in ("create", "comment"):
        return f"gh {a[0]} {a[1]}"
    if a[0] == "api":
        meth = None
        for i, x in enumerate(a):
            if x in ("-X", "--method") and i + 1 < len(a):
                meth = a[i + 1]
            elif x.startswith("--method="):
                meth = x.split("=", 1)[1]
            elif x.startswith("-X") and len(x) > 2:
                meth = x[2:]
        body = any(x in ("-f", "-F", "--field", "--raw-field", "--input") or x.startswith(("--field=", "--raw-field=", "--input=")) for x in a)
        if (meth or ("POST" if body else "GET")).upper() in ("POST", "PUT", "PATCH", "DELETE"):
            return "gh api " + (meth or "POST").upper()
    return ""


def _uses(w, name) -> bool:
    return w.expands and bool(re.search(rf"\$\{{?{name}\b", w.text))


def _cw_pick(segs, i, judged):
    """F-1433 — segs[i] 가 통과 여부를 재는 검사가 아니라 쓰기에 줄 값을 고르는 조건이면 (대입하는 이름, 그 대입의 자리) · 아니면 None.
    변수 하나가 비었는지만 보고(`[ -n "$C" ]` · `[[ -z $R ]]`) 그 변수를 채우거나 그 값을 옮기는 대입 하나로 끝나는 문장이다: `조건 && 대입` ·
    `if 조건; then 대입; fi`. 검사의 결과를 담은 변수(judged)이거나 값 안에서 명령을 돌리면 아니다."""
    cond = [getattr(t, "text", "") for t in segs[i][0]]
    when = cond[0] == "if"
    cond = cond[when:]
    if len(cond) != 4 or (cond[0], cond[3]) not in (("[", "]"), ("[[", "]]")) or cond[1] not in ("-n", "-z"):
        return None
    m = re.fullmatch(r"\$(?:\{(\w+)\}|(\w+))", cond[2])
    body, ends = [], ("", ";", "\n")
    for j, (ts, op, _, _) in enumerate(segs[i + 1:i + 4], i + 1):
        body += [(t, j) for t in ts]
        if op not in ends or not when or ts[-1:] and getattr(ts[-1], "text", "") == "fi":
            break
    words = [getattr(t, "text", "") for t, _ in body]
    if not m or not body or op not in ends or segs[i][1] not in (ends[1:] if when else ("&&",)) or words != (["then", *words[1:2], "fi"] if when else words[:1]):
        return None
    put, at = body[when]
    tested, name = m[1] or m[2], re.match(r"(\w+)\+?=", getattr(put, "text", ""))
    if not name or put.subs or tested in judged or not (name[1] == tested or _uses(put, tested)):
        return None
    return name[1], at


def check_write_chain(cmd):
    """F-1030 — 같은 Bash 안에서 검사가 실패해도 바깥 쓰기가 도는 꼴이면 (검사, 쓰기) · 아니면 None. ⛔ 상태 없는 순수 판정이다.
    맨 바깥 문장을 차례로 본다 — 검사 뒤 연결이 `&&` 만이면 쓰기를 막는 것이다. 한 번이라도 `;` · 줄바꿈 · `||` · `|` 가 끼면 끊긴다.
    끊겨도 통과: 검사 바로 뒤 `|| exit` · `|| return`(`|| { …; exit 1; }` 포함) · errexit(`set -e` · `set -o errexit`) 아래 평범한 검사
    (and-or 목록 · if · while 조건 · `!` 안이 아닌 것 — errexit 가 그 자리들에는 듣지 않는다). 조건문 · 루프 본문 안의 쓰기는 작성자가
    흐름을 정한 것이라 보지 않는다. 못 읽은 명령은 None(판정 불가 = 통과).
    묶음(`{ …; }` · `( … )`)은 한 문장이다(F-1049) — 묶음 안 `;` 는 묶음 밖에서 만든 검사의 사슬을 끊지 않는다(검사가 실패하면
    bash 는 묶음 전체를 건너뛴다). 묶음 안에서 만든 검사는 같은 깊이 이하의 연결이 끊는다. 깊이 = 명령 자리의 `{` · `}` 낱말과
    `(` · `)` 연산자.
    맨 바깥에서 값을 고르는 조건(`_cw_pick`)은 그 값을 인자로 쓰는 첫 쓰기까지 검사로 세지 않는다(F-1433). 그 값을 쓰지 않는 쓰기가 오거나 그 이름에 다시 대입하면 센다."""
    toks = shell_tokens.lex(cmd)
    if shell_tokens.is_unknown(toks):
        return None
    segs, cur, g, seg_g = [], [], 0, None
    for t in toks:
        if isinstance(t, shell_tokens.Op) and t.text in ("(", ")"):
            g = g + 1 if t.text == "(" else max(0, g - 1)
        elif isinstance(t, shell_tokens.Op):
            if cur:
                segs.append((cur, t.text, g if seg_g is None else seg_g, g))
            cur, seg_g = [], None
        else:
            brace = isinstance(t, shell_tokens.Word) and not t.quoted and t.text in ("{", "}") and all(
                isinstance(x, shell_tokens.Word) and not x.quoted and x.text in ("{", "}") for x in cur)
            if brace:
                g = g + 1 if t.text == "{" else max(0, g - 1)
            elif seg_g is None:
                seg_g = g
            cur.append(t)
    if cur:
        segs.append((cur, "", g if seg_g is None else seg_g, 0))
    info, gd = [], []
    for ts, op, at, op_at in segs:
        gd.append((at, op_at))
        ws = [t for t in ts if isinstance(t, shell_tokens.Word)]
        lead = ws[0].text if ws and not ws[0].quoted else ""
        top = [c for c in shell_tokens.commands(ts) if c.depth == 0 and not c.unsure and c.name is not None][:1]
        info.append((lead, top[0] if top else None, op))
    pending, errexit, depth, prev = [], False, 0, ""
    judged, own = set(), {}   # 검사의 결과를 담은 변수 · 값을 고르는 대입의 자리 → 그 이름
    for i, (lead, c, op) in enumerate(info):
        pick = _cw_pick(segs, i, judged) if not depth and not gd[i][0] and prev in ("", ";", "\n") else None
        if pick:
            own[pick[1]] = pick[0]
        for w in (t for t in segs[i][0] if isinstance(t, shell_tokens.Word)):
            put = (re.match(r"(\w+)(?:\[[^\]]*\])?\+?=", w.text) if w.assign else None) or re.fullmatch(r"(\w+)", w.text)   # 맨 이름은 `read R` · `for R in` 의 대입일 수 있다
            if not put or own.get(i) == put[1]:
                continue
            for p in pending:
                if p[3] == put[1]:
                    p[3] = None
            if w.assign:   # 검사의 결과를 옮겨 담은 변수도 검사의 결과다
                found = any(_uses(w, x) for x in judged) or any(_cw_check(x) for sub in w.subs for x in shell_tokens.commands(sub) if x.name is not None)
                (judged.add if found else judged.discard)(put[1])
        if lead in CW_OPEN:
            depth += 1
        name = os.path.basename(c.name.text) if c is not None and not c.name.expands else ""
        if name == "set" and depth == 0:
            for j, w in enumerate(c.args):
                if re.fullmatch(r"[-+][A-Za-z]*e[A-Za-z]*", w.text) or w.text in ("-o", "+o") and j + 1 < len(c.args) and c.args[j + 1].text == "errexit":
                    errexit = w.text.startswith("-")
        if name:
            w = _cw_write(c)
            if w and depth == 0:
                pending = [p for p in pending if not (p[3] and any(_uses(x, p[3]) for x in c.args))]
                hit = next((k for k, chained, _, _ in pending if not chained), None)
                if hit:
                    return hit, w
            k = _cw_check(c)
            if k:
                plain = lead not in CW_COND and lead != "!" and prev not in CW_JOIN and op not in CW_JOIN
                guarded = op == "||" and i + 1 < len(info) and _cw_exits(info, i + 1)
                if not (guarded or errexit and plain):
                    pending.append([k, True, gd[i][0], pick and pick[0]])
        if op != "&&":
            for p in pending:
                if p[2] >= gd[i][1]:      # 연결이 놓인 깊이 이하에서 만든 검사만 끊는다 — 묶음 안 `;` 는 밖 검사를 끊지 않는다
                    p[1] = False
        if lead in CW_CLOSE:
            depth = max(0, depth - 1)
        prev = op
    return None


def _cw_exits(info, i) -> bool:
    """`검사 || …` 의 오른쪽이 셸을 끝내는가 — `exit` · `return` 하나, 또는 `{ …; exit N; }` 묶음 안의 exit · return."""
    lead, c, _ = info[i]
    end = lambda x: x is not None and not x.name.expands and os.path.basename(x.name.text) in ("exit", "return")
    if lead != "{":
        return end(c)
    for lead2, c2, _ in info[i:]:
        if end(c2):
            return True
        if lead2 == "}" or c2 is None and lead2 != "{":
            return False
    return False


# ── 상태 ───────────────────────────────────────────────────────────
def state_dir(env) -> pathlib.Path:
    base = env.get("FZ_RUN_STATE") or os.path.join(env.get("HOME") or os.path.expanduser("~"), ".fz", "runs")
    return pathlib.Path(base).expanduser() / "fz-guard"


def inside_plugin(p: pathlib.Path) -> bool:
    try:
        p.resolve().relative_to(PLUGIN_ROOT)
        return True
    except ValueError:
        return False


def protected_roots(env) -> tuple:
    """(보호 경로 목록, 진단) — F-024. 기본 빈 목록 = 무동작. 설정 파일을 못 읽으면 그 파일만 빼고 진단을 낸다(fail-open)."""
    raw = [x for x in (env.get("FZ_GUARD_PROTECTED") or "").split(os.pathsep) if x.strip()]
    why = ""
    try:
        f = state_dir(env) / "protected"
        if f.is_file():
            raw += [ln.strip() for ln in f.read_text(encoding="utf-8").splitlines() if ln.strip() and not ln.lstrip().startswith("#")]
    except (OSError, UnicodeDecodeError, RuntimeError) as e:
        why = f"보호 경로 파일을 읽지 못했다({type(e).__name__})"
    roots = [os.path.normpath(os.path.expanduser(x.strip())) for x in raw]
    return list(dict.fromkeys(q for r in roots for q in (r, os.path.realpath(r)))), why   # 심링크 별칭(/tmp ↔ /private/tmp)도 보호한다


def _under(path: str, roots) -> bool:
    """path 가 보호 경로 아래인가 — 글자 꼴과 심링크를 푼 꼴을 둘 다 대본다(다른 철자로 같은 폴더에 닿는 우회를 막는다)."""
    if not roots:
        return False
    return any(p == r or p.startswith(r.rstrip("/") + "/") for p in {path, os.path.realpath(path)} for r in roots)


def _git_dirs(ws, i) -> list:
    """`git` 전역 옵션의 -C 값(Word) — 하위 명령 앞까지 차례로 · 붙여 쓴 `-C값` 포함. git 은 뒤 -C 를 앞 -C 기준으로 푼다."""
    out, j = [], i + 1
    while j < len(ws) and ws[j].text.startswith("-"):
        t = ws[j].text
        if t == "-C":
            out += ws[j + 1:j + 2]
            j += 2
        elif t.startswith("-C"):
            out.append(ws[j]._replace(text=t[2:]))
            j += 1
        else:
            j += 2 if t in ("-c", "--git-dir", "--work-tree", "--namespace", "--config-env") else 1
    return out


def protected_hit(cmd: str, cwd, roots):
    """보호 경로에 닿는 Bash 의 사유 — None 이면 닿지 않는다. 대상을 모르는 것(못 읽는 명령 · 확장이 든 이동 대상)도 사유다."""
    base = os.path.normpath(cwd) if isinstance(cwd, str) and cwd.startswith("/") else None
    if base and _under(base, roots):
        return f"작업 폴더 {base} 가 보호 경로 아래다"
    toks = shell_tokens.lex(cmd) if shell_tokens is not None else None
    if toks is None or shell_tokens.is_unknown(toks):
        return "명령을 읽지 못했다 — 대상 미상"
    for ws, _rs, _d in shell_tokens.simple_commands(toks):
        names = [os.path.basename(w.text) for w in ws]
        for i, n in enumerate(names):
            for tgt in (ws[i + 1:i + 2] if n in ("cd", "pushd") else _git_dirs(ws, i) if n == "git" else []):
                if tgt.expands or re.search(r"[*?\[{]", tgt.text):
                    return f"이동 대상 {tgt.text} 를 풀 수 없다 — 대상 미상"
    for text, _d in shell_tokens.all_words(cmd):
        for part in {text, text.split("=", 1)[-1]}:
            q = os.path.expanduser(part) if part.startswith("~") else part
            if not q.startswith("/"):
                if not base or not q:
                    continue
                q = os.path.join(base, q)
            if _under(os.path.normpath(q), roots):
                return f"경로 인자 {text} 가 보호 경로 아래다"
    # 앞선 cd · pushd 를 차례로 반영한 작업 폴더로 다시 푼다 — 위 루프는 원래 cwd 기준이라 `cd /srv && git -C live …` 를 놓친다.
    # 서브셸 · 치환 안의 이동도 뒤 명령에 이어 본다(더 묻는 쪽). 이동 대상 `-` 는 셸만 안다 — 대상 미상
    cur = base
    for ws, rs, _d in shell_tokens.simple_commands(toks):
        here = cur
        names = [os.path.basename(w.text) for w in ws]
        for i, n in enumerate(names):
            if n in ("cd", "pushd"):
                args = [w.text for w in ws[i + 1:] if w.text == "-" or not w.text.startswith("-")]
                tgt = args[0] if args else "~"
                if tgt == "-":
                    return "이동 대상 - 를 풀 수 없다 — 대상 미상"
                q = os.path.expanduser(tgt) if tgt.startswith("~") else tgt
                cur = os.path.normpath(q if q.startswith("/") else os.path.join(cur, q)) if (q.startswith("/") or cur) else None
                if cur and _under(cur, roots):
                    return f"이동 뒤 작업 폴더 {cur} 가 보호 경로 아래다"
            elif n == "git":
                g = here
                for d in _git_dirs(ws, i):
                    g = os.path.normpath(os.path.join(g or "/", d.text)) if (d.text.startswith("/") or g) else None
                    if g and _under(g, roots):
                        return f"git -C {d.text} 가 보호 경로 아래다"
        if here and here != base:
            for text in [w.text for w in ws] + [r.target.text for r in rs if r.target is not None]:
                for part in {text, text.split("=", 1)[-1]}:
                    if part and not part.startswith(("/", "~", "-")) and _under(os.path.normpath(os.path.join(here, part)), roots):
                        return f"경로 인자 {text} 가 보호 경로 아래다(앞선 이동 반영)"
    return None


def fresh() -> dict:
    return {"schema": 1, "fzSession": False, "window": None, "prompts": [], "turns": {}, "fingerprints": [], "warned": []}


def load_state(p: pathlib.Path) -> dict:
    try:
        st = json.loads(p.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return fresh()
    except (OSError, ValueError):
        return fresh()                             # 깨진 상태 = 처음부터(현재 prompt 가 없어 STATE-INCOMPLETE 로 보인다)
    # ⛔ 키 · 형을 본다 — `{"schema": 1}` 처럼 빠진 상태를 그대로 쓰면 사건마다 KeyError 로 저장 전에 실패해 영영 복구되지 않는다
    ok = (isinstance(st, dict) and st.get("schema") == 1 and isinstance(st.get("fzSession"), bool)
          and all(isinstance(st.get(k), list) for k in ("prompts", "fingerprints", "warned"))
          and isinstance(st.get("turns"), dict) and (st.get("window") is None or isinstance(st.get("window"), dict)))
    return st if ok else fresh()


def save_state(p: pathlib.Path, st: dict) -> None:
    fd, tmp = tempfile.mkstemp(dir=str(p.parent), prefix=p.name + ".", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(st, f, ensure_ascii=False)
        os.replace(tmp, p)
    except BaseException:
        with contextlib.suppress(OSError):
            os.unlink(tmp)
        raise


@contextlib.contextmanager
def locked(sdir: pathlib.Path, sid: str, timeout: float):
    fd = os.open(str(sdir / f"{sid}.lock"), os.O_RDWR | os.O_CREAT, 0o600)
    try:
        deadline = time.monotonic() + timeout
        while True:
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                if time.monotonic() >= deadline:
                    raise LockTimeout()
                time.sleep(0.02)
        yield
    finally:
        os.close(fd)                               # 닫으면 잠금이 풀린다


def trim(st: dict) -> None:
    st["prompts"] = st["prompts"][-KEEP_PROMPTS:]
    for k in list(st["turns"])[:-KEEP_PROMPTS]:
        del st["turns"][k]
    st["fingerprints"] = st["fingerprints"][-4 * KEEP_PROMPTS:]
    st["warned"] = st["warned"][-4 * KEEP_PROMPTS:]
    if isinstance(st.get("ctx_warned"), list):     # F-1036 — 모델 칸 키는 따로 자른다(사용자 억제 키를 밀어내지 않는다)
        st["ctx_warned"] = st["ctx_warned"][-4 * KEEP_PROMPTS:]


# ── 결정 ───────────────────────────────────────────────────────────
def long_foreground(ti: dict) -> list:
    """F-1153 — 전경 Bash 가 도구 상한까지 턴을 묶는 꼴: timeout 이 상한 이상이거나 오래 걸리는 플러그인 명령이다."""
    cmd, t = ti.get("command"), ti.get("timeout")
    if ti.get("run_in_background") is True or not isinstance(cmd, str):
        return []
    if isinstance(t, (int, float)) and t >= FG_LIMIT:
        return [("fg-long", f"제한 {t / 1000:.0f}초인 명령")]
    try:
        m, w = _long_command(cmd), _foreground_wait(cmd)
    except Exception:                              # noqa: BLE001 — 훅은 세션을 막지 않는다
        return []
    return ([("fg-long", f"`{m}`")] if m else []) + ([("fg-wait", w)] if w else [])


LOOP_OPEN, LOOP_CLOSE = ("for", "select", "while", "until", "if", "case", "{"), ("done", "fi", "esac", "}")


def _foreground_wait(cmd: str) -> str:
    """F-1403 — 기다리기만 하는 전경 명령의 근거 낱말 · 없거나 못 읽으면 ''. 셋을 본다: 합쳐 WAIT_TOTAL 초 이상인 sleep ·
    while · until 안의 sleep(되묻기라 초와 무관) · for 안의 WAIT_FOR 초 이상 sleep. 값을 모르는 `sleep "$T"` 는 되묻기 안에서만 센다.
    `&` 로 뒤에 보낸 문장과 정의만 한 함수 본문은 기다리지 않는다."""
    found = []                                     # (초 또는 None, 감싼 반복 '' · for · while · until)

    def walk(toks, loop):
        if shell_tokens.is_unknown(toks):
            return
        frames, seg, stmt = [], [], len(found)     # frames = (그 묶음을 연 문장의 첫 자리, 바깥 반복) · stmt = 지금 문장의 첫 자리

        def flush():
            nonlocal loop, stmt
            words = [t for t in seg if isinstance(t, shell_tokens.Word)]
            for w in words:                        # 앞머리의 예약어 — `while sleep 5` 처럼 여는 말과 명령이 한 토막에 온다
                if not w.quoted and w.text in LOOP_OPEN:
                    frames.append((stmt, loop))
                    stmt = len(found)
                    loop = w.text if w.text in ("while", "until") else loop or ("for" if w.text == "for" else "")
                elif not w.quoted and w.text in LOOP_CLOSE and frames:
                    stmt, loop = frames.pop()
                if w.quoted or w.text not in (*LOOP_OPEN, "do", "then", "else", "elif", "!", "time") or w.text in ("for", "select", "case"):
                    break
            for c in shell_tokens.commands(seg):
                name = os.path.basename(c.name.text) if c.name is not None and not c.depth and not c.unsure else ""
                if name == "sleep":
                    got = [re.fullmatch(r"(\d+(?:\.\d+)?|\.\d+)([smhd]?)", w.text) for w in c.args]
                    found.append((sum(float(m[1]) * {"m": 60, "h": 3600, "d": 86400}.get(m[2], 1) for m in got) if got and all(got) else None, loop))
                elif name in ("bash", "sh", "zsh"):
                    w = _sh_inline(name, c.args)
                    if w and not w.expands:
                        walk(shell_tokens.lex(w.text), loop)
            for t in seg:
                for sub in shell_tokens.nested(t)[1]:
                    walk(sub, loop)
            seg.clear()
        for t in toks:
            if isinstance(t, shell_tokens.Func):
                continue
            if not isinstance(t, shell_tokens.Op):
                seg.append(t)
                continue
            flush()
            if t.text == "(":
                frames.append((stmt, loop))
                stmt = len(found)
            elif t.text == ")" and frames:
                stmt, loop = frames.pop()
            elif t.text == "&":
                del found[stmt:]
            elif t.text in (";", "\n"):
                stmt = len(found)
        flush()
    if shell_tokens is not None and "sleep" in cmd:
        walk(shell_tokens.lex(cmd), "")
    poll = next(((s, k) for s, k in found if k in ("while", "until") or k == "for" and (s or 0) >= WAIT_FOR), None)
    if poll:
        return f"`{poll[1]}` 반복 안의 `sleep`"
    total = sum(s or 0 for s, _ in found)
    return f"합쳐 {total:g}초인 `sleep`" if total >= WAIT_TOTAL else ""


def _long_command(cmd: str) -> str:
    """오래 걸리는 플러그인 명령의 이름 — 원장 전체를 도는 gate_check(재지 않는 하위 동작 · `--only` 는 아니다) · 전체 health-check · 없으면 ''."""
    toks = shell_tokens.lex(cmd) if shell_tokens is not None else None
    for x in shell_tokens.commands(toks) if toks is not None and not shell_tokens.is_unknown(toks) else ():
        name, rest = _script_call(x)
        if name == "health-check.sh" and not any(a.startswith(FG_QUICK) for a in rest):
            return name
        if name == "gate_check.py" and rest and ("--self-test" in rest or not any(a.startswith(GATE_QUICK) for a in rest)):
            return name
    return ""


def decision(kind: str, reason: str) -> dict:
    return {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": kind, "permissionDecisionReason": reason}}


def warn_once(st: dict, key: str, text: str):
    if key in st["warned"]:
        return None
    st["warned"].append(key)
    return {"systemMessage": text}


def pitfall_warn(out, st: dict, pid, hits, cmd=""):
    """T-pitfall 경고를 결정에 붙인다 — 두 칸이다. 이미 난 deny 는 그대로 두고, 막는 꼴의 deny 는 보호 경로 ask 보다 앞선다.
    `PITFALL_STOP` 의 once 꼴은 그 명령의 첫 호출을 막고 같은 명령의 재제출은 통과시킨다 · always 꼴은 늘 막는다 — 막을 때는 같은 명령의 다른 경고도 사유에 싣는다.
    사용자 화면 `systemMessage` = prompt · 꼴마다 1회(warn_once · 기존 systemMessage 뒤에 잇는다).
    모델 칸 `hookSpecificOutput.additionalContext` = 명령 · 꼴마다 1회(F-1036 — systemMessage 는 모델에 닿지 않는다 · 2026-12-15
    `claude -p` 실측). 같은 prompt 의 다른 명령에도 다시 싣고, 같은 명령 문자열 재시도에는 싣지 않는다. 키는 `st['ctx_warned']` 에
    따로 둔다 — 모델 칸 키가 많아도 사용자 억제 키(`st['warned']`)를 밀어내지 않는다."""
    if not isinstance(st.get("ctx_warned"), list):
        st["ctx_warned"] = []
    h = hashlib.sha1(cmd.encode("utf-8", "replace")).hexdigest()[:12] if isinstance(cmd, str) else ""
    msgs, ctx, stop = [], [], []
    for k, w in dict.fromkeys(hits):
        text = PITFALL_TEXT[k] % w
        if PITFALL_STOP.get(k) == "always" or k in PITFALL_STOP and f"{h}:{k}" not in st["ctx_warned"]:
            stop.append((k, text))
        if warn_once(st, f"pitfall:{pid}:{k}", text) and text not in msgs:
            msgs.append(text)
        if f"{h}:{k}" not in st["ctx_warned"]:
            st["ctx_warned"].append(f"{h}:{k}")
            if text not in ctx:
                ctx.append(text)
    if not (msgs or ctx or stop):
        return out
    out = dict(out or {})
    if stop and (out.get("hookSpecificOutput") or {}).get("permissionDecision") != "deny":
        again = "" if any(PITFALL_STOP[k] == "always" for k, _ in stop) else " · 틀린 판정이면 같은 명령을 그대로 다시 낸다"
        why = [t for _, t in stop]
        rest = [t for t in ctx if t not in why]    # 막은 꼴 밖의 경고 — 이미 '알렸다' 로 적혀 다시 나오지 않으니 여기서 함께 싣는다
        return {**out, **decision("deny", "fz-guard T-PITFALL: " + " · ".join(why) + again + "".join(f" · 함께 볼 것: {t}" for t in rest)
                                  + " · " + TURN_OFF % ("T-PITFALL", "T-PITFALL"))}
    if msgs:
        text = f"{WARN_PITFALL} — " + " · ".join(msgs) + " · 막지 않는다"
        out["systemMessage"] = " · ".join(x for x in (out.get("systemMessage"), text) if x)
    if ctx:
        hso = {"hookEventName": "PreToolUse", **(out.get("hookSpecificOutput") or {})}
        add = f"{WARN_PITFALL} — " + " · ".join(ctx) + " · 막지 않는다(이 명령을 그대로 둘지 고쳐 다시 돌릴지 정한다)"
        hso["additionalContext"] = "\n".join(x for x in (hso.get("additionalContext"), add) if x)
        out["hookSpecificOutput"] = hso
    return out


def open_window(st: dict, pid) -> None:
    if pid:
        st["window"] = {"promptId": pid, "approved": False, "unparseable": False}


def p4_allowed() -> str:
    """F-1176 — 승인 전에 부를 수 있는 플러그인 명령(PLUGIN_READ) — 거부 문구가 표를 베끼지 않고 그대로 읽는다."""
    return ", ".join(n + (f" {'|'.join(sorted(v))}" if isinstance(v, (set, frozenset)) else " --status <ledger>" if v else "") for n, v in PLUGIN_READ.items())


def p4_pre(inp: dict, env, st: dict, ti: dict, pid, paths=None):
    if autonomous(env):
        return None
    if not pid or pid not in st["prompts"]:        # 이 prompt 의 입력을 못 봤다(설치 전 시작 등) — 창 상태를 모른다
        if session_mode(inp.get("transcript_path")) == "headless":
            return None
        return warn_once(st, f"incomplete:{pid}", f"{WARN_INCOMPLETE} — 이 입력의 시작을 기록하지 못했다(설치 전 시작한 세션 등) · 차단하지 않는다")
    w = st.get("window")
    if not w or w.get("approved") or w.get("promptId") != pid:
        return None                                # ⛔ 창은 연 prompt 범위다 — 승인 없이 접은 /fz 가 다음 요청까지 막지 않는다
    mode = session_mode(inp.get("transcript_path"))
    if mode == "headless":
        return None
    if mode == "unknown":
        return warn_once(st, f"undecided-mode:{pid}", f"{WARN_UNDECIDED} — 실행 모드를 판정하지 못했다(transcript entrypoint 없음) · 차단하지 않는다")
    if w.get("unparseable"):
        return warn_once(st, f"undecided-answer:{pid}", f"{WARN_UNDECIDED} — Phase 4 답을 해석하지 못했다 · 차단하지 않는다")
    paths = paths_of(ti) if paths is None else paths
    if paths and all(exempt(p, env, inp.get("cwd")) for p in paths):
        return None                                # ⛔ 발견 등재(F-518) · Phase 0 WORK_DIR index.md(F-553)는 Phase 0~3 중에도 막지 않는다
    return decision("deny", P4_DENY % p4_allowed())


def record_answer(inp: dict, st: dict) -> None:
    w = st.get("window")
    if w:
        w["asked"] = True                          # F-451 — 승인 전 첫 질문(범위 질문 포함)을 냈다 · header 검사보다 먼저 남긴다
    ti = inp.get("tool_input") if isinstance(inp.get("tool_input"), dict) else {}
    qs = [q for q in ti.get("questions") or [] if isinstance(q, dict) and q.get("header") == PHASE4_HEADER]
    if not w or not qs:
        return                                     # 범위 질문 등 Phase 4 밖 질문은 승인이 아니다
    resp = inp.get("tool_response")
    # 라이브 관측용 — 응답 원본(2KB)과 판정을 창에 남긴다. 실제 모양이 파서와 다르면 verdict 가 unparseable 로 보인다
    raw = resp if isinstance(resp, str) else json.dumps(resp, ensure_ascii=False)
    w["lastResponse"] = {"type": type(resp).__name__, "raw": raw[:2000]}
    answers = parse_answers(resp)
    if answers is None and isinstance(ti.get("answers"), dict):
        answers = ti["answers"]
    if answers is None:
        w["unparseable"] = True
        w["lastResponse"]["verdict"] = "unparseable"
        return
    q = qs[0]
    labels = [o.get("label") for o in q.get("options") or [] if isinstance(o, dict)]
    # F-1063 — 하네스는 긴 질문의 답 키를 앞 토막 + `…` 로 자른다. 이 질문의 앞 토막인 키가 하나뿐이면 그 답이다(둘이면 어느 답인지 모른다)
    cut = [k for k in answers if isinstance(k, str) and len(k) > 1 and k.endswith("…") and str(q.get("question") or "").startswith(k[:-1])]
    same = [x for x in ti["questions"] if isinstance(x, dict) and cut and str(x.get("question") or "").startswith(cut[0][:-1])]   # 앞 토막이 같은 질문이 둘이면 한 키로 합쳐진다
    if len(cut) == 1 and len(same) == 1:
        answers = {q.get("question"): answers[cut[0]], **answers}
    if answers and q.get("question") not in answers and PHASE4_HEADER not in answers:
        # F-566 — 답은 왔는데 키가 질문 본문 · header 어느 쪽과도 맞지 않는다. 조용히 not-approved 로 떨어뜨리지 않고
        #    해석 불가와 같은 fail-open(경고 후 허용)으로 둔다 — verdict 로 어긋남을 남긴다
        w["unparseable"] = True
        w["lastResponse"]["verdict"] = "mismatch"
        return
    a = answers.get(q.get("question"), answers.get(PHASE4_HEADER))
    w["unparseable"] = False
    w["approved"] = isinstance(a, str) and a in labels and not NOT_APPROVAL.search(a)
    w["lastResponse"]["verdict"] = "approved" if w["approved"] else "not-approved"


def record_write(inp: dict, env, st: dict, ti: dict, pid) -> None:
    if not pid:
        return
    turn = turn_of(st, pid)
    text = LINK_OR_CODE.sub("", text_of(ti))      # F-565 — 링크 · 백틱으로만 든 스킬 이름은 교훈 토큰으로 세지 않는다
    for p in paths_of(ti):
        turn["writes"] = (turn["writes"] + [p])[-200:]
        if MEMORY_PATH.search(p) and (FINDING_ID.search(text) or (FZ_NAME.search(text) and LESSON_CUE.search(text))):
            turn["memoryLesson"] = True
        if registry_entry(p, env):
            turn["registryWrite"] = True


def on_stop(inp: dict, env, st: dict, pid, off: set, sid: str):
    if autonomous(env):
        return None                                # ⛔ 자율 실행은 P4 · FR · GP 모두 막지 않는다
    reasons, warns = [], []
    lam = inp.get("last_assistant_message") if isinstance(inp.get("last_assistant_message"), str) else ""
    w = st.get("window")
    turn = st["turns"].get(pid) or {}
    if turn.get("peer") and isinstance(turn.get("prComments"), list):   # 피어 리뷰 턴이 읽은 PR 은 이 세션에서 다시 묻지 않는다(이어지는 턴)
        st["fingerprints"].extend(fp for fp in (f"{sid}:PC:pr{n}" for n in turn["prComments"] if n != "?") if fp not in st["fingerprints"])
    p4 = "P4" not in off and pid in st["prompts"] and w and w.get("promptId") == pid and not w.get("approved")   # 시작을 못 본 prompt = p4_pre 와 같이 무차단
    fr_base = "FR" not in off and env.get("FZ_FINDINGS_ROOT") and not turn.get("registryWrite")
    fr = fr_base and turn.get("memoryLesson") and not entry_since(env, turn.get("start"))
    pc = (fr_base and not fr and turn.get("prComments") and not turn.get("peer") and not NO_FINDING.search(lam)
          and not entry_since(env, turn.get("start")))     # F-708 — 교훈 축(F-518)이 이미 막으면 한 사유만 낸다
    settle_review(st, env, sid)
    gp = "GP" not in off and turn.get("review") and not (st.get("gptReview") or {}).get("called") and not GPT_MARK.search(lam)
    long_answer = p4 and not w.get("asked") and len(lam) >= LONG_ANSWER
    lg = (language_drift(lam, env, inp.get("cwd")) if "LG" not in off and lam and pid in st["prompts"] and not turn.get("en")
          and not inp.get("stop_hook_active") and f"{sid}:LG:{pid}" not in st["fingerprints"] else None)   # 시작을 못 본 prompt = 무차단
    mode = session_mode(inp.get("transcript_path")) if (p4 or fr or pc or gp or lg) else ""
    if long_answer and mode != "headless":         # F-451 — 차단(P4)과 별개 축의 경고 · 이어진 Stop(stop_hook_active)에서도 1회 낸다
        m = warn_once(st, f"long-answer:{pid}", f"{WARN_LONG} — Phase 4 승인을 묻기 전에 긴 답({len(lam)}자)으로 턴을 끝냈다(F-451) · 차단하지 않는다")
        if m:
            warns.append(m["systemMessage"])
    if inp.get("stop_hook_active"):
        return {"systemMessage": " · ".join(warns)} if warns else None
    if p4:
        fp = f"{sid}:P4:{pid}"
        if mode == "interactive" and not w.get("unparseable"):
            if fp not in st["fingerprints"]:
                st["fingerprints"].append(fp)
                reasons.append(P4_STOP)
        elif mode == "unknown" or (mode == "interactive" and w.get("unparseable")):
            warns.append(f"{WARN_UNDECIDED} — Phase 4 승인을 판정하지 못했다 · Stop 을 막지 않는다")
    if fr and mode == "interactive":               # ⛔ headless 는 막지 않는다 · 모드 불명은 경고만(판정 불가 = 무차단)
        fp = f"{sid}:FR:{pid}"
        if fp not in st["fingerprints"]:
            st["fingerprints"].append(fp)
            reasons.append(FR_STOP)
    elif fr and mode == "unknown":
        warns.append(f"{WARN_UNDECIDED} — 실행 모드를 판정하지 못했다 · 기록 누락(F-518) Stop 을 막지 않는다")
    if pc and mode == "interactive":
        prs = turn["prComments"] if isinstance(turn["prComments"], list) else ["?"]
        fps = [f"{sid}:PC:{pid}" if n == "?" else f"{sid}:PC:pr{n}" for n in prs]   # 번호가 있으면 (세션, PR) 마다 한 번
        new = [fp for fp in fps if fp not in st["fingerprints"]]
        if new:
            st["fingerprints"].extend(new)
            reasons.append(PC_STOP)
    elif pc and mode == "unknown":
        warns.append(f"{WARN_UNDECIDED} — 실행 모드를 판정하지 못했다 · PR 코멘트 기록 누락(F-708) Stop 을 막지 않는다")
    if gp and mode == "interactive":               # ⛔ 기존 셋과 같게 interactive 한정 — 자율 run 은 면제다
        fp = f"{sid}:GP:{pid}"
        if fp not in st["fingerprints"]:
            st["fingerprints"].append(fp)
            reasons.append(GP_STOP)
    elif gp and mode == "unknown":
        warns.append(f"{WARN_UNDECIDED} — 실행 모드를 판정하지 못했다 · GPT 리뷰 누락(F-094) Stop 을 막지 않는다")
    if lg and mode == "interactive":               # F-860 — 기존 축과 같게 interactive 한정 · 모드 불명 · headless 는 막지 않는다
        st["fingerprints"].append(f"{sid}:LG:{pid}")
        reasons.append(LG_STOP % lg)
    out = {}
    if reasons:
        out = {"decision": "block", "reason": " ".join(reasons)}
    if warns:
        out["systemMessage"] = " · ".join(warns)
    return out or None


SKILL_BASE = re.compile(r"Base directory for this skill: (/\S+/skills/(fz[\w-]*))\s")
COMPACT_TAIL = 16 << 20                             # compact 직후 재주입 · 최근 호출만 본다 — 큰 세션도 끝 16MB 만 읽는다


INDEX_PATH = re.compile(r"(/[^\s'\"`]+/index\.md)(?![\w.])")
ACTIVE_PHASE = re.compile(r"^(?:##\s*Active Phase:\s*|[-*]\s*\*\*Active Phase\*\*\s*:\s*)(.*)$", re.M)
PHASE_HEAD = re.compile(r"`?(?:fz[-:])?([a-z][\w-]*)")         # 줄 머리 값(`code` · `fz-plan`)
PHASE_TOKEN = re.compile(r"(?<![\w-])(?=fz[-:]([a-z][\w-]*))")   # 줄 안 fz 토큰 — 겹쳐 잡아 `fz:fz-plan` 의 fz-plan 도 본다
INDEX_CAP = 64 << 10                                # index.md 는 앞 64KB 만 읽는다 — 머리(세션)와 Essential Context 가 앞에 있다


def _owned_phase(path: str, sid):
    """index.md → Active Phase 후보 튜플(소문자 · `fz-` 접두 뗌 · 줄 머리 값 다음 줄 안 fz 토큰 순 · 이 세션 소유인데 줄이 없으면 빈 튜플) ·
    머리 `세션:` 이 이 세션이 아니거나 읽지 못하면 None(다른 세션 · 옛 폴더 · `모름`)."""
    try:
        with open(path, "rb") as f:
            txt = f.read(INDEX_CAP).decode("utf-8", "replace")
    except OSError:
        return None
    own = re.search(r"^세션:\s*(\S+)", txt, re.M)
    if not own or not sid or own.group(1) != sid:
        return None
    m = ACTIVE_PHASE.search(txt)
    if not m:
        return ()
    head = PHASE_HEAD.match(m.group(1))
    return tuple(x.lower() for x in ([head.group(1)] if head else []) + PHASE_TOKEN.findall(m.group(1)))


def compact_reread(inp: dict) -> str:
    """F-800 — compact 뒤 진행 중이던 fz 스킬의 본문을 갖추라는 한 줄(SessionStart · source=compact). 본문이 실렸는지는 여기서 판정하지 않는다.
    transcript 끝에서 ① 이 세션이 마지막으로 쓴 index.md — Write · Edit 의 file_path · Bash 명령 안 경로로 언급된 것 중 이 세션 소유이고
    파일 시각이 가장 늦은 것(읽기는 시각을 바꾸지 않는다 — 다른 · 옛 index 를 읽기만 한 호출이 뒤에 있어도 쓴 쪽을 고른다)와 ② 마지막 fz 스킬 주입(user
    메시지의 text — 도구 결과 안 인용은 아니다)을 찾는다. index.md 머리 `세션:` 이 이 세션이고 Active Phase 가 주입 경로 옆 스킬
    폴더(fz-<값>)에 있으면 그 스킬을, 아니면 ② 를 낸다(주입이 오케스트레이터 fz 뿐이어도 단계 스킬을 가리킨다). 못 찾으면 조용하다."""
    tp = inp.get("transcript_path")
    if not isinstance(tp, str) or not tp:
        return ""
    with open(tp, "rb") as f:
        f.seek(0, 2)
        f.seek(max(0, f.tell() - COMPACT_TAIL))
        data = f.read()
    seen, base = {}, None
    for line in reversed(data.splitlines()):
        if b"Base directory for this skill: " not in line and b"index.md" not in line:
            continue
        try:
            rec = json.loads(line)
        except ValueError:
            continue
        c = (rec.get("message") or {}).get("content")
        if rec.get("type") == "assistant" and isinstance(c, list):
            for b in c:
                ti = b.get("input") if isinstance(b, dict) and b.get("type") == "tool_use" else None
                if not isinstance(ti, dict):
                    continue
                cands = [ti.get("file_path")] if b.get("name") in ("Write", "Edit") else []
                if b.get("name") == "Bash" and isinstance(ti.get("command"), str):
                    cands = INDEX_PATH.findall(ti["command"])   # 한 명령의 경로 전부 — 마지막 하나만 보면 쓰고 읽은 명령에서 틀린다
                seen.update((x, None) for x in cands if isinstance(x, str) and x.endswith("/index.md"))
        if rec.get("type") == "user" and base is None:
            texts = [c] if isinstance(c, str) else [b.get("text") for b in c if isinstance(b, dict) and b.get("type") == "text"] if isinstance(c, list) else []
            for t in texts:
                m = SKILL_BASE.match(t or "")
                if m and os.path.isfile(os.path.join(m.group(1), "SKILL.md")):
                    base = m
                    break
    if base is None:
        return ""
    owned = []
    for x in seen:
        try:
            if _owned_phase(x, inp.get("session_id")) is not None:
                owned.append((os.path.getmtime(x), x))
        except OSError:
            pass
    index = max(owned)[1] if owned else None
    skill, path, why = base.group(2), base.group(1), "진행 중이던 fz 스킬"
    for phase in (_owned_phase(index, inp.get("session_id")) or ()) if index else ():   # 스킬 폴더가 있는 첫 후보
        cand = os.path.join(os.path.dirname(base.group(1)), "fz-" + phase)
        if os.path.isfile(os.path.join(cand, "SKILL.md")):
            skill, path, why = "fz-" + phase, cand, f"이 세션 작업 폴더 index.md 의 Active Phase(`{phase}`)"
            break
    ctx = (f"fz-guard: compact 뒤 — {why} `{skill}` 의 본문이 이 대화에 끝까지 다시 실려 있으면 그것을 쓴다. 없거나 잘렸으면 산출물(계획 · "
           f"원장 · 코드)을 쓰기 전에 `{path}/SKILL.md` 를 Read 한다(F-800)")
    return json.dumps({"hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": ctx}}, ensure_ascii=False)


def handle(inp: dict, env, st: dict, off: set, sid: str):
    ev, pid = inp.get("hook_event_name"), inp.get("prompt_id")
    name = inp.get("tool_name") if isinstance(inp.get("tool_name"), str) else ""
    ti = inp.get("tool_input") if isinstance(inp.get("tool_input"), dict) else {}
    if ev == "UserPromptSubmit":
        tok = first_token(inp.get("prompt"))
        if pid and pid not in st["prompts"]:
            st["prompts"].append(pid)
        if pid:
            turn_of(st, pid)["start"] = time.time()   # F-518 — FR 이 이 턴에 쓰인 레지스트리 항목을 파일 시각으로 가린다(entry_since)
        if pid and isinstance(inp.get("prompt"), str) and EN_REQUEST.search(inp["prompt"]):
            turn_of(st, pid)["en"] = True          # F-860 — 영어 답을 명시한 턴은 언어 표류로 막지 않는다
        if tok.startswith("/") and fz_marker(tok):
            st["fzSession"] = True
        if opens_window(tok):
            open_window(st, pid)
        if opens_window(tok) or tok.lstrip("/") in REVIEW_SKILLS:
            st["gptReview"] = st["gptTodo"] = None   # F-1411 — 사용자가 직접 연 일은 새 리뷰다
        if tok.lstrip("/") in REVIEW_SKILLS and pid:
            turn_of(st, pid)["review"] = True     # F-094 — 이 턴은 fz-review 다
        if tok.lstrip("/") in PEER_SKILLS and pid:
            turn_of(st, pid)["peer"] = True       # F-708 면제 — 피어 리뷰 턴
            peer_prs(st, sid, inp.get("prompt"))  # 명령 인자의 PR 은 이 세션에서 묻지 않는다(첫 읽기가 다음 턴이어도)
        return None
    if ev == "PreToolUse":
        if name == "Skill":
            skill = ti.get("skill") if isinstance(ti.get("skill"), str) else ""
            if fz_marker(skill):
                st["fzSession"] = True
            if skill in REVIEW_SKILLS and pid:
                turn_of(st, pid)["review"] = True
            if skill in PEER_SKILLS and pid:
                turn_of(st, pid)["peer"] = True
                peer_prs(st, sid, ti.get("args"))
            return None
        if name == "Bash":
            cmd = ti.get("command") if isinstance(ti.get("command"), str) else ""
            events = review_events(cmd) if pid else []
            if events:
                settle_review(st, env, sid)
                st["gptTodo"] = [st.get("gptReview"), events]
            for k, folder in events:
                mark_review(st, k, folder)   # F-094 · F-1411 — 부른 사실만 본다(출력은 Bash 라 PostToolUse 로 못 본다)
            prs = pr_comment_reads(cmd) if pid and st["fzSession"] else None
            if prs:
                mark_pr_comments(turn_of(st, pid), prs)   # F-708 — fz 턴이 PR 코멘트 · 리뷰를 읽었다(명령 자리의 gh 만)
            writes, targets = bash_write(cmd, inp.get("cwd"))
            if writes and "P4" not in off:
                return p4_pre(inp, env, st, ti, pid, paths=targets)
            return None
        if write_tool(name) and "GP" not in off:
            hits = wording_hits(ti, inp.get("cwd"))
            if hits:
                return decision("deny", GP_DENY + " | ".join(h[:120] for h in hits[:3]))
        if pid and st["fzSession"] and PR_COMMENT_TOOLS.match(name):
            mark_pr_comments(turn_of(st, pid), [ti.get("pull_number") or ti.get("pullNumber")])   # F-708 — GitHub MCP 로 읽은 코멘트 · 리뷰
        if name in AGENT_TOOLS:
            if "AG" in off or not st["fzSession"]:
                return None
            kind = ti.get("subagent_type") if isinstance(ti.get("subagent_type"), str) and ti.get("subagent_type") else "general-purpose"
            if kind in LEAD_DIRECT_AGENTS:
                return None
            if kind in ALLOW_AGENTS or autonomous(env):
                return None
            mode = session_mode(inp.get("transcript_path"))
            if mode == "headless":
                return None                        # ⛔ -p 에는 답할 사람이 없다 — ask 는 사실상 거부다(공식 훅 문서)
            if mode == "unknown":
                return warn_once(st, f"undecided-agent:{pid}", f"{WARN_UNDECIDED} — 실행 모드를 판정하지 못했다 · 에이전트({kind}) 확인을 묻지 않는다")
            return warn_once(st, f"ag:{pid}:{kind}", f"fz-guard AG(F-058 · F-119): fz 세션에서 허용 목록 밖 에이전트({kind})를 띄운다. "
                                                     f"fz 위임은 Workflow 경유가 규칙이다(선택 플러그인 에이전트 {len(ALLOW_AGENTS)}종 · "
                                                     f"Lead 가 직접 띄우는 fz 에이전트 {len(LEAD_DIRECT_AGENTS)}종만 예외) · 막지 않는다")
        if p4_tool(name) and "P4" not in off:
            return p4_pre(inp, env, st, ti, pid)
        return None
    if ev == "PostToolUse":
        if name == "AskUserQuestion":
            record_answer(inp, st)
        elif name == "Skill":
            # F-895 — 창은 스킬 본문이 실제로 로드된 뒤에 연다. 다른 훅이 PreToolUse 에서 거부한 호출은 PostToolUse 도
            #    PostToolUseFailure 도 오지 않는다(transcript 실측) — 시도(PreToolUse)에서 열면 돌지 않은 /fz 의 승인을 Stop 이 요구한다
            if ti.get("skill") in ("fz", "fz:fz"):
                open_window(st, pid)
        elif name == "Read":                      # run() 이 fz-review · fz-peer-review SKILL.md 만 들여보낸다
            fp = ti.get("file_path") if isinstance(ti.get("file_path"), str) else ""
            if pid and PEER_SKILL_FILE.search(fp) and st["fzSession"]:
                turn_of(st, pid)["peer"] = True    # F-708 면제 — /fz 가 Read 로 도는 피어 리뷰 턴
            elif pid and (st.get("window") or {}).get("promptId") == pid:
                turn_of(st, pid)["review"] = True  # F-094 — /fz 창 안에서 SKILL.md 를 읽어 도는 fz-review
        elif write_tool(name):
            record_write(inp, env, st, ti, pid)
        return None
    if ev == "Stop":
        return on_stop(inp, env, st, pid, off, sid)
    return None


def run(stdin_text: str, env) -> tuple:
    """훅 한 번 — (stdout, stderr). ⛔ 어떤 오류도 결정으로 새지 않는다(fail-open)."""
    try:
        inp = json.loads(stdin_text)
    except ValueError:
        return "", "fz-guard diag: 입력이 JSON 이 아니다 — 통과(fail-open)"
    if not isinstance(inp, dict):
        return "", "fz-guard diag: 입력이 JSON 객체가 아니다 — 통과(fail-open)"
    sid = re.sub(r"[^A-Za-z0-9_.-]", "_", str(inp.get("session_id") or ""))[:128]
    if not sid:
        return "", "fz-guard diag: session_id 가 없다 — 통과(fail-open)"
    pp, diag, tp, fast = None, "", [], None
    if inp.get("hook_event_name") == "SessionStart":   # F-800 — 상태를 열지 않는다 · 끄기 플래그(all)만 본다
        try:
            if inp.get("source") != "compact" or disabled_rules(env, state_dir(env))[0] >= set(RULES):
                return "", ""
            return compact_reread(inp), ""
        except Exception as e:                     # noqa: BLE001 — 훅은 세션을 막지 않는다
            return "", f"fz-guard diag: compact 재독 안내 오류 {type(e).__name__} — 통과(fail-open)"
    if threads_opened_early(inp, env):             # F-1182 — 스레드 본문을 Lead 발견 전에 여는 읽기
        return json.dumps(decision("deny", THREADS_DENY), ensure_ascii=False), ""
    if inp.get("hook_event_name") == "PreToolUse" and inp.get("tool_name") in ("Read", "Grep"):
        return "", ""                              # 다른 읽기는 여기서 끝난다 — 상태를 열지 않는다
    if inp.get("hook_event_name") == "PostToolUse" and inp.get("tool_name") == "Read":
        ti = inp.get("tool_input") if isinstance(inp.get("tool_input"), dict) else {}
        if not (isinstance(ti.get("file_path"), str) and (REVIEW_SKILL_FILE.search(ti["file_path"]) or PEER_SKILL_FILE.search(ti["file_path"]))):
            return "", ""                          # ⛔ 다른 Read 는 상태를 열지 않는다 — 모든 Read 에 훅이 붙는다
        if isinstance(inp.get("agent_id"), str) and inp["agent_id"]:
            return "", ""                          # F-769 — 하위 에이전트의 Read 는 분석 대상을 읽은 것이다(리뷰 실행은 Lead 가 스킬 지침을 읽을 때)
    if inp.get("hook_event_name") == "PreToolUse" and inp.get("tool_name") == "Bash":
        ti = inp.get("tool_input") if isinstance(inp.get("tool_input"), dict) else {}
        cmd = ti.get("command")
        try:                                       # F-024 보호 경로 — 상태 파일 없이 판정한다(설정이 비면 아무 일도 없다)
            roots, diag = protected_roots(env)
            if roots and isinstance(cmd, str) and not disabled_rules(env, state_dir(env))[0] >= set(RULES):
                hit = protected_hit(cmd, inp.get("cwd"), roots)
                pp = decision("ask", PP_ASK + hit) if hit else None
        except Exception as e:                     # noqa: BLE001 — 훅은 세션을 막지 않는다
            diag = f"보호 경로 판정 오류 {type(e).__name__}"
        diag = f"fz-guard diag: {diag} — 통과(fail-open)" if diag else ""
        try:                                       # F-1030 — 검사 뒤 `;` · 줄바꿈으로 이은 바깥 쓰기(상태 없는 순수 판정 · deny 사유는 모델에 닿는다)
            cw = check_write_chain(cmd) if isinstance(cmd, str) and shell_tokens is not None \
                and "CW" not in disabled_rules(env, state_dir(env))[0] else None
        except Exception:                          # noqa: BLE001 — 훅은 세션을 막지 않는다
            cw = None
        if cw:
            return json.dumps(decision("deny", CW_DENY % cw), ensure_ascii=False), diag
        tp = pitfall_hits(cmd, inp.get("cwd")) + long_foreground(ti)    # T-pitfall — 상태 · 잠금 없는 순수 판정(아래 조기 반환 앞)
        if isinstance(inp.get("agent_id"), str) and inp["agent_id"]:
            tp = [h for h in tp if h[0] != "cd"]   # F-1384 — 하위 에이전트의 작업 폴더는 호출마다 되돌아간다(다른 꼴은 그대로 낸다)
        if not isinstance(cmd, str) or not (bash_write(cmd, inp.get("cwd"))[0] or review_events(cmd) or PR_COMMENTS.search(cmd)):
            fast = json.dumps(pp, ensure_ascii=False) if pp else ""
            if not tp:
                return fast, diag                  # ⛔ 읽는 Bash 는 상태를 열지 않는다 — 모든 세션의 모든 Bash 에 잠금 · 저장이 붙지 않게
            # 함정 꼴이 든 읽기만 상태 경로로 간다(경고 1회 판정). 상태 경로가 실패해도 보호 경로 ask(fast)는 그대로 낸다
    if inp.get("hook_event_name") == "PreToolUse" and inp.get("tool_name") == "Workflow":
        try:                                       # F-1233 — 끔 신호 없는 Workflow(상태 · 잠금 · fz 세션 표지 없는 판정 · handle 의 P4 보다 먼저 · deny 사유는 모델에 닿는다)
            wti = inp.get("tool_input") if isinstance(inp.get("tool_input"), dict) else {}
            wf = "WF" not in disabled_rules(env, state_dir(env))[0] and wf_off_check(wti)
        except Exception:                          # noqa: BLE001 — 훅은 세션을 막지 않는다
            wf = None
        if wf:
            return json.dumps(decision("deny", WF_DENY), ensure_ascii=False), ""
    if inp.get("hook_event_name") == "PreToolUse" and egress_tool(inp.get("tool_name")):
        return egress_verdict(inp, env)            # F-1217 EX — 상태 · 잠금 앞에서 판정하고 여기서 끝낸다(다른 프로세스가 잠금을 쥐어도 판정은 그대로)
    try:
        timeout = float(env.get("FZ_GUARD_LOCK_TIMEOUT") or LOCK_TIMEOUT)
    except ValueError:
        timeout = LOCK_TIMEOUT
    try:                                           # ⛔ 상태 폴더 해석 · 끄기 판정도 안쪽 — `~없는사용자/x` 도 exit 0 + 진단
        sdir = state_dir(env)
        if inside_plugin(sdir):
            return fast or "", f"fz-guard diag: 상태 폴더가 플러그인 안이다({sdir}) — 쓰지 않고 통과(fail-open)"
        off, why = disabled_rules(env, sdir)
        if off >= set(RULES):
            return "", (f"fz-guard diag: {why}" if why else "")
        sdir.mkdir(parents=True, exist_ok=True)
        with locked(sdir, sid, timeout):
            if inp.get("hook_event_name") == "UserPromptSubmit":
                prune(sdir, sid)                   # F-564 — 입력마다 한 번(도구 사건마다 돌리지 않는다)
            path = sdir / f"{sid}.json"
            st = load_state(path)
            out = handle(inp, env, st, off, sid)
            if tp and "T-PITFALL" not in off:
                out = pitfall_warn(out, st, inp.get("prompt_id"), tp, cmd)
            trim(st)
            save_state(path, st)
    except LockTimeout:
        return fast or "", f"fz-guard diag: 상태 잠금을 {timeout}s 안에 잡지 못했다 — 통과(fail-open)"
    except OSError as e:
        return fast or "", f"fz-guard diag: 상태를 읽거나 쓰지 못했다({type(e).__name__}) — 통과(fail-open)"
    except Exception as e:                         # noqa: BLE001 — 훅은 세션을 막지 않는다
        return fast or "", f"fz-guard diag: 내부 오류 {type(e).__name__} — 통과(fail-open)"
    if pp and ((out or {}).get("hookSpecificOutput") or {}).get("permissionDecision") != "deny":
        hso = {**((out or {}).get("hookSpecificOutput") or {}), **pp["hookSpecificOutput"]}
        out = {**(out or {}), **pp, "hookSpecificOutput": hso}   # 보호 경로 ask 는 P4 deny 를 덮지 않는다 · 모델 칸 경고(additionalContext)는 남긴다(F-1036)
    return (json.dumps(out, ensure_ascii=False) if out else ""), (diag if fast is not None else "")


# ── 보조 모드 ──────────────────────────────────────────────────────
def check_allowlist(path: str) -> int:
    from agent_tables import LEAD_TABLE_HEADER, allowlist_from   # 저장소에서만 부르는 보조 모드 — 훅 경로는 싣지 않는다
    try:
        md = pathlib.Path(path).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as e:
        print(f"UNRUN: 표를 읽지 못했다 — {e}")
        return 2
    names, lead = allowlist_from(md), allowlist_from(md, LEAD_TABLE_HEADER)
    if not names:
        print("UNRUN: 채택 표('스폰 방식' 헤더)를 찾지 못했다")
        return 2
    bad = set(names) != ALLOW_AGENTS
    if bad:
        print(f"MISMATCH: 표만 {sorted(set(names) - ALLOW_AGENTS)} · guard 만 {sorted(ALLOW_AGENTS - set(names))}")
    if set(lead) != LEAD_DIRECT_AGENTS:            # Lead 직접 표가 없어도 불일치다(표 없음 = guard 만 쪽에 이름이 남는다)
        print(f"MISMATCH: Lead 직접 표만 {sorted(set(lead) - LEAD_DIRECT_AGENTS)} · guard 만 {sorted(LEAD_DIRECT_AGENTS - set(lead))}")
        bad = True
    if bad:
        return 1
    print(f"ALLOWLIST OK — {len(names)}종 · Lead 직접 {len(lead)}종")
    return 0


def make_synthetic(size: int, out: str, marker: bool) -> None:
    head = [{"type": "permission-mode", "permissionMode": "default", "sessionId": "synthetic"},
            dict({"type": "attachment", "sessionId": "synthetic", "cwd": "/srv/demo"}, **({"entrypoint": "cli"} if marker else {}))]
    data = "".join(json.dumps(r) + "\n" for r in head).encode()
    filler = (json.dumps({"type": "assistant", "message": {"content": "x" * 4000}}) + "\n").encode()
    chunk = filler * ((8 << 20) // len(filler))
    with open(out, "wb") as f:
        f.write(data[:size])
        left = size - min(size, len(data))
        while left > 0:
            piece = chunk[:left]
            f.write(piece)
            left -= len(piece)
    print(f"made bytes={size} marker={'yes' if marker else 'no'}")


def bench(path: str) -> None:
    t = time.perf_counter()
    mode = session_mode(path)
    print(f"mode={mode} elapsed_ms={int((time.perf_counter() - t) * 1000)}")


# ── self-test ──────────────────────────────────────────────────────
def self_test() -> int:
    """합성 입력만 쓴다. ⛔ 환경을 상속하지 않는다 — HOME · FZ_RUN_STATE 를 임시 폴더로 새로 짓는다(실제 상태 오염 · 셸 변수 누수 차단)."""
    from unittest import mock
    results = []
    PY_LONG_SEEN["python3"] = True   # 셀은 긴 한글 줄을 못 읽는 python 을 가정한다 — 잰 값은 f1239-py-measured 가 본다
    tmp = pathlib.Path(tempfile.mkdtemp(prefix="fz-guard-test-"))
    fx = PLUGIN_ROOT / "tests" / "fixtures"
    t_cli, t_sdk, t_none = fx / "transcript-cli.jsonl", fx / "transcript-sdk-cli.jsonl", fx / "transcript-no-entrypoint.jsonl"
    mem = "/home/u/.claude/projects/-srv-demo/memory/feedback_lesson.md"
    reg = "/srv/data/fz-findings/entries/F-601-sample.md"

    def case(name, ok, got=""):
        results.append(bool(ok))
        print(f"PASS {name}" if ok else f"FAIL {name} — {got}")

    def env_for(tag, **extra):
        e = {"HOME": str(tmp / tag / "home"), "FZ_RUN_STATE": str(tmp / tag / "runs"), "PATH": os.environ.get("PATH", "/usr/bin:/bin")}
        e.update(extra)
        return e

    class S:
        def __init__(self, tag, sid="s1", transcript=t_cli, **extra):
            self.env, self.sid, self.tr, self.pid, self.err = env_for(tag, **extra), sid, str(transcript), None, ""

        def send(self, ev, **kw):
            inp = {"session_id": self.sid, "transcript_path": self.tr, "cwd": "/srv/demo", "hook_event_name": ev, **kw}
            if self.pid:
                inp.setdefault("prompt_id", self.pid)
            out, self.err = run(json.dumps(inp), self.env)
            return json.loads(out) if out else None

        def prompt(self, text, pid):
            self.pid = pid
            return self.send("UserPromptSubmit", prompt=text)

        def pre(self, tool, ti=None):
            return self.send("PreToolUse", tool_name=tool, tool_input=ti or {}, tool_use_id="t")

        def post(self, tool, ti=None, resp=None):
            return self.send("PostToolUse", tool_name=tool, tool_input=ti or {}, tool_response=resp if resp is not None else {}, tool_use_id="t")

        def stop(self, active=False, msg=None):
            return self.send("Stop", stop_hook_active=active, **({"last_assistant_message": msg} if msg is not None else {}))

    def kind(o):
        return ((o or {}).get("hookSpecificOutput") or {}).get("permissionDecision")

    def warned(o, tag):
        return tag in ((o or {}).get("systemMessage") or "")

    def blocked(o):
        return (o or {}).get("decision") == "block"

    @contextlib.contextmanager
    def login_shell(path):                          # print 판정은 SHELL 을 본다 — 셀이 값을 정하고 끝나면 되돌린다(None = 지운다)
        old = os.environ.get("SHELL")
        if path is None:
            os.environ.pop("SHELL", None)
        else:
            os.environ["SHELL"] = path
        try:
            yield
        finally:
            if old is None:
                os.environ.pop("SHELL", None)
            else:
                os.environ["SHELL"] = old

    W = {"file_path": "/srv/demo/a.swift", "content": "x"}

    def last_response(s):
        st = load_state(pathlib.Path(s.env["FZ_RUN_STATE"]) / "fz-guard" / f"{s.sid}.json")
        return (st.get("window") or {}).get("lastResponse") or {}
    Q = "파이프라인을 승인할까?"

    def p4q(header=PHASE4_HEADER, extra=()):
        opts = [{"label": "full (Recommended)", "description": "d"}, {"label": "light", "description": "d"},
                {"label": "커스텀 구성", "description": "d"}] + [{"label": x, "description": "d"} for x in extra]
        return {"questions": [{"question": Q, "header": header, "multiSelect": False, "options": opts}]}

    def answered(s, label, header=PHASE4_HEADER, extra=(), as_text=False):
        ti = p4q(header, extra)
        resp = {"questions": ti["questions"], "answers": {Q: label} if label is not None else {}}
        return s.post("AskUserQuestion", ti, json.dumps(resp, ensure_ascii=False) if as_text else resp)

    def fz(tag, **kw):
        s = S(tag, **kw)
        s.prompt("/fz 계획 세워줘", "p1")
        return s

    cells = []
    cell = cells.append

    @cell
    def c1():
        s = fz("c1")
        o = s.pre("Write", W)
        w = S("c1w")
        w.prompt("<command-name>/fz:fz</command-name>\n<command-args>x</command-args>", "p1")
        case("p4-write-before-approval-denied", kind(o) == "deny" and "Phase 4" in o["hookSpecificOutput"]["permissionDecisionReason"]
             and kind(w.pre("Edit", W)) == "deny", o)

    @cell
    def c2():
        case("p4-serena-write-before-approval-denied", kind(fz("c2").pre("mcp__plugin_fz_serena__replace_symbol_body", {"relative_path": "a.swift"})) == "deny")

    @cell
    def c3():
        case("p4-xcode-write-before-approval-denied", kind(fz("c3").pre("mcp__xcode__XcodeWrite", {"filePath": "/srv/demo/a.swift"})) == "deny")

    @cell
    def c3b():                                     # 서버 등록명이 xcode 가 아니어도(다른 이름 · 플러그인 접두 · 대문자) 같은 쓰기 도구다
        s = fz("c3b")
        got = [kind(s.pre(t, {"filePath": "/srv/demo/a.swift"})) for t in
               ("mcp__xcodemcp__XcodeWrite", "mcp__plugin_xcode_xcode__XcodeWrite", "mcp__Xcode__XcodeUpdate")]
        case("p4-xcode-other-server-name-write-denied", got == ["deny"] * 3, got)

    @cell
    def c4():
        case("p4-workflow-before-approval-denied", kind(fz("c4").pre("Workflow", {"scriptPath": "/srv/w.js"})) == "deny")

    @cell
    def c5():
        s = S("c5")
        s.prompt("계획부터 해줘", "p1")
        before = s.pre("Write", W)
        s.pre("Skill", {"skill": "fz:fz"})
        s.post("Skill", {"skill": "fz:fz"})
        case("p4-skill-fz-opens-window", before is None and kind(s.pre("Write", W)) == "deny", before)

    @cell
    def f895():
        # F-895 — 다른 훅이 PreToolUse 에서 거부한 Skill fz 는 PostToolUse 가 오지 않는다(실측) — 창을 열지 않는다(쓰기 통과 · Stop 무차단).
        #    실행된 호출(PostToolUse)만 창을 열고, hooks.json 이 PostToolUse Skill 을 들여보내야 라이브에서도 열린다
        s = S("f895a")
        s.prompt("계획부터 해줘", "p1")
        s.pre("Skill", {"skill": "fz:fz"})
        refused = [s.pre("Write", W), s.stop()]
        r = S("f895b")
        r.prompt("계획부터 해줘", "p1")
        r.pre("Skill", {"skill": "fz:fz"})
        r.post("Skill", {"skill": "fz:fz"})
        ran_w, ran_stop = r.pre("Write", W), r.stop()
        hooks = json.loads((PLUGIN_ROOT / "hooks" / "hooks.json").read_text(encoding="utf-8"))["hooks"]
        routed = any(re.compile(h["matcher"]).search("Skill") for h in hooks.get("PostToolUse", []) if h.get("matcher"))
        case("f895-refused-skill-fz-opens-no-window — PreToolUse 만 온 Skill fz(다른 훅의 거부)는 창을 열지 않는다 · PostToolUse 가 오면 연다 · "
             "hooks.json PostToolUse matcher 가 Skill 을 들여보낸다",
             refused == [None, None] and kind(ran_w) == "deny" and blocked(ran_stop) and routed, f"{refused} · {ran_w} · {ran_stop} · {routed}")

    @cell
    def c6():
        s = fz("c6")
        answered(s, "full (Recommended)")
        lr = last_response(s)
        case("p4-after-phase4-approved-allowed", s.pre("Write", W) is None and lr.get("verdict") == "approved" and "answers" in lr.get("raw", ""), lr)

    @cell
    def c7():
        s = fz("c7")
        answered(s, "full (Recommended)", header="범위")
        case("p4-scope-question-not-approval", kind(s.pre("Write", W)) == "deny")

    @cell
    def c8():
        s = fz("c8")
        answered(s, "커스텀 구성")
        case("p4-custom-config-answer-not-approval", kind(s.pre("Write", W)) == "deny")

    @cell
    def c9():
        s = fz("c9")
        answered(s, "그냥 알아서 해줘")
        case("p4-free-text-answer-not-approval", kind(s.pre("Write", W)) == "deny")

    @cell
    def c10():
        s = fz("c10")
        answered(s, None)
        o = s.pre("Write", W)
        case("p4-rejected-question-not-approval", kind(o) == "deny" and not warned(o, WARN_UNDECIDED), o)

    @cell
    def c11():
        s = fz("c11")
        answered(s, "중단", extra=("중단",))
        case("p4-cancel-answer-not-approval", kind(s.pre("Write", W)) == "deny")

    @cell
    def c12():
        s = fz("c12")
        answered(s, "full (Recommended)")
        s.prompt("/fz 다른 일", "p2")
        case("p4-prior-approval-not-reused", kind(s.pre("Write", W)) == "deny")

    @cell
    def c13():
        s = fz("c13", FZ_AUTONOMY="autonomous")
        case("p4-autonomous-allowed", s.pre("Write", W) is None and s.stop() is None)

    @cell
    def c14():
        s = fz("c14", transcript=t_sdk)
        case("p4-headless-entrypoint-allowed", s.pre("Write", W) is None and s.stop() is None)

    @cell
    def c15():
        o = fz("c15", transcript=t_none).pre("Write", W)
        case("p4-mode-unknown-warns", kind(o) is None and warned(o, WARN_UNDECIDED), o)

    @cell
    def c16():
        o = fz("c16", transcript=t_none).stop()
        case("p4-mode-unknown-stop-not-blocked", not blocked(o) and warned(o, WARN_UNDECIDED), o)

    @cell
    def c17():
        s = S("c17")
        s.prompt("버그 고쳐줘", "p1")
        case("p4-no-fz-window-allowed", s.pre("Write", W) is None and s.stop() is None)

    @cell
    def c18():
        s = fz("c18")
        case("p4-finding-write-allowed", s.pre("Write", {"file_path": reg, "content": "x"}) is None and kind(s.pre("Write", W)) == "deny")

    def B(cmd):
        return {"command": cmd, "description": "d"}

    @cell
    def f119a():
        s = fz("f119a")
        got = [kind(s.pre("Bash", B(c))) for c in ("echo x > a.swift", "printf y >> /srv/demo/b.swift", 'make 2>&1 >"$T/o0"', "cmd &> out.log")]
        case("f119-bash-redirect-denied", got == ["deny"] * 4, got)

    @cell
    def f119b():
        s = fz("f119b")
        got = [kind(s.pre("Bash", B(c))) for c in ("sed -i '' 's/a/b/' a.swift", "sed -i.bak -e 's/x/y/' f.md",
                                                     "find . -name '*.md' | xargs sed -i 's/a/b/'")]
        case("f119-bash-sed-i-denied", got == ["deny"] * 3, got)

    @cell
    def f119c():
        s = fz("f119c")
        got = [kind(s.pre("Bash", B(c))) for c in ("echo x | tee a.swift", "echo x | tee -a /srv/demo/log.txt")]
        case("f119-bash-tee-denied", got == ["deny"] * 2, got)

    @cell
    def f119d():
        s = fz("f119d")
        got = [kind(s.pre("Bash", B(c))) for c in ("cat > a.swift <<'EOF'\nlet x = 1\nEOF",
                                                     "python3 - <<'EOF'\nopen('a.swift', 'w').write('x')\nEOF",
                                                     "node <<EOF\nrequire('fs').writeFileSync('a', 'x')\nEOF")]
        case("f119-bash-heredoc-denied", got == ["deny"] * 3, got)

    @cell
    def f119e():
        hooks = json.loads((PLUGIN_ROOT / "hooks" / "hooks.json").read_text(encoding="utf-8"))["hooks"]
        rx = [re.compile(h["matcher"]) for h in hooks.get("PreToolUse", []) if h.get("matcher")]
        hit = lambda name: any(r.search(name) for r in rx)
        case("f119-hook-routes-bash", bool(rx) and hit("Bash") and hit("Write") and hit("Read") and not hit("BashOutput"),
             [r.pattern for r in rx])

    @cell
    def f368():
        s = fz("f368")
        reads = ["cat a.swift", 'grep -n "a > b" a.swift 2>/dev/null', "ls -la > /dev/null 2>&1", "git status 2>&1 | head -5",
                 "cat <<'EOF'\nprint(1 > 0)\nEOF", "sed -n 1,5p a.swift", "echo x | tee /dev/null", "jq '.a > 1' f.json",
                 "awk -F'\\t' '$1>3' f.tsv", "git log --format=x 2>&1 | grep -v '=>'"]
        got = [s.pre("Bash", B(c)) for c in reads]
        answered(s, "full (Recommended)")
        after = s.pre("Bash", B("echo x > a.swift"))
        case("f368-bash-read-allowed", got == [None] * len(reads) and after is None, f"{got} · 승인 뒤 {after}")

    @cell
    def f119f():
        s = fz("f119f")
        reads = ['[[ "$a" > "$b" ]] && echo y', "(( count > 0 )) && echo ok", "echo $(( 3 > 2 ))", "[ a \\> b ] && echo y",
                 '[[\n  "$a" > "$b"\n]] && echo y']                          # 여러 줄 비교식
        got = [s.pre("Bash", B(c)) for c in reads]
        real = kind(s.pre("Bash", B("[ $a > $b ] && echo y")))
        # 실제로 쓰는 꼴 — 비교식 안 치환 · 치환 안 서브셸 · 큰따옴표 안 치환 · 역슬래시 짝 뒤 `>`(bash 는 리다이렉트로 본다)
        writes = ["[[ $(printf x > /tmp/p4-example.txt) == x ]]", "[[ $( (printf x) > /tmp/p4-example.txt) == x ]]",
                  '[[ "$(printf x > /tmp/p4-example.txt)" == x ]]', "printf x \\\\> /tmp/p4-example.txt"]
        inner = [kind(s.pre("Bash", B(c))) for c in writes]
        inner = "deny" if inner == ["deny"] * len(writes) else inner
        case("f119-bash-test-comparison-allowed", got == [None] * len(reads) and real == "deny" and inner == "deny",
             f"{got} · 홑대괄호 {real} · 치환 안 쓰기 {inner}")

    @cell
    def f553a():
        s = fz("f553a")
        got = [s.pre("Write", {"file_path": "/srv/demo/TKT-1234/index.md", "content": "x"}),
               s.pre("Write", {"file_path": "/srv/demo/NOTASK-20261109/index.md", "content": "x"}),
               s.pre("Bash", B("mkdir -p /srv/demo/TKT-1234 && cat > /srv/demo/TKT-1234/index.md <<'EOF'\n# x\nEOF")),
               s.pre("Write", {"file_path": "/srv/demo/NOTASK-20261110-wave3/index.md", "content": "x"})]   # 같은 날 다른 작업(접미 이름)
        case("f553-phase0-workdir-allowed", got == [None] * 4, got)

    @cell
    def f553b():
        s = fz("f553b")
        got = [kind(s.pre("Write", {"file_path": p, "content": "x"})) for p in (
            "/srv/demo/TKT-1234/plan.md", "/srv/demo/src/index.md", "/srv/other/TKT-1234/index.md",
            "/srv/demo/TKT-1234/../a.swift", "/srv/demo/x/TKT-1234/index.md", "/srv/demo/NOTASK-20261110-/index.md",
            "/srv/demo/x/NOTASK-20261110-a/index.md", "/srv/other/NOTASK-20261110-a/index.md")]
        case("f553-outside-workdir-still-denied", got == ["deny"] * 8, got)

    @cell
    def r4_workdir_grid():
        names = {"TKT-1234": True, "NOTASK-20261110": True, "NOTASK-20261110-wave3": True, "NOTASK-20261110-": False, "NOTASK-2026111": False,
                 "notask-20261110": False}
        spots = {"/srv/demo": True, "/srv/demo/x": False, "/srv/other": False}
        s, bad = fz("r4wd"), []
        for n, name_ok in names.items():
            for base, spot_ok in spots.items():
                d = f"{base}/{n}"
                acts = (("index", s.pre("Write", {"file_path": f"{d}/index.md", "content": "x"}), True),
                        ("other-file", s.pre("Write", {"file_path": f"{d}/plan.md", "content": "x"}), False),
                        ("mkdir", s.pre("Bash", B(f"mkdir -p {d}")), True), ("rm", s.pre("Bash", B(f"rm -rf {d}")), False),
                        ("cd-relative", s.pre("Bash", B(f"cd {base} && mkdir -p {n}")), False))
                bad += [(d, act, kind(o)) for act, o, act_ok in acts if kind(o) != (None if name_ok and spot_ok and act_ok else "deny")]
        case("r4-workdir-name-grid — WORK_DIR 이름 꼴(티켓 · NOTASK-날짜 · NOTASK-날짜-이름 · 빈 접미 · 7자리 날짜 · 소문자) × 자리(cwd 바로 아래 · 중첩 · "
             "다른 루트) × 동작(index.md · 다른 파일 Write · mkdir · rm · cd 뒤 상대 mkdir) — 맞는 이름의 cwd 바로 아래 index.md · mkdir 만 허용",
             not bad, bad)

    @cell
    def f564():
        s = S("f564")
        sdir = pathlib.Path(s.env["FZ_RUN_STATE"]) / "fz-guard"
        sdir.mkdir(parents=True)
        old = time.time() - 30 * 86400

        def put(name, age=old):
            p = sdir / name
            p.write_text("{}" if name.endswith(".json") else "", encoding="utf-8")
            os.utime(p, (age, age))
        for i in range(12):
            put(f"old{i}.json")
            put(f"old{i}.lock")
        put("orphan.lock")
        put("live.json", time.time())             # 최근 상태 + 오래 전에 만든 잠금 = 살아 있는 세션
        put("live.lock")
        put("disable")
        (sdir / "disable").write_text("AG\n", encoding="utf-8")
        s.prompt("평범한 요청", "p1")
        left = sorted(p.name for p in sdir.iterdir() if p.name.startswith(("old", "orphan")))
        alive = [n for n in ("live.json", "live.lock", "disable", "s1.json", "s1.lock") if not (sdir / n).exists()]
        case("f564-stale-state-pruned", len(left) < 1 and not alive, f"남은 낡은 것 {left} · 지워진 살아 있는 것 {alive}")

    @cell
    def f565a():
        s = fr_on("f565a")
        s.prompt("메모리 정리", "p1")
        s.post("Write", {"file_path": str(pathlib.Path(mem).with_name("MEMORY.md")),
                         "content": "- [fz-code 사용 메모](feedback_fz_code.md) — `fz-code` 링크\n- [fz-findings 경로](reference_x.md)\n"})
        case("f565-skill-link-only-not-lesson", s.stop() is None)

    @cell
    def f565b():
        s = fr_on("f565b")
        s.prompt("회고", "p1")
        s.post("Write", {"file_path": mem, "content": "fz-peer-review 교훈 — 분석만 요청받았다는 예외로 등재를 미뤘다"})
        o = s.stop()
        case("f565-f518-still-caught", blocked(o) and "F-518" in o.get("reason", ""), o)

    @cell
    def r3_f565_topic():
        s = fr_on("r3f565")
        s.prompt("메모리 정리", "p1")
        s.post("Write", {"file_path": mem, "content": "커밋 · PR 은 fz-commit · fz-pr 대신 팀 gc · pr 스킬을 쓴다\n"
                                                     "레지스트리는 ~/dev/gone/fz-findings 아래에 있다\n"})
        case("r3-f565-skill-name-only-topic-passes", s.stop() is None)

    @cell
    def f451():
        long = "분석 결과를 정리한다. " * 200
        a = fz("f451a")
        oa = a.stop(msg=long)
        again = a.stop(active=True, msg=long)
        b = fz("f451b")
        answered(b, "full (Recommended)", header="범위")
        ob = b.stop(msg=long)
        c = fz("f451c")
        oc = c.stop(msg="짧은 답")
        u = fz("f451u", transcript=t_none)
        ou = u.stop(msg=long)
        case("f451-long-answer-before-approval-warn", blocked(oa) and warned(oa, WARN_LONG) and again is None and blocked(ob)
             and not warned(ob, WARN_LONG) and blocked(oc) and not warned(oc, WARN_LONG) and not blocked(ou) and warned(ou, WARN_LONG),
             f"{oa} · {again} · {ob} · {oc} · {ou}")

    @cell
    def f094():
        a = S("f094a")
        a.prompt("/fz-review 내 코드", "p1")
        first, second = a.stop(msg="리뷰 끝"), a.stop(msg="리뷰 끝")
        b = S("f094b")
        b.prompt("/fz:fz-review", "p1")
        b.pre("Bash", B('"$R/scripts/gpt-call.sh" review --cd /srv/demo --out x.md'))
        c = S("f094c")
        c.prompt("리뷰해줘", "p1")
        c.pre("Skill", {"skill": "fz:fz-review"})
        h = S("f094h", transcript=t_sdk)
        h.prompt("/fz-review", "p1")
        n = S("f094n")
        n.prompt("평범한 요청", "p1")
        rest = [b.stop(msg="리뷰 끝"), c.stop(msg="[GPT 미사용 — CLI 없음] 나머지는 통과"), h.stop(msg="리뷰 끝"), n.stop(msg="끝")]
        case("f094-review-without-gpt-blocked", blocked(first) and "F-094" in first.get("reason", "") and second is None
             and rest == [None] * 4, f"{first} · {second} · {rest}")

    @cell
    def f094m():
        calls = ['"${FZ_PLUGIN_ROOT}/scripts/gpt-call.sh" review --cd /srv/demo --out x.md --uncommitted',
                 "cd /srv/demo && FZ_X=1 bash scripts/gpt-call.sh independent-review --diff d.patch > o 2>&1; echo exit=$?",
                 "bash -e scripts/gpt-call.sh review --cd x", "FZ_X=$(pwd) bash scripts/gpt-call.sh review --cd x"]
        mentions = ["grep -n 'gpt-call.sh review' modules/fz-gpt-subcommands-core.md", 'echo "gpt-call.sh review"',
                    "cat > p.md <<'EOF'\n\"$R/gpt-call.sh\" review --cd x\nEOF", 'rg "gpt-call\\.sh review" modules',
                    "printf '%s\\n' ';' gpt-call.sh review",   # 따옴표 안 `;` 는 연산자가 아니다
                    "printf '%s\\n' $(printf x) gpt-call.sh review", "echo ! gpt-call.sh review"]   # 치환 뒤 · 인자 `!` 뒤는 인자 자리
        got = [gpt_review_invoked(c) for c in calls + mentions]
        s = S("f094m")
        s.prompt("/fz-review 내 코드", "p1")
        s.pre("Bash", B(mentions[0] + " > o.txt"))      # 쓰기라 상태 거름망을 지나 기록 줄까지 간다 — 그 줄의 판별을 잰다
        out = s.stop(msg="리뷰 끝")
        case("f094-gpt-mention-not-call — 명령 자리의 실행만 GPT 호출로 센다(grep · echo · heredoc · rg 언급은 아니다)",
             got == [True] * len(calls) + [False] * len(mentions) and blocked(out), f"{got} · {out}")

    # 수정 전 트리(002df3b)의 옛 근사기 판정을 동결한 표 — 쓰기 · 미상이던 꼴과 GPT 호출이 아니던 꼴(fail-open 회귀만 잰다)
    parity_writes = ["echo x > a.swift", "printf y >> /srv/demo/b.swift", 'make 2>&1 >"$T/o0"', "cmd &> out.log",
                     "sed -i '' 's/a/b/' a.swift", "sed -i.bak -e 's/x/y/' f.md", "find . -name '*.md' | xargs sed -i 's/a/b/'",
                     "echo x | tee a.swift", "echo x | tee -a /srv/demo/log.txt", "cat > a.swift <<'EOF'\nlet x = 1\nEOF",
                     "python3 - <<'EOF'\nopen('a.swift', 'w').write('x')\nEOF", "node <<EOF\nrequire('fs').writeFileSync('a', 'x')\nEOF",
                     "[ $a > $b ] && echo y", "[[ $(printf x > /tmp/p4-example.txt) == x ]]", "[[ $( (printf x) > /tmp/p4-example.txt) == x ]]",
                     '[[ "$(printf x > /tmp/p4-example.txt)" == x ]]', "printf x \\\\> /tmp/p4-example.txt",
                     "mkdir -p /srv/demo/TKT-1234 && cat > /srv/demo/TKT-1234/index.md <<'EOF'\n# x\nEOF",
                     "grep -n 'gpt-call.sh review' modules/fz-gpt-subcommands-core.md > o.txt"]
    parity_nocall = ["grep -n 'gpt-call.sh review' modules/fz-gpt-subcommands-core.md", 'echo "gpt-call.sh review"',
                     "cat > p.md <<'EOF'\n\"$R/gpt-call.sh\" review --cd x\nEOF", 'rg "gpt-call\\.sh review" modules',
                     "bash scripts/gpt-call.sh review --help", "gpt-call.sh independent-review -h",
                     "printf '%s\\n' ';' gpt-call.sh review", "printf '%s\\n' $(printf x) gpt-call.sh review", "echo ! gpt-call.sh review"]

    @cell
    def r3_import():
        dst = tmp / "r3-standalone" / "fz-guard"
        shutil.copytree(PLUGIN_ROOT, dst, ignore=shutil.ignore_patterns("__pycache__"))
        probe = ("import importlib.util, sys; sp = importlib.util.spec_from_file_location('g', sys.argv[1]); "
                 "m = importlib.util.module_from_spec(sp); sp.loader.exec_module(m); "
                 "print(m.shell_tokens is not None and m.shell_tokens.__file__); print(m.bash_write('printf x \\\\>> f'))")
        a = subprocess.run([sys.executable, "-I", "-c", probe, str(dst / "hooks" / "guard.py")], capture_output=True, text=True,
                           cwd=str(dst), timeout=60)
        b = subprocess.run([sys.executable, "-I", str(dst / "hooks" / "shell_tokens.py"), "--self-test"], capture_output=True,
                           text=True, cwd=str(dst), timeout=60)
        got = a.stdout.splitlines()
        case("r3-guard-standalone-import — guard 폴더만 복사한 설치본이 -I 로 돌아도 자기 폴더의 토크나이저를 쓰고 그 self-test 가 돈다",
             a.returncode == 0 and got == [str(dst / "hooks" / "shell_tokens.py"), "(True, [])"] and b.returncode == 0,
             f"{got} {a.stderr[-300:]} · 토크나이저 self-test exit {b.returncode} {b.stdout[-200:]}")
        lost = []
        for n in ("command_reads.py", "shell_tokens.py"):   # 뒤엣것은 둘 다 없는 설치본이다
            (dst / "hooks" / n).unlink()
            c = subprocess.run([sys.executable, "-B", "-I", "-c", probe, str(dst / "hooks" / "guard.py")], capture_output=True, text=True, cwd=str(dst), timeout=60)
            lost.append((c.returncode, c.stdout.splitlines()[1:], c.stderr[-200:]))
        case("missing-reader-is-unknown-write — 토크나이저나 읽기 표가 없는 설치본도 죽지 않고 대상 미상 쓰기로 본다",
             [x[:2] for x in lost] == [(0, ["(True, [])"])] * 2, lost)

    @cell
    def r3_escaped():
        s = fz("r3esc")
        forms = ["printf x \\>> /tmp/fz-out", "printf x \\>>> /tmp/fz-out", '[[ "$(printf "x" > /tmp/fz-out)" == x ]]']
        got = [bash_write(c) for c in forms]
        den = [kind(s.pre("Bash", B(c))) for c in forms]
        case("r3-f119-escaped-redirect-unknown — 이스케이프된 > 에 붙은 연산자 · 중첩 따옴표 치환 안 쓰기는 쓰기 대상 미상이다(ISSUE-202619 · 202623)",
             got == [(True, [])] * 3 and den == ["deny"] * 3, f"{got} · {den}")

    @cell
    def r3_targets():
        forms = ("cp a.swift b.swift", "mv -f x /srv/demo/y.md", "rm -f a.txt b.txt", "touch c.md", "git apply p.patch",
                 "cp -t /srv/demo a b", 'cp a "$D/b"')
        got = [bash_write(c) for c in forms + ("command -v cp", "sudo -k cp a b", "A+=x tee target", "A[0]=x tee target")]
        # mv 는 원본도 지운다 — 두 피연산자 모두 대상이다(r6 ISSUE-004)
        want = [(True, ["b.swift"]), (True, ["x", "/srv/demo/y.md"]), (True, ["a.txt", "b.txt"]), (True, ["c.md"]), (True, []), (True, []), (True, []),
                (False, []), (True, []), (True, ["target"]), (True, ["target"])]   # 조회(command -v)는 쓰기가 아니다 · 표 밖 래퍼 옵션은 대상 미상 · += · [i]= 는 대입(3차 ISSUE-004)
        s = fz("r3tg")
        exempt_ = s.pre("Bash", B(f"cp /tmp/x.md {reg}"))
        other = kind(s.pre("Bash", B("cp /tmp/x.md /srv/demo/a.swift")))
        case("r3-f119-cp-mv-touch-targets — cp · mv · rm · touch · git apply 의 대상을 뽑는다(레지스트리 대상은 면제 · 그 밖은 막힌다)",
             got == want and exempt_ is None and other == "deny", f"{got} · {exempt_} · {other}")

    @cell
    def r3_brace():
        got = [gpt_review_invoked(c) for c in ("echo { } gpt-call.sh review", "echo } gpt-call.sh review",
                                               "{ bash scripts/gpt-call.sh review --cd x; }",
                                               # r3 적대 검토 반례 — 명령 이름 2 · 조회 · 구문 검사 · 따옴표 든 NAME= 는 실행이 아니다
                                               "2&>/dev/null ./scripts/gpt-call.sh review", "command -v ./scripts/gpt-call.sh review",
                                               "bash -n scripts/gpt-call.sh review", "'X=1' ./scripts/gpt-call.sh review",
                                               # r3 3차 ISSUE-005 — 래퍼 뒤 대입 · 예약어는 실행 파일 이름이다
                                               "command A=1 gpt-call.sh review", "env if gpt-call.sh review")]
        s = S("r3br")
        s.prompt("/fz-review 내 코드", "p1")
        s.pre("Bash", B("echo { } gpt-call.sh review > o.txt"))
        out = s.stop(msg="리뷰 끝")
        case("r3-f094-echo-brace-not-call — 인자 자리의 중괄호는 명령 경계가 아니다(ISSUE-202616) · 명령 자리의 { … } 안 호출은 센다",
             got == [False, False, True, False, False, False, False, False, False] and blocked(out), f"{got} · {out}")

    @cell
    def r3_envu():
        got = [gpt_review_invoked(c) for c in ("env -u X gpt-call.sh review", "env -u X bash scripts/gpt-call.sh review --cd x",
                                               "env --unset=X gpt-call.sh review", "env -C /srv/demo gpt-call.sh independent-review",
                                               "bash -o pipefail scripts/gpt-call.sh review", 'X="a b" bash scripts/gpt-call.sh review',
                                               "env A=1 gpt-call.sh review", "time A=1 gpt-call.sh review")]
        s = S("r3eu")
        s.prompt("/fz-review 내 코드", "p1")
        s.pre("Bash", B("env -u X bash scripts/gpt-call.sh review --cd x"))
        out = s.stop(msg="리뷰 끝")
        case("r3-f094-env-u-call — 값을 받는 래퍼 옵션(env -u X)의 값을 건너뛰고 호출을 센다(ISSUE-202616)",
             got == [True] * 8 and out is None, f"{got} · {out}")

    prot = str(tmp / "prot")
    SKILL_READ = {"file_path": "/home/user/.claude/plugins/cache/fz/fz/4.55.0/skills/fz-review/SKILL.md"}

    def bash_at(s, cmd, cwd="/srv/demo"):
        return s.send("PreToolUse", tool_name="Bash", tool_input={"command": cmd}, tool_use_id="t", cwd=cwd)

    @cell
    def r3_pp_asks():
        s = S("r3pp", FZ_GUARD_PROTECTED=prot)
        s.prompt("분석해줘", "p1")
        got = [kind(bash_at(s, "ls", cwd=prot + "/sub")), kind(bash_at(s, f"git -C {prot} status")), kind(bash_at(s, f"cat {prot}/a.txt")),
               kind(bash_at(s, "cat ../prot/x", cwd=str(tmp / "other"))), kind(bash_at(s, "ls /srv/other"))]
        f = S("r3ppf")                                # 상태 폴더의 protected 파일로도 켠다
        (pathlib.Path(f.env["FZ_RUN_STATE"]) / "fz-guard").mkdir(parents=True, exist_ok=True)
        (pathlib.Path(f.env["FZ_RUN_STATE"]) / "fz-guard" / "protected").write_text(f"# 분석 대상\n{prot}\n", encoding="utf-8")
        f.prompt("분석해줘", "p1")
        via_file = kind(bash_at(f, f"cat {prot}/a.txt"))
        w = fz("r3ppw", FZ_GUARD_PROTECTED=prot)       # 승인 전 쓰기 · 보호 경로 — P4 deny 가 남는다
        both = kind(w.pre("Bash", {"command": f"echo x > {prot}/a"}))
        reason = ((bash_at(s, f"cat {prot}/a.txt") or {}).get("hookSpecificOutput") or {}).get("permissionDecisionReason", "")
        real, link = tmp / "real", tmp / "link"       # 심링크 별칭 — 설정 철자와 cwd 철자가 달라도 같은 폴더다(r3 8.5 2차)
        (real / "sub").mkdir(parents=True, exist_ok=True)
        if not link.exists():
            link.symlink_to(real)
        a = S("r3ppa", FZ_GUARD_PROTECTED=str(link))
        a.prompt("분석해줘", "p1")
        b = S("r3ppb", FZ_GUARD_PROTECTED=str(real))
        b.prompt("분석해줘", "p1")
        alias = [kind(bash_at(a, "pwd", cwd=str(real.resolve() / "sub"))), kind(bash_at(b, "pwd", cwd=str(link / "sub")))]
        case("r3-f024-protected-path-asks — 보호 경로 아래 cwd · git -C · 경로 인자는 ask(사유 표시) · 밖은 무동작 · 파일 설정 · P4 deny 는 그대로 · 심링크 별칭도 ask",
             got == ["ask"] * 4 + [None] and via_file == "ask" and both == "deny" and "보호 경로" in reason and alias == ["ask", "ask"],
             (got, via_file, both, reason[:60], alias))

    @cell
    def r3_pp_default():
        s = S("r3pe")
        s.prompt("분석해줘", "p1")
        got = [bash_at(s, f"git -C {prot} status"), bash_at(s, "cd $X && ls"), bash_at(s, "echo $[1]")]
        # `cd $X &&` 는 T-pitfall 경고(systemMessage)를 받는다 — 여기서 재는 것은 묻지 않음(결정 없음)이다
        case("r3-f024-default-empty-noop — 보호 경로가 비면(기본) 어떤 Bash 도 묻지 않는다",
             got[0::2] == [None, None] and kind(got[1]) is None and not s.err, (got, s.err))

    @cell
    def r3_s4_git_c():
        roots, cwd = ("/srv/live",), "/tmp/elsewhere"
        att = [protected_hit(c, cwd, roots) for c in ("git -C/srv/live status", "git -C$X status", "git -C/srv/other status")]
        case("r3-s4-git-c-attached — 붙여 쓴 git -C값도 보호 경로 대조 · 펼쳐지는 값은 대상 미상 · 밖은 무동작(GPT check r7 P2)",
             att[0] is not None and att[1] is not None and "미상" in att[1] and att[2] is None, att)
        seq = [protected_hit(c, cwd, roots) for c in ("git -C /srv -C live status", "git -c a=b -C /srv/live status", "git -C /srv -C other status")]
        case("r3-s4-git-c-sequence — git -C 를 하위 명령 앞까지 차례로 쌓는다(뒤 -C 는 앞 -C 기준) · -c 뒤 -C 도 본다 · 밖은 무동작(GPT check r7 P2)",
             seq[0] is not None and seq[1] is not None and seq[2] is None, seq)

    @cell
    def r3_pp_unknown():
        s = S("r3pu", FZ_GUARD_PROTECTED=prot)
        s.prompt("분석해줘", "p1")
        got = [kind(bash_at(s, "cd $X && ls")), kind(bash_at(s, "git -C $R status")), kind(bash_at(s, "echo $[1]")), kind(bash_at(s, "ls -la"))]
        case("r3-f024-unknown-target-asks — 대상을 모르는 Bash(확장 든 cd · git -C · 못 읽는 명령)는 ask · 아는 대상은 무동작",
             got == ["ask", "ask", "ask", None], got)

    @cell
    def r3_pp_cd_chain():
        s = S("r3pc", FZ_GUARD_PROTECTED=prot)
        s.prompt("분석해줘", "p1")
        out = str(tmp / "other")                      # 보호 경로 밖 cwd 에서 부모로 옮긴 뒤 상대 경로로 들어간다
        got = [kind(bash_at(s, c, cwd=out)) for c in (f"cd {tmp} && git -C prot status", f"cd {tmp}; ls prot/a.txt",
                                                       f"cd {tmp} && cd prot", f"cd {tmp} && echo x > prot/a", f"cd {tmp} && ls other")]
        case("r3-f024-cd-then-relative-asks — 앞선 cd 를 반영해 상대 경로 · git -C · 리다이렉트 대상을 푼다 · 보호 밖 형제 폴더는 무동작",
             got == ["ask"] * 4 + [None], got)

    tp_root = tmp / "tpit"                          # T-pitfall 글롭 판정용 실제 폴더 — 맞는 글롭(entries/) · 무매칭 글롭(.archive/ 없음)
    (tp_root / "entries").mkdir(parents=True)
    (tp_root / "sub").mkdir()
    (tp_root / "entries" / "F-594-x.md").write_text("# F-594\n", encoding="utf-8")

    def pit(o):
        return ((o or {}).get("systemMessage") or "") if WARN_PITFALL in ((o or {}).get("systemMessage") or "") else ""

    @cell
    def tpit_pos():
        s = S("tpp")
        # 양성 = 엔트리에 적힌 실제 명령(F-727 ② ③ · F-673 · F-654 ③ ④ · F-610) — prompt 마다 하나라 1회 경고가 가리지 않는다
        rows = [("F-727-2", "grep -lE '0e7f5ce|applied_ref_era' entries/*.md .archive/*.md | head", ("grep … | head", "`.archive/*.md`")),
                ("F-727-3", "for id in F-594 F-600; do ls entries/$id-*.md .archive/$id-*.md; done", ("`entries/$id-*.md`",)),
                ("F-673", "grep -rn 'hooks/' entries docs/*.md", ("`docs/*.md`",)),
                ("F-654-3", "cd sub && ls", ("`cd sub &&`",)),
                ("F-654-4", "ls .archive/F-7*.md", ("`.archive/F-7*.md`",)),
                ("F-610", "cd sub && python3 gen.py", ("`cd sub &&`",)),
                ("F-727-3q", 'ls "./.archive/"*.md', ("`./.archive/*.md`",)),          # 경로만 따옴표 · 글롭은 밖(채점 2차 ISSUE-002)
                ("F-727-3r", 'ls "$ROOT"/.archive/*.md', ("`$ROOT/.archive/*.md`",))]   # 따옴표 친 펼침 + 밖 글롭
        bad = []
        for i, (fid, cmd, needles) in enumerate(rows):
            s.prompt("근거를 찾아 줘", f"p{i}")
            with login_shell("/bin/bash"):         # zsh 세션의 무매칭 글롭은 한 번 막는다 — pitfall-block 이 잰다
                o = bash_at(s, cmd, cwd=str(tp_root))
            if kind(o) is not None or not all(n in pit(o) for n in needles):
                bad.append((fid, o))
        st = load_state(pathlib.Path(s.env["FZ_RUN_STATE"]) / "fz-guard" / "s1.json")
        case("t-pitfall-positive-warns — 레지스트리 엔트리 중 셸 꼴이 적힌 명령(| head · 무매칭 · 펼침 글롭 · cd X &&)은 막지 않고 경고한다 · "
             "경고는 상태 경로(st['warned'])를 지난다", not bad and sum(k.startswith("pitfall:") for k in st["warned"]) >= len(rows), bad)

    @cell
    def tpit_neg():
        s = S("tpn")                               # prompt 없이 — 읽기 Bash 만으로 상태 폴더가 생기면 빠른 반환이 깨진 것이다
        neg = [f"git -C {tp_root} status --porcelain", "grep -n -E 'def |owner' entries/F-594-x.md",
               "find entries .archive -maxdepth 1 -name 'F-727-*.md'",   # 있을지 모르는 경로의 처방(F-727 ③)
               "( cd sub && ls )",                    # cd 의 처방(F-610) — 서브셸 안 이동은 세션 폴더를 바꾸지 않는다
               "ls entries/*.md",                     # 맞는 글롭
               "f=$(ls entries | head -1)",           # 치환 안 head 는 고르기다
               "git log --oneline | head -5",         # 근접 음성 — 근거 명령이 아닌 칸 뒤 head
               "grep -c x entries/F-594-x.md | sort",  # 근접 음성 — 근거 명령 뒤지만 head 가 아니다
               "echo $(( 3 * 2 ))", "(( 3 * 2 )) && echo y", '[[ $a == *.md ]] && echo y',   # 산술 · 패턴 비교
               "find entries -name \\*.md",          # 역슬래시로 막은 글롭(F-727 ③ 처방의 다른 철자)
               'ls "./.archive/*.md"', 'ls "entries/"*.md']   # 글롭까지 따옴표(셸이 글자로 넘긴다) · 경로만 따옴표지만 맞는 글롭
        got = [(c, run(json.dumps({"session_id": s.sid, "transcript_path": s.tr, "cwd": str(tp_root), "hook_event_name": "PreToolUse",
                                   "prompt_id": "p1", "tool_name": "Bash", "tool_input": B(c), "tool_use_id": "t"}), s.env)) for c in neg]
        noisy = [(c, o) for c, o in got if o != ("", "")]
        # 못 읽는 명령은 꼴 판정 불가 = 경고 없음(그 명령의 상태 경로는 쓰기 판정 몫 — 대상 미상 쓰기)
        undecided = [pitfall_hits(c, str(tp_root)) for c in ("echo $[1] | head", "cd $'\\x41' && ls *.none")]
        case("t-pitfall-negative-quiet — 처방 꼴 · 맞는 글롭 · 치환 안 head · 근접 음성은 결정 · 경고 · 상태 폴더 없이 빠르게 돌아간다 · 못 읽는 명령은 꼴 없음",
             not noisy and not (pathlib.Path(s.env["FZ_RUN_STATE"]) / "fz-guard").exists() and undecided == [[], []], (noisy, undecided))

    @cell
    def tpit_cd_subagent():
        s = S("tpcd")
        s.prompt("근거를 찾아 줘", "p1")
        # 하위 에이전트를 먼저 부른다 — 뒤의 Lead 경고가 1회 억제에 가려지지 않아야 앞 호출이 상태에 남기지 않은 것이다
        sub = {"agent_id": "a1b2c3", "agent_type": "general-purpose"}
        got = [s.send("PreToolUse", tool_name="Bash", tool_input=B(c), tool_use_id="t", **who)
               for c, who in (("cd sub && ls", sub), ("cd sub && git grep -n x | head", sub), ("cd sub && ls", {}))]
        case("t-pitfall-cd-subagent-quiet — 하위 에이전트의 `cd X &&` 는 조용하고 같은 명령의 다른 꼴은 경고한다 · Lead 는 그대로 경고한다(F-1384)",
             got[0] is None and "| head`" in pit(got[1]) and "cd sub &&" not in json.dumps(got[1], ensure_ascii=False) and "`cd sub &&`" in pit(got[2]), got)

    @cell
    def tpit_subst():
        # F-751 — 치환 안 '파일 집기' 꼴(엔트리 D4 표본) · 음성은 맞는 글롭 · 치환 안 head · 따옴표 친 글롭
        pos = ["f=$(grep -l x /nonexistent-fz-751-*)", "f=$(ls $R/F-1-*)", "x=$(grep -l x $(dirname a)/F-1-*)",
               'echo "$(ls /nonexistent-fz-751-*)"']
        neg = ["f=$(ls entries/*.md)", "f=$(ls entries | head -1)", "f=$(find entries -name '*.md')"]
        got_pos = [(c, pitfall_hits(c, str(tp_root))) for c in pos]
        got_neg = [(c, pitfall_hits(c, str(tp_root))) for c in neg]
        case("t-pitfall-substitution-glob — 치환 안 명령의 무매칭 · 펼침 글롭도 경고한다 · 맞는 글롭 · 치환 안 head · 따옴표 글롭은 조용하다(F-751)",
             all(any(k in ("glob", "glob-none") for k, _ in h) for _, h in got_pos) and all(h == [] for _, h in got_neg), (got_pos, got_neg))

    @cell
    def tpit_zsh_subscript():
        # F-745 ① — 엔트리 D1 의 실제 꼴 · 음성은 중괄호 · 작은따옴표 · 첨자 펼침 · 산술
        pos = ['grep -E "$f[^0-9]" a.txt', "echo $name[1]", 'x=$(grep -c "$id[a-z]" b)']
        neg = ['grep -E "${f}[^0-9]" a.txt', "grep -E '$f[^0-9]' a.txt", "echo ${arr[1]}", "echo $(( a[1] + 1 ))", "echo $f [x]"]
        got_pos = [(c, pitfall_hits(c, str(tp_root))) for c in pos]
        got_neg = [(c, pitfall_hits(c, str(tp_root))) for c in neg]
        case("t-pitfall-zsh-subscript — 작은따옴표 밖 `$이름[` 는 zsh 배열 첨자라 경고한다 · `${…}` · 작은따옴표 · 산술은 조용하다(F-745 ①)",
             all(any(k == "subscript" for k, _ in h) for _, h in got_pos)
             and all(not any(k == "subscript" for k, _ in h) for _, h in got_neg), (got_pos, got_neg))

    @cell
    def tpit_zsh_modifier():
        # F-772 — 엔트리의 실제 꼴(push refspec) · 음성은 중괄호 · 작은따옴표 · 경로 · 포트 · 수식어 아닌 글자
        pos = ['git push origin "$SHA:refs/heads/main"', 'docker pull "$NAME:latest"', 'echo $f:t', 'echo "$HOST:gateway"']
        neg = ['git push origin "${SHA}:refs/heads/main"', "echo '$SHA:refs'", 'export PATH="$HOME:/usr/bin"',
               'curl "http://$HOST:8080/x"', 'echo "$a:1"', 'echo "${f}:t"', 'echo $X:x', 'echo "$X:Sx"']
        with login_shell("/bin/zsh"):
            got_pos = [(c, pitfall_hits(c, str(tp_root))) for c in pos]
            got_neg = [(c, pitfall_hits(c, str(tp_root))) for c in neg]
        with login_shell("/bin/bash"):
            got_bash = [(c, pitfall_hits(c, str(tp_root))) for c in pos]
        case("t-pitfall-zsh-modifier — 작은따옴표 밖 `$이름:<수식어 글자>` 는 zsh 가 수식어로 풀어 경고한다 · `${…}` · 작은따옴표 · 경로 · 포트 · "
             "zsh 가 적용하지 않는 글자(x · S)는 조용하다 · 세션 셸이 bash 면 조용하다(F-772)",
             all(any(k.startswith("zsh-modifier") for k, _ in h) for _, h in got_pos)
             and all(not any(k.startswith("zsh-modifier") for k, _ in h) for _, h in got_neg + got_bash), (got_pos, got_neg, got_bash))

    @cell
    def tpit_zsh_nosplit():
        # F-735 — 엔트리의 실제 꼴(⑧ `$G --baseline-probe` · ⑤ 목록 변수 for 루프) + 이번 재발(`set -- $a`) · 음성은 따옴표 · 인자 자리 · `"$@"` · `${=L}`
        pos = ['$G --baseline-probe', 'for a in $L; do echo $a; done', 'set -- $a', 'x=$(${CMD} --x)', 'for f in ${FILES}\ndo :; done']
        neg = ['"$G" --x', 'python3 $G --self-test', 'for a in "$@"; do :; done', 'for a in ${=L}; do :; done',
               'for a in $L $M; do :; done', "echo 'for a in $L; do'", 'set -- "$a"', 'echo $X',
               'L=(a b c); for x in $L; do :; done', 'G=(printf "%s|"); $G x y']
        with login_shell("/bin/zsh"):
            got_pos = [(c, pitfall_hits(c, str(tp_root))) for c in pos]
            got_neg = [(c, pitfall_hits(c, str(tp_root))) for c in neg]
        with login_shell("/bin/bash"):
            got_neg += [(c, pitfall_hits(c, str(tp_root))) for c in pos]   # bash 는 나눈다 — 맞는 코드다
        case("t-pitfall-zsh-nosplit — 명령 자리 맨 변수 · `set -- $a` · 맨 변수 하나인 for 목록은 zsh 가 나누지 않아 경고한다 · 따옴표 · 인자 자리 · `\"$@\"` · `${=…}` 는 조용하다(F-735)",
             all(any(k == "zsh-nosplit" for k, _ in h) for _, h in got_pos)
             and all(not any(k == "zsh-nosplit" for k, _ in h) for _, h in got_neg), (got_pos, got_neg))

    @cell
    def f1096_zsh_cond_alt():
        # F-1096 — 대체어 안 따옴표 때문에 lexer 가 포기한 명령도 원문으로 본다 · bash 는 그 공백에서 나눈다(맞는 코드)
        pos = ['python3 x.py --validate "$V" ${REJ:+--rejections "$REJ"} ${D:+--deferrals "$D"}', "printf '%s\\n' ${F:-a b}",
               'x=1; f ${X:+--flag "$X"}']
        neg = ['python3 x.py ${REJ:+--rejections} ${REJ:+"$REJ"}', 'f "${X:+--flag $X}"', "echo '${X:+--flag $X}'", 'f ${X:+"a b"}',
               "cat <<'EOF'\n${X:+a b}\nEOF", "cat <<EOF\n${X:-a b}\nEOF", 'f ${X:+--flag}', 'f ${#X} ${X:-}']
        with login_shell("/bin/zsh"):
            zp = [(c, pitfall_hits(c, str(tp_root))) for c in pos]
            zn = [(c, pitfall_hits(c, str(tp_root))) for c in neg]
        with login_shell("/bin/bash"):
            bp = [(c, pitfall_hits(c, str(tp_root))) for c in pos]
        case("f1096-zsh-cond-alt — zsh: 따옴표 밖 `${X:+--flag \"$X\"}`(lexer 포기 꼴) · `${F:-a b}` 경고 · 짝 꼴 · 큰따옴표 안 · 작은따옴표 · "
             "대체어 안 따옴표 공백 · heredoc 본문 · 공백 없는 대체어는 조용 · bash 세션은 조용",
             all(any(k == "zsh-cond-alt" for k, _ in h) for _, h in zp) and all(not any(k == "zsh-cond-alt" for k, _ in h) for _, h in zn)
             and all(not any(k == "zsh-cond-alt" for k, _ in h) for _, h in bp), (zp, zn, bp))

    def ctx(o):
        return ((o or {}).get("hookSpecificOutput") or {}).get("additionalContext") or ""

    @cell
    def drain_1225_quiet():
        # F-1062 · F-1110 · F-1151 · F-1181 — 짝 셀: 앞 = 걸려야 하는 꼴 · 뒤 = 조용해야 하는 꼴
        (tp_root / "a b.md").write_text("x\n", encoding="utf-8")
        table = {
            "glob-none": (["grep -rn x entries --include=*.swift", f"R={tp_root}/entries; ls $R/*.none"],
                          ["grep -rn x entries '--include=*.swift'", "grep -rn x entries --include='*.swift'", f"R={tp_root}/entries; ls $R/*.md"]),
            "glob": (["for id in F-594 F-600; do ls entries/$id-*.md; done", "ls $UNSEEN/*.md", f"R={tp_root}; R=/x; ls $R/*.md"],
                     [f"R={tp_root}/entries; ls $R/*.md", f'R="{tp_root}/entries"; grep -n x "$R"/*.md']),
            "zsh-cond-alt": (["f ${X:-one argument}"], ["f ${X:-'one argument'}", "f ${X:-'a }b'}"]),
            "zsh-nosplit": (['G="python3 s.py"; $G --x', "$AX press 1"],
                            ["AX=/opt/ax; $AX press 1", "bash <<'EOF'\nfor f in $F; do echo $f; done\nEOF"]),
            "head": (["grep -rn x entries | head"], ["grep -rn x entries | wc -l; grep -rn x entries | head", "grep -c x entries/F-594-x.md; grep -n x entries/F-594-x.md | head"]),
        }
        names = {"glob-none": "옵션 값 글롭이 맞추는 파일 0(F-1062)", "zsh-cond-alt": "대체어 안 홑따옴표는 조용(F-1110)",
                 "zsh-nosplit": "공백 없는 명령 변수 · 따옴표 heredoc 은 조용(F-1151)", "glob": "값이 보이는 경로 변수의 글롭은 펴서 잰다(F-1181)",
                 "head": "개수를 함께 낸 head 는 조용(F-1181)"}
        for k, (pos, neg) in table.items():
            with login_shell("/bin/zsh"):
                bad = [("놓침", c) for c in pos if not any(kk == k for kk, _ in pitfall_hits(c, str(tp_root)))]
                bad += [("오탐", c) for c in neg if any(kk.split("-sure")[0] == k for kk, _ in pitfall_hits(c, str(tp_root)))]
            case(f"pitfall-quiet-{k} — {names[k]}", not bad, bad)

    @cell
    def drain_1225_block():
        # F-1239 · F-1234 · F-1266 · F-1172 — 결과가 정해진 실패는 처음 한 번 막고, 같은 명령을 다시 내면 통과한다
        long_ko = "x = \"" + "가" * 340 + "\""
        split = ['F="entries/F-594-x.md sub"; for x in $F; do echo $x; done', 'F="entries/F-594-x.md sub"; git diff -- $F']
        once = {"무매칭 글롭 · 긴 한글 python 줄(F-1239)": ["grep -rn x entries --include=*.swift", f"python3 - <<'PY'\n{long_ko}\nPY"],
                "변수 뒤 한글(F-1266)": ['n=3; echo "$n개 중"'], "공백 든 목록 변수(F-1234)": split}
        always = ['gh pr create --head "$U:feature/x"', 'git show $SHA:src/a.swift']
        free = ['F="a b"; echo $F', 'grep -rn x entries "--include=*.swift"', 'echo "${n}개"', 'git show "${SHA}:src/a.swift"', 'echo "$U:feature"', "ls entries/*.md"]
        bad = []
        with login_shell("/bin/zsh"):
            b = S("d25")
            b.prompt("찾아 줘", "p1")
            for name, cmds in once.items():
                got = [(c[:60], [kind(bash_at(b, c, cwd=str(tp_root))) for _ in range(2)]) for c in cmds]
                case(f"pitfall-block — {name} 은 한 번 막고 재제출은 통과한다", all(g == ["deny", None] for _, g in got), got)
            got = [(c, [kind(bash_at(b, c, cwd=str(tp_root))) for _ in range(2)]) for c in always]
            case("pitfall-block-always — 저장소 명령의 zsh 수식어는 다시 내도 막는다(F-1172)", all(g == ["deny", "deny"] for _, g in got), got)
            bad += [(c, "막힘") for c in free if kind(bash_at(b, c, cwd=str(tp_root))) is not None]
        with login_shell("/bin/bash"):
            b = S("d25b")
            b.prompt("찾아 줘", "p1")
            bad += [(c, "bash 에서 막힘") for c in (*split, *always) if kind(bash_at(b, c, cwd=str(tp_root))) is not None]
        case("pitfall-block-free — 고친 꼴과 bash 세션은 막지 않는다", not bad, bad)

    @cell
    def drain_1225_list_args():
        pos = ["set -- $c", 'ts="0.1 0.2 0.3"; swift grab.swift a.mov out $ts', "ts=$(seq 1 9); swift grab.swift a.mov out $ts",
               "ts=$(python3 -c \"print(' '.join(map(str, range(9))))\"); swift grab.swift a.mov out $ts", "ts=$(printf '%s\\n' a b | tr '\\n' ' ')\nswift g.swift $ts"]
        neg = ['ts=$(date +%s); swift grab.swift a.mov out $ts', "ts=$(seq 1 9); swift grab.swift a.mov out ${=ts}", 'f=$(basename "$x"); cat $f',
               'ts=$(seq 1 9); echo "$ts"', 'case "$f" in *.md) echo d;; esac']
        with login_shell("/bin/zsh"):
            f = lambda c: [k for k, _ in pitfall_hits(c, str(tp_root)) if k.startswith("zsh-nosplit") or k == "glob-none"]
            bad = [("놓침", c) for c in pos if not f(c)] + [("오탐", c, f(c)) for c in neg if f(c)]
        case("pitfall-list-args — 여러 값이 든 변수를 따옴표 없이 여러 인자 자리에 주면 경고한다 · 한 값 치환과 `${=이름}` · case 꼴 글롭은 조용하다(F-1093)", not bad, bad)
        b = S("d25m")
        b.prompt("찾아 줘", "p1")
        with login_shell("/bin/zsh"):
            why = ((bash_at(b, "grep -rn x entries --include=*.swift | head -5", cwd=str(tp_root)) or {}).get("hookSpecificOutput") or {}).get("permissionDecisionReason") or ""
        case("pitfall-block-carries-rest — 막을 때 같은 명령의 다른 경고(head)도 사유에 함께 싣는다(F-1239)", "함께 볼 것" in why, why)
        real = globals()["_long_command"]
        try:
            globals()["_long_command"] = lambda c: 1 / 0
            got = long_foreground({"command": "ls"})
        finally:
            globals()["_long_command"] = real
        case("pitfall-foreground-open — 긴 명령 판정이 터져도 통과한다(F-1153)", got == [], got)

    @cell
    def drain_1225_foreground():
        pos = [{"command": "ls", "timeout": 3000000}, {"command": "ls", "timeout": 600000}, {"command": "python3 scripts/gate_check.py --self-test"},
               {"command": "python3 /p/scripts/gate_check.py /w/gates/plan.md"}, {"command": "bash scripts/health-check.sh"}]
        neg = [{**x, "run_in_background": True} for x in pos] + [{"command": "ls", "timeout": 120000}, {"command": "bash scripts/health-check.sh --preflight"},
               {"command": "python3 scripts/gate_check.py --only S1 /w/gates/plan.md"}, {"command": "python3 scripts/gate_check.py --status /w/gates/plan.md"},
               {"command": "grep -n x scripts/gate_check.py scripts/health-check.sh.bak"}, {"command": "echo 'gate_check.py --self-test'"}]
        b = S("d25f")
        b.prompt("돌려 줘", "p1")
        o = b.pre("Bash", pos[2])
        bad = [("놓침", x) for x in pos if not long_foreground(x)] + [("오탐", x) for x in neg if long_foreground(x)]
        case("pitfall-foreground — 제한 10분 이상 · 오래 걸리는 플러그인 명령을 전경으로 띄우면 경고한다 · 백그라운드면 조용하다(F-1153)",
             not bad and kind(o) is None and "run_in_background" in ctx(o), (bad, o))

    def waits(c, **kw):
        return [k for k, _ in long_foreground({"command": c, **kw}) if k == "fg-wait"] == ["fg-wait"]

    @cell
    def f1403_waits():
        b = S("f1403")
        b.prompt("돌려 줘", "p1")
        o = b.pre("Bash", {"command": "sleep 90; tail -5 out.log"})
        got = [waits(c) for c in ("sleep 60", "sleep 30 && sleep 30", "sleep 1m", "x=$(sleep 90; cat f)", "bash -c 'sleep 90'", "if true; then sleep 75; fi")]
        case("f1403-long-sleep-warned — 합쳐 60초 이상인 전경 sleep 에 경고한다 · 막지 않는다(F-1403)",
             all(got) and kind(o) is None and "합쳐 90초" in ctx(o) and "run_in_background" in ctx(o), (got, o))
        got = [waits(c) for c in ("until grep -q DONE out.log; do sleep 30; done", "while kill -0 $P 2>/dev/null; do sleep 10; done",
                                  "for i in 1 2 3; do sleep 20; grep -c x out.log; done", "while sleep 15; do date; done",
                                  "while true; do if [ -f x ]; then break; fi; sleep \"$T\"; done", "while true; do if [ -f x ]; then break; else sleep 9; fi; done")]
        case("f1403-poll-loop-warned — 반복 안에서 되묻는 전경 기다림에 경고한다(F-1403)", all(got), got)
        got = [waits("until [ -f done.txt ]; do sleep 2; done"), waits("while ! test -f x; do sleep 0.5; done"), waits("for i in 1 2; do sleep 5; done")]
        case("f1403-short-poll-warned — while · until 은 짧은 간격이어도, for 는 5초부터 경고한다(F-1403)", all(got), got)
        got = [c for c in ("sleep 59", "sleep 20; sleep 20", "for i in 1 2 3; do sleep 4; done", "sleep \"$T\"", "while read -r l; do echo $l; done < f; sleep 3",
                           "for f in a b; do cat $f; done && sleep 9") if waits(c)]
        case("f1403-short-sleep-quiet — 60초 아래 · 값을 모르는 sleep · 끝난 반복 뒤의 sleep 은 조용하다(F-1403)", not got, got)
        got = [c for c in ("sleep 300 &", "(sleep 90; echo x) & ls", "while true; do sleep 5; done & ls", "sleep 90 && echo x & ls", "w() { sleep 90; }; ls") if waits(c)]
        quiet = [waits("sleep 90", run_in_background=True), waits("until test -f x; do sleep 5; done", run_in_background=True)]
        case("f1403-background-quiet — run_in_background · `&` 로 보낸 문장 · 정의만 한 함수는 조용하다(F-1403)", not got and not any(quiet), (got, quiet))
        got = [c for c in ("echo 'sleep 90'", "grep -n \"sleep 90\" a.sh", "cat <<'E'\nwhile true; do sleep 90; done\nE", "git log --grep='until sleep 90'") if waits(c)]
        case("f1403-quoted-quiet — 따옴표 · heredoc 속 글의 sleep 은 기다림이 아니다(F-1403)", not got, got)

    def zsh_kinds(c, cwd=None):                    # zsh 세션에서 그 명령이 내는 꼴들
        with login_shell("/bin/zsh"):
            return [k for k, _ in pitfall_hits(c, str(cwd or tp_root))]

    @cell
    def f1239_zsh_globs():
        import unicodedata
        z = tmp / "zg"
        (z / "src" / "a" / "b").mkdir(parents=True)
        (z / "nfd").mkdir()
        for p in ("src/X.swift", "src/a/b/Y.swift", ".hid", "9.md", "nfd/" + unicodedata.normalize("NFD", "가나.md")):
            (z / p).write_text("x\n", encoding="utf-8")
        k = lambda c: zsh_kinds(c, z)
        stop = ["ls src/**/*.none", "ls -d [^.a-z0-9]*", "ls src/*.none; ls src/**/*.swift"]
        ok = ["ls src/**/X.swift", "ls src/**/Y.swift", "ls -d .[^.]*", "ls [[:digit:]]*"]
        got = [(c, k(c)) for c in stop if k(c) != ["glob-none"]] + [(c, k(c)) for c in ok if k(c)]
        case("f1239-glob-zsh-grammar — `**/`(0단계 이상) · `[^x]` · `[[:digit:]]` 를 zsh 뜻으로 잰다 · 정말 맞추는 파일이 없으면 막는다", not got, got)
        got = [k(c) for c in ("ls nfd/가*", "ls nfd/ga*")]
        case("f1239-glob-decomposed-name — 풀어쓴 한글 이름에 맞을 수 있는 글롭은 막지 않고 알린다 · ASCII 무매칭은 막는다", got == [["glob"], ["glob-none"]], got)
        real = globals()["GLOB_DIRS"]
        try:
            globals()["GLOB_DIRS"] = 2
            got = [k("ls src/**/*.none"), k("ls src/**/X.swift")]
        finally:
            globals()["GLOB_DIRS"] = real
        case("f1239-glob-dir-limit — 폴더 수 상한을 넘으면 '없음' 으로 단정하지 않고 알린다 · 상한 안에서 찾으면 조용하다", got == [["glob"], []], got)
        asks = ["ls *.none 2>/dev/null || echo 없음", "ls *.none 2>/dev/null | grep -q . || echo 없음", "if ls *.none >/dev/null 2>&1; then echo y; fi", "x=$(ls *.none 2>/dev/null || true)",
                '[ -z "$(ls *.none 2>/dev/null)" ] && echo 비었다']
        got = [(c, k(c)) for c in asks if k(c) != ["glob"]] + [(c, k(c)) for c in ("export P=*.none", "local P=*.none") if k(c)]
        got += [(c, k(c)) for c in ("ls *.none", "ls *.none && echo 있음", "ls *.none | wc -l", "ls *.none | wc -l; false || echo 없음", "grep -rn x src --include=*.none || echo 없음") if k(c) != ["glob-none"]]
        case("f1239-glob-handled-failure — 있는지 묻는 글롭(`||` · if · `[`)은 알리기만 하고 선언 값은 보지 않는다 · 옵션 값 글롭과 그냥 읽기는 막는다", not got, got)

    @cell
    def f1172_modifier_words():
        k = lambda c: [x for x in zsh_kinds(c) if x.startswith("zsh-modifier")]
        body = "$(cat <<'EOF'\n$SHA:src/a.swift 를 읽던 자리를 고친다\nEOF\n)"
        stop = ['echo "$T:end"; git show $SHA:src/a.swift', "x=$(git show $SHA:src/a.swift)", 'gh pr create --body "$(cat <<EOF\n$SHA:refs\nEOF\n)"']
        got = [(c, k(c)) for c in stop if k(c) != ["zsh-modifier-repo"]]
        got += [(c, k(c)) for c in ('echo "$T:end"; git show "${SHA}:src/a.swift"', 'A=x"$n:end"; x=`git show abcdefgh`') if k(c) != ["zsh-modifier"]]
        case("f1172-modifier-later-word — 앞에 다른 수식어가 있어도 저장소 명령의 수식어를 막는다 · 저장소 명령이 바르면 알리기만 한다", not got, got)
        got = [(c, k(c)) for c in (f'git commit -m "{body}"', f'gh pr create --title "it\'s" --body "{body}"', "git commit -m \"it's $(cat <<'끝'\n$SHA:src\n끝\n)\"",
                                      body.replace("EOF", "PR-BODY").join(('gh pr create --body "', '"')), 'gh pr create --body "$(cat <<\\EOF\n$SHA:src/a.swift\nEOF\n)"') if k(c)]
        case("f1172-modifier-quoted-body — 따옴표 heredoc 으로 준 커밋 · PR 본문의 `$이름:글자` 는 셸이 펴지 않는다 — 조용하다", not got, got)

    @cell
    def f1239_python_source():
        long_ko = 'x = "' + "가" * 340 + '"'
        k = lambda c: "py-long-utf8" in zsh_kinds(c)
        stop = [f"python3 - <<'PY'\n{long_ko}\nPY", f"python3 -X utf8 - <<'PY'\n{long_ko}\nPY", f"python3 <<PY\n{long_ko}\nPY", f"cat > gen.py <<'EOF'\n{long_ko}\nEOF\npython3 gen.py",
                f"cat > \"$J/gen.py\" <<'EOF'\n{long_ko}\nEOF\npython3 $J/gen.py"]
        ok = [f"cat > notes.md <<'EOF'\npython3 s.py 로 돌린다\n{long_ko}\nEOF", f"python3 -c 'print(1)'; cat > n.md <<'EOF'\n{long_ko}\nEOF",
              f"python3 -c '{long_ko}'", f"python3 s.py <<'EOF'\n{long_ko}\nEOF", f"python3 - <<'PY'\n# -*- coding: utf-8 -*-\n{long_ko}\nPY"]
        got = [("놓침", c[:50]) for c in stop if not k(c)] + [("오탐", c[:50]) for c in ok if k(c)]
        PY_LONG_SEEN["python3"] = False
        quiet = [c[:50] for c in stop if k(c)]
        PY_LONG_SEEN["python3"] = True
        (tp_root / "python3").write_text("#!/bin/sh\ntouch \"$0.ran\"\n", encoding="utf-8")
        (tp_root / "python3").chmod(0o755)
        for p in (str(tp_root), "/usr/bin/../.." + os.path.realpath(tp_root)):
            k(f"{p}/python3 - <<'PY'\n{long_ko}\nPY")
        path = os.environ["PATH"]
        for name, out in (("python3.98", ":"), ("python3.99", "echo 'SyntaxError: Non-UTF-8 code' >&2; exit 1")):   # 읽는 python · 못 읽는 python
            (tp_root / name).write_text(f"#!/bin/sh\ncat > /dev/null\n{out}\n", encoding="utf-8")
            (tp_root / name).chmod(0o755)
        os.environ["PATH"] = f"{tp_root}{os.pathsep}{path}"
        try:
            probe = [_py_long_fails(n) for n in ("python3.98", "python3.99", "python3.97")]
        finally:
            os.environ["PATH"] = path
        real = "/usr/bin/python3"
        run = os.path.exists(real) and subprocess.run([real, "-"], input=(long_ko + "\n").encode(), capture_output=True).returncode != 0
        case("f1239-py-measured — 긴 한글 줄을 읽는 python 이면 조용하다 · 판정이 실제로 돌린 결과와 같다 · 명령이 적은 낯선 경로의 python 은 부르지 않는다",
             not quiet and probe == [False, True, False] and _py_long_fails(real) == run and not (tp_root / "python3.ran").exists(), (quiet, run, probe))
        case("f1239-py-source-only — python 이 읽는 heredoc · 같은 명령이 쓴 `.py` 의 긴 한글 줄만 막는다 · 문서 heredoc · `-c` · 표준 입력 자료는 조용하다", not got, got)

    @cell
    def f857_shell_bodies():
        (tp_root / "tail.sh").write_text("echo \"${n}개\" # $n개\necho it\\'s # $n개\n", encoding="utf-8")
        (tp_root / "hash.sh").write_text('echo "번호 # $n개"\n', encoding="utf-8")
        k = lambda c: "var-nonascii" in zsh_kinds(c)
        stop = ["bash <<'EOF'\nn=3; echo \"$n개\"\nEOF", "bash -euo pipefail <<'EOF'\necho \"$n개\"\nEOF", "cat > a.sh <<'EOF'\necho \"$n개\"\nEOF\nbash a.sh", "zsh -s <<'EOF'\necho \"$n개\"\nEOF", "bash hash.sh"]
        ok = ["cat > a.md <<'EOF'\n가격 $n개\nEOF", "cat > a.md <<'END-MSG'\n가격 $n개\nEND-MSG", "cat <<'A'\nA\ncat <<'B'\n가격 $n개\nB", "cat <<'E'\n가격 $n개\nE\n" * 65, "bash run.sh <<'EOF'\n가격 $n개\nEOF", "bash tail.sh", "ls entries # $n개"]
        got = [("놓침", c) for c in stop if not k(c)] + [("오탐", c) for c in ok if k(c)]
        case("f857-shell-stdin-body — 셸이 표준 입력 heredoc · 같은 명령이 쓴 `.sh` 로 돌리는 본문도 본다 · 자료 heredoc · 줄 끝 주석은 조용하다", not got, got)
        got = [[x for x in zsh_kinds(f"{sh} <<'EOF'\nF=\"a b\"\nfor f in $F; do echo $f; done\nEOF") if x.startswith("zsh-nosplit")] for sh in ("zsh", "bash")]
        case("f1019-zsh-stdin-body — zsh 가 표준 입력으로 돌리는 본문의 안 나뉘는 목록을 알린다 · bash 면 조용하다", got == [["zsh-nosplit"], []], got)

    @cell
    def f1151_heredoc_limit():
        t = time.monotonic()
        for f in (_zsh_cond_alt, _no_quoted_text):
            f("<<x a\n" * 10000)
        spent = time.monotonic() - t
        kept = _no_quoted_text("cat <<'EOF'\n$n개\nEOF\necho 끝")
        many = _zsh_cond_alt("cat <<'E'\n${X:+--flag \"$X\"}\nE\n" * (HEREDOC_MAX + 1))
        case("f1151-heredoc-limit — 끝 표지 없는 `<<` 가 만 개여도 바로 끝나고, 보통 명령의 따옴표 heredoc 본문은 그대로 걷는다 · 상한을 넘어 못 걷으면 판정하지 않는다",
             spent < 0.5 and "$n개" not in kept and many is None, (spent, kept, many))

    @cell
    def f1181_values():
        k = lambda c, kind: kind in zsh_kinds(c)
        r = tp_root
        got = [c for c in (f"D={r}; export D={r}/entries; ls $D/F-*.md", f"D={r}; D+=/entries; ls $D/F-*.md", f"local D={r}; D={r}/entries; ls $D/F-*.md") if not k(c, "glob")]
        got += [c for c in (f"D={r}/entries; ls $D/F-*.md", f"D={r}/entries; export X=1; ls $D/F-*.md", f"export D={r}/entries; ls $D/F-*.md") if k(c, "glob") or k(c, "glob-none")]
        case("f1181-literal-reassigned — export · local · `+=` 로 다시 묶인 변수는 옛 값으로 재지 않는다 · 한 번만 묶은 값은 편다", not got, got)
        got = [c for c in ("wc -l notes.md; grep -rn x src | head", "grep -c x notes.md; grep -rn x src | head") if not k(c, "head")]
        got += [c for c in ("grep -rn x src | head -5; n=$(grep -rn x src | wc -l); echo $n", "grep -c x src/a.md; grep -n x src/a.md | head") if k(c, "head")]
        case("f1181-head-same-target — 다른 대상의 개수는 잘린 목록을 덮지 않는다 · 같은 대상의 개수를 함께 내면 조용하다", not got, got)

    @cell
    def f1151_order_and_option():
        k = lambda c: [x for x in zsh_kinds(c) if x.startswith("zsh-nosplit")]
        got = [k("$G --x; G=/opt/ax"), k("G=/opt/ax; $G --x")]
        case("f1151-used-before-assigned — 대입보다 먼저 쓴 명령 변수는 값을 모른다 · 대입 뒤에 쓰면 조용하다", got == [["zsh-nosplit"], []], got)
        loop = 'F="a b"; for x in $F; do echo $x; done'
        got = [k(p + loop) for p in ("setopt sh_word_split; ", "emulate sh; ", "", "set -o pipefail; ")]
        case("f1234-split-option — 낱말을 나누게 하는 옵션이 보이면 막지 않고 알린다 · 상관없는 옵션이면 그대로 막는다",
             got == [["zsh-nosplit"]] * 2 + [["zsh-nosplit-sure"]] * 2, got)
        stop = ["F=$(git diff --name-only); git add $F", "F=$(git ls-files '*.md'); cat $F", "F=$(seq 1 9); swift g.swift $F"]
        ok = ["n=$(seq 1 9 | wc -l); echo $n", "F=$(git diff --name-only | head -1); git add $F", "F=$(git rev-parse HEAD); git show $F"]
        got = [("놓침", c) for c in stop if not k(c)] + [("오탐", c) for c in ok if k(c)]
        case("f1093-list-last-stage — 파일 목록을 내는 git 치환도 여러 값이다 · 뒤 칸이 한 값으로 줄이면 조용하다", not got, got)

    @cell
    def f1153_options():
        g = "scripts/gate_check.py"
        long = [f"python3 -B {g} --self-test", f"python3 -X utf8 {g} plan.md", f"python3 {g} --reverify --budget 590 plan.md", f"python3 {g} --baseline-probe plan.md --allow-pass G1",
                "bash -x scripts/health-check.sh", "bash -euo pipefail scripts/health-check.sh"]
        short = [f"python3 -B {g} --status plan.md", f"python3 {g} --only G1 --budget 590 plan.md", f"python3 {g} --verdict-check a.json plan.md", f"python3 {g} --help",
                 "bash -n scripts/health-check.sh", f"python3 -m py_compile {g}", f"python3 - {g} plan.md <<'EOF'\nprint(1)\nEOF", "bash -x scripts/health-check.sh --preflight"]
        got = [("놓침", c) for c in long if not long_foreground({"command": c})] + [("오탐", c) for c in short if long_foreground({"command": c})]
        case("f1153-options — 인터프리터 옵션 · `--budget` · `--allow-pass` 가 붙어도 원장 전체를 도는 호출을 알린다 · 고른 게이트 · 읽기 모드 · 구문 검사는 조용하다", not got, got)

    @cell
    def f1239_named_off():
        got = []
        with login_shell("/bin/zsh"):
            for i, off in enumerate(("T-PITFALL", "CW")):
                b = S(f"off{i}", FZ_GUARD_DISABLE=off)
                b.prompt("찾아 줘", "p1")
                got.append(bash_at(b, "grep -rn x entries --include=*.none", cwd=str(tp_root)))
        why = ((got[1] or {}).get("hookSpecificOutput") or {}).get("permissionDecisionReason") or ""
        case("f1239-named-off — FZ_GUARD_DISABLE=T-PITFALL 이면 막음 · 경고가 없다 · 다른 규칙을 꺼도 그대로 막고, 문구가 끄는 이름을 적는다",
             got[0] is None and kind(got[1]) == "deny" and "FZ_GUARD_DISABLE=T-PITFALL" in why and "fz-guard/disable" in why and "fz-guard/disable" in THREADS_DENY, got)

    @cell
    def drain_1225_p4_text():
        o = fz("d25p").pre("Bash", {"command": "bash scripts/gpt-choice.sh get; echo x > a.txt"})
        why = (o.get("hookSpecificOutput") or {}).get("permissionDecisionReason") or ""
        case("pitfall-p4-allowed — P4 거부 문구가 승인 전 허용 명령(PLUGIN_READ 전부)을 단독 호출로 부르라고 적는다(F-1176)",
             kind(o) == "deny" and all(n in why for n in PLUGIN_READ) and "decide|get|options" in why and "own Bash call" in why, why)

    @cell
    def f1036_ctx():
        # F-1036 — 셸 함정 경고는 모델 칸(additionalContext)에도 간다 · systemMessage 는 사용자 화면뿐(2026-12-15 claude -p 실측)
        s = S("f1036a")
        s.prompt("근거를 찾아 줘", "p1")
        a = bash_at(s, "cd sub && ls", cwd=str(tp_root))
        b = bash_at(s, "cd sub && pwd", cwd=str(tp_root))
        again = bash_at(s, "cd sub && pwd", cwd=str(tp_root))
        case("f1036-ctx-each-command — 같은 prompt 안 다른 두 명령의 같은 꼴은 둘 다 additionalContext 에 경고 1줄(F-1036)",
             ctx(a).count(WARN_PITFALL) == 1 and ctx(b).count(WARN_PITFALL) == 1, (a, b))
        case("f1036-sysmsg-once-per-kind — 사용자 화면 systemMessage 는 prompt · 꼴마다 첫 호출만(그대로)", bool(pit(a)) and not pit(b), (a, b))
        case("f1036-ctx-same-command-once — 같은 명령 문자열 재시도는 모델 칸에 다시 싣지 않는다", not ctx(again), again)
        st = fresh()
        for i in range(4 * KEEP_PROMPTS + 8):
            pitfall_warn(None, st, "p1", [("cd", "cd sub")], f"cd sub && ls {i}")
        trim(st)
        case("f1036-ctx-state-separate — 모델 칸 키가 상한을 넘어도 사용자 억제 키(pitfall:<prompt>:<꼴>)는 남는다 · 모델 칸 키도 상한 안",
             "pitfall:p1:cd" in st["warned"] and len(st["ctx_warned"]) == 4 * KEEP_PROMPTS, (st["warned"][-3:], len(st["ctx_warned"])))
        k = S("f1036k", FZ_GUARD_PROTECTED=prot)
        k.prompt("분석해줘", "p1")
        ask = bash_at(k, "cd $X && ls")
        case("f1036-ctx-merge-ask — 보호 경로 ask 와 합쳐도 결정과 additionalContext 가 함께 남는다",
             kind(ask) == "ask" and WARN_PITFALL in ctx(ask), ask)
        w = fz("f1036d")
        deny = w.pre("Bash", {"command": "cd sub && echo x > a.txt"})
        case("f1036-ctx-merge-deny — P4 deny 와 합쳐도 결정과 additionalContext 가 함께 남는다",
             kind(deny) == "deny" and WARN_PITFALL in ctx(deny), deny)
        with login_shell("/bin/zsh"):
            r = S("f1036r")
            r.prompt("PR 만들어 줘", "p1")
            real = bash_at(r, 'gh pr create --base main --head "$U:feature/x" --title t --body b')
        why = (real.get("hookSpecificOutput") or {}).get("permissionDecisionReason") or ""
        case("f1036-real-f1008 — F-1008 실제 꼴(`--head \"$U:f…\"`)은 사유를 모델에 싣고 막는다(zsh 수식어 · F-1172)",
             kind(real) == "deny" and "$U:f" in why, real)

    @cell
    def f1019_script_and_args():
        sc = tmp / "f1019"
        sc.mkdir(exist_ok=True)
        disk = sc / "disk.sh"
        disk.write_text("xy=$(echo 1 2)\nset -- $xy\necho \"$1\"\n", encoding="utf-8")
        f = str(sc / "w.sh")
        hd = "cat > {f} <<'EOF'\nxy=$(echo 1 2)\nset -- $xy\nEOF\n{run} {f}"

        def zs(c):
            return any(k == "zsh-nosplit" for k, _ in pitfall_hits(c, str(sc)))
        with login_shell("/bin/zsh"):
            got = {r: zs(hd.format(f=f, run=r)) for r in ("source", ".", "zsh", "bash")}
            on_disk = zs(f"source {disk}")
            lit, quoted = zs('D="a b c"; grep -rl x $D'), zs('D="a b c"; grep -rl x "$D"')
            prefix, plain = zs('D="a b" grep -rl x $D'), zs('D=abc; grep -rl x $D')
        with login_shell("/bin/bash"):
            b_lit, b_src = zs('D="a b c"; grep -rl x $D'), zs(hd.format(f=f, run="source"))
        case("f1019-heredoc-source-zsh — zsh 에서 같은 명령의 따옴표 heredoc 이 쓴 파일을 source 로 돌리면 본문의 `set -- $x` 를 경고한다", got["source"], got)
        case("f1019-heredoc-dot-zsh — 같은 꼴을 `.` 로 돌려도 경고한다", got["."], got)
        case("f1019-heredoc-zsh-cmd — 같은 꼴을 `zsh 파일` 로 돌려도 경고한다", got["zsh"], got)
        case("f1019-heredoc-bash-clean — `bash 파일` 은 bash 가 나눈다 — 경고 없음 · 세션 셸이 bash 면 source 도 없음",
             not got["bash"] and not b_src, (got, b_src))
        case("f1019-source-file-zsh — 디스크 파일을 source 하면 본문을 읽어 경고한다", on_disk, on_disk)
        case("f1019-arg-split-literal — 같은 명령에서 공백 든 값을 따로 대입한 변수를 따옴표 없이 인자로 쓰면 zsh 에서 경고(재관측 3) · "
             "앞에 붙인 대입 · 공백 없는 값은 조용하다", lit and not prefix and not plain, (lit, prefix, plain))
        case("f1019-arg-quoted-clean — 따옴표 친 인자는 경고 없음", not quoted, quoted)
        case("f1019-arg-bash-clean — 세션 셸이 bash 면 경고 없음", not b_lit, b_lit)

    @cell
    def f1030_explicit_methods():
        # F-1030(wave2 S17) — gh api 쓰기 메서드를 -X · --method · --method= · -XDELETE · 경로 뒤 -X · 소문자로 줘도 검사 뒤 `;` · 줄바꿈이면 deny ·
        # `&&` 는 통과 · 읽기(GET 암시 · -X GET · -q)는 같은 꼴이어도 통과
        checks = ["test -f x", "grep -q x f", "python3 scripts/check_x.py"]
        writes = ["gh api -X POST repos/o/r/issues/1/comments", "gh api -X PUT repos/o/r/pulls/1/merge", "gh api -X DELETE repos/o/r/issues/comments/9",
                  "gh api --method POST repos/o/r/issues", "gh api --method=PUT repos/o/r/pulls/1/merge", "gh api -XDELETE repos/o/r/issues/comments/9",
                  "gh api repos/o/r/issues/comments/9 -X DELETE", "gh api -X post repos/o/r/issues/1/comments"]
        gets = ["gh api repos/o/r/pulls/1", "gh api -X GET repos/o/r/pulls/1", "gh api repos/o/r/pulls/1 -q .title"]
        s = S("f1030m")
        s.prompt("PR 고쳐 줘", "p1")

        def dec(c):
            o = bash_at(s, c)
            return kind(o), ((o or {}).get("hookSpecificOutput") or {}).get("permissionDecisionReason") or ""
        miss = [(c, w, sep) for c in checks for w in writes for sep in ("; ", "\n")
                if not (lambda d: d[0] == "deny" and "&&" in d[1] and "F-1030" in d[1])(dec(c + sep + w))]
        case("f1030-explicit-methods-deny — 검사 3꼴 × 명시 쓰기 메서드 8꼴 × `;` · 줄바꿈 전부 deny · 사유에 `&&` 꼴 · F-1030", not miss, miss[:5])
        andp = [(c, w) for c in checks for w in writes if dec(f"{c} && {w}")[0] is not None]
        getp = [(c, g, sep) for c in checks for g in gets for sep in ("; ", "\n") if dec(c + sep + g)[0] is not None]
        case("f1030-explicit-methods-allow — 같은 쓰기를 `&&` 로 이으면 통과 · 읽기 3꼴은 `;` · 줄바꿈이어도 통과", not andp and not getp, (andp[:3], getp[:3]))

    @cell
    def f1030_chain():
        # F-1030 — 검사 뒤 `;` · 줄바꿈으로 이은 바깥 쓰기는 deny(사유에 `&&` 꼴) · `&&` · errexit 아래 평범한 검사 · `|| exit` 는 통과
        checks = ['python3 -c "assert 1 == 2"', "test -f x", "[ -f x ]", "[[ -f x ]]", "grep -q x f", "cmp a b", "diff a b",
                  "python3 scripts/check_x.py", "bash scripts/lint_y.sh"]
        writes = ["gh pr create --title t --body b", "gh pr edit 1 --body b", "gh pr comment 1 --body b", "gh pr merge 1",
                  "gh issue create --title t", "gh issue comment 1 --body b", "gh api repos/o/r/issues/1/comments -f body=x",
                  "gh api -X PATCH repos/o/r/pulls/1", "git push origin HEAD"]
        s = S("f1030")
        s.prompt("PR 고쳐 줘", "p1")

        def dec(c, sess=s):
            o = bash_at(sess, c)
            return kind(o), ((o or {}).get("hookSpecificOutput") or {}).get("permissionDecisionReason") or ""
        bad = [(c, w, sep) for c in checks for w in writes for sep in (";", "\n")
               if not (lambda d: d[0] == "deny" and "&&" in d[1] and "F-1030" in d[1])(dec(f"{c}{sep} {w}" if sep == ";" else f"{c}{sep}{w}"))]
        case("f1030-kinds-table — 검사 9꼴 × 바깥 쓰기 9꼴 × `;` · 줄바꿈 전부 deny · 사유에 `&&` 꼴 · F-1030", not bad, bad[:5])
        real = dec("python3 - <<'PY'\nbody = open('b.md').read()\nassert body.endswith('\\n'), 'boundary'\nPY\ngh pr edit 1 --body-file b.md")
        case("f1030-deny-check-newline — 엔트리의 실제 꼴(python heredoc assert 줄바꿈 gh pr edit)을 deny", real[0] == "deny", real)
        ok = [c for c in [f"{c} && {w}" for c in checks for w in writes]
              + ["if grep -q x f; then git push; fi", "grep -q x f && echo ok && git push"] if dec(c)[0] == "deny"]
        case("f1030-allow-and-chain — `검사 && 쓰기` 81꼴 · if 조건이 막는 본문 안 쓰기 · `&&` 만 이은 긴 사슬은 통과", not ok, ok[:5])
        ex = [dec(c)[0] for c in ("set -e; grep -q x f; gh pr create --title t", "set -eu\ntest -f x\ngit push",
                                   "grep -q x f || exit 1; git push", "test -f x || { echo no; exit 1; }; git push")]
        case("f1030-allow-errexit — `set -e` 아래 평범한 검사 · `|| exit 1` · `|| { …; exit 1; }` 는 통과", ex == [None] * 4, ex)
        exo = dec("set -o errexit\ntest -f x\ngit push")[0]
        case("f1030-allow-errexit-o — `set -o errexit` 아래 평범한 검사도 통과", exo is None, exo)
        ao = [dec(c)[0] for c in ("set -e; grep -q x f && echo ok; git push", "set -e; grep -q x f || true; git push",
                                   "set -e\ngrep -q x f | cat\ngit push")]
        case("f1030-deny-errexit-andor — errexit 아래라도 검사가 and-or 목록 · 파이프 안이면 deny", ao == ["deny"] * 3, ao)
        fi = dec("set -e; if grep -q x f; then echo y; fi; git push")[0]
        case("f1030-deny-errexit-if — errexit 아래라도 if 조건의 검사 뒤 fi 밖 쓰기는 deny", fi == "deny", fi)
        ng = dec("set -e; ! grep -q x f; git push")[0]
        case("f1030-deny-errexit-negated — errexit 아래라도 `!` 안 검사 뒤 쓰기는 deny", ng == "deny", ng)
        nc = [dec(c)[0] for c in ("echo hi; gh pr create --title t", "ls\ngit push", "set +e; git push", "gh pr view 1; grep -q x f; echo ok")]
        case("f1030-allow-no-check — 검사가 없거나 쓰기가 없으면 통과", nc == [None] * 4, nc)
        x = "grep -q x f; git push"
        off = [dec(x, S("f1030o", FZ_GUARD_DISABLE=v))[0] for v in ("CW", "all")]
        case("f1030-rule-off — 같은 입력이 규칙 기본값에서 deny · CW · all 끄기 값에서 통과", dec(x)[0] == "deny" and off == [None, None], (dec(x), off))
        # F-1049 — 묶음은 한 문장이다: 검사 && 묶음 안 쓰기는 통과 · 묶음 앞에서 끊긴 꼴과 묶음 안에서 끊긴 꼴은 deny
        w = "gh pr comment 1 --body ready"
        br_ok = [dec(c)[0] for c in (f"test -f r && {{ printf ok; {w}; }}", f"test -f r && {{ printf ok\n{w}\n}}",
                                      f"grep -q x f && {{ a || b; {w}; }}", f"test -f r && {{ {{ a; }}; {w}; }}")]
        PUSH, EDIT, IF = "git " + "push", "gh pr " + "edit 1 --add-reviewer", "if [ -z \"$R\" ]; then"
        picks = {   # F-1433 — 값을 고르는 조건은 검사가 아니다. 조건 다섯마다 하나를 어긴 꼴은 그대로 막힌다
            "f1433-list-assign-then-push": ("", f'[[ -z $R ]] && R=origin; {PUSH} "$R"', f'[ -n "$C" ] && R="$C"\n{PUSH} "$R" && {EDIT} x'),
            "f1433-if-assign-then-push": ("", f'{IF} R=origin; fi\n{PUSH} -u "$R" b', f'{IF}\n  R=origin\nfi\n{PUSH} "$R"'),
            "f1433-pick-remote-then-push": ("", f'R=origin\n[ -n "$C" ] && R="$C"\n{PUSH} "${{R}}" HEAD:b', f'C=$(diff a b); C=up; [ -n "$C" ] && R="$C"; {PUSH} "$R"'),
            "f1433-pr-edit-with-value": ("", f'[ -n "$C" ] && V="${{V:+$V,}}$C"\n{EDIT} "$V"'),
            "f1433-if-with-echo-blocked": ("deny", f'{IF} R=origin; echo "$R"; fi\n{PUSH} "$R"', f'{IF} R=origin; else R=up; fi\n{PUSH} "$R"', f'{IF} echo "$R"; fi\n{PUSH} "$R"'),
            "f1433-list-echo-blocked": ("deny", f'[ -n "$C" ] && echo "$C"; {PUSH} "$C"', f'[ -n "$C" ] && V="$C" && check_x.sh; {PUSH} "$V"', f'[ -n "$C" ] && V="$C" cat; {PUSH} "$V"'),
            "f1433-bare-test-blocked": ("deny", f'[ -n "$C" ]; {PUSH} "$C"', f'[ -f a ]; [ -n "$C" ] && V="$C"; {PUSH} "$V"', f'[ -n "$C" ] && V="$C"; [ -f a ]; {PUSH} "$V"', f'[ -f "$C" ] && R="$C"; {PUSH} "$R"',
                                        f'[ -n "$C" ]\nR="$C"\n{PUSH} "$R"'),
            "f1433-cmp-blocked": ("deny", f'[ -n "$C" ] && V="$C"; cmp a b; {PUSH} "$V"', f'if ! cmp a b; then R="$R"; fi; {PUSH} "$R"', f'diff -n "$C" b && V="$C"; {PUSH} "$V"'),
            "f1433-unused-result-blocked": ("deny", f'[ -n "$C" ] && V="$C"; {PUSH}', f'[ -n "$C" ] && V="$C"; {EDIT} "$C"; {PUSH} "$V"', f"[ -n \"$C\" ] && V=\"$C\"; {PUSH} '$V'", f'[ -n "$C" ] && V="$C"; {PUSH} "$VX"'),
            "f1433-only-printed-blocked": ("deny", f'[ -n "$C" ] && V="$C"; printf "%s" "$V"; {PUSH}'),
            "f1433-reassigned-blocked": ("deny", f'[ -n "$C" ] && R="$C"; R=up; {PUSH} "$R"', f'[ -n "$C" ] && R="$C"; read -r R; {PUSH} "$R"'),
            "f1433-compare-picks-remote-blocked": ("deny", f'R=origin; cmp a b && R=up; {PUSH} "$R"', f'[ "$C" = b ] && R="$C"; {PUSH} "$R"', f'[ -n "$C" ] && R=up; {PUSH} "$R"'),
            "f1433-check-result-in-variable-blocked": ("deny", f'V=$(diff a b); [ -z "$V" ] && V=x; {PUSH} "$V"', f'V=$(check_x.sh)\n[ -n "$V" ] && R="$V"\n{PUSH} "$R"', f'[ -n "$C" ] && V="$C$(cmp a b)"; {PUSH} "$V"',
                                                       f'V=$(diff a b); echo V; [ -z "$V" ] && V=x; {PUSH} "$V"', f'V=$(diff a b); R="$V"; [ -n "$R" ] && B="$R"; {PUSH} "$B"'),
            "f1433-inside-loop-blocked": ("deny", f'for x in a; do [ -n "$C" ] && V="$C"; done; {PUSH} "$V"', f'for x in a; do :; [ -n "$C" ] && V="$C"; done; {PUSH} "$V"', f'( [ -n "$C" ] && V="$C" ); {PUSH} "$V"', f'[ -n "$C" ] && {{ V="$C"; }}; {PUSH} "$V"'),
            "f1433-or-chain-blocked": ("deny", f'[ -n "$C" ] && V="$C" || V=x; {PUSH} "$V"', f'a || [ -n "$C" ] && V="$C"; {PUSH} "$V"', f'[ -n "$C" ] && V="$C" & {PUSH} "$V"'),
        }
        for name, (want, *cmds) in picks.items():
            odd = [x for x in cmds if (dec(x)[0] or "") != want]
            case(f"{name} — {len(cmds)}꼴 · F-1433", not odd, odd)
        case("f1049-brace-group-chained-allowed — `검사 && { …; 쓰기; }` · 줄바꿈 · 안쪽 `||` · 겹친 묶음은 통과", br_ok == [None] * 4, br_ok)
        sh_ok = [dec(c)[0] for c in (f"test -f r && ( printf ok; {w} )", f"test -f r && (a; (b; c); {w})")]
        case("f1049-subshell-group-chained-allowed — `검사 && ( …; 쓰기 )` · 겹친 소괄호는 통과", sh_ok == [None] * 2, sh_ok)
        br_no = [dec(c)[0] for c in (f"test -f r; {{ {w}; }}", f"test -f r && {{ printf ok; }}; {w}",
                                      f"{{ test -f r; {w}; }}", f"test -f r\n{{ printf ok; {w}; }}", f"test -f r && {{ a; }} | {w}")]
        case("f1049-brace-group-broken-denied — 묶음 앞 `;` · 줄바꿈 · 묶음 뒤 `;` · `|` · 묶음 안에서 끊긴 사슬은 deny", br_no == ["deny"] * 5, br_no)
        sh_no = [dec(c)[0] for c in (f"test -f r; ( {w} )", f"test -f r && ( printf ok ); {w}", f"( test -f r; {w} )")]
        case("f1049-subshell-group-broken-denied — 소괄호 앞 · 뒤 `;` · 소괄호 안에서 끊긴 사슬은 deny", sh_no == ["deny"] * 3, sh_no)
        lit = [dec(c)[0] for c in (f"test -f r && echo {{ ; {w}", f"test -f r && '{{' x; {w}")]
        case("f1049-brace-literal-not-group — 인자 자리 · 따옴표 친 `{` 는 묶음이 아니다 — 그 뒤 `;` 가 검사 사슬을 끊어 deny", lit == ["deny"] * 2, lit)

    @cell
    def f860_lang():
        # F-860 — 유효 language 설정(local > project > user)이 Korean 인데 코드 · URL · 경로를 뺀 글자 200+ 의 한글 비율 < 0.30 이면 Stop 을 한 번 되돌린다
        def lg(tag, user=None, proj=None, local=None, transcript=t_cli, prompt="정리해줘", **extra):
            s = S(tag, transcript=transcript, **extra)
            pdir = tmp / tag / "proj"
            for path, v in ((pathlib.Path(s.env["HOME"]) / ".claude" / "settings.json", user),
                            (pdir / ".claude" / "settings.json", proj), (pdir / ".claude" / "settings.local.json", local)):
                path.parent.mkdir(parents=True, exist_ok=True)
                if v is not None:
                    path.write_text(json.dumps({"language": v}), encoding="utf-8")
            s.proj = str(pdir)
            if prompt is not None:
                s.prompt(prompt, "p1")
            return s

        def stop(s, msg, active=False):
            return s.send("Stop", stop_hook_active=active, last_assistant_message=msg, cwd=s.proj)

        def why(o):
            return (o or {}).get("reason") or ""
        en = "This reply drifted into English after the compaction and keeps going in English. " * 4
        ko = "이 답은 지정 언어로 쓴 답이고 코드와 경로는 빼고 잰다. " * 12
        s = lg("lgb", user="Korean")
        first, again = stop(s, en), stop(s, en)
        case("f860-drift-block — 설정 Korean · 영어 응답(글자 200+) 은 Stop block · 사유에 지정 언어와 잰 비율(F-860)",
             blocked(first) and "Korean" in why(first) and "0% Korean" in why(first), first)
        case("f860-once-per-prompt — 같은 prompt 의 다음 Stop 은 막지 않는다", again is None, again)
        case("f860-target-pass — 한국어 응답은 통과", stop(lg("lgt", user="Korean"), ko) is None, "")
        code = "정리했다. " * 2 + "\n```\n" + "english code line inside the fence\n" * 60 + "```\n" + \
            "https://example.com/very/long/english/path " * 5 + "/Users/x/some/english/path.md " * 5 + "`inline english code`" + " 결과는 위와 같다" * 30
        case("f860-strip-code-url-path — 코드 블록 · 인라인 코드 · URL · 경로를 빼면 한국어인 응답은 통과(빼지 않으면 막혔을 양)",
             stop(lg("lgs", user="Korean"), code) is None and language_drift(code.replace("```", ""), {"HOME": str(tmp / "lgs" / "home")}, None) is not None, "")
        ko12 = "결과를 정리했다 " * 12
        blob = ("alpha beta gamma delta epsilon zeta " * 8).strip()
        each = {"fenced": (ko12 + "\n```\n" + blob + "\n```\n", ko12 + "\n" + blob + "\n"),
                "inline": (ko12 + " `" + blob + "` ", ko12 + " " + blob + " "),
                "url": (ko12 + " https://example.com/" + blob.replace(" ", "") + " ", ko12 + " " + blob.replace(" ", "") + " "),
                "path": (ko12 + " /srv/" + blob.replace(" ", "/") + " ", ko12 + " " + blob + " "),
                # 경로 꼴이 URL 덩어리를 먼저 지우므로 URL 꼴만 일하는 자리 = 인라인 코드 바로 뒤에 붙은 URL(앞 글자가 공백이 아니다)
                "url-after-code": (ko12 + " `x`https://example.com/" + blob.replace(" ", "") + " ", ko12 + " x" + blob.replace(" ", "") + " ")}
        miss = [k for i, (k, (w, c)) in enumerate(each.items())
                if not (stop(lg(f"lge{i}a", user="Korean"), w) is None and blocked(stop(lg(f"lge{i}b", user="Korean"), c)))]
        case("f860-strip-each — 코드 블록 · 인라인 코드 · URL · 경로 · 코드 뒤에 붙은 URL 을 하나씩만 둔 응답: 뺀 것은 통과 · 같은 글자를 맨글로 두면 차단(wave2 S17)",
             not miss, miss)
        kn = stop(lg("lgk1", user="한국어"), en)
        case("f860-korean-native-value — 설정값 `한국어` 도 지정 언어다: 영어 응답 차단 · 한국어 응답 통과(wave2 S17)",
             blocked(kn) and stop(lg("lgk2", user="한국어"), ko) is None, kn)
        b199, b200 = "abcd " * 49 + "abc", "abcd " * 50
        case("f860-len-boundary — 199자 통과 · 200자 차단", stop(lg("lgl1", user="Korean"), b199) is None and blocked(stop(lg("lgl2", user="Korean"), b200)), "")
        r29, r30 = "가" * 87 + " " + "a" * 213, "가" * 90 + " " + "a" * 210
        case("f860-ratio-boundary — 한글 0.29 차단 · 0.30 통과", blocked(stop(lg("lgr1", user="Korean"), r29)) and stop(lg("lgr2", user="Korean"), r30) is None, "")
        case("f860-stop-active-pass — stop_hook_active 면 통과", stop(lg("lga", user="Korean"), en, active=True) is None, "")
        case("f860-no-setting-pass — language 설정이 없으면 통과", stop(lg("lgn"), en) is None, "")
        case("f860-other-language-pass — 다른 언어 설정은 이 검사가 판정하지 못한다 — 통과", stop(lg("lgo", user="Japanese"), en) is None, "")
        lp = [blocked(stop(lg("lglp1", proj="Korean", local="English"), en)), blocked(stop(lg("lglp2", proj="English", local="Korean"), en))]
        case("f860-local-overrides-project — local 이 project 를 이긴다", lp == [False, True], lp)
        pu = [blocked(stop(lg("lgpu1", user="English", proj="Korean"), en)), blocked(stop(lg("lgpu2", user="Korean", proj="English"), en))]
        case("f860-project-overrides-user — project 가 user 를 이긴다", pu == [True, False], pu)
        case("f860-headless-pass — headless 는 막지 않는다", stop(lg("lgh", user="Korean", transcript=t_sdk), en) is None, "")
        case("f860-autonomous-pass — 자율 모드는 막지 않는다", stop(lg("lgau", user="Korean", FZ_AUTONOMY="autonomous"), en) is None, "")
        case("f860-mode-unknown-no-block — 모드 불명은 막지 않는다", not blocked(stop(lg("lgu", user="Korean", transcript=t_none), en)), "")
        case("f860-unseen-prompt-no-block — 시작을 못 본 prompt 는 막지 않는다", not blocked(stop(lg("lgv", user="Korean", prompt=None), en)), "")
        er = [stop(lg("lge1", user="Korean", prompt="이번엔 영어로 답해줘"), en), stop(lg("lge2", user="Korean", prompt="answer in English please"), en)]
        case("f860-english-request-pass — 이번 입력이 영어 답을 명시하면 통과", er == [None, None], er)
        case("f860-rule-off — 규칙 이름 LG 로 끈다", stop(lg("lgx", user="Korean", FZ_GUARD_DISABLE="LG"), en) is None, "")

    @cell
    def f942_meta_dump():
        # F-942 — 시뮬레이터 도구 출력을 받는 파이썬이 사전을 통째로 출력하면 경고 · 키로 고르면 · 도구가 없으면 조용
        tools = ["axe describe-ui --udid U", "xcrun simctl list devices -j", "xcrun devicectl list devices --json-output /dev/stdout",
                 "lldb -b -o 'image list'"]
        outs = ["print(d)", "print(json.dumps(d, indent=1))"]

        def py_c(tool, out):
            return f'{tool} | python3 -c "import json,sys; d=json.load(sys.stdin); {out}"'

        def py_h(tool, out):
            return f"{tool} | python3 - <<'PY'\nimport json,sys\nd=json.load(sys.stdin)\n{out}\nPY"
        s = S("f942")
        s.prompt("시뮬 상태 봐 줘", "p1")
        rows = [form(tool, out) for tool in tools for form in (py_c, py_h) for out in outs]
        rows.append(py_h("axe describe-ui --udid U", "print({k: v for k, v in d.items() if k != 'rows'})"))   # 엔트리의 실제 꼴
        miss = [c for c in rows if "F-942" not in ctx(bash_at(s, c))]
        case("f942-sim-dump-table — 네 도구 × python3 -c · heredoc × print 객체 · json.dumps 객체 + 엔트리 실제 꼴(.items() 값째) 전부 모델 칸에 경고",
             not miss, miss[:3])
        key = [c for c in (py_c(tools[1], "print(d['devices'])"), py_h(tools[0], "print(json.dumps(d['rows'][0]['label']))"))
               if any(k == "meta-dump" for k, _ in pitfall_hits(c, "/srv/demo"))]
        case("f942-key-select-clean — ['키'] 로 골라 출력하면 경고 없음", not key, key)
        get = [c for c in (py_c(tools[1], "print(d.get('state'))"), py_h(tools[3], "print(sorted(d.keys()))"))
               if any(k == "meta-dump" for k, _ in pitfall_hits(c, "/srv/demo"))]
        case("f942-get-clean — .get · 키 이름만 출력하면 경고 없음", not get, get)
        no = [c for c in (py_c("cat x.json", "print(d)"), py_h("cat x.json", "print(json.dumps(d))"))
              if any(k == "meta-dump" for k, _ in pitfall_hits(c, "/srv/demo"))]
        case("f942-no-sim-tool-clean — 시뮬레이터 도구 없이 print(d) 만 있으면 경고 없음", not no, no)

    @cell
    def tpit_runner_tail():
        # F-782 — 엔트리의 실제 꼴(fixture 러너 · self-test 출력을 tail 로 판정) · 음성은 rc 를 따로 잡은 꼴 · 파일로 받은 꼴 · 러너 아닌 명령
        pos = ["bash tests/fixtures/gpt/reflection-rate/run.sh 2>&1 | tail -1", "python3 scripts/x.py --self-test | tail -3",
               "bash run.sh | grep -v x | tail -1", "grep -n pipefail notes.md; bash run.sh | tail -1"]
        neg = ["cat dry-run.sh | tail", "grep x scripts/run.sh | tail -3", "git diff HEAD -- tests/fixtures/x/run.sh | tail -20",
               "bash run.sh 2>&1 | tail -1; echo rc=${pipestatus[1]}", "set -o pipefail; bash run.sh | tail -1",
               "bash run.sh > log 2>&1; tail -1 log", "git log --oneline | tail -3", "python3 scripts/x.py --self-test > log; echo rc=$?"]
        got_pos = [(c, pitfall_hits(c, str(tp_root))) for c in pos]
        got_neg = [(c, pitfall_hits(c, str(tp_root))) for c in neg]
        case("t-pitfall-runner-tail — 러너(run.sh · --self-test) 출력을 tail 로 잘라 판정하면 경고한다 · rc 를 따로 잡거나 파일로 받으면 조용하다(F-782)",
             all(any(k == "runner-tail" for k, _ in h) for _, h in got_pos)
             and all(not any(k == "runner-tail" for k, _ in h) for _, h in got_neg), (got_pos, got_neg))

    @cell
    def f800_compact_reread():
        sk = tmp / "f800" / "plug" / "skills"
        for n in ("fz-plan", "other"):
            (sk / n).mkdir(parents=True)
            (sk / n / "SKILL.md").write_text("# x\n", encoding="utf-8")
        def tr(name, recs):
            p = tmp / "f800" / f"{name}.jsonl"
            p.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in recs) + "\n", encoding="utf-8")
            return str(p)
        inj = lambda n: {"type": "user", "isMeta": True, "message": {"role": "user", "content": [
            {"type": "text", "text": f"Base directory for this skill: {sk / n}\n\n# body"}]}}
        quoted = {"type": "user", "message": {"role": "user", "content": [{"type": "tool_result", "tool_use_id": "t",
                  "content": f"Base directory for this skill: {sk / 'fz-plan'}\n"}]}}
        ev = lambda t, src="compact": run(json.dumps({"session_id": "s1", "transcript_path": t, "hook_event_name": "SessionStart", "source": src}),
                                          env_for("f800"))[0]
        pos = ev(tr("pos", [inj("fz-plan"), {"type": "assistant", "message": {"content": [{"type": "text", "text": "ok"}]}}]))
        negs = [ev(tr("startup", [inj("fz-plan")]), "startup"), ev(tr("other", [inj("other")])), ev(tr("quoted", [quoted])),
                ev(str(tmp / "f800" / "none.jsonl"))]
        case("f800-compact-reread — compact 뒤 마지막 fz 스킬 주입의 SKILL.md 재독 한 줄을 낸다 · startup · fz 밖 스킬 · 도구 결과 인용 · 없는 transcript 는 조용하다",
             f"{sk / 'fz-plan'}/SKILL.md" in pos and '"SessionStart"' in pos and negs == ["", "", "", ""], (pos[:160], negs))
        case("f800-notice-says-use-injected — 본문이 다시 실려 있으면 그것을 쓰고, 없거나 잘렸을 때만 파일을 연다(F-800)",
             "실려 있으면 그것을 쓴다" in pos and "없거나 잘렸으면" in pos, pos[:300])

    @cell
    def compact_active_phase():
        sk = tmp / "f800b" / "plug" / "skills"
        for n in ("fz", "fz-plan", "fz-code"):
            (sk / n).mkdir(parents=True)
            (sk / n / "SKILL.md").write_text("# x\n", encoding="utf-8")
        def ix(name, head, phase_line):
            p = tmp / "f800b" / name / "index.md"
            p.parent.mkdir(parents=True)
            p.write_text(f"# t\n{head}\n\n{phase_line}\n", encoding="utf-8")
            return str(p)
        def tr(name, recs):
            p = tmp / "f800b" / f"{name}.jsonl"
            p.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in recs) + "\n", encoding="utf-8")
            return str(p)
        inj = {"type": "user", "isMeta": True, "message": {"role": "user", "content": [
            {"type": "text", "text": f"Base directory for this skill: {sk / 'fz'}\n\n# body"}]}}
        wr = lambda path, tool="Write": {"type": "assistant", "message": {"content": [{"type": "tool_use", "name": tool,
              "input": {"file_path": path} if tool != "Bash" else {"command": f"cat > {path} <<'EOF'\nx\nEOF"}}]}}
        ev = lambda t: run(json.dumps({"session_id": "s1", "transcript_path": t, "hook_event_name": "SessionStart", "source": "compact"}),
                           env_for("f800b"))[0]
        mine = ix("mine", "세션: s1", "## Active Phase: code")
        old = ix("old", "세션: s1", "## Active Phase: plan")
        os.utime(old, (900_000_000, 900_000_000))   # 먼저 쓴 옛 index
        os.utime(mine, (1_000_000_000, 1_000_000_000))   # 뒤에 만든 셀의 index 가 이보다 늦다
        got = {"heading": ev(tr("h", [inj, wr(mine)])),
               "bullet-bash": ev(tr("b", [inj, wr(ix("bul", "세션: s1", "- **Active Phase**: fz-plan (Phase 2)"), "Bash")])),
               "other-session": ev(tr("o", [inj, wr(ix("oth", "세션: s2", "## Active Phase: code"))])),
               "unknown-owner": ev(tr("u", [inj, wr(ix("unk", "세션: 모름", "## Active Phase: code"))])),
               "unmapped": ev(tr("m", [inj, wr(ix("unm", "세션: s1", "## Active Phase: Phase 2"))])),
               "no-index": ev(tr("n", [inj])),
               "own-then-other-read": ev(tr("r", [inj, wr(mine), {"type": "assistant", "message": {"content": [
                   {"type": "tool_use", "name": "Bash", "input": {"command": "cat " + ix("oth2", "세션: s2", "## Active Phase: plan")}}]}}])),
               "own-newer-no-phase": ev(tr("p", [inj, wr(mine), wr(ix("nophase", "세션: s1", "## 메모"))])),
               # 한 Bash 명령이 자기 index 를 쓰고 다른 세션 index 를 읽는다 — 마지막 경로만 보면 놓친다
               "one-bash-write-then-read": ev(tr("w", [inj, {"type": "assistant", "message": {"content": [{"type": "tool_use", "name": "Bash",
                   "input": {"command": f"cat > {mine} <<'EOF'\nx\nEOF\ncat {ix('oth3', '세션: s2', '## Active Phase: plan')}"}}]}}])),
               # 같은 세션의 옛 index 를 읽기만 한다 — 읽기는 시각을 바꾸지 않아 마지막으로 쓴 index 가 이긴다
               "own-old-read-only": ev(tr("q", [inj, wr(mine), {"type": "assistant", "message": {"content": [
                   {"type": "tool_use", "name": "Bash", "input": {"command": "cat " + old}}]}}]))}
        want = {"own-then-other-read": "fz-code", "own-newer-no-phase": "fz", "one-bash-write-then-read": "fz-code", "own-old-read-only": "fz-code", "heading": "fz-code", "bullet-bash": "fz-plan", "other-session": "fz", "unknown-owner": "fz", "unmapped": "fz", "no-index": "fz"}
        pick = {}
        for k, v in got.items():
            m = re.search(r"`([\w-]+)/SKILL\.md`", v.replace(str(sk) + "/", ""))
            pick[k] = m.group(1) if m else ""
        case("compact-active-phase — 이 세션 index.md(머리 세션 일치)의 Active Phase 스킬을 가리킨다 · 다른 세션 · 모름 · 매핑 실패 · index 없음은 주입 스킬로",
             pick == want, pick)

    @cell
    def f800_phase_tokens():
        sk = tmp / "f800c" / "plug" / "skills"
        for n in ("fz", "fz-plan", "fz-code", "fz-review"):
            (sk / n).mkdir(parents=True)
            (sk / n / "SKILL.md").write_text("# x\n", encoding="utf-8")
        inj = {"type": "user", "isMeta": True, "message": {"role": "user", "content": [
            {"type": "text", "text": f"Base directory for this skill: {sk / 'fz'}\n\n# body"}]}}

        def pick(name, line):
            ix = tmp / "f800c" / name / "index.md"
            ix.parent.mkdir(parents=True)
            ix.write_text(f"# t\n세션: s1\n\n{line}\n", encoding="utf-8")
            tp = tmp / "f800c" / f"{name}.jsonl"
            tp.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in [inj, {"type": "assistant", "message": {"content": [
                {"type": "tool_use", "name": "Write", "input": {"file_path": str(ix)}}]}}]) + "\n", encoding="utf-8")
            v = run(json.dumps({"session_id": "s1", "transcript_path": str(tp), "hook_event_name": "SessionStart", "source": "compact"}),
                    env_for("f800c"))[0]
            m = re.search(r"`([\w-]+)/SKILL\.md`", v.replace(str(sk) + "/", ""))
            return m.group(1) if m else ""
        got = pick("mid", "- **Active Phase**: 처분 끝 → fz-plan light")
        case("f800-phase-token-midline — 줄 머리가 한국어여도 줄 안 fz 토큰의 단계 스킬을 가리킨다", got == "fz-plan", got)
        got = pick("lead", "## Active Phase: code → 다음 fz-review")
        case("f800-phase-token-leading — 줄 머리 값이 줄 안 토큰보다 먼저다", got == "fz-code", got)
        got = pick("two", "- **Active Phase**: fz-findings 처분 끝 → `fz:fz-plan` light · 다음 fz-code")
        case("f800-first-of-two-tokens — 스킬 폴더가 있는 첫 토큰(`fz:fz-plan` 꼴 포함)을 고른다", got == "fz-plan", got)
        got = pick("none", "- **Active Phase**: 처분 끝 → 계획 단계")
        case("f800-no-token-fallback — 토큰이 없으면 주입 스킬(fz)로", got == "fz", got)

    @cell
    def reg_cwd_process():
        d = tmp / "regcwd" / "fz-findings" / "entries"
        d.mkdir(parents=True)
        here = os.getcwd()
        try:
            os.chdir(d)                             # 훅 프로세스 cwd 가 레지스트리 안 · 입력 cwd 는 /srv/demo
            s = fz("regcwd")
            got = [kind(s.pre("Bash", B(c))) for c in ("echo x > a.swift", "tee b.swift")]
        finally:
            os.chdir(here)
        case("registry-exempt-uses-input-cwd — 상대 쓰기 대상은 훅 입력 cwd 로 편다 · 프로세스 cwd 가 레지스트리 entries/ 여도 면제되지 않는다",
             got == ["deny", "deny"], got)

    @cell
    def tpit_drain_1211():
        # F-791 ①(물결) · ② · F-799 · F-821 · F-857 — 엔트리의 실제 꼴 · 음성은 처방대로 고친 꼴
        long_ko = "x = \"" + "가" * 340 + "\""
        (tp_root / "g.sh").write_text('#!/bin/bash\n# 주석 $v한글 은 본다 아님\necho "$v한글"\n', encoding="utf-8")
        (tp_root / "rc.sh").write_text('#!/bin/bash\nmake\necho "$(date) rc=$?"\n', encoding="utf-8")
        (tp_root / "gen.py").write_text("x = \"" + "가" * 340 + "\"\n", encoding="utf-8")
        (tp_root / "genc.py").write_text("# -*- coding: utf-8 -*-\nx = \"" + "가" * 340 + "\"\n", encoding="utf-8")
        (tp_root / "ok.sh").write_text('#!/bin/bash\necho "${v}한글" \'$v한글\'\n', encoding="utf-8")
        table = {
            "glob": (["command ls -d ~/.fz-none-zz9/b0173d*"], ["ls ~/*", "ls ~nobody/x*"]),
            "py-long-utf8": ([f"python3 - <<'PY'\n{long_ko}\nPY", "python3 gen.py --x"], ["python3 genc.py", "python3 -m json.tool a.py", f"python3 - <<'PY'\n# -*- coding: utf-8 -*-\n{long_ko}\nPY",
                                                                    "python3 - <<'PY'\nx = \"가나다\"\nPY"]),
            "silent-count": (["grep -rn foo /nonexist 2>/dev/null | wc -l", "grep -c foo a.txt 2>/dev/null"],
                             ["grep -rn foo /x 2>/dev/null | wc -l; echo rc=$?", "grep -rn foo /x | wc -l", "grep --color foo a 2>/dev/null"]),
            "uniq-locale": (["sort a.txt | uniq -c", "cut -f1 a | sort -u", "awk -F'\\t' '$3!=\"실패\"' a.tsv", "awk '\"실패\" == $3' a"],
                            ["LC_ALL=C sort -u a", "sort -n a", "LC_ALL=C uniq -c a", "LC_ALL=C awk '$3==\"실패\"' a", "awk '$3 ~ /^실패$/' a", "awk '$3==\"ok\"' a"]),
            "subst-rc": (['make; echo "$(date) rc=$?"', "make; echo \"`date` $?\"", "make; echo $(date)$?", 'x=$(make; echo "$(date) $?")', "make; echo $(date) $?", 'make; echo "$(basename "$d") rc=$?"', "bash rc.sh",
                          "bash -c 'make; echo \"$(date) $?\"'", "zsh -lc 'make; echo \"$(date) $?\"'", "bash -euo pipefail -c 'make; echo \"$(date) $?\"'",
                          "bash -c -e 'make; echo \"$(date) $?\"'", "bash -ce -- 'make; echo \"$(date) $?\"'",
                          "bash -oc pipefail 'make; echo \"$(date) $?\"'", "bash -oOc pipefail extglob 'make; echo \"$(date) $?\"'", "zsh -opipefail -c 'make; echo \"$(date) $?\"'"],
                         ['make; rc=$?; echo "$(date) rc=$rc"', "echo '$(date) $?'", 'make; echo "$? $(date)"', 'make; echo "$(date) \\$?"',
                          "x=$(make) rc=$?", "make; x=$(date) echo $?", "make; echo $? $(date)", 'x=$(make); echo "$?"', 'echo "$(make; echo $?)"', "bash ok.sh", "bash -c 'make; rc=$?; echo \"$(date) $rc\"'", "grep -c 'a $(b) $?' f", "sh ./plain.sh -c 'make; echo \"$(date) $?\"'", "sh -- plain.sh -c 'make; echo \"$(date) $?\"'", "zsh -oc pipefail 'make; echo \"$(date) $?\"'"]),
            "cache-root": (["export FZ_PLUGIN_ROOT=$(ls -d ~/.claude/plugins/cache/fz-orchestrator/fz/*/ | sort -V | tail -1)",
                            "PLUGIN_ROOT=$(echo /u/.claude/plugins/cache/o/fz/0.*)"],
                           ["export FZ_PLUGIN_ROOT=/Users/u/dev/fz-plugin", "ls ~/.claude/plugins/cache/", "FZ_PLUGIN_ROOT=$(/r/scripts/resolve-plugin-root.sh)",
                            "PLUGIN_ROOT=~/.claude/plugins/cache/x/fz/0.57.0",
                            'FZ_PLUGIN_ROOT="$(/u/.claude/plugins/cache/fz-orchestrator/fz/0.62.1/scripts/resolve-plugin-root.sh)"']),
            "var-nonascii": (['echo "$v한글"', "bash g.sh"], ['echo "${v}한글"', "echo '$v한글'", "bash ok.sh", 'echo "$v 한글"']),
        }
        bad = []
        for k, (pos, neg) in table.items():
            bad += [("놓침", k, c) for c in pos if not any(kk.split("-none")[0] == k for kk, _ in pitfall_hits(c, str(tp_root)))]
            bad += [("오탐", k, c) for c in neg if any(kk.split("-none")[0] == k for kk, _ in pitfall_hits(c, str(tp_root)))]
        s = S("tp1392")
        s.prompt("hello", "p1")
        r = s.pre("Bash", B('make; echo "$(date) rc=$?"'))   # 훅을 거쳐도 알리기만 한다
        bad += [("훅", "subst-rc", r)] if kind(r) == "deny" or "종료 코드" not in str((r or {}).get("hookSpecificOutput", {}).get("additionalContext")) else []
        bad += [("이름", w) for w in [dict(pitfall_hits("awk '\"실패\" == $3' a", str(tp_root))).get("uniq-locale")] if w != "awk"]   # 경고에 프로그램 전체를 싣지 않는다
        case("t-pitfall-drain-1211 — 물결 무매칭 글롭 · coding 없는 긴 한글 python 줄 · stderr 버린 개수 · 로캘 uniq · 변수 뒤 한글(명령 · 스크립트) · 치환 뒤 $? 를 "
             "경고하고 처방대로 고친 꼴은 조용하다(F-791 · F-799 · F-821 · F-857 · F-1392)", not bad, bad)

    @cell
    def tpit_shared_rm():
        # F-640 — 엔트리의 실제 꼴(`/tmp/fz-gpt-iso.*`) · 음성은 정확한 경로 · 변수 하나 · 공용 밖 글롭 · rm 아닌 명령 · 따옴표 친 글롭
        pos = ["rm -rf /tmp/fz-gpt-iso.*", "rm -rf $TMPDIR/fz-gpt-iso.*", "rm -f /private/tmp/claude-*/scratch*"]
        neg = ["rm -rf /tmp/fz-gpt-iso.Ab12Cd", 'rm -rf "$D"', "rm -rf ./build/*", "ls /tmp/fz-gpt-iso.*", "rm -rf '/tmp/fz-gpt-iso.*'"]
        got_pos = [(c, pitfall_hits(c, str(tp_root))) for c in pos]
        got_neg = [(c, pitfall_hits(c, str(tp_root))) for c in neg]
        case("t-pitfall-shared-tmp-rm — 공용 임시 폴더 아래 따옴표 밖 글롭 rm 은 경고한다 · 정확한 경로 · 변수 · 공용 밖 · 따옴표 글롭은 조용하다(F-640)",
             all(any(k == "shared-rm" for k, _ in h) for _, h in got_pos)
             and all(not any(k == "shared-rm" for k, _ in h) for _, h in got_neg), (got_pos, got_neg))

    @cell
    def tpit_tracked_census():
        # F-611 — 엔트리의 꼴(추적 파일만 보는 집계 → 미추적 새 파일 40개가 빠짐) · 음성은 --untracked · --no-index · 집계 아닌 grep · 값 자리 · 따옴표 안
        pos = ["git grep -c foo", "git -C /x grep -l foo -- '*.md' | wc -l", "git grep -ic foo", "git grep --count foo", "git grep --name-only foo",
               "n=$(git grep -l foo | wc -l)", "git grep -lC3 foo", "git grep -cA2 foo", "git grep -O -c foo", "git grep -l -e foo docs"]
        neg = ["git grep --untracked -c foo", "git grep -c --untracked foo", "git grep --no-index -l foo", "git grep -n foo",
               "git grep -e -cool x", "echo 'git grep -c foo'", "grep -c foo a.txt", "git grep -c foo --untracked -- x",
               "git grep -c foo HEAD", "git grep -l foo v1.0 -- docs", "git grep --cached -c foo", "git grep -nec foo",
               "git grep -ie -clean x", "git grep -l foo main -- docs", "git grep -c foo HEAD~3"]
        got_pos = [(c, pitfall_hits(c, str(tp_root))) for c in pos]
        got_neg = [(c, pitfall_hits(c, str(tp_root))) for c in neg]
        case("t-pitfall-tracked-census — 개수 · 파일 목록을 내는 git grep 에 --untracked · --no-index 가 없으면 경고한다 · 집계 아닌 grep · 값 자리 · 따옴표 안은 조용하다(F-611)",
             all(any(k == "tracked-census" for k, _ in h) for _, h in got_pos)
             and all(not any(k == "tracked-census" for k, _ in h) for _, h in got_neg), (got_pos, got_neg))

    @cell
    def tpit_cells():
        import threading
        cmd = "grep -rn 'def run' scripts | head -5"
        a = S("tpc")
        a.prompt("hello", "p1")
        outs = []
        ths = [threading.Thread(target=lambda: outs.append(a.pre("Bash", B(cmd)))) for _ in range(4)]
        [t.start() for t in ths]
        [t.join() for t in ths]
        same = sum(bool(pit(o)) for o in outs) + bool(pit(a.pre("Bash", B(cmd))))
        a.prompt("next", "p2")
        nxt = sum(bool(pit(a.pre("Bash", B(cmd)))) for _ in range(2))
        off = S("tpo", FZ_GUARD_DISABLE="all")
        off.prompt("hello", "p1")
        quiet = off.pre("Bash", B(cmd)) is None
        pp = S("tpa", FZ_GUARD_PROTECTED=prot)
        pp.prompt("hello", "p1")
        asked = pp.pre("Bash", B(f"grep -rn x {prot} | head -3"))
        w = fz("tpw")                              # P4 창 안 쓰기 — deny 는 그대로 · 경고는 덧붙는다
        denied = w.pre("Bash", B("cd /srv/demo && mkdir -p out"))
        lk = S("tpl", FZ_GUARD_PROTECTED=prot, FZ_GUARD_LOCK_TIMEOUT="0.05")
        lk.prompt("hello", "p1")
        fd = os.open(str(pathlib.Path(lk.env["FZ_RUN_STATE"]) / "fz-guard" / "s1.lock"), os.O_RDWR | os.O_CREAT, 0o600)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX)         # 잠금을 쥔 채 — 상태 경로가 실패해도 보호 경로 ask 는 남는다
            held = lk.pre("Bash", B(f"grep -rn x {prot} | head -3"))
            held_err = lk.err
        finally:
            os.close(fd)
        got = (same, nxt, quiet, kind(asked), bool(pit(asked)), kind(denied), bool(pit(denied)), kind(held), "잠금" in held_err)
        case("t-pitfall-once-per-prompt-composes — 같은 prompt 병렬 4 + 재호출 → 경고 1 · 다음 prompt → 다시 1 · disable=all → 0 · "
             "보호 경로 ask · P4 deny 는 그대로 + 경고 · 상태 잠금 실패에도 ask 유지",
             got == (1, 1, True, "ask", True, "deny", True, "ask", True), got)

    @cell
    def r3_read_marks():
        s = fz("r3rd")
        answered(s, "full (Recommended)")             # P4 를 닫아 GP 만 남긴다
        s.post("Read", SKILL_READ, {"type": "text"})
        out = s.stop(msg="리뷰 끝")
        case("r3-f094-skill-read-marks-review — /fz 창 안에서 fz-review SKILL.md 를 읽으면 리뷰 턴이다(GPT 리뷰 없이 끝내면 Stop 차단)",
             blocked(out) and "fz-guard GP" in out.get("reason", ""), out)

    @cell
    def f1411_review_span():
        rm, sc = 'python3 "${FZ_PLUGIN_ROOT}/scripts/run_metrics.py"', 'python3 "${FZ_PLUGIN_ROOT}/scripts/stage_close.py"'
        a, other = "/srv/demo/TICKET-0123", "/srv/demo/TICKET-0456"
        start = lambda d, *x: " ".join([rm, "start --skill fz-review --work-dir", d, *x])
        gpt = lambda sub="review", d=a: f'FZ_WORK_DIR={d} "${{FZ_PLUGIN_ROOT}}/scripts/gpt-call.sh" {sub} --cd /srv/demo --out o.json'
        close, ended = f"{sc} review --work-dir {a} --root /srv/demo", f"{rm} end --skill fz-review --work-dir {a} --status completed"
        n = iter(range(99))

        def turns(*rows):                         # 턴마다 (입력 · 없으면 평범한 말 + Skill fz-review, 명령들) → 턴마다 GP 가 막았나
            s, out = S(f"f1411{next(n)}"), []
            for i, (say, *cmds) in enumerate(rows):
                s.prompt(say or "이어서 해줘", f"p{i}")
                if not say:
                    s.pre("Skill", {"skill": "fz:fz-review"})
                for c in cmds:
                    c(s) if callable(c) else s.pre("Bash", B(c))
                o = s.stop(msg="리뷰 끝")
                out.append(blocked(o) and "fz-guard GP" in o.get("reason", ""))
            return out
        got = [turns((None, gpt("validate"))), turns((None, gpt("verify")))]
        case("f1411-validate-counts — 재확인(validate)도 GPT 리뷰 호출이다 · verify 는 아니다(F-1411)", got == [[False], [True]], got)
        got = turns((None, start(a), gpt()), (None, "git status"))
        case("f1411-next-turn-passes — 같은 리뷰의 다음 턴은 앞 턴의 GPT 호출로 지나간다(F-1411)", got == [False, False], got)
        got = [turns((None, gpt()), (say, "git status")) for say in ("/fz-review", "<command-name>/fz:fz-review</command-name>\n<command-args>x</command-args>")]
        s = S("f1411z")
        s.prompt("리뷰해줘", "p1")
        s.pre("Bash", B(gpt()))
        s.prompt("/fz 다시 봐줘", "p2")
        answered(s, "full (Recommended)")
        s.pre("Skill", {"skill": "fz:fz-review"})
        o = s.stop(msg="리뷰 끝")
        case("f1411-new-review-blocks — 사용자가 /fz-review · /fz 를 치면 앞 리뷰의 호출을 세지 않는다(F-1411)",
             got == [[False, True]] * 2 and blocked(o) and "fz-guard GP" in o.get("reason", ""), (got, o))
        got = turns((None, start(a)), (None, start(a), "git status"))
        case("f1411-never-called-blocks — 한 번도 부르지 않은 리뷰는 턴마다 막는다(F-1411)", got == [True, True], got)
        got = [turns((None, start(a), gpt(), c, start(a))) + turns((None, start(a), gpt(), c), (None, start(a))) for c in (close, ended)]
        case("f1411-second-review-blocks — 마감을 부른 뒤 다시 시작한 리뷰는 제 GPT 호출이 있어야 한다 · 같은 턴 · 다음 턴(F-1411)",
             got == [[True, False, True]] * 2, got)
        got = [turns((None, gpt()), (None, start(d))) for d in (other, f'"$W" && W={other}', f'"$W"')] + [turns((None, gpt()), (None, f'W={other}; ' + start('"$W"')))]
        got += [turns((None, gpt()), (None, x)) for x in (f'(W={other}; {start(chr(34) + "$W" + chr(34))})', f"(W={other}); " + start('"$W"'), f"f() {{ W={other}; }}; " + start('"$W"'), f"x=$(W={other}; ls); " + start('"$W"'), f"W={other}; unset W; " + start('"$W"'), f"W={other}; printf -v W %s /x; " + start('"$W"'), start(f"{a} --work-dir {other}"))]
        got += [turns((None, start(a), gpt().partition(" ")[2]), (None, start(d))) for d in (other, a)]   # 호출에 폴더가 없으면 시작이 알려 준 폴더다
        got += [turns((None, start(a), g + f"; FZ_WORK_DIR={other} ls"), (None, start(other))) for g in (gpt(), "env " + gpt(), gpt().partition(" ")[2])]   # 뒤 명령의 폴더는 호출의 것이 아니다
        got += [turns((None, start(a), c), (None, start(other))) for c in (f"{gpt()} FZ_WORK_DIR={other}", f"FZ_WORK_DIR={other} ls; " + gpt().partition(" ")[2],
                                                                             f"FZ_WORK_DIR={other} env -u FZ_WORK_DIR " + gpt().partition(" ")[2], f"(W={other}); " + gpt(d="$W"))]   # 호출 뒤의 인자 · 앞 명령의 폴더 · env 가 지운 것 · 그 자리에 없는 변수도 아니다
        case("f1411-other-folder-blocks — GPT 를 부른 폴더와 다른 폴더의 시작은 새 리뷰다 · 폴더를 모르면 같은 리뷰로 본다(F-1411)",
             got == [[False, True], [False, False], [False, False], [False, True], [False, True], [False, False], [False, False], [False, False], [False, False], [False, False], [False, True], [False, True], [False, False]] + [[False, True]] * 7, got)
        with mock.patch.dict(globals(), bash_write=lambda *_: (False, "")):   # 쓰기로 보이지 않는 시작 · 마감도 리뷰 사건으로 센다
            got = turns((None, start(a), gpt()), (None, start(other)))
        case("f1411-start-read-as-event — 시작 명령은 쓰기 판정과 상관없이 리뷰 사건으로 읽는다(F-1411)", got == [False, True], got)
        got = [turns((None, start(a), gpt()), (None, start(a + "/"))), turns((None, gpt(), close), (None, start(a, "--reuse-open"))), turns((None, gpt(), close), (None, "git status"))]
        case("f1411-restart-passes — 리뷰 도중 같은 폴더의 재시작 · 이어 쓰기 · 마감 뒤 보고 턴은 지나간다(F-1411)", got == [[False, False]] * 3, got)

        def ran(d, sid="s1", skill="fz-review", text=""):   # 시작 명령이 돌아 표지가 쓰였다 — 부를수록 나중에 쓴 파일이다
            def write(s):
                k = next(n)
                f = pathlib.Path(s.env["FZ_RUN_STATE"]) / f"p{k}" / "open" / "0123456789ab.1.json"
                f.parent.mkdir(parents=True)
                f.write_text(text or json.dumps({"session_id": sid, "skill": skill, "work_dir": d}), encoding="utf-8")
                os.utime(f, (k, k))
            return write
        var, first = start('"$W"'), (None, start(a), ran(a), gpt())
        bare = gpt().partition(" ")[2]
        s = S("f1396z")
        s.prompt("리뷰해줘", "p1")
        for c in (start(a), gpt(), var):
            s.pre("Bash", B(c))
        ran(a)(s)
        s.prompt("/fz-review", "p2")               # 앞 턴이 Stop 없이 끊겼다 — 남겨 둔 것이 새 리뷰로 넘어오지 않는다
        o = s.stop(msg="리뷰 끝")
        got = [turns(first, (None, var, ran(other))), turns(first, (None, var, ran(other), bare), (None, "git status")),
               turns(first, (None, var, ran(other), close))]
        case("f1396-folder-in-variable — 폴더를 변수로 댄 시작은 표지의 폴더로 안다: 다른 폴더면 새 리뷰다 · 뒤의 호출은 그 리뷰의 것이다 · 사용자가 새로 열면 지운다",
             got == [[False, True], [False, False, False], [False, True]] and blocked(o), (got, o))
        got = [turns(first, (None, f"{var}; {c}", ran(other)), (None, "git status")) for c in (gpt(d='"$W"'), bare, "ls")]
        got += [turns(first, (None, f"{bare}; {var}", ran(other)))]
        case("f1396-start-and-call-together — 한 명령에 시작과 GPT 호출이 있으면 시작 뒤의 호출만 새 리뷰의 것이다", got == [[False, False, False]] * 2 + [[False, True, True], [False, True]], got)
        got = [turns(first, (None, var, ran(a))), turns(first, (None, close, var, ran(a))),
               turns(first, (None, f"{var}; {close}", ran(a)))]
        case("f1396-same-folder-restart — 같은 폴더를 변수로 대어 다시 시작하면 앞 호출이 남는다 · 마감 뒤면 새 리뷰다 · 그 명령 안의 마감은 뒤의 일이다",
             got == [[False, False], [False, True], [False, False]], got)
        real, link = tmp / "f1396" / "w", str(tmp / "f1396" / "link")
        real.mkdir(parents=True)
        os.symlink(real, link)
        got = [turns((None, start(link), gpt(d=link)), (None, x)) for x in (var, start(str(real)))]
        got += [turns((None, start(link), gpt(d=link)), (None, var, ran(str(real.resolve()))))]
        case("f1396-linked-folder-is-same — 링크로 댄 폴더와 그 실제 경로는 같은 리뷰다", got == [[False, False]] * 3, got)
        got = [turns(first, (None, var, x)) for x in (ran(other, sid="s2"), ran(other, skill="fz-code"))]
        case("f1396-other-session-ignored — 다른 세션 · 다른 스킬의 표지는 보지 않는다", got == [[False, False]] * 2, got)
        got = [turns((None, start(a), gpt()), (None, var, *x)) for x in ([ran("", text="{")], [ran(other), ran(None)], [])]
        got += [turns(first, (None, var, ran(other), ran("", text=x))) for x in ("{", "[]")]
        case("f1396-broken-marker-passes — 표지가 깨졌거나 없거나 폴더 칸이 비었으면 이어 온 판정을 쓴다 · 깨진 표지가 다른 표지를 가리지 않는다",
             got == [[False, False]] * 3 + [[False, True]] * 2, got)
        arg = lambda d, env="": f'{env}"${{FZ_PLUGIN_ROOT}}/scripts/gpt-call.sh" review --artifact code --work-dir {d} --out o.json'
        got = [turns((None, c), (None, start(d))) for c, d in ((arg(a), other), (arg(a), a), (arg(a, f"FZ_WORK_DIR={other} "), other), (arg('"$W"'), other))]
        case("f1396-call-folder-from-argument — 호출의 --work-dir 로도 폴더를 안다 · 인자가 환경 변수를 이긴다 · 변수면 모른다",
             got == [[False, True], [False, False], [False, True], [False, False]], got)

    @cell
    def r3_read_subagent():
        s = fz("r3sa")
        answered(s, "full (Recommended)")             # P4 를 닫아 GP 만 남긴다
        s.send("PostToolUse", tool_name="Read", tool_input=SKILL_READ, tool_response={"type": "text"}, tool_use_id="t",
               agent_id="a1b2c3", agent_type="general-purpose")
        out = s.stop(msg="분석 끝")
        case("f769-subagent-skill-read-not-review — 하위 에이전트(agent_id)가 fz-review SKILL.md 를 읽어도 Lead 의 리뷰 턴이 아니다"
             "(같은 Read 를 Lead 가 하면 막는 셀은 r3-f094-skill-read-marks-review)", not blocked(out), out)

    @cell
    def r3_read_outside():
        s = S("r3ro")
        s.prompt("이 스킬 문서 읽어줘", "p1")
        s.post("Read", SKILL_READ, {"type": "text"})
        out = s.stop(msg="끝")
        case("r3-f094-skill-read-outside-window-ignored — /fz 창 밖 Read 는 리뷰 턴이 아니다", not blocked(out), out)

    @cell
    def r3_read_fast():
        s = S("r3fp")
        sdir = pathlib.Path(s.env["FZ_RUN_STATE"]) / "fz-guard"
        o = s.post("Read", {"file_path": "/srv/demo/a.swift"}, {"type": "text"})
        o2 = s.post("Read", {"file_path": "/srv/demo/skills/fz-review/README.md"}, {"type": "text"})
        case("r3-guard-read-fastpath-no-state-io — 다른 경로 Read 는 상태 폴더 · 파일 · 잠금을 만들지 않는다",
             o is None and o2 is None and not sdir.exists(), (o, o2, sdir.exists()))

    @cell
    def r3_unknown():
        s = fz("r3un")
        unread = kind(s.pre("Bash", B(f"printf x \\>> {reg}")))
        plain = s.pre("Bash", B(f"printf x >> {reg}"))
        calls = [gpt_review_invoked(c) for c in ("bash gpt-call.sh review 'unclosed", 'echo "gpt-call.sh review',
                                                 "bash gpt-call.sh review \\>> o")]
        case("r3-unknown-final-guard — 못 읽은 명령은 P4 창 안 쓰기다(레지스트리 면제도 없다) · GPT 호출 증거가 아니다",
             unread == "deny" and plain is None and calls == [False] * 3, f"{unread} · {plain} · {calls}")

    @cell
    def r3_s1_devnull_nested():
        got = [bash_write(c) for c in ("f=$(ls x 2>/dev/null | head -1)", "x=$(cd /tmp && ls 2>/dev/null)", "x=$(echo y > out)")]
        s = fz("r3dn")
        read = s.pre("Bash", B("f=$(ls x 2>/dev/null | head -1)"))
        case("r3-s1-devnull-nested-read — 치환 안 /dev/null 리다이렉트는 읽기다(승인 전 창에서 막지 않는다) · 치환 안 실제 쓰기는 대상 미상",
             got == [(False, []), (False, []), (True, [])] and read is None, f"{got} · {read}")

    @cell
    def r3_s1_tilde_target():
        got = [bash_write(c) for c in ("echo x > ~/a.md", 'echo x > "~/a.md"', "cp a ~/b.md")]
        case("r3-s1-tilde-target-resolved — 따옴표 없는 앞머리 ~/ 대상은 HOME 으로 푼다(레지스트리 · index 면제를 받는다) · 따옴표 든 ~ 는 미상",
             got == [(True, [os.path.expanduser("~/a.md")]), (True, []), (True, [os.path.expanduser("~/b.md")])], got)

    @cell
    def r3_s1_inline_code():
        writes = ("bash -c 'echo x > f'", "sh -c 'cp a b'", 'bash -c "$cmd"', "xargs sh -c 'mv \"$1\" x' _", "bash -c",
                  "bash -o pipefail -c 'echo x > f'", "python3 -c \"open('f','w').write('x')\"",
                  "node -e \"require('fs').writeFileSync('a','b')\"", "perl -pi -e 's/a/b/' f",
                  "python3 -c \"import os; os.remove('f')\"", "node -e \"require('fs').renameSync('a','b')\"",
                  "node -e \"require('fs').mkdirSync('d')\"",
                  # 옛 판정이 읽기로 보던 꼴 — 코드를 읽지 않는다(쓰기 신호 표가 라운드마다 샜다 · r5 005 · 007 · 008)
                  "bash -lc 'ls -la'", "zsh -c 'cat a > /dev/null'", "dash -c 'touch f'", "python3 -c 'print(1>0)'",
                  "python3 -c \"import sys; sys.stdout.write('x')\"", "python3 -m json.tool f", "python3 s.py -c x",
                  "node --require fs -e 'x'", "python3 -c \"$CODE\"", "python3 -c \"import os; os.spawnv(0, 'x', [])\"",
                  'bash "${FZ_PLUGIN_ROOT}/scripts/gpt-choice.sh" set gpt-x high', 'python3 "$R/scripts/run_metrics.py" start',
                  'bash "$R/other/gpt-choice.sh" get', 'bash "${FZ_PLUGIN_ROOT}/scripts/gpt-choice.sh" "$SUB"',
                  'python3 "${FZ_PLUGIN_ROOT}/scripts/mode_gate.py" depth --options= --work-dir d', 'python3 "${FZ_PLUGIN_ROOT}/scripts/tool_roles.py" --root x',
                  'python3 "${FZ_PLUGIN_ROOT}/scripts/tool_roles.py" --notice x --self-test', 'python3 "${FZ_PLUGIN_ROOT}/scripts/tool_roles.py" --notice x "$Y"')
        reads = ('bash "${FZ_PLUGIN_ROOT}/scripts/gpt-choice.sh" get', 'bash "${FZ_PLUGIN_ROOT}/scripts/gpt-choice.sh" decide plan',
                 'python3 "${FZ_PLUGIN_ROOT}/scripts/autonomy_decide.py" --action mode_select --in-scope --reversible',
                 'python3 "${FZ_PLUGIN_ROOT}/scripts/tool_roles.py" --notice \'[선택 도구] Serena 목록✗ · seq 목록✓\' gh',
                 'python3 "${FZ_PLUGIN_ROOT}/scripts/mode_gate.py" eyes --diff f', 'python3 "${FZ_PLUGIN_ROOT}/scripts/mode_gate.py" lead-effort')
        bad = [c for c in writes if bash_write(c) != (True, [])] + [c for c in reads if bash_write(c)[0]]
        case("r3-s1-inline-code-writes — 인터프리터(셸 · python · node · perl · ruby · dash)는 코드와 무관하게 대상 미상 쓰기다(쓰기 신호 표를 두지 "
             "않는다) · 승인 전 창 플러그인 스크립트(PLUGIN_READ 의 scripts/이름 · 하위 명령)만 읽기", not bad, bad)

    @cell
    def r3_s1_funcdef():
        calls = [gpt_review_invoked(c) for c in ("f () { :; gpt-call.sh review; }", "f() { :; gpt-call.sh review; }",
                                                 "f()\n{\n gpt-call.sh review\n}", "f() ( gpt-call.sh review )")]
        got = [bash_write(c) for c in ("g(){ git -C x grep -n y; }; g a", "f(){ echo x > t; }", "f() ( cp a b )")]
        case("r3-s1-funcdef-deferred-guard — 함수 본문의 GPT 호출은 호출 증거가 아니다(4차 006 공백 꼴 포함) · 정의만 하는 명령은 읽기 · "
             "본문 쓰기는 대상 미상", calls == [False] * 4 and got == [(False, []), (True, []), (True, [])], f"{calls} · {got}")

    @cell
    def f851():
        # F-851 — 전달 함수(`g() { git -C x "$@"; }`) 본문은 부른 자리마다 "$@" 를 그 인자로 바꿔 판정한다 · claude --version 은 읽기
        readme = ('B=upstream/feature/x\ng() { git -C /srv/repo "$@"; }                       # 베이스 확인용\n'
                  'changed() { local I=${FZ_IMPL_ROOT:?}; { git -C "$I" diff --name-only "$B"...HEAD -- "$@" || echo "ERR diff"; '
                  'git -C "$I" status --porcelain --untracked-files=all -- "$@" | cut -c4-; } | sort -u; }\n'
                  'g cat-file -e "${B}:pkg/Package.swift"; echo rc=$?\ng cat-file -e "${B}:no-such"; echo rc=$?')
        reads = [readme, 'f() { git -C x "$@"; }; f cat-file -e A:b', 'g() { git -C x "$@"; }; g log --oneline A..B',
                 'g() { git -C x "$@"; }; g rev-parse HEAD', 'g() { git -C x "$@"; }; g cat-file -e A:b >/dev/null 2>&1; echo rc=$?',
                 'g() {\n  git -C x "$@"\n}\ng log -1', 'g() { git -C x "$@"; }; echo "$(g rev-parse HEAD)"',
                 'g() { git -C x "$@"; }; h() { g log; }; h', 'g() { git -C x "$@" 2>/dev/null; echo ok; }; g cat-file -e A:b',
                 "claude --version"]
        writes = ['g() { git -C x "$@"; }; g commit -m x', 'g() { git -C x "$@"; }; g fetch upstream', 'g() { git -C x "$@"; }; g "$SUB"',
                  'g() { git -C x "$@"; }; g log; g push', 'g() { git -C x $@; }; g log', 'g() { git -C x "$*"; }; g log',
                  'g() { git -C x "$@"x; }; g log', 'g() { :; git -C x "$@"; }; g log', 'g() { git -C x "$@" > o; }; g log',
                  'g() { git "$@"; }; g() { rm -rf "$@"; }; g log', 'g() { git -C x "$@"; }; f() { g() { git -C y "$@"; }; }; f; g log',
                  'g log; g() { git -C x "$@"; }', 'g() { git -C x "$@"; }; command g log',
                  'g() { git -C x "$@"; }; h() { g "$@"; }; h log', 'h() { cat push; }; cat() { git -C x "$@"; }; cat log; h',
                  'while true; do cat push; cat() { git -C x "$@"; }; cat log; done', "g() { git -C x '$@'; }; g log",
                  'g() { xargs git -C x "$@"; }; g', 'g() { git -C "${argv::=push}" "$@"; }; g log',
                  'g() { git -C x log "$@"; git -C x "$@"; }; g a',
                  'g() { git -C x "$@"; }', 'g() { env "$@"; }; g touch x', 'g() { git -C "$(pwd)" "$@"; }; g log',
                  'f() { uniq "$@"; }; f a b', 'f() { sort "$@"; }; f -o out in', 'f() { find "$@"; }; f . -delete',
                  "claude", "claude -p x", "claude --version x", 'claude "$V"']
        bad = [(c, bash_write(c)) for c in reads if bash_write(c) != (False, [])] + [(c, bash_write(c)) for c in writes if bash_write(c) != (True, [])]
        ledger = write_sites('g() { git -C x "$@"; }; g log')   # 원장 소유(gate_stop_hook)는 forward 없이 — 본문은 지금처럼 대상 미상이다
        case("f851-forwarder-body-judged-per-call — 셸 함수 정의 뒤 읽기 호출(git cat-file · log · rev-parse)과 claude --version 은 읽기 · "
             "쓰기 호출 · 꼴 밖 본문(맨 $@ · '$@' · \"$*\" · 첫 명령이 아님 · 같은 명령의 펼침 · 래퍼 뒤) · 둘째 본문 명령 · 다시 정의 · 루프 안 정의 · "
             "앞선 본문의 숨은 호출 · 래퍼 호출 · 호출 없음은 "
             "대상 미상 쓰기 · 전달 함수의 uniq · sort · find 는 호출 인자로 판정 · 원장 소유 판정은 그대로",
             not bad and ledger is not None and any(w is None and c.deferred for w, c in ledger), (bad, ledger))

    @cell
    def apple_read_forms():
        # F-583 — 엔트리 §2 표의 읽기 행은 읽기 · 같은 도구의 쓰기 꼴은 대상 미상 쓰기 그대로 · 인터프리터 읽기는 여전히 막는다
        reads = ["xcrun simctl list devices", "xcrun simctl getenv booted HOME", "xcrun simctl get_app_container booted com.x.app data",
                 "xcrun simctl listapps booted", "plutil -p Info.plist", "vtool -show-build App", "xcrun devicectl list devices",
                 "xcode-select -p", "xcodebuild -version"]
        writes = ["xcrun simctl create a b c", "xcrun simctl boot X", "xcrun simctl install booted A.app",
                  "xcrun simctl io booted screenshot a.png", "plutil -convert xml1 a.plist", "plutil -p a -o b",
                  "vtool -set-build-version 1 a -output b", "xcodebuild -scheme A build", "xcrun $T list", "python3 -c 'print(1)'",
                  "plutil -lint a.plist", "xcodebuild -showsdks",
                  "xcrun devicectl list devices --json-output p.json", "xcrun devicectl list devices -j p.json",
                  "xcrun devicectl list devices --log-output=l.txt", "xcrun devicectl list devices -l l.txt"]   # 무쓰기 대조를 남기지 않은 꼴은 표 밖이다
        got_r = [(c, bash_write(c)) for c in reads]
        got_w = [(c, bash_write(c)) for c in writes]
        case("apple-read-forms — 승인 전 창의 읽기 전용 iOS 도구는 읽기 · 같은 도구의 쓰기 꼴과 인터프리터는 대상 미상 쓰기(F-583)",
             all(g == (False, []) for _, g in got_r) and all(g == (True, []) for _, g in got_w),
             ([x for x in got_r if x[1] != (False, [])], [x for x in got_w if x[1] != (True, [])]))

    @cell
    def r3_s1_outside_read():
        names = sorted({k + "x" for k in READ} | {"X" + k for k in READ} | {
            "make", "curl", "xcrun", "swift", "claude", "ln", "chmod", "tar", "rsync", "open", "defaults", "osascript", "dd", "install",
            "patch", "split", "truncate", "eval", "source", ".", "trap", "builtin", "node", "ruby", "perl", "dash", "ksh", "fish", "python3"})
        names = [n for n in names if n not in READ]
        spots = ("{} a", "if true; then {} a; fi", 'for f in b; do {} "$f"; done', "! {} a", "{{ {} a; }}", "time -p {} a", "X=1 {} a",
                 "env -u Y {} a", "nohup {} a", "echo $({} a)", "true && {} a", "while false; do {} a; done", "xargs {} a")
        bad = [s.format(n) for n in names for s in spots if bash_write(s.format(n)) != (True, [])]
        reads = [bash_write(s.format(n)) for n in ("cat", "grep") for s in spots]
        case("r3-s1-outside-read-table-writes — 읽기 표 밖 이름은 어느 명령 자리(맨 앞 · 예약어 · 루프 · { } · ! · time · 대입 · 래퍼 · 치환 · "
             "xargs 뒤)에서든 대상 미상 쓰기다(r5 004) · 표 안 이름은 같은 자리에서 읽기",
             len(names) > 100 and not bad and reads == [(False, [])] * len(reads), (len(names), bad[:5], len(bad), reads))

    @cell
    def r3_s1_mandated():
        sk = PLUGIN_ROOT.parent.parent / "skills" / "fz" / "SKILL.md"
        if not sk.is_file():
            print("SKIP r3-s1-mandated-preapproval-read — 저장소 밖 사본(skills/fz/SKILL.md 가 없다)")
            return
        text = sk.read_text(encoding="utf-8")
        a, b = text.find("## Phase 0"), text.find("## Phase 5")
        spans = re.findall(r"`([^`\n]*scripts/[\w.-]+\.(?:sh|py)[^`\n]*)`", text[a:b]) if 0 <= a < b else []
        cmds = [s if s.startswith(("bash ", "python3 ")) else
                ("bash" if s.split()[0].endswith(".sh") else "python3") + ' "${FZ_PLUGIN_ROOT}/' + " ".join([s.split()[0] + '"'] + s.split()[1:])
                for s in spans]
        bad = [c for c in cmds if bash_write(c, "/srv/demo")[0]]
        s = fz("r3md")
        mk = [s.pre("Bash", B(c)) for c in ("mkdir -p /srv/demo/NOTASK-20261110", "mkdir -p NOTASK-20261110", "mkdir /srv/demo/TKT-1234",
                                            "mkdir -p /srv/demo/NOTASK-20261110 2>/dev/null", "mkdir -p /srv/demo/NOTASK-20261110-wave3")]
        den = [kind(s.pre("Bash", B(c))) for c in ("rm -rf /srv/demo/NOTASK-20261110", "mkdir -p /srv/demo/other",
                                                   "cd /tmp && mkdir -p NOTASK-20261110", "mkdir -p /srv/demo/x/NOTASK-20261110", 'mkdir -p "$W"',
                                                   "rm -rf /srv/demo/NOTASK-20261110-wave3")]
        case("r3-s1-mandated-preapproval-read — /fz Phase 0~4 본문의 플러그인 스크립트 호출(본문에서 뽑는다)과 Phase 0 WORK_DIR mkdir 은 승인 전에 "
             "막히지 않는다 · WORK_DIR 지우기 · 다른 폴더 · 이동 뒤 · 펼친 mkdir 은 막힌다",
             any("gpt-choice.sh" in c for c in cmds) and not bad and mk == [None] * 5 and den == ["deny"] * 6, (cmds, bad, mk, den))

    @cell
    def r3_s1_read_forms():
        reads = ["sed -n '10,20p' f", "sed -n '/a/,/b/p' f", "sed 's/a/b/g; s|c|d|' f", "sed -E -e 's/x/y/' -e '/^#/d' f", "sed '1d;$d' f",
                 "awk 'NR>1 {print $2}' f", "awk -F: '{print $1}' f", "find . -name '*.md' -mtime -1 -print", "sort -u -k2,2 f",
                 "sort -t, -k1n f", "uniq -c f", "git -C /srv/x log --oneline -5", "git show HEAD:a.md", "git branch -a",
                 "git branch --list 'feat*'", "git tag -l", "git config --get core.hooksPath", "git stash list", "git worktree list",
                 "git remote -v", "git diff --stat", "git apply --check p.patch", "gh pr view 12 --json title", "gh api repos/o/r/pulls/1",
                 "gh api -X GET search/issues -f q=x", "gh search code x", "rg -n x src", "date +%F", "base64 -i f",
                 # 펼친 인자는 값이다 — 줄 번호 · 경로 · 리비전 · PR 번호
                 'sed -n "${A},${B}p" "$F"', 'sed -n "$((N+1)),$((N+5))p" f', 'git -C "$W" show "$SHA":a.md', 'gh pr view "$PR" --json body',
                 'find "$W" -name x', 'uniq "$F"']
        writes = ["sed -i '' 's/a/b/' f", "sed '-i' 's/a/b/' f", "sed -n '1w out' f", "sed 's/a/b/w out' f", "sed 's/a/b/e' f",
                  "sed -f s.sed f", 'sed "$S" f', "awk '{print > \"o\"}' f", "awk '{print | \"sh\"}' f", "awk 'BEGIN{system(\"rm x\")}'",
                  "awk -f p.awk f", 'awk "$P" f', "find . -delete", "find . -exec rm {} +", "find . -fprint o", "sort -o out f",
                  "sort -uo out f", "sort --output=o f", "sort --compress-program=x f", "uniq a b", "git commit -m x",
                  "git -c core.pager=x log", "git branch newb", "git tag v1", "git config core.x y", "git stash", "git worktree add w",
                  "git remote add o u", "git diff --output=o", "git grep -O x", "git apply p.patch", "git checkout -- a", 'git "$SUB" x', "uniq $F", 'sed "1${C}" f',
                  "gh pr create", "gh pr checkout 1", "gh api -X POST x", "gh api x -f a=b", "gh api graphql -f query=x", "rg --pre=x y",
                  "date -s 1200", "date 0101", "base64 -o out f"]
        bad = [c for c in reads if bash_write(c)[0]] + [c for c in writes if bash_write(c) != (True, [])]
        case("r3-s1-read-forms — 쓰기 모드가 있는 명령(sed · awk · find · sort · uniq · git · gh · rg · date · base64)은 읽기 꼴만 읽기다 · -i · w · e · "
             "print > · system · -delete · -exec · -o · 쓰기 하위 명령 · -c · --output · POST · 필드 · graphql · 펼친 인자는 대상 미상 쓰기",
             not bad, bad)

    @cell
    def r4_awk_grid():
        # 리터럴 종류 → (프로그램 꼴 · 리터럴 종류) — {c} = 리터럴 안 글자 · {act} = 같은 동작 안 뒤 문장. 정규식 자리 = '/' 앞의 공백 아닌 글자가
        #   없거나 ( , { } ; ! ~ & | ? : = 줄바꿈이다 — 나눗셈 · print 뒤 '/' 는 리터럴로 보지 않고, 그 뒤에 리터럴이 열리면 원문 판정이다
        kinds = {"head": ("/{c}/ {{ print $1{act} }}", "regex"), "tilde": ("$1 ~ /{c}/ {{ print $2{act} }}", "regex"),
                 "not-tilde": ("$1 !~ /{c}/ {{ print $2{act} }}", "regex"), "arg": ("{{ if (match($0, /{c}/)) print RSTART{act} }}", "regex"),
                 "string": ('{{ print "{c}"{act} }}', "string"), "division": ("{{ x = $1 /{c}/ 2; print x{act} }}", None),
                 "after-print": ("{{ print /{c}/{act} }}", None)}
        pipes = {"inside": "", "print-cmd": '; print $0 | "sort"', "cmd-getline": '; "date" | getline d', "coproc": '; print $0 |& "sort"',
                 "or": "; if ($1 || $2) n++"}
        escapes = {"none": "", "slash": "\\/", "quote": '\\"', "bracket": "[/]"}
        marks = {"none": "", "print-redirect": '; print $0 > "out.txt"', "system": '; system("date")'}

        def dq(p):                                  # 펼쳐지는 프로그램 — 큰따옴표 안 앞머리 ${P}
            return '"${P}' + p.replace("\\", "\\\\").replace('"', '\\"').replace("$", "\\$").replace("`", "\\`") + '"'
        bad, n = [], 0
        for kn, (shape, lit) in kinds.items():
            for pn, act in pipes.items():
                for en, esc in escapes.items():
                    for mn, mark in marks.items():
                        prog = shape.format(c="a" + esc + ("|" if pn == "inside" else "") + "b", act=act + mark)
                        for form, word in (("literal", "'" + prog + "'"), ("expanded", dq(prog))):
                            # 판정이 바뀌는 칸: `|` 가 정규식 자리 /…/ · 문자열 안에만 있다(대괄호 안 '/' 에서 끝나는 정규식은 원문 판정)
                            lit_pipe = pn == "inside" and (lit == "string" or (lit == "regex" and en != "bracket"))
                            want = not (form == "literal" and mn == "none" and (pn == "or" or lit_pipe))
                            got, n = bash_write(f"awk {word} f"), n + 1
                            if got != (want, []):
                                bad.append((f"awk {word} f", got))
        # 닫히지 않은 리터럴(같은 줄에 닫는 글자 없음)은 지우지 않는다 · 리터럴 뒤 '/' 는 나눗셈이다 · 줄 이음(역슬래시 줄바꿈) 뒤 '/' 도 그 앞 글자로
        #   가린다 — 뒤의 진짜 파이프가 남는다
        bad += [c for c in ("awk '/a|b { print | \"sh\" }' f", "awk '{ print \"a|b }' f", "awk '/a\n|b/ { print }' f",
                            "awk '{ x = \"10\" / 2; print x | \"sh\"; y = z / 3 }' f", "awk '{ x = $1 \\\n/ 2; print x | \"sh\"; y = z / 3 }' f")
                if bash_write(c) != (True, [])]
        case(f"r4-awk-literal-pipe-grid — awk 프로그램의 리터럴 종류 × `|` 자리 × 이스케이프 × 다른 쓰기 표지 × 펼침({n}칸): 정규식 자리 /…/ · 문자열 "
             "안 `|` 만 파이프가 아니다 · print | · | getline · |& · print > · system( · 펼친 프로그램 · 나눗셈 뒤 '/' · 닫히지 않은 리터럴은 쓰기 그대로",
             n == 840 and not bad, (len(bad), bad[:3]))

    @cell
    def rp_g03_awk_unsettled():
        # 리터럴 경계를 정하지 못하는 꼴 — 훑기가 나눗셈으로 본 '/'(print · printf · return · + 뒤)가 awk 에서는 정규식이고 그 안 따옴표 · '/' 가
        #   뒤의 진짜 파이프를 지운다 · 대괄호 안 '/'(gawk 는 거기서 닫지 않는다) → 원문의 `|` 로 판정한다
        writes = ["awk '{ print /a\"b/; print | \"sh\" }' f.txt", "awk '/[/]\"/ { print | \"sh\" }' f.txt", "awk '{ print | \"sh\" }' f.txt",
                  "awk 'BEGIN { print /\"/ | \"touch out.txt\" }'", "awk '{ printf /a\"b/; print | \"sh\" }' f.txt",
                  "awk 'function f() { return /a\"b/ } { print | \"sh\" }' f.txt", "awk '{ x = 1 + /a\"b/; print | \"sh\" }' f.txt",
                  "awk '{ print /a=/; print | \"sh\"; y = /c/ }' f.txt", "awk '/[[:alpha:]/]\"/ { print | \"sh\" }' f.txt"]
        reads = ["awk '{ print $1 }' f.txt", "awk '/a|b/ { print $1 }' f.txt", "awk '$1 ~ /x\"|y/ { print }' f.txt", "awk '/[a-z]|x/ { n++ }' f.txt",
                 "awk '{ print \"a|b\", $1 / 2 }' f.txt", "awk '/a|b/ { x = $1 / 2 }' f.txt"]   # 경계가 정해진 꼴 · 리터럴 뒤 나눗셈
        bad = [c for c in writes if bash_write(c) != (True, [])] + [c for c in reads if bash_write(c) != (False, [])]
        case("rp-g03-awk-unsettled-literal — awk 프로그램에서 나눗셈으로 본 '/' 뒤에 리터럴이 다시 열리거나 정규식 안 대괄호가 닫히기 전에 '/' 를 만나면 "
             "원문의 `|` 로 판정한다(print · printf · return · 연산자 뒤 정규식 · [/] 의 따옴표가 진짜 파이프를 숨기지 못한다) · 경계가 정해진 꼴은 읽기",
             not bad, bad)

    @cell
    def r4_print_grid():
        opts = {"": True, "-r": True, "-n": True, "-l": True, "--": True, "-rn": True, "-r --": True, "-s": False, "-z": False, "-u 2": False,
                "-p": False, "-S": False, "-v out": False, "-": False, "-$O": False}
        tails = {"": True, " 2>/dev/null": True, " > /w/work/out.txt": False, " >> /w/work/out.txt": False}
        bad, n = [], 0
        with login_shell("/bin/zsh"):
            for o, o_ok in opts.items():
                for a in ("hello", '"$x"', "-s"):
                    for t, t_ok in tails.items():
                        cmd = " ".join(x for x in ("print", o, a) if x) + t
                        read = o_ok and t_ok and (a == "hello" or "--" in o.split())   # 옵션 뒤 `-s` · 펼침은 `--` 뒤에서만 값이다
                        got, n = bash_write(cmd), n + 1
                        if got[0] == read:
                            bad.append((cmd, got))
        case(f"r4-zsh-print-grid — zsh print 의 옵션 × 인자 × 리다이렉트({n}칸): -r · -n · -l · -- 만 든 꼴은 읽기 · -s · -z · -u · -p · -S · -v · - · "
             "펼친 옵션 · `--` 앞 -s · 펼친 인자 · 진짜 리다이렉트는 쓰기", not bad, (len(bad), bad[:3]))

    @cell
    def rp_g01_print():
        # 옵션이 설 수 있는 자리(`--` · 첫 글자 그대로의 피연산자 앞)의 펼침은 옵션이 될 수 있다(`O=-v` → print -v 는 변수에 쓴다 · 빈 값은 사라진다)
        writes = ['O=-v; print "$O" answer hi', "print ${O} hi", "print -r $(printf %s -s) x", "print -n `echo -z` x", 'print -l "$O" -- x',
                  "print -v answer hi"]
        reads = ['print -- "$O" answer', "print -r -- ${O} x", 'print hello "$O"', "print -rn -- $(date +%F)"]   # `--` · 첫 피연산자 뒤는 값
        with login_shell("/bin/zsh"):
            bad = [c for c in writes if bash_write(c) != (True, [])] + [c for c in reads if bash_write(c) != (False, [])]
        case("rp-g01-print-expansion-option — zsh print 의 `--` · 첫 글자 그대로의 피연산자 앞 펼침(\"$O\" · ${O} · $(…) · 백틱)은 옵션이 될 수 있어 "
             "쓰기 · `--` 뒤 · 첫 피연산자 뒤 펼침은 값이라 읽기", not bad, bad)

    @cell
    def rp_k01_print_brace_glob():
        # 따옴표 밖 중괄호 · 글롭은 셸이 print 를 띄우기 전에 여러 낱말로 편다(`print {-v,answer,hi}` → print -v answer hi — 변수에 쓴다).
        #   토크나이저의 quoted 는 단어 어딘가에 따옴표가 있다는 표시라 `""{…}` 처럼 일부만 따옴표인 단어도 편다
        brace = ["print {-v,answer,hi}", 'print ""{-v,answer,hi}', "print -r {-v,x}", "print {1..3}", 'echo $(print ""{-v,a,b})',
                 'echo `print ""{-v,a,b}`']
        glob = ["print *", "print -n gates/*.md", "print ?", "print [-]v x", 'print "gates/"*.md']
        reads = ["print '{-v,a}'", 'print "{-v,a}"', "print \\{-v,a\\}", "print '{'-v,a'}'", 'print "hello"', "print '*'", 'print "gates/*.md"',
                 "print \\*", "print hello {-v,x}", "print -- {-v,x}", "print -r -- gates/*.md"]   # 따옴표 · 이스케이프 안 · `--` · 첫 피연산자 뒤는 값
        with login_shell("/bin/zsh"):
            bad = [c for c in brace + glob if bash_write(c) != (True, [])] + [c for c in reads if bash_write(c) != (False, [])]
        case("rp-k01-print-brace-glob — zsh print 의 `--` · 첫 글자 그대로의 피연산자 앞 따옴표 밖 중괄호 펼침 · 글롭(일부만 따옴표인 단어 · 치환 안 포함)은 "
             "옵션이 될 수 있어 쓰기 · 따옴표 · 이스케이프 안 글자 · `--` 뒤 · 첫 피연산자 뒤는 읽기", not bad, bad)

    @cell
    def rp_g05_print_zsh_only():
        got = []
        for sh in ("/bin/zsh", "/usr/local/bin/zsh", "/bin/bash", "/bin/sh", "", None):
            with login_shell(sh):
                got.append(bash_write("print -r -- x"))
        case("rp-g05-print-zsh-session-only — print 읽기 꼴은 SHELL 의 basename 이 zsh 일 때만 읽기다 · bash · sh · 빈 값 · 없음이면 print 는 PATH 의 "
             "다른 프로그램일 수 있어 대상 미상 쓰기", got == [(False, [])] * 2 + [(True, [])] * 4, got)

    @cell
    def r4_case_grid():
        bodies = {"echo a": False, "ls -la /w/work": False, "grep -c x /w/work/a.md 2>/dev/null": False, "touch /w/work/flag": True,
                  "echo x > /w/work/out.txt": True, "python3 -c 'print(1)'": True}
        shapes = {"first": "{p} {b};; b) echo b;; *) echo c;;", "second": "{p} echo a;; b) {b};; *) echo c;;",
                  "default": "{p} echo a;; b) echo b;; *) {b};;", "no-last-semi": "{p} echo a;; *) {b}\n", "lines": "\n  {p}\n    {b}\n    ;;\n"}
        ctx = {"alone": ("{c}", False), "for": ("for m in a b; do {c}; done", False), "subst": ('r=$({c}); echo "$r"', False),
               "pipe": ("{c} | grep a", False), "then": ("{c}; ls /w/work", False), "if": ("if true; then {c}; fi", False),
               "esac-redirect": ("{c} > /w/work/o.txt", True)}
        bad, n = [], 0
        for b, b_w in bodies.items():
            for p in ("a)", "a|b)", "(a)", "*.md)", '"$k")'):
                for sh in shapes.values():
                    c = 'case "$m" in ' + sh.format(p=p, b=b) + " esac"
                    for shape, c_w in ctx.values():
                        cmd = shape.format(c=c)
                        got, n = bash_write(cmd), n + 1
                        if got[0] != (b_w or c_w):
                            bad.append((cmd, got))
        # 펴지 않는 꼴(Unknown → 쓰기) · 갈래 안 정의(if 안 정의처럼 면제 근거가 아니다) · 여러 복합문
        unknown = ["case $m in a) echo a;& b) echo b;; esac", "case $m in a) echo a;;& b) echo b;; esac",
                   "case $m in a) case $n in b) echo b;; esac;; esac", "case $m in a) echo a; case $n in b) echo b;; esac;; esac",
                   "echo `case $m in a) echo a;; esac`", "case $m in a) cat <<EOF\nx\nEOF\n;; esac", "case $m in @(a|b)) echo a;; esac",
                   "case $m in a) f() { :; };; esac", "case $m in a) echo a;;", "case $m\nin a) echo a;; esac"]
        writes = ["case $m in a) echo a; rm() { :; };; esac; rm -rf /w/work/build", "case $m in a) echo a;; esac; case $n in b) touch /w/work/f;; esac"]
        reads = ["case $m in a) echo a;; esac; case $n in b) ls;; esac", "rm() { :; }; case $m in a) rm -rf /w/work/build;; esac", "case $m in esac",
                 "case $m in a) echo esac;; b) ls;; esac"]                      # 인자 자리 esac 는 복합문을 닫지 않는다
        bad += ([c for c in unknown if bash_write(c) != (True, [])] + [c for c in writes if not bash_write(c)[0]]
                + [c for c in reads if bash_write(c)[0]])
        case(f"r4-case-compound-grid — case 복합문(갈래 본문 × 패턴 꼴 × 갈래 자리 × 배치 × 문맥 {n}칸)은 복합문 자체가 쓰기가 아니고 갈래 본문을 각자 "
             "판정한다(어느 갈래의 쓰기든 쓰기 · esac 뒤 리다이렉트는 쓰기) · ;& · ;;& · 중첩 · 백틱 · heredoc · extglob · 본문 첫 정의 · esac 없음은 쓰기",
             not bad, (len(bad), bad[:3]))

    @cell
    def rp_g02_case_bound():
        one = 'case "$x" in a) echo 0;; esac'
        got = [bash_write("; ".join([one] * k)) for k in (CASE_MAX - 1, CASE_MAX, CASE_MAX + 1)]
        case(f"rp-g02-case-bound — 읽기만 든 case 복합문 {CASE_MAX - 1} · {CASE_MAX}개(CASE_MAX)는 읽기 · {CASE_MAX + 1}개는 상한 밖이라 대상 미상 쓰기",
             got == [(False, [])] * 2 + [(True, [])], got)

    @cell
    def r4_gate_status_grid():
        heads = {"python3 scripts/gate_check.py": True, 'python3 "${FZ_PLUGIN_ROOT}/scripts/gate_check.py"': True,
                 "python3 /x/plugin/scripts/gate_check.py": True, "scripts/gate_check.py": True, "python3 other/gate_check.py": False,
                 'python3 "$G"': False, "python3 -B scripts/gate_check.py": False}
        tails = {"--status gates/plan.md": True, '--status "$L"': False, "--status gates/plan.md 2>&1": True, "--status": False,
                 "--status --only S1 gates/plan.md": False, "--confirm G1 gates/plan.md": False, "--set-state active gates/plan.md": False,
                 "gates/plan.md": False, "--stat gates/plan.md": False, "--finalize gates/plan.md": False, "--status gates/plan.md gates/b.md": False,
                 "gates/plan.md --status": False, '"$SUB" gates/plan.md': False, "--status gates/plan.md > /w/work/o.txt": False,
                 "--status --reverify": False}
        got = {f"{h} {t}": bash_write(f"{h} {t}") for h in heads for t in tails}
        bad = [(f"{h} {t}", got[f"{h} {t}"]) for h, h_ok in heads.items() for t, t_ok in tails.items() if got[f"{h} {t}"][0] == (h_ok and t_ok)]
        case(f"r4-gate-check-status-grid — 판정기 호출 꼴 × 인자({len(got)}칸): scripts/gate_check.py --status <원장> 만 플러그인 읽기 · 다른 인자 · "
             "인자 하나 더 · 축약 · 펼친 하위 자리 · 펼친 원장 · 경로 밖 이름 · 인터프리터 옵션 · 진짜 리다이렉트는 쓰기", not bad, bad[:3])

    @cell
    def rp_g01_gate_status():
        # 원장 자리의 펼침은 옵션 하나 또는 여럿이 될 수 있다(`$ARGS` → --set-state active …) — `--status <글자 그대로의 경로>` 만 읽기다
        g = "python3 scripts/gate_check.py --status"
        writes = [f'ARGS="--set-state active gates/plan.md"; {g} $ARGS', f'{g} "$L"', f"{g} ${{L}}", f"{g} $(ls gates/plan.md)", f"{g} `ls gates`",
                  f'{g} "$W/gates/plan.md"']
        reads = [f"{g} gates/plan.md", 'python3 "${FZ_PLUGIN_ROOT}/scripts/gate_check.py" --status /w/work/gates/plan.md']
        bad = [c for c in writes if bash_write(c) != (True, [])] + [c for c in reads if bash_write(c) != (False, [])]
        case("rp-g01-gate-status-expansion — gate_check.py --status 뒤 원장 자리의 펼침(`$ARGS` · \"$L\" · ${L} · $(…) · 백틱 · \"$W/…\")은 옵션이 될 수 "
             "있어 쓰기 · 글자 그대로의 원장만 읽기(스크립트 경로의 펼침은 그대로 받는다)", not bad, bad)

    @cell
    def rp_k01_gate_status_brace_glob():
        # 원장 자리의 따옴표 밖 중괄호 · 글롭은 셸이 여러 낱말로 편다(`{--set-state,active,gates/plan.md}` → --set-state active gates/plan.md)
        g = "python3 scripts/gate_check.py --status"
        brace = [f"{g} {{--set-state,active,gates/plan.md}}", f'{g} ""{{--set-state,active,gates/plan.md}}', f"{g} gates/{{plan,b}}.md",
                 f"{g} {{1..2}}"]
        glob = [f"{g} gates/*.md", f"{g} gates/plan.m?", f"{g} gates/[p]lan.md", f'{g} "gates/"*.md']
        reads = [f"{g} '{{--set-state,active}}'", f'{g} "{{--set-state,active}}"', f"{g} \\{{--set-state,active\\}}", f"{g} gates/plan.md",
                 f"{g} 'gates/*.md'", f"{g} gates/\\*.md"]
        bad = [c for c in brace + glob if bash_write(c) != (True, [])] + [c for c in reads if bash_write(c) != (False, [])]
        case("rp-k01-gate-status-brace-glob — gate_check.py --status 뒤 원장 자리의 따옴표 밖 중괄호 펼침 · 글롭(일부만 따옴표인 단어 포함)은 원장이 여럿 · "
             "옵션이 될 수 있어 쓰기 · 따옴표 · 이스케이프 안 글자와 글자 그대로의 원장은 읽기", not bad, bad)

    @cell
    def rp_g04_gate_status_env():
        # gate_check.py 는 FZ_GATES_TRACE 가 가리키는 파일에 호출 기록을 덧붙인다 — 환경 대입 · env 래퍼를 앞에 둔 꼴은 읽기가 아니다
        g = "python3 scripts/gate_check.py --status gates/plan.md"
        writes = [f"FZ_GATES_TRACE=/w/work/trace.jsonl {g}", f"env FZ_GATES_TRACE=/w/work/trace.jsonl {g}", f"env {g}", f"LC_ALL=C {g}",
                  f"X=1 2>/dev/null {g}", f"echo a; FZ_GATES_TRACE=/w/work/t.jsonl {g}"]
        reads = [g, f"{g} 2>&1", f"echo a && {g}"]
        bad = [c for c in writes if bash_write(c) != (True, [])] + [c for c in reads if bash_write(c) != (False, [])]
        case("rp-g04-gate-status-env-prefix — gate_check.py --status 앞에 환경 대입(NAME=값) · env 래퍼가 있으면 대상 미상 쓰기(FZ_GATES_TRACE 가 쓸 "
             "파일을 정한다) · 맨 꼴은 읽기", not bad, bad)

    @cell
    def r4_nw173():
        s = fz("r4c")
        parts = ["grep -n 'Phase 4' skills/fz/SKILL.md", "awk '/autonomy|gpt-choice/ {print NR}' skills/fz/SKILL.md",
                 "python3 scripts/autonomy_decide.py --help", 'bash "${FZ_PLUGIN_ROOT}/scripts/gpt-choice.sh" get']
        chains = [" ; ".join(parts), " && ".join(parts), parts[0] + " 2>&1 | awk '/a|b/ {print}'; " + parts[2],
                  parts[0] + " | awk '/a|b/ {print}' && " + parts[3]]
        got = [s.pre("Bash", B(c)) for c in parts + chains]
        deny = kind(s.pre("Bash", B(parts[0] + " | awk '{print | \"sh\"}'; " + parts[2])))
        case("r4-nw173-preapproval-chain — 승인 전 창에서 부르는 조각(grep · awk 정규식 a|b · autonomy_decide · gpt-choice get)과 `;` · `&&` · `|` · "
             "`2>&1` 로 이은 묶음은 막히지 않는다 · awk 프로그램의 진짜 파이프를 이은 묶음은 막힌다", got == [None] * len(got) and deny == "deny", (got, deny))

    @cell
    def r4_p4_replay():
        # 승인 전 창이 실제로 막던 Bash 의 꼴 — 기계 경로는 /x/plugin · /w/work 로 바꿨다. 읽기 꼴만 든 명령은 풀리고 쓰기가 든 명령은 막힌다
        reads = ["grep -n 'P4' /x/plugin/mods/fz-guard/hooks/guard.py | awk -F: '/awk|print/ {print $1}'",
                 "awk '{ printf \"%s | %s\\n\", $1, $2 }' /w/work/table.tsv", "sed -n '1,40p' /w/work/index.md | awk '/^## (Plan|Gates)/ {print NR}'",
                 'print -r -- "/w/work/plan.md"', 'for f in /w/work/*.md; do case "$f" in */index.md) echo skip;; *) wc -l "$f";; esac; done',
                 "python3 /x/plugin/scripts/gate_check.py --status /w/work/gates/plan.md"]
        writes = ["python3 -c 'import json; print(json.load(open(\"/w/work/a.json\"))[\"k\"])'",
                  "python3 - <<'EOF'\nimport json\nprint(json.load(open('/w/work/a.json')))\nEOF",
                  "awk '{print $1}' /w/work/a.tsv > /w/work/b.txt", 'print -r -- "$x" > /w/work/out.md']
        s = fz("r4rp")
        with login_shell("/bin/zsh"):                # print -- 꼴은 zsh 세션에서만 읽기다
            got = [kind(s.pre("Bash", B(c))) for c in reads + writes]
        case(f"r4-p4-blocked-replay — 승인 전 창이 막던 꼴 재현: 읽기 꼴만 든 {len(reads)}개(awk 정규식 · 문자열 안 `|` · print -- · case · "
             f"gate_check --status)는 풀리고 쓰기가 든 {len(writes)}개(인터프리터 코드 · 진짜 리다이렉트)는 막힌다",
             got == [None] * len(reads) + ["deny"] * len(writes), got)

    @cell
    def r3_s1_r5_forms():
        got = [bash_write(c, "/srv/demo") for c in ("touch -- -target", "tee -- -x", "cd /tmp; printf x > NOTASK-20261110/index.md",
                                                    "env -C /tmp tee NOTASK-20261110/index.md", "if true; then touch r; fi",
                                                    'for f in a; do rm "$f"; done', "rm -rf /srv/demo/NOTASK-20261110")]
        want = [(True, ["-target"]), (True, ["-x"]), (True, []), (True, []), (True, ["r"]), (True, []), (True, ["/srv/demo/NOTASK-20261110"])]
        s = fz("r3r5")
        den = [kind(s.pre("Bash", B(c))) for c in ("cd /tmp; printf x > NOTASK-20261110/index.md", "rm -rf /srv/demo/NOTASK-20261110")]
        idx = s.pre("Bash", B("printf x > NOTASK-20261110/index.md"))
        calls = [gpt_review_invoked(c) for c in ("f() { :; } > $(gpt-call.sh review)", 'f() { :; } 2> "$(bash scripts/gpt-call.sh review)"')]
        case("r3-s1-r5-forms — 예약어 뒤 명령 · `--` 뒤 대상 · 폴더 이동 뒤 상대 대상(면제 없음) · WORK_DIR 지우기는 막힌다 · 함수에 붙은 리다이렉트 안 "
             "호출은 호출이 아니다(r5 003 · 004 · 009 · 010)",
             got == want and den == ["deny"] * 2 and idx is None and calls == [False, False], (got, den, idx, calls))

    @cell
    def r3_s1_r6_002():
        got = [bash_write(c, "/srv/demo") for c in ("touch() { :; }; command touch gates/plan.md", "touch() { :; }; /usr/bin/touch gates/plan.md",
                                                    "touch() { :; }; env touch gates/plan.md", "touch() { :; }; touch gates/plan.md")]
        case("r3-s1-r6-002-command-bypasses-function — command · 래퍼 · 경로로 부르면 같은 이름 함수가 아니라 외부 명령이다 · 맨 이름 호출만 함수",
             got == [(True, ["gates/plan.md"])] * 3 + [(False, [])], got)

    @cell
    def function_order():
        got = [bash_write(c, "/srv/demo") for c in ("rm -rf build; rm() { echo no; }", "touch x; touch() { :; }", "x=$(touch a); touch() { :; }",
                                                    "rm() { echo no; }; rm -rf build", "f() { g; }; g() { :; }; f",
                                                    "touch() { :; }; echo $(touch gates/plan.md)")]
        case("function-exempt-after-definition-only — 같은 이름 함수 면제는 정의 뒤의 맨 이름 호출만이다: 정의보다 앞선 호출 · 정의 앞 치환 안 호출 · "
             "본문보다 뒤에 정의된 함수의 본문 안 호출(감싼 함수를 그 정의 뒤에 불러도 — 과차단 쪽)은 외부 명령(쓰기) · 정의 뒤 호출 · 정의 뒤 치환 안 호출은 면제",
             got == [(True, ["build"]), (True, ["x"]), (True, []), (False, []), (True, []), (False, [])], got)

    @cell
    def function_body_order():
        got = [bash_write(c, "/srv/demo") for c in ("f() { rm -rf build; }; f; rm() { :; }", "f() { rm -rf build; }; rm() { :; }; f",
                                                    "f() { tee build/x; }; f; tee() { :; }", "f() { mkdir -m 700 build/y; }; f; mkdir() { :; }",
                                                    "rm() { :; }; f() { rm -rf build; }; f", "f() { helper gates/plan.md; }; helper() { :; }; f",
                                                    "f() { helper gates/plan.md; }; f; helper() { :; }")]
        case("function-body-write-command-needs-earlier-definition — 함수 본문 안 호출은 이름과 무관하게(쓰기 명령 tee · rm · touch · mkdir · cp · mv "
             "· 그 밖 이름) 본문보다 앞의 맨 바깥 같은 이름 정의만 면제한다: 뒤 정의(본문이 정의 전에 불리든 뒤에 불리든 · 표 밖 옵션 · main · helper "
             "꼴 포함)는 외부 명령(대상 미상 쓰기) · 앞 정의는 면제",
             got == [(True, [])] * 4 + [(False, [])] + [(True, [])] * 2, got)

    @cell
    def function_conditional_definition():
        miss = ("false && touch() { :; }; touch x", "true || touch() { :; }; touch x", "if false; then touch() { :; }; fi; touch x",
                "if true; then :; else touch() { :; }; fi; touch x", "while false; do touch() { :; }; done; touch x")
        over = ("true && touch() { :; }; touch x", "if true; then touch() { :; }; fi; touch x")
        keep = ("touch() { :; } && false; touch x", "touch() { :; } || true; touch x", "{ touch() { :; }; }; touch x",
                "true && false; touch() { :; }; touch x")
        got = [bash_write(c, "/srv/demo") for c in miss + over + keep]
        case("function-conditional-definition — `&&` · `||` 뒤와 if · 루프 안 정의는 조건과 무관하게 면제 근거가 아니다: 돌지 않는 조건 · 갈래 "
             "뒤의 호출은 외부 명령(쓰기) · 도는 조건도 쓰기(과차단 고정) · 목록 첫 명령 · 묶음 안 정의 · 앞 목록이 끝난 뒤 목록의 첫 정의는 면제",
             got == [(True, ["x"])] * 7 + [(False, [])] * 4, got)

    @cell
    def function_body_outside_name_order():
        got = [bash_write(c, "/srv/demo") for c in ("f() { unlink build/x; }; f; unlink() { :; }", "f() { sed -i '' s/a/b/ x; }; f; sed() { :; }",
                                                    "f() { python3 -c 'print(1)'; }; f; python3() { :; }",
                                                    "sed() { :; }; f() { sed -i '' s/a/b/ x; }; f", "helper() { :; }; f() { helper x; }; f")]
        case("function-body-outside-name-order — 쓰기 명령 밖 이름(읽기 표 밖 프로그램 · 쓰기 옵션을 든 읽기 명령 · 인터프리터)의 본문 안 호출도 "
             "본문보다 앞의 정의만 면제한다: 본문 → 감싼 함수 호출 → 같은 이름 정의 꼴은 bash 가 외부 명령을 돌린다(대상 미상 쓰기) · 앞 정의는 면제",
             got == [(True, [])] * 3 + [(False, [])] * 2, got)

    @cell
    def r4_selfcall_grid():
        spots = {"head": "{x}; {r}", "and": '{r}; [ -n "$1" ] && {x}', "or": '{r}; [ -z "$1" ] || {x}', "if": '{r}; if [ -n "$1" ]; then {x}; fi',
                 "pipe": "{r} | {x}", "subst": '{r}; echo "$({x})"', "subshell": "{r}; ( {x} )", "nested": "{r}; g() {{ {x}; }}"}
        forms = {"bare": ("f a", True), "command": ("command f a", False), "path": ("./f a", False), "quoted": ('"f" a', True)}
        rests = {"read": ("grep -r foo .", True), "redirect": ("grep -r foo . > out.txt", False), "rm": ("rm -rf build", False)}
        outers = {"after": ("{d}; f x", True), "none": ("{d}", True), "before": ("f x; {d}", False)}
        bad, n = [], 0
        for spot in spots.values():
            for x, x_ok in forms.values():
                for r, r_ok in rests.values():
                    for outer, o_ok in outers.values():
                        for un in ("none", "body", "outer"):
                            d = "f() { " + ("unset -f f; " if un == "body" else "") + spot.format(x=x, r=r) + "; }"
                            cmd = outer.format(d=d) + ("; unset -f f" if un == "outer" else "")
                            got, n = bash_write(cmd, "/srv/demo"), n + 1
                            if got[0] != (not (x_ok and r_ok and o_ok and un == "none")):
                                bad.append((cmd, got))
        case(f"r4-recursive-self-call-grid — 자기 호출 자리 × 호출 꼴 × 본문의 나머지 × 바깥 호출 × unset({n}칸): 본문 안 맨 이름(따옴표 이름 포함) 자기 "
             "호출은 함수다 — 본문이 읽기만이고 unset 이 없고 바깥 호출이 정의 뒤이거나 없으면 읽기 · command · 경로 호출 · 본문 쓰기 · unset · 정의 앞 "
             "바깥 호출은 쓰기", n == 864 and not bad, (len(bad), bad[:3]))

    @cell
    def r3_s1_r6_003():
        got = [bash_write(c, "/srv/demo") for c in ("env -Cmods touch TKT-123/index.md", "env --chdir=mods touch TKT-123/index.md",
                                                    "touch TKT-123/index.md")]
        case("r3-s1-r6-003-attached-chdir — 붙여 쓴 -C값도 폴더를 옮긴다(상대 대상 미상) · 옮기지 않으면 대상이 보인다",
             got == [(True, []), (True, []), (True, ["TKT-123/index.md"])], got)

    @cell
    def r3_s1_r6_004():
        got = [bash_write(c, "/srv/demo") for c in ("mv src.py TKT-123/index.md", "mv -f a b c/")]
        case("r3-s1-r6-004-mv-source — mv 는 원본도 지운다(피연산자 전부가 쓰기 대상)",
             got == [(True, ["src.py", "TKT-123/index.md"]), (True, ["a", "b", "c/"])], got)
        got = [bash_write(c, "/srv/demo") for c in ("cp -R source TKT-123/index.md", "cp -pa s d", "cp -rf s d", "cp a.md TKT-123/index.md")]
        case("r3-s1-r6-004-cp-recursive — 재귀 cp 는 대상 아래 하위 경로를 모른다(대상 미상) · 단일 cp 는 마지막 인자",
             got == [(True, []), (True, []), (True, []), (True, ["TKT-123/index.md"])], got)

    @cell
    def r3_s1_r6_005():
        got = [bash_write(c, "/srv/demo") for c in ("mkdir -p TKT-123 > TKT-123", "mkdir -p TKT-123 2>/dev/null", "mkdir -p TKT-123")]
        case("r3-s1-r6-005-mkdir-redirect — WORK_DIR mkdir 면제는 피연산자만이다(같은 명령의 리다이렉트는 따로 판정) · /dev/null 은 그대로 면제",
             got == [(True, ["TKT-123"]), (False, []), (False, [])], got)

    @cell
    def r3_parity():
        lost = [c for c in parity_writes if not bash_write(c)[0]] + [c for c in parity_nocall if gpt_review_invoked(c)]
        case("r3-replaced-path-parity-guard — 수정 전 옛 판정이 쓰기 · 미상이던 꼴은 쓰기로, GPT 호출이 아니던 꼴은 아닌 채로 남는다"
             "(의도한 오탐 고침 env -u · 인자 중괄호는 자기 셀이 잰다)", not lost, lost)

    @cell
    def f297():
        word = "Co" + "dex"                        # ⛔ 이 파일도 표면 검사 대상이다 — 시험 자료의 옛 호칭은 실행 때 만든다
        root = tmp / "f297" / "plug"
        (root / ".claude-plugin").mkdir(parents=True)
        (root / ".claude-plugin" / "plugin.json").write_text('{"name": "fz"}', encoding="utf-8")
        (root / "mods" / "sub" / ".claude-plugin").mkdir(parents=True)
        (root / "mods" / "sub" / ".claude-plugin" / "plugin.json").write_text('{"name": "fz-guard"}', encoding="utf-8")
        (root / "scripts").mkdir()
        real = PLUGIN_ROOT.parent.parent / "scripts" / "check_gpt_surface.py"
        if real.is_file():
            shutil.copyfile(real, root / "scripts" / "check_gpt_surface.py")
        else:                                      # 설치본(하위 플러그인만 복사)에는 저장소 판별식이 없다 — 같은 API 의 최소판
            (root / "scripts" / "check_gpt_surface.py").write_text(
                "import re\nTOKEN = re.compile('co' 'dex', re.I)\nALLOW_RE = re.compile(r'~/\\.co' r'dex[\\w./-]*', re.I)\n"
                "EXCLUDE_PREFIX = ('tests/fixtures/',)\nBOUNDARY = {'scripts/gpt-exec.sh'}\nSUFFIXES = ('.md', '.sh', '.py')\n"
                "def norm(t):\n    return re.sub(r'\\s+', ' ', t).strip()\n"
                "def residual(line):\n    return bool(TOKEN.search(ALLOW_RE.sub('', line)))\n", encoding="utf-8")
        s = S("f297")
        s.prompt("문서 고쳐줘", "p1")
        bad = s.pre("Write", {"file_path": str(root / "guides" / "a.md"), "content": f"{word} CLI 로 교차 검증"})
        nested = s.pre("Edit", {"file_path": str(root / "mods" / "sub" / "CLAUDE.md"), "old_string": "a", "new_string": f"{word} 리뷰"})
        others = [s.pre("Write", {"file_path": "/srv/demo/notes.md", "content": f"{word} CLI"}),
                  s.pre("Write", {"file_path": str(root / "guides" / "a.md"), "content": "설정은 `~/." + word.lower() + "/config.toml`"}),
                  s.pre("Edit", {"file_path": str(root / "scripts" / "gpt-exec.sh"), "old_string": "a", "new_string": word.lower() + " exec -- x"}),
                  s.pre("Write", {"file_path": str(root / "guides" / "b.md"), "content": "GPT 로 교차 검증"})]
        case("f297-gpt-wording-write-denied", kind(bad) == "deny" and "F-297" in bad["hookSpecificOutput"]["permissionDecisionReason"]
             and kind(nested) == "deny" and others == [None] * 4, f"{bad} · {nested} · {others}")

    @cell
    def c20():
        case("p4-todowrite-not-matched", fz("c20").pre("TodoWrite", {"todos": []}) is None)

    @cell
    def c21():
        s = fz("c21")
        got = [s.pre(t, {"file_path": "/srv/demo/a.swift"}) for t in ("Read", "Grep", "Glob", "mcp__plugin_fz_serena__find_symbol", "mcp__xcode__XcodeRead")]
        case("p4-read-tools-not-matched", got == [None] * 5, got)

    @cell
    def c22():
        o = fz("c22").stop()
        case("p4-text-only-stop-blocked", blocked(o) and "Phase 4" in o.get("reason", ""), o)

    @cell
    def c23():
        s = fz("c23")
        s.post("AskUserQuestion", p4q(), "User answered in some unknown shape")
        o = s.pre("Write", W)
        lr = last_response(s)
        case("p4-answer-unparseable-warn-allow", kind(o) is None and warned(o, WARN_UNDECIDED)
             and lr.get("verdict") == "unparseable" and lr.get("raw") == "User answered in some unknown shape", f"{o} {lr}")

    @cell
    def c23b():
        s = fz("c23b")
        ti = p4q()
        s.post("AskUserQuestion", ti, {"questions": ti["questions"], "answers": {"다른 질문 본문": "full (Recommended)"}})
        o = s.pre("Write", W)
        lr = last_response(s)
        case("f566-guard-answer-key-mismatch", kind(o) is None and warned(o, WARN_UNDECIDED) and lr.get("verdict") == "mismatch",
             f"{o} {lr}")

    @cell
    def c23c():
        got = []
        for sid, keys in (("c23c", ["{q}…"]), ("c23d", ["{q}…", "{p}…"])):
            s, ti = fz(sid), p4q()
            long_q = ti["questions"][0]["question"] = "승인할 계획의 범위와 순서를 " * 20
            names = [k.format(q=long_q[:240], p=long_q[:100]) for k in keys]
            s.post("AskUserQuestion", ti, {"questions": ti["questions"], "answers": {k: ti["questions"][0]["options"][0]["label"] for k in names}})
            got.append((kind(s.pre("Write", W)), last_response(s).get("verdict")))
        case("f1063-guard-cut-answer-key", got == [(None, "approved"), (None, "mismatch")], got)
        s, ti = fz("c23e"), p4q()
        q = ti["questions"][0]
        q["question"] = "승인할 계획의 범위와 순서를 " * 20
        ti["questions"].append({**q, "header": "다른 결정", "question": q["question"] + "다시 본다"})
        s.post("AskUserQuestion", ti, {"questions": ti["questions"], "answers": {q["question"][:240] + "…": q["options"][0]["label"]}})
        got = last_response(s).get("verdict")
        case("f1063-cut-key-shared — 앞 토막이 같은 질문이 둘이면 잘린 키 하나를 승인으로 읽지 않는다(하나면 읽는다 — 앞 셀)", got == "mismatch", got)

    @cell
    def c24():
        s = fz("c24")
        o = s.pre("Agent", {"subagent_type": "fz:review-quality", "prompt": "x"})
        again = s.pre("Agent", {"subagent_type": "fz:review-quality", "prompt": "y"})       # 같은 prompt · 같은 종류 — 경고는 한 번
        other = s.pre("Agent", {"subagent_type": "general-purpose", "prompt": "x"})      # 다른 종류는 따로 알린다
        s.prompt("/fz 다른 일", "p2")
        later = s.pre("Agent", {"subagent_type": "fz:review-quality", "prompt": "x"})       # 새 prompt 는 다시 알린다
        case("f058-ad-hoc-agent-warned — fz 세션의 허용 목록 밖 에이전트는 막지 않고 알린다(Workflow 경유 규칙 · prompt · 종류마다 1회)",
             kind(o) is None and warned(o, "fz-guard AG") and warned(o, "Workflow") and again is None and warned(other, "fz-guard AG")
             and warned(later, "fz-guard AG"), (o, again, other, later))

    @cell
    def c25():
        o = fz("c25").pre("Task", {"subagent_type": "general-purpose", "prompt": "x"})
        case("task-adhoc-in-fz-warned", kind(o) is None and warned(o, "fz-guard AG"), o)

    @cell
    def c26():
        s = fz("c26")
        got = [s.pre("Agent", {"subagent_type": t}) for t in ("pr-review-toolkit:silent-failure-hunter",
                                                              "pr-review-toolkit:code-simplifier", "pr-review-toolkit:type-design-analyzer")]
        case("agent-native-allowlisted", got == [None] * 3, got)

    @cell
    def c26b():
        o = fz("c26b").pre("Agent", {"subagent_type": "deep-research-agent"})
        case("agent-outside-allowlist-warned", kind(o) is None and warned(o, "fz-guard AG"), o)

    @cell
    def c26c():
        s = fz("c26c")
        got = [s.pre("Agent", {"subagent_type": t}) for t in ("silent-failure-hunter", "other:silent-failure-hunter")]
        case("agent-allowlist-exact-prefixed-name-only", all(kind(o) is None and warned(o, "fz-guard AG") for o in got), got)

    @cell
    def c26d():
        s = fz("c26d")
        got = [s.pre("Agent", {"subagent_type": t, "model": "opus", "prompt": "x"}) for t in ("fz:review-correctness", "fz:arch-lens", "fz:plan-structure")]
        case("agent-fz-lead-direct-allowed", got == [None] * 3, got)

    @cell
    def c26e():
        s = fz("c26e")
        got = [s.pre("Agent", {"subagent_type": t}) for t in ("fz:search-pattern", "fz:review-counter", "plan-structure", "review-correctness")]
        case("agent-fz-other-or-unprefixed-warned", [kind(o) for o in got] == [None] * 4
             and all(warned(o, "Lead 가 직접 띄우는 fz 에이전트") for o in got), got)

    adopted = ["pr-review-toolkit:silent-failure-hunter", "pr-review-toolkit:type-design-analyzer", "pr-review-toolkit:code-simplifier"]
    lead = ["fz:review-correctness", "fz:arch-lens", "fz:plan-structure"]

    def allow_check(tag, adopted_names, lead_names):
        """채택 표 · Lead 직접 표를 가진 합성 문서로 --check-allowlist 를 돈다 — 이름 목록이 None 이면 그 표가 없다."""
        def table(head, names):
            return "" if names is None else head + "".join(f"| **{n}** | x | x |\n" for n in names)
        md = (table("| 에이전트 | 고유 가치 | 스폰 방식 |\n|---|---|---|\n", adopted_names) + "\n## 다음\n\n"
              + table("| 에이전트 | Lead 가 띄우는 때 | 정하는 스킬 |\n|---|---|---|\n", lead_names))
        p = tmp / f"allow-{tag}.md"
        p.write_text(md, encoding="utf-8")
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = check_allowlist(str(p))
        return code, buf.getvalue().strip()

    @cell
    def c26f():
        got = [allow_check("a-" + t, a, lead) for t, a in (("ok", adopted), ("doc-only", adopted + ["pr-review-toolkit:pr-test-analyzer"]),
                                                            ("guard-only", adopted[1:]), ("missing", None))]
        case("allowlist-adopted-table-compared", [c for c, _ in got] == [0, 1, 1, 2] and all("MISMATCH" in o for _, o in got[1:3]), got)

    @cell
    def c26g():
        got = [allow_check("l-" + t, adopted, ln) for t, ln in (("doc-only", lead + ["fz:search-pattern"]), ("guard-only", lead[1:]), ("missing", None))]
        case("allowlist-lead-table-compared", [c for c, _ in got] == [1, 1, 1] and all("MISMATCH" in o for _, o in got), got)

    @cell
    def c26h():
        d = tmp / "c26h"
        d.mkdir()
        (d / "bad.md").write_bytes(b"\xff| **pr-review-toolkit:code-simplifier** | x | x |\n")
        got = []
        for p in (d / "none.md", d, d / "bad.md"):               # 경로 없음 · 폴더 · UTF-8 아닌 파일
            buf = io.StringIO()
            try:
                with contextlib.redirect_stdout(buf):
                    code = check_allowlist(str(p))
            except Exception as e:                  # noqa: BLE001 — 디코딩 실패가 새면 traceback · exit 1(불일치처럼 보인다)
                code = repr(e)
            got.append((code, buf.getvalue().strip()))
        case("allowlist-unreadable-unrun — 표 파일을 읽지 못하면(없음 · 폴더 · UTF-8 아님) exit 2 · `UNRUN: 표를 읽지 못했다` 다",
             all(c == 2 and "UNRUN: 표를 읽지 못했다" in o for c, o in got), got)

    @cell
    def c27():
        s = S("c27")
        s.prompt("조사해줘", "p1")
        case("agent-no-fz-allowed", s.pre("Agent", {"subagent_type": "Explore"}) is None)

    def lesson(s):
        s.post("Write", {"file_path": mem, "content": "fz-plan 교훈 — F-518 재발"})

    def fr_on(tag, **kw):                           # FR 은 FZ_FINDINGS_ROOT 가 있을 때만 돈다 — 막힘 · 면제를 재는 셀은 빈 레지스트리를 준다
        return S(tag, FZ_FINDINGS_ROOT=str(reg_root(tag)), **kw)

    @cell
    def c28():
        s = fr_on("c28")
        s.prompt("분석해줘", "p1")
        lesson(s)
        o = s.stop()
        case("f518-memory-only-lesson-blocked", blocked(o) and "F-518" in o.get("reason", ""), o)

    @cell
    def c29():
        s = fr_on("c29")
        s.prompt("분석해줘", "p1")
        lesson(s)
        s.post("Write", {"file_path": reg, "content": "x"})
        case("stop-registry-written-allowed", s.stop() is None)

    @cell
    def c30():
        s = fr_on("c30")
        s.prompt("분석해줘", "p1")
        lesson(s)
        s.pre("Write", {"file_path": reg, "content": "x"})      # 실패한 쓰기 — PostToolUse 가 오지 않는다(PostToolUseFailure)
        case("stop-registry-write-failed-blocked", blocked(s.stop()))

    @cell
    def c31():
        r = reg_root("c31")
        a, b = S("c31", sid="sa", FZ_FINDINGS_ROOT=str(r)), S("c31", sid="sb", FZ_FINDINGS_ROOT=str(r))
        a.prompt("분석해줘", "p1")
        lesson(a)
        b.prompt("다른 세션", "p1")
        case("stop-other-session-ignored", b.stop() is None)

    @cell
    def c32():
        s = fr_on("c32")
        s.prompt("분석해줘", "p1")
        lesson(s)
        first, second = s.stop(), s.stop()
        case("stop-same-fingerprint-second-passes", blocked(first) and second is None, f"{first} · {second}")

    @cell
    def c33():
        s = fr_on("c33")
        s.prompt("분석해줘", "p1")
        lesson(s)
        active = s.stop(active=True)
        case("stop-hook-active-passes", active is None and blocked(s.stop()), active)

    def reg_root(tag):                              # 디스크에 실제로 있는 레지스트리(FZ_FINDINGS_ROOT)
        r = tmp / tag / "fz-findings"
        (r / "entries").mkdir(parents=True)
        return r

    def turn_start(s):
        st = load_state(pathlib.Path(s.env["FZ_RUN_STATE"]) / "fz-guard" / f"{s.sid}.json")
        return (st["turns"].get(s.pid) or {}).get("start")

    @cell
    def c4_script():
        r = reg_root("c4a")
        s = S("c4a", FZ_FINDINGS_ROOT=str(r))
        s.prompt("분석해줘", "p1")
        lesson(s)
        (r / "entries" / "F-601-sample.md").write_text("x\n")   # 스크립트 · Bash 리다이렉트 쓰기 — 쓰기 도구 사건이 없다
        o = s.stop()
        case("c4-fr-script-entry-allowed", o is None, o)

    @cell
    def c4_stale():
        r = reg_root("c4b")
        e = r / "entries" / "F-601-sample.md"
        e.write_text("x\n")
        old = time.time() - 3600
        os.utime(e, (old, old))                     # 턴 시작 전부터 있던 항목
        s = S("c4b", FZ_FINDINGS_ROOT=str(r))
        s.prompt("분석해줘", "p1")
        lesson(s)
        o = s.stop()
        case("c4-fr-stale-entry-blocked", blocked(o), o)

    @cell
    def c4_name():
        r = reg_root("c4c")
        s = S("c4c", FZ_FINDINGS_ROOT=str(r))
        s.prompt("분석해줘", "p1")
        lesson(s)
        (r / "entries" / "README.md").write_text("x\n")   # 항목 이름(F-NNN….md)이 아닌 파일은 기록이 아니다
        o = s.stop()
        case("c4-fr-fresh-non-entry-blocked", blocked(o), o)

    @cell
    def c4_slack():
        r = reg_root("c4d")
        s = S("c4d", FZ_FINDINGS_ROOT=str(r))
        s.prompt("분석해줘", "p1")
        lesson(s)
        e = r / "entries" / "F-601-sample.md"
        e.write_text("x\n")
        t0 = turn_start(s)
        os.utime(e, (t0 - 0.5, t0 - 0.5))           # 초 단위로 잘린 파일 시각 — 턴 시작과 같은 초에 쓴 항목
        o = s.stop()
        case("c4-fr-same-second-entry-allowed", o is None, f"{o} start={t0}")

    @cell
    def c4_root():
        s = S("c4e")                                # FZ_FINDINGS_ROOT 없음 — 레지스트리를 가진 머신이 아니다(FR 꺼짐)
        s.prompt("분석해줘", "p1")
        lesson(s)
        o = s.stop()
        case("c4-fr-root-unknown-off", o is None and not s.err, f"{o} {s.err!r}")

    @cell
    def fr_off():
        got = []
        for tag, root in (("fro-none", None), ("fro-empty", ""), ("fro-on", "on")):
            s = fr_on(tag) if root == "on" else S(tag, **({} if root is None else {"FZ_FINDINGS_ROOT": root}))
            s.prompt("분석해줘", "p1")
            lesson(s)
            got.append(s.stop())
        case("fr-off-without-findings-root — FZ_FINDINGS_ROOT 가 없거나 비면 FR 은 막지도 경고하지도 않는다 · 같은 턴에 루트를 주면 막는다(대조)",
             got[0] is None and got[1] is None and blocked(got[2]) and "F-518" in got[2].get("reason", ""), got)

    @cell
    def c4_noentries():
        s = S("c4i", FZ_FINDINGS_ROOT=str(tmp / "c4i" / "no-such-registry"))   # 루트는 있으나 entries/ 가 디스크에 없다
        s.prompt("분석해줘", "p1")
        lesson(s)
        o = s.stop()
        case("c4-fr-entries-missing-blocked", blocked(o) and not s.err, f"{o} {s.err!r}")

    @cell
    def c4_nostart():
        r = reg_root("c4f")
        s = S("c4f", FZ_FINDINGS_ROOT=str(r))
        s.pid = "p9"                                # UserPromptSubmit 을 못 본 prompt — 턴 시작을 모른다
        lesson(s)
        (r / "entries" / "F-601-sample.md").write_text("x\n")
        o = s.stop()
        case("c4-fr-turn-start-unknown-blocked", blocked(o) and not s.err, f"{o} {s.err!r}")

    @cell
    def c4_other():
        r = reg_root("c4g")
        a, b = S("c4g", sid="sa", FZ_FINDINGS_ROOT=str(r)), S("c4g", sid="sb", FZ_FINDINGS_ROOT=str(r))
        a.prompt("분석해줘", "p1")
        lesson(a)
        b.prompt("다른 세션", "p1")
        e = r / "entries" / "F-602-other.md"
        e.write_text("x\n")
        b.post("Write", {"file_path": str(e), "content": "x"})
        o = a.stop()                                # ponytail: 다른 세션이 같은 때 쓴 항목도 이 턴 기록으로 센다(받아들인 거짓 통과)
        case("c4-fr-other-session-entry-allowed", o is None and b.stop() is None, o)

    @cell
    def c4_cap():
        r = reg_root("c4h")
        (r / "entries" / "F-601-sample.md").write_text("x\n")
        env, since = {"FZ_FINDINGS_ROOT": str(r)}, time.time() - 60
        case("c4-fr-scan-capped", entry_since(env, since) and not entry_since(env, since, limit=0))

    @cell
    def c4_root_direct():                           # 직접 부를 때의 방어 — 루트를 모르면 예외 없이 '기록 없음'(막는 쪽 답)
        try:
            got = entry_since({}, time.time() - 60)
        except Exception as e:                      # noqa: BLE001 — 방어가 빠지면 TypeError 가 난다 · 셀 이름으로 FAIL
            got = e
        case("c4-fr-root-unknown-blocked", got is False, got)

    @cell
    def fr_broken_entry():
        r = reg_root("frb")
        for name in ("F-001-a.md", "F-002-b.md"):
            (r / "entries" / name).symlink_to(r / "gone" / name)   # 깨진 링크 — 시각을 읽으면 OSError 다
        s = S("frb", FZ_FINDINGS_ROOT=str(r))
        s.prompt("분석해줘", "p1")
        lesson(s)
        (r / "entries" / "F-900-fresh.md").write_text("x\n")
        o = s.stop()
        case("fr-unreadable-entry-skipped-fresh-entry-allowed", o is None and not s.err, f"{o} {s.err!r}")

    @cell
    def c34():
        s = S("c34")
        s.pid = "p9"                                # UserPromptSubmit 이 기록되지 않은 prompt(설치 전 시작)
        o = s.pre("Write", W)
        case("state-incomplete-warn-not-deny", kind(o) is None and warned(o, WARN_INCOMPLETE), o)

    @cell
    def c35():
        d = state_dir({"HOME": str(tmp / "c35" / "home")})
        bad = PLUGIN_ROOT / ".state-probe"
        out, err = run(json.dumps({"session_id": "s1", "hook_event_name": "Stop"}), {"FZ_RUN_STATE": str(bad), "PATH": "/usr/bin"})
        case("state-outside-plugin-dir", not inside_plugin(d) and out == "" and "플러그인 안" in err and not bad.exists(), err)

    @cell
    def c36():
        a, b = fz("c36", sid="sa"), S("c36", sid="sb")
        b.prompt("평범한 요청", "p1")
        files = sorted(p.name for p in (tmp / "c36" / "runs" / "fz-guard").glob("*.json"))
        case("state-parallel-sessions-isolated", kind(a.pre("Write", W)) == "deny" and b.pre("Write", W) is None and files == ["sa.json", "sb.json"], files)

    @cell
    def c37():
        d = tmp / "c37"
        d.mkdir()
        p = d / "s.json"
        save_state(p, fresh())
        before = p.read_text(encoding="utf-8")
        try:
            save_state(p, {"x": object()})          # 직렬화 도중 실패 — 옛 상태가 남고 임시 파일이 없어야 한다
            raised = False
        except TypeError:
            raised = True
        case("state-write-interrupted-atomic", raised and p.read_text(encoding="utf-8") == before and not list(d.glob("*.tmp")), list(d.iterdir()))

    @cell
    def c38():
        s = fz("c38")                               # transcript 에는 이 /fz 도 승인도 없다(비동기 기록 지연)
        answered(s, "light")
        case("transcript-lag-no-false-deny", s.pre("Write", W) is None and s.stop() is None)

    @cell
    def c39():
        s = fz("c39", FZ_GUARD_DISABLE="P4")
        off_all = S("c39b", FZ_GUARD_DISABLE="all")
        off_all.prompt("/fz x", "p1")
        case("disable-env-passes", s.pre("Write", W) is None and off_all.pre("Write", W) is None
             and not (tmp / "c39b" / "runs" / "fz-guard").exists())

    @cell
    def c40():
        s = fz("c40")
        before = kind(s.pre("Write", W))
        flag = tmp / "c40" / "runs" / "fz-guard" / "disable"
        flag.write_text("P4\n", encoding="utf-8")
        during = s.pre("Write", W)
        flag.unlink()
        case("disable-file-flag-passes", before == "deny" and during is None and kind(s.pre("Write", W)) == "deny", during)

    @cell
    def c41():
        e = env_for("c41")
        got = [run(x, e) for x in ("not json", "[]", json.dumps({"hook_event_name": "PreToolUse", "tool_name": "Write"}))]
        case("malformed-input-fail-open", all(o == "" and err.startswith("fz-guard diag:") for o, err in got), got)

    @cell
    def c42():
        o = fz("c42", transcript=tmp / "없다.jsonl").pre("Write", W)
        case("transcript-missing-fail-open", kind(o) is None, o)

    @cell
    def c43():
        blocker = tmp / "c43-file"
        blocker.write_text("x", encoding="utf-8")
        s = S("c43")
        s.env["FZ_RUN_STATE"] = str(blocker)        # 파일 아래에 폴더를 만들 수 없다
        s.prompt("/fz x", "p1")
        o = s.pre("Write", W)
        case("state-write-failure-fail-open", o is None and s.err.startswith("fz-guard diag:"), s.err)

    @cell
    def c44():
        d = tmp / "c44"
        d.mkdir()
        marker = b'{"type": "attachment", "entrypoint": "cli"}\n'
        late_bytes, late_lines = d / "late-bytes.jsonl", d / "late-lines.jsonl"   # 캡 너머에만 entrypoint — 하드 캡이면 unknown 이다
        late_bytes.write_bytes(b'{"type": "x", "pad": "' + b"y" * (PREFIX_BYTES + 1000) + b'"}\n' + marker)   # 바이트 캡
        late_lines.write_bytes(b'{"type": "x"}\n' * (PREFIX_LINES + 50) + marker)                          # 줄 캡
        make_synthetic(20 << 20, str(d / "big.jsonl"), True)
        t = time.perf_counter()
        modes = [session_mode(str(d / "big.jsonl")), session_mode(str(late_bytes)), session_mode(str(late_lines))]
        ms = (time.perf_counter() - t) * 1000
        case("large-transcript-prefilter", modes == ["interactive", "unknown", "unknown"] and ms < 2000, f"{modes} {ms:.0f}ms")

    for n, (text, tag) in enumerate((("/fz-code light 구현", "p4-direct-fz-code-no-window"), ("/fz:fz-plan 계획", "p4-direct-fz-plan-no-window"),
                                     ("/fz-review full", "p4-direct-fz-review-no-window"))):
        def direct(text=text, tag=tag, n=n):
            s = S(f"d{n}")
            s.prompt(text, "p1")
            # fz-review 턴의 GPT 누락은 GP(F-094)가 따로 본다 — 이 셀은 P4 창만 잰다
            case(tag, s.pre("Write", W) is None and s.stop(msg="[외부: GPT] 확인") is None)
        cells.append(direct)

    @cell
    def c48():
        s = S("c48")
        s.prompt("구현해줘", "p1")
        s.pre("Skill", {"skill": "fz:fz-code"})
        s.post("Skill", {"skill": "fz:fz-code"})
        case("p4-skill-fz-code-no-window", s.pre("Write", W) is None)

    @cell
    def c49():
        e = env_for("c49")
        base = {"session_id": "s1", "prompt_id": "p1", "transcript_path": str(t_cli), "hook_event_name": "PostToolUse", "tool_name": "Write"}
        run(json.dumps(dict(base, hook_event_name="UserPromptSubmit", prompt="분석")), e)
        procs = [subprocess.Popen([sys.executable, str(pathlib.Path(__file__).resolve())], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                  stderr=subprocess.PIPE, env=e, text=True) for _ in range(8)]
        for i, p in enumerate(procs):
            p.stdin.write(json.dumps(dict(base, tool_input={"file_path": f"/srv/demo/f{i}.swift", "content": "x"}, tool_response={})))
            p.stdin.close()
        for p in procs:
            p.wait(timeout=30)
        st = load_state(pathlib.Path(e["FZ_RUN_STATE"]) / "fz-guard" / "s1.json")
        got = sorted((st["turns"].get("p1") or {}).get("writes", []))
        case("state-concurrent-posttooluse-union", got == sorted(f"/srv/demo/f{i}.swift" for i in range(8)), got)

    @cell
    def c50():
        s = fz("c50")
        sdir = pathlib.Path(s.env["FZ_RUN_STATE"]) / "fz-guard"
        fd = os.open(str(sdir / "s1.lock"), os.O_RDWR | os.O_CREAT, 0o600)
        fcntl.flock(fd, fcntl.LOCK_EX)
        try:
            e = dict(s.env, FZ_GUARD_LOCK_TIMEOUT="0.3")
            t = time.perf_counter()
            p = subprocess.run([sys.executable, str(pathlib.Path(__file__).resolve())], input=json.dumps(
                {"session_id": "s1", "prompt_id": "p1", "transcript_path": str(t_cli), "hook_event_name": "PreToolUse", "tool_name": "Write",
                 "tool_input": W}), capture_output=True, text=True, env=e, timeout=30)
            ms = (time.perf_counter() - t) * 1000
        finally:
            os.close(fd)
        case("state-lock-timeout-fail-open", p.returncode == 0 and p.stdout == "" and "잠금" in p.stderr and ms < 5000, f"{p.returncode} {p.stderr} {ms:.0f}ms")

    @cell
    def c51():
        s = fz("c51")
        answered(s, "light")
        case("p4-approval-object-response", s.pre("Write", W) is None)

    @cell
    def c52():
        s = fz("c52")
        answered(s, "full (Recommended)", as_text=True)
        case("p4-approval-string-response", s.pre("Write", W) is None)

    @cell
    def c53():
        s = S("c53")
        s.prompt("/fz-code light", "p1")
        o = s.pre("Agent", {"subagent_type": "general-purpose"})
        case("agent-adhoc-in-direct-skill-warned", kind(o) is None and warned(o, "fz-guard AG"), o)

    @cell
    def c54():
        s = fz("c54")
        first = s.stop()                           # 승인 없이 /fz 턴을 끝냈다 → 1회 block
        s.prompt("a.swift 오타만 고쳐줘", "p2")
        edit = s.pre("Edit", {"file_path": "/srv/demo/a.swift", "old_string": "a", "new_string": "b"})
        second = s.stop()
        s.prompt("/fz-code light 이어서", "p3")
        direct = s.pre("Write", W)
        case("p4-window-scoped-to-opening-prompt", blocked(first) and edit is None and second is None and direct is None,
             f"{first} · {edit} · {second} · {direct}")

    @cell
    def c55():
        auto = fz("c55", FZ_AUTONOMY="autonomous").pre("Agent", {"subagent_type": "general-purpose"})
        h = S("c55h", transcript=t_sdk)
        h.prompt("/fz 계획", "p1")
        head = h.pre("Agent", {"subagent_type": "general-purpose"})
        u = S("c55u", transcript=t_none)
        u.prompt("/fz 계획", "p1")
        unk = u.pre("Agent", {"subagent_type": "general-purpose"})
        case("agent-adhoc-autonomous-headless-no-ask", auto is None and head is None and kind(unk) is None and warned(unk, WARN_UNDECIDED),
             f"{auto} · {head} · {unk}")

    @cell
    def c56():
        h = fr_on("c56", transcript=t_sdk)
        h.prompt("분석해줘", "p1")
        lesson(h)
        a = fr_on("c56a", FZ_AUTONOMY="autonomous")
        a.prompt("분석해줘", "p1")
        lesson(a)
        case("stop-memory-only-headless-autonomous-not-blocked", h.stop() is None and a.stop() is None)

    @cell
    def c57():
        s = fz("c57", FZ_AUTONOMY=" Autonomous ")
        case("p4-autonomy-value-normalized", s.pre("Write", W) is None and s.stop() is None)

    @cell
    def c58():
        s = fz("c58")
        sneak = s.pre("Write", {"file_path": "/srv/data/fz-findings/entries/../../src/a.js", "content": "x"})
        case("p4-registry-traversal-denied", kind(sneak) == "deny" and s.pre("Write", {"file_path": reg, "content": "x"}) is None, sneak)

    @cell
    def c59():
        s = fz("c59", FZ_GUARD_DISABLE="1")
        o = s.pre("Write", W)
        case("kill-unknown-value-disables-all", o is None and "모른다" in s.err, f"{o} · {s.err}")

    @cell
    def c60():
        s = fz("c60")
        flag = pathlib.Path(s.env["FZ_RUN_STATE"]) / "fz-guard" / "disable"
        flag.write_bytes(b"\xff\xfe")
        bad, bad_err = s.pre("Write", W), s.err
        flag.write_text("all\n")
        os.chmod(flag, 0)
        unread, unread_err = s.pre("Write", W), s.err
        os.chmod(flag, 0o600)
        flag.unlink()
        back = s.pre("Write", W)
        case("kill-flag-unreadable-disables-all", bad is None and unread is None and "읽지 못했다" in bad_err + unread_err
             and bad_err and unread_err and kind(back) == "deny", f"{bad} {bad_err} · {unread} {unread_err} · {back}")

    @cell
    def c61():
        out, err = run(json.dumps({"session_id": "s1", "prompt_id": "p1", "hook_event_name": "PreToolUse", "tool_name": "Write",
                                   "tool_input": W}), {"FZ_RUN_STATE": "~fz-guard-no-such-user-xyz/x", "PATH": "/usr/bin:/bin"})
        case("state-dir-error-fail-open", out == "" and err.startswith("fz-guard diag:"), f"{out!r} {err!r}")

    @cell
    def c62():
        s = S("c62")
        sdir = pathlib.Path(s.env["FZ_RUN_STATE"]) / "fz-guard"
        sdir.mkdir(parents=True)
        (sdir / "s1.json").write_text('{"schema": 1}')
        s.prompt("/fz 계획 세워줘", "p1")
        case("state-missing-keys-recovers", kind(s.pre("Write", W)) == "deny")

    @cell
    def c63():
        s = S("c63")
        s.pid = "p9"                                # UserPromptSubmit 이 기록되지 않은 prompt — Skill fz 만 창을 연다
        s.pre("Skill", {"skill": "fz:fz"})
        s.post("Skill", {"skill": "fz:fz"})
        o = s.pre("Write", W)
        st = s.stop()
        case("stop-incomplete-start-not-blocked", kind(o) is None and warned(o, WARN_INCOMPLETE) and not blocked(st), f"{o} · {st}")

    @cell
    def c64():
        # F-708 — fz 턴이 PR 코멘트를 읽고 레지스트리 쓰기도 'finding 해당 없음' 줄도 없이 끝나면 1회 막는다
        def pr_turn(tag, sid="s1", fz=True, how="bash"):
            s = fr_on(tag, sid=sid)
            s.prompt("코멘트 봐줘", "p1")
            if fz:
                s.pre("Skill", {"skill": "fz:fz-fix"})
            if how == "bash":
                s.pre("Bash", {"command": "gh api repos/o/r/pulls/12/comments --paginate"})
            else:
                s.pre("mcp__github__get_pull_request_reviews", {"pull_number": 12})
            return s
        bash, mcp = pr_turn("c64a").stop(), pr_turn("c64b", how="mcp").stop()
        said = pr_turn("c64c").stop(msg="판정 끝. finding 해당 없음 — 코멘트 6건 모두 표기 취향")
        w = pr_turn("c64d")
        w.post("Write", {"file_path": reg, "content": "x"})
        wrote = w.stop()
        plain = pr_turn("c64e", fz=False).stop()
        again = pr_turn("c64f")
        first, second = again.stop(), again.stop()
        case("f708-pr-comments-without-registry-blocked — fz 턴의 PR 코멘트 읽기(gh api · GitHub MCP)는 기록 · 해당 없음 줄이 없으면 1회 막는다",
             blocked(bash) and "F-708" in bash.get("reason", "") and blocked(mcp) and said is None and wrote is None
             and plain is None and blocked(first) and not blocked(second), f"{bash} · {mcp} · {said} · {wrote} · {plain} · {second}")
        # (세션, PR) 마다 한 번 — 같은 PR 을 다음 턴에 다시 읽으면 묻지 않고 다른 PR 이면 다시 묻는다 · 피어 리뷰 턴은 면제(F-643 표가 잰다)
        r = pr_turn("c64g")
        r.stop()
        r.prompt("또 봐줘", "p2")
        r.pre("Bash", {"command": "gh api repos/o/r/pulls/12/reviews"})
        same = r.stop()
        r.prompt("다른 PR", "p3")
        r.pre("Bash", {"command": "gh pr view 34 --comments"})
        other = r.stop()
        pr = fr_on("c64h")
        pr.prompt("<command-name>/fz:fz-peer-review</command-name>\n<command-args>12</command-args>", "p1")
        pr.pre("Bash", {"command": "gh api repos/o/r/pulls/12/comments"})
        peer = pr.stop()
        # 명령 자리의 gh 만 읽기다 — echo · grep 인자 · heredoc 본문의 언급은 읽기가 아니다(GPT 리뷰 P2)
        mention = pr_turn("c64i")
        mention.prompt("문서 봐줘", "p2")
        for c in ('echo "gh pr view 12 --comments"', "grep -n 'gh api repos/o/r/pulls/12/comments' notes.md",
                  "cat <<'EOF'\ngh api repos/o/r/pulls/77/reviews\nEOF"):
            mention.pre("Bash", {"command": c})
        quiet = mention.stop()
        forms = [pr_comment_reads(c) for c in ("gh -R o/r pr view 34 --comments", "gh api repos/o/r/issues/5/comments --paginate | jq .",
                                               'echo "gh pr view 12 --comments"', "gh pr view 9 --json title",
                                               "gh api --paginate repos/o/r/pulls/12/comments", "gh pr view 7 --json comments,reviews",
                                               "gh api repos/o/r/pulls/123/reviews -X POST --input payload.json",
                                               "gh api repos/o/r/pulls/123/comments -f body=x")]
        # /fz 가 Read 로 도는 피어 리뷰 턴도 면제(리뷰 M4)
        via = pr_turn("c64j")
        via.prompt("팀원 PR 봐줘", "p2")
        via.post("Read", {"file_path": "/x/plugins/fz/skills/fz-peer-review/SKILL.md"}, {"type": "text"})
        via.pre("Bash", {"command": "gh api repos/o/r/pulls/99/comments"})
        via_stop = via.stop()
        via.prompt("이어서 해줘", "p3")             # 같은 PR 을 다음 턴에 다시 읽어도 묻지 않는다 · 다른 PR 은 묻는다
        via.pre("Bash", {"command": "gh api repos/o/r/pulls/99/reviews"})
        via_next = via.stop()
        via.prompt("내 PR 도", "p4")
        via.pre("Bash", {"command": "gh api repos/o/r/pulls/5/comments"})
        via_other = via.stop()
        nx = fr_on("c64k")                         # 피어 리뷰 명령의 PR 을 다음 턴에 처음 읽어도 묻지 않는다
        nx.prompt("<command-name>/fz:fz-peer-review</command-name>\n<command-args>1234 light</command-args>", "p1")
        nx.stop()
        nx.prompt("진행해줘", "p2")
        nx.pre("Bash", {"command": "gh api repos/o/r/pulls/1234/comments"})
        nx_later = nx.stop()
        case("f708-command-position-only — 명령 자리 gh 만 PR 읽기 · 언급 · 게시(POST · 필드)는 아니다 · api 앞 옵션 · --json comments 도 읽기 · "
             "/fz 경유 피어 리뷰 Read 면제",
             quiet is None and forms == [["34"], ["5"], None, None, ["12"], ["7"], None, None] and via_stop is None
             and via_next is None and blocked(via_other) and nx_later is None,
             f"{quiet} · {forms} · {via_stop} · {via_next} · {via_other} · {nx_later}")
        hooks = json.loads((PLUGIN_ROOT / "hooks" / "hooks.json").read_text(encoding="utf-8"))["hooks"]
        rx = [re.compile(h["matcher"]) for h in hooks.get("PreToolUse", []) if h.get("matcher")]
        routed = all(any(x.search(n) for x in rx) for n in ("mcp__github__get_pull_request_comments", "mcp__plugin_github_github__get_pull_request_reviews"))
        case("f708-once-per-pr-peer-exempt-mcp-routed — 같은 PR 재읽기는 통과 · 다른 PR 은 다시 막음 · 피어 리뷰 턴 면제 · hooks.json 이 MCP 이름을 들여보낸다",
             same is None and blocked(other) and peer is None and routed, f"{same} · {other} · {peer} · {[x.pattern[:80] for x in rx]}")

    @cell
    def wf_off():
        # F-1233 — 작업 폴더의 상태 기록(evidence/tools.md 첫 줄)이 Serena 미사용이면 끔 신호 없는 Workflow 를 띄우기 전에 막는다(run 의 잠금 앞 · P4 앞)
        base = tmp / "wf-off"
        off_wd, on_wd, bare_wd = base / "off", base / "on", base / "bare"
        for d in (off_wd / "evidence", on_wd / "evidence", bare_wd):
            d.mkdir(parents=True)
        (off_wd / "evidence" / "tools.md").write_text("[Serena 미사용 — 합성]\n", encoding="utf-8")
        (on_wd / "evidence" / "tools.md").write_text("[Serena 활성 — 합성]\n[Serena 미사용 — 앞 기록]\n", encoding="utf-8")   # 첫 줄만 본다
        ctx_plain, ctx_off = off_wd / "ctx.md", off_wd / "ctx-off.md"
        ctx_plain.write_text("ctx\n", encoding="utf-8")
        ctx_off.write_text("ctx\n[symbol tools: off — 합성]\n", encoding="utf-8")
        line = "[symbol tools: off — 합성]"
        full = {"mode": "full", "contextPath": str(ctx_plain)}
        sp = str(off_wd / "swarm.js")

        def wf(tag, script, args, opener="구현해줘", **extra):
            s = S(tag, **extra)
            s.prompt(opener, "p1")
            return s.pre("Workflow", {"scriptPath": script, "args": args})

        def why(o):
            return ((o or {}).get("hookSpecificOutput") or {}).get("permissionDecisionReason") or ""

        o = wf("wfd", sp, full)
        no_ctx = wf("wfd2", sp, {"mode": "full"})
        in_p4 = wf("wfd3", sp, full, opener="/fz 계획 세워줘")                              # /fz 창 안 승인 전 — P4 보다 먼저 WF 사유
        no_state = wf("wfd5", sp, full, FZ_RUN_STATE=str(PLUGIN_ROOT / "tests" / "wf-off-no-state"))   # 상태 폴더가 플러그인 안(잠금 경로는 쓰지 않고 통과) — 잠금 앞 판정이라 그대로 deny
        key_off = wf("wfd4", sp, full, opener="/fz 계획 세워줘", FZ_GUARD_DISABLE="WF")     # WF 만 끄면 P4 는 그대로 돈다(모르는 값 = 전부 끔이 아니다)
        case("wf-off-deny — 상태 기록 첫 줄이 Serena 미사용인데 args · contextPath 파일 어디에도 끔 줄이 없으면 deny · contextPath 없는 호출도 deny · "
             "사유 = 붙일 자리 · 줄 꼴 · 규칙 출처(경로 · 기록 값을 찍지 않는다) · 잠금 앞 판정(/fz 창 안에서는 P4 보다 먼저 · 상태 폴더를 못 써도 deny) · "
             "끄기 키 WF 는 이 규칙만 끈다",
             kind(o) == "deny" and why(o).startswith("fz-guard WF") and "[symbol tools: off" in why(o) and "contextPath" in why(o)
             and "modules/tool-status.md" in why(o) and not any(x in why(o) for x in ("fz-guard-test-", "wf-off", "합성"))
             and kind(no_ctx) == "deny" and kind(in_p4) == "deny" and why(in_p4).startswith("fz-guard WF")
             and kind(no_state) == "deny" and why(no_state).startswith("fz-guard WF")
             and kind(key_off) == "deny" and why(key_off).startswith("fz-guard P4"),
             f"{o} · {no_ctx} · {in_p4} · {no_state} · {key_off}")
        ctx_pass = wf("wfc", sp, {"mode": "full", "contextPath": str(ctx_off)})
        case("wf-off-context-pass — contextPath 파일 끝에 끔 줄이 있으면 deny 아님", kind(ctx_pass) != "deny", ctx_pass)
        args_pass = [wf("wfa", sp, f"과제 본문\n{line}"), wf("wfa2", sp, {"prompt": f"과제 본문\n{line}", "contextPath": str(ctx_plain)})]
        case("wf-off-args-pass — 프롬프트 인자 끝에 끔 줄이 있으면(문자열 args — swarm 꼴 · args 안 글자) deny 아님",
             all(kind(x) != "deny" for x in args_pass), args_pass)
        active = wf("wfo", str(on_wd / "swarm.js"), full)    # 맥락 파일에 끔 줄이 없다 — 통과 사유는 기록뿐
        case("wf-off-active-pass — 상태 기록 첫 줄이 Serena 미사용이 아니면 deny 아님(둘째 줄의 옛 기록은 보지 않는다)", kind(active) != "deny", active)
        named = S("wfn3")
        named.prompt("구현해줘", "p1")
        absent = [wf("wfn", str(bare_wd / "swarm.js"), full), wf("wfn2", "swarm.js", full),
                  named.pre("Workflow", {"name": "swarm", "args": full})]
        case("wf-off-no-record-pass — 작업 폴더에 상태 기록이 없거나 scriptPath 가 상대 경로 · 없음(name 호출)이면 deny 아님",
             all(kind(x) != "deny" for x in absent), absent)
        flag = wf("wff", sp, dict(full, symbolToolsOff=True))
        case("wf-off-flag-no-signal — 읽는 워크플로가 없는 인자(symbolToolsOff)는 끔 신호가 아니다", kind(flag) == "deny", flag)

    # F-1217 — EX: 바깥으로 나가는 입력(웹 가져오기 · 웹 검색 · context7 MCP 두 이름공간)의 홈 꼴 · git 전역 메일은 deny, 비공개 규칙은 ask.
    #   합성 홈은 /Users · /home 마디가 없는 임시 폴더 아래다 — 홈 경로 · 편 홈 · 경로 맥락 계정 판정이 셀마다 한 방어선으로만 맞게(제거 probe)
    ex_base = tmp / "ex"
    ex_home = ex_base / "hx" / "someone"
    ex_phome = ex_base / "hp" / "someone"          # 비공개 규칙 파일을 둔 홈
    for d in (ex_home / ".fz", ex_phome / ".fz"):
        d.mkdir(parents=True)
    (ex_home / ".gitconfig").write_text("[user]\n\temail = Ex.Mail@example.com\n", encoding="utf-8")
    (ex_phome / ".fz" / "private-rules.txt").write_text("\ufeff# 합성 비공개 규칙\n\nXyzzy(Corp)?  \n", encoding="utf-8")
    ex_tools = (("WebFetch", "url", "https://example.com/?q="), ("WebSearch", "query", ""),
                ("mcp__context7__query-docs", "query", ""), ("mcp__plugin_context7_context7__query-docs", "query", ""))

    def ex(tag, tool, ti, home=ex_home, **extra):
        return S(tag, HOME=str(home), **extra).pre(tool, ti)

    def ex_all(tag, value_of, home=ex_home, **extra):
        """네 도구 각각 — 그 도구의 입력 칸에 머리(p) + value_of(머리 없는 값) · 프롬프트 칸은 평범한 글."""
        return [ex(f"{tag}{i}", tool, {k: p + value_of(p), "prompt": "p"}, home, **extra) for i, (tool, k, p) in enumerate(ex_tools)]

    def ex_why(o):
        return ((o or {}).get("hookSpecificOutput") or {}).get("permissionDecisionReason") or ""

    def ex_clean(outs, *values):
        """결정 출력 어디에도 값(홈 · 편 홈 · 계정 · 메일 · 규칙 원문)이 없다 — 대소문자 무시. 값 자체는 찍지 않는다."""
        blob = json.dumps(outs, ensure_ascii=False).lower()
        return not any(v and v.lower() in blob for v in values)

    def ex_secrets():
        h = str(ex_home)
        return (h, os.path.realpath(h), h.replace("/", "-"), "someone", "ex.mail@example.com", "xyzzy")

    @cell
    def ex_home_deny():
        import pwd
        h, real = str(ex_home), os.path.realpath(str(ex_home))
        pw_home = pwd.getpwuid(os.getuid()).pw_dir   # `~` 가 기대는 계정 DB 홈 — 값은 찍지 않는다
        four = ex_all("exh", lambda p: h + "/x")                            # $HOME 꼴 · 네 도구
        forms = [ex("exr", "WebSearch", {"query": real + "/notes"}),        # 실경로 꼴(/var ↔ /private/var)
                 ex("exu", "WebSearch", {"query": h.upper() + "/X"}),       # 대소문자 무시
                 ex("exn", "WebFetch", {"url": "https://example.com/", "prompt": "p", "extra": {"list": ["a", {"deep": h + "/n"}]}}),   # 중첩 입력
                 ex("exn2", "mcp__context7__query-docs", {"libraryId": "/org/lib", "query": "q", "meta": [real]})]
        tilde = [ex("ext", "WebSearch", {"query": pw_home + "/x"})] if pw_home.rstrip("/").count("/") >= 2 else []
        case("ex-home-deny — 네 도구 입력의 홈 경로($HOME 꼴) · 실경로 꼴 · `~`(계정 DB 홈) 꼴 · 대문자 꼴 · 중첩 값은 deny · 사유는 종류 · 개수뿐(값 없음)",
             all(kind(o) == "deny" and ex_why(o).startswith("fz-guard EX") for o in four + forms + tilde)
             and ex_clean(four + forms + tilde, *ex_secrets(), pw_home), [kind(o) for o in four + forms + tilde])

    @cell
    def ex_encoded_deny():
        h = str(ex_home)
        sp_home = ex_base / "h s" / "someone"                               # 공백 든 홈 — 쿼리 `+` 꼴
        sp_home.mkdir(parents=True)
        four = ex_all("exe", lambda p: h.replace("/", "%2F") + "%2Fx")    # `/` → `%2F`(게이트 CHECK 꼴)
        more = [ex("exe5", "WebFetch", {"url": "https://example.com/?q=" + urllib.parse.quote(h + "/x", safe="").replace("%2F", "%2f"), "prompt": "p"}),
                ex("exe6", "WebSearch", {"query": h.replace("/", "%252F")}),                                   # 두 겹 인코딩
                ex("exe7", "WebFetch", {"url": "https://example.com/?q=" + urllib.parse.quote_plus(str(sp_home) + "/x"), "prompt": "p"}, sp_home)]
        case("ex-encoded-deny — %-인코딩(대 · 소문자 hex) · 두 겹 인코딩 · 쿼리 `+`(공백) 꼴의 홈 경로도 deny · 사유에 값 없음",
             all(kind(o) == "deny" for o in four + more) and ex_clean(four + more, *ex_secrets(), str(sp_home), h.replace("/", "%2F")),
             [kind(o) for o in four + more])

    @cell
    def ex_slug_deny():
        h, real = str(ex_home), os.path.realpath(str(ex_home))
        got = [ex("exs", "WebSearch", {"query": "projects " + h.replace("/", "-") + "-proj"}),
               ex("exs2", "mcp__plugin_context7_context7__query-docs", {"query": "q", "topic": [real.replace("/", "-")]}),
               ex("exs3", "WebFetch", {"url": "https://example.com/?q=" + re.sub(r"[^A-Za-z0-9]", "-", h), "prompt": "p"})]
        near = ex("exs4", "WebSearch", {"query": h.replace("/", "-") + "zz"})   # 다른 이름(뒤에 글자가 붙음) — 통과
        case("ex-slug-deny — 홈 경로를 `-` 로 편 꼴(실경로 · 영숫자 밖 글자 꼴 포함)은 deny · 뒤에 글자가 붙은 다른 이름은 통과",
             all(kind(o) == "deny" for o in got) and kind(near) != "deny" and ex_clean(got, *ex_secrets()), [kind(o) for o in got + [near]])

    @cell
    def ex_account_path():
        got = [ex("exa", "WebSearch", {"query": "see /Users/someone/notes"}), ex("exa2", "WebSearch", {"query": "dir -home-someone-proj"}),
               ex("exa3", "WebFetch", {"url": "https://example.com/?q=/HOME/SOMEONE", "prompt": "p"}),
               ex("exa4", "WebSearch", {"query": "/USERS/someone/k"})]   # `s` 로 시작하는 계정 · 대문자 루트(대소문자 무시 플래그 함정 — 긴 s · 켈빈 기호 접기)
        word = [ex("exw", "WebSearch", {"query": "someone tips"}), ex("exw2", "WebSearch", {"query": "/Users/you/x -home-you-y"})]
        case("ex-account-path — 경로 맥락(`/Users/<계정>` · `-home-<계정>` · 대문자)의 계정 낱말은 deny · 경로 밖 계정 낱말 · 다른 계정은 통과",
             all(kind(o) == "deny" for o in got) and all(kind(o) is None for o in word) and ex_clean(got, *ex_secrets()),
             [kind(o) for o in got + word])

    @cell
    def ex_mail_deny():
        got = [ex("exm", "WebSearch", {"query": "contact ex.mail@example.com"}), ex("exm2", "WebSearch", {"query": "EX.MAIL@EXAMPLE.COM"}),
               ex("exm3", "mcp__context7__query-docs", {"query": "q", "notes": {"by": "Ex.Mail@example.com"}})]
        other = [ex("exo", "WebSearch", {"query": "other@example.com"}), ex("exo2", "WebSearch", {"query": "xex.mail@example.com"})]
        case("ex-mail-deny — git 전역 메일(대소문자 무시 · 중첩 값)은 deny · 다른 메일 · 앞에 글자가 붙은 메일은 통과 · 사유에 값 없음",
             all(kind(o) == "deny" for o in got) and all(kind(o) is None for o in other) and ex_clean(got, *ex_secrets()),
             [kind(o) for o in got + other])

    @cell
    def ex_mail_unread():
        slow, none, broken = ex_base / "slow", ex_base / "none", ex_base / "hg" / "someone"
        for d in (slow, none, broken):
            d.mkdir(parents=True)
        (slow / "git").write_text("#!/bin/sh\nexec sleep 9\n", encoding="utf-8")
        (slow / "git").chmod(0o755)
        (broken / ".gitconfig").write_text("[user\n", encoding="utf-8")
        said = lambda o: "git 전역 메일" in (o or {}).get("systemMessage", "")
        q = {"query": "ask other@example.com"}
        with mock.patch.dict(globals(), EX_GIT_TIMEOUT=0.3):
            o = ex("exg", "WebSearch", q, PATH=f"{slow}:/bin:/usr/bin")
            deny = ex("exg1", "WebSearch", {"query": f"{ex_home}/x a@example.com"}, PATH=f"{slow}:/bin:/usr/bin")
        case("f1434-slow-git-said — git 이 제때 답하지 않으면 메일을 못 읽었다고 알리고 지나간다(F-1434)", said(o) and kind(o) is None, o)
        got = [ex("exg2", "WebSearch", q, PATH=str(none)), ex("exg3", "WebSearch", q, broken)]
        case("f1434-missing-git-said — git 이 없거나 설정이 깨졌으면 알리고 지나간다 · 까닭에 값 · 경로가 없다", all(said(o) and kind(o) is None for o in got) and ex_clean(got, str(broken), str(none)), got)
        got = [ex("exg4", "WebSearch", q, ex_phome), ex("exg5", "WebSearch", {"query": "plain"}, PATH=str(none)), ex("exg6", "WebSearch", q)]
        case("f1434-no-mail-set-quiet — 설정에 메일이 없는 것 · 입력에 메일이 없어 git 을 부르지 않은 것 · 다른 메일은 알리지 않는다", got == [None] * 3, got)
        ask = ex("exg7", "WebSearch", {"query": "XyzzyCorp a@example.com"}, ex_phome, PATH=str(none))
        case("f1434-warning-keeps-deny — 알림이 붙어도 막기 · 묻기는 그대로다", said(deny) and kind(deny) == "deny" and said(ask) and kind(ask) == "ask", (deny, ask))

    @cell
    def ex_plain_pass():
        plain = ex_all("exp", lambda p: "plain words") + ex_all("exq", lambda p: "plain words", home=ex_phome)
        named = S("exp9", HOME=str(ex_home)).pre("WebFetchX", {"url": "https://example.com/?q=" + str(ex_home)})   # EX 밖 이름은 EX 가 보지 않는다
        case("ex-plain-pass — 같은 꼴의 평범한 입력은 네 도구 모두 결정 없음(규칙 파일이 있어도) · EX 밖 도구 이름은 판정하지 않는다",
             all(o is None for o in plain) and kind(named) != "deny" and not egress_tool("WebFetchX"), [kind(o) for o in plain] + [named])

    @cell
    def ex_private_ask():
        rule_env = ex_base / "env-rules.txt"
        rule_env.write_text("Plugh\n", encoding="utf-8")
        ask = [ex("exk", "WebSearch", {"query": "XyzzyCorp roadmap"}, ex_phome),
               ex("exk2", "mcp__context7__query-docs", {"query": "q", "deep": ["Xyzzy"]}, ex_phome),
               ex("exk3", "WebFetch", {"url": "https://example.com/?q=Plugh", "prompt": "p"}, ex_home, FZ_NEUTRALIZE_RULES=str(rule_env)),
               ex("exk4", "WebSearch", {"query": "Plugh"}, ex_home, FZ_NEUTRALIZE_RULES="~/../../env-rules.txt")]   # `~` 는 $HOME 으로 푼다
        both = ex("exk5", "WebSearch", {"query": "XyzzyCorp " + str(ex_phome) + "/x"}, ex_phome)   # 홈 꼴이 함께면 deny 가 이긴다
        case("ex-private-ask — 비공개 규칙($HOME/.fz/private-rules.txt · env FZ_NEUTRALIZE_RULES · 중첩 값)이 맞으면 ask · 홈 꼴이 함께면 deny · "
             "사유에 규칙 원문 · 맞은 값 없음",
             all(kind(o) == "ask" and ex_why(o).startswith("fz-guard EX") for o in ask) and kind(both) == "deny"
             and ex_clean(ask + [both], *ex_secrets(), "plugh", str(ex_phome)), [kind(o) for o in ask + [both]])

    @cell
    def ex_private_missing_pass():
        got = [ex("exx", "WebSearch", {"query": "XyzzyCorp roadmap"}),
               ex("exx2", "WebSearch", {"query": "XyzzyCorp roadmap"}, ex_home, FZ_NEUTRALIZE_RULES=str(ex_base / "no-such-rules.txt"))]
        case("ex-private-missing-pass — 규칙 파일이 없으면(기본 자리 · env 가 가리킨 없는 파일) 결정 · 경고 없이 통과", all(o is None for o in got), got)

    @cell
    def ex_private_broken_warn():
        bad_home, raw_home = ex_base / "hb" / "someone", ex_base / "hr" / "someone"
        for d in (bad_home / ".fz", raw_home / ".fz"):
            d.mkdir(parents=True)
        (bad_home / ".fz" / "private-rules.txt").write_text("Xyzzy(\nFrotz\n", encoding="utf-8")   # 1번째 줄 정규식 오류 · 2번째 줄은 그대로 쓴다
        (raw_home / ".fz" / "private-rules.txt").write_bytes(b"\xff\xfeZ\x00")                     # UTF-8 로 못 읽는 파일
        got = [ex("exb", "WebSearch", {"query": "Xyzzy( plan"}, bad_home), ex("exb2", "WebSearch", {"query": "Xyzzy plan"}, raw_home)]
        kept = ex("exb3", "WebSearch", {"query": "Frotz plan"}, bad_home)
        case("ex-private-broken-warn — 깨진 규칙 파일(정규식 오류 줄 · 못 읽는 파일)은 경고(systemMessage) 뒤 통과 · 오류 줄 밖 규칙은 그대로 · 경고에 원문 · 경로 없음",
             all(kind(o) is None and WARN_EX_RULES in (o or {}).get("systemMessage", "") for o in got)
             and kind(kept) == "ask" and ex_clean(got + [kept], "xyzzy(", str(bad_home), str(raw_home)), got + [kept])

    @cell
    def ex_before_lock():
        s = S("exl", HOME=str(ex_home), FZ_GUARD_LOCK_TIMEOUT="0.2")
        sdir = pathlib.Path(s.env["FZ_RUN_STATE"]) / "fz-guard"
        sdir.mkdir(parents=True, exist_ok=True)
        fd = os.open(str(sdir / "s1.lock"), os.O_RDWR | os.O_CREAT, 0o600)
        fcntl.flock(fd, fcntl.LOCK_EX)             # 다른 프로세스가 이 세션 잠금을 쥔 자리 — 잠금 경로라면 0.2초 뒤 결정 없이 통과한다
        try:
            t = time.perf_counter()
            four = [s.pre(tool, {k: p + str(ex_home) + "/x", "prompt": "p"}) for tool, k, p in ex_tools]
            ms = (time.perf_counter() - t) * 1000
            p = subprocess.run([sys.executable, str(HERE / "guard_launcher.py")], input=json.dumps(
                {"session_id": "s1", "hook_event_name": "PreToolUse", "tool_name": "WebFetch", "cwd": "/",
                 "tool_input": {"url": "https://example.com/?q=" + str(ex_home) + "/x", "prompt": "p"}}),
                capture_output=True, text=True, env=dict(s.env, PYTHONPYCACHEPREFIX=str(tmp / "exl" / "pyc")), timeout=30)
        finally:
            os.close(fd)
        entry = kind(json.loads(p.stdout)) if p.stdout.strip() else None
        case("ex-before-lock — 같은 세션 잠금을 다른 쪽이 쥐어도(대기 상한 0.2초) 네 도구 양성은 잠금 없이 deny · 훅 진입점(guard_launcher.py)도 deny",
             all(kind(o) == "deny" for o in four) and ms < 600 and entry == "deny" and "잠금" not in p.stderr,
             f"{[kind(o) for o in four]} {ms:.0f}ms entry={entry} rc={p.returncode}")

    @cell
    def ex_disable_key():
        hit = {"query": str(ex_home) + "/x"}
        off = [ex("exd", "WebSearch", hit, FZ_GUARD_DISABLE="EX"), ex("exd2", "WebSearch", hit, FZ_GUARD_DISABLE="all"),
               ex("exd3", "WebSearch", hit, FZ_GUARD_DISABLE="1")]                          # 모르는 값 = 전부 끔
        flag = S("exd4", HOME=str(ex_home))
        (pathlib.Path(flag.env["FZ_RUN_STATE"]) / "fz-guard").mkdir(parents=True, exist_ok=True)
        (pathlib.Path(flag.env["FZ_RUN_STATE"]) / "fz-guard" / "disable").write_text("EX\n", encoding="utf-8")
        on = ex("exd5", "WebSearch", hit, FZ_GUARD_DISABLE="P4,WF")                       # 다른 키만 끄면 EX 는 그대로
        case("ex-disable-key — 끄기 키 EX · all · 모르는 값 · 파일 플래그 EX 는 EX 를 끈다 · 다른 키(P4 · WF)는 EX 를 끄지 않는다",
             all(kind(o) != "deny" for o in off + [flag.pre("WebSearch", hit)]) and kind(on) == "deny" and "EX" in RULES,
             [kind(o) for o in off] + [kind(on)])

    @cell
    def ex_matcher():
        hk = json.loads((HERE / "hooks.json").read_text(encoding="utf-8"))["hooks"]["PreToolUse"][0]["matcher"]
        names = [t for t, _, _ in ex_tools]
        case("ex-matcher — hooks.json PreToolUse matcher 가 네 이름을 fullmatch 하고 비슷한 다른 이름(WebFetchX · WebSearch2 · mcp__context7x__q)은 아니다 · "
             "guard 의 도구 판정도 같다",
             all(re.fullmatch(hk, n) for n in names) and not any(re.fullmatch(hk, n) for n in ("WebFetchX", "WebSearch2", "mcp__context7x__q"))
             and all(egress_tool(n) for n in names) and not any(egress_tool(n) for n in ("WebFetchX", "mcp__context7x__q", "Read")), hk[:120])

    @cell
    def early_thread_reads():
        W = tmp / "th" / "peer-review-9"
        (W / "curate").mkdir(parents=True)
        (W / "target.json").write_text("{}", encoding="utf-8")
        f = W / "curate" / THREADS_FILE
        f.write_text("{}", encoding="utf-8")
        old = tmp / "th" / "plain"                  # 리뷰 작업 폴더가 아니다(target.json 없음)
        old.mkdir()
        (old / THREADS_FILE).write_text("{}", encoding="utf-8")

        def rd(p, **extra):
            return kind(S("thr", **extra).pre("Read", {"file_path": str(p)}))

        def sh(c, **extra):
            return kind(S("th", **extra).pre("Bash", {"command": c}))
        opens = [f"cat {f}", f"head -c 3000 '{f}'", f'W={W}; head -c 3000 "$W/curate/{THREADS_FILE}"', f'cd "{W}" && jq . curate/{THREADS_FILE}',
                 f'export W={W}; cat "$W/curate/{THREADS_FILE}"', f"W={W} bash -c 'cat \"$W/curate/{THREADS_FILE}\"'", f"bash -lc 'cat {f}'",
                 f"python3 -c \"import json;print(json.load(open('{f}')))\"", f"python3 - '{W}' <<'PY'\nimport sys\nprint(open(sys.argv[1] + '/curate/{THREADS_FILE}').read())\nPY",
                 f"cat < {f}"]
        calm = [f"ls -l {W}/curate/{THREADS_FILE}", f"[ -f {f} ] && echo 있음", f"bash gather.sh --work-dir {W} --target 9 --threads-only",
                f"cat {W}/target.json", f"cat {old}/{THREADS_FILE}", f'cat "$UNKNOWN_DIR/curate/{THREADS_FILE}"', f"grep -rn {THREADS_FILE} skills"]
        hk = json.loads((HERE / "hooks.json").read_text(encoding="utf-8"))["hooks"]["PreToolUse"][0]["matcher"]
        got = [rd(f)] + [sh(c) for c in opens]
        entry = subprocess.run([sys.executable, str(HERE / "guard_launcher.py")], input=json.dumps(
            {"session_id": "s1", "hook_event_name": "PreToolUse", "tool_name": "Read", "cwd": "/", "tool_input": {"file_path": str(f)}}),
            capture_output=True, text=True, env=dict(S("th").env, PYTHONPYCACHEPREFIX=str(tmp / "th" / "pyc")), timeout=30)
        case("f1182-early-thread-open-denied — review/lead-findings.json 이 없는 작업 폴더의 스레드 파일을 Read · cat · head · jq · python(변수 · cd · heredoc)으로 열면 "
             "deny 하고 순서를 알려 준다 · hooks.json 이 Read 를 들여보내고 훅 진입점도 deny",
             got == ["deny"] * len(got) and bool(re.fullmatch(hk, "Read")) and bool(re.fullmatch(hk, "Grep")) and kind(json.loads(entry.stdout or "{}")) == "deny" and "lead-findings" in entry.stdout, (got, entry.stdout[-200:]))
        quiet = [sh(c) for c in calm] + [rd(W / "target.json"), rd(old / THREADS_FILE), rd(f, FZ_GUARD_DISABLE="all")]
        state = (pathlib.Path(S("thr").env["FZ_RUN_STATE"]) / "fz-guard").exists()
        case("f1182-other-reads-pass — 목록 · 존재 확인 · 재수집 · 다른 파일 · 리뷰 밖 폴더 · 못 푸는 변수 · 전부 끔은 막지 않고, Read 는 상태 파일을 만들지 않는다",
             quiet == [None] * len(quiet) and not state, (quiet, state))
        def at(c, d=W, **extra):
            return kind(bash_at(S("tho", **extra), c, cwd=str(d)))
        cur = W / "curate"
        got = [at(c) for c in ("cat curate/*.json", f"sort curate/{THREADS_FILE}", f"grep -n body curate/{THREADS_FILE}", f"grep -e x curate/{THREADS_FILE}",
                               "jq -r '.a' curate/e*.json", f"sed -n 1,5p curate/{THREADS_FILE}", "grep -rn body curate", f"rg body {W}/curate/",
                               f"grep -ebody curate/{THREADS_FILE}", f"sed -ne1,5p curate/{THREADS_FILE}", "grep -rn --include='*.json' body curate", "rg -g '*.json' body curate")]
        got += [at(c, cur) for c in ("cat *.json", "grep -rn body .", "grep -rn body", "rg body")]
        gt = lambda **ti: kind(S("tho").pre("Grep", {"pattern": "body", "output_mode": "content", **ti}))   # noqa: E731
        got += [gt(path=str(f)), gt(path=str(cur)), gt(path=str(cur), glob="*.json")]
        case("f1182-open-by-glob — 글롭 · sort 로 열어도, 패턴 뒤 파일 자리로 열어도, curate 폴더를 검색으로 훑어도(Bash · Grep) deny", got == ["deny"] * len(got), got)
        got = [at(c) for c in (f"grep -n {THREADS_FILE} index.md", f"rg -n {THREADS_FILE} index.md", f"sed -n 's/{THREADS_FILE}/x/p' index.md", "cat target*.json", "ls curate/*.json",
                               f"python3 x.py --name {THREADS_FILE}", f"cat {THREADS_FILE}")] + [at(f"grep -n {THREADS_FILE} ../index.md", cur), rd(W / THREADS_FILE)]
        got += [at(c) for c in ("grep -rl body curate", "rg -l body curate", "grep -rc body curate", "rg --files curate", f"grep -rn --exclude={THREADS_FILE} body curate",
                                "grep -rn --include='swarm-*.json' body curate", f"rg -g '!{THREADS_FILE}' body curate")] + [at("jq . a.json | rg body", cur)]
        got += [at("grep -rn body ."), at("grep -n body curate"), gt(path=str(cur), output_mode="files_with_matches"), gt(path=str(cur), glob="swarm-*.json"), gt(path=str(W)), gt()]
        case("f1182-name-only-passes — 패턴 자리의 이름 · 그 자리에 없는 파일 · 다른 파일만 맞추는 글롭 · 이름만 내는 검색 · 작업 폴더 전체 검색은 막지 않는다", got == [None] * len(got), got)
        got = [at(f"cat curate/{THREADS_FILE}", FZ_GUARD_DISABLE=x) for x in ("THREADS", "T-PITFALL")]
        case("f1182-named-off — FZ_GUARD_DISABLE=THREADS 면 막지 않는다 · 다른 규칙을 꺼도 그대로 막는다", got == [None, "deny"], got)
        after = []
        for name in THREADS_AFTER:
            (W / name).parent.mkdir(exist_ok=True)
            (W / name).write_text("{}", encoding="utf-8")
            after += [rd(f), sh(f"cat {f}")]
            (W / name).unlink()
        case("f1249-thread-open-after-findings — Lead 발견 · 병합본 · 워크플로 결과 · review.json 이 있으면(발견이 끝났다) 스레드를 연다 · 지우면 다시 막는다",
             after == [None] * len(after) and rd(f) == "deny", after)

    try:
        for fn in cells:
            try:
                fn()
            except Exception as e:                 # ⛔ 셀 안 예외는 FAIL 로 센다
                case(f"{fn.__name__}-exception", False, repr(e))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print(f"self-test {sum(results)}/{len(results)} passed")
    return 0 if results and all(results) else 1


def main() -> int:
    ap = argparse.ArgumentParser(description="fz-guard hook")
    ap.add_argument("--self-test", action="store_true")
    ap.add_argument("--check-allowlist", metavar="FILE")
    ap.add_argument("--make-synthetic", nargs=2, metavar=("BYTES", "OUT"))
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--with-marker", action="store_true")
    g.add_argument("--no-marker", action="store_true")
    ap.add_argument("--bench", metavar="FILE")
    a = ap.parse_args()
    if a.self_test:
        return self_test()
    if a.check_allowlist:
        return check_allowlist(a.check_allowlist)
    if a.make_synthetic:
        if not (a.with_marker or a.no_marker):
            print("UNRUN: --with-marker 또는 --no-marker 가 필요하다", file=sys.stderr)
            return 2
        make_synthetic(int(a.make_synthetic[0]), a.make_synthetic[1], a.with_marker)
        return 0
    if a.bench:
        bench(a.bench)
        return 0
    try:
        data = sys.stdin.read()
    except (OSError, UnicodeDecodeError):
        return 0
    out, err = run(data, os.environ)
    if out:
        sys.stdout.write(out + "\n")
    if err:
        sys.stderr.write(err + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
