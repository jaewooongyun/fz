#!/bin/bash
# reflection_rate.py 실제 CLI 를 미룸 적용 뒤 N=0 · N=8 · N≥10 통과 · 남은 지적이 있는 N=8 · N≥10 으로 돌려 첫 줄과 DEFER 목록을 글자 그대로 대조한다(F-977 · F-980)
#   셀 안 함수(main_args)가 아니라 진입점 — 인자 파싱 · 레지스트리 조회 · 지문 대조 · 출력 순서까지 사용자가 부르는 꼴이다
set -u
R="${FZ_IMPL_ROOT:?FZ_IMPL_ROOT 가 비었다}/scripts/reflection_rate.py"
W=$(mktemp -d) || exit 1
trap 'rm -rf "$W"' EXIT
mkdir -p "$W/reg/entries" && printf -- '---\nid: F-901\n---\n' > "$W/reg/entries/F-901-sample-open.md" || { echo "레지스트리를 만들지 못했다"; exit 1; }
# run <이름> <resolved 수> <unresolved 수(미루지 않음)> <미룸 수> <기대 첫 줄> [미룸 목록 뒤의 기대 줄]
run() {
  local name=$1 res=$2 unres=$3 dfr=$4 want=$5 tail=${6:+$'\n'$6} i=0 k sts="" ids="" defs=""
  for ((k = 0; k < res; k++)); do i=$((i + 1)); sts="$sts{\"issue_id\": \"ISSUE-$i\", \"resolution_status\": \"resolved\"},"; done
  for ((k = 0; k < unres; k++)); do i=$((i + 1)); sts="$sts{\"issue_id\": \"ISSUE-$i\", \"resolution_status\": \"unresolved\"},"; done
  for ((k = 0; k < dfr; k++)); do i=$((i + 1)); sts="$sts{\"issue_id\": \"ISSUE-$i\", \"resolution_status\": \"unresolved\"},"
    defs="$defs{\"issue_id\": \"ISSUE-$i\", \"finding\": \"F-901\"},"; ids="${ids}DEFER: ISSUE-$i F-901"$'\n'; done
  printf '{"original_review_id": "rv-1", "issue_resolutions": [%s]}\n' "${sts%,}" > "$W/$name.val.json"
  local sha; sha=$(python3 -c 'import hashlib,sys; print(hashlib.sha256(open(sys.argv[1],"rb").read()).hexdigest())' "$W/$name.val.json")
  printf '{"review_id": "rv-1", "validate_sha256": "%s", "deferrals": [%s]}\n' "$sha" "${defs%,}" > "$W/$name.dfr.json"
  local out rc; out=$(FZ_FINDINGS_ROOT= python3 -B "$R" --validate "$W/$name.val.json" --deferrals "$W/$name.dfr.json" --findings-root "$W/reg" 2>&1); rc=$?
  [ "$rc" = 0 ] || { echo "$name: exit $rc — $out"; exit 1; }
  [ "$out" = "$want"$'\n'"${ids%$'\n'}$tail" ] || { printf '%s: 출력이 다르다\n--- 기대\n%s\n%s\n--- 실제\n%s\n' "$name" "$want" "${ids%$'\n'}$tail" "$out"; exit 1; }
}
run n0 0 0 2 "reflection-rate: R=N/A N=0 gate=deferred · resolved 0 · partial 0 · unresolved 0 · regressed 0 · withdrawn 0 · deferred 2"
run n8 8 0 3 "reflection-rate: R=1.000 N=8 gate=deferred · resolved 8 · partial 0 · unresolved 0 · regressed 0 · withdrawn 0 · deferred 3"
run n10-pass 10 0 3 "reflection-rate: R=1.000 N=10 gate=deferred · resolved 10 · partial 0 · unresolved 0 · regressed 0 · withdrawn 0 · deferred 3"
run n8-open 7 1 3 "reflection-rate: R=0.875 N=8 gate=fail · resolved 7 · partial 0 · unresolved 1 · regressed 0 · withdrawn 0 · deferred 3" "OPEN: ISSUE-8 unresolved — 처방이 적혀 있지 않다"
run n10-open 9 1 3 "reflection-rate: R=0.900 N=10 gate=fail · resolved 9 · partial 0 · unresolved 1 · regressed 0 · withdrawn 0 · deferred 3" "OPEN: ISSUE-10 unresolved — 처방이 적혀 있지 않다"
echo DEFER_N_OK
