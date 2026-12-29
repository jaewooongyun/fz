#!/usr/bin/env python3
# lint:no-root-anchor — 플러그인 루트를 참조하지 않는다. 인자로 받은 파일만 읽는다.
"""check_moved_lines.py — 문서를 옮기거나 나눌 때 옛 글의 줄이 새 글에 다 남았는지 센다.

왜(F-1192): 옮긴 줄을 구현 문자열 검색으로 확인하는 CHECK 를 원장에 박으면, 검토가 문장 하나를 고칠 때마다 확정 원장을 다시 승인받는다.
줄 표를 원장의 PIN 밖에 두고, 바꾼 줄마다 어디서 온 결정인지(계획 · 검토 지적 번호)를 묻는다. 줄이 사라진 것은 표로도 넘기지 못한다.

사용: check_moved_lines.py --old <옛 글>… --new <새 글>… [--table <표.tsv>] [--decisions <처분 글>…] | --self-test
  표 한 줄 = `옛 줄<TAB>새 줄<TAB>사유`(탭 없는 `#` 줄은 설명). 사유에는 `계획` 이나 검토 지적 번호(C3 · G605 · F-1192 꼴)가 있어야 한다.
  번호만 적은 행은 --decisions 로 받은 처분 표에서 그 번호의 행이 '고침' 이어야 한다. 처분 표를 주지 않았거나, 없는 번호이거나, 닫은 지적이면 줄을 바꾸지 못한다.
판정: 낱말이 있는 옛 줄마다 — 앞뒤 공백을 뗀 같은 줄이 새 글에 나온 횟수만큼 있거나, 표가 새 글에 있는 줄로 이어 준다.
      같은 줄 여럿을 하나로 합쳤으면 옛 줄과 새 줄이 같은 표 행을 둔다.
exit: 0 다 남았다 · 1 사라졌거나 표가 틀렸다 · 2 옛 글이나 새 글을 읽지 못했다
한계: 어느 새 글에 있든 남은 것으로 본다. 다른 문서에 원래 있던 같은 줄과, 번호나 `계획` 이 정말 그 문장의 결정인지는 가르지 못한다(검토가 본다).
"""
import argparse
import os
import re
import sys
import tempfile
from collections import Counter

from check_evidence_slots import dispositions

NUMBER = re.compile(r"\b(?:[A-Z]{1,3}|ISSUE)-?\d+\b")
NUMBERS_FIRST = re.compile(rf"[\s`*]*{NUMBER.pattern}(?:[\s,·`*]+{NUMBER.pattern})*[\s`*]*")


def rows(path):
    with open(path, encoding="utf-8") as fh:
        return [x.strip() for x in fh.read().split("\n") if re.search(r"\w", x)]


def fixed(text):
    """처분 표에서 '고침' 인 행의 지적 번호 — `id` 칸(앞 칸이 하나면 그 칸)이 시작하는 번호, 아니면 번호만 적은 첫 칸의 것이다. 요지에 나온 다른 지적의 번호는 그 행의 것이 아니다."""
    out = set()
    for cells, said in dispositions(text):
        hits = [NUMBERS_FIRST.match(cells[0])] if len(cells) == 1 else [NUMBERS_FIRST.fullmatch(c) for c in cells]
        out |= set(NUMBER.findall(next((m.group() for m in hits if m), ""))) if said == "고침" else set()
    return out


def check(old, new, table, decided=None):
    """(잃은 줄, 틀린 표 행) — 옛 글에 없는 표 행은 보지 않는다(표 하나를 여러 이동이 함께 쓴다). `decided` = '고침' 으로 적힌 지적 번호."""
    have, said = Counter(new), {}

    def why_fault(why):
        got = NUMBER.findall(why)
        if "계획" in why:
            return ""
        if not got:
            return "사유에 계획이나 지적 번호가 없다"
        return "번호를 대조할 처분 표가 없다(--decisions)" if decided is None else "" if set(got) & decided else f"처분에 '고침' 으로 없는 번호다({' '.join(got)})"
    for n, raw in enumerate(table, 1):
        cells = [c.strip() for c in raw.rstrip("\n").split("\t")]
        if raw.strip() and ("\t" in raw or not raw.startswith("#")):   # 탭이 든 `#` 줄은 제목 줄을 옮긴 행이다
            said.setdefault(cells[0], []).append((n, (cells + ["", ""])[1:3]))
    lost, bad = [], []
    for ln, gone in (Counter(old) - have).items():
        lost += [ln] * (gone - len(said.get(ln, [])))   # 같은 줄이 여러 번 사라졌으면 표의 행도 그만큼 있어야 한다
        for n, (to, why) in said.get(ln, []):
            fault = "새 줄이 비었다 — 줄을 지우는 것은 표로 넘기지 못한다" if not to else "새 줄이 새 글에 없다" if to not in have else why_fault(why)
            if fault:
                bad.append(f"표 {n}행: {fault} — {ln[:80]}")
    return lost, bad


def main(argv):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--old", action="append", default=[])
    ap.add_argument("--new", action="append", default=[])
    ap.add_argument("--table")
    ap.add_argument("--decisions", action="append", help="지적마다의 처분을 적은 표가 든 글")
    ap.add_argument("--self-test", action="store_true")
    a = ap.parse_args(argv)
    if a.self_test:
        return self_test()
    try:
        if not a.old or not a.new:
            raise OSError("--old 와 --new 가 하나 이상 필요하다")
        old, new = [x for p in a.old for x in rows(p)], [x for p in a.new for x in rows(p)]
        table = open(a.table, encoding="utf-8").read().split("\n") if a.table else []
        decided = None if a.decisions is None else set().union(*(fixed(open(p, encoding="utf-8").read()) for p in a.decisions))
    except (OSError, UnicodeDecodeError) as e:
        print(f"UNRUN 글을 읽지 못했다 — {e}")
        return 2
    lost, bad = check(old, new, table, decided)
    for x in lost:
        print(f"LOST {x[:160]}")
    for x in bad:
        print(f"BAD {x}")
    print(f"옮긴 줄 대조 — 옛 줄 {len(set(old))} · 사라진 줄 {len(lost)} · 틀린 표 행 {len(bad)}")
    return 1 if lost or bad else 0


def self_test():
    cells = [
        ("그대로 남음", ["가", "나"], ["나", "머리", "가"], [], (0, 0)),
        ("사라짐", ["가", "나"], ["가"], [], (1, 0)),
        ("계획으로 바꿈", ["가", "나"], ["가", "나2"], ["나\t나2\t계획 s1"], (0, 0)),
        ("지적 번호로 바꿈", ["나"], ["나2"], ["나\t나2\tG605 의 고침"], (0, 0), {"G605"}),
        ("처분 글 없이 번호만", ["나"], ["나2"], ["나\t나2\tG605 의 고침"], (0, 1)),
        ("사유 없음", ["나"], ["나2"], ["나\t나2\t다듬음"], (0, 1)),
        ("지우기", ["나"], ["가"], ["나\t\tG605"], (0, 1)),
        ("새 글에 없는 줄", ["나"], ["가"], ["나\t나2\tG605"], (0, 1)),
        ("남의 표 행", ["가"], ["가"], ["나\t나2\t다듬음", "# 머리"], (0, 0)),
        ("제목 줄을 옮김", ["## 가"], ["### 가"], ["# 머리", "## 가\t### 가\t계획 s9"], (0, 0)),
        ("두 번 나온 줄이 하나로", ["가", "가"], ["가"], [], (1, 0)),
        ("합쳤다고 적음", ["가", "가"], ["가"], ["가\t가\t계획 s9 에서 합침"], (0, 0)),
        ("세 번 나온 줄 — 하나는 남고 하나는 바꿨고 하나는 사라짐", ["가", "가", "가"], ["가", "나"], ["가\t나\t계획 s9"], (1, 0)),
        ("세 번 나온 줄 — 사라진 둘을 모두 적음", ["가", "가", "가"], ["가", "나"], ["가\t나\t계획 s9", "가\t나\t계획 s9"], (0, 0)),
        ("고침으로 적힌 번호", ["나"], ["나2"], ["나\t나2\tISSUE-003"], (0, 0), {"ISSUE-003"}),
        ("처분에 없는 번호", ["나"], ["나2"], ["나\t나2\tG605"], (0, 1), {"G604"}),
    ]
    bad = [n for n, o, w, t, want, *decided in cells if tuple(map(len, check(o, w, t, *decided))) != want]
    got = fixed("| 1 | C3 | 고침 | s2 |\n| C6 | C7 | 고침 | s3 |\n| C1 | 닫음 — C2 고침으로 해결 |\n| C4 | 물음 | 고침을 되돌린 사본에서 실패 |\nC5 는 고침\n")
    bad += [] if got == {"C3", "C6"} else [f"처분 표의 고침 행 {got}"]
    got = [fixed(x) for x in ("| ID | 관련 | 처분 |\n|---|---|---|\n| C1 (C9 의 재확인) | C9 | 고침 |\n| 이름 | C8 | 고침 |\n", "| # | 관련 | 지적 ID | 처분 사유 | **Lead 처분** |\n|---|---|---|---|---|\n| 1 | C9 | C1 | 고침 | 고침 |\n| 2 | C8 | C2 | 고침 | 닫음 |\n")]
    bad += [] if got == [{"C1"}, {"C1"}] else [f"번호 칸의 덧말 · 꾸민 머리 {got}"]
    got = [fixed(x) for x in ("| ID | 재현 |\n|---|---|\n| C1 | 고침 전에 재현 |\n", "| # | 요지 | ID | 처분 |\n|---|---|---|---|\n| 1 | C9 | C1 | 고침 |\n",
                              "## Lead 처분\n\n| id | 처분 |\n|---|---|\n| C1 | 닫음 |\n\n## 앞 라운드\n\n| id | 처분 |\n|---|---|\n| C1 | 고침 |\n")]
    bad += [] if got == [set(), {"C1"}, set()] else [f"처분 칸이 없는 표 · id 칸 · Lead 처분 절 {got}"]
    with tempfile.TemporaryDirectory() as d:
        p = os.path.join(d, "a.md")
        with open(p, "w", encoding="utf-8") as fh:
            fh.write("  가  \n|---|\n")
        for name, text in (("old", "옛 줄"), ("new", "새 줄"), ("map", "옛 줄\t새 줄\tC1"), ("said", "| id | 처분 | 재현 |\n|---|---|---|\n| C1 | | 고침 전에 재현 |\n")):
            with open(os.path.join(d, name), "w", encoding="utf-8") as fh:
                fh.write(text)
        moved = [f"--{k}={os.path.join(d, v)}" for k, v in (("old", "old"), ("new", "new"), ("table", "map"), ("decisions", "said"))]   # 처분 칸이 빈 행
        out, sys.stdout = sys.stdout, open(os.devnull, "w", encoding="utf-8")
        try:
            codes = [main(["--old", p, "--new", p]), main(["--old", p + "x", "--new", p]), main(["--new", p]), main(moved)]
        finally:
            sys.stdout.close()
            sys.stdout = out
        bad += [] if codes == [0, 2, 2, 1] else [f"종료 코드 {codes}"]
    print(f"self-test {len(cells) + 3 - len(bad)}/{len(cells) + 3} passed" + (f" FAIL {bad}" if bad else ""))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
