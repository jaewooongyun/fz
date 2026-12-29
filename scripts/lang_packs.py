#!/usr/bin/env python3
"""언어 팩 판독 — `modules/domains/<언어>/pack.json` 을 읽어 코어 스크립트에 넘긴다.

위험 신호와 근거 검사는 언어 이름 · 확장자 · 낱말을 갖지 않는다. 팩이 하나도 없으면 빈 목록이고 코어는 팩 없이 돈다.
여러 언어를 함께 읽는 표(눈의 수를 정하는 mode_gate.py · 심볼 도구의 확장자 표)는 코어에 둔다 — 한 언어에 매이지 않는다.

pack.json 의 칸 — 다섯뿐이다.
  language      언어 이름(소문자) — 폴더 이름과 같다. 심볼 도구 기록(evidence/tools.md)의 언어 이름과도 같다
  extensions    이 언어의 파일 확장자
  applies_when  팩을 쓰는 조건 한 문장
  words         코어 문서에 나오면 안 되는 낱말 — scripts/check_core_neutral.py · scripts/check_gpt_skill_portability.py 가 읽는다
  script        언어 전용 판정 모듈 `scripts/pack_<언어>.py` — 없으면 null

판정 모듈이 줄 수 있는 것은 아래 이름이고 전부 선택이다. 없는 이름은 코어가 건너뛴다. 모듈 안에서만 쓰는 이름은 `_` 로 시작한다 —
이 목록에 없는 공개 이름은 잘못 적은 이름으로 보고 깨진 팩으로 센다(main · self_test 는 빼고).
  RISK_TOKENS {범주: 정규식 글} · AXIS_TOKENS {관점 축: 정규식 글} · RUNTIME_AXES {축: 정규식 글} — scripts/risk_scan.py
  shared_mutable(줄들) · guard_roles(줄들) · test_suites(글) — scripts/risk_scan.py
  is_view(줄) · index_outside(루트, 경로들) — scripts/check_evidence_slots.py
  is_code(글) — scripts/check_comment_worthy.py
  MEASURE_CODE (정규식 갈래들) — 그 언어에서 화면이나 시간을 재는 API · scripts/check_evidence_slots.py
  command_notes(명령 글) → [경고 글] — 합격 검사 명령이 그 언어의 도구를 잘못 쓴 꼴 · scripts/gate_check.py
  PROTECTED_FILES (grep -E 갈래들) — skills/fz-commit 이 `--protected` 로 받는다
  self_test() → [(이름, 통과했는가)] — 이 파일의 `--self-test` 가 팩마다 부른다. 그 언어의 시험은 코어가 아니라 팩이 갖는다

여러 팩의 답을 어느 파일에 대고 어떻게 합치는가
  RISK_TOKENS · AXIS_TOKENS · RUNTIME_AXES · shared_mutable — 그 파일을 맡는 팩의 것. 맡는 팩이 없으면 빌드 설정 · 셸 스크립트처럼 어느 언어의 것인지
    모르는 파일에만 모든 팩의 것을 댄다. 팩이 없는 다른 언어의 원본(확장자 표 fz_wf_metrics.LANG_EXTS)에는 대지 않는다(hook_for).
    표의 같은 이름은 토큰 수를 더하고, 추가와 삭제는 diff 전체에서 견준다(다른 파일로 옮긴 토큰은 새 위험이 아니다).
    shared_mutable 은 파일 하나 안의 조합이라 그 파일의 추가와 삭제만 견준다 — 다른 파일로 옮긴 조합은 한 번 더 본다
  guard_roles · test_suites · is_view · is_code · index_outside — 그 언어의 팩에만 묻는다. 맡는 팩이 없으면 재지 않는다
  MEASURE_CODE · command_notes · PROTECTED_FILES — 모든 팩의 답을 모은다(파일의 언어를 모르는 자리다)

깨진 팩은 실행 중에는 stderr 한 줄을 내고 건너뛴다. 점검(check_core_neutral.py)은 같은 문제를 실패로 센다.

usage: lang_packs.py [--root 루트] [--protected] · --self-test
  --protected  팩들이 정한 보호 파일 갈래를 `|갈래|갈래` 꼴로 낸다(팩이 없으면 빈 글) — 코어 패턴 뒤에 그대로 잇는다
exit: 0 읽음(팩 0개 포함) · 1 깨진 팩이 있다
"""
from __future__ import annotations

import __future__
import functools
import importlib.util
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path
from types import ModuleType, SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent))
from fz_wf_metrics import KNOWN_EXTS, LANG_EXTS  # noqa: E402 — 확장자 표의 한 곳

ROOT = Path(__file__).resolve().parent.parent
PACK_DIR = "modules/domains/"
TABLES = ("RISK_TOKENS", "AXIS_TOKENS", "RUNTIME_AXES")   # {이름: 정규식 글}
LISTS = ("PROTECTED_FILES", "MEASURE_CODE")   # (정규식 글, …)
# {이름: (쓰는 쪽이 넘기는 꼴의 빈 입력, 돌려줄 값의 꼴)} — 팩을 읽을 때 한 번 불러 본다
CALLS = {"shared_mutable": (([],), object), "guard_roles": (([],), (list, tuple)), "test_suites": (("",), (set, frozenset, list, tuple)), "is_view": (("",), object),
         "index_outside": ((None, []), int), "is_code": (("",), object), "command_notes": (("",), (list, tuple))}
OTHER_SOURCE = KNOWN_EXTS - set(LANG_EXTS["bash"])   # 셸 스크립트는 여러 언어의 빌드를 부르므로 남의 원본으로 보지 않는다
FIELDS = {"language": str, "extensions": list, "applies_when": str, "words": list, "script": (str, type(None))}


def in_pack(rel) -> bool:
    """언어 팩의 문서인가 — 저장소 기준 경로."""
    return str(rel).startswith(PACK_DIR)


def _pattern(x) -> bool:
    try:
        return isinstance(x, str) and bool(re.compile(x).pattern)
    except (re.error, OverflowError, RecursionError):   # 뒤 둘 = 반복 횟수가 범위를 넘거나 너무 깊은 식
        return False


def _call_problem(fn, args, kind) -> str:
    """갈고리를 빈 입력으로 한 번 불러 본다 — '' 이면 쓰는 쪽이 받을 수 있다."""
    try:
        got = fn(*args)
    except Exception as e:  # noqa: BLE001 — 무엇으로 깨지든 쓰는 쪽에서도 깨진다
        return f"빈 입력에서 {type(e).__name__}: {e}"
    return "" if isinstance(got, kind) else f"빈 입력에 {type(got).__name__} 을 돌려준다"


def _grep_reads(patterns) -> bool:
    """`grep -E` 가 읽는 식인가 — 보호 파일 갈래는 파이썬이 아니라 커밋 스킬의 grep 이 쓴다. grep 이 없는 기기에서는 그 명령도 돌지 않는다."""
    try:
        return subprocess.run(["grep", "-E", "-e", "|".join(patterns)], stdin=subprocess.DEVNULL, capture_output=True).returncode < 2
    except OSError:
        return True


def _hook_problem(mod) -> str:
    """판정 모듈이 준 값의 꼴 — '' 이면 맞다. 여기서 걸러야 쓰는 쪽이 diff 를 읽다가 멈추지 않는다."""
    def own(v):   # 불러온 모듈 · 함수 · 클래스는 이 팩의 이름이 아니다
        return not isinstance(v, (ModuleType, __future__._Feature)) and (not callable(v) or getattr(v, "__module__", "") == mod.__name__)
    known = {*TABLES, *LISTS, *CALLS, "main", "self_test"}
    names = {k: v for k, v in vars(mod).items() if k in known or not k.startswith("_") and own(v)}   # 정해진 이름은 어디서 불러왔든 쓰는 쪽이 읽는다
    odd = sorted(set(names) - known)
    if odd:
        return f"모르는 이름 {', '.join(odd[:3])}"
    for k in TABLES:
        t = names.get(k, {})
        if not isinstance(t, dict) or not all(isinstance(n, str) and _pattern(x) for n, x in t.items()):
            return f"{k} 가 {{이름: 정규식 글}} 이 아니거나 식이 깨졌다"
    for k in LISTS:
        t = names.get(k, ())
        if not isinstance(t, (tuple, list)) or not all(map(_pattern, t)):
            return f"{k} 가 정규식 글의 목록이 아니다"
    if names.get("PROTECTED_FILES") and not _grep_reads(names["PROTECTED_FILES"]):
        return "PROTECTED_FILES 를 grep -E 가 읽지 못한다"
    odd = next((f"{k} 가 함수가 아니다" for k in (*CALLS, "self_test") if k in names and not callable(names[k])), "")
    return odd or next((f"{k} — {why}" for k, (args, kind) in CALLS.items() if k in names for why in [_call_problem(names[k], args, kind)] if why), "")


def _read(folder: Path, root: Path):
    """폴더 하나 → 팩. 깨졌으면 ValueError(까닭)."""
    try:
        d = json.loads((folder / "pack.json").read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise ValueError(f"pack.json 을 못 읽었다({type(e).__name__})") from None
    if not isinstance(d, dict) or set(d) != set(FIELDS):
        got = sorted(set(d) ^ set(FIELDS)) if isinstance(d, dict) else type(d).__name__
        raise ValueError(f"칸이 다섯(language · extensions · applies_when · words · script)이 아니다: {got}")
    wrong = [k for k, t in FIELDS.items() if not isinstance(d[k], t)]
    wrong += [k for k in ("extensions", "words") if k not in wrong and not all(isinstance(x, str) and x.strip() for x in d[k])]
    if wrong or not d["extensions"] or not d["applies_when"].strip():
        raise ValueError(f"값의 꼴이 다르거나 비었다: {wrong or ['extensions', 'applies_when']}")
    if d["language"] != folder.name or not all(re.fullmatch(r"\.[a-z0-9]+", x) for x in d["extensions"]):
        raise ValueError("language 는 폴더 이름과 같고 extensions 는 `.소문자` 꼴이어야 한다")
    mod = None
    if d["script"]:
        if not re.fullmatch(r"scripts/pack_\w+\.py", d["script"]):
            raise ValueError(f"script 는 scripts/pack_<언어>.py 꼴이어야 한다: {d['script']}")
        spec = importlib.util.spec_from_file_location(f"fz_pack_{folder.name}", root / d["script"])
        mod = importlib.util.module_from_spec(spec)
        try:
            spec.loader.exec_module(mod)
        except Exception as e:  # noqa: BLE001 — 팩의 판정 모듈이 무엇으로 깨지든 코어는 팩 없이 돌아야 한다 · 까닭은 problems 로 나간다
            raise ValueError(f"{d['script']} 를 못 실었다({type(e).__name__}: {e})") from None
        why = _hook_problem(mod)
        if why:
            raise ValueError(f"{d['script']}: {why}")
    return SimpleNamespace(folder=folder, mod=mod, **{k: v for k, v in d.items() if k != "script"})


@functools.lru_cache(maxsize=None)
def load(root=ROOT) -> tuple:
    """(읽은 팩들, 깨진 팩의 까닭들)."""
    good, bad = [], []
    for folder in sorted(p for p in (Path(root) / "modules" / "domains").glob("*") if p.is_dir()):
        try:
            good.append(_read(folder, Path(root)))
        except ValueError as e:
            bad.append(f"modules/domains/{folder.name}: {e}")
    for b in bad:
        print(f"언어 팩 건너뜀 — {b}", file=sys.stderr)
    return tuple(good), tuple(bad)


def packs(root=ROOT) -> tuple:
    return load(root)[0]


def of(path, root=ROOT) -> list:
    """그 파일의 언어를 맡는 팩들."""
    return [p for p in packs(root) if str(path).lower().endswith(tuple(p.extensions))]


def word_re(pack):
    """그 언어의 낱말과 홀로 선 확장자(`.zig` · `*.zig` — 파일 이름 예시의 확장자는 아니다). 경계는 ASCII — 조사가 붙은 낱말도 잡는다."""
    one = [rf"(?<![\w@#.]){re.escape(w)}(?!\w)" if re.match(r"\w", w) else rf"(?<!\w){re.escape(w)}(?!\w)" for w in pack.words]
    return re.compile("|".join(one + [rf"(?<![\w.)\]}}>]){re.escape(x)}(?!\w)" for x in pack.extensions]), re.A)


def hook(name: str, among=None) -> list:
    """팩의 판정 모듈이 준 `name` 들 — 주지 않은 팩은 빠진다. among = 볼 팩들(기본 전부)."""
    return [getattr(p.mod, name) for p in (packs() if among is None else among) if p.mod and hasattr(p.mod, name)]


def hook_for(name: str, path) -> list:
    """그 파일에 댈 `name` 들 — 맡는 팩의 것. 맡는 팩이 없으면 다른 언어의 원본에는 없고, 언어를 모르는 파일(빌드 설정 · 셸 스크립트)에는 모든 팩의 것이다.
    표는 합치지 않고 따로 준다 — 이어 붙이면 한 팩의 묶음 괄호나 깃발이 다른 식의 셈을 바꾼다."""
    mine = of(path or "")
    return [] if not mine and os.path.splitext(str(path or ""))[1].lower() in OTHER_SOURCE else hook(name, mine or None)


def protected(among=None) -> str:
    """코어의 보호 파일 패턴 뒤에 이을 글 — `|갈래|갈래`."""
    return "".join(f"|{x}" for files in hook("PROTECTED_FILES", among) for x in files)


def pack_cells(among=None) -> list:
    """팩이 가진 시험의 결과 — 코어의 자체 시험은 어느 팩이 있는지 모른다."""
    return [(f"{p.language} 팩 — {n}", good) for p in (packs() if among is None else among) for run in hook("self_test", [p]) for n, good in run()]


def self_test() -> int:
    import contextlib
    import io
    from unittest import mock
    cells = []
    ok = {"language": "zig", "extensions": [".zig"], "applies_when": "Zig 파일을 다룰 때", "words": ["comptime"], "script": None}
    with tempfile.TemporaryDirectory() as t:
        def one(name, data, script=None):
            root = Path(t) / name
            d = root / "modules" / "domains" / "zig"
            d.mkdir(parents=True)
            (root / "scripts").mkdir()
            if data is not None:
                (d / "pack.json").write_text(data if isinstance(data, str) else json.dumps(data), encoding="utf-8")
            if script is not None:
                (root / "scripts" / "pack_zig.py").write_text(script, encoding="utf-8")
            err = io.StringIO()
            with contextlib.redirect_stderr(err):
                good, bad = load(root)
            return good, bad, err.getvalue()
        g, b, e = one("ok", ok)
        cells.append(("팩 하나를 읽는다", len(g) == 1 and not b and not e and g[0].mod is None))
        cells.append(("확장자로 고른다 · 대소문자는 가리지 않는다", [len(of(p, Path(t) / "ok")) for p in ("a/x.zig", "a/X.ZIG", "a/x.py")] == [1, 1, 0]))
        g, b, e = one("mod", dict(ok, script="scripts/pack_zig.py"), "RISK_TOKENS = {'concurrency': 'suspend'}\n")
        cells.append(("판정 모듈의 이름만 넘긴다", hook("RISK_TOKENS", g) == [{"concurrency": "suspend"}] and hook("is_view", g) == []))
        for name, script in (("깨진 식", "RISK_TOKENS = {'concurrency': '('}"), ("컴파일한 식", "import re\nRUNTIME_AXES = {'gesture': re.compile('x')}"), ("빈 식", "AXIS_TOKENS = {'animation': ''}"),
                             ("표가 아니다", "RISK_TOKENS = ['x']"), ("불러온 함수가 표 이름을 가렸다", "from re import compile as RISK_TOKENS"), ("시험이 함수가 아니다", "self_test = 1"), ("보호 파일이 글 하나", "PROTECTED_FILES = 'x'"), ("측정 코드의 깨진 갈래", "MEASURE_CODE = ('x', '(')"), ("함수가 아니다", "is_view = 1"),
                             ("인자를 받지 않는 함수", "def shared_mutable():\n    return False"), ("인자가 모자란 함수", "def index_outside(root):\n    return 0"),
                             ("빈 입력에서 깨지는 함수", "def is_view(line):\n    return line[0] == 'x'"), ("목록을 돌려주지 않는 함수", "def command_notes(cmd):\n    return None"), ("grep 이 못 읽는 보호 파일 갈래", "PROTECTED_FILES = ('a{40000}',)"),
                             ("잘못 적은 표 이름", "RISK_TOKEN = {'auth': 'x'}"), ("잘못 적은 함수 이름", "def is_veiw(line):\n    return True")):
            g, b, e = one("hook-" + name, dict(ok, script="scripts/pack_zig.py"), script + "\n")
            cells.append((f"판정 모듈의 값이 다른 꼴({name})이면 깨진 팩이다", not g and len(b) == 1))
        g, b, e = one("hook-own", dict(ok, script="scripts/pack_zig.py"),
                      "from __future__ import annotations\nimport re\nfrom pathlib import PurePath\nfrom re import escape\n_X = re.compile('x')\n\n\ndef is_view(line):\n    return bool(_X.search(line))\n\n\ndef self_test():\n    return 0\n")
        cells.append(("불러온 이름과 `_` 이름은 묻지 않는다", len(g) == 1 and not b))
        g, b, e = one("protect", dict(ok, script="scripts/pack_zig.py"), "PROTECTED_FILES = (r'-lock\\.zig', r'zls\\.json')\n")
        cells.append(("보호 파일 갈래는 코어 패턴 뒤에 이을 꼴이다 · 팩이 없으면 빈 글", (protected(g), protected([])) == (r"|-lock\.zig|zls\.json", "")))
        for name, data, script in (("json", "{", None), ("none", None, None), ("extra", dict(ok, role="x"), None), ("ext", dict(ok, extensions=["zig"]), None),
                                   ("lang", dict(ok, language="c"), None), ("empty", dict(ok, extensions=[]), None), ("word", dict(ok, words=[1]), None),
                                   ("noscript", dict(ok, script="scripts/pack_zig.py"), None), ("badscript", dict(ok, script="scripts/pack_zig.py"), "1/0\n"),
                                   ("outside", dict(ok, script="../pack_zig.py"), "")):
            g, b, e = one("bad-" + name, data, script)
            cells.append((f"깨진 팩({name})은 건너뛰고 한 줄 알린다", not g and len(b) == 1 and e.count("\n") == 1 and "zig" in e))
        two = [SimpleNamespace(language=x, extensions=["." + x], mod=SimpleNamespace(RISK_TOKENS={"auth": x})) for x in ("aa", "bb")]
        with mock.patch.dict(globals(), packs=lambda root=ROOT: tuple(two)):
            got = [[t["auth"] for t in hook_for("RISK_TOKENS", p)] for p in ("a/x.aa", "a/x.yml", "a/x.sh", None, "a/x.py", "a/X.TS")]
        cells.append(("맡는 팩이 있는 파일엔 그 팩의 표만, 언어를 모르는 파일엔 모든 팩의 표를, 다른 언어의 원본엔 아무 표도 주지 않는다",
                      got == [["aa"], ["aa", "bb"], ["aa", "bb"], ["aa", "bb"], [], []]))
        cells.append(("팩 폴더가 없으면 빈 목록이다", load(Path(t) / "nowhere") == ((), ())))
        # 커밋 스킬의 보호 파일 명령 — 팩을 읽지 못하면 막지 못한 채 지나가지 않고 staged 파일 모두를 묻는다
        block = next((b for b in re.findall(r"```bash\n(.*?)```", (ROOT / "skills/fz-commit/SKILL.md").read_text(encoding="utf-8"), re.S) if "PROTECTED_PATTERN=" in b), "")
        repo = Path(t) / "commit"
        (repo / ".github").mkdir(parents=True)
        for p in (".github/x.yml", "a.txt"):
            (repo / p).write_text("x\n", encoding="utf-8")
        for c in (["init", "-q"], ["add", "-A"]):
            subprocess.run(["git", "-C", str(repo), *c], check=True, capture_output=True)
        (Path(t) / "odd/scripts").mkdir(parents=True)
        (Path(t) / "odd/scripts/lang_packs.py").write_text("print('|a{40000}')\n", encoding="utf-8")   # 식이 깨졌는데 0 으로 끝난 팩 판독
        body = "".join(x + "\n" for x in block.split("\n") if "AskUserQuestion" not in x) + 'printf "%s\\n" "$PROTECTED_FILES"'
        got = [subprocess.run(["/bin/bash", "-c", body], cwd=repo, env={**os.environ, "FZ_PLUGIN_ROOT": r}, capture_output=True, text=True).stdout.split() for r in (str(ROOT), "", str(Path(t) / "odd"))]
        cells.append(("커밋 스킬 — 팩을 읽으면 보호 파일만, 팩이나 grep 이 못 읽으면 staged 파일 모두를 묻는다", got == [[".github/x.yml"], [".github/x.yml", "a.txt"], [".github/x.yml", "a.txt"]]))
        g, _, _ = one("tested", dict(ok, script="scripts/pack_zig.py"), "def self_test():\n    return [('됨', True), ('안 됨', False)]\n")
        cells.append(("팩의 시험을 이름과 함께 받는다", pack_cells(g) == [("zig 팩 — 됨", True), ("zig 팩 — 안 됨", False)] and pack_cells([]) == []))
    cells += pack_cells()
    bad = [n for n, good in cells if not good]
    for n in bad:
        print(f"FAIL {n}")
    print(f"self-test {len(cells) - len(bad)}/{len(cells)} passed")
    return 1 if bad else 0


def main(argv) -> int:
    if "--self-test" in argv:
        return self_test()
    root = Path(argv[argv.index("--root") + 1]).resolve() if "--root" in argv[:-1] else ROOT
    good, bad = load(root)
    if "--protected" in argv:
        print(protected(good))
        return 1 if bad else 0
    for p in good:
        print(f"{p.language}\t{' '.join(p.extensions)}\t{p.applies_when}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
