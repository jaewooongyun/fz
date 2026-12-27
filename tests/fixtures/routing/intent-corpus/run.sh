#!/bin/bash
# 라우팅 합성 corpus 러너 (F-528) — cases.tsv 의 문장마다 반드시 걸릴 라벨 · 걸리면 안 될 라벨을 scripts/intent_route_probe.py 로 본다.
#   이어 하기 · Curate · 메타 묶음과 부분 문자열 함정(prompt 의 pr · PRD) · `코드` 단독 약화 · 파이프라인 전용(스킬 0) 대조가 들어 있다
# exit: 0 전건 통과 · 1 단언 실패 · 2 판정 불가(표 파싱 · 정규식 오류 · 케이스 0)
set -u
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
R="$(cd "$HERE/../../../.." && pwd)"
PYTHONDONTWRITEBYTECODE=1 python3 "$R/scripts/intent_route_probe.py" --root "$R" --cases "$HERE/cases.tsv" || exit $?
# 두 문서에 함께 있는 트리거는 글자까지 같아야 한다(pipelines 는 영문을 이어 붙이거나 뺀다) — 한쪽만 고치면 Phase 1 과 3.1 이 다른 길을 고른다
python3 - "$R/modules/intent-registry.md" "$R/modules/pipelines.md" <<'PY'
import re, sys
reg, pipe = (open(p, encoding="utf-8").read() for p in sys.argv[1:3])
bad = 0
for name in ("pr-comment-review", "release", "drift-check", "plan-parallel"):
    row = re.search(rf"^\| {name} \| `(.*?)` \| `(.*?)` \|", reg, re.M)
    sec = re.search(rf"^### \d+\. {name}\n.*?^\| 트리거 \| `(.*?)` \|", pipe, re.M | re.S)
    if not row or not sec:
        print(f"FAIL same-trigger {name} — 행을 찾지 못했다"); sys.exit(2)
    if sec[1] not in (row[1], row[1] + r"\|" + row[2]):
        print(f"FAIL same-trigger {name} — 두 문서의 정규식이 다르다"); bad = 1
# 커밋이 든 체인은 요청이 PR 을 말했을 때만 PR 로 끝난다. full-cycle 은 끝까지 가는 것이 뜻이라 뺀다
COND, seen = "(요청에 PR 이 있으면 → fz-pr)", 0
for sec in re.split(r"^(?=### \d+\. )", pipe, flags=re.M)[1:]:
    name = re.match(r"### \d+\. (\S+)", sec)[1]
    trig, chain = (re.search(rf"^\| {k} \| (.*?) \|$", sec, re.M) for k in ("트리거", "체인"))
    if not trig or not chain or "fz-commit" not in chain[1] or name == "full-cycle":
        continue
    seen += 1
    says = ["PR" in alt for alt in trig[1].strip("`").split(", ")]
    if any(says) and "fz-pr" not in chain[1]:
        print(f"FAIL chain-pr {name} — PR 을 말하는 트리거가 있는데 체인에 fz-pr 이 없다"); bad = 1
    if "fz-pr" in chain[1].replace(COND, "") and not all(says):
        print(f"FAIL chain-pr {name} — PR 을 말하지 않은 요청에도 fz-pr 까지 간다({COND} 로 적는다)"); bad = 1
if not seen:
    print("FAIL chain-pr — fz-commit 이 든 체인을 찾지 못했다"); sys.exit(2)
sys.exit(bad)
PY
