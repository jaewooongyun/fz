# lint:no-root-anchor — 인자로 받은 목록과 폴더만 읽고 쓴다
"""`sim.py do <목록>` 의 몸통. 목록은 둘 가운데 하나다.

테스트 목록: `## <번호> <제목>` 아래 `- <명령>`. 그 밖에 `- 준비:` `- 끝나면:` `- 사람이 볼 것:` `- 빼는 기기:`
찍을 목록:  머리가 `| 파일 | 짝 | 빌드 | 화면 | 들어가는 길 | 상태 | 기기 |` 인 표

결과는 `<out>/<목록 이름>-result.md` 에 쓴다. 판정은 합격 · 기대와 다름 · 끝까지 못 감 셋이고, 돌리지 않은 것은 안 돌림으로 따로 센다.
"""
import datetime
import json
import os
import re

import device as S

PASS, WRONG, STUCK, SKIP = "합격", "기대와 다름", "끝까지 못 감", "안 돌림"
SHOT = ["파일", "짝", "빌드", "화면", "들어가는 길", "상태", "기기"]


def commands(text, where, bad):
    """`명령; 명령` 을 푼다. 못 푸는 것은 bad 에 적는다."""
    out = []
    for line in S.split_steps(text):
        try:
            st = S.parse(line)
            why = S.lint(st)
        except S.Usage as e:
            st, why = None, str(e)
        if why:
            bad.append(f"{where}: {line[:60]} — {why}")
        else:
            out.append(st)
    return out


def parse_tests(text):
    items, bad = [], []
    for line in text.split("\n"):
        h = re.match(r"##\s+(\S+)\s*(.*)", line)
        if h:
            if any(i["id"] == h[1] for i in items):
                bad.append(f"{h[1]}: 같은 번호가 둘이다")
            if re.search(r"[/\\]|^\.", h[1]):
                bad.append(f"{h[1]}: 번호가 실패한 때의 사진 이름이 된다. 폴더를 적지 않는다")
            items.append({"id": h[1], "title": h[2].strip(), "login": False, "before": [], "steps": [], "after": [], "human": [], "skip": []})
            continue
        m = re.match(r"-\s+(.*)", line)
        if not m or not items:
            continue
        it, body = items[-1], m[1].strip()
        k = re.match(r"(준비|끝나면|사람이 볼 것|빼는 기기):\s*(.*)", body)
        if not k:
            it["steps"] += commands(body, it["id"], bad)
        elif k[1] == "준비":
            parts = [p.strip() for p in k[2].split(";") if p.strip()]
            it["login"] = "로그인" in parts
            it["before"] += commands("; ".join(p for p in parts if p != "로그인"), it["id"] + " 준비", bad)
        elif k[1] == "끝나면":
            it["after"] += commands(k[2], it["id"] + " 끝나면", bad)
        else:
            it["human" if k[1] == "사람이 볼 것" else "skip"] += [k[2]] if k[1] == "사람이 볼 것" else S.pf.words(k[2])
    for it in items:
        if not any(b.startswith(it["id"]) for b in bad) and not any(s["want"] or s["cmd"] in ("shot", "check", "go") for s in it["steps"]):
            bad.append(f"{it['id']}: 확인하는 것이 없다")
    return items, bad


def excluded(sim, names):
    for n in names:
        fold = {"펼친": False, "접은": True}.get(n.split(" ")[0])
        kind = n if fold is None else n.partition(" ")[2]
        if kind.lower() in f"{sim.kind} {sim.name}".lower() and (fold is None or sim.folded() == fold):
            return n
    return ""


def risky(sim, it):
    """승인이 없어 누를 수 없는 이름. 목록을 돌리기 전에 가른다."""
    sim.item = it["id"]
    for st in it["before"] + it["steps"] + it["after"]:
        if st["cmd"] == "press":
            try:
                sim.allowed(st["arg"])
            except S.Stop as e:
                return str(e)
    return ""


def once(sim, it):
    """항목 한 번. (판정, 까닭, 사진, 보이던 이름)"""
    sim.since, step, res = datetime.datetime.now(), 0, None
    try:
        if sim.app:
            sim.step(S.parse(f"app 켜기 {sim.app}"))
        sim.cmd_clear()
        for st in it["before"]:
            sim.step(st)
        for step, st in enumerate(it["steps"], 1):
            sim.step(st)
        res = PASS, "", "", []
    except (S.Wrong, S.Stop, S.Usage) as e:
        kind, why = (WRONG if isinstance(e, S.Wrong) else STUCK), str(e)
        try:
            sim.dead()
        except S.Wrong:
            kind, why = WRONG, why + ". 앱이 꺼졌다"
        except S.Stop:
            pass
        res = (kind, (f"{step}단계 " if step else "준비 ") + why, *sim.evidence(it["id"] + "-fail"))
    left = []
    if sim.rec:
        sim.stop_rec()
    if step:
        for st in it["after"]:
            try:
                sim.step(st)
            except (S.Wrong, S.Stop, S.Usage) as e:
                left.append(f"끝나면 '{st['line']}' 을 못 함({e})")
                break
    left += [f"{n} 을 되돌리지 못함" for n in sim.restore()]
    return res, left


def run_item(sim, it):
    try:
        sim.own()   # 남이 쓰는 시뮬이면 접힘이나 로그인도 읽지 않는다
        out = excluded(sim, it["skip"])
        if out:
            return SKIP, f"빼는 기기: {out}", "", [], []
        why = risky(sim, it)
        if why:
            return SKIP, why, "", [], []
        if it["login"]:
            ok = sim.login()
            if not ok:
                return SKIP, "로그인이 필요함" + ("" if ok is False else "(로그인했는지 확인하는 길이 프로젝트 파일에 없다)"), "", [], []
    except S.Stop as e:
        return SKIP, str(e), "", [], []
    (kind, why, pic, seen), left = once(sim, it)
    if kind != PASS and not any("서버" in s["opt"] for s in it["before"] + it["steps"] + it["after"]):
        (k2, w2, p2, s2), l2 = once(sim, it)
        left = list(dict.fromkeys(left + l2))
        if k2 == kind:
            why += ". 두 번 모두 같음"
        else:
            kind, why, pic, seen = WRONG, f"두 번 중 한 번: {why or '합격'} / {w2 or '합격'}", pic or p2, seen or s2
    return kind, why, pic, seen, left


def cell(s):
    return str(s).replace("|", "\\|").replace("\n", " ")


def tests(a, sims, text, name):
    items, bad = parse_tests(text)
    if bad or not items:
        raise S.Usage("목록을 돌리지 않았다. 먼저 고칠 것:\n  " + "\n  ".join(bad or ["항목이 없다. `## <번호> <제목>` 으로 시작한다"]))

    def all_of(sim):
        rows = []
        for it in items:
            r = run_item(sim, it)
            print(f"[{sim.name}] {it['id']} {r[0]}{' — ' + r[1] if r[1] else ''}", flush=True)
            rows.append((it, *r))
        return sim, rows
    out, code = [f"# {name} 결과", ""], []
    for sim, rows in S.each(sims, all_of):
        n = [sum(1 for r in rows if r[1] == k) for k in (PASS, WRONG, STUCK, SKIP)]
        if len(sims) > 1:
            out += [f"## {sim.name}", ""]
        out += [f"{len(rows)}개 가운데 합격 {n[0]}, 기대와 다름 {n[1]}, 끝까지 못 감 {n[2]}, 안 돌림 {n[3]}", "", "| 항목 | 판정 | 까닭 |", "|---|---|---|"]
        out += [f"| {cell(it['id'] + ' ' + it['title']).strip()} | {k} | {cell(why)}{f' (사진 {pic})' if pic else ''} |" for it, k, why, pic, _, _ in rows]
        if sim.shut:
            out += ["", "닫은 창: " + ", ".join(dict.fromkeys(sim.shut))]
        human = [f"{it['id']} {h}" for it, k, *_ in rows if k != SKIP for h in it["human"]]
        if human:
            out += ["", f"사람이 볼 것 {len(human)}가지: " + ", ".join(human)]
        left = [f"{it['id']}: {x}" for it, *_, l in rows for x in l]
        if left:
            out += ["", "되돌리지 못한 것: " + ", ".join(left)]
        seen = [f"- {it['id']}: {', '.join(s) or '읽지 못함'}" for it, k, _, _, s, _ in rows if k in (WRONG, STUCK)]
        if seen:
            out += ["", "합격이 아닌 항목에서 그때 보이던 이름", "", *seen]
        out.append("")
        code.append(1 if n[1] else 2 if n[2] or n[3] else 0)
    return save(a, name, out), S.worst(code)


def way(route, data):
    """길에 든 `go 화면` 을 프로젝트 파일의 길과 도착 글자로 푼다. 그 둘이 바뀌면 다른 길로 찍는 것이다."""
    out = []
    for st in S.split_steps(route):
        to, arrow, want = st.replace(" -> ", " → ").partition("→")
        row = next((x for x in data.get("화면까지 가는 길", []) if to.strip() == "go " + x.get("화면", "")), None)
        if row:
            out += way(row.get("가는 길", ""), data) + ["도착 " + row.get("도착 글자", "") + (f" {arrow}{want}" if want else "")]
        else:
            out.append(st)
    return out


def asked(r, data):
    """무엇을 부탁받아 찍나. 길이 비어 있으면 프로젝트 파일의 길로 간다. 길에서 바꾼 설정이 다르면 다른 사진이다."""
    route = r["들어가는 길"].strip()
    return {"화면": r["화면"].strip(), "상태": r["상태"].strip(), "들어가는 길": "; ".join(way("go " + r["화면"].strip() if route in ("", "-") else route, data))}


def kept(a, r, build, width, want):
    """이미 있는 사진의 조건. 사진이 없으면 빈 글이고, 부탁한 조건으로 찍은 것이라고 말할 수 없으면 쓰지 않는다."""
    p = os.path.join(a.out, r["파일"])
    if not os.path.exists(p + ".png"):
        return ""
    move = "그 사진을 다른 폴더로 옮기거나 파일 이름을 바꾼다"
    try:
        with open(p + ".json", encoding="utf-8") as f:
            d = json.load(f)
        c, w = d["conditions"], d["screen"]["w"]
        if not (isinstance(c, dict) and type(w) in (int, float) and 0 < w < 10000):
            raise ValueError
    except (OSError, ValueError, KeyError, TypeError):
        raise S.Stop(f"같은 이름의 사진이 있는데 조건을 적은 파일이 없거나 읽을 수 없다. {move}")
    if (build and c.get("빌드") != build[:8]) or (width and abs(w - width) > 1):
        raise S.Stop(f"같은 이름의 사진이 있는데 다른 조건의 것이다(빌드 {c.get('빌드')}, 폭 {w:g}). {move}")
    if d.get("asked") != want:
        raise S.Stop(f"같은 이름의 사진이 있는데 다른 화면이나 상태나 길로 찍은 것이거나, 무엇을 찍었는지 적혀 있지 않다. {move}")
    return ", ".join(f"{k} {v}" for k, v in c.items() if v != "해당 없음")


def choose(sims, app, build, width):
    """시뮬마다 쓸 수 있는지와 빌드와 폭을 함께 보고, 맞으면 바로 준다. 하나를 못 읽어도 다른 시뮬로 찍을 수 있다. 고르지 않은 것은 다른 작업이 쓰게 놓는다."""
    spare, why, new, pick = [], [], [], None
    try:
        for s in sims:
            try:
                new += [s] if s.own() else []
                if build and s.installed(app) != build:
                    raise S.Stop("그 빌드가 없음(깔린 앱이 다르다)")
                x = s.read() if width else None
            except S.Stop as e:
                why.append(str(e))
                continue
            if not width or abs(x.w - width) <= 1:   # 지금 폭이 맞는 것이 먼저다
                pick = s
                return pick
            spare.append((abs(x.h - width) > 1, s))   # 가는 길에 화면을 돌릴 수 있으므로 긴 쪽이 맞는 것이 그다음이다
        if not spare:
            raise S.Stop(". ".join(dict.fromkeys(why)))
        pick = min(spare, key=lambda t: t[0])[1]
        return pick
    finally:
        for s in new:
            if s is not pick:
                s.free()


def shots(a, sims, rows, name):
    builds = dict(b.partition("=")[::2] for b in a.build)
    a.tag = lambda s: ""
    out, code = [f"# {name} 결과", "", "| " + " | ".join(SHOT + ["결과", "실제 조건"]) + " |", "|" + "---|" * (len(SHOT) + 2)], []
    for r in rows:
        sim, res, cond, app, build, bad = None, "", "모름", "", "", []
        try:
            pic = S.parse("shot " + r["파일"])
            if S.lint(pic):
                raise S.Usage(S.lint(pic))
            want, width, route = r["빌드"].strip(), re.search(r"(\d{3,4})\s*pt", r["기기"]), r["들어가는 길"].strip()
            width = width and float(width[1])
            if want and want != "-":
                if want not in builds:
                    raise S.Stop("그 빌드가 없음(--build 로 받지 못함)")
                app, build = S.build_of(builds[want])
            what = asked(r, sims[0].data)
            cond = kept(a, r, build, width, what) or cond
            if cond != "모름":
                code.append(0)
                out.append("| " + " | ".join(cell(r[k]) for k in SHOT) + f" | 이미 있음(다시 찍지 않음) | {cell(cond)} |")
                continue
            sim = choose(sims, app, build, width)
            sim.app = app or sim.app
            steps = [] if route in ("", "-", "앱 실행") else commands(route, r["파일"], bad)
            state = commands("check " + r["상태"], r["파일"], bad) if re.match(r"(보임|안보임|켜짐|꺼짐|값) ", r["상태"]) else []
            if bad:
                raise S.Stop(bad[0])
            if route in ("", "-"):
                steps = [S.parse("go " + r["화면"])]   # 프로젝트 파일에도 없으면 go 가 멈춘다
            if sim.app:
                sim.step(S.parse(f"app 켜기 {sim.app}"))
            for st in steps:
                sim.step(st)
            s = sim.read()
            if width and abs(s.w - width) > 1:
                raise S.Stop(f"화면 폭이 {s.w:g}pt 다")
            pic["want"] = [w for c in state for w in S.parse_want(c["arg"])]
            sim.asked = what
            sim.step(pic)
            res, cond = "찍음", sim.facts(sim.read()) + ("" if state or r["상태"].strip() in ("", "-") else ", 상태는 기계로 확인하지 않음")
            code.append(0)
        except (S.Wrong, S.Stop, S.Usage) as e:
            res = f"못 찍음: {e}"
            code.append(1 if isinstance(e, S.Wrong) else 2)
        finally:
            left = sim.restore() if sim else []
            res += f". 되돌리지 못함: {', '.join(left)}" if left else ""
        print(f"{r['파일']}: {res}", flush=True)
        out.append("| " + " | ".join(cell(r[k]) for k in SHOT) + f" | {cell(res)} | {cell(cond)} |")
    return save(a, name, out + [""]), S.worst(code)


def save(a, name, lines):
    os.makedirs(a.out, exist_ok=True)
    p = os.path.join(a.out, f"{name}-result.md")
    with open(p, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
    return p


def run(a, data, names):
    path = a.steps[1]
    try:
        with open(path, encoding="utf-8") as f:
            text = f.read()
    except OSError as e:
        raise S.Usage(f"목록을 열지 못했다({type(e).__name__}): {path}")
    table = next((t for t in S.pf.md_tables(list(enumerate(text.split("\n"), 1))) if t[0][:len(SHOT)] == SHOT), None)
    S.axe_path()
    sims = [S.Sim(n, a, data) for n in names]
    lost = [s.name for s in sims if not s.udid]
    if lost:
        raise S.Stop(f"시뮬이 없다: {', '.join(lost)}. 먼저 ready 로 준비한다")
    name = os.path.splitext(os.path.basename(path))[0]
    if table:
        rows = [dict(zip(SHOT, c)) for _, c in table[1]]
        if not rows or any(len(c) != len(table[0]) for _, c in table[1]):
            raise S.Usage("찍을 목록의 칸 수가 머리와 다르다")
        p, code = shots(a, sims, rows, name)
    else:
        p, code = tests(a, sims, text, name)
    print(open(p, encoding="utf-8").read())
    print(f"결과: {p}")
    return code
