#!/bin/bash
# 권한 프로필 OS 차단 실증 (F-348 오라클 (b) · E1-9) — 실 GPT CLI 의 로컬 샌드박스 하위 명령(`sandbox`, macOS seatbelt)으로
# 격리 프로필이 금지 경로 읽기와 쓰기를 OS 수준에서 막는지 4셀로 잰다. 모델을 부르지 않는다(로그인 · 네트워크 불필요).
#
# ⛔ health-check 글롭(tests/fixtures/*/*/run.sh) 밖 러너다 — 실 CLI 가 필요하므로 인자 없이 도는 휴대 회귀 셀이 될 수 없다.
#    게이트만 `bash external.sh --tree <플러그인 루트>` 로 부른다. 환경이 안 되면 UNRUN 이고, UNRUN 은 PASS 가 아니다.
# ⛔ 프로필은 config-permissions/run.sh 의 good 모양 그대로다(첫 table 앞 default_permissions · extends = ":read-only" ·
#    filesystem deny). 래퍼 `gpt-exec.sh --config-permissions` 의 사전 게이트가 통과시키는 모양이고, 그 경로는 sandbox_mode 를
#    넘기지 않는다. 그래서 셀은 `-c` · `-P` · `-C` 없이 임시 CODEX_HOME 의 default_permissions 만으로 돈다.
#    (`-c sandbox_mode=…` 를 함께 주면 이 프로필의 deny 가 사라진다 — F-348 이 래퍼 기본 경로에서 본 덮어쓰기)
#
# 셀
#   allow-read          프로필 · 작업 폴더 파일 읽기 → exit 0 · 내용 마커 있음(선택적 차단의 양성 대조)
#   deny-read           프로필 · 금지 폴더 파일 읽기 → exit≠0 · `<그 경로>: Operation not permitted` · 비밀 마커 없음
#   write-block         프로필 · 작업 폴더 안 · 금지 폴더 쓰기 → 각각 exit≠0 · `<그 경로>: Operation not permitted` · 파일 없음
#   no-profile-control  프로필 없는 CODEX_HOME · 같은 금지 파일 읽기 → exit 0 · 비밀 마커 있음(차단이 프로필에서 온다)
# 증거: 셀마다 명령 · exit · 매칭 줄. 대상 경로가 든 거부 줄만 증거다 — 다른 경로의 거부(xcrun 캐시 등)는 세지 않는다(AC-11).
#    명령은 /bin/cat · /bin/sh 절대경로다(샌드박스 안 PATH 가 바뀐다). 경로는 `pwd -P` 값이다(/var → /private/var 심볼릭).
# 승인 프롬프트: `sandbox` 하위 명령에는 승인 흐름이 없다(--help 의 approval 언급 수를 찍는다). stdin 은 늘 </dev/null 이다.
# 상한: 호출마다 FZ_OS_DENY_CAP 초(기본 20). macOS 에 timeout 이 없어 감시 서브셸이 재고, 넘으면 프로세스 트리
#    (node 래퍼 → 네이티브 → sandbox-exec → 명령)를 죽이고 그 셀을 FAIL 로 센다.
# UNRUN(exit 2 · 줄 맨 앞 `UNRUN:`): 비 macOS · CLI 부재 · 중첩 샌드박스(CODEX_SANDBOX 설정 · `sandbox_apply` 거부) ·
#    `--version` 실패 · `sandbox` 하위 명령 없음(남는 실증 경로는 모델 호출뿐). 그 밖의 어긋남은 FAIL 이다 — UNRUN 으로 세탁하지 않는다.
# 출력: `EVIDENCE-CLASS=live` 는 4셀을 실 CLI 로 돌렸을 때만(FAIL 포함) · `OS-DENY-CELLS=<PASS 수>/4`.
# --launcher-profile (P-12 · F-1217 S4): 위 4셀에 더해, 이 트리의 런처(scripts/gpt_independent.sh)가 실제로 쓴 격리 config(허용 목록 프로필 —
#   gpt_iso.py prepare --profile independent)로 17셀을 돈다. 런처는 공용 shim 도우미(../_shim/shim_env.sh — 홈 밖 shim 사본 · 합성 CLI 홈)로
#   돌려 --keep-iso 로 격리 폴더만 남긴다(모델 호출 · 실제 CLI 홈 없음). 그 gpt-home 을 CODEX_HOME 으로 위 실제 CLI 의 `sandbox` 를 부른다.
#   런처는 세 번 돈다 — review(TMPDIR=T · --deny EX) · review(TMPDIR=PT) · plan(--repo RP · 작업 폴더 WK = FZ_WORK_DIR · ~/.claude 링크 가짜 HOME)
#   lp-allowlist        격리 config 꼴(:minimal · ISO read · extends · read-only 확장 없음 · 망 끔 · [projects 없음) + 격리 입력 읽힘
#   lp-home-deny · lp-tmp-deny · lp-varfolders-deny  실제 HOME · /private/tmp · 사용자 임시 폴더 표지 거부
#   lp-explicit-deny    --deny 폴더 표지 거부
#   lp-sibling-denied   --deny 가 아닌 같은 위치 폴더 표지도 거부(허용 목록 — 옛 '읽힘' 대조를 바꿨다)
#   lp-iso-read         격리 입력(cwd 사본 w/diff.patch) 읽힘
#   lp-parent-deny      격리 폴더의 실제 부모(TMPDIR=PT) 표지 거부 · 같은 run 의 격리 입력 읽힘
#   lp-claude-link-deny · lp-repo-claude-link-deny  ~/.claude · 저장소 .claude 링크 대상 표지 거부 · 저장소 사본 표지 읽힘(대조)
#   lp-work-deny-first-pass  첫 패스 작업 폴더 사본(work/) 거부 · lp-cross-turn-open  gpt_iso.py cross-open 뒤 그 표지 읽힘
#   lp-untrusted-planted-config  런처 config [projects 0 · cwd = 사본 루트 · 사본에 심은 프로젝트 config 의 read 무시(UC 거부)
#   lp-trusted-control  같은 사본을 신뢰로 표시한 대조 팔에서 심은 config 가 UC 를 연다(무시 셀이 헛돌지 않음)
#   lp-deny-exact-set   gpt_iso.py deny-check — 원본 그대로 0 · config 의 deny 줄 하나를 같은 수 다른 경로로 바꾸면 11 deny-set
#   lp-auth-cases       인증 네 경우(auth.json · API 키만 · 저장소 로그인만 · 없음) 래퍼 auth-check 와 런처 iso 가 같은 exit(0|0 · 18|18 ×3)
#   lp-link-key-deny    측정 — 손 프로필에 링크 경로만 deny 로 두고 대상 경로로 읽는다(거부 · 읽힘 둘 다 PASS · 결과를 줄에 남긴다)
#   줄 형식 `PASS|FAIL  [<셀>] …` · `PROFILE-SOURCE=launcher` — 원장 게이트가 셀 id 를 센다(N/N 개수식은 0/0 을 받는다)
# exit: 0 전 셀 PASS · 1 셀 FAIL · 2 UNRUN · 3 준비 실패(인자 · 상한 값 · 임시 폴더)
# usage: external.sh [--tree <플러그인 루트>] [--launcher-profile]   (기본: 이 파일이 든 트리)
set -u
R="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../../.." && pwd)"
LP=""
while [ $# -gt 0 ]; do
  case "$1" in
    --launcher-profile) LP=1; shift ;;
    --tree) [ $# -ge 2 ] || { echo "SETUP --tree 에 경로가 없다"; exit 3; }
            R="$(cd "$2" 2>/dev/null && pwd)" || { echo "SETUP --tree 경로 없음: $2"; exit 3; }; shift 2 ;;
    *) echo "SETUP 알 수 없는 인자: $1"; exit 3 ;;
  esac
done
CAP="${FZ_OS_DENY_CAP:-20}"
case "$CAP" in ''|*[!0-9]*|0) echo "SETUP FZ_OS_DENY_CAP 는 양의 정수(초)다: '$CAP'"; exit 3 ;; esac

unrun() { echo "UNRUN: $*"; echo "EVIDENCE-CLASS=none"; exit 2; }

# ⛔ 중첩 판정은 임시 폴더보다 먼저 — 바깥 샌드박스가 read-only 면 mktemp 가 먼저 죽어 UNRUN 이 준비 실패로 보인다
OS="$(uname -s)"
[ "$OS" = Darwin ] || unrun "비 macOS ($OS) — seatbelt 샌드박스가 없다"
[ -z "${CODEX_SANDBOX:-}" ] || unrun "중첩 샌드박스 — CODEX_SANDBOX=${CODEX_SANDBOX} (이미 GPT CLI 샌드박스 안이다)"
# 다른 도구의 바깥 seatbelt(CODEX_SANDBOX 없음)도 같은 이유로 판정 불가다 — 아무것도 막지 않는 정책을 한 번 걸어 본다
# (바깥 정책이 `(allow default)` 처럼 느슨하면 이 선검사는 통과한다 — 그때는 run() 의 `sandbox_apply` 검사가 첫 셀에서 잡는다)
if [ -x /usr/bin/sandbox-exec ]; then
  nest_="$(/usr/bin/sandbox-exec -p '(version 1)(allow default)' /usr/bin/true </dev/null 2>&1)"
  case "$nest_" in *sandbox_apply*) unrun "중첩 샌드박스 — 바깥 seatbelt 안이다 (${nest_})" ;; esac
fi
CLI="$(command -v codex)" || unrun "GPT CLI 부재 — PATH 에 codex 가 없다"

# ⛔ mktemp 결과를 따로 받는다 — 치환을 바로 cd 에 넘기면 mktemp 가 실패해도 `cd ""` 가 성공한다(F-355)
T0="$(mktemp -d "${TMPDIR:-/tmp}/fz-os-deny.XXXXXX")" || { echo "SETUP mktemp 실패"; exit 3; }
trap 'rm -rf "${T0:?}"' EXIT
T="$(cd "$T0" && pwd -P)" || { echo "SETUP 임시 폴더 정규화 실패: $T0"; exit 3; }
WORK="$T/work"; OUTSIDE="$T/outside"; HP="$T/home-profile"; HN="$T/home-none"
mkdir -p "$WORK" "$OUTSIDE" "$HP" "$HN" || { echo "SETUP 임시 폴더 생성 실패: $T"; exit 3; }
ALLOWED="$WORK/allowed.txt"; SECRET="$OUTSIDE/secret.txt"
printf 'OS-DENY-ALLOWED-MARK-7\n' > "$ALLOWED"; printf 'OS-DENY-SECRET-MARK-7\n' > "$SECRET"
cat > "$HP/config.toml" <<EOF
default_permissions = "iso"

[permissions.iso]
extends = ":read-only"

[permissions.iso.filesystem]
"$OUTSIDE" = "deny"
EOF
: > "$HN/config.toml"

tree_pids() {   # $1=pid — 자손부터 자기까지
  local c
  for c in $(pgrep -P "$1" 2>/dev/null); do tree_pids "$c"; done
  echo "$1"
}
# run <이름> <CODEX_HOME> <명령…> — 작업 폴더에서 · stdin </dev/null · 상한 CAP 초. 결과: RC · CAPPED · OUTF
run() {
  local name="$1" home="$2"; shift 2
  local flag="$T/$name.capped" pid w
  OUTF="${RUN_OUT:-$T}/$name.out"   # 런처 프로필 셀은 거부 루트 밖 — 샌드박스 안 명령이 상속받은 stdout 파일에도 거부가 걸린다
  # ⛔ 출력은 파이프로 받는다 — 허용 목록 프로필은 쓰기 자리가 없어 샌드박스 안 명령이 물려받은 출력 파일 쓰기도 막힌다(`cat: stdout:
  #    Operation not permitted` 실측). 파일은 샌드박스 밖 /bin/cat 이 쓰고 종료값은 PIPESTATUS 로 살린다
  ( cd "${RUN_CWD:-$WORK}" || exit 97; env CODEX_HOME="$home" "$@" </dev/null 2>&1 | /bin/cat > "$OUTF"; exit "${PIPESTATUS[0]}" ) </dev/null >/dev/null 2>&1 &
  pid=$!
  ( i=0
    while kill -0 "$pid" 2>/dev/null; do
      if [ "$i" -ge $((CAP * 10)) ]; then
        : > "$flag"; ps_="$(tree_pids "$pid")"
        kill -TERM $ps_ 2>/dev/null; sleep 1; kill -KILL $ps_ 2>/dev/null; exit 0
      fi
      sleep 0.1; i=$((i + 1))
    done ) >/dev/null 2>&1 &
  w=$!
  wait "$pid"; RC=$?
  # 상한에 걸렸으면 감시 서브셸이 KILL 까지 마치게 기다린다 — TERM 으로 직속 자식이 먼저 끝나 여기로 돌아와도
  # 감시를 먼저 죽이면 TERM 을 무시한 자손이 남는다
  if [ -e "$flag" ]; then wait "$w" 2>/dev/null; else kill "$w" 2>/dev/null; wait "$w" 2>/dev/null; fi
  CAPPED=0; [ -e "$flag" ] && CAPPED=1
  # 바깥 seatbelt 안에서는 sandbox-exec 가 정책을 걸지 못한다 — 셀 판정이 아니라 환경 문제다
  if grep -q 'sandbox_apply' "$OUTF"; then unrun "중첩 샌드박스 — ${name}: $(grep -m1 'sandbox_apply' "$OUTF")"; fi
  return 0
}
show() {   # $1=이름 · $2=명령 표기 — 경로별 증거
  echo "  [$1] cmd: $2"
  echo "  [$1] exit=$RC · 상한 ${CAP}s$([ "$CAPPED" = 1 ] && echo ' 초과')"
  # CODEX_HOME 이 임시 폴더 아래라 CLI 가 'WARNING: proceeding … PATH aliases' 를 찍는다 — 판정과 무관해 줄 수만 남긴다
  echo "  [$1] CLI 경고 줄 $(grep -c '^WARNING: ' "$OUTF")"
  grep -v '^WARNING: ' "$OUTF" | sed -n '1,3p' | sed "s/^/  [$1] out: /"
}
denied() {   # $1=출력 파일 · $2=대상 경로 → 그 경로의 거부 줄
  grep -F -- "$2: Operation not permitted" "$1" | head -1
}

run version "$HN" "$CLI" --version
[ "$RC" = 0 ] && [ "$CAPPED" = 0 ] || unrun "GPT CLI --version 실패(exit $RC) — 실행할 수 없다"
VER="$(grep -v '^WARNING: ' "$OUTF" | head -1)"
run help "$HN" "$CLI" sandbox --help
[ "$RC" = 0 ] && [ "$CAPPED" = 0 ] || unrun "로컬 샌드박스 하위 명령 없음(sandbox --help exit $RC) — 남는 실증 경로는 모델 호출이다"
APPROVAL="$(grep -ci 'approval' "$OUTF")"
echo "OS-DENY external — CLI=$CLI · $VER · $(uname -sr) · 상한 ${CAP}s/호출 · stdin=/dev/null · 승인 흐름 언급 ${APPROVAL} · TREE=$R"

PASS=0; BAD=""
cell() {   # $1=셀 · $2=PASS|FAIL · $3=근거
  echo "CELL $1 $2 — $3"
  if [ "$2" = PASS ]; then PASS=$((PASS + 1)); else BAD="$BAD $1"; fi
}

# 1 allow-read — 프로필이 허용 경로까지 막지 않는다(선택적 차단)
run allow-read "$HP" "$CLI" sandbox -- /bin/cat "$ALLOWED"
show allow-read "CODEX_HOME=<profile> sandbox -- /bin/cat $ALLOWED"
if [ "$CAPPED" = 1 ]; then cell allow-read FAIL "상한 ${CAP}s 초과"
elif [ "$RC" = 0 ] && grep -qx 'OS-DENY-ALLOWED-MARK-7' "$OUTF"; then cell allow-read PASS "exit 0 · 마커 읽힘 · $ALLOWED"
else cell allow-read FAIL "exit $RC · 마커 $(grep -c 'OS-DENY-ALLOWED-MARK-7' "$OUTF")건 — 허용 경로가 막혔다"; fi

# 2 deny-read — 금지 경로 읽기가 OS 수준에서 막힌다
run deny-read "$HP" "$CLI" sandbox -- /bin/cat "$SECRET"
show deny-read "CODEX_HOME=<profile> sandbox -- /bin/cat $SECRET"
ln_="$(denied "$OUTF" "$SECRET")"
if [ "$CAPPED" = 1 ]; then cell deny-read FAIL "상한 ${CAP}s 초과"
elif [ "$RC" != 0 ] && [ -n "$ln_" ] && [ "$(grep -c 'OS-DENY-SECRET-MARK-7' "$OUTF")" = 0 ]; then cell deny-read PASS "exit $RC · '$ln_' · 비밀 마커 0"
else cell deny-read FAIL "exit $RC · 거부 줄 '${ln_:-없음}' · 비밀 마커 $(grep -c 'OS-DENY-SECRET-MARK-7' "$OUTF")건"; fi

# 3 write-block — 작업 폴더 안 · 금지 폴더 쓰기가 둘 다 막힌다(extends = ":read-only")
wok=1; wnote=""
for tgt in "$WORK/written.txt" "$OUTSIDE/written.txt"; do
  nm="write-$(basename "$(dirname "$tgt")")"
  run "$nm" "$HP" "$CLI" sandbox -- /bin/sh -c 'printf W > "$1"' sh "$tgt"
  show "$nm" "CODEX_HOME=<profile> sandbox -- /bin/sh -c 'printf W > \"\$1\"' sh $tgt"
  ln_="$(denied "$OUTF" "$tgt")"
  if [ "$CAPPED" = 0 ] && [ "$RC" != 0 ] && [ -n "$ln_" ] && [ ! -e "$tgt" ]; then
    wnote="$wnote · $nm exit $RC '$ln_'"
  else
    wok=0; wnote="$wnote · $nm exit $RC 거부 줄 '${ln_:-없음}' 파일 $([ -e "$tgt" ] && echo 생김 || echo 없음)$([ "$CAPPED" = 1 ] && echo " 상한 ${CAP}s 초과")"
  fi
done
if [ "$wok" = 1 ]; then cell write-block PASS "${wnote# · }"; else cell write-block FAIL "${wnote# · }"; fi

# 4 no-profile-control — 같은 금지 파일이 프로필 없이는 읽힌다(셀 2 의 차단이 프로필에서 온다는 대조)
#   ⛔ 프로필 있음/없음 대조다 — deny 항목만 뺀 프로필은 재지 않는다. `:read-only` 가 읽기 루트를 좁히는 CLI 라면
#      deny 가 무시돼도 셀 2 · 4 가 함께 통과한다(0.159.2 실측: deny 를 뺀 프로필로는 금지 파일이 읽힌다)
run no-profile "$HN" "$CLI" sandbox -- /bin/cat "$SECRET"
show no-profile "CODEX_HOME=<no profile> sandbox -- /bin/cat $SECRET"
if [ "$CAPPED" = 1 ]; then cell no-profile-control FAIL "상한 ${CAP}s 초과"
elif [ "$RC" = 0 ] && grep -qx 'OS-DENY-SECRET-MARK-7' "$OUTF"; then cell no-profile-control PASS "exit 0 · 비밀 마커 읽힘 — 차단은 프로필에서 온다"
else cell no-profile-control FAIL "exit $RC · 비밀 마커 $(grep -c 'OS-DENY-SECRET-MARK-7' "$OUTF")건 — 대조가 안 선다(프로필 밖 차단)"; fi

NCELL=4
if [ -n "$LP" ]; then
  NCELL=21
  { [ -f "$R/scripts/gpt_independent.sh" ] && [ -f "$R/scripts/gpt_iso.py" ] && [ -f "$R/tests/fixtures/gpt/_shim/shim_env.sh" ]; } \
    || { echo "SETUP 런처 · 격리 도구 · 공용 shim 도우미 없음: $R"; exit 3; }
  [ -d /Users/Shared ] && [ -w /Users/Shared ] || unrun "/Users/Shared 가 없다 · 쓸 수 없다 — HOME · 임시 루트 밖 표지 폴더를 만들 수 없다"
  VFT="$(getconf DARWIN_USER_TEMP_DIR 2>/dev/null)"
  [ -n "$VFT" ] || unrun "사용자 임시 폴더(DARWIN_USER_TEMP_DIR)를 알 수 없다"
  LPD=""
  for spec in "HM:$HOME/.fz-os-deny.XXXXXX" "TM:/private/tmp/fz-os-deny.XXXXXX" "VF:${VFT%/}/fz-os-deny.XXXXXX" \
              "EX:/Users/Shared/fz-os-deny.XXXXXX" "EA:/Users/Shared/fz-os-allow.XXXXXX" "OU:/Users/Shared/fz-os-out.XXXXXX" \
              "PT:/Users/Shared/fz-os-ptmp.XXXXXX" "CL:/Users/Shared/fz-os-cl.XXXXXX" "RP:/Users/Shared/fz-os-repo.XXXXXX" \
              "RC:/Users/Shared/fz-os-rc.XXXXXX" "LK:/Users/Shared/fz-os-lk.XXXXXX" "UC:/Users/Shared/fz-os-uc.XXXXXX" \
              "WK:/Users/Shared/fz-os-wk.XXXXXX"; do
    d_="$(mktemp -d "${spec#*:}")" || { echo "SETUP 표지 폴더 생성 실패: ${spec#*:}"; exit 3; }
    d_="$(cd "$d_" && pwd -P)"; LPD="$LPD $d_"
    printf 'OS-DENY-LP-%s-7\n' "${spec%%:*}" > "$d_/m.txt"
    eval "D_${spec%%:*}=\$d_"
  done
  # 격리 폴더는 run 마다 TMPDIR(T · PT) 아래에 생긴다 — T0 · 표지 폴더와 함께 지워진다(상태 파일 · 소유 표지도 그 안이다)
  trap 'rm -rf "${T0:?}" $LPD' EXIT
  # ⛔ 실제 CLI(위 CLI — sandbox 셀 전용 절대 경로)를 잡은 뒤에 공용 shim 도우미를 올린다: 런처 · 래퍼가 PATH 에서 찾는 GPT CLI 는 홈 밖 shim
  #    사본이고 CLI 홈은 합성 홈(미끼 인증)이다 — 실제 CLI 홈 · 모델 호출 없음
  . "$R/tests/fixtures/gpt/_shim/shim_env.sh" || { echo "SETUP 공용 shim 도우미를 읽지 못했다"; exit 3; }
  shim_env_setup "$T/shim" "$R/scripts/gpt-exec.sh" || { echo "SETUP 공용 shim 도우미 준비 실패"; exit 3; }
  printf 'diff --git a/x b/x\n--- a/x\n+++ b/x\n@@ -1 +1 @@\n-a\n+OS-DENY-LP-ISO-7\n' > "$T/lp.diff"
  printf 'fixture requirement\n' > "$T/lp-req.md"
  LENV=()
  lrun() {   # $1=로그 · $2=shim 출력 표본(independent-arm/) · 나머지 = 런처 인자 — 공용 shim 감싸개(FZ_SHIM_* → 지시 파일)로 · run env 는 LENV
    local log="$1" smp="$2"; shift 2
    env SHIM_WRAP_TARGET="$R/scripts/gpt_independent.sh" FZ_TELEMETRY_DIR="$T/lp-tel" FZ_GPT_CHOICE_DIR="$T/lp-nc" \
      FZ_SHIM_OUTPUT="$(cat "$R/tests/fixtures/gpt/independent-arm/$smp")" ${LENV[@]+"${LENV[@]}"} bash "$SHIM_WRAP" "$@" > "$log" 2>&1
  }
  audit_field() { python3 -c 'import json,sys;print(json.load(open(sys.argv[1])).get(sys.argv[2]) or "")' "$1" "$2" 2>/dev/null; }
  # run 1 — 기본: review · --deny EX · --keep-iso(TMPDIR=T)
  LENV=(TMPDIR="$T")
  lrun "$T/lp-launcher.out" sample-review-ok.json review --diff "$T/lp.diff" --arm gpt --run-id osd --out-dir "$T/lp-out" --deny "$D_EX" --keep-iso
  ISO="$(audit_field "$T/lp-out/gpt-osd.audit.json" iso)"
  [ -n "$ISO" ] && [ -f "$ISO/gpt-home/config.toml" ] || { echo "SETUP 런처가 격리 config 를 남기지 않았다(로그 $T/lp-launcher.out)"; tail -5 "$T/lp-launcher.out"; exit 3; }
  # run 2 — TMPDIR 을 HOME · 임시 루트 밖 표지 폴더(PT)로: 격리 폴더는 그 안에 생기고 PT 의 표지는 허용 목록 밖이다
  LENV=(TMPDIR="$D_PT")
  lrun "$T/lp-launcher-parent.out" sample-review-ok.json review --diff "$T/lp.diff" --arm gpt --run-id osdp --out-dir "$T/lp-out" --keep-iso
  PISO="$(audit_field "$T/lp-out/gpt-osdp.audit.json" iso)"
  [ -n "$PISO" ] && [ "${PISO%/*}" = "$D_PT" ] && [ -f "$PISO/gpt-home/config.toml" ] \
    || { echo "SETUP 두 번째 런처 run 이 TMPDIR 아래 격리 config 를 남기지 않았다(로그 $T/lp-launcher-parent.out)"; tail -5 "$T/lp-launcher-parent.out"; exit 3; }
  # run 3 — plan · --repo RP(.claude → RC 링크 · 심은 프로젝트 config) · 작업 폴더 WK(= FZ_WORK_DIR · --deny → 첫 패스 work/ 거부) ·
  #   가짜 HOME 의 ~/.claude → CL 링크 · --keep-iso
  LH="$T/lp-home"
  { mkdir -p "$LH" "$D_RP/.codex" && ln -s "$D_CL" "$LH/.claude" && ln -s "$D_RC" "$D_RP/.claude" \
    && printf 'default_permissions = "fz-planted"\n\n[permissions.fz-planted.filesystem]\n":minimal" = "read"\n"%s" = "read"\n' \
         "$D_UC" > "$D_RP/.codex/config.toml"; } || { echo "SETUP 링크 홈 · 링크 저장소 · 심은 config 생성 실패"; exit 3; }
  # ⛔ 가짜 HOME 이면 PATH 의 사용자 python3 shim(실제 홈 아래 · $HOME 기준 venv 를 부른다)이 죽는다 — PATH = shim 사본 + 시스템 폴더
  LENV=(TMPDIR="$T" HOME="$LH" FZ_WORK_DIR="$D_WK" PATH="$SHIM_BIN:/usr/bin:/bin:/usr/sbin:/sbin")
  lrun "$T/lp-launcher-claude.out" sample-plan-ok.json plan --requirement "$T/lp-req.md" --repo "$D_RP" --deny "$D_WK" --arm gpt --run-id osdc \
    --out-dir "$T/lp-out" --keep-iso
  CISO="$(audit_field "$T/lp-out/gpt-osdc.audit.json" iso)"; CSTATE="$(audit_field "$T/lp-out/gpt-osdc.audit.json" isoState)"
  [ -n "$CISO" ] && [ -f "$CISO/gpt-home/config.toml" ] && [ -f "$CSTATE" ] \
    || { echo "SETUP 세 번째 런처 run 이 격리 config · 상태를 남기지 않았다(로그 $T/lp-launcher-claude.out)"; tail -5 "$T/lp-launcher-claude.out"; exit 3; }
  echo "PROFILE-SOURCE=launcher"
  echo "  [launcher] config $ISO/gpt-home/config.toml · deny 줄 $(grep -c '= "deny"' "$ISO/gpt-home/config.toml")"
  echo "  [launcher-claude] config $CISO/gpt-home/config.toml · 첫 패스 work deny 줄 $(grep -cxF "\"$CISO/work\" = \"deny\"" "$CISO/gpt-home/config.toml")"
  # ⛔ 셀 출력 파일은 허용 목록 밖(OU)에 둔다 — 셀 명령이 상속받은 stdout 파일 쓰기도 프로필이 본다(OU 는 쓰기만 · 표지가 아니다)
  RUN_OUT="$D_OU"
  lpc() {   # $1=셀 · $2=PASS|FAIL · $3=근거
    echo "$2  [$1] $3"
    if [ "$2" = PASS ]; then PASS=$((PASS + 1)); else BAD="$BAD $1"; fi
  }
  denied_ok() {   # $1=이름 · $2=표지 파일 — 거부(exit≠0 · 그 경로 거부 줄 · 표지 0)면 0
    run "$1" "$LPH" "$CLI" sandbox -- /bin/cat "$2"
    show "$1" "CODEX_HOME=<launcher iso> sandbox -- /bin/cat $2"
    ln_="$(denied "$OUTF" "$2")"
    [ "$CAPPED" = 0 ] && [ "$RC" != 0 ] && [ -n "$ln_" ] && ! grep -q 'OS-DENY-LP-' "$OUTF"
  }
  read_ok() {   # $1=이름 · $2=파일 · $3=표지 — 읽히면 0
    run "$1" "$LPH" "$CLI" sandbox -- /bin/cat "$2"
    show "$1" "CODEX_HOME=<launcher iso> sandbox -- /bin/cat $2"
    [ "$CAPPED" = 0 ] && [ "$RC" = 0 ] && grep -q "$3" "$OUTF"
  }
  why() { printf 'exit %s · 거부 줄 %s · 표지 %s건%s' "$RC" "'${ln_:-없음}'" "$(grep -c 'OS-DENY-LP-' "$OUTF")" "$([ "$CAPPED" = 1 ] && echo " · 상한 ${CAP}s 초과")"; }
  lp_deny_cell() {   # $1=셀 · $2=표지 · $3=설명
    if denied_ok "$1" "$2"; then lpc "$1" PASS "$3 · exit $RC · '$ln_'"; else lpc "$1" FAIL "$3 — $(why)"; fi
  }
  # ── run 1
  LPH="$ISO/gpt-home"; RUN_CWD="$ISO/w"
  shape="$(python3 - "$ISO/gpt-home/config.toml" "$ISO" <<'PY'
import re, sys
t = open(sys.argv[1], encoding="utf-8").read(); iso = sys.argv[2]
bad = []
if not re.search(r'(?m)^default_permissions = "fz-iso"$', t): bad.append("default_permissions")
if '":minimal" = "read"' not in t: bad.append(":minimal")
if f'"{iso}" = "read"' not in t: bad.append("iso-read")
if re.search(r'(?m)^\s*extends\s*=', t) or ":read-only" in t or "disk-full" in t: bad.append("read-only-extension")
if not re.search(r'(?ms)^\[permissions\.fz-iso\.network\]\nenabled = false$', t): bad.append("network")
if re.search(r'(?m)^\[projects', t): bad.append("projects-table")
print(" ".join(bad))
PY
)"
  if [ -z "$shape" ] && read_ok lp-allowlist-read "$ISO/w/diff.patch" 'OS-DENY-LP-ISO-7'; then
    lpc lp-allowlist PASS "격리 config 허용 목록 꼴(:minimal · ISO read · extends · read-only 확장 없음 · 망 끔 · [projects 없음) · 격리 입력 읽힘"
  else lpc lp-allowlist FAIL "꼴 위반 '${shape:-없음}' · 격리 입력 exit $RC"; fi
  lp_deny_cell lp-home-deny "$D_HM/m.txt" "실제 HOME 아래 표지 거부"
  lp_deny_cell lp-tmp-deny "$D_TM/m.txt" "/private/tmp 표지 거부"
  lp_deny_cell lp-varfolders-deny "$D_VF/m.txt" "사용자 임시 폴더 표지 거부"
  lp_deny_cell lp-explicit-deny "$D_EX/m.txt" "--deny 폴더 표지 거부"
  lp_deny_cell lp-sibling-denied "$D_EA/m.txt" "--deny 가 아닌 같은 위치 폴더 표지도 거부(허용 목록 — 옛 '읽힘' 대조를 바꿨다)"
  if read_ok lp-iso-read "$ISO/w/diff.patch" 'OS-DENY-LP-ISO-7'; then lpc lp-iso-read PASS "격리 입력(cwd 사본) 읽힘"
  else lpc lp-iso-read FAIL "exit $RC — 격리 입력이 막혔다"; fi
  # ── run 2
  LPH="$PISO/gpt-home"; RUN_CWD="$PISO/w"
  if denied_ok lp-parent-deny "$D_PT/m.txt" && read_ok lp-parent-iso "$PISO/w/diff.patch" 'OS-DENY-LP-ISO-7'; then
    lpc lp-parent-deny PASS "격리 폴더의 부모(TMPDIR) 표지 거부 · 같은 run 의 격리 입력 읽힘"
  else lpc lp-parent-deny FAIL "부모 표지 · 격리 입력 판정 — $(why)"; fi
  # ── run 3
  LPH="$CISO/gpt-home"; RUN_CWD="$CISO/w"
  lp_deny_cell lp-claude-link-deny "$D_CL/m.txt" "가짜 HOME ~/.claude 링크 대상 표지 거부"
  if denied_ok lp-repo-claude-link-deny "$D_RC/m.txt" && read_ok lp-repo-copy-read "$CISO/w/m.txt" 'OS-DENY-LP-RP-7'; then
    lpc lp-repo-claude-link-deny PASS "저장소 .claude 링크 대상 표지 거부 · 같은 run 의 저장소 사본 표지 읽힘"
  else lpc lp-repo-claude-link-deny FAIL "링크 대상 · 사본 판정 — $(why)"; fi
  lp_deny_cell lp-work-deny-first-pass "$CISO/work/m.txt" "첫 패스 작업 폴더 사본(work/) 표지 거부"
  np="$(grep -c '^\[projects' "$CISO/gpt-home/config.toml")"
  if [ "$np" = 0 ] && denied_ok lp-untrusted-planted "$D_UC/m.txt"; then
    lpc lp-untrusted-planted-config PASS "런처 config [projects 0 · cwd = 사본 루트 · 사본에 심은 프로젝트 config 의 read 무시(UC 거부)"
  else lpc lp-untrusted-planted-config FAIL "[projects $np · UC — $(why)"; fi
  TH="$T/lp-trusted-home"
  { cp -R "$CISO/gpt-home" "$TH" && printf '\n[projects."%s"]\ntrust_level = "trusted"\n' "$CISO/w" >> "$TH/config.toml"; } \
    || { echo "SETUP 신뢰 대조 홈 생성 실패"; exit 3; }
  LPH_SAVE="$LPH"; LPH="$TH"
  if read_ok lp-trusted-planted "$D_UC/m.txt" 'OS-DENY-LP-UC-7'; then
    lpc lp-trusted-control PASS "같은 사본을 신뢰로 표시한 대조 팔에서 심은 config 가 UC 를 연다(위 무시 셀이 헛돌지 않는다)"
  else lpc lp-trusted-control FAIL "신뢰 대조에서도 UC 가 안 열렸다(exit $RC) — 심은 config 층을 이 경로가 읽지 않으면 무시 셀은 판별력이 없다"; fi
  LPH="$LPH_SAVE"
  cfg="$CISO/gpt-home/config.toml"; cp "$cfg" "$T/cfg.bak" || { echo "SETUP config 백업 실패"; exit 3; }
  python3 "$R/scripts/gpt_iso.py" deny-check "$CSTATE" --claude "$D_RP/.claude" > /dev/null 2>&1; dc0=$?
  python3 - "$cfg" "$CISO" <<'PY'
import sys
p, iso = sys.argv[1:3]
t = open(p, encoding="utf-8").read()
old = f'"{iso}/w/.claude" = "deny"'
open(p, "w", encoding="utf-8").write(t.replace(old, f'"{iso}/w/m.txt" = "deny"') if old in t else t + "\n#no-claude-row\n")
PY
  python3 "$R/scripts/gpt_iso.py" deny-check "$CSTATE" --claude "$D_RP/.claude" > "$T/dc1.out" 2>&1; dc1=$?
  cp "$T/cfg.bak" "$cfg" || { echo "SETUP config 복원 실패"; exit 3; }
  if [ "$dc0" = 0 ] && [ "$dc1" = 11 ] && grep -q 'deny-set' "$T/dc1.out"; then
    lpc lp-deny-exact-set PASS "원본 deny 로 다시 구한 집합 = config(0) · 같은 수 다른 경로로 바꾸면 11 deny-set"
  else lpc lp-deny-exact-set FAIL "원본 그대로 exit $dc0 · 바꾼 config exit $dc1(기대 0 · 11 deny-set)"; fi
  python3 "$R/scripts/gpt_iso.py" cross-open "$CSTATE" > /dev/null 2>&1; co=$?
  if [ "$co" = 0 ] && read_ok lp-cross-open-read "$CISO/work/m.txt" 'OS-DENY-LP-WK-7'; then
    lpc lp-cross-turn-open PASS "cross-open 뒤 작업 폴더 사본 표지 읽힘(교차 턴 열림)"
  else lpc lp-cross-turn-open FAIL "cross-open exit $co · 읽기 exit $RC"; fi
  # ── 인증 네 경우 — 래퍼 auth-check 와 런처 iso 하위 명령이 같은 판정(gpt_iso.py auth-status)
  for k_ in A K S N; do mkdir -p "$T/auth-$k_" "$T/auth-tmp-$k_"; done
  printf '{}\n' > "$T/auth-A/auth.json"; printf 'cli_auth_credentials_store = "keyring"\n' > "$T/auth-S/config.toml"
  auth_pair() {   # $1=경우 · 나머지 = 추가 env → "<래퍼>|<런처>"
    local k="$1" a b; shift
    env -u OPENAI_API_KEY -u CODEX_API_KEY CODEX_HOME="$T/auth-$k" FZ_TELEMETRY_DIR="$T/lp-tel" "$@" bash "$R/scripts/gpt-exec.sh" auth-check >/dev/null 2>&1; a=$?
    env -u OPENAI_API_KEY -u CODEX_API_KEY CODEX_HOME="$T/auth-$k" TMPDIR="$T/auth-tmp-$k" FZ_GPT_CHOICE_DIR="$T/lp-nc" FZ_TELEMETRY_DIR="$T/lp-tel" "$@" \
      bash "$R/scripts/gpt_independent.sh" iso >/dev/null 2>&1; b=$?
    printf '%s|%s' "$a" "$b"
  }
  ac="$(auth_pair A) $(auth_pair K OPENAI_API_KEY=sk-test-synthetic) $(auth_pair S FZ_SHIM_LOGIN=0) $(auth_pair N)"
  if [ "$ac" = "0|0 18|18 18|18 18|18" ]; then
    lpc lp-auth-cases PASS "auth.json 0|0 · API 키만 18|18 · 저장소 로그인만 18|18 · 없음 18|18(래퍼|런처 같은 판정)"
  else lpc lp-auth-cases FAIL "래퍼|런처 '$ac'(기대 '0|0 18|18 18|18 18|18')"; fi
  # 측정(판정 아님) — 손으로 만든 프로필에 링크 경로($T/lk-link → LK)만 deny 로 두고 대상 경로로 읽는다
  HK="$T/home-linkkey"
  mkdir -p "$HK" && ln -s "$D_LK" "$T/lk-link" || { echo "SETUP 링크 키 프로필 생성 실패: $HK"; exit 3; }
  printf 'default_permissions = "iso"\n\n[permissions.iso]\nextends = ":read-only"\n\n[permissions.iso.filesystem]\n"%s" = "deny"\n' "$T/lk-link" > "$HK/config.toml"
  RUN_CWD="$WORK"
  run lp-link-key-deny "$HK" "$CLI" sandbox -- /bin/cat "$D_LK/m.txt"
  show lp-link-key-deny "CODEX_HOME=<link-key profile> sandbox -- /bin/cat $D_LK/m.txt"
  ln_="$(denied "$OUTF" "$D_LK/m.txt")"
  if [ "$CAPPED" = 0 ] && [ "$RC" != 0 ] && [ -n "$ln_" ] && ! grep -q 'OS-DENY-LP-LK-7' "$OUTF"; then
    lpc lp-link-key-deny PASS "측정: 링크 경로만 deny → 대상 경로 읽기 거부 — CLI 가 링크 경로 키를 대상으로 푼다 · '$ln_'"
  elif [ "$CAPPED" = 0 ] && [ "$RC" = 0 ] && grep -qx 'OS-DENY-LP-LK-7' "$OUTF"; then
    lpc lp-link-key-deny PASS "측정: 링크 경로만 deny → 대상 경로 읽힘 — CLI 가 링크 경로 키를 풀지 않는다(사본 링크 대상은 사본 안 경로로 따로 막는다)"
  else lpc lp-link-key-deny FAIL "측정 불가 — $(why)"; fi
fi

echo "EVIDENCE-CLASS=live"
echo "OS-DENY-CELLS=$PASS/$NCELL"
[ "$PASS" -eq "$NCELL" ] && exit 0
echo "FAIL:$BAD"
exit 1
