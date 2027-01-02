#!/bin/bash
# modes: --expect-fail caller=manual last-pass=none result=음성 대조 — 옛 기준 트리에서만 판정한다(HEAD 는 전 셀 통과라 해당 없음)
# 실행 방식 배선 — 스킬·모듈 문서의 **그 자리에** `modules/mode-gate.md` 계약(방식 하나 · 만들지 않은 쪽의 검토 한 번 · 깊은 실행은 요청할 때만)이 있는가(정적 단언). 셀 단위로 판정한다.
#   재는 것: 절 안의 토큰 · 순서 · frontmatter 권한 · 없어진 인자와 절의 재등장. ⛔ 재지 못하는 것: 런타임에 실제로 띄웠는가 — 산출물 검사(check_evidence_slots.py --review-artifact)가 본다.
#   인자: [--tree DIR] [--cells a,b,…] [--expect-fail]
#     --tree        대상 트리(기본: 이 저장소)
#     --cells       셀 선택(기본: 등록된 전부 — health-check 는 인자 없이 돈다)
#     --expect-fail 선택한 셀이 **전부 FAIL** 이면 exit 0 — 기준 트리 음성 대조(이 fixture 가 옛 상태를 잡는다는 증명)
#   출력: 셀마다 `WIRING-OK <셀>` 또는 `WIRING-FAIL <셀>: 사유`. 읽기 실패는 FAIL 이다(부재로 읽지 않는다).
#   exit: 0 판정대로 · 1 아님 · 2 UNRUN(모르는 셀 · 인자 오류)
set -u
R="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../../.." && pwd)"
exec python3 - "$R" "$@" <<'PY'
import re, sys
from pathlib import Path

root, argv = Path(sys.argv[1]), sys.argv[2:]
tree, sel, expect_fail = root, None, False
i = 0
while i < len(argv):
    a = argv[i]
    if a == "--tree" and i + 1 < len(argv):
        tree = Path(argv[i + 1]); i += 2
    elif a == "--cells" and i + 1 < len(argv):
        sel = [c for c in argv[i + 1].split(",") if c]; i += 2
    elif a == "--expect-fail":
        expect_fail = True; i += 1
    else:
        print(f"UNRUN  인자 오류: {a}"); sys.exit(2)


class Fail(Exception):
    pass


def read(rel):
    p = tree / rel
    try:
        return p.read_text(encoding="utf-8")
    except OSError as e:
        raise Fail(f"읽기 실패 {rel}: {type(e).__name__}")


def headings(lines):
    """(줄 번호, 레벨, 제목) — ``` 코드 펜스 안의 `# …`(bash 주석)는 헤딩이 아니다."""
    fence = False
    for k, ln in enumerate(lines):
        if ln.lstrip().startswith("```"):
            fence = not fence
            continue
        m = None if fence else re.match(r"^(#{1,6})\s+(.*)$", ln)
        if m:
            yield k, len(m.group(1)), m.group(2)


def section(text, title, rel=""):
    """제목에 title 이 들어간 첫 헤딩부터 같은 레벨 이상의 다음 헤딩 직전까지."""
    lines = text.split("\n")
    hs = list(headings(lines))
    for idx, (k, lvl, name) in enumerate(hs):
        if title in name:
            end = next((k2 for k2, l2, _ in hs[idx + 1:] if l2 <= lvl), len(lines))
            return "\n".join(lines[k:end])
    raise Fail(f"절 없음 '{title}' {rel}")


def need(text, tokens, where):
    miss = [t for t in tokens if t not in text]
    if miss:
        raise Fail(f"{where} 에 없음: {', '.join(miss)}")


def order_in(rel, title, first, then):
    sec = section(read(rel), title, rel)
    a, b = sec.find(first), sec.find(then)
    if a < 0 or b < 0 or a > b:
        raise Fail(f"{rel} § {title}: '{first}' 가 '{then}' 앞에 없다(위치 {a} · {b})")


GPT_DROP = re.compile(r"GPT[^\n]*(생략|미호출)|(생략|미호출)[^\n]*GPT")
GPT_KEEP = re.compile(r"생략 금지|생략 불가")


def absent(rel, phrases):
    t = read(rel)
    hit = [ph for ph in phrases if ph in t]
    if hit:
        raise Fail(f"{rel} 에 옛 문구: {', '.join(hit)}")


def absent_in(text, phrases, where):
    hit = [ph for ph in phrases if ph in text]
    if hit:
        raise Fail(f"{where} 에 옛 문구: {', '.join(hit)}")


# ── 셀 ────────────────────────────────────────────────────────────────────────
STAGE = ("skills/fz-plan/SKILL.md", "skills/fz-code/SKILL.md", "skills/fz-fix/SKILL.md", "skills/fz-review/SKILL.md")   # 만들거나 고치는 단계 — 다른 눈이 본다
DEEP = {"skills/fz-discover/SKILL.md": "discover-adversarial.js", "skills/fz-search/SKILL.md": "search-cross-verify.js",
        "modules/peer-review-workflow.md": "peer-review.js"}   # --deep 이 부르는 스크립트의 자리


def live_docs():
    return sorted(list((tree / "skills").rglob("*.md")) + list((tree / "modules").rglob("*.md")) + list((tree / "guides").glob("*.md"))
                  + list((tree / "templates").glob("*.md")))


def cell_module():
    m = read("modules/mode-gate.md")
    for h in ("흐름", "몇 명이 보나", "브리프", "지적 닫기", "깊은 실행", "기록", "effort", "사용자 결정"):
        if not re.search(rf"^## {re.escape(h)}\s*$", m, re.M):
            raise Fail(f"mode-gate.md 절 없음: {h}")
    need(section(m, "흐름"), ["만들지 않은 쪽이 한 번", "검증은 줄이지 않는다", "Coverage", "없어진 인자"], "§ 흐름")
    need(section(m, "몇 명이 보나"), ['mode_gate.py" eyes --diff', "--recheck", "check_evidence_slots.py", "[검증 불능", "[fresh-context: claude]"], "§ 몇 명이 보나")
    need(section(m, "브리프"), ["fz:review-correctness", "fz:arch-lens", "fz:plan-structure"], "§ 브리프")
    need(section(m, "지적 닫기"), ["고침", "닫음", "물음", "check_evidence_slots.py"], "§ 지적 닫기")
    need(section(m, "깊은 실행"), ["--deep", "크기로 권하거나 묻지 않는다", *sorted(set(DEEP.values()))], "§ 깊은 실행")
    missing = [a for a in ("review-correctness", "arch-lens", "plan-structure") if not (tree / "agents" / f"{a}.md").is_file()]
    if missing:
        raise Fail(f"브리프가 띄우는 에이전트 정의가 없다: {', '.join(missing)}")


def cell_eyes():
    """만들거나 고치는 단계마다 다른 눈의 정본을 가리키고, 끈 세션의 갈래가 '표기만' 으로 끝나지 않는다."""
    for rel in STAGE:
        need(read(rel), ["modules/mode-gate.md", "새 Claude", "[GPT 미사용"], rel)
    rel = "skills/fz-review/SKILL.md"
    need(read(rel), ['mode_gate.py" eyes --diff', "--recheck", "fz:review-correctness", "fz:arch-lens"], rel)
    need(section(read("skills/fz-plan/SKILL.md"), "Phase 2", "fz-plan"), ["fz:plan-structure", "gpt-choice.sh"], "fz-plan § Phase 2")
    need(read("skills/fz-peer-review/SKILL.md"), ['mode_gate.py" eyes --diff', "--gpt-unavailable"], "fz-peer-review")
    m85 = re.search(r"^8\.5\..*?(?=^9\.)", read("skills/fz-code/SKILL.md"), re.M | re.S)
    if not m85 or "fz-review" not in m85.group(0):
        raise Fail("fz-code 8.5 가 이어지는 fz-review 로 넘기는 갈래를 말하지 않는다")


# 없어진 방식 — 인자 · 절 · 하위 명령. `[옛 이름]` 이 든 줄은 없어졌다고 알리는 줄이라 센다 하지 않는다.
#   fz-pr-digest 의 `--light` 는 해설 분량 옵션이라 뺀다. 이 fixture 와 이력(experiment-log · promotion-ledger)은 대상이 아니다
OLD = re.compile(r"light · full|full 모드|light 모드|--(team|solo)\b|TEAM 모드|SOLO 모드|2-모드 시스템|추천 (full|light)|"
                 r"§ (언제 묻나|신호어 표|스킬별 light · full|GPT 는 모드와 독립)|mode_gate\.py\"? (plan|review|peer|code|fix|discover)\b")
OLD_SKIP = {"modules/experiment-log.md", "modules/promotion-ledger.md"}


def cell_no_old_mode():
    hit = []
    for p in live_docs():
        rel = p.relative_to(tree).as_posix()
        if rel in OLD_SKIP or rel.endswith("references/rationale.md"):
            continue
        hit += [f"{rel}:{i}" for i, ln in enumerate(p.read_text(encoding="utf-8").split("\n"), 1) if OLD.search(ln) and "[옛 이름]" not in ln]
    if hit:
        raise Fail(f"없어진 방식의 표기 {len(hit)}곳: {', '.join(hit[:20])}")
    for p in sorted((tree / "skills").glob("*/SKILL.md")):
        m = re.search(r"^argument-hint:.*(?:\n[ \t]+.*)*", frontmatter(p.read_text(encoding="utf-8")), re.M)
        rel = p.relative_to(tree).as_posix()
        if m and re.search(r"\b(light|full)\b|--(solo|team)\b", m.group(0).replace("--light", "").replace("--full", "" if rel == "skills/fz-skill/SKILL.md" else "--full")):   # fz-skill 의 --full = optimize 의 전체 eval 루프(모드가 아니다)
            raise Fail(f"{rel} argument-hint 에 없어진 인자가 남았다")


def cell_deep_only():
    """Workflow 를 부르는 자리는 깊은 실행 넷 + 가이드의 공용 swarm 뿐이고, 그 문서는 --deep 을 조건으로 말한다."""
    call = re.compile(r"Workflow\(\{ scriptPath: '\{WORK_DIR\}/([\w-]+\.js)'")
    for rel, js in DEEP.items():
        if js not in call.findall(read(rel)):
            raise Fail(f"{rel} 에 {js} 호출이 없다")
    for rel in ("skills/fz-discover/SKILL.md", "skills/fz-search/SKILL.md"):
        if not re.search(r"^#+ .*`--deep`", read(rel), re.M):
            raise Fail(f"{rel} 의 Workflow 절 제목이 --deep 조건을 말하지 않는다")
    used = {js for p in live_docs() for js in call.findall(p.read_text(encoding="utf-8"))}
    gone = sorted(js for js in used if not (tree / "workflows" / js).is_file())
    if gone:
        raise Fail(f"없는 워크플로를 부른다: {', '.join(gone)}")
    for rel in STAGE:
        if call.search(read(rel)):
            raise Fail(f"{rel} 가 Workflow 를 부른다 — 만드는 일은 Lead 가 한다")


def cell_peer_tier():
    rel = "modules/peer-review-tiers.md"
    sec = section(read(rel), "깊이 선택", rel)
    need(sec, ["mode_gate.py\" depth --options='", "tier.txt", "rationale:", "notice"], f"{rel} § 깊이 선택")
    for pat in (r"TIER=\$\(\(\s*TIER\s*\+", r"SIGNIFICANT_LINES", r"TIER_DELTA", r"--recommended"):
        if re.search(pat, sec):
            raise Fail(f"{rel} § 깊이 선택 에 크기로 정하는 판정이 남았다: /{pat}/")


# Workflow 를 부르는 곳 — 준비 사이트(tests/fixtures/workflow-prep/copy-cmp --cells sites · workflow-contract = swarm 정본 사이트)
EFFORT_SITES = [*DEEP, "skills/fz-pr-digest/SKILL.md", "modules/workflow-contract.md"]
EFFORT_RE = re.compile(r"`?effort`?[^\n]*(lead-effort|mode_gate\.py)")


def cell_effort_args():
    miss = [rel for rel in EFFORT_SITES if not EFFORT_RE.search(read(rel))]
    if miss:
        raise Fail(f"Workflow args 에 lead-effort 출처 effort 가 없다: {', '.join(miss)}")


def cell_effort_docs():
    for rel in ("guides/skill-authoring.md", "guides/model-guide.md", "modules/peer-review-tiers.md", "modules/native-agents.md"):
        need(read(rel), ["Lead 세션 effort"], rel)
    absent("CLAUDE.md", ["워크플로 콜 명시 `xhigh` 유지"])


def cell_fz():
    fz = read("skills/fz/SKILL.md")
    need(fz, ["modules/mode-gate.md", "Phase 4", "gpt-choice.sh"], "skills/fz/SKILL.md")
    absent("skills/fz/SKILL.md", ["modules/complexity.md", "modules/team-registry.md", "5차원"])
    absent("modules/fz-pipeline-proposal.md", ["TEAM", "SOLO"])


PERMS = {  # 스킬 → (python3 scripts, gpt-choice) 필요 여부 — 계획 S7 표
    "fz-review": (1, 1), "fz-plan": (1, 1), "fz-peer-review": (1, 1), "fz-code": (1, 1), "fz-fix": (1, 1),
    "fz-discover": (1, 1), "fz-search": (1, 0), "fz-pr-digest": (1, 0), "fz": (1, 1),
}


def frontmatter(text):
    m = re.match(r"\A---\n(.*?)\n---\n", text, re.S)
    if not m:
        raise Fail("frontmatter 없음")
    return m.group(1)


def cell_perms():
    miss = []
    for skill, (py, gc) in PERMS.items():
        fm = frontmatter(read(f"skills/{skill}/SKILL.md"))
        if py and "Bash(python3 ${CLAUDE_PLUGIN_ROOT}/scripts/*)" not in fm:
            miss.append(f"{skill}: python3 scripts")
        if gc and "Bash(bash ${CLAUDE_PLUGIN_ROOT}/scripts/gpt-choice.sh*)" not in fm:
            miss.append(f"{skill}: gpt-choice")
    if miss:
        raise Fail("frontmatter 권한 없음 — " + ", ".join(miss))


SIGNAL = re.compile(r"그냥|가볍게|단순|빠르게|확인해줘|한 번 봐줘|해도 돼\?|맞아\?")
A1 = re.compile(r"effort\s*:\s*['\"]")


def signal_copy(line):
    return len(SIGNAL.findall(line)) >= 4


def author_paths(t):
    """A6 — 출하 폴더에서 실행자 홈 경로를 담은 파일(트리 상대 경로).
    홈 경로는 실행 시점에 구한다 — 저자 경로를 이 파일에 리터럴로 두면 검사기 자신이 그 경로를 싣는다.
    바이트코드 캐시는 출하되지 않고(.gitignore) 컴파일한 소스의 절대 경로를 담는다 — 읽으면 홈 아래 저장소에서 늘 걸린다(F-1201)."""
    me = f"{Path.home()}/"
    return [p.relative_to(t).as_posix() for d in ("skills", "modules", "guides", "scripts", "workflows", "agents")
            for p in (t / d).rglob("*") if p.is_file() and "__pycache__" not in p.parts and p.suffix != ".pyc"
            and me in p.read_text(encoding="utf-8", errors="replace")]


def cell_a6_cache():
    """A6 판정 함수의 두 경계(F-1201) — 합성 트리라 --tree 와 무관하다(--expect-fail 기본 목록에서 뺀다).
    음성: 캐시(__pycache__/*.pyc)에만 홈 경로 → 걸리지 않는다. 양성: 출하 소스에 홈 경로 → 그 파일 하나만 걸린다."""
    import tempfile
    with tempfile.TemporaryDirectory() as d:
        t = Path(d)
        (t / "scripts" / "__pycache__").mkdir(parents=True)
        (t / "scripts" / "__pycache__" / "x.cpython-314.pyc").write_text(f"{Path.home()}/x\n", encoding="utf-8")
        (t / "scripts" / "y.pyc").write_text(f"{Path.home()}/y\n", encoding="utf-8")
        if author_paths(t):
            raise Fail(f"A6 경계 음성: 바이트코드 캐시를 읽는다 — {author_paths(t)}")
        (t / "scripts" / "zz_author.py").write_text(f"# {Path.home()}/p\n", encoding="utf-8")
        got = author_paths(t)
        if got != ["scripts/zz_author.py"]:
            raise Fail(f"A6 경계 양성: 출하 소스의 홈 경로를 {got} 로 잡았다(기대 scripts/zz_author.py)")


TREE_FREE = {"a6-cache"}   # 합성 입력만 재는 셀 — 옛 트리 음성 대조(--expect-fail)의 기본 목록에 넣지 않는다


def cell_anti():
    # 판정 함수 자체의 대조 — 위반 문구는 잡고 정상 문구는 통과시켜야 한다
    controls = [
        (bool(A1.search("{ effort: 'xhigh' }")), True), (bool(A1.search("{ effort: EFFORT }")), False),
        (bool(GPT_DROP.search("- GPT 교차 검증 생략")) and not GPT_KEEP.search("- GPT 교차 검증 생략"), True),
        (bool(GPT_DROP.search("GPT 리뷰 생략 금지")) and not GPT_KEEP.search("GPT 리뷰 생략 금지"), False),
        (signal_copy('"그냥/가볍게/단순/빠르게"'), True), (signal_copy('"가볍게 봐줘"'), False),
    ]
    bad = [i for i, (got, want) in enumerate(controls) if got != want]
    if bad:
        raise Fail(f"anti 판정 함수 대조 실패: {bad}")
    wf = tree / "workflows"
    js = sorted(wf.glob("*.js")) if wf.is_dir() else []
    if not js:
        raise Fail("workflows/*.js 없음")
    a1 = [f"{p.name}:{i}" for p in js for i, ln in enumerate(p.read_text(encoding="utf-8").split("\n"), 1) if A1.search(ln)]
    if a1:
        raise Fail(f"A1 effort 리터럴: {', '.join(a1[:3])}")
    copies = []
    for p in sorted(list((tree / "skills").glob("*/SKILL.md")) + list((tree / "modules").rglob("*.md"))):
        rel = p.relative_to(tree).as_posix()
        if rel == "modules/lead-action-default.md":   # 신호어 정본
            continue
        copies += [f"{rel}:{i}" for i, ln in enumerate(p.read_text(encoding="utf-8").split("\n"), 1) if signal_copy(ln)]
    if copies:
        raise Fail(f"A3 신호어 목록 사본: {', '.join(copies[:3])}")
    home = author_paths(tree)
    if home:
        raise Fail(f"A6 저자 경로: {', '.join(home[:3])}")
    mg = read("scripts/mode_gate.py")
    if re.search(r"\b\d+(\.\d+)?\s*(분|min)\b", mg):
        raise Fail("A6 mode_gate.py 에 분 단위 소요 상수")


def cell_gpt_off():
    rel = "modules/gpt-strategy.md"
    doc = read(rel)
    need(section(doc, "GPT 미사용 (off · CLI 없음)", rel), ["exit 18", "GPT-OFF", "--gpt-unavailable", "Gate 2", "--model off", "[GPT 미사용"], f"{rel} § GPT 미사용")
    absent(rel, ["light 모드는 GPT 를 부르지 않는다"])


def cell_gpt_cond():
    """GPT 단계의 실행 여부는 단계 직전 decide 한 줄로만 정한다 — 스킬이 스스로 생략하지 않는다."""
    for rel in STAGE:
        doc = read(rel)
        need(doc, ["gpt-choice.sh", "decide"], rel)
        bad = [ln for ln in doc.split("\n") if GPT_DROP.search(ln) and not GPT_KEEP.search(ln)]
        if bad:
            raise Fail(f"{rel} 에 GPT 생략 지시: {bad[0][:80]}")
    absent("skills/fz-fix/SKILL.md", ["[--gpt]", "--gpt 옵션"])


CELLS = {
    "module": cell_module,
    "eyes": cell_eyes,
    "no-old-mode": cell_no_old_mode,
    "deep-only": cell_deep_only,
    "peer-tier": cell_peer_tier,
    "effort-args": cell_effort_args,
    "effort-docs": cell_effort_docs,
    "fz": cell_fz,
    "perms": cell_perms,
    "anti": cell_anti,
    "a6-cache": cell_a6_cache,
    "gpt-off": cell_gpt_off,
    "gpt-cond": cell_gpt_cond,
}

names = sel if sel is not None else [n for n in CELLS if not (expect_fail and n in TREE_FREE)]
unknown = [n for n in names if n not in CELLS]
if unknown:
    print(f"UNRUN  모르는 셀: {', '.join(unknown)} — 등록: {', '.join(CELLS)}"); sys.exit(2)
ok_cells, fail_cells = [], []
for n in names:
    try:
        CELLS[n]()
        print(f"WIRING-OK {n}"); ok_cells.append(n)
    except Fail as e:
        print(f"WIRING-FAIL {n}: {e}"); fail_cells.append(n)
if expect_fail:
    if ok_cells:
        print(f"음성 대조 실패 — 옛 트리에서 통과한 셀: {', '.join(ok_cells)}"); sys.exit(1)
    print(f"음성 대조 통과 — 선택 셀 {len(fail_cells)} 개 전부 FAIL (대상 {tree})"); sys.exit(0)
print(f"실행 방식 배선 {'실패 ' + str(len(fail_cells)) + '셀' if fail_cells else '전건 통과'} ({len(names)} 셀 · 대상 {tree})")
sys.exit(1 if fail_cells else 0)
PY
