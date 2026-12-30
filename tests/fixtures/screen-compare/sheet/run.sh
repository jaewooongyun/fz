#!/bin/bash
# modes: default caller=health
# @content-inputs: skills/fz-screen-compare/scripts/*
# 비교 그림의 회귀. 화면은 시험 때 그려서 쓰고 그림 파일은 저장소에 두지 않는다
# exit: 0 전건 통과 · 1 실패한 사례 있음 · 2 못 돌린 사례 있음 · 그 밖은 준비 실패
R="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../../.." && pwd)" || exit 3
exec python3 -B "$R/skills/fz-screen-compare/scripts/test_sheet.py"
