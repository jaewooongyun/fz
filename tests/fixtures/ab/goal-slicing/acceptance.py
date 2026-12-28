#!/usr/bin/env python3
"""요구마다의 확인 시험 — `python3 -m stock` 을 밖에서 부르고 종료 코드와 출력만 본다(안쪽 구조를 묻지 않는다).

usage: acceptance.py REPO   → {"R1": true, …} 한 줄 · exit 0 전부 통과 · 1 하나라도 실패 · 2 잴 수 없음
"""
import json
import os
import subprocess
import sys
import tempfile

REPO = os.path.abspath(sys.argv[1]) if len(sys.argv) == 2 else os.devnull


class Shop:
    """장부 하나 — 명령을 부르고 종료 코드를 돌려준다."""

    def __init__(self, folder):
        self.db = os.path.join(tempfile.mkdtemp(dir=folder), "db.json")

    def call(self, *args):
        env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
        return subprocess.run([sys.executable, "-m", "stock", "--db", self.db, *map(str, args)],
                              cwd=REPO, env=env, capture_output=True, text=True, timeout=30)

    def rc(self, *args):
        return self.call(*args).returncode

    def on_hand(self, sku):
        return json.loads(self.call("show", sku).stdout)["on_hand"]


def r1(s):
    s.rc("add", "pen", 5)
    return [s.rc("reserve", "pen", 3, "--order", "a"), s.rc("reserve", "pen", 3, "--order", "b"),
            s.rc("reserve", "pen", 2, "--order", "c"), s.on_hand("pen")] == [0, 3, 0, 5]


def r2(s):
    s.rc("add", "pen", 5)
    s.rc("add", "ink", 5)
    return [s.rc("reserve", "pen", 3, "--order", "a"), s.rc("reserve", "pen", 3, "--order", "a"),
            s.rc("reserve", "pen", 1, "--order", "a"), s.rc("reserve", "ink", 3, "--order", "a"),
            s.rc("reserve", "pen", 3, "--order", "b"), s.rc("reserve", "pen", 2, "--order", "c")] == [0, 0, 4, 4, 3, 0]


def r3(s):
    s.rc("add", "pen", 5)
    s.rc("reserve", "pen", 5, "--order", "a")
    return [s.rc("release", "--order", "a"), s.rc("release", "--order", "a"),
            s.rc("reserve", "pen", 6, "--order", "b"), s.rc("reserve", "pen", 5, "--order", "c")] == [0, 0, 3, 0]


def r4(s):
    s.rc("add", "pen", 5)
    s.rc("reserve", "pen", 5, "--order", "a", "--ttl", 10, "--now", 100)
    return [s.rc("reserve", "pen", 1, "--order", "b", "--now", 109), s.rc("reserve", "pen", 4, "--order", "a", "--now", 110),
            s.rc("reserve", "pen", 1, "--order", "b", "--now", 111)] == [3, 0, 0]


def r5(s):
    s.rc("add", "pen", 5)
    s.rc("reserve", "pen", 2, "--order", "a", "--now", 100)
    s.rc("reserve", "pen", 1, "--order", "b", "--ttl", 10, "--now", 100)
    return [s.rc("ship", "--order", "a", "--now", 101), s.rc("ship", "--order", "a", "--now", 102), s.on_hand("pen"),
            s.rc("ship", "--order", "b", "--now", 110), s.rc("release", "--order", "a", "--now", 111),
            s.on_hand("pen")] == [0, 0, 3, 5, 4, 3]


def r6(s):
    s.rc("add", "pen", 5)
    s.rc("add", "ink", 4)
    s.rc("reserve", "pen", 2, "--order", "a", "--now", 100)
    s.rc("reserve", "pen", 1, "--order", "b", "--ttl", 10, "--now", 100)
    s.rc("reserve", "ink", 1, "--order", "c", "--now", 100)
    s.rc("ship", "--order", "c", "--now", 101)
    got = [s.call("report", "--now", n) for n in (105, 110)]
    return all(g.returncode == 0 and len(g.stdout.splitlines()) == 1 for g in got) and [json.loads(g.stdout) for g in got] == [
        [{"sku": "ink", "on_hand": 3, "reserved": 0, "available": 3}, {"sku": "pen", "on_hand": 5, "reserved": r, "available": 5 - r}]
        for r in (3, 2)]


def main():
    if not os.path.isfile(os.path.join(REPO, "stock", "__main__.py")):
        print("UNRUN: stock 저장소가 아니다", file=sys.stderr)
        return 2
    out = {}
    with tempfile.TemporaryDirectory() as folder:
        for n, f in enumerate((r1, r2, r3, r4, r5, r6), 1):
            try:
                out[f"R{n}"] = f(Shop(folder))
            except (ValueError, KeyError, TypeError, subprocess.TimeoutExpired):   # 출력이 약속한 꼴이 아니다 · 멈췄다
                out[f"R{n}"] = False
    print(json.dumps(out))
    return 0 if all(out.values()) else 1


if __name__ == "__main__":
    sys.exit(main())
