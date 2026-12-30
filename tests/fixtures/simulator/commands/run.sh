#!/bin/bash
# modes: default caller=health
# @content-inputs: skills/fz-simulator/scripts/* scripts/project_file.py
# 시뮬 조작 명령의 회귀. 진짜 시뮬 없이 화면 이름표를 가진 가짜로 돈다 — 본체는 스킬 폴더의 test_sim.py
# exit: 0 전건 통과 · 1 실패한 사례 있음 · 2 못 돌린 사례 있음 · 그 밖은 준비 실패
R="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../../.." && pwd)" || exit 3
exec python3 -B "$R/skills/fz-simulator/scripts/test_sim.py" commands
