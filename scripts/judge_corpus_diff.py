#!/usr/bin/env python3
# lint:no-root-anchor — run 의 두 트리와 표는 인자로 받는다. readers 는 이 파일이 든 저장소의 판독기를 견주므로 기본 저장소가 그 저장소다(--repo 로 바꾼다)
"""실사용 입력 양성 대조 — 판정기를 고칠 때 옛 판과 새 판을 실제 입력 코퍼스에 함께 돌려, 판정이 달라진 범주를 양방향으로 센다.

적대 검토는 「통과로 뒤집히는 입력」을 찾도록 지시받아 흔한 입력의 과잉 거부를 체계적으로 찌르지 않는다. 실사용 입력을 두 판에
같이 돌리면 회귀(흔한 꼴의 오판)와 설계 공백(옛 판이 우연히 잡던 쓰기)이 함께 드러난다.

판정면 둘:
  bash   fz-guard `bash_write`(읽기 · 대상 있는 쓰기 · 대상 미상 쓰기) + `gpt_review_invoked` — Bash 명령 코퍼스
  fence  check_comment_worthy `code_idents` 의 `UNLEXED`(못 읽은 코드 표식) · 식별자 집합 — 코드 펜스 코퍼스
코퍼스는 Claude Code transcript 폴더(jsonl)에서 뽑는다. ⛔ 경로는 인자로만 받는다 — 코퍼스를 저장소에 넣지 않는다.
⛔ 원문을 파일에 쓰지 않는다. --out 표에는 범주 · 건수 · 판정한 파일의 blob sha 만 간다. 원문 표본은 --examples 로 stdout 에만 낸다.
범주 이름은 고정 어휘(명령 동사 표 · 토크나이저 Unknown 사유 · 펜스 언어 표)로만 만든다 — 프로젝트 고유 이름이 새지 않는다.

사용:
  judge_corpus_diff.py run --old-root DIR --new-root DIR --transcripts DIR [--surface bash|fence] [--last N] [--examples K]
                           [--out TSV] [--dispositions TSV]
  judge_corpus_diff.py check-reviewed TSV --root DIR   (exit 0 = 머리의 new sha 가 --root 트리와 같고 모든 행에 처분 · 근거가 있다)
  judge_corpus_diff.py readers --base COMMIT --table TSV [--check] [--repo DIR]
  judge_corpus_diff.py --self-test
--dispositions: `범주<TAB>처분<TAB>근거` 줄 — 같은 범주의 --out 행에 채운다. 처분 = intended · old-false-positive · accepted-overblock.

readers — 글을 읽는 함수(READERS)를 고쳤을 때, 저장소에 실제로 있는 글을 바탕 커밋의 함수와 지금 함수에 함께 읽혀 답이 달라진 입력을 표로 낸다(F-1426).
  표의 마지막 두 칸(처분 · 근거)을 사람이 채운다. 그대로인 행의 처분은 다시 만들어도 이어 받는다 — 입력이 하나라도 늘면 새 행이다.
  --check 는 표를 쓰지 않고 다시 견준다: exit 1 = 표에 없거나 처분 · 근거가 빈 행 · 목록에서 빠진 판독기. 달라진 답이 없으면 표가 없어도 0 이다.
"""
# lint:no-root-anchor — 판정할 두 트리는 --old-root · --new-root 인자로 받는다(파일 위치로 플러그인 루트를 추론하지 않는다)
from __future__ import annotations
# fz-readers: waived fence=2 — 판정 말뭉치 글의 펜스 본문을 언어별로 추출한다(본문 추출 — fz_readers 는 안팎 판정만)
import argparse
import ast
import collections
import contextlib
import hashlib
import importlib
import io
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
from concurrent.futures import ThreadPoolExecutor

SURFACES = {
    "bash": ("mods/fz-guard/hooks/guard.py", "mods/fz-guard/hooks/shell_tokens.py", "mods/fz-guard/hooks/command_reads.py"),
    "fence": ("scripts/check_comment_worthy.py", "scripts/shell_tokens.py"),
}
DISPOSITIONS = ("intended", "old-false-positive", "accepted-overblock")
VERBS = frozenset(("rm", "mv", "cp", "touch", "mkdir", "ln", "chmod", "rsync", "tar", "unzip", "install", "patch", "truncate",
                   "tee", "sed", "git", "dd", "xargs", "find", "eval", "source", "cd", "pushd"))
INTERP = re.compile(r"^(?:python[0-9.]*|node|bash|sh|zsh|dash|perl|ruby)$")
LANGS = frozenset(("swift", "kotlin", "kt", "java", "js", "javascript", "ts", "typescript", "jsx", "tsx", "python", "py", "sh",
                   "bash", "zsh", "shell", "console", "objc", "c", "cpp", "go", "rust", "ruby", "json", "yaml", "diff", "text"))
QUIET = ("/dev/null", "/dev/stdout", "/dev/stderr", "/dev/tty")
FENCE_RE = re.compile(r"```(\w*)[^\n]*\n(.*?)```", re.S)


def blob_sha(path: pathlib.Path) -> str:
    b = path.read_bytes()
    return hashlib.sha1(b"blob %d\0" % len(b) + b).hexdigest()


# ── 코퍼스 ──────────────────────────────────────────────────────────

def corpus(transcripts: str, surface: str, last: int) -> list:
    """transcript 폴더의 최근 `last` 개 jsonl 에서 Bash 명령(또는 코드 펜스 (언어, 본문))을 중복 없이 모은다."""
    files = sorted(pathlib.Path(transcripts).expanduser().glob("*.jsonl"), key=lambda p: p.stat().st_mtime)[-last:]
    out, seen = [], set()

    def add(x):
        k = json.dumps(x, ensure_ascii=False)
        if k not in seen:
            seen.add(k)
            out.append(x)

    def texts(v):
        if isinstance(v, str):
            yield v
        elif isinstance(v, dict):
            for x in v.values():
                yield from texts(x)
        elif isinstance(v, list):
            for x in v:
                yield from texts(x)
    for f in files:
        with f.open(encoding="utf-8", errors="replace") as fh:
            for line in fh:
                if surface == "bash" and '"Bash"' not in line or surface == "fence" and "```" not in line:
                    continue
                try:
                    o = json.loads(line)
                except ValueError:
                    continue
                for c in ((o.get("message") or {}).get("content") or []) if isinstance(o, dict) else []:
                    if not isinstance(c, dict):
                        continue
                    if surface == "bash":
                        cmd = (c.get("input") or {}).get("command") if c.get("type") == "tool_use" and c.get("name") == "Bash" else None
                        if isinstance(cmd, str) and cmd.strip():
                            add(cmd)
                    elif c.get("type") in ("text", "tool_use"):
                        for t in texts(c.get("text") if c.get("type") == "text" else c.get("input")):
                            for m in FENCE_RE.finditer(t):
                                add([m.group(1).lower(), m.group(2)])
    return out


# ── 판정(하위 프로세스 — 두 트리의 같은 이름 모듈이 섞이지 않게) ────────────────────

def _load(path: pathlib.Path, name: str):
    import importlib.util
    sys.path.insert(0, str(path.parent))
    spec = importlib.util.spec_from_file_location(name, str(path))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _features_bash(st, cmd) -> list:
    if st is None:
        return []
    toks = st.lex(cmd)
    if st.is_unknown(toks):
        return ["unknown:" + re.sub(r"[^a-z0-9-]", "", str(getattr(toks, "why", "")).split(":")[0])[:40]]
    fs = set()
    for ws, rs, depth in st.simple_commands(toks):
        names = [os.path.basename(getattr(w, "text", "")) for w in ws]
        fs.update("cmd:" + n for n in names[:1] if n in VERBS)
        if any(INTERP.match(n) for n in names):
            if any(re.fullmatch(r"-[A-Za-z]*[ce][A-Za-z]*", getattr(w, "text", "")) for w in ws):
                fs.add("interp-dash-c")
            if any(getattr(r, "heredoc", None) for r in rs):
                fs.add("interp-heredoc")
        for r in rs:
            if getattr(r, "op", "") in (">", ">>", ">|", "&>", "&>>", "<>"):
                tg = r.target
                fs.add("quiet-redirect" + ("-nested" if depth else "") if getattr(tg, "text", "") in QUIET
                       else "redirect-var" if getattr(tg, "expands", False) else "redirect-nested" if depth else "redirect")
    return sorted(fs)


# 범주의 주된 원인 — 특징 조합이 아니라 하나로 줄인다(검토할 범주 수를 줄인다). 앞이 강한 쓰기 신호다
PRIMARY = ("unknown:", "interp-heredoc", "interp-dash-c", "redirect-var", "redirect-nested", "redirect",
           "cmd:cp", "cmd:mv", "cmd:rm", "cmd:touch", "cmd:tee", "cmd:sed", "cmd:mkdir", "cmd:ln", "cmd:chmod", "cmd:rsync",
           "cmd:tar", "cmd:unzip", "cmd:install", "cmd:patch", "cmd:truncate", "cmd:dd", "quiet-redirect-nested", "quiet-redirect",
           "cmd:", "lang:")


def primary(fs) -> str:
    for p in PRIMARY:
        hit = sorted(f for f in fs if f.startswith(p))
        if hit:
            return hit[0]
    return "-"


def worker(root: str, surface: str) -> int:
    """stdin 의 코퍼스(JSON 목록)를 `root` 트리의 판정기로 판정해 stdout 에 JSON 목록을 낸다."""
    items = json.load(sys.stdin)
    rel, tok_rel = SURFACES[surface][:2]
    r = pathlib.Path(root)
    try:
        mod = _load(r / rel, "judged_" + surface)
    except Exception as e:  # noqa: BLE001 — 판정기를 못 부르면 전 항목이 측정 실패다(통과 아님)
        print(json.dumps({"error": f"load {rel}: {type(e).__name__}"}))
        return 3
    st = sys.modules.get("shell_tokens") if (r / tok_rel).is_file() else None
    out = []
    for it in items:
        try:
            if surface == "bash":
                w, tg = mod.bash_write(it)
                gp = mod.gpt_review_invoked(it) if hasattr(mod, "gpt_review_invoked") else None
                out.append({"v": ("read" if not w else "known" if tg else "unknown") + ("|gpt" if gp else ""),
                            "f": _features_bash(st, it)})
            else:
                lang, code = it
                un = getattr(mod, "UNLEXED", None)
                got = mod.code_idents(f"```{lang}\n{code}```")   # 소비자가 실제로 부르는 입구 — 언어별 분기까지 같은 길을 탄다
                ids = sorted(got - ({un} if un else set()))
                out.append({"v": "unlexed" if un and un in got else "lexed",
                            "ids": hashlib.sha1("\n".join(ids).encode()).hexdigest()[:12],
                            "f": ["lang:" + (lang if lang in LANGS else "other" if lang else "none")]})
        except Exception as e:  # noqa: BLE001 — 한 항목의 판정 예외는 그 항목의 판정값이다(조용히 빼지 않는다)
            out.append({"v": "error:" + type(e).__name__, "f": []})
    print(json.dumps(out))
    return 0


def judge(root: str, surface: str, items: list) -> list:
    p = subprocess.run([sys.executable, "-I", os.path.abspath(__file__), "_worker", root, surface], input=json.dumps(items),
                       capture_output=True, text=True, timeout=3600)
    try:
        got = json.loads(p.stdout.strip().splitlines()[-1]) if p.stdout.strip() else None
    except ValueError:
        got = None
    if not isinstance(got, list) or len(got) != len(items):
        raise SystemExit(f"측정 실패 — {root} 판정기 exit={p.returncode} {(p.stdout + p.stderr).strip()[-300:]}")
    return got


# ── 대조 · 기록 ─────────────────────────────────────────────────────

def classes(items, old, new, surface):
    """(범주 → [항목 번호]) — 판정이 달라진 항목만. 범주 = 옛 판정→새 판정 + 새 판 특징(고정 어휘)."""
    out = collections.defaultdict(list)
    for k, (a, b) in enumerate(zip(old, new)):
        changed = a["v"] != b["v"] or (surface == "fence" and a.get("ids") != b.get("ids"))
        if changed:
            mark = "" if a["v"] != b["v"] else " ids-changed"
            out[f"{a['v']}->{b['v']}{mark} | {primary(b.get('f') or [])}"].append(k)
    return out


def header(surface, old_root, new_root, items):
    shas = lambda root: ",".join(f"{rel}:{blob_sha(pathlib.Path(root) / rel) if (pathlib.Path(root) / rel).is_file() else 'absent'}"
                                 for rel in SURFACES[surface])
    csha = hashlib.sha1(json.dumps(items, ensure_ascii=False).encode()).hexdigest()[:12]
    return f"# judge_corpus_diff surface={surface} new={shas(new_root)} old={shas(old_root)} corpus={len(items)} corpus_sha={csha}"


def load_dispositions(path):
    m = {}
    if path:
        for ln in pathlib.Path(path).read_text(encoding="utf-8").splitlines():
            parts = ln.split("\t")
            if len(parts) == 3 and not ln.startswith("#"):
                m[parts[0]] = (parts[1], parts[2])
    return m


def cmd_run(a) -> int:
    items = corpus(a.transcripts, a.surface, a.last)
    if not items:
        print("측정 실패 — 코퍼스 0건(transcript 폴더 · --last 확인)")
        return 3
    old, new = judge(a.old_root, a.surface, items), judge(a.new_root, a.surface, items)
    cl = classes(items, old, new, a.surface)
    tot = lambda vs: collections.Counter(v["v"] for v in vs)
    print(f"surface={a.surface} corpus={len(items)} changed={sum(len(v) for v in cl.values())}")
    print("old", dict(tot(old)))
    print("new", dict(tot(new)))
    for key, ks in sorted(cl.items(), key=lambda kv: -len(kv[1])):
        print(f"{len(ks):6}  {key}")
        for k in ks[:a.examples]:
            x = items[k] if a.surface == "bash" else items[k][1]
            print("        e.g. " + x.replace("\n", "⏎")[:160])
    if a.out:
        disp = load_dispositions(a.dispositions)
        rows = [header(a.surface, a.old_root, a.new_root, items), "class\tcount\tdisposition\tnote"]
        rows += [f"{key}\t{len(ks)}\t{disp.get(key, ('', ''))[0]}\t{disp.get(key, ('', ''))[1]}"
                 for key, ks in sorted(cl.items(), key=lambda kv: (-len(kv[1]), kv[0]))]
        pathlib.Path(a.out).write_text("\n".join(rows) + "\n", encoding="utf-8")
        miss = [r for r in rows[2:] if not r.split("\t")[2]]
        print(f"--out {a.out} — 범주 {len(rows) - 2} · 처분 빈칸 {len(miss)}")
    return 0


def check_reviewed(path, root) -> list:
    """거부 사유 목록 — 비면 통과. 머리의 new sha 가 지금 트리와 같고, 모든 행의 처분이 표 안 값이며 근거가 비지 않는다."""
    try:
        lines = pathlib.Path(path).read_text(encoding="utf-8").splitlines()
    except OSError as e:
        return [f"표를 읽지 못했다: {type(e).__name__}"]
    m = re.match(r"^# judge_corpus_diff surface=(\w+) new=(\S+) old=\S+ corpus=(\d+) corpus_sha=\w+$", lines[0] if lines else "")
    if not m or len(lines) < 2 or lines[1] != "class\tcount\tdisposition\tnote":
        return ["머리 두 줄이 judge_corpus_diff --out 형식이 아니다"]
    probs = []
    if m.group(1) not in SURFACES or int(m.group(3)) == 0:
        probs.append("판정면 · 코퍼스 수가 잘못됐다")
    gone = set(SURFACES.get(m.group(1), ())) - {ent.rpartition(":")[0] for ent in m.group(2).split(",")}
    if gone:
        probs.append(f"{' · '.join(sorted(gone))} 의 sha 가 머리에 없다 — 이 파일이 판정에 들기 전의 표다")
    for ent in m.group(2).split(","):
        rel, _, sha = ent.rpartition(":")
        f = pathlib.Path(root) / rel
        if rel not in SURFACES.get(m.group(1), ()) or (blob_sha(f) if f.is_file() else "absent") != sha:
            probs.append(f"{rel} sha 가 지금 트리와 다르다 — 판정기가 바뀐 뒤 다시 대조하지 않았다")
    for ln in lines[2:]:
        p = ln.split("\t")
        if len(p) != 4 or p[2] not in DISPOSITIONS or not p[3].strip():
            probs.append(f"처분 · 근거 없음: {p[0][:80]}")
    return probs


# ── 판독기 대조(readers) ─────────────────────────────────────────────

def _launch(m, x):
    """진입점 판독은 파일마다 두 번 — 모든 줄이 한 hunk 인 변경과, hunk 없이 이름만 바뀐 변경."""
    path, lines = x[0], x[1].splitlines()
    return [m.launch_surface({path: lines}, {}, [{"path": path, "changed": True, "text": lines}]), m.launch_surface({}, {}, [], {path})]


def _refs(m, x):
    """표로 줄을 대는 판독 — 참조 문서와 그 표는 이 프로세스에서 한 번만 읽는다(부를 때마다 읽으면 17만 줄에 15초가 든다)."""
    if not hasattr(m, "_docs_once"):
        m._docs_once, table, parsed = {p.language: m.pack_doc(p) for p in m.lang_packs.packs()}, m.plugin_table, {}
        m.pack_doc = lambda p: m._docs_once[p.language]
        m.plugin_table = lambda d: parsed[id(d)] if id(d) in parsed else parsed.setdefault(id(d), table(d))
    return m.plugin_refs({"x.swift": [x]})


_FR, _ST, _SC = "scripts/fz_readers.py", "scripts/shell_tokens.py", "scripts/shell_comments.py"
_ES, _RS, _GD = "scripts/check_evidence_slots.py", "scripts/risk_scan.py", "mods/fz-guard/hooks/guard.py"
# (모듈, 함수, 입력 종류, 부르는 식 — None 이면 함수(입력)). 소비자가 부르는 것을 그 답 전체가 나오는 꼴로 올린다.
#   입력 종류: line = 문서 · 셸 · 파이썬의 줄과 파이썬 문자열 안의 줄 · text = 문서 전문 · shell = 셸 전문 · 문서의 셸 펜스와 줄 안 백틱 코드 · 파이썬 문자열 · file = (경로, 전문)
READERS = (
    *((_FR, f, "line", None) for f in ("field_value", "value_written", "md_cells", "read_state", "cost_excuse", "typed_text", "directive_free",
                                       "cost_complaint")),
    *((_FR, f, "text", None) for f in ("split_frontmatter", "frontmatter_close", "frontmatter_pairs", "frontmatter", "frontmatter_body",
                                       "folded_frontmatter", "outside_fences", "unfenced_lines")),
    (_FR, "fence_mask", "text", lambda m, x: m.fence_mask(x.split("\n"))),
    (_FR, "md_tables", "text", lambda m, x: m.md_tables(m.unfenced_lines(x))),
    (_FR, "squash_command", "shell", None),
    *((_ST, f, "shell", None) for f in ("lex", "words", "segments", "all_words", "write_sites")),
    (_ST, "simple_commands", "shell", lambda m, x: (lambda t: t if m.is_unknown(t) else list(m.simple_commands(t)))(m.lex(x))),
    (_ST, "commands", "shell", lambda m, x: m.commands(m.lex(x), shells=True)),
    (_ST, "defined_functions", "shell", lambda m, x: (lambda t: t if m.is_unknown(t) else m.defined_functions(t))(m.lex(x))),
    (_SC, "comments", "shell", None),
    (_ES, "impact_scan_rows", "text", None),
    (_ES, "table_rows", "text", None),
    (_RS, "plugin_table", "text", lambda m, x: m.plugin_table(x.split("\n"))),
    (_RS, "plugin_refs", "line", _refs),
    (_RS, "launch_surface", "file", _launch),
    *((_GD, f, "shell", None) for f in ("bash_write", "check_write_chain", "review_events")),
)
# 공용 판독기 세 파일의 공개 함수는 위 목록이나 여기에 있어야 한다 — 까닭 없이 빠진 판독기를 자체 시험이 잡는다
NOT_READERS = {
    _FR: {"value_blank": "이미 판독한 값을 받는다", "message_text": "메시지 블록을 받는다", "is_tool_result": "메시지 블록을 받는다",
          "human_prompt": "대화록 한 줄(dict)을 받는다", "answer_of": "답 맵을 받는다", "journal_order": "사건 목록을 받는다", "first_n": "출력 도우미다"},
    _ST: {"is_unknown": "판독한 값을 받는다", "nested": "토큰을 받는다", "in_quotes": "자리를 함께 받는다 — 그 구간은 lex 가 정한다",
          "js_template": "셸이 아니라 JS 원문과 자리를 받는다", "self_test": "시험이다"},
    _SC: {"self_test": "시험이다"},
}
READER_HEAD = ("id", "reader", "count", "old", "new", "places", "disposition", "note")


def _name(reader) -> str:
    return f"{reader[0]}:{reader[1]}"


def unlisted(rel: str, source: str) -> list:
    """`source`(rel 의 전문)의 공개 함수 가운데 READERS 에도 NOT_READERS 에도 없는 것."""
    known = {r[1] for r in READERS if r[0] == rel} | set(NOT_READERS.get(rel, ()))
    return [n.name for n in ast.parse(source).body if isinstance(n, ast.FunctionDef) and not n.name.startswith("_") and n.name not in known]


def _plain(x):
    """답을 JSON 으로 — 토큰(namedtuple)은 꼴 이름을 앞에 단 목록 · 집합은 정렬한다."""
    if isinstance(x, dict):
        return {str(k): _plain(v) for k, v in x.items()}
    if isinstance(x, tuple) and hasattr(x, "_fields"):
        return [type(x).__name__, *map(_plain, x)]
    if isinstance(x, (set, frozenset)):
        return sorted((_plain(v) for v in x), key=str)
    if isinstance(x, (list, tuple)):
        return [_plain(v) for v in x]
    return x if x is None or isinstance(x, (str, int, float, bool)) else repr(x)


def readers_worker(root: str, part: str, kind: str) -> int:
    """stdin = {inputs, only} — `part` 폴더의 판독기 가운데 `kind` 를 읽는 것을 `root` 트리의 것으로 부른다. only 가 없으면 답의 지문, 있으면 그 번호들의 답 전문."""
    job = json.load(sys.stdin)
    sys.path.insert(0, str(pathlib.Path(root) / part))
    out = {"gone": {}, "got": {}, "listed": []}

    def module(rel):
        return importlib.import_module(pathlib.Path(rel).stem)
    for i, (rel, fn, reads, call) in enumerate(READERS):
        if (os.path.dirname(rel), reads) != (part, kind) or job["only"] is not None and str(i) not in job["only"]:
            continue
        try:
            m = module(rel)
            f = getattr(m, fn)
        except Exception as e:   # noqa: BLE001 — 없거나 못 싣는 판독기는 그것이 답이다(조용히 빼지 않는다)
            out["gone"][i] = type(e).__name__
            continue
        xs, got = job["inputs"], []
        for k in range(len(xs)) if job["only"] is None else job["only"][str(i)]:
            try:
                a = json.dumps(_plain(f(xs[k]) if call is None else call(m, xs[k])), ensure_ascii=False, sort_keys=True)
            except Exception as e:   # noqa: BLE001 — 예외도 답이다
                a = f"예외 {type(e).__name__}"
            got.append(a if job["only"] is not None else hashlib.sha1(a.encode("utf-8", "replace")).hexdigest()[:16])
        out["got"][i] = got
    if (part, kind) == ("scripts", "line") and job["only"] is None:   # 그 트리의 목록 — 거기 실제로 있는 판독기만(이미 없어진 함수는 목록에서 빼도 된다)
        try:
            for r in module("judge_corpus_diff.py").READERS:
                if re.search(rf"^def {re.escape(r[1])}\(", (pathlib.Path(root) / r[0]).read_text(encoding="utf-8"), re.M):
                    out["listed"].append(_name(r))
        except Exception:   # noqa: BLE001 — 목록이 없던 판이다
            pass
    json.dump(out, sys.stdout, ensure_ascii=False)
    return 0


def _tracked(root) -> list:
    p = subprocess.run(["git", "-C", str(root), "ls-files", "-co", "--exclude-standard", "-z"], capture_output=True, check=True)
    return sorted({x for x in p.stdout.decode("utf-8", "surrogateescape").split("\0") if x})


def reader_inputs(root, rels) -> dict:
    """{종류: {입력: [자리]}} — file 의 입력은 [경로, 전문] 의 JSON 이다."""
    out = {k: collections.defaultdict(list) for k in ("line", "text", "shell", "file")}
    for rel in rels:
        try:
            t = (pathlib.Path(root) / rel).read_bytes().decode("utf-8")
        except (OSError, UnicodeDecodeError):   # 지운 파일 · 그림
            continue
        out["file"][json.dumps([rel, t], ensure_ascii=False)].append(rel)
        ext = os.path.splitext(rel)[1]
        if ext not in (".md", ".sh", ".py"):
            continue
        for n, ln in enumerate(t.split("\n"), 1):
            out["line"][ln].append(f"{rel}:{n}")
            for x in re.findall(r"`([^`]+)`", ln) if ext == ".md" else ():   # 부르는 꼴은 스킬 문서의 줄 안에 적힌 것이 많다(리뷰 시작 · 마감은 거기에만 있다)
                out["shell"][x].append(f"{rel}:{n}")
        if ext == ".md":
            out["text"][t].append(rel)
            for m in FENCE_RE.finditer(t):
                if m[1].lower() in ("bash", "sh", "zsh", "shell"):
                    out["shell"][m[2]].append(f"{rel}:{t.count(chr(10), 0, m.start()) + 1}")
        elif ext == ".sh":
            out["shell"][t].append(rel)
        else:
            try:
                nodes = list(ast.walk(ast.parse(t)))
            except (SyntaxError, ValueError):   # 일부러 깨뜨린 시험 입력 — 줄은 위에서 이미 담았다
                continue
            for n in nodes:
                if isinstance(n, ast.Constant) and isinstance(n.value, str) and n.value.strip():
                    out["shell"][n.value].append(f"{rel}:{n.lineno}")
                    for k, ln in enumerate(n.value.split("\n")):
                        out["line"][ln].append(f"{rel}:{n.lineno + k}")
    return out


def _narrow(a: str, b: str) -> tuple:
    """두 답에서 달라진 부분만 — 목록은 한쪽에만 있는 원소, dict 는 값이 다른 칸. 나눌 수 없으면 전문이다."""
    try:
        x, y = json.loads(a), json.loads(b)
    except ValueError:
        return a, b
    dump = lambda v: json.dumps(v, ensure_ascii=False, sort_keys=True)   # noqa: E731
    if isinstance(x, list) and isinstance(y, list):
        cx, cy = collections.Counter(map(dump, x)), collections.Counter(map(dump, y))
        if cx != cy:
            return tuple("[" + ", ".join(sorted((p - q).elements())) + "]" for p, q in ((cx, cy), (cy, cx)))
    if isinstance(x, dict) and isinstance(y, dict):
        ks = [k for k in sorted(set(x) | set(y)) if (k in x, x.get(k)) != (k in y, y.get(k))]
        return tuple(dump({k: d[k] for k in ks if k in d}) for d in (x, y))
    return a, b


def compare_readers(repo, base: str, rels=None) -> tuple:
    """(행 목록, 목록에서 빠진 판독기, 입력 수) — 행 = {id, reader, count, old, new, places}. rels 는 시험이 입력 파일을 줄일 때만 준다."""
    tar = subprocess.run(["git", "-C", str(repo), "archive", "--format=tar", base], capture_output=True)
    if tar.returncode:
        raise SystemExit(f"측정 실패 — 바탕 커밋을 펴지 못했다({base}): {tar.stderr.decode('utf-8', 'replace').strip()[-200:]}")
    with tempfile.TemporaryDirectory() as t:
        tarfile.open(fileobj=io.BytesIO(tar.stdout)).extractall(t)
        olds = sorted(str(p.relative_to(t)) for p in pathlib.Path(t).rglob("*") if p.is_file())
        new, old = reader_inputs(repo, rels or _tracked(repo)), reader_inputs(t, rels or olds)
        places = {k: {**{x: ["(옛) " + p for p in ps] for x, ps in old[k].items() if x not in new[k]}, **new[k]} for k in new}
        keys = {k: list(v) for k, v in places.items()}
        sent = {k: [json.loads(x) for x in v] if k == "file" else v for k, v in keys.items()}

        def ask(root, job, only=None):
            # 모듈을 싣는 것이 `__pycache__` 를 남기지 않게 -B · 두 트리의 같은 이름 모듈이 섞이지 않게 트리와 폴더마다 새 프로세스다
            p = subprocess.run([sys.executable, "-I", "-B", os.path.abspath(__file__), "_readers", str(root), *job], capture_output=True, text=True,
                               input=json.dumps({"inputs": sent[job[1]], "only": only}), timeout=900)
            try:
                return json.loads(p.stdout)
            except ValueError:
                raise SystemExit(f"측정 실패 — {' '.join(job)} 판독기 exit={p.returncode} {p.stderr.strip()[-300:]}")

        def both(job):
            with ThreadPoolExecutor(2) as ex:
                a, b = ex.map(lambda r: ask(r, job), (t, repo))
                want = {i: [k for k, (x, y) in enumerate(zip(a["got"][i], b["got"][i])) if x != y] for i in a["got"] if i in b["got"]}
                want = {i: ks for i, ks in want.items() if ks}
                fa, fb = ex.map(lambda r: ask(r, job, want)["got"] if want else {}, (t, repo))
            return a, b, want, fa, fb
        jobs = sorted({(os.path.dirname(r[0]), r[2]) for r in READERS})
        with ThreadPoolExecutor(len(jobs)) as ex:
            done = list(ex.map(both, jobs))
    groups = collections.defaultdict(list)
    for a, b, want, fa, fb in done:
        for i in {*a["gone"], *b["gone"]}:   # 한 트리에만 있는 판독기 — 입력마다가 아니라 한 행이다
            x, y = (f"부르지 못함({g['gone'][i]})" if i in g["gone"] else "있음" for g in (a, b))
            if x != "있음" and y != "있음":
                raise SystemExit(f"측정 실패 — 목록의 {_name(READERS[int(i)])} 를 두 트리 모두에서 부르지 못했다")
            groups[_name(READERS[int(i)]), x, y].append(("", ["모든 입력"]))
        for i, ks in want.items():
            kind = READERS[int(i)][2]
            for k, x, y in zip(ks, fa[i], fb[i]):
                # 행은 좁힌 답으로 묶고 id 에는 전문을 넣는다 — 좁힌 답은 차례를 잃어 다른 답이 앞 처분을 물려받는다
                groups[(_name(READERS[int(i)]), *_narrow(x, y))].append(("\0".join((keys[kind][k], x, y)), places[kind][keys[kind][k]]))
    rows = []
    for (name, x, y), hits in sorted(groups.items()):
        mark = [name, x, y, sorted(hashlib.sha1(k.encode("utf-8", "replace")).hexdigest() for k, _ in hits)]
        rows.append({"id": hashlib.sha1(json.dumps(mark, ensure_ascii=False).encode("utf-8", "replace")).hexdigest()[:12], "reader": name, "count": len(hits),
                     "old": x, "new": y, "places": ", ".join(p for _, ps in hits for p in ps)})
    listed = next(a["listed"] for a, _, _, _, _ in done if a["listed"]) if any(a["listed"] for a, *_ in done) else []
    return rows, sorted(set(listed) - {_name(r) for r in READERS}), {k: len(v) for k, v in keys.items()}


def _cell(x) -> str:   # 답은 JSON 글이라 탭과 줄바꿈이 이미 `\\t` · `\\n` 이다
    s = str(x)
    return s if len(s) <= 400 else f"{s[:400]} …({len(s) - 400}자 더)"


def table_dispositions(path) -> dict:
    """{행 id: (처분, 근거)} — 표가 없으면 빈 dict."""
    try:
        lines = pathlib.Path(path).read_text(encoding="utf-8").splitlines()
    except OSError:
        return {}
    return {c[0]: (c[6].strip(), c[7].strip()) for c in (ln.split("\t") for ln in lines[1:]) if len(c) == len(READER_HEAD)}


def cmd_readers(a, rels=None) -> int:
    top = subprocess.run(["git", "-C", a.repo, "rev-parse", "--show-toplevel"], capture_output=True, text=True)
    if top.returncode:
        print(f"측정 실패 — git 저장소가 아니다: {a.repo}")
        return 2
    try:
        rows, dropped, n = compare_readers(top.stdout.strip(), a.base, rels)
    except SystemExit as e:
        print(e)
        return 2
    had = table_dispositions(a.table)
    probs = [f"목록에서 빠진 판독기 {x} — 바탕의 목록에 있고 바탕 트리에 그 함수가 있다" for x in dropped]
    for r in rows:
        disp, note = had.get(r["id"], ("", ""))
        r["disposition"], r["note"] = disp, note
        if disp not in DISPOSITIONS or not note:
            probs.append(f"처분 · 근거가 {'빈' if r['id'] in had else '표에 없는(`--check` 없이 다시 만든다)'} 행 {r['id']} {r['reader']} {r['count']}건")
    print(f"판독기 {len(READERS)}개 · 입력 줄 {n['line']} · 문서 {n['text']} · 셸 {n['shell']} · 파일 {n['file']} · 답이 달라진 행 {len(rows)}개")
    if a.check:
        for p in probs:
            print("REJECT " + p)
        return 1 if probs else 0
    pathlib.Path(a.table).parent.mkdir(parents=True, exist_ok=True)
    pathlib.Path(a.table).write_text("\n".join(["\t".join(READER_HEAD)] + ["\t".join(_cell(r[c]) if c != "places" else r[c] for c in READER_HEAD) for r in rows])
                                     + "\n", encoding="utf-8")
    print(f"--table {a.table} — 처분이 빈 행 {sum(1 for r in rows if r['disposition'] not in DISPOSITIONS or not r['note'])}개")
    for x in dropped:
        print("WARN 목록에서 빠진 판독기 " + x)
    return 0


# ── self-test ──────────────────────────────────────────────────────

def readers_self_test(case) -> None:
    """이 저장소를 베낀 임시 저장소에서 판독기를 하나씩 좁혀 본다 — 원본 트리는 읽기만 한다."""
    here = pathlib.Path(__file__).resolve().parents[1]
    env = {**{k: v for k, v in os.environ.items() if not k.startswith("GIT_")}, "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}
    for rel in NOT_READERS:
        src = (here / rel).read_text(encoding="utf-8")
        case(f"f1426-public-readers-listed — {rel}", unlisted(rel, src) == [] and unlisted(rel, src + "\n\ndef read_more(text):\n    return text\n") == ["read_more"],
             unlisted(rel, src))
    with tempfile.TemporaryDirectory() as t:
        c, tsv = pathlib.Path(t) / "repo", pathlib.Path(t) / "t.tsv"
        git = lambda *a: subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", "-C", str(c), *a], check=True, capture_output=True, env=env)   # noqa: E731
        for rel in _tracked(here):
            if (here / rel).is_file():
                (c / rel).parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(here / rel, c / rel)
        states = [f"상태 {n}: seq 안 씀 — 대체: 까닭 {n}\n" for n in "가나다라"]
        (c / "few.md").write_text("# 적은 입력\n" + "".join(states[:3]), encoding="utf-8")
        (c / "few.py").write_text(f"NOTE = {states[0]!r}\n", encoding="utf-8")   # 소스 줄과 그 문자열의 값은 다른 입력이다 — 줄 머리를 보는 판독기는 값만 읽는다
        git("init", "-q")
        git("add", "-A")
        git("commit", "-qm", "base")
        few = ["few.md"]

        def go(edits=None, rels=few, check=False, table=tsv):
            """파일마다 (글 → 글)을 얹고 한 번 견준 뒤 되돌린다 — (rc, 출력, 표의 행)."""
            kept = {rel: (c / rel).read_text(encoding="utf-8") for rel in edits or {}}
            for rel, fn in (edits or {}).items():
                (c / rel).write_text(fn(kept[rel]), encoding="utf-8")
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                rc = cmd_readers(argparse.Namespace(repo=str(c), base="HEAD", table=str(table), check=check), rels)
            for rel, txt in kept.items():
                (c / rel).write_text(txt, encoding="utf-8")
            lines = table.read_text(encoding="utf-8").splitlines() if table.exists() else []
            return rc, out.getvalue(), [dict(zip(READER_HEAD, ln.split("\t"))) for ln in lines[1:]]

        def wrap(name, body):
            return lambda s: s.replace('\nif __name__ == "__main__":', f"\n_whole_{name} = {name}\n\n\n{body}\n\n\nif __name__ == \"__main__\":") \
                if '\nif __name__ == "__main__":' in s else s + f"\n\n_whole_{name} = {name}\n\n\n{body}\n"
        lose = {_FR: wrap("read_state", "def read_state(line):\n    return None if '안 씀 — 대체' in str(line) else _whole_read_state(line)")}
        fill = lambda: tsv.write_text("\n".join(ln if k == 0 else "\t".join(ln.split("\t")[:6] + ["intended", "일부러 좁혔다"])   # noqa: E731
                                                for k, ln in enumerate(tsv.read_text(encoding="utf-8").splitlines())) + "\n", encoding="utf-8")

        rc, out, rows = go(rels=None)
        case("f1426-same-tree-empty", (rc, rows) == (0, []) and go(check=True, table=tsv.with_name("none.tsv"))[0] == 0, out)
        having = lambda word: [r for r in _tracked(c) if r.endswith((".md", ".py", ".sh")) and word in (c / r).read_text(encoding="utf-8")]   # noqa: E731 — 그 꼴이 있는 저장소 파일
        rc, out, rows = go(lose, rels=having("안 씀 — 대체"))
        hit = [r for r in rows if r["reader"].endswith(":read_state")]
        case("f1426-lost-form-listed — 저장소의 시험 문자열에만 있는 꼴", rc == 0 and hit and len(hit) == len(rows) and any(".py:" in r["places"] for r in hit), (out, rows))

        rows = go(lose, rels=["few.py"])[2]
        case("f1426-python-string-is-an-input", [(r["count"], r["places"]) for r in rows] == [("2", "few.py:1, few.py:1")], rows)

        rc, _, rows = go(lose)
        r3 = rows[0] if len(rows) == 1 else {}
        case("f1426-undisposed-fails", r3.get("count") == "3" and go(lose, check=True)[0] == 1, rows)
        case("f1426-missing-table-fails", go(lose, check=True, table=tsv.with_name("none.tsv"))[0] == 1)
        fill()
        case("f1426-disposition-carried", go(lose, check=True)[0] == 0 and [(r["id"], r["disposition"]) for r in go(lose)[2]] == [(r3.get("id"), "intended")])
        more = {**lose, "few.md": lambda s: s + states[3]}
        again = go(more, check=True)[0]
        grown = go(more)[2]
        case("f1426-new-input-reopens-row", again == 1 and len(grown) == 1 and grown[0]["count"] == "4" and not grown[0]["disposition"]
             and grown[0]["places"] == ", ".join(f"few.md:{n}" for n in (2, 3, 4, 5)), grown)
        gone = go({**lose, "few.md": lambda s: "# 비었다\n"})[2]
        case("f1426-input-of-the-old-tree-counts", [(r["count"], r["places"].startswith("(옛) few.md:2")) for r in gone] == [("3", True)], gone)
        case("f1426-only-the-difference-is-written", _narrow('[1, 2, 2]', '[2, 3]') == ("[1, 2]", "[3]") and _narrow('{"a": 1, "b": 2}', '{"a": 1}') == ('{"b": 2}', "{}")
             and _narrow("[1, 2]", "[2, 1]") == ("[1, 2]", "[2, 1]"), "좁히기")
        row = {"few.md": lambda s: "| 하나 | 둘 |\n"}   # 늘어난 원소는 같고 차례만 다른 두 답
        ends = [[r for r in go({**row, _FR: wrap("md_cells", f"def md_cells(line):\n    return {new}")})[2] if r["reader"].endswith(":md_cells")]
                for new in ("[*_whole_md_cells(line), 'x']", "['x', *_whole_md_cells(line)]")]
        case("f1426-order-is-another-answer", [len(r) for r in ends] == [1, 1] and ends[0][0]["new"] == ends[1][0]["new"] and ends[0][0]["id"] != ends[1][0]["id"], ends)
        rows = go({_FR: wrap("read_state", "def read_state(line):\n    raise ValueError('죽는다')")})[2]
        case("f1426-crash-is-an-answer", rows and all(r["new"] == "예외 ValueError" for r in rows if r["reader"].endswith(":read_state")), rows)
        for kind in ("start", "close"):
            rows = go({_GD: wrap("review_events", f"def review_events(cmd):\n    return [e for e in _whole_review_events(cmd) if e[0] != '{kind}']")}, rels=having("--skill fz-review" if kind == "start" else "stage_close.py review"))[2]
            case(f"f1426-lost-event-listed — {kind}", rows and {r["reader"] for r in rows} == {_GD + ":review_events"} and all(f'"{kind}"' in r["old"] for r in rows), rows)
        inline = {"few.md": lambda s: "시작은 `python3 scripts/run_metrics.py start --skill fz-review --work-dir W` 다\n"}   # 셸 판독기가 문서의 줄 안 코드도 받는가
        rows = go({**inline, _GD: wrap("review_events", "def review_events(cmd):\n    return []")})[2]
        case("f1426-inline-code-is-an-input", [r["places"] for r in rows] == ["few.md:1"], rows)
        entry = ["app/__main__.py"]   # 저장소의 진입점 파일은 모두 시험 폴더에 있고, 시험 폴더는 세지 않는다
        (c / "app").mkdir()
        (c / entry[0]).write_text("print(1)\n", encoding="utf-8")
        rows = go({_RS: wrap("launch_surface", "def launch_surface(a, b, c, renamed=()):\n    return _whole_launch_surface(a, b, c)")}, rels=entry)[2]
        case("f1426-rename-answer-listed", len(rows) == 1 and "path:" + entry[0] in rows[0]["old"], rows)

        tool = c / "scripts/judge_corpus_diff.py"   # 바탕의 목록에 하나가 더 있던 꼴 = 지금 목록에서 그것이 빠진 꼴
        tool.write_text(tool.read_text(encoding="utf-8").replace("READERS = (\n", f'READERS = (\n    ("{_FR}", "first_n", "line", None),\n', 1), encoding="utf-8")
        git("commit", "-qam", "more")
        rc, out, _ = go(check=True)
        case("f1426-dropped-reader-fails", rc == 1 and _FR + ":first_n" in out, out)
        rc = go(check=True, table=tsv)[0], *(cmd_readers(argparse.Namespace(repo=str(r), base=b, table=str(tsv), check=True), few) for r, b in ((c, "없는커밋"), (t, "HEAD")))
        case("f1426-this-release-readers-listed", {"comments", "check_write_chain", "review_events", "plugin_refs", "launch_surface"} <= {r[1] for r in READERS} and rc == (1, 2, 2), rc)
        case("f1426-compared-tree-untouched", not list(c.rglob("__pycache__")))


def self_test() -> int:
    res = []

    def case(name, ok, got=""):
        res.append(bool(ok))
        print(f"PASS {name}" if ok else f"FAIL {name} — {got}")

    readers_self_test(case)
    with tempfile.TemporaryDirectory() as t:
        t = pathlib.Path(t)
        for side, body in (("old", "def bash_write(c):\n    return ('>' in c, [])\n"
                                   "def gpt_review_invoked(c):\n    return False\n"),
                           ("new", "def bash_write(c):\n    return ('rm ' in c or ('>' in c and '/dev/null' not in c), ['x'] if 'rm ' in c else [])\n"
                                   "def gpt_review_invoked(c):\n    return 'review' in c\n")):
            g = t / side / "mods/fz-guard/hooks/guard.py"
            g.parent.mkdir(parents=True)
            g.write_text(body, encoding="utf-8")
        tr = t / "tr"
        tr.mkdir()
        cmds = ["ls a", "secretproj-tool > /dev/null", "rm secretproj.txt", "gpt review", "cat x > y"]
        with (tr / "s.jsonl").open("w", encoding="utf-8") as fh:
            for c in cmds + ["ls a"]:
                fh.write(json.dumps({"message": {"content": [{"type": "tool_use", "name": "Bash", "input": {"command": c}}]}}) + "\n")
        items = corpus(str(tr), "bash", 5)
        old, new = judge(str(t / "old"), "bash", items), judge(str(t / "new"), "bash", items)
        cl = classes(items, old, new, "bash")
        got = {k: len(v) for k, v in cl.items()}
        case("r3-corpus-diff-both-directions — 쓰기→읽기 · 읽기→쓰기 · GPT 판정 변화를 모두 범주로 센다(중복 명령은 한 번)",
             len(items) == 5 and got == {"unknown->read | -": 1, "read->known | -": 1, "read->read|gpt | -": 1}, got)
        out, dsp = t / "o.tsv", t / "d.tsv"
        ns = argparse.Namespace(transcripts=str(tr), surface="bash", last=5, old_root=str(t / "old"), new_root=str(t / "new"),
                                examples=0, out=str(out), dispositions=None)
        cmd_run(ns)
        text = out.read_text(encoding="utf-8")
        case("r3-corpus-diff-out-has-no-raw-text — --out 표에 명령 원문(코퍼스 고유 낱말)이 없다",
             "secretproj" not in text and "class\tcount\tdisposition\tnote" in text, text[:200])
        empty = check_reviewed(out, t / "new")
        dsp.write_text("".join(f"{k}\tintended\t확인함\n" for k in got), encoding="utf-8")
        ns.dispositions = str(dsp)
        cmd_run(ns)
        filled = check_reviewed(out, t / "new")
        reads = t / "new/mods/fz-guard/hooks/command_reads.py"   # 읽기 표만 바뀌어도 판정기가 바뀐 것이다
        reads.write_text("READ = {}\n", encoding="utf-8")
        table = check_reviewed(out, t / "new")
        reads.unlink()
        whole = out.read_text(encoding="utf-8")   # 읽기 표가 판정에 들기 전의 표 — 머리에 그 파일이 없다
        out.write_text(re.sub(r",mods/fz-guard/hooks/command_reads\.py:\w+(?= old=)", "", whole), encoding="utf-8")
        older = out.read_text(encoding="utf-8") != whole and check_reviewed(out, t / "new")
        out.write_text(whole, encoding="utf-8")
        (t / "new/mods/fz-guard/hooks/guard.py").write_text("def bash_write(c):\n    return (False, [])\n", encoding="utf-8")
        stale = check_reviewed(out, t / "new")
        case("r3-corpus-diff-reviewed-binds-sha — 처분 빈칸은 거부 · 채우면 통과 · 판정기가 바뀌면(sha) 거부",
             bool(empty) and filled == [] and any("sha" in p for p in stale) and any("sha" in p for p in table)
             and bool(older) and any("command_reads.py" in p for p in older), (empty, filled, stale, table, older))
    print(f"self-test {sum(res)}/{len(res)} passed (judge_corpus_diff)")
    return 0 if all(res) else 1


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if argv[:1] == ["_worker"]:
        return worker(argv[1], argv[2])
    if argv[:1] == ["_readers"]:
        return readers_worker(*argv[1:4])
    if argv[:1] == ["--self-test"]:
        return self_test()
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("--old-root", required=True)
    r.add_argument("--new-root", required=True)
    r.add_argument("--transcripts", required=True)
    r.add_argument("--surface", choices=sorted(SURFACES), default="bash")
    r.add_argument("--last", type=int, default=40)
    r.add_argument("--examples", type=int, default=0)
    r.add_argument("--out")
    r.add_argument("--dispositions")
    c = sub.add_parser("check-reviewed")
    c.add_argument("table")
    c.add_argument("--root", required=True)
    d = sub.add_parser("readers")
    d.add_argument("--base", required=True, help="견줄 앞 판 커밋")
    d.add_argument("--table", required=True, help="읽고 쓸 표(TSV)")
    d.add_argument("--check", action="store_true", help="표를 쓰지 않고 다시 견줘 처분이 다 있는지 본다")
    d.add_argument("--repo", default=str(pathlib.Path(__file__).resolve().parents[1]), help="판독기를 견줄 저장소(기본 = 이 파일이 든 저장소)")
    a = ap.parse_args(argv)
    if a.cmd == "run":
        return cmd_run(a)
    if a.cmd == "readers":
        return cmd_readers(a)
    probs = check_reviewed(a.table, a.root)
    for p in probs:
        print("REJECT " + p)
    if not probs:
        print("OK 실사용 대조 표 — sha 일치 · 모든 범주 처분됨")
    return 1 if probs else 0


if __name__ == "__main__":
    sys.exit(main())
