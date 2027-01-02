#!/bin/bash
# 제약 부하 상한 판정 (F-139) — floor 를 잰 뒤 6주 만에 +19~89% 자랐는데 측정만 하는 도구라 아무 게이트도 울리지 않았다.
#
# measure_constraint_load.py --ceiling 이 스킬 floor · 스킬 본문(SKILL.md 전문) · agents 본문 · 워크플로 직접 프롬프트를 동결값과 대조한다.
# 트리 사본에서 지금 값을 동결하고, 범위마다 하나씩 부풀려 그 범위가 FAIL 하는지 본다.
# 셀:
#   f139-load-within-ceiling-ok     바꾸지 않은 사본 → exit 0 (짝 — 늘 FAIL 하면 아래 셀이 헛돈다)
#   f139-load-over-ceiling-fails    스킬이 무조건 읽는 모듈을 20% 부풀림 → exit 1 · FAIL skills_floor/<스킬>
#   f139-agents-scope-measured      agents/<첫 파일>.md 를 20% 부풀림 → FAIL agents/<이름>
#   f139-workflow-prompt-measured   workflows/<첫 파일>.js 에 긴 문자열 리터럴 → FAIL workflows/<이름>
#   f139-new-agent-unfrozen-fails   동결값에 없는 agent 파일 → FAIL '동결값에 없는 항목'
#   f139-skill-body-measured        skills/<첫 스킬>/SKILL.md 에 본문 20% 넘는 한 줄 → FAIL skills_body/<스킬>
#   f139-new-skill-body-unfrozen-fails  동결값에 없는 스킬 → FAIL skills_body/<이름> '동결값에 없는 항목'
#   f139-real-tree-within-ceiling   실제 트리 × tests/fixtures/constraint-ceiling.json → exit 0
#   f1451-*                         커밋 훅(.githooks/pre-commit)이 담긴 내용으로 상한을 잰다 — 넘으면 막고, 작업 트리만 넘으면 지나간다
# exit: 0 전건 통과 · 1 단언 실패 · 3 준비 실패
set -uo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TREE="$(cd "$HERE/../../../.." && pwd)"
MCL="$TREE/scripts/measure_constraint_load.py"
CEIL="$TREE/tests/fixtures/constraint-ceiling.json"
[ -f "$MCL" ] && [ -f "$CEIL" ] || { echo "SETUP 측정기 또는 동결 파일 없음"; exit 3; }
command -v python3 >/dev/null 2>&1 || { echo "SETUP python3 부재"; exit 3; }

TMP="$(mktemp -d "${TMPDIR:-/tmp}/fz-ceiling.XXXXXX")" || { echo "SETUP 임시 폴더 실패"; exit 3; }
trap 'rm -rf "$TMP"' EXIT

fail=0
ok() { echo "PASS  $1"; }
no() { echo "FAIL  $1"; fail=$((fail + 1)); }

mk() {   # $1=사본 폴더 — 측정에 쓰는 폴더만 복사하고 지금 값으로 동결한다
  mkdir -p "$1/scripts" || return 1
  for d in skills modules guides agents workflows; do cp -R "$TREE/$d" "$1/$d" || return 1; done
  cp "$MCL" "$(dirname "$MCL")/operating_docs.py" "$1/scripts/" && python3 "$1/scripts/measure_constraint_load.py" --freeze "$1/ceil.json" >/dev/null
}
check() { python3 "$1/scripts/measure_constraint_load.py" --ceiling "$1/ceil.json" 2>&1; }

mk "$TMP/a" || { echo "SETUP 사본 준비 실패"; exit 3; }
out="$(check "$TMP/a")"; rc=$?
[ "$rc" -eq 0 ] && ok "f139-load-within-ceiling-ok" || no "f139-load-within-ceiling-ok — exit $rc · $(printf '%s' "$out" | tail -1)"

# 스킬 floor — 무조건 로드 참조가 있는 첫 스킬의 그 모듈을 floor 의 20% 만큼 부풀린다
SK="$(python3 - "$TMP/a" <<'PY'
import json, subprocess, sys
root = sys.argv[1]
d = json.loads(subprocess.run([sys.executable, f"{root}/scripts/measure_constraint_load.py", "--json"], capture_output=True, text=True).stdout)
for name, s in sorted(d["skills"].items()):
    refs = [r for r, m in s["refs_detail"].items() if m["bucket"] == "load" and not m["conditional"] and r in d["docs"]]
    if s["uncond_tokens"] and refs:
        with open(f"{root}/{refs[0]}", "a", encoding="utf-8") as fh:
            fh.write("\n" + "가" * (s["uncond_tokens"] * 4 // 5) + "\n")
        print(name)
        break
PY
)"
out="$(check "$TMP/a")"; rc=$?
if [ -n "$SK" ] && [ "$rc" -eq 1 ] && printf '%s\n' "$out" | grep -q "^FAIL skills_floor/$SK:"; then ok "f139-load-over-ceiling-fails"
else no "f139-load-over-ceiling-fails — 스킬 '${SK}' · exit $rc · $(printf '%s' "$out" | tail -1)"; fi

mk "$TMP/b" || { echo "SETUP 사본 준비 실패"; exit 3; }
AG="$(ls "$TMP/b/agents" | head -1)"; AG="${AG%.md}"
python3 -c 'import sys; p=sys.argv[1]; t=open(p,encoding="utf-8").read(); open(p,"a",encoding="utf-8").write("\n"+"x"*(len(t)//5+40)+"\n")' "$TMP/b/agents/$AG.md"
out="$(check "$TMP/b")"; rc=$?
if [ "$rc" -eq 1 ] && printf '%s\n' "$out" | grep -q "^FAIL agents/$AG:"; then ok "f139-agents-scope-measured"
else no "f139-agents-scope-measured — '$AG' · exit $rc · $(printf '%s' "$out" | tail -1)"; fi

mk "$TMP/c" || { echo "SETUP 사본 준비 실패"; exit 3; }
WF="$(ls "$TMP/c/workflows" | head -1)"; WF="${WF%.js}"
python3 -c 'import sys; p=sys.argv[1]; t=open(p,encoding="utf-8").read(); open(p,"a",encoding="utf-8").write("\nconst EXTRA = `"+"y"*(len(t)//3)+"`\n")' "$TMP/c/workflows/$WF.js"
out="$(check "$TMP/c")"; rc=$?
if [ "$rc" -eq 1 ] && printf '%s\n' "$out" | grep -q "^FAIL workflows/$WF:"; then ok "f139-workflow-prompt-measured"
else no "f139-workflow-prompt-measured — '$WF' · exit $rc · $(printf '%s' "$out" | tail -1)"; fi

printf '# new agent\n' > "$TMP/c/agents/zz-new-agent.md"
out="$(check "$TMP/c")"; rc=$?
if [ "$rc" -eq 1 ] && printf '%s\n' "$out" | grep -q '^FAIL agents/zz-new-agent: 동결값에 없는 항목'; then ok "f139-new-agent-unfrozen-fails"
else no "f139-new-agent-unfrozen-fails — exit $rc · $(printf '%s' "$out" | tail -1)"; fi

# 스킬 본문 — 줄 수 게이트(SKILL 500줄)는 긴 한 줄로 우회된다. 첫 SKILL.md 에 본문 20% 넘는 한 줄을 붙인다
mk "$TMP/d" || { echo "SETUP 사본 준비 실패"; exit 3; }
SB="$(ls "$TMP/d/skills" | head -1)"
python3 -c 'import sys; p=sys.argv[1]; t=open(p,encoding="utf-8").read(); open(p,"a",encoding="utf-8").write("\n"+"z"*(len(t)//5+40)+"\n")' "$TMP/d/skills/$SB/SKILL.md"
out="$(check "$TMP/d")"; rc=$?
if [ "$rc" -eq 1 ] && printf '%s\n' "$out" | grep -q "^FAIL skills_body/$SB:"; then ok "f139-skill-body-measured"
else no "f139-skill-body-measured — '$SB' · exit $rc · $(printf '%s' "$out" | tail -1)"; fi

mkdir -p "$TMP/d/skills/zz-new-skill" && printf '# new skill\n' > "$TMP/d/skills/zz-new-skill/SKILL.md"
out="$(check "$TMP/d")"; rc=$?
if [ "$rc" -eq 1 ] && printf '%s\n' "$out" | grep -q '^FAIL skills_body/zz-new-skill: 동결값에 없는 항목'; then ok "f139-new-skill-body-unfrozen-fails"
else no "f139-new-skill-body-unfrozen-fails — exit $rc · $(printf '%s' "$out" | tail -1)"; fi

out="$(python3 "$MCL" --ceiling "$CEIL" 2>&1)"; rc=$?
[ "$rc" -eq 0 ] && ok "f139-real-tree-within-ceiling" || no "f139-real-tree-within-ceiling — exit $rc · $(printf '%s\n' "$out" | grep '^FAIL' | head -3 | tr '\n' '|')"

# ── 커밋 훅 — 담긴 내용만 잰다. 사본을 저장소로 만들어 트리의 훅을 그 저장소에서 부른다(바깥 git 설정은 끊는다) ──
unset GIT_DIR GIT_WORK_TREE GIT_INDEX_FILE GIT_PREFIX GIT_CONFIG_PARAMETERS GIT_CONFIG_COUNT FZ_NEUTRALIZE_RULES
export GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_NOSYSTEM=1 PYTHONDONTWRITEBYTECODE=1
H="$TMP/h"; C=tests/fixtures/constraint-ceiling.json; B="skills/$SB/SKILL.md"
mk "$H" && mkdir -p "$H/tests/fixtures" && mv "$H/ceil.json" "$H/$C" && printf 'x\n' > "$H/note.md" && git init -q "$H" \
  && git -C "$H" config user.name f && git -C "$H" config user.email 0+f@users.noreply.github.com && git -C "$H" add -A \
  && git -C "$H" commit -qm base || { echo "SETUP 훅 저장소 실패"; exit 3; }
big() { python3 -c 'import sys; p=sys.argv[1]; t=open(p,encoding="utf-8").read(); open(p,"a",encoding="utf-8").write("\n"+"z"*(len(t)//5+40)+"\n")' "$H/$B"; }
back() { git -C "$H" reset -q --hard HEAD; }
mkdir "$TMP/tt" || exit 3
hk() { out="$(cd "$H" && TMPDIR="$TMP/tt" bash "$TREE/.githooks/pre-commit" 2>&1)"; rc=$?; }
cm() { out="$(git -C "$H" -c core.hooksPath="$TREE/.githooks" commit -qm x -- "$1" 2>&1)"; rc=$?; }
has() { printf '%s\n' "$out" | grep -q -- "$1"; }
cell() { if [ -z "$2" ]; then ok "$1"; else no "$1 — $2 · $(printf '%s' "$out" | tail -2 | tr '\n' ' ')"; fi; }

big; git -C "$H" add -A; hk; why=""
{ [ "$rc" -eq 1 ] && has "^FAIL skills_body/$SB:" && has "크기 상한을 넘는다"; } || why="담긴 본문이 넘는데 exit $rc"
[ -z "$(ls -A "$TMP/tt")" ] || why="$why 임시 폴더가 남았다"
cell f1451-staged-over-blocked "$why"
back; printf 'y\n' >> "$H/$B"; git -C "$H" add -A; big; hk; why=""
{ [ "$rc" -eq 0 ] && ! has "상한"; } || why="작업 트리만 넘는데 exit $rc"
cell f1451-worktree-over-passes "$why"
# 재지 않았는지는 측정기를 깨서 본다 — 깨진 채로도 지나가면 부르지 않은 것이다
back; printf 'raise SystemExit(9)\n' > "$H/scripts/measure_constraint_load.py"; git -C "$H" add -A; git -C "$H" commit -qm broken
printf 'y\n' >> "$H/note.md"; git -C "$H" add -A; hk; why=""
[ "$rc" -eq 0 ] || why="다른 파일만 담겼는데 exit $rc"
printf 'y\n' >> "$H/$B"; git -C "$H" add -A; hk
{ [ "$rc" -eq 1 ] && has "재지 못했다"; } || why="$why 측정기가 깨졌는데 exit $rc"
cell f1451-other-paths-not-measured "$why"
back; git -C "$H" reset -q --hard HEAD~1; git -C "$H" rm -q "$C"; hk; why=""
{ [ "$rc" -eq 1 ] && has "재지 못했다"; } || why="계약을 지우는 커밋인데 exit $rc"
cell f1451-removed-contract-blocked "$why"
git -C "$H" commit -qm gone; big; git -C "$H" add -A; hk; why=""
{ [ "$rc" -eq 0 ] && ! has "상한"; } || why="계약이 없는 저장소인데 exit $rc"
cell f1451-no-contract-not-measured "$why"
# 경로를 대고 일부만 커밋하면 git 이 다른 인덱스로 훅을 부른다 — 그 커밋에 담길 것만 잰다
git -C "$H" reset -q --hard HEAD~1; big; git -C "$H" add -A; printf 'y\n' >> "$H/modules/governance.md"; cm modules/governance.md; why=""
[ "$rc" -eq 0 ] || why="담기지 않을 본문 때문에 exit $rc"
git -C "$H" reset -q; cm "$B"
{ [ "$rc" -eq 1 ] && has "^FAIL skills_body/$SB:"; } || why="$why 경로로 담은 본문이 넘는데 exit $rc"
cell f1451-partial-commit-index "$why"
# 작업 트리에 펴지 않은 파일(sparse checkout)도 인덱스에는 있다 — 그 깃발을 모르는 git 은 처음부터 모두 편다
back; big; git -C "$H" add -A; git -C "$H" update-index --skip-worktree scripts/measure_constraint_load.py "$C"; rm "$H/scripts/measure_constraint_load.py" "$H/$C"; hk; why=""
{ [ "$rc" -eq 1 ] && has "^FAIL skills_body/$SB:" && ! has "재지 못했다"; } || why="펴지 않은 측정기를 인덱스에서 찾지 못했다 exit $rc"
git -C "$H" update-index --no-skip-worktree scripts/measure_constraint_load.py "$C"
mkdir "$TMP/oldgit" && printf '#!/bin/bash\ncase " $* " in *" checkout-index -h "*|*" --ignore-skip-worktree-bits "*) echo "usage: git checkout-index" >&2; exit 129 ;; esac\nexec %s "$@"\n' "$(command -v git)" > "$TMP/oldgit/git" && chmod +x "$TMP/oldgit/git" || exit 3
PATH="$TMP/oldgit:$PATH" hk
{ [ "$rc" -eq 1 ] && has "^FAIL skills_body/$SB:"; } || why="$why 그 깃발을 모르는 git 에서 재지 못했다 exit $rc"
# 깃발을 아는 git 이 펴다가 실패하면 좁게 편 사본으로 재지 않는다 — 넘지 않는 본문도 막는다
back; printf '\n' >> "$H/$B"; git -C "$H" add -A; mkdir "$TMP/badgit" && sed 's/ checkout-index -h "\*|/ no-such-command "*|/' "$TMP/oldgit/git" > "$TMP/badgit/git" && chmod +x "$TMP/badgit/git" || exit 3
PATH="$TMP/badgit:$PATH" hk
[ "$rc" -ne 0 ] || why="$why 펴다가 실패했는데 지나갔다"
cell f1451-skip-worktree-measured "$why"

echo "$fail 건 실패"
[ "$fail" -eq 0 ] || exit 1
echo "CONSTRAINT_CEILING_OK"
