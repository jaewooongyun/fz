#!/bin/bash
# Tier 선택 회귀 — `modules/peer-review-tiers.md` § Tier 선택의 bash 블록을 뽑아 **그대로** 실행한다.
#   기본은 1 이고 크기로 올리지 않는다(2026-12-24). --tier N 이 먼저 · --deep = 3 · 부딪치면 2 · 잘못된 값은 tier.txt 를 쓰지 않는다
# usage: run.sh [--tree <플러그인 트리>] · exit 0 통과 / 1 불일치 / 2 실행 오류
set -uo pipefail
TREE="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../../.." && pwd)"
[ "${1:-}" = --tree ] && { TREE="$(cd "${2:?}" && pwd)" || exit 2; }
DOC="$TREE/modules/peer-review-tiers.md"
BLOCK=$(awk '/^## Tier 선택/{h=1;next} h&&/^```bash/{s=1;next} s&&/^```$/{exit} s' "$DOC") || exit 2
[ -n "$BLOCK" ] || { echo "Tier 선택 bash 블록이 없다: $DOC" >&2; exit 2; }
TMP="$(mktemp -d)" || exit 2; trap 'rm -rf "${TMP:?}"' EXIT
FAIL=0
cell() {  # $1 이름 $2 TIER_OPT $3 OPTS $4 기대 tier.txt 첫 줄(없음 = 파일이 없어야) $5 출력에 있을 글자
  local d="$TMP/$RANDOM$RANDOM" out got; mkdir -p "$d"
  out=$(env -u TIER TIER_OPT="$2" OPTS="$3" WORK_DIR="$d" bash -c "set -u; $BLOCK" 2>&1)
  got=$(head -1 "$d/tier.txt" 2>/dev/null || echo 없음)
  if [ "$got" = "$4" ] && printf '%s' "$out" | grep -qF -- "$5"; then echo "PASS  $1 → $got"
  else echo "FAIL  $1 — 기대 $4 · 실측 $got · 출력 $out"; FAIL=1; fi
}
cell "인자 없음"          ""  ""          1    "기본"
cell "--tier 0"           0   ""          0    "--tier"
cell "--tier 2"           2   ""          2    "--tier"
cell "--deep"             ""  "--deep"    3    "--deep"
cell "--tier 2 --deep"    2   "--deep"    3    "--deep"
cell "--tier 1 --deep"    1   "--deep"    2    "부딪친다"
cell "--explain 만"       ""  "--explain" 1    "기본"
cell "--tier 9"           9   ""          없음 "0~3"
# 음성 대조 — 크기로 고르던 옛 입력이 블록에 돌아오면 안 된다
if printf '%s' "$BLOCK" | grep -qE 'AskUserQuestion|numstat|additions|mode_gate'; then echo "FAIL  블록이 크기를 재거나 묻는다"; FAIL=1; else echo "PASS  크기 측정 · 질문 없음"; fi
exit "$FAIL"
