#!/usr/bin/env python3
"""주간 글의 셈과 거르기. 글로 묶고 쓰는 일은 하지 않는다.

  weekly.py pick <일 목록 JSON> --since 날 --until 날 [--project 파일]     글에 넣을 일 · 뺀 일과 까닭 · 확인할 것
  weekly.py learned <지난 초안> <올린 글>                                  지난번에 지운 꼴과 손으로 더한 줄
  weekly.py folders <작업 폴더들의 부모> --since 날 --until 날 [--project 파일] [--told 말]…   티켓에 없는 일의 후보

일 하나: {"name", "ticket", "ticket_state", "ticket_moved", "last": 끝남|예정|하는 중|모름|없음, "local": 커밋하지 않은 변경이 있으면 true,
          "prs": [{"repo", "number", "merged_at", "created_at", "pushed_at"}]}
`last` 는 지난 글에 그 일이 어떤 단계로 적혔나다. 날짜는 모두 한국 시간의 날이고 두 끝을 포함한다.
종료 코드: 0 · 2 읽지 못함 · 3 쓰는 법이 틀림
"""
import argparse
import datetime
import json
import os
import re
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "scripts"))
import project_file as pf  # noqa: E402

KST = datetime.timezone(datetime.timedelta(hours=9))
TICKET = re.compile(r"[A-Z]{2,6}-\d{2,5}(?!\d)")   # 뒤에 숫자가 더 오면 티켓이 아니라 NOTASK-20300104 같은 날짜 폴더다
DROPPED = (("상태", r"머지\s?(?:완료|예정|됨)|리뷰\s?중|진행\s?중|하는 중|완료\)|QA\s?중"), ("건수", r"\d+\s?(?:건|개|곳|가지)"), ("다음 줄", r"^\s*[-*]?\s*다음\s*[:：]"),
           ("티켓 번호", TICKET.pattern), ("PR 번호", r"PR\s?#?\d+|#\d{2,}"), ("링크", r"https?://"))


class Bad(Exception):
    pass


def day(s):
    """시각이나 날짜를 한국 시간의 날로. 비었으면 None."""
    if not s:
        return None
    try:
        t = datetime.datetime.fromisoformat(str(s).replace("Z", "+00:00"))
    except ValueError:
        raise Bad(f"날짜를 읽지 못했다: {s}")
    return (t.astimezone(KST) if t.tzinfo else t).date()


def state(prs, until):
    """근거 표에 적는 상태. PR 이 있으면 PR 을 믿는다. 기간 뒤에 머지된 것은 아직 열린 것으로 본다."""
    done = [bool(p.get("merged_at")) and day(p["merged_at"]) <= until for p in prs]
    if not prs:
        return "하는 중"
    if all(done):
        return "끝남"
    return "하는 중" if any(done) else "리뷰 중"


def pick(rows, since, until, repos):
    use, drop, check = [], [], []

    def within(s):
        d = day(s)
        return d is not None and since <= d <= until
    for r in rows:
        mine = [p for p in r.get("prs", []) if not repos or p["repo"] in repos]
        news = [p for p in mine if within(p.get("merged_at")) or ((not p.get("merged_at") or day(p["merged_at"]) > until) and (within(p.get("created_at")) or within(p.get("pushed_at"))))]
        blind = [p.get("number") for p in mine if not (p.get("merged_at") or p.get("created_at") or p.get("pushed_at"))]
        old = [p for p in mine if p.get("merged_at") and day(p["merged_at"]) < since]
        why = ""
        if not news and not r.get("local"):
            why = ("다른 저장소의 PR 뿐이다" if r.get("prs") and not mine else "열린 PR 에 날짜가 없어 가를 수 없다" if blind else "이 기간 앞에 끝난 PR 이다" if old else
                   "티켓의 상태만 바뀌었다" if within(r.get("ticket_moved")) else "이 기간에 한 일이 보이지 않는다")
        elif r.get("last") == "끝남" and not news:
            why = "지난 글에 끝난 일로 있다"
        if why:
            drop.append({"name": r["name"], "why": why})
            if r.get("local"):
                check.append(f"{r['name']}: {why}. 그런데 커밋하지 않은 변경이 있다. 이어서 하는 일이면 넣는다")
            if blind:
                check.append(f"{r['name']}: 열린 PR {blind} 의 만든 날이나 올린 날을 받아 다시 고른다")
            continue
        st = "하는 중" if r.get("local") and not news else state(mine, until)   # 앞서 끝난 PR 뒤에 새로 하고 있는 일이다
        use.append({"name": r["name"], "ticket": r.get("ticket"), "state": st, "prs": [p.get("number") for p in news]})
        if r.get("last") == "모름":
            check.append(f"{r['name']}: 지난 글에서 어디까지 했는지 알 수 없다")
        if r.get("last") == "끝남":
            check.append(f"{r['name']}: 지난 글에는 끝난 일인데 그 뒤에 새 PR 이 있다")
        if r.get("local") and st == "끝남":
            check.append(f"{r['name']}: PR 은 끝났는데 커밋하지 않은 변경이 있다. 이어서 하는 일이면 하는 중으로 적는다")
        done = re.search(r"완료|종료|done|closed|resolved", r.get("ticket_state") or "", re.I)
        if mine and r.get("ticket_state") and bool(done) != (st == "끝남"):
            check.append(f"{r['name']}: {'PR 은' if news else '커밋하지 않은 변경이 있어'} {st} 인데 티켓은 {r['ticket_state']} 이다")
    return {"since": str(since), "until": str(until), "use": use, "drop": drop, "check": check}


def lines(text):
    return [x.strip() for x in text.split("\n") if x.strip() and not x.lstrip().startswith(("#", "```", "────"))]


def core(s):
    """견줄 때 꾸밈을 뺀 줄."""
    for _, p in DROPPED:
        s = re.sub(p, "", s, flags=re.M)
    return re.sub(r"[\s\-*()\[\],.·:]", "", s)


def learned(draft, posted):
    a, b = lines(draft), lines(posted)
    kinds = [k for k, p in DROPPED if re.search(p, "\n".join(a), re.M) and not re.search(p, "\n".join(b), re.M)]
    A, B = {core(x) for x in a}, {core(x) for x in b}
    return {"dropped_kinds": kinds, "removed": [x for x in a if core(x) and core(x) not in B], "added": [x for x in b if core(x) and core(x) not in A], "kept": sum(core(x) in A for x in b)}


def folders(root, since, until, skip, told):
    """이번 주에 바뀐 작업 폴더 가운데 티켓이 없는 것. 나중에 바뀐 것부터 보인다."""
    out, dropped, seen = [], {"뺄 폴더": 0, "티켓이 있음": 0, "이미 말씀하심": 0, "제목을 읽지 못함": []}, 0
    try:
        names = sorted(n for n in os.listdir(root) if os.path.isdir(os.path.join(root, n)) and not n.startswith("."))
    except OSError as e:
        raise Bad(f"작업 폴더를 읽지 못했다({type(e).__name__})")
    for n in names:
        index = os.path.join(root, n, "index.md")
        if not os.path.isfile(index):
            continue
        when = os.path.getmtime(index)
        d = datetime.datetime.fromtimestamp(when, KST).date()
        if not since <= d <= until:
            continue
        seen += 1
        if any(n == s or n.startswith(s + "-") for s in skip):
            dropped["뺄 폴더"] += 1
            continue
        try:
            with open(index, encoding="utf-8") as f:
                head = f.read(4000)
        except (OSError, UnicodeDecodeError):
            head = ""
        t = re.search(r"^#\s+(.+)", head, re.M)
        if TICKET.search(n) or (t and TICKET.search(t[1])):
            dropped["티켓이 있음"] += 1
        elif not t:
            dropped["제목을 읽지 못함"].append(n)
        elif any(w and w in t[1] for w in told):
            dropped["이미 말씀하심"] += 1
        else:
            out.append((-when, n, {"folder": n, "title": t[1].strip(), "day": str(d)}))
    out = [x[2] for x in sorted(out, key=lambda x: x[:2])]
    return {"seen": seen, "candidates": out[:5], "more": max(0, len(out) - 5), "dropped": dropped}


def main(argv):
    p = argparse.ArgumentParser(usage=__doc__)
    sub = p.add_subparsers(dest="cmd", required=True, prog="weekly.py")
    c = {n: sub.add_parser(n) for n in ("pick", "learned", "folders")}
    for n in c:
        c[n].add_argument("at")
    c["learned"].add_argument("posted")
    for n in ("pick", "folders"):
        c[n].add_argument("--since", required=True)
        c[n].add_argument("--until", required=True)
        c[n].add_argument("--project")
    c["folders"].add_argument("--told", action="append", default=[])
    try:
        a = p.parse_args(argv)
    except SystemExit as e:
        return 3 if e.code else 0
    try:
        if a.cmd == "learned":
            out = learned(*(open(x, encoding="utf-8").read() for x in (a.at, a.posted)))
        else:
            data = pf.load(a.project)
            since, until = day(a.since), day(a.until)
            if a.cmd == "pick":
                with open(a.at, encoding="utf-8") as f:
                    out = pick(json.load(f), since, until, pf.words(pf.pairs(data, "나와 팀").get("코드 저장소", "")))
            else:
                out = folders(a.at, since, until, pf.words(pf.pairs(data, "회의").get("주간에서 뺄 폴더", "")), a.told)
    except (OSError, ValueError, KeyError, TypeError, Bad, pf.BadFile) as e:
        print(f"읽지 못했다: {e if isinstance(e, (Bad, pf.BadFile)) else type(e).__name__ + ' ' + str(e)[:120]}", file=sys.stderr)
        return 2
    print(json.dumps(out, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
