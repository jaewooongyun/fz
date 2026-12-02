#!/usr/bin/env python3
# diff-parse: not-a-diff — PR 메타(JSON)와 워크플로 YAML 의 최상위 키만 읽는다. diff 줄을 읽지 않는다.
"""돌지 않은 pull_request 검사 신호 (F-766) — PR head 의 워크플로 가운데 이 PR 에서 돌았어야 할 것이 statusCheckRollup 에
없는지 **판정만** 한다.

왜: fork PR 은 pull_request 워크플로가 조용히 돌지 않을 수 있다(승인 대기 · 경로 필터 · 조건). 검사 목록에 실패가 없으니
리뷰가 'CI 통과' 로 읽혔다 — 돌지 않은 검사는 실패가 아니라 **부재**라서 rollup 만 보면 보이지 않는다. 기대 집합(워크플로
정의)과 관측 집합(rollup)을 대조해야 드러난다.

입력:
  --pr-json F      `gh pr view <N> --json statusCheckRollup,isCrossRepository` 응답. 없거나 못 읽으면 '확인 불가'
  --workflows DIR  PR head 의 `.github/workflows` 사본 — 바로 아래 *.yml · *.yaml 만 본다(GitHub 도 하위 폴더를 읽지 않는다).
                   폴더가 없으면 '확인 불가' — 기대 집합을 모르므로 '미실행 0' 으로 쓰지 않는다
  --out PATH       `${WORK_DIR}/evidence/ci-status.md`

대조:
  기대  최상위 `on:` 에 pull_request 또는 pull_request_target 이 있는 워크플로. 읽는 `on:` 꼴 — 스칼라(`on: pull_request`) ·
        흐름 목록(`on: [push, pull_request]`) · 블록 매핑(`pull_request:` 키) · 블록 목록(`- pull_request`).
        흐름 매핑(`on: {…}`) · 앵커 · `on:` 없음 · 블록 스칼라 `name:` 은 그 파일을 '확인 불가' 로 적는다 — 조용히 빼면 기대
        집합이 줄어 '미실행 0' 이 거짓 통과가 된다
        표시 이름 = 최상위 `name:` · 없으면 파일 경로 `.github/workflows/<파일>`(GitHub 이 그렇게 이름 붙인다)
  관측  rollup CheckRun 의 `workflowName`. ⛔ CheckRun `name` 은 **잡 이름**이다 — 대조에 쓰지 않는다(ISSUE-009)
  판정  기대 − 관측 = 미실행. 단
        · rollup 이 비지 않았는데 workflowName 이 있는 CheckRun 이 하나도 없으면(StatusContext 만 · workflowName 이 빈
          CheckRun 만) 귀속할 수 없다 — '확인 불가' 한 줄로 적고 미실행을 내지 않는다
        · workflowName 이 빈 CheckRun 이 이름 있는 실행과 섞여 있으면 미실행은 이름 있는 실행으로 내고, 미실행이 있을 때만
          그 CheckRun 마다 '확인 불가' 한 줄(미실행 워크플로의 검사일 수 있다). 미실행이 없으면 적지 않는다 — workflowName 이
          없는 외부 앱 검사가 늘 붙는 저장소에서 모든 PR 이 '확인 불가' 로 읽히지 않게
  ⚠️ 한계: pull_request_target 은 base 의 정의로 돈다 — head 사본으로 대조하므로 이 PR 이 그 워크플로를 고쳤다면 어긋날 수 있다.
     rollup 은 수집 시점 값이다 — 막 push 된 PR 에선 아직 생성 전인 검사가 미실행으로 보일 수 있다.
     같은 표시 이름의 워크플로가 둘이면 하나만 돌아도 둘 다 돈 것으로 센다.

출력(markdown) — 첫 줄이 요약이다(render 가 그대로 옮긴다):
  CI 신호: 미실행 <N> · 확인 불가 <M> · cross-repo <true|false|unknown>
  ## 미실행     `- <워크플로 이름> (<파일>) — 미실행(사유 후보: fork · 경로 필터 · 조건)`
  ## 확인 불가  `- <대상> — 확인 불가(<사유>)`

usage: ci_status.py --pr-json F --workflows DIR --out PATH
       ci_status.py --self-test
exit: 0 산출('확인 불가' 포함) · 1 self-test 실패 · 2 사용법 · 쓰기 실패(⛔ 통과 아님 — gather 는 이때 '확인 불가' 꼴을 직접 쓴다)
Python 3.9 stdlib 전용.
"""
import argparse
import contextlib
import io
import json
import os
import re
import sys
import tempfile

PR_EVENTS = ("pull_request", "pull_request_target")
UNRUN_WHY = "미실행(사유 후보: fork · 경로 필터 · 조건)"
# 최상위 · 블록 매핑 키 — 따옴표 키(`"on":`)도 받는다. 값은 `:` 뒤 공백 다음부터(없으면 빈 값 = 블록)
KEY = re.compile(r"""^(?:"([^"]*)"|'([^']*)'|([A-Za-z_][\w.-]*))[ \t]*:(?:[ \t]+(.*))?$""")
ITEM = re.compile(r"^-[ \t]+(.*)$")   # 블록 목록 항목 `- pull_request`


def scalar(v):
    """한 줄 스칼라 — 따옴표를 벗기고 따옴표 밖 ` #` 주석을 자른다. 블록 스칼라(`|` · `>`) · 앵커(`&` · `*`) · 태그(`!`)는 None."""
    v = (v or "").strip()
    if v[:1] in ('"', "'"):
        end = v.find(v[0], 1)
        return v[1:end] if end > 0 else None
    v = re.split(r"[ \t]#", v, 1)[0].strip()
    if v.startswith("#"):
        return ""
    if v[:1] in ("|", ">", "&", "*", "!"):
        return None
    return v


def key_of(m):
    return next(g for g in m.groups()[:3] if g is not None)


def parse_workflow(text):
    """(표시 이름 | None, 이벤트 집합, 사유) — 사유가 있으면 그 파일은 판정하지 않는다(확인 불가)."""
    lines = [ln.rstrip("\r") for ln in text.splitlines()]
    name, on_at = None, None
    for i, ln in enumerate(lines):
        if not ln.strip() or ln.lstrip().startswith("#") or ln[:1] in (" ", "\t") or ln in ("---", "..."):
            continue
        m = KEY.match(ln)
        if not m:
            continue
        k = key_of(m)
        if k == "name":
            name = scalar(m.group(4))
            if name is None:
                return None, set(), "최상위 name 이 블록 스칼라 · 앵커 꼴이다"
        elif k == "on":
            on_at = i
    if on_at is None:
        return name, set(), "최상위 on: 을 찾지 못했다"
    raw = (KEY.match(lines[on_at]).group(4) or "").strip()
    v = scalar(raw)
    if v is None or v.startswith("{"):
        return name, set(), "on: 꼴을 읽지 못했다(흐름 매핑 · 앵커 · 블록 스칼라)"
    if v.startswith("["):
        if not v.endswith("]") or "[" in v[1:] or "{" in v:
            return name, set(), "on: 흐름 목록을 읽지 못했다"
        return name, {scalar(x) for x in v[1:-1].split(",") if scalar(x)}, ""
    if v:
        return name, {v}, ""
    # 블록 — 다음 최상위 줄 앞까지. 첫 내용 줄의 들여쓰기가 이벤트 줄이다(더 깊은 줄은 이벤트 설정)
    events, indent = set(), None
    for ln in lines[on_at + 1:]:
        if not ln.strip() or ln.lstrip().startswith("#"):
            continue
        if ln[:1] not in (" ", "\t"):
            break
        lead = len(ln) - len(ln.lstrip(" \t"))
        if indent is None:
            indent = lead
        if lead != indent:
            continue
        body = ln.strip()
        it = ITEM.match(body)
        if it:
            ev = scalar(it.group(1))
        else:
            km = KEY.match(body)
            ev = key_of(km) if km else None
        if not ev:
            return name, set(), "on: 블록 줄을 읽지 못했다 — %r" % body[:60]
        events.add(ev)
    if not events:
        return name, set(), "on: 값이 비었다"
    return name, events, ""


def read_workflows(wf_dir):
    """(기대 [(표시 이름, 파일)], 확인 불가 줄) — pull_request · pull_request_target 워크플로만 기대한다."""
    expected, unknown = [], []
    for fn in sorted(os.listdir(wf_dir)):
        p = os.path.join(wf_dir, fn)
        if not (fn.endswith((".yml", ".yaml")) and os.path.isfile(p)):
            continue
        rel = ".github/workflows/" + fn
        try:
            with open(p, encoding="utf-8", errors="replace") as fh:
                name, events, why = parse_workflow(fh.read())
        except OSError as e:
            name, events, why = None, set(), "읽기 실패 — %s" % type(e).__name__
        if why:
            unknown.append("%s — 확인 불가(%s · 트리거를 모르면 기대 집합에서 뺄 수도 넣을 수도 없다)" % (rel, why))
        elif events & set(PR_EVENTS):
            expected.append((name or rel, rel))
    return expected, unknown


def load_pr(path):
    """(PR 메타 dict | None, 사유)"""
    try:
        with open(path, encoding="utf-8") as fh:
            d = json.load(fh)
    except (OSError, ValueError) as e:
        return None, "PR json 을 읽지 못했다(%s) — gh pr view statusCheckRollup 응답이 없다" % type(e).__name__
    if not isinstance(d, dict):
        return None, "PR json 이 객체가 아니다"
    return d, ""


def judge(pr_path, wf_dir):
    """(cross-repo, 미실행 [(이름, 파일)], 확인 불가 [줄], 기준 줄)"""
    d, err = load_pr(pr_path)
    cross = {True: "true", False: "false"}.get((d or {}).get("isCrossRepository"), "unknown")
    unknown = []
    rollup = (d or {}).get("statusCheckRollup")
    if err:
        unknown.append("statusCheckRollup — 확인 불가(%s)" % err)
    elif not isinstance(rollup, list):
        unknown.append("statusCheckRollup — 확인 불가(PR json 에 statusCheckRollup 배열이 없다)")
    if not os.path.isdir(wf_dir):
        unknown.append("워크플로 폴더 없음 — 확인 불가(PR head 의 .github/workflows 사본이 없다: head 에 폴더가 없거나 수집이 head 를 "
                       "읽지 못했다 · 기대 집합을 모른다)")
    if unknown:   # 입력 하나라도 없으면 대조하지 않는다 — 반쪽 대조는 '미실행' 을 지어낸다
        return cross, [], unknown, "기준: 대조하지 않았다(입력 없음)"
    expected, unknown = read_workflows(wf_dir)
    runs = [x for x in rollup if isinstance(x, dict) and x.get("__typename") == "CheckRun"]
    named = {x["workflowName"].strip() for x in runs if isinstance(x.get("workflowName"), str) and x["workflowName"].strip()}
    blank = [str(x.get("name") or "(이름 없음)") for x in runs
             if not (isinstance(x.get("workflowName"), str) and x["workflowName"].strip())]
    contexts = sum(1 for x in rollup if isinstance(x, dict) and x.get("__typename") == "StatusContext")
    basis = "기준: 기대 워크플로 %d개(pull_request · pull_request_target) · rollup CheckRun %d개(workflowName 있음 %d) · StatusContext %d개" % (
        len(expected), len(runs), len(runs) - len(blank), contexts)
    pending = [(n, f) for n, f in expected if n not in named]
    unrun = []
    if pending and rollup and not named:
        why = "rollup 에 StatusContext 만 있다" if not runs else "rollup 의 CheckRun 이 모두 workflowName 이 비었다"
        unknown.append("기대 워크플로 %d개(%s) — 확인 불가(%s · workflowName 으로 귀속할 CheckRun 이 없다)"
                       % (len(pending), " · ".join(n for n, _ in pending), why))
    elif pending:
        unrun = pending
        unknown += ["CheckRun `%s` — 확인 불가(workflowName 이 비었다 · 위 미실행 워크플로의 검사일 수 있다)" % b for b in blank]
    return cross, unrun, unknown, basis


def render(cross, unrun, unknown, basis):
    out = ["CI 신호: 미실행 %d · 확인 불가 %d · cross-repo %s" % (len(unrun), len(unknown), cross), "", basis, "", "## 미실행", ""]
    out += ["- %s (%s) — %s" % (n, f, UNRUN_WHY) for n, f in unrun] or ["(없음)"]
    out += ["", "## 확인 불가", ""]
    out += ["- " + u for u in unknown] or ["(없음)"]
    return "\n".join(out) + "\n"


def run(pr_json, workflows, out):
    text = render(*judge(pr_json, workflows))
    with open(out, "w", encoding="utf-8") as fh:
        fh.write(text)
    return text


# ── self-test ─────────────────────────────────────────────────
WF_BUILD = "name: Build\non: pull_request   # 스칼라\njobs:\n  compile:\n    name: Lint\n    runs-on: x\n"
WF_LINT = "name: \"Lint\"\n'on': [push, pull_request]\njobs:\n  lint:\n    runs-on: x\n"
WF_TARGET = ("# 이름 없는 워크플로 — 표시 이름은 파일 경로\non:\n  pull_request_target:\n    types: [opened]\n"
             "  push:\n    branches: [main]\njobs:\n  t:\n    runs-on: x\n")
WF_LIST = "name: Docs\non:\n  - push\n  - pull_request\njobs:\n  d:\n    runs-on: x\n"
WF_PUSH = "name: Deploy\non:\n  push:\n    branches: [main]\n  workflow_dispatch:\njobs:\n  pull_request:\n    runs-on: x\n"
WF_SET = {"build.yml": WF_BUILD, "lint.yaml": WF_LINT, "target.yml": WF_TARGET, "docs.yml": WF_LIST,
          "deploy.yml": WF_PUSH, "README.md": "name: X\non: pull_request\n"}


def cr(workflow, job="job"):
    return {"__typename": "CheckRun", "name": job, "workflowName": workflow, "status": "COMPLETED", "conclusion": "SUCCESS"}


def self_test():
    passed = total = 0

    def case(name, ok, detail=""):
        nonlocal passed, total
        total += 1
        passed += bool(ok)
        print(f"{name}: {'PASS' if ok else 'FAIL'}" + ("" if ok else f" — {detail}"))

    with tempfile.TemporaryDirectory() as t:
        seq = [0]

        def go(rollup, wf=None, cross=True, pr=None):
            """--workflows 사본 · PR json 을 만들고 CLI 경로(main)로 돌린다 → (첫 줄, 미실행 줄, 확인 불가 줄, 전문)."""
            seq[0] += 1
            d = os.path.join(t, "c%d" % seq[0])
            os.makedirs(d)
            wdir = os.path.join(d, "workflows")
            if wf is not None:
                os.makedirs(wdir)
                for fn, body in wf.items():
                    with open(os.path.join(wdir, fn), "w", encoding="utf-8") as fh:
                        fh.write(body)
            pj = os.path.join(d, "pr.json")
            with open(pj, "w", encoding="utf-8") as fh:
                fh.write(pr if pr is not None else json.dumps({"statusCheckRollup": rollup, "isCrossRepository": cross}))
            out = os.path.join(d, "ci-status.md")
            with contextlib.redirect_stdout(io.StringIO()):   # 셀 줄만 남긴다(CLI 요약 줄은 산출물 첫 줄로 본다)
                rc = main(["--pr-json", pj, "--workflows", wdir, "--out", out])
            text = open(out, encoding="utf-8").read() if os.path.isfile(out) else ""
            sect, rows = None, {"미실행": [], "확인 불가": []}
            for ln in text.splitlines():
                if ln.startswith("## "):
                    sect = ln[3:].strip()
                elif ln.startswith("- ") and sect in rows:
                    rows[sect].append(ln)
            return rc, (text.splitlines() or [""])[0], rows["미실행"], rows["확인 불가"], text

        everything = [cr("Build", "compile"), cr("Lint"), cr(".github/workflows/target.yml"), cr("Docs")]
        # ① rollup 에 없는 pull_request 워크플로 → 미실행 줄. on: 네 꼴(스칼라 · 흐름 목록 · 블록 매핑 · 블록 목록) · 이름 없음 → 경로.
        #    push 전용(Deploy — 잡 이름이 pull_request 여도 트리거가 아니다) · .yml 아닌 파일(README.md)은 기대가 아니다
        rc, head, un, uk, _ = go([cr("Build", "compile")], WF_SET)
        want = ["- Docs (.github/workflows/docs.yml) — " + UNRUN_WHY, "- Lint (.github/workflows/lint.yaml) — " + UNRUN_WHY,
                "- .github/workflows/target.yml (.github/workflows/target.yml) — " + UNRUN_WHY]
        case("ci-unrun-listed", rc == 0 and head == "CI 신호: 미실행 3 · 확인 불가 0 · cross-repo true" and sorted(un) == sorted(want) and not uk,
             f"rc {rc} · {head!r} · 미실행 {un} · 확인 불가 {uk}")
        # ② 모두 있으면 미실행 0줄 · 확인 불가 0줄(대기 · 실패 결론도 '돌았다')
        rc, head, un, uk, text = go(everything[:3] + [dict(cr("Docs"), status="QUEUED", conclusion=None)], WF_SET, cross=False)
        case("ci-all-present", rc == 0 and head == "CI 신호: 미실행 0 · 확인 불가 0 · cross-repo false" and not un and not uk
             and "기대 워크플로 4개" in text, f"rc {rc} · {head!r} · 미실행 {un} · 확인 불가 {uk}")
        # ③ workflows 폴더 없음 → 확인 불가(미실행 0 의 깨끗한 꼴이 아니다)
        rc, head, un, uk, _ = go([cr("Build")], None, pr=json.dumps({"statusCheckRollup": []}))
        case("ci-no-workflows-unknown", rc == 0 and head == "CI 신호: 미실행 0 · 확인 불가 1 · cross-repo unknown" and not un
             and len(uk) == 1 and "워크플로 폴더 없음" in uk[0], f"rc {rc} · {head!r} · 확인 불가 {uk}")
        # ④ 대조 키 = workflowName. 잡 이름이 다른 워크플로의 표시 이름(Lint)과 같아도 그 워크플로를 돈 것으로 보지 않는다 ·
        #    잡 이름이 표시 이름과 달라도(compile ≠ Build) workflowName 이 같으면 돌았다
        rc, head, un, uk, _ = go([cr("Build", "compile"), cr("Static", "Lint")], {"build.yml": WF_BUILD, "lint.yaml": WF_LINT})
        case("ci-workflowname-key", rc == 0 and head.startswith("CI 신호: 미실행 1 · 확인 불가 0") and len(un) == 1
             and un[0].startswith("- Lint (") and not uk, f"{head!r} · 미실행 {un} · 확인 불가 {uk}")
        # ⑤ StatusContext 만 → 확인 불가(미실행을 지어내지 않는다)
        sc = [{"__typename": "StatusContext", "context": "ci/external", "state": "SUCCESS"}]
        rc, head, un, uk, _ = go(sc, {"build.yml": WF_BUILD})
        case("ci-statuscontext-only-unknown", rc == 0 and head.startswith("CI 신호: 미실행 0 · 확인 불가 1") and not un
             and len(uk) == 1 and "StatusContext 만" in uk[0], f"{head!r} · 미실행 {un} · 확인 불가 {uk}")
        # ⑥ workflowName 이 빈 CheckRun — (a) 이름 있는 실행과 섞임 + 미실행 있음 → 미실행 + 그 CheckRun 확인 불가 줄
        #    (b) 전부 빈 workflowName → 귀속 불가 한 줄 · 미실행 0 (c) 미실행이 없으면 외부 앱 검사로 보고 적지 않는다
        two = {"build.yml": WF_BUILD, "lint.yaml": WF_LINT}
        a = go([cr("Build", "compile"), cr("", "lint-job")], two)
        b = go([cr("", "compile"), {"__typename": "CheckRun", "name": "lint-job", "workflowName": None}], two)
        c = go([cr("Build"), cr("Lint"), cr("", "external-app")], two)
        case("ci-empty-workflowname-unknown",
             a[1].startswith("CI 신호: 미실행 1 · 확인 불가 1") and len(a[3]) == 1 and "`lint-job`" in a[3][0]
             and b[1].startswith("CI 신호: 미실행 0 · 확인 불가 1") and "workflowName 이 비었다" in (b[3] or [""])[0]
             and c[1].startswith("CI 신호: 미실행 0 · 확인 불가 0"),
             f"섞임 {a[1]!r} {a[3]} · 전부 빈 {b[1]!r} {b[3]} · 미실행 없음 {c[1]!r} {c[3]}")
        # ⑦ PR json 을 못 읽음(gh 실패) → 확인 불가 · cross-repo unknown(gather 가 응답 없이 부르는 경로)
        rc, head, un, uk, _ = go(None, two, pr="{not json")
        case("ci-prjson-unreadable-unknown", rc == 0 and head == "CI 신호: 미실행 0 · 확인 불가 1 · cross-repo unknown" and not un
             and "PR json 을 읽지 못했다" in (uk or [""])[0], f"{head!r} · 확인 불가 {uk}")
        # ⑧ 트리거를 못 읽는 파일(흐름 매핑 · on: 없음)은 조용히 빠지지 않고 확인 불가 — 빠지면 '미실행 0' 이 거짓 통과가 된다
        odd = {"flow.yml": "name: Flow\non: {pull_request: {branches: [main]}}\n", "noon.yml": "name: NoOn\njobs: {}\n"}
        rc, head, un, uk, _ = go([cr("Build")], odd)
        case("ci-trigger-unparsed-unknown", head.startswith("CI 신호: 미실행 0 · 확인 불가 2") and not un
             and any("flow.yml" in u for u in uk) and any("noon.yml" in u for u in uk), f"{head!r} · 확인 불가 {uk}")
    print(f"self-test {passed}/{total} passed")
    return 0 if passed == total else 1


def main(argv):
    ap = argparse.ArgumentParser(description="돌지 않은 pull_request 검사 신호 (F-766)")
    ap.add_argument("--pr-json")
    ap.add_argument("--workflows")
    ap.add_argument("--out")
    ap.add_argument("--self-test", action="store_true")
    a = ap.parse_args(argv)
    if a.self_test:
        return self_test()
    if not (a.pr_json and a.workflows and a.out):
        ap.error("--pr-json · --workflows · --out 필수")
    try:
        text = run(a.pr_json, a.workflows, a.out)
    except OSError as e:
        print("⛔ ci-status 를 쓰지 못했다: %s — %s" % (a.out, e), file=sys.stderr)
        return 2
    print(text.splitlines()[0])
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
