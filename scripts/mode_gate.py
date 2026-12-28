#!/usr/bin/env python3
# diff-parse: hunk-state — hunk 판독은 scripts/risk_scan.py 의 added_lines_by_file 에 맡긴다 · 파일 목록은 `git apply --numstat`
"""다른 눈 판정 — 만든 쪽이 아닌 검증자를 몇 명 붙일지 diff 에서 정한다. 워커에 넘길 effort 와 피어 리뷰의 깊이도 여기서 읽는다.

규칙(정본 modules/mode-gate.md): 만들지 않은 쪽이 늘 한 번 본다(eyes 1). 제품 코드가 새 타입 · 공개 표면 · 모듈 경계 · 동시성을
바꾸면 구조를 보는 눈을 하나 더 붙인다(eyes 2). 크기는 보지 않는다 — 줄 수는 놓친 지적의 종류를 말해 주지 않았다.
⛔ 모르는 언어와 측정 실패는 1 로 떨어뜨리지 않는다 — 신호를 읽지 못한 것은 신호가 없는 것이 아니다(2 로 올린다).
⛔ 이동 · 개명은 새 신호가 아니다 — 지운 줄에 같은 선언이 있으면 상쇄한다.

사용:
  mode_gate.py eyes --diff PATCH [--recheck]   --recheck = 고친 뒤 재확인: 제품 코드가 안 바뀌었으면 0 · 바뀌었으면 1
  mode_gate.py lead-effort
  mode_gate.py depth --options='사용자 옵션 줄' --work-dir W   피어 리뷰의 깊이(modules/peer-review-tiers.md § 깊이 선택) — W/tier.txt 를 쓴다
  mode_gate.py --self-test

출력(stdout JSON): eyes = {skill, eyes: 0|1|2, reasons[], files: {code, test, doc, data}, effort} · lead-effort = {skill, effort}
  depth = {skill, tier: 1|3, why, notice: 없어진 인자 알림|null}
  effort = {value, source: transcript|env|none, note?, override?} — 띄우는 콜마다 넘길 값(value 가 null 이면 넘기지 않는다)
exit: 0 성공 · 2 UNRUN 측정 불가(eyes 2 로 올려 낸다) · 10 입력 오류(인자 · 파일 없음 — reasons 에 사유 · eyes 는 숫자를 내지 않는다)
"""
from __future__ import annotations

import argparse
import contextlib
import importlib.util
import io
import json
import os
import re
import subprocess
import sys
import tempfile
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RISK_SCAN = ROOT / "scripts" / "risk_scan.py"
OK, UNRUN, BAD_INPUT = 0, 2, 10
EFFORTS = ("low", "medium", "high", "xhigh", "max")

# ── 파일 종류 ─────────────────────────────────────────────────────────────────
KNOWN = {".swift", ".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs", ".py", ".sh", ".bash", ".zsh"}   # 아래 신호 규칙이 읽는 언어 — .kt · .java 는 공개 표면을 읽지 못해 넣지 않는다(모르는 언어 = 2)
DATA = {".json", ".jsonl", ".yml", ".yaml", ".plist", ".strings", ".stringsdict", ".xcstrings", ".xcconfig", ".pbxproj", ".xcscheme", ".entitlements",
        ".resolved", ".lock", ".toml", ".ini", ".cfg", ".csv", ".tsv", ".xml", ".html", ".css", ".svg", ".png", ".jpg", ".jpeg", ".gif", ".webp",
        ".pdf", ".ttf", ".otf", ".storyboard", ".xib", ".mp4", ".mov", ".patch", ".diff", ".snap", ".properties", ".pro", ".sql", ".graphql", ""}
DOC = {".md", ".markdown", ".txt", ".rst", ".adoc"}
INSTRUCTION = re.compile(r"(?:^|/)(?:skills|gpt-skills|agents|modules|commands|rules|workflows|templates)/|(?:^|/)(?:CLAUDE|AGENTS|SKILL)\.md$")   # 모델이 따르는 문서는 제품이다

# ── 구조 신호 (추가 줄에서 읽고, 지운 줄의 같은 선언은 상쇄) ─────────────────────
MODS = r"(?:(?:public|open|package|internal|final|indirect|nonisolated|static|abstract|sealed|data|export|default|declare)\s+)*"
TYPE_DECL = re.compile(r"^\s*(?:@\S+\s+)*" + MODS + r"(class|struct|enum|protocol|actor|interface|object|record)\s+(?:class\s+)?([A-Z_]\w*)"
                       r"|^\s*(?:export\s+)?(type)\s+([A-Z]\w*)\s*[=<]")   # private 타입은 파일 안 사정이라 세지 않는다
PUBLIC = re.compile(r"\b(?:public|open|package)\s+(?:[\w@]+(?:\([^)]*\))?\s+)*(?:func|var|let|init|class|struct|enum|protocol|actor|typealias|subscript|extension|static)\b"
                    r"|^\s*export\s+(?:default|async|function|const|let|var|class|interface|type|enum|namespace|declare|abstract|\{|\*)")
MANIFEST = re.compile(r"(?:^|/)(?:Package\.swift|Project\.swift|package\.json|Cargo\.toml|go\.mod|pyproject\.toml|requirements[\w.-]*\.txt|CMakeLists\.txt|Podfile|plugin\.json|(?:build|settings)\.gradle(?:\.kts)?)$")
CONCURRENCY = re.compile(r"@MainActor|@globalActor|\bactor\b|\bTask\s*(?:\.detached\s*)?[({]|\bwith(?:Checked|Unsafe)(?:Throwing)?Continuation\b|\bwith(?:Throwing)?TaskGroup\b"
                         r"|\bDispatch(?:Queue|Semaphore|Group)\b|\b(?:NSLock|NSRecursiveLock|OSAllocatedUnfairLock|os_unfair_lock\w*|Mutex)\b"
                         r"|@unchecked\s+Sendable|\bnonisolated\b|\bthreading\.|\bmultiprocessing\b|\bfcntl\.flock\b|\bGlobalScope\b|\bsynchronized\b|\bnew\s+Worker\b")


class Unrun(Exception):
    """측정 자체가 실패 — 신호 없음으로 읽지 않는다."""


class BadInput(Exception):
    pass


def risk_scan():
    """hunk 판독 · 시험 경로 판정의 정본을 자기 위치 기준으로 싣는다(cwd · sys.path 무관)."""
    spec = importlib.util.spec_from_file_location("fz_risk_scan", RISK_SCAN)
    mod = importlib.util.module_from_spec(spec)
    sys.path.insert(0, str(RISK_SCAN.parent))
    try:
        spec.loader.exec_module(mod)
    finally:
        sys.path.remove(str(RISK_SCAN.parent))
    return mod


def paths_of(patch: str) -> list:
    """⛔ 저장소 밖(`/`)에서 부른다 — `git apply` 는 저장소 하위 폴더에서 부르면 그 폴더 밖 경로를 말없이 뺀다."""
    if not Path(patch).is_file():
        raise BadInput(f"파일이 없다: {patch}")
    try:
        r = subprocess.run(["git", "apply", "--numstat", "-z", os.path.abspath(patch)], capture_output=True, text=True, timeout=60, cwd=os.sep)
    except (OSError, subprocess.TimeoutExpired) as e:
        raise Unrun(f"git apply --numstat 실행 실패: {type(e).__name__}")
    if r.returncode != 0:
        raise Unrun(f"git apply --numstat exit {r.returncode}: {r.stderr.strip()[:200]}")
    out = [rec.split("\t", 2)[2] for rec in r.stdout.split("\0") if rec.count("\t") >= 2]
    if not out:
        raise Unrun("빈 diff — 변경 0 이 아니라 확인 대상이다")
    return out


SELFTEST_FILES = {f"scripts/{x}.py" for x in ("ab_ledger_selftest", "ab_ledger_selftest_output", "ab_ledger_selftest_r3", "fz_readers_selftest", "fz_wf_metrics_selftest")}   # 이 플러그인이 자체 시험을 따로 뺀 파일 — 이름꼴로 넓히면 남의 저장소의 `device_selftest.py`(제품)를 시험으로 읽는다


def kind_of(path: str, rs) -> str:
    ext = os.path.splitext(path)[1].lower()
    if ext in DOC:
        return "code" if INSTRUCTION.search(path) or MANIFEST.search(path) else "doc"
    if rs.TEST_PATH.search(path) or path in SELFTEST_FILES:
        return "test"
    return "data" if ext in DATA else "code"


def net(added: list, removed: list, rx) -> list:
    """추가 줄에서 잡힌 것 가운데 지운 줄에 짝이 없는 것 — 종류와 이름이 잡히면 그 둘(값 → 참조로 바뀐 타입은 새 타입이다), 아니면 줄 전체로 짝을 짓는다."""
    def keys(lines):
        c = Counter()
        for ln in lines:
            m = rx.search(ln)
            if m and not ln.lstrip().startswith(("//", "#", "*", "/*")):
                c[" ".join(g for g in m.groups() if g) or " ".join(ln.split())] += 1
        return c
    return sorted((keys(added) - keys(removed)))


def signals(paths: list, by_file: dict, removed: dict, rs) -> list:
    code = [p for p in paths if kind_of(p, rs) == "code"]
    add = [ln for p in code for ln in by_file.get(p, [])]
    rem = [ln for p in code for ln in removed.get(p, [])]
    out = []
    types = net(add, rem, TYPE_DECL)
    if types:
        out.append(f"새 타입 {len(types)} — {', '.join(types[:4])}")
    pub = net(add, rem, PUBLIC) + net(rem, add, PUBLIC)
    if pub:
        out.append(f"공개 표면 {len(pub)}줄")
    man = [p for p in paths if MANIFEST.search(p)]
    if man:
        out.append(f"모듈 경계 — {', '.join(man[:3])}{f' …외 {len(man) - 3}건' if len(man) > 3 else ''}")
    con = net(add, rem, CONCURRENCY) + net(rem, add, CONCURRENCY)   # 격리 · 잠금을 지우는 쪽이 더 위험하다
    if con:
        out.append(f"동시성 {len(con)}줄")
    odd = sorted({os.path.splitext(p)[1].lower() for p in code} - KNOWN - DOC)
    if odd:
        out.append(f"신호 규칙이 없는 언어 — {', '.join(odd)}")
    return out


def eyes(patch: str, recheck: bool) -> dict:
    paths = paths_of(patch)
    try:
        rs = risk_scan()
        by_file, removed, _ = rs.added_lines_by_file(Path(patch).read_text(encoding="utf-8", errors="replace"))
    except Exception as e:  # noqa: BLE001 — 판독기 적재 · 실행 실패는 신호 없음이 아니다
        raise Unrun(f"risk_scan.py 판독 실패 — {type(e).__name__}: {e}")
    kinds = Counter(kind_of(p, rs) for p in paths)
    files = {k: kinds.get(k, 0) for k in ("code", "test", "doc", "data")}
    if recheck:
        only = files["code"] == 0 and files["data"] == 0
        return {"eyes": 0 if only else 1, "reasons": ["시험 · 문서만 바뀌었다 — 다시 부르지 않는다" if only else "고친 줄만 한 번 더 본다"], "files": files}
    sig = signals(paths, by_file, removed, rs)
    return {"eyes": 2 if sig else 1, "reasons": sig or ["구조 신호 없음"], "files": files}


# ── effort (출처: 세션 transcript 우선 · env 폴백) ─────────────────────────────
def last_transcript_effort(path: Path, tail_bytes: int = 4_000_000) -> str | None:
    try:
        with open(path, "rb") as fh:
            fh.seek(0, os.SEEK_END)
            size = fh.tell()
            fh.seek(max(0, size - tail_bytes))
            chunk = fh.read().decode("utf-8", errors="replace")
    except OSError:
        return None
    for line in reversed(chunk.splitlines()):
        if '"effort"' not in line or '"assistant"' not in line:
            continue
        try:
            ev = json.loads(line)
        except json.JSONDecodeError:
            continue
        if ev.get("type") == "assistant" and ev.get("effort"):
            return ev["effort"]
    return None


def lead_effort(env=None, projects: Path | None = None) -> dict:
    """Workflow 워커에 넘길 Lead 세션 effort. 순서 = 세션 id 에 묶인 transcript 최신 assistant effort → env CLAUDE_EFFORT.

    ⛔ effort 를 생략하면 워커는 세션 값이 아니라 모델 기본(Opus 5.5 = medium)으로 돈다 — 그래서 값을 명시로 넘긴다.
    ⛔ CLAUDE_CODE_EFFORT_LEVEL 이 설정돼 있으면 그것이 콜 명시값보다 우선한다 — 워커 실효값이 그것임을 override 로 알린다.
    """
    env = os.environ if env is None else env
    sid = env.get("CLAUDE_CODE_SESSION_ID", "")
    t_val = None
    if re.fullmatch(r"[0-9A-Za-z-]{8,}", sid):
        root = projects or Path(env.get("HOME", str(Path.home()))) / ".claude" / "projects"
        for f in sorted(root.glob(f"*/{sid}.jsonl")):
            t_val = last_transcript_effort(f)
            if t_val:
                break
    e_raw = env.get("CLAUDE_EFFORT")
    e_val = e_raw if e_raw in EFFORTS else None
    if t_val in EFFORTS:
        out = {"value": t_val, "source": "transcript"}
        if e_val and e_val != t_val:
            out["note"] = f"transcript {t_val} ≠ env {e_val} — transcript 채택(그 턴의 실제 값)"
    elif e_val:
        out = {"value": e_val, "source": "env", "note": "transcript 판독 실패 — env 사용(Bash 서브프로세스 시작 시점의 effort 설정값)"}
    else:
        out = {"value": None, "source": "none", "note": "출처 없음 — args.effort 를 넘기지 않는다(워크플로 미지정 = 'xhigh')"}
        if t_val or e_raw:
            out["note"] += f" · 알 수 없는 값 transcript={t_val!r} env={e_raw!r}"
    if env.get("CLAUDE_CODE_EFFORT_LEVEL"):
        out["override"] = env["CLAUDE_CODE_EFFORT_LEVEL"]
    return out


# ── 피어 리뷰의 깊이 ─────────────────────────────────────────────────────────
# 알림만 정한다 — 없어진 옵션이 깊이까지 바꾸면 depth() 의 판정 줄도 함께 고친다(--tier 2 · 3)
GONE = ((r"(?<!\S)--(tier|gpt(?!\S))", "⚠️ --tier · --gpt 는 없어졌다 — 깊이는 기본과 --deep 둘이고 GPT 는 기본으로 부른다"),
        (r"(?<!\S)--no-gpt-independent(?!\S)", "⚠️ --no-gpt-independent 는 없어졌다 — GPT 독립 첫 패스를 그대로 한다. GPT 를 끄려면 scripts/gpt-choice.sh set --model off"))


def depth(options: str, work_dir: str) -> dict:
    """사용자가 `--deep` 을 말했을 때만 3 이다. `--explain` 뒤의 --deep 은 해설 깊이라 보지 않는다. 없어진 --tier 2 · 3 은 깊은 실행으로 읽는다."""
    if re.fullmatch(r"\s*\{.*\}\s*", options, re.S):
        raise BadInput("--options 가 문서의 자리표시자 그대로다 — 사용자가 준 옵션 줄로 바꾼다(없으면 빈 글)")
    if not Path(work_dir).is_absolute():   # 빈 WORK_DIR 이면 지금 폴더(리뷰 대상 저장소일 수 있다)에 쓴다
        raise BadInput(f"--work-dir 가 절대 경로가 아니다 — {work_dir!r}")
    line = " ".join(options.replace('"', "").replace("'", "").split())
    line = re.sub(r"--tier[= ]*([0-9])", r"--tier \1", line)
    tier, why = (3, "--deep") if "--deep" in line.split("--explain")[0].split() else (1, "기본")
    if re.search(r"(?<!\S)--tier [23](?!\S)", line):
        tier, why = 3, "--deep (없어진 --tier 인자를 깊은 실행으로 읽음)"
    notice = [msg for pat, msg in GONE if re.search(pat, line)]
    try:
        Path(work_dir, "tier.txt").write_text(f"{tier}\nrationale: {why}\n", encoding="utf-8")
    except OSError as e:
        raise BadInput(f"tier.txt 를 쓰지 못했다 — {e}")
    return {"tier": tier, "why": why, "notice": " / ".join(notice) or None}


# ── 실행 ─────────────────────────────────────────────────────────────────────
def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description="다른 눈 판정 · 워커 effort")
    ap.add_argument("--self-test", action="store_true")
    sub = ap.add_subparsers(dest="skill")
    e = sub.add_parser("eyes")
    e.add_argument("--diff", required=True)
    e.add_argument("--recheck", action="store_true")
    sub.add_parser("lead-effort")
    d = sub.add_parser("depth")
    d.add_argument("--options", required=True)
    d.add_argument("--work-dir", required=True)
    return ap


def evaluate(argv: list, env=None) -> tuple[int, dict]:
    err = io.StringIO()
    try:
        with contextlib.redirect_stderr(err):
            args = build_parser().parse_args(argv)
    except SystemExit:
        return BAD_INPUT, {"eyes": None, "reasons": [f"인자 오류 — {(err.getvalue().strip().splitlines() or ['mode_gate.py -h'])[-1]}"]}
    if not args.skill:
        return BAD_INPUT, {"eyes": None, "reasons": ["하위 명령이 없다 — mode_gate.py -h"]}
    if args.skill == "depth":   # 깊이만 낸다 — 눈 수도 effort 도 재지 않는다
        try:
            return OK, {"skill": "depth", **depth(args.options, args.work_dir)}
        except BadInput as e:
            return BAD_INPUT, {"skill": "depth", "reasons": [f"입력 오류 — {e}"]}
    out = {"skill": args.skill, "effort": lead_effort(env)}
    if args.skill == "lead-effort":
        return OK, out
    try:
        return OK, {**out, **eyes(args.diff, args.recheck)}
    except Unrun as e:
        return UNRUN, {**out, "eyes": 1 if args.recheck else 2, "reasons": [f"UNRUN 측정 불가 — {e}"]}
    except BadInput as e:
        return BAD_INPUT, {**out, "eyes": None, "reasons": [f"입력 오류 — {e}"]}


def self_test() -> int:
    passed, total = 0, 0

    def check(name, cond, got=""):
        nonlocal passed, total
        total += 1
        if cond:
            passed += 1
        else:
            print(f"FAIL  {name} — {got}")

    with tempfile.TemporaryDirectory(prefix="fz-mode-gate-st-") as td:
        t = Path(td)
        base_env = {"HOME": str(t), "CLAUDE_CODE_SESSION_ID": "", "CLAUDE_EFFORT": ""}

        def run(*files, recheck=False):
            """files = (경로, 추가 줄, 지운 줄) — 한 덩이 patch 로 만들어 잰다."""
            body = ""
            for path, add, rem in files:
                body += f"diff --git a/{path} b/{path}\n--- a/{path}\n+++ b/{path}\n@@ -1,{len(rem)} +1,{len(add)} @@\n"
                body += "".join(f"-{x}\n" for x in rem) + "".join(f"+{x}\n" for x in add)
            p = t / "d.patch"
            p.write_text(body, encoding="utf-8")
            return evaluate(["eyes", "--diff", str(p)] + (["--recheck"] if recheck else []), base_env)

        def case(name, want, *files, why=None, **k):
            c, o = run(*files, **k)
            check(name, c == OK and o["eyes"] == want and (why is None or any(why in r for r in o["reasons"])), (c, o))

        case("본문만 바뀐 Swift → 1", 1, ("App/A.swift", ["    let x = 2"], ["    let x = 1"]))
        case("새 타입 → 2", 2, ("App/A.swift", ["struct Foo {", "}"], []), why="새 타입 1 — struct Foo")
        case("자체 시험 파일은 시험이다", 0, ("scripts/fz_readers_selftest.py", ["class Probe:"], []), ("scripts/ab_ledger_selftest_r3.py", ["x = 1"], []), recheck=True)
        for name in ("scripts/selftest_report.py", "src/device_selftest_runner.py", "src/device_selftest.py", "scripts/device_selftest.py", "scripts/fz_wf_metrics_selftest_r3.py"):
            case(f"이름이 비슷한 제품 파일은 코드다 — {name}", 1, (name, ["x = 1"], []), recheck=True)
        case("새 private 타입 → 1", 1, ("App/A.swift", ["private struct Foo {", "}"], []))
        case("타입을 다른 파일로 옮김 → 1", 1, ("App/A.swift", ["final class Foo {"], []), ("App/B.swift", ["// moved"], ["final class Foo {"]))
        case("주석 속 선언 → 1", 1, ("App/A.swift", ["// struct Foo 를 만든다"], []))
        case("공개 함수 추가 → 2", 2, ("Pkg/A.swift", ["    public static func make() -> Int { 1 }"], []), why="공개 표면")
        case("공개 함수 삭제도 → 2", 2, ("Pkg/A.swift", ["// gone"], ["    public func make() {}"]), why="공개 표면")
        case("ts export → 2", 2, ("src/a.ts", ["export function f() {}"], []), why="공개 표면")
        case("ts export let 값만 → 2", 2, ("src/a.ts", ["export let limit = 3"], ["let limit = 3"]), why="공개 표면")
        case("매니페스트 → 2", 2, ("Packages/X/Package.swift", ["  .target(name: \"Y\"),"], []), why="모듈 경계")
        case("매니페스트 넷 → 셋과 뺀 수", 2, *((f"P{i}/Package.swift", ["  .target(name: \"Y\"),"], []) for i in range(4)), why="P2/Package.swift …외 1건")
        case("잠금 → 2", 2, ("App/A.swift", ["    private let lock = NSLock()"], []), why="동시성")
        case("격리 · 잠금을 지우기만 해도 → 2", 2, ("App/A.swift", ["// gone"], ["    @MainActor", "    private let lock = NSLock()"]), why="동시성 2줄")
        case("값 타입 → 참조 타입 → 2", 2, ("App/A.swift", ["final class Foo {"], ["struct Foo {"]), why="class Foo")
        case("의존성 목록 .txt → 2", 2, ("requirements.txt", ["x==2"], ["x==1"]), why="모듈 경계")
        case("공개 표면을 못 읽는 언어 → 2", 2, ("src/A.java", ["    public String name() {"], []), why="신호 규칙이 없는 언어 — .java")
        case("await 만 늘어남 → 1", 1, ("App/A.swift", ["    await load()"], []))
        case("모르는 언어 → 2", 2, ("src/a.rs", ["let x = 1;"], []), why="신호 규칙이 없는 언어 — .rs")
        case("시험 파일의 새 타입 → 1", 1, ("AppTests/ATests.swift", ["final class ATests: XCTestCase {"], []))
        case("모델이 따르는 문서는 code", 1, ("skills/fz-code/SKILL.md", ["문장"], []))
        case("재확인 · 시험과 문서만 → 0", 0, ("AppTests/ATests.swift", ["x"], ["y"]), ("README.md", ["a"], ["b"]), recheck=True)
        case("재확인 · 지시 문서 → 1", 1, ("modules/gates.md", ["a"], ["b"]), recheck=True)
        case("재확인 · 의존성 목록 · 역할 지시 → 1", 1, ("requirements.txt", ["a"], ["b"]), recheck=True)
        case("재확인 · templates 지시 → 1", 1, ("templates/check-catalog-code.md", ["a"], ["b"]), recheck=True)
        case("재확인 · 새 타입이어도 1", 1, ("App/A.swift", ["struct Foo {}"], []), recheck=True)
        case("재확인 · 자료 파일 → 1", 1, ("App/a.json", ["{}"], ["[]"]), recheck=True)
        # 저장소 하위 폴더에서 불러도 그 폴더 밖 변경이 빠지지 않는다
        sub = t / "repo" / "AppTests"
        sub.mkdir(parents=True)
        subprocess.run(["git", "init", "-q", str(t / "repo")], check=True)
        here = os.getcwd()
        try:
            os.chdir(sub)
            case("하위 폴더에서 불러도 같은 값", 2, ("App/A.swift", ["struct Foo {"], []), ("AppTests/T.swift", ["x"], ["y"]), why="struct Foo")
            case("하위 폴더의 재확인도 같은 값", 1, ("App/A.swift", ["x"], ["z"]), ("AppTests/T.swift", ["x"], ["y"]), recheck=True)
        finally:
            os.chdir(here)
        for name, text in (("빈 diff", ""), ("diff 아님", "이것은 diff 가 아니다\n")):
            (t / "bad.patch").write_text(text, encoding="utf-8")
            c, o = evaluate(["eyes", "--diff", str(t / "bad.patch")], base_env)
            check(f"{name} → UNRUN · eyes 2(1 로 새지 않는다)", c == UNRUN and o["eyes"] == 2 and "UNRUN" in o["reasons"][0], (c, o))
        for argv in (["eyes", "--diff", str(t / "none.patch")], ["eyes"], [], ["review", "--diff", "x"]):
            c, o = evaluate(argv, base_env)
            check(f"입력 오류 {argv[:1]} → 10 · eyes null", c == BAD_INPUT and o["eyes"] is None, (c, o))

        # 깊이 — 낱말 규칙의 칸은 tests/fixtures/peer-review/tier-input-single-source 가 문서의 명령으로 본다. 여기는 쓰기와 거부만 본다
        c, o = evaluate(["depth", "--options=--deep", "--work-dir", str(t)], base_env)
        check("depth → tier.txt 두 줄", c == OK and o == {"skill": "depth", "tier": 3, "why": "--deep", "notice": None} and (t / "tier.txt").read_text(encoding="utf-8") == "3\nrationale: --deep\n", (c, o))
        for name, argv in (("옵션 줄이 없다", ["--work-dir", str(t)]), ("= 없이 준 --deep", ["--options", "--deep", "--work-dir", str(t)]), ("없는 폴더", ["--options=", "--work-dir", str(t / "none")]), ("빈 작업 폴더", ["--options=", "--work-dir", ""])):
            c, o = evaluate(["depth", *argv], base_env)
            check(f"depth 거부 — {name} → 10", c == BAD_INPUT and "tier" not in o and o["reasons"], (c, o))

        proj = t / ".claude" / "projects" / "-x"
        proj.mkdir(parents=True)
        sid = "abcd1234-0000"
        (proj / f"{sid}.jsonl").write_text(
            json.dumps({"type": "assistant", "effort": "xhigh"}) + "\n" + json.dumps({"type": "user"}) + "\n"
            + json.dumps({"type": "assistant", "effort": "high"}) + "\n", encoding="utf-8")
        e = lead_effort({"HOME": str(t), "CLAUDE_CODE_SESSION_ID": sid, "CLAUDE_EFFORT": "xhigh"})
        check("transcript 최신 effort 1순위 + 불일치 기록", e["value"] == "high" and e["source"] == "transcript" and "note" in e, e)
        e = lead_effort({"HOME": str(t), "CLAUDE_CODE_SESSION_ID": "nosuch-session", "CLAUDE_EFFORT": "medium"})
        check("transcript 없음 → env", e["value"] == "medium" and e["source"] == "env", e)
        e = lead_effort({"HOME": str(t), "CLAUDE_CODE_SESSION_ID": "", "CLAUDE_EFFORT": "turbo"})
        check("출처 없음·불량 → value null", e["value"] is None and e["source"] == "none", e)
        e = lead_effort({"HOME": str(t), "CLAUDE_CODE_SESSION_ID": "", "CLAUDE_EFFORT": "high", "CLAUDE_CODE_EFFORT_LEVEL": "low"})
        check("CLAUDE_CODE_EFFORT_LEVEL → override 표시", e.get("override") == "low", e)

    print(f"self-test {passed}/{total} passed")
    return 0 if passed == total else 1


def main() -> int:
    if "--self-test" in sys.argv[1:]:
        return self_test()
    code, out = evaluate(sys.argv[1:])
    print(json.dumps(out, ensure_ascii=False, indent=1))
    if code != OK:
        print(out["reasons"][0], file=sys.stderr)
    return code


if __name__ == "__main__":
    sys.exit(main())
