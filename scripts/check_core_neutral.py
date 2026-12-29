#!/usr/bin/env python3
# lint:no-root-anchor — 볼 트리는 `--root` 로 받고 기본값은 lang_packs.ROOT(자기 위치 기준)다
"""코어 문서가 특정 언어나 특정 도구에 매이지 않았는지 본다 — 언어 지식은 `modules/domains/<언어>/` 에, 도구 이름은 `modules/tool-roles.md` 에만 둔다.

보는 문서  스킬(본문 · references) · 모듈(언어 팩 밖) · 에이전트 · GPT 스킬 본문 · 틀 — 폴더의 정본은 scripts/operating_docs.py
           이력과 시험 시나리오(rationale.md · test-spec.md · promotion-ledger.md)는 절차가 아니라 보지 않는다
찾는 것    팩마다 pack.json 의 words 와, 홀로 선 확장자(`.swift` · `*.swift`). 파일 이름 예시(`Cart.swift`)의 확장자는 세지 않는다.
           울타리 안도 본다 — 절차가 울타리 안에 있는 문서가 많다. 다른 언어를 둘 이상 함께 든 줄의 언어 낱말은 나열로 보고 넘어간다
           작성자 저장소에 매인 것도 본다 — `AI/…guidelines` 경로 · 고정 레이어 순서 · 작성자의 이름 짓기와 호출 관례(정규식은 scripts/operating_docs.py)
           도구 이름 — 역할 표의 둘째 칸에 든 이름과 `mcp__…` (scripts/tool_roles.py). 언어 팩 문서도 본다(그 팩의 words 에 든 도구는 뺀다).
           세지 않는 것: frontmatter 의 권한 선언 · 에이전트의 `## Symbol tools` 블록 · 기계가 읽는 상태 기록의 꼴(RECORDS) · 도구를 설명하는 문서(ADAPTERS)
허용 표    tests/fixtures/docs/neutral-allow.tsv — `파일<TAB>자리<TAB>까닭`. 자리 = `§ 제목`(그 절 전체) 또는 그 줄에 든 글.
           까닭이 없는 행과, 덮는 것이 하나도 없는 낡은 행은 실패다. 언어 팩이 하나도 없는 트리에서는 낡았는지 재지 않는다 —
           팩이 정하는 낱말이 없어 행이 무엇을 덮던 것인지 알 수 없다
팩 등록    깨진 pack.json · README 표와 폴더의 어긋남도 실패다. 역할 표의 빈 칸 · 빠진 신호도 실패다

usage: check_core_neutral.py [--root 루트] [--list] · --self-test
exit: 0 통과 · 1 위반 · 2 못 쟀다(볼 문서 0개 · 허용 표 없음)
"""
from __future__ import annotations

import collections
import json
import re
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fz_readers  # noqa: E402
import lang_packs  # noqa: E402
import operating_docs  # noqa: E402
import tool_roles  # noqa: E402

ALLOW = "tests/fixtures/docs/neutral-allow.tsv"
DOCS = (*operating_docs.OPERATIVE, *operating_docs.TEMPLATES, operating_docs.GPT_SKILLS)
OUT = {"rationale.md", "test-spec.md", "promotion-ledger.md"}
# 나열로 보는 다른 언어 · 도구 이름 — 이 가운데 서로 다른 둘이 있으면 그 줄은 한 언어에 매이지 않았다
OTHERS = re.compile(r"(?<![\w.])(?:Python|py|JavaScript|TypeScript|ts|tsx|Kotlin|kt|Java|Go|Rust|rs|Ruby|C\+\+|npm|yarn|cargo|gradle|pytest|jest|Android|React|Vue)(?![\w])", re.I | re.A)
HEAD = re.compile(r"(#{1,6})[ \t]+(.+?)[ \t]*$")
ADAPTERS = {tool_roles.DOC, "modules/tool-status.md", "modules/symbol-tools-audit.md"}
RECORDS = re.compile(r"Serena: active|\[Serena 미(?:사용|덮임)|\[선택 도구\] Serena")      # 검사기 · 훅이 글자로 읽는 기록


def docs(root: Path) -> list:
    return sorted({p for g in DOCS for p in root.glob(g) if p.name not in OUT and not lang_packs.in_pack(p.relative_to(root).as_posix())})


def walk(text: str):
    """(줄 번호, 글, 감싸는 제목들, frontmatter 안인가) — 울타리와 frontmatter 안의 `#` 줄은 제목이 아니다."""
    heads, lines, end = [], text.splitlines(), fz_readers.frontmatter_close(text)
    top = text[:end[1]].count("\n") if end else 0
    for n, (ln, inside) in enumerate(zip(lines, fz_readers.fence_mask(lines)), 1):
        h = None if inside or n <= top else HEAD.match(ln)
        if h:
            heads = [x for x in heads if x[0] < len(h.group(1))] + [(len(h.group(1)), h.group(2))]
        yield n, ln, [x[1] for x in heads], n <= top


def hits(root: Path) -> list:
    """[(파일, 줄, 감싸는 제목들, 갈래, 낱말, 글)] — 코어 문서는 언어 · 한 저장소의 표지 · 도구 이름을, 언어 팩 문서는 도구 이름만 본다."""
    packs = lang_packs.packs(root)
    langs = [(p.language + " 낱말", lang_packs.word_re(p)) for p in packs]
    repo = [("한 저장소의 지침 경로", operating_docs.AI_PATH_RE), ("고정 레이어 순서", operating_docs.LAYER_RE), ("작성자 관례", operating_docs.AUTHOR_RE)]
    todo = [(f, langs, repo, tool_roles.name_re(root)) for f in docs(root)]
    todo += [(f, [], [], tool_roles.name_re(root, p.words)) for p in packs for f in sorted(p.folder.rglob("*.md"))]
    out = []
    for f, langs_of, repo_of, tool in todo:
        rel = f.relative_to(root).as_posix()
        for n, ln, heads, top in walk(f.read_text(encoding="utf-8")):
            listing = len({x.lower() for x in OTHERS.findall(ln)}) >= 2   # 언어를 나열한 줄 — 언어 낱말만 넘어간다
            look = [(kind, rx, ln) for kind, rx in ([] if listing else langs_of) + repo_of]
            if not (top or rel in ADAPTERS or any(h.startswith("Symbol tools") for h in heads)):
                look.append(("도구 이름", tool, RECORDS.sub("", ln)))
            for kind, rx, text in look:
                got = sorted({m.group(0) for m in rx.finditer(text)})
                if got:
                    out.append((rel, n, heads, kind, ", ".join(got), ln.strip()))
    return out


def read_allow(root: Path) -> tuple:
    rows, bad = [], []
    for n, ln in enumerate((root / ALLOW).read_text(encoding="utf-8").splitlines(), 1):
        if not ln.strip() or ln.startswith("#"):
            continue
        c = ln.split("\t")
        if len(c) != 3 or not all(x.strip() for x in c):
            bad.append(f"{ALLOW}:{n}: 칸이 셋(파일 · 자리 · 까닭)이 아니거나 비었다")
        else:
            rows.append((n, *c))
    return rows, bad


def covers(row, hit) -> bool:
    _n, path, where, _why = row
    return path == hit[0] and (where[2:] in hit[2] if where.startswith("§ ") else where in hit[5])


def registry(root: Path) -> list:
    """팩 폴더와 README 표가 같은 것을 말하는가."""
    good, bad = lang_packs.load(root)
    readme = root / "modules/domains/README.md"
    text = readme.read_text(encoding="utf-8") if readme.is_file() else ""
    rows = {c[0]: c for c in ([x.strip() for x in ln.strip().strip("|").split("|")] for ln in text.splitlines() if ln.startswith("|"))
            if len(c) == 3 and c[2].startswith("`modules/domains/")}
    out = [f"{x}" for x in bad]
    out += [f"modules/domains/README.md: {p.language} 의 행이 pack.json 과 다르거나 없다 — `| {p.language} | {p.applies_when} | `modules/domains/{p.language}/` |`"
            for p in good if rows.get(p.language) != [p.language, p.applies_when, f"`modules/domains/{p.language}/`"]]
    return out + [f"modules/domains/README.md: {k} 의 폴더가 없다" for k in sorted(set(rows) - {p.folder.name for p in good} - {b.split(':')[0].split('/')[-1] for b in bad})]


def check(root: Path, show=False) -> int:
    if not docs(root) or not (root / ALLOW).is_file():
        print(f"UNRUN: 볼 문서가 없거나 허용 표가 없다 — {root}")
        return 2
    rows, bad = read_allow(root)
    bad += registry(root) + tool_roles.problems(root)
    found, used, left = hits(root), collections.Counter(), []
    for h in found:
        cover = [r for r in rows if covers(r, h)]
        used.update(r[0] for r in cover)
        if not cover:
            left.append(h)
    # 팩이 없는 트리와 그 폴더를 통째로 빼고 뜬 사본에서는 낡았는지 알 수 없다
    known = [r for r in rows if lang_packs.packs(root) and (root / r[1].split("/")[0]).is_dir()]
    bad += [f"{ALLOW}:{r[0]}: 낡은 허용 행 — {r[1]} 의 `{r[2]}` 이 덮는 줄이 없다" for r in known if not used[r[0]]]
    for x in bad:
        print(f"VIOLATION {x}")
    for rel, n, heads, lang, words, text in left:
        print(f"VIOLATION {rel}:{n}: {lang}({words}) — " + (f"[{heads[-1] if heads else '-'}] {text}" if show else text[:120]))
    print(f"core-neutral: docs={len(docs(root))} packs={len(lang_packs.packs(root))} hits={len(found)} allowed={len(found) - len(left)} violations={len(bad) + len(left)}")
    return 1 if bad or left else 0


def self_test() -> int:
    import contextlib
    import io
    cells = []
    pack = {"language": "zz", "extensions": [".zig"], "applies_when": "Zig 파일을 다룰 때", "words": ["comptime", "@frame", "error union"], "script": None}
    row = "| zz | Zig 파일을 다룰 때 | `modules/domains/zz/` |"
    role = ["심볼 조회", "`Serena` 의 `find_symbol`", "`Grep`", "있음 = a. 없음 = b. 실패 = c", "정확하다", "[표지]"]

    def roles(r):
        return "\n".join("| " + " | ".join(x) + " |" for x in (tool_roles.HEAD, ["---"] * 6, r)) + "\n"
    with tempfile.TemporaryDirectory() as t:
        def one(name, skill="빌드한다\n", allow="", readme=row, data=pack, extra=None):
            root = Path(t) / name
            for rel, text in {"skills/a/SKILL.md": "# a\n\n## 절차\n\n" + skill, ALLOW: allow, "modules/domains/README.md": readme + "\n",
                              "modules/domains/zz/pack.json": json.dumps(data), "modules/domains/zz/x.md": "comptime 은 여기에 적는다\n",
                              tool_roles.DOC: roles(role), **(extra or {})}.items():
                if data is None and rel.startswith("modules/domains/"):
                    continue
                p = root / rel
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_text(text, encoding="utf-8")
            with contextlib.redirect_stdout(io.StringIO()) as out, contextlib.redirect_stderr(io.StringIO()):
                rc = check(root)
            return rc, out.getvalue()

        def case(name, want, *a, **kw):
            rc, out = one(re.sub(r"\W", "-", name), *a, **kw)
            cells.append((name, rc == want, (rc, out[-300:])))
        case("언어 낱말 없음", 0)
        case("낱말 하나", 1, "comptime 으로 푼다\n")
        case("조사가 붙은 낱말", 1, "comptime으로 푼다\n")
        case("더 긴 낱말의 일부는 아니다", 0, "comptimer 를 쓴다\n")
        case("기호로 시작하는 낱말", 1, "`@frame` 을 본다\n")
        case("두 마디 낱말", 1, "error union 을 본다\n")
        case("홀로 선 확장자", 1, "`.zig` 파일이면 본다\n")
        case("확장자 글롭", 1, "`*.zig` 를 찾는다\n")
        case("파일 이름 예시", 0, "`src/Cart.zig:12` 처럼 적는다\n")
        case("울타리 안의 절차", 1, "```\n1. comptime 을 본다\n```\n")
        case("작성자의 호출 관례", 1, "- 호출은 optional chaining 으로 한다\n")
        case("붙여 쓴 호출 관례", 1, "- 호출은 옵셔널체이닝 으로 한다\n")
        case("사용자가 베껴 쓰는 설정 양식도 본다", 1, extra={"templates/CLAUDE.md.template": "`{Feature}Router`\n"})
        case("작성자의 이름 짓기", 1, "`{Feature}Router` 를 만든다\n")
        case("여러 언어 나열", 0, "Python · Kotlin · comptime 처럼 언어마다 다르다\n")
        case("다른 언어 하나만 있으면 나열이 아니다", 1, "Python 과 달리 comptime 을 본다\n")
        case("나열한 줄이어도 한 저장소의 지침 경로는 본다", 1, "Python · Kotlin 이면 `AI/ai-guidelines.md` 를 읽는다\n")
        case("나열한 줄이어도 고정 레이어 순서는 본다", 1, "Python · Kotlin 모두 Network → Repository 로 흐른다\n")
        case("새 스킬이 베껴 쓰는 틀도 본다", 1, extra={"templates/a.md": "compatibility: comptime\n"})
        case("스킬 안의 틀도 본다", 1, extra={"skills/a/templates/t.md": "comptime\n"})
        case("허용 — 줄의 글", 0, "comptime 예시\n", "skills/a/SKILL.md\tcomptime 예시\t예시\n")
        case("허용 — 절", 0, "comptime 예시\n", "skills/a/SKILL.md\t§ 절차\t예시\n")
        case("허용은 그 절에만", 1, "빌드\n\n## 끝\n\ncomptime\n", "skills/a/SKILL.md\t§ 절차\t예시\n")
        case("하위 절도 덮는다", 0, "### 세부\n\ncomptime\n", "skills/a/SKILL.md\t§ 절차\t예시\n")
        case("울타리 안의 # 줄은 제목이 아니다", 0, "```\n# 주석\n```\ncomptime\n", "skills/a/SKILL.md\t§ 절차\t예시\n")
        case("낡은 허용 행", 1, "빌드\n", "skills/a/SKILL.md\t없는 자리\t예시\n")
        case("파일이 없어진 허용 행", 1, "빌드\n", "skills/b/SKILL.md\t없는 자리\t예시\n")
        case("폴더째 뺀 사본에서는 그 폴더의 행을 재지 않는다", 0, "빌드\n", "templates/a.md\t없는 자리\t예시\n")
        case("까닭 없는 허용 행", 1, "comptime\n", "skills/a/SKILL.md\tcomptime\t\n")
        case("한 저장소의 지침 경로", 1, "`AI/ai-guidelines.md` 를 읽는다\n")
        case("고정 레이어 순서", 1, "Network → Repository 순서로 본다\n")
        case("이력 문서는 보지 않는다", 0, extra={"skills/a/references/rationale.md": "comptime 이었다\n"})
        case("에이전트도 본다", 1, extra={"agents/a.md": "comptime 을 본다\n"})
        case("README 행이 없다", 1, readme="")
        case("README 의 조건이 다르다", 1, readme=row.replace("다룰 때", "고칠 때"))
        case("폴더 없는 행", 1, readme=row + "\n| nim | Nim | `modules/domains/nim/` |")
        case("깨진 팩", 1, data=dict(pack, role="x"))
        case("도구 이름", 1, "`find_symbol` 로 찾는다\n")
        case("조사가 붙은 제품 이름", 1, "Serena로 찾는다\n")
        case("표에 없는 MCP 이름", 1, "`mcp__other__run` 을 부른다\n")
        case("하는 일의 이름", 0, "심볼 조회로 찾고 없으면 `Grep` 을 쓴다\n")
        case("기계가 읽는 상태 기록", 0, "`Serena: active <root>` 나 `[Serena 미사용 — <사유>]` 를 적는다\n")
        case("도구 이름도 허용 표를 따른다", 0, "`find_symbol` 예시\n", "skills/a/SKILL.md\tfind_symbol\t예시\n")
        case("frontmatter 의 권한 선언", 0, extra={"skills/b/SKILL.md": "---\nallowed-tools: mcp__plugin_fz_serena__find_symbol\n---\n\n# b\n"})
        case("frontmatter 를 닫은 뒤의 본문", 1, extra={"skills/b/SKILL.md": "---\nname: b\n---\n\n`find_symbol`\n"})
        case("에이전트의 심볼 도구 블록", 0, extra={"agents/a.md": "## Symbol tools — use them\n\n- `find_symbol`\n"})
        case("그 블록이 끝난 뒤", 1, extra={"agents/a.md": "## Symbol tools\n\nx\n\n## 절차\n\n- `find_symbol`\n"})
        case("도구를 설명하는 문서", 0, extra={"modules/tool-status.md": "`find_symbol`\n"})
        case("언어 팩 문서도 도구 이름을 쓰지 않는다", 1, extra={"modules/domains/zz/y.md": "`find_symbol`\n"})
        case("팩이 가진 도구는 그 팩에서 쓴다", 0, data=dict(pack, words=["comptime", "ZigBuildMCP"]), extra={"modules/domains/zz/y.md": "`mcp__ZigBuildMCP__run`\n"})
        case("팩이 가진 도구도 코어에서는 위반", 1, "ZigBuildMCP 로 빌드한다\n", data=dict(pack, words=["comptime", "ZigBuildMCP"]))
        for i, h in enumerate(tool_roles.HEAD):
            case(f"역할 표의 빈 칸 — {h}", 1, extra={tool_roles.DOC: roles([*role[:i], "", *role[i + 1:]])})
        case("역할 표가 없다", 1, extra={tool_roles.DOC: ""})
        case("팩이 하나도 없는 트리 — 허용 행이 낡았는지 재지 않는다", 0, "빌드\n", "skills/a/SKILL.md\t없는 자리\t예시\n", readme="", data=None)
        cells.append(("볼 문서가 없으면 못 쟀다", check_quiet(Path(t) / "nowhere") == 2, None))
    bad = [(n, got) for n, good, got in cells if not good]
    for n, got in bad:
        print(f"FAIL {n} — {got}")
    print(f"self-test {len(cells) - len(bad)}/{len(cells)} passed")
    return 1 if bad else 0


def check_quiet(root):
    import contextlib
    import io
    with contextlib.redirect_stdout(io.StringIO()):
        return check(root)


def main(argv) -> int:
    if "--self-test" in argv:
        return self_test()
    root = Path(argv[argv.index("--root") + 1]).resolve() if "--root" in argv[:-1] else lang_packs.ROOT
    return check(root, show="--list" in argv)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
