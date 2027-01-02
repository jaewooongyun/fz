#!/bin/bash
# GPT 정문의 공통 인자 — --artifact · --work-dir · --recall (F-1412)
#
# 왜: 값을 명령 앞의 환경 변수로 넘기던 꼴은 사전 승인 규칙으로 좁힐 수 없다. 정문이 같은 값을 종류 뒤 인자로 받는다.
# 실제 정문 · resolver · 라운드 판정기로 돈다. 어댑터(gpt-exec.sh)만 받은 env 와 argv 를 적는 대역이라 GPT 를 부르지 않는다.
# 셀:
#   f1412-args-become-env     인자 셋이 env 로 어댑터까지 간다 · 함께 준 env 보다 인자가 이긴다 · 라운드 원장이 인자의 폴더에 선다 · 값이 빠지면 10
#   f1412-args-not-passed-on  어댑터의 argv 가 인자 없이 부른 것과 같다(띄어쓰기가 든 값 · 인자 자리 셋)
#   f1412-env-still-read      env 로만 준 값도 그대로 간다
#   f1412-value-is-not-a-flag 다른 인자의 값이 공통 인자와 같은 글자여도 값으로 남는다(일반 · 독립 종류)
#   f1412-missing-value-clears-old  공통 인자의 값이 빠진 호출도 옛 판정 파일과 세션 파일을 지운다 · 교차 확인이면 감사가 댄 격리 폴더도 치운다
# 출력: 셀마다 `<셀>: PASS|FAIL <이유>` · exit 0 모두 통과 · 1 실패 · 2 준비 실패
set -u
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../../.." && pwd)"
T="$(mktemp -d "${TMPDIR:-/tmp}/fz-call-args.XXXXXX")" || exit 2
trap 'rm -rf "$T"' EXIT
mkdir -p "$T/p" "$T/repo" "$T/home" "$T/work a" "$T/other" && cp -R "$ROOT/scripts" "$ROOT/schemas" "$ROOT/gpt-skills" "$T/p/" && echo P > "$T/prompt.md" \
  && git -C "$T/repo" init -q || { echo "SETUP 사본 준비 실패"; exit 2; }
cat > "$T/p/scripts/gpt-exec.sh" <<'SH'
printf '%s\n' "artifact=${FZ_GPT_ARTIFACT-없음}" "work=${FZ_WORK_DIR-없음}" "recall=${FZ_GPT_RECALL-없음}" > "$REC.env"
printf '%s\n' "$@" > "$REC.argv"
SH
FAILS=0
call() {   # call <이름> [KEY=VALUE]... -- <정문 인자>...  → $T/<이름>.{env,argv,rc,err}
  local name="$1"; shift
  local -a kv; kv=()
  while [ "$1" != "--" ]; do kv+=("$1"); shift; done; shift
  env -u FZ_GPT_ARTIFACT -u FZ_GPT_RECALL -u FZ_WORK_DIR -u FZ_GPT_ARTIFACT_VERSION "PATH=/usr/bin:/bin:/usr/sbin:/sbin" "HOME=$T/home" "FZ_RUN_STATE=$T/runs" "FZ_TELEMETRY_DIR=$T/tel" \
    "PYTHONDONTWRITEBYTECODE=1" "REC=$T/$name" ${kv[@]+"${kv[@]}"} /bin/bash "$T/p/scripts/gpt-call.sh" "$@" > "$T/$name.out" 2> "$T/$name.err" < /dev/null
  echo $? > "$T/$name.rc"
}
is() { [ "$2" = "$3" ] || WHY="${WHY:+$WHY · }$1: '$2' (기대 '$3')"; }
envof() { cat "$T/$1.env" 2>/dev/null | tr '\n' ' '; [ -f "$T/$1.env" ] || echo "어댑터가 돌지 않았다: $(tail -1 "$T/$1.err")"; }
cell() { if [ -z "$WHY" ]; then echo "$1: PASS"; else echo "$1: FAIL $WHY"; FAILS=$((FAILS + 1)); fi; }
IN=(--cd "$T/repo" --out "$T/out.json" --prompt-file "$T/prompt.md")

WHY=""
call both FZ_GPT_ARTIFACT=code "FZ_WORK_DIR=$T/other" -- verify --artifact plan --work-dir "$T/work a" "${IN[@]}"
is "인자가 env 를 이긴다" "$(envof both)" "artifact=plan work=$T/work a recall=없음 "
is "원장 자리" "$(find "$T/work a" "$T/other" -name 'gpt-rounds.json' | wc -l | tr -d ' ') $(find "$T/work a" -name 'gpt-rounds.json' | wc -l | tr -d ' ')" "1 1"
call recall -- verify "${IN[@]}" --recall post-check
is "recall" "$(envof recall)" "artifact=없음 work=없음 recall=post-check "
call novalue -- verify "${IN[@]}" --work-dir
is "값 없음" "$(cat "$T/novalue.rc") $([ -f "$T/novalue.env" ] && echo 돌았다)" "10 "
cell f1412-args-become-env

WHY=""
call plain -- verify "${IN[@]}" --model "a b"
call mixed -- verify --recall post-check --cd "$T/repo" --work-dir "$T/work a" --out "$T/out.json" --prompt-file "$T/prompt.md" --model "a b" --artifact ""
is "argv" "$(cat "$T/mixed.argv" 2>/dev/null)" "$(cat "$T/plain.argv" 2>/dev/null || echo 대조군 없음)"
is "대조군이 입력을 받았다" "$(grep -c "$T/prompt.md\|^verify$" "$T/plain.argv" 2>/dev/null)" "1"
cell f1412-args-not-passed-on

WHY=""
call env FZ_GPT_ARTIFACT=plan "FZ_WORK_DIR=$T/other" -- verify "${IN[@]}"
is "env 로만" "$(envof env)" "artifact=plan work=$T/other recall=없음 "
cell f1412-env-still-read

WHY=""
call titled -- review --uncommitted --cd "$T/repo" --out "$T/title.md" --artifact code --title --artifact
is "일반 종류의 env" "$(envof titled)" "artifact=code work=없음 recall=없음 "
is "일반 종류의 값" "$(grep -A1 -x -e --title "$T/titled.argv" 2>/dev/null | tail -1)" "--artifact"
cp "$T/p/scripts/gpt-exec.sh" "$T/p/scripts/gpt_independent.sh"
call named -- independent-plan --requirement "$T/prompt.md" --repo "$T/repo" --deny --recall --arm gpt --run-id r1 --out-dir "$T/other" --keep-iso --artifact plan
is "독립 종류의 env" "$(envof named)" "artifact=plan work=없음 recall=없음 "
is "독립 종류의 값" "$(grep -A1 -x -e --deny "$T/named.argv" 2>/dev/null | tail -1)" "--recall"
cell f1412-value-is-not-a-flag

WHY=""
for key in artifact work-dir recall; do
  echo 옛 > "$T/old.json"; echo 옛 > "$T/old.json.session"
  call "gone-$key" -- verify --cd "$T/repo" --out "$T/old.json" --prompt-file "$T/prompt.md" "--$key"
  is "$key" "$(cat "$T/gone-$key.rc") $(ls "$T"/old.json* 2>/dev/null | wc -l | tr -d ' ')" "10 0"
done
echo 옛 > "$T/old.json"; echo 옛 > "$T/old.json.session"
call gone-title -- review --uncommitted --title --out --cd "$T/repo" --out "$T/old.json" --work-dir
is "값이 --out 과 같은 글자" "$(cat "$T/gone-title.rc") $(ls "$T"/old.json* 2>/dev/null | wc -l | tr -d ' ')" "10 0"
call twice -- verify "${IN[@]}" --artifact plan --artifact code
is "두 번 준 인자" "$(cat "$T/twice.rc") $(grep -c 'given twice' "$T/twice.err")" "10 1"
call broken -- verify "${IN[@]}" --work-dir "$T/a
b"
is "줄바꿈이 든 값" "$(cat "$T/broken.rc") $(grep -c 'has a newline' "$T/broken.err")" "10 1"
printf '{"iso": "%s/iso"}' "$T" > "$T/audit.json"
call gone-audit -- verify-cross --audit "$T/audit.json" --artifact
is "거부된 교차 확인이 치우는 격리 폴더" "$(cat "$T/gone-audit.rc") $(tr '\n' ' ' < "$T/gone-audit.argv")" "10 cleanup --iso $T/iso "
cell f1412-missing-value-clears-old
[ "$FAILS" = 0 ]
