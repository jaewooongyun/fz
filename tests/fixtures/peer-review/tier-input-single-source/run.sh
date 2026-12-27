#!/bin/bash
# 깊이 선택 회귀 — `modules/peer-review-tiers.md` § 깊이 선택의 명령을 뽑아 옵션 자리만 채워 실행한다(bash · zsh 둘 다).
#   기본은 1 · `--deep` 이면 3 이다. 크기로 올리지 않는다(2026-12-24). `--explain` 뒤의 --deep 은 해설 깊이라 보지 않는다.
#   SKILL.md 의 예시 · 칸 이름도 문서에서 뽑아 실제 도구에 넣는다 — 마감 인자(F-1081) · Lead 입력 칸(F-1091) · effort 인자(F-1250) · 규칙 원천 한계(F-1259) · 검사 묶음(F-1381)
#   없어진 인자(--tier · --gpt)는 알림 한 줄을 내고 --tier 2 · 3 만 깊은 실행으로 읽는다
# usage: run.sh [--tree <플러그인 트리>] · exit 0 통과 / 1 불일치 / 2 실행 오류
set -uo pipefail
TREE="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../../.." && pwd)"
[ "${1:-}" = --tree ] && { TREE="$(cd "${2:?}" && pwd)" || exit 2; }
DOC="$TREE/modules/peer-review-tiers.md"
BLOCK=$(awk '/^## 깊이 선택/{h=1;next} h&&/^```bash/{s=1;next} s&&/^```$/{exit} s' "$DOC") || exit 2
CMD=$(printf '%s' "$BLOCK" | sed "s/--options='[^']*'/--options=\"\$OPTS\"/")   # 문서의 옵션 자리 → 시험 입력
case "$CMD" in *'--options="$OPTS"'*) ;; *) echo "깊이 선택 명령에 --options='…' 자리가 없다: $DOC" >&2; exit 2 ;; esac
export FZ_PLUGIN_ROOT="$TREE"
SHELLS=(bash); command -v zsh >/dev/null && SHELLS+=(zsh)
TMP="$(mktemp -d)" || exit 2; trap 'rm -rf "${TMP:?}"' EXIT
FAIL=0; N=0
reread() { python3 -c 'import sys; sys.path.insert(0, sys.argv[1]); from check_evidence_slots import tier_from_text; print(tier_from_text(open(sys.argv[2], encoding="utf-8").read()))' "$TREE/scripts" "$1"; }
cell() {  # $1 이름 $2 OPTS $3 기대 숫자 $4 없어진 인자 알림(y · n)
  local sh d out got note
  for sh in "${SHELLS[@]}"; do
    N=$((N+1)); d="$TMP/$N"; mkdir -p "$d"
    out=$(OPTS="$2" WORK_DIR="$d" "$sh" -c "set -u; $CMD" 2>&1)
    got=$(head -1 "$d/tier.txt" 2>/dev/null || echo 없음)
    note=n; case "$out" in *"없어졌다"*) note=y ;; esac
    if [ "$got" = "$3" ] && [ "$note" = "$4" ] && sed -n 2p "$d/tier.txt" 2>/dev/null | grep -q '^rationale: .' && [ "$(reread "$d/tier.txt")" = "$3" ]; then echo "PASS  $sh · $1 → $got"
    else echo "FAIL  $sh · $1 — 기대 $3 알림 $4 · 실측 $got 알림 $note · 출력 $out"; FAIL=1; fi
  done
}
cell "인자 없음"                      ""                              1 n
cell "--deep"                         "--deep"                        3 n
cell "--explain 만"                   "--explain"                     1 n
cell "--explain --deep = 해설 깊이"   "--explain --deep"              1 n
cell "--deep --explain --deep"        "--deep --explain --deep"       3 n
cell "--deep-dive 는 다른 낱말"       "--deep-dive"                   1 n
cell "줄바꿈으로 갈린 옵션"           $'--post\n--deep'               3 n
cell "--gpt-independent 는 알림 없음" "--gpt-independent"             1 n
cell "없어진 --no-gpt-independent"    "--no-gpt-independent"          1 y
cell "--tier 2"                       "--tier 2"                      3 y
cell "--tier=3"                       "--tier=3"                      3 y
cell "--tier 0"                       "--tier 0"                      1 y
cell "--tier 1 --deep"                "--tier 1 --deep"               3 y
cell "--tier 9"                       "--tier 9"                      1 y
cell "--gpt"                          "--gpt"                         1 y
cell "따옴표로 감싼 --deep"           '"--deep"'                      3 n
cell "따옴표로 감싼 숫자"             '--tier "3"'                    3 y
cell "붙여 쓴 --tier2"                "--tier2"                       3 y
cell "숫자 없는 --tier"               "--tier"                        1 y
cell "F-1250 effort 만 = 워커 effort"  "effort xhigh"                  1 n
cell "F-1250 effort + --deep"         "effort high --deep"            3 n
# SKILL.md 에서 뽑은 예시 · 칸 이름을 실제 도구에 넣는다 — 문서와 도구가 갈리면 여기서 걸린다
python3 - "$TREE" "$TMP" <<'PY' || FAIL=1
import json, os, pathlib, re, shlex, subprocess, sys
root, tmp = pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2])
sys.path.insert(0, str(root / "scripts"))
skill = (root / "skills/fz-peer-review/SKILL.md").read_text(encoding="utf-8")
bad = 0


def say(name, ok, detail=""):
    global bad
    bad += not ok
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else f" — {str(detail)[-400:]}"))


row = [ln for ln in skill.splitlines() if ln.startswith("|") and "effort <값>" in ln]
say("F-1250 플래그 표에 effort 행 — 깊이는 기본", len(row) == 1 and row[0].split("|")[2].strip() == "기본", row)
import run_metrics
m = re.search(r'stage_close\.py" peer --work-dir "\$\{WORK_DIR\}" -- ([^`]*)`', skill)
argv = shlex.split(m.group(1)) if m else []
try:
    got = run_metrics.build_parser().parse_args(["end", "--skill", "fz-peer-review", "--status", "completed", *argv]).gate_issues
except SystemExit as e:
    got = f"exit {e.code}"
say("F-1081 마감 예시를 그대로 복사하면 받는다(플래그 반복)", isinstance(got, dict) and len(got) >= 2, (argv, got))
# Lead 입력 — 문서가 적은 칸 이름만으로 쓴 두 파일이 병합기 · 계약 검사기를 통과한다
prem = re.search(r"`unverifiedPremises\[\{([^}]*)\}\]`", skill)
lens = re.search(r"보정한 값은 `(\w+)`, 에이전트가 매긴 값은 `(\w+)`", skill)
(tmp / "d.patch").write_text("diff --git a/a.swift b/a.swift\n--- a/a.swift\n+++ b/a.swift\n@@ -1 +1,2 @@\n let a = 1\n+let b = 2\n", encoding="utf-8")
(tmp / "lead.json").write_text(json.dumps({
    "issues": [{"id": "C1", "severity": "minor", "file": "a.swift", "line_range": "2", "discoveryAxis": "correctness", "title": "t", "evidence": "`let b = 2`"}],
    "unverifiedPremises": [{k.strip(): "글" for k in (prem.group(1) if prem else "").split(",")}] if prem else "문서에 꼴 없음"}, ensure_ascii=False), encoding="utf-8")
r = subprocess.run([sys.executable, str(root / "scripts/review_merge.py"), "--claude", str(tmp / "lead.json"), "--diff", str(tmp / "d.patch"),
                    "--gpt-unavailable", "시험", "--out", str(tmp / "merged.json")], capture_output=True, text=True)
final, raw = lens.groups() if lens else ("severity", "severity_raw")
import check_synthesized
own = raw not in check_synthesized.RAW + check_synthesized.FINAL   # 원본 · 최종 칸의 별칭이면 값이 다를 때 충돌로 거부된다
(tmp / "synthesized-issues.json").write_text(json.dumps({"issues": [{"id": "C1", final: "suggestion", raw: "major"}]}), encoding="utf-8")
q = subprocess.run([sys.executable, str(root / "scripts/check_synthesized.py"), str(tmp / "synthesized-issues.json")], capture_output=True, text=True)
kept = json.loads((tmp / "merged.json").read_text(encoding="utf-8")).get("unverifiedPremises") if r.returncode == 0 else None
say("F-1091 문서 꼴 그대로 쓴 Lead 입력이 병합기 · 계약 검사기를 통과한다", r.returncode == 0 and len(kept or []) == 1 and q.returncode == 0 and own,
    (raw, r.returncode, r.stderr[-200:], q.returncode, q.stdout[-200:]))
# 규칙 색인은 봇 설정 파일의 경로 지침을 원천으로 읽지 않는다(사용자 결정) — 문서의 한계 문장과 추출기 동작이 같다
proj = tmp / "proj"
proj.mkdir()
(proj / "CLAUDE.md").write_text("# 규칙\n\n- 색은 토큰만 쓴다\n", encoding="utf-8")
(proj / ".coderabbit.yaml").write_text('reviews:\n  path_instructions:\n    - path: "**"\n      instructions: "글자 크기 대응을 지킨다"\n', encoding="utf-8")
subprocess.run(["git", "init", "-q", str(proj)], check=True)
subprocess.run(["git", "-C", str(proj), "add", "-A"], check=True)
x = subprocess.run([sys.executable, str(root / "scripts/extract_project_rules.py"), "--project", str(proj)], capture_output=True, text=True)
limits = (root / "modules/project-rules.md").read_text(encoding="utf-8").split("## 7. 한계")[-1]
say("F-1259 규칙 색인은 .coderabbit.yaml 을 읽지 않고 § 7 이 그 결정과 근거 수치를 적는다",
    x.returncode == 0 and json.loads(x.stdout)["files"] == ["CLAUDE.md"] and "글자 크기" not in x.stdout
    and "`.coderabbit.yaml` 의 경로 지침은 규칙 입력에 넣지 않는다" in limits and "지적 5건" in limits, (x.returncode, x.stdout[-200:]))


# 검사 묶음 — 본문의 명령을 글자 그대로 돌린다. 하나라도 실패하면 전체가 실패하고, 실패한 검사의 이름과 rc 가 남는다
def bundle(names, file, text):
    """names 를 모두 부르는 백틱 구절 하나를, file 에 text 를 둔 작업 폴더에서 돌린다 → (rc, 출력 · 남은 파일)."""
    cmds = [c for c in re.findall(r"`([^`\n]+)`", skill) if all(n + ".py" in c for n in names)]
    if len(cmds) != 1:
        return None, f"{names[0]} 묶음이 하나가 아니다({len(cmds)})"
    work = tmp / "bundle" / str(len(list(tmp.glob("bundle/*"))))
    work.mkdir(parents=True)
    (work / file).write_text(text, encoding="utf-8")
    p = subprocess.run(["bash", "-c", cmds[0].replace("{tier.txt 숫자}", "1")], env={**os.environ, "WORK_DIR": str(work)}, capture_output=True, text=True)
    return p.returncode, p.stdout + p.stderr + " ".join(sorted(f.name for f in work.iterdir()))


got = []
votes = "| # | Votes |\n|---|---|\n| C1 | 2/2 |"   # 대조할 merged.json 이 없다
# 둘 다 실패(모르는 severity) · 앞만 실패 · 뒤만 실패(증상 칸 없음) · 둘 다 통과
for sev, extra, want in (("blocker", {}, (1, 1, 2)), ("suggestion", {"matrix": votes}, (1, 2, 0)), ("minor", {}, (1, 0, 1)), ("suggestion", {}, (0, 0, 0))):
    rc, out = bundle(("check_synthesized", "check_symptom_anchor"), "synthesized-issues.json", json.dumps({"issues": [{"id": "C1", "severity": sev}], **extra}))
    got.append((rc, out, rc == want[0] and all(f"{n} rc={k}\n" in out for n, k in zip(("check_synthesized", "check_symptom_anchor"), want[1:]))))
rc, out = bundle(("check_comment_worthy", "check_evidence_slots", "render_review"), "review.json", "")   # 앞에서 멈추고 렌더는 돌지 않는다
got.append((rc, out, rc == 2 and "멈춘 검사: check_comment_worthy rc=2\n" in out and "review-report.md" not in out))
say("bundle-failure-is-loud", all(g[2] for g in got), [g[:2] for g in got if not g[2]])
sys.exit(1 if bad else 0)
PY
# GPT 를 끄려던 사람에게는 끄는 법까지 말한다 — '없어졌다' 만으로는 GPT 가 도는 것을 막지 못한다
mkdir -p "$TMP/off"
if OPTS="--no-gpt-independent" WORK_DIR="$TMP/off" bash -c "$CMD" 2>&1 | grep -q 'gpt-choice.sh set --model off'; then echo "PASS  없어진 --no-gpt-independent 알림에 끄는 법이 있다"; else echo "FAIL  없어진 --no-gpt-independent 알림에 끄는 법이 없다"; FAIL=1; fi
# 옵션 줄을 빠뜨리거나 = 없이 띄워 주면 기본으로 떨어지지 않고 멈춘다 — tier.txt 를 쓰지 않는다
for form in "" "--options --deep"; do
  d="$TMP/bad${#form}"; mkdir -p "$d"
  if WORK_DIR="$d" bash -c "$(printf '%s' "$BLOCK" | sed "s/--options='[^']*'/$form/")" >/dev/null 2>&1 || [ -e "$d/tier.txt" ]; then echo "FAIL  [$form] 인데 진행했다"; FAIL=1; else echo "PASS  [$form] → 멈춤"; fi
done
# 문서 줄을 채우지 않고 그대로 돌려도 멈춘다 — 자리표시자를 '옵션 없음' 으로 읽어 기본으로 가지 않는다
for sh in "${SHELLS[@]}"; do
  d="$TMP/asis-$sh"; mkdir -p "$d"
  if WORK_DIR="$d" "$sh" -c "$BLOCK" >/dev/null 2>&1 || [ -e "$d/tier.txt" ]; then echo "FAIL  $sh · 자리표시자 그대로인데 진행했다"; FAIL=1; else echo "PASS  $sh · 자리표시자 그대로 → 멈춤"; fi
done
# 음성 대조 — 크기로 고르던 옛 입력이 블록에 돌아오면 안 된다
if printf '%s' "$BLOCK" | grep -qE 'AskUserQuestion|numstat|additions'; then echo "FAIL  블록이 크기를 재거나 묻는다"; FAIL=1; else echo "PASS  크기 측정 · 질문 없음"; fi
exit "$FAIL"
