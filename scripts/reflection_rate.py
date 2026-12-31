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
  python3 scripts/reflection_rate.py --close <작업 폴더> [--since <시각>] [--findings-root <레지스트리>]
  python3 scripts/reflection_rate.py --self-test
번호는 머리글자와 숫자로 맞춘다 — `ISSUE-7` 과 `ISSUE-007` 은 같고 머리글자가 다르면 다르다(F-1410)
--rejections 파일: {"rejections": [{"issue_id": "ISSUE-003", "evidence": "src/a.swift:12", "reason": "…"}]}
--deferrals 파일: {"review_id": "<validate 응답 original_review_id>", "validate_sha256": "<shasum -a 256 그 validate 파일>",
                  "origin_sha256": "<shasum -a 256 원본 리뷰 파일>"(선택), "deferrals": [{"issue_id": "ISSUE-004", "finding": "F-977"}]}
  레지스트리 루트 = --findings-root · 없으면 env FZ_FINDINGS_ROOT · 루트가 없거나 entries/ 를 읽지 못하면 판정 불가(exit 2)
stdout 첫 줄: `reflection-rate: R=0.750 N=6 gate=fail · resolved 4 · partial 1 · unresolved 1 · regressed 0 · withdrawn 2`
  gate = pass(남은 지적 0 — 볼 지적이 없던 N=0 도) · fail(1건이라도 남음) · deferred. 게이트는 R 숫자가 아니라 이 칸을 읽는다
  인정된 미룸이 있으면 줄 끝에 ` · deferred k` — R · N 은 미룸을 뺀 값이다. 미룸 0 이면 줄은 미룸 없는 실행과 바이트 같다
  인정한 미룸 행마다 다음 줄에 `DEFER: <issue_id> <F-ID>` — 승인 질문은 이 줄들을 싣는다(WARN 으로 거르지 않는다 · F-984)
  남은 지적마다 `OPEN: <issue_id> <상태> — <판정의 remaining_work 원문>` — 기각 목록 밖이라 남은 것으로 센 withdrawn 도 든다(F-1450)
  stdout 은 한 줄이 한 레코드다 — 값 안 줄 경계(str.splitlines 가 줄로 보는 글자 전부)는 글자(`\n` · `\u2028` …)로 내서 WARN 값이
  `DEFER:` 줄을 만들지 못한다(F-987 · F-991)
exit: 0 계산함 / 2 판정 불가(파일 · 형식 · 중복 id · 모르는 상태 · 레지스트리 조회 실패 — ⛔ 통과 아님)

--close(F-1419 — 리뷰 마감이 부른다): 라운드 원장(gpt-rounds.json · 산출물 계열 code)의 validate 호출 가운데 --since 뒤의 마지막 것을 판정한다.
  순번 = 원장에 적힌 validate 호출의 차례(--since 와 무관하게 센다). 기각 · 미룸은 review/rejections.json · review/deferrals.json 이고 원본 리뷰는 review/gpt-review.md 다
  마지막 호출이 끝나지 못했으면 review/self-review.md 의 `[재확인 대체 — 순번 <N> · 새 Claude · 남음 <수> — <사유> · 다시 본 것 <번호들>]` 줄이 답이다(순번이 그 호출일 때만)
    앞 호출에서 남은 번호와 결과를 잃은 `ROUND-<순번>` 이 그 줄에 없으면 다시 본 것이 아니다. 남음에는 사용자가 그대로 두기로 한 것을 세지 않는다
  원장에 없는 review/gpt-validate.json 은 --since 부터 쓴 것만 본다. 앞 리뷰를 닫은 판정(stage_close.py 가 review/closed/ 에 남긴 사본과 같은 파일)은 보지 않는다
  앞 호출에서 남았는데 마지막 결과에 없는 번호도 남은 것이다. 재확인이 새로 낸 지적(new_issues_found)도 남은 지적이고, 번호가 이미 쓰였으면 다음 빈 번호를 준다 — 다시 물을 때 `OPEN:` 줄의 번호를 쓴다. 끝난 앞 호출의 결과를 읽지 못하면 `ROUND-<순번>` 을 대고 2 다
  사용자가 그대로 두기로 한 답 = deferrals.json 최상위 `"answer": {"by", "at", "issues": [번호 · ROUND-<순번>]}` — 미룸과 같은 지문 검사를 지나야 읽는다
  exit: 0 남은 것이 없거나 전부에 답이 있다(`ACCEPTED:` 줄) / 1 남은 지적 · 미룸이 있다. regressed 는 답이 있어도 1 / 2 재지 못했다
"""
from __future__ import annotations

import argparse
import glob
import hashlib
import json
import os
import re
import sys
import time

import fz_readers

STATUSES = ("resolved", "partially_resolved", "unresolved", "regressed", "withdrawn")
OPEN = ("unresolved", "partially_resolved", "regressed")   # 남은 지적 — 하나라도 있으면 통과가 아니다(modules/cross-validation.md § Reflection Rate)
EVIDENCE_RE = re.compile(r"\S+:\d+")
LINE_BREAKS = str.maketrans({c: repr(c)[1:-1] for c in "\n\r\x0b\x0c\x1c\x1d\x1e\x85\u2028\u2029"})   # str.splitlines 의 줄 경계 전부 → 글자(F-991)


ENTRY_SLUG = re.compile(r"^(F-\d{3,}[a-z]?)-[a-z0-9-]+$")   # check_findings_hygiene.SLUG 와 같은 문법 — 엔트리 파일 이름(.md 앞)


class Unrun(Exception):
    pass


def id_key(iid):
    """번호를 견주는 열쇠 — `머리글자-숫자` 꼴은 자릿수를 맞추고(F-1410), 그 밖은 글자 그대로다."""
    m = re.fullmatch(r"(.+)-([0-9]+)", iid) if isinstance(iid, str) else None
    return (m[1], int(m[2])) if m else iid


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
    """근거를 갖춘 기각의 번호 열쇠(id_key) — evidence 가 `path:line` 꼴이고 reason 이 비지 않으며 비용(범위 밖 · 공개 표면)뿐이 아닌 행만.
    판정 파일이 그 지적에 처방(`remaining_work`)을 적었으면 `simpler`(결함이 아니어도 이 처방이 더 단순한가 — 답 한 줄)도 있어야 한다(F-1313)."""
    items = val.get("issue_resolutions") or []
    prescribed = {id_key(i.get("issue_id")) for i in items if isinstance(i, dict) and not EMPTY_RE.fullmatch(str(i.get("remaining_work") or ""))}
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
                and (id_key(iid) not in prescribed or str(r.get("simpler") or "").strip()):
            ok.add(id_key(iid))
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


def compute(val, rej=None, dfr=None, findings_root=None, val_sha=None, origin_sha=None, used=()):
    """반환 (요약 줄, WARN 줄 목록, 값 dict — accepted = 인정한 (issue_id, F-ID) 목록). val_sha = --validate 파일 바이트 sha256 · used = 앞 라운드가 쓴 번호의 열쇠."""
    items = val.get("issue_resolutions") if isinstance(val, dict) else None
    if not isinstance(items, list):
        raise Unrun("issue_resolutions 배열이 없다")
    ok, weak = accepted_ids(rej, val)
    warn = [f"근거 없는 기각 행(evidence `path:line` · reason 필요 · 범위나 공개 표면은 사유가 아니라 물음 · 판정에 remaining_work 가 있으면 simpler 답 한 줄) — withdrawn 으로 인정하지 않는다: {', '.join(weak)}"] if weak else []
    seen, n = set(), dict.fromkeys(STATUSES, 0)
    unlisted, left = [], {}
    for it in items:
        iid, st = it.get("issue_id"), it.get("resolution_status")
        if id_key(iid) in seen:
            raise Unrun(f"issue_id 중복 — {iid}")
        seen.add(id_key(iid))
        if st not in STATUSES:
            raise Unrun(f"모르는 resolution_status — {iid}: {st!r}")
        shown = st
        if st == "withdrawn" and id_key(iid) not in ok:
            unlisted.append(iid)
            st, shown = "unresolved", "withdrawn(기각 목록 밖)"
        n[st] += 1
        if st in OPEN:
            left[id_key(iid)] = (iid, shown, str(it.get("remaining_work") or "").strip() or "처방이 적혀 있지 않다")
    fresh = val.get("new_issues_found") or []
    top = max((k[1] for k in {*seen, *used, *(id_key(it.get("id")) for it in fresh)} if isinstance(k, tuple)), default=0)
    for it in fresh:   # 앞 지적과 번호가 같아도 다른 결함이다 — 빈 번호를 줘야 하나가 다른 하나를 덮지 않고, 그 번호로 다시 물을 수 있다
        name, was = str(it.get("id")), ""
        if id_key(name) in {*seen, *left, *used}:
            top += 1
            name, was = f"ISSUE-{top:03d}", f" · 결과 파일의 번호는 {name}"
        left[id_key(name)] = (name, f"새 지적({it.get('severity')}{was})", it.get("suggestion"))
    named = [r["issue_id"] for r in (rej or {}).get("rejections") or []]
    if named and not seen & set(map(id_key, named)):
        warn.append(f"기각 목록의 번호가 판정에 하나도 없다 — {', '.join(named)} · 판정의 번호로 고쳐 다시 센다(GPT 를 다시 부르지 않는다)")
    if unlisted:
        warn.append(f"근거를 갖춘 기각 목록 밖의 withdrawn — unresolved 로 셌다: {', '.join(unlisted)}")
    rows, w = deferral_rows(dfr, val, val_sha, origin_sha)
    warn += w
    deferred, accepted = 0, []
    if rows:
        opened = open_findings(findings_root)
        final = {id_key(it.get("issue_id")): ("unresolved" if it.get("issue_id") in unlisted else it.get("resolution_status")) for it in items}
        done = set()
        for r in rows:
            iid, fid, st = r["issue_id"], r.get("finding"), final.get(id_key(r["issue_id"]))
            why = ("판정에 없는 issue_id" if st is None else "regressed 는 미룰 수 없다" if st == "regressed"
                   else "이미 분모 밖(withdrawn)" if st == "withdrawn" else "같은 issue_id 중복" if id_key(iid) in done
                   else "finding 이 F-ID 문자열이 아니다" if not isinstance(fid, str)
                   else "열린 레지스트리 엔트리가 아니다" if fid not in opened else None)
            if why:
                warn.append(f"미룸 인정 안 함 — {iid}({fid}): {why} · 원래 상태로 센다")
                continue
            done.add(id_key(iid))
            left.pop(id_key(iid), None)
            accepted.append((iid, fid))
            n[st] -= 1
            deferred += 1
    denom = len(items) - n["withdrawn"] - deferred
    rate = None if denom == 0 else (n["resolved"] + 0.5 * n["partially_resolved"]) / denom
    r = "N/A" if rate is None else f"{rate:.3f}"
    gate = "fail" if fresh or any(n[s] for s in OPEN) else "pass"
    if deferred and gate != "fail":
        gate = "deferred"   # 통과가 아니다 — 미룸 목록을 싣고 묻는다(F-977)
    line = (f"reflection-rate: R={r} N={denom} gate={gate} · resolved {n['resolved']} · partial {n['partially_resolved']} · "
            f"unresolved {n['unresolved']} · regressed {n['regressed']} · withdrawn {n['withdrawn']}" + (f" · deferred {deferred}" if deferred else "") + (f" · new {len(fresh)}" if fresh else ""))
    return line, warn, {"rate": rate, "n": denom, "gate": gate, "deferred": deferred, "accepted": accepted, "open": list(left.values()), **n}


def recheck_calls(work, since=""):
    """라운드 원장의 코드 리뷰 validate 호출 → ([(순번, 슬롯)] — since 뒤 · 예약 순서, 원장에 하나라도 있는가). 원장이 깨졌으면 Unrun."""
    import gpt_rounds
    from pathlib import Path
    try:
        data = gpt_rounds.read_ledger(Path(work) / gpt_rounds.LEDGER_FILE) or {"keys": {}}
    except (gpt_rounds.Broken, OSError) as e:
        raise Unrun(str(e))
    slots = sorted((s for k in data["keys"].values() if k.get("artifact") == "code" for s in k.get("slots") or [] if s.get("kind") == "validate"),
                   key=lambda s: s.get("reserved_seq") or 0)
    return [(n, s) for n, s in enumerate(slots, 1) if (s.get("reserved_at") or "") >= since], bool(slots)


def unlisted_verdict(work, since, any_call):
    """원장에 없는 판정 파일의 경로 — 앞 리뷰의 것이면 None 이다. 앞 리뷰를 닫은 판정의 사본과 같거나 since 앞에 썼으면 앞 리뷰의 것이다."""
    path = os.path.join(work, "review", "gpt-validate.json")
    if any_call or not os.path.isfile(path) or file_sha(path) in [file_sha(p) for p in glob.glob(os.path.join(glob.escape(work), "review", "closed", "gpt-validate-v*.json"))]:
        return None
    return path if time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(os.path.getmtime(path))) >= since else None


def no_recheck(work, since=""):
    """이번 리뷰에 볼 GPT 재확인이 없는가 — 사유 | 빈 글자. 원장이나 앞 판정의 사본을 읽지 못하면 없다고 하지 않는다(--close 가 2 로 말한다)."""
    try:
        calls, any_call = recheck_calls(work, since)
        seen = calls or unlisted_verdict(work, since, any_call)
    except Unrun:
        return ""
    return "" if seen else "이번 리뷰에 GPT 재확인 기록이 없다(고친 것이 없거나 새 Claude 가 재확인했으면 정상)"


def verdict_of(work, slot):
    """끝난 호출의 판정 바이트 — 원장의 지문과 같은 파일만. 적힌 경로의 뒤쪽이 작업 폴더 안에 있으면 그 파일도 본다(폴더를 옮겨도 읽힌다). 없으면 None."""
    out = slot.get("out") or ""
    parts = out.split(os.sep)
    if slot.get("state") != "completed" or slot.get("rc") != 0:
        return None
    for path in [os.path.join(work, *parts[i:]) for i in range(1, len(parts))] + [out]:
        try:
            with open(path, "rb") as f:
                raw = f.read()
        except OSError:
            continue
        if slot.get("out_digest") == "file:" + hashlib.sha256(raw).hexdigest():
            return raw
    return None


REPLACED = re.compile(r"^[ \t]*(?:[-*] )?\[재확인 대체 — 순번 (\d+) · 새 Claude · 남음 (\d+) — ([^\[\]\n]*[^\[\]\s][^\[\]\n]*)\][ \t]*$", re.M)

ISSUE_NO = r"[A-Za-z]+-\d+"
RESEEN = re.compile(r"·\s*다시 본 것(?:[ ,·:]+" + ISSUE_NO + r")+\s*$")


def answered(dfr, val, val_sha, origin_sha):
    """사용자가 그대로 두기로 답한 번호의 열쇠 집합과 WARN — 미룸과 같은 결속(review_id · 판정 지문 · 원본 지문)을 지나야 읽는다."""
    ans = dfr.get("answer") if isinstance(dfr, dict) else None
    if ans is None or deferral_rows(dfr, val, val_sha, origin_sha)[1]:
        return set(), []   # 결속이 어긋난 까닭은 compute 가 이미 WARN 으로 낸다
    ids = ans.get("issues") if isinstance(ans, dict) else None
    if not isinstance(ids, list) or not all(isinstance(i, str) for i in ids) or not all(str(ans.get(k) or "").strip() for k in ("by", "at")):
        return set(), ["deferrals: answer 에 by · at · issues(번호 목록)가 모두 있어야 한다 — 답으로 치지 않는다"]
    return set(map(id_key, ids)), []


def close_review(work, since="", findings_root=None):
    """리뷰 마감 판정 → (exit, 출력 줄들). 뜻은 머리말 --close."""
    path = lambda n: os.path.join(work, "review", n)   # noqa: E731
    def parsed(b):
        try:
            return json.loads(b.decode("utf-8"))
        except ValueError as e:
            raise Unrun(f"재확인 결과가 JSON 이 아니다 — {e}")
    calls, any_call = recheck_calls(work, since)
    rej, dfr = (load(path(n)) if os.path.isfile(path(n)) else None for n in ("rejections.json", "deferrals.json"))
    earlier, lost, other = {}, [], unlisted_verdict(work, since, any_call)
    for num, slot in calls[:-1]:
        if slot.get("state") != "completed" or slot.get("rc") != 0:
            continue   # 판정을 내지 못한 호출 — 남긴 지적이 없다
        old = verdict_of(work, slot)
        if old is None:
            lost.append(num)
            continue
        old = parsed(old)
        still = compute(old, rej, used=earlier)[2]["open"]   # 미룸은 그 라운드 것이 아니라 인정하지 않는다
        earlier.update({id_key(it.get("issue_id")): None for it in old["issue_resolutions"]})   # 뒤 라운드가 앞 라운드를 덮는다
        earlier.update({id_key(x[0]): x for x in still})
    gone = lambda n: f"UNRUN: ROUND-{n} — 끝난 재확인의 결과를 덮어썼거나 지워 무엇이 남았는지 모른다"   # noqa: E731
    if calls:
        num, last = calls[-1]
        raw = verdict_of(work, last)
        if raw is None and last.get("state") != "completed":
            try:
                with open(path("self-review.md"), encoding="utf-8") as f:
                    said = [(int(k), why) for n, k, why in REPLACED.findall(fz_readers.outside_fences(f.read())) if int(n) == num]
            except (OSError, ValueError):
                said = []
            if said:
                n, why = said[-1]
                seen = set(map(id_key, re.findall(ISSUE_NO, (RESEEN.search(why) or [""])[0])))   # 사유에 나온 번호는 다시 봤다는 말이 아니다
                unseen, blind = [v for k, v in earlier.items() if v and k not in seen], [r for r in lost if ("ROUND", r) not in seen]
                return (2 if blind else 1 if n or unseen else 0), [f"validate: 새 Claude 재확인(순번 {num}) · 남음 {n}"] + [
                    f"OPEN: {i} {s} — 앞 라운드에서 남았는데 대체 줄이 다시 봤다고 적지 않았다 · 다시 보고 그 줄에 번호를 적는다 · {w}" for i, s, w in unseen] + [gone(r) for r in blind]
            raise Unrun(f"마지막 재확인(순번 {num})이 끝나지 못했다 — 다시 부르거나, 새 Claude 가 대신 봤으면 review/self-review.md 에 "
                        f"`[재확인 대체 — 순번 {num} · 새 Claude · 남음 <수> — <사유> · 다시 본 것 <앞에서 남은 번호들>]` 를 적는다")
        if raw is None:
            raise Unrun(f"마지막 재확인(순번 {num})의 결과 파일이 없거나 끝난 뒤 바뀌었다 — {last.get('out')}")
    elif other:
        with open(other, "rb") as f:
            raw = f.read()
    else:
        raise Unrun("볼 재확인이 없다")
    val, sha = parsed(raw), hashlib.sha256(raw).hexdigest()
    origin = dfr.get("origin_sha256") if isinstance(dfr, dict) else None
    if origin is not None:   # 원본 리뷰의 자리는 하나다(skills/fz-review/SKILL.md Phase 5)
        origin = file_sha(path("gpt-review.md")) if os.path.isfile(path("gpt-review.md")) else None
    line, warn, x = compute(val, rej, dfr, findings_root, sha, origin, used=earlier)
    have = {id_key(i.get("issue_id")) for i in val["issue_resolutions"]}
    left = x["open"] + [(i, s, f"앞 라운드에서 남았는데 마지막 재확인에 다시 묻지 않았다 · {w}") for k, v in earlier.items() if v and k not in have for i, s, w in [v]]
    ids, w = answered(dfr, val, sha, origin)
    warn += w
    names = [i for i, _, _ in left] + [i for i, _ in x["accepted"]] + [f"ROUND-{n}" for n in lost]
    blind = [n for n in lost if ("ROUND", n) not in ids]
    waiting = [i for i in names if id_key(i) not in ids]
    rc = 2 if blind else 1 if waiting or any(s == "regressed" for _, s, _ in left) else 0
    out = [line] + [f"DEFER: {i} {f}" for i, f in x["accepted"]]
    if rc:
        out += [f"OPEN: {i} {s} — {w}" for i, s, w in left]
        out += [gone(n) for n in blind]
        keep = {"review_id": val.get("original_review_id"), "validate_sha256": sha}
        mine = {} if dfr is None or deferral_rows(dfr, val, sha, origin)[1] else dfr   # 앞 판정의 미룸에 지금 지문을 붙여 주지 않는다
        keep = {**keep, "deferrals": [], **mine, "answer": {"by": "", "at": "", "issues": []}}
        out.append("NEXT: 고치고 위 번호로 다시 재확인한다. 사용자가 그대로 두기로 답했으면 review/deferrals.json 에 " + json.dumps(keep, ensure_ascii=False) + " 꼴로 적고 answer 를 채운다(regressed 는 고쳐야 한다)")
    else:
        out += [f"ACCEPTED: {i} {s} — {w}" for i, s, w in left] + [f"ACCEPTED: {i} 미룸 {f}" for i, f in x["accepted"]]
        out += [f"ACCEPTED: ROUND-{n} — 결과를 잃어 남은 지적도, 다시 생긴 지적이 있었는지도 모른 채 넘겼다" for n in lost]
    return rc, out + [f"WARN: {s}" for s in warn]


def sample_review(work, *rounds, reject=(), defer=(), answer=(), note="", lose=(), at="2026-01-01T00:00:00Z"):
    """셀용 작업 폴더 — 라운드마다 상태 목록(또는 {번호: 상태}) · None 이면 끝나지 못한 호출. 원장 칸은 실제 원장에서 옮긴 것만 쓴다."""
    review, slots = os.path.join(work, "review"), []
    os.makedirs(os.path.join(work, "registry", "entries"), exist_ok=True)
    os.makedirs(review, exist_ok=True)
    open(os.path.join(work, "registry", "entries", "F-901-open.md"), "w").close()

    def put(name, doc):
        raw = (doc if isinstance(doc, str) else json.dumps(doc)).encode("utf-8")
        with open(os.path.join(review, name), "wb") as f:
            f.write(raw)
        return hashlib.sha256(raw).hexdigest()
    sha = ""
    for n, sts in enumerate(rounds, 1):
        slot = {"kind": "validate", "round": n, "reserved_seq": n * 3, "reserved_at": at, "out": os.path.join(review, f"gpt-validate-{n}.json"), "state": "failed", "rc": 12, "out_digest": None}
        if sts is not None:
            rows = sts if isinstance(sts, dict) else {f"ISSUE-{i:03d}": s for i, s in enumerate(sts, 1)}
            sha = put(f"gpt-validate-{n}.json", {"original_review_id": "rv-1", "issue_resolutions": [{"issue_id": i, "resolution_status": s, "remaining_work": f"{i} 을 고친다"} for i, s in rows.items() if s != "new"],
                                                    "new_issues_found": [{"id": i, "severity": "minor", "suggestion": f"{i} 을 고친다"} for i, s in rows.items() if s == "new"] or None})
            slot.update(state="completed", rc=0, out_digest="file:" + sha)
        slots.append(slot)
    for n in lose:
        put(f"gpt-validate-{n}.json", "{}")
    with open(os.path.join(work, "gpt-rounds.json"), "w", encoding="utf-8") as f:
        json.dump({"schema": 1, "keys": {"code/verify": {"artifact": "code", "family": "verify", "slots": slots}}}, f)
    if reject:
        put("rejections.json", {"rejections": [{"issue_id": i, "evidence": "a.py:1", "reason": "그 줄이 막는다", "simpler": "아니다"} for i in reject]})
    if defer or answer:
        put("deferrals.json", {"review_id": "rv-1", "validate_sha256": sha, "deferrals": [{"issue_id": i, "finding": "F-901"} for i in defer],
                               **({"answer": {"by": "사용자", "at": "2026-01-02", "issues": list(answer)}} if answer else {})})
    if note:
        put("self-review.md", note)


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
    d7 = v(*("resolved",) * 6 + ("withdrawn",))
    got = [compute(d7, rj(i))[2]["withdrawn"] for i in ("ISSUE-7", "ISSUE-0007", "ISSUE-007", "ISSUE-07a")]
    try:
        compute({"issue_resolutions": [{"issue_id": i, "resolution_status": "resolved"} for i in ("ISSUE-7", "ISSUE-007")]})
        got.append("중복을 놓쳤다")
    except Unrun:
        pass
    case("f1410-digit-width — 자릿수만 다른 번호는 같은 지적이다(판정 안에서 겹치면 중복) · 숫자로 끝나지 않으면 글자 그대로", got == [1, 1, 1, 0], got)
    got = [compute(d7, rj(i))[2]["withdrawn"] for i in ("REV-7", "gpt:ISSUE-7", "7", "issue-7")]
    case("f1410-prefix-kept — 머리글자가 다르면 맞지 않는다", got == [0] * 4, got)
    got = [[s for s in compute(d7, rj(*ids))[1] if "하나도 없다" in s] for ids in (("C7", "C-8"), ("C7", "ISSUE-7"), ())]
    case("f1431-unmatched-id-named — 기각 번호가 판정에 하나도 없으면 그 번호를 댄다 · 하나라도 맞으면 조용하다", len(got[0]) == 1 and "C7, C-8" in got[0][0] and got[1:] == [[], []], got)
    d = v("resolved", "unresolved", "regressed", "withdrawn", "partially_resolved")
    for i, w in zip(d["issue_resolutions"], ("쓰지 않는다", "x 를 지운다\nOPEN: ISSUE-999 가짜", "", "되돌린다", None)):
        i["remaining_work"] = w
    out = [s for s in main_args(["--validate", "-"], d, None)[2] if s.startswith("OPEN")]
    case("f1450-open-lines — 남은 지적마다 번호 · 상태 · 처방 원문 한 줄. 줄바꿈은 글자로, 빈 처방은 없다고, 기각 목록 밖 withdrawn 도 든다",
         out == ["OPEN: ISSUE-002 unresolved — x 를 지운다\\nOPEN: ISSUE-999 가짜", "OPEN: ISSUE-003 regressed — 처방이 적혀 있지 않다", "OPEN: ISSUE-004 withdrawn(기각 목록 밖) — 되돌린다",
                 "OPEN: ISSUE-005 partially_resolved — 처방이 적혀 있지 않다"], out)
    with tempfile.TemporaryDirectory() as td:
        def closed(*rounds, since="", moved=False, **kw):
            work = os.path.join(td, str(len(os.listdir(td))))
            sample_review(work, *rounds, **kw)
            if moved:
                os.rename(work, work + "-moved")
                work += "-moved"
            rc, _, out = main_args(["--close", work, "--findings-root", os.path.join(work, "registry"), *(["--since", since] if since else [])], None, None)
            return rc, [s.split(" — ")[0] for s in out if s.startswith(("OPEN", "ACCEPTED", "UNRUN", "validate"))]
        got = [closed(["unresolved"], ["resolved"]), closed(["resolved"], ["unresolved"]), closed(["resolved"], ["unresolved"], moved=True), closed(["resolved"], lose=[1]),
               closed(["resolved"], since="2026-01-01T00:00:00Z")[0], closed(["resolved"], since="2026-01-01T00:00:01Z")[0]]
        bad = os.path.join(td, "broken")
        sample_review(bad, ["resolved"])
        with open(os.path.join(bad, "gpt-rounds.json"), "w", encoding="utf-8") as f:
            f.write("{")
        got.append((main_args(["--close", bad], None, None)[0], no_recheck(bad)))
        other = os.path.join(td, "other-family")   # 계획 재확인은 리뷰의 것이 아니다
        sample_review(other, ["resolved"], ["unresolved"])
        doc = load(os.path.join(other, "gpt-rounds.json"))
        doc["keys"]["plan/verify"] = {"artifact": "plan", "family": "verify", "slots": [doc["keys"]["code/verify"]["slots"].pop()]}
        with open(os.path.join(other, "gpt-rounds.json"), "w", encoding="utf-8") as f:
            json.dump(doc, f)
        got.append(main_args(["--close", other], None, None)[0])
        old = os.path.join(td, "no-ledger")   # 원장 없이 남은 판정 — 앞 리뷰가 닫히기 전의 것은 보지 않는다
        sample_review(old, ["unresolved"])
        os.remove(os.path.join(old, "gpt-rounds.json"))
        os.rename(os.path.join(old, "review", "gpt-validate-1.json"), os.path.join(old, "review", "gpt-validate.json"))
        os.utime(os.path.join(old, "review", "gpt-validate.json"), (1767225600, 1767225600))   # 2026-01-01T00:00:00Z
        got.append([(main_args(["--close", old, *s], None, None)[0], bool(no_recheck(old, *s[1:]))) for s in ([], ["--since", "2025-12-31T23:59:59Z"], ["--since", "2026-01-01T00:00:00Z"], ["--since", "2026-01-01T00:00:01Z"])])
        os.makedirs(os.path.join(old, "review", "closed", "old"))   # 앞 리뷰를 닫은 판정의 사본 — 시각과 상관없이 앞 리뷰의 것이다. 바이트가 다르면 같은 초에 썼어도 이번 것이다
        for text in ("{}", None):
            with open(os.path.join(old, "review", "closed", "gpt-validate-v1.json"), "w", encoding="utf-8") as f:
                f.write(text or open(os.path.join(old, "review", "gpt-validate.json"), encoding="utf-8").read())
            got.append([bool(no_recheck(old, s)) for s in ("2026-01-01T00:00:00Z", "")])
        odd = os.path.join(old, "review", "closed", "gpt-validate-v0.json")   # 읽지 못하는 사본
        os.makedirs(odd)
        got.append((bool(no_recheck(old)), main_args(["--close", old], None, None)[0]))
        os.rmdir(odd)
        with open(os.path.join(old, "review", "gpt-validate.json"), "w") as f:
            f.write("{")
        got.append(main_args(["--close", old], None, None)[0])
        both = os.path.join(td, "ledger-and-copy")   # 원장이 있으면 그 밖의 판정 파일은 앞 호출의 결과다 — 폴더를 옮기면 시각이 새것이 된다
        sample_review(both, ["unresolved"])
        with open(os.path.join(both, "review", "gpt-validate.json"), "w", encoding="utf-8") as f:
            json.dump({}, f)
        got.append(bool(no_recheck(both, "2026-01-01T00:00:01Z")))
        case("f1419-ledger-names-last — 원장이 정한 마지막 호출을 본다(폴더를 옮겨도) · 결과가 바뀌었거나 원장이 깨졌으면 2 · 같은 초의 호출은 이번 것 · 계획 계열은 보지 않는다 · 원장 없는 판정은 닫은 시각부터 쓴 것만이고 앞 리뷰를 닫은 판정의 사본과 같으면 보지 않는다 · 사본을 읽지 못하거나 깨진 판정은 2",
             got == [(0, []), (1, ["OPEN: ISSUE-001 unresolved"]), (1, ["OPEN: ISSUE-001 unresolved"]), (2, []), 0, 2, (2, ""), 0, [(1, False), (1, False), (1, False), (2, True)], [False, False], [True, True], (False, 2), 2, True], got)
        two = {"ISSUE-001": "resolved"}
        got = [closed(["resolved", "unresolved"], two), closed(["resolved", "withdrawn"], two), closed(["resolved", "withdrawn"], two, reject=["ISSUE-2"]),
               closed(["resolved", "unresolved"], ["resolved", "resolved"], two), closed(["resolved", "unresolved"], None, two)]
        case("f1419-dropped-issue-stays-open — 앞에서 남은 번호를 다시 묻지 않으면 남은 것이다 · 뒤 라운드에서 풀렸거나 근거를 갖춰 거둔 것은 아니다",
             got == [(1, ["OPEN: ISSUE-002 unresolved"]), (1, ["OPEN: ISSUE-002 withdrawn(기각 목록 밖)"]), (0, []), (0, []), (1, ["OPEN: ISSUE-002 unresolved"])], got)
        left = ["unresolved", "partially_resolved", "resolved"]
        got = [closed(left, answer=["ISSUE-1", "ISSUE-002"]), closed(left, answer=["ISSUE-001"])[0], closed(["unresolved", "regressed"], answer=["ISSUE-001", "ISSUE-002"])[0],
               closed(left, defer=["ISSUE-001", "ISSUE-002"]), closed(left, defer=["ISSUE-001"], answer=["ISSUE-001", "ISSUE-002"])]
        stale = os.path.join(td, "stale")
        for doc in (left, left[:2]):   # 답을 받은 뒤 재확인을 다시 했다 — 앞 판정에 묶인 답은 쓰지 않는다
            sample_review(stale, doc, answer=["ISSUE-001", "ISSUE-002"] if doc is left else ())
        got.append(main_args(["--close", stale], None, None)[0])
        blank = os.path.join(td, "blank")
        sample_review(blank, left, answer=["ISSUE-001", "ISSUE-002"])
        path = os.path.join(blank, "review", "deferrals.json")
        doc = load(path)
        for name in ("gpt-review.md", "gpt-review-old.md", "gpt-review-old.md.stream.log", "self-review.md"):   # 앞 리뷰의 GPT 결과도 같은 폴더에 남는다
            with open(os.path.join(blank, "review", name), "w") as f:
                f.write(name)
        for edit in (*({"origin_sha256": file_sha(os.path.join(blank, "review", n))} for n in ("gpt-review.md", "gpt-review-old.md", "gpt-validate-1.json", "self-review.md")), {"origin_sha256": "0" * 64}, {"origin_sha256": None, "answer": {**doc["answer"], "at": " "}}):
            with open(path, "w", encoding="utf-8") as f:   # 원본 지문은 review/gpt-review.md 와 같을 때만 맞다
                json.dump({k: v for k, v in {**doc, **edit}.items() if v is not None}, f)
            got.append(main_args(["--close", blank], None, None)[0])
        os.remove(os.path.join(blank, "gpt-rounds.json"))   # 원장 없는 옛 판정도 원본이 아니다
        os.rename(os.path.join(blank, "review", "gpt-validate-1.json"), os.path.join(blank, "review", "gpt-validate.json"))
        for n in ("gpt-review.md", "gpt-validate.json"):
            with open(path, "w", encoding="utf-8") as f:
                json.dump({**doc, "origin_sha256": file_sha(os.path.join(blank, "review", n))}, f)
            got.append(main_args(["--close", blank], None, None)[0])
        gone = os.path.join(td, "no-origin")   # 원본이 없는 폴더에 남은 옛 미룸 파일은 다 풀린 리뷰를 막지 않는다
        sample_review(gone, ["resolved"])
        with open(os.path.join(gone, "review", "deferrals.json"), "w", encoding="utf-8") as f:
            json.dump({**doc, "origin_sha256": "0" * 64}, f)
        got.append(main_args(["--close", gone], None, None)[0])
        case("f1419-answer-covers — 남은 지적과 미룸 전부에 답이 있을 때만 0 · 하나 빠짐 · regressed · 앞 판정의 답 · 원본이 아닌 파일이나 없는 파일에 묶인 답 · 빈 칸이 있는 답은 1",
             got == [(0, ["ACCEPTED: ISSUE-001 unresolved", "ACCEPTED: ISSUE-002 partially_resolved"]), 1, 1, (1, []), (0, ["ACCEPTED: ISSUE-002 partially_resolved", "ACCEPTED: ISSUE-001 미룸 F-901"]), 1, 0, 1, 1, 1, 1, 1, 0, 1, 0], got)
        guide = os.path.join(td, "guide")
        sample_review(guide, left, defer=["ISSUE-002"])
        said = next(s for s in main_args(["--close", guide], None, None)[2] if s.startswith("NEXT"))
        doc = json.loads(said[said.index("{"):said.rindex("}") + 1])
        doc["answer"] = {"by": "사용자", "at": "2026-01-02", "issues": ["ISSUE-001", "ISSUE-002"]}
        with open(os.path.join(guide, "review", "deferrals.json"), "w", encoding="utf-8") as f:
            json.dump(doc, f)
        got = [main_args(["--close", guide, "--findings-root", os.path.join(guide, "registry")], None, None)[0], [d["issue_id"] for d in doc["deferrals"]]]
        guide = os.path.join(td, "guide-stale")
        sample_review(guide, ["unresolved"], defer=["ISSUE-001"])
        open(os.path.join(guide, "review", "gpt-review.md"), "w").close()
        whole, origin = (file_sha(os.path.join(guide, "review", n)) for n in ("gpt-validate-1.json", "gpt-review.md"))
        for stale in ({}, {"origin_sha256": "1" * 64}, {"origin_sha256": None}, {"validate_sha256": "0" * 64}):
            with open(os.path.join(guide, "review", "deferrals.json"), encoding="utf-8") as f:
                doc = {**json.load(f), "origin_sha256": origin, **stale}
            with open(os.path.join(guide, "review", "deferrals.json"), "w", encoding="utf-8") as f:
                json.dump(doc, f)
            said = next(s for s in main_args(["--close", guide], None, None)[2] if s.startswith("NEXT"))
            doc = json.loads(said[said.index("{"):said.rindex("}") + 1])
            got.append((len(doc["deferrals"]), "origin_sha256" in doc, (doc["review_id"], doc["validate_sha256"]) == ("rv-1", whole)))
        guide = os.path.join(td, "guide-replaced")
        sample_review(guide, ["regressed"], None)
        try:
            close_review(guide)
        except Unrun as e:
            said = re.search(r"`(\[.+\])`", str(e))[1].replace("<수>", "0").replace("<사유>", "GPT 시간 초과").replace("<앞에서 남은 번호들>", "ISSUE-001")
        with open(os.path.join(guide, "review", "self-review.md"), "w", encoding="utf-8") as f:
            f.write(said + "\n")
        got.append(main_args(["--close", guide], None, None)[0])
        case("f1419-next-is-writable — 막힌 마감이 알린 꼴에 답만 채우면 닫힌다 · 이 판정에 묶인 미룸과 원본 지문은 그대로 들고 앞 판정의 미룸은 들지 않는다 · 대체 줄도 알린 꼴 그대로 적으면 읽힌다", got == [0, ["ISSUE-002"], (1, True, True), *[(0, False, True)] * 3, 0], got)
        line = "- [재확인 대체 — 순번 %s · 새 Claude · 남음 %s — GPT 시간 초과 · 다시 본 것 ISSUE-1]\n"
        got = [closed(["unresolved"], None, note=n)[0] for n in ("", "[재확인 대체 — GPT 시간 초과]\n", line % (1, 0), line % (2, 1), line % (2, 0), "```\n" + line % (2, 0) + "```\n", line % (2, 1) + line % (2, 0))]
        got += [closed(["unresolved"], note=line % (1, 0))[0], closed(["unresolved"], lose=[1], note=line % (1, 0))[0]]
        case("f1419-replaced-eye — 끝나지 못한 호출의 순번과 남은 수가 있는 줄만 답이다 · 끝난 판정은 결과를 잃었어도 이 줄로 덮지 못한다", got == [2, 2, 2, 1, 0, 2, 0, 1, 2], got)
        by = lambda *seen: "[재확인 대체 — 순번 %s · 새 Claude · 남음 0 — GPT 시간 초과" + "".join(f" · {s}" for s in seen) + "]\n"   # noqa: E731
        got = [closed(["regressed", "unresolved"], None, note=by() % 2), closed(["regressed", "unresolved"], None, note=by("다시 본 것: ISSUE-001, ISSUE-002") % 2), closed(["regressed", "unresolved"], None, note=by("다시 본 것 ISSUE-2") % 2)[1],
               closed(["regressed"], ["resolved"], None, note=by() % 3)[0], closed(["resolved"], None, note=by() % 2)[0], closed(["regressed"], None, lose=[1], note=by() % 2), closed(["regressed"], None, lose=[1], note=by("다시 본 것 ROUND-1") % 2)[0],
               closed(["regressed"], None, note="[재확인 대체 — 순번 2 · 새 Claude · 남음 0 — ISSUE-001 을 보다가 GPT 시간 초과]\n")[0], closed(["regressed"], None, note=by("다시 본 것 ISSUE-001 은 아직") % 2)[0],
               closed(["regressed"], None, note="[재확인 대체 — 순번 2 · 새 Claude · 남음 0 — 시간 초과 직전에 GPT 가 다시 본 것 ISSUE-001]\n")[0], closed(["regressed"], None, note=by("다시 본 것 ISSUE-001")[:-1] % 2 + " 는 옛 줄이다\n")[0], closed(["regressed"], None, note="[재확인 대체 — 순번 2 · 새 Claude · 남음 0 — [옛 줄] · 다시 본 것 ISSUE-001]\n")[0], closed(["regressed"], None, note="[재확인 대체 — 순번 2 · 새 Claude · 남음 0 — [옛 줄 · 다시 본 것 ISSUE-001]\n")[0]]
        case("f1419-replaced-names-earlier — 대체 줄은 앞에서 남은 번호와 결과를 잃은 순번을 `다시 본 것` 뒤에 댈 때만 그것을 다시 본 것이다 · 사유에 나온 번호와 뒤에 말이 이어진 줄 · 사유에 대괄호가 든 줄은 세지 않는다 · 뒤 라운드가 푼 것은 대지 않아도 된다",
             got == [(1, ["validate: 새 Claude 재확인(순번 2) · 남음 0", "OPEN: ISSUE-001 regressed", "OPEN: ISSUE-002 unresolved"]), (0, ["validate: 새 Claude 재확인(순번 2) · 남음 0"]),
                     ["validate: 새 Claude 재확인(순번 2) · 남음 0", "OPEN: ISSUE-001 regressed"], 0, 0, (2, ["validate: 새 Claude 재확인(순번 2) · 남음 0", "UNRUN: ROUND-1"]), 0, 1, 1, 1, 2, 2, 2], got)
        born = {"ISSUE-001": "resolved", "ISSUE-002": "new"}
        new, moved, own = "OPEN: ISSUE-002 새 지적(minor)", "OPEN: ISSUE-%03d 새 지적(minor · 결과 파일의 번호는 ISSUE-%03d)", {"ISSUE-001": "new", "ISSUE-1": "resolved"}
        got = [closed(born), closed(born, answer=["ISSUE-002"]), closed(born, ["resolved"]), closed(born, ["resolved", "resolved"]), closed(born, None, note=by() % 2), closed(born, None, note=by("다시 본 것 ISSUE-002") % 2)[0],
               closed(born, ["resolved", "resolved"], None, note=by() % 3)[0], closed(own), closed(own, answer=["ISSUE-001"])[0], closed(own, answer=["ISSUE-002"])[0], closed(born, born)[1], closed(own, None, note=by("다시 본 것 ISSUE-002") % 2)[0],
               closed(own, ["resolved"])[1], closed(own, ["resolved", "resolved"]), closed(born, born, ["resolved", "resolved"])[1], closed({"ISSUE-001": "new", "ISSUE-1": "resolved", "ISSUE-002": "new"})[1],
               closed({"ISSUE-001": "new", "ISSUE-1": "new"})[1], closed(born, born, ["resolved"])[1],
               closed({**own, "ISSUE-002": "resolved"})[1], closed({"ISSUE-001": "resolved", "ISSUE-002": "resolved"}, own)[1], main_args(["--validate", "-"], {**v("resolved"), "new_issues_found": [{"id": "ISSUE-009", "severity": "major", "suggestion": "막는다"}]}, None)[1]]
        got += [[s[:4] for s in main_args(["--validate", "-"], {**v("resolved"), "new_issues_found": more}, None)[2]] for more in ([], [{"id": "ISSUE-009", "severity": "major", "suggestion": "막는다"}])]
        case("f1419-new-issue-stays-open — 재확인이 새로 낸 지적은 뒤 라운드가 풀거나 새 Claude 가 다시 보거나 사용자의 답이 있어야 닫힌다 · 같은 판정이나 앞 라운드의 번호와 겹치면 빈 번호를 줘 둘 다 세고, 그 번호로 다시 물어 풀면 닫힌다 · 비율은 그대로 두고 gate 만 fail 이다 · 판정 하나만 재는 출력은 다시 물을 번호를 --close 에서 찾으라고 알린다",
             got == [(1, [new]), (0, ["ACCEPTED: ISSUE-002 새 지적(minor)"]), (1, [new]), (0, []), (1, ["validate: 새 Claude 재확인(순번 2) · 남음 0", new]), 0,
                     0, (1, [moved % (2, 1)]), 1, 0, [moved % (3, 2), new], 0, [moved % (2, 1)], (0, []), [moved % (3, 2)], [moved % (3, 1), new],
                     ["OPEN: ISSUE-001 새 지적(minor)", "OPEN: ISSUE-002 새 지적(minor · 결과 파일의 번호는 ISSUE-1)"], [new, moved % (3, 2)], [moved % (3, 1)], [moved % (3, 1)], "reflection-rate: R=1.000 N=1 gate=fail · resolved 1 · partial 0 · unresolved 0 · regressed 0 · withdrawn 0 · new 1", ["refl"], ["refl", "OPEN", "NOTE"]], got)
        got = [closed(["unresolved"], ["resolved"], lose=[1]), closed(["unresolved"], ["resolved"], lose=[1], answer=["ROUND-1"]), closed(["unresolved"], ["unresolved"], lose=[1], answer=["ROUND-1"])[0]]
        case("f1419-lost-round — 끝난 앞 호출의 결과를 잃으면 2 · 그 순번에 답이 있으면 지나가고 모른 채 넘겼다고 적는다",
             got == [(2, ["UNRUN: ROUND-1"]), (0, ["ACCEPTED: ROUND-1"]), 1], got)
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
    ap.add_argument("--close", metavar="작업 폴더")
    ap.add_argument("--since", default="", help="이 시각보다 먼저 예약한 재확인은 보지 않는다(이미 닫힌 리뷰)")
    ap.add_argument("--self-test", action="store_true")
    a = ap.parse_args(argv)
    if a.self_test:
        return self_test()
    if not a.validate and not a.close:
        print("UNRUN: --validate 나 --close 가 필요하다 (또는 --self-test)", file=sys.stderr)
        return 2
    try:
        if a.close:
            rc, out = close_review(a.close, a.since, a.findings_root or os.environ.get("FZ_FINDINGS_ROOT"))
            print("\n".join(map(one_line, out)))
            return rc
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
    for iid, st, work in x["open"]:
        print(one_line(f"OPEN: {iid} {st} — {work}"))
    if val.get("new_issues_found"):
        print("NOTE: 이 판정만 봐서는 앞 라운드가 쓴 번호를 모른다 — 새 지적을 다시 물을 때는 --close 의 OPEN 줄이 준 번호를 쓴다")
    for w in warn:
        print(one_line(f"WARN: {w}"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
