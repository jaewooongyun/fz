#!/bin/bash
# 리뷰 뒤 head 변경 대조(F-798 · base 이동 F-1262) — skills/fz-peer-review/scripts/retarget_review.py 의 self-test 셀을 돈다.
# skills/ 아래 스크립트라 health-check 의 self-test 묶음(scripts/ 만 푼다) 밖이다 — ci-status 러너와 같은 꼴로 대상 부재를 UNRUN 으로 잡는다.
# exit: 0 전건 통과 / 1 셀 실패 / 2 실행 오류(`UNRUN:` 줄 — 대상 부재 · 예상 밖 종료 코드)
set -uo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$HERE/../../../.."
RT="$ROOT/skills/fz-peer-review/scripts/retarget_review.py"
[ -f "$RT" ] || { echo "UNRUN: retarget_review.py 없음"; exit 2; }
out="$(cd "${TMPDIR:-/tmp}" && python3 "$RT" --self-test 2>&1)"; rc=$?
printf '%s\n' "$out"
case $rc in
  0) echo "retarget-review: PASS"; exit 0 ;;
  1) echo "retarget-review: FAIL"; exit 1 ;;
  *) echo "UNRUN: retarget_review.py --self-test exit $rc"; exit 2 ;;
esac
