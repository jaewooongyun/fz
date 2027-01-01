#!/bin/bash
# @slow: 호출마다 래퍼를 실제로 돌려 남긴 행을 읽는다
# spawn 감사 러너 — 래퍼 scripts/gpt-exec.sh 가 호출마다 gpt-calls.tsv 에 남기는 행(관측 전용)을 가짜 CLI(../_shim/codex)로 본다.
# rollout 은 CLI 0.159.2 형식으로 만든다(R-G1 S1 실측): spawn = function_call spawn_agent · 자식 결과 = 수신자 /root 의 agent_message ·
# 토큰 = token_count 누적값 · 자식 rollout = session_meta.parent_thread_id 가 부모 세션인 별도 파일 · resume 은 부모 파일에 이어 쓴다.
#
# ⛔ 실제 GPT CLI · 네트워크 · 사용자 홈을 쓰지 않는다 — PATH 앞에 공용 도우미(../_shim/shim_env.sh)의 홈 밖 shim 사본, HOME · CODEX_HOME(합성 미끼 인증) · 텔레메트리 폴더는 임시 폴더.
# rollout 조각의 turn_context 는 래퍼 사후 송신 스캔(격리 계약)이 읽는 꼴(허용 목록 권한 프로필 · cwd 가 격리 폴더 안)이다 — 격리 폴더 자리는 호출 때 정해져 FIFO 작성자가 채운다.
# ⛔ '?' 는 측정 불가다 — rollout 이 없거나 모양을 모르는 호출을 0 으로 쓰면 '하위 에이전트 없음' 으로 읽힌다(AC-4 · XE-20).
#
# 셀 — 줄 형식 `PASS|FAIL  [<id>] <설명>` (게이트가 id 마다 PASS 정확히 1줄을 센다)
#   spawn-2             exec · spawn 2 · 자식 결과 2 · 자식 rollout 2 → spawn=2 · child_results=2 · tokens = 부모 + 자식 합
#   spawn-0             exec · turn_context 만 · spawn 없음 → spawn=0 · child_results=0 · tokens = 부모
#   no-rollout          exec · 빈 rollout(turn 문맥 없음 — 사후 송신 스캔 불가) → exit 12 · '?' 셋
#   corrupt-rollout     exec · rollout 이 JSON 이 아니다 → exit 12 · '?' 셋
#   exit-10             사용법 거부(exec 에 --prompt-file 없음) → 행 있음 · exit 10 · '?' 셋
#   exit-12             CLI 실패(shim 은 한 turn 짜리 기본 rollout 을 남긴다) → 행 있음 · exit 12 · spawn 0 · child_results 0 · tokens ?
#   ephemeral           --ephemeral → rollout 이 있어도 '?' 셋
#   resume-incremental  부모 exec(spawn 2 · 토큰 1000) → resume 이 같은 파일에 spawn 0 · 누적 1600 을 이어 씀 → resume 행 spawn=0 · tokens=600
#   gate-attempt-row    정문이 정책 플래그로 거부(10) → origin=gate 행 · label = kind · exit 10
#   call-id-unique      모든 행에 call_id 가 있고 서로 다르다
#   label-from-gate     정문 경유 verify → 래퍼 행 label=verify · origin=wrapper · 정문 행 없음
#   idle-source         FZ_GPT_IDLE_SEC=7 → 7 · env / 미설정 → 900 · default
#   tsv9-unchanged      gpt-skill-usage.tsv 행은 9열 그대로(새 행은 별도 파일)
#   exit-unchanged      셀들의 래퍼 exit 이 계약 그대로(0 · 10 · 12)
#   fifo-one-copy       조각 작성자는 열기 한 번에 한 벌 — 읽는 쪽이 첫 조각 뒤 늦게 다시 읽어도(부하) 두 벌째가 없다
# exit: 0 전건 통과 · 1 셀 FAIL · 3 준비 실패
# usage: run.sh [--tree <플러그인 루트>]
set -u
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)" || { echo "SETUP 러너 위치를 풀지 못했다"; exit 3; }
R="$(cd "$HERE/../../../.." && pwd)" || { echo "SETUP 트리 루트를 풀지 못했다"; exit 3; }
while [ $# -gt 0 ]; do
  case "$1" in
    --tree) [ $# -ge 2 ] || { echo "SETUP --tree 에 경로가 없다"; exit 3; }
            R="$(cd "$2" 2>/dev/null && pwd)" || { echo "SETUP --tree 경로 없음: $2"; exit 3; }; shift 2 ;;
    *) echo "SETUP 알 수 없는 인자: $1"; exit 3 ;;
  esac
done
WRAP="$R/scripts/gpt-exec.sh" GATE="$R/scripts/gpt-call.sh"
[ -f "$WRAP" ] && [ -f "$GATE" ] || { echo "SETUP 래퍼 · 정문 없음: $R"; exit 3; }
T="$(mktemp -d "${TMPDIR:-/tmp}/fz-spawn-audit.XXXXXX")" || { echo "SETUP 임시 폴더"; exit 3; }
[ -d "$T" ] || { echo "SETUP 임시 폴더"; exit 3; }
trap 'rm -rf "$T"' EXIT
mkdir -p "$T/repo" "$T/home" "$T/rolls" && git -C "$T/repo" init -q && echo "task" > "$T/p.txt" || { echo "SETUP 작업 폴더"; exit 3; }
# 공용 shim 도우미 — 홈 밖 shim 사본(PATH 맨 앞) · 합성 CLI 홈 · 로컬 자동 로드 표 · 래퍼 감싸개. 저장소가 홈 아래라 저장소 안 shim 은 래퍼가 11 cli-under-home 으로 닫는다.
#   래퍼 · 정문은 CLI 를 env -i 허용 목록으로 띄워 FZ_SHIM_* 가 shim 에 닿지 않는다 — 감싸개(SHIM_WRAP)가 부를 때의 FZ_SHIM_* 를 shim 옆 지시 파일에 쓰고 대상을 부른다
#   (정문은 SHIM_WRAP_TARGET=<정문>). 셀은 순서대로 돈다 — 지시 파일이 shim 사본 하나다
. "$HERE/../_shim/shim_env.sh" || { echo "SETUP 공용 shim 도우미를 읽지 못했다"; exit 3; }
shim_env_setup "$T/shim" "$WRAP" || { echo "SETUP 공용 shim 도우미 준비 실패"; exit 3; }
WRAP_SRC="$WRAP"; WRAP="$SHIM_WRAP"
# 셀 HOME 이 임시 폴더라 호출자 PATH 의 $HOME 기준 python3 실행기(버전 관리자 shim)가 임시 홈 아래로 풀려 깨진다 — 이 러너를 돌리는 인터프리터를 가리키는 python3 를 앞에 둔다
mkdir -p "$T/pybin" && printf '#!/bin/sh\nexec %q "$@"\n' "$(python3 -c 'import os, sys; print(os.path.realpath(sys.executable))')" > "$T/pybin/python3" && chmod 755 "$T/pybin/python3" \
  || { echo "SETUP python3 고정"; exit 3; }
fail=0
ok() { echo "PASS  [$1] $2"; }
no() { echo "FAIL  [$1] $2"; fail=1; }

# rollout 조각 — 줄 단위 jsonl
python3 - "$T/rolls" <<'PY' || { echo "SETUP rollout 조각"; exit 3; }
import json, os, sys
d = sys.argv[1]
J = lambda rows: "".join(json.dumps(r) + "\n" for r in rows)
meta = lambda sid, **kw: {"type": "session_meta", "payload": dict({"id": sid}, **kw)}
# turn_context 는 래퍼 사후 송신 스캔이 판독한다(주 rollout 도 하위 rollout 도 각자 — 하위에 없으면 스캔을 못 돌려 12) — cwd 가 격리 폴더(ISO) 안이고 권한 프로필이 허용 목록 꼴(:minimal read · ISO read · 망 끔)이어야 한다.
#   ISO 는 래퍼가 호출 때 만든다(fz-gpt-iso.XXXXXX) — 미리 쓴 조각에 그 자리를 적을 수 없어 @CD@ · @ISO@ 자리표를 두고, 아래 roll_writer 가 shim 이 조각을
#   열 때 격리 상태 파일(ISO · cwd 사본)의 값으로 채운다
tc = {"type": "turn_context", "payload": {"cwd": "@CD@", "multi_agent_version": "v2", "permission_profile": {
    "type": "managed", "file_system": {"type": "restricted", "entries": [
        {"path": {"type": "special", "value": {"kind": "minimal"}}, "access": "read"}, {"path": {"type": "path", "path": "@ISO@"}, "access": "read"}]},
    "network": {"enabled": False}}}}
spawn = {"type": "response_item", "payload": {"type": "function_call", "name": "spawn_agent", "arguments": "{}"}}
kid_msg = {"type": "response_item", "payload": {"type": "agent_message", "recipient": "/root", "author": "/root/agent-1"}}
tok = lambda n: {"type": "event_msg", "payload": {"type": "token_count", "info": {"total_token_usage": {"total_tokens": n}}}}
# 세션 ID 는 누수 규칙 정본의 합성 목록(SYNTHETIC_SESSION_IDS) 값만 글자 그대로 쓴다(캡처 ID 감사가 이 파일도 본다). 셀마다 CLI 홈
#   (rollout 폴더)이 따로라 셀 사이에는 값이 겹쳐도 된다 — 한 셀 안의 부모 · 자식만 서로 다르다. 가짜 CLI 의 기본값(1111…)은 쓰지 않는다 — 세션 ID 를
#   주지 않는 셀(no-rollout · corrupt-rollout)과 갈리지 않게
S2, S0, SR, SE = ("00000000-0000-7000-8000-000000000001", "00000000-0000-7000-8000-000000000002",
                  "00000000-0000-7000-8000-000000000003", "00000000-0000-7000-8000-000000000004")
files = {
    "spawn2.jsonl": [meta(S2), tc, spawn, spawn, kid_msg, kid_msg, tok(1000)],
    "spawn2-kid1.jsonl": [meta("00000000-0000-7000-8000-000000000002", parent_thread_id=S2, source={"subagent": {"thread_spawn": {}}}), tc, tok(300)],
    "spawn2-kid2.jsonl": [meta("00000000-0000-7000-8000-000000000003", parent_thread_id=S2, source={"subagent": {"thread_spawn": {}}}), tc, tok(200)],
    "spawn0.jsonl": [meta(S0), tc, tok(500)],
    "parent.jsonl": [meta(SR), tc, spawn, spawn, kid_msg, kid_msg, tok(1000)],
    "resume-part.jsonl": [tc, tok(1600)],
    "eph.jsonl": [meta(SE), tc, spawn, tok(10)],
}
SK, KK = "00000000-0000-7000-8000-000000000011", "00000000-0000-7000-8000-000000000001"
kmeta = meta(KK, parent_thread_id=SK, source={"subagent": {"thread_spawn": {}}})
at = lambda r, ts: dict(r, timestamp=ts)
files.update({
    "pk-parent.jsonl": [meta(SK), tc, spawn, kid_msg, tok(1000)],
    "pk-kid-v1.jsonl": [kmeta, tc, tok(300)],
    "pk-kid-v2.jsonl": [at(kmeta, "2000-01-01T00:00:00.000Z"), tc, at(tok(300), "2000-01-01T00:00:01.000Z"), at(tok(450), "2099-01-01T00:00:00.000Z")],
    "pk-resume.jsonl": [tc, tok(1600)],
})
for n, rows in files.items():
    open(os.path.join(d, n), "w").write(J(rows))
open(os.path.join(d, "corrupt.jsonl"), "w").write("not json\n{\"type\": \n")
open(os.path.join(d, "empty.jsonl"), "w").write("")
PY

ENVB=(env -u FZ_GPT_IDLE_SEC -u FZ_GPT_CALL_ID -u FZ_GPT_CALL_LABEL "PATH=$T/pybin:$PATH" "HOME=$T/home" "FZ_GPT_CHOICE_DIR=$T/no-choice")
# rollout 조각 작성자 — 래퍼가 CLI 를 띄우면 shim 이 FZ_SHIM_SESSION_ROLLOUT 을 열어 읽는다. 그 자리를 FIFO 로 두고, 열릴 때 조각의 @CD@ · @ISO@ 를 이 호출의
#   격리 상태 파일(TMPDIR 안 fz-gpt-iso.XXXXXX.state.json · 가장 최근 것)의 cd_iso · iso 로 바꿔 쓴다. 작성자는 프로세스 하나다(열기에서 막혀 있어도 kill 로 끝난다)
roll_writer() {   # $1 = FIFO · $2 = 격리 폴더 부모(셀 TMPDIR) · $3 = 조각 파일
  exec python3 - "$@" <<'PY'
import glob, json, os, sys, time
fifo, parent, frag = sys.argv[1:4]
body = open(frag, encoding="utf-8").read()
while True:
    fd = os.open(fifo, os.O_WRONLY)   # shim 의 cat 이 열 때까지 막힌다
    sts = sorted(glob.glob(os.path.join(parent, "fz-gpt-iso.??????.state.json")), key=os.path.getmtime)
    try:
        s = json.load(open(sts[-1], encoding="utf-8")) if sts else {}
    except (OSError, ValueError):
        s = {}
    iso, cd = s.get("iso") or "/nonexistent-iso", s.get("cd_iso") or "/nonexistent-iso"
    os.write(fd, body.replace("@CD@", cd).replace("@ISO@", iso).encode("utf-8"))
    os.close(fd)
    # 읽는 쪽(shim 의 cat)이 닫을 때까지 기다린다 — 닫자마자 다시 열면 아직 EOF 를 못 본 같은 cat 이 한 벌을 더 읽는다(부하에서 rollout 두 배)
    while True:
        try:
            os.close(os.open(fifo, os.O_WRONLY | os.O_NONBLOCK))   # 읽는 쪽이 없으면 ENXIO
        except OSError:
            break
        time.sleep(0.01)
PY
}
run() {   # $1 = cell dir name, rest = env assignments then -- then wrapper args → prints exit
  local c="$1"; shift; local envs=() wp="" wps="" e
  mkdir -p "$T/c/$c/tel" "$T/c/$c/ch" "$T/c/$c/tmp"
  while [ $# -gt 0 ] && [ "$1" != "--" ]; do
    case "$1" in
      FZ_SHIM_CHILD_ROLLOUTS=*) local kl="" kf   # 하위 rollout 도 shim 이 cp 로 읽는다 — 조각마다 FIFO 하나 · 작성자 하나
                                for kf in $(printf '%s' "${1#*=}" | tr ',' ' '); do
                                  e="$T/c/$c/child.fifo.$RANDOM"; mkfifo "$e" || { echo SETUP-FIFO >&2; exit 3; }
                                  roll_writer "$e" "$T/c/$c/tmp" "$kf" > /dev/null 2>&1 & wps="$wps $!"; kl="${kl:+$kl,}$e"
                                done; envs+=("FZ_SHIM_CHILD_ROLLOUTS=$kl") ;;
      FZ_SHIM_SESSION_ROLLOUT=*) e="$T/c/$c/session.fifo.$RANDOM"; mkfifo "$e" || { echo SETUP-FIFO >&2; exit 3; }
                                 roll_writer "$e" "$T/c/$c/tmp" "${1#*=}" > /dev/null 2>&1 & wps="$wps $!"; envs+=("FZ_SHIM_SESSION_ROLLOUT=$e") ;;
      *) envs+=("$1") ;;
    esac
    shift
  done; shift
  [ -e "$T/c/$c/ch/auth.json" ] || cp "$SHIM_CLI_HOME/auth.json" "$SHIM_CLI_HOME/config.toml" "$T/c/$c/ch/"   # 합성 CLI 홈(미끼 인증) — 셀마다 따로(rollout 폴더도 셀 것)
  "${ENVB[@]}" "CODEX_HOME=$T/c/$c/ch" "TMPDIR=$T/c/$c/tmp" "FZ_TELEMETRY_DIR=$T/c/$c/tel" ${envs[@]+"${envs[@]}"} bash "$@" > "$T/c/$c/out" 2> "$T/c/$c/err"
  local rc=$?
  for wp in $wps; do kill "$wp" 2>/dev/null; wait "$wp" 2>/dev/null; done
  echo $rc
}
row() {   # $1 = cell → the gpt-calls.tsv rows (13 columns)
  cat "$T/c/$1/tel/gpt-calls.tsv" 2>/dev/null
}
col() { printf '%s\n' "$1" | awk -F'\t' -v n="$2" '{print $n}'; }   # $1 = one row · $2 = column number
spec() {   # $1 = id · $2 = row · $3 = want "spawn kids tokens" · $4 = want exit
  local s; s="$(col "$2" 7) $(col "$2" 8) $(col "$2" 9)"
  if [ "$(printf '%s\n' "$2" | grep -c .)" = "1" ] && [ "$(printf '%s' "$2" | awk -F'\t' '{print NF}')" = "13" ] && [ "$s" = "$3" ] && [ "$(col "$2" 12)" = "$4" ]; then
    ok "$1" "spawn · child_results · tokens = $s · exit $4"
  else
    no "$1" "기대 '$3' exit $4 — 행: $(printf '%s' "$2" | tr '\t' '|')"
  fi
}
EX=()   # exit 기록 — exit-unchanged

rc=$(run s2 "FZ_SHIM_SESSION_ID=00000000-0000-7000-8000-000000000001" "FZ_SHIM_SESSION_ROLLOUT=$T/rolls/spawn2.jsonl" \
       "FZ_SHIM_CHILD_ROLLOUTS=$T/rolls/spawn2-kid1.jsonl,$T/rolls/spawn2-kid2.jsonl" -- "$WRAP" exec --cd "$T/repo" --out "$T/c/s2/o.txt" --prompt-file "$T/p.txt"); EX+=("$rc:0")
spec spawn-2 "$(row s2)" "2 2 1500" 0
rc=$(run s0 "FZ_SHIM_SESSION_ID=00000000-0000-7000-8000-000000000002" "FZ_SHIM_SESSION_ROLLOUT=$T/rolls/spawn0.jsonl" -- "$WRAP" exec --cd "$T/repo" --out "$T/c/s0/o.txt" --prompt-file "$T/p.txt"); EX+=("$rc:0")
spec spawn-0 "$(row s0)" "0 0 500" 0
# 래퍼는 이제 rollout 이 없거나(빈 rollout = turn 문맥 없음) 판독할 수 없으면 사후 송신 스캔을 못 돌려 12 GPT-LEAK-UNCHECKED 로 닫는다(옛 계약: rollout 이 없어도 exit 0 · 행만 '?')
rc=$(run nr "FZ_SHIM_SESSION_ROLLOUT=$T/rolls/empty.jsonl" -- "$WRAP" exec --cd "$T/repo" --out "$T/c/nr/o.txt" --prompt-file "$T/p.txt"); EX+=("$rc:12")
spec no-rollout "$(row nr)" "? ? ?" 12
grep -q 'GPT-LEAK-UNCHECKED' "$T/c/nr/err" || no no-rollout "exit 12 가 GPT-LEAK-UNCHECKED 가 아니다: $(tail -1 "$T/c/nr/err" | cut -c1-160)"
rc=$(run cr "FZ_SHIM_SESSION_ROLLOUT=$T/rolls/corrupt.jsonl" -- "$WRAP" exec --cd "$T/repo" --out "$T/c/cr/o.txt" --prompt-file "$T/p.txt"); EX+=("$rc:12")   # 모양을 모르는 rollout = 스캔 불가 → 12 (행은 '?' 셋)
spec corrupt-rollout "$(row cr)" "? ? ?" 12
rc=$(run e10 -- "$WRAP" exec --cd "$T/repo" --out "$T/c/e10/o.txt"); EX+=("$rc:10")
spec exit-10 "$(row e10)" "? ? ?" 10
rc=$(run e12 "FZ_SHIM_EXIT=1" -- "$WRAP" exec --cd "$T/repo" --out "$T/c/e12/o.txt" --prompt-file "$T/p.txt"); EX+=("$rc:12")
# shim 은 실패 전에 한 turn 짜리 기본 rollout(turn 문맥 · spawn 없음 · token_count 없음)을 남긴다 → 하위 에이전트는 잰 값 0 · 토큰만 '?'
spec exit-12 "$(row e12)" "0 0 ?" 12
rc=$(run eph "FZ_SHIM_SESSION_ID=00000000-0000-7000-8000-000000000004" "FZ_SHIM_SESSION_ROLLOUT=$T/rolls/eph.jsonl" -- "$WRAP" exec --cd "$T/repo" --out "$T/c/eph/o.txt" --prompt-file "$T/p.txt" --ephemeral); EX+=("$rc:0")
spec ephemeral "$(row eph)" "? ? ?" 0

# resume — 같은 CODEX_HOME · 같은 텔레메트리 폴더에서 부모 exec 뒤 resume
SR=00000000-0000-7000-8000-000000000003
rc=$(run rs "FZ_SHIM_SESSION_ID=$SR" "FZ_SHIM_SESSION_ROLLOUT=$T/rolls/parent.jsonl" -- "$WRAP" exec --cd "$T/repo" --out "$T/c/rs/o.txt" --prompt-file "$T/p.txt"); EX+=("$rc:0")
rc=$(run rs "FZ_SHIM_SESSION_ID=$SR" "FZ_SHIM_SESSION_ROLLOUT=$T/rolls/resume-part.jsonl" -- "$WRAP" resume --cd "$T/repo" --out "$T/c/rs/o2.txt" --prompt-file "$T/p.txt" --session-file "$T/c/rs/o.txt.session"); EX+=("$rc:0")
r_rows="$(row rs)"
spec resume-incremental "$(printf '%s\n' "$r_rows" | awk -F'\t' '$5=="resume"')" "0 0 600" 0
# 부모 exec 는 spawn 2 인데 자식 rollout 이 없다 — 토큰은 '?' 다(부모만 적으면 합을 과소 집계한다)
[ "$(printf '%s\n' "$r_rows" | awk -F'\t' '$5=="exec"{print $7" "$9}')" = "2 ?" ] || no resume-incremental "부모 행이 spawn 2 · tokens ? 가 아니다"
# 앞 exec 가 만든 자식이 resume 중에 300 → 450 — 자식은 증분 150 만 (누적 450 이 아니다) · 부모 증분 600 과 합쳐 750
SK=00000000-0000-7000-8000-000000000011
rc=$(run pk "FZ_SHIM_SESSION_ID=$SK" "FZ_SHIM_SESSION_ROLLOUT=$T/rolls/pk-parent.jsonl" "FZ_SHIM_CHILD_ROLLOUTS=$T/rolls/pk-kid-v1.jsonl" -- "$WRAP" exec --cd "$T/repo" --out "$T/c/pk/o.txt" --prompt-file "$T/p.txt"); EX+=("$rc:0")
rc=$(run pk "FZ_SHIM_SESSION_ID=$SK" "FZ_SHIM_SESSION_ROLLOUT=$T/rolls/pk-resume.jsonl" "FZ_SHIM_CHILD_ROLLOUTS=$T/rolls/pk-kid-v2.jsonl" -- "$WRAP" resume --cd "$T/repo" --out "$T/c/pk/o2.txt" --prompt-file "$T/p.txt" --session-file "$T/c/pk/o.txt.session"); EX+=("$rc:0")
spec resume-child-increment "$(row pk | awk -F'\t' '$5=="resume"')" "0 0 750" 0

# 정문 — 거부(정책 플래그)와 정상 경유
rc=$(run ga "SHIM_WRAP_TARGET=$GATE" -- "$WRAP" verify --cd "$T/repo" --out "$T/c/ga/o.json" --prompt-file "$T/p.txt" --schema x.json)
g="$(row ga)"
if [ "$rc" = "10" ] && [ "$(printf '%s\n' "$g" | grep -c .)" = "1" ] && [ "$(col "$g" 13)" = "gate" ] && [ "$(col "$g" 4)" = "verify" ] && [ "$(col "$g" 12)" = "10" ]; then
  ok gate-attempt-row "정문 거부 → origin=gate · label=verify · exit 10"
else no gate-attempt-row "rc=$rc 행: $(printf '%s' "$g" | tr '\t' '|')"; fi
rc=$(run gl "FZ_SHIM_OUTPUT={\"schemaVersion\":\"1.1\",\"verdict\":\"approved\",\"issues\":[]}" "SHIM_WRAP_TARGET=$GATE" -- "$WRAP" verify --cd "$T/repo" --out "$T/c/gl/o.json" --prompt-file "$T/p.txt")
g="$(row gl)"
if [ "$(printf '%s\n' "$g" | grep -c .)" = "1" ] && [ "$(col "$g" 4)" = "verify" ] && [ "$(col "$g" 13)" = "wrapper" ]; then
  ok label-from-gate "정문 경유 → 래퍼 행 하나 · label=verify (exit $rc)"
else no label-from-gate "rc=$rc 행: $(printf '%s' "$g" | tr '\t' '|')"; fi
# 정문을 지난 독립 kind 를 런처가 래퍼 전에 거부(규칙 레코드를 원문 색인 자리에) — 래퍼 행이 없으니 정문이 행을 남긴다
printf 'diff --git a/x b/x\n' > "$T/d.patch"; printf '{"rules": [], "axes": {}}\n' > "$T/rules.json"
# ⛔ 합성 인증 파일을 둔다 — 없으면 런처가 입력 게이트 전에 GPT 미사용(18 · 로그인 필요)으로 끝나 이 셀이 보는 입력 거부(11)에 닿지 않는다
mkdir -p "$T/c/lr/ch"; printf '{}\n' > "$T/c/lr/ch/auth.json"
rc=$(run lr "SHIM_WRAP_TARGET=$GATE" -- "$WRAP" independent-review --diff "$T/d.patch" --arm gpt --run-id r1 --out-dir "$T/c/lr/od" --rules-index "$T/rules.json")
g="$(row lr)"
if [ "$rc" = "11" ] && grep -q -- '--rules-index 에 규칙 레코드' "$T/c/lr/err" && [ "$(printf '%s\n' "$g" | grep -c .)" = "1" ] && [ "$(col "$g" 13)" = "gate" ] && [ "$(col "$g" 4)" = "independent-review" ] && [ "$(col "$g" 12)" = "11" ]; then
  ok launcher-refusal-row "런처 거부(래퍼 전) → 정문 행 하나 · label=independent-review · exit 11"
else no launcher-refusal-row "rc=$rc 행: $(printf '%s' "$g" | tr '\t' '|') · err: $(tail -c 200 "$T/c/lr/err")"; fi

# idle 출처
run ie "FZ_GPT_IDLE_SEC=7" -- "$WRAP" exec --cd "$T/repo" --out "$T/c/ie/o.txt" --prompt-file "$T/p.txt" > /dev/null
run idf -- "$WRAP" exec --cd "$T/repo" --out "$T/c/idf/o.txt" --prompt-file "$T/p.txt" > /dev/null
a="$(row ie)"; b="$(row idf)"
if [ "$(col "$a" 10) $(col "$a" 11)" = "7 env" ] && [ "$(col "$b" 10) $(col "$b" 11)" = "900 default" ]; then ok idle-source "env 7 · default 900"
else no idle-source "env='$(col "$a" 10) $(col "$a" 11)' default='$(col "$b" 10) $(col "$b" 11)'"; fi

# 9열 텔레메트리 — 역할 라벨이 있는 호출만 쓴다
run t9 -- "$WRAP" exec --cd "$T/repo" --out "$T/c/t9/o.txt" --prompt-file "$T/p.txt" --gpt-skill reviewer > /dev/null
n9="$(awk -F'\t' '{print NF}' "$T/c/t9/tel/gpt-skill-usage.tsv" 2>/dev/null | sort -u | tr '\n' ' ')"
if [ "$n9" = "9 " ] && [ "$(grep -c . "$T/c/t9/tel/gpt-skill-usage.tsv")" = "1" ] && [ "$(row t9 | grep -c .)" = "1" ]; then ok tsv9-unchanged "gpt-skill-usage.tsv 9열 1행 · 새 행은 gpt-calls.tsv"
else no tsv9-unchanged "열 수='$n9'"; fi

# call_id — 모든 셀의 행
ids="$(cat "$T"/c/*/tel/gpt-calls.tsv | awk -F'\t' '{print $3}')"
if [ -n "$ids" ] && ! printf '%s\n' "$ids" | grep -qx '' && [ "$(printf '%s\n' "$ids" | sort | uniq -d | grep -c .)" = "0" ]; then
  ok call-id-unique "$(printf '%s\n' "$ids" | grep -c .) 행 · 중복 0"
else no call-id-unique "빈 값 또는 중복"; fi

bad=""; for e in "${EX[@]}"; do [ "${e%%:*}" = "${e##*:}" ] || bad="$bad $e"; done
[ -z "$bad" ] && ok exit-unchanged "래퍼 exit ${#EX[@]}건 계약 그대로" || no exit-unchanged "실제:기대 =$bad"

fifo_copies() {   # $1=FIFO $2=표지 → 느린 읽는 쪽(첫 조각을 읽고 0.3초 뒤 다시 · 2초 상한)이 받은 표지 수
  python3 - "$1" "$2" <<'PY'
import os, select, sys, time
fd = os.open(sys.argv[1], os.O_RDONLY)
b = os.read(fd, 1 << 16)
time.sleep(0.3)
end = time.time() + 2
while time.time() < end:
    r, _, _ = select.select([fd], [], [], max(0.0, end - time.time()))
    c = os.read(fd, 1 << 16) if r else b""
    if not c:
        break
    b += c
print(b.count(sys.argv[2].encode()))
PY
}
mkfifo "$T/one.fifo" || { echo "SETUP FIFO"; exit 3; }
printf 'FZONE @ISO@\n' > "$T/one.frag"
roll_writer "$T/one.fifo" "$T/no-iso" "$T/one.frag" > /dev/null 2>&1 & ow=$!
n="$(fifo_copies "$T/one.fifo" FZONE)"
kill "$ow" 2>/dev/null; wait "$ow" 2>/dev/null
[ "$n" = 1 ] && ok fifo-one-copy "느린 읽는 쪽도 한 벌" || no fifo-one-copy "느린 읽는 쪽이 ${n:-?} 벌을 받았다(닫자마자 다시 열면 두 벌 이상)"

[ "$fail" = 0 ] && { echo "spawn-audit: 전건 통과"; exit 0; }
echo "spawn-audit: FAIL"; exit 1
