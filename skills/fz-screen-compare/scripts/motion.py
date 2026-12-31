#!/usr/bin/env python3
# lint:no-root-anchor — 인자로 받은 명세와 그 옆의 영상만 읽는다
"""녹화한 움직임을 수치가 따라다니는 GIF 와 다섯 장면 그림으로 만든다. 잰 값만 적고, 따라가지 못한 장면에는 수치를 그리지 않는다.

  motion.py look <영상> <폴더> --scale 3 [--crop 왼쪽,위,오른쪽,아래] [--mask 왼쪽,위,오른쪽,아래]… [--start 초] [--end 초]
      움직임이 언제 시작하고 멈췄는지. 시작과 끝 장면을 폴더에 둔다. 자를 자리, 가릴 자리, 볼 때는 명세의 crop, mask, start, end 와 같게 준다
  motion.py draw <motion.json> <out.gif> [--font 글꼴]
      GIF, 다섯 장면 그림(-keys.png), 잰 값(.json)

자리는 모두 화면의 점(pt)이고 영상마다 `scale`(1pt 가 몇 화소인가)을 준다. 영상 대신 장면 폴더(`times.txt` 에 줄마다 `파일 초`)도 받는다.
종료 코드: 0 그림 · 1 명세가 틀림 · 2 영상에서 잴 것을 찾지 못함 · 3 쓰는 법이 틀림 · 4 그림 도구, 한글 글꼴, 장면을 뽑는 도구가 없음
"""
import argparse
import glob
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

try:
    from PIL import Image, ImageChops, ImageDraw, ImageFont, ImageStat
except ImportError:
    Image = None

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
from sheet import FONTS  # noqa: E402

BACK, INK, SUB = (24, 24, 27), (255, 255, 255), (190, 190, 196)
LINE, BOX, GAP, BAD, TOUCH = (90, 200, 250), (255, 214, 64), (110, 231, 143), (255, 92, 92), (255, 150, 220)
EDGES = {"top": 1, "bottom": 3, "left": 0, "right": 2}
STILL, HOLD, TAIL, LONG, LIMIT = .6, .5, 1.2, 40, 10_000_000   # 멈춘 것으로 볼 초 · 시작 전과 끝난 뒤에 머무는 초 · GIF 의 가장 긴 초 · GitHub 이 받는 그림의 크기


class Bad(Exception):
    code = 1


class Lost(Exception):
    code = 2


class NoTool(Exception):
    code = 4


# ── 영상 ────────────────────────────────────────────────────────────────────

def tool():
    """장면을 뽑는 도구. 처음 쓸 때 한 번 컴파일해 둔다."""
    src = os.path.join(os.path.dirname(os.path.realpath(__file__)), "frames.swift")
    out = os.path.join(os.environ.get("FZ_RUN_STATE") or os.path.expanduser("~/.fz/runs"), "motion", "frames-" + hashlib.sha256(open(src, "rb").read()).hexdigest()[:12])
    if not os.path.isfile(out):
        os.makedirs(os.path.dirname(out), exist_ok=True)
        tmp = f"{out}.{os.getpid()}"
        try:
            r = subprocess.run(["xcrun", "--sdk", "macosx", "swiftc", "-O", "-suppress-warnings", src, "-o", tmp], capture_output=True, text=True, timeout=180)
        except (OSError, subprocess.TimeoutExpired):
            r = None
        if r is None or r.returncode:
            raise NoTool("영상에서 장면을 뽑는 도구를 만들지 못했다. 맥과 Xcode 가 있어야 한다")
        os.replace(tmp, out)
    return out


class Clip:
    """영상 하나의 자른 자리. 장면은 필요할 때 연다."""

    def __init__(self, row, base, work, whole=False):
        self.k, src = row["scale"], os.path.join(base, row["src"])
        c = [round(v * self.k) for v in row["crop"]] if row.get("crop") else [0, 0, 0, 0]
        self.off, lo, hi = (c[0], c[1]), row.get("start", 0), row.get("end", 1e9)
        if os.path.isdir(src):
            folder, said = src, open(os.path.join(src, "times.txt"), encoding="utf-8").read()
            self.cut = c if c[2] else None
        elif os.path.isfile(src):
            folder = tempfile.mkdtemp(dir=work)
            try:
                r = subprocess.run([tool(), src, folder, *map(str, (c[0], c[1], c[2] - c[0], c[3] - c[1], lo, min(hi, 86400)))], capture_output=True, text=True, timeout=300)
            except subprocess.TimeoutExpired:
                raise Lost(f"{row['src']}: 5분 안에 장면을 다 뽑지 못했다. start 와 end 로 볼 때를 줄인다")
            if r.returncode:
                raise Lost(f"{row['src']}: {r.stderr.strip()[-120:]}")
            said, self.cut = r.stdout, None
        else:
            raise Bad(f"영상이 없다: {row['src']}")
        got = [(float(t), os.path.join(folder, n)) for n, t in (x.split() for x in said.split("\n") if x.strip())]
        before = [g for g in got if g[0] < lo][-1:]   # 볼 때가 시작하는 순간에 보이던 장면
        self.t, self.path = zip(*[(lo, p) for _, p in before] + [g for g in got if lo <= g[0] <= hi] or [(0, "")])
        if len(self.t) < 2:
            raise Lost(f"{row['src']}: 장면이 {len([p for p in self.path if p])}장뿐이라 움직임을 볼 수 없다")
        self.size = self.at(0).size
        full = Image.open(self.path[0]).size if self.cut else (c[0] + self.size[0], c[1] + self.size[1])   # 뽑는 도구는 영상 밖을 잘라 내고, 그림 자르기는 검게 채운다
        if row.get("crop") and (c[2] > full[0] or c[3] > full[1]):
            raise Bad(f"{row['src']}: 자를 자리가 영상 밖으로 나간다. scale 과 crop 을 본다")
        self.masks = [[(m[0] * self.k - c[0]) / self.size[0], (m[1] * self.k - c[1]) / self.size[1], (m[2] * self.k - c[0]) / self.size[0], (m[3] * self.k - c[1]) / self.size[1]] for m in row.get("mask", [])]
        self.moves = self.find()

    def at(self, i):
        im = Image.open(self.path[i]).convert("RGB")
        return im.crop(self.cut) if self.cut else im

    def index(self, t):
        """그때 보이던 장면. 녹화는 화면이 바뀔 때만 장면을 남긴다."""
        return max([i for i, x in enumerate(self.t) if x <= t + 1e-4] or [0])

    def find(self):
        """[(시작, 끝)]. 앞 장면과 달라진 정도로 가른다. 가장 큰 변화의 2% 보다 작은 것은 멈춘 것으로 본다."""
        w = min(200, self.size[0])
        prev, d = None, []
        for i in range(len(self.t)):
            im = self.at(i).resize((w, max(1, self.size[1] * w // self.size[0])))
            for m in self.masks:
                im.paste((0, 0, 0), [round(v * im.size[j % 2]) for j, v in enumerate(m)])
            d.append(0 if prev is None else sum(ImageStat.Stat(ImageChops.difference(prev, im)).mean) / 3)
            prev = im
        floor = max(.05, .02 * max(d))
        hot, out = [i for i, v in enumerate(d) if v > floor], []
        for i in hot:
            if out and self.t[i] - out[-1][1] <= STILL:
                out[-1][1] = self.t[i]
            else:
                out.append([max(self.t[i] - 1 / 60, self.t[i - 1]), self.t[i]])   # 바뀐 첫 장면의 한 장 앞에서 시작했다
        for m in out:   # 끝에서 천천히 멈추는 꼬리까지
            for i, v in enumerate(d):
                if 0 < self.t[i] - m[1] <= .1 and v > max(.03, .003 * max(d)):
                    m[1] = self.t[i]
        return out

    def rest(self, move):
        """다 멈춘 뒤의 장면. 꼬리가 아주 느리면 끝난 때의 장면은 아직 덜 온 것이다."""
        return self.index(min([move[1] + STILL, *(m[0] - 1 / 60 for m in self.moves if m[0] > move[1])]))


# ── 따라가기 ────────────────────────────────────────────────────────────────

def score(im, tpl, x, y):
    return sum(ImageStat.Stat(ImageChops.difference(im.crop((x, y, x + tpl.width, y + tpl.height)), tpl)).mean) / 3


def follow(load, count, box, k, back):
    """장면마다 왼쪽 위의 자리(화소) 또는 None. 처음(또는 끝) 장면에서 오린 그림을 이웃 장면에서 찾는다. 장면은 하나씩 연다."""
    first = load(count - 1 if back else 0)
    if box[0] < 0 or box[1] < 0 or box[2] > first.width or box[3] > first.height:
        raise Bad("따라갈 자리가 자른 자리 밖으로 나간다")
    tpl = first.crop(box)
    if min(tpl.size) < 4 * k or sum(ImageStat.Stat(tpl).stddev) / 3 < 4:
        raise Bad("따라갈 자리가 너무 작거나 밋밋하다. 글자나 테두리가 함께 든 자리를 준다")
    r = max(1, round(k))
    ground = max(tpl.getcolors(tpl.width * tpl.height))[1]
    near_enough = min(14, .4 * sum(ImageStat.Stat(ImageChops.difference(tpl, Image.new("RGB", tpl.size, ground))).mean) / 3)   # 빈 자리와 견준 것보다 뚜렷이 가까워야 찾은 것이다
    low, at, v, out = tpl.reduce(r), (box[0], box[1]), (0, 0), {}
    for i in (range(count - 1, -1, -1) if back else range(count)):
        im = load(i)
        small, best = im.reduce(r), None
        for reach in (24, 64):
            cx, cy = round((at[0] + v[0]) / r), round((at[1] + v[1]) / r)
            tried = [(score(small, low, x, y), x, y) for x in range(max(0, cx - reach), min(small.width - low.width, cx + reach) + 1) for y in range(max(0, cy - reach), min(small.height - low.height, cy + reach) + 1)]
            if not tried:
                break
            _, x, y = min(tried)
            near = [(score(im, tpl, a, b), a, b) for a in range(max(0, x * r - r), min(im.width - tpl.width, x * r + r) + 1) for b in range(max(0, y * r - r), min(im.height - tpl.height, y * r + r) + 1)]
            best = min(near)
            if best[0] <= near_enough:
                break
            best = None
        out[i] = best and (best[1], best[2])
        if best:
            v, at = (best[1] - at[0], best[2] - at[1]), (best[1], best[2])
        else:
            v = (0, 0)
    return [out[i] for i in range(count)]


# ── 재기 ────────────────────────────────────────────────────────────────────

def check(s):
    bad, ids, boxes = [], set(), {}
    box = lambda b: isinstance(b, list) and len(b) == 4 and all(isinstance(v, (int, float)) for v in b) and b[0] < b[2] and b[1] < b[3]
    num = lambda v, low: isinstance(v, (int, float)) and low < v < 1e9
    if not s.get("title"):
        bad.append("제목이 없다")
    if "speed" in s and not num(s["speed"], 0):
        bad.append("빠르기(speed)는 0 보다 큰 수다. 빼면 걸린 시간을 보고 정한다")
    if not 1 <= len(s.get("rows") or []) <= 3:
        bad.append("줄(rows)은 하나에서 셋까지다")
    for r in s.get("rows") or []:
        if not r.get("label") or not r.get("src") or not num(r.get("scale"), 0) or not box(r.get("crop")):
            bad.append(f"줄 '{r.get('label', '')}' 에 label, src, scale, crop([왼쪽, 위, 오른쪽, 아래]) 이 모두 있어야 한다")
        if not num(r.get("start", 0), -1) or not num(r.get("end", 1), 0) or not all(box(m) for m in r.get("mask", [])):
            bad.append(f"줄 '{r.get('label', '')}' 의 start 와 end 는 초이고 mask 는 [왼쪽, 위, 오른쪽, 아래] 의 목록이다")
    if len({(round(r["crop"][2] - r["crop"][0], 1), round(r["crop"][3] - r["crop"][1], 1)) for r in s.get("rows") or [] if box(r.get("crop"))}) > 1:
        bad.append("자른 크기가 줄마다 다르다. 같은 폭과 높이로 자른다")
    for t in s.get("steps", []):
        if t.get("tap") and not (isinstance(t["tap"], list) and len(t["tap"]) == 2):
            bad.append("누른 자리(tap)는 [가로, 세로] 다")
    for m in s.get("marks", []):
        name = m.get("id")
        if not name or name in ids or m.get("type") not in ("box", "gap", "line"):
            bad.append(f"표시의 id 가 없거나 겹치거나 종류를 모른다({name}, {m.get('type')})")
        elif m["type"] == "box" and not all(box(place(r, m, "at")) and (place(r, m, "track") is None or box(place(r, m, "track"))) for r in s.get("rows") or []):
            bad.append(f"표시 {name} 의 자리(at, track)가 [왼쪽, 위, 오른쪽, 아래] 꼴이 아니다")
        elif m["type"] == "gap" and not all(isinstance(e, (int, float)) or (isinstance(e, str) and boxes.get(e.partition(".")[0]) == m.get("step", 1) and e.partition(".")[2] in EDGES) for e in (m.get("from"), m.get("to"))):
            bad.append(f"간격 {name} 의 from 과 to 는 `<앞에 적은 같은 step 의 네모 id>.<top, bottom, left, right>` 나 숫자다")
        elif m["type"] == "gap" and len({EDGES[e.partition(".")[2]] % 2 for e in (m["from"], m["to"]) if isinstance(e, str)}) != 1:
            bad.append(f"간격 {name} 은 위아래끼리나 좌우끼리만 잰다. 하나는 네모의 변이어야 한다")
        elif m["type"] == "line" and (m.get("axis") not in ("x", "y") or not isinstance(m.get("at"), (int, float))):
            bad.append(f"기준선 {name} 에 axis(x 나 y)와 at 이 있어야 한다")
        ids.add(name)
        if m.get("type") == "box":
            boxes[name] = m.get("step", 1)
    return bad


def pairs(clips):
    """줄마다 [(시작, 끝)…]. 움직임의 수가 같으면 하나씩 짝짓고, 다르면 처음부터 끝까지를 하나로 본다."""
    if any(not c.moves for c in clips):
        raise Lost("움직임을 찾지 못했다. 자를 자리(crop)와 영상을 본다")
    if len({len(c.moves) for c in clips}) == 1:
        return [c.moves for c in clips], ""
    return [[[c.moves[0][0], c.moves[-1][1]]] for c in clips], "움직임의 수가 줄마다 달라 처음 시작만 맞췄다: " + ", ".join(str(len(c.moves)) for c in clips)


def place(row, m, key):
    """표시의 자리. 줄에 적은 것이 표시에 적은 것보다 먼저다."""
    return (row.get(key) or {}).get(m["id"], m.get(key))


def measure(clip, row, marks, move):
    """{장면 번호: {표시 id: 값}}. 네모는 [왼쪽, 위, 오른쪽, 아래](pt), 간격은 pt."""
    a, b, rest = clip.index(move[0] - 1 / 60), clip.index(move[1]), clip.rest(move)
    got = {i: {} for i in [*range(a, b + 1), *([rest] if rest > b else [])]}
    seen = list(got)
    ox, oy, k = clip.off[0], clip.off[1], clip.k
    for m in marks:
        if m["type"] == "box":
            at = place(row, m, "at")
            part = place(row, m, "track") or at   # 따라가는 것은 이 자리이고, 그리고 재는 것은 요소의 끝이다
            px = [round(v * k) for v in part]
            try:
                path = follow(lambda i: clip.at(seen[i]), len(seen), [px[0] - ox, px[1] - oy, px[2] - ox, px[3] - oy], k, m.get("seen") == "end")
            except Bad as e:
                raise Bad(f"{row['label']} 의 {m['id']}: {e}")
            for i, p in zip(got, path):
                far = p and ((p[0] + ox - px[0]) / k, (p[1] + oy - px[1]) / k)
                got[i][m["id"]] = p and [v + far[n % 2] for n, v in enumerate(at)]
        elif m["type"] == "gap":
            for i in got:
                e = [v if not isinstance(v, str) else (got[i].get(v.partition(".")[0]) or [None] * 4)[EDGES[v.partition(".")[2]]] for v in (m["from"], m["to"])]
                got[i][m["id"]] = None if None in e else e[1] - e[0]
    return got


def rest(got, name, back):
    seen = [v[name] for v in got.values() if v.get(name)]
    return seen and seen[-1 if back else 0]


def went(got, name, back, i):
    """멈춰 있던 자리에서 떨어진 거리와 방향. 많이 움직인 쪽을 잰다."""
    seen, r = [v[name] for v in got.values() if v.get(name)], rest(got, name, back)
    axis = max((0, 1), key=lambda j: max(abs(b[j] - r[j]) for b in seen))
    return axis, got[i][name][axis] - r[axis]


def hidden(v):
    """가장 좁은 장면 바로 옆이 찾지 못한 장면인가. 거기서 더 좁았을 수 있다. 그 앞뒤로 간격이 내내 같으면 아니다."""
    low = min(x for x in v if x is not None)
    near = [[x for x in v[max(i - 1, 0):i + 2] if x is not None] for i, x in enumerate(v) if x is None]
    runs = "".join("?" if x is None else "L" if x == low else "." for x in v)
    alone = all("?" in runs[max(i - 1, 0):i + 2] for i, c in enumerate(runs) if c == "L")
    return any(low in n for n in near) and (alone or bool(re.search(r"\.\?+L|L\?+\.", runs)))


# ── 그리기 ──────────────────────────────────────────────────────────────────

class Film:
    def __init__(self, s, clips, font):
        self.s, self.clips, self.path, self.fonts = s, clips, font, {}
        self.moves, self.note = pairs(clips)
        self.steps = range(len(self.moves[0]))
        self.long = [max(m[n][1] - m[n][0] for m in self.moves) for n in self.steps]
        self.speed = s["speed"] if "speed" in s else (.25 if max(self.long) <= 1 else .5 if max(self.long) <= 2.5 else 1)
        far = [m["id"] for m in s.get("marks", []) if not 1 <= m.get("step", 1) <= len(self.steps)]
        if far or len(s.get("steps", [])) > len(self.steps):
            raise Bad(f"움직임은 {len(self.steps)}번인데 그보다 뒤의 것을 적었다: {', '.join(far) or 'steps'}. look 으로 번호를 본다")
        self.marks = [[m for m in s.get("marks", []) if m.get("step", 1) == n + 1] for n in self.steps]
        self.said = [(s.get("steps") or [])[n] if n < len(s.get("steps") or []) else {} for n in self.steps]
        if sum(HOLD + v / self.speed + TAIL for v in self.long) > LONG:
            raise Bad(f"GIF 가 {LONG}초를 넘는다. 줄마다 start 와 end 로 볼 때를 줄이거나 나눠 만든다")
        self.got = [[measure(c, r, self.marks[n], self.moves[j][n]) for n in self.steps] for j, (c, r) in enumerate(zip(clips, s["rows"]))]
        c = s["rows"][0]["crop"]
        self.w, self.h = c[2] - c[0], c[3] - c[1]
        self.wide = self.w >= 1.2 * self.h   # 넓은 자리는 위아래로, 화면 전체처럼 긴 자리는 옆으로 놓는다

    def font(self, size, bold=False):
        if (size, bold) not in self.fonts:
            try:
                self.fonts[size, bold] = ImageFont.truetype(self.path, size, index=6 if bold and self.path.endswith("AppleSDGothicNeo.ttc") else 0)
            except OSError:
                self.fonts[size, bold] = ImageFont.truetype(self.path, size)
        return self.fonts[size, bold]

    def panel(self, j, n, i, z, ring=False):
        """j 번째 줄의 i 번째 장면을 1pt 에 z 화소로 줄이고 표시를 얹는다."""
        clip, crop = self.clips[j], self.s["rows"][j]["crop"]
        im = clip.at(i).resize((round(self.w * z), round(self.h * z)), Image.LANCZOS)
        d, X, Y = ImageDraw.Draw(im), lambda x: (x - crop[0]) * z, lambda y: (y - crop[1]) * z
        f, got = self.font(20, True), self.got[j][n][i]

        def say(x, y, text, color):
            w = d.textlength(text, f)
            x, y = min(max(4, x), im.width - w - 4), min(max(13, y), im.height - 13)
            d.rectangle((x - 4, y - 13, x + w + 4, y + 13), BACK)
            d.text((x, y), text, color, f, "lm")

        def span(axis, p, q, side, text, color, after=False):
            """p 에서 q 까지의 치수선. side 는 다른 축에서의 자리."""
            a, b, c = (Y(p), Y(q), X(side)) if axis else (X(p), X(q), Y(side))
            c = min(max(12, c), (im.width if axis else im.height) - 12)
            for e in (a, b):
                d.line((c - 7, e, c + 7, e) if axis else (e, c - 7, e, c + 7), color, 3)
            d.line((c, a, c, b) if axis else (a, c, b, c), color, 3)
            w = d.textlength(text, f)   # 글자는 요소의 반대쪽에 둔다
            say(*((c + (14 if after and c + 18 + w < im.width else -14 - w), (a + b) / 2) if axis else ((a + b) / 2 - w / 2, c + (22 if after else -22))), text, color)
        for m in self.marks[n]:
            if m["type"] == "line":
                p, end = (Y(m["at"]), im.width) if m["axis"] == "y" else (X(m["at"]), im.height)
                for q in range(0, end, 16):
                    d.line((q, p, q + 9, p) if m["axis"] == "y" else (p, q, p, q + 9), LINE, 3)
                if m.get("label"):
                    say(*((8, p - 16) if m["axis"] == "y" else (p + 8, 16)), m["label"], LINE)
            elif got.get(m["id"]) is None:
                continue
            elif m["type"] == "box":
                b, back = got[m["id"]], m.get("seen") == "end"
                d.rectangle((X(b[0]) - 3, Y(b[1]) - 3, X(b[2]) + 3, Y(b[3]) + 3), None, BOX, 3)
                axis, far = went(self.got[j][n], m["id"], back, i)
                r = rest(self.got[j][n], m["id"], back)
                if m.get("move", True) and abs(far) >= .5:
                    span(axis, (r[axis] + r[axis + 2]) / 2, (b[axis] + b[axis + 2]) / 2, b[2] + 14 / z if axis else b[3] + 14 / z, f"{abs(far):.0f}pt", BOX, True)
            else:
                e = [got[v.partition(".")[0]] for v in (m["from"], m["to"]) if isinstance(v, str)]
                edge = [v if not isinstance(v, str) else got[v.partition(".")[0]][EDGES[v.partition(".")[2]]] for v in (m["from"], m["to"])]
                axis = EDGES[next(v for v in (m["from"], m["to"]) if isinstance(v, str)).partition(".")[2]] % 2
                text, color = f"{got[m['id']]:.1f}pt", BAD if "min" in m and got[m["id"]] < m["min"] - .05 else GAP
                side = max(b[0 if axis else 1] for b in e) - 14 / z
                right = bool(axis) and X(side) < d.textlength(text, f) + 26   # 왼쪽에 글자 놓을 자리가 없다. 오른쪽에서는 움직인 거리의 치수선을 비켜 간다
                span(axis, *edge, min(b[2] for b in e) + 90 / z if right else side, text, color, right)
        tap = self.said[n].get("tap")
        if ring and tap:
            x, y, r = X(tap[0]), Y(tap[1]), 22 * max(z, 1)
            d.ellipse((x - r, y - r, x + r, y + r), None, TOUCH, 5)
        return im

    def shown(self, j, n, t):
        """움직임이 시작한 지 t 초인 때의 장면 번호."""
        a, b = self.moves[j][n]
        return self.clips[j].index(a - 1 / 60) if t < 0 else self.clips[j].rest((a, b)) if t >= b - a else self.clips[j].index(a + t)

    def frame(self, n, t, width):
        """n 번째 움직임이 시작한 지 t 초인 때의 그림 한 장."""
        rows, side = self.s["rows"], 150 if self.wide else 0
        gap = 16
        z = (width - side - gap) / self.w if self.wide else min((width - gap * (len(rows) + 1)) / len(rows) / self.w, 760 / self.h)
        pw, ph, top = round(self.w * z), round(self.h * z), 64
        legend = [(m.get("label"), BOX if m["type"] == "box" else GAP) for ms in self.marks for m in ms if m["type"] != "line" and m.get("label")]
        foot = top + (len(rows) * (ph + gap) if self.wide else ph + 66)
        im = Image.new("RGB", (width, foot + (36 if legend else 0)), BACK)
        d = ImageDraw.Draw(im)
        cap = self.said[n].get("caption")
        title = self.s["title"] + (f"  {n + 1}/{len(self.steps)}" if len(self.steps) > 1 else "") + (f"  {cap}" if cap else "")
        right = "실제 속도" if self.speed == 1 else f"{self.speed:g}배속"
        f, g = self.font(26, True), self.font(22)
        while d.textlength(title, f) > width - 48 - d.textlength(right, g) and len(title) > 4:
            title = title[:-2] + "…"
        d.text((gap, 32), title, INK, f, "lm")
        d.text((width - gap, 32), right, SUB, g, "rm")
        for j, r in enumerate(rows):
            a, b = self.moves[j][n]
            now = min(max(t, 0), b - a)
            p = self.panel(j, n, self.shown(j, n, t), z, ring=t < 0)
            clock = f"{now:.2f}초" + (" 멈춤" if t >= b - a else "")
            if self.wide:
                y = top + j * (ph + gap)
                im.paste(p, (side, y))
                d.text((side / 2, y + ph / 2 - 16), r["label"], INK, self.font(24, True), "mm")
                d.text((side / 2, y + ph / 2 + 18), clock, SUB, self.font(20), "mm")
            else:
                x = round((width - len(rows) * pw - (len(rows) - 1) * gap) / 2) + j * (pw + gap)
                im.paste(p, (x, top + 50))
                d.text((x, top + 20), r["label"], INK, self.font(24, True), "lm")
                d.text((x + pw, top + 20), clock, SUB, self.font(20), "rm")
        x = gap
        for text, color in dict.fromkeys(legend):   # 무엇을 잰 값인지. 색이 표시와 같다
            if x + 26 + d.textlength(text, self.font(20)) > width - gap:
                break
            d.rectangle((x, foot + 6, x + 16, foot + 22), color)
            d.text((x + 24, foot + 14), text, SUB, self.font(20), "lm")
            x += 24 + d.textlength(text, self.font(20)) + 28
        return im

    def gif(self, out):
        """10MB 안에 들 때까지 폭과 초당 장면 수를 줄인다."""
        for width, fps in ((880, 30), (880, 20), (720, 15), (600, 12), (480, 10)):
            shots, last, q = [], None, 0
            for n in self.steps:
                for p in range(round((HOLD + self.long[n] / self.speed + TAIL) * fps)):
                    t = (p / fps - HOLD) * self.speed
                    key = (n, t < 0, *((self.shown(j, n, t), f"{min(max(t, 0), m[n][1] - m[n][0]):.2f}", t >= m[n][1] - m[n][0]) for j, m in enumerate(self.moves)))
                    ms = round((q + 1) * 100 / fps) * 10 - round(q * 100 / fps) * 10   # GIF 의 길이는 0.01초 단위다
                    q += 1
                    if key == last:   # 같은 장면은 다시 그리지 않고 길이만 늘린다
                        shots[-1][2] += ms
                    else:
                        shots.append([n, t, ms])
                    last = key
            pal = self.palette([self.frame(n, t, width) for n, t, _ in shots[::max(1, len(shots) // 8)][:9]])
            ims = [self.frame(n, t, width).quantize(palette=pal, dither=Image.Dither.NONE) for n, t, _ in shots]
            ims[0].save(out, save_all=True, append_images=ims[1:], duration=[x[2] for x in shots], loop=0, optimize=False)
            if os.path.getsize(out) <= LIMIT:
                return {"size": list(ims[0].size), "seconds": round(sum(x[2] for x in shots) / 1000, 1), "bytes": os.path.getsize(out)}
        os.remove(out)
        raise Lost("줄여도 10MB 를 넘는다. 자를 자리를 좁히거나 start 와 end 로 볼 때를 줄인다")

    @staticmethod
    def palette(ims):
        """색표 하나. 안내선의 색을 먼저 넣지 않으면 초록과 파랑이 같은 색으로 뭉친다."""
        fixed = [INK, SUB, BACK, LINE, BOX, GAP, BAD, TOUCH]
        m = Image.new("RGB", (ims[0].width, ims[0].height * len(ims)))
        for i, im in enumerate(ims):
            m.paste(im, (0, i * im.height))
        n = 256 - len(fixed)
        cols = (m.quantize(n, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE).getpalette() or [])[:3 * n]
        cols += list(BACK) * (n - len(cols) // 3)
        pal = Image.new("P", (1, 1))
        pal.putpalette(cols + [v for c in fixed for v in c])
        return pal

    def keys(self, out):
        """멈춰서 보는 그림. 움직임마다 0, 25, 50, 75, 100% 때를 나란히 놓는다."""
        cols, gap, side, top = 5, 12, 130, 60
        z = min(340 / self.w, 560 / self.h)
        pw, ph = round(self.w * z), round(self.h * z)
        lines = [(n, j) for n in self.steps for j in range(len(self.clips))]
        im = Image.new("RGB", (side + cols * (pw + gap), top + len(lines) * (ph + 44)), BACK)
        d = ImageDraw.Draw(im)
        for c in range(cols):
            d.text((side + c * (pw + gap) + pw / 2, 30), f"{c * 25}%", INK, self.font(24, True), "mm")
        for q, (n, j) in enumerate(lines):
            y, (a, b) = top + q * (ph + 44), self.moves[j][n]
            d.text((side / 2, y + ph / 2), self.s["rows"][j]["label"], INK, self.font(22, True), "mm")
            if len(self.steps) > 1:
                d.text((side / 2, y + ph / 2 + 30), f"{n + 1}번째", SUB, self.font(20), "mm")
            for c in range(cols):
                x, t = side + c * (pw + gap), (b - a) * c / 4
                im.paste(self.panel(j, n, self.shown(j, n, t), z), (x, y))
                d.text((x + pw / 2, y + ph + 20), f"{t:.2f}초", SUB, self.font(20), "mm")
        im.save(out)

    def table(self):
        """줄과 움직임마다 잰 값."""
        out = []
        for j, r in enumerate(self.s["rows"]):
            for n in self.steps:
                a, b = self.moves[j][n]
                item = {"row": r["label"], "step": n + 1, "start": round(a, 2), "seconds": round(b - a, 2), "marks": {}}
                for m in self.marks[n]:
                    got = self.got[j][n]
                    if m["type"] == "line":
                        continue
                    back = m.get("seen") == "end"
                    v = [None if x.get(m["id"]) is None else x[m["id"]] if m["type"] == "gap" else went(got, m["id"], back, i)[1] for i, x in got.items()]
                    ok = [round(x, 1) + 0. for x in v if x is not None]
                    item["marks"][m["id"]] = {"label": m.get("label", m["id"]), "first": ok[0], "last": ok[-1], "min": min(ok), "max": max(ok), "lost": v.count(None), "of": len(v)} if ok else {"label": m.get("label", m["id"]), "lost": len(v), "of": len(v)}
                    if ok and m["type"] == "gap" and hidden([None if x is None else round(x, 1) for x in v]):
                        item["marks"][m["id"]]["unsure"] = True
                    if ok and "min" in m:
                        item["marks"][m["id"]]["under"] = sum(x < m["min"] - .05 for x in ok)
                out.append(item)
        return out


def main(argv):
    p = argparse.ArgumentParser(usage=__doc__)
    p.add_argument("cmd", choices=("look", "draw"))
    p.add_argument("src")
    p.add_argument("out")
    p.add_argument("--scale", type=float)
    p.add_argument("--crop")
    p.add_argument("--mask", action="append", default=[])
    p.add_argument("--start", type=float, default=0)
    p.add_argument("--end", type=float, default=1e9)
    p.add_argument("--font")
    try:
        a = p.parse_args(argv)
        crop, *mask = [[float(v) for v in x.split(",")] if x else None for x in (a.crop, *a.mask)]
        if (a.cmd == "look" and not a.scale) or any(x and len(x) != 4 for x in (crop, *mask)):
            raise ValueError
    except SystemExit as e:
        return 3 if e.code else 0
    except ValueError:
        print("look 에는 --scale 이 있어야 하고, --crop 과 --mask 는 숫자 넷이다", file=sys.stderr)
        return 3
    font = a.font or next((x for g in FONTS for x in glob.glob(g, recursive=True)), None)
    work = tempfile.mkdtemp(prefix="fz-motion.")
    try:
        if Image is None or not font or not os.path.isfile(font):
            raise NoTool("Pillow 가 없다. `python3 -m pip install pillow` 로 깐다. Homebrew 파이썬이면 `brew install pillow` 다" if Image is None else "한글 글꼴을 찾지 못했다. --font 로 글꼴 파일을 준다")
        if a.cmd == "look":
            c = Clip({"src": os.path.abspath(a.src), "scale": a.scale, "start": a.start, "end": a.end, "mask": mask, **({"crop": crop} if crop else {})}, "", work)
            os.makedirs(a.out, exist_ok=True)
            found = []
            for n, (x, y) in enumerate(c.moves, 1):
                names = [f"{n}-start.png", f"{n}-end.png"]
                for i, name in zip((c.index(x - 1 / 60), c.rest((x, y))), names):   # draw 가 따라가기를 시작하는 두 장면이다
                    c.at(i).save(os.path.join(a.out, name))
                found.append({"step": n, "start": round(x, 2), "end": round(y, 2), "seconds": round(y - x, 2), "photos": names})
            if not found:
                raise Lost("움직임을 찾지 못했다")
            print(json.dumps({"size_pt": [round(v / a.scale, 1) for v in c.size], "moves": found}, ensure_ascii=False))
            return 0
        try:
            with open(a.src, encoding="utf-8") as f:
                s = json.load(f)
            bad = check(s)
        except (OSError, ValueError, KeyError, TypeError, AttributeError) as e:
            raise Bad(f"명세를 읽지 못했다({type(e).__name__}): {str(e)[:160]}")
        if bad:
            raise Bad("그리지 않았다. 고칠 것:\n  " + "\n  ".join(bad))
        s["base"] = os.path.dirname(os.path.abspath(a.src))
        film = Film(s, [Clip(r, s["base"], work) for r in s["rows"]], font)
        root = os.path.splitext(a.out)[0]
        said = {"gif": a.out, **film.gif(a.out), "keys": root + "-keys.png", "speed": film.speed, "values": film.table()}
        if film.note:
            said["note"] = film.note
        film.keys(root + "-keys.png")
        with open(root + ".json", "w", encoding="utf-8") as f:
            json.dump(said, f, ensure_ascii=False, indent=1)
        print(json.dumps(said, ensure_ascii=False))
        return 0
    except (Bad, Lost, NoTool) as e:
        print(e, file=sys.stderr)
        return e.code
    finally:
        shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
