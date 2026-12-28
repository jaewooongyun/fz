#!/bin/bash
# 티켓 번호 **결과 계약** 회귀 판정 — 작업 폴더를 정하는 문서 · 가드 · Stop 훅이 같은 약속을 지키는지 잰다.
#
# ── 결과 계약 ───────────────────────────────────────────────────────────────
#   ① 티켓 번호 꼴 = `[A-Z]{2,6}-\d{2,5}` — 스킬 문서와 fz-guard 의 작업 폴더 이름 검사가 같은 꼴을 쓴다. 한쪽만 넓히면
#      문서대로 만든 폴더를 가드가 막는다(조용한 어긋남 — 문서 쪽 시험은 그대로 통과한다)
#   ② WORK_DIR 우선순위 **보존** = 명시적 인자 > 브랜치명 > 기본 저장 > 저장 없이 진행 [modules/context-artifacts.md '## Work Dir 결정']
#   ③ Stop 훅의 기본 레이아웃 = 깊이 2 + 종단 gates
#
# ⛔ mktemp/trap 미사용 — 이 러너는 디스크에 쓰지 않는다. 여기 입력은 전부 문자열이고, mktemp 는 읽기 전용 샌드박스의
#    외부 채점자가 러너를 못 돌리게 만든 전례가 있다 [tests/fixtures/cross-validation/coverage-units/run.sh:6-10].
#
# exit: 0 전건 통과 / 1 불일치 / 2 실행 오류
set -uo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$HERE/../../../.."
GUARD="$ROOT/mods/fz-guard/hooks/guard.py"
HOOK="$ROOT/scripts/gate_stop_hook.py"
CTX="$ROOT/modules/context-artifacts.md"

for f in "$GUARD" "$HOOK" "$CTX"; do
  [ -f "$f" ] || { echo "대상 파일을 찾을 수 없다: $f" >&2; exit 2; }
done
command -v python3 >/dev/null 2>&1 || { echo "python3 이 없다" >&2; exit 2; }

FZ_ROOT="$ROOT" FZ_GUARD="$GUARD" FZ_HOOK="$HOOK" FZ_CTX="$CTX" python3 - <<'PY'
import glob
import os
import re

FAIL = 0


def ok(name):
    print("PASS  %s" % name)


def no(name, why):
    global FAIL
    print("FAIL  %s  — %s" % (name, why))
    FAIL += 1


# ── (1) 티켓 번호 꼴 — 문서와 가드가 같다 ──────────────────────────
#     문서에서 `[A-Z]{…}-\d{…}` 꼴을 모두 모아 한 가지인지 보고, 가드의 이름 검사가 바로 그 꼴을 담는지 본다.
SHAPE = re.compile(r"\[A-Z\]\{[\d,]+\}-\\d\{[\d,]+\}")
docs = {}
for f in glob.glob(os.path.join(os.environ["FZ_ROOT"], "skills", "*", "SKILL.md")) + [os.environ["FZ_CTX"]]:
    for s in SHAPE.findall(open(f, encoding="utf-8").read()):
        docs.setdefault(s, set()).add(os.path.relpath(f, os.environ["FZ_ROOT"]))
guard = re.search(r'^WORKDIR_NAME = re\.compile\(r"(.+)"\)', open(os.environ["FZ_GUARD"], encoding="utf-8").read(), re.M)
if not docs or not guard:
    no("1 티켓 번호 꼴 — 문서와 가드가 같다", "문서의 꼴 %d가지 · 가드의 WORKDIR_NAME %s — 측정 실패(0건을 통과로 읽지 않는다)" % (len(docs), bool(guard)))
elif len(docs) != 1:
    no("1 티켓 번호 꼴 — 문서와 가드가 같다", "문서끼리 갈렸다: %s" % {k: sorted(v) for k, v in docs.items()})
elif SHAPE.findall(guard.group(1)) != list(docs):
    no("1 티켓 번호 꼴 — 문서와 가드가 같다", "문서 %s · 가드 %s" % (list(docs), SHAPE.findall(guard.group(1))))
else:
    ok("1 티켓 번호 꼴 — 문서 %d개와 가드가 같다" % len(docs[next(iter(docs))]))

# ── (2) 명시 인자 vs 브랜치 충돌 → 인자 승 ─────────────────────────
#     계약 ② 는 코드가 아니라 문장이 정본이다. 순서가 보존되는지를 원문에서 잰다.
#     ⛔ 접두 비의존: 리터럴이 아니라 **등장 순서**만 본다.
ctx = open(os.environ["FZ_CTX"], encoding="utf-8").read()
prio = [ln for ln in ctx.splitlines() if "우선순위" in ln and "기본 저장" in ln]
if not prio:
    no("2 WORK_DIR 우선순위 4단계 순서 보존",
       "'우선순위'+'기본 저장' 행 미발견 — 측정 실패 (0건을 통과로 읽지 않는다)")
else:
    line = prio[0]
    marks = ["인자", "브랜치", "기본 저장", "저장 없이 진행"]
    at = [line.find(m) for m in marks]
    if -1 in at:
        no("2 WORK_DIR 우선순위 4단계 순서 보존",
           "단계 어휘 누락 %r — 행 원문 [%s]" % ([m for m, i in zip(marks, at) if i == -1], line.strip()))
    elif at == sorted(at):
        ok("2 WORK_DIR 우선순위 4단계 순서 보존 (명시 인자 > 브랜치 > 기본 저장 > 저장 없이 진행)")
    else:
        no("2 WORK_DIR 우선순위 4단계 순서 보존",
           "순서가 뒤바뀌었다 %r — 행 원문 [%s]" % (at, line.strip()))

# ── (3) gate_stop_hook 기본 레이아웃 하위호환 ──────────────────────
#     이 기본값은 실제 mkdir 경로에 쓰인다. 접두를 일반화해도 **깊이 2 + 종단 gates**
#     라는 모양은 유지돼야 한다 — 리터럴이 아니라 모양을 고정한다.
hook = open(os.environ["FZ_HOOK"], encoding="utf-8").read()
m = re.search(r"PROBE_LAYOUT\.get\(\s*layout\s*,\s*\"([^\"]+)\"\s*\)", hook)
if not m:
    no("3 기본 레이아웃 = 깊이 2 + 종단 gates",
       "`PROBE_LAYOUT.get(layout, \"...\")` 기본값 미발견 — 측정 실패")
else:
    rel = m.group(1)
    segs = rel.split("/")
    if len(segs) == 2 and segs[1] == "gates" and segs[0]:
        ok("3 기본 레이아웃 = 깊이 2 + 종단 gates (%r)" % rel)
    else:
        no("3 기본 레이아웃 = 깊이 2 + 종단 gates", "실제 %r" % rel)

print("")
if FAIL == 0:
    print("0 건 실패 (3 케이스 판정)")
    raise SystemExit(0)
print("%d 건 실패" % FAIL)
raise SystemExit(1)
PY
rc=$?
exit $rc
