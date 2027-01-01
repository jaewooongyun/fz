#!/bin/bash
# @content-inputs: gpt-skills/* agents/* templates/*
#   ↑ F-1059 — 기본 프롬프트에 세 폴더의 본문이 실린다. Step 경계 --step 이 이 글롭에 맞는 변경에 이 러너를 고른다(scripts/health_select.py)
# @slow: GPT 호출 종류마다 정문에서 가짜 CLI 까지 실제로 한 번씩 돌려 받은 인자를 견준다
# kinds-resolve — GPT 호출 kind 18개를 정문(scripts/gpt-call.sh)으로 가짜 CLI(../_shim/codex)에 돌려, 래퍼 · 런처가 받은 argv 와
#   CLI 가 받은 argv 가 golden/(bf318a7 의 손조립 레시피를 같은 방식으로 포착한 S0 기준선)과 바이트 단위로 같은지 본다.
#   golden 갱신 출처(F-047): d565033 = 17개 cli_argv 4원소(같은 판 구현 50a3d1f 의 출력) · f574857 = 독립 리뷰 본문 1개(카탈로그 두 행 갱신) · 03a8d9f 뒤 재포착 = 7개(점검 카탈로그 행 추가 — 프롬프트 마지막 원소에 + 줄만 · argv 다른 원소 · 다른 키 변화 0) — 손 판정 아님
#   0.67.1 S4(격리 계약 이관) 뒤 19개 전부 재포착 — 바뀐 것은 격리 복사 경로(-C <ISO>/w · -o <ISO>/io/out · --output-schema <ISO>/io/schema.json · 주입 마커 <ISO>/gpt-home/skills/…) · 세션 고정 -c default_permissions="fz-iso"(옛 sandbox_mode · disk-full-read-access 자리 · 독립 kind 는 환경 거름 -c 쌍도 새로) · 독립 kind 프롬프트의 입력/저장소 폴더 문구뿐 — 손 판정 아님
#   0.67.2 재포착 = 11개(역할 문서 셋의 본문 수정 — 프롬프트 마지막 원소만 · argv 다른 원소 · 다른 키 변화 0)
#   0.69.0 재포착 = 1개(fz-reviewer 머리 두 문단을 한 문장으로 — 프롬프트 마지막 원소만 · argv 다른 원소 · 다른 키 변화 0)
#   0.70.0 재포착 = 1개(리뷰 점검 카탈로그에 세 행 추가 — 프롬프트 마지막 원소에 + 줄만 · argv 다른 원소 · 다른 키 변화 0)
#   0.72.2 재포착 = 13개(역할 스킬 여섯의 팩 로더 한 줄 — 팩 이름 대신 첫머리 조건으로 고른다 · 프롬프트 마지막 원소의 그 줄만 · argv 다른 원소 · 다른 키 변화 0)
#   0.69.0 에서 없어진 kind peer-challenger 의 golden 1개를 걷었다(19 → 18) — 나머지 18개는 바이트 그대로
#   이어서 동작 셀(capture.py cells): 정책 플래그 거부 · 사용법 10 / 레지스트리 11 · 걷은 kind 10(대신 쓸 kind 안내) · R1-R4 선택 상태 · exit 10~17 통과 ·
#   같은 --out 동시 · 잠금 소유자만 정리 · --session-file 보존 · TERM/INT · verify-cross 환경 · Tier 1 cwd · 판별력.
# ⛔ 실제 GPT CLI · 사용자 홈을 건드리지 않는다 — PATH 앞에 shim, HOME 은 임시 폴더, 플러그인 루트는 진입 argv 를 적는 대역 루트다.
set -u
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# ⛔ mktemp 결과를 따로 받는다 — `cd "$(mktemp -d)"` 는 mktemp 가 실패해도 `cd ""` 가 성공해(bash 3.2) 현재 폴더를 지운다
T0="$(mktemp -d)" || { echo "mktemp 실패" >&2; exit 2; }; T="$(cd "$T0" && pwd -P)"; trap 'rm -rf "$T"' EXIT
# 공용 shim 도우미(홈 밖 shim 사본 · 합성 CLI 홈 · 로컬 자동 로드 표) — capture.py 가 SHIM_BIN · SHIM_ENV_HELPER · SHIM_ENV_FILE 로 도우미 모드를
#   쓴다. 저장소 안 shim 은 래퍼 cli-probe 가 닫는다(저장소가 홈 아래 · F-1240)
. "$HERE/../_shim/shim_env.sh" || { echo "UNRUN  공용 shim 도우미를 읽지 못했다"; exit 2; }
shim_env_setup "$T/shim" || { echo "UNRUN  공용 shim 도우미 준비 실패"; exit 2; }

fail=0
n="$(find "$HERE/golden" -name '*.json' | wc -l | tr -d ' ')"
[ "$n" = 18 ] && echo "PASS  golden kind 18" || { echo "FAIL  golden kind $n (18 기대)"; fail=1; }
if python3 "$HERE/capture.py" golden "$T/golden" > "$T/capture.log" 2>&1; then
  if diff -r "$HERE/golden" "$T/golden" > "$T/diff.txt"; then echo "PASS  정문 경유 argv == S0 golden (18 kind)"
  else echo "FAIL  정문 경유 argv 가 S0 golden 과 다르다"; head -60 "$T/diff.txt"; fail=1; fi
else
  echo "FAIL  포착 실패"; tail -20 "$T/capture.log"; fail=1
fi
python3 "$HERE/capture.py" cells || fail=1
[ "$fail" = 0 ] && { echo "kinds-resolve: 전건 통과"; exit 0; }
echo "kinds-resolve: FAIL"; exit 1
