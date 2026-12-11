#!/usr/bin/env python3
# diff-parse: hunk-state — 파일 블록은 `diff --git` 경계로 나누고 헤더 구간(첫 ---/+++ 쌍 전)의 `index` 줄만 뺀다 · `@@` 줄은 hunk 머리로 따로 모은다
"""리뷰 뒤 PR head 가 바뀌었을 때 코멘트 자리가 그대로인지 판정한다 (F-798).

왜: 리뷰가 끝난 뒤 PR 이 force-push(rebase · 추가 커밋)되면 render `--head-sha` 는 거부한다(F-068). 그런데 코멘트가 걸린 파일의
diff 가 그대로면 리뷰를 다시 돌릴 까닭이 없다 — 대상만 새 head 로 옮겨 게시하면 된다. 그 판정을 손으로 하면 `index` 줄(blob 해시)이
달라 '다름' 으로 보이거나, 반대로 hunk 머리가 밀린 것을 놓친다.

대조: review.json issues[].sites[].path(코멘트 파일)마다 옛 diff(리뷰가 본 것)와 새 diff(`gh pr diff` 지금)의 파일 블록을 본다.
  본문  블록에서 헤더 구간의 `index` 줄과 `@@` 줄을 뺀 나머지(파일 머리 · 내용 줄) — 같아야 한다
  머리  `@@ -a,b +c,d @@` 줄 목록 — 같아야 한다(밀리면 앵커 줄 번호가 바뀐다)
  코멘트 파일 밖에서 다른 블록은 '새 변경분' 으로 낸다 — Lead 가 읽고 사용자에게 '새 head 로 게시' 를 묻는다

usage: retarget_review.py --review review.json --old <리뷰가 본 diff> --new <새 PR diff>
       retarget_review.py --self-test
exit: 0 코멘트 파일 전부 같음(대상만 옮겨 게시할 수 있다) · 1 코멘트 파일이 다르거나 새 diff 에 없다(리뷰를 다시 돈다) ·
      2 입력 오류(파일 · JSON · 코멘트 파일 0 — ⛔ 통과 아님)
Python 3.9 stdlib 전용.
"""
import hashlib
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from diff_anchors import DIFF_GIT_RE, NEW_HDR_RE, OLD_HDR_RE, resolve_path, strip_prefix, unquote_path  # noqa: E402


def blocks(text):
    """diff → {경로: {"body": sha256, "heads": [@@ 줄], "add": n, "del": n}} — 경로 = 새 경로(삭제 파일은 옛 경로).
    ---/+++ 가 없는 블록(바이너리 · 내용 그대로 개명)은 `rename to` 줄 · `diff --git a/P b/P` 의 P 로 잡는다 — 빼면 새 변경분에서 사라진다."""
    out, cur = {}, None

    def close():
        if cur and (cur["path"] or cur["alt"]):
            out[cur["path"] or cur["alt"]] = {"body": hashlib.sha256("\n".join(cur["body"]).encode("utf-8")).hexdigest(),
                                "heads": cur["heads"], "add": cur["add"], "del": cur["del"]}

    for line in text.splitlines():
        if DIFF_GIT_RE.match(line):
            close()
            rest = line[len("diff --git "):]
            h = (len(rest) - 1) // 2
            alt = rest[2:h] if rest[:2] == "a/" and rest[h:h + 3] == " b/" and rest[2:h] == rest[h + 3:] else None
            cur = {"path": None, "old": None, "alt": alt, "body": [line], "heads": [], "add": 0, "del": 0, "hdr": True}
            continue
        if cur is None:
            continue
        if cur["hdr"]:
            m = OLD_HDR_RE.match(line)
            if m and not line.startswith("---- "):
                cur["old"] = strip_prefix(unquote_path(m.group(1)))
            m = NEW_HDR_RE.match(line)
            if m:
                new = strip_prefix(unquote_path(m.group(1)))
                cur["path"], cur["hdr"] = (cur["old"] if new == "/dev/null" else new), False
            if line.startswith("rename to "):
                cur["alt"] = unquote_path(line[len("rename to "):])
            if line.startswith("index "):
                continue
            cur["body"].append(line)
            continue
        if line.startswith("@@"):
            cur["heads"].append(line)
            continue
        cur["body"].append(line)
        if line.startswith("+"):
            cur["add"] += 1
        elif line.startswith("-"):
            cur["del"] += 1
    close()
    return out


def judge(paths, old, new):
    """(코멘트 파일 행, 새 변경분 행, exit)."""
    rows = []
    for p in sorted(paths):
        o, n = old.get(p), new.get(p)
        if o is None:
            rows.append((p, "옛 diff 에 없음"))
        elif n is None:
            rows.append((p, "새 diff 에 없음"))
        elif o["body"] != n["body"]:
            rows.append((p, "본문 다름"))
        elif o["heads"] != n["heads"]:
            rows.append((p, "hunk 머리 다름"))
        else:
            rows.append((p, "같음"))
    extra = []
    for p in sorted(set(old) | set(new)):
        if p in paths:
            continue
        o, n = old.get(p), new.get(p)
        if o is None:
            extra.append((p, "새로 생김", n))
        elif n is None:
            extra.append((p, "빠짐", o))
        elif o["body"] != n["body"] or o["heads"] != n["heads"]:
            extra.append((p, "바뀜", n))
    return rows, extra, (0 if all(s == "같음" for _, s in rows) else 1)


def run(review_path, old_path, new_path):
    try:
        review = json.load(open(review_path, encoding="utf-8"))
        old = blocks(open(old_path, encoding="utf-8", errors="replace").read())
        new = blocks(open(new_path, encoding="utf-8", errors="replace").read())
    except (OSError, ValueError) as e:
        print(f"RETARGET-UNRUN: 입력을 읽지 못했다 — {type(e).__name__}: {e}")
        return 2
    paths = {s.get("path") for i in (review.get("issues") or []) if isinstance(i, dict)
             for s in (i.get("sites") or []) if isinstance(s, dict) and s.get("path")}
    paths = {resolve_path(p, set(old) | set(new))[0] or p for p in paths}   # 리뷰는 basename 도 쓴다 — 렌더 앵커와 같은 해석
    if not paths or not old or not new:
        print(f"RETARGET-UNRUN: 코멘트 파일 {len(paths)} · 옛 diff 파일 {len(old)} · 새 diff 파일 {len(new)} — 대조할 것이 없다(⛔ 통과 아님)")
        return 2
    rows, extra, rc = judge(paths, old, new)
    same = sum(s == "같음" for _, s in rows)
    print(f"RETARGET 코멘트 파일 {len(rows)} — 같음 {same} · 다름 {len(rows) - same}")
    for p, s in rows:
        print(f"  {s}  {p}")
    print(f"새 변경분 {len(extra)} — 코멘트 파일 밖")
    for p, s, b in extra:
        print(f"  {s}  {p} (+{b['add']} −{b['del']})")
    print("판정: " + ("대상만 새 head 로 옮겨 게시할 수 있다 — 새 변경분을 Lead 가 읽고 사용자에게 '새 head 로 게시' 를 묻는다" if rc == 0
                     else "코멘트 파일이 바뀌었다 — 리뷰를 새 head 로 다시 돈다"))
    return rc


def self_test():
    import tempfile
    fails = []

    def cell(name, ok, detail=""):
        print(f"{'PASS' if ok else 'FAIL'}  {name}" + ("" if ok else f" — {detail}"))
        if not ok:
            fails.append(name)

    def fd(path, idx, head, body, extra=""):
        return (f"diff --git a/{path} b/{path}\nindex {idx}..{idx[::-1]} 100644\n--- a/{path}\n+++ b/{path}\n{head}\n{body}\n" + extra)

    a_old = fd("src/a.swift", "1111111", "@@ -10,3 +10,4 @@ func f() {", " x\n+y\n z\n w")
    b_old = fd("src/b.swift", "2222222", "@@ -1,2 +1,2 @@", "-p\n+q\n r")
    c_new = fd("src/c.swift", "3333333", "@@ -0,0 +1,1 @@", "+++ not a header")
    review = {"issues": [{"id": "C1", "sites": [{"path": "src/a.swift", "start": 11, "end": 11}]}]}
    with tempfile.TemporaryDirectory() as t:
        def go(old, new, rv=review):
            for n, v in (("o.patch", old), ("n.patch", new)):
                open(os.path.join(t, n), "w", encoding="utf-8").write(v)
            json.dump(rv, open(os.path.join(t, "r.json"), "w"))
            import io
            import contextlib
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                rc = run(os.path.join(t, "r.json"), os.path.join(t, "o.patch"), os.path.join(t, "n.patch"))
            return rc, buf.getvalue()

        # 코멘트 파일은 index 줄만 다르다(rebase) · 다른 파일이 바뀌고 새 파일이 생겼다 → 0 · 새 변경분 2
        rc, out = go(a_old + b_old, fd("src/a.swift", "9999999", "@@ -10,3 +10,4 @@ func f() {", " x\n+y\n z\n w")
                     + fd("src/b.swift", "2222222", "@@ -1,2 +1,3 @@", "-p\n+q\n+q2\n r") + c_new)
        cell("same-comment-file-index-only", rc == 0 and "같음  src/a.swift" in out and "바뀜  src/b.swift (+2 −1)" in out
             and "새로 생김  src/c.swift (+1 −0)" in out and "새 변경분 2" in out, out)
        # hunk 머리만 밀렸다(위쪽 줄 추가) → 1
        rc, out = go(a_old, fd("src/a.swift", "1111111", "@@ -12,3 +12,4 @@ func f() {", " x\n+y\n z\n w"))
        cell("hunk-head-shift", rc == 1 and "hunk 머리 다름  src/a.swift" in out, out)
        # 본문 한 줄이 다르다 → 1
        rc, out = go(a_old, fd("src/a.swift", "1111111", "@@ -10,3 +10,4 @@ func f() {", " x\n+y2\n z\n w"))
        cell("body-changed", rc == 1 and "본문 다름  src/a.swift" in out, out)
        # 코멘트 파일이 새 diff 에서 빠졌다(되돌린 변경) → 1
        rc, out = go(a_old + b_old, b_old)
        cell("comment-file-gone", rc == 1 and "새 diff 에 없음  src/a.swift" in out, out)
        # hunk 안의 `+++ x` 는 헤더가 아니다 — 파일 경계를 바꾸지 않는다
        bl = blocks(c_new)
        cell("plus-plus-plus-in-hunk-is-body", list(bl) == ["src/c.swift"] and bl["src/c.swift"]["add"] == 1, bl)
        # 삭제 파일은 옛 경로로 잡는다
        dl = blocks("diff --git a/x.txt b/x.txt\ndeleted file mode 100644\nindex 1234567..0000000\n--- a/x.txt\n+++ /dev/null\n@@ -1 +0,0 @@\n-gone\n")
        cell("deleted-file-old-path", list(dl) == ["x.txt"] and dl["x.txt"]["del"] == 1, dl)
        # ---/+++ 없는 블록(바이너리 · 내용 그대로 개명)도 새 변경분에 든다
        bn = blocks("diff --git a/img.bin b/img.bin\nindex 1111111..2222222 100644\nBinary files a/img.bin and b/img.bin differ\n"
                    "diff --git a/old.txt b/new.txt\nsimilarity index 100%\nrename from old.txt\nrename to new.txt\n")
        cell("headerless-blocks-kept", sorted(bn) == ["img.bin", "new.txt"], bn)
        # 코멘트 파일 0 · 빈 diff 는 판정 불가(2) — 통과가 아니다
        rc, out = go(a_old, a_old, {"issues": []})
        cell("no-comment-files-unrun", rc == 2 and "RETARGET-UNRUN" in out, out)
        rc, out = go("", a_old)
        cell("empty-old-diff-unrun", rc == 2, out)
        # 코멘트 site 가 basename(a.swift)이어도 diff 의 전체 경로로 풀어 대조한다(render 앵커와 같은 resolve_path)
        rc, out = go(a_old, a_old, {"issues": [{"id": "C1", "sites": [{"path": "a.swift", "start": 11, "end": 11}]}]})
        cell("basename-site-resolved", rc == 0 and "같음  src/a.swift" in out and "새 변경분 0" in out, out)
    print(f"self-test retarget_review: {'OK' if not fails else 'FAIL'} ({10 - len(fails)}/10)")
    return 1 if fails else 0


def main(argv):
    if argv == ["--self-test"]:
        return self_test()
    a = dict(zip(argv[::2], argv[1::2]))
    if len(argv) != 6 or set(a) != {"--review", "--old", "--new"}:
        print(__doc__.split("usage:")[1].split("exit:")[0].strip(), file=sys.stderr)
        return 2
    return run(a["--review"], a["--old"], a["--new"])


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
