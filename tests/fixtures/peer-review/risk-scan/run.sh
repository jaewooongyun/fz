#!/bin/bash
# risk_scan.py 회귀 판정 — expected.json 과 실제 출력을 대조한다.
#
# ⛔ 눈으로 보지 않는다. 표를 읽고 "맞네" 하는 것은 판정이 아니다 —
#    다음 사람이 같은 표를 다시 읽어야 하고, 기대값이 어디에도 고정되지 않는다.
#
# 비교 키: risk · added_lines · tier_delta · files · removed_paths · categories · runtime_axes · doc_contract_deleted · plugin_refs ·
#   convention_deviations · pr_tests — 셀의 expected 에 적힌 키만 본다. 셀 이름 폴더 `<셀>.head/` 가 있으면 `--head` 로 넘긴다(F-516 형제 대조).
#   셀의 `env`({이름: 값})는 그 셀의 risk_scan 실행에만 더한다(관점 축 프로젝트 토큰 env — F-083). 셀에 env 가 없으면 FZ_RISK_* 는 비운다.
#   셀의 `convention_md_has`(문자열 목록)는 `--convention-md` 산출(렌즈가 읽는 evidence-convention.md)에 각 문자열이 있어야 한다(F-516).
#   셀의 `detail_net`({카테고리: net_tokens})는 그 카테고리의 토큰별 순변화를 본다 — categories 만 보면 어느 갈래가 걸렸는지 모른다(F-083).
#   removed_paths = 삭제 행이 1줄 이상 귀속된 경로(정렬). --json 출력에 없는 값이라 risk_scan.py 를 모듈로 읽어
#   added_lines_by_file 의 removed 키를 본다(F-381 — 수정 전 트리는 삭제 파일을 '/dev/null' 한 키로 모았다).
# 셀 tier-rerun-keeps-convention(F-909): gather 처럼 --head 로 risk.json 을 쓴 작업 폴더에서 modules/peer-review-tiers.md 자동 선택 bash 의
#   risk_scan 재실행 줄(`if ! python3 … risk_scan.py` ~ 그 `fi`)을 문서에서 뽑아 그대로 돌린 뒤 risk.json 의 convention_deviations 가 남아 있어야 한다
#   (gather 값과 같음). --head 를 빼고 다시 돌리면 그 키가 사라진다 — 문서 줄을 되돌린 기준이 FAIL
# usage: run.sh [--tree <플러그인 트리>]   그 트리의 risk_scan.py 를 이 폴더의 expected.json · patch 로 판정한다
#        (기본: 이 fixture 가 든 트리 — health-check 는 인자 없이 부른다)
# exit: 0 전건 일치 / 1 불일치 / 3 준비 실패(인자 · risk_scan.py · expected.json · 셀 patch 부재 · risk_scan 비0 ·
#       JSON 아님 · 단언기 예외 · 판정 줄 없이 끝남)
#   ⛔ 준비 실패를 1 로 내면 '기준 트리 exit 1' 이 결함 재현 없이 통과한다 — 그래서 3 이다.
set -uo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TREE="$(cd "$HERE/../../../.." && pwd)"
while [ $# -gt 0 ]; do
  case "$1" in
    --tree) [ $# -ge 2 ] || { echo "PREP  --tree 에 경로가 없다"; exit 3; }
            TREE="$(cd "$2" 2>/dev/null && pwd)" || { echo "PREP  --tree 경로 없음: $2"; exit 3; }; shift 2 ;;
    *) echo "PREP  알 수 없는 인자: $1 (사용법: run.sh [--tree <dir>])"; exit 3 ;;
  esac
done
SCAN="$TREE/skills/fz-peer-review/scripts/risk_scan.py"
EXPECTED="$HERE/expected.json"

command -v python3 >/dev/null 2>&1 || { echo "PREP  python3 부재"; exit 3; }
[ -f "$SCAN" ] || { echo "PREP  risk_scan.py 를 찾을 수 없다: $SCAN"; exit 3; }
[ -f "$EXPECTED" ] || { echo "PREP  expected.json 이 없다"; exit 3; }

out="$(PYTHONDONTWRITEBYTECODE=1 python3 -B - "$SCAN" "$EXPECTED" "$HERE" 2>&1 <<'PY'
import importlib.util, json, os, shutil, subprocess, sys, tempfile, traceback


def _crash(*exc):   # 단언기 고장은 3 — 미처리 예외의 기본 exit 1 은 '불일치' 와 구별되지 않는다
    traceback.print_exception(*exc)
    sys.stdout.flush()
    os._exit(3)


sys.excepthook = _crash
sys.dont_write_bytecode = True
scan, expected_path, here = sys.argv[1], sys.argv[2], sys.argv[3]
cases = json.load(open(expected_path, encoding="utf-8"))["cases"]
KEYS = ("risk", "added_lines", "tier_delta", "files", "removed_paths", "categories", "runtime_axes", "doc_contract_deleted",
        "plugin_refs", "convention_deviations", "pr_tests")
BASE_ENV = {k: v for k, v in os.environ.items() if not k.startswith("FZ_RISK_")}   # 사용자 셸의 토큰 env 가 셀 판정을 바꾸지 않게


class Prep(Exception):
    """fixture 자신의 준비 실패 — exit 3."""


def removed_paths(text):
    spec = importlib.util.spec_from_file_location("risk_scan_under_test", scan)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    if not callable(getattr(mod, "added_lines_by_file", None)):
        raise Prep("added_lines_by_file 이 없다 — removed_paths 를 잴 수 없다: %s" % scan)
    removed = mod.added_lines_by_file(text)[1]
    return sorted(k for k, v in removed.items() if v)


fail = 0
tmp = tempfile.mkdtemp(prefix="risk-scan-md-")
try:
    for name in sorted(cases):
        patch = os.path.join(here, name + ".patch")
        if not os.path.exists(patch):
            raise Prep("%s: fixture 파일 없음" % name)
        head = os.path.join(here, name + ".head")
        md = os.path.join(tmp, name + ".md")
        r = subprocess.run([sys.executable, "-B", scan, patch, "--json"]
                           + (["--head", head, "--convention-md", md] if os.path.isdir(head) else []),
                           capture_output=True, text=True, env=dict(BASE_ENV, **cases[name].get("env", {})))
        if r.returncode != 0:
            raise Prep("%s: risk_scan exit %d — %s" % (name, r.returncode, " ⏎ ".join(r.stderr.strip().splitlines())[-200:]))
        try:
            got = json.loads(r.stdout)
        except ValueError:
            raise Prep("%s: risk_scan 출력이 JSON 이 아니다" % name)
        exp = cases[name]
        if "removed_paths" in exp:
            with open(patch, encoding="utf-8", errors="replace") as fh:
                got["removed_paths"] = removed_paths(fh.read())
        bad = [k for k in KEYS if k in exp and got.get(k) != exp[k]]
        if "detail_net" in exp:
            got["detail_net"] = {k: (got.get("detail") or {}).get(k, {}).get("net_tokens") for k in exp["detail_net"]}
            if got["detail_net"] != exp["detail_net"]:
                bad.append("detail_net")
        if "convention_md_has" in exp:
            text = open(md, encoding="utf-8").read() if os.path.isfile(md) else ""
            got["convention_md_has"] = [x for x in exp["convention_md_has"] if x in text]
            if got["convention_md_has"] != exp["convention_md_has"]:
                bad.append("convention_md_has")
        if bad:
            detail = ", ".join("%s: %s≠%s" % (k, got.get(k), exp[k]) for k in bad)
            print("FAIL  %-32s %s" % (name, detail)); fail += 1
        else:
            print("PASS  %-32s risk=%d added=%d" % (name, got["risk"], got["added_lines"]))

    # ── tier-rerun-keeps-convention (F-909) — Tier 결정 bash 가 gather 의 risk.json 을 다시 쓸 때 --head 를 넘기는가 ──
    tree = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(scan)))))
    doc = os.path.join(tree, "modules", "peer-review-tiers.md")
    lines = open(doc, encoding="utf-8").read().splitlines() if os.path.isfile(doc) else []
    start = next((k for k, ln in enumerate(lines) if ln.lstrip().startswith("if ! python3") and "risk_scan.py" in ln), None)
    end = next((k for k in range((start or 0) + 1, len(lines)) if lines[k].strip() == "fi"), None) if start is not None else None
    if start is None or end is None:
        raise Prep("tier-rerun: %s 에서 risk_scan 재실행 줄을 찾지 못했다" % doc)
    block = "\n".join(lines[start:end + 1])
    src = "f516-convention-deviation-collected"
    wd = os.path.join(tmp, "tier-rerun-wd")
    os.makedirs(wd)
    shutil.copy(os.path.join(here, src + ".patch"), os.path.join(wd, "diff.patch"))
    shutil.copytree(os.path.join(here, src + ".head"), os.path.join(wd, "head"))
    conv_md = os.path.join(wd, "evidence-convention.md")
    g = subprocess.run([sys.executable, "-B", scan, os.path.join(wd, "diff.patch"), "--json", "--head", os.path.join(wd, "head"),
                        "--convention-md", conv_md], capture_output=True, text=True, env=BASE_ENV)   # gather.sh 와 같은 인자
    if g.returncode != 0:
        raise Prep("tier-rerun: gather 꼴 risk_scan exit %d" % g.returncode)
    open(os.path.join(wd, "risk.json"), "w", encoding="utf-8").write(g.stdout)
    before = json.loads(g.stdout).get("convention_deviations")
    md_before = open(conv_md, encoding="utf-8").read()
    if not before:
        raise Prep("tier-rerun: 전제 불성립 — gather 꼴 risk.json 에 convention_deviations 가 비었다")
    t = subprocess.run(["bash", "-c", block], capture_output=True, text=True, env=dict(BASE_ENV, FZ_PLUGIN_ROOT=tree, WORK_DIR=wd))
    try:
        after = json.load(open(os.path.join(wd, "risk.json"), encoding="utf-8")).get("convention_deviations", "키 없음")
    except (OSError, ValueError):
        after = "risk.json 없음 · 판독 불가"
    md_kept = os.path.isfile(conv_md) and open(conv_md, encoding="utf-8").read() == md_before
    if t.returncode == 0 and after == before and md_kept:
        print("PASS  %-32s convention_deviations %d행 유지 · evidence-convention.md 그대로" % ("tier-rerun-keeps-convention", len(before)))
    else:
        print("FAIL  %-32s 재실행 exit %d · convention_deviations: %s · evidence-convention.md 유지 %s"
              % ("tier-rerun-keeps-convention", t.returncode, "같음" if after == before else str(after)[:80], md_kept)); fail += 1
    total = len(cases) + 1
except Prep as e:
    print("PREP  %s" % e)
    sys.stdout.flush()
    os._exit(3)

shutil.rmtree(tmp, ignore_errors=True)
print()
print("%d/%d 통과" % (total - fail, total))
print("RISK-SCAN-CELLS=%d PASS=%d FAIL=%d" % (total, total - fail, fail))
sys.stdout.flush()
os._exit(1 if fail else 0)
PY
)"
rc=$?
printf '%s\n' "$out"
last="$(printf '%s\n' "$out" | LC_ALL=C grep -E '^RISK-SCAN-CELLS=[0-9]+ PASS=[0-9]+ FAIL=[0-9]+$' | tail -1)"
case "$rc" in
  0) [ -n "$last" ] && [ "$last" != "${last%FAIL=0}" ] && exit 0 ;;
  1) [ -n "$last" ] && [ "$last" = "${last%FAIL=0}" ] && exit 1 ;;
  3) exit 3 ;;
esac
echo "PREP  판정 줄 없이 끝났다 — 단언기 exit $rc (신호 · 비정상 종료). 불일치(1)로 읽지 않는다"
exit 3
