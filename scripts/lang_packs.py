#!/usr/bin/env python3
"""언어 팩 판독 — `modules/domains/<언어>/pack.json` 을 읽어 코어 스크립트에 넘긴다.

코어 스크립트는 언어 이름 · 확장자 · 낱말을 갖지 않는다. 팩이 하나도 없으면 빈 목록이고 코어는 팩 없이 돈다.

pack.json 의 칸 — 다섯뿐이다.
  language      언어 이름(소문자) — 폴더 이름과 같다. 심볼 도구 기록(evidence/tools.md)의 언어 이름과도 같다
  extensions    이 언어의 파일 확장자
  applies_when  팩을 쓰는 조건 한 문장
  words         코어 문서에 나오면 안 되는 낱말 — scripts/check_core_neutral.py · scripts/check_gpt_skill_portability.py 가 읽는다
  script        언어 전용 판정 모듈 `scripts/pack_<언어>.py` — 없으면 null

판정 모듈이 줄 수 있는 것은 아래 이름이고 전부 선택이다. 없는 이름은 코어가 건너뛴다.
  RISK_TOKENS {범주: 정규식} · AXIS_TOKENS {관점 축: 정규식} · RUNTIME_AXES {축: 컴파일한 정규식} — scripts/risk_scan.py
  shared_mutable(줄들) · guard_roles(줄들) · test_suites(글) — scripts/risk_scan.py
  is_view(줄) · index_outside(루트, 경로들) — scripts/check_evidence_slots.py
  is_code(글) — scripts/check_comment_worthy.py
  PROTECTED_FILES (grep -E 갈래들) — skills/fz-commit 이 `--protected` 로 받는다

깨진 팩은 실행 중에는 stderr 한 줄을 내고 건너뛴다. 점검(check_core_neutral.py)은 같은 문제를 실패로 센다.

usage: lang_packs.py [--root 루트] [--protected] · --self-test
  --protected  팩들이 정한 보호 파일 갈래를 `|갈래|갈래` 꼴로 낸다(팩이 없으면 빈 글) — 코어 패턴 뒤에 그대로 잇는다
exit: 0 읽음(팩 0개 포함) · 1 깨진 팩이 있다
"""
from __future__ import annotations

import functools
import importlib.util
import json
import re
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parent.parent
FIELDS = {"language": str, "extensions": list, "applies_when": str, "words": list, "script": (str, type(None))}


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


def protected(among=None) -> str:
    """코어의 보호 파일 패턴 뒤에 이을 글 — `|갈래|갈래`."""
    return "".join(f"|{x}" for files in hook("PROTECTED_FILES", among) for x in files)


def self_test() -> int:
    import contextlib
    import io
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
        g, b, e = one("protect", dict(ok, script="scripts/pack_zig.py"), "PROTECTED_FILES = (r'build\\.zig', r'zls\\.json')\n")
        cells.append(("보호 파일 갈래는 코어 패턴 뒤에 이을 꼴이다 · 팩이 없으면 빈 글", (protected(g), protected([])) == (r"|build\.zig|zls\.json", "")))
        for name, data, script in (("json", "{", None), ("none", None, None), ("extra", dict(ok, role="x"), None), ("ext", dict(ok, extensions=["zig"]), None),
                                   ("lang", dict(ok, language="c"), None), ("empty", dict(ok, extensions=[]), None), ("word", dict(ok, words=[1]), None),
                                   ("noscript", dict(ok, script="scripts/pack_zig.py"), None), ("badscript", dict(ok, script="scripts/pack_zig.py"), "1/0\n"),
                                   ("outside", dict(ok, script="../pack_zig.py"), "")):
            g, b, e = one("bad-" + name, data, script)
            cells.append((f"깨진 팩({name})은 건너뛰고 한 줄 알린다", not g and len(b) == 1 and e.count("\n") == 1 and "zig" in e))
        cells.append(("팩 폴더가 없으면 빈 목록이다", load(Path(t) / "nowhere") == ((), ())))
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
