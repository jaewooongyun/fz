#!/bin/bash
# gpt-cli: none — health-check 를 --block 으로만 부른다(GPT 점검에 닿지 않는다)
# 언어 팩이 없는 설치에서도 health-check 가 시작하고 팩 자체 시험이 통과한다. 팩은 선택이라 점검의 사전 조건이 아니다.
# 셀:
#   starts-without-packs    팩의 문서와 판정 모듈을 모두 뺀 사본에서 점검이 사전 조건을 지나 블록을 돌린다
#   selftest-without-packs  health-check 가 부르는 팩 자체 시험 셋이 그 사본에서 분모가 있는 통과를 낸다
#   removal-steps-are-enough  guides/skill-authoring.md § 13 의 빼는 절차만 밟으면 층 검사와 중립성 검사가 위반 0 이다
#   core-reader-is-needed   짝 — 팩을 읽는 코어 스크립트가 없으면 점검이 시작하지 않는다(exit 2)
# exit: 0 전건 통과 · 1 단언 실패 · 3 준비 실패
set -uo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TREE="$(cd "$HERE/../../../.." && pwd)"
TMP="$(mktemp -d "${TMPDIR:-/tmp}/fz-no-packs.XXXXXX")" || { echo "SETUP 임시 폴더 실패"; exit 3; }
trap 'rm -rf "$TMP"' EXIT
python3 - "$TREE" "$TMP/tree" <<'PY' || { echo "SETUP 사본 실패"; exit 3; }
import glob, os, shutil, sys
src, dst = sys.argv[1:]
shutil.copytree(src, dst, symlinks=True, ignore=shutil.ignore_patterns(".git", "__pycache__", "node_modules"))
gone = ["modules/domains/%s/" % os.path.basename(p.rstrip("/")) for p in glob.glob(dst + "/modules/domains/*/")]
for p in gone:
    shutil.rmtree(os.path.join(dst, p))
for f in ["modules/domains/README.md"] + ["tests/fixtures/docs/%s.tsv" % x for x in ("finding-contracts", "neutral-allow", "layer-allow")]:   # 절차가 적은 네 자리
    with open(os.path.join(dst, f), encoding="utf-8") as fh:
        rows = fh.readlines()
    with open(os.path.join(dst, f), "w", encoding="utf-8") as fh:
        fh.writelines(x for x in rows if not any(p in x for p in gone))
for p in glob.glob(dst + "/scripts/pack_*.py"):
    os.remove(p)
PY
mkdir -p "$TMP/work" || exit 3
export PYTHONDONTWRITEBYTECODE=1
fail=0
cell() { if [ "$2" = 0 ]; then echo "PASS  $1"; else echo "FAIL  $1 — $3"; fail=$((fail + 1)); fi; }

out="$(cd "$TMP/work" && FZ_WORK_DIR="$TMP/work" bash "$TMP/tree/scripts/health-check.sh" --block ledgers 2>&1)"
printf '%s\n' "$out" | grep -qF '✅ 게이트 원장 상태 | 0 |'; cell starts-without-packs $? "$(printf '%s' "$out" | tail -3 | tr '\n' '|')"

got=""
for s in lang_packs check_evidence_slots tool_roles; do
  grep -qE "(^|[ /])$s(\.py)?([ ;]|$)" "$TREE/scripts/health-check.sh" || got="$got $s 배선 없음"
  o="$(cd "$TMP/tree" && python3 "scripts/$s.py" --self-test 2>&1)"; c=$?
  { [ "$c" = 0 ] && printf '%s\n' "$o" | grep -qE '[0-9]+/[0-9]+ passed'; } || got="$got $s rc=$c $(printf '%s' "$o" | tail -1 | cut -c1-160)"
done
[ -z "$got" ]; cell selftest-without-packs $? "$got"

got=""
for s in "lint_contracts.py --only N18" check_core_neutral.py; do
  # shellcheck disable=SC2086
  o="$(cd "$TMP/tree" && python3 scripts/$s 2>&1)"; c=$?
  [ "$c" = 0 ] || got="$got $s rc=$c $(printf '%s' "$o" | tail -3 | tr '\n' '|' | cut -c1-300)"
done
for t in 'finding-contracts.tsv' 'neutral-allow.tsv' 'layer-allow.tsv'; do
  grep -F '뺄 때는' "$TREE/guides/skill-authoring.md" | grep -qF "$t" || got="$got 절차에 $t 가 없다"
done
[ -z "$got" ]; cell removal-steps-are-enough $? "$got"

rm "$TMP/tree/scripts/lang_packs.py"
out="$(cd "$TMP/work" && bash "$TMP/tree/scripts/health-check.sh" --block ledgers 2>&1)"; c=$?
{ [ "$c" = 2 ] && printf '%s\n' "$out" | grep -qF 'scripts/lang_packs.py'; }; cell core-reader-is-needed $? "rc=$c $(printf '%s' "$out" | tail -1)"

echo "$fail 건 실패"
[ "$fail" -eq 0 ] || exit 1
echo "NO_PACKS_OK"
