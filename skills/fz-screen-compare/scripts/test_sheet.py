#!/usr/bin/env python3
"""비교 그림의 시험. 화면은 그때 그린 네모다. 기대값은 손으로 정했다. 그린 그림의 화소와 도구가 낸 자리를 함께 본다. 사례마다 `OK` · `FAIL` · `UNRUN` 한 줄."""
import copy
import json
import os
import subprocess
import sys
import tempfile

try:
    from PIL import Image
except ImportError:
    Image = None

HERE = os.path.dirname(os.path.realpath(__file__))
TOOL = os.path.join(HERE, "sheet.py")
sys.path.insert(0, HERE)
import sheet  # noqa: E402

CASES = {}
case = lambda name: lambda fn: CASES.setdefault(name, fn)
HAS_FONT = any(__import__("glob").glob(g, recursive=True) for g in sheet.FONTS)


def screen(d, name, k, back="white", left=20):
    """폭 390pt 화면에 회색 막대 하나."""
    im = Image.new("RGB", (390 * k, 300 * k), back)
    im.paste((120, 120, 120), (left * k, 100 * k, (390 - left) * k, 160 * k))
    im.save(f"{d}/{name}.png")


def spec(d, scales=(3, 3, 3), backs=("white",) * 3):
    marks, cells = (20, 28, 28), []
    for name, k, b, m in zip(("before", "ref", "after"), scales, backs, marks):
        screen(d, name, k, b, m)
        cells.append({"src": f"{name}.png", "scale": k, "crop": [0, 80, 390, 180], "zoom": [0, 80, 120, 180],
                      "marks": [{"id": f"{name}-m", "n": 1, "type": "dim", "at": [0, 125, m, 135], "value": m, "unit": "pt"}]})
    return {"title": "막대의 좌우 여백을 시안에 맞췄습니다", "conditions": {"기기": "폭 390pt"},
            "columns": [{"label": "이전", "role": "before"}, {"label": "시안 (기준)", "role": "ref"}, {"label": "이후", "role": "after"}],
            "ref_guides": [{"id": "left", "axis": "x", "at": 28}, {"id": "top", "axis": "y", "at": 100}], "rows": [{"cells": cells}],
            "table": [{"id": "t1", "n": 1, "name": "좌우 여백", "before": 20, "ref": 28, "after": 28, "result": "맞춤"}],
            "notes": [{"kind": "왜", "text": "막대가 화면 끝에 붙어 보였습니다.", "refs": ["before-m"]}]}


def draw(d, s, *a, env=None, cmd="draw"):
    with open(f"{d}/spec.json", "w", encoding="utf-8") as f:
        json.dump(s, f, ensure_ascii=False)
    out = [f"{d}/out.png"] if cmd == "draw" else []
    r = subprocess.run([sys.executable, "-B", TOOL, cmd, f"{d}/spec.json", *out, *a], capture_output=True, text=True, timeout=60, env={**os.environ, **(env or {})})
    return r.returncode, json.loads(r.stdout) if r.stdout.startswith("{") else r.stdout, r.stderr


def good(d, s):
    rc, r, err = draw(d, s)
    if rc:
        raise AssertionError(f"그리지 못했다: rc={rc} {err[-300:]}")
    return r, Image.open(f"{d}/out.png").convert("RGB")


def stops(d, s, word):
    rc, _, err = draw(d, s)
    if rc != 1 or os.path.exists(f"{d}/out.png") or word not in err:
        raise AssertionError(f"막지 않았거나 까닭이 다르다: rc={rc} {err[-200:]}")


def eq(got, want, why):
    if got != want:
        raise AssertionError(f"{why}: {got!r} (바란 값 {want!r})")


def near(px, color, tol=30):
    return all(abs(a - b) <= tol for a, b in zip(px, color))


@case("세-칸")
def _(d):
    r, im = good(d, spec(d))
    eq((im.size[0], len(r["cells_x"])), (1800, 3), "폭과 칸")
    eq(sorted(r["marks"]), ["after-m", "before-m", "ref-m"], "표시마다 자리를 준다")
    wide = {m: b[2] - b[0] for m, b in r["marks"].items()}
    eq((round(wide["ref-m"] - wide["after-m"]), round(wide["before-m"] / wide["ref-m"], 2)), (0, round(20 / 28, 2)), "치수선의 길이는 잰 값과 같은 비율이다")


@case("두-칸")
def _(d):
    s = spec(d)
    s["columns"], s["rows"][0]["cells"] = [s["columns"][0], s["columns"][2]], [s["rows"][0]["cells"][0], s["rows"][0]["cells"][2]]
    s["table"][0].pop("ref")
    r, _ = good(d, s)
    eq((len(r["cells_x"]), len(r["guides"]["left"])), (2, 2), "기준 없이 두 칸")


@case("치수선의-길이와-값")
def _(d):
    s = spec(d)
    s["rows"][0]["cells"][1]["marks"][0]["value"] = 20
    stops(d, s, "그은 길이와 다르다")
    s = spec(d)
    s["rows"][0]["cells"][1]["marks"][0].update(at=[0, 125, 28, 145], value=20)
    stops(d, s, "그은 길이와 다르다")   # 세로만 20 이다. 긋는 것은 가로다
    s["rows"][0]["cells"][1]["marks"][0]["axis"] = "y"
    good(d, s)


@case("이름표-격자")
def _(d):
    s = spec(d)
    cells = [{**s["rows"][0]["cells"][0], "marks": [], "caption": f"{n}번 상태"} for n in range(1, 5)]
    [c.pop("zoom") for c in cells]
    r, _ = good(d, {"title": "막대의 상태 모음", "columns": [{"label": ""}, {"label": ""}], "rows": [{"title": "세로", "cells": cells[:2]}, {"title": "가로", "cells": cells[2:]}]})
    eq(len(r["cells_x"]), 4, "두 줄 두 칸")
    long = "이 칸은 설명이 길어서 두 줄이나 세 줄로 넘어간다 " * 3
    tall = [good(d, {"title": "설명의 높이", "columns": [{"label": ""}, {"label": ""}], "rows": [{"cells": [{**cells[0], "caption": a}, {**cells[1], "caption": b}]}]})[0]["size"][1] for a, b in ((long, "짧다"), ("짧다", long))]
    eq(tall[0], tall[1], "설명이 어느 칸에서 길어도 자리를 비운다")


@case("값만-있는-기준")
def _(d):
    s = spec(d)
    s["rows"][0]["cells"][1] = {"text": "시안에 이 폭의 화면이 없습니다\n좌우 여백 28"}
    r, _ = good(d, s)
    eq((len(r["cells_x"]), len(r["guides"]["left"])), (2, 2), "글만 있는 칸")
    s["rows"][0]["cells"][1] = {}
    os.remove(f"{d}/out.png")
    stops(d, s, "까닭")


@case("배율-다른-칸")
def _(d):
    r, _ = good(d, spec(d, (2, 3, 1)))
    x = [round(g - c) for g, c in zip(r["guides"]["left"], r["cells_x"])]
    eq(len(set(x)), 1, f"배율이 달라도 세로 기준선은 칸 안의 같은 자리다 {x}")


@case("가로-기준선")
def _(d):
    s = spec(d)
    for n in (0, 2):   # 다른 높이에서 자른 칸
        c = s["rows"][0]["cells"][n]
        c["crop"], c["zoom"] = [0, 70, 390, 170], [0, 70, 120, 170]
    r, _ = good(d, s)
    eq(len(set(r["guides"]["top"])), 1, f"세 칸에서 같은 높이다 {r['guides']['top']}")


@case("위치-그림")
def _(d):
    s = spec(d)
    s["where"] = {"src": "before.png", "scale": 3, "at": [0, 100, 390, 160]}
    r, im = good(d, s)
    b = r["where"]
    whole = f"{d}/whole.png"
    Image.new("RGB", (1170, 900), "white").save(whole)
    s["where"]["src"] = "whole.png"
    with open(f"{d}/spec.json", "w", encoding="utf-8") as f:
        json.dump(s, f, ensure_ascii=False)
    size = os.path.getsize(whole)
    eq((subprocess.run([sys.executable, "-B", TOOL, "draw", f"{d}/spec.json", whole], capture_output=True, timeout=60).returncode, os.path.getsize(whole)), (1, size), "자리 그림의 원본도 덮지 않는다")
    eq((b[0] > 1500, near(im.getpixel((int((b[0] + b[2]) / 2), int(b[1]))), sheet.TONE["bad"][0])), (True, True), "머리 오른쪽에 전체 화면과 붉은 상자")


@case("어두운-화면-색")
def _(d):
    r, im = good(d, spec(d, backs=("black", "white", "white")))
    pick = lambda m: im.getpixel((int(r["marks"][m][0]) + 40, int((r["marks"][m][1] + r["marks"][m][3]) / 2)))
    eq((near(pick("before-m"), sheet.TONE["bad"][1]), near(pick("after-m"), sheet.TONE["good"][0])), (True, True), f"어두운 바탕에는 밝은 색 {pick('before-m')} {pick('after-m')}")


@case("번호표-자리")
def _(d):
    s = spec(d)
    s["rows"][0]["cells"][0]["marks"] = [{"id": "m1", "n": 1, "type": "box", "at": [50, 110, 80, 150], "label": "가"}, {"id": "m2", "n": 2, "type": "box", "at": [20, 90, 48, 108], "label": "나"}]
    s["table"].append({"id": "t2", "n": 2, "name": "둘째", "after": 1})
    s["notes"][0]["refs"] = ["m1"]
    r, _ = good(d, s)
    cw = (r["marks"]["ref-m"][2] - r["marks"]["ref-m"][0]) * 120 / 28
    right = r["cells_x"][0] + 80 * cw / 390
    eq(abs(r["badges"]["m1"][0] - right) <= 2, True, f"왼쪽 위에 다른 표시가 있으면 오른쪽 위로 간다 {r['badges']['m1']} {right:.0f}")


@case("번호표가-글자를-안-가림")
def _(d):
    s = spec(d)
    for c in s["rows"][0]["cells"]:
        c.pop("zoom")
        c["marks"] = [{"id": c["src"] + str(n), "n": n + 1, "type": "box", "at": [60 + n * 70, 110, 120 + n * 70, 150], "label": f"글자 {n}"} for n in range(3)]
    s["table"] = [{"id": f"t{n}", "n": n, "name": f"글자 {n}", "after": n} for n in (1, 2, 3)]
    s["notes"][0]["refs"] = ["t1"]
    r, _ = good(d, s)
    L = list(r["labels"].values())
    eq(len(L), 9, "이름표 아홉")
    eq([1 for i, a in enumerate(L) for b in L[i + 1:] if a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]], [], "이름표끼리 겹치지 않는다")
    eq([1 for a in L for b in r["marks"].values() if a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]], [], "이름표가 가리키는 것을 덮지 않는다")


@case("가장-작은-글자")
def _(d):
    eq(good(d, spec(d))[0]["min_font"] >= 26, True, "반으로 줄여도 읽히는 크기")


@case("출처-없는-설명")
def _(d):
    s = spec(d)
    s["notes"] = [{"kind": "왜", "text": "보기 좋습니다."}]
    stops(d, s, "가리키는")
    s["notes"] = [{"kind": "왜", "text": "보기 좋습니다.", "refs": ["없는 표시"]}]
    stops(d, s, "없는 표시")


@case("잘린-표시")
def _(d):
    s = spec(d)
    s["rows"][0]["cells"][0]["marks"][0]["at"] = [100, 125, 200, 135]
    stops(d, s, "잘려")


@case("잘린-글자")
def _(d):
    s = spec(d)
    s["rows"][0]["cells"][0]["marks"][0]["label"] = "칸보다 긴 이름표 " * 8
    stops(d, s, "들어가지 않는다")
    s = spec(d)
    s["table"][0]["after"] = "띄어쓰기없이아주아주길게이어지는값하나"
    stops(d, s, "들어가지 않는다")


@case("폭-다른-짝")
def _(d):
    s = spec(d)
    s["rows"][0]["cells"][2]["zoom"] = [0, 80, 140, 180]
    stops(d, s, "크기가 칸마다 다르다")


@case("틀린-명세")
def _(d):
    def broken(change, word):
        s = spec(d)
        change(s, s["rows"][0]["cells"])
        stops(d, s, word)
    broken(lambda s, c: s.pop("columns"), "칸(columns)")
    broken(lambda s, c: s.update(rows=[]), "칸(columns)")
    broken(lambda s, c: c.pop(), "줄의 칸이 2개다")
    broken(lambda s, c: c[0].update(crop=[0, 80, 390]), "꼴이 아니다")
    broken(lambda s, c: c[0].update(zoom=[120, 80, 0, 180]), "꼴이 아니다")
    broken(lambda s, c: c[2]["marks"][0].update(id="before-m"), "겹치거나")
    broken(lambda s, c: c[2]["marks"][0].update(type="star"), "종류를 모른다")
    broken(lambda s, c: [x.update(crop=[0, 80, 390, 480], zoom=[0, 80, 120, 180]) for x in c], "사진 밖이다")
    eq(subprocess.run([sys.executable, "-B", TOOL, "draw", f"{d}/spec.json"], capture_output=True, timeout=60).returncode, 3, "낼 곳이 없다")


@case("표-없는-그림")
def _(d):
    s = spec(d)
    tall = good(d, s)[1].size[1]
    s["table"] = []
    eq(tall - good(d, s)[1].size[1] > 100, True, "표가 없으면 표의 머리도 그리지 않는다")


@case("글꼴-없음")
def _(d):
    rc, out, _ = draw(d, spec(d), "--font", f"{d}/none.ttc")
    eq((rc, "| 좌우 여백 | 20 | 28 | 28 | 맞춤 |" in out, "- 왜: 막대가" in out, os.path.exists(f"{d}/out.png")), (4, True, True, False), "값 표와 설명을 글로 준다")
    s = spec(d)
    s["columns"][0]["label"] = "이전|A"
    s["table"][0].update(name="여백 | 간격", before="20\n왼쪽")
    _, out, _ = draw(d, s, "--font", f"{d}/none.ttc")
    eq([x for x in out.split("\n") if x.startswith("| ")], ["| 항목 | 이전\\|A | 시안 (기준) | 이후 | 결과 |", "| 여백 \\| 간격 | 20 왼쪽 | 28 | 28 | 맞춤 |"], "세로줄이나 줄바꿈이 든 값도 한 칸이다")


@case("그림-도구-없음")
def _(d):
    os.makedirs(f"{d}/block/PIL")
    with open(f"{d}/block/PIL/__init__.py", "w") as f:
        f.write("raise ImportError('blocked')\n")
    rc, out, _ = draw(d, spec(d), env={"PYTHONPATH": f"{d}/block"})
    eq((rc, "pip install pillow" in out, "| 좌우 여백 |" in out), (4, True, True), "설치하는 한 줄과 값 표")
    s = spec(d)
    s["notes"][0]["refs"] = ["없음"]
    eq(draw(d, s, env={"PYTHONPATH": f"{d}/block"})[0], 1, "도구가 없어도 틀린 명세는 막는다")


@case("원본-그대로")
def _(d):
    s = spec(d)
    read = lambda: [open(f"{d}/{n}.png", "rb").read() for n in ("before", "ref", "after")]
    was = read()
    good(d, s)
    r = subprocess.run([sys.executable, "-B", TOOL, "draw", f"{d}/spec.json", f"{d}/before.png"], capture_output=True, text=True, timeout=60)
    eq((read() == was, r.returncode), (True, 1), "원본 사진을 바꾸지 않고 덮어쓰지도 않는다")


@case("문서의-예시")
def _(d):
    with open(os.path.join(HERE, "..", "references", "spec-json.md"), encoding="utf-8") as f:
        s = json.loads(f.read().split("```json\n")[1].split("```")[0])
    os.makedirs(f"{d}/src")
    for n in ("before", "ref", "after"):
        Image.new("RGB", (1170, 2532), "white").save(f"{d}/src/{n}.png")
    good(d, s)


NO_FONT = {"출처-없는-설명", "잘린-표시", "폭-다른-짝", "글꼴-없음", "그림-도구-없음"}


def main():
    code = 0
    for name, fn in CASES.items():
        if not Image or (not HAS_FONT and name not in NO_FONT):
            print(f"UNRUN {name} {'한글 글꼴' if Image else 'Pillow'} 가 없다")
            code = code or 2
            continue
        with tempfile.TemporaryDirectory(prefix="fz-sheet-test.") as d:
            try:
                fn(os.path.realpath(d))
                print(f"OK {name}")
            except (AssertionError, KeyError, OSError, ValueError) as e:
                code = 1
                print(f"FAIL {name} {type(e).__name__} {str(e)[:400]}")
    return code


if __name__ == "__main__":
    sys.exit(main())
