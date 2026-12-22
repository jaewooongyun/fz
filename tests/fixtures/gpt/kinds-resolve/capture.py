#!/usr/bin/env python3
"""kinds-resolve fixture — every GPT call kind goes through scripts/gpt-call.sh against the fake CLI (../_shim/codex).

usage: capture.py golden OUT_DIR    write OUT_DIR/<kind>.json — the same shape and path tokens as golden/ (the S0 baseline
                                    capture of the hand-assembled recipes at bf318a7). run.sh diffs the two.
       capture.py cells             behaviour cells (PASS / FAIL lines) — exit 0 when all pass

Hermetic: the fake CLI is first on PATH, HOME is a temp home, the plugin root is a proxy whose gpt-exec.sh /
gpt_independent.sh are stubs that log their argv and then run the real script. Path tokens: <W> temp work · <R> plugin
root (real or proxy) · <ISO> launcher isolation dir · <H> temp home. The caller inputs (prompt files, requirement, diff)
are the files the S0 recipes wrote, kept under inputs/<kind>/.
"""
import hashlib
import json
import os
import re
import shlex
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
R = os.path.realpath(os.path.join(HERE, "..", "..", "..", ".."))
# A runner that sourced the shared shim helper (tests/fixtures/gpt/_shim/shim_env.sh — frames · plan-wiring parallel-arms) exports SHIM_BIN ·
# SHIM_ENV_HELPER · SHIM_ENV_FILE. With all three (HELPER mode) Env runs that shim copy (outside home — the wrapper's cli-probe refuses a CLI
# under home), gives the wrapper a CLI home and hands each run's FZ_SHIM_* to the shim through the copy's directive file (the wrapper starts
# the CLI under env -i, so env never reaches it). Without them: the in-repo shim via env, as before (kinds-resolve runner).
# ⛔ HELPER mode keeps one directive file per shim copy — Env.env() therefore gives every work dir (kd) its own shim copy (T/shim/<kd name>, first on PATH)
#    and writes that copy's directive file from the env it returns, so runs that start concurrently from Env.env() (kinds-resolve cells) neither race nor lose
#    their FZ_SHIM_* directives. Every work dir also gets its own TMPDIR (T/tmp/<kd name>): the wrapper / launcher make their isolation folder (fz-gpt-iso.XXXXXX) there.
HELPER = {k: os.environ.get(k, "") for k in ("SHIM_BIN", "SHIM_ENV_HELPER", "SHIM_ENV_FILE")}
HELPER = HELPER if all(HELPER.values()) else None
SHIM = os.path.join(HELPER["SHIM_BIN"], "codex") if HELPER else os.path.join(R, "tests", "fixtures", "gpt", "_shim", "codex")
ARM = os.path.join(R, "tests", "fixtures", "gpt", "independent-arm")
ISO_RE = re.compile(r"/[^\s\"'\n]*?/fz-gpt-iso\.[A-Za-z0-9]{6}")
REVIEW_OK = json.dumps({"schemaVersion": "1.1", "review_id": "s0", "timestamp": "2026-10-12T00:00:00Z", "review_type": "plan_validation",
                        "issues": [], "summary": {"total_issues": 0, "by_severity": {"critical": 0, "major": 0, "minor": 0, "suggestion": 0}, "by_category": ""},
                        "verdict": "approved", "overall_feedback": "ok", "strengths": [], "catalogHits": []})


class Env:
    """One temp world: fake CLI, proxy plugin root, fixed repo, temp home."""

    def __init__(self, registry_text=None):
        self.T = os.path.realpath(tempfile.mkdtemp(prefix="fz-kinds-resolve."))
        T = self.T
        os.makedirs(f"{T}/bin")
        if not HELPER:
            with open(f"{T}/bin/codex", "w") as f:
                f.write('#!/bin/bash\nif [ "${1:-}" = "--version" ]; then exec "$SHIM_REAL" "$@"; fi\n'
                        'n=$(ls "$CAPDIR" 2>/dev/null | wc -l | tr -d " "); export FZ_SHIM_CAPTURE="$CAPDIR/$(printf %02d "$n").json"\n'
                        'exec "$SHIM_REAL" "$@"\n')
            os.chmod(f"{T}/bin/codex", 0o755)
        # The runs use a temp HOME, so a $HOME-relative python3 launcher on the caller's PATH (a version-manager shim) would resolve under the temp
        # home and fail (the gate's resolver then exits 126 -> 11). A python3 beside the fake CLI pins the interpreter that runs this capture.
        with open(f"{T}/bin/python3", "w") as f:
            f.write('#!/bin/sh\nexec ' + shlex.quote(os.path.realpath(sys.executable)) + ' "$@"\n')
        os.chmod(f"{T}/bin/python3", 0o755)
        self.PX = PX = f"{T}/proxy"
        os.makedirs(f"{PX}/scripts")
        for name in os.listdir(R):
            if name != "scripts":
                os.symlink(os.path.join(R, name), os.path.join(PX, name))
        for name in os.listdir(os.path.join(R, "scripts")):
            if name in ("gpt-exec.sh", "gpt_independent.sh"):
                with open(f"{PX}/scripts/{name}", "w") as f:
                    f.write("#!/bin/bash\n"
                            "python3 -c 'import json,os,sys; open(os.environ[\"FZ_ENTRY_LOG\"],\"a\",encoding=\"utf-8\").write("
                            "json.dumps(sys.argv[1:],ensure_ascii=False)+\"\\n\")' " + name + ' "$@"\n'
                            f'exec bash "{R}/scripts/{name}" "$@"\n')
                os.chmod(f"{PX}/scripts/{name}", 0o755)
            elif name == "gpt-kinds.json" and registry_text is not None:
                with open(f"{PX}/scripts/{name}", "w", encoding="utf-8") as f:
                    f.write(registry_text)
            else:
                os.symlink(os.path.join(R, "scripts", name), f"{PX}/scripts/{name}")
        self.GC = f"{PX}/scripts/gpt-call.sh"
        self.REPO = REPO = f"{T}/repo"
        os.makedirs(f"{REPO}/src")
        with open(f"{REPO}/src/a.ts", "w") as f:
            f.write("a\n")
        g = lambda *a: subprocess.run(["git", "-C", REPO, *a], check=True, capture_output=True)
        g("init", "-q", "-b", "main"); g("config", "user.email", "s0@example.invalid"); g("config", "user.name", "s0")
        g("add", "-A"); g("commit", "-q", "-m", "base")
        with open(f"{REPO}/src/a.ts", "w") as f:
            f.write("b\n")
        self.H = H = f"{T}/home"
        os.makedirs(f"{H}/.codex")
        with open(f"{H}/.codex/auth.json", "w") as f:
            f.write('{"fake":"auth"}\n')
        with open(f"{H}/.codex/config.toml", "w") as f:
            f.write('model = "m-s0"\nmodel_reasoning_effort = "medium"\n')
        self.HREAL = os.path.realpath(H)
        self.tmpover = {}   # kd -> TMPDIR to use instead of the work dir's own (a verify-cross call must share the planner run's TMPDIR: the gate's cleanup checks the iso parent is TMPDIR)

    def close(self):
        shutil.rmtree(self.T, ignore_errors=True)

    def kdir(self, name, inputs=None):
        kd = f"{self.T}/k/{name}"
        os.makedirs(f"{kd}/cap", exist_ok=True)
        src = os.path.join(HERE, "inputs", inputs or name)
        if os.path.isdir(src):
            for root, _, files in os.walk(src):
                for fn in files:
                    rel = os.path.relpath(os.path.join(root, fn), src)
                    os.makedirs(os.path.dirname(f"{kd}/{rel}"), exist_ok=True)
                    shutil.copy(os.path.join(root, fn), f"{kd}/{rel}")
        return kd

    def env(self, kd, extra=None, shim_output=None, rollouts=None):
        e = {k: v for k, v in os.environ.items() if k not in ("CODEX_HOME", "FZ_GPT_CHOICE_DIR", "CLAUDE_CODE_SESSION_ID", "FZ_SHIM_CAPTURE")}
        e.update({"HOME": self.H, "PATH": f"{self.T}/bin:{e['PATH']}", "SHIM_REAL": SHIM, "CAPDIR": f"{kd}/cap", "FZ_ENTRY_LOG": f"{kd}/entry.jsonl",
                  "FZ_PLUGIN_ROOT": self.PX, "GC": self.GC, "K": kd, "GIT_ROOT": self.REPO, "FZ_TELEMETRY_DIR": f"{kd}/tel",
                  "FZ_SHIM_OUTPUT": shim_output if shim_output is not None else "ok"})
        # CLI home = the temp home's .codex (fake auth + config) — always, helper mode or not. Unset, the isolated wrapper's prepare falls back to
        # the account database home's .codex: the real CLI home (its auth link and config keys would enter the isolation folder)
        e["CODEX_HOME"] = f"{self.H}/.codex"
        tmp = f"{self.T}/tmp/{os.path.basename(kd)}"   # beside the work dir, not inside it: a launcher call denies the work dir ($K) and the isolation folder must stay outside it
        os.makedirs(tmp, exist_ok=True)
        e["TMPDIR"] = self.tmpover.get(kd, tmp)   # the isolation folder (fz-gpt-iso.XXXXXX · state file) is made here — also where a rollout writer looks for it
        if HELPER:
            e["FZ_SHIM_CAPTURE_DIR"] = f"{kd}/cap"   # the shim copy numbers the argv captures there (bin/codex cannot: env -i drops CAPDIR)
        e.update(extra or {})
        if rollouts:
            e["FZ_SHIM_SESSION_ROLLOUT"] = self.writer(kd, rollouts[0], e["TMPDIR"])
        if HELPER:
            # one shim copy per work dir (outside home · first on PATH) — its directive file carries this env's FZ_SHIM_* (the gate · launcher · wrapper start the CLI
            # under env -i, so env never reaches it). Written here, from the env being returned, so Popen callers get it too
            sd = f"{self.T}/shim/{os.path.basename(kd)}"
            if not os.path.isdir(sd):
                shutil.copytree(HELPER["SHIM_BIN"], sd, ignore=shutil.ignore_patterns("rec", "shim.env", "shim.env.part*", "wrap.sh"))
                os.makedirs(f"{sd}/rec")
            e["PATH"] = f"{sd}:{e['PATH']}"
            w = subprocess.run(["bash", "-c", '. "$1" && shim_env_write "$2"', "shim-env", HELPER["SHIM_ENV_HELPER"], f"{sd}/shim.env"],
                               env=e, capture_output=True, text=True)
            if w.returncode != 0:
                raise RuntimeError("SETUP shim directive file not written: " + ((w.stderr.strip().splitlines() or ["?"])[-1])[:160])
        return e

    def writer(self, kd, template, tmpdir):
        """Hand the shim a session rollout that names this run's isolation folder. The folder is made by the wrapper / launcher while the call runs, so a rollout
        written beforehand cannot name it: FZ_SHIM_SESSION_ROLLOUT is a FIFO instead, and a daemon thread answers each open by filling the template's @CD@ / @ISO@
        from the newest isolation state file in this run's TMPDIR (cd_iso · iso). One answer per shim open (a resume opens it again)."""
        fifo = f"{kd}/session.fifo"
        if not os.path.exists(fifo):
            os.mkfifo(fifo)
            body = open(template, encoding="utf-8").read()

            def serve():
                while True:
                    try:
                        fd = os.open(fifo, os.O_WRONLY)   # blocks until the shim's cat opens it
                    except OSError:
                        return
                    sts = sorted((os.path.join(tmpdir, n) for n in os.listdir(tmpdir) if re.fullmatch(r"fz-gpt-iso\.[A-Za-z0-9]{6}\.state\.json", n)),
                                 key=os.path.getmtime) if os.path.isdir(tmpdir) else []
                    try:
                        st = json.load(open(sts[-1], encoding="utf-8")) if sts else {}
                    except (OSError, ValueError):
                        st = {}
                    iso, cd = st.get("iso") or "/nonexistent-iso", st.get("cd_iso") or "/nonexistent-iso"
                    try:
                        os.write(fd, body.replace("@CD@", cd).replace("@ISO@", iso).encode("utf-8"))
                    except BrokenPipeError:   # the reader (a shim killed by a signal cell) went away before the answer — wait for the next open
                        pass
                    finally:
                        os.close(fd)
                    # 읽는 쪽(shim 의 cat)이 닫을 때까지 기다린다 — 닫자마자 다시 열면 아직 EOF 를 못 본 같은 cat 이 한 벌을 더 읽는다(부하에서 rollout 두 배)
                    while True:
                        try:
                            os.close(os.open(fifo, os.O_WRONLY | os.O_NONBLOCK))   # 읽는 쪽이 없으면 ENXIO
                        except OSError:
                            break
                        time.sleep(0.01)

            threading.Thread(target=serve, daemon=True).start()
        return fifo

    def run(self, kd, script, extra=None, shim_output=None, rollouts=None, cwd=None, timeout=300):
        with open(f"{kd}/run.sh", "w", encoding="utf-8") as f:
            f.write(script)
        env = self.env(kd, extra, shim_output, rollouts)
        p = subprocess.run(["bash", f"{kd}/run.sh"], cwd=cwd or self.REPO, env=env, capture_output=True, text=True, timeout=timeout)
        return p, self.entry(kd), self.cli(kd)

    def entry(self, kd):
        p = f"{kd}/entry.jsonl"
        return [json.loads(l) for l in open(p, encoding="utf-8")] if os.path.exists(p) else []

    def cli(self, kd):
        return [json.load(open(f"{kd}/cap/{f}", encoding="utf-8")) for f in sorted(os.listdir(f"{kd}/cap"))]

    def norm(self, x):
        if isinstance(x, list):
            return [self.norm(i) for i in x]
        s = ISO_RE.sub("<ISO>", x)
        for a, b in ((self.PX, "<R>"), (R, "<R>"), (self.HREAL, "<H>"), (self.T, "<W>")):
            s = s.replace(a, b)
        return s

    def rollout(self, path, cmd):
        """A rollout TEMPLATE (not a finished rollout): session_meta · an allowlist-shaped turn_context (:minimal read · isolation folder read · network off — the shape the
        wrapper's post-send scan and the launcher audit accept) · one tool call. @CD@ / @ISO@ are filled when the shim opens it (Env.writer)."""
        sid = "11111111-2222-3333-4444-555555555555"   # the shim's default session id (a synthetic id of the leak rules)
        rows = [{"type": "session_meta", "payload": {"id": sid, "cwd": "@CD@"}},
                {"type": "turn_context", "payload": {"cwd": "@CD@", "permission_profile": {"type": "managed", "file_system": {"type": "restricted", "entries": [
                    {"path": {"type": "special", "value": {"kind": "minimal"}}, "access": "read"}, {"path": {"type": "path", "path": "@ISO@"}, "access": "read"}]},
                    "network": {"enabled": False}}}},
                {"type": "response_item", "payload": {"type": "custom_tool_call", "name": "exec", "call_id": "s0-1", "input": f"tools.exec_command({{cmd:{json.dumps(cmd)}}})"}}]
        with open(path, "w", encoding="utf-8") as f:
            f.write("\n".join(json.dumps(r) for r in rows) + "\n")
        return path


GC_CALL = '"$GC" '
# kind -> (input dir, recipe, shim output, rollout command or None). The recipe is what a caller writes after S4: kind + inputs.
RECIPES = {
    "review": ("review", GC_CALL + 'review --cd "$GIT_ROOT" --out "$K/review.md" --base main\n', None, None),
    "check": ("check", GC_CALL + 'check --cd "$GIT_ROOT" --out "$K/check.md"\n', None, None),
    "verify": ("verify", GC_CALL + 'verify --cd "$GIT_ROOT" --out "$K/verify.json" --prompt-file "$K/p.txt"\n', REVIEW_OK, None),
    "verify-gates": ("verify-gates", GC_CALL + 'verify-gates --cd "$GIT_ROOT" --out "$K/gv.json" --prompt-file "$K/prompt.txt"\n', None, None),
    "validate": ("validate", GC_CALL + 'validate --cd "$GIT_ROOT" --out "$K/val.json" --prompt-file "$K/p.txt"\n', None, None),
    "final": ("final", GC_CALL + 'final --cd "$GIT_ROOT" --out "$K/final.md" --base main --title "[TICKET] PR 전 최종 리뷰"\n'
              + GC_CALL + 'final-deep --cd "$GIT_ROOT" --out "$K/final-deep.md" --prompt-file "$K/p_deep.txt" --session-file "$K/final.md.session"\n', None, None),
    "final-da": ("final-da", GC_CALL + 'final-da --cd "$GIT_ROOT" --out "$K/da.json" --prompt-file "$K/p.txt"\n', None, None),
    "adversarial": ("adversarial", GC_CALL + 'adversarial --cd "$GIT_ROOT" --out "$K/adv.md" --prompt-file "$K/p.txt"\n', None, None),
    "drift": ("drift", GC_CALL + 'drift --cd "$GIT_ROOT" --out "$K/drift.md" --prompt-file "$K/p.txt"\n', None, None),
    "plan": ("plan", GC_CALL + 'plan --cd "$GIT_ROOT" --out "$K/plan.md" --prompt-file "$K/p.txt"\n', None, None),
    "peer-challenger": ("peer-challenger", GC_CALL + 'peer-challenger --cd "$K" --out "$K/gpt-challenger-result.json" --prompt-file "$K/gpt-challenger-prompt.txt"\n', None, None),
    "modernize-verify": ("modernize-verify", 'mkdir -p "$K/verify"\n' + GC_CALL + 'modernize-verify --cd "$K" --out "$K/verify/gpt-verify-v1-result.json" --prompt-file "$K/verify-prompt.txt"\n', REVIEW_OK, None),
    "verify-cross": ("verify-cross", GC_CALL + 'verify-cross --audit "$K/audit.json" --cd "$GIT_ROOT" --out "$K/cross.json" --prompt-file "$K/p_verify.txt" --prompt-out "$K/p_cross.txt"\n', REVIEW_OK, None),
    "micro-eval": ("micro-eval", GC_CALL + 'micro-eval --cd "$GIT_ROOT" --out "$K/micro.md" --prompt-file "$K/p.txt"\n', None, None),
    "sprint-contract": ("sprint-contract", GC_CALL + 'sprint-contract --cd "$GIT_ROOT" --out "$K/sc.yaml" --prompt-file "$K/task.txt"\n', None, None),
    "peer-da": ("peer-da", GC_CALL + 'peer-da --cd "$K" --out "$K/gpt-da-result.json" --prompt-file "$K/p.txt"\n', None, None),
    "independent-plan": ("independent-plan", GC_CALL + 'independent-plan --requirement "$K/requirement.md" --repo "$GIT_ROOT" --deny "$K" --keep-iso --arm gpt --run-id s0 --out-dir "$K/plan/gpt-independent"\n'
                         'ISO="$(python3 -c \'import json,sys; print(json.load(open(sys.argv[1])).get("iso") or "")\' "$K/plan/gpt-independent/gpt-s0.audit.json")"\n'
                         '[ -n "$ISO" ] && "${FZ_PLUGIN_ROOT}/scripts/gpt_independent.sh" cleanup --iso "$ISO" >/dev/null\n', "PLAN_OK", "cat requirement.md"),
    "independent-review": ("independent-review", GC_CALL + 'independent-review --diff "$K/diff.patch" --base "$K/base" --head "$K/head" --deny "$K" --arm gpt --run-id s0 --out-dir "$K/gpt-independent"\n',
                           "REVIEW_IND_OK", "cat diff.patch"),
}


def shim_body(tag):
    if tag == "PLAN_OK":
        return open(f"{ARM}/sample-plan-ok.json", encoding="utf-8").read()
    if tag == "REVIEW_IND_OK":
        return open(f"{ARM}/sample-review-ok.json", encoding="utf-8").read()
    return tag


PLANNER_SCRIPT = (GC_CALL + 'independent-plan --requirement "$K/requirement.md" --repo "$GIT_ROOT" --deny "$K" --keep-iso --arm gpt --run-id s0 --out-dir "$K/plan/gpt-independent"\n')


def planned_audit(env, kd, planner_inputs="independent-plan"):
    """verify-cross resumes the planner run's isolation folder, so its fixture is a real planner run that kept its isolation (--keep-iso): the audit it wrote carries
    iso · isoState · sessionFile. Returns the audit dict with sessionFile pointed at kd/prev.json.session (the planner's session id is the shim's default — the
    value inputs/verify-cross/prev.json.session holds). The call's TMPDIR is registered so the verify-cross run shares the planner's (isolation parent)."""
    pk = env.kdir(f"{os.path.basename(kd)}-planner", planner_inputs)
    p, entry, cli = env.run(pk, PLANNER_SCRIPT, shim_output=shim_body("PLAN_OK"), rollouts=[env.rollout(f"{pk}/r.jsonl", "cat requirement.md")])
    if p.returncode != 0:
        raise RuntimeError(f"SETUP planner run for verify-cross failed rc={p.returncode}: {p.stderr[-200:]}")
    audit = json.load(open(f"{pk}/plan/gpt-independent/gpt-s0.audit.json", encoding="utf-8"))
    if not audit.get("iso") or not audit.get("isoState") or not os.path.isdir(audit["iso"]):
        raise RuntimeError("SETUP planner run kept no isolation folder / isoState")
    audit["sessionFile"] = f"{kd}/prev.json.session"
    with open(audit["sessionFile"], "w") as f:
        f.write("11111111-2222-3333-4444-555555555555\n")
    env.tmpover[kd] = f"{env.T}/tmp/{os.path.basename(pk)}"
    return audit


def prepare(env, kind):
    """Create the kind's work dir with its inputs (and the verify-cross audit / isolation home)."""
    kd = env.kdir(kind, RECIPES[kind][0])
    if kind == "verify-cross":
        with open(f"{kd}/audit.json", "w") as f:
            json.dump(planned_audit(env, kd), f)
    return kd


def golden(out):
    env = Env()
    try:
        os.makedirs(out, exist_ok=True)
        for kind, (_, script, body, roll) in RECIPES.items():
            kd = prepare(env, kind)
            rolls = [env.rollout(f"{kd}/r.jsonl", roll)] if roll else None
            p, entry, cli = env.run(kd, script, shim_output=shim_body(body) if body else None, rollouts=rolls)
            with open(f"{kd}/stdout.txt", "w") as f:
                f.write(p.stdout + "\n--stderr--\n" + p.stderr)
            parts = [(kind, entry, cli)] if kind != "final" else [("final", entry[0:1], cli[0:1]), ("final-deep", entry[1:2], cli[1:2])]
            for k2, e2, c2 in parts:
                rec = {"entry_argv": env.norm(e2), "cli_argv": env.norm(c2), "exit": p.returncode}
                with open(f"{out}/{k2}.json", "w", encoding="utf-8") as f:
                    json.dump(rec, f, ensure_ascii=False, indent=1)
            print(f"{kind:20s} exit={p.returncode:3d} entry={len(entry)} cli={len(cli)}")
    finally:
        env.close()


if __name__ == "__main__":
    if sys.argv[1:2] == ["golden"] and len(sys.argv) == 3:
        golden(sys.argv[2])
    elif sys.argv[1:2] == ["cells"]:
        import cells   # noqa: E402 — behaviour cells live next to this file
        sys.exit(cells.main())
    else:
        print(__doc__, file=sys.stderr)
        sys.exit(2)
