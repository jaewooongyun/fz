#!/usr/bin/env python3
# diff-parse: not-a-diff — `startswith("-")` · `startswith("+")` 는 명령 옵션과 날짜 형식 인자를 가른다. diff 를 파싱하지 않는다
# lint:no-root-anchor — 표와 판정 함수뿐이라 루트를 읽지 않는다
"""명령이 읽기만 하는가 — 읽기 표(READ · PLUGIN_READ)와 명령별 판정 함수, 대상이 보이는 쓰기 명령(WRITE_ARGS).

낱말을 가르지 않는다. 인자는 `shell_tokens` 의 Word 처럼 `text` · `expands` · `quoted` 를 가진 값이면 되고, 이 파일은 아무것도 싣지 않는다 —
표에 명령을 더해도 토크나이저와 그것을 지문으로 재는 A/B 원장은 바뀌지 않는다. 부르는 곳은 `shell_tokens.write_sites` 하나이고,
fz-guard 는 막는 까닭 글에 PLUGIN_READ 를 읽는다. 시험은 fz-guard 의 자체 시험이 갖는다.
⛔ fz-guard 안의 사본과 바이트까지 같아야 한다 — 설치본은 하위 플러그인 폴더만 복사된다(health-check 가 cmp 로 잰다).
"""
from __future__ import annotations

import os
import re


# ── 승인 전 창(P4)의 읽기 표 — 이름: True(어느 꼴이든 읽기) | 판정 함수(인자 → 읽기 꼴인가). ⛔ 표 밖 이름은 전부 대상 미상 쓰기다.
# 인터프리터(python · node · 셸 · perl · ruby)는 표에 없다 — 코드가 무엇을 쓰는지 읽지 않는다(쓰기 신호 표를 두지 않는다 · F-458).
# 판정 함수는 읽기 꼴만 받는다(허용 목록) — 쓰기 모드가 있는 명령(sed -i · sort -o · find -delete · git 쓰기 하위 명령 …)의 표 밖 꼴은 미상이다.
# 옵션은 따옴표와 무관하게 옵션이다(`'-i'` 도 프로그램에는 -i). 펼쳐지는 인자(`"$W/a"` · `$SHA`)는 값(경로 · 리비전 · 줄 번호)으로 본다 —
# ponytail: 펼친 값이 옵션이 되는 꼴(`X=--output=f; git diff $X`)은 만든 꼴이라 보지 않는다. 프로그램 · 하위 명령 자리의 펼침은 거절한다.
# 이 값 규칙은 print · PLUGIN_READ 의 gate_check.py 판정에는 없다 — 그 둘은 옵션이 설 수 있는 자리(print 는 `--` · 첫 글자 그대로의
# 피연산자 앞, gate_check.py 는 `--status` 뒤 원장 자리)의 펼침(따옴표 밖 중괄호 펼침 · 글롭 포함 — _literal_view)을 거절한다
EXPANSION = re.compile(r"\$\{[^{}]*\}|\$\((?:[^()]|\([^()]*\))*\)|`[^`]*`|\$[A-Za-z_][A-Za-z0-9_]*|\$[0-9?#@*$!-]")


def _sed_delim_end(s: str, i: int, d: str) -> int:
    while i < len(s):
        if s[i] == "\\":
            i += 2
            continue
        if s[i] == d:
            return i
        if s[i] == "\n":
            return -1
        i += 1
    return -1


def _sed_script_reads(s: str) -> bool:
    """sed 스크립트가 읽기 문법 안인가 — 주소(N · $ · /re/ · N~M · 범위) · ! · { } · p d n N P D q Q = l h H g G x z · s///(플래그 g p i I M 숫자) · y///.
    w · W · e · r · R · a · i · c · 분기 · 표 밖 플래그(s///w · s///e)는 거절한다."""
    i, n, depth = 0, len(s), 0

    def addr(i):
        if i < n and s[i].isdigit():
            while i < n and (s[i].isdigit() or s[i] == "~"):
                i += 1
            return i
        if i < n and s[i] == "$":
            return i + 1
        if i < n and s[i] in "/\\":
            j = _sed_delim_end(s, i + 2, s[i + 1]) if s[i] == "\\" and i + 1 < n else _sed_delim_end(s, i + 1, "/")
            if j < 0:
                return -1
            j += 1
            while j < n and s[j] in "IM":
                j += 1
            return j
        return i
    while True:
        while i < n and s[i] in " \t\n;":
            i += 1
        if i >= n:
            return depth == 0
        j = addr(i)
        if j < 0:
            return False
        if i < j < n and s[j] == ",":
            k = j + 1
            if k < n and s[k] in "+~":
                k += 1
                while k < n and s[k].isdigit():
                    k += 1
                j = k
            else:
                j = addr(k)
                if j <= k:
                    return False
        i = j
        while i < n and s[i] in " \t":
            i += 1
        if i < n and s[i] == "!":
            i += 1
            while i < n and s[i] in " \t":
                i += 1
        if i >= n:
            return False
        c = s[i]
        if c in "{}":
            depth += 1 if c == "{" else -1
            if depth < 0:
                return False
            i += 1
        elif c in "pdnNPDqQ=lhHgGxz":
            i += 1
            while i < n and s[i].isdigit():
                i += 1
        elif c in "sy" and i + 1 < n and s[i + 1] not in "\\\n":
            j = _sed_delim_end(s, i + 2, s[i + 1])
            j = _sed_delim_end(s, j + 1, s[i + 1]) if j >= 0 else -1
            if j < 0:
                return False
            i = j + 1
            while c == "s" and i < n and (s[i] in "gpiIM" or s[i].isdigit()):
                i += 1
        else:
            return False


SED_LONG = {"--quiet", "--silent", "--regexp-extended", "--posix", "--debug", "--sandbox", "--null-data", "--separate", "--unbuffered"}


def _sed_reads(args) -> bool:
    """sed — -i · -f · 표 밖 옵션이 없고 스크립트(-e 값 · 첫 피연산자)가 읽기 문법 안이다."""
    scripts, pos, i = [], [], 0
    while i < len(args):
        t = args[i].text
        if t == "--":
            pos += args[i + 1:]
            break
        if t.startswith("-") and t != "-":
            if t in ("-e", "--expression"):
                if i + 1 >= len(args):
                    return False
                scripts.append(args[i + 1])
                i += 2
                continue
            if not (re.fullmatch(r"-[nErsuz]+", t) or t in SED_LONG):
                return False                       # -i · -f · -l · 표 밖
        else:
            pos.append(args[i])
        i += 1
    scripts = scripts or pos[:1]                   # 스크립트 안 펼침(`"${A},${B}p"`)은 숫자 자리로 읽는다 — 명령 글자 자리면 문법이 거절한다
    return bool(scripts) and all(_sed_script_reads(EXPANSION.sub("1", w.text) if w.expands else w.text) for w in scripts)


_AWK_RE_LEAD = frozenset("(,{};!~&|?:=\n")         # 이 글자(공백 제외) 뒤 '/' 는 정규식 리터럴의 시작이다 — 그 밖(나눗셈 · print 뒤)은 리터럴로 보지 않는다
                                                   # (그 '/' 뒤에 리터럴이 다시 열리면 경계를 정하지 못한다 — _awk_bare 가 원문을 돌려준다)


def _awk_open_class(body: str) -> bool:
    """정규식 본문(닫는 '/' 앞까지)이 대괄호 표현 안에서 끝나는가 — gawk 는 `[/]` 의 '/' 에서 정규식을 닫지 않는다. `[` 바로 뒤(`^` 다음 포함)의
    `]` 는 글자이고, 안의 `[:이름:]` · `[.x.]` · `[=x=]` 는 짝까지 건너뛴다(짝이 없으면 열린 것으로 본다)."""
    k, n, cls = 0, len(body), False
    while k < n:
        ch = body[k]
        if ch == "\\":
            k += 2
            continue
        if not cls:
            if ch == "[":
                cls, k = True, k + 1
                k += 1 if body[k:k + 1] == "^" else 0
                k += 1 if body[k:k + 1] == "]" else 0
                continue
        elif ch == "[" and body[k + 1:k + 2] in (":", ".", "="):
            e = body.find(body[k + 1] + "]", k + 2)
            if e < 0:
                return True
            k = e + 2
            continue
        elif ch == "]":
            cls = False
        k += 1
    return cls


def _awk_bare(s: str) -> str:
    """awk 프로그램에서 문자열 "…" 과 정규식 자리의 /…/ 를 `_` 하나로 바꾼 글 — `|` 판정만 이 글에 한다(system( · print > 는 원문에 한다).
    한 번의 왼→오 훑기다. 리터럴 안 역슬래시는 다음 글자를 감싸고, 닫는 따옴표 · '/' 가 같은 줄에 없으면 그 뒤를 지우지 않는다. 리터럴 밖
    역슬래시는 다음 글자와 함께 넘긴다(줄 이음 · 앞 글자를 바꾸지 않는다).
    ⛔ 경계를 정하지 못하면 원문을 그대로 돌려준다(옛 판정 — 원문의 `|` 하나라도 파이프): 나눗셈으로 본 '/' 뒤에 리터럴이 다시 열린다(그 '/' 가
    print · printf · return · 연산자 뒤 등 훑기가 모르는 자리의 정규식이면 안의 따옴표 · '/' 가 뒤의 진짜 파이프를 지운다) · 정규식 본문이
    대괄호 표현 안에서 끝난다(_awk_open_class — 구현마다 그 '/' 에서 닫는지가 다르다)."""
    out, prev, i, n, div = [], "", 0, len(s), False
    while i < n:
        c = s[i]
        if c == "\\":
            out.append(s[i:i + 2])
            i += 2
            continue
        if c == '"' or (c == "/" and (not prev or prev in _AWK_RE_LEAD)):
            if div:
                return s                           # 앞의 나눗셈 '/' 가 정규식이었다면 이 리터럴 경계는 틀린다
            j = i + 1
            while j < n and s[j] not in (c, "\n"):
                j += 2 if s[j] == "\\" else 1
            if j >= n or s[j] != c:
                return "".join(out) + s[i:]
            if c == "/" and _awk_open_class(s[i + 1:j]):
                return s                           # `[/]` — gawk 는 이 '/' 에서 닫지 않는다
            out.append("_")
            prev, i = "_", j + 1
            continue
        div = div or c == "/"
        out.append(c)
        prev = prev if c in " \t" else c
        i += 1
    return "".join(out)


def _awk_reads(args) -> bool:
    """awk — 프로그램이 펼쳐지지 않고 파이프(`|` — `||` · 문자열 · 정규식 자리 /…/ 안은 제외 · _awk_bare) · system( · print/printf 뒤 `>` 가 없다.
    -f · 표 밖 옵션은 거절."""
    i = 0
    while i < len(args):
        t = args[i].text
        if t in ("-F", "-v"):
            i += 2
        elif t[:2] in ("-F", "-v") or t == "--":
            i += 1
        elif t.startswith("-") and t != "-":
            return False
        else:
            break
    if i >= len(args) or args[i].expands:
        return False
    s = args[i].text
    if "|" in _awk_bare(s).replace("||", "") or re.search(r"\bsystem\s*\(", s):
        return False
    return not any(re.search(r"\bprintf?\b[^>]*>", st) for st in re.split(r"[;{}\n]", s))


FIND_OK = frozenset(("-name", "-iname", "-path", "-ipath", "-wholename", "-iwholename", "-regex", "-iregex", "-lname", "-ilname", "-type",
                     "-maxdepth", "-mindepth", "-mtime", "-mmin", "-atime", "-amin", "-ctime", "-cmin", "-newer", "-newermt", "-size",
                     "-perm", "-user", "-group", "-links", "-inum", "-samefile", "-empty", "-print", "-print0", "-printf", "-ls", "-prune",
                     "-o", "-or", "-a", "-and", "-not", "-depth", "-d", "-xdev", "-mount", "-quit", "-true", "-false", "-follow", "-L",
                     "-H", "-P", "-E", "-s", "-x", "-nouser", "-nogroup", "-readable", "-writable", "-executable", "-regextype"))


def _find_reads(args) -> bool:
    """find — 옵션 단어가 전부 검사 · 출력 표 안이다(-delete · -exec · -ok · -fprint 류는 표 밖)."""
    return all(not w.text.startswith("-") or w.text in FIND_OK or re.fullmatch(r"[-+]\d+[a-zA-Z]?", w.text) for w in args)


SORT_LONG = {"--numeric-sort", "--reverse", "--unique", "--key", "--field-separator", "--ignore-case", "--human-numeric-sort",
             "--version-sort", "--stable", "--general-numeric-sort", "--month-sort", "--random-sort", "--check", "--merge", "--sort",
             "--zero-terminated", "--ignore-leading-blanks", "--dictionary-order", "--temporary-directory", "--buffer-size", "--parallel"}


def _sort_reads(args) -> bool:
    """sort — -o · --output · --compress-program · 표 밖 옵션이 없다."""
    skip = False
    for w in args:
        t = w.text
        if skip or not t.startswith("-") or t == "-":
            skip = False
            continue
        if t == "--":
            break
        if t.startswith("--"):
            if t.split("=", 1)[0] not in SORT_LONG:
                return False
            continue
        for k, ch in enumerate(t[1:]):
            if ch in "ktTS":
                skip = k == len(t) - 2             # 값이 다음 단어다
                break
            if ch not in "nrufbhVsgMRcCmzdi":
                return False                       # -o 와 표 밖
    return True


def _uniq_reads(args) -> bool:
    """uniq — 피연산자가 하나 이하다(둘째 피연산자는 출력 파일이다)."""
    n, skip = 0, False
    for w in args:
        t = w.text
        if skip:
            skip = False
        elif t in ("-f", "-s", "-w"):
            skip = True
        elif t.startswith("-") and t != "-":
            if not re.fullmatch(r"-[cdDuiz]+|-[fsw]\d+|--(?:count|repeated|unique|ignore-case|zero-terminated|all-repeated|skip-fields|"
                                r"skip-chars|check-chars)(?:=\S*)?", t):
                return False
        else:
            n += 2 if w.expands and not w.quoted else 1   # 따옴표 없는 펼침은 낱말이 갈린다 — 둘째 피연산자(출력 파일)가 될 수 있다
    return n <= 1


GIT_READ = frozenset(("status", "log", "show", "diff", "grep", "rev-parse", "ls-tree", "ls-files", "ls-remote", "merge-base", "rev-list",
                      "cat-file", "for-each-ref", "blame", "annotate", "describe", "shortlog", "show-ref", "name-rev", "whatchanged",
                      "range-diff", "cherry", "check-ignore", "check-attr", "count-objects", "var", "version", "help", "diff-tree",
                      "diff-index", "diff-files", "show-branch", "verify-commit", "verify-tag", "--version", "--help"))
GIT_GLOBAL = {"--no-pager", "-P", "--no-optional-locks", "--literal-pathspecs", "--glob-pathspecs", "--noglob-pathspecs",
              "--icase-pathspecs", "--no-replace-objects", "--bare"}
GIT_LIST_TAKES = {"--contains", "--no-contains", "--merged", "--no-merged", "--points-at", "--sort", "--format"}
GIT_LIST_FLAGS = {"-a", "-r", "-v", "-vv", "--all", "--remotes", "--verbose", "--show-current", "--no-color", "--color", "--column",
                  "--no-column", "-i", "--ignore-case", "--omit-empty", "--list", "-l"}
GIT_CONFIG_GET = {"--get", "--get-all", "--get-regexp", "--list", "-l", "--get-urlmatch", "--get-color", "--get-colorbool"}
GIT_CONFIG_FLAGS = {"--global", "--local", "--system", "--worktree", "--show-origin", "--show-scope", "--name-only", "--null", "-z",
                    "--bool", "--int", "--path", "--includes", "--no-includes", "--bool-or-int", "--expiry-date", "--all", "--regexp"}
GIT_CONFIG_TAKES = {"--file", "-f", "--blob", "--type", "--default"}


def _plain(args) -> list:
    return [w for w in args if not w.text.startswith("-")]


def _git_list_reads(r) -> bool:
    """git branch · tag 의 목록 꼴 — 이름 인자는 --list · -l 과 함께일 때만(아니면 만든다)."""
    listing, i = any(w.text in ("--list", "-l") for w in r), 0
    while i < len(r):
        t = r[i].text
        if t in GIT_LIST_TAKES:
            i += 2
        elif t.split("=", 1)[0] in GIT_LIST_TAKES | {"--color", "--column"} or t in GIT_LIST_FLAGS or re.fullmatch(r"-n\d*", t):
            i += 1
        elif not t.startswith("-") and listing:
            i += 1
        else:
            return False
    return True


def _git_config_reads(r) -> bool:
    """git config 의 조회 꼴 — --get 류 · --list · 새 꼴 `config get|list` · 키 하나만."""
    if r and r[0].text in ("get", "list"):
        r = r[1:]
    elif not (any(w.text in GIT_CONFIG_GET for w in r) or len(_plain(r)) == 1):
        return False
    i = 0
    while i < len(r):
        t = r[i].text
        if t in GIT_CONFIG_TAKES:
            i += 2
        elif t in GIT_CONFIG_GET or t in GIT_CONFIG_FLAGS or t.split("=", 1)[0] in GIT_CONFIG_TAKES or not t.startswith("-"):
            i += 1
        else:
            return False
    return True


GIT_FORMS = {
    "branch": _git_list_reads, "tag": _git_list_reads, "config": _git_config_reads,
    "remote": lambda r: all(w.text in ("-v", "--verbose") for w in r if w.text.startswith("-"))
    and (not _plain(r) or _plain(r)[0].text in ("get-url", "show")),
    "stash": lambda r: bool(r) and r[0].text in ("list", "show"),
    "worktree": lambda r: bool(r) and r[0].text == "list",
    "notes": lambda r: not r or r[0].text in ("list", "show"),
    "reflog": lambda r: not r or r[0].text in ("show", "exists") or r[0].text.startswith("-"),
    "symbolic-ref": lambda r: len(_plain(r)) <= 1 and all(w.text in ("-q", "--quiet", "--short") for w in r if w.text.startswith("-")),
    "archive": lambda r: not any(w.text.startswith("-o") for w in r),
    "apply": lambda r: any(w.text in ("--check", "--stat", "--numstat", "--summary") for w in r) and not any(w.text == "--apply" for w in r),
}


def _git_reads(args) -> bool:
    """git — 전역 옵션(-C 값 · --no-pager …) 뒤 하위 명령이 읽기 표(GIT_READ) 안이거나 GIT_FORMS 의 읽기 꼴이다.
    -c(설정 덮기) · 표 밖 전역 옵션 · 어디든 --output · grep -O(페이저 실행)는 거절한다."""
    i = 0
    while i < len(args) and (args[i].text in GIT_GLOBAL or args[i].text == "-C" or args[i].text.startswith(("--git-dir=", "--work-tree="))):
        i += 2 if args[i].text == "-C" else 1
    if i >= len(args):
        return i == len(args)
    sub, rest = args[i].text, args[i + 1:]
    if args[i].expands or any(w.text == "--output" or w.text.startswith("--output=") for w in rest):
        return False
    if sub in GIT_READ:
        return not (sub == "grep" and any(w.text in ("-O", "--open-files-in-pager") or w.text.startswith("--open-files-in-pager=")
                                          for w in rest))
    return sub in GIT_FORMS and GIT_FORMS[sub](rest)


GH_READ = {"pr": {"view", "list", "diff", "checks", "status"}, "issue": {"view", "list", "status"}, "release": {"view", "list"},
           "repo": {"view"}, "run": {"view", "list"}, "workflow": {"view", "list"}, "auth": {"status"}, "search": None}


def _gh_reads(args) -> bool:
    """gh — 명사 · 동사가 읽기 표 안이거나 `gh api` GET(-X · --method 가 GET 이 아니거나 필드 · --input 을 주면 거절 · graphql 거절)."""
    i = 0
    while i < len(args) and args[i].text in ("-R", "--repo"):
        i += 2
    pos = args[i:]
    if not pos:
        return False
    a = pos[0].text
    if a in ("--version", "version", "--help", "help"):
        return True
    if a == "api":
        r, method, fields, k = pos[1:], None, False, 0
        while k < len(r):
            t = r[k].text
            if t in ("-X", "--method"):
                method, k = (r[k + 1].text if k + 1 < len(r) else ""), k + 2
                continue
            if t.startswith("--method="):
                method = t.split("=", 1)[1]
            elif t.startswith("-X"):
                method = t[2:]
            elif t in ("--field", "--raw-field", "--input") or t.startswith(("-f", "-F", "--field=", "--raw-field=", "--input=")):
                fields = True                      # 필드를 주면 gh 는 POST 로 바꾼다(-X GET 을 밝히면 쿼리 문자열)
            k += 1
        return bool(r) and r[0].text != "graphql" and (method or "GET").upper() == "GET" and (not fields or method is not None)
    return a in GH_READ and (GH_READ[a] is None or (len(pos) > 1 and pos[1].text in GH_READ[a]))


def print_reads(args) -> bool:
    """zsh print — 옵션이 -r · -n · -l(묶음 포함) · -- 뿐이다. `--` 뒤 · 첫 글자 그대로의 피연산자부터는 값이다(뒤 펼침도 값).
    그 앞의 펼쳐지는 단어(`"$O"` · `${O}` · `$(…)` · 백틱 · `-$O` · 따옴표 밖 중괄호 · 글롭 `{-v,a}` · `*` — _literal_view)는 옵션이 될 수 있어
    거절한다(`O=-v` → 변수에 쓴다 · 빈 값은 사라진다).
    -s · -z · -u · -p · -S · -v 같은 표 밖 옵션 · 홀로 선 `-` 는 거절한다(히스토리 · 편집 버퍼 · 다른 fd 에 쓴다).
    세션 셸이 zsh 일 때만 읽기다 — 훅이 보는 신호는 SHELL 환경 변수의 basename 하나다(휴리스틱: Bash 도구가 실제로 띄우는 셸은 보지 못한다).
    그 밖(bash · sh · 빈 값 · 없음)이면 print 는 PATH 의 다른 프로그램일 수 있어(mailcap 의 print 동작 등) 표 밖 이름처럼 거절한다."""
    if os.path.basename(os.environ.get("SHELL") or "") != "zsh":
        return False
    for w in args:
        t = w.text
        if w.expands:
            return False
        if t == "--" or not t.startswith("-"):
            return True
        if not re.fullmatch(r"-[rnl]+", t):
            return False
    return True


READ = dict.fromkeys((
    "echo", "printf", "cat", "head", "tail", "grep", "egrep", "fgrep", "cut", "wc", "ls", "tr", "diff", "cmp", "comm", "paste", "column",
    "nl", "rev", "tac", "fold", "expand", "seq", "od", "hexdump", "strings", "basename", "dirname", "realpath", "readlink", "stat", "du",
    "df", "ps", "pgrep", "lsof", "which", "type", "pwd", "true", "false", ":", "test", "[", "[[", "jq", "shasum", "md5", "md5sum",
    "sha256sum", "cksum", "sleep", "wait", "cd", "pushd", "popd", "set", "unset", "export", "local", "declare", "typeset", "readonly",
    "read", "shift", "exit", "return", "break", "continue", "env", "printenv", "command", "xargs", "whoami", "id", "uname", "sw_vers",
    "mdfind", "mdls", "tput", "locale"), True)
READ.update({"sed": _sed_reads, "awk": _awk_reads, "find": _find_reads, "sort": _sort_reads, "uniq": _uniq_reads, "git": _git_reads,
             "gh": _gh_reads, "print": print_reads,
             "rg": lambda a: not any(w.text == "--pre" or w.text.startswith("--pre=") for w in a),
             "date": lambda a: all(w.text.startswith("+") or (w.text.startswith("-") and not w.text.startswith(("-s", "--set"))) for w in a),
             "base64": lambda a: not any(w.text.startswith(("-o", "--output")) for w in a)})


# F-583 — 승인 전 창의 읽기 전용 Apple 도구(시뮬 · 빌드 요청의 사실 확인). 하위 명령 단위로만 받는다 — create · boot · install ·
#   io(스크린숏 파일) · -convert · -output 같은 쓰기 꼴은 표 밖이라 대상 미상 쓰기로 남는다. 인터프리터(python -c)는 그대로 막는다
SIMCTL_READ = {"list", "getenv", "get_app_container", "listapps"}


def _xcrun_reads(a) -> bool:
    if len(a) < 2 or a[0].expands or a[1].expands:
        return False
    if a[0].text == "devicectl":                  # list 도 -j/--json-output · -l/--log-output 이면 파일을 쓴다(GPT 리뷰 P1)
        return a[1].text == "list" and not any(w.expands or w.text in ("-j", "-l") or w.text.startswith(("--json-output", "--log-output"))
                                               for w in a[2:])
    return a[0].text == "simctl" and a[1].text in SIMCTL_READ


READ.update({"xcrun": _xcrun_reads,
             # 엔트리 제안 꼴만 받는다 — 꼴마다 실행 전후 무쓰기 대조를 남겼다(작업 폴더 fixwave/f583-nowrite.txt)
             "plutil": lambda a: len(a) == 2 and a[0].text == "-p",
             "vtool": lambda a: len(a) == 2 and a[0].text == "-show-build",
             "xcode-select": lambda a: len(a) == 1 and a[0].text == "-p",
             "xcodebuild": lambda a: len(a) == 1 and a[0].text == "-version"})
# F-851 — 버전 조회(fz 가 observed_with · 환경 지문에 적는 값). 이름마다 무쓰기 대조를 남긴 꼴만 받는다 — claude --version: 임시 HOME · cwd 에서
#   돌려 항목 수 3 → 3. 이름을 묶지 않은 `<아무 이름> --version` 은 받지 않는다(인자를 읽지 않는 스크립트가 그대로 돈다)
READ.update({"claude": lambda a: len(a) == 1 and a[0].text == "--version" and not a[0].expands})
# 승인 전 창에서 부르는 플러그인 스크립트 — 읽기만 하거나 플러그인 자기 상태(~/.fz)만 쓴다. 이름: 받는 하위 명령(None = 전부) |
#   판정 함수(인자 → 읽기 꼴인가). gate_check.py 는 `--status <원장>`(파싱만 · CHECK 미실행)만 읽기다 — 다른 인자는 원장을 쓸 수 있다.
#   원장은 펼침(따옴표 밖 중괄호 펼침 · 글롭 포함) 없는 글자 그대로다(펼친 값은 옵션 하나 · 여럿이 될 수 있다) · 판정 함수 꼴은 앞에 환경 대입 · env 래퍼가 없을 때만(plugin_reads)
PLUGIN_READ = {"gpt-choice.sh": {"get", "decide", "options"}, "autonomy_decide.py": None, "mode_gate.py": {"eyes", "lead-effort"}, "intent_route_probe.py": None,
               "tool_roles.py": lambda a: len(a) > 1 and a[0].text == "--notice" and all(x.text in ("gh", "gpt") and not x.expands for x in a[2:]),
               "gate_check.py": lambda a: len(a) == 2 and a[0].text == "--status" and not a[1].expands and not a[1].text.startswith("-")}
# 대상이 보이는 쓰기 명령 — 받는 옵션 글자 묶음(값 받는 옵션 · 긴 옵션 · 표 밖 글자면 대상 미상) · `--` 뒤는 전부 대상
WRITE_ARGS = {"tee": "aip", "rm": "rfRivdPWx", "touch": "acmh", "mkdir": "pv", "cp": "RrfinpvacHLPXx", "mv": "finvh"}


def plugin_reads(n: str, name, args, env_prefix=False) -> bool:
    """`bash …/scripts/gpt-choice.sh get` · `python3 …/scripts/mode_gate.py …` 처럼 PLUGIN_READ 의 스크립트를 부르는가 —
    스크립트 경로는 펼쳐져도 된다(`${FZ_PLUGIN_ROOT}`) · 마지막 두 마디(scripts/이름)와 하위 명령 글자(또는 그 이름의 판정 함수)로 가린다.
    판정 함수가 있는 이름(gate_check.py)은 env_prefix(앞에 `NAME=값` 대입 · env 래퍼)가 없을 때만 읽기다 — 그 스크립트는 환경 값
    `FZ_GATES_TRACE` 가 가리키는 파일에 호출 기록을 덧붙인다."""
    if re.fullmatch(r"python[0-9.]*|bash|sh|zsh", n):
        if not args:
            return False
        name, args = args[0], args[1:]
    script = name.text
    base = os.path.basename(script)
    if os.path.basename(os.path.dirname(script)) != "scripts" or base not in PLUGIN_READ:
        return False
    subs = PLUGIN_READ[base]
    if callable(subs):
        return not env_prefix and subs(args)
    return subs is None or (bool(args) and not args[0].expands and args[0].text in subs)


def write_targets(n: str, args):
    """WRITE_ARGS 명령의 대상 단어 — None 이면 대상을 모른다(표 밖 옵션 · cp · mv 인자 부족)."""
    out, ends = [], False
    for w in args:
        t = w.text
        if not ends and t.startswith("-") and t != "-":
            if t == "--":
                ends = True
            elif not re.fullmatch(f"-[{WRITE_ARGS[n]}]+", t):
                return None
            continue
        out.append(w)
    if n in ("cp", "mv") and len(out) < 2:
        return None
    if n == "mv":
        return out                                 # 원본도 지운다 — 피연산자 전부가 쓰기 대상이다
    if n == "cp":
        rec = any(re.fullmatch(r"-[^-]*[Rra][^-]*", w.text) for w in args if w.text.startswith("-") and w.text != "--")
        return None if rec else out[-1:]           # 재귀 복사는 대상 아래 하위 경로를 만든다 — 그 집합을 모른다
    return out
