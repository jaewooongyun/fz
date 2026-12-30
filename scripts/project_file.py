#!/usr/bin/env python3
# lint:no-root-anchor — 인자로 받은 파일과 폴더만 읽는다
"""프로젝트 파일(앱 · 팀마다 다른 값을 적은 마크다운 표)을 읽고, 회사 자료를 저장해도 되는 자리인지 본다.

  project_file.py show <파일>                      절마다 채운 칸의 수(값은 내지 않는다)
  project_file.py can-save <폴더> [--project 파일]  0 = 저장해도 된다 · 1 = 다른 저장소 안이라 안 된다 · 2 = 알 수 없다 · 3 = 사용법이나 파일 꼴이 틀림

틀은 templates/project-file.md 다. 파일이 없는 것은 오류가 아니다(빈 값으로 돈다). 꼴이 틀린 것은 오류다.
"""
import json
import os
import re
import subprocess
import sys


class BadFile(Exception):
    pass


def cells(line):
    return [c.strip().replace("\\|", "|") for c in re.split(r"(?<!\\)\|", line.strip())[1:-1]]


def load(path):
    """{절 이름: [{머리 칸: 값}]}. 경로가 없으면 빈 사전, 표의 칸 수가 머리와 다르면 BadFile."""
    if not path:
        return {}
    if not os.path.isfile(path):
        raise BadFile(f"프로젝트 파일이 없다: {path}")
    out, sec, head = {}, None, None
    for n, line in enumerate(open(path, encoding="utf-8").read().split("\n"), 1):
        if line.startswith("## "):
            sec, head = line[3:].strip(), None
            out[sec] = []
        elif sec and line.startswith("|"):
            c = cells(line)
            if head is None:
                head = c
            elif set("".join(c)) <= set("-: "):
                continue
            elif len(c) != len(head):
                raise BadFile(f"{n}줄: 칸이 {len(c)}개인데 머리는 {len(head)}개다")
            elif any(c):
                out[sec].append(dict(zip(head, c)))
        elif not line.strip():
            head = None
    return out


def pairs(data, sec):
    """`항목 | 값` 꼴의 절을 {항목: 값} 으로. 빈 값은 뺀다."""
    return {r["항목"]: r["값"] for r in data.get(sec, []) if r.get("항목") and r.get("값")}


def words(text):
    return [w.strip() for w in (text or "").split(",") if w.strip()]


def plugin_name(top):
    try:
        with open(os.path.join(top, ".claude-plugin", "plugin.json"), encoding="utf-8") as f:
            return json.load(f).get("name")
    except (OSError, ValueError, AttributeError):
        return None


def can_save(folder, data):
    """(코드, 까닭). 링크를 푼 실제 자리로 본다. 아직 없는 폴더는 있는 부모까지 올라가 본다."""
    real = os.path.realpath(os.path.expanduser(folder))
    at = real
    while not os.path.isdir(at):
        at = os.path.dirname(at)
    try:
        r = subprocess.run(["git", "-C", at, "rev-parse", "--show-toplevel"], capture_output=True, text=True, timeout=20)
    except (OSError, subprocess.TimeoutExpired) as e:
        return 2, f"git 을 부르지 못했다({type(e).__name__})"
    if r.returncode == 0 and plugin_name(r.stdout.strip()) == "fz":
        return 1, "공개된 fz 저장소 안이다. 프로젝트 파일에 적혀 있어도 저장하지 않는다"
    for p in words(pairs(data, "저장").get("저장해도 되는 폴더")):
        p = os.path.realpath(os.path.expanduser(p))
        if real == p or real.startswith(p + os.sep):
            return 0, "프로젝트 파일에 적힌 폴더 안이다"
    if r.returncode == 0:
        return 1, "git 저장소 안이다. 저장하지 말고 화면에만 보인 뒤 둘 곳을 묻는다"
    if "not a git repository" in r.stderr:
        return 0, "git 저장소 밖이다"
    return 2, "git 이 저장소인지 답하지 못했다"


def main(argv):
    if argv[:1] == ["show"] and len(argv) == 2:
        for sec, rows in load(argv[1]).items():
            print(f"{sec}: 채운 줄 {sum(1 for r in rows if any(list(r.values())[1:]))} / {len(rows)}")
        return 0
    if argv[:1] == ["can-save"] and len(argv) in (2, 4) and (len(argv) == 2 or argv[2] == "--project"):
        code, why = can_save(argv[1], load(argv[3] if len(argv) == 4 else None))
        print(("저장해도 된다" if code == 0 else "저장하지 않는다") + f" — {why}")
        return code
    print(__doc__)
    return 3


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except BadFile as e:
        print(f"프로젝트 파일을 읽지 못했다 — {e}")
        sys.exit(3)
