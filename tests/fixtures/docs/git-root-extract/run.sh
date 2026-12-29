#!/bin/bash
# GIT_ROOT 추출 블록 — modules/cross-validation.md § GIT_ROOT 추출 의 bash 블록을 그대로 뽑아 합성 폴더에서 돌린다.
#   문구 검사는 그 명령이 저장소를 찾는지 말하지 못한다. 절 이름이 다르거나 줄이 꾸며져 있으면 값이 비는데 알리지 않는 결함을 여기서 잰다
#   (health-check 가 tests/fixtures/*/*/run.sh 로 자동 실행한다).
# 셀:
#   decorated-line             굵은 글씨 · 백틱 · 뒤따르는 설명이 붙은 줄(콜론이 굵은 글씨 안에 든 꼴도) → 적힌 저장소
#   plain-line                 다른 이름의 절에 든 평범한 줄 → 적힌 저장소
#   template-placeholder-asks  templates/CLAUDE.md.template 의 자리표시 그대로 · 저장소 밖 → 빈 값이고 '묻는다' 를 낸다
#   inside-repo                CLAUDE.md 가 없는 저장소 하위 폴더 → 그 저장소
#   paren                      이름에 괄호가 든 폴더 뒤에 괄호 설명과 줄표 설명이 붙은 줄(설명 안에 괄호가 또 든 꼴도) → 적힌 저장소
#   space                      이름 끝에 공백이 든 폴더를 백틱으로 적은 줄 → 적힌 저장소 · 백틱 안의 틀린 경로를 줄여 다른 저장소를 찾지 않는다
#   declared-beats-outer       바깥 저장소 안에서 CLAUDE.md 가 하위 저장소를 적음 → 하위 저장소
# 출력: 셀마다 `<셀>: PASS|FAIL <이유>` · 끝에 `git-root-extract: PASS|FAIL (셀 <돈 수>/7)`
# exit: 0 전건 통과 · 1 단언 실패 또는 돈 셀이 일곱이 아님 · 3 준비 실패(문서 · 틀 부재, 블록을 뽑지 못함 — 줄 맨 앞 `SETUP`)
set -uo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../../.." && pwd)"
DOC="$ROOT/modules/cross-validation.md"; TPL="$ROOT/templates/CLAUDE.md.template"
for f in "$DOC" "$TPL"; do [ -f "$f" ] || { echo "SETUP 파일이 없다: ${f#"$ROOT"/}"; exit 3; }; done
BLOCK="$(LC_ALL=C awk '/^##/ { on = ($0 == "### GIT_ROOT 추출") } on && f && /^```$/ { exit } on && f { print } on && /^```bash$/ { f = 1 }' "$DOC")"
[ -n "$BLOCK" ] || { echo "SETUP modules/cross-validation.md § GIT_ROOT 추출 에서 bash 블록을 뽑지 못했다"; exit 3; }

W="$(mktemp -d)" && W="$(cd "$W" && pwd -P)" || { echo "SETUP 임시 폴더를 만들지 못했다"; exit 3; }
trap 'rm -rf "$W"' EXIT
unset GIT_DIR GIT_WORK_TREE GIT_INDEX_FILE GIT_COMMON_DIR GIT_PREFIX
export GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_NOSYSTEM=1 GIT_CEILING_DIRECTORIES="$W" GIT_ROOT="$W/stale"   # 물려받은 GIT_ROOT 는 답이 아니다 — 블록이 비우고 시작하는지 셀마다 함께 잰다
mkdir -p "$W/repo/sub" "$W/deco" "$W/deco2" "$W/plain" "$W/tpl" "$W/outer/inner" "$W/paren" "$W/paren2" "$W/space" "$W/space2" "$W/My (App)" "$W/tail "
for r in repo outer outer/inner "My (App)" "tail "; do git init -q "$W/$r" || { echo "SETUP 합성 저장소를 만들지 못했다: $r"; exit 3; }; done
printf '# x\n\n## Directory Roots\n\n- **GIT_ROOT**: `../repo/` (.git, 팀 공유 코드) — git 명령은 여기서\n' > "$W/deco/CLAUDE.md"
printf '# x\n\n## Directory Roots\n\n- **GIT_ROOT:** ../repo\n' > "$W/deco2/CLAUDE.md"
printf '# x\n\n## 폴더\n\nGIT_ROOT: ../repo\n' > "$W/plain/CLAUDE.md"
cp "$TPL" "$W/tpl/CLAUDE.md"
printf '# x\n\n- GIT_ROOT: ../My (App) (팀 코드) — git 명령은 여기서\n' > "$W/paren/CLAUDE.md"
printf '# x\n\n- GIT_ROOT: ../My (App) (.git (팀) 폴더)  \n' > "$W/paren2/CLAUDE.md"
printf '# x\n\n- **GIT_ROOT**: `../tail ` (끝에 공백)\n' > "$W/space/CLAUDE.md"
printf '# x\n\n- **GIT_ROOT**: `../repo (old)`\n' > "$W/space2/CLAUDE.md"
printf '# x\n\n- GIT_ROOT: inner\n' > "$W/outer/CLAUDE.md"

probe() {   # $1=폴더 · $2=기대 저장소(빈 값이면 묻는 쪽) — 어긋난 이유를 낸다(맞으면 아무것도 내지 않는다). 실패에 멈추는 셸(-e)에서도 끝까지 가는지 함께 잰다
  one "$1" "$2" +e; one "$1" "$2" -euo pipefail
}
one() {
  local out got
  out="$(cd "$W/$1" && bash "${@:3}" -c "$BLOCK"$'\n''printf "\nGOT=[%s]\n" "$GIT_ROOT"' 2>&1)"
  got="$(printf '%s\n' "$out" | sed -n 's/^GOT=\[\(.*\)\]$/\1/p')"
  [ "$got" = "${2:+$W/$2}" ] || printf '%s 폴더(%s)의 GIT_ROOT 가 [%s](기대 [%s]) ' "$1" "$3" "${got#"$W"/}" "$2"
  case "$out" in *묻는다*) [ -z "$2" ] || printf '%s 폴더에서 찾고도 묻는다 ' "$1" ;; *) [ -n "$2" ] || printf '%s 폴더에서 못 찾고도 묻지 않는다 ' "$1" ;; esac
}
RAN=0; BAD=0
cell() {   # $1=이름 · $2=어긋난 이유(비면 통과)
  RAN=$((RAN + 1))
  if [ -z "$2" ]; then echo "$1: PASS"; else echo "$1: FAIL $2"; BAD=1; fi
}
cell decorated-line "$(probe deco repo)$(probe deco2 repo)"
cell plain-line "$(probe plain repo)"
cell template-placeholder-asks "$(probe tpl "")"
cell inside-repo "$(probe repo/sub repo)"
cell paren "$(probe paren "My (App)")$(probe paren2 "My (App)")"
cell space "$(probe space "tail ")$(probe space2 "")"
cell declared-beats-outer "$(probe outer outer/inner)"
[ "$RAN" -eq 7 ] && [ "$BAD" -eq 0 ] && { echo "git-root-extract: PASS (셀 $RAN/7)"; exit 0; }
echo "git-root-extract: FAIL (셀 $RAN/7)"; exit 1
