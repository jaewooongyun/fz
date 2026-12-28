#!/usr/bin/env python3
"""재발 방지 lint (B6) — 고친 문서 결함이 다시 생기면 잡는다.

결함을 고치기만 하면 다시 생긴다. 등재된 결함마다 기계 검사를 하나씩 둔다.

| lint | 잡는 것 | 출처 |
|---|---|---|
| copies | `<!-- shared:NAME begin/end -->` 블록이 원문(templates/…)과 · 서로 다르다 · 짝 없는 블록 | F-046 · F-461 |
| project-rules | GPT 역할 스킬에 Project Rules 공유 블록이 없다 | F-472 |
| team-residue | 일몰된 TEAM/P2P 실행 지시(TeamCreate · SendMessage · TEAM 모드 · *-team.md)가 운영 문서에 남았다 | F-482 |
| head-declaration | 머리에서 pilot(제한 범위)이라 선언한 모듈을 여러 파일이 일반 규칙으로 인용한다 | F-484 |
| module-size | 모듈 500줄 초과는 분리 검토 **경고**(실패 아님) · SKILL.md 500줄 초과는 실패 | F-485 |
| broken-refs | "<대상>: <모듈 경로> 참조" 의 대상 이름이 그 파일에 없다(앵커 없는 산문 참조) · 워크플로 주석이나 "정본 · canonical" 자리가 이 트리에 없는 .md 이름을 든다 · 등록 표(`experiment-log.md`)에서 중단한 실험에 기록하라고 적는다 | F-474 |
| count-mismatch | "**N개 …**" 머리말 · 제목(단위 개 · 가지 · 종 · 축 등 · 우리말 수 포함) 바로 아래 표의 행 수 · 목록의 항목 수가 N 이 아니다 | F-479 |
| catalog-required | 점검 카탈로그(templates/check-catalog-*.md)가 있어야 할 경로에 없다 — Workflow 워커 · GPT 역할 스킬은 공용 블록 · light Lead 는 템플릿 Read 지시 | F-005 외 PROMPT 15 |
| audit-wiring | 워크플로 호출 지시(`Workflow({ scriptPath …`)가 적힌 스킬 · 모듈 · 가이드에 워커 심볼 도구 점검 줄(`--mcp-audit` 이 든 줄 — 직접 호출 `--direct` 줄은 세지 않는다)이 없다 · 그 지시 없이 문장으로 swarm 을 부르는 문서(`` `workflows/swarm.js` 를 … 부른다 `` · `` `workflows/swarm.js` 조각으로 돌린다 ``)에 점검 줄도 정본 절 포인터 줄(같은 줄에 '심볼 도구 점검' · '공용 읽기 전용 swarm 절')도 없다 | 점검이 호출 지시 파일 11개 중 1개에만 있었다 — 새 스킬이 빠뜨리지 않게 |
| stack-skill-channel | `## 스택 스킬` 절이 있는 스킬의 그 절에 소비 경로 낱말(`스택 스킬 요구 사항` · `스택 스킬은 Lead 판단용`)이 정확히 하나가 아니다 · 워커에게 가는 통로가 있는 스킬(구현 · 수정 · 계획 · 리뷰 · 접근 탐색)이 앞의 것이 아니다 | 스택 스킬을 Lead 만 읽고 코드를 쓰는 워커는 모르는 일을 막는다 |
| symbol-tools-block | frontmatter `tools:` 에 Serena 심볼 도구(`find_symbol` · `find_referencing_symbols` · `get_symbols_overview` · `find_implementations` · `find_declaration` — 종료 훅 점검이 세는 목록과 같은 다섯)가 있는 에이전트에 `## Symbol tools` 절(그 제목 줄부터 다음 `## ` 제목 전까지)이 정확히 하나가 아니다 · 그 절이 에이전트끼리 · `templates/agent-template.md` 와 글자가 다르다 · 그 도구가 없는 에이전트에 절이 있다 · frontmatter 가 있는데 `tools:` 줄이 없다 | 같은 절의 사본이 에이전트 13개와 템플릿에 있는데 저장소 안에서 같음을 지키는 검사가 없었다 |
| agent-names | 문서 한 문장이 워크플로(또는 그 워크플로를 쓰는 스킬)와 에이전트를 함께 말하는데 그 스크립트 · 스킬이 그 에이전트를 부르지 않는다 | F-1293 |

⛔ 미실행은 PASS 가 아니다 — 검사 대상이 0개면 그 lint 는 UNRUN 이고 전체도 PASS 가 아니다.

usage: lint_recurrence.py [--root R] [--only NAME]   ·   --self-test
출력: lint 마다 `<name>: PASS|WARN|FAIL|UNRUN …` · 끝에 `lint_recurrence: k/12 PASS`
exit: 0 전부 PASS(WARN 포함) · 1 위반 · 2 미실행 있음
"""
from __future__ import annotations

import ast
import glob
import itertools
import os
import re
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import operating_docs   # noqa: E402 — 형제 모듈(운영 문서 글롭의 한 곳)
import fz_readers   # 형제 모듈 — 머리 범위 · 코드 울타리 판독

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(SCRIPT_DIR)
TEMPLATES = {"review-core": "templates/review-shared-block.md", "project-rules": "templates/project-rules-block.md",
             "catalog-plan": "templates/check-catalog-plan.md", "catalog-review": "templates/check-catalog-review.md",
             "catalog-code": "templates/check-catalog-code.md"}
# 점검 카탈로그가 있어야 할 곳(round 3 S3) — copies 는 있는 사본이 같은지만 본다. 빠진 경로는 여기서 잡는다
CATALOG_BLOCKS = {"catalog-plan": ("gpt-skills/fz-planner/SKILL.md", "gpt-skills/fz-architect/SKILL.md"),
                  "catalog-review": ("agents/review-counter.md", "gpt-skills/fz-reviewer/SKILL.md"),
                  "catalog-code": ()}   # 구현은 Lead 가 한다 — 아래 Read 경로만 있다
CATALOG_READS = {"skills/fz-plan/SKILL.md": "templates/check-catalog-plan.md", "skills/fz-review/SKILL.md": "templates/check-catalog-review.md",
                 "skills/fz-code/SKILL.md": "templates/check-catalog-code.md"}   # Lead 가 직접 Read 한다
SHARED = re.compile(r"<!-- shared:([\w-]+) begin -->\n(.*?)<!-- shared:\1 end -->", re.S)
OPERATIVE = operating_docs.OPERATIVE
TEAM_RE = re.compile(r"TeamCreate|SendMessage|-team\.md")   # 일몰된 장치를 쓰라는 실행 지시
TEAM_OK = re.compile(r"일몰|없음|없다|부재|아니다|아님|않|미사용|불필요|독립|이력|롤백|rollback|금지|sunset|retired|대체")   # 부정 · 이력 문장은 지시가 아니다
REF_RE = re.compile(r"(?P<term>[A-Za-z가-힣][^:|`*\n]{2,40}?)\**\s*[:：]\s*`?(?P<file>(?:modules|guides)/[\w./-]+\.md)`?\s*참조")
PROPER = re.compile(r"[A-Z][A-Za-z0-9]+(?:\s+[A-Z0-9][\w.]*)*")   # 대상의 고유 이름(영문) — 한국어 이름표(상세 · 절차)는 낱말 대조 대상이 아니다
KO_NUM = dict(zip("두 세 네 다섯 여섯 일곱 여덟 아홉".split(), range(2, 10)))
KO_NUM["열"] = 10   # '열 항목 · 열 칸' 은 표의 세로줄이라 COUNT_RE 가 개 · 가지 · 종 앞에서만 받는다
# 줄 전체가 제목이거나 굵은 글씨로 시작하는 머리말에서 마지막 수를 읽는다 — 본문 중간의 수까지 읽으면 바로 아래 표 · 목록과 무관한 수가 걸린다
COUNT_HEAD = re.compile(r"^(?:#+\s+(.*)|(?:\s*[-*]\s+)?\*\*([^*\n]+)\*\*.*)$")
COUNT_RE = re.compile(r"(?<![\d.\-~가-힣A-Za-z§/])(?<!최소 )(?<!최대 )(?<!(?<![가-힣])약 )(\d+|" + "|".join(KO_NUM) + r"(?=\s?(?:개|가지|종))|" + "|".join(k for k in KO_NUM if k != "열") + r")\s?(?:개|가지|종류?|축|렌즈|항목|원칙|층|칸)"   # '단계' 는 뺀다 — '2단계 실행' 은 개수가 아니라 순서다
                      r"(?![\d+~]|\s*(?:이상|이하|이내|내외|정도|초과|미만|\+))"
                      r"(?=(?:를|을|의|은|는|이|가|로|으로|와|과|만|도|다|이다|뿐(?:이다)?)?(?![가-힣]))")   # 단위 뒤는 조사까지다 — '2 종료' · '3개월' 은 개수가 아니다
COUNT_DOCS = ("guides/*.md", "docs/*.md")   # 운영 문서에 더해 읽는다
LIST_ITEM = re.compile(r"^(\s*)(?:[-*]|\d+[.)])\s")
# 등록 표 한 행 — `| EXP-5.8-4 | §5.8 ④ … | 중단 |`. 절 번호 · 동그라미 번호 · 스킬 이름이 문서가 실험을 가리키는 꼴이다
EXP_ROW = re.compile(r"^\| (EXP-[\w.-]+) \| §(\d+\.\d+)(?: ([①-⑳]))?(?: (fz-[a-z-]+))?[^|]*\| (\S+) \|", re.M)
EXP_REF = re.compile(r"§(\d+\.\d+)(?: ?([①-⑳]))?(?: ?의)?(?: (fz-[a-z-]+))?")
EXP_ID = re.compile(r"\bEXP-[A-Za-z0-9_-]+(?:\.[A-Za-z0-9_-]+)*")   # 조사가 바로 붙어도 ID 만 읽는다
EXP_WRITE = re.compile(r"기록(?:한다|하고|하며|해|하라)|적는다|적어|적고|남긴다|남기고|누적한다|누적하고|append|sink|gated by")   # 결과를 쌓으라는 말
EXP_TOPIC = re.compile(r"기록|측정|수집|누적|관찰|로그")   # 이름만 든 꼴(`지표 기록: …`) — 읽으라는 말이 함께 없을 때만 지시다
EXP_READ = re.compile(r"(?<![가-힣])본다|참고한다|참조한다|읽는다")
EXP_NOT = re.compile(r"(?:(?:기록|관측|행)(?:을|은|는) (?:더는? )?)?(?:붙이|기록하|적|남기|누적하|쌓)지 않\S*|(?:§\d+\.\d+(?: [①-⑳])? (?:\S+ )?)?기록을 대체\S*")   # 하지 말라는 구절 · 대체된 절 — 줄을 면제하지 않고 이 구절만 뺀다(같은 줄에 지시가 있을 수 있다)
EXP_PAST = re.compile(r"과거 데이터|이력이다|이력으로|중단(?:된|한) (?:실험|절|표|행|항목)|중단(?:됐|했)")   # 끝난 실험을 설명하는 문장 — '실패면 중단한다' · '중단된 세션' 은 다른 일이다
CITED = re.compile(r"\[(?:verified|외부|미검증)[^\]]*\]")   # 출처 표기 — 근거를 든 것이지 기록하라는 말이 아니다
JS_COMMENT = re.compile(r"(?:^|\s)//(.*)")
BARE_JS = re.compile(r"(?<![\w/.\-{}$*])([a-z][\w-]+\.md)\b", re.A)   # 워크플로 주석의 맨 파일 이름 — 경계는 ASCII 로 본다(한글 조사도 \w 다)
BARE_CANON = re.compile(r"(?:정본|canonical)[^|`\n]{0,12}`?(?<![\w/.\-{}$*>])([a-z][\w-]+\.md)\b|(?<![\w/.\-{}$*>])([a-z][\w-]+\.md)`?\s?(?:이|가|은|는) 정본", re.A)   # 문서가 정본이라고 든 맨 파일 이름(두 어순)
ARTIFACT_DOC, ARTIFACT_ROW = "modules/context-artifacts.md", re.compile(r"^[│ ]*[├└]── ([\w-]+\.md)\b", re.M)   # 작업 폴더 산출물 — 이 트리에 없는 것이 정상이다. 이름은 정본 문서의 폴더 그림에서 읽는다
WORK_FILES = {"review-surface.md", "plan-light.md", "requirement.md", "intent-context.md", "review-perspective.md"}   # 그 그림에 없는 산출물
VERSIONED = re.compile(r"(?:plan-v|step-)\d+\.md")   # 차례가 붙는 산출물
WF_CALL = re.compile(r"Workflow\(\{ *scriptPath")   # 워크플로 호출 지시 — 이 꼴이 적힌 문서는 반환 뒤 심볼 도구 점검 줄을 함께 둔다
SWARM_PROSE = re.compile(r"`workflows/swarm\.js` (?:를[^\n]*?부른다|조각으로 돌린다)")   # 문장 swarm 호출 — 호출 줄은 정본 절에 두고 소비 문서는 문장으로 부른다
SWARM_POINTER = ("심볼 도구 점검", "공용 읽기 전용 swarm 절")   # 정본 절 포인터 줄 — 두 낱말이 한 줄에 있으면 반환 뒤 점검을 정본 절의 줄에 맡긴 것이다
WIRING_DOCS = ("skills/*/SKILL.md", operating_docs.SKILL_REFS, operating_docs.MODULES, "guides/*.md")
STACK_HEAD = re.compile(r"^## 스택 스킬.*$", re.M)
STACK_WORKER, STACK_LEAD = "스택 스킬 요구 사항", "스택 스킬은 Lead 판단용"   # 소비 경로 두 낱말 — 워커 전달 · Lead 판단용
STACK_WORKER_SKILLS = ("fz-code", "fz-discover", "fz-fix", "fz-plan", "fz-review")   # 워커에게 가는 기존 통로(Step 맥락 · 알려진 제약 · 의도 맥락)가 있는 스킬
SYMBOL_HEAD = "## Symbol tools"   # 심볼 도구 공통 절의 제목 줄 머리 — 절은 이 줄부터 다음 `## ` 제목 전까지다
SYMBOL_TOOLS = ("find_symbol", "find_referencing_symbols", "get_symbols_overview", "find_implementations", "find_declaration")   # 종료 훅 점검의 `SYMBOL_READ_TOOLS`(scripts/fz_wf_metrics.py)와 같은 다섯 — 자체 시험이 대조한다
SYMBOL_TOOL_RE = re.compile(r"(?:(?<![\w-])|(?<=__))(?:" + "|".join(SYMBOL_TOOLS) + r")(?![\w-])")   # 맨 이름 · 서버 접두(`…__find_symbol`)
AGENT_TEMPLATE = "templates/agent-template.md"


def _read(p):
    return open(p, encoding="utf-8", errors="replace").read()


def _files(root, globs):
    return sorted({p for g in globs for p in glob.glob(os.path.join(root, g), recursive=True) if os.path.isfile(p)})


def lint_copies(root):
    v, groups = [], {}
    for p in _files(root, ("agents/*.md", "skills/**/*.md", "gpt-skills/**/*.md", operating_docs.MODULES)):
        for m in SHARED.finditer(_read(p)):
            groups.setdefault(m.group(1), []).append((os.path.relpath(p, root), m.group(2)))
    if not groups:
        return None, "shared 블록 0개"
    for name, occ in sorted(groups.items()):
        tpl = TEMPLATES.get(name)
        if tpl:
            tp = os.path.join(root, tpl)
            if not os.path.isfile(tp):
                v.append(f"{name}: 원문 {tpl} 없음")
                continue
            want = _read(tp)
            v += [f"{name}: {rel} 의 블록이 원문 {tpl} 과 다르다" for rel, body in occ if body != want]
        else:
            if len(occ) < 2:
                v.append(f"{name}: 짝 없는 공유 블록 — {occ[0][0]} 하나뿐")
            v += [f"{name}: {rel} 의 블록이 {occ[0][0]} 과 다르다" for rel, body in occ[1:] if body != occ[0][1]]
    return v, f"블록 이름 {len(groups)}개 · 사본 {sum(len(o) for o in groups.values())}개"


def lint_project_rules(root):
    skills = _files(root, ("gpt-skills/*/SKILL.md",))
    if not skills:
        return None, "GPT 역할 스킬 0개"
    v = [f"{os.path.relpath(p, root)}: shared:project-rules 블록 없음" for p in skills
         if not any(m.group(1) == "project-rules" for m in SHARED.finditer(_read(p)))]
    return v, f"GPT 역할 스킬 {len(skills)}개"


def lint_team_residue(root):
    files = _files(root, OPERATIVE)
    if not files:
        return None, "운영 문서 0개"
    v = []
    for p in files:
        for i, line in enumerate(_read(p).split("\n"), 1):
            if TEAM_RE.search(line) and not TEAM_OK.search(line):
                v.append(f"{os.path.relpath(p, root)}:{i}: 일몰된 TEAM/P2P 지시 — {line.strip()[:80]}")
    return v, f"운영 문서 {len(files)}개"


def lint_head_declaration(root):
    mods = _files(root, (operating_docs.MODULES,))
    if not mods:
        return None, "모듈 0개"
    every = _files(root, ("agents/*.md", "skills/**/*.md", operating_docs.MODULES, "CLAUDE.md"))
    texts = {p: _read(p) for p in every}
    v = []
    for p in mods:
        head = "\n".join(_read(p).split("\n")[:12])
        if not re.search(r"\bpilot\b|Pilot|파일럿", head):
            continue
        rel = os.path.relpath(p, root)
        users = [q for q, t in texts.items() if q != p and rel in t]
        if len(users) > 3:
            v.append(f"{rel}: 머리에서 pilot(제한 범위)이라 선언했는데 {len(users)}개 파일이 인용한다 — 범위 선언을 실제에 맞춘다")
    return v, f"모듈 {len(mods)}개"


def lint_module_size(root):
    mods, skills = _files(root, (operating_docs.MODULES,)), _files(root, ("skills/*/SKILL.md",))
    if not mods and not skills:
        return None, "대상 0개"
    warn = [f"{os.path.relpath(p, root)}: {len(_read(p).splitlines())}줄 > 500 — 분리 검토(경고)" for p in mods
            if len(_read(p).splitlines()) > 500]
    fail = [f"{os.path.relpath(p, root)}: {len(_read(p).splitlines())}줄 > 500 — SKILL 상한 초과" for p in skills
            if len(_read(p).splitlines()) > 500]
    return fail, f"모듈 {len(mods)} · SKILL {len(skills)}" + (f" · 경고 {len(warn)}: " + "; ".join(warn[:3]) if warn else "")


def _stopped_refs(line, rows):
    """한 줄이 가리키는 실험이 등록 표에서 전부 중단이면 그 표기들. 절 하나에 진행 중인 행이 섞이면 어느 행인지 모르므로 넘긴다."""
    line = EXP_NOT.sub(" ", CITED.sub(" ", line))
    if (EXP_PAST.search(line) and not EXP_WRITE.search(line)) or not (EXP_WRITE.search(line) or (EXP_TOPIC.search(line) and not EXP_READ.search(line))):
        return []
    out = [x for x in EXP_ID.findall(line) if any(r[0] == x and r[4] == "중단" for r in rows)]
    for m in EXP_REF.finditer(line):
        num, circle, skill = m.groups()
        if not circle and "experiment-log" not in line:
            continue   # 다른 문서의 절 번호다
        near = [r for r in rows if r[1] == num and (not circle or r[2] == circle)]
        cand = [r[4] for r in near if not skill or r[3] == skill or not any(x[3] for x in near)]   # 스킬로 나뉘지 않은 절이면 뒤에 붙은 스킬 이름은 실험을 고르지 않는다
        if cand and set(cand) == {"중단"}:
            out.append(m.group(0))
    return out


def lint_broken_refs(root):
    files = _files(root, OPERATIVE)
    if not files:
        return None, "운영 문서 0개"
    v, n = [], 0
    log = os.path.join(root, "experiment-log.md")
    rows = EXP_ROW.findall(_read(log)) if os.path.isfile(log) else []
    if os.path.isfile(log) and not rows:
        v.append("experiment-log.md: 등록 표를 읽지 못했다 — 중단한 실험을 가리는지 판정할 수 없다")
    names = {os.path.basename(p) for p in _files(root, ("**/*.md",)) if not os.path.relpath(p, root).startswith("tests" + os.sep)} | WORK_FILES   # 시험 자료의 같은 이름은 문서가 아니다
    doc = os.path.join(root, ARTIFACT_DOC)
    names |= set(ARTIFACT_ROW.findall(_read(doc))) if os.path.isfile(doc) else set()
    for p in files + _files(root, ("workflows/*.js",)):
        for i, line in enumerate(_read(p).split("\n"), 1):
            at = f"{os.path.relpath(p, root)}:{i}"
            note = JS_COMMENT.search(line) if p.endswith(".js") else None   # 코드의 문자열(산출물 이름 등)은 문서 참조가 아니다
            bare = [a or b for a, b in BARE_CANON.findall(line)] if not p.endswith(".js") else BARE_JS.findall(note.group(1)) if note else []
            v += [f"{at}: 이 트리에 없는 파일 이름 {x}" for x in bare if x not in names and not VERSIONED.fullmatch(x)]
            v += [f"{at}: 중단한 실험 {x} 에 기록하라고 적는다(등록 표 experiment-log.md)" for x in _stopped_refs(line, rows)]
    for p in files:
        for i, line in enumerate(_read(p).split("\n"), 1):
            for m in REF_RE.finditer(line):
                n += 1
                target = os.path.join(root, m.group("file"))
                names = PROPER.findall(m.group("term"))
                if not os.path.isfile(target):
                    v.append(f"{os.path.relpath(p, root)}:{i}: 참조 대상 {m.group('file')} 없음")
                    continue
                body = _read(target)
                missing = [x for x in names if x not in body]
                if missing:
                    v.append(f"{os.path.relpath(p, root)}:{i}: '{missing[0]}' 이 {m.group('file')} 에 없다 — 앵커 없는 산문 참조")
    return v, f"산문 참조 {n}건 · 실험 등록 {len(rows)}행"


def _block_size(lines, i):
    """i 뒤 세 줄 안(다음 제목 전)에서 시작하는 표의 행 수 · 바로 이어진 목록의 최상위 항목 수 → (이름, 수). 둘 다 아니면 None.
    표는 앞에 설명 줄이 끼어도 본다. 글머리표 안의 머리말은 표만 본다 — 딸린 목록은 항목이 아니라 설명일 수 있다."""
    own = LIST_ITEM.match(lines[i])
    def other(q):   # 다음 제목 · 다음 굵은 머리말 · 형제 글머리표 — 그 뒤의 표는 남의 것이다
        m = LIST_ITEM.match(q)
        return q.startswith(("#", "**")) or bool(own and m and len(m.group(1)) <= len(own.group(1)))
    near = list(itertools.takewhile(lambda k: not other(lines[k]), range(i + 1, min(i + 4, len(lines)))))
    j = next((k for k in near if lines[k].lstrip().startswith("|")), None)
    if j is None and lines[i].startswith(("#", "**")):
        j = next((k for k in near if lines[k].strip()), None)
    if j is None:
        return None
    if lines[j].lstrip().startswith("|"):
        if j + 1 >= len(lines) or not re.match(r"^\s*\|[\s:|-]+\|\s*$", lines[j + 1]):
            return None
        end = next((k for k in range(j + 2, len(lines)) if not lines[k].lstrip().startswith("|")), len(lines))
        return "표", end - j - 2
    first = LIST_ITEM.match(lines[j])
    if not first:
        return None
    n, blank = 0, False
    for q in lines[j:]:
        m = LIST_ITEM.match(q)
        if m and len(m.group(1)) == len(first.group(1)):
            n += 1
        elif q.startswith(("#", "**")) or (blank and q.strip() and len(q) - len(q.lstrip()) <= len(first.group(1))):
            break   # 목록 밖의 본문 · 다음 머리말 — 빈 줄 없이 이어진 보통 줄은 앞 항목의 계속이다
        blank = not q.strip()
    return "목록", n


def lint_count_mismatch(root):
    files = _files(root, OPERATIVE + COUNT_DOCS)
    if not files:
        return None, "운영 문서 0개"
    v, n = [], 0
    for p in files:
        lines = fz_readers.outside_fences(_read(p)).split("\n")   # 울타리 안은 빈 줄이다
        for i, line in enumerate(lines):
            head = COUNT_HEAD.match(line)
            m = (list(COUNT_RE.finditer(head.group(1) or head.group(2))) or [None])[-1] if head else None
            if not m:
                continue
            block = _block_size(lines, i)
            if block is None:
                continue
            n += 1
            want = KO_NUM.get(m.group(1)) or int(m.group(1))
            if block[1] != want:
                v.append(f"{os.path.relpath(p, root)}:{i + 1}: '{line.strip()[:60]}' 인데 {block[0]} 항목은 {block[1]}개")
    return v, f"개수 머리말 {n}건"


def lint_catalog_required(root):
    if not any(os.path.isfile(os.path.join(root, TEMPLATES[n])) for n in CATALOG_BLOCKS):
        return None, "점검 카탈로그 템플릿 0개"
    v = [f"{n}: 원문 {TEMPLATES[n]} 없음" for n in CATALOG_BLOCKS if not os.path.isfile(os.path.join(root, TEMPLATES[n]))]
    for name, paths in CATALOG_BLOCKS.items():
        for rel in paths:
            p = os.path.join(root, rel)
            if not os.path.isfile(p) or not any(m.group(1) == name for m in SHARED.finditer(_read(p))):
                v.append(f"{rel}: shared:{name} 블록 없음 — 이 경로의 워커가 카탈로그를 받지 못한다")
    for rel, tpl in CATALOG_READS.items():
        p = os.path.join(root, rel)
        if not os.path.isfile(p) or tpl not in _read(p):
            v.append(f"{rel}: {tpl} Read 지시 없음 — Lead 가 카탈로그를 받지 못한다")
    return v, f"블록 경로 {sum(len(x) for x in CATALOG_BLOCKS.values())} · Read 경로 {len(CATALOG_READS)}"


def lint_audit_wiring(root):
    """워크플로를 부르는 문서마다 반환 뒤 심볼 도구 점검 줄이 있는가 — 직접 호출(`--direct`) 줄은 워크플로 점검이 아니라 세지 않는다.
    호출 지시 없이 문장으로 swarm 을 부르는 문서(`SWARM_PROSE`)는 점검 줄 또는 정본 절 포인터 줄(`SWARM_POINTER` 두 낱말이 한 줄에)을 둔다."""
    docs = _files(root, WIRING_DOCS)
    files = [p for p in docs if WF_CALL.search(_read(p))]
    prose = [p for p in docs if p not in files and SWARM_PROSE.search(_read(p))]
    if not files and not prose:
        return None, "워크플로 호출 지시 · 문장 swarm 호출이 있는 문서 0개"
    v = [f"{os.path.relpath(p, root)}: 워크플로를 부르는데 심볼 도구 점검 줄(`--mcp-audit`)이 없다 — 명령 꼴은 modules/tool-status.md"
         for p in files if not any("--mcp-audit" in ln and "--direct" not in ln for ln in _read(p).split("\n"))]
    v += [f"{os.path.relpath(p, root)}: 문장으로 swarm 을 부르는데 심볼 도구 점검 줄(`--mcp-audit`)도 정본 절 포인터 줄(한 줄에 "
          f"'{SWARM_POINTER[0]}' · '{SWARM_POINTER[1]}')도 없다 — 정본 절은 modules/workflow-contract.md"
          for p in prose if not any(("--mcp-audit" in ln and "--direct" not in ln) or all(w in ln for w in SWARM_POINTER)
                                    for ln in _read(p).split("\n"))]
    return v, f"워크플로 호출 문서 {len(files)}개 · 문장 swarm 호출 문서 {len(prose)}개"


def lint_stack_skill_channel(root):
    """`## 스택 스킬` 절(다음 `## ` 제목 전까지)에 소비 경로 낱말이 정확히 하나 · 워커 통로가 있는 스킬은 워커 전달이어야 한다."""
    skills = [p for p in _files(root, ("skills/*/SKILL.md",)) if STACK_HEAD.search(_read(p))]
    if not skills:
        return None, "`## 스택 스킬` 절이 있는 스킬 0개"
    v = []
    for p in skills:
        t = _read(p)
        m = STACK_HEAD.search(t)
        nxt = re.search(r"^## ", t[m.end():], re.M)
        sec = t[m.end():m.end() + nxt.start()] if nxt else t[m.end():]
        has = [w for w in (STACK_WORKER, STACK_LEAD) if w in sec]
        rel, name = os.path.relpath(p, root), os.path.basename(os.path.dirname(p))
        if len(has) != 1:
            v.append(f"{rel}: 스택 스킬 절의 소비 경로 낱말이 {len(has)}개다 — `{STACK_WORKER}` 또는 `{STACK_LEAD}` 가운데 하나만 적는다")
        elif name in STACK_WORKER_SKILLS and has[0] != STACK_WORKER:
            v.append(f"{rel}: 워커에게 가는 통로가 있는 스킬인데 `{STACK_LEAD}` 다 — `{STACK_WORKER}` 를 그 통로에 싣는다")
    return v, f"스택 스킬 절 {len(skills)}개"


def _symbol_sections(text):
    """`## Symbol tools` 로 시작하는 줄부터 다음 `## ` 제목 줄 전까지의 절 목록(끝 빈 줄은 뺀다)."""
    lines, out = text.split("\n"), []
    for i, ln in enumerate(lines):
        if ln.startswith(SYMBOL_HEAD):
            j = next((k for k in range(i + 1, len(lines)) if lines[k].startswith("## ")), len(lines))
            out.append("\n".join(lines[i:j]).rstrip())
    return out


def _agent_tools(text):
    """frontmatter `tools:` 값(같은 줄 · 아래 `- 항목` 줄) — 주석 줄은 보지 않는다. frontmatter 가 없으면 빈 문자열 ·
    frontmatter 는 있는데 `tools:` 줄이 없으면 None(본문의 `tools:` 줄은 선언이 아니다). 머리 범위 = 공용 판독 fz_readers
    (닫는 줄은 열 0 의 `---` · 닫히지 않은 머리는 머리가 아니다)."""
    close = fz_readers.frontmatter_close(text)
    if close is None:
        return ""
    lines = text[:close[0]].split("\n")
    end = len(lines)
    vals = []
    for i in range(1, end):
        if lines[i].startswith("tools:"):
            vals.append(lines[i][len("tools:"):])
            vals += [x for x in lines[i + 1:end] if x.lstrip().startswith("- ")]
    return " ".join(vals) if vals else None


def lint_symbol_tools_block(root):
    """심볼 도구를 선언한 에이전트마다 `## Symbol tools` 절이 하나 · 그 글자가 서로 · 템플릿과 같다 · 선언하지 않은 에이전트엔 절이 없다 ·
    frontmatter 가 있으면 `tools:` 줄이 있다(종료 훅 훑기는 그 줄만 읽는다 — 줄이 없는 정의는 조용히 빠진다)."""
    agents = _files(root, ("agents/*.md",))
    if not agents:
        return None, "에이전트 0개"
    v, holders = [], {}
    for p in agents:
        t, rel = _read(p), os.path.relpath(p, root)
        secs, tools = _symbol_sections(t), _agent_tools(t)
        if tools is None:
            v.append(f"{rel}: frontmatter 에 `tools:` 줄이 없다 — 종료 훅 훑기는 이 줄로 심볼 도구 보유를 가른다(도구가 없으면 빈 `tools:` 를 둔다)")
        if SYMBOL_TOOL_RE.search(tools or ""):
            if len(secs) != 1:
                v.append(f"{rel}: 심볼 도구를 선언했는데 `{SYMBOL_HEAD}` 절이 {len(secs)}개다 — 정확히 하나를 둔다")
            else:
                holders[rel] = secs[0]
        elif secs:
            v.append(f"{rel}: 심볼 도구를 선언하지 않았는데 `{SYMBOL_HEAD}` 절이 있다 — 절을 빼거나 `tools:` 에 도구를 둔다")
    if not holders and not v:
        return None, "심볼 도구를 선언한 에이전트 0개"
    tp = os.path.join(root, AGENT_TEMPLATE)
    tsecs = _symbol_sections(_read(tp)) if os.path.isfile(tp) else []
    tsec = tsecs[0] if len(tsecs) == 1 else None
    if tsec is None:
        v.append(f"{AGENT_TEMPLATE}: `{SYMBOL_HEAD}` 절이 {len(tsecs)}개다 — 원문 절을 정확히 하나 둔다")
    # 기준 글자 = 에이전트 사본의 다수 — 같은 수면 템플릿 글자가 이긴다. 다른 쪽(에이전트 · 템플릿)을 이름으로 낸다
    votes = {}
    for sec in holders.values():
        votes[sec] = votes.get(sec, 0) + 1
    ref = max(votes, key=lambda x: (votes[x], x == tsec)) if votes else tsec
    v += [f"{rel}: `{SYMBOL_HEAD}` 절이 다른 사본과 글자가 다르다" for rel, sec in holders.items() if sec != ref]
    if tsec is not None and ref is not None and tsec != ref:
        v.append(f"{AGENT_TEMPLATE}: `{SYMBOL_HEAD}` 절이 에이전트 사본과 글자가 다르다")
    return v, f"심볼 도구 선언 에이전트 {len(holders)}개 · 템플릿 절 {len(tsecs)}개"


AGENT_DOCS = ("agents/*.md", operating_docs.MODULES, "guides/*.md", "docs/*.md", "skills/**/*.md", "CLAUDE.md", "README.md")


def lint_agent_names(root):
    """문장이 든 에이전트 이름을 그 문장의 워크플로 · 스킬이 실제로 부르는 이름(`fz:<이름>`)과 대조한다. `… 와 같은` 은 비교라 부른다는 말이 아니다."""
    stem = lambda p: os.path.splitext(os.path.basename(p))[0]   # noqa: E731
    agents = {stem(p) for p in _files(root, ("agents/*.md",))}
    named = lambda text: set(re.findall(r"fz:([a-z-]+)", text)) & agents   # noqa: E731
    calls = {stem(p): named(_read(p)) for p in _files(root, ("workflows/*.js",))}
    if not agents or not calls:
        return None, "에이전트 · 워크플로 0개"
    who = {re.compile(rf"(?<![\w-]){re.escape(w)}(?:\.js|`?\s*워크플로)"): (w, a) for w, a in calls.items()}
    for p in _files(root, ("skills/fz-*/SKILL.md",)):   # `fz` 스킬 이름은 `fz:<에이전트>` 접두사와 겹쳐 뺀다
        t, name = _read(p), os.path.basename(os.path.dirname(p))
        used = named(t).union(*[calls.get(w, set()) for w in re.findall(r"workflows/([\w-]+)\.js", t)])
        who[re.compile(rf"(?<![\w:-]){re.escape(name)}(?![\w-])")] = (name, used)
    v = []
    for p in _files(root, AGENT_DOCS):
        for n, ln in fz_readers.unfenced_lines(_read(p)):
            for sent in re.split(r"(?<=다)\.\s", ln):
                hit = [x for r, x in who.items() if r.search(sent)]
                said = {a for a in agents if re.search(rf"(?<![\w-]){re.escape(a)}(?![\w-])(?!`?\s*[와과] 같은)", sent)}
                said -= {a for a in said if re.search(rf"(?<![\w-]){re.escape(a)}(?![\w-])(?:(?!부르(?!지)|부른|불러).)*?부르지\s*(?:않|말)", sent)}   # 부르지 않는다고 말한 이름만 뺀다
                wrong = said - set().union(*[a for _, a in hit]) if hit else set()
                if wrong:
                    v.append(f"{os.path.relpath(p, root)}:{n}: {' · '.join(sorted(wrong))} — {' · '.join(sorted(w for w, _ in hit))} 이(가) 부르지 않는 에이전트다")
    return v, f"에이전트 {len(agents)} · 워크플로 {len(calls)}"


FUNCS = {"copies": lint_copies, "project-rules": lint_project_rules, "team-residue": lint_team_residue,
         "head-declaration": lint_head_declaration, "module-size": lint_module_size, "broken-refs": lint_broken_refs,
         "count-mismatch": lint_count_mismatch, "catalog-required": lint_catalog_required, "audit-wiring": lint_audit_wiring,
         "stack-skill-channel": lint_stack_skill_channel, "symbol-tools-block": lint_symbol_tools_block,
         "agent-names": lint_agent_names}
LINTS = tuple(FUNCS)


def run(root, only=None):
    if only and only not in FUNCS:      # 오타도 미실행이다 — 0/0 PASS 로 끝나지 않게
        return {only: ("UNRUN", [], f"모르는 lint 이름 — {' · '.join(LINTS)} 중 하나")}
    results = {}
    for name in LINTS:
        if only and name != only:
            continue
        v, note = FUNCS[name](root)
        state = "UNRUN" if v is None else ("FAIL" if v else ("WARN" if "경고" in note else "PASS"))
        results[name] = (state, v or [], note)
    return results


def _mk(d, files):
    for rel, text in files.items():
        p = os.path.join(d, rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        open(p, "w", encoding="utf-8").write(text)


def self_test():
    cases, fails = [], []

    def case(name, ok, why=""):
        cases.append(f"{name}: {'PASS' if ok else 'FAIL'}" + ("" if ok else f" {why}"))
        if not ok:
            fails.append(name)

    blk = lambda n, b: f"x\n<!-- shared:{n} begin -->\n{b}<!-- shared:{n} end -->\n"
    mod = "modules" + "/"          # 합성 경로 — 조립해 둬야 계약 lint #6 이 실제 참조로 읽지 않는다
    ref_m = "`" + mod + "m.md` 참조"
    wf_call = "3. **Workflow 호출**: `Workflow(" + "{ scriptPath: '{WORK_DIR}/w.js', args })`\n"   # 조립 — 저장소의 호출 지시 집계에 섞이지 않게
    audit = "4. **심볼 도구 점검**: `python3 \"${FZ_PLUGIN_ROOT}/scripts/fz_wf_metrics.py\" --mcp-audit --wf {runId 폴더명}`\n"
    direct = "5. 직접 호출: `fz_wf_metrics.py --mcp-audit --direct --only-agent fz:review-correctness`\n"
    swarm = "`workflows/" + "swarm.js`"   # 조립 — 저장소의 문장 swarm 호출 집계에 섞이지 않게
    pointer = "반환 뒤 심볼 도구 점검은 `modules/workflow-contract.md` 공용 읽기 전용 swarm 절 그대로\n"
    sym = (SYMBOL_HEAD + " — use them whenever they are in your tool list\n\n"
           "If a symbol tool is in your tool list, call it before Grep.\n- `find_symbol` — where a named function is defined.\n\n")
    sym_agent = lambda tools, body: f"---\nname: a\ntools: Read, Grep, {tools}\n---\n\n## Role\n\nr\n\n{body}## Return\n\nx\n"
    clean = {
        "templates/project-rules-block.md": "rules\n", "templates/review-shared-block.md": "core\n",
        "gpt-skills/a/SKILL.md": blk("project-rules", "rules\n"), "agents/x.md": blk("pair", "p\n"), "agents/y.md": blk("pair", "p\n"),
        "skills/s/SKILL.md": blk("review-core", "core\n") + "**2개 렌즈**\n\n| a | b |\n|---|---|\n| 1 | 2 |\n| 3 | 4 |\n",
        mod + "m.md": "# m\n일반 모듈\nFinal Report 형식\n", mod + "u.md": "2. **Final Report 생성**: " + ref_m + "\n> 상세 원칙: " + ref_m + "\nTeamCreate 는 일몰됐다\n",
        "skills/w/SKILL.md": wf_call + audit + direct,
        "skills/p/SKILL.md": "- 검증자 — " + swarm + " 를 `agentType: 'fz:review-counter'` 로 부른다 · " + pointer,   # 문장 호출 두 꼴(이 줄 · 아래 줄) + 포인터 두 낱말
        mod + "q.md": "항목 대조를 " + swarm + " 조각으로 돌린다 · " + pointer,
        "guides/n.md": "#### 공용 — " + swarm + " (정본 호출 사이트)\n",   # 동사 없는 언급은 호출 지점이 아니다
        "docs/o.md": swarm + " 를 부른다\n",   # 범위(스킬 · 모듈 · 가이드) 밖
        "skills/fz-fix/SKILL.md": f"# f\n## 스택 스킬 (있으면 쓴다)\n{STACK_WORKER} 를 Step 맥락에 싣는다\n## 다음 절\n{STACK_LEAD}\n",   # 절 밖의 낱말은 세지 않는다
        "skills/fz-search/SKILL.md": f"## 스택 스킬 (있으면 쓴다)\n{STACK_LEAD} — 워커에게 넘기지 않는다\n",
        "agents/sym-a.md": sym_agent("mcp__plugin_fz_serena__find_symbol", sym),
        "agents/sym-b.md": sym_agent("mcp__plugin_fz_serena__get_symbols_overview", sym),
        "agents/sym-c.md": sym_agent("mcp__plugin_fz_serena__find_implementations", sym),   # 다섯 가운데 뒤의 두 이름만 선언해도 절을 싣는다
        "workflows/pair.js": "agent({ agentType: 'fz:sym-a' })\n",   # 한 줄에 둘 — 부르는 짝 · 비교(`와 같은`) · 스킬이 직접 부르는 짝은 어긋남이 아니다
        mod + "names.md": "`pair.js` 는 `sym-a` 를 부른다\n`pair.js` 의 `sym-a` 는 sym-b 와 같은 본문이다. `sym-c` 는 따로 부른다\n`pair.js` 는 `sym-c` 를 부르지 않는다\n`pair.js` 는 `sym-b` 와 `sym-c` 를 부르지 않고 `sym-a` 를 부른다\nfz-direct 는 `sym-c` 를 부른다\n",
        "skills/fz-direct/SKILL.md": "fz:sym-c 를 직접 부른다\n",
        AGENT_TEMPLATE: "# t\n\n```markdown\n## 도구 전략\n\n" + sym + "## 핵심 역할\n```\n",
    }
    for n, paths in CATALOG_BLOCKS.items():          # 카탈로그 원문 · 블록 배치 · Lead Read 지시(합성)
        clean[TEMPLATES[n]] = f"| {n} |\n"
        for rel in paths:
            base = blk("project-rules", "rules\n") if rel.startswith("gpt-skills/") else ""   # GPT 스킬은 project-rules lint 도 받는다
            clean[rel] = clean.get(rel, base) + blk(n, f"| {n} |\n")
    for rel, tpl in CATALOG_READS.items():
        clean[rel] = f"Lead: {tpl} 를 Read 한다\n"
    seeded = {
        "copies": {"agents/y.md": blk("pair", "DIFFERENT\n")},
        "project-rules": {"gpt-skills/b/SKILL.md": "no block\n"},
        "team-residue": {"modules/t.md": "TeamCreate 로 팀을 만든다\n"},
        "head-declaration": {"modules/p.md": "# p\n> Pilot — Transformation Spec 경로 전용\n",
                             **{f"skills/u{k}/SKILL.md": "see modules/p.md\n" for k in range(4)}},
        "module-size": {"skills/big/SKILL.md": "x\n" * 501},
        "broken-refs": {mod + "r.md": "2. **Missing Section 생성**: " + ref_m + "\n"},
        "count-mismatch": {"skills/c/SKILL.md": "**3개 렌즈**\n\n| a | b |\n|---|---|\n| 1 | 2 |\n"},
        "catalog-required": {"gpt-skills/fz-reviewer/SKILL.md": "블록 없음\n"},
        "audit-wiring": {"guides/g.md": wf_call + direct},   # 직접 호출 줄만 있다 — 워크플로 점검 줄로 세지 않는다
        "stack-skill-channel": {"skills/fz-plan/SKILL.md": "## 스택 스킬\n부른 뒤 Lead 가 읽는다\n"},   # 둘 다 없음
        "agent-names": {mod + "names.md": "`work" "flows/pair.js` 의 렌즈는 `sym-b` 다\n"},
        "symbol-tools-block": {"agents/sym-b.md": sym_agent("mcp__plugin_fz_serena__get_symbols_overview", sym.replace("before Grep", "after Grep"))},
    }
    # stack-skill-channel 의 나머지 꼴 — 절에 두 낱말이 다 있음 · 워커 통로가 있는 스킬인데 Lead 판단용(절 밖의 낱말은 세지 않는다 ·
    #   접근 탐색도 알려진 제약 인자로 워커에게 간다)
    stack_more = {"both": {"skills/fz-review/SKILL.md": f"## 스택 스킬\n{STACK_WORKER} · {STACK_LEAD}\n"},
                  "lead-on-worker-skill": {"skills/fz-fix/SKILL.md": f"## 스택 스킬\n{STACK_LEAD}\n## 다른 절\n{STACK_WORKER}\n"},
                  "lead-on-discover": {"skills/fz-discover/SKILL.md": f"## 스택 스킬\n{STACK_LEAD}\n"}}
    # audit-wiring 의 문장 swarm 호출 꼴 — 포인터 없음 · 직접 호출 줄만 · 포인터 낱말 하나만. 셀마다 그 파일 이름이 위반 줄에 있어야 한다
    audit_more = {"prose-swarm": ("skills/p/SKILL.md", {"skills/p/SKILL.md": "- 검증자 — " + swarm + " 를 `agentType: 'fz:review-counter'` 로 부른다\n"}),
                  "prose-swarm-direct-only": (mod + "q.md", {mod + "q.md": "항목 대조를 " + swarm + " 조각으로 돌린다\n" + direct}),
                  "prose-swarm-pointer-half": ("guides/h.md", {"guides/h.md": swarm + " 를 부른다 — 호출은 `modules/workflow-contract.md` 공용 읽기 전용 swarm 절 그대로\n"})}
    # symbol-tools-block 의 실패 꼴 — 절 없음 · 절 둘 · 에이전트끼리 다름 · 템플릿과 다름 · 도구 없는 에이전트에 절 · 뒤의 두 이름만 선언하고 절 없음 ·
    #   frontmatter 에 `tools:` 줄 없음(본문의 `tools:` 줄은 선언이 아니다). 셀마다 그 파일 이름이 위반 줄에 있어야 한다
    symbol_more = {"missing": ("agents/sym-b.md", {"agents/sym-b.md": sym_agent("mcp__plugin_fz_serena__find_referencing_symbols", "")}),
                   "duplicate": ("agents/sym-a.md", {"agents/sym-a.md": sym_agent("mcp__plugin_fz_serena__find_symbol", sym + sym)}),
                   "differs": ("agents/sym-b.md", seeded["symbol-tools-block"]),
                   "template": (AGENT_TEMPLATE, {AGENT_TEMPLATE: "# t\n\n```markdown\n" + sym.replace("a named", "the") + "## 핵심 역할\n```\n"}),
                   "no-tool-has-section": ("agents/plain.md", {"agents/plain.md": sym_agent("mcp__context7__query-docs", sym)}),
                   "impl-only": ("agents/decl.md", {"agents/decl.md": sym_agent("mcp__plugin_fz_serena__find_declaration", "")}),
                   "no-tools-line": ("agents/notools.md", {"agents/notools.md": "---\nname: n\nmodel: sonnet\n---\n\n## Role\n\nr\n"}),
                   "tools-in-body": ("agents/bodytools.md", {"agents/bodytools.md": "---\nname: b\nmodel: sonnet\n---\n\ntools: mcp__plugin_fz_serena__find_symbol\n"})}
    # broken-refs · count-mismatch 의 넓힌 꼴 — 셀마다 그 파일 이름이 위반 줄에 있어야 한다. 통과 쪽은 clean 이 품는다
    clean["experiment-log.md"] = "| EXP-9.1 | §9.1 끝난 실험 | 중단 | - |\n| EXP-9.2-1 | §9.2 ① 도는 실험 | 진행 | - |\n| EXP-9.2-2 | §9.2 ② 끝난 실험 | 중단 | - |\n"
    clean["workflows/w.js"] = "// 규칙은 m.md 가 든다 · 산출물 review-surface.md · §9.2 ① 측정 · §9.1 은 다른 문서의 절\nconst out = 'gone.md'\n"
    clean[mod + "e.md"] = ("지표를 `experiment-log.md` §9.2 표에 한 행 적는다\n`experiment-log.md` §9.1 의 관측 기록은 과거 데이터로만 남는다\n정본: `m.md`\nEXP-9.2-2 에는 관측을 기록하지 않는다\n`experiment-log.md` §9.1 의 관측 기록을 참고한다\n측정 결과는 `experiment-log.md` §9.1 을 본다\n관측 10회 기록부터 판정한다(`experiment-log.md` §9.1 손 기록을 대체)\n"
                               "읽을 곳은 `experiment-log.md` §9.1 이다\n반박 근거 [verified: experiment-log.md §9.1 관측 기록] 를 든다\n\n**2개 절차**\n\n- 하나\n이어진 줄\n- 둘\n"
                           "**두 가지 갈래**:\n\n- 하나\n  - 속 항목\n- 둘\n```\n- 울타리 속\n```\n\n본문 **3개 파일** 을 읽는다\n| a |\n|---|\n| 1 |\n\n### 3개 이상 고른다\n\n- 하나\n\n## 2단계 실행\n\n- 순서다\n"
                           "### Phase 2 종료 조건\n\n- 하나\n\n**3개월 무관측 처분**:\n- 하나\n\n### 열 항목\n\n- 하나\n\n### 의문점 (최소 1개 필수)\n\n- 하나\n- 둘\n\n### 요약 (3개 이내)\n\n- 하나\n\n"
                           "### 3개 원칙\n\n### 다음 절\n| a |\n|---|\n| 1 |\n\n- **2개 갈래** 설명\n- 형제 항목\n\n- **3개 갈래** 설명\n  - 딸린 메모\n\n"
                           "- **3개 렌즈** 로 본다\n- **반환 꼴**:\n  | a |\n  |---|\n  | 1 |\n\n**3개 렌즈** 로 본다\n\n**반환 꼴**\n| a |\n|---|\n| 1 |\n\n"
                           + "".join(f"### {x}\n\n- 하나\n\n" for x in ("약 3개를 고른다", "최대 3개", "3개 이하", "3개 초과", "3개 미만", "3개까지", "3개마다", "3개씩", "3개 내외", "3개 정도", "3개+"))
                           + "`experiment-log.md` §9.1 에는 기록을 남기지 않는다\n`experiment-log.md` §9.1 에는 더 누적하지 않는다\n`experiment-log.md` §9.1 의 누적 표는 이력이다\n"
                           "`experiment-log.md` §9.1 기록은 중단된 실험의 것이다\n계획 정본은 `plan-final.md` 다\n계획 초안의 정본은 `plan-v2.md` 다\n"
                           "`experiment-log.md` §9.1 은 중단한 실험의 기록이다\n`experiment-log.md` §9.1 측정은 7월에 중단했다\n`experiment-log.md` §9.1 측정은 중단됐다\n"
                           "`experiment-log.md` §9.1 에 남긴 기록은 과거 데이터다\n`experiment-log.md` §9.1 에 누적한 기록은 이력으로 남는다\n"
                           "`experiment-log.md` §9.1 에 기록은 남기지 않는다\n`experiment-log.md` §9.1 에는 기록을 더는 남기지 않는다\n"
                           "측정 규약은 `experiment-log.md` §9.1 을 참조한다\n측정 규약은 `experiment-log.md` §9.1 에서 읽는다\n")
    deep = mod + "sub/x.md"   # 하위 폴더의 모듈
    clean[deep], clean[mod + "v.md"] = "# x\nFinal Report 형식\n", f"2. **Final Report 생성**: `{deep}` 참조\n"
    clean["modules/context-artifacts.md"] = "```\nplan/\n├── plan-final.md\n```\n"
    more = {"broken-refs-stopped-experiment": (mod + "s.md", "지표를 `experiment-log.md` §9.1 표에 한 행 적는다\n"),
            "broken-refs-nested-module": (mod + "s.md", f"2. **Missing Section 생성**: `{deep}` 참조\n"),
            "broken-refs-stopped-by-id": (mod + "s.md", "`EXP-9.2-2` 에 관측을 기록한다\n"),
            "broken-refs-stopped-id-with-particle": (mod + "s.md", "관측을 EXP-9.2-2에 기록한다\n"),
            "broken-refs-stopped-beside-replace": (mod + "s.md", "새 결과를 `experiment-log.md` §9.1 에 기록하고 임시 로그를 대체한다\n"),
            "broken-refs-stopped-replacing-old": (mod + "s.md", "`experiment-log.md` §9.1 에 새 결과를 기록하고 옛 기록을 대체한다\n"),
            "broken-refs-stopped-with-reason": (mod + "s.md", "관측은 `experiment-log.md` §9.1 에 기록한다 — 기록하지 않으면 판정할 수 없다\n"),
            "broken-refs-stopped-with-format": (mod + "s.md", "`experiment-log.md` §9.1 에 기록한다(형식은 앞 절을 참고한다)\n"),
            "broken-refs-stopped-label": (mod + "s.md", "**지표 기록**: 세션당 1행 → `experiment-log.md` §9.1 표\n"),
            "broken-refs-stopped-in-workflow": ("workflows/x.js", "// §9.2 ② 측정 배선\n"),
            "broken-refs-gone-name-in-workflow": ("workflows/x.js", "// 규칙은 gone.md 가 든다\n"),
            "broken-refs-gone-name-with-particle": ("workflows/x.js", "// 규칙은 gone.md가 든다\n"),
            "broken-refs-gone-canonical-after": (mod + "s.md", "등급 규칙은 `gone.md` 가 정본이다\n"),
            "broken-refs-stopped-other-stop-word": (mod + "s.md", "`experiment-log.md` §9.1 에 기록한다 — 3회 실패면 중단한다\n"),
            "broken-refs-stopped-with-stop-condition": (mod + "s.md", "`experiment-log.md` §9.1 누적 로그 — 3회 연속 실패면 중단한다\n"),
            "broken-refs-stopped-with-stopped-word": (mod + "s.md", "중단된 세션도 `experiment-log.md` §9.1 에 기록한다\n"),
            "broken-refs-stopped-circle-no-space": (mod + "s.md", "판정을 `experiment-log.md` §9.2② 에 기록한다\n"),
            "broken-refs-gone-canonical": (mod + "s.md", "### 등급 (canonical: gone.md — 이 표)\n"),
            "broken-refs-unreadable-log": ("experiment-log.md", "표 없음\n"),
            "broken-refs-stopped-with-other-skill": (mod + "s.md", "지표를 `experiment-log.md` §9.1 의 fz-x 행에 기록한다\n"),
            "broken-refs-stopped-table-with-order": (mod + "s.md", "중단된 실험 표인 `experiment-log.md` §9.1 에 새 관측을 기록한다\n"),
            "broken-refs-stopped-noun-ending": (mod + "s.md", "중단된 세션도 세션당 1행 → `experiment-log.md` §9.1 표에 기록\n"),
            "agent-names-f1293-workflow-word": (mod + "s.md", "pair 워크플로의 sym-c 렌즈\n"),
            "agent-names-f1293-skill-of-other-agent": (mod + "s.md", "### 리뷰 시 (fz-direct, sym-b)\n"),
            "agent-names-f1293-called-and-not-called": (mod + "s.md", "`pair.js` 는 `sym-c` 를 부르고 `sym-b` 는 부르지 않는다\n"),
            "count-mismatch-word-ending-yak": (mod + "s.md", "**제약 5개**:\n\n- 하나\n"),
            "count-mismatch-ten": (mod + "s.md", "### 열 가지 원칙\n\n- 하나\n"),
            "count-mismatch-copula": (mod + "s.md", "**출력은 5종이다**\n\n- 하나\n"),
            "count-mismatch-last-number": (mod + "s.md", "### 2개 층의 4개 규칙\n\n- 하나\n- 둘\n"),
            "count-mismatch-list": (mod + "s.md", "**3가지 절차**:\n\n1. 하나\n2. 둘\n"),
            "count-mismatch-intro-line": (mod + "s.md", "**4개 렌즈**\n하나씩 띄운다.\n| a |\n|---|\n| 1 |\n"),
            "count-mismatch-in-bullet": (mod + "s.md", "- **3개 렌즈**\n  | a |\n  |---|\n  | 1 |\n"),
            "count-mismatch-unit-particle": (mod + "s.md", "### 5항목을 적는다\n\n- 하나\n"),
            "count-mismatch-korean": ("guides/s.md", "**세 축 비교**\n\n| a |\n|---|\n| 1 |\n"),
            "count-mismatch-references": ("skills/s/references/r.md", "**6개 렌즈** (근거)\n\n| a |\n|---|\n| 1 |\n| 2 |\n")}
    for k, (named, text) in more.items():
        name = next(x for x in LINTS if k.startswith(x))
        with tempfile.TemporaryDirectory() as d:
            _mk(d, {**clean, named: text})
            st, v, _ = run(d, only=name)[name]
            case(k, st == "FAIL" and len(v) == 1 and v[0].startswith(named + ":"), f"state {st} · {v[:2]}")
    # 하위 폴더 모듈 · 스킬 references 에 심은 위반을 그 범위를 훑는 규칙마다 본다. pilot 선언은 네 파일(하위 폴더 모듈 하나 포함)이 인용해야 걸린다
    for k, named, names, pad in (
            ("operative-scope-module-subdir", mod + "domains/x/a.md",
             ("team-residue", "broken-refs", "audit-wiring", "copies", "head-declaration", "module-size", "agent-names"), 501),
            ("operative-scope-skill-references", "skills/s/references/r.md", ("team-residue", "broken-refs", "audit-wiring"), 0)):
        text = ("> Pilot — 시험 경로 전용\nTeamCreate 로 팀을 만든다\n지표를 `experiment-log.md` §9.1 표에 한 행 적는다\n`pair.js` 는 `sym-b` 를 부른다\n"
                + wf_call + blk("lone", "p\n") + "x\n" * pad)
        users = {rel: f"see {named}\n" for rel in (*(f"skills/u{n}/SKILL.md" for n in range(3)), mod + "domains/x/b.md")}
        with tempfile.TemporaryDirectory() as d:
            _mk(d, {**clean, **users, named: text})
            res = {n: run(d, only=n)[n] for n in names}
            miss = [n for n, (_, v, note) in res.items() if not any(named in x for x in (*v, note))]
            case(k, not miss, f"이 문서의 위반을 보지 못한 규칙 {miss}")
    with tempfile.TemporaryDirectory() as d:
        _mk(d, clean)
        res = run(d)
        for name in LINTS:
            case(f"{name}-clean", res[name][0] in ("PASS", "WARN"), f"{res[name]}")
    for name in LINTS:
        with tempfile.TemporaryDirectory() as d:
            _mk(d, {**clean, **seeded[name]})
            st = run(d, only=name)[name][0]
            case(f"{name}-seeded", st == "FAIL", f"state {st}")
    for k, extra in stack_more.items():
        with tempfile.TemporaryDirectory() as d:
            _mk(d, {**clean, **extra})
            st = run(d, only="stack-skill-channel")["stack-skill-channel"][0]
            case(f"stack-skill-channel-{k}", st == "FAIL", f"state {st}")
    for k, (named, extra) in audit_more.items():
        with tempfile.TemporaryDirectory() as d:
            _mk(d, {**clean, **extra})
            st, v, _ = run(d, only="audit-wiring")["audit-wiring"]
            case(f"audit-wiring-{k}", st == "FAIL" and any(x.startswith(named + ":") for x in v), f"state {st} · {v[:2]}")
    for k, (named, extra) in symbol_more.items():
        with tempfile.TemporaryDirectory() as d:
            _mk(d, {**clean, **extra})
            st, v, _ = run(d, only="symbol-tools-block")["symbol-tools-block"]
            case(f"symbol-tools-block-{k}", st == "FAIL" and any(x.startswith(named + ":") for x in v), f"state {st} · {v[:2]}")
    # 절을 요구하는 이름 = 종료 훅 점검이 세는 이름 — 한쪽에만 도구를 더하면 점검은 세는데 절은 요구받지 않는(또는 그 반대) 에이전트가 생긴다
    wfm = os.path.join(SCRIPT_DIR, "fz_wf_metrics.py")
    audit_names = next((ast.literal_eval(n.value) for n in (ast.parse(_read(wfm)).body if os.path.isfile(wfm) else [])
                        if isinstance(n, ast.Assign) and any(getattr(t, "id", None) == "SYMBOL_READ_TOOLS" for t in n.targets)), None)
    case("symbol-tools-block-names-match-audit",
         audit_names is not None and set(audit_names) == set(SYMBOL_TOOLS) and all(SYMBOL_TOOL_RE.fullmatch(x) for x in audit_names),
         f"lint {sorted(SYMBOL_TOOLS)} · 점검 {audit_names}")
    with tempfile.TemporaryDirectory() as d:
        res = run(d)
        case("not-run-is-not-pass", all(r[0] == "UNRUN" for r in res.values()) and summary(res)[1] == 2,
             f"{ {k: r[0] for k, r in res.items()} }")
    with tempfile.TemporaryDirectory() as d:
        _mk(d, {**clean, "modules/huge.md": "x\n" * 501})
        st = run(d, only="module-size")["module-size"][0]
        case("module-501-warn", st == "WARN", f"state {st}")
        res = run(d, only="no-such-lint")
        case("unknown-only-unrun", summary(res)[1] == 2, f"{ {k: r[0] for k, r in res.items()} } exit {summary(res)[1]}")
    # 머리 범위 = 공용 판독 — 들여쓴 `  ---` 는 닫는 줄이 아니다 · 닫히지 않은 머리는 머리가 아니다
    got = (_agent_tools("---\nname: a\ndescription: |\n  ---\ntools: Read\n---\n"), _agent_tools("---\nname: a\ntools: Read\n"))
    case("agent-tools-shared-frontmatter-span", got == (" Read", ""), f"{got}")
    print("\n".join(cases))
    print(f"lint_recurrence self-test: {'PASS' if not fails else 'FAIL'} ({len(cases) - len(fails)}/{len(cases)})")
    return 0 if not fails else 1


def summary(res):
    ok = sum(1 for r in res.values() if r[0] in ("PASS", "WARN"))
    code = 2 if any(r[0] == "UNRUN" for r in res.values()) else (1 if any(r[0] == "FAIL" for r in res.values()) else 0)
    return ok, code


def main(argv):
    if argv[:1] == ["--self-test"]:
        return self_test()
    root, only = ROOT, None
    while argv:
        if argv[0] == "--root" and len(argv) > 1:
            root, argv = os.path.abspath(argv[1]), argv[2:]
        elif argv[0] == "--only" and len(argv) > 1:
            only, argv = argv[1], argv[2:]
        else:
            print(__doc__.strip().split("\n\n")[-2], file=sys.stderr)
            return 2
    res = run(root, only)
    for name, (state, v, note) in res.items():
        print(f"{name}: {state} — {note}")
        for x in v[:20]:
            print(f"  - {x}")
        if len(v) > 20:
            print(f"  … {len(v) - 20} more")
    ok, code = summary(res)
    print(f"lint_recurrence: {ok}/{len(res)} PASS")
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
