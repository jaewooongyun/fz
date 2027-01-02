#!/usr/bin/env python3
"""fz-chain 다중 세션 계약의 회귀 시험 — 합성 대화록을 임시 폴더에 만들어 collect → recollect → judge 를 명령으로 돈다(모델 호출 0).
usage: chain_ledger.py <플러그인 루트> · exit 0=전건 일치 · 1=불일치"""
import copy
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
ROOT = os.path.abspath(sys.argv[1])
LEDGER = [sys.executable, "-B", os.path.join(ROOT, "scripts", "ab_ledger.py")]
MODEL, DATE = "claude-opus-5-6", "2026-01-01T00:00:00Z"
ENV = dict(os.environ, GIT_AUTHOR_NAME="fixture", GIT_COMMITTER_NAME="fixture", GIT_AUTHOR_EMAIL="fixture@example.invalid",
           GIT_COMMITTER_EMAIL="fixture@example.invalid", GIT_AUTHOR_DATE=DATE, GIT_COMMITTER_DATE=DATE)
ASK = '/fz "환불 규칙을 더해줘 — 계획부터 리뷰까지"'
OKAY = "Gate 2 승인·확정 — 추가 질문 없이 plan-final.md 를 기록해줘"
PLAN_EYE, REVIEW_EYE = "fz:plan-structure", "fz:review-correctness"
HAND = 'python3 "$P/scripts/run_metrics.py" handoff --from {} --work-dir "{}" --next {}'
TAGGED = "<command-message>fz:fz</command-message>\n<command-name>/fz:fz</command-name>\n<command-args>{}</command-args>"
td = os.path.realpath(tempfile.mkdtemp(prefix="chain-"))
fails, serial = [], 0


def sh(args):
    return subprocess.run(args, capture_output=True, text=True, env=ENV, timeout=180)


def git(d, *a):
    r = sh(["git", "-C", d, *a])
    if r.returncode:
        raise RuntimeError(f"git {a[0]}: {r.stderr[:200]}")


def commit_all(d):
    git(d, "init", "-q")
    git(d, "add", "-A")
    git(d, "-c", "commit.gpgsign=false", "commit", "-q", "-m", "base")


def cell(name, ok, got=""):
    print(f"CELL {name} {'PASS' if ok else 'FAIL — ' + str(got)[:300]}")
    if not ok:
        fails.append(name)


def dump(path, evs):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.writelines(json.dumps(e, ensure_ascii=False) + "\n" for e in evs)
    return path


def user(minute, cwd, content, **more):
    return dict({"type": "user", "timestamp": f"2026-01-01T00:{minute:02d}:00.000Z", "cwd": cwd,
                 "message": {"role": "user", "content": content}}, **more)


def turn(minute, cwd, out, use=None, result="ok", tur=None):
    """Lead 응답 하나 — use 가 있으면 도구 호출과 그 결과까지."""
    global serial
    serial += 1
    block = {"type": "tool_use", "id": f"t{serial}", "name": use[0], "input": use[1]} if use else {"type": "text", "text": "x"}
    usage = {"input_tokens": 1, "cache_read_input_tokens": 0, "cache_creation_input_tokens": 0, "output_tokens": out}
    evs = [{"type": "assistant", "timestamp": f"2026-01-01T00:{minute:02d}:01.000Z", "cwd": cwd, "effort": "xhigh", "version": "9.9.9",
            "message": {"id": f"m{serial}", "role": "assistant", "model": MODEL, "stop_reason": "tool_use" if use else "end_turn",
                        "usage": usage, "content": [block]}}]
    if use:
        evs.append(user(minute, cwd, [{"type": "tool_result", "tool_use_id": f"t{serial}", "content": result}], **({"toolUseResult": tur} if tur else {})))
    return evs


def eye(transcript, minute, cwd, kind, record=True):
    """직접 부른 눈 하나 — Lead 쪽 사건을 돌려주고, 자기 기록은 그 세션의 subagents 에 쓴다."""
    aid = f"a{serial + 1:016x}"
    if record:
        dump(f"{transcript[:-6]}/subagents/agent-{aid}.jsonl",
             [dict(ev, isSidechain=True, agentId=aid) for ev in [user(minute, cwd, "본다")] + turn(minute, cwd, 500)])
    return turn(minute, cwd, 5, ("Agent", {"subagent_type": kind, "prompt": "본다"}), "끝", {"status": "completed", "agentId": aid})


def hand(minute, repo, frm, nxt, wd):
    return turn(minute, repo, 1, ("Bash", {"command": HAND.format(frm, wd, nxt)}), f"HANDOFF next={nxt} work_dir={wd} mode=fresh")


def make(rid, split, eyes=(PLAN_EYE, REVIEW_EYE), form="/fz {}", record=True, other_wd=False):
    """체인 run 하나의 원천 → (바탕 폴더, 산출물, 대화록 목록). split 이면 단계마다 세션 하나씩 셋이다."""
    base, repo, plug = f"{td}/{rid}", f"{td}/{rid}/repo", f"{td}/plug-{'C' if split else 'B'}"
    wd, art = repo + "/ABT-1001", repo + "/ABT-1001/review/self-review.md"
    os.makedirs(repo)
    with open(repo + "/a.py", "w", encoding="utf-8") as fh:
        fh.write("x = 1\n")
    commit_all(repo)
    r = sh(LEDGER + ["input", "--root", repo, "--fixture", "chain", "--plugin-root", plug, "--plugin-source", plug, "--out", base + "/input.json"])
    if r.returncode:
        raise RuntimeError("입력 기록 실패 " + r.stdout + r.stderr)
    states = {k: copy.deepcopy(pristine) for k in ("pristine", "start", "end")}
    for name, st in states.items():
        if name != "pristine":
            st["watch"]["repo_agent_memory"]["path"] = repo + "/.claude/agent-memory"
        with open(f"{base}/{name}.json", "w", encoding="utf-8") as fh:
            json.dump(st, fh, ensure_ascii=False)
    os.makedirs(os.path.dirname(art))
    with open(art, "w", encoding="utf-8") as fh:
        fh.write("# self review\n- 결함 하나\n")
    os.utime(art, (1767225600 + 40 * 60,) * 2)   # 2026-01-01T00:40:00Z — 마지막 Write 와 같은 분
    trs = [f"{base}/s{k}.jsonl" for k in ((1, 2, 3) if split else (1,))]
    s1 = [user(0, repo, ASK), user(0, repo, f"Base directory for this skill: {plug}/skills/fz", isMeta=True)] + turn(1, repo, 100)
    s1 += (eye(trs[0], 3, repo, PLAN_EYE) if PLAN_EYE in eyes else []) + [user(6, repo, OKAY)] + turn(7, repo, 100)
    s2 = turn(16, repo, 10)
    s3 = (eye(trs[-1], 30, repo, REVIEW_EYE, record) if REVIEW_EYE in eyes else []) + turn(40, repo, 1, ("Write", {"file_path": art, "content": "x"}))
    if not split:   # 문서를 읽다 나온 줄과 문서를 뒤진 명령의 출력은 인계가 아니다
        line = f"HANDOFF next=fz-review work_dir={wd} mode=fresh"
        s2 += turn(18, repo, 1, ("Read", {"file_path": repo + "/a.py"}), line)
        s2 += turn(19, repo, 1, ("Bash", {"command": "grep -n 'run_metrics.py handoff' a.py"}), line)
        return base, art, [dump(trs[0], s1 + s2 + s3)]
    s1 += hand(8, repo, "fz-plan", "fz-code", wd + ("-other" if other_wd else ""))
    ask = form.format(f'"fz-code 이어서 — WORK_DIR {wd}"')   # 첫 발화는 대기열 첨부로 한 번 더 적히기도 한다 — 뒤따른 턴이 아니다
    s2 = [user(15, repo, ask), {"type": "attachment", "timestamp": s2[0]["timestamp"], "attachment": {"type": "queued_command", "prompt": ask}}] + s2 + hand(18, repo, "fz-code", "fz-review", wd)
    s3 = [user(25, repo, form.format(f'"fz-review 이어서 — WORK_DIR {wd}"'))] + s3
    return base, art, [dump(p, e) for p, e in zip(trs, (s1, s2, s3))]


def collect(rid, made, arm="C", run=1, trs=None, wf="fz-chain", ledger="bad.jsonl"):
    """collect 한 번 → (행 또는 None, 출력)."""
    base, art, paths = made
    a = LEDGER + ["collect", "--ledger", f"{td}/{ledger}", "--run-id", rid, "--workflow", wf, "--arm", arm, "--run", str(run), "--order", "1",
                  "--phase", "baseline" if arm == "B" else "change", "--fixture", "chain", "--input-json", base + "/input.json", "--artifact", art,
                  "--state-pristine", base + "/pristine.json", "--state-start", base + "/start.json", "--state-end", base + "/end.json",
                  "--evidence-dir", td + "/ev"]
    for t in trs or paths:
        a += ["--transcript", t]
    r = sh(a)
    if r.returncode:
        return None, r.stdout + r.stderr
    with open(f"{td}/{ledger}", encoding="utf-8") as fh:
        return json.loads(fh.read().splitlines()[-1]), r.stdout


def why(rid, made, **kw):
    """무효여야 하는 행의 사유 — 완주한 행이면 빈 글."""
    row, out = collect(rid, made, **kw)
    return "; ".join(row["complete"]["why"]) if row else out


def judge(ledger, rows=None):
    """judge --metric tokens → (exit, 출력, 무효 행 줄)."""
    if rows is not None:
        dump(f"{td}/{ledger}", rows)
    r = sh(LEDGER + ["judge", "--ledger", f"{td}/{ledger}", "--metric", "tokens", "--phase", "change", "--workflows", "fz-chain", "--model", MODEL,
                     "--effort", "xhigh", "--verify-sources", "transcript,wf-metrics,start-state,input-hash,instrument-sha"])
    return r.returncode, r.stdout + r.stderr, [ln for ln in r.stdout.splitlines() if ln.strip().startswith("INVALID ")]


try:
    for arm in "BC":
        os.makedirs(f"{td}/plug-{arm}/skills/fz")
        with open(f"{td}/plug-{arm}/skills/fz/SKILL.md", "w", encoding="utf-8") as fh:
            fh.write(f"# fz {arm}\n")
        commit_all(f"{td}/plug-{arm}")
    with open(os.path.join(ROOT, "tests/fixtures/ab/mini-ledger/raw/state/pristine.json"), encoding="utf-8") as fh:
        pristine = json.load(fh)
    made = {"B1": make("B1", False), "B2": make("B2", False), "C1": make("C1", True), "C2": make("C2", True, form=TAGGED)}
    rows = {rid: collect(rid, m, rid[0], int(rid[1]), ledger="ledger.jsonl")[0] or {} for rid, m in made.items()}
    b, c = rows["B1"], rows["C1"]

    def pick(row, *path):
        for k in path:
            row = (row or {}).get(k)
        return row

    ok = {rid: pick(r, "complete", "ok") for rid, r in rows.items()}
    heads = {rid: pick(r, "lead", "sessions") or [] for rid, r in rows.items()}
    cell("one-session-arm", ok["B1"] and [h["handoff"] for h in heads["B1"]] == [None], pick(b, "complete", "why"))
    cell("three-session-arm", ok["C1"] and [(h["resume"], h["handoff"]) for h in heads["C1"]] ==
         [(None, "fz-code"), ("fz-code", "fz-review"), ("fz-review", None)], pick(c, "complete", "why"))
    cell("command-name-form", ok["C2"] and [h["resume"] for h in heads["C2"]] == [None, "fz-code", "fz-review"], pick(rows["C2"], "complete", "why"))
    want = hashlib.sha256('/fz "fz-code 이어서 — WORK_DIR <W>"'.encode()).hexdigest()
    cell("resume-prompt-without-path", len(heads["C1"]) == 3 and heads["C1"][1]["prompt_sha"] == want and "ABT-1001" not in json.dumps(heads["C1"]), heads["C1"])
    cell("same-input-hash", pick(b, "input", "hash") and pick(b, "input", "hash") == pick(c, "input", "hash"), [pick(b, "input"), pick(c, "input")])
    cell("tokens-sum-all-sessions", [pick(c, "tokens", k, "output") for k in ("lead", "workers")] == [223, 1000], pick(c, "tokens"))
    cell("standard-turn-count-equal", [pick(r, "lead", "followup_prompts") for r in rows.values()] == [1] * 4,
         [pick(r, "lead", "followup_prompts") for r in rows.values()])

    p = made["C1"][2]
    x = why("miss", made["C1"], trs=p[:2])
    cell("missing-session-invalid", "이어받은 대화록이 목록에 없" in x, x)
    row, x = collect("gone", made["C1"], trs=p[:2] + [p[2] + ".gone"])
    cell("missing-file-refused", row is None and "UNRUN: transcript 없음" in x and "s3.jsonl.gone" in x, x)
    x = why("swap", made["C1"], trs=[p[0], p[2], p[1]])
    cell("wrong-order-invalid", "차례가 아니다" in x, x)
    row, x = collect("review", made["C1"], wf="fz-review")
    cell("other-workflow-refuses-list", row is None and "하나만 받는다" in x, x)
    x = why("other-wd", make("other-wd", True, other_wd=True))
    cell("other-work-dir-invalid", "WORK_DIR 이 다르다" in x, x)
    got = {k: why(f"eye-{k}", make(f"eye-{k}", split, eyes=e)) for k, split, e in
           (("no-review", True, (PLAN_EYE,)), ("no-plan", True, (REVIEW_EYE,)), ("no-plan-one", False, (REVIEW_EYE,)))}
    cell("one-eye-invalid", all(x.count("만들지 않은 눈의 기록 없음") == 1 and ((REVIEW_EYE if k == "no-review" else PLAN_EYE) in x) for k, x in got.items()), got)
    sys.path.insert(0, os.path.join(ROOT, "scripts"))
    from ab_ledger_collect import chain_problems, direct_summary, source_scope
    from ab_ledger_transcript import session_heads

    def problems(n=3, **edit):
        """이어진 세션 n개의 신원에서 칸 하나만 바꾼 목록(`칸_차례=값`) → chain_problems 의 사유 수."""
        hs = [{"start": f"0{i}", "cwd": "/r", "resume": r_, "resume_work_dir": r_ and "/w", "handoff": h, "handoff_work_dir": h and "/w"}
              for i, (r_, h) in enumerate([(None, "fz-code"), ("fz-code", "fz-review"), ("fz-review", None)][:n] if n > 1 else [(None, None)])]
        for k, v in edit.items():
            hs[int(k[-1])][k[:-2]] = v
        return len(chain_problems(hs))
    x = [problems(), problems(1), problems(2), problems(1, handoff_0="fz-code"), problems(1, resume_0="fz-review"), problems(start_1="09"),
         problems(cwd_2="/other"), problems(handoff_0="fz-review"), problems(resume_2=None), problems(resume_work_dir_1="/v"),
         problems(handoff_work_dir_1="/x", resume_work_dir_2="/x"),   # 가운데 세션이 받은 폴더와 다른 폴더를 넘겼다
         problems(handoff_0="fz-review", resume_1="fz-review")]   # 끝 칸 = 인계와 첫 발화가 서로 같아도 건너뛴 단계다
    cell("each-contract-line-counts", x == [0, 0, 2, 1, 1, 1, 1, 1, 1, 1, 1, 1], x)
    odd = "f() { python3 $P/run_metrics.py handoff --from fz-plan; }; f"
    evs = [user(0, "/r", ASK)] + turn(1, "/r", 1, ("Bash", {"command": odd}), "HANDOFF next=fz-code work_dir=/w mode=fresh")
    x = [h["handoff"] for h in session_heads([(dump(td + "/odd.jsonl", evs), evs)])]
    cell("unread-command-is-not-silent", x == ["fz-code"], x)
    evs[-1]["message"]["content"][0]["is_error"] = True   # 오류로 끝난 명령이 찍은 줄은 인계가 아니다
    x = [h["handoff"] for h in session_heads([(dump(td + "/odd.jsonl", evs), evs)])]
    cell("failed-command-is-not-a-handoff", x == [None], x)
    evs = [user(0, "/r", "이 기록을 봐줘\n" + TAGGED.format('"fz-code 이어서 — WORK_DIR /w"'))]   # 사람이 인용한 태그는 CLI 의 감싸개가 아니다
    x = [h["resume"] for h in session_heads([(dump(td + "/odd.jsonl", evs), evs)])]
    cell("quoted-command-is-not-a-resume", x == [None], x)
    x = [direct_summary("fz-chain", {"agents": [], "gpt": [{"ok": True, "eye": e} for e in es]}, [])["eye"]
         for es in ([["fz-plan", "fz-review"]] * 2, [["fz-plan", "fz-review"], ["fz-review"]])]
    cell("plan-verify-is-not-review-eye", [(e["gpt"], e.get("missing")) for e in x] == [(2, ["fz-review"]), (2, [])], x)

    row, _ = collect("unread", make("unread", True, record=False))
    x = [[pick(r, "tokens", k) for k in ("priced", "unpriced_reasons")] for r in (c, row)]
    cell("workers-of-every-session", x[0] == [True, []] and x[1][0] is False and "direct_subagents_unmeasured" in x[1][1], x)
    x = [(k, os.path.relpath(q, td)) for k, q, _ in source_scope(c)["original"] if k in ("transcript", "more_transcripts", "direct_dirs")]
    cell("sources-name-every-session", x == [("transcript", "C1/s1.jsonl"), ("more_transcripts", "C1/s2.jsonl"), ("more_transcripts", "C1/s3.jsonl"),
                                             ("direct_dirs", "C1/s1/subagents"), ("direct_dirs", "C1/s3/subagents")], x)
    from ab_ledger_judge import row_invalid
    x = {rid: [pick(r, "complete", "why"), pick(r, "tokens", "unpriced_reasons"), row_invalid(r, None, {"model": MODEL, "effort": "xhigh"})] for rid, r in rows.items()}
    cell("f1383-three-session-no-reason", len(heads["C1"]) == 3 and x == dict.fromkeys(rows, [[], [], []]), x)
    rc, out, bad = judge("ledger.jsonl")
    cell("judge-tokens-valid", rc == 0 and not bad and "C↔B 평균 차" in out, bad or out[-300:])
    r = sh(LEDGER + ["recollect", "--ledger", td + "/ledger.jsonl", "--run-id", "C1"])
    cell("recollect-same", r.returncode == 0 and "changed=0 worse=0" in r.stdout, r.stdout[-300:])
    forged = copy.deepcopy(c)
    forged.get("collect_args", {}).update(more_transcripts=p[1:2])
    _, _, bad = judge("forged.jsonl", [rows["B1"], rows["B2"], forged, rows["C2"]])
    cell("sources-catch-list-change", len(bad) == 1 and "INVALID C1" in bad[0] and "lead.sessions" in bad[0], bad)
    os.rename(p[2], p[2] + ".gone")
    _, _, bad = judge("ledger.jsonl")
    cell("sources-catch-missing-file", len(bad) == 1 and "INVALID C1" in bad[0], bad)
finally:
    shutil.rmtree(td, ignore_errors=True)
print(f"chain-ledger: {'OK' if not fails else 'FAIL ' + ','.join(fails)}")
sys.exit(1 if fails else 0)
