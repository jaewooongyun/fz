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
sys.exit(bad)
PY
