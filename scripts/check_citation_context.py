#!/usr/bin/env python3
# diff-parse: not-a-diff — `startswith("-")` 는 파이프 뒤 명령의 낱말이 옵션인지 가르는 데만 쓴다. diff 를 파싱하지 않는다
"""문맥 미열람 인용 검출(F-1009) — 문서의 `경로:줄` 인용 중 세션 대화록에서 그 줄이 읽기 결과로 돌아온 적 없는 것을 낸다.

덮임은 허용 목록이다. 결과에 실제로 돌아온 줄만 센다.
- Read 결과에 찍힌 줄 번호(`N<탭>` · `N→`)
- Bash `cat -n <파일>` 결과에 찍힌 줄 번호
- Bash `sed -n 'A,Bp' <파일>` · `awk 'NR>=A && NR<=B …' <파일>` — 결과 줄에 번호가 찍혔으면(awk 가 NR 을 출력) 그 번호와
  선언 범위의 교집합, 번호가 없으면 출력을 내는 파이프라인이 그 하나일 때만 A 부터 출력 줄 수만큼
- awk 패턴은 NR 범위 쌍(`NR>=A && NR<=B`)을 `||` · 괄호로 이은 것만 읽는다(번호를 찍을 때 범위 여럿 · 패턴 없이 `{… NR …}` 은
  파일 전체) — 정규식 · 다른 조건이 섞인 패턴은 grep 처럼 고른 줄이라 덮지 않는다
- 뒤 파이프는 `cut` · `head` 만 허용한다 — 다른 명령이 붙으면 그 조각은 덮지 않는다
- 한 번호가 두 조각의 선언 범위에 함께 들면 귀속 불가라 어느 쪽도 덮지 않는다
- 실패 · 오류 결과, `--before` 뒤 결과는 세지 않는다 · 잘린 결과의 번호 없는 출력은 덮지 않는다
그 밖(grep 줄 등)에만 나온 인용과 어디에도 없는 인용을 `  미열람 <인용>` 한 줄씩 낸다.

파일 같음: 호출 경로(호출 기록의 cwd · 같은 호출 안 앞선 `cd` · `NAME=값` 을 풀어 절대 경로로)의 끝이 인용 경로와 경로 마디
단위로 같을 때만 같은 파일이다 — 인용 경로의 앞 `./` · `../` 마디는 뗀다. 같은 basename 다른 폴더는 다른 파일이다.

exit 0 = 미열람 없음 · 1 = 있음 · 2 = 대화록 없음 · 판독 불가(미측정 — 통과 아님)
사용: check_citation_context.py --transcript <jsonl> --doc <파일 | -> [--before ISO] | --self-test
"""
from __future__ import annotations

import argparse
import datetime
import json
import os
import re
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import fz_readers  # noqa: E402
import shell_tokens as st  # noqa: E402

CITE = re.compile(r"(?<![\w/.~-])((?:~|/|\.{0,2}/)?[\w.~/-]*[\w-]\.\w+):(\d+)(?:-(\d+))?\b")
SED_RANGE = re.compile(r"^(\d+)(?:,(\d+))?p$")
AWK_PAIR = re.compile(r"\bNR\s*(>=|>)\s*(\d+)\s*&&\s*NR\s*(<=|<)\s*(\d+)")
AWK_GLUE = re.compile(r"[\s()]|\|\|")
AWK_PRINTS_NR = re.compile(r"\bprintf?\b[^}]*\bNR\b")
READ_NUM = re.compile(r"^\s*(\d+)(?:\t|→)")
OUT_NUM = re.compile(r"^\s*(\d+)[\t: ]")          # cat -n 의 탭 · awk `print NR": "$0` · `print NR, $0`
HARNESS_LINE = re.compile(r"^Shell cwd was reset to ")
TRUNCATED = re.compile(r"<persisted-output>|Output too large|\[\d+ lines? truncated\]")
PIPE_OK = {"cut": re.compile(r"-[nswz]*[bcdf]|--(?:bytes|characters|delimiter|fields)"),   # 값 = 다음 낱말을 값으로 먹는 옵션 꼴
           "head": re.compile(r"-[qvz]*[nc]|--(?:lines|bytes)")}
SHOWN_DEV = re.compile(r"/dev/(?:stderr|stdout|tty|fd/\d+)")   # 여기로 돌린 출력도 호출 결과에 섞인다 — 파일로 보낸 것이 아니다
NO_STDOUT = frozenset(("cd", "export", "mkdir", "rm", "cp", "mv", "touch", "true", ":", "test", "[", "set", "unset", "wait", "sleep"))
INF = float("inf")


def parse_ts(s):
    try:
        return datetime.datetime.fromisoformat(str(s).replace("Z", "+00:00"))
    except ValueError:
        return None


def read_events(path):
    """대화록 → (호출 {id: (이름, 입력, cwd)}, 결과 [(id, 오류인가, 글, 시각)]). 판독 불가 줄이 있거나 0줄이면 ValueError."""
    uses, results, bad, parsed = {}, [], 0, 0
    with open(path, encoding="utf-8", errors="replace") as fh:
        for line in fh:
            if not line.strip():
                continue
            try:
                ev = json.loads(line)
            except ValueError:
                bad += 1
                continue
            if not isinstance(ev, dict):
                bad += 1
                continue
            parsed += 1
            msg = ev.get("message")
            content = msg.get("content") if isinstance(msg, dict) else None
            if not isinstance(content, list):
                continue
            for b in content:
                if not isinstance(b, dict):
                    continue
                if b.get("type") == "tool_use" and b.get("id") not in uses:
                    uses[b.get("id")] = (b.get("name"), b.get("input") or {}, ev.get("cwd"))
                elif b.get("type") == "tool_result":
                    results.append((b.get("tool_use_id"), b.get("is_error") is True,
                                    fz_readers.message_text(b.get("content")), parse_ts(ev.get("timestamp"))))
    if bad or not parsed:
        raise ValueError(f"판독 불가 줄 {bad}건 · 읽은 줄 {parsed}건")
    return uses, results


def resolve(word, cwd, env):
    """Word 하나를 절대 경로로 — 풀 수 없는 변수 · 치환 · cwd 미상이면 None."""
    if word.subs:
        return None
    t = re.sub(r"\$\{(\w+)\}|\$(\w+)", lambda m: env.get(m.group(1) or m.group(2), "\0"), word.text)
    if "\0" in t or "$" in t:
        return None
    if t.startswith("~"):
        t = os.path.expanduser(t)
    if not os.path.isabs(t):
        if not cwd:
            return None
        t = os.path.join(cwd, t)
    return os.path.normpath(t)


def awk_ranges(prog):
    """awk 프로그램 → (선언 범위 [(아래, 위)], 번호 찍힘) — 패턴이 NR 범위 쌍 · `||` · 괄호 밖을 담으면 None."""
    head, brace, action = prog.partition("{")
    numbered = bool(brace) and bool(AWK_PRINTS_NR.search(brace + action))
    pairs = [(int(m.group(2)) + (m.group(1) == ">"), int(m.group(4)) - (m.group(3) == "<")) for m in AWK_PAIR.finditer(head)]
    if AWK_GLUE.sub("", AWK_PAIR.sub("", head)):
        return None
    if not pairs:
        return ([(1, INF)], True) if numbered else None
    return pairs, numbered


def range_reader(words, cwd, env):
    """단순 명령이 범위 읽기면 (파일, 선언 범위 [(아래, 위)], 번호 찍힘) — 아니면 None."""
    name, args = words[0].text, words[1:]
    a = [w.text for w in args]
    if name == "cat" and len(a) == 2 and a[0] == "-n":
        f = resolve(args[1], cwd, env)
        return (f, [(1, INF)], True) if f else None
    if name == "sed" and len(a) == 3 and a[0] == "-n":
        m = SED_RANGE.match(a[1])
        f = resolve(args[2], cwd, env)
        if m and f:
            lo = int(m.group(1))
            return f, [(lo, int(m.group(2) or lo))], False
        return None
    if name == "awk" and len(a) == 2:
        got, f = awk_ranges(a[0]), resolve(args[1], cwd, env)
        if got and f:
            return f, got[0], got[1]
    return None


def passes_stdin(cmd):
    """파이프 뒤 단계가 앞 단계의 출력만 지나 보내나 — 파일 인자나 입력 리다이렉트가 있으면 그 파일의 줄을 낸다(F-1107)."""
    name, ws, rs = cmd
    if name not in PIPE_OK or any(r.op.startswith("<") for r in rs):
        return False
    rest = [w.text for w in ws[1:]]
    while rest:
        t = rest.pop(0)
        if PIPE_OK[name].fullmatch(t):
            rest = rest[1:]
        elif t != "-" and not t.startswith("-"):
            return False
    return True


def shows(cmd):
    """명령이 터미널 장치나 stderr 로 출력을 돌리나 — 파이프 가운데 단계여도 호출 결과에 보인다."""
    return any(r.op == ">&" and r.fd in ("", "1") and r.target.text == "2" for r in cmd[2]) or any(
        SHOWN_DEV.fullmatch(w.text) for w in [*cmd[1], *(r.target for r in cmd[2] if r.op.startswith((">", "&>")))])


def bash_plan(cmd, cwd):
    """Bash 명령 → (범위 읽기 [(파일, 선언 범위, 번호 찍힘)], 출력 파이프라인 수) — 셸을 못 읽으면 None."""
    toks = st.lex(cmd)
    if st.is_unknown(toks):
        return None
    env, readers, outputs = {}, [], 0
    pipeline, cmdw, cmdr = [], [], []

    def end_command():
        nonlocal cmdw, cmdr
        if cmdw or cmdr:
            pipeline.append((cmdw, cmdr))
        cmdw, cmdr = [], []

    def end_pipeline():
        nonlocal cwd, outputs, pipeline
        end_command()
        cmds = []
        for ws, rs in pipeline:
            lead = 0
            while lead < len(ws) and ws[lead].assign:
                lead += 1
            if lead == len(ws):
                if len(pipeline) == 1:
                    for w in ws:
                        k, v = w.text.split("=", 1)
                        env[k.rstrip("+")] = v
                cmds.append((None, ws, rs))
            else:
                cmds.append((ws[lead].text, ws[lead:], rs))
        pipeline = []
        if not cmds:
            return
        first, last = cmds[0], cmds[-1]
        if len(cmds) == 1 and first[0] == "cd":
            w = first[1][1:]
            cwd = resolve(w[0], cwd, env) if len(w) == 1 else None
            return
        if len(cmds) == 1 and first[0] == "export":
            for w in first[1][1:]:
                if "=" in w.text:
                    k, v = w.text.split("=", 1)
                    env[k] = v
            return
        to_file = any(r.op in (">", ">>", ">|", "&>", "&>>") and r.fd in ("", "1") for r in last[2])
        shown = any(map(shows, cmds))
        if not shown and (last[0] is None or last[0] in NO_STDOUT or to_file):
            return
        outputs += 1
        if first[0] and not first[2] and not shown and all(map(passes_stdin, cmds[1:])):
            r = range_reader(first[1], cwd, env)
            if r:
                readers.append(r)

    for t in toks:
        if isinstance(t, st.Op):
            if t.text in ("|", "|&"):
                end_command()
            else:
                end_pipeline()
        elif isinstance(t, st.Word):
            cmdw.append(t)
        elif isinstance(t, st.Redir):
            cmdr.append(t)
    end_pipeline()
    return readers, outputs


def output_lines(text):
    return [ln for ln in text.splitlines() if not HARNESS_LINE.match(ln)]


def coverage(uses, results, before):
    """덮인 줄 {절대 경로: {줄}}."""
    cov = {}
    for tid, err, text, ts in results:
        if err or tid not in uses or (before and (ts is None or ts > before)):
            continue
        name, inp, cwd = uses[tid]
        if name == "Read":
            f = inp.get("file_path")
            if isinstance(f, str) and os.path.isabs(f):
                cov.setdefault(os.path.normpath(f), set()).update(
                    int(m.group(1)) for m in map(READ_NUM.match, text.splitlines()) if m)
        elif name == "Bash" and isinstance(inp.get("command"), str):
            plan = bash_plan(inp["command"], cwd)
            if not plan:
                continue
            readers, outputs = plan
            lines = output_lines(text)
            numbered = [r for r in readers if r[2]]
            if outputs > len(numbered):   # 번호 읽기 밖 출력 명령(grep -n 등)이 같은 호출에 있으면 번호 줄의 주인을 모른다(GR2-10)
                numbered = []
            for ln in lines:
                m = OUT_NUM.match(ln)
                if not m:
                    continue
                n = int(m.group(1))
                owners = [r for r in numbered if any(lo <= n <= hi for lo, hi in r[1])]
                if len(owners) == 1:
                    cov.setdefault(owners[0][0], set()).add(n)
            plain = [r for r in readers if not r[2]]
            if len(plain) == 1 and len(plain[0][1]) == 1 and outputs == 1 and not numbered and not TRUNCATED.search(text):
                f, ((lo, hi),), _ = plain[0]
                count = len(lines)
                while count and not lines[count - 1].strip():
                    count -= 1
                cov.setdefault(f, set()).update(range(lo, min(hi, lo + count - 1) + 1))
    return cov


def cite_key(path):
    p = path.replace("\\", "/")
    if p.startswith("~"):
        return os.path.normpath(os.path.expanduser(p)), True
    if os.path.isabs(p):
        return os.path.normpath(p), True
    parts = [x for x in p.split("/") if x not in ("", ".")]
    while parts and parts[0] == "..":
        parts.pop(0)
    return "/".join(parts), False


def citations(doc):
    out, seen = [], set()
    for m in CITE.finditer(doc):
        tok = m.group(0)
        if tok not in seen:
            seen.add(tok)
            lo = int(m.group(2))
            out.append((tok, m.group(1), lo, int(m.group(3) or lo)))
    return out


def unread(doc, uses, results, before=None):
    cov = coverage(uses, results, before)
    bad = []
    for tok, path, lo, hi in citations(doc):
        key, absolute = cite_key(path)
        need = set(range(lo, max(lo, hi) + 1))
        hit = any(need <= lines for f, lines in cov.items()
                  if (f == key if absolute else (f == key or f.endswith("/" + key))))
        if not hit:
            bad.append(tok)
    return bad, len(citations(doc))


def run(transcript, doc_text, before):
    if not transcript or not os.path.isfile(transcript):
        print(f"UNRUN: 대화록 없음 — {transcript} (미측정 · 통과 아님)")
        return 2
    try:
        uses, results = read_events(transcript)
    except (OSError, ValueError) as e:
        print(f"UNRUN: 대화록 판독 불가 — {e} (미측정 · 통과 아님)")
        return 2
    bad, total = unread(doc_text, uses, results, before)
    print(f"문맥 미열람 인용 {len(bad)} (인용 {total}개 중)")
    for tok in bad:
        print(f"  미열람 {tok}")
    return 1 if bad else 0


# ── self-test ── 합성 대화록만 쓴다
def _tx(rows):
    out, k = [], 0
    for r in rows:
        k += 1
        tid = f"t{k}"
        cwd = r.get("cwd", "/w/repo")
        out.append({"type": "assistant", "cwd": cwd, "timestamp": r.get("ts", "2026-01-01T00:00:00Z"),
                    "message": {"content": [{"type": "tool_use", "id": tid, "name": r["name"], "input": r["input"]}]}})
        out.append({"type": "user", "cwd": cwd, "timestamp": r.get("ts", "2026-01-01T00:00:00Z"),
                    "message": {"content": [{"type": "tool_result", "tool_use_id": tid, "is_error": r.get("err", False),
                                             "content": r["out"]}]}})
    return out


def _numbered(lo, hi, sep="\t"):
    return "\n".join(f"{n:>6}{sep}code {n}" for n in range(lo, hi + 1))


def self_test() -> int:
    results = []

    def case(name, ok, detail=""):
        results.append((name, bool(ok), detail))

    def flagged(rows, doc, before=None):
        with tempfile.TemporaryDirectory() as tmp:
            p = os.path.join(tmp, "s.jsonl")
            with open(p, "w", encoding="utf-8") as fh:
                fh.write("\n".join(json.dumps(r, ensure_ascii=False) for r in _tx(rows)) + "\n")
            uses, res = read_events(p)
        return unread(doc, uses, res, parse_ts(before) if before else None)[0]

    read = lambda f, lo, hi, **k: dict(name="Read", input={"file_path": f}, out=_numbered(lo, hi, "→"), **k)  # noqa: E731
    bash = lambda c, out, **k: dict(name="Bash", input={"command": c}, out=out, **k)  # noqa: E731
    code = lambda lo, hi: "\n".join(f"code {n}" for n in range(lo, hi + 1))  # noqa: E731

    g = flagged([bash("grep -n alpha src/a.py", "src/a.py:12:    alpha()")], "본문 `src/a.py:12` 가 근거")
    case("f1009-grep-only-flagged", g == ["src/a.py:12"], g)
    g = flagged([read("/w/repo/src/b.py", 1, 40)], "`src/a.py:12`")
    case("f1009-never-seen-flagged", g == ["src/a.py:12"], g)
    g = flagged([read("/w/repo/src/a.py", 1, 40)], "`src/a.py:12` · `src/a.py:30-35`")
    case("f1009-read-covered-clean", g == [], g)
    g = flagged([read("/w/repo/src/a.py", 1, 40)], "`src/a.py:38-45` · `src/a.py:1-40`")
    case("f1009-range-partly-read-flagged", g == ["src/a.py:38-45"], g)
    g = flagged([read("/w/repo/src/a.py", 100, 140)], "`src/a.py:12`")
    case("f1009-read-other-range-flagged", g == ["src/a.py:12"], g)
    g = flagged([read("/w/repo/src/a.py", 1, 40, err=True)], "`src/a.py:12`")
    case("f1009-failed-read-no-cover", g == ["src/a.py:12"], g)
    g = flagged([dict(name="Read", input={"file_path": "/w/repo/src/a.py"}, out=_numbered(1, 20, "\t") + "\n... (잘림)")],
                "`src/a.py:12` · `src/a.py:25`")
    case("f1009-truncated-read-returned-only", g == ["src/a.py:25"], g)
    g = flagged([read("/w/repo/src/a.py", 1, 40, ts="2026-01-01T00:10:00Z")], "`src/a.py:12`", before="2026-01-01T00:05:00Z")
    g2 = flagged([read("/w/repo/src/a.py", 1, 40, ts="2026-01-01T00:01:00Z")], "`src/a.py:12`", before="2026-01-01T00:05:00Z")
    case("f1009-read-after-cutoff-no-cover", g == ["src/a.py:12"] and g2 == [], (g, g2))
    g = flagged([bash("D=/w/repo/src; sed -n '10,20p' $D/a.py | cut -c1-80", code(10, 20))], "`src/a.py:12` · `src/a.py:25`")
    case("f1009-sed-range-covers", g == ["src/a.py:25"], g)
    g = flagged([bash("cd /w/repo && awk 'NR>=176 && NR<=188 {print NR\": \"$0}' src/a.py",
                      "\n".join(f"{n}: code" for n in range(176, 189)))], "`src/a.py:184` · `src/a.py:190`")
    case("f1009-awk-nr-range-covers", g == ["src/a.py:190"], g)
    g = flagged([bash("awk 'NR>=1&&NR<=20{print NR\": \"$0}' src/a.py; awk 'NR>=30&&NR<=40{print NR\": \"$0}' src/b.py",
                      "\n".join(f"{n}: a" for n in range(1, 21)) + "\n" + "\n".join(f"{n}: b" for n in range(30, 41)))],
                "`src/b.py:10` · `src/b.py:35` · `src/a.py:10`")
    case("f1009-awk-compound-other-file-flagged", g == ["src/b.py:10"], g)
    g = flagged([bash("awk 'NR>=1&&NR<=20{print NR\": \"$0}' src/a.py; awk 'NR>=5&&NR<=9{print NR\": \"$0}' src/b.py",
                      "\n".join(f"{n}: a" for n in range(1, 21)))], "`src/a.py:7` · `src/a.py:15` · `src/b.py:7`")
    case("f1009-overlap-ambiguous-no-cover", g == ["src/a.py:7", "src/b.py:7"], g)
    g = flagged([bash("awk '(NR>=10 && NR<=12) || (NR>=40 && NR<=42) {printf \"%4d  %s\\n\", NR, $0}' src/a.py",
                      "\n".join(f"{n:>4}  code" for n in (10, 11, 12, 40, 41, 42)))], "`src/a.py:11` · `src/a.py:41-42` · `src/a.py:20`")
    case("f1009-awk-multi-range-covers", g == ["src/a.py:20"], g)
    g = flagged([bash("awk '{printf \"%4d  %s\\n\", NR, $0}' src/a.py", "\n".join(f"{n:>4}  code" for n in range(1, 31)))],
                "`src/a.py:12` · `src/a.py:31`")
    case("f1009-awk-whole-file-numbered-covers", g == ["src/a.py:31"], g)
    g = flagged([bash("cat -n src/a.py | head -n 1; grep -n target src/b.py", "     1\tx\n45:target")], "`src/a.py:45`")
    case("gr2-10-other-output-command-no-credit", g == ["src/a.py:45"], g)
    # F-1107 — 번호 줄을 낸 것이 번호 읽기가 아닌 꼴: 파이프 뒤 단계의 파일 인자 · 입력 리다이렉트 · stderr 나 터미널로 돌린 다른 출력
    other = ["cat -n src/a.py | head -n 1 src/b.py", "cat -n src/a.py | head -n 1 < src/b.py", "cat -n src/a.py | cut -c 1-80 src/b.py",
             "cat -n src/a.py | head -n 1; grep -n target src/b.py > /dev/stderr", "cat -n src/a.py | head -n 1; grep -n target src/b.py >&2",
             "cat -n src/a.py | head -n 1; grep -n target src/b.py >/dev/stderr | wc -l > /dev/null",
             "cat -n src/a.py | head -n 1; grep -n target src/b.py | tee /dev/stderr > /dev/null"]
    miss = [c for c in other if flagged([bash(c, "45:target")], "`src/a.py:45`") != ["src/a.py:45"]]
    case("f1107-other-output-numbers-not-credited", miss == [], miss)
    plain = ["cat -n src/a.py | head -n 60", "cat -n src/a.py | head -60 | cut -c1-80", "cat -n src/a.py | cut -c 1-80 -", "cat -n src/a.py | head -qn 60",
             "cat -n src/a.py | cut -d ' ' -f 1-9 | head --lines=60", "cat -n src/a.py; grep -n target src/b.py > /tmp/hits.txt",
             "cat -n src/a.py; grep -n target src/b.py 2>/dev/null > /tmp/hits.txt"]
    miss = [c for c in plain if flagged([bash(c, _numbered(1, 60))], "`src/a.py:45`") != []]
    case("f1107-stdin-only-stages-still-credited", miss == [], miss)
    g = flagged([bash("awk 'NR>=1 && NR<=99 && /alpha/ {print NR\": \"$0}' src/a.py", "12: alpha()"),
                 bash("awk '/alpha/ {print NR\": \"$0}' src/b.py", "12: alpha()")], "`src/a.py:12` · `src/b.py:12`")
    case("f1009-awk-pattern-filter-no-cover", g == ["src/a.py:12", "src/b.py:12"], g)
    g = flagged([bash("sed -n '1,40p' a.py", code(1, 40), cwd="/w/repo/lib")], "`src/a.py:12`")
    g2 = flagged([bash("sed -n '1,40p' a.py", code(1, 40), cwd="/w/repo/src")], "`src/a.py:12`")
    case("f1009-same-relpath-other-cwd-flagged", g == ["src/a.py:12"] and g2 == [], (g, g2))
    g = flagged([bash("sed -n '10,20p' src/a.py | grep -v zzz", code(10, 20)),
                 bash("awk 'NR>=1 && NR<=40 {print NR\": \"$0}' src/b.py | grep alpha", "12: alpha()")], "`src/a.py:12` · `src/b.py:12`")
    case("f1009-sed-piped-grep-no-cover", g == ["src/a.py:12", "src/b.py:12"], g)
    g = flagged([bash("cat -n src/a.py", _numbered(1, 30))], "`src/a.py:12` · `src/a.py:31`")
    case("f1009-cat-n-covers", g == ["src/a.py:31"], g)
    g = flagged([read("/w/repo/lib/a.py", 1, 40)], "`src/a.py:12` · `a.py:12`")
    case("f1009-other-file-same-basename-flagged", g == ["src/a.py:12"], g)
    with tempfile.TemporaryDirectory() as tmp:
        import contextlib
        import io
        with contextlib.redirect_stdout(io.StringIO()) as buf:
            rc_missing = run(os.path.join(tmp, "none.jsonl"), "`src/a.py:1`", None)
            p = os.path.join(tmp, "bad.jsonl")
            open(p, "w").write("{broken\n")
            rc_bad = run(p, "`src/a.py:1`", None)
        case("f1009-no-transcript-unmeasured", rc_missing == 2 and rc_bad == 2 and "UNRUN" in buf.getvalue(), (rc_missing, rc_bad))
    # 번호 없는 sed 출력이 다른 출력 조각과 섞이면 덮지 않는다 · 덮인 줄 번호 표기 꼴(ISO · 파일 끝 줄)
    g = flagged([bash("echo start; sed -n '10,20p' src/a.py", "start\n" + code(10, 20))], "`src/a.py:12`")
    case("f1009-plain-output-mixed-no-cover", g == ["src/a.py:12"], g)
    g = flagged([bash("sed -n '10,20p' src/a.py", code(10, 20), err=True)], "`src/a.py:12`")
    case("f1009-failed-bash-no-cover", g == ["src/a.py:12"], g)

    for name, good, why in results:
        print(f"  {'PASS' if good else 'FAIL'} {name}" + ("" if good else f" — {why}"))
    passed = sum(1 for _, good, _ in results if good)
    print(f"self-test {passed}/{len(results)} passed")
    return 0 if passed == len(results) else 1


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    ap.add_argument("--transcript", help="세션 대화록(jsonl)")
    ap.add_argument("--doc", help="인용을 담은 문서 — `-` 면 stdin")
    ap.add_argument("--before", help="이 시각(ISO) 뒤의 읽기는 세지 않는다 — 없으면 끝까지")
    ap.add_argument("--self-test", action="store_true")
    a = ap.parse_args(argv)
    if a.self_test:
        return self_test()
    if not a.doc:
        ap.error("--doc 이 필요하다")
    before = parse_ts(a.before) if a.before else None
    if a.before and before is None:
        ap.error(f"--before 를 시각으로 읽지 못했다 — {a.before!r}")
    if a.doc == "-":
        text = sys.stdin.read()
    else:
        try:
            text = open(a.doc, encoding="utf-8", errors="replace").read()
        except OSError as e:
            print(f"UNRUN: 문서 없음 — {e} (미측정 · 통과 아님)")
            return 2
    return run(a.transcript, text, before)


if __name__ == "__main__":
    sys.exit(main())
