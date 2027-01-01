#!/usr/bin/env python3
# diff-parse: not-a-diff — `startswith("-")` 는 판정기 호출 셸 단어의 플래그 판별이다(--only · --set-state · env 옵션).
"""완료 게이트 Stop hook — 미충족 원장이 있으면 세션 종료를 막는다.

이것이 게이트 계층의 **2차 계층**이다. 1차(배선 1~3)는 SKILL.md 산문이라 Lead가
건너뛰어도 아무 신호가 없다. 그 재귀를 끊는 것은 이 hook 하나뿐이다.

**등록은 두 갈래다.** 플러그인이 `hooks/hooks.json` 으로 이 파일을 `--audit-only` 로 스스로 등록한다 — 설치만 한
머신에서도 아래 '종료 훅 훑기'(세고 · 기록하고 · 알린다)가 돈다. 이 모드는 게이트를 판정하지 않는다(원장을 찾지도 판정하지도
않는다 · 막지 않는다 · `STATE_FILE` 을 읽지도 쓰지도 않는다 · 어떤 경로에서도 exit 0 · stderr 0바이트).
⛔ **차단은 선택 설치 그대로다.** 사용자가 `examples/hooks.json.example` 의 Stop 항목을 `.claude/settings.json` 에 추가해야
이 파일이 플래그 없이 돌아 막는다. 근거: `modules/governance.md` "Claude는 훅 설치·설정 변경을 명시 합의 없이 지시·실행하지
않는다" — 플러그인이 자기 `hooks/hooks.json` 을 싣는 것은 누구의 설정도 고치지 않는다. 따라서 **기계적 차단은 그 항목을 추가한
머신에만 존재한다.** 두 항목이 다 있는 머신은 같은 Stop 에 둘이 함께(병렬로) 돈다 — 훑기는 잠금으로 실행마다 한 번만 판정 · 알린다.

## 계약 (실측 출처)

`~/.claude/plugins/marketplaces/claude-plugins-official/plugins/plugin-dev/skills/
hook-development/` — 공식 plugin-dev 스킬.

입력 (stdin JSON):
    {"session_id": …, "transcript_path": …, "cwd": …,
     "permission_mode": …, "hook_event_name": "Stop"}

차단 출력 (`references/advanced.md:262`의 command 타입 예시):
    stderr ← {"decision": "block", "reason": "…"}
    exit 2

알림 출력 (종료 훅 훑기 — 막지 않는 판정에서 '의심' 이 있을 때만):
    stdout ← {"systemMessage": "…"}
    exit 0

⛔ `hookSpecificOutput.decision` 도 `{"continue": false}` 도 아니다 — **top-level
`decision`** 이다. 세 후보 중 어느 것인지는 공식 스킬 문서로 확정했다(probe 불요).

## 설계 결정

**원장 발견 = `cwd` 하위 glob (깊이 0~3).** `session_id`가 입력에 오므로
`~/.fz/sessions/<id>.json` 바인딩도 가능하지만 쓰지 않는다 — 바인딩은 **쓰는 쪽
배선**이 필요하고, 그 배선이 빠지면 hook이 원장을 못 찾아 조용히 무력화된다(이
작업에서 다섯 번 만난 실패 모드다). glob은 배선이 0이고, 여러 원장을 전부 보므로
다른 미완 작업을 놓치지 않는다. `STATE: closed`와 승인·미착수 `STATE: planned`는 판정기 `--status`가
no-op으로 걸러낸다.

**차단 = 이 세션이 쓴 원장만 (2026-09-11, F-188 2회 재관측).** glob 은 티켓별
워크트리를 한 루트에 두는 환경에서 **병렬 세션의 원장**까지 집어 무관한 세션의
종료를 막았다. 소유 판정은 배선 없이 가능하다 — 입력의 `transcript_path` 가 이 세션의
기록이고, 거기에 그 원장을 `Write`/`Edit` 하거나 `cp`·`>` 로, 또는 원장을 쓰는 판정기 호출
(`--finalize` · `--confirm` · `--set-state` · `--only` · `--reverify` · 플래그 없는 기본 실행 — F-377)로 쓴
tool_use 가 있으면 이 세션의 원장이다. `--status`(`--only` 와 함께여도) · `--discover` 같은 읽기는 소유가 아니다.
원장 인자가 변수면 같은 명령의 대입과 그 명령이 source 한 파일의 대입으로 푼다(F-422). 남의 미충족 원장은
**경고로만** 인쇄한다.
⛔ transcript 를 못 읽으면 전 원장을 판정한다(fail-closed) — 소유를 모를 때 통과시키면 자기 원장도 놓친다. 원장을 쓰는
판정기 호출인데 원장 인자를 풀지 못하면('대상 미상 쓰기') 그 쓰기가 돌던 폴더(transcript 줄의 cwd) 아래 원장과, 그 명령
글자에 적힌 원장 경로 리터럴(`L=$(realpath ../w/gates/plan.md)` 의 `../w/gates/plan.md`)을 그 폴더 기준으로 푼 원장을 판정한다 —
글자에 원장 경로가 없는 밖의 원장은 막지 않는다(F-554 · 잔존: `$(find ..)` 처럼 경로를 글자로 쓰지 않은 폴더 밖 쓰기). 그 후보도 그
쓰기가 적힌 transcript 줄의 시각(`timestamp`)에서 2초를 뺀 뒤에 고쳐진 원장뿐이다 — 그 뒤 한 번도 바뀌지 않은 원장은 그 쓰기가 쓴
원장일 수 없다(시각이 없거나 못 읽거나 원장 수정 시각을 못 읽으면 지금처럼 후보다). 다른 세션의 쓰기 기록(그 원장 폴더 index.md 의
`세션:` 줄 · 원장 옆 gate-events 의 `session`)만 있는 원장도 후보에서 빼 남의 원장으로 본다 — 이 세션의 기록도 있거나 표지가 없으면
후보다(F-890). `FZ_GATES_LEDGER` 명시 지정은 소유 판정을 건너뛴다(명시가 우선).

**발견 상한 없음 · 소유 원장 먼저 (F-378 · F-404).** 발견한 원장 전부에 소유 판정을 하고, 소유 원장을 예산(45초)
안에서 먼저 판정한다. 상한(`FOREIGN_JUDGED_MAX`)은 남의 원장 판정에만 둔다. 예산이 다해 판정하지 못한 소유 원장이
남으면 통과하지 않고 그 수 · 이유를 사유로 막는다(루프 방어 `MAX_BLOCKS` 는 같다).

⛔ **깊이 한계와 그 밖.** 깊이 4 이상, 그리고 `cwd` **밖**(워크트리에서 작업하고
원장이 리포 루트에 있는 경우)은 어떤 glob으로도 찾지 못한다 — hook은 `cwd`만
받으므로 설계 한계다. `FZ_GATES_LEDGER`(경로 목록, `os.pathsep` 구분)로 명시
지정할 수 있다.

⛔ **"찾지 못함"은 조용하지 않다.** `gates/` 디렉토리가 아예 없으면 게이트 미사용
세션이므로 조용히 통과하지만, `gates/`는 있는데 확정 원장이 없으면 그 사실을
stderr로 남긴다. 미사용과 미발견이 같은 침묵이면 놓친 원장이 통과로 보인다.

**판정 = 재실행 없음.** `CHECK`를 다시 돌리면 게이트당 기본 120초여서 hook에
부적합하다. 기록된 증거를 읽어 판정한다 — 증거는 서명으로 oracle에 묶여 있어
"CHECK를 안 돌리고 통과 텍스트만 쓴" 경로를 이미 막는다.

**전면 fail-open.** 어떤 오류든 exit 0이다. `modules/gates.md`의 exit 계약이
"세션 감금이 게이트 누락보다 나쁘다"를 이미 정했고, hook은 그 원칙이 가장
날카롭게 적용되는 자리다 — 여기서 실수하면 사용자가 세션을 끝낼 수 없다.

**종료 훅 훑기 (워커 심볼 도구 사용 점검).** 게이트 판정 뒤 모든 정상 종료 경로(원장 없음 · 전부 충족 · 막음)에서
`fz_wf_metrics.py --mcp-audit --sweep` 으로 이 세션의 끝난 워크플로 실행 · 직접 호출을 센다(`sweep_session`). 스킬 문서의
점검 줄은 Lead 가 건너뛰면 돌지 않으므로 훅이 직접 센다. 자기 예외 경계 안 · 남은 예산의 최대 5초 · 막지 않는다 —
'의심' 이 있으면 알림 칸(`systemMessage`)에 한 줄, 막는 판정이면 기록만 하고 알림은 같은 세션의 다음 막지 않는 종료로 미룬다 —
그 미룸은 차단 항목만 등록한 머신에서만 성립한다(두 항목이 함께 돌면 막는 종료에도 한 번 알릴 수 있다 · `sweep_session`).
훑기만 끄려면 `FZ_MCP_SWEEP_OFF=1`(게이트 판정 · 종료 코드 · 사유는 그대로), `FZ_GATES_OFF=1` 은 게이트 판정과 함께 끈다.
`--audit-only` 는 게이트 판정 없이 이 훑기만 한다(막지 않는 종료로 훑는다).
"""
from __future__ import annotations

import base64
import contextlib
import glob
import hashlib
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

try:
    import fcntl
except ImportError:        # POSIX 가 아니면 재는 중인지 알 수 없다 — 막는 쪽으로 둔다
    fcntl = None

try:                                    # 공용 토크나이저(F-458) — 없으면 None 이고 Bash 원장 쓰기 판정은 '대상 미상' 으로 끝난다
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import shell_tokens
except Exception:                       # noqa: BLE001 — 권한 · 구문 오류도 같다(ImportError 만 잡으면 훅이 죽는다)
    shell_tokens = None

ROOT = Path(__file__).resolve().parent.parent  # scripts/ → 플러그인 루트

HOOK_EVENTS = ("Stop", "SubagentStop")
# ⛔ 원장 발견(걷기 깊이·SKIP_DIRS)과 `FZ_GATES_LEDGER` 는 **판정기가 소유한다** —
#    `gate_check.py`의 `find_ledgers` · `LEDGER_ENV`. 여기에 복제하면 두 구현이 갈린다(이름도 판정기 상수를 읽는다).
CHECK_TIMEOUT_S = 20                   # 판정기 1회 호출 상한
TOTAL_BUDGET_S = 45                    # 전체 예산 — 소유 원장을 먼저 쓰고, 남는 만큼 남의 원장을 본다
# 예산을 **줄이기만** 하는 시험 노브(0 ≤ 값 < TOTAL_BUDGET_S 일 때만 쓴다). 느린 판정기에서 미판정 소유 원장 처리를 재려고 둔다
BUDGET_ENV = "FZ_GATES_HOOK_BUDGET_S"
FOREIGN_JUDGED_MAX = 8                 # 남의 원장 판정 상한 — 막지 않는 원장에 예산을 다 쓰지 않게. ⛔ 소유 원장에는 상한이 없다
MAX_BLOCKS = 1                         # 같은 상태로 한 번만 막는다(fz-guard Stop 과 같은 지문당 1회)
# 사유 크기 — 차단 사유는 막을 때마다 Claude 컨텍스트에 실린다(F-360 · EC-07).
# 한 줄 ≈ 접두 + 원장 경로(~100) + 요약(≤400) ≈ 500자 → 전체 상한 4000 ≈ 8줄. 원장 발견에 상한이 없으므로(F-378) 소유
# 원장이 많으면 이 상한이 사유를 묶는다 — 자를 때는 본문 끝(진단 · 남의 원장 경고)부터 빼고 `…외 N줄 생략` 으로 수를 남기며,
# 소유 원장 줄이 가장 늦게 빠진다. 남의 원장 경고는 3줄(≈1500자)을 넘으면 한 줄로 접는다 — 없으면 원장 수만큼 수십 KB 가 실린다.
SUMMARY_MAX_CHARS = 400                # 원장 하나의 판정 요약 상한
MANUAL_HINT_MAX_CHARS = 600            # MANUAL 안내 줄의 원장 · id 목록 상한 — 넘는 원장은 `…외 N개 원장` (안내 문장 자리를 남긴다)
UNMET_IDS_SHOWN = 8                    # 요약에 싣는 미충족 id 상한 — 넘으면 `…외 N건`
FOREIGN_NOTES_FOLD = 3                 # 남의 원장 경고가 이보다 많으면 한 줄로 접는다
REASON_MAX_CHARS = 4000                # 차단 사유 전체 상한 — 넘는 본문 줄은 `…외 N줄 생략`
STATE_FILE = Path.home() / ".fz" / "stop-hook-state.json"
# 상태 파일은 모든 세션이 함께 쓴다 — 읽기부터 저장까지 옆 파일의 배타 잠금 안에서 한다(동시 Stop 이 서로의 횟수를 덮지 않게).
# 잠금을 이 상한 안에 못 잡으면 상태를 못 쓴 것과 같다(통과) — 대기가 훅 예산을 먹지 않게 짧게 둔다(fz-guard 상태 잠금과 같은 3초)
STATE_LOCK = STATE_FILE.with_name("stop-hook-state.lock")
STATE_LOCK_TIMEOUT_S = 3.0
# 소유 판정 증분 캐시(F-904) — 이 크기 이상 transcript 는 앞 Stop 의 해석을 이어받아 덧붙은 바이트만 읽는다. 세션당 파일 하나(0600) ·
# 쓸 때 보관 기한 지난 파일을 지운다. 지워도 된다(다음 Stop 이 처음부터 읽는다)
SCAN_DIR = STATE_FILE.with_name("stop-hook-scan")
SCAN_MIN_BYTES = 8 << 20
SCAN_KEEP_S = 14 * 86400
# 셸이 띄운 훅의 이 둘은 세션 cwd 를 따라 바뀐다 — 키에서 빼고, 부르는 줄(`_PWD_REF`)은 Stop 마다 다시 푼다
SCAN_ENV_SKIP = ("PWD", "OLDPWD")
_PWD_REF = re.compile(r"\$\{?(?:OLD)?PWD\b")      # 선필터(`_hint_env_in`)와 `_expand` 가 이름을 읽는 두 꼴
# 소유 판정 — transcript 의 tool_use 중 원장을 **쓴** 것만 센다. 읽기·grep·hook 피드백
# 인용은 제외(진단 세션이 남의 원장 경로를 출력만 해도 소유가 되면 안 된다).
WRITE_TOOLS = ("Write", "Edit", "MultiEdit")
# 선필터 — 이 조각이 하나도 없는 줄은 파싱하지 않는다(47MB 기록 실측).
# ⛔ "gates/" 로 두면 `cd …/gates⏎cp plan.draft.md plan.md` 줄이 파싱 전에 버려진다 — 실측 #10·#24·#28.
# ⛔ "gates" 하나로 두면 원장 경로를 source 한 env 파일에서 받는 쓰기(`. env.sh && python3 "$G" --only S1 "$L"`)가
#    파싱 전에 버려진다(F-422) — 판정기 · 원장 이름에 더해 Bash 줄의 `.`/`source` 도 본다.
# 대상 미상 쓰기의 시각 여유 — 그 쓰기가 적힌 transcript 줄의 시각에서 이만큼 뺀 뒤에 고쳐진 원장만 그 쓰기의 후보다(초 · 시계 단위 차)
UNKNOWN_WRITE_SLACK_S = 2.0
TRANSCRIPT_LINE_HINTS = ("gates", "gate_check", "plan.md", "$'")   # `$'…'` 는 경로 글자를 이스케이프로 감출 수 있다(F-458)
SOURCE_LINE_RE = re.compile(r'(?:^|[\s;&|("]|\\n)(?:\.|source)\s+[^\s;&|]')   # JSON 으로 인코딩된 줄 위에서 본다
_TOKEN = r"[^\s\"'`;|&<>()]*plan\.md"              # 원장 경로 토큰 — 상대명 `plan.md` 도 허용
# ⛔ 실측(2026-09-11, TKT-0101 세션 4회): Lead 는 `cd …/gates` 뒤 `cp plan.draft.md plan.md` ·
#    `--finalize plan.md` 처럼 **상대명**으로 쓴다. `gates/plan.md` 접미를 요구하면 진짜 소유
#    세션이 전부 "다른 세션" 으로 분류돼 미충족이 통과한다(오라클 exit 0). 세그먼트별 `cd` 와
#    `NAME=/abs` 대입을 추적해 절대경로로 되돌린다.
# `( cd …/gates && …` · `{ cd …; …` 처럼 서브셸 · 묶음 여는 괄호 뒤의 cd 도 본다
CD_RE = re.compile(r"^\s*[({]?\s*(?:cd|pushd)\s+[\"']?([^\s\"';&|()]+)")
# `NAME=값` · `export NAME=값` — 값은 대입 시점의 env 로 풀어 둔다(`L=$W/gates/plan.md` · `G="${FZ_PLUGIN_ROOT}/…/gate_check.py"`)
ASSIGN_RE = re.compile(r"^\s*(?:export\s+)?(\w+)=[\"']?([^\s\"';&|]+)")
# 따옴표 값에 공백이 있으면 ASSIGN_RE 는 첫 단어만 잡는다 — 그 변수는 미상으로 둔다(`LIST="A B"` 를 A 로 믿지 않는다)
MULTIWORD_ASSIGN_RE = re.compile(r"^\s*(?:export\s+)?\w+=([\"'])[^\"']*\s")
# 세그먼트 앞머리의 `NAME=값` 하나 — 따옴표 값 · `$( )` · 백틱 값을 한 단어로 본다(셸 단어 규칙의 근사)
_PREFIX_ASSIGN_RE = re.compile(r"""\s*\w+=(?:"(?:\\.|[^"\\])*"|'[^']*'|\$\([^)]*\)|`[^`]*`|[^\s;&|"'`])*""")


def _temp_env_prefix(seg: str) -> bool:
    """`NAME=값 명령 …` 인가 — 앞머리 대입 뒤에 명령 단어가 오면 그 대입은 그 명령의 환경일 뿐 셸 변수가 아니다.
    셸은 인자(`"$NAME"`)를 대입 **전** 값으로 편다 — env 에 먼저 넣으면 다른 원장을 소유로 읽는다(F-554 리뷰).
    `export` 뒤 단어는 전부 이름 · 대입이라 명령이 아니다."""
    if re.match(r"\s*export\s", seg):
        return False
    pos = 0
    while True:
        m = _PREFIX_ASSIGN_RE.match(seg, pos)
        if not m or m.end() == pos:
            break
        pos = m.end()
    rest = seg[pos:].strip()
    return bool(rest) and not rest.startswith("#")
# `for NAME in …` 루프(F-457) — 몸체 조각에서만 값을 대입한다. 지원 밖(몸체 재대입 · break · continue · 중첩 · done 없음)과
# done 뒤는 미상이다 — 실제 값은 셸만 안다(break 뒤 값 · 몸체 재대입이 마지막 값 추정을 틀리게 한다).
FOR_RE = re.compile(r"^\s*for\s+([A-Za-z_]\w*)\s+in\s+(.*?)\s*$")
LOOP_DO_RE = re.compile(r"^\s*do\b\s*")
LOOP_OPEN_RE = re.compile(r"^\s*(?:for|while|until)\b")
LOOP_DONE_RE = re.compile(r"^\s*done\b")
FUNC_DEF_RE = re.compile(r"(?:^|\s)(?:function\s+\w+|\w+\s*\(\s*\))\s*\{")
LOOP_COMPOUND_RE = re.compile(r"^\s*(?:(?:if|then|elif|else|fi|case|esac|while|until|select|function|\[\[|!)(?:\s|$)|[(){}])")
LOOP_BODY_BANNED = frozenset((".", "source", "eval", "exec", "break", "continue"))
# 셸 상태(변수 · 작업 폴더 · 위치 인자 · 옵션)를 바꾸는 내장 명령 — 몸체에 있으면 반복마다 env 가 달라 같은 env 로 펼칠 수 없다.
# bash 내장 목록에서 닫힌 집합이다. 대입 단어(`D=…` · `D+=…`)와 `printf -v` 도 같다
LOOP_STATEFUL = frozenset(("cd", "pushd", "popd", "export", "unset", "read", "declare", "typeset", "local", "readonly",
                           "let", "shift", "getopts", "mapfile", "readarray", "set", "shopt", "alias", "unalias", "trap",
                           "umask", "hash", "enable", "builtin"))
# 인자 자리에서도 셸 상태를 바꾸는 확장 — 산술(`$((D+=1))`) · 기본값 대입(`${X:=…}` · `${X=…}`). 명령 머리가 변수(`"$C" …`)인
# 몸체는 무엇을 부르는지 모르므로 위 목록과 대조할 수 없다 — 둘 다 지원 밖(리뷰 R2)
LOOP_SIDE_EFFECT_RE = re.compile(r"\$\(\(|\$\{\w+:?=")
# `. FILE` · `source FILE` — 그 파일의 대입을 env 에 더한다(F-422). 파일은 훅이 도는 **지금** 의 내용이다
# 명령 자리를 여는 셸 예약어 · 묶음 괄호(F-916) — `do source env` · `then . env` · `{ . env` · `( . env` 도 source 다.
# ⛔ 선필터(SOURCE_ANY_RE)와 조각 판독(SOURCE_RE)이 같은 집합을 쓴다 — 선필터만 넓히면 `then . env` 조각이 source 로 안 읽혀 `"$G"` 가 판정기가 아니다
_SOURCE_LEAD = r"(?:(?:if|then|elif|else|do|while|until|time|!|\{)\s+|\(\s*)*"
SOURCE_RE = re.compile(r"^\s*" + _SOURCE_LEAD + r"(?:\.|source)\s+[\"']?([^\s\"';&|]+)")
SOURCE_ANY_RE = re.compile(r"(?:^|[;&|(])\s*" + _SOURCE_LEAD + r"(?:\.|source)\s+\S", re.M)
SOURCE_MAX_BYTES = 65536
# `${N:-…}` · `${N:=…}` · `${N:?…}` 는 N 이 있으면 N 의 값이다. `${N:+…}` · `${N+…}` 는 다른 값이라 풀지 않는다(미상)
_VAR_RE = re.compile(r"\$\{(\w+)(?::?[-?=][^}]*)?\}|\$(\w+)")
# 판정기 호출 — 원장을 쓰는 플래그(F-377). 이름은 판정기 파일명. 옵션 어휘(`GATE_OPTS` — argparse 의 `--help` 포함)와 값을 받는
# 옵션은 `gate_check._dispatch` 의 add_argument 와 같다 — self-test 가 판정기 소스와 두 집합을 대조한다(갈리면 새 쓰기 옵션을 놓친다)
GATE_CHECK_NAME = "gate_check.py"
GATE_OPTS = frozenset(("--status", "--reverify", "--confirm", "--set-state", "--self-test", "--from-plan", "--root", "--out", "--impl-root",
                       "--discover", "--cross-session", "--oracle-fields", "--finalize", "--verdict-check", "--affected-by",
                       "--criterion-drift", "--only", "--scenario-check", "--manifest-sha",
                       "--budget", "--baseline-probe", "--allow-pass", "--no-baseline", "--record", "--prompt-file",
                       "--verify-scope", "--steps", "--changed-files", "--verified", "--approved-by", "--model-probe", "--model-unseen", "--help"))
GATE_VALUE_OPTS = frozenset(("--confirm", "--set-state", "--self-test", "--from-plan", "--root", "--out", "--impl-root", "--discover",
                             "--verdict-check", "--affected-by", "--criterion-drift", "--only", "--budget", "--allow-pass",
                             "--no-baseline", "--scenario-check", "--manifest-sha", "--record", "--prompt-file", "--steps",
                             "--changed-files", "--verified", "--approved-by", "--model-probe", "--model-unseen"))
GATE_WRITE_FLAGS = frozenset(("--finalize", "--confirm", "--set-state", "--only", "--reverify"))
_PY_RE = re.compile(r"^python[0-9.]*$")
_ASSIGN_WORD_RE = re.compile(r"^\w+=")
# 명령 자리 앞에 올 수 있는 단어 — 감싸개(`env -i` 포함)와 셸 예약어(`for …; do <명령>` 의 `do`)
_CMD_PREFIX_WORDS = frozenset(("env", "command", "exec", "time", "nohup", "-i", "-", "do", "then", "else", "elif", "!"))
_REDIR_ONLY_RE = re.compile(r"^(?:[0-9]*>>?|<|&>>?)$")           # 대상이 다음 단어인 리다이렉션
_REDIR_RE = re.compile(r"^(?:[0-9]*>>?|<|&>>?|[0-9]*>&)")           # 대상이 붙은 리다이렉션(`>/dev/null` · `2>&1`)
_UNRESOLVED_RE = re.compile(r"[$`*]")                          # 풀리지 않은 변수 · 치환 · 글롭
# 원장 인자 · 루프 값(과 상태 기록 찾기의 cd 대상)은 이 글자만으로 된 경로일 때만 '풀렸다' 로 본다 — 허용 목록이다(F-458). 차단 목록은 `~` · `[…]` ·
# `{a,b}` · `?` 처럼 셸이 바꾸는 꼴을 하나 빠뜨릴 때마다 남의 원장으로 판정해 Stop 을 통과시켰다(fail-open)
# 공백은 따옴표로 묶은 한 단어 안에서만 온다(따옴표 값에 공백이 있는 대입은 미상 표식 — `_assign`) — 공백 든 원장 경로를 받는다(리뷰 R6)
_RESOLVED_PATH_RE = re.compile(r"^(?!-)[\w./@%+=:, -]+$")         # `-` 로 시작하면 변수로 들어온 옵션이다(`"$OPT"`)
# ⛔ heredoc 본문이 **데이터인지 코드인지**는 어디에 먹이는가로 갈린다. `cat`/`tee` 로
#    가는 본문은 데이터라, 명령으로 읽으면 문서에 인용한 경로가 쓰기로 잡힌다(F-193 오탐).
#    반대로 `python3 -`/`bash -` 로 가는 본문은 **실행되는 코드**이고 이 리포가 파일을
#    고치는 관용구가 정확히 그것이다 — 데이터로 보고 지우면 진짜 쓰기를 놓쳐, 자기 원장을
#    그렇게 만든 세션이 소유 0 이 되고 게이트가 통째로 무력해진다(fail-open).
LEDGER_TAIL_RE = re.compile(r"plan(?:\.draft)?\.md$")
# 쓰기 자리 판정은 공용 토크나이저의 write_sites 다(fz-guard P4 와 같은 함수 — 한쪽만 고치면 갈린다). 대상 **자리**에 온 경로만 소유다 —
# "명령 어딘가에 경로가 있다" 는 소유가 아니다(F-193). ⛔ 읽기 표 밖 이름(인터프리터 · 표 밖 명령)은 대상 미상 쓰기다 — 코드 안
# 쓰기 신호를 나열하던 판(INTERP_WRITE_SIGNALS)은 `dash -c` · `bash -c 'cd …'` 를 놓쳤다(r5 006 · 012). 판정기 호출은 _gate_call 이 맡는다
UNKNOWN_NAME_WRITES = True

EXIT_PASS, EXIT_BLOCK = 0, 2
JUDGE_TIMEOUT = "timeout"              # judge() 의 시간 초과 표지 — 판정기 exit 코드와 겹치지 않는 값
# 판정기 `--status` 의 요약 줄 — 미충족 id 는 이 줄 **아래**에 한 줄씩 온다(`gate_check.py` evaluate 끝).
# 게이트별 줄은 `  UNMET <id>: …` 라 콜론이 id 뒤에 와서 이 꼴과 겹치지 않는다.
UNMET_LINE_RE = re.compile(r"^UNMET: (\d+) \(")
# 그 아래 id 줄 — 판정기 게이트 id 문자 집합(`gate_check.GATE_RE`) 그대로. 이 꼴이 끊기면 목록 끝이다
UNMET_ID_RE = re.compile(r"^\s+([A-Za-z0-9_.-]+)$")


def _pass(diagnostic: str = "") -> int:
    """통과. 진단은 stderr로만 — Claude에게 피드백되지만 차단은 아니다."""
    if diagnostic:
        print(f"[gate-stop-hook] {diagnostic}", file=sys.stderr)
    return EXIT_PASS


def _manual_unmet(led) -> list:
    """확인을 기다리는 MANUAL 게이트 id — 원장에서 `MANUAL:` 줄이 있고 `CONFIRMED:` 가 없으며 ABANDON · DEFER 되지 않은 게이트(F-202).
    ⛔ 판정기 꼬리(`… — G1, G2 …외 N건`)를 파싱하지 않는다 — id 상한(UNMET_IDS_SHOWN)에 잘린 MANUAL 게이트를 놓친다.
    안내 문구용이다 — 읽지 못하면 빈 목록(안내 줄을 더하지 않을 뿐 차단은 그대로)."""
    try:
        text = Path(str(led)).read_text(encoding="utf-8")
    except OSError:
        return []
    gone = set(re.findall(r"^(?:ABANDON|DEFER): ([A-Za-z0-9_.-]+)", text, re.M))
    out = []
    for m in re.finditer(r"^- \[[ x]\] ([A-Za-z0-9_.-]+):.*\n((?:[ \t]+.*\n?)*)", text, re.M):
        body = m.group(2)
        if (re.search(r"^[ \t]+MANUAL:", body, re.M) and not re.search(r"^[ \t]+CONFIRMED:", body, re.M)
                and m.group(1) not in gone):
            out.append(m.group(1))
    return out


def _block(reason: str) -> int:
    """차단. ⛔ JSON 은 **stderr** 로, exit 는 **2** — 공식 command 타입 계약."""
    print(json.dumps({"decision": "block", "reason": reason},
                     ensure_ascii=False), file=sys.stderr)
    return EXIT_BLOCK


def sha12(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8", "replace")).hexdigest()[:12]


def find_checker() -> Path | None:
    """같은 `scripts/` 디렉토리의 판정기."""
    cand = ROOT / "scripts" / "gate_check.py"
    return cand if cand.is_file() else None


def load_checker_module():
    """판정기를 모듈로 불러온다 — **원장 발견 함수를 빌려 쓰기 위해서**(종료 훅 훑기의 상태 기록 찾기도 같은 glob · 건너뛰는 폴더를 빌린다).

    ⛔ 자체 구현을 두지 않는다. 두 곳이 각자 원장을 찾으면 한쪽이 놓치는 배치가
       생긴다 — 깊이 2만 보던 결함이 정확히 그것이었다. 린터의 선례와 같은 원칙이다
       (`lint_contracts.py` 의 `n6_ok` "chk_N6 와 self-test 가 **같은 함수**를 쓴다").

    ⛔ 판정은 여전히 subprocess 다(격리). import 는 부작용 없는 **탐색 함수** 하나만
       빌리기 위한 것이고, 실패하면 통과한다 — hook 은 어떤 오류로도 세션을 감금하지
       않는다.
    """
    checker = find_checker()
    if checker is None:
        return None
    try:
        import importlib.util
        spec = importlib.util.spec_from_file_location("fz_gate_check", checker)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod
    except Exception:                                  # noqa: BLE001 — 탐색 함수 적재 실패는 통과다(훅은 어떤 오류로도 세션을 감금하지 않는다)
        return None


def _write_sites(cmd: str, fragment: bool = False, known=()):
    """공용 토크나이저의 write_sites — 못 불러오거나 못 읽으면 None(원장 소유는 '대상 미상' 으로 · 상태 기록 찾기는 쓰기로 세지 않는다 · 정규식으로 돌아가지 않는다)."""
    return shell_tokens.write_sites(cmd, fragment, known) if shell_tokens is not None else None


def load_state() -> dict:
    try:
        return json.loads(STATE_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def save_state(state: dict) -> bool:
    """⛔ 실패하면 False. 루프 방어를 못 하므로 호출부는 **통과**를 택한다 —
    상태를 못 쓰는데 막으면 무한 block 이 된다. 임시 파일은 부를 때마다 새 이름이다 — 고정 이름이면 동시 저장이 서로의 임시
    파일을 옮겨 rename 이 실패한다(잠금 없이 도는 저장이 있어도 같다). 실패하면 임시 파일을 지운다."""
    tmp = None
    try:
        STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=str(STATE_FILE.parent), prefix=STATE_FILE.stem + ".", suffix=".tmp")
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(json.dumps(state, ensure_ascii=False))
        os.replace(tmp, STATE_FILE)
        return True
    except OSError:
        if tmp is not None:
            try:
                os.unlink(tmp)
            except OSError:
                pass
        return False


def _bump_block_count(key: str) -> int | None:
    """`key`(세션 | 지문)의 차단 횟수를 1 올려 저장하고 새 횟수를 돌려준다 — 읽기부터 저장까지 `STATE_LOCK` 의 배타 잠금 안이다.

    - Returns: 새 횟수. 잠금을 `STATE_LOCK_TIMEOUT_S` 안에 못 잡거나 상태를 못 쓰면 None — 호출부는 통과한다(루프 방어를 못
      하는데 막으면 무한 block 이 된다).
    - Note: 잠금은 `_sweep_lock` 을 빌린다 — 잠금이 없는 플랫폼(`fcntl` 이 없거나 그 파일 시스템이 잠금을 받지 않는다)이면 잠그지 않고
      지금처럼 진행한다.
    """
    try:
        STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
        lock = _sweep_lock(STATE_LOCK, time.monotonic() + STATE_LOCK_TIMEOUT_S)
    except OSError:
        return None
    if lock is None:
        return None
    try:
        state = load_state()
        count = int(state.get(key) or 0) + 1
        # 오래된 항목 정리 — 상태 파일이 무한히 자라지 않게
        # ⛔ 전부 비우지 않는다 — 다른 세션의 차단 횟수가 지워지면 그 세션이 같은 원장 상태로 MAX_BLOCKS 를 넘겨 다시 막힌다.
        #    dict 순서(저장도 정렬 없이 한다) = 갱신 순서로 두고 가장 오래 갱신되지 않은 항목부터 버린다. 갱신한 키는 빼고
        #    맨 뒤로 다시 넣는다 — 먼저 들어온 순서로 버리면 오래 열린 활성 세션의 횟수가 먼저 사라진다.
        #    수는 넣은 뒤에 잰다(저장 뒤 ≤ 200). 지금 키는 맨 뒤라 버려지지 않는다.
        state.pop(key, None)
        state[key] = count
        while len(state) > 200:
            del state[next(iter(state))]
        return count if save_state(state) else None
    finally:
        lock.close()                                     # 닫으면 잠금이 풀린다


def _gate_call_writes(flags: set) -> bool:
    """판정기 호출이 원장을 쓰는가 — `gate_check._dispatch` 의 분기 순서를 그대로 따른다(F-377).

    ⛔ `--status` 는 `--only` 와 함께여도 읽기다(`--status --only` 는 판정만). 반대로 `--finalize` · `--confirm` ·
       `--set-state` 는 `--status` 보다 먼저 분기하므로 같이 있어도 쓰기다. 플래그 없는 기본 실행 · `--only` ·
       `--reverify` 는 CHECK 를 돌려 증거를 쓴다.
    """
    if flags & {"-h", "--help", "--self-test", "--discover", "--from-plan", "--cross-session", "--oracle-fields",
                 "--baseline-probe", "--scenario-check", "--verify-scope", "--model-probe", "--model-unseen"}:
        return False                      # `--from-plan` · `--verify-scope` 가 쓰는 `--out` 은 호출부가 쓰기 대상으로 본다(_gate_out) · 기준선과 모형 기록은 옆 파일만 쓴다 · 시나리오 대조는 manifest 를 읽기만 한다
    if "--finalize" in flags:
        return True
    if "--verdict-check" in flags:
        return False
    if flags & {"--confirm", "--set-state"}:
        return True
    return "--status" not in flags


def _gate_opt(name: str):
    """`--xxx` → 판정기 옵션 이름. argparse(`allow_abbrev` 기본)처럼 정확 일치, 다음은 유일한 접두 일치로 푼다(`--set` →
    `--set-state` · `--stat` → `--status`). 못 풀면(어휘 밖 · 모호) None — argparse 가 그 호출을 거부하므로 원장을 쓰지 못한다."""
    if name in GATE_OPTS:
        return name
    hits = [o for o in GATE_OPTS if o.startswith(name)]
    return hits[0] if len(hits) == 1 else None


def _gate_call(words: list, env: dict, unresolved_prog: bool = False):
    """한 세그먼트의 단어열이 판정기 호출이면 `(쓰기 여부, 원장 인자 | None, 판정기 이름 확인 여부)`, 아니면 None.

    판정기는 **명령 자리**에 와야 한다 — 맨 앞(`NAME=값` 접두 · `env`/`exec` 등 감싸개 · `do`/`then` 같은 셸 예약어 뒤) 또는
    `python3` 의 첫 인자. `python3 -` · `-c` · `-m` 이면 뒤의 단어는 stdin 스크립트 · 코드 · 모듈의 인자라 호출이 아니다.
    `grep … gate_check.py plan.md` 처럼 인자로 지나가는 이름은 호출이 아니다. 판정기 경로는 변수(`"$G"`)여도 대입을
    풀어 파일명으로 가린다. 옵션은 판정기 argparse 처럼 푼다(`_gate_opt`) — 하나라도 못 풀면 argparse 가 거부할 호출이라 None.
    `unresolved_prog` 면 파일명 자리가 풀리지 않은 변수(`"$G"` — 같은 명령이 source 한 파일을 못 읽었다)인 단어도 후보로
    보되, 쓰기 플래그나 원장꼴(`plan.md`) 인자가 있을 때만이다 — 호출부가 그 쓰기를 '대상 미상' 으로 보낸다.
    ⛔ 좁힌 이유: 못 읽은 source 뒤의 무관한 명령(`python3 $X/tool.py --arm B …`)까지 후보로 보면 원장을 안 쓴 세션이
       fail-closed 로 남의 원장에 막힌다(실 transcript 1건에서 '대상 미상 쓰기' 293건). 남는 한계: source 를 못 읽은 뒤의
       플래그 없는 기본 실행(`python3 "$G" "$L"`)은 후보가 아니다.
    """
    i = 0
    while i < len(words):
        w = words[i]
        if _ASSIGN_WORD_RE.match(w) or w in _CMD_PREFIX_WORDS:
            i += 1
        elif w == "-u":                    # env -u NAME
            i += 2
        else:
            break
    if i >= len(words):
        return None
    if _PY_RE.match(os.path.basename(words[i])):
        i += 1
        while i < len(words) and words[i].startswith("-"):
            if words[i] in ("-", "-c", "-m"):
                return None               # stdin 스크립트 · 코드 문자열 · 모듈 — 뒤의 단어는 그 프로그램의 sys.argv 다
            i += 2 if words[i] in ("-X", "-W") else 1
        if i >= len(words):
            return None
    prog = _expand(words[i], env)
    known = os.path.basename(prog) == GATE_CHECK_NAME
    if not known and not (unresolved_prog and _UNRESOLVED_RE.search(os.path.basename(prog))):
        return None                       # 파일명이 풀린 다른 스크립트(`$X/tool.py`)는 판정기가 아니다
    flags, positional, rest, k, opts_done = set(), [], words[i + 1:], 0, False
    while k < len(rest):
        a = rest[k]
        if _REDIR_ONLY_RE.match(a):
            k += 2
        elif _REDIR_RE.match(a):
            k += 1
        elif a == "--" and not opts_done:
            opts_done = True              # argparse — 뒤는 전부 위치 인자
            k += 1
        elif a.startswith("--") and not opts_done:
            name = _gate_opt(a.split("=", 1)[0])
            if name is None:
                return None               # argparse 가 거부한다(exit 2) — 원장을 쓰지 못한다
            flags.add(name)
            k += 2 if (name in GATE_VALUE_OPTS and "=" not in a) else 1
        elif a.startswith("-") and len(a) > 1 and not opts_done:
            if a != "-h":
                return None               # 판정기의 짧은 옵션은 -h 뿐 — 나머지는 argparse 가 거부한다
            flags.add(a)
            k += 1
        else:
            positional.append(a)
            k += 1
    led = positional[0] if positional else None
    if not known and not (flags & GATE_WRITE_FLAGS or (led and re.search(_TOKEN, _expand(led, env)))):
        return None
    return _gate_call_writes(flags), led, known


def _words(seg: str):
    """셸 단어 — 공용 토크나이저(F-458)가 따옴표를 벗긴다. 못 읽으면(표 밖 꼴 · 토크나이저 없음) None — 호출부가 '대상 미상' 으로 본다.
    ⛔ 공백 분리로 물러서지 않는다 — 예전 근사기는 따옴표 안에서 잘린 조각을 글자 그대로 읽었다."""
    if shell_tokens is None:
        return None
    ws = shell_tokens.words(seg, fragment=True)
    return None if shell_tokens.is_unknown(ws) else ws


# `_source_env` 호출 수 — 소유 판정 캐시가 '이 줄의 해석이 source 파일의 지금 내용에 달렸는가' 를 이것으로 안다(F-904)
_SOURCE_READS = [0]


def _source_env(path_tok: str, env: dict, cur_dir, cwd) -> bool:
    """`. FILE` · `source FILE` — 그 파일의 `NAME=값` · `export NAME=값` 줄을 env 에 더한다(F-422).

    ⛔ 훅이 도는 **지금** 의 파일 내용이다 — 세션 뒤 파일이 바뀌거나 지워지면 그 대입은 풀리지 않고, 그 변수를 원장
       인자로 쓴 판정기 쓰기는 '대상 미상 쓰기' 로 간다(그 쓰기가 돌던 폴더 아래 원장 판정). 한 단계만 따라가고 크기 상한을 둔다.
    경로는 같은 명령의 대입 → 남은 `$HOME` 등은 훅 환경(Bash 도구 셸과 HOME 이 같다) → `~` 순으로 푼다. ⛔ 훅 환경 · `~` 는
    source 경로에만 쓴다 — 원장 인자에 훅 환경을 섞으면 명령 밖 변수(셸 프로필)를 '풀린 것' 으로 읽는다.
    반환: 파일을 읽었는가.
    """
    _SOURCE_READS[0] += 1
    p = Path(os.path.expanduser(_expand(_expand(path_tok, env), os.environ)))
    if not p.is_absolute():
        base = Path(cur_dir) if cur_dir else Path(".")
        if not base.is_absolute():
            if not cwd:
                return False
            base = Path(cwd) / base
        p = base / p
    try:
        if not p.is_file() or p.stat().st_size > SOURCE_MAX_BYTES:
            return False
        text = p.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return False
    for line in text.splitlines():
        m = ASSIGN_RE.match(line)
        if m:
            _assign(line, m, env)
    return True


def _assign(line: str, m, env: dict) -> None:
    env[m.group(1)] = "$" + m.group(1) if MULTIWORD_ASSIGN_RE.match(line) else _tilde(_expand(m.group(2), env), env)


def _tilde(path: str, env: dict) -> str:
    """앞머리 `~` · `~/` 를 셸처럼 HOME 으로 푼다 — 같은 명령이 HOME 을 대입했으면 그 값, 아니면 훅의 HOME(Bash 도구와 같은
    사용자 · HOME — `_source_env` 와 같은 전제). 대입한 HOME 이 미상이면 `~` 도 풀지 않는다(미상).

    풀지 않으면 `cd ~/x` · `W=~/x` 뒤의 경로가 어떤 원장과도 안 맞아 소유를 놓치거나(fail-open) 대상 미상(과차단)이 된다.
    `~user` 는 풀지 않는다(미상). ponytail: 따옴표 안 `"~/x"` 도 푼다 — 셸은 글자 그대로 두지만 그런 원장 경로는 실측 0건이다.
    """
    if not (path == "~" or path.startswith("~/")):
        return path
    home = env.get("HOME")
    if home is None:
        return os.path.expanduser(path)
    return path if "$" in home else home + path[1:]


def _loop_spans(segs: list) -> dict:
    """`for NAME in …` 조각 index → (이름, 짝 done 조각 index | None, 지원 여부).

    - Important: 근사기의 전제 — 단어 분리는 기본 IFS 이고, 변수 값은 같은 명령의 대입 · source 한 파일에서만 안다.
      명령이 IFS 를 건드리거나 함수를 정의하면 루프는 지원 밖(미상)이다. 명령 밖에서 물려받은 IFS 는 보지 못한다.
    """
    spans = {}
    # 함수는 몸체 밖에서 루프 변수를 바꿀 수 있고, IFS 대입은 `$LIST` 의 단어 경계를 바꾼다
    funcs = any(FUNC_DEF_RE.search(s) or re.search(r"(?<![\w$])IFS\b", s) for s in segs)
    for i, seg in enumerate(segs):
        m = FOR_RE.match(seg)
        if not m:
            continue
        name, depth, ok, end = m.group(1), 0, not funcs, None
        for j in range(i + 1, len(segs)):
            body = LOOP_DO_RE.sub("", segs[j])
            if LOOP_DONE_RE.match(body):
                if depth == 0:
                    end = j
                    break
                depth -= 1
                continue
            if LOOP_OPEN_RE.match(body):
                depth, ok = depth + 1, False
            # 몸체는 평범한 명령만 지원한다(허용 목록 — F-458): 복합 구문 · 흐름 제어 · 같은 셸에서 코드를 읽는 명령이 있거나,
            # 루프 변수 이름이 확장(`$NAME` · `${NAME…}`) 밖에서 나오면(`X=` · `read X` · `printf -v X`) 지원 밖이다
            bare = re.sub(r"\$\{?%s(?![A-Za-z0-9_])" % re.escape(name), "", body)
            ws = _words(body)
            if ws is None:
                ok = False                 # 못 읽은 몸체 — 지원 밖(미상)
                continue
            cmd_ws = list(ws)
            while len(cmd_ws) > 1 and re.match(r"^\w+=", cmd_ws[0]):
                cmd_ws.pop(0)              # `VAR=값 명령` 의 앞머리는 그 명령에만 붙는 환경이다 — 셸 상태가 아니다(대입만 있는 몸체는 남는다)
            head = next((w for w in cmd_ws if w not in _CMD_PREFIX_WORDS and not w.startswith("-")), "")   # `command -- "$C"`
            if (LOOP_COMPOUND_RE.match(body) or LOOP_BODY_BANNED & set(ws)
                    or re.search(r"(?<![A-Za-z0-9_])%s(?![A-Za-z0-9_])" % re.escape(name), bare)
                    or re.match(r"^\w+\+?=", head) or head in LOOP_STATEFUL or (head == "printf" and "-v" in ws)
                    or "$" in head or "`" in head or LOOP_SIDE_EFFECT_RE.search(body)):
                ok = False                 # 상태를 바꾸는 몸체 — 다음 반복의 값 · 폴더가 달라진다(GPT check 후속 5 · 리뷰 R2)
        spans[i] = (name, end, ok and end is not None)
    return spans


def _bind_expand(token: str, env: dict, bind) -> list:
    """루프 몸체 안이면 `$NAME` 을 루프 값마다 펼친다 — 진입 전 같은 이름의 값보다 우선한다(F-457)."""
    if bind and re.search(r"\$\{?%s(?![A-Za-z0-9_])" % re.escape(bind[0]), token):
        return [_expand(token, dict(env, **{bind[0]: v})) for v in bind[1]]
    return [_expand(token, env)]


def _bash_write_targets(cmd: str, cwd=None, unknown=None) -> list:
    """Bash 명령이 **쓰기 대상으로 지목한** 원장 경로들.

    `unknown` 에 list 를 주면 원장을 쓰는 판정기 호출인데 원장 인자를 풀지 못한 것(`"$L"` 의 L 미상)을 `(인자, 그 시점의 cd
    대상 | None)` 으로 모은다 — 호출부가 그 세션을 '대상 미상 쓰기' 로 보고 그 명령이 돌던 폴더 아래 원장을 판정한다
    (fail-closed · F-554). `cwd` 는 상대
    경로 `source` 의 기준이다(transcript 줄의 cwd — 없으면 훅의 cwd).

    - Important: 근사기의 전제(F-458) — 이 밖의 정보가 필요한 꼴은 받아들인 한계다:
      단어 분리는 기본 IFS(명령 · source 한 파일이 IFS 를 바꾸면 루프는 미상) · 변수 값은 같은 명령의 대입과 source 한
      파일(훅이 도는 지금의 내용), 그리고 훅 프로세스의 환경에서 안다(셸 프로필 · alias 는 모른다) · 함수 · eval 은 따라가지 않는다 ·
      판정기는 파일명으로 가린다(PATH 가림 · 링크 이름은 모른다) · 앞머리 `~` 는 훅의 HOME 으로 푼다(`_tilde`). 원장 인자 ·
      루프 값 · 리다이렉트와 cp · mv 대상은 허용 목록(`_RESOLVED_PATH_RE`)에 맞는 최종 경로일 때만 '풀렸다' 이고, 그 밖은
      '대상 미상' 이다.

    ⛔ "명령에 쓰기 마커가 있다 + 어딘가에 원장 경로가 있다" 로 판정하면 안 된다.
       실측(2026-09-11): 발견 레지스트리에 사건을 기록하는 `cat > "$F" <<EOF` 가
       **본문에 인용한** TKT 원장 2개의 소유로 잡혔다 — 3건 전수 오탐이었고,
       그 결과 무관한 세션이 다시 종료 불가가 됐다. **기록하는 행위가 기록 대상의
       소유를 만들면 안 된다.**
    두 겹으로 막는다 — **데이터** heredoc 본문은 조각에 들지 않고, 남은 명령에서 쓰기 **자리**(shell_tokens.write_sites —
    리다이렉트 · tee · rm · touch · mkdir · cp · mv 대상 · 판정기 `--from-plan` 의 `--out`)에 온 경로만 취한다.
    ⛔ 인터프리터(python · bash -c · node …)와 읽기 표 밖 명령은 코드를 읽지 않고 '대상 미상' 이다(UNKNOWN_NAME_WRITES) —
    `python3 - <<PY … write_text … PY` 로 자기 원장을 만든 세션도 그 쓰기가 돌던 폴더 아래 원장 후보로 막힌다.
    ⛔ 종료 태그가 없는 heredoc 은 토크나이저가 못 읽는다(Unknown) — 그 명령은 '대상 미상' 이다(fail-closed 방향).
    ⛔ `plan.md` 리터럴만으로 조기 반환하지 않는다 — 원장 경로가 변수(`"$L"`)나 source 한 파일에서 오면 명령에
       그 낱말이 없다(F-377 · F-422). 판정기 이름 · `source` 가 하나도 없을 때만 돌아간다.

    - Note: 이 함수는 같은 명령을 두 번 읽는다(명령 전체 · 조각 — 둘 다 같은 write_sites 판정). 되돌림 시험은 한쪽 호출만 바꾸면 다른 쪽이
      같은 원장을 다시 잡아 끝 판정이 그대로인 셀이 있으니, 두 판독이 함께 쓰는 규칙(shell_tokens.write_sites · command_reads 의 READ · WRITE_ARGS)에 건다.
    """
    if not cmd:
        return []
    # 원문 전체를 먼저 읽는다(F-458) — 글자 사전 필터보다 앞이다. 못 읽은 명령은 글자 단서가 이스케이프로 감춰졌을 수 있다
    # (`$'gates/pl\141n.md'`) — 그 명령이 돌던 폴더의 '대상 미상' 이다(fail-closed). ⛔ transcript 줄 사전 필터(TRANSCRIPT_LINE_HINTS)까지 감춘 꼴은 보지 않는다
    full = _write_sites(cmd) if shell_tokens is not None else None
    if full is None:
        if unknown is not None:
            unknown.append((cmd.strip()[:80] or "?", None))
        return []
    if not ("plan.md" in cmd or "gates" in cmd or GATE_CHECK_NAME[:-3] in cmd or SOURCE_ANY_RE.search(cmd) or _hint_env_in(cmd)):
        return []
    # 조각 스캔이 못 보는 자리 — 따옴표 없는 heredoc 본문의 치환은 셸이 실행하고(`cat <<EOF⏎$(printf x > plan.md)⏎EOF`), 함수 본문은 이름으로
    # 불릴 때 돈다(그 안의 cd 를 따라가지 않는다). 그 안의 원장 꼴 · 펼쳐지는 대상은 '대상 미상' · 읽기 표 밖 명령은 '이름 미상'(좁은 후보)이다
    nested_sites = [w for w, c in full if (c.depth or c.deferred) and _risky_site(w)]
    if unknown is not None and any(w is not None for w in nested_sites):
        unknown.append((cmd.strip()[:80] or "?", None))

    segs = shell_tokens.segments(cmd)                  # 맨 바깥 연산자로만 나눈다 — heredoc 본문은 조각에 들지 않는다
    # 정의와 호출이 다른 조각에 있다(`g() {…}; g`) — 조각 i 의 `known` 에는 **앞 조각들이** 맨 바깥 셸에서 정의한 함수만 넘긴다. 같은 이름 함수 면제는 정의 뒤
    # 호출만이고(`tee -a 원장; tee() { :; }` 의 앞선 tee 는 외부 명령이다), 같은 조각 안의 앞뒤는 write_sites 가 위치로 가른다. 정의는 명령 전체에서
    # 가드와 같은 함수로 모은다 — 서브셸 괄호가 조각 경계를 넘고(`(echo; g() { :; }); g`) `|` · `&` 는 조각 경계라(`g() { :; } | cat; g`) 조각마다
    # 따로 읽으면 서브셸 · 파이프라인 칸 · `&` 목록 안 정의가 맨 바깥 것이 된다.
    whole = shell_tokens.lex(cmd)
    defs = shell_tokens.defined_functions(whole)
    starts = [0] + [t.end for t in whole if isinstance(t, shell_tokens.Op) and t.text not in ("(", ")")]   # segments() 와 같은 경계
    funcs_before = [frozenset(n for n, end in defs.items() if end <= s) for s in starts]
    out = []
    cur_dir, cd_next, stack = None, None, []
    marks = _subshell_marks(cmd, len(segs))
    env = {}
    source_missing = False                 # 이 명령이 source 한 파일 중 못 읽은 것이 있다 — 그 뒤 `"$G"` 는 판정기일 수 있다
    spans = _loop_spans(segs)
    # 지원 밖 루프의 몸체 — 반복마다 상태(폴더 · 변수)가 달라질 수 있어 루프 변수를 안 쓰는 원장 인자도 한 값으로 못 정한다(리뷰 R2)
    unbound = {j for s, (_n, e, ok) in spans.items() if not ok for j in range(s + 1, len(segs) if e is None else e)}
    bind = None                            # (이름, 값들, 짝 done index) — 지원 루프의 몸체 안에서만
    for i, seg in enumerate(segs):
        if cd_next is not None:            # 앞 조각의 cd — 그 조각의 리다이렉트는 cd 전 폴더에서 열렸다
            cur_dir, cd_next = cd_next, None
        for _ in range(marks[i - 1][1] if i else 0):
            if stack:
                cur_dir = stack.pop()      # 닫힌 서브셸 — 그 안의 cd 는 뒤로 이어지지 않는다(`(cd a && x); (cd b && …)`)
        stack += [cur_dir] * marks[i][0]
        if bind and i >= bind[2]:
            bind = None
        if i in spans:
            name, end, ok = spans[i]
            vals = [_tilde(_expand(w, env), env) for w in (_words(FOR_RE.match(seg).group(2)) or [])]
            # 원장 모양(`.md`) 값만 · IFS 를 바꾼 명령(source 한 파일 포함 — env 에 남는다)은 단어 경계를 모른다
            if ok and vals and "IFS" not in env and all(_RESOLVED_PATH_RE.match(v) and v.endswith(".md") for v in vals):
                bind = (name, vals, end)
            env[name] = "$" + name             # ⛔ 미상 표식 — 지원 밖 몸체 · done 뒤는 대상 미상(fail-closed)
            continue
        seg = LOOP_DO_RE.sub("", seg) if bind or any(s < i for s in spans) else seg
        mcd = CD_RE.match(seg)
        if mcd:
            d = _tilde(_expand(mcd.group(1), env), env)
            cd_next = d if d.startswith("/") or cur_dir is None else f"{cur_dir}/{d}"   # 상대 cd 는 앞 위치에 쌓인다
        msrc = None if mcd else SOURCE_RE.match(seg)   # cd 조각도 아래 쓰기 자리를 본다(`cd X > 원장` 은 cd 전 폴더에 쓴다)
        if msrc:
            source_missing |= not _source_env(msrc.group(1), env, cur_dir, cwd)
            continue
        masg = ASSIGN_RE.match(seg)
        if masg and not _temp_env_prefix(seg):
            body, pos = re.sub(r"^\s*export\s+", "", seg), 0
            while True:                    # 대입만 있는 명령의 대입을 차례로 — 뒤 대입이 앞 값을 본다(`A=x B=$A/gates`)
                m = _PREFIX_ASSIGN_RE.match(body, pos)
                if not m or m.end() == pos:
                    break
                piece = body[pos:m.end()]
                ma = ASSIGN_RE.match(piece)
                if ma:
                    _assign(piece, ma, env)
                pos = m.end()
        # 단어를 전부 푼 뒤 판정기 인자를 가른다 — 변수로 들어온 옵션(`"$OPT"`)이 원장 자리로 잡히지 않는다. 루프 몸체면 값마다
        words, missed, gate = _words(seg), None, False
        if words is None:
            if unknown is not None and seg.strip():
                unknown.append((seg.strip()[:80], cur_dir))   # 못 읽은 조각 — 판정기를 부르는지 모른다(fail-closed)
            words = []
        for env_v in ([dict(env, **{bind[0]: v}) for v in bind[1]] if bind else [env]):
            call = _gate_call([_tilde(_expand(w, env_v), env_v) for w in words], env_v, unresolved_prog=source_missing)
            gate = gate or call is not None
            if call is None or not call[0] or call[1] is None:
                continue
            path = call[1] if call[1].startswith("/") or not cur_dir else f"{cur_dir}/{call[1]}"
            if not _RESOLVED_PATH_RE.match(path) or not call[2] or i in unbound:   # 허용 목록은 `cd` 접두를 붙인 최종 경로에 건다
                missed = call[1]
            else:
                out.append(path)
        if missed is not None and unknown is not None:
            unknown.append((missed, cur_dir))
        # 쓰기 자리(write_sites) — 대상 글자는 따옴표를 벗긴 그대로이고 펼침은 펼쳐지는 단어(`expands`)만 한다(작은따옴표 `'$W'` 는 글자다)
        sites = _write_sites(seg, fragment=True, known=funcs_before[i]) or []
        # 판정기 호출은 위 _gate_call 이 맡는다(쓰기 여부 · 원장 인자) — 맨 바깥 명령의 미상 자리로 세지 않는다 · `--from-plan` 의 `--out` 값은 쓰기 대상이다
        found = [(w.text, w.expands, w.quoted, bool(c.depth or c.deferred)) for w, c in sites if w is not None]
        if gate:
            found += [(v, bool(re.search(r"[$`]", v)), False, False) for v in _gate_out(words)]
        if UNKNOWN_NAME_WRITES and unknown is not None:
            for w, c in sites:
                if w is None and not (gate and not (c.depth or c.deferred)):   # 읽기 표 밖 — 이름 미상 쓰기(명령에 적힌 원장 글자만 후보)
                    unknown.append(((c.name.text if c.name is not None else seg.strip())[:80], cur_dir, _ledger_lits(cmd, env)))
        for raw, expands, quoted, inner in found:
            for tok in ([_tilde(t, env) for t in _bind_expand(raw, env, bind)] if expands else [raw if quoted else _tilde(raw, env)]):
                if not tok.startswith("/") and cur_dir:
                    tok = f"{cur_dir}/{tok}"
                if not LEDGER_TAIL_RE.search(tok):
                    continue                   # 펼친 뒤에도 원장 모양이 아니다 — 원장 쓰기가 아니다(과차단 금지)
                if _RESOLVED_PATH_RE.match(tok) and i not in unbound and not inner:
                    out.append(tok)
                elif unknown is not None:
                    unknown.append((raw, cur_dir))   # 못 푼 원장 꼴 · 치환 · 함수 본문 안(그 안의 cd 를 모른다)
    if unknown is not None and any(w is None for w in nested_sites):
        unknown.append((cmd.strip()[:80] or "?", None, _ledger_lits(cmd, env)))   # 치환 · 함수 본문 안 읽기 표 밖 명령 — 이름 미상
    return out


def _ledger_lits(cmd: str, env: dict) -> tuple:
    """명령 글자의 원장 경로 토큰을 같은 명령의 대입 · 환경으로 편 것 — 이름 미상 쓰기의 후보는 이 글자가 가리키는 원장뿐이다.

    원문과 토크나이저 단어(따옴표를 벗긴 글자 · 모든 깊이) 둘 다에서 뽑는다 — 따옴표를 이어 붙인 글자(`'…"'$W'/gates/plan.md"…'` ·
    `"$W"/gates/plan.md`)는 원문 정규식이 따옴표에서 끊겨 `/gates/plan.md` 만 남긴다. heredoc 본문은 원문 글자에 그대로 있다.
    """
    ws = shell_tokens.all_words(cmd) if shell_tokens is not None else None
    srcs = [cmd] + ([t for t, _d in ws] if ws is not None and not shell_tokens.is_unknown(ws) else [])
    return tuple(dict.fromkeys(_tilde(_expand(m, env), env) for src in srcs for m in re.findall(_TOKEN, src) + re.findall(_TOKEN, _expand(src, env))))


def _hint_env_in(text: str) -> bool:
    """글자가 값에 원장 단서가 든 훅 환경 변수를 부르는가 — `printf x > "$LEDGER"` 는 펼치기 전 글자에 단서가 없다(r6 ISSUE-008).
    그런 변수가 없으면 늘 False 다(선필터 동작이 그대로다)."""
    if "$" not in text:
        return False
    names = [k for k, v in os.environ.items() if any(h in v for h in TRANSCRIPT_LINE_HINTS[:3])]
    return any(re.search(r"\$\{?" + re.escape(k) + r"\b", text) for k in names)


def _subshell_marks(cmd: str, n: int) -> list:
    """조각(segments)마다 [여는 서브셸 수, 닫는 서브셸 수] — 맨 바깥 `(` · `)` 연산자를 센다(`$(…)` 는 단어 안이라 들지 않는다)."""
    marks, k = [[0, 0] for _ in range(n)], 0
    for t in shell_tokens.lex(cmd):
        if isinstance(t, shell_tokens.Op):
            if t.text in ("(", ")"):
                marks[min(k, n - 1)][t.text == ")"] += 1
            else:
                k += 1
    return marks


def _risky_site(w) -> bool:
    """치환 · 함수 본문 안 쓰기 자리가 원장 소유 후보인가 — 읽기 표 밖 명령 · 펼쳐지는 대상 · 원장 꼴 대상. 장치(/dev/…)와 그 밖 고정 경로는 아니다."""
    if w is None:
        return UNKNOWN_NAME_WRITES
    return (w.expands or bool(LEDGER_TAIL_RE.search(w.text))) and not w.text.startswith("/dev/")


def _gate_out(words: list) -> list:
    """판정기 호출 단어열의 산출 경로 — `--out`(`--from-plan` 원장 · `--verify-scope` 부분 원장) · `--record`(`--verdict-check` 검증
    기록 · F-826). 옵션 이름은 argparse 처럼 접두어도 푼다(`_gate_opt`)."""
    out = []
    for k, a in enumerate(words):
        name, eq, val = a.partition("=")
        if not name.startswith("--") or _gate_opt(name) not in ("--out", "--record"):
            continue
        if eq:
            out.append(val)
        elif k + 1 < len(words):
            out.append(words[k + 1])
    return out


def _expand(token: str, env: dict) -> str:
    """같은 명령(과 그 명령이 source 한 파일) 안의 대입만 푼다 — `$W/gates/plan.md` 형태(실측 #14·#21).

    `$NAME` · `${NAME}` · `${NAME:?…}` 꼴. 명령 안에서 대입하지 않은 이름은 훅 프로세스의 환경(세션이 물려받은 HOME ·
    TMPDIR · 설정 env)에서 찾는다(F-458 — `D="$HOME/…"; cd "$D" && … "$D/gates/plan.md"` 가 대상 미상으로 과차단됐다).
    비었거나 모르는 이름은 그대로 둔다(호출부가 '풀리지 않음' 으로 본다).
    """
    def _one(m):
        name = m.group(1) or m.group(2)
        return env[name] if name in env else (os.environ.get(name) or m.group(0))
    return _VAR_RE.sub(_one, token)


def _same_ledger(token: str, ledger_resolved: Path, cwd: Path) -> bool:
    """transcript 의 경로 토큰이 원장을 가리키는가 — **해석 후** 비교.

    ⛔ 문자열 포함 비교는 심볼릭 링크에서 갈린다 — `find_ledgers` 는 `resolve()` 한
       경로를 주는데 Lead 가 쓴 경로는 미해석이다(macOS `/var` → `/private/var`, 워크트리
       심볼릭). self-test 가 정확히 그 축에서 2/2 실패했다(2026-09-11).
    상대경로는 hook 이 받은 `cwd` 기준으로 푼다 — Lead 의 Bash 는 그 cwd 에서 돈다. 상태 기록(`find_state_records`)도 같은 비교를 쓴다.
    """
    if not token:
        return False
    try:
        cand = Path(token)
        if not cand.is_absolute():
            cand = cwd / cand
        return cand.resolve() == ledger_resolved
    except (OSError, RuntimeError, ValueError):
        return False


def owned_ledgers(transcript_path, ledgers: list, cwd: Path, session: str = "", gcmod=None):
    """이 세션의 transcript 가 **쓴** 원장 집합.

    반환 `(owned:set[Path], note:str)`. transcript 가 없거나 읽을 수 없으면
    `(None, 진단)` — 호출부는 **전 원장을 판정**한다(fail-closed). 소유를 모른다고
    통과시키면 자기 원장의 미충족도 함께 통과한다.
    `session`(훅 입력의 session_id) · `gcmod`(판정기 모듈)가 있으면 대상 미상 쓰기로 넓힌 후보에서 다른 세션의 쓰기 기록만 있는
    원장을 뺀다(F-890 · `_ledger_sessions`). 둘 중 하나라도 없으면 빼지 않는다.

    ⛔ 소유의 정의는 "경로가 등장했다"가 아니라 "그 경로에 썼다"다. 진단 세션이
       `grep` 결과나 hook 피드백으로 남의 원장 경로를 출력하는 것은 흔하다.
    - Note: transcript 해석(`_scan_writes` — 원장과 무관한 쓰기 사건)과 원장 대조를 나눈다. 대조는 원장마다 집합 조회 · 폴더 접두
      비교뿐이다 — 원장마다 명령을 다시 토큰화하던 판은 원장 55 × 미상 쓰기 1,000 에서 Stop 하나가 58초였다(F-904).
    """
    if not transcript_path:
        return None, "transcript_path 없음 — 소유 판정 불가, 전 원장 판정"
    tp = Path(str(transcript_path))
    if not tp.is_file():
        return None, f"transcript 를 찾을 수 없다({tp.name}) — 전 원장 판정"
    resolved = {}
    for led in ledgers:
        try:
            resolved[led] = led.resolve()
        except (OSError, RuntimeError):
            resolved[led] = led
    try:
        direct, unknown, done_at = _scan_writes(tp, cwd)
    except OSError as exc:
        return None, f"transcript 읽기 실패({type(exc).__name__}) — 전 원장 판정"
    seen = {}

    def rs(p: Path):
        """`p.resolve()` — 실패는 None. 이 호출 안에서만 기억한다(다음 Stop 에는 심볼릭 링크가 바뀌었을 수 있다)."""
        if p not in seen:
            try:
                seen[p] = p.resolve()
            except (OSError, RuntimeError, ValueError):
                seen[p] = None
        return seen[p]

    def at(tok: str, base):
        """`_same_ledger(tok, 원장, base)` 의 왼쪽 — 해석한 후보 경로(빈 글자 · 못 푼 경로는 None: 어느 원장과도 같지 않다)."""
        if not tok:
            return None
        cand = Path(tok)
        return rs(cand if cand.is_absolute() else Path(base) / cand)

    hit = {at(t, b) for t, b in direct}
    owned = {led for led, res in resolved.items() if res in hit}
    if unknown and len(owned) < len(ledgers):
        # ⛔ 원장을 쓰는 판정기 호출인데 어느 원장인지 모른다 — 조용히 '다른 세션의 원장' 으로 보내면 그 쓰기의 미충족이
        #    통과한다(F-377 · F-422 — fail-open 의 비용은 한도가 없고, fail-closed 의 비용은 루프 방어가 1회로 묶는다).
        #    F-554 — 후보는 **그 쓰기가 돌던 폴더 아래 원장** + **그 명령 글자에 적힌 원장 경로 리터럴을 그 폴더 기준으로 푼 원장**
        #    (`L=$(realpath ../w/gates/plan.md)` 처럼 `..` 이나 명령 치환으로 폴더 밖을 가리켜도 글자가 남는다). 둘 다 아닌 원장은
        #    막지 않는다 — 남의 원장으로 종료를 막지 않는다. 잔존: 경로를 글자로 쓰지 않은 폴더 밖 쓰기(`$(find ..)`)
        #    F-554 리뷰 — 폴더는 같은 명령의 `cd` 를 반영하고(못 푼 cd · 글롭 cd 는 전 원장), 명령에 적힌 폴더 경로
        #    (`..` · 절대 · `~/` — `$(find ../w …)` · `$(find /abs/w …)`) 아래 원장도 후보다(`./../w` 도 — 정규화한 경로). 폴더를 변수로만 넘긴 검색(`$(find "$X" …)`)은 전 원장 후보다(F-554 r3)
        #    쓰기 시각 — 그 쓰기가 적힌 줄의 시각(여유 UNKNOWN_WRITE_SLACK_S 를 뺀 값) 뒤에 한 번도 고쳐지지 않은 원장은 그 쓰기가 쓴
        #    원장일 수 없다 — 후보에서 뺀다. 같은 원장을 가리키는 미상 쓰기 중 하나라도 '그 뒤 고침' 이거나 시각을 모르면 후보다(fail-closed)
        pre, hits = {}, []
        for _t, bs, c, lits, ts, bg, tid in unknown:
            k = (bs, c, lits)                   # 같은 명령 · 폴더면 후보도 같다 — 한 번만 만든다
            if k not in pre:
                pre[k] = _unknown_matcher(bs, c, lits, at, rs)
            hits.extend((led, ts, bg, done_at.get(tid)) for led, res in resolved.items() if _matcher_hits(pre[k], res, rs))
        touched = {led for led, ts, _bg, _d in hits if _touched_since(resolved[led], ts)}
        real = [(led, bg) for led, ts, bg, done in hits if _touched_since(resolved[led], ts) and _explained(resolved[led], ts, bg, done)]
        cand = {led for led, _bg in real}
        # F-1322 — 백그라운드 쓰기는 끝나는 시각을 몰라 그동안 바뀐 옆 원장까지 후보가 된다. 그것만으로 후보가 된 원장은 이 세션이 그 작업
        #    폴더를 도구 입력에서 한 번이라도 썼을 때만 남긴다
        only_bg = cand - owned - {led for led, bg in real if not bg}
        here = {rs(Path(b)) for _t, bs, *_ in unknown for b in bs or ()}   # 그 쓰기가 작업 폴더 안에서 돌았으면 쓴 것이다 — 폴더 링크로 들어갔으면 도구 줄에 링크 이름만 있다
        cand -= _never_used(tp, {led: d for led in only_bg for d in [resolved[led].parent.parent] if not any(b and d in (b, *b.parents) for b in here)})
        stale = len({led for led, _ts, _bg, _d in hits} - touched - owned)
        foreign = len(touched - cand - owned)
        # F-890 — 작업 루트를 함께 쓰는 동시 세션의 원장이 '그 폴더 아래 · 그 쓰기 뒤 바뀜' 으로 후보가 됐다. 다른 세션의 쓰기 기록
        #    (index.md 세션 줄 · gate-events session)이 있고 이 세션의 기록은 없는 원장은 뺀다 — 막지 않는 목록(남의 원장)으로 간다.
        #    ⛔ 이 세션의 기록도 있으면 남긴다(같은 원장을 이어 쓴 세션) · 표지를 모르면(없음 · 못 읽음 · 세션 id 없음) 지금처럼 후보다
        theirs = set()
        if session:
            for led in cand - owned:
                ids = _ledger_sessions(resolved[led], gcmod, session)
                if ids and session not in ids:
                    theirs.add(led)
        cand -= theirs
        sample = ", ".join(sorted({u[0] for u in unknown})[:3])
        return owned | cand, (f"대상 미상 쓰기 {len(unknown)}건(원장 인자 {sample} 를 풀지 못했다) — 그 쓰기가 돌던 폴더(cd 반영) 아래 · "
                              f"명령에 적힌 원장 경로 · 폴더 아래로 원장 {len(cand)}개를 이 세션 원장으로 판정한다(그 밖의 원장은 막지 않는다"
                              + (f" · 그 쓰기 뒤 바뀌지 않은 원장 {stale}개는 후보에서 뺐다" if stale else "")
                              + (f" · 마지막 변경이 이 세션의 쓰기로 설명되지 않는 원장 {foreign}개(이 세션이 멈춰 있던 동안 바뀜)는 후보에서 뺐다" if foreign else "")
                              + (f" · 다른 세션의 쓰기 기록(index.md 세션 줄 · gate-events session)만 있는 원장 {len(theirs)}개는 후보에서 뺐다" if theirs else "")
                              + ")")
    return owned, ""


def _scan_writes(tp: Path, cwd: Path):
    """transcript 의 쓰기 사건 — `(직접 쓰기 {(경로 글자, 그 쓰기의 폴더)}, 대상 미상 쓰기 [(인자, 폴더들 | None, 명령, 원장 글자 | None,
    시각, 백그라운드, tool_use id)], 결과 줄 시각 {tool_use id: epoch})`. 원장 목록과 무관하다 — 원장 대조는 `owned_ledgers` 가 한다.
    `OSError` 는 그대로 올린다(호출부가 '읽기 실패 — 전 원장 판정' 으로 받는다).

    `SCAN_MIN_BYTES` 이상이면 앞 Stop 의 해석(`SCAN_DIR`)을 이어받아 **덧붙은 바이트만** 읽는다(F-904). 끝의 반쯤 쓰인 줄은 이번 실행에서
    해석하고 바이트로 남겨 다음 Stop 이 새 바이트 앞에 붙인다. 해석이 Stop 마다 바뀔 수 있는 상태에 기대는 줄 — source 한 파일의
    **지금** 내용 · 훅의 `PWD` · 줄에 cwd 가 없어 쓰는 훅 cwd — 은 해석 대신 줄을 두고 Stop 마다 다시 푼다(`_scan_line`).
    캐시의 어떤 실패도 처음부터 읽는다.
    - Important: 전제 — Claude Code transcript 는 덧붙이기만 한다.
    ponytail: 모든 원장을 직접 쓴 뒤에도 끝까지 읽는다(앞 판은 그 자리에서 멈췄다 — 결과는 같다). 원장이 여럿인 트리에서는 그 멈춤이
    발화하지 않고, 비용은 캐시를 못 쓰는 Stop(첫 Stop · 코드나 환경이 바뀐 뒤 · 8MiB 미만)마다 전체 판독 한 번이다(420MB 2.2초) —
    그 판독이 예산을 넘기면 조기 종료를 되살린다
    ponytail: 같은 inode 에서 offset 앞을 고쳐 쓰면 옛 해석을 쓴다 — 잡으려면 offset 앞 바이트(지문)를 다시 읽어야 하고 그러면
    '덧붙인 바이트만 읽는다' 가 깨진다. 덧붙이기가 아닌 transcript 가 생기면 지문 재읽기로 올린다
    """
    with tp.open("rb") as fh:
        st = os.fstat(fh.fileno())
        key = _scan_key(tp, st) if st.st_size >= SCAN_MIN_BYTES else None
        got = _scan_load(key, st) if key is not None else None
        acc, start, pend = got if got is not None else ((set(), [], {}, []), 0, b"")
        fh.seek(start)
        for raw in fh:
            if pend:
                raw, pend = pend + raw, b""
            if not raw.endswith(b"\n"):
                pend = raw                  # 끝의 반쯤 쓰인 줄 — 저장 뒤 이번 실행에만 해석한다
                break
            _scan_raw(raw, cwd, acc)
        end = fh.tell()
    if key is not None and shell_tokens is not None:
        _scan_save(key, acc, end, pend)     # 토크나이저를 못 불러온 실행의 해석(명령이 전부 대상 미상)은 남기지 않는다 — 키가 같아 굳는다
    if pend:
        _scan_raw(pend, cwd, acc)
    direct, unknown, done_at, later = acc
    for line in later:
        _scan_line(line, cwd, acc, live=True)
    return direct, unknown, done_at


def _scan_key(tp: Path, st) -> dict:
    """캐시 키 — 같은 파일(연 fd 의 dev · ino) · 같은 코드 · 같은 환경이어야 앞 해석이 지금도 같다
    (`_bash_write_targets` 는 명령 · 폴더 · 환경 · source 파일 · 가드 쓰기 자리의 함수다). 훅 cwd · `SCAN_ENV_SKIP` · source 파일은
    키 밖이다 — 그것에 기대는 줄은 `_scan_line` 이 Stop 마다 다시 푼다(세션 cwd 가 바뀌어도 캐시를 이어받는다)."""
    code = hashlib.sha256()
    for p in (Path(__file__), *(Path(__file__).with_name(n) for n in ("shell_tokens.py", "command_reads.py"))):
        try:
            code.update(p.read_bytes())
        except OSError:
            code.update(b"?")
    env = hashlib.sha256(json.dumps(sorted(kv for kv in os.environ.items() if kv[0] not in SCAN_ENV_SKIP)).encode()).hexdigest()
    return {"path": str(tp), "dev": st.st_dev, "ino": st.st_ino, "code": code.hexdigest(), "env": env}


def _scan_file(key: dict) -> Path:
    return SCAN_DIR / (hashlib.sha256(key["path"].encode()).hexdigest()[:24] + ".json")


def _scan_load(key: dict, st):
    """앞 Stop 의 해석 `(acc, 읽은 끝, 끝 조각)` — 키가 같고 읽은 끝 ≤ 지금 크기일 때만. 아니면 None(처음부터 읽는다)."""
    try:
        d = json.loads(_scan_file(key).read_text(encoding="utf-8"))
        if d["key"] != key or type(d["offset"]) is not int or not 0 < d["offset"] <= st.st_size:
            return None
        acc = ({(t, b) for t, b in d["direct"]},
               [(t, None if bs is None else tuple(bs), c, None if lits is None else tuple(lits), ts, bg, tid)
                for t, bs, c, lits, ts, bg, tid in d["unknown"]],
               dict(d["done_at"]), list(d["later"]))
        return acc, d["offset"], base64.b64decode(d["tail"])
    except Exception:                                  # noqa: BLE001 — 캐시의 어떤 실패(없음 · 손상 · 꼴)도 처음부터 읽는다(F-904)
        return None


def _scan_save(key: dict, acc, offset: int, tail: bytes) -> None:
    """해석을 `SCAN_DIR` 에 — 임시 파일(mkstemp 0600) + `os.replace`. 실패는 넘긴다(다음 Stop 이 처음부터 읽을 뿐). 쓸 때 `SCAN_KEEP_S` 지난 파일을 지운다.
    ponytail: 미상 쓰기마다 명령 원문을 따로 둔다(한 명령의 미상 쓰기가 여럿이면 원문이 겹친다) — 실측 최대 세션(411MB · 미상 1,009건)에서
    캐시 2.7MB · 이어받는 Stop 16ms. 원문이 MB 급인 명령이 잦아지면 명령 표 + 색인으로 바꾼다
    """
    tmp = None
    try:
        SCAN_DIR.mkdir(mode=0o700, parents=True, exist_ok=True)
        direct, unknown, done_at, later = acc
        blob = json.dumps({"key": key, "offset": offset, "tail": base64.b64encode(tail).decode("ascii"),
                           "direct": list(direct), "unknown": unknown, "done_at": done_at, "later": later})
        fd, tmp = tempfile.mkstemp(dir=str(SCAN_DIR), prefix=".scan.", suffix=".tmp")
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(blob)
        os.replace(tmp, _scan_file(key))
        tmp = None
        cut = time.time() - SCAN_KEEP_S
        for f in SCAN_DIR.iterdir():
            if f.stat().st_mtime < cut:
                f.unlink()
    except (OSError, ValueError, TypeError):
        pass
    finally:
        if tmp is not None:
            with contextlib.suppress(OSError):
                os.unlink(tmp)


def _scan_raw(raw: bytes, cwd: Path, acc) -> None:
    if b'"tool_use"' in raw or b'"tool_result"' in raw:   # 둘 다 없는 줄은 `_scan_line` 이 아무 일도 하지 않는다 — 디코드를 건너뛴다
        _scan_line(raw.decode("utf-8", "replace"), cwd, acc)


def _scan_line(line: str, cwd: Path, acc, live: bool = False) -> None:
    """transcript 한 줄의 쓰기 사건을 `acc`(직접 · 미상 · 결과 줄 시각 · 나중에 풀 줄)에 더한다.

    해석이 Stop 마다 바뀔 수 있는 줄 — 훅의 `PWD` 를 부르는 줄 · cwd 가 없는 줄 · source 를 읽은 줄 — 은 더하지 않고 줄째 `later` 에
    둔다(캐시에 남아 Stop 마다 `live` 로 다시 푼다). `live` 는 그 재해석이다 — 다시 미루지 않는다."""
    direct, unknown, done_at, later = acc
    m_ts = EVENT_TS.search(line) if '"tool_result"' in line else None   # F-757 — 결과 줄 시각(tool_use id 짝)
    if m_ts:
        t_ev = _event_time(m_ts.group(1))
        if t_ev is not None:                # 병렬 도구 결과가 먼저 와도 그 쓰기의 짝 결과로 끝 시각을 찾는다(GPT 리뷰 P2)
            for tid in TOOL_RESULT_ID.findall(line):
                done_at.setdefault(tid, t_ev)
    if not live and '"tool_use"' in line and _PWD_REF.search(line):
        later.append(line)                  # 선필터 · 변수 풀이가 훅의 PWD(세션 cwd 를 따른다)를 읽는다
        return
    if not _line_may_write(line):
        return
    try:
        ev = json.loads(line)
    except ValueError:
        return
    if not isinstance(ev, dict) or ev.get("type") != "assistant":
        return
    msg = ev.get("message") or {}
    content = msg.get("content") if isinstance(msg, dict) else None
    if not isinstance(content, list):
        return
    # F-554 — 상대 경로는 그 명령이 돌던 폴더(transcript 줄의 `cwd` — Bash 작업 폴더는 호출 사이에 이어진다)로 푼다.
    #    훅이 받은 cwd 로 풀면 앞 호출에서 `cd` 한 뒤의 `gates/plan.md` 가 엉뚱한 원장을 가리킨다
    ev_cwd = ev.get("cwd")
    fixed = isinstance(ev_cwd, str) and ev_cwd.startswith("/")
    if not (fixed or live):
        later.append(line)                  # 줄에 cwd 가 없어 훅 cwd 로 푼다 — 훅 cwd 는 세션 cwd 를 따라 바뀐다
        return
    base = Path(ev_cwd) if fixed else cwd
    ev_ts = _event_time(ev.get("timestamp"))   # 대상 미상 쓰기의 후보를 그 쓰기 뒤에 고쳐진 원장으로 좁힌다(못 읽으면 None)
    n0, d_new, u_new = _SOURCE_READS[0], set(), []
    for blk in content:
        if not (isinstance(blk, dict) and blk.get("type") == "tool_use"):
            continue
        name = blk.get("name")
        inp = blk.get("input") or {}
        if not isinstance(inp, dict):
            continue
        if name in WRITE_TOOLS:
            d_new.add((str(inp.get("file_path") or ""), str(base)))
        elif name == "Bash":
            _add_bash(str(inp.get("command") or ""), base, ev_ts, inp.get("run_in_background") is True, blk.get("id"), d_new, u_new)
    if _SOURCE_READS[0] != n0 and not live:
        later.append(line)                  # source 를 실제로 읽었다(`do source` 꼴 포함) — 그 파일의 지금 내용으로 Stop 마다 다시 푼다
        return
    direct |= d_new
    unknown.extend(u_new)


def _add_bash(cmd_s: str, base: Path, ev_ts, bg: bool, tid, direct: set, unknown: list) -> None:
    """Bash 명령 하나의 쓰기 사건 — 쓰기 대상으로 지목한 경로는 `direct` 에, 원장 인자를 풀지 못한 쓰기는 `unknown` 에."""
    unk = []
    for t in _bash_write_targets(cmd_s, base, unk):
        direct.add((t, str(base)))
    for t, d, *lits in unk:
        # 같은 명령의 cd 를 반영한 폴더를 기준에 더한다(원래 폴더는 남긴다 — 후보를 줄이지 않는다).
        # cd 대상을 못 풀었으면 그 쓰기가 어디서 돌았는지 모른다 — None 은 전 원장(fail-closed)
        bs = (base,) if d is None else None if re.search(r"[$`*?\[]", d) else \
            (base, Path(d) if d.startswith("/") else base / d)
        unknown.append((t, None if bs is None else tuple(str(b) for b in bs), cmd_s,
                        tuple(lits[0]) if lits else None, ev_ts, bg, tid))


# 명령 글자 속 원장 경로 리터럴 — 변수 · 따옴표 · 명령 치환 경계에서 끊는다(`$D/gates/plan.md` 의 `$D` 는 들어오지 않는다)
LEDGER_LITERAL = re.compile(r"[^\s'\"=;&|()<>`$]*plan(?:\.draft)?\.md")


def _unknown_matcher(bases, cmd: str, lits, at, rs):
    """미상 쓰기 한 건이 후보로 만드는 원장 — 원장과 무관한 몫을 한 번 계산한다. None 은 전 원장 · 아니면 `(해석한 원장 경로 집합,
    해석한 폴더들)` 이고 원장은 `_matcher_hits` 가 대조한다. `bases` None 은 어디서 돌았는지 모르는 쓰기다. `at` · `rs` 는
    `owned_ledgers` 한 호출의 해석 캐시다(`at(글자, 폴더)` = `_same_ledger` 의 후보 경로 · `rs(경로)` = 해석).

    폴더 후보는 명령의 모든 깊이 단어(공용 토크나이저 — 치환 안 포함 · `--root=../w` 의 `=` 뒤 포함 · 단어 안 절대 · `..` 조각 —
    `bash -c 'cd /tmp; …'`)를 정규화한 경로가 `..` 로 시작하거나 절대 · `~/` 인 것이다 — `./../w` 처럼 `..` 이 첫 마디가 아니어도
    같다(ISSUE-202601). 치환 안 단어가 풀리지 않은 변수 · 치환이면(`$(find "$X" …)`) 그 폴더를 모르므로 전 원장이 후보다. 명령을
    못 읽어도 전 원장이다(fail-closed · F-458).
    `lits` 가 있으면 이름 미상 쓰기(읽기 표 밖 명령 — 인터프리터 · 표 밖 명령)다 — 폴더 아래 전부가 아니라 원장 경로 글자(`lits` ·
    리터럴)를 그 쓰기의 폴더(cwd · cd 대상 · 명령에 적힌 폴더)에 붙여 원장과 같아질 때만 후보다. 폴더 아래 전부로 넓히면 작업 폴더의
    부모에서 도는 세션이 무관한 원장 전부에 막힌다(소유 재생 실측 — 17세션 중 5세션이 원장 31개 전부).
    ponytail: 같은 명령의 대입(`X=../w; $(find "$X" …)`)은 따라가지 않는다 — 전 원장 쪽으로 넓게 막는다 · 이름 미상 쓰기가 원장 경로를
    글자로 쓰지 않으면(스크립트 안에서 조립) 후보가 없다
    """
    named = lits is not None
    if bases is None:
        if not named or any(not os.path.isabs(x) for x in lits):
            return None                            # 어디서 돌았는지 모르는데 상대 원장 글자가 있다 — 어느 원장인지 모른다
        bases = ()
    bases = tuple(Path(b) for b in bases)
    ws = shell_tokens.all_words(cmd) if shell_tokens is not None else None
    if ws is None or shell_tokens.is_unknown(ws):
        return None
    ups = []
    for text, depth in ws:
        if depth and re.search(r"[$`]", _expand(text, {})) and not named:
            return None
        parts = {text, text.split("=", 1)[-1]} | set(re.findall(r"(?:^|[\s;&|(=:'\"])((?:/|\.\./|~/)[^\s;&|()<>'\"]*)", text))
        for part in parts:
            p = os.path.normpath(os.path.expanduser(part)) if part else ""
            if p == ".." or p.startswith("../") or (p.startswith("/") and p != "/"):
                ups.append(p)
    all_lits = LEDGER_LITERAL.findall(cmd) + list(lits or ())
    if named:
        return {at(x, f) for x in all_lits for f in list(bases) + [b / u for b in bases or (Path("/"),) for u in ups]}, ()
    dirs = (rs(d) for d in list(bases) + [b / u for b in bases for u in ups])
    return {at(x, b) for b in bases for x in all_lits}, tuple(d for d in dirs if d is not None)


def _matcher_hits(m, res: Path, rs) -> bool:
    """`_unknown_matcher` 의 결과가 원장 `res` 를 후보로 만드는가 — 폴더 비교는 `_under` 와 같다(해석한 경로의 마디 접두)."""
    if m is None:
        return True
    exact, dirs = m
    if res in exact:
        return True
    r = rs(res) if dirs else None
    return r is not None and any(r.parts[:len(d.parts)] == d.parts for d in dirs)


def _event_time(raw) -> float | None:
    """transcript 줄의 `timestamp`(ISO 8601 · 끝 `Z` 는 UTC) → epoch 초. 없거나 · 문자열이 아니거나 · 못 읽거나 · 시간대가 없으면 None —
    시간대 없는 시각을 이 머신의 지역 시각으로 읽으면 그 쓰기의 시각이 몇 시간 뒤로 밀려 자기 원장이 후보에서 빠질 수 있다."""
    if not isinstance(raw, str):
        return None
    text = raw.strip()
    try:
        dt = datetime.fromisoformat(text[:-1] + "+00:00" if text.endswith("Z") else text)
    except ValueError:
        return None
    return dt.timestamp() if dt.tzinfo is not None else None


# 사건 줄의 시각 — 쓰기 줄 밖(도구 결과 · 사용자 · 알림)도 센다. 줄 전체를 파싱하지 않는다(스캔 비용)
EVENT_TS = re.compile(r'"timestamp"\s*:\s*"([^"]+)"')
TOOL_RESULT_ID = re.compile(r'"tool_use_id"\s*:\s*"([^"]+)"')


def _explained(path: Path, ts, background: bool, done) -> bool:
    """F-757 — 원장의 마지막 변경이 이 쓰기로 설명되는가: 수정 시각 ≤ 그 쓰기의 결과 줄(tool_use id 짝) 시각 + `UNKNOWN_WRITE_SLACK_S`.
    결과가 온 뒤(이 세션이 그 쓰기를 끝낸 뒤) 원장이 바뀌었으면 다른 세션의 변경이다. 다른 도구의 결과 줄은 끝 시각이 아니다 — 병렬
    도구가 먼저 끝나도 이 쓰기는 아직 돌 수 있다(GPT 리뷰 P2).
    시각 미상 · 백그라운드 쓰기(끝나는 시각을 모른다) · 짝 결과 없음 · 수정 시각을 못 읽음은 True(지금처럼 후보 — fail-closed).
    """
    if ts is None or background or done is None:
        return True
    try:
        return os.stat(path).st_mtime <= done + UNKNOWN_WRITE_SLACK_S
    except OSError:
        return True


def _never_used(tp: Path, dirs: dict) -> set:
    """이 세션이 도구 입력(명령 · 파일 경로)이나 그 줄의 작업 폴더로 한 번도 쓰지 않은 작업 폴더의 키 — 폴더 이름이 도구 사용 줄에 글자로 없다(F-1322).
    원장을 변수로만 부르고 그 폴더를 한 번도 적지 않은 세션은 옆 세션과 가를 수 없어 여기 든다.
    도구 결과 · 훅 되먹임에 나온 이름은 쓴 것이 아니다. 못 읽으면 빈 집합(빼지 않는다 — fail-closed)."""
    left = dict(dirs)
    try:
        with tp.open(encoding="utf-8", errors="replace") as fh:
            for line in fh if left else ():
                if '"tool_use"' in line:
                    left = {k: d for k, d in left.items() if d.name not in line}
                    if not left:
                        break
    except OSError:
        return set()
    return set(left)


def _touched_since(path: Path, ts) -> bool:
    """원장이 그 쓰기 시각(`ts` — epoch 초) 뒤에 고쳐졌는가 — 수정 시각 ≥ `ts` − `UNKNOWN_WRITE_SLACK_S`. `ts` 가 None 이거나 원장
    수정 시각을 못 읽으면 True(지금처럼 후보 — fail-closed).

    - Warning: 쓰기 뒤에 수정 시각을 과거로 되돌린 원장(`cp -p` · `touch -d` · 체크아웃)과 원본의 수정 시각을 그대로 가져온 원장(`mv` ·
      `rsync -a` · `tar -x` — 오래된 초안을 원장 자리로 옮긴 꼴)은 False 다 — 받아들인 놓침 칸이다.
    """
    if ts is None:
        return True
    try:
        return os.stat(path).st_mtime >= ts - UNKNOWN_WRITE_SLACK_S
    except OSError:
        return True


# 원장의 세션 표지(F-890) — `{WORK_DIR}/index.md` 머리(첫 `## ` 앞)의 `세션: <id>` 줄(modules/context-artifacts.md) · 원장 옆 gate-events 의
# `session`(판정기 append_events — 둘 다 CLAUDE_CODE_SESSION_ID). id 꼴이 아닌 값(`모름` · 자리 표시)은 표지가 아니다
INDEX_SESSION_RE = re.compile(r"^세션:\s*`?([A-Za-z0-9][A-Za-z0-9_.-]*)`?\s*$")
SESSION_ID_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]*")
INDEX_HEAD_MAX_BYTES = 4096


def _ledger_sessions(ledger: Path, gcmod, session: str = ""):
    """원장에 남은 쓰기 세션 id 집합(F-890) — `{WORK_DIR}/index.md` 머리의 `세션:` 줄 + 원장 옆 gate-events 가운데 이 원장(정규 경로
    해시 — 판정기 `sha` · `events_path`) 줄의 `session`. 없는 파일 · 키 없는 줄 · id 꼴이 아닌 값은 표지가 아니다.
    파일을 못 읽거나 판정기 함수가 없으면 None(모른다) — 한쪽만 읽으면 이 세션의 표지를 놓친 채 남의 표지만 볼 수 있다."""
    out = set()
    try:
        idx = ledger.parent.parent / "index.md"
        if idx.is_file():
            with idx.open("rb") as fh:
                head = fh.read(INDEX_HEAD_MAX_BYTES).decode("utf-8", "replace")
            for line in head.splitlines():
                if line.startswith("## "):
                    break
                m = INDEX_SESSION_RE.match(line.strip())
                if m:
                    out.add(m.group(1))
        events, key = getattr(gcmod, "events_path", None), getattr(gcmod, "sha", None)
        if not (callable(events) and callable(key)):
            return None
        ev, h = events(ledger), key(str(ledger))
        if ev.is_file():
            with ev.open(encoding="utf-8", errors="replace") as fh:
                for line in fh:
                    try:
                        row = json.loads(line)
                    except ValueError:
                        continue
                    sid = row.get("session") if isinstance(row, dict) and row.get("ledger") == h else None
                    # 확정 표지(type finalize)는 이 세션 것일 때만 센다 — 앞선 plan 세션의 확정 표지를 '남의 원장' 근거로 세면
                    #    판정기 밖 쓰기(cp · >)로 이어 쓴 원장이 빠진다(확정 표지가 생기기 전에는 표지 없음 → 후보였다)
                    if row.get("type") == "finalize" and sid != session:
                        continue
                    if isinstance(sid, str) and SESSION_ID_RE.fullmatch(sid.strip()):
                        out.add(sid.strip())
    except Exception:                                  # noqa: BLE001 — 표지를 모르면 빼지 않는다(지금처럼 후보 — fail-closed)
        return None
    return out


def _under(path: Path, base: Path) -> bool:
    """`path` 가 `base` 폴더 아래인가 — 둘 다 해석 후 비교(심볼릭 · `/var` → `/private/var`)."""
    try:
        Path(path).resolve().relative_to(Path(base).resolve())
        return True
    except (OSError, RuntimeError, ValueError):
        return False


def _line_may_write(line: str) -> bool:
    """transcript 한 줄이 원장 쓰기 tool_use 일 수 있는가 — JSON 파싱 전 값싼 선필터."""
    if '"tool_use"' not in line:
        return False
    if any(h in line for h in TRANSCRIPT_LINE_HINTS):
        return True
    return '"Bash"' in line and (SOURCE_LINE_RE.search(line) is not None or _hint_env_in(line))


DRIFT_LINE_RE = re.compile(r"^\s*DRIFT (\S+): 도구 부재 — (.+?) \(")


def _ids_line(head: str, shown: list, rest: int) -> str:
    text = f"{head} — {', '.join(shown)}" if shown else head
    if rest > 0:
        text += (" " if shown else " — ") + f"…외 {rest}건"
    return text


def _unmet_summary(out: list) -> str:
    """`--status` 의 마지막 `UNMET: n (…)` 줄과 그 아래 미충족 id 목록을 한 줄로 만든다.

    ⛔ 마지막 줄만 싣던 구판은 미충족이 둘 이상이면 앞의 id 를 사유에서 뺐다(F-360).
    id 는 `UNMET_IDS_SHOWN` 개까지, 그리고 요약이 `SUMMARY_MAX_CHARS` 안에 드는 만큼만 싣고
    나머지는 `…외 N건` 으로 센다 — 자르기 뒤에도 표시 id 수 + N = n 이 맞는다.
    `UNMET:` 줄이 없으면(충족 · 인프라 · 계약 위반 · 판정기 고장) 빈 문자열 — 호출부가 끝 줄로 간다.
    """
    idx = next((i for i in range(len(out) - 1, -1, -1) if UNMET_LINE_RE.match(out[i])), None)
    if idx is None:
        return ""
    head = out[idx].strip()
    total = int(UNMET_LINE_RE.match(out[idx]).group(1))
    ids = []
    for l in out[idx + 1:]:   # 연속된 id 줄만 — 판정기가 목록 뒤에 다른 줄을 더해도 id 로 섞지 않는다
        m = UNMET_ID_RE.match(l)
        if not m or len(ids) >= total:
            break
        ids.append(m.group(1))
    # 환경 드리프트(F-291) — 기록은 met 인데 선언 도구가 없는 게이트. 일반 미충족과 할 일이 다르다(도구를 되살린다)
    drift = [m for m in (DRIFT_LINE_RE.match(l) for l in out) if m]
    tail = ""
    if drift:
        tools = list(dict.fromkeys(t.strip() for m in drift for t in m.group(2).split(",")))
        tail = f" · 환경 드리프트 {len(drift)}(도구 부재: {', '.join(tools[:3])}{' …' if len(tools) > 3 else ''})"
    shown = []
    for gid in ids[:UNMET_IDS_SHOWN]:
        if len(_ids_line(head, shown + [gid], total - len(shown) - 1)) + len(tail) > SUMMARY_MAX_CHARS:
            break
        shown.append(gid)
    return _ids_line(head, shown, total - len(shown)) + tail


def judge(checker: Path, ledger: Path, budget_left: float):
    """판정기를 `--status` 로 부른다 — CHECK 재실행 없음.

    반환: (exit_code, 요약 한 줄). 미충족이면 `UNMET:` 줄 + id 목록, 아니면 출력의 끝 줄.
    exit 는 판정기 계약을 그대로 쓴다 (0 충족 · 1 미충족 · 2 인프라 · 3 원장 계약 위반).
    시간 초과는 `JUDGE_TIMEOUT` — 호출부가 예산이 끊은 것(미판정)과 판정기 자체 상한(인프라)을 가른다.
    """
    timeout = min(CHECK_TIMEOUT_S, max(1.0, budget_left))
    try:
        proc = subprocess.run(
            [sys.executable, str(checker), "--status", str(ledger)],
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
            stderr=subprocess.PIPE, timeout=timeout,
        )
    except subprocess.TimeoutExpired:
        return JUDGE_TIMEOUT, f"판정기 시간 초과({timeout:.1f}초)"
    except (OSError, subprocess.SubprocessError):
        return None, "판정기 호출 실패"
    out = (proc.stdout or b"").decode("utf-8", "replace").strip().splitlines()
    err = (proc.stderr or b"").decode("utf-8", "replace").strip().splitlines()
    tail = _unmet_summary(out) or (out[-1] if out else "") or (err[-1] if err else "")
    return proc.returncode, tail[:SUMMARY_MAX_CHARS]


def _cap_reason(body: list, footer: list, more: str) -> str:
    """차단 사유를 `REASON_MAX_CHARS` 안으로 — 넘치면 본문 끝 줄부터 빼고 `…외 N줄 생략` 한 줄을 남긴다.

    ⛔ 안내(footer — ABANDON 출구 · 판정 명령)는 빼지 않는다. 길어도 다음 행동은 보여야 한다.
    본문은 계약 위반 → 미충족 → 진단 순이라 끝에서 빼면 진단이 먼저 빠진다.
    """
    text = "\n".join(body + footer)
    if len(text) <= REASON_MAX_CHARS:
        return text
    for keep in range(len(body) - 1, -1, -1):
        text = "\n".join(body[:keep] + [f"…외 {len(body) - keep}줄 생략 {more}"] + footer)
        if len(text) <= REASON_MAX_CHARS:
            return text
    return text[:REASON_MAX_CHARS]


def main() -> int:
    started = time.monotonic()
    try:
        raw = sys.stdin.read()
    except OSError:
        return _pass("stdin 읽기 실패")
    try:
        payload = json.loads(raw) if raw.strip() else {}
    except ValueError:
        return _pass("입력이 JSON 이 아니다")
    if not isinstance(payload, dict):
        return _pass("입력이 객체가 아니다")

    event = payload.get("hook_event_name")
    if event is not None and event not in HOOK_EVENTS:
        return _pass()          # 다른 이벤트에 잘못 배선됐다 — 조용히 통과

    if os.environ.get("FZ_GATES_OFF") == "1":
        return _pass("FZ_GATES_OFF=1 — 판정 생략")

    code = _gate_verdict(payload, started)
    sweep_session(payload, started, code)   # 게이트 판정 뒤 · 모든 정상 종료 경로 — 자기 예외 경계 안(종료 코드 · 사유를 바꾸지 못한다)
    return code


def audit_main() -> None:
    """`--audit-only` — 플러그인이 스스로 등록한 Stop 항목(`hooks/hooks.json`)의 진입점. 게이트 판정을 건너뛰고(원장을 찾지도
    판정하지도 않는다 · 막지 않는다 · `STATE_FILE` 을 읽지도 쓰지도 않는다) 같은 `sweep_session` 을 막지 않는 종료로 돌린다.

    - Important: 진단 줄을 내지 않는다(`_pass` 를 부르지 않는다) — 읽을 수 없는 입력 · 없는 transcript · 예외 · 시간 초과 어디서도
      stderr 0바이트다. 종료 코드는 부르는 쪽이 언제나 0 으로 낸다. stdout 에는 알림 JSON 한 줄만 나갈 수 있다 — `sweep_session` 의
      알림과 `run_gap_notice`(F-510 — 기록 대상 스킬을 불렀는데 run_metrics start 가 없다)를 합친 것이다.
    """
    started = time.monotonic()
    try:
        payload = json.loads(sys.stdin.read() or "{}")
    except (OSError, ValueError):                       # 읽을 수 없는 입력 · JSON 아님(디코딩 오류 포함) — 조용히 끝난다
        return
    if not isinstance(payload, dict) or payload.get("hook_event_name") not in (None,) + HOOK_EVENTS:
        return
    if os.environ.get("FZ_GATES_OFF") == "1":
        return                                           # 게이트와 함께 감사도 끈다
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        sweep_session(payload, started, EXIT_PASS)
    notes = []
    for line in buf.getvalue().splitlines():
        with contextlib.suppress(ValueError, KeyError, TypeError):
            notes.append(json.loads(line)["systemMessage"])
    # 훅 항목 timeout(hooks/hooks.json 15초) 안에서만 — 410MB 기록 훑기 0.6초 실측(2026-11-26) · 남은 몫이 적으면 건너뛴다(다음 Stop 에 다시 본다)
    gap = run_gap_notice(payload) if time.monotonic() - started < AUDIT_GAP_DEADLINE_S else ""
    if gap:
        notes.append(gap)
    if notes:                                            # 알림은 한 줄 JSON 하나로 낸다(두 알림을 따로 찍으면 stdout 이 JSON 하나가 아니다)
        print(json.dumps({"systemMessage": "\n".join(notes)}, ensure_ascii=False))


# F-510 — SKILL.md 가 `run_metrics.py start` 기록을 지시하는 스킬. 산문으로만 배선한 기록을 Lead 가 건너뛰면 실행이 지표에서 사라진다
RUN_SKILLS = ("fz-code", "fz-discover", "fz-fix", "fz-peer-review", "fz-plan", "fz-review")
RUN_GAP_SEEN = "run-gap.seen.json"                       # 세션마다 이미 알린 스킬 — 같은 빠짐을 두 번 알리지 않는다
RUN_GAP_SEEN_MAX = 200
AUDIT_GAP_DEADLINE_S = 10.0                              # 이 시각을 넘겨 훑기가 끝났으면 빠짐 알림을 건너뛴다
SKILL_CMD_RE = re.compile(r"<command-name>/?(?:fz:)?(fz-[a-z-]+)</command-name>")


def _invoked_skills(transcript: str) -> set:
    """이 세션 기록에서 부른 기록 대상 스킬 — Skill 도구 호출과 사용자가 친 슬래시 명령(`<command-name>`)."""
    found = set()
    with open(transcript, encoding="utf-8", errors="replace") as fh:
        for line in fh:
            if '"Skill"' not in line and "command-name" not in line:
                continue
            try:
                ev = json.loads(line)
            except ValueError:
                continue
            msg = ev.get("message") if isinstance(ev, dict) else None
            content = msg.get("content") if isinstance(msg, dict) else None
            if isinstance(content, str):
                found.update(SKILL_CMD_RE.findall(content))
                continue
            for b in content if isinstance(content, list) else []:
                if not isinstance(b, dict):
                    continue
                if b.get("type") == "tool_use" and b.get("name") == "Skill":
                    found.add(str((b.get("input") or {}).get("skill") or "").split(":", 1)[-1])
                elif b.get("type") == "text":
                    found.update(SKILL_CMD_RE.findall(str(b.get("text") or "")))
    return {x for x in found if x in RUN_SKILLS}


def _started_skills(runs: Path, sid: str) -> set:
    """실행 상태(`runs.jsonl` 행 · 열린 표지)에서 이 세션이 start 한 스킬."""
    got = set()
    for path in list(runs.glob("*/runs.jsonl")) + list(runs.glob("*/open/*.json")):
        with contextlib.suppress(OSError, UnicodeDecodeError):
            for line in path.read_text(encoding="utf-8").splitlines():
                if sid not in line:
                    continue
                with contextlib.suppress(ValueError):
                    row = json.loads(line)
                    if isinstance(row, dict) and row.get("session_id") == sid:
                        got.add(row.get("skill"))
    return got


def run_gap_notice(payload: dict) -> str:
    """F-510 — 이 세션에서 부른 기록 대상 스킬 가운데 `run_metrics.py start` 가 없는 것을 한 번 알린다(막지 않는다 · 세션 · 스킬당 한 번).

    - Important: 자기 예외 경계 안에서 돈다 — 오류는 빈 글이다. 알릴 것이 없으면 실행 상태 폴더를 만들지 않는다(빈 세션은 파일 0).
    - Note: 스킬이 모드 게이트 전에 턴을 끝내면(사용자에게 묻고 멈춤) 아직 start 전이라 한 번 알릴 수 있다 — 그 스킬을 이어 돌리면 다음 알림은 없다.
    """
    try:
        tp, sid = str(payload.get("transcript_path") or ""), str(payload.get("session_id") or "")
        if not (tp.endswith(".jsonl") and sid and os.path.isfile(tp)):
            return ""
        invoked = _invoked_skills(tp)
        if not invoked:
            return ""
        runs = Path(os.path.expanduser(os.environ.get(RUN_STATE_ENV) or "~/.fz/runs"))
        missing = sorted(invoked - (_started_skills(runs, sid) if runs.is_dir() else set()))
        if not missing:
            return ""
        seen_path = runs / RUN_GAP_SEEN
        try:
            seen = json.loads(seen_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            seen = {}
        seen = seen if isinstance(seen, dict) else {}
        told = set(_held_of(seen.pop(sid, None)))
        new = [x for x in missing if x not in told]
        if not new:
            return ""
        seen[sid] = sorted(told | set(new))
        while len(seen) > RUN_GAP_SEEN_MAX:
            del seen[next(iter(seen))]
        runs.mkdir(parents=True, exist_ok=True)
        _write_json(seen_path, seen)
        return (f"[fz] 실행 기록 빠짐 — 이 세션에서 부른 {', '.join(new)} 의 `run_metrics.py start` 가 없다"
                f"(모드가 정해지면 기록 — {ROOT / 'modules' / 'mode-gate.md'} § 기록 · 기록 없는 실행은 지표에서 사라진다 · F-510)")
    except Exception:                                    # noqa: BLE001 — 알림은 종료를 바꾸지 못한다
        return ""


def _hook_budget() -> float:
    """훅 전체 예산(초) — 시험 노브(`BUDGET_ENV`)는 줄이기만 한다. 게이트 판정과 훑기가 같은 값을 쓴다."""
    try:
        knob = float(os.environ.get(BUDGET_ENV, ""))
        if 0 <= knob < TOTAL_BUDGET_S:
            return knob
    except ValueError:
        pass
    return TOTAL_BUDGET_S


def _being_measured(led, session: str) -> bool:
    """F-1421 — 이 세션이 지금 그 원장을 재고 있는가: 판정기가 재는 동안 잠가 두는 `<원장>.running.<프로세스 번호>` 로 본다.
    잠기지 않은 파일은 죽은 실행이 남긴 것이다. 잠금을 확인하지 못하면 아니라고 답한다 — 모르면 막는다."""
    led = Path(os.path.realpath(led))
    for p in led.parent.glob(glob.escape(led.name) + ".running.*") if session and fcntl is not None else ():
        try:
            with open(p, encoding="utf-8") as fh:
                try:
                    fcntl.flock(fh, fcntl.LOCK_SH | fcntl.LOCK_NB)
                except BlockingIOError:
                    if fh.read().strip() == session:
                        return True
        except (OSError, ValueError):
            continue
    return False


def _gate_verdict(payload: dict, started: float) -> int:
    """게이트 판정 — 이 세션이 쓴 미충족 원장이 있으면 막는다. 종료 코드를 돌려주고 사유 · 진단은 stderr 로 이미 냈다."""
    checker = find_checker()
    if checker is None:
        return _pass("판정기를 찾지 못했다 (설치 손상?)")

    cwd_raw = payload.get("cwd") or os.getcwd()
    try:
        cwd = Path(cwd_raw).resolve()
    except (OSError, RuntimeError):
        return _pass(f"cwd 해석 실패: {cwd_raw!r}")
    if not cwd.is_dir():
        return _pass(f"cwd 가 디렉토리가 아니다: {cwd}")

    gcmod = load_checker_module()
    if gcmod is None or not hasattr(gcmod, "find_ledgers") or not hasattr(gcmod, "LEDGER_ENV"):
        return _pass("판정기 모듈을 불러올 수 없어 원장 탐색을 건너뛴다")
    ledger_env = gcmod.LEDGER_ENV
    env_ledgers = os.environ.get(ledger_env, "")
    # ⛔ 발견 수에 상한이 없다(F-378) — 판정기가 발견한 원장 **전부**에 소유 판정을 먼저 한다. 상한은 아래에서 남의 원장
    #    판정에만 둔다. 8개에서 자르던 구판은 사전순 뒤(최신 티켓)의 소유 원장을 말없이 빼고 통과했다.
    ledgers, discovery_note = gcmod.find_ledgers(cwd, env_ledgers)
    if not ledgers:
        # 진단이 있으면 남긴다 — "찾지 못함"이 조용한 통과로 보이면 안 된다.
        return _pass(discovery_note)

    # ── 소유 분리 — 명시 지정(FZ_GATES_LEDGER)은 그대로, glob 발견분만 transcript 로 가른다 ──
    foreign = []
    owner_note = ""
    if not env_ledgers.strip():
        owned, owner_note = owned_ledgers(payload.get("transcript_path"), ledgers, cwd, str(payload.get("session_id") or ""), gcmod)
        if owned is not None:
            foreign = [led for led in ledgers if led not in owned]
            ledgers = [led for led in ledgers if led in owned]

    budget = _hook_budget()
    unmet, invalid, undecided, notes = [], [], [], ([discovery_note] if discovery_note else [])
    if owner_note:
        notes.append(owner_note)
    # ── 소유 원장 먼저(F-404) — 예산을 막지 않는 원장에 먼저 쓰면 이 세션의 미충족이 판정 없이 통과한다 ──
    for led in ledgers:
        left = budget - (time.monotonic() - started)
        if left <= 1.0:
            undecided.append(led)
            continue
        code, tail = judge(checker, led, left)
        if code == JUDGE_TIMEOUT and left < CHECK_TIMEOUT_S:
            undecided.append(led)                    # 예산이 끊은 판정 — 판정기 자체 상한(20초)이 아니다
        elif code in (None, 2, JUDGE_TIMEOUT):
            notes.append(f"{led}: 인프라 — {tail}")
        elif code == 1 and _being_measured(led, str(payload.get("session_id") or "")):
            notes.append(f"재는 중(막지 않음): {led} — 끝나면 세션이 깨어나고, 그때 남은 미충족은 막는다")
        elif code == 1:
            unmet.append((led, tail))
        elif code == 3:
            invalid.append((led, tail))
    # 남의 원장 — 판정은 하되 **막지 않는다**. 충족도 ABANDON 도 이 세션이 할 일이 아니다. 남은 예산 · 상한 안에서만 본다.
    # ⛔ 경고가 `FOREIGN_NOTES_FOLD` 개를 넘으면 건수 한 줄로 접는다(EC-07) — 원장마다 요약
    #    한 줄씩이면 원장 수만큼 사유가 자란다. 원장별 목록은 `--discover` 가 준다.
    foreign_notes, foreign_invalid, foreign_skipped = [], 0, 0
    for idx, led in enumerate(foreign):
        left = budget - (time.monotonic() - started)
        if idx >= FOREIGN_JUDGED_MAX or left <= 1.0:
            foreign_skipped += 1
            continue
        code, tail = judge(checker, led, left)
        if code in (1, 3):
            foreign_notes.append(f"다른 세션의 원장(막지 않음): {led} — {tail}")
            foreign_invalid += code == 3
    if len(foreign_notes) > FOREIGN_NOTES_FOLD:
        n = len(foreign_notes)
        foreign_notes = [f"다른 세션의 원장(막지 않음) {n}개 — 미충족 {n - foreign_invalid} · "
                         f"계약 위반 {foreign_invalid} (목록: python3 {checker} --discover {cwd})"]
    notes += foreign_notes
    if foreign_skipped:
        notes.append(f"다른 세션의 원장 {foreign_skipped}개 미판정(남의 원장 판정 상한 {FOREIGN_JUDGED_MAX} · 예산) — "
                     f"막지 않는다 (목록: python3 {checker} --discover {cwd})")

    if not unmet and not invalid and not undecided:
        return _pass("; ".join(notes) if notes else "")

    # ── 무한 루프 방어 ──
    # Stop 을 막으면 Claude 가 계속하고 다시 Stop 에 도달한다. 원장 상태가 그대로면
    # 같은 이유로 또 막히므로 세션이 끝나지 않는다. ⛔ 문서에 `stop_hook_active`
    # 같은 필드가 없어(실측 grep 0건) 스크립트가 직접 방어한다.
    # ⛔ 지문에 **원장 내용도 게이트 요약(`tail`)도 넣지 않는다**. 둘 다 옆 세션이
    #    바꿀 수 있는 값이고, 바뀌면 카운터가 1 로 리셋되어 방어가 발화하지 못한다.
    #    실측(2026-09-11): cwd 하위에서 병렬 세션이 자기 원장을 고치는 동안 한 세션에
    #    지문 4종이 누적되고 8회 차단됐다 — 종료 불가. `tail` 로 바꿔도 같은 결함이
    #    느려질 뿐이다(옆 세션이 게이트를 하나씩 통과할 때마다 tail 이 바뀐다).
    #    ⛔ `tail` 은 계약 위반(exit 3) 일 때 원장 내용에서 온 문자열이기도 하다.
    #    남기는 것은 **어떤 원장이 어떤 종류로 막혔는가** 뿐 — 판정 종류는 판정기
    #    exit 계약(1=미충족 / 3=계약위반)이라 옆 세션의 편집이 건드릴 수 없다. 예산으로 판정하지 못한 소유 원장은
    #    `:undecided` 로 같은 지문에 든다 — 이 차단도 같은 루프 방어(MAX_BLOCKS)를 받는다.
    #    의도 보존: 이 세션이 원장을 충족시키면 그 원장이 목록에서 빠져 지문이 바뀌고
    #    다시 막는다. sorted 는 탐색 순서가 흔들려도 지문이 같도록 고정한다.
    fingerprint = sha12("|".join(sorted(
        [f"{p}:unmet" for p, _ in unmet] + [f"{p}:invalid" for p, _ in invalid]
        + [f"{p}:undecided" for p in undecided]
    )))
    session = str(payload.get("session_id") or "no-session")
    key = f"{session}|{fingerprint}"
    # 상태 파일은 모든 세션이 함께 쓴다 — 읽기 · 올리기 · 상한 정리 · 저장을 잠금 하나 안에서 한다(동시 Stop 의 횟수 유실 · rename 경쟁)
    count = _bump_block_count(key)
    if count is None:
        return _pass("루프 방어 상태를 쓸 수 없어 통과 — 무한 block 을 만들지 않는다")

    if count > MAX_BLOCKS:
        return _pass(
            f"같은 상태로 {MAX_BLOCKS}회 막았다 — 통과시킨다. "
            f"미충족 {len(unmet)}건 · 계약 위반 {len(invalid)}건 · 미판정 {len(undecided)}건 (수동 확인 필요)")

    body = []
    for led, tail in invalid:
        body.append(f"⛔ 원장 계약 위반: {led} — {tail}")
    for led, tail in unmet:
        body.append(f"미충족 게이트: {led} — {tail}")
    if undecided:
        # ⛔ 판정하지 못한 소유 원장은 통과가 아니다(F-378 · F-404) — 수와 이유, 원장 경로(이름만이면 늘 plan.md 다)를 싣는다
        shown = ", ".join(str(p) for p in undecided[:3]) + (f" …외 {len(undecided) - 3}개" if len(undecided) > 3 else "")
        body.append(f"⏳ 소유 원장 {len(undecided)}개 미판정(예산 소진 — 훅 예산 {budget:g}초 · 판정기 1회 상한 "
                    f"{CHECK_TIMEOUT_S}초 안에 판정을 끝내지 못했다 · 판정하지 못한 원장은 통과가 아니다): {shown}")
    body += notes
    lines = [""]
    # ⛔ MANUAL 게이트는 사용자 확인(`--confirm` · TTY)으로만 충족된다 — '충족 or ABANDON' 만 보이면 에이전트가 EVIDENCE 를
    #    직접 쓰거나(F-202) 기다리는 확인을 포기로 바꾼다. 그래서 ABANDON 안내보다 먼저 둔다.
    manual = [(led, ids) for led, _ in unmet for ids in [_manual_unmet(led)] if ids]
    if manual:
        # ⛔ 원장을 조용히 자르지 않는다 — 앞 3개만 보이면 이 세션의 원장이 뒤에 있을 때 그 확인 대기가 사라진다(2026-11-01 실측).
        #    ⛔ 목록이 사유 예산을 다 먹어도 안 된다 — _cap_reason 이 꼬리(--confirm · 판정 명령)를 자른다. 그래서 글자 수로 묶는다:
        #    원장마다 id 는 UNMET_IDS_SHOWN 까지 · 원장 이름은 폴더(전체 경로는 위 미충족 줄) · 넘는 원장은 수만 남긴다
        parts = []
        for led, ids in manual:
            more = f" …외 {len(ids) - UNMET_IDS_SHOWN}건" if len(ids) > UNMET_IDS_SHOWN else ""
            part = f"{', '.join(ids[:UNMET_IDS_SHOWN])}{more} ({Path(str(led)).parent.parent.name})"
            if parts and len(" · ".join(parts + [part])) > MANUAL_HINT_MAX_CHARS:
                break
            parts.append(part)
        shown = " · ".join(parts) + (f" …외 {len(manual) - len(parts)}개 원장" if len(parts) < len(manual) else "")
        lines.append(f"⛔ MANUAL 게이트 {shown} 는 사용자 확인으로만 충족된다 — 사용자가 별도 터미널에서 "
                     f"`python3 {checker} --confirm <게이트ID> <원장>` 을 실행한다(TTY 필요). 에이전트는 EVIDENCE 를 "
                     "쓰지 않고 ABANDON 하지도 않는다 — 사용자에게 요청하고 기다린다.")
    lines.append("게이트를 충족시키거나, 할 수 없으면 원장에 "
                 "`ABANDON: <게이트ID> <이유>` 를 남긴다 (포기 사실이 원장에 보존된다).")
    # ⛔ 셋째 선택지(F-190) — '충족 or ABANDON' 2지선다는 계획만 승인한 원장에 거짓 ABANDON 을 유도한다. 착수 전
    #    원장은 포기가 아니다. 진행 기록이 있으면 판정기가 이 전이를 거부하므로 진행 중 작업의 우회로가 되지 않는다.
    lines.append(f"아직 착수 전(계획만 승인)이면 ABANDON 이 아니다 — `python3 {checker} --set-state planned <원장>` "
                 "(진행 기록이 있으면 거부된다 · 착수는 `--set-state active`).")
    # 위 목록은 **이 세션의 transcript 가 쓴 원장**만이다(소유 판정). transcript 를 못 읽어
    # 전 원장을 판정한 경우에만 남의 원장이 섞일 수 있어, 그 경우의 출구를 함께 준다.
    if owner_note:
        lines.append(f"소유 판정을 못 했다({owner_note}). 이 세션의 작업이 아닌 원장이 섞였다면 "
                     f"{ledger_env} 에 판정할 원장 경로만 나열해 범위를 좁힌다 (여러 개는 "
                     f"'{os.pathsep}' 로 구분). 남의 원장에 ABANDON 을 쓰면 그 작업의 수용 기준이 사라진다.")
    lines.append(f"판정: python3 {checker} --status <원장>")
    return _block(_cap_reason(body, lines, f"(전체: python3 {checker} --discover {cwd})"))


# ── 종료 훅 훑기 — 워커 심볼 도구 사용 점검(`fz_wf_metrics.py --mcp-audit --sweep`) ─────────────
SWEEP_CAP_S = 5.0                      # 훑기 상한 — 훅 예산의 남은 몫 안에서 이만큼만 쓴다
SWEEP_MIN_S = 0.5                      # 남은 몫이 이보다 작으면 부르지 않는다(못 본 실행은 다음 종료 때 본다)
SWEEP_BUDGET_ENV = "FZ_MCP_SWEEP_BUDGET_S"   # 훑기 안 예산(--budget)을 줄이기만 하는 시험 노브 — 0 이면 실행 하나만 보고 멈춘다
SWEEP_OFF_ENV = "FZ_MCP_SWEEP_OFF"     # 훑기만 끄는 스위치 — 값이 정확히 `1` 일 때만(`FZ_GATES_OFF` 와 같은 규칙) · 게이트 판정 · 종료 코드 · 사유는 그대로다
# 상태 기록 찾기의 transcript 읽기는 이 줄 수마다 마감을 본다. 줄마다 봐도 비용은 작지만(시계 한 번 약 0.05µs · 선필터로 버리는 줄 하나
# 약 5µs — 2026-11-19 합성 기록 실측) 묶어 봐도 넘침이 이 줄 수 읽기(같은 실측으로 약 1ms)로 묶여 `SWEEP_MIN_S` 보다 훨씬 작다.
# 줄 하나가 아주 길면(수 MB 도구 결과) 그만큼 늘어난다
STATE_SCAN_CHECK_LINES = 256
RUN_STATE_ENV = "FZ_RUN_STATE"         # 실행 상태 폴더(기본 ~/.fz/runs — run_metrics.py 와 같은 이름 · 같은 값)
SWEEP_RECORD = "mcp-sweep.jsonl"       # 그 폴더 아래 판정 기록 — 판정한 실행의 열쇠는 옆의 mcp-sweep.keys.json(훑기가 쓴다)
SWEEP_LOCK = "mcp-sweep.lock"          # 같은 폴더의 배타 잠금 — 두 항목(플러그인 · 설정)이 같은 종료에 함께 돌아도 실행마다 한 번만 판정 · 알린다
SWEEP_HELD = "mcp-sweep.held.json"     # 막는 종료에서 판정한 '의심' — 세션별로 미뤘다가 그 세션을 막지 않는 판정으로 다음에 훑는 쪽이 한 번 알리고 지운다
#                                        (차단 항목만 등록한 머신이면 다음 막지 않는 종료 · 두 항목이 함께 돌면 같은 막는 종료의 감사 항목일 수 있다)
SWEEP_HELD_MAX = 200                   # 미룬 알림을 둔 세션 수 상한 — 넘으면 가장 먼저 미룬 세션부터 버린다
SWEEP_LINE_RE = re.compile(r"^MCP_SWEEP runs=(\d+) used=\d+ suspect=(\d+) ", re.M)
SWEEP_SUSPECT_RE = re.compile(r"^  의심: (\S+) (\S+)", re.M)
SWEEP_RESTORED_RE = re.compile(r"^  의심: \S+ \S+ .*— 앞선 훑기의 판정", re.M)   # 그중 열쇠를 되살린 훑기가 한 번 찍는 앞선 훑기의 판정(요약 줄 실행 수 밖)


def _state_targets(cmd: str, base: Path) -> list:
    """Bash 명령의 쓰기 자리(shell_tokens.write_sites) 대상 — 같은 명령의 `cd` · `pushd` 를 따라 상대 대상을 쓰는 때의 폴더로 푼다(상태 기록 찾기용).

    조각(맨 바깥 연산자)마다 그때의 폴더를 들고 간다 — 절대 cd 는 그 폴더 · 상대 cd 는 앞 폴더에 쌓는다 · 서브셸 `( … )` 안의 cd 는 괄호를
    나오면 되돌린다 · cd 조각의 리다이렉트는 cd 전 폴더에서 열린다. cd 대상을 못 풀면(변수 미상 · 글롭 · `-`) 그 뒤 상대 대상은 버린다
    — 어디서 썼는지 모르면 이 세션 것으로 고르지 않는다(틀린 상태로 의심을 내지 않는다). 대상 · cd 글자는 훅 환경으로만 편다(같은 명령의
    대입은 보지 않는다). heredoc 본문 안 치환의 쓰기는 조각에 들지 않아 보지 않는다(고르지 않는 쪽).
    """
    if shell_tokens is None or not cmd:
        return []
    segs = shell_tokens.segments(cmd)
    if shell_tokens.is_unknown(segs) or _write_sites(cmd) is None:
        return []
    whole = shell_tokens.lex(cmd)
    defs = shell_tokens.defined_functions(whole)
    starts = [0] + [t.end for t in whole if isinstance(t, shell_tokens.Op) and t.text not in ("(", ")")]   # segments() 와 같은 경계
    marks = _subshell_marks(cmd, len(segs))
    cur, stack, out = str(base), [], []
    for i, seg in enumerate(segs):
        for _ in range(marks[i - 1][1] if i else 0):
            if stack:
                cur = stack.pop()          # 닫힌 서브셸 — 그 안의 cd 는 뒤로 이어지지 않는다
        stack += [cur] * marks[i][0]
        known = frozenset(n for n, end in defs.items() if end <= starts[i])   # 앞 조각이 맨 바깥에서 정의한 함수
        for w, _c in _write_sites(seg, fragment=True, known=known) or []:
            if w is None:
                continue
            t = _expand(w.text, {}) if w.expands else w.text
            if t.startswith("/"):
                out.append(t)
            elif cur is not None:
                out.append(f"{cur}/{t}")
        mcd = CD_RE.match(seg)
        if mcd:                            # 이 조각의 cd — 다음 조각부터 그 폴더다
            d = _tilde(_expand(mcd.group(1), {}), {})
            if not _RESOLVED_PATH_RE.match(d):
                cur = None                 # 못 푼 cd — 그 뒤 상대 대상은 어디에 썼는지 모른다
            elif d.startswith("/"):
                cur = d
            elif cur is not None:
                cur = f"{cur}/{d}"         # 상대 cd 는 앞 폴더에 쌓인다
    return out


def find_state_records(cwd: Path, transcript_path, gcmod, deadline: float):
    """이 세션이 쓴 상태 기록(`evidence/tools.md`) — 원장을 찾는 방식 그대로다. 판정기의 가지치기 걷기(`walk_named` — 깊이 0~3 · 판정기가
    건너뛰는 폴더에는 들어가지 않는다)로 원장 자리 대신 `evidence/tools.md` 를 찾은 뒤, transcript 가 `Write`/`Edit` · Bash 쓰기 자리로 쓴
    것만 고른다(경로 비교는 원장과 같은 `_same_ledger`).

    - Parameters: deadline — `time.monotonic()` 값. 걷는 폴더마다 · transcript `STATE_SCAN_CHECK_LINES` 줄마다 본다.
    - Returns: 상태 기록 경로 목록 · 마감이 지나 끝내지 못했으면 None('못 찾음' 인 빈 목록과 다르다 — 부르는 쪽은 이번 종료를 훑지 않는다).
    - Note: Bash 쓰기 대상은 shell_tokens.write_sites 의 자리를 같은 명령의 `cd` 를 따라 푼다(`_state_targets` — 못 푼 cd 뒤 상대 대상은
      버린다). 못 찾거나 못 읽으면 빈 목록이다 — 상태를 모르면 훑기가 0회 · 성공 0 을 미판정으로 둔다(틀린 상태로 의심을 내지 않는다).
    """
    walk = getattr(gcmod, "walk_named", None)
    found = walk(cwd, "evidence/tools.md", deadline=deadline) if callable(walk) else []
    if found is None:
        return None                                      # 걷기가 마감 안에 끝나지 않았다
    found = {q.resolve() for q in found}
    tp = Path(str(transcript_path or ""))
    if not found or not transcript_path or not tp.is_file():
        return []
    owned = set()
    try:
        with tp.open("r", encoding="utf-8", errors="replace") as fh:
            for n, line in enumerate(fh, 1):
                if n % STATE_SCAN_CHECK_LINES == 0 and time.monotonic() >= deadline:
                    return None
                if '"tool_use"' not in line or "tools.md" not in line:
                    continue
                try:
                    ev = json.loads(line)
                except ValueError:
                    continue
                msg = ev.get("message") if isinstance(ev, dict) and ev.get("type") == "assistant" else None
                content = msg.get("content") if isinstance(msg, dict) else None
                ev_cwd = ev.get("cwd")
                base = Path(ev_cwd) if isinstance(ev_cwd, str) and ev_cwd.startswith("/") else cwd
                for blk in content if isinstance(content, list) else []:
                    inp = blk.get("input") if isinstance(blk, dict) and blk.get("type") == "tool_use" else None
                    if not isinstance(inp, dict):
                        continue
                    if blk.get("name") in WRITE_TOOLS:
                        targets = [str(inp.get("file_path") or "")]
                    elif blk.get("name") == "Bash":
                        targets = _state_targets(str(inp.get("command") or ""), base)
                    else:
                        continue
                    owned |= {rec for rec in found for t in targets if _same_ledger(t, rec, base)}
    except OSError:
        return []
    return sorted(owned)


def sweep_session(payload: dict, started: float, code: int) -> None:
    """종료 훅 훑기 — `main` 이 게이트 판정 뒤에(원장 없음 · 전부 충족 · 막음 모두), `audit_main` 이 게이트 판정 없이 막지 않는 종료로 부른다
    (`FZ_GATES_OFF=1` 이면 둘 다 여기까지 오지 않는다). `SWEEP_OFF_ENV` 가 `1` 이면 맨 위에서 돌아간다 — 세션 폴더도 보지 않고 파일 · 잠금 ·
    프로세스 · 출력이 없다(게이트 판정은 이미 끝났고 그대로다).

    세션 기록 폴더(transcript 경로에서 `.jsonl` 을 뗀 폴더)에 워크플로 실행 · 직접 호출 기록이 없으면 파일을 만들지 않고 곧장 돌아간다.
    있으면 `find_state_records` 가 찾은 상태 기록을 `--state` 로 넘겨 `fz_wf_metrics.py --mcp-audit --sweep` 을 돌린다 — 기록은
    `${FZ_RUN_STATE:-~/.fz/runs}/mcp-sweep.jsonl`, 판정한 실행의 열쇠는 옆의 `mcp-sweep.keys.json` 이다.

    - Important: 자기 예외 경계 안에서 돈다 — 어떤 오류 · 시간 초과도 종료 코드 · stderr 를 만들지 않는다(게이트의 종료 코드 · 막는
      횟수 · 사유를 바꾸지 못한다). 시간은 훅 예산(`_hook_budget`)의 남은 몫 안에서 최대 `SWEEP_CAP_S` 초다 — 상태 기록 찾기는 그 몫에서
      `SWEEP_MIN_S` 를 뺀 마감까지만 돌고, 끝내지 못하면 이번 종료는 훑지 않는다(감사 프로세스 · 기록 · 열쇠 · 알림이 없고 실행 상태 폴더 ·
      잠금 파일도 만들지 않는다 — 다음 종료가 다시 본다). 잠금을 쥔 뒤 남은 몫이 `SWEEP_MIN_S` 보다 작아도 감사 프로세스를 띄우지 않는다.
      띄우면 그 프로세스를 남은 몫에 끊고, 그보다 1초 먼저 끝나는 `--budget` 이 훑기를 멈춰 본 데까지 기록 · 열쇠를 남긴다.
      남는 한계: 디렉토리 하나의 열거(`os.scandir` 한 번)는 파이썬에서 끊을 수 없어, 찾기가 그 한 번의 길이만큼 마감을 넘길 수 있다 —
      바깥 상한은 훅 항목의 `timeout` 이다.
    - Note: '의심' 이 하나라도 있고 막지 않는 판정이면 stdout 에 `{"systemMessage": …}` 한 줄을 낸다. 막는 판정이면 기록만 하고 그 의심을
      기록 옆 `SWEEP_HELD` 에 세션별로 미룬다 — 그 세션을 막지 않는 판정으로 다음에 훑는 쪽이 한 번 알리고 지운다(기록 줄은 다시 쓰지 않는다).
      다음 막지 않는 종료까지 미뤄지는 것은 차단 항목 하나만 등록한 머신에서뿐이다(아래).
    - Important: 두 항목(플러그인의 `--audit-only` · 설정의 전체 항목)이 같은 종료에 함께 돌 수 있다. 기록 폴더의 배타 잠금(`SWEEP_LOCK` —
      자리는 기록과 같은 `${FZ_RUN_STATE:-~/.fz/runs}` 에서 온다 · 플러그인 루트 · 작업 폴더와 무관)을 열쇠 읽기 → 판정 → 기록 → 열쇠 쓰기와
      미룬 알림 처리 내내 쥔다. 잠금은 남은 몫 안에서만 기다리고 못 얻으면 조용히 끝난다(쥔 쪽이 판정 · 알린다). 두 항목은 서로의 판정을
      모른다 — 감사 항목은 막지 않으므로 어느 쪽이 먼저 잠금을 쥐든 차단 항목이 막는 그 종료에 알림이 실릴 수 있다(감사 항목이 먼저면 새로
      판정한 의심을, 차단 항목이 먼저면 방금 미룬 의심을 감사 항목이 알린다 · 한 번뿐 — 잠금과 열쇠가 두 번째 알림을 막는다). 막는 종료를
      피해 미루려면 다른 항목의 판정이 필요한데 이 항목은 그것을 알 수 없다.
    """
    lock = None
    try:
        if os.environ.get(SWEEP_OFF_ENV) == "1":
            return                                       # 훑기만 끈다 — 세션 폴더도 보지 않는다(파일 · 잠금 · 프로세스 · 출력 없음)
        t0 = time.monotonic()
        tp = str(payload.get("transcript_path") or "")
        sess = Path(tp[:-len(".jsonl")]) if tp.endswith(".jsonl") else None
        if sess is None or not (any((sess / "subagents").glob("agent-*.jsonl"))
                                or any((sess / "subagents" / "workflows").glob("wf_*"))):
            return                                       # 실행 기록 없는 세션 — 파일을 만들지 않는다
        cap = min(SWEEP_CAP_S, _hook_budget() - (t0 - started))
        if cap < SWEEP_MIN_S:
            return                                       # 남은 예산이 없다 — 못 본 실행은 다음 종료 때 본다
        gcmod = load_checker_module()
        cwd = Path(payload.get("cwd") or os.getcwd()).resolve()
        states = find_state_records(cwd, tp, gcmod, t0 + cap - SWEEP_MIN_S) if gcmod is not None and cwd.is_dir() else []
        if states is None:
            return                                       # 상태 기록 찾기가 마감 안에 끝나지 않았다 — 이번 종료는 훑지 않는다(다음 종료가 다시 본다)
        runs = Path(os.path.expanduser(os.environ.get(RUN_STATE_ENV) or "~/.fz/runs"))
        runs.mkdir(parents=True, exist_ok=True)
        lock = _sweep_lock(runs / SWEEP_LOCK, t0 + cap - SWEEP_MIN_S)
        if lock is None:
            return                                       # 다른 항목이 같은 기록을 훑는 중 — 그쪽이 판정 · 알린다(못 본 실행은 다음 종료 때 본다)
        left = cap - (time.monotonic() - t0)
        if left < SWEEP_MIN_S:
            return                                       # 감사 프로세스를 띄울 몫이 없다 — 잠금을 놓고 끝난다(못 본 실행은 다음 종료 때 본다)
        soft = max(0.0, left - 1.0)
        try:
            soft = min(soft, max(0.0, float(os.environ.get(SWEEP_BUDGET_ENV, ""))))
        except ValueError:
            pass
        argv = [sys.executable, str(ROOT / "scripts" / "fz_wf_metrics.py"), "--mcp-audit", "--sweep", str(sess),
                "--record", str(runs / SWEEP_RECORD), "--agents-dir", str(ROOT / "agents"), "--budget", f"{soft:.2f}"]
        for rec in states:
            argv += ["--state", str(rec)]
        proc = subprocess.run(argv, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                              timeout=max(0.1, left))
        out = (proc.stdout or b"").decode("utf-8", "replace")
        m = SWEEP_LINE_RE.search(out)
        sus = [f"{r} {w}" for r, w in SWEEP_SUSPECT_RE.findall(out)] if m else []
        held_path, key = runs / SWEEP_HELD, sess.name
        try:
            held = json.loads(held_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            held = {}
        held = held if isinstance(held, dict) else {}
        if code == EXIT_BLOCK:                           # 막는 판정 — 기록만 하고 알림은 미룬다(막는 사유가 먼저다 · 같은 종료의 감사 항목이 알릴 수 있다 — 위 Important)
            if sus:
                held[key] = _held_of(held.pop(key, None)) + sus
                while len(held) > SWEEP_HELD_MAX:
                    del held[next(iter(held))]
                _write_json(held_path, held)
            return
        prior = _held_of(held.pop(key, None))
        if prior:
            _write_json(held_path, held)                 # 알리기 전에 지운다 — 같은 의심을 두 번 알리지 않는다
        if not sus and not prior:
            return                                       # 의심이 없으면 조용하다
        shown = ", ".join((prior + sus)[:3]) + (f" …외 {len(prior + sus) - 3}개" if len(prior + sus) > 3 else "")
        earlier = f" · 앞서 막은 종료에서 미룬 의심 {len(prior)}" if prior else ""
        restored = len(SWEEP_RESTORED_RE.findall(out)) if m else 0   # `sus` 중 앞선 훑기의 판정 — 이번에 끝난 실행의 의심과 따로 센다
        again = f" · 앞선 훑기가 판정한 의심 {restored}" if restored else ""
        print(json.dumps({"systemMessage": f"[fz] 워커 심볼 도구 점검 — 이번에 끝난 실행 {m.group(1) if m else 0}개 중 의심 {len(sus) - restored}{again}{earlier} "
                                           f"({shown}) · 낱말 뜻 {ROOT / 'modules' / 'symbol-tools-audit.md'} · 기록 {runs / SWEEP_RECORD}"
                                           f" · 끄기 {SWEEP_OFF_ENV}=1(이 점검만) · FZ_GATES_OFF=1(게이트 판정과 함께)"}, ensure_ascii=False))
    except Exception:                                    # noqa: BLE001 — 훑기는 게이트 결과를 바꾸지 못한다(어떤 오류도 조용히 끝난다)
        return
    finally:
        if lock is not None:
            lock.close()                                 # 잠금을 놓는다


def _held_of(value) -> list:
    """미룬 알림 파일의 세션 칸 → '실행 판정' 글 목록(꼴이 다르면 빈 목록 — 고장 난 파일이 엉뚱한 알림을 만들지 않게)."""
    return [x for x in value if isinstance(x, str)] if isinstance(value, list) else []


def _write_json(path: Path, data: dict) -> None:
    """임시 파일에 쓴 뒤 이름 바꾸기 — 읽는 쪽이 반쯤 쓴 파일을 보지 않게."""
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, path)


def _sweep_lock(path: Path, until: float):
    """`path` 의 배타 잠금 → 잠근 파일(닫으면 풀린다) · `until`(monotonic 초)까지 못 얻으면 None.

    - Note: 잠금이 없는 플랫폼(`fcntl` 이 없거나 그 파일 시스템이 잠금을 받지 않는다)이면 잠그지 않은 채 연 파일을 돌려준다 — 잠금 없이 진행한다.
    """
    fh = open(path, "a", encoding="utf-8")
    try:
        import fcntl
    except ImportError:
        return fh
    while True:
        try:
            fcntl.flock(fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            return fh
        except BlockingIOError:                          # 다른 항목이 쥐고 있다 — 남은 몫 안에서만 기다린다
            if time.monotonic() >= until:
                fh.close()
                return None
            time.sleep(0.02)
        except OSError:                                  # 그 파일 시스템이 잠금을 받지 않는다 — 잠금 없이 진행
            return fh


# ── self-test ───────────────────────────────────────────────────────────
# ⛔ hook 은 등록해야 발동하지만, 계약(stdin JSON → exit + stderr)은 **등록 없이**
#    검증할 수 있다. 차단 항목의 등록은 사용자 소관이므로 여기까지가 우리가 닫을 수 있는
#    경계다 — 그 경계를 실행 가능한 형태로 남긴다(F-040: 1회 실행이 완료 조건). 플러그인이
#    스스로 싣는 감사 항목은 `plugin-hook-registration` 셀이 등록 모양과 조용한 끝을 본다.
# (이름, 원장 배치, payload 덮어쓰기, env, 기대 exit, 기대 stderr 조각)
#
# ⛔ **깊이 케이스가 핵심이다.** glob 을 `*/gates/plan.md` 하나로 두면 깊이 1·3·4 를
#    놓치고 **조용히 통과**한다 (2026-08-25 실측: 4종 중 1종만 발견). fixture 가
#    정확히 깊이 2 로만 원장을 만들면 그 결함이 관측되지 않는다 — 이 작업에서
#    "fixture 가 자기 이름의 축을 못 본다"를 여덟 번 만났다.
SELF_TEST_CASES = (
    ("no-gates-dir",   None,               {}, {}, 0, None),
    ("depth1",         "d1:unmet",         {}, {}, 2, '"decision": "block"'),
    ("depth2",         "unmet",            {}, {}, 2, '"decision": "block"'),
    ("depth3",         "d3:unmet",         {}, {}, 2, '"decision": "block"'),
    ("depth4",         "d4:unmet",         {}, {}, 2, '"decision": "block"'),
    ("draft-only",     "draft",            {}, {}, 0, "확정 원장(plan.md)이 없다"),
    ("skip-git",       "git:unmet",        {}, {}, 0, None),
    ("closed-passes",  "closed",           {}, {}, 0, None),
    ("approved-unmet", "approved",         {}, {}, 2, '"decision": "block"'),
    # ⛔ **승인·미착수(F-190)** — 확정 뒤 `--set-state planned` 한 원장은 이 세션이 썼어도 막지 않는다(판정기
    #    `--status` no-op). 짝: 미충족 active 를 막는 사유에 셋째 선택지(착수 전이면 ABANDON 아님)가 있는가.
    ("planned-passes", "planned",          {"transcript": "bash"}, {}, 0, None),
    ("planned-reason", "unmet",            {}, {}, 2, "--set-state planned"),
    ("kill-switch",    "unmet",            {}, {"FZ_GATES_OFF": "1"}, 0, "FZ_GATES_OFF"),
    ("wrong-event",    "unmet",            {"hook_event_name": "PreToolUse"}, {}, 0, None),
    ("bad-cwd",        "unmet",            {"cwd": "/nonexistent/xyz"}, {}, 0, "디렉토리가 아니다"),
    ("env-missing",    None,               {}, {"FZ_GATES_LEDGER": "/nonexistent/x.md"},
                                              0, "찾을 수 없다"),
    # ⛔ 무한 루프 방어 — 같은 상태로 MAX_BLOCKS 회까지 막고 그 다음엔 통과한다.
    #    `repeat` 은 같은 session_id·같은 원장으로 N 회 발사한 뒤 **마지막** 결과를 본다.
    #    이 케이스가 없으면 방어를 제거해도 self-test 가 통과한다(2026-08-25 실측).
    ("loop-guard",     "unmet",            {}, {}, 0, "회 막았다"),
    # ⛔ **병렬 세션 churn** — 발사 사이에 원장이 진행돼 내용과 게이트 요약이 둘 다
    #    바뀌어도, 판정 종류가 그대로면 카운터가 리셋되면 안 된다. 지문이 내용이나
    #    `tail` 에 기대면 이 케이스가 영원히 block 이고 세션이 끝나지 않는다
    #    (2026-09-11 실측: 한 세션에 지문 4종 누적·8회 차단).
    ("loop-guard-churn", "unmet",          {}, {}, 0, "회 막았다"),
    # ⛔ **소유 판정** — 병렬 세션의 원장이 무관한 세션을 막던 결함(F-188 2회 재관측).
    #    foreign: transcript 에 그 원장을 쓴 tool_use 가 없다 → 경고만, 통과.
    #    owned: Write 로 썼다 → 종전대로 block.  owned-bash: `--finalize` 로 썼다 → block.
    #    transcript-missing: 경로가 없다 → 소유 불명, 전 원장 판정(fail-closed) → block.
    ("foreign-ledger",   "unmet",          {"transcript": "none"}, {}, 0, "다른 세션의 원장"),
    ("owned-ledger",     "unmet",          {"transcript": "write"}, {}, 2, '"decision": "block"'),
    ("owned-bash",       "unmet",          {"transcript": "bash"}, {}, 2, '"decision": "block"'),
    ("transcript-missing", "unmet",        {"transcript_path": "/nonexistent/t.jsonl"}, {}, 2, "전 원장 판정"),
    # ⛔ **기록이 소유를 만들면 안 된다** (2026-09-11 실측 오탐 3건). 레지스트리에 사건을
    #    적는 heredoc 이 본문에 인용한 원장의 소유로 잡혀, 고친 직후의 hook 이 무관한
    #    세션을 다시 막았다. 짝 케이스 `owned-redirect` 는 **진짜 쓰기**가 여전히 잡히는지 본다.
    ("foreign-heredoc-cite", "unmet",      {"transcript": "heredoc-cite"}, {}, 0, "다른 세션의 원장"),
    ("owned-redirect",   "unmet",          {"transcript": "redirect"}, {}, 2, '"decision": "block"'),
    #    owned-bash-cd / owned-bash-var: 실제 Lead 형태 — `cd …/gates` 뒤 상대명, `W=/abs` 뒤 `$W/…`.
    ("owned-bash-cd",    "unmet",          {"transcript": "bash-cd"}, {}, 2, '"decision": "block"'),
    ("owned-bash-var",   "unmet",          {"transcript": "bash-var"}, {}, 2, '"decision": "block"'),
    # ⛔ **fail-open 방어** — 인터프리터 heredoc 을 데이터로 보고 지우면 이 케이스가
    #    exit 0 으로 통과한다. 즉 자기 원장을 파이썬 heredoc 으로 만든 세션은 미충족
    #    게이트를 남긴 채 조용히 끝난다. 오탐 케이스(`foreign-heredoc-cite`)와 짝이다.
    ("owned-py-heredoc", "unmet",          {"transcript": "py-heredoc"}, {}, 2, '"decision": "block"'),
    # ⛔ `-c` 인자도 **코드**다. 이 짝이 없으면 인터프리터 인자로 원장을 만든 세션의
    #    게이트가 통째로 통과한다(2026-09-11 실측 fail-open).
    ("owned-py-c",       "unmet",          {"transcript": "py-c"}, {}, 2, '"decision": "block"'),
    # 읽기 표 밖 명령(인터프리터)은 코드를 읽지 않는다 — 원장 경로를 글자로 든 `python3 -c` 는 읽기만 해도 그 원장이 후보다(쓰기 신호 표를 두지 않는다 · r5)
    ("named-py-c-read-candidate", "unmet", {"transcript": "py-c-read"}, {}, 2, "대상 미상 쓰기"),
    # r5 013 · 006 · 012 — touch 대상 · dash -c · `bash -c 'cd 폴더; … > gates/plan.md'`(문자열 안 폴더 + 원장 글자) · r5 015 짝: 읽기만 하는 함수 정의는 남의 원장
    ("r3-s1-touch-ledger-owned", "unmet",  {"transcript": "r3-touch"}, {}, 2, '"decision": "block"'),
    ("r3-s1-dash-c-named", "unmet",        {"transcript": "r3-dash-c"}, {}, 2, "대상 미상 쓰기"),
    ("r3-s1-bash-c-cd-named", "unmet",     {"transcript": "r3-bash-c-cd"}, {}, 2, "대상 미상 쓰기"),
    # 따옴표를 이어 붙인 원장 글자(`'…"'$W'/gates/plan.md"…'`)는 원문 정규식이 `/gates/plan.md` 만 본다 — 토크나이저 단어에서도 뽑는다
    ("r3-s1-spliced-quote-named", "unmet", {"transcript": "r3-spliced-quote"}, {}, 2, "대상 미상 쓰기"),
    ("r3-s1-funcdef-read-foreign", "unmet", {"transcript": "r3-funcdef-read"}, {}, 0, "다른 세션의 원장"),
    # 이름 미상 쓰기가 원장 글자 없이 작업 폴더의 부모만 가리키면 후보가 없다 — 폴더 아래 전부로 넓히지 않는다(소유 재생 실측)
    ("r3-s1-named-no-literal-foreign", "unmet", {"transcript": "r3-named-no-literal"}, {}, 0, "다른 세션의 원장"),
    # r6 — 상대 cd 누적(006) · 서브셸 뒤 복원(006 짝) · cd 에 붙은 리다이렉트(007) · 훅 환경 변수 원장(008) · 대입만 있는 명령의 둘째 대입(009)
    ("r3-s1-r6-006-cd-chain", "unmet",     {"transcript": "r6-cd-chain"}, {}, 2, '"decision": "block"'),
    ("r3-s1-r6-006-subshell-cd-restored", "unmet", {"transcript": "r6-subshell-cd"}, {}, 2, '"decision": "block"'),
    ("r3-s1-r6-007-cd-redirect", "unmet",  {"transcript": "r6-cd-redirect"}, {}, 2, '"decision": "block"'),
    ("r3-s1-r6-008-env-ledger", "unmet",   {"transcript": "r6-env-ledger"}, {}, 2, '"decision": "block"'),
    ("r3-s1-r6-008-env-ledger-named", "unmet", {"transcript": "r6-env-ledger-named"}, {}, 2, "대상 미상 쓰기"),
    ("r3-s1-r6-009-second-assign", "unmet", {"transcript": "r6-second-assign"}, {}, 2, "대상 미상 쓰기"),
    # ⛔ **사유의 미충족 목록** (F-360) — 판정기 끝 줄만 실으면 `G11` 하나만 보인다. 이 케이스가
    #    없으면 판정기 `UNMET:` 출력 형식이 바뀔 때 사유가 조용히 한 줄로 퇴화한다. 상한 8 + 생략 수.
    ("multi-unmet",      "multi",          {}, {}, 2, "— G1, G2, G3, G4, G5, G6, G7, G8 …외 3건"),
    # ⛔ **판정기 쓰기 호출도 소유다** (F-377) — `--only` · 기본 실행 · `$L` 변수 경로 · source 한 env 파일(F-422, 명령
    #    줄에 'gates' · 'plan.md' · 판정기 이름이 없다 — 선필터가 줄을 버리면 이 케이스가 통과한다). 짝: `--status --only`
    #    는 읽기라 소유가 아니다. 원장 인자를 못 풀면 '대상 미상 쓰기' 로 그 쓰기가 돌던 폴더 아래 원장 판정(fail-closed · F-554).
    ("owned-only",       "unmet",          {"transcript": "only"}, {}, 2, '"decision": "block"'),
    ("owned-default",    "unmet",          {"transcript": "default"}, {}, 2, '"decision": "block"'),
    ("owned-var-L",      "unmet",          {"transcript": "var-L"}, {}, 2, '"decision": "block"'),
    ("owned-sourced",    "unmet",          {"transcript": "sourced"}, {}, 2, '"decision": "block"'),
    ("foreign-status-only", "unmet",       {"transcript": "status-only"}, {}, 0, "다른 세션의 원장"),
    # 원장 인자를 못 푼 쓰기 — 그 쓰기가 돌던 폴더 아래 원장은 이 세션 원장으로 판정한다(fail-closed · F-377)
    ("unknown-target",   "unmet",          {"transcript": "unknown"}, {}, 2, "대상 미상 쓰기"),
    # F-554 — 그 쓰기가 원장 밖 폴더에서 돌았으면 후보가 없다: 남의 원장으로 막지 않는다(사유만) · 상대 경로는 transcript 줄의 cwd 로 푼다
    ("f554-unresolvable-not-blocking", "unmet", {"transcript": "unknown-elsewhere"}, {}, 0, "대상 미상 쓰기"),
    ("f554-var-ledger-resolved", "unmet",  {"transcript": "rel-evcwd"}, {}, 2, '"decision": "block"'),
    # 루프 몸체가 환경 접두(`VAR=1 python3 gate_check.py …`)로 시작해도 지원 루프다 — 다른 폴더에서 `cd 티켓 &&` 로 돈 자기 원장을 소유로 막는다
    ("loop-env-prefix-owned", "unmet",     {"transcript": "loop-env-prefix"}, {}, 2, '"decision": "block"'),
    # 미상 쓰기가 폴더 밖 원장을 글자로 가리킨다(`../TICKET-0000/gates/plan.md`) — 그 원장은 후보다(막는다)
    ("f554-unknown-literal-outside-cwd", "unmet", {"transcript": "unknown-literal-outside"}, {}, 2, "대상 미상 쓰기"),
    # 미상 쓰기가 `..` 폴더를 뒤져 원장을 찾는다(`$(find ../TICKET-0000 -name plan.md)`) — 글자에 원장 경로가 없어도 그 폴더 아래는 후보다
    ("f554-unknown-find-parent", "unmet",  {"transcript": "unknown-find-parent"}, {}, 2, "대상 미상 쓰기"),
    # 같은 명령에서 cd 한 뒤의 상대 경로(`cd 티켓 && L=$(realpath gates/plan.md)`) — cd 대상 아래도 후보다
    ("f554-unknown-after-cd", "unmet",     {"transcript": "unknown-after-cd"}, {}, 2, "대상 미상 쓰기"),
    # cd 대상을 못 풀었다 — 그 쓰기가 어디서 돌았는지 모르므로 전 원장(fail-closed)
    ("f554-unknown-cd-unresolved", "unmet", {"transcript": "unknown-cd-unresolved"}, {}, 2, "대상 미상 쓰기"),
    # 절대 경로로 폴더 밖을 뒤진다(`$(find /abs/TICKET-0000 …)`) — 그 폴더 아래도 후보다
    ("f554-unknown-find-abs", "unmet",     {"transcript": "unknown-find-abs"}, {}, 2, "대상 미상 쓰기"),
    # ISSUE-202601 — `..` 이 첫 마디가 아닌 상대 폴더(`find ./../TICKET-0000`)도 정규화하면 폴더 밖 후보다
    ("r3-f554-dotdot-mid-unknown", "unmet", {"transcript": "r3-find-dotdot-mid"}, {}, 2, "대상 미상 쓰기"),
    # 폴더를 변수로만 넘긴 검색(`$(find "$X" …)`) — 그 폴더를 모르므로 전 원장이 후보다
    ("r3-f554-find-var-unknown", "unmet", {"transcript": "r3-find-var"}, {}, 2, "대상 미상 쓰기"),
    # 표 밖 꼴(이스케이프된 > 에 붙은 연산자)로 원장을 쓴다 — 못 읽은 명령은 통과가 아니라 원장 쓰기 후보다(F-458)
    ("r3-unknown-final-stop-hook", "unmet", {"transcript": "r3-unlexable"}, {}, 2, "대상 미상 쓰기"),
    # 함수 정의는 토크나이저가 읽지만(Func) 본문의 판정기 호출은 이름으로 불릴 때 돈다 — 함수를 따라가지 않으므로 대상 미상이다(공백 꼴 포함)
    ("r3-s1-funcdef-stop-hook-unknown", "unmet", {"transcript": "r3-funcdef"}, {}, 2, "대상 미상 쓰기"),
    # 본문 안 쓰기 명령은 본문보다 앞의 같은 이름 정의만 면제한다 — 뒤 정의(`f() { tee -a 원장; }; f; tee() { :; }`)의 본문 tee 는 외부 명령이라 쓰기다(소유 차단)
    ("r3-s1-funcdef-body-write-later-def", "unmet", {"transcript": "r3-funcdef-later-def"}, {}, 2, "대상 미상 쓰기"),
    # r3 적대 검토 ISSUE-003 — heredoc 을 정규식으로 지우기 전에 원문을 읽는다: 본문의 표 밖 꼴 · 실행되는 본문 치환의 쓰기
    ("r3-f458-heredoc-unknown-stop-hook", "unmet", {"transcript": "r3-heredoc-unknown"}, {}, 2, "대상 미상 쓰기"),
    ("r3-f458-heredoc-exec-stop-hook", "unmet", {"transcript": "r3-heredoc-exec"}, {}, 2, "대상 미상 쓰기"),
    # r3 적대 검토 2차 — 글자 사전 필터보다 토크나이저가 먼저다(`$'…\141…'` 로 감춘 원장 경로) · 따옴표가 낀 원장 경로(`pl""an.md`) ·
    # 따옴표 안 `<<EOF` 가 뒤 명령을 heredoc 본문으로 삼키지 않는다
    ("r3-f458-ansi-hidden-stop-hook", "unmet", {"transcript": "r3-ansi-hidden"}, {}, 2, "대상 미상 쓰기"),
    ("r3-f458-quoted-ledger-stop-hook", "unmet", {"transcript": "r3-quoted-ledger"}, {}, 2, '"decision": "block"'),
    ("r3-f458-heredoc-quote-marker-stop-hook", "unmet", {"transcript": "r3-heredoc-quote-marker"}, {}, 2, '"decision": "block"'),
    # 글롭 cd(`cd …/TICKET-000?`) — 어느 폴더인지 확정되지 않았다(전 원장)
    ("f554-unknown-cd-glob", "unmet",      {"transcript": "unknown-cd-glob"}, {}, 2, "대상 미상 쓰기"),
    # `L=값 명령 "$L"` — 앞머리 대입은 그 명령의 환경이라 인자는 대입 전 값으로 편다(셸 규칙). 먼저 반영하면 남의 경로를 소유로 읽고 자기 원장을 놓친다
    ("temp-prefix-arg",  "unmet",          {"transcript": "temp-prefix-arg"}, {}, 2, '"decision": "block"'),
    # F-458 — 값이 물려받은 환경 변수에서 오는 `D=…; cd "$D" && … "$D/gates/plan.md"` 꼴도 소유다
    ("f458-cd-var-ledger-owned", "unmet",  {"transcript": "cd-env-var"}, {}, 2, '"decision": "block"'),
    # ⛔ **예산 소진은 통과가 아니다** (F-378 · F-404) — 소유 원장을 판정하지 못하면 미판정 수를 사유로 막는다.
    ("budget-undecided", "unmet",          {"transcript": "write"}, {"FZ_GATES_HOOK_BUDGET_S": "0"}, 2, "소유 원장 1개 미판정"),
    # 대상 미상 쓰기의 시각 — 그 쓰기가 적힌 줄의 시각(여유 2초를 뺀 값) 뒤에 한 번도 고쳐지지 않은 원장은 그 쓰기가 쓴 원장일 수 없다:
    # 후보에서 빠져 남의 원장으로 경고만 하고, 예산도 먹지 않는다(예산 0 이어도 '소유 원장 미판정' 이 아니다). 쓰기 뒤(또는 여유 안)에
    # 고쳐진 원장 · 시각을 못 읽거나 시간대가 없는 줄은 지금처럼 후보다(fail-closed)
    ("w3-unknown-stale-foreign", "unmet",  {"transcript": "unknown-ts-future"}, {}, 0, "그 쓰기 뒤 바뀌지 않은 원장 1개는 후보에서 뺐다"),
    ("w3-unknown-fresh-owned", "unmet",    {"transcript": "unknown-ts-past"}, {}, 2, "대상 미상 쓰기"),
    ("w3-unknown-ts-unparsed", "unmet",    {"transcript": "unknown-ts-bad"}, {}, 2, "대상 미상 쓰기"),
    ("w3-unknown-ts-in-slack", "unmet",    {"transcript": "unknown-ts-slack"}, {}, 2, "대상 미상 쓰기"),
    ("w3-unknown-ts-naive", "unmet",       {"transcript": "unknown-ts-naive"}, {}, 2, "대상 미상 쓰기"),
    ("w3-stale-candidate-budget", "unmet", {"transcript": "unknown-ts-future"}, {"FZ_GATES_HOOK_BUDGET_S": "0"}, 0, "다른 세션의 원장 1개 미판정"),
    # F-757 — 원장의 마지막 변경이 이 세션이 멈춰 있던 동안이면(쓰기 결과 뒤 · 다음 사건 전) 다른 세션의 변경이다: 막지 않는다 ·
    # 쓰기 결과 전에 바뀌었으면 이 세션 몫(막는다) · 백그라운드 쓰기는 끝나는 시각을 몰라 지금처럼 후보(fail-closed)
    ("f757-foreign-change-after-idle", "unmet", {"transcript": "f757-foreign"}, {}, 0, "이 세션의 쓰기로 설명되지 않는 원장 1개"),
    ("f757-own-change-in-window", "unmet", {"transcript": "f757-own"}, {}, 2, "대상 미상 쓰기"),
    ("f757-background-write-kept", "unmet", {"transcript": "f757-bg"}, {}, 2, "대상 미상 쓰기"),
    ("f757-parallel-result-first-kept", "unmet", {"transcript": "f757-parallel"}, {}, 2, "대상 미상 쓰기"),
    # F-1322 — 백그라운드의 대상 미상 쓰기만으로 후보가 된 원장: 이 세션이 그 작업 폴더를 쓴 적이 없으면 막지 않는다(결과 글에만 나온 이름은 쓴 것이 아니다)
    ("f1322-background-neighbor-passes", "unmet", {"transcript": "f1322-neighbor"}, {}, 0, ""),
    ("f1322-name-only-in-result-passes", "unmet", {"transcript": "f1322-seen-only"}, {}, 0, ""),
    ("f1322-linked-folder-kept", "unmet", {"transcript": "f1322-linked"}, {}, 2, "대상 미상 쓰기"),   # 폴더 링크 안에서 썼다 — 도구 줄에 링크 이름만 있다
)
# 반복 발사가 필요한 케이스 — 이름 → 발사 횟수
REPEAT_CASES = {"loop-guard": MAX_BLOCKS + 1, "loop-guard-churn": MAX_BLOCKS + 1}
# 발사 사이에 원장을 변조하는 케이스 — 판정은 그대로 두고 내용만 바꾼다
MUTATE_CASES = {"loop-guard-churn"}


PROBE_LAYOUT = {
    "d1": "gates", "d3": "a/b/gates", "d4": "a/b/c/gates", "git": ".git/gates",
}


def _write_probe_ledger(root, spec):
    """`spec` = `[배치:]종류`. 배치 미지정이면 깊이 2(`TICKET-0000/gates`). `multi` 는 미충족 11개."""
    layout, _, kind = spec.rpartition(":")
    rel = PROBE_LAYOUT.get(layout, "TICKET-0000/gates")
    gates = root / rel
    gates.mkdir(parents=True, exist_ok=True)
    name = "plan.draft.md" if kind == "draft" else "plan.md"
    state = "closed" if kind == "closed" else "active"
    approved = "APPROVED: yes\n" if kind in ("approved", "planned") else ""
    body = ("# Gates: self-test\n"
            f"ROOT: {gates.parent}\n"
            f"STATE: {state}\n"
            f"{approved}"
            "Scope: hook 계약 검증\n\n"
            "- [ ] G1: 판정 대상\n"
            "  CRITERION: 사람이 읽는 합격 조건\n"
            "  CHECK: echo ok\n"
            "  EXPECT: ok\n"
            "  CWD: /usr\n"
            "  EVIDENCE: pending\n")
    if kind == "multi":
        body += "".join(f"\n- [ ] G{i}: 판정 대상\n"
                        "  CRITERION: 사람이 읽는 합격 조건\n"
                        "  CHECK: echo ok\n"
                        "  EXPECT: ok\n"
                        "  CWD: /usr\n"
                        "  EVIDENCE: pending\n" for i in range(2, 12))
    target = gates / name
    target.write_text(body, encoding="utf-8")
    if kind in ("approved", "planned"):
        # ⛔ 닭-달걀: 도장을 계산하려면 파싱해야 하는데 `APPROVED: yes` 면 파싱이
        #    전수 도장을 요구한다. `--finalize` 가 정확히 그 순서를 아는 유일한 경로다
        #    — draft 로 쓰고 확정을 맡긴다. (직접 계산하려다 LedgerError 를 봤다)
        #    `planned` 는 확정 뒤 착수 전 전이까지 판정기에 맡긴다(fz-plan 4.5 순서).
        target.write_text(body.replace("APPROVED: yes\n", ""), encoding="utf-8")
        steps = [["--finalize"]] + ([["--set-state", "planned"]] if kind == "planned" else [])
        for step in steps:
            subprocess.run(
                [sys.executable, str(ROOT / "scripts" / "gate_check.py"), *step, str(target)],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                stdin=subprocess.DEVNULL, timeout=30, check=False)


def _write_probe_transcript(root, kind: str, ledger: Path) -> Path:
    """세션 기록 흉내 — `none` 은 원장 경로를 **출력만** 한 줄(grep 결과 인용), `write` 는
    `Write` tool_use, `bash` 는 `--finalize` Bash tool_use. 진단 세션이 남의 원장 경로를
    인용하는 것이 소유로 잡히면 안 되므로 `none` 에도 경로를 넣는다."""
    tp = root / "transcript.jsonl"
    def tool_use(name, inp, cwd=None, ts=None, tid=None):
        blk = {"type": "tool_use", "name": name, "input": inp}
        if tid:
            blk["id"] = tid
        ev = {"type": "assistant", "message": {"content": [blk]}}
        if cwd is not None:
            ev["cwd"] = str(cwd)
        if ts is not None:
            ev["timestamp"] = ts
        return json.dumps(ev, ensure_ascii=False)
    lines = [json.dumps({"type": "user", "message": {"content": f"미충족 게이트: {ledger}"}},
                        ensure_ascii=False),
             tool_use("Bash", {"command": f"grep -n STATE {ledger}"})]
    if kind == "write":
        lines.append(tool_use("Write", {"file_path": str(ledger), "content": "x"}))
    elif kind == "bash":
        lines.append(tool_use("Bash", {"command": f"python3 gate_check.py --finalize {ledger}"}))
    elif kind == "bash-cd":
        lines.append(tool_use("Bash", {"command": f"cd {ledger.parent}\ncp plan.draft.md plan.md\n"
                                                  f"python3 gate_check.py --finalize plan.md"}))
    elif kind == "bash-var":
        lines.append(tool_use("Bash", {"command": f"W={ledger.parent.parent}\n"
                                                  f"python3 gate_check.py --confirm G1 \"$W/gates/plan.md\""}))
    elif kind == "heredoc-cite":
        # ⛔ 발견 레지스트리에 사건을 기록하는 모양 — 원장 경로는 **본문에 인용**될 뿐이고
        #    리다이렉션 대상은 다른 파일이다. 이것이 소유로 잡히면 기록이 소유를 만든다.
        # ⛔ 본문에 **코드 인용**을 넣는다. 실제 레지스트리 항목은 수정안을 코드로 인용하므로
        #    `write_text(` 같은 쓰기 신호가 문서 안에 들어온다 — 신호만 보고 코드로 판정하면
        #    이 케이스가 소유로 잡힌다(2026-09-11 실측 오탐의 정확한 모양).
        lines.append(tool_use("Bash", {"command":
            f"cat > {root}/finding.md <<'EOF'\n막은 원장: {ledger}\n판정: {ledger} — G1\n"
            "수정안: p.write_text(s) 로 원장을 갱신했다\nEOF"}))
    elif kind == "redirect":
        lines.append(tool_use("Bash", {"command": f"echo 'ABANDON: G1 사유' >> {ledger}"}))
    elif kind == "only":
        lines.append(tool_use("Bash", {"command": f"python3 gate_check.py --only G1 {ledger}"}))
    elif kind == "default":
        lines.append(tool_use("Bash", {"command": f"python3 -B gate_check.py {ledger} 2>&1"}))
    elif kind == "var-L":
        lines.append(tool_use("Bash", {"command": 'G="${FZ_PLUGIN_ROOT}/scripts/gate_check.py"\n'
                                                  f'L={ledger}\npython3 "$G" --reverify "$L"'}))
    elif kind == "sourced":
        # 원장 경로 · 판정기 경로를 env 파일이 준다 — 명령 줄에는 'gates' · 'plan.md' · 'gate_check' 가 없다
        envf = root / "probe-env.sh"
        envf.write_text(f'export G="${{FZ_PLUGIN_ROOT}}/scripts/gate_check.py"\nexport L={ledger}\n', encoding="utf-8")
        lines.append(tool_use("Bash", {"command": f'. {envf} && python3 "$G" --set-state active "$L"'}))
    elif kind == "status-only":
        lines.append(tool_use("Bash", {"command": f"python3 gate_check.py --status --only G1 {ledger}"}))
    elif kind == "unknown":
        lines.append(tool_use("Bash", {"command": 'python3 gate_check.py --only G1 "$LEDGER_FROM_PROFILE"'}))
    elif kind.startswith("unknown-ts-"):
        # `unknown` 과 같은 대상 미상 쓰기 + 그 줄의 시각 — 원장(이미 썼다)의 수정 시각보다 한 시간 뒤 · 한 시간 앞 · 1초 뒤(여유 안) ·
        # 못 읽는 글 · 시간대 없는 먼 뒤
        iso = lambda t: datetime.fromtimestamp(t, timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")
        mtime = ledger.stat().st_mtime
        ts = {"unknown-ts-future": iso(mtime + 3600), "unknown-ts-past": iso(mtime - 3600), "unknown-ts-slack": iso(mtime + 1.0),
              "unknown-ts-bad": "not-a-time", "unknown-ts-naive": "2099-01-01T00:00:00.000"}[kind]
        lines.append(tool_use("Bash", {"command": 'python3 gate_check.py --only G1 "$LEDGER_FROM_PROFILE"'}, ts=ts))
    elif kind.startswith(("f757-", "f1322-")):
        # F-757 — 쓰기 · 그 결과 줄 · 뒤 사건. 원장 수정 시각 기준: foreign = 쓰기 2시간 전 · 결과 10초 뒤 · 원장은 그 뒤(멈춘 동안) 바뀜 ·
        # own = 쓰기 5초 전 · 결과가 원장 수정 뒤 · bg = foreign 과 같은 시각이지만 백그라운드(끝나는 시각 미상)
        iso = lambda t: datetime.fromtimestamp(t, timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")
        mtime = ledger.stat().st_mtime
        w_ts, r_ts = {"f757-foreign": (mtime - 7200, mtime - 7190), "f757-own": (mtime - 5, mtime + 1),
                      "f757-bg": (mtime - 7200, mtime - 7190), "f1322-neighbor": (mtime - 7200, mtime - 7190),
                      "f1322-seen-only": (mtime - 7200, mtime - 7190), "f1322-linked": (mtime - 7200, mtime - 7190), "f757-parallel": (mtime - 7200, mtime + 1)}[kind]
        cmd_inp = {"command": 'python3 gate_check.py --only G1 "$LEDGER_FROM_PROFILE"'}
        if kind.startswith("f1322-"):              # 공통 줄의 `grep … 원장` 은 그 폴더를 쓴 것이다 — 뺀다
            del lines[1]
        if kind in ("f757-bg", "f1322-neighbor", "f1322-seen-only", "f1322-linked"):
            cmd_inp["run_in_background"] = True
        if kind == "f757-bg":                      # 이 세션이 그 작업 폴더를 쓴 적이 있다
            lines.append(tool_use("Bash", {"command": f"ls {ledger.parent.parent}"}, ts=iso(w_ts - 60)))
        if kind == "f1322-seen-only":              # 폴더 이름이 도구 결과에만 나왔다 — 쓴 것이 아니다
            lines.append(json.dumps({"type": "user", "timestamp": iso(w_ts - 60),
                                     "message": {"content": [{"type": "tool_result", "tool_use_id": "toolu_x", "content": str(ledger)}]}}))
        work = ledger.parent.parent
        if kind == "f1322-linked":
            real = root / "a" / "b" / "c" / "d" / "real"      # 원장 찾기 깊이 밖 — 링크 자리만 찾힌다
            real.parent.mkdir(parents=True)
            work.rename(real)
            work.symlink_to(real)
        lines.append(tool_use("Bash", cmd_inp, cwd=work if kind == "f1322-linked" else None, ts=iso(w_ts), tid="toolu_w"))
        if kind == "f757-parallel":   # 다른 도구의 결과가 먼저 온다(쓰기는 아직 돈다) — 끝 시각은 짝 결과 줄이다
            lines.append(json.dumps({"type": "user", "timestamp": iso(w_ts + 1),
                                     "message": {"content": [{"type": "tool_result", "tool_use_id": "toolu_other", "content": "ok"}]}}))
        lines.append(json.dumps({"type": "user", "timestamp": iso(r_ts),
                                 "message": {"content": [{"type": "tool_result", "tool_use_id": "toolu_w", "content": "ok"}]}},
                                ensure_ascii=False))
        lines.append(json.dumps({"type": "user", "timestamp": iso(mtime + 3600), "message": {"content": "다시 왔다"}}, ensure_ascii=False))
    elif kind == "unknown-elsewhere":
        lines.append(tool_use("Bash", {"command": 'python3 gate_check.py --only G1 "$LEDGER_FROM_PROFILE"'}, cwd=root / "elsewhere"))
    elif kind == "loop-env-prefix":
        lines.append(tool_use("Bash", {"command": f"cd {ledger.parent.parent} && for s in G1 G2; do FZ_X=1 python3 gate_check.py --only $s gates/plan.md; done"},
                              cwd=root / "elsewhere"))
    elif kind == "unknown-literal-outside":
        lines.append(tool_use("Bash", {"command": 'L=$(realpath ../TICKET-0000/gates/plan.md) && python3 gate_check.py --finalize "$L"'},
                              cwd=root / "elsewhere"))
    elif kind == "unknown-find-parent":
        lines.append(tool_use("Bash", {"command": 'L=$(find ../TICKET-0000 -name plan.md -print -quit) && python3 gate_check.py --finalize "$L"'},
                              cwd=root / "elsewhere"))
    elif kind == "unknown-after-cd":
        lines.append(tool_use("Bash", {"command": f'cd {ledger.parent.parent} && L=$(realpath gates/plan.md) && python3 gate_check.py --finalize "$L"'},
                              cwd=root / "elsewhere"))
    elif kind == "unknown-find-abs":
        lines.append(tool_use("Bash", {"command": f'L=$(find {ledger.parent.parent} -name plan.md -print -quit) && python3 gate_check.py --finalize "$L"'},
                              cwd=root / "elsewhere"))
    elif kind == "r3-find-dotdot-mid":
        lines.append(tool_use("Bash", {"command": 'L=$(find ./../TICKET-0000 -name plan.md -print -quit) && python3 gate_check.py --finalize "$L"'},
                              cwd=root / "elsewhere"))
    elif kind == "r3-find-var":
        lines.append(tool_use("Bash", {"command": 'L=$(find "$FZ_PROBE_UNSET_DIR" -name plan.md -print -quit) && python3 gate_check.py --finalize "$L"'},
                              cwd=root / "elsewhere"))
    elif kind == "r3-heredoc-unknown":
        lines.append(tool_use("Bash", {"command": f'cd {ledger.parent} && cat <<EOF\n$(printf x > ${{L:-"plan.md"}})\nEOF\n'},
                              cwd=root / "elsewhere"))
    elif kind == "r3-heredoc-exec":
        lines.append(tool_use("Bash", {"command": f"cd {ledger.parent} && cat <<EOF\n$(printf x > plan.md)\nEOF\n"}, cwd=root / "elsewhere"))
    elif kind == "r3-ansi-hidden":
        lines.append(tool_use("Bash", {"command": f"cd {ledger.parent.parent} && printf x > $'gates/pl\\141n.md'"}, cwd=root / "elsewhere"))
    elif kind == "r3-quoted-ledger":
        lines.append(tool_use("Bash", {"command": f'cd {ledger.parent} && printf x > pl""an.md'}, cwd=root / "elsewhere"))
    elif kind == "r3-heredoc-quote-marker":
        lines.append(tool_use("Bash", {"command": f'cd {ledger.parent} && echo "<<EOF"\nprintf x > plan.md\nEOF\n'}, cwd=root / "elsewhere"))
    elif kind == "r3-unlexable":
        lines.append(tool_use("Bash", {"command": f"cd {ledger.parent} && printf x \\>> plan.md"}, cwd=root / "elsewhere"))
    elif kind == "r3-funcdef":
        lines.append(tool_use("Bash", {"command": f"cd {ledger.parent} && f () {{ printf x > plan.md; }}; f"}, cwd=root / "elsewhere"))
    elif kind == "r3-funcdef-later-def":
        # 원장 쓰기 신호는 본문 tee 하나뿐이다 — 다른 신호(리다이렉트 · 판정기 호출 · 원장 글자를 든 표 밖 명령)가 섞이면 면제 규칙을 되돌려도 막혀 이 케이스가 그 회귀를 못 본다
        lines.append(tool_use("Bash", {"command": f"f() {{ tee -a {ledger}; }}; f; tee() {{ :; }}"}, cwd=root / "elsewhere"))
    elif kind == "r3-touch":
        lines.append(tool_use("Bash", {"command": f"cd {ledger.parent} && touch plan.md"}, cwd=root / "elsewhere"))
    elif kind == "r3-dash-c":
        lines.append(tool_use("Bash", {"command": f"dash -c 'touch {ledger}'"}, cwd=root / "elsewhere"))
    elif kind == "r3-bash-c-cd":
        lines.append(tool_use("Bash", {"command": f"bash -c 'cd {ledger.parent.parent}; printf x > gates/plan.md'"}, cwd=root / "elsewhere"))
    elif kind == "r3-spliced-quote":
        lines.append(tool_use("Bash", {"command": f"W={ledger.parent.parent}; python3 -c 'open(\"'$W'/gates/plan.md\",\"w\")'"}, cwd=root / "elsewhere"))
    elif kind == "r3-funcdef-read":
        lines.append(tool_use("Bash", {"command": f"g() {{ grep -n STATE {ledger}; }}; g"}, cwd=root / "elsewhere"))
        # 본문 안 호출의 같은 이름 함수 — 이름과 무관하게 본문보다 앞의 정의로만 함수다(쓰지 않는다)
        lines.append(tool_use("Bash", {"command": f"rm() {{ :; }}; f() {{ rm -f {ledger}; }}; f"}, cwd=root / "elsewhere"))
    elif kind == "r3-named-no-literal":
        lines.append(tool_use("Bash", {"command": f"python3 tool.py --root {root} --gates-report"}, cwd=root))
    elif kind == "r6-cd-chain":
        lines.append(tool_use("Bash", {"command": "cd TICKET-0000; cd gates; printf x > plan.md"}, cwd=root))
    elif kind == "r6-subshell-cd":
        lines.append(tool_use("Bash", {"command": "(cd elsewhere && true); (cd TICKET-0000 && printf x > gates/plan.md)"}, cwd=root))
    elif kind == "r6-cd-redirect":
        lines.append(tool_use("Bash", {"command": "cd /tmp > TICKET-0000/gates/plan.md"}, cwd=root))
    elif kind == "r6-env-ledger":
        lines.append(tool_use("Bash", {"command": 'printf x > "$FZ_HOOK_PROBE_LEDGER"'}, cwd=root / "elsewhere"))
    elif kind == "r6-env-ledger-named":
        lines.append(tool_use("Bash", {"command": 'python3 edit.py "$FZ_HOOK_PROBE_LEDGER"'}, cwd=root / "elsewhere"))
    elif kind == "r6-second-assign":
        lines.append(tool_use("Bash", {"command": "A=unused B=TICKET-0000; python3 -c 'import sys; open(sys.argv[1], \"w\")' \"$B/gates/plan.md\""},
                              cwd=root))
    elif kind == "unknown-cd-glob":
        lines.append(tool_use("Bash", {"command": f'cd {str(ledger.parent.parent)[:-1]}? && python3 gate_check.py --finalize gates/plan.md'},
                              cwd=root / "elsewhere"))
    elif kind == "unknown-cd-unresolved":
        lines.append(tool_use("Bash", {"command": 'cd "$FZ_PROBE_UNSET_DIR" && python3 gate_check.py --finalize gates/plan.md'},
                              cwd=root / "elsewhere"))
    elif kind == "temp-prefix-arg":
        lines.append(tool_use("Bash", {"command": 'L=../TICKET-0000/gates/plan.md; for s in G1 G2; do '
                                                  'L=../OTHER/gates/plan.md python3 gate_check.py --only "$s" "$L"; done'},
                              cwd=root / "elsewhere"))
    elif kind == "rel-evcwd":
        # 앞 호출에서 `cd …/TICKET-0000` 한 뒤의 상대명 — 명령 안에 cd 가 없고 transcript 줄의 cwd 만 그 폴더다
        lines.append(tool_use("Bash", {"command": "python3 gate_check.py --finalize gates/plan.md"}, cwd=ledger.parent.parent))
    elif kind == "cd-env-var":
        # 줄의 cwd 는 원장 밖 — 환경으로 풀지 못하면 대상 미상이 되고 후보도 0 이라(F-554) 막지 않는다. 풀어야 소유로 막는다
        lines.append(tool_use("Bash", {"command": 'D="$FZ_HOOK_PROBE_ROOT/TICKET-0000"; cd "$D" && '
                                                  'python3 "${FZ_PLUGIN_ROOT}/scripts/gate_check.py" --finalize "$D/gates/plan.md"'},
                              cwd=root / "elsewhere"))
    elif kind == "py-c":
        # ⛔ heredoc 이 아닌 인터프리터 인자. 이 형태를 놓치면 자기 원장을 이렇게 만든
        #    세션이 소유 0 이 되어 미충족 게이트를 남긴 채 끝난다(fail-open).
        lines.append(tool_use("Bash", {"command":
            f"""python3 -c "import pathlib; pathlib.Path('{ledger}').write_text('x')" """.strip()}))
    elif kind == "py-c-read":
        # 짝 케이스 — 같은 `-c` 형태인데 **읽기만** 한다. 소유가 되면 안 된다.
        lines.append(tool_use("Bash", {"command":
            f"""python3 -c "print(open('{ledger}').read())" """.strip()}))
    elif kind == "py-heredoc":
        # ⛔ 이 리포가 파일을 고치는 관용구. heredoc 본문을 데이터로 보고 지우면 이 쓰기가
        #    사라지고, 자기 원장을 이렇게 만든 세션의 게이트가 전부 통과한다(fail-open).
        lines.append(tool_use("Bash", {"command":
            "python3 - <<'PY'\nimport pathlib\n"
            f"pathlib.Path('{ledger}').write_text('x')\nPY"}))
    tp.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return tp


# 종료 훅 훑기 셀 — 세션 = 심볼 도구 점검 프로브 `mcp-sweep`(끝난 실행 넷: 성공 1 · 0회 · 해당 없음 · 켜진 언어 파일에 전부 오류) ·
# 상태 기록 = 작업 폴더의 `TICKET-0000/evidence/tools.md`(active · 실행보다 먼저 씀). 검사가 이 여섯 이름을 센다 — 새 셀은 다른 접두를 쓴다
SWEEP_CELLS = ("sweep-notice", "sweep-quiet", "sweep-off", "sweep-budget", "sweep-error", "sweep-block-kept")


def _notice_docs(notice: str) -> list:
    """알림 줄의 '낱말 뜻' 문서 경로 — 라벨 뒤부터 다음 ` · ` 칸(또는 줄 끝) 앞의 `.md` 까지. 경로에 공백 · 괄호 · `·` 가 있어도 통째다."""
    return re.findall(r"낱말 뜻 (/.+?\.md)(?= · |$)", notice)


def _sweep_cell(name: str, home: Path, ledger_env: str) -> str:
    """훑기 셀 하나 → 실패 사유(통과면 빈 글). sweep-quiet 만 그 상태 기록을 이 세션이 쓰지 않았다(상태 모름 → 미판정 → 조용).
    sweep-error · sweep-block-kept 는 이 세션이 쓴 미충족 원장이 있다(막는 판정)."""
    import shutil
    import tempfile
    d = Path(tempfile.mkdtemp(prefix="fz-hook-sweep-"))
    try:
        import fz_wf_metrics                             # 같은 scripts/ — 심볼 도구 점검의 프로브 작성기만 빌린다
        sess = d / "projects" / "sess-sweep"
        fz_wf_metrics._write_probe(str(sess), "mcp-sweep")
        state = d / "TICKET-0000" / "evidence" / "tools.md"
        state.parent.mkdir(parents=True)
        shutil.copy2(sess / "state" / "tools.md", state)     # mtime 까지 — 실행보다 먼저 쓴 상태 기록
        write = lambda path: json.dumps({"type": "assistant", "cwd": str(d), "message": {"content": [
            {"type": "tool_use", "name": "Write", "input": {"file_path": str(path), "content": "x"}}]}}, ensure_ascii=False)
        lines = [] if name == "sweep-quiet" else [write(state)]
        if name in ("sweep-error", "sweep-block-kept"):
            _write_probe_ledger(d, "unmet")
            lines.append(write(d / "TICKET-0000" / "gates" / "plan.md"))
        Path(str(sess) + ".jsonl").write_text("\n".join(lines) + "\n", encoding="utf-8")
        runs = d / "runs"
        env = dict(os.environ, HOME=str(home), **{RUN_STATE_ENV: str(runs)})
        for var in (ledger_env, "FZ_GATES_OFF", "FZ_GATES_TRACE", BUDGET_ENV, SWEEP_BUDGET_ENV, SWEEP_OFF_ENV):
            env.pop(var, None)
        env.update({"sweep-off": {"FZ_GATES_OFF": "1"}, "sweep-budget": {SWEEP_BUDGET_ENV: "0"}}.get(name, {}))
        if name == "sweep-error":                        # 실행 상태 폴더를 만들 수 없다(파일 아래) — 훑기 안에서 예외가 난다
            (d / "blocker").write_text("x", encoding="utf-8")
            env[RUN_STATE_ENV] = str(d / "blocker" / "runs")
        payload = {"hook_event_name": "Stop", "cwd": str(d), "session_id": f"selftest-{name}", "transcript_path": str(sess) + ".jsonl"}

        def fire():
            proc = subprocess.run([sys.executable, str(Path(__file__).resolve())], input=json.dumps(payload).encode(),
                                  stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env, timeout=60)
            out = (proc.stdout or b"").decode("utf-8", "replace").strip()
            try:
                notice = json.loads(out).get("systemMessage", "") if out else ""
            except (ValueError, AttributeError):
                notice = f"(JSON 아님) {out[:80]}"
            rec = runs / SWEEP_RECORD
            recs = [json.loads(x) for x in rec.read_text(encoding="utf-8").splitlines() if x.strip()] if rec.is_file() else []
            return proc.returncode, notice, (proc.stderr or b"").decode("utf-8", "replace"), recs

        code, notice, err, recs = fire()
        blocked = code == EXIT_BLOCK and '"decision": "block"' in err and "예상 외 오류" not in err
        sums = [r.get("summary", {}).get("suspect") for r in recs]
        if name == "sweep-notice":                       # 알림이 낱말 뜻을 적은 문서를 이 트리의 실제 경로로 가리킨다(설치만 한 사람이 읽을 곳)
            docs = _notice_docs(notice)
            named = bool(docs) and all(Path(p).is_file() and _under(Path(p), ROOT) for p in docs)
            # 뿌리 경로에 공백 · 괄호 · '·' 가 있어도 라벨 뒤 경로를 통째로 뽑는다 — 문서가 가운데(뒤에 ' · 기록') · 끝
            synth = [_notice_docs(s) for s in ("[fz] 워커 심볼 도구 점검 — 이번에 끝난 실행 4개 중 의심 1 (wf_sw2 MCP_WIRING_SUSPECT) · "
                                               "낱말 뜻 /x/a b/modules/symbol-tools-audit.md · 기록 /x/runs/mcp-sweep.jsonl",
                                               "[fz] 워커 심볼 도구 점검 · 낱말 뜻 /x/(a)·b/modules/symbol-tools-audit.md")]
            synth_ok = synth == [["/x/a b/modules/symbol-tools-audit.md"], ["/x/(a)·b/modules/symbol-tools-audit.md"]]
            return ("" if code == 0 and "의심 2" in notice and sums == [2] and named and synth_ok
                    else f"exit {code} · 알림 {notice!r} · 의심 {sums} · 문서 {docs} · 합성 알림의 문서 {synth}")
        if name == "sweep-quiet":
            ok = code == 0 and not notice and [r.get("summary", {}).get("undecided") for r in recs] == [2]
            return "" if ok else f"exit {code} · 알림 {notice!r} · 기록 {[r.get('summary') for r in recs]}"
        if name == "sweep-off":
            return "" if code == 0 and not notice and not runs.exists() else f"exit {code} · 알림 {notice!r} · 기록 폴더 {runs.exists()}"
        if name == "sweep-error":
            return "" if blocked and not notice else f"exit {code} (기대 {EXIT_BLOCK} — 막는 판정 그대로) · 알림 {notice!r} · stderr {err.strip()[:120]!r}"
        if name == "sweep-block-kept":
            return "" if blocked and not notice and sums == [2] else f"exit {code} · 알림 {notice!r} · 의심 {sums} (기대 막음 · 알림 없음 · 기록 [2])"
        first = [len(r.get("runs", [])) for r in recs]          # sweep-budget — 시간 상한에 걸려도 종료 코드 그대로 · 본 데까지 남는다
        env.pop(SWEEP_BUDGET_ENV)                                # 다음 종료 — 못 본 실행 셋만 본다
        code2, notice2, _err, recs = fire()
        then = [len(r.get("runs", [])) for r in recs]
        ok = code == 0 and code2 == 0 and first == [1] and then == [1, 3] and "의심 2" in notice2
        return "" if ok else f"exit {code}/{code2} · 실행 수 {first} → {then} (기대 [1] → [1, 3]) · 둘째 알림 {notice2!r}"
    except Exception as exc:                             # noqa: BLE001 — 셀 준비 실패도 실패로 센다
        return f"셀 실행 실패 {type(exc).__name__}: {exc}"
    finally:
        shutil.rmtree(d, ignore_errors=True)


# 플러그인 등록 · 감사 전용 셀 — 플러그인이 스스로 등록한 Stop 항목(`hooks/hooks.json` → `--audit-only`)은 게이트를 판정하지 않고 위 훑기만
# 한다. 설정에 전체 항목을 더한 머신은 같은 종료에 두 항목이 함께 돈다(잠금 · 미룬 알림). 이름에 `sweep-` 접두를 쓰지 않는다(위 여섯만 센다)
AUDIT_CELLS = ("audit-only-notice", "audit-only-no-block", "audit-only-quiet-errors", "audit-only-off", "audit-only-idle",
               "audit-only-one-record", "held-notice", "restored-notice", "plugin-hook-registration", "plugin-hook-python-fails",
               "plugin-hook-macos-guard", "run-gap-notice")
CELL_NOT_RUN = "미실행 — "               # 셀이 이 머리로 시작하는 사유를 돌려주면 실패가 아니라 미실행이다(통과로 세지 않고 따로 적는다)


def _audit_session(d: Path, ledger: bool) -> dict:
    """`sweep-notice` 와 같은 입력 — 심볼 도구 점검 프로브 `mcp-sweep` 세션 + 이 세션이 쓴 상태 기록(실행보다 먼저) → payload.
    `ledger` 면 이 세션이 쓴 미충족 원장을 더한다(설정의 전체 항목은 막는다)."""
    import shutil
    import fz_wf_metrics                                 # 같은 scripts/ — 심볼 도구 점검의 프로브 작성기만 빌린다
    sess = d / "projects" / "sess-sweep"
    fz_wf_metrics._write_probe(str(sess), "mcp-sweep")
    state = d / "TICKET-0000" / "evidence" / "tools.md"
    state.parent.mkdir(parents=True)
    shutil.copy2(sess / "state" / "tools.md", state)
    write = lambda path: json.dumps({"type": "assistant", "cwd": str(d), "message": {"content": [
        {"type": "tool_use", "name": "Write", "input": {"file_path": str(path), "content": "x"}}]}}, ensure_ascii=False)
    lines = [write(state)]
    if ledger:
        _write_probe_ledger(d, "unmet")
        lines.append(write(d / "TICKET-0000" / "gates" / "plan.md"))
    Path(str(sess) + ".jsonl").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return {"hook_event_name": "Stop", "cwd": str(d), "session_id": "selftest-audit", "transcript_path": str(sess) + ".jsonl"}


def _registration_cell(d: Path) -> str:
    """`hooks/hooks.json` — 최상위 키 `hooks` 하나(command 훅만 — `modules` 키 · hooks 모듈은 루트에 두지 않고 `mods/` 하위 플러그인에 둔다) ·
    Stop 하나 · 명령 하나 · `${CLAUDE_PLUGIN_ROOT}` 로 이 파일을 `--audit-only` 로 부른다 · python3 가드 · 시간 상한.
    명령을 실제로 돌려 python3 가 없거나 플러그인 루트가 비어도 조용히(exit 0 · 출력 0바이트) 끝나는지 본다."""
    try:
        data = json.loads((ROOT / "hooks" / "hooks.json").read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        return f"hooks/hooks.json 을 읽지 못했다 — {type(exc).__name__}"
    if not isinstance(data, dict) or sorted(data) != ["hooks"]:
        return f"최상위 키가 hooks 하나가 아니다: {sorted(data) if isinstance(data, dict) else type(data).__name__}"
    hooks = data.get("hooks") if isinstance(data, dict) else None
    if not isinstance(hooks, dict) or sorted(hooks) != ["Stop"]:
        return f"사건이 Stop 하나가 아니다: {sorted(hooks) if isinstance(hooks, dict) else hooks!r}"
    cmds = [h for g in hooks["Stop"] if isinstance(g, dict) for h in g.get("hooks") or []]
    if len(cmds) != 1 or not isinstance(cmds[0], dict) or cmds[0].get("type") != "command":
        return f"명령이 하나가 아니다: {cmds!r}"
    cmd, timeout = str(cmds[0].get("command") or ""), cmds[0].get("timeout")
    missing = [w for w in ('"${CLAUDE_PLUGIN_ROOT}/scripts/gate_stop_hook.py" --audit-only', "command -v python3") if w not in cmd]
    if missing or not isinstance(timeout, (int, float)) or timeout <= SWEEP_CAP_S + 1:
        return f"명령 {cmd!r} 에 {missing} 없음 · 시간 상한 {timeout!r} (기대 > {SWEEP_CAP_S + 1:g}초)"
    (d / "empty").mkdir()
    idle = json.dumps({"hook_event_name": "Stop", "cwd": str(d), "session_id": "selftest-reg",
                       "transcript_path": str(d / "none.jsonl")}).encode()
    base = {k: v for k, v in os.environ.items() if k not in ("CLAUDE_PLUGIN_ROOT", "FZ_GATES_OFF", BUDGET_ENV, SWEEP_BUDGET_ENV, SWEEP_OFF_ENV)}
    base.update({"HOME": str(d), RUN_STATE_ENV: str(d / "runs")})
    if "\n" in cmd or re.search(r"(?:^|[;&|]\s*)exec\s", cmd) or not cmd.rstrip().endswith("; exit 0"):
        return f"명령 {cmd!r} 이 한 줄 · exec 없음 · `; exit 0` 끝이 아니다(인터프리터가 무엇을 하든 exit 0 이어야 한다)"
    import shutil
    shells = ["/bin/sh"] + [s for s in (shutil.which("dash"),) if s and os.path.realpath(s) != os.path.realpath("/bin/sh")]
    for sh in shells:                                    # dash 가 있으면 함께 — POSIX sh 밖 문법(bash 전용)을 쓰면 거기서 깨진다
        for label, extra in (("등록", {"CLAUDE_PLUGIN_ROOT": str(ROOT)}), ("python3 없음", {"CLAUDE_PLUGIN_ROOT": str(ROOT), "PATH": str(d / "empty")}),
                             ("플러그인 루트 없음", {})):
            proc = subprocess.run([sh, "-c", cmd], input=idle, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                  env=dict(base, **extra), timeout=60)
            if proc.returncode != 0 or proc.stdout or proc.stderr:
                return f"{sh} {label}: exit {proc.returncode} · stdout {proc.stdout[:80]!r} · stderr {proc.stderr[:80]!r} (기대 exit 0 · 출력 없음)"
    return "" if not (d / "runs").exists() else "실행 기록 없는 세션에서 실행 상태 폴더를 만들었다"


def _registered_cmd() -> str:
    """`hooks/hooks.json` 의 Stop 명령 하나(다시 쓰지 않고 파일에서 읽는다) · 꼴이 다르면 빈 글(모양은 `plugin-hook-registration` 이 본다)."""
    try:
        data = json.loads((ROOT / "hooks" / "hooks.json").read_text(encoding="utf-8"))
        cmds = [h for g in data["hooks"]["Stop"] for h in g.get("hooks") or []]
        return str(cmds[0].get("command") or "") if len(cmds) == 1 else ""
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return ""


def _hook_env(d: Path) -> dict:
    """등록 명령을 돌리는 환경 — 바깥의 플러그인 루트 · 끄기 스위치 · 예산 노브를 넘기지 않는다."""
    env = {k: v for k, v in os.environ.items() if k not in ("CLAUDE_PLUGIN_ROOT", "FZ_GATES_OFF", BUDGET_ENV, SWEEP_BUDGET_ENV, SWEEP_OFF_ENV)}
    env.update({"HOME": str(d), RUN_STATE_ENV: str(d / "runs")})
    return env


def _fake_tool(folder: Path, name: str, body: str) -> None:
    folder.mkdir(exist_ok=True)
    (folder / name).write_text("#!/bin/sh\n" + body + "\n", encoding="utf-8")
    (folder / name).chmod(0o755)


def _python_fails_cell(d: Path) -> str:
    """PATH 맨 앞의 `python3` 가 실패한다(깨진 shim 등) — 등록 명령은 그래도 exit 0 · stderr 0바이트이고 stdout 은 그대로 내보낸다(알림 줄 자리).
    세 꼴: stderr 를 쓰고 exit 1 · 신호로 죽음(셸이 그 사실을 자기 stderr 에 적는다 — 묶음 밖 `2>/dev/null` 로는 남는다) · stdout 에 알림 줄.
    `/bin/sh` 에 더해 bash 로도 돈다(있고 실경로가 `/bin/sh` 와 다를 때) — 신호로 죽은 자식을 stderr 에 알리는 셸은 bash 계열이라, `/bin/sh` 가
    dash 인 머신에서도 묶음 회귀를 잡는다."""
    import shutil
    cmd = _registered_cmd()
    if not cmd:
        return "hooks/hooks.json 의 Stop 명령을 읽지 못했다"
    root = d / "plugin"
    (root / "scripts").mkdir(parents=True)
    (root / "scripts" / "gate_stop_hook.py").write_text("raise SystemExit(0)\n", encoding="utf-8")   # 파일 가드만 지나게 — 실행되지 않는다
    line = '{"systemMessage": "x"}'
    bash = shutil.which("bash")
    with_bash = bool(bash) and os.path.realpath(bash) != os.path.realpath("/bin/sh")
    shells = ["/bin/sh"] + ([bash] if with_bash else [])
    bad, ran = [], set()
    for i, (label, body, want) in enumerate((("exit 1", 'echo "python3: broken interpreter shim" >&2\nexit 1', b""),
                                             ("신호", 'echo "python3: broken" >&2\nkill -TERM $$', b""),
                                             ("stdout 통과", f"echo '{line}'\necho noise >&2\nexit 3", (line + "\n").encode()))):
        _fake_tool(d / f"bin{i}", "python3", body)
        for sh in shells:
            ran.add(sh)
            proc = subprocess.run([sh, "-c", cmd], input=b"{}", stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=60,
                                  env=dict(_hook_env(d), PATH=f"{d / f'bin{i}'}:/usr/bin:/bin", CLAUDE_PLUGIN_ROOT=str(root)))
            if proc.returncode != 0 or proc.stderr or proc.stdout != want:
                bad.append(f"{label} [{sh}]: exit {proc.returncode} · stdout {proc.stdout[:60]!r} · stderr {len(proc.stderr)}바이트 {proc.stderr[:60]!r}")
    if with_bash and bash not in ran:
        bad.append(f"bash({bash}) 로 돌지 않았다 — /bin/sh 가 dash 인 머신에서는 묶음 회귀를 놓친다")
    return " / ".join(bad)


def _macos_guard_cell(d: Path) -> str:
    """개발자 도구 없는 macOS — `uname -s` 가 Darwin · `command -v python3` 가 `/usr/bin/python3` · `xcode-select -p` 가 실패하거나 가리키는 폴더가
    없으면 그 python3 는 도구 설치 대화상자를 여는 껍데기라 등록 명령이 띄우지 않는다(exit 0 · 출력 없음 — 실패 · 지워진 선택 폴더 · 빈 출력).
    조건 하나만 빠져도 띄운다 — 대조 셋(있는 폴더를 가리키는 도구 · Linux · 다른 python3). 가짜 `xcode-select`(와 이 머신이 아닌 체계의 가짜
    `uname`)를 PATH 맨 앞에 둔다. `/usr/bin/python3` 가 없거나 이 머신이 바로 그 macOS 면 미실행이다."""
    import platform
    here = platform.system()
    if not os.access("/usr/bin/python3", os.X_OK):
        return CELL_NOT_RUN + "/usr/bin/python3 가 없다 — 이 머신에서는 그 경로의 가드를 돌려 볼 수 없다"
    if here == "Darwin":
        try:
            sel = subprocess.run(["xcode-select", "-p"], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=30)
            tools = sel.returncode == 0 and os.path.isdir(sel.stdout.decode("utf-8", "replace").rstrip("\n"))
        except (OSError, subprocess.TimeoutExpired):
            tools = False
        if not tools:
            return CELL_NOT_RUN + "이 머신의 /usr/bin/python3 가 도구 설치를 여는 껍데기다(xcode-select -p 실패 · 가리키는 폴더 없음) — 대조가 대화상자를 연다"
    cmd = _registered_cmd()
    if not cmd:
        return "hooks/hooks.json 의 Stop 명령을 읽지 못했다"
    scripts = d / "plugin" / "scripts"
    scripts.mkdir(parents=True)
    marker = scripts / "ran"
    (scripts / "gate_stop_hook.py").write_text("import pathlib\npathlib.Path(__file__).with_name('ran').write_text('x')\n", encoding="utf-8")
    bad = []
    for i, (label, system, select, own_python, want) in enumerate((("도구 없는 macOS", "Darwin", "exit 2", False, False),
                                                                   ("도구 있는 macOS", "Darwin", f'echo "{d}"; exit 0', False, True),
                                                                   ("선택 폴더가 지워진 macOS", "Darwin", f'echo "{d / "gone"}"; exit 0', False, False),
                                                                   ("빈 출력 macOS", "Darwin", "exit 0", False, False),
                                                                   ("Linux", "Linux", "exit 2", False, True),
                                                                   ("다른 python3", "Darwin", "exit 2", True, True))):
        b = d / f"bin{i}"
        _fake_tool(b, "xcode-select", select)
        if system != here:
            _fake_tool(b, "uname", f"echo {system}")
        if own_python:
            _fake_tool(b, "python3", f'exec "{sys.executable}" "$@"')
        if marker.exists():
            marker.unlink()
        proc = subprocess.run(["/bin/sh", "-c", cmd], input=b"{}", stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=60,
                              env=dict(_hook_env(d), PATH=f"{b}:/usr/bin:/bin", CLAUDE_PLUGIN_ROOT=str(scripts.parent)))
        if proc.returncode != 0 or proc.stdout or proc.stderr or marker.exists() != want:
            bad.append(f"{label}: exit {proc.returncode} · 출력 {proc.stdout[:40]!r}/{proc.stderr[:60]!r} · python3 실행 {marker.exists()} (기대 {want})")
    return " / ".join(bad)


def _audit_cell(name: str, home: Path, ledger_env: str) -> str:
    """감사 전용 · 등록 셀 하나 → 실패 사유(통과면 빈 글)."""
    import shutil
    import tempfile
    d = Path(tempfile.mkdtemp(prefix="fz-hook-audit-"))
    try:
        if name == "plugin-hook-registration":
            return _registration_cell(d)
        if name == "plugin-hook-python-fails":
            return _python_fails_cell(d)
        if name == "plugin-hook-macos-guard":
            return _macos_guard_cell(d)
        runs = d / "runs"
        env = dict(os.environ, HOME=str(home), **{RUN_STATE_ENV: str(runs)})
        for var in (ledger_env, "FZ_GATES_OFF", "FZ_GATES_TRACE", BUDGET_ENV, SWEEP_BUDGET_ENV, SWEEP_OFF_ENV, "CLAUDE_PLUGIN_ROOT"):
            env.pop(var, None)
        me = str(Path(__file__).resolve())

        def start(audit: bool, data, run_env=None, cwd=None, stdin=None):
            src = d / f"stdin-{time.monotonic_ns()}"
            if stdin is None:
                src.write_bytes(data if isinstance(data, bytes) else json.dumps(data).encode())
            fh = open(src, "rb") if stdin is None else None
            try:
                return subprocess.Popen([sys.executable, me] + (["--audit-only"] if audit else []), stdin=stdin if fh is None else fh,
                                        stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=run_env or env, cwd=cwd)
            finally:
                if fh is not None:
                    fh.close()

        def done(proc):
            out, err = proc.communicate(timeout=60)
            out = out.decode("utf-8", "replace").strip()
            try:
                notice = json.loads(out).get("systemMessage", "") if out else ""
            except (ValueError, AttributeError):
                notice = f"(JSON 아님) {out[:80]}"
            return proc.returncode, notice, err.decode("utf-8", "replace")

        def fire(audit: bool, data, run_env=None, cwd=None, stdin=None):
            return done(start(audit, data, run_env, cwd, stdin))

        def recs():
            rec = runs / SWEEP_RECORD
            return [json.loads(x) for x in rec.read_text(encoding="utf-8").splitlines() if x.strip()] if rec.is_file() else []

        if name == "run-gap-notice":                     # F-510 — 부른 기록 대상 스킬 중 start 없는 것만 한 번 알린다
            def session(sid, skills, cmd=None):
                tp = d / "projects" / f"{sid}.jsonl"
                tp.parent.mkdir(parents=True, exist_ok=True)
                evs = ([{"type": "user", "message": {"content": f"<command-name>/fz:{cmd}</command-name>"}}] if cmd else []) + [
                    {"type": "assistant", "message": {"content": [{"type": "tool_use", "name": "Skill", "input": {"skill": f"fz:{x}"}}]}}
                    for x in skills]
                tp.write_text("".join(json.dumps(e) + "\n" for e in evs), encoding="utf-8")
                return {"hook_event_name": "Stop", "cwd": str(d), "session_id": sid, "transcript_path": str(tp)}
            (runs / "p1" / "open").mkdir(parents=True)
            (runs / "p1" / "open" / "aaaaaaaaaaaa.1.json").write_text(json.dumps({"skill": "fz-plan", "session_id": "sess-gap"}))
            (runs / "p2").mkdir()
            (runs / "p2" / "runs.jsonl").write_text(json.dumps({"skill": "fz-fix", "session_id": "sess-done"}) + "\n")
            gap = session("sess-gap", ["fz-fix", "fz-search"], cmd="fz-plan")   # plan 은 start 함 · fix 는 빠짐 · search 는 기록 대상 아님
            first, again = fire(True, gap), fire(True, gap)
            done_ = fire(True, session("sess-done", ["fz-fix"]))
            seen = json.loads((runs / RUN_GAP_SEEN).read_text(encoding="utf-8"))
            ok = (first[0] == again[0] == done_[0] == 0 and "실행 기록 빠짐" in first[1] and "fz-fix" in first[1]
                  and "fz-plan" not in first[1] and "fz-search" not in first[1] and again[1] == "" and done_[1] == ""
                  and not (first[2] + again[2] + done_[2]) and seen == {"sess-gap": ["fz-fix"]})
            return "" if ok else f"first={first[1][:120]!r} again={again[1][:60]!r} done={done_[1][:60]!r} seen={seen} err={first[2][:80]!r}"
        if name == "audit-only-idle":                    # 실행 기록이 없는 세션 — 잠금 · 기록 · 실행 상태 폴더 셋 다 만들지 않는다
            tp = d / "projects" / "sess-idle.jsonl"
            tp.parent.mkdir(parents=True)
            tp.write_text('{"type": "user", "message": {"content": "x"}}\n', encoding="utf-8")
            code, notice, err = fire(True, {"hook_event_name": "Stop", "cwd": str(d), "session_id": "selftest-idle", "transcript_path": str(tp)})
            made = [p.name for p in (runs / SWEEP_LOCK, runs / SWEEP_RECORD, runs) if p.exists()]
            return "" if code == 0 and not notice and not err and not made else f"exit {code} · 알림 {notice!r} · stderr {err[:80]!r} · 만든 것 {made}"
        if name == "audit-only-quiet-errors":            # 읽을 수 없는 입력 · JSON 아닌 입력 · 없는 transcript · 훑기 안 예외 — 모두 exit 0 · 출력 0바이트
            payload = _audit_session(d, ledger=True)
            os.remove(payload["transcript_path"])        # 설정의 전체 항목이면 '전 원장 판정' 진단을 내고 막는 입력
            r_fd, w_fd = os.pipe()
            try:
                shots = [("읽을 수 없는 입력", fire(True, None, stdin=w_fd))]
            finally:
                os.close(r_fd)
                os.close(w_fd)
            shots.append(("JSON 아닌 입력", fire(True, b"\xff{not json")))
            shots.append(("없는 transcript", fire(True, payload)))
            (d / "blocker").write_text("x", encoding="utf-8")
            shots.append(("훑기 안 예외", fire(True, payload, dict(env, **{RUN_STATE_ENV: str(d / "blocker" / "runs")}))))
            bad = [f"{label}: exit {c} · 알림 {n!r} · stderr {e[:80]!r}" for label, (c, n, e) in shots if c != 0 or n or e]
            return " / ".join(bad)
        payload = _audit_session(d, ledger=name in ("audit-only-no-block", "held-notice"))
        if name == "audit-only-notice":                  # `sweep-notice` 의 입력 — 설정 항목(게이트 판정 뒤 훑기)과 같은 알림 줄 · exit 0
            code1, notice1, _e = fire(False, payload)
            shutil.rmtree(runs)                          # 같은 입력을 처음부터 다시 — 이번에는 감사 전용으로
            code2, notice2, err2 = fire(True, payload)
            sums = [r.get("summary", {}).get("suspect") for r in recs()]
            ok = code1 == 0 and code2 == 0 and "의심 2" in notice1 and notice2 == notice1 and not err2 and sums == [2]
            return "" if ok else f"exit {code1}/{code2} · 알림 {notice1!r} → {notice2!r} · stderr {err2[:80]!r} · 의심 {sums}"
        if name == "audit-only-no-block":                # 설정 항목이 막는 입력 — 감사 전용은 판정하지 않는다: exit 0 · 막는 결정 없음 · STATE_FILE 그대로
            h = d / "home"
            h.mkdir()
            state_file = h / ".fz" / "stop-hook-state.json"
            code, _n, err = fire(True, payload, dict(env, HOME=str(h)))
            untouched = not state_file.exists()
            code2, _n2, err2 = fire(False, payload, dict(env, HOME=str(h)))   # 대조: 같은 입력 · 같은 HOME 에서 설정 항목은 막고 그 상태 파일을 쓴다
            ok = code == 0 and '"decision"' not in err and not err and untouched and code2 == EXIT_BLOCK and state_file.exists()
            return "" if ok else (f"감사 전용 exit {code} · stderr {err[:120]!r} · 상태 파일 그대로 {untouched} / 대조 exit {code2} "
                                  f"(기대 {EXIT_BLOCK}) · 상태 파일 {state_file.exists()}")
        if name == "audit-only-off":                     # `FZ_GATES_OFF=1` — 감사도 끈다(기록 · 실행 상태 폴더 없음)
            code, notice, err = fire(True, payload, dict(env, FZ_GATES_OFF="1"))
            return "" if code == 0 and not notice and not err and not runs.exists() else f"exit {code} · 알림 {notice!r} · 기록 폴더 {runs.exists()}"
        if name == "held-notice":                        # 막는 종료 → 알림 없음 · 다음 막지 않는 종료 → 한 번 · 그다음 → 없음 · 기록 줄 하나
            code1, notice1, _e = fire(False, payload)
            shutil.rmtree(d / "TICKET-0000" / "gates")  # 원장을 거둔다 — 다음 종료는 막지 않는다
            code2, notice2, _e = fire(False, payload)
            code3, notice3, _e = fire(True, payload)     # 그다음 종료(어느 항목이든) — 이미 알린 의심을 다시 알리지 않는다
            lines = recs()
            ok = (code1 == EXIT_BLOCK and not notice1 and code2 == 0 and "미룬 의심 2" in notice2 and code3 == 0 and not notice3
                  and len(lines) == 1 and lines[0].get("summary", {}).get("suspect") == 2)
            return "" if ok else (f"exit {code1}/{code2}/{code3} · 알림 {notice1!r} / {notice2!r} / {notice3!r} · 기록 줄 {len(lines)} "
                                  "(기대 막음 · 알림 없음 / 미룬 의심 2 / 없음 · 줄 1)")
        if name == "restored-notice":                    # 기록 줄은 썼는데 열쇠를 잃은 종료 뒤 — 되살린 훑기의 의심은 이번 판정과 따로 센다 · 한 번뿐
            code1, notice1, _e = fire(True, payload)
            os.remove((runs / SWEEP_RECORD).with_suffix(".keys.json"))   # 열쇠만 잃는다 — 다음 훑기가 기록 줄에서 열쇠를 되살린다
            code2, notice2, _e = fire(True, payload)
            code3, notice3, _e = fire(True, payload)     # 그다음 종료 — 되살린 판정을 다시 알리지 않는다
            lines = recs()
            ok = (code1 == 0 and code2 == 0 and code3 == 0 and "의심 2 (" in notice1 and "앞선 훑기" not in notice1
                  and "이번에 끝난 실행 0개 중 의심 0 · 앞선 훑기가 판정한 의심 2 (" in notice2 and not notice3 and len(lines) == 1)
            return "" if ok else (f"exit {code1}/{code2}/{code3} · 알림 {notice1!r} / {notice2!r} / {notice3!r} · 기록 줄 {len(lines)} "
                                  "(기대 의심 2 / 이번 0 · 앞선 훑기가 판정한 의심 2 / 없음 · 줄 1)")
        # audit-only-one-record — 두 항목이 한 세션의 같은 종료에 돈다: 플러그인 항목(감사 전용 · CLAUDE_PLUGIN_ROOT 있음)과 설정 항목(없음).
        # 시험이 잠금을 쥔 동안에는 둘 다 기다리다 조용히 끝나고(아무것도 쓰지 않는다), 놓은 뒤 함께 띄우면 실행마다 기록 한 번 · 알림 한 번이다
        import fcntl
        runs.mkdir()
        (d / "plugin").mkdir()
        (d / "a").mkdir()
        (d / "b").mkdir()
        env_a = dict(env, CLAUDE_PLUGIN_ROOT=str(d / "plugin"))    # 잠금 자리는 기록 자리에서 온다 — 플러그인 루트 · 작업 폴더와 무관해야 한다
        env_b = dict(env)
        with open(runs / SWEEP_LOCK, "a", encoding="utf-8") as held:
            fcntl.flock(held.fileno(), fcntl.LOCK_EX)
            waited = [fire(True, payload, dict(env_a, **{BUDGET_ENV: "1.5"}), cwd=d / "a"),
                      fire(False, payload, dict(env_b, **{BUDGET_ENV: "1.5"}), cwd=d / "b")]
            wrote = (runs / SWEEP_RECORD).exists()
        both = [start(True, payload, env_a, cwd=d / "a"), start(False, payload, env_b, cwd=d / "b")]
        shots = [done(p) for p in both]
        lines = recs()
        n_runs = sorted(r["run"] for ln in lines for r in ln.get("runs", []))
        notices = [n for _c, n, _e in shots if n]
        ok = (all(c == 0 and not n for c, n, _e in waited) and not wrote and all(c == 0 for c, _n, _e in shots)
              and len(lines) == 1 and n_runs == ["agent-d1", "agent-d2", "wf_sw1", "wf_sw2"] and len(notices) == 1)
        return "" if ok else (f"잠금을 쥔 동안 {[(c, n[:40]) for c, n, _e in waited]} · 기록 생김 {wrote} / 놓은 뒤 exit {[c for c, _n, _e in shots]} · "
                              f"기록 줄 {len(lines)} · 실행 {n_runs} · 알림 {len(notices)} (기대 조용 · 없음 / 줄 1 · 실행 넷 한 번씩 · 알림 1)")
    except Exception as exc:                             # noqa: BLE001 — 셀 준비 실패도 실패로 센다
        return f"셀 실행 실패 {type(exc).__name__}: {exc}"
    finally:
        shutil.rmtree(d, ignore_errors=True)


# 훑기의 시간 경계 · 상태 기록 찾기 · 훑기만 끄는 스위치 셀 — 상태 기록 찾기가 마감 안에 끝나지 않거나 잠금 뒤 남은 몫이 `SWEEP_MIN_S` 보다
# 작으면 감사 프로세스를 띄우지 않는다 · 찾기는 같은 명령의 cd 를 따르고 판정기의 가지치기 걷기를 쓴다 · `SWEEP_OFF_ENV` 는 훑기만 끈다.
# 이름에 `sweep-` 접두를 쓰지 않는다(위 여섯만 센다)
BOUND_CELLS = ("state-search-deadline", "state-search-unfinished", "state-search-late", "mcp-off-audit-only", "mcp-off-gate-kept",
               "state-search-cd", "state-search-pruned-walk")
# 시계 이음매 — 훅을 모듈로 불러 감사 프로세스 띄우기(`--mcp-audit` 를 실은 `subprocess.run`)를 표지 파일에 남기고, 훑기 안의 한 자리 뒤에서
# 시계를 60초 당긴다(`load_checker_module` 뒤 = 찾기 전 · `find_state_records` 뒤 = 찾은 뒤 · `none` = 당기지 않는다). 진입은 `__main__` 블록과 같다
_SEAM_DRIVER = r'''
import subprocess, sys, time
sys.path.insert(0, sys.argv[1])
import gate_stop_hook as g
at, mark, audit = sys.argv[2], sys.argv[3], sys.argv[4] == "audit"
real_run, real_clock, shift, armed = subprocess.run, time.monotonic, [0.0], [False]
def spy(argv, *a, **k):
    if "--mcp-audit" in argv:
        with open(mark, "a", encoding="utf-8") as fh:
            fh.write("started\n")
    return real_run(argv, *a, **k)
def after(fn):
    def wrapped(*a, **k):
        out = fn(*a, **k)
        if armed[0]:
            shift[0] += 60.0
        return out
    return wrapped
def arm(fn):
    def wrapped(*a, **k):
        armed[0] = True
        return fn(*a, **k)
    return wrapped
subprocess.run = spy
time.monotonic = lambda: real_clock() + shift[0]
g.sweep_session = arm(g.sweep_session)
if at != "none":
    setattr(g, at, after(getattr(g, at)))
if audit:
    try:
        g.audit_main()
    except Exception:
        pass
    sys.exit(0)
sys.exit(g.main())
'''


def _deadline_cell(d: Path) -> str:
    """`find_state_records` 의 마감 — 이미 지난 마감 → None(끝나지 않음) · 넉넉한 마감 → 지금과 같은 답(이 세션이 쓴 것 · 아무도 안 씀 · 없음
    → 빈 목록). 시계를 바꿔 끼워 걷는 폴더마다 · transcript `STATE_SCAN_CHECK_LINES` 줄마다 마감을 보는지 센다."""
    gcmod = load_checker_module()
    if gcmod is None:
        return "판정기를 불러오지 못했다"
    states = [d / f"TICKET-000{i}" / "evidence" / "tools.md" for i in range(4)]
    for p in states[:2]:
        p.parent.mkdir(parents=True)
        p.write_text("Serena: active\n", encoding="utf-8")
    write = json.dumps({"type": "assistant", "cwd": str(d), "message": {"content": [
        {"type": "tool_use", "name": "Write", "input": {"file_path": str(states[0]), "content": "x"}}]}})
    filler = json.dumps({"type": "user", "message": {"content": "x"}})
    short, long_ = d / "short.jsonl", d / "long.jsonl"
    short.write_text("\n".join([filler] * (STATE_SCAN_CHECK_LINES - 2) + [write]) + "\n", encoding="utf-8")
    long_.write_text("\n".join([filler] * (2 * STATE_SCAN_CHECK_LINES) + [write]) + "\n", encoding="utf-8")
    (d / "empty").mkdir()
    far, owned = time.monotonic() + 3600, [states[0].resolve()]
    got = {"owned": find_state_records(d, short, gcmod, far), "none-owned": find_state_records(d, d / "none.jsonl", gcmod, far),
           "no-state": find_state_records(d / "empty", short, gcmod, far), "past": find_state_records(d, short, gcmod, time.monotonic() - 1),
           "past-no-state": find_state_records(d / "empty", short, gcmod, time.monotonic() - 1)}   # 걷기가 아무것도 내지 않아도 폴더마다 본다
    real, calls = time.monotonic, [0]

    def clock(limit):                                    # limit 번째 읽기까지는 마감(1.0) 전 · 그 뒤는 마감 뒤
        def tick():
            calls[0] += 1
            return 0.0 if calls[0] <= limit else 2.0
        return tick
    try:
        time.monotonic = clock(10 ** 9)
        got["walk-reads"] = (find_state_records(d, short, gcmod, 1.0), calls[0])      # 짧은 transcript — 걷기 쪽 읽기만
        k = calls[0]
        calls[0] = 0
        time.monotonic = clock(k)
        got["cut-long"] = find_state_records(d, long_, gcmod, 1.0)                        # 걷기는 마감 전 · transcript 를 읽는 중에 넘는다
        calls[0] = 0
        got["cut-short"] = find_state_records(d, short, gcmod, 1.0)
        for p in states[2:]:                                                             # 걷는 폴더 넷(티켓 둘 · 그 evidence 둘)을 더한다 — 시계 읽기도 넷 늘어야 한다
            p.parent.mkdir(parents=True)
            p.write_text("Serena: active\n", encoding="utf-8")
        calls[0] = 0
        time.monotonic = clock(10 ** 9)
        find_state_records(d, short, gcmod, 1.0)
        got["per-dir"] = calls[0] - k
    finally:
        time.monotonic = real
    want = {"owned": owned, "none-owned": [], "no-state": [], "past": None, "past-no-state": None, "walk-reads": (owned, k), "cut-long": None,
            "cut-short": owned, "per-dir": 4}
    return "" if got == want else f"얻음 {got} · 기대 {want}"


def _state_cd_cell(d: Path) -> str:
    """상태 기록 찾기의 Bash 갈래가 같은 명령의 `cd` · `pushd` 를 따른다. 상태 기록은 둘 — 옮겨 갈 폴더(`T-1`)와 그 줄의 cwd(`x`).
    격자: 이동(없음 · cd 절대 · cd 상대 · pushd 절대 · cd "$미상" · cd 글롭 · 서브셸 `(cd T-1 && true)` 뒤) × 대상(상대 · 절대 · 훅 환경
    `$W/…` 펼침 — 절대 둘은 `T-1` 의 것) × 순서(이동 전 쓰기 · 이동 뒤 쓰기). 상대 대상은 쓰는 때의 폴더로 푼다 — 이동 뒤면 옮겨 간 폴더
    (cd 절대 · cd 상대 · pushd 절대 → `T-1`) · 못 푼 cd 뒤면 버린다(아무것도 고르지 않는다) · 이동 전과 서브셸을 나온 뒤는 줄의 cwd(`x`)다.
    절대 · 펼친 대상은 이동과 무관하게 `T-1` 이다."""
    gcmod = load_checker_module()
    if gcmod is None:
        return "판정기를 불러오지 못했다"
    root = d.resolve()
    target_dir, line_cwd = root / "T-1", root / "x"
    names = {}
    for name, folder in (("T-1", target_dir), ("x", line_cwd)):
        p = folder / "evidence" / "tools.md"
        p.parent.mkdir(parents=True)
        p.write_text("Serena: active\n", encoding="utf-8")
        names[p.resolve()] = name
    moves = {"없음": "", "cd 절대": f"cd {target_dir}", "cd 상대": "cd ../T-1", "pushd 절대": f"pushd {target_dir} >/dev/null",
             "cd 미상": 'cd "$FZ_STATE_CD_UNSET"', "cd 글롭": f"cd {root}/T-*", "서브셸 뒤": f"(cd {target_dir} && true)"}
    targets = {"상대": "evidence/tools.md", "절대": f"{target_dir}/evidence/tools.md", "펼침": "$FZ_STATE_CD_W/evidence/tools.md"}
    saved = {k: os.environ.get(k) for k in ("FZ_STATE_CD_W", "FZ_STATE_CD_UNSET")}
    os.environ["FZ_STATE_CD_W"] = str(target_dir)                # 훅 환경의 변수 — 대상 글자는 이것으로만 편다
    os.environ.pop("FZ_STATE_CD_UNSET", None)
    bad = []
    try:
        for mv, move in moves.items():
            for tg, target in targets.items():
                for order in ("이동 전", "이동 뒤"):
                    write = f"printf x > {target}"
                    cmd = write if not move else f"{write} && {move}" if order == "이동 전" else f"{move} && {write}"
                    after = order == "이동 뒤"
                    want = (["T-1"] if tg != "상대" or after and mv in ("cd 절대", "cd 상대", "pushd 절대")
                            else [] if after and mv in ("cd 미상", "cd 글롭") else ["x"])
                    tp = root / "t.jsonl"
                    tp.write_text(json.dumps({"type": "assistant", "cwd": str(line_cwd), "message": {"content": [
                        {"type": "tool_use", "name": "Bash", "input": {"command": cmd}}]}}) + "\n", encoding="utf-8")
                    got = find_state_records(root, tp, gcmod, time.monotonic() + 3600)
                    picked = sorted(names.get(p, str(p)) for p in got) if got is not None else None
                    if picked != want:
                        bad.append(f"{mv} × {tg} × {order}: {picked} (기대 {want}) — {cmd!r}")
    finally:
        for k, v in saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
    return " / ".join(bad)


def _pruned_walk_cell(d: Path) -> str:
    """판정기의 가지치기 걷기(`walk_named`) — 원장 찾기와 상태 기록 찾기가 함께 쓴다. 고정 트리: 깊이 0~4 · 건너뛸 이름마다 그 바로 아래와
    한 단계 더 깊은 자리 · 숨김 폴더(`.claude` · 깊이 2 의 `.hid`) · 건너뛸 이름 · `gates` 와 같은 이름의 파일 · 폴더 링크 · 순환 링크 · 끊긴 링크.
    (1) 세 꼬리(`gates/plan.md` · `evidence/tools.md` · 폴더 `gates`)마다 옛 글롭(깊이 0~3 패턴 + 건너뛸 폴더 거르기)과 같은 경로를 낸다 — 그
    경로는 깊이 0~3 과 숨김 폴더 여섯 자리다. (2) 건너뛸 이름의 폴더 안을 열거하지 않는다(`os.scandir` 기록). (3) `find_ledgers`(원장 ·
    `gates/` 진단) · `find_state_records` 가 그 걷기를 부른다(대체 기록기). (4) 마감 — 넉넉하면 같은 답 · 지났으면 None · 걷는 중에 지나면
    그 폴더에서 끝난다(시계 읽기 셋째에 None)."""
    gcmod = load_checker_module()
    walk = getattr(gcmod, "walk_named", None) if gcmod is not None else None
    if not callable(walk):
        return "판정기에 walk_named 가 없다"
    tree, diag = d.resolve() / "tree", d.resolve() / "diag"
    kept = ("", "a", "a/b", "a/b/c", ".claude", "x/.hid")                                    # 찾아야 하는 자리 — 깊이 0~3 · 숨김 폴더
    dropped = ("a/b/c/e",) + tuple(s for n in sorted(gcmod.SKIP_DIRS) for s in (n, f"p/{n}/q"))   # 깊이 4 · 건너뛸 폴더 아래
    tails = (("gates/plan.md", False), ("evidence/tools.md", False), ("gates", True))
    for rel in kept + dropped:
        for tail in ("gates/plan.md", "evidence/tools.md"):
            p = tree / rel / tail
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text("x\n", encoding="utf-8")
    (tree / "f").mkdir()
    for n in ("node_modules", "gates"):                                                    # 같은 이름의 파일
        (tree / "f" / n).write_text("x\n", encoding="utf-8")
    (tree / "lnk").symlink_to(tree / "a")                                                  # 폴더 링크 — 같은 자리를 다시 낸다(resolve 뒤 같다)
    (tree / "a" / "loop").symlink_to(tree)                                                 # 순환 — 깊이로 끝난다
    (tree / "dead").symlink_to(tree / "nowhere")                                           # 끊긴 링크
    rel_of = lambda paths: sorted(str(p.relative_to(tree)) for p in paths)
    bad = []
    for tail, dirs in tails:
        old = {q.resolve() for k in range(4) for q in tree.glob("/".join(["*"] * k + [tail]))
               if (q.is_dir() if dirs else q.is_file()) and not any(s in gcmod.SKIP_DIRS for s in q.relative_to(tree).parts)}
        new = {q.resolve() for q in walk(tree, tail, dirs=dirs)}
        want = {(tree / rel / tail).resolve() for rel in kept}
        if not old == new == want:
            bad.append(f"{tail}: 걷기만 {rel_of(new - old)} · 옛 글롭만 {rel_of(old - new)} · 기대 밖 {rel_of(new ^ want)}")
    real_scandir, seen = gcmod.os.scandir, []

    def spy(path=".", *a, **k):
        seen.append(Path(path))
        return real_scandir(path, *a, **k)
    gcmod.os.scandir = spy
    try:
        for tail, dirs in tails:
            walk(tree, tail, dirs=dirs)
    finally:
        gcmod.os.scandir = real_scandir
    into = sorted({str(p) for p in seen if any(s in gcmod.SKIP_DIRS for s in p.parts[len(tree.parts):])})
    if not seen or into:
        bad.append(f"건너뛸 폴더 안 열거 {into} · 열거 {len(seen)}회 (기대 없음 · 1회 이상)")
    state = tree / "a" / "evidence" / "tools.md"
    transcript = d / "t.jsonl"
    transcript.write_text(json.dumps({"type": "assistant", "cwd": str(tree), "message": {"content": [
        {"type": "tool_use", "name": "Write", "input": {"file_path": str(state), "content": "x"}}]}}) + "\n", encoding="utf-8")
    (diag / "w" / "gates").mkdir(parents=True)
    (diag / "w" / "gates" / "plan.draft.md").write_text("x\n", encoding="utf-8")
    calls, real_walk = [], gcmod.walk_named

    def recorder(root, tail, *a, **k):
        calls.append(tail)
        return real_walk(root, tail, *a, **k)
    gcmod.walk_named = recorder
    try:
        leds, _note = gcmod.find_ledgers(tree)
        states = find_state_records(tree, transcript, gcmod, time.monotonic() + 3600)
        none, note = gcmod.find_ledgers(diag)
    finally:
        gcmod.walk_named = real_walk
    want_leds = sorted((tree / rel / "gates" / "plan.md").resolve() for rel in kept)
    if (calls != ["gates/plan.md", "evidence/tools.md", "gates/plan.md", "gates"] or leds != want_leds or states != [state.resolve()]
            or none or str(diag / "w" / "gates") not in note):
        bad.append(f"부른 꼬리 {calls} · 원장 {rel_of(leds)} · 상태 기록 {states} · 진단 {none} {note!r} "
                   f"(기대 원장 · 상태 기록 · 원장 · gates 넷을 걷기로 · 원장 여섯 · 상태 기록 하나 · gates 진단)")
    same = walk(tree, "gates/plan.md", deadline=time.monotonic() + 3600) == walk(tree, "gates/plan.md")
    past = walk(tree, "gates/plan.md", deadline=time.monotonic() - 1)
    real_clock, reads = time.monotonic, [0]

    def tick():                                          # 둘째 읽기까지 마감(1.0) 전 · 그 뒤는 마감 뒤
        reads[0] += 1
        return 0.0 if reads[0] <= 2 else 2.0
    time.monotonic = tick
    try:
        mid = walk(tree, "gates/plan.md", deadline=1.0)
    finally:
        time.monotonic = real_clock
    if not same or past is not None or mid is not None or reads[0] != 3:
        bad.append(f"마감: 넉넉 같음 {same} · 지남 {past is None} · 걷는 중 {mid is None} · 시계 읽기 {reads[0]} (기대 True · True · True · 3)")
    return " / ".join(bad)


def _bound_cell(name: str, home: Path, ledger_env: str) -> str:
    """시간 경계 · 스위치 셀 하나 → 실패 사유(통과면 빈 글)."""
    import shutil
    import tempfile
    d = Path(tempfile.mkdtemp(prefix="fz-hook-bound-"))
    try:
        if name == "state-search-deadline":
            return _deadline_cell(d)
        if name == "state-search-cd":
            return _state_cd_cell(d)
        if name == "state-search-pruned-walk":
            return _pruned_walk_cell(d)
        runs = d / "runs"
        env = dict(os.environ, HOME=str(home), **{RUN_STATE_ENV: str(runs)})
        for var in (ledger_env, "FZ_GATES_OFF", "FZ_GATES_TRACE", BUDGET_ENV, SWEEP_BUDGET_ENV, SWEEP_OFF_ENV, "CLAUDE_PLUGIN_ROOT"):
            env.pop(var, None)
        payload = _audit_session(d, ledger=name in ("state-search-unfinished", "mcp-off-gate-kept"))
        homes = iter(range(100))

        def fire(audit: bool, at=None, **extra):
            """훅 한 번 → (exit, stdout, stderr, 감사 프로세스를 띄웠나). 차단 항목(audit=False)은 새 HOME 에서 돈다(루프 방어 상태를 나누지 않는다).
            `at` 이 있으면 시계 이음매(`_SEAM_DRIVER`)로 돌린다 — 그때만 감사 프로세스 띄우기를 센다."""
            run_env = dict(env, **extra)
            if not audit:
                run_env["HOME"] = str(d / f"home{next(homes)}")
            mark = d / f"started-{time.monotonic_ns()}"
            if at is None:
                argv = [sys.executable, str(Path(__file__).resolve())] + (["--audit-only"] if audit else [])
            else:
                driver = d / "seam.py"
                driver.write_text(_SEAM_DRIVER, encoding="utf-8")
                argv = [sys.executable, "-B", str(driver), str(ROOT / "scripts"), at, str(mark), "audit" if audit else "full"]
            proc = subprocess.run(argv, input=json.dumps(payload).encode(), stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=run_env, timeout=60)
            return proc.returncode, proc.stdout.decode("utf-8", "replace").strip(), proc.stderr.decode("utf-8", "replace"), mark.exists()

        def notice(out: str) -> str:
            try:
                return json.loads(out).get("systemMessage", "") if out else ""
            except (ValueError, AttributeError):
                return f"(JSON 아님) {out[:80]}"

        def suspects() -> list:
            rec = runs / SWEEP_RECORD
            lines = rec.read_text(encoding="utf-8").splitlines() if rec.is_file() else []
            return [json.loads(x).get("summary", {}).get("suspect") for x in lines if x.strip()]

        def blocked(code: int, err: str) -> bool:
            return code == EXIT_BLOCK and '"decision": "block"' in err and "예상 외 오류" not in err

        if name == "state-search-unfinished":            # 찾기 전에 시계가 마감을 넘는다 — 감사 프로세스 · 기록 · 열쇠 · 알림 · 실행 상태 폴더 · 잠금 없음
            c0, o0, e0, s0 = fire(True, "none")          # 대조: 이음매를 통해도 당기지 않으면 지금처럼 띄우고 알린다
            sus0 = suspects()
            shutil.rmtree(runs, ignore_errors=True)
            c1, o1, e1, s1 = fire(False, "none")         # 대조: 차단 항목 — 막는 판정 · 사유(아래와 같아야 한다)
            shutil.rmtree(runs, ignore_errors=True)
            c2, o2, e2, s2 = fire(True, "load_checker_module")
            made2 = runs.exists()
            c3, o3, e3, s3 = fire(False, "load_checker_module")
            made3 = runs.exists()
            ok = (c0 == 0 and s0 and "의심 2" in notice(o0) and sus0 == [2] and blocked(c1, e1) and s1
                  and c2 == 0 and not o2 and not e2 and not s2 and not made2
                  and blocked(c3, e3) and e3 == e1 and not o3 and not s3 and not made3)
            return "" if ok else (f"대조 exit {c0}/{c1} · 띄움 {s0}/{s1} · 알림 {notice(o0)[:40]!r} · 의심 {sus0} / 감사 전용 exit {c2} · 출력 {o2[:40]!r}/{e2[:60]!r} · "
                                  f"띄움 {s2} · 폴더 {made2} / 차단 항목 exit {c3} · 사유 같음 {e3 == e1} · 띄움 {s3} · 폴더 {made3}")
        if name == "state-search-late":                  # 찾기는 끝났는데 잠금 뒤 남은 몫이 `SWEEP_MIN_S` 보다 작다 — 감사 프로세스 · 기록 없음
            code, out, err, started = fire(True, "find_state_records")
            lock, rec = (runs / SWEEP_LOCK).exists(), (runs / SWEEP_RECORD).exists()
            ok = code == 0 and not out and not err and not started and lock and not rec
            return "" if ok else f"exit {code} · 출력 {out[:40]!r}/{err[:60]!r} · 띄움 {started} · 잠금 파일 {lock} (기대 있음 — 찾기가 끝났다) · 기록 {rec}"
        if name == "mcp-off-audit-only":                 # 스위치 `1` → 감사 전용은 아무것도 하지 않는다 · 다른 값 · 없음 → 지금처럼 알린다
            c1, o1, e1, _s = fire(True, **{SWEEP_OFF_ENV: "1"})
            made = runs.exists()
            c2, o2, _e, _s = fire(True, **{SWEEP_OFF_ENV: "true"})
            shutil.rmtree(runs, ignore_errors=True)
            c3, o3, _e, _s = fire(True)
            named = f"{SWEEP_OFF_ENV}=1" in notice(o3)        # 알림 줄이 이 스위치를 이름으로 알린다
            ok = c1 == 0 and not o1 and not e1 and not made and "의심 2" in notice(o2) and "의심 2" in notice(o3) and named and c2 == c3 == 0
            return "" if ok else (f"스위치 1: exit {c1} · 출력 {o1[:60]!r}/{e1[:60]!r} · 실행 상태 폴더 {made} / true: {notice(o2)[:40]!r} / "
                                  f"없음: {notice(o3)[:40]!r} · 알림에 스위치 이름 {named} (기대 조용 · 폴더 없음 / 알림 / 알림 · 이름 있음)")
        # mcp-off-gate-kept — 차단 항목은 스위치가 있어도 같은 원장을 같은 사유로 막는다(exit 2) · 훑기 기록만 없다
        c1, o1, e1, _s = fire(False, **{SWEEP_OFF_ENV: "1"})
        made = runs.exists()
        c2, _o, e2, _s = fire(False)
        ok = blocked(c1, e1) and e1 == e2 and not o1 and not made and blocked(c2, e2) and suspects() == [2]
        return "" if ok else (f"스위치 1: exit {c1} · 출력 {o1[:40]!r} · 실행 상태 폴더 {made} / 없음: exit {c2} · 사유 같음 {e1 == e2} · 의심 {suspects()} "
                              f"(기대 막음 · 폴더 없음 / 막음 · 같은 사유 · 기록 [2])")
    except Exception as exc:                             # noqa: BLE001 — 셀 준비 실패도 실패로 센다
        return f"셀 실행 실패 {type(exc).__name__}: {exc}"
    finally:
        shutil.rmtree(d, ignore_errors=True)


RUN_CELLS = ("f1421-running-passes", "f1421-two-runs-first-ends", "f1421-finished-blocks", "f1421-killed-blocks",
             "f1421-other-session-blocks", "f1421-other-ledger-blocks", "f1421-invalid-still-blocks")


def _running_cell(name: str, home: Path, ledger_env: str) -> str:
    """진짜 판정기가 원장을 재는 동안 · 끝난 뒤 · 죽은 뒤에 종료 훅을 부른다 → 실패 사유(통과면 빈 글). CHECK 는 `go` 가 생길 때까지 기다리고 그 글을 찍는다."""
    import shutil
    d, procs = Path(tempfile.mkdtemp(prefix="fz-hook-run-")), []
    gate = ("- [ ] {0}: 판정 대상\n  CRITERION: go 의 글이 ok 다\n  CHECK: n=0; while [ ! -s go.{0} ] && [ $n -lt 300 ]; do sleep 0.1; n=$((n+1)); done; cat go.{0}\n"
            "  EXPECT: ok\n  TIMEOUT: 60\n  CWD: {1}\n  EVIDENCE: pending\n\n")
    env = dict(os.environ, HOME=str(home))
    for var in (ledger_env, "FZ_GATES_OFF", "FZ_GATES_TRACE", BUDGET_ENV, RUN_STATE_ENV, SWEEP_BUDGET_ENV, SWEEP_OFF_ENV):
        env.pop(var, None)

    def ledger(ticket):
        p = d / ticket / "gates" / "plan.md"
        p.parent.mkdir(parents=True)
        p.write_text(f"# Gates: 재는 중\nROOT: {p.parent.parent}\nSTATE: active\n\n" + "".join(gate.format(g, p.parent) for g in ("G1", "G2")), encoding="utf-8")
        return p

    def measure(led, gid, session="here"):
        """배경에서 재기 시작하고, 표지가 잠기고 세션이 적힐 때까지 기다린다."""
        p = subprocess.Popen([sys.executable, "-B", str(ROOT / "scripts" / GATE_CHECK_NAME), "--only", gid, str(led)], env=dict(env, CLAUDE_CODE_SESSION_ID=session),
                             stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        procs.append(p)
        mark, until = Path(f"{os.path.realpath(led)}.running.{p.pid}"), time.monotonic() + 20
        while time.monotonic() < until and not (mark.is_file() and mark.read_text() == session):
            time.sleep(0.05)
        return p, mark

    def go(led, gid, text="ok\n"):
        (led.parent / f"go.{gid}").write_text(text)

    def stop():
        r = subprocess.run([sys.executable, str(Path(__file__).resolve())], input=json.dumps({"hook_event_name": "Stop", "cwd": str(d), "session_id": "here"}).encode(),
                           capture_output=True, env=env, timeout=60)
        return r.returncode, r.stderr.decode("utf-8", "replace")
    try:
        led = ledger("TICKET-0000")
        p, mark = measure(led, "G1", "there" if name == "f1421-other-session-blocks" else "here")
        if not mark.is_file():
            return "판정기가 재는 중 표지를 만들지 않았다"
        want, say, other = EXIT_BLOCK, "미충족 게이트", "재는 중"
        if name == "f1421-running-passes":
            want, say, other = EXIT_PASS, "재는 중(막지 않음)", "미충족 게이트"
        elif name == "f1421-two-runs-first-ends":
            want, say, other = EXIT_PASS, "재는 중(막지 않음)", "미충족 게이트"
            measure(led, "G2")
            go(led, "G1")
            p.wait(30)
            if mark.exists():
                return "끝난 실행이 제 표지를 지우지 않았다"
        elif name == "f1421-finished-blocks":
            go(led, "G1", "bad\n")
            p.wait(30)
        elif name == "f1421-killed-blocks":
            p.kill()
            p.wait(30)
            if not mark.is_file():
                return "죽은 실행의 표지가 남지 않았다 — 잠금을 보는지 잴 수 없다"
        elif name == "f1421-other-ledger-blocks":
            ledger("TICKET-0001")
            say, other = "TICKET-0001", "미충족 게이트: " + os.path.realpath(led)
        elif name == "f1421-invalid-still-blocks":
            led.write_text(led.read_text(encoding="utf-8") + "- [ ] G1: 같은 이름\n  CRITERION: 없음\n", encoding="utf-8")
            say = "원장 계약 위반"
        rc, err = stop()
        return "" if rc == want and say in err and other not in err else f"exit {rc} (기대 {want}) · {say!r} {say in err} · {other!r} {other in err} — {err.strip()[:300]}"
    finally:
        for g in ("G1", "G2"):   # 기다리는 CHECK 를 놓아준다 — 죽인 판정기의 자식도 여기서 끝난다
            for t in d.glob("*/gates"):
                (t / f"go.{g}").write_text("end\n")
        for p in procs:
            p.wait(30)
        shutil.rmtree(d, ignore_errors=True)


def self_test_total() -> int:
    """`--self-test` 의 케이스 총수 — 셀 표에서 정적으로 센다. 문서 lint 가 이 모듈을 import 해 부른다(self-test 를 하위 실행하지 않는다)."""
    return len(SELF_TEST_CASES) + 5 + len(SWEEP_CELLS) + len(AUDIT_CELLS) + len(BOUND_CELLS) + len(RUN_CELLS)   # + gate-vocab · verify-scope-write-sites · 재도장 표지 쓰기 · mods 없는 사본 · parity · 종료 훅 훑기 · 감사 전용 · 시간 경계 · 재는 중


def self_test() -> int:
    import shutil
    import tempfile
    me = str(Path(__file__).resolve())
    gcmod = load_checker_module()
    ledger_env = getattr(gcmod, "LEDGER_ENV", "FZ_GATES_LEDGER")
    # ⛔ 상태 파일을 격리한다 — 사용자 실 상태를 오염시키면 안 되고,
    #    이전 회차 카운트가 남으면 unmet-blocks 가 통과로 뒤집힌다.
    home = Path(tempfile.mkdtemp(prefix="fz-hook-home-"))
    passed, failed, passed_names = 0, [], set()
    # ⛔ 판정기 옵션 어휘 — `GATE_OPTS` · `GATE_VALUE_OPTS` 가 판정기 add_argument 와 갈리면 새 쓰기 옵션을 쓴 호출이
    #    '어휘 밖 → argparse 거부' 로 읽혀 소유에서 빠진다(fail-open). 판정기 소스에서 직접 긁어 두 집합을 대조한다.
    try:
        src = (ROOT / "scripts" / GATE_CHECK_NAME).read_text(encoding="utf-8")
    except OSError:
        src = ""
    decl = re.findall(r'add_argument\(\s*"(--[\w-]+)"([^)]*)', src)
    opts = {n for n, _ in decl} | {"--help"}
    vals = {n for n, rest in decl if 'action="store_true"' not in rest}
    listing = bool(os.environ.get("FZ_SELFTEST_LIST"))
    if decl and opts == GATE_OPTS and vals == GATE_VALUE_OPTS:
        passed += 1
        if listing:
            print("  ok   gate-vocab")
    else:
        failed.append(f"gate-vocab: 판정기 어휘 불일치 — 없음 {sorted(opts - GATE_OPTS)} · 뜻밖 {sorted(GATE_OPTS - opts)} · "
                      f"값 옵션 없음 {sorted(vals - GATE_VALUE_OPTS)} · 뜻밖 {sorted(GATE_VALUE_OPTS - vals)}")
    # F-826 — 검증 범위 · 기록 호출은 위치 인자 원장을 읽기만 하고 `--out`(부분 원장) · `--record`(검증 기록) 값만 쓴다.
    #    산출 이름을 원장 꼴(plan.md)로 둬야 그 값을 쓰기로 세는지가 보인다
    vs_cmd = ("python3 /w/s/gate_check.py --verify-scope /w/T/gates/plan.md --steps /w/T/plan/steps.json "
              "--changed-files /w/T/review/changed.txt --verified /w/T/gates/verified.json --out /w/T/review/plan.md; "
              "python3 /w/s/gate_check.py --verdict-check /w/T/r.json /w/T/gates/plan.md --record /w/T/rec/plan.md --prompt-file /w/T/p.md; "
              "python3 /w/s/gate_check.py --model-probe /w/tree /w/T/gates/plan.md; python3 /w/s/gate_check.py --model-unseen why --only S1 /w/T/gates/plan.md")
    vs_got = sorted(_bash_write_targets(vs_cmd))
    if vs_got == ["/w/T/rec/plan.md", "/w/T/review/plan.md"]:
        passed += 1
        if listing:
            print("  ok   verify-scope-write-sites")
    else:
        failed.append(f"verify-scope-write-sites: 쓰기 대상 {vs_got} — 기대 --out · --record 두 값(위치 인자 원장은 읽기)")
    # F-1058 — 재도장 표지 `--approved-by <id>` 를 단 확정은 원장 쓰기다. 어휘에 없으면 '어휘 밖 → argparse 거부' 로 읽혀 소유에서
    #    빠지고(fail-open), 값 옵션이 아니면 id 가 원장 인자로 읽힌다
    ab_got = _gate_call(["python3", "/w/s/gate_check.py", "--finalize", "--only", "S1", "--approved-by", "toolu_x",
                         "--approved-by", "toolu_y", "/w/T/gates/plan.md"], {})
    if ab_got == (True, "/w/T/gates/plan.md", True):
        passed += 1
        if listing:
            print("  ok   f1058-hook-approved-by-is-write")
    else:
        failed.append(f"f1058-hook-approved-by-is-write: {ab_got} — 기대 (쓰기, 원장 /w/T/gates/plan.md, 판정기 확인)")
    # 선택 플러그인(mods/)이 없는 사본에서도 쓰기 소유를 판정한다 — 판독은 옆 shell_tokens.py · command_reads.py 에만 기댄다. 못 읽으면 None 이라
    #    모든 Bash 가 '대상 미상' 이 되고 남의 원장까지 후보로 잡힌다
    bare = Path(tempfile.mkdtemp(prefix="fz-hook-nomods-")) / "scripts"
    try:
        bare.mkdir()
        for n in ("gate_stop_hook.py", "shell_tokens.py", "command_reads.py"):
            shutil.copy2(ROOT / "scripts" / n, bare / n)
        probe = ("import sys; sys.path.insert(0, sys.argv[1]); import gate_stop_hook as h; s = h._write_sites('cat a > /w/T/gates/plan.md'); "
                 "print(None if s is None else [w and w.text for w, _ in s]); key = lambda: h._scan_key(h.Path(h.__file__), h.os.stat(h.__file__))['code']; "
                 "old = [key()]; [(open(sys.argv[1] + f'/{n}.py', 'a').write('#'), old.append(key())) for n in ('shell_tokens', 'command_reads')]; print(len(set(old)) == 3)")   # 판독이 바뀌면 캐시한 해석도 버린다
        nm = subprocess.run([sys.executable, "-B", "-c", probe, str(bare)], capture_output=True, text=True, timeout=60)
        (bare / "command_reads.py").unlink()   # 읽기 표만 없는 사본 — 죽지 않고 못 읽음(None)이다
        nr = subprocess.run([sys.executable, "-B", "-c", probe.partition("; print(")[0] + "; print(s)", str(bare)], capture_output=True, text=True, timeout=60)
    finally:
        shutil.rmtree(bare.parent, ignore_errors=True)
    if nm.stdout.split("\n")[:2] == ["['/w/T/gates/plan.md']", "True"] and nr.stdout == "None\n":
        passed += 1
        if listing:
            print("  ok   no-mods-write-sites")
    else:
        failed.append(f"no-mods-write-sites: {nm.stdout.strip()[:80]!r} {nm.stderr.strip()[-160:]!r} — 기대 그 원장 하나 · 토크나이저가 바뀌면 캐시 키도 바뀜")
    for name, kind, override, env, want_exit, want_err in SELF_TEST_CASES:
        d = Path(tempfile.mkdtemp(prefix="fz-hook-cwd-"))
        try:
            if kind is not None:
                _write_probe_ledger(d, kind)
            payload = {"hook_event_name": "Stop", "cwd": str(d),
                       "session_id": f"selftest-{name}"}
            override = dict(override)
            transcript_kind = override.pop("transcript", None)
            if transcript_kind is not None:
                led = d / "TICKET-0000" / "gates" / "plan.md"
                payload["transcript_path"] = str(_write_probe_transcript(d, transcript_kind, led))
            payload.update(override)
            child = dict(os.environ)
            child["HOME"] = str(home)
            # ⛔ 바깥 셸의 원장 지정 · 추적 · 예산 노브를 넘기지 않는다 — 넘기면 바깥 원장을 판정하거나 케이스가 흔들린다
            for var in (ledger_env, "FZ_GATES_OFF", "FZ_GATES_TRACE", BUDGET_ENV, RUN_STATE_ENV, SWEEP_BUDGET_ENV, SWEEP_OFF_ENV):
                child.pop(var, None)
            child.update(env)
            child["FZ_HOOK_PROBE_ROOT"] = str(d)        # cd-env-var — 물려받은 환경 변수로 원장 폴더를 준다(F-458)
            child["FZ_HOOK_PROBE_LEDGER"] = str(d / "TICKET-0000" / "gates" / "plan.md")   # r6-env-ledger — 값이 원장 경로인 환경 변수
            shots = REPEAT_CASES.get(name, 1)
            for shot in range(shots):
                if name in MUTATE_CASES and shot > 0:
                    # 병렬 세션이 자기 원장을 진행시키는 것을 흉내낸다. 게이트를 하나
                    # 더하면 **내용 해시도 `tail`(마지막 게이트 id)도** 바뀌지만 판정
                    # 종류는 미충족 그대로다 — 지문이 둘 중 무엇에라도 기대면 카운터가
                    # 리셋되어 이 케이스가 영원히 block 된다.
                    for led in d.glob("**/gates/plan*.md"):
                        led.write_text(
                            led.read_text()
                            + f"\n- [ ] CHURN{shot}: 옆 세션이 더한 게이트\n"
                              "  CRITERION: 판정 종류는 미충족 그대로\n"
                              "  CHECK: echo ok\n"
                              "  EXPECT: ok\n"
                              "  CWD: /usr\n"
                              "  EVIDENCE: pending\n",
                            encoding="utf-8")
                proc = subprocess.run(
                    [sys.executable, me], input=json.dumps(payload).encode(),
                    stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                    env=child, timeout=60)
            err = (proc.stderr or b"").decode("utf-8", "replace")
            why = []
            if proc.returncode != want_exit:
                why.append(f"exit {proc.returncode} (기대 {want_exit})")
            if want_err and want_err not in err:
                why.append(f"stderr 에 {want_err!r} 없음")
            if why:
                failed.append(f"{name}: {'; '.join(why)}")
            else:
                passed += 1
                passed_names.add(name)
                if listing:
                    print(f"  ok   {name}")
        finally:
            shutil.rmtree(d, ignore_errors=True)
    # 종료 훅 훑기 — 게이트 판정 뒤 · 자기 예외 경계 · 남은 예산의 최대 5초 · 막는 판정이면 기록만
    for name in SWEEP_CELLS:
        why = _sweep_cell(name, home, ledger_env)
        if why:
            failed.append(f"{name}: {why}")
        else:
            passed += 1
            if listing:
                print(f"  ok   {name}")
    # 플러그인 등록 · 감사 전용 — 게이트를 판정하지 않는다 · 어떤 경로에서도 exit 0 · 두 항목이 함께 돌아도 실행마다 한 번 · 미룬 알림
    not_run = []
    for name in AUDIT_CELLS:
        why = _audit_cell(name, home, ledger_env)
        if why.startswith(CELL_NOT_RUN):
            not_run.append(f"{name}: {why[len(CELL_NOT_RUN):]}")
        elif why:
            failed.append(f"{name}: {why}")
        else:
            passed += 1
            if listing:
                print(f"  ok   {name}")
    # 훑기의 시간 경계 · 훑기만 끄는 스위치 — 찾기가 마감을 넘거나 남은 몫이 없으면 감사 프로세스를 띄우지 않는다 · 스위치는 게이트 판정을 바꾸지 않는다
    for name in BOUND_CELLS + RUN_CELLS:
        why = (_bound_cell if name in BOUND_CELLS else _running_cell)(name, home, ledger_env)
        if why:
            failed.append(f"{name}: {why}")
        else:
            passed += 1
            if listing:
                print(f"  ok   {name}")
    shutil.rmtree(home, ignore_errors=True)
    # 대체 경로 parity(F-458) — 수정 전 트리(002df3b)에서 차단(exit 2)이던 케이스는 같은 이름 · 같은 기대로 남아 이번에도 차단돼야
    # 한다. 공용 토크나이저로 옮긴 조각 나누기 · 단어 · 따옴표 판정이 그 케이스들의 소유 · 미상 판정을 지나간다
    blocked_before = frozenset(("approved-unmet", "budget-undecided", "depth1", "depth2", "depth3", "depth4", "f458-cd-var-ledger-owned", "f554-unknown-after-cd", "f554-unknown-cd-glob", "f554-unknown-cd-unresolved", "f554-unknown-find-abs", "f554-unknown-find-parent", "f554-unknown-literal-outside-cwd", "f554-var-ledger-resolved", "loop-env-prefix-owned", "multi-unmet", "owned-bash", "owned-bash-cd", "owned-bash-var", "owned-default", "owned-ledger", "owned-only", "owned-py-c", "owned-py-heredoc", "owned-redirect", "owned-sourced", "owned-var-L", "planned-reason", "temp-prefix-arg", "transcript-missing", "unknown-target"))
    still = {n for n, _k, _o, _e, want, _w in SELF_TEST_CASES if want == EXIT_BLOCK} & passed_names
    if blocked_before <= still:
        passed += 1
        if listing:
            print("  ok   r3-replaced-path-parity-stop-hook")
    else:
        failed.append(f"r3-replaced-path-parity-stop-hook: 수정 전 차단이던 케이스가 빠졌거나 통과로 바뀌었다 — {sorted(blocked_before - still)}")

    for f in failed:
        print(f"  FAIL {f}", file=sys.stderr)
    for f in not_run:
        print(f"  NOT RUN {f} (⛔ 통과 아님)", file=sys.stderr)
    total = self_test_total()
    print(f"stop-hook self-test {passed}/{total} passed" + (f" · 미실행 {len(not_run)}" if not_run else ""))
    return EXIT_PASS if not failed else 1


if __name__ == "__main__":
    # ⛔ `sys.exit()` 를 try 안에 두면 안 된다. `SystemExit` 은 `BaseException` 이라
    #    최후 방어가 그것을 잡아 exit 0 으로 바꾼다 — **차단이 영원히 발화하지 않는다.**
    #    실측(2026-08-25): `decision=block` JSON 은 stderr 로 나갔는데 exit 은 0 이었다.
    #    차단 코드가 있는데 발화하지 않는 것, 이 작업에서 다섯 번째로 만난 축이다.
    if "--self-test" in sys.argv[1:]:
        sys.exit(self_test())
    if "--audit-only" in sys.argv[1:]:                  # 플러그인 등록 항목 — 게이트 판정 없이 훑기만 · 어떤 경로에서도 exit 0 · stderr 0바이트
        try:
            audit_main()
        except Exception:                                # noqa: BLE001 — 감사는 세션 종료에 진단 줄도 남기지 않는다
            pass
        sys.exit(EXIT_PASS)
    try:
        _code = main()
    except Exception as exc:                           # noqa: BLE001
        # 최후 방어 — 예상 외 오류로 세션을 감금하지 않는다. `SystemExit` 은 여기 안 온다.
        print(f"[gate-stop-hook] 예상 외 오류로 통과: "
              f"{type(exc).__name__}: {exc}", file=sys.stderr)
        _code = EXIT_PASS
    sys.exit(_code)
