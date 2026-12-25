#!/bin/bash
# Reflection Rate 재계산(scripts/reflection_rate.py) — 셀은 만든 쪽 입력이라 키 이름을 틀려도 통과한다(2026-11-26 실측: 합성 셀 11/11 이 틀린 키로 통과).
# 그래서 같은 표본을 스키마 검사기(validate-gpt-output.py)와 재계산기에 함께 넣어 재계산기가 읽는 키를 스키마에 묶는다.
# exit: 0 전건 통과 / 1 셀 실패 / 2 실행 오류(`UNRUN:` 줄)
set -uo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$HERE/../../../.."
RR="$ROOT/scripts/reflection_rate.py"; VG="$ROOT/scripts/validate-gpt-output.py"; SC="$ROOT/schemas/gpt_verification_schema.json"
for f in "$RR" "$VG" "$SC"; do [ -f "$f" ] || { echo "UNRUN: $f 없음"; exit 2; }; done
T="$(mktemp -d "${TMPDIR:-/tmp}/fz-rr.XXXXXX")" || { echo "UNRUN: 임시 폴더"; exit 2; }
trap 'rm -rf "$T"' EXIT
fail=0
ok() { if [ "$1" = 0 ]; then echo "PASS  $2"; else echo "FAIL  $2 — $3"; fail=1; fi; }
out="$(cd "${TMPDIR:-/tmp}" && python3 "$ROOT/scripts/reflection_rate.py" --self-test 2>&1)"; rc=$?   # 이름을 글자로 — check_health_wiring 이 러너 경유 self-test 로 센다
[ $rc -le 1 ] || { printf '%s\n' "$out" | grep '^UNRUN' || echo "UNRUN: self-test exit $rc"; exit 2; }
ok $rc "self-test — $(printf '%s\n' "$out" | tail -1)" "$(printf '%s\n' "$out" | grep '^FAIL' | head -3)"
python3 "$VG" "$HERE/sample.json" "$SC" > "$T/vg.txt" 2>&1; ok $? "표본이 스키마 계약을 지킨다(withdrawn 포함)" "$(tail -2 "$T/vg.txt")"
line="$(python3 "$RR" --validate "$HERE/sample.json" --rejections "$HERE/rejections.json" 2>&1)"; rc=$?
want="reflection-rate: R=0.500 N=3 gate=fail · resolved 1 · partial 1 · unresolved 1 · regressed 0 · withdrawn 1"
[ $rc = 0 ] && [ "$(printf '%s\n' "$line" | head -1)" = "$want" ] && printf '%s\n' "$line" | grep -q '목록 밖'
ok $? "같은 표본 재계산 — 목록 안 withdrawn 은 분모에서 빠지고 목록 밖은 unresolved" "$line"
python3 - "$HERE/sample.json" "$T/renamed.json" <<'PY'
import json, sys; d = json.load(open(sys.argv[1])); d["issue_verifications"] = d.pop("issue_resolutions"); json.dump(d, open(sys.argv[2], "w"))
PY
python3 "$VG" "$T/renamed.json" "$SC" > /dev/null 2>&1; a=$?; python3 "$RR" --validate "$T/renamed.json" > /dev/null 2>&1; b=$?
[ $a = 1 ] && [ $b = 2 ]; ok $? "키 이름이 스키마와 다르면 둘 다 거부한다(스키마 검사기 1 · 재계산기 판정 불가 2)" "vg=$a rr=$b"
# F-1108 — zsh 자리에 없는 경로를 준다: bash 셀은 돌고 zsh 셀만 UNRUN · self-test exit 2 · 이 러너도 exit 2. ⛔ 안쪽 실행은 여기서 끝난다 — self-test 가
#   2 를 내지 않게 고장 나면 위 줄이 멈추지 않아 자기를 끝없이 부른다
[ -z "${FZ_SELFTEST_ZSH:-}" ] || exit "$fail"
o="$(FZ_SELFTEST_ZSH="$T/none" python3 "$RR" --self-test 2>&1)"; a=$?; r="$(FZ_SELFTEST_ZSH="$T/none" bash "$HERE/run.sh" 2>&1)"; b=$?
[ $a = 2 ] && [ $b = 2 ] && printf '%s\n' "$o" | grep -q '^PASS.*f992-doc-final-call-shells(bash)' && ! printf '%s\n' "$o" | grep -q '^FAIL' \
  && [ "$(printf '%s\n' "$o" | grep -c '^UNRUN: .*(zsh)')" = 1 ] && printf '%s\n' "$r" | grep -q '^UNRUN: .*(zsh)'
ok $? "f1108-zsh-absent-unrun — bash 셀은 돌고 zsh 셀만 UNRUN · self-test 와 러너 모두 exit 2" "self-test=$a 러너=$b $(printf '%s\n' "$o" "$r" | grep -E 'FAIL|UNRUN' | tr '\n' '|')"
exit $fail
