#!/usr/bin/env python3
# lint:no-root-anchor — 플러그인 루트를 참조하지 않는다. 인자로 받은 작업 폴더 · 스펙 · 컴포넌트 폴더만 읽는다.
"""check_journal_claims.py — 탐색 저널의 단정 문장이 근거 칸을 같은 줄에 갖는지, 미확인 표지를 전수로 처분했는지 잰다(fz-discover Gate 3).

저널은 다음 스킬과 사용자 질문의 입력이다. 표지가 문장에서 떨어지면 잰 적 없는 것이 사실로 옮겨진다. 그래서 문장 꼴마다 같은 줄에 적을 칸을 둔다.

| 문장 꼴 | 같은 줄에 적는 것 |
|---|---|
| `현행과 같다` · `N pt 까지`(F-1094) | `대조: <무엇과> · N점` — 비교한 대상과 잰 점 수 |
| 잰 비교 판정 `A 와 같다`(F-1099) | `적용: <바꾼 값이 켜졌다는 기록 줄 · 화면>` |
| 측정을 인용한 `권고`(F-1100) | `잰 장면 N · <런타임> · 못 잰 것: <범위 | 없음>` — 권고하는 꼴 그대로 잰 수 |
| `막힌다` · `막는다` · `동작한다` · `동작하지 않는다`(F-1112) | `모양: <상태> 잼 · <상태> 못 잼` — 상태마다. 저널에 `모양 상태: 펼침 · 접힘 · …` 을 적었으면 그 상태 전부, 모양이 하나뿐이면 `모양 상태: 하나 — <사유>` 한 줄 |
| 질문 · 프로브 절의 시뮬 · 런타임 · 기기 전제(F-1072) | 저널에 `런타임 목록: <명령> → <결과>` 와 `만들기 시험: <명령> exit N`(코드 울타리 안이어도 된다 · 명령은 그 플랫폼의 것 — 언어 팩의 빌드 문서가 정한다) |
| 결정 질문 — 질문 절의 `- Q1 …` · `### Q1 …` · `| Q1 | …` · 물음으로 끝나는 항목(F-1070 · F-1092) | `스펙: "<문장>"` 또는 `스펙: 없음 — "<낱말>" 적중 0 · exit 1`. 적중이 있으면 `없음` 이 아니라 그 문장을 인용한다. `--spec` 이 있으면 인용과 적중 수를 다시 세고, 없으면 세지 않았다고 알린다 |
| 표의 `코드 판독` 표지(F-1316) | 판정 칸에도 표지가 남는다. 그 id 를 옮긴 질문 · 판정 줄에도 남는다 |
| 가정 표지가 붙은 부호 있는 수(`+13` · `-13`)(F-1071) | 같은 수가 나오는 모든 문서의 모든 줄에 가정 표지나 출처 정정(`+13 → +8`) |

'저널에 한 줄' 은 discover/*.md 어느 문서에 있어도 된다.

표 둘 — 갈래를 비교하는 표(`갈래` · `A/B` 칸 · 부르는 곳만 늘어놓은 목록은 뺀다)는 `기제 켜짐` 칸을 채운다. 꺼져 있으면 결과는 `판별 불가` 다(F-1073). 런타임 · 기기 사이에서
누름 · 끌기를 비교하는 표는 `앱이 받은 입력` 칸을 채운다 — 도구에 준 값이 같아도 앱이 받은 값은 다를 수 있다(F-1088).

미확인 전수(F-1069 · F-1076 · F-1095) — discover/*.md 에서 UNMEASURED 낱말이 든 줄을 모두 세고, 저널의 `남은 미확인` 절과 맞춘다:
  `적중: discover-journal.md 10 · inventory.md 5 · exit 0` 한 줄과 표 `| 자리 | 분류 | 사유 | 추천에 주는 영향 |`. 분류는 쟀음 · 잴 수 있음 · 못 함 · 사람 결정이다. `잴 수 있음` 이 남거나,
  행이 적중보다 적거나, 추천을 바꿀 수 있는데(`바뀐다` · `달라진다` · `가른다`) 재지 않았으면 막는다. 0건이면 절이 없어도 된다.

입력 꼴(F-1097, `--component DIR`) — 컴포넌트의 시간 · 거리 문턱을 뽑고, 있으면 정책 대조 표가 짧은 탭 · 문턱 넘는 누름 · 끌기 · 바 밖 손 뗌 칸을 채웠는지 본다.
대상 트리(F-1066, `--tree DIR`) — 탐색을 시작할 때 `--tree-only` 로 `git status --porcelain` 을 evidence/tree-start.txt 에 적고(다시 시작하면 새로 적는다), 끝에서 늘어난
  파일을 경고로 낸다(막지 않는다).

⛔ 재지 못하는 것: 칸에 적은 말이 참인가. 칸이 비었는지와 센 수가 맞는지만 본다.
usage: check_journal_claims.py WORK_DIR [--spec PATH]... [--component DIR] [--tree DIR] | WORK_DIR --tree DIR --tree-only | --self-test
exit: 0 통과(경고 포함) · 1 위반 · 2 못 잼(저널 없음 · 인자 경로 없음 · git 실패)
"""
from __future__ import annotations

import argparse
import contextlib
import glob
import io
import os
import re
import subprocess
import sys
import tempfile

import fz_readers

ASSUMED = re.compile(r"가정|추정|미검증")
HEDGE = re.compile(r"가정|추정|미검증|코드 판독|정정|틀렸")
UNMEASURED = re.compile(r"미검증|미측정|미판정|미실행|미관측|정하지 못한|확인 장면|돌려 보지 않|plan 몫")
QUESTION = re.compile(r"^\s*(?:[-*]|\d+\.|#{2,6}|\|)\s+\**(?:\[[^\]]*\]\s*)?([A-ZＡ-Ｚ]+\d*-?Q?\d+)(?![A-Za-z0-9])")   # 조사가 붙은 `Q1은` 도 번호다
ASKS = re.compile(r"^\s*(?:[-*]|\d+\.)\s.*(?:[?？]|까)[*\s]*(?:\([^)]*\))?[.\s]*$")   # 번호 없는 질문 — 물음으로 끝나는 항목
SPEC_CELL = re.compile(r"스펙\s*[:：]\s*(?:[\"“](?P<quote>[^\"”]+)[\"”]|없음\s*[—–-]\s*[\"“](?P<word>[^\"”]+)[\"”]\s*적중\s*(?P<hits>\d+)\s*·\s*exit\s*(?P<rc>\d+))")
ITEM_ID = re.compile(r"(?<![\w-])([A-Z]{1,3}\d+(?:-[A-Z]?\d+)?)(?![\w-])")
COMMAND_SPAN = re.compile(r"`[^`\s]+\s[^`]*`")   # 빈칸이 든 인라인 코드는 명령이다 — `head -5` 의 -5 는 잰 수가 아니다
SIGNED = re.compile(r"(?<![\w.~\-–])[+＋−-]\d+(?:\.\d+)?(?![\d.])")
SHAPES = re.compile(r"^[-*>\s]*모양 상태\s*[:：]\s*(?:(하나)\s*[—–-]\s*\S|(?!하나)(\S.*))", re.M)


def shapes_told(ln, whole):
    """막힘 · 동작 문장이 모양 상태마다 잰 여부를 적었는가 — 상태 목록은 저널의 `모양 상태:` 줄, 없으면 둘 이상을 적는다(F-1112)."""
    known = SHAPES.search(whole)
    if known and known[1]:
        return True
    said = re.search(r"모양\s*[:：](.*)", ln)
    if not said:
        return False
    states = [s.strip(" `*") for s in re.split(r"[·,]", known[2]) if s.strip(" `*")] if known else []
    return all(re.search(re.escape(s) + r"[^·|]*잼", said[1]) for s in states) if states else said[1].count("잼") > 1


has = lambda rx: lambda ln, whole: re.search(rx, ln)   # noqa: E731
LINE_RULES = (   # (번호, 문장 꼴, 근거 칸이 있는가(줄, 문서 전부), 할 일)
    ("F-1094", re.compile(r"현행[^.|]{0,20}?(?:과|와)\s?(?:같|동일)|\d\s?(?:pt|px|초|ms|s|도)\s?까지(?!로)(?![^.|]*(?:정했|사용자 결정))"), has(r"대조\s*[:：]\s*[^·|]*\S.*\d+\s*점"), "`대조: <무엇과> · N점`"),
    ("F-1099", re.compile(r"^(?=.*(?:실측|재 보니|맞다|잰))(?!.*(?:현행|(?:피그마|시안|문서)(?:와|과) 같))(?:.*?[\w)`]\s?(?:와|과) 같(?:다|았다)|.*?(?:실측|재 보니|맞다|잰).*?[\w)`]\s?(?:와|(?<!결)과) (?:같음|동일(?!성)))"), has(r"적용\s*[:：]\s*\S"), "`적용: <바꾼 값이 켜졌다는 기록 줄 · 화면>`"),
    ("F-1100", re.compile(r"^(?=.*권고).*(?:실측|쟀|측정)"), has(r"잰 장면\s*\d+[^·|]*·(?!\s*못 잰)[^|]*\d[^|]*·\s*못 잰 것\s*[:：]\s*\S"), "`잰 장면 N · <런타임 판> · 못 잰 것: <범위 | 없음>`"),
    ("F-1112", re.compile(r"(?<!일을 )막(?:(?:힌다|는다|혔다|았다)(?!면)|힘(?=\s*(?:[.·|)]|$)))|동작(?:한다(?!면)|했다|하지 않(?:는다(?!면)|았다|음)| 확인)"), shapes_told,
     "`모양: <상태> 잼 · <상태> 못 잼`(모양 상태마다 · 하나뿐이면 저널에 `모양 상태: 하나 — <사유>`)"),
)
NOT_A_SHAPE = re.compile(r"(?:서버|백엔드|API|게이트|검사기|가드|훅)[^.|·]{0,25}?(?:막|동작)\S*(?:\s않\S*)?")   # 화면 모양과 상관없는 주어의 막음 · 동작 — 그 말만 지우고 본다(F-1112)
KINDS = ("쟀음", "잴 수 있음", "못 함", "사람 결정")
INPUT_COLS = ("짧은 탭", "문턱 넘는 누름", "끌기", "바 밖 손 뗌")
THRESHOLD = re.compile(r"minimum(?:Distance|Duration|PressDuration)\s*[:=]\s*[\w.]+|\b\w*(?:[dD]elay|[dD]istance|[tT]hreshold|[dD]uration)\w*[ \t]*(?::[ \t]*\w+[ \t]*)?=[ \t]*[\d.]+"
                       r"|\basyncAfter\s*\([^\n]*?\+\s*[\w.]+(?:\(\d+\))?|\bsleep\s*\([^\n)]*\d+[^\n)]*\)*|\b(?:withTimeInterval|every)\s*:\s*[\d.]+|\b(?:setTimeout|postDelayed)\s*\([^\n]*,\s*\d+"
                       r"|\btranslation\.(?:width|height|x|y)\)*\s*[<>]=?\s*-?[\d.]+")   # 타이머 · 최소 거리 · 이동 문턱
VERSION = re.compile(r"(?<![\d.])(?:1[6-9]|2\d)\.\d(?![\d.])")
NOT_CHANGED = re.compile(r"안\s*(?:바뀐|바뀌|달라)\S*|(?:바뀌어|바뀌더라|달라져|달라지더라|뒤집혀|뒤집히더라|갈려|갈리더라)도\S*|(?:바뀌|달라지|가르|갈리|뒤집히|뒤집|바꾸)지\s*(?:않|못)\S*|(?:바뀔|달라질|바꿀)\s*(?:것|게|일|수|이유|까닭)[이은는도가]?\s*없\S*")
CHANGED = re.compile(r"바뀐|바뀔|바뀜|바뀌|바꾼|바꿀|바꿈|달라|갈린|갈릴|가른|가를|뒤집")   # 추천에 주는 영향 — 부정한 말(NOT_CHANGED)을 먼저 지우고 본다


def headed(lines):
    """(줄 번호, 줄, 제목 길) — 제목 길은 2수준부터 지금 제목까지. `## 미결 질문` 아래 `### 화면` 도 질문 절이다. 1수준 제목은 문서 이름이라 그 바로 아래 줄에만 건다."""
    stack = []
    for n, ln in lines:
        m = re.match(r"(#{1,6})\s", ln)
        if m:
            stack = [h for h in stack if len(h[0]) < len(m[1])] + [(m[1], ln)]
        yield n, ln, " / ".join(t for h, t in stack if len(h) > 1) or (stack[-1][1] if stack else "")


def spec_files(paths):
    out = []
    for p in paths:
        if not os.path.exists(p):
            raise FileNotFoundError(p)
        out += [p] if os.path.isfile(p) else [os.path.join(d, f) for d, _, fs in os.walk(p) for f in sorted(fs) if f.lower().endswith((".md", ".json", ".txt"))]
    texts = [open(f, encoding="utf-8", errors="replace").read() for f in out]
    if paths and not texts:
        raise FileNotFoundError(f"{' · '.join(paths)} 에 스펙 사본(md · json · txt)이 없다")
    return texts


def questions(lines):
    """질문 절의 결정 질문 — [(줄 번호, 줄, 스펙 칸을 찾을 글)]. 번호 달린 항목 · 제목 · 표 행과, 번호가 없어도 물음으로 끝나는 항목(F-1070)."""
    rows, out, under = {n: (head, c) for head, body in fz_readers.md_tables(lines) for n, c in body}, [], False
    for n, raw, path in headed(lines):
        ln = re.sub(r"~~[^~]*~~", "", raw)
        above = path.rsplit(" / ", 1)[0] if raw.startswith("#") else path   # 제목 자신의 낱말은 절 이름이 아니다
        m = QUESTION.match(ln)
        if raw.startswith("#"):
            under = bool(m and "질문" in above)
            if under:
                out.append((n, raw, ln + "".join("\n" + x for x in _until_heading(lines, n))))
        elif "질문" not in path or re.search(r"종결|질문 아님|재오픈 금지", path):
            continue
        elif m and (m[1].startswith("F-") or not m[1].startswith("Q") and (under or "질문" not in path.rsplit(" / ", 1)[-1])):
            continue                               # 질문 제목 아래의 `- A1 막는다` 는 선택지고 하위 절의 `- K1 …` 은 메모다
        elif n in rows:
            head, c = rows[n]
            if m and (m[1].startswith("Q") or any("질문" in h for h in head)):
                out.append((n, raw, ln + "".join(f" 스펙: {x}" for h, x in zip(head, c) if "스펙" in h)))
        elif m or not under and ASKS.match(ln):
            out.append((n, raw, ln))
    return out


def _until_heading(lines, at):
    for n, ln in lines:
        if n > at and ln.startswith("#"):
            return
        if n > at:
            yield ln


def missing(name, n, fid, ln, need):
    return f"{name}:{n}: {fid} — {need} 이(가) 없다: {ln.strip()[:90]}"


def claim_lines(name, lines, whole, env, specs, numbers):
    """문장 꼴 위반 — whole 은 모든 문서의 글, env 는 시뮬 환경 기록이 있는가. 부호 있는 수는 `numbers` 에 모아 두고 문서를 다 읽은 뒤 number_tags 가 판정한다."""
    bad, intro = [], ""
    say = lambda *a: bad.append(missing(name, *a))   # noqa: E731
    for n, raw, path in headed(lines):
        if raw.startswith("#"):
            intro = raw
            continue
        ln = re.sub(r"~~[^~]*~~", "", raw)
        said = re.sub(r"[\"“][^\"”]*[\"”]", "", ln)   # 인용한 글은 이 저널의 단정이 아니다
        for fid, shape, told, todo in LINE_RULES:
            if shape.search(NOT_A_SHAPE.sub("", said) if fid == "F-1112" else said) and not told(ln, whole):
                say(n, fid, ln, todo)
        if ("질문" in path or "프로브" in path.rsplit(" / ", 1)[-1]) and re.search(r"시뮬|런타임(?! 목록)|실기기|실제 기기|기기(?:에서| 꼴)", ln) and not env:
            say(n, "F-1072", ln, "저널에 `런타임 목록: <명령> → <결과>` 와 `만들기 시험: <명령> exit N`")
        row = ln.lstrip().startswith("|")
        intro = ln if ln.strip() and not row else intro   # 표 앞 문장의 가정 표지는 그 표의 수 전부에 걸린다
        under = bool(row and ASSUMED.search(intro))
        for v in set(SIGNED.findall(COMMAND_SPAN.sub("", ln))):
            tagged = under or re.search(re.escape(v) + r"(?!\d)[^.|·]{0,40}?(?:가정|추정|미검증)", ln)
            numbers.setdefault(v.replace("＋", "+").replace("−", "-"), []).append((name, n, ln, v, under, bool(tagged)))
    for n, ln, text in questions(lines):
        got = SPEC_CELL.search(text)
        if not got:
            say(n, "F-1070", ln, '`스펙: "<문장>"` 이나 `스펙: 없음 — "<낱말>" 적중 0 · exit 1`')
            continue
        word = got["quote"] or got["word"]
        hits = sum(word in s for t in specs for s in t.split("\n")) if specs else int(got["hits"] or 1)
        if got["quote"] and not hits:
            bad.append(f"{name}:{n}: F-1070 — 인용한 스펙 문장이 사본에 없다: {word[:60]!r}")
        elif got["word"] and (hits or int(got["hits"]) or got["rc"] != "1"):
            bad.append(f"{name}:{n}: F-1070 — {'스펙 사본에서 다시 세면 ' if specs else ''}{word[:40]!r} 적중 {hits} 인데 저널은 `없음` · 적중 {got['hits']} · exit {got['rc']} 다"
                       "(적중이 있으면 그 문장을 인용하고, 없으면 적중 0 · exit 1 이다)")
    return bad


def number_tags(numbers):
    """F-1071 — 어느 문서에서든 가정 표지가 붙은 수는 나오는 줄마다 표지나 정정(`+13 → +8`)이 있어야 한다."""
    return [missing(name, n, "F-1071", ln, f"다른 줄에서 가정인 수 {v} 의 표지")
            for seen in numbers.values() if any(tagged for *_, tagged in seen) for name, n, ln, v, under, _ in seen
            if not under and not HEDGE.search(ln) and not re.search(re.escape(v) + r"\s*→\s*[+＋−-]?\d", ln)]


def table_rules(name, lines):
    bad, reading = [], {}
    verdict = lambda head: next((i for i, h in enumerate(head) if re.search(r"판정|결론", h)), None)   # noqa: E731
    for head, rows in fz_readers.md_tables(lines):
        text = [" ".join(c) for _, c in rows]
        on = next((i for i, h in enumerate(head) if "기제" in h), None)
        place = next((i for i, h in enumerate(head) if re.search(r"부르는 곳|호출|파일|자리|위치", h)), None)
        listing = place is not None and not any(re.search(r"결과|판정|기제", h) for h in head) \
            and all(re.search(r"\w\.[A-Za-z]\w*|`|\(\)", c[place]) for _, c in rows if place < len(c))   # 코드 자리를 적은 목록이지 비교가 아니다
        if any(re.search(r"갈래|A/B", h) for h in head) and len(rows) > 1 and not listing:
            for n, c in rows:
                got = c[on] if on is not None and on < len(c) else ""
                if not got.strip("—-– "):
                    bad.append(f"{name}:{n}: F-1073 — 갈래 비교 표에 `기제 켜짐` 칸(바꾸는 값이 이 환경에서 켜져 있는가 · 근거)이 비었다")
                elif re.match(r"꺼|아니", got) and "판별 불가" not in " ".join(c):
                    bad.append(f"{name}:{n}: F-1073 — 기제가 켜지지 않은 셀의 결과는 `판별 불가 — 환경 부재` 다")
        by_run = [i for i, h in enumerate(head) if re.search(r"런타임|OS|버전|환경|기기|시뮬", h)]   # 판은 머리나 그 칸에서만 읽는다 — 치수 `16.5` 는 판이 아니다
        runs = set(VERSION.findall(" ".join([*head, *(c[i] for _, c in rows for i in by_run if i < len(c)), *(c[0] for _, c in rows if re.match(r"\d\d\.\d\s+(?!pt|px)[A-Za-z가-힣]", c[0])), *re.findall(r"(?:OS|런타임)\s*[\d.]+", " ".join(text))])))
        if len(runs) > 1 and re.search(r"누름|스와이프|끌기|touch|\btap\b", " ".join(text + head)):
            col = next((i for i, h in enumerate(head) if re.search(r"받은", h)), None)
            for n, c in rows:
                if col is None or col >= len(c) or not re.search(r"\d", c[col]):
                    bad.append(f"{name}:{n}: F-1088 — 런타임 사이 입력 비교 표에 `앱이 받은 입력` 칸의 값(누름 시간 · 속도)이 없다")
        v = verdict(head)
        for n, c in rows:
            if "코드 판독" in " ".join(c):
                m = ITEM_ID.search(" ".join(c))
                if m:
                    reading[m.group(1)] = n
                if v is not None and v < len(c) and not HEDGE.search(c[v]) and not re.search(r"측정 전|재지 않", c[v]):
                    bad.append(f"{name}:{n}: F-1316 — `코드 판독` 인 판정이 판정 칸에 단정으로 적혔다: {c[v][:50]}")
    for n, ln, sec in headed(lines):
        for i in ITEM_ID.findall(ln):
            if i in reading and n != reading[i] and re.search(r"질문|판정|결론", sec) and not re.search(r"코드 판독|측정 전|재지 않|추정", ln):
                bad.append(f"{name}:{n}: F-1316 — {i} 는 `코드 판독` 인데 질문 · 판정으로 옮기며 표지가 떨어졌다: {ln.strip()[:80]}")
    return bad


def leftovers(docs):
    """(위반, 파일별 적중) — UNMEASURED 줄 전수와 `남은 미확인` 절의 표를 맞춘다."""
    hits, section, bad = {}, [], []
    for name, lines in docs:
        for n, ln, path in headed(lines):
            if ln.startswith("#"):
                continue
            if re.search(r"남은 미확인|미확인.*처분", path):   # 하위 제목 아래도 그 절이다
                section.append((name, n, ln))
            elif UNMEASURED.search(ln):
                hits.setdefault(name, []).append(n)
    total = sum(map(len, hits.values()))
    if not total and not section:
        return bad, hits
    want = {**{k: len(v) for k, v in hits.items()}, "exit": 0 if total else 1}
    said = [t.strip(" `") for _, _, ln in section for m in [re.match(r"^[-*>`\s]*적중\s*[:：]\s*(.+)$", ln)] if m for t in m.group(1).split("·")]   # 이름에 빈칸이 든 파일이 있어 `·` 로 나눈다
    stated = {m[1]: int(m[2]) for m in (re.fullmatch(r"(.+\.md|exit)\s+(\d+)", t) for t in said) if m and (m[1] == "exit" or int(m[2]))}
    line = "적중: " + " · ".join([f"{k} {len(v)}" for k, v in sorted(hits.items())] or ["0"]) + f" · exit {want['exit']}"
    if stated != want:
        bad.append(f"F-1095 — `남은 미확인` 절 머리의 적중 수가 다시 센 값과 다르다. 다시 센 값: `{line}`")
    rows = [(f"{name}:{n}", c) for name, group in {k: [(n, ln) for nm, n, ln in section if nm == k] for k in {s[0] for s in section}}.items()
            for head, body in fz_readers.md_tables(group) if any("분류" in h for h in head) for n, c in body]
    if len(rows) < total:
        bad.append(f"F-1095 — 처분 표 {len(rows)}행 < 적중 {total}줄. 적중한 줄마다 `| 자리 | 분류 | 사유 | 추천에 주는 영향 |` 한 행")
    for at, c in rows:
        kind = next((k for k in KINDS if len(c) > 1 and c[1].startswith(k)), None)
        if kind is None:
            bad.append(f"{at}: F-1076 — 분류가 {' · '.join(KINDS)} 가운데 하나가 아니다: {' | '.join(c)[:70]}")
        elif kind == "잴 수 있음":
            bad.append(f"{at}: F-1076 — 잴 수 있는 것이 남았다. 지금 재고 `쟀음` 으로 바꾼다: {c[0][:60]}")
        elif kind != "쟀음" and (len(c) < 4 or not c[2].strip("—-– ") or not c[3].strip("—-– ")):
            bad.append(f"{at}: F-1069 — `{kind}` 은 사유와 추천에 주는 영향(바꾸지 못하면 그 이유)을 적는다: {c[0][:60]}")
        elif kind == "못 함" and CHANGED.search(NOT_CHANGED.sub("", c[3])):
            bad.append(f"{at}: F-1069 — 경로를 가르는 것이 재지 않은 채 남았다. 격리 프로브로 재거나 그 경로를 추천에서 뺀다: {c[0][:60]}")
    return bad, hits


def input_shapes(comp, docs):
    if not os.path.isdir(comp):
        raise FileNotFoundError(comp)
    found = sorted({" ".join(m.split()) for d, _, fs in os.walk(comp) for f in fs if f.endswith((".swift", ".kt", ".ts", ".tsx", ".js"))
                    for m in THRESHOLD.findall(re.sub(r"(?m)(?:^|(?<=\s))//.*$|/\*[\s\S]*?\*/", "", open(os.path.join(d, f), encoding="utf-8", errors="replace").read()))})
    if not found:
        return [], found
    for name, lines in docs:
        for head, rows in fz_readers.md_tables(lines):
            at = [next((i for i, h in enumerate(head) if c in h), None) for c in INPUT_COLS]
            if None not in at:
                return [f"{name}:{n}: F-1097 — 정책 행의 입력 꼴 칸이 비었다: {' · '.join(INPUT_COLS[k] for k, i in enumerate(at) if i >= len(c) or not c[i].strip('—-– '))}"
                        for n, c in rows if any(i >= len(c) or not c[i].strip("—-– ") for i in at)], found
    return [f"F-1097 — 컴포넌트에 시간 · 거리 문턱이 {len(found)}개 있는데 정책 대조 표에 입력 꼴 칸({' · '.join(INPUT_COLS)})이 없다: {' / '.join(found[:4])}"], found


def tree_status(work, tree, begin=False):
    """대상 트리의 변경 줄 — 탐색을 시작하면(begin) 새로 적고, 끝에서는 그 뒤에 늘어난 줄을 알린다. 시작 기록이 없으면 지금을 시작으로 적는다."""
    r = subprocess.run(["git", "-C", tree, "status", "--porcelain", "--untracked-files=all"], capture_output=True, text=True, timeout=60)
    if r.returncode:
        raise OSError(f"git status 실패: {r.stderr.strip()[:120]}")
    now, start = r.stdout.splitlines(), os.path.join(work, "evidence", "tree-start.txt")
    before = open(start, encoding="utf-8").read().splitlines() if os.path.isfile(start) else None
    if before is None or begin:
        os.makedirs(os.path.dirname(start), exist_ok=True)
        with open(start, "w", encoding="utf-8") as fh:
            fh.write("\n".join(now) + ("\n" if now else ""))
        print(f"대상 트리 변경: 시작 {len(now)}줄" + ("" if begin else " — 시작 기록이 없어 견주지 못했다"))
    if before is None:
        return
    known = set(before)
    more = [x for x in now if x not in known]
    if not begin:
        print(f"대상 트리 변경: 시작 {len(before)}줄 · 지금 {len(now)}줄")
    for x in more:
        print(f"  WARN {'앞 탐색의 시작 뒤' if begin else '탐색 중'} 대상 트리가 바뀌었다: {x} — 읽기 전용 탐색이면 되돌릴지 사용자에게 알린다(F-1066)")


def run(work, specs=(), comp=None):
    try:
        files = sorted(glob.glob(os.path.join(glob.escape(work), "discover", "*.md")))
        if not files:
            raise FileNotFoundError(f"{work}/discover/*.md 가 없다")
        raw = {os.path.basename(f): open(f, encoding="utf-8").read() for f in files}
        docs = [(name, list(fz_readers.unfenced_lines(text))) for name, text in raw.items()]
        texts, whole, out = spec_files(specs), "\n".join(ln for _, lines in docs for _, ln in lines), "\n".join(raw.values())
        env = re.search(r"런타임 목록\s*[:：]\s*\S", out) and re.search(r"만들기 시험\s*[:：][\s\S]{0,200}?\b(?:exit|rc)\s*[=:]?\s*\d", out)   # 명령 출력은 울타리 안에 붙는다
        bad, numbers = [], {}
        for name, lines in docs:
            bad += claim_lines(name, lines, whole, env, texts, numbers) + table_rules(name, lines)
        bad += number_tags(numbers)
        if not specs and any(SPEC_CELL.search(text) for _, lines in docs for _, _, text in questions(lines)):
            print("  INFO --spec 이 없어 스펙 인용과 적중 수를 다시 세지 않았다(통과 근거가 아니다)")
        more, hits = leftovers(docs)
        bad += more
        if comp:
            more, found = input_shapes(comp, docs)
            bad += more
            print(f"입력 문턱 {len(found)}개" + (": " + " / ".join(found[:6]) if found else ""))
    except (OSError, UnicodeDecodeError) as e:
        print(f"UNRUN {type(e).__name__}: {e} (⛔ 통과 아님)")
        return 2
    for b in bad:
        print(f"  ✗ {b}")
    print(f"journal-claims: 문서 {len(docs)} · 미확인 줄 {sum(map(len, hits.values()))} · 위반 {len(bad)}")
    return 1 if bad else 0


def self_test():
    passed, fails = 0, []
    with tempfile.TemporaryDirectory() as d:
        def go(body, extra=None, **kw):
            w = tempfile.mkdtemp(dir=d)
            os.makedirs(os.path.join(w, "discover"))
            for name, text in {"discover-journal.md": body, **(extra or {})}.items():
                with open(os.path.join(w, "discover", name), "w", encoding="utf-8") as fh:
                    fh.write(text)
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                rc = run(w, **kw)
            return rc, buf.getvalue()

        def cell(fid, name, bad, good, **kw):
            """bad 는 그 번호의 위반 하나만 · good 은 통과."""
            nonlocal passed
            (b, text), (g, why) = go(*([bad] if isinstance(bad, str) else bad), **kw), go(*([good] if isinstance(good, str) else good), **kw)
            ok = b == 1 and g == 0 and f"{fid} —" in text and text.count("✗") == 1
            print(f"{'PASS' if ok else 'FAIL'} {fid.lower()}-{name}" + ("" if ok else f"\n    bad rc={b} {text[:400]}\n    good rc={g} {why[:400]}"))
            passed, _ = passed + ok, ok or fails.append(name)
        q = "### 미결 질문\n\n"
        left = "### 남은 미확인\n\n적중: discover-journal.md 1 · exit 0\n\n| 자리 | 분류 | 사유 | 추천에 주는 영향 |\n|---|---|---|---|\n"
        cell("F-1094", "same-as-current-needs-baseline", "- 회전 앞 0.3s 사라짐은 현행 탭바와 같은 거동이다\n", "- 회전 앞 0.3s 사라짐은 현행 탭바와 같은 거동이다 · 대조: 같은 띠의 대조 뷰 · 3점\n")
        cell("F-1094", "range-needs-points", "- 바 밖 약 14pt 까지 받는다\n", "- 바 밖 약 14pt 까지 받는다 · 대조: 바 가장자리 · 2점(x=6 · x=396)\n")
        cell("F-1094", "decided-limit-is-not-a-measurement", "- 대기는 10초까지 받는다\n", "- 대기는 10초까지로 정했다\n- 대기는 10초까지 — 사용자 결정\n")
        cell("F-1099", "same-noun-form · current-comparison-is-another-rule", "- 다시 재 보니 새 띠와 같음\n", "- 현행 여백을 실측해 보니 새 띠와 같다 · 대조: 새 띠 · 3점\n")
        cell("F-1099", "identical-word", "- 다시 재 보니 새 띠와 동일하다\n", "- 실측 기록으로 새 띠와 동일성 시험을 더했다\n- 실측 결과 동일 조건으로 돌렸다\n")
        cell("F-1099", "same-verdict-needs-applied-proof", "- Dim 으로 다시 재 보니 Glass 와 같다\n", "- Dim 으로 다시 재 보니 Glass 와 같다 · 적용: `material=dim` 기록 줄\n")
        cell("F-1100", "recommendation-needs-measured-shape", "- 관찰기 방식은 실측으로 됐다. 기본 권고: 2번\n", "- 관찰기 방식은 실측으로 됐다. 기본 권고: 2번 · 잰 장면 3 · 27.2 · 못 잰 것: 26.4 · Compact\n")
        cell("F-1100", "measured-shape-needs-a-runtime", "- 실측으로 됐다. 권고: 2번 · 잰 장면 3 · 못 잰 것: 없음\n", "- 실측으로 됐다. 권고: 2번 · 잰 장면 3 · 27.2 · 26.4 · 못 잰 것: 없음\n")
        cell("F-1112", "not-working-is-a-claim · server-is-not-a-shape", "- 접은 바에서 끌기가 동작하지 않는다\n", "- 서버가 중복 요청을 막는다\n- 틈을 막는다면 띠로 충분하다\n")
        cell("F-1112", "noun-ending", "- 접은 바에서 끌기가 막힘\n", "- 막힘 원인은 따로 적는다\n")
        cell("F-1112", "does-not-work-noun", "- 접은 바에서 끌기가 동작하지 않음\n", "- 서버 재시도는 동작하지 않음\n- 훅이 막지 않음\n")
        cell("F-1112", "tool-subject-covers-only-its-verb", "- 가드가 동작해 접은 바에서 끌기가 막힌다\n", "- 가드가 동작해 접은 바는 그대로다\n")
        cell("F-1112", "past-tense-is-a-claim", "- 길게 눌러도 막혔다\n", "- 표면만 보고 넘어가는 일을 막는다\n")
        cell("F-1112", "one-state-is-not-every-state", "- 길게 눌러도 막힌다 · 모양: 펼침 잼\n", "- 길게 눌러도 막힌다 · 모양: 펼침 잼 · 접힘 잼\n")
        states = "모양 상태: 펼침 · 접힘 · 세로 바\n\n- 길게 눌러도 막힌다 · 모양: 펼침 잼 · 접힘 못 잼"
        cell("F-1112", "declared-states-all-told", states + "\n", states + " · 세로 바 못 잼\n")
        cell("F-1112", "declared-in-another-document", ("- 길게 눌러도 막힌다\n", {"probe.md": "- 끝\n"}), ("- 길게 눌러도 막힌다\n", {"probe.md": "모양 상태: 하나 — 접히지 않는 줄이다\n"}))
        cell("F-1112", "blocked-needs-shape-states", "- 길게 눌러도 막힌다\n", "- 길게 눌러도 막힌다 · 모양: 펼침 잼 · Compact 못 잼\n")
        cell("F-1112", "one-shape-declared", "- 길게 눌러도 막힌다\n", "모양 상태: 하나 — 접히지 않는 줄이다\n\n- 길게 눌러도 막힌다\n")
        cell("F-1072", "sim-question-needs-runtime-list", "### 프로브\n\n- 접는 기기 시뮬에서 열 폭을 잰다\n", "### 프로브\n\n- 접는 기기 시뮬에서 열 폭을 잰다\n\n런타임 목록: `sdk list` → 27.2 · 만들기 시험: `sdk create x` exit 1\n")
        dev = "### 미결 질문\n\n- 열 폭은 실제 기기로 잰다\n"
        cell("F-1072", "made-but-never-listed", "### 프로브\n\n- 접는 기기 시뮬에서 열 폭을 잰다\n\n만들기 시험: `sdk create x` exit 1\n",
             "### 프로브\n\n- 접는 기기 시뮬에서 열 폭을 잰다\n\n런타임 목록: `sdk list` → 27.2 · 만들기 시험: `sdk create x` rc=1\n")
        cell("F-1072", "another-create-is-not-a-probe", "### 프로브\n\n- 접는 기기 시뮬에서 열 폭을 잰다\n\n런타임 목록: `sdk list` → 27.2 · create 버튼 적중 0 · exit 1\n",
             "### 프로브\n\n- 접는 기기 시뮬에서 열 폭을 잰다\n\n런타임 목록: `sdk list` → 27.2 · 만들기 시험: `sdk create x` exit 1\n")
        cell("F-1072", "device-premise · output-in-a-fence-of-another-document", dev, (dev, {"probe.md": "런타임 목록:\n```\n$ sdk list\n27.2\n```\n만들기 시험:\n```\n$ sdk create t x\nexit 1\n```\n"}))
        spec = os.path.join(d, "spec.json")
        with open(spec, "w", encoding="utf-8") as fh:
            fh.write('{"text": "바텀 딤은 터치를 막지 않음"}\n')
        cell("F-1070", "question-needs-spec-cell", q + "- Q1 틈 터치를 막을까\n", q + '- Q1 틈 터치를 막을까 · 스펙: "터치를 막지 않음"\n', specs=(spec,))
        cell("F-1070", "f1092-spec-hits-recounted", q + '- Q1 틈 터치를 막을까 · 스펙: 없음 — "터치" 적중 0 · exit 1\n', q + '- Q1 재탭은 맨 위로 갈까 · 스펙: 없음 — "재탭" 적중 0 · exit 1\n', specs=(spec,))
        cell("F-1070", "quote-not-in-spec", q + '- Q1 틈 터치를 막을까 · 스펙: "터치를 막는다"\n', q + '- ~~Q1 틈 터치를 막을까~~ 답함\n', specs=(spec,))
        none = '스펙: 없음 — "재탭" 적중 0 · exit 1'
        cell("F-1070", "number-with-a-particle", q + "- Q1은 틈 터치를 막을지 정한다\n", q + f"- Q1은 틈 터치를 막을지 정한다 · {none}\n")
        cell("F-1070", "heading-question", q + "#### Q1 틈 터치를 막을지\n\n- 막으면 띠가 받는다\n", q + f"#### Q1 틈 터치를 막을지\n\n- 막으면 띠가 받는다. 둘을 함께 할까\n- {none}\n")
        cell("F-1070", "options-and-notes-are-not-questions", q + "#### Q1 틈 터치를 막을지\n\n- A1 띠가 받는다\n- A2 그대로 둔다\n",
             q + f"#### Q1 틈 터치를 막을지\n\n- A1 띠가 받는다\n- A2 그대로 둔다\n- {none}\n\n#### 화면 메모\n\n- K1 접은 바\n- F-12 와 같은 갈래\n")
        cell("F-1070", "table-question", q + "| id | 질문 |\n|---|---|\n| Q1 | 틈 터치를 막을지 |\n", q + '| id | 질문 | 스펙 |\n|---|---|---|\n| Q1 | 틈 터치를 막을지 | "터치를 막지 않음" |\n')
        cell("F-1070", "question-without-a-number", q + "- 틈 터치를 막을까? (디자인)\n", q + f"- 틈 터치를 막을까? · {none}\n- 디자인이 정한다\n")
        cell("F-1070", "under-a-sub-heading · closed-section", "## 미결 질문\n\n### 화면\n\n- Q1 틈 터치를 막을지\n", "## 종결된 질문\n\n- Q1 틈 터치를 막을지\n")
        cell("F-1070", "none-with-hits-is-not-none", q + '- Q1 틈 터치를 막을지 · 스펙: 없음 — "터치" 적중 1 · exit 0\n', q + f"- Q1 틈 터치를 막을지 · {none}\n")
        said = [go(q + f"- Q1 틈 터치를 막을지 · {none}\n", specs=x) for x in ((), (spec,))] + [go("- 끝\n")]
        ok = [r for r, _ in said] == [0, 0, 0] and ["다시 세지 않았다" in t for _, t in said] == [True, False, False]
        print(f"{'PASS' if ok else 'FAIL'} f-1070-not-recounted-is-said {'' if ok else said}")
        passed, _ = passed + ok, ok or fails.append("not-recounted")
        head = "### 판정\n\n| id | 근거 | 판정 |\n|---|---|---|\n"
        cell("F-1316", "code-reading-in-verdict-cell", head + "| K1 | 코드 판독 | 재탭이 사라진다 |\n", head + "| K1 | 코드 판독 | 재탭이 사라질 것으로 추정 · 측정 전 |\n")
        cell("F-1316", "code-reading-moved-to-question", head + "| K1 | 코드 판독 | 추정 |\n\n### 결론 요약\n\n- K1 재탭이 사라진다\n", head + "| K1 | 코드 판독 | 추정 |\n\n### 결론 요약\n\n- K1 재탭이 사라질 수 있다(코드 판독 · 측정 전)\n")
        table = "두 식으로 계산(여백 값은 기기 꼴 가정)\n\n| 기기 | 차이 |\n|---|---|\n| 태블릿 | +13 |\n\n- 본문 메모: 태블릿(+13)에서 올라간다({})\n- 여백은 +8(실측 25 · 처음 쓴 +13 은 가정 20 에서 나왔다)\n"
        cell("F-1071", "table-intro-tag-covers-its-rows", table.format("실측 요약"), table.format("가정"))
        cell("F-1071", "assumed-number-keeps-its-tag", "- 하단 차이 +13 (여백은 가정)\n- 본문 메모: iPad +13 올라간다(실측 요약)\n- 홈 버튼 +24\n", "- 하단 차이 +13 (여백은 가정)\n- 본문 메모: iPad +13 올라간다(가정)\n- 홈 버튼 +24\n")
        cell("F-1071", "ascii-minus", "- 하단 차이 -13 (여백은 가정)\n- 본문 메모: 태블릿 -13 내려간다\n", "- 하단 차이 -13 (여백은 가정)\n- 본문 메모: 태블릿 -13 내려간다(가정)\n- 10-13 줄\n- `head -13` 으로 본다\n")
        cell("F-1071", "arrow-is-not-a-tag", "- 하단 차이 +13 (여백은 가정)\n- 태블릿 +13 → 위로 올라간다\n", "- 하단 차이 +13 (여백은 가정)\n- 태블릿 +13 → +8\n")
        cell("F-1071", "same-number-in-another-document", ("- 하단 차이 +13 (여백은 가정)\n", {"notes.md": "- 태블릿 ＋13 올라간다\n"}), ("- 하단 차이 +13 (여백은 가정)\n", {"notes.md": "- 태블릿 ＋13 올라간다(추정)\n"}))
        ab = "| 갈래 | 기제 켜짐 | 결과 |\n|---|---|---|\n| 키 true | {} |\n| 키 false | 켜짐 — 링크 SDK 26 | 다르다 |\n"
        cell("F-1073", "branch-table-needs-mechanism", ab.format(" | 같다"), ab.format("켜짐 — 링크 SDK 26 | 같다"))
        cell("F-1073", "mechanism-off-is-undecidable", ab.format("꺼짐 — SDK 27 은 키를 무시 | 같다"), ab.format("꺼짐 — SDK 27 은 키를 무시 | 판별 불가 — 환경 부재"))
        lst = "| 갈래 | 부르는 곳 |{}\n|---|---|{}\n| 새 키 | A.swift |{}\n| 옛 키 | B.swift |{}\n"
        cell("F-1073", "call-site-list-is-not-a-comparison", lst.format(" 기제 켜짐 |", "---|", " 켜짐 — 기록 줄 |", "  |"), lst.format("", "", "", ""))
        got = [go("| 갈래 | 자리 | 여백 |\n|---|---|---|\n" + rows) for rows in ("| A | 위 | 3 |\n| B | 아래 | 4 |\n", "| A | `Bar.swift` | 3 |\n| B | Dock.swift:4 | 4 |\n")]
        ok = [r for r, _ in got] == [1, 0] and got[0][1].count("F-1073 —") == 2
        print(f"{'PASS' if ok else 'FAIL'} f-1073-place-column-without-code-is-a-comparison {'' if ok else got}")
        passed, _ = passed + ok, ok or fails.append("place-column")
        rt = "| 런타임 | 도구 | 앱이 받은 입력 | 재탭 |\n|---|---|---|---|\n| 27.2 | touch 0.08 | 0.04~0.15s | 됨 |\n| 26.4 | touch 0.08 | {} | 무반응 |\n"
        cell("F-1088", "runtime-compare-needs-received-input", rt.format("—"), rt.format("0.51~0.53s"))
        cell("F-1088", "version-in-the-row-name", "| 장면 | 결과 | 앱이 받은 입력 |\n|---|---|---|\n| 27.2 끌기 | 됨 | 0.1s |\n| 26.4 끌기 | 안 됨 | — |\n",
             "| 장면 | 결과 | 앱이 받은 입력 |\n|---|---|---|\n| 27.2 끌기 | 됨 | 0.1s |\n| 26.4 끌기 | 안 됨 | 0.5s |\n")
        cell("F-1088", "version-in-the-head · sizes-are-not-runtimes", "| 입력 | 26.4 | 27.2 |\n|---|---|---|\n| 끌기 | 됨 | 무반응 |\n", "| 요소 | 값 | 비고 |\n|---|---|---|\n| 손잡이 | 16.5 | 끌기 |\n| 띠 | 24.5 | 끌기 |\n")
        premise = "- 숨김 중 여백은 [미검증: 프로브 전]\n\n"
        cell("F-1069", "path-splitting-unverified-blocks", premise + left + "| 숨김 중 여백 | 못 함 | 기기 없음 | 경로 A 와 B 를 가른다 |\n", premise + left + "| 숨김 중 여백 | 못 함 | 기기 없음 | 추천 그대로 — 두 경로가 같은 값을 쓴다 |\n")
        cell("F-1076", "measurable-left-blocks", premise + left + "| 숨김 중 여백 | 잴 수 있음 | 시뮬 | 없음 |\n", premise + left + "| 숨김 중 여백 | 쟀음 | 34pt | 없음 |\n")
        row = premise + left + "| 숨김 중 여백 | 못 함 | 기기 없음 | {} |\n"
        cell("F-1069", "unchanged-is-an-answer", row.format("추천이 달라질 수 있다"), row.format("추천은 안 바뀐다 — 두 경로가 같은 값을 쓴다"))
        cell("F-1069", "even-if-is-an-answer", row.format("높이가 달라져도 추천이 바뀐다"), row.format("높이가 달라져도 추천은 그대로다"))
        cell("F-1069", "no-reason-to-change-is-an-answer", row.format("추천을 바꿀 이유가 있다"), row.format("추천을 바꿀 이유가 없다 · 달라질 게 없다"))
        cell("F-1069", "will-not-change-is-an-answer", row.format("추천이 바뀔 수 있다"), row.format("추천은 바뀌지 않는다"))
        cell("F-1095", "exit-is-part-of-the-count", premise + left.replace(" · exit 0", "") + "| 숨김 중 여백 | 쟀음 | 34pt | 없음 |\n", premise + left.replace(" · exit 0", " · other.md 0 · exit 0") + "| 숨김 중 여백 | 쟀음 | 34pt | 없음 |\n")
        cell("F-1095", "rows-under-a-sub-heading", premise + left, premise + left.split("| 자리 |")[0] + "#### 화면\n\n| 자리 |" + left.split("| 자리 |")[1] + "| 숨김 중 여백 | 쟀음 | 34pt | 없음 |\n")
        sp = {"2차 조사.md": "- 여백은 미측정\n"}
        rows2 = "| 숨김 중 여백 | 쟀음 | 34pt | 없음 |\n| 여백 | 쟀음 | 20 | 없음 |\n"
        cell("F-1095", "file-name-with-a-space", (premise + left + rows2, sp), (premise + left.replace("적중: ", "적중: 2차 조사.md 1 · ") + rows2, sp))
        inv = {"inventory.md": "- 정하지 못한 것: 보드 두 곳\n"}
        two = left.replace("journal.md 1", "journal.md 1 · inventory.md 1")
        cell("F-1095", "sweep-covers-every-file", (premise + two + "| 숨김 중 여백 | 쟀음 | 34pt | 없음 |\n", inv), (premise + two + "| 숨김 중 여백 | 쟀음 | 34pt | 없음 |\n| 보드 | 사람 결정 | 디자인 | 추천 그대로 — 자리만 다르다 |\n", inv))
        cell("F-1095", "stated-count-recounted", (premise + left + "| 숨김 중 여백 | 쟀음 | 34pt | 없음 |\n| 보드 | 쟀음 | 0 | 없음 |\n", inv), (premise + two + "| 숨김 중 여백 | 쟀음 | 34pt | 없음 |\n| 보드 | 쟀음 | 0 | 없음 |\n", inv))
        comp = os.path.join(d, "comp")
        os.makedirs(comp)
        with open(os.path.join(comp, "Style.swift"), "w", encoding="utf-8") as fh:
            fh.write("static let sampleDelay: Double = 0.2\nDragGesture(minimumDistance: 0)\n")
        pol = "### 현행 정책\n\n| 정책 | 짧은 탭 | 문턱 넘는 누름 | 끌기 | 바 밖 손 뗌 |\n|---|---|---|---|---|\n| 재탭 | 맨 위로 | {} | 없음 | 취소 |\n"
        cell("F-1097", "policy-needs-input-shapes", pol.format(""), pol.format("재선택 없음"), comp=comp)
        rc, text = go("| 정책 | 결과 |\n|---|---|\n| 재탭 | 맨 위로 |\n", comp=comp)
        ok = rc == 1 and "문턱이 2개" in text
        print(f"{'PASS' if ok else 'FAIL'} f-1097-thresholds-listed {'' if ok else text}")
        passed, _ = passed + ok, ok or fails.append("thresholds")
        with open(os.path.join(comp, "Style.swift"), "w", encoding="utf-8") as fh:
            fh.write("DispatchQueue.main.asyncAfter(deadline: .now() + 0.2) {}\ntry await Task.sleep(for: .milliseconds(200))\nif abs(value.translation.width) > 10 {}\n// let oldDelay = 0.9\n")
        rc, text = go("- 끝\n", comp=comp)
        ok = rc == 1 and "입력 문턱 3개" in text and "oldDelay" not in text
        print(f"{'PASS' if ok else 'FAIL'} f-1097-timer-and-move-thresholds {'' if ok else text}")
        passed, _ = passed + ok, ok or fails.append("thresholds-forms")
        tree, w = os.path.join(d, "tree"), os.path.join(d, "w")
        subprocess.run(["git", "init", "-q", tree], check=True)
        os.makedirs(os.path.join(w, "discover"))
        with open(os.path.join(w, "discover", "discover-journal.md"), "w", encoding="utf-8") as fh:
            fh.write("- 끝\n")

        def cli(*args, new=()):
            for name in new:
                os.makedirs(os.path.dirname(os.path.join(tree, name)), exist_ok=True)
                open(os.path.join(tree, name), "w").close()
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                return main(list(args)), buf.getvalue()
        at = (w, "--tree", tree)
        got = [cli(*at), cli(*at, "--tree-only"), cli(*at, new=("gen/a.json", "gen/b.json")), cli(*at, "--tree-only"), cli(*at, new=("gen/c.json",))]
        texts = [t for _, t in got]
        ok = [r for r, _ in got] == [0] * 5 and "견주지 못했다" in texts[0] and "시작 0줄" in texts[1] and "WARN" not in texts[1] and [t.count("WARN") for t in texts[2:]] == [2, 2, 1] \
            and "앞 탐색의 시작 뒤" in texts[3] and "gen/c.json" in texts[4]   # 새 폴더 안 파일까지 하나씩 · 두 번째 탐색은 그 시작부터 견준다
        print(f"{'PASS' if ok else 'FAIL'} f-1066-tree-growth-is-listed {'' if ok else got}")
        passed, _ = passed + ok, ok or fails.append("tree")
        real, slow = subprocess.run, lambda *_, timeout, **__: (_ for _ in ()).throw(subprocess.TimeoutExpired("git", timeout))
        try:
            subprocess.run = slow
            ok = cli(*at)[0] == 2
        finally:
            subprocess.run = real
        print(f"{'PASS' if ok else 'FAIL'} git-that-never-ends-is-unrun")
        passed, _ = passed + ok, ok or fails.append("git-timeout")
        empty = tempfile.mkdtemp(dir=d)
        ok = cli(empty)[0] == 2 and cli(w, "--tree", d)[0] == 2 and go("- 끝\n", specs=(os.path.join(d, "none"),))[0] == 2 and go("- 끝\n")[0] == 0
        print(f"{'PASS' if ok else 'FAIL'} missing-input-is-unrun")
        passed, _ = passed + ok, ok or fails.append("unrun")
    print(f"self-test {passed}/{passed + len(fails)} passed")
    return 1 if fails else 0


def main(argv=None):
    ap = argparse.ArgumentParser(description="탐색 저널의 단정 문장 · 미확인 표지 검사")
    ap.add_argument("work", nargs="?")
    ap.add_argument("--spec", action="append", default=[], metavar="PATH", help="스펙 사본(파일 · 폴더) — 인용과 적중 수를 다시 센다")
    ap.add_argument("--component", metavar="DIR", help="대상 컴포넌트 소스 폴더 — 입력 문턱을 뽑는다")
    ap.add_argument("--tree", metavar="DIR", help="대상 git 트리 — 시작과 끝의 변경 줄을 견준다")
    ap.add_argument("--tree-only", action="store_true", help="트리만 적고 끝낸다(탐색 시작)")
    ap.add_argument("--self-test", action="store_true")
    a = ap.parse_args(argv)
    if a.self_test:
        return self_test()
    if not a.work or (a.tree_only and not a.tree):
        ap.error("WORK_DIR 이 필요하다(--tree-only 는 --tree 와 함께)")
    try:
        if a.tree:
            tree_status(a.work, a.tree, a.tree_only)
    except (OSError, UnicodeDecodeError, subprocess.SubprocessError) as e:
        print(f"UNRUN {type(e).__name__}: {e} (⛔ 통과 아님)")
        return 2
    return 0 if a.tree_only else run(a.work, a.spec, a.component)


if __name__ == "__main__":
    sys.exit(main())
