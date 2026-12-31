#!/usr/bin/env python3
# lint:no-root-anchor — 인자로 받은 파일과 폴더만 읽고 쓴다
"""시뮬레이터를 늘 같은 방식으로 조작하고, 한 일이 화면에 나타났는지 확인한다.

  sim.py [--on 시뮬]… [--project 파일] [--out 폴더] [--approved 항목]… [--build 이름=앱]… [--wait 초] '<명령>' ['<명령>' …]
  sim.py [같은 옵션] do <목록 파일>
  sim.py [--project 파일] sims      켜져 있는 시뮬의 이름, 기기, OS. 시뮬에는 아무것도 하지 않는다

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
  영상 화면의 단추는 저절로 숨으므로, 숨었으면 찍기 전에 본 것으로 친다. 남아 있는 단추의 켜짐, 꺼짐, 값과 단추가 아닌 글자는 찍는 순간에도 맞아야 저장한다
기대:  보임 X · 안보임 X · 켜짐 X · 꺼짐 X · 값 X = v   (X 는 이름 그대로. `보임 ~X` 는 일부만 맞아도 된다)

종료 코드: 0 확인함 · 1 기대와 다름 · 2 끝까지 못 감 · 3 쓰는 법이 틀림
"""
import argparse
import os
import sys
import tempfile
import time

import sim_list
from device import Sim, Stop, Usage, Wrong, axe_path, devices, each, lint, parse, pf, worst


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
            if ev and ev[0]:   # 거절당한 시뮬은 찍지 않는다
                print(f"    사진 {ev[0]} · 보이던 이름: {', '.join(ev[1]) or '없음'}")
    for s in sims:
        if s.rec:
            s.stop_rec()
            print(f"[{s.name}] 녹화를 닫지 않아 멈췄다")
        if s.undo:
            print(f"[{s.name}] 바꾼 설정이 그대로 있다: {', '.join(dict.fromkeys(n for n, _ in s.undo))}. 다 봤으면 원래 값으로 set 한다")
    return worst(code.values())


def booted(data):
    """켜진 시뮬. 이름이 겹치거나 프로젝트 파일이 식별자로 적은 시뮬에는 식별자도 붙인다."""
    said = " ".join(pf.pairs(data, "시뮬레이터").values())
    ds = [d for d in devices() if d["platform"] == "iOS"]
    twins = [d["name"] for d in ds]
    return [f"{d['name']} ({d['type']}, iOS {d['os']}{'' if d['booted'] else ', 켜지거나 꺼지는 중'}{', 식별자 ' + d['udid'] if twins.count(d['name']) > 1 or d['udid'] in said else ''})" for d in ds if not d["off"]]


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
    if a.steps == ["sims"]:
        print("\n".join(booted(data)) or "켜져 있는 시뮬이 없다")
        return 0
    names = a.on or pf.words(pf.pairs(data, "시뮬레이터").get("시뮬"))[:1]
    if not 1 <= len(names) <= 2:
        raise Usage("--on 으로 시뮬을 하나나 둘 고른다. 켜져 있는 것: " + (", ".join(booted(data)) or "없음"))
    a.tag = lambda s: "" if len(names) == 1 else f"-{names.index(s.name) + 1}"
    if a.steps[0] == "do":
        if len(a.steps) != 2:
            raise Usage("do 다음에 목록 파일 하나를 적는다")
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
