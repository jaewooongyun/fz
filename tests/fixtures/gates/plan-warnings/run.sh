#!/bin/bash
# diff-parse: not-a-diff — 합성 steps.json · 계획 md · 원장을 만들어 판정기 출력 줄을 grep 한다. diff 를 파싱하지 않는다
# 계획 도구 경고 회귀 판정 (F-980 · F-1227 · F-1228 · F-1229 · F-1230 · F-1231) — 원장 생성 경고 넷 · 계획 문서 Gate 2 절 WARN 줄 ·
#   확정이 측정 전 검토 대기 UNRUN 을 받는지를 동작으로 본다.
#
# 셀 — warn · quiet 는 같은 입력에서 한 곳만 고친 쌍이다(합성 러너 · steps.json · 계획 md · 원장은 임시 폴더에만 만든다):
#   flag-conditional-warn   command 가 확인하는 셀이 러너의 `if [ -n "$LIVE" ]` 블록 안에만 있고 LIVE 를 켜는 인자 --live 가
#                           command 에 없다 → 그 셀 · 인자를 담은 경고(F-1227)
#   flag-conditional-quiet  같은 command 에 --live 를 붙였다 → F-1227 경고 없음
#   prose-assert-warn       criterion 의 단언 문장(음성 · 쥔)의 영문 · 숫자 토큰이 command 에 하나도 없다 → 그 문장을 담은 경고(F-1229)
#   prose-assert-quiet      command 의 토큰 하나를 그 문장의 셀 이름으로 바꿨다 → F-1229 경고 없음
#   count-only-warn         command 가 WORK_DIR md 의 수 쌍(수 캡처 둘 + 비교)만 잰다 → 그 md 를 담은 경고(F-1228)
#   count-only-quiet        같은 command 에 셀 id 목록 인자를 붙였다 → F-1228 경고 없음
#   gate2-warn-line         계획 문서 Gate 2 절(하위 절 포함 · 다음 같은 수준 머리 전까지) 안 미검증 주장 수를 따로 센 줄(F-1230) —
#                           절 밖 주장은 세지 않는다(2건 · 전체 4건) · exit 0
#   gate2-warn-quiet        같은 문서의 절 머리만 Gate 1 로 바꿨다 → F-1230 줄 없음(일반 미검증 주장 WARN 4건은 남는다)
#   instrument-pending-accept       INSTRUMENT_REVIEW 게이트의 기준선 UNRUN(instrument-review:)을 --finalize 가 받는다(F-1231) —
#                                   합성 원장을 --baseline-probe → --finalize 로 실제로 돌린다(일반 게이트는 env 가 있어 FAIL)
#   instrument-other-unrun-refused  같은 원장에서 일반 게이트의 UNRUN(env 누락)은 --finalize 가 거부한다 · 원장은 확정되지 않는다
#   f980-*                  실행 게이트의 verify.counter(어기는 구현 broken · 떨어질 단언 fails) — 없음 · 셀 이름만 적음 · fails 가 비거나
#                           command 에 없는 이름이면 경고 · 둘 다 바로 적었거나 사람 확인이면 조용하다 · 적어도 원장 글은 같다
# 경고 셀은 exit 0 · 원장 생성 줄까지 본다(경고는 차단이 아니다). quiet 셀도 exit 0 · 원장 생성 줄이 있어야 PASS 다 —
#   판정기가 죽어서 조용한 것을 통과로 세지 않는다.
# 판정 줄은 정확히 `CELL <이름> PASS` 또는 `CELL <이름> FAIL` 이다 — 이유는 다음 줄 `DETAIL <이름> …`(원장 CHECK 가 줄 전체로 센다)
# 끝 — 판정한 셀 집합 = 기대 셀 집합(F-408) · 끝 줄 PLAN_WARN_OK
# exit: 0 전건 통과 · 1 단언 실패 · 3 준비 실패
# usage: run.sh [--tree <플러그인 트리>]
set -u

DONE=0 fail=0 TMP=""
finish() {
  local rc=$?
  [ -n "$TMP" ] && rm -rf "${TMP:?}"
  if [ "$rc" -ne 0 ] && [ "$rc" -ne 3 ] && [ "$DONE" -ne 1 ]; then echo "SETUP 판정 줄 없이 끝났다(exit $rc)"; exit 3; fi
  exit "$rc"
}
trap finish EXIT
setup_fail() { echo "SETUP $*"; exit 3; }

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)" || setup_fail "fixture 경로 해석 실패"
TREE="$(cd "$HERE/../../../.." && pwd)" || setup_fail "기본 트리 해석 실패"
while [ $# -gt 0 ]; do
  case "$1" in
    --tree) [ $# -ge 2 ] || setup_fail "--tree 에 경로가 없다"; TREE="$(cd "$2" 2>/dev/null && pwd)" || setup_fail "--tree 경로 없음: $2"; shift 2 ;;
    *) setup_fail "알 수 없는 인자: $1" ;;
  esac
done
EXPECT_CELLS="flag-conditional-warn flag-conditional-quiet prose-assert-warn prose-assert-quiet count-only-warn count-only-quiet
gate2-warn-line gate2-warn-quiet instrument-pending-accept instrument-other-unrun-refused
f980-missing-counter-said f980-manual-needs-none f980-cell-name-is-not-an-implementation f980-counter-names-no-check-said f980-counter-complete-quiet
f980-counter-keeps-ledger-same"
G="$TREE/scripts/gate_check.py"
P="$TREE/scripts/plan_integrity_check.py"
[ -f "$G" ] || setup_fail "gate_check.py 없음: $G"
[ -f "$P" ] || setup_fail "plan_integrity_check.py 없음: $P"
command -v python3 >/dev/null 2>&1 || setup_fail "python3 부재"

TMP="$(mktemp -d "${TMPDIR:-/tmp}/fz-plan-warn.XXXXXX")" || setup_fail "임시 폴더 실패"
# 입력은 한 곳만 다른 쌍으로 만든다 — 바꾸는 자리는 각 쌍의 주석에 적는다
python3 - "$TMP" <<'PY' || setup_fail "입력 준비 실패"
import json, os, sys
tmp = sys.argv[1]


def put(rel, text):
    path = os.path.join(tmp, rel)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text)


def plan(cmd, crit="합성 셀이 돈다", files=("x",), **more):
    return json.dumps({"title": "fixture", "scope": "plan-warnings", "steps": [
        {"id": "S1", "title": "합성 Step", "files": list(files),
         "verify": {"kind": "command", "criterion": crit, "command": cmd, "expect": "S1_OK", "side_effects": "none", **more}}]},
        ensure_ascii=False)


# 합성 러너 — live-cell 은 LIVE 를 켜는 인자가 있어야만 돈다
put("impl/tests/fixtures/fake/run.sh", "\n".join([
    "#!/bin/bash",
    "LIVE=''",
    "while [ $# -gt 0 ]; do",
    "  case \"$1\" in",
    "    --live) LIVE=1; shift ;;",
    "    *) exit 3 ;;",
    "  esac",
    "done",
    "echo 'CELL base-cell PASS'",
    "if [ -n \"$LIVE\" ]; then",
    "  echo 'CELL live-cell PASS'",
    "fi",
    ""]))
# F-1227 쌍 — 바꾸는 자리: 러너 인자(없음 ↔ 켜는 인자)
flag_cmd = "cd \"${FZ_IMPL_ROOT:?}\" && bash tests/fixtures/fake/run.sh@ARG@ | grep -qx 'CELL live-cell PASS' && echo S1_OK"
put("steps-flag-warn.json", plan(flag_cmd.replace("@ARG@", "")))
put("steps-flag-quiet.json", plan(flag_cmd.replace("@ARG@", " --live")))
# F-1229 쌍 — 바꾸는 자리: command 의 토큰 하나(그 문장에 없는 셀 ↔ 그 문장의 셀). 둘째 문장(단언 낱말 없음)의 S1_OK 는 세지 않는다
prose_crit = "음성 대조 셀 neg-cell 이 FAIL 을 쥔다. 출력 끝 줄은 S1_OK 다"
prose_cmd = "test -n @ARG@ && echo S1_OK"
put("steps-prose-warn.json", plan(prose_cmd.replace("@ARG@", "pos-cell"), crit=prose_crit))
put("steps-prose-quiet.json", plan(prose_cmd.replace("@ARG@", "neg-cell"), crit=prose_crit))
# F-1228 쌍 — 바꾸는 자리: md 경로 뒤 셀 id 목록 인자(없음 ↔ 있음)
count_cmd = ("python3 -c 'import re,sys; t=open(sys.argv[1],encoding=\"utf-8\").read(); "
             "m=re.search(r\"(\\d+)종 중 (\\d+)종\", t); sys.exit(0 if m and int(m.group(1))==int(m.group(2)) else 1)' "
             "\"$FZ_WORK_DIR/plan/plan-final.md\"@ARG@ && echo S1_OK")
made = ("{WORK_DIR}/plan/plan-final.md",)
put("steps-count-warn.json", plan(count_cmd.replace("@ARG@", ""), files=made))
put("steps-count-quiet.json", plan(count_cmd.replace("@ARG@", " cell-alpha cell-beta"), files=made))
# F-980 — 바꾸는 자리: verify.counter 하나
cell_cmd = "bash tests/x/run.sh f1-cell g1-cell && echo S1_OK"
bad = "늘 통과하는 구현"
for name, counter in {"full": {"broken": bad, "fails": ["f1-cell", "run.sh"]}, "names": {"broken": "f1-cell · g1-cell", "fails": ["f1-cell"]},
                      "blank": {"fails": ["f1-cell"]}, "nofails": {"broken": bad, "fails": []}, "text": bad,
                      "other": {"broken": bad, "fails": ["f1-cell", "h1-cell"]}, "part": {"broken": bad, "fails": ["f1"]}}.items():
    put(f"steps-counter-{name}.json", plan(cell_cmd, counter=counter))
put("steps-counter-none.json", plan(cell_cmd))
put("steps-counter-manual.json", plan("", kind="manual"))
# F-1230 쌍 — 바꾸는 자리: 절 머리(Gate 2 ↔ Gate 1). 절 안 주장 2건(하위 절 포함) · 절 밖 2건(앞 · 다음 같은 수준 절)
doc = "\n".join([
    "# 계획 v1",
    "",
    "머리 수치는 7개다.",
    "",
    "## @ARG@: Validation Passed",
    "",
    "표의 행은 30개다.",
    "",
    "### 세부",
    "",
    "노브는 31개다.",
    "",
    "## 다음 절",
    "",
    "남은 칸은 9개다.",
    ""])
put("doc-gate2.md", doc.replace("@ARG@", "Gate 2"))
put("doc-gate1.md", doc.replace("@ARG@", "Gate 1"))
# F-1231 원장 — 측정 게이트(INSTRUMENT_REVIEW · 검토 산출 없음) 하나 · 일반 게이트(ENV 선언) 하나. 두 셀은 같은 원장의 사본이고
#   다른 것은 실행 환경의 ENV 변수 하나다(있음 → 일반 게이트 FAIL · 없음 → UNRUN env-missing)
for cell in ("inst-accept", "inst-refuse"):
    root = os.path.join(tmp, cell)
    put(cell + "/gates/plan.md", "\n".join([
        "# Gates: plan-warnings instrument",
        "ROOT: " + root,
        "STATE: active",
        "BASELINE: required",
        "",
        "- [ ] G1: 계측 결과가 기준을 넘는다",
        "  CRITERION: 계측 결과가 기준을 넘는다",
        "  CHECK: echo metric ok",
        "  EXPECT: metric ok",
        "  SIDE_EFFECTS: none",
        "  INSTRUMENT_REVIEW: review.md before runs/*.json",
        "  EVIDENCE: pending",
        "",
        "- [ ] G2: 일반 게이트",
        "  CRITERION: 일반 게이트는 선언한 환경 변수가 있어야 돈다",
        "  CHECK: echo g2-before",
        "  EXPECT: g2 ok",
        "  SIDE_EFFECTS: none",
        "  ENV: FZ_PW_FIXTURE_ENV",
        "  EVIDENCE: pending",
        ""]))
PY

RAN=""
ran() { case " $RAN " in *" $1 "*) ;; *) RAN="${RAN:+$RAN }$1" ;; esac; }
ok() { ran "$1"; echo "CELL $1 PASS"; }
no() { ran "$1"; echo "CELL $1 FAIL"; echo "DETAIL $1 $2"; fail=$((fail + 1)); }
brief() { printf '%s' "$1" | tr '\n' '|' | cut -c1-240; }

# 원장 생성 — 바깥 FZ_IMPL_ROOT · FZ_WORK_DIR 를 물려받지 않는다(원장 CHECK 가 FZ_IMPL_ROOT 를 넣고 이 러너를 부른다)
fromplan() {   # 인자: 입력 이름(steps-<이름>.json) · 추가 인자… → OUT · RC
  local name="$1"; shift
  mkdir -p "$TMP/w-$name" || setup_fail "작업 폴더 실패: $name"
  OUT=$(env -u FZ_IMPL_ROOT -u FZ_WORK_DIR python3 "$G" --from-plan "$TMP/steps-$name.json" --root "$TMP/w-$name" \
    --out "$TMP/w-$name/gates/plan.draft.md" "$@" 2>&1); RC=$?
}
judge_warn() {   # 인자: 셀 · F 번호 · 경고 줄에 함께 있어야 할 조각… — 직전 fromplan 의 OUT · RC
  local cell="$1" fid="$2" line frag; shift 2
  line=$(printf '%s\n' "$OUT" | grep -E "^⚠️  S1: .*\\($fid\\)\$")
  for frag in "$@"; do line=$(printf '%s\n' "$line" | grep -F -- "$frag"); done
  if [ "$RC" -eq 0 ] && [ -n "$line" ] && printf '%s\n' "$OUT" | grep -q '^원장 생성: '; then ok "$cell"
  else no "$cell" "exit $RC · [$*] 를 담은 ($fid) 경고 줄 없음 · 출력: $(brief "$OUT")"; fi
}
judge_quiet() {   # 인자: 셀 · F 번호
  if [ "$RC" -eq 0 ] && printf '%s\n' "$OUT" | grep -q '^원장 생성: ' && ! printf '%s\n' "$OUT" | grep -qF -- "($2)"; then ok "$1"
  else no "$1" "exit $RC · ($2) 경고가 나왔거나 원장 생성 줄 없음 · 출력: $(brief "$OUT")"; fi
}

fromplan flag-warn --impl-root "$TMP/impl";   judge_warn flag-conditional-warn F-1227 "live-cell" "LIVE" "--live"
fromplan flag-quiet --impl-root "$TMP/impl";  judge_quiet flag-conditional-quiet F-1227
fromplan prose-warn;                          judge_warn prose-assert-warn F-1229 "neg-cell"
fromplan prose-quiet;                         judge_quiet prose-assert-quiet F-1229
fromplan count-warn;                          judge_warn count-only-warn F-1228 "plan/plan-final.md"
fromplan count-quiet;                         judge_quiet count-only-quiet F-1228

fromplan counter-none;     judge_warn f980-missing-counter-said F-980 "verify.counter: 칸이 없다"
fromplan counter-manual;   judge_quiet f980-manual-needs-none F-980
fromplan counter-names;    judge_warn f980-cell-name-is-not-an-implementation F-980 "verify.counter: broken 이 비었거나"
fromplan counter-blank;    judge_warn f980-cell-name-is-not-an-implementation F-980 "broken 이 비었거나"
fromplan counter-nofails;  judge_warn f980-counter-names-no-check-said F-980 "fails 가 비었다"
fromplan counter-text;     judge_warn f980-counter-names-no-check-said F-980 "verify.counter: fails 가 비었다"
fromplan counter-other;    judge_warn f980-counter-names-no-check-said F-980 "verify.counter: fails 의 h1-cell 이"
fromplan counter-part;     judge_warn f980-counter-names-no-check-said F-980 "verify.counter: fails 의 f1 이"
fromplan counter-full;     judge_quiet f980-counter-complete-quiet F-980
if ! printf '%s\n' "$OUT" | grep -qF "모르는 칸" && grep -q '^  CHECK: ' "$TMP/w-counter-full/gates/plan.draft.md" \
   && diff <(grep -v '^ROOT: ' "$TMP/w-counter-none/gates/plan.draft.md") <(grep -v '^ROOT: ' "$TMP/w-counter-full/gates/plan.draft.md") >/dev/null
then ok f980-counter-keeps-ledger-same; else no f980-counter-keeps-ledger-same "원장 글이 달라졌거나 모르는 칸으로 알렸다 · 출력: $(brief "$OUT")"; fi

G2LINE="  WARN Gate 2 절 미검증 주장 2건 — 질문 전에 재측정(F-1230)"
out=$(python3 "$P" --plan-doc "$TMP/doc-gate2.md" 2>&1); rc=$?
if [ "$rc" -eq 0 ] && printf '%s\n' "$out" | grep -qxF -- "$G2LINE" && printf '%s\n' "$out" | grep -qF -- "WARN 미검증 주장 4건"; then ok gate2-warn-line
else no gate2-warn-line "exit $rc · 줄 '$G2LINE' 또는 전체 4건 줄 없음 · 출력: $(brief "$out")"; fi
out=$(python3 "$P" --plan-doc "$TMP/doc-gate1.md" 2>&1); rc=$?
if [ "$rc" -eq 0 ] && ! printf '%s\n' "$out" | grep -qF -- "(F-1230)" && printf '%s\n' "$out" | grep -qF -- "WARN 미검증 주장 4건"; then ok gate2-warn-quiet
else no gate2-warn-quiet "exit $rc · F-1230 줄이 나왔거나 전체 4건 줄 없음 · 출력: $(brief "$out")"; fi

# F-1231 — 기준선 → 확정을 실제로 돈다. 일반 게이트 G2 는 env 가 있으면 FAIL(구현 전 실패) · 없으면 UNRUN
L="$TMP/inst-accept/gates/plan.md"
probe=$(env FZ_PW_FIXTURE_ENV=1 python3 "$G" --baseline-probe "$L" 2>&1); prc=$?
fin=$(env FZ_PW_FIXTURE_ENV=1 python3 "$G" --finalize "$L" 2>&1); frc=$?
if [ "$prc" -eq 0 ] && printf '%s\n' "$probe" | grep -q '^BASELINE G1 UNRUN .*reason=instrument-review:' \
   && printf '%s\n' "$probe" | grep -q '^BASELINE G2 FAIL' && [ "$frc" -eq 0 ] && grep -qx 'APPROVED: yes' "$L"; then ok instrument-pending-accept
else no instrument-pending-accept "기준선 exit $prc · 확정 exit $frc · 기준선: $(brief "$probe") · 확정: $(brief "$fin")"; fi
L="$TMP/inst-refuse/gates/plan.md"
probe=$(env -u FZ_PW_FIXTURE_ENV python3 "$G" --baseline-probe "$L" 2>&1); prc=$?
fin=$(env -u FZ_PW_FIXTURE_ENV python3 "$G" --finalize "$L" 2>&1); frc=$?
if [ "$prc" -eq 0 ] && printf '%s\n' "$probe" | grep -q '^BASELINE G2 UNRUN .*reason=env-missing:FZ_PW_FIXTURE_ENV' \
   && [ "$frc" -ne 0 ] && printf '%s\n' "$fin" | grep -qF -- "G2: 기준선 UNRUN — env-missing" && ! grep -qx 'APPROVED: yes' "$L"; then ok instrument-other-unrun-refused
else no instrument-other-unrun-refused "기준선 exit $prc · 확정 exit $frc · 기준선: $(brief "$probe") · 확정: $(brief "$fin")"; fi

want=$(printf '%s\n' $EXPECT_CELLS | LC_ALL=C sort -u); got=$(printf '%s\n' $RAN | LC_ALL=C sort -u)
if [ "$want" = "$got" ]; then echo "SET PASS 판정한 셀 = 기대 셀 ($(printf '%s\n' "$want" | grep -c .)개)"
else
  echo "SET FAIL 빠짐 [$(comm -23 <(printf '%s\n' "$want") <(printf '%s\n' "$got") | tr '\n' ' ')] · 남음 [$(comm -13 <(printf '%s\n' "$want") <(printf '%s\n' "$got") | tr '\n' ' ')]"
  fail=$((fail + 1))
fi
echo
echo "$fail 건 실패"
DONE=1
[ "$fail" -eq 0 ] || exit 1
echo "PLAN_WARN_OK"
