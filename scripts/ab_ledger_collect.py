# lint:no-root-anchor — 플러그인 루트를 참조하지 않는다. 형제 모듈 import 와 계측기 해시에 이 파일의 디렉토리만 쓴다.
"""ab_ledger_collect.py — A/B 원장 계측기의 한 부분: Workflow 폴더 · 상태 · 입력 · 플러그인 · GPT 로그 → 원장 행(build_row) · 원장 쓰기 · 읽기.

진입점 · 설계 · 측정 규약은 ab_ledger.py 머리말에 있다(이 파일은 그 실행 코드를 나눠 담는다).
"""
from __future__ import annotations
# fz-readers: waived human=1 — `origin` 은 A/B 원장 행의 수집 출처 칸이다(대화록 아님 — 대화록 사람 글 판별은 ab_ledger_transcript 가 fz_readers 로 한다)
import argparse
import collections
import contextlib
import datetime
import hashlib
import json
import math
import os
import pathlib
import re
import shutil
import sys
import tempfile

import freeze_baseline as fb  # noqa: E402 — 형제 모듈(트리 파일 목록·해시)
import fz_wf_metrics as wfm   # noqa: E402 — 형제 모듈(Workflow 폴더 집계)
from ab_ledger_base import (MTIME_TOL_S, SCHEMA, STATE_SCHEMA, instrument_sha, iso, iter_jsonl, norm_model, read_json, secs,
    sha_obj, sha_text)
from ab_ledger_transcript import (CHAIN_SKILLS, _audit_exit, _exit_ok, _same_path, gpt_home_sessions, mcp_summary, parse_transcript, token_usage)


# 반환·하네스 계수가 없을 때의 대체 완주 오라클 — 건강한 run 에서 **항상** 도는 stage (base 트리 실측)
#   peer-review 의 Stage 2 · 3 은 옛 버전에서 조건부였다 — 필수에 넣지 않고 required_stages 가 반환(stage2Ran · tier)을 보고 더한다.
#   지금은 둘 다 늘 돈다. 빠지면 expected_stages_completed(3) 과 어긋나 미완주로 잡힌다
# ⛔ 열쇠는 **워크플로 스크립트 이름**(transcript 의 Workflow 결과 `workflowName`)이다 — 스킬 이름이 아니다(F-335 ⑥).
#    stage 는 스크립트가 낸다. 스킬 이름으로 찾으면 스킬이 다른 스크립트를 부른 run(예: 계획 스킬의 다른 변형)에
#    엉뚱한 stage 를 요구하거나, 같은 스크립트를 다른 스킬 이름으로 수집한 run 이 '표 없음' 으로 미완주가 된다.
STAGES_BY_SCRIPT = {
    "plan-lean2": ("L1-full", "L1-edge", "L1-impact", "L2-merge"),
    "review-live": ("R1-arch", "R1-quality", "R2-arch", "R2-quality", "R3-counter"),
    "peer-review": ("R1-arch", "R1-quality", "R1-correct"),
}
#    plan-lean2 · review-live 는 지금 저장소에 없다 — 그 워크플로로 돈 옛 실행을 다시 판정하려고 남긴 행이다.
#    지금의 fz-plan · fz-review 는 워크플로를 부르지 않으므로 이 표를 쓰지 않는다.
# 스킬 → 기본 스크립트 — 표시와 호환 보기(REQUIRED_STAGES · tests/workflows/stage-rules-real.js 가 스킬 배선을 대조)에만 쓴다
SKILL_SCRIPTS = {"fz-plan": "plan-lean2", "fz-review": "review-live", "fz-peer-review": "peer-review"}
REQUIRED_STAGES = {sk: STAGES_BY_SCRIPT[sc] for sk, sc in SKILL_SCRIPTS.items()}
# 워크플로를 부르지 않는 스킬 → 만들지 않은 눈을 새 Claude 가 맡을 때의 에이전트(modules/mode-gate.md § 브리프)
EYE_AGENTS = {"fz-plan": "fz:plan-structure", "fz-review": "fz:review-correctness"}
# 행의 워크플로 → 눈이 있어야 하는 단계(차례대로) — 체인은 계획 눈과 리뷰 눈이 모두 있어야 한다
EYE_STAGES = {"fz-plan": ("fz-plan",), "fz-review": ("fz-review",), "fz-chain": ("fz-plan", "fz-review")}
# 눈도 워크플로도 없이 산출로 완주를 정하는 스킬 — fz-commit 의 산출은 입력 저장소의 새 커밋이고, fz-pr 의 산출은 PR 본문 파일(--artifact)이다
OUTPUT_SKILLS = ("fz-commit", "fz-pr")


# ── Workflow 폴더 · 상태 · 입력 · 플러그인 · GPT 로그 ─────────────────────────
REQUIRED_WATCH = ("user_agent_memory", "repo_agent_memory", "user_sessions")   # 프로토콜 §2 — 없으면 AC-7 판정 불가
# 이름별 정본 경로 — 이름만 맞고 엉뚱한 곳을 보면 감시가 아니다(repo_agent_memory 는 그 run 의 입력 저장소 안)
CANON_WATCH = {"user_agent_memory": "~/.claude/agent-memory", "user_sessions": "~/.claude/sessions"}
# 폴더에 다른 주체의 파일이 섞인 감시 이름은 파일 패턴도 정본이어야 한다(세션 등록·키 파일은 run 마다 바뀐다)
CANON_PATTERN = {"user_sessions": "SESSION-*_issues.json"}
ALLOWED_PLUGIN_WRITES = ("experiment-log.md",)   # 스킬이 플러그인 루트에 쓰는 지표 파일(RV:103 · PL:139) — 코드 아님


def required_stages(script, stage2_ran, tier=None, merge_skipped=None):
    """건강한 run 에서 반드시 돈 stage — 워크플로 스크립트 이름으로 찾고, 반환이 알려 준 실행 모드(tier·Stage 2·병합 생략)를 따른다."""
    need = list(STAGES_BY_SCRIPT.get(script, ()))
    if script == "review-live" and stage2_ran is False:   # 조건부 Stage 2 arm 이 '안 돌렸다' 고 반환한 경우만 뺀다
        need = [x for x in need if not x.startswith("R2-")]
    if script == "plan-lean2" and merge_skipped:   # mergeMode 'conditional' 이 병합을 생략했다고 반환한 경우만 뺀다(F-356 G5)
        need = [x for x in need if x != "L2-merge"]
    if script == "peer-review":
        if stage2_ran:
            need += ["R2-arch", "R2-quality"]
        if tier == 3:
            need += ["R3-counter"]
    return need


def expected_stages_completed(script, stage2_ran, tier=None):
    """반환 metrics.stagesCompleted 의 기대값 — 스크립트 이름으로 찾는다(base 트리 실측 — plan-lean2:231 · review-live:220 ·
    peer-review 는 반환 직전의 stagesCompleted 계산). 모르는 스크립트는 None(기대 없음 → 반환 metrics 가 있으면 미완주)."""
    if script == "plan-lean2":
        return 2
    if script == "review-live":
        return 2 if stage2_ran is False else 3
    if script == "peer-review":
        if tier == 3:
            return 3
        if tier == 2:
            return 2 if stage2_ran else 1
    return None


def _model_counts(agents):
    """read_agent 판독들 → (model 별 · effort 별) 응답 수. 합성 응답(`<synthetic>`)은 뺀다."""
    models, efforts = collections.Counter(), collections.Counter()
    for ag in agents:
        for m, e in ag["msg_models"]:
            if m and m != "<synthetic>":
                models[norm_model(m)] += 1
                if e:
                    efforts[e] += 1
    return dict(models), dict(efforts)


def _answered(ag):
    """모델이 답한 기록인가 — 합성 응답(`<synthetic>`)만 있거나 응답이 없으면 도구 호출 0 · 토큰 0 을 잰 것이 아니다."""
    return any(m != "<synthetic>" for m, _ in ag.get("msg_models") or [])


def direct_records(tp, subs):
    """직접 호출마다 (호출 {type, agent_id, ok}, 기록 | None, 시작했는가). 결과에 에이전트 id 가 없으면 기록 옆 meta 의 호출 id(toolUseId)로 찾는다.
    ⛔ 시작하지 않은 호출은 띄우기 전에 거부됐다고 오류 글이 말하고 그 호출의 기록도 없는 것뿐이다 — 결과가 없거나 다른 오류로 끝난 호출은 돌았을 수 있다.
    ⛔ 모델이 답하지 않은 기록은 읽지 못한 것이다(_answered)."""
    by_call = {}
    for p in (x for s in subs for x in pathlib.Path(s).glob("agent-*.meta.json")):
        try:
            meta = read_json(p)
        except (OSError, ValueError):
            continue
        if isinstance(meta, dict) and isinstance(meta.get("toolUseId"), str) and meta["toolUseId"]:
            by_call[meta["toolUseId"]] = p.name[len("agent-"):-len(".meta.json")]
    out = []
    for c in tp["agents"]:
        aid = c["agent_id"] or by_call.get(c["id"])
        name = f"agent-{aid}.jsonl"
        try:
            rec = wfm.read_agent(next((p for s in subs for p in [os.path.join(s, name)] if os.path.isfile(p)), name))
        except OSError:
            rec = None
        if rec and (rec["bad_lines"] or rec["format_problems"] or not _answered(rec)):
            rec = None
        out.append(({"type": c["type"], "agent_id": aid, "ok": c["ok"]}, rec, bool(aid) or not c["refused"]))
    return out


def review_launches(tp, dirs):
    """이 run 의 세션이 run 동안 부른 독립 리뷰 런처(`independent-review`)의 성공한 호출 수 — 호출 줄이 적은 세션 · 종류 · 끝 시각으로 가린다.
    ⛔ 경로가 가까운 것은 근거가 아니다 — 다른 실행의 호출로 이 run 의 눈을 채우지 않는다. 호출 줄이 없는 옛 런처의 감사와 피어 리뷰 종류(`peer-independent-review`)는 세지 않는다."""
    lo, hi = (t.timestamp() if t else None for t in (tp["start"], tp["end"]))
    return sum(1 for r in launcher_records(dirs) if r["ok"] and r["kind"] == "independent-review" and r["session"] in tp["session_ids"]
               and (lo is None or r["at"] >= lo) and (hi is None or r["at"] <= hi + 1))


def launcher_records(dirs):
    """런처 호출마다 한 건 {path, kind, session, begin, at, ok, banner} — 원천은 `<stem>.calls.jsonl` 의 줄이다. 그 줄을 쓰지 않던 런처의 감사는 파일 하나가 한 건이고
    종류 · 세션은 모른다(None) · 시각은 감사를 마지막에 쓴 때다. 읽지 못한 줄과 감사는 넣지 않는다 — 그 호출은 짝이 없어 미측정으로 남는다."""
    num = lambda v: isinstance(v, (int, float)) and not isinstance(v, bool)   # noqa: E731
    out, seen = [], set()
    for f in sorted({os.path.realpath(x) for d in dirs or [] for pat in ("*.calls.jsonl", "*.audit.json") for x in pathlib.Path(d).rglob(pat)}):
        if f.endswith(".audit.json"):
            stem = f[:-len(".audit.json")]
            if os.path.isfile(stem + ".calls.jsonl"):
                continue
        try:
            with open(f, encoding="utf-8", errors="replace") as fh:   # 감사도 먼저 연다 — 못 읽은 감사는 실패한 호출의 기록이 아니다
                text, at = fh.read(), os.fstat(fh.fileno()).st_mtime
            if f.endswith(".audit.json"):
                out.append({"path": f, "kind": None, "session": None, "begin": at, "at": at, "ok": _audit_exit(text) == 0, "banner": parse_gpt_log(stem + ".json.stream.log")})
                continue
        except (OSError, ValueError) as e:   # 찾은 뒤 옮겨졌거나 권한이 없거나 깨졌다 — 다른 실행의 기록 하나가 수집을 끊지 않는다. 이 run 의 것이면 그 호출이 미측정으로 남는다
            print(f"런처 호출 기록을 읽지 못했다 — {os.path.basename(f)}: {type(e).__name__}", file=sys.stderr)
            continue
        for ln in text.split("\n"):
            try:
                r = json.loads(ln)
            except ValueError:
                continue
            if isinstance(r, dict) and isinstance(r.get("call"), str) and r["call"] not in seen and num(r.get("begin")) and num(r.get("at")):
                seen.add(r["call"])
                who = r.get("callerSession")
                out.append({"path": f, "kind": r.get("kind"), "session": who if isinstance(who, str) else None, "begin": r["begin"], "at": r["at"],
                            "ok": _exit_ok(r.get("exit")), "banner": parse_banner(str(r.get("banner") or ""))})
    return out


def direct_summary(workflow, tp, subs, recorded=None, launched=0):
    """Workflow 밖 직접 호출 → {calls, out_tok, turns, so_retries, eye}. 기록은 subs(세션마다의 `<대화록 이름>/subagents`)의 `agent-<id>.jsonl` 이다.
    recorded = 이미 읽은 direct_records · launched = 성공한 독립 리뷰 런처 수(정식 GPT 리뷰를 대신한다).
    eye = 만들지 않은 눈의 증거 — 성공한 GPT 검증 호출 수(gpt) · 오류 없이 끝난 눈 에이전트 수(agents)와 그 기록의 model · effort ·
    눈이 없는 단계(missing). 워크플로로만 도는 스킬은 None 이다. ⛔ 눈이 아닌 호출은 calls 에 적기만 한다.
    ⛔ 기록이 없거나 형식을 어긴 호출이 있으면 합은 0 이 아니라 None(미측정)이다."""
    calls, recs, eyes = [], [], []
    stages = EYE_STAGES.get(workflow, ())
    found = collections.Counter()   # 단계 → 눈의 증거 수
    for c, rec, _ in direct_records(tp, subs) if recorded is None else recorded:
        models, efforts = _model_counts([rec] if rec else [])
        calls.append(dict(c, models=models, efforts=efforts))
        recs.append(rec)
        for sk in stages:
            if c["ok"] and c["type"] == EYE_AGENTS[sk]:
                eyes.append(rec)
                found[sk] += 1
    out = {"calls": calls, "eye": None}
    for k in ("out_tok", "turns", "so_retries"):
        out[k] = None if None in recs else sum(r[k] for r in recs)
    if stages:
        # 계획과 리뷰가 같은 꼴로 부르는 호출(verify)은 앞 단계의 눈으로만 센다 — 계획을 두 번 본 체인이 리뷰까지 본 것으로 남지 않게
        gpt = [next(sk for sk in stages if sk in g["eye"]) for g in tp["gpt"] if g["ok"] and set(stages) & set(g["eye"])]
        gpt += ["fz-review"] * (launched if "fz-review" in stages else 0)
        found.update(gpt)
        read = [r for r in eyes if r]
        models, efforts = _model_counts(read)
        out["eye"] = {"gpt": len(gpt), "agents": len(eyes), "unread": len(eyes) - len(read), "missing": [sk for sk in stages if not found[sk]],
                      "models": models, "efforts": efforts, "advisor": sum(r["advisor"] for r in read)}
    return out


def fork_records(subs):
    """세션의 subagents 폴더들 → `context: fork` 로 돈 스킬의 기록 파일. Agent · Task 호출의 기록은 meta 에 그 호출 id(toolUseId)가 있고 fork 의 기록에는 없다.
    ⛔ meta 를 읽지 못한 기록은 fork 로 세지 않는다 — Lead 에 응답이 없는 run 이면 미완주로 남는다."""
    out = []
    for p in sorted(str(x) for s in subs for x in pathlib.Path(s).glob("agent-*.jsonl")):
        try:
            meta = read_json(p[:-len(".jsonl")] + ".meta.json")
        except (OSError, ValueError):
            continue
        if isinstance(meta, dict) and "toolUseId" not in meta:
            out.append(p)
    return out


def commit_info(root, head):
    """fz-commit 의 산출 → {tree, new} — 입력 저장소 HEAD 의 트리 해시와 run 전 HEAD(head) 뒤에 생긴 커밋 수. 읽지 못한 칸은 None 이다."""
    git = lambda *x: (fb.git(pathlib.Path(root), *x) or "").strip() if root and head else ""   # noqa: E731
    new = git("rev-list", "--count", f"{head}..HEAD")
    return {"tree": git("rev-parse", "HEAD^{tree}") or None, "new": int(new) if new else None}


def wf_summary(folder):
    if not folder or not os.path.isdir(folder):
        return None
    # ⛔ journal.jsonl · agent-*.jsonl 은 fz_wf_metrics 가 한 번씩만 읽는다 — 여기서 다시 열지 않고 그 판독을 쓴다(F-335 ⑤).
    #    journal started 수 · 빈·오류 결과 수(건수만 세면 빈 결과도 완주로 읽힌다) · 응답별 model · effort 가 그 판독에 있다
    w = wfm.read_wf(folder)
    models, efforts = _model_counts(w["agents"])
    return {
        "run_id": w["wf"], "dir": folder, "n_agents": w["n_agents"], "journal_results": w["journal_results"],
        "journal_started": w["journal_started"], "journal_empty_results": w["journal_empty_results"],
        "journal_ids_match": w.get("journal_ids_match") is True,
        "wall_s": w["wall"], "critical_path_s": w["critical_path"], "advisor": w["advisor"],
        "out_tok": w["out_tok"], "thinking": w["thinking"], "turns": sum(a["turns"] for a in w["agents"]),
        "so_retries": w["so_retries"], "so_errors": w["so_errors"], "stages": w["stages_seen"],
        "tokens_partial": w["tokens_partial"], "errors": w["errors"],
        "bad_lines": sum(a["bad_lines"] for a in w["agents"]),
        "workers": [{"stage": a["stage"], "out_tok": a["out_tok"], "turns": a["turns"], "tools": a["tools"],
                     "dur_s": a["dur"]} for a in w["agents"]],
        "models": models, "efforts": efforts,
        # F-325 — 워커의 플러그인 밖 MCP 호출. 워커 로그를 못 읽었으면(agent-*.jsonl 0건 · 읽기 오류) 0 이 아니라 미측정이다
        "mcp_external": [c for a in w["agents"] for c in a.get("mcp_external") or []],
        "mcp_unmeasured": not w["agents"] or any(x.startswith("agent-") for x in w["errors"])   # journal 없음 등은 워커 로그 문제가 아니다
        # 호출 줄이 빠진 결과 — 어느 도구인지 모른다(S14 2차 ISSUE-004) · 응답이 하나도 없는 로그 — 호출 0 을 잰 것이 아니다
        or any(a.get("orphan_results", 1) or not _answered(a) for a in w["agents"]),
    }


def external_mcp_merge(lead_calls, wf_runs, direct=()):
    """F-325 — 플러그인 밖 MCP 호출을 Lead · Workflow 워커 · 직접 부른 에이전트(direct = [(이름, 기록 | None)]) transcript 에서 함께 센다(같은 세션 · 호출 id 는 한 번).
    로그를 읽지 못한 Workflow(폴더 없음 · 로그 0건 · 읽기 오류)와 직접 호출은 unmeasured 에 적는다 — judge 가 그 run 을 뺀다."""
    calls, unmeasured = list(lead_calls or []), []
    for name, rec in direct:
        if rec is None or rec.get("orphan_results", 1):
            unmeasured.append(name)
        else:
            calls += rec.get("mcp_external") or []
    for e in wf_runs:
        s = e.get("summary")
        if s is None or s.get("mcp_unmeasured"):
            unmeasured.append(e.get("run_id"))
        else:
            calls += s.get("mcp_external") or []
    return mcp_summary(calls, len(wf_runs), unmeasured)


def snapshot(watch: dict) -> dict:
    """{이름: 경로[::파일 패턴]} → 존재 여부 + 파일별 sha256. 해시는 **이름·존재·상대 경로·내용**만 본다 — run 마다
    저장소 경로가 달라도 같다(경로는 기록만 한다). `::패턴` 은 폴더 안에서 그 패턴(fnmatch)에 맞는 파일만 본다 —
    `~/.claude/sessions` 처럼 다른 주체의 파일(세션 등록·키)이 섞인 폴더에서 fz 트래커만 감시할 때 쓴다."""
    import fnmatch
    out = {}
    for name, spec in sorted(watch.items()):
        path, _, pattern = spec.partition("::")
        p = pathlib.Path(os.path.expanduser(path))
        files = {}
        if p.is_dir():
            for f in sorted(p.rglob("*")):
                rel = str(f.relative_to(p))
                if f.is_file() and (not pattern or fnmatch.fnmatch(rel, pattern)):
                    files[rel] = fb.hash_file(f)
        elif p.is_file():
            files[p.name] = fb.hash_file(p)
        out[name] = {"path": str(p), "pattern": pattern or None, "exists": p.exists(), "files": files}
    return {"schema": STATE_SCHEMA, "watch": out, "hash": state_hash(out)}


def input_record_ok(inp) -> bool:
    """`input` 이 쓴 기록 그대로인가 — 자기 해시(sha256)가 나머지 칸을 다시 잰 값과 같다(빠지거나 형이 바뀐 칸 · 해시 없는 옛 기록은 거짓)."""
    return isinstance(inp, dict) and inp.get("sha256") == sha_obj({k: v for k, v in inp.items() if k != "sha256"})


def snapshot_ok(snap) -> bool:
    """snapshot() 이 쓴 모양 그대로인가 — schema · 감시 이름마다 {path, pattern, exists, files} 형 · 기록한 hash == 다시 잰 hash."""
    if not isinstance(snap, dict) or snap.get("schema") != STATE_SCHEMA or not isinstance(snap.get("watch"), dict):
        return False
    for v in snap["watch"].values():
        if not (isinstance(v, dict) and isinstance(v.get("path"), str) and isinstance(v.get("pattern"), (str, type(None)))
                and type(v.get("exists")) is bool and isinstance(v.get("files"), dict)
                and all(isinstance(k, str) and isinstance(h, str) for k, h in v["files"].items())):
            return False
    return snap.get("hash") == state_hash(snap["watch"])


def _state_key(v):
    return [bool((v or {}).get("exists")), (v or {}).get("files", {})]


def state_hash(watch) -> str:
    return sha_obj({k: _state_key(v) for k, v in watch.items()})


def state_diff(a, b):
    """두 스냅샷에서 존재·파일 집합·내용이 다른 이름. 한쪽에만 있는 이름은 '없음' 과 비교한다."""
    return [n for n in sorted(set(a) | set(b)) if _state_key(a.get(n)) != _state_key(b.get(n))]


def state_info(pristine, start, end, input_root=None):
    """→ 해시 · leak(시작 ≠ 기준) · writes(종료 − 시작) · problems(감시 누락·경로 불일치 — AC-7 판정 불가)."""
    try:
        p, s = read_json(pristine), read_json(start)
    except (OSError, ValueError, TypeError):
        return {"start_hash": None, "pristine_hash": None, "end_hash": None, "leak": None, "writes": None,
                "problems": ["스냅샷을 읽지 못했다"]}
    e = None
    try:
        e = read_json(end) if end else None
    except (OSError, ValueError):
        e = None
    bad = [w for w, x in (("pristine", p), ("start", s), ("end", e)) if (x is not None or w != "end") and not snapshot_ok(x)]
    if bad:
        # ⛔ 구조가 틀렸거나 해시가 다른 스냅샷은 비교하지 않는다 — 빠진 감시 이름 · 파일을 '변화 없음' 으로 읽지 않는다
        return {"start_hash": None, "pristine_hash": None, "end_hash": None, "leak": None, "writes": None,
                "problems": [f"{w} 스냅샷 형식 · 해시 불일치" for w in bad]}
    snaps = [("pristine", p), ("start", s)] + ([("end", e)] if e else [])
    problems = [f"{which} 에 감시 이름 {n} 없음" for which, snap in snaps
                for n in REQUIRED_WATCH if n not in (snap.get("watch") or {})]
    if not e:
        problems.append("종료 스냅샷 없음")
    for which, snap in snaps:
        for n, canon in CANON_WATCH.items():
            w = (snap.get("watch") or {}).get(n) or {}
            got = w.get("path")
            if got and os.path.expanduser(got) != os.path.expanduser(canon):
                problems.append(f"{which} 의 {n} 경로가 정본({canon})이 아니다: {got}")
            if n in CANON_PATTERN and w and w.get("pattern") != CANON_PATTERN[n]:
                problems.append(f"{which} 의 {n} 파일 패턴이 정본({CANON_PATTERN[n]})이 아니다: {w.get('pattern')}")
    rp = ((s.get("watch") or {}).get("repo_agent_memory") or {}).get("path")
    want = os.path.join(os.path.realpath(input_root), ".claude", "agent-memory") if input_root else None
    if not rp:
        problems.append("start 의 repo_agent_memory 경로가 비었다")
    elif want and os.path.realpath(rp) != want:
        problems.append(f"repo_agent_memory 감시 경로가 입력 저장소의 .claude/agent-memory 가 아니다: {rp}")
    # ⛔ 종료 쪽도 같은 곳을 봐야 한다 — 경로는 해시 키가 아니라서, 둘 다 빈 다른 폴더면 '쓰기 없음' 으로 같게 읽힌다(v4.40.0 리뷰)
    ep = ((e.get("watch") or {}).get("repo_agent_memory") or {}).get("path") if e else None
    if e and rp and (not ep or os.path.realpath(ep) != os.path.realpath(rp)):
        problems.append(f"end 의 repo_agent_memory 경로가 start 와 다르다: {ep}")
    writes = None
    if e:
        writes = {}
        for n in state_diff(s["watch"], e["watch"]):
            a = (s["watch"].get(n) or {}).get("files", {})
            b = (e["watch"].get(n) or {}).get("files", {})
            writes[n] = sorted(k for k in set(a) | set(b) if a.get(k) != b.get(k))
    return {"start_hash": state_hash(s["watch"]), "pristine_hash": state_hash(p["watch"]),
            "end_hash": state_hash(e["watch"]) if e else None,
            "leak": state_diff(p["watch"], s["watch"]), "writes": writes, "problems": problems}


def input_commits(root):
    commits = {}
    if root and os.path.isdir(root):
        for ref in ("main", "feature"):
            out = fb.git(pathlib.Path(root), "rev-parse", "--verify", "--quiet", ref + "^{commit}")
            if out and out.strip():
                commits[ref] = out.strip()
        if not commits:
            out = fb.git(pathlib.Path(root), "rev-parse", "--verify", "--quiet", "HEAD^{commit}")
            if out and out.strip():
                commits["HEAD"] = out.strip()
    return commits


def tree_digest(root, exclude=()):
    """git 이 보는 작업 트리 파일(추적 + 미추적 비무시)의 내용 해시 — freeze_baseline 헬퍼. exclude 는 루트 상대 경로."""
    files = fb.tree_files(pathlib.Path(root), exclude=exclude) if root and os.path.isdir(root) else None
    if not files:
        return None
    got, unread = fb.collect_hashes(pathlib.Path(root), files)
    return None if unread else sha_obj(got)


def input_hash(fixture, commits, prompt_sha, tree=None):
    if not commits or not prompt_sha:
        return None
    return sha_obj({"fixture": fixture, "commits": commits, "prompt_sha": prompt_sha, "tree": tree})


def plugin_info(root):
    if not root or not os.path.isdir(root):
        return {"root": root, "sha": None, "dirty": None, "tree_hash": None}
    p = pathlib.Path(root)
    sha = (fb.git(p, "rev-parse", "HEAD") or "").strip() or None
    st = fb.git(p, "status", "--porcelain", "--untracked-files=all")
    return {"root": root, "sha": sha, "dirty": (bool(st.strip()) if st is not None else None), "tree_hash": tree_digest(root),
            "code_hash": tree_digest(root, exclude=ALLOWED_PLUGIN_WRITES)}


ANSI_RE = re.compile(r"\x1b\[[0-9;]*m")


def parse_gpt_log(path):
    """GPT 스트림 로그 → 배너(parse_banner) · 읽지 못하면 None."""
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            return parse_banner(fh.read())
    except (OSError, TypeError):
        return None


def parse_banner(text):
    """CLI 배너 글 → model·reasoning effort·CLI 버전·session id. 둘째 구분선 전까지만 본다."""
    lines = ANSI_RE.sub("", text).splitlines()
    info = {"model": None, "effort": None, "version": None, "session": None}
    seps = 0
    for line in lines[:60]:
        if line.startswith("--------"):
            seps += 1
            if seps >= 2:
                break
            continue
        m = re.match(r"^model:\s*(\S+)", line)
        if m:
            info["model"] = m.group(1)
        m = re.match(r"^reasoning effort:\s*(\S+)", line)
        if m:
            info["effort"] = m.group(1)
        m = re.match(r"^session id:\s*([0-9a-f-]{36})", line)
        if m:
            info["session"] = m.group(1)
        m = re.search(r"\bv(\d+\.\d+\.\d+)\s*$", line)
        if m and seps == 0 and not info["version"]:
            info["version"] = m.group(1)
    # 배너가 덜 됐으면(줄이 빠지거나 잘렸으면) 배너 없음이다 — 빈 칸을 남긴 채 비교에 싣지 않는다. 실측 로그 655개 위반 0
    if seps < 2 or not all(info.values()) or not re.fullmatch(r"[A-Za-z0-9][\w.\-]*", info["model"]) or not re.fullmatch(r"[a-z]+", info["effort"]):
        return None
    return info


# ── collect ────────────────────────────────────────────────────────────
# CollectSpec — 원장 행의 collect_args 에 저장하는 수집 인자(F-335 ④). ⛔ 저장 키는 **이 필드 이름**이다 — CLI 의 전역 플래그
#   (--self-test · --case)나 argparse 내부 키(func · cmd)가 영속 스키마에 새지 않는다. recollect · 원천 대조는 이 필드만 읽고
#   (collect_spec_args), 옛 형식 행(버전 없음 · vars(a) 그대로)도 모르는 키를 버리고 없는 필드를 기본값으로 읽는다.
#   필드를 더하는 것은 호환 변경이다(기본값). 필드의 뜻을 바꾸면 버전을 올린다.
COLLECT_SPEC_VERSION = "collect/1"
COLLECT_SPEC = (("ledger", None), ("workflow", None), ("arm", None), ("run", None), ("order", None), ("phase", None),
                ("release", None), ("run_id", None), ("fixture", None), ("transcript", None), ("artifact", None),
                ("input_root", None), ("input_json", None), ("state_pristine", None), ("state_start", None),
                ("state_end", None), ("gpt_log", None), ("gpt_log_dir", None), ("evidence_dir", None), ("tasks_dir", None),
                ("endpoint_clock", None), ("endpoint_clock_source", None), ("sleep_log", None),
                ("more_transcripts", None))   # fz-chain 의 둘째 세션부터(차례대로) — transcript 는 언제나 첫 세션이다


def collect_spec_args(src):
    """collect 인자(argparse Namespace · 원장 행의 collect_args dict) → CollectSpec 필드만 담은 Namespace."""
    d = vars(src) if isinstance(src, argparse.Namespace) else dict(src or {})
    return argparse.Namespace(**{k: d.get(k, v) for k, v in COLLECT_SPEC})


def _evidence_dir(a):
    return a.evidence_dir or os.path.join(os.path.dirname(os.path.abspath(a.ledger)), "evidence")


def _clock_time(v):
    """시계 줄의 t → aware datetime(UTC). 숫자는 epoch 초, 문자열은 시간대가 있는 ISO-8601 — 그 밖은 None."""
    if type(v) in (int, float):
        try:   # NaN · 범위 밖 숫자는 예외 대신 None — 형식 위반 줄로 간다(F-429)
            return datetime.datetime.fromtimestamp(v, datetime.timezone.utc)
        except (OverflowError, ValueError, OSError):
            return None
    t = wfm._ts(v) if isinstance(v, str) else None
    return t if t is not None and t.tzinfo is not None else None


def read_endpoint_clock(path):
    """러너 끝점 시계(JSONL) → (관측 목록, 문제). 줄 = {t, path, size, mtime, sha256} — 형식: docs/ab-endpoint-clock.md.
    ⛔ 형식 위반 줄을 건너뛰고 나머지로 끝점을 정하지 않는다 — 위반이 있으면 문제로 남겨 run 이 미완주가 된다."""
    try:
        with open(path, encoding="utf-8") as fh:
            lines = fh.read().splitlines()
    except (OSError, TypeError, UnicodeDecodeError) as e:
        return [], [f"끝점 시계를 읽지 못했다 {path} ({type(e).__name__})"]
    rows, bad = [], []
    for i, ln in enumerate(lines, 1):
        if not ln.strip():
            continue
        try:
            o = json.loads(ln)
        except ValueError:
            o = None
        t = _clock_time(o.get("t")) if isinstance(o, dict) else None
        if not (t is not None and isinstance(o.get("path"), str) and os.path.isabs(o["path"]) and type(o.get("size")) is int
                and type(o.get("mtime")) in (int, float) and math.isfinite(o["mtime"]) and isinstance(o.get("sha256"), str)
                and re.fullmatch(r"[0-9a-f]{64}", o["sha256"])):
            bad.append(i)
            continue
        rows.append(dict(o, _t=t))
    probs = [f"끝점 시계 형식 위반 줄 {bad[:5]}{' …' if len(bad) > 5 else ''} ({path})"] if bad else []
    if not rows and not bad:
        probs.append(f"끝점 시계가 비었다 ({path})")
    return rows, probs


def apply_endpoint_clock(tp, rows):
    """러너 시계로 끝점을 정한다 → 문제 목록. 산출물마다 그 경로의 **마지막 관측**(t 최대)이 기록 시각이다 — transcript 파서가
    더 이른 쓰기를 봤어도 시계가 이긴다(파서는 명령 문자열만 본다).
    ⛔ 끝점 근거는 러너 관측 시각 t 다. mtime 은 교차 대조에만 쓴다(AC-12) — 시계에 적힌 mtime 과 파일 mtime 이 MTIME_TOL_S 를
       넘게 어긋나거나 sha256 이 다르면 마지막 관측 뒤 파일이 바뀐 것이라 미완주로 둔다. mtime_delta_s 는 (파일 − 시계 기록) mtime 이다."""
    probs, writes, deltas = [], [], []
    for x in tp["artifacts"]:
        mine = [r for r in rows if _same_path(r["path"], x["path"])]
        if not mine:
            probs.append(f"끝점 시계에 산출물 관측 없음 {x['path']}")
            continue
        last = max(mine, key=lambda r: r["_t"])
        writes.append(last["_t"])
        if x["mtime"] is not None:
            d = x["mtime"] - last["mtime"]
            deltas.append(d)
            if abs(d) > MTIME_TOL_S:
                probs.append(f"끝점 시계 mtime 불일치 {x['path']}: 시계 {last['mtime']} · 파일 {x['mtime']} "
                             f"(Δ={round(d, 3)}s · 허용 {MTIME_TOL_S}s) — 마지막 관측 뒤 파일이 바뀌었다")
        if x["sha256"] is not None and last["sha256"] != x["sha256"]:
            probs.append(f"끝점 시계의 마지막 관측과 산출물 내용이 다르다(sha256) {x['path']}")
    tp["end"] = max(writes) if writes and len(writes) == len(tp["artifacts"]) else None
    tp["mtime_delta_s"] = round(max(deltas, key=abs), 3) if deltas and len(deltas) == len(tp["artifacts"]) else None
    return probs


def _endpoint_clock_evidence(a, evdir, dry):
    """--endpoint-clock 파일 → (읽을 경로, 원본 경로, sha256). collect 는 증거 폴더에 내용 해시 이름으로 사본을 남기고 **사본을** 읽는다 —
    recollect · 원천 대조가 원본 시계의 변조 · 삭제와 무관하게 같은 끝점을 다시 만든다. dry(원천 대조)는 사본을 쓰지 않는다."""
    src = os.path.abspath(a.endpoint_clock)
    orig = getattr(a, "endpoint_clock_source", None) or src
    try:
        with open(src, "rb") as fh:
            data = fh.read()
    except OSError:
        return src, orig, None
    sha = hashlib.sha256(data).hexdigest()
    copy = os.path.join(evdir, f"endpoint-clock.{sha[:16]}.jsonl")
    if not dry and not _same_path(src, copy):
        os.makedirs(evdir, exist_ok=True)
        with open(copy, "wb") as fh:
            fh.write(data)
    return (src if dry else copy), orig, sha


PMSET_TS_RE = re.compile(r"^(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d [+-]\d{4})\s")
SLEEP_ENTRY_RE = re.compile(r"\sSleep\s+Entering Sleep\b")


def sleep_count(path, start, end):
    """`pmset -g log` 사본 → run 구간 [start, end] 의 수면 진입 수(F-326) — {count, source, sha256, note}.
    ⛔ 0 으로 읽지 않는다: 기록을 읽지 못함 · run 구간을 모름 · 기록의 첫 시각이 run 시작보다 늦음 · 마지막 시각(캡처 —
       `pmset -g log` 은 캡처 시각 줄로 끝난다)이 run 끝보다 이름(구간을 덮지 않는다) → count None.
    source 가 None 이면 러너가 기록을 넘기지 않은 run(미측정)이다. 판정은 judge(row_invalid)가 source 가 있는 행만 본다."""
    out = {"count": None, "source": os.path.abspath(path) if path else None, "sha256": None, "note": None}
    if not path:
        return dict(out, note="--sleep-log 없음 — 미측정")
    try:
        with open(path, "rb") as fh:
            data = fh.read()
    except OSError as e:
        return dict(out, note=f"읽지 못했다 ({type(e).__name__})")
    out["sha256"] = hashlib.sha256(data).hexdigest()
    if start is None or end is None or start.tzinfo is None or end.tzinfo is None:
        return dict(out, note="run 구간(시간대가 있는 시작 · 끝점)을 모른다")
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:              # 깨진 바이트를 대체 문자로 읽으면 그 줄의 수면 진입을 놓치고 0 을 확정한다(S14 2차 ISSUE-005)
        return dict(out, note="기록이 UTF-8 이 아니다 — 깨진 줄의 수면 진입을 셀 수 없다(미측정)")
    first, last, n = None, None, 0
    for ln in text.splitlines():
        m = PMSET_TS_RE.match(ln)
        if not m:
            continue
        t = datetime.datetime.strptime(m.group(1), "%Y-%m-%d %H:%M:%S %z")
        first = t if first is None else min(first, t)
        last = t if last is None else max(last, t)
        if SLEEP_ENTRY_RE.search(ln) and start <= t <= end:
            n += 1
    if first is None or first > start:
        return dict(out, note="기록이 run 시작을 덮지 않는다")
    if last < end:
        return dict(out, note="기록이 run 끝을 덮지 않는다(캡처가 run 끝보다 이르다)")
    return dict(out, count=n)


def launcher_audits(dirs, lo, hi, sessions=None):
    """런처(gpt_independent.sh) 호출 기록 → (배너 목록, 배너 있는 수, 그중 exit 0 수, 실패한 호출의 기록 경로, 창 안 호출의 기록). 다른 세션의 호출은 뺀다.
    ⛔ 실패는 배너와 무관하게 센다 — 시작 직후 exit 10~17 로 끝난 런처는 스트림 로그(배너)가 없어 배너 기준으로 세면 빠진다(F-356 SFH-5)."""
    rows = [r for r in launcher_records(dirs) if (lo is None or r["at"] >= lo) and (hi is None or r["at"] <= hi)
            and (sessions is None or r["session"] is None or r["session"] in sessions)]
    read = [r for r in rows if r["banner"]]
    return ([dict(r["banner"], explicit=True, launcher=True) for r in read], len(read), sum(r["ok"] for r in read),
            [r["path"] for r in rows if not r["ok"]], rows)


def launcher_unmeasured(calls, records):
    """대화 기록의 런처 호출 ↔ 호출 기록(launcher_records 의 행) → 미측정 호출 수 = 완료를 모르는 호출 + 자기 구간(호출 ~ 완료)에 시작해 끝난 같은 종류의 기록이
    없는 호출. 같은 세션이 부른 것이어야 한다. 종류와 세션을 적지 않던 옛 감사는 어느 호출과도 맞는다. 기록 하나는 한 번만 짝짓는다 —
    그래서 한 호출의 남는 기록이 다른 호출의 빠진 기록을 메우지 않는다. ⛔ 기록이 없는 런처를 '실행 0 · 실패 0' 으로 읽지 않는다."""
    at = lambda s: datetime.datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp()   # noqa: E731
    known = [x for x in calls if x.get("completed") and x.get("launch") and x.get("done")]
    left, lost = sorted(records, key=lambda r: r["begin"]), len(calls) - len(known)
    for x in sorted(known, key=lambda x: at(x["done"])):
        hit = next((r for r in left if at(x["launch"]) - 1 <= r["begin"] and r["at"] <= at(x["done"]) + 1   # 시작은 초 단위로 적는다
                    and (r["session"] is None or not x.get("session") or r["session"] == x["session"])
                    and (r["kind"] is None or (r["kind"] == x["kind"] if x.get("kind") else str(r["kind"]).endswith("independent-" + x["mode"])))), None)
        if hit is None:
            lost += 1
        else:
            left.remove(hit)
    return lost


# ── 보관 증거 (F-423) ──────────────────────────────────────────────────
# run 폴더(~/.fz/ab/<묶음>/<run>/)와 작업 폴더 ab/state 의 원천은 보존 기한이 지나면 사라진다. collect 는 계측기가 읽는 것만
# 증거 폴더의 run 사본 폴더(evidence/runs/<run_id>/)에 남긴다 — recollect · 원천 대조가 원래 자리 없이 같은 판정을 낸다.
#   상태 스냅샷 셋 · tasks 폴더  같은 파일명 사본 — 행의 collect_args · sources 가 사본을 가리킨다(return_file 과 같다)
#   gpt-home  gpt_home_sessions 가 읽는 sessions/**/*.jsonl 만(허용 목록) — 사본을 읽는다
#   plugin    루트를 복사하지 않는다 — 계측기가 읽는 실재 · plugin_info(HEAD · dirty · 트리 · 코드 해시)를 기록(plugin-record.json)
ARCHIVE_DENY_RE = re.compile(r"auth|token|credential|key", re.I)   # ⛔ 허용 목록 안이라도 이 이름은 복사하지 않는다(비밀값)
PLUGIN_RECORD = "plugin-record.json"


def _archive_dir(evdir, run_id):
    """run 사본 폴더 — 증거 폴더 아래 run_id 별. 경로에 못 쓰는 글자를 바꿨으면 원래 run_id 해시를 붙여 충돌을 막는다."""
    safe = re.sub(r"[^A-Za-z0-9._-]", "_", run_id)
    if safe != run_id:
        safe += "-" + hashlib.sha256(run_id.encode("utf-8")).hexdigest()[:8]
    return os.path.join(evdir, "runs", safe)


def _mirror_reset(dst, src):
    """사본 폴더를 비운다 — 같은 run_id 재측정이 앞 측정의 사본 파일(rollout · 작업 출력)을 읽지 않게 원천과 같은 모양으로 다시 만든다.
    ⛔ 원천이 있고 사본이 아닐 때만 부른다. 원천이 사본 폴더 안이면 지우지 않는다."""
    if not (os.path.realpath(src) + os.sep).startswith(os.path.realpath(dst) + os.sep):
        shutil.rmtree(dst, ignore_errors=True)


def _archive_sources(a, arch):
    """상태 스냅샷 셋 · tasks 폴더 → run 사본 폴더에 사본을 만들고 {CollectSpec 필드: 사본 경로} 를 낸다.
    ⛔ 원천이 없으면 넣지 않는다(원래 경로 · 판정 사유 그대로) · 원천이 곧 사본이면(recollect) 복사하지 않는다 — 사본을 지우거나 비우지 않는다."""
    out, used = {}, set()
    for k in ("state_pristine", "state_start", "state_end"):
        src = getattr(a, k, None)
        if not src or not os.path.isfile(src):
            continue
        name = os.path.basename(src)
        name = f"{k}.{name}" if name in used else name
        used.add(name)
        out[k] = os.path.join(arch, name)
        if not _same_path(src, out[k]):
            os.makedirs(arch, exist_ok=True)
            shutil.copy2(src, out[k])
    if a.tasks_dir:
        out["tasks_dir"] = []
        for i, d in enumerate(a.tasks_dir):
            dst = os.path.join(arch, "tasks", str(i))
            if os.path.isdir(d) and not _same_path(d, dst):
                _mirror_reset(dst, d)
                os.makedirs(dst, exist_ok=True)
                for f in sorted(os.listdir(d)):   # _resolved_output 은 폴더 바로 아래 같은 이름만 찾는다
                    fp = os.path.join(d, f)
                    if os.path.isfile(fp) and not os.path.islink(fp) and not ARCHIVE_DENY_RE.search(f):   # gpt-home 과 같은 규칙(리뷰)
                        shutil.copy2(fp, os.path.join(dst, f))
            out["tasks_dir"].append(dst if os.path.isdir(d) else d)
    return out


def _archive_gpt_home(src, dst):
    """격리 GPT 홈 → gpt_home_sessions 가 읽는 파일만 — sessions/**/*.jsonl 정규 파일 중 비밀 이름(ARCHIVE_DENY_RE)이 아닌 것.
    ⛔ 홈에는 인증 파일(auth.json) · 토큰이 든 설정(config.toml) · 상태 DB 가 있다 — 통째로 복사하지 않는다. 홈 폴더는 만든다
    (홈 있음 · 세션 0 = [] 과 홈 없음 = None 을 가른다)."""
    s = os.path.join(src, "sessions")
    _mirror_reset(dst, src)
    os.makedirs(dst, exist_ok=True)
    if not os.path.isdir(s):
        return
    os.makedirs(os.path.join(dst, "sessions"), exist_ok=True)
    for f in sorted(pathlib.Path(s).rglob("*.jsonl")):
        rel = str(f.relative_to(s))
        if f.is_symlink() or not f.is_file() or ARCHIVE_DENY_RE.search(rel):
            continue
        os.makedirs(os.path.dirname(os.path.join(dst, "sessions", rel)), exist_ok=True)
        shutil.copy2(f, os.path.join(dst, "sessions", rel))


def _plugin_record(path):
    """plugin-record.json → {roots: [str], info: plugin_info 판독 | None} — 없거나 모양이 틀리면 None. 없으면 열지 않는다."""
    if not os.path.isfile(path):
        return None
    try:
        rec = read_json(path)
    except (OSError, ValueError, TypeError):
        return None
    ok = (isinstance(rec, dict) and isinstance(rec.get("roots"), list) and all(isinstance(r, str) for r in rec["roots"])
          and isinstance(rec.get("info"), (dict, type(None))))
    return rec if ok else None


def source_scope(row):
    """원장 행의 원천 → {evidence_dir, archived[(종류, 경로, 있음)], original[(종류, 경로, 있음)]} (F-423).
    보관 사본(증거 폴더 안)과 원래 자리(transcript · Workflow 폴더 · run 폴더 — 보존 기한이 지나면 사라진다)를 가른다. 존재만 본다.
    플러그인 기록(plugin_record)이 있는 행은 플러그인 사본 루트를 원래 자리로 세지 않는다 — 루트가 사라지면 기록을 읽는다."""
    src, ca = row.get("sources") or {}, row.get("collect_args") or {}
    led = ca.get("ledger")
    evdir = ca.get("evidence_dir") or (os.path.join(os.path.dirname(os.path.abspath(led)), "evidence") if led else None)
    items = []
    for k in ("transcript", "state_pristine", "state_start", "state_end", "input_root", "input_json", "gpt_home", "plugin_record"):
        items.append((k, src.get(k)))
    for k in ("more_transcripts", "artifacts", "wf_dirs", "direct_dirs", "tasks_dirs") + (() if src.get("plugin_record") else ("plugin_roots",)):
        items += [(k, p) for p in src.get(k) or []]
    for k in ("endpoint_clock", "sleep_log"):
        items.append((k, (src.get(k) or {}).get("path")))
    for k in ("gpt_log", "gpt_log_dir"):
        items += [(k, p) for p in ca.get(k) or []]
    items += [("return_file", w.get("return_file")) for w in (row.get("wf") or {}).get("runs") or []]
    root = os.path.realpath(evdir) + os.sep if evdir else None
    arch, orig = [], []
    for name, p in items:
        if isinstance(p, str) and p:
            (arch if root and os.path.realpath(p).startswith(root) else orig).append((name, p, os.path.exists(p)))
    return {"evidence_dir": evdir, "archived": arch, "original": orig}


def source_scope_lines(row):
    """recollect 머리 줄 — 보관 사본 · 원래 자리(남은 종류) · 사라진 원천(F-423). 재구성 전에 무엇이 남았는지 먼저 보인다."""
    sc = source_scope(row)
    miss = [(n, p) for n, p, ok in sc["archived"] + sc["original"] if not ok]
    left = sorted({n for n, _, ok in sc["original"] if ok})
    lines = [f"  원천 {row.get('run_id')}: 보관 사본 {sum(ok for _, _, ok in sc['archived'])}/{len(sc['archived'])} · "
             f"원래 자리 {sum(ok for _, _, ok in sc['original'])}/{len(sc['original'])} {left}(보존 기한이 지나면 사라진다) · "
             f"사라짐 {len(miss)}"]
    lines += [f"    사라진 원천 {n}: {p}" for n, p in miss[:8]]
    return lines


def chain_problems(heads):
    """fz-chain 세션 목록(session_heads)의 계약 위반 — 하나라도 있으면 미완주다. 목록은 끝까지 간 세션 하나이거나, 단계마다 하나씩 인계로 이어진 셋이다."""
    why = []
    if len(heads) not in (1, len(CHAIN_SKILLS)):
        why.append(f"세션 {len(heads)}개 — 끝까지 간 하나이거나 단계마다 하나씩 {len(CHAIN_SKILLS)}개여야 한다")
    if heads[0]["resume"]:
        why.append(f"첫 세션이 {heads[0]['resume']} 를 이어받았다 — 앞 세션의 대화록이 목록에 없다")
    if heads[-1]["handoff"]:
        why.append(f"마지막 세션이 {heads[-1]['handoff']} 로 넘겼다 — 이어받은 대화록이 목록에 없거나 넘기지 말아야 할 세션이 넘겼다")
    starts = [h["start"] or "" for h in heads]
    if starts != sorted(starts):
        why.append("세션 목록이 시작 시각의 차례가 아니다")
    if len({h["cwd"] for h in heads}) > 1:
        why.append("세션의 작업 폴더가 서로 다르다")
    for n, (a, b, nxt) in enumerate(zip(heads, heads[1:], CHAIN_SKILLS[1:]), 2):
        if not a["handoff"] == b["resume"] == nxt:
            why.append(f"세션 {n}: 앞 세션의 인계 {a['handoff']} · 첫 발화 {b['resume']} — 둘 다 {nxt} 여야 한다")
        elif a["handoff_work_dir"] != b["resume_work_dir"]:
            why.append(f"세션 {n}: 앞 세션이 인계한 WORK_DIR 과 첫 발화의 WORK_DIR 이 다르다")
        elif b["handoff_work_dir"] not in (None, b["resume_work_dir"]):   # 이웃끼리 맞아도 가운데에서 폴더를 갈아타면 다른 작업이다
            why.append(f"세션 {n}: 이어받은 WORK_DIR 과 다음 세션에 넘긴 WORK_DIR 이 다르다")
    return why


def build_row(a, dry=False) -> dict:
    """원천 → 원장 행. dry=True 는 원천 대조용 재구성이다(증거 사본을 쓰지 않는다).
    - Important: 인자는 CollectSpec 필드로 읽는다 — 옛 행의 collect_args 를 그대로 Namespace 로 넘겨도 없는 필드는 기본값이다."""
    evdir = _evidence_dir(a)
    run_id = a.run_id or f"{a.workflow}:{a.arm}:{a.run}:{a.phase}"
    # F-423 — run 폴더 원천의 보관 사본(상태 스냅샷 · tasks). 원천을 읽은 뒤 행이 사본을 가리킨다(return_file 과 같다)
    arch = _archive_dir(evdir, run_id)
    archived = {} if dry else _archive_sources(a, arch)
    rec_path = os.path.join(arch, PLUGIN_RECORD)
    rec = _plugin_record(rec_path)
    # 기록이 있으면 collect 때 실재를 확인한 플러그인 루트는 사본이 사라져도 루트로 센다
    trs = [a.transcript, *(a.more_transcripts or [])]
    subs = [os.path.join(os.path.splitext(os.path.abspath(p))[0], "subagents") for p in trs]   # 세션마다의 직접 호출 기록 폴더
    # `context: fork` 스킬을 슬래시로 부르면 Lead 대화록에는 사람 발화만 남는다 — 스킬 본문 · 도구 호출 · 산출은 fork 기록에서 함께 읽고, lead 칸은 Lead 만 센다
    forks = fork_records(subs) if a.workflow in OUTPUT_SKILLS else []
    tp = parse_transcript(trs + forks, a.artifact or [], list(a.tasks_dir or []) + [evdir], known_roots=(rec or {}).get("roots") or ())
    if forks:
        tp["lead"] = parse_transcript(trs)["lead"]
    why = chain_problems(tp["sessions"]) if a.workflow == "fz-chain" else []
    clock = None
    if getattr(a, "endpoint_clock", None):
        # 러너 끝점 시계(F-335 ⑫) — 명령 문자열 파서(동결)가 모르는 쓰기도 러너가 본 시각으로 끝점을 정한다
        path, orig, sha = _endpoint_clock_evidence(a, evdir, dry)
        rows_, probs = read_endpoint_clock(path)
        parser_end, parser_delta = tp["end"], tp["mtime_delta_s"]
        if rows_ and not probs:
            probs = apply_endpoint_clock(tp, rows_)
        else:   # ⛔ 읽지 못한 · 형식 위반 시계로 파서 끝점에 물러서지 않는다(시계를 준 run 의 끝점 근거는 시계다)
            tp["end"], tp["mtime_delta_s"] = None, None
        why += probs
        clock = {"path": path, "original": orig, "sha256": sha, "observations": len(rows_),
                 "parser_end": iso(parser_end), "parser_mtime_delta_s": parser_delta}
    if tp["bad_lines"]:
        why.append(f"transcript 파싱 불가 줄 {tp['bad_lines']}")
    if tp["format_problems"]:
        why.append(f"transcript 형식 위반 {tp['format_problems']} — 빠지거나 형이 틀린 칸을 기본값으로 메우지 않는다")
    if not tp["start"]:
        why.append("첫 사람 발화 없음")
    wf_runs, walls = [], []
    for w in tp["workflows"]:
        if w["rejected"]:
            continue
        s = wf_summary(w["dir"])
        entry = {k: w[k] for k in ("run_id", "name", "launch", "done", "status", "lead_s", "return_mode",
                                   "metrics", "stage2_ran", "stage2_skipped", "merge_skipped", "return_source", "agent_count")}
        entry["summary"] = s
        if w["return_source"] == "output-file":
            # ⛔ /tmp 의 하네스 산출은 지워질 수 있다 — 같은 파일명으로 사본을 남겨 재구성 대조가 찾게 한다
            entry["return_file"] = os.path.join(evdir, os.path.basename(w["output_file"]))
            if not dry and not _same_path(w["output_file"], entry["return_file"]):
                os.makedirs(evdir, exist_ok=True)
                shutil.copyfile(w["output_file"], entry["return_file"])
        wf_runs.append(entry)
        if w["status"] != "completed":
            why.append(f"{w['run_id']}: 완료 알림 없음·상태 {w['status']}")
        if s is None:
            why.append(f"{w['run_id']}: Workflow 폴더 없음 ({w['dir']})")
            walls.append({"run_id": w["run_id"], "wf_s": None, "lead_s": w["lead_s"], "delta_pct": None})
            continue
        if s["bad_lines"] or s["errors"]:
            why.append(f"{w['run_id']}: 폴더 오류 {s['errors'][:2]}")
        if s["journal_empty_results"]:
            why.append(f"{w['run_id']}: 빈·오류 결과 {s['journal_empty_results']}건")
        script = w["name"]   # 워크플로 스크립트 이름 — 완주 오라클의 열쇠(스킬 이름 a.workflow 는 표시만)
        lost = [x for x in required_stages(script, w["stage2_ran"], w["tier"], w["merge_skipped"]) if x not in s["stages"]]
        if lost or script not in STAGES_BY_SCRIPT:
            why.append(f"{w['run_id']}: 필수 stage 누락 {lost or f'(필수 stage 표 없음 — 워크플로 스크립트 {script!r})'}")
        exp_sc = expected_stages_completed(script, w["stage2_ran"], w["tier"])
        got_sc = (w["metrics"] or {}).get("stagesCompleted")
        if w["metrics"] is not None and (exp_sc is None or got_sc != exp_sc):
            why.append(f"{w['run_id']}: stagesCompleted={got_sc} ≠ 기대 {exp_sc} (tier={w['tier']} stage2={w['stage2_ran']})")
        mt = w["metrics"]
        if w.get("return_conflict"):
            why.append(f"{w['run_id']}: 알림의 반환과 하네스 래퍼의 반환이 다르다(metrics·mode)")
        if mt is not None:
            # 주 오라클 — 스크립트 자기 계수 · 하네스 계수 · 폴더 계수가 모두 같아야 한다
            entry["oracle"] = "return-metrics" + ("+harness" if w["agent_count"] is not None else "")
            if w["return_mode"] != "workflow":
                why.append(f"{w['run_id']}: 반환 mode={w['return_mode']}")
            miss = [k for k in ("agentCalls", "nullCount", "fallbackCount") if not isinstance(mt.get(k), int)]
            if miss:
                why.append(f"{w['run_id']}: 반환 metrics 필드 누락 {miss} — 0 으로 읽지 않는다")
            elif mt["nullCount"] > 0 or mt["fallbackCount"] > 0:
                why.append(f"{w['run_id']}: nullCount={mt['nullCount']} fallbackCount={mt['fallbackCount']}")
            exp = mt.get("agentCalls")
            if not (s["n_agents"] == s["journal_results"] == s["journal_started"] == exp) or \
                    (w["agent_count"] is not None and w["agent_count"] != exp):
                why.append(f"{w['run_id']}: agents={s['n_agents']} started={s['journal_started']} "
                           f"results={s['journal_results']} agentCalls={exp} harness={w['agent_count']} — 완주 오라클 불일치")
            elif not s["journal_ids_match"]:
                why.append(f"{w['run_id']}: started · result · 로그의 agentId 가 일대일이 아니다 — 중복 result 가 누락을 메울 수 있다")
        else:
            # 대체 오라클 — 반환을 못 읽었다(알림 잘림 + output-file 소실). 시작=결과=폴더 + 필수 stage(위)
            entry["oracle"] = "journal+stages"
            if script == "peer-review":
                why.append(f"{w['run_id']}: 반환 없이는 실행 모드(tier·Stage 2)를 확인할 수 없다 — peer-review 는 대체 오라클 불가")
            if not (s["journal_started"] == s["journal_results"] == s["n_agents"]) or not s["n_agents"] or not s["journal_ids_match"]:
                why.append(f"{w['run_id']}: 반환 없음 · started={s['journal_started']} results={s['journal_results']} "
                           f"agents={s['n_agents']} — 대체 오라클 불충족")
        wf_s, lead_s = s["wall_s"], w["lead_s"]
        delta = round(abs(wf_s - lead_s) / max(wf_s, lead_s) * 100, 2) if wf_s and lead_s else None
        walls.append({"run_id": w["run_id"], "wf_s": wf_s, "lead_s": lead_s, "delta_pct": delta})
    drecs = direct_records(tp, subs)
    dcalls = direct_summary(a.workflow, tp, subs, drecs, review_launches(tp, a.gpt_log_dir))
    dlost = any(began and not c["models"] for c, (_, _, began) in zip(dcalls["calls"], drecs))   # 돌았는데 기록이 없는 직접 호출
    # 비용 자에 넘길 워커 폴더 — 바로 아래에 기록이 있을 때만(Workflow 폴더만 든 subagents 는 워커 폴더가 아니다). ⛔ 기록이 없는 호출이 섞였으면
    #   넘기지 않는다 — 있는 몫만 더한 값이 priced=true 로 남지 않게 direct_subagents_unmeasured 로 둔다
    ddirs = [s for s in subs if any(pathlib.Path(s).glob("agent-*.jsonl"))] if not dlost else []
    eye = dcalls["eye"]
    seen = bool(eye and not eye["missing"])   # 만들지 않은 쪽이 단계마다 한 번 끝까지 봤다
    if a.workflow in OUTPUT_SKILLS:
        dcalls["fork"] = dict(zip(("models", "efforts"), _model_counts([wfm.read_agent(p) for p in forks]))) if forks else None
        if a.workflow not in tp["skills"] and not re.match(rf"/(?:fz:)?{a.workflow}(?!\S)", tp["prompt"] or ""):
            why.append(f"{a.workflow} 를 부른 흔적 없음 — 읽은 스킬 {tp['skills']} · 첫 발화가 그 명령이 아니다")
        if not forks and not tp["lead"]["messages"]:
            why.append(f"Lead 대화록에 응답이 없는데 fork 기록도 없다 — {subs[0]} 이 함께 있어야 한다")
        if forks and not ddirs:
            why.append("fork 가 부른 하위 에이전트의 기록이 빠졌다 — 토큰 합에 fork 를 넣지 못한다(미측정)")
    elif not wf_runs and eye is None:
        why.append("Workflow 미기동")
    elif not wf_runs and not seen:
        why += [f"만들지 않은 눈의 기록 없음 — 성공한 GPT 검증 호출도, 오류 없이 끝난 {EYE_AGENTS[sk]} 직접 호출도 없다" for sk in eye["missing"]]
    elif not wf_runs and eye["unread"]:
        why.append(f"눈의 기록을 읽지 못했다 {eye['unread']}건(subagents 파일 없음 · 형식 위반)")
    if a.workflow == "fz-commit":
        # 산출이 파일이 아니라 커밋이다 — 끝점은 성공한 마지막 git commit 호출이 끝난 시각(하나라도 끝을 모르면 미측정)
        tp["end"] = None if None in tp["commits"] else max(tp["commits"], default=None)
        if not tp["end"]:
            why.append("커밋 기록 이벤트 없음 — 성공한 git commit 호출을 찾지 못했거나 백그라운드 커밋의 완료를 확인하지 못했다")
    elif not a.artifact:
        why.append("--artifact 없음")
    elif not tp["end"]:
        why.append("최종 산출물 기록 이벤트 없음")
    for x in tp["artifacts"]:
        if x["sha256"] is None:
            why.append(f"산출물 없음 {x['path']}")
        elif x["blank"]:
            why.append(f"빈 산출물(공백뿐) {x['path']}")
    roots = tp["roots"]
    plugin = plugin_info(roots[0] if len(roots) == 1 else None)
    if len(roots) == 1 and not os.path.isdir(roots[0]) and rec and (rec.get("info") or {}).get("root") == roots[0]:
        plugin = dict(rec["info"])   # F-423 — 플러그인 사본이 사라졌다. collect 때 잰 판독값(HEAD · dirty · 트리 · 코드 해시)을 쓴다
    elif not dry and roots and all(os.path.isdir(r) for r in roots):
        # 루트를 실제로 읽은 판독만 기록한다(기록에서 온 루트로 기록을 덮지 않는다)
        os.makedirs(arch, exist_ok=True)
        with open(rec_path, "w", encoding="utf-8") as fh:
            json.dump({"roots": roots, "info": dict(plugin) if len(roots) == 1 else None}, fh, ensure_ascii=False, indent=1,
                      sort_keys=True)
    plugin["roots"] = roots
    if len(roots) != 1:
        why.append(f"플러그인 경로 {len(roots)}개(1개여야 한다): {roots}")
    try:
        inp = read_json(a.input_json) if a.input_json and os.path.isfile(a.input_json) else None
    except (OSError, ValueError):
        inp = None
    if inp is not None and not input_record_ok(inp):
        # ⛔ `input` 이 쓴 자기 해시와 다르다 — 칸이 빠졌거나 형이 바뀐 기록을 기본값으로 읽지 않는다(해시 없는 옛 기록도 같다)
        why.append(f"입력 기록 형식 · 자기 해시 불일치 {a.input_json}")
        inp = None
    if inp is None:
        # ⛔ 증거 부재 = 위반 — run 전 입력 신원(clean·트리 해시·플러그인)이 없으면 입력을 증명하지 못한다
        why.append(f"입력 기록 없음 {a.input_json}")
    root = os.path.realpath((inp or {}).get("root") or a.input_root) if ((inp or {}).get("root") or a.input_root) else None
    commits = (inp or {}).get("commits") if inp else input_commits(a.input_root)
    if inp:
        if inp.get("fixture") != a.fixture:
            why.append(f"입력 기록의 fixture {inp.get('fixture')} ≠ {a.fixture}")
        if a.workflow == "fz-commit":
            if inp.get("clean") is not False:
                why.append("입력 저장소에 미커밋 변경이 없었다 — fz-commit 이 커밋할 입력이 없다")
        elif inp.get("clean") is not True:
            why.append("입력 저장소가 run 전에 깨끗하지 않았다(미커밋·미추적 파일)")
        if not inp.get("tree_hash"):
            why.append("입력 트리 해시 없음 — 입력 신원을 증명하지 못한다")
    commit = commit_info(root, (inp or {}).get("head")) if a.workflow == "fz-commit" else None
    if commit and not (commit["tree"] and commit["new"]):
        why.append(f"새 커밋 없음 — run 전 HEAD 뒤의 커밋 {commit['new']}(None 은 입력 기록의 head 나 저장소를 읽지 못한 것이다)")
    if root and tp["cwd"] and not (os.path.realpath(tp["cwd"]) + os.sep).startswith(root + os.sep):
        why.append(f"Lead 작업 폴더 {tp['cwd']} 가 입력 저장소 {root} 밖이다")
    pstart = (inp or {}).get("plugin")
    if not pstart:
        why.append("run 전 플러그인 신원 없음(input --plugin-root) — 실행 중 코드 변경을 판정하지 못한다")
    elif not pstart.get("source_tree_hash"):
        why.append("플러그인 원본 해시 없음(input --plugin-source) — 사본의 원본을 증명하지 못한다")
    if not a.state_end or not os.path.isfile(a.state_end):
        why.append("종료 스냅샷 없음 — run 중 상태 변화 기록이 없다")
    if pstart:
        # run 전에 잰 신원을 쓴다. 이 run 이 사본에 쓴 흔적(experiment-log 등)은 changed_during_run 으로만 남긴다
        if len(roots) == 1 and not _same_path(pstart.get("root"), roots[0]):
            why.append(f"transcript 의 플러그인 경로 {roots[0]} ≠ run 전 기록 {pstart.get('root')}")
        plugin = dict(pstart, roots=roots, changed_during_run=plugin.get("tree_hash") != pstart.get("tree_hash"),
                      code_changed_during_run=plugin.get("code_hash") != pstart.get("code_hash"))
        if plugin["code_changed_during_run"]:
            why.append("실행 중 플러그인 코드가 바뀌었다(허용 출력 " + ",".join(ALLOWED_PLUGIN_WRITES) + " 제외) — 측정 대상이 바뀐 run")
    else:
        plugin["at"] = "collect"
    gpt_logs = list(a.gpt_log or []) + [p for g in tp["gpt"] for p in [g.get("log") or (g["out"] + ".stream.log" if g["out"] else None)]
                                        if p and os.path.isfile(p)]
    # `--out "$W/…"` 처럼 변수로 쓴 호출은 경로를 풀 수 없다 — 지정 폴더에서 run 구간에 쓰인 로그를 찾는다
    lo = tp["start"].timestamp() - 5 if tp["start"] else None
    hi = tp["end"].timestamp() + 60 if tp["end"] else None
    for d in a.gpt_log_dir or []:
        for p in sorted(pathlib.Path(d).rglob("*.stream.log")):
            mt = p.stat().st_mtime
            if (lo is None or mt >= lo) and (hi is None or mt <= hi):
                gpt_logs.append(str(p))
    # ⛔ 호출마다 **자기** 배너를 1:1 로 붙인다 — 폴더의 로그 수만 세면 다른 run 의 로그가 빈자리를 채운다
    logs = []
    for pth in dict.fromkeys(gpt_logs):
        b = parse_gpt_log(pth)
        try:
            mt = os.path.getmtime(pth)
        except OSError:
            mt = None
        if b and b["model"] and b["effort"]:
            logs.append((pth, mt, b))
    used, banners, unlinked = set(), [], 0
    for g in tp["gpt"]:
        if not g["ok"]:
            continue
        direct = g.get("log") or (g["out"] + ".stream.log" if g["out"] and "$" not in g["out"] else None)
        in_win = lambda x: x[1] is not None and g["t0"] is not None and g["t1"] is not None and g["t0"] - 2 <= x[1] <= g["t1"] + 30
        # ⛔ 직접 경로도 시간창 안이어야 한다(같은 경로에 남은 이전 run 로그) · 변수 경로는 후보가 **하나**일 때만
        cand = [x for x in logs if x[0] not in used and in_win(x) and (x[0] == direct if direct else True)]
        if len(cand) != 1:
            unlinked += 1
            continue
        used.add(cand[0][0])
        banners.append(dict(cand[0][2], explicit=g.get("explicit_effort", False)))
    # ② 런처(gpt_independent.sh) — 격리 폴더에서 돌아 arm 홈에 rollout 이 없다. 호출 줄의 배너로 model · effort 를 본다.
    #    effort 는 런처가 정한다(명시) — F-333 의 환경 기본값 비교에 넣지 않는다
    lb, launched, launched_ok, launcher_failed, launcher_rows = launcher_audits(a.gpt_log_dir, lo, hi, tp["session_ids"])
    banners += lb
    # ③ arm 별 GPT 홈 rollout 과 대조 — 명령과 연결되지 않은 세션(nohup 으로 떼어 띄운 호출)은 model · 버전만 비교에 넣고 수를 남긴다
    run_dir = os.path.dirname(os.path.realpath(a.input_json)) if a.input_json else None
    home, arch_home = (os.path.join(run_dir, "gpt-home") if run_dir else None), os.path.join(arch, "gpt-home")
    if not dry and home and os.path.isdir(home) and not _same_path(home, arch_home):
        _archive_gpt_home(home, arch_home)
    if os.path.isdir(arch_home):
        home = arch_home   # F-423 — 허용 목록 사본을 읽는다(collect 도) — 원본을 읽으면 사본에서 뺀 파일만큼 재생이 갈린다
    sessions = gpt_home_sessions(home) if home else None
    bad_home = [x["file"] for x in sessions or [] if x.get("bad_lines")]
    if bad_home:
        why.append(f"GPT 홈 rollout 파싱 불가 줄 {bad_home[:3]} — 그 세션의 모델 · 버전을 모른다(0 건으로 빼지 않는다)")
        sessions = [x for x in sessions if not x.get("bad_lines")]
    linked = {b.get("session") for b in banners if b.get("session")}
    invisible = [x for x in (sessions or []) if x["session"] not in linked]
    gw = [g["wall_s"] for g in tp["gpt"] if g["wall_s"] is not None]
    wsum = [s for s in (r["summary"] for r in wf_runs) if s]
    stages_completed = [(r["metrics"] or {}).get("stagesCompleted") for r in wf_runs]
    # fork 팔만 첫 발화의 꼴이 달라 원문 해시로는 두 팔의 같은 요청이 갈린다
    prompt_sha = sha_text(tp["prompt"]) if a.workflow in OUTPUT_SKILLS and tp["prompt"] else tp["prompt_sha"]
    row = {
        "type": "run", "schema": SCHEMA, "run_id": run_id,
        "workflow": a.workflow, "arm": a.arm, "run": a.run, "order": a.order, "phase": a.phase,
        "release": a.release, "fixture": a.fixture,
        "lead": tp["lead"], "plugin": plugin, "injected": tp["injected"], "instrument_sha": instrument_sha(),
        "input": {"hash": input_hash(a.fixture, commits, prompt_sha, (inp or {}).get("tree_hash")),
                  "fixture": a.fixture, "root": root, "commits": commits, "prompt_sha": prompt_sha,
                  "tree_hash": (inp or {}).get("tree_hash")},
        "wall": {"total_s": secs(tp["start"], tp["end"]), "start": iso(tp["start"]), "end": iso(tp["end"]),
                 "mtime_delta_s": tp["mtime_delta_s"], "workflows": walls, "gpt_s": round(sum(gw), 3) if gw else None},
        "artifacts": [{"path": x["path"], "sha256": x["sha256"], "bytes": x["bytes"]} for x in tp["artifacts"]],
        "wf": {"runs": wf_runs, "agents": sum(s["n_agents"] for s in wsum),
               "out_tok": sum(s["out_tok"] for s in wsum) if wsum else None,
               "turns": sum(s["turns"] for s in wsum) if wsum else None,
               "so_retries": sum(s["so_retries"] for s in wsum) if wsum else None,
               "so_errors": sum(s["so_errors"] for s in wsum) if wsum else None,
               "advisor": sum(s["advisor"] for s in wsum),
               "models": dict(sum((collections.Counter(s["models"]) for s in wsum), collections.Counter())),
               "efforts": dict(sum((collections.Counter(s["efforts"]) for s in wsum), collections.Counter())),
               "stages": sorted({st for s in wsum for st in s["stages"]}),
               "stage2_ran": next((r["stage2_ran"] for r in wf_runs if r["stage2_ran"] is not None),
                                  any(st.startswith("R2-") for s in wsum for st in s["stages"]) if wsum else None),
               "stages_completed": (min(stages_completed) if stages_completed and None not in stages_completed else None),
               "rejections": sum(1 for w in tp["workflows"] if w["rejected"])},
        # 워크플로가 없는 행에서만 judge 가 워커 칸을 여기서 읽는다(eye · 합). 워크플로가 있으면 눈은 wf 의 워커다
        "direct": dict(dcalls, eye=None if wf_runs else eye),
        "gpt": {"calls": len(tp["gpt"]), "ok": sum(1 for g in tp["gpt"] if g["ok"]),
                "failed": sum(1 for g in tp["gpt"] if not g["ok"]), "banners": len(banners), "unlinked": unlinked,
                "models": sorted({b["model"] for b in banners} | {x["model"] for x in invisible}),
                "efforts": sorted({b["effort"] for b in banners}),
                "efforts_default": sorted({b["effort"] for b in banners if not b.get("explicit")}),
                "versions": sorted({b["version"] for b in banners if b["version"]} | {x["version"] for x in invisible if x["version"]}),
                "logs": sorted(set(gpt_logs)), "launcher": launched, "launcher_ok": launched_ok,
                "launcher_failed": len(launcher_failed),
                "launcher_unmeasured": launcher_unmeasured(tp.get("launcher") or [], launcher_rows),
                "real_home_skill_refs": sum(1 for g in tp["gpt"] if g.get("real_home_skill")),
                "sessions": None if sessions is None else len(sessions), "invisible": len(invisible)},
        "state": state_info(a.state_pristine, a.state_start, a.state_end, root),
        "sources": {"transcript": os.path.abspath(a.transcript), "more_transcripts": [os.path.abspath(p) for p in trs[1:]],
                    "artifacts": [os.path.abspath(x) for x in a.artifact or []],
                    "wf_dirs": [w["dir"] for w in tp["workflows"] if not w["rejected"]], "direct_dirs": ddirs,
                    "state_pristine": a.state_pristine, "state_start": a.state_start, "state_end": a.state_end,
                    "input_root": a.input_root, "input_json": a.input_json, "tasks_dirs": list(a.tasks_dir or []),
                    # 재구성은 run 별 플러그인 사본(roots 는 실재 경로만 · plugin_info 해시) 또는 그 기록(sources.plugin_record —
                    #   사본이 사라지면 기록을 읽는다, F-423)이 있어야 한다 — 원천으로 적는다(F-335 ⑨)
                    "plugin_roots": roots or ([pstart["root"]] if (pstart or {}).get("root") else [])},
        "collect_args": dict({k: getattr(a, k, v) for k, v in COLLECT_SPEC}, spec=COLLECT_SPEC_VERSION),
    }
    if commit:
        row["commit"] = commit
    # F-423 — 보관 사본을 가리킨다: recollect · 원천 대조(collect_args)와 원천 범위(sources)가 원래 자리 대신 사본을 읽는다
    row["collect_args"].update(archived)
    row["sources"].update({("tasks_dirs" if k == "tasks_dir" else k): v for k, v in archived.items()})
    if os.path.isfile(rec_path):
        row["sources"]["plugin_record"] = rec_path
    if sessions is not None:
        row["sources"]["gpt_home"] = home
    if clock is not None:
        # 시계는 사본으로 저장한다 — recollect 가 원본 대신 사본을 읽는다(CollectSpec 필드 endpoint_clock · endpoint_clock_source)
        row["collect_args"].update(endpoint_clock=clock["path"], endpoint_clock_source=clock["original"])
        row["sources"]["endpoint_clock"] = {k: clock[k] for k in ("path", "original", "sha256")}
        row["wall"]["clock"] = {k: clock[k] for k in ("observations", "parser_end", "parser_mtime_delta_s")}
    row["merge"] = tp.get("merge")
    # 수면(F-326) — 러너가 넘긴 `pmset -g log` 사본으로 run 구간 수면 진입을 센다. 사본은 증거 폴더에 남겨 recollect 가 같은 값을 낸다
    sl = sleep_count(getattr(a, "sleep_log", None), tp["start"], tp["end"])
    if sl["sha256"] and not dry:
        copy = os.path.join(evdir, f"sleep-log.{sl['sha256'][:16]}.txt")
        if not _same_path(sl["source"], copy):
            os.makedirs(evdir, exist_ok=True)
            shutil.copyfile(sl["source"], copy)
        row["collect_args"]["sleep_log"] = copy
        row["sources"]["sleep_log"] = {"path": copy, "original": sl["source"], "sha256": sl["sha256"]}
        sl = dict(sl, source=copy)
    row["sleep"] = sl
    row["external_mcp"] = external_mcp_merge(tp.get("external_mcp_calls"), wf_runs, [(c["agent_id"] or c["type"], rec) for c, rec, began in drecs if began])   # F-325 — Lead + 워커 · 판정은 judge(row_invalid)
    # 토큰 · 비용(Lead + 거부되지 않은 Workflow 폴더의 워커 + 직접 부른 하위 에이전트 · 응답당 한 번). ⛔ complete · row_invalid 는 읽지 않는다 — judge
    #   --metric tokens 만 읽는다(--metric 없는 judge 의 판정 · 출력은 그대로). 원천 대조는 ab_ledger_judge.TOKEN_VERIFY_FIELDS 가 --metric tokens 판정에서만 다시 잰다.
    #   ⛔ F-335 ⑤ 의 예외 — agent-*.jsonl 을 wf_summary(fz_wf_metrics) 판독과 따로 한 번 더 읽는다. 그 판독은 응답별 usage · model 을
    #   내지 않아 단가 · TTL 분할을 매길 수 없다
    try:
        row["tokens"] = token_usage(trs, [w["dir"] for w in tp["workflows"] if not w["rejected"]] + ddirs, dlost)
    except Exception as e:  # noqa: BLE001 — 토큰 자 결함이 품질 판정이 읽는 행 전체를 무효로 만들지 않게 — priced=false 사유로 남긴다
        row["tokens"] = {"priced": False, "unpriced_reasons": [f"instrument_error:{type(e).__name__}"]}
    # S26 — GPT 독립 플랜 wall 이 Workflow wall 을 넘으면 임계 경로가 GPT 로 바뀐 것이다(계획 S26: 기록형 판정)
    lp = [x["wall_s"] for x in tp.get("launcher") or [] if x["mode"] == "plan" and x["wall_s"] is not None]
    ws = [w["lead_s"] for w in tp.get("workflows") or [] if w.get("lead_s") is not None and not w.get("rejected")]
    row["critical"] = {"gpt_plan_s": round(max(lp), 1) if lp else None, "wf_s": round(max(ws), 1) if ws else None,
                       "launchers": tp.get("launcher") or [],
                       "path": None if not (lp and ws) else ("gpt" if max(lp) > max(ws) else "workflow")}
    row["lead"]["queued_followups"] = tp.get("queued_followups", 0)
    if a.workflow == "fz-chain":
        row["lead"]["sessions"] = [{k: v for k, v in h.items() if not k.endswith("_work_dir")} for h in tp["sessions"]]
    if tp.get("queued_followups"):
        why.append(f"후속 턴이 모델 작업 중에 끼어들었다 {tp['queued_followups']}회(queued_command) — 표준 후속 턴 계약 위반")
    phase2 = True if a.workflow != "fz-plan" or seen else tp.get("plan_phase2")   # GPT 를 못 쓰는 세션은 새 Claude 눈이 Phase 2 를 맡는다
    if phase2 is None:
        why.append("plan Phase 2 GPT 검증 판정 불가(호출 글자가 있는 명령을 읽지 못했다) — 미측정")
    elif not phase2:
        why.append("plan Phase 2 GPT 검증 흔적 없음(verify · resume 교차 미실행) — 절차 미완주")
    row["complete"] = {"ok": not why, "why": why}
    return row


import contextlib   # noqa: E402 — 원장 쓰기 잠금에만 쓴다


@contextlib.contextmanager
def _ledger_lock(ledger):
    """원장 쓰기 잠금 — `원장.lock` 에 배타 flock. ⛔ append_many 는 읽고 바꿔 끼우므로, 잠그지 않으면 그 사이 다른 프로세스의
    append 행이 사라진다(v4.40.0 validate 2차). 모든 쓰기 경로가 이 잠금을 거친다.
    ⛔ POSIX 전용(`fcntl`) — 이 원장은 macOS·Linux 에서만 쓴다. import 를 여기 두어 쓰기가 아닌 판정·수집은 다른 환경에서도 싣는다."""
    import fcntl
    os.makedirs(os.path.dirname(os.path.abspath(ledger)), exist_ok=True)
    with open(ledger + ".lock", "a") as lk:
        fcntl.flock(lk, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(lk, fcntl.LOCK_UN)


def append(ledger, rec):
    line = json.dumps(rec, ensure_ascii=False, sort_keys=True) + "\n"   # 잠그기 전에 직렬화한다 — 실패가 잠금 안에서 나지 않게
    with _ledger_lock(ledger), open(ledger, "a", encoding="utf-8") as fh:
        fh.write(line)


def append_many(ledger, recs):
    """여러 행을 한 번에 덧붙인다 — 기존 내용 + 새 행을 임시 파일에 쓰고 원자적으로 바꾼다(중간 실패로 일부만 남지 않게).
    ⛔ 읽기부터 바꿔 끼우기까지 `_ledger_lock` 안에서 한다 — 다른 쓰기(append)가 그 사이에 끼면 그 행을 잃는다."""
    d = os.path.dirname(os.path.abspath(ledger))
    body = "".join(json.dumps(r, ensure_ascii=False, sort_keys=True) + "\n" for r in recs).encode("utf-8")   # 직렬화 실패는 원장을 건드리기 전에
    with _ledger_lock(ledger):
        old = b""
        if os.path.exists(ledger):
            with open(ledger, "rb") as fh:
                old = fh.read()
        if old and not old.endswith(b"\n"):
            old += b"\n"
        fd, tmp = tempfile.mkstemp(dir=d, prefix=".ledger-", suffix=".tmp")
        try:
            with os.fdopen(fd, "wb") as fh:
                fh.write(old + body)
                fh.flush()
                os.fsync(fh.fileno())
            os.replace(tmp, ledger)
        except BaseException:
            try:
                os.unlink(tmp)
            except OSError:
                pass
            raise


def row_origin(r):
    """run 행의 출처 — collect · recollect, origin 이 없는 옛 행은 legacy(recollect 흔적 recollected_from 이 있으면 legacy-recollect)."""
    return r.get("origin") or ("legacy-recollect" if "recollected_from" in r else "legacy")


def append_collect(ledger, rec):
    """collect 행을 덧붙인다 → 기록한 행(F-335 ⑦). 출처 origin=collect 와 같은 run_id 의 측정 순번 measure_seq 를 싣는다.
    측정 = collect 행 · 옛 collect 행(legacy). recollect 는 같은 측정을 다시 만든 것이라 세지 않는다.
    - Important: 순번은 원장 잠금 **안에서** 센다 — 밖에서 세면 동시 collect 가 같은 번호를 받는다.
    - Note: 같은 run_id 의 두 번째 collect 를 거부하지 않는다(밖의 러너가 재시도에 collect 를 다시 부를 수 있다). load() 는
      지금처럼 마지막 행을 쓰고, 재측정 여부는 `show --history` 로 본다."""
    json.dumps(rec, ensure_ascii=False, sort_keys=True)   # 직렬화 실패는 원장을 건드리기 전에
    with _ledger_lock(ledger):
        prior = iter_jsonl(ledger)[0] if os.path.exists(ledger) else []
        n = sum(1 for r in prior if r.get("type") == "run" and r.get("run_id") == rec["run_id"]
                and row_origin(r) in ("collect", "legacy"))
        rec = dict(rec, origin="collect", measure_seq=n + 1)
        line = json.dumps(rec, ensure_ascii=False, sort_keys=True) + "\n"
        with open(ledger, "a", encoding="utf-8") as fh:
            fh.write(line)
    return rec


def load(ledger):
    """→ (run 행, score 행) — run_id 마다 마지막 행."""
    runs, scores = {}, {}
    evs, bad = iter_jsonl(ledger)
    if bad:
        raise ValueError(f"원장 파싱 불가 줄 {bad}")
    for r in evs:
        if r.get("type") == "run":
            runs[r["run_id"]] = r
        elif r.get("type") == "score":
            scores[r["run_id"]] = r
    return runs, scores
