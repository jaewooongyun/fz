#!/usr/bin/env python3
# lint:no-root-anchor — 플러그인 루트를 참조하지 않는다. validate 판정 · 기각 목록 파일을 인자로만 받는다
"""reflection_rate.py — validate 판정(gpt_verification_schema)의 상태 칸으로 남은 지적을 세어 통과를 정한다. 반영률은 기록이다.

GPT 가 적은 `feedback_reflection_rate` 숫자는 읽지 않는다 — 상태 칸(issue_resolutions[].resolution_status)이 정본이다.
정책 정본: modules/cross-validation.md § Reflection Rate.

분모 N = 판정 이슈 수 − 인정된 withdrawn
  withdrawn = 원 지적자(GPT)가 Lead 의 반박 근거를 코드에서 확인하고 지적을 거둔 것. 두 모델이 모두 '결함 아님' 이라 할 때만 분모에서 빠진다
  ⛔ 인정 조건: 그 issue_id 가 --rejections 목록에 있고 그 행에 evidence(`path:line`)와 reason 이 있다.
     목록 밖 · 근거 없는 행의 withdrawn 은 unresolved 로 센다(WARN) — Lead 가 근거 없이 빼거나 GPT 가 혼자 거두는 길을 막는다
Rate = (resolved×1.0 + partially_resolved×0.5) / N · N=0 이면 N/A
통과(gate) = 남은 지적(unresolved · partially_resolved · regressed)이 0. 비율과 N 은 통과를 정하지 않는다(2026-12-24)

미룸(F-977) = 레지스트리의 열린 엔트리(entries/ 에 있는 F-ID)로 넘긴 지적. 분모에서 빼고 `deferred k` 로 따로 낸다
  ⛔ 인정 조건: --deferrals 파일의 review_id 가 validate 응답의 original_review_id 와 같고(다르거나 없으면 미룸 0)
     · 그 파일의 validate_sha256 이 --validate 파일 바이트의 sha256 과 같고(review_id 는 모델이 쓰는 REV 번호라 리뷰마다 같을 수 있다 — 다르거나 없으면 미룸 0 · F-983)
     · 그 파일에 origin_sha256 이 있으면 --origin(원본 리뷰 — validate 의 원본 이슈를 뽑은 파일) 바이트 sha256 과 같고(다르거나
     --origin 이 없으면 미룸 0 · 필드 없는 옛 형식은 이 조건 없이 센다 · F-992) 그 행의 finding 이 열린 엔트리다. regressed · 인정된 withdrawn 은 미룰 수 없다. 근거 없는 행은 WARN 뒤 원래 상태로 센다
  판정: 미룸을 뺀 나머지에 남은 지적(regressed 포함)이 있으면 fail · 그 밖에 미룸이 있으면 gate=deferred
  ⛔ deferred 는 통과가 아니다 — 미룸 목록을 싣고 사용자에게 묻는다(modules/cross-validation.md § Reflection Rate)

사용:
  python3 scripts/reflection_rate.py --validate gpt-validate.json [--rejections review/rejections.json]
                                     [--deferrals review/deferrals.json [--origin <원본 리뷰>] [--findings-root <레지스트리>]]
  python3 scripts/reflection_rate.py --self-test
--rejections 파일: {"rejections": [{"issue_id": "ISSUE-003", "evidence": "src/a.swift:12", "reason": "…"}]}
--deferrals 파일: {"review_id": "<validate 응답 original_review_id>", "validate_sha256": "<shasum -a 256 그 validate 파일>",
                  "origin_sha256": "<shasum -a 256 원본 리뷰 파일>"(선택), "deferrals": [{"issue_id": "ISSUE-004", "finding": "F-977"}]}
  레지스트리 루트 = --findings-root · 없으면 env FZ_FINDINGS_ROOT · 루트가 없거나 entries/ 를 읽지 못하면 판정 불가(exit 2)
stdout 첫 줄: `reflection-rate: R=0.750 N=6 gate=fail · resolved 4 · partial 1 · unresolved 1 · regressed 0 · withdrawn 2`
  gate = pass(남은 지적 0 — 볼 지적이 없던 N=0 도) · fail(1건이라도 남음) · deferred. 게이트는 R 숫자가 아니라 이 칸을 읽는다
  인정된 미룸이 있으면 줄 끝에 ` · deferred k` — R · N 은 미룸을 뺀 값이다. 미룸 0 이면 줄은 미룸 없는 실행과 바이트 같다
  인정한 미룸 행마다 다음 줄에 `DEFER: <issue_id> <F-ID>` — 승인 질문은 이 줄들을 싣는다(WARN 으로 거르지 않는다 · F-984)
  stdout 은 한 줄이 한 레코드다 — 값 안 줄 경계(str.splitlines 가 줄로 보는 글자 전부)는 글자(`\n` · `\u2028` …)로 내서 WARN 값이
  `DEFER:` 줄을 만들지 못한다(F-987 · F-991)
exit: 0 계산함 / 2 판정 불가(파일 · 형식 · 중복 id · 모르는 상태 · 레지스트리 조회 실패 — ⛔ 통과 아님)
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys

import fz_readers

STATUSES = ("resolved", "partially_resolved", "unresolved", "regressed", "withdrawn")
OPEN = ("unresolved", "partially_resolved", "regressed")   # 남은 지적 — 하나라도 있으면 통과가 아니다(modules/cross-validation.md § Reflection Rate)
EVIDENCE_RE = re.compile(r"\S+:\d+")
LINE_BREAKS = str.maketrans({c: repr(c)[1:-1] for c in "\n\r\x0b\x0c\x1c\x1d\x1e\x85\u2028\u2029"})   # str.splitlines 의 줄 경계 전부 → 글자(F-991)


ENTRY_SLUG = re.compile(r"^(F-\d{3,}[a-z]?)-[a-z0-9-]+$")   # check_findings_hygiene.SLUG 와 같은 문법 — 엔트리 파일 이름(.md 앞)


class Unrun(Exception):
    pass


def load(path):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, json.JSONDecodeError) as e:
        raise Unrun(f"{path} 를 읽지 못했다 — {e}")


def one_line(s):
    """stdout 레코드 한 줄 — 값 안 줄 경계를 글자로 바꾼다(F-987 · F-991)."""
    return s.translate(LINE_BREAKS)


def file_sha(path):
    """--origin 원본 리뷰 파일 바이트 sha256 — 못 읽으면 판정 불가(F-992)."""
    try:
        with open(path, "rb") as f:
            return hashlib.sha256(f.read()).hexdigest()
    except OSError as e:
        raise Unrun(f"{path} 를 읽지 못했다 — {e}")


def load_validate(path):
    """--validate 파일을 한 번 읽어 (판정, 바이트 sha256) — 미룸 묶음(F-983)이 판독한 바로 그 바이트를 본다(F-989)."""
    try:
        with open(path, "rb") as f:
            raw = f.read()
        return json.loads(raw.decode("utf-8")), hashlib.sha256(raw).hexdigest()
    except (OSError, ValueError) as e:
        raise Unrun(f"{path} 를 읽지 못했다 — {e}")


EMPTY_RE = re.compile(r"\s*(?:(?:해당\s*|(?:추가|남은)\s*작업\s*)?없(?:음|습니다|다)(?:\s*[-—]\s*(?:완료|끝|반영함|처리함))?|none|n/?a|[-—])?\.?\s*", re.I)   # 처방 칸을 비운 말 — 처방이 아니다


def accepted_ids(rej, val):
    """근거를 갖춘 기각 id — evidence 가 `path:line` 꼴이고 reason 이 비지 않으며 비용(범위 밖 · 공개 표면)뿐이 아닌 행만.
    판정 파일이 그 지적에 처방(`remaining_work`)을 적었으면 `simpler`(결함이 아니어도 이 처방이 더 단순한가 — 답 한 줄)도 있어야 한다(F-1313)."""
    items = val.get("issue_resolutions") or []
    prescribed = {i.get("issue_id") for i in items if isinstance(i, dict) and not EMPTY_RE.fullmatch(str(i.get("remaining_work") or ""))}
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
        reason = str(r.get("reason") or "")
        if EVIDENCE_RE.search(str(r.get("evidence") or "")) and reason.strip() and not fz_readers.cost_excuse(reason) \
                and (iid not in prescribed or str(r.get("simpler") or "").strip()):
            ok.add(iid)
        else:
            weak.append(iid)
    return ok, weak


def open_findings(root):
    """레지스트리 entries/ 의 F-ID 집합(엔트리 파일 `F-123[a-z]-<slug>.md` 의 앞 토막 · 폴더는 엔트리가 아니다). 루트 없음 · entries/ 없음 · 조회 실패는 판정 불가다 —
    미룸을 근거 없이 인정하지도, 조용히 0 으로 만들지도 않는다. 순회는 os.scandir(glob 은 읽지 못한 폴더를 빈 목록으로 낸다 · F-793)."""
    if not root:
        raise Unrun("미룸을 대조할 레지스트리 루트가 없다(--findings-root · FZ_FINDINGS_ROOT)")
    ids = set()
    try:
        with os.scandir(os.path.join(root, "entries")) as it:
            for e in it:
                m = ENTRY_SLUG.match(e.name[:-3]) if e.name.endswith(".md") else None
                if m and e.is_file():
                    ids.add(m.group(1))
    except OSError as e:
        raise Unrun(f"레지스트리 entries/ 를 읽지 못했다 — {e}")
    return ids


def deferral_rows(dfr, val, val_sha=None, origin_sha=None):
    """미룸 파일 → (행 목록, WARN). review_id 가 validate 응답 original_review_id 와 다르거나 없으면 · validate_sha256 이
    --validate 파일 바이트의 sha256(val_sha)과 다르거나 없으면 빈 목록 — 앞 리뷰 · 앞 라운드의 미룸 파일이 이 판정에 들지 않는다(F-983)."""
    if dfr is None:
        return [], []
    rows = dfr.get("deferrals") if isinstance(dfr, dict) else None
    if not isinstance(rows, list) or not all(isinstance(r, dict) and isinstance(r.get("issue_id"), str) for r in rows):
        raise Unrun("deferrals 파일에 deferrals 배열(issue_id 가 있는 행)이 없다")
    rid = dfr.get("review_id")
    if not rid or rid != val.get("original_review_id"):
        return [], ["deferrals: review_id 불일치 — 미룸 무시"]
    sha = dfr.get("validate_sha256")
    if not sha or sha != val_sha:
        return [], ["deferrals: validate_sha256 불일치 — 이 validate 파일의 미룸이 아니다 · 미룸 무시"]
    if "origin_sha256" in dfr and (origin_sha is None or dfr["origin_sha256"] != origin_sha):   # 키가 있으면 --origin 이 있어야 한다 — null 키 == None 으로 통과시키지 않는다
        return [], ["deferrals: origin_sha256 불일치(--origin 원본 리뷰 파일) — 이 리뷰의 미룸이 아니다 · 미룸 무시(F-992)"]
    return rows, []


def compute(val, rej=None, dfr=None, findings_root=None, val_sha=None, origin_sha=None):
    """반환 (요약 줄, WARN 줄 목록, 값 dict — accepted = 인정한 (issue_id, F-ID) 목록). val_sha = --validate 파일 바이트 sha256."""
    items = val.get("issue_resolutions") if isinstance(val, dict) else None
    if not isinstance(items, list):
        raise Unrun("issue_resolutions 배열이 없다")
    ok, weak = accepted_ids(rej, val)
    warn = [f"근거 없는 기각 행(evidence `path:line` · reason 필요 · 범위나 공개 표면은 사유가 아니라 물음 · 판정에 remaining_work 가 있으면 simpler 답 한 줄) — withdrawn 으로 인정하지 않는다: {', '.join(weak)}"] if weak else []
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
    rows, w = deferral_rows(dfr, val, val_sha, origin_sha)
    warn += w
    deferred, accepted = 0, []
    if rows:
        opened = open_findings(findings_root)
        final = {it.get("issue_id"): ("unresolved" if it.get("issue_id") in unlisted else it.get("resolution_status")) for it in items}
        done = set()
        for r in rows:
            iid, fid, st = r["issue_id"], r.get("finding"), final.get(r["issue_id"])
            why = ("판정에 없는 issue_id" if st is None else "regressed 는 미룰 수 없다" if st == "regressed"
                   else "이미 분모 밖(withdrawn)" if st == "withdrawn" else "같은 issue_id 중복" if iid in done
                   else "finding 이 F-ID 문자열이 아니다" if not isinstance(fid, str)
                   else "열린 레지스트리 엔트리가 아니다" if fid not in opened else None)
            if why:
                warn.append(f"미룸 인정 안 함 — {iid}({fid}): {why} · 원래 상태로 센다")
                continue
            done.add(iid)
            accepted.append((iid, fid))
            n[st] -= 1
            deferred += 1
    denom = len(items) - n["withdrawn"] - deferred
    rate = None if denom == 0 else (n["resolved"] + 0.5 * n["partially_resolved"]) / denom
    r = "N/A" if rate is None else f"{rate:.3f}"
    gate = "fail" if any(n[s] for s in OPEN) else "pass"
    if deferred and gate != "fail":
        gate = "deferred"   # 통과가 아니다 — 미룸 목록을 싣고 묻는다(F-977)
    line = (f"reflection-rate: R={r} N={denom} gate={gate} · resolved {n['resolved']} · partial {n['partially_resolved']} · "
            f"unresolved {n['unresolved']} · regressed {n['regressed']} · withdrawn {n['withdrawn']}" + (f" · deferred {deferred}" if deferred else ""))
    return line, warn, {"rate": rate, "n": denom, "gate": gate, "deferred": deferred, "accepted": accepted, **n}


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
    got = [compute(v(*base, "withdrawn"), rj("ISSUE-007", reason=r))[2]["n"] for r in ("이번 범위 밖이다", "공개 API 라서 바꾸지 않는다", "범위 밖 — TICKET-0123 으로 넘김", "공개 API 는 그대로다 — 호출자 영향 없음")]
    case("withdrawn-cost-excuse — 범위 · 공개 표면이 사유면 인정하지 않는다 · 넘긴 티켓이 있거나 비용 말이 아니면 인정", got == [7, 7, 6, 6], got)
    got = []
    for work, simpler in (("뷰를 지난번 값과 비교해 알린다", None), ("뷰를 지난번 값과 비교해 알린다", " "), ("뷰를 지난번 값과 비교해 알린다", "더 단순하다 — 감시 자리 하나로 준다 · 고침으로 옮김"), (None, None), ("없음", None), ("N/A", None), ("없음 처리한 분기를 되살린다", None),
                          ("없습니다", None), ("추가 작업 없음", None), ("없음 — 완료", None), ("없음 — 다만 시험을 더한다", None)):
        d, r = v(*base, "withdrawn"), rj("ISSUE-007")
        d["issue_resolutions"][-1]["remaining_work"] = work
        r["rejections"][0]["simpler"] = simpler
        got.append(compute(d, r)[2]["n"])
    case("f1313-rejected-prescription-needs-answer — 기각한 지적에 처방이 있는데 '더 단순한가' 답이 없으면 인정하지 않는다 · 처방 칸의 '없음 · N/A' 는 처방이 아니다", got == [7, 7, 6, 6, 6, 6, 7, 6, 6, 6, 7], got)
    line, _, x = compute(v("withdrawn"), rj("ISSUE-001"))
    case("all-withdrawn — N=0 이면 R=N/A · 남은 지적이 없으니 pass", x["rate"] is None and x["gate"] == "pass" and "R=N/A N=0 gate=pass " in line, line)
    line, w, x = compute(v(*base, rate=0.9))
    case("gpt-rate-ignored — GPT 가 적은 비율은 읽지 않는다(같은 출력 · WARN 없음)", x["rate"] == 0.75 and not w and line == compute(v(*base))[0], (line, w))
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
    rows = [((9, s), "fail") for s in OPEN] + [((99, s), "fail") for s in OPEN] + [((1, None), "pass"), ((99, None), "pass")]
    got = [compute(v(*(("resolved",) * k + ((s,) if s else ()))))[2]["gate"] for (k, s), _ in rows]
    case("open-findings-gate — 남은 지적 1건이면 N · 비율과 무관하게 fail(R=0.99 도) · 0건이면 N 이 작아도 pass", got == [w for _, w in rows], got)
    with tempfile.TemporaryDirectory() as td:
        reg, other = os.path.join(td, "reg"), os.path.join(td, "other")
        for d in (reg, other):
            os.makedirs(os.path.join(d, "entries"))
        open(os.path.join(reg, "entries", "F-901-open.md"), "w").close()
        open(os.path.join(other, "entries", "F-902-elsewhere.md"), "w").close()

        def vd(*sts):
            d = v(*sts)
            d["original_review_id"] = "rv-2"
            return d

        def df(*pairs, rid="rv-2", sha="selftest"):
            d = {"review_id": rid, "deferrals": [{"issue_id": i, "finding": f} for i, f in pairs]}
            return d if sha is None else {**d, "validate_sha256": sha}

        def cmpd(*a, val_sha="selftest", **k):   # 미룸 셀의 --validate 파일 sha256 자리 — df 기본값과 같다
            return compute(*a, val_sha=val_sha, **k)

        eleven = ("resolved",) * 8 + ("unresolved",) * 3
        three = (("ISSUE-009", "F-901"), ("ISSUE-010", "F-901"), ("ISSUE-011", "F-901"))
        line, w, x = cmpd(vd(*eleven), dfr=df(*three), findings_root=reg)
        base_line = cmpd(vd(*eleven))[0]
        case("deferred-only-remaining — 11건(resolved 8 · 미룸 3) → gate=deferred · N=8 · deferred 3 (미룸 없으면 R=0.727 N=11 fail)",
             x["gate"] == "deferred" and x["n"] == 8 and line.endswith(" · deferred 3") and base_line.startswith("reflection-rate: R=0.727 N=11 ")
             and " gate=fail " in base_line, (line, base_line))
        line, _, x = cmpd(vd(*(("resolved",) * 6 + ("unresolved",) * 5)), dfr=df(("ISSUE-011", "F-901")), findings_root=reg)
        case("deferred-remaining-fail-stays-fail — 유효 미룸 1 + 나머지에 남은 지적 4 → gate=fail · deferred 1",
             x["gate"] == "fail" and x["deferred"] == 1 and x["n"] == 10, line)
        line, w, x = cmpd(vd(*eleven), dfr=df(("ISSUE-009", "F-999")), findings_root=reg)
        case("deferred-needs-open-entry — 열린 엔트리가 아닌 F-ID 는 미룸이 아니다(WARN · 원래 상태)",
             x["deferred"] == 0 and line == base_line and any("열린 레지스트리 엔트리가 아니다" in s for s in w), (line, w))
        line, w, x = cmpd(vd("resolved", "regressed"), dfr=df(("ISSUE-002", "F-901")), findings_root=reg)
        case("deferred-not-regressed — regressed 행은 미룰 수 없다(regressed 로 센다)",
             x["deferred"] == 0 and x["regressed"] == 1 and line == cmpd(vd("resolved", "regressed"))[0] and bool(w), (line, w))
        saved = os.environ.get("FZ_FINDINGS_ROOT")
        try:
            os.environ["FZ_FINDINGS_ROOT"] = other
            ok_main = main_args(["--validate", "-", "--deferrals", "-"], vd(*eleven), df(("ISSUE-009", "F-901")))
            e_main = main_args(["--validate", "-", "--deferrals", "-"], vd(*eleven), df(("ISSUE-009", "F-902")))
            f_main = main_args(["--validate", "-", "--deferrals", "-", "--findings-root", reg], vd(*eleven), df(("ISSUE-009", "F-902")))
        finally:
            os.environ.pop("FZ_FINDINGS_ROOT", None) if saved is None else os.environ.__setitem__("FZ_FINDINGS_ROOT", saved)
        case("deferred-root-flag-over-env — 플래그 루트가 env 보다 먼저 · 플래그 없으면 env",
             "deferred" not in ok_main[1] and e_main[1].endswith(" · deferred 1") and "deferred" not in f_main[1],
             (ok_main, e_main, f_main))
        line, w, x = cmpd(vd(*eleven), dfr=df(*three, rid="rv-1"), findings_root=reg)
        case("deferred-stale-review-id-ignored — 앞 리뷰 review_id 의 미룸 파일 → 미룸 0 · 원래 판정 · 한 줄 알림",
             x["deferred"] == 0 and line == base_line and "deferrals: review_id 불일치 — 미룸 무시" in w, (line, w))
        os.makedirs(os.path.join(reg, "entries", "F-903-dir.md"))
        for n in ("F-9040-four-digits.md", "F-905a-suffix.md"):
            open(os.path.join(reg, "entries", n), "w").close()
        line, w, x = cmpd(vd(*eleven), dfr=df(("ISSUE-009", "F-903"), ("ISSUE-010", "F-9040"), ("ISSUE-011", "F-905a")), findings_root=reg)
        case("deferred-entry-id-grammar — 엔트리는 세 자리 이상 ID(+접미 a-z) · slug · 파일만: 폴더 F-903 거부 · 네 자리 F-9040(F-1001) · F-905a 인정",
             x["deferred"] == 2 and sum("열린 레지스트리 엔트리가 아니다" in s for s in w) == 1 and "ISSUE-010" not in " ".join(w)
             and "ISSUE-011" not in " ".join(w), (line, w))
        line, w, x = cmpd(vd(*eleven), dfr=df(("ISSUE-009", ["F-901"]), ("ISSUE-010", {"id": "F-901"})), findings_root=reg)
        case("deferred-finding-not-string — finding 이 목록 · 사전이면 그 행만 WARN · 원래 상태(계산은 끝난다)",
             x["deferred"] == 0 and line == base_line and sum("F-ID 문자열이 아니다" in s for s in w) == 2, (line, w))
        line, w, x = cmpd(vd(*eleven), dfr=df(("ISSUE-009", "F-901"), ("ISSUE-009", "F-901")), findings_root=reg)
        case("deferred-duplicate-issue-once — 같은 issue_id 두 행은 한 번만 미룬다(둘째 행 WARN)",
             x["deferred"] == 1 and sum("같은 issue_id 중복" in s for s in w) == 1, (line, w))
        wd = vd(*(eleven + ("withdrawn",)))
        line, w, x = cmpd(wd, rj("ISSUE-012"), dfr=df(("ISSUE-012", "F-901")), findings_root=reg)
        case("deferred-not-withdrawn — 인정된 withdrawn 은 이미 분모 밖이라 미루지 않는다(WARN · 판정 그대로)",
             x["deferred"] == 0 and x["withdrawn"] == 1 and line == cmpd(wd, rj("ISSUE-012"))[0]
             and any("이미 분모 밖(withdrawn)" in s for s in w), (line, w))
        sts = ("resolved",) * 10 + ("unresolved", "regressed")
        line, w, x = cmpd(vd(*sts), dfr=df(("ISSUE-011", "F-901")), findings_root=reg)
        case("deferred-with-regressed — 유효 미룸 + 별도 regressed → 미룸은 세되 gate=fail",
             x["deferred"] == 1 and x["regressed"] == 1 and x["gate"] == "fail" and not w, (line, w))
        line, w, x = cmpd(vd(*eleven), dfr=df(*three, sha="sha-of-earlier-round"), findings_root=reg)
        x2 = cmpd(vd(*eleven), dfr=df(*three, sha=None), findings_root=reg)[2]
        x3 = compute(vd(*eleven), dfr=df(*three, sha=None), findings_root=reg)[2]
        case("deferred-stale-validate-sha-ignored — 같은 review_id 라도 validate_sha256 이 이 validate 파일 값과 다르거나 없으면 미룸 0 · 원래 판정 · 한 줄 알림(F-983)",
             x["deferred"] == 0 and line == base_line and any("validate_sha256 불일치" in s for s in w) and x2["deferred"] == 0 and x3["deferred"] == 0,
             (line, w, x2["deferred"], x3["deferred"]))
        vpath, dpath = os.path.join(td, "v.json"), os.path.join(td, "d.json")
        with open(vpath, "w", encoding="utf-8") as f:
            json.dump(vd(*eleven), f)
        with open(vpath, "rb") as f:
            good = hashlib.sha256(f.read()).hexdigest()
        with open(dpath, "w", encoding="utf-8") as f:
            json.dump(df(("ISSUE-009", "F-901"), sha=good), f)
        argv = ["--validate", vpath, "--deferrals", dpath, "--findings-root", reg]
        l1 = main_args(argv, None, None)[1]
        with open(vpath, "a", encoding="utf-8") as f:
            f.write("\n")   # 다음 라운드 출력 — 바이트가 다르다
        l2 = main_args(argv, None, None)[1]
        case("deferred-sha-binds-validate-file — 미룸은 validate_sha256 = --validate 파일 바이트 sha256 일 때만 · 한 바이트 다른 출력엔 미룸 0(F-983)",
             l1.endswith(" · deferred 1") and l2 == base_line, (l1, l2))
        import builtins
        old = json.dumps(vd(*eleven))
        with open(vpath, "w", encoding="utf-8") as f:
            f.write(old + "\n")   # 이번 라운드 출력 — 판독은 이 바이트를 본다
        with open(dpath, "w", encoding="utf-8") as f:
            json.dump(df(("ISSUE-009", "F-901"), sha=hashlib.sha256(old.encode("utf-8")).hexdigest()), f)   # 앞 라운드 바이트에 묶인 미룸
        swapped = []

        def swap_open(p, *a, **k):   # 첫 열기 뒤 경로를 앞 라운드 바이트로 바꾼다(새 inode — 열린 핸들은 이번 바이트를 읽는다)
            h = builtins.open(p, *a, **k)
            if p == vpath and not swapped:
                swapped.append(p)
                with builtins.open(vpath + ".tmp", "w", encoding="utf-8") as f:
                    f.write(old)
                os.replace(vpath + ".tmp", vpath)
            return h
        globals()["open"] = swap_open
        try:
            l3 = main_args(argv, None, None)[1]
        finally:
            del globals()["open"]
        case("deferred-validate-read-once — 판독 뒤 파일이 앞 라운드 바이트로 바뀌어도 미룸은 판독한 바이트로 묶는다(앞 라운드 sha 미룸 0 · F-989)",
             bool(swapped) and l3 == base_line, (swapped, l3))
        rc, _, out = main_args(["--validate", "-", "--deferrals", "-", "--findings-root", reg], vd(*eleven),
                               df(("ISSUE-009", "F-901"), ("ISSUE-009", "F-901"), ("ISSUE-010", "F-999")))
        none = main_args(["--validate", "-"], vd(*eleven), None)[2]
        case("deferred-accepted-lines — 인정한 미룸만 `DEFER: <issue_id> <F-ID>` 한 줄씩 · 중복 둘째 행 · 열리지 않은 엔트리 행 · 미룸 없는 실행엔 없다(F-984)",
             rc == 0 and [s for s in out if s.startswith("DEFER")] == ["DEFER: ISSUE-009 F-901"] and not any(s.startswith("DEFER") for s in none),
             (out, none))
        rc, _, out = main_args(["--validate", "-", "--deferrals", "-", "--findings-root", reg], vd(*eleven),
                               df(("ISSUE-009\nDEFER: ISSUE-777 F-998", "F-901"), ("ISSUE-010", "F-999\nDEFER: ISSUE-778 F-997")))
        case("deferred-warn-cannot-forge-defer — 거부 행 값의 줄바꿈은 글자 \\n 으로 · stdout 의 DEFER 줄은 인정 행뿐(여기선 0)(F-987)",
             rc == 0 and not any(s.startswith("DEFER") for s in out) and sum("\\nDEFER: ISSUE-77" in s for s in out) == 2, out)
        nl = vd(*eleven)
        nl["issue_resolutions"][-1]["issue_id"] = "ISSUE-011\nDEFER: ISSUE-779 F-996"   # 인정되는 행의 값에 줄바꿈
        rc, _, out = main_args(["--validate", "-", "--deferrals", "-", "--findings-root", reg], nl, df(("ISSUE-011\nDEFER: ISSUE-779 F-996", "F-901")))
        case("deferred-accepted-line-escaped — 인정한 행 값의 줄바꿈도 글자로 · DEFER 접두 줄은 정확히 1(F-987)",
             rc == 0 and [s for s in out if s.startswith("DEFER")] == ["DEFER: ISSUE-011\\nDEFER: ISSUE-779 F-996 F-901"], out)
        real = os.scandir

        def eio(*_a, **_k):
            raise OSError(5, "Input/output error")
        os.scandir = eio
        try:
            rc_eio = main_args(["--validate", "-", "--deferrals", "-", "--findings-root", reg], vd(*eleven), df(("ISSUE-009", "F-901")))[0]
        finally:
            os.scandir = real
        rc_none = main_args(["--validate", "-", "--deferrals", "-", "--findings-root", os.path.join(td, "none")], vd(*eleven), df(("ISSUE-009", "F-901")))[0]
        case("deferred-registry-error-exit2 — 레지스트리 조회 실패(EIO 주입 · entries/ 없음) → exit 2", rc_eio == 2 and rc_none == 2, (rc_eio, rc_none))
        bounds = [c for c in map(chr, range(0x110000)) if len(f"a{c}b".splitlines()) > 1]
        rc, _, out = main_args(["--validate", "-", "--deferrals", "-", "--findings-root", reg], vd(*eleven),
                               df(*((f"ISSUE-0{50 + k}{c}DEFER: ISSUE-779 F-996", "F-901") for k, c in enumerate(bounds))))
        case("f991-splitlines-boundaries — 거부 행 값을 줄 경계(splitlines 전부 · U+2028 포함)로 감싼 'DEFER: …' 가 stdout 줄로 서지 않는다",
             rc == 0 and len(bounds) >= 10 and not any(s.startswith("DEFER") for s in out)
             and all(len(one_line(f"x{c}DEFER: y").splitlines()) == 1 for c in bounds), (len(bounds), out))
        one = (("ISSUE-009", "F-901"),)
        hit = cmpd(vd(*eleven), dfr={**df(*one), "origin_sha256": "o-1"}, findings_root=reg, origin_sha="o-1")
        case("f992-origin-match-1 — 원본 리뷰 지문이 같으면 미룸 1", hit[2]["deferred"] == 1, hit[0])
        miss = [cmpd(vd(*eleven), dfr={**df(*one), "origin_sha256": "o-1"}, findings_root=reg, origin_sha=o) for o in ("o-2", None)]
        case("f992-origin-mismatch-0 — 같은 REV · 같은 validate 바이트 · 원본 지문만 다르거나(--origin 없음 포함) → 미룸 0",
             all(m[2]["deferred"] == 0 and m[0] == base_line and any("origin_sha256 불일치" in s for s in m[1]) for m in miss), [m[0] for m in miss])
        nul = [cmpd(vd(*eleven), dfr={**df(*one), "origin_sha256": None}, findings_root=reg, origin_sha=o)[2]["deferred"] for o in (None, "o-1")]
        case("f992-null-origin-key-0 — origin_sha256 키가 null 이면 --origin 이 없어도 · 있어도 미룸 0(키 없는 옛 형식과 다르다)", nul == [0, 0], nul)
        legacy = [cmpd(vd(*eleven), dfr=df(*one), findings_root=reg, origin_sha=o)[2]["deferred"] for o in ("o-2", None)]
        case("f992-legacy-format-counted — origin_sha256 없는 옛 미룸 파일은 --origin 과 무관하게 그대로 센다", legacy == [1, 1], legacy)
        rv = os.path.join(td, "review.json")
        with open(rv, "w", encoding="utf-8") as f:
            f.write('{"issues": ["ISSUE-009"]}\n')
        with open(rv, "rb") as f:
            o_sha = hashlib.sha256(f.read()).hexdigest()
        argv = ["--validate", "-", "--deferrals", "-", "--origin", rv, "--findings-root", reg]
        e1 = main_args(argv, vd(*eleven), {**df(*one), "origin_sha256": o_sha})[1]
        with open(rv, "a", encoding="utf-8") as f:
            f.write("\n")   # 다른 리뷰 — 바이트가 다르다
        e2 = main_args(argv, vd(*eleven), {**df(*one), "origin_sha256": o_sha})[1]
        e3 = main_args(argv[:4] + argv[6:], vd(*eleven), {**df(*one), "origin_sha256": o_sha})[1]
        case("f992-origin-e2e-cli — CLI --origin 파일 바이트로 잰 지문: 같으면 deferred 1 · 바뀌면 0 · --origin 없으면 0",
             e1.endswith(" · deferred 1") and e2 == base_line and e3 == base_line, (e1, e2, e3))
    # F-992 — 문서(core.md validate 절)의 최종 호출 줄을 글자 그대로 zsh · bash 에서 돌린다. Lead 의 Bash 도구 셸은 zsh 라
    # 따옴표 없는 `${X:+--flag "$X"}` 는 낱말로 나뉘지 않아 `--flag <경로>` 가 인자 하나로 넘어갔다(argparse 거부 · 미룸 0).
    # 스텁이 받은 argv 를 본다 — 선택 파일이 있으면 플래그와 값이 따로, 없으면 둘 다 빠져야 한다(공백 든 경로 포함).
    import shutil, subprocess
    doc = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "modules", "fz-gpt-subcommands-core.md")
    head = 'python3 "${FZ_PLUGIN_ROOT}/scripts/reflection_rate.py" --validate'
    calls = [ln for ln in open(doc, encoding="utf-8").read().splitlines() if ln.startswith(head)] if os.path.isfile(doc) else []
    # FZ_SELFTEST_ZSH — zsh 자리를 바꾼다(러너가 없는 경로를 줘 zsh 없는 머신을 만든다)
    given = os.environ.get("FZ_SELFTEST_ZSH")
    zsh = shutil.which(given) if given else shutil.which("/bin/zsh") or shutil.which("zsh")
    shells, seen = {"bash": "/bin/bash", **({"zsh": zsh} if zsh else {})}, {}
    if len(calls) == 1:
        with tempfile.TemporaryDirectory() as td:
            os.makedirs(os.path.join(td, "scripts"))
            with open(os.path.join(td, "scripts", "reflection_rate.py"), "w", encoding="utf-8") as f:
                f.write("import json, sys\nprint(json.dumps(sys.argv[1:]))\n")
            sp = os.path.join(td, "a b")
            full = {"VERIFICATION_FILE": sp + "/v.json", "REJECTIONS_FILE": sp + "/r.json", "DEFERRALS_FILE": sp + "/d.json", "REVIEW_FILE": sp + "/rv.md"}
            for name, sh in shells.items():
                for extra, want in ((full, ["--validate", full["VERIFICATION_FILE"], "--rejections", full["REJECTIONS_FILE"],
                                            "--deferrals", full["DEFERRALS_FILE"], "--origin", full["REVIEW_FILE"]]),
                                    ({"VERIFICATION_FILE": full["VERIFICATION_FILE"]}, ["--validate", full["VERIFICATION_FILE"]])):
                    r = subprocess.run([sh, "-c", calls[0]], env={"PATH": os.environ.get("PATH", ""), "HOME": os.environ.get("HOME", ""), "FZ_PLUGIN_ROOT": td, **extra},
                                       capture_output=True, text=True)
                    seen.setdefault(name, []).append((len(extra), r.returncode, r.stdout.strip() == json.dumps(want)))
    for name in shells:
        got = seen.get(name, [])
        case(f"f992-doc-final-call-shells({name}) — 문서 최종 호출 줄 하나를 선택 파일 있음 · 없음으로 돌려 플래그 · 값이 따로 넘어간다(줄 수 ≠ 1 은 실패)",
             len(got) == 2 and all(rc == 0 and ok for _, rc, ok in got), (len(calls), got))
    if not zsh:
        print("UNRUN: f992-doc-final-call-shells(zsh) — zsh 가 없어 그 셀을 재지 못했다(통과 아님)")
    print(f"self-test {sum(cases)}/{len(cases)} passed" + ("" if zsh else " · 미실행 1"))
    return 1 if not all(cases) else 0 if zsh else 2


def main_args(argv, val, dfr):
    """셀용 — main 을 argv 로 돌리되 `-` 자리는 차례로 val · dfr 로 읽는다(`-` 의 sha256 자리는 "selftest").
    반환 (exit, stdout 첫 줄, stdout 줄 목록)."""
    import contextlib
    import io
    global load, load_validate
    real, real_v, buf, queue = load, load_validate, io.StringIO(), [val, dfr]
    load = lambda path: queue.pop(0) if path == "-" else real(path)  # noqa: E731
    load_validate = lambda path: (queue.pop(0), "selftest") if path == "-" else real_v(path)  # noqa: E731
    try:
        with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(io.StringIO()):
            rc = main(argv)
    finally:
        load, load_validate = real, real_v
    lines = buf.getvalue().splitlines() or [""]
    return rc, lines[0], lines


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--validate")
    ap.add_argument("--rejections")
    ap.add_argument("--deferrals")
    ap.add_argument("--origin")
    ap.add_argument("--findings-root")
    ap.add_argument("--self-test", action="store_true")
    a = ap.parse_args(argv)
    if a.self_test:
        return self_test()
    if not a.validate:
        print("UNRUN: --validate 가 필요하다 (또는 --self-test)", file=sys.stderr)
        return 2
    try:
        val, val_sha = load_validate(a.validate)
        line, warn, x = compute(val, load(a.rejections) if a.rejections else None, load(a.deferrals) if a.deferrals else None,
                                a.findings_root or os.environ.get("FZ_FINDINGS_ROOT"), val_sha if a.deferrals else None,
                                file_sha(a.origin) if a.origin else None)
    except Unrun as e:
        print(f"UNRUN: {e} (⛔ 통과 아님)", file=sys.stderr)
        return 2
    print(line)
    for iid, fid in x["accepted"]:
        print(one_line(f"DEFER: {iid} {fid}"))
    for w in warn:
        print(one_line(f"WARN: {w}"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
