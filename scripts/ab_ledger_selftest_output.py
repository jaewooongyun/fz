# lint:no-root-anchor — 플러그인 루트를 참조하지 않는다. 형제 모듈 import 만 한다.
"""ab_ledger_selftest_output.py — 산출로 완주를 정하는 워크플로(fz-commit · fz-pr)의 self-test 사례. ab_ledger_selftest_r3.register 가 싣는다(파일 1500줄 상한 때문에 나눴다).

⛔ 계측기 지문(INSTRUMENTS) 밖이다 — self_test 를 정의하지 않고 register 로 사례만 등록한다(structure-d selftest-outside-fingerprint).
"""
from __future__ import annotations

import contextlib
import datetime
import io
import os
import shutil
import subprocess
import tempfile

from ab_ledger_base import FAIL, PASS, UNRUN, iso
from ab_ledger_collect import launcher_records, launcher_unmeasured
from ab_ledger_judge import judge_tokens, row_invalid, verify_sources
from ab_ledger_selftest import _mk, _write_lines

SONNET = "claude-sonnet-5-5"


def register(reg, cli, jl, asst, us, opts, nowf, called, agent):
    def run_of(td, rid, order=1, workflow="fz-commit", new=2, commit=True, fork=(), meta=None, record=True, calls=None, skill=None, say=None, **kw):
        """run 하나를 진짜 collect 로 모아 최소 유효 행에 얹는다 → (행, 점수, 모은 행의 미완주 사유).

        저장소에는 `a` 를 1 에서 new 로 바꾼 미커밋 변경이 있고(new=1 이면 바꾼 것이 없다) commit 이면 그것을 커밋한다. fork 는 fork 기록에 남은
        응답 model 들이다 — 주면 Lead 대화록에는 사람 발화만 남는다(`context: fork` 스킬을 슬래시로 부르면 CLI 가 남기는 꼴). meta 는 그 기록의
        meta 파일에 더할 칸이다(False 면 파일이 없다).
        """
        plug = os.path.join(td, "plug")
        repo, rec, sub = (os.path.join(td, rid, x) for x in ("repo", "input.json", "subagents"))

        def git(d, *c):
            subprocess.run(["git", "-C", d, "-c", "user.name=t", "-c", "user.email=t@example.com", "-c", "commit.gpgsign=false", *c],
                           capture_output=True, check=True)
        os.makedirs(sub)
        for d in (plug, repo):
            if not os.path.isdir(d):
                os.makedirs(d)
                _write_lines(os.path.join(d, "a"), [1])
                git(d, "init", "-q", "-b", "main")
                git(d, "add", "-A")
                git(d, "commit", "-q", "-m", "a")
        _write_lines(os.path.join(repo, "a"), [new])
        cli("input", "--workflow", workflow, "--root", repo, "--fixture", "fx", "--out", rec, "--plugin-root", plug, "--plugin-source", plug)
        if commit and new != 1:
            git(repo, "commit", "-q", "-a", "-m", "b")
        body = [{"type": "user", "isMeta": True, "timestamp": "2026-01-01T00:00:01Z",
                 "message": {"role": "user", "content": f"Base directory for this skill: {plug}/skills/{skill or workflow}"}},
                *(calls or called("c-" + rid, "Bash", {"command": "git add a && git commit -m b"}, "ok"))]
        if fork and record:
            evs = [dict(e, message=dict(e["message"], model=fork[0])) if e["type"] == "assistant" else e for e in body]
            jl(os.path.join(sub, "agent-f1.jsonl"), [dict(e, effort="medium", isSidechain=True) for e in
                                                     evs + [asst(f"f{i}-{rid}", m, us(1, 0, 0, 3)) for i, m in enumerate(fork)]])
            if meta is not False:
                jl(os.path.join(sub, "agent-f1.meta.json"), [dict({"agentType": "general-purpose", "model": fork[0]}, **(meta or {}))])
        # 같은 발화를 CLI 가 적는 두 꼴 — fork 는 친 글 그대로 · 그 밖은 태그로 감싼다
        typed = f"/fz:{workflow} 할인" if fork else (f"<command-message>fz:{workflow}</command-message>\n<command-name>/fz:{workflow}</command-name>\n"
                                                   "<command-args>할인</command-args>")
        got = nowf(td, rid, workflow, [] if fork else [body], say or typed, not fork, input_json=rec, **kw)[0]
        row, score = _mk(rid, rid[0], order, workflow=workflow)
        row.update({k: got[k] for k in ("wf", "direct", "wall", "tokens", "commit", "collect_args") if k in got})
        if fork:
            row["lead"] = dict(got["lead"], cli_versions=row["lead"]["cli_versions"])   # 합성 발화에는 version 칸이 없다
        row["input"]["hash"] = got["input"]["prompt_sha"]
        row["plugin"]["roots"] = got["plugin"]["roots"]
        return row, score, [w for w in got["complete"]["why"] if not w.startswith("종료 스냅샷 없음")]   # 이 셀들이 만들지 않는 증거는 이것 하나다

    def judged(**new):
        """B1 · C1 · B2 · C2 를 모아 토큰으로 판정한다. B 는 Lead 가 직접 돌고 C 는 fork 기록만 남는다 → (exit, 출력, 미완주 사유 전부)."""
        with tempfile.TemporaryDirectory(prefix="abl-") as td:
            runs = [run_of(td, r, i + 1, new=new.get(r, 2), fork=(SONNET,) if r[0] == "C" else ()) for i, r in enumerate(("B1", "C1", "B2", "C2"))]
        rc, out = judge_tokens({r["run_id"]: r for r, _, _ in runs}, {s["run_id"]: s for _, s, _ in runs},
                               opts(phase=None, arm="C", release=None, workflows=["fz-commit"], min_runs=2, runs=1, plugin_sha=None, require=[],
                                    envs=None, formal=False))
        return rc, out, [w for *_, why in runs for w in why]

    @reg
    def commit_tree_same_valid():
        # 네 run 의 커밋 트리가 같으면 유효하다 — 눈 · 워크플로 · 산출물 파일이 없고 C 의 model 이 달라도 무효가 아니며, 그 model 은 출력에 적힌다
        rc, out, why = judged()
        return (rc == PASS and not why and not any("INVALID" in x for x in out) and any("C↔B 평균 차" in x for x in out)
                and any(f"C1={SONNET}/medium" in x for x in out)), why + out

    @reg
    def commit_tree_differs_fails():
        # 트리가 하나만 달라도 비교하지 않는다 — 그 run 만 무효이고 나머지 셋은 남는다
        rc, out, why = judged(C2=3)
        bad = [x for x in out if "INVALID" in x]
        return (rc == UNRUN and not why and len(bad) == 1 and "INVALID C2" in bad[0] and "commit-tree" in bad[0]
                and not any("C↔B" in x for x in out)), why + out

    @reg
    def fork_record_read_as_run():
        # Lead 대화록에 사람 발화만 남은 run 은 플러그인 루트 · 커밋 시각 · 토큰을 fork 기록에서 읽는다. 하나라도 정하지 못하면 사유와 함께 무효다
        with tempfile.TemporaryDirectory(prefix="abl-") as td:
            row, _, why = run_of(td, "F0", fork=(SONNET,))
            read = (not why and row["lead"]["messages"] == 0 and row["plugin"]["roots"] == [os.path.join(td, "plug")] and row["wall"]["total_s"] == 2.0
                    and row["commit"]["new"] == 1 and row["tokens"]["priced"] and row["tokens"]["workers"]["output"] == 4
                    and row["direct"]["fork"] == {"models": {SONNET: 2}, "efforts": {"medium": 2}}
                    and not any("AC-1" in w for w in row_invalid(row, None, opts())))
            forged = (row, dict(row, commit=dict(row["commit"], tree="0" * 40)), dict(row, direct=dict(row["direct"], fork=None)))   # 원천 대조가 두 칸을 다시 잰다
            caught = [[f for f in ("commit", "direct") if any(w.startswith(f"원천 불일치 {f}:") for w in verify_sources(r, ["transcript", "wf-metrics"]))] for r in forged]
            bash = lambda c: called("s", "Bash", {"command": c}, "ok")   # noqa: E731
            failed = bash("git commit -m b")
            failed[1]["message"]["content"][0]["is_error"] = True
            def bg(status="", tid="bg", cmd="git commit -m b"):
                """백그라운드로 띄운 커밋 — 결과(2초)는 접수이고 끝은 완료 알림(9초)이다."""
                got = called(tid, "Bash", {"command": cmd, "run_in_background": True}, "Command running in background with ID: x")
                return got + ([{"type": "queue-operation", "operation": "enqueue", "timestamp": "2026-01-01T00:00:09Z", "content":
                                f"<task-notification>\n<task-id>x</task-id>\n<tool-use-id>{tid}</tool-use-id>\n<status>{status}</status>\n</task-notification>"}] if status else [])
            shapes = {   # 이름: (collect 가 적어야 할 사유 — 없으면 유효한 꼴, run 을 바꾸는 값)
                "전역 옵션을 준 커밋": ((), {"calls": bash("git -C /x -c a.b=c --no-pager commit -m b")}),
                "기록 없음": (("fork 기록도 없다",), {"record": False}),
                "meta 없는 기록": (("fork 기록도 없다",), {"meta": False}),
                "Agent 호출의 기록": (("fork 기록도 없다",), {"meta": {"toolUseId": "t1"}}),
                "커밋 호출 없음": (("커밋 기록 이벤트 없음",), {"calls": bash("git log --grep commit")}),
                "실패한 커밋": (("커밋 기록 이벤트 없음",), {"calls": failed}),
                "끝난 백그라운드 커밋": ((), {"calls": bg("completed")}),
                "실패한 백그라운드 커밋": (("커밋 기록 이벤트 없음",), {"calls": bg("failed")}),
                "완료를 모르는 백그라운드 커밋": (("커밋 기록 이벤트 없음",), {"calls": bash("git commit -m b") + bg()}),
                "안에서 떼어 놓고 끝난 백그라운드 커밋": (("커밋 기록 이벤트 없음",), {"calls": bg("completed", cmd="git commit -m b & sleep 1")}),
                "접수도 알림도 없는 커밋": (("커밋 기록 이벤트 없음",), {"calls": bash("git commit -m b") + bg()[:1]}),
                "접수 글만 남은 백그라운드 커밋": (("커밋 기록 이벤트 없음",), {"calls": called("s", "Bash", {"command": "git commit -m b"}, "Command running in background with ID: x. Output")}),
                "다른 작업을 기다린 커밋": (("커밋 기록 이벤트 없음",), {"calls": bash("sleep 1 & P=$!; git commit -m b & wait $P")}),
                "떼어 놓고 기다린 커밋": ((), {"calls": bash("git commit -m b & P=$!; wait $P")}),
                "커밋 없음": (("새 커밋 없음",), {"commit": False}),
                "입력 변경 없음": (("미커밋 변경이 없었다", "새 커밋 없음"), {"new": 1}),
                "fork 안의 기록 없는 Agent": (("하위 에이전트의 기록이 빠졌다",), {"calls": called("a", "Agent", {"subagent_type": "Explore"}, "끝", {
                    "status": "completed", "agentId": "gone", "agentType": "Explore"}) + bash("git commit -m b")}),
                "다른 스킬": (("fz-commit 를 부른 흔적 없음",), {"skill": "fz-pr", "say": "커밋해줘"})}
            got = {n: run_of(td, f"F{i}", fork=(SONNET,), **kw)[2] for i, (n, (_, kw)) in enumerate(shapes.items(), 1)}
            ended = [run_of(td, f"FE{i}", calls=c)[0]["wall"]["total_s"] for i, c in enumerate((bg("completed"), [bg("completed")[i] for i in (0, 2)]))]   # 둘째는 접수가 빠졌다
            lost = run_of(td, "FL", fork=(SONNET,), **shapes["fork 안의 기록 없는 Agent"][1])[0]["tokens"]   # 부른 자리가 fork 여도 비용은 미측정이다
            mixed = [w for w in row_invalid(run_of(td, "FM", fork=(SONNET, "claude-opus-5-5"))[0], None, opts()) if "AC-1" in w]
        bad = [n for n, (need, _) in shapes.items() if bool(got[n]) != bool(need) or not all(any(x in w for w in got[n]) for x in need)]
        return (read and ended == [9.0, 9.0] and (lost["priced"], lost["unpriced_reasons"]) == (False, ["direct_subagents_unmeasured"]) and caught == [[], ["commit"], ["direct"]] and not bad and len(mixed) == 1 and "하나로 정해지지 않는다" in mixed[0]), [
            str(row["direct"]), str(why), str(caught), f"백그라운드 커밋의 끝 {ended}", str(lost["unpriced_reasons"]), f"어긋난 꼴 {[(n, got[n]) for n in bad]}", *mixed]

    @reg
    def output_exemptions_commit_only():
        # 면제는 fz-commit 에만 있다 — fz-pr 은 깨끗한 입력 · 본문 파일 · 파일 시각이 그대로 필요하고, fz-review 는 같은 꼴의 fork 기록을 run 으로 읽지 않는다
        with tempfile.TemporaryDirectory(prefix="abl-") as td:
            pr = os.path.join(td, "pr-body.md")
            with open(pr, "w", encoding="utf-8") as fh:
                fh.write("## 변경\n")
            os.utime(pr, (1767225602, 1767225602))   # 쓰기 결과의 시각 2026-01-01T00:00:02Z
            wrote = called("w", "Write", {"file_path": pr, "content": "## 변경\n"}, "ok")
            ok = run_of(td, "P0", workflow="fz-pr", fork=(SONNET,), new=1, calls=wrote, artifact=[pr])
            late = dict(ok[0], wall=dict(ok[0]["wall"], mtime_delta_s=None))
            mtime = [any("mtime" in w for w in row_invalid(r, None, opts())) for r in (ok[0], late, dict(late, workflow="fz-commit"))]
            dirty, review = (run_of(td, rid, workflow=wf, fork=(SONNET,), commit=False) for rid, wf in (("P1", "fz-pr"), ("P2", "fz-review")))
            # `input` 의 종료 코드 — 미커밋 변경이 있는 저장소 · 깨끗한 저장소
            codes = [[cli("input", *wf, "--root", os.path.join(td, d), "--fixture", "fx", "--out", os.path.join(td, "i.json"), "--plugin-root", os.path.join(td, "plug"),
                          "--plugin-source", os.path.join(td, "plug")).returncode for wf in ((), ("--workflow", "fz-pr"), ("--workflow", "fz-commit"))]
                     for d in ("P1/repo", "plug")]
        lead = [w for w in row_invalid(review[0], None, opts()) if "AC-1 Lead" in w]
        return (not ok[2] and "commit" not in ok[0] and mtime == [False, True, False] and codes == [[FAIL, FAIL, PASS], [PASS, PASS, FAIL]]
                and all(any(x in w for w in dirty[2]) for x in ("깨끗하지 않았다", "--artifact 없음"))
                and all(any(x in w for w in review[2]) for x in ("깨끗하지 않았다", "--artifact 없음", "만들지 않은 눈의 기록 없음"))
                and len(lead) == 2 and review[0]["plugin"]["roots"] == []), [str(ok[2]), str(mtime), str(codes), str(dirty[2]), str(review[2]), *lead]

    @reg
    def f1383_run_shapes_no_reason():
        # 실행 꼴 넷 — 워크플로 없음(GPT 눈) · 직접 하위 에이전트 · fork 스킬 · 워커 없는 커밋. 모은 행의 무효 사유가 통째로 비어야 표본이 된다(세션 여럿은 chain-ledger 러너가 본다)
        with tempfile.TemporaryDirectory(prefix="abl-") as td:
            out = os.path.join(td, "gpt.md")
            _write_lines(out, ["지적 없음"])
            gpt = called("g", "Bash", {"command": f"bash /p/scripts/gpt-call.sh review --cd /r --out {out}"}, "GATE-PASS text_ok bytes=9")
            rows = {"fork": run_of(td, "F0", fork=(SONNET,)), "커밋": run_of(td, "B0")}
            for rid, calls in (("눈", [gpt]), ("직접", [agent(td, "직접", "d1", "fz:review-correctness"), agent(td, "직접", "d2", "Explore")])):
                got = nowf(td, rid, "fz-review", calls)[0]
                row, score = _mk(rid, "B", 1)
                row.update({k: got[k] for k in ("wf", "direct", "external_mcp", "tokens")})
                row["gpt"].update({k: got["gpt"][k] for k in ("failed", "launcher_failed", "launcher_unmeasured")})   # 배너 · Lead 의 effort 는 합성 사건에 없다
                rows[rid] = (row, score, [w for w in got["complete"]["why"] if "눈" in w or "Workflow" in w])
            why = {n: w + row_invalid(r, s, opts()) + r["tokens"]["unpriced_reasons"] for n, (r, s, w) in rows.items()}
            seen = {n: (bool(r["direct"]["fork"]) if n == "fork" else (r["direct"]["eye"] or {}).get("gpt"), r["tokens"]["workers"]["output"]) for n, (r, _, _) in rows.items()}
        return not any(why.values()) and seen == {"fork": (True, 4), "커밋": (None, 0), "눈": (1, 0), "직접": (0, 14)}, [str(why), str(seen)]

    @reg
    def f1383_unmeasured_is_not_zero():
        # 재지 않은 칸은 unavailable, 잰 0 은 0 으로 나란히 나온다 — 비율 줄에서도 같다
        def line(c_usd):
            rows = []
            for i, rid in enumerate(("B1", "C1", "B2", "C2")):
                row, score = _mk(rid, rid[0], i + 1, workflow="fz-commit")
                usd = 0.2 if rid[0] == "B" else c_usd
                row["tokens"] = {"priced": True, "unpriced_reasons": [], "total_usd": usd, "lead": {"output": 0, "usd": usd, "calls": 1}, "workers": {"output": 0, "usd": 0.0, "calls": 0}}
                rows.append((row, score))
            return judge_tokens({r["run_id"]: r for r, _ in rows}, {s["run_id"]: s for _, s in rows},
                                opts(phase=None, arm="C", release=None, workflows=["fz-commit"], min_runs=2, runs=1, plugin_sha=None, require=[], envs=None, formal=False))[1]
        zero, nan = line(0.0), line(float("nan"))
        arm, diff = (next((x for x in out if x.lstrip().startswith(head)), "") for out, head in ((zero, "arm C 합"), (nan, "C↔B 평균 차")))
        return ("total_usd=0 " in arm and "advisor.usd=unavailable" in arm and "total_usd=unavailable" in diff and "workers.usd=0" in diff
                and not any("미측정" in x for x in zero + nan)), [arm, diff]

    @reg
    def slash_prompt_keeps_pasted():
        # 감싸개만 벗긴다 — 인자가 같고 붙여 넣은 글만 다른 두 입력은 다른 발화고, 감싸 적은 꼴과 친 글 그대로 적은 꼴은 같은 발화다
        from ab_ledger_transcript import slash_prompt
        wrap = "<command-message>fz:fz-commit</command-message>\n<command-name>/fz:fz-commit</command-name>\n<command-args>할인</command-args>"
        paste = '\n<pasted_content id="1">\n%s\n</pasted_content>'
        got = [slash_prompt(x) for x in (wrap, wrap + paste % "a", wrap + paste % "b", "/fz:fz-commit 할인" + paste % "a", "할인 붙여줘")]
        # 붙여 넣은 글 · 사람의 말이 인용한 같은 태그는 감싸개가 아니다
        quoted = [slash_prompt(x) for x in (wrap + paste % "<command-message>a</command-message>", wrap + paste % "<command-message>b</command-message>",
                                            wrap + "\n<command-message>a</command-message>", "로그에 " + wrap)]
        return (got[0] == "/fz:fz-commit 할인" and len(set(got[:3] + quoted)) == 7 and got[1] == got[3] and got[4] == "할인 붙여줘"
                and quoted[3] == "로그에 " + wrap), got + quoted

    @reg
    def direct_calls_without_id_or_outside_input():
        # 결과에 에이전트 id 가 없는 호출 — 기록 옆 meta 로 찾고, 못 찾으면 띄우기 전에 거부됐다고 적힌 것만 뺀다. 직접 부른 에이전트의 외부 MCP 도 함께 센다
        RC = "fz:review-correctness"
        with tempfile.TemporaryDirectory(prefix="abl-") as td:
            def run(rid, *calls, meta=None):
                sub = os.path.join(td, rid, "subagents")
                got = [agent(td, rid, "e" + rid, RC), *calls]
                if meta is not None:
                    agent(td, rid, "m" + rid, "Explore")
                    jl(os.path.join(sub, f"agent-m{rid}.meta.json"), [{"agentType": "Explore", "toolUseId": meta}])
                return nowf(td, rid, "fz-review", got)[0]
            open_ = called("o", "Agent", {"subagent_type": "Explore"}, "")[:1]   # 결과가 없는 호출
            refused = called("r", "Agent", {"subagent_type": "nope"}, "Agent type 'nope' not found")
            refused[1]["message"]["content"][0]["is_error"] = True
            died = called("d", "Agent", {"subagent_type": "Explore"}, "API Error: 529", "Error: API Error: 529")
            died[1]["message"]["content"][0]["is_error"] = True
            api = called("t", "Agent", {"subagent_type": "Explore"}, "<tool_use_error>API Error: 529</tool_use_error>")   # 오류 태그가 있어도 거부가 아니다
            api[1]["message"]["content"][0]["is_error"] = True
            denied = [called("p", "Agent", {"subagent_type": "Explore"}, f"Permission to use {x} has been denied") for x in ("Agent", "Bash")]   # 뒤는 에이전트가 부른 도구의 거부다
            for x in denied:
                x[1]["message"]["content"][0]["is_error"] = True
            rows = [run("QC", denied[0]), run("QD", denied[1]), run("Q1", open_), run("Q2", refused), run("Q3", died, meta="d"), run("Q4", open_, meta="o"), run("Q6", died), run("Q7", open_, meta=["o"]), run("Q9", api), run("QB", called("", "Agent", {"subagent_type": "Explore"}, "")[:1], meta="")]
            alone = nowf(td, "QA", "fz-review", [refused])[0]["tokens"]["priced"]   # 거부된 호출뿐인 세션 — subagents 폴더가 없는 것이 맞다
            tk = [(r["tokens"]["priced"], r["tokens"]["workers"]["output"], r["external_mcp"]["unmeasured"]) for r in rows]
            ext = [{"type": "tool_use", "id": "x1", "name": "mcp__context7__query-docs", "input": {}}]
            back = {"type": "user", "timestamp": "2026-01-01T00:00:03Z", "isSidechain": True,
                    "message": {"content": [{"type": "tool_result", "tool_use_id": "x1", "content": "문서"}]}}
            mcp = nowf(td, "Q5", "fz-review", [agent(td, "Q5", "eQ5", RC, extra=ext, more=[back])])[0]["external_mcp"]
            # 0줄 로그는 호출 0 을 잰 것이 아니다 — 직접 호출 · Workflow 워커가 같다
            blank = [agent(td, "Q8", "eQ8", RC), agent(td, "Q8", "zQ8", "Explore")]
            jl(os.path.join(td, "Q8", "subagents", "agent-zQ8.jsonl"), [])
            blank.append(agent(td, "Q8", "yQ8", "Explore"))   # 합성 응답뿐인 기록도 모델이 답한 것이 아니다
            mute = [asst("w", "<synthetic>", us(0, 0, 0, 0))]
            jl(os.path.join(td, "Q8", "subagents", "agent-yQ8.jsonl"), mute)
            empty = nowf(td, "Q8", "fz-review", blank)[0]["external_mcp"]["unmeasured"]
            from ab_ledger_collect import wf_summary
            wfs = []
            for name, evs in (("full", [asst("w", SONNET, us(1, 0, 0, 1))]), ("blank", []), ("mute", mute)):
                os.makedirs(os.path.join(td, name))
                jl(os.path.join(td, name, "agent-w.jsonl"), evs)
                wfs.append(wf_summary(os.path.join(td, name))["mcp_unmeasured"])
        gone = (False, None, ["Explore"])
        return (tk == [(True, 7, []), gone, gone, (True, 7, []), (True, 14, []), (True, 14, []), gone, gone, gone, gone] and alone and (mcp["calls"], mcp["returned"]) == (1, 1)
                and sorted(empty) == ["yQ8", "zQ8"] and wfs == [False, True, True]), [str(tk), str(mcp), str(empty), str(wfs)]

    @reg
    def detached_commit_end_needs_its_own_wait():
        # 떼어 놓은 커밋은 그 작업을 기다린 명령에서만 끝 시각을 안다 — 다른 번호를 기다린 `wait` 는 커밋의 끝이 아니다
        from ab_ledger_transcript import _commit_detached
        known = ["git commit -m x", "git commit -m x && echo ok", "sleep 5 & git commit -m x", "git commit -m x & wait", "git commit -m x & wait $!",
                 "(git add a && git commit -m x) > l 2>&1 & P=$!; echo $P; wait $P", "git commit -m x & P=$!; wait \"${P}\"", "git commit -m x & export P=$!; wait \"$P\"", "sleep 1 & P=$!; git commit -m x & Q=$!; wait $P $Q"]
        lost = ["git commit -m x &", "(git commit -m x) > l 2>&1 & echo $!", "git commit -m a & git commit -m b", "wait; git commit -m a &", "{ git add a; git commit -m x; } &",
                "sleep 1 & P=$!; git commit -m x & wait $P", "git commit -m x & sleep 1 & wait $!", "git commit -m x & wait 123", "git commit -m x & echo P=$!; wait $P"]
        got = [c for c in known if _commit_detached(c)] + [c for c in lost if not _commit_detached(c)]
        return not got, got

    @reg
    def independent_review_is_an_eye():
        # `independent-review` 는 정식 GPT 리뷰를 대신한다 — 이 세션이 부른 성공한 호출 줄이 있어야 눈이고, 독립 플랜 · 실패 · 줄 없음 · 다른 세션 · 부른 세션을 모르거나 꼴이 틀린 줄 · 피어 리뷰는 아니다. 같은 stem 으로 다시 불러 감사가 덮여도 호출마다 센다
        with tempfile.TemporaryDirectory(prefix="abl-") as td:
            def run(rid, mode, code, caller="mine", events=True, kind=None):
                logs = os.path.join(td, rid + "-gpt")
                os.makedirs(logs)
                if mode:
                    codes = code if isinstance(code, list) else [code]
                    jl(os.path.join(logs, "C-1.audit.json"), [{"mode": mode, "exit": codes[-1]}])
                    jl(os.path.join(logs, "C-1.calls.jsonl"), [{"call": f"{rid}-{i}", "kind": kind or "independent-" + mode, "callerSession": caller, "begin": 1767225601,
                                                               "at": 1767225601.5, "exit": c, "banner": ""} for i, c in enumerate(codes)])
                art = os.path.join(td, rid + ".md")
                _write_lines(art, ["지적 없음"])
                os.utime(art, (1767225602, 1767225602))
                calls = [dict(e, sessionId="mine") if events else e for e in called("w" + rid, "Write", {"file_path": art, "content": "지적 없음\n"}, "ok")]
                r, why = nowf(td, rid, "fz-review", [calls], gpt_log_dir=[logs, logs], artifact=[art])
                return r["direct"]["eye"]["gpt"], "만들지 않은 눈의 기록 없음" in why
            got = [run("L1", "review", 0), run("L2", "review", 12), run("L3", "plan", 0), run("L4", None, 0), run("L5", "review", 0, caller="other"),
                   run("L6", "review", 0, caller=None, events=False), run("L7", "review", 0, kind="peer-independent-review"), run("L8", "review", 0, caller=["mine"]), run("L9", "review", [0, 12]), run("L10", "review", [0, 0])]
        return got == [(1, False)] + [(0, True)] * 7 + [(1, False), (2, False)], [str(got)]

    @reg
    def launcher_audit_ok():
        # ⛔ 성공은 감사 exit 0 뿐 — 깨진 JSON · 객체가 아닌 JSON · 종료 코드가 정수가 아닌 것은 읽지 못한 기록이라 짝지을 후보에 넣지 않는다. 감사는 한 번만 연다
        td = tempfile.mkdtemp(prefix="abl-")
        try:
            for name, body in [("a", '{"exit": 0, "note": "ok"}'), ("b", '{"exit": 15, "note": "격리 미적용"}'),
                               ("c", '{"exit": 0'), ("d", "[0]"), ("e", '{"exit": false}')]:
                with open(os.path.join(td, name + ".audit.json"), "w", encoding="utf-8") as fh:
                    fh.write(body)
            err = io.StringIO()
            with contextlib.redirect_stderr(err):
                rows = launcher_records([td])
            call = {"mode": "review", "kind": None, "session": None, "launch": iso(datetime.datetime.fromtimestamp(rows[0]["at"] - 5, datetime.timezone.utc)),
                    "done": iso(datetime.datetime.fromtimestamp(rows[0]["at"] + 5, datetime.timezone.utc)), "completed": True}
            got = [(os.path.basename(r["path"])[0], r["ok"]) for r in rows], err.getvalue().count("읽지 못했다"), launcher_unmeasured([call] * 3, rows)
            return got == ([("a", True), ("b", False)], 3, 1), [str(got)]
        finally:
            shutil.rmtree(td, ignore_errors=True)
