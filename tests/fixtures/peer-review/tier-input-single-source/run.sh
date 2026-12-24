#!/bin/bash
# 깊이 선택 회귀 — `modules/peer-review-tiers.md` § 깊이 선택의 명령을 뽑아 옵션 자리만 채워 실행한다(bash · zsh 둘 다).
#   기본은 1 · `--deep` 이면 3 이다. 크기로 올리지 않는다(2026-12-24). `--explain` 뒤의 --deep 은 해설 깊이라 보지 않는다.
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
