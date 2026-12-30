#!/bin/bash
# modes: default caller=health
# @content-inputs: scripts/project_file.py templates/project-file.md
# 프로젝트 파일 읽기와 '여기에 저장해도 되나' 판정의 회귀. 기대값은 손으로 정했다. 저장소는 임시 폴더에 새로 만들고 진짜 저장소는 건드리지 않는다.
# exit: 0 전건 통과 · 1 실패한 사례 있음 · 3 준비 실패
R="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../../.." && pwd)" || exit 3
D="$(mktemp -d "${TMPDIR:-/tmp}/fz-project-file.XXXXXX")" || exit 3
trap 'rm -rf "$D"' EXIT
FZ_ROOT="$R" FZ_TMP="$D" python3 -B - <<'PY'
import os, subprocess, sys
R, D = os.environ["FZ_ROOT"], os.path.realpath(os.environ["FZ_TMP"])
sys.path.insert(0, R + "/scripts")
import project_file as pf
failed = 0

def put(rel, body):
    p = os.path.join(D, rel); os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding="utf-8") as f: f.write(body)
    return p

def tool(*a):
    p = subprocess.run([sys.executable, "-B", R + "/scripts/project_file.py", *a], capture_output=True, text=True, timeout=30)
    return p.returncode, p.stdout + p.stderr

def ok(name, got, want):
    global failed
    failed += got != want
    print(f"OK {name}" if got == want else f"FAIL {name} {got!r} (바란 값 {want!r})")

for r in ("repo", "mine", "fz"):
    if subprocess.run(["git", "init", "-q", f"{D}/{r}"]).returncode: sys.exit(3)
put("fz/.claude-plugin/plugin.json", '{"name": "fz"}')
os.makedirs(f"{D}/out"); os.symlink(f"{D}/repo", f"{D}/out/link")
p = put("p.md", f"# 프로젝트 파일\n\n## 저장\n\n| 항목 | 값 |\n|---|---|\n| 저장해도 되는 폴더 | {D}/mine, {D}/fz |\n\n## 팝업\n\n| 알아보는 글자 | 닫는 자리 |\n|---|---|\n| 할인 \\| 소식 | 버튼 닫기 |\n| | |\n")
d = pf.load(p)
ok("표-읽기", (d["팝업"], pf.words("a, ,b")), ([{"알아보는 글자": "할인 | 소식", "닫는 자리": "버튼 닫기"}], ["a", "b"]))
ok("보여-주기", tool("show", p), (0, "저장: 채운 줄 1 / 1\n팝업: 채운 줄 1 / 1\n"))
ok("파일-없음", (pf.load(None), tool("show", f"{D}/none.md")[0]), ({}, 3))
typo = tool("show", put("typo.md", "## 시뮬레이터\n\n| 항목 | 값 |\n|---|---|\n| 앱 | a |\n| 누르면 안되는 낱말 | 사기 |\n\n## 팝엎\n\n| 알아보는 글자 | 닫는 자리 |\n|---|---|\n| 새 소식 | 버튼 닫기 |\n"))
ok("모르는-이름", (typo[0], "누르면 안되는 낱말" in typo[1], "팝엎" in typo[1], "사기" in typo[1]), (0, True, True, False))
ok("구분선-없는-표", tool("show", put("line.md", "## 저장\n\n| 항목 | 값 |\n| 저장해도 되는 폴더 | /x |\n"))[0], 3)
ok("꼴-틀림", tool("show", put("bad.md", "## 저장\n\n| 항목 | 값 |\n|---|---|\n| 한 칸 |\n"))[0], 3)
save = lambda where, *a: tool("can-save", f"{D}/{where}", *a)[0]
ok("저장소-밖", (save("out"), save("out/new/deep")), (0, 0))
ok("다른-저장소-안", (save("repo"), save("repo/new/deep", "--project", p)), (1, 1))
ok("적힌-폴더", (save("mine/x", "--project", p), save("mine/x"), save("fz/x", "--project", p)), (0, 1, 1))
ok("프로젝트-파일을-안-줌", ("프로젝트 파일:" in tool("can-save", f"{D}/mine/x")[1], "프로젝트 파일:" in tool("can-save", f"{D}/repo", "--project", p)[1]), (True, False))
ok("링크로-이탈", save("out/link/x", "--project", p), 1)
os.makedirs(f"{D}/mine-2"); subprocess.run(["git", "init", "-q", f"{D}/mine-2"]); os.symlink(f"{D}/repo", f"{D}/mine/link")
ok("이름만-비슷한-폴더", save("mine-2/x", "--project", p), 1)
ok("적힌-폴더-안의-링크", save("mine/link/x", "--project", p), 1)
def with_git(body, *a):
    b = os.path.join(D, "bin" + str(len(os.listdir(D)))); os.makedirs(b)
    if body:
        g = put(os.path.relpath(b, D) + "/git", "#!/bin/sh\n" + body); os.chmod(g, 0o755)
    r = subprocess.run([sys.executable, "-B", R + "/scripts/project_file.py", "can-save", f"{D}/mine/new", *a], capture_output=True, text=True, timeout=30, env={**os.environ, "PATH": b})
    return r.returncode
ok("git-모름", (with_git(""), with_git("echo 'fatal: detected dubious ownership' >&2; exit 128\n"), with_git("echo 'fatal: detected dubious ownership' >&2; exit 128\n", "--project", p)), (2, 2, 2))
os.makedirs(f"{D}/lost"); put("lost/.git", "gitdir: /nonexistent/x\n")
ok("저장소가-깨짐", save("lost/new"), 2)
t = pf.load(R + "/templates/project-file.md")
ok("빈-틀", (sorted(k for k in t if any(any(list(r.values())[1:]) for r in t[k])), "비밀번호" in open(R + "/templates/project-file.md", encoding="utf-8").read()), ([], True))
sys.exit(1 if failed else 0)
PY
