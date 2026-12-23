#!/bin/bash
# GPT kind 호출자 대조 · challenger 두 칸 왕복 (F-467 · F-466).
#
# ⛔ 실제 `scripts/gpt_kinds.py` · `scripts/gpt-kinds.json` · `schemas/gpt_peer_review_schema.json` ·
#    `scripts/validate-gpt-output.py` 로 돈다. 심은 결함은 임시 사본에만 넣는다.
# 셀:
#   table-equals-grep     ① 이 트리에서 `gpt_kinds.py callers` 가 OK(선언 호출자 = 실제 배선)
#                         ② 사본에 배선 없는 선언(final ← '/fz-pr 전')을 심으면 FAIL — unwired claim
#                         ③ 사본의 fz-commit 에 선언 없는 실제 호출(gpt-call.sh peer-da)을 심으면 FAIL
#                         ④ '명시 호출' 줄은 배선으로 세지 않는다(같은 호출을 그 표시와 함께 심으면 OK)
#   pipeline-chain-declared  /fz 파이프라인 체인(modules/pipelines.md `| 체인 | fz-gpt <kind> |`)도 배선이다. 사본에 심으면 FAIL:
#                         ① §16 체인을 비격리 plan 으로 되돌림 — plan 의 callers 가 §16 을 들지 않는다
#                         ② independent-plan callers 에서 §16 표지를 뺌 ③ plan callers 에 §16 표지를 다시 넣음 — 그 절 체인은 plan 을 부르지 않는다
#   prose-matches-registry  손으로 쓴 문장도 등록 표와 같아야 한다. 사본의 fz-gpt 문서에 심으면 FAIL: ① 스키마가 다른 kind 를 한 스키마로 묶은 줄(꼴 둘 —
#                         백틱 · 빗금 나열) ② 호출자로 등록되지 않은 스킬이 그 kind 를 부른다는 표 줄. 같은 꼴의 맞는 줄은 통과
#   planner-example-valid 계획 역할 스킬(gpt-skills/fz-planner)의 출력 예시가 응답 스키마를 통과한다 · 필수 칸을 뺀 예시는 거부(exit 1)
#   challenger-roundtrip  두 칸(compiler_verifiable · ruleSource)을 issues · challenges 에 담은 응답이 통과하고
#                         값이 그대로 남는다 · null 도 통과 · ruleSource 'bogus' 는 거부(exit 1)
#   peer-independent-gate fz-peer-review Tier 경로의 정문 kind peer-independent-review(F-646) — 실제 정문 · 런처를 가짜 CLI(공용 도우미 ../_shim/shim_env.sh 의 홈 밖 shim 사본)로 돌린다.
#                         Tier 0 ~ 3 마다 유효 폴더 → exit 0 · CLI 1회 / 슬롯 부재 → 10 · CLI 0회. Tier 1 에서 결속 불일치(다른 리뷰의 diff ·
#                         이전 Tier 폴더 · tier.txt 없음) · 검사기 실패(tools.md 없음 → 10 · 표를 못 읽는 사본 → 11) · 폴더 없음 → CLI 0회.
#                         유효 run 의 격리 config 는 허용 목록 프로필(fz-iso)이라 격리 폴더 밖 근거 폴더를 덮는 read 줄이 없다(deny 줄이 아니라 허용 목록이 막는다) · 통과 표식 파일을 남기지 않는다.
#                         호출마다 --requirement = 그 폴더의 review-perspective.md(C-12 — 정문이 바이트로 결속한다)
#                         Tier 2 · 3 폴더는 브리프 파일도 든다(C-4 — 정문 슬롯 검사가 요구한다): intent-context.md · 그 폴더의 관점 · 의도 글로
#                         실제 `review_brief.py check --tree swarm-tree-<40hex>` 를 돌린 evidence/brief-check.json · target.json sha = 그 40hex
#   peer-independent-requirement-mismatch  C-12 — 다른 것은 다 유효한 Tier 1 폴더에 --requirement 바이트가 폴더의 review-perspective.md 와
#                         다르면 10 · CLI 0회(GPT 를 띄우지 않는다) · 폴더에 review-perspective.md 가 없어도 10 · CLI 0회
#   peer-independent-brief-reject  C-4 — 슬롯은 다 찬 Tier 2 폴더에 브리프 파일(intent-context.md · brief-check.json)이 없으면 정문 슬롯 검사가
#                         거부 → 10 · CLI 0회 · stderr 에 브리프 결속 사유
# 출력: 셀마다 `<셀>: PASS|FAIL <이유>` · 끝에 `kinds-callers: PASS|FAIL`
# exit: 0 전건 통과 · 1 단언 실패 · 2 준비 실패(python3 · 파일 부재)
set -u
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../../.." 2>/dev/null && pwd)"
command -v python3 >/dev/null 2>&1 || { echo "SETUP python3 부재"; exit 2; }
for f in scripts/gpt_kinds.py scripts/gpt-kinds.json schemas/gpt_peer_review_schema.json scripts/validate-gpt-output.py; do
  [ -f "$ROOT/$f" ] || { echo "SETUP $f 없음: $ROOT"; exit 2; }
done
# 공용 shim 도우미 — shim 사본(홈 밖) · 합성 CLI 홈 · 로컬 자동 로드 표(FZ_RUN_STATE). 아래 Python 이 SHIM_BIN · SHIM_ENV_HELPER · SHIM_ENV_FILE ·
#   FZ_RUN_STATE 를 읽는다. peer-independent-gate 는 정문 → 독립 런처 → 래퍼 길이다 — 래퍼가 CLI 를 env -i 로 띄워 셀 지시(FZ_SHIM_*)가 닿지 않으므로
#   부르기 전에 shim_env_write 로 shim 옆 지시 파일에 쓴다
. "$ROOT/tests/fixtures/gpt/_shim/shim_env.sh" || { echo "SETUP 공용 shim 도우미를 읽지 못했다"; exit 2; }
ST="$(mktemp -d "${TMPDIR:-/tmp}/fz-kc-shim.XXXXXX")" || { echo "SETUP mktemp 실패"; exit 2; }
trap 'rm -rf "$ST"' EXIT
shim_env_setup "$ST" 2>&1 || { echo "SETUP 공용 shim 도우미 준비 실패"; exit 2; }

PYTHONDONTWRITEBYTECODE=1 python3 -B - "$ROOT" <<'PY'
import copy, json, os, re, shlex, shutil, subprocess, sys, tempfile
ROOT = sys.argv[1]
fails = []


def case(name, ok, why=""):
    print(f"{name}: {'PASS' if ok else 'FAIL'}" + ("" if ok else f" {why}"))
    if not ok:
        fails.append(name)


def callers(root):
    r = subprocess.run([sys.executable, os.path.join(root, "scripts", "gpt_kinds.py"), "callers", "--root", root],
                       capture_output=True, text=True)
    return r.returncode, r.stdout + r.stderr


def sandbox():
    d = tempfile.mkdtemp(prefix="kinds-callers-")
    for sub in ("scripts", "skills", "modules"):
        shutil.copytree(os.path.join(ROOT, sub), os.path.join(d, sub))
    return d


# ── table-equals-grep ───────────────────────────────────────────────
problems = []
rc, out = callers(ROOT)
if rc != 0 or "GPT-KINDS-CALLERS OK" not in out:
    problems.append(f"tree: rc={rc} {out.strip().splitlines()[-1] if out.strip() else ''}")
d = sandbox()
try:
    reg_p = os.path.join(d, "scripts", "gpt-kinds.json")
    reg = json.load(open(reg_p, encoding="utf-8"))
    if "final" not in reg.get("kinds", {}):
        problems.append("registry has no kind 'final' (seed target missing)")
    else:
        reg["kinds"]["final"]["callers"] = ["/fz-pr 전"]
        json.dump(reg, open(reg_p, "w", encoding="utf-8"), ensure_ascii=False)
        rc, out = callers(d)
        if rc == 0 or "unwired claim" not in out:
            problems.append(f"seeded unwired declaration not caught: rc={rc}")
finally:
    shutil.rmtree(d, ignore_errors=True)
d = sandbox()
try:
    skill = os.path.join(d, "skills", "fz-commit", "SKILL.md")
    base = open(skill, encoding="utf-8").read()
    open(skill, "w", encoding="utf-8").write(base + '\n"${FZ_PLUGIN_ROOT}/scripts/gpt-call.sh" peer-da --cd x --out y --prompt-file z\n')
    rc, out = callers(d)
    if rc == 0 or "skills/fz-commit calls it" not in out:
        problems.append(f"seeded undeclared call not caught: rc={rc}")
    open(skill, "w", encoding="utf-8").write(base + '\n수동 점검은 명시 호출: "${FZ_PLUGIN_ROOT}/scripts/gpt-call.sh" peer-da\n')
    rc, out = callers(d)
    if rc != 0:
        problems.append(f"'명시 호출' line was counted as wiring: rc={rc}")
finally:
    shutil.rmtree(d, ignore_errors=True)
case("table-equals-grep", not problems, "; ".join(problems))

# ── pipeline-chain-declared ─────────────────────────────────────────
PLAN_PARALLEL = "/fz plan-parallel (modules/pipelines.md §16)"
CHAIN_ISO, CHAIN_PLAIN = "| 체인 | fz-gpt independent-plan |", "| 체인 | fz-gpt plan |"


def seeded(edit_pipe=False, edit_reg=None):
    """사본 하나에 결함 하나를 심고 `callers` 를 돌린다 → (rc, 출력) · 심을 자리가 없으면 (None, 사유)."""
    d = sandbox()
    try:
        pipe = os.path.join(d, "modules", "pipelines.md")
        reg_p = os.path.join(d, "scripts", "gpt-kinds.json")
        if edit_pipe:
            text = open(pipe, encoding="utf-8").read()
            if text.count(CHAIN_ISO) != 1:
                return None, f"modules/pipelines.md has {text.count(CHAIN_ISO)} '{CHAIN_ISO}' rows (seed target missing)"
            open(pipe, "w", encoding="utf-8").write(text.replace(CHAIN_ISO, CHAIN_PLAIN))
        if edit_reg:
            reg = json.load(open(reg_p, encoding="utf-8"))
            why = edit_reg(reg["kinds"])
            if why:
                return None, why
            json.dump(reg, open(reg_p, "w", encoding="utf-8"), ensure_ascii=False)
        return callers(d)
    finally:
        shutil.rmtree(d, ignore_errors=True)


def drop_ip_label(kinds):
    c = kinds.get("independent-plan", {}).get("callers") or []
    if PLAN_PARALLEL not in c:
        return f"independent-plan callers have no '{PLAN_PARALLEL}' (seed target missing)"
    kinds["independent-plan"]["callers"] = [x for x in c if x != PLAN_PARALLEL]


def add_plan_label(kinds):
    if "plan" not in kinds or PLAN_PARALLEL in (kinds["plan"].get("callers") or []):
        return f"registry has no kind 'plan', or its callers already carry '{PLAN_PARALLEL}' (seed target missing)"
    kinds["plan"]["callers"] = list(kinds["plan"].get("callers") or []) + [PLAN_PARALLEL]


problems = []
for name, kw, want in (("chain back to plan", {"edit_pipe": True}, "kind plan: modules/pipelines.md §16 chains it"),
                       ("independent-plan label dropped", {"edit_reg": drop_ip_label}, "kind independent-plan: modules/pipelines.md §16 chains it"),
                       ("plan label put back", {"edit_reg": add_plan_label}, f"kind plan: declared caller '{PLAN_PARALLEL}' cites modules/pipelines.md §16")):
    rc, out = seeded(**kw)
    if rc is None:
        problems.append(f"{name}: {out}")
    elif rc == 0 or want not in out:
        problems.append(f"{name}: not caught (rc={rc})")
case("pipeline-chain-declared", not problems, "; ".join(problems))

# ── challenger-roundtrip ────────────────────────────────────────────
VAL = os.path.join(ROOT, "scripts", "validate-gpt-output.py")
PEER = os.path.join(ROOT, "schemas", "gpt_peer_review_schema.json")
ISSUE = {
    "id": "ARCH-001", "perspective": "architecture", "file": "Feature.swift", "line_range": "10-20",
    "severity": "suggestion", "confidence": 70, "origin": "regression",
    "description": "fixture 이슈", "impact": "fixture 영향", "suggestion": "fixture 제안",
    "alternatives": [{"label": "A", "description": "그대로", "pros": ["변경 없음"], "cons": ["유지"]}],
    "recommended": "A", "evidence_trace": "Feature.swift:10", "scope_disposition": "scope-in",
    "symptom_screen": None, "symptom_reach": None,
    "compiler_verifiable": True, "ruleSource": "plugin-default",
}
CH = {"target_issue_id": "ARCH-001", "action": "reverse", "reason": "컴파일러가 판정한다",
      "compiler_verifiable": True, "ruleSource": "project"}
BASE = {"schemaVersion": "1.1", "agent": "gpt-challenger", "agent_status": "ok", "status_reason": "정상",
        "issues": [ISSUE], "challenges": [CH], "strengths": ["fixture"], "overall_assessment": "good"}


def validate(doc):
    fd, p = tempfile.mkstemp(suffix=".json")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(doc, f, ensure_ascii=False)
    r = subprocess.run([sys.executable, VAL, p, PEER], capture_output=True, text=True)
    back = json.load(open(p, encoding="utf-8"))
    os.unlink(p)
    return r.returncode, back, (r.stdout + r.stderr).strip()


problems = []
rc, back, msg = validate(BASE)
if rc != 0:
    problems.append(f"full response rejected rc={rc}: {msg[-160:]}")
elif (back["issues"][0].get("compiler_verifiable") is not True or back["issues"][0].get("ruleSource") != "plugin-default"
      or back["challenges"][0].get("compiler_verifiable") is not True or back["challenges"][0].get("ruleSource") != "project"):
    problems.append("field values not preserved")
nulls = copy.deepcopy(BASE)
for item in nulls["issues"] + nulls["challenges"]:
    item["compiler_verifiable"], item["ruleSource"] = None, None
rc, _, msg = validate(nulls)
if rc != 0:
    problems.append(f"null fields rejected rc={rc}: {msg[-160:]}")
bad = copy.deepcopy(BASE)
bad["issues"][0]["ruleSource"] = "bogus"
rc, _, msg = validate(bad)
if rc != 1:
    problems.append(f"ruleSource 'bogus' not rejected as a contract violation (rc={rc})")
case("challenger-roundtrip", not problems, "; ".join(problems))

# ── peer-independent-gate (F-646) ──────────────────────────────────
SHIM = os.environ["SHIM_BIN"]   # 공용 도우미 shim 사본 폴더(홈 밖 — 저장소 안 shim 은 래퍼 cli-probe 가 11 cli-under-home 으로 닫는다)
SAMPLE = os.path.join(ROOT, "tests", "fixtures", "gpt", "independent-arm", "sample-review-ok.json")
TIER_SLOTS = {0: ["requirements", "old-new-pairs", "base-behavior"], 1: ["requirements", "old-new-pairs", "base-behavior", "base-patterns"]}
TIER_SLOTS[2] = TIER_SLOTS[1] + ["producer-consumer", "convention-samples", "open-observations"]   # F-105
TIER_SLOTS[3] = TIER_SLOTS[2] + ["caller-analysis", "semantic-mapping", "deletion-verification"]
TOOLS = "[Serena 미사용 — fixture] · context7 목록✓ · sc 목록✓ · seq 목록✓ · pr-review 목록✓ · 스택 스킬 없음\n"
DA = "diff --git a/src/a.ts b/src/a.ts\n--- a/src/a.ts\n+++ b/src/a.ts\n@@ -1 +1 @@\n-a\n+b\n"
DB = "diff --git a/src/z.ts b/src/z.ts\n--- a/src/z.ts\n+++ b/src/z.ts\n@@ -1 +1 @@\n-y\n+z\n"
PERSPECTIVE = "## 요청 원문\nfixture 요청\n"
T =os.path.realpath(tempfile.mkdtemp(prefix="kinds-callers-pir-"))
H = os.path.join(T, "home")
os.makedirs(os.path.join(H, ".codex"))
open(os.path.join(H, ".codex", "auth.json"), "w").write('{"fake":"auth"}\n')
# C-4 — Tier ≥ 2 폴더의 브리프는 git_prep.py tree 산출 꼴(swarm-tree-<40hex>) 폴더로 검사한다 · 그 40hex 가 target.json sha 다(brief_status 가 같음으로 대조)
BRIEF_SHA = "abc1234def5678" + "0" * 26
BRIEF_TREE = os.path.join(T, "swarm-tree-" + BRIEF_SHA)
os.makedirs(os.path.join(BRIEF_TREE, "src"))
open(os.path.join(BRIEF_TREE, "src", "a.ts"), "w").write("b\n")
INTENT = "fixture 의도 글\n"


def evdir(name, tier, slots, diff=DA, tier_txt=True, tools=True, perspective=True, brief=True):
    d = os.path.join(T, name)
    os.makedirs(os.path.join(d, "evidence"))
    if perspective:   # C-12 — gate() 의 기본 --requirement 가 이 파일이다(런처는 빈 입력 파일을 거부한다)
        open(os.path.join(d, "review-perspective.md"), "w", encoding="utf-8").write(PERSPECTIVE)
    if tier_txt:
        open(os.path.join(d, "tier.txt"), "w").write(f"{tier}\nrationale: fixture\n")   # 실제 기록 꼴(peer-review-tiers.md — 첫 줄 숫자)
    for sl in slots:
        body = "## 호출\n- fixture\n\n## 구현\n해당 없음 — fixture\n" if sl == "caller-analysis" else f"# {sl}\nfixture\n"
        open(os.path.join(d, "requirements.md" if sl == "requirements" else os.path.join("evidence", sl + ".md")), "w").write(body)
    if tools:
        open(os.path.join(d, "evidence", "tools.md"), "w").write(TOOLS)
    json.dump({"kind": "pr", "ref": "pr-1", "sha": BRIEF_SHA if tier >= 2 else "abc1234def5678"}, open(os.path.join(d, "target.json"), "w"))
    open(os.path.join(d, "diff.patch"), "w").write(diff)
    if tier >= 2 and brief:   # C-4 — 그 폴더의 관점 · 의도 글로 실제 review_brief.py check(해시 결속)
        open(os.path.join(d, "intent-context.md"), "w", encoding="utf-8").write(INTENT)
        subprocess.run([sys.executable, "-B", os.path.join(ROOT, "scripts", "review_brief.py"), "check", "--perspective", os.path.join(d, "review-perspective.md"),
                        "--intent", os.path.join(d, "intent-context.md"), "--tree", BRIEF_TREE, "--out", os.path.join(d, "evidence", "brief-check.json")],
                       capture_output=True, stdin=subprocess.DEVNULL)
    return d


open(os.path.join(T, "current.patch"), "w").write(DA)


def gate(cell, root, tier, diff, tree=ROOT, stem_of=None, requirement=None):
    """정문 peer-independent-review 한 번 → (exit, CLI 호출 수, stderr, 격리 config 사본 · 없으면 ''). stem_of = 다른 셀의 --out-dir · --run-id 를 다시 쓴다.
    requirement = --requirement 파일(기본: 그 폴더의 review-perspective.md — 정본 호출과 같은 꼴)."""
    requirement = requirement or os.path.join(root, "review-perspective.md")
    out = os.path.join(T, "out-" + (stem_of or cell))
    os.makedirs(out, exist_ok=True)
    cap = os.path.join(T, f"argv-{cell}.json")
    rec = os.path.join(SHIM, "rec")
    ncalls = lambda: len(open(os.path.join(rec, "calls"), encoding="utf-8").read().splitlines()) if os.path.isfile(os.path.join(rec, "calls")) else 0
    before = ncalls()
    # 래퍼는 CLI 를 env -i 로 띄워 셀 지시(FZ_SHIM_*)가 닿지 않는다 — 정문 · 런처 · 래퍼 길을 부르기 전에 공용 도우미로 shim 옆 지시 파일에 쓴다.
    #   감사 rollout 은 shim 기본 rollout(허용 목록 꼴 turn_context · 래퍼 세션 계보)이다 — 옛 FZ_SHIM_ROLLOUT 은 이 세션 계보가 아니라 사후 스캔이 12 로 닫는다
    #   PATH 는 shim 사본 폴더 + 시스템 폴더만(사용자 python3 가 $HOME 아래 가상환경을 가리키는 얇은 사본이면 임시 HOME 에서 깨진다)
    env = {k: v for k, v in os.environ.items() if k not in ("CODEX_HOME", "FZ_GPT_CHOICE_DIR", "FZ_GPT_ARTIFACT", "FZ_WORK_DIR", "FZ_CLAUDE_REALS",
                                                            "OPENAI_API_KEY", "CODEX_API_KEY", "FZ_SHIM_ROLLOUT")}
    env.update(PATH=SHIM + ":/usr/bin:/bin:/usr/sbin:/sbin", HOME=H, CODEX_HOME=os.path.join(H, ".codex"), TMPDIR=os.path.join(T, "tmp"),
               CLAUDE_CODE_SESSION_ID="kc-pir-no-choice", FZ_RUN_STATE=os.environ["FZ_RUN_STATE"], FZ_TELEMETRY_DIR=os.path.join(T, "tel"),
               FZ_SHIM_CAPTURE=cap, FZ_SHIM_OUTPUT=open(SAMPLE).read(), PYTHONDONTWRITEBYTECODE="1")
    w = subprocess.run(["bash", "-c", '. "$1" && shim_env_write "$2"', "shim-env", os.environ["SHIM_ENV_HELPER"], os.environ["SHIM_ENV_FILE"]],
                       env=env, capture_output=True, text=True)
    if w.returncode != 0:
        raise RuntimeError("SETUP shim 지시 파일 쓰기 실패: " + w.stderr.strip()[-160:])
    os.makedirs(env["TMPDIR"], exist_ok=True)
    r = subprocess.run(["bash", os.path.join(tree, "scripts", "gpt-call.sh"), "peer-independent-review", "--evidence-root", root, "--tier", str(tier),
                        "--diff", diff, "--requirement", requirement, "--arm", "A", "--run-id", stem_of or cell, "--out-dir", out],
                       env=env, capture_output=True, text=True, timeout=300)
    # 격리 config 사본 = shim 이 래퍼 CLI env 꼴 호출마다 남기는 rec/config.<n>.toml(n = 그 호출의 번호 = calls 줄 수)
    after = ncalls()
    cfg_copy = os.path.join(rec, f"config.{after}.toml") if after > before else ""
    n = 1 if os.path.isfile(cap) and os.path.getsize(cap) else 0
    return r.returncode, n, r.stderr, (open(cfg_copy, encoding="utf-8").read() if cfg_copy and os.path.isfile(cfg_copy) else "")


def proxy_tree():
    """표를 못 읽는 사본 — modules/peer-review-tiers.md 만 § Tier-Adaptive Evidence 머리를 지운 사본, 나머지는 링크(검사기가 UNRUN 2 로 끝난다)."""
    px = os.path.join(T, "proxy")
    os.makedirs(px)
    for name in os.listdir(ROOT):
        if name not in ("scripts", "modules", ".git"):
            os.symlink(os.path.join(ROOT, name), os.path.join(px, name))
    for sub in ("scripts", "modules"):
        os.makedirs(os.path.join(px, sub))
        for name in os.listdir(os.path.join(ROOT, sub)):
            src = os.path.join(ROOT, sub, name)
            if sub == "modules" and name == "peer-review-tiers.md":
                open(os.path.join(px, sub, name), "w", encoding="utf-8").write(open(src, encoding="utf-8").read().replace("## Tier-Adaptive Evidence", "## (fixture)"))
            else:
                os.symlink(src, os.path.join(px, sub, name))
    return px


problems, req_problems, brief_problems = [], [], []
try:
    for tier in (0, 1, 2, 3):
        v = evdir(f"t{tier}-valid", tier, TIER_SLOTS[tier])
        rc, n, err, cfg = gate(f"t{tier}-valid", v, tier, os.path.join(v, "diff.patch"))
        if (rc, n) != (0, 1):
            problems.append(f"Tier {tier} valid: rc={rc} cli={n} {err.strip().splitlines()[-1:] if err.strip() else ''}")
        else:
            # 허용 목록 프로필 — 격리 폴더 밖 근거 폴더는 deny 줄 없이도 읽히지 않는다: 프로필이 세션 고정(fz-iso)이고 · `:root` read 가 없고 ·
            #   권한 표의 read 줄 어느 것도 근거 폴더를 덮지 않는다(표를 못 읽으면 — 읽는 줄 0 — 거짓 통과가 아니라 실패)
            ents = re.findall(r'^"([^"\n]+)" = "(read|deny)"$', cfg, re.M)
            covers = [k for k, a in ents if a == "read" and (v == k or v.startswith(k.rstrip("/") + "/"))]
            if 'default_permissions = "fz-iso"' not in cfg or (":minimal", "read") not in ents:
                problems.append(f"Tier {tier} valid: isolation config is not the allowlist profile (cannot read its permission table)")
            elif any(k == ":root" for k, _ in ents) or covers:
                problems.append(f"Tier {tier} valid: evidence folder is readable under the isolation config — {covers[:2] or ':root'}")
        m = evdir(f"t{tier}-slot", tier, TIER_SLOTS[tier][:-1])
        rc, n, err, _ = gate(f"t{tier}-slot", m, tier, os.path.join(m, "diff.patch"))
        if rc != 10 or n != 0 or "evidence slots" not in err:
            problems.append(f"Tier {tier} slot missing: rc={rc} cli={n}")
    # 같은 stem 을 거부되는 사전 검사로 다시 부르면 옛 성공 감사가 실패 감사로 덮인다 — 병합기가 옛 결과를 받지 않게(GPT check 8.5 P2)
    a1 = os.path.join(T, "out-t1-valid", "A-t1-valid.audit.json")
    before = json.load(open(a1)).get("exit") if os.path.isfile(a1) else None
    m1 = evdir("t1-reslot", 1, TIER_SLOTS[1][:-1])
    rc, n, _, _ = gate("t1-reslot", m1, 1, os.path.join(m1, "diff.patch"), stem_of="t1-valid")
    after = json.load(open(a1)).get("exit") if os.path.isfile(a1) else None
    if (before, rc, n, after) != (0, 10, 0, 10):
        problems.append(f"refused re-run of a valid stem: audit exit {before} -> {after} · rc={rc} cli={n} (want 0 -> 10 · 10 · 0)")
    o = evdir("other-review", 1, TIER_SLOTS[1], diff=DB)
    p2 = evdir("prior-tier", 2, TIER_SLOTS[2])
    nt = evdir("no-tier-file", 1, TIER_SLOTS[1], tier_txt=False)
    tm = evdir("tools-missing", 1, TIER_SLOTS[1], tools=False)
    for cell, root, tier, diff, want_rc, want_msg in (
            ("other-review", o, 1, os.path.join(T, "current.patch"), 10, "belongs to another review"),
            ("prior-tier", p2, 1, os.path.join(p2, "diff.patch"), 10, "another Tier"),
            ("no-tier-file", nt, 1, os.path.join(nt, "diff.patch"), 10, "no readable Tier"),
            ("tools-missing", tm, 1, os.path.join(tm, "diff.patch"), 10, "evidence slots"),
            ("no-dir", os.path.join(T, "no-such-dir"), 1, os.path.join(T, "current.patch"), 10, "not a folder"),
            ("checker-unrun", evdir("checker-unrun", 1, TIER_SLOTS[1]), 1, None, 11, "could not judge")):
        diff = diff or os.path.join(T, "checker-unrun", "diff.patch")
        rc, n, err, _ = gate(cell, root, tier, diff, tree=proxy_tree() if cell == "checker-unrun" else ROOT)
        if rc != want_rc or n != 0 or want_msg not in err:
            problems.append(f"{cell}: rc={rc}(want {want_rc}) cli={n} msg={'yes' if want_msg in err else 'no'}")
    # C-12 — 폴더 · Tier · diff · 슬롯이 t1-valid 와 같고(그 셀은 exit 0 · CLI 1회) --requirement 만 다르다 → 정문이 GPT 전에 거부
    other = os.path.join(T, "other-perspective.md")
    open(other, "w", encoding="utf-8").write(PERSPECTIVE + "\n## 리뷰 요청 관점\nLead 가 덧붙인 가설\n")
    for cell, kw, want_msg in (("requirement-mismatch", {}, "differs from"),
                               ("requirement-no-perspective", {"perspective": False}, "has no review-perspective.md")):
        rd = evdir(cell, 1, TIER_SLOTS[1], **kw)
        rc, n, err, _ = gate(cell, rd, 1, os.path.join(rd, "diff.patch"), requirement=other)
        if rc != 10 or n != 0 or want_msg not in err:
            req_problems.append(f"{cell}: rc={rc}(want 10) cli={n}(want 0) msg={'yes' if want_msg in err else 'no'} {err.strip().splitlines()[-1:] if err.strip() else ''}")
    # C-4 — 슬롯 · Tier · diff · requirement 가 t2-valid 와 같고(그 셀은 exit 0 · CLI 1회) 브리프 파일만 없다 → 정문 슬롯 검사가 GPT 전에 거부
    nb = evdir("t2-no-brief", 2, TIER_SLOTS[2], brief=False)
    rc, n, err, _ = gate("t2-no-brief", nb, 2, os.path.join(nb, "diff.patch"))
    if rc != 10 or n != 0 or "evidence slots" not in err or "브리프 결속" not in err:
        brief_problems.append(f"t2-no-brief: rc={rc}(want 10) cli={n}(want 0) brief-msg={'yes' if '브리프 결속' in err else 'no'}")
    marks =[os.path.join(dp, f) for dp, _, fs in os.walk(T) for f in fs if "slots-ok" in f]
    if marks:
        problems.append(f"a pass marker file was written: {marks[:2]}")
finally:
    shutil.rmtree(T, ignore_errors=True)
case("peer-independent-gate", not problems, "; ".join(problems))
case("peer-independent-requirement-mismatch", not req_problems, "; ".join(req_problems))
case("peer-independent-brief-reject", not brief_problems, "; ".join(brief_problems))

# ── prose-matches-registry ──────────────────────────────────────────
problems = []
for name, line, want in (("right schema", "- `schemas/gpt_review_schema.json` — `verify` 응답", None),
                         ("contrast after", "`verify` 는 `gpt_review_schema.json` 을 쓰고 `review` 와 `check` 는 스키마 없이 본문을 돌려준다", None),
                         ("contrast with particle", "`verify` 는 `gpt_review_schema.json` 을 쓰고 `review` 는 스키마가 없다", None),
                         ("wrong after contrast", "`gpt_review_schema.json` 은 `verify` 가 쓴다 · `review` 는 스키마 없이 본문을 반환한다 · `validate` 도 쓴다", "kind validate uses"),
                         ("wrong before contrast", "`gpt_review_schema.json` 은 `validate` 가 쓴다 · `review` 는 스키마 없이 반환한다", "kind validate uses"),
                         ("contrast before", "`review` returns text; `verify` uses `gpt_review_schema.json`", None),
                         ("contrast keeps wrong", "`review` 는 스키마 없는 본문 · `validate` 는 `gpt_review_schema.json`", "kind validate uses"),
                         ("next statement", "`verify` uses `gpt_review_schema.json`; compare `review` for code", None),
                         ("contrast same clause", "`verify` uses `gpt_review_schema.json` and `review` does not use a schema", None),
                         ("right caller", "| 스킬 | 사용 서브커맨드 |\n|---|---|\n| /fz-modernize | Phase 3 → independent-plan |", None),
                         ("backtick kinds", "`verify-gates` · `validate` — `schemas/gpt_gate_verdict_schema.json`", "kind validate uses"),
                         ("slash kinds", "- `schemas/gpt_review_schema.json` -- review/verify/check 응답", "kind review uses"),
                         ("wrong caller", "| 스킬 | 사용 서브커맨드 |\n|---|---|\n| /fz-review | Phase 5 → final (PR 전) |", "says /fz-review runs kind final"),
                         ("wrong caller in list", "| 스킬 | 사용 서브커맨드 |\n|---|---|\n| /fz-review | Phase 5 → review/check |", "says /fz-review runs kind check"),
                         ("caller row names a path", "| 스킬 | 사용 서브커맨드 |\n|---|---|\n| /fz-plan | 요구사항 → plan/plan-final.md 저장 |", None),
                         ("other table", "| 스킬 | 다음 |\n|---|---|\n| /fz-code | 빌드 → review 단계 |", None),
                         ("free-form body", "`verify` 는 `gpt_review_schema.json` 을 쓰고 `review` 는 자유 서식이다", None),
                         ("body word is no excuse", "`validate` 는 본문을 `gpt_review_schema.json` 에 맞춘다", "kind validate uses"),
                         ("bold kind", "- **validate** — `gpt_review_schema.json`", "kind validate uses"),
                         ("wrong caller with particle", "| 스킬 | 사용 서브커맨드 |\n|---|---|\n| /fz-review | Phase 5 → final을 부른다 |", "says /fz-review runs kind final"),
                         ("caller row note", "| 스킬 | 사용 서브커맨드 |\n|---|---|\n| /fz-plan | 2.7 → independent-plan (실패하면 plan 초안만 쓴다) |", None),
                         ("paren opens another clause", "- `gpt_review_schema.json` -- validate 응답 (review · check 는 스키마 없는 본문)", "kind validate uses"),
                         ("not free-form", "`validate` 는 자유 서식이 아니라 `gpt_review_schema.json` 으로 답한다", "kind validate uses"),
                         ("body as input", "`validate` 는 앞 본문을 받아 `gpt_review_schema.json` 으로 답한다", "kind validate uses"),
                         ("phrase is not a kind", "**plan 검증** — `review --uncommitted` 결과를 `verify` 가 `gpt_review_schema.json` 으로 답한다", None),
                         ("dash kind", "- `gpt_review_schema.json` -- validate 응답", "kind validate uses")):
    d = sandbox()
    try:
        with open(os.path.join(d, "skills", "fz-gpt", "SKILL.md"), "a", encoding="utf-8") as fh:
            fh.write("\n" + line + "\n")
        rc, out = callers(d)
        if (rc == 0) != (want is None) or (want and want not in out):
            problems.append(f"{name}: rc={rc} {out.strip().splitlines()[-2:]}")
    finally:
        shutil.rmtree(d, ignore_errors=True)
case("prose-matches-registry", not problems, "; ".join(problems))

# ── planner-example-valid ───────────────────────────────────────────
problems = []
blocks = re.findall(r"```json\n(.*?)\n```", open(os.path.join(ROOT, "gpt-skills", "fz-planner", "SKILL.md"), encoding="utf-8").read(), re.S)
if len(blocks) != 1:
    problems.append(f"fz-planner SKILL.md has {len(blocks)} json examples (want 1)")
else:
    d = tempfile.mkdtemp(prefix="planner-example-")
    try:
        whole = json.loads(blocks[0])
        for name, obj, want in (("example", whole, 0), ("no steps", {k: v for k, v in whole.items() if k != "steps"}, 1)):
            p = os.path.join(d, "out.json")
            json.dump(obj, open(p, "w", encoding="utf-8"), ensure_ascii=False)
            r = subprocess.run([sys.executable, os.path.join(ROOT, "scripts", "validate-gpt-output.py"), p,
                                os.path.join(ROOT, "schemas", "gpt_independent_plan_schema.json")], capture_output=True, text=True)
            if r.returncode != want:
                problems.append(f"{name}: exit {r.returncode} (want {want}) {(r.stdout + r.stderr).strip()[:200]}")
    finally:
        shutil.rmtree(d, ignore_errors=True)
case("planner-example-valid", not problems, "; ".join(problems))

print(f"kinds-callers: {'PASS' if not fails else 'FAIL'}")
sys.exit(0 if not fails else 1)
PY
