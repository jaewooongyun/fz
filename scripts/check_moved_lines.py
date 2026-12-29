#!/usr/bin/env python3
# lint:no-root-anchor — 플러그인 루트를 참조하지 않는다. 인자로 받은 파일만 읽는다.
"""check_moved_lines.py — 문서를 옮기거나 나눌 때 옛 글의 줄이 새 글에 다 남았는지 센다.

왜(F-1192): 옮긴 줄을 구현 문자열 검색으로 확인하는 CHECK 를 원장에 박으면, 검토가 문장 하나를 고칠 때마다 확정 원장을 다시 승인받는다.
줄 표를 원장의 PIN 밖에 두고, 바꾼 줄마다 어디서 온 결정인지(계획 · 검토 지적 번호)를 묻는다. 줄이 사라진 것은 표로도 넘기지 못한다.

사용: check_moved_lines.py --old <옛 글>… --new <새 글>… [--table <표.tsv>] [--decisions <처분 글>…] | --self-test
  표 한 줄 = `옛 줄<TAB>새 줄<TAB>사유`(탭 없는 `#` 줄은 설명). 사유에는 `계획` 이나 검토 지적 번호(C3 · G605 · F-1192 꼴)가 있어야 한다.
  번호만 적은 행은 --decisions 로 받은 처분 글에서 그 번호가 '고침' 과 같은 줄에 있어야 한다. 처분 글을 주지 않았거나, 없는 번호이거나, 닫은 지적이면 줄을 바꾸지 못한다.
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

NUMBER = re.compile(r"\b(?:[A-Z]{1,3}|ISSUE)-?\d+\b")


def rows(path):
    with open(path, encoding="utf-8") as fh:
        return [x.strip() for x in fh.read().split("\n") if re.search(r"\w", x)]


def check(old, new, table, decided=None):
    """(잃은 줄, 틀린 표 행) — 옛 글에 없는 표 행은 보지 않는다(표 하나를 여러 이동이 함께 쓴다). `decided` = '고침' 으로 적힌 지적 번호."""
    have, said = Counter(new), {}

    def why_fault(why):
        got = NUMBER.findall(why)
        if "계획" in why:
            return ""
        if not got:
            return "사유에 계획이나 지적 번호가 없다"
        return "번호를 대조할 처분 글이 없다(--decisions)" if decided is None else "" if set(got) & decided else f"처분에 '고침' 으로 없는 번호다({' '.join(got)})"
    for n, raw in enumerate(table, 1):
        cells = [c.strip() for c in raw.rstrip("\n").split("\t")]
        if raw.strip() and ("\t" in raw or not raw.startswith("#")):   # 탭이 든 `#` 줄은 제목 줄을 옮긴 행이다
            said.setdefault(cells[0], []).append((n, (cells + ["", ""])[1:3]))
    lost, bad = [], []
    for ln in Counter(old) - have:
        if ln not in said:
            lost.append(ln)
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
    ap.add_argument("--decisions", action="append", help="지적마다의 처분을 적은 글")
    ap.add_argument("--self-test", action="store_true")
    a = ap.parse_args(argv)
    if a.self_test:
        return self_test()
    try:
        if not a.old or not a.new:
            raise OSError("--old 와 --new 가 하나 이상 필요하다")
        old, new = [x for p in a.old for x in rows(p)], [x for p in a.new for x in rows(p)]
        table = open(a.table, encoding="utf-8").read().split("\n") if a.table else []
        decided = None if a.decisions is None else {n for p in a.decisions for x in rows(p) if "고침" in x for n in NUMBER.findall(x)}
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
        ("고침으로 적힌 번호", ["나"], ["나2"], ["나\t나2\tISSUE-003"], (0, 0), {"ISSUE-003"}),
        ("처분에 없는 번호", ["나"], ["나2"], ["나\t나2\tG605"], (0, 1), {"G604"}),
    ]
    bad = [n for n, o, w, t, want, *decided in cells if tuple(map(len, check(o, w, t, *decided))) != want]
    with tempfile.TemporaryDirectory() as d:
        p = os.path.join(d, "a.md")
        with open(p, "w", encoding="utf-8") as fh:
            fh.write("  가  \n|---|\n")
        out, sys.stdout = sys.stdout, open(os.devnull, "w", encoding="utf-8")
        try:
            codes = [main(["--old", p, "--new", p]), main(["--old", p + "x", "--new", p]), main(["--new", p])]
        finally:
            sys.stdout.close()
            sys.stdout = out
        bad += [] if codes == [0, 2, 2] else [f"종료 코드 {codes}"]
    print(f"self-test {len(cells) + 1 - len(bad)}/{len(cells) + 1} passed" + (f" FAIL {bad}" if bad else ""))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
