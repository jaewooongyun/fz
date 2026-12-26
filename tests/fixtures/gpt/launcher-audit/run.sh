#!/bin/bash
# @content-inputs: gpt-skills/* agents/* templates/*
#   ↑ F-1059 — 기본 프롬프트에 세 폴더의 본문이 실린다. Step 경계 --step 이 이 글롭에 맞는 변경에 이 러너를 고른다(scripts/health_select.py)
# launcher-audit 러너 — 런처 감사 기록 · 런처 정책의 resolver 이관(R-06 · SC-2) · 독립 kind 명시 입력(D6). 가짜 CLI 로만 돈다(실 CLI · 네트워크 없음).
# 셀 정의와 판정은 같은 폴더 cells.py(kinds-resolve 의 캡처 장치를 재사용 — 기본 프롬프트를 게이트 argv golden 과 같은 정규화로 대조한다).
# exit: 0 전건 통과 · 1 셀 FAIL · 3 준비 실패
set -u
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)" || { echo "SETUP 러너 위치를 풀지 못했다"; exit 3; }
command -v python3 >/dev/null 2>&1 || { echo "SETUP python3 없음"; exit 3; }
# 공용 shim 도우미 — shim 사본(홈 밖) · 로컬 자동 로드 표 · 지시 파일(SHIM_* export). cells.py 가 쓰는 kinds-resolve capture.Env 가 그것을 읽어
#   정문 · 런처 · 래퍼의 CLI 호출(env -i)에 지시를 지시 파일로 넘기고 래퍼에 임시 CLI 홈을 준다
. "$HERE/../_shim/shim_env.sh" || { echo "SETUP 공용 shim 도우미를 읽지 못했다"; exit 3; }
ST="$(mktemp -d "${TMPDIR:-/tmp}/fz-launcher-audit-shim.XXXXXX")" || { echo "SETUP mktemp 실패"; exit 3; }
trap 'rm -rf "$ST"' EXIT
shim_env_setup "$ST" 2>&1 || { echo "SETUP 공용 shim 도우미 준비 실패"; exit 3; }
python3 "$HERE/cells.py"
