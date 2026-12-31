#!/usr/bin/env python3
# lint:no-root-anchor — 플러그인 루트를 참조하지 않는다. 인자로 받은 템플릿 · 본문만 읽는다.
"""check_pr_template.py — PR 본문이 템플릿의 섹션 구조를 그대로 따랐는지 대조한다(F-397).

왜: "템플릿을 참조했다" 와 "산출물이 템플릿 구조다" 는 다른 명제다. 템플릿을 읽고도 섹션을 지우거나 새 계층을 신설해
실행마다 본문 모양이 달라졌다. 눈 대조 대신 섹션 제목을 diff 한다.

섹션: 템플릿에 ATX 제목(`#` …)이 있으면 ATX 제목, 없으면 구분선(`---` · `***` · `___`) 바로 앞 줄 — 본문도 같은 규칙으로 뽑는다.
      코드 펜스 안 · HTML 주석 안은 보지 않는다. 제목은 굵게 표시 · 끝 콜론 · 공백을 정규화해 비교한다(계층 깊이는 보지 않는다).
판정: 템플릿에만 있는 섹션(MISSING) · 본문에만 있는 섹션(EXTRA)은 실패다. 템플릿이 '해당 없으면 지우라' 고 한 섹션은
      `--allow-missing` 으로, 의도해 더한 섹션은 `--allow-extra` 로 이름을 댄다 — 의도된 차이만 통과한다.

위험 원천(`--risks STEP_FILE`, 여러 번): fz-code Step 산출물의 `## 기각한 위험` 절 — 행마다 `- `ID` — 기제 · 근거: … · 재현: …`,
      없으면 `없음` 한 줄. 행마다 ID 와 기제 이름이 본문(HTML 주석 밖)에 있어야 한다 — 템플릿에 전용 절이 없어도 같다(F-523:
      구현 중 드문 경우로 기각한 위험이 PR 까지 오지 않아 리뷰어가 같은 기제를 다시 찾았다). 절이 없거나 행 꼴이 어긋나면 대조 불가.

초안 뒤 검증(`--evidence DIR`, 여러 번 · F-1027): 그 폴더의 검증 산출물(EVIDENCE_EXT)이 본문 파일보다 나중에 바뀌었으면 막는다 —
      초안을 쓴 뒤 끝난 검증의 판정 · 처분이 본문 주장에 닿지 않은 채 게시됐다. 대조해 초안을 고쳐 저장하면 풀린다. 대조했는데 고칠 것이 없으면
      그 줄이 찍은 지문을 `--seen <지문>` 으로 준다 — 산출물 내용이 바뀌면 지문도 바뀌어 다시 막는다. 본문이 `-` 면 초안 시각을 몰라 대조 불가다.
      EVIDENCE_EXT 밖 확장자(`.log` 제외)의 새 파일 · 산출물 0개인 폴더는 막지 않고 WARN 한 줄로 알린다.

처분 이송(`--carry DOC`, 여러 번 · `--carried 대응 표` · F-1407): 계획 · 리뷰 문서에서 'PR 본문' 과 옮긴다는 동사가 함께 든 줄(울타리 밖)을 뽑아
      본문 문장과 하나씩 짝짓는다. 제목이나 콜론으로 끝나는 줄이면 그 아래 목록 항목이 처분이다. 대응 표는 Lead 가 쓰는 `| 처분 | 본문 문장 |` 두 칸이다.
      첫 칸은 처분 줄에, 둘째 칸은 본문(제목 · 주석 · 울타리 밖)에 글자 그대로 있어야 한다. 둘째 칸은 열 자 이상인 한 문장이고 다른 행이 쓴 문장은 다른 부분도 쓰지 못한다.
      처분 문장을 쉼표로 가른 조각마다 한 행이고, 한 행은 조각 하나만 맡는다. `두 건` 처럼 수를 적었으면 본문 문장이 있는 행이 그 수 이상이다.
      `해당 없음 — 사유` 는 옮기지 않기로 한 처분이다 — 수에 넣지 않고 `CARRY-NONE` 줄로 낸다. 짝이 없으면 `CARRY-MISSING` 이다.
      ⚠️ 쉼표와 수 없이 'A 와 B 를 적는다' 고 쓴 줄, 항목이 앞 문장이나 표의 다른 칸에 있는 줄은 한 조각이라 한 행으로 지나간다. 짝의 뜻이 맞는지도 사람이 본다.

사용: check_pr_template.py [--template FILE] --body FILE|- [--allow-missing 제목]... [--allow-extra 제목]... [--risks STEP_FILE]... [--evidence DIR]... [--seen 지문]... [--carry DOC]... [--carried 표] | --self-test
      (`--template` 은 `--risks` · `--evidence` · `--carry` 가 있을 때만 생략할 수 있다 — 템플릿 없는 저장소는 그것만 잰다)
exit: 0 일치(허용한 차이만) · 1 섹션 차이 · 위험 누락 · 옮기지 않은 처분 · 2 대조 불가(파일 없음 · 템플릿에서 섹션 0개 · 위험 원천 형식 밖 — ⛔ 통과 아님)
"""
# fz-readers: waived fence=1 — PR 템플릿의 제목 · 구분선을 울타리 밖에서 읽는다(GFM 3칸 들여쓰기 · 레지스트리 · 릴리즈 노트 밖 문서)
import argparse
import collections
import contextlib
import hashlib
import itertools
import os
import re
import sys
import tempfile

from fz_readers import md_cells

ATX = re.compile(r"^ {0,3}(#{1,6})(?=\s|$)\s*(.*?)\s*#*\s*$")   # 글이 없는 제목도 제목이다(GFM)
RULE = re.compile(r"^ {0,3}(?:-{3,}|\*{3,}|_{3,})\s*$")
FENCE = re.compile(r"^ {0,3}(```|~~~)")
COMMENT = re.compile(r"<!--.*?-->", re.S)
RISK_HEAD = re.compile(r"^##\s+기각한 위험\s*$")
RISK_ROW = re.compile(r"^-\s+`([^`]+)`\s+—\s+(.+?)\s+·\s+근거:\s+(.+?)\s+·\s+재현:\s+(.+?)\s*$")

CARRY = re.compile(r"PR ?본문.*?(?:적(?:는|을|고|기|습|어)|옮(?:긴|길|기|겨)|싣|실(?:는|을|어)|넣|남(?:긴|길|기|겨)|밝(?:힌|힐|히|혀)|추가|명시|기록)(?!\S{0,2}지\s?(?:않|말|못))")   # `싣지 않는다` 는 옮기지 않는다는 말이다
CARRY_WORDS = re.compile(r"PR ?본문\S*|(?:적|옮|싣|실|넣|남[긴길기겨]|밝|추가|명시|기록)\S*")   # 처분의 내용이 아닌 말 — 이것뿐인 조각은 앞 문장이나 앞 칸을 가리킨다
ITEM = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s+(.+)")
COMMA = re.compile(r"[,，、](?!\d)")
NUMBERS = {"두": 2, "세": 3, "네": 4, "다섯": 5, "여섯": 6}
COUNTED = re.compile(r"(?<![가-힣\d.])(두|세|네|다섯|여섯|\d+)\s*(?:(?:건|가지|항목)(?![가-힣])|(?:건|가지|항목)(?=[을를이가은는과와도])|개(?=\s*[(:：]))")
END = re.compile(r"(?<=[.!?。])\s+")   # 문장의 경계
SENTENCE = re.compile(END.pattern + r"|\s\|\s")   # 문장이나 표 칸의 경계
NO_CARRY = re.compile(r"해당 없음\s*[—–-]\s*\S")
CODE_SPAN = re.compile(r"(?<!`)(`+)(?!`).*?(?<!`)\1(?!`)")   # 여는 백틱과 길이가 같은 백틱이 닫는다(CommonMark)


EVIDENCE_EXT = (".md", ".json", ".patch", ".tsv", ".png", ".jpg", ".mov", ".mp4", ".gif")


def newer_evidence(body, dirs, seen=()):
    """(본문 파일보다 나중에 바뀐 검증 산출물 [(경로, 내용 지문)], WARN 줄). 본문 자신 · seen 지문은 뺀다. 폴더가 없으면 OSError — 볼 것이 없다는 뜻이 아니다."""
    at, me, late, warn = os.stat(body).st_mtime_ns, os.path.realpath(body), [], []
    for d in dirs:
        os.listdir(d)
        files = [p for root, _, fs in os.walk(d) for p in (os.path.join(root, f) for f in fs if not f.startswith(".")) if os.path.realpath(p) != me]
        if not any(p.lower().endswith(EVIDENCE_EXT) for p in files):
            warn.append(f"{d} 에 검증 산출물이 0개다 — 대조한 것이 없다")
        new = [p for p in files if (p.lower().endswith(EVIDENCE_EXT) or os.path.exists(p)) and os.stat(p).st_mtime_ns > at]   # 산출물이 아닌 깨진 링크는 볼 것이 없다
        late += [p for p in new if p.lower().endswith(EVIDENCE_EXT)]
        other = sorted(os.path.basename(p) for p in new if not p.lower().endswith(EVIDENCE_EXT + (".log",)))
        if other:
            warn.append(f"초안보다 나중에 생겼지만 종류를 모르는 파일: {' · '.join(other)} — 검증 결과면 본문과 대조한다")
    marks = []
    for p in sorted(late):
        with open(p, "rb") as fh:
            marks.append((p, hashlib.sha256(fh.read()).hexdigest()[:12]))
    return [(p, m) for p, m in marks if m not in seen], warn


def norm(title):
    t = re.sub(r"^#+\s*", "", title.strip())
    t = re.sub(r"\*\*|__", "", t)
    return re.sub(r"\s+", " ", t).strip().rstrip(":：").strip()


def _lines(text):
    out, fence = [], None
    for line in COMMENT.sub("", text).split("\n"):
        m = FENCE.match(line)
        if m:
            fence = None if fence == m.group(1) else (fence or m.group(1))
            out.append("")   # 울타리 앞뒤는 한 문단이 아니다
            continue
        if fence is None:
            out.append(line)
    return out


def sections(text, style=None):
    """(제목 목록, 쓴 규칙). style 이 없으면 고른다 — ATX 제목이 하나라도 있으면 'atx', 없으면 'rule'."""
    lines = _lines(text)
    atx = [norm(m.group(2)) for m in (ATX.match(ln) for ln in lines) if m]
    if style is None:
        style = "atx" if atx else "rule"
    if style == "atx":
        return [t for t in atx if t], style
    titles, prev = [], ""
    for ln in lines:
        if RULE.match(ln) and prev.strip():
            titles.append(norm(prev))
        prev = ln
    return [t for t in titles if t], style


def parse_risks(text):
    """Step 산출물 → [(ID, 기제)] · 형식 밖이면 ValueError(대조 불가). `없음` 한 줄 = 기각한 위험 0."""
    lines, inside, rows, none = text.split("\n"), False, [], False
    for ln in lines:
        if RISK_HEAD.match(ln):
            inside = True
            continue
        if inside and re.match(r"^#{1,2}\s", ln):
            break
        if not inside or not ln.strip():
            continue
        if ln.strip() == "없음":
            none = True
            continue
        m = RISK_ROW.match(ln.strip())
        if not m:
            raise ValueError(f"`## 기각한 위험` 행 꼴 밖 — {ln.strip()[:60]!r}")
        rows.append((m.group(1), m.group(2)))
    if not inside:
        raise ValueError("`## 기각한 위험` 절이 없다 — 위험 없음이면 `없음` 을 적는다")
    if none == bool(rows):
        raise ValueError("`## 기각한 위험` 절이 비었거나 `없음` 과 위험 행이 섞였다")
    return rows


def flat(text):
    return " ".join(text.split())


def carry_said(line):
    """'PR 본문에 적는다' 가 한 문장 · 한 칸 안에 든 자리 — 없으면 None. 문장을 넘어 이으면 상관없는 동사가 걸린다."""
    return next((s for s in SENTENCE.split(line) if CARRY.search(s)), None)


def carry_lines(text):
    """문서에서 PR 본문으로 옮기기로 한 처분 줄. 제목이나 콜론으로 끝나는 줄이면 그 아래 목록 항목이고, 항목이 없으면 그 줄 자신이다."""
    lines, out = _lines(text), []
    for i, ln in enumerate(lines):
        if not carry_said(ln):
            continue
        head, items, own = ATX.match(ln), [], ITEM.match(ln)
        for nxt in lines[i + 1:] if head or flat(ln).endswith((":", "：")) else []:
            m, h = ITEM.match(nxt), ATX.match(nxt)
            if (h and (not head or len(h.group(1)) <= len(head.group(1)))) or (not head and nxt.strip() and not m and not nxt.startswith(" ")):
                break
            items += [flat(m.group(1))] if m else []
        out += items or [flat(own.group(1) if own else ln)]
    return list(dict.fromkeys(out))


def carry_pieces(line):
    """처분 줄 → 조각. 처분 문장을 쉼표로 가르고, 옮긴다는 말뿐인 조각은 뺀다. 남는 것이 없으면 내용이 앞 문장이나 앞 칸에 있다 — 줄 전체가 조각 하나다."""
    return [p.strip() for p in COMMA.split(carry_said(line) or line) if re.search(r"\w{2,}", CARRY_WORDS.sub("", p))] or [line]


def blocks(lines):
    """본문 줄 → 문단 · 목록 항목 · 표 칸의 글. 문단 안의 줄바꿈은 문장을 나누지 않는다. 제목은 뺀다. 표는 머리 밑에 칸 수가 같은 구분선이 있는 것만이고 빈 줄이나 다른 덩이의 시작에서 끝난다. 머리보다 많은 칸은 화면에 나오지 않아 뺀다(GFM)."""
    out, wide = [""], 0   # wide = 지금 표의 머리 칸 수(표 밖이면 0)
    for a, b in zip(lines, [*lines[1:], ""]):
        cells, rule = md_cells(a), md_cells(b)
        if not a.strip() or ATX.match(a) or RULE.match(a) or ITEM.match(a) or a.lstrip().startswith(">"):
            wide = 0
        elif not wide and "|" in a + b and all(re.fullmatch(r":?-+:?", c) for c in rule) and len(cells) == len(rule):
            wide = len(rule)
        if wide:
            out += [*map(flat, cells[:wide]), ""]
        elif ATX.match(a) or RULE.match(b):   # 구분선 앞 줄은 제목이다
            out.append("")
        elif a.strip() and not ITEM.match(a):
            out[-1] = f"{out[-1]} {flat(a)}".strip()
        else:
            out.append(flat(a))
    return out


def spots(said, prose):
    """본문에서 그 글이 놓인 자리마다 (덩이, 첫 문장, 끝 문장)."""
    for i, text in enumerate(prose):
        bare = CODE_SPAN.sub(lambda m: "x" * len(m[0]), text)   # 인라인 코드 안의 마침표는 문장의 끝이 아니다
        for m in re.finditer(re.escape(said), text):
            k = len(END.findall(bare[:m.start()]))
            yield i, k, k + len(END.findall(bare[m.start():m.end()]))


def seat(wants):
    """원하는 것마다 고를 수 있는 자리 목록 → {원하는 것의 번호: 자리}. 자리가 찼으면 먼저 앉은 것을 옮겨 본다(이분 매칭) — 차례가 앉는 수를 바꾸지 않고, 앞의 것이 뒤의 것에 자리를 잃지 않는다."""
    held = {}

    def put(n, seen):
        for s in wants[n]:
            if s not in seen:
                seen.add(s)
                if s not in held or put(held[s], seen):
                    held[s] = n
                    return True
        return False
    for n in range(len(wants)):
        put(n, set())
    return {n: s for s, n in held.items()}


def carry(docs, table, body):
    """(짝이 없는 처분의 줄, 옮기지 않기로 한 처분의 줄, 처분 줄 수)"""
    lines = list(dict.fromkeys(ln for d in docs for ln in carry_lines(d)))   # 계획과 리뷰가 같은 처분을 적으면 하나다
    todo = [(ln, p) for ln in lines for p in carry_pieces(ln)]
    prose = blocks(_lines(body))
    rows = [[flat(c) for c in md_cells(ln)] for ln in _lines(table) if ln.lstrip().startswith("|")]
    rows = [r for r in rows if set("".join(r)) - set("-: ") and r != ["처분", "본문 문장"]]
    rows = [r if len(r) == 2 else (" | ".join(r), "") for r in rows]
    fits = [[k for k, (_, p) in enumerate(todo) if what and what in p] for what, _ in rows]
    skip = {n for n, (_, said) in enumerate(rows) if NO_CARRY.match(said)}
    for n in skip:
        fits[n] = [k for k in fits[n] if todo[k][1] == rows[n][0]] or fits[n]
    found = [list(spots(said, prose)) for _, said in rows]
    seats = [[(i, k) for i, k, end in at if k == end] for at in found]
    sat = seat(seats)
    lost, none = [], []
    for n, (what, said) in enumerate(rows):
        why = "첫 칸이 처분 줄의 한 조각에 글자 그대로 없다(쉼표를 넘으면 행을 나눈다)" if not fits[n] else \
            ("첫 칸이 처분 둘 이상에 맞는다 — 옮기지 않는 처분이 하나로 정해지게 길게 적는다. 글이 같은 처분이면 그 수만큼 행을 적는다" if len(fits[n]) > sum(fits[m] == fits[n] for m in skip) else None) if n in skip else \
            "본문 문장이 열 자보다 짧다" if len(said) < 10 else "본문에 그 문장이 없다" if not found[n] else "두 문장에 걸쳤다 — 한 문장만 적는다" if not seats[n] else \
            "다른 행이 이미 쓴 문장이다(처분마다 마침표나 목록으로 문장을 나눈다)" if n not in sat else None
        if why:
            lost.append(f"CARRY-MISSING {what} — {why}")
        elif n in skip:
            none.append(f"CARRY-NONE {what} — {said}")
    freed = seat([[n for n in skip if k in fits[n]] for k in range(len(todo))])
    wants = [(ln, {k}) for k, (ln, _) in enumerate(todo) if k not in freed]   # 조각마다 한 행. 적은 수가 더 크면 그 줄의 아무 조각에나 맞는 행이 더 있어야 한다
    single = len(wants)
    for ln in lines:
        n = max([NUMBERS.get(m.group(1)) or int(m.group(1)) for m in COUNTED.finditer(ln)], default=0)
        wants += [(ln, {k for k, (at, _) in enumerate(todo) if at == ln})] * (n - sum(at == ln for at, _ in wants))
    given = seat([[n for n in range(len(rows)) if n not in skip and ks & set(fits[n])] for _, ks in wants])
    told = set()
    for i, (ln, ks) in enumerate(wants):
        if i in given or i >= single and ln in told:
            continue
        told.add(ln)
        need, real = sum(at == ln for at, _ in wants), sum(wants[k][0] == ln for k in given)
        lost.append(f"CARRY-MISSING {todo[min(ks)][1]} — " + ("대응 표에 이 처분의 행이 없다" if i < single else f"{need}건이라 적었는데 본문 문장이 있는 행은 {real}개다"))
    return lost, none, len(lines)


def compare(template_text, body_text, allow_missing=(), allow_extra=()):
    tpl, style = sections(template_text)
    body, _ = sections(body_text, style)
    a, b = collections.Counter(tpl), collections.Counter(body)
    missing = list((a - b).elements())
    extra = list((b - a).elements())
    am, ae = {norm(x) for x in allow_missing}, {norm(x) for x in allow_extra}
    return {"style": style, "template": tpl, "body": body,
            "missing": [t for t in missing if t not in am], "extra": [t for t in extra if t not in ae],
            "allowed": [t for t in missing if t in am] + [t for t in extra if t in ae]}


def run(template, body, allow_missing=(), allow_extra=(), out=sys.stdout, risks=(), evidence=(), seen_marks=(), docs=(), carried=None):
    try:
        if evidence and body == "-":
            raise ValueError("--evidence 는 초안 파일이 있어야 잰다(--body FILE) — 표준 입력은 쓴 시각을 모른다")
        late, warn = newer_evidence(body, evidence, seen_marks) if evidence else ([], [])
        tpl = None
        if template is not None:
            with open(template, encoding="utf-8") as fh:
                tpl = fh.read()
        if body == "-":
            text = sys.stdin.read()
        else:
            with open(body, encoding="utf-8") as fh:
                text = fh.read()
        need = []
        for rp in risks:
            with open(rp, encoding="utf-8") as fh:
                need += [(rp, *r) for r in parse_risks(fh.read())]
        texts, table = [], bool(carried) and os.path.exists(carried)   # 처음 부를 때는 표가 아직 없다 — 옮길 처분이 있으면 아래가 쓰라고 한다
        for p in [*docs, *([carried] if table else [])]:
            with open(p, encoding="utf-8") as fh:
                texts.append(fh.read())
    except (OSError, UnicodeDecodeError, ValueError) as e:
        print(f"UNRUN: 읽지 못했다 — {e} (⛔ 통과 아님)", file=out)
        return 2
    r = compare(tpl, text, allow_missing, allow_extra) if tpl is not None else \
        {"style": "-", "template": [], "body": [], "missing": [], "extra": [], "allowed": []}
    if tpl is not None and not r["template"]:
        print("UNRUN: 템플릿에서 섹션을 찾지 못했다(ATX 제목 · 구분선 앞 줄 0개) — 대조할 틀이 없다 (⛔ 통과 아님)", file=out)
        return 2
    for t in r["missing"]:
        print(f"MISSING {t} — 템플릿 섹션이 본문에 없다(지우라는 지시가 있는 섹션이면 --allow-missing)", file=out)
    for t in r["extra"]:
        print(f"EXTRA {t} — 템플릿에 없는 섹션을 신설했다(의도한 것이면 --allow-extra)", file=out)
    seen = COMMENT.sub("", text)
    lost = [(rp, rid, mech) for rp, rid, mech in need if rid not in seen or mech not in seen]
    for rp, rid, mech in lost:
        print(f"RISK-MISSING {rid} — 기각한 위험의 ID · 기제 '{mech}' 가 본문에 없다({os.path.basename(rp)})", file=out)
    for p, mark in late:
        print(f"STALE-BODY {p} — 초안보다 나중에 생긴 검증 산출물이다: 그 판정 · 처분을 본문 주장과 하나씩 대조해 초안을 고쳐 저장하고 다시 돌린다 · "
              f"대조했는데 고칠 것이 없으면 --seen {mark}(F-1027)", file=out)
    gone, none, ncarry = carry(texts[:len(docs)], texts[-1] if table else "", text) if docs else ([], [], 0)
    for line in gone + none:
        print(line, file=out)
    if gone:
        print("↳ 대응 표(--carried)에 `| 처분 | 본문 문장 |` 행을 쓴다. 첫 칸은 처분 줄의 글, 둘째 칸은 본문의 문장을 글자 그대로 · 항목이 둘이면('A 와 B 를 적는다') 행도 둘 · "
              "본문에 없는 처분은 본문부터 고친다 · 옮기지 않기로 했으면 둘째 칸에 `해당 없음 — 사유`(F-1407)", file=out)
    for w in warn:
        print(f"WARN {w}", file=out)
    print(f"pr-template: style={r['style']} template={len(r['template'])} body={len(r['body'])} "
          f"missing={len(r['missing'])} extra={len(r['extra'])} allowed={len(r['allowed'])}"
          + (f" risks={len(need)} risk_missing={len(lost)}" if risks else "") + (f" stale={len(late)}" if evidence else "")
          + (f" carry={ncarry} carry_missing={len(gone)} carry_none={len(none)}" if docs else ""), file=out)
    return 1 if r["missing"] or r["extra"] or lost or late or gone else 0


def self_test():
    listing = bool(os.environ.get("FZ_SELFTEST_LIST"))
    passed, fails = 0, []

    class Sink:
        def __init__(self):
            self.text = ""

        def write(self, s):
            self.text += s

    def check(name, cond, got):
        nonlocal passed
        if cond:
            passed += 1
            if listing:
                print(f"PASS {name}")
        else:
            fails.append(name)
            print(f"FAIL {name}: {got}")

    tpl = ("<!-- 쓰지 않는 구역은 지운다 -->\n## 개요\n- \n\n## 바뀐 점\n- \n\n## 화면 비교, 기록\n| 전 | 후 |\n|---|---|\n\n"
           "## 점검 목록\n- [ ] 빌드\n")
    filled = ("## 개요\n- 진입 화면 버그 수정\n\n## 바뀐 점\n- 상태 초기화 순서\n\n```bash\n# 주석은 제목이 아니다\n```\n\n"
              "## 화면 비교, 기록\n| 전 | 후 |\n|---|---|\n\n## 점검 목록\n- [x] 빌드\n")
    dropped = filled.replace("## 화면 비교, 기록\n| 전 | 후 |\n|---|---|\n\n", "")
    added = filled.replace("## 바뀐 점\n", "## 바뀐 점\n### 살펴볼 곳\n- 순서만 봐 주세요\n")
    rule_tpl = "**개요**\n---\n- \n\n**바뀐 점**\n---\n- \n"
    with tempfile.TemporaryDirectory(prefix="fz-pr-template-") as d:
        def put(name, body):
            p = os.path.join(d, name)
            with open(p, "w", encoding="utf-8") as fh:
                fh.write(body)
            return p

        t = put("tpl.md", tpl)

        def go(body, *allow, extra=()):
            s = Sink()
            return run(t, put("body.md", body), allow, extra, s), s.text

        rc, out = go(dropped)
        rc_ok, _ = go(dropped, "화면 비교, 기록")
        check("f397-template-section-missing", rc == 1 and "MISSING 화면 비교, 기록" in out and rc_ok == 0, f"{rc} {rc_ok} {out}")
        rc, out = go(added)
        rc_ok, _ = go(added, extra=("살펴볼 곳",))
        check("f397-template-section-extra", rc == 1 and "EXTRA 살펴볼 곳" in out and rc_ok == 0, f"{rc} {rc_ok} {out}")
        rc, out = go(filled)
        check("template-filled-matches", rc == 0 and "missing=0 extra=0" in out, out)
        rt = put("rule.md", rule_tpl)
        s = Sink()
        rc_rule = run(rt, put("rb.md", "**개요**\n---\n- 수정\n"), (), (), s)
        check("rule-style-sections", rc_rule == 1 and "MISSING 바뀐 점" in s.text and "style=rule" in s.text, s.text)
        s1, s2 = Sink(), Sink()
        rc1 = run(os.path.join(d, "no-such.md"), put("b2.md", "x"), (), (), s1)
        rc2 = run(put("empty.md", "제목 없는 템플릿\n"), put("b3.md", "## 개요\n"), (), (), s2)
        check("unreadable-or-empty-template-unrun", rc1 == 2 and rc2 == 2 and "UNRUN" in s1.text + s2.text, f"{rc1} {rc2}")
        # F-1027 — 초안 뒤에 끝난 검증 · 초안을 고쳐 저장하면 풀린다 · 로그는 산출물이 아니다 · 표준 입력 · 없는 폴더는 대조 불가
        ev = os.path.join(d, "review")
        os.makedirs(ev)
        draft = os.path.join(ev, "pr-body.md")
        for name, at in (("review/gpt-validate.json", 2000), ("review/run.log", 3000), ("review/self-review.md", 500), ("review/pr-body.md", 1000)):
            put(name, filled)
            os.utime(os.path.join(d, name), (at, at))

        def st(body=draft, folder=ev, seen=()):
            s = Sink()
            return run(t, body, (), (), s, evidence=(folder,), seen_marks=seen), s.text
        (rc, out), (rc_in, out_in), rc_gone = st(), st("-"), st(folder=os.path.join(d, "none"))[0]
        mark = re.search(r"--seen (\w+)", out).group(1)
        rc_seen, _ = st(seen=(mark,))
        put("review/gpt-validate.json", filled + "\n새 판정\n")
        os.utime(os.path.join(ev, "gpt-validate.json"), (2000, 2000))
        rc_changed, _ = st(seen=(mark,))
        check("f1027-seen-mark-is-content — 대조를 끝낸 산출물의 지문을 주면 풀리고, 그 산출물 내용이 바뀌면 다시 막는다", (rc_seen, rc_changed) == (0, 1), f"{rc_seen} {rc_changed}")
        os.makedirs(os.path.join(d, "shots"))
        put("review/clip.webm", "x")
        put("review/.DS_Store", "x")
        os.symlink(os.path.join(d, "gone"), os.path.join(ev, "latest"))
        put("shots/none.txt", "x")
        _, out_warn = st()
        rc_empty, out_empty = st(folder=os.path.join(d, "shots"))
        check("f1027-unknown-kind-warns — 종류를 모르는 새 파일 · 산출물 0개 폴더는 WARN 한 줄(로그는 조용)",
              "clip.webm" in out_warn and "run.log" not in out_warn and ".DS_Store" not in out_warn and rc_empty == 0 and "0개다" in out_empty, f"{out_warn} | {out_empty}")
        os.utime(draft, (2500, 2500))
        rc_ok, out_ok = st()
        check("f1027-draft-older-than-verification", rc == 1 and out.count("STALE-BODY") == 1 and "gpt-validate.json" in out and (rc_ok, rc_in, rc_gone) == (0, 2, 2) and "stale=0" in out_ok and "표준 입력" in out_in,
              f"{rc} {rc_ok} {rc_in} {rc_gone} {out}")

        # F-1407 — 계획이 'PR 본문에 적는다' 로 정한 처분이 본문에 닿았는가. 화면과 처분은 지어냈다
        body = put("carry-body.md", "**요약**\n---\n- 되돌아갈 때도 같은 0.2초로 둘지 확인을 기다립니다\n- 움직임 줄이기에서도 0.2초를 그대로 둡니다\n\n<!-- 측정은 다음 판에서 합니다 -->\n```\n측정은 다음 판에서 합니다\n```\n")
        A, B = "되돌아갈 때도 같은 0.2초로 둘지", "움직임 줄이기에서도 0.2초를 그대로"

        def cy(plan, *rows, table=True, doc=None):
            s, tb = Sink(), "| 처분 | 본문 문장 |\n|---|---|\n" + "".join(f"| {a} | {b} |\n" for a, b in rows)
            rc = run(None, body, out=s, docs=(doc or put("plan.md", plan),), carried=put("carried.md", tb) if table else None)
            return rc, [ln.split(" — ")[0] for ln in s.text.splitlines() if ln.startswith("CARRY-")]
        two = "PR 본문에 '확인 대기' 두 건(취소 때 0.2초 복귀, 움직임 줄이기에서도 0.2초)을 적는다."
        ra, rb = ("취소 때 0.2초 복귀", A), ("움직임 줄이기에서도 0.2초", B)
        got = [cy(two, ra, rb), cy(two, rb), cy(two, ("취소 때 0.2초 복귀", "취소하면 바로 돌아옵니다"), rb), cy(two, ("취소 때 0.2초 복귀, 움직임 줄이기에서도 0.2초", A)),
               cy(two, ("취소 때 0.2초 복귀", "해당 없음 — 디자인이 답했다"), rb), cy("| 취소 때 0.2초 복귀 | 다음 티켓 몫(확인, 대기). PR 본문에 적는다 |", ra), cy("의도된 변경 2개(PR 본문에 적을 것): 취소 때 복귀 · 움직임 줄이기", ("취소 때 복귀", A)),
               cy("PR 본문에 취소 때 복귀, 움직임 줄이기를 적는다.", ("취소 때 복귀", A))]
        check("f1407-one-of-two — 처분 줄의 항목마다 본문 문장이 있어야 한다 · 하나만 있거나 본문에 없는 문장이거나 한 행으로 때우면 실패 · 해당 없음은 수에 넣지 않는다 · 수를 적었으면 그만큼 있어야 한다",
              [g[0] for g in got] == [0, 1, 1, 1, 1, 0, 1, 1] and got[1][1] == ["CARRY-MISSING PR 본문에 '확인 대기' 두 건(취소 때 0.2초 복귀"] and got[2][1] == ["CARRY-MISSING 취소 때 0.2초 복귀"]
              and got[3][1][0] == "CARRY-MISSING 취소 때 0.2초 복귀, 움직임 줄이기에서도 0.2초" and got[4][1][-1] == "CARRY-NONE 취소 때 0.2초 복귀"
              and got[7][1] == ["CARRY-MISSING 움직임 줄이기를 적는다."], got)
        pair = [("취소", A), ("취소 시 복귀", B)]
        got = [cy("PR 본문에 적을 것:\n- 취소 시 복귀\n- 취소 시 알림\n", *r) for r in (pair, pair[::-1], pair[:1])]
        got.append(cy("PR 본문에 취소 때 복귀 두 건을 적는다.", ("취소 때 복귀", A), ("취소 때 복귀", B)))
        ring = [("취소", A), ("알림", B), ("알림 동작", "세 번째로 적은 문장입니다")]   # 첫 칸이 저마다 처분 둘에 맞는다
        base, body = body, put("carry-body3.md", f"- {A}\n- {B}\n- 세 번째로 적은 문장입니다\n")
        got += [cy("PR 본문에 적을 것:\n- 취소 알림 동작\n- 취소 복귀\n- 알림 동작 확인\n", *(ring[i] for i in o)) for o in ((0, 1, 2), (2, 1, 0), (1, 0, 2))]
        body = put("carry-body3.md", f"- {A}\n" * 13)   # 자리 열셋에 행 열넷 — 모든 배치를 헤아리면 끝나지 않는다
        many = [f"{i}번째 처분" for i in range(10, 24)]
        full = cy("PR 본문에 적을 것:\n" + "".join(f"- {m}\n" for m in many), *((m, A) for m in many))
        check("f1407-many-same-seats — 같은 글이 여러 곳에 있어도 바로 답한다 · 자리가 모자란 행 하나만 짚는다", full == (1, ["CARRY-MISSING 23번째 처분"]), full)
        body = put("carry-body3.md", f"- {A}. {B}. 세 번째로 적은 문장입니다. 네 번째로 적은 문장입니다\n")
        orders = lambda plan, *r: [cy(plan, *o) for o in itertools.permutations(r)]   # noqa: E731
        three, two_of = "PR 본문에 적을 것:\n- 하나째\n- 둘째\n- 셋째\n", "PR 본문에 적을 것:\n- 취소 시 복귀\n- 취소 시 알림 두 건\n"
        span = orders(three, ("하나째", f"{A}. {B}"), ("둘째", f"{B}. 세 번째로 적은"), ("셋째", A)) + orders(three, ("하나째", A), ("둘째", B), ("셋째", "세 번째로 적은 문장입니다"))
        check("f1407-one-sentence-each — 두 문장에 걸친 글을 적은 행은 차례와 상관없이 그 행만 막힌다 · 한 문장씩 적으면 된다",
              [(rc, sorted(x)) for rc, x in span] == [(1, ["CARRY-MISSING 둘째", "CARRY-MISSING 하나째"])] * 6 + [(0, [])] * 6, span)
        full_, one_ = [("취소 시 복귀", A), ("취소 시", B), ("취소 시", "세 번째로 적은 문장입니다")], ("취소 시", "해당 없음 — 디자인이 답했다")
        got_n = [*orders(two_of, *full_), *orders(two_of, *full_[:2]), cy(two_of, one_, *full_[1:]), cy(two_of, ("취소 시 복귀", one_[1]), *full_[1:]), cy(two_of, ("취소 시 알림 두 건", one_[1]), *full_),
                 cy("PR 본문에 적을 것:\n- 취소\n- 취소 시 알림\n", ("취소", one_[1]), ("취소 시 알림", A)), carry(["PR 본문에 적을 것:\n- 하나째\n- 둘째 세 건\n"], f"| 둘째 세 건 | {A} |", f"- {A}\n")[0]]
        shared, no, split = ["- 복귀 안내, 가나다", "- 복귀 안내, 라마바 두 건"], ("복귀 안내", one_[1]), [("가나다", A), ("라마바", B)]
        got_n += [cy("PR 본문에 적을 것:\n" + "\n".join(o) + "\n", no, ("복귀 안내", "세 번째로 적은 문장입니다"), *split)[1][:1] for o in (shared, shared[::-1])] + [cy("PR 본문에 적을 것:\n- 복귀 안내, 가나다\n- 복귀 안내, 라마바\n", no, no, *split)]
        check("f1407-count-per-disposition — 여러 처분에 맞는 행은 수를 적은 처분의 모자란 자리부터 채운다 · 모자라면 차례와 상관없이 막는다 · 해당 없음 행은 처분 하나에만 맞아야 하고(글이 같은 처분이면 그 수만큼 행이 있어야 한다) 수에 들지 않는다",
              got_n == [(0, [])] * 6 + [(1, ["CARRY-MISSING 취소 시 알림 두 건"])] * 2 + [(1, ["CARRY-MISSING 취소 시"]), (0, ["CARRY-NONE 취소 시 복귀"]), (0, ["CARRY-NONE 취소 시 알림 두 건"]),
                        (0, ["CARRY-NONE 취소"]), ["CARRY-MISSING 하나째 — 대응 표에 이 처분의 행이 없다", "CARRY-MISSING 둘째 세 건 — 3건이라 적었는데 본문 문장이 있는 행은 1개다"],
                        *[["CARRY-MISSING 복귀 안내"]] * 2, (0, ["CARRY-NONE 복귀 안내"] * 2)], got_n)
        body = base
        check("f1407-short-first-cell — 첫 칸이 여러 처분에 맞아도 행의 차례가 답을 바꾸지 않는다 · 짝이 없는 처분은 그대로 막는다 · 한 처분을 두 행으로 적어도 된다", got == [(0, []), (0, []), (1, ["CARRY-MISSING 취소 시 알림"]), *[(0, [])] * 4], got)
        got = [cy(p, *r) for p in ("## PR 본문에 적을 것\n\n- 취소 때 복귀\n\n### 확인\n1. 움직임 줄이기\n\n## 위험\n- 되감기\n", "PR 본문에 적을 것:\n- 취소 때 복귀\n- 움직임 줄이기\n\n그 밖의 일\n- 되감기\n")
               for r in ([("취소 때 복귀", A), ("움직임 줄이기", B)], [("취소 때 복귀", A)])] + [cy("## PR 본문에 옮길 것\n취소 때 복귀를 알린다\n")]
        check("f1407-heading-list — 제목이나 콜론으로 끝나는 줄이면 그 아래 목록 항목이 처분이다 · 다음 절의 항목은 아니다 · 목록이 없으면 그 줄이 처분이다",
              got == [(0, []), (1, ["CARRY-MISSING 움직임 줄이기"])] * 2 + [(1, ["CARRY-MISSING ## PR 본문에 옮길 것"])], got)
        got = [cy(two, table=False)[0], cy("PR 본문 대조는 넷째다. 파일은 새 폴더로 옮긴다.\n| PR 본문 대조 | 파일을 새 폴더로 옮긴다 |\n취소 동작을 PR 본문에 적었다.\n본문 어조는 합니다체다. PR 본문에 재지 못한 값은 싣지 않는다.\n```\nPR 본문에 적는다\n```\n")[0], cy("PR 본문에 측정을 적는다", ("측정", "측정은 다음 판에서 합니다"))[0],
               cy(two, ra, rb, ("없는 처분", "움직임 줄이기에서도 0.2초를"))[0], cy(two, ra, rb, doc=os.path.join(d, "no-such.md"))[0],
               *(run(None, body, out=Sink(), docs=(put("plan.md", p),), carried=os.path.join(d, "no-table.md")) for p in (two, "옮길 것이 없는 계획"))]
        check("f1407-row-missing — 표가 없으면 실패 · 지난 일 · 울타리 안은 처분이 아니다 · 본문의 주석과 울타리에만 있는 문장 · 처분 줄에 없는 첫 칸은 실패 · 못 읽은 문서는 2 · 아직 쓰지 않은 표는 빈 표다",
              got == [1, 0, 1, 1, 2, 1, 0], got)
        got = [cy(f"PR 본문에 {s} 적는다", (s, A)) for s in ("기기 자세 항목을 뺀 까닭을", "모두 건너뛴 까닭을", "iOS 27.2 항목을", "1,200줄을 옮긴 까닭을", "앞 리뷰 두 건의 결과를")]
        check("f1407-other-number — 다른 낱말의 끝 글자 · 뒤가 이어지는 낱말 · 판 번호 · 자릿수 쉼표 · 다른 말을 꾸미는 수는 항목 수로 세지 않는다", [g[0] for g in got] == [0] * 5, got)
        got = [cy(two, ra, ("움직임 줄이기에서도 0.2초", A)), cy(two, ra, ("움직임 줄이기에서도 0.2초", A[:12])), cy(two, ra, ("움직임 줄이기에서도 0.2초", "그대로 둡니다"))]
        parts = [("취소 때 0.2초 복귀", "버튼을 숨기면 화면이"), ("움직임 줄이기에서도 0.2초", "넓어져서 글이 더 보입니다")]
        same, whole = body, []
        for text in ("- 버튼을 숨기면 화면이 넓어져서 글이 더 보입니다\n", "- 버튼을 숨기면 화면이 바뀝니다. 넓어져서 글이 더 보입니다\n", "| 버튼을 숨기면 화면이 바뀜 | 넓어져서 글이 더 보입니다 |\n| 가 | 나 |\n",
                     "|버튼을 숨기면 화면이 바뀜|넓어져서 글이 더 보입니다|\n|---|---|\n", "| 가 | 나 |\n|---|---|\n| 버튼을 숨기면 화면이 바뀜 | 넓어져서 글이 더 보입니다 |\n", "버튼을 숨기면 화면이 ``Error. `Retry`` 넓어져서 글이 더 보입니다\n", "버튼을 숨기면 화면이 바뀜 | 넓어져서 글이 더 보입니다\n---|---\n",
                     "버튼을 숨기면 화면이 바뀜 | 넓어져서 글이 더 보입니다\n---\n", "| 가 | 나 |\n|---|---|\n\n버튼을 숨기면 화면이 바뀜 | 넓어져서 글이 더 보입니다\n", "버튼을 숨기면 화면이 `Error. Retry` 넓어져서 글이 더 보입니다\n",
                     "버튼을 숨기면 화면이\n넓어져서 글이 더 보입니다\n", "버튼을 숨기면 화면이 바뀝니다.\n넓어져서 글이 더 보입니다\n"):
            body = put("carry-body2.md", text)
            whole.append(cy(two, *parts)[0])
        body = put("carry-body2.md", "- 버튼을 숨기면 화면이 바뀝니다. 넓어져서 글이 더 보입니다\n")
        whole.append(cy(two, ("취소 때 0.2초 복귀", "화면이 바뀝니다. 넓어져서"), parts[1])[0])
        body = put("carry-body2.md", "- 취소: 그대로 0.2초로 둡니다\n- 줄이기: 그대로 0.2초로 둡니다\n")
        swap = [("취소 때 0.2초 복귀", "그대로 0.2초로 둡니다"), ("움직임 줄이기에서도 0.2초", "취소: 그대로 0.2초로")]
        whole += [cy(two, *swap)[0], cy(two, *swap[::-1])[0], cy(two, *swap, ("취소 때 0.2초 복귀", "줄이기: 그대로 0.2초로"))[0]]
        after = "| 가 | 나 |\n|---|---|\n%s버튼을 숨기면 화면이\n넓어져서 글이 더 보입니다\n"
        for text in ("## 버튼을 숨기면 화면이 바뀝니다\n\n넓어져서 글이 더 보입니다\n", "버튼을 숨기면 화면이 바뀝니다\n---\n넓어져서 글이 더 보입니다\n",
                     "| 버튼을 숨기면 화면이 바뀜 | 넓어져서 글이 더 보입니다 |\n|---|:|\n", after % "## ", after % "> ", after % "- ", after % "***\n", after % "```\n코드\n```\n", after % "##\n", after % "",
                     "| 버튼을 숨기면 화면이 바뀜 | 넓어져서 글이 더 보입니다 |\n|:--|:-:|\n", "| 가 | 나 |\n|---|---|\n| 버튼을 숨기면 화면이 바뀜 | 값 | 넓어져서 글이 더 보입니다 |\n",
                     "| 가 | 나 |\n|---|---|\n| 버튼을 숨기면 화면이 바뀜 | 값 | 넓어져서 글이 더 보입니다 |\n|---|---|---|\n", "| 가 |\n|---|---|\n| 버튼을 숨기면 화면이 바뀜 | 넓어져서 글이 더 보입니다 |\n"):
            body = put("carry-body2.md", text)
            whole.append(cy(two, *parts)[0])
        body = same
        check("f1407-reused-sentence — 다른 행의 문장이나 그 일부 · 같은 문장의 다른 부분을 쓰면 실패 · 한 줄 안의 다른 문장과 표의 다른 칸은 된다 · 구분선이 없거나 칸 수가 다르거나 빈 줄 뒤에 온 세로줄 · 표 바로 밑의 제목 · 인용 · 목록 · 가로줄 · 울타리 · 머리보다 많은 칸 · 줄바꿈 · 인라인 코드 안의 마침표는 문장을 나누지 않는다 · 제목은 본문이 아니다 · 두 문장에 걸친 글은 받지 않는다 · 같은 글이 두 곳에 있으면 행의 차례와 상관없이 자리를 찾는다 · 열 자보다 짧은 문장도 실패",
              [g[0] for g in got] == [1] * 3 and all(g[1][0] == "CARRY-MISSING 움직임 줄이기에서도 0.2초" for g in got) and whole == [1, 0, 1, 0, 0, 1, 0, 1, 1, 1, 1, 0, 1, 0, 0, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 0, 0, 1, 1, 1], (got, whole))
        twice = [put("plan.md", "취소 때 복귀를 PR 본문에 적는다.\n"), put("review.md", "- 취소 때 복귀를 PR 본문에 적는다.\n"), put("other.md", "움직임 줄이기를 PR 본문에 적는다.\n")]
        got = [run(None, body, out=Sink(), docs=tuple(d_), carried=put("carried.md", f"| 취소 때 복귀 | {A} |\n")) for d_ in (twice[:2], twice)]
        check("f1407-same-in-two-docs — 계획과 리뷰가 같은 처분을 적으면 행 하나로 된다(목록 표시는 보지 않는다) · 다른 처분은 따로 센다", got == [0, 1], got)
        with contextlib.redirect_stdout(Sink()), contextlib.redirect_stderr(Sink()):
            got = [main(["--body", body, "--carry", twice[0], *more, "--carried", os.path.join(d, "carried.md")]) for more in ([], ["--carry", twice[2]])]
        check("f1407-cli — 명령줄로 문서를 여러 번 주면 모두 읽고 막힌 값을 그대로 돌려준다 · 템플릿이 없어도 된다", got == [0, 1], got)

    total = passed + len(fails)
    print(f"self-test {passed}/{total} passed")
    return 0 if not fails else 1


def main(argv):
    if argv[:1] == ["--self-test"]:
        return self_test()
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--template")
    ap.add_argument("--body", required=True, help="본문 파일 · '-' 면 stdin")
    ap.add_argument("--allow-missing", action="append", default=[], metavar="제목")
    ap.add_argument("--allow-extra", action="append", default=[], metavar="제목")
    ap.add_argument("--risks", action="append", default=[], metavar="STEP_FILE", help="`## 기각한 위험` 절이 있는 Step 산출물(F-523)")
    ap.add_argument("--evidence", action="append", default=[], metavar="DIR", help="검증 산출물 폴더 — 초안보다 나중에 생긴 것이 있으면 막는다(F-1027)")
    ap.add_argument("--seen", action="append", default=[], metavar="지문", help="대조했는데 본문에 고칠 것이 없던 산출물의 내용 지문(STALE-BODY 줄이 찍는다)")
    ap.add_argument("--carry", action="append", default=[], metavar="DOC", help="'PR 본문에 적는다' 처분이 든 계획 · 리뷰 문서(F-1407)")
    ap.add_argument("--carried", metavar="표", help="처분과 본문 문장을 짝지은 표 — `| 처분 | 본문 문장 |`")
    a = ap.parse_args(argv)
    if a.template is None and not a.risks and not a.evidence and not a.carry:
        ap.error("--template 이 필요하다(--risks · --evidence · --carry 만 줄 때만 생략한다)")
    return run(a.template, a.body, a.allow_missing, a.allow_extra, risks=a.risks, evidence=a.evidence, seen_marks=a.seen, docs=a.carry, carried=a.carried)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
