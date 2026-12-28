#!/bin/bash
# 오케스트레이션 규칙 정본 하나로 (F-480 · F-483 · F-486 · F-488).
#
# 셀:
#   zero-match          0건 폴백 정본 = intent-registry Zero 행(resolver-only → total-miss AskUserQuestion, 다른 추천기 재매핑 없음)
#                       · fz SKILL Phase 1 이 트리거 소스를 스킬 YAML 로 지시하지 않는다 · 3.1 total-miss 가 AskUserQuestion
#   duplicate-trigger   registry 트리거 표에서 두 스킬에 같은 패턴이 있으면 동점 규칙이 있어야 한다 — 동점 처리 줄은 정확히 1개
#   colloquial-stem     구어체 리뷰 행의 어간 4(괜찮 · 문제없 · 잘 된 거 · 맞게 했) × 꼴 3(낱말+? · 낱말 · 다른 낱말 속 어간) 격자 —
#                       앞의 두 꼴만 fz-review 에 걸린다(`?` 가 앞 글자를 선택으로 만드는 수량자로 남으면 '괜찮은' 까지 걸린다)
#   phase0-known-values /fz Phase 0 절차가 아직 모르는 값(파이프라인 이름 · 스텝 수)으로 가르지 않는다 — 그 판정은 § 3.4 이고 Gate 0 의 칸 셋이 그곳을 가리킨다
#   start-command       /fz Phase 0 의 시작 명령 한 줄을 본문에서 뽑아 그대로 돌리면 라벨 · 체인 · GPT 선택의 종료 코드 · 행동 표 · 승인 형식이 다 나온다
#   compact-window      /fz 본문의 앞 5,000자 안에서 실행 중 규칙 세 절이 끝나고(압축 뒤에는 앞부분만 다시 실린다) Gate 의 확인 칸이 줄지 않았다
#   ask-rule            Medium/Low 에서 묻는 조건이 fz SKILL Gate 1 과 registry Medium · Low 행에서 같다 — 두 해석이 실질적으로 다른 작업일 때만
#   autonomous         autonomy_decide: 자율 + 범위 안 + 가역 → PROCEED · 비가역 → ASK · 대화형 → ASK · 미지 모드 → ASK
#   commit-push-matrix  autonomy_decide: {interactive, autonomous} × {commit, push} → 넷 다 BLOCK (범위 안 · 가역이어도)
#   team-skill          fz-commit · fz-pr 이 `## Git Workflow` 제목에 묶이지 않고 governance § 팀 스킬 위임을 가리킨다
#                       · fz-commit 에 무조건 `/sc:sc-git` 커밋 경로가 없다 · governance 에 그 절이 있다
#   single-source       자율 예외 규범 문장은 skills · modules 중 governance 에만 있다 · 소비처는 governance § 자율 모드를 가리킨다
# 출력: 셀마다 `<셀>: PASS|FAIL <이유>` · 끝에 `rules: PASS|FAIL`
# exit: 0 전건 통과 · 1 단언 실패 · 2 준비 실패
set -u
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." 2>/dev/null && pwd)"
command -v python3 >/dev/null 2>&1 || { echo "SETUP python3 부재"; exit 2; }
for f in modules/intent-registry.md modules/governance.md modules/lead-action-default.md skills/fz/SKILL.md \
         skills/fz-commit/SKILL.md skills/fz-pr/SKILL.md scripts/autonomy_decide.py scripts/intent_route_probe.py; do
  [ -f "$ROOT/$f" ] || { echo "SETUP $f 없음: $ROOT"; exit 2; }
done

PYTHONDONTWRITEBYTECODE=1 python3 -B - "$ROOT" <<'PY'
import glob, json, os, re, subprocess, sys, tempfile
ROOT = sys.argv[1]
fails = []


def rd(rel):
    return open(os.path.join(ROOT, rel), encoding="utf-8", errors="replace").read()


def case(name, problems):
    print(f"{name}: {'PASS' if not problems else 'FAIL'}" + ("" if not problems else " " + "; ".join(problems)))
    if problems:
        fails.append(name)


reg, skill, gov = rd("modules/intent-registry.md"), rd("skills/fz/SKILL.md"), rd("modules/governance.md")

# zero-match
p = []
zero = [l for l in reg.splitlines() if l.startswith("| Zero |")]
if len(zero) != 1:
    p.append(f"intent-registry Zero rows {len(zero)} != 1")
elif not ("resolver-only" in zero[0] and "AskUserQuestion" in zero[0]) or "sc-recommend" in zero[0]:
    p.append("Zero row is not 'resolver-only → AskUserQuestion' (or still remaps via sc-recommend)")
if re.search(r"각 스킬 YAML의 `intent-triggers` 정규식과 대조", skill):
    p.append("fz SKILL Phase 1 still matches skill YAML intent-triggers")
if not re.search(r"total-miss[^\n]*AskUserQuestion", skill):
    p.append("fz SKILL 3.1 total-miss → AskUserQuestion line missing")
case("zero-match", p)

# duplicate-trigger
p, owners = [], {}
for l in reg.splitlines():
    cells = [c.strip() for c in l.strip().strip("|").split("|")]
    if len(cells) >= 3 and re.fullmatch(r"`?/?fz[\w-]*`?", cells[0]):
        for pat in re.split(r"\s*[·,]\s*", cells[1] + " · " + cells[2]):
            pat = pat.strip("` ").lower()
            if len(pat) >= 2:
                owners.setdefault(pat, set()).add(cells[0])
dups = {k: v for k, v in owners.items() if len(v) > 1}
ties = [l for l in reg.splitlines() if l.startswith("**동점 처리**")]
if len(ties) != 1:
    p.append(f"tie rule lines {len(ties)} != 1")
if dups and not ties:
    p.append(f"{len(dups)} triggers shared by several skills and no tie rule")
case("duplicate-trigger", p)

# colloquial-stem — 실제 registry 를 intent_route_probe 로 잰다(정규식을 여기 베끼지 않는다)
p = []
GRID = [("이거 괜찮아?", True), ("이거 괜찮아", True), ("괜찮은 라이브러리 추천해줘", False),
        ("이거 문제없어?", True), ("이거 문제없어", True), ("문제없는 방법 알려줘", False),
        ("이거 잘 된 거야?", True), ("이거 잘 된 거야", True), ("잘 된 거 같아", False),
        ("이거 맞게 했어?", True), ("이거 맞게 했어", True), ("맞게 했던 설정 보여줘", False)]
r = subprocess.run([sys.executable, os.path.join(ROOT, "scripts", "intent_route_probe.py"), "--root", ROOT, "--json",
                    *[a for s, _ in GRID for a in ("--sentence", s)]], capture_output=True, text=True)
try:
    got = {x["request"]: "fz-review" in x["matched"] for x in json.loads(r.stdout)["rows"]}
except (ValueError, KeyError, TypeError):
    got = None
if r.returncode != 0 or got is None:
    p.append(f"intent_route_probe rc={r.returncode} — grid not measured")
else:
    p += [f"`{s}` -> fz-review {got.get(s)} != {want}" for s, want in GRID if got.get(s) is not want]
case("colloquial-stem", p)

# ask-rule
p = []
ASK = "두 해석이 실질적으로 다른 작업"
for k in ("Medium", "Low"):
    row = [l for l in reg.splitlines() if l.startswith(f"| {k} (")]
    if len(row) != 1:
        p.append(f"intent-registry {k} rows {len(row)} != 1")
    elif ASK not in row[0] or "AskUserQuestion 필수" in row[0]:
        p.append(f"intent-registry {k} row does not ask only when two readings are different tasks")
g1 = re.search(r"^### Gate 1\b.*?(?=^#|^---)", skill, re.M | re.S)
if not g1 or not re.search(ASK + r"[^\n]*AskUserQuestion", g1.group(0)) or "Medium/Low이면 AskUserQuestion" in g1.group(0):
    p.append("fz SKILL Gate 1 does not ask only when two readings are different tasks")
case("ask-rule", p)

# phase0-known-values
p = []
phase0 = re.search(r"^## Phase 0:.*?(?=^## )", skill, re.M | re.S)
steps, _, gate0 = (phase0.group(0) if phase0 else "").partition("### Gate 0")
s34 = re.search(r"^### 3\.4 .*?(?=^### )", skill, re.M | re.S)
early = [w for w in ("스텝", "explore-plan") if w in steps]
if not gate0 or early:
    p.append(f"fz SKILL Phase 0 branches on values fixed in Phase 3: {early or 'Gate 0 missing'}")
late = [w for w in ("modules/context-artifacts.md", "PROJECT_INDEX.md") if not s34 or w not in s34.group(0)]
if late:
    p.append(f"fz SKILL § 3.4 does not name {late}")
boxes = re.findall(r"^- \[ \] (.*)$", gate0, re.M)
if len(boxes) != 5 or sum(b.startswith("(§ 3.4 에서 판정) ") for b in boxes) != 3:
    p.append(f"fz SKILL Gate 0 must keep 5 boxes with 3 pointing to § 3.4 (got {len(boxes)})")
case("phase0-known-values", p)

# start-command — 사용자 선택 폴더를 건드리지 않게 임시 폴더와 고정 세션 id 로 돌린다
p = []
START = ("intent_route_probe.py", "gpt-choice.sh", "lead-action-default.md", "fz-pipeline-proposal.md")
cmds = [c for c in re.findall(r"`([^`\n]+)`", phase0.group(0) if phase0 else "") if all(n in c for n in START)]
if len(cmds) != 1:
    p.append(f"fz SKILL Phase 0 must hold exactly one start command (got {len(cmds)})")
else:
    with tempfile.TemporaryDirectory() as t:
        saved = os.path.join(t, "choice")   # 이전 선택이 있어도 승인 전에는 세션 파일을 만들지 않는다
        os.mkdir(saved)
        with open(os.path.join(saved, ".last"), "w") as fh:
            fh.write("model=config\neffort=config\n")
        env = dict(os.environ, FZ_PLUGIN_ROOT=ROOT, FZ_GPT_CHOICE_DIR=saved, CODEX_HOME=t, CLAUDE_CODE_SESSION_ID="rules-start-command")
        out = subprocess.run(["bash", "-c", cmds[0].replace("<시키는 문장>", "계획부터 PR까지 해줘")], capture_output=True, text=True, env=env, cwd=t).stdout
        if os.listdir(saved) != [".last"]:
            p.append(f"start command writes the choice folder before approval: {sorted(os.listdir(saved))}")
    for what, pat in (("label", r"-> .*full-cycle"), ("chain row", r"\| 체인 \| fz-plan → fz-code"), ("gpt choice rc", r"^get rc=(0|3|4|5|11)$"),
                      ("trigger matrix", r"^## Trigger Matrix"), ("approval format", r"^## AskUserQuestion 선택지")):
        if not re.search(pat, out, re.M):
            p.append(f"start command output lacks the {what}")
case("start-command", p)

# compact-window
p = []
body = skill[skill.index("\n---\n", 4) + 5:]
for h in ("### 단계 실행", "### Gate 실패 처리", "### Essential Context 업데이트"):
    m = re.search(rf"^{re.escape(h)}.*?(?=^(?:#{{1,3}} |---$)|\Z)", body, re.M | re.S)
    if not m or m.end() > 5000:
        p.append(f"'{h.strip()}' ends at {m.end() if m else 'nowhere'} of the fz SKILL body (limit 5000)")
for g, least in (("0", 5), ("1", 5), ("3", 3), ("4", 5)):
    m = re.search(rf"^### Gate {g}:.*?(?=^#{{1,3}} |\Z)", body, re.M | re.S)
    n = len(re.findall(r"^- \[ \] ", m.group(0), re.M)) if m else 0
    if n < least:
        p.append(f"fz SKILL Gate {g} has {n} boxes < {least}")
case("compact-window", p)

# autonomous · commit-push-matrix
AD = os.path.join(ROOT, "scripts", "autonomy_decide.py")


def decide(*args):
    env = {k: v for k, v in os.environ.items() if k != "FZ_AUTONOMY"}
    return subprocess.run([sys.executable, AD, *args], capture_output=True, text=True, env=env).returncode


p = []
for args, want in [(("--action", "pipeline", "--mode", "autonomous", "--in-scope", "--reversible"), 0),
                   (("--action", "pipeline", "--mode", "autonomous", "--in-scope"), 1),
                   (("--action", "pipeline", "--mode", "interactive", "--in-scope", "--reversible"), 1),
                   (("--action", "pipeline", "--mode", "autonomus", "--in-scope", "--reversible"), 1)]:
    rc = decide(*args)
    if rc != want:
        p.append(f"{' '.join(args)} -> {rc} != {want}")
case("autonomous", p)
p = []
for mode in ("interactive", "autonomous"):
    for action in ("commit", "push"):
        rc = decide("--action", action, "--mode", mode, "--in-scope", "--reversible")
        if rc != 3:
            p.append(f"{mode} {action} -> {rc} != 3 (BLOCK)")
case("commit-push-matrix", p)

# team-skill
p = []
for rel in ("skills/fz-commit/SKILL.md", "skills/fz-pr/SKILL.md"):
    t = rd(rel)
    if "`## Git Workflow`" in t:
        p.append(f"{rel} still keys on the `## Git Workflow` heading")
    if "governance.md` § 팀 스킬 위임" not in t:
        p.append(f"{rel} does not point to governance § 팀 스킬 위임")
if re.search(r"^`/sc:sc-git` 스킬을 사용하여 커밋을 실행", rd("skills/fz-commit/SKILL.md"), re.M):
    p.append("fz-commit keeps an unconditional /sc:sc-git commit route")
if not re.search(r"^## 팀 스킬 위임", gov, re.M):
    p.append("governance has no § 팀 스킬 위임")
case("team-skill", p)

# single-source
p = []
NORM = re.compile(r"범위 내 \+ 가역|autonomous` 면 \*범위 내 가역\*")
holders = sorted(os.path.relpath(f, ROOT) for f in glob.glob(os.path.join(ROOT, "skills", "**", "*.md"), recursive=True)
                 + glob.glob(os.path.join(ROOT, "modules", "**", "*.md"), recursive=True)
                 if NORM.search(open(f, encoding="utf-8", errors="replace").read()))
if holders != ["modules/governance.md"]:
    p.append(f"autonomy exception stated in {holders} (want only modules/governance.md)")
for rel in ("skills/fz/SKILL.md", "modules/lead-action-default.md"):
    if "governance.md` § 자율 모드" not in rd(rel):
        p.append(f"{rel} lacks the pointer to governance § 자율 모드")
case("single-source", p)

print(f"rules: {'PASS' if not fails else 'FAIL'}")
sys.exit(0 if not fails else 1)
PY
