#!/usr/bin/env python3
"""주간 정리의 셈과 거르기 시험. 일과 폴더는 지어낸 것이다. 기대값은 손으로 정했다. 사례마다 `OK` · `FAIL` 한 줄."""
import json
import os
import subprocess
import sys
import tempfile

TOOL = os.path.join(os.path.dirname(os.path.realpath(__file__)), "weekly.py")
WEEK = ("--since", "2030-01-02", "--until", "2030-01-08")
IN, OUT = 1893740000, 1893000000   # 2030-01-04 과 2029-12-27 의 때
PROJECT = "## 나와 팀\n\n| 항목 | 값 |\n|---|---|\n| 코드 저장소 | app |\n\n## 회의\n\n| 항목 | 값 |\n|---|---|\n| 주간에서 뺄 폴더 | side |\n"
CASES = {}
case = lambda name: lambda fn: CASES.setdefault(name, fn)


def put(p, body):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding="utf-8") as f:
        f.write(body if isinstance(body, str) else json.dumps(body, ensure_ascii=False))
    return p


def run(*a):
    r = subprocess.run([sys.executable, "-B", TOOL, *a], capture_output=True, text=True, timeout=30)
    if r.returncode:
        raise AssertionError(f"rc={r.returncode} {r.stderr[-300:]}")
    return json.loads(r.stdout)


def pick(d, *rows):
    r = run("pick", put(f"{d}/rows.json", list(rows)), *WEEK, "--project", put(f"{d}/p.md", PROJECT))
    return {x["name"]: x["state"] for x in r["use"]}, {x["name"]: x["why"] for x in r["drop"]}, r["check"]


def learned(d, a, b):
    return run("learned", put(f"{d}/a.md", a), put(f"{d}/b.md", b))


def folders(d, names, *a):
    os.makedirs(f"{d}/w/no-index", exist_ok=True)  # index.md 가 없는 폴더는 세지 않는다
    for n, (title, t) in names.items():
        os.utime(put(f"{d}/w/{n}/index.md", title + "\n"), (t, t))
    return run("folders", f"{d}/w", *WEEK, "--project", put(f"{d}/p.md", PROJECT), *a)


def pr(n, repo="app", **k):
    return {"repo": repo, "number": n, **k}


def eq(got, want, why):
    if got != want:
        raise AssertionError(f"{why}: {got!r} (바란 값 {want!r})")


@case("지운-꼴")
def _(d):
    r = learned(d, "- 여백 정리 (머지 완료)\n- 아이콘 3건 교체\n- 다음: 색 정리\n- 검색 PR #0120\n", "- 여백 정리\n- 아이콘 교체\n- 검색\n")
    eq(r["dropped_kinds"], ["상태", "건수", "다음 줄", "PR 번호"], "올린 글에서 사라진 꼴")


@case("더한-줄")
def _(d):
    r = learned(d, "- 여백 정리 (머지 완료)\n- 색 정리\n", "- 여백 정리\n- QA 대응\n")
    eq((r["added"], r["removed"], r["kept"]), (["- QA 대응"], ["- 색 정리"], 1), "손으로 더한 줄과 지운 줄")


@case("겹친-일-빠짐")
def _(d):
    use, drop, _c = pick(d, {"name": "A", "last": "끝남", "prs": [pr(1, merged_at="2030-01-01T03:00:00Z")]}, {"name": "B", "last": "끝남", "local": True, "prs": []})
    eq((use, sorted(drop)), ({}, ["A", "B"]), "지난 글에서 끝난 일")
    use, _d, check = pick(d, {"name": "C", "last": "끝남", "prs": [pr(2, merged_at="2030-01-04T03:00:00Z")]})
    eq((use, len(check)), ({"C": "끝남"}, 1), "끝났다던 일에 새 PR 이 있으면 남기고 묻는다")


@case("예정은-남음")
def _(d):
    eq(pick(d, {"name": "A", "last": "예정", "prs": [pr(1, merged_at="2030-01-04T03:00:00Z")]})[0], {"A": "끝남"}, "지난 글의 예정이 이번 주에 끝남")


@case("기간-뒤-머지")
def _(d):
    p = pr(1, created_at="2030-01-04T03:00:00Z", merged_at="2030-02-01T03:00:00Z")
    eq(pick(d, {"name": "A", "prs": [p]})[0], {"A": "리뷰 중"}, "기간 안에 만들고 뒤에 머지된 PR 은 그때 열려 있던 일이다")


@case("커밋하지-않은-일")
def _(d):
    old, now = pr(1, merged_at="2029-12-01T03:00:00Z"), pr(2, merged_at="2030-01-03T03:00:00Z")
    eq(pick(d, {"name": "A", "local": True, "prs": [old]}, {"name": "B", "local": True, "prs": [now]})[0], {"A": "하는 중", "B": "끝남"}, "앞서 끝난 PR 뒤에 새로 하고 있는 일")
    _u, _d, check = pick(d, {"name": "B", "local": True, "prs": [now]}, {"name": "C", "last": "끝남", "local": True, "prs": []}, {"name": "D", "prs": [now]})
    eq([c.split(":")[0] for c in check if "커밋하지 않은 변경" in c], ["B", "C"], "끝난 것으로 적거나 빼더라도 하던 것이 남아 있으면 묻는다")
    _u, _d, check = pick(d, {"name": "A", "local": True, "ticket_state": "완료", "prs": [old]})
    eq(check, ["A: 커밋하지 않은 변경이 있어 하는 중 인데 티켓은 완료 이다"], "앞서 머지된 PR 을 하는 중이라고 하지 않는다")


@case("상태만-바뀜")
def _(d):
    use, drop, _c = pick(d, {"name": "A", "last": "없음", "prs": [], "ticket_moved": "2030-01-04T03:00:00Z", "ticket_state": "완료"})
    eq((use, drop), ({}, {"A": "티켓의 상태만 바뀌었다"}), "티켓만 움직인 일")


@case("단계-모름")
def _(d):
    use, _d, check = pick(d, {"name": "A", "last": "모름", "prs": [pr(1, created_at="2030-01-04T03:00:00Z")]})
    eq((use, len(check)), ({"A": "리뷰 중"}, 1), "지난 단계를 모르면 묻는다")


@case("PR-없는-일")
def _(d):
    use, _, _ = pick(d, {"name": "A", "local": "2030-01-04"})
    eq(use, {"A": "하는 중"}, "PR 이 없으면 끝났다고 하지 않는다")


@case("날짜-없는-열린-PR")
def _(d):
    use, drop, check = pick(d, {"name": "A", "prs": [pr(7)]})
    eq((use, drop, len(check), "7" in "".join(check)), ({}, {"A": "열린 PR 에 날짜가 없어 가를 수 없다"}, 1, True), "말없이 빼지 않는다")


@case("폴더-차례")
def _(d):
    names = {f"f{n}": (f"# 일 {n}", IN + n) for n in range(7)}
    r = folders(d, names)
    eq(([x["title"] for x in r["candidates"]], r["more"]), ([f"일 {n}" for n in (6, 5, 4, 3, 2)], 2), "나중에 바뀐 것부터 다섯")


@case("폴더-후보")
def _(d):
    r = folders(d, {"one": ("# 검색창 점검", IN), "TKT-1234-x": ("# 티켓 있는 일", IN), "two": ("# TKT-0124 이어서", IN), "old": ("# 지난 일", OUT), "none": ("제목 없음", IN), "said": ("# 도구 정리", IN)}, "--told", "도구 정리")
    eq(([x["title"] for x in r["candidates"]], r["seen"], r["dropped"]), (["검색창 점검"], 5, {"뺄 폴더": 0, "티켓이 있음": 2, "이미 말씀하심": 1, "제목을 읽지 못함": ["none"]}), "티켓에 없는 일")


@case("날짜-폴더")
def _(d):
    r = folders(d, {"NOTASK-20300104": ("# 문서 정리", IN)})
    eq([x["title"] for x in r["candidates"]], ["문서 정리"], "날짜 폴더는 티켓이 아니다")


@case("후보-없는-주")
def _(d):
    r = folders(d, {"old": ("# 지난 일", OUT)})
    eq((r["seen"], r["candidates"]), (0, []), "이번 주 폴더가 없음")


@case("후보-많은-주")
def _(d):
    r = folders(d, {f"w{n}": (f"# 일 {n}", IN) for n in range(7)})
    eq((len(r["candidates"]), r["more"]), (5, 2), "다섯까지만 묻고 나머지 수를 알린다")


@case("뺄-폴더")
def _(d):
    eq(folders(d, {"side": ("# 취미", IN), "side-2": ("# 취미 둘", IN), "sidebar": ("# 옆 막대", IN)})["candidates"], [{"folder": "sidebar", "title": "옆 막대", "day": "2030-01-04"}], "적힌 이름과 그 뒤에 - 가 붙은 것만")


@case("세계시-날짜")
def _(d):
    use, drop, _c = pick(d, {"name": "A", "last": "없음", "prs": [pr(1, merged_at="2030-01-01T16:00:00Z")]}, {"name": "B", "last": "없음", "prs": [pr(2, merged_at="2030-01-01T14:00:00Z")]}, {"name": "C", "last": "없음", "prs": [pr(3, merged_at="2030-01-08T16:00:00Z")]})
    eq((use, sorted(drop)), ({"A": "끝남"}, ["B", "C"]), "한국 시간의 날로 센다")


@case("이미-적은-줄")
def _(d):
    r = learned(d, "- 여백 정리 (리뷰 중)\n- 색 정리\n", "- 여백 정리\n- 색 정리\n")
    eq((r["kept"], r["added"], r["removed"]), (2, [], []), "꾸밈만 다른 줄은 같은 줄이다")


@case("명령에-안-맞는-깃발")
def _(d):
    span = ("--since", "2030-01-01", "--until", "2030-01-07")
    eq([subprocess.run([sys.executable, "-B", TOOL, *x], capture_output=True).returncode for x in (("pick", d, *span, "--told", "a"), ("learned", d, d, "--since", "2030-01-01"), ("folders", d), ())], [3] * 4, "말없이 버리지 않고 멈춘다")


def main():
    bad = 0
    for name, fn in CASES.items():
        with tempfile.TemporaryDirectory(prefix="fz-weekly-test.") as d:
            try:
                fn(os.path.realpath(d))
                print(f"OK {name}")
            except (AssertionError, KeyError, OSError, ValueError) as e:
                bad += 1
                print(f"FAIL {name} {type(e).__name__} {str(e)[:400]}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
