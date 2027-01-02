#!/usr/bin/env python3
# fz-readers: waived fence=3 — 스킬 · 모듈 문서의 ```bash 블록 본문과 종류 참조 줄을 추출한다(본문 추출 — fz_readers 는 안팎 판정만)
"""GPT call-kind resolver — the single implementation behind scripts/gpt-call.sh.

The registry (scripts/gpt-kinds.json) says HOW each kind runs; callers say WHAT (kind + inputs). This module turns
(kind, caller inputs, caller env, caller cwd) into the exact adapter argv — scripts/gpt-exec.sh for wrapper kinds,
scripts/gpt_independent.sh for independent kinds. It never calls the GPT CLI (no --version / features probes — XE-07)
and never decides model or effort: --model / --effort given by the caller are passed through untouched (E1), anything
else is the wrapper's job (Z-02).

usage:
  gpt_kinds.py resolve --plan-dir DIR KIND [--experimental] [caller inputs...]
      Writes DIR/meta (KEY=VALUE lines), DIR/argv (NUL-separated adapter argv) and, when a prompt must be composed,
      DIR/compose.json. Pure — the gate takes the OUT lock before anything is written outside DIR.
      meta keys: ADAPTER (gpt-exec.sh | gpt_independent.sh) · LOCK (OUT for wrapper kinds, empty for independent kinds)
                 · SESSION_IN (--session-file input, kept on gate cleanup) · CODEX_HOME (adapter-only env, empty = inherit)
                 · CLEANUP_ISO (run `gpt_independent.sh cleanup --iso` after the adapter — verify-cross, E3)
                 · ISO_STATE (verify-cross — the gate runs `gpt_iso.py cross-open` and hands it to the adapter as FZ_GPT_ISO_STATE)
                 · EVIDENCE_ROOT · EVIDENCE_TIER · EVIDENCE_DIFF · EVIDENCE_STEM (registry pre_check evidence-slots — the gate runs evidence-check first)
                 · ERROR (message, on exit 10 / 11)
  gpt_kinds.py compose --plan-dir DIR      write the composed prompt described by DIR/compose.json
  gpt_kinds.py evidence-check --root R --tier N --diff F [--stem S]
                                           the gate's pre-check of an evidence-slots kind (F-646 · peer-independent-review): folder bound
                                           to this request (tier.txt Tier · --diff bytes) then check_evidence_slots.py R --tier N.
                                           exit 0 · 10 not bound / slots fail · 11 unreadable / checker could not judge
                                           · a refusal overwrites S.audit.json with a failed audit (S = the launcher's OUT stem)
  gpt_kinds.py skill-path ROLE             Tier 1 -> 2a -> 2b role SKILL.md path for the caller's cwd / env ('' if none)
  gpt_kinds.py launcher-policy KIND
                                           the launcher's policy for an independent kind (R-06 · SC-2): ROLE · SCHEMA ·
                                           SPAWN_LINE as KEY=VALUE lines. The launcher asks this itself, so a gate
                                           call and a direct launcher call get the same answer and the argv stays as given
  gpt_kinds.py help [KIND]                 the kinds with their purpose, or one kind's inputs as the registry lists them
                                           (gpt-call.sh [KIND] --help ends here)
  gpt_kinds.py lint [--root DIR]           registry invariants + role-file model/effort pins (DIR = another plugin tree)
  gpt_kinds.py lint --consumers [--allowed-tools] [--root DIR] [--only FILE...]
                                           --allowed-tools: every skill's Bash rules open only scripts inside the plugin folder
                                           (no bare Bash) and a skill that may call GPT has the gate's rule (F-1412)
                                           markdown ```bash blocks must not hand-assemble wrapper / launcher calls
                                           a counted-kind call line (gpt_rounds.py KIND_SLOTS) carries --artifact
                                           a literal `gpt-call.sh <kind>` word in a command shape (fence · backtick span · line-head
                                           command) (skills · modules · guides · agents · workflows · README · CLAUDE.md) is a
                                           registry kind — variables and placeholders are not kind words; a full run (no --only)
                                           that reads no kind word fails (measured nothing)
  gpt_kinds.py table --write|--check [--root DIR]
                                           the generated blocks in skills/fz-gpt/SKILL.md (kind count · roles · kinds)
  gpt_kinds.py --self-test

exit: 0 ok · 10 usage (unknown kind, removed kind — the message names the kind to use instead (registry removed_kinds),
      removed input — the message names it and why (registry removed_inputs), missing / unknown / forbidden input,
      measurement input without --experimental, bad audit, an evidence-slots kind whose --requirement is not its
      --evidence-root's review-perspective.md — C-12) · 11 registry or dependency failure (unreadable registry,
      missing schema, unreadable --requirement of an evidence-slots kind, internal error).
      ⛔ never 1 or 2 — those mean something else elsewhere in fz (XE-02).
"""
import ast
import contextlib
import glob
import importlib.util
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))   # ⛔ abspath, not realpath: a proxy root's registry copy is read
ROOT = os.path.dirname(HERE)
REGISTRY = os.path.join(HERE, "gpt-kinds.json")

FORBIDDEN_KEYS = {"model", "effort", "model_reasoning_effort", "review_model", "sandbox", "sandbox_mode", "timeout", "idle"}
# Policy flags a caller may never pass — the registry or the adapters own them (Z-04). `--x=v` forms are refused too.
FORBIDDEN_FLAGS = {"-p", "--profile", "--ignore-user-config", "--config-permissions", "-c", "--config", "--schema",
                   "--inject-skill", "--gpt-skill", "--gpt-skill-path", "--ephemeral", "--sandbox", "-s"}
VALUE_INPUTS = {"cd", "out", "prompt-file", "base", "commit", "title", "expected-branch", "session-file", "audit",
                "prompt-out", "model", "effort"}
FLAG_INPUTS = {"uncommitted"}
COMMON_ENV = {"artifact": "FZ_GPT_ARTIFACT", "work-dir": "FZ_WORK_DIR", "recall": "FZ_GPT_RECALL"}   # the gate's own inputs — an empty value is a value
SCOPES = ("base", "uncommitted", "commit")
FIXED_OK = {"--uncommitted", "--ephemeral"}
# Per-kind fixed flags beyond FIXED_OK (F-614) — the registry, not the caller, holds an isolation flag for the one kind that needs it.
# ⛔ Never widen FIXED_OK for this: another kind naming --config-permissions in fixed_args stays Broken (11), and a caller passing it
#    stays refused for every kind (FORBIDDEN_FLAGS · 10). sprint-contract-record = the fixture re-recorder, which runs the wrapper in the
#    launcher's isolation home (gpt_independent.sh iso) — the wrapper refuses it (11) without that home's read-only permission profile.
KIND_FIXED_OK = {"sprint-contract-record": {"--config-permissions"}}


def fixed_ok(kind):
    """Fixed flags a kind may carry: FIXED_OK plus its own KIND_FIXED_OK row."""
    return FIXED_OK | KIND_FIXED_OK.get(kind, set())
LAUNCHERS = {"wrapper": ("gpt-exec.sh", ("review", "exec", "resume")), "independent": ("gpt_independent.sh", ("plan", "review"))}
DELIVERY = {None, "implicit", "inject", "path", "iso-copy"}
INDEPENDENCE = {"plain", "resumes-session", "isolated-fresh"}
# The launcher's no-spawn sentence (SC-2) — the text lives here, so the launcher holds no policy of its own. ⛔ Byte-for-byte the S0 default prompt line.
NO_SPAWN_LINE = "하위 에이전트를 만들지 않는다."
INDEP_KEYS = {"required", "optional", "repeatable", "flags", "experimental_only"}
# Gate pre-checks of an independent kind (F-646 · registry `pre_check`): the check's inputs are the gate's — resolve takes them out of the
# launcher argv and hands them to the gate in meta (EVIDENCE_*). evidence-slots = peer-independent-review: before the adapter, the gate binds
# the evidence folder to this request (tier.txt Tier == --tier · --diff bytes == the folder's review-surface.patch, else diff.patch) and runs
# check_evidence_slots.py on it. ⛔ No marker file — the check runs on every call, so a resumed session cannot ride an old approval.
# C-12 — the --requirement bytes must equal the folder's review-perspective.md (the perspective the Claude lenses get): resolve refuses
# a different or missing file (10) before the gate reaches the adapter, since the gate hands evidence-check only root · tier · diff · stem.
PRE_CHECKS = {"evidence-slots": ("evidence-root", "tier")}
# --cd guards of a wrapper kind (registry `cd_guard` · F-907): no-rules-ancestor = peer-da — its role skill reads every guideline file it can
# reach, so a --cd under a folder whose ancestors hold the reviewer's own rules (a PR tree unpacked under the project root) leaks those rules
# into the verdict (seen: `../../CLAUDE.md` quoted). Only strict ancestors count — the tree's own CLAUDE.md is the target repository's rule.
CD_GUARDS = {"no-rules-ancestor": ("CLAUDE.md", "AGENTS.md")}
EVIDENCE_PATCHES = ("review-surface.patch", "diff.patch")
EVIDENCE_PERSPECTIVE = "review-perspective.md"
CORE13 = {"review", "check", "verify", "verify-gates", "validate", "final", "adversarial", "drift", "plan", "micro-eval",
          "sprint-contract", "independent-plan", "independent-review"}


class Usage(Exception):
    """Caller error — exit 10."""


class Broken(Exception):
    """Registry / dependency error — exit 11."""


def load(path=REGISTRY):
    try:
        with open(path, encoding="utf-8") as f:
            reg = json.load(f)
    except (OSError, ValueError) as e:
        raise Broken(f"registry unreadable: {path}: {e}")
    if not isinstance(reg, dict) or not isinstance(reg.get("kinds"), dict) or not reg["kinds"]:
        raise Broken(f"registry has no kinds: {path}")
    return reg


def skill_path(role, env=None, cwd=None, root=ROOT):
    """Tier 1 -> 2a -> 2b, the same order and tests as the former get_gpt_skill_path (modules/cross-validation.md).
    Tier 1: the caller's cwd CLAUDE.md `## GPT Skills` table maps ROLE to an installed skill name.
    Tier 2a: ${CODEX_HOME:-$HOME/.codex}/skills/fz-ROLE. Tier 2b: this plugin's bundled gpt-skills/fz-ROLE.
    Exception: a Tier 2a entry whose real path is gpt-skills/fz-ROLE of another install root carrying the same plugin name
    (root manifest name — an older cached version that setup linked before an update) yields to this tree's bundle when the bundle
    exists — the running version's role body is injected, not the old one. A real folder, another plugin's link, a link into this
    root, an unreadable manifest and Tier 1 keep their answer.
    Returns '' when none resolves (Tier 3 — the kind's fallback_prompt applies)."""
    env = os.environ if env is None else env
    cwd = os.getcwd() if cwd is None else cwd
    sk_root = os.path.join(env.get("CODEX_HOME") or os.path.join(env.get("HOME", ""), ".codex"), "skills")
    try:
        lines = open(os.path.join(cwd, "CLAUDE.md"), encoding="utf-8", errors="replace").read().split("\n")
    except OSError:
        lines = []
    picked = []
    for i, line in enumerate(lines):            # grep -A 20 "^## GPT Skills" | grep "| ROLE " | awk -F'|' '{print $3}' | xargs
        if line.startswith("## GPT Skills"):
            for row in lines[i:i + 21]:
                if f"| {role} " in row:
                    cells = row.split("|")
                    if len(cells) > 2:
                        picked.extend(cells[2].split())
    name = " ".join(picked)
    if name and os.path.isfile(os.path.join(sk_root, name, "SKILL.md")):
        return os.path.join(sk_root, name, "SKILL.md")
    bundled = os.path.join(root, "gpt-skills", f"fz-{role}", "SKILL.md")
    if os.path.isfile(os.path.join(sk_root, f"fz-{role}", "SKILL.md")):
        real = os.path.realpath(os.path.join(sk_root, f"fz-{role}"))
        other = os.path.dirname(os.path.dirname(real))
        if (os.path.basename(real) == f"fz-{role}" and os.path.basename(os.path.dirname(real)) == "gpt-skills"
                and other != os.path.realpath(root) and os.path.isfile(bundled)
                and _plugin_name(root) and _plugin_name(other) == _plugin_name(root)):
            return bundled
        return os.path.join(sk_root, f"fz-{role}", "SKILL.md")
    return bundled if os.path.isfile(bundled) else ""


def _plugin_name(root):
    """The top-level name of <root>/.claude-plugin/plugin.json — '' when missing or unreadable (no comparison then)."""
    try:
        with open(os.path.join(root, ".claude-plugin", "plugin.json"), encoding="utf-8") as f:
            d = json.load(f)
    except (OSError, ValueError):
        return ""
    name = d.get("name") if isinstance(d, dict) else None
    return name if isinstance(name, str) else ""


def _gone_input(key, removed):
    """A caller written for an older version passes an input taken out of the registry (removed_inputs): the refusal names it
    and why instead of 'unknown input'."""
    gone = (removed or {}).get(key)
    if isinstance(gone, dict):
        raise Usage(f"--{key} was removed — drop it ({gone.get('why') or 'scripts/gpt-kinds.json removed_inputs'})")


def walk(tokens, valued):
    """The caller's tokens argument by argument -> [[flag] | [flag, value]]. `valued` names the inputs that own the next token, so a value
    that looks like a flag stays a value."""
    out, i = [], 0
    while i < len(tokens):
        n = 2 if tokens[i].startswith("--") and tokens[i][2:] in valued else 1
        out, i = [*out, tokens[i:i + n]], i + n
    return out


def take_common(tokens, valued):
    """Inputs every kind takes, as the env the gate hands on -> (remaining tokens, {env name: value})."""
    rest, env = [], {}
    for part in walk(tokens, valued | set(COMMON_ENV)):
        key = part[0][2:] if part[0].startswith("--") else ""
        if key not in COMMON_ENV:
            rest += part
            continue
        if COMMON_ENV[key] in env:
            raise Usage(f"--{key} given twice")
        if len(part) < 2:
            raise Usage(f"--{key} needs a value")
        if "\n" in part[1]:
            raise Usage(f"--{key} value has a newline")
        env[COMMON_ENV[key]] = part[1]
    return rest, env


def parse_inputs(tokens, removed=None):
    """Caller tokens after KIND of a wrapper kind -> {input: value}. Refuses forbidden, unknown and repeated flags."""
    got, i = {}, 0
    while i < len(tokens):
        t = tokens[i]
        flag = t.split("=", 1)[0]
        if flag in FORBIDDEN_FLAGS:
            raise Usage(f"{flag} is not a caller input — the registry and the adapters own it (Z-04)")
        if "=" in t and t.startswith("--"):
            raise Usage(f"use '{flag} VALUE', not '{t}'")
        if not t.startswith("--"):
            raise Usage(f"unexpected argument: '{t}'")
        key = t[2:]
        if key in got:
            raise Usage(f"--{key} given twice")
        if key in FLAG_INPUTS:
            got[key], i = True, i + 1
        elif key in VALUE_INPUTS:
            if i + 1 >= len(tokens):
                raise Usage(f"--{key} needs a value")
            v = tokens[i + 1]
            if v == "" or "\n" in v or "\0" in v:
                raise Usage(f"--{key} value is empty or has a newline")
            got[key], i = v, i + 2
        else:
            _gone_input(key, removed)
            raise Usage(f"unknown input: --{key}")
    return got


def kind_entry(kind, reg):
    """The registry entry of a kind. An unknown or removed name raises Usage with the names to use."""
    k = reg["kinds"].get(kind)
    if not isinstance(k, dict):
        gone = (reg.get("removed_kinds") or {}).get(kind)
        if isinstance(gone, dict) and gone.get("use"):   # a caller written for an older version — say what replaced it
            raise Usage(f"kind '{kind}' was removed — use '{gone['use']}' instead ({gone.get('why') or 'scripts/gpt-kinds.json removed_kinds'})")
        raise Usage(f"unknown kind: '{kind}' (known: {', '.join(sorted(reg['kinds']))})")
    return k


def help_text(kind="", reg=None):
    """help [KIND] — read from the registry on every call, so a changed input list needs no second edit."""
    reg = load() if reg is None else reg
    if not kind:
        return "\n".join(["usage: gpt-call.sh KIND [inputs...] · inputs of one kind: gpt-call.sh KIND --help"]
                         + [f"  {n} — {k.get('purpose') or ''}" for n, k in reg["kinds"].items()])
    k = kind_entry(kind, reg)
    shown = {"scope": f"scope (exactly one of {' / '.join('--' + s for s in SCOPES)})"}
    note = {"experimental_only": " (only with --experimental)"}
    return "\n".join([f"{kind} — {k.get('purpose') or ''}"]
                     + [f"  {key}: {' · '.join(shown.get(n, '--' + n) for n in names)}{note.get(key, '')}" for key, names in (k.get("inputs") or {}).items() if names])


def resolve(kind, tokens, env=None, cwd=None, root=ROOT, reg=None, plan_dir=""):
    """-> plan dict {adapter, argv, lock, session_in, codex_home, cleanup_iso, compose}. Raises Usage / Broken."""
    reg = load() if reg is None else reg
    k = kind_entry(kind, reg)
    launcher = k.get("launcher")
    if launcher not in LAUNCHERS or k.get("mode") not in LAUNCHERS[launcher][1]:
        raise Broken(f"kind {kind}: bad launcher/mode {launcher}/{k.get('mode')}")
    adapter = LAUNCHERS[launcher][0]
    ins = k.get("inputs") or {}
    valued = VALUE_INPUTS if launcher == "wrapper" else {n for g in ("required", "optional", "experimental_only") for n in ins.get(g) or []} - set(ins.get("flags") or [])
    tokens, common = take_common(tokens, valued)
    plan = {"adapter": adapter, "argv": [], "lock": "", "session_in": "", "codex_home": "", "cleanup_iso": "", "compose": None, "evidence": None, "env": common}

    if launcher == "independent":
        toks = _independent_tokens(kind, k, tokens, reg.get("removed_inputs"))
        if k.get("pre_check"):
            toks, plan["evidence"] = _evidence_inputs(kind, k, toks)
        plan["argv"] = [k["mode"]] + toks
        return plan

    got = parse_inputs(tokens, reg.get("removed_inputs"))
    inputs = k.get("inputs") or {}
    req, opt = list(inputs.get("required") or []), set(inputs.get("optional") or [])
    allowed = (set(req) | opt) - {"scope"}
    if "scope" in req:
        allowed |= set(SCOPES)
    for key in got:
        if key not in allowed:
            raise Usage(f"--{key} is not an input of kind {kind}")
    for r in req:
        if r == "scope":
            n = sum(1 for s in SCOPES if s in got)
            if n != 1:
                raise Usage(f"kind {kind} needs exactly one of --base / --uncommitted / --commit")
        elif r not in got:
            raise Usage(f"kind {kind} needs --{r}")
    fixed = list(k.get("fixed_args") or [])
    if any(f not in fixed_ok(kind) for f in fixed):
        raise Broken(f"kind {kind}: fixed_args outside {sorted(fixed_ok(kind))}: {fixed}")

    guard = k.get("cd_guard")
    if guard:
        if guard not in CD_GUARDS:
            raise Broken(f"kind {kind}: cd_guard {guard!r} is not one of {sorted(CD_GUARDS)}")
        hits = rules_ancestors(got["cd"], CD_GUARDS[guard])
        if hits:
            raise Usage(f"kind {kind}: --cd {got['cd']} has rule files in its ancestor folders ({', '.join(hits[:4])}{f' (+{len(hits) - 4} more)' if len(hits) > 4 else ''}) — the role skill would "
                        "read them as the target's rules; unpack the PR tree where no ancestor holds CLAUDE.md / AGENTS.md (e.g. /tmp/fzpr<N>-<unique>) (F-907)")
    if k.get("prompt"):                             # the registry holds the whole prompt — it and a missing OUT live in the gate's temp folder
        got.setdefault("out", os.path.join(plan_dir, "out.txt"))
        got["prompt-file"] = os.path.join(plan_dir, "prompt.txt")
        plan["compose"] = {"to": got["prompt-file"], "parts": [{"text": k["prompt"]}]}
    out = got["out"]
    for key in ("out", "prompt-out"):               # a missing parent is a usage error, not "another run holds the lock"
        if key in got and not os.path.isdir(os.path.dirname(os.path.abspath(got[key]))):
            raise Usage(f"--{key} parent folder does not exist: {os.path.dirname(os.path.abspath(got[key]))}")
    plan["lock"] = out
    plan["session_in"] = got.get("session-file", "")
    role, delivery = k.get("role"), k.get("skill_delivery")
    spath = skill_path(role, env, cwd, root) if delivery in ("inject", "path") else ""
    prompt = got.get("prompt-file")
    session = got.get("session-file")

    if kind == "verify-cross" or (k["mode"] == "resume" and "audit" in got):
        audit = _read_audit(got["audit"])
        iso, session = audit.get("iso") or "", audit.get("sessionFile") or ""
        plan["cleanup_iso"] = iso
        plan["session_in"] = session       # the gate's stale cleanup keeps it — <OUT>.session may be this very file (--out reusing the planner output)
        if not session:
            raise Usage(f"audit {got['audit']} has no sessionFile — the planner run was not kept or did not pass; run verify instead")
        if not iso:
            raise Usage(f"audit {got['audit']} has no iso — the planner run was not kept (--keep-iso)")
        if not os.path.isdir(iso):
            # F-578 — an earlier resume cross already cleaned this isolation dir (E3). Same exit as no session: the caller falls back to verify
            raise Usage(f"audit {got['audit']} iso {iso} is gone — an earlier verify-cross cleaned it; run verify instead")
        plan["codex_home"] = os.path.join(iso, "gpt-home")
        # D5 · M5 — the cross turn reuses the planner's isolation state (FZ_GPT_ISO_STATE on the adapter): the gate opens work/ (gpt_iso.py
        # cross-open) and the caller's real --cd maps to the copy path — only when it is the planner run's repo (state cd_real)
        state = audit.get("isoState") or ""
        if not state or not os.path.isfile(state):
            raise Usage(f"audit {got['audit']} has no isoState — the planner run kept no isolation state; run verify instead")
        try:
            with open(state, encoding="utf-8") as f:
                st = json.load(f)
        except (OSError, ValueError) as e:
            raise Usage(f"isolation state unreadable: {state}: {type(e).__name__} — run verify instead")
        if not isinstance(st, dict) or os.path.realpath(got["cd"]) != st.get("cd_real") or not isinstance(st.get("cd_iso"), str):
            raise Usage("--cd is not the planner run's repo (isolation state cd_real) — run verify instead")
        plan["iso_state"] = state
        got["cd"] = st["cd_iso"]
        clash = {os.path.realpath(x) for x in (out, out + ".session", got["audit"], got["prompt-file"])}
        if os.path.realpath(got["prompt-out"]) in clash:   # the wrapper erases OUT before it reads the prompt; the rest are inputs
            raise Usage(f"--prompt-out {got['prompt-out']} is --out / --out.session / --audit / --prompt-file — the composed prompt would be erased or overwrite its input")
        parts = ([{"file": spath}, {"text": "\n"}] if spath else [{"text": k.get("fallback_prompt") or ""}]) + [{"file": prompt}]
        plan["compose"] = {"to": got["prompt-out"], "parts": parts}
        prompt = got["prompt-out"]
    elif delivery == "inject" and not spath and k.get("fallback_prompt"):
        to = out + ".fallback-prompt.txt"           # Tier 3 — bundle missing: the kind's fallback instruction goes first
        plan["compose"] = {"to": to, "parts": [{"text": k["fallback_prompt"]}, {"file": prompt}]}
        prompt = to

    argv = [k["mode"], "--cd", got["cd"], "--out", out]
    for s in SCOPES:
        if s in got:
            argv += ["--uncommitted"] if s == "uncommitted" else [f"--{s}", got[s]]
    if "--uncommitted" in fixed:
        argv += ["--uncommitted"]
    if prompt:
        argv += ["--prompt-file", prompt]
    if session:
        argv += ["--session-file", session]
    for key in ("title", "expected-branch"):
        if key in got:
            argv += [f"--{key}", got[key]]
    if "--ephemeral" in fixed:
        argv += ["--ephemeral"]
    if "--config-permissions" in fixed:
        argv += ["--config-permissions"]
    if k.get("schema"):
        sch = os.path.join(root, k["schema"])
        if not os.path.isfile(sch):
            raise Broken(f"kind {kind}: schema missing: {sch}")
        argv += ["--schema", sch]
    for key in ("model", "effort"):                 # E1 — passed through, never produced or checked here
        if key in got:
            argv += [f"--{key}", got[key]]
    if role:
        argv += ["--gpt-skill", role]
        if spath and delivery == "inject":
            argv += ["--inject-skill", spath]
        elif spath and delivery == "path":
            argv += ["--gpt-skill-path", spath]
    plan["argv"] = argv
    return plan


def rules_ancestors(cd, names):
    """Rule files (names) in the strict ancestors of cd — both the path as given and its real path (a link lands elsewhere). -> list."""
    hits = []
    for start in dict.fromkeys((os.path.abspath(cd), os.path.realpath(cd))):
        p = start
        while os.path.dirname(p) != p:
            p = os.path.dirname(p)
            hits += [os.path.join(p, n) for n in names if os.path.isfile(os.path.join(p, n)) and os.path.join(p, n) not in hits]
    return hits


def _independent_tokens(kind, k, tokens, removed=None):
    """Explicit inputs of an independent kind (D6): the caller's tokens are checked against the registry list and handed
    to the launcher in the caller's order — the argv stays byte-identical to the S0 golden. Measurement inputs (E8 —
    experimental_only) need --experimental, which is accepted only to unlock them."""
    ins = k.get("inputs") or {}
    req, opt = list(ins.get("required") or []), set(ins.get("optional") or [])
    repeat, flags, exp_only = set(ins.get("repeatable") or []), set(ins.get("flags") or []), set(ins.get("experimental_only") or [])
    allowed = set(req) | opt | exp_only
    out, seen, used_exp, experimental, i = [], set(), set(), False, 0
    while i < len(tokens):
        t = tokens[i]
        if t == "--experimental":
            experimental, i = True, i + 1
            continue
        flag = t.split("=", 1)[0]
        if flag in FORBIDDEN_FLAGS:
            raise Usage(f"{flag} is not a caller input — the registry and the adapters own it (Z-04)")
        if "=" in t and t.startswith("--"):
            raise Usage(f"use '{flag} VALUE', not '{t}'")
        if not t.startswith("--"):
            raise Usage(f"unexpected argument: '{t}'")
        key = t[2:]
        if key not in allowed:
            _gone_input(key, removed)
            raise Usage(f"--{key} is not an input of kind {kind}")
        if key in seen and key not in repeat:
            raise Usage(f"--{key} given twice")
        seen.add(key)
        if key in exp_only:
            used_exp.add(key)
        if key in flags:
            out.append(t)
            i += 1
            continue
        if i + 1 >= len(tokens):
            raise Usage(f"--{key} needs a value")
        v = tokens[i + 1]
        if v == "" or "\n" in v or "\0" in v:
            raise Usage(f"--{key} value is empty or has a newline")
        out += [t, v]
        i += 2
    for r in req:
        if r not in seen:
            raise Usage(f"kind {kind} needs --{r}")
    if used_exp and not experimental:
        raise Usage(f"--{sorted(used_exp)[0]} is a measurement input (E8) — kind {kind} takes it only with --experimental")
    if experimental and not used_exp:
        raise Usage(f"kind {kind}: drop --experimental (it only unlocks {sorted(exp_only) or 'nothing'})")
    return out


def _evidence_inputs(kind, k, toks):
    """F-646 — take the pre-check inputs out of the launcher tokens (the launcher does not know them). -> (launcher tokens, evidence).
    --evidence-root must be a folder and --tier 0-3, and --requirement must be the folder's review-perspective.md byte for byte (C-12 ·
    requirement_binding — refused here, before the gate reaches the adapter). The gate isolates the folder: it goes to the launcher as
    one more --deny (its evidence/*.md are Claude's analysis) unless the caller already denied the same real path."""
    keys = PRE_CHECKS.get(k.get("pre_check"))
    if not keys:
        raise Broken(f"kind {kind}: pre_check {k.get('pre_check')!r} is not one of {sorted(PRE_CHECKS)}")
    flags = set((k.get("inputs") or {}).get("flags") or [])
    out, got, i = [], {}, 0
    while i < len(toks):
        key = toks[i][2:]
        if key in flags:
            out.append(toks[i])
            i += 1
            continue
        if key in keys:
            got[key] = toks[i + 1]
        else:
            out += toks[i:i + 2]
        i += 2
    root, tier = got.get("evidence-root", ""), got.get("tier", "")
    val = lambda f: out[out.index(f) + 1] if f in out and out.index(f) + 1 < len(out) else ""   # noqa: E731
    arm, run = val("--arm"), val("--run-id")
    # the launcher's OUT stem (pwd -P of --out-dir · ARM-RUN_ID) — only for components the launcher accepts ([A-Za-z0-9._-]+), so a
    # refusal never writes outside --out-dir (an absolute or traversing --arm is refused by the launcher, after this point)
    stem = (os.path.join(os.path.realpath(val("--out-dir")), f"{arm}-{run}")
            if val("--out-dir") and all(re.fullmatch(r"[A-Za-z0-9._-]+", x) for x in (arm, run)) else "")
    if tier not in ("0", "1", "2", "3"):
        _reject_stem(stem, 10)
        raise Usage(f"--tier must be 0-3 (the peer-review Tier the evidence folder was gathered for) — got {tier!r}")
    if not os.path.isdir(root):
        _reject_stem(stem, 10)
        raise Usage(f"--evidence-root is not a folder: {root} — pass the peer-review WORK_DIR that holds tier.txt · evidence/ · the diff")
    req = val("--requirement")
    if req:
        rc, probs = requirement_binding(root, req)
        if rc:
            _reject_stem(stem, rc)
            raise (Usage if rc == 10 else Broken)(probs[0])
    denied = {os.path.realpath(out[j + 1]) for j in range(len(out) - 1) if out[j] == "--deny"}
    if os.path.realpath(root) not in denied:
        out += ["--deny", root]
    diff = out[out.index("--diff") + 1] if "--diff" in out else ""
    return out, {"root": root, "tier": tier, "diff": diff, "stem": stem}


def requirement_binding(root, requirement):
    """C-12 — is --requirement the perspective this review folder was written with? -> (exit, problems): 0 bound · 10 not bound ·
    11 unreadable. Bound = the --requirement bytes equal ROOT/review-perspective.md (the same source the Claude lenses get — F-762).
    A missing perspective file is not bound: the GPT pass would read a perspective nobody recorded for this review."""
    own = os.path.join(root, EVIDENCE_PERSPECTIVE)
    try:
        req = open(requirement, "rb").read()
    except OSError as e:
        return 11, [f"evidence binding: --requirement unreadable: {requirement}: {e}"]
    if not os.path.isfile(own):
        return 10, [f"{root} has no {EVIDENCE_PERSPECTIVE} — --requirement cannot be bound to this review's perspective (C-12)"]
    if open(own, "rb").read() != req:
        return 10, [f"--requirement {requirement} differs from {own} — the GPT pass would get another perspective than the Claude lenses (C-12)"]
    return 0, []


def evidence_binding(root, tier, diff, requirement=None):
    """F-646 — is this evidence folder the one gathered for this request? -> (exit, problems): 0 bound · 10 not bound · 11 unreadable.
    Bound = tier.txt's Tier (check_evidence_slots.tier_from_text — the checker's own six forms) equals --tier, and the --diff bytes equal
    the folder's review-surface.patch (else diff.patch). Serena or not, target.json or not — a complete folder of another review and a
    folder gathered for another Tier are both refused. With REQUIREMENT, the --requirement bytes must also equal the folder's
    review-perspective.md (C-12 · requirement_binding — resolve runs the same check, the gate's evidence-check argv carries no requirement)."""
    probs = []
    try:
        spec = importlib.util.spec_from_file_location("check_evidence_slots", os.path.join(HERE, "check_evidence_slots.py"))
        ces = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(ces)
        file_tier = ces.tier_file(root)
    except (OSError, ImportError, SyntaxError, AttributeError) as e:
        return 11, [f"evidence binding: cannot read tier.txt with check_evidence_slots.py: {type(e).__name__}: {e}"]
    if file_tier is None:
        probs.append(f"{root}/tier.txt has no readable Tier — the folder cannot be bound to this request")
    elif str(file_tier) != str(tier):
        probs.append(f"{root}/tier.txt says Tier {file_tier} but the request is Tier {tier} — a folder gathered for another Tier")
    own = next((os.path.join(root, n) for n in EVIDENCE_PATCHES if os.path.isfile(os.path.join(root, n))), None)
    try:
        req = open(diff, "rb").read()
    except OSError as e:
        return 11, probs + [f"evidence binding: --diff unreadable: {diff}: {e}"]
    if own is None:
        probs.append(f"{root} has no {' / '.join(EVIDENCE_PATCHES)} — the folder cannot be bound to this --diff")
    elif open(own, "rb").read() != req:
        probs.append(f"--diff {diff} differs from {own} — the evidence folder belongs to another review")
    if requirement is not None:
        rc, more = requirement_binding(root, requirement)
        if rc == 11:
            return 11, probs + more
        probs += more
    return (10 if probs else 0), probs


def _reject_stem(stem, rc):
    """A refused pre-check overwrites the stem's audit with a failed one (under the launcher's own OUT lock) — otherwise an earlier
    successful run of the same stem stays mergeable although this call was refused (review_merge.gpt_sidecars reads exit · isolation).
    A held lock = another run owns the stem · a missing folder = nothing to invalidate: both are left alone."""
    if not stem or not os.path.isdir(os.path.dirname(stem)):
        return
    try:
        os.mkdir(stem + ".json.lock")
    except OSError:
        return
    try:
        with open(stem + ".audit.json", "w", encoding="utf-8") as f:
            json.dump({"exit": rc, "isolationApplied": False,
                       "note": "evidence pre-check refused — GPT was not started · an earlier result of this stem is not this call's"}, f)
            f.write("\n")
    except OSError as e:
        print(f"GPT-CALL-WARN: could not invalidate {stem}.audit.json ({e})", file=sys.stderr)
    finally:
        os.rmdir(stem + ".json.lock")


def evidence_check(root, tier, diff, env=None, stem=""):
    """The gate's pre-check (F-646): binding first (no side effects), then check_evidence_slots.py ROOT --tier N (its stdout goes to stderr ·
    a PASS records the run start there). -> exit 0 · 10 (not bound · slot violation) · 11 (unreadable · checker could not judge).
    A refusal (10 · 11) invalidates the stem's earlier audit (_reject_stem)."""
    rc = _evidence_check(root, tier, diff, env)
    if rc:
        _reject_stem(stem, rc)
    return rc


def _evidence_check(root, tier, diff, env=None):
    rc, probs = evidence_binding(root, tier, diff)
    for p in probs:
        print(f"GPT-CALL-{'USAGE' if rc == 10 else 'BROKEN'}({rc}): {p} — GPT was not started", file=sys.stderr)
    if rc:
        return rc
    r = subprocess.run([sys.executable, "-B", os.path.join(HERE, "check_evidence_slots.py"), root, "--tier", str(tier)],
                       stdout=sys.stderr, stdin=subprocess.DEVNULL, env=env)
    if r.returncode == 0:
        return 0
    if r.returncode == 1:
        print(f"GPT-CALL-USAGE(10): evidence slots of {root} fail Tier {tier} (check_evidence_slots.py exit 1) — fill them, then call again · GPT was not started", file=sys.stderr)
        return 10
    print(f"GPT-CALL-BROKEN(11): check_evidence_slots.py could not judge {root} (exit {r.returncode}) — GPT was not started", file=sys.stderr)
    return 11


def launcher_policy(kind, root=ROOT, reg=None):
    """The launcher's policy for an independent kind (R-06 · SC-2) -> {ROLE, SCHEMA, SPAWN_LINE}."""
    reg = load(os.path.join(root, "scripts", "gpt-kinds.json")) if reg is None else reg
    k = reg["kinds"].get(kind)
    if not isinstance(k, dict) or k.get("launcher") != "independent":
        raise Usage(f"{kind!r} is not an independent kind")
    schema = os.path.join(root, k.get("schema") or "")
    if not k.get("schema") or not os.path.isfile(schema):
        raise Broken(f"kind {kind}: schema missing: {schema}")
    return {"ROLE": k.get("role") or "", "SCHEMA": schema, "SPAWN_LINE": NO_SPAWN_LINE}


def _read_audit(path):
    try:
        with open(path, encoding="utf-8") as f:
            a = json.load(f)
    except (OSError, ValueError) as e:
        raise Usage(f"audit unreadable: {path}: {e}")
    if not isinstance(a, dict):
        raise Usage(f"audit is not an object: {path}")
    return a


def write_plan(d, plan, error=""):
    ev = plan.get("evidence") or {}
    meta = {"ADAPTER": plan.get("adapter", ""), "LOCK": plan.get("lock", ""), "SESSION_IN": plan.get("session_in", ""),
            "CODEX_HOME": plan.get("codex_home", ""), "CLEANUP_ISO": plan.get("cleanup_iso", ""), "ISO_STATE": plan.get("iso_state", ""),
            "EVIDENCE_ROOT": ev.get("root", ""), "EVIDENCE_TIER": ev.get("tier", ""), "EVIDENCE_DIFF": ev.get("diff", ""),
            "EVIDENCE_STEM": ev.get("stem", ""),
            "ERROR": error.replace("\n", " ")}
    with open(os.path.join(d, "meta"), "w", encoding="utf-8") as f:
        f.write("".join(f"{k}={v}\n" for k, v in [*meta.items(), *(("ENV", f"{k}={v}") for k, v in plan.get("env", {}).items())]))
    with open(os.path.join(d, "argv"), "wb") as f:
        f.write(b"".join(a.encode("utf-8") + b"\0" for a in plan.get("argv", [])))
    if plan.get("compose"):
        with open(os.path.join(d, "compose.json"), "w", encoding="utf-8") as f:
            json.dump(plan["compose"], f, ensure_ascii=False)


def compose(d):
    with open(os.path.join(d, "compose.json"), encoding="utf-8") as f:
        spec = json.load(f)
    data = b""
    for p in spec["parts"]:
        if "text" in p:
            data += p["text"].encode("utf-8")
        else:
            with open(p["file"], "rb") as f:
                data += f.read()
    with open(spec["to"], "wb") as f:
        f.write(data)


SCHEMA_NULL = {"check", "micro-eval"}   # XE-08: check is judged by grep on severity words; micro-eval is a prose contract
# A2 — role files must not pin model / effort: the session choice (wrapper) decides. YAML `key: …`
PIN_YAML = re.compile(r"^\s*(model|model_reasoning_effort|reasoning_effort|effort)\s*:", re.M)


def role_pins(root=ROOT):
    """-> (violations, files checked) for gpt-skills/*/agents/*.yaml."""
    v, seen = [], 0
    for f in sorted(glob.glob(os.path.join(root, "gpt-skills", "*", "agents", "*.yaml"))):
        seen += 1
        txt = open(f, encoding="utf-8", errors="replace").read()
        for m in PIN_YAML.finditer(txt):
            v.append(f"{os.path.relpath(f, root)}:{txt[:m.start()].count(chr(10)) + 1}: pins {m.group(1)} — role files must not pin model / effort (A2)")
    return v, seen


def lint(reg=None, root=ROOT):
    """Registry invariants + role-file pins. -> list of violations."""
    v = []
    try:
        reg = load(os.path.join(root, "scripts", "gpt-kinds.json")) if reg is None else reg
    except Broken as e:
        return [str(e)]
    kinds = reg["kinds"]
    v += role_pins(root)[0]
    v += lint_allow(reg, root)
    for name in sorted(CORE13 - set(kinds)):
        v.append(f"core kind missing: {name}")
    for name, k in sorted(kinds.items()):
        bad = FORBIDDEN_KEYS & set(k)
        if bad:
            v.append(f"{name}: forbidden keys {sorted(bad)} — model / effort / sandbox / timeout belong to the adapters")
        lau = k.get("launcher")
        if lau not in LAUNCHERS or k.get("mode") not in LAUNCHERS[lau][1]:
            v.append(f"{name}: launcher/mode {lau}/{k.get('mode')} not one of {LAUNCHERS}")
        if k.get("skill_delivery") not in DELIVERY:
            v.append(f"{name}: skill_delivery {k.get('skill_delivery')!r}")
        if k.get("skill_delivery") in ("inject", "path", "implicit", "iso-copy") and not k.get("role"):
            v.append(f"{name}: skill_delivery {k.get('skill_delivery')} without role")
        if k.get("skill_delivery") in ("inject", "path") and not os.path.isfile(os.path.join(root, "gpt-skills", f"fz-{k['role']}", "SKILL.md")):
            v.append(f"{name}: role skill gpt-skills/fz-{k.get('role')}/SKILL.md missing")
        if k.get("schema") and not os.path.isfile(os.path.join(root, k["schema"])):
            v.append(f"{name}: schema {k['schema']} missing")
        if k.get("independence") not in INDEPENDENCE:
            v.append(f"{name}: independence {k.get('independence')!r}")
        if k.get("mode") == "resume" and k.get("independence") != "resumes-session":
            v.append(f"{name}: a resume kind continues a session — independence must be resumes-session")
        if any(f not in fixed_ok(name) for f in (k.get("fixed_args") or [])):
            v.append(f"{name}: fixed_args {k.get('fixed_args')} outside {sorted(fixed_ok(name))}")
        if name in SCHEMA_NULL and k.get("schema"):
            v.append(f"{name}: must have schema null — check is judged by severity words (a schema's 'critical': 0 reads as fail) and micro-eval is prose (XE-08)")
        if k.get("mode") == "resume":
            target = kinds.get(k.get("resumes") or "")
            if not isinstance(target, dict):
                v.append(f"{name}: a resume kind names the kind it continues (resumes) — got {k.get('resumes')!r}")
            elif "--ephemeral" in (target.get("fixed_args") or []):
                v.append(f"{name}: continues {k['resumes']}, which is --ephemeral — the resume would find no session (XE-09)")
        if lau == "wrapper" and k.get("mode") == "review" and k.get("role") and k.get("skill_delivery") != "implicit":
            v.append(f"{name}: review mode takes no prompt — its role is implicit (CLI choice), not {k.get('skill_delivery')!r}")
        if lau == "independent" and name.startswith("verify"):
            v.append(f"{name}: plan verification cannot be an isolated first pass — its inputs are Claude artifacts (XE-11)")
        if lau == "independent":
            ins = k.get("inputs") or {}
            alln = set(ins.get("required") or []) | set(ins.get("optional") or [])
            if set(ins) - INDEP_KEYS or not ins.get("required") or "passthrough" in ins:
                v.append(f"{name}: an independent kind lists its inputs (required · optional · …) — no passthrough (D6)")
            if not (set(ins.get("repeatable") or []) | set(ins.get("flags") or [])) <= alln:
                v.append(f"{name}: repeatable / flags must be listed inputs")
            if set(ins.get("experimental_only") or []) & alln:
                v.append(f"{name}: an E8 input cannot also be a normal input")
            if k.get("pre_check") and not set(PRE_CHECKS.get(k["pre_check"]) or ["?"]) <= set(ins.get("required") or []):
                v.append(f"{name}: pre_check {k['pre_check']!r} needs its inputs {list(PRE_CHECKS.get(k['pre_check']) or [])} as required inputs (F-646)")
        elif k.get("pre_check"):
            v.append(f"{name}: pre_check runs before the launcher — an independent kind only (F-646)")
        if k.get("cd_guard") and (lau != "wrapper" or k["cd_guard"] not in CD_GUARDS or "cd" not in ((k.get("inputs") or {}).get("required") or [])):
            v.append(f"{name}: cd_guard {k['cd_guard']!r} needs a wrapper kind with a required --cd and one of {sorted(CD_GUARDS)} (F-907)")
        rec = k.get("recipe")
        if rec:
            rp = os.path.join(root, rec)
            body = open(rp, encoding="utf-8").read() if os.path.isfile(rp) else ""
            if not re.search(r'gpt-call\.sh["\']?\s+' + re.escape(name) + r'(\s|$|`)', body):
                v.append(f"{name}: recipe {rec} shows no `gpt-call.sh {name}` call — a stale pointer or a recipe that bypasses the gate")
        else:
            v.append(f"{name}: a kind needs a recipe — the document that shows its gate call")
    return v


# ── consumer lint (Z-04): a caller says WHAT through scripts/gpt-call.sh; HOW stays in the registry ──────────────────────
RECIPE_RE = [re.compile(r'gpt-exec\.sh["\']?\s+(review|exec|resume)\b'), re.compile(r'gpt_independent\.sh["\']?\s+(plan|review)\b'),
             re.compile(r'--inject-skill\b'), re.compile(r'--gpt-skill-path\b'), re.compile(r'get_gpt_skill_path\s+"')]
E_IDS = {f"E{i}" for i in range(1, 9)}   # registered exceptions (Z-04): E1 --model/--effort … E8 frozen measurement manifests
CONSUMER_DIRS = ("skills", "modules", "guides")


def bash_blocks(text):
    """-> [(first line number, [lines])] of ```bash fences."""
    out, lines, i = [], text.split("\n"), 0
    while i < len(lines):
        if lines[i].strip() == "```bash":
            j = i + 1
            while j < len(lines) and lines[j].strip() != "```":
                j += 1
            out.append((i + 2, lines[i + 1:j]))
            i = j
        i += 1
    return out


def lint_consumers(root=ROOT, only=None, reg=None):
    """-> (violations, files scanned, bash blocks scanned)."""
    reg = load(os.path.join(root, "scripts", "gpt-kinds.json")) if reg is None else reg
    allow = reg.get("consumer_allow") or []
    if only:
        files = list(only)
    else:
        files = sorted(os.path.relpath(f, root) for d in CONSUMER_DIRS
                       for f in glob.glob(os.path.join(root, d, "**", "*.md"), recursive=True))
    v, nb = [], 0
    for rel in files:
        path = os.path.join(root, rel)
        if not os.path.isfile(path):
            v.append(f"{rel}: file not found")
            continue
        for start, block in bash_blocks(open(path, encoding="utf-8", errors="replace").read()):
            nb += 1
            for off, line in enumerate(block):
                if line.strip().startswith("#"):
                    continue
                if any(rx.search(line) for rx in RECIPE_RE) and not any(a.get("file") == rel and re.search(a.get("line_re", "$^"), line) for a in allow):
                    v.append(f"{rel}:{start + off}: hand-assembled GPT recipe — call scripts/gpt-call.sh <kind>: {line.strip()[:110]}")
    return v, len(files), nb


# ── kind-name lint: a literal kind word after gpt-call.sh names a registry kind ──────────────────────────────────────────
# An unknown kind fails only when the call runs (exit 10), so a typo or a renamed / dropped kind in a page stays silent until then.
# Command shapes only: inside a fence of any info string (``` · ```bash · ```yaml · ~~~ — closed by the same mark at least as long,
# code to the end when unclosed) · inside a backtick code span · the line-head command (indent and NAME=value prefixes allowed) ·
# every line of workflows/*.js. A word in .md prose ("The gate scripts/gpt-call.sh is …") is not a call and is not read.
# A variable ("$KIND", ${K}) or a placeholder (<kind>, {kind}, KIND) does not start with a lowercase letter
# and is not a kind word; a quoted literal ("review") is. The word runs over ASCII letters · digits · _ · - (verify_x is not read as
# verify; a Korean particle ends it). Own scope, not CONSUMER_DIRS — widening that would widen the bash-block and round lints too.
# Approximate: a kind word on the next line after a `\` continuation, or a kind held in a variable, is not checked; a code span over
# two lines, HTML <code>, a fence inside a `>` quote and a 4-space indented block are not read as code, nor a second call after `;`
# on a prose line; an English sentence that opens with the script name at the line head ("gpt-call.sh wraps …") is still read as a call.
KIND_REF_RE = re.compile(r'gpt-call\.sh["\']?\s+["\']?([a-z][A-Za-z0-9_-]*)')
KIND_REF_FENCE_RE = re.compile(r'\s*(`{3,}|~{3,})(.*)')   # a fence line; a ``` info string holding a backtick is an inline span instead
KIND_REF_HEAD_RE = re.compile(r'\s*(?:[A-Za-z_][A-Za-z0-9_]*=\S*\s+)*[^\s`]*(?=gpt-call\.sh)')   # ends where the line-head command's script name starts
KIND_REF_DIRS = ("skills", "modules", "guides", "agents")   # *.md, plus workflows/**/*.js and KIND_REF_FILES
KIND_REF_FILES = ("README.md", "CLAUDE.md")


def code_spans(line):
    """-> [(start, end)] of the backtick code spans on one line: a run of n backticks opens, the next run of exactly n closes it
    (an opener without its closer is a literal backtick)."""
    runs, out, i = [m.span() for m in re.finditer(r'`+', line)], [], 0
    while i < len(runs):
        n = runs[i][1] - runs[i][0]
        j = next((k for k in range(i + 1, len(runs)) if runs[k][1] - runs[k][0] == n), None)
        if j is None:
            i += 1
        else:
            out.append((runs[i][1], runs[j][0]))
            i = j + 1
    return out


def kind_ref_files(root=ROOT):
    """The files the kind-word lints read: *.md under KIND_REF_DIRS, workflows/**/*.js and KIND_REF_FILES."""
    return sorted([os.path.relpath(f, root) for d in KIND_REF_DIRS for f in glob.glob(os.path.join(root, d, "**", "*.md"), recursive=True)]
                  + [os.path.relpath(f, root) for f in glob.glob(os.path.join(root, "workflows", "**", "*.js"), recursive=True)]
                  + [f for f in KIND_REF_FILES if os.path.isfile(os.path.join(root, f))])


def kind_ref_hits(root, files):
    """-> (rel, lineno, lines, match, span, in_fence) per `gpt-call.sh <word>` hit. span = the backtick span holding the hit
    (markdown outside a fence only) · in_fence = inside a markdown fence. A missing file yields (rel, 0, None, None, None, False)."""
    for rel in files:
        path = os.path.join(root, rel)
        if not os.path.isfile(path):
            yield rel, 0, None, None, None, False
            continue
        lines = open(path, encoding="utf-8", errors="replace").read().split("\n")
        md, fence = rel.endswith(".md"), None   # fence: the open fence's mark (``` · ~~~ run) while inside one
        for i, line in enumerate(lines, 1):
            f = KIND_REF_FENCE_RE.match(line) if md else None
            if f and fence is None and not (f.group(1)[0] == "`" and "`" in f.group(2)):
                fence = f.group(1)
                continue
            if f and fence is not None and f.group(1)[0] == fence[0] and len(f.group(1)) >= len(fence) and not f.group(2).strip():
                fence = None
                continue
            spans = code_spans(line) if md and fence is None else []
            for m in KIND_REF_RE.finditer(line):
                yield rel, i, lines, m, next(((s, e) for s, e in spans if s <= m.start() < e), None), fence is not None


def lint_kind_refs(root=ROOT, reg=None, only=None):
    """-> (violations, literal kind words checked)."""
    reg = load(os.path.join(root, "scripts", "gpt-kinds.json")) if reg is None else reg
    v, n = [], 0
    for rel, i, lines, m, span, in_fence in kind_ref_hits(root, list(only) if only else kind_ref_files(root)):
        if m is None:
            v.append(f"{rel}: file not found")
            continue
        line = lines[i - 1]
        prose = rel.endswith(".md") and not in_fence   # outside a fence a hit counts only in a backtick span or as the line-head command
        head = KIND_REF_HEAD_RE.match(line) if prose else None
        if prose and not (span or (head and head.end() == m.start())):
            continue
        n += 1
        if m.group(1) not in reg["kinds"]:
            v.append(f"{rel}:{i}: `gpt-call.sh {m.group(1)}` — {m.group(1)!r} is not a registry kind (scripts/gpt-kinds.json): "
                     f"{line.strip()[:100]}")
    return v, n


KIND_REF_ROOTED_RE = re.compile(r'\$\{?FZ_PLUGIN_ROOT\}?["\']?/scripts/["\']?$')   # the script path starts at the plugin root variable
KIND_ARG_RE = re.compile(r'^--([a-z][a-z0-9-]*)(=)?')
PLACEHOLDER_RE = re.compile(r"<[^<>\s]+>|(?<!\$)\{[^{}]*\}")   # 문서 자리표시 `<파일>` · `{설명 글}` — 셸에서는 리다이렉트 · 낱말 조각이라 낱말 하나로 바꿔 읽는다(`${NAME}` 은 그대로)
PROSE_PAREN_RE = re.compile(r"\([^()]*[^\x00-\x7f][^()]*\)")   # 문서 설명 괄호 `(있는 것만 · F-785)` — 한글 등 비 ASCII 를 담은 괄호는 셸 부분식이 아니라 지운다


def command_options(text):
    """ISSUE-007 — the options a doc command really passes: shell words up to the first comment or boundary (`;` `&&` `||` `|` `&`
    newline), the value word of a value input (VALUE_INPUTS — the launcher's own table) skipped. None = not readable as shell words."""
    spec = importlib.util.spec_from_file_location("shell_tokens", os.path.join(HERE, "shell_tokens.py"))
    st = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(st)
    toks = st.lex(PROSE_PAREN_RE.sub("", PLACEHOLDER_RE.sub("X", text)), fragment=True)
    if st.is_unknown(toks):
        return None
    got, skip = set(), False
    for t in toks:
        if isinstance(t, st.Op):
            break
        if not isinstance(t, st.Word):
            continue
        if skip:
            skip = False
            continue
        m = KIND_ARG_RE.match(t.text)
        if m:
            got.add(m.group(1))
            skip = m.group(2) is None and m.group(1) in VALUE_INPUTS
    return got


def lint_required_args(root=ROOT, reg=None, only=None):
    """F-998 — a runnable `gpt-call.sh <kind>` command in the markdown docs carries every required input of its kind (registry
    inputs.required · `scope` = one of --base / --uncommitted / --commit). Runnable = the line-head command (in or out of a fence),
    or a hit whose script path starts at the plugin root variable inside a backtick span or a fence. A bare `gpt-call.sh review --base`
    in a table or prose names a flag and is not checked. The command runs to the end of its span — a line command to the end of the
    line, joined over trailing backslashes — and stops at the next `gpt-call.sh`. -> (violations, runnable commands checked)."""
    reg = load(os.path.join(root, "scripts", "gpt-kinds.json")) if reg is None else reg
    v, n = [], 0
    files = [f for f in (list(only) if only else kind_ref_files(root)) if f.endswith(".md")]
    for rel, i, lines, m, span, in_fence in kind_ref_hits(root, files):
        if m is None or m.group(1) not in reg["kinds"]:
            continue
        line = lines[i - 1]
        head = KIND_REF_HEAD_RE.match(line)
        rooted = (span or in_fence) and KIND_REF_ROOTED_RE.search(line[span[0] if span else 0:m.start()])
        if not (head and head.end() == m.start() or rooted):
            continue
        if span:
            text = line[m.end():span[1]]
        else:
            text, j = line[m.end():], i
            while text.rstrip().endswith("\\") and j < len(lines):
                text, j = text.rstrip()[:-1] + " " + lines[j], j + 1
        nxt = KIND_REF_RE.search(text)
        text = text[:nxt.start()] if nxt else text
        got, req = command_options(text), list((reg["kinds"][m.group(1)].get("inputs") or {}).get("required") or [])
        n += 1
        if got is None:
            v.append(f"{rel}:{i}: `gpt-call.sh {m.group(1)}` is not readable as shell words — the required inputs cannot be checked "
                     f"(ISSUE-007): {line.strip()[:100]}")
            continue
        miss = [f"--{r}" for r in req if r != "scope" and r not in got] + \
            ([" / ".join(f"--{s}" for s in SCOPES)] if "scope" in req and not got & set(SCOPES) else [])
        if miss:
            v.append(f"{rel}:{i}: `gpt-call.sh {m.group(1)}` lacks required {', '.join(miss)} (scripts/gpt-kinds.json inputs.required) — "
                     f"the launcher refuses it (exit 10): {line.strip()[:100]}")
    return v, n


def lint_allow(reg, root=ROOT):
    v = []
    for i, a in enumerate(reg.get("consumer_allow") or []):
        if not isinstance(a, dict) or not os.path.isfile(os.path.join(root, a.get("file", ""))):
            v.append(f"consumer_allow[{i}]: file missing: {a.get('file') if isinstance(a, dict) else a!r}")
            continue
        if a.get("exception") not in E_IDS or not (a.get("reason") or "").strip():
            v.append(f"consumer_allow[{i}]: needs an exception id E1-E8 and a reason — an unaudited allow row is a bypass")
        try:
            re.compile(a.get("line_re") or "")
        except re.error as e:
            v.append(f"consumer_allow[{i}]: line_re does not compile: {e}")
        if not a.get("line_re"):
            v.append(f"consumer_allow[{i}]: line_re is empty")
    return v


PLUGIN_VAR = "${CLAUDE_PLUGIN_ROOT}/"   # 하네스가 allowed-tools 안에서 설치 경로로 바꾼다
GATE_PERM = f"Bash({PLUGIN_VAR}scripts/gpt-call.sh*)"
BASH_RULE_RE = re.compile(r"\bBash\b(?:\(([^()]*)\))?")
PLAIN_COMMANDS = {"cd", "cmp", "cp", "gh", "git", "grep", "xcodebuild"}   # 경로 없이 사전 승인하는 명령은 이것뿐이다 — 그 밖의 이름은 뒤에 온 것을 돌린다고 본다
SHARED_CALL_RE = re.compile(r'\$\{(?:FZ|CLAUDE)_PLUGIN_ROOT[^}]*\}["\']?/scripts/')


def rule_script(rule):
    """The script path a Bash rule opens (quotes dropped) — `*` = anything, None = a plain command such as `git diff *`."""
    words = re.sub(r"[\"']", "", rule or "").split() or ["*"]
    if words[0] in PLAIN_COMMANDS:
        return None
    return words[0] if re.search(r"[*/]", words[0]) else (words[1:2] or ["*"])[0]


def rule_problem(path, root):
    """Why this script path may not be pre-approved, or None. Judged on the real path (`..` and links resolved), not on its spelling."""
    full = os.path.join(root, path[len(PLUGIN_VAR):]) if path.startswith(PLUGIN_VAR) else ""
    fixed = full.split("*")[0]
    if not full or not all(os.path.realpath(p).startswith(os.path.realpath(root) + os.sep) for p in (full, fixed)):
        return f"opens scripts outside the plugin folder — write {PLUGIN_VAR}… (or add the command to PLAIN_COMMANDS)"
    return None if os.path.exists(fixed) else "names nothing in the plugin folder"


def lint_allowed_tools(root=ROOT):
    """Every skill's Bash pre-approvals stay inside the plugin folder (F-1412): each rule that runs a script names one there, a skill
    with its own scripts/ grants that folder, and a skill that pre-approves commands and calls the shared scripts/ grants that one too.
    A skill that may call GPT — its allowed-tools grant the wrapper or the launcher, or its body calls the gate — must grant the gate.
    -> (violations, GPT-calling skills checked)."""
    v, n = [], 0
    # 스킬 머리 = 공용 판독기(이어진 줄 접기 포함) — 여기서만 싣는다: GPT 호출 경로는 이 모듈 없이도 돈다
    spec = importlib.util.spec_from_file_location("fz_readers", os.path.join(HERE, "fz_readers.py"))
    readers = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(readers)
    for f in sorted(glob.glob(os.path.join(root, "skills", "*", "SKILL.md"))):
        text = open(f, encoding="utf-8", errors="replace").read()
        head, split = readers.folded_frontmatter(text), readers.split_frontmatter(text)
        tools = (head[0].get("allowed-tools") or "") if head else ""   # 스킬 다수가 `>-` 로 여러 줄에 적는다
        body = split[1] if split else text
        rel, name = os.path.relpath(f, root), os.path.basename(os.path.dirname(f))
        rules = [m.group(1) for m in BASH_RULE_RE.finditer(tools)]
        paths = [p for p in map(rule_script, rules) if p]
        v += [f"{rel}: allowed-tools `{p}` {why}" for p in paths for why in [rule_problem(p, root)] if why]
        own = f"{PLUGIN_VAR}skills/{name}/scripts/"
        if os.path.isdir(os.path.join(os.path.dirname(f), "scripts")) and not any(p.startswith(own) for p in paths):
            v.append(f"{rel}: has its own scripts/ but allowed-tools lack a rule for {own}")
        if rules and SHARED_CALL_RE.search(body) and not any(p.startswith(PLUGIN_VAR + "scripts/") for p in paths):   # 셸 규칙이 하나도 없는 스킬은 늘 묻기로 한 것이다
            v.append(f"{rel}: calls the shared scripts/ but allowed-tools lack a rule for {PLUGIN_VAR}scripts/")
        if "gpt-exec.sh" in tools or "gpt_independent.sh" in tools or "scripts/gpt-call.sh" in body:
            n += 1
            if GATE_PERM not in tools:
                v.append(f"{rel}: may call GPT but allowed-tools lack {GATE_PERM}")
    if n == 0:
        v.append("allowed-tools: no GPT-calling skill found — the check measured nothing")
    return v, n


# ── round-cap wiring (C-S05): a counted-kind call line names its artifact family ──────────────────────────────────────
# Canonical: modules/cross-validation.md § 재검증 라운드 상한. The gate counts a call only when the caller names the family (--artifact, or
# env FZ_GPT_ARTIFACT) — a call line without it is outside the cap and the gate says nothing, so this lint does. Pages use the argument:
# a command with an env prefix cannot be pre-approved safely (F-1412). Counted kinds = the KIND_SLOTS keys of the
# linted tree's scripts/gpt_rounds.py, read as a literal (counted_kinds — never imported). A call line is `gpt-call.sh <counted kind>`
# followed by an input (`--…`) on the same line, prose or ```bash alike (skill steps name their calls in prose); a mention without
# inputs is not. Every page under CONSUMER_DIRS is in scope — a new page is checked by default.
# Line-level exemptions (page, line regex, why) — generic call-form examples, not pipeline call sites. A row covers only the lines
# its regex matches, and a row that matches no counted call line in its scanned page is stale and fails the lint (audited like
# consumer_allow / lint_allow), so an example cannot shield a real call line on the same page.
ROUND_EXEMPT = (
    ("skills/fz-gpt/SKILL.md", r'gpt-call\.sh" verify --cd "\$GIT_ROOT" --out "\$F" --prompt-file P ',
     "call form of an explicit /fz-gpt verify (custom instruction) - not a pipeline artifact"),
    ("modules/fz-gpt-bash-hygiene.md", r'gpt-call\.sh" verify --cd "\$WORK_DIR" --out "\$RESULT_FILE" --prompt-file /tmp/gpt-prompt\.txt',
     "hygiene template kept as a reference of what the wrapper does"),
    ("modules/fz-gpt-bash-hygiene.md", r'gpt-call\.sh" verify --cd "\$GIT_ROOT" --out "\$F" --prompt-file P \[--model M\]',
     "section 8 interface synopsis - the exec form with its optional flags"),
    ("modules/cross-validation.md", r'gpt-call\.sh" verify --cd "\$GIT_ROOT" --out "\$OUT" --prompt-file "\$P"\s*$',
     "call-contract example - the contract line points counted calls to the round-cap section"),
)


def counted_kinds(root=ROOT):
    """-> sorted counted kinds: the keys of KIND_SLOTS in <root>/scripts/gpt_rounds.py, read with ast.literal_eval.
    ⛔ Do not import gpt_rounds (here or at module top): it imports this module at its own top (sys.path + `import gpt_kinds`), so
    an import is a cycle, and it would run another tree's module code (sys.path, dont_write_bytecode, a second gpt_kinds).
    Missing, unparsable or not a literal -> Broken (measured nothing, not zero call lines)."""
    path = os.path.join(root, "scripts", "gpt_rounds.py")
    try:
        with open(path, encoding="utf-8") as f:
            tree = ast.parse(f.read(), path)
    except (OSError, SyntaxError, ValueError) as e:
        raise Broken(f"round lint: KIND_SLOTS unreadable from {path}: {type(e).__name__}: {e}")
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "KIND_SLOTS" for t in node.targets):
            try:
                slots = ast.literal_eval(node.value)
            except (ValueError, TypeError, SyntaxError) as e:
                raise Broken(f"round lint: KIND_SLOTS in {path} is not a literal: {e}")
            if not isinstance(slots, dict) or not slots:
                raise Broken(f"round lint: KIND_SLOTS in {path} is empty or not a dict")
            return sorted(slots)
    raise Broken(f"round lint: no top-level KIND_SLOTS assignment in {path}")


def round_call_re(kinds):
    """`gpt-call.sh <kind> --…` — longest kind first so verify-gates is not read as verify."""
    alt = "|".join(re.escape(k) for k in sorted(kinds, key=len, reverse=True))
    return re.compile(r'gpt-call\.sh["\']?\s+(' + alt + r')(?![-\w])\s+--')


def lint_rounds(root=ROOT, only=None, kinds=None, exempt=ROUND_EXEMPT):
    """-> (violations, counted call lines checked). Exempt lines are not counted; an exempt row that matches no counted call line in
    a scanned page is stale (a violation)."""
    rx = round_call_re(counted_kinds(root) if kinds is None else kinds)
    if only:
        files = list(only)
    else:
        files = sorted(os.path.relpath(f, root) for d in CONSUMER_DIRS
                       for f in glob.glob(os.path.join(root, d, "**", "*.md"), recursive=True))
    v, n, used = [], 0, set()
    for rel in files:
        path = os.path.join(root, rel)
        if not os.path.isfile(path):
            v.append(f"{rel}: file not found")
            continue
        for i, line in enumerate(open(path, encoding="utf-8", errors="replace").read().split("\n"), 1):
            for m in rx.finditer(line):
                text = line.rstrip().rstrip("\\")[m.end(1):next((e for s, e in code_spans(line) if s <= m.start() < e), len(line))]
                if "artifact" in (command_options(text) or ()):
                    n += 1
                    continue
                rows = [j for j, (page, line_re, _) in enumerate(exempt) if page == rel and re.search(line_re, line)]
                if rows:
                    used.update(rows)
                    continue
                n += 1
                v.append(f"{rel}:{i}: `gpt-call.sh {m.group(1)}` call line without --artifact <family> — outside the round cap "
                         f"(modules/cross-validation.md § 재검증 라운드 상한): {line.strip()[:100]}")
    for j, (page, _, why) in enumerate(exempt):
        if page in files and j not in used:
            v.append(f"round exempt row {j} ({page}): matches no counted call line — stale, drop it or fix its regex")
        if not why.strip():
            v.append(f"round exempt row {j} ({page}): no reason — an unaudited exemption is a bypass")
    return v, n


# ── generated tables in skills/fz-gpt/SKILL.md ───────────────────────────────────────────────────────────────────────
TABLE_DOC = os.path.join("skills", "fz-gpt", "SKILL.md")
BLOCK_NAMES = ("count", "roles", "kinds")


def _markers(name):
    return (f"<!-- gpt-kinds:{name} — generated by scripts/gpt_kinds.py table --write · do not edit -->", f"<!-- /gpt-kinds:{name} -->")


def _delivery(k):
    d, mode = k.get("skill_delivery"), k.get("mode")
    if d == "implicit":
        return "`review` 모드 — CLI 가 역할 스킬을 고른다(`--gpt-skill` 은 텔레메트리 라벨)" if mode == "review" else "`exec` — 이름만 넘긴다(`--gpt-skill` · 본문 주입 없음)"
    return {"inject": "`exec` + 래퍼가 본문 주입(`--inject-skill`)", "path": "`resume` + 정문이 본문을 앞에 붙임 · `--gpt-skill-path`(판정만)",
            "iso-copy": "격리 런처 — 격리 홈의 스킬 사본", None: "역할 없음"}[d]


def render(reg, root=ROOT):
    kinds = reg["kinds"]
    core = [n for n in kinds if kinds[n].get("tier") == "core"]
    out = {"count": [f"> 호출 kind {len(kinds)}개 = core {len(core)} · 보조 {len(kinds) - len(core)}. 정본 `scripts/gpt-kinds.json` · 호출 `scripts/gpt-call.sh <kind>`"]}
    roles = {}
    for n in kinds:
        r = kinds[n].get("role")
        if r:
            roles.setdefault(r, []).append(n)
    rows = ["| 역할 | 스킬 | kind | 전달 |", "|------|------|------|------|"]
    for r, ns in roles.items():
        ways = sorted({_delivery(kinds[n]) for n in ns})
        skill = f"fz-{r}" if os.path.isfile(os.path.join(root, "gpt-skills", f"fz-{r}", "SKILL.md")) else f"{r} (GPT CLI system skill)"
        rows.append(f"| {r} | {skill} | {', '.join(ns)} | {' / '.join(ways)} |")
    out["roles"] = rows
    rows = ["| kind | 실행 | 용도 | 호출자 |", "|------|------|------|--------|"]
    for n in kinds:
        k = kinds[n]
        how = f"런처 {k['mode']}" if k.get("launcher") == "independent" else f"래퍼 {k['mode']}"
        rows.append(f"| **{n}** | {how} | {k.get('purpose', '')} | {' · '.join(k.get('callers') or []) or f'명시 호출 전용(`/fz-gpt {n}`)'} |")
    out["kinds"] = rows
    return out


def table(root=ROOT, write=False):
    """-> list of problems (empty = in sync). With write=True, rewrites the blocks in place first."""
    path = os.path.join(root, TABLE_DOC)
    text = open(path, encoding="utf-8").read()
    gen = render(load(os.path.join(root, "scripts", "gpt-kinds.json")), root)
    problems = []
    for name in BLOCK_NAMES:
        b, e = _markers(name)
        if text.count(b) != 1 or text.count(e) != 1 or text.index(b) > text.index(e):
            problems.append(f"{TABLE_DOC}: generated block '{name}' markers missing or repeated")
            continue
        i, j = text.index(b) + len(b), text.index(e)
        want = "\n" + "\n".join(gen[name]) + "\n"
        if text[i:j] != want:
            if write:
                text = text[:i] + want + text[j:]
            else:
                problems.append(f"{TABLE_DOC}: generated block '{name}' differs from the registry — run gpt_kinds.py table --write")
    if write and not problems:
        open(path, "w", encoding="utf-8").write(text)
    return problems


# ── declared callers vs real wiring (F-467) ──────────────────────────────────────────────────────────────────────────
# A caller label in the registry is a claim ("/fz-pr 전" runs final). Two directions are checked:
#   undeclared — a skill step really calls the kind (front door or /fz-gpt) but the registry does not name that skill;
#   unwired    — a declared label names a skill or module whose text (one hop through the modules it cites) never names the kind.
# /fz pipeline chains are wiring too (modules/pipelines.md `### N.` section · `| 체인 | fz-gpt <kind> |` row): a kind a section
#   chains cites that section in a caller label (`modules/pipelines.md §N`), and a label citing §N belongs to a kind §N chains.
# fz-gpt itself documents every kind for explicit use, so its own pages are recipes, not callers. A line that says
# "명시 호출" documents how a user calls a kind by hand (e.g. "commit/pr 전 → gpt check 는 명시 호출 전용") — not wiring.
CALLER_TOKEN = re.compile(r"(/fz(?:-[a-z]+)*)(?![\w-])|(modules/[\w.-]+\.md)")
EXPLICIT_ONLY = "명시 호출"
PIPELINES = "modules/pipelines.md"
PIPE_CITE = re.compile(re.escape(PIPELINES) + r"\s*§(\d+)")


def _strict(kind):
    return re.compile(r'gpt-call\.sh"?\s+' + re.escape(kind) + r"(?![-\w])|/fz-gpt\s+" + re.escape(kind) + r"(?![-\w])")


def _loose(kind):
    return re.compile(r"(?:gpt-call\.sh\"?\s+|fz-gpt\s+|`)" + re.escape(kind) + r"(?![-\w])")


def _skill_files(root, skill):
    d = os.path.join(root, "skills", skill)
    return [p for p in [os.path.join(d, "SKILL.md")] + sorted(glob.glob(os.path.join(d, "references", "*.md"))) if os.path.isfile(p)]


def _read(p):
    return open(p, encoding="utf-8", errors="replace").read()


def callers_scan(root=ROOT, reg=None):
    """-> {kind: [skill, ...]} — skills (not fz-gpt) whose own pages really call the kind."""
    reg = load(os.path.join(root, "scripts", "gpt-kinds.json")) if reg is None else reg
    skills = sorted(os.path.basename(os.path.dirname(p)) for p in glob.glob(os.path.join(root, "skills", "*", "SKILL.md")))
    texts = {s: "\n".join(l for p in _skill_files(root, s) for l in _read(p).split("\n") if EXPLICIT_ONLY not in l)
             for s in skills if s != "fz-gpt"}
    return {n: sorted(s for s, t in texts.items() if _strict(n).search(t)) for n in reg["kinds"]}


def pipeline_chains(root=ROOT):
    """-> {section number: {kind, ...}} — the kinds each `| 체인 |` row of modules/pipelines.md runs after `fz-gpt`."""
    p, out, sec = os.path.join(root, PIPELINES), {}, None
    for line in _read(p).split("\n") if os.path.isfile(p) else []:
        m = re.match(r"###\s+(\d+)\.\s", line)
        if m:
            sec = m.group(1)
        elif sec and line.startswith("| 체인 |"):
            out.setdefault(sec, set()).update(re.findall(r"fz-gpt\s+([a-z][a-z0-9-]*)", line))
    return out


# A page may still name a kind beside its schema or its caller by hand. That line must agree with the registry — two shapes only:
#   schema — one schema file on the line, and the kinds named there (`kind` in backticks, or a/b/c with two or more kinds) all use it;
#   caller — a table row headed by a skill (`| /fz-x | … → kind |`) names a kind whose registry callers name that skill.
SCHEMA_FILE = re.compile(r"\bgpt_[a-z_]+_schema\.json")
NO_SCHEMA = re.compile(r"스키마(?:가|는|도|를)?\s*(?:없|쓰지)|본문을 (?:그대로 )?(?:받는다|받고|낸다|내고|돌려|반환)|자유 서식(?!이 아니|이 아닌| 대신)|no schema|does(?:n't| not) use a schema|returns? (?:plain )?text")   # 이 말의 주어인 kind 는 스키마를 쓴다는 주장이 아니다
CLAUSE_END = re.compile(SCHEMA_FILE.pattern + r"|[가-힣]다 ·|[가-힣]고 |\((?=[a-z`])")   # 스키마 이름이나 앞 절이 끝난 자리
SLASH_LIST = re.compile(r"(?<![\w/`.-])[a-z][a-z-]*(?:/[a-z][a-z-]*)+(?![\w/.-])")
PATH_LIKE = re.compile(r"[\w/-]+\.(?:md|json|js|py|sh)\b")
CALL_TABLE = re.compile(r"서브커맨드|\bkind\b|gpt", re.I)
ROW_SKILL = re.compile(r"\|\s*`?(/fz(?:-[a-z]+)*)(?![\w-])")


def prose_drift(reg, root=ROOT):
    kinds, problems = reg["kinds"], []
    for rel in kind_ref_files(root):
        if not rel.endswith(".md") or rel.endswith("/rationale.md"):
            continue
        table = False
        for i, line in enumerate(_read(os.path.join(root, rel)).split("\n"), 1):
            for part in re.split(r";\s", line):                      # a kind after the semicolon is another statement
                files = set(SCHEMA_FILE.findall(part))
                if len(files) != 1:
                    continue
                said = part
                for m in NO_SCHEMA.finditer(part):   # 앞 절이 끝난 자리와 이 말 사이가 그 주어다 — 같은 길이의 빈칸으로 지워 자리를 지킨다
                    start = max((s.end() for s in CLAUSE_END.finditer(part, 0, m.start())), default=0)
                    said = said[:start] + " " * (m.end() - start) + said[m.end():]
                named = [k for t in re.findall(r"`([a-z][a-z-]*)`|\*\*([a-z][a-z-]*)\*\*|-- ([a-z][a-z-]*)(?![A-Za-z0-9_./-])", said) for k in t if k in kinds]   # 백틱 · 굵은 글씨(닫는 표시까지) · 목록의 `-- 이름`
                for m in SLASH_LIST.finditer(said):
                    ks = [k for k in m.group(0).split("/") if k in kinds]
                    named += ks if len(ks) > 1 else []
                for k in dict.fromkeys(named):
                    want = os.path.basename(kinds[k].get("schema") or "") or None
                    if want not in files:
                        problems.append(f"{rel}:{i}: says kind {k} uses {min(files)} but the registry says {want or 'no schema'}")
            table = line.startswith("|") and (table or line)          # 표의 첫 줄 — 머리말이 GPT 호출 표인지 정한다
            row = ROW_SKILL.match(line) if table and CALL_TABLE.search(table) else None
            for k in re.findall(r"(?<![\w.-])[a-z][a-z-]*(?![\w.-])", re.sub(r"\([^)]*\)", " ", PATH_LIKE.sub(" ", line.partition("→")[2])), re.A) if row else []:
                if k in kinds and not any(m.group(1) == row.group(1) for c in kinds[k].get("callers") or [] for m in CALLER_TOKEN.finditer(c)):
                    problems.append(f"{rel}:{i}: says {row.group(1)} runs kind {k} but the registry callers do not name it")
    return problems


def check_callers(reg, root=ROOT):
    problems, real = [], callers_scan(root, reg)
    for n, k in reg["kinds"].items():
        decl = k.get("callers") or []
        declared_skills = set()
        for label in decl:
            files = []
            for m in CALLER_TOKEN.finditer(label):
                if m.group(1):
                    skill = m.group(1)[1:]
                    declared_skills.add(skill)
                    own = _skill_files(root, skill)
                    files += own
                    for p in own:   # one hop: modules the skill's pages cite
                        files += [os.path.join(root, x) for x in re.findall(r"modules/[\w.-]+\.md", _read(p))]
                else:
                    files.append(os.path.join(root, m.group(2)))
            files = [p for p in dict.fromkeys(files) if os.path.isfile(p)]
            if CALLER_TOKEN.search(label) and not any(_loose(n).search(_read(p)) for p in files):
                problems.append(f"kind {n}: declared caller '{label}' never names the kind — unwired claim (F-467)")
        for s in real[n]:
            if s not in declared_skills:
                problems.append(f"kind {n}: skills/{s} calls it but the registry callers do not name /{s}")
    chains = pipeline_chains(root)
    for n, k in reg["kinds"].items():
        cites = {}
        for label in k.get("callers") or []:
            for sec in PIPE_CITE.findall(label):
                cites.setdefault(sec, label)
        for sec, ks in sorted(chains.items()):
            if n in ks and sec not in cites:
                problems.append(f"kind {n}: {PIPELINES} §{sec} chains it but the registry callers do not cite that section")
        for sec, label in sorted(cites.items()):
            if n not in chains.get(sec, set()):
                problems.append(f"kind {n}: declared caller '{label}' cites {PIPELINES} §{sec}, whose chain does not run it")
    return problems + prose_drift(reg, root)


def self_test():
    fails, checks = [], [0]

    def expect(name, fn, want):
        checks[0] += 1
        try:
            got = fn()
            res = ("ok", got)
        except Usage as e:
            res = ("usage", str(e))
        except Broken as e:
            res = ("broken", str(e))
        good = res[0] == want[0] and (len(want) < 2 or want[1](res[1]))
        if not good:
            fails.append(f"{name}: got {res[0]} {str(res[1])[:160]}")
        elif os.environ.get("FZ_SELFTEST_LIST") and name.startswith(("r3-", "i007-", "f1412-")):
            print(f"PASS {name}")   # gate cell line — these cells only (the rest keep the summary line)

    t = tempfile.mkdtemp(prefix="fz-gptkinds-st.")
    try:
        home, cwd = os.path.join(t, "home"), os.path.join(t, "proj")
        os.makedirs(home); os.makedirs(cwd)
        env = {"HOME": home}
        base = ["--cd", cwd, "--out", os.path.join(t, "o.txt")]
        pf = os.path.join(t, "p.txt"); open(pf, "w").write("P\n")
        reg = load()
        # every kind resolves with its required inputs
        sample = {"cd": cwd, "out": os.path.join(t, "o.txt"), "prompt-file": pf, "base": "main", "session-file": os.path.join(t, "s"),
                  "audit": os.path.join(t, "audit.json"), "prompt-out": os.path.join(t, "pc.txt")}
        os.makedirs(os.path.join(t, "fz-gpt-iso.ABCDEF", "gpt-home"))
        st_path = os.path.join(t, "fz-gpt-iso.ABCDEF.state.json")   # D5 — the planner run's isolation state (cd_real = the caller's --cd)
        json.dump({"cd_real": os.path.realpath(cwd), "cd_iso": os.path.join(t, "fz-gpt-iso.ABCDEF", "w")}, open(st_path, "w"))
        json.dump({"iso": os.path.join(t, "fz-gpt-iso.ABCDEF"), "sessionFile": os.path.join(t, "s"), "isoState": st_path}, open(sample["audit"], "w"))
        ev = os.path.join(t, "ev"); os.makedirs(ev)
        shutil.copy(pf, os.path.join(ev, EVIDENCE_PERSPECTIVE))   # C-12 — the folder's perspective is the --requirement the calls below pass
        ind = {"diff": pf, "requirement": pf, "arm": "a", "run-id": "r", "out-dir": os.path.join(t, "od"), "evidence-root": ev, "tier": "1"}
        for name, k in reg["kinds"].items():
            if k["launcher"] == "independent":
                toks = [x for r in k["inputs"]["required"] for x in (f"--{r}", ind[r])]
                gate = set(PRE_CHECKS.get(k.get("pre_check")) or [])   # pre-check inputs stay with the gate · the folder is denied to the launcher
                want = [x for r in k["inputs"]["required"] if r not in gate for x in (f"--{r}", ind[r])] + (["--deny", ev] if gate else [])
                expect(f"resolve {name}", lambda toks=toks, name=name: resolve(name, toks, env, cwd, reg=reg),
                       ("ok", lambda p, want=want, k=k: p["argv"] == [k["mode"]] + want))
                continue
            toks = []
            for r in k["inputs"]["required"]:
                v = sample.get(r)
                toks += ["--base", "main"] if r == "scope" else [f"--{r}", v]
            expect(f"resolve {name}", lambda toks=toks, name=name: resolve(name, toks, env, cwd, reg=reg, plan_dir=t),
                   ("ok", lambda p, k=k, toks=toks: p["argv"][0] == k["mode"] and p["argv"][1:5][0::2] == ["--cd", "--out"]
                    and p["lock"] == (toks[toks.index("--out") + 1] if "--out" in toks else os.path.join(t, "out.txt"))))
        expect("own prompt: the caller's --out wins · the prompt is composed next to the plan",
               lambda: resolve("availability-probe", base, env, cwd, reg=reg, plan_dir=t),
               ("ok", lambda p: p["lock"] == base[3] and p["compose"]["to"] == os.path.join(t, "prompt.txt") == p["argv"][p["argv"].index("--prompt-file") + 1]))
        expect("own prompt: --prompt-file is not an input", lambda: resolve("availability-probe", base + ["--prompt-file", pf], env, cwd, reg=reg, plan_dir=t), ("usage",))
        # independent kinds: explicit inputs (D6) · E8 inputs need --experimental · order kept
        ir = ["--diff", pf, "--arm", "a", "--run-id", "r", "--out-dir", os.path.join(t, "od")]
        expect("independent unknown input", lambda: resolve("independent-review", ir + ["--bogus", "x"], env, cwd, reg=reg), ("usage",))
        # removed inputs (registry removed_inputs): a caller written for an older version is refused with the input's name and why,
        #   on an independent and a wrapper kind alike — not as an unknown input · without the registry row it is a plain refusal
        gone_in = sorted(reg.get("removed_inputs") or {})
        expect("removed inputs listed in the registry", lambda: gone_in, ("ok", lambda g: len(g) > 0))
        for key in gone_in:
            expect(f"removed input --{key} on an independent kind names it", lambda key=key: resolve("independent-review", ir + [f"--{key}"], env, cwd, reg=reg),
                   ("usage", lambda m, key=key: m.startswith(f"--{key} was removed — ") and "not an input" not in m))
            expect(f"removed input --{key} on a wrapper kind names it", lambda key=key: resolve("verify", base + ["--prompt-file", pf, f"--{key}"], env, cwd, reg=reg),
                   ("usage", lambda m, key=key: m.startswith(f"--{key} was removed — ") and "unknown input" not in m))
            expect(f"removed input --{key} without the registry row -> plain refusal",
                   lambda key=key: resolve("independent-review", ir + [f"--{key}"], env, cwd, reg=dict(reg, removed_inputs={})), ("usage", lambda m: "is not an input of kind" in m))
        expect("independent missing required", lambda: resolve("independent-review", ir[2:], env, cwd, reg=reg), ("usage",))
        expect("E8 --timeout without --experimental", lambda: resolve("independent-review", ir + ["--timeout", "60"], env, cwd, reg=reg), ("usage",))
        expect("E8 with --experimental, order kept", lambda: resolve("independent-review", ["--deny", cwd] + ir + ["--timeout", "60", "--experimental"], env, cwd, reg=reg),
               ("ok", lambda p: p["argv"] == ["review", "--deny", cwd] + ir + ["--timeout", "60"]))
        expect("--experimental alone on an independent kind", lambda: resolve("independent-review", ir + ["--experimental"], env, cwd, reg=reg), ("usage",))
        expect("repeatable --deny", lambda: resolve("independent-review", ir + ["--deny", cwd, "--deny", t], env, cwd, reg=reg), ("ok", lambda p: p["argv"].count("--deny") == 2))
        # F-646 — peer-independent-review: the gate's inputs never reach the launcher · the folder is denied once · tier 0-3 · a folder only
        pir = ["--evidence-root", ev, "--tier", "2", "--diff", pf, "--requirement", pf, "--deny", ev, "--arm", "a", "--run-id", "r", "--out-dir", os.path.join(t, "od")]
        expect("r4-f646-gate-inputs-out-of-argv", lambda: resolve("peer-independent-review", pir, env, cwd, reg=reg),
               ("ok", lambda p: "--evidence-root" not in p["argv"] and "--tier" not in p["argv"] and p["argv"].count("--deny") == 1
                and p["evidence"] == {"root": ev, "tier": "2", "diff": pf, "stem": os.path.join(os.path.realpath(t), "od", "a-r")}))
        expect("r4-f646-tier-range", lambda: resolve("peer-independent-review", [("4" if x == "2" else x) for x in pir], env, cwd, reg=reg), ("usage",))
        expect("r4-f646-root-not-folder", lambda: resolve("peer-independent-review", [(pf if x == ev else x) for x in pir], env, cwd, reg=reg), ("usage",))
        expect("r4-f646-root-required", lambda: resolve("peer-independent-review", pir[2:], env, cwd, reg=reg), ("usage",))
        expect("r4-f646-plain-kind-has-no-evidence", lambda: resolve("independent-review", ir, env, cwd, reg=reg)["evidence"], ("ok", lambda e: e is None))
        # binding: tier.txt Tier (any of the checker's forms) == --tier · --diff bytes == the folder's review-surface.patch, else diff.patch
        bd = os.path.join(t, "bind"); os.makedirs(bd)
        open(os.path.join(bd, "diff.patch"), "w").write("D\n")
        open(os.path.join(bd, "tier.txt"), "w").write("2\nrationale: SIGNIFICANT=1\n")
        dp = os.path.join(t, "req.patch"); open(dp, "w").write("D\n")
        expect("r4-f646-bound", lambda: evidence_binding(bd, "2", dp), ("ok", lambda r: r == (0, [])))
        expect("r4-f646-prior-tier", lambda: evidence_binding(bd, "1", dp), ("ok", lambda r: r[0] == 10 and "another Tier" in r[1][0]))
        open(dp, "w").write("E\n")
        expect("r4-f646-other-review", lambda: evidence_binding(bd, "2", dp), ("ok", lambda r: r[0] == 10 and "another review" in r[1][0]))
        open(os.path.join(bd, "review-surface.patch"), "w").write("E\n")
        expect("r4-f646-review-surface-first", lambda: evidence_binding(bd, "2", dp), ("ok", lambda r: r == (0, [])))
        os.remove(os.path.join(bd, "tier.txt"))
        expect("r4-f646-no-tier-file", lambda: evidence_binding(bd, "2", dp), ("ok", lambda r: r[0] == 10 and "no readable Tier" in r[1][0]))
        expect("r4-f646-diff-unreadable", lambda: evidence_binding(bd, "2", os.path.join(t, "none.patch")), ("ok", lambda r: r[0] == 11))
        # C-12 — --requirement bytes == the folder's review-perspective.md (the Claude lenses' perspective) · no file · other bytes = not bound
        open(os.path.join(bd, "tier.txt"), "w").write("2\n")   # bound on Tier and diff — only the requirement can fail below
        rq = os.path.join(t, "perspective.md"); open(rq, "w").write("## request\nR\n")
        expect("c12-requirement-no-perspective", lambda: evidence_binding(bd, "2", dp, rq),
               ("ok", lambda r: r[0] == 10 and len(r[1]) == 1 and f"has no {EVIDENCE_PERSPECTIVE}" in r[1][0]))
        shutil.copy(rq, os.path.join(bd, EVIDENCE_PERSPECTIVE))
        expect("c12-requirement-match", lambda: evidence_binding(bd, "2", dp, rq), ("ok", lambda r: r == (0, [])))
        open(rq, "a").write("lead hypothesis\n")
        expect("c12-requirement-mismatch", lambda: evidence_binding(bd, "2", dp, rq),
               ("ok", lambda r: r[0] == 10 and len(r[1]) == 1 and "differs from" in r[1][0] and EVIDENCE_PERSPECTIVE in r[1][0]))
        expect("c12-requirement-unreadable", lambda: evidence_binding(bd, "2", dp, os.path.join(t, "none.md")), ("ok", lambda r: r[0] == 11))
        # a refused pre-check invalidates an earlier successful audit of the same stem · a held lock leaves it (GPT check 8.5 P2)
        so = os.path.join(t, "stem-out"); os.makedirs(so); st = os.path.join(so, "a-r")
        ok_audit = '{"exit": 0, "isolationApplied": true}\n'
        open(st + ".audit.json", "w").write(ok_audit)
        def _refused_audit():
            rc = evidence_check(bd, "2", os.path.join(t, "none.patch"), stem=st)
            return rc, json.load(open(st + ".audit.json")).get("exit"), os.path.exists(st + ".json.lock")
        expect("r4-f646-reject-invalidates-stem", _refused_audit, ("ok", lambda r: r == (11, 11, False)))
        open(st + ".audit.json", "w").write(ok_audit); os.mkdir(st + ".json.lock")
        expect("r4-f646-reject-leaves-locked-stem", lambda: (evidence_check(bd, "2", os.path.join(t, "none.patch"), stem=st), open(st + ".audit.json").read()),
               ("ok", lambda r: r == (11, ok_audit)))
        os.rmdir(st + ".json.lock")
        # the stem is only the launcher's accepted components (no write outside --out-dir) · a refused --evidence-root / --tier also invalidates
        expect("r4-f646-stem-needs-launcher-components",
               lambda: resolve("peer-independent-review", [("/tmp/victim" if x == "a" else x) for x in pir], env, cwd, reg=reg)["evidence"]["stem"],
               ("ok", lambda s: s == ""))
        open(st + ".audit.json", "w").write(ok_audit)
        pir_so = [(so if x == os.path.join(t, "od") else x) for x in pir]
        def _root_refused():
            try:
                resolve("peer-independent-review", [(pf if x == ev else x) for x in pir_so], env, cwd, reg=reg)
            except Usage:
                return json.load(open(st + ".audit.json")).get("exit")
            return "no refusal"
        expect("r4-f646-root-refusal-invalidates-stem", _root_refused, ("ok", lambda r: r == 10))
        # C-12 at resolve — the gate hands evidence-check no requirement, so resolve refuses (10 · the adapter never runs) and invalidates the stem
        expect("c12-requirement-required", lambda: resolve("peer-independent-review", pir[:6] + pir[8:], env, cwd, reg=reg),
               ("usage", lambda m: "needs --requirement" in m))
        open(st + ".audit.json", "w").write(ok_audit)
        def _requirement_refused():
            try:
                resolve("peer-independent-review", pir_so[:7] + [rq] + pir_so[8:], env, cwd, reg=reg)
            except Usage as e:
                return "differs from" in str(e), json.load(open(st + ".audit.json")).get("exit")
            return "no refusal"
        expect("c12-resolve-mismatch-refused", _requirement_refused, ("ok", lambda r: r == (True, 10)))
        ev_np = os.path.join(t, "ev-no-perspective"); os.makedirs(ev_np)
        expect("c12-resolve-no-perspective-refused", lambda: resolve("peer-independent-review", [(ev_np if x == ev else x) for x in pir], env, cwd, reg=reg),
               ("usage", lambda m: f"has no {EVIDENCE_PERSPECTIVE}" in m))
        pir_k = reg["kinds"]["peer-independent-review"]
        no_gate_in = {"kinds": dict(reg["kinds"], **{"peer-independent-review": dict(pir_k, inputs=dict(pir_k["inputs"], required=["diff", "arm", "run-id", "out-dir"]))})}
        expect("r4-f646-lint-pre-check-inputs", lambda: lint(no_gate_in), ("ok", lambda v: any("pre_check" in x for x in v)))
        # F-907 — peer-da refuses a --cd whose ancestors hold CLAUDE.md / AGENTS.md · the tree's own rule file is the target's and passes
        rp = os.path.join(t, "rules-parent"); rt = os.path.join(rp, "tree"); os.makedirs(rt)
        open(os.path.join(rp, "CLAUDE.md"), "w").write("x\n"); open(os.path.join(rt, "AGENTS.md"), "w").write("x\n")
        da = ["--out", os.path.join(t, "da.json"), "--prompt-file", pf]
        expect("f907-peer-da-rules-ancestor-refused", lambda: resolve("peer-da", ["--cd", rt] + da, env, cwd, reg=reg),
               ("usage", lambda m: os.path.join(rp, "CLAUDE.md") in m and "F-907" in m))
        deep = os.path.join(rp, "a", "b", "c", "d", "tree"); os.makedirs(deep)
        for up in ("a", "a/b", "a/b/c", "a/b/c/d"):
            open(os.path.join(rp, up, "CLAUDE.md"), "w").write("x\n")
        expect("f907-over-four-rule-files-count", lambda: resolve("peer-da", ["--cd", deep] + da, env, cwd, reg=reg), ("usage", lambda m: re.search(r" \(\+[1-9]\d* more\)\)", m)))
        own = os.path.join(t, "own-rules-tree"); os.makedirs(own); open(os.path.join(own, "CLAUDE.md"), "w").write("x\n")
        expect("f907-peer-da-own-rules-ok", lambda: resolve("peer-da", ["--cd", own] + da, env, cwd, reg=reg), ("ok", lambda p: p["argv"][2] == own))
        expect("f907-unguarded-kind-unchanged", lambda: resolve("adversarial", ["--cd", rt] + da, env, cwd, reg=reg), ("ok",))
        bad_guard = {"kinds": dict(reg["kinds"], **{"peer-da": dict(reg["kinds"]["peer-da"], cd_guard="nope")})}
        expect("f907-lint-cd-guard", lambda: lint(bad_guard), ("ok", lambda v: any("cd_guard" in x for x in v)))
        # launcher policy (R-06 · SC-2)
        expect("policy review", lambda: launcher_policy("independent-review", reg=reg),
               ("ok", lambda d: d["ROLE"] == "reviewer" and d["SPAWN_LINE"] == NO_SPAWN_LINE and d["SCHEMA"].endswith("gpt_independent_review_schema.json")))
        expect("policy wrapper kind", lambda: launcher_policy("verify", reg=reg), ("usage",))
        # canonical order and registry-owned flags
        expect("check fixed args", lambda: resolve("check", base, env, cwd, reg=reg)["argv"],
               ("ok", lambda a: a[5:] == ["--uncommitted", "--ephemeral", "--gpt-skill", "reviewer"]))
        # F-614 — the isolation flag is the registry's, kind by kind: sprint-contract-record carries --config-permissions · a caller passing it is
        #   refused on that kind too · the same flag in another kind's fixed_args is Broken (FIXED_OK is not widened) and lint names it
        expect("r4-f614-kind-fixed-config-permissions", lambda: resolve("sprint-contract-record", base + ["--prompt-file", pf], env, cwd, reg=reg)["argv"],
               ("ok", lambda a: a.count("--config-permissions") == 1 and a[:5] == ["exec", "--cd", cwd, "--out", base[3]]))
        expect("r4-f614-caller-flag-refused", lambda: resolve("sprint-contract-record", base + ["--prompt-file", pf, "--config-permissions"], env, cwd, reg=reg),
               ("usage", lambda m: "not a caller input" in m))
        expect("r4-f614-sprint-contract-no-isolation-flag", lambda: resolve("sprint-contract", base + ["--prompt-file", pf], env, cwd, reg=reg)["argv"],
               ("ok", lambda a: "--config-permissions" not in a))
        cp_other = {"kinds": dict(reg["kinds"], review=dict(reg["kinds"]["review"], fixed_args=["--config-permissions"]))}
        expect("r4-f614-fixed-ok-not-global", lambda: resolve("review", base + ["--base", "main"], env, cwd, reg=cp_other), ("broken",))
        expect("r4-f614-lint-other-kind", lambda: lint(cp_other), ("ok", lambda v: any(x.startswith("review: fixed_args") for x in v)))
        expect("verify inject from bundle", lambda: resolve("verify", base + ["--prompt-file", pf], env, cwd, reg=reg)["argv"],
               ("ok", lambda a: a[-4:] == ["--gpt-skill", "architect", "--inject-skill", os.path.join(ROOT, "gpt-skills", "fz-architect", "SKILL.md")]
                and a[a.index("--schema") + 1].endswith("schemas/gpt_review_schema.json")))
        expect("model/effort verbatim", lambda: resolve("verify", base + ["--prompt-file", pf, "--model", "x y", "--effort", "weird"], env, cwd, reg=reg)["argv"],
               ("ok", lambda a: a[a.index("--model") + 1] == "x y" and a[a.index("--effort") + 1] == "weird"))
        expect("no model/effort produced", lambda: resolve("review", base + ["--base", "main"], env, cwd, reg=reg)["argv"],
               ("ok", lambda a: "--model" not in a and "--effort" not in a))
        # refusals
        for flag in ("-p", "--profile", "--ignore-user-config", "--config-permissions", "-c", "--schema", "--inject-skill", "--gpt-skill",
                     "--gpt-skill-path", "--ephemeral", "--sandbox"):
            expect(f"forbidden {flag}", lambda flag=flag: resolve("verify", base + ["--prompt-file", pf, flag, "x"], env, cwd, reg=reg), ("usage",))
        expect("forbidden --profile=x", lambda: resolve("verify", base + ["--prompt-file", pf, "--profile=x"], env, cwd, reg=reg), ("usage",))
        expect("forbidden on independent", lambda: resolve("independent-plan", ["--config-permissions"], env, cwd, reg=reg), ("usage",))
        expect("unknown kind", lambda: resolve("nope", base, env, cwd, reg=reg), ("usage",))
        # help — asked through main, so dropping the subcommand fails too; the names are read back from the `required:` line
        def answer(*a):
            out, err = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                return main(["help", *a]), out.getvalue(), err.getvalue()

        def told(kind):
            rc, out, _ = answer(kind)
            return set(re.findall(r"[a-z][a-z-]*", " ".join(ln for ln in out.splitlines() if ln.startswith("  required:")))) if rc == 0 else set()
        expect("help-lists-required-inputs", lambda: {n: sorted(set(k["inputs"]["required"]) - told(n)) for n, k in reg["kinds"].items()},
               ("ok", lambda r: len(r) >= 10 and not any(r.values())))
        expect("help-names-real-scope-flags", lambda: answer("review")[1], ("ok", lambda r: all(f"--{s}" in r for s in ("base", "commit", "uncommitted")) and "--scope" not in r))
        expect("help-names-the-unlocking-flag", lambda: [answer(n)[1] for n in ("independent-review", "review")],
               ("ok", lambda r: any("--timeout" in ln and "--experimental" in ln for ln in r[0].splitlines()) and "--experimental" not in r[1]))
        expect("help with no kind names every kind", lambda: answer(), ("ok", lambda r: r[0] == 0 and all(f"  {n} — " in r[1] for n in reg["kinds"])))
        expect("help on an unknown kind is refused with the known names", lambda: answer("nope"), ("ok", lambda r: r[0] == 10 and not r[1] and "verify-gates" in r[2]))
        expect("missing required", lambda: resolve("verify", base, env, cwd, reg=reg), ("usage",))
        expect("input not of kind", lambda: resolve("check", base + ["--base", "main"], env, cwd, reg=reg), ("usage",))
        expect("two scopes", lambda: resolve("review", base + ["--base", "main", "--uncommitted"], env, cwd, reg=reg), ("usage",))
        expect("repeated flag", lambda: resolve("verify", base + ["--prompt-file", pf, "--prompt-file", pf], env, cwd, reg=reg), ("usage",))
        expect("--experimental on a wrapper kind", lambda: resolve("verify", base + ["--prompt-file", pf, "--experimental"], env, cwd, reg=reg), ("usage",))
        # registry damage -> 11
        bad = os.path.join(t, "bad.json"); open(bad, "w").write("{not json")
        expect("broken registry", lambda: load(bad), ("broken",))
        # skill-path tiers: 2b (bundle) -> 2a (CODEX_HOME / HOME) -> 1 (cwd CLAUDE.md)
        expect("tier 2b", lambda: skill_path("architect", env, cwd), ("ok", lambda p: p == os.path.join(ROOT, "gpt-skills", "fz-architect", "SKILL.md")))
        sk = os.path.join(home, ".codex", "skills")
        os.makedirs(os.path.join(sk, "fz-architect")); open(os.path.join(sk, "fz-architect", "SKILL.md"), "w").write("2a\n")
        expect("tier 2a", lambda: skill_path("architect", env, cwd), ("ok", lambda p: p == os.path.join(sk, "fz-architect", "SKILL.md")))
        os.makedirs(os.path.join(sk, "my-arch")); open(os.path.join(sk, "my-arch", "SKILL.md"), "w").write("1\n")
        open(os.path.join(cwd, "CLAUDE.md"), "w").write("# x\n## GPT Skills\n| role | skill |\n|---|---|\n| architect | my-arch |\n")
        expect("tier 1 (cwd)", lambda: skill_path("architect", env, cwd), ("ok", lambda p: p == os.path.join(sk, "my-arch", "SKILL.md")))
        expect("tier 1 other cwd", lambda: skill_path("architect", env, home), ("ok", lambda p: p == os.path.join(sk, "fz-architect", "SKILL.md")))
        expect("no skill", lambda: skill_path("no-such-role", env, home), ("ok", lambda p: p == ""))
        # tier 2a link into another install root with the same plugin name (an older cached version) -> this tree's bundle ·
        #   a link into this root, another plugin's link, a run root without the bundle or without a manifest (also when the other
        #   root has none), a link to another folder or another role of a same-name root keep the 2a path
        vr = os.path.join(t, "vroots")

        def vroot(tag, name, bundle=True):
            r = os.path.join(vr, tag)
            os.makedirs(os.path.join(r, "gpt-skills", "fz-architect") if bundle else r)
            if name:
                os.makedirs(os.path.join(r, ".claude-plugin"))
                json.dump({"name": name}, open(os.path.join(r, ".claude-plugin", "plugin.json"), "w"))
            if bundle:
                open(os.path.join(r, "gpt-skills", "fz-architect", "SKILL.md"), "w").write(tag + "\n")
            return r
        run_r, old_r, oth_r, bare_r, noman_r = vroot("run", "fz"), vroot("old", "fz"), vroot("oth", "zz"), vroot("bare", "fz", False), vroot("noman", "")
        noman2_r = vroot("noman2", "")
        for sub in ("skills", "gpt-skills"):   # same-name root: a Claude skill folder of the role's name · another role's bundle
            os.makedirs(os.path.join(old_r, sub, "fz-architect" if sub == "skills" else "fz-planner"))
            open(os.path.join(old_r, sub, "fz-architect" if sub == "skills" else "fz-planner", "SKILL.md"), "w").write("x\n")
        vh = os.path.join(vr, "home")
        vlink = os.path.join(vh, ".codex", "skills", "fz-architect")
        os.makedirs(os.path.dirname(vlink))

        def via(target, root, rel=os.path.join("gpt-skills", "fz-architect")):
            if os.path.lexists(vlink):
                os.remove(vlink)
            os.symlink(os.path.join(target, rel), vlink)
            return skill_path("architect", {"HOME": vh}, home, root)
        v2a = os.path.join(vlink, "SKILL.md")
        expect("tier 2a other-version link -> bundle", lambda: via(old_r, run_r), ("ok", lambda p: p == os.path.join(run_r, "gpt-skills", "fz-architect", "SKILL.md")))
        expect("tier 2a link to this root -> 2a path", lambda: via(run_r, run_r), ("ok", lambda p: p == v2a))
        expect("tier 2a other plugin link -> 2a", lambda: via(oth_r, run_r), ("ok", lambda p: p == v2a))
        expect("tier 2a other-version link, no bundle -> 2a", lambda: via(old_r, bare_r), ("ok", lambda p: p == v2a))
        expect("tier 2a other-version link, run root without a manifest -> 2a", lambda: via(old_r, noman_r), ("ok", lambda p: p == v2a))
        expect("tier 2a link between two roots without a manifest -> 2a", lambda: via(noman2_r, noman_r), ("ok", lambda p: p == v2a))
        expect("tier 2a link to another folder of a same-name root -> 2a", lambda: via(old_r, run_r, os.path.join("skills", "fz-architect")), ("ok", lambda p: p == v2a))
        expect("tier 2a link to another role of a same-name root -> 2a", lambda: via(old_r, run_r, os.path.join("gpt-skills", "fz-planner")), ("ok", lambda p: p == v2a))
        # verify-cross: env from the audit, composed prompt, cleanup
        vc = lambda: resolve("verify-cross", ["--audit", sample["audit"], "--cd", cwd, "--out", sample["out"], "--prompt-file", pf, "--prompt-out", sample["prompt-out"]], env, home, reg=reg)
        expect("verify-cross plan", vc, ("ok", lambda p: p["codex_home"].endswith("fz-gpt-iso.ABCDEF/gpt-home") and p["cleanup_iso"].endswith("fz-gpt-iso.ABCDEF")
                                          and p["compose"]["to"] == sample["prompt-out"] and p["argv"][p["argv"].index("--session-file") + 1] == sample["session-file"]
                                          and "--gpt-skill-path" in p["argv"] and p["iso_state"] == st_path
                                          and p["argv"][p["argv"].index("--cd") + 1] == os.path.join(t, "fz-gpt-iso.ABCDEF", "w")))
        # F-578 — a second Phase 2 round reuses the audit after the first resume cleaned the iso: usage (10), not a measurement failure (12)
        os.rename(os.path.join(t, "fz-gpt-iso.ABCDEF"), os.path.join(t, "fz-gpt-iso.GONE00"))
        expect("r3-f578-cleaned-iso-is-usage-10", vc, ("usage", lambda m: "is gone" in m and "run verify instead" in m))
        os.rename(os.path.join(t, "fz-gpt-iso.GONE00"), os.path.join(t, "fz-gpt-iso.ABCDEF"))
        expect("verify-cross plan after restore", vc, ("ok",))
        json.dump({"iso": os.path.join(t, "fz-gpt-iso.ABCDEF"), "sessionFile": os.path.join(t, "s")}, open(sample["audit"], "w"))
        expect("verify-cross without isoState", vc, ("usage", lambda m: "isoState" in m))
        json.dump({"cd_real": os.path.join(t, "elsewhere"), "cd_iso": os.path.join(t, "fz-gpt-iso.ABCDEF", "w")}, open(st_path, "w"))
        json.dump({"iso": os.path.join(t, "fz-gpt-iso.ABCDEF"), "sessionFile": os.path.join(t, "s"), "isoState": st_path}, open(sample["audit"], "w"))
        expect("verify-cross --cd not the planner repo", vc, ("usage", lambda m: "--cd is not" in m))
        json.dump({"iso": os.path.join(t, "fz-gpt-iso.ABCDEF"), "sessionFile": None}, open(sample["audit"], "w"))
        expect("verify-cross without session", vc, ("usage",))
        # lint on the shipped registry
        expect("lint clean", lambda: lint(reg), ("ok", lambda v: v == []))
        expect("lint catches forbidden key", lambda: lint({"kinds": dict(reg["kinds"], x=dict(reg["kinds"]["verify"], model="m"))}), ("ok", lambda v: any("forbidden keys" in x for x in v)))
        mut = lambda name, **kw: {"kinds": dict(reg["kinds"], **{name: dict(reg["kinds"][name], **kw)})}
        neg = [("check with a schema (XE-08)", mut("check", schema="schemas/gpt_review_schema.json"), "XE-08"),
               ("micro-eval with a schema (XE-08)", mut("micro-eval", schema="schemas/gpt_review_schema.json"), "XE-08"),
               ("resume target made --ephemeral (XE-09)", mut("final", fixed_args=["--ephemeral"]), "XE-09"),
               ("resume kind without resumes", mut("final-deep", resumes=None), "resumes"),
               ("fork mode", mut("verify", mode="fork"), "launcher/mode"),
               ("array-form pin in fixed_args (P-06)", mut("verify", fixed_args=["-c", "model=x"]), "fixed_args"),
               ("profile in fixed_args (XE-10)", mut("review", fixed_args=["-p", "fast"]), "fixed_args"),
               ("review mode with injected role", mut("review", skill_delivery="inject"), "implicit"),
               ("verify kind on the launcher (XE-11)", mut("verify", launcher="independent", mode="review", skill_delivery="iso-copy"), "XE-11"),
               ("independent passthrough (D6)", mut("independent-review", inputs={"passthrough": True}), "passthrough"),
               ("resume kind marked fresh", mut("final-deep", independence="plain"), "resumes-session"),
               ("missing role skill", mut("verify", role="no-such-role"), "role skill"),
               ("core kind removed", {"kinds": {k: x for k, x in reg["kinds"].items() if k != "drift"}}, "core kind missing"),
               ("recipe without the kind's gate call", mut("drift", recipe="CLAUDE.md"), "recipe"),
               ("kind without a recipe", mut("drift", recipe=None), "recipe")]
        for label, r, needle in neg:
            expect(f"lint negative: {label}", lambda r=r: lint(r), ("ok", lambda v, needle=needle: any(needle in x for x in v)))
        pin_root = os.path.join(t, "pinroot")
        for sub in (os.path.join("gpt-skills", "fz-x", "agents"), "scripts", "schemas"):
            os.makedirs(os.path.join(pin_root, sub))
        shutil.copy(REGISTRY, os.path.join(pin_root, "scripts", "gpt-kinds.json"))
        open(os.path.join(pin_root, "gpt-skills", "fz-x", "agents", "openai.yaml"), "w").write("interface:\n  display_name: x\n")
        expect("role files without pins", lambda: role_pins(pin_root), ("ok", lambda r: r == ([], 1)))
        open(os.path.join(pin_root, "gpt-skills", "fz-x", "agents", "openai.yaml"), "a").write("  effort: high\n")
        expect("role-file pins caught (yaml)", lambda: role_pins(pin_root), ("ok", lambda r: len(r[0]) == 1 and r[1] == 1))
        expect("shipped role files: no pins", lambda: role_pins(ROOT), ("ok", lambda r: r[0] == [] and r[1] > 0))
        # consumer lint: a hand-assembled wrapper call in a bash block is caught, the gate form passes, comments are skipped
        cr = os.path.join(t, "consroot")
        os.makedirs(os.path.join(cr, "scripts")); os.makedirs(os.path.join(cr, "modules"))
        shutil.copy(REGISTRY, os.path.join(cr, "scripts", "gpt-kinds.json"))
        md = os.path.join(cr, "modules", "m.md")
        bad_md = 'x\n```bash\n"${FZ_PLUGIN_ROOT}/scripts/gpt-exec.sh" exec --cd "$G" --out "$O" --prompt-file "$P" \\\n  --inject-skill "$S"\n```\n'
        open(md, "w").write(bad_md)
        expect("consumers: wrapper recipe caught", lambda: lint_consumers(cr, ["modules/m.md"]), ("ok", lambda r: len(r[0]) == 2 and r[2] == 1))
        open(md, "w").write('```bash\n# gpt-exec.sh exec is the adapter (comment)\n"${FZ_PLUGIN_ROOT}/scripts/gpt-call.sh" verify --cd "$G" --out "$O" --prompt-file "$P"\n```\n')
        expect("consumers: gate call passes · comments skipped", lambda: lint_consumers(cr, ["modules/m.md"]), ("ok", lambda r: r[0] == [] and r[2] == 1))
        open(md, "w").write('```bash\nSP=$(get_gpt_skill_path "architect")\n"$R/scripts/gpt_independent.sh" review --diff d\n```\n')
        expect("consumers: skill-path helper and launcher recipe caught", lambda: lint_consumers(cr, ["modules/m.md"]), ("ok", lambda r: len(r[0]) == 2))
        open(md, "w").write(bad_md)
        allow_reg = dict(reg, consumer_allow=[{"file": "modules/m.md", "line_re": "gpt-exec\\.sh\" exec|--inject-skill", "exception": "E6", "reason": "adapter interface doc"}])
        expect("consumers: allow row with E-id suppresses", lambda: lint_consumers(cr, ["modules/m.md"], allow_reg), ("ok", lambda r: r[0] == []))
        expect("allow row without E-id is itself a violation", lambda: lint_allow(dict(reg, consumer_allow=[{"file": "modules/m.md", "line_re": "x", "reason": "r"}]), cr),
               ("ok", lambda v: any("E1-E8" in x for x in v)))
        expect("allow row for a missing file is a violation", lambda: lint_allow(dict(reg, consumer_allow=[{"file": "modules/nope.md", "line_re": "x", "exception": "E6", "reason": "r"}]), cr),
               ("ok", lambda v: any("file missing" in x for x in v)))
        # round-cap wiring: a counted-kind call line carries --artifact after the kind (bash or prose — an env prefix is the old form) · a mention without inputs
        #   and an uncounted kind are not call lines · an exempt row covers only its own lines and goes stale when unused ·
        #   KIND_SLOTS is read from the tree's gpt_rounds.py as a literal (missing or non-literal -> broken)
        try:
            rk = counted_kinds(ROOT)
        except Broken:
            rk = ["independent-plan", "validate", "verify", "verify-gates"]   # the read cell below fails; keep the others meaningful
        rmd = os.path.join(cr, "modules", "r.md")
        open(rmd, "w").write('```bash\n"${FZ_PLUGIN_ROOT}/scripts/gpt-call.sh" verify-gates --cd "$G" --out "$O" --prompt-file "$P"\n```\n'
                             'launch `"${FZ_PLUGIN_ROOT}"/scripts/gpt-call.sh independent-plan --requirement R --arm gpt` in the background\n')
        expect("rounds: call lines without the family caught (bash + prose)", lambda: lint_rounds(cr, ["modules/r.md"], rk, ()),
               ("ok", lambda r: len(r[0]) == 2 and r[1] == 2))
        open(rmd, "w").write('```bash\n"${FZ_PLUGIN_ROOT}/scripts/gpt-call.sh" verify --artifact plan --work-dir "$W" --cd "$G" --out "$O" \\\n  --prompt-file "$P"\n'
                             '"${FZ_PLUGIN_ROOT}/scripts/gpt-call.sh" review --cd "$G" --out "$O" --base main\n```\n'
                             'the exec form (`gpt-call.sh verify`) is only named here\n')
        expect("rounds: family given · uncounted kind · bare mention -> clean", lambda: lint_rounds(cr, ["modules/r.md"], rk, ()),
               ("ok", lambda r: r[0] == [] and r[1] == 1))
        open(rmd, "w").write('FZ_GPT_ARTIFACT=plan is exported above\n"${FZ_PLUGIN_ROOT}/scripts/gpt-call.sh" validate --cd "$G" --out "$O" --prompt-file "$P"\n')
        expect("rounds: the family sits on the call line itself", lambda: lint_rounds(cr, ["modules/r.md"], rk, ()), ("ok", lambda r: len(r[0]) == 1))
        open(rmd, "w").write('FZ_GPT_ARTIFACT=plan "${FZ_PLUGIN_ROOT}/scripts/gpt-call.sh" verify --cd "$G" --out "$O" --prompt-file "$P"\n'
                             'run `gpt-call.sh verify --cd x` then `gpt-call.sh verify --artifact plan --cd x`\n'
                             '"${FZ_PLUGIN_ROOT}/scripts/gpt-call.sh" verify --cd "$G" --title "--artifact plan"\n')
        expect("rounds: an env prefix · another span's family · a quoted mention are not this call's family", lambda: lint_rounds(cr, ["modules/r.md"], rk, ()),
               ("ok", lambda r: [x.split(":")[1] for x in r[0]] == ["1", "2", "3"] and r[1] == 4))
        open(rmd, "w").write('"${FZ_PLUGIN_ROOT}/scripts/gpt-call.sh" verify --cd "$G" --out "$F" --prompt-file "$P"\n'
                             '"${FZ_PLUGIN_ROOT}/scripts/gpt-call.sh" validate --cd "$G" --out "$F" --prompt-file "$Q"\n')
        own = (("modules/r.md", r'--prompt-file "\$P"$', "example"),)
        expect("rounds: an exempt row covers only its own line", lambda: lint_rounds(cr, ["modules/r.md"], rk, own),
               ("ok", lambda r: len(r[0]) == 1 and "validate" in r[0][0] and r[1] == 1))
        expect("rounds: an exempt row that matches nothing is stale", lambda: lint_rounds(cr, ["modules/r.md"], rk, (("modules/r.md", "no-such-line", "x"),)),
               ("ok", lambda r: any("stale" in x for x in r[0])))
        expect("rounds: KIND_SLOTS read from the tree", lambda: counted_kinds(ROOT),
               ("ok", lambda k: {"verify", "verify-gates", "independent-plan"} <= set(k)))
        expect("rounds: tree without gpt_rounds.py -> broken", lambda: counted_kinds(cr), ("broken",))
        open(os.path.join(cr, "scripts", "gpt_rounds.py"), "w").write("KIND_SLOTS = dict(verify=1)\n")
        expect("rounds: KIND_SLOTS not a literal -> broken", lambda: counted_kinds(cr), ("broken",))
        # kind-name lint: a literal kind word after gpt-call.sh in a command shape (a fence of any info string · a backtick span ·
        #   a line-head command; every line of workflows/*.js) is a registry kind — a word in .md prose is not read · a variable or a
        #   placeholder is not a kind word, a quoted literal and a word tail (verify_x) are · own scope (agents · workflows/*.js ·
        #   README · CLAUDE.md too — not tests/ · docs/ · scripts/) · `lint --consumers` fails on it (exit 11) and counts kind-refs
        kr = os.path.join(t, "kindroot")
        for sub in ("scripts", "modules", os.path.join("skills", "s"), "guides", "agents", "workflows", "tests", "docs"):
            os.makedirs(os.path.join(kr, sub))
        kmd = os.path.join(kr, "modules", "k.md")
        open(kmd, "w").write('```bash\n"${FZ_PLUGIN_ROOT}/scripts/gpt-call.sh" reviews --cd x\n"${FZ_PLUGIN_ROOT}/scripts/gpt-call.sh" "$KIND" --cd x\n'
                             '"${FZ_PLUGIN_ROOT}/scripts/gpt-call.sh" ${KIND} --cd x\n"${FZ_PLUGIN_ROOT}/scripts/gpt-call.sh" <kind> --cd x\n'
                             '"${FZ_PLUGIN_ROOT}/scripts/gpt-call.sh" {kind} --cd x\n```\nthe gate is `scripts/gpt-call.sh KIND` · `gpt-call.sh <kind>`\n')
        expect("kind-refs: unregistered literal caught · variables and placeholders skipped", lambda: lint_kind_refs(kr, reg, ["modules/k.md"]),
               ("ok", lambda r: len(r[0]) == 1 and r[0][0].startswith("modules/k.md:2:") and "'reviews'" in r[0][0] and r[1] == 1))
        open(kmd, "w").write('```bash\n"${FZ_PLUGIN_ROOT}/scripts/gpt-call.sh" review --cd x\n```\nprose: `gpt-call.sh verify-gates` · gpt-call.sh check, then gpt-call.sh final을\n')
        expect("kind-refs: registered kinds (bash + backtick) -> clean · bare prose is not read", lambda: lint_kind_refs(kr, reg, ["modules/k.md"]),
               ("ok", lambda r: r == ([], 2)))
        open(kmd, "w").write('```bash\n"$R/scripts/gpt-call.sh" "reviews" --cd x\n"$R/scripts/gpt-call.sh" verify_x --cd x\n```\n')
        expect("kind-refs: a quoted literal and a word tail are kind words", lambda: lint_kind_refs(kr, reg, ["modules/k.md"]),
               ("ok", lambda r: len(r[0]) == 2 and "'verify_x'" in r[0][1] and r[1] == 2))

        def lint_k(lines, hits=None):
            # hits: each line must hold that many KIND_REF_RE hits first — a cell then cannot pass because the regex missed the word
            if hits is not None and [len(KIND_REF_RE.findall(x)) for x in lines] != [hits] * len(lines):
                raise Broken(f"precondition: each line holds {hits} `gpt-call.sh <word>` hit(s)")
            open(kmd, "w").write("\n".join(lines) + "\n")
            return lint_kind_refs(kr, reg, ["modules/k.md"])
        expect("kind-refs: English prose after the script name is not a kind word",
               lambda: lint_k(["The gate scripts/gpt-call.sh is the only entry", 'Use "gpt-call.sh" and "gpt-exec.sh" together',
                               "- gpt-call.sh wraps the adapters", "정문 gpt-call.sh kind 를 넘긴다"], 1), ("ok", lambda r: r == ([], 0)))
        expect("kind-refs: a typo kind in a command shape is caught",
               lambda: lint_k(["`gpt-call.sh reviews --cd x`", "`FZ_GPT_ARTIFACT=plan gpt-call.sh verfy --cd x`", "```yaml", 'then: "gpt-call.sh reviews 실행"',
                               "```", "~~~", "gpt-call.sh reviews", "~~~"]), ("ok", lambda r: [x.split(":")[1] for x in r[0]] == ["1", "2", "4", "7"] and r[1] == 4))
        expect("kind-refs: an English word in a backtick span is a kind word — the place decides, not the word",
               lambda: lint_k(["the gate is `gpt-call.sh is`"], 1), ("ok", lambda r: len(r[0]) == 1 and "'is'" in r[0][0] and r[1] == 1))
        expect("kind-refs: prose after a line-head command is not read", lambda: lint_k(["gpt-call.sh review --cd x · like gpt-call.sh wraps the adapters"], 2),
               ("ok", lambda r: r == ([], 1)))
        # kind-ref-grid: place × name form × separator × word, every product cell run on its own file. Oracle: counted ⇔ a command
        #   shape ∧ a lowercase literal · violation ⇔ counted ∧ not a registry kind. Each text holds its KIND_REF_RE hit first (literal
        #   words only), so a place cannot pass because the regex missed the word. A call in a fence never opens its line (`run …` ·
        #   `then: …`), so a fence cell is not passed by the line-head rule. Not made here: a code span over two lines · the line after a `\`
        #   continuation · HTML <code> · a fence inside a `>` quote · a 4-space indented code block · a NAME=value prefix whose quoted
        #   value holds a space
        gr = os.path.join(t, "gridroot")
        os.makedirs(os.path.join(gr, "modules")); os.makedirs(os.path.join(gr, "workflows"))
        places = (("fence-bash", "x\n```bash\nif true; then {c} --cd x; fi\n```\n", True), ("fence-plain", "x\n```\nrun {c} --cd x\n```\n", True),
                  ("fence-yaml", 'x\n```yaml\nthen: "{c} 실행"\n```\n', True), ("fence-tilde", "x\n~~~\nrun {c} --cd x\n~~~\n", True),
                  ("fence-nested", "x\n````md\n```\nrun {c} --cd x\n```\n````\n", True), ("fence-unclosed", "x\n```\nrun {c} --cd x\n", True),
                  ("fence-info-line-not-a-closer", "x\n```\n```bash\nrun {c} --cd x\n```\n", True),
                  ("fence-tilde-not-closed-by-backticks", "x\n~~~\n```\nrun {c} --cd x\n~~~\n", True),
                  ("after-fence", "```bash\necho x\n```\nThe gate {c} is the only entry\n", False),
                  ("span-single", "the gate: `{c} --cd x` here\n", True), ("span-double", "the gate: ``{c} --cd x`` here\n", True),
                  ("span-triple-inline", "```{c} --cd x```\n", True), ("span-after-double", "``a`b`` then `{c} --cd x`\n", True),
                  ("after-span", "`x` then {c} is here\n", False), ("head", "{c} --cd x\n", True), ("head-indent", "x\n  {c} --cd x\n", True),
                  ("head-env", 'FZ_GPT_ARTIFACT=plan FZ_WORK_DIR="$W" {c} --cd x\n', True), ("list", "- {c} wraps the adapters\n", False),
                  ("quote", "> {c} --cd x\n", False), ("table", "| {c} --cd x | ok |\n", False), ("prose", "The gate {c} is the only entry\n", False),
                  ("prose-ko", "정문 {c} 를 넘긴다\n", False), ("js", "// the gate {c} is the only entry\n", True))
        names = ("gpt-call.sh", "scripts/gpt-call.sh", '"${FZ_PLUGIN_ROOT}/scripts/gpt-call.sh"', '"${FZ_PLUGIN_ROOT}"/scripts/gpt-call.sh', "'scripts/gpt-call.sh'")
        words = (("review", "review"), ("reviews", "reviews"), ("is", "is"), ("실행", None), ("<kind>", None), ('"$KIND"', None), ('"reviews"', "reviews"),
                 ("verify_x", "verify_x"))

        def grid(place, text, code):
            rel = "workflows/w.js" if place == "js" else "modules/g.md"
            line = str([i for i, x in enumerate(text.split("\n"), 1) if "{c}" in x][0])
            miss = []
            for nm in names:
                for sep in (" ", "\t", "\u00a0", "   "):
                    for word, kind in words:
                        body, counted = text.replace("{c}", nm + sep + word), code and kind is not None
                        if len(KIND_REF_RE.findall(body)) != (kind is not None):
                            miss.append(f"{nm} + {sep!r} + {word}: regex precondition")
                            continue
                        open(os.path.join(gr, rel), "w").write(body)
                        v, n = lint_kind_refs(gr, reg, [rel])
                        if n != int(counted) or [x.split(":")[1] for x in v] != ([line] if counted and kind not in reg["kinds"] else []):
                            miss.append(f"{nm} + {sep!r} + {word}: {len(v)} violation(s) · {n} counted")
            return miss
        for place, text, code in places:
            expect(f"kind-ref-grid {place}", lambda p=place, x=text, c=code: grid(p, x, c), ("ok", lambda r: r == []))
        in_scope = ["CLAUDE.md", "README.md", "agents/a.md", "guides/g.md", "modules/k.md", "skills/s/SKILL.md", "workflows/w.js"]
        for rel in in_scope + ["tests/t.md", "docs/d.md", "scripts/x.py"]:
            open(os.path.join(kr, rel), "w").write("x\ngpt-call.sh reviews --cd x\n")
        expect("kind-refs: scope = skills · modules · guides · agents · workflows/*.js · README · CLAUDE.md", lambda: lint_kind_refs(kr, reg),
               ("ok", lambda r: sorted(x.split(":")[0] for x in r[0]) == in_scope and r[1] == len(in_scope)))
        json.dump(dict(reg, consumer_allow=[]), open(os.path.join(kr, "scripts", "gpt-kinds.json"), "w"), ensure_ascii=False)
        open(os.path.join(kr, "scripts", "gpt_rounds.py"), "w").write('KIND_SLOTS = {"verify": ("verify", "main")}\n')
        open(kmd, "w").write('```bash\n"${FZ_PLUGIN_ROOT}/scripts/gpt-call.sh" reviews --cd x\n```\n')

        def run_main(args):
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
                rc = main(args)
            return rc, buf.getvalue()
        expect("launcher-policy: an extra argument is refused (exit 10)", lambda: run_main(["launcher-policy", "independent-review", "x"]),
               ("ok", lambda r: r[0] == 10 and "unknown argument x" in r[1]))
        expect("kind-refs: lint --consumers fails on an unregistered kind (exit 11)", lambda: run_main(["lint", "--consumers", "--root", kr, "--only", "modules/k.md"]),
               ("ok", lambda r: r[0] == 11 and "LINT modules/k.md:2:" in r[1] and "FAIL (1)" in r[1] and "kind-refs=1" in r[1]))
        # a full run that reads no kind word measured nothing (a scope shrunk to zero stays green otherwise) — the tree has a bash
        #   block and a counted call line, so only the kind-name guard can fail it · --only keeps 0 (the round guard's rule)
        zr = os.path.join(t, "zeroroot")
        os.makedirs(os.path.join(zr, "scripts")); os.makedirs(os.path.join(zr, "skills", "s"))
        json.dump(dict(reg, consumer_allow=[]), open(os.path.join(zr, "scripts", "gpt-kinds.json"), "w"), ensure_ascii=False)
        open(os.path.join(zr, "scripts", "gpt_rounds.py"), "w").write('KIND_SLOTS = {"verify": ("verify", "main")}\n')
        open(os.path.join(zr, "skills", "s", "SKILL.md"), "w").write("```bash\necho x\n```\nrun gpt-call.sh verify --artifact plan --cd x\n")
        expect("kind-refs: a full run that reads no kind word fails (exit 11)", lambda: run_main(["lint", "--consumers", "--root", zr]),
               ("ok", lambda r: r[0] == 11 and "LINT kind-name lint: no literal kind word" in r[1] and "measured nothing" in r[1] and "kind-refs=0" in r[1]
                and "round-calls=1" in r[1] and "FAIL (1)" in r[1]))
        expect("kind-refs: --only that reads no kind word stays 0", lambda: run_main(["lint", "--consumers", "--root", zr, "--only", "skills/s/SKILL.md"]),
               ("ok", lambda r: r[0] == 0 and "kind-refs=0" in r[1] and "measured nothing" not in r[1]))
        # ISSUE-007 — only the words the command really passes count: a comment tail · words after a shell boundary · a word quoted
        #   inside another argument · an option's value word are not the option
        ir = os.path.join(t, "i007root")
        os.makedirs(os.path.join(ir, "docs"))

        def req_lint(cmd):
            open(os.path.join(ir, "docs", "t.md"), "w").write(f"# t\n```bash\nscripts/gpt-call.sh review {cmd}\n```\n")
            return lint_required_args(ir, reg, only=["docs/t.md"])
        bad = ("ok", lambda r: r[1] == 1 and len(r[0]) == 1 and "lacks required --out" in r[0][0])
        good = ("ok", lambda r: r == ([], 1))
        expect("i007-comment-tail-not-counted", lambda: req_lint("--cd . --base main # --out o.md"), bad)
        expect("i007-after-semicolon-not-counted", lambda: req_lint("--cd . --base main; echo --out o.md"), bad)
        expect("i007-after-and-not-counted", lambda: req_lint("--cd . --base main && echo --out o.md"), bad)
        expect("i007-after-or-not-counted", lambda: req_lint("--cd . --base main || echo --out o.md"), bad)
        expect("i007-after-pipe-not-counted", lambda: req_lint("--cd . --base main | tee --out o.md"), bad)
        expect("i007-quoted-separator-option-counted", lambda: req_lint("--cd . --title 'a; b # c && d' --base main --out o.md"), good)
        expect("i007-real-option-counted", lambda: req_lint("--cd <repo> --base main --out <file>"), good)
        expect("i007-brace-placeholder-option-counted", lambda: req_lint('--cd "${WORK_DIR}" --title {설명 (괄호) 글} --base main --out {그 파일}'), good)
        expect("i007-prose-paren-option-counted", lambda: req_lint('--cd X/docs(있는 것만 · F-1) --base main --out "o.md"(있을 때)'), good)
        expect("i007-ascii-paren-still-unreadable", lambda: req_lint("--cd x(y) --base main --out o.md"),
               ("ok", lambda r: r[1] == 1 and len(r[0]) == 1 and "not readable as shell words" in r[0][0]))
        expect("i007-quoted-only-option-violation", lambda: (req_lint("--cd . --base main --title 'use --out o.md'"),
                                                             req_lint("--cd . --base main 'note --out o.md'")),
               ("ok", lambda r: all(x[1] == 1 and len(x[0]) == 1 and "lacks required --out" in x[0][0] for x in r)))
        expect("i007-hash-attached-not-comment", lambda: req_lint("--cd . --base main#1 --out o.md"), good)
        expect("i007-option-value-not-counted", lambda: req_lint("--cd . --title --out --base main"), bad)
        expect("i007-unreadable-reported", lambda: req_lint("--cd . --base main --out \"o.md"),
               ("ok", lambda r: r[1] == 1 and len(r[0]) == 1 and "not readable as shell words" in r[0][0]))
        # table: missing markers fail · write then check passes · a registry change makes check fail
        os.makedirs(os.path.join(cr, "skills", "fz-gpt"))
        doc = os.path.join(cr, "skills", "fz-gpt", "SKILL.md")
        open(doc, "w").write("# t\n| old | table |\n")
        expect("table: no markers -> problems", lambda: table(cr), ("ok", lambda p: len(p) == 3))
        open(doc, "w").write("# t\n" + "".join(f"{_markers(n)[0]}\nstale\n{_markers(n)[1]}\n" for n in BLOCK_NAMES))
        expect("table: stale -> problems", lambda: table(cr), ("ok", lambda p: len(p) == 3))
        expect("table: write then check in sync", lambda: (table(cr, write=True), table(cr))[1], ("ok", lambda p: p == []))
        r2 = json.load(open(os.path.join(cr, "scripts", "gpt-kinds.json"), encoding="utf-8"))
        r2["kinds"]["drift"]["purpose"] = "changed"
        json.dump(r2, open(os.path.join(cr, "scripts", "gpt-kinds.json"), "w"), ensure_ascii=False)
        expect("table: registry change -> check fails", lambda: table(cr), ("ok", lambda p: len(p) == 1 and "'kinds'" in p[0]))
        # allowed-tools: a wrapper-granting skill without the gate permission is caught; with it, clean; no GPT skill = measured nothing
        atr = os.path.join(t, "atroot")      # own root — the table cells above left a skills/fz-gpt there
        sk = os.path.join(atr, "skills", "fz-a")
        os.makedirs(sk); os.makedirs(os.path.join(atr, "scripts"))
        for x in ("gpt-call.sh", "gpt-exec.sh", "x.py"):
            open(os.path.join(atr, "scripts", x), "w").close()
        open(os.path.join(sk, "SKILL.md"), "w").write("---\nname: a\nallowed-tools: >-\n  Read, Bash(${CLAUDE_PLUGIN_ROOT}/scripts/gpt-exec.sh*)\nmetadata:\n  x: 1\n---\nbody\n")
        expect("allowed-tools: wrapper without gate caught", lambda: lint_allowed_tools(atr), ("ok", lambda r: len(r[0]) == 1 and r[1] >= 1))
        open(os.path.join(sk, "SKILL.md"), "w").write("---\nname: a\nallowed-tools: >-\n  Read, Bash(${CLAUDE_PLUGIN_ROOT}/scripts/gpt-call.sh*), Bash(${CLAUDE_PLUGIN_ROOT}/scripts/gpt-exec.sh*)\n---\nbody\n")
        expect("allowed-tools: gate granted -> clean", lambda: lint_allowed_tools(atr), ("ok", lambda r: r[0] == [] and r[1] >= 1))
        open(os.path.join(sk, "SKILL.md"), "w").write("---\nname: a\nallowed-tools: >-\n  Read, Bash(${CLAUDE_PLUGIN_ROOT}/scripts/x.py*)\n---\n\"${FZ_PLUGIN_ROOT}/scripts/gpt-call.sh\" verify\n")
        expect("allowed-tools: body calls the gate without its rule -> caught", lambda: lint_allowed_tools(atr), ("ok", lambda r: len(r[0]) == 1 and "may call GPT" in r[0][0]))
        # F-1412 — what each rule opens, judged on the real path. atr holds scripts/ and skills/fz-a; `far` is a folder outside it
        far, P = os.path.join(t, "atroot-far"), "${CLAUDE_PLUGIN_ROOT}/"
        os.makedirs(os.path.join(far, "scripts")); open(os.path.join(far, "scripts", "x.py"), "w").close()
        os.symlink(os.path.join(far, "scripts"), os.path.join(atr, "scripts", "away"))
        os.symlink(os.path.join(far, "scripts", "x.py"), os.path.join(atr, "scripts", "away.py"))

        def grant(rules, body="body"):
            open(os.path.join(sk, "SKILL.md"), "w").write(f"---\nname: a\nallowed-tools: >-\n  Read, {rules},\n  Grep\n---\n{body}\n")
            return [x.split("SKILL.md: ", 1)[1] for x in lint_allowed_tools(atr)[0] if "SKILL.md" in x]

        def each(rules, word):
            return [r for r in rules if [word in x for x in grant(r)] != [True]]   # 규칙마다 그 까닭 하나만 나와야 한다
        none, out = ("ok", lambda r: r == []), "outside the plugin folder"
        expect("f1412-any-folder-blocked", lambda: each(["Bash(python3 */scripts/*)", "Bash(*/scripts/gpt-call.sh*)", "Bash(python3 scripts/x.py)", "Bash(./x.sh)",
                                                         "Bash(git*)", "Bash(python3.11 *)", "Bash(env *)", "Bash(npx tool *)", "Bash(python3)"], out), none)
        expect("f1412-bare-bash-blocked", lambda: each(["Bash", "Bash(*)", "Bash()", "Bash, Bash(git diff *)"], out), none)
        expect("f1412-plugin-root-passes", lambda: [r for r in (f"Bash(python3 {P}scripts/*)", f'Bash(python3 "{P}scripts/*)', f"Bash({P}scripts/gpt-call.sh*)",
                                                                f'Bash(bash "{P}scripts/gpt-call.sh"*)', f'Bash(bash "{P}skills/fz-a"/SKILL.md *)', "Bash(git diff *)",
                                                                "Bash(git branch -r)", "Bash(grep *)") if grant(r)], none)
        expect("f1412-dead-path-blocked", lambda: each([f"Bash(python3 {P}scripts/gone.py*)", f"Bash({P}gone/*)"], "names nothing"), none)
        expect("f1412-outside-root-blocked", lambda: each([f"Bash(python3 {far}/scripts/x.py*)", f"Bash(python3 {atr}/scripts/x.py*)", f"Bash(python3 {P}../atroot-far/scripts/*)",
                                                           f"Bash(python3 {P}scripts/*/../../../atroot-far/scripts/x.py)", f"Bash(python3 {P}scripts/away/*)", f"Bash(python3 {P}scripts/away.py*)",
                                                           f"Bash(python3 {P}*)", f"Bash(python3 {P[:-1]}-far/scripts/*)"], out), none)
        call = '"${FZ_PLUGIN_ROOT}/scripts/x.py"'
        expect("f1412-shared-scripts-need-rule", lambda: (grant(f"Bash(python3 {P}skills/fz-a/*)", call), grant(f"Bash(python3 {P}scripts/*)", call), grant("Edit", call),
                                                          grant("Bash(git diff *)", '"${FZ_PLUGIN_ROOT}/skills/fz-a/scripts/x.py"')),
               ("ok", lambda r: [len(x) for x in r] == [1, 0, 0, 0] and "calls the shared scripts/" in r[0][0]))
        os.makedirs(os.path.join(sk, "scripts"))
        expect("f1412-own-scripts-need-rule", lambda: (grant(f"Bash(python3 {P}scripts/*)"), grant(f"Bash(python3 {P}skills/fz-a/scripts/*)"), grant("Edit")),
               ("ok", lambda r: [len(x) for x in r] == [1, 0, 1] and "has its own scripts/" in r[0][0]))
        shutil.rmtree(os.path.join(atr, "skills", "fz-a"))
        expect("allowed-tools: no GPT skill -> measured nothing", lambda: lint_allowed_tools(atr), ("ok", lambda r: r[1] == 0 and len(r[0]) == 1))
    finally:
        shutil.rmtree(t, ignore_errors=True)
    for f in fails:
        print("FAIL", f)
    print("GPT-KINDS-SELFTEST", "OK" if not fails else f"FAIL ({len(fails)})")
    print(f"self-test gpt_kinds: {'OK' if not fails else 'FAIL'} ({checks[0]} checks, {len(fails)} failed)")
    return 0 if not fails else 1


def main(argv):
    if argv[:1] == ["--self-test"]:
        return self_test()
    if argv[:1] == ["launcher-policy"] and len(argv) >= 2:
        if len(argv) > 2:
            print(f"GPT-KINDS-USAGE(10): unknown argument {argv[2]}", file=sys.stderr)
            return 10
        try:
            pol = launcher_policy(argv[1])
        except Usage as e:
            print(f"GPT-KINDS-USAGE(10): {e}", file=sys.stderr)
            return 10
        except Broken as e:
            print(f"GPT-KINDS-BROKEN(11): {e}", file=sys.stderr)
            return 11
        for key in ("ROLE", "SCHEMA", "SPAWN_LINE"):
            print(f"{key}={pol[key]}")
        return 0
    if argv[:1] == ["help"] and len(argv) <= 2:
        try:
            print(help_text(*argv[1:]))
        except Usage as e:
            print(f"GPT-KINDS-USAGE(10): {e}", file=sys.stderr)
            return 10
        except Broken as e:
            print(f"GPT-KINDS-BROKEN(11): {e}", file=sys.stderr)
            return 11
        return 0
    if argv[:1] == ["skill-path"] and len(argv) == 2:
        print(skill_path(argv[1]))
        return 0
    if argv[:2] == ["lint", "--consumers"]:
        rest, root, only, tools = argv[2:], ROOT, [], False
        while rest:
            if rest[0] == "--root" and len(rest) >= 2:
                root, rest = os.path.abspath(rest[1]), rest[2:]
            elif rest[0] == "--allowed-tools":
                tools, rest = True, rest[1:]
            elif rest[0] == "--only":
                only, rest = [x for x in rest[1:] if not x.startswith("--")], [x for x in rest[1:] if x.startswith("--")]
            else:
                print(f"unknown argument: {rest[0]}", file=sys.stderr)
                return 10
        reg = load(os.path.join(root, "scripts", "gpt-kinds.json"))
        v, nf, nb = lint_consumers(root, only, reg)
        v += lint_allow(reg, root)
        try:
            vr, nr = lint_rounds(root, only)
        except Broken as e:
            vr, nr = [str(e)], 0
        if not vr and nr == 0 and not only:
            vr = ["round lint: no counted-kind call line under skills · modules · guides — measured nothing"]
        v += vr
        vk, nk = lint_kind_refs(root, reg, only)
        if not vk and nk == 0 and not only:
            vk = ["kind-name lint: no literal kind word after gpt-call.sh in a command shape (skills · modules · guides · agents · "
                  "workflows · README · CLAUDE.md) — measured nothing"]
        v += vk
        nt = 0
        if tools:
            vt, nt = lint_allowed_tools(root)
            v += vt
        for x in v:
            print("LINT", x)
        print("GPT-KINDS-CONSUMERS", "OK" if not v else f"FAIL ({len(v)})", f"files={nf} bash-blocks={nb} round-calls={nr} kind-refs={nk}" + (f" gpt-skills={nt}" if tools else ""))
        return 0 if not v and nb > 0 else 11
    if argv[:1] == ["table"] and len(argv) in (2, 4) and argv[1] in ("--write", "--check") and (len(argv) == 2 or argv[2] == "--root"):
        root = os.path.abspath(argv[3]) if len(argv) == 4 else ROOT
        problems = table(root, write=argv[1] == "--write")
        if argv[1] == "--check":   # the rendered 호출자 column is only true if the declared callers match real wiring
            problems += check_callers(load(os.path.join(root, "scripts", "gpt-kinds.json")), root)
        for x in problems:
            print("TABLE", x)
        print("GPT-KINDS-TABLE", "OK" if not problems else f"FAIL ({len(problems)})")
        return 0 if not problems else 11
    if argv[:1] == ["callers"] and len(argv) in (1, 3) and (len(argv) == 1 or argv[1] == "--root"):
        root = os.path.abspath(argv[2]) if len(argv) == 3 else ROOT
        reg = load(os.path.join(root, "scripts", "gpt-kinds.json"))
        print(json.dumps(callers_scan(root, reg), ensure_ascii=False, indent=1))
        problems = check_callers(reg, root)
        for x in problems:
            print("CALLERS", x)
        print("GPT-KINDS-CALLERS", "OK" if not problems else f"FAIL ({len(problems)})")
        return 0 if not problems else 11
    if argv[:1] == ["lint"] and (len(argv) == 1 or (argv[1:2] == ["--root"] and len(argv) == 3)):
        root = os.path.abspath(argv[2]) if len(argv) == 3 else ROOT
        v = lint(root=root)
        n_kinds = len(load(os.path.join(root, "scripts", "gpt-kinds.json"))["kinds"]) if not any("registry" in x for x in v) else 0
        for x in v:
            print("LINT", x)
        print("GPT-KINDS-LINT", "OK" if not v else f"FAIL ({len(v)})", f"kinds={n_kinds} role-files={role_pins(root)[1]}")
        return 0 if not v else 11
    if argv[:1] == ["evidence-check"] and len(argv) in (7, 9) and argv[1:7:2] == ["--root", "--tier", "--diff"] and argv[7:8] in ([], ["--stem"]):
        return evidence_check(argv[2], argv[4], argv[6], stem=argv[8] if len(argv) == 9 else "")
    if argv[:1] == ["compose"] and argv[1:2] == ["--plan-dir"] and len(argv) == 3:
        compose(argv[2])
        return 0
    if argv[:1] == ["resolve"] and argv[1:2] == ["--plan-dir"] and len(argv) >= 4:
        d, kind, tokens = argv[2], argv[3], argv[4:]
        plan = {}
        try:
            plan = resolve(kind, tokens, plan_dir=d)
        except Usage as e:
            write_plan(d, _partial(kind, tokens), f"GPT-CALL-USAGE(10): {e}")
            print(f"GPT-CALL-USAGE(10): {e}", file=sys.stderr)
            return 10
        except Broken as e:
            write_plan(d, _partial(kind, tokens), f"GPT-CALL-BROKEN(11): {e}")
            print(f"GPT-CALL-BROKEN(11): {e}", file=sys.stderr)
            return 11
        write_plan(d, plan)
        return 0
    print("usage: gpt_kinds.py resolve --plan-dir DIR KIND [inputs...] | compose --plan-dir DIR | help [KIND] | skill-path ROLE | lint | --self-test", file=sys.stderr)
    return 10


def _partial(kind, tokens):
    """What the gate needs to clean up after a refused call: the OUT lock of a wrapper kind, the --session-file to keep,
    and an audit's iso for a kind that takes --audit (verify-cross). Best effort — never raises."""
    p = {"adapter": "", "argv": [], "lock": "", "session_in": "", "codex_home": "", "cleanup_iso": ""}
    try:
        k = load()["kinds"].get(kind) or {}
        if k.get("launcher") == "wrapper":
            given = {part[0]: part[1] for part in reversed(walk(tokens, VALUE_INPUTS | set(COMMON_ENV))) if len(part) == 2}
            for flag, key in (("--out", "lock"), ("--session-file", "session_in")):
                p[key] = given.get(flag, "")
            ins = k.get("inputs") or {}
            # only a kind that takes --audit owns that session — a refused call must not clean an iso it would never have used
            if "audit" in ins.get("required", []) + ins.get("optional", []) and "--audit" in given:
                audit = _read_audit(given["--audit"])
                p["cleanup_iso"] = audit.get("iso") or ""
                p["session_in"] = p["session_in"] or audit.get("sessionFile") or ""
    except Exception:   # noqa: BLE001 — cleanup hints only
        pass
    return p


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except SystemExit:
        raise
    except Exception as e:   # noqa: BLE001 — an internal error is a dependency failure (11), never 1
        print(f"GPT-CALL-BROKEN(11): resolver error: {type(e).__name__}: {e}", file=sys.stderr)
        sys.exit(11)
