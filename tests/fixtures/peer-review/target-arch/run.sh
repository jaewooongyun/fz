#!/bin/bash
# diff-parse: not-a-diff — 이 러너는 diff 줄을 읽지 않는다. input/diff.patch 는 review_merge · render_review(diff_anchors)에 넘기는 입력일 뿐이다.
# 목표 구조(`## 목표 구조`) 피어 리뷰 끝-끝 — review_brief check → review_merge → check_comment_worthy → render_review 를 한 WORK_DIR 에서 잇는다.
# 각 스크립트의 self-test 는 함수 단위다 — 이 러너는 실제 CLI 를 실제 산출물로 이어 붙여 그 사이 계약(해시 결속 · sha 하나 · 병합본 id)을 본다.
#   모드 1  Tier 2 · 목표 선언 — 병합 holdReasons 합 = evidenceUnverified · 검사기 exit 0 · 렌더 exit 0 · 게시 body 에 내부 줄(판정 줄 · CI 신호 ·
#           교차 모델 판정 · 목표 구조 노트)이 없고 리포트에는 있다
#   모드 2  같은 WORK_DIR 에서 구조 이슈 하나만 targetFit follows → 검사기 exit 1 · `targetFit follows` 위반 한 줄
#   모드 3  큐레이션 없는 렌더(--no-curate 경로 = excluded 키 없음 · --require-curation 없이) + 빈 axisCoverage → exit 1 · 파일 0
#   모드 4  옛 실행 산출물 무시 — curate.swarmFiles 밖 swarm 의 upheld 는 커버리지가 아니다 · candidates 밖 옛 병합본은 렌더가 읽지 않는다
#   모드 5  목표 절 없음 · Tier 0 — 지금 렌더러 산출물 넷이 기능 전 렌더러(HEAD)의 산출물(expected/tier0/)과 바이트 같다
# 입력은 input/(Tier 2 WORK_DIR 원본) · stale/(옛 실행 산출물) · input-tier0/(모드 5) — 러너가 임시 폴더에 복사해 쓴다(원본은 고치지 않는다).
# exit: 0 전건 통과 / 1 단언 실패(FAIL 줄) / 2 실행 불가(`UNRUN:` 줄 — 스크립트 · 입력 부재)
set -uo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$HERE/../../../.."
for f in scripts/review_brief.py scripts/review_merge.py scripts/check_comment_worthy.py scripts/render_review.py; do
  [ -f "$ROOT/$f" ] || { echo "UNRUN: $f 없음"; exit 2; }
done
for f in input/review.json input/lens-result.json input/diff.patch stale/merged-old.json stale/swarm-0.json input-tier0/review.json expected/tier0/review-report.md; do
  [ -f "$HERE/$f" ] || { echo "UNRUN: fixture 입력 $f 없음"; exit 2; }
done
SCRATCH="$(mktemp -d)" || { echo "UNRUN: 임시 폴더를 만들지 못했다"; exit 2; }
trap 'rm -rf "$SCRATCH"' EXIT
cd "${TMPDIR:-/tmp}" || { echo "UNRUN: TMPDIR 로 옮기지 못했다"; exit 2; }
export GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_NOSYSTEM=1
python3 - "$ROOT" "$HERE" "$SCRATCH" <<'PY'
import json, os, shutil, subprocess, sys

root, here, scratch = (os.path.realpath(p) for p in sys.argv[1:4])
S = os.path.join(root, "scripts")
CWD = os.environ.get("TMPDIR") or "/tmp"   # 스크립트는 자기 위치로 형제를 찾는다 — cwd 는 저장소 밖
TSHA = "ab12" * 10                          # 리뷰 대상 — 트리 폴더 이름 · target.sha · pr.headSha · swarm 행 sha · evidence @sha 가 모두 이 값
TREE = f"swarm-tree-{TSHA}"
OUTS = ("review-report.md", "pr-comments.md", "render-preview.json", "payload.json")
RECENT_SLOT = "@RECENT_UNRUN_LINE@"         # input/review.json 의 자리표시 — 러너가 recent 판정 불가 도구 줄로 바꾼다
STALE_NOTE = "- 낡은 닻 `src/legacy/Gone.swift`"
fails = []


def check(name, ok, detail=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else f" — {detail}"))
    if not ok:
        fails.append(name)
    return ok


def py(script, *args, env=None):
    r = subprocess.run([sys.executable, os.path.join(S, script), *map(str, args)], cwd=CWD, capture_output=True, text=True,
                       env=dict(os.environ, **(env or {})))
    return r.returncode, r.stdout, r.stderr


def jload(p):
    with open(p, encoding="utf-8") as fh:
        return json.load(fh)


def jdump(p, obj):
    with open(p, "w", encoding="utf-8") as fh:
        json.dump(obj, fh, ensure_ascii=False, indent=1)
        fh.write("\n")


def read(p):
    with open(p, encoding="utf-8") as fh:
        return fh.read()


def edit_review(w, fn):
    p = os.path.join(w, "review.json")
    r = jload(p)
    fn(r)
    jdump(p, r)


def copy_wd(src, name):
    dst = os.path.join(scratch, name)
    shutil.copytree(src, dst, ignore=shutil.ignore_patterns("out"))
    return dst


def violations(stdout):
    return [l.strip()[2:] for l in stdout.splitlines() if l.strip().startswith("✗ ")]


def render(w, *extra):
    out = os.path.join(w, "out")
    rc, so, se = py("render_review.py", "--review", os.path.join(w, "review.json"), "--diff", os.path.join(w, "diff.patch"),
                    "--out-dir", out, *extra)
    files = {f: open(os.path.join(out, f), "rb").read() for f in OUTS if os.path.isfile(os.path.join(out, f))}
    left = sorted(os.listdir(out)) if os.path.isdir(out) else []
    return rc, se, files, left


def internal_blocks_removed(report):
    """리포트에서 내부 줄을 걷은 꼴 — 판정 줄 · CI 신호(각각 뒤 빈 줄) · 교차 모델 판정(뒤 빈 줄) · `## 목표 구조 노트` 절 전체."""
    lines, out, skip, k = report.split("\n"), [], False, 0
    while k < len(lines):
        ln = lines[k]
        if ln.startswith("## "):
            skip = ln == "## 목표 구조 노트"
        if skip:
            k += 1
            continue
        if ln.startswith("결함 ") and " · 판정 안 한 축 " in ln or ln.startswith("CI 신호: ") or ln.startswith("**교차 모델 판정** — "):
            k += 2 if k + 1 < len(lines) and lines[k + 1] == "" else 1
            continue
        out.append(ln)
        k += 1
    return "\n".join(out)


def main():
    # ── 모드 5 — 목표 절 없음 · Tier 0 · 기능 전 렌더러와 바이트 대조 ────────────────────────
    # expected/tier0/ 는 한 번 만들어 둔 파일이다(이 러너는 git 을 돌리지 않는다). 만든 방법:
    #   git -C <플러그인 루트> archive 4f80516de80361b94bc68a0bc459db0a55667683 scripts skills | tar -x -C <임시>
    #   cp -R input-tier0 <임시>/w && python3 <임시>/scripts/render_review.py --review <임시>/w/review.json --diff <임시>/w/diff.patch \
    #     --out-dir <임시>/w/out --require-curation       (cwd = $TMPDIR · 다른 폴더 두 곳에 렌더해 바이트가 같음 — 경로가 산출물에 없다)
    #   → <임시>/w/out 의 산출물 넷을 expected/tier0/ 로 복사. 그 커밋의 검사기도 같은 review.json 을 exit 0 으로 받았다.
    # input-tier0/merged.json 은 지금 review_merge.py(--gpt-unavailable)로 한 번 만들어 고정한 것이다 — 렌더러만 대조하려고 런타임에 다시 만들지 않는다.
    w5 = copy_wd(os.path.join(here, "input-tier0"), "t0")
    rc, se, got, _ = render(w5, "--require-curation")
    diff5 = [f for f in OUTS if got.get(f) != open(os.path.join(here, "expected", "tier0", f), "rb").read()]
    check("모드5 tier0-unchanged — 목표 절 없는 관점 · Tier 0 입력의 렌더 산출물 넷이 기능 전 렌더러(expected/tier0/)와 바이트 같다",
          rc == 0 and not diff5, f"exit {rc} · 다른 파일 {diff5} · {se.strip()[-200:]}")

    # ── 모드 1 — Tier 2 · 목표 선언 · merge → check → render ─────────────────────────────
    w1 = copy_wd(os.path.join(here, "input"), "t2")
    tree = os.path.join(w1, TREE)
    # Workflow 반환 = 렌즈 결과 + 받은 의도 글 그대로(inputEcho) — 바이트로 intent-context.md 와 같아야 브리프 결속이 선다
    lens = jload(os.path.join(w1, "lens-result.json"))
    lens["inputEcho"] = {"intentContext": read(os.path.join(w1, "intent-context.md"))}
    jdump(os.path.join(w1, "workflow-result.json"), lens)
    # 최근 추가 창을 못 재는 자리 — 이력 없는 폴더에 recent 를 돌려 도구가 찍은 '판정 불가' 줄을 conventionBasis note 에 옮긴다
    nohist = os.path.join(scratch, "nohist")
    os.mkdir(nohist)
    rec = os.path.join(w1, "target-ref", "recent-additions.tsv")   # gather 와 같은 자리 — 실패 표지(.unrun)를 검사기가 note 와 대조한다(F-780 M3)
    rc, _, se = py("review_brief.py", "recent", "--repo", nohist, "--base", "HEAD", "--months", "6", "--out", rec,
                   env={"GIT_CEILING_DIRECTORIES": scratch})
    line = next((l for l in se.splitlines() if l.startswith("review_brief: 판정 불가 — ")), None)
    slot = jload(os.path.join(w1, "review.json"))["issues"][0]["conventionBasis"].get("note")
    check("모드1 recent-unrun-line — 이력 없는 저장소의 recent 는 exit 2 · `review_brief: 판정 불가 — …` 줄 · 출력 파일 없음"
          f"(그 줄을 A1 conventionBasis.note 의 자리표시 {RECENT_SLOT} 에 넣는다)",
          rc == 2 and line is not None and not os.path.exists(rec) and os.path.isfile(rec + ".unrun") and slot == RECENT_SLOT,
          f"exit {rc} · note {slot!r} · {se.strip()[-200:]}")
    edit_review(w1, lambda r: r["issues"][0]["conventionBasis"].update(note=f"최근 창 못 잼 — 도구 줄:\n{line or '(없음)'}"))

    rc, so, se = py("review_brief.py", "check", "--perspective", os.path.join(w1, "review-perspective.md"), "--intent", os.path.join(w1, "intent-context.md"),
                    "--tree", tree, "--out", os.path.join(w1, "evidence", "brief-check.json"))
    bc = jload(os.path.join(w1, "evidence", "brief-check.json")) if os.path.isfile(os.path.join(w1, "evidence", "brief-check.json")) else {}
    check("모드1 brief-check — exit 0 · targetDeclared true · verdict ok · 대칭 ok · 낡은 닻 = src/legacy/Gone.swift · 트리 sha = 대상",
          rc == 0 and bc.get("targetDeclared") is True and bc.get("verdict") == "ok" and bc.get("symmetry") == "ok"
          and bc.get("stale") == ["src/legacy/Gone.swift"] and (bc.get("inputs") or {}).get("targetSha") == TSHA,
          f"exit {rc} · {json.dumps({k: bc.get(k) for k in ('targetDeclared', 'verdict', 'symmetry', 'stale')}, ensure_ascii=False)} · {se.strip()[-160:]}")

    rc, so, se = py("review_merge.py", "--claude", os.path.join(w1, "workflow-result.json"), "--gpt", os.path.join(w1, "gpt-independent", "independent-review.json"),
                    "--diff", os.path.join(w1, "diff.patch"), "--tree", tree, "--out", os.path.join(w1, "merged.json"))
    mg = jload(os.path.join(w1, "merged.json")) if rc == 0 else {}
    sm = mg.get("summary") or {}
    hr = sm.get("holdReasons") or {}
    check("모드1 merge-hold-reasons — exit 0 · summary.holdReasons 합 = evidenceUnverified = 1(claude:C3 quoteMismatch 하나)",
          rc == 0 and isinstance(hr, dict) and sum(hr.values()) == sm.get("evidenceUnverified") == 1 and hr.get("quoteMismatch") == 1,
          f"exit {rc} · evidenceUnverified {sm.get('evidenceUnverified')} · holdReasons {hr} · {se.strip()[-200:]}")
    cand = {c.get("id"): c for c in mg.get("candidates") or []}
    c1, c2, c3 = cand.get("claude:C1") or {}, cand.get("claude:C2") or {}, cand.get("claude:C3") or {}
    both = [g for g in mg.get("groups") or [] if sorted(g.get("members") or []) == ["claude:C1", "gpt:G1"]]
    check("모드1 merge-paths — 다른 워크트리 절대 경로는 diff 경로로 벗긴다(pathWarnings 0 · gpt:G1 과 한 그룹 both) · 맨 글 `Ref.swift:7` 출처의 인용은 "
          "head 트리에서 확인 · 맞지 않는 인용은 hold",
          c1.get("file") == "src/feature/ListView.swift" and str(c1.get("fileAsGiven") or "").startswith("/") and sm.get("pathWarnings") == 0
          and len(both) == 1 and both[0].get("attribution") == "both"
          and c2.get("evidenceVerified") is True and c2.get("evidenceNote") == "head 트리에서 확인(hunk 밖)"
          and c3.get("evidenceVerified") is False and c3.get("holdReason") == "quoteMismatch",
          json.dumps({k: {f: v.get(f) for f in ("file", "fileAsGiven", "evidenceVerified", "evidenceNote", "holdReason")} for k, v in
                      (("C1", c1), ("C2", c2), ("C3", c3))}, ensure_ascii=False) + f" · groups {mg.get('groups')}")

    ready = rc == 0 and bool(bc)
    rc, so, se = py("check_comment_worthy.py", os.path.join(w1, "review.json"))
    check("모드1 validator-ok — Tier 2 목표 선언 리뷰(deviates · recent unavailable + 도구 줄 · crossModel abstain · 목록 swarm upheld)는 exit 0 · 위반 0",
          rc == 0 and not violations(so), f"exit {rc} · {violations(so)[:3]} · {se.strip()[-160:]}")
    rc, se, r1, left = render(w1, "--require-curation")
    check("모드1 render-ok — --require-curation 렌더 exit 0 · 산출물 넷", rc == 0 and sorted(r1) == sorted(OUTS), f"exit {rc} · {left} · {se.strip()[-200:]}")
    rep = r1.get("review-report.md", b"").decode("utf-8")
    body = json.loads(r1["payload.json"]).get("body", "") if "payload.json" in r1 else ""
    marks = {"판정 줄": "판정 안 한 축", "CI 신호": "CI 신호: 미실행 0", "교차 모델 판정": "**교차 모델 판정** — abstain", "목표 구조 노트": "## 목표 구조 노트",
             "낡은 닻 줄": STALE_NOTE}
    in_rep = [k for k, m in marks.items() if m in rep]
    in_body = [k for k, m in marks.items() if m in body]
    check("모드1 posted-excludes-internal — 내부 줄(판정 줄 · CI 신호 · 교차 모델 판정 · 목표 구조 노트)은 리포트에만 있고 게시 body 에는 없다",
          in_rep == list(marks) and not in_body and "<!-- fz-review:A1 -->" in body and "## 축 판정" in body,
          f"리포트에 {in_rep} · body 에 {in_body}")
    check("모드1 posted-rest-identical — 게시 body = 리포트에서 내부 줄만 걷은 꼴(다른 줄은 그대로)",
          bool(body) and body == internal_blocks_removed(rep), f"body {len(body)}자 · 걷은 리포트 {len(internal_blocks_removed(rep))}자")

    if not ready:
        check("모드2~4 — 모드 1 WORK_DIR(brief-check · merged.json)을 만들지 못해 돌지 않았다", False, "위 모드1 FAIL 을 먼저 본다")
    else:
        # ── 모드 2 — 반대 경우: 구조 이슈 하나만 targetFit follows ─────────────────────────
        w2 = copy_wd(w1, "follows")
        edit_review(w2, lambda r: r["issues"][0].update(targetFit="follows"))
        rc, so, se = py("check_comment_worthy.py", os.path.join(w2, "review.json"))
        v = violations(so)
        check("모드2 follows-violation — A1 targetFit follows 하나만 바꾸면 exit 1 · 위반 한 줄 `targetFit follows`",
              rc == 1 and len(v) == 1 and "A1: targetFit follows" in v[0], f"exit {rc} · 위반 {v}")

        # ── 모드 3 — 큐레이션 없는 렌더 + 빈 axisCoverage ──────────────────────────────────
        w3 = copy_wd(w1, "nocurate")
        edit_review(w3, lambda r: r.pop("excluded"))
        rc0, se0, got0, _ = render(w3)
        edit_review(w3, lambda r: r.update(axisCoverage=[]))
        rc, se, got, left = render(w3)
        check("모드3 no-curate-empty-axis — excluded 없는 렌더(--require-curation 없음)도 빈 axisCoverage 가 병합본 축 행을 지우면 exit 1 · 파일 0 "
              "(같은 리뷰에서 키를 빼면 exit 0)",
              rc == 1 and "axisCoverage" in se and left == [] and rc0 == 0 and sorted(got0) == sorted(OUTS),
              f"빈 축 exit {rc} · 남은 파일 {left} · {se.strip()[-200:]} · 키 없음 exit {rc0} · {se0.strip()[-120:]}")

        # ── 모드 4 — 옛 실행 산출물 무시 ──────────────────────────────────────────────────
        w4 = copy_wd(w1, "stale-swarm")
        sw = jload(os.path.join(w4, "curate", "swarm-1.json"))
        for row in sw["table"]:
            row["findings"] = [f for f in row["findings"] if not f["title"].startswith("A2:")]
        jdump(os.path.join(w4, "curate", "swarm-1.json"), sw)
        shutil.copy(os.path.join(here, "stale", "swarm-0.json"), os.path.join(w4, "curate", "swarm-0.json"))   # 같은 sha 의 `A2: upheld` — 목록 밖
        rc, so, se = py("check_comment_worthy.py", os.path.join(w4, "review.json"))
        v = violations(so)
        edit_review(w4, lambda r: r["curate"]["swarmFiles"].append("curate/swarm-0.json"))
        rcl, sol, _ = py("check_comment_worthy.py", os.path.join(w4, "review.json"))
        check("모드4 swarm-unlisted-ignored — curate.swarmFiles 밖 파일의 `A2: upheld` 는 커버리지가 아니다(exit 1 · A2 위반 한 줄) · 목록에 넣으면 exit 0",
              rc == 1 and len(v) == 1 and "A2:" in v[0] and "upheld" in v[0] and rcl == 0 and not violations(sol),
              f"목록 밖 exit {rc} · 위반 {v} · 목록 안 exit {rcl} · {violations(sol)[:2]}")

        w4b = copy_wd(w1, "stale-merged")
        shutil.copy(os.path.join(here, "stale", "merged-old.json"), os.path.join(w4b, "merged-old.json"))
        rc, se, got, _ = render(w4b, "--require-curation")
        same = [f for f in OUTS if got.get(f) == r1.get(f)]
        w4c = copy_wd(w4b, "stale-merged-listed")   # 양성 대조 — 같은 파일을 candidates 에 넣으면 그 축 행이 리포트에 실린다
        edit_review(w4c, lambda r: (r["candidates"].append("merged-old.json"),
                                    r["excluded"].append({"id": "claude:OLD1", "what": "지난 실행의 후보", "code": "E1", "reason": "지난 실행의 후보다",
                                                         "cannotJudge": "지난 실행의 트리라 지금 코드로 정해지지 않는다"})))
        rcc, sec, gotc, _ = render(w4c, "--require-curation")
        legacy = ["legacy-axis" in g.get("review-report.md", b"").decode("utf-8") for g in (got, gotc)]
        check("모드4 merged-unlisted-ignored — candidates 밖 옛 병합본(merged-old.json)이 있어도 렌더 산출물 넷이 없을 때와 바이트 같다"
              "(candidates 에 넣으면 그 `legacy-axis` 행이 리포트에 실린다)",
              rc == 0 and same == list(OUTS) and rcc == 0 and legacy == [False, True],
              f"exit {rc} · 같은 파일 {same} · {se.strip()[-160:]} · 대조 exit {rcc} · legacy-axis 실림(목록 밖 · 목록 안) {legacy} · {sec.strip()[-160:]}")



try:
    main()
except Exception:   # noqa: BLE001 — 입력 · 산출물 모양이 어긋나 러너가 끝까지 못 갔다 — 통과도 단언 실패도 아니다
    import traceback
    traceback.print_exc()
    print("UNRUN: 러너 예외 — 위 traceback(입력 · 산출물 모양이 바뀌었다)")
    sys.exit(2)
print(f"target-arch: {'PASS' if not fails else 'FAIL'}" + (f" — 실패 {len(fails)}건" if fails else ""))
sys.exit(1 if fails else 0)
PY
rc=$?
case $rc in
  0|1|2) exit $rc ;;
  *) echo "UNRUN: 러너 본문이 예상 밖 종료 코드 $rc 로 끝났다"; exit 2 ;;
esac
