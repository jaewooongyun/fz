#!/usr/bin/env python3
"""measure_constraint_load.py — fz 제약 가이드 hot-path 로드 부하 계측 (COST 축).

목적: Opus 4.8 전환 이후 "강한 제약 가이드로 인한 성능 저하" 가설을 데이터로 검증하기
위한 1차 도구. 각 스킬이 참조하는 modules/guides의 글자÷4(토큰 수 아님)/라인 부하를 계측하고, 각 모듈의
operative(게이트/체크리스트/절차) vs justification(근거/인용/서사) 비율을 추정한다.

⛔ 한계 (정직성):
  1. COST ≠ REMOVAL-SAFETY. 본 도구는 "무엇이 비싼가"만 측정한다. "제거해도 에러가
     안 느는가"(VALUE 축)는 측정하지 못한다 — 그건 paired A/B + 회귀 라벨링이 필요하다.
     따라서 출력은 *제거 후보 우선순위*이지 *제거 정당화*가 아니다.
  2. (2026-07-25 P2로 부분 해소) 참조는 **floor(무조건) / ceiling(전체 정적)** 으로
     분리 계측한다. floor = 조건 마커 없는 참조만 = 그 스킬을 부르면 항상 드는 비용.
     ⛔ 단 floor도 **정적 판정**이다 — 조건 판정은 참조가 적힌 줄의 마커 휴리스틱이며
     (`CONDITIONAL_PAT`), 실제 런타임 로드는 대화 흐름에 따라 달라진다. 판정 근거는
     `--refs <skill>` 로 전수 감사할 것. 오분류 방향은 보수적(기본값 unconditional).
  3. operative/justification 분류는 휴리스틱(마커 기반)이다. 정밀 분류는 사람 검토 필요.
  4. (P2) floor 판정 휴리스틱의 알려진 한계 — `--refs`로 반증 가능하게 설계했다:
     (a) 조건이 **부모 줄**에 있으면 들여쓰기로 상속하지만, 산문 문단으로 떨어져 있으면 놓친다.
     (b) 버킷 판정은 참조 **직전 60자에서 가장 가까운 마커**가 이긴다 — 어순이 특이하면 오분류.
     (c) `## 모듈 참조` 표만 카탈로그로 인식한다. 다른 이름의 카탈로그 표는 load로 샌다.
     ⛔ 이 셋 다 **floor를 과대평가하는 방향**(안전측)으로 기운다. 과소평가보다 낫다.

사용:
  python3 scripts/measure_constraint_load.py [PLUGIN_ROOT]
  python3 scripts/measure_constraint_load.py --json          # 기계 판독용 JSON
  python3 scripts/measure_constraint_load.py --refs fz-plan  # 조건부 판정 근거 감사
  python3 scripts/measure_constraint_load.py --refs fz-plan --diff-refs BEFORE.md   # 이동 전 SKILL.md 와 무조건 참조 · floor 차(F-151)
  python3 scripts/measure_constraint_load.py --self-test
  python3 scripts/measure_constraint_load.py --sections modules/foo.md
  python3 scripts/measure_constraint_load.py [ROOT] --ceiling tests/fixtures/constraint-ceiling.json   # 동결값 대조
  python3 scripts/measure_constraint_load.py [ROOT] --freeze  tests/fixtures/constraint-ceiling.json   # 지금 값으로 동결
  python3 scripts/measure_constraint_load.py [ROOT] --freeze  tests/fixtures/constraint-ceiling.json --only skills_body/fz   # 그 항목만

상한(F-139 — floor 를 잰 뒤 6주 만에 +19~89% 자랐는데 측정만 하는 도구라 아무 게이트도 울리지 않았다):
  --ceiling FILE 은 네 범위를 동결값과 대조한다 — 스킬별 floor · 스킬 본문(SKILL.md 전문 — 줄 수 게이트는 긴 한 줄로
  우회된다) · agents/*.md 본문 · 워크플로 직접 프롬프트(workflows/*.js 의 문자열 리터럴). 단위는 모두 글자÷4 다.
  어느 하나라도 동결값 × (1 + headroom_pct/100) 을 넘거나 동결값에 없는 항목이 생기면 exit 1.
  ⛔ 상한을 올리는 것은 `--freeze` 로 **의도해서** 한다 — 판 전후 값은 리뷰 기록에 남긴다.
  exit: 0 상한 안 · 1 초과 · 2 동결 파일을 읽지 못함(⛔ 통과 아님)

근거: guides/harness-engineering.md §11 측정 지표 · Module Ablation 방법론. 본 도구는 그
프레임의 COST 축 계측기다. VALUE 축은 experiment-log.md Phase 5에 누적한다.
"""

from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import operating_docs   # noqa: E402 — 형제 모듈(운영 문서 글롭의 한 곳)

# ── operative(보존 대상) vs justification(강등 후보) 분류 휴리스틱 ──
# operative: 모델이 작업할 때 직접 따르는 지시 — 게이트/체크리스트/절차/표/금지·필수
OPERATIVE_PAT = re.compile(
    r"(⛔|✅|^\s*-\s*\[\s*\]|^\s*\d+\.\s|^\|)"  # 마커/체크박스/번호절차/표
    r"|(필수|의무|금지|MUST|Gate|게이트|Step\b|절차|체크리스트)",
    re.IGNORECASE,
)
# justification: 모델 실행에 불필요한 근거/인용/서사 — 유지보수자용
JUSTIFICATION_PAT = re.compile(
    r"(arxiv|ICLR|NeurIPS|ACL|Spotlight|논문|근거|출처|연구|왜\b|why\b"
    r"|Anthropic 실측|이론|프레임|배경|참조:)",
    re.IGNORECASE,
)


def est_tokens(text: str) -> int:
    """글자÷4 — 토큰 수가 아니다. 한국어 본문은 실제 토큰보다 작게 나온다 · 판 사이 상대 비교용."""
    return len(text) // 4


def js_string_chars(src: str) -> int:
    """JS 소스의 문자열 리터럴(' · " · `) 내용 글자 수 — 워크플로가 워커에게 보내는 직접 프롬프트의 대리값.

    - Note: 주석(`//` · `/* */`)은 건너뛴다. 정규식 리터럴은 코드로 본다 — 그 안의 따옴표가 문자열을 열면
      줄바꿈에서 닫히지 않은 ' · " 문자열을 버린다. 판 사이 **상대 비교**용이라 같은 규칙을 쓰는 것이 정확도보다 중요하다.
    """
    i, n, total = 0, len(src), 0
    while i < n:
        c = src[i]
        if src.startswith("//", i):
            j = src.find("\n", i)
            i = n if j < 0 else j + 1
        elif src.startswith("/*", i):
            j = src.find("*/", i + 2)
            i = n if j < 0 else j + 2
        elif c in "'\"`":
            j, buf = i + 1, 0
            while j < n and src[j] != c:
                if src[j] == "\\":
                    j += 2
                    buf += 1
                    continue
                if src[j] == "\n" and c != "`":
                    buf = -1
                    break
                j += 1
                buf += 1
            if buf > 0:
                total += buf
            i = j + 1
        else:
            i += 1
    return total


def classify_lines(text: str) -> dict:
    """파일 본문을 operative/justification/neutral로 분류 (라인 단위 휴리스틱)."""
    operative = justification = neutral = 0
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):  # 빈 줄/헤더는 neutral(구조)
            neutral += 1
            continue
        is_op = bool(OPERATIVE_PAT.search(raw))
        is_just = bool(JUSTIFICATION_PAT.search(line))
        if is_op and not is_just:
            operative += 1
        elif is_just and not is_op:
            justification += 1
        else:
            neutral += 1
    return {"operative": operative, "justification": justification, "neutral": neutral}


# 섹션 헤더가 reference-leaning(강등 후보)임을 시사하는 키워드
REFERENCE_HEADER_PAT = re.compile(
    r"(왜\b|배경|근거|이론|학술|상세\)|Phase \d|실측|트레이드오프|비용-품질"
    r"|정의|구성 요소|핵심 근거|매핑)",
    re.IGNORECASE,
)


def section_breakdown(md: Path) -> list[dict]:
    """파일을 ##/### 섹션으로 쪼개 각 섹션을 operative vs reference로 분류.

    line-keyword 휴리스틱의 과소계산을 보완: 섹션 헤더 + operative 마커 밀도로 판정.
    reference-leaning 섹션 = 강등 후보 (operative 마커 밀도 낮음 + 헤더가 근거/배경/상세형).
    """
    text = md.read_text(encoding="utf-8", errors="replace")
    sections: list[dict] = []
    cur = {"header": "(preamble)", "level": 0, "lines": [], "start": 1}
    for i, raw in enumerate(text.splitlines(), 1):
        m = re.match(r"^(#{2,3})\s+(.*)", raw)
        if m:
            sections.append(cur)
            cur = {"header": m.group(2).strip(), "level": len(m.group(1)), "lines": [], "start": i}
        else:
            cur["lines"].append(raw)
    sections.append(cur)

    out = []
    for s in sections:
        body = [ln for ln in s["lines"]]
        n = len(body) or 1
        op_markers = sum(1 for ln in body if OPERATIVE_PAT.search(ln))
        op_density = op_markers / n
        header_is_ref = bool(REFERENCE_HEADER_PAT.search(s["header"]))
        # 강등 후보: 헤더가 reference형이고 operative 마커 밀도가 낮음(<15%)
        demotable = header_is_ref and op_density < 0.15 and n >= 4
        out.append({
            "header": s["header"], "level": s["level"], "start": s["start"],
            "lines": len(body), "op_density": round(op_density, 2),
            "demotable": demotable,
        })
    return out


# ── 조건부 로드 판정 휴리스틱 (P2, 2026-07-25) ──
# 참조가 적힌 *그 줄*에 조건 마커가 있으면 conditional로 본다.
# ⛔ 기본값은 unconditional (보수적): unconditional→conditional 오분류는 최소 로드를
#    과소평가해 비용을 실제보다 싸게 보이게 한다. COST 축에서는 과소평가가 더 위험하다.
CONDITIONAL_PAT = re.compile(
    r"(Level\s*3"                                  # "본문: modules/x.md 참조 (Level 3)"
    r"|해당\s*시|가용\s*시|발동\s*시|필요\s*시|실패\s*시|미가용"
    r"|없으면|있으면|시에만|경우에만|조건부|\(선택\)"
    r"|\d\+\s*스텝|TEAM\s*시|팀\s*모드|Swift/iOS|\[Swift\]|계획\s*시"
    r"|폴백|fallback)",
    re.IGNORECASE,
)
# 조건 마커가 있어도 무조건으로 되돌리는 강제 표현
UNCONDITIONAL_OVERRIDE = re.compile(r"(반드시|항상|무조건|전수|선행\s*의무)")

# ⛔ 로드가 **아닌** 참조 2종 — floor/ceiling 어느 쪽에도 세지 않는다.
# (a) 카탈로그: `## 모듈 참조` 표의 행. 원 docstring이 경고한 "카탈로그 ≠ 실제 Read".
CATALOG_SECTION = re.compile(r"^#{2,3}\s*(모듈 참조|모듈 목록|Module Reference)", re.IGNORECASE)
# (b) 출처 표기: 근거/계보를 밝히는 인용이지 읽으라는 지시가 아님.
CITATION_PAT = re.compile(
    r"(single\s*source|출처|근거|정합|canonical|규약:|학술|참조 표기)", re.IGNORECASE
)
# 로드 지시로 보는 표현 (출처 표기와 공존 시 로드 우선)
LOAD_PAT = re.compile(r"(참조|본문|Read\b|읽기|로드|절차:)", re.IGNORECASE)


def ref_files_in_skill(skill_md: Path) -> dict[str, dict]:
    """SKILL.md의 modules/guides 참조를 **줄 단위**로 수집하고 3-버킷 분류한다.

    버킷: `catalog`(모듈 참조 표) / `citation`(출처 표기) / `load`(실제 로드 지시).
    floor·ceiling 집계는 **load 버킷만** 대상으로 한다 — 카탈로그와 출처 표기는
    "그 파일을 읽으라"는 지시가 아니므로 로드 비용이 아니다.

    반환: {rel: {"bucket": str, "conditional": bool, "sites": [...]}}

    한 파일이 여러 번 참조되면 우선순위는 load > citation > catalog이고,
    load 중 **하나라도 unconditional이면 그 파일은 unconditional**이다.
    """
    text = skill_md.read_text(encoding="utf-8", errors="replace")
    out: dict[str, dict] = {}
    in_catalog = False
    rank = {"catalog": 0, "citation": 1, "load": 2}

    # 조건 문맥 상속 스택: 부모 줄(더 얕은 들여쓰기)의 조건이 자식 참조에 전파된다.
    # 예) "5. **핵심 모듈 선로드** (6+ 스텝 또는 TEAM):" 아래 "- `Read(modules/x.md)`"
    cond_stack: list[tuple[int, bool]] = []              # (indent, conditional)

    for i, raw in enumerate(text.splitlines(), 1):
        if re.match(r"^#{2,3}\s", raw):                  # 섹션 경계 → 문맥 리셋
            in_catalog = bool(CATALOG_SECTION.match(raw))
            cond_stack.clear()

        indent = len(raw) - len(raw.lstrip())
        if raw.strip():
            while cond_stack and cond_stack[-1][0] >= indent:
                cond_stack.pop()

        line_cond = (bool(CONDITIONAL_PAT.search(raw))
                     and not UNCONDITIONAL_OVERRIDE.search(raw))

        hits = list(re.finditer(r"(?:modules|guides)/(?:[a-z0-9-]+/)*[a-z0-9-]+\.md", raw))
        if not hits:
            # 참조 없는 줄이라도 조건 마커가 있으면 자식에게 상속시킨다
            if line_cond and raw.strip():
                cond_stack.append((indent, True))
            continue

        inherited = any(c for _, c in cond_stack)
        cond = line_cond or inherited
        row_is_catalog = in_catalog and raw.lstrip().startswith("|")

        for m in hits:
            rel = m.group(0)
            # ⛔ 참조별 판정: 한 줄에 로드 지시와 출처 표기가 **공존**할 수 있다.
            #    (예: "…plan-deep-planning.md 참조. 원칙(single source: prompt-optimization.md §1)")
            #    각 참조의 **직전 40자**를 보고 그 참조 자체의 성격을 정한다.
            before = raw[max(0, m.start() - 60):m.start()]
            # **가장 가까운 마커가 이긴다** — 한 줄에 두 종류가 섞여 있을 때
            # 앞선 참조의 동사("참조")가 뒤 참조를 오염시키는 것을 막는다.
            def _last(pat: re.Pattern) -> int:
                hits_ = list(pat.finditer(before))
                return hits_[-1].start() if hits_ else -1
            cit_at, load_at = _last(CITATION_PAT), _last(LOAD_PAT)
            if row_is_catalog:
                bucket = "catalog"
            elif cit_at < 0 and load_at < 0:
                bucket = "load"          # 단서 없음 → 보수적으로 load
            else:
                bucket = "citation" if cit_at > load_at else "load"

            e = out.setdefault(rel, {"bucket": "catalog", "conditional": True, "sites": []})
            e["sites"].append({"line": i, "bucket": bucket,
                               "conditional": cond, "text": raw.strip()[:110]})
            if rank[bucket] > rank[e["bucket"]]:        # 더 강한 버킷으로 승격
                e["bucket"] = bucket
                e["conditional"] = True                 # 승격 시 재판정
            if bucket == "load" and e["bucket"] == "load" and not cond:
                e["conditional"] = False
    return out


def collect_doc_stats(root: Path) -> dict[str, dict]:
    """modules/ + guides/ 각 .md의 라인/토큰/분류 통계."""
    stats: dict[str, dict] = {}
    for g in (operating_docs.MODULES, operating_docs.GUIDES):
        for md in sorted(root.glob(g)):
            rel = md.relative_to(root).as_posix()
            text = md.read_text(encoding="utf-8", errors="replace")
            cls = classify_lines(text)
            total_cls = cls["operative"] + cls["justification"] or 1
            stats[rel] = {
                "lines": text.count("\n") + 1,
                "tokens": est_tokens(text),
                **cls,
                # justification 비율: 분류된 라인 중 근거/인용/서사 비중 → 강등 가능 분량
                "just_pct": round(100 * cls["justification"] / total_cls, 1),
                "referenced_by": [],  # 아래에서 채움
            }
    return stats


def measure(root: Path):
    """(docs, skill_load) — modules/guides 통계와 스킬별 hot-path 로드(floor · ceiling)."""
    docs = collect_doc_stats(root)
    skills_dir = root / "skills"
    skill_load: dict[str, dict] = {}
    for skill_md in sorted(skills_dir.glob("*/SKILL.md")):
        name = skill_md.parent.name
        refs = ref_files_in_skill(skill_md)
        lines = tokens = 0                       # ceiling: load 버킷 전체
        u_lines = u_tokens = u_count = 0         # floor: load & unconditional
        n_load = n_cat = n_cit = 0
        excluded_tokens = 0                      # catalog+citation (로드 아님)
        for ref, meta in refs.items():
            if ref not in docs:
                continue
            docs[ref]["referenced_by"].append(name)
            if meta["bucket"] != "load":
                excluded_tokens += docs[ref]["tokens"]
                n_cat += meta["bucket"] == "catalog"
                n_cit += meta["bucket"] == "citation"
                continue
            n_load += 1
            lines += docs[ref]["lines"]
            tokens += docs[ref]["tokens"]
            if not meta["conditional"]:
                u_count += 1
                u_lines += docs[ref]["lines"]
                u_tokens += docs[ref]["tokens"]
        skill_load[name] = {
            "ref_count": len(refs), "load_refs": n_load,
            "catalog_refs": n_cat, "citation_refs": n_cit,
            "lines": lines, "tokens": tokens, "excluded_tokens": excluded_tokens,
            # P2: 무조건 로드 subset = "실제 최소 로드"의 하한
            "uncond_count": u_count, "uncond_lines": u_lines, "uncond_tokens": u_tokens,
            "cond_tokens": tokens - u_tokens,
            "refs_detail": {k: {"bucket": v["bucket"], "conditional": v["conditional"],
                                "sites": v["sites"]} for k, v in refs.items()},
        }
    return docs, skill_load


def load_scopes(root: Path, skill_load: dict) -> dict:
    """상한 대조 범위 넷 — 스킬 floor · 스킬 본문(SKILL.md 전문) · agents 본문 · 워크플로 직접 프롬프트(모두 글자÷4)."""
    return {
        "skills_floor": {n: d["uncond_tokens"] for n, d in skill_load.items()},
        "skills_body": {p.parent.name: est_tokens(p.read_text(encoding="utf-8", errors="replace"))
                        for p in sorted((root / "skills").glob("*/SKILL.md"))},
        "agents": {p.stem: est_tokens(p.read_text(encoding="utf-8", errors="replace"))
                   for p in sorted((root / "agents").glob("*.md"))},
        "workflows": {p.stem: js_string_chars(p.read_text(encoding="utf-8", errors="replace")) // 4
                      for p in sorted((root / "workflows").glob("*.js"))},
    }


def cmd_freeze(scopes: dict, path: Path, only: str | None = None) -> int:
    """지금 값을 동결한다. 기존 파일의 headroom_pct 는 보존한다.
    `only` = `범위/이름,…` — 그 항목만 지금 값으로 바꾸고 나머지는 파일 값 그대로 둔다(의도한 항목만 올린다). 파일을 못 읽거나
    모르는 항목 · 꼴이 틀린 항목이 있으면 아무것도 쓰지 않고 2."""
    head = 10
    if only is not None:
        try:
            body = json.loads(path.read_text(encoding="utf-8"))
            assert all(isinstance(body[k], dict) for k in scopes)
        except (OSError, ValueError, KeyError, TypeError, AssertionError) as e:
            print(f"UNRUN: --only 는 기존 동결 파일이 있어야 한다 — {path}: {type(e).__name__}: {e}")
            return 2
        items = [x.strip() for x in only.split(",")]   # 빈 조각도 남겨 아래에서 함께 거부한다(`a,,b` 를 조용히 줄이지 않는다)
        bad = [x for x in items if x.count("/") != 1 or x.split("/")[0] not in scopes or x.split("/")[1] not in scopes[x.split("/")[0]]]
        if bad or not items:
            print(f"UNRUN: --only 에 모르는 항목 {bad or '(빈 목록)'} — 범위/이름(범위: {' · '.join(scopes)})")
            return 2
        for x in items:
            scope, name = x.split("/")
            print(f"FROZEN {scope}/{name}: {body[scope].get(name)} → {scopes[scope][name]}")
            body[scope][name] = scopes[scope][name]
        path.write_text(json.dumps(body, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        return 0
    if path.is_file():
        try:
            head = json.loads(path.read_text(encoding="utf-8")).get("headroom_pct", head)
        except (OSError, ValueError):
            pass
    body = {"_note": "measure_constraint_load.py --freeze 가 쓴다 — 손으로 고치지 않는다. 상한 = 값 × (1 + headroom_pct/100)",
            "headroom_pct": head, **scopes}
    path.write_text(json.dumps(body, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"FROZEN {path} · " + " · ".join(f"{k} {len(v)}개 합 {sum(v.values())}" for k, v in scopes.items()))
    return 0


def cmd_ceiling(scopes: dict, path: Path) -> int:
    try:
        frozen = json.loads(path.read_text(encoding="utf-8"))
        head = float(frozen["headroom_pct"])
        assert all(isinstance(frozen[k], dict) for k in scopes)
    except (OSError, ValueError, KeyError, TypeError, AssertionError) as e:
        print(f"UNRUN: 동결 파일을 읽지 못했다 — {path}: {type(e).__name__}: {e} (⛔ 통과 아님)")
        return 2
    bad = []
    for scope, cur in scopes.items():
        for name, val in sorted(cur.items()):
            if name not in frozen[scope]:
                bad.append(f"FAIL {scope}/{name}: 동결값에 없는 항목 (글자÷4 {val}) — 의도한 추가면 --freeze 로 다시 동결한다")
                continue
            limit = int(frozen[scope][name] * (1 + head / 100))
            if val > limit:
                bad.append(f"FAIL {scope}/{name}: 글자÷4 {val} > 동결 {frozen[scope][name]} × {1 + head / 100:.2f} = {limit}")
    for b in bad:
        print(b)
    total = {k: sum(v.values()) for k, v in scopes.items()}
    print(f"ceiling: headroom {head:g}% · " + " · ".join(f"{k} {total[k]}/{sum(frozen[k].values())}" for k in scopes)
          + f" · 초과 {len(bad)}")
    return 1 if bad else 0


# 수치를 인용하는 쪽이 정의를 같이 보게 출력 머리에 둔다(F-145 — floor 를 "스킬 로드 전체" 로 읽은 일이 재관측됐다)
FLOOR_DEFINITION = ("정의: floor = 무조건 참조 문서(modules · guides) 글자÷4 합(토큰 수 아님) · SKILL.md 본문 제외 · "
                    "ceiling = 로드 지시 참조 전체 합 · 둘 다 정적 판정")


def uncond_loads(skill_md: Path, docs_: dict) -> dict:
    """무조건 로드 참조 {rel: 글자÷4} — floor 의 구성원."""
    return {r: docs_[r]["tokens"] for r, m in ref_files_in_skill(skill_md).items()
            if m["bucket"] == "load" and not m["conditional"] and r in docs_}


def diff_refs_lines(before_md: Path, now_md: Path, docs_: dict) -> list:
    """이동 · 분리의 floor 이득 반사실(F-151) — 빠지는 무조건 참조 목록이 비면 이득 0 이다(본문 줄 감소는 floor 가 아니다)."""
    b, a = uncond_loads(before_md, docs_), uncond_loads(now_md, docs_)
    gone, new = sorted(set(b) - set(a)), sorted(set(a) - set(b))
    out = [f"diff-refs {before_md.name} → 지금: floor {sum(b.values())} → {sum(a.values())} 글자÷4 (차 {sum(a.values()) - sum(b.values()):+d})"]
    out += [f"  - 빠진 무조건 참조 {r} 글자÷4 {b[r]}" for r in gone] or ["  빠진 무조건 참조 없음 — 이 변경의 floor 이득 0"]
    out += [f"  + 생긴 무조건 참조 {r} 글자÷4 {a[r]}" for r in new]
    return out


def refs_report(root: Path, skill: str, before: Path | None = None) -> list:
    """`--refs <skill>` 출력 줄 — 정의 줄 · floor/ceiling · 참조별 판정 근거(· `--diff-refs` 면 반사실)."""
    skill_md = root / "skills" / skill / "SKILL.md"
    refs = ref_files_in_skill(skill_md)
    docs_ = collect_doc_stats(root)
    ld = {r: m for r, m in refs.items() if m["bucket"] == "load" and r in docs_}
    u = sum(docs_[r]["tokens"] for r, m in ld.items() if not m["conditional"])
    t = sum(docs_[r]["tokens"] for r in ld)
    ex = sum(docs_[r]["tokens"] for r, m in refs.items() if m["bucket"] != "load" and r in docs_)
    out = [f"참조 판정: skills/{skill}/SKILL.md", FLOOR_DEFINITION,
           f"  floor(무조건 로드) {u} / ceiling(로드 전체) {t} 글자÷4  · 로드 아님(카탈로그·출처표기) {ex} 제외"]
    if before is not None:
        out += diff_refs_lines(before, skill_md, docs_)
    out += ["⛔ 휴리스틱 3-버킷 — catalog(모듈 참조 표) / citation(출처 표기) / load(로드 지시).",
            "   조건 판정은 참조가 적힌 *그 줄*의 마커 기준. 기본값 unconditional(보수적).", "-" * 78]
    order = {"load": 0, "citation": 1, "catalog": 2}
    for rel, meta in sorted(refs.items(), key=lambda x: (order[x[1]["bucket"]], x[1]["conditional"])):
        tok = docs_.get(rel, {}).get("tokens", 0)
        if meta["bucket"] == "load":
            tag = "로드/조건부" if meta["conditional"] else "로드/무조건"
        else:
            tag = "카탈로그  " if meta["bucket"] == "catalog" else "출처표기  "
        out.append(f"[{tag}] {rel:<38} {tok:>6} 글자÷4")
        for st in meta["sites"]:
            mark = {"catalog": "  ·", "citation": "  ~"}.get(st["bucket"], "  ?" if st["conditional"] else "  !")
            out.append(f"   {mark} L{st['line']}: {st['text']}")
    return out


def self_test() -> int:
    import tempfile
    results = []

    def case(name, ok, got=""):
        results.append(bool(ok))
        print(f"PASS {name}" if ok else f"FAIL {name} — {got}")

    with tempfile.TemporaryDirectory() as t:
        root = Path(t)
        for d in ("modules", "guides", "skills/x"):
            (root / d).mkdir(parents=True)
        (root / "modules" / "a.md").write_text("a " * 400, encoding="utf-8")
        (root / "modules" / "b.md").write_text("b " * 200, encoding="utf-8")
        now = root / "skills" / "x" / "SKILL.md"
        now.write_text("# x\n\n## 절차\n\n1. `Read(modules/b.md)` 로드\n", encoding="utf-8")
        before = root / "before.md"
        before.write_text("# x\n\n## 절차\n\n1. `Read(modules/a.md)` 로드\n2. `Read(modules/b.md)` 로드\n", encoding="utf-8")
        moved = root / "moved.md"                 # 본문만 줄었고 무조건 참조는 그대로인 이동
        moved.write_text(now.read_text(encoding="utf-8") + "\n## 옮길 절\n\n긴 설명 줄\n" * 5, encoding="utf-8")
        rep = refs_report(root, "x")
        case("r3-f145-definition-header — --refs 출력 머리에 floor 정의(무조건 참조 문서 글자÷4 합 · SKILL.md 본문 제외)가 있다",
             rep[1] == FLOOR_DEFINITION and "SKILL.md 본문 제외" in rep[1] and "글자÷4" in rep[1], rep[:2])
        gone, same = refs_report(root, "x", before), refs_report(root, "x", moved)
        ok = (any("빠진 무조건 참조 modules/a.md" in ln for ln in gone) and not any("이득 0" in ln for ln in gone)
              and any("(차 -" in ln for ln in gone) and any("이득 0" in ln for ln in same) and any("(차 +0)" in ln for ln in same))
        case("r3-f151-diff-refs-lists-removed — --diff-refs 가 빠지는 무조건 참조와 floor 차를 내고 · 빠지는 것이 없으면 이득 0", ok,
             [ln for ln in gone + same if "diff-refs" in ln or "참조" in ln][:6])
        # 값을 찍는 줄은 정의 줄과 같은 단위(글자÷4)를 적는다 — 정의 줄 아래에서 토큰 단위로 적히면 토큰 수로 인용된다
        import contextlib, io, subprocess
        (root / "frozen.json").write_text(json.dumps({"headroom_pct": 10, "agents": {"a": 1}}), encoding="utf-8")
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            cmd_ceiling({"agents": {"a": 50, "new": 7}}, root / "frozen.json")
        report = subprocess.run([sys.executable, "-B", __file__, str(root)], capture_output=True, text=True).stdout
        lines = [ln for ln in rep + gone + buf.getvalue().splitlines() + report.splitlines()
                 if re.search(r"floor\(무조건|diff-refs|무조건 참조 modules|^\[로드|^FAIL |개 · 합", ln)]
        ok = len(lines) >= 8 and all("글자÷4" in ln and "tok" not in ln for ln in lines)
        case("r3-unit-wording — --refs · --diff-refs · 상한 FAIL · 표3 의 값 줄이 정의 줄과 같은 단위 글자÷4 를 적는다", ok,
             [ln for ln in lines if "글자÷4" not in ln or "tok" in ln][:4] or lines[:2])
        # --only — 지정한 항목만 지금 값으로 · 나머지 · headroom 은 파일 값 그대로 · 모르는 항목 · 파일 없음은 아무것도 쓰지 않고 2
        fz = root / "only.json"
        fz.write_text(json.dumps({"headroom_pct": 7, "agents": {"a": 1, "b": 2}, "workflows": {"w": 3}}), encoding="utf-8")
        cur = {"agents": {"a": 50, "b": 60}, "workflows": {"w": 70}}
        with contextlib.redirect_stdout(io.StringIO()):
            rc1 = cmd_freeze(cur, fz, "agents/a")
            after1 = json.loads(fz.read_text(encoding="utf-8"))
            rc2 = cmd_freeze(cur, fz, "agents/zz,workflows/w")
            rc3 = cmd_freeze(cur, fz, "agents")
            rc4 = cmd_freeze(cur, root / "absent.json", "agents/a")
            rc5 = cmd_freeze(cur, fz, "agents/a,,workflows/w")
        after2 = json.loads(fz.read_text(encoding="utf-8"))
        case("only-freezes-listed-items — --only 는 그 항목만 올리고 나머지 · headroom 은 파일 값 · 모르는 항목 · 꼴 틀림 · 빈 조각 · 파일 없음은 2(쓰지 않는다)",
             (rc1, after1, rc2, rc3, rc4, rc5, after2 == after1, (root / "absent.json").exists())
             == (0, {"headroom_pct": 7, "agents": {"a": 50, "b": 2}, "workflows": {"w": 3}}, 2, 2, 2, 2, True, False),
             (rc1, after1, rc2, rc3, rc4, rc5))
        before = fz.read_text(encoding="utf-8")
        eq = subprocess.run([sys.executable, "-B", __file__, "--freeze", str(fz), "--only=agents/a"], capture_output=True, text=True)
        case("only-equals-form-rejected — `--only=항목` 은 읽지 않는 꼴이라 2 로 멈추고 파일을 쓰지 않는다(전체 재동결로 새지 않는다)",
             (eq.returncode, fz.read_text(encoding="utf-8") == before) == (2, True), (eq.returncode, eq.stdout[-160:]))
        # 하위 폴더 문서 — 참조를 찾는 식과 문서 열쇠가 같은 상대 경로를 써야 몫이 든다
        for d in ("modules/sub", "skills/y"):
            (root / d).mkdir(parents=True)
        (root / "modules" / "sub" / "c.md").write_text("c " * 300, encoding="utf-8")
        (root / "skills" / "y" / "SKILL.md").write_text("# y\n\n## 절차\n\n1. `Read(modules/sub/c.md)` 로드\n", encoding="utf-8")
        got = measure(root)[1]["y"]["uncond_tokens"]
        (root / "skills" / "y" / "SKILL.md").write_text("# y\n\n## 절차\n\n1. [Swift] `Read(modules/sub/c.md)` 로드\n", encoding="utf-8")
        mark = measure(root)[1]["y"]
        case("swift-mark-is-a-condition — `[Swift]` 표지가 붙은 줄의 참조는 조건 있는 쪽에 센다", (mark["uncond_tokens"], mark["cond_tokens"]) == (0, est_tokens("c " * 300)), mark)
        case("subdir-module-counted — 하위 폴더 모듈을 조건 없이 가리키는 스킬의 읽는 양에 그 문서 몫이 든다", got == est_tokens("c " * 300), got)
    print(f"self-test {sum(results)}/{len(results)} passed (measure_constraint_load)")
    return 0 if all(results) else 1


def _take_opt(name: str) -> str | None:
    """`name VALUE` 를 argv 에서 꺼낸다 — 값이 위치 인자(ROOT)로 읽히지 않게."""
    if name not in sys.argv:
        return None
    i = sys.argv.index(name)
    if i + 1 >= len(sys.argv):
        print(f"UNRUN: {name} 에 파일 경로가 없다")
        sys.exit(2)
    val = sys.argv[i + 1]
    del sys.argv[i:i + 2]
    return val


def main() -> None:
    if "--self-test" in sys.argv:
        sys.exit(self_test())
    ceiling_path, freeze_path, diff_path = _take_opt("--ceiling"), _take_opt("--freeze"), _take_opt("--diff-refs")
    only = _take_opt("--only")
    if any(a.startswith("--only=") for a in sys.argv):   # = 꼴은 읽지 않는다 — 그대로 두면 아래 인자 거르기가 버려 전체 재동결로 샌다
        print("UNRUN: --only 는 '--only 범위/이름,…' 꼴로 쓴다(--only= 꼴은 읽지 않는다)")
        sys.exit(2)
    if only is not None and not freeze_path:
        print("UNRUN: --only 는 --freeze 와 함께 쓴다")
        sys.exit(2)
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    as_json = "--json" in sys.argv
    root = Path(__file__).resolve().parent.parent

    # --sections <file>: 단일 파일 섹션 분해 (강등 후보 식별, line-keyword 보완)
    if "--sections" in sys.argv:
        target = root / args[0] if args else None
        if not target or not target.is_file():
            sys.exit("사용: --sections modules/foo.md 또는 guides/foo.md")
        secs = section_breakdown(target)
        demot_lines = sum(s["lines"] for s in secs if s["demotable"])
        total = sum(s["lines"] for s in secs)
        print(f"섹션 분해: {args[0]} (총 {total}줄, 강등후보 {demot_lines}줄 = {round(100*demot_lines/(total or 1))}%)")
        print(f"{'demote':>7} {'lines':>6} {'op_dens':>8}  header")
        print("-" * 70)
        for s in secs:
            flag = "★강등" if s["demotable"] else "  유지"
            print(f"{flag:>7} {s['lines']:>6} {s['op_density']:>8}  {'  '*(s['level']-2 if s['level']>=2 else 0)}{s['header']}")
        return

    # --refs <skill>: 참조별 조건부 판정 근거 출력 (휴리스틱 감사용) · --diff-refs BEFORE 면 이동 전 SKILL.md 와 반사실(F-151)
    if "--refs" in sys.argv:
        skill = args[0] if args else ""
        if not (root / "skills" / skill / "SKILL.md").is_file():
            sys.exit(f"사용: --refs fz-plan  (없음: {root / 'skills' / skill / 'SKILL.md'})")
        if diff_path and not Path(diff_path).is_file():
            sys.exit(f"UNRUN: --diff-refs 파일이 없다 — {diff_path}")
        print("\n".join(refs_report(root, skill, Path(diff_path) if diff_path else None)))
        return

    root = Path(args[0]).resolve() if args else root
    skills_dir = root / "skills"
    if not skills_dir.is_dir():
        sys.exit(f"skills/ 없음: {root} — PLUGIN_ROOT 인자를 확인하세요.")

    docs, skill_load = measure(root)
    scopes = load_scopes(root, skill_load)

    if freeze_path or ceiling_path:
        sys.exit(cmd_freeze(scopes, Path(freeze_path), only) if freeze_path else cmd_ceiling(scopes, Path(ceiling_path)))
    if as_json:
        print(json.dumps({"skills": skill_load, "docs": docs, "agents": scopes["agents"],
                          "workflows": scopes["workflows"]}, ensure_ascii=False, indent=2))
        return

    # ── 사람 판독 리포트 ──
    print("=" * 78)
    print("fz 제약 가이드 hot-path 로드 부하 (COST 축) — measure_constraint_load.py")
    print("⛔ COST ≠ 제거 안전. floor=무조건 로드 / ceiling=로드 지시 전체 (둘 다 정적 판정).")
    print("   카탈로그(모듈 참조 표)·출처 표기는 로드가 아니므로 제외. 근거 감사: --refs <skill>")
    print("=" * 78)

    print("\n■ 표1: 스킬별 hot-path 로드 — 무조건(floor) vs 조건부(ceiling)")
    print("  " + FLOOR_DEFINITION)
    print("  floor = 조건 마커 없는 참조만 = 그 스킬을 부르면 **항상** 드는 비용")
    print("  ceiling = 전체 정적 참조 (기존 UPPER BOUND). 검증: --refs <skill>")
    print(f"{'skill':<16}{'refs':>5}{'floor(글자÷4)':>14}{'ceil(글자÷4)':>13}{'floor%':>8}")
    print("-" * 57)
    for name, d in sorted(skill_load.items(), key=lambda x: -x[1]["tokens"]):
        if not d["ref_count"]:
            continue
        pct = round(100 * d["uncond_tokens"] / (d["tokens"] or 1))
        print(f"{name:<16}{d['ref_count']:>5}{d['uncond_tokens']:>14}"
              f"{d['tokens']:>13}{pct:>7}%")

    print("\n■ 표2: 모듈/가이드별 부하 + justification 비율 (강등 후보 식별)")
    print("  just_pct 높음 + ref 적음 = 저위험 강등 후보 (operative 보존, 근거만 이동)")
    print(f"{'file':<42}{'lines':>6}{'op':>5}{'just':>6}{'just%':>7}{'refs':>5}")
    print("-" * 71)
    for rel, d in sorted(docs.items(), key=lambda x: -x[1]["justification"]):
        n_ref = len(d["referenced_by"])
        print(f"{rel:<42}{d['lines']:>6}{d['operative']:>5}{d['justification']:>6}{d['just_pct']:>6}%{n_ref:>5}")

    # 강등 후보 추천: justification 절대량 상위 + hot-path 노출 낮은 순
    print("\n■ 표3: 스킬 밖 부하 — agents/*.md 본문 · 워크플로 직접 프롬프트(문자열 리터럴)")
    print("  워커는 agent 정의 전문과 워크플로가 조립한 프롬프트를 받는다 — 스킬 floor 에 안 잡히는 부하다")
    for scope in ("agents", "workflows"):
        vals = scopes[scope]
        print(f"  {scope:<10} {len(vals):>3}개 · 합 {sum(vals.values())} 글자÷4 · 최대 "
              + (max(vals.items(), key=lambda x: x[1])[0] if vals else "-"))

    print("\n■ 강등 PoC 후보 (justification 절대량 ↑, 단 VALUE 측정 전 제거 금지)")
    cands = sorted(
        docs.items(),
        key=lambda x: (-x[1]["justification"], len(x[1]["referenced_by"])),
    )[:5]
    for rel, d in cands:
        print(f"  - {rel}: justification {d['justification']}줄 ({d['just_pct']}%), "
              f"참조 스킬 {len(d['referenced_by'])}개")


if __name__ == "__main__":
    main()
