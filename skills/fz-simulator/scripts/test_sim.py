#!/usr/bin/env python3
"""시뮬 조작 도구의 시험. 진짜 시뮬 대신 화면 이름표를 가진 가짜를 세우고 누른 자리와 답을 본다. 기대값은 손으로 정했다.

  test_sim.py commands|list      사례마다 `OK <이름>` 또는 `FAIL <이름> <까닭>` 한 줄 · 실패가 있으면 1
"""
import concurrent.futures
import json
import os
import re
import stat
import struct
import subprocess
import sys
import tempfile
import time
import types

HERE = os.path.dirname(os.path.realpath(__file__))
TOOL = os.path.join(HERE, "sim.py")

FAKE = r'''
import json, os, signal, struct, sys, time, zlib
D, tool, a = os.environ["FAKE_SIM"], sys.argv[1], sys.argv[2:]
def log(who): open(f"{D}/{who}.calls", "a").write(tool + " " + " ".join(a) + "\n")
def load(u): return json.load(open(f"{D}/{u}.json"))
def save(u, w):
    json.dump(w, open(f"{D}/{u}.new", "w")); os.replace(f"{D}/{u}.new", f"{D}/{u}.json")
def png(p, words="", m=0): open(p, "wb").write(b"\x89PNG\r\n\x1a\n" + b"\0\0\0\rIHDR" + struct.pack(">II", 1200, 2400) + b"\0" * 9 + b"MOVE" + bytes([m]) + b"WORDS" + words.encode())
def bmp(p, m):
    body = bytearray(64 * 40 * 4); body[(20 * 64 + 2) * 4] = body[(20 * 64 + 60) * 4] = m % 256
    open(p, "wb").write(b"BM" + b"\0" * 8 + struct.pack("<I", 54) + b"\0" * 4 + struct.pack("<iiHH", 64, -40, 1, 32) + b"\0" * 24 + bytes(body))
if tool == "ocr": print(open(a[0], "rb").read().split(b"WORDS")[1].decode()); sys.exit(0)
if tool == "sips": m, words = open(a[3], "rb").read().split(b"MOVE")[1].split(b"WORDS"); bmp(a[-1], m[0] + zlib.crc32(words) % 200); sys.exit(0)   # 그림이 다르면 화소도 다르다
if tool == "ps": p = f"{D}/{a[1]}.args"; print(open(p).read() if os.path.exists(p) else ""); sys.exit(0)
if tool == "xcode-select": print(D + "/dev/x"); sys.exit(0)
if tool == "pgrep": sys.exit(0 if os.path.exists(D + "/window") else 1)
if tool == "open": sys.exit(0)
if a[0] == "--sdk": sys.exit(1)
if tool == "axe":
    if a[0] == "--output": a = a[2:]
    u = a[a.index("--udid") + 1]; log(u); w = load(u); s = w["screens"][w["now"]]; free = not w.get("stuck"); opt = lambda k: float(a[a.index(k) + 1])
    def goto(n): w["now"] = n; save(u, w)
    def tapped(x, y):
        for (l, t, r, b), to in s.get("tap", []):
            if l <= x <= r and t <= y <= b:
                if to == "죽음": w["alive"] = False; save(u, w)
                else: goto(to)
                return
    if a[0] == w.get("fail"): sys.exit(1)
    if a[0] == "describe-ui":
        if w.get("broken"): sys.exit(1)
        pid = w.get("launches", 0)
        if w.get("lag"): w["lag"] -= 1; pid -= 1; s = w["screens"][w["old"]]; save(u, w)
        root = {"type": "Application", "pid": 1 if s.get("app") == " " else 100 + pid, "AXLabel": s.get("app", "App"), "frame": {"x": 0, "y": 0, "width": w.get("size", [400, 800])[0], "height": w.get("size", [400, 800])[1]}}
        if "--point" in a:
            if w.get("point"): print(w["point"], file=sys.stderr); sys.exit(1)
            x, y = map(float, a[a.index("--point") + 1].split(",")); f = lambda i: i["frame"]
            print(json.dumps(next((i["inner"] for i in s["items"] if "inner" in i and f(i)["x"] <= x <= f(i)["x"] + f(i)["width"] and f(i)["y"] <= y <= f(i)["y"] + f(i)["height"]), root))); sys.exit(0)
        print(json.dumps([{**root, "children": [{k: v for k, v in i.items() if k != "inner"} for i in s["items"]]}]))
    elif a[0] in ("touch", "tap"): tapped(opt("-x"), opt("-y"))
    elif a[0] == "swipe":
        way = "down" if opt("--start-y") > opt("--end-y") else "up"
        if way in s: goto(s[way])
    elif a[0] in ("drag", "gesture") and a[0] in s: goto(s[a[0]])
    elif a[0] == "slider" and free:
        for i in s["items"]:
            if i["AXLabel"] == a[2]: i["AXValue"] = str(opt("--value") / 100)
        save(u, w)
    elif a[0] == "hinge" and free: w["fold"] = a[2] == "0"; save(u, w)
    elif a[0] == "rotate" and free: w["wide"] = a[1] == "right"; save(u, w)
    elif a[0] == "displays" and w.get("dark"): print("{}")
    elif a[0] == "displays":
        wide = w.get("wide", False); x, y = (300, 600) if w.get("fold") else (400, 800)
        print(json.dumps({"data": {"result": {"activeScreen": {"role": "outer" if w.get("fold") else "inner", "orientation": "landscape" if wide else "portrait", "width": max(x, y) if wide else x, "height": x if wide else y}}}}))
    elif a[:2] == ["settings", "set"] and free: w["motion"] = a[3]; save(u, w)
    elif a[:2] == ["settings", "show"]: print("reduce-motion: " + w.get("motion", "off"))
    elif a[0] == "button" and free:
        if w.get("frail"): w["alive"] = False
        goto("홈화면")
    elif a[0] == "type":
        for i in s["items"][w["only"]:w["only"] + 1] if "only" in w else s["items"]:
            if "Text" in i["type"] and i["type"] != "StaticText" and w.get("cursor") in (None, i["AXLabel"], i["AXValue"]): i["AXValue"] = w.get("typed", {}).get(a[1], a[1])
        if w.get("flip"): s["items"].reverse()
        save(u, w)
    sys.exit(0)
if a[:3] == ["simctl", "list", "devices"]:
    ds = [{"name": load(f[:-5]).get("called", f[:-5]), "udid": f[:-5], "state": load(f[:-5]).get("state") or ("Shutdown" if load(f[:-5]).get("off") else "Booted"), "isAvailable": True, "deviceTypeIdentifier": "x." + load(f[:-5]).get("kind", "iPhone-17")} for f in sorted(os.listdir(D)) if f.endswith(".json")]
    print(json.dumps({"devices": {"com.example.SimRuntime." + r: [d for d in ds if load(d["udid"]).get("rt", "iOS-27-2") == r] for r in ("iOS-27-2", "watchOS-27-0")}})); sys.exit(0)
if a[0] == "devicectl":
    u = a[a.index("-d") + 1]; log(u); w = load(u)
    if "set" in a:
        if not w.get("stuck"): w["orient"] = a[-1]; save(u, w)
    else: print(json.dumps({"result": {"deviceOrientationNonFlat": w.get("orient", "portrait"), "displays": [{"name": "밖", "active": w.get("fold", False)}, {"name": "안", "active": not w.get("fold")}]}}))
    sys.exit(0)
verb, rest = a[1], a[2:]
if verb == "create":
    if rest[1] == "없는 기기": sys.exit("Invalid device type")
    save(rest[0], {"now": "처음", "screens": {"처음": {"items": []}}}); print(rest[0]); sys.exit(0)
u = rest[0]; log(u); w = load(u); free = not w.get("stuck"); s = w["screens"][w["now"]]
if w.get("fail") and w["fail"] in a: sys.exit(1)
if w.get("once") and w["once"] in a: del w["once"]; save(u, w); sys.exit(1)
if verb == "privacy": w["alive"] = bool(w.get("tough")); save(u, w); sys.exit(0)   # iOS 는 권한이 바뀐 앱을 끈다
if verb == "spawn" and "notifyutil" in a:
    if "-s" in a and free: w["slowmo"] = a[-1]; save(u, w)
    if "-g" in a: print(a[-1], w.get("slowmo", "0"))
elif verb == "spawn" and "defaults" in a:
    kept = w.setdefault("kept", {})
    types = w.setdefault("types", {})
    if "-bool" in a and a[-1] not in ("true", "false", "yes", "no"): sys.exit(255)
    if "-bool" in a: a[-1] = "1" if a[-1] in ("true", "yes") else "0"
    if "write" in a and free: k = a[a.index("write") + 2]; kept[k] = a[-1]; types[k] = {"-bool": "boolean", "-int": "integer", "-float": "float"}.get(a[-2], "string"); save(u, w)
    if "read" in a: print(kept[a[-1]]) if a[-1] in kept else sys.exit(1)
    if "read-type" in a: print("Type is " + types[a[-1]]) if a[-1] in kept else sys.exit(1)
elif verb == "status_bar":
    if rest[1] == "list": print("Current Status Bar Overrides:\n=====" + ("\nTime: " + w["bar"] + "\u202f" if w.get("bar") else ""))
    elif free: w["bar"] = "9:41" if rest[1] == "override" else ""; save(u, w)
elif verb in ("openurl", "push") and verb in s: w["now"] = s[verb]; save(u, w)
elif verb == "spawn" and "launchctl" in a:
    if w.get("alive", True): print("1\t0\tUIKitApplication:com.example.app[1][rb]")
elif verb == "launch":
    n = w["launches"] = w.get("launches", 0) + 1
    w["old"], w["lag"] = w["now"], w.get("late", 0); print(f"{rest[1]}: {100 + n}"); open(f"{D}/{100 + n}.args", "w").write(" ".join(rest[1:]))
    order = w.get("start", ["처음"]); w["now"] = order[min(n, len(order)) - 1]; w["alive"] = not w.get("crash"); save(u, w)
elif verb == "terminate":
    if free: w["alive"] = False; save(u, w)
elif verb == "get_app_container":
    if not w.get("app"): sys.exit(1)
    print(w["app"])
elif verb == "ui":
    if len(rest) == 3:
        if not w.get("stuck"): w.setdefault("ui", {})[rest[1]] = rest[2]; save(u, w)
    else: print(w.get("ui", {}).get(rest[1], "light"))
elif verb == "spawn" and "log" in a: time.sleep(w.get("slow", 0)); print("one\ntwo")
elif verb == "io" and "recordVideo" in a:
    began = time.time()
    def stop(*_):
        sec = w.get("video", time.time() - began)
        open(a[-1], "wb").write(b"x" * 200 if sec == "안 닫힘" else b"\0\0\0\x6cmvhd" + b"\0" * 12 + struct.pack(">II", 1000, int(sec * 1000)) + b"\0" * 80); sys.exit(0)
    signal.signal(signal.SIGINT, stop); sys.stderr.write("Recording started\n"); sys.stderr.flush()
    while True: time.sleep(0.05)
elif verb == "io" and "--type=bmp" in a:
    n = w["frames"] = w.get("frames", 0) + 1; save(u, w)
    bmp(a[-1], n % 50 + 1 if w.get("moving") else 0)
elif verb == "io":
    if w.get("pops") and w.get("frames", 0) + 1 >= w.get("popat", 1): goto_ = w.pop("pops"); w["now"] = goto_; save(u, w); s = w["screens"][goto_]
    n = w["frames"] = w.get("frames", 0) + 1; save(u, w)
    png(a[-1], "번쩍" if w.get("flash") == n else s.get("words", ""), n % 50 + 1 if w.get("moving") else 0)
'''


def el(name, box, kind="Button", value=None, on=True):
    return {"type": kind, "AXLabel": name, "AXValue": value, "enabled": on, "frame": dict(zip(("x", "y", "width", "height"), box)), "children": []}


TEXT = lambda name, y=0: el(name, (0, y, 400, 40), "StaticText")
OPEN = el("열기", (100, 700, 100, 60))
OPEN_AT = [100, 700, 200, 760]
BOARD = lambda top, keys: {**el(None, (0, top, 400, 800 - top), "Group"), "AXUniqueId": "inputView", "children": keys}   # 26.4 와 27.2 에서 잰 꼴이다. 자판의 글쇠는 모두 이 묶음 안에 있다
KEYS = [BOARD(560, [el(c, (n * 40, 580, 40, 40)) for n, c in enumerate("ㅂㅈㄷㄱㅅㅛㅕㅑㅐㅔ")] + [el("삭제", (360, 700, 40, 40)), el(" ", (100, 740, 200, 40))])]   # 스페이스의 이름은 빈칸 하나다
HOME = {"items": [TEXT("홈"), OPEN], "tap": [[OPEN_AT, "다음"]]}
NEXT = {"items": [TEXT("다음 화면")]}


class World:
    """시뮬 몇 대와 그 화면들. go() 로 도구를 돌린다."""

    def __init__(self, d):
        self.d = d
        os.makedirs(f"{d}/w")
        os.makedirs(f"{d}/bin")
        self.write("fake.py", FAKE)
        for t in ("axe", "xcrun", "ocr", "xcode-select", "open", "pgrep", "sips", "ps"):
            p = self.write(f"bin/{t}", f'#!/bin/sh\nexec "{sys.executable}" -S -E "{d}/fake.py" {t} "$@"\n')
            os.chmod(p, os.stat(p).st_mode | stat.S_IXUSR)
        self.env = {**os.environ, "FAKE_SIM": f"{d}/w", "PATH": f"{d}/bin:" + os.environ["PATH"], "FZ_SIM_AXE": f"{d}/bin/axe", "FZ_RUN_STATE": f"{d}/runs", "FZ_SIM_OCR": f"{d}/bin/ocr",
                    "CLAUDE_CODE_SESSION_ID": "test", "PYTHONDONTWRITEBYTECODE": "1"}
        self.env.pop("FZ_PROJECT_FILE", None)

    def write(self, rel, body):
        p = os.path.join(self.d, rel)
        with open(p, "w", encoding="utf-8") as f:
            f.write(body)
        return p

    def sim(self, name="S1", now="처음", screens=None, **k):
        base = {"처음": HOME, "다음": NEXT, "홈화면": {"app": "홈 화면 앱", "items": [TEXT("지도")]}}
        self.write(f"w/{name}.json", json.dumps({"now": now, "screens": {**base, **(screens or {})}, **k}))
        return self

    def project(self, sims="", **sections):
        rows = {"앱": "com.example.app", "시험 계정 시뮬": sims, **sections.pop("conf", {})}
        out = "## 시뮬레이터\n\n| 항목 | 값 |\n|---|---|\n" + "".join(f"| {k} | {v} |\n" for k, v in rows.items() if v)
        for name, (head, body) in sections.items():
            out += f"\n## {name.replace('_', ' ')}\n\n| {' | '.join(head)} |\n|{'---|' * len(head)}\n" + "".join(f"| {' | '.join(r)} |\n" for r in body)
        return self.write("p.md", out)

    def bundle(self, name, body):
        os.makedirs(f"{self.d}/{name}", exist_ok=True)
        self.write(f"{name}/Info.plist", '<?xml version="1.0"?><plist version="1.0"><dict><key>CFBundleIdentifier</key><string>com.example.app</string>'
                   '<key>CFBundleExecutable</key><string>Demo</string></dict></plist>')
        self.write(f"{name}/Demo", body)
        return f"{self.d}/{name}"

    def go(self, *steps, on=("S1",), wait="0.6", env=None, out=True):
        argv = [sys.executable, "-B", TOOL] + [x for n in on for x in ("--on", n)] + (["--out", f"{self.d}/out"] if out else []) + ["--wait", wait, *steps]
        r = subprocess.run(argv, capture_output=True, text=True, timeout=90, env={**self.env, **(env or {})}, cwd=self.d)
        self.rc, self.out = r.returncode, r.stdout + r.stderr
        return self.rc

    def calls(self, word="", name="S1"):
        p = f"{self.d}/w/{name}.calls"
        return [x for x in (open(p).read().split("\n") if os.path.exists(p) else []) if x and word in x]

    def touches(self, name="S1"):
        return [tuple(float(x.split()[x.split().index(k) + 1]) for k in ("-x", "-y")) for x in self.calls("axe touch", name)]

    def state(self, name="S1"):
        return json.load(open(f"{self.d}/w/{name}.json"))

    def file(self, rel):
        p = os.path.join(self.d, "out", rel)
        return open(p, encoding="utf-8").read() if os.path.isfile(p) else ""


def eq(got, want, why):
    if got != want:
        raise AssertionError(f"{why}: {got!r} (바란 값 {want!r})")


def yes(ok, why):
    if not ok:
        raise AssertionError(why)


COMMANDS, LIST = {}, {}


def case(table, name):
    return lambda fn: table.setdefault(name, fn)


# ── 명령 ────────────────────────────────────────────────────────────────────

@case(COMMANDS, "틀린-이름")
def _(w):
    eq(w.sim().go("press 열어 → 보임 다음 화면"), 2, "없는 이름")
    eq(w.touches(), [], "누른 자리")
    eq(w.go("press 열 → 보임 다음 화면"), 2, "일부만 맞는 이름")
    yes("열기" in w.out and "fail-1-press.png" in w.out, "비슷한 이름이나 그때의 사진이 없다")


@case(COMMANDS, "덮인-화면")
def _(w):
    pop = {"items": [el("새 소식", (50, 300, 300, 200), "Sheet"), el("오늘 그만 보기", (60, 440, 280, 40)), *HOME["items"]], "tap": [[[60, 440, 340, 480], "처음"], [OPEN_AT, "다음"]]}
    p = w.project(팝업=(("이름", "알아보는 글자", "닫는 자리"), [("소식", "새 소식", "버튼 오늘 그만 보기")]))
    eq(w.sim(now="창", screens={"창": pop}).go("--project", p, "press 열기 → 보임 다음 화면"), 0, "아는 창은 닫고 누른다 " + "")
    eq(w.touches(), [(200, 460), (150, 730)], "창을 먼저 닫고 누른 자리")
    ask = {"items": [el("위치를 쓰도록 허용할까요?", (50, 300, 300, 200), "Sheet"), el("한 번 허용", (60, 380, 280, 40)), el("허용 안 함", (60, 440, 280, 40)), *HOME["items"]], "tap": pop["tap"]}
    eq(w.sim("S2", now="창", screens={"창": ask}).go("press 열기 → 보임 다음 화면", on=("S2",)), 0, "권한 창은 거절하고 누른다")
    eq(w.touches("S2")[0], (200, 460), "권한 창에서 누른 자리")
    eq((w.sim("S2", now="창", screens={"창": ask}).go("clear", on=("S2",)), "닫은 창: 위치를 쓰도록" in w.out), (0, True), "무엇을 닫았는지 답한다")


@case(COMMANDS, "표에-없는-창")
def _(w):
    odd = {"items": [el("약관이 바뀌었습니다", (50, 300, 300, 200), "Sheet"), el("동의", (60, 440, 280, 40)), *HOME["items"]], "tap": [[[60, 440, 340, 480], "처음"]]}
    eq(w.sim(now="창", screens={"창": odd}).go("press 열기 → 보임 다음 화면"), 2, "모르는 창")
    yes("닫은 창" not in w.out, "닫지 않은 창을 닫았다고 적었다")
    eq(w.touches(), [], "모르는 창에서는 아무것도 누르지 않는다")
    yes("약관이 바뀌었습니다" in w.out, "무엇이 덮었는지 알리지 않는다")


@case(COMMANDS, "같은-이름-세-겹")
def _(w):
    s = {"items": [el("찾기", (100, 700, 100, 60), "RadioButton"), el("찾기", (130, 705, 40, 30), "Image"), el("찾기", (130, 740, 40, 15), "StaticText")], "tap": [[OPEN_AT, "다음"]]}
    eq(w.sim(now="탭", screens={"탭": s}).go("press 찾기 → 보임 다음 화면"), 0, "겹친 이름")
    eq(w.touches(), [(150, 730)], "바깥 상자의 가운데를 한 번")


@case(COMMANDS, "떨어진-같은-이름")
def _(w):
    s = {"items": [el("더보기", (0, 100, 100, 40)), el("더보기", (0, 500, 100, 40), "Link")], "tap": [[[0, 500, 100, 540], "다음"]]}
    w.sim(now="둘", screens={"둘": s})
    eq(w.go("press 더보기 → 보임 다음 화면"), 2, "둘 가운데 어느 것인지 모름")
    eq(w.touches(), [], "누른 자리")
    eq((w.go("press 더보기 (입력칸) → 보임 다음 화면"), "적은 종류가 아니다" in w.out), (2, True), "이름은 있는데 종류가 다르면 그렇게 말한다")
    eq(w.go("press 더보기 (링크) → 보임 다음 화면"), 0, "종류를 적으면 고른다")
    eq(w.touches(), [(50, 520)], "링크를 누른 자리")


@case(COMMANDS, "읽기-실패")
def _(w):
    eq(w.sim(broken=True).go("check 안보임 없는 글"), 2, "못 읽은 화면에서 '안보임' 은 맞음이 아니다")


@case(COMMANDS, "빈-줄은-자리로-묻는다")
def _(w):
    """일부 iOS 는 스위치가 든 줄을 이름 없는 묶음으로만 준다. 그 자리를 물으면 안의 스위치가 나온다."""
    row = lambda v, y=100: {**el("", (20, y, 360, 50), "Group"), "inner": {**el("동작 줄이기", (36, y + 10, 330, 28), "CheckBox", v), "children": [el("동작 줄이기", (36, y + 12, 78, 20))]}}
    on = lambda v: {"items": [el("동작", (150, 60, 80, 20), "Heading"), row(v)], "tap": [[(300, 100, 380, 150), "켠"]]}
    eq(w.sim(now="끈", screens={"끈": on("0"), "켠": on("1")}).go("press 동작 줄이기 → 켜짐 동작 줄이기", "shot 뒤"), 0, "빈 줄 안의 스위치")
    eq(w.file("뒤.json").count('"동작 줄이기"'), 1, "안쪽 조각은 세지 않는다")
    eq(w.sim(now="끈", screens={"끈": on("0")}).go("check 안보임 동작 줄이기"), 1, "빈 줄에 가린 이름을 없다고 하지 않는다")
    eq(w.sim(now="끈", screens={"끈": on("0")}, point="Error: 끊겼다").go("check 안보임 재생"), 2, "빈 줄을 읽지 못하면 없다고 하지 않는다")
    eq(w.sim(now="끈", screens={"끈": on("0")}, point="Error: No translation object returned").go("check 안보임 재생"), 0, "그 자리에 정말 아무것도 없다")
    group = lambda *box: el("", box, "Group")
    other = {**group(20, 300, 360, 50), "inner": el("줄 밖의 이름", (0, 500, 400, 60))}
    plain = {"items": [el("재생", (20, 100, 360, 50)), group(20, 100, 360, 50), group(0, 0, 400, 800), group(20, 400, 360, 1), other]}
    eq(w.sim("S2", now="홈", screens={"홈": plain}).go("check 보임 재생; 안보임 줄 밖의 이름", on=("S2",)), 0, "줄 밖의 것은 더하지 않는다")
    eq(sum("--point" in c for c in w.calls(name="S2")), 1, "이름이 있는 줄의 바탕, 화면 전체 묶음, 구분선은 묻지 않는다")


@case(COMMANDS, "스위치-자리")
def _(w):
    on = lambda v: {"items": [el("자동 재생", (10, 200, 380, 44), "CheckBox", v)], "tap": [[[340, 200, 370, 244], "켠" if v == "0" else "끈"]]}
    eq(w.sim(now="끈", screens={"끈": on("0"), "켠": on("1")}).go("press 자동 재생 (스위치)", "check 켜짐 자동 재생"), 0, "넓은 줄의 스위치")
    eq(w.touches(), [(355, 222)], "오른쪽 끝의 손잡이를 누른다")


@case(COMMANDS, "빌드의-값")
def _(w):
    a, b = w.bundle("a.app", "one"), w.bundle("b.app", "one")
    m = pure()
    eq(m.build_of(a), m.build_of(b), "같은 앱")
    os.makedirs(f"{b}/ko.lproj")
    w.write("b.app/ko.lproj/Text.strings", "새 글")
    yes(m.build_of(a) != m.build_of(b), "글이나 그림만 다른 앱을 같은 빌드로 읽는다")
    os.makedirs(f"{w.d}/kit")
    w.write("kit/x.txt", "하나")
    os.symlink(f"{w.d}/kit", f"{a}/kit")
    was = m.build_of(a)
    w.write("kit/x.txt", "둘")
    yes(m.build_of(a) != was, "이어 둔 폴더 안이 달라진 앱을 같은 빌드로 읽는다")
    os.chmod(f"{b}/ko.lproj", 0)
    try:
        m.build_of(b)
        yes(False, "열지 못한 폴더를 빼고 빌드를 말한다")
    except m.Stop:
        pass
    finally:
        os.chmod(f"{b}/ko.lproj", 0o755)


@case(COMMANDS, "이미-맞음")
def _(w):
    eq(w.sim().go("press 열기 → 보임 홈"), 2, "누르기 전부터 맞은 기대")
    yes(not w.touches() and "이미 맞음" in w.out, "눌렀거나 까닭이 없다")
    for n, line in enumerate(("app 링크 demo://a → 보임 홈", "move 뒤로 → 보임 홈", "move 끌기 열기 => 홈 → 보임 홈")):
        eq((w.sim(f"K{n}").go("--project", w.project(), line, on=(f"K{n}",)), "이미 맞음" in w.out), (2, True), line)
    s = {"처음": {"items": HOME["items"], "down": "아래"}, "아래": {"items": [*HOME["items"], TEXT("바닥")]}}
    eq(w.sim("K7", screens=s).go("move 아래로 → 보임 홈", on=("K7",)), 0, "내린 뒤에도 남아 있는 것은 화면이 움직였으면 맞다")
    eq(w.sim("K8").go("move 아래로 → 보임 홈", on=("K8",)), 2, "화면이 움직이지 않았는데 맞다고 하지 않는다")


@case(COMMANDS, "기대는-어느-명령에서나-본다")
def _(w):
    for n, line in enumerate(("set 언어 = en", "set 다크 = 켬", "turn 가로", "app 뒤로", "move 찾기 열기", "clear", "log")):
        app = w.bundle("a.app", "one")
        eq((w.sim(f"E{n}", app=app).go("--project", w.project(), f"{line} → 보임 없는 것", on=(f"E{n}",)), "없는 것" in w.out), (1, True), f"{line} 뒤의 기대")
    eq(w.sim("E9").go("--project", w.project(), "app 뒤로 → 보임 지도", "set 다크 = 켬 → 보임 지도", on=("E9",)), 0, "맞는 기대")


@case(COMMANDS, "맞지-않는-옵션")
def _(w):
    for line in ("check 보임 홈 (길게)", "press 열기 (길게, 두 번) → 보임 다음 화면", "shot 홈 (서버)", "type 찾기 = 글 (버튼)", "press 열기 (앱 x) → 보임 다음 화면", "type 찾기 ="):
        eq((w.sim().go(line), w.touches()), (3, []), line)
    eq(w.go("--no-such-flag", "open"), 3, "모르는 깃발")


@case(COMMANDS, "창을-닫다가-위험한-버튼")
def _(w):
    s = {"창": {"items": [TEXT("새 소식"), el("구독하기", (100, 300, 200, 60)), TEXT("홈")], "tap": [[[100, 300, 300, 360], "처음"]]}}
    p = w.project(팝업=(("알아보는 글자", "닫는 자리"), [("새 소식", "버튼 구독하기")]))
    eq((w.sim(now="창", screens=s).go("--project", p, "shot 홈"), w.touches(), "승인" in w.out), (2, [], True), "창을 닫는 버튼도 승인을 거친다")


@case(COMMANDS, "눌러도-안-닫히는-창")
def _(w):
    p = w.project(팝업=(("알아보는 글자", "닫는 자리"), [("새 소식", "버튼 닫기")]))
    s = {"창": {"items": [TEXT("새 소식"), el("닫기", (100, 300, 200, 60))]}}
    eq((w.sim(now="창", screens=s).go("--project", p, "clear", wait="0.1"), "닫은 창" in w.out), (2, False), "닫히지 않은 창을 닫았다고 적지 않는다")


@case(COMMANDS, "한-시뮬에-두-작업이-함께-들어옴")
def _(w):
    import fcntl
    w.sim()
    os.makedirs(f"{w.d}/runs/sim")
    p = f"{w.d}/runs/sim/S1"
    with open(p, "w") as f:
        fcntl.flock(f, fcntl.LOCK_EX)   # 다른 작업이 표시를 쓰는 중이다
        os.utime(p, (1, 1))
        t = subprocess.Popen([sys.executable, "-B", TOOL, "--on", "S1", "--out", f"{w.d}/out", "check 보임 홈"], stdout=subprocess.PIPE, text=True, env=w.env, cwd=w.d)
        time.sleep(1)
        f.write("다른 세션")
        f.flush()
    w.out = t.communicate(timeout=60)[0]
    eq((t.returncode, "다른 작업" in w.out), (2, True), "표시를 쓰는 동안 들어온 작업은 물러난다")
    argv = lambda n, *a: dict(args=[sys.executable, "-B", TOOL, "--on", n, "--out", f"{w.d}/out", *a], stdout=subprocess.PIPE, text=True, env={**w.env, "CLAUDE_CODE_SESSION_ID": ""}, cwd=w.d)
    w.sim("S2")
    here, again = (subprocess.run(**argv("S2", "check 보임 홈")).returncode for _ in range(2))
    eq((here, again, subprocess.run(**argv("S2", "check 보임 홈"), start_new_session=True).returncode), (0, 0, 2), "세션 번호가 없으면 같은 창에서 부른 것만 같은 작업이다")

    def aged(n, *a):
        """명령이 시뮬을 얻은 뒤 표시를 옛것으로 돌려놓고 끝까지 돌린다."""
        t = subprocess.Popen(**argv(n, *a))
        while t.poll() is None and not os.path.exists(f"{w.d}/runs/sim/{n}"):
            time.sleep(0.05)
        os.utime(f"{w.d}/runs/sim/{n}", (1, 1))
        t.communicate(timeout=60)
    w.sim("S3")
    aged("S3", "--wait", "3", "check 보임 없는것")
    yes(os.path.getmtime(f"{w.d}/runs/sim/S3") > time.time() - 60, "오래 기다리는 명령은 도는 동안 표시를 새로 한다")
    os.remove(f"{w.d}/out/fail-1-check.png")   # 앞의 실패가 남긴 것이다
    w.sim("S4")
    p, then = f"{w.d}/runs/sim/S4", time.time() - 600
    with open(p, "w") as f:
        f.write("다른 작업")
    os.utime(p, (then, then))
    r = subprocess.run(**argv("S4", "check 보임 홈"))
    eq((r.returncode, round(os.path.getmtime(p) - then), "사진" in r.stdout), (2, 0, False), "거절당한 쪽은 남의 표시를 새로 하지 않고, 없는 사진을 말하지 않는다")
    seen = [c for c in w.calls(name="S4") if "list devices" not in c]
    eq((seen, os.path.exists(f"{w.d}/out/fail-1-check.png")), ([], False), "거절당한 쪽은 남의 화면을 읽지도 찍지도 않는다")
    os.utime(p, (1, 1))
    eq((subprocess.run(**argv("S4", "check 보임 홈"), start_new_session=True).returncode, "다른 작업" in open(p).read()), (0, False), "놓은 시뮬을 이어 쓰면 앞 작업의 표시를 지우고 내 것만 적는다")
    w.sim("S5", kind="iPhone-Duo", stuck=True)
    aged("S5", "--wait", "2", "turn 접기")
    yes(os.path.getmtime(f"{w.d}/runs/sim/S5") > time.time() - 60, "이름 목록을 읽지 않고 기다리는 명령도 표시를 새로 한다")


@case(COMMANDS, "다른-칸에-들어간-글자")
def _(w):
    two = {"items": [el("이름", (0, 100, 300, 40), "TextField", ""), el("별명", (0, 200, 300, 40), "TextField", "mina"), *KEYS]}
    eq(w.sim(now="칸", screens={"칸": two}, cursor="별명").go("type 이름 = mina"), 2, "옆 칸에 있던 같은 글자를 넣은 것으로 읽지 않는다")
    eq(w.sim("S2", now="칸", screens={"칸": two}).go("type 이름 = mina", on=("S2",)), 0, "적은 칸에 들어감")
    bare = {"items": [el(None, (0, 100, 300, 40), "TextField", "이름"), el(None, (0, 200, 300, 40), "TextField", "mina"), *KEYS]}
    eq(w.sim("S4", now="칸", screens={"칸": bare}, cursor="이름").go("type 이름 = mina", on=("S4",)), 0, "이름 없이 안내 글자만 있는 칸")
    eq(w.sim("S5", now="칸", screens={"칸": bare}, cursor="mina").go("type 이름 = mina", on=("S5",)), 2, "이름 없는 칸도 옆 칸과 가른다")
    eq((w.sim("S3", now="칸", screens={"칸": two}).go("type 별명 = mina", on=("S3",)), w.calls("axe type", "S3")), (2, []), "이미 그 글자가 든 칸")
    same = {"items": [el(None, (0, 100, 300, 40), "TextField", "이름"), el(None, (0, 900, 300, 40), "TextField", "이름"), *KEYS]}
    eq((w.sim("S6", now="칸", screens={"칸": same}).go("type 이름 = mina", on=("S6",)), w.calls("axe type", "S6"), "가를 수 없다" in w.out), (2, [], True), "화면 밖에 값이 같은 이름 없는 칸이 또 있음")
    pair = lambda b, y=900: {"items": [el("주소", (0, 100, 300, 40), "TextField", "서울"), el("주소", (0, y, 300, 40), "TextField", b), *KEYS]}
    eq(w.sim("S7", now="칸", screens={"칸": pair("부산")}, cursor="부산").go("type 주소 = mina", on=("S7",)), 2, "이름이 같은 옆 칸에 들어간 글자를 맞다고 하지 않는다")
    eq(w.sim("S8", now="칸", screens={"칸": pair("부산")}, cursor="서울").go("type 주소 = mina", on=("S8",)), 0, "이름이 같은 칸이 있어도 고른 칸에 들어가면 맞다")
    eq((w.sim("S9", now="칸", screens={"칸": pair("서울")}).go("type 주소 = mina", on=("S9",)), w.calls("axe type", "S9"), "가를 수 없다" in w.out), (2, [], True), "이름도 값도 같은 칸이 둘")
    nest = lambda out, inn: {"items": [el("주소", (0, 100, 300, 60), "TextField", out), el("주소", (20, 110, 200, 40), "TextField", inn), *KEYS]}
    eq((w.sim("SA", now="칸", screens={"칸": nest("서울", "부산")}, cursor="부산").go("type 주소 = mina", on=("SA",)), "넣은 글자와 다르다" in w.out), (2, True), "고른 바깥 칸은 그대로인데 이름이 같은 안쪽 칸에 들어감")
    eq((w.sim("SB", now="칸", screens={"칸": nest("서울", "서울")}).go("type 주소 = mina", on=("SB",)), "가를 수 없다" in w.out), (2, True), "겹친 두 칸의 값이 같으면 넣기 전에 멈춘다")


@case(COMMANDS, "찍는-순간-뜬-창")
def _(w):
    s = {"처음": {**HOME, "words": "처음"}, "다음": {**NEXT, "words": "다음 화면"}}
    eq(w.sim(screens=s, pops="다음").go("shot 순간", wait="5"), 0, "찍는 순간 화면이 바뀜")
    pic, names = open(f"{w.d}/out/순간.png", "rb").read().split(b"WORDS")[1].decode(), [i["name"] for i in json.loads(w.file("순간.json"))["items"]]
    yes(pic in names, f"사진은 {pic!r} 인데 목록은 {names} 다")
    eq(w.sim("S2", screens=s, flash=2).go("shot 번쩍", on=("S2",), wait="5"), 0, "한 장에만 잠깐 뜬 것")
    eq(open(f"{w.d}/out/번쩍.png", "rb").read().split(b"WORDS")[1].decode(), "처음", "견준 그 사진을 남긴다")
    w.sim("S4", screens=s, flash=3).go("shot 끝", on=("S4",), wait="5")
    eq(open(f"{w.d}/out/끝.png", "rb").read().split(b"WORDS")[1].decode(), "처음", "견준 뒤에 다시 찍지 않는다")
    w.sim("S5", pops="다음", popat=2).go("shot 늦게-바뀐-목록", on=("S5",), wait="5")
    eq(w.state("S5")["frames"], 3, "그림은 같아도 이름 목록이 바뀌는 중이면 한 번 더 본다")
    eq((w.sim("S6", screens=s, pops="다음").go("shot 사라짐 → 보임 홈", on=("S6",), wait="5"), "기대가 사라졌다" in w.out, os.path.exists(f"{w.d}/out/사라짐.png")), (1, True, False), "찍는 사이에 기대한 것이 사라짐")
    eq(w.sim("S7", screens=s, pops="다음", moving=True).go("shot 재생 (영상) → 보임 열기", on=("S7",), wait="5"), 0, "영상의 조작 버튼은 찍는 사이에 숨는다")
    for n, want in (("S8", "보임 홈"), ("S9", "보임 열기; 보임 ~홈"), ("SA", "안보임 다음")):
        eq((w.sim(n, screens=s, pops="다음", moving=True).go(f"shot {n} (영상) → {want}", on=(n,), wait="5"), "기대가 사라졌다" in w.out, os.path.exists(f"{w.d}/out/{n}.png")), (1, True, False), f"버튼이 아닌 기대는 영상에서도 찍는 순간에 본다: {want}")
    skip = {"처음": {"items": [{**el("건너뛰기", (300, 700, 90, 40)), "children": [el("건너뛰기", (310, 710, 60, 20), "StaticText")]}], "words": "처음"}, "다음": s["다음"]}
    eq(w.sim("SB", screens=skip, pops="다음", moving=True).go("shot 글자버튼 (영상) → 보임 건너뛰기", on=("SB",), wait="5"), 0, "버튼 안의 글자도 버튼이다")
    tog = lambda v: {"items": [TEXT("홈"), el("자막", (0, 100, 60, 40), "Switch", v)], "words": f"홈 {v}"}
    for n, was, now, want in (("SC", "1", "0", "켜짐 자막"), ("SD", "0", "1", "꺼짐 자막"), ("SE", "1", "0", "값 자막 = 1")):
        eq((w.sim(n, screens={"처음": tog(was), "다음": tog(now)}, pops="다음", moving=True).go(f"shot {n} (영상) → {want}", on=(n,), wait="5"), "기대가 사라졌다" in w.out, os.path.exists(f"{w.d}/out/{n}.png")), (1, True, False), f"켜고 끄는 단추의 값은 영상에서도 찍는 순간에 본다: {want}")
    for n, want in (("SF", "켜짐 자막"), ("SG", "값 자막 = 1"), ("SH", "보임 자막")):
        eq((w.sim(n, screens={"처음": tog("1"), "다음": {"items": [TEXT("홈")], "words": "홈"}}, pops="다음", moving=True).go(f"shot {n} (영상) → {want}", on=(n,), wait="5"), os.path.exists(f"{w.d}/out/{n}.png")), (0, True), f"값이 바뀐 것이 아니라 단추가 숨은 것이면 저장한다: {want}")
    late = {**s, "늦은": {"items": [TEXT("홈"), TEXT("새 소식"), el("닫기", (300, 100, 40, 40))], "words": "새 소식", "tap": [[(300, 100, 340, 140), "처음"]]}}
    p = w.project(팝업=(("이름", "알아보는 글자", "닫는 자리"), [("소식", "새 소식", "버튼 닫기")]))
    eq(w.sim("S3", screens=late, pops="늦은").go("--project", p, "shot 늦은 → 보임 홈", on=("S3",), wait="5"), 0, "찍는 사이에 떠서 남아 있는 창")
    eq((open(f"{w.d}/out/늦은.png", "rb").read().split(b"WORDS")[1].decode(), "새 소식" in w.file("늦은.json")), ("처음", False), "닫고 다시 찍는다")


@case(COMMANDS, "켤-때의-언어")
def _(w):
    w.sim(kept={"AppleLanguages": '(\n    "ko-KR"\n)'}).go("app 켜기 com.example.app", "shot 가", "set 언어 = en", "app 켜기 com.example.app", "shot 나")
    w.go("shot 다")
    eq([json.loads(w.file(f"{n}.json"))["conditions"].get("언어") for n in "가나다"], ["ko-KR", "en", "en"], "앱을 켠 언어, 없으면 기기의 언어. 다른 명령에서 켠 것도 안다")


@case(COMMANDS, "바꾼-설정이-남음")
def _(w):
    w.sim().go("set 다크 = 켬", "check 보임 홈")
    yes("그대로 있다: 다크" in w.out, "바꾼 채로 끝난 것을 알리지 않았다")


@case(COMMANDS, "서버-다시-안-누름")
def _(w):
    dead = {"처음": {"items": HOME["items"]}}
    eq(w.sim(screens=dead).go("press 열기 (서버) → 보임 다음 화면"), 1, "답이 없는 버튼")
    eq(len(w.touches()), 1, "서버에 보내는 것은 한 번만")
    eq(w.sim("S2", screens=dead).go("press 열기 → 보임 다음 화면", on=("S2",)), 1, "답이 없는 버튼")
    eq(len(w.touches("S2")), 2, "그 밖에는 한 번 더")


PAY = {"items": [el("결제하기", tuple([100, 700, 200, 60]))], "tap": [[[100, 700, 300, 760], "다음"]]}


@case(COMMANDS, "위험-낱말")
def _(w):
    eq(w.sim(now="돈", screens={"돈": PAY}).go("--project", w.project("S1"), "press 결제하기 → 보임 다음 화면"), 2, "승인 없는 결제")
    eq(w.touches(), [], "누른 자리")
    eq(w.go("--project", w.project("S1", conf={"누르면 안 되는 낱말": "열기"}), "press 열기 → 보임 다음 화면"), 2, "프로젝트 파일의 낱말")


@case(COMMANDS, "시험-계정-아님")
def _(w):
    w.sim(now="돈", screens={"돈": PAY})
    eq(w.go("--approved", "결제하기", "--project", w.project("S9"), "press 결제하기 → 보임 다음 화면"), 2, "승인은 있어도 시험 계정이 아님")
    eq(w.touches(), [], "누른 자리")
    eq(w.go("--approved", "결제하기", "--project", w.project("S1"), "press 결제하기 → 보임 다음 화면"), 0, "승인과 시험 계정이 모두 있음")


FIELD = {"items": [TEXT("찾기 화면"), el("찾기", (20, 100, 360, 40), "TextField", ""), *KEYS, el("완료", (300, 520, 80, 30))], "tap": [[[300, 520, 380, 550], "다음"]]}


@case(COMMANDS, "한글-입력")
def _(w):
    import keys_ko
    for text, keys in (("안녕", "dkssud"), ("꽃을", "Rhcdmf"), ("값", "rkqt"), ("의", "dml"), ("a1", "a1")):
        eq(keys_ko.keys(text), keys, f"{text} 의 자판")
    w.sim(now="칸", screens={"칸": FIELD}, typed={"dkssud": "안녕"})
    eq(w.go("type 찾기 = 안녕 (내림)", wait="5"), 0, "한글을 넣고 자판을 내린다")
    yes("us" in w.calls("axe type")[0], "한글은 영문 자판의 글쇠로 보낸다")
    shut = {"items": [el("닫기", (0, 60, 60, 40)), *FIELD["items"]], "tap": [[[0, 60, 60, 100], "처음"], *FIELD["tap"]]}
    eq((w.sim("S3", now="칸", screens={"칸": shut}).go("type 찾기 = abc (내림)", on=("S3",), wait="5"), w.state("S3")["now"]), (0, "다음"), "화면을 닫는 버튼이 아니라 자판 위의 버튼을 누른다")
    w.sim("S2", now="칸", screens={"칸": FIELD})
    eq(w.go("type 찾기 = 안녕", on=("S2",)), 2, "칸의 값이 다르면 넣었다고 하지 않는다")


@case(COMMANDS, "비밀번호-칸")
def _(w):
    s = {"items": [TEXT("들어가기"), el("비밀번호", (20, 100, 360, 40), "SecureTextField", ""), *KEYS]}
    eq(w.sim(now="칸", screens={"칸": s}).go("type 비밀번호 = secret"), 2, "비밀번호 칸")
    eq(w.calls("axe type"), [], "글자를 보내지 않는다")


@case(COMMANDS, "스크롤-반대-방향")
def _(w):
    s = {"가운데": {"items": [TEXT("둘")], "down": "아래", "up": "위"}, "아래": {"items": [TEXT("셋")], "up": "가운데"}, "위": {"items": [TEXT("하나", 300)], "down": "가운데"}}
    w.sim(now="가운데", screens=s)
    eq(w.go("move 찾기 하나"), 0, "아래에 없으면 위를 본다")
    eq(w.go("move 찾기 넷"), 2, "끝까지 봐도 없음")


@case(COMMANDS, "다른-빌드")
def _(w):
    a, b = w.bundle("a.app", "one"), w.bundle("b.app", "two")
    eq(w.sim(app=b).go(f"ready {a}"), 2, "깔린 앱이 요청한 빌드가 아님")
    eq(w.sim(app=a).go(f"ready {a}"), 0, "같은 빌드")
    yes("로그인 여부는 모름" in w.out, "로그인을 확인할 길이 없는데 말하지 않는다")


@case(COMMANDS, "사진-안-멈춤")
def _(w):
    eq(w.sim(moving=True).go("shot home"), 2, "움직이는 화면")
    eq(w.file("home.json"), "", "사진을 남기지 않는다")
    eq(w.go("shot video (영상) → 보임 홈"), 0, "영상 화면은 움직여야 찍는다")


@case(COMMANDS, "사진과-목록")
def _(w):
    eq(w.sim().go("shot home → 보임 홈", out=False, env={"TMPDIR": f"{w.d}/w"}), 0, "자리를 주지 않은 사진")
    yes(os.path.isfile(f"{w.d}/w/fz-sim-out/home.png") and not [x for x in os.listdir(w.d) if "sim-out" in x], "부른 폴더에 만들지 않는다")
    eq(w.sim().go("shot home → 보임 홈"), 0, "사진")
    j = json.loads(w.file("home.json"))
    eq(j["screen"], {"w": 400, "h": 800, "scale": 3.0}, "화면 크기와 배율")
    eq(j["items"][1], {"name": "열기", "type": "Button", "value": "", "box": [100, 700, 100, 60]}, "이름 목록")
    yes(not any("raw" in i for i in j["items"]), "지운 빈칸이 없으면 적지 않는다")
    eq(w.sim("S2", now="칸", screens={"칸": {"items": [TEXT(" Save "), el("이름", (0, 100, 300, 40), "TextField", "mina ")]}}).go("shot 빈칸 → 보임 Save", on=("S2",)), 0, "빈칸이 붙은 이름")
    eq([(i["name"], i["value"], i["raw"]) for i in json.loads(w.file("빈칸.json"))["items"]], [("Save", "", [" Save ", ""]), ("이름", "mina", ["이름", "mina "])], "지운 빈칸을 따로 적는다")
    yes(j["conditions"]["OS"] == "27.2" and os.path.isfile(f"{w.d}/out/home.png"), "찍은 조건이나 사진이 없다")


@case(COMMANDS, "녹화-덮지-않음")
def _(w):
    os.makedirs(f"{w.d}/out")
    w.write("out/move.mp4", "old")
    eq(w.sim().go("rec move", "rec 끝"), 2, "같은 이름의 녹화가 있음")
    eq(w.file("move.mp4"), "old", "있던 파일")


@case(COMMANDS, "녹화-짧음")
def _(w):
    app = w.bundle("a.app", "one")
    p = w.project()
    eq(w.sim(app=app, slow=2.4, video=0.1).go("--project", p, "rec cut", "log", "rec 끝"), 2, "동작보다 짧은 녹화")
    eq(w.sim("S2", app=app).go("--project", p, "rec whole", "press 열기 → 보임 다음 화면", "rec 끝", on=("S2",)), 0, "온전한 녹화")


@case(COMMANDS, "앱-꺼짐")
def _(w):
    s = {"처음": {"items": HOME["items"], "tap": [[OPEN_AT, "죽음"]]}}
    eq(w.sim(screens=s).go("--project", w.project(), "app 켜기", "press 열기 (서버) → 보임 다음 화면"), 1, "누르자 앱이 꺼짐")
    yes("앱이 꺼졌다" in w.out, "앱이 꺼진 것을 알리지 않는다")


@case(COMMANDS, "목록이-늦게-바뀜")
def _(w):
    late = w.sim(now="홈화면", late=3)
    eq(late.go("--project", w.project(), "app 켜기", "check 안보임 홈", wait="2"), 1, "앞 앱의 목록에는 홈이 없어, 기다리지 않으면 안 보인다고 답한다")
    eq(w.sim(now="홈화면", late=3).go("--project", w.project(), "app 켜기", "check 보임 홈", wait="2"), 0, "늦게 바뀐 뒤에 읽는다")
    eq(w.sim(now="홈화면", late=999).go("--project", w.project(), "app 켜기"), 2, "끝내 안 바뀌면 끝까지 못 감이다")


@case(COMMANDS, "두-대-한쪽-실패")
def _(w):
    w.sim("S1").sim("S2", now="홈화면")
    eq(w.go("press 열기 → 보임 다음 화면", "check 보임 다음 화면", on=("S1", "S2")), 2, "한 대만 됨")
    eq((w.out.count("[S1] 확인"), w.out.count("[S2] 못 감"), w.out.count("[S2] 확인")), (2, 1, 0), "시뮬마다 결과를 따로")


@case(COMMANDS, "도구-없음")
def _(w):
    eq(w.sim().go("check 보임 홈", env={"PATH": "/usr/bin:/bin", "FZ_SIM_AXE": ""}), 2, "조작 도구가 없음")
    yes("docs/tools.md" in w.out, "설치하는 곳을 알리지 않는다")


@case(COMMANDS, "프로젝트-파일-없음")
def _(w):
    eq(w.sim().go("check 보임 홈"), 0, "프로젝트 파일 없이도 돈다")
    eq(w.go("--project", f"{w.d}/none.md", "check 보임 홈"), 3, "적은 파일이 없으면 알린다")


@case(COMMANDS, "다른-작업이-씀")
def _(w):
    os.makedirs(f"{w.d}/runs/sim")
    mark = w.write("runs/sim/S1", "someone")
    eq(w.sim().go("press 열기 → 보임 다음 화면"), 2, "다른 작업이 쓰는 시뮬")
    eq(w.touches(), [], "누른 자리")
    os.utime(mark, (time.time() - 1860,) * 2)
    eq(w.go("press 열기 → 보임 다음 화면"), 0, "30분 넘게 안 쓴 시뮬")


@case(COMMANDS, "켜진-시뮬-목록")
def _(w):
    w.sim("작업용 폰", kind="iPhone-17-Pro").sim("큰 화면", kind="iPad-Pro").sim("꺼진 폰", off=True).sim("시계", rt="watchOS-27-0")
    eq((w.go("sims", on=()), w.out), (0, "작업용 폰 (iPhone 17 Pro, iOS 27.2)\n큰 화면 (iPad Pro, iOS 27.2)\n"), "켜진 iPhone 과 iPad 만 기기와 OS 를 붙여 적는다")
    eq((w.calls(name="작업용 폰"), w.calls(name="큰 화면")), ([], []), "목록만 보고 시뮬에는 아무것도 하지 않는다")
    eq((w.go("--project", w.project(conf={"시뮬": "꺼진 폰"}), "sims", on=()), "큰 화면" in w.out), (0, True), "프로젝트 파일에 시뮬이 적혀 있어도 켜진 것을 모두 적는다")
    eq((w.go("check 보임 홈", on=()), "작업용 폰 (iPhone 17 Pro" in w.out), (3, True), "시뮬을 안 고르면 켜진 것을 알린다")
    w.sim("셋째", called="적어 둔 폰")
    w.go("--project", w.project(conf={"시뮬": "셋째"}), "sims", on=())
    eq([x for x in w.out.split("\n") if "식별자" in x], ["적어 둔 폰 (iPhone 17, iOS 27.2, 식별자 셋째)"], "프로젝트 파일이 식별자로 적은 시뮬이 켜져 있으면 알아볼 수 있다")
    w.sim("셋째", called="적어 둔 폰", off=True)
    w.sim("꺼진 폰", state="Booting").sim("둘째", called="큰 화면", off=True)
    w.go("sims", on=())
    eq(w.out.split("\n")[:3], ["꺼진 폰 (iPhone 17, iOS 27.2, 켜지거나 꺼지는 중)", "작업용 폰 (iPhone 17 Pro, iOS 27.2)", "큰 화면 (iPad Pro, iOS 27.2, 식별자 큰 화면)"], "켜지는 중인 것도 적고, 이름이 같은 시뮬이 더 있으면 식별자를 붙인다")
    for n in ("작업용 폰", "큰 화면", "꺼진 폰"):
        w.sim(n, off=True)
    eq((w.go("sims", on=()), w.out), (0, "켜져 있는 시뮬이 없다\n"), "켜진 것이 없음")


@case(COMMANDS, "회전-확인")
def _(w):
    eq(w.sim().go("turn 가로"), 0, "기기가 돌았음")
    yes("앱은 세로" in w.out, "앱이 돌지 않은 것을 알리지 않는다")
    eq(w.sim("S2", stuck=True).go("turn 가로", on=("S2",)), 1, "명령은 받았지만 돌지 않음")


@case(COMMANDS, "설정-다시-읽기")
def _(w):
    eq(w.sim().go("set 다크 = 켬"), 0, "바뀐 설정")
    eq(w.sim("S2", stuck=True).go("set 다크 = 켬", on=("S2",)), 1, "명령은 받았지만 안 바뀐 설정")


@case(COMMANDS, "뒤로-보냈다-되돌리기")
def _(w):
    eq(w.sim().go("--project", w.project(), "app 뒤로", "app 되돌리기 → 보임 홈"), 0, "뒤로 보냈다 되돌리기")
    eq(w.calls("terminate"), [], "앱을 끄지 않는다")


@case(COMMANDS, "로그-그-앱만")
def _(w):
    eq(w.sim(app=w.bundle("a.app", "one")).go("--project", w.project(), "log two"), 0, "로그")
    call = w.calls("log show")[0]
    yes('process == "Demo"' in call and "--start" in call, "앱이나 시작한 때로 좁히지 않는다")
    eq(w.go("--project", w.project(), "log three"), 1, "없는 글자")


@case(COMMANDS, "가는-길")
def _(w):
    p = w.project(화면까지_가는_길=(("화면", "가는 길", "도착 글자"), [("상세", "press 열기 → 보임 다음 화면", "다음 화면"), ("설정", "press 열기 → 보임 다음 화면", "설정 화면")]))
    eq(w.sim().go("--project", p, "go 상세"), 0, "적힌 길")
    eq(w.go("--project", p, "go 모름"), 2, "없는 길")
    eq(w.sim("S2").go("--project", p, "go 설정", on=("S2",)), 1, "도착 글자가 없음")


def pure():
    """시뮬 없이 도는 함수를 그대로 부른다."""
    sys.path.insert(0, HERE)
    import device
    return device


BAD = {"open 창": "인자를 받지", "clear 창": "인자를 받지", "press → 보임 홈": "누를 이름", "press 열기": "기대가 없다", "app 열기": "가운데 하나다", "app 링크 demo://a": "기대가 없다",
       "app 푸시 a.json": "기대가 없다", "ready com.example.app": "앱 파일(.app)이 없다", "move 옆으로": "말을 모른다", "move 뒤로": "기대가 없다", "move 끌기 가 => 나": "기대가 없다", "turn 옆": "가운데 하나다", "set 다크": "꼴이 아니다",
       "type 찾기": "꼴이 아니다", "shot → 보임 홈": "이름이 없다", "rec": "이름이 없다", "go": "이름이 없다", "shot 가/나": "폴더를", "rec .숨김": "폴더를", "check": "볼 것이 없다",
       "눌러 열기": "모르는 명령", "check 값 찾기": "값 기대는", "check 있음 홈": "모르는 기대", "check 보임": "모르는 기대"}
GOOD = ("open", "clear", "press 재생 (스위치)", "press 열기 → 보임 홈", "app 켜기", "app 링크 demo://a → 보임 홈", "move 찾기 홈", "move 아래로", "turn 접기", "set 다크 = 켬", "shot 홈", "check 보임 홈", "check → 값 찾기 = 가")


@case(COMMANDS, "틀린-문장")
def _(w):
    sim = pure()

    def why(line):
        try:
            return sim.lint(sim.parse(line))
        except sim.Usage as e:
            return str(e)
    eq([k for k, v in BAD.items() if v not in why(k)], [], "까닭을 알리지 않은 틀린 문장")
    eq([k for k in GOOD if why(k)], [], "맞는 문장인데 막음")
    eq(w.sim().go("press 열기 → 보임 다음 화면", "turn 옆"), 3, "뒤 명령이 틀림")
    eq(w.touches(), [], "하나라도 틀리면 시작하지 않는다")
    p = w.project(화면까지_가는_길=(("화면", "가는 길", "도착 글자"), [("홈", "turn 옆", "홈")]))
    eq(w.go("--project", p, "go 홈"), 3, "프로젝트 파일에 적힌 틀린 문장")
    for args, on in (((), ("S1",)), (("do",), ("S1",)), (("check 보임 홈",), ()), (("check 보임 홈",), ("S1", "S2", "S3"))):
        eq(w.go(*args, on=on), 3, f"부르는 법이 틀림 {args} {on}")


@case(COMMANDS, "두-장이-같은가")
def _(w):
    same = pure().still_frame
    a = [bytes(200)] * 20
    dot = lambda *at: a[:10] + [bytes(1 if i in at else 0 for i in range(200))] + a[11:]
    eq([same(a, a, 1), same(a, a[:-1], 1), same(a, dot(50, 60), 1), same(a, dot(50, 90), 1)], [True, False, True, False], "같음, 줄 수가 다름, 커서만큼 다름, 더 넓게 다름")


@case(COMMANDS, "시뮬-고르기")
def _(w):
    eq((w.sim().go("check 보임 홈", on=("S9",)), "이라는 시뮬이 없다" in w.out), (2, True), "없는 시뮬")
    w.sim("S1", called="같은 이름").sim("S2", called="같은 이름")
    eq((w.go("check 보임 홈", on=("같은 이름",)), "2대다" in w.out), (2, True), "이름이 같은 시뮬 둘")
    eq((w.go("ready", on=("새 폰",)), "새로 만들려면" in w.out), (2, True), "없는 시뮬을 말없이 만들지 않는다")
    eq((w.go("ready (기기 없는 기기, OS 27.2)", on=("새 폰",)), "만들지 못했다" in w.out), (2, True), "만들기 실패")
    eq(w.go("ready (기기 iPhone 17, OS 27.2)", on=("새 폰",)), 0, "새로 만들기")


@case(COMMANDS, "도구가-실패함")
def _(w):
    eq((w.sim(fail="touch").go("press 열기 → 보임 다음 화면"), "touch 실패" in w.out), (2, True), "누르기 도구의 실패는 앱의 실패가 아니다")
    eq((w.sim("S2", fail="launchctl").go("--project", w.project(), "app 뒤로", on=("S2",)), "읽지 못했다" in w.out), (2, True), "앱이 떠 있는지 못 읽음")


WEB = {"items": [TEXT("빈 웹"), TEXT("빈 웹 둘", 60)], "words": "0.5 0.4 1 새 소식을 받아 보세요\n0.9 0.1 1 오늘 그만 보기", "tap": [[[300, 260, 340, 300], "처음"], [[350, 70, 370, 90], "처음"]]}


@case(COMMANDS, "사진으로만-보이는-창")
def _(w):
    row = lambda how: w.project(팝업=(("이름", "알아보는 글자", "닫는 자리"), [("소식", "새 소식", how)]))
    for how, at in (("자리 80 35", (320, 280)), ("글자 그만 보기", (360, 80))):
        n = "S" + how[0]
        eq(w.sim(n, now="웹", screens={"웹": WEB}).go("--project", row(how), "press 열기 → 보임 다음 화면", on=(n,)), 0, f"{how} 로 닫고 누른다")
        eq(w.touches(n), [at, (150, 730)], f"{how} 를 누른 자리")
    w.sim(now="웹", screens={"웹": WEB})
    eq((w.go("--project", row("글자 없는 말"), "press 열기 → 보임 다음 화면"), "글자를 찾지 못했다" in w.out, w.touches()), (2, True, []), "닫는 글자가 없으면 아무 데도 누르지 않는다")
    eq((w.go("--project", row("자리 80 35"), "press 열기 → 보임 다음 화면", env={"FZ_SIM_OCR": ""}), "글자 읽기 도구를 만들지 못해" in w.out), (2, True), "글자를 읽을 수 없음")


@case(COMMANDS, "닫는-자리가-위험한-것")
def _(w):
    web = {**WEB, "words": "0.5 0.4 1 새 소식을 받아 보세요\n0.9 0.1 1 닫기 및 구매"}
    for n, how, s in (("S1", "글자 닫기", web), ("S2", "자리 90 10", web), ("S3", "자리 80 35", {**WEB, "items": [*WEB["items"], el("구매하기", (300, 260, 40, 40))]}),
                      ("S5", "자리 80 35", {**WEB, "items": [*WEB["items"], el("구매하기", (260, 230, 120, 100)), el("계속", (300, 260, 40, 40), "StaticText")]}),
                      ("S6", "글자 그만 보기", {**WEB, "items": [*WEB["items"], el("구매하기", (330, 50, 60, 60)), el("계속", (350, 70, 20, 20), "StaticText")]})):
        p = w.project(팝업=(("이름", "알아보는 글자", "닫는 자리"), [("소식", "새 소식", how)]))
        eq((w.sim(n, now="웹", screens={"웹": s}).go("--project", p, "press 열기 → 보임 다음 화면", on=(n,)), "되돌리기 어려워" in w.out, w.touches(n)), (2, True, []), f"{how} 로 누를 것의 이름을 본다")
    wrap = lambda inner: {"items": [TEXT("새 소식"), el("계정 삭제", (90, 290, 220, 80)), inner], "tap": [[[90, 290, 310, 370], "처음"]]}
    p = w.project(팝업=(("이름", "알아보는 글자", "닫는 자리"), [("소식", "새 소식", "버튼 확인")]))
    for n, kind in (("S8", "StaticText"), ("S9", "Button")):
        eq((w.sim(n, now="창", screens={"창": wrap(el("확인", (150, 310, 60, 30), kind))}).go("--project", p, "press 열기 → 보임 다음 화면", on=(n,)), '"계정 삭제" 은 되돌리기 어려워' in w.out, w.touches(n)), (2, True, []), f"닫는 버튼({kind})을 위험한 버튼이 감쌈")
    ask = {"items": [el("새 소식", (50, 250, 300, 200), "Sheet"), el("계정 삭제", (90, 290, 220, 80)), el("허용 안 함", (150, 310, 60, 30), "StaticText")]}
    eq((w.sim("SB", now="창", screens={"창": ask}).go("press 열기 → 보임 다음 화면", on=("SB",)), "계정 삭제" in w.out, w.touches("SB")), (2, True, []), "표에 없는 창의 거절 버튼도 같다")
    w.sim("SA", now="창", screens={"창": wrap(el("확인", (150, 310, 60, 30), "StaticText"))})
    for opt in ("", " (길게)", " (두 번)"):
        eq((w.go(f"press 확인{opt} → 보임 홈", on=("SA",)), "계정 삭제" in w.out, w.touches("SA"), w.calls("axe tap", "SA")), (2, True, [], []), f"적은 이름을 위험한 버튼이 감쌈{opt}")
    eq(w.go("--approved", "계정 삭제", "--project", w.project("SA"), "press 확인 → 보임 홈", on=("SA",)), 0, "감싼 버튼을 짚어 승인하면 누른다")
    both = {**web, "words": web["words"] + "\n0.9 0.1 1 닫기"}
    eq(w.sim("S4", now="웹", screens={"웹": both}).go("--project", w.project(팝업=(("이름", "알아보는 글자", "닫는 자리"), [("소식", "새 소식", "글자 닫기")])), "press 열기 → 보임 다음 화면", on=("S4",)), 0, "똑같은 글자가 있으면 그것을 누른다")
    card = {**WEB, "items": [*WEB["items"], el("구매 안내", (100, 200, 300, 200), "Group"), el("계속", (300, 260, 40, 40))]}
    eq(w.sim("S7", now="웹", screens={"웹": card}).go("--project", w.project(팝업=(("이름", "알아보는 글자", "닫는 자리"), [("소식", "새 소식", "자리 80 35")])), "press 열기 → 보임 다음 화면", on=("S7",)), 0, "감싼 것이 누를 수 없는 묶음이면 그 이름으로 막지 않는다")


@case(COMMANDS, "바뀐-칸이-고른-칸인가")
def _(w):
    s = {"넣기": {"items": [el(None, (0, 100, 400, 40), "TextField", "이메일"), el(None, (0, 160, 400, 40), "TextField", "이름")]}}
    eq(w.sim(now="넣기", screens=s, cursor="이메일", flip=True).go("type 이름 = mina"), 2, "다른 칸에 들어가고 칸의 차례까지 바뀜")
    eq(w.sim("S3", now="넣기", screens=s, typed={"mina": "minq"}).go("type 이름 = mina", on=("S3",)), 2, "칸은 맞는데 다른 글자가 들어감")
    both = {"넣기": {"items": [*s["넣기"]["items"], el("별명", (0, 220, 400, 40), "StaticText"), el("별명 칸", (0, 260, 400, 40), "TextField", "이름")]}}
    eq(w.sim("S4", now="넣기", screens=both, only=1).go("type 이름 = mina", on=("S4",)), 0, "이름 있는 다른 칸의 값이 고른 칸의 안내 글자와 같아도 가린다")
    eq(w.sim("S2", now="넣기", screens=s, cursor="이름", flip=True).go("type 이름 = mina", on=("S2",)), 0, "맞는 칸에 들어가고 칸의 차례가 바뀜")


@case(COMMANDS, "누를-수-없음")
def _(w):
    s = {"items": [TEXT("홈"), el("열기", (100, 700, 100, 60), on=False), el("흐린 스위치", (0, 100, 100, 40), "Switch", "모름")]}
    w.sim(now="꺼진", screens={"꺼진": s})
    eq((w.go("press 열기 → 보임 다음 화면"), "꺼져 있어" in w.out, w.touches()), (2, True, []), "꺼진 버튼")
    eq((w.go("press 흐린 스위치 (스위치)"), "기대가 없다" in w.out, w.touches()), (3, True, []), "켜짐도 꺼짐도 아닌 스위치")
    eq((w.go("press 없는 것 → 보임 홈 둘"), "화면에 없다" in w.out), (2, True), "없다고 말한다")
    odd = {"items": [el("약관이 바뀌었습니다", (50, 300, 300, 200), "Sheet"), *HOME["items"]]}
    eq((w.sim("S2", screens={"다음": odd}).go("press 열기 → 보임 다음 화면", on=("S2",)), "누른 뒤 표에 없는 창" in w.out, len(w.touches("S2"))), (2, True, 1), "누르자 모르는 창이 뜨면 더 누르지 않는다")


@case(COMMANDS, "글자-넣는-칸")
def _(w):
    two = {"items": [el("가", (0, 100, 300, 40), "TextField", ""), el("나", (0, 200, 300, 40), "TextField", ""), *KEYS]}
    eq((w.sim(now="칸", screens={"칸": two}).go("type = 글"), "2곳" in w.out, w.calls("axe type")), (2, True, []), "칸이 둘인데 이름이 없음")
    one = lambda *more: {"items": [el("가", (0, 100, 300, 40), "TextField", ""), *KEYS, *more]}
    eq((w.sim("S2", now="칸", screens={"칸": one(el("닫기", (0, 60, 60, 40)))}).go("type = abc (내림)", on=("S2",)), "내릴 버튼" in w.out, len(w.touches("S2"))), (2, True, 1), "화면을 닫는 버튼은 자판을 내리는 버튼이 아니다")
    pad = [el(str(n), (n % 3 * 130, 590 + n // 3 * 54, 130, 54)) for n in range(10)] + [el("Delete", (260, 752, 130, 54))]
    digits = {"items": [el("번호", (0, 100, 300, 40), "TextField", ""), el("담기", (100, 610, 100, 40)), el("맨 아래", (100, 760, 100, 70)), el("삭제", (300, 300, 60, 40)), BOARD(572, [*pad, el("이동", (0, 752, 130, 54))]), el("늦게 읽힌 줄", (0, 650, 400, 40))]}
    eq((w.sim("S4", now="칸", screens={"칸": digits}).go("type 번호 = 12 (내림)", on=("S4",)), "내릴 버튼" in w.out), (2, True), "숫자 자판에는 스페이스가 없다")
    eq((w.go("press 담기 → 보임 다음 화면", on=("S4",)), "가려 있다" in w.out, len(w.touches("S4"))), (2, True, 1), "자판에 가린 버튼을 누르면 글쇠가 눌린다")
    eq((w.go("press 맨 아래 → 보임 다음 화면", on=("S4",)), "가려 있다" in w.out), (2, True), "글쇠와 겹치지 않아도 자판이 덮은 자리다")
    eq((w.go("press 늦게 읽힌 줄 → 보임 다음 화면", on=("S4",)), "가려 있다" in w.out), (2, True), "목록에서 자판보다 뒤에 나와도 자판이 덮은 자리다")
    eq((w.go("press 이동 → 보임 다음 화면", on=("S4",)), "가려 있다" in w.out), (1, False), "자판의 이동 글쇠")
    eq((w.go("press 3 → 보임 다음 화면", on=("S4",)), len(w.touches("S4")) > 1, "가려졌을 수" in w.out), (1, True, True), "글쇠는 누를 수 있다")
    month = {"items": [TEXT("달력"), el("담기", (100, 610, 100, 40)), el("삭제", (0, 100, 60, 40)), *pad[:10]], "tap": [[[100, 610, 200, 650], "다음"]]}
    eq(w.sim("S5", now="달", screens={"달": month}).go("press 담기 → 보임 다음 화면", on=("S5",)), 0, "날짜가 늘어선 화면은 자판이 아니다")
    own = {"items": [TEXT("비밀번호"), el("다음", (0, 752, 130, 54)), *pad[:10], el("삭제", (260, 752, 130, 54)), {**el(None, (0, 740, 400, 60), "Group"), "AXUniqueId": "inputView"}], "tap": [[[0, 752, 130, 806], "다음"]]}
    eq(w.sim("S6", now="숫자", screens={"숫자": own}).go("press 다음 → 보임 다음 화면", on=("S6",)), 0, "앱이 그린 숫자 버튼과 삭제는 자판이 아니고, 같은 식별자를 단 낮은 입력줄도 자판이 아니다")
    wheel = {"items": [el("담기", (100, 610, 100, 40)), BOARD(480, [el("가격순", (0, 540, 130, 200)), el("확인", (260, 540, 130, 200))])], "tap": [[[260, 540, 390, 740], "다음"]]}
    eq((w.sim("S7", now="판", screens={"판": wheel}).go("press 담기 → 보임 다음 화면", on=("S7",)), "가려 있다" in w.out, w.go("press 확인 → 보임 다음 화면", on=("S7",))), (2, True, 0), "앱이 만든 입력판도 앱의 버튼을 덮고, 그 안의 버튼은 누른다")
    eq((w.sim("S3", now="칸", screens={"칸": one(el("완료", (300, 520, 80, 30)))}).go("type = abc (내림)", on=("S3",)), "내려가지 않았다" in w.out), (2, True), "눌러도 자판이 남음")
    eq((w.sim("S8", now="칸", screens={"칸": one(el("계정 삭제", (280, 510, 120, 50)), el("완료", (300, 520, 80, 30), "StaticText"))}).go("type = abc (내림)", on=("S8",)), "계정 삭제" in w.out, len(w.touches("S8"))), (2, True, 1), "자판을 내리는 버튼을 위험한 버튼이 감쌈")


@case(COMMANDS, "손짓과-슬라이더")
def _(w):
    s = {"items": [TEXT("첫째"), el("밝기", (0, 100, 300, 40), "Slider", "0.1"), OPEN], "down": "다음", "drag": "다음", "gesture": "다음"}
    go = lambda *steps, **k: w.sim(now="첫", screens={"첫": s}, **k).go(*steps)
    eq(go("move 슬라이더 밝기 = 50", "check 값 밝기 = 0.5"), 0, "슬라이더의 값을 다시 읽는다")
    eq(go("move 슬라이더 밝기 = 50", stuck=True), 1, "움직이지 않은 슬라이더")
    eq((go("move 아래로 → 보임 다음 화면"), go("move 아래로 → 보임 엉뚱한 글")), (0, 1), "민 뒤의 기대")
    eq((go("move 위로"), "움직이지 않았다" in w.out), (2, True), "밀어도 그대로인 화면")
    eq((go("move 뒤로 → 보임 다음 화면"), go("move 벌리기 → 보임 다음 화면"), go("move 끌기 열기 => 첫째 → 보임 다음 화면")), (0, 0, 0), "뒤로, 벌리기, 끌기")
    for line in ("move 뒤로", "move 벌리기", "move 끌기 열기 => 첫째"):
        eq((w.sim(now="첫", screens={"첫": {"items": s["items"]}}).go(f"{line} → 보임 다음 화면"), "이 아니다" in w.out), (1, True), f"{line} 뒤에 화면이 그대로면 기대와 다름이다")
    go("move 끌기 열기 => 첫째 → 보임 다음 화면")
    yes("--start-x 150 --start-y 730 --end-x 200 --end-y 20" in w.calls("axe drag")[0], "끌기의 두 자리")


@case(COMMANDS, "앱-켜고-끄기")
def _(w):
    p = w.project()
    eq((w.sim().go("app 켜기"), "앱 이름을 모른다" in w.out), (3, True), "앱 이름이 없음")
    eq((w.go("log"), "앱 이름을 모른다" in w.out), (3, True), "로그를 볼 앱이 없음")
    eq((w.go("--project", p, "app 끄기"), w.state()["alive"]), (0, False), "끄기")
    eq((w.go("--project", p, "app 되돌리기"), "꺼져 있다" in w.out), (1, True), "꺼진 앱을 되돌렸다고 하지 않는다")
    eq((w.sim("S2", crash=True, late=999).go("--project", p, "app 켜기", on=("S2",)), "떠 있지 않다" in w.out), (1, True), "켜자마자 꺼지는 앱")
    eq((w.sim("S3", stuck=True).go("--project", p, "app 끄기", on=("S3",)), "꺼지지 않았다" in w.out), (1, True), "꺼지지 않는 앱")
    eq((w.go("--project", p, "app 뒤로", on=("S3",)), "가지 않았다" in w.out), (1, True), "홈으로 가지 않음")
    eq((w.sim("S4", frail=True).go("--project", p, "app 뒤로", on=("S4",)), "앱이 꺼졌다" in w.out), (1, True), "뒤로 보내자 꺼지는 앱")


@case(COMMANDS, "링크와-푸시")
def _(w):
    s, p, f = {"처음": {**HOME, "openurl": "다음", "push": "다음"}}, w.project(), w.write("push.json", "{}")
    eq(w.sim(screens=s).go("--project", p, "app 링크 demo://a → 보임 다음 화면"), 0, "링크로 열기")
    eq(w.sim().go("--project", p, "app 링크 demo://a → 보임 다음 화면"), 1, "도구는 성공이라는데 화면은 그대로")
    eq(w.sim(screens=s).go("--project", p, f"app 푸시 {f} → 보임 다음 화면"), 0, "푸시로 열기")
    eq((w.go("--project", p, "app 푸시 없는.json → 보임 다음 화면"), "푸시 파일이 없다" in w.out), (3, True), "없는 푸시 파일")


@case(COMMANDS, "설정마다-다시-읽기")
def _(w):
    p = w.project()
    for n, line in enumerate(("움직임줄이기 = 켬", "느린움직임 = 켬", "상태막대 = 고정", "저장값 안내봄 = 1")):
        eq(w.sim(f"A{n}").go("--project", p, f"set {line}", on=(f"A{n}",)), 0, line)
        eq(w.sim(f"B{n}", stuck=True).go("--project", p, f"set {line}", on=(f"B{n}",)), 1, f"{line} 이 먹지 않음")
    eq(w.go("--project", p, "set 상태막대 = 원래", "set 언어 = en", "app 켜기", "set 위치 = 37.5,127.0", "set 위치 = 끔", "set 권한 photos = 거절", on=("A2",)), 0, "다시 읽을 수 없는 설정")
    eq(w.state("A2")["bar"], "", "상태막대 되돌리기")
    calls = "\n".join(w.calls("", "A2"))
    eq((w.sim("C1", bar="8:00").go("set 상태막대 = 고정", on=("C1",)), w.state("C1")["bar"]), (2, "8:00"), "남이 고정해 둔 상태막대는 되돌릴 수 없어 바꾸지 않는다")
    eq((w.sim("C2", bar="8:00").go("set 상태막대 = 원래", on=("C2",)), "8:00" in w.out), (0, True), "지운 값을 알린다")
    eq([(w.go(f"set {x}", on=("A2",)), "앱 이름을 모른다" in w.out) for x in ("저장값 봄 = 1", "권한 photos = 허용")], [(3, True)] * 2, "어느 앱인지 모르면 이름 없는 곳에 쓰지 않는다")
    w.sim("C3", tough=True).go("app 켜기 com.example.app", "set 권한 photos = 허용", on=("C3",))
    yes("다시 켰다" not in w.out, "앱이 꺼지지 않았으면 다시 켰다고 하지 않는다")
    eq([x for x in ("-AppleLanguages (en)", "location A2 set 37.5,127.0", "location A2 clear", "privacy A2 revoke photos com.example.app") if x not in calls], [], "보내지 않은 것")
    eq((w.go("--project", p, "set 권한 photos = 아마", on=("A2",)), w.go("--project", p, "set 없는것 = 켬", on=("A2",))), (3, 3), "모르는 값과 모르는 설정")


@case(COMMANDS, "접는-기기")
def _(w):
    eq((w.sim(kind="iPhone-Duo").go("turn 접기", "shot 접힘"), w.go("turn 펴기", "shot 펼침")), (0, 0), "접고 펴기")
    eq([json.loads(w.file(f"{n}.json"))["conditions"]["접힘"] for n in ("접힘", "펼침")], ["접힘", "펼침"], "사진에 접힘을 적는다")
    eq((w.sim("S2", kind="iPhone-Duo", stuck=True).go("turn 접기", on=("S2",)), "그대로다" in w.out), (1, True), "접히지 않음")
    eq((w.go("turn 가로", on=("S2",)), "돌지 않았다" in w.out), (1, True), "돌지 않음")
    eq((w.sim("S3", kind="iPhone-Duo", dark=True).go("turn 가로", on=("S3",)), "켜진 화면을 읽지 못했다" in w.out), (2, True), "화면을 못 읽으면 맞다고 하지 않는다")


@case(COMMANDS, "펼친-가로")
def _(w):
    """펼치거나 돌린 뒤에는 뿌리 요소의 크기가 앞의 방향을 말한다. 켜진 화면의 크기를 따로 읽는다."""
    s = {"items": [TEXT("홈"), el("오른쪽 버튼", (600, 100, 100, 60))], "tap": [[(600, 100, 700, 160), "다음"]]}
    eq(w.sim(now="넓은", screens={"넓은": s}, kind="iPhone-Duo").go("turn 가로", "shot 가로", "press 오른쪽 버튼 → 보임 다음 화면"), 0, "오른쪽 끝의 것도 화면 안이다")
    eq([json.loads(w.file("가로.json"))["screen"][k] for k in "wh"], [800, 400], "켜진 화면의 크기")
    eq((w.go("turn 가로"), w.go("turn 세로"), [c.split()[2] for c in w.calls("axe rotate")]), (0, 0, ["right", "left"]), "이미 그 방향이면 돌리지 않는다")


@case(COMMANDS, "녹화-틀린-차례")
def _(w):
    eq((w.sim().go("rec 끝"), "돌고 있는 녹화가 없다" in w.out), (3, True), "시작하지 않은 녹화")
    eq((w.go("rec a", "rec b"), "이미 돌고" in w.out), (3, True), "두 번 시작함")
    eq((w.sim("S2", video="안 닫힘").go("rec c", "rec 끝", on=("S2",)), "닫히지 않았다" in w.out), (2, True), "닫히지 않은 파일")
    eq((w.go("shot v (영상)"), "기다릴 글자" in w.out), (3, True), "영상 화면에 기다릴 글자가 없음")


@case(COMMANDS, "안보임과-값")
def _(w):
    s = {"items": [TEXT("서울 날씨"), el("찾기", (0, 100, 300, 40), "TextField", "서울")]}
    go = lambda want: w.sim(now="칸", screens={"칸": s}).go("check " + want)
    eq([go(x) for x in ("안보임 부산", "안보임 날씨", "값 찾기 = 서울", "값 찾기 = 부산")], [0, 1, 0, 1], "안보임과 값")


@case(COMMANDS, "시뮬-창")
def _(w):
    os.makedirs(f"{w.d}/w/dev/x")
    os.makedirs(f"{w.d}/w/dev/Applications/DeviceHub.app")
    eq((w.sim().go("open"), "뜨지 않았다" in w.out), (2, True), "창이 뜨지 않음")
    w.write("w/window", "")
    eq((w.go("open"), "DeviceHub 이 떠 있다" in w.out), (0, True), "창이 뜸")


# ── 목록 ────────────────────────────────────────────────────────────────────

def verdict(w, item, name="tests"):
    row = next((r for r in w.file(f"{name}-result.md").split("\n") if r.startswith(f"| {item} ")), "")
    c = [x.strip() for x in row.split("|")]
    return (c[2], c[3]) if len(c) > 3 else ("", "")


def run_list(w, body, *extra, on=("S1",), project=None, name="tests"):
    return w.go("--project", project or w.project(), *extra, "do", w.write(f"{name}.md", body), on=on)


@case(LIST, "여섯-항목")
def _(w):
    rc = run_list(w.sim(), """# 시험
## T-01 연다
- press 열기 → 보임 다음 화면
- 사람이 볼 것: 간격
## T-02 기대가 틀림
- press 열기 → 보임 엉뚱한 글
## T-03 없는 버튼
- press 없는 버튼 → 보임 다음 화면
## T-04 처음부터 맞음
- press 열기 → 보임 홈
## T-05 로그인이 있어야 함
- 준비: 로그인
- check 보임 홈
## T-06 기다려도 안 나옴
- check 보임 없는 글
""")
    eq([verdict(w, f"T-0{n}")[0] for n in range(1, 7)], ["합격", "기대와 다름", "끝까지 못 감", "끝까지 못 감", "안 돌림", "기대와 다름"], "판정")
    yes("6개 가운데 합격 1, 기대와 다름 2, 끝까지 못 감 2, 안 돌림 1" in w.file("tests-result.md") and "사람이 볼 것 1가지: T-01 간격" in w.file("tests-result.md"), "세는 줄이나 사람이 볼 것")
    eq(rc, 1, "종료 코드")


@case(LIST, "팝업이-뜬-채로")
def _(w):
    pop = {"items": [el("새 소식", (50, 300, 300, 200), "Sheet"), el("닫기", (60, 440, 280, 40)), *HOME["items"]], "tap": [[[60, 440, 340, 480], "처음"]]}
    p = w.project(팝업=(("이름", "알아보는 글자", "닫는 자리"), [("소식", "새 소식", "버튼 닫기")]))
    eq(run_list(w.sim(screens={"창": pop}, start=["창"]), "## T-01 연다\n- press 열기 → 보임 다음 화면\n", project=p), 0, "창을 닫고 돌린다")
    yes("닫은 창: T-01 새 소식" in w.file("tests-result.md"), "닫은 창을 결과에 적는다")


@case(LIST, "읽기-실패-안보임")
def _(w):
    run_list(w.sim(broken=True), "## T-01 오류가 없다\n- check 안보임 오류\n")
    eq(verdict(w, "T-01")[0], "끝까지 못 감", "못 읽은 화면은 합격이 아니다")


@case(LIST, "이미-맞음")
def _(w):
    run_list(w.sim(), "## T-01 연다\n- press 열기 → 보임 홈\n")
    k, why = verdict(w, "T-01")
    yes(k == "끝까지 못 감" and "이미 맞음" in why, f"판정 {k} {why}")


@case(LIST, "두-번-중-한-번")
def _(w):
    slow = {"처음": {"items": HOME["items"]}, "된다": HOME}
    run_list(w.sim(screens=slow, start=["처음", "된다"]), "## T-01 연다\n- press 열기 → 보임 다음 화면\n")
    k, why = verdict(w, "T-01")
    yes(k == "기대와 다름" and "두 번 중 한 번" in why, f"한 번만 된 것은 합격이 아니다: {k} {why}")


@case(LIST, "서버-한-번만")
def _(w):
    dead = {"처음": {"items": HOME["items"]}}
    run_list(w.sim(screens=dead), "## T-01 보낸다\n- press 열기 (서버) → 보임 다음 화면\n")
    eq((w.state()["launches"], len(w.touches())), (1, 1), "서버에 보내는 항목은 다시 돌리지 않는다")


@case(LIST, "안-돌림")
def _(w):
    rc = run_list(w.sim(), "## T-01 로그인\n- 준비: 로그인\n- check 보임 홈\n## T-02 빼는 기기\n- 빼는 기기: iPhone 17\n- check 보임 홈\n")
    eq([verdict(w, "T-01")[0], verdict(w, "T-02")[0]], ["안 돌림", "안 돌림"], "판정")
    eq(rc, 2, "안 돌린 것이 있으면 통과가 아니다")


@case(LIST, "목록-점검")
def _(w):
    rc = run_list(w.sim(), "## T-01 기대 없음\n- press 열기\n## T-02 없는 명령\n- jump 열기 → 보임 홈\n## T-03 확인 없음\n- app 켜기\n## T-04 인자를 안 받는 명령\n- open 홈\n")
    yes(rc == 3 and all(f"T-0{n}" in w.out for n in (1, 2, 3, 4)), "틀린 곳을 한꺼번에 알리지 않는다")
    yes(not w.touches() and not w.file("tests-result.md"), "틀린 목록을 돌렸다")


@case(LIST, "승인-없는-위험")
def _(w):
    s = {"처음": PAY}
    body = "## T-01 산다\n- press 결제하기 → 보임 다음 화면\n"
    run_list(w.sim(screens=s), body, project=w.project("S1"))
    eq((verdict(w, "T-01")[0], w.touches()), ("안 돌림", []), "승인 없는 항목")
    eq(run_list(w, body, "--approved", "T-01", project=w.project("S1")), 0, "항목 번호로 승인")


@case(LIST, "설정-되돌림")
def _(w):
    eq(run_list(w.sim(), "## T-01 어두운 화면\n- 준비: set 다크 = 켬\n- check 보임 홈\n"), 0, "설정을 바꾼 항목")
    eq((w.state()["ui"]["appearance"], len(w.calls("appearance dark"))), ("light", 1), "바꿨다가 되돌린다")
    eq(run_list(w.sim("S7", ui={"appearance": "dark", "content_size": "large", "increase_contrast": "enabled"}), "## T-01 밝고 큰 글자\n- 준비: set 다크 = 끔; set 글자크기 = small; set 대비 = 끔\n- check 보임 홈\n", on=("S7",)), 0, "어둡던 기기")
    eq((w.state("S7")["ui"], len(w.calls("content_size small", "S7"))), ({"appearance": "dark", "content_size": "large", "increase_contrast": "enabled"}, 1), "기본값이 아니라 원래 값으로 되돌린다")
    was = {"motion": "on", "slowmo": "1", "kept": {"봄": "1"}, "types": {"봄": "boolean"}}
    body = "## T-01 이미 켜져 있던 것\n- 준비: set 움직임줄이기 = 켬; set 느린움직임 = 켬; set 저장값 봄 = 0\n- check 보임 홈\n"
    eq(run_list(w.sim("S2", **was), body, on=("S2",)), 0, "이미 켜져 있던 설정")
    eq({k: w.state("S2")[k] for k in was}, was, "반대 값이 아니라 원래 값과 종류로 되돌린다")
    run_list(w.sim("S4", **was), body.replace("봄 = 0", "봄 = 1"), on=("S4",))
    eq((w.state("S4")["kept"], w.state("S4")["types"]), (was["kept"], was["types"]), "같은 값을 넣었어도 종류까지 되돌린다")
    run_list(w.sim("S5", bar="9:41"), "## T-01 막대\n- 준비: set 상태막대 = 고정; set 위치 = 37.5,127.0\n- check 보임 홈\n", on=("S5",))
    eq((w.state("S5")["bar"], "T-01: 위치" in w.file("tests-result.md")), ("9:41", True), "내가 고정하지 않은 막대는 지우지 않고, 전 값을 모르는 위치는 알린다")
    eq((w.sim("S6", bar="19:41").go("set 상태막대 = 고정", on=("S6",)), w.state("S6")["bar"]), (2, "19:41"), "19:41 은 9:41 이 아니다")
    eq(run_list(w.sim("S3", **{**was, "types": {"봄": "array"}}), body, on=("S3",)), 2, "되돌릴 수 없는 종류")
    eq(w.state("S3")["kept"]["봄"], "1", "되돌릴 수 없으면 바꾸지 않는다")


@case(LIST, "권한은-되돌리지-못함")
def _(w):
    eq(run_list(w.sim(), "## T-01 사진\n- 준비: set 권한 photos = 허용\n- check 보임 홈\n"), 0, "권한을 바꾼 항목")
    yes("되돌리지 못한 것: T-01: 권한 photos" in w.file("tests-result.md"), "되돌리지 못한 권한을 알린다")
    run_list(w.sim("S2", once="light"), "## T-01 사진\n- 준비: set 다크 = 켬; set 권한 photos = 허용\n- press 없는것 → 보임 다음 화면\n", on=("S2",))
    yes("T-01: 다크" in w.file("tests-result.md") and "권한 photos" in w.file("tests-result.md"), "두 번 돌리면 앞 실행에서 못 되돌린 것도 남긴다")


@case(LIST, "폴더가-든-번호")
def _(w):
    eq((run_list(w.sim(), "## ../T-01 연다\n- press 없는것 → 보임 홈\n"), os.path.exists(f"{w.d}/T-01-fail.png")), (3, False), "번호가 사진 이름이 되므로 폴더를 적지 못한다")


@case(LIST, "앱-꺼짐은-다름")
def _(w):
    s = {"처음": {"items": HOME["items"], "tap": [[OPEN_AT, "죽음"]]}}
    run_list(w.sim(screens=s), "## T-01 연다\n- press 열기 → 보임 다음 화면\n")
    k, why = verdict(w, "T-01")
    yes(k == "기대와 다름" and "앱이 꺼졌다" in why, f"판정 {k} {why}")


SHOTS = "| 파일 | 짝 | 빌드 | 화면 | 들어가는 길 | 상태 | 기기 |\n|---|---|---|---|---|---|---|\n"


@case(LIST, "찍을-목록")
def _(w):
    a = w.bundle("a.app", "one")
    rows = SHOTS + "| home-after | home-before | 이후 | 홈 | 앱 실행 | 보임 홈 | 400pt |\n| next | - | - | 다음 | press 열기 → 보임 다음 화면 | 글이 길 때 | - |\n"
    eq(run_list(w.sim(app=a), rows, "--build", f"이후={a}", name="shots"), 0, "찍을 목록")
    body = w.file("shots-result.md")
    yes(os.path.isfile(f"{w.d}/out/home-after.png") and w.file("next.json"), "사진이나 이름 목록이 없다")
    old = os.path.getmtime(f"{w.d}/out/home-after.png")
    yes("| 결과 | 실제 조건 |" in body and body.count("| 찍음 |") == 2 and "상태는 기계로 확인하지 않음" in body, "결과 칸")
    run_list(w, rows, "--build", f"이후={a}", name="shots")
    eq(w.file("shots-result.md").count("이미 있음"), 2, "있는 사진은 다시 찍지 않는다")
    yes("빌드 " in w.file("shots-result.md") and "모름 |" not in w.file("shots-result.md"), "그때 찍은 조건을 옮겨 적는다")
    run_list(w, SHOTS + "| next | - | - | 다음 | press 열기 → 보임 다음 화면 | - | 375pt |\n", name="shots")
    yes("다른 조건" in w.file("shots-result.md"), "같은 이름의 사진이 다른 폭의 것")
    run_list(w, rows.replace("보임 홈", "보임 다음 화면"), "--build", f"이후={a}", name="shots")
    yes("다른 화면이나 상태" in w.file("shots-result.md"), "상태를 바꿔 부탁하면 옛 사진을 그 상태의 것이라 하지 않는다")
    run_list(w, rows.replace("앱 실행", "set 다크 = 켬"), "--build", f"이후={a}", name="shots")
    eq((w.file("shots-result.md").count("이미 있음"), "다른 화면이나 상태나 길" in w.file("shots-result.md")), (1, True), "길에서 설정을 바꿔 부탁하면 옛 사진을 쓰지 않는다")
    way = lambda how: w.project(화면까지_가는_길=(("화면", "가는 길", "도착 글자"), [("상세", how, "다음 화면")]))
    bare = SHOTS + "| detail | - | - | 상세 | - | - | - |\n"
    eq([(run_list(w, bare, project=way(how), name="shots"), w.file("shots-result.md").count(word)) for how, word in (("press 열기 → 보임 다음 화면", "| 찍음"), ("press 열기 → 보임 다음 화면", "이미 있음"), ("set 다크 = 켬; press 열기 → 보임 다음 화면", "나 길로"))],
       [(0, 1), (0, 1), (2, 1)], "길을 비우면 프로젝트 파일의 길로 견준다")
    far = lambda how, end: w.project(화면까지_가는_길=(("화면", "가는 길", "도착 글자"), [("중간", how, end), ("끝", "go 중간", "다음 화면")]))
    press, dark, via = "press 열기 → 보임 다음 화면", "set 다크 = 켬; press 열기 → 보임 다음 화면", SHOTS + "| via | - | - | 끝 | go 중간 | - | - |\n"
    again = lambda want: (run_list(w, via.replace("via", "want").replace("go 중간", "go 중간 → " + want), project=far(press, "다음 화면"), name="shots"), w.file("shots-result.md").count("나 길로"))
    eq((again("보임 다음 화면"), again("보임 ~다음")), ((0, 0), (2, 1)), "`go` 에 붙인 기대가 바뀌어도 다른 길이다")
    for rows2, end in ((bare.replace("detail", "far").replace("상세", "끝"), "far"), (via, "via")):
        got = [(run_list(w, rows2, project=far(how, goal), name="shots"), w.file("shots-result.md").count(word)) for how, goal, word in ((press, "다음 화면", "| 찍음"), (press, "다음 화면", "이미 있음"), (dark, "다음 화면", "나 길로"), (press, "다음", "나 길로"))]
        eq(got, [(0, 1), (0, 1), (2, 1), (2, 1)], f"길 안의 `go` 가 가리키는 길과 도착 글자가 바뀌면 옛 사진을 쓰지 않는다: {end}")
    j, was = f"{w.d}/out/home-after.json", w.file("home-after.json")
    for bad in (was.replace('"w": 400,', '"w": [400],'), was.replace('"w": 400,', '"w": "넓음",'), was.replace('"w": 400,', '"w": "400",'), was.replace('"w": 400,', '"w": 1e999,'), was.replace('"asked": {', '"asking": {'), "[]", '{"screen": [], "conditions": {}}'):
        with open(j, "w") as f:
            f.write(bad)
        rc = run_list(w, rows, "--build", f"이후={a}", name="shots")
        eq((rc, w.file("shots-result.md").count("못 찍음"), w.file("shots-result.md").count("이미 있음")), (2, 1, 1), f"조건 파일이 깨진 줄만 못 찍는다 {bad[:60]}")
        yes(bad != was, "깨뜨린 것이 없다")
    with open(j, "w") as f:
        f.write(was)
    b = w.bundle("b.app", "two")
    eq(run_list(w.sim(app=b), rows, "--build", f"이후={b}", name="shots"), 2, "같은 이름의 사진이 다른 빌드의 것")
    eq((w.file("shots-result.md").count("이미 있음"), "다른 조건" in w.file("shots-result.md"), os.path.getmtime(f"{w.d}/out/home-after.png")), (1, True, old), "옛 사진을 새 빌드의 것이라 하지 않고 덮지도 않는다")
    os.remove(f"{w.d}/out/next.json")
    run_list(w, rows, "--build", f"이후={b}", name="shots")
    yes("조건을 적은 파일이 없거나" in w.file("shots-result.md"), "조건을 모르는 사진")


@case(LIST, "맞는-시뮬-고르기")
def _(w):
    a = w.bundle("a.app", "one")
    row = SHOTS + "| x | - | 이후 | 홈 | 앱 실행 | 보임 홈 | 375pt |\n"
    eq(run_list(w.sim(app=a).sim("S2", app=a, size=[375, 800]), row, "--build", f"이후={a}", on=("S1", "S2"), name="shots"), 0, "빌드와 폭이 모두 맞는 쪽에서 찍는다")
    eq(json.loads(w.file("x.json"))["screen"]["w"], 375, "찍은 폭")
    eq(run_list(w.sim("S4", size=[844, 390]).sim("S5", size=[390, 844]), SHOTS + "| v | - | - | 홈 | 앱 실행 | 보임 홈 | 390pt |\n", on=("S4", "S5"), name="shots"), 0, "높이만 맞는 시뮬이 앞에 있어도 폭이 맞는 쪽에서 찍는다")
    eq(run_list(w.sim("S6", size=[390, 844]).sim("S7", kind="iPhone-Duo"), SHOTS + "| u | - | - | 홈 | turn 가로 | 보임 홈 | 800pt |\n", on=("S6", "S7"), name="shots"), 0, "돌리면 폭이 맞는 시뮬도 고른다")
    eq(run_list(w.sim("S8", size=[390, 844]).sim("S9", broken=True), SHOTS + "| t | - | - | 홈 | 앱 실행 | 보임 홈 | 390pt |\n", on=("S9", "S8"), name="shots"), 0, "앞의 시뮬을 못 읽어도 맞는 쪽에서 찍는다")
    lost = f"{w.d}/gone.app"
    for n, on in enumerate((("G1", "G2"), ("G2", "G1"))):
        eq(run_list(w.sim("G1", app=a).sim("G2", app=lost), SHOTS + f"| g{n} | - | 이후 | 홈 | 앱 실행 | 보임 홈 | 400pt |\n", "--build", f"이후={a}", on=on, name="shots"), 0, "한쪽의 앱을 못 읽어도 빌드와 폭이 맞는 쪽에서 찍는다")
    w.sim("H1", app=a).sim("H2", app=a)
    w.write("runs/sim/H1", "다른 세션")
    eq((run_list(w, SHOTS + "| h | - | - | 홈 | 앱 실행 | 보임 홈 | - |\n", on=("H1", "H2"), name="shots"), [c for c in w.calls(name="H1")]), (0, []), "다른 작업이 쓰는 시뮬은 건드리지 않고 남은 쪽에서 찍는다")
    b, mark = w.bundle("b.app", "two"), lambda n: w.file(f"../runs/sim/{n}")
    w.sim("K1", app=b).sim("K2", app=a).sim("K3", app=b).go("check 보임 홈", on=("K3",))
    got = [run_list(w, row.replace("| x |", f"| k{n} |").replace("375pt", "400pt"), "--build", f"이후={a}", on=on, name="shots") for n, on in enumerate((("K1", "K2"), ("K3", "K2")))]
    eq((got, mark("K1") == "", mark("K2") != "", mark("K3") != ""), ([0, 0], True, True, True), "고르지 않은 시뮬은 놓고, 고른 것과 앞에서 쓰던 것은 그대로 둔다")
    w.sim("K4", size=[844, 390]).sim("K5", size=[390, 844])
    run_list(w, SHOTS + "| k5 | - | - | 홈 | 앱 실행 | 보임 홈 | 390pt |\n", on=("K4", "K5"), name="shots")
    eq((mark("K4") == "", mark("K5") != ""), (True, True), "폭이 덜 맞아 남겨 둔 후보도 놓는다")
    w.sim("K6", app=b).sim("K7", app=b)
    eq((run_list(w, row.replace("| x |", "| k6 |"), "--build", f"이후={a}", on=("K6", "K7"), name="shots"), mark("K6"), mark("K7")), (2, "", ""), "모두 탈락해도 놓는다")
    import sim_list
    left, size = [], types.SimpleNamespace(w=390, h=844)
    fake = [types.SimpleNamespace(own=lambda: True, read=lambda: size, free=lambda n=n: left.append(n), n=n) for n in "ab"]
    eq((sim_list.choose(fake, "", "", 844).n, left), ("a", ["b"]), "고른 시뮬은 놓았다가 다시 얻지 않는다. 그 사이에 다른 작업이 가져갈 수 있다")
    eq(run_list(w.sim("S3"), SHOTS + "| y | - | - | 홈 | 앱 실행 | 보임 홈 | 800pt |\n", on=("S3",), name="shots"), 2, "높이가 같은 것은 폭이 맞는 것이 아니다")
    eq((run_list(w, SHOTS + "| z | - | - | 상세 | - | - | - |\n", on=("S3",), name="shots"), "가는 길" in w.file("shots-result.md")), (2, True), "가는 길을 모르면 첫 화면을 그 이름으로 찍지 않는다")


@case(LIST, "빌드-없음")
def _(w):
    a, b = w.bundle("a.app", "one"), w.bundle("b.app", "two")
    row = SHOTS + "| x | - | 이전 | 홈 | 앱 실행 | - | - |\n"
    eq(run_list(w.sim(app=a), row, name="shots"), 2, "받지 못한 빌드")
    eq(run_list(w, row, "--build", f"이전={b}", name="shots"), 2, "깔린 앱이 다른 빌드")
    yes("그 빌드가 없음" in w.file("shots-result.md") and not os.path.exists(f"{w.d}/out/x.png"), "다른 빌드를 찍었다")


@case(LIST, "못-찍는-줄")
def _(w):
    rows = SHOTS + "| wide | - | - | 홈 | 앱 실행 | - | 375pt |\n| route | - | - | 다음 | 누르기 열기 | - | - |\n"
    eq(run_list(w.sim(), rows, name="shots"), 2, "폭이 다른 기기와 모르는 길")
    body = w.file("shots-result.md")
    yes("화면 폭이 400pt 다" in body and "누르기" in body and body.count("못 찍음") == 2, "못 찍은 까닭")
    yes(not os.path.exists(f"{w.d}/out/wide.png") and not os.path.exists(f"{w.d}/out/route.png"), "다른 조건으로 찍었다")
    eq((run_list(w, rows, on=("S9",), name="shots"), "ready 로 준비한다" in w.out), (2, True), "없는 시뮬")
    eq((run_list(w, SHOTS + "| x | - | - | 홈 | 앱 실행 |\n", name="shots"), "칸 수가" in w.out), (3, True), "칸이 모자란 줄")
    eq((run_list(w, SHOTS + "| q | - | - | 홈 | 앱 실행 | 값 담은 수 | - |\n", name="shots"), "값 기대는" in w.file("shots-result.md")), (2, True), "틀린 상태 칸을 말없이 버리지 않는다")
    eq((run_list(w, "| 빌드 | 뜻 |\n|---|---|\n| 이후 | 고친 판 |\n\n" + SHOTS + "| r | - | - | 홈 | set 권한 photos = 허용 | 보임 홈 | - |\n", name="shots"), "되돌리지 못함: 권한 photos" in w.file("shots-result.md")), (0, True), "다른 표가 앞에 있어도 읽고, 되돌리지 못한 것을 적는다")


@case(LIST, "두-대-따로-적기")
def _(w):
    w.sim("S1").sim("S2", screens={"처음": {"items": [TEXT("홈")]}})
    eq(run_list(w, "## T-01 연다\n- press 열기 → 보임 다음 화면\n", on=("S1", "S2")), 2, "한 대만 됨")
    body = re.split(r"^## ", w.file("tests-result.md"), flags=re.M)
    yes(len(body) == 3 and "| 합격 |" in body[1] and "| 끝까지 못 감 |" in body[2], "시뮬마다 표를 따로")


def one(item):
    name, fn = item
    with tempfile.TemporaryDirectory(prefix="fz-sim-test.") as d:
        w = World(os.path.realpath(d))
        try:
            fn(w)
            return True, f"OK {name}"
        except AssertionError as e:
            return False, f"FAIL {name} {e} | {getattr(w, 'out', '')[-300:]!r}"
        except (OSError, ValueError, KeyError, IndexError, subprocess.TimeoutExpired) as e:
            return False, f"FAIL {name} {type(e).__name__} {str(e)[:200]} | {getattr(w, 'out', '')[-300:]!r}"


def main(argv):
    table = {"commands": COMMANDS, "list": LIST}.get(argv[0] if argv else "")
    if not table:
        print(__doc__)
        return 3
    todo = {k: v for k, v in table.items() if not argv[1:] or k in argv[1:]}
    with concurrent.futures.ThreadPoolExecutor(6) as ex:
        got = list(ex.map(one, todo.items()))
    print("\n".join(line for _, line in got))
    return 0 if got and all(ok for ok, _ in got) else 1


if __name__ == "__main__":
    sys.path.insert(0, HERE)
    sys.exit(main(sys.argv[1:]))
