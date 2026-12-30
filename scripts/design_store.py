#!/usr/bin/env python3
# lint:no-root-anchor — 인자로 받은 저장본만 읽고 쓴다
"""받아 둔 시안에서 화면과 값을 찾는다. 네트워크는 쓰지 않는다 — 받는 일은 부르는 쪽이 하고 여기에는 받은 파일을 준다.

  design_store.py save <받은 JSON> --store <폴더> --file <시안 이름> --version <수정 시각>
  design_store.py find <저장본> [낱말 …] [--width 폭] [--node 번호]     화면을 찾는다: 번호 · 이름 · 폭x높이(탭으로 나눔)
  design_store.py layers <저장본> <화면 번호나 이름>                   보이는 항목의 자리 · 글자 · 색(JSON)
  design_store.py changes <옛 저장본> <새 저장본> <화면 번호>            그 화면 안에서 바뀐 것
  design_store.py state <저장본> [--latest | --asked | --failed <까닭>]  결과 글에 적을 말

저장본은 <폴더>/<시안 이름>/<수정 시각>/ 이다. 종료 코드: 0 찾음 · 1 하나로 못 고름(후보를 보인다) · 2 읽지 못함 · 3 쓰는 법이 틀림
"""
import argparse
import json
import os
import re
import shutil
import sys
import tempfile


class Bad(Exception):
    pass


def load(p):
    f = os.path.join(p, "nodes.json") if os.path.isdir(p) else p
    try:
        with open(f, encoding="utf-8") as h:
            d = json.load(h)
    except (OSError, ValueError) as e:
        raise Bad(f"저장본을 읽지 못했다({type(e).__name__}): {f}")
    roots = [n["document"] for n in d["nodes"].values() if n] if isinstance(d.get("nodes"), dict) else [d["document"]] if "document" in d else []
    if not roots:
        raise Bad("시안의 노드가 없는 파일이다")
    return roots


def walk(n, up=()):
    yield n, up
    for c in n.get("children") or []:
        yield from walk(c, (*up, n))


def box(n):
    b = n.get("absoluteBoundingBox")
    return [b["x"], b["y"], b["width"], b["height"]] if b else None


def is_screen(n):
    """기기 크기의 틀. 구분선 · 조각 · 여러 화면을 묶은 판을 거른다."""
    b = box(n)
    return n.get("type") in ("FRAME", "COMPONENT", "INSTANCE") and bool(b) and 280 <= b[2] <= 1400 and 480 <= b[3] <= 1400


def screens(roots):
    out, seen = [], set()
    for r in roots:
        for n, up in walk(r):
            if is_screen(n) and n["id"] not in seen and not any(is_screen(u) for u in up) and not any(u.get("visible") is False for u in (*up, n)):
                seen.add(n["id"])
                out.append(n)
    return out


def line(n):
    b = box(n)
    return f"{n['id']}\t{n['name']}\t{b[2]:g}x{b[3]:g}"


def find(roots, words, width=None, node=None):
    """(코드, 화면들, 알릴 말)"""
    all_ = screens(roots)
    if node:
        node = node.replace("-", ":")
        hit = next(((n, up) for r in roots for n, up in walk(r) if n["id"] == node), None)
        if not hit:
            return 1, [], "그 번호가 저장본에 없다"
        n, up = hit
        if is_screen(n):
            return 0, [n], ""
        holder = next((u for u in reversed(up) if is_screen(u)), None)
        if holder:
            return 1, [holder], f"받은 번호는 화면이 아니라 그 안의 \"{n['name']}\" 이다. 감싼 화면:"
        b = box(n)
        near = sorted(all_, key=lambda s: gap(box(s), b))[:5] if b else all_[:5]
        return 1, near, f"받은 번호는 화면이 아니다(\"{n['name']}\"" + (f", {b[2]:g}x{b[3]:g}" if b else "") + "). 가까운 화면:"
    low = [w.lower() for w in words]
    c = [n for n in all_ if all(w in n["name"].lower() for w in low) and (not width or abs(box(n)[2] - width) <= 1)]
    return (0 if len(c) == 1 else 1), c, "" if len(c) == 1 else ("맞는 화면이 없다" if not c else f"화면이 {len(c)}개다. 고른다:")


def gap(a, b):
    dx = max(a[0] - b[0] - b[2], b[0] - a[0] - a[2], 0)
    dy = max(a[1] - b[1] - b[3], b[1] - a[1] - a[3], 0)
    return dx + dy


def paint(n):
    """(색, 투명도, 색을 하나로 말할 수 없는 까닭). 색이 없으면 None."""
    f = [p for p in n.get("fills") or [] if p.get("visible", True) and p.get("opacity", 1) > 0]
    if not f:
        return None, None, None
    if len(f) > 1 or f[0].get("type") != "SOLID":
        return None, None, "그림이나 겹친 색이다"
    c = f[0]["color"]
    return "#%02X%02X%02X" % tuple(round(c[k] * 255) for k in "rgb"), round(c.get("a", 1) * f[0].get("opacity", 1), 3), None


def look(n, a=1):
    """칠과 모서리와 효과. 화면 자신과 그 안의 항목을 같은 눈으로 본다."""
    color, al, why = paint(n)
    it = {"color": color, "alpha": round(al * a, 3) if al is not None else None}
    if why:
        it["paint"] = why
    if n.get("cornerRadius"):
        it["radius"] = n["cornerRadius"]
    if n.get("effects"):
        it["effects"] = [e["type"] for e in n["effects"] if e.get("visible", True)]
    return it


def layers(screen):
    """화면 안에서 보이는 항목. 숨긴 것과 그 안의 것, 화면 밖의 것은 뺀다."""
    B, items, hidden = box(screen), [], 0

    def go(n, alpha):
        nonlocal hidden
        a = alpha * n.get("opacity", 1)
        if n.get("visible") is False or a == 0:
            hidden += sum(1 for _ in walk(n))
            return
        b = box(n)
        if b and n is not screen:
            x, y = b[0] - B[0], b[1] - B[1]
            if x < B[2] and y < B[3] and x + b[2] > 0 and y + b[3] > 0:
                it = {"id": n["id"], "name": n["name"], "type": n["type"], "text": n.get("characters"), "box": [round(v, 2) for v in (x, y, b[2], b[3])], **look(n, a)}
                if n.get("style"):
                    it["font"] = {k: n["style"][k] for k in ("fontSize", "fontWeight", "lineHeightPx") if k in n["style"]}
                items.append(it)
        for c in n.get("children") or []:
            go(c, a)
    go(screen, 1)
    return {"screen": {"id": screen["id"], "name": screen["name"], "w": B[2], "h": B[3]}, "background": paint(screen)[0], "hidden": hidden, "items": items}


def one(roots, key):
    s = [n for r in roots for n, _ in walk(r) if n["id"] == key.replace("-", ":") and is_screen(n)][:1] or [n for n in screens(roots) if n["name"] == key]   # 번호를 짚었으면 다른 틀 안의 화면도 된다
    if len(s) != 1:
        raise Bad(f"화면이 {len(s)}개 걸린다: {key}")
    return s[0]


def save(src, store, name, version):
    if not all(re.fullmatch(r"[^/\\\0]+", v) and v not in (".", "..") for v in (name, version)):
        raise Bad("시안 이름과 수정 시각에 폴더 글자를 넣지 않는다")
    roots = load(src)
    final = os.path.join(store, name, version)
    if os.path.exists(final):
        raise Bad(f"이미 저장돼 있다: {final}")
    os.makedirs(os.path.dirname(final), exist_ok=True)
    tmp = tempfile.mkdtemp(prefix=".saving.", dir=os.path.dirname(final))  # 다 쓴 뒤 이름을 바꾼다. 쓰다 끊긴 것은 저장본으로 읽히지 않는다
    try:
        shutil.copyfile(src, os.path.join(tmp, "nodes.json"))
        s = screens(roots)
        with open(os.path.join(tmp, "frames.tsv"), "w", encoding="utf-8") as f:
            f.write("".join(line(n) + "\n" for n in s))
        os.chmod(tmp, 0o755)
        os.rename(tmp, final)
    except OSError:
        shutil.rmtree(tmp, ignore_errors=True)
        raise
    return final, len(s)


def changes(a, b):
    """같은 화면의 두 판에서 바뀐 것. 번호로 짝짓는다."""
    A, B = ({i["id"]: i for i in layers(x)["items"]} for x in (a, b))
    out = [f"화면 크기\t{b['name']}\t{box(a)[2:]} 에서 {box(b)[2:]}"] if box(a)[2:] != box(b)[2:] else []
    out += [f"생김\t{B[k]['name']}\t{B[k]['box']}" for k in B if k not in A] + [f"사라짐\t{A[k]['name']}\t{A[k]['box']}" for k in A if k not in B]
    raw = [{n["id"]: {f: n.get(f, 1 if f == "opacity" else None) for f in ("opacity", "fills", "strokes", "strokeWeight", "effects", "cornerRadius", "rectangleCornerRadii")} for n, _ in walk(x)} for x in (a, b)]
    A[a["id"]], B[a["id"]] = {"name": a["name"], **look(a, a.get("opacity", 1))}, {"name": b["name"], **look(b, b.get("opacity", 1))}
    raw[1].setdefault(a["id"], raw[1][b["id"]])
    for k in A.keys() & B.keys():
        was = len(out)
        for f, w in (("box", "자리와 크기"), ("text", "글자"), ("color", "바탕" if k == a["id"] else "색"), ("alpha", "투명도"), ("font", "글꼴"), ("radius", "모서리"), ("effects", "그림자와 흐림"), ("paint", "칠")):
            if A[k].get(f) != B[k].get(f):
                out.append(f"{w}\t{A[k]['name']}\t{A[k].get(f)} 에서 {B[k].get(f)}")
        if len(out) == was and raw[0][k] != raw[1][k]:   # 겹친 색, 번짐의 색, 그림자의 크기처럼 한마디로 못 적는 것
            out.append(f"칠과 효과의 자세한 값\t{A[k]['name']}\t달라졌다. 그림으로 본다")
    return sorted(out)


def state(p, latest, asked, failed):
    v = os.path.basename(os.path.normpath(p))
    if failed:
        return f"시안을 읽지 못함({failed}). 저장본 {v} 판과 견줬습니다. 그 뒤에 바뀌었는지는 모릅니다" if os.path.isdir(p) else f"시안을 읽지 못함({failed})"
    return f"{v} 판(최신)" if latest else f"{v} 판(말씀하신 판)" if asked else f"{v} 판. 그 뒤에 바뀌었는지는 모릅니다"


def main(argv):
    p = argparse.ArgumentParser(usage=__doc__)
    sub = p.add_subparsers(dest="cmd", required=True, prog="design_store.py")
    c = {n: sub.add_parser(n) for n in ("save", "find", "layers", "changes", "state")}
    for n in c:
        c[n].add_argument("at")
    for k in ("--store", "--file", "--version"):
        c["save"].add_argument(k, required=True)
    c["find"].add_argument("words", nargs="*")
    c["find"].add_argument("--width", type=float)
    c["find"].add_argument("--node")
    c["layers"].add_argument("screen")
    c["changes"].add_argument("new")
    c["changes"].add_argument("screen")
    how = c["state"].add_mutually_exclusive_group()
    how.add_argument("--latest", action="store_true")
    how.add_argument("--asked", action="store_true")
    how.add_argument("--failed")
    try:
        a = p.parse_args(argv)
    except SystemExit as e:
        return 3 if e.code else 0
    if a.cmd == "save":
        d, n = save(a.at, a.store, a.file, a.version)
        print(f"{d}\t화면 {n}개")
    elif a.cmd == "find":
        code, hit, note = find(load(a.at), a.words, a.width, a.node)
        if note:
            print(note)
        for n in hit:
            print(line(n))
        return code
    elif a.cmd == "layers":
        out = layers(one(load(a.at), a.screen))
        out["version"] = os.path.basename(os.path.normpath(a.at)) if os.path.isdir(a.at) else None
        print(json.dumps(out, ensure_ascii=False, indent=1))
    elif a.cmd == "changes":
        print("\n".join(changes(one(load(a.at), a.screen), one(load(a.new), a.screen))) or "바뀐 것을 찾지 못했다. 그림과 겹친 색은 견주지 않는다")
    else:
        print(state(a.at, a.latest, a.asked, a.failed))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except (Bad, OSError) as e:
        print(e, file=sys.stderr)
        sys.exit(2)
