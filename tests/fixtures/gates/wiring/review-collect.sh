#!/bin/bash
# fz-review 의 바뀐 파일 수집 줄(skills/fz-review/SKILL.md)을 글자 그대로 뽑아 임시 저장소에서 돌린다(F-826 · F-980)
#   비ASCII 이름 변경 · 공백 든 미추적 파일이 목록에 글자 그대로 · git 실패면 목록 파일을 남기지 않는다
set -u
S="${FZ_IMPL_ROOT:?FZ_IMPL_ROOT 가 비었다}/skills/fz-review/SKILL.md"
LINE=$(grep -F 'core.quotePath=false diff --name-status' "$S")
[ "$(printf '%s\n' "$LINE" | grep -c .)" = 1 ] || { echo "수집 줄이 하나가 아니다"; exit 1; }
LINE=${LINE//\{리뷰 diff 기준\}/HEAD}
W=$(mktemp -d) || exit 1
trap 'rm -rf "$W"' EXIT
export GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_NOSYSTEM=1
g() { git -C "$W/repo" -c core.hooksPath=/dev/null -c user.name=t -c user.email=t@example.invalid "$@"; }
mkdir "$W/repo" && g init -q && printf 'a\n' > "$W/repo/가.txt" && g add -A && g commit -qm base && g mv 가.txt 나.txt \
  && printf 'b\n' > "$W/repo/다 파일.txt" || { echo "임시 저장소를 만들지 못했다"; exit 1; }
GIT_ROOT="$W/repo"; C="$W/changed.txt"
eval "$LINE"
printf '가.txt\n나.txt\n다 파일.txt\n' > "$W/want.txt"
cmp -s "$C" "$W/want.txt" || { echo "목록이 다르다:"; cat "$C" 2>/dev/null; exit 1; }
mkdir "$W/plain"; GIT_ROOT="$W/plain"; printf 'old\n' > "$C"
eval "$LINE" 2>/dev/null
[ ! -e "$C" ] || { echo "git 실패인데 목록 파일이 남았다"; exit 1; }
echo WIRING_OK
