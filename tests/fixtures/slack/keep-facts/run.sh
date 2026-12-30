#!/bin/bash
# modes: default caller=health
# @content-inputs: skills/fz-slack/scripts/*
# 글을 다듬기 앞뒤의 사실 견주기의 회귀
# exit: 0 전건 통과 · 1 실패한 사례 있음 · 2 못 돌린 사례 있음 · 그 밖은 준비 실패
R="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../../.." && pwd)" || exit 3
exec python3 -B "$R/skills/fz-slack/scripts/test_keep_facts.py"
