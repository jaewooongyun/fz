#!/usr/bin/env python3
# lint:no-root-anchor — 플러그인 루트를 참조하지 않는다. 받은 글만 읽는다.
"""셸 스크립트의 주석을 줄 번호와 함께 낸다 — `lint_contracts.py` 가 줄 번호 인용을 찾을 때 쓴다.

공용 토크나이저(`shell_tokens.lex`)는 표 밖 꼴(`case` 등)에서 읽기를 그만두므로 스크립트 전체의 주석은 이 판독으로 찾는다. 어림 판독이라 못 읽는 꼴을
Unknown 으로 내지 않는다 — 무엇을 실행하는지 정하는 데에는 쓰지 않는다.

usage: shell_comments.py --self-test
"""
import io
import os
import re
import sys
import tokenize

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import shell_tokens  # noqa: E402

_COMMENT_IN_LINE = re.compile(r"""^(?:[^'"\\]|'[^']*'|"(?:[^"\\]|\\.)*"|\\.)*?(?<!\S)(#.*)""")   # 따옴표 밖 낱말 머리의 `#` 부터
_HEREDOC_OPEN = re.compile(r"""<<(-?)[ \t]*((?:[^\s;&|()<>'"\\]|'[^'\n]*'|"(?:[^"\\\n]|\\.)*"|\\[^\n])+)""")
_QUOTED_PART = re.compile(r"""'([^']*)'|"((?:[^"\\]|\\.)*)"|\\(.)""")
_ANSI_BODY = re.compile(r"'(?:[^'\\]|\\.)*'", re.S)
_FEEDS_CODE = re.compile(r"(?<![\w.-])(?:python[\d.]*|bash|sh|zsh|node|perl|ruby)(?![\w.-])")


def _past(src, i, end, arith=False):
    """여는 글자 뒤 `i` 에서 짝 `end` 의 다음 자리 · 짝이 없으면 0. 치환 · 괄호 · 큰따옴표는 저마다 제 짝을 찾는다 — 따옴표 안의 치환이 다시 따옴표를 열어도 바깥 짝이 끊기지 않는다.
    `arith` = 산술식 안이라 작은따옴표와 `#` 이 글자다."""
    text = end == '"'
    while i < len(src):
        c = src[i]
        if c == end:
            return i + 1
        if c == "\\":
            i += 2
        elif src.startswith("$((", i) and (j := _arith_close(src, i + 1)):
            i = j
        elif src.startswith("$(", i):
            i = _past(src, i + 2, ")") or len(src)
        elif c in '"`':
            i = _past(src, i + 1, c) or len(src)
        elif c == "(" and not text:
            i = _past(src, i + 1, ")", arith) or len(src)
        elif c == "'" and not text and not arith:
            m = _ANSI_BODY.match(src, i) if src[i - 1:i] == "$" else None
            i = m.end() if m else src.find("'", i + 1) + 1 or len(src)
        elif c == "#" and not text and not arith and src[i - 1:i] in " \t\n;|&(`":
            stop = [k for k in (src.find("\n", i), src.find("`", i) if end == "`" else -1) if k >= 0]
            i = min(stop, default=len(src))
        else:
            i += 1
    return 0


def _arith_close(src, i):
    """`src[i:]` 가 `((` 로 시작할 때 산술식의 끝 다음 자리 · 산술식이 아니면(짝이 `))` 로 닫히지 않는다 — 겹친 서브셸) 0.
    따옴표를 글자로 읽은 짝이 맞아도, 코드로 읽어 안쪽 괄호가 먼저 닫히면 서브셸이다.
    `shell_tokens` 로 바꾸지 않는다 — 그쪽은 산술식 안의 백틱과 따옴표로 감싼 `))` 에서 읽기를 그만둔다(CASES 의 arith-with-backticks · nested-subshell-quoted-close)."""
    j, k = _past(src, i + 2, ")", True), _past(src, i + 2, ")")
    return j + 1 if j and src[j:j + 1] == ")" and (not k or src[k:k + 1] == ")") else 0


def _python_reads(cmd):
    """heredoc 앞까지의 글 `cmd` 에서 마지막 명령이 파이썬인가 — 명령의 경계 · 예약어 · 대입 · 래퍼(`timeout 5 python3 -`)는 공용 해석기가 정한다. 못 읽으면 아니다."""
    got = shell_tokens.commands(shell_tokens.lex(cmd))
    names = [] if shell_tokens.is_unknown(got) else [c.name for c in got if not c.depth]
    return bool(names and names[-1] and re.fullmatch(r"python[\d.]*", os.path.basename(names[-1].text)))


def _python_comments(body):
    """파이썬 본문의 [(0 부터 센 줄, 주석)] · 끝까지 읽히지 않으면 None(앞에서 모은 것도 버린다 — 틀린 자리 앞의 문자열 경계를 믿지 못한다)."""
    try:
        toks = list(tokenize.generate_tokens(io.StringIO("\n".join(body) + "\n").readline))
    except (tokenize.TokenError, SyntaxError):
        return None
    return None if any(t.type == tokenize.ERRORTOKEN for t in toks) else [(t.start[0] - 1, t.string) for t in toks if t.type == tokenize.COMMENT]


def comments(src):
    """스크립트 글 → [(줄 번호, 주석 글)]. 따옴표 · `$( … )` · 산술식 · heredoc 을 줄을 넘어 따라간다. heredoc 종결자는 셸처럼 따옴표와 역슬래시를 벗겨 읽는다.
    heredoc 본문은 코드(여는 줄의 주석 앞에 인터프리터가 있거나, 종결자가 PY 이거나, `#!` 로 시작하는 것)만 줄마다 읽는다 — 자료 본문(마크다운 · sed 글)의 `#` 은
    주석이 아니다. 그 heredoc 을 받는 명령이 파이썬이면 본문을 파이썬 토크나이저로 읽는다 — 여러 줄 문자열 안의 `#` 은 주석이 아니다(F-1418). 종결자 줄이 없는 `<<` 는 heredoc 이 아니다."""
    lines = src.split("\n")
    out, i, n, head, cut = [], 0, 1, 0, None   # n = 지금 줄 번호 · head = 지금 명령 줄의 시작 · cut = 그 줄의 주석이 시작하는 자리
    stack, docs = [""], []                     # stack 끝 = 지금 자리("" 코드 · '"' 큰따옴표 안 · ")" 치환 안 · "((" 와 "(" 산술식 안 · "`" 는 백틱 치환 안) · docs = 다음 줄부터 올 heredoc 본문
    inner = {}                                 # 겹친 깊이 → 그 깊이의 `$(` 안이 시작한 자리 — heredoc 을 받는 명령의 글을 거기서부터 읽는다
    while i < len(src):
        c = src[i]
        if c == "\n":
            n += 1
            if stack[-1] != '"':
                feeds = bool(_FEEDS_CODE.search(src[head:i if cut is None else cut]))
                for word, dash, cmd in docs:
                    body = [ln.lstrip("\t") if dash else ln for ln in lines[n - 1:]]
                    if word not in body:
                        continue
                    size = body.index(word)
                    if feeds or word == "PY" or body[0].startswith("#!"):
                        got = _python_comments(body[:size]) if _python_reads(cmd) else None
                        out += [(n + k, c) for k, c in got] if got is not None else [(n + k, m.group(1)) for k, m in enumerate(map(_COMMENT_IN_LINE.match, body[:size])) if m]
                    i, n = i + sum(len(ln) + 1 for ln in lines[n - 1:n + size]), n + size + 1
                docs, head, cut = [], i + 1, None
        elif c == "\\":
            n += src[i + 1:i + 2] == "\n"
            i += 1
        elif c == '"':
            if stack[-1] == '"':
                stack.pop()
            else:
                stack.append('"')
        elif (src.startswith("$((", i) or stack[-1] != '"' and src.startswith("((", i)) and _arith_close(src, i + (c == "$")):
            stack.append("((")
            i += 1 + (c == "$")
        elif src.startswith("$(", i):
            stack.append(")")
            i += 1
            inner[len(stack)] = i + 1
        elif c == "`" and stack[-1]:   # 산술식 · 큰따옴표 · 치환 안의 백틱 치환도 코드다
            stack.pop() if stack[-1] == "`" else stack.append("`")
        elif stack[-1] == '"':
            pass
        elif stack[-1][:1] == "(":   # 산술식 안 — `#` · `<<` · 작은따옴표는 글자다. 안에 든 `$( … )` 는 위에서 코드로 읽는다
            if c == "(":
                stack.append("(")
            elif c == ")":
                i += stack.pop() == "(("
        elif c == "'":
            m = _ANSI_BODY.match(src, i) if src[i - 1:i] == "$" else None
            j = m.end() - 1 if m else src.find("'", i + 1)
            j = len(src) if j < 0 else j
            n, i = n + src.count("\n", i, j), j
        elif c == "(" and stack[-1]:
            stack.append(")")
        elif c == ")" and stack[-1] == ")":
            stack.pop()
        elif c == "#" and (i == 0 or src[i - 1] in " \t\n;|&("):
            j = src.find("\n", i)
            j = len(src) if j < 0 else j
            if stack[-1] == "`" and "`" in src[i:j]:   # 닫는 백틱은 주석이 삼키지 않는다
                j = src.index("`", i)
            out.append((n, src[i:j]))
            cut = i if cut is None else cut
            i = j - 1
        elif src.startswith("<<<", i):
            i += 2
        elif m := _HEREDOC_OPEN.match(src, i):
            docs.append((_QUOTED_PART.sub(lambda q: "".join(g for g in q.groups() if g), m.group(2)), bool(m.group(1)), src[max(head, inner.get(len(stack), 0)):i]))
            i = m.end() - 1
        i += 1
    return out


CASES = {   # 이름: (글, 주석들) — 자료 heredoc 의 `#` 과 산술식의 `<<` 를 가르는 꼴마다 하나
    "mixed-quote-delim": ("cat <<E'O'F\n# 자료\nEOF\n# 진짜\n", [(4, "# 진짜")]),
    "backslash-delim": ("cat <<\\E-F\n# 자료\nE-F\n# 진짜\n", [(4, "# 진짜")]),
    "interpreter-name-in-comment": ("cat <<EOF  # bash 로 읽는다\n# 자료\nEOF\n", [(1, "# bash 로 읽는다")]),
    "arith-expansion": ("x=$(( 1 << n ))\n# 하나\nn\n# 둘\n", [(2, "# 하나"), (4, "# 둘")]),
    "arith-command": ("(( x = 1 << n ))\n# 하나\nn\n# 둘\n", [(2, "# 하나"), (4, "# 둘")]),
    "arith-with-substitution": ("x=$(( $(\n  # 치환 안 (괄호)\n  n ) + (1 << 2) ))\n# 하나\n", [(2, "# 치환 안 (괄호)"), (4, "# 하나")]),
    "arith-with-comment-quote": ("x=$(( $(\n  # don't (\n  n ) + (1 << n) ))\n# 하나\nn\n# 둘\n", [(2, "# don't ("), (4, "# 하나"), (6, "# 둘")]),
    "arith-with-quoted-paren": ("x=$(( $(\n  printf 1\n  : \")\"\n) + (1 << n) ))\n# 하나\nn\n# 둘\n", [(5, "# 하나"), (7, "# 둘")]),
    "arith-with-nested-quote": ("x=$(( $(\n printf 1\n : \"$(printf %s \")\")\"\n) + (1 << true) ))\n# 하나\ntrue\n# 둘\n", [(5, "# 하나"), (7, "# 둘")]),
    "arith-with-nested-arith": ("x=$(( $(echo \"$(( 1 + (2) ))\" # 안\n) + (1 << true) ))\n# 하나\ntrue\n# 둘\n", [(1, "# 안"), (3, "# 하나"), (5, "# 둘")]),
    "arith-with-backticks": ("x=$(( `\n  # 백틱 안\n  echo 1 # 뒤` + (1 << 2) ))\n# 하나\n", [(2, "# 백틱 안"), (3, "# 뒤"), (4, "# 하나")]),
    "quoted-backticks": ("x=\"a # b `\n  # 백틱 안\n  echo 1` c # d\" # 끝\n", [(2, "# 백틱 안"), (3, "# 끝")]),
    "arith-in-quotes": ("echo \"$(( 1 # 2 ))\" # 끝\n", [(1, "# 끝")]),
    "nested-subshell": ("((a; b) | c)\n# 하나\n", [(2, "# 하나")]),
    "nested-subshell-quoted-close": ("((grep -q '))' f) || true)\n# 하나\n", [(2, "# 하나")]),
    "code-body": ("python3 - <<'E'\nx = 1  # 코드 주석\nE\n", [(2, "# 코드 주석")]),
    "f1418-python-string-not-comment": ("python3 - <<'E'\nx = '''\n# 문자열\n'''\nE\n# 진짜\n", [(6, "# 진짜")]),
    "f1418-python-comment-line-number": ("a=1\nx=$(FOO=1 timeout 5 /usr/bin/python3 - \"$(sort a)\" 2>&1 <<'E' | sort\nx = '''\n# 글\n'''\ny = 2  # 여기\nE\n)\n", [(6, "# 여기")]),
    "f1418-dash-heredoc-line-number": ("if true; then\n\tpython3 - <<-E\n\tx = '''\n\t# 글\n\t'''  # 여기\n\tE\nfi\n", [(5, "# 여기")]),
    "f1418-two-heredocs": ("python3 - <<A && bash -s <<B\nx = '''\n# 글\n'''\nA\necho 1\n# 셸\nB\n", [(7, "# 셸")]),
    "f1418-data-heredoc-unchanged": ("cat > f.py <<'E'; python3 f.py\nx = '''\n# 줄로 읽는다\n'''\nE\ncat <<'E'\n# 자료\nE\n", [(3, "# 줄로 읽는다")]),
    "f1418-broken-python-falls-back": ("python3 - <<'E'\n'닫지 않은 글\n# 하나\nE\npython3 - <<'E'\nx = 1  # 둘\ny = '''\n# 셋\nE\n", [(3, "# 하나"), (6, "# 둘"), (8, "# 셋")]),
    "f1418-case-arm": ("case $1 in\n  a) python3 - <<'E' ;;\nx = '''\n# 글\n'''\nE\nesac\n", []),
    "data-body": ("cat <<E\n# 자료\nE\necho \"a # b\" # 끝\n", [(4, "# 끝")]),
}


def self_test():
    bad = {k: got for k, (src, want) in CASES.items() for got in [comments(src)] if got != want}
    for k, got in bad.items():
        print(f"FAIL {k}: {got}")
    for k in CASES if os.environ.get("FZ_SELFTEST_LIST") else ():
        if k not in bad:
            print(f"PASS {k}")
    print(f"self-test {len(CASES) - len(bad)}/{len(CASES)} passed")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(self_test() if sys.argv[1:] == ["--self-test"] else print(__doc__.split("\n\n")[-1], file=sys.stderr) or 2)
