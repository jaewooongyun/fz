#!/usr/bin/env python3
# diff-parse: not-a-diff — `^---` · `^--- ` 은 YAML 머리 경계 후보 꼴과 그 예외(diff 머리)를 가르는 탐지 패턴 · self-test 입력이다. diff 를 파싱하지 않는다
"""lint_readers.py — findings 레지스트리 · 대화록 판독기를 공용 모듈 밖에서 다시 손으로 짜는 것을 막는다.

같은 판독(frontmatter 값 · 코드 울타리 · 사람 글 판별 · journal 짝짓기)을 스크립트마다 따로 짜면 한 곳을 고쳐도 다른
곳이 옛 규칙으로 남는다 — 그래서 넷 다 `fz_readers.py` 한 곳에 둔다. 이 lint 는 그 밖에서 판독 꼴이 새로 생기면 막는다.

## 계약

후보 꼴이 든 스크립트는 공용 모듈을 쓰거나, 첫 40줄 안에 선언 한 줄을 둔다(`lint_diff_parsers.py` 관례):

    # fz-readers: waived <종류>[,<종류>…] — <사유>

종류 = frontmatter · fence · human · journal. 사유 필수. 선언이 덮지 않는 종류의 후보는 위반이고, 후보가 없는 종류를
면제하면 낡은 면제로 위반이다(쓸모없어진 면제가 쌓여 새 판독기를 덮지 않게).

## 후보 꼴

- 파이썬: AST 문자열 상수(f-string 은 `{}` 로 이어 붙인다). docstring · 이름에 self_test · selftest 가 든 함수 안은 보지 않는다
  - frontmatter — 정규식 꼴 `^---`(diff 머리 `^--- ` 는 뺀다) · `\\A---` · 맨 앞 `---\\n`(`re.match` 경계) · 엔트리 필드 정규식(`^applied:` 꼴) ·
    스킬 · 에이전트 칸 정규식(`^allowed-tools:` 꼴 — `model` 은 GPT 실행 기록 머리와 같은 키라 뺀다) · `^{…}:` f-string → 어디서든.
    맨 글자 `---` · `\\n---` → 비교 · startswith · split · `re.*` 의 인자일 때만(쓰기만 하는 자리는 후보가 아니다)
  - fence — 백틱 · 물결표 셋 이상이 든 정규식 꼴 상수 → 어디서든. 맨 글자는 위와 같은 읽기 자리에서만
  - human — 대화록 키 `origin` · `isMeta` · `isCompactSummary` · `queued_command` · `humanTurn` · `command-args` ·
    `pasted_content` → 어디서든
  - journal — journal 이벤트 종류 `started` → 비교 자리에서만(`.get("started")` 같은 칸 이름은 후보가 아니다)
- 셸: 주석 아닌 줄의 글자(heredoc 본문 포함)에 같은 꼴 — 읽기 자리를 가리지 못해 맨 글자도 후보다

⚠️ 한계 — 범위: `scripts/` 바로 아래 `.py` · `.sh` 만 본다(공용 모듈 · 이 파일 · 이름에 selftest 가 든 시험 모듈은 뺀다).
   입도: 선언은 파일 단위다 — 면제한 파일 안의 새 판독기는 막지 못한다. 그래서 면제 사유를 구체적으로 적는다.

usage: lint_readers.py [--root <플러그인 루트>] [--self-test]
exit: 0 위반 0 · 1 위반 · 2 판독 실패(UNKNOWN — 통과가 아니다)
"""
import ast
import os
import re
import sys
import tempfile

KINDS = ("frontmatter", "fence", "human", "journal")
DECL = re.compile(r"^\s*#\s*fz-readers:\s*waived\b(.*)$")
DECL_HEAD_LINES = 40
SKIP = ("fz_readers.py", "lint_readers.py")
SCRIPTS_DIR = os.path.dirname(os.path.abspath(__file__))
FIELDS = ("id|date|status|class|applied|applied_ref|recheck_on|deadline|failure_class|observed_with|p_id|"
          "last_observed|exit_condition|owner|title|axis")
SKILL_FIELDS = "name|description|tools|allowed-tools"
FM_REGEX = re.compile(r"\^---(?! )|\\A---|\A(?:\(\?[a-zA-Z]+\))?---\\n|^(?:\(\?[a-zA-Z]+\))?\^(?:\(\?:)?\(?(?:" + FIELDS + r")\b"
                      r"|^(?:\(\?[a-zA-Z]+\))?\^(?:" + SKILL_FIELDS + r"):|\^\{\}(?:\\s\*)?:")
FM_LITERAL = re.compile(r"\n?---\n?")
FENCE_MARK = re.compile(r"`{3,}|~{3,}|`\{3|~\{3|\[`~\]\{3")
REGEXISH = re.compile(r"\\|\(\?|\[|\{3|\^|\.\*|\|")
HUMAN_KEYS = {"origin", "isMeta", "isCompactSummary", "queued_command", "humanTurn"}
HUMAN_IN = ("command-args", "pasted_content")
READ_CALLS = {"startswith", "endswith", "split", "rsplit", "partition", "rpartition", "find", "rfind", "index", "rindex",
              "count", "compile", "search", "match", "fullmatch", "findall", "finditer", "sub", "subn"}


def kinds_of(s: str, reading: bool) -> set:
    """문자열 하나 → 후보 종류. reading = 비교 · 읽기 호출의 인자 자리인가(맨 글자는 그 자리에서만 후보다)."""
    k = set()
    if FM_REGEX.search(s) or (reading and FM_LITERAL.fullmatch(s)):
        k.add("frontmatter")
    if FENCE_MARK.search(s) and (reading or REGEXISH.search(s)):
        k.add("fence")
    if s in HUMAN_KEYS or any(x in s for x in HUMAN_IN):
        k.add("human")
    if s == "started" and reading:
        k.add("journal")
    return k


def _reading(node, parent) -> bool:
    p = parent.get(id(node))
    if isinstance(p, (ast.Tuple, ast.List, ast.Set)):   # startswith(("```", "~~~")) · x in ("---", …)
        node, p = p, parent.get(id(p))
    if isinstance(p, ast.Compare):
        return True
    return isinstance(p, ast.Call) and any(a is node for a in p.args) and isinstance(p.func, ast.Attribute) \
        and p.func.attr in READ_CALLS


def scan_py(text: str) -> dict:
    """파이썬 원문 → {종류: [줄]}. SyntaxError 는 호출자가 판독 실패로 올린다."""
    tree = ast.parse(text)
    parent, docs, hits = {}, set(), {}
    for node in ast.walk(tree):
        for child in ast.iter_child_nodes(node):
            parent[id(child)] = node
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)) and node.body:
            first = node.body[0]
            if isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant):
                docs.add(id(first.value))

    def visit(node, in_test):
        for child in ast.iter_child_nodes(node):
            test = in_test or (isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)) and re.search(r"self_?test", child.name))
            if not test:
                s = None
                if isinstance(child, ast.JoinedStr):
                    s = "".join(v.value if isinstance(v, ast.Constant) and isinstance(v.value, str) else "{}" for v in child.values)
                elif isinstance(child, ast.Constant) and isinstance(child.value, str) and id(child) not in docs \
                        and not isinstance(parent.get(id(child)), ast.JoinedStr):
                    s = child.value
                for k in kinds_of(s, _reading(child, parent)) if s is not None else ():
                    hits.setdefault(k, []).append(child.lineno)
            visit(child, test)
    visit(tree, False)
    return hits


SH_TEST_OPEN = re.compile(r"^(?:if\b.*self-?test.*\bthen\b|[A-Za-z_]\w*self_?test\w*\s*\(\)\s*\{)")


def scan_sh(text: str) -> dict:
    """셸 원문 → {종류: [줄]}. 자체 시험 블록(열 0 의 `if … self-test … then` ~ `fi` · `*self_test() {` ~ `}`) 안은 보지 않는다."""
    hits, close = {}, None
    for n, line in enumerate(text.split("\n"), 1):
        if close:
            close = None if re.match(close, line) else close
            continue
        if SH_TEST_OPEN.match(line):
            close = r"^fi\b" if line.startswith("if") else r"^\}"
            continue
        if line.lstrip().startswith("#"):
            continue
        quoted = re.findall(r"""["']([^"']*)["']""", line)
        found = kinds_of(line, False) | {k for q in quoted for k in kinds_of(q, True)}
        for k in found:
            hits.setdefault(k, []).append(n)
    return hits


def declaration(lines):
    """첫 40줄의 선언 → (면제 종류 집합, 문제 목록). 선언이 없으면 (set(), [])."""
    for line in lines[:DECL_HEAD_LINES]:
        m = DECL.match(line)
        if not m:
            continue
        kinds_part, _, reason = m.group(1).partition("—")
        kinds = {k.strip() for k in kinds_part.split(",") if k.strip()}
        bad = [f"모르는 종류 {sorted(kinds - set(KINDS))}"] if kinds - set(KINDS) else []
        if not kinds:
            bad.append("면제할 종류가 없다")
        if not reason.strip():
            bad.append("사유가 없다 — `# fz-readers: waived <종류> — <사유>`")
        return kinds & set(KINDS), bad
    return set(), []


def check(root: str) -> int:
    folder = os.path.join(root, "scripts")
    try:
        names = sorted(n for n in os.listdir(folder) if n.endswith((".py", ".sh")) and n not in SKIP and "selftest" not in n)
    except OSError as exc:
        print(f"UNKNOWN: scripts/ 를 못 읽었다 — {type(exc).__name__}")
        return 2
    violations, waived, candidates = [], 0, 0
    for name in names:
        try:
            text = open(os.path.join(folder, name), encoding="utf-8").read()
            hits = scan_py(text) if name.endswith(".py") else scan_sh(text)
        except (OSError, UnicodeDecodeError, SyntaxError, ValueError) as exc:
            print(f"UNKNOWN: scripts/{name} 판독 실패 — {type(exc).__name__}: {exc}")
            return 2
        decl, bad = declaration(text.split("\n"))
        candidates += bool(hits)
        waived += bool(decl)
        for msg in bad:
            violations.append(f"scripts/{name}: 선언 — {msg}")
        for kind in KINDS:
            if kind in hits and kind not in decl:
                ns = sorted(set(hits[kind]))
                violations.append(f"scripts/{name}: {kind} 판독 후보 줄 {ns[:6]}{' …' if len(ns) > 6 else ''} — fz_readers 를 쓰거나 "
                                  f"첫 {DECL_HEAD_LINES}줄에 `# fz-readers: waived {kind} — <사유>`")
            elif kind in decl and kind not in hits:
                violations.append(f"scripts/{name}: 낡은 면제 {kind} — 후보가 없다(선언에서 뺀다)")
    for v in violations:
        print(f"VIOLATION {v}")
    print(f"lint_readers: 파일 {len(names)} · 후보 든 파일 {candidates} · 면제 선언 {waived} · 위반 {len(violations)}")
    return 1 if violations else 0


# ── self-test ──────────────────────────────────────────────────────────────
_MADE = []   # 셀마다 만든 임시 루트 — 셀 fixture-dirs-removed 가 남은 것이 없는지 본다


def _run(files: dict):
    import contextlib
    import io
    buf = io.StringIO()
    with tempfile.TemporaryDirectory(prefix="lint-readers-") as root:   # health-check 마다 도니 셀이 끝나면 지운다
        _MADE.append(root)
        os.makedirs(os.path.join(root, "scripts"))
        for name, body in files.items():
            with open(os.path.join(root, "scripts", name), "w", encoding="utf-8") as fh:
                fh.write(body)
        with contextlib.redirect_stdout(buf):
            rc = check(root)
    return rc, buf.getvalue()


W = "# fz-readers: waived "
F563 = 'import re\nAPPLIED = re.compile(r"^applied:\\s*(\\S+)", re.M)\n'      # 둘째 `^applied:` 정규식(F-563 꼴)
SHELL_FENCE = 'import re\nCMD = re.compile(r"```(?:bash|sh)\\n(.*?)```", re.S)\n'   # `^` 없는 울타리 정규식
CELLS = (
    ("no-declaration-exit1", {"a.py": F563}, 1, "frontmatter 판독 후보"),
    ("reason-missing-exit1", {"a.py": W + "frontmatter\n" + F563}, 1, "사유가 없다"),
    ("declaration-line-41-exit1", {"a.py": "\n" * 40 + W + "frontmatter — 스킬 파일\n" + F563}, 1, "frontmatter 판독 후보"),
    ("other-kind-waiver-exit1", {"a.py": W + "fence — 셸 예제\n" + F563}, 1, "frontmatter 판독 후보"),
    ("stale-waiver-exit1", {"a.py": W + "human — 옛 사유\nx = 1\n"}, 1, "낡은 면제 human"),
    ("fence-regex-without-caret-exit1", {"a.py": SHELL_FENCE}, 1, "fence 판독 후보"),
    ("fence-literal-reading-exit1", {"a.py": 'def f(line):\n    return line.startswith(("```", "~~~"))\n'}, 1, "fence 판독 후보"),
    ("frontmatter-literal-compare-exit1", {"a.py": 'def f(line):\n    return line.strip() == "---"\n'}, 1, "frontmatter 판독 후보"),
    ("human-key-exit1", {"a.py": 'def f(ev):\n    return ev.get("origin")\n'}, 1, "human 판독 후보"),
    ("journal-started-exit1", {"a.py": 'def f(ev):\n    return ev[0] == "started"\n'}, 1, "journal 판독 후보"),
    ("journal-field-name-ok", {"a.py": 'def f(row):\n    return row.get("started")\n'}, 0, "위반 0"),
    ("diff-header-regex-ok", {"a.py": 'import re\nH = re.compile(r"^--- (\\S+)")\n'}, 0, "위반 0"),
    ("fstring-field-regex-exit1", {"a.py": 'import re\ndef f(k, t):\n    return re.search(rf"^{k}:", t, re.M)\n'}, 1, "frontmatter 판독 후보"),
    ("shell-heredoc-fence-exit1", {"a.sh": "#!/bin/bash\npython3 - <<'PY'\nimport re\nre.compile(r'^```')\nPY\n"}, 1, "fence 판독 후보"),
    ("shell-self-test-block-ignored-ok", {"a.sh": "#!/bin/bash\nif [ \"$MODE\" = \"self-test\" ]; then\n  case_fx x 1 $'```\\n안\\n```'\nfi\n"
                                                   "t_self_test() {\n  grep '^```' x\n}\necho ok\n"}, 0, "위반 0"),
    ("shell-after-self-test-block-exit1", {"a.sh": "#!/bin/bash\nif [ \"$MODE\" = \"self-test\" ]; then\n  :\nfi\ngrep '^```' x\n"}, 1, "fence 판독 후보"),
    ("waived-ok", {"a.py": "#!/usr/bin/env python3\n" + W + "frontmatter,fence — 스킬 파일 머리 · 셸 예제 추출\n" + F563 + SHELL_FENCE}, 0, "위반 0"),
    ("writer-only-ok", {"a.py": 'def f(body, out):\n    out.append("---")\n    return "```\\n" + body + "\\n```"\n'}, 0, "위반 0"),
    ("docstring-and-comment-ok", {"a.py": '"""예: `^applied:` · ``` 울타리 · origin"""\n# re.compile(r"^---")\nx = 1\n',
                                  "b.sh": "#!/bin/bash\n# grep '^---' 예시\necho ok\n"}, 0, "위반 0"),
    ("self-test-function-ignored-ok", {"a.py": 'def self_test():\n    assert "origin" and r"^applied:" and "```"\n'}, 0, "위반 0"),
    ("canonical-and-selftest-module-skipped-ok", {"fz_readers.py": F563, "x_selftest.py": F563}, 0, "위반 0"),
    ("boundary-regex-without-caret-exit1", {"a.py": 'import re\ndef f(t):\n    return re.match(r"---\\n(.*?)\\n---\\n", t, re.S)\n'}, 1,
     "frontmatter 판독 후보"),
    ("skill-field-regex-exit1", {"a.py": 'import re\nT = re.compile(r"(?m)^allowed-tools:(.*)")\n'}, 1, "frontmatter 판독 후보"),
    ("gpt-log-model-ok", {"a.py": 'import re\ndef f(line):\n    return re.match(r"^model:\\s*(\\S+)", line)\n'}, 0, "위반 0"),
    ("syntax-error-exit2", {"a.py": "def (:\n"}, 2, "UNKNOWN"),
)


def self_test() -> int:
    failed = 0
    for name, files, want_rc, want_text in CELLS:
        rc, out = _run(files)
        ok = rc == want_rc and want_text in out
        failed += not ok
        print(f"  {'ok  ' if ok else 'FAIL'} {name}" + ("" if ok else f": rc={rc} (기대 {want_rc}) · {out.strip()[:200]!r}"))
    left = [p for p in _MADE if os.path.exists(p)]
    failed += bool(left)
    print(f"  {'FAIL' if left else 'ok  '} fixture-dirs-removed" + (f": 남은 임시 루트 {len(left)}개" if left else ""))
    print(f"self-test {len(CELLS) + 1 - failed}/{len(CELLS) + 1} passed")
    return 1 if failed else 0


def main(argv) -> int:
    if argv == ["--self-test"]:
        return self_test()
    root = os.path.dirname(SCRIPTS_DIR)
    if argv[:1] == ["--root"] and len(argv) == 2:
        root = argv[1]
    elif argv:
        print("usage: lint_readers.py [--root <플러그인 루트>] [--self-test]", file=sys.stderr)
        return 2
    return check(root)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
