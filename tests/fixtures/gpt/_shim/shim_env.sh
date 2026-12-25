#!/bin/bash
# 공용 GPT 시험 도우미 — tests/fixtures/gpt/* · plan-wiring 러너가 source 한다(실행 파일이 아니다). 래퍼(scripts/gpt-exec.sh)의 격리 계약
#   아래에서 러너가 shim GPT CLI(이 폴더 codex)만 부르게 한다. 실제 GPT CLI · 네트워크 · 실제 CLI 홈을 쓰지 않는다. bash 3.2.
#   ⛔ 래퍼 · scripts/gpt_iso.py 에 시험용 예외(env 허용 목록 · cli-under-home 판정)를 두지 않는다 — 시험 쪽이 그 계약에 맞춘다(I6)
#   본보기 = tests/fixtures/gpt/iso-wrapper/run.sh 의 shim 설계(홈 밖 사본 · shim 옆 지시 파일 · 옆 rec/ 기록 · 셀 로컬 자동 로드 표의 shim 판 행 ·
#   합성 CLI 홈 미끼 인증). 지시 파일은 이름만 같고 꼴이 다르다(아래 shim_env_write)
#
# shim_env_setup <임시 폴더> [<래퍼>] — <래퍼> 기본 = ${FZ_GPT_EXEC_UNDER_TEST:-<이 트리>/scripts/gpt-exec.sh}. 실패면 stderr 에 SETUP 한 줄 · 1
#   ① shim 을 <임시>/shimbin/codex 로 복사하고 PATH 맨 앞에 둔다 · 옆에 기록 자리 rec/ 를 만든다. 저장소가 홈 아래라 저장소 안 shim 은 래퍼
#      cli-probe 가 11 cli-under-home 으로 닫는다 — <임시> 실경로가 홈($HOME · 계정 DB 홈) 아래면 1
#   ② 래퍼 감싸개 <임시>/shimbin/wrap.sh — 부를 때의 FZ_SHIM_* env 를 shim 옆 지시 파일 <임시>/shimbin/shim.env 에 쓰고(shim_env_write)
#      `exec "$BASH" <래퍼>` 한다(같은 프로세스 · 부른 bash 그대로 · env SHIM_WRAP_TARGET 이 있으면 그 래퍼 — 사본 트리 래퍼를 부르는 셀).
#      래퍼는 CLI 를 env -i 허용 목록으로 띄워 FZ_SHIM_* 가 shim 에 닿지 않는다 — shim 은 래퍼 CLI env 꼴일 때만 지시 파일을 읽는다(codex 머리
#      주석). 러너는 WRAP 을 "$SHIM_WRAP" 로 바꾼다
#   ③ 합성 CLI 홈 <임시>/cli(미끼 auth.json · 미끼 config.toml model 한 줄)를 CODEX_HOME 으로 둔다 — 시험이 실제 CLI 홈에 닿지 않는다.
#      셀이 CODEX_HOME 을 따로 정하면(셀 미끼 홈) 그 셀의 뜻이 이긴다. ⛔ 래퍼를 CODEX_HOME 없이 부르면 격리 준비(gpt_iso.py prepare)가 계정
#      DB 홈의 .codex(실제 CLI 홈)를 쓴다 — 래퍼에 닿는 호출에서 CODEX_HOME 을 지우지 않는다(⑤ 의 표지 아래에서는 10 test-real-home 으로 멈춘다)
#   ④ <임시>/runs 를 FZ_RUN_STATE 로 두고 로컬 자동 로드 표(gpt-autoload.local.json)에 shim 판 행을 쓴다 — 없으면 래퍼가 자동 로드 시험을 shim
#      으로 돌다 11 로 닫는다(출하 표는 빈 표). 행 꼴 = scripts/gpt_iso.py _autoload_row_ok(대조 자리 gpt-home/AGENTS.md · sha256 16진 둘 ·
#      증거 이름 꼴) — autoload-lookup 은 증거 파일을 보지 않는다(두 해시는 0 채움 · iso-wrapper 러너 표와 같은 꼴)
#   ⑤ 시험 표지 FZ_TEST_NO_REAL_HOME=1 을 둔다 — gpt_iso.py 의 CLI 홈 판정(prepare · auth-status — 래퍼 auth-check · 독립 런처가 부른다)이
#      실제 CLI 홈(계정 DB 홈 .codex)으로 풀리면 10 test-real-home 으로 멈춘다. CODEX_HOME 을 지운 셀이 실제 인증 · config 에 닿지 않고 드러난다.
#      조이기만 하는 표지다(위 I6 의 시험용 예외가 아니다 — 표지가 없으면 gpt_iso.py 동작이 같다). env -i 로 시작하는 호출에는 이 표지가 없다 —
#      그 호출은 CODEX_HOME 을 직접 넘긴다
#   export: PATH · CODEX_HOME · FZ_RUN_STATE · FZ_TEST_NO_REAL_HOME · SHIM_BIN · SHIM_WRAP · SHIM_ENV_FILE · SHIM_CLI_HOME · SHIM_RUN_STATE ·
#   SHIM_ENV_HELPER(하위 Python 러너 · 위임 대상이 읽는다). 여러 번 부르면 마지막 것이 export 된다 — 동시 래퍼 호출은 사본을 따로 둔다(지시 파일이
#   shim 옆 하나다)
# shim_env_write <파일> — 지금 env 의 FZ_SHIM_*(FZ_SHIM_TAGGED 밖 · 대문자 · 숫자 · _ 이름) 전부를 지시 파일로 쓴다(임시 이름 → mv). 꼴: 첫 줄
#   SHIM_ENV_MARK · 그 뒤 줄마다 KEY=<값 바이트 16진(소문자)>(빈 값 = 빈 16진). 16진은 셸 해석 없이 되돌리는 안전 인용이다(shim 이 eval 없이
#   푼다 · 끝 개행도 지킨다). 표지가 없는 손 글 · 평문 줄은 shim 이 93 으로 거부한다. ⛔ iso-wrapper 러너의 shim.env(SHIM_* 셸 대입을 source)와
#   이름만 같고 꼴이 다르다. 감싸개를 거치지 않고 래퍼에 닿는 호출(정문 gpt-call.sh)은 러너가 부르기 전에 이것을 부른다 —
#   Python: bash -c '. "$1" && shim_env_write "$2"' _ "$SHIM_ENV_HELPER" "$SHIM_ENV_FILE"
# shim_env_ncalls — 지금 export 된 shim 사본이 받은 호출 수(rec/calls 줄 수 · --version 밖) — '실제 CLI 가 아니라 shim 이 불렸다' 증인
# shim_leak_zero_check <셀> <입력 수> <대조 수> — 누수 0 셀(산출물 · 기록에 실경로가 없어야 하는 셀)의 양성 대조 판정. 경로를 싣는 입력(저장소 ·
#   주입 스킬 · 프롬프트 · 스키마 · --add-dir)마다 합성 홈 아래 실사용 자리에 미끼를 두고, 그 미끼가 바늘에 걸린 입력 수를 <대조 수>로 넘긴다.
#   <입력 수> < 1 · <대조 수> < <입력 수> · 숫자가 아님이면 stdout 에 `CELL <셀>-controls FAIL` · `DETAIL <셀>-controls …`(건수 · 낱말만) 두 줄을
#   내고 1 — 대조가 없는 입력의 바늘 0 은 '새지 않음' 과 '재지 못함' 을 가르지 못한다. 통과면 아무것도 내지 않고 0(셀 판정 줄은 부른 쪽이 낸다).
#   본보기 = iso-wrapper 러너 artifacts-no-real-path 셀 · 판정 시험 = tests/fixtures/gpt/leak-zero-lint
SHIM_ENV_HERE="$(CDPATH= cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SHIM_ENV_VER="0.0.0-shim"   # ⛔ shim --version 판 = 로컬 자동 로드 표 행 키 — shim_env_setup 이 shim 출력과 대조한다
SHIM_ENV_MARK="# fz-shim-env hex v1"   # ⛔ 지시 파일 꼴 표지 — codex 의 판독 줄과 같은 글자다(shim_env_setup 이 사본에 이 글자가 있는지 본다)

shim_env_write() {
  local f="${1:-}" tmp k
  [ -n "$f" ] || { echo "SETUP shim_env_write: 지시 파일 인자가 없다" >&2; return 1; }
  tmp="$f.part.$$"
  printf '%s\n' "$SHIM_ENV_MARK" > "$tmp" || return 1
  for k in $(compgen -e); do
    case "$k" in FZ_SHIM_TAGGED|*[!ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_]*) continue ;; FZ_SHIM_*) ;; *) continue ;; esac
    printf '%s=%s\n' "$k" "$(printf '%s' "${!k}" | od -An -v -tx1 | tr -d ' \t\n')" >> "$tmp" || { rm -f "$tmp"; return 1; }
  done
  mv -f "$tmp" "$f"
}

shim_env_ncalls() {
  if [ -f "${SHIM_BIN:-}/rec/calls" ]; then wc -l < "$SHIM_BIN/rec/calls" | tr -d ' '; else echo 0; fi
}

shim_leak_zero_check() {
  local cell="${1:-}" inputs="${2:-}" controls="${3:-}" why=""
  case "$inputs" in ''|*[!0-9]*) why="입력 수가 숫자가 아니다"; inputs="?" ;; esac
  case "$controls" in ''|*[!0-9]*) why="${why:-대조 수가 숫자가 아니다}"; controls="?" ;; esac
  if [ -z "$why" ]; then
    if [ "$inputs" -lt 1 ]; then why="경로를 싣는 입력이 0개다 — 판정할 입력이 없다"
    elif [ "$controls" -lt "$inputs" ]; then why="양성 대조가 입력보다 적다 — 대조 없는 입력의 바늘 0 은 판정할 수 없다"
    fi
  fi
  [ -n "$why" ] || return 0
  echo "CELL ${cell}-controls FAIL"
  echo "DETAIL ${cell}-controls inputs=$inputs controls=$controls · $why"
  return 1
}

shim_env_setup() {
  local d="${1:-}" target="${2:-}" real h z8 z64
  [ -n "$d" ] || { echo "SETUP shim_env_setup: 임시 폴더 인자가 없다" >&2; return 1; }
  [ -n "$target" ] || target="${FZ_GPT_EXEC_UNDER_TEST:-$(CDPATH= cd "$SHIM_ENV_HERE/../../../.." && pwd)/scripts/gpt-exec.sh}"
  [ -f "$target" ] || { echo "SETUP shim_env_setup: 래퍼 파일이 없다(인자 · FZ_GPT_EXEC_UNDER_TEST 를 본다)" >&2; return 1; }
  { mkdir -p "$d/shimbin" "$d/cli" "$d/runs" && real="$(CDPATH= cd "$d" && pwd -P)"; } \
    || { echo "SETUP shim_env_setup: 임시 폴더를 만들지 못했다" >&2; return 1; }
  for h in "${HOME:-}" "$(python3 -c 'import os, pwd; print(pwd.getpwuid(os.getuid()).pw_dir)' 2>/dev/null)"; do
    [ -n "$h" ] && [ -d "$h" ] || continue
    h="$(CDPATH= cd "$h" && pwd -P)" || continue
    case "$real/" in
      "$h"/*) echo "SETUP shim_env_setup: 임시 폴더가 홈 아래다 — TMPDIR 을 홈 밖에 둔다(래퍼 cli-probe 가 홈 아래 GPT CLI 를 11 cli-under-home 으로 닫는다)" >&2
              return 1 ;;
    esac
  done
  { cp "$SHIM_ENV_HERE/codex" "$real/shimbin/codex" && chmod 755 "$real/shimbin/codex"; } \
    || { echo "SETUP shim_env_setup: shim 복사 실패" >&2; return 1; }
  [ "$("$real/shimbin/codex" --version 2>/dev/null)" = "codex-cli $SHIM_ENV_VER" ] \
    || { echo "SETUP shim_env_setup: shim --version 판이 로컬 자동 로드 표 행 키($SHIM_ENV_VER)와 다르다" >&2; return 1; }
  # HOME 기준 사용자 shim(`exec "$HOME/…/python3"`)은 셀이 HOME 을 바꾸면 풀리지 않는다(F-1261) — 그 머신에서만 해석기 절대 경로를 부르는
  #   python3 를 shim 옆에 둔다. 다른 머신은 아무것도 만들지 않는다
  if ! HOME=/nonexistent python3 -c pass >/dev/null 2>&1; then
    { h="$(python3 -c 'import sys; print(sys.executable)' 2>/dev/null)" && [ -x "$h" ] \
        && printf '#!/bin/bash\nexec %q "$@"\n' "$h" > "$real/shimbin/python3" && chmod 755 "$real/shimbin/python3"; } \
      || { echo "SETUP shim_env_setup: python3 가 HOME 을 바꾸면 풀리지 않고 실제 해석기 경로도 못 구했다" >&2; return 1; }
  fi
  grep -qF -- "$SHIM_ENV_MARK" "$real/shimbin/codex" \
    || { echo "SETUP shim_env_setup: shim 이 지시 파일 꼴 표지를 모른다 — 도우미와 shim 의 판이 어긋났다" >&2; return 1; }
  mkdir -p "$real/shimbin/rec" || { echo "SETUP shim_env_setup: shim 기록 자리(rec/) 실패" >&2; return 1; }
  { printf '#!/bin/bash\n'
    printf '# 래퍼 감싸개 — tests/fixtures/gpt/_shim/shim_env.sh 가 만든다. 부를 때의 FZ_SHIM_* env 를 shim 옆 지시 파일에 쓰고 래퍼로 넘긴다(exec)\n'
    printf '. %s || exit 3\n' "$(printf '%q' "$SHIM_ENV_HERE/shim_env.sh")"
    printf 'shim_env_write %s || exit 3\n' "$(printf '%q' "$real/shimbin/shim.env")"
    printf 'target=%s\n' "$(printf '%q' "$target")"
    printf '[ -z "${SHIM_WRAP_TARGET:-}" ] || target="$SHIM_WRAP_TARGET"\n'
    printf 'exec "$BASH" "$target" "$@"\n'
  } > "$real/shimbin/wrap.sh" && chmod 755 "$real/shimbin/wrap.sh" \
    || { echo "SETUP shim_env_setup: 래퍼 감싸개 작성 실패" >&2; return 1; }
  { printf '{}\n' > "$real/cli/auth.json" && printf 'model = "fz-shim-model"\n' > "$real/cli/config.toml"; } \
    || { echo "SETUP shim_env_setup: 합성 CLI 홈 실패" >&2; return 1; }
  z8="00000000"
  z64="$z8$z8$z8$z8$z8$z8$z8$z8"
  printf '{"version": 1, "rows": {"%s": {"places": ["gpt-home/AGENTS.md", "w/AGENTS.md"], "rollout_sha256": "%s", "evidence": "gpt-autoload-%s.json", "evidence_sha256": "%s"}}}\n' \
    "$SHIM_ENV_VER" "$z64" "$SHIM_ENV_VER" "$z64" > "$real/runs/gpt-autoload.local.json" \
    || { echo "SETUP shim_env_setup: 로컬 자동 로드 표 실패" >&2; return 1; }
  SHIM_BIN="$real/shimbin" SHIM_WRAP="$real/shimbin/wrap.sh" SHIM_ENV_FILE="$real/shimbin/shim.env"
  SHIM_CLI_HOME="$real/cli" SHIM_RUN_STATE="$real/runs" SHIM_ENV_HELPER="$SHIM_ENV_HERE/shim_env.sh"
  export SHIM_BIN SHIM_WRAP SHIM_ENV_FILE SHIM_CLI_HOME SHIM_RUN_STATE SHIM_ENV_HELPER
  export PATH="$SHIM_BIN:$PATH" CODEX_HOME="$SHIM_CLI_HOME" FZ_RUN_STATE="$SHIM_RUN_STATE" FZ_TEST_NO_REAL_HOME=1
}
