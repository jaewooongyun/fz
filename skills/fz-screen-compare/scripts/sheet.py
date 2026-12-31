#!/usr/bin/env python3
# lint:no-root-anchor — 인자로 받은 명세와 그 옆의 사진만 읽는다
"""비교 내용을 적은 JSON 하나를 그림 한 장으로 그린다. 틀린 곳이 하나라도 있으면 그리지 않고 모두 알린다.

  sheet.py check <spec.json> [--font 글꼴]
  sheet.py draw <spec.json> <out.png> [--font 글꼴]

자리는 모두 화면의 점(pt)이고 사진마다 `scale`(1pt 가 몇 화소인가)을 준다. 사진 경로는 spec.json 이 있는 폴더 기준이다.
종료 코드: 0 그림 · 1 명세가 틀림 · 3 쓰는 법이 틀림 · 4 그림 도구나 한글 글꼴이 없어 값 표와 설명만 글로 냄
"""
import argparse
import glob
import json
import os
import sys

try:
    from PIL import Image, ImageDraw, ImageFont, ImageStat
except ImportError:
    Image = None

W, M, G, RAIL = 1800, 44, 24, 60
INK, SUB, BG, PANEL, RULE = (24, 24, 28), (92, 94, 102), (250, 250, 251), (236, 237, 240), (214, 216, 222)
#        밝은 화면 위      어두운 화면 위
TONE = {"ref": ((28, 100, 215), (92, 160, 255)), "bad": ((214, 40, 57), (255, 105, 118)), "good": ((18, 128, 76), (74, 208, 138)),
        "same": ((120, 122, 130), (186, 188, 196)), "ask": ((190, 105, 0), (255, 178, 74))}
ROLE = {"before": "bad", "ref": "ref", "after": "good"}
HEAD = {"before": "same", "ref": "ref", "after": "good"}
RESULT = {"맞춤": "good", "아직 다름": "bad", "그대로": "same", "정한 차이": "ref", "예시 데이터": "same", "보지 못함": "ask"}
MARKS = ("dim", "box", "ghost", "underline", "arrow", "band", "swatch", "mask")
FONTS = ("/System/Library/Fonts/AppleSDGothicNeo.ttc", "/usr/share/fonts/**/NotoSansCJK-Regular.ttc", "/usr/share/fonts/**/NanumGothic.ttf", "C:/Windows/Fonts/malgun.ttf")


def at_of(m):
    if "at" in m:
        return m["at"]
    (a, b), (c, d) = m["from"], m["to"]
    return [min(a, c), min(b, d), max(a, c), max(b, d)]


def view_of(c):
    return c.get("zoom") or c.get("crop")


def label_of(m):
    return m.get("label") or (f"{m['value']:g}{m.get('unit', '')}" if isinstance(m.get("value"), (int, float)) else str(m["value"]) if m.get("value") else "")


def line_of(m, a):
    """치수선이 긋는 길이. 그리는 쪽과 같은 축을 잰다."""
    return a[2] - a[0] if m.get("axis", "x") == "x" else a[3] - a[1]


def check(s):
    """그림을 그리지 않고 볼 수 있는 틀린 곳."""
    bad, ids, numbers = [], set(), set()

    def box_ok(b):
        return isinstance(b, list) and len(b) == 4 and all(isinstance(v, (int, float)) for v in b) and b[0] < b[2] and b[1] < b[3]
    if not s.get("title"):
        bad.append("제목이 없다")
    cols = s.get("columns") or []
    if not cols or not s.get("rows"):
        return bad + ["칸(columns)이나 줄(rows)이 없다"]
    ids |= {g["id"] for g in s.get("ref_guides", [])}
    for i, row in enumerate(s["rows"], 1):
        cells = row.get("cells", [])
        if len(cells) != len(cols):
            bad.append(f"{i}번째 줄의 칸이 {len(cells)}개다. {len(cols)}개여야 한다")
            continue
        for kind in ("crop", "zoom"):
            sizes = {(round(c[kind][2] - c[kind][0], 1), round(c[kind][3] - c[kind][1], 1)) for c in cells if c.get("src") and box_ok(c.get(kind))}
            if len(sizes) > 1:
                bad.append(f"{i}번째 줄에서 자른 크기가 칸마다 다르다({kind}: {sorted(sizes)}). 같은 폭과 높이로 자른다")
        for c, col in zip(cells, cols):
            where = f"{i}번째 줄 '{col.get('label', '')}' 칸"
            if not c.get("src"):
                if not c.get("text"):
                    bad.append(f"{where}: 사진도 글(text)도 없다. 찍지 못했으면 까닭을 적는다")
                continue
            if not box_ok(c.get("crop")) or ("zoom" in c and not box_ok(c["zoom"])):
                bad.append(f"{where}: crop 이나 zoom 이 [왼쪽, 위, 오른쪽, 아래] 꼴이 아니다")
                continue
            v = view_of(c)
            for m in c.get("marks", []):
                name = m.get("id")
                if not name or name in ids or m.get("type") not in MARKS:
                    bad.append(f"{where}: 표시의 id 가 없거나 겹치거나 종류를 모른다({name}, {m.get('type')})")
                    continue
                a = at_of(m)
                if a[0] < v[0] - 1 or a[1] < v[1] - 1 or a[2] > v[2] + 1 or a[3] > v[3] + 1:
                    bad.append(f"{where}: 표시 {name} 가 잘려 나간다. 자를 자리를 넓힌다")
                    continue
                if m["type"] == "dim" and not label_of(m):
                    bad.append(f"{where}: 치수선 {name} 에 잰 값이 없다")
                if m["type"] == "dim" and m.get("unit") == "pt" and isinstance(m.get("value"), (int, float)) and abs(m["value"] - line_of(m, a)) > .5:
                    bad.append(f"{where}: 치수선 {name} 의 값 {m['value']:g} 이 그은 길이와 다르다({line_of(m, a):g}). 세로를 재면 axis 를 y 로 적는다")
                ids.add(name)
                if m.get("n"):
                    numbers.add(m["n"])
    table = s.get("table", [])
    if len(table) > 6:
        bad.append(f"값 표가 {len(table)}줄이다. 여섯 줄까지이고 넘으면 장을 나눈다")
    if len(numbers) > 5:
        bad.append(f"한 장에 바뀐 점이 {len(numbers)}개다. 다섯 개까지이고 넘으면 장을 나눈다")
    for r in table:
        ids.add(r.get("id"))
    if table and numbers - {r.get("n") for r in table}:
        bad.append(f"번호표 {sorted(numbers - {r.get('n') for r in table})} 의 줄이 값 표에 없다")
    for n in s.get("notes", []):
        lost = [r for r in n.get("refs", []) if r not in ids]
        if lost or not (n.get("refs") or n.get("source")):
            bad.append(f"설명 '{n.get('kind')}' 이 가리키는 것이 그림에 없다: {lost or 'refs 도 source 도 없다'}")
    return bad


def keys_of(cols):
    return [c.get("role") or f"c{i}" for i, c in enumerate(cols, 1)]


def as_text(s, why):
    """그림 없이 드리는 값 표와 설명."""
    cols = s["columns"]
    out = [f"# {s['title']}", "", " · ".join(str(v) for v in (s.get("conditions") or {}).values() if v), ""]
    if s.get("table"):
        row = lambda *v: "| " + " | ".join(str(x).replace("|", "\\|").replace("\n", " ") for x in v) + " |"
        out += [row("항목", *(c["label"] for c in cols), "결과"), "|" + "---|" * (len(cols) + 2)]
        out += [row(r["name"], *(r.get(k, "-") for k in keys_of(cols)), r.get("result", "")) for r in s["table"]] + [""]
    out += [f"- {n['kind']}: {n['text']}" for n in s.get("notes", [])]
    return "\n".join(out + ["", f"그림은 그리지 못했다: {why}"])


class Sheet:
    def __init__(self, s, base, font):
        self.s, self.base, self.path, self.fonts, self.bad = s, base, font, {}, []
        self.im = Image.new("RGB", (W, 9000), BG)
        self.d = ImageDraw.Draw(self.im)
        self.report = {"min_font": 999, "guides": {g["id"]: [] for g in s.get("ref_guides", [])}, "cells_x": [], "marks": {}, "badges": {}, "labels": {}}

    def font(self, size, bold=False):
        self.report["min_font"] = min(self.report["min_font"], size)
        k = size, bold
        if k not in self.fonts:
            try:
                self.fonts[k] = ImageFont.truetype(self.path, size, index=6 if bold and self.path.endswith("AppleSDGothicNeo.ttc") else 0)
            except OSError:
                self.fonts[k] = ImageFont.truetype(self.path, size)
        return self.fonts[k]

    def wrap(self, text, f, w):
        out, line = [], ""
        for t in str(text).split(" "):
            n = (line + " " + t).strip()
            if line and self.d.textlength(n, f) > w:
                out.append(line)
                line = t
            else:
                line = n
        return out + [line]

    def para(self, x, y, text, size, color=INK, bold=False, w=W - 2 * M):
        f = self.font(size, bold)
        for ln in self.wrap(text, f, w):
            if self.d.textlength(ln, f) > w:
                self.bad.append(f"글이 자리에 들어가지 않는다: {ln[:40]}")
            self.d.text((x, y), ln, color, f)
            y += round(size * 1.42)
        return y

    def chip(self, x, y, w, h, text, color, size=26):
        f = self.font(size, True)
        if self.d.textlength(text, f) > w - 12:
            self.bad.append(f"글이 자리에 들어가지 않는다: {text[:40]}")
        self.d.rounded_rectangle((x, y, x + w, y + h), 9, color)
        self.d.text((x + w / 2, y + h / 2), text, "white", f, "mm")

    def dashed(self, a, b, color, wd=4):
        (x0, y0), (x1, y1) = a, b
        n = max(1, ((x1 - x0) ** 2 + (y1 - y0) ** 2) ** .5)
        t = 0
        while t < n:
            u = min(n, t + 14)
            self.d.line((x0 + (x1 - x0) * t / n, y0 + (y1 - y0) * t / n, x0 + (x1 - x0) * u / n, y0 + (y1 - y0) * u / n), color, wd)
            t += 23

    def badge(self, x, y, n, color, r=20):
        self.d.ellipse((x - r, y - r, x + r, y + r), color, "white", 3)
        self.d.text((x, y), str(n), "white", self.font(26, True), "mm")

    def photo(self, c):
        p = os.path.join(self.base, c["src"])
        try:
            im = Image.open(p).convert("RGB")
        except OSError as e:
            self.bad.append(f"사진을 열지 못했다({type(e).__name__}): {c['src']}")
            return None
        k = c.get("scale") or 1
        for b in (c["crop"], c.get("zoom")):
            if b and (b[0] < 0 or b[1] < 0 or b[2] * k > im.size[0] + 1 or b[3] * k > im.size[1] + 1):
                self.bad.append(f"자를 자리가 사진 밖이다: {c['src']} {b} (사진은 {im.size[0] / k:g}x{im.size[1] / k:g}pt)")
                return None
        return im

    # ── 한 줄 ──

    def row(self, y, cells, cols, X, cw):
        ims = [self.photo(c) if c.get("src") else None for c in cells]
        zoom = any(c.get("zoom") for c in cells)
        for kind in ("crop", "zoom") if zoom else ("crop",):
            y = self.strip(y, cells, cols, ims, X, cw, kind, detail=kind == "zoom" or not zoom)
        if any(c.get("caption") for c in cells):
            y = max(self.para(x + 4, y, c.get("caption", ""), 28, bold=True, w=cw - 8) for x, c in zip(X, cells)) + 8
        return y + 10

    def strip(self, y, cells, cols, ims, X, cw, kind, detail):
        seen = [(c, im) for c, im in zip(cells, ims) if im and c.get(kind)]
        if not seen:
            h = 240
        else:
            b = seen[0][0][kind]
            h = round((b[3] - b[1]) * cw / (b[2] - b[0]))
        sides = {self.side(m, c[kind]) for c, _ in seen for m in c.get("marks", []) if detail and m["type"] != "band" and (label_of(m) or m.get("n"))}
        up, down = (RAIL if v in sides else 0 for v in ("위", "아래"))
        top = y + up
        ref = next((c for c, col in zip(cells, cols) if col.get("role") == "ref" and c.get(kind)), seen[0][0] if seen else None)
        for x, c, im, col in zip(X, cells, ims, cols):
            tone = ROLE.get(col.get("role"), "same")
            self.d.rectangle((x, y, x + cw, top + h + down), PANEL)
            if im is None or not c.get(kind):
                f, ls = self.font(30, True), []
                for part in str(c.get("text", "")).split("\n"):
                    ls += self.wrap(part, f, cw - 40)
                for i, ln in enumerate(ls):
                    if self.d.textlength(ln, f) > cw - 20 or len(ls) * 44 > h:
                        self.bad.append(f"글이 칸에 들어가지 않는다: {ln[:40]}")
                    self.d.text((x + cw / 2, top + h / 2 + (i - (len(ls) - 1) / 2) * 44), ln, TONE[tone][0], f, "mm")
                continue
            self.cell(x, top, cw, h, c, im, kind, col.get("role"), ref[kind], detail)
        return top + h + down + 14

    @staticmethod
    def side(m, b):
        a = at_of(m)
        return "위" if (a[1] + a[3]) / 2 < (b[1] + b[3]) / 2 else "아래"

    def cell(self, x, top, cw, h, c, im, kind, role, base, detail):
        tone = ROLE.get(role, "same")
        b, k = c[kind], c.get("scale") or 1
        z = cw / (b[2] - b[0])
        part = im.crop(tuple(round(v * k) for v in b)).resize((cw, h), Image.LANCZOS)
        self.im.paste(part, (x, top))
        dark = ImageStat.Stat(part.convert("L")).mean[0] < 96
        paint = lambda t: TONE[t][1 if dark else 0]
        P = lambda px, py: (x + (px - b[0]) * z, top + (py - b[1]) * z)
        if detail:
            self.report["cells_x"].append(x)
        for g in self.s.get("ref_guides", []):   # 기준선은 자른 틀 안에서의 자리로 긋는다. 배율이나 자른 높이가 달라도 세 칸에서 같은 자리다
            i = 0 if g["axis"] == "x" else 1
            off = (g["at"] - base[i]) * z
            if 0 <= off <= (cw, h)[i]:
                a, e = ((x + off, top), (x + off, top + h)) if i == 0 else ((x, top + off), (x + cw, top + off))
                self.dashed(a, e, paint("ref"), 3)
                if detail:
                    self.report["guides"][g["id"]].append(round((x + off, top + off)[i], 1))
        self.d.rectangle((x, top, x + cw, top + h), None, TONE[HEAD.get(role, "same")][0], 4)
        marks = c.get("marks", [])
        spots = [(*P(*at_of(m)[:2]), *P(*at_of(m)[2:])) for m in marks]
        solid_spots = [q for m, q in zip(marks, spots) if m["type"] != "band"]
        used = {"위": [], "아래": []}
        for m, q in zip(marks, spots):
            color, solid = paint(m.get("tone") or tone), TONE[m.get("tone") or tone][0]
            if not detail:
                if m.get("n"):
                    self.number(m, q, solid_spots, (x, top, x + cw, top + h), solid)
                continue
            self.shape(m, q, P, color, dark)
            self.report["marks"][m["id"]] = [round(v, 1) for v in q]
            if m["type"] != "band" and (label_of(m) or m.get("n")):
                self.label(m, q, x, cw, top, h, self.side(m, b), solid, used)

    def number(self, m, q, spots, cell, color, r=20):
        """번호표는 가리키는 것의 바깥 모서리에 둔다. 다른 표시나 칸 밖에 걸리면 다음 모서리로 간다."""
        for cx, cy in ((q[0] - r, q[1] - r), (q[2] + r, q[1] - r), (q[0] - r, q[3] + r), (q[2] + r, q[3] + r), ((q[0] + q[2]) / 2, q[1] - r - 4), ((q[0] + q[2]) / 2, q[3] + r + 4)):
            me = (cx - r, cy - r, cx + r, cy + r)
            if me[0] >= cell[0] and me[1] >= cell[1] and me[2] <= cell[2] and me[3] <= cell[3] and not any(me[0] < s[2] and s[0] < me[2] and me[1] < s[3] and s[1] < me[3] for s in spots):
                self.badge(cx, cy, m["n"], color, r)
                self.report["badges"][m["id"]] = [round(v, 1) for v in me]
                return
        self.report["badges"][m["id"]] = None   # 둘 자리가 없으면 아래 확대 줄의 번호표가 대신한다

    def shape(self, m, q, P, color, dark):
        a, b, d, t = q[:2], q[2:], self.d, m["type"]
        if t in ("band", "mask"):
            p = tuple(round(v) for v in q)
            size = max(1, p[2] - p[0]), max(1, p[3] - p[1])
            fill = color if t == "band" else (150, 152, 160)
            self.im.paste(Image.blend(self.im.crop((p[0], p[1], p[0] + size[0], p[1] + size[1])), Image.new("RGB", size, fill), .45 if t == "band" else .85), p[:2])
        elif t == "ghost" or m.get("dashed"):
            for u, v in ((a, (b[0], a[1])), ((b[0], a[1]), b), (b, (a[0], b[1])), ((a[0], b[1]), a)):
                self.dashed(u, v, color)
        elif t in ("box", "swatch"):
            d.rounded_rectangle((*a, *b), 8, None, color, 5)
        elif t == "dim":
            if m.get("axis", "x") == "x":
                y = (a[1] + b[1]) / 2
                d.line((a[0], y, b[0], y), color, 5)
                for z in (a[0], b[0]):
                    d.line((z, y - 11, z, y + 11), color, 5)
            else:
                x = (a[0] + b[0]) / 2
                d.line((x, a[1], x, b[1]), color, 5)
                for z in (a[1], b[1]):
                    d.line((x - 11, z, x + 11, z), color, 5)
        elif t == "underline":
            d.line((a[0], b[1] + 5, b[0], b[1] + 5), color, 6)
        elif t == "arrow":
            f, e = P(*m["from"]), P(*m["to"])
            d.line((*f, *e), color, 5)
            d.ellipse((e[0] - 9, e[1] - 9, e[0] + 9, e[1] + 9), color)

    def label(self, m, q, x, cw, top, h, side, color, used):
        """이름표는 사진 위아래의 빈 띠에 두고 선으로 잇는다. 겹치면 옆으로 민다."""
        text, f = label_of(m), self.font(26, True)
        sw = m.get("color")
        extra = (44 if m.get("n") else 0) + (40 if sw else 0)
        w = (self.d.textlength(text, f) + 28 if text else 0) + extra
        cx = (q[0] + q[2]) / 2
        y = top - RAIL / 2 if side == "위" else top + h + RAIL / 2
        for off in range(0, int(cw), 12):
            for left in (cx - w / 2 + off, cx - w / 2 - off):
                if left >= x + 4 and left + w <= x + cw - 4 and not any(left < e + 10 and left + w > s - 10 for s, e in used[side]):
                    used[side].append((left, left + w))
                    edge = (q[1] if side == "위" else q[3]) if m["type"] not in ("dim", "underline") else (q[1] + q[3]) / 2
                    self.d.line((max(left + 8, min(cx, left + w - 8)), y + (22 if side == "위" else -22), cx, edge), color, 3)
                    if text:
                        self.d.rounded_rectangle((left + (44 if m.get("n") else 0), y - 22, left + w, y + 22), 9, color)
                    at = left
                    if m.get("n"):
                        self.badge(left + 20, y, m["n"], color)
                        at += 44
                    if sw:
                        self.d.rounded_rectangle((at + 10, y - 14, at + 42, y + 14), 5, sw, "white", 2)
                        at += 36
                    self.d.text((at + 14, y), text, "white", f, "lm")
                    self.report["labels"][m["id"]] = [round(left), round(y - 22), round(left + w), round(y + 22)]
                    return
        self.bad.append(f"표시 {m['id']} 의 이름표가 자리에 들어가지 않는다: {text[:40]}")

    # ── 전체 ──

    def draw(self):
        s, cols = self.s, self.s["columns"]
        n = len(cols)
        cw = (W - 2 * M - G * (n - 1)) // n
        X = [M + i * (cw + G) for i in range(n)]
        where = self.where(s["where"]) if s.get("where") else 0
        room = W - 2 * M - (310 if where else 0)
        y = self.para(M, 36, s["title"], 46, bold=True, w=room)
        cond = " · ".join(str(v) for v in (s.get("conditions") or {}).values() if v)
        if cond:
            y = self.para(M, y + 4, cond, 28, SUB, w=room)
        y = max(y + 18, where)
        if any(c.get("label") for c in cols):
            for x, c in zip(X, cols):
                self.chip(x, y, cw, 56, c.get("label", ""), TONE[HEAD.get(c.get("role"), "same")][0] if c.get("role") else INK, 30)
            y += 68
        for row in s["rows"]:
            if row.get("title"):
                y = self.para(M, y + 4, row["title"], 30, bold=True) + 8
            y = self.row(y, row["cells"], cols, X, cw)
        y = self.table(y, cols, X, cw)
        for note in s.get("notes", []):
            self.chip(M, y, 150, 44, note["kind"], TONE["ask"][0] if note["kind"] == "확인 필요" else TONE["same"][0] if note["kind"] in ("빼고 봄", "그대로") else INK)
            y = max(y + 44, self.para(M + 172, y + 4, note["text"], 28, w=W - 2 * M - 172)) + 14
        if y > self.im.size[1]:
            self.bad.append("그림이 너무 길다. 장을 나눈다")
        self.report["size"] = [W, y + 24]
        return self.im.crop((0, 0, W, y + 24))

    def where(self, v):
        """머리 오른쪽의 작은 그림: 전체 화면에서 어디인지."""
        try:
            im = Image.open(os.path.join(self.base, v["src"])).convert("RGB")
        except OSError as e:
            self.bad.append(f"위치 그림을 열지 못했다({type(e).__name__}): {v['src']}")
            return 0
        k = 240 / im.size[1]
        w = round(im.size[0] * k)
        if w > 220:
            k, w = 220 / im.size[0], 220
        x, y, h = W - M - w, 28, round(im.size[1] * k)
        self.im.paste(im.resize((w, h), Image.LANCZOS), (x, y))
        self.d.rectangle((x, y, x + w, y + h), None, RULE, 2)
        p = (v.get("scale") or 1) * k
        b = v["at"]
        self.d.rectangle((x + b[0] * p, y + b[1] * p, x + b[2] * p, y + b[3] * p), None, TONE["bad"][0], 5)
        self.d.text((x - 14, y + (b[1] + b[3]) / 2 * p), "여기", TONE["bad"][0], self.font(28, True), "rm")
        self.report["where"] = [round(x + b[0] * p, 1), round(y + b[1] * p, 1), round(x + b[2] * p, 1), round(y + b[3] * p, 1)]
        return y + h + 16

    def table(self, y, cols, X, cw):
        rows = self.s.get("table", [])
        if not rows:
            return y
        keys, n = keys_of(cols), len(cols)
        name, end = 420, 190
        step = (W - 2 * M - name - end) / n
        self.d.line((M, y, W - M, y), RULE, 2)
        for i, c in enumerate(cols):
            self.d.text((M + name + step * (i + .5), y + 26), c.get("label", ""), SUB, self.font(26, True), "mm")
        y += 52
        for r in rows:
            self.d.line((M, y, W - M, y), RULE, 2)
            left = M
            if r.get("n"):
                self.badge(M + 20, y + 33, r["n"], TONE["same"][0], 18)
                left += 52
            cells = [(left, name - (left - M) - 12, r["name"], INK, "l")]
            for i, (k, c) in enumerate(zip(keys, cols)):
                res = RESULT.get(r.get("result"), "same")
                color = INK if c.get("role") == "ref" or res in ("ask",) else TONE["same"][0] if res == "same" else TONE["bad"][0] if c.get("role") == "before" else TONE[res][0] if c.get("role") == "after" else INK
                cells.append((M + name + step * i, step - 16, "-" if r.get(k) is None else r[k], color, "m"))
            tall = 1
            for x, w, v, color, how in cells:
                f = self.font(30 if how == "m" else 28, True)
                ls = self.wrap(v, f, w)
                tall = max(tall, len(ls))
                for i, ln in enumerate(ls):
                    if self.d.textlength(ln, f) > w:
                        self.bad.append(f"값 표의 글이 칸에 들어가지 않는다: {ln[:40]}")
                    self.d.text((x + (w / 2 if how == "m" else 0), y + 33 + i * 40), ln, color, f, "mm" if how == "m" else "lm")
            if r.get("result"):
                self.chip(W - M - 176, y + 11, 170, 44, r["result"], TONE[RESULT.get(r["result"], "ask")][0])
            y += 26 + 40 * tall
        self.d.line((M, y, W - M, y), RULE, 2)
        return y + 22


def main(argv):
    p = argparse.ArgumentParser(usage=__doc__)
    p.add_argument("cmd", choices=("check", "draw"))
    p.add_argument("spec")
    p.add_argument("out", nargs="?")
    p.add_argument("--font")
    try:
        a = p.parse_args(argv)
        if a.cmd == "draw" and not a.out:
            raise SystemExit(3)
        with open(a.spec, encoding="utf-8") as f:
            s = json.load(f)
        bad = check(s)
    except SystemExit as e:
        return 3 if e.code else 0
    except (OSError, ValueError, KeyError, TypeError, IndexError) as e:
        print(f"명세를 읽지 못했다({type(e).__name__}): {str(e)[:160]}", file=sys.stderr)
        return 1
    font = a.font if a.font else next((x for g in FONTS for x in glob.glob(g, recursive=True)), None)
    if not bad and (Image is None or not font or not os.path.isfile(font)):
        print(as_text(s, "Pillow 가 없다. `python3 -m pip install pillow` 로 깐다. Homebrew 파이썬이면 `brew install pillow` 다" if Image is None else "한글 글꼴을 찾지 못했다. --font 로 글꼴 파일을 준다"))
        return 4
    im = sheet = None
    if not bad:
        sheet = Sheet(s, os.path.dirname(os.path.abspath(a.spec)), font)
        im = sheet.draw()
        bad = sheet.bad
    if bad:
        print("그리지 않았다. 고칠 것:\n  " + "\n  ".join(bad), file=sys.stderr)
        return 1
    if a.cmd == "draw":
        src = {os.path.realpath(os.path.join(sheet.base, c["src"])) for c in [*(c for r in s["rows"] for c in r["cells"]), s.get("where") or {}] if c.get("src")}
        if os.path.realpath(a.out) in src:
            print("원본 사진을 덮어쓰지 않는다", file=sys.stderr)
            return 1
        im.save(a.out)
        sheet.report["out"] = a.out
    print(json.dumps(sheet.report, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
