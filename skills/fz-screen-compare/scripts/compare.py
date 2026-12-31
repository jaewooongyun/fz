#!/usr/bin/env python3
# lint:no-root-anchor — 인자로 받은 사진과 목록만 읽는다
"""두 화면에서 다른 자리를 찾고, 시안의 값과 앱의 값을 항목마다 견준다. 판정은 하지 않는다.

  compare.py pair <이전 사진> <이후 사진> [--area x0,y0,x1,y1] [--mask x0,y0,x1,y1]… [--bars 위비율,아래비율] [--out 폴더]
  compare.py design <시안 레이어 JSON> <앱 사진> [--area …] [--out 폴더]

자리는 모두 화면의 점(pt)이고, 결과의 `box` 만 사진의 화소다. `at` 은 그림 도구의 표시에 그대로 붙인다. 사진 옆의 같은 이름 `.json` 이 요소 목록이다.
요소 목록이 둘 다 없으면 배율을 몰라 `at` 을 주지 않고, `--area` 와 `--mask` 도 화소로 읽는다.
시안 레이어 JSON 은 시안 보관함 도구의 `layers` 가 낸 것이다. 결과는 JSON 으로 내고, --out 을 주면 확대 그림이나 전수표도 쓴다.
종료 코드: 0 견줌 · 2 견줄 수 없음(조건이 다르다) · 3 쓰는 법이 틀림
"""
import argparse
import collections
import json
import os
import sys

try:
    from PIL import Image, ImageChops
except ImportError:
    Image = None

CELL, SMALL, NORMAL, FAINT, NEAR, CROPS = 12, 6, 24, 8, 0.5, 20
SAME, DIFF, LOOK, UNSEEN, NONE = "값으로 같음", "값으로 다름", "눈으로 볼 것", "안 봄", "해당 없음"


class Stop(Exception):
    pass


def boxarg(s):
    v = [float(x) for x in s.split(",")]
    if len(v) != 4 or v[0] >= v[2] or v[1] >= v[3]:
        raise argparse.ArgumentTypeError("x0,y0,x1,y1 꼴이다")
    return v


def number(v, over=-1e6):
    return type(v) in (int, float) and over < v < 1e6


def listing(photo):
    """사진 옆의 요소 목록. 파일이 없으면 None 이다. 있는데 뒤에서 쓰는 칸의 꼴이 틀리면 없는 것으로 치지 않고 어느 칸인지 알린다."""
    p = os.path.splitext(photo)[0] + ".json"
    if not os.path.exists(p):
        return None
    try:
        with open(p, encoding="utf-8") as f:
            d = json.load(f)
    except (OSError, ValueError) as e:
        raise Stop(f"요소 목록을 읽지 못했다({type(e).__name__}): {p}")

    def item(i):
        return (isinstance(i, dict) and isinstance(i.get("name"), str) and isinstance(i.get("type"), str) and isinstance(i.get("value") or "", str)
                and isinstance(i.get("box"), list) and [number(v) for v in i["box"]] == [True] * 4
                and ("raw" not in i or isinstance(i["raw"], list) and [isinstance(v, str) for v in i["raw"]] == [True] * 2))
    d = d if isinstance(d, dict) else {}
    sc = d.get("screen")
    fine = {"screen": isinstance(sc, dict) and number(sc.get("w"), 0) and number(sc.get("h"), 0) and number(sc.get("scale", 1), 0),
            **{k: d.get(k) is None or isinstance(d[k], dict) for k in ("conditions", "asked")},
            "items": isinstance(d.get("items"), list) and all(map(item, d["items"]))}
    bad = [k for k, ok in fine.items() if not ok]
    if bad:
        raise Stop(f"요소 목록의 {', '.join(bad)} 칸이 없거나 꼴이 틀렸다: {p}")
    return d


def picture(p):
    try:
        return Image.open(p).convert("RGB")
    except OSError as e:
        raise Stop(f"사진을 열지 못했다({type(e).__name__}): {p}")


def meets(a, b):
    return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]


def corners(b):
    return [b[0], b[1], b[0] + b[2], b[1] + b[3]]


# ── 사진 빼기 ────────────────────────────────────────────────────────────

def delta(a, b, masks):
    r, g, bl = ImageChops.difference(a, b).split()
    d = ImageChops.lighter(ImageChops.lighter(r, g), bl)
    for m in masks:
        d.paste(0, tuple(int(v) for v in m))
    return d


def regions(d, floor):
    """문턱을 넘은 화소를 덩어리로 묶는다. (덩어리들, 너무 작아 세지 않은 칸의 수)"""
    m = d.point(lambda v: 255 if v > floor else 0)
    s = m.reduce(CELL)
    w, h = s.size
    px = s.load()
    count = {(x, y): px[x, y] * CELL * CELL / 255 for y in range(h) for x in range(w) if px[x, y]}
    on, out = {k for k, v in count.items() if v >= SMALL}, []
    small = len(count) - len(on)
    while on:
        todo, xs, ys = [on.pop()], [], []
        while todo:
            x, y = todo.pop()
            xs.append(x)
            ys.append(y)
            for dx in (-2, -1, 0, 1, 2):
                for dy in (-2, -1, 0, 1, 2):
                    if (x + dx, y + dy) in on:
                        on.discard((x + dx, y + dy))
                        todo.append((x + dx, y + dy))
        b = (min(xs) * CELL, min(ys) * CELL, min((max(xs) + 1) * CELL, m.size[0]), min((max(ys) + 1) * CELL, m.size[1]))
        c = m.crop(b)
        t = c.getbbox()
        out.append({"box": [b[0] + t[0], b[1] + t[1], b[0] + t[2], b[1] + t[3]], "px": c.histogram()[255]})
    return sorted(out, key=lambda r: -r["px"]), small


def photos(a, b, masks):
    d = delta(a, b, masks)
    strong, s1 = regions(d, NORMAL)
    faint, _ = regions(d, FAINT)
    out = [{**r, "level": "보통"} for r in strong]
    for f in faint:   # 진한 차이를 품은 옅은 덩어리는, 진한 쪽이 그 일부일 때만 따로 알린다
        inside = sum(r["px"] for r in strong if meets(r["box"], f["box"]))
        if inside * 4 < f["px"]:
            out.append({**f, "level": "옅음"})
    n = a.size[0] * a.size[1]
    return out, s1, {"보통": round(sum(r["px"] for r in strong) / n * 100, 3), "옅음까지": round(sum(r["px"] for r in faint) / n * 100, 3)}


# ── 요소 목록 견주기 ─────────────────────────────────────────────────────

def moved(a, b, masks):
    """이름과 종류로 짝지어 자리 · 크기 · 값이 달라진 것. 사라진 자리에 같은 종류가 생겼으면 글자가 바뀐 것이다."""
    def table(d):
        t = collections.defaultdict(list)
        for i in d["items"]:
            if i["name"] and not any(meets(corners(i["box"]), m) for m in masks):
                t[(i["name"], i["type"])].append(i)
        return t
    A, B, out, gone, born = table(a), table(b), [], [], []
    for k in list(A) + [k for k in B if k not in A]:
        x, y = A.get(k, []), B.get(k, [])
        if len(x) == 1 and len(y) == 1:
            p, q = x[0], y[0]
            if any(abs(u - v) > NEAR for u, v in zip(p["box"][:2], q["box"][:2])):
                out.append(change(k[0], "옮김", p["box"], q["box"], q))
            if any(abs(u - v) > NEAR for u, v in zip(p["box"][2:], q["box"][2:])):
                out.append(change(k[0], "크기", p["box"], q["box"], q))
            if (p.get("value") or "") != (q.get("value") or ""):
                out.append(change(k[0], "값", p.get("value"), q.get("value"), q))
        elif sorted(i["box"] for i in x) != sorted(i["box"] for i in y):
            if x and y:
                out.append(change(k[0], "같은 이름이 여럿이라 짝을 못 지음", len(x), len(y)))
            else:
                gone += x
                born += y
    for p in gone:
        q = next((q for q in born if q["type"] == p["type"] and all(abs(u - v) <= 24 for u, v in zip(p["box"][:2], q["box"][:2]))), None)
        if q:
            born.remove(q)
        out.append(change(p["name"], "글자", p["name"], q["name"], q) if q else change(p["name"], "사라짐", p["box"], None, p))
    return out + [change(q["name"], "생김", None, q["box"], q) for q in born]


def change(name, what, before, after, item=None):
    """`at` 은 그림 도구의 표시에 그대로 붙이는 자리다(pt 로 왼쪽, 위, 오른쪽, 아래)."""
    return {"name": name, "what": what, "before": before, "after": after, **({"at": [round(v, 2) for v in corners(item["box"])]} if item else {})}


def together(ch):
    """여럿이 같은 만큼 움직였으면 한 줄로."""
    c = collections.Counter((round(m["after"][0] - m["before"][0], 1), round(m["after"][1] - m["before"][1], 1)) for m in ch if m["what"] == "옮김")
    return [{"by": list(k), "count": n} for k, n in c.most_common() if n >= 3]


READING = {(0, 0): "다른 곳을 찾지 못함. 색이나 재질이나 아이콘을 고친 작업이면 확대해서 본다", (1, 0): "색이나 재질이나 그림이거나 저절로 바뀌는 내용이다. 확대해서 가른다",
           (0, 1): "눈에 안 보이는 이름이나 자리가 바뀌었다", (1, 1): "목록으로 무엇이 몇 pt 움직였는지 먼저 적고 사진으로 확인한다"}


def pair(a):
    la, lb = listing(a.one), listing(a.two)
    out = {"result": "", "why": "", "regions": [], "moved": [], "notes": []}

    def cannot(why):
        out.update(result="견줄 수 없음", why=why)
        return out, 2
    if la and lb:
        for k, w in (("w", "폭"), ("h", "높이"), ("scale", "배율")):
            if la["screen"].get(k) != lb["screen"].get(k):
                return cannot(f"화면의 {w}이 다르다({la['screen'].get(k)} 와 {lb['screen'].get(k)}). 늘려 붙이지 않고 같은 조건으로 다시 찍는다")
        for k in ("방향", "접힘", "밝기 모드", "언어"):
            u, v = ((x.get("conditions") or {}).get(k) or "모름" for x in (la, lb))
            if "모름" not in (u, v) and u != v:
                return cannot(f"{k} 이 다르다({u} 와 {v}). 같은 조건으로 다시 찍는다")
        u, v = ({k: (x.get("asked") or {}).get(k) for k in ("화면", "상태")} for x in (la, lb))   # 찍을 목록으로 찍은 사진은 무엇을 부탁받았는지가 적혀 있다. 전과 후는 가는 길이 다를 수 있다
        if la.get("asked") and lb.get("asked") and u != v:
            return cannot(f"찍은 화면이나 상태가 다르다({' '.join(map(str, u.values()))} 와 {' '.join(map(str, v.values()))}). 같은 상태로 다시 찍는다")
    ims = [picture(a.one), picture(a.two)] if Image else None
    if ims and ims[0].size != ims[1].size:
        return cannot(f"사진의 크기가 다르다({ims[0].size} 와 {ims[1].size})")
    if not ims and not (la and lb):
        return cannot("그림 도구도 요소 목록도 없다")
    area, hidden = a.area, 0
    if ims:
        W, H = ims[0].size
        sc = (la or lb or {}).get("screen")
        k = sc.get("scale") or W / sc["w"] if sc else 1
        if sc and abs(sc["w"] * k - W) > 1:
            return cannot(f"사진의 폭 {W} 이 목록의 화면 {sc['w']:g}pt x {k:g} 배와 다르다. 같은 때의 짝이 아니다")
        if not sc:
            out["notes"].append("요소 목록이 없어 배율을 모른다. 자리는 화소(`box`)로만 주고, 받은 자리도 화소로 읽었다")
        top, bottom = a.bars
        masks = [(0, 0, W, H * top), (0, H - H * bottom, W, H)] + [[v * k for v in m] for m in a.mask]
        found, small, share = photos(*ims, masks)
        A = [v * k for v in area] if area else None
        for r in found:
            r["in_area"] = not A or meets(r["box"], A)
        found.sort(key=lambda r: (not r["in_area"], r["level"] != "보통", -r["px"]))
        for n, r in enumerate(found, 1):
            r.update({"n": n}, **({"at": [round(v / k, 2) for v in r["box"]]} if sc else {}))
        out.update(regions=found, share=share, small=small, outside=sum(not r["in_area"] for r in found))
        hidden = bool(A) and any(meets(A, m) for m in masks if m[3] > m[1])
        if a.out:
            crops(ims, found[:CROPS], a.out)
            if len(found) > CROPS:
                out["notes"].append(f"다른 곳이 {len(found)}곳이라 확대 그림은 앞의 {CROPS}곳만 그렸다")
    else:
        out["notes"].append("그림 도구(Pillow)가 없어 사진은 보지 못했다. 목록만 견줬다")
    if la and lb:
        out["moved"] = [m for m in moved(la, lb, a.mask) if not area or not isinstance(m["before"] or m["after"], list) or any(meets(corners(b), area) for b in (m["before"], m["after"]) if b)]
        out["together"] = together(out["moved"])
    else:
        out["notes"].append("요소 목록이 한쪽이라도 없어 사진만 견줬다. 몇 pt 움직였는지는 적지 않는다")
    here = [r for r in out["regions"] if r["in_area"]]
    seen = bool(here), bool(out["moved"])
    out["reading"] = READING[(int(seen[0]), int(seen[1]))] if ims and la and lb else ""
    if any(r["level"] == "보통" for r in here) or out["moved"]:
        out["result"] = "다름"
    elif here:
        out["result"] = "옅은 차이만"
    elif hidden or (area and out.get("small")):
        out.update(result="보지 못함", why="고친 자리가 가린 자리에 걸린다" if hidden else "너무 작아 세지 않은 조각이 있다. 확대해서 본다")
    elif not ims:
        out["result"] = "목록에서는 찾지 못함"
    else:
        out["result"] = "찾지 못함"
    out["masked"] = {"위아래": list(a.bars), "더한 자리": a.mask}
    return out, 0


def crops(ims, found, folder):
    """다른 자리마다 이전과 이후를 나란히 확대한다."""
    os.makedirs(folder, exist_ok=True)
    W, H = ims[0].size
    for r in found:
        x0, y0, x1, y1 = r["box"]
        p = max(24, (x1 - x0) // 4)
        b = (max(0, x0 - p), max(0, y0 - p), min(W, x1 + p), min(H, y1 + p))
        k = max(1, min(4, 700 // max(1, b[2] - b[0])))
        w, h = (b[2] - b[0]) * k, (b[3] - b[1]) * k
        o = Image.new("RGB", (w * 2 + 16, h), "white")
        for i, im in enumerate(ims):
            o.paste(im.crop(b).resize((w, h)), (i * (w + 16), 0))
        o.save(os.path.join(folder, f"diff-{r['n']}.png"))


# ── 시안의 값과 견주기 ───────────────────────────────────────────────────

def rgb(s):
    return tuple(int(s[i:i + 2], 16) for i in (1, 3, 5))


def hexa(c):
    return "#%02X%02X%02X" % tuple(c)


def middle(px):
    return tuple(sorted(p[i] for p in px)[len(px) // 2] for i in range(3))


def flat(px, c, near=14):
    return sum(max(abs(p[i] - c[i]) for i in range(3)) <= near for p in px) >= len(px) * .9


def ring(im, b, out=3):
    """상자 바로 바깥의 화소."""
    W, H = im.size
    x0, y0, x1, y1 = (int(v) for v in b)
    pts = [(x, y) for x in range(x0, x1, 3) for y in (y0 - out, y1 + out)] + [(x, y) for y in range(y0, y1, 3) for x in (x0 - out, x1 + out)]
    return [im.getpixel(p) for p in pts if 0 <= p[0] < W and 0 <= p[1] < H]


def color_cell(im, k, ref, app):
    """시안의 색(투명도가 있으면 뒤의 색과 섞은 값)과 사진에서 읽은 색."""
    if not ref["color"]:
        return cell(LOOK, ref["paint"]) if ref.get("paint") else cell(NONE)
    if im is None:
        return cell(UNSEEN, "그림 도구가 없다")
    if k < 3:
        return cell(UNSEEN, "3배 사진이 아니다")
    b = [min(max(int(v * k), 0), im.size[n % 2]) for n, v in enumerate(corners(app))]   # 화면 끝에 걸친 항목은 보이는 부분만 읽는다
    if b[0] >= b[2] or b[1] >= b[3]:
        return cell(UNSEEN, "사진 밖이다")
    c = im.crop(b)
    inner = list(c.getdata())
    if ref["type"] == "TEXT":
        edge = [c.getpixel((x, y)) for x in range(c.size[0]) for y in (0, c.size[1] - 1)]
        back = middle(edge)
        if not flat(edge, back):
            return cell(LOOK, "뒤가 한 색이 아니다")
        inner.sort(key=lambda p: -sum(abs(p[i] - back[i]) for i in range(3)))
        n = max(3, len(inner) // 200)
        got = tuple(round(sum(p[i] for p in inner[:n]) / n) for i in range(3))
        if max(abs(got[i] - back[i]) for i in range(3)) <= 14:
            return cell(UNSEEN, "글자와 뒤가 같은 색이라 읽지 못했다")
    else:
        got = middle(inner)
        around = ring(im, b)
        back = middle(around) if around else None
        if ref["alpha"] < 1 and (not back or not flat(around, back)):
            return cell(LOOK, "투명한데 뒤가 한 색이 아니다")
    want = rgb(ref["color"])
    if ref["alpha"] < 1:
        want = tuple(round(want[i] * ref["alpha"] + back[i] * (1 - ref["alpha"])) for i in range(3))
    same = max(abs(want[i] - got[i]) for i in range(3)) <= 12
    return {"how": SAME if same else DIFF, "ref": hexa(want), "app": hexa(got), "why": ""}


def cell(how, why=""):
    return {"how": how, "why": why}


def place_cell(ref, app, rs, sc):
    """자리와 크기. 시안과 앱의 화면 높이가 다르면 가까운 끝에서 잰다."""
    r, p = ref["box"], app["box"]
    low = r[1] + r[3] / 2 > rs["h"] / 2
    ry, ay = (rs["h"] - r[1] - r[3], sc["h"] - p[1] - p[3]) if low else (r[1], p[1])
    a = {"왼쪽": (r[0], p[0]), "아래까지" if low else "위": (ry, ay), "폭": (r[2], p[2]), "높이": (r[3], p[3])}
    if ref["type"] == "TEXT":   # 글자 상자의 폭은 글꼴에 따라 달라 보지 않는다. 가로 자리는 왼쪽 · 가운데 · 오른쪽 가운데 하나가 맞으면 같다
        if min(abs(r[0] - p[0]), abs(r[0] + r[2] / 2 - p[0] - p[2] / 2), abs(r[0] + r[2] - p[0] - p[2])) <= NEAR:
            a.pop("왼쪽")
        a.pop("폭")
    bad = {n: v for n, v in a.items() if abs(v[0] - v[1]) > NEAR}
    if not bad:
        return cell(SAME)
    return {"how": DIFF, "ref": " ".join(f"{n} {v[0]:g}" for n, v in bad.items()), "app": " ".join(f"{n} {v[1]:g}" for n, v in bad.items()), "why": ""}


def text_cell(ref, app):
    """짝을 지을 때는 대소문자를 보지 않으므로 여기서 원래 글자로 다시 본다."""
    if ref["type"] != "TEXT":
        return cell(NONE)
    want, got = ref.get("text") or ref["name"], app.get("raw") or [app["name"], app.get("value") or ""]
    near = next(g for g in got if g.strip().lower() == want.strip().lower())
    return cell(SAME) if want in got else {"how": DIFF, "ref": want, "app": near, "why": "앞뒤 빈칸이 다르다" if near.strip() == want.strip() else "대소문자가 다르다"}


def shape_cell(ref):
    if ref["type"] == "TEXT" or (ref["type"] in ("FRAME", "GROUP", "INSTANCE", "COMPONENT", "SECTION") and not (ref["color"] or ref.get("paint") or ref.get("effects") or ref.get("radius"))):
        return cell(NONE)
    return cell(LOOK, "모양과 재질은 확대해서 본다")


def design(a):
    try:
        with open(a.one, encoding="utf-8") as f:
            ref = json.load(f)
        rs, want = ref["screen"], ref["items"]
    except (OSError, ValueError, KeyError) as e:
        raise Stop(f"시안 레이어를 읽지 못했다({type(e).__name__}): {a.one}")
    app = listing(a.two)
    out = {"result": "", "why": "", "version": ref.get("version"), "screen": rs.get("name")}
    if not app:
        return {**out, "result": "견줄 수 없음", "why": "앱의 요소 목록이 없다. 확대해서 눈으로 보고 숫자는 적지 않는다"}, 2
    sc = app["screen"]
    if abs(rs["w"] - sc["w"]) > 1:
        return {**out, "result": "견줄 수 없음", "why": f"시안의 폭 {rs['w']:g} 과 앱의 폭 {sc['w']:g} 이 다르다. {rs['w']:g}pt 기기로 다시 찍는다"}, 2
    im = picture(a.two) if Image else None
    k = im.size[0] / sc["w"] if im else 0
    if a.area:
        want = [i for i in want if meets(corners(i["box"]), a.area)]
    names = collections.defaultdict(list)
    for i in app["items"]:
        for w in {i["name"], i.get("value") or ""} - {""}:
            names[w.strip().lower()].append(i)
    rows, used = [], set()
    twice = collections.Counter((i.get("text") or i["name"]).strip().lower() for i in want)
    for i in want:
        key = (i.get("text") or i["name"]).strip().lower()
        hit = [h for h in names.get(key, []) if not a.area or meets(corners(h["box"]), a.area)]
        r = {"id": i["id"], "name": i["name"], "type": i["type"], "text_ref": i.get("text")}
        if len(hit) == 1 and twice[key] == 1:
            used.add(id(hit[0]))
            r.update(pair="짝 있음", place=place_cell(i, hit[0], rs, sc), text=text_cell(i, hit[0]), color=color_cell(im, k, i, hit[0]["box"]))
        else:
            why = "같은 이름이 여럿이다" if hit else "앱에 같은 이름이 없다"
            r.update(pair="짝을 못 지음", why=why, place=cell(UNSEEN, why), text=cell(UNSEEN, why) if i["type"] == "TEXT" else cell(NONE), color=cell(UNSEEN, why) if i["color"] or i.get("paint") else cell(NONE))
        r["shape"] = shape_cell(i)
        rows.append(r)
    texts = [r for r in rows if r["type"] == "TEXT"]
    if len(texts) >= 3 and not any(r["pair"] == "짝 있음" for r in texts):
        return {**out, "result": "견줄 수 없음", "why": "시안의 글자가 앱에 하나도 없다. 다른 화면으로 보인다"}, 2
    only = [i["name"] for i in app["items"] if i["name"] and id(i) not in used and (not a.area or meets(corners(i["box"]), a.area))]
    n = {c: dict(collections.Counter(r[c]["how"] for r in rows)) for c in ("place", "text", "color", "shape")}
    out.update(result="견줌", rows=rows, app_only=only, counts=n, unpaired=sum(r["pair"] != "짝 있음" for r in rows))
    if a.out:
        os.makedirs(a.out, exist_ok=True)
        with open(os.path.join(a.out, "items.md"), "w", encoding="utf-8") as f:
            f.write(items_md(out))
    return out, 0


def items_md(o):
    def show(c):
        t = c["how"] + (f" ({c['ref']} / {c['app']})" if c.get("ref") else "") + (f" ({c['why']})" if c.get("why") else "")
        return t.replace("|", "\\|").replace("\n", " ")
    out = [f"# 시안 항목 전수표: {o['screen']} ({o['version'] or '판 모름'})", "", f"시안 항목 {len(o['rows'])}개, 짝을 못 지음 {o['unpaired']}, 앱에만 있음 {len(o['app_only'])}. 괄호 안은 시안 값과 앱 값이다.", "",
           "| 항목 | 짝 | 자리와 크기 | 글자 | 색 | 모양과 재질 |", "|---|---|---|---|---|---|"]
    out += ["| " + " | ".join([(r["text_ref"] or r["name"]).replace("|", "\\|").replace("\n", " "), r["pair"], *(show(r[c]) for c in ("place", "text", "color", "shape"))]) + " |" for r in o["rows"]]
    return "\n".join(out + ["", "앱에만 있음: " + (", ".join(o["app_only"]) or "없음"), ""])


def main(argv):
    p = argparse.ArgumentParser(usage=__doc__)
    sub = p.add_subparsers(dest="cmd", required=True, prog="compare.py")
    for n in ("pair", "design"):
        c = sub.add_parser(n)
        c.add_argument("one")
        c.add_argument("two")
        c.add_argument("--area", type=boxarg)
        c.add_argument("--out")
        if n == "pair":
            c.add_argument("--mask", type=boxarg, action="append", default=[])
            c.add_argument("--bars", type=lambda s: tuple(float(v) for v in s.split(",")), default=(.065, .02))
    try:
        a = p.parse_args(argv)
    except SystemExit as e:
        return 3 if e.code else 0
    try:
        out, code = pair(a) if a.cmd == "pair" else design(a)
    except Stop as e:
        out, code = {"result": "견줄 수 없음", "why": str(e)}, 2
    print(json.dumps(out, ensure_ascii=False, indent=1))
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
