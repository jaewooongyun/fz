#!/bin/bash
# gpt-exec.sh --config-permissions 계약 러너 (F-348) — 가짜 CLI(../_shim/codex — 공용 도우미 사본)로 래퍼가 CLI 에 넘기는 인자만 본다.
#
# ⛔ 새 설계(F-1217 격리): --config-permissions 는 호환 플래그다(받기만 한다). 권한 프로필은 CLI 홈 config 가 아니라 격리 준비(gpt_iso.py prepare)가
#    쓴 격리 config(<ISO>/gpt-home/config.toml — 허용 목록 · extends 없음)이고 사전 게이트 7 이 모든 모드에 본다. CLI 홈 config.toml 에서는 모델
#    키만 옮긴다 — 그래서 CLI 홈의 나쁜 프로필(②③④)은 이제 무시되고(exit 0), 같은 나쁜 꼴을 격리 config 에 둔 재사용 상태(FZ_GPT_ISO_STATE —
#    래퍼가 만들지 않은 config)는 11 로 닫힌다(②'③'④').
# ⛔ 실제 CLI · 실제 CLI 홈에 닿지 않는다 — 공용 도우미(../_shim/shim_env.sh)가 shim 을 홈 밖 사본으로 PATH 맨 앞에 두고 합성 CLI 홈을 준다.
#    셀 CODEX_HOME 은 늘 임시 폴더다(래퍼에 닿는 호출에서 CODEX_HOME 을 지우면 격리 준비가 계정 DB 홈의 .codex 를 쓴다).
#
# ⛔ 왜: 래퍼가 늘 붙이는 `-c sandbox_mode="read-only"` 가 config 권한 프로필(default_permissions)의 경로 deny 를 덮는다(실측 09-28).
#    격리 경로는 sandbox_mode 를 빼고 프로필에 쓰기 금지를 맡긴다 — 그래서 프로필이 read-only 를 확장하는지 호출 전에 본다.
# ⛔ 옵션을 안 주고 세션 선택도 없으면 argv 에 모델·effort 가 없다(config.toml 그대로) — 기본 경로의 인자 모양을 황금값으로 고정한다.
# ⛔ Lead 세션의 GPT 모델·effort 선택(실제 세션 id · 실제 홈)이 argv 로 새면 황금값이 선택 있는 세션에서만 깨진다 — FZ_GPT_CHOICE_DIR 는 셀마다 임시 폴더다.
# ⛔ FZ_GPT_EXEC_UNDER_TEST 로 다른 판(기준 트리)의 래퍼를 같은 러너로 돌린다 — 판별력 대조용.
set -u
R="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../../.." && pwd)"
WRAP="${FZ_GPT_EXEC_UNDER_TEST:-$R/scripts/gpt-exec.sh}"
T0="$(mktemp -d)" || { echo "UNRUN  mktemp 실패"; exit 2; }
T="$(cd "$T0" && pwd -P)"; trap 'rm -rf "$T"' EXIT
. "$R/tests/fixtures/gpt/_shim/shim_env.sh" || { echo "UNRUN  공용 shim 도우미를 읽지 못했다"; exit 2; }
shim_env_setup "$T/shim" "$WRAP" || { echo "UNRUN  setup — 공용 shim 도우미 준비 실패"; exit 2; }

fail=0
ok() { echo "PASS  $1"; }
no() { echo "FAIL  $1"; fail=1; }
check() { if [ "$2" = "$3" ]; then ok "$1"; else no "$1 — 기대 '$3' · 실제 '$2'"; fi; }

mkdir -p "$T/repo"; printf '과제 본문 CP-TASK-7\n' > "$T/task.txt"
home() {   # $1=이름 · stdin=config.toml — 합성 CLI 홈(미끼 auth.json — 격리 인증 규칙은 CLI 홈의 auth.json 일반 파일만 센다)
  mkdir -p "$T/h-$1"; cat > "$T/h-$1/config.toml"; printf '{}\n' > "$T/h-$1/auth.json"
}
home good <<'EOF'
default_permissions = "iso"
model = "m"

[permissions.iso]
extends = ":read-only"

[permissions.iso.filesystem]
"/nowhere" = "deny"
EOF
home late <<'EOF'
model = "m"

[projects."/x"]
trust_level = "trusted"
default_permissions = "iso"

[permissions.iso]
extends = ":read-only"
EOF
home write <<'EOF'
default_permissions = "iso"

[permissions.iso]
extends = ":workspace-write"
EOF
home noprof <<'EOF'
default_permissions = "iso"
model = "m"
EOF

cell() {   # $1=셀 · $2=CODEX_HOME(합성 CLI 홈 — 늘 임시 폴더) · 나머지=래퍼 인자. 래퍼는 도우미 감싸개로 부른다(FZ_SHIM_* → shim 옆 지시 파일)
  local name="$1" ch="$2"; shift 2
  local d="$T/c-$name"; mkdir -p "$d"
  echo "$(shim_env_ncalls)" > "$d/calls0"
  env CODEX_HOME="$ch" FZ_GPT_CHOICE_DIR="$T/no-choice" FZ_SHIM_CAPTURE="$d/argv.json" FZ_TELEMETRY_DIR="$d/tel" bash "$SHIM_WRAP" "$@" --cd "$T/repo" --out "$d/out.txt" > "$d/stdout" 2> "$d/stderr"
  echo $? > "$d/rc"
}
# 재사용 상태 셀 — 격리 준비(prepare --profile wrapper)로 ISO 를 만들고 그 격리 config 를 stdin 의 Python 변환(text → text)으로 바꾼 뒤 래퍼를
#   FZ_GPT_ISO_STATE 로 부른다(독립 런처가 넘기는 꼴: CODEX_HOME=<ISO>/gpt-home · HOME=<ISO>/home · --cd <ISO 사본 작업 폴더>). 정리는 부른 쪽 —
#   gpt_iso.py cleanup(부모가 지금 TMPDIR 일 때만 지운다). HOME 을 바꾸는 호출의 PATH = shim 사본 + 시스템 폴더뿐(홈 아래 python3 사용자 shim 은
#   바뀐 HOME 에서 풀리지 않는다 — exit 126)
iso_cell() {   # $1=셀 · stdin=변환 본문(변수 t 를 고친다) · 나머지=래퍼 인자
  local name="$1"; shift
  local d="$T/c-$name" st iso cdi; mkdir -p "$d"
  cat > "$d/edit.py"
  echo "$(shim_env_ncalls)" > "$d/calls0"
  st="$(env CODEX_HOME="$SHIM_CLI_HOME" python3 "$R/scripts/gpt_iso.py" prepare --profile wrapper --cd "$T/repo" 2> "$d/prep.err")" \
    || { echo "?" > "$d/rc"; return; }
  iso="${st%.state.json}"
  cdi="$(python3 -c 'import json, sys; print(json.load(open(sys.argv[1], encoding="utf-8"))["cd_iso"])' "$st")" || cdi=""
  python3 - "$iso/gpt-home/config.toml" "$d/edit.py" <<'PY'
import sys
p, e = sys.argv[1:3]
t = open(p, encoding="utf-8").read()
exec(open(e, encoding="utf-8").read())
open(p, "w", encoding="utf-8").write(t)
PY
  env PATH="$SHIM_BIN:/usr/bin:/bin:/usr/sbin:/sbin" CODEX_HOME="$iso/gpt-home" HOME="$iso/home" FZ_GPT_ISO_STATE="$st" FZ_GPT_CHOICE_DIR="$T/no-choice" FZ_SHIM_CAPTURE="$d/argv.json" \
    FZ_TELEMETRY_DIR="$d/tel" bash "$SHIM_WRAP" "$@" --cd "$cdi" --out "$d/out.txt" > "$d/stdout" 2> "$d/stderr"
  echo $? > "$d/rc"
  python3 "$R/scripts/gpt_iso.py" cleanup --iso "$iso" > /dev/null 2>&1 || echo "cleanup-failed" > "$d/cleanup"
}
ncalled() { echo $(( $(shim_env_ncalls) - $(cat "$T/c-$1/calls0" 2>/dev/null || echo 0) )); }   # 셀 동안 shim 이 받은 호출 수
rc() { cat "$T/c-$1/rc" 2>/dev/null || echo "?"; }
has() {    # argv 에 문자열이 몇 번 (캡처 없으면 0)
  [ -s "$T/c-$1/argv.json" ] || { echo 0; return; }
  python3 -c 'import json,sys; print(" ".join(json.load(open(sys.argv[1], encoding="utf-8"))).count(sys.argv[2]))' "$T/c-$1/argv.json" "$2"
}
shape() {  # 경로·프롬프트를 지운 argv 모양 — 기본 경로 황금값 대조(격리 폴더 실경로 → $ISO · 프롬프트 → <prompt>)
  [ -s "$T/c-$1/argv.json" ] || { echo "-"; return; }
  python3 - "$T/c-$1/argv.json" "$T" <<'PY'
import json, re, sys
a, T = json.load(open(sys.argv[1], encoding="utf-8")), sys.argv[2]
iso = re.compile(r"/[^\s\"']*/fz-gpt-iso\.[A-Za-z0-9]{6}")
print(" ".join("<prompt>" if "CP-TASK-7" in x else iso.sub("$ISO", x).replace(T, "$T") for x in a))
PY
}

# ① 좋은 프로필 + --config-permissions → sandbox_mode · sandbox_permissions 를 넘기지 않는다 · 준 effort 는 넘긴다
cell good "$T/h-good" exec --prompt-file "$T/task.txt" --config-permissions --effort high
check "좋은 프로필: exit 0" "$(rc good)" 0
check "좋은 프로필: sandbox_mode 안 넘김" "$(has good 'sandbox_mode')" 0
check "좋은 프로필: sandbox_permissions 안 넘김" "$(has good 'sandbox_permissions')" 0
check "좋은 프로필: 준 effort 는 넘김" "$(has good 'model_reasoning_effort=high')" 1

# ①-b 같은 경로 · effort 도 세션 선택도 없음 → 모델·effort 를 넘기지 않는다(config.toml 그대로 — 래퍼에 effort 기본값이 없다)
cell goodb "$T/h-good" exec --prompt-file "$T/task.txt" --config-permissions
check "좋은 프로필 · effort 없음: exit 0" "$(rc goodb)" 0
check "좋은 프로필 · effort 없음: effort 미전달" "$(has goodb 'model_reasoning_effort')" 0
check "좋은 프로필 · effort 없음: 모델 미전달" "$(has goodb 'model=')" 0

# ② default_permissions 가 table 뒤 — CLI 홈 config 의 프로필은 이제 쓰지 않는다(모델 키만 옮긴다) → exit 0 · 세션 고정 프로필(fz-iso)로 돈다
cell late "$T/h-late" exec --prompt-file "$T/task.txt" --config-permissions
check "CLI 홈 config table 뒤 default_permissions: 무시 · exit 0" "$(rc late)" 0
check "CLI 홈 config table 뒤 default_permissions: 세션 고정 프로필 fz-iso" "$(has late 'default_permissions="fz-iso"')" 1
# ②' 같은 꼴(default_permissions 가 table 뒤)을 격리 config 에 둔 재사용 상태 → 앞 table 의 키가 된다(S11 ⑦ R11) → 사전 게이트 7 · exit 11
iso_cell isolate exec --prompt-file "$T/task.txt" --config-permissions <<'PY'
import re
t = re.sub(r'(?m)^default_permissions = "fz-iso"\n', "", t, count=1) + '\ndefault_permissions = "fz-iso"\n'
PY
check "격리 config table 뒤 default_permissions: exit 11" "$(rc isolate)" 11
check "격리 config table 뒤 default_permissions: CLI 미호출" "$(ncalled isolate)" 0
check "격리 config table 뒤 default_permissions: 사전 게이트 7(GPT-ISO(profile))" "$(grep -c 'GPT-ISO(profile)' "$T/c-isolate/stderr" 2>/dev/null)" 1

# ③ 프로필이 read-only 를 확장하지 않는다(workspace-write) — CLI 홈 config 의 것은 무시 → exit 0
cell write "$T/h-write" exec --prompt-file "$T/task.txt" --config-permissions
check "CLI 홈 config 쓰기 가능 프로필: 무시 · exit 0" "$(rc write)" 0
check "CLI 홈 config 쓰기 가능 프로필: workspace-write 미전달" "$(has write 'workspace-write')" 0
# ③' 격리 config 프로필에 extends(workspace-write — 쓰기 금지가 사라진다) → 사전 게이트 7 · exit 11
iso_cell iwrite exec --prompt-file "$T/task.txt" --config-permissions <<'PY'
t = t.replace("[permissions.fz-iso.filesystem]\n", '[permissions.fz-iso.filesystem]\n"/nowhere" = "write"\n', 1)
t += '\n[permissions.fz-iso]\nextends = ":workspace-write"\n'
PY
check "격리 config 쓰기 가능 프로필: exit 11" "$(rc iwrite)" 11
check "격리 config 쓰기 가능 프로필: CLI 미호출" "$(ncalled iwrite)" 0
check "격리 config 쓰기 가능 프로필: 사전 게이트 7(GPT-ISO(profile))" "$(grep -c 'GPT-ISO(profile)' "$T/c-iwrite/stderr" 2>/dev/null)" 1

# ④ default_permissions 가 가리키는 [permissions.X] 표가 없다 — CLI 홈 config 의 것은 무시 → exit 0
cell noprof "$T/h-noprof" exec --prompt-file "$T/task.txt" --config-permissions
check "CLI 홈 config 프로필 표 없음: 무시 · exit 0" "$(rc noprof)" 0
# ④' 격리 config 에 세션 고정 프로필의 filesystem 표가 없다 → 사전 게이트 7 · exit 11
iso_cell inoprof exec --prompt-file "$T/task.txt" --config-permissions <<'PY'
import re
t = re.sub(r"(?ms)^\[permissions\.fz-iso\.filesystem\]\n.*?(?=^\[|\Z)", "", t, count=1)
PY
check "격리 config 프로필 표 없음: exit 11" "$(rc inoprof)" 11
check "격리 config 프로필 표 없음: CLI 미호출" "$(ncalled inoprof)" 0
check "격리 config 프로필 표 없음: 사전 게이트 7(GPT-ISO(profile))" "$(grep -c 'GPT-ISO(profile)' "$T/c-inoprof/stderr" 2>/dev/null)" 1

# ⑤ CLI 홈에 인증 파일이 없다(빈 합성 CLI 홈) → 어느 인증을 믿을지 모른다 → exit 18 GPT-OFF '격리 인증 파일 없음' · CLI 미호출
#    (옛 셀은 CODEX_HOME 을 지워 11 을 봤다. 지금 CODEX_HOME 이 없으면 격리 준비가 계정 DB 홈의 .codex — 실제 CLI 홈 — 를 쓰므로 시험이 지우지 않는다)
mkdir -p "$T/h-empty"
cell nohome "$T/h-empty" exec --prompt-file "$T/task.txt" --config-permissions
check "CLI 홈 인증 파일 없음: exit 18" "$(rc nohome)" 18
check "CLI 홈 인증 파일 없음: GPT-OFF 사유" "$(grep -c 'GPT-OFF: 격리 인증 파일 없음' "$T/c-nohome/stderr" 2>/dev/null)" 1
check "CLI 홈 인증 파일 없음: CLI 미호출" "$(ncalled nohome)" 0

# ⑥ 옵션 없음 · 세션 선택 없음 → 기본 경로 인자 모양(황금값). 2026-09-28 bc7779a 래퍼와 바이트 대조 뒤 고정했고, effort 기본값을 없애면서
#    model_reasoning_effort 두 원소만 뺐다. F-1217 격리에서 sandbox_mode · sandbox_permissions(disk-full-read) 를 빼고(프로필이 맡는다) 세션 고정
#    default_permissions 를 넣었으며 -C · -o 가 격리 폴더 자리다($ISO)
cell plain "$T/h-good" exec --prompt-file "$T/task.txt"
check "옵션 없음: exit 0" "$(rc plain)" 0
check "옵션 없음: 인자 모양(모델·effort 미전달)" "$(shape plain)" \
  'exec -C $ISO/w -c default_permissions="fz-iso" -c shell_environment_policy.ignore_default_excludes=false -c shell_environment_policy.exclude=["*PASS*","*CREDENTIAL*","*AUTH*"] --skip-git-repo-check -o $ISO/io/out -- <prompt>'

# 증인 — 이 러너의 CLI 호출은 전부 shim 사본이 받았다(exit 0 셀 수 = good · goodb · late · write · noprof · plain)
check "shim 사본 호출 수(실제 CLI 아님)" "$(shim_env_ncalls)" 6
check "재사용 상태 셀 격리 폴더 정리(gpt_iso.py cleanup)" "$(ls "$T"/c-*/cleanup 2>/dev/null | grep -c .)" 0

echo
[ "$fail" -eq 0 ] && echo "config-permissions: 전건 통과" || echo "config-permissions: 실패 있음"
exit "$fail"
