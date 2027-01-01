#!/bin/bash
# modes: default caller=health
# @slow: 격리 도구의 자체 시험에서 샌드박스가 필요 없는 셀을 전부 돈다
# iso-selftest — scripts/gpt_iso.py 자체 시험 중 샌드박스가 필요 없는 셀 전부(--only portable — 실제 GPT CLI · 망 없이 돈다)를 health-check 에서 돌린다.
#   샌드박스 셀(실제 CLI 의 sandbox 하위 명령)은 원장 S1 게이트 · 마감 출하 검사가 돈다. record 셀은 래퍼를 공용 shim 도우미(../_shim/shim_env.sh)로 돌린다
# exit: 0 SELFTEST_OK · 1 셀 FAIL · 2 UNRUN · 3 준비 실패
# usage: run.sh [--tree <플러그인 트리>]
set -u
TREE="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../../.." && pwd)" || { echo "SETUP 트리 해석 실패"; exit 3; }
while [ $# -gt 0 ]; do
  case "$1" in
    --tree) [ $# -ge 2 ] || { echo "SETUP --tree 에 경로가 없다"; exit 3; }; TREE="$(cd "$2" 2>/dev/null && pwd)" || { echo "SETUP --tree 가 폴더가 아니다"; exit 3; }; shift 2 ;;
    *) echo "SETUP 알 수 없는 인자 — usage: run.sh [--tree <플러그인 트리>]"; exit 3 ;;
  esac
done
[ -f "$TREE/scripts/gpt_iso.py" ] || { echo "SETUP 대상 트리에 scripts/gpt_iso.py 가 없다"; exit 3; }
python3 "$TREE/scripts/gpt_iso.py" --self-test --only portable; rc=$?
[ "$rc" -eq 0 ] && echo "ISO_SELFTEST_PORTABLE_OK"
exit "$rc"
