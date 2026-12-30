#!/bin/bash
# modes: default caller=health
# @content-inputs: scripts/design_store.py
# 시안 보관함의 회귀. 망을 부르지 않는 것도 본다
# exit: 0 전건 통과 · 1 실패한 사례 있음 · 2 못 돌린 사례 있음 · 그 밖은 준비 실패
R="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../../.." && pwd)" || exit 3
exec python3 -B "$R/tests/fixtures/design-store/finding/test_store.py"
