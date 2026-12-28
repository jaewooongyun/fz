#!/usr/bin/env python3
# lint:no-root-anchor — 루트를 `--root` 로 받는다(기본값은 이 파일 기준 부모 상수).
"""워크플로 `OVERRIDE` 상수 · Lead 직접 스폰 fz 에이전트 정의 · 워크플로 호출 계약의 OVERRIDE 표준에 advisor 금지 문구가 들어 있는지 검사한다 (A-ADV).

⛔ 왜 필요한가: 워커(서브에이전트)는 세션 `advisorModel` 을 **상속**하고, 끄는 네이티브 수단이
   없다 — 공식: *"Subagents inherit the configured advisor and apply the same pairing check
   against their own model"* (code.claude.com/docs/en/advisor, 2026-09-22 대조). 억제 수단은
   각 워크플로 프롬프트의 문구뿐인데, `modules/workflow-contract.md` 표준에 문구가 없던 동안
   워크플로 8개 중 4개가 누락했다(2026-09-25 실측). 표준을 고쳐도 새 워크플로가 다시 빠뜨릴
   수 있으므로 **재발을 막는 것은 절차가 아니라 검사**다.

⛔ 이 검사는 문구 **누락** 검사다 — 보고는 세 칸을 따로 적는다(관측 요약: modules/governance.md 운용 규칙 5).
   정책 문구 도달: 이 검사기 · 호출 관측: `fz_wf_metrics.py --wf <runId>` 의 advisor 칸 ·
   런타임 차단: 없음 — SubagentStart 훅의 additionalContext 는 워커 문맥에 금지 지시를 넣을 뿐 권한을 막지 않는다
   (공식 문서 hooks#subagentstart). 호출 0 관측은 정책 도달의 증거이지 권한 보장이 아니다.

판정은 **블록 단위**다 — 파일 어디에든 문구가 있으면 통과시키지 않는다. 주석이나 쓰이지 않는
문자열에 있으면 워커 프롬프트에 실리지 않는다.

  `const OVERRIDE` 로 시작해 `+`·`=` 로 끝나는 줄이 이어지는 동안을 한 블록으로 본다
  블록 안에 금지 문구가 있어야 한다 · 블록이 없는 워크플로도 위반이다

워크플로 밖 두 곳도 본다(F-1188 — Lead 가 Agent 도구로 직접 띄우는 워커는 워크플로 OVERRIDE 를 지나지 않는다).

  Lead 직접 스폰 fz 에이전트 — 기대 집합은 modules/native-agents.md 의 Lead 직접 스폰 표다
    (= guard.py LEAD_DIRECT_AGENTS · 둘의 일치는 `guard.py --check-allowlist` 가 잰다 — 여기에 이름 목록을 두지 않는다).
    표는 guard.py 의 `allowlist_from` · `LEAD_TABLE_HEADER` 로 읽는다 — 판독기를 옮겨 적지 않는다(이 파일 트리의 guard 를
    싣는다 · 싣지 못하면 측정 실패).
    표에 있는 이름마다 agents/<이름>.md 가 있어야 하고 본문(frontmatter 밖)에 문구가 있어야 한다 — 머리 경계 · description 은
    공용 판독기(fz_readers)로 읽는다.
    description 의 내부 워커 표지(`fz 워크플로 내부 워커(`)는 표와 맞는지 보는 보조 정보(NOTE)다 — 표에 있는 파일에 표지를
    붙여도 면제되지 않는다. 표에 없는 내부 워커에는 요구하지 않는다(E01 — 워크플로가 띄우므로 위의 OVERRIDE 검사가 덮는다).
  호출 계약의 OVERRIDE 표준 — modules/workflow-contract.md 의 `**OVERRIDE 블록**` 줄 따옴표 안에 문구가
    있어야 한다(즉석 wave 원본). 파일이나 그 줄이 없어도 위반이다.

exit: 0=충족 · 1=위반 · 2=측정 실패(⛔ 통과 아님 — 워크플로 0개 · Lead 직접 표 0명 · 에이전트 정의 0개 · 판독기 적재 실패 ·
      읽기 실패는 "위반 0건" 이 아니다 · 측정 실패와 위반이 겹치면 2 가 먼저다)
마지막 줄: `advisor-ban: N/N workflows · A/A direct agents` — health-check 가 `^advisor-ban` 마지막 줄을 읽는다(측정 실패면
  찍지 않는다). 호출 계약 몫의 칸은 없다 — 그것만 어기면 이 줄은 다 찬 셈으로 찍히고 앞의 VIOLATION 줄 · exit 1 이 드러낸다.
"""
from __future__ import annotations

import argparse
import importlib.util
import pathlib
import re
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))   # 형제 모듈 — importlib 로 이 파일만 실어도(worker-prompt-guards) 찾는다
import md_section  # noqa: E402
import fz_readers  # noqa: E402 — 형제 모듈(에이전트 머리 경계 · description 접기 공용 판독기)

OK, VIOLATION, UNRUN = 0, 1, 2
DEFAULT_ROOT = pathlib.Path(__file__).resolve().parent.parent
PHRASE = "advisor 도 호출하지 않는다"


def override_block(text: str) -> str | None:
    """`const OVERRIDE` 상수의 소스 블록을 돌려준다. 없으면 None."""
    lines = text.split("\n")
    for i, line in enumerate(lines):
        if line.strip().startswith("const OVERRIDE"):
            block = [line]
            j = i
            while block[-1].rstrip().endswith(("+", "=")) and j + 1 < len(lines):
                j += 1
                block.append(lines[j])
            return "\n".join(block)
    return None


STRING = re.compile(r"'((?:[^'\\\n]|\\.)*)'|\"((?:[^\"\\\n]|\\.)*)\"|`((?:[^`\\]|\\.)*)`")


def literal_text(block: str) -> str:
    """블록의 **문자열 리터럴 내용**만 잇는다 — 연결(+) 사이에 낀 주석은 워커 프롬프트에 실리지 않는다."""
    return "".join(next(g for g in m.groups() if g is not None) for m in STRING.finditer(block))


def check(root: pathlib.Path) -> tuple[int, list[str], int]:
    files = sorted((root / "workflows").glob("*.js"))
    if not files:
        return UNRUN, [f"워크플로 0개 — {root / 'workflows'} (경로 확인)"], 0
    bad = []
    for f in files:
        block = override_block(f.read_text(encoding="utf-8"))
        if block is None:
            bad.append(f"{f.name}: OVERRIDE 상수 없음")
        elif PHRASE not in literal_text(block):
            bad.append(f"{f.name}: OVERRIDE 블록에 금지 문구 없음")
    return (VIOLATION if bad else OK), bad, len(files)


GUARD_PATH = DEFAULT_ROOT / "mods" / "fz-guard" / "hooks" / "guard.py"   # Lead 직접 표 판독기 — `--root` 가 아니라 이 파일의 트리에서 싣는다(사본 트리에는 mods/ 가 없다)
INTERNAL_MARK = "fz 워크플로 내부 워커("   # 내부 워커 표지 — tests/fixtures/docs/worker-prompt-guards/run.sh 의 같은 이름 상수와 같은 값
CONTRACT_DOC = "modules/workflow-contract.md"
_GUARD: dict = {}


def guard_reader(path: pathlib.Path = GUARD_PATH):
    """guard.py 의 (allowlist_from, LEAD_TABLE_HEADER) — Lead 직접 표를 guard 와 **같은 판독기**로 읽는다. 싣지 못하면 None.

    판독기를 옮겨 적으면 guard 쪽 이름 정규식만 넓어졌을 때 이 검사가 이름 일부를 놓친다 — 0명이 아니므로 측정 실패도 나지 않고
    대상만 조용히 줄어든다(`guard.py --check-allowlist` 는 guard 쪽 판독기만 잰다).
    """
    if path not in _GUARD:
        try:
            spec = importlib.util.spec_from_file_location("fz_guard_allowlist", str(path))
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            _GUARD[path] = (mod.allowlist_from, mod.LEAD_TABLE_HEADER)
        except Exception:  # noqa: BLE001 — 훅 모듈 적재 실패(부재 · 구문 · 이름 바뀜)는 판정 불가다 — check_agents 가 UNRUN 으로 낸다
            _GUARD[path] = None
    return _GUARD[path]


def agent_description(text: str) -> str:
    """에이전트 머리의 description — 공용 판독기가 이어진 `>-` 줄을 잇는다. 머리가 없거나 닫히지 않으면 ""."""
    got = fz_readers.folded_frontmatter(text)
    return got[0].get("description", "") if got else ""


def check_agents(root: pathlib.Path, guard: pathlib.Path = GUARD_PATH) -> tuple[int, list[str], int, list[str]]:
    """Lead 직접 스폰 fz 에이전트 정의의 **본문**에 금지 문구가 있는가 — (코드, 위반 · 측정 실패 사유, 대상 수, NOTE).

    기대 집합은 modules/native-agents.md 의 Lead 직접 표다 — 여기에 이름 목록을 두지 않는다. 머리 경계는 공용 판독기(fz_readers)다.
    """
    reader = guard_reader(guard)
    if reader is None:
        return UNRUN, [f"Lead 직접 표 판독기를 싣지 못했다 — {guard} (allowlist_from · LEAD_TABLE_HEADER)"], 0, []
    allowlist_from, header = reader
    table = root / "modules" / "native-agents.md"
    try:
        md = table.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as e:
        return UNRUN, [f"Lead 직접 표를 읽지 못했다 — {table} ({e})"], 0, []
    names = list(dict.fromkeys(n.removeprefix("fz:") for n in allowlist_from(md, header)))
    if not names:
        return UNRUN, [f"Lead 직접 표 0명 — {table} ('{header}' 머리 표)"], 0, []
    inventory = sorted((root / "agents").glob("*.md"))
    if not inventory:   # 표에 있는 파일 부재(위반)와 겹쳐도 측정 실패가 먼저다
        return UNRUN, [f"에이전트 정의 0개 — {root / 'agents'} (경로 확인)"], len(names), []
    texts = {}
    for f in inventory:
        try:
            texts[f.stem] = f.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as e:   # 읽기 실패는 위반이 아니라 측정 실패다
            return UNRUN, [f"에이전트 정의를 읽지 못했다 — {f} ({e})"], len(names), []
    bad, notes = [], []
    for name in names:
        text = texts.get(name)
        if text is None:
            bad.append(f"agents/{name}.md: Lead 직접 표에 있는데 파일 없음")
            continue
        parts = fz_readers.split_frontmatter(text)
        if parts is None:
            bad.append(f"agents/{name}.md: frontmatter 경계 없음")
            continue
        if INTERNAL_MARK in agent_description(text):
            notes.append(f"agents/{name}.md: Lead 직접 표에 있는데 description 에 '{INTERNAL_MARK}' 표지 — 면제하지 않는다")
        if PHRASE not in parts[1]:
            bad.append(f"agents/{name}.md: 본문(frontmatter 밖)에 금지 문구 없음")
    for stem, text in texts.items():
        if stem not in names and INTERNAL_MARK not in agent_description(text):
            notes.append(f"agents/{stem}.md: Lead 직접 표에 없고 description 에 '{INTERNAL_MARK}' 표지도 없음 — 문구를 요구하지 않는다")
    return (VIOLATION if bad else OK), bad, len(names), notes


def check_contract(root: pathlib.Path) -> tuple[int, list[str]]:
    """워크플로 호출 계약(modules/workflow-contract.md)의 OVERRIDE 표준(즉석 wave 원본)에 금지 문구가 있는가 — 파일이 없어도 위반이다."""
    f = root / CONTRACT_DOC
    if not f.is_file():
        return VIOLATION, [f"{CONTRACT_DOC}: 파일 없음(OVERRIDE 표준)"]
    try:
        text = f.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as e:
        return UNRUN, [f"{CONTRACT_DOC} 를 읽지 못했다 — {e}"]
    text, head = fz_readers.outside_fences(text), re.compile(r"^## 표준 패턴(?: \d+종\b.*)?[ \t]*$", re.M)   # `## 표준 패턴 예시` 절이나 울타리 안의 같은 말은 원문이 아니다
    rows = [x for x in (md_section.section(text, head) or "").splitlines() if re.match(r"\d+\. \*\*OVERRIDE 블록\*\*", x)]
    if len(head.findall(text)) != 1 or len(rows) != 1 or rows[0].count('"') < 2:   # 둘이면 어느 쪽을 복사할지 모른다
        return VIOLATION, [f"{CONTRACT_DOC}: `## 표준 패턴` 절이 {len(head.findall(text))}개 · 그 안의 OVERRIDE 블록 줄(따옴표 안 원문)이 {len(rows)}개다(하나씩이어야 한다)"]
    body = rows[0].split('"')[1]   # 복사해 쓰는 원문 — 설명 · 예시에만 있으면 즉석 워커가 받지 못한다
    if PHRASE not in body:
        return VIOLATION, [f"{CONTRACT_DOC}: OVERRIDE 표준 원문에 금지 문구 없음"]
    return OK, []


def run(root: pathlib.Path, guard: pathlib.Path = GUARD_PATH) -> tuple[int, list[str]]:
    """세 검사(워크플로 OVERRIDE · Lead 직접 에이전트 · 호출 계약)를 합친 판정과 인쇄 줄.

    측정 실패가 하나라도 있으면 UNRUN 이 먼저고 요약 줄을 찍지 않는다(health-check 는 `^advisor-ban` 마지막 줄을 읽는다).
    """
    wf_code, wf_bad, n = check(root)
    ag_code, ag_bad, m, notes = check_agents(root, guard)
    gd_code, gd_bad = check_contract(root)
    parts = ((wf_code, wf_bad), (ag_code, ag_bad), (gd_code, gd_bad))
    lines = [f"NOTE {x}" for x in notes]
    unrun = [bad[0] for code, bad in parts if code == UNRUN]
    lines += [f"UNRUN: {u}" for u in unrun]
    lines += [f"VIOLATION {b}" for code, bad in parts if code == VIOLATION for b in bad]
    if unrun:
        return UNRUN, lines
    lines.append(f"advisor-ban: {n - len(wf_bad)}/{n} workflows · {m - len(ag_bad)}/{m} direct agents")
    return (VIOLATION if VIOLATION in (wf_code, ag_code, gd_code) else OK), lines


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--root", type=pathlib.Path, default=DEFAULT_ROOT)
    ap.add_argument("--self-test", action="store_true")
    a = ap.parse_args()
    if a.self_test:
        return self_test()
    code, lines = run(a.root)
    for line in lines:
        print(line)
    return code


def self_test() -> int:
    import shutil
    import tempfile
    passed, fails = 0, []

    def case(name, sources, want, reason=None):   # reason — 같은 exit 을 내는 사유가 여럿이면 사유를 assert 한다(guides/skill-testing.md § 테스트가 자기 이름의 축을 보는가 2항)
        nonlocal passed
        d = pathlib.Path(tempfile.mkdtemp(prefix="fz-adv-"))
        try:
            if sources is not None:
                (d / "workflows").mkdir()
                for fname, body in sources.items():
                    (d / "workflows" / fname).write_text(body, encoding="utf-8")
            got, bad, _ = check(d)
            if got == want and (reason is None or any(reason in b for b in bad)):
                passed += 1
            else:
                fails.append(f"{name}: want {want}{' · ' + reason if reason else ''} got {got} {bad}")
        finally:
            shutil.rmtree(d)

    inside = "const OVERRIDE =\n  'a. ' +\n  'b. ⛔ advisor 도 호출하지 않는다. 끝.'\nconst X = 1\n"
    comment = "// ⛔ advisor 도 호출하지 않는다\nconst OVERRIDE =\n  'a. ' +\n  'b. 끝.'\n"
    after = "const OVERRIDE =\n  'a. ' +\n  'b. 끝.'\nconst NOTE = '⛔ advisor 도 호출하지 않는다'\n"
    # ① 블록 안 → 충족
    case("inside-block", {"a.js": inside}, OK)
    # ② ⛔ 주석에만 → 위반 (파일 단위 grep 이면 통과했을 경우)
    case("comment-only", {"a.js": comment}, VIOLATION)
    # ③ ⛔ 블록 뒤의 다른 문자열 → 위반
    case("other-string", {"a.js": after}, VIOLATION)
    # ④ ⛔ OVERRIDE 상수 부재 → 위반
    case("no-override", {"a.js": "const X = 1\n"}, VIOLATION)
    # ⑤ ⛔ 하나라도 빠지면 위반 (나머지가 충족해도)
    case("one-missing", {"a.js": inside, "b.js": comment}, VIOLATION)
    # ⑦ ⛔ 연결 줄 사이에 낀 주석에만 → 위반 (블록 원문을 보면 통과했을 경우 — 외부 리뷰 지적)
    interleaved = "const OVERRIDE =\n  'a. ' +\n  // ⛔ advisor 도 호출하지 않는다\n  'b. 끝.'\n"
    case("comment-inside-block", {"a.js": interleaved}, VIOLATION)
    # ⑥ ⛔ 워크플로 0개 → **측정 실패**. 위반 0건으로 인쇄하지 않는다
    case("no-workflows", None, UNRUN, "워크플로 0개")

    # ── Lead 직접 스폰 에이전트 · 호출 계약(F-1188) — run() 이 세 검사를 합친다 ──
    def case_run(name, files, want, has=None, guard=None):
        nonlocal passed
        d = pathlib.Path(tempfile.mkdtemp(prefix="fz-adv-"))
        try:
            for rel, body in files.items():
                p = d / rel
                p.parent.mkdir(parents=True, exist_ok=True)
                if isinstance(body, bytes):
                    p.write_bytes(body)
                else:
                    p.write_text(body, encoding="utf-8")
            got, lines = run(d, d / guard if guard else GUARD_PATH)
            if got != want:
                fails.append(f"{name}: want {want} got {got} — {lines}")
            elif has is not None and has not in "\n".join(lines):
                fails.append(f"{name}: '{has}' 없음 — {lines}")
            else:
                passed += 1
        finally:
            shutil.rmtree(d)

    ban_line = "⛔ advisor 도 호출하지 않는다 — Lead 만 부른다."
    table = ("| 에이전트 | 고유 가치 | 스폰 방식 |\n|---|---|---|\n| **pr-review-toolkit:other** | 가치 | 방식 |\n\n"
             "## fz 에이전트 — Lead 가 직접 띄우는 셋\n\n"
             "| 에이전트 | Lead 가 띄우는 때 | 정하는 스킬 |\n|---|---|---|\n| **fz:direct-a** | 때 | 스킬 |\n")

    def agent(desc, body):
        return f"---\nname: x\ndescription: >-\n  {desc}\nmodel: sonnet\n---\n\n{body}\n"

    def contract(front, said):
        return f"# 계약\n\n{front}\n\n## 표준 패턴\n\n1. **OVERRIDE 블록**: \"원문 {said}\" [근거]\n\n## 배치\n\n본문\n"

    base = {
        "workflows/a.js": inside,
        "modules/native-agents.md": table,
        "modules/workflow-contract.md": contract("본문", ban_line),
        "agents/direct-a.md": agent("Lead 가 직접 부른다.", ban_line),
        "agents/inner-b.md": agent("fz 워크플로 내부 워커(wf) — 직접 쓰지 않는다.", "## Role"),
    }

    def without(*keys):
        return {k: v for k, v in base.items() if k not in keys}

    # ⑧ 충족 — 채택 표('스폰 방식')의 굵은 이름은 읽지 않는다 · 마지막 줄 꼴
    case_run("agents-ok", base, OK, "advisor-ban: 1/1 workflows · 1/1 direct agents")
    # ⑨ 표 밖 정의는 문구가 없어도 면제 — 표지 있는 내부 워커(inner-b) · 표지 없는 정의는 NOTE 만(inner-c)
    case_run("internal-exempt", {**base, "agents/inner-c.md": agent("표지 없는 정의.", "## Role")}, OK, "inner-c.md")
    # ⑩ ⛔ 직접 에이전트 본문에 문구 없음 → 위반
    case_run("agent-no-phrase", {**base, "agents/direct-a.md": agent("Lead 가 직접 부른다.", "## Role")}, VIOLATION, "direct-a")
    # ⑪ ⛔ frontmatter(description)에만 → 위반 (파일 단위로 찾으면 통과했을 경우)
    case_run("frontmatter-only", {**base, "agents/direct-a.md": agent(ban_line, "## Role")}, VIOLATION, "direct-a")
    # ⑫ ⛔ 표에 있는 파일 부재 · 머리 경계 없음 → 위반
    case_run("agent-file-missing", without("agents/direct-a.md"), VIOLATION, "direct-a")
    case_run("agent-no-frontmatter", {**base, "agents/direct-a.md": f"# 머리 없음\n\n{ban_line}\n"}, VIOLATION, "frontmatter 경계 없음")
    # ⑬ 표에 있는 파일에 내부 워커 표지를 잘못 달아도 면제하지 않는다 — 문구 있으면 충족(NOTE) · 없으면 위반
    marked = "Lead 가 직접 부른다. fz 워크플로 내부 워커(표지 오기)"
    case_run("mark-on-direct-ok", {**base, "agents/direct-a.md": agent(marked, ban_line)}, OK, "면제하지 않는다")
    case_run("mark-on-direct-no-phrase", {**base, "agents/direct-a.md": agent(marked, "## Role")}, VIOLATION, "본문(frontmatter 밖)")
    # ⑭ ⛔ 에이전트 정의 0개 → 측정 실패 — 표에 있는 파일 부재(위반)와 겹쳐도 2 가 먼저
    case_run("no-agents", without("agents/direct-a.md", "agents/inner-b.md"), UNRUN, "에이전트 정의 0개")
    # ⑮ ⛔ Lead 직접 표 0명 · 표 문서 부재 · 판독기(guard.py) 적재 실패 → 측정 실패
    case_run("empty-lead-table", {**base, "modules/native-agents.md": table.split("## fz 에이전트")[0]}, UNRUN, "Lead 직접 표 0명")
    case_run("no-lead-table-doc", without("modules/native-agents.md"), UNRUN, "Lead 직접 표를 읽지 못했다")
    case_run("guard-unloadable", {**base, "mods/guard.py": "LEAD_TABLE_HEADER = 'Lead 가 띄우는 때'\n"}, UNRUN, "판독기", guard="mods/guard.py")
    # ⑯ ⛔ 읽기 실패(디코딩)는 위반이 아니라 측정 실패 — 표 밖 정의 · 계약 문서도 같다
    case_run("agent-undecodable", {**base, "agents/inner-b.md": b"\xff\xfe"}, UNRUN, "에이전트 정의를 읽지 못했다")
    case_run("contract-undecodable", {**base, "modules/workflow-contract.md": b"\xff\xfe"}, UNRUN, "workflow-contract")
    # ⑰ ⛔ 원문에 문구 없음 · 앞 절에만 · 뒤 절에만 · 원문 밖 예시에만 · OVERRIDE 줄 없음 · 문서 부재 → 위반
    case_run("contract-no-phrase", {**base, "modules/workflow-contract.md": contract("본문", "끝.")}, VIOLATION, "workflow-contract")
    case_run("contract-moved-front", {**base, "modules/workflow-contract.md": contract(ban_line, "끝.")}, VIOLATION, "workflow-contract")
    example = f'1. **OVERRIDE 블록**: "예시 {ban_line}"'
    for k, front in (("contract-example-before", example), ("contract-example-fenced", f"## 표준 패턴 예\n\n```\n{example}\n```")):
        case_run(k, {**base, "modules/workflow-contract.md": contract(front, "끝.")}, VIOLATION, "workflow-contract")
    case_run("contract-lookalike-heading", {**base, "modules/workflow-contract.md": contract(f"## 표준 패턴 예시\n\n{example}", "끝.")}, VIOLATION, "원문에 금지 문구 없음")
    real = contract("본문", ban_line)
    row = next(x for x in real.splitlines() if "OVERRIDE" in x)
    for k, doc in (("contract-lookalike-only", real.replace("## 표준 패턴", "## 표준 패턴 예시")), ("contract-two-sections", real + "\n## 표준 패턴 3종 (사본)\n\n본문\n"),
                   ("contract-two-override-rows", real.replace(row, row + "\n" + row.replace(ban_line, "끝.")))):
        case_run(k, {**base, "modules/workflow-contract.md": doc}, VIOLATION, "하나씩이어야 한다")
    case_run("contract-counted-heading", {**base, "modules/workflow-contract.md": real.replace("## 표준 패턴", "## 표준 패턴 3종 (전 스크립트 의무)")}, OK)
    after = contract("본문", "끝.") + f"\n## 다음 절\n\n{ban_line}\n"
    case_run("contract-after", {**base, "modules/workflow-contract.md": after}, VIOLATION, "workflow-contract")
    outside = contract("본문", "끝.").replace("[근거]", f"[근거: {ban_line}]")   # 같은 줄이지만 따옴표 밖(설명 · 예시)
    case_run("contract-phrase-outside-template", {**base, "modules/workflow-contract.md": outside}, VIOLATION, "workflow-contract")
    case_run("contract-no-override-line", {**base, "modules/workflow-contract.md": f"# 계약\n\n{ban_line}\n"}, VIOLATION, "OVERRIDE 블록 줄(따옴표 안 원문)이 0개")
    case_run("no-contract", without("modules/workflow-contract.md"), VIOLATION, "workflow-contract")

    for f in fails:
        print(f"  FAIL {f}")
    total = passed + len(fails)
    print(f"self-test {passed}/{total} passed")
    return 0 if not fails else 1


if __name__ == "__main__":
    sys.exit(main())
