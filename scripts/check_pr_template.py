#!/usr/bin/env python3
# lint:no-root-anchor — 플러그인 루트를 참조하지 않는다. 인자로 받은 템플릿 · 본문만 읽는다.
"""check_pr_template.py — PR 본문이 템플릿의 섹션 구조를 그대로 따랐는지 대조한다(F-397).

왜: "템플릿을 참조했다" 와 "산출물이 템플릿 구조다" 는 다른 명제다. 템플릿을 읽고도 섹션을 지우거나 새 계층을 신설해
실행마다 본문 모양이 달라졌다. 눈 대조 대신 섹션 제목을 diff 한다.

섹션: 템플릿에 ATX 제목(`#` …)이 있으면 ATX 제목, 없으면 구분선(`---` · `***` · `___`) 바로 앞 줄 — 본문도 같은 규칙으로 뽑는다.
      코드 펜스 안 · HTML 주석 안은 보지 않는다. 제목은 굵게 표시 · 끝 콜론 · 공백을 정규화해 비교한다(계층 깊이는 보지 않는다).
판정: 템플릿에만 있는 섹션(MISSING) · 본문에만 있는 섹션(EXTRA)은 실패다. 템플릿이 '해당 없으면 지우라' 고 한 섹션은
      `--allow-missing` 으로, 의도해 더한 섹션은 `--allow-extra` 로 이름을 댄다 — 의도된 차이만 통과한다.

위험 원천(`--risks STEP_FILE`, 여러 번): fz-code Step 산출물의 `## 기각한 위험` 절 — 행마다 `- `ID` — 기제 · 근거: … · 재현: …`,
      없으면 `없음` 한 줄. 행마다 ID 와 기제 이름이 본문(HTML 주석 밖)에 있어야 한다 — 템플릿에 전용 절이 없어도 같다(F-523:
      구현 중 드문 경우로 기각한 위험이 PR 까지 오지 않아 리뷰어가 같은 기제를 다시 찾았다). 절이 없거나 행 꼴이 어긋나면 대조 불가.

초안 뒤 검증(`--evidence DIR`, 여러 번 · F-1027): 그 폴더의 검증 산출물(EVIDENCE_EXT)이 본문 파일보다 나중에 바뀌었으면 막는다 —
      초안을 쓴 뒤 끝난 검증의 판정 · 처분이 본문 주장에 닿지 않은 채 게시됐다. 대조해 초안을 고쳐 저장하면 풀린다. 대조했는데 고칠 것이 없으면
      그 줄이 찍은 지문을 `--seen <지문>` 으로 준다 — 산출물 내용이 바뀌면 지문도 바뀌어 다시 막는다. 본문이 `-` 면 초안 시각을 몰라 대조 불가다.
      EVIDENCE_EXT 밖 확장자(`.log` 제외)의 새 파일 · 산출물 0개인 폴더는 막지 않고 WARN 한 줄로 알린다.

사용: check_pr_template.py [--template FILE] --body FILE|- [--allow-missing 제목]... [--allow-extra 제목]... [--risks STEP_FILE]... [--evidence DIR]... [--seen 지문]... | --self-test
      (`--template` 은 `--risks` · `--evidence` 가 있을 때만 생략할 수 있다 — 템플릿 없는 저장소는 그것만 잰다)
exit: 0 일치(허용한 차이만) · 1 섹션 차이 · 위험 누락 · 2 대조 불가(파일 없음 · 템플릿에서 섹션 0개 · 위험 원천 형식 밖 — ⛔ 통과 아님)
"""
import argparse
import collections
import hashlib
import os
import re
import sys
import tempfile
# fz-readers: waived fence=1 — PR 템플릿의 제목 · 구분선을 울타리 밖에서 읽는다(GFM 3칸 들여쓰기 · 레지스트리 · 릴리즈 노트 밖 문서)
ATX = re.compile(r"^ {0,3}(#{1,6})\s+(.+?)\s*#*\s*$")
RULE = re.compile(r"^ {0,3}(?:-{3,}|\*{3,}|_{3,})\s*$")
FENCE = re.compile(r"^ {0,3}(```|~~~)")
COMMENT = re.compile(r"<!--.*?-->", re.S)
RISK_HEAD = re.compile(r"^##\s+기각한 위험\s*$")
RISK_ROW = re.compile(r"^-\s+`([^`]+)`\s+—\s+(.+?)\s+·\s+근거:\s+(.+?)\s+·\s+재현:\s+(.+?)\s*$")


EVIDENCE_EXT = (".md", ".json", ".patch", ".tsv", ".png", ".jpg", ".mov", ".mp4", ".gif")


def newer_evidence(body, dirs, seen=()):
    """(본문 파일보다 나중에 바뀐 검증 산출물 [(경로, 내용 지문)], WARN 줄). 본문 자신 · seen 지문은 뺀다. 폴더가 없으면 OSError — 볼 것이 없다는 뜻이 아니다."""
    at, me, late, warn = os.stat(body).st_mtime_ns, os.path.realpath(body), [], []
    for d in dirs:
        os.listdir(d)
        files = [p for root, _, fs in os.walk(d) for p in (os.path.join(root, f) for f in fs if not f.startswith(".")) if os.path.realpath(p) != me]
        if not any(p.lower().endswith(EVIDENCE_EXT) for p in files):
            warn.append(f"{d} 에 검증 산출물이 0개다 — 대조한 것이 없다")
        new = [p for p in files if (p.lower().endswith(EVIDENCE_EXT) or os.path.exists(p)) and os.stat(p).st_mtime_ns > at]   # 산출물이 아닌 깨진 링크는 볼 것이 없다
        late += [p for p in new if p.lower().endswith(EVIDENCE_EXT)]
        other = sorted(os.path.basename(p) for p in new if not p.lower().endswith(EVIDENCE_EXT + (".log",)))
        if other:
            warn.append(f"초안보다 나중에 생겼지만 종류를 모르는 파일: {' · '.join(other)} — 검증 결과면 본문과 대조한다")
    marks = []
    for p in sorted(late):
        with open(p, "rb") as fh:
            marks.append((p, hashlib.sha256(fh.read()).hexdigest()[:12]))
    return [(p, m) for p, m in marks if m not in seen], warn


def norm(title):
    t = re.sub(r"^#+\s*", "", title.strip())
    t = re.sub(r"\*\*|__", "", t)
    return re.sub(r"\s+", " ", t).strip().rstrip(":：").strip()


def _lines(text):
    out, fence = [], None
    for line in COMMENT.sub("", text).split("\n"):
        m = FENCE.match(line)
        if m:
            fence = None if fence == m.group(1) else (fence or m.group(1))
            continue
        if fence is None:
            out.append(line)
    return out


def sections(text, style=None):
    """(제목 목록, 쓴 규칙). style 이 없으면 고른다 — ATX 제목이 하나라도 있으면 'atx', 없으면 'rule'."""
    lines = _lines(text)
    atx = [norm(m.group(2)) for m in (ATX.match(ln) for ln in lines) if m]
    if style is None:
        style = "atx" if atx else "rule"
    if style == "atx":
        return [t for t in atx if t], style
    titles, prev = [], ""
    for ln in lines:
        if RULE.match(ln) and prev.strip():
            titles.append(norm(prev))
        prev = ln
    return [t for t in titles if t], style


def parse_risks(text):
    """Step 산출물 → [(ID, 기제)] · 형식 밖이면 ValueError(대조 불가). `없음` 한 줄 = 기각한 위험 0."""
    lines, inside, rows, none = text.split("\n"), False, [], False
    for ln in lines:
        if RISK_HEAD.match(ln):
            inside = True
            continue
        if inside and re.match(r"^#{1,2}\s", ln):
            break
        if not inside or not ln.strip():
            continue
        if ln.strip() == "없음":
            none = True
            continue
        m = RISK_ROW.match(ln.strip())
        if not m:
            raise ValueError(f"`## 기각한 위험` 행 꼴 밖 — {ln.strip()[:60]!r}")
        rows.append((m.group(1), m.group(2)))
    if not inside:
        raise ValueError("`## 기각한 위험` 절이 없다 — 위험 없음이면 `없음` 을 적는다")
    if none == bool(rows):
        raise ValueError("`## 기각한 위험` 절이 비었거나 `없음` 과 위험 행이 섞였다")
    return rows


def compare(template_text, body_text, allow_missing=(), allow_extra=()):
    tpl, style = sections(template_text)
    body, _ = sections(body_text, style)
    a, b = collections.Counter(tpl), collections.Counter(body)
    missing = list((a - b).elements())
    extra = list((b - a).elements())
    am, ae = {norm(x) for x in allow_missing}, {norm(x) for x in allow_extra}
    return {"style": style, "template": tpl, "body": body,
            "missing": [t for t in missing if t not in am], "extra": [t for t in extra if t not in ae],
            "allowed": [t for t in missing if t in am] + [t for t in extra if t in ae]}


def run(template, body, allow_missing=(), allow_extra=(), out=sys.stdout, risks=(), evidence=(), seen_marks=()):
    try:
        if evidence and body == "-":
            raise ValueError("--evidence 는 초안 파일이 있어야 잰다(--body FILE) — 표준 입력은 쓴 시각을 모른다")
        late, warn = newer_evidence(body, evidence, seen_marks) if evidence else ([], [])
        tpl = None
        if template is not None:
            with open(template, encoding="utf-8") as fh:
                tpl = fh.read()
        if body == "-":
            text = sys.stdin.read()
        else:
            with open(body, encoding="utf-8") as fh:
                text = fh.read()
        need = []
        for rp in risks:
            with open(rp, encoding="utf-8") as fh:
                need += [(rp, *r) for r in parse_risks(fh.read())]
    except (OSError, UnicodeDecodeError, ValueError) as e:
        print(f"UNRUN: 읽지 못했다 — {e} (⛔ 통과 아님)", file=out)
        return 2
    r = compare(tpl, text, allow_missing, allow_extra) if tpl is not None else \
        {"style": "-", "template": [], "body": [], "missing": [], "extra": [], "allowed": []}
    if tpl is not None and not r["template"]:
        print("UNRUN: 템플릿에서 섹션을 찾지 못했다(ATX 제목 · 구분선 앞 줄 0개) — 대조할 틀이 없다 (⛔ 통과 아님)", file=out)
        return 2
    for t in r["missing"]:
        print(f"MISSING {t} — 템플릿 섹션이 본문에 없다(지우라는 지시가 있는 섹션이면 --allow-missing)", file=out)
    for t in r["extra"]:
        print(f"EXTRA {t} — 템플릿에 없는 섹션을 신설했다(의도한 것이면 --allow-extra)", file=out)
    seen = COMMENT.sub("", text)
    lost = [(rp, rid, mech) for rp, rid, mech in need if rid not in seen or mech not in seen]
    for rp, rid, mech in lost:
        print(f"RISK-MISSING {rid} — 기각한 위험의 ID · 기제 '{mech}' 가 본문에 없다({os.path.basename(rp)})", file=out)
    for p, mark in late:
        print(f"STALE-BODY {p} — 초안보다 나중에 생긴 검증 산출물이다: 그 판정 · 처분을 본문 주장과 하나씩 대조해 초안을 고쳐 저장하고 다시 돌린다 · "
              f"대조했는데 고칠 것이 없으면 --seen {mark}(F-1027)", file=out)
    for w in warn:
        print(f"WARN {w}", file=out)
    print(f"pr-template: style={r['style']} template={len(r['template'])} body={len(r['body'])} "
          f"missing={len(r['missing'])} extra={len(r['extra'])} allowed={len(r['allowed'])}"
          + (f" risks={len(need)} risk_missing={len(lost)}" if risks else "") + (f" stale={len(late)}" if evidence else ""), file=out)
    return 1 if r["missing"] or r["extra"] or lost or late else 0


def self_test():
    listing = bool(os.environ.get("FZ_SELFTEST_LIST"))
    passed, fails = 0, []

    class Sink:
        def __init__(self):
            self.text = ""

        def write(self, s):
            self.text += s

    def check(name, cond, got):
        nonlocal passed
        if cond:
            passed += 1
            if listing:
                print(f"PASS {name}")
        else:
            fails.append(name)
            print(f"FAIL {name}: {got}")

    tpl = ("<!-- 쓰지 않는 구역은 지운다 -->\n## 개요\n- \n\n## 바뀐 점\n- \n\n## 화면 비교, 기록\n| 전 | 후 |\n|---|---|\n\n"
           "## 점검 목록\n- [ ] 빌드\n")
    filled = ("## 개요\n- 진입 화면 버그 수정\n\n## 바뀐 점\n- 상태 초기화 순서\n\n```bash\n# 주석은 제목이 아니다\n```\n\n"
              "## 화면 비교, 기록\n| 전 | 후 |\n|---|---|\n\n## 점검 목록\n- [x] 빌드\n")
    dropped = filled.replace("## 화면 비교, 기록\n| 전 | 후 |\n|---|---|\n\n", "")
    added = filled.replace("## 바뀐 점\n", "## 바뀐 점\n### 살펴볼 곳\n- 순서만 봐 주세요\n")
    rule_tpl = "**개요**\n---\n- \n\n**바뀐 점**\n---\n- \n"
    with tempfile.TemporaryDirectory(prefix="fz-pr-template-") as d:
        def put(name, body):
            p = os.path.join(d, name)
            with open(p, "w", encoding="utf-8") as fh:
                fh.write(body)
            return p

        t = put("tpl.md", tpl)

        def go(body, *allow, extra=()):
            s = Sink()
            return run(t, put("body.md", body), allow, extra, s), s.text

        rc, out = go(dropped)
        rc_ok, _ = go(dropped, "화면 비교, 기록")
        check("f397-template-section-missing", rc == 1 and "MISSING 화면 비교, 기록" in out and rc_ok == 0, f"{rc} {rc_ok} {out}")
        rc, out = go(added)
        rc_ok, _ = go(added, extra=("살펴볼 곳",))
        check("f397-template-section-extra", rc == 1 and "EXTRA 살펴볼 곳" in out and rc_ok == 0, f"{rc} {rc_ok} {out}")
        rc, out = go(filled)
        check("template-filled-matches", rc == 0 and "missing=0 extra=0" in out, out)
        rt = put("rule.md", rule_tpl)
        s = Sink()
        rc_rule = run(rt, put("rb.md", "**개요**\n---\n- 수정\n"), (), (), s)
        check("rule-style-sections", rc_rule == 1 and "MISSING 바뀐 점" in s.text and "style=rule" in s.text, s.text)
        s1, s2 = Sink(), Sink()
        rc1 = run(os.path.join(d, "no-such.md"), put("b2.md", "x"), (), (), s1)
        rc2 = run(put("empty.md", "제목 없는 템플릿\n"), put("b3.md", "## 개요\n"), (), (), s2)
        check("unreadable-or-empty-template-unrun", rc1 == 2 and rc2 == 2 and "UNRUN" in s1.text + s2.text, f"{rc1} {rc2}")
        # F-1027 — 초안 뒤에 끝난 검증 · 초안을 고쳐 저장하면 풀린다 · 로그는 산출물이 아니다 · 표준 입력 · 없는 폴더는 대조 불가
        ev = os.path.join(d, "review")
        os.makedirs(ev)
        draft = os.path.join(ev, "pr-body.md")
        for name, at in (("review/gpt-validate.json", 2000), ("review/run.log", 3000), ("review/self-review.md", 500), ("review/pr-body.md", 1000)):
            put(name, filled)
            os.utime(os.path.join(d, name), (at, at))

        def st(body=draft, folder=ev, seen=()):
            s = Sink()
            return run(t, body, (), (), s, evidence=(folder,), seen_marks=seen), s.text
        (rc, out), (rc_in, out_in), rc_gone = st(), st("-"), st(folder=os.path.join(d, "none"))[0]
        mark = re.search(r"--seen (\w+)", out).group(1)
        rc_seen, _ = st(seen=(mark,))
        put("review/gpt-validate.json", filled + "\n새 판정\n")
        os.utime(os.path.join(ev, "gpt-validate.json"), (2000, 2000))
        rc_changed, _ = st(seen=(mark,))
        check("f1027-seen-mark-is-content — 대조를 끝낸 산출물의 지문을 주면 풀리고, 그 산출물 내용이 바뀌면 다시 막는다", (rc_seen, rc_changed) == (0, 1), f"{rc_seen} {rc_changed}")
        os.makedirs(os.path.join(d, "shots"))
        put("review/clip.webm", "x")
        put("review/.DS_Store", "x")
        os.symlink(os.path.join(d, "gone"), os.path.join(ev, "latest"))
        put("shots/none.txt", "x")
        _, out_warn = st()
        rc_empty, out_empty = st(folder=os.path.join(d, "shots"))
        check("f1027-unknown-kind-warns — 종류를 모르는 새 파일 · 산출물 0개 폴더는 WARN 한 줄(로그는 조용)",
              "clip.webm" in out_warn and "run.log" not in out_warn and ".DS_Store" not in out_warn and rc_empty == 0 and "0개다" in out_empty, f"{out_warn} | {out_empty}")
        os.utime(draft, (2500, 2500))
        rc_ok, out_ok = st()
        check("f1027-draft-older-than-verification", rc == 1 and out.count("STALE-BODY") == 1 and "gpt-validate.json" in out and (rc_ok, rc_in, rc_gone) == (0, 2, 2) and "stale=0" in out_ok and "표준 입력" in out_in,
              f"{rc} {rc_ok} {rc_in} {rc_gone} {out}")

    total = passed + len(fails)
    print(f"self-test {passed}/{total} passed")
    return 0 if not fails else 1


def main(argv):
    if argv[:1] == ["--self-test"]:
        return self_test()
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--template")
    ap.add_argument("--body", required=True, help="본문 파일 · '-' 면 stdin")
    ap.add_argument("--allow-missing", action="append", default=[], metavar="제목")
    ap.add_argument("--allow-extra", action="append", default=[], metavar="제목")
    ap.add_argument("--risks", action="append", default=[], metavar="STEP_FILE", help="`## 기각한 위험` 절이 있는 Step 산출물(F-523)")
    ap.add_argument("--evidence", action="append", default=[], metavar="DIR", help="검증 산출물 폴더 — 초안보다 나중에 생긴 것이 있으면 막는다(F-1027)")
    ap.add_argument("--seen", action="append", default=[], metavar="지문", help="대조했는데 본문에 고칠 것이 없던 산출물의 내용 지문(STALE-BODY 줄이 찍는다)")
    a = ap.parse_args(argv)
    if a.template is None and not a.risks and not a.evidence:
        ap.error("--template 이 필요하다(--risks · --evidence 만 줄 때만 생략한다)")
    return run(a.template, a.body, a.allow_missing, a.allow_extra, risks=a.risks, evidence=a.evidence, seen_marks=a.seen)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
