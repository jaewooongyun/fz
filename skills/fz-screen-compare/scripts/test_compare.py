#!/usr/bin/env python3
"""다른 자리 찾기와 시안 값 대조의 시험. 화면은 네모로 그때 그려서 쓴다. 기대값은 손으로 정했다. 사례마다 `OK` · `FAIL` · `UNRUN` 한 줄."""
import json
import os
import subprocess
import sys
import tempfile

try:
    from PIL import Image
except ImportError:
    Image = None

TOOL = os.path.join(os.path.dirname(os.path.realpath(__file__)), "compare.py")
HEX_BLACK, HEX_GRAY = "#" + "00" * 3, "#" + "80" * 3   # 이어 적으면 누수 훅이 번호로 읽는다
CASES = {}
case = lambda name: lambda fn: CASES.setdefault(name, fn)
K, W, H = 3, 390, 844
INK, WHITE, GRAY, RED = (0, 0, 0), (255, 255, 255), (128, 128, 128), (200, 30, 30)
BASE = {"title": (INK, [16, 60, 100, 24]), "row1": (GRAY, [16, 200, 358, 60]), "row2": (GRAY, [16, 280, 358, 60]), "row3": (GRAY, [16, 360, 358, 60]), "icon": (INK, [340, 60, 24, 24]), "bar": (GRAY, [20, 700, 350, 60])}


def put(d, name, shapes, extra=(), k=K, w=W, names=None):
    """네모들로 화면 한 장과 요소 목록을 만든다."""
    im = Image.new("RGB", (w * k, H * k), WHITE)
    for color, b in [*shapes.values(), *extra]:
        im.paste(color, tuple(round(v * k) for v in (b[0], b[1], b[0] + b[2], b[1] + b[3])))
    im.save(f"{d}/{name}.png")
    items = names if names is not None else [{"name": n, "type": "StaticText" if n == "title" else "Group", "value": "", "box": b} for n, (_, b) in shapes.items()]
    with open(f"{d}/{name}.json", "w", encoding="utf-8") as f:
        json.dump({"screen": {"w": w, "h": H, "scale": k}, "items": items}, f, ensure_ascii=False)
    return f"{d}/{name}.png"


def run(*a, env=None):
    r = subprocess.run([sys.executable, "-B", TOOL, *a], capture_output=True, text=True, timeout=60, env={**os.environ, **(env or {})})
    return r.returncode, json.loads(r.stdout) if r.stdout.startswith("{") else {"result": r.stderr[-200:]}


def two(d, after=None, extra=(), *a, **k):
    return run("pair", put(d, "a", BASE), put(d, "b", {**BASE, **(after or {})}, extra, **k), *a)


def meets(r, b, k=K):
    x = r["box"]
    return x[0] < (b[0] + b[2]) * k and b[0] * k < x[2] and x[1] < (b[1] + b[3]) * k and b[1] * k < x[3]


def eq(got, want, why):
    if got != want:
        raise AssertionError(f"{why}: {got!r} (바란 값 {want!r})")


@case("심은-여섯")
def _(d):
    plant = {"title": (INK, [24, 60, 100, 24]), "row1": (GRAY, [16, 200, 358, 72]), "icon": (RED, [340, 60, 24, 24])}
    extra = [(RED, [200, 500, 40, 20]), (INK, [60, 600, 30, 8]), ((140, 140, 140), [100, 710, 60, 40])]
    rc, r = two(d, plant, extra)
    spots = [[16, 60, 108, 24], [16, 260, 358, 12], [340, 60, 24, 24], [200, 500, 40, 20], [60, 600, 30, 8], [100, 710, 60, 40]]
    eq([any(meets(x, s) for x in r["regions"]) for s in spots], [True] * 6, "심은 여섯 곳")
    eq(all(any(meets(x, s) for s in spots) for x in r["regions"]), True, "심지 않은 자리는 없다")


@case("많이-다름")
def _(d):
    extra = [(RED, [10 + 60 * (n % 6), 130 + 100 * (n // 6), 14, 14]) for n in range(24)]
    _, r = two(d, None, extra, "--out", f"{d}/crops")
    n = len(r["regions"])
    eq((n > 20, len(os.listdir(f"{d}/crops")), any("20곳만" in x for x in r["notes"])), (True, 20, True), f"다른 곳 {n}곳 가운데 그린 수를 밝힌다")


@case("그림에-붙일-자리")
def _(d):
    _, r = two(d, {"row1": (GRAY, [16, 200, 358, 72])})
    eq((r["regions"][0]["at"], r["moved"][0]["at"]), ([16, 260, 374, 272], [16, 200, 374, 272]), "화소가 아니라 pt 로, 왼쪽 위 오른쪽 아래 꼴로도 준다")
    word = lambda name, y=60, value="": {"name": name, "type": "StaticText", "value": value, "box": [16, y, 100, 24]}
    a = put(d, "a", BASE, names=[word("옮김"), word("값", 200, "1"), word("앞 글", 300)])
    r = run("pair", a, put(d, "b", BASE, names=[word("옮김", 80), word("값", 200, "2"), word("뒤 글", 310)]))[1]
    eq({m["what"]: m["at"] for m in r["moved"]}, {"옮김": [16, 80, 116, 104], "값": [16, 200, 116, 224], "글자": [16, 310, 116, 334]}, "옮긴 뒤의 자리, 값이 든 자리, 바뀐 글의 자리")


@case("배율을-모르는-사진")
def _(d):
    a, b = put(d, "a", BASE), put(d, "b", {**BASE, "icon": (RED, BASE["icon"][1])})
    with open(f"{d}/b.json", encoding="utf-8") as f:
        side = json.load(f)
    del side["screen"]["scale"]
    with open(f"{d}/b.json", "w", encoding="utf-8") as f:
        json.dump(side, f)
    os.remove(f"{d}/a.json")
    eq(run("pair", a, b)[1]["regions"][0]["at"], [340, 60, 364, 84], "한쪽 목록에 화면의 폭이 있으면 배율을 안다")
    os.remove(f"{d}/b.json")
    r = run("pair", a, b)[1]
    eq(("at" in r["regions"][0], r["regions"][0]["box"], any("배율을 모른다" in n for n in r["notes"])), (False, [1020, 180, 1092, 252], True), "배율을 모르면 화소만 주고 그렇다고 알린다")


@case("조건이-다른-짝")
def _(d):
    a, b = put(d, "a", BASE), put(d, "b", BASE)

    def cond(name, **k):
        with open(f"{d}/{name}.json", encoding="utf-8") as f:
            body = json.load(f)
        with open(f"{d}/{name}.json", "w", encoding="utf-8") as f:
            json.dump({**body, "conditions": k}, f, ensure_ascii=False)
    for k, x, y in (("접힘", "접힘", "펼침"), ("방향", "가로", "세로"), ("밝기 모드", "dark", "light"), ("언어", "ko-KR", "en")):
        cond("a", **{k: x})
        cond("b", **{k: y})
        rc, r = run("pair", a, b)
        eq((rc, r["result"], k in r["why"]), (2, "견줄 수 없음", True), k)
        cond("b", **{k: "모름"})
        eq(run("pair", a, b)[0], 0, f"{k} 을 모르면 막지 않는다")
    for n, state in (("a", "담은 뒤"), ("b", "비었을 때")):
        with open(f"{d}/{n}.json", encoding="utf-8") as f:
            body = json.load(f)
        with open(f"{d}/{n}.json", "w", encoding="utf-8") as f:
            json.dump({**body, "asked": {"화면": "장바구니", "상태": state}}, f, ensure_ascii=False)
    eq((run("pair", a, b)[0], "담은 뒤" in run("pair", a, b)[1]["why"]), (2, True), "부탁한 상태가 다른 두 장")
    with open(f"{d}/b.json", "w", encoding="utf-8") as f:
        json.dump({**body, "asked": {"화면": "장바구니", "상태": "담은 뒤", "들어가는 길": "앱 실행"}}, f, ensure_ascii=False)
    eq(run("pair", a, b)[0], 0, "가는 길만 다른 두 장은 짝이다")
    with open(f"{d}/b.json", "w", encoding="utf-8") as f:
        json.dump({**body, "asked": {"화면": "장바구니", "상태": 2}}, f, ensure_ascii=False)
    eq((run("pair", a, b)[0], "담은 뒤" in run("pair", a, b)[1]["why"]), (2, True), "글자가 아닌 상태 값")
    one = {"name": "담기", "type": "Button", "value": "", "box": [0, 0, 10, 10]}
    bads = [("asked", x) for x in (["장바구니"], [], "", 0)] + [("conditions", x) for x in ("세로", [])]
    bads += [("screen", x) for x in (None, [], {}, {**body["screen"], "w": "400"}, {**body["screen"], "w": 0}, {**body["screen"], "h": None}, {**body["screen"], "scale": float("inf")})]
    bads += [("items", x) for x in (None, {}, [1], [{**one, "box": [0, 0, 10]}], [{**one, "box": 5}], [{**one, "type": None}], [{k: v for k, v in one.items() if k != "type"}], [{**one, "value": 3}], [{**one, "raw": ["담기"]}])]
    for key, x in bads:
        with open(f"{d}/b.json", "w", encoding="utf-8") as f:
            json.dump({**body, key: x}, f, ensure_ascii=False)
        rc, r = run("pair", a, b)
        eq((rc, r["result"], f"{key} 칸" in r.get("why", "")), (2, "견줄 수 없음", True), f"꼴이 틀린 조건 파일은 그 칸을 알린다 {key} {x!r}")
        eq(run("design", ref(d, [item("row1", [16, 200, 358, 60])]), b)[0], 2, f"시안과 견줄 때도 같다 {key}")
    for text in ("[]", "3", "{"):
        with open(f"{d}/b.json", "w", encoding="utf-8") as f:
            f.write(text)
        eq((run("pair", a, b)[0], run("pair", a, b)[1]["result"]), (2, "견줄 수 없음"), f"조건 파일이 아닌 것 {text}")
    with open(f"{d}/b.json", "w", encoding="utf-8") as f:
        json.dump({**body, "asked": None, "conditions": None, "items": [{**one, "value": None}]}, f)
    eq(run("pair", a, b)[0], 0, "비워 둔 칸은 모르는 것이지 틀린 것이 아니다")


@case("같은-짝")
def _(d):
    rc, r = two(d)
    eq((rc, r["result"], r["regions"], r["moved"]), (0, "찾지 못함", [], []), "같은 두 장")


@case("옅은-차이")
def _(d):
    rc, r = two(d, {"bar": ((140, 140, 140), BASE["bar"][1])})
    eq((r["result"], [x["level"] for x in r["regions"]]), ("옅은 차이만", ["옅음"]), "사람 눈에 안 띄는 색")


@case("가린-자리")
def _(d):
    spot = [100, 500, 60, 40]
    rc, r = two(d, None, [(RED, spot)], "--area", "90,490,200,560", "--mask", "80,480,220,580")
    eq((r["result"], bool(r["why"])), ("보지 못함", True), "가린 곳은 같다고 하지 않는다")


@case("작은-조각")
def _(d):
    rc, r = two(d, None, [(RED, [100, 500, 1, .3])], "--area", "90,490,200,560")
    eq(r["result"], "보지 못함", "너무 작은 조각은 남긴다")


@case("목록-이동")
def _(d):
    rc, r = two(d, {n: (GRAY, [16, BASE[n][1][1] + 8, 358, 60]) for n in ("row1", "row2", "row3")})
    eq((sorted(m["name"] for m in r["moved"]), r["together"]), (["row1", "row2", "row3"], [{"by": [0.0, 8.0], "count": 3}]), "함께 움직인 줄")


@case("사진과-목록-갈림")
def _(d):
    rc, r = two(d, {"bar": (RED, BASE["bar"][1])})
    eq((r["result"], r["moved"], "확대" in r["reading"]), ("다름", [], True), "사진만 다름")
    rc, r = two(d, None, (), names=[{"name": "title", "type": "StaticText", "value": "", "box": [30, 60, 100, 24]}])
    eq((r["regions"], "안 보이는" in r["reading"]), ([], True), "목록만 다름")


@case("폭-다름")
def _(d):
    rc, r = two(d, w=320)
    eq((rc, r["result"], "폭" in r["why"]), (2, "견줄 수 없음", True), "폭이 다른 짝")


@case("배율-다름")
def _(d):
    rc, r = two(d, k=2)
    eq((rc, r["result"], "배율" in r["why"]), (2, "견줄 수 없음", True), "배율이 다른 짝")


@case("범위-상자")
def _(d):
    rc, r = two(d, None, [(RED, [200, 500, 40, 20]), (RED, [60, 620, 40, 20])], "--area", "190,490,260,540")
    eq(([x["in_area"] for x in r["regions"]], r["outside"], [x["n"] for x in r["regions"]]), ([True, False], 1, [1, 2]), "범위 밖도 세어 준다")


@case("그림-도구-없음")
def _(d):
    os.makedirs(f"{d}/block/PIL")
    with open(f"{d}/block/PIL/__init__.py", "w") as f:
        f.write("raise ImportError('blocked')\n")
    a, b = put(d, "a", BASE), put(d, "b", {**BASE, "title": (INK, [24, 60, 100, 24])})
    env = {"PYTHONPATH": f"{d}/block"}
    rc, r = run("pair", a, b, env=env)
    eq((rc, r["result"], len(r["moved"]), any("Pillow" in n for n in r["notes"])), (0, "다름", 1, True), "목록만으로 견준다")
    eq(run("pair", a, a, env=env)[1]["result"], "목록에서는 찾지 못함", "사진은 못 봤다고 말한다")
    eq(run("design", ref(d, [item("row1", [16, 200, 358, 60], color=HEX_GRAY)]), a, env=env)[1]["rows"][0]["color"]["why"], "그림 도구가 없다", "색은 안 봤다고 적는다")
    os.remove(f"{d}/a.json")
    eq(run("pair", a, b, env=env)[1]["why"], "그림 도구도 요소 목록도 없다", "견줄 것이 하나도 없다")


# ── 시안 ────────────────────────────────────────────────────────────────────

def item(name, box, kind="RECTANGLE", color=None, alpha=1, text=None, **k):
    return {"id": name, "name": name, "type": kind, "text": text, "box": box, "color": color, "alpha": alpha, **k}


def ref(d, items, w=W):
    with open(f"{d}/ref.json", "w", encoding="utf-8") as f:
        json.dump({"screen": {"id": "1:1", "name": "Cart", "w": w, "h": H}, "version": "v1", "items": items}, f)
    return f"{d}/ref.json"


def rows(d, items, app="a", *a):
    rc, r = run("design", ref(d, items), f"{d}/{app}.png", *a)
    return {x["name"]: x for x in r.get("rows", [])}, r


@case("시안-줄-수")
def _(d):
    put(d, "a", BASE)
    r, out = rows(d, [item(n, b) for n, (_, b) in BASE.items()] + [item("ghost", [0, 0, 5, 5])], "a", "--out", f"{d}/o")
    eq((len(out["rows"]), out["unpaired"]), (7, 1), "시안 항목마다 한 줄")
    with open(f"{d}/o/items.md", encoding="utf-8") as f:
        eq(sum(ln.startswith("| ") for ln in f), 8, "전수표의 줄")


@case("시안-글자-값")
def _(d):
    put(d, "a", BASE, names=[{"name": "Cart", "type": "StaticText", "value": "", "box": [16, 60, 100, 24]}, {"name": "row1", "type": "Group", "value": "", "box": [16, 200, 358, 60]}])
    r, _ = rows(d, [item("title", [16, 60, 90, 24], "TEXT", HEX_BLACK, text="Cart"), item("row1", [28, 200, 334, 60])])
    eq((r["title"]["place"]["how"], r["title"]["text"]["how"]), ("값으로 같음", "값으로 같음"), "글자 상자의 폭은 보지 않는다")
    eq((r["row1"]["place"]["how"], r["row1"]["place"]["ref"], r["row1"]["place"]["app"]), ("값으로 다름", "왼쪽 28 폭 334", "왼쪽 16 폭 358"), "다른 값만 적는다")


@case("대소문자만-다른-글자")
def _(d):
    put(d, "a", BASE, names=[{"name": "Save", "type": "StaticText", "value": "", "box": [16, 60, 100, 24]}])
    r, _ = rows(d, [item("title", [16, 60, 100, 24], "TEXT", HEX_BLACK, text="SAVE")])
    eq((r["title"]["pair"], r["title"]["text"]["how"], r["title"]["text"]["ref"], r["title"]["text"]["app"]), ("짝 있음", "값으로 다름", "SAVE", "Save"), "짝은 짓되 같다고 하지 않는다")
    r, _ = rows(d, [item("title", [16, 60, 100, 24], "TEXT", HEX_BLACK, text="Save ")])
    eq((r["title"]["pair"], r["title"]["text"]["how"], r["title"]["text"]["why"]), ("짝 있음", "값으로 다름", "앞뒤 빈칸이 다르다"), "빈칸만 다른 글자")
    put(d, "a", BASE, names=[{"name": "Save", "type": "StaticText", "value": "", "box": [16, 60, 100, 24], "raw": [" Save ", ""]}])
    r = [rows(d, [item("title", [16, 60, 100, 24], "TEXT", HEX_BLACK, text=t)])[0]["title"]["text"]["how"] for t in ("Save", " Save ")]
    eq(r, ["값으로 다름", "값으로 같음"], "찍는 도구가 지운 빈칸을 원래 글자로 본다")


@case("시안-다른-기준")
def _(d):
    put(d, "a", BASE)
    eq((rows(d, [item("row1", [16, 200, 358, 60])])[1]["result"], run("design", ref(d, [item("row1", [0, 0, 9, 9])], w=360), f"{d}/a.png")[0]), ("견줌", 2), "폭이 다른 시안")
    _, r = rows(d, [item(f"t{n}", [0, 0, 9, 9], "TEXT", text=f"other {n}") for n in range(3)])
    eq((r["result"], "다른 화면" in r["why"]), ("견줄 수 없음", True), "글자가 하나도 안 맞으면 다른 화면이다")


@case("화면-끝에-걸친-색")
def _(d):
    red, edge, out = "#C8" + "1E" * 2, [0, 820, 390, 80], [0, 900, 390, 40]
    put(d, "a", {**BASE, "edge": (RED, edge), "out": (RED, out)})
    r, _ = rows(d, [item("edge", edge, color=red), item("out", out, color=red)])
    eq((r["edge"]["color"]["how"], r["out"]["color"]["why"]), ("값으로 같음", "사진 밖이다"), "사진 밖의 검정을 색으로 읽지 않는다")


@case("글자-색을-못-읽음")
def _(d):
    im = put(d, "a", {"busy": (INK, [16, 60, 100, 24]), "same": (WHITE, [16, 100, 100, 24]), "clean": (INK, [24, 146, 80, 12])}, [(RED, [16, 58, 50, 28])],
             names=[{"name": n, "type": "StaticText", "value": "", "box": b} for n, b in (("busy", [16, 60, 100, 24]), ("same", [16, 100, 100, 24]), ("clean", [16, 140, 100, 24]))])
    r, _ = rows(d, [item(n, [16, y, 100, 24], "TEXT", HEX_BLACK, text=n) for n, y in (("busy", 60), ("same", 100), ("clean", 140))])
    eq([(r[n]["color"]["how"], r[n]["color"]["why"]) for n in ("busy", "same", "clean")], [("눈으로 볼 것", "뒤가 한 색이 아니다"), ("안 봄", "글자와 뒤가 같은 색이라 읽지 못했다"), ("값으로 같음", "")], "읽을 수 없으면 값으로 말하지 않는다")
    eq([r["clean"]["shape"]["how"], rows(d, [item("clean", [16, 140, 100, 24])])[0]["clean"]["shape"]["how"]], ["해당 없음", "눈으로 볼 것"], "글자에는 모양 칸이 없다")


@case("못-견주는-입력")
def _(d):
    a, b = put(d, "a", BASE), put(d, "b", BASE)
    eq(run("pair", a, b, "--area", "10,10,5,20")[0], 3, "뒤집힌 자리")
    eq([run("design", ref(d, []), a, *x)[0] for x in (("--mask", "0,0,9,9"), ("--bars", "0,0"))], [3, 3], "시안과 견줄 때는 가리는 자리를 받지 않는다")
    with open(f"{d}/b.json", encoding="utf-8") as f:
        side = json.load(f)
    side["screen"]["scale"] = 2
    for n in "ab":
        with open(f"{d}/{n}.json", "w", encoding="utf-8") as f:
            json.dump(side, f)
    eq((run("pair", a, b)[0], "같은 때의 짝이 아니다" in run("pair", a, b)[1]["why"]), (2, True), "목록과 사진의 배율이 어긋난 짝")
    os.remove(f"{d}/a.json"), os.remove(f"{d}/b.json")
    eq((run("pair", a, b)[0], run("pair", a, f"{d}/none.png")[0]), (0, 2), "목록이 없으면 사진만 견주고, 사진이 없으면 견주지 않는다")
    Image.new("RGB", (100, 100)).save(b)
    eq("크기가 다르다" in run("pair", a, b)[1]["why"], True, "크기가 다른 두 장")
    rc, r = run("design", ref(d, [item("row1", [0, 0, 9, 9])]), a)
    eq((rc, "요소 목록이 없다" in r.get("why", "")), (2, True), "앱 목록이 없으면 시안의 값과 견주지 않는다")


@case("투명도-색")
def _(d):
    put(d, "a", BASE)
    r, _ = rows(d, [item("bar", [20, 700, 350, 60], color=HEX_BLACK, alpha=.5)])
    eq((r["bar"]["color"]["how"], r["bar"]["color"]["ref"]), ("값으로 같음", HEX_GRAY), "흰 바탕과 섞은 색")


@case("아이콘-색만-바뀜")
def _(d):
    put(d, "a", {**BASE, "icon": (RED, BASE["icon"][1])})
    r, _ = rows(d, [item("icon", BASE["icon"][1], "VECTOR", HEX_BLACK)])
    eq((r["icon"]["place"]["how"], r["icon"]["color"]["how"], r["icon"]["shape"]["how"]), ("값으로 같음", "값으로 다름", "눈으로 볼 것"), "자리는 같고 색만 다름")


@case("비침-바뀜")
def _(d):
    put(d, "a", BASE, [(RED, [0, 690, 120, 6]), (INK, [120, 690, 270, 6]), (RED, [0, 760, 390, 6]), (INK, [370, 700, 6, 60])])
    r, _ = rows(d, [item("bar", BASE["bar"][1], color=HEX_BLACK, alpha=.4)])
    eq(r["bar"]["color"]["how"], "눈으로 볼 것", "뒤가 한 색이 아니면 값으로 말하지 않는다")


@case("일배-사진-색-안-읽음")
def _(d):
    put(d, "a", BASE, k=1)
    r, _ = rows(d, [item("bar", BASE["bar"][1], color=HEX_GRAY)])
    eq((r["bar"]["color"]["how"], "3배" in r["bar"]["color"]["why"]), ("안 봄", True), "작은 사진에서는 색을 읽지 않는다")


@case("이름-여럿은-짝-없음")
def _(d):
    put(d, "a", BASE, names=[{"name": "more", "type": "Button", "value": "", "box": [16, y, 40, 40]} for y in (200, 280)])
    r, _ = rows(d, [item("more", [16, 200, 40, 40])])
    eq((r["more"]["pair"], "여럿" in r["more"]["why"]), ("짝을 못 지음", True), "고르지 않는다")


@case("앱에만-있음")
def _(d):
    put(d, "a", BASE)
    eq(sorted(rows(d, [item("title", BASE["title"][1])])[1]["app_only"]), ["bar", "icon", "row1", "row2", "row3"], "시안에 없는 것")


@case("안-봄-까닭")
def _(d):
    put(d, "a", BASE, names=[{"name": "row1", "type": "Group", "value": "", "box": [16, 200, 358, 60]}])
    r, _ = rows(d, [item("nope", [0, 0, 9, 9], "TEXT", HEX_BLACK, text="nope"), item("row1", [16, 200, 358, 60], paint="그림이나 겹친 색이다")])
    eq([c for x in r.values() for c in ("place", "text", "color", "shape") if x[c]["how"] == "안 봄" and not x[c]["why"]], [], "까닭 없는 '안 봄'")
    eq(r["row1"]["color"]["how"], "눈으로 볼 것", "한 색이 아닌 시안")


def main():
    if not Image:
        print("\n".join(f"UNRUN {n} Pillow 가 없다" for n in CASES))
        return 2
    bad = 0
    for name, fn in CASES.items():
        with tempfile.TemporaryDirectory(prefix="fz-compare-test.") as d:
            try:
                fn(os.path.realpath(d))
                print(f"OK {name}")
            except (AssertionError, KeyError, OSError, ValueError) as e:
                bad += 1
                print(f"FAIL {name} {type(e).__name__} {str(e)[:400]}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
