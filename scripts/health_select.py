#!/usr/bin/env python3
# fz-readers: waived shell=1 — 셸 안 파이썬 heredoc 의 부르는 이름을 모은다. 못 읽으면 이름 판정으로 넓게 고른다
"""health-check 경로별 검사 선택 (H2-9 · GPT H-015) — 바뀐 경로로 돌릴 검사를 고르고, 고를 근거가 없으면 전체로 보낸다.

왜: health-check 전체는 15분쯤 걸린다. 문서 한 줄을 고칠 때마다 전체를 돌리면 사람이 안 돌리게 된다. 그렇다고
'경로 → 검사' 표를 손으로 두면, 러너가 새 경로를 읽기 시작해도 표가 그대로라 그 러너가 조용히 빠진다(의존성 계약이 낡는다).
그래서 선택은 매번 러너 원문에서 다시 계산한다 — 손으로 고치는 표는 없다.

분류
  · 전체(full) — `--ship` · 빈 경로 목록 · 공용 인프라 아래 경로(scripts/ · schemas/ · workflows/ · tests/ · hooks/ ·
    .claude-plugin/ · gpt-skills/ · templates/ · agents/ — md_section · health-check 자신 · 생성 golden · 공유 블록 · 레지스트리가
    여기 있다) · 문서가 아닌 모든 경로(미분류 = 전체 · 루트 밖 경로 포함)
  · 문서 = guides/ · modules/ · skills/ · docs/ 아래 `.md` 와 루트 CLAUDE.md · README.md · CHANGELOG.md
  · 부분(subset) — 경로가 전부 문서일 때: 문서 lint 4종(항상) + 바뀐 문서에 기대는 러너
  · 스크립트 부분(F-861) — 문서 밖 경로가 전부 `scripts/<파일>` 코드일 때: 위에 더해 그 스크립트의 self-test(`selftest:scripts/<파일>`)와
    원문 묶음(아래 정의 · 한 단계)이 그 스크립트 이름을 적거나 import 하는 러너. 다음은 전체다 — 하네스(health-check · 선택기 ·
    러너 실행기 · 배선 검사) · 그 스크립트를 부르는 코드(scripts/ · tests/lib/ · hooks/)가 다시 불리는 스크립트(묶음 한 단계 밖으로 닿는다) ·
    고른 러너와 self-test 가 0
  ⛔ 분류는 경로 **문자열**로만 한다 — 지운 파일도 바뀐 경로다(존재 여부를 보지 않는다).
  · fz-guard 부분(F-1037) — `mods/fz-guard/` 아래 경로는 검사 묶음 `guard:fz-guard`(health-check 5.2 validate · self-test ·
    허용 목록 + 토크나이저 사본 대조 + 규칙 사본 lint — fz-guard 원문을 읽는 health-check 검사 전부)와 그 경로를 **전체 경로**로
    적은 러너를 고른다(basename 은 보지 않는다 — guard.py · CLAUDE.md 는 흔한 이름이라 다른 파일을 읽는 러너까지 걸린다).
    다른 mods/ 하위 플러그인은 그대로 미분류(= 전체)다
  · `git diff --name-status` 줄(`R100<탭>옛<탭>새` · `D<탭>경로` · `M<탭>경로`)도 받는다 — 이동(R) · 복사(C) · 삭제(D)가
    하나라도 있으면 전체다(F-512 — 파일을 옮긴 단계에서 표적 테스트 통과를 경계 검사로 갈음해 기준선 lint 실패를 놓쳤다)

러너가 문서 P(최상위 폴더 T · 파일 이름 B)에 기대는가 — 러너 원문 묶음 중 한 파일이라도
  ① 이름: P 나 B 를 적었다
  ② 글롭: 최상위 T 로 시작하고 `*` 가 든 글롭 문자열이 P 에 맞는다
  ③ 순회: 한 줄에 최상위 T 와 폴더 순회 호출(glob( · os.walk · listdir · scandir · iterdir( · readdir · find · ls)이 함께 있다,
     또는 경로 변수에 붙인 T 폴더(`$X/T` · `/ "T"` · `/ "T" / 변수`)를 넘긴다 — 받는 쪽이 폴더를 훑는다고 본다.
     존재 확인(`-d` · is_dir · exists) · mkdir · 이름 붙은 파일 하나(`/ "T" / "이름"` — ① 이 본다)는 순회가 아니다
  '최상위' = 앞이 다른 경로 조각이 아니다(`tests/docs` · `gpt-skills` 는 T 가 아니다). 루트 문서는 ① 만 본다 —
  루트 순회는 대부분의 러너에 있어 판별력이 없다. 애매하면 넣는다(과다 선택은 느릴 뿐이고 누락은 회귀를 놓친다).

러너 원문 묶음 = 러너 파일 + (fixture 러너면) 같은 폴더의 모든 파일과 묶음 폴더의 `_lib*` + 그 파일들이 경로로 부르는
코드 파일(.py · .sh · .js — python import · JS require 포함, workflows/ 제외) **한 단계**.
  ⛔ 두 단계부터는 따라가지 않는다 — health-check.sh 를 부르는 러너가 health-check 가 부르는 lint 들이 적은 문서에 전부
     걸려 선택이 전체와 같아진다. workflows/ 는 프롬프트에 문서 경로를 적을 뿐 읽지 않아서 뺀다.
  ⛔ 그 너머의 의존과 러너가 아닌 health-check 검사(census · 외부 명령 · GPT 표면 등)는 부분 실행이 보지 않는다 —
     그래서 부분 실행은 출하 게이트가 아니다. 출하는 `--ship`(= 전체)이다.

출력: 첫 줄 `HEALTH-SELECT mode=full|subset reason=<…>` · subset 이면 이어서 `HEALTH-SELECT check=<이름> by=<근거>` 줄들
  (lint 는 스크립트 파일 이름 · 러너는 루트 기준 경로 · health-check 4.6 과 같은 순서). full 이면 check 줄이 없다 — 전부다.
  full 의 이유가 버전 파일(plugin.json · marketplace.json)뿐이면 `HEALTH-SELECT note=` 한 줄이 출하 게이트 갈래(--plan-reuse)를 가리킨다

usage: health_select.py [--ship | --step] [--from-file FILE] [--] [PATH ...]  ·  --self-test
  --from-file : 한 줄에 경로 하나(빈 줄 무시) — `git diff --name-only` 출력을 그대로 받는다
  --step      : Step 경계(F-1059) — full 이면 `HEALTH-SELECT step-run=<러너>` · `HEALTH-SELECT step-selftest=<스크립트>` · `HEALTH-SELECT step-static=<정적 검사>` 줄(회귀 오라클을
                좁힐 대상 · mode=full 의 check 줄 0 은 그대로) 또는 좁히지 않는 이유 한 줄
                (`full 좁힘 불가 — 고를 시험 0: <경로> · 전체 실행 필요`). subset · 이동 · 삭제는 --step 없을 때와 같다
exit: 0 선택 출력 · 2 사용법 오류(알 수 없는 옵션 · 읽지 못한 --from-file · 플러그인 루트 아님)

통과 기록 — 같은 트리에 health-check 전체를 두 번 돌리지 않는다
  왜: 커밋 묶음의 끝 커밋 `--ship` · 출하 게이트 ④ 가 같은 트리에 전체를 따로 돌려, 한 출하에 전체가 세 번 돌았다(부하가 높으면 한 번에 30분).
  usage: health_select.py --record-pass ROOT [--via 표지] [--at 초]  ·  --plan-reuse ROOT --out FILE
  · --record-pass — health-check 전체가 exit 0 으로 끝날 때 health-check 가 부른다. 작업 트리가 깨끗할 때만
    `${FZ_RUN_STATE:-~/.fz/runs}/health-pass/<HEAD 트리 해시>` 를 쓴다(내용이 같은 트리는 clone 이 달라도 같은 기록이다)
  · --start-notes ROOT [--full] — health-check 가 러너를 돌기 전에 부른다. 다른 러너 · 게이트가 돌고 있으면 `HEALTH-OVERLAP` 줄,
    --full 이고 작업 트리가 더러우면(기록이 남지 않는다) `HEALTH-PASS-NOTE` 줄. 알림일 뿐 막지 않는다
  · --plan-reuse — 출하 게이트 ④ 가 부른다. 한 줄로 답한다:
      `PLAN reuse …` HEAD 트리의 기록이 있다 — 다시 돌지 않는다
      `PLAN delta base=<sha> … file=<FILE>` 기록 있는 조상(first-parent 50개 안) — FILE 에 `git diff --name-status` 를 쓴다.
        게이트는 그 파일로 `health-check.sh --changed-from` 을 돈다(선택기가 전체를 고르면 전체다)
      `PLAN full reason=…` 기록 없음 · 작업 트리가 더럽다 · FZ_HEALTH_FRESH 가 섰다
  ⛔ 기록은 트리만 묶는다 — 트리 밖 환경(claude CLI · python 판)이 바뀌면 같은 트리도 결과가 다를 수 있어 24시간 안의 기록만 쓴다
"""
from __future__ import annotations

import ast
import fnmatch
import functools
import itertools
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import operating_docs   # noqa: E402 — 형제 모듈(운영 문서 글롭의 한 곳)
from tree_key import HARNESS_SCOPE, PASS_MAX_AGE_S   # noqa: E402 — 메타 러너 표지 · 통과 기록이 사는 시간

ROOT = Path(__file__).resolve().parent.parent  # scripts/ → 플러그인 루트

GATE_MANIFEST = "tests/fixtures/gates/manifest.json"
LINTS = ("lint_contracts.py", "lint_recurrence.py", "lint_doc_freshness.py", "check_single_source.py")
# 문서만 바꾼 변경에도 늘 돈다 — 계약 표는 문서 문구를 잰다(표 파일만 읽어 러너 의존 탐지에 걸리지 않는다)
DOC_ALWAYS = ("check_finding_contracts.py",)
# F-861 — 스크립트 부분 실행에서 빼는 하네스(바뀌면 선택 · 실행 자체가 바뀐다) · 호출 색인을 만드는 폴더(러너 묶음 밖 코드)
SCRIPT_HARNESS = ("health-check.sh", "health_select.py", "run_runners.py", "check_health_wiring.py")   # 마지막은 어떤 자체 시험을 고를지 정한다(_self_tested)
CALLER_TOPS = ("scripts", "tests/lib", "hooks")
SCRIPT_NAME = re.compile(r"(?<![\w.-])([\w.-]+\.(?:py|sh|js|mjs|cjs))(?![\w-])")
INFRA_DIRS = ("scripts", "schemas", "workflows", "tests", "hooks", ".claude-plugin", "gpt-skills", "templates", "agents")
DOC_DIRS = (*(d for d in operating_docs.DIRS if d not in INFRA_DIRS), "docs")
ROOT_DOCS = ("CLAUDE.md", "README.md", "CHANGELOG.md")
GUARD_DIR, GUARD_CHECK = "mods/fz-guard/", "guard:fz-guard"   # F-1037 — health-check 가 이 이름을 받아 fz-guard 검사 묶음을 돈다
# health-check 4.6 이 도는 러너 집합 · 순서와 같다 — 다르면 선택된 러너를 health-check 가 모른다
RUNNER_GLOBS = ("tests/workflows/*.js", "tests/lib/*.test.js", "tests/fixtures/*/*/run.sh", "tests/fixtures/*/run.sh")   # 한 단 러너(rules · doc-freshness)도 고른다
CODE_EXT = (".py", ".sh", ".js", ".mjs", ".cjs")
NO_HOP_TOP = ("workflows",)
SOURCE_CAP = 2_000_000   # 바이트 — 이보다 큰 파일은 데이터로 보고 원문 묶음에서 뺀다

CODE_TOKEN = re.compile(r"[^\s\"'`()<>|;,=\[\]]+\.(?:py|sh|js|mjs|cjs)\b")
PY_IMPORT = re.compile(r"(?:^|[\"'`;])\s*(?:from\s+([A-Za-z_]\w*)[\w.]*\s+import\b|import\s+([A-Za-z_][\w ,]*))", re.M)
JS_REQUIRE = re.compile(r"""require\(\s*['"](\.{1,2}/[^'"]+)['"]\s*\)""")
SCAN_CALL = re.compile(r"glob\(|os\.walk\(|listdir\(|scandir\(|iterdir\(|readdirSync\(|readdir\(|\bfind\s|\bls\s")
GLOB_TAIL = re.compile(r"/[^\s\"'`()<>|;,]*")
PATH_END = re.compile(r"""^(?:["'\s)]|$)""")
DIR_SHELL = re.compile(r"(?:\$\w+|\$\{\w+\})\"?/$")      # `$X/T` · `${X}/T` · `"$X"/T`
DIR_PY = re.compile(r"/\s*[\"']$")                        # `X / "T"`
# 폴더를 넘기지만 훑지 않는 꼴 — 존재 확인(`-d "$X/T"` · `(X / "T").is_dir()`) · 만들기(mkdir) · 이름 붙은 파일 하나(`X / "T" / "이름"`)
NOT_SCAN_BEFORE = re.compile(r"-[def]\s+\"?(?:\$\w+|\$\{\w+\})\"?/$|\bmkdir\b")
NOT_SCAN_AFTER = re.compile(r"""^["']\s*(?:\)\s*\.(?:is_dir|exists)\(|/\s*["'])""")


def _self_tested(p: Path) -> bool:
    """자체 시험을 고를 스크립트인가 — `--self-test` 를 글에만 적은 파일은 아무것도 하지 않고 exit 0 이라 고르면 빈 시험이 통과로 찍힌다(F-1389)."""
    from check_health_wiring import handles   # 배선 검사와 같은 판정
    return p.is_file() and handles(p) is not False   # 구문이 깨져 모르는 파일(None)은 고른다 — 빼면 조용히 지나가고, 고르면 그 실행이 실패로 드러난다


@functools.lru_cache(maxsize=None)
def _read(p: Path) -> str:
    try:
        if p.stat().st_size > SOURCE_CAP:
            return ""
        return p.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def norm(raw: str, root: Path):
    """루트 기준 POSIX 상대 경로. 루트 밖이거나 빈 값이면 None(미분류 → 전체)."""
    p = raw.strip()
    if not p:
        return None
    if os.path.isabs(p):
        p = os.path.relpath(p, str(root))
    p = os.path.normpath(p).replace(os.sep, "/")
    if p in (".", "..") or p.startswith("../"):
        return None
    return p


def kind(rel) -> str:
    """'doc' · 'infra' · 'guard' · 'unknown'."""
    if rel is None:
        return "unknown"
    if rel.startswith(GUARD_DIR):
        return "guard"
    top, _, rest = rel.partition("/")
    if not rest:
        return "doc" if rel in ROOT_DOCS else "unknown"
    if top in INFRA_DIRS:
        return "infra"
    if top in DOC_DIRS and rel.endswith(".md"):
        return "doc"
    return "unknown"


def runners(root: Path) -> list[str]:
    out = []
    for g in RUNNER_GLOBS:
        out += [p.relative_to(root).as_posix() for p in sorted(root.glob(g)) if p.is_file()]
    return out


def _within(root: Path, p: Path):
    q = Path(os.path.normpath(str(p)))
    try:
        q.relative_to(root)
    except ValueError:
        return None
    return q if q.is_file() else None


def level0(root: Path, rel: str) -> list[Path]:
    """러너 자신의 원문 — 러너 파일 + fixture 폴더 전체 + 묶음 폴더의 `_lib*`(파일 · 폴더)."""
    p = root / rel
    files = [p]
    if p.name == "run.sh" and rel.split("/")[:2] == ["tests", "fixtures"]:
        files += [q for q in sorted(p.parent.rglob("*")) if q.is_file() and q != p]
        for lib in sorted(p.parent.parent.glob("_lib*")):
            files += [lib] if lib.is_file() else [q for q in sorted(lib.rglob("*")) if q.is_file()]
    return files


def _resolve_token(root: Path, src: Path, tok: str):
    """경로 토큰 → 루트 안 실재 코드 파일. `$X/` · `${X}/` · `{X}/` 같은 앞 조각은 뒤쪽 조각부터 맞춰 본다."""
    parts = tok.split("/")
    for k in range(len(parts)):
        tail = "/".join(parts[k:])
        if not tail or "$" in tail or "{" in tail:
            continue
        for base in (src.parent, root):
            q = _within(root, base / tail)
            if q is not None:
                return q
    return None


def hops(root: Path, srcs: list[Path]) -> list[Path]:
    """원문 묶음이 경로로 부르는 코드 파일(한 단계). workflows/ 와 이미 묶음에 든 파일은 뺀다."""
    seen = set(srcs)
    out = []

    def add(q):
        if q is None or q in seen:
            return
        if q.relative_to(root).as_posix().split("/")[0] in NO_HOP_TOP or not q.name.endswith(CODE_EXT):
            return
        seen.add(q)
        out.append(q)

    for s in srcs:
        text = _read(s)
        for tok in CODE_TOKEN.findall(text):
            add(_resolve_token(root, s, tok))
        if s.suffix == ".py":
            for m in PY_IMPORT.finditer(text):
                names = [m.group(1)] if m.group(1) else [n.strip().split(" ")[0] for n in m.group(2).split(",")]
                for n in names:
                    for base in (s.parent, root / "scripts", root / "tests" / "lib"):
                        q = _within(root, base / f"{n}.py")
                        if q is not None:
                            add(q)
                            break
        if s.suffix in (".js", ".mjs", ".cjs"):
            for r in JS_REQUIRE.findall(text):
                for cand in (r, r + ".js"):
                    q = _within(root, s.parent / cand)
                    if q is not None:
                        add(q)
                        break
    return out


def _top_hits(line: str, top: str):
    """한 줄에서 '최상위' T 가 나온 자리들 — 앞이 다른 경로 조각(`tests/docs`)이거나 더 긴 이름의 일부(`gpt-skills`)면 뺀다."""
    for m in re.finditer(r"(?<![\w.-])" + re.escape(top) + r"(?![\w.-])", line):
        before = line[:m.start()]
        if before.endswith("/"):
            seg = re.search(r"(?:^|[^\w$.-])([\w.-]+)/$", before)
            if seg and seg.group(1) not in (".", ".."):
                continue   # 리터럴 폴더 아래 같은 이름 — 최상위가 아니다(`$X/` · `"$X"/` · `${X}/` · `../` 는 통과)
        yield m


@functools.lru_cache(maxsize=None)
def common_names(root: Path) -> frozenset:
    """문서 둘 이상이 같은 파일 이름(SKILL.md · details.md 등) — 이름만으로는 어느 문서인지 모른다. 트리에서 매번 다시 센다."""
    seen: dict = {}
    for top in DOC_DIRS:
        for p in (root / top).rglob("*.md"):
            seen[p.name] = seen.get(p.name, 0) + 1
    return frozenset(n for n, c in seen.items() if c > 1)


SEG_BEFORE = re.compile(r"([^\s/\"'`(),=]+)/$")                # `조각/이름` 의 조각
JOIN_LIT = re.compile(r"[\"']([\w.-]+)[\"']\s*[,/]\s*[\"']?$")     # join(…, "조각", "이름") · / "조각" / "이름"
NEAR_LINES = 3   # ponytail: 고정 창 — 폴더를 더 위에서 정하는 꼴이 나오면 창을 넓히거나 변수 추적으로 바꾼다
JOIN_VAR = re.compile(r"[\w)\]}]\s*[,/+]\s*[\"']?$")               # join(…, 변수, "이름") · 변수 / "이름"


def _common_hit(text: str, doc: str, base: str) -> bool:
    """흔한 이름 언급이 바뀐 문서를 가리키는가 — 이름 앞 조각이 그 문서 폴더면 예 · 다른 구체 이름이면 다른 문서 ·
    변수 · 글롭 · 상대 조각(`.` · `..`)이면 예(애매하면 넣는다). 앞 조각 없는 언급(산문 · 표)은 join 꼴로 변수 뒤에 오고
    그 줄이나 위 NEAR_LINES 줄에 최상위 폴더 또는 부모 폴더 이름이 있을 때만 경로 조립으로 본다(F-1101 — SKILL.md 한 줄에
    러너 90/143 · 폴더를 윗줄 변수로 정하고 다음 줄에서 이름을 붙이는 꼴이 있다). 줄 머리가 그 이름 리터럴인 줄(여러 줄에 걸친
    join 의 마지막 인자)도 같은 창으로 본다."""
    parts = doc.split("/")
    parent, top = parts[-2], parts[0]
    pat = re.compile(r"(?<![\w.-])" + re.escape(base) + r"(?![\w-])")
    par = re.compile(r"(?<![\w.-])" + re.escape(parent) + r"(?![\w-])")
    lines = text.split("\n")
    for i, line in enumerate(lines):
        for m in pat.finditer(line):
            before = line[:m.start()]
            if before.endswith("/"):
                seg = SEG_BEFORE.search(before)
                s = seg.group(1) if seg else ""
                if re.fullmatch(r"[\w-][\w.-]*", s) and s not in (".", ".."):
                    if s == parent:
                        return True
                    continue   # 다른 문서(`skills/fz-plan/SKILL.md`)
                return True    # 변수 · 글롭 · 상대 조각
            lit = JOIN_LIT.search(before)
            if lit:
                if lit.group(1) == parent:
                    return True
                continue
            if JOIN_VAR.search(before) or re.fullmatch(r"\s*[\"']", before):   # 변수 결합 · 여러 줄 join 의 이어지는 줄
                near = lines[max(0, i - NEAR_LINES):i + 1]
                if any(any(_top_hits(ln, top)) or par.search(ln) for ln in near):
                    return True
    return False


def depends(text: str, doc: str, common: frozenset = frozenset()):
    """원문 하나가 문서 doc 에 기대는가 → 규칙 이름('name' · 'glob' · 'scan') 또는 None.
    common = 문서 둘 이상이 같은 이름(common_names) — 그 이름은 basename 만으로 고르지 않는다(_common_hit)."""
    base = doc.rsplit("/", 1)[-1]
    if doc in text:
        return "name"
    if base in common and "/" in doc:
        if _common_hit(text, doc, base):
            return "name"
    elif re.search(r"(?<![\w.-])" + re.escape(base) + r"(?![\w-])", text):
        return "name"
    if "/" not in doc:
        return None   # 루트 문서는 이름만 본다
    top = doc.split("/", 1)[0]
    if top not in text:
        return None
    for line in text.split("\n"):
        hits = list(_top_hits(line, top))
        if not hits:
            continue
        for m in hits:
            rest = line[m.end():]
            tail = GLOB_TAIL.match(rest)
            if tail and "*" in tail.group(0) and fnmatch.fnmatchcase(doc, top + tail.group(0)):
                return "glob"
        if SCAN_CALL.search(line):
            return "scan"
        for m in hits:
            before, rest = line[:m.start()], line[m.end():]
            if not (DIR_SHELL.search(before) or DIR_PY.search(before)) or not PATH_END.match(rest):
                continue
            if NOT_SCAN_BEFORE.search(before) or NOT_SCAN_AFTER.match(rest):
                continue
            return "scan"
    return None


STATUS_RE = re.compile(r"([ACDMRTUX])(\d*)\t(.+)\Z")


@functools.lru_cache(maxsize=None)
def named_code(text: str) -> frozenset:
    """원문이 이름으로 적거나 import 하는 코드 파일 이름(basename) — `X.py` · `import X` 는 둘 다 `X.py` 다."""
    return frozenset(SCRIPT_NAME.findall(text)) | _py_imports(text)


def _py_imports(text: str) -> set:
    out = set()
    for m in PY_IMPORT.finditer(text):
        names = [m.group(1)] if m.group(1) else [n.strip().split(" ")[0] for n in m.group(2).split(",")]
        out |= {f"{n}.py" for n in names if n}
    return out


SH_INTERP = {"python", "python3", "bash", "sh", "zsh", "node", "exec", "source", ".", "env", "timeout", "nice", "time", "command"}
SH_SEP = re.compile(r"(?:;|&&|\|\||\||\$\(|`|\(|\bthen\b|\bdo\b|\belse\b)")
SH_ASSIGN = re.compile(r"[A-Za-z_]\w*=\S*\Z")
# 닫힌 명령 치환 — 이름 앞 경로 머리("$(dirname "$0")/")를 낱말 하나로 접는다(GR2-09). 셋째 갈래 = 따옴표 안에 괄호가 든 치환(F-1106)
SH_SUBST = re.compile(r"""\$\([^()]*\)|`[^`]*`|\$\((?:[^()"']|"[^"]*"|'[^']*')*\)""")
PY_HEREDOC = re.compile(r"\bpython3?\b[^\n]*?<<-?\s*['\"]?(\w+)['\"]?")   # 셸 안 파이썬 heredoc 머리 — 본문은 파이썬 판정으로 잰다
PY_CALLS = {"run", "call", "check_call", "check_output", "Popen", "system", "run_path", "execv", "execvp", "spawnv",
            "spec_from_file_location", "__import__", "import_module"}   # 뒤 셋 = importlib 동적 적재(파일 경로 · 모듈 이름)
PY_MODNAME_CALLS = {"__import__", "import_module"}
JS_CALL_LINE = re.compile(r"\b(?:require|import|spawn|spawnSync|execFile|execFileSync|exec|execSync|fork)\b")


def _sh_called(text: str) -> set:
    """셸 줄에서 실제로 실행되는 코드 파일 이름 — 같은 명령 조각에서 인터프리터 · 래퍼(python3 · bash · source · env …) 뒤거나
    명령 자리(조각 첫 낱말 · 앞에 대입만)에 놓인 경로. cp · grep · [ -f ] 인자 · 주석은 이름 언급이다(F-1068)."""
    out = set()
    lines = text.splitlines()
    for i, ln in enumerate(lines):
        h = None if ln.lstrip().startswith("#") else PY_HEREDOC.search(ln)
        if h:   # 셸 안 파이썬 heredoc — 본문을 파이썬 호출 판정에 넘긴다 · 못 읽으면 이름 판정(넓게)
            body = "\n".join(itertools.takewhile(lambda x: x.strip() != h.group(1), lines[i + 1:]))
            got = _py_called(body)
            out |= named_code(body) if got is None else got
    for ln in lines:
        if ln.lstrip().startswith("#"):
            continue
        for m in SCRIPT_NAME.finditer(ln):
            before = ln[:m.start()]
            while SH_SUBST.search(before):   # 안쪽부터 접는다 — 접지 않으면 치환 안 공백에서 지금 낱말이 끊겨 바깥 인터프리터를 잃는다
                before = SH_SUBST.sub("X", before)
            head = before[:len(before) - len(re.search(r"\S*\Z", before).group(0))]   # 지금 낱말(따옴표 · 경로 앞부분)을 뺀 앞
            seg = SH_SEP.split(head)[-1]
            toks = [t for t in seg.split() if not SH_ASSIGN.match(t)]
            first = toks[0].strip("\"'") if toks else ""
            if not toks or first.split("/")[-1] in SH_INTERP or first.startswith("$"):   # 변수 인터프리터("$PY")는 호출로 본다(넓게)
                out.add(m.group(1))
    return out


def _py_called(text: str):
    """파이썬 코드에서 실제로 실행 · 적재되는 코드 파일 이름 — subprocess · os 실행 호출(run · Popen · system · run_path …) · importlib 적재의 인자 안
    문자열, 그 인자에 쓰인 변수에 대입된 문자열. 표 · 목록 · 주석 · 다른 문자열 상수는 세지 않는다(F-1068). 파싱 실패면 None."""
    try:
        tree = ast.parse(text)
    except (SyntaxError, ValueError):
        return None
    calls = [n for n in ast.walk(tree) if isinstance(n, ast.Call)
             and (getattr(n.func, "attr", None) or getattr(n.func, "id", None)) in PY_CALLS]
    used = {x.id for c in calls for x in ast.walk(c) if isinstance(x, ast.Name)}
    strs = [x.value for c in calls for x in ast.walk(c) if isinstance(x, ast.Constant) and isinstance(x.value, str)]
    for a in ast.walk(tree):
        if isinstance(a, (ast.Assign, ast.AnnAssign)) and a.value is not None:
            tg = a.targets if isinstance(a, ast.Assign) else [a.target]
            if any(isinstance(t, ast.Name) and t.id in used for t in tg):
                strs += [x.value for x in ast.walk(a.value) if isinstance(x, ast.Constant) and isinstance(x.value, str)]
    mods = {f"{x.value}.py" for c in calls if (getattr(c.func, "attr", None) or getattr(c.func, "id", None)) in PY_MODNAME_CALLS
            for x in c.args[:1] if isinstance(x, ast.Constant) and isinstance(x.value, str) and x.value.isidentifier()}
    return {n for v in strs for n in SCRIPT_NAME.findall(v)} | mods


@functools.lru_cache(maxsize=None)
def called_code(name: str, text: str) -> frozenset:
    """원문이 실제로 부르는 코드 파일 이름(basename) — import · require 는 늘 호출이다. 셸 · 파이썬 · JS 마다 실행 자리만 센다.
    판정을 못 하면(파이썬 파싱 실패) 이름 언급 전부로 돌아간다 — 사슬을 넓게 잡는 쪽이 안전하다(전체 실행)."""
    imports = frozenset(_py_imports(text))
    if name.endswith(".py"):
        got = _py_called(text)
        return named_code(text) if got is None else imports | got
    if name.endswith(".sh"):
        return imports | _sh_called(text)
    return imports | {n for ln in text.splitlines() if JS_CALL_LINE.search(ln) and not ln.lstrip().startswith("//")
                      for n in SCRIPT_NAME.findall(ln)}


def _script_shape(rel) -> bool:
    return rel is not None and rel.count("/") == 1 and rel.startswith("scripts/") and rel.endswith(CODE_EXT)


def _caller_files(root: Path):
    for top in CALLER_TOPS:
        base = root / top
        for p in sorted(base.rglob("*")) if base.is_dir() else []:
            if p.is_file() and p.name.endswith(CODE_EXT) and p.name not in SCRIPT_HARNESS:
                yield p


def _callers(root: Path, called=None) -> dict:
    """호출 쪽 묶음(CALLER_TOPS)의 고리 — {불린 이름: {부르는 파일 이름}}. called(이름, 본문) 기본은 called_code(F-1068 — 실제 호출만)."""
    out = {}
    for p in _caller_files(root):
        for n in (called or called_code)(p.name, _read(p)) - {p.name}:
            out.setdefault(n, set()).add(p.name)
    return out


def edge_diff(root: Path, old_called, new_called=None):
    """F-1102 — 두 호출 판정의 고리 전체 차이 (끊긴 [(부르는 쪽, 불린 쪽)], 새 고리, 옛 깊이 이름, 새 깊이 이름).
    선택을 좁히는 수리의 '끊긴 고리' 분모는 이 집합이다 — 깊이가 사라진 파일마다 증인 사슬 하나를 고른 표본이 아니다."""
    a, b = _callers(root, old_called), _callers(root, new_called)
    pairs = lambda c: {(m, n) for n, ms in c.items() for m in ms}   # noqa: E731
    deep = lambda c: {n for n, ms in c.items() if any(c.get(m, set()) - {n} for m in ms)}   # noqa: E731
    return sorted(pairs(a) - pairs(b)), sorted(pairs(b) - pairs(a)), deep(a), deep(b)


def edge_diff_cli(old_py: str, root: Path) -> int:
    """`--edge-diff OLD.py [ROOT]` — 옛 판 health_select.py 의 호출 판정(없으면 이름 판정)과 지금 판정의 차이를 줄 근거와 함께 낸다."""
    import importlib.util
    try:
        spec = importlib.util.spec_from_file_location("health_select_old", old_py)
        if spec is None or spec.loader is None:   # .py 가 아닌 경로 — 적재기가 없다(검증 ISSUE-019)
            raise ImportError("파이썬 모듈 경로가 아니다")
        old = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(old)
    except (OSError, SyntaxError, ImportError) as e:
        print(f"health-select: --edge-diff 옛 판을 못 읽었다 — {e}", file=sys.stderr)
        return 2
    if not (hasattr(old, "called_code") or hasattr(old, "named_code")):
        print("health-select: --edge-diff 옛 판에 called_code · named_code 가 없다", file=sys.stderr)
        return 2
    old_called = getattr(old, "called_code", None) or (lambda n, t: old.named_code(t))
    lost, added, d_old, d_new = edge_diff(root, old_called)
    paths = {p.name: p for p in _caller_files(root)}
    print(f"EDGE-DIFF lost={len(lost)} added={len(added)} deep_old={len(d_old)} deep_new={len(d_new)}")
    for tag, rows, judge in (("LOST", lost, old_called), ("ADDED", added, _line_called)):
        for caller, callee in rows:
            lines = _read(paths[caller]).splitlines() if caller in paths else []
            # 그 판정이 호출로 센 첫 줄 — 한 줄로 못 잡는 호출(여러 줄 · 변수 경유)은 '-'(이름 첫 언급 줄을 근거로 내지 않는다 · 검증 ISSUE-018)
            at = next((f"{i}: {ln.strip()[:120]}" for i, ln in enumerate(lines, 1)
                       if callee in ln and callee in (judge(caller, ln.strip()) or ())), "-")
            print(f"{tag} {caller} -> {callee} :: {at}")
    for n in sorted(d_old - d_new):
        print(f"DEEP- {n}")
    for n in sorted(d_new - d_old):
        print(f"DEEP+ {n}")
    return 0


def _line_called(name: str, line: str) -> set:
    """한 줄만의 호출 판정 — 파이썬은 그 줄 AST 로만 잰다(파싱 실패면 없음 · 이름 언급으로 돌아가지 않는다)."""
    if name.endswith(".py"):
        return _py_imports(line) | (_py_called(line) or set())
    return called_code(name, line)


def script_deep(root: Path, names: set):
    """바뀐 스크립트를 부르는 코드가 다시 불리면 그 사슬(이름) — 러너 묶음(한 단계)이 못 보는 깊이라 전체로 보낸다. 없으면 None."""
    callers = _callers(root)
    for n in sorted(names):
        for c in sorted(callers.get(n, ())):
            # 저를 되부르는 고리(서로 이름을 적은 짝)는 깊이가 아니다. 함께 바뀐 다른 스크립트는 빼지 않는다 — 빼면 사슬의 양 끝을 고칠 때 가운데가 숨는다
            up = callers.get(c, set()) - {n}
            if up:
                return f"{n}<-{c}<-{sorted(up)[0]}"
    return None


def _texts(root: Path, srcs) -> list:
    """러너 원문과 한 단계 묶음의 (경로, 본문) — 하네스는 뺀다. health-check 는 스크립트 이름 · 검사 대상 경로를 전부 적고 문서는 정적 행이
    매번 직접 본다 — 하네스를 부르는 러너가 그것들에 기대는 것은 아니다."""
    return [(s.relative_to(root).as_posix(), _read(s)) for s in srcs + hops(root, srcs) if s.name not in SCRIPT_HARNESS]


def _leans(root: Path, texts: list, code: dict, docs: list, literal: list):
    """원문 묶음이 기대는 바뀐 것을 (경로, 근거)로 낸다 — 코드 파일 이름(code {경로: 이름}) · 문서 규칙 · 경로 글자 순서.
    decide 는 첫 근거 하나를, step_pick 은 경로 전부를 쓴다."""
    for s, t in texts if code else []:
        named = named_code(t)
        for r in sorted(r for r, n in code.items() if n in named):
            yield r, f"script:{code[r]}@{s}"
    for d in docs:
        why = next((f"{rule}:{d}@{s}" for s, t in texts for rule in [depends(t, d, common_names(root))] if rule), None)
        if why:
            yield d, why
    for p in literal:
        why = next((f"name:{p}@{s}" for s, t in texts if p in t), None)
        if why:
            yield p, why


def decide(paths: list[str], ship: bool, root: Path):
    """-> (mode, reason, [(check, by)])."""
    if ship:
        return "full", "ship", []
    if not paths:
        return "full", "empty", []
    plain = []
    for p in paths:
        m = STATUS_RE.match(p)
        if m is None:
            plain.append(p)
            continue
        parts = m.group(3).split("\t")
        if m.group(1) in "RCD":
            return "full", f"move-or-delete:{m.group(1)}:{parts[0]}", []
        plain.extend(parts)
    paths = plain
    rels = [norm(p, root) for p in paths]
    other = [(p, r, kind(r)) for p, r in zip(paths, rels) if kind(r) not in ("doc", "guard")]

    def full_other(extra=""):
        p, _, k = other[0]
        return "full", f"{k}:{p.strip()}" + (f" (+{len(other) - 1})" if len(other) > 1 else "") + extra, []
    if other and not all(_script_shape(r) for _, r, _ in other):
        return full_other()
    scripts = sorted({r for _, r, _ in other})
    names = {r.split("/", 1)[1] for r in scripts}
    if names & set(SCRIPT_HARNESS):
        return full_other(" (하네스)")
    deep = script_deep(root, names) if names else None
    if deep:
        return full_other(f" (deep {deep})")
    docs = sorted({r for r in rels if kind(r) == "doc"})
    guards = sorted({r for r in rels if kind(r) == "guard"})
    checks = [(lint, "always") for lint in LINTS + DOC_ALWAYS] + ([(GUARD_CHECK, f"guard:{len(guards)}")] if guards else [])
    picked = [(f"selftest:{r}", "changed") for r in scripts if _self_tested(root / r)]
    code = {r: r.split("/", 1)[1] for r in scripts}
    for rel in runners(root):
        by = next((why for _, why in _leans(root, _texts(root, level0(root, rel)), code, docs, guards)), None)
        if by:
            picked.append((rel, by))
    tail = (f" guard:{len(guards)}" if guards else "") + (f" docs:{len(docs)}" if docs else "")
    if not scripts:
        return "subset", (tail.strip() if guards else f"doc-only:{len(docs)}"), checks + picked
    if not picked:
        return full_other(" (러너 · self-test 0)")
    return "subset", f"scripts:{len(scripts)}" + tail, checks + picked


VERSION_FILES = (".claude-plugin/plugin.json", ".claude-plugin/marketplace.json")
VERSION_NOTE = "HEALTH-SELECT note=출하 게이트는 버전 값만 바뀐 파일을 뺀다 · --plan-reuse 로 확인"


def version_note(paths: list[str], root: Path) -> list[str]:
    """F-1318 — 전체를 고른 이유가 버전 파일뿐이면 붙이는 한 줄. 경로 인자 갈래는 내용을 읽지 않아 버전만 올린 커밋도 전체로 답한다 —
    출하 게이트(--plan-reuse)의 답과 다르다. 버전 파일을 빼도 전체면 이유가 따로 있다 — 붙이지 않는다."""
    def ver(p):
        m = STATUS_RE.match(p)
        return norm(m.group(3) if m and m.group(1) == "M" else p, root) in VERSION_FILES
    rest = [p for p in paths if not ver(p)]
    if len(rest) == len(paths) or (rest and decide(rest, False, root)[0] == "full"):
        return []
    return [VERSION_NOTE]


CONTENT_INPUTS = re.compile(r"^# @content-inputs:[ \t]*(.+)$", re.M)   # 러너 머리 표지 — 본문을 내용으로 싣는 golden 러너가 읽는 경로 글롭


def _upstream(callers: dict, name: str) -> set:
    """name 과 그것을 부르는 스크립트 전부(사슬 끝까지)."""
    out, todo = {name}, [name]
    while todo:
        for m in callers.get(todo.pop(), set()) - out:
            out.add(m)
            todo.append(m)
    return out


def step_pick(paths: list[str], root: Path):
    """`--step`(F-1059 · F-1057 · F-1040 · F-1101) — 선택기가 full 을 고를 때 회귀 오라클을 좁힐 러너 · self-test.

    -> (mode, reason, checks, steps, stop). subset · 이동 · 삭제 · 빈 목록은 decide 그대로(steps 없음 · stop None).
    steps = [("run", 러너) | ("selftest", 스크립트)]. stop = 좁히지 않는 이유 줄 또는 None.
    러너 = 바꾼 코드 파일 basename 을 원문 묶음(한 단계)에 적은 러너(바뀐 허브 이름도 — decide 의 하네스 제외를 두지 않는다) ·
      바꾼 경로가 원문(러너 파일 · fixture 폴더)에 든 러너 · 머리 `# @content-inputs: <글롭>…` 에 맞는 러너 ·
      바꾼 문서 · fz-guard 경로에 기대는 러너(decide 와 같은 규칙).
    바꾼 scripts/ 스크립트에 간접 사슬(script_deep)이 있으면 한 단계 묶음이 못 본다 — 그 스크립트를 부르는 쪽을 끝까지 따라가
      그 가운데 하나를 실제로 부르는(called_code) 러너와 사슬 스크립트의 self-test 를 더 고른다. 하네스를 거친 의존은 이름으로
      가를 수 없어 하네스를 직접 부르는 러너를 함께 고른다(하네스를 통째로 다시 도는 메타 러너는 뺀다 — 출하의 전체 실행이 돈다).
    ⛔ 집합의 답은 경로마다 물은 답의 합이다 — 고를 시험이 0인 경로가 섞이면 그 이름을 대고 멈춘다(F-1357). 비코드 경로는 이름으로
      새로 좁히지 않는다 — 등록부(gpt-kinds.json) 같은 비코드 고리에서 사슬이 끊긴다.
    ⛔ 사슬 색인은 CALLER_TOPS 만 본다 — skills/*/scripts · mods/ 가 부르는 고리는 그 이름을 직접 적은 러너만 잡힌다.
    """
    mode, reason, checks = decide(paths, False, root)
    if mode == "subset" or reason == "empty" or reason.startswith("move-or-delete:"):
        return mode, reason, checks, [], None
    given = [x.strip() for p in paths for m in [STATUS_RE.match(p)] for x in (m.group(3).split("\t") if m else [p])]
    rels = sorted({r for r in (norm(x, root) for x in given) if r is not None})
    outside = [x for x in given if norm(x, root) is None]   # 저장소 밖 경로 — 볼 시험을 모른다
    scripts = {r.split("/", 1)[1] for r in rels if _script_shape(r)}
    callers = _callers(root) if scripts and script_deep(root, scripts) else {}
    chain = {f"scripts/{n}": _upstream(callers, n) for n in scripts} if callers else {}
    every = runners(root)
    # 바꾼 러너는 이름(`run.sh` — 러너마다 같다)이 아니라 경로로 대조한다 — 이름이면 run.sh 를 적은 러너가 전부 골라진다
    moved = [r for r in rels if r in set(every)]
    code = {r: r.rsplit("/", 1)[-1] for r in rels if r.endswith(CODE_EXT) and r not in moved}
    docs = [r for r in rels if kind(r) == "doc"]
    guards = [r for r in rels if kind(r) == "guard"]
    steps = [("selftest", f"scripts/{n}") for n in sorted(scripts.union(*chain.values()))
             if n != "health-check.sh" and _self_tested(root / "scripts" / n)]
    hit = {r for r in rels if ("selftest", r) in steps}   # 고른 시험이 하나라도 있는 경로
    for rel in every:
        srcs = level0(root, rel)
        mine = {s.relative_to(root).as_posix() for s in srcs}
        globs = (CONTENT_INPUTS.search(_read(root / rel)) or [None, ""])[1].split()
        got = {r for r in rels if r in mine or any(fnmatch.fnmatchcase(r, g) for g in globs)}
        texts = _texts(root, srcs)
        got |= {r for r, _ in _leans(root, texts, code, docs, guards + moved)}
        harness = False
        if chain:
            called = set().union(*(called_code(s.rsplit("/", 1)[-1], t) for s, t in texts))   # 이름으로 묻는다 — _callers 와 캐시를 함께 쓴다
            got |= {r for r, up in chain.items() if up & called}
            harness = bool(called & set(SCRIPT_HARNESS)) and not HARNESS_SCOPE.search(_read(root / rel))
        if got or harness:
            steps.append(("run", rel))
        hit |= got
    if GATE_MANIFEST in rels:   # F-1199 — 셀 수를 인용한 문서가 함께 낡는다. Step 실행의 정적 행이 이 검사를 돈다 — 손으로 고른 시험만 돌리는 쪽이 이 줄을 보고 함께 돌린다
        steps.append(("static", "lint_doc_freshness.py --contracts-only"))
        hit.add(GATE_MANIFEST)
    bare = outside + [r for r in rels if r not in hit and r not in docs and r not in guards]   # 문서 · fz-guard 는 정적 행이 늘 본다
    if bare:
        return mode, reason, [], [], f"HEALTH-SELECT full 좁힘 불가 — 고를 시험 0: {', '.join(bare)} · 전체 실행 필요"
    return mode, reason, [], steps, None


DELTA_DEPTH = 50


def _git(root, *args):
    r = subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True)
    return r.stdout.strip() if r.returncode == 0 else None


def _pass_dir() -> Path:
    return Path(os.environ.get("FZ_RUN_STATE") or Path.home() / ".fz" / "runs") / "health-pass"


def _clean(root) -> bool:
    return _git(root, "status", "--porcelain=v1", "--untracked-files=normal") == ""   # git 실패(None)도 깨끗하지 않다


# 시간 민감 러너가 부하로 실패하게 만드는 실행 — 인터프리터가 직접 부른 스크립트만 센다(편집기 · 로그 보기의 인자는 아니다). 가벼운 health 모드는 뺀다
HEAVY = re.compile(r"^\S*?(?:ba|z)?(?:sh|python[0-9.]*|node)\s+(?:-\S+\s+)*\S*(?:health-check\.sh(?!.*\s--(?:preflight|select-only|block)\b)|"
                   r"check_release_sync\.sh|run_runners\.py|gate_check\.py|gpt-exec\.sh|tests/fixtures/\S+/run\.sh)(?:\s|$)", re.I)


def overlaps(ps_text: str, me: int) -> int:
    """나와 무관하게 도는 무거운 실행 묶음 수(F-1285). ps_text = `ps -axo pid=,ppid=,command=`. 내 조상 가운데 가장 위 무거운 실행 아래는
    모두 같은 묶음이라 세지 않는다(점검이 부른 러너 · 게이트가 부른 점검). 남은 것은 맨 위 프로세스만 센다."""
    procs = {int(m[1]): (int(m[2]), m[3]) for m in re.finditer(r"^\s*(\d+)\s+(\d+)\s+(.*)$", ps_text, re.M)}

    def chain(pid):
        out = []
        while pid in procs and pid not in out:
            out.append(pid)
            pid = procs[pid][0]
        return out
    heavy = {pid for pid, (_, cmd) in procs.items() if HEAVY.match(cmd)}
    mine = ([p for p in chain(me) if p in heavy] or [me])[-1]
    return sum(1 for p in heavy if mine not in chain(p) and not heavy & set(chain(p)[1:]))


def start_notes(root, full: bool) -> list:
    try:
        ps = subprocess.run(["ps", "-axo", "pid=,ppid=,command="], capture_output=True, text=True, errors="replace", timeout=20)
        n = overlaps(ps.stdout, os.getpid()) if ps.returncode == 0 and ps.stdout.strip() else None
    except (OSError, subprocess.SubprocessError):
        n = None
    out = ["HEALTH-OVERLAP 모름 — 프로세스 목록을 읽지 못했다"] if n is None else [
        f"HEALTH-OVERLAP 다른 러너 · 게이트 실행 {n}개가 돌고 있다 — 시간 민감 러너가 부하로 실패할 수 있다 · 끝난 뒤 단독으로 돌린다"] if n else []
    if full and not _clean(root):
        out.append("HEALTH-PASS-NOTE 작업 트리가 깨끗하지 않다 — 이 통과는 기록되지 않는다 · 커밋 뒤에 돌리면 출하 게이트가 다시 쓴다")
    return out


def record_pass(root, via: str, at=None) -> int:
    tree = _git(root, "rev-parse", "HEAD^{tree}") if _clean(root) else None
    if not tree:
        print("HEALTH-PASS skip — 작업 트리가 깨끗하지 않거나 git 저장소가 아니다(기록은 커밋된 트리에만 둔다)")
        return 0
    d = _pass_dir()
    d.mkdir(parents=True, exist_ok=True)
    (d / tree).write_text(f"head={_git(root, 'rev-parse', 'HEAD')} at={int(at or time.time())} via={via}\n", encoding="utf-8")
    print(f"HEALTH-PASS recorded tree={tree[:12]} via={via}")
    return 0


def _record(tree, now):
    try:
        kv = dict(x.split("=", 1) for x in (_pass_dir() / tree).read_text(encoding="utf-8").split())
        age = now - int(kv["at"])
    except (OSError, ValueError, KeyError):
        return None
    return (kv, age) if 0 <= age <= PASS_MAX_AGE_S else None


VERSION_LINE = re.compile(r'^\s*"version"\s*:\s*"[^"]*"\s*,?\s*$')


def _version_only(root, rev, line) -> bool:
    """출하 버전 올림 — `.claude-plugin/` 의 plugin.json · marketplace.json 수정(M)에서 바뀐 줄이 전부 "version" 값뿐인가.
    그 값은 출하 게이트 ① 버전 축이 따로 대조한다 — health 러너는 합성 plugin.json 만 쓴다(2026-12-16 실측 4개)."""
    # diff-parse: hunk-state — `diff --git` · `---` · `+++` 헤더 구간과 `@@` hunk 를 구분해 hunk 안 `+` · `-` 줄만 바뀐 줄로 센다
    m = STATUS_RE.match(line)
    if not m or m.group(1) != "M":
        return False
    path = m.group(3)
    if path.rsplit("/", 1)[-1] not in ("plugin.json", "marketplace.json") or ".claude-plugin/" not in "/" + path:
        return False
    body, hunk, sign = [], False, {"+": 0, "-": 0}
    for ln in (_git(root, "diff", "-U0", rev, "HEAD", "--", path) or "").splitlines():
        if ln.startswith("diff --git"):
            hunk = False
        elif ln.startswith("@@"):
            hunk = True
        elif hunk and ln[:1] in ("+", "-"):
            body.append(ln[1:])
            sign[ln[:1]] += 1
    # 값만 바뀐 수정 = 지운 줄과 더한 줄이 짝 — 키를 지우거나 새로 넣은 변경은 빼지 않는다
    if not (body and sign["+"] == sign["-"] and all(VERSION_LINE.match(b) for b in body)):
        return False
    # 같은 객체 자리의 version 값만 — 짝이 맞아도 version 키를 다른 객체로 옮긴 변경은 빼지 않는다(두 판을 읽어 version 값만 지우고 견준다)
    try:
        old, new = (json.loads(_git(root, "show", f"{r}:{path}") or "") for r in (rev, "HEAD"))
    except ValueError:
        return False
    blank = lambda o: ({k: None if k == "version" else blank(v) for k, v in o.items()} if isinstance(o, dict)
                       else [blank(v) for v in o] if isinstance(o, list) else o)
    return blank(old) == blank(new)


def plan_reuse(root, out) -> int:
    if os.environ.get("FZ_HEALTH_FRESH"):
        print("PLAN full reason=fresh")
        return 0
    if not _clean(root):
        print("PLAN full reason=dirty")
        return 0
    now = int(time.time())
    for i, rev in enumerate((_git(root, "rev-list", "--first-parent", f"--max-count={DELTA_DEPTH}", "HEAD") or "").split()):
        tree = _git(root, "rev-parse", f"{rev}^{{tree}}")
        hit = tree and _record(tree, now)
        if not hit:
            continue
        kv, age = hit
        if i == 0:
            print(f"PLAN reuse tree={tree[:12]} via={kv.get('via', '?')} age={age // 60}m")
            return 0
        diff = _git(root, "diff", "--name-status", rev, "HEAD")
        if diff is None:
            break
        lines = diff.splitlines()
        kept = [ln for ln in lines if not _version_only(root, rev, ln)]   # F-1121 — 버전 올림만 바꾼 출하 커밋이 전체로 빠지지 않게
        bumped = len(lines) - len(kept)
        if not kept:
            print(f"PLAN reuse tree={tree[:12]} via={kv.get('via', '?')} age={age // 60}m version-only={bumped}")
            return 0
        diff = "\n".join(kept)
        mode, reason, _ = decide(kept, False, Path(root))
        if not reason.startswith("doc-only:"):   # 출하 게이트는 문서만 바뀐 차이만 부분으로 돈다 — 스크립트 부분 선택(F-861)은 Step 경계용이다
            print(f"PLAN full reason=delta-not-doc ({mode} {reason})")
            return 0
        Path(out).write_text(diff + "\n", encoding="utf-8")
        print(f"PLAN delta base={rev[:12]} paths={len(kept)} file={out}" + (f" version-only={bumped}" if bumped else "") + f" at={kv['at']}")   # 조상 통과의 시각 — 이 트리의 기록이 이어받는다
        return 0
    print("PLAN full reason=no-record")
    return 0


HARNESS_FULL_VIA = "full"   # 메타 러너까지 실제로 돈 전체 통과 — 재사용한 전체 통과(full-harness-reuse)는 기준이 되지 못한다


def harness_skip(root) -> list[str]:
    """전체 실행에서 건너뛸 하네스 메타 러너(머리 `# @health-scope: harness`) — 사용자 결정(2026-12-16 · 러너 초의 58%).

    기준 = HEAD 에서 첫 부모로 거슬러 처음 만나는 via=full 통과 기록(24시간 안 · 메타 러너가 실제로 돈 실행). 그 커밋 대비
    작업 트리 차이(커밋 안 한 추적 파일 · 미추적 파일 포함)를 경로 선택(decide)에 넣어, 부분 실행으로 분류되면 골라지지 않은 표지
    러너만 낸다. 전체로 분류된 차이(하네스 본체 · 인프라 · 간접 사슬)는 문서가 섞여도 전부 돈다 — 메타 러너는 사본에서 하네스
    본체를 통째로 돌므로 이름을 직접 적은 러너만 고르는 갈음으로는 모자란다(run_runners.py 만 바꾸면 parallel-runners 만 골랐다).
    줄: `HARNESS-SKIP <러너> base=<12>` · 전부 돌면 `HARNESS-RUN reason=<사유>` 한 줄. 이동 · 삭제 · 전체 분류 ·
    기록 없음 · git 실패 · FZ_HEALTH_FRESH 는 전부 돈다(애매하면 돈다)."""
    root = Path(root)
    marked = [r for r in runners(root) if HARNESS_SCOPE.search(_read(root / r))]
    if not marked:
        return []
    if os.environ.get("FZ_HEALTH_FRESH"):
        return ["HARNESS-RUN reason=fresh"]
    now, base = int(time.time()), None
    for rev in (_git(root, "rev-list", "--first-parent", f"--max-count={DELTA_DEPTH}", "HEAD") or "").split():
        tree = _git(root, "rev-parse", f"{rev}^{{tree}}")
        hit = tree and _record(tree, now)
        if hit and hit[0].get("via") == HARNESS_FULL_VIA:
            base = rev
            break
    if not base:
        return ["HARNESS-RUN reason=no-record"]
    diff = _git(root, "diff", "--name-status", base)
    extra = _git(root, "ls-files", "--others", "--exclude-standard")
    if diff is None or extra is None:
        return ["HARNESS-RUN reason=git"]
    lines = [ln for ln in diff.splitlines() if ln] + [f"A\t{x}" for x in extra.splitlines() if x]
    picked = set()
    if lines:
        mode, reason, checks = decide(lines, False, root)
        if reason.startswith("move-or-delete:"):
            return ["HARNESS-RUN reason=move-or-delete"]
        if mode != "subset":   # 전체 분류(인프라 · 간접 사슬) — Step 갈음처럼 문서 러너만 남기면 인프라 변경에서 메타 러너가 빠진다
            return ["HARNESS-RUN reason=full"]
        picked = {c[0] for c in checks}   # checks = (이름, 근거)
    skip = [f"HARNESS-SKIP {r} base={base[:12]}" for r in marked if r not in picked]
    return skip or ["HARNESS-RUN reason=depends"]


def harness_cells() -> list[str]:
    """하네스 메타 러너 건너뛰기 셀 — 임시 git 저장소 · 임시 FZ_RUN_STATE 만 쓴다. 실패 이름 목록을 돌려준다."""
    fails, old = [], os.environ.get("FZ_RUN_STATE")
    fresh = os.environ.pop("FZ_HEALTH_FRESH", None)
    meta, other = "tests/fixtures/h/meta/run.sh", "tests/fixtures/h/other/run.sh"
    with tempfile.TemporaryDirectory() as d:
        os.environ["FZ_RUN_STATE"] = str(Path(d) / "state")
        repo = Path(d) / "repo"
        files = {"guides/g.md": "# g\n", "skills/s/SKILL.md": "# s\n", "scripts/zz_hc.sh": "echo hc\n",
                 meta: "# @health-scope: harness\nbash scripts/zz_hc.sh\nbash scripts/zz_hc2.sh\n", other: "cat guides/g.md\n"}
        for rel, body in files.items():
            (repo / rel).parent.mkdir(parents=True, exist_ok=True)
            (repo / rel).write_text(body, encoding="utf-8")
        g = lambda *a: subprocess.run(["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@example.invalid", *a],
                                      capture_output=True, text=True, check=True)
        g("init", "-q")
        g("add", "-A"); g("commit", "-qm", "c1")

        def check(name, ok):
            if not ok:
                fails.append(name)
            elif os.environ.get("FZ_SELFTEST_LIST"):
                print(f"  ok   {name}")

        skipped = lambda: [ln for ln in harness_skip(repo) if ln.startswith("HARNESS-SKIP ")]
        check("harness-no-record-runs", harness_skip(repo) == ["HARNESS-RUN reason=no-record"])
        record_pass(repo, "full")
        (repo / "guides" / "g.md").write_text("# g2\n", encoding="utf-8")   # 커밋 안 한 문서 변경 — 메타 러너가 기대지 않는다
        sk = skipped()
        check("harness-doc-change-skips-meta", len(sk) == 1 and sk[0].startswith(f"HARNESS-SKIP {meta} base=")
              and not any(other in x for x in harness_skip(repo)))
        (repo / "scripts" / "zz_hc.sh").write_text("echo hc2\n", encoding="utf-8")   # 커밋 안 한 하네스 변경 — 돈다
        check("harness-dirty-harness-runs", skipped() == [])
        g("checkout", "-q", "--", "scripts/zz_hc.sh")
        (repo / "scripts" / "zz_hc2.sh").write_text("echo new\n", encoding="utf-8")   # 미추적 하네스 파일 — 돈다
        check("harness-untracked-harness-runs", skipped() == [])
        (repo / "scripts" / "zz_hc2.sh").unlink()
        (repo / "scripts" / "run_runners.py").write_text("x = 1\n", encoding="utf-8")   # 하네스 본체 — 메타 러너가 이름을 적지 않아도 돈다
        check("harness-core-change-runs-all", harness_skip(repo) == ["HARNESS-RUN reason=full"])
        (repo / "scripts" / "run_runners.py").unlink()
        (repo / "schemas").mkdir()
        (repo / "schemas" / "x.json").write_text("{}\n", encoding="utf-8")   # 인프라 + 문서(g.md 수정) — 전체 분류라 돈다
        check("harness-infra-with-doc-runs-all", harness_skip(repo) == ["HARNESS-RUN reason=full"])
        (repo / "schemas" / "x.json").unlink()
        os.environ["FZ_HEALTH_FRESH"] = "1"
        check("harness-fresh-runs", harness_skip(repo) == ["HARNESS-RUN reason=fresh"])
        del os.environ["FZ_HEALTH_FRESH"]
        g("mv", "skills/s/SKILL.md", "skills/s/OLD.md")   # 이동 — 전체로 돈다
        check("harness-move-runs", harness_skip(repo) == ["HARNESS-RUN reason=move-or-delete"])
        g("mv", "skills/s/OLD.md", "skills/s/SKILL.md")
        for f in _pass_dir().iterdir():   # 재사용으로 남긴 통과 기록만 있으면 기준이 아니다 — 재사용이 하루를 넘겨 이어지지 않게
            f.write_text(f.read_text().replace("via=full", "via=full-harness-reuse"))
        check("harness-reuse-record-not-base", harness_skip(repo) == ["HARNESS-RUN reason=no-record"])
    if old is None:
        os.environ.pop("FZ_RUN_STATE", None)
    else:
        os.environ["FZ_RUN_STATE"] = old
    if fresh is not None:
        os.environ["FZ_HEALTH_FRESH"] = fresh
    return fails


HARNESS_CELLS = 9


def pass_cells() -> list[str]:
    """통과 기록 셀 — 임시 git 저장소 · 임시 FZ_RUN_STATE 만 쓴다. 실패 이름 목록을 돌려준다."""
    fails, old = [], os.environ.get("FZ_RUN_STATE")
    fresh = os.environ.pop("FZ_HEALTH_FRESH", None)   # 바깥에서 선 값(출하 검사를 새로 돌리게 한 실행)이 셀 판정을 바꾸지 않게 — 끝에서 되돌린다
    with tempfile.TemporaryDirectory() as d:
        os.environ["FZ_RUN_STATE"] = str(Path(d) / "state")
        repo, out = Path(d) / "repo", str(Path(d) / "delta.txt")
        repo.mkdir()
        g = lambda *a: subprocess.run(["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@example.invalid", *a],
                                      capture_output=True, text=True, check=True)
        g("init", "-q")
        (repo / "a.py").write_text("x\n")
        g("add", "-A"); g("commit", "-qm", "c1")

        def plan():
            import io, contextlib
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                plan_reuse(repo, out)
            return buf.getvalue().strip()

        def check(name, ok):
            if not ok:
                fails.append(name)
            elif os.environ.get("FZ_SELFTEST_LIST"):
                print(f"  ok   {name}")

        check("pass-no-record-full", plan().startswith("PLAN full reason=no-record"))
        (repo / "dirty.txt").write_text("d\n")
        record_pass(repo, "full")
        check("pass-dirty-not-recorded", not (_pass_dir().exists() and any(_pass_dir().iterdir())))
        check("pass-dirty-plans-full", plan().startswith("PLAN full reason=dirty"))
        (repo / "dirty.txt").unlink()
        record_pass(repo, "full")
        check("pass-same-tree-reuse", plan().startswith("PLAN reuse "))
        os.environ["FZ_HEALTH_FRESH"] = "1"
        check("pass-fresh-forces-full", plan().startswith("PLAN full reason=fresh"))
        del os.environ["FZ_HEALTH_FRESH"]
        (repo / "README.md").write_text("doc\n")
        g("add", "-A"); g("commit", "-qm", "c2")
        p = plan()
        check("pass-delta-from-recorded-parent", p.startswith("PLAN delta ") and Path(out).read_text().strip() == "A\tREADME.md")
        (repo / "scripts").mkdir()
        (repo / "scripts" / "x.py").write_text('import sys\nif __name__ == "__main__" and "--self-test" in sys.argv:\n    pass\n')
        g("add", "-A"); g("commit", "-qm", "c3")
        check("f861-delta-script-plans-full", plan().startswith("PLAN full reason=delta-not-doc (subset scripts:1"))
        # F-1121 — 버전 값만 바뀐 .claude-plugin/plugin.json 은 차이에서 빠진다 · 다른 키가 바뀌면 그대로 전체
        (repo / "scripts" / "x.py").unlink()
        (repo / ".claude-plugin").mkdir()
        (repo / ".claude-plugin" / "plugin.json").write_text('{\n  "name": "p",\n  "version": "1.0.0"\n}\n')
        g("add", "-A"); g("commit", "-qm", "c4")
        record_pass(repo, "full")
        (repo / ".claude-plugin" / "plugin.json").write_text('{\n  "name": "p",\n  "version": "1.0.1"\n}\n')
        (repo / "CHANGELOG.md").write_text("v1.0.1\n")
        g("add", "-A"); g("commit", "-qm", "c5")
        p = plan()
        check("f1121-version-only-bump-dropped", p.startswith("PLAN delta ") and " version-only=1" in p
              and Path(out).read_text().strip() == "A\tCHANGELOG.md")
        (repo / ".claude-plugin" / "plugin.json").write_text('{\n  "name": "p2",\n  "version": "1.0.2"\n}\n')
        g("add", "-A"); g("commit", "-qm", "c6")
        check("f1121-other-key-stays-full", plan().startswith("PLAN full reason=delta-not-doc (full infra:.claude-plugin/plugin.json"))
        (repo / ".claude-plugin" / "plugin.json").write_text('{\n  "version": "1.0.2",\n  "name": "p2"\n}\n')
        g("add", "-A"); g("commit", "-qm", "c7")
        record_pass(repo, "full")
        (repo / ".claude-plugin" / "plugin.json").write_text('{\n  "name": "p2"\n}\n')   # 바뀐 줄 = 지운 version 줄 하나
        g("add", "-A"); g("commit", "-qm", "c8")
        check("f1121-version-key-removed-stays-full", plan().startswith("PLAN full reason=delta-not-doc (full infra:.claude-plugin/plugin.json"))
        pj = '{\n  "a": {\n%s    "k": 1\n  },\n  "b": {\n%s    "k": 2\n  }\n}\n'
        (repo / ".claude-plugin" / "plugin.json").write_text(pj % ('    "version": "1",\n', ""))
        g("add", "-A"); g("commit", "-qm", "c9")
        record_pass(repo, "full")
        (repo / ".claude-plugin" / "plugin.json").write_text(pj % ("", '    "version": "1",\n'))   # 지운 줄 · 더한 줄이 짝 — 다른 객체로 옮김
        g("add", "-A"); g("commit", "-qm", "c10")
        check("f1121-version-key-moved-stays-full", plan().startswith("PLAN full reason=delta-not-doc (full infra:.claude-plugin/plugin.json"))
        # F-1101 — 다시 쓴 러너가 있으면 기록의 시각은 그 실행 시각이다. 지금으로 적으면 하루가 다 된 통과가 다시 하루를 산다
        at = lambda h: main(["--record-pass", str(repo), "--at", str(int(time.time()) - h * 3600)])
        rc, young = at(23), plan()
        at(25)
        check("f1101-record-keeps-earliest-run-time", rc == 0 and young.startswith("PLAN reuse ") and " age=1380m" in young and not plan().startswith("PLAN reuse "))
        main(["--record-pass", str(repo), "--at", str(old_at := int(time.time()) - 23 * 3600)])
        (repo / "README.md").write_text("doc 2\n")
        g("add", "-A"); g("commit", "-qm", "c11")
        got = plan()   # 문서만 바뀐 차이 — 출하 게이트가 조상 통과의 시각을 이어받는다
        check("f1101-delta-says-base-run-time", got.startswith("PLAN delta ") and got.endswith(f" at={old_at}"))
        record_pass(repo, "full")
        for f in _pass_dir().iterdir():   # 기록을 25시간 전으로 — 하루 넘은 기록은 쓰지 않는다
            f.write_text(re.sub(r"at=\d+", f"at={int(time.time()) - 25 * 3600}", f.read_text()))
        check("pass-stale-record-ignored", plan().startswith("PLAN full reason=no-record"))
    if old is None:
        os.environ.pop("FZ_RUN_STATE", None)
    else:
        os.environ["FZ_RUN_STATE"] = old
    if fresh is not None:
        os.environ["FZ_HEALTH_FRESH"] = fresh
    return fails


PASS_CELLS = 14
GOLD, HUB, UNREL = "tests/fixtures/gpt/golden/run.sh", "tests/fixtures/g/hubread/run.sh", "tests/fixtures/g/unrelated/run.sh"
CALLER, CITES = "tests/fixtures/g/caller/run.sh", "tests/fixtures/g/cites/run.sh"   # 바꾼 러너를 경로로 부름 · run.sh 를 낱말로만 적음
# (이름, 경로, 기대 mode, reason 접두, 멈춤 줄이 대는 경로(None = 멈추지 않는다), 반드시 든 step, 들면 안 되는 step)
STEP_CASES = [
    ("f1199-step-gate-manifest-doc-count", ["tests/fixtures/gates/manifest.json"], "full", "infra:", None,
     {("static", "lint_doc_freshness.py --contracts-only")}, set()),
    ("f1199-step-other-manifest-quiet", ["scripts/leaf.py", "agents/a.md"], "full", "infra:", None, set(), {("static", "lint_doc_freshness.py --contracts-only")}),
    ("f1059-step-golden-gpt-skills", ["gpt-skills/x/SKILL.md"], "full", "infra:", None, {("run", GOLD)}, {("run", UNREL), ("run", HUB)}),
    ("f1059-step-golden-agents", ["agents/a.md"], "full", "infra:", None, {("run", GOLD)}, {("run", UNREL)}),
    ("f1059-step-golden-templates", ["templates/t.md"], "full", "infra:", None, {("run", GOLD)}, {("run", UNREL)}),
    ("f1059-step-zero-substitute", ["hooks/zz-step-probe.sh"], "full", "infra:", "hooks/zz-step-probe.sh", set(), set()),
    ("f1059-step-subset-unchanged", ["guides/g.md"], "subset", "doc-only:1", None, set(), set()),
    ("f1057-step-hub-text-readers", ["scripts/health-check.sh"], "full", "infra:scripts/health-check.sh (하네스)", None,
     {("run", HUB), ("run", "tests/fixtures/g/harnessuse/run.sh")}, {("run", UNREL), ("run", GOLD)}),
    ("f1040-step-consumer-basename", ["skills/x/scripts/gather.sh"], "full", "unknown:", None,
     {("run", "tests/fixtures/pr/step05/run.sh")}, {("run", UNREL), ("run", GOLD)}),
    ("f1059-step-changed-runner-itself", [UNREL], "full", "infra:", None, {("run", UNREL), ("run", CALLER)},
     {("run", GOLD), ("run", HUB), ("run", CITES)}),
    ("f1059-step-changed-selftest", ["scripts/leaf.py", "agents/a.md"], "full", "infra:", None,
     {("selftest", "scripts/leaf.py"), ("run", "tests/fixtures/g/leafuse/run.sh")}, {("run", UNREL), ("selftest", "scripts/mid.py")}),
    ("f1389-step-word-only-is-no-selftest", ["scripts/wordonly.py"], "full", "infra:", "scripts/wordonly.py", set(), set()),
    ("f1059-step-move-delete-stays-full", ["R100\tscripts/leaf.py\tscripts/leaf2.py", "D\tguides/g.md"], "full", "move-or-delete:R", None, set(), set()),
    ("f1101-step-harness-doc-not-inherited", ["guides/hc.md", "agents/a.md"], "full", "infra:", None,
     {("run", "tests/fixtures/c/hcdirect/run.sh")}, {("run", "tests/fixtures/g/harnessuse/run.sh")}),
    # 깊은 사슬(deeplib ← deepmid ← deeptop) — 끝을 부르는 러너 · 사슬의 self-test · 하네스를 부르는 러너까지. 한 단계만 보거나 '전체 필요' 로 멈추면 실패한다
    ("f1101-step-deep-chain-followed", ["scripts/deeplib.py"], "full", "infra:", None,
     {("run", "tests/fixtures/g/topuse/run.sh"), ("run", "tests/fixtures/g/deepuse/run.sh"), ("selftest", "scripts/deepmid.py"),
      ("run", "tests/fixtures/g/harnessuse/run.sh")}, {("run", UNREL), ("run", GOLD), ("run", "tests/fixtures/g/metause/run.sh")}),
    ("f1101-step-shallow-keeps-harness-out", ["scripts/leaf.py", "agents/a.md"], "full", "infra:", None, set(), {("run", "tests/fixtures/g/harnessuse/run.sh")}),
    # 사슬의 양 끝을 함께 고쳐도 가운데와 하네스를 부르는 러너가 빠지지 않는다
    ("f1101-step-chain-both-ends", ["scripts/deeplib.py", "scripts/deeptop.py", "agents/a.md"], "full", "infra:", None,
     {("selftest", "scripts/deepmid.py"), ("run", "tests/fixtures/g/harnessuse/run.sh")}, {("run", UNREL)}),
    # 섞인 변경 — 고를 시험이 0인 파일이 다른 파일의 시험 뒤에 숨지 않는다
    ("f1357-step-mixed-unmatched-path-named", ["scripts/leaf.py", "schemas/zz.json"], "full", "infra:", "schemas/zz.json", set(), set()),
    ("f1357-step-mixed-outside-path-named", ["scripts/leaf.py", "/zz-outside/x.sh"], "full", "", "/zz-outside/x.sh", set(), set()),
]


def step_lines(mode, reason, checks, steps, stop) -> list[str]:
    """선택기 출력 줄 — main 과 셀이 같은 함수로 만든다."""
    out = [f"HEALTH-SELECT mode={mode} reason={reason}"] + [f"HEALTH-SELECT check={n} by={b}" for n, b in checks]
    out += [f"HEALTH-SELECT step-{k}={n}" for k, n in steps]
    return out + ([stop] if stop else [])


def step_cells(root: Path) -> list[str]:
    """--step 셀(F-1059 · F-1057 · F-1040) — self_test 의 임시 트리에서 돈다. 실패 이름 목록을 돌려준다."""
    fails = []
    for name, paths, want_mode, want_reason, want_stop, must, must_not in STEP_CASES:
        mode, reason, checks, steps, stop = step_pick(paths, root)
        got, bad = set(steps), []
        if mode != want_mode or not reason.startswith(want_reason):
            bad.append(f"mode {mode} reason {reason!r} (want {want_mode} {want_reason!r}…)")
        if want_mode == "subset" and (steps or stop or (mode, reason, checks) != decide(paths, False, root)):
            bad.append("subset 인데 decide 와 다르다")
        if want_stop and (steps or stop != f"HEALTH-SELECT full 좁힘 불가 — 고를 시험 0: {want_stop} · 전체 실행 필요"):
            bad.append(f"좁힘 불가 아님 {stop!r} · steps {len(steps)}")
        if want_stop is None and stop is not None:
            bad.append(f"멈춤 줄 {stop!r}")
        if must - got:
            bad.append(f"빠짐 {sorted(must - got)}")
        if must_not & got:
            bad.append(f"잘못 선택 {sorted(must_not & got)}")
        if bad:
            fails.append(f"{name}: " + " · ".join(bad))
        elif os.environ.get("FZ_SELFTEST_LIST"):
            print(f"  ok   {name}")
    lines = step_lines(*step_pick(["scripts/leaf.py", "agents/a.md"], root))
    ok = (lines[0].startswith("HEALTH-SELECT mode=full reason=infra:")
          and "HEALTH-SELECT step-selftest=scripts/leaf.py" in lines
          and "HEALTH-SELECT step-run=tests/fixtures/g/leafuse/run.sh" in lines
          and not any(ln.startswith("HEALTH-SELECT check=") for ln in lines)
          and all(" by=" not in ln for ln in lines if ln.startswith("HEALTH-SELECT step-")))
    if not ok:
        fails.append("f1059-step-run-lines: " + " | ".join(lines[:4]))
    elif os.environ.get("FZ_SELFTEST_LIST"):
        print("  ok   f1059-step-run-lines")
    return fails


def self_test() -> int:
    """임시 트리만 쓴다 — 트리 사본에서 러너를 지우고 health-check 를 도는 fixture(unrun-classification)에서도 같은 결과여야 한다."""
    T = "modules"   # 문서 폴더 이름은 실행 중에만 조립한다 — 이 파일 원문이 실제 러너의 의존으로 읽히지 않게
    tested = 'import sys\nif __name__ == "__main__" and "--self-test" in sys.argv:\n    print("1/1")\n'
    files = {
        "guides/g.md": "x\n",
        "skills/s/SKILL.md": "x\n",
        "scripts/chk.py": f'print(open("{T}/a.md").read())\n',
        "scripts/outer.py": 'import subprocess\nsubprocess.run(["python3", "scripts/inner.py"])\n',
        "scripts/inner.py": f'open("{T}/a.md")\n',
        "tests/lib/h.js": f"module.exports = '{T}/a.md'\n",
        "tests/fixtures/g/names/run.sh": f'cat "$R/{T}/a.md"\n',
        "tests/fixtures/g/basename/run.sh": 'cat "$X/a.md"\n',
        "tests/fixtures/g/globpat/run.sh": f'for f in "$R"/{T}/plan-*.md; do :; done\n',
        "tests/fixtures/g/walk/run.sh": 'python3 "$HERE/cells.py"\n',
        "tests/fixtures/g/walk/cells.py": f'for p in sorted((root / "{T}").glob("*.md")):\n    pass\n',
        "tests/fixtures/g/dirarg/run.sh": f'python3 tool.py --dir "$ROOT/{T}"\n',
        "tests/fixtures/g/dyncell/run.sh": f'python3 - <<PY\nprint((tree / "{T}" / name).read_text())\nPY\n',
        "tests/fixtures/g/notscan/run.sh": (f'[ -d "$ROOT/{T}" ] || exit 2\nmkdir -p "$SEED/{T}"\n'
                                            f'python3 -c \'(tree / "{T}" / "other.md").read_text(); (tree / "{T}").is_dir()\'\n'),
        "tests/fixtures/g/hop/run.sh": 'python3 "$D/scripts/chk.py" --root "$D"\n',
        "tests/fixtures/g/twohop/run.sh": 'python3 "$D/scripts/outer.py"\n',
        "tests/fixtures/g/nested/run.sh": 'for f in "$R"/tests/docs/*.md; do :; done\n',
        "tests/fixtures/g/gptskills/run.sh": 'for f in "$R"/gpt-skills/*/notes-*.md; do :; done\n',
        "tests/fixtures/g/rootdoc/run.sh": 'grep -c x "$R/CLAUDE.md"\n',
        "tests/fixtures/g/rootwalk/run.sh": 'python3 -c "import os; list(os.walk(\'.\'))"\n',
        "tests/fixtures/g/unrelated/run.sh": "echo ok\n",
        "tests/fixtures/h/_lib.sh": 'python3 "$D/scripts/libchk.py"\n',   # 묶음 lib 가 부르는 스크립트도 한 단계 안이다
        "scripts/libchk.py": 'open("guides/z.md")\n',
        "tests/fixtures/h/uselib/run.sh": '. "$(dirname "$0")/../_lib.sh"\n',
        "tests/workflows/w.js": "const h = require('../lib/h')\n",
        "tests/workflows/plain.js": "console.log(1)\n",
        # F-861 — 스크립트 부분 선택: 잎 스크립트(self-test 있음) · 그것을 import 하는 중간 스크립트 · 깊은 사슬(deeplib ← deepmid ← deeptop)
        "scripts/leaf.py": tested,
        "scripts/mid.py": "import leaf\n",
        "tests/fixtures/g/leafuse/run.sh": 'python3 "$D/scripts/leaf.py" --check\n',
        "tests/fixtures/g/leafhop/run.sh": 'python3 "$D/scripts/mid.py"\n',
        "scripts/deeplib.py": "x = 1\n",
        # 따옴표 안 파이썬의 import — `python3 -c "…; import X"` · JS 문자열 목록. 줄 첫머리만 읽으면 이 러너들이 빠진다
        "scripts/quotedlib.py": tested,
        "tests/fixtures/g/quoteduse/run.sh": 'python3 -c "import sys; import quotedlib"\n',
        "tests/workflows/quoteduse.js": "const PY = ['import json', 'import quotedlib as q'].join('\\n')\n",
        "scripts/deepmid.py": "import deeplib\n" + tested,
        "scripts/deeptop.py": "import deepmid\n",
        "tests/fixtures/g/deepuse/run.sh": 'python3 "$D/scripts/deepmid.py"\n',
        "tests/fixtures/g/topuse/run.sh": 'python3 "$D/scripts/deeptop.py"\n',
        "tests/fixtures/g/metause/run.sh": '# @health-scope: harness\nbash "$D/scripts/health-check.sh"\n',
        "scripts/health-check.sh": "for f in leaf.py ringa.py; do :; done\npython3 mods/fz-guard/hooks/guard.py --self-test\ncat guides/hc.md\n",   # 하네스 — 스크립트 이름 · 검사 대상 경로를 전부 적는다
        "tests/fixtures/g/harnessuse/run.sh": 'bash "$D/scripts/health-check.sh" --select-only\n',
        "scripts/ringa.py": "import ringb\n" + tested,   # 서로 import 하는 짝(고리) — 깊이가 아니다
        "scripts/ringb.py": "import ringa\n",
        # F-1068 — 사슬 고리는 실제 호출만: 표 · 주석 · cp 인자로 이름만 적은 중간은 고리가 아니다 · subprocess · importlib 적재는 고리다
        "scripts/brokenst.py": "import sys\nif sys.argv[1:] == ['--self-test']:\n    sys.exit(0\n",   # 구문이 깨졌다 — 고르면 실패로 드러난다
        "scripts/brokenlib.py": "def f(:\n",   # 구문이 깨졌지만 자체 시험을 적지 않았다
        "scripts/wordonly.py": "x = 1  # 시험은 부르는 쪽의 --self-test 가 갖는다\n",   # 글에만 적었다 — 처리기가 없다
        "scripts/namelib.py": tested,
        "scripts/namemid.py": 'TABLE = ["namelib.py"]  # namelib.py 는 표에만 적는다\n',
        "scripts/nametop.sh": 'python3 "$R/scripts/namemid.py"\n',
        "scripts/namemidsh.sh": 'cp "$R/scripts/namelib.py" "$T/x"\n# python3 namelib.py\n',
        "scripts/cmtcall.sh": '# cmtlib.py 를 부른다\npython3 "$R/scripts/cmtlib.py"\n',   # 줄 근거 — 첫 언급(주석)이 아니라 호출 줄
        "scripts/cmtlib.py": "x = 1\n",
        "scripts/nametop2.sh": 'bash "$R/scripts/namemidsh.sh"\n',
        "scripts/sublib.py": "x = 1\n",
        "scripts/submid.py": 'import subprocess, sys\nS = "scripts/sublib.py"\nsubprocess.run([sys.executable, S])\n',
        "scripts/subtop.sh": 'python3 "$R/scripts/submid.py"\n',
        "scripts/imlib.py": "x = 1\n",
        "scripts/immid.py": 'import importlib.util\nfrom pathlib import Path\np = Path(__file__).parent / "imlib.py"\nspec = importlib.util.spec_from_file_location("imlib", p)\n',
        "scripts/imtop.py": "import immid\n",
        # GR2-09 — 이름 앞 경로 머리가 명령 치환("$(dirname "$0")/")이어도 바깥 인터프리터의 호출이다 · 치환 안 호출도 그대로 고리다
        "scripts/dnlib.py": "x = 1\n",
        "scripts/dnmid.sh": '    python3 "$(dirname "$0")/dnlib.py" --action x >/dev/null 2>&1; rc=$?\n',
        "scripts/dntop.sh": 'OUT="$(bash "$(dirname "$0")/dnmid.sh" get 2> "$E")"; RC=$?\n',
        # F-1106 — 경로 머리의 명령 치환 안 따옴표 속에 괄호가 있어도 바깥 인터프리터의 호출이다
        "scripts/qplib.py": "x = 1\n",
        "scripts/qpmid.sh": """python3 "$(dirname -- '/project (test)/launcher.sh')/qplib.py"\n""",
        "scripts/qptop.sh": 'bash "$R/scripts/qpmid.sh"\n',
        "scripts/sslib.py": "x = 1\n",
        "scripts/ssmid.sh": 'X="$(python3 "$R/scripts/sslib.py")"\n',
        "scripts/sstop.sh": 'bash "$R/scripts/ssmid.sh"\n',
        "scripts/hdlib.py": "x = 1\n",   # 셸 안 파이썬 heredoc 의 importlib 적재도 고리다(gpt_independent.sh -> diff_anchors.py 꼴)
        "scripts/hdmid.sh": 'python3 - "$R" <<\'PY\'\nimport importlib.util, os, sys\nspec = importlib.util.spec_from_file_location("hdlib", os.path.join(sys.argv[1], "scripts", "hdlib.py"))\nPY\n',
        "scripts/hdtop.sh": 'bash "$R/scripts/hdmid.sh"\n',
        # F-1037 — fz-guard 경로: 전체 경로로 적은 러너만 · basename(guard.py · CLAUDE.md)만 같은 러너는 아니다
        "mods/fz-guard/hooks/guard.py": "x = 1\n",
        "mods/fz-guard/CLAUDE.md": "x\n",
        "tests/fixtures/g/guarduse/run.sh": 'python3 "$R/mods/fz-guard/hooks/guard.py" --self-test\n',
        "tests/fixtures/g/guardbase/run.sh": 'python3 "$X/guard.py"\n',
        "tests/fixtures/g/ringuse/run.sh": 'python3 "$D/scripts/ringa.py"\n',
        # F-1059 · F-1057 · F-1040 — --step 좁힘: golden 표지 러너 · 허브 본문을 읽는 러너 · 바꾼 코드 basename 을 적은 러너
        "tests/fixtures/gpt/golden/run.sh": "# @content-inputs: gpt-skills/* agents/* templates/*\necho ok\n",
        "gpt-skills/x/SKILL.md": "x\n",
        "agents/a.md": "x\n",
        "templates/t.md": "x\n",
        "tests/fixtures/g/hubread/run.sh": "sed -n '/^chk_/p' \"$R/scripts/health-check.sh\"\n",
        "skills/x/scripts/gather.sh": "echo g\n",
        "tests/fixtures/pr/step05/run.sh": 'bash "$SK/gather.sh" --pr 1\n',
        # F-1101 — 흔한 이름(SKILL.md 가 둘 이상): 앞 조각이 그 문서 폴더 · 변수 join 이면 의존 · 다른 폴더 · 산문은 아니다 ·
        #   하네스(health-check.sh)가 적은 문서는 하네스를 부르는 러너의 의존이 아니다(정적 행이 매번 직접 본다)
        "skills/s2/SKILL.md": "x\n",
        "tests/fixtures/c/other/run.sh": 'cat "$R/skills/zz/SKILL.md"\n',
        "tests/fixtures/c/same/run.sh": 'cat "$R/s/SKILL.md"\n',
        "tests/fixtures/c/var/run.sh": "python3 -c \"import os; open(os.path.join(root, 'skills', name, 'SKILL.md'))\"\n",
        "tests/fixtures/c/prose/run.sh": 'echo "SKILL.md 를 읽어라"\n',
        "tests/fixtures/c/near/run.sh": "d = os.path.join(root, 'x', 's')\np = os.path.join(d, 'SKILL.md')\n",
        "tests/fixtures/c/multi/run.sh": 'const p = path.join(ROOT,\n  "skills",\n  "s",\n  "SKILL.md");\n',
        "tests/fixtures/c/listonly/run.sh": 'names = [\n  "README.md",\n  "SKILL.md"]\n',
        "tests/fixtures/c/hcdirect/run.sh": 'cat "$R/guides/hc.md"\n',
        CALLER: "bash tests/fixtures/g/unrelated/run.sh\n",
        CITES: "# 형제 폴더의 run.sh 와 같은 꼴이다\necho ok\n",
    }
    lints = set(LINTS)
    cases = [
        # (이름, 경로, --ship, 기대 mode, reason 접두, 반드시 선택, 선택되면 안 됨)
        ("ship", [f"{T}/a.md"], True, "full", "ship", set(), set()),
        ("empty", [], False, "full", "empty", set(), set()),
        ("infra-md_section", ["scripts/md_section.py"], False, "full", "infra:", set(), set()),
        ("infra-health-check", ["scripts/health-check.sh"], False, "full", "infra:", set(), set()),
        ("unknown-yaml", ["some/new/thing.yaml"], False, "full", "unknown:", set(), set()),
        ("unknown-non-md-in-doc-dir", [f"{T}/x.txt"], False, "full", "unknown:", set(), set()),
        ("unknown-other-top", ["examples/x.md"], False, "full", "unknown:", set(), set()),
        ("unknown-outside-root", ["../outside.md"], False, "full", "unknown:", set(), set()),
        ("doc-plus-infra", [f"{T}/a.md", "schemas/x.json"], False, "full", "infra:", set(), set()),
        ("doc-subset", [f"./{T}/a.md"], False, "subset", "doc-only:1",
         lints | {"tests/fixtures/g/names/run.sh", "tests/fixtures/g/basename/run.sh", "tests/fixtures/g/walk/run.sh",
                  "tests/fixtures/g/dirarg/run.sh", "tests/fixtures/g/dyncell/run.sh", "tests/fixtures/g/hop/run.sh",
                  "tests/workflows/w.js"},
         {"tests/fixtures/g/globpat/run.sh", "tests/fixtures/g/twohop/run.sh", "tests/fixtures/g/unrelated/run.sh",
          "tests/fixtures/g/rootwalk/run.sh", "tests/workflows/plain.js", "tests/fixtures/h/uselib/run.sh",
          "tests/fixtures/g/notscan/run.sh"}),
        ("glob-pattern", [f"{T}/plan-x.md"], False, "subset", "doc-only:1",
         lints | {"tests/fixtures/g/globpat/run.sh", "tests/fixtures/g/walk/run.sh"},
         {"tests/fixtures/g/names/run.sh", "tests/fixtures/g/unrelated/run.sh"}),
        ("nested-and-prefixed-names-are-not-top", ["docs/notes-a.md", "skills/s/notes-b.md"], False, "subset", "doc-only:2",
         lints, {"tests/fixtures/g/nested/run.sh", "tests/fixtures/g/gptskills/run.sh"}),
        ("root-doc-by-name-only", ["CLAUDE.md"], False, "subset", "doc-only:1",
         lints | {"tests/fixtures/g/rootdoc/run.sh"}, {"tests/fixtures/g/rootwalk/run.sh", "tests/fixtures/g/unrelated/run.sh"}),
        ("group-lib-is-runner-source", ["guides/z.md"], False, "subset", "doc-only:1",
         lints | {"tests/fixtures/h/uselib/run.sh"}, {"tests/fixtures/g/unrelated/run.sh"}),
        ("deleted-doc-still-doc", [f"{T}/gone.md"], False, "subset", "doc-only:1", lints, {"tests/fixtures/g/names/run.sh"}),
        # F-512 — `--name-status` 의 이동 · 삭제는 문서끼리여도 전체다 · 수정(M)만이면 이름만 준 것과 같다
        ("f512-move-selects-full", [f"R100\t{T}/a.md\t{T}/b.md"], False, "full", "move-or-delete:R", set(), set()),
        ("f512-delete-selects-full", ["D\tguides/g.md"], False, "full", "move-or-delete:D", set(), set()),
        ("f512-name-status-modify-subset", ["M\tguides/g.md"], False, "subset", "doc-only:1", lints, set()),
        ("contracts-on-doc-change", [f"{T}/a.md"], False, "subset", "doc-only:1", {"check_finding_contracts.py"}, set()),
        ("f1101-common-name-parent-segment", ["skills/s/SKILL.md"], False, "subset", "doc-only:1",
         lints | {"tests/fixtures/c/same/run.sh", "tests/fixtures/c/var/run.sh", "tests/fixtures/c/near/run.sh",
                  "tests/fixtures/c/multi/run.sh"},
         {"tests/fixtures/c/other/run.sh", "tests/fixtures/c/prose/run.sh", "tests/fixtures/c/listonly/run.sh"}),
        ("f1101-harness-doc-not-inherited", ["guides/hc.md"], False, "subset", "doc-only:1",
         lints | {"tests/fixtures/c/hcdirect/run.sh"}, {"tests/fixtures/g/harnessuse/run.sh"}),
        # F-861 — 스크립트만 바뀌면 그 self-test + 이름을 적거나(직접) 부르는 코드가 적은(한 단계) 러너. 무관 러너 · 문서 러너는 빠진다
        ("f861-script-subset", ["scripts/leaf.py"], False, "subset", "scripts:1",
         lints | {"selftest:scripts/leaf.py", "tests/fixtures/g/leafuse/run.sh", "tests/fixtures/g/leafhop/run.sh"},
         {"tests/fixtures/g/unrelated/run.sh", "tests/fixtures/g/names/run.sh", "selftest:scripts/mid.py",
          "tests/fixtures/g/harnessuse/run.sh"}),
        ("quoted-import-is-a-call", ["scripts/quotedlib.py"], False, "subset", "scripts:1",
         lints | {"selftest:scripts/quotedlib.py", "tests/fixtures/g/quoteduse/run.sh", "tests/workflows/quoteduse.js"}, {"tests/fixtures/g/unrelated/run.sh"}),
        ("f861-ring-not-deep", ["scripts/ringa.py"], False, "subset", "scripts:1",
         lints | {"selftest:scripts/ringa.py", "tests/fixtures/g/ringuse/run.sh"}, {"tests/fixtures/g/harnessuse/run.sh"}),
        ("f861-script-plus-doc", ["M\tscripts/leaf.py", f"{T}/a.md"], False, "subset", "scripts:1 docs:1",
         lints | {"selftest:scripts/leaf.py", "tests/fixtures/g/leafuse/run.sh", "tests/fixtures/g/names/run.sh"},
         {"tests/fixtures/g/unrelated/run.sh"}),
        ("f861-chain-both-ends-full", ["scripts/deeplib.py", "scripts/deeptop.py"], False, "full", "infra:scripts/deeplib.py (+1) (deep deeplib.py<-deepmid.py<-deeptop.py", set(), set()),
        ("f861-deep-chain-full", ["scripts/deeplib.py"], False, "full", "infra:scripts/deeplib.py (deep deeplib.py<-deepmid.py<-deeptop.py",
         set(), set()),
        ("f861-script-plus-infra-full", ["scripts/leaf.py", "schemas/x.json"], False, "full", "infra:", set(), set()),
        ("f1389-word-only-is-no-selftest", ["scripts/wordonly.py"], False, "full", "infra:scripts/wordonly.py (러너 · self-test 0)", set(), set()),
        ("broken-syntax-selftest-is-picked", ["scripts/brokenst.py"], False, "subset", "scripts:1", lints | {"selftest:scripts/brokenst.py"}, set()),
        ("broken-syntax-without-selftest-is-not-picked", ["scripts/brokenlib.py"], False, "full", "infra:scripts/brokenlib.py (러너 · self-test 0)", set(), set()),
        ("wiring-check-is-harness", ["scripts/check_health_wiring.py"], False, "full", "infra:scripts/check_health_wiring.py (하네스)", set(), set()),
        ("f1068-name-only-chain-not-deep", ["scripts/namelib.py"], False, "subset", "scripts:1", lints | {"selftest:scripts/namelib.py"}, set()),
        ("f1068-subprocess-chain-deep", ["scripts/sublib.py"], False, "full", "infra:scripts/sublib.py (deep sublib.py<-submid.py<-subtop.sh",
         set(), set()),
        ("f1068-importlib-chain-deep", ["scripts/imlib.py"], False, "full", "infra:scripts/imlib.py (deep imlib.py<-immid.py<-imtop.py",
         set(), set()),
        ("gr2-09-dirname-subst-chain-deep", ["scripts/dnlib.py"], False, "full", "infra:scripts/dnlib.py (deep dnlib.py<-dnmid.sh<-dntop.sh",
         set(), set()),
        ("f1106-quoted-paren-subst-chain-deep", ["scripts/qplib.py"], False, "full", "infra:scripts/qplib.py (deep qplib.py<-qpmid.sh<-qptop.sh",
         set(), set()),
        ("gr2-09-inner-subst-chain-deep", ["scripts/sslib.py"], False, "full", "infra:scripts/sslib.py (deep sslib.py<-ssmid.sh<-sstop.sh",
         set(), set()),
        ("gr2-09-shell-heredoc-python-chain-deep", ["scripts/hdlib.py"], False, "full", "infra:scripts/hdlib.py (deep hdlib.py<-hdmid.sh<-hdtop.sh",
         set(), set()),
        ("f861-harness-full", ["scripts/health_select.py"], False, "full", "infra:scripts/health_select.py (하네스)", set(), set()),
        ("f1037-guard-only-subset", ["mods/fz-guard/hooks/guard.py"], False, "subset", "guard:1",
         lints | {GUARD_CHECK, "tests/fixtures/g/guarduse/run.sh"},
         {"tests/fixtures/g/guardbase/run.sh", "tests/fixtures/g/unrelated/run.sh", "tests/fixtures/g/names/run.sh",
          "tests/fixtures/g/harnessuse/run.sh"}),
        ("f1037-guard-plus-doc-subset", ["mods/fz-guard/hooks/guard.py", f"{T}/a.md"], False, "subset", "guard:1 docs:1",
         lints | {GUARD_CHECK, "tests/fixtures/g/guarduse/run.sh", "tests/fixtures/g/names/run.sh"}, {"tests/fixtures/g/unrelated/run.sh"}),
        ("f1037-guard-plus-other-mods-full", ["mods/fz-guard/hooks/guard.py", "mods/fz-other/x.py"], False, "full",
         "unknown:mods/fz-other/x.py", set(), set()),
        ("f1037-guard-runner-fullpath-only", ["mods/fz-guard/CLAUDE.md"], False, "subset", "guard:1", lints | {GUARD_CHECK},
         {"tests/fixtures/g/rootdoc/run.sh", "tests/fixtures/g/guardbase/run.sh", "tests/fixtures/g/guarduse/run.sh"}),
    ]
    fails = []
    with tempfile.TemporaryDirectory() as d:
        root = Path(d).resolve()
        for rel, body in files.items():
            (root / rel).parent.mkdir(parents=True, exist_ok=True)
            (root / rel).write_text(body, encoding="utf-8")
        for name, paths, ship, want_mode, want_reason, must, must_not in cases:
            mode, reason, checks = decide(paths, ship, root)
            got = {c for c, _ in checks}
            bad = []
            if mode != want_mode:
                bad.append(f"mode {mode} (want {want_mode})")
            if not reason.startswith(want_reason):
                bad.append(f"reason {reason!r} (want {want_reason!r}…)")
            if mode == "full" and checks:
                bad.append("full 인데 check 줄이 있다")
            if must - got:
                bad.append(f"빠짐 {sorted(must - got)}")
            if must_not & got:
                bad.append(f"잘못 선택 {sorted(must_not & got)}")
            if bad:
                fails.append(f"{name}: " + " · ".join(bad))
            elif os.environ.get("FZ_SELFTEST_LIST"):
                print(f"  ok   {name}")
        fails += step_cells(root)
        # F-1102 — 옛 판정(이름 언급)과 지금 판정(실제 호출)의 고리 차이 전체 · 같은 판정끼리는 0
        lost, added, _, _ = edge_diff(root, lambda n, t: named_code(t))
        same = edge_diff(root, called_code)
        want = [("namemid.py", "namelib.py"), ("namemidsh.sh", "namelib.py"), ("qpmid.sh", "launcher.sh")]   # 한 이름을 둘이 부른다 — 표본이면 빠진다
        if lost != want or added or same[:2] != ([], []):
            fails.append(f"f1102-edge-diff-full-set: lost {lost[:4]} · added {added[:3]} · same {same[:2]}")
        elif os.environ.get("FZ_SELFTEST_LIST"):
            print("  ok   f1102-edge-diff-full-set")
        import contextlib
        import io
        (root / "old_none.py").write_text("def called_code(name, text):\n    return set()\n", encoding="utf-8")
        (root / "notpy.md").write_text("# x\n", encoding="utf-8")
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = edge_diff_cli(str(root / "old_none.py"), root)
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            bad = edge_diff_cli(str(root / "notpy.md"), root)
        line = next((ln for ln in buf.getvalue().splitlines() if ln.startswith("ADDED cmtcall.sh -> cmtlib.py")), "")
        if rc != 0 or not line.endswith(':: 2: python3 "$R/scripts/cmtlib.py"') or bad != 2:
            fails.append(f"f1102-edge-diff-cli: rc {rc} · {line!r} · 옛 판 아님 rc {bad}")
        elif os.environ.get("FZ_SELFTEST_LIST"):
            print("  ok   f1102-edge-diff-cli")
        # 같은 스크립트를 러너마다 다시 읽지 않는다 — 캐시가 `_read` 에서 떨어지면 cache_info 가 없다
        _read(root / "namelib.py")
        hits = getattr(_read, "cache_info", lambda: None)()
        _read(root / "namelib.py")
        if hits is None or _read.cache_info().hits != hits.hits + 1:
            fails.append("runner-source-read-once: 둘째 읽기가 캐시를 쓰지 않는다")
        elif os.environ.get("FZ_SELFTEST_LIST"):
            print("  ok   runner-source-read-once")
        # F-1318 — 버전 파일만으로 전체가 되면 출하 게이트 갈래를 가리킨다 · 다른 이유가 있거나 --ship 이면 조용하다
        global ROOT
        keep, ROOT, got = ROOT, root, {}
        try:
            for k, av in (("ver", [VERSION_FILES[0]]), ("both", ["M\t" + VERSION_FILES[0], VERSION_FILES[1], f"{T}/a.md"]),
                          ("other", [VERSION_FILES[0], "schemas/x.json"]), ("moved", ["D\t" + VERSION_FILES[0]]),
                          ("doc", [f"{T}/a.md"]), ("ship", ["--ship", VERSION_FILES[0]])):
                buf = io.StringIO()
                with contextlib.redirect_stdout(buf):
                    main(av)
                got[k] = VERSION_NOTE in buf.getvalue().splitlines()
        finally:
            ROOT = keep
        want = {"ver": True, "both": True, "other": False, "moved": False, "doc": False, "ship": False}
        if got != want:
            fails.append(f"f1318-version-files-note: {got}")
        elif os.environ.get("FZ_SELFTEST_LIST"):
            print("  ok   f1318-version-files-note")
    # F-1285 — 나와 무관한 무거운 실행 묶음만 센다. 100 은 나(점검 90 이 부른 python)
    base = "1 0 /sbin/launchd\n50 1 claude\n60 50 /bin/zsh -c cd /r && bash scripts/health-check.sh\n90 60 bash scripts/health-check.sh\n100 90 python3 scripts/health_select.py\n"
    ps_cases = {   # 더한 줄 → 기대 묶음 수
        "": 0,
        "91 90 python3 scripts/run_runners.py --jobs 4\n92 91 bash /r/tests/fixtures/a/b/run.sh\n": 0,           # 내가 부른 러너
        "70 50 python3 -B /r/scripts/gate_check.py x.md\n71 70 bash /r/tests/fixtures/a/b/run.sh\n": 1,          # 다른 게이트 — 그 아래 러너는 같은 묶음
        "70 50 /opt/Python scripts/gate_check.py x.md\n80 1 /bin/bash /q/tests/fixtures/a/b/run.sh --tree /q\n": 2,
        "70 50 vim scripts/health-check.sh\n71 50 tail -f /tmp/health-check.sh.log\n72 50 grep run_runners.py x\n": 0,   # 읽는 것은 실행이 아니다
        "70 50 bash scripts/health-check.sh --preflight\n71 50 bash scripts/health-check.sh --changed a --select-only\n": 0,
    }
    got = {k: overlaps(base + k, 100) for k in ps_cases}
    nested = overlaps("40 1 python3 scripts/gate_check.py x.md\n41 40 bash scripts/health-check.sh\n42 41 python3 h.py\n"
                      "43 40 bash tests/fixtures/a/b/run.sh\n", 42)   # 게이트가 부른 점검 — 그 게이트의 다른 실행은 같은 묶음
    if got != ps_cases or nested:
        fails.append(f"f1285-overlap-counts-unrelated-only: {[(k, v) for k, v in got.items() if v != ps_cases[k]]} · nested {nested}")
    elif os.environ.get("FZ_SELFTEST_LIST"):
        print("  ok   f1285-overlap-counts-unrelated-only")
    fails += [f"{n}: 통과 기록 셀" for n in pass_cells()]
    fails += [f"{n}: 하네스 러너 셀" for n in harness_cells()]
    total = len(cases) + len(STEP_CASES) + 6 + PASS_CELLS + HARNESS_CELLS
    for f in fails:
        print(f"  FAIL {f}")
    print(f"self-test {total - len(fails)}/{total} passed")
    return 0 if not fails else 1


def main(argv: list[str]) -> int:
    if argv[:1] == ["--self-test"]:
        return self_test()
    if argv[:1] == ["--record-pass"] and len(argv) % 2 == 0:
        opts = dict(zip(argv[2::2], argv[3::2]))
        if set(opts) <= {"--via", "--at"} and opts.get("--at", "0").isdigit():
            return record_pass(argv[1], opts.get("--via", "full"), opts.get("--at"))
    if argv[:1] == ["--plan-reuse"] and len(argv) == 4 and argv[2] == "--out":
        return plan_reuse(argv[1], argv[3])
    if argv[:1] == ["--start-notes"] and len(argv) in (2, 3) and argv[2:] in ([], ["--full"]):
        for ln in start_notes(argv[1], len(argv) == 3):
            print(ln)
        return 0
    if argv[:1] == ["--harness-skip"] and len(argv) == 2:
        print("\n".join(harness_skip(argv[1])))
        return 0
    if argv[:1] == ["--edge-diff"] and len(argv) in (2, 3):
        return edge_diff_cli(argv[1], Path(argv[2]) if len(argv) == 3 else ROOT)
    if argv[:1] in (["--record-pass"], ["--plan-reuse"], ["--edge-diff"], ["--harness-skip"], ["--start-notes"]):
        print("health-select: 사용법 — --record-pass ROOT [--via 표지] [--at 초] · --start-notes ROOT [--full] · --plan-reuse ROOT --out FILE · --edge-diff OLD.py [ROOT] · "
              "--harness-skip ROOT", file=sys.stderr)
        return 2
    ship, step, paths, i = False, False, [], 0
    while i < len(argv):
        a = argv[i]
        if a == "--":
            paths += argv[i + 1:]
            break
        if a == "--ship":
            ship = True
        elif a == "--step":
            step = True
        elif a == "--from-file":
            if i + 1 >= len(argv):
                print("health-select: --from-file 에 파일이 없다", file=sys.stderr)
                return 2
            try:
                with open(argv[i + 1], encoding="utf-8") as fh:
                    paths += [ln.strip() for ln in fh.read().splitlines() if ln.strip()]
            except OSError as e:
                print(f"health-select: --from-file 읽기 실패 — {e}", file=sys.stderr)
                return 2
            i += 1
        elif a[:1] == "-" and a != "-":
            print(f"health-select: 알 수 없는 옵션 {a} (사용법: health_select.py [--ship | --step] [--from-file FILE] [--] [PATH ...] · --self-test)",
                  file=sys.stderr)
            return 2
        else:
            paths.append(a)
        i += 1
    if not (ROOT / "guides").is_dir():
        print(f"health-select: 플러그인 루트가 아님 — {ROOT}", file=sys.stderr)
        return 2
    if ship and step:
        print("health-select: --ship 과 --step 은 함께 쓰지 않는다 — 출하는 언제나 전체다", file=sys.stderr)
        return 2
    steps, stop = [], None
    if step:
        mode, reason, checks, steps, stop = step_pick(paths, ROOT)
    else:
        mode, reason, checks = decide(paths, ship, ROOT)
    print("\n".join(step_lines(mode, reason, checks, steps, stop) + ([] if ship else version_note(paths, ROOT))))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
