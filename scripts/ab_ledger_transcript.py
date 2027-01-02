# lint:no-root-anchor — 플러그인 루트를 참조하지 않는다. 형제 모듈 import 와 계측기 해시에 이 파일의 디렉토리만 쓴다.
# diff-parse: not-a-diff — `startswith("-")` 는 셸 명령 토큰의 플래그 판별이다(sed -i · --out-dir · --out= · 스크립트 argv).
#   `startswith("--------")` 는 GPT 스트림 로그 배너의 구분선이다. diff 줄 접두를 판정하는 곳은 없다.
# fz-readers: waived shell=2 — 대화 기록의 Bash 명령에서 파이썬 heredoc 이 쓰는 파일을 고른다. 호출과 낱말은 shell_tokens 가 읽는다
"""ab_ledger_transcript.py — A/B 원장 계측기의 한 부분: Lead transcript 해석 — 끝점(최종 산출물 기록 이벤트) · GPT 호출 · Workflow 반환.

진입점 · 설계 · 측정 규약은 ab_ledger.py 머리말에 있다(이 파일은 그 실행 코드를 나눠 담는다).
"""
from __future__ import annotations

import collections
import hashlib
import itertools
import json
import os
import pathlib
import re
import shlex

import fz_readers             # noqa: E402 — 형제 모듈(사람 프롬프트 · 도구 결과 판별의 한 곳 — 계측기 지문에 든다)
import fz_telemetry_report as ftr   # noqa: E402 — 형제 모듈(단가 · 캐시 쓰기 분할 · advisor 집계의 정본 — 계측기 지문에 든다)
import fz_wf_metrics as wfm   # noqa: E402 — 형제 모듈(Workflow 폴더 집계)
try:
    import shell_tokens          # 공용 셸 토크나이저 — 명령 자리 판정(런처 · Phase 2 호출). 계측기 지문에 든다(INSTRUMENTS)
except ImportError:              # ⛔ 정규식으로 돌아가지 않는다 — 런처 · Phase 2 는 미측정이 된다
    shell_tokens = None
from ab_ledger_base import (iso, iter_jsonl, norm_model, read_json, secs, sha_text)


# ── Lead transcript ─────────────────────────────────────────────────────
BASE_DIR_RE = re.compile(r"Base directory for this skill: ([^\s\"\\]+)")
NOTIF_RE = re.compile(r"<task-notification>(.*?)</task-notification>", re.S)
INLINE_PY_RE = re.compile(r"\bpython3?\s+(?:-\s*<<|-c\s)")
REDIRECT_RE = re.compile(r"(?:(?<![<>0-9&])>>?|\btee(?:\s+-a)?)\s*(['\"]?)([^\s'\";|&<>()]+)\1")
HEREDOC_RE = re.compile(r"<<-?\s*(['\"]?)([A-Za-z_][A-Za-z0-9_]*)\1")
# GPT 를 부르는 글자 — 실행인지(명령 자리)는 공용 토크나이저가 정한다(_shell_calls). 독립 kind(independent-* · peer-independent-*)는 런처라 LAUNCHER_RE 가 센다(R-G1 S5 · XE-19)
GPT_CALL_RE = re.compile(r"gpt-exec\.sh\s+(?:review|exec|resume)\b|gpt-call\.sh\s+(?!(?:peer-)?independent-)[a-z][a-z0-9-]*")
# Bash 가 산출물을 **썼다**는 근거 — 경로 문자열만 있는 읽기(cat·grep)는 끝점 후보가 아니다
WRITE_HINT_RE = re.compile(r"write_text|write_bytes|open\([^)]*['\"][wax]\+?['\"]|json\.dump\(|shutil\.copy")
# ⛔ 원본 인자에 셸 연산자를 넣지 않는다 — `\S+` 는 `&&` 도 단어로 읽어 다음 명령까지 삼켰다(실측: plan B1
#    `… gen_plan.py 3 && cp A plan-final.md && R=…; … head -1` 에서 대상이 `-1` 로 잡혀 완주 run 이 미완주가 됐다)
CPMV_RE = re.compile(r"(?:^|[;&|]\s*)(?:cp|mv|install)\s+(?:-\S+\s+)*(?:[^\s;&|]+\s+)+(['\"]?)([^\s'\";|&]+)\1\s*(?:$|[;&|])", re.M)
WRITE_TOOLS = ("Write", "Edit", "MultiEdit", "NotebookEdit")


def _tag(body, tag):
    m = re.search(rf"<{tag}>(.*?)</{tag}>", body, re.S)
    return m.group(1).strip() if m else None


def _strings(ev):
    """사람 발화·완료 알림이 실릴 수 있는 문자열 칸 — user 메시지 · 큐 적재 · queued_command 첨부."""
    out = []
    if isinstance(ev.get("content"), str):
        out.append(ev["content"])
    msg = ev.get("message")
    if isinstance(msg, dict):
        c = msg.get("content")
        if isinstance(c, str):
            out.append(c)
        elif isinstance(c, list):
            out += [b["text"] for b in c if isinstance(b, dict) and isinstance(b.get("text"), str)]
    a = ev.get("attachment")
    if isinstance(a, dict):
        out += [a[k] for k in ("prompt", "content") if isinstance(a.get(k), str)]
    return out


def _shell_part(cmd: str) -> str:
    """heredoc 본문을 뺀 셸 줄 — 본문(파이썬 f-string 의 `>` 등)을 리다이렉트로 읽지 않는다."""
    out, delim = [], None
    for line in cmd.split("\n"):
        if delim is not None:
            if line.strip() == delim:
                delim = None
            continue
        out.append(line)
        m = HEREDOC_RE.search(line)
        if m:
            delim = m.group(2)
    return "\n".join(out)


def _redirect_targets(cmd: str):
    """셸 부분의 쓰기 대상 — 경로처럼 생긴 것(`/` 또는 `.` 포함)만."""
    return [t for t in (m.group(2) for m in REDIRECT_RE.finditer(_shell_part(cmd)))
            if t != "/dev/null" and ("/" in t or "." in t) and re.fullmatch(r"[\w@%+=:,./~$-]+", t)]


def _resolved_output(of, tasks_dirs):
    """하네스 산출 경로 — `/tmp` 원본이 지워졌으면 러너가 run 직후 복사해 둔 폴더에서 같은 이름을 찾는다."""
    if of and not os.path.isfile(of):
        for d in tasks_dirs:
            c = os.path.join(d, os.path.basename(of))
            if os.path.isfile(c):
                return c
    return of


def _load_return(nt, tasks_dirs=()):
    """Workflow 반환 → (반환 dict, 하네스 래퍼 dict, 출처). 알림 `<result>` 는 8,000자에서 잘린다(실측) —
    잘렸으면 `<output-file>`(하네스 래퍼 JSON: agentCount·result·totalTokens …)을 읽는다."""
    note = None
    r = nt.get("result")
    if r and "... (truncated" not in r:
        try:
            v = json.loads(r)
            note = v if isinstance(v, dict) else None
        except ValueError:
            note = None
    of = _resolved_output(nt.get("output_file"), tasks_dirs)
    wrap = None
    if of and os.path.isfile(of):
        try:
            w = read_json(of)
            wrap = w if isinstance(w, dict) else None
        except (OSError, ValueError):
            wrap = None
    # ⛔ 알림 결과가 짧아 온전해도 하네스 래퍼(agentCount)가 있으면 반드시 함께 읽는다 — 두 계수를 대조해야 한다
    res = (wrap or {}).get("result")
    if isinstance(res, str):
        try:
            res = json.loads(res)
        except ValueError:
            res = None
    if note is not None:
        if isinstance(res, dict) and any(res.get(k) != note.get(k) for k in RETURN_KEYS):
            note = dict(note, _conflict=True)   # ⛔ 두 원천의 반환이 다르면 어느 쪽도 믿지 않는다(build_row 가 미완주 처리)
        return note, wrap, "notification" + ("+output-file" if wrap else "")
    if wrap is not None:
        return (res if isinstance(res, dict) else None), wrap, "output-file"
    return None, None, None


# 완료 판정에 쓰는 반환 칸 — 알림과 래퍼가 하나라도 다르면 둘 다 믿지 않는다(S14 r4 ISSUE-002)
RETURN_KEYS = ("metrics", "mode", "tier", "stage2Ran", "stage2Skipped", "mergeSkipped")


def _skip_ok(v) -> bool:
    """조건부 생략 표지(stage2Skipped · mergeSkipped)의 정본 형 — null · bool · {reason: 문자열}(review-live.js · plan-lean2.js)."""
    return v is None or isinstance(v, bool) or (isinstance(v, dict) and isinstance(v.get("reason"), str))


def _wrapper_ok(w) -> bool:
    """하네스 래퍼(tasks/*.output) = {agentCount: int, result: dict | JSON 문자열(dict), result.metrics: dict}."""
    if not isinstance(w, dict) or type(w.get("agentCount")) is not int:
        return False
    r = w.get("result")
    if isinstance(r, str):
        try:
            r = json.loads(r)
        except ValueError:
            return False
    return isinstance(r, dict) and isinstance(r.get("metrics"), dict)


def _writes_path(cmd, base):
    """쓰기 표현의 **대상**에 산출물 이름이 들어 있는가 — 같은 명령에 이름과 무관한 쓰기 동사가 따로 있는 것은 아니다.
    ponytail: 셸 변수·`for` 값·argv 로 넘긴 경로는 `_bash_writes` 가 펴서 본다. 그 밖의 형태(glob · `Path(sys.argv[1])` ·
    함수 인자)는 끝점이 없거나 mtime 교차 실패로 run 이 미완주가 된다(안전 쪽) — 새 형태가 나오면 실측 명령으로 더한다."""
    b = re.escape(base)
    pats = (rf"open\(\s*[^,)\n]*{b}[^,)\n]*,\s*['\"][wax]",
            rf"Path\([^)\n]*{b}[^)\n]*\)\s*\.\s*write_(?:text|bytes)\(",
            rf"{b}['\"]\s*\)\s*\.\s*write_(?:text|bytes)\(",
            rf"json\.dump\([^\n]*open\([^)\n]*{b}[^)\n]*['\"]w")
    if any(re.search(x, cmd) for x in pats):
        return True
    # 변수에 담은 산출물 경로가 **실제로 쓰기에 쓰일 때만** — `p='…/report.md'; open(p,'w')` (실측: review B1 끝점 +1433s 누락).
    #   ⛔ 다른 변수·다른 파일의 쓰기는 세지 않는다(ISSUE-011 계약 유지)
    return any(_var_written(cmd, v) for v in set(re.findall(rf"\b(\w+)\s*=\s*(?:Path\(\s*)?['\"][^'\"\n]*{b}['\"]", cmd)))


def _var_written(text, v):
    """변수 `v` 가 가리키는 파일을 **쓰는** 표현이 있는가 — `open(v,'w')` · `v.write_text(` · `Path(v).write_text(`."""
    e = re.escape(v)
    return bool(re.search(rf"open\(\s*{e}\s*,\s*['\"][wax]", text) or re.search(rf"\b{e}\s*\.\s*write_(?:text|bytes)\(", text)
                or re.search(rf"Path\(\s*{e}\s*\)\s*\.\s*write_(?:text|bytes)\(", text))


CD_RE = re.compile(r"(?:^|[;&|]\s*)cd\s+(['\"]?)([^\s'\";|&]+)\1", re.M)


def _cd_bases(cmd, cwd):
    """상대 경로를 풀 기준 — 이벤트 cwd 와, 명령 안에서 `cd X` 로 옮긴 곳(실측: `cd /repo && cat >> rel` 쓰기를 놓쳤다)."""
    out = [cwd] if cwd else []
    for m in CD_RE.finditer(_shell_part(cmd)):
        c = m.group(2)
        out.append(c if os.path.isabs(c) else os.path.join(cwd or "", c))
    return out


def _same_path(a, b):
    return bool(a and b) and os.path.realpath(a) == os.path.realpath(b)


ASSIGN_RE = re.compile(r"(?:^|[;&|(]\s*|\s)([A-Za-z_]\w*)=(\"[^\"\n]*\"|'[^'\n]*'|[^\s;&|'\"()]*)", re.M)
FOR_RE = re.compile(r"\bfor\s+([A-Za-z_]\w*)\s+in\s+([^;\n]+?)\s*;\s*do\b")
VAR_RE = re.compile(r"\$\{([A-Za-z_]\w*)\}|\$([A-Za-z_]\w*)")
PY_ARGV_RE = re.compile(r"\bpython3?\s+-\s+([^<\n;&|]*?)\s*<<-?\s*(['\"]?)([A-Za-z_]\w*)\2")
ARGV_BIND_RE = re.compile(r"(?:^|;)\s*(\w+(?:\s*,\s*\w+)*)\s*=\s*(sys\.argv\[\d+\](?:\s*,\s*sys\.argv\[\d+\])*)", re.M)


def _expand_vars(cmd):
    """원 명령 + 셸 변수를 같은 명령 안의 대입값으로 편 명령들 — `for V in a b; do` 는 값마다 한 벌.
    실측(F-331): `W=…; cat >> $W/plan/plan-final.md` · `for f in plan-final.md …; do python3 - "$W/plan/$f"` 를 놓쳤다.
    ⛔ 대입은 heredoc 밖에서만 읽는다(본문의 `p=sys.argv[1]` 은 셸 변수가 아니다) · 모르는 변수는 그대로 둔다."""
    sh = _shell_part(cmd)
    sub = lambda s, env: VAR_RE.sub(lambda m: env.get(m.group(1) or m.group(2), m.group(0)), s)
    env = {}
    for m in ASSIGN_RE.finditer(sh):
        v = m.group(2)
        env[m.group(1)] = v[1:-1] if v[:1] == "'" else sub(v.strip('"'), env)
    envs = [env]
    for m in FOR_RE.finditer(sh):
        try:
            words = shlex.split(sub(m.group(2), env))
        except ValueError:
            continue
        envs = [dict(e, **{m.group(1): w}) for e in envs for w in words][:64]   # ponytail: 루프 조합 64 벌 상한
    return [cmd] + [sub(cmd, e) for e in envs if e]


ARGV_DIRECT_RE = re.compile(r"open\(\s*sys\.argv\[(\d+)\]\s*,\s*['\"][wax]|Path\(\s*sys\.argv\[(\d+)\]\s*\)\s*\.\s*write_(?:text|bytes)\(")
PY_SCRIPT_RE = re.compile(r"(?:^|[;&|(]\s*|\s)python3?(?:\.\d+)?\s+(?:-[uBO]+\s+)*([^\s;&|<>'\"-][^\s;&|<>]*\.py)\s+([^\n;&|<>]*)", re.M)


def _argv_written(body):
    """본문이 **쓰는** argv 인덱스 — `x = sys.argv[N]` 뒤 open(x,'w') 류(튜플 풀기 포함) · 직접 `open(sys.argv[N],'w')`."""
    idx = set()
    for names, vals in ARGV_BIND_RE.findall(body):
        for v, n in zip(re.split(r"\s*,\s*", names), re.findall(r"\[(\d+)\]", vals)):
            if _var_written(body, v):
                idx.add(int(n))
    for m in ARGV_DIRECT_RE.finditer(body):
        idx.add(int(m.group(1) or m.group(2)))
    return idx


FSTR_WRITE_RE = re.compile(r"""open\(\s*f(['"])(.*?)\1\s*,\s*['"][wax]|Path\(\s*f(['"])(.*?)\3\s*\)\s*\.\s*write_(?:text|bytes)\(""")


def _fstring_argv_targets(body, args):
    """쓰기 호출의 f-string 경로를 argv 값으로 채운 경로들 — 자리가 **모두** `x = sys.argv[N]`(튜플 풀기 포함)에 묶인 이름일 때만.
    실측(R-D S36 run 1): `W, ver = sys.argv[1], sys.argv[2]` 뒤 `open(f'{W}/plan-{ver}.md', 'w')` 를 `render_plan.py $W final` 로 불렀다 —
    명령 · 본문 어디에도 산출물 이름 글자가 없어 끝점을 놓쳤다. ⛔ 자리 하나라도 argv 밖(다른 변수 · 식 · 형식 지정)이면 풀지 않는다."""
    bind = {}
    for names, vals in ARGV_BIND_RE.findall(body):
        for v, n in zip(re.split(r"\s*,\s*", names), re.findall(r"\[(\d+)\]", vals)):
            bind[v] = int(n)
    out = []
    for m in FSTR_WRITE_RE.finditer(body):
        tpl = m.group(2) if m.group(2) is not None else m.group(4)
        slots = re.findall(r"\{([^{}]*)\}", tpl)
        if not slots or any(s not in bind or not 1 <= bind[s] <= len(args) for s in slots):
            continue
        out.append(re.sub(r"\{(\w+)\}", lambda x: args[bind[x.group(1)] - 1], tpl))
    return out


def _mv_pairs(cmd, cwd):
    """`mv [-옵션] 원본 대상` 쌍 — 셸 변수 · for 값을 편 명령마다 본다. 피연산자가 정확히 둘이고 변수가 다 풀린 것만."""
    out = []
    for c in _expand_vars(cmd):
        bases = _cd_bases(c, cwd) or [""]
        for seg in _segments(_shell_part(c)):
            while seg and seg[0] in ("do", "then", "else", "{"):
                seg = seg[1:]
            if not seg or os.path.basename(seg[0]) != "mv":
                continue
            ops = [t for t in seg[1:] if not t.startswith("-")]
            if len(ops) == 2 and "$" not in "".join(ops):
                out.append(tuple(x if os.path.isabs(x) else os.path.join(bases[0], x) for x in ops))
    return list(dict.fromkeys(out))


def _follow_moves(path, t, moves):
    """시각 t 뒤(결과 시각 ≥ t)에 `path` 를 옮긴 mv 를 차례로 따라간 마지막 경로. moves = [(결과 시각, 원본, 대상)]."""
    for ts, s, d in sorted(moves):
        if ts >= t and _same_path(s, path):
            path, t = d, ts
    return path


def _heredoc_scripts(cmd, cwd):
    """Bash heredoc 으로 만든 `.py` 스크립트 → [(정규화 경로, 본문)] — `cat > X.py <<'D'` · `cat <<'D' > X.py` · `tee X.py <<D`.
    실측(R-C C2 plan-feature): `cat > /tmp/abt2001_fix_final2.py <<'EOF' … EOF` 를 같은 명령에서 바로 불렀고, 그 스크립트가
    재수집 전에 디스크에서 사라져 끝점을 놓쳤다(wall 3949→3765s · mtime Δ 184s). 대상 경로는 같은 명령의 대입·cd 로 푼다 — 못 풀면 뺀다."""
    out, lines, i = [], cmd.split("\n"), 0
    while i < len(lines):
        line, i = lines[i], i + 1
        m = HEREDOC_RE.search(line)
        if not m:
            continue
        body = []
        while i < len(lines) and lines[i].strip() != m.group(2):   # _shell_part 와 같은 끝 판정
            body.append(lines[i])
            i += 1
        i += 1
        for t in (x.group(2) for x in REDIRECT_RE.finditer(line)):
            p = _resolve_vars(t, cmd, cwd) if t.endswith(".py") else "$"
            if "$" in p:
                continue
            for b in ([""] if os.path.isabs(p) else _cd_bases(cmd, cwd) or [""]):
                out.append((os.path.normpath(os.path.join(b, p)), "\n".join(body)))
    return out


def _script_argv_writes(cmd, a, bases, scripts):
    """`python3 스크립트.py ARG…` — 스크립트 본문(transcript 의 Write 입력 → 없으면 디스크)이 쓰는 argv 가 산출물 `a` 인가.
    실측(plan B1-feature 재측정): Lead 가 Write 로 make_plan_final.py 를 만들어 `python3 $W/make_plan_final.py v3.md plan-final.md`
    로 쓰고 곧 지웠다 — heredoc 만 보던 판정이 끝점을 놓쳐 완주 run 이 미완주가 됐다."""
    for m in PY_SCRIPT_RE.finditer(_shell_part(cmd)):
        try:
            args = shlex.split(m.group(2))
        except ValueError:
            continue
        sp = m.group(1)
        cands = [sp] if os.path.isabs(sp) else [os.path.join(b, sp) for b in bases]
        body = None
        for c_ in cands:
            body = (scripts or {}).get(os.path.normpath(c_))
            if body is None and os.path.isfile(c_):
                try:
                    body = open(c_, encoding="utf-8", errors="replace").read()
                except OSError:
                    body = None
            if body is not None:
                break
        if body is None:
            continue
        # ⛔ 경로를 스크립트 **안에서** 만들어 쓰는 경우(실측 plan-feature C1 — render_plan.py 가 `OUT = f"{W}/plan/plan-final.md"`
        #    로 썼다): 본문이 산출물 이름과 쓰기 호출을 함께 담으면 후보다. 여러 후보 가운데 선택은 파일 mtime 최근접이 한다
        if os.path.basename(a) in body and re.search(r"open\([^)\n]*['\"][wax]|write_(?:text|bytes)\(", body):
            return True
        for n in _argv_written(body):
            p_ = args[n - 1] if 1 <= n <= len(args) else None
            if p_ and any(_same_path(x, a) for x in ([p_] if os.path.isabs(p_) else [os.path.join(b, p_) for b in bases])):
                return True
        for p_ in _fstring_argv_targets(body, args):
            if any(_same_path(x, a) for x in ([p_] if os.path.isabs(p_) else [os.path.join(b, p_) for b in bases])):
                return True
    return False


def _argv_writes(cmd, a, bases):
    """`python3 - ARG… <<DELIM` 본문이 `x = sys.argv[N]`(튜플 풀기 포함)로 받은 경로를 쓰고, N 번째 ARG 가 산출물 `a` 인가.
    ⛔ 위치를 맞춘다 — `python3 - "$A" "$F"` 에서 argv[1] 만 쓰고 argv[2] 는 읽기만 하면 `F` 쓰기가 아니다."""
    for m in PY_ARGV_RE.finditer(cmd):
        try:
            args = shlex.split(m.group(1))
        except ValueError:
            continue
        rest = cmd[m.end():]
        end = re.search(rf"^{re.escape(m.group(3))}\s*$", rest, re.M)
        body = rest[:end.start()] if end else rest
        for p in [args[n - 1] for n in _argv_written(body) if 1 <= n <= len(args)] + _fstring_argv_targets(body, args):
            cands = [p] if os.path.isabs(p) else [os.path.join(b, p) for b in bases]
            if any(_same_path(x, a) for x in cands):
                return True
    return False


RENDER_OUTPUTS = ("review-report.md", "pr-comments.md", "render-preview.json", "payload.json")   # scripts/render_review.py OUTPUTS


def _segments(sh):
    """heredoc 을 뺀 셸 줄 → 명령마다 토큰 목록. 따옴표를 지키며 `;` `&&` `||` `|` `&` 로 끊는다
    (sed 의 `s|a|b|` 처럼 따옴표 안 구분자는 끊지 않는다). 못 읽는 줄은 건너뛴다."""
    def toks_of(text):
        lx = shlex.shlex(text, posix=True, punctuation_chars="();<>|&\n")
        lx.whitespace = " \t\r"
        lx.whitespace_split = True
        return list(lx)

    # ⛔ 줄마다 끊으면 여러 줄 따옴표(`python3 -c "…⏎…"`)가 있는 줄의 앞 명령까지 버린다(실측 peer C1 — 병합 명령 누락).
    #    전체를 한 번에 읽고, 따옴표가 끝내 안 맞을 때만 줄마다로 물러선다
    try:
        chunks = [toks_of(sh)]
    except ValueError:
        chunks = []
        for line in sh.split("\n"):
            try:
                chunks.append(toks_of(line))
            except ValueError:
                continue
    out = []
    for toks in chunks:
        cur = []
        for t in toks:
            if t and set(t) <= set(";&|\n"):
                if cur:
                    out.append(cur)
                cur = []
            else:
                cur.append(t)
        if cur:
            out.append(cur)
    return out


def _sed_inplace_files(seg):
    """`sed -i` 가 제자리에서 고치는 파일들(BSD `-i ''` · `-i .bak` · GNU `-i` · `-i.bak`). -i 가 없으면 빈 목록."""
    if not seg or os.path.basename(seg[0]) not in ("sed", "gsed"):
        return []
    files, script, inplace, i = [], False, False, 1
    while i < len(seg):
        t = seg[i]
        if t and set(t) <= set("<>&0123456789") and ("<" in t or ">" in t):
            break                                   # 리다이렉트부터는 파일 인자가 아니다
        if t == "-i":
            inplace = True
            if i + 1 < len(seg) and (seg[i + 1] == "" or seg[i + 1].startswith(".")):
                i += 1                              # BSD 백업 접미 인자
        elif t.startswith("-i") or t.startswith("--in-place"):
            inplace = True
        elif t in ("-e", "-f", "--expression", "--file"):
            script, i = True, i + 1
        elif t.startswith("-") and not script:
            pass
        elif not script:
            script = True
        else:
            files.append(t)
        i += 1
    return files if inplace else []


def _render_outputs(seg):
    """`render_review.py … --out-dir D` 가 쓰는 산출물들 — 렌더러가 스크립트 안에서 쓰므로 명령 모양으로만 안다."""
    if not any(os.path.basename(t) == "render_review.py" for t in seg):
        return []
    for i, t in enumerate(seg):
        d = seg[i + 1] if t == "--out-dir" and i + 1 < len(seg) else (t.split("=", 1)[1] if t.startswith("--out-dir=") else None)
        if d:
            return [os.path.join(d, x) for x in RENDER_OUTPUTS]
    return []


def _resolve_vars(s, cmd, cwd):
    """같은 명령의 대입(`W=$PWD/…` · `export R=…`)과 이벤트 cwd(`$PWD`)로 문자열의 셸 변수를 푼다 — 못 풀면 그대로 둔다."""
    env = {"PWD": cwd} if cwd else {}
    sub_ = lambda x: VAR_RE.sub(lambda m: env.get(m.group(1) or m.group(2), m.group(0)), x)
    sh = _shell_part(cmd)
    # ⛔ 대입과 `cd` 를 **나온 순서대로** 편다 — `cd /repo && R="$PWD"` 의 R 은 이벤트 cwd 가 아니라 /repo 다(실측 review B2)
    evs = sorted([(m.start(1), "a", m) for m in ASSIGN_RE.finditer(sh)] + [(m.start(), "c", m) for m in CD_RE.finditer(sh)],
                 key=lambda x: x[0])
    for _, k, m in evs:
        if k == "a":
            v = m.group(2)
            env[m.group(1)] = v[1:-1] if v[:1] == "'" else sub_(v.strip('"'))
        else:
            t = sub_(m.group(2))
            if "$" not in t:
                env["PWD"] = t if os.path.isabs(t) else os.path.join(env.get("PWD") or "", t)
    return sub_(s)


PY_EXE_RE = re.compile(r"^python(?:3(?:\.\d+)?)?$")


def _exec_of(seg, name):
    """명령 토큰이 스크립트 `name` 을 **실행**하는가 — `python3 [-u] …/name …` · `…/name …`. 읽기(`wc -l …/name`)는 아니다."""
    if not seg:
        return False
    if os.path.basename(seg[0]) == name:
        return True
    if PY_EXE_RE.match(os.path.basename(seg[0])):
        rest = [t for t in seg[1:] if not t.startswith("-")]
        return bool(rest) and os.path.basename(rest[0]) == name
    return False


def _merge_summaries(tool_uses, results):
    """결정론 병합(review_merge.py) 실행마다 후보 수 — AC-4(입력 = 출력). `--out F` 면 그 파일의 summary, 아니면 표준출력의 JSON.
    병합이 거부했으면(후보 보존 위반) violations 에 센다. ⛔ 파일은 수집 시점 내용이다 — 같은 경로에 여러 번 쓰면 마지막 결과다."""
    out = {"summaries": [], "violations": 0}
    for u in tool_uses:
        if u["name"] != "Bash":
            continue
        cmd = str(u["input"].get("command") or "")
        segs = [x for body in [cmd] + _shell_heredoc_bodies(cmd) for x in _segments(_shell_part(body))
                if _exec_of(x, "review_merge.py") and not any(t in ("--self-test", "--check-fixture") for t in x)]
        if not segs:
            continue
        text = (results.get(u["id"]) or {}).get("text") or ""
        if "후보 보존 위반" in text:
            out["violations"] += 1
        for x in segs:
            o = next((t.split("=", 1)[1] for t in x if t.startswith("--out=")), None)
            if o is None and "--out" in x and x.index("--out") + 1 < len(x):
                o = x[x.index("--out") + 1]
            summ, src = None, None
            if o:
                f = _resolve_vars(o, cmd, u["cwd"])
                if "$" not in f:
                    # ⛔ 상대 경로는 명령 안 `cd` 목적지 기준일 수 있다(실측 review C2 — `cd …/review && … --out merged-r1.json`)
                    for base in ([""] if os.path.isabs(f) else list(reversed(_cd_bases(_expand_vars(cmd)[-1], u["cwd"]))) or [u["cwd"] or ""]):
                        ff = f if os.path.isabs(f) else os.path.join(base, f)
                        try:
                            summ, src = (read_json(ff) or {}).get("summary"), ff
                        except (OSError, ValueError):
                            summ = None
                        if isinstance(summ, dict):
                            break
            if summ is None:
                mi, mo = re.search(r'"candidatesIn":\s*(\d+)', text), re.search(r'"candidatesOut":\s*(\d+)', text)
                mt = re.search(r"MERGE OK\s*—\s*후보\s+(\d+)\s*→\s*(\d+)", text)   # 표준출력 한 줄 요약(review_merge.py)
                if mi and mo:
                    summ, src = {"candidatesIn": int(mi.group(1)), "candidatesOut": int(mo.group(1))}, "stdout"
                elif mt:
                    summ, src = {"candidatesIn": int(mt.group(1)), "candidatesOut": int(mt.group(2))}, "stdout-line"
            if isinstance(summ, dict) and isinstance(summ.get("candidatesIn"), int):
                out["summaries"].append({"in": summ["candidatesIn"], "out": summ.get("candidatesOut"), "src": src})
    return out


# 실제 GPT 홈의 스킬을 직접 가리키는 경로 — `$CODEX_HOME` 격리를 우회한다(실측 peer B2 8회 · C1 1회)
REAL_HOME_SKILL_RE = re.compile(r"(?:\$HOME|\$\{HOME\}|~|/Users/[^/\s'\"]+)/\.codex/skills/")


def _shell_heredoc_bodies(cmd):
    """셸에 먹이는 heredoc(`bash <<'BASH' … BASH`)의 본문 — 데이터가 아니라 **셸 명령**이다.
    실측(plan-removal B1): 명령 전체를 bash heredoc 으로 감싸 `python3 $W/plan/make_final.py … plan-final.md` 를 실행했는데,
    heredoc 본문을 지우는 _shell_part 가 그 명령을 통째로 버려 끝점을 놓쳤다.
    명령 자리의 셸(bash · sh · zsh · 스크립트 인자 없음)에 붙은 heredoc 만 본다 — 데이터 heredoc 본문 안의 `bash <<` 글자는 코드가
    아니다(S14 r4 ISSUE-003). 못 읽은 명령(Unknown · 토크나이저 없음)은 본문을 내지 않는다(호출자가 원문 모양으로 미측정을 센다)."""
    toks = shell_tokens.lex(cmd) if shell_tokens is not None else None
    cs = shell_tokens.commands(toks) if toks is not None and not shell_tokens.is_unknown(toks) else None
    if cs is None or shell_tokens.is_unknown(cs):
        return []
    return [r.heredoc["body"] for c in cs if c.name is not None and not c.deferred and not c.unsure
            and os.path.basename(c.name.text) in ("bash", "sh", "zsh") and not [w for w in c.args if not w.text.startswith("-")]
            for r in c.redirs if r.heredoc and r.op in ("<<", "<<-") and isinstance(r.heredoc.get("body"), str)]


def _cmd_views(cmd):
    """판정용 명령 모양들 — 원 명령 · `\\⏎` 줄 이어쓰기를 합친 명령 · 같은 명령의 대입으로 셸 변수를 편 명령.
    실측(plan B2-removal): `X=".../gpt-exec.sh"; ( "$X" exec … )` 로 부른 GPT 가 호출로 안 잡혀 GPT 0건 · Phase 2 없음이 됐다.
    실측(plan C2-removal): `gpt-exec.sh exec … \\⏎ --schema …gpt_review_schema` 가 한 줄 판정에서 빠졌다."""
    out = []
    for base in [cmd] + _shell_heredoc_bodies(cmd):
        joined = base.replace("\\\n", "")   # 셸처럼 두 글자만 지운다 — `--he\\⏎lp` 는 한 낱말이고, 다음 줄의 들여쓰기는 남아 낱말을 가른다
        for c in (base, joined) + tuple(_expand_vars(joined)):
            if c not in out:
                out.append(c)
    return out


# 정문 형태는 kind 로 센다 — verify(B) · verify-cross(C). ⛔ 실험 kind(review-repro)와 verify-gates 는 Phase 2 실행이 아니다(XE-17)
PHASE2_RE = re.compile(r"gpt-exec\.sh[\"']?\s+(?:exec\b[^\n]*gpt_review_schema|resume\b)|gpt-call\.sh[\"']?\s+verify(?:-cross)?(?![\w-])")


def queued_followups(evs, first_prompt):
    """후속 턴이 모델 작업 중에 도착해 대기열에서 **턴 한가운데** 끼어든 횟수 — `attachment.type == queued_command` 이면서
    첫 프롬프트가 아닌 사람 프롬프트. 실측(2026-09-29): 후속 턴이 있는 7 run 전부가 도구 결과 바로 뒤에 끼어들었고,
    plan 2건은 그 '승인' 을 받고 Phase 2 를 건너뛰었다. ⛔ 러너의 유휴 판정과 독립된 원천(transcript)으로 센다."""
    n = 0
    for ev in evs:
        if ev.get("type") != "attachment":
            continue
        # ⛔ 하네스 내부 메시지(작업 알림 · 하위 에이전트 보고)도 같은 queued_command 꼴로 온다 — 사람 판별은 공용 판독기가
        #    origin 으로 가른다(origin 이 없는 옛 꼴만 `<…>` 태그로). origin 이 있다고 빼면 끼어듦을 0 으로 센다(F-838)
        hp = fz_readers.human_prompt(ev)
        pr = hp[0].strip() if hp else ""
        if pr and pr != (first_prompt or "").strip():
            n += 1
    return n


# 정문 형태(gpt-call.sh independent-plan|review · peer-independent-review)도 같은 런처 호출이다 — mode 는 plan · review 로 정규화한다(P-11).
# ⛔ 이 정규식은 '런처 글자가 있는가' 만 본다 — 실행인지(명령 자리)는 공용 토크나이저가 정한다(_shell_calls)
LAUNCHER_RE = re.compile(r"gpt_independent\.sh[\"']?\s+(plan|review)\b|gpt-call\.sh[\"']?\s+(?:peer-)?independent-(plan|review)\b")
_LAUNCHER = {"gpt_independent.sh": {"plan": "plan", "review": "review"},
             "gpt-call.sh": {"independent-plan": "plan", "independent-review": "review", "peer-independent-review": "review"}}


_GROUPS = {"(": ")", "{": "}", "if": "fi", "for": "done", "while": "done", "until": "done", "select": "done", "case": "esac"}


def _group_redirs(toks):
    """{낱말의 id: 그것을 감싼 묶음(괄호 · 중괄호 · 반복 · 조건)마다 거기 붙은 리다이렉트들 — 바깥 묶음부터}. `호출; >> 로그` 처럼 따로 선 것은 누구의 것도 아니다."""
    out, seen, open_, mine, head, last = {}, [], [], [], True, ""   # head = 다음 낱말이 명령 자리다(예약어는 거기서만 뜻이 있다)
    for t in toks:
        if not isinstance(t, (shell_tokens.Op, shell_tokens.Word)):
            mine.append(t)
            continue
        op, mine = isinstance(t, shell_tokens.Op), []
        if op or head:
            if open_ and t.text == open_[-1][0]:
                for w in seen[open_.pop()[1]:]:
                    out.setdefault(w, []).insert(0, mine)
            elif t.text in _GROUPS:
                open_.append((_GROUPS[t.text], len(seen)))
        head = op or head and (t.text in ("{", "if", "while", "until", "then", "do", "else", "elif", "!", "time") or (last, t.text) == ("time", "-p"))
        last = t.text
        seen.append(id(t))
    return out


def _out_files(redirs):
    """적힌 차례(바깥 묶음 → 명령)로 적용한 리다이렉트 → 끝에 표준 출력 · 표준 오류가 가는 파일들. 안쪽의 `> /dev/null` 은 바깥 로그를 덮는다."""
    fds = {}
    for r in redirs:
        t = r.target.text
        if r.op in ("&>", "&>>") or r.op == ">&" and not r.fd and not re.fullmatch(r"\d+-?|-", t):
            fds["1"] = fds["2"] = t
        elif r.op == ">&":
            fds[r.fd or "1"] = fds.get(t.rstrip("-"))
        elif ">" in r.op and (r.fd or r.op != "<>"):
            fds[r.fd or "1"] = t
    return list(dict.fromkeys(f for f in (fds.get("1"), fds.get("2")) if f))


def _shell_calls(cmd: str, hint, pick):
    """Bash 명령 하나에서 실제로 실행되는 호출 → (호출 목록, 미측정 수). 명령 자리는 shell_tokens.commands(shells=True) 한 곳이
    정한다(래퍼 · 예약어 · 셸 경유 — `if bash …` · `/usr/bin/time -p bash …` · `caffeinate -i bash …`). 검색 인자 · 주석 · 다른 명령의
    인자 안 언급은 실행이 아니다(`rg 'gpt-call.sh verify' docs` — r3 ISSUE-006). pick(이름 basename, 인자 글자, 리다이렉트) → 값 | None —
    `( 명령 ) > 로그` 처럼 묶음에 붙은 리다이렉트는 그 안의 명령마다 바깥 것부터 앞에 붙여 준다.
    ⛔ 못 읽은 꼴(Unknown) · 확신 없는 명령(unsure) · 함수 본문 안(deferred) · 토크나이저 import 실패에 hint 글자가 있으면 0 이 아니라
    미측정이다. 모양(원문 · 줄 이음 · 변수 펼침 · bash heredoc 본문)마다 재서 가장 많이 잡힌 하나를 쓴다(같은 호출의 다른 모양이다)."""
    best, best_u, unsure = [], 0, 0
    for v in _cmd_views(cmd):
        # 따옴표 · 역슬래시를 뺀 글자로 거른다 — `gpt-call.sh 'independent-review'` 도 토크나이저까지 간다(S14 r4 ISSUE-004)
        if not hint.search(re.sub(r"[\"'\\\\]", "", v)):
            continue
        toks = shell_tokens.lex(v) if shell_tokens is not None else None
        cs = shell_tokens.commands(toks, shells=True) if toks is not None else None
        if cs is None or shell_tokens.is_unknown(cs):
            unsure = max(unsure, int("\\\n" not in v))   # 줄 이음을 못 읽은 모양이면 뒤따르는 합친 모양이 정한다
            continue
        got, u, grouped = [], 0, _group_redirs(toks)
        for c in cs:
            words = ([c.name] if c.name is not None else []) + list(c.args)
            base = os.path.basename(c.name.text) if c.name is not None else ""
            # 이름의 폴더 부분만 펼쳐지는 꼴(`"${FZ_PLUGIN_ROOT}/scripts/gpt-call.sh"`)은 파일 이름이 글자라 확정이다
            if c.unsure or c.deferred or re.search(r"[$`]", base):
                # 단어를 내지 못한 확신 없는 명령(`caffeinate -dims bash …` — 모르는 래퍼 옵션)은 그 모양의 글자로 본다
                u += bool(hint.search(" ".join(w.text for w in words)) or (not words and hint.search(re.sub(r"[\"'\\\\]", "", v))))
                continue
            if c.name is not None:
                val = pick(base, [w.text for w in c.args], [r for g in [*grouped.get(id(c.name), []), c.redirs] for r in g])
                if val is not None:
                    got.append(val)
        if len(got) > len(best) or (got and len(got) == len(best) and u > best_u):
            best, best_u = got, u
        unsure = max(unsure, u)
    # 모양 하나라도 확정 호출을 냈으면 그 모양이 이긴다 — 못 읽은 모양은 같은 호출의 다른 표기다. 단 이긴 모양 **안의** 확신 없는 호출
    # (함수 본문 · 모르는 래퍼 옵션)은 확정 호출과 별개 호출이라 미측정으로 남긴다(S14 r4 ISSUE-005)
    return best, (best_u if best else unsure)


def gpt_calls(cmd):
    """명령 글이 실행하는 GPT 호출 → [{out, logs, effort, eye}] — 도움말만 찍는 호출은 아니다. 읽지 못한 호출도 값이 빈 한 건으로 센다(0 으로 읽지 않는다)."""
    got, unsure = _shell_calls(cmd, GPT_CALL_RE, _gpt_pick)
    return got + [{"out": None, "logs": [], "effort": False, "eye": []} for _ in range(unsure)]


def _gpt_pick(name, args, redirs):
    if not args or _help_only(args) or not GPT_CALL_RE.fullmatch(f"{name} {args[0]}"):
        return None
    # 만들지 않은 눈(modules/mode-gate.md § 누가 보나)으로 세는 호출 — 계획은 Phase 2 와 같은 호출이고, 리뷰는 review 와 그 폴백 verify 다.
    #   ⛔ 원장 검사(verify-gates) · 독립 플랜 · Sprint Contract 초안은 눈이 아니다
    plan = _phase2_pick(name, args)
    review = args[0] == "review" or (args[0] == "verify" if name == "gpt-call.sh" else args[0] == "exec" and plan)
    return {"out": next((b for a, b in zip(args, args[1:]) if a == "--out"), None), "logs": _out_files(redirs),
            "effort": any(re.match(r"--effort\b", a) for a in args), "eye": [k for k, yes in (("fz-plan", plan), ("fz-review", review)) if yes]}


def _help_only(args):
    """`gpt-call.sh <종류> --help` — 도움말만 찍는다. GPT 실행도 런처 호출도 아니다."""
    return args[1:2] in (["-h"], ["--help"])


def _launcher_pick(name, args, _redirs=()):
    """(mode, 호출 기록의 종류) — 런처를 바로 부르면 종류는 환경이 정하므로 None 이다."""
    mode = _LAUNCHER.get(name, {}).get(args[0]) if args and not _help_only(args) else None
    return mode and (mode, args[0] if name == "gpt-call.sh" else None)


def _launcher_calls(bash, notifs, results):
    """GPT 독립 첫 패스 런처 호출마다 {mode, launch, done, wall_s} — 시작 = 도구 호출 시각, 끝 = 완료 알림(백그라운드) 또는
    도구 결과(포그라운드). 원장은 이 구간에 시작한 호출 줄을 찾는다. ⛔ 읽기(`sed -n … gpt_independent.sh`)는 모드 인자가 없어 걸리지 않는다."""
    out = []
    for u in bash:
        # 한 Bash 안의 호출을 모두 센다 · 판정 못 한 호출은 mode 없는 미완료 호출 1건 — launcher_unmeasured 가 미측정으로 센다
        modes, unsure = _shell_calls(str(u["input"].get("command") or ""), LAUNCHER_RE, _launcher_pick)
        if not modes and not unsure:
            continue
        nt, res = notifs.get(u["id"]) or {}, results.get(u["id"]) or {}
        done = nt.get("ts") or res.get("ts")
        # 완료 = 완료 알림, 또는 포그라운드 호출의 도구 결과. 백그라운드 호출의 즉시 응답(접수)은 완료가 아니다
        fin = bool(nt.get("ts")) or (bool(res.get("ts")) and not u["input"].get("run_in_background"))
        # ⛔ 호출마다 한 행 — 둘째 호출이 감사 전에 실패하면 감사 수가 호출 수보다 적어 미측정이 된다(S14 2차 ISSUE-002)
        out += [{"mode": m, "kind": k, "session": u.get("session") or None, "launch": iso(u["ts"]), "done": iso(done), "wall_s": secs(u["ts"], done),
                 "completed": fin} for m, k in modes]
        out += [{"mode": None, "launch": iso(u["ts"]), "done": None, "wall_s": None, "completed": False, "unsure": True}] * unsure
    return out


def _phase2_pick(name, args, _redirs=()):
    if name == "gpt-exec.sh" and args and (args[0] == "resume" or (args[0] == "exec" and any("gpt_review_schema" in a for a in args))):
        return True
    return True if name == "gpt-call.sh" and args and args[0] in ("verify", "verify-cross") and not _help_only(args) else None


def _plan_phase2(tool_uses, results):
    """fz-plan Phase 2 GPT 검증을 실행했는가 — B 는 verify(gpt_review_schema), C 는 resume 교차. 실패한 호출은 세지 않는다.
    True = 실행 · False = 흔적 없음 · None = 판정 불가(Phase 2 글자가 있는데 명령을 읽지 못했다 — 0 이 아니라 미측정)."""
    unsure = False
    for u in tool_uses:
        if u["name"] == "Bash" and not (results.get(u["id"]) or {}).get("is_error"):
            got, un = _shell_calls(str(u["input"].get("command") or ""), PHASE2_RE, _phase2_pick)
            if got:
                return True
            unsure = unsure or bool(un)
    return None if unsure else False


def _audit_exit(text):
    """런처 감사 글 → 종료 코드(정수). `0` 은 gpt_independent.sh 가 격리 적용 · 오염 적중 없음 · 시한 안 · 래퍼 exit 0 · 출력 읽힘 · 후검사 통과를 모두
    확인한 뒤에만 쓴다. ⛔ 깨진 글 · 종료 코드가 없는 글은 실패한 호출이 아니라 읽지 못한 기록이다(ValueError)."""
    got = json.loads(text)
    if not isinstance(got, dict) or type(got.get("exit")) is not int:
        raise ValueError("종료 코드가 없다")
    return got["exit"]


def _launcher_ok(audit):
    """런처 감사 파일 → 성공 여부. 읽지 못한 감사도 성공이 아니다 — 실패와 갈라야 하면 `_audit_exit` 를 부른다."""
    try:
        with open(audit, encoding="utf-8") as fh:
            return _audit_exit(fh.read()) == 0
    except (OSError, ValueError):
        return False


def _exit_ok(code):
    return type(code) is int and code == 0   # false 는 0 이 아니다


def gpt_home_sessions(home):
    """arm 별 GPT 홈의 세션(rollout) → [{model, effort, version, session}] · 홈이 없으면 None(옛 run — 배너 연결로만 판정).
    ⛔ turn_context 가 없는 세션(첫 턴 전에 끝난 것)은 GPT 호출로 세지 않는다."""
    if not home or not os.path.isdir(home):
        return None
    d = os.path.join(home, "sessions")
    if not os.path.isdir(d):
        return []
    out = []
    for f in sorted(pathlib.Path(d).rglob("*.jsonl")):
        m = e = v = sid = None
        bad = 0
        with open(f, encoding="utf-8", errors="replace") as fh:
            for ln in fh:
                try:
                    r = json.loads(ln)
                except ValueError:
                    bad += ln.strip() != ""
                    continue
                if not isinstance(r, dict):
                    bad += 1
                    continue
                pl = r.get("payload") or {}
                if r.get("type") == "session_meta":
                    # ⛔ review 모드는 부모(배너의 session id) · 자식(모델 턴) 두 세션이다 — 자식의 session_id 가 부모를 가리킨다
                    v, sid = pl.get("cli_version"), pl.get("session_id") or pl.get("id")
                elif r.get("type") == "turn_context" and m is None:
                    m, e = pl.get("model"), pl.get("effort")
        if bad:   # 못 읽은 줄이 있는 세션 — 모델 · 세션을 모른다. 0 건으로 빼지 않고 표지로 남긴다(S14 r4 ISSUE-009 · 실측 1,458파일 위반 0)
            out.append({"model": None, "effort": None, "version": None, "session": None, "bad_lines": bad, "file": f.name})
        elif m and e:
            out.append({"model": m, "effort": e, "version": v, "session": sid})
    return out


def _bash_writes(cmd, a, cwd, scripts=None):
    """완료된 Bash 한 번이 산출물 `a` 를 썼는가 — 원 명령과, 셸 변수·`for` 값을 편 명령마다
    리다이렉트·cp/mv 대상 · 파이썬 쓰기 표현 · argv 로 넘긴 경로의 쓰기를 본다."""
    base = os.path.basename(a)
    for c in [v for x in [cmd] + _shell_heredoc_bodies(cmd) for v in _expand_vars(x)]:
        bases = _cd_bases(c, cwd) or [""]
        dests = _redirect_targets(c) + [m.group(2) for m in CPMV_RE.finditer(_shell_part(c))]
        for seg in _segments(_shell_part(c)):
            dests += _sed_inplace_files(seg) + _render_outputs(seg)   # 실측(C1): sed -i '' … self-review.md · 렌더러 --out-dir
        if any(_same_path(x if os.path.isabs(x) else os.path.join(b, x), a) for x in dests for b in bases) \
                or _writes_path(c, base) or _argv_writes(c, a, bases) or _script_argv_writes(c, a, bases, scripts):
            return True
    return False


FZ_MCP_PREFIX = wfm.FZ_MCP_PREFIX


def external_mcp_calls(tool_uses, mcp_results):
    """Lead transcript 의 플러그인 밖 MCP 호출(F-325) → [{session, id, name, kind}]. 결과는 (세션, 호출 id)로 찾는다 —
    호출 id 만 쓰면 다른 세션의 같은 id 결과가 덮어쓴다. 결과가 없는 호출은 unresolved(미측정 — judge 가 run 을 뺀다)."""
    return [{"session": u.get("session") or "", "id": u.get("id"), "name": u["name"],
             "kind": mcp_results.get((u.get("session") or "", u.get("id")), "unresolved")}
            for u in tool_uses if wfm.is_external_mcp(u.get("name"))]


def mcp_summary(calls, workflows=0, unmeasured=()):
    """호출 목록 → {calls, returned, errors, empty, tools, workflows, unmeasured}. 같은 (세션, 호출 id)는 한 번만 센다.
    사용자 MCP(Jira 등)를 물려받은 run 은 fixture 가 통제하지 못한 입력을 받을 수 있다 — 본문이 돌아온 호출(returned)이
    하나라도 있으면 judge 가 run 을 뺀다. unmeasured = 워커 로그를 읽지 못한 Workflow(0 이 아니라 미측정 — judge 가 run 을 뺀다)."""
    uniq = {}
    for c in calls:
        uniq.setdefault((c.get("session") or "", c["id"]) if c.get("id") else ("anon", len(uniq)), c)
    kinds = collections.Counter(c["kind"] for c in uniq.values())
    return {"calls": len(uniq), "returned": kinds["content"], "errors": kinds["error"], "empty": kinds["empty"],
            "unresolved": kinds["unresolved"], "tools": sorted({c["name"] for c in uniq.values()}), "workflows": workflows, "unmeasured": sorted(str(x) for x in unmeasured)}


def external_mcp(tool_uses, mcp_results):
    """Lead transcript 만의 집계(워커는 collect 가 Workflow 폴더 판독과 합친다 — external_mcp_merge)."""
    return mcp_summary(external_mcp_calls(tool_uses, mcp_results))


CHAIN_SKILLS = ("fz-plan", "fz-code", "fz-review")   # `/fz` 체인 한 작업(--workflow fz-chain)의 단계 차례
# 단계 인계의 두 글(modules/stage-handoff.md) — 앞 세션의 판정 줄 · 이어받는 세션의 첫 발화
HANDOFF_RE = re.compile(r"^HANDOFF next=(fz-[a-z-]+) work_dir=(.+) mode=fresh$", re.M)
RESUME_RE = re.compile(r'/fz(?::fz)?\s+"?(fz-[a-z-]+) 이어서 — WORK_DIR ([^"\n]+?)"?')
COMMAND_NAME_RE = re.compile(r"<command-name>\s*(/\S+?)\s*</command-name>")
HANDOFF_CALL_RE = re.compile(r"run_metrics\.py\s+handoff\b")


def _handoff_pick(name, args, _redirs=()):
    words = [os.path.basename(w) for w in (name, *args)]
    i = words.index("run_metrics.py") if "run_metrics.py" in words else None
    return True if i is not None and (i == 0 or name.startswith("python")) and words[i + 1:i + 2] == ["handoff"] else None


def split_wrapper(text):
    """발화 → (CLI 가 슬래시 명령을 감싸 적은 머리, 나머지). 머리는 맨 앞에 이어진 `<command-…>` 칸들이고 칸마다 한 번이다 —
    그 뒤에 붙여 넣은 글이나 다른 말이 인용한 같은 태그는 사람이 넣은 글이다. 명령 이름이 없으면 머리가 아니다."""
    end, seen = 0, set()
    while True:
        m = re.compile(r"\s*<command-(name|message|args)>.*?</command-\1>", re.S).match(text, end)
        if not m or m.group(1) in seen:
            break
        seen.add(m.group(1))
        end = m.end()
    return (text[:end], text[end:]) if "name" in seen else ("", text)


def slash_prompt(text):
    """첫 발화 → 슬래시 명령의 맨 꼴(`/fz:fz-commit <인자>`). CLI 는 보통 `<command-name>` 으로 감싸 적고 `context: fork` 스킬은 친 글 그대로 적는다 — 같은 발화다.
    ⛔ 벗기는 것은 CLI 의 감싸개뿐이다 — 인자도, 감싸개 밖에 붙은 글도 원문이다. 붙여 넣은 내용을 빼면 그것만 다른 두 입력이 같은 해시가 된다."""
    head, rest = split_wrapper(text)
    cmd, args, rest = COMMAND_NAME_RE.search(head), fz_readers.COMMAND_ARGS.search(head), rest.strip()
    if not cmd:
        return text.strip()
    return "\n".join(x for x in (f"{cmd.group(1)} {args.group(1) if args else ''}".strip(), rest) if x)


COMMIT_CALL_RE = re.compile(r"\bcommit\b")


def _commit_detached(cmd):
    """명령 글의 `git commit` 가운데 `&` 로 떼어 놓고 뒤에서 그 작업을 `wait` 로 기다리지 않은 것이 있는가. 떼어 놓은 범위는 셸처럼 `&` 앞의 문장 전체다(`a && b &` · `( … ) &`)."""
    def names(toks):
        cs = shell_tokens.commands(toks, shells=True)
        return [] if shell_tokens.is_unknown(cs) else [(os.path.basename(c.name.text), [w.text for w in c.args]) for c in cs if c.name is not None]

    def waited(rest):
        """`&` 뒤가 그 작업을 기다리는가 — 인자 없는 `wait`, 또는 그 작업의 번호(`$!` · 바로 뒤에서 `$!` 를 담은 변수)로 부른 `wait`. 다른 번호를 기다리면 아니다."""
        words = [t.text for t in itertools.takewhile(lambda t: isinstance(t, shell_tokens.Word), rest)]
        saves = words[1:] if words[:1] and words[0] in ("export", "declare", "typeset", "local", "readonly") else words[:1]   # `echo pid=$!` 는 담지 않는다
        mine = {f"${o}{w[:-3]}{c}" for w in saves if w.endswith("=$!") for o, c in (("", ""), ("{", "}"))}
        nxt = next((k for k, t in enumerate(rest) if isinstance(t, shell_tokens.Op) and t.text == "&"), len(rest))   # 그 뒤의 `$!` 는 다른 작업이다
        return any(n == "wait" and (not a or mine & set(a)) for n, a in names(rest)) or any(n == "wait" and "$!" in a for n, a in names(rest[:nxt]))

    def left(toks):
        begin, head = [0], True   # 겹친 묶음마다 지금 문장이 시작한 자리 · 지금이 명령 자리인가
        for i, t in enumerate(toks):
            if isinstance(t, shell_tokens.Op):
                if t.text == "(":
                    begin.append(i + 1)
                elif t.text == ")":
                    del begin[max(1, len(begin) - 1):]
                elif t.text in (";", "\n", "&"):
                    if t.text == "&" and any(_commit_pick(*c) for c in names(toks[begin[-1]:i])) and not waited(toks[i + 1:]):
                        return True
                    begin[-1] = i + 1
                head = t.text != ")"
            elif isinstance(t, shell_tokens.Word):
                if head and t.text in ("{", "if", "while", "until", "for"):
                    begin.append(i + 1)
                elif head and t.text in ("}", "fi", "done"):
                    del begin[max(1, len(begin) - 1):]
                head = head and (t.assign or t.text in ("!", "{", "if", "then", "else", "elif", "do", "while", "until", "time"))
        return False
    if shell_tokens is None:
        return False
    return any(left(ts) for ts in map(shell_tokens.lex, _cmd_views(cmd)) if not shell_tokens.is_unknown(ts))


def _bash_end(u, r, nt):
    """`git commit` 을 돌린 Bash 호출의 끝 시각 → [시각] · 끝났는지 모르면 [None](미측정) · 실패로 끝났으면 []. 백그라운드로 돈 호출의 결과는 접수다 — 끝은 성공한 완료
    알림이고, 결과(접수)가 기록에 없어도 알림으로 가른다. ⛔ 명령 안에서 떼어 놓은 커밋의 끝은 결과에도 완료 알림에도 없다 — 바깥 셸이 끝났다는 뜻일 뿐이다."""
    lost = _commit_detached(str(u["input"].get("command") or ""))
    if r and r["is_error"]:
        return []
    if r and not (u["input"].get("run_in_background") or (isinstance(r.get("tur"), dict) and r["tur"].get("backgroundTaskId"))
                  or (r.get("text") or "").startswith("Command running in background with ID")):
        return [None if lost else r["ts"]]
    if not nt:
        return [None]
    return [None if lost else nt.get("ts")] if nt.get("status") == "completed" and not re.search(r"exit code [1-9]", nt.get("summary") or "") else []


def _commit_pick(name, args, _redirs=()):
    """`git commit` 인가 — 부명령 앞의 전역 옵션은 건너뛴다(-C · -c 는 값까지)."""
    i = 0
    while i < len(args) and args[i].startswith("-"):
        i += 2 if args[i] in ("-C", "-c") else 1
    return True if name == "git" and args[i:i + 1] == ["commit"] else None


def session_heads(sessions):
    """[(대화록 경로, 이벤트)] → 세션마다의 신원 — 파일 지문 · 시작 시각 · 작업 폴더 · 첫 발화의 꼴(이어받은 스킬 · 지문) · 인계 · 뒤따른 사람 턴 수.
    - Important: 인계는 `run_metrics.py handoff` 를 부른 Bash 의 결과에서만 읽는다 — 문서를 읽은 결과에 적힌 같은 줄은 인계가 아니다. 명령을
      읽지 못했는데 줄이 있으면 인계로 센다(인계가 없어야 하는 세션을 조용히 통과시키지 않는다).
    - Note: `*_work_dir` 은 견주기에만 쓰는 실경로다. 첫 발화의 지문은 run 마다 다른 그 경로를 `<W>` 로 바꿔 낸다."""
    out = []
    for path, evs in sessions:
        prompts = [(wfm._ts(ev.get("timestamp")), hp[0]) for ev in evs for hp in [fz_readers.human_prompt(ev)] if hp]
        first = prompts[0][1] if prompts else ""
        cmd = COMMAND_NAME_RE.search(split_wrapper(first)[0])   # CLI 가 슬래시 명령을 감싸 적은 꼴 — 맨 `/fz …` 와 같은 발화다
        m = RESUME_RE.fullmatch((f"{cmd.group(1)} {fz_readers.typed_text(first)}" if cmd else first).strip())
        blocks = [b for ev in evs if isinstance(ev.get("message"), dict) and isinstance(ev["message"].get("content"), list)
                  for b in ev["message"]["content"] if isinstance(b, dict)]
        asked = {b.get("id") for b in blocks if b.get("type") == "tool_use" and b.get("name") == "Bash" and isinstance(b.get("input"), dict)
                 and any(_shell_calls(str(b["input"].get("command") or ""), HANDOFF_CALL_RE, _handoff_pick))}
        lines = [h for b in blocks if b.get("type") == "tool_result" and b.get("tool_use_id") in asked and not b.get("is_error")
                 for h in HANDOFF_RE.findall(fz_readers.message_text(b.get("content")))]
        with open(path, "rb") as fh:
            sha = hashlib.sha256(fh.read()).hexdigest()
        out.append({"sha256": sha, "start": iso(prompts[0][0]) if prompts else None,
                    "cwd": next((ev["cwd"] for ev in evs if ev.get("type") in ("user", "assistant") and ev.get("cwd")), None),
                    "resume": m.group(1) if m else None, "resume_work_dir": os.path.realpath(m.group(2)) if m else None,
                    "prompt_sha": sha_text(first.replace(m.group(2), "<W>") if m else first),
                    "handoff": lines[-1][0] if lines else None, "handoff_work_dir": os.path.realpath(lines[-1][1]) if lines else None,
                    "followups": max(0, len({p for _, p in prompts}) - 1), "queued": queued_followups(evs, first)})
    return out


def parse_transcript(path, artifacts=(), tasks_dirs=(), known_roots=()):
    """Lead transcript → Lead 층 지표. I/O 는 파일 읽기뿐이다. path 가 목록이면 한 작업을 이어 간 세션들이다 — 차례대로 이어 붙여 하나로 읽는다.
    known_roots — collect 가 실재를 확인해 보관 기록(plugin-record.json)에 남긴 플러그인 루트. 사본이 사라져도 루트로 센다(F-423)."""
    evs, bad, sessions = [], 0, []
    for p in [path] if isinstance(path, str) else path:
        one, n_bad = iter_jsonl(p)
        sessions.append((p, one))
        evs, bad = evs + one, bad + n_bad
    heads = session_heads(sessions)
    per_id, usage_by_id, advisor_ids, versions = {}, {}, set(), set()
    tool_uses, results, mcp_results = [], {}, {}
    roots, skills = set(), set()
    injected, injected_paths = {}, {}
    prompts = []
    notifs = {}
    cwds = collections.Counter()
    start_cwd = None
    # 형식 위반 — 계측기가 읽는 칸이 빠졌거나 형이 틀린 줄은 기본값으로 메우지 않고 미완주 사유로 올린다(S14 구조 전환 · tests/ab/faults.py).
    #   규칙은 실제 Lead transcript(80개 · 응답 28,245줄)에서 위반 0 인 것만 둔다 — 워커 판독과 같은 함수(fz_wf_metrics.event_format)
    fmt, uuids, parents, present = collections.Counter(), set(), [], collections.defaultdict(set)
    for n, ev in enumerate(evs):
        fmt.update(wfm.event_format(ev, uuids, parents, present))
        if ev.get("type") == "attachment" and not (isinstance(ev.get("attachment"), dict) and isinstance(ev["attachment"].get("type"), str)):
            fmt["attachment"] += 1
        if ev.get("type") == "queue-operation" and ev.get("content") is not None and not isinstance(ev.get("content"), str):
            fmt["queue-operation.content"] += 1   # content 가 없는 enqueue 는 정상이다(실측 825건 중 119건)
        if ev.get("type") in ("user", "assistant") and ev.get("cwd"):
            cwds[ev["cwd"]] += 1
            start_cwd = start_cwd or ev["cwd"]
        t = wfm._ts(ev.get("timestamp"))
        if ev.get("version"):
            versions.add(ev["version"])
        raw = json.dumps(ev, ensure_ascii=False)
        for m in BASE_DIR_RE.finditer(raw):
            p = m.group(1)
            if "/skills/" in p:
                r, _, sk = p.rpartition("/skills/")
                # ⛔ 실재하는 경로만 — 문서가 인용한 헤더 형식(`…/skills/fz-gpt` · `{플러그인 루트}/skills/…`)을 로드로 세지 않는다.
                #    실측 2026-09-26: peer-review 가 읽은 cross-validation.md 의 인용 한 줄이 루트 '…' 를 더해 "경로 2개"·"코드 변경" 거짓 판정
                if not os.path.isdir(r) and r not in known_roots:
                    continue
                roots.add(r)
                skills.add(sk.split("/")[0])
        for s in _strings(ev):
            for m in NOTIF_RE.finditer(s):
                tid = _tag(m.group(1), "tool-use-id")
                if not tid:
                    continue
                rec = {"ts": t, "status": _tag(m.group(1), "status"), "result": _tag(m.group(1), "result"),
                       "output_file": _tag(m.group(1), "output-file"), "summary": _tag(m.group(1), "summary")}
                old = notifs.get(tid)
                if old is None or (t and old["ts"] and t < old["ts"]):
                    # 가장 이른 기록이 완료 시각에 가장 가깝다(큐 적재 시각)
                    if old and not rec["result"]:
                        rec["result"] = old["result"]
                    notifs[tid] = rec
                elif not old["result"] and rec["result"]:
                    old["result"] = rec["result"]
        att = ev.get("attachment") if isinstance(ev.get("attachment"), dict) else {}
        if att.get("type") == "instructions" and not (isinstance(att.get("files"), list) and all(
                isinstance(f, dict) and isinstance(f.get("type"), str) and isinstance(f.get("content"), str) for f in att["files"])):
            fmt["attachment.files"] += 1
        elif att.get("type") == "instructions" and not injected:
            for f in att.get("files") or []:
                k = f.get("type") or "?"
                injected.setdefault(k, sha_text(f.get("content") or ""))
                injected_paths.setdefault(k, f.get("path"))
        msg = ev.get("message") if isinstance(ev.get("message"), dict) else {}
        content = msg.get("content")
        if ev.get("type") == "assistant":
            mid = msg.get("id") or f"anon-{n}"
            per_id[mid] = (msg.get("model"), ev.get("effort"))
            if msg.get("stop_reason"):
                usage_by_id[mid] = msg.get("usage") or {}
            for b in content or []:
                if not isinstance(b, dict):
                    continue
                if b.get("type") == "advisor_tool_result":
                    advisor_ids.add(b.get("tool_use_id") or f"anon-{n}")
                elif b.get("type") == "tool_use":
                    inp = b.get("input") if isinstance(b.get("input"), dict) else {}
                    if (b.get("name") == "Bash" and not isinstance(inp.get("command"), str)) or (
                            b.get("name") in WRITE_TOOLS and not isinstance(inp.get("file_path", inp.get("notebook_path")), str)):
                        fmt["tool_use.input"] += 1
                    tool_uses.append({"ts": t, "id": b.get("id"), "name": b.get("name"),
                                      "input": b.get("input") or {}, "cwd": ev.get("cwd") or "", "session": ev.get("sessionId") or ""})
        if ev.get("type") == "user" and fz_readers.is_tool_result(content):   # 도구 결과 판별은 공용 한 곳(isMeta 조건 없음 — 실데이터 94편 0건)
            for b in content:
                if isinstance(b, dict) and b.get("type") == "tool_result":
                    c = b.get("content")
                    body = c if isinstance(c, str) else " ".join(
                        x.get("text") or "" for x in (c or []) if isinstance(x, dict))
                    results[b.get("tool_use_id")] = {"ts": t, "is_error": bool(b.get("is_error")),
                                                     "tur": ev.get("toolUseResult"), "text": body}
                    mcp_results[(ev.get("sessionId") or "", b.get("tool_use_id"))] = wfm.mcp_result_kind(b.get("is_error"), c)
        # 사람 프롬프트 = 공용 판별(fz_readers.human_prompt). ⛔ 목록 · prompt_sha 는 **원문**(hp[0])이다 — 사람이 친 글만 쓰면
        #    붙여 넣은 내용만 다른 두 과제 입력이 같은 해시가 되어 A/B 팔 대조가 무너진다
        hp = fz_readers.human_prompt(ev)
        if hp and (not prompts or prompts[-1][1] != hp[0]):
            prompts.append((t, hp[0]))

    fmt.update(wfm.file_format(uuids, parents, present))
    use_ids = {u["id"] for u in tool_uses}
    fmt["orphan_result"] += sum(1 for k in results if k not in use_ids)   # 호출 줄이 빠진 결과 — 실측 0(S14 r3 ISSUE-002)
    for u in tool_uses:
        r = results.get(u["id"])
        tur = r.get("tur") if r else None
        if u["name"] == "Workflow" and r and not r["is_error"] and not (isinstance(tur, dict) and all(
                isinstance(tur.get(k), str) for k in ("runId", "transcriptDir", "workflowName"))):
            fmt["workflow.toolUseResult"] += 1
    fmt = +fmt
    models = collections.Counter(norm_model(m) for m, _ in per_id.values() if m and m != "<synthetic>")
    efforts = collections.Counter(e for m, e in per_id.values() if e and m != "<synthetic>")
    bash = [u for u in tool_uses if u["name"] == "Bash"]
    heredoc_targets, inline_py = [], 0
    for u in bash:
        cmd = str(u["input"].get("command") or "")
        inline_py += len(INLINE_PY_RE.findall(cmd))
        if "<<" in cmd:
            heredoc_targets += [os.path.basename(x) for x in _redirect_targets(cmd)]
    tool_errors = sum(1 for r in results.values() if r["is_error"])
    commits = [ts for u in bash if _shell_calls(str(u["input"].get("command") or ""), COMMIT_CALL_RE, _commit_pick)[0]
               for ts in _bash_end(u, results.get(u["id"]), notifs.get(u["id"]))]

    workflows = []
    for u in tool_uses:
        if u["name"] != "Workflow":
            continue
        r = results.get(u["id"]) or {}
        tur = r.get("tur") if isinstance(r.get("tur"), dict) else {}
        nt = notifs.get(u["id"]) or {}
        ret, wrapper, src = _load_return(nt, tasks_dirs)
        if nt.get("output_file") and not _wrapper_ok(wrapper):
            fmt["workflow.output"] += 1   # 알림이 가리킨 하네스 래퍼를 못 읽었거나 형이 틀렸다 — 세 계수 대조가 조용히 빠지지 않게(실측 28/28 정상)
        for k in ("stage2Skipped", "mergeSkipped"):
            if ret and k in ret and not _skip_ok(ret[k]):
                fmt["workflow.return." + k] += 1   # "false" 같은 문자열을 생략으로 읽지 않는다(S14 r4 ISSUE-002)
        workflows.append({
            "tool_use_id": u["id"], "launch": iso(u["ts"]), "rejected": bool(r.get("is_error")),
            "run_id": tur.get("runId"), "dir": tur.get("transcriptDir"), "name": tur.get("workflowName"),
            "done": iso(nt.get("ts")), "status": nt.get("status"), "lead_s": secs(u["ts"], nt.get("ts")),
            "return_mode": ret.get("mode") if ret else None, "tier": ret.get("tier") if ret else None,
            "return_conflict": bool(ret and ret.get("_conflict")),
            "metrics": ret.get("metrics") if ret and isinstance(ret.get("metrics"), dict) else None,
            "stage2_ran": ret.get("stage2Ran") if ret else None,
            # 조건부 arm 표지 — 키는 조건부 모드일 때만 반환에 있다(review-live stage2Skipped · plan-lean2 mergeSkipped).
            #   None = 조건부가 아니다 · False = 조건부인데 생략하지 않았다 · True = 생략했다(F-356 G5 · F-506)
            "stage2_skipped": (bool(ret["stage2Skipped"]) if ret and "stage2Skipped" in ret else None),
            "merge_skipped": (bool(ret["mergeSkipped"]) if ret and "mergeSkipped" in ret else None),
            "return_source": src, "output_file": _resolved_output(nt.get("output_file"), tasks_dirs),
            "agent_count": wrapper.get("agentCount") if wrapper else None,
        })

    gpt = []
    for u in bash:
        # ⛔ 한 명령의 호출을 **모두** 센다(F-335 ⑪) — 첫 호출만 보면 `( A … ) & ( B … ) & wait` 의 B 가 계수 · 배너 대조에서 빠진다.
        #    완료 판정(알림 · 도구 결과)은 Bash 단위라 같은 명령의 호출들이 나눠 쓴다
        for call in gpt_calls(str(u["input"].get("command") or "")):
            out = call["out"]
            if out and "$" in out:
                # ⛔ 변수 경로는 같은 명령의 대입 · cd · $PWD 로 푼다 — 병렬 호출이 시간창 후보 2개로 미연결되던 것(plan B1 배너 1/5).
                #    풀린 경로(또는 그 스트림 로그)가 **실재할 때만** 쓴다 — 틀리게 풀면 성공 호출이 '빈 출력' 실패가 된다(review B2 실측)
                r_ = _resolve_vars(out, str(u["input"].get("command") or ""), u["cwd"])
                if "$" not in r_:
                    r_ = r_ if os.path.isabs(r_) else os.path.join(u["cwd"] or "", r_)
                    if os.path.exists(r_) or os.path.exists(r_ + ".stream.log"):
                        out = r_
            if out and not os.path.isabs(out) and "$" not in out:
                out = os.path.join(u["cwd"], out)
            nt, res = notifs.get(u["id"]) or {}, results.get(u["id"]) or {}
            done = nt.get("ts") or res.get("ts")
            if nt:   # 백그라운드 — 완료 알림의 상태·종료 코드 + 작업 출력의 GATE-PASS(래퍼는 비지 않은 출력 확인 뒤에만 찍는다)
                of = nt.get("output_file")
                if not of:
                    m2 = re.search(r"Output is being written to: (\S+)", res.get("text") or "")
                    of = m2.group(1).rstrip(".") if m2 else None
                of = _resolved_output(of, tasks_dirs)
                try:
                    with open(of, encoding="utf-8", errors="replace") as fh:
                        task_out = fh.read()
                except (OSError, TypeError):
                    task_out = ""
                ok = (nt.get("status") == "completed" and not re.search(r"exit code [1-9]", nt.get("summary") or "")
                      and "GATE-PASS" in task_out)
            else:    # 포그라운드 — 도구 결과가 오류가 아니고 래퍼의 사후 게이트 통과 표시가 있다
                ok = bool(res) and not res.get("is_error") and "GATE-PASS" in (res.get("text") or "")
            if not ok and (nt.get("status") == "completed" and not re.search(r"exit code [1-9]", nt.get("summary") or "")
                           if nt else (bool(res) and not res.get("is_error"))):
                # ⛔ 래퍼 출력을 로그 파일로 돌린 호출(`… gpt-exec.sh … > $W/gpt-da.log 2>&1`)은 GATE-PASS 가 그 파일에 있다(실측 peer C1)
                full = str(u["input"].get("command") or "")
                for tgt in call["logs"]:
                    f = _resolve_vars(tgt, full, u["cwd"])
                    if "$" in f:
                        continue
                    f = f if os.path.isabs(f) else os.path.join(u["cwd"] or "", f)
                    try:
                        with open(f, encoding="utf-8", errors="replace") as fh:
                            if "GATE-PASS" in fh.read():
                                ok = True
                                break
                    except OSError:
                        continue
            if ok and out and "$" not in out:
                try:   # ⛔ 출력 파일이 비었으면 성공이 아니다(래퍼 게이트 13 과 같은 조건)
                    ok = os.path.getsize(out) > 0
                except OSError:
                    ok = False
            real_home = bool(REAL_HOME_SKILL_RE.search(str(u["input"].get("command") or "")))
            gpt.append({"out": out, "launch": iso(u["ts"]), "done": iso(done), "wall_s": secs(u["ts"], done), "ok": ok,
                        "real_home_skill": real_home,
                        "t0": u["ts"].timestamp() if u["ts"] else None, "t1": done.timestamp() if done else None,
                        "explicit_effort": call["effort"], "eye": call["eye"]})

    agents = []   # Workflow 밖 직접 호출 — ok = 오류 없이 끝났다. 오류로 끝난 호출의 toolUseResult 는 글이라 status 가 없고, 백그라운드의 접수
    #   (async_launched)는 끝이 아니라 완료 알림이 끝이다
    for u in tool_uses:
        if u["name"] in DIRECT_AGENT_TOOLS:
            res = results.get(u["id"]) or {}
            tur = res["tur"] if isinstance(res.get("tur"), dict) else {}
            agents.append({"id": u["id"], "refused": bool(res.get("is_error") and REFUSED_RE.match(res.get("text") or "")), "type": u["input"].get("subagent_type"), "agent_id": tur.get("agentId"),
                           "ok": ((notifs.get(u["id"]) or {}).get("status") or tur.get("status")) == "completed"})

    # ⛔ 호출이 끝난 뒤 로그를 옮겼으면 옮긴 곳을 따라간다 — 실측(R-D S36 run 1): 2라운드 전에
    #    `for f in gpt-verify gpt-verify-gates; do mv $W/$f.json.stream.log $W/$f.r1.json.stream.log; done` 로 옮겨 직접 경로엔
    #    2라운드 로그만 남았고, 1라운드 두 호출이 미연결됐다. 끝난 뒤(결과 시각 ≥ t1)의 mv 만 본다 — 쓰는 중에 옮긴 것은 따라가지 않는다
    moves = [(res["ts"].timestamp(), s, d) for u in tool_uses if u["name"] == "Bash"
             for res in [results.get(u["id"])] if res and not res["is_error"] and res["ts"]
             for s, d in _mv_pairs(str(u["input"].get("command") or ""), u["cwd"])]
    for g in gpt:
        if moves and g["out"] and "$" not in g["out"] and g["t1"] is not None:
            g["log"] = _follow_moves(g["out"] + ".stream.log", g["t1"], moves)

    # 최종 산출물 기록 이벤트 — 산출물을 가리키는 도구 호출 중 **파일 mtime 에 가장 가까운** 결과 시각.
    #   ⛔ '마지막으로 가리킨 호출' 을 쓰면 쓰기 뒤의 읽기(cat·Read)가 끝점이 된다. 경로를 변수로 쓴
    #      파이썬 heredoc 도 잡으려고 basename 까지 후보로 보고, mtime 으로 쓰기를 고른다(wall 은 transcript 시계).
    py_scripts = {}   # Lead 가 Write 로 만든 .py 본문 — 곧 지워도 transcript 에 남는다
    for u in tool_uses:
        fp = str(u["input"].get("file_path") or "") if u["name"] == "Write" else ""
        if fp.endswith(".py"):
            py_scripts[os.path.normpath(fp if os.path.isabs(fp) else os.path.join(u["cwd"] or "", fp))] = str(u["input"].get("content") or "")
    # Bash heredoc 으로 만든 스크립트 — ⛔ 디스크에 **없을 때만** 대체 본문으로 쓴다(있으면 디스크가 정본) · Write 본문이 먼저다.
    #   같은 경로를 여러 번 만들었으면 호출 시각(tool_use) **이전**의 가장 최근 본문에 묶는다 — 같은 명령에서 만들고 바로 부른 것 포함
    py_heredocs = collections.defaultdict(list)
    for i, u in enumerate(tool_uses):
        if u["name"] == "Bash":
            for p, body in _heredoc_scripts(str(u["input"].get("command") or ""), u["cwd"]):
                if not os.path.isfile(p):
                    py_heredocs[p].append((u["ts"], i, body))

    def scripts_at(i, ts):
        hd = {}
        for p, xs in py_heredocs.items():
            prior = [x for x in xs if x[1] <= i and (x[0] is None or ts is None or x[0] <= ts)]
            if prior:
                hd[p] = max(prior, key=lambda x: (x[0].timestamp() if x[0] else float("-inf"), x[1]))[2]
        return {**hd, **py_scripts} if hd else py_scripts
    art = []
    for a in artifacts:
        mtime = None
        try:
            mtime = os.path.getmtime(a)
        except OSError:
            pass
        cands = []
        for i, u in enumerate(tool_uses):
            res = results.get(u["id"])
            if not res or res["is_error"] or not res["ts"]:
                continue      # ⛔ 완료되지 않았거나 실패한 호출은 '기록' 이 아니다
            hit = False
            if u["name"] in WRITE_TOOLS:
                fp = u["input"].get("file_path") or u["input"].get("notebook_path")
                hit = bool(fp) and _same_path(fp if os.path.isabs(fp) else os.path.join(u["cwd"], fp), a)
            elif u["name"] == "Bash":
                hit = _bash_writes(str(u["input"].get("command") or ""), a, u["cwd"], scripts_at(i, u["ts"]))
            if hit:
                cands.append(res["ts"])
        if not cands:
            write = None
        elif mtime is None:
            write = max(cands)
        else:
            write = min(cands, key=lambda d: abs(d.timestamp() - mtime))
        try:
            with open(a, "rb") as fh:
                data = fh.read()
            sha, size, blank = hashlib.sha256(data).hexdigest(), len(data), not data.strip()
        except OSError:
            sha, size, blank = None, None, None
        art.append({"path": a, "write": write, "mtime": mtime, "sha256": sha, "bytes": size, "blank": blank})

    start = prompts[0][0] if prompts else None
    writes = [x["write"] for x in art if x["write"]]
    end = max(writes) if len(writes) == len(art) and art else None
    deltas = [x["mtime"] - x["write"].timestamp() for x in art if x["write"] and x["mtime"] is not None]
    return {
        "bad_lines": bad,
        "format_problems": dict(fmt),
        "lead": {
            "model": models.most_common(1)[0][0] if len(models) == 1 else (None if not models else "mixed"),
            "models": dict(models), "effort": efforts.most_common(1)[0][0] if len(efforts) == 1 else
            (None if not efforts else "mixed"), "efforts": dict(efforts), "cli_versions": sorted(versions),
            "out_tok": sum((u.get("output_tokens") or 0) for u in usage_by_id.values()) if usage_by_id else None,
            "messages": len(per_id), "tool_calls": len(tool_uses), "tool_errors": tool_errors,
            "bash_arg_chars": sum(len(str(u["input"].get("command") or "")) for u in bash),
            "heredoc_targets": heredoc_targets, "inline_python": inline_py,
            "followup_prompts": sum(h["followups"] for h in heads), "advisor": len(advisor_ids),   # 세션마다 첫 발화를 뺀다
        },
        "roots": sorted(roots), "skills": sorted(skills),
        "injected": injected, "injected_paths": injected_paths,
        "prompt_sha": sha_text(prompts[0][1]) if prompts else None, "prompt": slash_prompt(prompts[0][1]) if prompts else None,
        "start": start, "end": end,
        "mtime_delta_s": round(max(deltas, key=abs), 3) if deltas and len(deltas) == len(art) else None,
        "artifacts": [dict(x, write=iso(x["write"])) for x in art],
        "workflows": workflows, "agents": agents, "gpt": gpt, "commits": commits, "cwd": start_cwd, "launcher": _launcher_calls(bash, notifs, results),
        "merge": _merge_summaries(tool_uses, results), "plan_phase2": _plan_phase2(tool_uses, results),
        "external_mcp": external_mcp(tool_uses, mcp_results),
        "external_mcp_calls": external_mcp_calls(tool_uses, mcp_results),
        "queued_followups": sum(h["queued"] for h in heads), "sessions": heads, "session_ids": {x for x in (ev.get("sessionId") for ev in evs) if isinstance(x, str) and x},
        # ⛔ Lead 작업 폴더 = **세션 시작** cwd(러너가 claude -p 를 띄운 곳). 최빈 cwd 는 잡음이다 — Lead 는 --add-dir 로 받은
        #    플러그인 폴더에 들어가 모듈 · 스크립트를 읽고 부른다(실측 review B1 repo 70:plugin 53 통과 · B2 125:128 무효 ·
        #    C1 11:129 무효). 스크립트를 더 부르는 C 가 구조적으로 무효가 되는 편향이었다. 폴더별 이벤트 수는 cwds 로 남긴다
        "cwds": dict(cwds),
    }


# ── 토큰 · 비용 자 ──────────────────────────────────────────────────
# ⛔ API 가 돌려준 usage 만 센다 — 글자 수 ÷4 추정은 쓰지 않는다. 재지 못한 값은 0 으로 메우지 않고 priced=false 와 사유로 남긴다.
#    단가(PRICES · price_for) · 캐시 쓰기 TTL 분할(cache_write_split · call_cost) · advisor 집계(TranscriptAgg · advisor_summary)는
#    fz_telemetry_report 의 정본을 쓴다 — 표를 옮겨 적으면 리포트와 원장의 비용이 갈라진다.
USAGE_KEYS = ("input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens", "output_tokens")
SPLIT_KEYS = ("ephemeral_5m_input_tokens", "ephemeral_1h_input_tokens")
CODEGRAPH_RE = re.compile(r"^mcp__(?:plugin_[^_]+_)?codegraph__")   # codegraph 도구 — 설치 방식만 다른 두 이름(mcp__x__ · mcp__plugin_y_x__)
SYNTHETIC_MODELS = tuple(m for m in ftr.EXCLUDED_MODELS if m != "?")   # 정본 제외 모델 중 합성 표지만 — "?"(모델 없음)는 실제 응답일 수 있어 뺀다
DIRECT_AGENT_TOOLS = ("Agent", "Task")   # Workflow 밖 직접 하위 에이전트 호출 — 기록은 <세션>/subagents/agent-*.jsonl
# 띄우기 전에 거부된 호출의 오류 글 — 닫힌 목록이다. 글을 읽는 까닭: 시작하지 않은 호출은 결과에 에이전트 ID 도 상태 칸도 없이 오류 글만 남긴다. 권한 거부는 이 호출의 것만 받는다(하위 에이전트가 부른 도구의 거부는 시작한 뒤의 일이다). 오류 태그(`<tool_use_error>`)만으로는 거부가 아니다 — 안의 진단을 본다. ⛔ `The user doesn't want to proceed …` 는 도는 중에 멈춘 호출에도 남아 넣지 않는다
REFUSED_RE = re.compile(r"(?:<tool_use_error>\s*)?(?:Error: )?(?:InputValidationError|No such tool available|Agent type '[^']*' not found|PreToolUse:\S+ hook error|Permission (?:to use (?:Agent|Task)\b|for this action\b).{0,80}?denied)")


def _nat(v):
    return isinstance(v, int) and not isinstance(v, bool) and v >= 0


def _usage_ok(u):
    """네 합계 칸이 0 이상 정수이고 TTL 분할(cache_creation)이 없거나 0 이상 정수 칸뿐이다 — 빠지거나 형이 틀린 칸을 0 으로 메우지 않는다."""
    cc = u.get("cache_creation")
    return all(_nat(u.get(k)) for k in USAGE_KEYS) and (
        cc is None or (isinstance(cc, dict) and all(cc.get(k) is None or _nat(cc.get(k)) for k in SPLIT_KEYS)))


def token_usage(lead_paths, worker_dirs=(), direct_lost=None):
    """Lead transcript 여럿 + 워커 폴더(agent-*.jsonl — Workflow 폴더 · 세션의 subagents/) → 토큰 · 비용. I/O 는 파일 읽기뿐이다.

    - Important: usage 는 응답(message.id, 없으면 requestId)마다 한 번만 센다 — content block 줄 반복 · 세션 재개가 다시 쓴 줄 ·
      같은 파일을 두 번 받은 경우(realpath)를 한 번으로 접는다. 같은 응답에서는 stop_reason 이 있는 줄(최종 usage)을 고른다 — 그런
      줄이 없으면 자리 줄의 usage 를 쓰되 usage_unfinalized(priced=false)다(fz_wf_metrics 의 완결 턴 규칙과 같은 근거).
    - Important: 중복은 **전역**으로 지운다 — 정본 리포트(TranscriptAgg)는 파일 단위로 지우고 첫 줄을 쓴다(그쪽 ⛔: 전역으로 지우면
      sidechain 행이 사라진다). 여기서는 세션 여럿 · 이중 수집이 같은 응답을 두 번 세지 않게 전역으로 지우고, 워커 폴더의 파일이거나
      isSidechain 줄이면 workers 몫으로 둬 워커 행이 Lead 로 넘어가지 않게 한다. 그래서 같은 transcript 의 리포트 usd 와 다를 수 있다.
    - Important: 재지 못한 값은 0 으로 메우지 않는다 — priced=false 와 사유(unpriced_reasons)를 남긴다. 값이 없는 몫(못 읽은 파일 ·
      줄 · 형식이 틀린 usage · usage 가 없는 실제 응답 · 로그 없는 워커 폴더 · 자기 세션 subagents 폴더를 받지 않은 대화록의 직접 하위
      에이전트 · 모델 없는 응답 · 미등록 단가 · advisor usage 누락)이 있으면
      그 쪽 값(또는 usd)과 total_usd 가 null 이다. 가정이 섞인 값(분할 없는 캐시 쓰기를 1h 로 봄 — 정본 call_cost 와 같이
      cache_write_1h 에 더한다 · 분할 합 불일치 · 미완결 응답)은 숫자를 남긴다.
    - Important: direct_lost 는 기록 없는 직접 호출이 있는지 부른 쪽이 호출마다 잰 답이다(fork 안의 호출 · 띄우기 전에 거부된 호출까지 가른다). 없으면(None)
      대화록마다 자기 `subagents/` 폴더를 받았는지로 가른다.
    - Note: tools.read_result_tokens 는 언제나 null 이다 — usage 는 요청 합계라 도구 결과 하나에 토큰을 귀속할 근거가 없다.
    """
    reasons, tok_gone, usd_gone = set(), set(), set()   # tok_gone · usd_gone — 값이 없는 몫이 있는 쪽(lead · workers)
    files, sub_dirs = [("lead", p) for p in lead_paths], set()
    for d in worker_dirs:
        found = sorted(pathlib.Path(d).glob("agent-*.jsonl")) if isinstance(d, str) and os.path.isdir(d) else []
        if not found:
            reasons.add("workers_missing")   # 워커 로그가 없는 폴더(없음 · agent-*.jsonl 0건) — 0 으로 읽지 않는다
            tok_gone.add("workers")
            continue
        if os.path.basename(os.path.normpath(d)) == "subagents":   # 세션의 직접 호출 기록 폴더(fz_wf_metrics --direct 와 같은 곳)
            sub_dirs.add(os.path.realpath(d))
        files += [("workers", str(p)) for p in found]
    agg = ftr.TranscriptAgg()
    picked, tool_ids, seen_files = {}, set(), set()
    symbol_calls = 0
    direct_leads, no_usage = set(), {}   # 직접 호출이 든 Lead 대화록 실경로 · usage 없는 실제 응답 {키: 쪽}
    adv_bad = False   # 어느 줄이든 advisor iteration 칸이 깨졌다 — 정본 판독기는 요청마다 긴 목록 하나만 남겨 깨진 최종 줄을 버릴 수 있다
    for src, path in files:
        real = os.path.realpath(path)
        if real in seen_files:
            continue
        seen_files.add(real)
        try:
            evs, bad = iter_jsonl(path)
        except OSError:
            reasons.add("unreadable_files")
            tok_gone.add(src)
            continue
        if bad:
            reasons.add("unreadable_lines")   # 파싱 불가 줄에 usage 가 있었는지 모른다
            tok_gone.add(src)
        for n, ev in enumerate(evs):
            if ev.get("type") != "assistant":
                continue
            side = "workers" if src == "workers" or ev.get("isSidechain") else "lead"
            msg = ev.get("message")
            if not isinstance(msg, dict):   # 응답 줄인데 message 꼴이 다르다 — 그 응답 비용을 모른다(0 으로 메우지 않는다)
                reasons.add("usage_malformed")
                tok_gone.add(side)
                continue
            content = msg.get("content") if isinstance(msg.get("content"), list) else []
            for i, b in enumerate(content):
                if not (isinstance(b, dict) and b.get("type") == "tool_use" and isinstance(b.get("name"), str)):
                    continue
                bid = b.get("id") if isinstance(b.get("id"), str) else f"anon:{real}:{n}:{i}"
                if bid in tool_ids:   # 블록 id 로 한 번 — 줄 반복 · 재개 · 이중 수집을 접는다
                    continue
                tool_ids.add(bid)
                if wfm.is_symbol_call(b["name"]) or CODEGRAPH_RE.match(b["name"]):   # Serena 는 심볼 읽기 도구만(--mcp-audit 와 같은 정의)
                    symbol_calls += 1
                if side == "lead" and b["name"] in DIRECT_AGENT_TOOLS:
                    direct_leads.add(real)
            try:
                agg._scan_advisor(ev)   # 정본 판독기에 transcript 줄을 그대로 넘긴다(TranscriptAgg.add_file 과 같은 입력)
            except (AttributeError, TypeError):
                reasons.add("usage_malformed")
            u = msg.get("usage")
            its = u.get("iterations") if isinstance(u, dict) else None
            if (u is not None and not isinstance(u, dict)) or (its is not None and not isinstance(its, list)):
                reasons.add("usage_malformed")
                tok_gone.add(side)
                continue
            if its and any(isinstance(it, dict) and it.get("type") == "advisor_message" and not _usage_ok(it) for it in its):
                adv_bad = True   # Lead usage 는 최종 줄(stop_reason)을 고르는데 advisor 는 긴 목록을 고른다 — 줄마다 막는다
            if its and not (msg.get("id") or ev.get("requestId")) and any(isinstance(it, dict) and it.get("type") == "advisor_message" for it in its):
                adv_bad = True   # 요청 키가 없는 줄의 advisor 몫은 정본 판독기가 버린다(F-1208)
            if msg.get("model") in SYNTHETIC_MODELS:   # 합성 응답 — 요청을 보내지 않아 비용이 없다
                continue
            mid = msg.get("id") if isinstance(msg.get("id"), str) else None
            rid = ev.get("requestId") if isinstance(ev.get("requestId"), str) else None
            key, stop = mid or rid or f"anon:{real}:{n}", bool(msg.get("stop_reason"))
            if not u:   # 실제 응답인데 usage 가 없다 — 같은 키의 다른 줄에도 없으면 그 응답 비용을 모른다(0 으로 메우지 않는다)
                no_usage.setdefault(key, side)
                continue
            cur = picked.get(key)
            if cur is None:
                picked[key] = [side, msg.get("model"), stop, u]
                continue
            if side == "workers":
                cur[0] = "workers"   # 같은 응답이 Lead 파일(sidechain 줄)과 워커 파일에 함께 있으면 워커 몫이다
            if stop and not cur[2]:
                cur[1:] = [msg.get("model"), stop, u]   # 자리 줄 뒤에 온 최종 줄(stop_reason)의 usage 로 바꾼다
    sides = {s: {"messages": 0, "input": 0, "cache_read": 0, "cache_write_5m": 0, "cache_write_1h": 0, "output": 0}
             for s in ("lead", "workers")}
    micro = {"lead": 0, "workers": 0}   # 백만분의 1 달러 정수 — 응답마다 반올림해 더한다(정본 advisor_summary 와 같다)
    for side, model, stop, u in picked.values():
        s = sides[side]
        s["messages"] += 1
        if (model is not None and not isinstance(model, str)) or not _usage_ok(u):
            reasons.add("usage_malformed")
            tok_gone.add(side)
            continue
        if not stop:
            reasons.add("usage_unfinalized")   # stop_reason 줄이 없는 응답 — 스트리밍 자리 줄의 usage(output 은 자리 값일 수 있다)
        w5, w1, assumed, warn = ftr.cache_write_split(u)
        if assumed:
            reasons.add("cache_ttl_assumed")
        if warn:
            reasons.add("cache_split_mismatch")
        s["input"] += u["input_tokens"]
        s["cache_read"] += u["cache_read_input_tokens"]
        s["cache_write_5m"] += w5
        s["cache_write_1h"] += w1 + assumed
        s["output"] += u["output_tokens"]
        named = isinstance(model, str) and model != "?"   # "?" 는 정본 리포트의 모델 없음 자리표시다
        price = ftr.price_for(model) if named else None
        if price is None:
            reasons.add("unpriced_model" if named else "model_missing")   # 모델 없는 실제 응답 — 토큰은 세고 비용만 모른다
            usd_gone.add(side)
        else:
            micro[side] += int(round(ftr.call_cost(price, u)[0] * 1e6))
    for key, side in no_usage.items():
        if key not in picked:
            reasons.add("usage_missing")
            tok_gone.add(side)
    if direct_lost if direct_lost is not None else any(os.path.realpath(os.path.join(os.path.splitext(p)[0], "subagents")) not in sub_dirs for p in direct_leads):
        reasons.add("direct_subagents_unmeasured")   # Workflow 밖 직접 하위 에이전트 — 그 대화록 자기 세션의 기록(<세션>/subagents/)을 받지 않았다
        tok_gone.add("workers")
    advisor = {"calls": len(agg.adv_call_ids), "usage_seen": None, "input": None, "output": None, "usd": None}
    adv_micro = None
    try:
        if adv_bad or not all(_usage_ok(it) for iters in agg.adv_iters.values() for it in iters):
            raise ValueError("advisor iteration 칸")   # 정본 advisor_summary 는 빠진 칸을 0 으로 메운다 — 그 전에 막는다
        adv = ftr.advisor_summary(agg)
        for iters in agg.adv_iters.values():   # advisor 비용도 정본 call_cost 의 TTL 가정을 쓴다 — 가정이 섞이면 사유로 올린다
            for it in iters:
                _w5, _w1, assumed, warn = ftr.cache_write_split(it)
                if assumed:
                    reasons.add("cache_ttl_assumed")
                if warn:
                    reasons.add("cache_split_mismatch")
    except (TypeError, ValueError, AttributeError):   # iteration 칸 형이 틀렸다 — 0 으로 메우지 않는다
        adv = None
        reasons.add("usage_malformed")
    if adv is not None:
        bm = list(adv["by_model"].values())
        advisor["usage_seen"] = adv["usage_observed"]
        if adv["usage_missing"]:
            reasons.add("advisor_usage_missing")   # 호출보다 usage 가 적다(옛 기록 · iterations 누락) — advisor 몫 미측정
        else:
            advisor.update(input=sum(m.get("input", 0) for m in bm), output=sum(m.get("output", 0) for m in bm))
            if any(m.get("unpriced") for m in bm):
                reasons.add("advisor_unpriced_model")
            else:
                adv_micro = sum(m.get("cost_micro", 0) for m in bm)
                advisor["usd"] = adv_micro / 1e6
    out = {}
    for side, s in sides.items():
        if side in tok_gone:
            out[side] = dict.fromkeys(list(s) + ["usd"])   # 읽지 못한 몫이 있다 — 일부 합을 그 쪽 값으로 내지 않는다
        else:
            out[side] = dict(s, usd=None if side in usd_gone else micro[side] / 1e6)
    unknown = bool(tok_gone or usd_gone) or adv_micro is None
    out.update(advisor=advisor, tools={"symbol_calls": symbol_calls, "read_result_tokens": None},
               total_usd=None if unknown else (micro["lead"] + micro["workers"] + adv_micro) / 1e6,
               priced=not reasons, unpriced_reasons=sorted(reasons))
    return out
