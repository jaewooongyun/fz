#!/usr/bin/env python3
# lint:no-root-anchor — 플러그인 루트를 참조하지 않는다. validate 판정 · 기각 목록 파일을 인자로만 받는다
"""reflection_rate.py — validate 판정(gpt_verification_schema)의 상태 칸으로 Reflection Rate 를 다시 센다.

GPT 가 적은 `feedback_reflection_rate` 숫자는 쓰지 않는다 — 상태 칸(issue_resolutions[].resolution_status)이 정본이고,
숫자가 다르면 WARN 으로 알린다. 정책 정본: modules/cross-validation.md § Reflection Rate.

분모 N = 판정 이슈 수 − 인정된 withdrawn
  withdrawn = 원 지적자(GPT)가 Lead 의 반박 근거를 코드에서 확인하고 지적을 거둔 것. 두 모델이 모두 '결함 아님' 이라 할 때만 분모에서 빠진다
  ⛔ 인정 조건: 그 issue_id 가 --rejections 목록에 있고 그 행에 evidence(`path:line`)와 reason 이 있다.
     목록 밖 · 근거 없는 행의 withdrawn 은 unresolved 로 센다(WARN) — Lead 가 근거 없이 빼거나 GPT 가 혼자 거두는 길을 막는다
Rate = (resolved×1.0 + partially_resolved×0.5) / N · N=0 이면 N/A(vacuous)
표본 상태: N<10 preliminary · 10≤N<30 provisional · N≥30 stable

사용:
  python3 scripts/reflection_rate.py --validate gpt-validate.json [--rejections review/rejections.json]
  python3 scripts/reflection_rate.py --self-test
--rejections 파일: {"rejections": [{"issue_id": "ISSUE-003", "evidence": "src/a.swift:12", "reason": "…"}]}
stdout 첫 줄: `reflection-rate: R=0.750 N=6 status=preliminary gate=preliminary · resolved 4 · partial 1 · unresolved 1 · regressed 0 · withdrawn 2`
  gate = 임계 판정(반올림 전 값) — vacuous(N=0) · preliminary(N<10 · 판정 보류) · pass(≥0.80) · fail. 게이트는 R 숫자가 아니라 이 칸을 읽는다
exit: 0 계산함 / 2 판정 불가(파일 · 형식 · 중복 id · 모르는 상태 — ⛔ 통과 아님)
"""
from __future__ import annotations

import argparse
import json
import re
import sys

STATUSES = ("resolved", "partially_resolved", "unresolved", "regressed", "withdrawn")
THRESHOLD, GATE_MIN_N = 0.80, 10   # 정본: modules/cross-validation.md § Reflection Rate threshold(N≥10 에서만 ≥80% gating · N=0 vacuous)
EVIDENCE_RE = re.compile(r"\S+:\d+")


class Unrun(Exception):
    pass


def load(path):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, json.JSONDecodeError) as e:
        raise Unrun(f"{path} 를 읽지 못했다 — {e}")


def accepted_ids(rej):
    """근거를 갖춘 기각 id — evidence 가 `path:line` 꼴이고 reason 이 비지 않은 행만."""
    if rej is None:
        return set(), []
    rows = rej.get("rejections") if isinstance(rej, dict) else None
    if not isinstance(rows, list):
        raise Unrun("rejections 파일에 rejections 배열이 없다")
    ok, weak = set(), []
    for r in rows:
        iid = r.get("issue_id") if isinstance(r, dict) else None
        if not isinstance(iid, str):
            raise Unrun(f"rejections 행에 issue_id 가 없다 — {r!r}")
        if EVIDENCE_RE.search(str(r.get("evidence") or "")) and str(r.get("reason") or "").strip():
            ok.add(iid)
        else:
            weak.append(iid)
    return ok, weak


def compute(val, rej=None):
    """반환 (요약 줄, WARN 줄 목록, 값 dict)."""
    items = val.get("issue_resolutions") if isinstance(val, dict) else None
    if not isinstance(items, list):
        raise Unrun("issue_resolutions 배열이 없다")
    ok, weak = accepted_ids(rej)
    warn = [f"근거 없는 기각 행(evidence `path:line` · reason 필요) — withdrawn 으로 인정하지 않는다: {', '.join(weak)}"] if weak else []
    seen, n = set(), dict.fromkeys(STATUSES, 0)
    unlisted = []
    for it in items:
        iid, st = it.get("issue_id"), it.get("resolution_status")
        if iid in seen:
            raise Unrun(f"issue_id 중복 — {iid}")
        seen.add(iid)
        if st not in STATUSES:
            raise Unrun(f"모르는 resolution_status — {iid}: {st!r}")
        if st == "withdrawn" and iid not in ok:
            unlisted.append(iid)
            st = "unresolved"
        n[st] += 1
    if unlisted:
        warn.append(f"근거를 갖춘 기각 목록 밖의 withdrawn — unresolved 로 셌다: {', '.join(unlisted)}")
    denom = len(items) - n["withdrawn"]
    rate = None if denom == 0 else (n["resolved"] + 0.5 * n["partially_resolved"]) / denom
    status = "vacuous" if denom == 0 else "preliminary" if denom < 10 else "provisional" if denom < 30 else "stable"
    gpt = val.get("feedback_reflection_rate")
    if isinstance(gpt, (int, float)) and rate is not None and abs(gpt - rate) > 0.005:
        warn.append(f"GPT 가 적은 feedback_reflection_rate {gpt} ≠ 상태 칸 재계산 {rate:.2f} — 재계산 값을 쓴다")
    r = "N/A" if rate is None else f"{rate:.3f}"
    # 임계 판정은 반올림 전 값으로 — 0.795 가 R=0.80 으로 찍혀 통과로 읽히지 않게(GPT check P2)
    gate = "vacuous" if rate is None else "preliminary" if denom < GATE_MIN_N else "pass" if rate >= THRESHOLD else "fail"
    line = (f"reflection-rate: R={r} N={denom} status={status} gate={gate} · resolved {n['resolved']} · partial {n['partially_resolved']} · "
            f"unresolved {n['unresolved']} · regressed {n['regressed']} · withdrawn {n['withdrawn']}")
    return line, warn, {"rate": rate, "n": denom, "status": status, "gate": gate, **n}


def self_test() -> int:
    cases = []

    def case(name, ok, got=None):
        cases.append(ok)
        print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else f" — {got}"))

    def v(*sts, rate=None):
        d = {"issue_resolutions": [{"issue_id": f"ISSUE-{i:03d}", "resolution_status": s} for i, s in enumerate(sts, 1)]}
        if rate is not None:
            d["feedback_reflection_rate"] = rate
        return d

    def rj(*ids, evidence="src/a.swift:12", reason="그 줄이 이미 막는다"):
        return {"rejections": [{"issue_id": i, "evidence": evidence, "reason": reason} for i in ids]}

    base = ("resolved",) * 4 + ("partially_resolved", "unresolved")
    _, _, x = compute(v(*base))
    case("formula — (resolved + 0.5 partial) / N", x["rate"] == 0.75 and x["n"] == 6, x)
    _, w, x = compute(v(*base, "withdrawn", "withdrawn"), rj("ISSUE-007", "ISSUE-008"))
    case("withdrawn-listed — 근거를 갖춘 기각 목록의 withdrawn 은 분모에서 빠진다", x["rate"] == 0.75 and x["n"] == 6 and x["withdrawn"] == 2 and not w, (x, w))
    _, w, x = compute(v(*base, "withdrawn"))
    case("withdrawn-unlisted — 목록 밖 withdrawn 은 unresolved 로 센다(WARN)", x["n"] == 7 and x["unresolved"] == 2 and any("목록 밖" in s for s in w), (x, w))
    _, w, x = compute(v(*base, "withdrawn"), rj("ISSUE-007", evidence="코드를 보면 안다"))
    case("withdrawn-weak-evidence — evidence 에 path:line 이 없으면 인정하지 않는다", x["n"] == 7 and any("근거 없는" in s for s in w), (x, w))
    _, w, x = compute(v(*base, "withdrawn"), rj("ISSUE-007", reason=" "))
    case("withdrawn-no-reason — reason 이 비면 인정하지 않는다", x["n"] == 7, x)
    line, _, x = compute(v("withdrawn"), rj("ISSUE-001"))
    case("all-withdrawn — N=0 이면 R=N/A · vacuous", x["rate"] is None and x["n"] == 0 and "R=N/A" in line and "vacuous" in line, line)
    _, w, x = compute(v(*base, rate=0.9))
    case("gpt-rate-mismatch — GPT 숫자와 다르면 WARN · 재계산 값", x["rate"] == 0.75 and any("재계산" in s for s in w), w)
    _, w, _ = compute(v(*base, rate=0.75))
    case("gpt-rate-match — 같으면 WARN 없음", not w, w)
    st = [compute(v(*("resolved",) * k))[2]["status"] for k in (9, 10, 29, 30)]
    case("sample-status — 9 preliminary · 10 provisional · 29 provisional · 30 stable",
         st == ["preliminary", "provisional", "provisional", "stable"], st)
    bad = []
    for d, r in ((v("resolved", "fixed"), None), ({"issue_resolutions": [{"issue_id": "ISSUE-001", "resolution_status": "resolved"}] * 2}, None),
                 ({}, None), (v("resolved"), {"rows": []}), (v("resolved"), {"rejections": [{"evidence": "a:1"}]})):
        try:
            compute(d, r)
            bad.append(d)
        except Unrun:
            pass
    case("unrun — 모르는 상태 · 중복 id · 배열 없음 · 기각 파일 형식 밖은 판정 불가", not bad, bad)
    import os
    import subprocess
    import tempfile
    with tempfile.TemporaryDirectory() as td:
        vp, rp = os.path.join(td, "v.json"), os.path.join(td, "r.json")
        json.dump(v(*base, "withdrawn"), open(vp, "w", encoding="utf-8"))
        json.dump(rj("ISSUE-007"), open(rp, "w", encoding="utf-8"))
        ok = subprocess.run([sys.executable, __file__, "--validate", vp, "--rejections", rp], capture_output=True, text=True)
        miss = subprocess.run([sys.executable, __file__, "--validate", os.path.join(td, "none.json")], capture_output=True, text=True)
        case("cli — 계산 exit 0 · 첫 줄 요약 · 파일 없음 exit 2",
             ok.returncode == 0 and ok.stdout.startswith("reflection-rate: R=0.750 N=6") and miss.returncode == 2,
             (ok.returncode, ok.stdout[:80], miss.returncode))
    g = [compute(v(*(("resolved",) * 79 + ("partially_resolved",) + ("unresolved",) * 20)))[2], compute(v(*(("resolved",) * 8 + ("unresolved",) * 2)))[2],
         compute(v(*(("resolved",) * 4 + ("unresolved",) * 6)))[2], compute(v(*(("resolved",) * 8 + ("unresolved",) * 1)))[2]]
    case("threshold-before-rounding — 0.795(N=100)는 gate=fail · 0.80(N=10) pass · 0.40(N=10) fail · N<10 preliminary(판정 보류)",
         [x["gate"] for x in g] == ["fail", "pass", "fail", "preliminary"] and compute(v(*(("resolved",) * 79 + ("partially_resolved",) + ("unresolved",) * 20)))[0].startswith("reflection-rate: R=0.795"),
         [(round(x["rate"], 4), x["gate"]) for x in g])
    print(f"self-test {sum(cases)}/{len(cases)} passed")
    return 0 if all(cases) else 1


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--validate")
    ap.add_argument("--rejections")
    ap.add_argument("--self-test", action="store_true")
    a = ap.parse_args()
    if a.self_test:
        return self_test()
    if not a.validate:
        print("UNRUN: --validate 가 필요하다 (또는 --self-test)", file=sys.stderr)
        return 2
    try:
        line, warn, _ = compute(load(a.validate), load(a.rejections) if a.rejections else None)
    except Unrun as e:
        print(f"UNRUN: {e} (⛔ 통과 아님)", file=sys.stderr)
        return 2
    print(line)
    for w in warn:
        print(f"WARN: {w}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
