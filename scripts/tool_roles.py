#!/usr/bin/env python3
# lint:no-root-anchor — 볼 트리는 `--root` 로 받고 기본값은 이 파일이 놓인 저장소다
"""도구 역할 표(modules/tool-roles.md)를 읽는다 — 표의 꼴 · 코어 문서에 쓰면 안 되는 도구 이름 · 없는 도구를 알리는 한 줄.

이름 목록을 따로 두지 않는다: 둘째 칸의 백틱 이름이 곧 코어 문서에서 찾는 이름이다(scripts/check_core_neutral.py).
알림의 '나아지는 것' 도 다섯째 칸에서 읽는다(scripts/check_evidence_slots.py 가 작업 폴더의 상태 줄로 부른다).

usage: tool_roles.py [--root 루트]                        표의 꼴을 본다
       tool_roles.py --notice '<상태 줄>' [gh] [gpt]       없는 도구의 한 줄을 낸다(없으면 아무것도 내지 않는다)
                     뒤의 낱말 = 그 스킬이 부르는 명령줄 도구. 상태 줄의 꼴은 modules/tool-status.md
       tool_roles.py --self-test
exit: 0 · 1 표가 틀렸다 · 2 못 쟀다(표가 없다 · 상태 줄의 꼴이 아니다)
"""
from __future__ import annotations

import contextlib
import io
import re
import shutil
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fz_readers  # noqa: E402 — 상태 줄 판독의 한 곳
import gpt_iso  # noqa: E402 — GPT CLI 실행 파일 이름의 한 곳

ROOT = Path(__file__).resolve().parent.parent
DOC = "modules/tool-roles.md"
HEAD = ["하는 일", "먼저 쓰는 도구", "없으면 차례로", "신호", "깔면 나아지는 것", "표지"]
SIGNALS = ("있음 =", "없음 =", "실패 =")
BUILTIN = {"Grep", "Glob", "Read", "Edit", "Write", "LSP", "git"}      # 하네스와 git 은 의존이 아니다
NOTICE = "[있으면 더 좋은 도구]"
INSTALL = "설치: docs/tools.md § 도구별 설치"
STATE_NAMES = {"serena": "Serena", "context7": "Context7", "sc": "SuperClaude", "seq": "sequential-thinking"}   # 상태 줄의 칸(fz_readers.STATE_TOOLS) → 표의 이름
CLI = {"gh": ("gh", "gh"), "gpt": (gpt_iso.GPT_CLI, "GPT CLI")}         # 낱말 → (PATH 에서 찾는 이름, 표의 이름)


def rows(root=ROOT) -> list:
    """표의 줄(머리 포함)을 칸 목록으로 — 문서나 표가 없으면 빈 목록."""
    p = Path(root) / DOC
    text = p.read_text(encoding="utf-8") if p.is_file() else ""
    got = [[c.strip() for c in ln.strip().strip("|").split("|")] for ln in text.splitlines() if ln.startswith("|")]
    return [r for r in got if not set("".join(r)) <= set("-: ") or not any(r)]


def problems(root=ROOT) -> list:
    got = rows(root)
    if not got:
        return [f"{DOC}: 역할 표가 없다"]
    out = [] if got[0] == HEAD else [f"{DOC}: 표 머리가 {HEAD} 이 아니다 — {got[0]}"]
    if len(got) < 2:
        out.append(f"{DOC}: 표에 줄이 없다")
    seen = set()
    for r in got[1:]:
        name = (r[0].split(" — ")[0] if r else "") or "(이름 없음)"
        if name in seen:
            out.append(f"{DOC}: `{name}` 줄이 둘이다")
        seen.add(name)
        if len(r) != len(HEAD):
            out.append(f"{DOC}: `{name}` 줄의 칸이 {len(r)}개다")
            continue
        out += [f"{DOC}: `{name}` 의 `{h}` 칸이 비었다" for h, c in zip(HEAD, r) if not c]
        out += [f"{DOC}: `{name}` 의 신호 칸에 `{s}` 이 없다 — 없는 것과 부르다 실패한 것을 가를 수 없다" for s in SIGNALS if r[3] and s not in r[3]]
    return out


def names(root=ROOT) -> list:
    """둘째 칸의 백틱 이름 — 경로 · 파일 이름(점이나 빗금이 든 것)과 내장 도구는 뺀다."""
    got = {t for r in rows(root)[1:] if len(r) > 1 for t in re.findall(r"`([^`]+)`", r[1])}
    return sorted((t for t in got if re.fullmatch(r"[A-Za-z][\w:-]*", t, re.A) and t not in BUILTIN), key=lambda t: (-len(t), t))


def name_re(root=ROOT, ignore=()) -> re.Pattern:
    """코어 문서에서 찾는 꼴 — 표의 이름(대소문자 무시)과 `mcp__` 로 시작하는 모든 이름."""
    low = {x.lower() for x in ignore}
    one = "|".join(re.escape(n) for n in names(root) if n.lower() not in low)
    own = "|".join(re.escape(x) for x in ignore if re.fullmatch(r"\w+", x, re.A))
    mcp = r"mcp__" + (rf"(?!(?:{own})__)" if own else "") + r"[\w-]+"
    return re.compile(rf"(?<![\w-])(?:{mcp}{'|' + one if one else ''})(?![\w-])", re.I | re.A)


def absent(state: str, need=(), which=shutil.which):
    """상태 줄에서 '없음' 인 도구 이름 — 꼴이 아니면 None. 실패(한도 · 다른 트리)와 이번 호출이 부르지 않는 도구는 넣지 않는다.

    부르지 않는 것 = 빠지는 단계가 `없음` 이면 문서 · 조사 도구 둘 다, `<칸> 안 씀` 이 있으면 그 칸(serena · context7 · sc · seq), `need` 에 없는 명령줄 도구."""
    st = fz_readers.read_state(state)
    if not (st["serena"] and st["marks"]):
        return None
    idle = st["unused"] | ({"context7", "sc"} if st["steps"].startswith("없음") else set())
    off = {k for k, mark in st["marks"].items() if mark == "✗"}
    if st["serena"]["listed"] == "✗" or (st["serena"]["reason"] or "").startswith("도구 없음"):
        off.add("serena")
    return [n for k, n in STATE_NAMES.items() if k in off - idle] + [CLI[k][1] for k in CLI if k in need and not which(CLI[k][0])]


def notice(state: str, need=(), told: str = "", root=ROOT, which=shutil.which) -> str:
    """알릴 한 줄 — 알릴 것이 없으면 빈 글. told = 이미 알린 줄들."""
    said = [ln for ln in told.splitlines() if NOTICE in ln]
    left = [n for n in absent(state, need, which) or [] if not any(f" {n}(" in ln for ln in said)]
    gain = {n: next((r[4] for r in rows(root)[1:] if len(r) == len(HEAD) and n in r[1]), "") for n in left}
    return f"{NOTICE} {', '.join(f'{n}({gain[n]})' for n in left)} — {INSTALL}" if left else ""


def self_test() -> int:
    cells = []

    def case(name, ok, got=None):
        cells.append((name, bool(ok), got))
    sig = "있음 = a. 없음 = b. 실패 = c"
    row = ["심볼 조회 — 찾는다", "`Serena` 의 `find_symbol` 과 `Grep`", "`Grep`", sig, "정확하다", "[표지]"]
    extra = [["문서 조회", "`Context7` · `docs/x.md`", "소스", sig, "판에 맞는 문서", "[a]"], ["코드 호스트", "`gh`", "git", sig, "본문까지", "[b]"],
             ["설명", "`SuperClaude`", "직접", sig, "맡긴다", "[c]"], ["분해", "`sequential-thinking`", "표", sig, "되돌아간다", "[d]"], ["검토", "GPT CLI", "새 Claude", sig, "다른 눈", "[e]"]]

    def table(*body, head=None):
        return "\n".join("| " + " | ".join(r) + " |" for r in [head or HEAD, ["---"] * 6, *body]) + "\n"
    with tempfile.TemporaryDirectory() as t:
        def tree(text):
            p = Path(t) / str(len(list(Path(t).iterdir()))) / DOC
            p.parent.mkdir(parents=True)
            p.write_text(text, encoding="utf-8")
            return p.parent.parent
        ok = tree(table(row, *extra))
        case("맞는 표", problems(ok) == [], problems(ok))
        case("표가 없다", problems(Path(t) / "none") != [])
        case("줄이 없다", problems(tree(table())) != [])
        case("머리가 다르다", problems(tree(table(row, head=["일", *HEAD[1:]]))) != [])
        case("같은 일이 두 줄", problems(tree(table(row, row))) != [])
        case("칸 수가 다르다", problems(tree(table(row[:5]))) != [])
        for i, h in enumerate(HEAD):
            bad = problems(tree(table([*row[:i], "", *row[i + 1:]])))
            case(f"빈 칸 — {h}", len(bad) == 1 and "비었다" in bad[0], bad)
        for s in SIGNALS:
            bad = problems(tree(table([*row[:3], sig.replace(s, ""), *row[4:]])))
            case(f"신호가 빠졌다 — {s}", len(bad) == 1 and s in bad[0], bad)
        case("이름은 둘째 칸의 백틱에서", names(ok) == ["sequential-thinking", "SuperClaude", "find_symbol", "Context7", "Serena", "gh"], names(ok))
        rx = name_re(ok)
        for text, want in (("Serena 로 찾는다", 1), ("serena로 찾는다", 1), ("`find_symbol` 을", 1), ("mcp__x__y 를", 1), ("`gh pr view` 로", 1), ("`mcp__a__query-docs` 를", 1), ("`mcp__plugin_fz_serena__find_symbol`", 1),
                           ("Grep 으로", 0), ("highlight", 0), ("find_symbols", 0), ("docs/x.md", 0), ("my-gh", 0)):
            case(f"찾는 꼴 — {text}", len(rx.findall(text)) == want, rx.findall(text))
        own = name_re(ok, ["ZigBuildMCP"])
        case("팩이 가진 도구는 팩 안에서 뺀다", not own.search("`mcp__ZigBuildMCP__run`") and own.search("Serena") and own.search("mcp__other__x"))

        def say(state, *need, told="", have=()):
            return notice(state, need, told, ok, lambda c: c if c in have else None)
        none = "[Serena 미사용 — 도구 없음] · context7 목록✗ · sc 목록✗ · seq 목록✗ · 스택 스킬 없음 — 빠지는 단계: 문서 조회"
        full = say(none, "gh", "gpt")
        case("없는 도구를 한 줄로", full == f"{NOTICE} Serena(정확하다), Context7(판에 맞는 문서), SuperClaude(맡긴다), sequential-thinking(되돌아간다), gh(본문까지), GPT CLI(다른 눈) — {INSTALL}", full)
        case("이미 알렸으면 내지 않는다", say(none, "gh", "gpt", told=full) == "")
        case("새로 없어진 것만", say(none, "gh", told=say(none)) == f"{NOTICE} gh(본문까지) — {INSTALL}", say(none, "gh", told=say(none)))
        case("다 있으면 내지 않는다", say(none.replace("✗", "✓").replace("[Serena 미사용 — 도구 없음]", "Serena: active /r @abc1234 (languages: go)"), "gh", "gpt", have=("gh", gpt_iso.GPT_CLI)) == "")
        for why in ("작업 트리 ≠ 대상", "비 git 작업 폴더", "인증 실패"):
            case(f"실패는 알리지 않는다 — {why}", "Serena(" not in say(none.replace("도구 없음", why)))
        case("이 스킬이 부르지 않는 도구", say(none.replace("빠지는 단계: 문서 조회", "빠지는 단계: 없음 — 안 부른다").replace("[Serena 미사용 — 도구 없음]", "[선택 도구] Serena 목록✓").replace("seq 목록✗", "seq 목록✓")) == "")
        case("빠지는 단계 없음과 섞어 적은 안 씀", say(none.replace("빠지는 단계: 문서 조회", "빠지는 단계: 없음 — 대신할 길 · seq 안 씀")) == f"{NOTICE} Serena(정확하다) — {INSTALL}")
        case("둘 가운데 하나만 부르지 않는다", say(none + " · sc 안 씀") == f"{NOTICE} Serena(정확하다), Context7(판에 맞는 문서), sequential-thinking(되돌아간다) — {INSTALL}", say(none + " · sc 안 씀"))
        case("넷 가운데 문서 조회만 부른다", say(none + " · serena 안 씀 · sc 안 씀 · seq 안 씀") == f"{NOTICE} Context7(판에 맞는 문서) — {INSTALL}")
        case("상태 줄의 칸마다 표의 이름이 있다", {"serena", *fz_readers.read_state(none)["marks"]} == set(fz_readers.STATE_TOOLS) == set(STATE_NAMES))
        case("작업 폴더 없이 적은 줄", say(none + " · 기록 · 검사 건너뜀(작업 폴더 없음)") == say(none) != "")
        real = " ".join(r[1] for r in rows()[1:] if len(r) > 1)
        case("알리는 이름이 모두 실제 표에 있다", all(n in real for n in (*STATE_NAMES.values(), *(n for _, n in CLI.values()))))
        case("화면 한 줄의 꼴", say("[선택 도구] Serena 목록✗ · context7 목록✓ · sc 목록✓ · seq 목록✓ · 스택 스킬 없음") == f"{NOTICE} Serena(정확하다) — {INSTALL}")
        case("부르지 않는 명령줄 도구", "gh(" not in say(none))
        with contextlib.redirect_stdout(io.StringIO()) as said:
            rc = main(["--notice", none, "--self-test"])
        case("알림에 붙은 글자는 자체 시험이 아니다", rc == 0 and "self-test" not in said.getvalue(), said.getvalue())
        case("상태 줄의 꼴이 아니다", absent("아무 글") is None)
    bad = [(n, got) for n, good, got in cells if not good]
    for n, got in bad:
        print(f"FAIL {n} — {got}")
    print(f"self-test {len(cells) - len(bad)}/{len(cells)} passed")
    return 1 if bad else 0


def main(argv) -> int:
    if argv == ["--self-test"]:   # 다른 옵션의 값이나 뒤에 붙은 글자를 자체 시험으로 읽지 않는다
        return self_test()
    if argv[:1] == ["--notice"] and len(argv) > 1:
        if absent(argv[1]) is None:
            print("UNRUN: 상태 줄의 꼴이 아니다 — modules/tool-status.md", file=sys.stderr)
            return 2
        ln = notice(argv[1], argv[2:])
        if ln:
            print(ln)
        return 0
    root = Path(argv[argv.index("--root") + 1]).resolve() if "--root" in argv[:-1] else ROOT
    if not (root / DOC).is_file():
        print(f"UNRUN: {DOC} 가 없다 — {root}")
        return 2
    bad = problems(root)
    for x in bad:
        print(f"VIOLATION {x}")
    print(f"tool-roles: rows={max(len(rows(root)) - 1, 0)} names={len(names(root))} violations={len(bad)}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
