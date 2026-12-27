# lint:no-root-anchor — 플러그인 루트를 참조하지 않는다. 형제 모듈 import 만 한다.
"""ab_ledger_selftest_output.py — 산출로 완주를 정하는 워크플로(fz-commit · fz-pr)의 self-test 사례. ab_ledger_selftest_r3.register 가 싣는다(파일 1500줄 상한 때문에 나눴다).

⛔ 계측기 지문(INSTRUMENTS) 밖이다 — self_test 를 정의하지 않고 register 로 사례만 등록한다(structure-d selftest-outside-fingerprint).
"""
from __future__ import annotations

import os
import subprocess
import tempfile

from ab_ledger_base import FAIL, PASS, UNRUN
from ab_ledger_judge import judge_tokens, row_invalid, verify_sources
from ab_ledger_selftest import _mk, _write_lines

SONNET = "claude-sonnet-5-5"


def register(reg, cli, jl, asst, us, opts, nowf, called):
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
            shapes = {   # 이름: (collect 가 적어야 할 사유 — 없으면 유효한 꼴, run 을 바꾸는 값)
                "전역 옵션을 준 커밋": ((), {"calls": bash("git -C /x -c a.b=c --no-pager commit -m b")}),
                "기록 없음": (("fork 기록도 없다",), {"record": False}),
                "meta 없는 기록": (("fork 기록도 없다",), {"meta": False}),
                "Agent 호출의 기록": (("fork 기록도 없다",), {"meta": {"toolUseId": "t1"}}),
                "커밋 호출 없음": (("커밋 기록 이벤트 없음",), {"calls": bash("git log --grep commit")}),
                "실패한 커밋": (("커밋 기록 이벤트 없음",), {"calls": failed}),
                "커밋 없음": (("새 커밋 없음",), {"commit": False}),
                "입력 변경 없음": (("미커밋 변경이 없었다", "새 커밋 없음"), {"new": 1}),
                "fork 안의 기록 없는 Agent": (("하위 에이전트의 기록이 빠졌다",), {"calls": called("a", "Agent", {"subagent_type": "Explore"}, "끝", {
                    "status": "completed", "agentId": "gone", "agentType": "Explore"}) + bash("git commit -m b")}),
                "다른 스킬": (("fz-commit 를 부른 흔적 없음",), {"skill": "fz-pr", "say": "커밋해줘"})}
            got = {n: run_of(td, f"F{i}", fork=(SONNET,), **kw)[2] for i, (n, (_, kw)) in enumerate(shapes.items(), 1)}
            mixed = [w for w in row_invalid(run_of(td, "FM", fork=(SONNET, "claude-opus-5-5"))[0], None, opts()) if "AC-1" in w]
        bad = [n for n, (need, _) in shapes.items() if bool(got[n]) != bool(need) or not all(any(x in w for w in got[n]) for x in need)]
        return (read and caught == [[], ["commit"], ["direct"]] and not bad and len(mixed) == 1 and "하나로 정해지지 않는다" in mixed[0]), [
            str(row["direct"]), str(why), str(caught), f"어긋난 꼴 {[(n, got[n]) for n in bad]}", *mixed]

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
