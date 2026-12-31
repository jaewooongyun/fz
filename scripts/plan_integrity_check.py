#!/usr/bin/env python3
# lint:no-root-anchor — 플러그인 루트를 참조하지 않는다. 검사 대상 JSON 과 fixture 디렉토리를 인자로
#   받고, 문서 경로는 주석 인용뿐이다 (lint #N6 면제 형태 c).
"""plan_integrity_check.py — 계획의 **참조 무결성**을 본다. 구조 검사다.

⛔ 이 스크립트가 재는 것과 아닌 것 (이름이 과대 주장하지 않도록 명시 — GPT verify #7):
  재는 것: 문서 **내부 참조**가 서로를 가리키는가 —
    · `rtm[].stepId` 가 `steps[].id` 에 있는가        (계획이 자기 Step 을 가리키는가)
    · `readScope` · `writeScope[].file` 한 항목에 경로가 하나인가(F-599 — 묶음이면 분해 제안을 내고 실패한다)
    · `writeScope[].file` 이 `readScope` 안에 있는가   (⛔ 읽지도 않은 파일을 고치기로 하지 않았는가)
      — 단 **신규 생성 파일은 면제**한다. 존재하지 않는 파일은 읽을 수 없으므로 readScope 에 있을 수 없다.
        ⛔ 이 면제가 없던 1차 판에서 실제 플랜(TKT-0101)의 신규 3파일이 위반으로 뜨는 오탐이 있었다
        (2026-09-11 실데이터 대조로 발견 — fixture 만으로는 드러나지 않았다). 면제 조건은
        rationale·file 에 `신규`/`new` 표기가 있는 것이며, 표기 없는 범위 밖 파일은 여전히 위반이다.
    · `steps[].verify` 가 VerifySpec 계약을 지키는가   (command=criterion+command+expect · manual=criterion · 선택 칸 pin=command 의 경로 배열)
    · id 가 유일한가                                    (중복은 개수 검사를 무력화한다)
  `--plan-doc` (plan 마크다운 — plan-v{N} · plan-final) 에서 재는 것(round 2 S17):
    · `경로:줄` 바로 뒤 따옴표 인용이 그 원문 줄과 같은가(F-432 — 렌즈가 규칙을 반대로 인용했다 · `--root` 가 있을 때)
    · "F-NNN 이 기록한" 꼴 근거 문장의 문단에 엔트리 원문 줄 포인터(`entries/F-NNN-*.md:줄`)가 있는가(F-453 — 기억으로 인용했다)
    · 보강 표지 `⊕` 가 남았는가 · Step 제목 id 가 겹치는가(F-315 — 중간본도 단일 최신 상태로 접는다)
    · (WARN) 수치 주장의 출처(F-185) · '0건 · 없다 · 미발견' 주장의 같은 줄 대조값(F-611 · F-726) ·
      위험 표 완화 칸의 '결정 · decided · expected by decision' 주장의 같은 행 결정 출처(F-636)
    · 경계(E-*) 줄이 말한 현행 동작의 퇴화가 되살리는 줄이나 의도적 제거 근거 없이 남았는가(F-1173) · `## 승인 항목` 절에서 뺀 항목을 알린 자리가 있는가(F-1288 —
      plan-final 이 '하지 않는 것 · 범위 밖 · 다음 판' 항목을 알린 자리 없이 두면 그 절이나 `승인 항목: 없음 — <사유>` 한 줄이 있어야 한다 · 다른 문서는 WARN)
    · (WARN) plan-final 이 앞 판(plan-v*)과 파일 목록이 다른데 결정 표 이유 칸의 '모두 · 전부' 문장이 그대로인가(F-1314)
  `<steps.json> --requirement MD` 는 요구 원문의 제외 문구(제외 · 빼고 · 만)가 가리키는 대상마다 추적표 행이 있는지 본다(F-1338)
  `--work-dir WD` 는 같은 문서 검사를 `WD/discover/*.md` · `WD/plan/*.md` 전부에 돈다(F-801 — 원장 · 집계 절의 개수 문장이 표와
    다섯 번 어긋났다 · 출처 없는 수치 줄 WARN 이 문서마다 나온다). 문서가 0개면 측정 실패(1)다
  ⛔ 재지 못하는 것: 계획이 **요구사항을 충족하는가** · 그 파일이 실제로 존재하는가 ·
     verify 가 제목이 말하는 것을 측정하는가. 앞의 둘은 Lead·GPT 판정이고, 마지막은
     `gpt-exec.sh verify-gates` 의 measurement_fit 축이다.

입력: 계획 JSON(`steps` · `rtm` · `readScope` · `writeScope` — 최상위 또는 `plan` 아래 · steps 배열만 있어도 된다) 또는 위의 마크다운 모드.

exit: 0=전부 충족 / 1=위반 또는 입력 결함(측정 실패) / 2=사용법
Python 3.9 stdlib 전용.
"""
from __future__ import annotations
import argparse
import glob
import json
import os
import re
import shutil
import sys

import fz_readers

VERIFY_REQUIRED = {"command": ("criterion", "command", "expect"), "manual": ("criterion",)}
# 신규 생성 표기 — 이 표기가 있으면 readScope 포함 검사를 면제하고 note 로만 남긴다.
NEW_FILE_MARKERS = ("신규", "new file", "New file", "(new)", "생성")


def _path_head(raw) -> str:
    """범위 항목에서 설명(`— 설명` · `(설명)`) · 백틱 · `§X ` 를 뗀 경로 자리 원문."""
    t = str(raw).strip().strip("`")
    t = re.split(r"\s+[—–-]\s+|\s+\(", t)[0].strip().strip("`")
    return re.sub(r"^§\S+\s*", "", t).strip()


def norm_path(raw: str) -> str:
    """readScope 항목은 순수 경로가 아니다 — `경로 — 설명`·`§X 경로`·백틱 포함 형태가 섞인다.
    ⛔ 문자열 동일성으로 비교하면 전부 위반으로 뜬다(GPT verify #7). 경로 토큰만 뽑아 정규화한다."""
    t = _path_head(raw).lstrip("./").rstrip("/")
    return os.path.normpath(t) if t else ""


SCOPE_SEP_CHARS = ",;·、"
_SEG = r"[A-Za-z0-9_.@+~${}-]+(?: [A-Za-z0-9_.@+~${}-]+)*"     # 경로 마디 — 마디 안 공백 하나씩은 허용(`My File.swift`)
PATH_PIECE = re.compile(rf"({_SEG}(?:/{_SEG})*/?)(?::\d+(?:[-–]\d+)?)?\Z")
PATH_EXT = re.compile(r"\.[A-Za-z]\w{0,5}/?\Z")
BRACE_ALT = re.compile(r"\{([^{}]*,[^{}]*)\}")


def _complete_path(p: str) -> bool:
    m = PATH_PIECE.match(p)
    return bool(m) and "/" in m.group(1).strip("/") and (PATH_EXT.search(m.group(1)) is not None or m.group(1).endswith("/"))


def _scope_tokens(head: str) -> list:
    """구분자(쉼표 · 세미콜론 · 가운뎃점)로 자른다 — `{a,b}` 안의 쉼표는 자르지 않는다(중괄호 전개 꼴).
    공백은 셋으로 가른다: 조각이 모두 완결 경로(`/` 를 품고 `.확장자` · `/` 로 끝남)면 자른다(`a/x.py b/y.py`) · 덩어리 전체가
    공백 든 경로 하나로 읽히면(`Sources/My File.swift`) 자르지 않는다 · 그 밖(경로 + 낱말 · `§3 c.md`)은 공백으로 자른다.
    - Note: 산문이 낀 덩어리(`docs/x.md and src/y.md`)는 공백 든 경로 하나로 읽혀 묶음을 놓칠 수 있다 — 실제 공백 경로를 둘로 쪼개는
      거짓 위반(하드 실패)보다 놓침(경고 없음) 쪽을 골랐다."""
    chunks, buf, depth = [], "", 0
    for ch in head + ",":
        depth = max(0, depth + (ch == "{") - (ch == "}"))
        if depth == 0 and ch in SCOPE_SEP_CHARS:
            if buf.strip().strip("`").strip():
                chunks.append(buf.strip().strip("`").strip())
            buf = ""
        else:
            buf += ch
    out = []
    for c in chunks:
        parts = [p.strip("`") for p in c.split() if p.strip("`")]
        if len(parts) > 1 and not all(_complete_path(p) for p in parts) and "/" in c and PATH_PIECE.match(c):
            out.append(c)
        else:
            out.extend(parts)
    return out


def _expand_braces(tok: str) -> list:
    m = BRACE_ALT.search(tok)
    if not m:
        return [tok]
    return [y for alt in m.group(1).split(",") for y in _expand_braces(tok[:m.start()] + alt.strip() + tok[m.end():])]


def bundled_paths(raw) -> list:
    """F-599 — 범위 항목 하나의 경로 자리에 경로가 둘 이상 묶였으면 그 경로들(적힌 그대로 · 분해 제안용) · 아니면 [].

    경로 꼴 조각(`/` 를 품거나 `.확장자` 로 끝나는 ASCII 토큰 · 뒤 `:줄` 은 뗀다)만 센다 — `§3` · `L10` · 낱말은 경로가 아니라 묶음이 아니다.
    설명(`— …`)은 먼저 떼므로 설명 속 쉼표는 묶음이 아니다. `dir/{a,b}/x.md` 는 전개해 센다.
    ⛔ 분해는 제안일 뿐 통과 근거가 아니다 — 구분자 추측이 reader 마다 갈리면(F-576) 같은 반환이 도구마다 다르게 읽힌다.
       호출자는 묶음을 위반으로 내고, Lead 가 목록을 고쳐 다시 넣어 포함 관계를 다시 잰다.
    """
    pieces = [e for t in _scope_tokens(_path_head(raw)) for e in _expand_braces(t)]
    paths = [m.group(1) for m in (PATH_PIECE.match(x) for x in pieces)
             if m and ("/" in m.group(1).strip("/") or PATH_EXT.search(m.group(1)))]
    return paths if len(paths) > 1 else []


def _bundle_violation(field: str, raw, parts: list) -> str:
    return (f"{field} 항목 하나에 경로 {len(parts)}개가 묶였다 — {str(raw)[:120]!r} → 분해 제안: "
            f"{json.dumps(parts, ensure_ascii=False)} (한 항목 = 경로 하나로 고쳐 다시 넣는다 · 포함 관계는 고친 목록으로 다시 잰다)")


def check(doc: dict) -> tuple:
    """반환 (violations, notes). notes 는 'unavailable' 류 관측(통과가 아니다)."""
    v, notes = [], []
    plan = doc.get("plan") if "plan" in doc else doc if "steps" in doc else None   # 워크플로 반환(`plan` 아래) · plan/steps.json(최상위)
    if not isinstance(plan, dict):
        return ["plan 객체가 없다 (입력 결함 — 측정 실패)"], notes

    steps = plan.get("steps") or []
    ids = [s.get("id") for s in steps if isinstance(s, dict)]
    dup = {i for i in ids if ids.count(i) > 1}
    if dup:
        v.append(f"steps.id 중복: {sorted(dup)}")
    id_set = {i for i in ids if i}
    if not id_set:
        v.append("steps.id 가 하나도 없다 (0/0 통과 금지)")

    # ① verify 계약
    for s in steps:
        if not isinstance(s, dict):
            v.append("steps 항목이 객체가 아니다")
            continue
        ver = s.get("verify")
        sid = s.get("id", "?")
        if isinstance(ver, str) and ver.strip():
            continue   # 옛 꼴 — gate_check.py --from-plan 도 manual 게이트로 낮춰 받는다(원장은 되고 마감은 막히는 일이 없게)
        if not isinstance(ver, dict):
            v.append(f"{sid}: verify 객체 없음")
            continue
        kind = ver.get("kind")
        if kind not in VERIFY_REQUIRED:
            v.append(f"{sid}: verify.kind 가 command|manual 이 아니다 ({kind!r})")
            continue
        for key in VERIFY_REQUIRED[kind]:
            if not str(ver.get(key) or "").strip():
                v.append(f"{sid}: verify({kind}) 에 {key} 누락")
        pin = ver.get("pin")                            # F-622 — 원장 PIN 으로 옮겨지는 선택 칸(gate_check.py pin_of 와 같은 규칙)
        if pin not in (None, []):
            if kind != "command":
                v.append(f"{sid}: verify.pin 은 kind=command 에서만 — 수동 게이트는 명령을 돌리지 않는다")
            elif not isinstance(pin, list) or any(not isinstance(x, str) or not x.strip() or any(c in x for c in ",\n\r") for x in pin):
                v.append(f"{sid}: verify.pin 은 경로 문자열 배열이다(빈 항목 · 쉼표 · 개행 금지 — 원장 PIN 은 쉼표로 나눠 읽는다) — {pin!r}")

    # ② rtm → steps
    rtm = plan.get("rtm") or []
    seen_req = set()
    for row in rtm:
        if not isinstance(row, dict):
            v.append("rtm 항목이 객체가 아니다")
            continue
        req = row.get("reqId")
        if req is None:                                   # F-979 — 워크플로 스키마는 필수 문자열이다 · null · 키 없음은 손으로 고친 workflow-result.json · 직접 넘긴 옛 계획 JSON 에서 나온다
            v.append("rtm: reqId 가 없다(null · 키 없음) — 행마다 문자열 id 를 쓴다")
        elif not isinstance(req, str):                    # 리스트 · 사전이면 집합 대조가 TypeError 로 죽는다
            v.append(f"rtm: reqId 가 문자열이 아니다({type(req).__name__}) — 행마다 문자열 id 를 쓴다")
        elif req in seen_req:                             # F-974 — 판 중 손으로 더한 행이 기존 id 와 겹치면 상태 갱신이 어느 행인지 모호하다
            v.append(f"rtm({req}): reqId 가 두 번 이상 나온다 — 행마다 다른 id 를 쓴다")
        else:
            seen_req.add(req)
        sid = row.get("stepId")
        # 한 행이 여러 Step 을 가리키는 표기(`S1,S2` · `S1·S2`)를 허용한다 — 실측 형태다
        refs = [t.strip() for t in re.split(r"[,·/]| and ", str(sid or "")) if t.strip()]
        if not refs:
            v.append(f"rtm({row.get('reqId', '?')}): stepId 비어 있음")
        for r in refs:
            if r not in id_set:
                v.append(f"rtm({row.get('reqId', '?')}): stepId {r!r} 가 steps.id 에 없다")

    # ③ writeScope ⊆ readScope
    # F-599 — 묶음 항목은 위반이다(통과시키지 않는다). 포함 관계는 분해 제안 기준으로 함께 잰다 — 묶음 때문에 생긴 거짓 위반은 빠지고
    #   나머지 포함 관계 위반은 그대로 남는다. 어느 쪽이든 묶음 위반이 있으니 exit 1 이다
    read = set()
    for x in plan.get("readScope") or []:
        parts = bundled_paths(x)
        if parts:
            v.append(_bundle_violation("readScope", x, parts))
            read.update(norm_path(p) for p in parts)
        elif norm_path(x):
            read.add(norm_path(x))
    new_exempt = []
    for w in plan.get("writeScope") or []:
        if not isinstance(w, dict):
            v.append("writeScope 항목이 객체가 아니다")
            continue
        f = norm_path(w.get("file"))
        blob = f"{w.get('file') or ''} {w.get('rationale') or ''}"
        is_new = any(m in blob for m in NEW_FILE_MARKERS)
        parts = bundled_paths(w.get("file"))
        if parts:                                       # 묶음은 신규 표기 면제보다 먼저 — 묶인 신규 파일이 면제로 빠져나가지 않는다
            v.append(_bundle_violation("writeScope.file", w.get("file"), parts))
        elif not f:
            v.append("writeScope 에 file 이 비어 있다")
        elif read and f not in read:
            if is_new:
                new_exempt.append(os.path.basename(f) or f)
            else:
                v.append(f"writeScope {f!r} 가 readScope 에 없다 (읽지 않은 파일을 변경 대상으로 둠 — 신규면 rationale 에 '신규' 를 표기하라)")
    if new_exempt:
        notes.append(f"신규 생성 표기로 readScope 포함 검사 면제 {len(new_exempt)}건: {', '.join(new_exempt[:5])}")
    if not read:
        notes.append("readScope 가 비어 있어 writeScope 포함 관계는 unavailable")

    return v, notes


# ── plan 문서(마크다운) 검사 — round 2 S17 ────────────────────────────────
QUOTE_AFTER_REF = re.compile(r"`?([\w./-]+\.[A-Za-z]\w{0,5}):(\d+)`?[\s—–:·-]{0,4}[\"“「]([^\"”」\n]{4,})[\"”」]")
FINDING_CLAIM = re.compile(r"F-(\d{3,})\s*(?:이|가|은|는|의)?\s*(?:기록한|지목한|적은|보고한|남긴|에 따르면|에 기록된)")
STEP_HEADING = re.compile(r"^#{2,4}\s+(S\d+[a-z]?)\b", re.M)
AMEND_MARK = "⊕"
COUNT_CLAIM = re.compile(r"(?<![\w.-])\d[\d,.]*\s?(?:건|개(?!월)|곳|줄|행|파일|회|번|배|초|%|토큰|케이스|셀)"   # 단위 뒤 조사 · 서술어는 붙는다(12개다)
                         r"|(?<!\w)(?:합계|합|총|행)\s?\d")   # 단위가 앞에 오는 집계 꼴(합 35 · 행 76 — F-801 사건 문장) · 실행 3 은 앞 글자 때문에 아니다
PATH_LINE_CLAIM = re.compile(r"[\w./-]+\.[A-Za-z]\w{0,5}:\d+")
CLAIM_EVIDENCE = re.compile(r"\[verified:|code-context(?:\.md)?(?::\d+|#[\w-]+)")
# '0건 · 없다 · 미발견' 부재 주장 — `10건` 의 0 · `잴 수 없다`(능력) · `필요 없다`(결정)는 부재 주장이 아니다
ABSENCE_CLAIM = re.compile(r"(?<![\d.,])0\s?건|(?<!수 )(?<!필요 )없다(?![가-힣])|미발견")
# 대조값 = 단위가 붙은 양수 적중 수가 든 표지 — 양성 대조는 적중이 1 이상이다(빈 `[대조:]` · `저장소 전체에서 0건` ·
#   F-번호 · `a.py:12` 같은 숫자만 든 표지는 대조값이 아니다)
_POS_HIT = r"(?<![\w.:-])[1-9][\d,]*\s?(?:건|개(?!월)|곳|줄|행|파일|회|번|케이스|셀)"
CONTROL_VALUE = re.compile(rf"\[대조:[^\]]*{_POS_HIT}|(?:양성 대조|저장소 전체)[^\n]*?{_POS_HIT}")
# F-636 — 위험 표의 완화 칸(머리 '완화 · Mitigation' · fz 계획의 위험 표가 가장 많이 쓰는 '대응')의 '결정됨' 주장.
# 한국어는 결정이 끝난 꼴만 잡는다 — 맨 '결정' 은 실측 계획에서 '…갈지 결정' · '사용자 결정(…)' 같은 미결 꼴이었다. 결정론 · 결정적도 아니다
MITIGATION_HEAD = re.compile(r"(?i)완화|mitigation|대응")
DECIDED_CLAIM = re.compile(r"(?i)\bdecided\b|\bby decision\b|결정(?:됨|됐|된|되었|했|함|대로|에\s?따|\s?사항|의 결과)")
# 미결 표기 — F-636 이 처방한 '미결 — 사용자 결정' · 고친 행의 'NOT decided … user decides' 는 결정 주장이 아니다
NOT_DECIDED = re.compile(r"(?i)\bnot\s+(?:yet\s+)?decided\b|\bundecided\b|\b(?:to|will) be decided\b|미결|결정되지|결정 ?전|결정할|결정해야|결정 필요|결정 대기")
# 결정 출처 — 문서 · 기록 파일의 `파일:줄`(코드 `파일:줄` 은 위험이 사는 자리라 결정 출처가 아니다) · 따옴표 원문 인용(4글자 이상)
DECISION_SOURCE = re.compile(r"[\w./-]+\.(?:md|markdown|txt|rst|adoc|tsv|csv|jsonl?|ya?ml|log):\d+|[\"“「][^\"”」\n]{4,}[\"”」]")
TABLE_SEP = re.compile(r"^\s*\|?\s*:?-{3,}:?\s*(?:\|\s*:?-{3,}:?\s*)*\|?\s*$")


def _flat(s: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"\*\*|`", "", s)).strip()


def _lines_of(path: str):
    try:
        with open(path, "r", encoding="utf-8") as fh:
            return fh.read().split("\n")
    except (OSError, UnicodeDecodeError):
        return None


def check_doc(text: str, root=None, findings=None) -> tuple:
    """plan 마크다운 — (violations, notes). root · findings 가 없으면 그 대조는 unavailable 로 남긴다(통과가 아니다)."""
    v, notes = [], []
    quoted = 0
    for m in QUOTE_AFTER_REF.finditer(text):           # F-432 — 인용은 원문 줄과 글자가 같아야 한다(의역은 따옴표에 넣지 않는다)
        path, line, quote = m.group(1), int(m.group(2)), m.group(3)
        quoted += 1
        reg = re.match(r"(?:.*/)?entries/(F-\d{3,}.*)$", path)   # 레지스트리 포인터는 --findings-dir 기준이다
        base, rel = (findings, reg.group(1)) if reg else (root, path)
        if not base:
            continue
        lines = _lines_of(os.path.join(base, rel))
        if lines is None:
            v.append(f"인용 대상을 열 수 없다: {path}:{line}")
            continue
        window = _flat(" ".join(lines[max(0, line - 1):line + 2]))
        if _flat(quote) not in window:
            src = _flat(lines[line - 1]) if 0 < line <= len(lines) else "(줄 없음)"
            v.append(f"{path}:{line} 인용이 원문과 다르다 — 인용 {quote[:60]!r} · 원문 {src[:80]!r}")
    if quoted and not (root and findings):
        notes.append(f"따옴표 인용 {quoted}건 — --root · --findings-dir 중 없는 쪽의 원문 대조 unavailable")
    for para in re.split(r"\n\s*\n", text):           # F-453 — finding 을 근거로 쓴 문장은 같은 문단에 원문 줄 포인터
        for m in FINDING_CLAIM.finditer(para):
            fid = m.group(1)
            ptr = re.search(r"entries/(F-%s(?!\d)[^\s:`)\"]*\.md):(\d+)" % fid, para)   # F-1001 — 번호 뒤 숫자면 다른 finding(F-100 ≠ F-1000)
            if not ptr:
                v.append(f"F-{fid} 을 근거로 쓴 문장에 엔트리 원문 줄 인용(entries/F-{fid}-*.md:줄)이 없다 — 기억으로 인용하지 않는다")
                continue
            if findings:
                lines = _lines_of(os.path.join(findings, ptr.group(1)))
                if lines is None or not (0 < int(ptr.group(2)) <= len(lines)):
                    v.append(f"F-{fid} 포인터 {ptr.group(1)}:{ptr.group(2)} 가 레지스트리에서 열리지 않는다")
    if FINDING_CLAIM.search(text) and not findings:
        notes.append("--findings-dir 가 없어 finding 포인터의 실재 대조 unavailable")
    amend = [i + 1 for i, ln in enumerate(text.split("\n")) if AMEND_MARK in ln]
    if amend:                                          # F-315 — 중간본에 보강 표지가 남으면 옛 문구와 새 문구가 함께 산다
        v.append(f"보강 표지 ⊕ 가 {len(amend)}줄 남았다(줄 {amend[:5]}) — plan-v{{N}} 도 단일 최신 상태로 접는다")
    ids = STEP_HEADING.findall(text)
    dup = sorted({i for i in ids if ids.count(i) > 1})
    if dup:
        v.append(f"Step 제목 id 중복: {dup}")
    return v, notes


def unverified_claims(text: str) -> list:
    """F-185 — 수치 · 건수(`12건`) · 경로 줄(`a.py:30`) 주장 중 같은 줄에 `[verified:` 나 code-context 행 참조가 없는 것 → [(줄, 원문)].
    위반이 아니라 WARN 이다 — 주장마다 출처를 달라는 신호이고, 판정(사실인가)은 Lead · GPT 몫이다. 코드 블록 · 인라인 코드 안 숫자는 주장이 아니다."""
    out = []
    for i, ln in fz_readers.unfenced_lines(text):
        if CLAIM_EVIDENCE.search(ln):
            continue
        if COUNT_CLAIM.search(re.sub(r"`[^`]*`", "", ln)) or PATH_LINE_CLAIM.search(ln):
            out.append((i, ln.strip()))
    return out


GATE2_HEAD = re.compile(r"^(#{2,3})\s+Gate 2(?!\d)")
MD_HEADING = re.compile(r"^(#{1,6})\s")


def gate2_lines(text: str) -> set:
    """F-1230 — Gate 2 절의 줄 번호. 절 = `## Gate 2` · `### Gate 2` 머리부터 같은 수준(또는 더 높은 수준) 다음 머리 전까지 — 하위 절을 포함한다.
    코드 블록 안 머리는 머리가 아니다. 미검증 주장 WARN 이 이 절에 있으면 사용자 질문(Gate 2 승인)에 재지 않은 수치가 실린다."""
    out, level = set(), 0
    for i, ln in fz_readers.unfenced_lines(text):
        h = MD_HEADING.match(ln)
        if h and level and len(h.group(1)) <= level:
            level = 0
        g = GATE2_HEAD.match(ln)
        if g:
            level = len(g.group(1))
        if level:
            out.add(i)
    return out


GPT_KIND_LINE = re.compile(r"GPT\s+`?([a-z][a-z-]*[a-z])`?\s*(?:가|이)?\s*(?:본다|확인|검증|판정)")
FREEFORM_INPUTS = ("prompt-file", "scope", "requirement")   # 계획이 보이려는 산출물을 실을 수 있는 입력(scripts/gpt-kinds.json)


def gpt_kind_inputs(text: str, kinds=None) -> list:
    """F-871 — 계획 줄 'GPT <kind> 가 본다 · 확인 · 검증 · 판정' 중 kind 가 레지스트리(scripts/gpt-kinds.json)에 없거나 산출물을 실을
    자유 입력(FREEFORM_INPUTS)이 없는 것 → [(줄, kind, 그 kind 의 필수 입력 | None)]. WARN 이다 — 맞는 kind 가 엉뚱한 산출물을 보는지는
    Lead · GPT 몫이다. 코드 블록은 보지 않는다. 레지스트리를 읽지 못하면 [(0, '', None)] 하나(대조하지 못했다)."""
    if kinds is None:
        try:
            with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "gpt-kinds.json"), encoding="utf-8") as fh:
                kinds = {k: v["inputs"] for k, v in json.load(fh)["kinds"].items()}
        except (OSError, ValueError, KeyError, TypeError):
            return [(0, "", None)]
    out = []
    for i, ln in fz_readers.unfenced_lines(text):
        for m in GPT_KIND_LINE.finditer(ln):
            inp = kinds.get(m.group(1))
            if inp is None or not set(FREEFORM_INPUTS) & set(inp.get("required", []) + inp.get("optional", [])):
                out.append((i, m.group(1), None if inp is None else inp.get("required", [])))
    return out


def absence_without_control(text: str) -> list:
    """F-611 · F-726 — '0건 · 없다 · 미발견' 주장 중 같은 줄에 대조값(`[대조:` · 양성 대조 · 저장소 전체 수)이 없는 것 → [(줄, 원문)].
    `[verified:` 출처가 있어도 본다 — 출처는 '무엇으로 쟀나' 이고, 대조값은 '그 도구가 주장이 겨누는 영역에서 보이나' 다(F-726 은 대조값이
    다른 기간에서 나왔다). unverified_claims 와 같은 WARN 이고 같은 범위(코드 블록 · 인라인 코드 제외)를 본다.

    - Note: 표지에는 단위가 붙은 양수 적중 수(`3건` · `12파일`)가 있어야 한다. 대조값의 영역(기간 · 언어 · 파일 집합)이 주장과 같은지는 보지 않는다 —
      문장 규칙(`modules/cross-validation.md` § Negative-Result Gate)이 맡는다. 0 이 아닌 과소 집계(F-611)도 이 경고 밖이다."""
    out = []
    for i, ln in fz_readers.unfenced_lines(text):
        if CONTROL_VALUE.search(ln):
            continue
        if ABSENCE_CLAIM.search(re.sub(r"`[^`]*`", "", ln)):
            out.append((i, ln.strip()))
    return out


def decided_without_source(text: str) -> list:
    """F-636 — 위험 표(머리 행에 '완화 · Mitigation · 대응' 칸)의 완화 칸이 결정됨(결정됨 · 결정에 따라 · decided · expected by decision)을
    말하는데 같은 행에 결정 출처(사용자 원문 인용 · 문서:줄)가 없는 행 → [(줄, 원문)]. 미결 표기('미결 — 사용자 결정' · 'NOT decided' ·
    '…갈지 결정')는 결정 주장이 아니다. absence_without_control 과 같은 WARN 이고 같은 범위(코드 블록 · 완화 칸의 인라인 코드 제외)를 본다 —
    완화 칸이 없는 표 · 산문은 보지 않는다.

    - Note: 출처는 꼴만 본다 — 문서 · 기록 파일(md · txt · tsv · json · yaml …)의 `파일:줄` 이나 따옴표 인용이 같은 행에 있으면 출처로 센다
      (코드 `파일:줄` 은 세지 않는다). 그 줄 · 인용이 그 결정을 적었는지는 Lead · 사람 몫이다. 한국어 맨 '결정'(사용자 결정 · 결정한다)은
      결정 주장으로 세지 않는다 — 끝난 결정을 맨 낱말로만 적으면 놓친다."""
    out, col = [], None
    lines = fz_readers.outside_fences(text).split("\n")
    for i, ln in enumerate(lines, 1):
        if not ln.lstrip().startswith("|"):
            col = None                                  # 표가 끝났다 — 다음 표는 머리 행에서 완화 칸을 다시 잡는다
            continue
        if TABLE_SEP.match(ln):
            continue
        if i < len(lines) and TABLE_SEP.match(lines[i]):   # 머리 행(다음 줄이 구분 행)
            col = next((k for k, h in enumerate(fz_readers.md_cells(ln)) if MITIGATION_HEAD.search(h)), None)
            continue
        cells = fz_readers.md_cells(ln)
        if col is None or col >= len(cells):
            continue
        claim = re.sub(r"`[^`]*`", "", cells[col])
        if DECIDED_CLAIM.search(claim) and not NOT_DECIDED.search(claim) and not DECISION_SOURCE.search(ln):
            out.append((i, ln.strip()))
    return out


BOUNDARY_LINE = re.compile(r"^\s*[-*]\s+(?:\*\*)?경계\s+(E-[A-Z]{0,2}\d+)")
CURRENT_BEHAVIOUR = re.compile(r"현행|기존|지금(?!은 [^.]*미)|옛 ")
LOST_BEHAVIOUR = re.compile(r"겹친다|겹칠|사라진다|사라짐|없어진다|빠진다|잃는다|덮는다|가려진다|멈춘다|풀린다|걷어|깨진다|(?:더는|더 이상)[^.]*않|못 한다"
                            r"|(?:뜨|보이|나오|나타나)지 않게|(?:현행|기존)\s[^.은는]{0,20}[이가] (?:뜨|보이|나오|나타나)지 않는다")   # `현행 앱은 … 뜨지 않는다` 는 지금 동작의 서술이다
RESTORE_WORDS = "되살린다 · 복원 · 유지 · 보존 · 재현 · 피한다 · 지킨다 · 다시 넣는다 · 현행 그대로 · 머리가 `확인:` 인 줄"   # 정본 문서: modules/plan-deep-planning.md 의 F-1173 행
RESTORED = re.compile(r"^(?!.*(?:다음 판|다음 단계|후속|나중))(?:.*(?:되살|복원|살린|유지|보존|재현|지킨|지켜|피한|피해|다시\s*(?:넣|놓|켜|보이)|그대로(?!\s*(?:둔|두))|(?:현행|기존)[^.]*그대로)"
                      r"|\s*[-*]\s+(?:\*\*)?확인(?:\*\*)?\s*[:：])")   # 그 id 를 말하기만 한 줄(`참고: E-D3 는 그대로 둔다`)은 되살리는 줄이 아니다
BOUNDARY_SETTLED = re.compile(r"\[Lead 처분|의도적 제거\s*[—–:-]\s*\S")


def lost_behaviour(text: str) -> list:
    """F-1173 — Step 절의 경계(E-*) 줄이 현행 동작의 제거 · 퇴화를 말하는데, 같은 Step(하위 절까지)의 다른 줄이 그 id 로 되살리는 일을 적지 않았고
    그 줄에 처분(`[Lead 처분 …]` · `의도적 제거 — 근거`)도 없는 것 → [(줄, id, Step, 원문)]. 메모로만 남은 퇴화는 티켓 · 완료 조건에 닿지 않는다."""
    out, step, level, block = [], None, 0, []

    def close():
        for n, eid, ln in [(n, m.group(1), ln) for n, ln in block for m in [BOUNDARY_LINE.match(ln)] if m]:
            if CURRENT_BEHAVIOUR.search(ln) and LOST_BEHAVIOUR.search(ln) and not BOUNDARY_SETTLED.search(ln) \
                    and not any(re.search(re.escape(eid) + r"(?!\d)", x) and RESTORED.search(x) for k, x in block if k != n):
                out.append((n, eid, step, ln.strip()))
    for n, ln in fz_readers.unfenced_lines(text):
        h, m = MD_HEADING.match(ln), STEP_HEADING.match(ln)
        if m or h and len(h.group(1)) <= level:   # Step 안의 하위 제목은 그 Step 이다
            close()
            step, level, block = (m.group(1), len(h.group(1)), []) if m else (None, 0, [])
        elif step:
            block.append((n, ln))
    close()
    return out


REASON_HEAD = re.compile(r"이유|근거|까닭")
ALL_CLAIM = re.compile(r"모두|전부|뿐이|유일|하나도")
CODE_FILE = re.compile(r"(?<![\w-])[\w+-]+\.(?:swift|py|jsx?|tsx?|sh|mm?|h|cc?|cpp|kts?|java|go|rs|rb|plist|pbxproj|ya?ml|xcconfig|css|html)\b")


def stale_reasons(old: str, new: str) -> tuple:
    """F-1314 — 계획을 고치며 파일이 늘거나 빠졌는데 결정 표의 이유 칸이 옛 '모두 · 전부 · 뿐 · 유일' 문장을 글자 그대로 둔 행 → (는 파일, 빠진 파일, [(줄, 원문)])."""
    a, b = set(CODE_FILE.findall(old)), set(CODE_FILE.findall(new))
    kept, out, col, lines = {ln.strip() for ln in old.split("\n")}, [], None, fz_readers.outside_fences(new).split("\n")
    for i, ln in enumerate(lines, 1):
        if not ln.lstrip().startswith("|"):
            col = None
        elif i < len(lines) and TABLE_SEP.match(lines[i]):
            col = next((k for k, h in enumerate(fz_readers.md_cells(ln)) if REASON_HEAD.search(h)), None)
        elif a != b and col is not None and ln.strip() in kept and ALL_CLAIM.search("".join(fz_readers.md_cells(ln)[col:col + 1])):
            out.append((i, ln.strip()))
    return sorted(b - a), sorted(a - b), out


APPROVED_HEAD = re.compile(r"^#{2,4}\s+승인 항목\b")
NOTHING_APPROVED = re.compile(r"^\s*(?:[-*]\s+)?승인 항목\s*[:：]\s*없음\s*[—–-]\s*\S", re.M)   # 승인받은 문서 없이 시작한 계획
LIST_ROW = re.compile(r"^(\s*)(?:[-*+]|\d+[.)])\s+\S")
DROPPED_HEAD = re.compile(r"^#{2,4}\s+.*(?:하지 않는 것|하지 않는다|범위 밖|다음 판|뺀 것)")
TOLD_AT = re.compile(r"알림\s*[:：]\s*\S")


def _items(lines: list) -> list:
    """절의 항목(목록 · 번호 · 표 행) → [(줄, 원문, 처분을 읽을 글, 부모 번호 | None)]. 부모 번호는 이 목록의 자리다."""
    out, stack = [], []
    for n, ln in lines:
        m = LIST_ROW.match(ln)
        if m:
            depth = len(m.group(1).expandtabs(4))
            stack = [s for s in stack if s[0] < depth]
            out.append((n, ln.strip(), ln, stack[-1][1] if stack else None))
            stack.append((depth, len(out) - 1))
    for _, rows in fz_readers.md_tables(lines):
        for n, c in rows:                          # 처분 칸은 `S3` · `뺌` 으로 시작하는 첫 칸부터다 — 앞의 번호 칸은 항목이다
            at = next((i for i, x in enumerate(c) if i and re.match(r"(?:→\s*)?(?:S\d|뺌)", x)), 1)
            out.append((n, " | ".join(c), "→ " + " ".join(c[at:]), None))
    return out


def untold_drops(text: str) -> tuple:
    """F-1288 — (위반, 알리지 않은 뺀 항목). `## 승인 항목` 절의 줄은 `- <항목> → S3` 이나 `- <항목> → 뺌 — 알림: <적은 자리>` 다(표 행은 항목 뒤 칸 · 하위 항목은
    부모의 처분을 따른다). 그 절도 `승인 항목: 없음 — <사유>` 줄도 없으면 '하지 않는 것 · 범위 밖 · 다음 판' 절의 항목 가운데 알린 자리가 없는 것을 낸다."""
    lines, secs, cur, level = fz_readers.unfenced_lines(text), {"ok": [], "drop": []}, None, 0
    for n, ln in lines:
        h = MD_HEADING.match(ln)
        if cur == "ok" and h and len(h.group(1)) > level:
            continue                               # 승인 항목 절 안의 `### 뺀 것` 도 승인 항목이다
        kind = "ok" if APPROVED_HEAD.match(ln) else "drop" if DROPPED_HEAD.match(ln) else None
        if h and (kind or len(h.group(1)) <= level):
            cur, level = kind, len(h.group(1)) if kind else 0
        elif cur:
            secs[cur].append((n, ln))
    settled = lambda t: re.search(r"→\s*S\d", t) or ("→" in t and "뺌" in t.split("→")[-1] and TOLD_AT.search(t))   # noqa: E731
    bad, items = [], _items(secs["ok"])
    parents, done = {p for *_, p in items}, []
    for i, (n, ln, said, up) in enumerate(items):
        done.append(bool(settled(said)) or up is not None and done[up])
        if not done[i] and i not in parents:
            bad.append(f"승인 항목 줄 {n}: 알린 자리 없음 — `→ S<번호>` 나 `→ 뺌 — 알림: <승인 질문 · 진행 보고 자리>` 를 적는다(F-1288): {ln[:80]}")
    has = any(APPROVED_HEAD.match(ln) for _, ln in lines) or NOTHING_APPROVED.search(fz_readers.outside_fences(text))
    return bad, [] if has else [(n, ln) for n, ln, _, up in _items(secs["drop"]) if up is None and not TOLD_AT.search(ln)]


EXCLUDE = re.compile(r"([^()（）|:：.。\n]{1,60}?)\s*(?:은|는|을|를)?\s*(?:제외|빼고)(?![가-힣]*(?:하지|되지))(?![가-힣]*\s*\d+\s*(?:자|글자|줄|바이트|단어|개|건))")   # `공백 제외 200자` · `공백을 제외한 200자` 는 세는 법이지 대상이 아니다
ONLY = re.compile(r"대상\s*[:：]\s*([^()（）|.\n]{1,40}?)만(?![가-힣])")
is_name = lambda t: len(t) <= 20 and len(t.split()) <= 3   # noqa: E731 — 더 긴 글은 문장이다. 추적표에서 글자로 찾을 수 없어 판정하지 않고 알린다


def excluded_targets(requirement: str) -> list:
    """요구 원문의 제외 문구(`대상: A만 (B · C 제외)` · `B 는 빼고`)가 가리키는 대상 → [(줄, 대상)]. 같은 줄에 제외가 있으면 '만' 은 세지 않는다(같은 말의 뒷면이다)."""
    out = []
    for n, ln in enumerate(requirement.split("\n"), 1):
        hits = EXCLUDE.findall(ln) or ONLY.findall(ln)
        out += [(n, t) for h in hits for t in (re.sub(r"^[\W_]+|(?:에서|에는|에선|에게)?[\W_]*$", "", x) for x in re.split(r"\s*[·,/、]\s*|\s+및\s+", h)) if t]
    return out


def run_requirement(path: str, req: str) -> int:
    """F-1338 — 요구 원문의 제외 대상마다 추적표(rtm)에 그 이름이 든 행이 있는가. 파일을 못 읽으면 2."""
    try:
        doc, text = json.load(open(path, encoding="utf-8")), open(req, encoding="utf-8").read()
    except (OSError, ValueError) as exc:
        print(f"UNRUN: {type(exc).__name__}: {exc}")
        return 2
    plan = doc.get("plan") if isinstance(doc, dict) and isinstance(doc.get("plan"), dict) else doc
    rtm = [json.dumps(r, ensure_ascii=False) for r in (plan.get("rtm") or [])] if isinstance(plan, dict) else []
    found = excluded_targets(text)
    for n, t in [x for x in found if not is_name(x[1])]:
        print(f"  WARN 요구 {n}줄의 제외 문구는 대상 이름을 가르지 못해 판정하지 않았다: '{t}' — 추적표에 그 대상의 행이 있는지 눈으로 본다(F-1338)")
    found = [x for x in found if is_name(x[1])]
    miss = [(n, t) for n, t in found if not any(t in r for r in rtm)]
    for n, t in miss:
        print(f"  VIOLATION 요구 {n}줄의 제외 대상 '{t}' 이 추적표에 행으로 없다 — 대상마다 한 행을 두고, 구현이 그 문구와 다르면 이탈 이유와 결정한 사람을 적는다(modules/rtm.md · F-1338)")
    print(f"requirement-exclusions: 대상 {len(found)} · 행 없음 {len(miss)}")
    return 1 if miss else 0


def run_doc(path: str, root=None, findings=None, quiet: bool = False) -> int:
    try:
        with open(path, "r", encoding="utf-8") as fh:
            text = fh.read()
    except (OSError, UnicodeDecodeError) as exc:
        if not quiet:
            print(f"FAIL: plan 문서를 읽을 수 없다: {path} ({type(exc).__name__})")
        return 1
    v, notes = check_doc(text, root, findings)
    v += [f"줄 {n}: 경계 {eid} 가 현행 동작의 퇴화를 말하는데 {step} 의 수정 지시 · 확인에 {eid} 를 되살리는 줄이 없다 — 되살리면 그 동작이 지금 앱에 나타나는 장면(사진 · 좌표)과 함께 적고(받는 말: {RESTORE_WORDS}), "
          f"아니면 그 줄에 `의도적 제거 — <근거>` 를 단다(F-1173): {ln[:80]}" for n, eid, step, ln in lost_behaviour(text)]
    drops, untold = untold_drops(text)
    v += drops
    if untold and os.path.basename(path) == "plan-final.md":   # 확정본 — 빠진 근거는 경고가 아니다
        v.append(f"뺀 항목 {len(untold)}줄(줄 {[n for n, _ in untold][:5]})에 알린 자리가 없고 `## 승인 항목` 절도 없다 — 승인받은 문서가 있으면 항목마다 "
                 "`- <항목> → S<번호>` 나 `→ 뺌 — 알림: <자리>`, 없으면 `승인 항목: 없음 — <사유>` 한 줄을 적는다(F-1288)")
    here, older = glob.escape(os.path.dirname(path) or "."), []
    if os.path.basename(path) == "plan-final.md":   # 앞 판 = 마감을 통과한 판의 사본(stage_close 가 남긴다) 중 마지막 · 없으면 손으로 나눠 쓴 판 모두
        closed = [p for p in glob.glob(os.path.join(here, "closed", "plan-v*.md")) if re.search(r"plan-v\d+\.md$", p)]
        older = [max(closed, key=lambda p: int(re.search(r"(\d+)\.md$", p)[1]))] if closed else sorted(glob.glob(os.path.join(here, "plan-v*.md")))
    if not quiet:
        for n, ln in untold:
            print(f"  WARN 알린 자리 없음 줄 {n}: {ln[:100]} — 승인받은 항목이면 `## 승인 항목` 에 `→ 뺌 — 알림: <자리>` 로 적는다(F-1288)")
        seen = {}
        if not older and os.path.basename(path) == "plan-final.md":
            print("  낡은 근거 미측정 — 견줄 앞 판이 없다(첫 마감이면 정상 · F-1314)")
        for p in older:
            old = _lines_of(p)
            if old is None:
                notes.append(f"앞 판 {os.path.basename(p)} 을 못 읽어 낡은 근거를 대조하지 못했다(통과가 아니다 · F-1314)")
                continue
            more, less, rows = stale_reasons("\n".join(old), text)
            for n, ln in rows:
                seen.setdefault(n, (ln, os.path.basename(p), more, less))
        for n, (ln, name, more, less) in sorted(seen.items()):
            print(f"  WARN 낡은 근거 줄 {n}: {ln[:110]} — {name} 뒤 는 파일 {fz_readers.first_n(more, 4, ' · ') or '없음'} · 빠진 파일 {fz_readers.first_n(less, 4, ' · ') or '없음'} 에 이 문장을 다시 대 본다(F-1314)")
        for n in notes:
            print(f"  ⚠️ {n}")
        claims = unverified_claims(text)
        for ln, s in claims:
            print(f"  WARN 미검증 주장 줄 {ln}: {s[:100]}")
        if claims:
            print(f"  WARN 미검증 주장 {len(claims)}건 — 같은 줄에 [verified: 출처] 나 code-context 행 참조를 단다(위반 아님 · exit 무관)")
        in_gate2 = gate2_lines(text)
        g2 = sum(1 for ln, _ in claims if ln in in_gate2)
        if g2:
            print(f"  WARN Gate 2 절 미검증 주장 {g2}건 — 질문 전에 재측정(F-1230)")
        absent = absence_without_control(text)
        for ln, s in absent:
            print(f"  WARN 대조값 없는 부재 주장 줄 {ln}: {s[:100]}")
        if absent:
            print(f"  WARN 대조값 없는 부재 주장 {len(absent)}건 — 같은 줄에 [대조: 같은 도구가 주장이 겨누는 영역에서 찾은 양성 대조 · 저장소 전체 수]를 단다"
                  "(위반 아님 · exit 무관 · modules/cross-validation.md § Negative-Result Gate)")
        undecided = decided_without_source(text)
        for ln, s in undecided:
            print(f"  WARN 출처 없는 결정 완화 줄 {ln}: {s[:100]}")
        if undecided:
            print(f"  WARN 출처 없는 결정 완화 {len(undecided)}건 — 위험 표 완화 칸이 '결정됨' 이면 같은 행에 결정 출처(사용자 원문 인용 · 문서:줄)를 단다 · "
                  "못 달면 '미결 — 사용자 결정' 으로 쓴다(위반 아님 · exit 무관 · F-636)")
        for ln, kind, req in gpt_kind_inputs(text):
            if not kind:
                print("  WARN GPT kind 레지스트리(scripts/gpt-kinds.json)를 읽지 못했다 — kind 입력 대조를 하지 않았다")
            elif req is None:
                print(f"  WARN GPT kind 줄 {ln}: {kind} 는 등록되지 않은 kind 다(scripts/gpt-kinds.json) — 이름을 확인한다(F-871)")
            else:
                print(f"  WARN GPT kind 줄 {ln}: {kind} 는 {' · '.join(req)} 로만 받는다 — 산출물을 실을 입력(prompt-file · scope · requirement)이 없다(F-871)")
        for x in v:
            print(f"  VIOLATION {x}")
        print((f"integrity=FAIL ({len(v)} 위반) " if v else "INTEGRITY_PASS ") + os.path.basename(path))
    return 1 if v else 0


def run_work_dir(wd: str, root=None, findings=None) -> int:
    """F-801 — WORK_DIR 의 discover/*.md · plan/*.md 전부에 run_doc. 하나라도 위반이면 1 · 문서 0개도 1(측정 실패)."""
    docs = sorted(glob.glob(os.path.join(wd, "discover", "*.md")) + glob.glob(os.path.join(wd, "plan", "*.md")))
    if not docs:
        print(f"FAIL: 문서 0개 — {wd}/discover/*.md · plan/*.md (측정 실패 · 통과 아님)")
        return 1
    rcs = []
    for d in docs:
        print(f"── {os.path.relpath(d, wd)}")
        rcs.append(run_doc(d, root, findings))
    print(f"WORK-DIR-DOCS {len(docs)}개 · 위반 문서 {sum(1 for r in rcs if r)}개")
    return 1 if any(rcs) else 0


def run_one(path: str, quiet: bool = False) -> int:
    try:
        with open(path, "r", encoding="utf-8") as fh:
            doc = json.load(fh)
    except (OSError, ValueError) as exc:
        if not quiet:
            print(f"FAIL: 입력을 읽을 수 없다: {path} ({type(exc).__name__}: {exc})")
        return 1
    if isinstance(doc, list):   # plan/steps.json 은 steps 배열만 담아도 된다(gate_check.py --from-plan 과 같은 입력)
        doc = {"steps": doc}
    if not isinstance(doc, dict):
        if not quiet:
            print(f"FAIL: 최상위가 객체나 배열이 아니다: {path}")
        return 1
    v, notes = check(doc)
    if not quiet:
        for n in notes:
            print(f"  ⚠️ {n}")
        for x in v:
            print(f"  VIOLATION {x}")
    if v:
        if not quiet:
            print(f"integrity=FAIL ({len(v)} 위반) {os.path.basename(path)}")
        return 1
    if not quiet:
        print(f"INTEGRITY_PASS ({os.path.basename(path)} — 위반 0"
              + (f" · unavailable {len(notes)}건" if notes else "") + ")")
    return 0


def self_test(fixture_dir: str) -> int:
    """양성 1 + 음성 N. ⛔ 음성이 없으면 '검사기가 살아 있는가' 를 못 본다."""
    good = os.path.join(fixture_dir, "good.json")
    bads = sorted(glob.glob(os.path.join(fixture_dir, "bad-*.json")))
    if not os.path.isfile(good) or not bads:
        print(f"FAIL: fixture 부족 — good.json {os.path.isfile(good)} · bad-*.json {len(bads)}건")
        return 1
    passed, fails = 0, []
    if run_one(good, quiet=True) == 0:
        passed += 1
    else:
        fails.append("good.json 이 통과하지 않았다 (양성 실패)")
    for b in bads:
        if run_one(b, quiet=True) == 1:
            passed += 1
        else:
            fails.append(f"{os.path.basename(b)} 가 통과했다 (음성 실패 — 위반을 못 잡는다)")
    listing = bool(os.environ.get("FZ_SELFTEST_LIST"))
    bundle_cells = (("f599-read-bundle-split-suggested", "bad-read-bundle.json", '분해 제안: ["c.md", "d.md"]'),
                    ("f599-write-bundle-split-suggested", "bad-write-bundle.json", '분해 제안: ["new-a.js", "new-b.js"]'))
    for cell, name, want in bundle_cells:               # F-599 — 묶음 음성은 exit 만이 아니라 분해 제안(묶음 원문이 아닌 경로 배열)을 낸다
        try:
            with open(os.path.join(fixture_dir, name), "r", encoding="utf-8") as fh:
                got = check(json.load(fh))[0]
        except (OSError, ValueError) as exc:
            got = [f"fixture 를 읽을 수 없다 ({type(exc).__name__})"]
        if any(want in x for x in got):
            passed += 1
            if listing:
                print(f"PASS {cell}")
        else:
            fails.append(f"{cell} — 위반 {got} (기대 {want!r})")
            print(f"FAIL {cell}: 위반 {got} (기대 {want!r})")
    # 공백 든 한 경로는 묶음이 아니다 · 완결 경로 둘을 공백으로 붙이면 묶음이다(GPT check 8.5 P2)
    sp = [bundled_paths("Sources/My File.swift"), bundled_paths("App Resources/a.png, App Resources/b.png"),
          bundled_paths("scripts/a.py scripts/b.py"), bundled_paths("§X c.md, d.md (참고)")]
    cell = "f599-space-in-single-path-not-bundle"
    if sp == [[], ["App Resources/a.png", "App Resources/b.png"], ["scripts/a.py", "scripts/b.py"], ["c.md", "d.md"]]:
        passed += 1
        if listing:
            print(f"PASS {cell}")
    else:
        fails.append(f"{cell} — {sp}")
        print(f"FAIL {cell}: {sp}")
    cell = "string-verify-like-ledger"                  # 원장(gate_check.py --from-plan)이 받는 옛 꼴을 마감이 막지 않는다 · 빈 문자열은 여전히 위반
    sv = [check({"steps": [{"id": "S1", "verify": x}]})[0] for x in ("빌드 성공", " ")]
    if not sv[0] and sv[1]:
        passed += 1
        if listing:
            print(f"PASS {cell}")
    else:
        fails.append(f"{cell} — {sv}")
        print(f"FAIL {cell}: {sv}")
    doc = os.path.join(fixture_dir, "doc")
    doc_cells = 0
    if os.path.isdir(doc):                              # plan 문서 셀(round 2 S17) — 셀마다 양성(good.md) 대조를 함께 본다
        doc_cells = 7
        root, ents = os.path.join(doc, "root"), os.path.join(doc, "entries")

        def doc_v(name):
            with open(os.path.join(doc, name), "r", encoding="utf-8") as fh:
                return check_doc(fh.read(), root, ents)[0]
        good_v = doc_v("good.md")
        for cell, name, need in (("f432-plan-quote-mismatch", "bad-quote.md", ("인용이 원문과 다르다",)),
                                 ("f453-finding-claim-unquoted", "bad-finding.md", ("엔트리 원문 줄 인용", "레지스트리에서 열리지 않는다")),
                                 ("f315-amend-marker-left", "bad-amend.md", ("보강 표지 ⊕", "Step 제목 id 중복"))):
            got = doc_v(name)
            ok = not good_v and all(any(n in x for x in got) for n in need)
            if ok:
                passed += 1
                if listing:
                    print(f"PASS {cell}")
            else:
                fails.append(f"{cell} — 위반 {got} · good.md {good_v}")
                print(f"FAIL {cell}: 위반 {got} · good.md {good_v}")
        import tempfile   # F-1001 — F-100 주장을 F-1000 엔트리 포인터가 채우면 안 된다(번호 뒤 숫자가 이어지면 다른 finding) · 네 자리 주장은 제 포인터로 통과
        with tempfile.TemporaryDirectory() as fd:
            open(os.path.join(fd, "F-1000-example.md"), "w", encoding="utf-8").write("# x\n")
            other = check_doc("F-100 이 기록한 꼴 — entries/F-1000-example.md:1\n", None, fd)[0]
            own = check_doc("F-1000 이 기록한 꼴 — entries/F-1000-example.md:1\n", None, fd)[0]
        cell = "f1001-claim-pointer-full-id"
        doc_cells += 1
        if any("엔트리 원문 줄 인용" in x for x in other) and own == []:
            passed += 1
            if listing:
                print(f"PASS {cell}")
        else:
            fails.append(f"{cell} — 다른 번호 포인터 {other} · 제 포인터 {own}")
            print(f"FAIL {cell}: 다른 번호 포인터 {other} · 제 포인터 {own}")
        with open(os.path.join(doc, "claims.md"), "r", encoding="utf-8") as fh:   # F-185 — 경고 줄 집합이 정확히 근거 없는 두 줄
            text = fh.read()
        got = [ln for ln, _s in unverified_claims(text)]
        cell = "r3-f185-prose-claim-unverified-warn"
        if got == [5, 8] and check_doc(text)[0] == []:
            passed += 1
            if listing:
                print(f"PASS {cell}")
        else:
            fails.append(f"{cell} — 경고 줄 {got} (기대 [5, 8])")
            print(f"FAIL {cell}: 경고 줄 {got} (기대 [5, 8])")
        got = [ln for ln, _s in unverified_claims("합 35 · 행 76 이다\n실행 3 단계\n합 31 [verified: python3 count.py → 31]\n")]
        cell = "f801-prefix-count-claim"   # 단위가 앞에 오는 집계 꼴도 개수 주장이다 — 실행 3 · 출처 단 줄은 아니다
        if got == [1]:
            passed += 1
            if listing:
                print(f"PASS {cell}")
        else:
            fails.append(f"{cell} — 경고 줄 {got} (기대 [1])")
            print(f"FAIL {cell}: 경고 줄 {got} (기대 [1])")
        # F-611 · F-726 — 대조값 없는 부재 주장 경고 줄 집합이 정확히 5 · 6 · 7 · 15 ~ 19(빈 표지 · 0 뿐인 표지 · ID · 줄 번호만 든 표지 포함 · 출처만 단 줄 포함 · 대조값 · 능력 · 결정 · 10건 · 코드는 제외)
        with open(os.path.join(doc, "absence.md"), "r", encoding="utf-8") as fh:
            text = fh.read()
        got = [ln for ln, _s in absence_without_control(text)]
        cell = "t-domain-absence-claim-no-control-warn"
        if got == [5, 6, 7, 15, 16, 17, 18, 19] and check_doc(text)[0] == []:
            passed += 1
            if listing:
                print(f"PASS {cell}")
        else:
            fails.append(f"{cell} — 경고 줄 {got} (기대 [5, 6, 7, 15, 16, 17, 18, 19])")
            print(f"FAIL {cell}: 경고 줄 {got} (기대 [5, 6, 7, 15, 16, 17, 18, 19])")
        # 운영 경로 — fz-plan Gate 1 은 --plan-doc(run_doc)의 출력을 읽는다. 함수만 재면 run_doc 의 호출을 지워도 통과한다(채점 2차 ISSUE-005)
        import contextlib
        import io
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc_doc = run_doc(os.path.join(doc, "absence.md"))
        shown = re.findall(r"WARN 대조값 없는 부재 주장 줄 (\d+):", buf.getvalue())
        cell = "t-domain-run-doc-prints-warn-exit-0"
        if rc_doc == 0 and [int(x) for x in shown] == [5, 6, 7, 15, 16, 17, 18, 19] and "WARN 대조값 없는 부재 주장 8건" in buf.getvalue():
            passed += 1
            if listing:
                print(f"PASS {cell}")
        else:
            fails.append(f"{cell} — rc={rc_doc} 줄 {shown}")
            print(f"FAIL {cell}: rc={rc_doc} 줄 {shown}")
        # F-636 — 출처 없는 '결정됨' 완화 경고 줄 집합이 정확히 7(엔트리 plan-v1 수정 전 행) · 11(같은 행의 코드 파일:줄은 출처가 아니다) ·
        #   18(한국어 '결정에 따라 예상됨') · 24('대응' 칸의 '결정됨'). 출처 있는 행(따옴표 인용 · 완화 칸 · 다른 칸의 문서:줄 · 「」 인용 ·
        #   기록 tsv:줄) · 미결 표기(NOT decided · 미결 — 사용자 결정 · …갈지 결정 · 다르면 사용자 결정) · 결정론 · 인라인 코드 · 완화 칸 없는 표 ·
        #   산문 · 코드 블록은 0
        with open(os.path.join(doc, "risk-decided.md"), "r", encoding="utf-8") as fh:
            text = fh.read()
        got = [ln for ln, _s in decided_without_source(text)]
        cell = "f636-risk-decided-without-source-warn"
        if got == [7, 11, 18, 24] and check_doc(text)[0] == []:
            passed += 1
            if listing:
                print(f"PASS {cell}")
        else:
            fails.append(f"{cell} — 경고 줄 {got} (기대 [7, 11, 18, 24])")
            print(f"FAIL {cell}: 경고 줄 {got} (기대 [7, 11, 18, 24])")
        # 운영 경로 — 같은 경고가 --plan-doc(run_doc) 출력에 실리고 exit 는 그대로다(fz-plan Gate 1 은 run_doc 출력을 읽는다)
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc_doc = run_doc(os.path.join(doc, "risk-decided.md"))
        shown = re.findall(r"WARN 출처 없는 결정 완화 줄 (\d+):", buf.getvalue())
        cell = "f636-run-doc-prints-decided-warn-exit-0"
        if rc_doc == 0 and [int(x) for x in shown] == [7, 11, 18, 24] and "WARN 출처 없는 결정 완화 4건" in buf.getvalue():
            passed += 1
            if listing:
                print(f"PASS {cell}")
        else:
            fails.append(f"{cell} — rc={rc_doc} 줄 {shown}")
            print(f"FAIL {cell}: rc={rc_doc} 줄 {shown}")
        # F-871 — 'GPT <kind> 가 본다' 줄의 kind 가 산출물을 실을 자유 입력(prompt-file · scope · requirement)이 없거나 미등록이면 WARN.
        #   정상 kind(verify · review · independent-plan) · 모델 이름 · 코드 블록은 0 · --plan-doc 출력에 실리고 exit 는 그대로
        with open(os.path.join(doc, "kind-input.md"), "r", encoding="utf-8") as fh:
            text = fh.read()
        got = [(ln, k) for ln, k, _r in gpt_kind_inputs(text)]
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc_doc = run_doc(os.path.join(doc, "kind-input.md"))
        cell = "kind-input"
        if (got == [(6, "check"), (7, "final"), (8, "verfy")] and rc_doc == 0 and "WARN GPT kind 줄 6: check 는 cd · out 로만 받는다" in buf.getvalue()
                and "WARN GPT kind 줄 8: verfy 는 등록되지 않은 kind 다" in buf.getvalue()):
            passed += 1
            if listing:
                print(f"PASS {cell}")
        else:
            fails.append(f"{cell} — 경고 {got} rc={rc_doc}")
            print(f"FAIL {cell}: 경고 {got} rc={rc_doc}")
    # S9 — 계획 문서의 네 검사: 퇴화 경계 · 알리지 않은 뺌 · 파일이 바뀐 뒤 낡은 이유 · 제외 대상의 추적표 행
    def lines_of(fn, *a):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = fn(*a)
        return rc, buf.getvalue()

    import tempfile
    step = "#### S4 앱 배선\n\n- 확인: 네 조합의 최종 프레임\n- 수정 지시: 물리 쪽을 넘긴다{add}\n- 경계 E-D3: 현행 바는 카메라 자리를 피해 칸을 놓는다. 새 바는 아래 24 고정이라 카메라와 겹친다{mark}\n- 경계 E-D4: 창이 넓으면 새 값을 쓴다\n"
    ok_items = "## 승인 항목\n\n- 검사기를 넓힌다 → S3\n- 문서를 고친다 → 뺌 — 알림: 승인 질문 2번\n"
    with tempfile.TemporaryDirectory() as d:
        def doc_of(body, name="plan-x.md"):
            q = os.path.join(d, name)
            with open(q, "w", encoding="utf-8") as fh:
                fh.write(body)
            return q
        got = [lines_of(run_doc, doc_of(step.format(add=a, mark=m))) for a, m in (("", ""), (" · E-D3 카메라 회피를 되살린다(장면 shot-1.png)", ""), ("", " 의도적 제거 — 27.1 전용 화면에서만 나온다"), ("", " 의도적 제거 — "))]
        s9 = [("f1173-lost-behaviour-needs-step-or-reason", [r for r, _ in got] == [1, 0, 0, 1] and "E-D3" in got[0][1] and "S4" in got[0][1] and "E-D4" not in got[0][1], got)]
        t = lambda add="", mark="": step.format(add=add, mark=mark)   # noqa: E731
        lost = "- 경계 E-D3: 현행 이동이 사라진다\n"
        got = {k: lines_of(run_doc, doc_of(b))[0] for k, b in {
            "sub-heading": "### S3 배선\n\n#### 경계\n\n" + lost, "bash-comment": "### S3 배선\n\n```bash\n# 빌드\nmake\n```\n\n" + lost, "mention": t(" ") + "- 참고: E-D3 는 다음 판에서 본다\n",
            "deferred": t(" ") + "- 확인: E-D3 는 다음 판에서 확인한다\n", "no-longer": "### S3 배선\n\n- 경계 E-1: 현행 앱은 더는 부르지 않는다\n",
            "left-as-is": t(" ") + "- 참고: E-D3 는 그대로 둔다\n", "asked-only": t(" ") + "- 참고: E-D3 는 디자이너에게 확인한다\n",
            "not-shown": "### S3 배선\n\n- 경계 E-1: 기존 토스트가 뜨지 않는다\n", "becomes-hidden": "### S3 배선\n\n- 경계 E-1: 기존 토스트가 보이지 않게 된다\n"}.items()}
        fine = {k: lines_of(run_doc, doc_of(b))[0] for k, b in {
            "next-section": "### S3 배선\n\n- 수정 지시: 넘긴다\n\n### 위험\n\n" + lost, "fenced": "### S3 배선\n\n```\n" + lost + "```\n", "negative-current": "### S3 배선\n\n- 경계 E-1: 현행 앱은 로그인 없이 부르지 않는다. 새 코드도 같다\n",
            "avoids": t(" · E-D3 카메라 자리를 피해 칸을 놓는다(장면 shot-1.png)"), "puts-back": t(" · E-D3 회피를 다시 넣는다"), "check-line": t(" ") + "- 확인: E-D3 를 장면 shot-1.png 로 본다\n",
            "keeps-current": t(" · E-D3 현행 계산을 그대로 둔다"), "current-is-hidden": "### S3 배선\n\n- 경계 E-1: 현행 앱은 로그아웃 때 배너가 뜨지 않는다. 새 코드도 같다\n",
            "sub-heading-restores": "### S3 배선\n\n" + lost + "\n#### 확인\n\n- E-D3 이동을 유지한다(장면 shot-2.png)\n"}.items()}
        s9.append(("f1173-sub-heading-fence-and-mention", set(got.values()) == {1} and set(fine.values()) == {0}, (got, fine)))
        got = [lines_of(run_doc, doc_of(b)) for b in (ok_items, ok_items.replace(" — 알림: 승인 질문 2번", ""), ok_items.replace(" → S3", ""), "## 6. 하지 않는 것\n\n- 기존 검사기를 넓혀 재발을 막는다\n- 문서 정리 — 알림: 진행 보고\n")]
        s9.append(("f1288-dropped-approved-item-needs-told-at", [r for r, _ in got] == [0, 1, 1, 0] and "WARN 알린 자리 없음 줄 3" in got[3][1] and got[3][1].count("알린 자리 없음") == 1, got))
        head = "## 승인 항목\n\n"
        got = {k: lines_of(run_doc, doc_of(b))[1].count("VIOLATION") for k, b in {
            "indented": head + "- 묶음\n  - 검사기를 넓힌다 → S3\n  - 문서를 고친다\n", "numbered": head + "1. 검사기를 넓힌다\n", "sub-heading": head + "### 검사\n\n- 검사기를 넓힌다\n",
            "table": head + "| 항목 | 처분 |\n|---|---|\n| 검사기 | S3 |\n| 문서 | 뺌 |\n", "dropped-inside": head + "### 반영\n\n- 검사기 → S3\n\n### 뺀 것\n\n- 문서를 고친다\n",
            "after-dropped": head + "### 하지 않는 것\n\n- 검사기 → 뺌 — 알림: 승인 질문\n\n### 2차 반영\n\n- 문서를 고친다\n"}.items()}
        fine = {k: lines_of(run_doc, doc_of(b))[1].count("VIOLATION") for k, b in {
            "children-follow-parent": head + "- 검사기를 넓힌다 → S3\n  - 셀을 더한다\n", "group-of-settled": head + "- 묶음\n  - 검사기 → S3\n", "table": head + "| 항목 | 처분 |\n|---|---|\n| 검사기 | S3 |\n| 문서 | 뺌 — 알림: 승인 질문 |\n",
            "numbered-table": head + "| # | 항목 | 처분 | 자리 |\n|---|---|---|---|\n| 1 | 검사기 | S3 | |\n| 2 | 문서 | 뺌 | 알림: 승인 질문 |\n",
            "next-section": head + "- 검사기 → S3\n\n## 위험\n\n- 느리다\n"}.items()}
        kids = lines_of(run_doc, doc_of("## 하지 않는 것\n\n- 묶음\n  - 기존 검사기를 넓힌다\n"))[1].count("알린 자리 없음 줄")   # 하위 항목은 부모 한 줄로 센다
        s9.append(("f1288-every-item-shape", set(got.values()) == {1} and set(fine.values()) == {0} and kids == 1, (got, fine, kids)))
        drops_ = "## 하지 않는 것\n\n- 기존 검사기를 넓힌다\n"
        got = {k: lines_of(run_doc, doc_of(b, f))[0] for k, (b, f) in {
            "final-untold": (drops_, "plan-final.md"), "fenced-head": ("```\n## 승인 항목\n```\n\n" + drops_, "plan-final.md"), "bare-none": ("승인 항목: 없음\n\n" + drops_, "plan-final.md"),
            "draft": (drops_, "plan-x.md"), "declared-none": ("승인 항목: 없음 — 승인받은 문서 없이 시작했다\n\n" + drops_, "plan-final.md"), "told": (drops_.replace("넓힌다", "넓힌다 — 알림: 진행 보고"), "plan-final.md")}.items()}
        s9.append(("f1288-final-plan-needs-approved-items", list(got.values()) == [1, 1, 1, 0, 0, 0], got))
        table = "| 결정 | 채택 | 이유 |\n|---|---|---|\n| 통로 | 앱 메서드 | 부르는 곳이 모두 앱 타깃이다 |\n| 관찰 | 하나 | 주인이 있다 |\n\n파일: `App.swift`{more}\n"
        doc_of(table.format(more=""), "plan-v1.md")
        got = [lines_of(run_doc, doc_of(table.format(more=m).replace(*r), "plan-final.md"))[1].count("낡은 근거")
               for m, r in ((" · `HomeFeed.swift`", ("\0", "")), ("", ("\0", "")), (" · `HomeFeed.swift`", ("모두 앱 타깃이다", "모두 앱과 홈 패키지다")))]
        s9.append(("f1314-reason-outlives-file-change", got == [1, 0, 0], got))
        os.makedirs(os.path.join(d, "closed"))
        wide = table.format(more=" · `HomeFeed.swift`")
        for n, body in ((2, table.format(more="")), (10, wide)):   # 번호로 고른다 — 글자 순이면 v2 가 마지막이다
            with open(os.path.join(d, "closed", f"plan-v{n}.md"), "w", encoding="utf-8") as fh:
                fh.write(body)
        got = [lines_of(run_doc, doc_of(b, "plan-final.md"))[1].count("낡은 근거") for b in (wide, table.format(more=""))]
        shutil.rmtree(os.path.join(d, "closed"))
        os.rename(os.path.join(d, "plan-v1.md"), os.path.join(d, "kept"))
        none = [lines_of(run_doc, doc_of(wide, f))[1].count("낡은 근거 미측정") for f in ("plan-final.md", "plan-x.md")]
        os.rename(os.path.join(d, "kept"), os.path.join(d, "plan-v1.md"))
        s9.append(("f1314-last-closed-plan · nothing-to-compare-is-said", got == [0, 1] and none == [1, 0], (got, none)))
        fenced = lines_of(run_doc, doc_of("파일: `App.swift` · `HomeFeed.swift`\n\n```\n" + table.format(more="") + "```\n", "plan-final.md"))[1].count("낡은 근거")
        with open(os.path.join(d, "plan-v2.md"), "wb") as fh:
            fh.write(b"\xff\xfe")
        unread = lines_of(run_doc, doc_of(table.format(more=""), "plan-final.md"))[1]
        os.unlink(os.path.join(d, "plan-v2.md"))
        s9.append(("f1314-fenced-table · unreadable-old-plan-is-said", fenced == 0 and "plan-v2.md 을 못 읽어" in unread, (fenced, unread)))
        got = [t for _, t in excluded_targets("태블릿에서는 제외한다\n공백 제외 200자 이내\n공백을 제외한 200자\n공백 제외하고 200자 이내\n> 대상: 모바일만（폴더블 제외）\n")]
        with open(os.path.join(d, "steps.json"), "w", encoding="utf-8") as fh:
            json.dump({"steps": [], "rtm": []}, fh)
        long_ = lines_of(run_requirement, os.path.join(d, "steps.json"), doc_of("화면이 바뀌는 동안 새로 들어온 알림은 제외\n가이드를 잘 보고 뺄 것은 빼고\n", "req.md"))
        s9.append(("f1338-particle-count-and-long-targets", got == ["태블릿", "폴더블"] and long_[0] == 0 and long_[1].count("판정하지 않았다") == 2, (got, long_)))
        req = doc_of("> 대상: 모바일만 (태블릿 · 폴더블 제외)\n> 다크 모드는 빼고 만든다\n> 이 줄은 제외하지 않는다\n", "req.md")
        rows = [{"reqId": "R1", "requirement": "폴더블은 그대로"}, {"reqId": "R2", "requirement": "다크 모드 변경 없음"}]
        got = []
        for extra in ([], [{"reqId": "R3", "requirement": "태블릿 제외 — 폭 기준으로 가름 · 결정: 사용자"}]):
            with open(os.path.join(d, "steps.json"), "w", encoding="utf-8") as fh:
                json.dump({"steps": [], "rtm": rows + extra}, fh, ensure_ascii=False)
            got.append(lines_of(run_requirement, os.path.join(d, "steps.json"), req))
        only = [t for _, t in excluded_targets("대상: 모바일만\n")]
        s9.append(("f1338-excluded-target-needs-row", [r for r, _ in got] == [1, 0] and got[0][1].count("VIOLATION") == 1 and "'태블릿'" in got[0][1] and "대상 3" in got[0][1]
                   and only == ["모바일"] and lines_of(run_requirement, os.path.join(d, "none.json"), req)[0] == 2, (got, only)))
    for cell, ok, seen_ in s9:
        if ok:
            passed += 1
            if listing:
                print(f"PASS {cell}")
        else:
            fails.append(cell)
            print(f"FAIL {cell}: {str(seen_)[:600]}")
    # F-801 — --work-dir 는 discover/*.md · plan/*.md 둘 다 돈다(출처 없는 개수 줄 WARN 이 두 폴더 문서에서 나온다) · 문서 0개는 1
    import tempfile
    with tempfile.TemporaryDirectory() as wd:
        for rel, body in (("discover/a.md", "# a\n\n노브는 31개다.\n"), ("plan/b.md", "# b\n\n표의 행은 30개다.\n"),
                          ("plan/c.txt", "행은 9개다.\n")):
            os.makedirs(os.path.join(wd, os.path.dirname(rel)), exist_ok=True)
            with open(os.path.join(wd, rel), "w", encoding="utf-8") as fh:
                fh.write(body)
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc_wd = run_work_dir(wd)
        out = buf.getvalue()
        with tempfile.TemporaryDirectory() as empty, contextlib.redirect_stdout(io.StringIO()):
            rc_empty = run_work_dir(empty)
    cell = "f801-work-dir-discover-and-plan-docs"
    if (rc_wd == 0 and rc_empty == 1 and "WORK-DIR-DOCS 2개" in out and "노브는 31개다" in out and "표의 행은 30개다" in out
            and "c.txt" not in out):
        passed += 1
        if listing:
            print(f"PASS {cell}")
    else:
        fails.append(f"{cell} — rc={rc_wd} 빈 폴더 rc={rc_empty}")
        print(f"FAIL {cell}: rc={rc_wd} 빈 폴더 rc={rc_empty}\n{out[:400]}")
    for f in fails:
        print(f"  FAIL {f}")
    total = passed + len(fails)
    if fails:
        print(f"plan_integrity self-test {passed}/{total} passed")
        return 1
    print(f"INTEGRITY_SELFTEST_OK (양성 1 · 음성 {len(bads)} · 묶음 셀 {len(bundle_cells)} · 문서 셀 {doc_cells} — {passed}/{total})")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="plan 반환의 참조 무결성 검사")
    ap.add_argument("target", nargs="?", help="workflow-result.json 경로")
    ap.add_argument("--self-test", metavar="FIXTURE_DIR", nargs="?", help="fixture 디렉토리로 양성·음성 self-test(생략하면 tests/fixtures/plan-integrity)",
                    const=os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tests", "fixtures", "plan-integrity"))
    ap.add_argument("--plan-doc", metavar="MD", help="plan 마크다운(plan-v{N} · plan-final) 검사 — 인용 · finding 근거 · 단일 최신 상태")
    ap.add_argument("--root", help="--plan-doc 의 `경로:줄` 인용을 대조할 저장소 루트")
    ap.add_argument("--findings-dir", help="--plan-doc 의 finding 포인터를 대조할 레지스트리 entries/")
    ap.add_argument("--requirement", metavar="MD", help="요구 원문 — 제외 문구의 대상마다 추적표에 행이 있는지 본다(target 과 함께 · F-1338)")
    ap.add_argument("--work-dir", metavar="WD", help="WD/discover/*.md · WD/plan/*.md 전부에 --plan-doc 검사(F-801)")
    args = ap.parse_args()
    if args.self_test:
        return self_test(args.self_test)
    if args.work_dir:
        return run_work_dir(args.work_dir, args.root, args.findings_dir)
    if args.plan_doc:
        return run_doc(args.plan_doc, args.root, args.findings_dir)
    if not args.target:
        ap.print_help()
        return 2
    rc = run_one(args.target)
    return max(rc, run_requirement(args.target, args.requirement)) if args.requirement else rc


if __name__ == "__main__":
    sys.exit(main())
