#!/bin/bash
# EXP-goal-slicing 입력의 자기 시험 — 확인 시험(acceptance.py)이 요구마다 실제로 갈리는가. 모델 · git 을 부르지 않는다.
#   base       구현이 없는 저장소 → 여섯 요구가 모두 실패하고 exit 1 · 저장소가 아닌 폴더 → exit 2
#   reference  정답 구현 → 여섯 요구가 모두 통과하고 exit 0
#   wrong-RN   정답에서 요구 N 만 어긴 구현 → RN 이 실패(그 요구를 실제로 본다)
#   slices     나눈 요구 셋이 1 ~ 6 번을 빠짐없이 차례로 담는다(통째로 주는 팔은 셋을 이어 붙인 글이다)
#   send       실제로 보낼 글 넷이 조각을 다시 조립한 글과 글자까지 같다(B = 셋을 이어 붙인 글 · C1 ~ C3 = 하나씩)
set -u
H="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
T="$(mktemp -d)" || { echo "UNRUN: mktemp"; exit 2; }
trap 'rm -rf "$T"' EXIT
fail=0
ok() { echo "PASS  $1"; }
no() { echo "FAIL  $1"; fail=1; }
got() { python3 -B "$H/acceptance.py" "$1"; }
cp -R "$H/base" "$T/base" && cp -R "$H/base" "$T/ref" && cp "$H"/reference/stock/*.py "$T/ref/stock/" || { echo "UNRUN: 복사 실패"; exit 2; }
A='"R1": true, "R2": true, "R3": true, "R4": true, "R5": true, "R6": true'
o="$(got "$T/base")"; o="$? $o"; got "$T" 2>/dev/null; o="$? $o"; [ "$o" = "2 1 {${A//true/false}}" ] && ok base || no "base — $o"
o="$(got "$T/ref")"; o="$? $o"; [ "$o" = "0 {$A}" ] && ok reference || no "reference — $o"
wrong() {   # $1=요구 $2=정답의 글 $3=어긴 글 $4=파일(기본 store.py)
  rm -rf "$T/w" && cp -R "$T/ref" "$T/w"
  python3 -B - "$T/w/stock/${4:-store.py}" "$2" "$3" <<'PY' || { no "wrong-$1 — 바꿀 글이 정답 구현에 한 번 있지 않다"; return; }
import sys
p, old, new = sys.argv[1:]
s = open(p, encoding="utf-8").read()
if s.count(old) != 1:
    sys.exit(1)
open(p, "w", encoding="utf-8").write(s.replace(old, new))
PY
  o="$(got "$T/w")"; case "$o" in *"\"$1\": false"*) ok "wrong-$1" ;; *) no "wrong-$1 — $o" ;; esac
}
wrong R1 'if qty > self.available(sku)' 'if qty > self.on_hand(sku)'
wrong R2 'if (cur["sku"], cur["qty"]) == (sku, qty)' 'if cur["sku"] == sku'
wrong R3 'cur["state"] = "released"' 'self.add(cur["sku"], cur["qty"])'
wrong R4 'now >= o["until"]' 'now > o["until"]'
wrong R5 'if cur["state"] == "held":' 'if True:'
wrong R6 'o["sku"] == sku and o["state"] == "held"' 'o["sku"] == sku and o["state"] != "released"'
wrong R6 'store.report(), ensure_ascii=False))' 'store.report(), ensure_ascii=False)); return 1' __main__.py   # 배열은 맞고 종료 코드만 어긴 report
wrong R6 'store.report(), ensure_ascii=False))' 'store.report(), ensure_ascii=False, indent=1))' __main__.py   # 여러 줄로 낸 report
o="$(cat "$H"/slices/1.md "$H"/slices/2.md "$H"/slices/3.md | sed -n 's/^\([0-9]*\)\. .*/\1/p' | tr '\n' ' ')"
[ "$o" = "1 2 3 4 5 6 " ] && ok slices || no "slices — $o"
sent() { local f="$H/send/$1.txt"; shift; { printf '/fz:fz-code '; cat "$@"; printf '\n추가 질문 없이 구현한다\n'; } | cmp -s - "$f"; }
o=""
sent B "$H"/slices/1.md "$H"/slices/2.md "$H"/slices/3.md || o=" B"
for n in 1 2 3; do sent "C$n" "$H/slices/$n.md" || o="$o C$n"; done
[ -z "$o" ] && ok send || no "send — 조각과 다르다:$o"
exit $fail
