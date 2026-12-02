#!/bin/bash
# 피어 리뷰 CI 신호(F-766) — skills/fz-peer-review/scripts/ci_status.py 의 self-test 셀을 돈다.
# skills/ 아래 스크립트라 health-check 의 존재 목록 · self-test 묶음(scripts/ 만 푼다) 밖이다 — anchors-synthetic 러너와 같은 꼴로
# 대상 부재를 UNRUN 으로 잡는다. gather 배선 셀은 gather-pr-mode 러너(`--cells ci`)가 본다.
# exit: 0 전건 통과 / 1 셀 실패 / 2 실행 오류(`UNRUN:` 줄 — 대상 부재 · 예상 밖 종료 코드)
set -uo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$HERE/../../../.."
CS="$ROOT/skills/fz-peer-review/scripts/ci_status.py"
[ -f "$CS" ] || { echo "UNRUN: ci_status.py 없음"; exit 2; }
out="$(cd "${TMPDIR:-/tmp}" && python3 "$CS" --self-test 2>&1)"; rc=$?
printf '%s\n' "$out"
case $rc in
  0) echo "ci-status: PASS"; exit 0 ;;
  1) echo "ci-status: FAIL"; exit 1 ;;
  *) echo "UNRUN: ci_status.py --self-test exit $rc"; exit 2 ;;
esac
