#!/bin/bash
# risk_scan.py 회귀 판정 — expected.json 과 실제 출력을 대조한다.
#
# ⛔ 눈으로 보지 않는다. 표를 읽고 "맞네" 하는 것은 판정이 아니다 —
#    다음 사람이 같은 표를 다시 읽어야 하고, 기대값이 어디에도 고정되지 않는다.
#
# 비교 키: risk · added_lines · files · removed_paths · categories · runtime_axes · doc_contract_deleted · plugin_refs ·
#   convention_deviations · pr_tests — 셀의 expected 에 적힌 키만 본다. 셀 이름 폴더 `<셀>.head/` 가 있으면 `--head` 로 넘긴다(F-516 형제 대조).
#   `f1080-*` 는 pr_tests 가 더한 스위트(suites)와 있던 스위트(existing)를 가르는지 본다(F-1080).
#   셀의 `env`({이름: 값})는 그 셀의 risk_scan 실행에만 더한다(관점 축 프로젝트 토큰 env — F-083). 셀에 env 가 없으면 FZ_RISK_* 는 비운다.
#   셀의 `convention_md_has`(문자열 목록)는 `--convention-md` 산출(렌즈가 읽는 evidence-convention.md)에 각 문자열이 있어야 한다(F-516).
#   셀의 `patch` 는 다른 셀의 patch 를 함께 쓸 때 그 이름이다. 셀의 `no_table` 은 감지 표(modules/domains/*/plugin-refs.md)가 없는 뿌리에 둔 판독기 사본으로 잰다.
#   셀의 `detail_net`({카테고리: net_tokens})는 그 카테고리의 토큰별 순변화를 본다 — categories 만 보면 어느 갈래가 걸렸는지 모른다(F-083).
#   removed_paths = 삭제 행이 1줄 이상 귀속된 경로(정렬). --json 출력에 없는 값이라 risk_scan.py 를 모듈로 읽어
#   added_lines_by_file 의 removed 키를 본다(F-381 — 수정 전 트리는 삭제 파일을 '/dev/null' 한 키로 모았다).
# 셀 risk-json-single-writer(F-909): risk.json 을 쓰는 곳은 gather.sh 하나이고 그 호출은 --head 를 넘긴다. 문서가 --head 없이 다시 쓰면
#   convention_deviations 가 지워진다 — 그래서 peer-review 문서(SKILL · modules)에 risk.json 을 쓰는 줄이 0 이어야 한다
#   (gather 값과 같음). --head 를 빼고 다시 돌리면 그 키가 사라진다 — 문서 줄을 되돌린 기준이 FAIL
# 셀 two-packs: 언어 팩을 하나 더 얹은 사본에서 코어의 셈 · 앞 팩의 판정이 그대로이고 새 팩의 낱말은 자기 파일(과 맡는 팩이 없는 파일)에만 닿는다.
#   팩을 모두 뺀 사본에서는 언어 낱말이 신호를 내지 않고 코어의 낱말만 남는다
# 셀 f1427-*: 감지 표의 낱말이 더 긴 이름의 한 조각이면 걸리지 않고, 그 낱말 자체와 기호로 시작하는 낱말은 걸린다(F-1427)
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
SCAN="$TREE/scripts/risk_scan.py"
EXPECTED="$HERE/expected.json"

command -v python3 >/dev/null 2>&1 || { echo "PREP  python3 부재"; exit 3; }
[ -f "$SCAN" ] || { echo "PREP  risk_scan.py 를 찾을 수 없다: $SCAN"; exit 3; }
[ -f "$EXPECTED" ] || { echo "PREP  expected.json 이 없다"; exit 3; }

out="$(PYTHONDONTWRITEBYTECODE=1 python3 -B - "$SCAN" "$EXPECTED" "$HERE" 2>&1 <<'PY'
import importlib.util, json, os, re, shutil, subprocess, sys, tempfile, traceback


def _crash(*exc):   # 단언기 고장은 3 — 미처리 예외의 기본 exit 1 은 '불일치' 와 구별되지 않는다
    traceback.print_exception(*exc)
    sys.stdout.flush()
    os._exit(3)


sys.excepthook = _crash
sys.dont_write_bytecode = True
scan, expected_path, here = sys.argv[1], sys.argv[2], sys.argv[3]
cases = json.load(open(expected_path, encoding="utf-8"))["cases"]
KEYS = ("risk", "added_lines", "files", "removed_paths", "categories", "runtime_axes", "doc_contract_deleted",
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
bare = os.path.join(tmp, "bare", "scripts")   # 감지 표가 없는 뿌리
try:
    shutil.copytree(os.path.dirname(scan), bare)
    for name in sorted(cases):
        patch = os.path.join(here, cases[name].get("patch", name) + ".patch")
        if not os.path.exists(patch):
            raise Prep("%s: fixture 파일 없음" % name)
        head = os.path.join(here, name + ".head")
        md = os.path.join(tmp, name + ".md")
        tool = os.path.join(bare, os.path.basename(scan)) if cases[name].get("no_table") else scan
        r = subprocess.run([sys.executable, "-B", tool, patch, "--json"]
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

    # ── risk-json-single-writer (F-909) — risk.json 을 쓰는 곳이 gather.sh 하나이고 그 호출이 --head 를 넘기는가 ──
    tree = os.path.dirname(os.path.dirname(os.path.abspath(scan)))
    gather = os.path.join(tree, "skills", "fz-peer-review", "scripts", "gather.sh")
    calls = [ln for ln in open(gather, encoding="utf-8") if "risk_scan.py" in ln and ln.lstrip().startswith("python3")] if os.path.isfile(gather) else []
    if not calls:
        raise Prep("risk-json-single-writer: gather.sh 에서 risk_scan 호출 줄을 찾지 못했다")
    mods = os.path.join(tree, "modules")
    docs = [os.path.join(tree, "skills", "fz-peer-review", "SKILL.md")] + sorted(
        os.path.join(mods, f) for f in os.listdir(mods) if f.startswith("peer-review") and f.endswith(".md"))
    writes = ["%s:%d" % (os.path.basename(d), n) for d in docs for n, ln in enumerate(open(d, encoding="utf-8"), 1)
              if re.search(r">\s*\S*risk\.json", ln)]
    if all("--head" in ln for ln in calls) and not writes:
        print("PASS  %-32s gather 호출 %d줄이 --head 를 넘긴다 · 문서 %d개에 다시 쓰는 줄 0" % ("risk-json-single-writer", len(calls), len(docs)))
    else:
        print("FAIL  %-32s --head 없는 gather 호출 %d · 문서가 다시 쓰는 줄 %s"
              % ("risk-json-single-writer", sum("--head" not in ln for ln in calls), writes)); fail += 1

    # ── two-packs — 언어 팩을 하나 더해도 앞 팩과 코어의 판정이 그대로다 ──
    two = os.path.join(tmp, "two")
    shutil.copytree(os.path.dirname(scan), os.path.join(two, "scripts"))
    shutil.copytree(os.path.join(tree, "modules", "domains"), os.path.join(two, "modules", "domains"))

    def pack(name, script, ext=None):
        folder = os.path.join(two, "modules", "domains", name)
        os.makedirs(folder, exist_ok=True)
        json.dump({"language": name, "extensions": ["." + (ext or name)], "applies_when": "시험", "words": ["zzword"], "script": "scripts/pack_%s.py" % name},
                  open(os.path.join(folder, "pack.json"), "w"))
        open(os.path.join(two, "scripts", "pack_%s.py" % name), "w").write(script)

    def scanned(path, lines, gone, tree):
        d = os.path.join(tmp, "two.diff")
        open(d, "w").write("diff --git a/{0} b/{0}\n--- a/{0}\n+++ b/{0}\n@@ -1,{2} +1,{1} @@\n".format(path, len(lines), len(gone)) + "".join("-%s\n" % ln for ln in gone) + "".join("+%s\n" % ln for ln in lines))
        r = subprocess.run([sys.executable, "-B", os.path.join(tree, os.path.basename(scan)), d, "--json"], capture_output=True, text=True, env=BASE_ENV)
        return json.loads(r.stdout) if r.returncode == 0 else "exit %d" % r.returncode

    def detail(path, *lines):
        return scanned(path, lines, (), os.path.join(two, "scripts"))["detail"]

    def judged(path, *lines, gone=(), tree=os.path.join(two, "scripts")):   # 저신뢰 낱말뿐인 범주는 위험으로 세지 않으므로 뺀다 · `*` = 관점 축
        got = scanned(path, lines, gone, tree)
        return got if isinstance(got, str) else [[k + "*" * got["detail"][k].get("axis_only", False) for k in got["categories"] if not got["detail"][k].get("low_confidence_only")], got["runtime_axes"]]
    pack("zz", 'RISK_TOKENS = {"concurrency": r"(suspend)", "auth": "vault", "zz_boot": "zzboot"}\nRUNTIME_AXES = {"gesture": "zzTap"}\n'
               'AXIS_TOKENS = {"zz_axis": "zzlook", "concurrency": "zzsame"}\n\n\ndef shared_mutable(lines):\n    return any("zzshared" in x for x in lines)\n')
    swift = os.path.join(two, "modules", "domains", "swift")
    rows = [("맡는 팩이 없는 파일 — 코어의 낱말", judged("a/x.ts", "await f()"), [["concurrency"], []]),
            ("둘째 팩의 낱말 · 코어에 없는 범주 · 축", judged("a/x.zz", "suspend zzTap zzboot zzlook"), [["concurrency", "zz_axis*", "zz_boot"], ["gesture"]]),
            ("둘째 팩의 공유 상태", judged("a/x.zz", "zzshared"), [["concurrency"], []]),
            ("위험 범주와 이름이 같은 축 — 위험이 남는다", judged("a/x.zz", "suspend zzsame"), [["concurrency"], []]),
            ("위험 범주와 이름이 같은 축만 — 위험이 아니다", judged("a/x.zz", "zzsame"), [["concurrency*"], []]),
            ("이름이 같은 축과 공유 상태 — 위험이다", judged("a/x.zz", "zzshared zzsame"), [["concurrency"], []]),
            ("이름이 같은 축의 낱말도 상세에 남는다", detail("a/x.zz", "suspend zzsame")["concurrency"]["axis"]["net_tokens"], {"zzsame": 1}),
            ("공유 상태의 위험과 이름이 같은 축이 따로 남는다", [detail("a/x.zz", "zzshared zzsame")["concurrency"].get(k) for k in ("samples", "net_tokens")]
             + [detail("a/x.zz", "zzshared zzsame")["concurrency"].get("axis", {}).get("net_tokens")], [["reverse:shared+var"], None, {"zzsame": 1}]),
            ("언어를 모르는 파일엔 모든 팩을 댄다", judged("a/x.yml", "zzboot"), [["zz_boot"], []]),
            ("팩이 없는 다른 언어의 원본엔 어느 팩도 대지 않는다", judged("a/x.py", "zzboot zzTap zzshared"), [[], []]),
            ("저신뢰 낱말뿐이다", judged("a/x.zz", "session"), [[], []]),
            ("저신뢰 낱말과 함께 나온 팩의 낱말 — 옮긴 줄이라 늘지는 않았다", judged("a/x.zz", "session vault", gone=("vault",)), [["auth"], []])]
    if os.path.isdir(swift):   # 팩 하나를 뺀 트리에서도 위 다섯은 잰다
        rows += [("앞 팩의 축은 그대로다", judged("a/x.swift", ".gesture(drag)"), [[], ["gesture"]]),
                 ("앞 팩의 파일에 둘째 팩의 낱말을 대지 않는다", judged("a/x.swift", "suspend zzTap zzboot zzshared"), [[], []])]
    core = os.path.join(tmp, "core", "scripts")   # 팩이 하나도 없는 트리 — 코어의 낱말만 신호를 낸다
    shutil.copytree(os.path.dirname(scan), core)
    words = ("Keychain", "StoreKit InAppPurchase", "CoreData", "public func f()", "deinit {", "removeFromSuperview()", "@MainActor", "Task { }", "DispatchQueue.main",
             "x.xcconfig", "ci_scripts/a", ".animation(x)", "withAnimation", ".onChange(of: x)", "@State var a", ".gesture(x)", ".sheet(isPresented: a)")
    rows += [("팩이 없는 트리 — 언어 낱말은 신호가 아니다: " + w, judged("a/x.swift", w, tree=core), [[], []]) for w in words]
    rows.append(("팩이 없는 트리 — 코어의 낱말은 그대로다", judged("a/x.swift", "await f()", tree=core), [["concurrency"], []]))
    pack("xx", 'def shared_mutable(lines):\n    return any("xxshared" in x for x in lines)\n', ext="zz")
    rows += [("같은 확장자의 팩 둘 — 앞 팩의 신호가 빠지고 뒤 팩의 신호가 왔다", judged("a/x.zz", "xxshared", gone=("zzshared",)), [["concurrency"], []]),
             ("같은 팩의 신호를 옮겼다", judged("a/x.zz", "xxshared b", gone=("xxshared a",)), [[], []])]
    pack("yy", 'RISK_TOKENS = {"concurrency": "("}\n')
    rows.append(("깨진 식을 준 팩은 그 팩만 빠진다", judged("a/x.zz", "suspend"), [["concurrency"], []]))
    odd = [(n, got) for n, got, want in rows if got != want]
    print("%s  %-32s %s" % ("FAIL" if odd else "PASS", "two-packs", odd or "%d장면" % len(rows))); fail += bool(odd)
    hit = lambda *lines: bool(scanned("App/Row.swift", lines, (), os.path.dirname(scan))["plugin_refs"])   # noqa: E731
    words = {"f1427-inside-a-longer-name-quiet": [(x, False) for x in ("class PebbleRowView: PebbleView {", "queue.asyncAfter(deadline: t) {}", "let Viewer = 1", "let my_actor = 1", "x.modifiers = []", "let s = UIScrollView()", "isOverView: true")],
             "f1427-type-position-hits": [(x, True) for x in ("struct A: View {", "var row: some View {", "func f(_ v: View) {", "x = [View]()", "func g() async {", "// async 를 쓴다", "// await한다", "struct S: Sendable {", "ScrollView {", "struct M: UIViewRepresentable {", "struct C: UIViewControllerRepresentable {", "group.addTask { run() }")],
             "f1427-symbol-led-token-hits": [(x, True) for x in ("private@State var n = 0", "row.animation(.easeIn)", "@MainActor final class A {", "Task {run()}", 'Text("글")')]}
    for name, want in words.items():
        odd = [x for x, w in want if hit(x) is not w]
        print("%s  %-32s %s" % ("FAIL" if odd else "PASS", name, odd or "%d줄" % len(want))); fail += bool(odd)
    total = len(cases) + 2 + len(words)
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
