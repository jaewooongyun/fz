#!/usr/bin/env python3
"""stage_close.py — 단계 마감 검사를 한 번에 돌리고, 모두 통과하면 실행 기록을 닫는다.

  stage_close.py plan|code|review|peer --work-dir W [--root 대상 레포(plan · code · review)] [-- run_metrics end 에 넘길 인자…]

검사마다 자식의 출력 뒤에 한 줄을 낸다: `CLOSE <칸> rc=<N>` · 입력이 없어 돌지 않은 칸은 `CLOSE <칸> SKIP — <사유>`(통과 아님 — 완료 보고에
옮긴다). 끝줄은 `STAGE-CLOSE <단계> pass|fail|unrun`.
둘은 줄에 적되 마감을 막지 않는다(`— 보고에 옮긴다` 가 붙는다): ① 남은 원장 게이트가 모두 사람이 볼 MANUAL 이다 ② 새 Claude 가 심볼 도구를 쓰지 않았다(rc 1) — 이미
끝난 워커라 고칠 수 없고, 문서만 본 실행이면 정상이다(modules/symbol-tools-audit.md). 막으면 거짓 기록을 적어야만 닫힌다.
판정한 눈이 이 단계의 실행 기록보다 먼저 떴으면 그 말도 줄에 적는다 — 이 단계의 눈을 띄우지 않고 앞 단계의 것을 읽었을 수 있다.
리뷰는 GPT 재확인의 판정도 본다(`reflection_rate.py --close` · F-1419) — 남은 지적이나 미룸이 있으면 그 전부에 사용자의 답이 있을 때만 닫힌다. 재확인을 부르지 않은 리뷰는 `SKIP` 이다.
피어 리뷰는 `--gate-issues` 에 게이트 문서(modules/peer-review-gates.md)의 게이트가 모두 있어야 닫는다 — 빠지면 `CLOSE gates rc=2 — 빠진 Gate: …` 다(돌지 않은 게이트는 `<Gate>=-`).
리뷰를 닫으면(연 리뷰가 없는 구현 마감도) `review/diff.closed` 를 남긴다 — 다음 `check_review_diff.py --write` 가 새 기준으로 시작한다(F-1470). 실행 기록을 닫지 못했으면 남기지 않는다.
대상 저장소가 판독기 목록(`scripts/judge_corpus_diff.py` 의 `READERS`)을 갖고 있으면 리뷰 마감이 바탕과 지금의 답을 견준다 — 답이 달라졌는데 처분이 없으면 닫지 않는다(F-1426).
견주기는 그 저장소의 파이썬을 돌리므로 로컬 설정 `fz.maintainer` 가 true 인 체크아웃에서만 하고(그 표지의 뜻은 CLAUDE.md § 비공개 규칙 파일), 아니면 SKIP 줄에 직접 돌릴 명령을 낸다.
작업 폴더 `index.md` 에 `예상: <분>분 · 시작: <UTC>` 줄이 있으면 그 뒤에 열린 단계들의 활성 시간을 더해, 예상의 두 배를 처음 넘긴 마감에서 `TIME-OVER` 줄을 낸다(F-1402 · 종료 값은 그대로다).
리뷰를 닫을 때 구조 눈이 본 실행이면 그 지적의 처분 수를 `adoption_record.py`(층 structure-eye)에 남긴다 — 구조 눈이 값을 하는지 나중에 재는 자료다.
exit 0 = 위 둘을 뺀 검사가 모두 0 이고 기록까지 닫았다 · 1 = 위반이 있다 · 2 = 판정하지 못한 칸이 있거나 `run_metrics.py end` 가 실패했다(⛔ 통과 아님) — 1 · 2 면 기록을 닫지 않는다.
원장을 바꾸는 호출(`gate_check.py --set-state` 등)과 화면 산출물(`render_review.py`)은 여기서 부르지 않는다 — 부르는 스킬이 한다.
"""
from __future__ import annotations

import argparse
import contextlib
import glob
import io
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import time
from pathlib import Path
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import check_evidence_slots as slots  # noqa: E402 — 눈 줄의 문법은 그 검사와 한 벌이다
import fz_readers  # noqa: E402
import gate_check  # noqa: E402
import reflection_rate  # noqa: E402
import run_metrics  # noqa: E402 — 마감 인자를 `end` 와 같은 해석기로 읽는다

SKILL = {"plan": "fz-plan", "code": "fz-code", "review": "fz-review", "peer": "fz-peer-review"}
# 새 Claude 가 본 눈(modules/mode-gate.md § 몇 명이 보나) — 그 에이전트가 심볼 도구를 실제로 썼는지 잰다
CLAUDE_EYE = {"코드 눈": "fz:review-correctness", "구조 눈": "fz:arch-lens", "계획 눈": "fz:plan-structure"}
PEER_EYE = {"fresh": "코드 눈", "arch": "구조 눈"}   # 피어 리뷰는 `review/lead-findings.json` 의 `eyes` 에 끝난 눈을 적는다
GATES_DOC = os.path.join(HERE, "..", "modules", "peer-review-gates.md")
CHILD_TIMEOUT = 600


def newest_plan(w):
    final = os.path.join(w, "plan", "plan-final.md")
    if os.path.isfile(final):
        return final
    num = lambda p: int(re.search(r"plan-v(\d+)\.md$", p).group(1))   # noqa: E731
    docs = [p for p in glob.glob(os.path.join(w, "plan", "plan-v*.md")) if re.search(r"plan-v\d+\.md$", p)]
    return max(docs, key=num) if docs else final


def keep(src, stem):
    """마감을 통과한 파일을 그 폴더의 `closed/{stem}-v{N}` 으로 남긴다. 남긴 이름, 앞 사본과 같거나 파일이 없으면 ''."""
    kept, ext = os.path.join(os.path.dirname(src), "closed"), os.path.splitext(src)[1]
    nums = [int(m[1]) for f in (os.listdir(kept) if os.path.isdir(kept) else ()) if (m := re.fullmatch(re.escape(stem) + r"-v(\d+)" + re.escape(ext), f))]
    last = max(nums, default=0)
    if not os.path.isfile(src) or last and text_of(os.path.join(kept, f"{stem}-v{last}{ext}")) == text_of(src):
        return ""
    os.makedirs(kept, exist_ok=True)
    shutil.copyfile(src, os.path.join(kept, f"{stem}-v{last + 1}{ext}"))
    return f"{os.path.basename(os.path.dirname(src))}/closed/{stem}-v{last + 1}{ext}"


def text_of(path):
    try:
        with open(path, encoding="utf-8") as f:
            return f.read()
    except (OSError, UnicodeDecodeError):
        return ""


WF_RUN = re.compile(r"\bwf_[0-9a-f]{8}-[0-9a-f]{3}\b")


READER_TOOL = "scripts/judge_corpus_diff.py"


def reader_diff(w, root):
    """`readers` 칸 — 판독기 목록을 둔 저장소의 리뷰만. 목록은 바탕과 지금 가운데 하나에만 있어도 본다(지금 것만 보면 목록을 지운 변경이 칸째 사라진다)."""
    if not root:
        return []
    tool, listed = os.path.join(os.path.abspath(root), READER_TOOL), re.compile(r"^READERS\b", re.M)
    base = text_of(os.path.join(w, "review", "diff.base")).split()
    now = listed.search(text_of(tool))
    if not base:
        return [("readers", None, "review/diff.base 가 없다(옛 판으로 뜬 리뷰 — 어느 커밋과 견줄지 모른다)")] if now else []
    try:
        was = subprocess.run(["git", "-C", root, "show", f"{base[0]}:{READER_TOOL}"], capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=CHILD_TIMEOUT).stdout
    except (OSError, subprocess.TimeoutExpired):   # 못 읽었으면 지금 목록으로만 정한다 — 견주는 쪽이 같은 커밋을 다시 읽어 그 실패를 낸다
        was = ""
    if not now and not listed.search(was):
        return []
    argv = [tool, "readers", "--check", "--repo", root, "--base", base[0], "--table", os.path.join(w, "review", "reader-diff.tsv")]
    try:   # 견주기는 그 저장소의 파이썬을 돌린다 — clone 으로 따라오지 않는 로컬 설정이 있을 때만(전역 값은 모든 저장소를 믿게 한다)
        ours = subprocess.run(["git", "-C", root, "config", "--local", "--bool", "--get", "fz.maintainer"], capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=CHILD_TIMEOUT).stdout.strip()
    except (OSError, subprocess.TimeoutExpired):
        ours = ""
    return [("readers", argv, "") if ours == "true" else
            ("readers", None, "저장소의 로컬 설정 fz.maintainer 가 true 가 아니다 — 견주려면 그 저장소의 코드를 돌려야 해서 묻지 않고 돌리지 않는다. 믿는 저장소면 직접: python3 " + shlex.join(argv))]


def checks(stage, w, root, session):
    """(칸 이름, 명령 인자 목록 | None, 건너뛴 사유) 목록. 있어야 하는 입력이 없으면 건너뛰지 않고 자식이 제 말로 거부하게 둔다."""
    p = lambda *a: os.path.join(w, *a)   # noqa: E731
    out = []
    table = ["check_evidence_slots.py", w, "--revert-table", *(["--root", root] if root else [])]

    def ledger():
        led = p("gates", "plan.md")
        out.append(("ledger", ["gate_check.py", "--status", led], "") if os.path.isfile(led) else ("ledger", None, "원장이 없다"))

    def symbols(seen):   # 눈 이름 → 그 눈을 띄운 워크플로 실행 번호(없으면 빈 글자 = 직접 호출)
        for eye, wf in seen.items():
            out.append((f"symbols:{eye}", ["fz_wf_metrics.py", "--mcp-audit", *(["--wf", wf] if wf else ["--direct"]), "--only-agent", CLAUDE_EYE[eye], "--session", f"{session[:8]}*",
                                          "--tools-md", p("evidence", "tools.md")], ""))

    def eyes(doc):
        text = fz_readers.outside_fences(text_of(doc))
        lines = {m.group(1): text[m.start():].split("\n", 1)[0] for m in slots.EYE_ROW.finditer(text)}   # 번호는 그 눈의 줄에서만 읽는다(F-1387)
        symbols({k: (WF_RUN.findall(lines[k]) or [""])[0] for k, who in slots.eye_rows(text).items() if who == "새 Claude"})

    if stage == "peer":
        syn = p("synthesized-issues.json")
        out += [("synthesized", ["check_synthesized.py", syn], ""), ("symptom", ["check_symptom_anchor.py", syn], ""),
                ("worthy", ["check_comment_worthy.py", p("review.json")], ""), ("test-run", ["check_evidence_slots.py", w, "--test-run"], "")]
        symbols(peer_eyes(w))
        return out
    out.append(("evidence", ["check_evidence_slots.py", "--profile", stage, w], ""))
    if stage == "plan":
        doc, steps, eye = newest_plan(w), p("plan", "steps.json"), p("plan", "verify-result.md")
        out += [("lang", ["check_evidence_slots.py", "--lang-cover", w], ""),
                ("integrity", ["plan_integrity_check.py", "--plan-doc", doc] + (["--root", root] if root else []), ""),
                ("steps", ["plan_integrity_check.py", steps], "") if os.path.isfile(steps) else ("steps", None, "plan/steps.json 이 없다(원장을 만들지 않은 계획)"),
                ("eye", ["check_evidence_slots.py", "--plan-eye", eye], "")]
        eyes(eye)
    elif stage == "code":
        num = lambda f: [int(x) for x in re.findall(r"\d+", os.path.basename(f))]   # noqa: E731 — step-10 은 step-2 뒤다
        steps = sorted(glob.glob(p("code", "step-*.md")), key=num) or [p("code", "step-1.md")]   # 하나도 없으면 자식이 '파일 없음' 으로 2 를 낸다
        diff = p("review", "diff.patch")   # fz-code 8.5 가 눈의 수를 잰 diff
        for s in steps:
            name = os.path.basename(s)[:-3]
            eye = ["--need-eye"] + (["--diff", diff] if os.path.isfile(diff) else []) if s == steps[-1] else []
            out.append((name, ["check_evidence_slots.py", "--step-artifact", s] + eye, ""))
        out.append(("reverts", table, "") if os.path.isfile(diff)
                   else ("reverts", None, "review/diff.patch 가 없다(바로 리뷰로 넘김 — 리뷰 마감이 잰다)"))
        eyes(steps[-1])   # 만들지 않은 쪽이 봤는지는 마지막 Step 에 적는다(fz-code 8.5)
    else:
        doc = p("review", "self-review.md")
        out += [("artifact", ["check_evidence_slots.py", w, "--review-artifact", doc], ""), ("handoff", ["check_unmeasured_handoff.py", doc], "")]
        since = last_closed(stage, w)   # 그 전에 예약한 재확인은 이미 닫힌 리뷰의 것이다
        none = reflection_rate.no_recheck(w, since)
        out.append(("validate", None if none else ["reflection_rate.py", "--close", w, *(["--since", since] if since else [])], none))
        steps, req = p("plan", "steps.json"), p("review", "requirement.md")
        if os.path.isfile(steps) and os.path.isfile(req):   # 요구 원문의 제외 대상마다 추적표 행(F-1338)
            out.append(("requirement", ["plan_integrity_check.py", steps, "--requirement", req], ""))
        if glob.glob(p("code", "step-*.md")):   # 처음 diff 의 줄은 구현이 표를 적었을 때만 잰다. 고친 줄은 구현 기록이 없는 단독 리뷰에서도 잰다
            out.append(("reverts", table, ""))
        fix = p("review", "fix.patch")   # 지적을 고치며 더한 줄 — 처음 diff 에는 없다(F-1394)
        if root:   # 고친 뒤 다시 뜨지 않았으면 빈 파일도 '고친 것이 없다' 가 아니다
            seen = os.path.isfile(p("review", "diff.tree")) or "고침" in {x for _, x in slots.dispositions(text_of(doc))}   # 고친 것이 있는데 견줄 트리가 없으면 넘기지 않고 재지 못했다고 끝낸다
            out.append(("fix-patch", ["check_review_diff.py", "--check-fix", "--repo", root, "--out", p("review"), "--work-dir", w] if seen else None,
                        "" if seen else "review/diff.tree 가 없다(--write 로 뜨지 않은 diff — 고친 줄이 fix.patch 에 다 있는지 재지 못했다)"))
        if os.path.isfile(fix) and Path(fix).read_bytes().strip():   # 글자로 읽히지 않는 패치도 빈 것이 아니다
            out.append(("reverts-fix", [*table, "--diff", fix], ""))
        out += reader_diff(w, root)
        eyes(doc)
    ledger()
    return out


def call(argv):
    try:
        r = subprocess.run([sys.executable, "-B", os.path.join(HERE, argv[0]), *argv[1:]], capture_output=True, text=True, stdin=subprocess.DEVNULL,
                           timeout=CHILD_TIMEOUT)
    except (OSError, subprocess.TimeoutExpired) as e:
        return 2, f"{type(e).__name__}: {e}"
    return r.returncode, (r.stdout + r.stderr).strip()


def peer_eyes(w):
    """피어 리뷰에서 끝까지 본 새 Claude 눈 {칸 이름: 실행 번호 | ""} — `review/lead-findings.json` 의 `eyes` 배열(`fresh` · `arch` · 워크플로로 띄웠으면 `fresh wf_…`)."""
    try:
        got = json.loads(text_of(os.path.join(w, "review", "lead-findings.json"))).get("eyes") or []
    except (ValueError, AttributeError):
        return {}
    said = {e.split()[0]: e for e in got if isinstance(e, str) and e.strip()}
    return {name: (WF_RUN.findall(said[k]) or [""])[0] for k, name in PEER_EYE.items() if k in said}


def manual_only(text, w):
    """`gate_check.py --status` 가 미충족으로 낸 게이트가 모두 MANUAL 이면 그 id 들 · CHECK 나 도구 부재가 하나라도 섞였으면 []."""
    ids = re.findall(r"^  (\S+)$", text.partition("\nUNMET: ")[2], re.M)
    try:
        manual = {g.id for g in gate_check.load(Path(w, "gates", "plan.md")).gates if g.is_manual}
    except (OSError, ValueError, gate_check.LedgerError):
        return []
    return ids if set(ids) <= manual else []


def structure_eye(w):
    """구조 눈(새 Claude)이 본 실행의 처분 수 → (adoption_record 인자 | None, 못 센 사유). `## Lead 처분` 절에서 id 가 S 로 시작하는 행을 센다."""
    text = fz_readers.outside_fences(text_of(os.path.join(w, "review", "self-review.md")))
    if slots.eye_rows(text).get("구조 눈") != "새 Claude":
        return None, ""
    rows = [(c[0], said) for c, said in slots.dispositions(slots.md_section(text, slots.LEAD_HEAD))]
    odd = [i for i, _ in rows if not re.fullmatch(r"[A-Z]+\d+", i)]
    if odd:   # 0 건과 못 센 것을 같은 값으로 남기지 않는다
        return None, f"id 가 `C1` · `S1` · `L1` 꼴이 아니라 누구 지적인지 모른다 — {fz_readers.first_n(odd, 3)}"
    got = [d for i, d in rows if i.startswith("S")]
    n = {k: got.count(k) for k in ("고침", "물음", "닫음")}
    # ponytail: round 는 기본값 1 — 같은 작업 폴더의 두 번째 리뷰는 앞 행을 갈음한다(다시 닫아도 두 번 세지 않는 쪽을 골랐다)
    return ["adoption_record.py", "add", "--work-dir", w, "--layer", "structure-eye", "--raised", str(len(got)), "--adopted", str(n["고침"]),
            "--partial", str(n["물음"]), "--rejected", str(n["닫음"]), "--source", "review/self-review.md"], ""


def gate_gap(end_args, doc=GATES_DOC):
    """피어 리뷰의 게이트 결과가 `--gate-issues` 에 다 있는가 → 닫지 못할 사유 | ''. 요구하는 이름은 게이트 문서의 `## Gate 4.x:` 제목이다."""
    names = re.findall(r"^## Gate (4\.[\w.-]+):", fz_readers.outside_fences(text_of(doc)), re.M)
    if not names:
        return "modules/peer-review-gates.md 에서 게이트 이름을 하나도 뽑지 못했다"
    try:
        given = run_metrics.build_parser().parse_args(["end", "--skill", SKILL["peer"], "--status", "completed", *end_args]).gate_issues
    except SystemExit:
        return "`--` 뒤의 인자를 읽지 못했다"
    given = run_metrics.canonical_gates(SKILL["peer"], given or {})
    miss = [n for n in names if n not in given]
    return f"빠진 Gate: {' · '.join(miss)}" if miss else ""


def began_at(stage, w):
    """이 단계가 연 실행 기록의 시작 시각(`fz_wf_metrics.py` 의 '띄운 시각' 과 같은 꼴) — 연 기록이 없으면 빈 글자."""
    pid = run_metrics.pipeline_id(w, os.environ)
    marks = run_metrics.open_markers(run_metrics.state_root(os.environ) / pid, run_metrics.run_id_of(pid, SKILL[stage]))
    return run_metrics.read_marker(marks[-1][2]).get("started_at", "") if marks else ""


def ended(stage, w):
    """이 작업 폴더에서 이 단계가 끝난 시도의 행 — 오래된 차례다."""
    pid = run_metrics.pipeline_id(w, os.environ)
    return run_metrics.read_rows(run_metrics.state_root(os.environ) / pid, run_metrics.run_id_of(pid, SKILL[stage]))


def last_closed(stage, w):
    """이 단계를 마지막으로 completed 로 닫은 시각 — 없으면 빈 글자. 다시 시작해 interrupted 로 닫힌 시도는 세지 않는다."""
    return max((r.get("ended_at") or "" for r in ended(stage, w) if r.get("status") == "completed"), default="")


def unclosed(stage, w):
    """이 단계를 열었는데 아직 닫지 못했는가 — 열린 기록이 있거나, 오래 열려 있어 치운 마지막 시도가 completed 가 아니다."""
    return bool(began_at(stage, w)) or any(r.get("status") != "completed" for r in ended(stage, w)[-1:])


ESTIMATE = re.compile(r"예상\**: *(\d+(?:\.\d+)?)분 · 시작: *(\S+)")


def rows_in(w):
    """이 작업 폴더에서 끝난 실행 기록의 행 — 스킬을 가리지 않는다."""
    return run_metrics.read_rows(run_metrics.state_root(os.environ) / run_metrics.pipeline_id(w, os.environ))


def over_time(w, seen):
    """F-1402 — 지난 활성 시간이 예상의 두 배를 넘은 것을 처음 본 마감이면 알릴 줄, 아니면 ''. seen = 이 단계를 닫기 전의 행 수.
    앞 마감이 본 합(마감을 거친 마지막 행까지)이 이미 넘어 있었으면 그때 알린 것이다 — 마감을 거치지 않는 스킬의 시간은 다음 마감이 알린다.
    ponytail: 행을 그대로 더한다 — 두 세션이 같은 폴더에서 함께 돌면 겹친 시간이 두 번 든다."""
    try:
        with open(os.path.join(w, "index.md"), encoding="utf-8") as fh:
            m = ESTIMATE.search(fh.read())
        rows = rows_in(w)
    except (OSError, UnicodeDecodeError):
        return ""
    since = run_metrics._epoch(m[2]) if m else None
    if since is None or len(rows) <= seen:
        return ""
    told = max((i for i, r in enumerate(rows[:seen]) if r.get("skill") in SKILL.values() and r.get("status") == "completed"), default=-1)
    mine = [(i, r.get("active_min")) for i, r in enumerate(rows) if (run_metrics._epoch(r.get("started_at")) or 0) >= since]
    total, before = (sum(t for i, t in mine if t is not None and i <= last) for last in (len(rows), told))
    if not before <= 2 * float(m[1]) < total:
        return ""
    blank = sum(t is None for _, t in mine)
    return f"TIME-OVER 예상 {m[1]}분 · 지난 {total:.0f}분" + (f" · 재지 못한 기록 {blank}개" if blank else "") + " — 까닭과 줄일 길을 사용자에게 알린다"


def close(stage, w, root=None, end_args=(), session="", run=call, out=print):
    rcs, began = [], began_at(stage, w)
    for name, argv, why in checks(stage, w, root, session):
        if argv is None:
            out(f"CLOSE {name} SKIP — {why}")
            continue
        rc, text = run(argv)
        if text:
            out(text)
        note = ""
        if rc == 1 and name == "ledger" and manual_only(text, w):
            note = f"사람이 볼 게이트만 남았다({', '.join(manual_only(text, w))})"
        elif name.startswith("symbols:") and (rc == 1 or rc == 0 and re.search(r"앞선 직접 호출\S*[^\n]* serena 0 ", text)):
            note = "심볼 도구를 쓰지 않은 눈이다" if rc else "앞서 띄운 같은 눈은 심볼 도구를 쓰지 않았다"
        if not note:
            rcs.append(rc)
        shown = re.search(r"^  띄운 시각: (\S+)$", text, re.M) if name.startswith("symbols:") and rc in (0, 1) else None
        if shown and shown[1] < began:
            note = " · ".join(filter(None, [note, "이 단계를 시작하기 전에 뜬 눈이다(앞 단계의 것일 수 있다)"]))
        out(f"CLOSE {name} rc={rc}" + (f" — {note} · 보고에 옮긴다" if note else ""))
    if stage == "peer":   # 자식을 부르지 않는 칸 — 받은 인자만 본다
        why = gate_gap(end_args)
        rcs.append(2 if why else 0)
        out(f"CLOSE gates rc={rcs[-1]}" + (f" — {why}" if why else ""))
    verdict = "unrun" if any(r not in (0, 1) for r in rcs) or not rcs else "fail" if any(rcs) else "pass"
    if verdict == "pass":
        eye, why = structure_eye(w) if stage == "review" else (None, "")
        if eye:
            rc, text = run(eye)
            out(text)
            why = f"rc={rc}" if rc else ""
        if why:
            out(f"CLOSE adoption 기록 없음 — {why} · 보고에 옮긴다")
        try:
            seen = len(rows_in(w))
        except OSError:
            seen = sys.maxsize   # 기록을 못 읽으면 시간을 알리지 않는다
        rc, text = run(["run_metrics.py", "end", "--skill", SKILL[stage], "--work-dir", w, "--status", "completed", *end_args])
        out(text)
        late = over_time(w, seen)
        if late:
            out(late)
        if rc:   # 인자 오류 — 검사는 통과했지만 실행 기록이 열린 채다
            out(f"CLOSE end rc={rc}")
            verdict = "unrun"
        elif "RUN_METRICS_UNAVAILABLE" in text:
            out("CLOSE end 기록 불가 — 저장소에 쓰지 못했다 · 보고에 옮긴다")
        elif (stage == "review" or stage == "code" and not unclosed("review", w)) and os.path.isfile(tree := os.path.join(w, "review", "diff.tree")):
            try:
                with open(os.path.join(os.path.dirname(tree), "diff.closed"), "w", encoding="utf-8") as fh:
                    fh.write(stage + "\n")
            except OSError as e:   # 다음 리뷰가 옛 기준을 이어받는다 — 뜨는 쪽이 그 말을 한다
                out(f"CLOSE diff.closed 를 남기지 못했다 — {e} · 보고에 옮긴다")
        name, src, stem, why = {"plan": ("plan", "plan/plan-final.md", "plan", "다음 개정이 이 판과 견준다"),
                                "review": ("validate", "review/gpt-validate.json", "gpt-validate", "다음 리뷰가 이 판정을 제 것으로 보지 않는다")}.get(stage, [""] * 4)
        try:
            if verdict == "pass" and (kept := keep(os.path.join(w, src), stem)):
                out(f"CLOSE {name} 사본 {kept} — {why}")
        except OSError as e:   # 검사와 기록은 끝났다 — 사본이 없으면 다음 단계는 닫은 시각으로만 가른다
            out(f"CLOSE {name} 사본을 남기지 못했다 — {e} · 보고에 옮긴다")
    out(f"STAGE-CLOSE {stage} {verdict}" + ("" if verdict == "pass" else " — 기록을 닫지 않았다(고친 뒤 다시 부른다)"))
    return {"pass": 0, "fail": 1, "unrun": 2}[verdict]


def closed_cells(case, t):
    """F-1470 · F-1426 — 마감이 남기는 닫힘과 판독기 칸. 진짜 기록기 · 뜨기 · 대조 도구를 부르고, 사용자의 git 설정과 훅은 읽지 않는다."""
    env = {"FZ_RUN_STATE": os.path.join(t, "closed-state"), "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1",
           **{f"GIT_{w}_{k}": v for w in ("AUTHOR", "COMMITTER") for k, v in (("NAME", "t"), ("EMAIL", "t@example.invalid"))}}
    own = os.path.basename(READER_TOOL)
    tool = text_of(os.path.join(HERE, own))
    main_at = '\nif __name__ == "__main__":'
    small = tool.replace(main_at, '\nREADERS = (("scripts/tiny.py", "marks", "line", None),)\n' + main_at)   # 이 트리의 대조 도구 그대로 · 판독기만 하나
    tiny = "def marks(line):\n    return line.startswith(%s)\n"

    def put(path, text):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(text)

    def begin(name, files):
        """커밋 하나가 있는 저장소와 그 리뷰 폴더 — (저장소, 작업 폴더)."""
        repo, w = os.path.join(t, name, "repo"), os.path.join(t, name, "work")
        for rel, text in files.items():
            put(os.path.join(repo, rel), text)
        for args in (["init", "-q"], ["config", "fz.maintainer", "true"], ["add", "-A"], ["commit", "-qm", "base"]):
            subprocess.run(["git", "-C", repo, *args], check=True, capture_output=True)
        shoot(repo, w)
        return repo, w

    def shoot(repo, w):
        rc, text = call(["check_review_diff.py", "--write", "--repo", repo, "--out", os.path.join(w, "review"), "--work-dir", w])
        return rc, text, text_of(os.path.join(w, "review", "diff.tree"))

    def finish(stage, repo, w, rcs=None, end=(), unsaved=False):
        """(마감의 종료 값, 닫힘이 남았는가, readers 칸의 줄)."""
        def run(argv):
            if argv[0] == "run_metrics.py" and unsaved:
                return 0, "RUN_METRICS_UNAVAILABLE: 읽기 전용"
            return call(argv) if argv[0] == "run_metrics.py" or os.path.basename(argv[0]) == own else ((rcs or {}).get(argv[0], 0), "")
        call(["run_metrics.py", "start", "--skill", SKILL[stage], "--work-dir", w])
        lines = []
        rc = close(stage, w, repo, end, run=run, out=lines.append)
        return rc, os.path.exists(os.path.join(w, "review", "diff.closed")), " ".join(ln for ln in lines if ln.startswith("CLOSE readers"))

    with mock.patch.dict(os.environ, env):
        repo, w = begin("plain", {"a.txt": "one\n"})
        bare = os.path.join(t, "plain", "bare")
        os.makedirs(os.path.join(bare, "review"))
        got = finish("review", repo, w, {"check_unmeasured_handoff.py": 1}), finish("review", repo, w, end=("--no-such",))
        case("f1470-failed-close-leaves-open", got == ((1, False, ""), (2, False, "")), got)
        got = finish("review", repo, w, unsaved=True)
        case("f1470-unrecorded-end-leaves-open", got == (0, False, ""), got)
        got = finish("review", repo, w), finish("review", repo, bare)
        case("f1470-close-marks-closed", got == ((0, True, ""), (0, False, "")), got)
        case("f1426-other-repo-no-column", got[0][2] == "" and not reader_diff(w, repo), got)
        repo, w = begin("code", {"a.txt": "one\n"})
        put(os.path.join(w, "review", "gpt-review.md"), "지적 하나\n")
        first = text_of(os.path.join(w, "review", "diff.tree"))
        done = finish("code", repo, w)
        put(os.path.join(repo, "a.txt"), "one\ntwo\n")
        case("f1470-code-close-marks-closed", done == (0, True, "") and shoot(repo, w)[2] not in ("", first) and not os.path.exists(os.path.join(w, "review", "diff.closed")), done)

        repo, w = begin("back", {"a.txt": "one\n"})   # 리뷰를 연 채 구현 단계로 돌아가 고치고 그 단계를 닫는다
        put(os.path.join(w, "review", "gpt-review.md"), "지적 하나\n")
        first = text_of(os.path.join(w, "review", "diff.tree"))
        call(["run_metrics.py", "start", "--skill", SKILL["review"], "--work-dir", w])
        put(os.path.join(repo, "a.txt"), "one\ntwo\n")
        done = finish("code", repo, w)
        call(["run_metrics.py", "sweep", "--older-than-hours", "0"])   # 오래 열린 기록을 치워도 리뷰는 닫힌 것이 아니다
        swept = not began_at("review", w) and finish("code", repo, w)
        case("f1470-code-close-in-open-review-keeps", done == swept == (0, False, "") and shoot(repo, w)[2] == first != "", (done, swept))

        here = {READER_TOOL: small, "scripts/tiny.py": tiny % '"- "', "notes.md": "- 하나\n* 둘\n셋\n"}
        repo, w = begin("readers", here)
        table = os.path.join(w, "review", "reader-diff.tsv")
        put(os.path.join(repo, "notes.md"), "- 하나\n* 둘\n셋\n- 넷\n")
        got = finish("review", repo, w)
        case("f1426-unchanged-readers-close", small != tool and got == (0, True, "CLOSE readers rc=0") and not os.path.exists(table), got)
        ran = os.path.join(t, "ran")   # 남의 저장소 — 대조 도구가 돌면 자취를 남긴다. 전역 설정은 그 저장소를 믿는다는 뜻이 아니다
        alien, aw = begin("alien", {**here, READER_TOOL: f"open({ran!r}, 'w').close()\n" + small})
        subprocess.run(["git", "-C", alien, "config", "--unset", "fz.maintainer"], check=True)
        put(os.path.join(t, "global"), "[fz]\n\tmaintainer = true\n")
        with mock.patch.dict(os.environ, {"GIT_CONFIG_GLOBAL": os.path.join(t, "global")}):
            got = finish("review", alien, aw)
        case("f1426-unmarked-repo-is-not-run", got[:2] == (0, True) and got[2].startswith("CLOSE readers SKIP — 저장소의 로컬 설정") and not os.path.exists(ran), got)
        newly = begin("adopted", {k: v for k, v in here.items() if k != READER_TOOL})   # 목록을 처음 들인 변경 — 바탕에는 없다
        put(os.path.join(newly[0], READER_TOOL), small)
        case("f1426-new-registry-is-asked", finish("review", *newly) == (0, True, "CLOSE readers rc=0"))
        shoot(repo, w)
        put(os.path.join(repo, "scripts/tiny.py"), tiny % '("- ", "* ")')
        got = finish("review", repo, w)
        case("f1426-close-needs-table", got == (1, False, "CLOSE readers rc=1"), got)
        rc, said = call([os.path.join(repo, READER_TOOL), "readers", "--base", "HEAD", "--table", table])
        head, *rows_ = text_of(table).splitlines()
        put(table, "\n".join([head, *("\t".join(r.split("\t")[:-2] + ["intended", "별표도 목록이다"]) for r in rows_)]) + "\n")
        filled = finish("review", repo, w)
        shoot(repo, w)
        put(os.path.join(repo, "scripts/tiny.py"), tiny % '("- ", "* ", "셋")')
        got = rc, len(rows_), filled, finish("review", repo, w)
        case("f1426-filled-table-closes", got == (0, 1, (0, True, "CLOSE readers rc=0"), (1, False, "CLOSE readers rc=1")), (got, said))
        gone = []
        for text in (None, tool.replace("\nREADERS = (", "\nOTHERS = (", 1)):
            os.remove(os.path.join(repo, READER_TOOL)) if text is None else put(os.path.join(repo, READER_TOOL), text)
            gone.append(finish("review", repo, w))
        case("f1426-removed-registry-blocks", all(rc in (1, 2) and not shut and line for rc, shut, line in gone), gone)
        put(os.path.join(repo, READER_TOOL), small.replace('"marks"', '"no_such"'))   # 두 트리 모두에 없는 이름 — 견준 것이 없는데 같다고 하지 않는다
        got = finish("review", repo, w)
        case("f1426-unknown-reader-is-unrun", got == (2, False, "CLOSE readers rc=2"), got)
        put(os.path.join(repo, READER_TOOL), small)
        os.remove(os.path.join(w, "review", "diff.base"))
        got = finish("review", repo, w)
        case("f1426-no-base-skips", got[:2] == (0, True) and got[2].startswith("CLOSE readers SKIP — review/diff.base"), got)


def self_test() -> int:
    import tempfile
    rows = []

    def case(name, ok, got=None):
        rows.append(bool(ok))
        print(f"{'PASS' if ok else 'FAIL'}  {name}" + ("" if ok else f" — {got}"))

    with tempfile.TemporaryDirectory() as t:
        for d in ("plan", "code", "review", "gates", "evidence"):
            os.makedirs(os.path.join(t, d))

        def put(rel, s="x\n"):
            open(os.path.join(t, rel), "w", encoding="utf-8").write(s)

        def go(stage, rcs=None, texts=None, **kw):
            seen, lines = [], []

            def fake(argv):
                seen.append(argv)
                key = next((k for k in (rcs or {}) if k in " ".join(argv)), None)
                return (rcs or {}).get(key, 0), (texts or {}).get(key, "")
            return close(stage, t, run=fake, out=lines.append, session="abcdef1234", **kw), seen, "\n".join(lines)

        rc, seen, text = go("review")
        ended = lambda s: [a for a in s if a[:2] == ["run_metrics.py", "end"]]   # noqa: E731
        case("pass-ends-run", rc == 0 and len(ended(seen)) == 1 and seen[-1][3] == "fz-review" and "STAGE-CLOSE review pass" in text, (rc, seen, text))
        case("skip-is-shown", "CLOSE ledger SKIP — " in text, text)
        got = {k: go("review", {"--review-artifact": k})[0] for k in (1, 2, 3, 127, -9)}
        case("child-rc-not-folded", got == {1: 1, 2: 2, 3: 2, 127: 2, -9: 2}, got)
        rc, seen, _ = go("review", {"--review-artifact": 1, "handoff": 2})
        case("unrun-beats-fail · no-end", rc == 2 and not ended(seen), (rc, seen))
        case("fail-still-runs-the-rest", any("check_unmeasured_handoff.py" in a[0] for a in go("review", {"--review-artifact": 1})[1]))
        rc, seen, _ = go("review", end_args=["--gate-issues", "4-K=2"])
        case("end-args-forwarded", seen[-1][-2:] == ["--gate-issues", "4-K=2"], seen[-1])
        case("no-structure-eye-no-row", not any(a[0] == "adoption_record.py" for a in seen))
        rc, seen, text = go("review", {"end --skill": 2})
        case("end-failure-is-not-closed", rc == 2 and "CLOSE end rc=2" in text and "STAGE-CLOSE review unrun" in text, (rc, text))
        rc, _, text = go("review", {"end --skill": 0}, {"end --skill": "RUN_METRICS_UNAVAILABLE x"})
        case("record-unavailable-is-said", rc == 0 and "기록 불가" in text, text)
        put("review/self-review.md", "눈: 2 — x\n- 코드 눈: GPT\n- 구조 눈: 새 Claude\n## 다른 표\n| S9 | x | 고침 | |\n## Lead 처분\n| id | 심각도 | 처분 | 재현 |\n|---|---|---|---|\n"
            "| C1 | 정확성 | 고침 | a.py:1 |\n| S1 | 구조 | 고침 | b.py:2 |\n| S2 | 구조 | 물음 — 3줄 | |\n| S3 | 구조 | 닫음 b.py:3 | |\n| S4 | 구조 | 고침 | |\n")
        put("gates/plan.md")
        _, seen, text = go("review")
        agents = [a[a.index("--only-agent") + 1] for a in seen if "--only-agent" in a]
        rec = [a for a in seen if a[0] == "adoption_record.py"]
        case("structure-eye-adoption", len(rec) == 1 and [rec[0][i] for i in (7, 9, 11, 13)] == ["4", "2", "1", "1"], rec)
        real = call(rec[0]) if rec else (9, "")   # 진짜 기록기가 그 인자를 받는다
        case("structure-eye-accepted-by-recorder", real[0] == 0 and "structure-eye raised=4 adopted=2 partial=1 rejected=1" in real[1], real)
        case("fail-writes-no-adoption", not any(a[0] == "adoption_record.py" for a in go("review", {"--review-artifact": 1})[1]))
        case("claude-eye-audited · ledger", agents == ["fz:arch-lens"] and "CLOSE ledger rc=0" in text, (agents, text))
        rc, seen, text = go("review", {"--only-agent": 1})
        case("no-symbol-calls-warns-not-blocks", rc == 0 and len(ended(seen)) == 1 and "보고에 옮긴다" in text, (rc, text))
        case("symbol-audit-unrun-blocks", go("review", {"--only-agent": 2})[0] == 2)
        wf1, wf2 = "wf_" + "a" * 8 + "-bbb", "wf_" + "1" * 8 + "-aaa"
        put("review/self-review.md", f"눈: 2 — x\n- 코드 눈: 새 Claude — GPT 끔 · {wf1}\n- 구조 눈: 새 Claude — GPT 끔 · {wf2}\n")
        how = lambda: [a[2:-6] for a in go("review")[1] if "--only-agent" in a]   # noqa: E731 — --mcp-audit 와 --only-agent 사이
        case("eye-run-id-read-per-eye", how() == [["--wf", wf1], ["--wf", wf2]], how())
        put("review/self-review.md", f"눈: 2 — x\n- 코드 눈: 새 Claude — GPT 끔\n- 구조 눈: 새 Claude — GPT 끔 · {wf2}\n본문의 {wf1}\n")
        case("eye-without-run-id-is-direct", how() == [["--direct"], ["--wf", wf2]], how())
        old = lambda n: go("review", {"--only-agent": 0}, {"--only-agent": f"  앞선 직접 호출(정보 — 판정하지 않는다): agent-a.jsonl serena {n} · 성공 {n}"})[2]   # noqa: E731
        case("earlier-eye-without-symbols-is-said", "앞서 띄운 같은 눈" in old(0) and "앞서 띄운 같은 눈" not in old(10), old(0))
        put("review/self-review.md", "- 구조 눈: 새 Claude\n## Lead 처분\n| id | 심각도 | 처분 | 재현 |\n|---|---|---|---|\n| S1 | 구조 `a|b` | 고침 | |\n| S2 | 구조 a\\|b | 닫음 b.py:3 | |\n")
        rec = [a for a in go("review")[1] if a[0] == "adoption_record.py"]
        put("review/self-review.md", "- 구조 눈: 새 Claude\n## Lead 처분\n| id | 심각도 | 처분 |\n|---|---|---|\n" + "".join(f"| {i} | major | 고침 |\n" for i in "abcd"))
        case("structure-eye-odd-ids-say-how-many-left", structure_eye(t)[1].endswith("— a, b, c …외 1건"), structure_eye(t))
        case("structure-eye-piped-cell-counted", len(rec) == 1 and [rec[0][i] for i in (7, 9, 13)] == ["2", "1", "1"], rec)
        put("review/self-review.md", "- 구조 눈: 새 Claude\n## Lead 처분\n| id | 심각도 | 처분 | 재현 |\n|---|---|---|---|\n| arch:1 | 구조 | 고침 | |\n")
        _, seen, text = go("review")
        case("unknown-id-is-not-zero", not any(a[0] == "adoption_record.py" for a in seen) and "CLOSE adoption 기록 없음" in text, text)
        # 원장 — MANUAL 만 남으면 막지 않는다 · CHECK 가 하나라도 남으면 막는다
        put("gates/plan.md", f"# Gates: 시험\nROOT: {t}\nSTATE: active\n\n- [ ] M1: 화면을 본다\n  MANUAL: 보인다\n  EVIDENCE: pending\n\n- [ ] C1: 돈다\n  CRITERION: 돈다\n  CHECK: true\n  EXPECT: exit 0\n  EVIDENCE: pending\n")
        led = {k: go("review", {"gate_check.py": 1}, {"gate_check.py": f"plan.md: 2 gates\nUNMET: 1 (met: 1)\n" + v}) for k, v in (("manual", "  M1"), ("check", "  C1"), ("both", "  M1\n  C1"), ("none", ""))}
        case("manual-only-ledger-closes", [led[k][0] for k in ("manual", "check", "both", "none")] == [0, 1, 1, 1] and "사람이 볼 게이트만 남았다(M1)" in led["manual"][2], {k: v[2] for k, v in led.items()})
        for n in (2, 9, 10):
            put(f"plan/plan-v{n}.md")
        a = newest_plan(t)
        put("plan/plan-final.md")
        case("newest-plan-by-number · final-first", a.endswith("plan-v10.md") and newest_plan(t).endswith("plan-final.md"), (a, newest_plan(t)))
        _, seen, text = go("plan")
        saved = lambda: sorted(os.listdir(os.path.join(t, "plan", "closed"))) if os.path.isdir(os.path.join(t, "plan", "closed")) else []   # noqa: E731
        first = saved()
        go("plan")
        again = saved()
        put("plan/plan-final.md", "고친 판\n")
        go("plan", {"--plan-doc": 1})
        failed = saved()
        go("plan")
        case("f1314-closed-plan-kept-once-per-revision", (first, again, failed, saved()) == (["plan-v1.md"], ["plan-v1.md"], ["plan-v1.md"], ["plan-v1.md", "plan-v2.md"])
             and text_of(os.path.join(t, "plan", "closed", "plan-v2.md")) == "고친 판\n", (first, again, failed, saved()))
        case("plan-eye-and-steps", any("--plan-eye" in a and a[-1].endswith("verify-result.md") for a in seen) and "CLOSE steps SKIP" in text, seen)
        put("plan/verify-result.md", "눈: 1 — plan\n- 계획 눈: 새 Claude — GPT 끔\n"), put("plan/steps.json", "{}")
        _, seen, _ = go("plan")
        case("plan-eye-audited-where-it-is-written", any("fz:plan-structure" in a for a in seen) and any(a[-1].endswith("steps.json") for a in seen), seen)
        _, none, _ = go("code")
        put("code/step-1.md"), put("code/step-10.md", "눈: 1 — x\n- 코드 눈: 새 Claude — GPT 끔\n"), put("code/step-2.md")
        _, two, _ = go("code")
        eyed = [a[2] for a in two if "--need-eye" in a]
        put("review/diff.patch")
        table = lambda **kw: [a[3:] for a in go("review", **kw)[1] if "--revert-table" in a]   # noqa: E731
        plain = table()
        put("review/fix.patch", "")
        empty = table()
        put("review/fix.patch")
        fix = ["--diff", os.path.join(t, "review", "fix.patch")]
        case("f1394-fixed-lines-need-the-table-too", (plain, empty, table(), table(root="/r")) == ([[]], [[]], [[], fix], [["--root", "/r"], ["--root", "/r", *fix]]), (plain, empty, table()))
        doc, row = text_of(os.path.join(t, "review", "self-review.md")), "| id | 처분 |\n|---|---|\n| C1 | %s |\n"
        put("review/self-review.md", row % "닫음 — a.py:1")
        fresh = [[(n, a and a[1], bool(s)) for n, a, s in checks("review", t, r, "s") if n == "fix-patch"] for r in (None, "/r")]
        put("review/self-review.md", row % "고침")   # 고친 것이 있는데 견줄 트리가 없다 — 넘기지 않고 재서 '못 쟀다' 로 끝낸다
        fresh.append([(n, a[1], s) for n, a, s in checks("review", t, "/r", "s") if n == "fix-patch"])
        put("review/self-review.md", doc)
        put("review/diff.tree")
        fresh.append([(n, a[1], s) for n, a, s in checks("review", t, "/r", "s") if n == "fix-patch"])
        case("f1394-fix-patch-asked-when-the-repo-is-known", fresh == [[], [("fix-patch", None, True)], *[[("fix-patch", "--check-fix", "")]] * 2], fresh)
        alone = os.path.join(t, "alone")   # 구현 기록이 없는 단독 리뷰 — 처음 diff 는 재지 않고 고친 줄만 잰다. 글자로 읽히지 않는 패치도 빈 것이 아니다
        os.makedirs(os.path.join(alone, "review"))
        got = []
        for raw in (b"", b"+x = '\xe9'\n"):
            Path(alone, "review", "fix.patch").write_bytes(raw)
            got.append([n for n, _, _ in checks("review", alone, None, "s") if n.startswith("reverts")])
        case("f1394-standalone-review-asks-the-fixed-lines", got == [[], ["reverts-fix"]], got)
        case("code-eye-count-gets-the-diff", any("--diff" in a and "--need-eye" in a for a in go("code")[1]))
        case("code-last-step-has-the-eye", [os.path.basename(x) for x in eyed] == ["step-10.md"] and any("fz:review-correctness" in a for a in two), two)
        n = [sum("--step-artifact" in a for a in s) for s in (none, two)]
        case("code-step-each · none-still-asked", n == [1, 3], n)
        every = [ln[8:].split(":")[0] for ln in text_of(GATES_DOC).splitlines() if ln.startswith("## Gate 4")]
        dash = lambda names, v="-": [a for n in names for a in ("--gate-issues", f"{n}={v}")]   # noqa: E731
        case("peer-four", len(go("peer", end_args=dash(every))[1]) == 5, go("peer", end_args=dash(every))[1])
        got = {n: go("peer", end_args=dash([x for x in every if x != n], "0")) for n in every}
        case("peer-missing-gate-not-closed", len(got) > 1 and all(rc == 2 and not ended(seen) and f"CLOSE gates rc=2 — 빠진 Gate: {n}\n" in text for n, (rc, seen, text) in got.items()), got)
        rc, seen, text = go("peer", end_args=dash(every))
        case("peer-all-dash-closes", rc == 0 and len(ended(seen)) == 1 and seen[-1][-2 * len(every):] == dash(every) and "CLOSE gates rc=0" in text, (rc, seen, text))
        case("peer-gate-prefix-accepted", go("peer", end_args=dash([f"Gate {n}" for n in every]))[0] == 0)
        put("no-gates.md", "# 문서\n```\n## Gate 4.4: 울타리 안\n```\n")
        bad = io.StringIO()
        with contextlib.redirect_stderr(bad):   # 해석기의 사용법 글
            rc, seen, text = go("peer", end_args=[*dash(every), "--gate-issues", "4.4=x"])
        case("peer-gates-unreadable-is-unrun", "하나도 뽑지 못했다" in gate_gap(dash(every), os.path.join(t, "no-gates.md"))
             and rc == 2 and not ended(seen) and "CLOSE gates rc=2 — `--` 뒤의 인자" in text, (rc, text, bad.getvalue()[-200:]))
        put("review/lead-findings.json", '{"issues": [], "eyes": ["arch", "fresh", "x"]}')
        case("peer-eyes-audited", [a[4] for a in go("peer", end_args=dash(every))[1] if "--only-agent" in a] == ["fz:review-correctness", "fz:arch-lens"], go("peer")[1])
        wf = "wf_" + "0" * 8 + "-" + "0" * 3
        put("review/lead-findings.json", json.dumps({"issues": [], "eyes": ["arch", f"fresh {wf}"]}))
        got = {a[a.index("--only-agent") + 1]: a for a in go("peer", end_args=dash(every))[1] if "--only-agent" in a}
        case("peer-eye-workflow-run", "--direct" in got["fz:arch-lens"] and got["fz:review-correctness"][2:4] == ["--wf", wf], got)
        # 진짜 자식: 빈 작업 폴더의 code 마감은 통과가 아니고 기록을 닫지 않는다
        with tempfile.TemporaryDirectory() as e:
            lines = []
            rc = close("code", e, out=lines.append)
            case("real-children-empty-workdir-not-pass", rc == 2 and "CLOSE step-1 rc=2" in "\n".join(lines) and not any(x.startswith("RUN ") for x in lines), (rc, lines))
            # 더한 측정 도구 — 작업 전체 diff 는 되돌림 표 검사가 본다: 두 단계 모두 그 칸이 막고, `메모리 검색:` 줄을 적으면 그 말이 사라진다
            for d in ("code", "review"):
                os.makedirs(os.path.join(e, d))
            tool = "diff --git a/tools/probe_width.py b/tools/probe_width.py\nnew file mode 100644\n--- /dev/null\n+++ b/tools/probe_width.py\n@@ -0,0 +1,2 @@\n+def measure_width(view):\n+    return view.width\n"
            open(os.path.join(e, "review", "diff.patch"), "w", encoding="utf-8").write(tool)
            got = {}
            for stage in ("code", "review"):
                for memo in ("", "메모리 검색: 너비 측정 → 0건\n"):
                    open(os.path.join(e, "code", "step-1.md"), "w", encoding="utf-8").write("# Step 1\n\n- tools/probe_width.py 를 더했다\n" + memo)
                    lines = []
                    close(stage, e, out=lines.append)
                    seen_ = "\n".join(lines)
                    got[stage, bool(memo)] = ("CLOSE reverts rc=0" in seen_, "메모리 검색" in seen_)
            case("real-children-new-measure-tool-needs-memory-line", all(got[s, False] == (False, True) and not got[s, True][1] for s in ("code", "review")), got)
        # 실행 번호를 적지 않은 워크플로 눈 — 진짜 점검기가 같은 세션 기록에서 찾아 판정한다. 기록이 어디에도 없으면 여전히 닫지 않는다
        put("plan/verify-result.md", "눈: 1 — plan\n- 계획 눈: 새 Claude — GPT 끔\n")
        put("evidence/tools.md", "[Serena 미사용 — 시험] · context7 미설치\n")
        got = {}
        for typ in ("fz:plan-structure", "general-purpose"):
            run_dir = os.path.join(t, typ[:2], "proj", "abcdef12-x", "subagents", "workflows", "wf_00000000-001")
            os.makedirs(run_dir)
            at = {"timestamp": "2026-01-01T00:00:00Z"}
            rows_ = [{"type": "assistant", **at, "message": {"id": "m1", "content": [{"type": "tool_use", "id": "u1", "name": "Read", "input": {"file_path": "a.py"}}]}},
                     {"type": "user", **at, "message": {"content": [{"type": "tool_result", "tool_use_id": "u1", "content": "x"}]}}]
            open(os.path.join(run_dir, "agent-p1.jsonl"), "w", encoding="utf-8").write("".join(json.dumps(r) + "\n" for r in rows_))
            open(os.path.join(run_dir, "agent-p1.meta.json"), "w", encoding="utf-8").write(json.dumps({"agentType": typ}))
            real = lambda argv, top=os.path.join(t, typ[:2]): call([*argv, "--root", top]) if argv[0] == "fz_wf_metrics.py" else (0, "")   # noqa: E731
            lines = []
            got[typ] = close("plan", t, run=real, out=lines.append, session="abcdef1234"), "wf_00000000-001" in "\n".join(lines)
        case("plan-close-finds-workflow-eye", got == {"fz:plan-structure": (0, True), "general-purpose": (2, False)}, got)
        # 눈이 2026-01-01T00:00:00Z 에 떴다 — 단계를 그 뒤에 열었으면 줄에 알리고, 그 전에 열었거나 연 기록이 없으면 알리지 않는다
        real = lambda argv: call([*argv, "--root", os.path.join(t, "fz")]) if argv[0] == "fz_wf_metrics.py" else (0, "")   # noqa: E731
        got, old = {}, os.environ.get("FZ_RUN_STATE")
        os.environ["FZ_RUN_STATE"] = os.path.join(t, "state")
        try:
            pid = run_metrics.pipeline_id(t, os.environ)
            for at_ in ("", "2025-12-31T23:59:59Z", "2026-01-01T00:00:01Z"):
                if at_:
                    run_metrics.write_marker(run_metrics.state_root(os.environ) / pid, {"run_id": run_metrics.run_id_of(pid, "fz-plan"), "attempt": 1, "started_at": at_})
                lines = []
                got[at_] = close("plan", t, run=real, out=lines.append, session="abcdef1234"), "시작하기 전에 뜬 눈" in "\n".join(lines)
        finally:
            os.environ.pop("FZ_RUN_STATE") if old is None else os.environ.update(FZ_RUN_STATE=old)
        case("eye-from-earlier-stage-is-said", got == {"": (0, False), "2025-12-31T23:59:59Z": (0, False), "2026-01-01T00:00:01Z": (0, True)}, got)
        # 진짜 계산기로 리뷰를 닫는다 — 실행 기록이 닫히는지까지 본다. 판정마다 새 작업 폴더다
        only = lambda argv: call(argv) if argv[0] in ("reflection_rate.py", "run_metrics.py") else (0, "")   # noqa: E731
        got, old = {}, {k: os.environ.get(k) for k in ("FZ_RUN_STATE", "FZ_FINDINGS_ROOT")}
        os.environ["FZ_RUN_STATE"] = os.path.join(t, "state-review")
        try:
            for kind, sts, answer in (("pass", ["resolved"], []), ("fail", ["unresolved"], []), ("deferred", ["resolved", "unresolved"], []), ("deferred-answered", ["resolved", "unresolved"], ["ISSUE-2"]),
                                      ("call-failed", None, []), ("none", [], [])):
                d = os.path.join(t, "rv-" + kind)
                reflection_rate.sample_review(d, *([sts] if sts != [] else []), defer=["ISSUE-002"] if "deferred" in kind else [], answer=answer)
                os.environ["FZ_FINDINGS_ROOT"] = os.path.join(d, "registry")
                call(["run_metrics.py", "start", "--skill", "fz-review", "--work-dir", d])
                lines = []
                rc = close("review", d, run=only, out=lines.append)
                got[kind] = rc, not began_at("review", d), next((ln.split(" — ")[0] for ln in "\n".join(lines).splitlines() if ln.startswith("CLOSE validate")), "")
            d = os.path.join(t, "rv-fail")
            for argv in (["end", "--status", "interrupted"], ["start"]):   # 막힌 리뷰를 중단으로 닫고 다시 열어도 불통과는 남는다
                call(["run_metrics.py", argv[0], "--skill", "fz-review", "--work-dir", d, *argv[1:]])
            got["restarted"] = close("review", d, run=only, out=lambda s: None), not began_at("review", d)
            # 답을 받아 닫은 뒤 같은 폴더에서 새 리뷰를 연다 — 옛 불통과는 새 리뷰를 막지 않는다
            reflection_rate.sample_review(d, ["unresolved"], answer=["ISSUE-001"])
            first = close("review", d, run=only, out=lambda s: None)
            call(["run_metrics.py", "start", "--skill", "fz-review", "--work-dir", d])
            lines = []
            got["old-review"] = first, close("review", d, run=only, out=lines.append), any(ln.startswith("CLOSE validate SKIP") for ln in lines)
            # 원장 밖 판정으로 닫으면 사본이 남는다 — 닫은 시각과 같은 초에 있어도 같은 판정은 다음 리뷰의 것이 아니고 새로 쓴 판정은 다음 리뷰의 것이다
            d, far = os.path.join(t, "rv-unlisted"), time.time() + 3600
            verdict, got["unlisted"] = os.path.join(d, "review", "gpt-validate.json"), []
            for sts in (["resolved"], None, ["unresolved"]):
                if sts:
                    reflection_rate.sample_review(d, sts)
                    os.remove(os.path.join(d, "gpt-rounds.json"))
                    os.replace(os.path.join(d, "review", "gpt-validate-1.json"), verdict)
                    os.utime(verdict, (far, far))   # 닫은 시각 뒤의 파일로 보인다(폴더 복사)
                call(["run_metrics.py", "start", "--skill", "fz-review", "--work-dir", d])
                lines = []
                got["unlisted"].append((close("review", d, run=only, out=lines.append), [ln.split(" — ")[0] for ln in "\n".join(lines).splitlines() if ln.startswith("CLOSE validate")], os.listdir(os.path.join(d, "review", "closed"))))
            d, lines = os.path.join(t, "rv-nocopy"), []   # 사본을 둘 자리가 파일이다
            reflection_rate.sample_review(d, ["resolved"])
            os.rename(os.path.join(d, "review", "gpt-validate-1.json"), os.path.join(d, "review", "gpt-validate.json"))
            os.remove(os.path.join(d, "gpt-rounds.json"))
            call(["run_metrics.py", "start", "--skill", "fz-review", "--work-dir", d])
            got["end-fails"] = close("review", d, end_args=("--no-such",), run=only, out=lines.append), os.path.exists(os.path.join(d, "review", "closed"))
            open(os.path.join(d, "review", "closed"), "w").close()
            lines = []
            got["nocopy"] = close("review", d, run=only, out=lines.append), [ln.split(" — ")[0] for ln in lines if ln.startswith(("CLOSE validate 사본", "STAGE-CLOSE"))]
        finally:
            for k, was in old.items():
                os.environ.pop(k, None) if was is None else os.environ.update({k: was})
        case("f1419-review-close — 재확인이 불통과 · 답 없는 미룸 · 끝나지 못한 호출이면 기록을 닫지 않는다. 답이 있거나 옛 리뷰의 것이면 닫는다 · 사본을 두지 못하면 알린다",
             got == {"pass": (0, True, "CLOSE validate rc=0"), "fail": (1, False, "CLOSE validate rc=1"), "deferred": (1, False, "CLOSE validate rc=1"),
                     "deferred-answered": (0, True, "CLOSE validate rc=0"), "call-failed": (2, False, "CLOSE validate rc=2"), "none": (0, True, "CLOSE validate SKIP"),
                     "restarted": (1, False), "old-review": (0, 0, True),
                     "unlisted": [(0, ["CLOSE validate rc=0", "CLOSE validate 사본 review/closed/gpt-validate-v1.json"], ["gpt-validate-v1.json"]), (0, ["CLOSE validate SKIP"], ["gpt-validate-v1.json"]), (1, ["CLOSE validate rc=1"], ["gpt-validate-v1.json"])],
                     "end-fails": (2, False), "nocopy": (0, ["CLOSE validate 사본을 남기지 못했다", "STAGE-CLOSE review pass"])}, got)

        def timed(name, index, planted, long=False):
            """실행 기록에 행을 심고 진짜 기록기로 fz-code 를 열고 닫는다 → (마감의 종료 값, TIME-OVER 줄들)."""
            d, root, now = os.path.join(t, name), os.path.join(t, name + "-log"), time.time()
            iso = lambda ago: time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now - ago * 60))   # noqa: E731
            os.makedirs(d)
            os.makedirs(os.path.join(root, "p"))
            with open(os.path.join(d, "index.md"), "w", encoding="utf-8") as fh:
                fh.write(index.replace("@", iso(90)))
            ev = lambda ago, *content: json.dumps({"timestamp": iso(ago), "message": {"content": list(content)}}) + "\n"   # noqa: E731
            with open(os.path.join(root, "p", "sess-time.jsonl"), "w", encoding="utf-8") as fh:
                fh.write(ev(60) + ev(30, {"type": "tool_use", "id": "q", "name": "AskUserQuestion"}) + ev(25, {"type": "tool_result", "tool_use_id": "q"}))
                fh.writelines(ev(10, {"type": "text", "text": "x" * 1_000_000}) for _ in range(5 if long else 0))
            old = {k: os.environ.get(k) for k in ("FZ_RUN_STATE", "CLAUDE_CODE_SESSION_ID")}
            os.environ.update(FZ_RUN_STATE=os.path.join(t, name + "-state"), CLAUDE_CODE_SESSION_ID="sess-time")
            try:
                call(["run_metrics.py", "start", "--skill", "fz-code", "--work-dir", d, "--projects-root", root])
                home = run_metrics.state_root(os.environ) / run_metrics.pipeline_id(d, os.environ)
                mark = run_metrics.open_markers(home)[-1][2]
                if long:   # 45분 전에 연 단계로 만든다
                    mark.write_text(json.dumps({**run_metrics.read_marker(mark), "started_at": iso(45)}), encoding="utf-8")
                with open(home / run_metrics.RUNS_FILE, "a", encoding="utf-8") as fh:
                    fh.writelines(json.dumps({"skill": s, "run_id": s, "status": "completed", "started_at": iso(ago), "active_min": m}) + "\n" for s, ago, m in planted)
                lines = []
                rc = close("code", d, run=lambda a: call(a) if a[0] == "run_metrics.py" else (0, ""), out=lines.append, end_args=("--projects-root", root))
                return rc, [ln for ln in lines if ln.startswith("TIME-OVER")]
            finally:
                for k, was in old.items():
                    os.environ.pop(k, None) if was is None else os.environ.update({k: was})
        ten, tail = "- **예상**: 10분 · 시작: @\n", " — 까닭과 줄일 길을 사용자에게 알린다"
        got = timed("over", ten, [("fz-plan", 80, 15), ("fz-commit", 60, 3)], long=True)
        case("f1402-over-twice-said — 긴 대화로 닫은 단계까지 더해 예상의 두 배를 넘으면 알린다(F-1402 · F-1465)", got == (0, ["TIME-OVER 예상 10분 · 지난 58분" + tail]), got)
        got = timed("once", ten, [("fz-fix", 80, 15), ("fz-plan", 70, 9)]), timed("gap", ten, [("fz-plan", 80, 15), ("fz-fix", 70, 9)])
        case("f1402-said-once — 앞 마감이 알렸으면 조용하다 · 마감을 거치지 않는 스킬이 넘긴 것은 다음 마감이 알린다(F-1402)",
             got == ((0, []), (0, ["TIME-OVER 예상 10분 · 지난 24분" + tail])), got)
        got = timed("exact", "예상: 10분 · 시작: @\n", [("fz-fix", 80, 20)]), timed("exact1", "예상: 10분 · 시작: @\n", [("fz-fix", 80, 20.6)])
        case("f1402-exactly-twice-quiet — 두 배까지는 조용하다(F-1402)", got == ((0, []), (0, ["TIME-OVER 예상 10분 · 지난 21분" + tail])), got)
        got = timed("early", ten, [("fz-fix", 95, 30)])
        case("f1402-before-start-not-counted — 예상을 적기 전에 연 기록은 더하지 않는다(F-1402)", got == (0, []), got)
        got = timed("none", "# 머리\n", [("fz-fix", 80, 30)]), timed("odd", "예상: 10분 · 시작: 모름\n", [("fz-fix", 80, 30)])
        case("f1402-no-estimate-quiet — 예상 줄이 없거나 시각을 읽지 못하면 아무 일도 없다(F-1402)", got == ((0, []), (0, [])), got)
        got = timed("blank", ten, [("fz-fix", 80, 30), ("fz-fix", 70, None)])
        case("f1402-unmeasured-said — 재지 못한 기록의 수를 함께 적는다(F-1402)", got == (0, ["TIME-OVER 예상 10분 · 지난 30분 · 재지 못한 기록 1개" + tail]), got)
        names = {a[0] for s in SKILL for a in go(s)[1]}
        case("children-exist", all(os.path.isfile(os.path.join(HERE, n)) for n in names) and len(names) >= 9, sorted(names))
        closed_cells(case, t)
    print(f"self-test {sum(rows)}/{len(rows)} passed")
    return 0 if all(rows) else 1


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv == ["--self-test"]:
        return self_test()
    rest = argv[argv.index("--") + 1:] if "--" in argv else []
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("stage", choices=sorted(SKILL))
    ap.add_argument("--work-dir", required=True)
    ap.add_argument("--root", help="plan: 계획이 가리키는 파일을 찾을 레포 · code · review: 되돌림 표가 파이썬 자체 시험을 구문으로 가를 때 읽는 레포")
    a = ap.parse_args(argv[:argv.index("--")] if "--" in argv else argv)
    if a.root and a.stage == "peer":
        ap.error("--root 는 peer 단계가 읽지 않는다")
    if not os.path.isdir(a.work_dir):
        print(f"UNRUN: 작업 폴더가 없다 — {a.work_dir}", file=sys.stderr)
        return 2
    return close(a.stage, os.path.abspath(a.work_dir), a.root, rest, os.environ.get("CLAUDE_CODE_SESSION_ID", ""))


if __name__ == "__main__":
    sys.exit(main())
