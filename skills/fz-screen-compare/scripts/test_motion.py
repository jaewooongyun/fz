#!/usr/bin/env python3
"""움직임 GIF 의 시험. 장면은 그때 그리고 몇 pt 움직였는지 미리 정한다. 도구가 잰 값과 만든 GIF 의 화소를 함께 본다. 사례마다 `OK` · `FAIL` · `UNRUN` 한 줄."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor

try:
    from PIL import Image, ImageDraw
except ImportError:
    Image = None

HERE = os.path.dirname(os.path.realpath(__file__))
TOOL = os.path.join(HERE, "motion.py")
sys.path.insert(0, HERE)
import motion  # noqa: E402

CASES = {}
case = lambda name: lambda fn: CASES.setdefault(name, fn)
HAS_FONT = any(__import__("glob").glob(g, recursive=True) for g in motion.FONTS)
W, H = 200, 120
SWIFT = bool(shutil.which("xcrun")) and subprocess.run(["xcrun", "--sdk", "macosx", "--find", "swiftc"], capture_output=True).returncode == 0   # xcrun 만 있고 개발 도구가 없는 맥도 있다


class Unrun(Exception):
    """이 컴퓨터에서 돌릴 수 없는 사례."""


def has(colors, c):
    """GIF 는 색을 256개로 줄이므로 아주 가까운 색까지 같은 것으로 본다."""
    return any(max(abs(a - b) for a, b in zip(c, x)) <= 4 for x in colors)


def eq(got, want, what):
    if got != want:
        raise AssertionError(f"{what}: {got!r} 인데 {want!r} 이어야 한다")


def clip(d, name, k, path, back=(250, 250, 250), card=(30, 90, 200), ink=("white", (240, 200, 40))):
    """폭 200pt 화면에서 줄무늬 카드(40x30)가 움직인다. path 는 [(초, 카드의 왼쪽과 위 또는 없음, 바탕색)]. 아래에 멈춘 막대가 있다."""
    os.makedirs(f"{d}/{name}")
    with open(f"{d}/{name}/times.txt", "w", encoding="utf-8") as f:
        for i, (t, at, *other) in enumerate(path):
            im = Image.new("RGB", (W * k, H * k), *(other or [back]))
            g = ImageDraw.Draw(im)
            g.rectangle((0, 100 * k, W * k, 120 * k), (60, 60, 70))
            if at:
                x, y = at
                g.rectangle((x * k, y * k, (x + 40) * k - 1, (y + 30) * k - 1), card)
                g.rectangle(((x + 6) * k, (y + 8) * k, (x + 24) * k, (y + 12) * k), ink[0])
                g.rectangle(((x + 6) * k, (y + 18) * k, (x + 32) * k, (y + 22) * k), ink[1])
            im.save(f"{d}/{name}/{i:05d}.png")
            print(f"{i:05d}.png {t:.4f}", file=f)


def slide(start=1.0, x0=10, dx=10, n=8, y=20, dy=0):
    """start 에 움직이기 시작해 60분의 1초마다 dx, dy 씩 n 번."""
    return [(0, (x0, y))] + [(start + (i - 1) / 60, (x0 + dx * i, y + dy * i)) for i in range(1, n + 1)]


def look(d, name, *more, scale="2"):
    """찾은 움직임. 못 찾으면 까닭."""
    r = subprocess.run([sys.executable, "-B", TOOL, "look", f"{d}/{name}", f"{d}/look", "--scale", scale, *more], capture_output=True, text=True, timeout=240)
    return json.loads(r.stdout)["moves"] if r.returncode == 0 else r.stderr.strip()


def spec(rows=(("지금", "a", 2),), marks=None, **k):
    return {"title": "카드가 옮겨 가는 움직임", "rows": [{"label": n, "src": s, "scale": q, "crop": [0, 0, W, H]} for n, s, q in rows],
            "marks": [{"id": "card", "type": "box", "at": [8, 18, 52, 52], "label": "카드가 움직인 거리"}] if marks is None else marks, **k}


def run(d, s, *a, env=None):
    with open(f"{d}/m.json", "w", encoding="utf-8") as f:
        json.dump(s, f, ensure_ascii=False)
    r = subprocess.run([sys.executable, "-B", TOOL, "draw", f"{d}/m.json", f"{d}/out.gif", *a], capture_output=True, text=True, timeout=100, env={**os.environ, **(env or {})})
    return r.returncode, json.loads(r.stdout) if r.returncode == 0 else None, r.stderr


def good(d, s):
    rc, r, err = run(d, s)
    if rc:
        raise AssertionError(f"만들지 못했다: rc={rc} {err[-300:]}")
    return r


def stops(d, s, code, word):
    rc, _, err = run(d, s)
    eq((rc, word in err, os.path.exists(f"{d}/out.gif")), (code, True, False), f"멈추는 까닭({err.strip()[-160:]})")


GAP = {"id": "floor", "type": "gap", "from": "card.bottom", "to": 100, "label": "막대까지"}


@case("움직인-거리")
def _(d):
    clip(d, "a", 2, slide())
    v = good(d, spec())["values"][0]
    m = v["marks"]["card"]
    eq((m["first"], m["last"], m["lost"]), (0, 80, 0), "10pt 씩 여덟 번이면 80pt 다")
    eq((v["start"], v["seconds"]), (.98, .13), "시작한 때와 걸린 때")


@case("간격과-가장-작은-값")
def _(d):
    clip(d, "a", 3, slide(dx=0, dy=6))   # 아래 변이 50 에서 98 로 내려간다. 막대는 100 에 있다
    card = {"id": "card", "type": "box", "at": [10, 20, 50, 50]}
    r = good(d, spec((("지금", "a", 3),), [card, {**GAP, "min": 10}]))["values"][0]["marks"]["floor"]
    eq((r["first"], r["last"], r["min"], r["under"], "unsure" in r), (50, 2, 2, 2, False), "막대까지의 간격과 10pt 보다 좁은 장면 수")
    inner = {**card, "track": [15, 26, 44, 44]}
    eq(good(d, spec((("지금", "a", 3),), [inner, {**GAP, "min": 10}]))["values"][0]["marks"]["floor"], r, "안쪽 글자를 따라가도 요소의 끝에서 잰다")


@case("가장-좁은-때를-놓쳤을-수-있음")
def _(d):
    clip(d, "a", 2, [(0, (10, 65)), (1, None), *[(1 + i / 60, (10, 65 - 5 * i)) for i in range(1, 6)]])   # 가장 낮은 자리에서 나타나 올라간다
    r = good(d, spec(marks=[{"id": "card", "type": "box", "at": [8, 38, 52, 72], "seen": "end"}, GAP]))["values"][0]["marks"]["floor"]
    clip(d, "b", 2, [(0, (10, 40)), (1, None), *[(1 + i / 60, (10 + 5 * i, 40)) for i in range(1, 6)]])
    same = good(d, spec((("지금", "b", 2),), [{"id": "card", "type": "box", "at": [33, 38, 77, 72], "seen": "end"}, GAP]))["values"][0]["marks"]["floor"]
    eq((r["lost"], r["unsure"], same["lost"], "unsure" in same), (1, True, 1, False), "가장 좁은 장면 옆이 못 찾은 장면이면 알린다. 간격이 내내 같으면 알리지 않는다")
    eq([motion.hidden(v) for v in ([30, None, 10, 10], [30, None, 20, 10, 10], [12, None, 12, 12], [None, 12, 12], [30, 10, None], [5, 9])], [True, False, False, False, True, False], "튀어 넘고 멈추는 움직임도 알린다")


@case("사라지면-수치를-그리지-않는다")
def _(d):
    clip(d, "a", 2, slide(n=4) + [(1.0667, None), (1.0833, None), (1.1, (90, 60))])
    m = good(d, spec(marks=[{"id": "card", "type": "box", "at": [8, 18, 52, 52]}, GAP]))["values"][0]["marks"]
    eq((m["card"]["lost"], m["floor"]["lost"], m["card"]["max"]), (2, 2, 80), "카드가 없는 두 장면은 찾지 못한 것이다")
    faint = (215, 215, 215)   # 바탕과 비슷한 옅은 글자
    clip(d, "b", 2, slide(n=4) + [(1.0667, None), (1.0833, None)], card=(250, 250, 250), ink=(faint, faint))
    m = good(d, spec((("지금", "b", 2),), [{"id": "text", "type": "box", "at": [14, 26, 44, 44]}]))["values"][0]["marks"]["text"]
    eq((m["last"], m["lost"]), (40, 2), "옅은 글자가 사라지면 빈 자리를 그 글자로 보지 않는다")


@case("끝에만-있는-것")
def _(d):
    clip(d, "a", 2, [(0, None), (1.0, None), (1.0167, (150, 20)), (1.0333, (110, 20)), (1.05, (80, 20)), (1.0667, (60, 20))])
    m = good(d, spec(marks=[{"id": "card", "type": "box", "at": [58, 18, 102, 52], "seen": "end"}]))["values"][0]["marks"]["card"]
    eq((m["first"], m["last"], m["lost"]), (90, 0, 2), "들어오는 것은 끝난 자리에서 거꾸로 따라간다")


@case("느린-꼬리")
def _(d):
    a = slide(n=8)
    clip(d, "a", 2, [(*a[0], (40, 40, 40)), *a[1:], (a[-1][0] + .4, (90.5, 20))])   # 화면이 밝아지며 옮겨 가고, 다 온 것 같은데 0.4초 뒤에 0.5pt 를 더 간다
    v = good(d, spec(marks=[{"id": "card", "type": "box", "at": [10, 20, 50, 50]}]))["values"][0]
    eq((v["marks"]["card"]["last"], v["seconds"] < .3), (80.5, True), "멈춘 값은 다 멈춘 뒤의 장면에서 잰다")
    look(d, "a")
    eq(Image.open(f"{d}/look/1-end.png").tobytes(), Image.open(f"{d}/a/{len(a):05d}.png").tobytes(), "look 이 주는 끝 사진도 그 장면이다")


@case("전후와-배율")
def _(d):
    clip(d, "a", 2, slide(start=.5, n=4))
    clip(d, "b", 3, slide(start=1.5, n=8, x0=20))
    s = spec((("수정 전", "a", 2), ("수정 후", "b", 3)), [{"id": "card", "type": "box"}])
    s["rows"][0]["at"], s["rows"][1]["at"] = {"card": [8, 18, 52, 52]}, {"card": [18, 18, 62, 52]}   # 처음 자리가 줄마다 다르다
    r = good(d, s)
    eq([(v["row"], v["marks"]["card"]["last"]) for v in r["values"]], [("수정 전", 40), ("수정 후", 80)], "배율이 달라도 pt 로 같은 자다")
    eq(r["size"][0], 880, "폭")


@case("GIF-의-색과-길이")
def _(d):
    clip(d, "a", 2, slide())
    r = good(d, spec(marks=[{"id": "card", "type": "box", "at": [8, 18, 52, 52], "label": "카드"}, GAP, {"id": "mid", "type": "line", "axis": "x", "at": 100}], steps=[{"caption": "누름", "tap": [30, 80]}]))
    im, total, seen = Image.open(f"{d}/out.gif"), 0, []
    for i in range(im.n_frames):
        im.seek(i)
        total += im.info["duration"]
        seen.append({c for _, c in im.convert("RGB").getcolors(1 << 20)})
    eq((r["speed"], round(total / 1000, 1), r["seconds"]), (.25, 2.2, 2.2), "0.13초를 네 배로 늘이고 앞뒤에 머문다")
    eq([has(seen[0], c) for c in (motion.LINE, motion.TOUCH)], [True, True], "누른 자리는 움직이기 전에 보인다")
    eq([has(s, motion.TOUCH) for s in seen[1:]], [False] * (len(seen) - 1), "움직이는 동안에는 누른 자리가 없다")
    eq([has(seen[-1], c) for c in (motion.LINE, motion.BOX, motion.GAP)], [True] * 3, "안내선의 색이 뭉치지 않는다")
    eq((r["bytes"] <= motion.LIMIT, os.path.exists(r["keys"]), json.load(open(f"{d}/out.json", encoding="utf-8"))["values"] == r["values"]), (True, True, True), "크기, 다섯 장면 그림, 잰 값 파일")


@case("여러-번의-움직임")
def _(d):
    a = slide(n=4)
    clip(d, "a", 2, a + [(t + 2, (x + 40, y)) for t, (x, y) in a[1:]])
    two = [{"id": "card", "type": "box", "at": [8, 18, 52, 52]}, {"id": "again", "type": "box", "at": [48, 18, 92, 52], "step": 2}]
    eq([(v["step"], v["start"], [m["last"] for m in v["marks"].values()]) for v in good(d, spec(marks=two))["values"]], [(1, .98, [40]), (2, 2.98, [40])], "멈춘 사이로 갈라 따로 잰다")
    os.remove(f"{d}/out.gif")
    stops(d, spec(marks=[{**two[0], "step": 3}]), 1, "움직임은 2번")
    eq(([m["start"] for m in look(d, "a")], sorted(os.listdir(f"{d}/look"))), ([.98, 2.98], ["1-end.png", "1-start.png", "2-end.png", "2-start.png"]), "look 의 시작과 사진")
    eq([m["start"] for m in look(d, "a", "--start", "2")], [2.98], "볼 때만 본다")
    stops(d, spec(marks=[two[0], two[1], {**GAP, "step": 2}]), 1, "같은 step")


@case("가린-자리")
def _(d):
    clip(d, "a", 2, slide())
    s = spec(marks=[])
    s["rows"][0]["mask"] = [[0, 0, 200, 60]]
    stops(d, s, 2, "움직임을 찾지 못했다")
    eq(look(d, "a", "--mask", "0,0,200,60"), "움직임을 찾지 못했다", "look 에서도 가린다")


@case("잴-수-없음")
def _(d):
    clip(d, "a", 2, slide())
    clip(d, "still", 2, [(0, (10, 20)), (1, (10, 20))])
    clip(d, "one", 2, [(0, (10, 20))])
    stops(d, spec((("지금", "still", 2),)), 2, "움직임을 찾지 못했다")
    stops(d, spec((("지금", "one", 2),)), 2, "1장뿐")
    stops(d, spec((("지금", "none", 2),)), 1, "영상이 없다")
    stops(d, spec(marks=[{"id": "card", "type": "box", "at": [120, 60, 160, 90]}]), 1, "밋밋하다")
    stops(d, {**spec(), "speed": .002}, 1, "초를 넘는다")


@case("명세가-틀림")
def _(d):
    clip(d, "a", 2, slide())
    box = {"id": "card", "type": "box", "at": [8, 18, 52, 52]}
    stops(d, {**spec(), "title": ""}, 1, "제목이 없다")
    stops(d, spec(rows=()), 1, "하나에서 셋까지")
    stops(d, spec(marks=[box, box]), 1, "겹치거나")
    stops(d, spec(marks=[box, {**GAP, "to": "none.top"}]), 1, "간격 floor")
    stops(d, spec(marks=[box, {**GAP, "to": "card.left"}]), 1, "위아래끼리나 좌우끼리만")
    stops(d, spec(marks=[box, GAP, {**GAP, "id": "of-gap", "from": "floor.bottom"}]), 1, "간격 of-gap")
    for v in (0, -1, "빠르게"):
        stops(d, {**spec(), "speed": v}, 1, "빠르기(speed)")
    s = spec()
    s["rows"][0]["mask"] = [[0, 0]]
    stops(d, s, 1, "mask 는")
    stops(d, spec(marks=[{"id": "l", "type": "line", "at": 3}]), 1, "기준선 l")
    s = spec()
    s["rows"][0]["crop"] = [0, 0, W + 50, H]
    stops(d, s, 1, "영상 밖으로")
    s = spec((("전", "a", 2), ("후", "a", 2)))
    s["rows"][1]["crop"] = [0, 0, 100, H]
    stops(d, s, 1, "같은 폭과 높이")


@case("영상-도구")
def _(d):
    with open(f"{d}/no.mp4", "w") as f:
        f.write("영상이 아니다")
    os.mkdir(f"{d}/bin")
    with open(f"{d}/bin/xcrun", "w") as f:
        f.write("#!/bin/sh\nexit 1\n")
    os.chmod(f"{d}/bin/xcrun", 0o755)
    s = spec((("지금", "no.mp4", 2),))
    rc, _, err = run(d, s, env={"FZ_RUN_STATE": f"{d}/none", "PATH": f"{d}/bin"})
    eq((rc, "맥과 Xcode" in err), (4, True), f"도구를 만들지 못하면 그렇다고 한다({err.strip()[-120:]})")


# 화소로는 160x96 이고 돌려서 96x160 으로 보이는 영상. 보이는 왼쪽 위에서 흰 네모가 아래로 내려간다
FILM = """
import AVFoundation
import CoreImage
let w = try! AVAssetWriter(outputURL: URL(fileURLWithPath: CommandLine.arguments[1]), fileType: .mp4)
let i = AVAssetWriterInput(mediaType: .video, outputSettings: [AVVideoCodecKey: AVVideoCodecType.h264, AVVideoWidthKey: 160, AVVideoHeightKey: 96])
i.transform = CGAffineTransform(a: 0, b: 1, c: -1, d: 0, tx: 96, ty: 0)
let p = AVAssetWriterInputPixelBufferAdaptor(assetWriterInput: i, sourcePixelBufferAttributes: nil)
w.add(i); w.startWriting(); w.startSession(atSourceTime: .zero)
let c = CIContext()
for (n, t) in [0, 600, 610, 620, 630, 1800, 1810].enumerated() {
    var b: CVPixelBuffer?
    CVPixelBufferCreate(nil, 160, 96, kCVPixelFormatType_32BGRA, nil, &b)
    let x = [0, 0, 32, 64, 96, 0, 32][n]
    c.render(CIImage(color: .white).cropped(to: CGRect(x: x, y: 0, width: 32, height: 32)).composited(over: CIImage(color: .blue).cropped(to: CGRect(x: 0, y: 0, width: 160, height: 96))), to: b!)
    while !i.isReadyForMoreMediaData { usleep(1000) }
    p.append(b!, withPresentationTime: CMTime(value: CMTimeValue(t), timescale: 600))
}
i.markAsFinished()
let s = DispatchSemaphore(value: 0)
w.finishWriting { s.signal() }
s.wait()
"""


@case("영상에서-뽑기")
def _(d):
    if not SWIFT:
        raise Unrun("맥의 개발 도구가 없다")
    with open(f"{d}/no.mp4", "w") as f:
        f.write("영상이 아니다")
    rc, _, err = run(d, spec((("지금", "no.mp4", 2),)), env={"FZ_RUN_STATE": f"{d}/state"})
    eq((rc, "no.mp4" in err), (2, True), f"영상이 아니면 그렇다고 한다({err.strip()[-120:]})")
    with open(f"{d}/film.swift", "w") as f:
        f.write(FILM)
    r = subprocess.run(["xcrun", "--sdk", "macosx", "swift", f"{d}/film.swift", f"{d}/a.mp4"], capture_output=True, text=True, timeout=120)
    if not os.path.isfile(f"{d}/a.mp4"):
        raise AssertionError("시험 영상을 만들지 못했다: " + r.stderr[-200:])
    moves = look(d, "a.mp4", scale="1")
    white = lambda name: [round(v / 32) for v in Image.open(f"{d}/look/{name}").convert("L").point(lambda v: 255 * (v > 150)).getbbox()]
    eq((Image.open(f"{d}/look/1-start.png").size, white("1-start.png"), white("1-end.png")), ((96, 160), [0, 0, 1, 1], [0, 3, 1, 4]), "보이는 방향으로 돌려서 뽑는다")
    eq((len(moves), [m["start"] for m in look(d, "a.mp4", "--start", "2", scale="1")]), (2, [2.98]), "볼 때만 뽑는다. 그때 보이던 장면이 들고 시각은 영상의 것이다")


def one(name):
    d = tempfile.mkdtemp(prefix="fz-motion-test.")
    try:
        CASES[name](d)
        return f"OK {name}", 0
    except Unrun as e:
        return f"UNRUN {name}: {e}", 2
    except Exception as e:
        return f"FAIL {name}: {type(e).__name__}: {str(e)[:400]}", 1
    finally:
        shutil.rmtree(d, ignore_errors=True)


def main():
    if Image is None or not HAS_FONT:
        print("UNRUN 전체: Pillow 나 한글 글꼴이 없다")
        return 2
    names = [n for n in CASES if not sys.argv[1:] or n in sys.argv[1:]]
    with ThreadPoolExecutor(4) as ex:
        got = list(ex.map(one, names))
    print("\n".join(g[0] for g in got))
    codes = {g[1] for g in got}
    return 1 if 1 in codes else 2 if 2 in codes or not names else 0


if __name__ == "__main__":
    sys.exit(main())
