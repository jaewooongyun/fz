#!/bin/bash
# fz-modernize 편집 단계 검사 fixture — 실제 skills/fz-modernize/scripts/ac8-link-check.sh 의 하위 명령 셋(size · promises · conditions)과
#   SKILL.md 'AC9 스크립트' 절의 셸 조각을 합성 입력에 돌린다. 하위 명령은 네트워크를 쓰지 않는다(링크 수집 회귀는 ../ac8-links/run.sh).
#   셀마다 거부해야 하는 입력과 조용해야 하는 입력을 짝으로 둔다 — 거부한 적 없는 검사는 검사가 아니다(F-1291).
# exit: 0 전건 통과 · 1 단언 실패 · 3 준비 실패(python3 · 스크립트 · AC9 조각을 못 찾음 — 결함 재현이 아니다)
# usage: run.sh [--tree <플러그인 루트>]
set -u
R="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../../.." && pwd)"
[ "${1:-}" = "--tree" ] && { R="$(cd "${2:-/nonexistent}" 2>/dev/null && pwd)" || { echo "SETUP --tree 경로 없음"; exit 3; }; }
command -v python3 >/dev/null 2>&1 || { echo "SETUP python3 부재"; exit 3; }
[ -f "$R/skills/fz-modernize/scripts/ac8-link-check.sh" ] || { echo "SETUP ac8-link-check.sh 없음: $R"; exit 3; }
PYTHONDONTWRITEBYTECODE=1 python3 -B - "$R" <<'PY'
import json, os, pathlib, re, subprocess, sys, tempfile, traceback


def _crash(*exc):   # 단언기 고장은 3 — 기본 exit 1 은 '단언 실패' 와 구별되지 않는다
    traceback.print_exception(*exc)
    sys.stdout.flush()
    os._exit(3)


sys.excepthook = _crash
TREE = pathlib.Path(sys.argv[1])
SCRIPT, SKILL = TREE / "skills/fz-modernize/scripts/ac8-link-check.sh", TREE / "skills/fz-modernize/SKILL.md"
fails = []


def case(name, ok, what, detail=""):
    print(("PASS  " if ok else "FAIL  ") + f"{name}: {what}" + ("" if ok else " · " + " ⏎ ".join(str(detail).split("\n"))[-400:]))
    if not ok:
        fails.append(name)


def sh(*args, cwd=None):
    r = subprocess.run(["bash", *map(str, args)], capture_output=True, text=True, cwd=cwd, timeout=60, stdin=subprocess.DEVNULL)
    return r.returncode, r.stdout + r.stderr


def put(root, files):
    for rel, text in files.items():
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text if isinstance(text, str) else json.dumps(text, ensure_ascii=False), encoding="utf-8")
    return root


tmp = pathlib.Path(tempfile.mkdtemp(prefix="fz-step-checks."))
try:
    # ── AC9 조각(F-1291) ──
    m = re.search(r"^### AC9 스크립트.*?```bash\n(.*?)```", SKILL.read_text(encoding="utf-8"), re.S | re.M)
    if not m:
        print("SETUP SKILL.md 에 'AC9 스크립트' 셸 조각이 없다")
        sys.exit(3)
    ac9 = put(tmp, {"ac9.sh": m[1]}) / "ac9.sh"
    for name, text, rc, word in (
            ("f1291-ac9-with-tier1-accepted", "원칙 [verified: A1; supporting: G1]\n", 0, "AC9_OK"),
            ("f1291-ac9-tier3-only-rejected", "원칙 [verified: G1]\n", 1, "AC9 FAIL"),
            ("f1291-ac9-no-citation-unrun", "인용이 없는 글\n", 2, "AC9 UNRUN")):
        got = sh(ac9, cwd=put(tmp / name, {"guides/a.md": text}))
        case(name, got[0] == rc and word in got[1], f"출하된 조각이 exit {rc}", got)

    # ── size(F-1303) ──
    plan = "## 4. 변경 줄 예상\n\n| 파일 | 지금 | 추가 | 삭제 | 합 |\n|---|---:|---:|---:|---:|\n| `guides/a.md` | 40 | 4 | 4 | 8 |\n| modules/ | - | 1 | 1 | 2 |\n"
    old = {"guides/a.md": "".join(f"줄 {i}\n" for i in range(40)), "modules/m.md": "하나\n둘\n"}
    small = dict(old, **{"guides/a.md": old["guides/a.md"].replace("줄 3\n", "새 줄 3\n"), "modules/m.md": "하나\n셋\n"})
    big = dict(old, **{"guides/a.md": "".join(f"{'새 ' if i < 9 else ''}줄 {i}\n" for i in range(40))})
    base = put(tmp / "s-base", old)
    p = put(tmp, {"plan.md": plan}) / "plan.md"
    got = sh(SCRIPT, "size", base, put(tmp / "s-big", big), p)
    case("f1303-over-ratio-stops", got[0] == 1 and "guides/a.md: 18 / 8 = 2.25  초과" in got[1] and "SIZE_OVER 1건" in got[1], "예상 8줄에 18줄이면 그 단계에서 exit 1", got)
    got = sh(SCRIPT, "size", base, put(tmp / "s-small", small), p)
    case("f1303-within-ratio-silent", got[0] == 0 and "SIZE_OK" in got[1] and "modules/: 2 / 2 = 1.00" in got[1], "예상 안이면 exit 0(폴더 행 포함)", got)
    repo = put(tmp / "s-git", old)
    git = lambda *a: subprocess.run(["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@example.invalid", *a], check=True, capture_output=True)
    git("init", "-q"), git("add", "-A"), git("commit", "-q", "-m", "base")
    put(repo, big)
    got = sh(SCRIPT, "size", "HEAD", repo, p)
    case("f1303-git-ref-base", got[0] == 1 and "guides/a.md: 18 / 8" in got[1], "base 가 git ref 여도 같은 수를 센다", got)
    (put(repo, small) / ".git" / "index").write_bytes(b"broken")
    got = sh(SCRIPT, "size", "HEAD", repo, p)
    case("f1303-git-failure-is-unrun", got[0] == 2 and "UNRUN" in got[1], "git 이 목록을 못 내면 '표 밖 변경 0' 이 아니라 exit 2", got)
    (repo / ".git" / "index").unlink()
    subprocess.run(["git", "-C", str(repo), "reset", "-q"], check=True)
    runs = [sh(SCRIPT, "size", base, tmp / "s-big", put(tmp, {"no-table.md": "예상 표가 없다\n"}) / "no-table.md"),
            sh(SCRIPT, "size", base, base, p),
            sh(SCRIPT, "size", base, tmp / "s-small", put(tmp, {"ghost.md": plan + "| guides/none.md | 0 | 1 | 0 | 1 |\n"}) / "ghost.md")]
    case("f1303-unmeasured-is-not-pass", [r[0] for r in runs] == [2, 2, 2] and all("UNRUN" in r[1] for r in runs), "표 없음 · 변경 0 · 없는 경로 행은 exit 2", runs)

    got = sh(SCRIPT, "size", base, put(tmp / "s-ds", dict(small, **{"docs/.DS_Store": "x"})), p)
    case("f1303-finder-file-ignored", got[0] == 0 and "SIZE_OK" in got[1], "폴더 비교에서 Finder 파일은 바뀐 파일이 아니다", got)
    put(repo, small)
    outs = [sh(SCRIPT, "size", b, put(tmp / "s-out", dict(small, **{"docs/x.md": "계획에 없던 글\n"})) if b != "HEAD" else put(repo, {"docs/x.md": "계획에 없던 글\n"}), p)
            for b in (str(base), "HEAD")]
    case("f1303-unplanned-file-stops", all(r[0] == 1 and "SIZE_OUTSIDE 1건" in r[1] and "docs/x.md" in r[1] for r in outs), "계획 표에 없는 파일이 바뀌면 멈춘다(폴더 · git ref)", outs)

    # ── promises(F-1307) ──
    report = ("# 보고서\n\n## 6. 다른 절\n\n- 절 밖 항목\n\n## 7. 묶음 설명\n\n논문 12편을 표에 넣는다. 원칙 옆에 한 줄씩 **근거**로 단다.\n\n"
              "| 표 | 안 |\n|---|---|\n| 번호 있는 발견 | 1 |\n\n- 수렴 규칙을 더한다. 발견 수에는 들어 있지 않다.\n\n## 8. 다음\n\n- 절 밖\n")
    rows = {"a-1": {"text": "번호 있는 발견", "step": "L1"}, "P-1": {"text": "논문 12편을 표에 넣는다.", "step": "L1"},
            "P-2": {"text": "원칙 옆에 한 줄씩 근거로 단다.", "step": "L2"}, "P-3": {"text": "수렴 규칙을 더한다. 발견 수에는 들어 있지 않다.", "step": "L2"}}
    done = {k: {"result": "fixed"} for k in rows}
    put(tmp / "p", {"report.md": report, "all.json": rows, "one-row.json": {"P-1": {"text": "논문 12편을 표에 넣는다. 원칙 옆에 한 줄씩 근거로 단다.", "step": "L1"}, "P-3": rows["P-3"]},
                    "numbered-only.json": {k: v for k, v in rows.items() if k in ("a-1", "P-1")},
                    "disp/L1.json": {k: done[k] for k in ("a-1", "P-1")}, "disp/L2.json": {k: done[k] for k in ("P-2", "P-3")},
                    "disp-short/L1.json": {k: done[k] for k in ("a-1", "P-1")}})
    ask = lambda table, *more: sh(SCRIPT, "promises", tmp / "p/report.md", tmp / "p" / table, "--section", "7", *more)
    got = ask("numbered-only.json")
    case("f1307-unnumbered-promise-exits-1", got[0] == 1 and got[1].count("번호 행 없음") == 2 and "원칙 옆에 한 줄씩" in got[1] and "수렴 규칙" in got[1] and "절 밖" not in got[1],
         "번호 행으로 옮기지 않은 산문 · 목록 약속이 남으면 exit 1(다른 절은 보지 않는다)", got)
    got = ask("all.json", "--disp", tmp / "p/disp")
    case("f1307-all-numbered-and-disposed-silent", got[0] == 0 and "PROMISES_OK" in got[1] and "처분 4/4" in got[1], "모두 옮기고 모두 처분하면 exit 0", got)
    got = ask("all.json", "--disp", tmp / "p/disp-short")
    case("f1307-promise-row-counted-in-disposition", got[0] == 1 and "처분 없음  P-2" in got[1] and "처분 없음  P-3" in got[1], "처분 검사가 약속 행도 센다", got)
    got = ask("one-row.json")
    case("f1307-two-promises-in-one-row-rejected", got[0] == 1 and "한 행에 약속 2개  P-1" in got[1], "한 행에 둘을 묶으면 하나가 빠져도 모른다", got)
    two = {"P-1": {"text": "가이드를 고친다.", "step": "L1"}, "P-2": {"text": "스킬 가이드를 고친다.", "step": "L1"}}
    put(tmp / "n", {"report.md": "## 7. 할 일\n\n- 가이드를 고친다.\n- 스킬 가이드를 고친다.\n", "both.json": two, "long.json": {"P-2": two["P-2"]}})
    nest = [sh(SCRIPT, "promises", tmp / "n/report.md", tmp / "n" / t, "--section", "7") for t in ("both.json", "long.json")]
    case("f1307-nested-promises-told-apart", nest[0][0] == 0 and nest[1][0] == 1 and nest[1][1].count("번호 행 없음  가이드를 고친다.") == 1,
         "한 약속이 다른 약속의 일부여도 따로 센다 — 바르게 나눈 표는 통과하고 빠진 짧은 약속은 걸린다", nest)
    got = sh(SCRIPT, "promises", tmp / "p/report.md", tmp / "p/all.json", "--section", "9")
    case("f1307-missing-section-unrun", got[0] == 2 and "UNRUN" in got[1], "없는 절은 통과가 아니라 exit 2", got)

    # ── conditions(F-1310) — 원문의 조건을 빼고 옮긴 다섯 꼴과, 조건을 살린 같은 문장 ──
    tag = " [arxiv preprint, 2026-01: 2601.00001]"
    five = {"표본": ("병렬의 이득은 1~5%p 였다", "On randomly drawn problems the gain is 1 to 5 points.", "On randomly drawn problems", "무작위로 뽑은 문제에서"),
            "난도": ("이득이 더 컸다", "The gain is larger for hard problems.", "for hard problems", "어려운 문제에서는"),
            "대상": ("코멘트의 40% 만 고쳐졌다", "40% of the comments generated by AI reviewers were fixed.", "generated by AI reviewers", "AI 리뷰어가 낸"),
            "횟수": ("바뀐 부분만 다시 본다", "Re-review the diff after the first few passes.", "after the first few passes", "처음 몇 번을 돈 뒤에는"),
            "조건절": ("에이전트를 늘리면 더 틀린다", "Adding agents hurts when shared facts mislead.", "when shared facts mislead", "공유 사실이 틀린 답을 가리키면")}
    c = tmp / "c"
    lost = {k: {"file": "guides/g.md", "sentence": s + tag, "source": src, "conditions": []} for k, (s, src, _, _) in five.items()}
    kept = {k: {"file": "guides/g.md", "sentence": f"{ko} {s}{tag}", "source": src, "conditions": [{"source": en, "ours": ko}]} for k, (s, src, en, ko) in five.items()}
    text = lambda rows: "머리\n" + "".join(r["sentence"] + "\n" for r in rows.values())
    put(c, {"base/guides/g.md": "머리\n", "lost/guides/g.md": text(lost), "kept/guides/g.md": text(kept), "lost.json": lost, "kept.json": kept, "none.json": {},
            "claimed.json": {k: dict(r, conditions=kept[k]["conditions"]) for k, r in lost.items()}})
    got = sh(SCRIPT, "conditions", c / "base", c / "lost", c / "lost.json")
    case("f1310-five-dropped-conditions-found", got[0] == 1 and "CONDITIONS_MISSING 5건" in got[1] and all(f"조건 누락({k})" in got[1] for k in five),
         "조건을 뺀 다섯 문장이 다섯 건(표본 · 난도 · 대상 · 횟수 · 조건절)", got)
    got = sh(SCRIPT, "conditions", c / "base", c / "kept", c / "kept.json")
    case("f1310-conditions-carried-silent", got[0] == 0 and "CONDITIONS_OK (칸 5 · 바뀐 출처 표기 5)" in got[1], "조건을 살린 같은 문장은 exit 0", got)
    got = sh(SCRIPT, "conditions", c / "base", c / "lost", c / "claimed.json")
    case("f1310-listed-but-not-in-sentence", got[0] == 1 and got[1].count("가 문장에 없다") == 5, "칸에만 적고 문장에서 빼면 걸린다", got)
    got = sh(SCRIPT, "conditions", c / "base", c / "kept", c / "none.json")
    case("f1310-new-source-line-without-row", got[0] == 1 and "CONDITIONS_MISSING 5건" in got[1], "새 출처 문장에 칸이 없으면 걸린다", got)
    got = sh(SCRIPT, "conditions", c / "base", c / "lost", c / "kept.json")
    case("f1310-rewritten-sentence-needs-new-row", got[0] == 1 and "문장을 고쳤으면 칸도 다시 쓰고" in got[1], "문장을 다시 고치면 옛 칸은 무효다", got)
    put(c, {"date/guides/g.md": text(kept).replace("2026-01:", "2026-02:")})
    got = sh(SCRIPT, "conditions", c / "kept", c / "date", c / "none.json")
    case("f1310-tag-only-refresh-silent", got[0] == 0 and "CONDITIONS_OK (칸 0 · 바뀐 출처 표기 0)" in got[1], "표기 안의 날짜만 고친 줄은 새 문장이 아니다", got)
    broken = put(c, {"broken.json": {"표본": dict(kept["표본"], conditions=["무작위"])}}) / "broken.json"
    odd = [sh(SCRIPT, "conditions", c / "kept", c / "kept", c / "kept.json"), sh(SCRIPT, "conditions", c / "base", c / "kept", broken)]
    case("f1310-nothing-to-check-is-not-pass", odd[0][0] == 2 and "UNRUN" in odd[0][1] and odd[1][0] == 3 and "입력 오류" in odd[1][1], "문서가 같으면 exit 2 · 칸 꼴이 틀리면 exit 3", odd)
finally:
    import shutil
    shutil.rmtree(tmp, ignore_errors=True)
print(f"STEP_CHECKS_{'FAIL ' + str(len(fails)) if fails else 'OK'}")
sys.exit(1 if fails else 0)
PY
rc=$?
case "$rc" in
  0|1|3) exit "$rc" ;;
  *) echo "SETUP python 이 0/1/3 밖으로 끝났다 (exit $rc)"; exit 3 ;;
esac
