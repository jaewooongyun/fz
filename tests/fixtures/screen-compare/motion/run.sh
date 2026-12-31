#!/bin/bash
# modes: default caller=health
# @content-inputs: skills/fz-screen-compare/scripts/*
# 움직임 GIF 의 회귀. 장면은 시험 때 그려서 쓴다
# exit: 0 전건 통과 · 1 실패한 사례 있음 · 2 못 돌린 사례 있음 · 그 밖은 준비 실패
R="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../../.." && pwd)" || exit 3
exec python3 -B "$R/skills/fz-screen-compare/scripts/test_motion.py"
