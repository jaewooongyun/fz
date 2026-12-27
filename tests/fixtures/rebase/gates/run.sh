#!/bin/bash
# modes: default caller=health
# @content-inputs: skills/fz-rebase/*
# 리베이스 게이트(verify-rebase.sh)와 fz-rebase SKILL.md 정적 계약의 회귀 — 시험 본체는 스킬 폴더의 test-gates.sh 다(스킬만 따로 나가도 함께 간다).
#   본체는 git 을 임시 폴더 안에서만 부르고 신원과 훅을 시험용으로 고정한다.
# exit: 0 전건 통과 · 1 실패한 셀 있음 · 그 밖은 준비 실패
R="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../../.." && pwd)" || exit 3
exec bash "$R/skills/fz-rebase/scripts/test-gates.sh"
