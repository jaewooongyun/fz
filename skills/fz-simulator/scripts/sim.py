#!/usr/bin/env python3
# lint:no-root-anchor — 인자로 받은 파일과 폴더만 읽고 쓴다
"""시뮬레이터를 늘 같은 방식으로 조작하고, 한 일이 화면에 나타났는지 확인한다.

  sim.py [--on 시뮬]… [--project 파일] [--out 폴더] [--approved 항목]… [--build 이름=앱]… [--wait 초] '<명령>' ['<명령>' …]
  sim.py [같은 옵션] do <목록 파일>

명령 한 줄:  <명령> <인자> (<옵션>, …) → <기대>; <기대>
  ready [앱 파일] (기기 <종류>, OS <판>)   켜고, 앱 파일(.app)을 주면 깔고 연다. 시뮬이 없고 기기와 OS 를 주면 새로 만든다
  open                              시뮬 창을 연다
  app 켜기|끄기|뒤로|되돌리기 [번들 ID] · app 링크 <주소> · app 푸시 <파일>
  set <이름> = <값>                  다크 대비 움직임줄이기 투명도줄이기 느린움직임(켬|끔) · 글자크기 · 언어 · 위치 · 상태막대(고정|원래) · 권한 <종류> · 저장값 <키>
  press <이름> (버튼|입력칸|탭|스위치|줄|링크, 길게, 두 번, 서버)   종류는 같은 이름이 여럿일 때만 적는다. 그때 종류를 알려 준다
  type [<칸>] = <글자> (내림, 엔터)   서버의 자료를 바꾸는 type · move · app 에도 `서버` 를 붙인다
  move 찾기 <이름> · 위로|아래로|왼쪽|오른쪽 · 뒤로 · 끌기 <이름> => <이름> · 슬라이더 <이름> = <0~100> · 벌리기|오므리기 <이름>
  turn 가로|세로|접기|펴기
  clear · go <화면> · shot <파일 이름> (영상) · rec <파일 이름> … rec 끝 · check <기대>; <기대> · log [찾을 글자]
기대:  보임 X · 안보임 X · 켜짐 X · 꺼짐 X · 값 X = v   (X 는 이름 그대로. `보임 ~X` 는 일부만 맞아도 된다)

종료 코드: 0 확인함 · 1 기대와 다름 · 2 끝까지 못 감 · 3 쓰는 법이 틀림
"""
import argparse
import datetime
import fcntl
import hashlib
import json
import os
import plistlib
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.realpath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, "..", "..", "..", "scripts")]
import project_file as pf  # noqa: E402

KINDS = {"버튼": ("Button",), "입력칸": ("TextField", "SearchField", "TextArea", "TextView", "SecureTextField", "ComboBox"), "탭": ("RadioButton", "Tab", "TabButton"),
         "스위치": ("CheckBox", "Switch", "Toggle"), "줄": ("Cell", "Row"), "링크": ("Link",), "슬라이더": ("Slider",)}
FLAGS = ("길게", "두 번", "서버", "내림", "엔터", "영상", *KINDS)
OPTS = {"press": {"길게", "두 번", "서버", *KINDS}, "type": {"내림", "엔터", "서버"}, "move": {"서버"}, "app": {"앱", "인자", "서버"}, "shot": {"영상"}, "ready": {"기기", "OS"}}
DANGER = ["삭제", "탈퇴", "해지", "결제", "구매", "구독", "로그아웃", "delete", "remove account", "buy", "purchase", "subscribe", "log out", "sign out"]
DENY = ["허용 안 함", "앱에 추적 금지 요청", "Don’t Allow", "Don't Allow", "Ask App Not to Track"]
HIDE = ("닫기", "완료", "취소", "Close", "Done", "Cancel")
ON, OFF = ("1", "켬", "켜짐", "선택됨", "on", "true"), ("0", "끔", "꺼짐", "off", "false")


class Wrong(Exception):
    """화면을 제대로 읽었는데 기대와 다르다."""
    code = 1


class Stop(Exception):
    """누를 것을 못 찾았거나, 덮였거나, 화면을 읽지 못했다. 앱의 버그로 읽지 않는다."""
    code = 2


class Usage(Exception):
    code = 3


# ── 한 줄 문법 ──────────────────────────────────────────────────────────────

def parse(line):
    """'press 찜 (버튼, 서버) → 켜짐 찜; 보임 저장됨' → {cmd, arg, opt, want}"""
    body, _, want = re.sub(r"\s->\s", " → ", line.strip()).partition("→")
    m = re.match(r"(\S+)\s*(.*)$", body.strip(), re.S)
    if not m or m[1] not in COMMANDS:
        raise Usage(f"모르는 명령: {line.strip()[:60]}")
    cmd, arg, opt = m[1], m[2].strip(), {}
    t = re.search(r"\s*\(([^()]*)\)$", arg)
    if t:
        parts = [p.strip() for p in t[1].split(",")]
        if all(p in FLAGS or re.match(r"(기기|OS|앱|인자)\s+\S", p) for p in parts):  # 이름에 든 괄호와 가른다
            for p in parts:
                k, _, v = (p, "", True) if p in FLAGS else p.partition(" ")
                opt[k] = v
            arg = arg[:t.start()]
    return {"cmd": cmd, "arg": arg.strip(), "opt": opt, "want": parse_want(want), "line": line.strip()}


def parse_want(text):
    out = []
    for w in [x.strip() for x in text.split(";") if x.strip()]:
        k, _, name = w.partition(" ")
        val = None
        if k == "값":
            name, eq, val = name.rpartition(" = ")
            if not eq:
                raise Usage(f"값 기대는 `값 <이름> = <값>` 이다: {w}")
        if k not in ("보임", "안보임", "켜짐", "꺼짐", "값") or not name.strip():
            raise Usage(f"모르는 기대: {w}")
        out.append((k, name.strip(), val and val.strip(), w))
    return out


def lint(step):
    """돌리기 전에 알 수 있는 잘못. 없으면 빈 글."""
    c, a, o, w = step["cmd"], step["arg"], step["opt"], step["want"]
    verb, odd = a.split(" ")[0], sorted(set(o) - OPTS.get(c, set()))
    if odd or {"길게", "두 번"} <= set(o):
        return f"{c} 에 쓸 수 없는 옵션: {', '.join(odd)}" if odd else "길게와 두 번은 함께 쓰지 않는다"
    if c in ("open", "clear") and a:
        return f"{c} 는 인자를 받지 않는다"
    if c == "ready" and a and not os.path.isdir(a):
        return "앱 파일(.app)이 없다. 이미 깔린 앱은 ready 만 부른 뒤 `app 켜기 <번들 ID>` 로 연다"
    if c == "press" and not a:
        return "누를 이름이 없다"
    if c == "press" and not w and "스위치" not in o:
        return "기대가 없다. 누른 뒤 무엇이 보여야 하는지 `→` 뒤에 적는다"
    if c == "app" and (verb not in ("켜기", "끄기", "뒤로", "되돌리기", "링크", "푸시")):
        return "app 다음은 켜기 · 끄기 · 뒤로 · 되돌리기 · 링크 · 푸시 가운데 하나다"
    if c == "app" and verb in ("링크", "푸시") and not w:
        return "기대가 없다. 도구는 다른 화면에 머물러도 성공이라고 답한다"
    if c == "move" and verb not in ("찾기", "위로", "아래로", "왼쪽", "오른쪽", "뒤로", "끌기", "슬라이더", "벌리기", "오므리기"):
        return "move 다음의 말을 모른다"
    if c == "move" and verb in ("뒤로", "끌기", "벌리기", "오므리기") and not w:
        return "기대가 없다"
    if c == "turn" and a not in ("가로", "세로", "접기", "펴기"):
        return "turn 다음은 가로 · 세로 · 접기 · 펴기 가운데 하나다"
    if c in ("set", "type") and "=" not in a:
        return "`이름 = 값` 꼴이 아니다"
    if c == "type" and not a.partition("=")[2].strip():
        return "넣을 글자가 없다"
    if c in ("shot", "rec", "go") and not a:
        return "이름이 없다"
    if c in ("shot", "rec") and re.search(r"[/\\]|^\.", a):
        return "파일 이름에 폴더를 적지 않는다"
    if c == "check" and not (w or parse_want(a)):
        return "볼 것이 없다"
    return ""


# ── 시뮬 한 대 ──────────────────────────────────────────────────────────────

class Sim:
    def __init__(self, name, args, data):
        self.args, self.data = args, data
        self.conf = pf.pairs(data, "시뮬레이터")
        self.app = self.conf.get("앱", "")
        self.name, self.undo, self.shut, self.rec, self.lang, self.seen = name, [], [], None, None, []
        self.approved, self.held, self.asked = set(args.approved), None, None
        self.since = datetime.datetime.now()
        d = find_device(name)
        self.udid, self.kind, self.os = (d["udid"], d["type"], d["os"]) if d else ("", "", "")

    # 바깥 도구 ---------------------------------------------------------------

    def run(self, *cmd, timeout=30, ok=True):
        r = call(cmd, timeout)
        if ok and r.returncode:
            raise Stop(f"{cmd[0]} {cmd[1] if len(cmd) > 1 else ''} 실패: {(r.stderr or r.stdout).strip()[-160:]}")
        return r

    def axe(self, *a, **k):
        return self.run(axe_path(), *a, "--udid", self.udid, **k)

    def ctl(self, verb, *a, **k):
        return self.run("xcrun", "simctl", verb, self.udid, *a, **k)

    def device(self, *a):
        r = self.run("xcrun", "devicectl", "device", *a, "-d", self.udid, "-q", "-j", "-")
        try:
            return json.loads(r.stdout)["result"]
        except (ValueError, KeyError):
            raise Stop("기기 상태를 읽지 못했다")

    # 화면 읽기 ---------------------------------------------------------------

    def read(self):
        """화면의 이름 목록. 읽지 못하면 빈 목록이 아니라 예외다 — 빈 목록에서는 '안보임' 이 저절로 맞는다."""
        if self.held:   # 오래 도는 명령이 30분을 넘겨도 놓은 것으로 보이지 않게 한다
            os.utime(self.held)
        for n in range(3):
            r = self.axe("describe-ui", ok=False)
            try:
                roots = json.loads(r.stdout) if r.returncode == 0 else None
            except ValueError:
                roots = None
            if roots:
                items = []
                for root in roots if isinstance(roots, list) else [roots]:
                    flatten(root, items)
                f = items[0]["box"]
                if self.folding():  # 뿌리의 크기는 펼치거나 돌린 뒤에도 앞의 방향을 말한다. 요소의 자리는 켜진 화면 기준이다
                    f[2:] = [self.screen()[k] for k in ("width", "height")]
                if f[2] > 0 and len(items) > 1:
                    self.fill(items)
                    return Screen(items, f[2], f[3], str((roots[0] if isinstance(roots, list) else roots).get("pid")))
            time.sleep(0.3 * (n + 1))
        raise Stop("화면을 읽지 못했다")

    def fill(self, items):
        """일부 iOS 는 스위치가 든 줄을 이름 없는 묶음으로만 준다. 그 자리를 물으면 안이 나온다. 채우지 않으면 '안보임' 이 저절로 맞는다."""
        w, h = items[0]["box"][2:]
        named = [i["box"] for i in items[1:] if i["name"]]
        rows = dict.fromkeys(tuple(i["box"]) for i in items[1:] if i["type"] == "Group" and not i["name"] and i["box"][2] >= 44 and 28 <= i["box"][3] <= 200)
        rows = [b for b in rows if 0 <= b[0] + b[2] / 2 <= w and 0 <= b[1] + b[3] / 2 <= h and not any(inside(b, n) or inside(n, b) for n in named)]

        def ask(b):
            r = self.axe("describe-ui", "--point", f"{b[0] + b[2] / 2:.0f},{b[1] + b[3] / 2:.0f}", ok=False)
            if r.returncode and "No translation object" in r.stderr + r.stdout:  # 그 자리에 아무것도 없다
                return []
            try:
                got, n = [items[0]], json.loads(r.stdout)
            except ValueError:
                raise Stop("화면의 빈 줄을 읽지 못했다")
            for x in n if isinstance(n, list) else [n]:  # 이름 있는 요소의 안쪽 조각은 물을 때마다 나왔다 안 나왔다 한다
                flatten({**x, "children": []} if x.get("AXLabel") else x, got)
            return [i for i in got[1:] if i["name"] and inside(i["box"], b)]

        with ThreadPoolExecutor(4) as ex:
            for more in ex.map(ask, rows):
                items += more

    def until(self, want, seconds):
        """기대가 모두 맞을 때까지 기다린다. 맞으면 None, 끝까지 아니면 어긋난 기대와 마지막 화면."""
        end, last, self.seen = time.time() + seconds, None, want
        while True:
            try:
                s = self.read()
                miss = [w for w in want if not s.holds(w)]
                if not miss:
                    return None
                last = (miss, s)
            except Stop:
                last = last if time.time() < end else None
                if last is None:
                    raise
            if time.time() >= end:
                return last
            time.sleep(0.25)

    def expect(self, want, what, seconds=None):
        r = self.until(want, self.args.wait if seconds is None else seconds)
        if r:
            self.dead()
            raise Wrong(f"{what} 뒤 " + ", ".join(f'"{w[3]}" 이 아니다{r[1].near(w)}' for w in r[0]))

    def alive(self, app):
        r = self.ctl("spawn", "launchctl", "list", ok=False)
        if r.returncode:
            raise Stop("앱이 살아 있는지 읽지 못했다")
        return f"UIKitApplication:{app}[" in r.stdout

    def dead(self):
        if self.app and getattr(self, "started", False) and not self.alive(self.app):
            raise Wrong("앱이 꺼졌다")

    # 덮은 것 -----------------------------------------------------------------

    def cover(self, s, keep=None):
        """화면을 덮은 것. (표의 줄 또는 None, 이름). keep = 지금 누르려는 이름이 그 창 안에 있으면 덮은 것이 아니다."""
        for row in self.data.get("팝업", []):
            hit = s.has(row.get("알아보는 글자", ""))
            if hit and not (keep and keep in row.get("닫는 자리", "")):
                return row, hit["name"]
        top = s.modal()
        if top and not (keep and any(i["name"] == keep and inside(i["box"], top["box"]) for i in s.items)):
            return None, top["name"]
        return None

    def cmd_clear(self, a="", o=None, w=(), keep=None, photo=True):
        n = len(self.shut)
        for _ in range(6):
            s = self.read()
            c = self.cover(s, keep)
            if not c and photo:
                c = self.photo_cover()
            if not c:
                return "닫았다" if self.shut[n:] else "덮은 것이 없다"
            row, name = c
            if row is None:
                no = next((i for i in s.items if i["name"] in DENY), None)
                if not no:
                    raise Stop(f'표에 없는 창이 덮었다: "{name[:40]}"')
                self.touch(*center(no))
            else:
                self.close(row, s)
            end = time.time() + max(self.args.wait, 1)
            while (left := self.still(name, row)) and time.time() < end:
                time.sleep(0.25)
            if not left:
                self.shut.append(f"{self.item} {name[:40]}".strip())
                print(f"[{self.name}] 닫은 창: {name[:40]}", flush=True)
        raise Stop("창을 여섯 번 닫아도 남아 있다")

    def still(self, name, row):
        s = self.read()
        return bool(s.has(name)) or bool(row and row.get("닫는 자리", "").startswith(("자리", "글자")) and self.photo_cover())

    def close(self, row, s):
        how, _, arg = row.get("닫는 자리", "").partition(" ")
        arg = arg.strip()
        if how == "버튼":
            self.allowed(arg)
            self.touch(*center(self.pick(s, arg, None)))
        elif how == "자리":
            x, y = (float(v.strip("%")) / 100 for v in arg.split())
            for name in s.under(x * s.w, y * s.h) + [t[2] for t in self.words() if abs(t[0] - x) * s.w <= 60 and abs(t[1] - y) * s.h <= 22]:   # 이름이 없는 그림 단추면 표에 적은 자리를 믿는다
                self.allowed(name)
            self.touch(x * s.w, y * s.h)
        elif how == "글자":
            t = min((t for t in self.words() if arg in t[2]), key=lambda t: len(t[2]), default=None)   # 똑같은 글자가 먼저다
            if not t:
                raise Stop(f'사진에서 "{arg}" 글자를 찾지 못했다')
            for name in [t[2]] + s.under(t[0] * s.w, t[1] * s.h):   # 찾은 글자 전체나 그것을 감싼 단추가 위험한 말일 수 있다
                self.allowed(name)
            self.touch(t[0] * s.w, t[1] * s.h)
        else:
            raise Stop(f'팝업 표의 닫는 자리를 알 수 없다: "{row.get("닫는 자리", "")}"')

    def photo_cover(self):
        """이름 목록에 안 나오는 웹 창. 표에 자리나 글자로 적은 줄이 있을 때만 사진을 읽는다."""
        rows = [r for r in self.data.get("팝업", []) if r.get("닫는 자리", "").startswith(("자리", "글자"))]
        if not rows:
            return None
        text = [t[2] for t in self.words()]
        return next(((r, r["알아보는 글자"]) for r in rows if any(r["알아보는 글자"] in t for t in text)), None)

    def words(self):
        with tempfile.TemporaryDirectory(prefix="sim-ocr.") as d:
            p = os.path.join(d, "s.png")
            self.ctl("io", "screenshot", p)
            r = self.run(ocr_path(), p, timeout=60)
        out = []
        for line in r.stdout.split("\n"):
            m = re.match(r"([\d.]+) ([\d.]+) [\d.]+ (.+)", line)
            if m:
                out.append((float(m[1]), float(m[2]), m[3]))
        return out

    # 손 ---------------------------------------------------------------------

    def touch(self, x, y, hold=0.1):
        self.axe("touch", "-x", str(round(x)), "-y", str(round(y)), "--down", "--up", "--delay", str(hold))

    def pick(self, s, name, kinds):
        """이름으로 하나를 고른다. 같은 이름이 여럿이면 한 상자가 나머지를 모두 감쌀 때만 그것을 고른다."""
        same = [i for i in s.items if i["name"] == name and s.shown(i)]
        c = [i for i in same if not kinds or i["type"] in kinds]
        if same and not c:
            raise Stop(f'"{name}" 은 보이는데 적은 종류가 아니다: ' + ", ".join(dict.fromkeys(kind_name(i["type"]) for i in same)))
        if not c:
            raise Stop(f'"{name}" 이 화면에 없다{s.near(("보임", name, None, ""))}')
        for i in c:
            if all(inside(j["box"], i["box"]) for j in c):
                return next((j for j in c if j["type"] in KINDS["스위치"]), i)
        raise Stop(f'"{name}" 이 {len(c)}곳이라 누르지 않았다: ' + ", ".join(f"{kind_name(i['type'])} {at(i)}" for i in c) + ". 종류를 괄호로 적는다")

    def allowed(self, name):
        low = name.lower()
        bad = next((d for d in DANGER + pf.words(self.conf.get("누르면 안 되는 낱말")) if d.lower() in low), None)
        if not bad:
            return
        if not self.approved & {name, self.item}:
            raise Stop(f'"{name}" 은 되돌리기 어려워 누르지 않았다. 사용자가 이 항목을 짚어 승인해야 한다')
        if self.name not in pf.words(self.conf.get("시험 계정 시뮬")):
            raise Stop(f'"{name}" 은 시험 계정 시뮬에서만 누른다. 이 시뮬은 프로젝트 파일에 그렇게 적혀 있지 않다')

    item = ""

    def fresh(self, s, w):
        if w and all(s.holds(x) for x in w):
            raise Stop("이미 맞음 — 하기 전부터 기대가 맞아 있어 그 덕분인지 알 수 없다")

    def cmd_press(self, a, o, w):
        kinds = tuple(t for k in KINDS if k in o for t in KINDS[k])
        self.allowed(a)
        self.cmd_clear(keep=a, photo=False)
        s = self.read()
        try:
            it = self.pick(s, a, kinds)
        except Stop:
            if not self.photo_cover():
                raise
            self.cmd_clear(keep=a)
            s = self.read()
            it = self.pick(s, a, kinds)
        if not it["enabled"]:
            raise Stop(f'"{a}" 이 꺼져 있어 누를 수 없다')
        if not w and it["value"] in ON + OFF:
            w = [("꺼짐" if it["value"] in ON else "켜짐", a, None, ("꺼짐 " if it["value"] in ON else "켜짐 ") + a)]
        if not w:
            raise Usage("기대가 없다")
        self.fresh(s, w)
        for n in range(1 if "서버" in o else 2):
            if n:
                s = self.read()
                it = self.pick(s, a, kinds)
            x, y = center(it)
            if s.behind_keyboard(it):
                raise Stop(f'"{a}" 이 자판에 가려 있다. 먼저 자판을 내린다')
            if "두 번" in o:
                self.axe("tap", "-x", str(round(x)), "-y", str(round(y)), "--count", "2", "--tap-style", "physical")
            else:
                self.touch(x, y, 1.0 if "길게" in o else 0.1)
            r = self.until(w, self.args.wait)
            if not r:
                return ", ".join(x[3] for x in w) + (" (두 번째 누름에서)" if n else "")
            c = self.cover(r[1], a)
            if c and c[0] is None:
                raise Stop(f'누른 뒤 표에 없는 창이 덮었다: "{c[1][:40]}"')
            if not any(i["name"] == a for i in r[1].items):
                break  # 화면은 바뀌었는데 기대와 다르다. 같은 이름을 다시 누를 자리가 없다
        self.dead()
        raise Wrong("누른 뒤 " + ", ".join(f'"{x[3]}" 이 아니다{r[1].near(x)}' for x in r[0]) + (". 자판이 떠 있어 그 위의 막대에 가려졌을 수 있다" if r[1].keyboard() else ""))

    def cmd_type(self, a, o, w):
        field, _, text = (p.strip() for p in (a if not a.startswith("=") else " " + a).partition("="))
        self.cmd_clear(keep=field, photo=False)
        s = self.read()
        fields = lambda x: [i for i in x.items if i["type"] in KINDS["입력칸"]]
        # 이름이 빈 칸은 안내 글자가 값으로 온다. 화면에 보이는 그 글자로도 고른다
        bare = [i for i in fields(s) if field and not i["name"] and i["value"] == field and s.shown(i)]
        f = bare[0] if len(bare) == 1 and not any(i["name"] == field for i in fields(s)) else self.pick(s, field, KINDS["입력칸"]) if field else None
        if not f:
            c = [i for i in fields(s) if s.shown(i)]
            if len(c) != 1:
                raise Stop(f"입력칸이 {len(c)}곳이다. 칸 이름을 적는다")
            f = c[0]
        if f["secret"]:
            raise Stop("비밀번호 칸이다. 비밀번호는 사용자가 직접 넣는다")
        noname = lambda x: [i["value"] for i in fields(x) if not i["name"]]
        before, olds = f["value"], noname(s)
        if before == text:
            raise Stop("이미 맞음 — 넣기 전부터 그 글자가 들어 있어 넣은 덕분인지 알 수 없다")
        if not f["name"] and olds.count(before) > 1:
            raise Stop(f'이름 없는 칸 {olds.count(before)}곳의 값이 같아("{before[:20]}") 어느 칸에 들어갔는지 가를 수 없다')
        self.touch(*center(f))
        end = time.time() + self.args.wait
        while time.time() < end and not self.read().keyboard():
            time.sleep(0.25)
        import keys_ko
        ko = keys_ko.needs(text)
        if ko:
            self.axe("type", keys_ko.keys(text), "--layout", "us")
        else:
            self.axe("type", text)

        def landed():
            """고른 칸에 들어갔나. 이름 목록은 어느 칸에 커서가 있는지 말하지 않으므로 어느 값이 바뀌었는지로 본다."""
            now = self.read()
            if f["name"]:
                return any(i["name"] == f["name"] and i["value"] == text for i in fields(now))
            news = noname(now)
            return news.count(before) < olds.count(before) and news.count(text) > olds.count(text)   # 자판이 올라오면 칸의 자리와 차례가 바뀔 수 있다
        end = time.time() + self.args.wait
        while time.time() < end:
            if landed():
                break
            time.sleep(0.25)
        else:
            raise Stop(f'칸의 값이 넣은 글자와 다르다(넣기 전 "{before[:20]}"). 한글이면 시뮬의 자판이 한국어인지 본다' if ko else f'칸의 값이 넣은 글자와 다르다(넣기 전 "{before[:20]}")')
        if "엔터" in o:
            self.axe("key", "40")
        if "내림" in o:
            end, b = time.time() + self.args.wait, None
            while top := (s := self.read()).keyboard():
                if not b:   # 자판 바로 위의 버튼만 누른다. 화면 위쪽에 있는 같은 이름은 화면을 닫는다
                    b = next((i for n in HIDE for i in s.items if i["name"] == n and top - 120 <= center(i)[1] < top), None)
                    if b:
                        self.touch(*center(b))
                if time.time() > end:
                    raise Stop("자판이 내려가지 않았다" if b else "자판 바로 위에 자판을 내릴 버튼이 없다. 엔터로 내려가는 칸이면 `엔터` 를 붙인다")
                time.sleep(0.25)
        if w:
            self.expect(w, "글자를 넣은")
        return f'칸의 값 = "{text}"'

    def swipe(self, s, way, part=0.5):
        x, y, d = s.w / 2, s.h / 2, part / 2
        dx, dy = {"위로": (0, d), "아래로": (0, -d), "왼쪽": (d, 0), "오른쪽": (-d, 0)}[way]
        self.axe("swipe", "--start-x", str(round(x - dx * s.w)), "--start-y", str(round(y - dy * s.h)),
                 "--end-x", str(round(x + dx * s.w)), "--end-y", str(round(y + dy * s.h)), "--duration", "0.4")

    def cmd_move(self, a, o, w):
        verb, _, arg = a.partition(" ")
        arg = arg.strip()
        s = self.read()
        if verb == "찾기":  # 아래쪽 끝까지 본 뒤 위쪽 끝까지 본다. 화면이 안 바뀌면 끝이다
            self.cmd_clear(photo=False)
            for way in ("아래로", "위로"):
                for _ in range(40):
                    s = self.read()
                    if any(i["name"] == arg and s.shown(i, 0.08) for i in s.items):
                        return f'"{arg}" 이 보인다'
                    self.swipe(s, way)
                    time.sleep(min(0.6, self.args.wait))
                    if self.read().key() == s.key():
                        break
            raise Stop(f'위아래 끝까지 봐도 "{arg}" 이 없다')
        slid = verb in ("위로", "아래로", "왼쪽", "오른쪽")
        if not slid:
            self.fresh(s, w)
        if slid:
            self.swipe(s, verb)
        elif verb == "뒤로":
            self.axe("gesture", "swipe-from-left-edge")
        elif verb == "끌기":
            p, _, q = (x.strip() for x in arg.partition("=>"))
            (x1, y1), (x2, y2) = center(self.pick(s, p, None)), center(self.pick(s, q, None))
            self.axe("drag", "--start-x", str(round(x1)), "--start-y", str(round(y1)), "--end-x", str(round(x2)), "--end-y", str(round(y2)), "--hold", "0.6")
        elif verb == "슬라이더":
            n, _, v = (x.strip() for x in arg.partition("="))
            it = self.pick(s, n, KINDS["슬라이더"])
            self.axe("slider", "--label", n, "--value", v)
            now = self.pick(self.read(), n, KINDS["슬라이더"])["value"]
            m = re.search(r"[\d.]+", now)
            if not m or abs(float(m[0]) * (100 if float(m[0]) <= 1 and "%" not in now else 1) - float(v)) > 3:
                raise Wrong(f'슬라이더 값이 "{now}" 이다(넣기 전 "{it["value"]}")')
            return f'값 {n} = {now}'
        else:
            x, y = center(self.pick(s, arg, None)) if arg else (s.w / 2, s.h / 2)
            self.axe("gesture", "pinch", "-x", str(round(x)), "-y", str(round(y)), "--scale", "2" if verb == "벌리기" else "0.5")
        end = time.time() + self.args.wait
        while (slid or not w) and self.read().key() == s.key():   # 밀기 전부터 맞던 기대도 있다. 화면이 움직인 것을 먼저 본다
            if time.time() > end:
                raise Stop("화면이 움직이지 않았다")
            time.sleep(0.25)
        if w:
            self.expect(w, verb)
        return ", ".join(x[3] for x in w) or "화면이 움직였다"

    # 앱과 기기 -----------------------------------------------------------------

    def launch(self, app, extra=()):
        args = [*(self.conf.get("실행 인자", "").split() if app == self.conf.get("앱") else ()), *extra]
        if self.lang:
            args += ["-AppleLanguages", f"({self.lang})"]
        self.ctl("terminate", app, ok=False)
        self.front(app, args)
        self.app, self.started = app, True

    def front(self, app, args=()):
        """앱을 앞으로 부르고 그 앱의 이름 목록이 읽힐 때까지 기다린다. 목록은 화면보다 몇 초 늦게 바뀌어, 기다리지 않으면 앞 앱의 이름을 읽는다."""
        pid = self.ctl("launch", app, *args, timeout=60).stdout.rsplit(":", 1)[-1].strip()
        end = time.time() + max(self.args.wait * 4, 1)
        while True:
            s = self.read()
            if s.pid == pid or (s.app in ("", " ") and s.modal()):
                return  # 권한 창이 위에 있으면 뿌리가 시스템의 것이고 이름이 비어 있다
            if time.time() > end:
                if not self.alive(app):
                    raise Wrong("앱을 켰는데 떠 있지 않다")
                raise Stop("앱은 켜졌는데 이름 목록이 아직 앞 앱의 것이다")
            time.sleep(0.3)

    def cmd_app(self, a, o, w):
        verb, _, arg = a.partition(" ")
        arg = arg.strip()
        app = o.get("앱") or (arg if verb in ("켜기", "끄기", "되돌리기") and arg else self.app)
        if not app:
            raise Usage("앱 이름을 모른다. 프로젝트 파일에 적거나 명령에 적는다")
        if verb == "켜기":
            self.launch(app, o.get("인자", "").split())
            first = w or ([("보임", self.conf["첫 화면 글자"], None, "보임 " + self.conf["첫 화면 글자"])] if app == self.conf.get("앱") and self.conf.get("첫 화면 글자") else [])
            if first:
                self.cmd_clear()
                self.expect(first, "앱을 켠", self.args.wait * 4)
            return "앱이 떠 있다" + (f", {first[0][3]}" if first else "")
        if verb == "끄기":
            self.ctl("terminate", app, ok=False)
            self.started = False
            if self.alive(app):
                raise Wrong("앱이 꺼지지 않았다")
            return "앱이 꺼졌다"
        if verb == "뒤로":
            was = self.read().app
            self.axe("button", "home")
            end = time.time() + self.args.wait
            while self.read().app == was:
                if time.time() > end:
                    raise Wrong("홈 화면으로 가지 않았다")
                time.sleep(0.25)
            if not self.alive(app):
                raise Wrong("뒤로 보냈더니 앱이 꺼졌다")
            return "홈 화면이고 앱은 살아 있다"
        if verb == "되돌리기":
            if not self.alive(app):
                raise Wrong("되돌리려는데 앱이 꺼져 있다")
            self.front(app)
            if w:
                self.expect(w, "되돌린")
            return "되돌렸다"
        if verb == "푸시" and not os.path.isfile(arg):
            raise Usage(f"푸시 파일이 없다: {arg}")
        self.fresh(self.read(), w)
        self.ctl(*(("openurl", arg) if verb == "링크" else ("push", app, arg)))
        self.expect(w, verb, self.args.wait * 2)
        return ", ".join(x[3] for x in w)

    def cmd_ready(self, a, o, w):
        if not self.udid:
            if "기기" not in o or "OS" not in o:
                raise Stop(f'"{self.name}" 이라는 시뮬이 없다. 새로 만들려면 (기기 <종류>, OS <판>) 을 적는다')
            rt = "com.apple.CoreSimulator.SimRuntime.iOS-" + o["OS"].replace(".", "-")
            r = call(("xcrun", "simctl", "create", self.name, o["기기"], rt), 60)
            if r.returncode:
                raise Stop(f"시뮬을 만들지 못했다: {r.stderr.strip()[-160:]}")
            self.udid, self.kind, self.os = r.stdout.strip(), o["기기"], o["OS"]
        self.own()
        self.ctl("boot", ok=False)
        self.ctl("bootstatus", "-b", timeout=300)
        note = []
        if a:
            app, want = build_of(a)
            self.ctl("install", a, timeout=180)
            if self.installed(app) != want:
                raise Stop("깔린 앱이 요청한 빌드가 아니다")
            self.app = app
            note.append(f"빌드 {want[:8]} 확인")
        if self.app:
            note.append(self.cmd_app("켜기", {"앱": self.app}, w))
            note.append({True: "로그인됨", False: "로그인 안 됨", None: "로그인 여부는 모름(프로젝트 파일에 확인하는 길이 없다)"}[self.login()])
        return ", ".join(note) or "켜졌다"

    def installed(self, app):
        r = self.ctl("get_app_container", app, "app", ok=False)
        return build_of(r.stdout.strip())[1] if r.returncode == 0 else ""

    def login(self):
        """True · False · None(확인할 길이 없음). 확인하는 길은 `<명령>; … → <기대>` 한 줄이다."""
        how = self.conf.get("로그인 확인")
        if not how:
            return None
        way, _, want = how.partition("→")
        for line in [x for x in way.split(";") if x.strip()]:
            self.step(parse(line))
        return self.until(parse_want(want), self.args.wait) is None

    def own(self):
        """한 시뮬은 한 작업만 쓴다. 표시 파일에 쓰는 폴더를 적고, 30분 넘게 안 쓰면 놓은 것으로 본다."""
        # ponytail: 시간으로만 놓는다. 세션이 끝난 것을 알 수 있게 되면 그때 바꾼다
        d = os.path.join(os.environ.get("FZ_RUN_STATE") or os.path.expanduser("~/.fz/runs"), "sim")
        os.makedirs(d, exist_ok=True)
        p, self.held = os.path.join(d, self.udid), None
        me = os.environ.get("CLAUDE_CODE_SESSION_ID") or f"{os.getsid(0)} {os.path.realpath(self.args.out)}"   # 세션 번호가 없으면 같은 창에서 같은 폴더로 부른 것을 한 작업으로 본다
        with open(p, "a+", encoding="utf-8") as f:
            fcntl.flock(f, fcntl.LOCK_EX)   # 둘이 함께 들어오면 둘 다 빈 표시를 본다. 보기와 쓰기를 한 묶음으로 한다
            f.seek(0)
            if f.read() not in ("", me) and time.time() - os.path.getmtime(p) < 1800:
                raise Stop(f'"{self.name}" 은 다른 작업이 쓰고 있다(30분 안에 조작함). 다른 시뮬을 쓰거나 기다린다')
            f.truncate(0)
            f.write(me)
        self.held = p   # 얻은 뒤에만 시각을 새로 한다. 거절당한 쪽이 남의 표시를 늘리지 않는다

    def cmd_open(self, a, o, w):
        dev = self.run("xcode-select", "-p").stdout.strip()
        for p in (os.path.join(dev, "../Applications/DeviceHub.app"), os.path.join(dev, "Applications/Simulator.app")):
            if os.path.isdir(p):
                name = os.path.basename(p)[:-4]
                self.run("open", p)
                end = time.time() + max(self.args.wait, 1)
                while self.run("pgrep", "-x", name, ok=False).returncode:
                    if time.time() > end:
                        raise Stop("시뮬 창이 뜨지 않았다")
                    time.sleep(0.25)
                return f"{name} 이 떠 있다"
        raise Stop("시뮬 창 프로그램을 찾지 못했다")

    def cmd_turn(self, a, o, w):
        if a in ("접기", "펴기"):
            self.axe("hinge", "set", "0" if a == "접기" else "180")
            end = time.time() + max(self.args.wait * 2, 1)
            while self.folded() != (a == "접기"):
                if time.time() > end:
                    raise Wrong(f"{a} 를 보냈는데 화면이 그대로다")
                time.sleep(0.3)
            return "접혔다" if a == "접기" else "펴졌다"
        if self.folding():
            turned = lambda: (self.screen()["orientation"] == "landscape") == (a == "가로")
            if not turned():
                self.axe("rotate", "right" if a == "가로" else "left", ok=False)
                if not turned():
                    raise Wrong(f"기기가 {a} 로 돌지 않았다")
            return f"화면이 {a} 다"
        want = "landscapeLeft" if a == "가로" else "portrait"
        self.run("xcrun", "devicectl", "device", "orientation", "set", "-d", self.udid, want)
        end = time.time() + max(self.args.wait, 1)
        while self.device("orientation", "get").get("deviceOrientationNonFlat") != want:
            if time.time() > end:
                raise Wrong(f"기기가 {a} 로 돌지 않았다")
            time.sleep(0.3)
        time.sleep(min(1, self.args.wait))
        s = self.read()
        wide = s.w > s.h
        return f"기기는 {a} 이고 앱은 {'가로' if wide else '세로'} 다" + ("" if wide == (a == "가로") else "(앱이 돌지 않는 화면일 수 있다)")

    def screen(self):
        """접는 기기에서 지금 켜진 화면."""
        try:
            return json.loads(self.run(axe_path(), "--output", "json", "displays", "--udid", self.udid).stdout)["data"]["result"]["activeScreen"]
        except (ValueError, KeyError, TypeError):
            raise Stop("켜진 화면을 읽지 못했다")

    def folded(self):
        """접는 기기에서 바깥 화면이 켜져 있으면 True, 안쪽이면 False, 접지 않는 기기면 None."""
        return self.screen()["role"] == "outer" if self.folding() else None

    def change(self, name, val, read, write, back=None):
        """지금 값을 읽고, 바꾸고, 되돌릴 길을 적고, 다시 읽어 확인한다."""
        was = read()
        write(val)
        self.undo.append((name, back or (lambda: write(was))))
        if read() != val:
            raise Wrong(f"{name} 을 다시 읽으니 바뀌지 않았다")
        return f"{name} {was} 에서 {val}"

    def cmd_set(self, a, o, w):
        name, _, val = (x.strip() for x in a.partition("="))
        on = val in ("켬", "on")
        ui = {"다크": ("appearance", "dark" if on else "light"), "대비": ("increase_contrast", "enabled" if on else "disabled"), "글자크기": ("content_size", val)}
        axe_opt = {"움직임줄이기": "reduce-motion", "투명도줄이기": "reduce-transparency"}
        if name in ui:
            k, v = ui[name]
            return self.change(name, v, lambda: self.ctl("ui", k).stdout.strip(), lambda x: self.ctl("ui", k, x))
        if name in axe_opt:
            k = axe_opt[name]

            def now():
                m = re.search(k.replace("-", "[- ]?") + r"\W+(on|off)", self.axe("settings", "show").stdout, re.I)
                if not m:
                    raise Stop(f"{name} 의 지금 값을 읽지 못했다")
                return m[1].lower()
            return self.change(name, "on" if on else "off", now, lambda x: self.axe("settings", "set", f"--{k}", x))
        if name == "느린움직임":
            key = "com.apple.UIKit.SimulatorSlowMotionAnimationState"
            return self.change(name, "1" if on else "0", lambda: "".join(self.ctl("spawn", "notifyutil", "-g", key).stdout.split()[-1:]) or "0",
                               lambda x: (self.ctl("spawn", "notifyutil", "-s", key, x), self.ctl("spawn", "notifyutil", "-p", key))) + ". 녹화한 시간은 실제보다 길다"
        if name == "언어":
            was, self.lang = self.lang, val
            self.undo.append((name, lambda: setattr(self, "lang", was)))
            return f"다음에 앱을 켤 때부터 {val}"
        if name == "위치":
            self.ctl("location", *(("clear",) if val == "끔" else ("set", val)))
            self.undo.append((name, lambda: self.ctl("location", "clear") and "위치(지정한 것은 지웠고, 그 전에 지정돼 있던 값은 알 수 없다)"))
            return "위치를 보냈다(다시 읽는 길이 없어 앱에서 봐야 한다)"
        if name == "상태막대":
            bar = lambda: ", ".join(x.strip() for x in self.ctl("status_bar", "list").stdout.split("\n") if x.strip() and not x.startswith(("Current", "=")))
            was = bar()
            if val == "원래":
                self.ctl("status_bar", "clear")
                return f"상태막대의 고정을 지웠다(고정돼 있던 값: {was or '없음'})"
            if "Time: 9:41" in was.split(", "):
                return "상태막대가 이미 9:41 로 고정돼 있어 그대로 두었다"
            if was:
                raise Stop(f"상태막대가 다른 값으로 고정돼 있다({was}). 그 값으로 되돌릴 수 없어 바꾸지 않았다. 지워도 되면 먼저 `set 상태막대 = 원래` 를 한다")
            self.ctl("status_bar", "override", "--time", "9:41", "--batteryState", "charged", "--batteryLevel", "100")
            self.undo.append((name, lambda: self.ctl("status_bar", "clear")))
            if "Time: 9:41" not in bar().split(", "):
                raise Wrong("상태막대가 바뀌지 않았다")
            return "상태막대 9:41 고정"
        if name.startswith(("권한 ", "저장값 ")) and not self.app:
            raise Usage("앱 이름을 모른다. 프로젝트 파일에 적거나 먼저 `app 켜기 <번들 ID>` 를 한다")
        if name.startswith("권한 "):
            verb = {"허용": "grant", "거절": "revoke", "처음으로": "reset"}.get(val)
            if not verb:
                raise Usage("권한 값은 허용 · 거절 · 처음으로 가운데 하나다")
            live = self.alive(self.app)
            self.ctl("privacy", verb, name[3:].strip(), self.app)
            self.undo.append((name, None))   # 지금 값을 읽는 길이 없어 되돌리지 못한다. 못 되돌렸다고 알린다
            off = live and not self.alive(self.app)   # iOS 는 권한이 바뀐 앱을 끈다. 그대로 두면 다음 명령이 홈 화면을 본다
            if off:
                self.launch(self.app)
            return f"권한을 보냈{'고 앱을 다시 켰' if off else ''}다(다시 읽는 길이 없어 앱에서 봐야 한다)"
        if name.startswith("저장값 "):
            key = name[4:].strip()

            def now():
                r = self.ctl("spawn", "defaults", "read", self.app, key, ok=False)
                return r.stdout.strip() if r.returncode == 0 else None
            was, kind = now(), "-string"
            if was is not None:
                t = self.ctl("spawn", "defaults", "read-type", self.app, key).stdout.split()[-1:]
                kind = {"boolean": "-bool", "integer": "-int", "float": "-float", "string": "-string"}.get("".join(t))
                if not kind:
                    raise Stop(f"{name} 은 글자나 숫자가 아니라 원래대로 되돌릴 수 없어 바꾸지 않았다")
                was = {"1": "true", "0": "false"}.get(was, was) if kind == "-bool" else was   # 읽으면 1 인데 쓸 때는 1 을 받지 않는다
            back = ("delete", self.app, key) if was is None else ("write", self.app, key, kind, was)
            self.change(name, val, now, lambda x: self.ctl("spawn", "defaults", "write", self.app, key, x), lambda: self.ctl("spawn", "defaults", *back))
            return f"{name} = {val}. 켜져 있는 앱은 옛 값을 쥐고 있을 수 있으니 앱을 다시 켠다"
        raise Usage(f"모르는 설정: {name}")

    def restore(self):
        """set 으로 바꾼 것을 거꾸로 되돌린다. 못 되돌린 것의 이름을 준다."""
        left = []
        while self.undo:
            name, fn = self.undo.pop()
            try:
                said = fn() if fn else name   # 글로 답하면 다 되돌리지는 못한 것이다
                if isinstance(said, str):
                    left.append(said)
            except (Stop, OSError):
                left.append(name)
        return left

    # 화면 남기기 -----------------------------------------------------------------

    def cmd_go(self, a, o, w):
        row = next((r for r in self.data.get("화면까지 가는 길", []) if r.get("화면") == a), None)
        if not row:
            raise Stop(f'"{a}" 까지 가는 길이 프로젝트 파일에 없다. 가는 길을 묻는다')
        for line in split_steps(row.get("가는 길", "")):
            self.step(parse(line))
        goal = parse_want("보임 " + row["도착 글자"]) if row.get("도착 글자") else []
        if goal + list(w):
            self.expect(goal + list(w), f"{a} 로 간", self.args.wait * 2)
        else:
            raise Stop(f'"{a}" 의 도착 글자가 프로젝트 파일에 없어 도착했는지 알 수 없다')
        return f'"{a}" 에 있다'

    def pixels(self, pic):
        """화면을 찍어 pic 에 두고, 그 사진의 줄마다의 화소와 폭을 준다. 견준 사진과 남기는 사진이 같은 한 장이어야 한다."""
        self.ctl("io", "screenshot", *self.port(), pic)
        self.run("sips", "-s", "format", "bmp", pic, "--out", pic + ".bmp")
        b = open(pic + ".bmp", "rb").read()
        off, (w, h), bpp = struct.unpack("<I", b[10:14])[0], struct.unpack("<ii", b[18:26]), struct.unpack("<H", b[28:30])[0]
        row = (w * bpp // 8 + 3) // 4 * 4
        lines = [b[off + y * row:off + (y + 1) * row] for y in range(abs(h))]
        return (lines if h < 0 else lines[::-1]), bpp // 8

    def port(self):
        d = next((x for x in self.device("info", "displays").get("displays", []) if x.get("active")), None) if self.folding() else None
        return [f"--display={d['name']}"] if d else []

    def folding(self):
        if not hasattr(self, "_folding"):
            self._folding = "fold" in self.kind.lower() or "duo" in self.kind.lower()
        return self._folding

    def cmd_shot(self, a, o, w):
        """기대가 맞고, 덮은 것이 없고, 연속 두 장이 같을 때 찍는다. 사진과 이름 목록은 멈춘 같은 때의 것이다."""
        self.cmd_clear()
        if w:
            self.expect(w, "찍기 전에 기다린")
        elif "영상" in o:
            raise Usage("영상 화면은 기다릴 글자를 `→` 뒤에 적는다")
        end = time.time() + max(self.args.wait * 2, 1)
        base = os.path.join(self.args.out, a + self.args.tag(self))
        os.makedirs(self.args.out, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="sim-shot.") as d:
            last, pic = None, os.path.join(d, "shot.png")
            while True:
                rows, px = self.pixels(pic)
                now = self.read()
                same = last and still_frame(last[0], rows, px)
                if last and (not same if "영상" in o else same and now.key() == last[1].key()):
                    if not self.cover(now):
                        gone = [] if "영상" in o else [x[3] for x in w if not now.holds(x)]
                        if gone:
                            raise Wrong("찍는 사이에 기대가 사라졌다: " + ", ".join(gone))
                        break
                    self.cmd_clear()   # 앞에서 닫은 뒤에 새로 뜬 창이다
                    now = self.read()
                if last and time.time() > end:   # 느린 컴퓨터에서도 두 장은 견준 뒤에 포기한다
                    raise Stop("화면이 멈추지 않아 찍지 못했다" if "영상" not in o else "재생 화면이 움직이지 않는다")
                last = (rows, now)
            shutil.copyfile(pic, base + ".png")
        size = struct.unpack(">II", open(base + ".png", "rb").read(24)[16:24])
        with open(base + ".json", "w", encoding="utf-8") as f:
            json.dump({"screen": {"w": now.w, "h": now.h, "scale": round(size[0] / now.w, 2)}, "conditions": self.state(now), "asked": self.asked,
                       "items": [{k: i[k] for k in ("name", "type", "value", "box")} for i in now.items[1:] if i["name"] or i["value"]]}, f, ensure_ascii=False, indent=1)
        return f"{os.path.basename(base)}.png 와 이름 목록 ({self.facts(now)})"

    def state(self, s):
        fold = self.folded()
        return {"기기": self.kind, "OS": self.os, "빌드": (self.installed(self.app)[:8] if self.app else "") or "모름", "화면": f"{s.w:g}x{s.h:g}",
                "방향": "가로" if s.w > s.h else "세로", "접힘": {True: "접힘", False: "펼침", None: "해당 없음"}[fold],
                "밝기 모드": self.ctl("ui", "appearance", ok=False).stdout.strip() or "모름", "언어": self.tongue(s), "시각": datetime.datetime.now().strftime("%Y-%m-%d %H:%M")}

    def tongue(self, s):
        """앱을 켠 언어. 앱을 언어를 정해 켰으면 그 말이 프로세스의 인자에 있고, 아니면 기기의 첫 언어다."""
        m = re.search(r"-AppleLanguages \(([^)]+)\)", call(["ps", "-p", s.pid, "-o", "args="]).stdout) or re.search(
            r'"?([A-Za-z][\w-]+)', self.ctl("spawn", "defaults", "read", "-g", "AppleLanguages", ok=False).stdout)
        return m[1].strip() if m else "모름"

    def facts(self, s):
        return ", ".join(f"{k} {v}" for k, v in self.state(s).items() if v != "해당 없음")

    def cmd_rec(self, a, o, w):
        if a != "끝":
            path = os.path.join(self.args.out, a + self.args.tag(self) + ".mp4")
            if os.path.exists(path):
                raise Stop(f"{os.path.basename(path)} 이 이미 있다. 덮지 않는다")
            if self.rec:
                raise Usage("녹화가 이미 돌고 있다")
            os.makedirs(self.args.out, exist_ok=True)
            log = tempfile.TemporaryFile("w+")
            p = subprocess.Popen(["xcrun", "simctl", "io", self.udid, "recordVideo", "--codec=h264", *self.port(), path], stdout=log, stderr=log)
            self.rec = (p, path, None, log)
            end = time.time() + 20
            while time.time() < end:
                log.seek(0)
                if "Recording started" in log.read():
                    self.rec = (p, path, time.time(), log)
                    return "녹화가 시작됐다"
                if p.poll() is not None:
                    break
                time.sleep(0.1)
            self.stop_rec()
            raise Stop("녹화가 시작되지 않았다")
        if not self.rec:
            raise Usage("돌고 있는 녹화가 없다")
        path, began = self.rec[1], self.rec[2]
        took = time.time() - began
        self.stop_rec()
        got = seconds_of(path)
        if got is None:
            raise Stop("녹화 파일이 닫히지 않았다")
        if got < took - 2:
            raise Stop(f"녹화가 {got:.1f}초인데 동작은 {took:.1f}초다. 잘렸다")
        return f"{os.path.basename(path)} {got:.1f}초"

    def stop_rec(self):
        if self.rec:
            p, self.rec = self.rec[0], None
            if p.poll() is None:
                p.send_signal(2)
                try:
                    p.wait(30)
                except subprocess.TimeoutExpired:
                    p.kill()

    # 보기 ---------------------------------------------------------------------

    def cmd_check(self, a, o, w):
        w = list(w) or parse_want(a)
        self.expect(w, "본")
        self.dead()
        return ", ".join(x[3] for x in w)

    def cmd_log(self, a, o, w):
        """이 실행(목록이면 이 항목)이 시작된 뒤의, 이 앱의 로그만."""
        if not self.app:
            raise Usage("앱 이름을 모른다")
        exe = self.exe()
        r = self.ctl("spawn", "log", "show", "--style", "compact", "--start", self.since.strftime("%Y-%m-%d %H:%M:%S"), "--predicate", f'process == "{exe}"', timeout=60)
        os.makedirs(self.args.out, exist_ok=True)
        p = os.path.join(self.args.out, f"log{self.args.tag(self)}-{datetime.datetime.now():%H%M%S}.txt")
        with open(p, "w", encoding="utf-8") as f:
            f.write(r.stdout)
        self.dead()
        if a and a not in r.stdout:
            raise Wrong(f'로그에 "{a}" 이 없다({os.path.basename(p)})')
        return f"{os.path.basename(p)} {r.stdout.count(chr(10))}줄" + (f', "{a}" 이 찍혔다' if a else "")

    def exe(self):
        r = self.ctl("get_app_container", self.app, "app")
        return plist(r.stdout.strip()).get("CFBundleExecutable", "")

    # 한 걸음 --------------------------------------------------------------------

    def step(self, st):
        why = lint(st)
        if why:
            raise Usage(f"{st['line'][:60]} — {why}")
        if st["cmd"] not in ("ready", "open") and not self.udid:
            raise Stop(f'"{self.name}" 이라는 시뮬이 없다')
        if st["cmd"] != "ready" and self.udid:
            self.own()
        self.seen = []
        said = getattr(self, "cmd_" + st["cmd"])(st["arg"], st["opt"], st["want"])
        if any(x not in self.seen for x in st["want"]):   # 명령이 스스로 보지 않은 기대. 적힌 기대를 안 보고 넘어가지 않는다
            self.expect(st["want"], st["cmd"])
        return said

    def evidence(self, name):
        """실패한 때의 사진과 보이던 이름. 그것마저 못 얻으면 그렇다고 적는다."""
        os.makedirs(self.args.out, exist_ok=True)
        p = os.path.join(self.args.out, name + self.args.tag(self) + ".png")
        got = call(("xcrun", "simctl", "io", self.udid, "screenshot", p), 30).returncode == 0 if self.udid else False
        try:
            seen = [i["name"] for i in self.read().items[1:] if i["name"]] if self.udid else []
        except Stop:
            seen = []
        return (os.path.basename(p) if got else "사진 없음"), list(dict.fromkeys(seen))[:40]


COMMANDS = [k[4:] for k in dir(Sim) if k.startswith("cmd_")]


class Screen:
    def __init__(self, items, w, h, pid=""):
        self.items, self.w, self.h, self.app, self.pid = items, w, h, items[0]["name"], pid

    def shown(self, i, edge=0.0):
        x, y, w, h = i["box"]
        return w > 0 and h > 0 and 0 <= x + w / 2 <= self.w and self.h * edge <= y + h / 2 <= self.h * (1 - edge)

    def has(self, part):
        return next((i for i in self.items[1:] if part and part in i["name"] and self.shown(i)), None)

    def modal(self):
        return next((i for i in self.items if i["type"] in ("Sheet", "Alert") and i["name"] and self.shown(i)), None)

    def keyboard(self):
        """자판의 위 끝. 없으면 None. 스페이스는 이름이 빈칸이고 숫자 자판에는 없어서, 지우기 글쇠와 그 둘레의 한 글자 글쇠 여덟으로 알아본다."""
        keys = [i for i in self.items if i["type"] in ("Button", "Key")]
        for d in (i["box"][1] for i in keys if i["name"].lower() in ("삭제", "delete")):
            one = [i["box"][1] for i in keys if len(i["name"]) == 1 and -300 <= i["box"][1] - d <= 100]
            if len(one) >= 8:
                return min(one)
        return None

    def behind_keyboard(self, it):
        """자판에 가린 것도 이름 목록에는 나온다. 누르면 그 자리의 글쇠가 눌린다. 목록에서 자판은 앱의 항목보다 뒤에 온다."""
        top = self.keyboard()
        return bool(top) and center(it)[1] >= top and it is next(i for i in self.items if i is it or (len(i["name"]) == 1 and i["box"][1] == top))

    def under(self, x, y):
        """그 자리를 누르면 눌리는 것의 이름. 가장 작은 것, 그리고 그것을 감싼 누를 수 있는 것."""
        on = sorted((i for i in self.items[1:] if i["name"] and inside((x, y, 0, 0), i["box"])), key=lambda i: i["box"][2] * i["box"][3])
        return [i["name"] for n, i in enumerate(on) if not n or any(i["type"] in t for t in KINDS.values())]

    def key(self):
        return [(i["name"], i["value"], i["box"]) for i in self.items if i["type"] != "GenericElement"]

    def holds(self, w):
        k, name, val, _ = w
        seen = [i for i in self.items[1:] if self.shown(i)]
        if k == "보임":
            return any(name[1:].strip() in i["name"] for i in seen) if name.startswith("~") else any(name in (i["name"], i["value"]) for i in seen)
        if k == "안보임":  # 일부만 들어 있어도 보이는 것으로 친다. 틀리더라도 합격이 아니라 실패 쪽으로 틀린다
            n = name.lstrip("~").strip()
            return not any(n in i["name"] or n in i["value"] for i in seen)
        mine = [i for i in seen if i["name"] == name]
        if k == "값":
            return any(i["value"] == val for i in mine)
        return any((i["value"] in (ON if k == "켜짐" else OFF)) or (k == "켜짐" and i["selected"]) for i in mine)

    def near(self, w):
        n = w[1].lstrip("~").strip()
        c = [i for i in self.items[1:] if i["name"] and (n in i["name"] or i["name"] in n)]
        return f" (비슷한 것: {', '.join(dict.fromkeys(i['name'][:20] + (' = ' + i['value'][:12] if i['value'] else '') for i in c[:4]))})" if c else ""


def flatten(n, out):
    f = n.get("frame") or {}
    role = f"{n.get('type') or ''} {n.get('role_description') or ''}".lower()
    name = re.sub(r"[\u200e\u200f\u2060-\u2069]", "", n.get("AXLabel") or "")
    if not (n.get("type") == "Slider" and re.search(r"스크롤 막대|scroll bar", name)):
        out.append({"name": name.strip() if out else name, "type": n.get("type") or "", "value": re.sub(r"[\u200e\u200f\u2060-\u2069]", "", str(n.get("AXValue") or "")).strip(),
                    "box": [round(f.get(k) or 0, 2) for k in ("x", "y", "width", "height")], "enabled": n.get("enabled", True) is not False,
                    "secret": "secure" in role or "보안" in role, "selected": any("select" in str(t).lower() for t in n.get("traits") or [])})
    for c in n.get("children") or []:
        flatten(c, out)


def inside(a, b, slack=1.5):
    return a[0] >= b[0] - slack and a[1] >= b[1] - slack and a[0] + a[2] <= b[0] + b[2] + slack and a[1] + a[3] <= b[1] + b[3] + slack


def center(i):
    x, y, w, h = i["box"]
    if i["type"] in KINDS["스위치"] and w > 90:  # 줄 전체가 스위치로 잡히면 손잡이는 오른쪽 끝에 있다
        return x + w - 35, y + h / 2
    return x + w / 2, y + h / 2


def at(i):
    return "({:.0f}, {:.0f})".format(*center(i))


def kind_name(t):
    return next((k for k, v in KINDS.items() if t in v), t or "글자")


def split_steps(text):
    """`명령; 명령 → 기대; 기대; 명령` 을 명령마다 한 줄로. 기대로 시작하는 토막은 앞 명령에 붙인다."""
    out = []
    for part in [p.strip() for p in text.split(";") if p.strip()]:
        if out and part.split(" ")[0] in ("보임", "안보임", "켜짐", "꺼짐", "값"):
            out[-1] += "; " + part
        else:
            out.append(part)
    return out


def still_frame(a, b, px):
    """위 시계 줄(6.5%)을 뺀 나머지가 같은가. 커서만 한 폭(24화소)의 차이는 같은 것으로 본다."""
    if len(a) != len(b):
        return False
    lo, hi = 10 ** 9, -1
    for y in range(int(len(a) * 0.065), len(a)):
        if a[y] != b[y]:
            d = [i for i in range(0, len(a[y]), px) if a[y][i:i + px] != b[y][i:i + px]]
            lo, hi = min(lo, d[0] // px), max(hi, d[-1] // px)
            if hi - lo > 24:
                return False
    return True


def seconds_of(path):
    """mp4 의 길이(초). 닫히지 않은 파일이면 None."""
    try:
        b = open(path, "rb").read()
    except OSError:
        return None
    i = b.rfind(b"mvhd")
    if i < 0:
        return None
    scale, dur = struct.unpack(">IQ", b[i + 24:i + 36]) if b[i + 4] == 1 else struct.unpack(">II", b[i + 16:i + 24])
    return dur / scale if scale else None


def plist(app):
    try:
        with open(os.path.join(app, "Info.plist"), "rb") as f:
            return plistlib.load(f)
    except (OSError, plistlib.InvalidFileException) as e:
        raise Stop(f"앱 꾸러미를 읽지 못했다({type(e).__name__})")


def build_of(app):
    """(앱 이름, 꾸러미 전체의 해시). 그림이나 글만 고친 빌드도 다른 빌드다."""
    p = plist(app)
    h = hashlib.sha256()

    def lost(e):
        raise e
    try:
        for f in sorted(os.path.join(d, n) for d, _, ns in os.walk(app, onerror=lost, followlinks=True) for n in ns):
            h.update(os.path.relpath(f, app).encode() + b"\0")
            with open(f, "rb") as fh:
                for part in iter(lambda: fh.read(1 << 20), b""):
                    h.update(part)
    except OSError:
        raise Stop("앱 꾸러미를 읽지 못했다")
    return p.get("CFBundleIdentifier", ""), h.hexdigest()


def call(cmd, timeout=30):
    try:
        return subprocess.run([str(c) for c in cmd], capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        raise Stop(f"{os.path.basename(cmd[0])} 가 {timeout}초 안에 답하지 않았다")
    except OSError as e:
        raise Stop(f"{os.path.basename(cmd[0])} 를 부르지 못했다({type(e).__name__})")


def axe_path():
    p = os.environ.get("FZ_SIM_AXE") or shutil.which("axe")
    if not p or not os.path.exists(p):
        raise Stop("화면 조작 도구(axe)가 없다. 설치 방법은 docs/tools.md 에 있다. 깔지 않으면 연결된 다른 시뮬 도구나 직접 찍은 사진으로 한다")
    return p


def ocr_path():
    """글자 읽기 도구. 처음 쓸 때 한 번 컴파일해 둔다."""
    if os.environ.get("FZ_SIM_OCR"):
        return os.environ["FZ_SIM_OCR"]
    src = os.path.join(HERE, "ocr.swift")
    out = os.path.join(os.environ.get("FZ_RUN_STATE") or os.path.expanduser("~/.fz/runs"), "sim", "ocr-" + hashlib.sha256(open(src, "rb").read()).hexdigest()[:12])
    if not os.path.isfile(out):
        os.makedirs(os.path.dirname(out), exist_ok=True)
        tmp = f"{out}.{os.getpid()}-{threading.get_ident()}"   # 시뮬 둘을 함께 돌리면 두 스레드가 같은 때에 만든다
        r = call(("xcrun", "--sdk", "macosx", "swiftc", "-O", src, "-o", tmp), 180)
        if r.returncode:
            raise Stop("글자 읽기 도구를 만들지 못해 사진으로만 보이는 창은 볼 수 없다")
        os.replace(tmp, out)
    return out


def devices():
    r = call(("xcrun", "simctl", "list", "devices", "-j"))
    try:
        d = json.loads(r.stdout)["devices"]
    except (ValueError, KeyError):
        raise Stop("시뮬 목록을 읽지 못했다")
    out = []
    for rt, ds in d.items():
        for x in ds:
            if x.get("isAvailable", True):
                out.append({"name": x["name"], "udid": x["udid"], "booted": x.get("state") == "Booted", "os": rt.rsplit(".", 1)[-1].partition("-")[2].replace("-", "."),
                            "type": x.get("deviceTypeIdentifier", "").rsplit(".", 1)[-1].replace("-", " ")})
    return out


def find_device(name):
    c = [d for d in devices() if name in (d["name"], d["udid"])]
    if len(c) > 1:
        raise Stop(f'"{name}" 이라는 시뮬이 {len(c)}대다. 이름을 다르게 하거나 식별자를 준다')
    return c[0] if c else None


# ── 돌리기 ──────────────────────────────────────────────────────────────────

def each(sims, fn):
    """시뮬마다 함께 돌리고 결과를 따로 준다. 한쪽이 실패해도 다른 쪽 결과를 버리지 않는다."""
    with ThreadPoolExecutor(max(len(sims), 1)) as ex:
        return list(ex.map(fn, sims))


def worst(codes):
    return next((c for c in (3, 1, 2) if c in codes), 0)


def play(sims, steps):
    """명령을 차례로. 걸음마다 모든 시뮬을 맞춰 보내고, 실패한 시뮬은 거기서 멈춘다."""
    code = {s.name: 0 for s in sims}
    for n, st in enumerate(steps, 1):
        live = [s for s in sims if code[s.name] == 0]

        def one(s):
            t = time.time()
            try:
                return s, 0, s.step(st), time.time() - t, None
            except (Wrong, Stop, Usage) as e:
                return s, e.code, str(e), time.time() - t, None if e.code == 3 else s.evidence(f"fail-{n}-{st['cmd']}")
        for s, c, msg, sec, ev in each(live, one):
            code[s.name] = c
            print(f"[{s.name}] {('확인', '다름', '못 감', '틀림')[c]} {st['line']} — {msg} ({sec:.1f}초)")
            if ev:
                print(f"    사진 {ev[0]} · 보이던 이름: {', '.join(ev[1]) or '없음'}")
    for s in sims:
        if s.rec:
            s.stop_rec()
            print(f"[{s.name}] 녹화를 닫지 않아 멈췄다")
        if s.undo:
            print(f"[{s.name}] 바꾼 설정이 그대로 있다: {', '.join(dict.fromkeys(n for n, _ in s.undo))}. 다 봤으면 원래 값으로 set 한다")
    return worst(code.values())


def main(argv):
    p = argparse.ArgumentParser(add_help=False)
    p.add_argument("--on", action="append", default=[])
    p.add_argument("--project")
    p.add_argument("--out", default=os.path.join(tempfile.gettempdir(), "fz-sim-out"))   # 부른 폴더가 저장소일 수 있다
    p.add_argument("--approved", action="append", default=[])
    p.add_argument("--build", action="append", default=[])
    p.add_argument("--wait", type=float, default=5)
    p.add_argument("-h", "--help", action="store_true")
    p.add_argument("steps", nargs="*")
    try:
        a = p.parse_args(argv)
    except SystemExit:
        return 3
    if a.help or not a.steps:
        print(__doc__)
        return 0 if a.help else 3
    data = pf.load(a.project or os.environ.get("FZ_PROJECT_FILE"))
    names = a.on or pf.words(pf.pairs(data, "시뮬레이터").get("시뮬"))[:1]
    if not 1 <= len(names) <= 2:
        raise Usage("--on 으로 시뮬을 하나나 둘 고른다. 켜져 있는 것: " + (", ".join(d["name"] for d in devices() if d["booted"]) or "없음"))
    a.tag = lambda s: "" if len(names) == 1 else f"-{names.index(s.name) + 1}"
    if a.steps[0] == "do":
        if len(a.steps) != 2:
            raise Usage("do 다음에 목록 파일 하나를 적는다")
        sys.modules["sim"] = sys.modules[__name__]  # 목록 쪽이 같은 예외 종류를 쓰게 한다
        import sim_list
        return sim_list.run(a, data, names)
    steps = [parse(x) for x in a.steps]
    bad = [f"{s['line'][:60]} — {lint(s)}" for s in steps if lint(s)]
    if bad:
        raise Usage("\n  ".join(bad))
    axe_path()
    return play([Sim(n, a, data) for n in names], steps)


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except (Usage, Stop, Wrong) as e:
        print(e)
        sys.exit(e.code)
    except pf.BadFile as e:
        print(f"프로젝트 파일을 읽지 못했다 — {e}")
        sys.exit(3)
