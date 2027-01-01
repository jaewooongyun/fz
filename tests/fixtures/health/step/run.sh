#!/bin/bash
# gpt-cli: real — 사본에서 health-check 전체 · --step 을 돈다(§4.5 check-gpt-flags 가 실제 GPT CLI 의 --help 를 부른다)
# @health-scope: harness
# @slow: 트리 사본에서 Step 경계 점검을 경우마다 실제로 돈다
# step — `health-check.sh --step`(F-1059 · F-1057 · F-1040) 실제 실행 셀. 선택기 self-test 는 고르는 것만 본다 — 여기서는
#   고른 것이 실제로 불리고 · 실패가 전파되고 · 정적 행이 빠지지 않는지를 트리 사본에서 잰다.
#
# 사본(.git 제외)에서 러너를 전부 지우고 판정 지점을 심는다.
#   러너   tests/fixtures/zzstep/fail/run.sh  — 바꾼 러너(골라져야 한다) · `FAIL` 표지 exit 1
#          tests/fixtures/zzstep/other/run.sh — 무관 러너(골라지면 안 된다) · 돌면 사본 밖 표지 파일을 만든다
#   스크립트 scripts/zz_step_probe.py          — 바꾼 스크립트 · `--self-test` 가 FAIL exit 1
#          단일 출처 검사기(scripts/ · 이름은 아래에서 나눠 적는다) — 정적 행 스텁 · 위반 exit 1(self-test 는 통과)
#          scripts/zz_deep{lib,mid,top}.py      — 간접 사슬(lib ← mid ← top) · 끝을 부르는 러너 zzstep/deep
# 무거운 실행 두 번(같은 사본 · 같은 심기): 전체 1 · --step 1 — 정적 행 이름 집합 대조 · 세 주입 실패가 각각 ⛔ 행 · 무관 러너 표지
#   (전체 실행에서는 만들어져야 한다 — 대조군). 가벼운 실행 넷: 고를 시험 0 · 섞인 변경의 고를 시험 0 · 간접 사슬 · 이동(뒤 둘은 --select-only — 선택 블록에서 끝난다).
# exit: 0 전건 통과 · 1 셀 FAIL · 2 중첩 실행(UNRUN) · 3 준비 실패
# ⛔ 중첩 가드: 사본 health-check 가 이 러너를 다시 부르면 UNRUN exit 2(사본의 러너는 지우지만 가드도 둔다 — 지우기가 빠지면
#    사본이 사본을 부른다). 이 러너는 health-check.sh 를 적어 --step 이 허브 변경에 이 러너를 고른다.
# usage: run.sh [--tree <플러그인 루트>]
set -u
if [ -n "${FZ_HEALTH_STEP_FIXTURE:-}" ]; then
  echo "UNRUN: 중첩 실행 — 바깥 step 러너가 이 사본을 판정하는 중"
  exit 2
fi
R="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../../.." && pwd)"
while [ $# -gt 0 ]; do
  case "$1" in
    --tree) [ $# -ge 2 ] || { echo "SETUP --tree 에 경로가 없다"; exit 3; }
            R="$(cd "$2" 2>/dev/null && pwd)" || { echo "SETUP --tree 경로 없음: $2"; exit 3; }; shift 2 ;;
    *) echo "SETUP 알 수 없는 인자: $1"; exit 3 ;;
  esac
done
[ -f "$R/scripts/health-check.sh" ] || { echo "SETUP health-check 없음: $R"; exit 3; }
command -v rsync >/dev/null 2>&1 || { echo "SETUP rsync 부재 — 사본을 만들 수 없다"; exit 3; }
X="$(mktemp -d)"; trap 'rm -rf "$X"' EXIT
C="$X/copy"
rsync -a --exclude .git "$R/" "$C/" || { echo "SETUP 사본 생성 실패"; exit 3; }

python3 - "$C" "$X/other-ran" <<'PY' || { echo "SETUP plant 실패"; exit 3; }
import pathlib, sys
c, marker = pathlib.Path(sys.argv[1]), sys.argv[2]
for p in (list(c.glob("tests/fixtures/*/*/run.sh")) + list(c.glob("tests/workflows/*.js")) + list(c.glob("tests/lib/*.test.js"))
          + list(c.glob("tests/fixtures/*/run.sh"))):
    p.unlink()
def put(rel, body):
    p = c / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(body, encoding="utf-8")
put("tests/fixtures/zzstep/fail/run.sh", "#!/bin/bash\necho 'FAIL zzstep-planted-runner'\nexit 1\n")
put("tests/fixtures/zzstep/other/run.sh", f"#!/bin/bash\ntouch '{marker}'\necho ok\n")
probe = (   # 심을 코드 문자열 — 따옴표로 시작하는 줄이라 배선 대조가 이 러너의 플래그로 읽지 않는다
    "import sys\nif __name__ == '__main__' and '--self-test' in sys.argv:\n    print('  FAIL zz-step-planted-selftest')\n"
    "    print('self-test 0/1 passed')\n    sys.exit(1)\n")
stub = (
    "import sys\nif '--self-test' in sys.argv:\n    print('self-test planted-stub'); sys.exit(0)\n"
    "print('VIOLATION zz-step-planted-static'); sys.exit(1)\n")
put("tests/fixtures/zzstep/deep/run.sh", "#!/bin/bash\npython3 \"$R/scripts/zz_deeptop.py\"\n")
put("scripts/zz_step_probe.py", probe)
# 스크립트 이름은 나눠 적는다 — 이 러너는 그 파일을 스텁으로 덮어써 실제 내용에 기대지 않는다. 이름을 그대로 적으면 선택기가
#   그 파일이 읽는 스킬 문서 글롭을 이 러너의 의존으로 읽어 문서 한 줄 변경에도 이 러너를 고른다(F-1101)
ss = c / "scripts" / ("check_single_source" ".py")
assert ss.is_file()
ss.write_text(stub, encoding="utf-8")
put("scripts/zz_deeplib.py", "x = 1\n")
put("scripts/zz_deepmid.py", "import zz_deeplib\n")
put("scripts/zz_deeptop.py", "import zz_deepmid\n")
PY

run() { (cd "$X" && FZ_HEALTH_STEP_FIXTURE=1 FZ_RUN_STATE="$X/state" bash "$C/scripts/health-check.sh" "$@" 2>&1); }
run > "$X/full.out"; full_rc=$?
[ -f "$X/other-ran" ]; other_full=$?
rm -f "$X/other-ran"
run --step --changed scripts/zz_step_probe.py --changed tests/fixtures/zzstep/fail/run.sh > "$X/step.out"; step_rc=$?
[ -f "$X/other-ran" ]; other_step=$?
run --step --changed hooks/zz-zero-probe.sh > "$X/zero.out"; zero_rc=$?
run --step --select-only --changed scripts/zz_deeplib.py > "$X/deep.out"; deep_rc=$?
run --step --changed scripts/zz_step_probe.py --changed schemas/zz.json > "$X/mixed.out"; mixed_rc=$?
printf 'R100\tscripts/zz_deeplib.py\tscripts/zz_deeplib2.py\n' > "$X/move.txt"
run --step --select-only --changed-from "$X/move.txt" > "$X/move.out"; move_rc=$?
# F-1067 — 실패 상세가 범주의 항목을 전부 싣는가: 같은 범주(cited-selftest-count)에 낡은 수 세 곳을 심고 선검사를 돈다
python3 - "$C" <<'PY' || { echo "SETUP F-1067 plant 실패"; exit 3; }
import pathlib, re, sys
c = pathlib.Path(sys.argv[1])
for rel, pat in (("docs/completion-gates.md", r"gate_stop_hook\.py --self-test\s+# \d+/\d+ passed"),
                 ("modules/gates.md", r"gate_stop_hook\.py --self-test` \(\*\*\d+케이스"),
                 ("examples/hooks.json.example", r"gate_stop_hook\.py --self-test \(\d+케이스")):
    p = c / rel
    t, k = re.subn(pat, lambda m: re.sub(r"\d+", "107", m.group(0)), p.read_text(encoding="utf-8"), count=1)
    assert k == 1, rel
    p.write_text(t, encoding="utf-8")
PY
run --preflight > "$X/fresh.out"; fresh_rc=$?

python3 - "$X" "$full_rc" "$step_rc" "$other_full" "$other_step" "$zero_rc" "$deep_rc" "$move_rc" "$fresh_rc" "$mixed_rc" "$C" <<'PY'
import pathlib, re, subprocess, sys
X = pathlib.Path(sys.argv[1])
full_rc, step_rc, other_full, other_step, zero_rc, deep_rc, move_rc, fresh_rc, mixed_rc = map(int, sys.argv[2:11])
out = {k: (X / f"{k}.out").read_text(encoding="utf-8", errors="replace") for k in ("full", "step", "zero", "deep", "mixed", "move", "fresh")}
TABLE = re.compile(r"^검사\s+exit\s+비고", re.M)   # 표 머리 — 있으면 검사를 돌렸다
ROW = re.compile(r"^(✅|⛔|⏸) (.+?)\s+(-?\d+|UNRUN)(?:\s|$)", re.M)
rows = {k: {m.group(2): m.group(1) for m in ROW.finditer(out[k])} for k in ("full", "step")}
if len(rows["full"]) < 10:
    print(f"SETUP 전체 실행 표를 읽지 못했다(행 {len(rows['full'])}개 · rc {full_rc})")
    print("\n".join(out["full"].splitlines()[-8:]))
    sys.exit(3)
SELF = "바뀐 스크립트 self-test (zz_step_probe.py)"
unrun = any(v == "⏸" for v in rows["step"].values())
not_green = step_rc == 1 or (step_rc == 2 and unrun and "추가로 실패한 검사도 있다" in out["step"])
fails = 0
def cell(name, ok, why):
    global fails
    print(f"PASS {name}" if ok else f"FAIL {name} — {why}")
    fails += 0 if ok else 1
static_full = set(rows["full"])
static_step = set(rows["step"]) - {SELF}
cell("f1059-step-static-rows-match-full", static_step == static_full,
     f"전체에만 {sorted(static_full - static_step)} · step 에만 {sorted(static_step - static_full)}")
cell("f1059-step-injected-runner-fails",
     rows["step"].get("회귀 오라클") == "⛔" and "1/1 실패 — fail" in out["step"] and not_green,
     f"회귀 오라클 {rows['step'].get('회귀 오라클')} · rc {step_rc}")
cell("f1059-step-injected-static-fails", rows["step"].get("단일 출처 계약") == "⛔" and not_green,
     f"단일 출처 계약 {rows['step'].get('단일 출처 계약')} · rc {step_rc}")
cell("f1059-step-injected-selftest-fails", rows["step"].get(SELF) == "⛔" and not_green,
     f"{SELF} {rows['step'].get(SELF)} · rc {step_rc}")
cell("f1059-step-not-selected-not-run", other_full == 0 and other_step != 0,
     f"무관 러너 표지 — 전체 {'있음' if other_full == 0 else '없음(대조군 깨짐)'} · step {'있음' if other_step == 0 else '없음'}")
# 좁힌 실행의 통과 기록 — 사본은 러너를 지워 초록이 될 수 없어 report_and_exit 만 떼어 '전부 초록 · 표지 없음' 으로 부른다.
#   STEP_NARROW=1 이면 기록기를 부르지 않고, 대조(STEP_NARROW=0)는 부른다 — 대조가 깨지면 이 셀은 아무것도 재지 못한 것이다
RECORDER = (   # 심을 기록기 — 따옴표로 시작하는 줄이라 배선 대조가 이 러너의 플래그로 읽지 않는다
    "import pathlib, sys\na = sys.argv\nif '--record-pass' in a:\n"
    "    pathlib.Path(a[a.index('--record-pass') + 1], 'RECORDED').write_text(' '.join(a[a.index('--via') + 1:] if '--via' in a else []))\n")
fn = re.search(r"^report_and_exit\(\) \{.*?^\}", (pathlib.Path(sys.argv[11]) / "scripts/health-check.sh").read_text(encoding="utf-8"), re.S | re.M)
said = {}   # 시각 → 출하 게이트가 읽는 줄(차이만 돈 통과는 그쪽이 적는다)
def recorded(narrow, at=""):
    fake = X / f"rae{narrow}{at}"
    (fake / "scripts").mkdir(parents=True)
    (fake / "scripts/health_select.py").write_text(RECORDER, encoding="utf-8")
    body = (f"machine_load(){{ :; }}\nROOT='{fake}'; NAMES=(a); CODES=(0); NOTES=(ok); SKIP_N=0; UNRUN=0; DETAIL_OUT=''; "
            f"LINT_OUT=''; STEP_NARROW={narrow}; PASS_VIA=full; PASS_AT='{at}'\n{fn.group(0) if fn else 'report_and_exit(){ :; }'}\nreport_and_exit\n")
    r = subprocess.run(["bash", "-c", body], capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=60)
    said[at] = [ln for ln in r.stdout.splitlines() if ln.startswith("REUSED-OLDEST")]
    return (fake / "RECORDED").read_text() if (fake / "RECORDED").exists() else None
# 실행기가 남긴 `reused` 한 줄(수 · 가장 이른 실행 시각)을 표와 통과 기록이 받는가 — 판정 함수만 떼어, 결과 파일을 심는 가짜 실행기로 부른다
HC = (pathlib.Path(sys.argv[11]) / "scripts/health-check.sh").read_text(encoding="utf-8")
def reused(line):
    fake = X / f"reused{len(line)}"
    (fake / "scripts").mkdir(parents=True)
    files = {"0.rc": "0", "0.out": "PASS", **({"reused": line} if line else {})}
    (fake / "scripts/run_runners.py").write_text(
        f"import pathlib, sys\na = sys.argv\nfor f, body in {files!r}.items():\n    pathlib.Path(a[a.index('--out-dir') + 1], f).write_text(body)\n", encoding="utf-8")
    fns = [re.search(rf"^{n}\(\) \{{.*?^\}}", HC, re.S | re.M) for n in ("classify", "chk_runners")]
    init = re.search(r"^HARNESS_SKIP=\(\).*$", HC, re.M)
    body = "\n".join(["set -u", init.group(0) if init else "", *(f.group(0) if f else "" for f in fns), f"ROOT='{fake}'; STEP_NARROW=0; UNRUN=0",
                      'record() { [ "$1" = "러너 시간" ] || echo "ROW $3"; }; detail() { :; }', f"chk_runners '{sys.argv[11]}/tests/fixtures/zzstep/other/run.sh'", 'echo "AT $PASS_AT"'])
    r = subprocess.run(["bash", "-c", body], capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=60)
    return r.stdout.split("\n")[:-1] or r.stderr
marker = "⛔ Step 경계(--step) — 회귀 오라클을 러너 1개 · 바꾼 스크립트 self-test 1개로 좁혔다 · 출하 게이트 아님"
narrow_rec, control_rec, at_rec = recorded(1), recorded(0), recorded(0, "123")
cell("f1059-step-no-pass-receipt", fn is not None and marker in out["step"].splitlines() and narrow_rec is None and control_rec == "full",   # 기록 = 실제로 돈 전체 통과(via=full)
     f"함수 {'있음' if fn else '없음'} · 표지 {'있음' if marker in out['step'] else '없음'} · 좁힘 기록 {narrow_rec} · 대조 기록 {control_rec}")
runs = [reused("2 200\n"), reused("")]
cell("f1101-pass-record-gets-earliest-run-time", at_rec == "full --at 123" and said == {"": [], "123": ["REUSED-OLDEST 123"]} and runs == [["ROW 1개 전건 통과 · 같은 트리 재사용 2개", "AT 200"], ["ROW 1개 전건 통과", "AT "]], f"기록기에 준 인자 {at_rec!r} · 낸 줄 {said} · 읽은 시각 {runs}")
zl = "HEALTH-SELECT full 좁힘 불가 — 고를 시험 0: hooks/zz-zero-probe.sh · 전체 실행 필요"
cell("f1059-step-zero-exit2", zero_rc == 2 and zl in out["zero"].splitlines() and not TABLE.search(out["zero"]),
     f"rc {zero_rc} · 줄 {'있음' if zl in out['zero'] else '없음'}")
dl = "HEALTH-SELECT step-run=tests/fixtures/zzstep/deep/run.sh"
cell("f1101-step-indirect-chain-followed", deep_rc == 0 and dl in out["deep"].splitlines() and "전체 실행 필요" not in out["deep"],
     f"rc {deep_rc} · 줄 {'있음' if dl in out['deep'] else '없음'}")
ml = "HEALTH-SELECT full 좁힘 불가 — 고를 시험 0: schemas/zz.json · 전체 실행 필요"
cell("f1357-step-mixed-zero-exit2", mixed_rc == 2 and ml in out["mixed"].splitlines() and not TABLE.search(out["mixed"]),
     f"rc {mixed_rc} · 줄 {'있음' if ml in out['mixed'] else '없음'}")
msel = [ln for ln in out["move"].splitlines() if ln.startswith("HEALTH-SELECT ")]
cell("f1059-step-move-select-only-full",
     move_rc == 0 and msel[:1] == ["HEALTH-SELECT mode=full reason=move-or-delete:R:scripts/zz_deeplib.py"]
     and not any(ln.startswith("HEALTH-SELECT step-") for ln in msel), f"rc {move_rc} · {msel[:2]}")
det = out["fresh"].split("── 실패 상세 ──", 1)[-1].split("── 계약 lint", 1)[0]
want = ("docs/completion-gates.md:", "modules/gates.md:", "examples/hooks.json.example:")
# 사본은 러너를 지워 미실행 범주가 함께 나온다 — 선검사가 통과하지 않았는지(비0)와 상세 내용만 본다
cell("f1067-fresh-detail-all-items", fresh_rc != 0 and "■ cited-selftest-count (3건)" in det and all(w in det for w in want),
     f"rc {fresh_rc} · 상세에 {[w for w in want if w in det]}")
print(f"step: {'PASS' if not fails else 'FAIL'} ({12 - fails}/12)")
sys.exit(1 if fails else 0)
PY
