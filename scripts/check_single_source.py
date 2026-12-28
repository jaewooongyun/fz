#!/usr/bin/env python3
# lint:no-root-anchor — 루트를 `--root` 로 받는다(기본값은 이 파일 기준 부모 상수).
"""같은 사실이 **한 곳에서만 선언**되는지 검사한다 (C4 / N10·S9 잔여).

⛔ 왜 필요한가: *"TEAM 메커니즘 일몰은 확산 판정 시 결정"* 이 스킬 3곳에 **같은 문장으로
   복제**돼 있었다. 결정 주체도 시점도 없는 미결이 세 벌로 흩어지면 어느 쪽을 고쳐야 하는지가
   문서에 없다. 통합 후에도 **재복제를 막는 것은 절차가 아니라 검사**다.

판정은 **정수 단언**이다 — 부분 문자열 존재로 판단하지 않는다. "있다/없다" 는 몇 벌인지를
말해주지 않으므로, 두 벌로 늘어난 것을 놓친다.

  canonical 선언 수 == 1   (0 이면 정본 소실 · 2+ 면 정본이 갈렸다)
  consumer 선언 수  == 0   (소비자는 **가리키기만** 한다)
  consumer 언급이 있으면 그 줄이 정본을 **참조**해야 한다

exit: 0=충족 · 1=위반 · 2=측정 실패(⛔ 통과 아님)
"""
from __future__ import annotations

import argparse
import os
import pathlib
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import operating_docs   # noqa: E402 — 형제 모듈(운영 문서 글롭의 한 곳)

OK, VIOLATION, UNRUN = 0, 1, 2
DEFAULT_ROOT = pathlib.Path(__file__).resolve().parent.parent

# ⛔ 사실 하나가 표의 한 행이다. 새 사실을 넣을 때 코드가 아니라 이 표만 늘린다.
FACTS = [
    {
        "name": "TEAM 메커니즘 일몰 (결정 완료 2026-09-25)",
        "canonical_file": "modules/promotion-ledger.md",
        # 정본은 **heading** 으로 센다 — 산문 언급이 정본으로 오인되지 않게
        "canonical_re": r"^##\s*결정 완료 — TEAM 메커니즘 일몰",
        "consumer_globs": ["skills/*/SKILL.md", "skills/*/*/*.md", "guides/*.md"],
        # 소비자에 있으면 **재복제**인 선언 문구
        "declaration_re": r"확산 판정 시 결정",
        # 소비자가 정본을 가리키는 형태
        "reference_re": r"promotion-ledger\.md",
        "mention_re": r"TEAM 일몰",
    },
    {
        # 진행 감시 기본값의 소유자는 래퍼 하나다 — 레지스트리 · resolver · 정문은 값을 갖지 않는다(Z-02 idle_timeout)
        "name": "GPT 진행 감시 기본 900초 (FZ_GPT_IDLE_SEC)",
        "canonical_file": "scripts/gpt-exec.sh",
        "canonical_re": r'^IDLE_SEC="\$\{FZ_GPT_IDLE_SEC:-900\}"\s*$',
        "consumer_globs": ["scripts/gpt-kinds.json", "scripts/gpt_kinds.py", "scripts/gpt-call.sh"],
        "declaration_re": r'FZ_GPT_IDLE_SEC:-[0-9]|"idle[_a-z]*"\s*:|\bIDLE_SEC=',
        "reference_re": r"gpt-exec\.sh",
        "mention_re": r"FZ_GPT_IDLE_SEC",
    },
    {
        # 독립 첫 패스 총 시간 상한의 소유자는 런처 하나다(Z-02 total_timeout · 측정 manifest override 는 E8)
        "name": "GPT 독립 첫 패스 총 시간 기본 1800초 (--timeout)",
        "canonical_file": "scripts/gpt_independent.sh",
        "canonical_re": r"\bTIMEOUT=1800\b",
        "consumer_globs": ["scripts/gpt-kinds.json", "scripts/gpt_kinds.py", "scripts/gpt-call.sh"],
        "declaration_re": r'"timeout"\s*:|\bTIMEOUT=[0-9]|--timeout\s+[0-9]',
        "reference_re": r"gpt_independent\.sh",
        "mention_re": r"--timeout",
    },
    {
        # 재검증 라운드 상한의 소유자는 판정기 하나다 — 정본 절(modules/cross-validation.md)이 표로 보이고 스킬 · 모듈 · 정문은 가리키기만
        "name": "GPT 재검증 라운드 상한 (gpt_rounds.py FAMILY_CAP)",
        "canonical_file": "scripts/gpt_rounds.py",
        "canonical_re": r"^FAMILY_CAP = ",
        "consumer_globs": ["scripts/gpt-call.sh", "scripts/gpt_kinds.py", "scripts/gpt-kinds.json", "skills/*/SKILL.md",
                           operating_docs.SKILL_REFS, operating_docs.MODULES, "guides/*.md"],
        # 재복제 = 계열 상한 사전을 다시 쓰는 코드 선언 — 정본 절의 산문 표는 선언이 아니라 그 값의 문서다
        "declaration_re": r"\bFAMILY_CAP\s*=|[\"'](verify|independent|contract)[\"']\s*:\s*\d",
        "reference_re": r"gpt_rounds\.py|재검증 라운드 상한",
        "mention_re": r"FAMILY_CAP",
    },
    {
        # 시험 건수는 실행이 찍는다 — 수를 적은 사본은 셀을 더할 때마다 낡는다
        "name": "fz-guard 자체 시험 건수 (실행이 찍는 값)",
        "canonical_file": "mods/fz-guard/hooks/guard.py",
        "canonical_re": r"^\s+--self-test\s+합성 입력 케이스마다",
        "consumer_globs": ["mods/fz-guard/*.md", "scripts/health-check.sh", "README.md", "docs/*.md"],
        "declaration_re": r"(?:guard(?!_test)[^\n]{0,120}|--self-test[^\n]{0,40})(?:\b\d{2,} ?케이스|케이스 \d{2,}개)",
        "reference_re": r"--self-test|self-test",
        "mention_re": r"합성 (?:입력 )?케이스",
    },
    {
        # 독립 플랜은 조건 없는 기본이다 — 특정 실행에서만 돈다고 적은 사본이 나머지 실행을 빠뜨리게 한다
        "name": "fz-plan 독립 플랜은 조건 없는 기본",
        "canonical_file": "skills/fz-plan/SKILL.md",
        "canonical_re": r"^### 1a\. 독립 플랜 띄우기 \(GPT 켬 — 기본\)",
        "consumer_globs": [operating_docs.MODULES, "guides/*.md", "skills/fz/SKILL.md", "skills/fz-gpt/SKILL.md"],
        "declaration_re": r"독립 (?:플랜|첫 패스)(?:은|는) (?:full|깊은 실행) ?에서",
        "reference_re": r"fz-plan 1a|기본",
        "mention_re": r"fz-plan[^|\n]{0,20}독립 플랜",
    },
    {
        # 워크플로별 호출 수는 각 스크립트 머리 주석이 갖는다 — 구조 문서는 단계 모양만 적는다
        "name": "워크플로 호출 수 (각 스크립트 머리 주석)",
        "canonical_file": "workflows/peer-review.js",
        "canonical_re": r"^//\s+budget 가드: .*\bcall\b",
        "consumer_globs": ["docs/architecture.md", "README.md"],
        "declaration_re": r"\d(?:[ ·~\d-]|or|agent )*(?:calls?(?![a-z])|콜(?!드|백))|호출 \d+회",
        "reference_re": r"머리 주석",
        "mention_re": r"호출 수",
    },
    {
        # 단계를 더하면 이 행의 정본 꼴이 먼저 어긋난다 — 그때 소비자 표기를 함께 고친다
        "name": "Exhaustive Impact Scan 단계 (a~g)",
        "canonical_file": "modules/plan-deep-planning.md",
        "canonical_re": r"아래 단계\(a~g\)를 수행한다",
        "consumer_globs": ["workflows/*.js", "agents/*.md", "skills/*/SKILL.md", operating_docs.SKILL_REFS, operating_docs.MODULES],
        "declaration_re": r"Impact Scan(?: 단계)?[ (]*(?:a ?[-~] ?(?!g(?![a-z]))[a-z](?![a-z])|\d+ ?단계)",
        "reference_re": r"a~g|plan-deep-planning\.md",
        "mention_re": r"Exhaustive Impact Scan",
    },
    {
        # 격리 방식을 바꾸면 이 절 하나만 고친다 — 옛 권한 인자 · 신뢰 설정을 시키는 사본은 실제 동작과 반대가 된다
        "name": "GPT 호출 격리 방식 (허용 목록 권한 프로필)",
        "canonical_file": "modules/fz-gpt-bash-hygiene.md",
        "canonical_re": r"^### 격리 호출 \(허용 목록 권한 프로필",
        "consumer_globs": [operating_docs.MODULES, "guides/*.md", "skills/*/SKILL.md", operating_docs.SKILL_REFS, "README.md", "docs/*.md"],
        "declaration_re": r'sandbox_mode ?= ?"read-only"|(?:--sandbox[ =]|(?<![\w-])-s )read-only(?!`? ?(?:(?:를|을|는|은) (?:\S+ )?(?:붙이|쓰|넘기|주|적)지 않|금지))|\btrust_level(?: ?= ?"trusted"| 확인)|전 디스크 읽기 허용|디스크 전체(?:를 읽어| 읽기에서)',
        "reference_re": r"격리 호출|fz-gpt-bash-hygiene",
        "mention_re": r"역할별 샌드박스",
    },
    {
        # 삭제 금지의 예외가 문서마다 조금씩 다르게 적히면 넓은 쪽이 지울 근거가 된다 — 문단은 하나만 두고 나머지는 '보충 3a' 를 가리킨다
        "name": "트리밍 예외 셋 (보충 3a)",
        "canonical_file": "guides/prompt-optimization.md",
        "canonical_re": r"^\*\*예외 셋 — 왼쪽 칸이라도 줄일 수 있다\*\*",
        "consumer_globs": ["skills/**/*.md", operating_docs.MODULES, "guides/*.md"],
        "declaration_re": r"예외 셋 — 왼쪽 칸|검사가 강제하게 된 규칙의 산문|표본이 쌓인 뒤에도 열림이 0",
        "reference_re": r"보충 3a",
        "mention_re": r"예외 셋",
    },
]


def read(q: pathlib.Path) -> str:
    return q.read_text(encoding="utf-8", errors="replace")


def audit(root: pathlib.Path, facts: list | None = None) -> dict:
    v, unread, rows = [], [], []
    for f in (FACTS if facts is None else facts):
        cf = root / f["canonical_file"]
        if not cf.is_file():
            # ⛔ 정본 파일 부재는 "위반 0건" 이 아니라 측정 실패다
            unread.append(f"{f['canonical_file']} 부재 — {f['name']} 판정 불가")
            continue
        can_n = len(re.findall(f["canonical_re"], read(cf), re.M))

        decl_n, mention_lines, decl_where = 0, [], []
        for g in f["consumer_globs"]:
            for q in sorted(root.glob(g)):
                if q.resolve() == cf.resolve():
                    continue          # 정본 자신은 소비자가 아니다
                try:
                    t = read(q)
                except OSError as e:
                    unread.append(f"{q.relative_to(root).as_posix()}: {type(e).__name__}")
                    continue
                for i, ln in enumerate(t.splitlines(), 1):
                    if re.search(f["declaration_re"], ln):
                        # ⛔ 여기서 위반을 쌓지 않는다 — **위치만** 모은다. 줄마다 위반을 넣으면
                        #    아래 정수 단언이 죽은 로직이 되고(어블레이션에서 제거해도 통과했다),
                        #    계획이 요구한 *"정수로 단언"* 이 형식만 남는다.
                        decl_n += 1
                        decl_where.append(f"{q.relative_to(root).as_posix()}:{i}")
                    elif re.search(f["mention_re"], ln) and not re.search(f["reference_re"], ln):
                        mention_lines.append(f"{q.relative_to(root).as_posix()}:{i}")

        # ⛔ **정수 단언** — 존재 여부가 아니라 개수다
        if can_n != 1:
            v.append(f"정본 선언 수 {can_n} (기대 1) — 0 이면 소실, 2+ 면 정본이 갈렸다: {f['canonical_file']}")
        if decl_n != 0:
            v.append(f"소비자 선언 수 {decl_n} (기대 0) — 재복제: {', '.join(decl_where[:5])}"
                     + (" …" if len(decl_where) > 5 else "")
                     + f" (정본: {f['canonical_file']})")
        rows.append({"name": f["name"], "canonical": can_n, "consumer": decl_n,
                     "bare_mentions": mention_lines})
    return {"violations": v, "unread": unread, "rows": rows}


def main() -> int:
    ap = argparse.ArgumentParser(description="단일 출처 검사 (정수 단언)")
    ap.add_argument("--root", type=pathlib.Path, default=DEFAULT_ROOT)
    ap.add_argument("--strict-mentions", action="store_true",
                    help="정본을 참조하지 않는 맨 언급도 위반으로 센다 (기본: 보고만)")
    ap.add_argument("--self-test", action="store_true")
    args = ap.parse_args()
    if args.self_test:
        return self_test()
    try:
        r = audit(args.root)
    except OSError as e:
        print(f"UNRUN: {type(e).__name__}: {e} (⛔ 통과 아님)")
        return UNRUN
    if r["unread"]:
        # ⛔ 읽기 오류는 판정과 **분리**한다 — 섞으면 못 읽은 것이 '위반 없음' 이 된다
        print(f"UNRUN: 읽지 못한 대상 {len(r['unread'])}건 (⛔ 통과 아님)")
        for x in r["unread"]:
            print(f"  {x}")
        return UNRUN
    for row in r["rows"]:
        print(f"{row['name']}: canonical={row['canonical']} consumer={row['consumer']}")
        if row["bare_mentions"]:
            print(f"  ⚠️ 정본 미참조 맨 언급 {len(row['bare_mentions'])}건: "
                  + ", ".join(row["bare_mentions"][:4]) + (" …" if len(row["bare_mentions"]) > 4 else ""))
            if args.strict_mentions:
                r["violations"].append(f"{row['name']}: 정본 미참조 언급 {len(row['bare_mentions'])}건")
    for x in r["violations"]:
        print(f"  ⛔ {x}")
    if r["violations"]:
        print(f"VIOLATION {len(r['violations'])}건")
        return VIOLATION
    print("PASS")
    return OK


# ── self-test ───────────────────────────────────────────────────────────────
def self_test() -> int:
    import shutil
    import tempfile
    passed, fails = 0, []

    def mk(canon_text, skill_text):
        d = pathlib.Path(tempfile.mkdtemp(prefix="fz-ss-"))
        (d / "modules").mkdir()
        (d / "skills" / "fz-x").mkdir(parents=True)
        (d / "guides").mkdir()
        if canon_text is not None:
            (d / "modules" / "promotion-ledger.md").write_text(canon_text, encoding="utf-8")
        (d / "skills" / "fz-x" / "SKILL.md").write_text(skill_text, encoding="utf-8")
        return d

    CANON = "# L\n\n## 결정 완료 — TEAM 메커니즘 일몰 (2026-09-25)\n\n본문\n"

    TEAM = [f for f in FACTS if f["name"].startswith("TEAM")]

    def case(name, canon, skill, want, needle=None, facts=TEAM, files=None):
        nonlocal passed
        d = mk(canon, skill)
        for rel, text in (files or {}).items():
            (d / rel).parent.mkdir(parents=True, exist_ok=True)
            (d / rel).write_text(text, encoding="utf-8")
        try:
            r = audit(d, facts)
            got = "UNRUN" if r["unread"] else ("VIOLATION" if r["violations"] else "PASS")
            pool = r["violations"] + r["unread"]
            if got != want:
                fails.append(f"{name}: {got} (기대 {want}) · {pool[:1]}")
            elif needle and not any(needle in x for x in pool):
                fails.append(f"{name}: 사유에 {needle!r} 없음 — {pool[:2]}")
            else:
                passed += 1
        finally:
            shutil.rmtree(d, ignore_errors=True)

    # ① 정본 1 · 소비자 0 → PASS
    case("single-source", CANON, "> TEAM 일몰 상태는 `modules/promotion-ledger.md` § 결정 완료 참조\n", "PASS")
    # ② ⛔ 소비자 재복제 → 위반 (개수로 잡는다)
    case("consumer-duplicate", CANON, "> TEAM 일몰은 확산 판정 시 결정한다\n", "VIOLATION", "소비자 선언 수 1")
    # ③ ⛔ 정본이 둘 → 정본이 갈렸다 (존재 여부로는 못 잡는다)
    case("canonical-split", CANON + "\n## 결정 완료 — TEAM 메커니즘 일몰 (사본)\n\n본문\n",
         "> TEAM 일몰 상태는 `modules/promotion-ledger.md` 참조\n", "VIOLATION", "정본 선언 수 2")
    # ④ ⛔ 정본 소실 → 0 도 1 이 아니다
    case("canonical-missing", "# L\n\n본문만\n",
         "> TEAM 일몰 상태는 `modules/promotion-ledger.md` 참조\n", "VIOLATION", "정본 선언 수 0")
    # ⑤ ⛔ 정본 파일 부재 → **미판정**. 위반 0건으로 인쇄하지 않는다
    case("canonical-file-absent", None, "> 본문\n", "UNRUN", "부재")
    # ⑥ 정본 미참조 맨 언급은 기본 **보고만** (위반 아님) — 경계를 고정한다
    case("bare-mention-reports-only", CANON, "> TEAM 일몰 경로로 대체됐다\n", "PASS")
    # ⑦~⑩ GPT 타임아웃 기본값 — 래퍼 · 런처만 갖는다. 정문 · resolver · 레지스트리가 값을 가지면 재복제다
    IDLE = [f for f in FACTS if "FZ_GPT_IDLE_SEC" in f["name"]]
    TOTAL = [f for f in FACTS if "--timeout" in f["name"]]
    wrap = {"scripts/gpt-exec.sh": 'IDLE_SEC="${FZ_GPT_IDLE_SEC:-900}"\n', "scripts/gpt-call.sh": "# 정문\n"}
    case("idle-single-source", None, "x\n", "PASS", facts=IDLE, files=wrap)
    case("idle-gate-redeclares", None, "x\n", "VIOLATION", "소비자 선언 수 1", facts=IDLE,
         files=dict(wrap, **{"scripts/gpt-call.sh": 'IDLE="${FZ_GPT_IDLE_SEC:-600}"\n'}))
    launcher = {"scripts/gpt_independent.sh": 'ARM="" TIMEOUT=1800 REQ=""\n', "scripts/gpt-kinds.json": '{"kinds": {}}\n'}
    case("total-registry-timeout-key", None, "x\n", "VIOLATION", "소비자 선언 수 1", facts=TOTAL,
         files=dict(launcher, **{"scripts/gpt-kinds.json": '{"kinds": {"k": {"timeout": 900}}}\n'}))
    case("total-canonical-changed", None, "x\n", "VIOLATION", "정본 선언 수 0", facts=TOTAL,
         files=dict(launcher, **{"scripts/gpt_independent.sh": 'ARM="" TIMEOUT=900 REQ=""\n'}))
    # ⑪~⑫ 재검증 라운드 상한 — 판정기만 계열 상한을 갖는다. 정문 · resolver · 레지스트리 · 문서가 그 사전을 다시 쓰면 재복제다
    CAP = [f for f in FACTS if "FAMILY_CAP" in f["name"]]
    rounds = {"scripts/gpt_rounds.py": 'FAMILY_CAP = {"verify": 3, "independent": 1, "contract": 2}\n', "scripts/gpt-call.sh": "# 정문\n"}
    case("cap-single-source", None, "x\n", "PASS", facts=CAP, files=rounds)
    case("cap-gate-redeclares", None, "x\n", "VIOLATION", "소비자 선언 수 1", facts=CAP,
         files=dict(rounds, **{"scripts/gpt-call.sh": 'CAP=\'{"verify": 3}\'\n'}))

    # 재복제 판정 사실 — 고친 문장은 통과하고, 고치기 전 문장을 되살리면 걸린다
    for key, canon_rel, canon_line, use_rel, ok_line, bad_line in (
            ("fz-guard 자체", "mods/fz-guard/hooks/guard.py", "  --self-test    합성 입력 케이스마다 `PASS <case>` 줄\n", "scripts/health-check.sh",
             "# fz-guard — self-test(합성 케이스) · 다른 시험은 합성 26건\n# 다른 시험 — 합성 입력 26 케이스\n# fz-other guard_test.sh — 합성 입력 26 케이스\n",
             "# guard.py --self-test — 합성 입력 153 케이스\n# guard.py --self-test — 케이스 249개\n# guard.py 합성 입력 153 케이스\n- `--self-test` — 합성 입력 249 케이스\nfz-guard 합성 입력 249 케이스 · fz-other 는 기본 꺼짐\n"),
            ("독립 플랜", "skills/fz-plan/SKILL.md", "### 1a. 독립 플랜 띄우기 (GPT 켬 — 기본)\n", "modules/g.md",
             "| /fz-plan | 1a → independent-plan (기본) |\nfz-plan 의 워커는 full 에서만 뜬다\n",
             "fz-plan 의 GPT 독립 플랜은 full 에서만 돈다\nfz-plan 의 독립 첫 패스는 full 에서만 돈다\n"),
            ("호출 수", "workflows/peer-review.js", "//   budget 가드: 해당 없음 — 6 call (가변 fan-out 없음)\n", "docs/architecture.md",
             "| peer-review.js | 병렬 → 교차 |\n판 0.67.2 · 콜드 스타트\n",
             "| peer-review.js | 병렬 → 교차 (3 or 6-call) |\n(5 calls)\n호출 5회\n6콜\n3~6 agent call\n6 call이다\n"),
            ("Impact Scan", "modules/plan-deep-planning.md", "아래 단계(a~g)를 수행한다:\n", "workflows/w.js",
             "// Exhaustive Impact Scan a~g\n// Exhaustive Impact Scan 단계(a~g)를 한다\n",
             "// Exhaustive Impact Scan a-f\n// Exhaustive Impact Scan a~f를 한다\n// Exhaustive Impact Scan 단계(a~f)\n// Exhaustive Impact Scan 6단계\n"),
            ("격리 방식", "modules/fz-gpt-bash-hygiene.md", "### 격리 호출 (허용 목록 권한 프로필)\n", "modules/g.md",
             "역할별 샌드박스는 없다 — `modules/fz-gpt-bash-hygiene.md` §8 격리 호출\n⛔ `--sandbox read-only` 를 직접 붙이지 않는다\n⛔ `-s read-only` 금지\n디스크 전체 읽기는 없다\n",
             "래퍼가 `-c sandbox_mode=\"read-only\"` 를 강제한다\n`sandbox_mode = \"read-only\"` 를 적는다\n`--sandbox=read-only` 를 붙인다\n30차 trust_level 확인 → 재시도\n프로필은 디스크 전체 읽기에서 HOME 만 막는다\n전 디스크 읽기 허용이다\n`--sandbox read-only` 를 강제해 파일 쓰기를 금지한다\n`--sandbox read-only` 로 돌아 파일을 고치지 않는다\n`-s read-only` 를 붙인다\n`trust_level = \"trusted\"` 로 둔다\n디스크 전체를 읽어 온다\n"),
            ("트리밍 예외 셋", "guides/prompt-optimization.md", "**예외 셋 — 왼쪽 칸이라도 줄일 수 있다**(fz 저장소 안에서만): (1) 검사가 강제하게 된 규칙의 산문.\n", "guides/skill-authoring.md",
             "위 3개는 보충 3a 의 예외 셋에 들 때만 줄인다.\n왼쪽 칸은 지우지 않는다.\n",
             "**예외 셋 — 왼쪽 칸이라도 줄일 수 있다**\n(1) 검사가 강제하게 된 규칙의 산문\n(2) 새 방식의 표본이 쌓인 뒤에도 열림이 0 인 것\n")):
        fact = [f for f in FACTS if key in f["name"]]
        for tag, line, want in (("current", ok_line, "PASS"), ("revived", bad_line, "VIOLATION")):
            case(f"{key}-{tag}", None, "x\n", want, f"소비자 선언 수 {len(bad_line.splitlines())} " if want == "VIOLATION" else None, facts=fact,
                 files={canon_rel: canon_line, use_rel: line})   # 되살린 줄은 하나도 빠짐없이 잡아야 한다
    # 하위 폴더로 옮긴 모듈과 스킬 references 도 소비자다
    SUB, REF = "modules/domains/x/a.md", "skills/s/references/r.md"
    for key, canon, bad_line, rels in (
            ("FAMILY_CAP", rounds, "FAMILY_CAP = 3\n", (SUB, REF)),
            ("독립 플랜", {"skills/fz-plan/SKILL.md": "### 1a. 독립 플랜 띄우기 (GPT 켬 — 기본)\n"}, "독립 플랜은 full 에서 돈다\n", (SUB,)),
            ("Impact Scan", {"modules/plan-deep-planning.md": "아래 단계(a~g)를 수행한다:\n"}, "Impact Scan 단계(a~f)\n", (SUB, REF)),
            ("격리 방식", {"modules/fz-gpt-bash-hygiene.md": "### 격리 호출 (허용 목록 권한 프로필)\n"}, "`-s read-only` 를 붙인다\n", (SUB, REF)),
            ("트리밍 예외 셋", {"guides/prompt-optimization.md": "**예외 셋 — 왼쪽 칸이라도 줄일 수 있다**\n"}, "검사가 강제하게 된 규칙의 산문\n", (SUB, REF))):
        case(f"{key}-subdir", None, "x\n", "VIOLATION", f"소비자 선언 수 {len(rels)} ", facts=[f for f in FACTS if key in f["name"]],
             files={**canon, **{rel: bad_line for rel in rels}})

    for f in fails:
        print(f"  FAIL {f}")
    total = passed + len(fails)
    print(f"self-test {passed}/{total} passed")
    return 0 if not fails else 1


if __name__ == "__main__":
    sys.exit(main())
