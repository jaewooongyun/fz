"""시안 보관함의 시험. 시안은 지어낸 것이고, 기대값은 손으로 정했고, 소켓을 막아 망을 부르면 바로 끝나게 한다."""
import json
import os
import re
import subprocess
import sys
import tempfile

ROOT = os.path.realpath(os.path.join(os.path.dirname(__file__), "..", "..", "..", ".."))
TOOL = os.path.join(ROOT, "scripts", "design_store.py")
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import design_store as ds  # noqa: E402

BLOCK = "import socket\ndef no(*a, **k): raise SystemExit(77)\nsocket.socket = socket.create_connection = no\n"


def node(i, kind, name, box, kids=(), **k):
    return {"id": i, "type": kind, "name": name, "absoluteBoundingBox": dict(zip(("x", "y", "width", "height"), box)), "children": list(kids), **k}


def solid(r, g, b, a=1):
    return [{"type": "SOLID", "color": {"r": r, "g": g, "b": b, "a": 1}, "opacity": a}]


def demo(left=16, label="Cart", **extra):
    cart = node("1:1", "FRAME", "Cart / filled", (0, 0, 390, 844), [
        node("1:2", "TEXT", "title", (left, 60, 100, 24), characters=label, fills=solid(0, 0, 0)),
        node("1:3", "TEXT", "old title", (16, 90, 100, 24), characters="Hidden", visible=False),
        node("1:4", "GROUP", "off", (0, 0, 390, 100), [node("1:5", "TEXT", "in", (0, 0, 50, 20), characters="Inside")], visible=False),
        node("1:6", "RECTANGLE", "bar", (20, 760, 350, 60), fills=solid(0, 0, 0, .5), **extra)], fills=solid(1, 1, 1))
    page = node("0:1", "CANVAS", "Page", (0, 0, 9000, 9000), [
        node("1:9", "LINE", "divider", (0, -40, 5000, 4)), cart, node("2:1", "FRAME", "Cart / empty", (500, 0, 390, 844)), node("2:2", "FRAME", "Cart / wide", (1000, 0, 768, 1024))])
    return {"nodes": {"0:1": {"document": page}}}


def main():
    bad = 0
    with tempfile.TemporaryDirectory(prefix="fz-design-store.") as d:
        d = os.path.realpath(d)
        os.makedirs(f"{d}/block")
        with open(f"{d}/block/sitecustomize.py", "w") as f:
            f.write(BLOCK)

        def put(name, body):
            with open(f"{d}/{name}", "w", encoding="utf-8") as f:
                json.dump(body, f)
            return f"{d}/{name}"

        def tool(*a):
            r = subprocess.run([sys.executable, "-B", TOOL, *a], capture_output=True, text=True, timeout=30, env={**os.environ, "PYTHONPATH": f"{d}/block"})
            return r.returncode, r.stdout, r.stderr

        def ok(name, got, want):
            nonlocal bad
            bad += got != want
            print(f"OK {name}" if got == want else f"FAIL {name} {got!r} (바란 값 {want!r})")

        keep = lambda src, v: tool("save", src, "--store", f"{d}/store", "--file", "demo", "--version", v)[0]
        assert keep(put("a.json", demo()), "v1") == 0 and keep(put("b.json", demo(20, "Basket", opacity=.5)), "v2") == 0
        one, two = f"{d}/store/demo/v1", f"{d}/store/demo/v2"

        ok("화면-하나-찾기", (tool("find", one, "cart", "empty")[:2], tool("find", one, "cart", "--width", "768")[1].split("\t")[0]), ((0, "2:1\tCart / empty\t390x844\n"), "2:2"))
        L = json.loads(tool("layers", one, "1:1")[1])
        ok("숨긴-레이어", ([i["text"] for i in L["items"] if i["text"]], L["hidden"], [(i["box"], i["color"], i["alpha"]) for i in L["items"] if i["name"] == "bar"]), (["Cart"], 3, [([20, 760, 350, 60], "#" + "00" * 3, .5)]))
        rc, out, _ = tool("find", one, "--node", "1-9")
        ok("구분선-링크", (rc, "화면이 아니다" in out, out.split("\n")[1].split("\t")[1]), (1, True, "Cart / filled"))
        rc, out, _ = tool("find", one, "--node", "1-2")
        ok("화면-안의-링크", (rc, "그 안의" in out, out.strip().split("\n")[-1].split("\t")[0]), (1, True, "1:1"))
        ok("화면-링크", tool("find", one, "--node", "2-1")[:2], (0, "2:1\tCart / empty\t390x844\n"))
        ok("없는-번호", tool("find", one, "--node", "9-9")[:2], (1, "그 번호가 저장본에 없다\n"))
        two_fills = demo()
        two_fills["nodes"]["0:1"]["document"]["children"][1]["children"][3]["fills"] = solid(0, 0, 0) + solid(1, 0, 0)
        bar = next(i for i in ds.layers(ds.one([two_fills["nodes"]["0:1"]["document"]], "1:1"))["items"] if i["name"] == "bar")
        ok("겹친-색과-칠-없음", (bar["color"], bar["paint"], ds.paint({"fills": []})), (None, "그림이나 겹친 색이다", (None, None, None)))
        ok("못-쓰는-입력", [tool("layers", one, "Cart")[0], tool("save", put("empty.json", {"nodes": {}}), "--store", f"{d}/store", "--file", "demo", "--version", "v4")[0],
                       *(tool("save", f"{d}/a.json", "--store", f"{d}/store/in", "--file", n, "--version", v)[0] for n, v in (("..", "v"), ("demo", ".."), ("a/b", "v"), ("demo", "a/b")))], [2] * 6)
        rc, out, _ = tool("find", one, "cart")
        ok("이름-여럿", (rc, out.count("\t390x844") + out.count("\t768x1024")), (1, 3))
        ok("판-견주기", sorted(x.split("\t")[0] + " " + x.split("\t")[1] for x in tool("changes", one, two, "1:1")[1].strip().split("\n")), ["글자 title", "자리와 크기 title", "투명도 bar"])
        dark = demo()
        dark["nodes"]["0:1"]["document"]["children"][1]["fills"] = solid(0, 0, 0)
        ok("바탕만-바뀜", tool("changes", one, put("dark.json", dark), "1:1")[1], "바탕\tCart / filled\t#FFFFFF 에서 " + "#" + "00" * 3 + "\n")
        def screen_with(name, **k):
            s = demo()
            s["nodes"]["0:1"]["document"]["children"][1].update(k)
            return put(name, s)
        fade = lambda x, end: [{"type": "GRADIENT_LINEAR", "gradientStops": [{"position": 0, "color": {"r": 0, "g": 0, "b": 0, "a": 1}}, {"position": 1, "color": {"r": end, "g": 0, "b": 0, "a": 1}}]}]
        what = lambda a, b: [x.split("\t")[0] for x in tool("changes", a, b, "1:1")[1].strip().split("\n")]
        ok("화면-자신의-값", [what(one, screen_with("fa.json", fills=solid(1, 1, 1, .5))), what(one, screen_with("ro.json", cornerRadius=20)), what(one, screen_with("sh.json", effects=[{"type": "DROP_SHADOW", "radius": 4}])),
                       what(screen_with("g1.json", fills=fade(0, .2)), screen_with("g2.json", fills=fade(0, .9)))], [["투명도"], ["모서리"], ["그림자와 흐림"], ["칠과 효과의 자세한 값"]])
        ok("화면-전체의-투명도", what(one, screen_with("op.json", opacity=.5)), ["투명도"] * 3)
        ok("적힌-기본값", [what(one, screen_with("o1.json", opacity=1)), what(screen_with("n1.json", fills=[]), screen_with("n2.json", fills=[], opacity=.5))], [["바뀐 것을 찾지 못했다. 그림과 겹친 색은 견주지 않는다"], ["칠과 효과의 자세한 값", "투명도", "투명도"]])
        ok("그림자의-크기만-바뀜", what(put("s1.json", demo(effects=[{"type": "DROP_SHADOW", "radius": 4}])), put("s2.json", demo(effects=[{"type": "DROP_SHADOW", "radius": 9}]))), ["칠과 효과의 자세한 값"])
        round_ = demo(cornerRadius=8)
        ok("모서리만-바뀜", tool("changes", one, put("round.json", round_), "1:1")[1].split("\t")[:2], ["모서리", "bar"])
        board = {"nodes": {"5:0": {"document": node("5:0", "FRAME", "Board", (0, 0, 800, 900), [node("5:1", "FRAME", "Cart / inside", (0, 0, 390, 740), [node("5:2", "TEXT", "t", (0, 0, 50, 20), characters="Cart")])])}}}
        b = put("board.json", board)
        ok("틀-안의-화면", (tool("find", b, "--node", "5-1")[0], tool("layers", b, "5-1")[0]), (0, 0))
        ok("못-쓰는-깃발과-자리", (tool("find", one, "--nope")[0], tool("save", put("c.json", demo()), "--store", "/dev/null/x", "--file", "demo", "--version", "v9")[0]), (3, 2))
        ok("명령에-안-맞는-깃발", [tool(*x)[0] for x in (("find", one, "--latest"), ("layers", one, "1:1", "--width", "3"), ("state", one, "--latest", "--asked"), ("state",), ())], [3] * 5)
        said = [tool("state", one, *a)[1].strip() for a in ((), ("--latest",), ("--asked",), ("--failed", "한도"))]
        ok("확인-못한-판", ["모릅니다" in said[0], said[1], said[2], "읽지 못함(한도)" in said[3] and "모릅니다" in said[3]], [True, "v1 판(최신)", "v1 판(말씀하신 판)", True])
        ok("망-안-부름", (bool(re.search(r"\b(urllib|http|requests|socket|curl|subprocess)\b", re.sub(r'"""[\s\S]*?"""', "", open(TOOL, encoding="utf-8").read()))), tool("find", one, "empty")[0]), (False, 0))
        real = ds.screens
        try:
            ds.screens = lambda r: (_ for _ in ()).throw(OSError("disk full"))
            ds.save(f"{d}/a.json", f"{d}/store", "demo", "v3")
            cut = "저장됐다"
        except OSError:
            cut = sorted(os.listdir(f"{d}/store/demo"))
        finally:
            ds.screens = real
        ok("쓰다-끊김", (cut, keep(f"{d}/a.json", "v1")), (["v1", "v2"], 2))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
