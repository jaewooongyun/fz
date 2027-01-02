# lint:no-root-anchor — 플러그인 루트를 참조하지 않는다. 형제 모듈 import 와 계측기 해시에 이 파일의 디렉토리만 쓴다.
"""ab_ledger_selftest_r3.py — ab_ledger_selftest.self_test 가 싣는 round 3 S14 사례(파일 1500줄 상한 때문에 나눴다).

⛔ 계측기 지문(INSTRUMENTS) 밖이다 — self_test 를 정의하지 않고 register(reg, base) 로 사례만 등록한다
   (self_test 정의 파일은 하나뿐이어야 한다 · structure-d selftest-outside-fingerprint).
"""
from __future__ import annotations

import datetime
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

import fz_wf_metrics as wfm
from ab_ledger_base import CORPUS_GUARD_EXTRA, DEFAULT_EFFORT, DEFAULT_MODEL, FAIL, INSTRUMENTS, PASS, UNRUN, instrument_sha, sha_text
from ab_ledger_collect import external_mcp_merge, launcher_unmeasured, sleep_count, wf_summary
from ab_ledger_gpt import RULE_FIXTURES, agents_record, judge_gpt
from ab_ledger_judge import VERIFY_FIELDS, crit_sc7, freeze_corpus, judge_tokens, row_invalid, verify_sources
from ab_ledger_transcript import mcp_summary, parse_transcript, token_usage
from ab_ledger_selftest import _judge, _mk, _write_lines


def _repo_files(root):
    """root 아래 파일을 {파일 이름: {저장소 상대 경로}} 로 모은다 — 점 폴더 · __pycache__ · tests 폴더 아래는 뺀다.

    - Important: 빼는 폴더는 root 에서 본 상대 경로의 성분으로 가린다 — 절대 경로로 가리면 루트가 점 폴더
      (설치 위치 `.claude/plugins/cache/…`) · tests · __pycache__ 아래에 있을 때 모든 폴더가 빠져 목록이 빈다.
    """
    files = {}
    for dp, _dirs, fs in os.walk(root):
        rel = os.path.relpath(dp, root)
        if rel != "." and any(c.startswith(".") or "__pycache__" in c or c == "tests" for c in rel.split(os.sep)):
            continue
        for f in fs:
            files.setdefault(f, set()).add(os.path.relpath(os.path.join(dp, f), root))
    return files


def register(reg, base):
    # ── round 3 S14 — 계측기 신원 · 코퍼스 동결 · 외부 MCP 워커 · 수면 증거 · 규칙 fixture 감사 ─────────────
    here = os.path.dirname(os.path.abspath(__file__))
    cli = lambda *a: subprocess.run([sys.executable, os.path.join(here, "ab_ledger.py"), *a], capture_output=True, text=True, timeout=120)

    @reg
    def prompt_sha_raw_human_only():
        # F-838 · F-847 — 프롬프트 목록은 공용 사람 판별 · 해시는 원문. 압축 요약 · 로컬 명령 출력은 첫 프롬프트가 아니고,
        #   붙여 넣은 내용만 다른 두 입력은 해시가 다르다(사람이 친 글로 해시하면 A/B 팔 대조가 무너진다)
        td = tempfile.mkdtemp(prefix="abl-")
        try:
            def tp_of(name, *rows):
                p = os.path.join(td, name)
                _write_lines(p, [dict({"timestamp": "2026-01-01T00:00:0%dZ" % i}, **r) for i, r in enumerate(rows)])
                return parse_transcript(p)
            human = lambda c: {"type": "user", "origin": {"kind": "human"}, "message": {"content": c}}   # noqa: E731
            first = "<pasted_content>로그 A</pasted_content> 봐줘"
            a = tp_of("a.jsonl", {"type": "user", "isCompactSummary": True, "message": {"content": "This session is being continued"}},
                      {"type": "user", "message": {"content": "<local-command-stdout>x</local-command-stdout>"}}, human(first))
            b = tp_of("b.jsonl", human("<pasted_content>로그 B</pasted_content> 봐줘"))
            ok = a["prompt_sha"] == sha_text(first) and a["prompt_sha"] != b["prompt_sha"] and a["lead"]["followup_prompts"] == 0
            return ok, [a["prompt_sha"], b["prompt_sha"], a["lead"]["followup_prompts"]]
        finally:
            shutil.rmtree(td, ignore_errors=True)

    @reg
    def r3_ab_instrument_hash_separates_baseline():
        # 계측기를 고치면 지문이 바뀌고(--instrument-hash = instrument_sha) · 지문이 다른 행은 묶음 다수와 갈려 비교에서 빠진다
        td = tempfile.mkdtemp(prefix="abl-")
        try:
            for n in INSTRUMENTS:
                shutil.copy(os.path.join(here, n), td)
            same = instrument_sha(td) == instrument_sha()
            with open(os.path.join(td, "ab_ledger_judge.py"), "a", encoding="utf-8") as fh:
                fh.write("\n# 계측기 수정\n")
            moved = instrument_sha(td) != instrument_sha()
            ih = cli("--instrument-hash").stdout.strip()
            rows = base() + [_mk("C1", "C", 2), _mk("C2", "C", 4), _mk("C3", "C", 6)]
            rows[4][0]["instrument_sha"] = "i2"     # C3 만 고친 계측기로 잰 행
            rc, out = _judge(rows, require=["AC-5"])
            ok = (same and moved and ih == instrument_sha()
                  and any(x.startswith("  INVALID C3") and "instrument 불일치" in x for x in out)
                  and not any(x.startswith(("  INVALID C1", "  INVALID B1")) for x in out))
            return ok, [f"same={same} moved={moved} cli={ih}"] + out
        finally:
            shutil.rmtree(td, ignore_errors=True)

    @reg
    def r3_ab_list_instruments_equals_fingerprint():
        # --list-instruments 의 파일마다 고치면 지문이 바뀌고, 목록 밖 형제(self-test 모듈)를 고치면 그대로다 — 목록 == 지문 입력
        td = tempfile.mkdtemp(prefix="abl-")
        try:
            listed = cli("--list-instruments").stdout.split()
            root = os.path.dirname(here)
            for n in INSTRUMENTS + ("ab_ledger_selftest.py",):
                shutil.copy(os.path.join(here, n), td)
            h0 = instrument_sha(td)
            moves = []
            for rel in listed:
                f = os.path.join(td, os.path.basename(rel))
                keep = open(f, encoding="utf-8").read()
                with open(f, "a", encoding="utf-8") as fh:
                    fh.write("\n# x\n")
                moves.append(instrument_sha(td) != h0)
                with open(f, "w", encoding="utf-8") as fh:
                    fh.write(keep)
            with open(os.path.join(td, "ab_ledger_selftest.py"), "a", encoding="utf-8") as fh:
                fh.write("\n# 사례만 고친 변경\n")
            outside_same = instrument_sha(td) == h0
            ok = (listed == ["scripts/" + n for n in INSTRUMENTS] and all(os.path.isfile(os.path.join(root, x)) for x in listed)
                  and moves and all(moves) and outside_same)
            return ok, [f"listed={listed} moves={moves} outside_same={outside_same}"]
        finally:
            shutil.rmtree(td, ignore_errors=True)

    sm = {"sha256": "a" * 64, "audit_hits": 0}
    corpus = lambda *tasks: {"input_tree_sha": "b" * 40, "tasks": list(tasks)}
    task = lambda tid, paths, smoke=sm: dict({"id": tid, "diff_paths": paths}, **({"a0_smoke": smoke} if smoke is not None else {}))

    @reg
    def r3_f443_task_touching_instrument_excluded():
        # 과제 diff 가 지문 파일 · 측정 런처를 건드리면 동결을 거부하고 아무것도 쓰지 않는다 — 측정이 계측기를 리뷰하게 된다
        td = tempfile.mkdtemp(prefix="abl-")
        try:
            r1, b1 = freeze_corpus(corpus(task("T1", ["src/a.py"])))
            r2, b2 = freeze_corpus(corpus(task("T1", ["src/a.py"]), task("T2", ["./scripts/gpt_independent.sh", "README.md"])))
            r3, b3 = freeze_corpus(corpus(task("T3", ["scripts/ab_ledger_judge.py"])))
            spec, out = os.path.join(td, "tasks.json"), os.path.join(td, "freeze.json")
            with open(spec, "w", encoding="utf-8") as fh:
                json.dump(corpus(task("T2", ["scripts/gpt-exec.sh"])), fh)
            p = cli("freeze-corpus", "--tasks", spec, "--out", out)
            ok = (r1 is not None and not b1 and r2 is None and any(x.startswith("T2:") and "gpt_independent.sh" in x for x in b2)
                  and r3 is None and any("ab_ledger_judge.py" in x for x in b3) and p.returncode == FAIL and not os.path.exists(out))
            return ok, b2 + b3 + [p.stdout[-200:]]
        finally:
            shutil.rmtree(td, ignore_errors=True)

    @reg
    def r3_f443_a0_smoke_bound_to_freeze():
        # 과제마다 A0 스모크(감사 적중 0) 결과 해시가 동결 입력에 있어야 동결한다 — 기록은 그 해시와 계측기 지문 · 입력 트리를 담는다
        rn, bn = freeze_corpus(corpus(task("T1", ["src/a.py"], smoke=None)))
        rh, bh = freeze_corpus(corpus(task("T1", ["src/a.py"], smoke={"sha256": "a" * 64, "audit_hits": 1})))
        rs, bs = freeze_corpus(corpus(task("T1", ["src/a.py"], smoke={"sha256": "xyz", "audit_hits": 0})))
        rg, bg = freeze_corpus(corpus(task("T1", ["src/a.py"]), task("T2", ["docs/b.md"], smoke={"sha256": "c" * 64, "audit_hits": 0})))
        ok = (rn is None and any("A0 스모크 결과 해시" in x for x in bn) and rh is None and any("감사 적중 1" in x for x in bh)
              and rs is None and rg is not None and not bg
              and [t["a0_smoke_sha256"] for t in rg["tasks"]] == ["a" * 64, "c" * 64]
              and rg["instrument_sha"] == instrument_sha() and rg["input_tree_sha"] == "b" * 40)
        return ok, bn + bh + bs + [str(rg)[:200]]

    @reg
    def r3_f325_worker_mcp_counted():
        # 외부 MCP 를 Lead 와 Workflow 워커 transcript 에서 함께 센다(같은 세션 · 호출 id 한 번) · 워커 로그가 없는 Workflow 는 0 이 아니라
        # 미측정으로 적고(필드) judge 가 그 run 을 뺀다(판정) — 두 반쪽을 함께 본다
        td = tempfile.mkdtemp(prefix="abl-")
        try:
            wx, we = os.path.join(td, "wf_x"), os.path.join(td, "wf_empty")
            os.makedirs(wx)
            os.makedirs(we)
            ev = lambda **k: json.dumps(dict({"sessionId": "S1", "timestamp": "2026-01-01T00:00:00Z"}, **k))
            lines = [ev(type="assistant", message={"id": "m1", "content": [
                         {"type": "tool_use", "id": "w1", "name": "mcp__atlassian-jira__jira_get", "input": {}},
                         {"type": "tool_use", "id": "w2", "name": "mcp__plugin_fz_serena__find_symbol", "input": {}}]}),
                     ev(type="user", message={"content": [{"type": "tool_result", "tool_use_id": "w1", "content": "issue body"},
                                                          {"type": "tool_result", "tool_use_id": "w2", "content": "sym"}]})]
            with open(os.path.join(wx, "agent-a1.jsonl"), "w", encoding="utf-8") as fh:
                fh.write("\n".join(lines + lines) + "\n")          # 같은 호출이 두 번 기록된 로그
            lead = [{"session": "L", "id": "t1", "name": "mcp__github__get_issue", "kind": "error"}]
            runs = [{"run_id": "wf_x", "summary": wf_summary(wx)}, {"run_id": "wf_empty", "summary": wf_summary(we)}]
            em, em_ok = external_mcp_merge(lead, runs), external_mcp_merge(lead, runs[:1])
            rows = base() + [_mk("C1", "C", 2), _mk("C2", "C", 4)]
            rows[2][0]["external_mcp"] = dict(em, returned=0)        # 유입은 없고 미측정만 — 미측정이 run 을 뺀다
            rows[3][0]["external_mcp"] = dict(em_ok, returned=0)
            rc, out = _judge(rows, require=["AC-5"])
            ok = ((em["calls"], em["returned"], em["errors"]) == (2, 1, 1) and em["unmeasured"] == ["wf_empty"]
                  and em["tools"] == ["mcp__atlassian-jira__jira_get", "mcp__github__get_issue"] and em_ok["unmeasured"] == []
                  and any(x.startswith("  INVALID C1") and "외부 MCP 미측정" in x for x in out)
                  and not any(x.startswith("  INVALID C2") for x in out))
            return ok, [str(em)] + out
        finally:
            shutil.rmtree(td, ignore_errors=True)

    @reg
    def r3_f326_no_sleep_log_unmeasured():
        # 정식 비교에서 수면 기록이 없는 run 은 '수면 0' 이 아니라 미측정으로 뺀다 · 정식이 아닌 판정은 그대로다
        ev_ = {"count": 0, "source": "/runs/sleep.txt", "sha256": "s", "note": None}
        rows = base() + [_mk("C1", "C", 2), _mk("C2", "C", 4)]
        for r, _ in rows:
            r["sleep"] = dict(ev_)
        rows[2][0]["sleep"] = {"count": None, "source": None, "sha256": None, "note": "--sleep-log 없음 — 미측정"}
        rc_f, out_f = _judge(rows, require=["AC-5"], formal=True)
        rc_n, out_n = _judge(rows, require=["AC-5"])
        ok = (any(x.startswith("  INVALID C1") and "수면 증거 없음" in x for x in out_f)
              and not any(x.startswith(("  INVALID C2", "  INVALID B1")) for x in out_f)
              and not any(x.startswith("  INVALID C1") for x in out_n))
        return ok, out_f + out_n

    @reg
    def r3_f356_rule_fixture_audit_axes():
        # 규칙 fixture 행도 감사 exit · 격리 · 입력 이름 집합 · 재해시를 본다(빈 hash_ok 는 통과가 아니다) · 다렌즈 처치는 요청과 spawn 을 따로 남긴다
        td = tempfile.mkdtemp(prefix="abl-")
        try:
            os.makedirs(os.path.join(td, "rules-absent"))   # 오라클 문서 — 없으면 SC-2 가 판정 전에 UNRUN 이다(r1 ISSUE-005)
            for name, doc in (("labels.json", {"guidelines": []}), ("expected-index.json", {"sections": []})):
                with open(os.path.join(td, "rules-absent", name), "w", encoding="utf-8") as fh:
                    json.dump(doc, fh)
            it = {"kind": "craft", "id": "X1", "ruleSource": "plugin-default", "ruleRef": None, "severity": "suggestion",
                  "craftAxis": "naming", "file": "a.ts", "text": "t"}

            def row(rid, audit=None, inputs=None):
                return {"run_id": rid, "fixture": "rules-absent", "mode": "review", "instrument_sha": instrument_sha(),
                        "audit": dict({"mode": "review", "exit": 0, "isolationApplied": True, "timedOut": False}, **(audit or {})),
                        "inputs": dict({"names": ["diff"], "given": ["diff"], "claude_named": [], "hash_ok": {"diff": True}}, **(inputs or {})),
                        "output": {"items": [dict(it)], "conflicts": [], "rules": [], "axis_coverage": {}}}
            rows = [row("r-ok"), row("r-exit", audit={"exit": 15, "note": "오염"}), row("r-iso", audit={"isolationApplied": False}),
                    row("r-names", inputs={"names": ["diff", "plan"]}), row("r-hash", inputs={"hash_ok": {}})]
            lines = {}
            for g in rows:
                _, out = judge_gpt({g["run_id"]: g}, ["SC-2"], [], td)
                lines[g["run_id"]] = [x for x in out if f"SC-2 [rules-absent] {g['run_id']}" in x]
            want = {"r-exit": "감사 exit 15", "r-iso": "격리 미적용", "r-names": "입력 이름 집합 불일치", "r-hash": "재해시 기록 없음"}
            ok = (len(lines["r-ok"]) == 1 and lines["r-ok"][0].startswith("PASS")
                  and all(len(lines[k]) == 1 and lines[k][0].startswith("FAIL") and w in lines[k][0] for k, w in want.items())
                  and agents_record({"gpt_agents": True}, {"spawn": 0}, {}) == {"requested": True, "spawned": 0}
                  # spawned 는 rollout 재계수만 — 감사 값(2)으로 메우지 않는다(S14 r4 ISSUE-008 · 불일치는 gpt_source_problems 가 센다)
                  and agents_record({}, {"spawn": 0}, {"spawnAgent": 2}) == {"requested": False, "spawned": 0})
            return ok, [str(lines)]
        finally:
            shutil.rmtree(td, ignore_errors=True)

    # ── round 3 S14 적대 검토 r1(GPT) 반례 11건 — 셀마다 그 반례 입력 그대로 · 고친 뒤 통과 · 깨끗한 짝은 그대로 통과 ─────────
    def jl(path, evs):
        with open(path, "w", encoding="utf-8") as fh:
            for e in evs:
                fh.write(json.dumps(e, ensure_ascii=False) + "\n")

    def ev_use(t, sid, tid, name, inp=None):
        return {"type": "assistant", "timestamp": f"2026-01-01T00:00:0{t}Z", "sessionId": sid,
                "message": {"id": f"m{t}", "content": [{"type": "tool_use", "id": tid, "name": name, "input": inp or {}}]}}

    def ev_res(t, sid, tid, content, err=False):
        return {"type": "user", "timestamp": f"2026-01-01T00:00:0{t}Z", "sessionId": sid,
                "message": {"content": [{"type": "tool_result", "tool_use_id": tid, "content": content, "is_error": err}]}}

    def opts(**kw):
        return dict({"model": DEFAULT_MODEL, "effort": DEFAULT_EFFORT}, **kw)

    @reg
    def r3_adv_verify_covers_invalidation_fields():
        # 001 — row_invalid 가 읽는 행 필드(잎)는 전부 원천 대조(VERIFY_FIELDS)에 든다 — 사본을 지우거나 바꿔도 대조가 잡는다.
        #       읽은 경로를 기록하는 dict 로 row_invalid 를 한 번 돌려 목록을 뽑는다(눈으로 고른 목록이 아니다)
        seen = set()

        class Rec(dict):
            def __init__(self, d, path):
                super().__init__(d)
                self.path = path

            def get(self, k, default=None):
                v = dict.get(self, k, default)
                pth = f"{self.path}.{k}" if self.path else k
                seen.add(pth)
                return Rec(v, pth) if isinstance(v, dict) else v

            def __getitem__(self, k):
                return self.get(k)
        row, score = _mk("C1", "C", 2)
        row.update(sleep={"source": "s", "count": 0, "note": None, "sha256": "x"},
                   external_mcp={"calls": 1, "returned": 0, "errors": 0, "empty": 1, "unresolved": 0, "tools": [], "unmeasured": []},
                   merge={"violations": 0, "summaries": [{"in": 1, "out": 1}]})
        row["gpt"].update(launcher_failed=0, launcher_unmeasured=0)
        row_invalid(Rec(row, ""), score, opts(require=["AC-4"], formal=True, plugin_sha="10197a0"))
        leaves = {x for x in seen if not any(y.startswith(x + ".") for y in seen)}
        fields = {f for fs in VERIFY_FIELDS.values() for f in fs}
        exempt = {"phase", "workflow",          # 판정 옵션과 맞춰 보는 행 정체(collect 인자) — 원천에서 만든 값이 아니다
                  "instrument_sha",             # instrument-sha 종류가 현재 지문과 따로 대조한다
                  "complete.why", "plugin.at",  # 사유 문구 — 판정은 complete.ok · plugin.dirty 가 정하고 둘은 대조된다
                  "sleep.source"}               # 증거 사본 경로 — 같은 사본인지는 sleep.sha256 이 대조한다
        gap = sorted(x for x in leaves - exempt if not any(x == f or x.startswith(f + ".") for f in fields))
        probe = {"sleep.count", "external_mcp.returned", "gpt.launcher_failed", "gpt.launcher_unmeasured", "merge.violations"}
        return not gap and probe <= seen, [f"대조 밖 판정 필드 {gap}", f"기록 못 한 탐침 {sorted(probe - seen)}"]

    @reg
    def r3_adv_launcher_without_audit_unmeasured():
        # 002 — 백그라운드 런처의 접수 응답만 있고 완료 알림 · 감사 파일이 없으면 미측정이다(실행 0 · 실패 0 이 아니다)
        td = tempfile.mkdtemp(prefix="abl-")
        try:
            cmd = {"command": "bash /plugin/scripts/gpt-call.sh independent-review --out /runs/g.json", "run_in_background": True}
            evs = [ev_use(1, "L1", "b1", "Bash", cmd), ev_res(2, "L1", "b1", "Command running in background with ID: task1")]
            jl(os.path.join(td, "a.jsonl"), evs)
            open_calls = parse_transcript(os.path.join(td, "a.jsonl"))["launcher"]
            note = {"type": "user", "timestamp": "2026-01-01T00:00:09Z", "sessionId": "L1", "message": {"content":
                    "<task-notification><task-id>task1</task-id><tool-use-id>b1</tool-use-id><status>completed</status></task-notification>"}}
            jl(os.path.join(td, "b.jsonl"), evs + [note])
            done_calls = parse_transcript(os.path.join(td, "b.jsonl"))["launcher"]
            row, score = _mk("C1", "C", 2)
            row["gpt"]["launcher_unmeasured"] = launcher_unmeasured(open_calls, [])
            why = row_invalid(row, score, opts())
            rec = lambda b, end=None, kind="independent-review": seen(t0 + datetime.timedelta(seconds=4 + b), kind, t0 + datetime.timedelta(seconds=4 + (b if end is None else end)))   # 0 = 호출(1초)과 완료 알림(9초) 사이
            mine = [launcher_unmeasured(done_calls, [dict(rec(0), session=s)]) for s in ("L1", "L2")]   # 같은 run 의 다른 세션이 남긴 기록은 이 호출의 것이 아니다
            ok = (mine == [0, 1] and len(open_calls) == 1 and launcher_unmeasured(open_calls, []) == 1 and launcher_unmeasured(open_calls, [rec(0)]) == 1
                  and [launcher_unmeasured(done_calls, r) for r in ([rec(0)], [rec(0, kind=None)], [rec(0, kind="peer-independent-review")], [])] == [0, 0, 1, 1]   # 다른 때 · 완료 뒤에 끝난 것 · 다른 종류의 기록은 몇 건이어도 메우지 않는다
                  and [launcher_unmeasured(done_calls, r) for r in ([rec(60), rec(61)], [rec(0, 60)], [rec(0, kind="independent-plan")])] == [1, 1, 1]
                  and any("런처 미측정 1건" in w for w in why))
            return ok, [str(open_calls), str(done_calls), str(why)]
        finally:
            shutil.rmtree(td, ignore_errors=True)

    def gpass(rid, mode, out=True, audit=None, inputs=None, fixture="fx"):
        return {"type": "gpt-pass", "run_id": rid, "env": "isolated", "mode": mode, "fixture": fixture, "instrument_sha": instrument_sha(),
                "audit": dict({"mode": mode, "exit": 0, "isolationApplied": True, "timedOut": False, "hits": 0}, **(audit or {})),
                "inputs": dict({"names": ["diff"], "given": ["diff"], "claude_named": [], "hash_ok": {"diff": True}}, **(inputs or {})),
                "scan": {"rollout_files": ["r"], "markers": [{"path": "/x/gpt-home/skills/a"}], "bad_refs": [], "claude_listed": []},
                "skills": {"body_matches_tree": {"a": True}, "tree_hash": "t", "plugin_hash": "t"},
                "output": {"items": [], "rules": [], "conflicts": []} if out else None, "collect_args": {}}

    @reg
    def r3_adv_matrix_row_without_output_unrun():
        # 003 — 매트릭스 셀 행의 첫 패스 출력이 없으면 SC-1 · AC-2 는 미판정이다(출력이 있는 짝은 PASS 그대로)
        rc, out = judge_gpt({"p": gpass("p", "plan", out=False), "r": gpass("r", "review", out=False)}, ["SC-1", "AC-2"], ["isolated"], "")
        rc_ok, out_ok = judge_gpt({"p": gpass("p", "plan"), "r": gpass("r", "review")}, ["SC-1", "AC-2"], ["isolated"], "")
        ok = (rc == UNRUN and any(x.startswith("UNRUN SC-1 [isolated×plan]: 출력 없음") for x in out)
              and any(x.startswith("UNRUN AC-2") for x in out) and not any(x.startswith("PASS") for x in out)
              and rc_ok == PASS and len([x for x in out_ok if x.startswith("PASS")]) == 3)
        return ok, out + out_ok

    @reg
    def r3_adv_ac2_only_keeps_audit_checks():
        # 004 — AC-2 만 물어도 감사 exit · 격리 · 재해시가 틀린 행은 AC-2 를 통과시키지 않는다
        bad = gpass("r", "review", audit={"exit": 15, "isolationApplied": False}, inputs={"hash_ok": {}})
        rc, out = judge_gpt({"p": gpass("p", "plan"), "r": bad}, ["AC-2"], ["isolated"], "")
        rc_ok, _ = judge_gpt({"p": gpass("p", "plan"), "r": gpass("r", "review")}, ["AC-2"], ["isolated"], "")
        line = next((x for x in out if "AC-2" in x), "")
        ok = (rc == FAIL and line.startswith("FAIL AC-2") and "감사 exit 15" in line and "격리 미적용" in line
              and "재해시 기록 없음" in line and rc_ok == PASS)
        return ok, out

    @reg
    def r3_adv_missing_fixture_oracle_unrun():
        # 005 — 규칙 fixture 오라클(labels · expected-index)이 없거나 비면 SC-2 · AC-3 은 미판정이다(빈 기대로 PASS 하지 않는다)
        td = tempfile.mkdtemp(prefix="abl-")
        try:
            rows = {fx: gpass(fx, "review", fixture=fx) for fx in RULE_FIXTURES.values()}
            rc, out = judge_gpt(rows, ["SC-2", "AC-3"], [], os.path.join(td, "absent"))
            os.makedirs(os.path.join(td, "rules-absent"))
            for name in ("labels.json", "expected-index.json"):
                with open(os.path.join(td, "rules-absent", name), "w", encoding="utf-8") as fh:
                    fh.write("{}")
            rc2, out2 = judge_gpt({"rules-absent": rows["rules-absent"]}, ["SC-2"], [], td)
            ok = (rc == UNRUN and not any(x.startswith("PASS") for x in out)
                  and sum(1 for x in out if x.startswith("UNRUN SC-2") and "오라클 없음" in x) == 3
                  and rc2 == UNRUN and any("비었거나" in x for x in out2))
            return ok, out + out2
        finally:
            shutil.rmtree(td, ignore_errors=True)

    def mcp_logs(td, evs):
        jl(os.path.join(td, "lead.jsonl"), evs)
        jl(os.path.join(td, "agent-w.jsonl"), evs)
        lead = mcp_summary(parse_transcript(os.path.join(td, "lead.jsonl"))["external_mcp_calls"])
        work = mcp_summary(wfm.read_agent(os.path.join(td, "agent-w.jsonl"))["mcp_external"])
        return lead, work

    @reg
    def r3_adv_mcp_image_content_counts_returned():
        # 006 — 텍스트가 아닌 결과(이미지)도 본문이다 — Lead · 워커 판독 모두 returned 1 · 빈 텍스트 결과는 empty 그대로
        td = tempfile.mkdtemp(prefix="abl-")
        try:
            img = [{"type": "image", "source": {"type": "base64", "data": "AAAA"}}]
            lead, work = mcp_logs(td, [ev_use(1, "L1", "t1", "mcp__browser__take_screenshot"), ev_res(2, "L1", "t1", img)])
            e_lead, e_work = mcp_logs(td, [ev_use(1, "L1", "t1", "mcp__jira__get"), ev_res(2, "L1", "t1", [{"type": "text", "text": " "}])])
            row, score = _mk("C1", "C", 2)
            row["external_mcp"] = lead
            ok = (lead["returned"] == work["returned"] == 1 and lead["empty"] == work["empty"] == 0
                  and e_lead["empty"] == e_work["empty"] == 1 and e_lead["returned"] == e_work["returned"] == 0
                  and any("외부 MCP 내용 유입 1회" in w for w in row_invalid(row, score, opts())))
            return ok, [str(lead), str(work), str(e_lead), str(e_work)]
        finally:
            shutil.rmtree(td, ignore_errors=True)

    @reg
    def r3_adv_mcp_unresolved_result_unmeasured():
        # 007 — 결과가 없는 외부 MCP 호출은 오류가 아니라 미확인이다 — Lead · 워커 모두 unresolved 1 · judge 가 run 을 뺀다
        td = tempfile.mkdtemp(prefix="abl-")
        try:
            lead, work = mcp_logs(td, [ev_use(1, "L1", "t1", "mcp__jira__get")])
            row, score = _mk("C1", "C", 2)
            row["external_mcp"] = lead
            why = row_invalid(row, score, opts())
            ok = (lead["unresolved"] == work["unresolved"] == 1 and lead["errors"] == work["errors"] == 0
                  and any("외부 MCP 결과 미확인 1회" in w for w in why))
            return ok, [str(lead), str(work), str(why)]
        finally:
            shutil.rmtree(td, ignore_errors=True)

    @reg
    def r3_adv_mcp_result_keyed_by_session():
        # 008 — 같은 호출 id 가 두 세션에 있으면 결과도 (세션, id) 로 찾는다 — 둘째 세션의 오류가 첫 세션의 본문을 덮지 않는다
        td = tempfile.mkdtemp(prefix="abl-")
        try:
            lead, work = mcp_logs(td, [ev_use(1, "L1", "t1", "mcp__jira__get"), ev_res(2, "L1", "t1", "external issue body"),
                                       ev_use(3, "L2", "t1", "mcp__jira__get"), ev_res(4, "L2", "t1", "denied", err=True)])
            ok = all((x["calls"], x["returned"], x["errors"]) == (2, 1, 1) for x in (lead, work))
            return ok, [str(lead), str(work)]
        finally:
            shutil.rmtree(td, ignore_errors=True)

    @reg
    def r3_adv_corpus_guard_launcher_closure():
        # 009 — 진입점 · 런처를 고친 과제는 동결하지 않는다. 런처 셋(과 그 .sh 가 부르는 .sh)의 주석 밖 참조 파일은 저장소 어디에 있든
        #   전부 가드에 든다(scripts/ 밖 diff_anchors.py · gpt-exec.sh 가 부르는 validate-gpt-output.py — 2차 ISSUE-009) · 008 절대 경로 거부.
        #   같은 닫힘을 점 폴더(설치 위치 `.claude/plugins/cache/…`) 아래에 놓은 트리 사본에서 한 번 더 구한다 — 걷기가 루트가 놓인 자리에
        #   기대면 사본의 참조가 비어 원본과 갈린다(사본은 걷기가 빼는 폴더 — 점 폴더 · tests · __pycache__ — 를 옮기지 않는다)
        def frz(*paths):
            return freeze_corpus({"input_tree_sha": "b" * 40, "tasks": [{"id": "T1", "diff_paths": list(paths),
                                                                        "a0_smoke": {"sha256": "a" * 64, "audit_hits": 0}}]})

        def closure(root):
            files = _repo_files(root)
            refs, todo, seen = set(), ["scripts/gpt-call.sh", "scripts/gpt_independent.sh", "scripts/gpt-exec.sh"], set()
            while todo:
                rel = todo.pop()
                if rel in seen:
                    continue
                seen.add(rel)
                with open(os.path.join(root, rel), encoding="utf-8") as fh:   # 주석(줄 전체 · 공백 뒤 끝 주석)은 참조가 아니다
                    code = "\n".join(re.sub(r"(^|\s)#.*$", "", ln) for ln in fh.read().splitlines())
                for m in re.findall(r"[A-Za-z0-9_.-]+\.(?:sh|py|json)\b", code):
                    for hit in files.get(m, ()):
                        refs.add(hit)
                        if hit.endswith(".sh"):
                            todo.append(hit)
            return refs
        root = os.path.dirname(here)
        refs = closure(root)
        td = tempfile.mkdtemp(prefix="abl-dot-")
        try:
            dot = os.path.join(td, ".claude", "plugins", "cache", "x")
            shutil.copytree(root, dot, ignore=lambda d, names: [n for n in names if n in ("tests", "__pycache__")
                                                                or (n.startswith(".") and os.path.isdir(os.path.join(d, n)))])
            dot_refs = closure(dot)
        finally:
            shutil.rmtree(td, ignore_errors=True)
        guard = {"scripts/" + n for n in INSTRUMENTS} | set(CORPUS_GUARD_EXTRA)
        rejects = [frz(p)[0] is None for p in ("scripts/gpt-call.sh", "scripts/diff_anchors.py",
                                               "scripts/validate-gpt-output.py", os.path.join(root, "scripts/ab_ledger_judge.py"),
                                               "../x/scripts/ab_ledger.py")]
        ok = all(rejects) and frz("skills/fz/SKILL.md")[0] is not None and refs and refs <= guard and dot_refs == refs
        return ok, [str(rejects), f"가드 밖 런처 참조 {sorted(refs - guard)}", f"점 폴더 아래 사본의 런처 참조 {sorted(dot_refs)} (원본 {len(refs)}개)"]

    @reg
    def r3_adv_corpus_guard_walk_root_independent():
        # 바로 위 런처 닫힘 셀의 저장소 걷기는 루트가 놓인 자리와 무관하다 — 루트 위에 점 폴더(.claude/plugins/cache/…) · tests ·
        #   __pycache__ 성분이 있어도 저장소 안 평범 폴더(루트 · scripts/ · skills/)는 들고, 저장소 안 점 폴더 · tests/ · __pycache__/ 아래는 뺀다
        td = tempfile.mkdtemp(prefix="abl-walk-")
        try:
            want = {"a.sh": {"scripts/a.sh"}, "e.sh": {"skills/x/e.sh"}, "top.json": {"top.json"}}
            got = {}
            for pre in ("plain", ".claude/plugins/cache/x", "x/tests", "x/__pycache__", ".claude/plugins/cache/x/tests"):
                r = os.path.join(td, pre, "r")
                for rel in ("scripts/a.sh", "skills/x/e.sh", "top.json", "tests/b.sh", ".hidden/c.sh", "__pycache__/d.py",
                            "scripts/__pycache__/f.pyc", "skills/x/tests/g.sh", "skills/.cache/h.sh"):
                    p = os.path.join(r, rel)
                    os.makedirs(os.path.dirname(p), exist_ok=True)
                    with open(p, "w", encoding="utf-8") as fh:
                        fh.write("x\n")
                got[pre] = _repo_files(r)
            ok = all(v == want for v in got.values())
            return ok, [f"{k}: {sorted((n, sorted(v)) for n, v in g.items())}" for k, g in got.items()]
        finally:
            shutil.rmtree(td, ignore_errors=True)

    @reg
    def r3_s14_unreadable_artifact_unscored():
        # 2차 ISSUE-001 — 산출물 하나라도 못 읽거나 collect 기록과 내용이 다르면 채점 · 꾸러미에 쓰지 않는다(남은 요약만으로 0 지적 채점 금지)
        from ab_ledger_judge import _read_texts
        import hashlib
        td = tempfile.mkdtemp(prefix="abl-art-")
        try:
            a, b = os.path.join(td, "report.md"), os.path.join(td, "summary.md")
            for pth, body in ((a, b"- x"), (b, b"summary only")):
                with open(pth, "wb") as fh:
                    fh.write(body)
            rec = [{"path": x, "sha256": hashlib.sha256(open(x, "rb").read()).hexdigest(), "bytes": 1} for x in (a, b)]
            row = {"sources": {"artifacts": [a, b]}, "artifacts": rec}
            ok_read = _read_texts(row) == ["- x", "summary only"]
            with open(a, "wb") as fh:
                fh.write(b"- changed")
            changed = _read_texts(row)
            os.remove(a)
            gone = _read_texts(row)
            return ok_read and changed is None and gone is None, [f"read={ok_read} changed={changed} gone={gone}"]
        finally:
            shutil.rmtree(td, ignore_errors=True)

    @reg
    def r3_s14_launcher_calls_all_counted():
        # 2차 ISSUE-002 — 한 Bash 안 런처 호출을 모두 센다 · 감사가 하나뿐이면 미측정 1
        from ab_ledger_transcript import _launcher_calls
        cmd = ("bash /p/scripts/gpt-call.sh independent-review --diff /r/d.patch --out-dir /r/a; "
               "bash /p/scripts/gpt-call.sh independent-review --diff /missing.patch --out-dir /r/b || true")
        calls = _launcher_calls([{"id": "u1", "ts": t0, "input": {"command": cmd}}], {}, {"u1": {"ts": t0 + datetime.timedelta(seconds=9)}})
        # 실행되지 않은 언급(검색 인자 · 주석 · 다른 명령의 인자)은 호출이 아니다 — 세면 감사 없는 호출로 정상 run 이 무효가 된다(r3 8.5 2차)
        talk = ['rg -n "gpt-call.sh independent-plan" skills/fz-plan/SKILL.md', "# gpt-call.sh independent-review\nls",
                "echo bash gpt-call.sh independent-plan"]
        quiet = [len(_launcher_calls([{"id": "u2", "ts": t0, "input": {"command": c}}], {}, {})) for c in talk]
        return len(calls) == 2 and launcher_unmeasured(calls, [seen(t0)]) == 1 and quiet == [0, 0, 0], [str(calls), str(quiet)]

    @reg
    def r3_s14_journal_ids_one_to_one():
        # 2차 ISSUE-003 — 같은 agent 의 중복 result 가 다른 agent 의 누락을 메우지 못한다(건수가 아니라 agentId 대응)
        agents = [{"file": f"agent-a{i}.jsonl"} for i in (1, 2, 3)]
        st = [("started", None, f"a{i}") for i in (1, 2, 3)]
        dup = st + [("result", None, "a1")] * 3
        good = st + [("result", None, f"a{i}") for i in (1, 2, 3)]
        got = (wfm._journal_ids_match(dup, agents), wfm._journal_ids_match(good, agents), wfm._journal_ids_match(None, agents))
        return got == (False, True, False), [str(got)]

    @reg
    def r3_s14_orphan_result_unmeasured():
        # 2차 ISSUE-004 — 호출 줄이 빠진 결과는 고아로 센다(외부 MCP 미측정) · 이미 이은 결과의 중복 사본은 세지 않는다
        td = tempfile.mkdtemp(prefix="abl-orph-")
        try:
            p = os.path.join(td, "agent-a1.jsonl")
            lines = [{"type": "assistant", "sessionId": "L", "message": {"content": [{"type": "tool_use", "id": "t1", "name": "Read", "input": {}}]}},
                     {"type": "user", "sessionId": "L", "message": {"content": [{"type": "tool_result", "tool_use_id": "t1", "content": "ok"}]}},
                     {"type": "user", "sessionId": "L", "message": {"content": [{"type": "tool_result", "tool_use_id": "t1", "content": "ok"}]}},
                     {"type": "user", "sessionId": "L", "message": {"content": [{"type": "tool_result", "tool_use_id": "external-call",
                                                                                  "content": "External Jira issue body"}]}}]
            with open(p, "w", encoding="utf-8") as fh:
                fh.write("".join(json.dumps(x) + "\n" for x in lines))
            got = wfm.read_agent(p).get("orphan_results")
            return got == 1, [f"orphan_results={got}"]
        finally:
            shutil.rmtree(td, ignore_errors=True)

    @reg
    def r3_s14_sleep_log_bad_utf8_unmeasured():
        # 2차 ISSUE-005 — 깨진 UTF-8 수면 기록은 0 이 아니라 미측정이다
        td = tempfile.mkdtemp(prefix="abl-slp-")
        try:
            p = os.path.join(td, "pmset.log")
            with open(p, "wb") as fh:
                fh.write(b"2026-01-01 00:00:00 +0000 Wake\n"
                         b"2026-01-01 01:30:00 +0000 Sl\xffep               Entering Sleep state due to Clamshell Sleep\n"
                         b"2026-01-01 02:05:00 +0000 : Showing all currently held IOKit power assertions\n")
            utc = datetime.timezone.utc
            got = sleep_count(p, datetime.datetime(2026, 1, 1, 1, tzinfo=utc), datetime.datetime(2026, 1, 1, 2, tzinfo=utc))
            return got["count"] is None and bool(got["note"]), [str(got)]
        finally:
            shutil.rmtree(td, ignore_errors=True)

    @reg
    def r3_s14_clock_mtime_nan_rejected():
        # 2차 ISSUE-006 — 끝점 시계의 mtime NaN · Infinity 는 형식 위반 · 행의 mtime Δ 가 NaN 이면 무효
        from ab_ledger_collect import read_endpoint_clock
        td = tempfile.mkdtemp(prefix="abl-clk-")
        try:
            p = os.path.join(td, "clock.jsonl")
            with open(p, "w", encoding="utf-8") as fh:
                fh.write('{"t": "2026-01-01T00:00:11Z", "path": "/v/report.md", "size": 4, "mtime": NaN, "sha256": "%s"}\n' % ("a" * 64))
            rows, probs = read_endpoint_clock(p)
            r, _ = _mk("B1", "B", 1)[0], None
            r.setdefault("wall", {})["mtime_delta_s"] = float("nan")
            inv = row_invalid(r, None, {"model": DEFAULT_MODEL, "effort": DEFAULT_EFFORT})
            return not rows and bool(probs) and any("mtime" in x for x in inv), [str(probs), str(inv)]
        finally:
            shutil.rmtree(td, ignore_errors=True)

    @reg
    def r3_s14_gpt_row_instrument_mismatch_excluded():
        # 2차 ISSUE-007 — 다른 계측기 지문(또는 없음)의 gpt-pass 행은 판정에서 뺀다 — 칸이 비면 UNRUN
        p_old = gpass("p", "plan")
        p_old["instrument_sha"] = "1" * 16
        rc, out = judge_gpt({"p": p_old, "r": gpass("r", "review")}, ["SC-1"], ["isolated"], "")
        return rc != PASS and any(x.strip().startswith("제외 1") for x in out), out

    @reg
    def r3_s14_dir_input_rehash():
        # 2차 ISSUE-010 — 폴더 입력(head/ 등)은 런처와 같은 tree hash 로 재잰다. 런처 파일의 정의를 꺼내 실행한 값과 대조한다(재구현 헛돌이 방지)
        from ab_ledger_gpt import _tree_hash, input_hash_ok
        with open(os.path.join(here, "gpt_independent.sh"), encoding="utf-8") as fh:
            src = fh.read()
        m = re.search(r"^def tree_hash\(d\):\n(?:[ \t]+.*\n)+", src, re.M)
        ns = {"os": os, "hashlib": __import__("hashlib")}
        if m:
            exec(m.group(0), ns)   # noqa: S102 — 저장소의 런처 정의(시험 대상) — 외부 입력이 아니다
        td = tempfile.mkdtemp(prefix="abl-tree-")
        try:
            d = os.path.join(td, "head")
            os.makedirs(os.path.join(d, "sub"))
            for rel, body in (("a.swift", b"x"), ("sub/b.swift", b"y"), (".hidden", b"z")):
                with open(os.path.join(d, rel), "wb") as fh:
                    fh.write(body)
            os.symlink("a.swift", os.path.join(d, "ln"))
            os.symlink("missing", os.path.join(d, "broken"))
            os.symlink("sub", os.path.join(d, "dirlink"))
            f = os.path.join(td, "d.patch")
            with open(f, "wb") as fh:
                fh.write(b"diff")
            rec = ns["tree_hash"](d) if "tree_hash" in ns else None
            same = rec is not None and _tree_hash(d) == rec
            ok_dir = input_hash_ok("head/", d, rec)
            ok_file = input_hash_ok("diff.patch", f, __import__("hashlib").sha256(b"diff").hexdigest())
            with open(os.path.join(d, "a.swift"), "wb") as fh:
                fh.write(b"changed")
            stale = input_hash_ok("head/", d, rec)
            ok = same and ok_dir and ok_file and not stale and not input_hash_ok("head/", d, None)
            return ok, [f"same={same} dir={ok_dir} file={ok_file} stale={stale}"]
        finally:
            shutil.rmtree(td, ignore_errors=True)

    @reg
    def r3_adv_missing_instrument_sha_invalid():
        # 010 — 계측기 지문이 없는 행은 지문 비교 전에 뺀다(네 행 모두 없으면 '같은 지문' 이 아니다) · 지문 있는 짝은 PASS
        rows = [_mk("B1", "B", 1, major=3), _mk("B2", "B", 3), _mk("C1", "C", 2), _mk("C2", "C", 4, major=3)]
        rc_ok, _ = _judge(rows, require=["AC-5"])
        for r, _ in rows:
            r.pop("instrument_sha", None)
        rc, out = _judge(rows, require=["AC-5"])
        ok = rc_ok == PASS and rc != PASS and sum(1 for x in out if x.startswith("  INVALID") and "계측기 지문 없음" in x) == 4
        return ok, out

    @reg
    def r3_adv_sleep_snapshot_before_end_unmeasured():
        # 011 — 수면 기록의 마지막 시각(캡처)이 run 끝보다 이르면 미측정 · 끝 뒤에 캡처한 기록은 수를 센다
        td = tempfile.mkdtemp(prefix="abl-")
        try:
            utc = datetime.timezone.utc
            s, e = datetime.datetime(2026, 1, 1, 1, tzinfo=utc), datetime.datetime(2026, 1, 1, 2, tzinfo=utc)
            early, late = os.path.join(td, "early.txt"), os.path.join(td, "late.txt")
            with open(early, "w", encoding="utf-8") as fh:
                fh.write("2026-01-01 00:00:00 +0000 Wake                \tWake from Normal Sleep\n")
            with open(late, "w", encoding="utf-8") as fh:
                fh.write("2026-01-01 00:00:00 +0000 Wake                \tWake from Normal Sleep\n"
                         "2026-01-01 01:30:00 +0000 Sleep               \tEntering Sleep state due to 'Clamshell Sleep'\n"
                         "2026-01-01 02:05:00 +0000 : Showing all currently held IOKit power assertions\n")
            a, b = sleep_count(early, s, e), sleep_count(late, s, e)
            ok = a["count"] is None and "끝을 덮지 않는다" in (a["note"] or "") and b["count"] == 1
            return ok, [str(a), str(b)]
        finally:
            shutil.rmtree(td, ignore_errors=True)

    # ── S14 구조 전환(r3 확인 라운드 지적 001~006 · 결함 주입 tests/ab/faults.py 가 찾은 읽는 곳 다섯) ─────────────────────
    #    셀마다 지적의 반례 입력 그대로 · 깨끗한 짝은 그대로 통과. 전수는 결함 주입 러너가 잰다(이 셀들은 읽는 곳마다 대표 한 꼴)
    t0 = datetime.datetime(2026, 1, 1, tzinfo=datetime.timezone.utc)
    seen = lambda b, kind="independent-review", end=None, session=None: {"kind": kind, "session": session, "begin": b.timestamp(), "at": (end or b).timestamp()}   # noqa: E731 — 런처 호출 기록 한 건

    @reg
    def r3_s14_r3_001_current_instrument_only():
        # 001 — 네 행이 모두 현재가 아닌 같은 지문(0000…)이면 묶음 대조로는 못 뺀다 — 모든 기준에서 현재 지문과 대조한다
        rows = [_mk("B1", "B", 1), _mk("B2", "B", 3), _mk("C1", "C", 2), _mk("C2", "C", 4)]
        rc_ok, _ = _judge(rows, require=["AC-5"])
        for r, _s in rows:
            r["instrument_sha"] = "0" * 16
        rc, out = _judge(rows, require=["AC-5"])
        ok = rc_ok == PASS and rc != PASS and sum(1 for x in out if x.startswith("  INVALID") and "instrument 불일치" in x) == 4
        return ok, out

    @reg
    def r3_s14_r3_002_lead_orphan_unmeasured():
        # 002 — 짝 tool_use 줄이 빠진 Lead 쪽 tool_result 는 형식 위반(고아)이다 — 깨끗한 입력으로 읽지 않는다
        td = tempfile.mkdtemp(prefix="abl-")
        try:
            p = os.path.join(td, "lead.jsonl")
            evs = [{"type": "user", "timestamp": "2026-01-01T00:00:00Z", "sessionId": "L", "message": {"role": "user", "content": "go"}},
                   ev_use(1, "L", "t1", "Read", {"file_path": "/x"}), ev_res(2, "L", "t1", "ok")]
            jl(p, evs)
            clean = parse_transcript(p)["format_problems"]
            jl(p, evs + [ev_res(3, "L", "lost-jira", "external Jira issue body")])
            lost = parse_transcript(p)["format_problems"]
            return clean == {} and lost.get("orphan_result") == 1, [str(clean), str(lost)]
        finally:
            shutil.rmtree(td, ignore_errors=True)

    def stop_line(mid, uid=None, parent=None, sec=1, **msg):
        e = {"type": "assistant", "timestamp": f"2026-01-01T00:00:0{sec}Z", "sessionId": "S", "effort": "xhigh",
             "message": dict({"id": mid, "model": "claude-opus-5-5", "stop_reason": "end_turn", "usage": {"output_tokens": 120},
                              "content": [{"type": "text", "text": "done"}]}, **msg)}
        if uid:
            e.update(uuid=uid, parentUuid=parent)
        return e

    @reg
    def r3_s14_r3_003_usage_missing_unmeasured():
        # 003 — usage 가 빠진 완결 턴을 out_tok 0 으로 확정하지 않는다 — 형식 위반으로 Workflow 폴더 오류(미완주)가 된다
        td = tempfile.mkdtemp(prefix="abl-")
        try:
            p = os.path.join(td, "agent-a1.jsonl")
            jl(p, [stop_line("m1")])
            a_ok = wfm.read_agent(p)
            bad = stop_line("m1")
            bad["message"].pop("usage")
            jl(p, [bad])
            a_bad = wfm.read_agent(p)
            errs = wfm.read_wf(td)["errors"]
            ok = (a_ok["format_problems"] == {} and a_ok["out_tok"] == 120 and a_bad["format_problems"].get("assistant.usage") == 1
                  and any("형식 위반" in e for e in errs))
            return ok, [str(a_ok["format_problems"]), str(a_bad["format_problems"]), str(errs)]
        finally:
            shutil.rmtree(td, ignore_errors=True)

    @reg
    def r3_s14_r3_004_journal_broken_line_unmeasured():
        # 004 — 파싱 불가 journal 줄(닫는 중괄호 없는 failed)을 버리고 완주를 확정하지 않는다
        td = tempfile.mkdtemp(prefix="abl-")
        try:
            jp = os.path.join(td, "journal.jsonl")
            jl(jp, [{"type": "started", "key": "a", "agentId": "a1"}, {"type": "result", "key": "a", "agentId": "a1", "result": {"ok": True}}])
            ok_j = wfm.read_journal(td)
            with open(jp, "a", encoding="utf-8") as fh:
                fh.write('{"type":"failed","key":"a","agentId":"a1"\n')
            bad_j = wfm.read_journal(td)
            errs = wfm.read_wf(td)["errors"]
            ok = ok_j["bad_lines"] == 0 and bad_j["bad_lines"] == 1 and any("journal" in e and "형식 위반" in e for e in errs)
            return ok, [str(ok_j["bad_lines"]), str(bad_j["bad_lines"]), str(errs)]
        finally:
            shutil.rmtree(td, ignore_errors=True)

    @reg
    def r3_s14_r3_005_audit_mode_bound():
        # 005 — 감사의 실제 mode 와 수집 --mode 가 다르면 그 셀의 첫 패스가 아니다(review 감사를 plan 행으로 실은 꼴)
        rc_ok, _ = judge_gpt({"p": gpass("p", "plan"), "r": gpass("r", "review")}, ["SC-1", "AC-2"], ["isolated"], "")
        rc, out = judge_gpt({"p": gpass("p", "plan", audit={"mode": "review"}), "r": gpass("r", "review")}, ["SC-1", "AC-2"], ["isolated"], "")
        ok = rc_ok == PASS and rc != PASS and any("감사 mode review ≠ 수집 mode plan" in x for x in out)
        return ok, out

    def bash_uses(*cmds):
        return [{"id": f"u{i}", "name": "Bash", "ts": t0, "input": {"command": c}, "cwd": "", "session": ""} for i, c in enumerate(cmds)]

    @reg
    def r3_s14_r3_006_phase2_command_position():
        # 006 — 검색 인자 안 문구(`rg 'gpt-call.sh verify' docs`)는 Phase 2 실행이 아니다 · 실제 호출은 실행 · 함수 본문 안은 판정 불가(None)
        from ab_ledger_transcript import _plan_phase2
        cases = [bash_uses("rg 'gpt-call.sh verify' docs"), bash_uses('bash "$P/scripts/gpt-call.sh" verify --cd g --out o'),
                 bash_uses("f() { bash scripts/gpt-call.sh verify --out o; }; echo x"), bash_uses("bash scripts/gpt-call.sh verify --help")]
        got = tuple(_plan_phase2(u, {x["id"]: {"is_error": False} for x in u}) for u in cases)
        return got == (False, True, None, False), [str(got)]

    @reg
    def r3_help_call_is_not_a_run():
        # 도움말만 찍은 호출을 실패한 GPT 실행 · 감사 없는 런처로 세면 정상 run 이 비교에서 빠진다
        from ab_ledger_transcript import _launcher_calls, gpt_calls
        cmds = ["bash scripts/gpt-call.sh independent-review --help", "bash scripts/gpt-call.sh independent-plan -h", "bash scripts/gpt-call.sh independent-plan --out x",
                "bash scripts/gpt-call.sh peer-independent-review --evidence-root w --tier 1"]
        calls = [_launcher_calls([{"id": "u", "ts": t0, "input": {"command": c}}], {}, {"u": {"ts": t0}}) for c in cmds]
        n = [len(gpt_calls(c)) for c in (cmds[3], "bash scripts/gpt-call.sh verify --help", "bash scripts/gpt-call.sh review -h", "bash scripts/gpt-call.sh verify --help-x",
                                                   "bash scripts/gpt-call.sh verify --cd g", "bash scripts/gpt-call.sh verify --help=x", "bash scripts/gpt-call.sh verify \"--help\"",
                                             "bash scripts/gpt-call.sh verify --he'lp'", "bash scripts/gpt-call.sh verify --help>/dev/null", "bash scripts/gpt-call.sh verify\necho --help",
                                             "bash scripts/gpt-call.sh verify >/dev/null --help", "bash scripts/gpt-call.sh verify --he\\\nlp", "bash scripts/gpt-call.sh verify 2>&1 --cd g")]
        with tempfile.TemporaryDirectory(prefix="abl-") as td:   # 대화 기록에서 읽은 목록에도 들지 않는다
            p = os.path.join(td, "t.jsonl")
            _write_lines(p, [{"type": "assistant", "timestamp": t0.isoformat(), "cwd": td, "message": {"id": f"m{i}", "content": [{"type": "tool_use", "id": f"u{i}", "name": "Bash", "input": {"command": c}}]}}
                             for i, c in enumerate(("bash scripts/gpt-call.sh verify --help", "bash scripts/gpt-call.sh verify --out x"))])
            read = [os.path.basename(g["out"] or "") for g in parse_transcript(p)["gpt"]]
        got = ([len(x) for x in calls], n, launcher_unmeasured(calls[0], []), read)
        return got == ([0, 0, 1, 1], [0, 0, 0, 1, 1, 1, 0, 0, 0, 1, 0, 0, 1], 0, ["x"]) and (calls[3][0]["mode"], calls[3][0]["kind"]) == ("review", "peer-independent-review"), [str(got)]

    @reg
    def r3_s14_launcher_wrapped_forms():
        # 8.5 2차 뒤 발견 — 예약어 · 경로 래퍼 · 옵션 든 래퍼 뒤 런처 호출도 센다 · 묶음 옵션처럼 판정 못 한 꼴은 0 이 아니라 미측정
        from ab_ledger_transcript import _launcher_calls
        cmds = ["if bash scripts/gpt-call.sh independent-review --out x; then echo ok; fi",
                "/usr/bin/time -p bash scripts/gpt-call.sh independent-plan --out x",
                "caffeinate -i bash scripts/gpt-call.sh independent-review --out x",
                "caffeinate -dims bash scripts/gpt-call.sh independent-review --out x"]
        calls = [_launcher_calls([{"id": "u", "ts": t0, "input": {"command": c}}], {}, {"u": {"ts": t0}}) for c in cmds]
        got = [[(x["mode"], bool(x.get("unsure"))) for x in cs] for cs in calls]
        want = [[("review", False)], [("plan", False)], [("review", False)], [(None, True)]]
        return got == want and launcher_unmeasured(calls[3], [seen(t0)]) == 1, [str(got)]

    @reg
    def r3_s14_uuid_chain_gap():
        # 줄째 삭제 — uuid 사슬이 있는 형식에서 가운데 줄이 빠지면 부모 uuid 가 끊긴다(워커 · Lead 같은 함수 · 실측 끊김 0)
        td = tempfile.mkdtemp(prefix="abl-")
        try:
            p = os.path.join(td, "agent-a1.jsonl")
            evs = [{"type": "user", "uuid": "u1", "parentUuid": None, "timestamp": "2026-01-01T00:00:00Z", "message": {"role": "user", "content": "go"}},
                   stop_line("m1", "u2", "u1", 1),
                   {"type": "user", "uuid": "u3", "parentUuid": "u2", "timestamp": "2026-01-01T00:00:02Z", "message": {"role": "user", "content": "more"}},
                   stop_line("m2", "u4", "u3", 3)]
            jl(p, evs)
            clean = wfm.read_agent(p)["format_problems"]
            jl(p, evs[:1] + evs[2:])
            gap, lead = wfm.read_agent(p)["format_problems"], parse_transcript(p)["format_problems"]
            return clean == {} and gap.get("parentUuid") == 1 and lead.get("parentUuid") == 1, [str(clean), str(gap), str(lead)]
        finally:
            shutil.rmtree(td, ignore_errors=True)

    @reg
    def r3_s14_empty_assistant_content():
        # 블록 삭제 — 마지막 StructuredOutput 은 답(tool_result)이 없는 것이 정상이라 고아 규칙에 안 걸린다 · 블록이 빠져 빈 목록이 된 응답 줄을 잡는다
        td = tempfile.mkdtemp(prefix="abl-")
        try:
            p = os.path.join(td, "agent-a1.jsonl")
            so = {"type": "assistant", "timestamp": "2026-01-01T00:00:02Z",
                  "message": {"id": "m2", "content": [{"type": "tool_use", "id": "t9", "name": "StructuredOutput", "input": {"ok": True}}]}}
            jl(p, [stop_line("m1"), so])
            clean = wfm.read_agent(p)["format_problems"]
            so["message"]["content"] = []
            jl(p, [stop_line("m1"), so])
            cut, lead = wfm.read_agent(p)["format_problems"], parse_transcript(p)["format_problems"]
            ok = clean == {} and cut.get("assistant.content-empty") == 1 and lead.get("assistant.content-empty") == 1
            return ok, [str(clean), str(cut), str(lead)]
        finally:
            shutil.rmtree(td, ignore_errors=True)

    @reg
    def r3_s14_gpt_banner_complete():
        # 스트림 로그 배너는 줄로 읽는다 — 버전 줄이 빠지거나 model 줄이 잘리거나 둘째 구분선이 없으면 빈 칸을 남긴 배너가 아니라 배너 없음이다
        from ab_ledger_collect import parse_gpt_log
        td = tempfile.mkdtemp(prefix="abl-")
        try:
            head = ["OpenAI GPT-CLI v0.157.0", "--------", "model: gpt-6-sol", "reasoning effort: xhigh",
                    "session id: 00000000-0000-7000-8000-000000000011", "--------", "user", "model: not-a-banner"]
            def got(ls):
                p = os.path.join(td, "g.json.stream.log")
                with open(p, "w", encoding="utf-8") as fh:
                    fh.write("\n".join(ls) + "\n")
                return parse_gpt_log(p)
            full = got(head)
            # 둘째 = 색 입힌 실제 줄 `\x1b[1mmodel:\x1b[0m gpt-6-sol` 의 앞 절반 — 값 자리에 색 조각만 남는다
            cases = [got(head[1:]), got(head[:2] + ["\x1b[1mmodel:\x1b["] + head[3:]), got(head[:5] + head[6:])]
            ok = full == {"model": "gpt-6-sol", "effort": "xhigh", "version": "0.157.0", "session": "00000000-0000-7000-8000-000000000011"} \
                and cases == [None, None, None]
            return ok, [str(full), str(cases)]
        finally:
            shutil.rmtree(td, ignore_errors=True)

    # ── S14 r4 처분(2026-11-11) — 지적마다 셀 하나 · 제거 probe 짝은 작업 폴더 removal-spec-S14.py ─────────────
    @reg
    def r3_s14_r4_001_tool_result_shape():
        # 001 — 결과의 content 를 지우거나 is_error 를 "false" 문자열로 바꾸면 빈 결과 · 오류로 읽지 않고 형식 위반이다(워커 · Lead 같은 함수)
        import collections

        def fmt(block):
            ev = {"type": "user", "timestamp": "2026-01-01T00:00:01Z", "message": {"role": "user", "content": [block]}}
            return wfm.event_format(ev, set(), [], collections.defaultdict(set))
        good = {"type": "tool_result", "tool_use_id": "x", "content": "external"}
        got = [fmt(good), fmt({"type": "tool_result", "tool_use_id": "x"}), fmt(dict(good, is_error="false"))]
        return got == [[], ["tool_result.content"], ["tool_result.content"]], [str(got)]

    @reg
    def r3_s14_r4_002_skip_flag_type():
        # 002 — 조건부 생략 표지가 정본 형(null · bool · {reason})이 아니면("false" 문자열) 생략으로 읽지 않고 형식 위반이다
        td = tempfile.mkdtemp(prefix="abl-")
        try:
            m = {"agentCalls": 3, "nullCount": 0, "fallbackCount": 0, "stagesCompleted": 2}

            def run(ms):
                p = os.path.join(td, "t.jsonl")
                ret = json.dumps({"mode": "workflow", "metrics": m, "mergeSkipped": ms})
                jl(p, [{"type": "user", "timestamp": "2026-01-01T00:00:00Z", "message": {"content": "/fz:fz-plan"}},
                       {"type": "assistant", "timestamp": "2026-01-01T00:01:00Z",
                        "message": {"id": "m1", "content": [{"type": "tool_use", "id": "w1", "name": "Workflow", "input": {}}]}},
                       {"type": "user", "timestamp": "2026-01-01T00:01:01Z",
                        "message": {"content": [{"type": "tool_result", "tool_use_id": "w1", "content": "started"}]},
                        "toolUseResult": {"runId": "wf_1", "transcriptDir": os.path.join(td, "wf1"), "workflowName": "plan-lean2"}},
                       {"type": "user", "timestamp": "2026-01-01T00:01:30Z",
                        "message": {"content": f"<task-notification>\n<tool-use-id>w1</tool-use-id>\n<status>completed</status>\n"
                                               f"<result>{ret}</result>\n</task-notification>"}}])
                return parse_transcript(p)["format_problems"].get("workflow.return.mergeSkipped", 0)
            got = [run({"reason": "빈 렌즈"}), run(None), run(False), run("false")]
            return got == [0, 0, 0, 1], [str(got)]
        finally:
            shutil.rmtree(td, ignore_errors=True)

    @reg
    def r3_s14_r4_003_data_heredoc_not_shell():
        # 003 — 데이터 heredoc 본문 안의 `bash <<` 글자는 셸 명령이 아니다 · 명령 자리 셸에 먹인 heredoc 본문은 명령이다
        from ab_ledger_transcript import _plan_phase2
        data = "cat <<'DATA'\nbash <<'SH'\ngpt-call.sh 'verify'\nSH\nDATA"
        real = "bash <<'SH'\nbash scripts/gpt-call.sh verify --out o\nSH"
        got = tuple(_plan_phase2(bash_uses(c), {"u0": {"is_error": False}}) for c in (data, real))
        return got == (False, True), [str(got)]

    @reg
    def r3_s14_r4_004_quoted_launcher_mode():
        # 004 — 모드 인자를 따옴표로 감싼 런처 호출도 센다(원문 글자 거르기가 따옴표에서 끊기지 않는다)
        from ab_ledger_transcript import _launcher_calls
        calls = _launcher_calls([{"id": "u", "ts": t0, "input": {"command": "bash /p/gpt-call.sh 'independent-review' --out-dir /r"}}],
                                {}, {"u": {"ts": t0}})
        got = [(x["mode"], bool(x.get("unsure"))) for x in calls]
        return got == [("review", False)], [str(got)]

    @reg
    def r3_s14_r4_005_definite_plus_deferred():
        # 005 — 확정 호출과 함수 본문 호출이 한 명령에 있으면 확정 1건 + 미측정 1건이다(확정이 미측정을 지우지 않는다)
        from ab_ledger_transcript import _launcher_calls
        cmd = "gpt-call.sh independent-plan; f() { gpt-call.sh independent-review; }; f"
        calls = _launcher_calls([{"id": "u", "ts": t0, "input": {"command": cmd}}], {}, {"u": {"ts": t0}})
        got = [(x["mode"], bool(x.get("unsure"))) for x in calls]
        return got == [("plan", False), (None, True)] and launcher_unmeasured(calls, [seen(t0, "independent-plan")]) == 1, [str(got)]

    def gpt_scan(td, calls, spawn_audit=0, doc=None):
        from ab_ledger_gpt import gpt_source_problems, scan_gpt_rollouts
        rd = os.path.join(td, "g.rollouts")
        os.makedirs(rd, exist_ok=True)
        host = "\n## Skills\n### Available\n- fz-reviewer: d (r0/fz-reviewer/SKILL.md)\n"
        jl(os.path.join(rd, "r.jsonl"), [{"type": "session_meta", "payload": {"id": "s1"}},
                                          {"type": "world_state", "payload": {"state": {"host_skills": {"body": host}}}},
                                          {"type": "turn_context", "payload": {"model": "gpt-6-sol"}}]
           + [{"type": "response_item", "payload": c} for c in calls])
        sc = scan_gpt_rollouts(rd)
        audit = {"mode": "review", "exit": 0, "note": "ok", "timedOut": False, "isolationApplied": True, "spawnAgent": spawn_audit,
                 "hits": [], "inputs": {}, "toolCalls": len(calls), "rollouts": 1, "turnContexts": 1, "wrapperExit": 0}
        base = {"verdict": "approved", "issues": [], "craft": [], "axis_coverage": [], "projectRules": {"rules": [], "conflicts": [], "gaps": []}}
        return sc, gpt_source_problems(audit, dict(base, **(doc or {})), sc)

    @reg
    def r3_s14_r4_006_function_call_arguments():
        # 006 — 인자를 잃은 function_call 을 명령 0 건으로 읽지 않는다(형식 위반)
        td = tempfile.mkdtemp(prefix="abl-")
        try:
            fc = {"type": "function_call", "name": "exec_command", "arguments": json.dumps({"cmd": "cat x"})}
            _, ok_p = gpt_scan(os.path.join(td, "a"), [fc])
            _, bad_p = gpt_scan(os.path.join(td, "b"), [{k: v for k, v in fc.items() if k != "arguments"}])
            return ok_p.get("function_call.arguments") is None and bad_p.get("function_call.arguments") == 1, [str(ok_p), str(bad_p)]
        finally:
            shutil.rmtree(td, ignore_errors=True)

    @reg
    def r3_s14_r4_007_output_item_fields():
        # 007 — 출력 항목에서 판정이 읽는 칸(ruleSource 등)이 빠지면 '규칙 근거 없음' 으로 읽지 않고 형식 위반이다
        td = tempfile.mkdtemp(prefix="abl-")
        try:
            item = {"id": "C1", "ruleSource": "plugin-default", "ruleRef": None, "severity": "major", "craftAxis": "naming",
                    "title": "t", "detail": "d"}
            _, ok_p = gpt_scan(os.path.join(td, "a"), [], doc={"craft": [item]})
            _, bad_p = gpt_scan(os.path.join(td, "b"), [], doc={"craft": [{k: v for k, v in item.items() if k != "ruleSource"}]})
            return "output.craft" not in ok_p and bad_p.get("output.craft") == 1, [str(ok_p), str(bad_p)]
        finally:
            shutil.rmtree(td, ignore_errors=True)

    @reg
    def r3_s14_r4_008_spawn_recount():
        # 008 — 감사 spawnAgent 는 rollout 재계수와 같아야 하고 · 기록하는 spawned 는 재계수만이다
        td = tempfile.mkdtemp(prefix="abl-")
        try:
            sc, ok_p = gpt_scan(os.path.join(td, "a"), [], spawn_audit=0)
            _, bad_p = gpt_scan(os.path.join(td, "b"), [], spawn_audit=3)
            ok = ("audit.spawnAgent≠rollout" not in ok_p and bad_p.get("audit.spawnAgent≠rollout") == 1
                  and agents_record({"gpt_agents": True}, sc, {"spawnAgent": 3}) == {"requested": True, "spawned": 0})
            return ok, [str(ok_p), str(bad_p)]
        finally:
            shutil.rmtree(td, ignore_errors=True)

    @reg
    def r3_s14_r4_009_gpt_home_bad_line():
        # 009 — arm GPT 홈 세션의 파싱 불가 줄을 건너뛰지 않는다. 함수 겹: gpt_home_sessions 가 그 파일을 bad_lines 로 낸다(언제나 돈다)
        # 끝까지 겹: collect → judge 를 지나 그 run 이 빠진다(온전한 세션은 유효 그대로) — tests/ 가 있는 저장소에서만 돌고 그때 faults 가 없으면 실패다
        # (scripts 만 복사한 사본에서는 함수 겹만 잰다 — structure-d selftest-outside-fingerprint)
        from ab_ledger_transcript import gpt_home_sessions
        meta = json.dumps({"type": "session_meta", "payload": {"id": "s1", "cli_version": "0.157.0"}})
        td = tempfile.mkdtemp(prefix="abl-")
        try:
            d = os.path.join(td, "sessions")
            os.makedirs(d)
            with open(os.path.join(d, "good.jsonl"), "w", encoding="utf-8") as fh:
                fh.write(json.dumps({"type": "session_meta", "payload": {"id": "s0"}}) + "\n"
                         + json.dumps({"type": "turn_context", "payload": {"model": "gpt-6-sol", "effort": "xhigh"}}) + "\n")
            with open(os.path.join(d, "bad.jsonl"), "w", encoding="utf-8") as fh:
                fh.write(meta + '\n{"type":"turn_context","payload":\n')
            got = gpt_home_sessions(td) or []
        finally:
            shutil.rmtree(td, ignore_errors=True)
        fn_ok = (sorted((x.get("file"), bool(x.get("bad_lines"))) for x in got if x.get("bad_lines")) == [("bad.jsonl", True)]
                 and [x.get("session") for x in got if not x.get("bad_lines")] == ["s0"])
        tests_dir = os.path.join(os.path.dirname(here), "tests")
        if not os.path.isdir(tests_dir):
            return fn_ok, [f"함수 겹만(tests/ 없음) {got}"]
        sys.path.insert(0, os.path.join(tests_dir, "ab"))
        try:
            import faults
        finally:
            sys.path.pop(0)
        work = tempfile.mkdtemp(prefix="abl-")
        try:
            st = faults.CollectStage(work)
            home = os.path.join(work, "inputs", "B1", "gpt-home", "sessions")
            os.makedirs(home)
            p = os.path.join(home, "r.jsonl")
            with open(p, "w", encoding="utf-8") as fh:
                fh.write(meta + "\n" + json.dumps({"type": "turn_context", "payload": {"model": "gpt-6-sol", "effort": "xhigh"}}) + "\n")
            v_ok, _ = st.verdict()
            with open(p, "w", encoding="utf-8") as fh:
                fh.write(meta + '\n{"type":"turn_context","payload":\n')
            v_bad, _ = st.verdict()
            return fn_ok and (v_ok, v_bad) == ("valid", "excluded"), [f"함수 겹 {fn_ok} · {v_ok} · {v_bad}"]
        finally:
            shutil.rmtree(work, ignore_errors=True)

    @reg
    def r3_s14_gpt_audit_counters_bound():
        # 런처 감사의 계수(rollouts · turnContexts · toolCalls)는 rollout 사본을 다시 센 값과 같아야 한다 — 줄이 빠진 사본을 잡는다(실측 71/71)
        from ab_ledger_gpt import gpt_source_problems, scan_gpt_rollouts
        td = tempfile.mkdtemp(prefix="abl-")
        try:
            rdir = os.path.join(td, "g.rollouts")
            os.makedirs(rdir)
            lines = [{"type": "session_meta", "payload": {"id": "s"}},
                     {"type": "world_state", "payload": {"state": {"host_skills": {"body": "- a: d"}}}},
                     {"type": "turn_context", "payload": {"model": "m"}},
                     {"type": "response_item", "payload": {"type": "custom_tool_call", "name": "exec", "input": "x"}}]
            audit = {"mode": "review", "exit": 0, "note": "ok", "timedOut": False, "isolationApplied": True, "spawnAgent": 0, "hits": [],
                     "inputs": {}, "toolCalls": 1, "rollouts": 1, "turnContexts": 1, "wrapperExit": 0}
            doc = {"verdict": "approved", "projectRules": {"rules": [], "conflicts": [], "gaps": []}}
            jl(os.path.join(rdir, "r.jsonl"), lines)
            clean = gpt_source_problems(audit, doc, scan_gpt_rollouts(rdir))
            jl(os.path.join(rdir, "r.jsonl"), lines[:3])
            drop = gpt_source_problems(audit, doc, scan_gpt_rollouts(rdir))
            return clean == {} and drop.get("audit.toolCalls≠rollout") == 1, [str(clean), str(drop)]
        finally:
            shutil.rmtree(td, ignore_errors=True)

    @reg
    def r3_s14_input_self_hash():
        # `input` 기록은 자기 해시를 싣는다 — 칸이 빠지거나 형이 바뀐 기록(커밋 하나 · clean 형)은 collect 가 입력 기록 없음으로 본다
        from ab_ledger_collect import input_record_ok
        td = tempfile.mkdtemp(prefix="abl-")
        try:
            repo, out = os.path.join(td, "repo"), os.path.join(td, "input.json")
            os.makedirs(repo)
            with open(os.path.join(repo, "a.txt"), "w", encoding="utf-8") as fh:
                fh.write("a\n")
            g = ["git", "-C", repo, "-c", "user.name=t", "-c", "user.email=t@example.com", "-c", "commit.gpgsign=false"]
            for c in (["init", "-q", "-b", "main"], ["add", "-A"], ["commit", "-q", "-m", "x"]):
                subprocess.run(g + c, capture_output=True, check=True)
            p = cli("input", "--root", repo, "--fixture", "fx", "--out", out, "--plugin-root", repo, "--plugin-source", repo)
            if not os.path.isfile(out):
                return False, [p.stdout[-300:], p.stderr[-300:]]
            rec = json.load(open(out, encoding="utf-8"))
            no_commit = dict(rec, commits={})
            flipped = dict(rec, clean="x")
            ok = (p.returncode == PASS and input_record_ok(rec) and not input_record_ok(no_commit) and not input_record_ok(flipped)
                  and not input_record_ok({k: v for k, v in rec.items() if k != "sha256"}))
            return ok, [p.stdout[-200:]]
        finally:
            shutil.rmtree(td, ignore_errors=True)

    @reg
    def r3_s14_snapshot_hash_bound():
        # 상태 스냅샷은 기록한 hash 를 다시 잰다 — 감시 파일 하나 · exists · 감시 이름이 빠지거나 형이 바뀐 스냅샷은 비교하지 않는다
        from ab_ledger_collect import snapshot, snapshot_ok
        td = tempfile.mkdtemp(prefix="abl-")
        try:
            d = os.path.join(td, "mem")
            os.makedirs(d)
            with open(os.path.join(d, "MEMORY.md"), "w", encoding="utf-8") as fh:
                fh.write("m\n")
            snap = snapshot({"repo_agent_memory": d})
            lost = json.loads(json.dumps(snap))
            lost["watch"]["repo_agent_memory"]["files"] = {}
            flip = json.loads(json.dumps(snap))
            flip["watch"]["repo_agent_memory"]["exists"] = "x"
            ok = snapshot_ok(snap) and not snapshot_ok(lost) and not snapshot_ok(flip) and not snapshot_ok(dict(snap, watch="x"))
            return ok, [str(snap)[:160]]
        finally:
            shutil.rmtree(td, ignore_errors=True)

    @reg
    def r3_s14_collect_unrun_on_malformed():
        # 원천 형식이 계측기 가정 밖이라 행을 만들 · 직렬화할 수 없으면 collect 는 UNRUN 이고 원장에 아무것도 쓰지 않는다(예외로 죽지 않는다)
        import argparse
        import contextlib
        import io
        import ab_ledger
        td = tempfile.mkdtemp(prefix="abl-")
        orig = ab_ledger.build_row
        try:
            tr, led = os.path.join(td, "t.jsonl"), os.path.join(td, "ledger.jsonl")
            open(tr, "w", encoding="utf-8").close()
            ab_ledger.build_row = lambda a, dry=False: {"run_id": "X", "x": {1: "a", "b": 2}}   # 정렬 불가 키(형이 뒤집힌 원천 값)
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                rc = ab_ledger.cmd_collect(argparse.Namespace(phase="baseline", transcript=tr, ledger=led, run_id="X", run=1))
            return rc == UNRUN and not os.path.exists(led) and "수집 실패" in buf.getvalue(), [buf.getvalue()[:200]]
        finally:
            ab_ledger.build_row = orig
            shutil.rmtree(td, ignore_errors=True)

    # ── 토큰 · 비용 자 — 줄 반복 · 재개 · compact · 워커 이중 수집 · 5m/1h 와 옛 쓰기 · 여러 모델 · 미등록 단가 · advisor · 판정 ──────
    #   기대값 출처: 손 계산 — 합성 usage × scripts/fz_telemetry_report.py PRICES($/MTok · Opus 5.5 = 입력 4 · 1h 쓰기 8 · 캐시 읽기 0.2 ·
    #   출력 20 · 5m 쓰기 5 · Sonnet 5.5 = 2 · 4 · 0.1 · 10 · 2.5). 예: 첫 셀 16×4 + 600×0.2 + 90×20 = 1984 μ$. 구현 출력을 굳힌 값이 아니다 —
    #   단가 행이 바뀌면 이 셀들이 깨지는 것이 의도다(단가 변경을 원장 계측기 지문과 함께 드러낸다)
    def asst(mid, model, usage, stop="end_turn", content=None):
        return {"type": "assistant", "timestamp": "2026-01-01T00:00:01Z", "requestId": f"req-{mid}",
                "message": {"id": mid, "model": model, "role": "assistant", "stop_reason": stop,
                            "content": content or [{"type": "text", "text": "a"}], "usage": usage}}

    def us(i=0, cr=0, cc=0, o=0, **kw):
        return dict({"input_tokens": i, "cache_read_input_tokens": cr, "cache_creation_input_tokens": cc, "output_tokens": o}, **kw)

    @reg
    def s4_tokens_split_resume_compact():
        # 한 응답의 content block 줄 반복(자리 줄 stop_reason 없음 → 최종 줄) · compact 경계 · 재개 세션이 다시 쓴 줄을 message.id 로
        #   한 번만 센다 — 두 --transcript 를 CLI 로 넘긴다. <synthetic> 줄은 세지 않는다 · stop_reason 줄이 없는 응답은 숫자를 남기되
        #   priced=false(usage_unfinalized) · Lead 파일의 sidechain 줄은 workers 몫이다
        td = tempfile.mkdtemp(prefix="abl-")
        try:
            op = "claude-opus-5-5"
            m1a = asst("m1", op, us(10, 100, 0, 2), stop=None)
            m1b = asst("m1", op, us(10, 100, 0, 40), stop="tool_use",
                       content=[{"type": "tool_use", "id": "tu1", "name": "Read", "input": {}}])
            m2 = asst("m2", op, us(5, 200, 0, 30))
            a, b = os.path.join(td, "a.jsonl"), os.path.join(td, "b.jsonl")
            jl(a, [{"type": "user", "timestamp": "2026-01-01T00:00:00Z", "message": {"role": "user", "content": "go"}}, m1a, m1b,
                   {"type": "system", "subtype": "compact_boundary", "timestamp": "2026-01-01T00:00:02Z"},
                   {"type": "user", "isCompactSummary": True, "message": {"role": "user", "content": "요약"}}, m2])
            jl(b, [m1b, m2, asst("m3", op, us(1, 300, 0, 20)), asst("s1", "<synthetic>", us(0, 0, 0, 0))])
            r = cli("tokens", "--transcript", a, "--transcript", b)
            o = json.loads(r.stdout)
            L = o["lead"]
            ok1 = (r.returncode == 0 and L["messages"] == 3 and L["input"] == 16 and L["cache_read"] == 600 and L["output"] == 90
                   and round(L["usd"] * 1e6) == 1984 and round(o["total_usd"] * 1e6) == 1984 and o["priced"] is True
                   and o["unpriced_reasons"] == [] and o["workers"]["messages"] == 0 and o["tools"]["symbol_calls"] == 0)
            p, sc = os.path.join(td, "p.jsonl"), os.path.join(td, "sc.jsonl")
            jl(p, [asst("p1", op, us(1, 0, 0, 2), stop=None)])
            jl(sc, [m2, dict(asst("w9", op, us(1, 0, 0, 1)), isSidechain=True)])
            t_p, t_sc = token_usage([p]), token_usage([sc])
            ok2 = (t_p["priced"] is False and t_p["unpriced_reasons"] == ["usage_unfinalized"] and t_p["lead"]["output"] == 2
                   and round(t_p["total_usd"] * 1e6) == 44
                   and t_sc["lead"]["messages"] == 1 and t_sc["workers"]["messages"] == 1 and t_sc["priced"] is True)
            return ok1 and ok2, [r.stdout[-400:], r.stderr[-200:], str(t_p), str(t_sc)]
        finally:
            shutil.rmtree(td, ignore_errors=True)

    @reg
    def s4_tokens_workers_dup_ttl_models():
        # 워커 폴더를 두 번(같은 폴더 · 같은 파일의 사본 폴더) 받아도 message.id 로 한 번 · 5m/1h 분할 단가 · [1m] 표기 모델 ·
        #   분할 없는 옛 쓰기(1h 가정 — 숫자는 남기고 priced=false) · 미등록 단가 · 로그 없는 워커 폴더(없음 · 0건 · 못 읽는 파일)는
        #   값이 없는 몫이다 — 그 쪽 값과 total_usd 가 null(0 으로 메우지 않는다)
        td = tempfile.mkdtemp(prefix="abl-")
        try:
            lead = os.path.join(td, "lead.jsonl")
            jl(lead, [asst("l1", "claude-opus-5-5", us(10, 0, 300, 0, cache_creation={"ephemeral_5m_input_tokens": 100,
                                                                                     "ephemeral_1h_input_tokens": 200}))])
            w1, w2, w0, wb = (os.path.join(td, x) for x in ("wf_1", "wf_2", "wf_0", "wf_bad"))
            for d in (w1, w2, w0, os.path.join(wb, "agent-x.jsonl")):
                os.makedirs(d)
            jl(os.path.join(w1, "agent-a.jsonl"), [asst("w1", "claude-sonnet-5-5", us(100, 1000, 0, 50)),
                                                   asst("w2", "claude-sonnet-5-5[1m]", us(0, 0, 0, 10))])
            shutil.copy(os.path.join(w1, "agent-a.jsonl"), os.path.join(w2, "agent-b.jsonl"))
            t = token_usage([lead], [w1, w1 + os.sep, w2])
            ok1 = (t["workers"]["messages"] == 2 and round(t["workers"]["usd"] * 1e6) == 900 and round(t["lead"]["usd"] * 1e6) == 2140
                   and t["lead"]["cache_write_5m"] == 100 and t["lead"]["cache_write_1h"] == 200
                   and round(t["total_usd"] * 1e6) == 3040 and t["priced"] is True)
            old, unk = os.path.join(td, "old.jsonl"), os.path.join(td, "unk.jsonl")
            jl(old, [asst("o1", "claude-opus-5-5", us(0, 0, 50, 0))])
            jl(unk, [asst("u1", "claude-unknown-9", us(1, 0, 0, 1))])
            t_old, t_unk = token_usage([old]), token_usage([unk])
            gone = [token_usage([lead], [d]) for d in (os.path.join(td, "wf_gone"), w0, wb)]
            ok2 = (t_old["lead"]["cache_write_1h"] == 50 and t_old["priced"] is False and t_old["unpriced_reasons"] == ["cache_ttl_assumed"]
                   and round(t_old["total_usd"] * 1e6) == 400
                   and t_unk["priced"] is False and "unpriced_model" in t_unk["unpriced_reasons"] and t_unk["lead"]["messages"] == 1
                   and t_unk["lead"]["usd"] is None and t_unk["total_usd"] is None
                   and [g["unpriced_reasons"] for g in gone] == [["workers_missing"], ["workers_missing"], ["unreadable_files"]]
                   and all(g["workers"]["messages"] is None and g["total_usd"] is None and round(g["lead"]["usd"] * 1e6) == 2140
                           for g in gone))
            return ok1 and ok2, [str(t), str(t_old), str(t_unk)] + [str(g) for g in gone]
        finally:
            shutil.rmtree(td, ignore_errors=True)

    @reg
    def f1208_advisor_without_request_key():
        # 요청 키(message.id · requestId)가 둘 다 없는 응답 줄의 advisor 몫은 어느 요청 것인지 모른다 — 판정 불가
        td = tempfile.mkdtemp(prefix="abu-")
        try:
            it = dict(us(5, 0, 0, 7), type="advisor_message", model="claude-opus-5-5")
            row = asst("m7", "claude-opus-5-5", us(1, 0, 0, 1, iterations=[it]))
            keyed = json.loads(json.dumps(row))
            row.pop("requestId")
            row["message"].pop("id")
            out = []
            for name, r in (("a", row), ("b", keyed)):
                with open(os.path.join(td, name + ".jsonl"), "w", encoding="utf-8") as fh:
                    fh.write(json.dumps(r) + "\n")
                out.append(token_usage([os.path.join(td, name + ".jsonl")]))
            bad = ["usage_malformed" in x["unpriced_reasons"] for x in out]
            return bad == [True, False] and out[0]["priced"] is False, [str(x) for x in out]
        finally:
            shutil.rmtree(td, ignore_errors=True)

    @reg
    def s4_tokens_advisor_symbols_direct():
        # advisor 호출 = server_tool_use 블록 id · usage = iterations 의 advisor_message(줄 반복은 한 번) — total 에 한 번만 더한다.
        #   iterations 가 없으면 advisor_usage_missing(advisor 값 · total null) · iteration 의 분할 없는 캐시 쓰기는 TTL 가정 사유다.
        #   심볼 호출 = Serena 심볼 읽기(is_symbol_call — 비심볼 Serena 도구는 빼고) + codegraph(설치 이름 둘) · 블록 id 당 한 번.
        #   Workflow 밖 직접 하위 에이전트(Agent)는 그 대화록 자기 세션의 <세션>/subagents 폴더를 받아야 센다 — 안 받으면 사유(대화록마다)
        #   usage 가 없는 실제 응답은 usage_missing · 모델 없는 응답은 토큰은 세고 model_missing(합성 응답은 그대로 뺀다)
        td = tempfile.mkdtemp(prefix="abl-")
        try:
            op = "claude-opus-5-5"
            tu = lambda tid, name: {"type": "tool_use", "id": tid, "name": name, "input": {}}   # noqa: E731
            blocks = [{"type": "server_tool_use", "id": "srvtoolu_a", "name": "advisor", "input": {}},
                      tu("t1", "mcp__plugin_fz_serena__find_symbol"), tu("t2", "mcp__codegraph__codegraph_explore"), tu("t3", "Read"),
                      tu("t4", "mcp__serena__activate_project"), tu("t5", "mcp__plugin_cg_codegraph__codegraph_search")]
            it = {"type": "advisor_message", "model": op, "input_tokens": 1000, "output_tokens": 100,
                  "cache_read_input_tokens": 0, "cache_creation_input_tokens": 0}
            seen, miss, ttl = (os.path.join(td, x) for x in ("seen.jsonl", "miss.jsonl", "ttl.jsonl"))
            row = asst("m1", op, us(1, 0, 0, 1, iterations=[it]), stop="tool_use", content=blocks)
            jl(seen, [row, row])
            jl(miss, [asst("m1", op, us(1, 0, 0, 1), stop="tool_use", content=blocks)])
            jl(ttl, [asst("m2", op, us(1, 0, 0, 1, iterations=[dict(it, cache_creation_input_tokens=10)]), stop="tool_use",
                          content=blocks[:1])])
            t, tm, tt = token_usage([seen]), token_usage([miss]), token_usage([ttl])
            A, Am = t["advisor"], tm["advisor"]
            ok1 = (A["calls"] == 1 and A["usage_seen"] == 1 and A["input"] == 1000 and A["output"] == 100
                   and round(A["usd"] * 1e6) == 6000 and t["tools"] == {"symbol_calls": 3, "read_result_tokens": None}
                   and t["lead"]["messages"] == 1 and round(t["total_usd"] * 1e6) == 6024 and t["priced"] is True
                   and Am["calls"] == 1 and Am["usage_seen"] == 0 and Am["input"] is None and Am["usd"] is None
                   and tm["total_usd"] is None and tm["priced"] is False and "advisor_usage_missing" in tm["unpriced_reasons"]
                   and tt["unpriced_reasons"] == ["cache_ttl_assumed"] and round(tt["total_usd"] * 1e6) == 6104)
            dl, sub = os.path.join(td, "dl.jsonl"), os.path.join(td, "dl", "subagents")   # 실제 꼴 <세션>.jsonl · <세션>/subagents/
            os.makedirs(sub)
            jl(dl, [asst("d0", op, us(1, 0, 0, 1), stop="tool_use", content=[tu("ag1", "Agent")])])
            jl(os.path.join(sub, "agent-d.jsonl"), [asst("d1", op, us(2, 0, 0, 2))])
            d_no, d_sub = token_usage([dl]), token_usage([dl], [sub])
            dl2 = os.path.join(td, "dl2.jsonl")
            jl(dl2, [asst("e0", op, us(1, 0, 0, 1), stop="tool_use", content=[tu("ag2", "Agent")])])
            d_two = token_usage([dl, dl2], [sub])   # 두 세션 중 하나의 subagents 만 받았다 — 다른 세션의 직접 호출 비용이 빠진다
            nu, nm = os.path.join(td, "nu.jsonl"), os.path.join(td, "nm.jsonl")
            jl(nu, [asst("u1", op, None), asst("u2", "<synthetic>", None), asst("u3", op, us(1, 0, 0, 1))])
            jl(nm, [asst("v1", None, us(5, 0, 0, 2))])
            t_nu, t_nm = token_usage([nu]), token_usage([nm])
            ab, mm = os.path.join(td, "ab.jsonl"), os.path.join(td, "mm.jsonl")   # GPT review P2 둘 — 칸 빠진 advisor iteration · message 꼴이 다른 응답 줄
            jl(ab, [asst("m3", op, us(1, 0, 0, 1, iterations=[{k: v for k, v in it.items() if k != "input_tokens"}]), stop="tool_use",
                         content=blocks[:1])])
            jl(mm, [asst("h1", op, us(1, 0, 0, 1)), {"type": "assistant", "message": []}])
            t_ab, t_mm = token_usage([ab]), token_usage([mm])
            bad_it = {k: v for k, v in it.items() if k != "input_tokens"}   # GPT validate ISSUE-004 — 같은 응답의 자리 줄 · 최종 줄 중 한쪽만 깨진 advisor iteration
            fb, ib = os.path.join(td, "fb.jsonl"), os.path.join(td, "ib.jsonl")
            jl(fb, [asst("m5", op, us(1, 0, 0, 1, iterations=[it]), stop=None, content=blocks[:1]),
                    asst("m5", op, us(1, 0, 0, 1, iterations=[bad_it]), stop="tool_use", content=blocks[:1])])
            jl(ib, [asst("m6", op, us(1, 0, 0, 1, iterations=[bad_it]), stop=None, content=blocks[:1]),
                    asst("m6", op, us(1, 0, 0, 1, iterations=[it]), stop="tool_use", content=blocks[:1])])
            t_fb, t_ib = token_usage([fb]), token_usage([ib])
            ok2 = (d_no["unpriced_reasons"] == ["direct_subagents_unmeasured"] and d_no["workers"]["usd"] is None
                   and d_no["total_usd"] is None and d_sub["priced"] is True and d_sub["workers"]["messages"] == 1
                   and d_two["priced"] is False and d_two["unpriced_reasons"] == ["direct_subagents_unmeasured"])
            ok3 = (t_nu["unpriced_reasons"] == ["usage_missing"] and t_nu["priced"] is False and t_nu["total_usd"] is None
                   and t_nm["unpriced_reasons"] == ["model_missing"] and t_nm["priced"] is False and t_nm["total_usd"] is None
                   and t_nm["lead"]["output"] == 2)
            ok4 = (t_ab["priced"] is False and "usage_malformed" in t_ab["unpriced_reasons"] and t_ab["advisor"]["usd"] is None
                   and t_ab["total_usd"] is None
                   and t_mm["unpriced_reasons"] == ["usage_malformed"] and t_mm["lead"]["usd"] is None and t_mm["total_usd"] is None
                   and all(x["priced"] is False and "usage_malformed" in x["unpriced_reasons"] and x["advisor"]["usd"] is None
                           and x["total_usd"] is None for x in (t_fb, t_ib)))
            return ok1 and ok2 and ok3 and ok4, [str(t), str(tm), str(tt), str(d_no), str(d_sub), str(d_two), str(t_nu), str(t_nm),
                                                str(t_ab), str(t_mm), str(t_fb), str(t_ib)]
        finally:
            shutil.rmtree(td, ignore_errors=True)

    @reg
    def s4_collect_tokens_verify_rejects_tamper():
        # collect 행에 tokens 가 들고(CollectSpec 그대로 — Lead transcript 하나) · --metric tokens 원천 대조(transcript)가 tokens 값
        #   하나만 바꾼 행을 잡고 품질 판정의 원천 대조는 잡지 않는다 · show 는 tokens 가 있는 행에 줄 하나를 더한다
        import argparse
        import contextlib
        import io
        import ab_ledger
        td = tempfile.mkdtemp(prefix="abl-")
        try:
            tr, led = os.path.join(td, "t.jsonl"), os.path.join(td, "ledger.jsonl")
            jl(tr, [{"type": "user", "timestamp": "2026-01-01T00:00:00Z", "message": {"role": "user", "content": "go"}},
                    asst("m1", "claude-opus-5-5", us(10, 0, 0, 5))])
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                rc = ab_ledger.cmd_collect(argparse.Namespace(ledger=led, workflow="fz-review", arm="B", run=1, order=1,
                                                              phase="baseline", run_id="T1", fixture="fx", transcript=tr))
            if rc != PASS:
                return False, [buf.getvalue()[-300:]]
            row = ab_ledger.load(led)[0]["T1"]
            tag = "원천 불일치 tokens"
            clean = verify_sources(row, ["transcript"])
            forged = json.loads(json.dumps(row))
            forged["tokens"]["lead"]["output"] = 999
            caught = verify_sources(forged, ["transcript"], "tokens")
            quality = verify_sources(forged, ["transcript"])   # 품질 판정 — tokens 값 차이로 무효가 되지 않는다
            shown, plain = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(shown):
                ab_ledger.cmd_show(argparse.Namespace(ledger=led, history=None, metric="tokens"))
            with contextlib.redirect_stdout(plain):
                ab_ledger.cmd_show(argparse.Namespace(ledger=led, history=None, metric=None))
            from ab_ledger_judge import recollect_diff
            import ab_ledger_collect
            old = json.loads(json.dumps(row))
            old.pop("tokens")
            pre, tampered = recollect_diff(old, row)[0], recollect_diff(row, forged)[0]   # 0.67 전 행 · tokens 가 있는 행
            orig = ab_ledger_collect.token_usage

            def boom(*_a, **_k):
                raise RuntimeError("토큰 자 결함")
            ab_ledger_collect.token_usage = boom
            try:
                with contextlib.redirect_stdout(io.StringIO()):
                    rc2 = ab_ledger.cmd_collect(argparse.Namespace(ledger=led, workflow="fz-review", arm="B", run=2, order=2,
                                                                   phase="baseline", run_id="T2", fixture="fx", transcript=tr))
            finally:
                ab_ledger_collect.token_usage = orig
            t2 = ab_ledger.load(led)[0].get("T2", {}).get("tokens") if rc2 == PASS else None
            ok_rv = ("tokens" not in pre and "tokens" in tampered and rc2 == PASS
                     and t2 == {"priced": False, "unpriced_reasons": ["instrument_error:RuntimeError"]})
            ok = (ok_rv and row["tokens"]["lead"]["output"] == 5 and row["tokens"]["priced"] is True
                  and not any(x.startswith(tag) for x in clean) and any(x.startswith(tag) for x in caught)
                  and not any(x.startswith(tag) for x in quality)
                  and "  tokens lead[msgs=1 " in shown.getvalue() and "  tokens " not in plain.getvalue())
            return ok, clean[:3] + caught[:3] + [shown.getvalue()[-300:], str(pre), str(tampered), str((rc2, t2))]
        finally:
            shutil.rmtree(td, ignore_errors=True)

    @reg
    def s4_judge_tokens_noise_first():
        # judge --metric tokens — arm 합 → 노이즈 바닥(B1↔B2) → C↔B 차이 순서 · 노이즈 밖/안 표지 · 순서 효과 경고(교차 아님 ·
        #   캐시 간격 기록 없음 · TTL 미만) · priced=false · tokens 없음 · 유효 run < max(2, min_runs) · 처치 미발동은 UNRUN
        def tk(usd, priced=True):
            side = {"messages": 2, "input": 10, "cache_read": 100, "cache_write_5m": 0, "cache_write_1h": 0, "output": 50}
            return {"lead": dict(side, usd=usd), "workers": dict(side, usd=0.0),
                    "advisor": {"calls": 0, "usage_seen": 0, "input": 0, "output": 0, "usd": 0.0},
                    "tools": {"symbol_calls": 0, "read_result_tokens": None}, "total_usd": usd, "priced": priced,
                    "unpriced_reasons": [] if priced else ["unpriced_model"]}

        def armed(gap=3600, interleave=True):
            spec = ([("B1", "B", 1, 1.0), ("C1", "C", 2, 0.5), ("B2", "B", 3, 1.2), ("C2", "C", 4, 0.6)] if interleave else
                    [("B1", "B", 1, 1.0), ("B2", "B", 2, 1.2), ("C1", "C", 3, 0.5), ("C2", "C", 4, 0.6)])
            t0, rows = datetime.datetime(2026, 1, 1, tzinfo=datetime.timezone.utc), []
            for i, (rid, arm, order, usd) in enumerate(spec):
                r, s = _mk(rid, arm, order)
                st = t0 + datetime.timedelta(seconds=i * (1000 + gap))
                r["wall"].update(start=st.isoformat(), end=(st + datetime.timedelta(seconds=1000)).isoformat())
                r["tokens"] = tk(usd)
                rows.append((r, s))
            return rows

        def jt(rows, phase=None, **kw):
            o = dict({"model": DEFAULT_MODEL, "effort": DEFAULT_EFFORT, "phase": phase, "arm": "C", "release": None,
                      "workflows": ["fz-review"], "min_runs": 2, "runs": 1, "plugin_sha": None, "require": [], "envs": None,
                      "formal": False}, **kw)
            return judge_tokens({r["run_id"]: r for r, _ in rows}, {s["run_id"]: s for _, s in rows}, o)

        rc, out = jt(armed())
        pos = lambda p: next((i for i, x in enumerate(out) if x.startswith(p)), -1)   # noqa: E731
        ab_, nz, cb = pos("  arm B 합"), pos("  노이즈 바닥"), pos("  C↔B 평균 차")
        ok_main = (rc == PASS and -1 < ab_ < nz < cb and "total_usd=2.2 ·" in out[ab_] and "total_usd=0.2 ·" in out[nz]
                   and "total_usd=-0.55(노이즈 밖 · " in out[cb] and not any("순서 효과" in x for x in out))
        bad = armed()
        bad[3][0]["tokens"] = tk(0.6, priced=False)
        rc_p, out_p = jt(bad)
        gone = armed()
        gone[0][0].pop("tokens")
        rc_g, out_g = jt(gone)
        rc_1, out_1 = jt(armed()[:3])
        rc_m, out_m = jt(armed(), min_runs=3)
        cond = armed()
        for r, _ in cond:
            if r["arm"] == "C":
                r["wf"]["runs"] = [{"run_id": r["run_id"], "stage2_skipped": False, "merge_skipped": None}]
        rc_t, out_t = jt(cond)
        ok_unrun = (rc_p == UNRUN and any("arm C: tokens 결함 C2 priced=false" in x for x in out_p) and not any("C↔B" in x for x in out_p)
                    and rc_g == UNRUN and any("tokens 없음" in x for x in out_g)
                    and rc_1 == UNRUN and any("arm C: 유효 run 1 < 2" in x for x in out_1)
                    and rc_m == UNRUN and any("arm B: 유효 run 2 < 3" in x for x in out_m)
                    and rc_t == UNRUN and any("처치 미발동" in x for x in out_t) and not any("C↔B" in x for x in out_t))
        rc_o, out_o = jt(armed(gap=60, interleave=False))
        bare = armed()
        for r, _ in bare:
            r["wall"].pop("start")
        rc_b, out_b = jt(bare)
        rc_base, out_base = jt([x for x in armed() if x[0]["arm"] == "B"], phase="baseline")
        rc_bb, out_bb = jt(armed(), arm="B")   # GPT review P3 — 기준 arm 을 비교 후보로 주면 B↔B 차 0 PASS 가 아니라 UNRUN
        edge = armed()   # GPT review P3 — B 0.1 · 0.3(바닥 0.2) · C 0.4 · 0.4(평균 차 0.2): 같으면 노이즈 안
        for (r, _), u in zip(edge, (0.1, 0.4, 0.3, 0.4)):
            r["tokens"] = tk(u)
        rc_e, out_e = jt(edge)
        nan = armed()   # 손으로 고친 행의 NaN — 정수화 · 비교 전에 미측정으로 거른다(예외 없음)
        nan[0][0]["tokens"] = tk(float("nan"))
        rc_n, out_n = jt(nan)
        ok_warn = (rc_o == PASS and any("번갈아 돌지 않았다" in x for x in out_o) and any("< 캐시 TTL 3600s" in x for x in out_o)
                   and rc_b == PASS and any("간격 기록 없음" in x for x in out_b)
                   and rc_base == PASS and any(x.startswith("  노이즈 바닥") for x in out_base) and not any("C↔B" in x for x in out_base))
        ok_edge = (rc_bb == UNRUN and out_bb and "기준 arm" in out_bb[0]
                   and rc_e == PASS and any("C↔B" in x and "total_usd=0.2(노이즈 안 · 1.0배)" in x for x in out_e)
                   and rc_n == PASS and any("C↔B" in x and "total_usd=unavailable" in x for x in out_n))
        return ok_main and ok_unrun and ok_warn and ok_edge, out + out_p[-2:] + out_t[-2:] + out_o[:3] + out_bb[:1] + out_e[-1:]

    # ── 워크플로 없는 fz-plan · fz-review — 만들지 않은 눈(GPT 검증 호출 · 새 Claude 직접 호출)이 워커 자리다 ─────────────
    def nowf(td, rid, workflow, calls, say="go", lead=True, **kw):
        """워크플로 없는 run 하나를 collect 로 만든다 → (행, 미완주 사유 + AC-1 워커 · advisor 무효 사유 글). calls 는 called · agent 가 낸 사건 묶음이다. lead=False 면 Lead 의 응답이 없다."""
        import argparse
        import contextlib
        import io
        import ab_ledger
        tr, led = os.path.join(td, rid + ".jsonl"), os.path.join(td, "ledger.jsonl")
        jl(tr, [{"type": "user", "timestamp": "2026-01-01T00:00:00Z", "message": {"role": "user", "content": say}}]
           + [e for c in calls for e in c] + [asst(rid + "-end", "claude-opus-5-5", us(10, 0, 0, 5))] * lead)
        with contextlib.redirect_stdout(io.StringIO()):
            ab_ledger.cmd_collect(argparse.Namespace(ledger=led, workflow=workflow, arm="B", run=1, order=1, phase="baseline", run_id=rid,
                                                     fixture="fx", transcript=tr, **kw))
        row = ab_ledger.load(led)[0][rid]
        return row, " | ".join(row["complete"]["why"] + [x for x in row_invalid(row, None, opts()) if "워커" in x])

    def called(tid, name, inp, text, tur=None):
        """Lead 의 도구 호출 하나와 그 결과."""
        r = {"type": "user", "timestamp": "2026-01-01T00:00:02Z", "message": {"content": [{"type": "tool_result", "tool_use_id": tid, "content": text}]}}
        return [asst("m-" + tid, "claude-opus-5-5", us(1, 0, 0, 1), stop="tool_use",
                     content=[{"type": "tool_use", "id": tid, "name": name, "input": inp}]), dict(r, toolUseResult=tur) if tur else r]

    def agent(td, rid, tid, kind, model="claude-opus-5-5", record=True, status="completed", extra=(), more=()):
        """직접 호출 하나 — 기록은 <대화록 이름>/subagents/agent-<id>.jsonl 에 쓴다."""
        if record:
            d = os.path.join(td, rid, "subagents")
            os.makedirs(d, exist_ok=True)
            jl(os.path.join(d, f"agent-{tid}.jsonl"), [dict(asst("s-" + tid, model, us(2, 0, 0, 7), content=[{"type": "text", "text": "a"}, *extra]),
                                                            effort=DEFAULT_EFFORT, isSidechain=True), *more])
        return called(tid, "Agent", {"subagent_type": kind}, "끝", {"status": status, "agentId": tid, "agentType": kind})

    @reg
    def no_workflow_gpt_eye():
        # 성공한 GPT 검증 호출 하나가 눈이다 — 실패한 호출 · 원장 검사(verify-gates)는 눈이 아니고, fz-peer-review 는 워크플로가 있어야 한다
        td = tempfile.mkdtemp(prefix="abl-")
        try:
            out = os.path.join(td, "gpt.md")
            with open(out, "w", encoding="utf-8") as fh:
                fh.write("지적 없음\n")
            gpt = lambda tid, call, text="GATE-PASS text_ok bytes=9": [called(tid, "Bash", {"command": f"bash /p/scripts/{call} --cd /r --out {out}"}, text)]   # noqa: E731
            exec_ = "gpt-exec.sh exec \\\n --output-schema /p/schemas/gpt_review_schema.json"   # 줄 이음
            ok = {n: nowf(td, n, wf, gpt("t" + n, c)) for n, wf, c in (
                ("G1", "fz-review", "gpt-call.sh review"), ("G2", "fz-review", "gpt-call.sh verify"), ("G3", "fz-review", exec_),
                ("G4", "fz-plan", "gpt-call.sh verify-cross"))}
            none = {n: nowf(td, n, wf, gpt("t" + n, *c)) for n, wf, c in (
                ("N1", "fz-review", ("gpt-call.sh verify-gates",)), ("N2", "fz-review", ("gpt-call.sh review", "exit 12")))}
            peer = nowf(td, "W1", "fz-peer-review", gpt("tW1", "gpt-call.sh review"))
            good = all(r["direct"]["eye"]["gpt"] == 1 and "눈의 기록" not in w and "워커" not in w for r, w in ok.values())
            bad = all("만들지 않은 눈의 기록 없음" in w and "AC-1 워커 model unavailable" in w for _, w in none.values())
            return (good and bad and "Workflow 미기동" in peer[1] and peer[0]["direct"]["eye"] is None), \
                [w for _, w in (*ok.values(), *none.values(), peer)]
        finally:
            shutil.rmtree(td, ignore_errors=True)

    @reg
    def no_workflow_plan_phase2_eye():
        # fz-plan 의 Phase 2 는 계획 눈(fz:plan-structure)이 끝까지 본 것으로도 채워진다 — 워커 model · advisor · SC-7 합은 그 기록에서 읽는다
        td = tempfile.mkdtemp(prefix="abl-")
        try:
            PS = "fz:plan-structure"
            one = lambda rid, *a, **kw: nowf(td, rid, "fz-plan", [agent(td, rid, "a" + rid, *a, **kw)])   # noqa: E731
            r_ok, ok = one("P1", PS)
            other = [one("P2", "Explore")[1], one("P3", "fz:review-correctness")[1], one("P4", PS, status="async_launched")[1],
                     nowf(td, "PE", "fz-plan", [called("aPE", "Agent", {"subagent_type": PS}, "API Error: 529", "Error: API Error: 529")])[1]]
            note = {"type": "queue-operation", "operation": "enqueue", "timestamp": "2026-01-01T00:00:03Z", "content":
                    "<task-notification>\n<task-id>aP5</task-id>\n<tool-use-id>aP5</tool-use-id>\n<status>completed</status>\n</task-notification>"}
            bg = nowf(td, "P5", "fz-plan", [agent(td, "P5", "aP5", PS, status="async_launched"), [note]])[1]
            r_lost, lost = one("P6", PS, record=False)
            broken = [one("PB%d" % i, PS, more=[m])[1] for i, m in enumerate(([1], {"type": "assistant"}))]   # 객체가 아닌 줄 · message 없는 응답 줄
            model = one("P7", PS, model="claude-sonnet-5-5")[1]
            adv = one("P8", PS, extra=[{"type": "advisor_tool_result", "tool_use_id": "v1"}])[1]
            both = nowf(td, "P9", "fz-plan", [agent(td, "P9", "aE", "Explore", model="claude-sonnet-5-5"), agent(td, "P9", "aP9", PS)])
            clean = lambda w: "Phase 2" not in w and "눈의 기록" not in w and "워커" not in w   # noqa: E731
            sc7 = lambda r: any("필드 없음" in x for x in crit_sc7([r], [r])[1])   # noqa: E731
            good = (all(clean(w) for w in (ok, bg, both[1])) and all("Phase 2" in w and "만들지 않은 눈의 기록 없음" in w for w in other)
                    and all("눈의 기록을 읽지 못했다 1건" in w for w in (lost, *broken)) and "AC-1 워커 model ['claude-sonnet-5-5']" in model and "워커 advisor 1회" in adv
                    and [r_ok["direct"][k] for k in ("out_tok", "turns", "so_retries")] == [7, 1, 0] and both[0]["direct"]["out_tok"] == 14
                    and both[0]["direct"]["calls"][0]["models"] == {"claude-sonnet-5-5": 1}
                    and not sc7(r_ok) and r_lost["direct"]["out_tok"] is None and sc7(r_lost))
            return good, [ok, bg, both[1], *other, lost, *broken, model, adv, str(r_ok["direct"])]
        finally:
            shutil.rmtree(td, ignore_errors=True)

    @reg
    def direct_subagents_priced():
        # collect 행의 tokens 가 직접 부른 하위 에이전트의 기록 폴더를 센다 — 그 아래 Workflow 폴더와 두 번 세지 않고, 기록이 빠진 호출이 있으면 미측정이다
        td = tempfile.mkdtemp(prefix="abl-")
        try:
            RC = "fz:review-correctness"
            run = lambda rid, *calls: nowf(td, rid, "fz-review", calls)[0]   # noqa: E731
            sub = lambda rid: os.path.join(td, rid, "subagents")   # noqa: E731
            wfd = {rid: os.path.join(sub(rid), "workflows", "wf_x") for rid in ("D3", "D4")}
            for d in wfd.values():
                os.makedirs(d)
                jl(os.path.join(d, "agent-w.jsonl"), [asst("w1", "claude-opus-5-5", us(2, 0, 0, 70))])
            wf = lambda rid: called("w" + rid, "Workflow", {}, "launched", {"status": "async_launched", "runId": "wf_x", "transcriptDir": wfd[rid],   # noqa: E731
                                                                           "workflowName": "review-live"})
            one, none = run("D1", agent(td, "D1", "aD1", RC)), run("D2", agent(td, "D2", "aD2", RC, record=False))
            both, only = run("D3", agent(td, "D3", "aD3", RC), wf("D3")), run("D4", wf("D4"))
            half = run("D5", agent(td, "D5", "aD5", RC), agent(td, "D5", "aD6", RC, record=False))
            tk = lambda r: (r["tokens"]["priced"], r["tokens"]["workers"]["output"], r["tokens"]["unpriced_reasons"])   # noqa: E731
            gone = (False, None, ["direct_subagents_unmeasured"])
            from ab_ledger_collect import source_scope
            listed = [p for n, p, ok in source_scope(one)["original"] if n == "direct_dirs" and ok]
            good = (tk(one) == (True, 7, []) and tk(both) == (True, 77, []) and tk(only) == (True, 70, []) and tk(none) == tk(half) == gone
                    and one["sources"]["direct_dirs"] == listed == [sub("D1")] and only["sources"]["direct_dirs"] == [])
            return good, [str(tk(r)) for r in (one, none, both, only, half)] + [str(one["sources"]["direct_dirs"]), str(listed)]
        finally:
            shutil.rmtree(td, ignore_errors=True)

    # ── fz-commit · fz-pr 와 직접 호출의 나머지 사례는 ab_ledger_selftest_output.py 에 있다(이 파일 1500줄 상한)
    import ab_ledger_selftest_output
    ab_ledger_selftest_output.register(reg, cli, jl, asst, us, opts, nowf, called, agent)
