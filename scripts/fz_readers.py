#!/usr/bin/env python3
# lint:no-root-anchor — 경로를 다루지 않는 순수 함수 모듈이다(형제 스크립트가 import 한다).
"""fz_readers.py — findings · 대화록 · Workflow 기록을 읽는 판독 규칙 한 곳.

왜: frontmatter 값 · 코드 울타리 · 사람 프롬프트 · journal 짝짓기를 스크립트마다 제 정규식으로 읽었다. 한 곳을 고치면
같은 칸을 읽는 다른 스크립트가 옛 경계로 읽어, 리뷰가 라운드마다 '한 칸 바깥' 입력을 새로 찾았다(class 판독만 네 번 고침).
여기 규칙을 바꾸면 모든 소비자가 함께 바뀐다. 새 판독기를 따로 만들면 `lint_readers.py` 가 막는다.

소비자: check_findings_hygiene · report_stale_findings · migrate_findings_frontmatter · eject_findings · check_release_closes ·
check_release_notes · fz_telemetry_report · fz_wf_metrics · findings_candidates · ab_ledger_transcript · fz_stop_telemetry ·
lint_recurrence · lint_contracts · gpt_kinds · check_wf_advisor_ban · floor_audit · agent_concurrency.

규칙 요지
- frontmatter: 첫 줄 `---` · 끝 = 열 0 의 `---` 줄. 값은 같은 줄만 본다(다음 줄은 값이 아니다).
  `#` 는 값 첫머리면 주석이다(YAML 과 같다). 값 안에서는 앞이 공백이고 뒤가 공백 · 줄 끝일 때만 주석이다 — `키 #해시` 의 `#` 는 값이다.
  양끝 공백을 걷고, 값 전체를 감싼 한 쌍의 따옴표를 벗긴다. 값을 그 밖으로 정규화하지 않는다(날짜 · 대소문자 그대로).
  스킬 · 에이전트 머리(folded_frontmatter)는 키 줄 뒤에 이어진 줄을 공백 하나로 잇는다 — 레지스트리 엔트리는 같은 줄만 읽는다.
- 울타리: 여는 줄 = 들여쓰기 무관 ``` · ~~~ 세 개 이상. 백틱 여는 줄의 정보 문자열에 백틱이 있으면 인라인 코드다(CommonMark).
  닫는 줄 = 같은 글자 · 같거나 긴 길이 · 뒤가 공백뿐. 안 닫히면 끝까지 안이다. 울타리 줄 자신도 안으로 친다.
- 사람 프롬프트: user 메시지(도구 결과 아님) · queued_command 첨부 중 isMeta · 압축 요약이 아니고 origin 이 없거나 kind human.
  origin 없는 꼴은 하네스 감싸개(`HARNESS_TAG`)로 시작하고 명령 인자가 없는 글을 뺀다 — 그 밖의 `<` 시작 글은 사람 글이다.
  원문과 사람이 친 글을 함께 돌려준다 —
  해시 · 중복 비교는 원문, 낱말 판정은 사람이 친 글로 한다.
- journal: 시작과 결과 · 실패를 (key, agentId) 쌍으로 적힌 순서대로 맞춘다.

Python 3.9 stdlib 전용. 입출력 없음(self-test 만 진입점 — 셀은 fz_readers_selftest.py · A/B 계측기 지문 밖).
"""
from __future__ import annotations

import collections
import re
import sys

# ── frontmatter ─────────────────────────────────────────────────────────────
KEY_LINE = re.compile(r"([A-Za-z_][\w-]*):(.*)\Z")
COMMENT = re.compile(r"\A#|[ \t]#(?:[ \t]|\Z)")
TRAILING_COMMENT = re.compile(r"[ \t]+#(?:[ \t]|\Z)")   # 닫는 따옴표 뒤 주석


def _closing_quote(v: str) -> int:
    """따옴표로 시작한 값에서 닫는 따옴표 위치(-1 = 없음). 큰따옴표는 `\\` 이스케이프를, 작은따옴표는 `''` 를 건너뛴다(YAML)."""
    q, i = v[0], 1
    while i < len(v):
        if q == '"' and v[i] == "\\":
            i += 2
            continue
        if v[i] == q:
            if q == "'" and v[i + 1:i + 2] == "'":
                i += 2
                continue
            return i
        i += 1
    return -1


def field_value(raw: str) -> str:
    """`키:` 뒤 같은 줄 글 → 값. 주석 · 양끝 공백 · 값 전체를 감싼 한 쌍의 따옴표를 걷는다(안의 이스케이프는 풀지 않는다)."""
    v = raw.strip()
    if v[:1] in ("'", '"'):
        end = _closing_quote(v)
        if end > 0 and (not v[end + 1:].strip() or TRAILING_COMMENT.match(v[end + 1:])):
            return v[1:end]
    m = COMMENT.search(v)
    if m:
        v = v[:m.start()]
    return v.strip()


def split_frontmatter(text: str):
    """문서 → (pairs, body) 또는 None(frontmatter 없음 · 닫히지 않음).

    - pairs: [(키, 값, 줄 번호)] — 줄 번호는 문서 1부터. 같은 키가 두 번이면 둘 다 담는다(중복은 소비자가 판정한다).
    - body: 닫는 `---` 다음 줄부터의 글.
    """
    got = _scan(text)
    if got is None:
        return None
    pairs, lines, i = got
    return pairs, "\n".join(lines[i + 1:])


def _scan(text: str):
    """(pairs, 줄 목록, 닫는 줄 번호 0부터) 또는 None — split_frontmatter · frontmatter_close 가 같은 닫는 줄 규칙을 쓴다."""
    lines = text.split("\n")
    if not lines or lines[0].rstrip() != "---":
        return None
    pairs = []
    for i in range(1, len(lines)):
        line = lines[i].rstrip("\r")
        if line.rstrip() == "---":
            return pairs, lines, i
        m = KEY_LINE.match(line)
        if m:
            pairs.append((m.group(1), field_value(m.group(2)), i + 1))
    return None


def frontmatter_close(text: str):
    """닫는 `---` 줄의 (시작, 다음 줄 시작) 글자 위치 또는 None — 그 줄 앞에 키를 끼우거나 본문 위치를 셀 때 쓴다."""
    got = _scan(text)
    if got is None:
        return None
    _, lines, i = got
    start = sum(len(ln) + 1 for ln in lines[:i])
    return start, min(start + len(lines[i]) + 1, len(text))


def frontmatter_pairs(text: str):
    got = split_frontmatter(text)
    return got[0] if got else None


def frontmatter(text: str):
    """문서 → {키: 값} 또는 None. 같은 키는 첫 값."""
    pairs = frontmatter_pairs(text)
    if pairs is None:
        return None
    out = {}
    for k, v, _ in pairs:
        out.setdefault(k, v)
    return out


def frontmatter_body(text: str) -> str:
    """frontmatter 다음 본문 — frontmatter 가 없거나 닫히지 않으면 ""."""
    got = split_frontmatter(text)
    return got[1] if got else ""


NESTED_LINE = re.compile(r" {2,}([A-Za-z_][\w-]*):(.*)\Z")
BLOCK_SCALAR = re.compile(r"[|>][+-]?[1-9]?[+-]?\Z")


def folded_frontmatter(text: str):
    """스킬 · 에이전트 머리 → (칸, metadata 하위 칸) 또는 None(머리 없음 · 닫히지 않음).

    경계 · 키 줄 · 같은 줄 값은 frontmatter 와 같은 규칙이다. 키 줄 뒤에 이어진 비지 않은 줄(키 줄이 아닌 것)을 공백 하나로
    잇는다 — YAML `>-` · `|` 접기 · 목록 줄(지시자는 값에 남는다). `metadata:` 아래 두 칸 이상 들여 쓴 `키:` 줄은 하위 칸이다.
    같은 키는 첫 값(frontmatter 와 같다) — 뒤 키 줄과 그 이어진 줄은 버린다. 주석 줄(`#` 로 시작)은 값이 아니다 —
    블록 스칼라(`|` · `>`) 아래 들여 쓴 줄만 값이다.
    ⛔ 레지스트리 엔트리는 같은 줄 값만 읽는다(frontmatter) — 이 접기는 스킬 · 에이전트 머리 전용이다.
    ⛔ 에이전트 `tools:` 는 키 줄에 적는다 — 같은 줄만 읽는 소비자와 답이 같도록(lint_contracts #7 이 막는다).
    """
    got = _scan(text)
    if got is None:
        return None
    _, lines, end = got
    out, nested, key, nkey, block = {}, {}, None, None, False
    for line in lines[1:end]:
        line = line.rstrip("\r")
        m = KEY_LINE.match(line)
        sub = NESTED_LINE.match(line) if key == "metadata" else None
        if m:
            key, nkey = m.group(1), None
            if key in out:
                key = None
            else:
                out[key] = field_value(m.group(2))
                block = bool(BLOCK_SCALAR.match(out[key]))
        elif sub:
            nkey = sub.group(1)
            nested[nkey] = field_value(sub.group(2))
            block = bool(BLOCK_SCALAR.match(nested[nkey]))
        elif line.lstrip().startswith("#") and not (block and line[:1] in " \t"):
            continue
        elif key == "metadata" and nkey and line.strip():
            nested[nkey] += " " + line.strip()
        elif key and line.strip():
            out[key] += " " + line.strip()
    return out, nested


def value_written(raw: str) -> bool:
    """`키:` 뒤 같은 줄 원문에 값이 적혔는가 — 빈 칸 · 주석만은 아니고, 따옴표로 적은 빈 값(`""`)은 적은 값이다."""
    return bool(field_value(raw)) or raw.strip()[:1] in ('"', "'")


def value_blank(value) -> bool:
    """판독한 값이 비었는가 — 칸 없음(None) · 빈 값 · 따옴표 안 공백만."""
    return not (value or "").strip()


# ── 코드 울타리 ─────────────────────────────────────────────────────────────
FENCE_LINE = re.compile(r"^[ \t]*(`{3,}|~{3,})(.*)$")


LIST_ITEM = re.compile(r"^[ \t]*(?:[-*+]|\d{1,9}[.)])(?:[ \t]+|$)")


def _indent(ln: str) -> int:
    return len(ln) - len(ln.lstrip(" "))


def fence_mask(lines) -> list:
    """줄 목록 → 줄마다 울타리 안인가(여닫는 줄 포함).

    울타리는 그 줄을 담은 목록 항목의 본문 칸(목록 밖이면 0칸)에서 세 칸 안쪽으로 들여쓴 줄만 연다 — 목록 밖 네 칸 이상 들여쓴
    백틱 줄은 들여쓴 코드다(F-1054 · CommonMark 0.31 § fenced code blocks). 닫는 줄도 연 자리에서 세 칸 안쪽이어야 한다 — 열린
    울타리 안 들여쓴 백틱 줄은 닫지 않는다. 목록 칸은 빈 줄이 아닌 줄의 들여쓰기가 항목 본문 칸보다 얕아지면 끝난다(게으른 이어짐은
    목록 끝으로 읽는다 · 탭은 네 칸).
    """
    out, fence, base, items = [], None, 0, []
    for raw in lines:
        ln = raw.expandtabs(4)
        ind, m = _indent(ln), FENCE_LINE.match(ln)
        if fence is not None:
            if m and m.group(1)[0] == fence[0] and len(m.group(1)) >= len(fence) and not m.group(2).strip() and ind <= base + 3:
                fence = None
            out.append(True)
            continue
        if ln.strip():
            while items and ind < items[-1]:
                items.pop()
        box = items[-1] if items else 0
        li = LIST_ITEM.match(ln) if ind - box <= 3 else None
        if li:
            items.append(len(li.group(0)) if li.group(0)[-1] in " \t" else len(li.group(0)) + 1)
        elif m and ind - box <= 3 and not (m.group(1)[0] == "`" and "`" in m.group(2)):
            fence, base = m.group(1), box
            out.append(True)
            continue
        out.append(False)
    return out


def outside_fences(text: str) -> str:
    """울타리 안 줄을 빈 줄로 바꾼 글 — 줄 수 · 줄 번호는 그대로다."""
    lines = text.split("\n")
    return "\n".join("" if inside else ln for ln, inside in zip(lines, fence_mask(lines)))


def unfenced_lines(text: str):
    """(줄 번호, 줄) — 울타리 밖 줄만. 줄 번호는 1부터(splitlines 기준)."""
    lines = text.splitlines()
    return [(n, ln) for n, (ln, inside) in enumerate(zip(lines, fence_mask(lines)), 1) if not inside]


# ── 사람 프롬프트 ───────────────────────────────────────────────────────────
# 비용을 이유로 지적을 닫는 말(정본 modules/mode-gate.md § 지적 닫기) — 지적이 틀렸다는 근거가 아니라 사용자가 정할 일이다
COST_EXCUSE = re.compile(r"범위\s*(?:밖|외)|스코프\s*(?:밖|외)|out[- ]of[- ]scope|(?:변경|수정|파급|영향)\S*\s*(?:너무\s*)?(?:커(?:서|져|졌|질|집|진|지|요|짐|[^가-힣]|$)|크(?:다|고|며|므로|니|기 때문|지만)|큼|큽|큰\s*(?:편|변경|수정)|넓(?:다|어|고|은|음))|별도\s*(?:PR|티켓|작업)|후속\s*(?:PR|티켓|작업|으로)"
                         r"|공개\s*(?:표면|API|인터페이스)\S*\s*(?:라서|이라|이므로|때문|바꿔야|바뀌|바꾸|변경|건드)|(?:public|open)\s*(?:API|표면)?\s*(?:라서|이라|이므로|때문)", re.I)
TICKET = re.compile(r"(?<![\w-])([A-Z][A-Z0-9]*)-\d{2,}\b")   # 이미 다른 곳으로 넘어간 일의 이름표


def cost_excuse(text: str):
    """닫은 사유가 비용뿐이면 그 말 · 아니면 None. 넘긴 티켓이 적혀 있으면 닫힌 일이다."""
    m = COST_EXCUSE.search(text or "")
    if not m:
        return None
    from leak_rules import KEY_OK, KEY_RESERVED_ONLY   # 여기서만 싣는다 — 이 모듈은 종료 훅도 부른다
    other = {"F"} | KEY_OK | KEY_RESERVED_ONLY   # 표준 번호 · fz 자신의 지적 id 는 넘긴 티켓이 아니다
    return None if any(k not in other for k in TICKET.findall(text)) else m.group(0)


SKILL_BASE = "Base directory for this skill"   # 옛 꼴 CLI 의 스킬 본문 주입 — isMeta 없이 user 메시지로 왔다(2026-09 A/B 대화록 실측)
PASTED = re.compile(r"<pasted_content\b[^>]*>.*?</pasted_content\b[^>]*>", re.S)   # 닫는 태그에도 id 가 붙는다(`</pasted_content id="…">`)
COMMAND_ARGS = re.compile(r"<command-args>(.*?)</command-args>", re.S)
# 하네스가 user 메시지로 쓰는 감싸개 — 실측(로컬 명령 출력 · `!` 셸 입출력 · 팀원 글)과 같은 계열 · 명령 감싸개 · 작업 알림 ·
# 시스템 알림. A/B 대화록의 user 줄엔 origin 이 없다 — `<` 로 시작하는 글 전부를 빼면 `<` 로 시작하는 과제 프롬프트가 사라진다.
HARNESS_TAG = re.compile(r"<(?:local-command-[\w-]+|bash-[\w-]+|command-[\w-]+|teammate-message|task-notification|system-reminder)\b")


def message_text(content) -> str:
    """메시지 content(문자열 · 블록 목록) → 글. 목록은 text 블록만 줄바꿈으로 잇는다."""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "\n".join(str(b.get("text") or "") for b in content if isinstance(b, dict) and b.get("type") == "text")
    return ""


def typed_text(raw: str) -> str:
    """사람이 친 글만 — 붙여 넣은 블록을 **먼저** 걷고, 슬래시 명령이면 `<command-args>` 안, 하네스 감싸개로 시작하면 "".
    순서가 거꾸로면 블록 안에 인용된 `<command-args>` 를 명령 인자로 읽거나 명령 인자 안의 붙여 넣은 낱말을 센다."""
    text = PASTED.sub("", raw)
    m = COMMAND_ARGS.search(text)
    if m:
        return m.group(1)
    return "" if HARNESS_TAG.match(text.lstrip()) else text


def is_tool_result(content) -> bool:
    return isinstance(content, list) and any(isinstance(b, dict) and b.get("type") == "tool_result" for b in content)


def human_prompt(ev):
    """대화록 한 줄(dict) → (원문, 사람이 친 글) 또는 None.

    user 메시지와 queued_command 첨부(모델이 일하는 중에 친 프롬프트)를 본다. 작업 알림 · 하위 에이전트 보고(peer)도
    같은 두 꼴로 오므로 origin 으로 가른다. 사람이 친 글이 "" 여도(인자 없는 슬래시 명령 · 붙여 넣기만) 사람 턴이다.
    """
    if not isinstance(ev, dict):
        return None
    kind = ev.get("type")
    if kind == "user":
        if ev.get("isMeta") or ev.get("isCompactSummary"):
            return None
        msg = ev.get("message")
        content = msg.get("content") if isinstance(msg, dict) else None
        if is_tool_result(content):
            return None
        obj, raw = ev, message_text(content)
    elif kind == "attachment":
        obj = ev.get("attachment")
        if not isinstance(obj, dict) or obj.get("type") != "queued_command" or obj.get("isMeta"):
            return None
        raw = message_text(obj.get("prompt"))
    else:
        return None
    origin = obj.get("origin")
    if origin is not None and not (isinstance(origin, dict) and origin.get("kind") == "human"):
        return None
    if not raw.strip():
        return None
    if origin is None:
        rest = PASTED.sub("", raw).lstrip()
        if HARNESS_TAG.match(rest) and not COMMAND_ARGS.search(rest) or rest.startswith(SKILL_BASE):
            return None
    return raw, typed_text(raw)


# ── 셸 명령 비교 키 ─────────────────────────────────────────────────────────
QUOTED = re.compile(r"['\"`\\]")


def squash_command(cmd: str) -> str:
    """셸 명령 비교 키 — 줄마다 가로 공백만 하나로 줄이고 빈 줄을 뺀다. 줄바꿈은 명령 구분자라 남긴다.
    따옴표 · 백슬래시가 하나라도 든 명령은 그대로 비교한다 — 그 공백은 인자를 가를 수 있고(`echo "a  b"`),
    여러 줄 인용의 가운데 줄 · 줄 끝 이스케이프 공백은 그 줄만 보고는 인용 안인지 모른다."""
    if QUOTED.search(cmd):
        return cmd
    return "\n".join(" ".join(ln.split()) for ln in cmd.splitlines() if ln.strip())


# ── Workflow journal 짝짓기 ─────────────────────────────────────────────────
def journal_order(events):
    """[(종류, key, agentId)] 를 적힌 순서로 따라가 (미반환 수, 순서 결손 사유 목록).
    시작과 결과 · 실패를 (key, agentId) 쌍으로 맞춘다 — agentId 집합의 차는 key 가 다른 결과 · 시작보다 앞선 결과 ·
    재시도의 앞 시도 결과가 지금 시도의 미반환을 가린다."""
    started, bad = collections.Counter(), []
    for kind, key, aid in events:
        if kind not in ("started", "result", "failed"):
            continue
        if not isinstance(key, str) or not isinstance(aid, str):   # 손상 줄 — 짝짓지 않는다(목록 key 는 해시 불가 · None 끼리는 거짓 짝)
            bad.append(f"{kind} 줄의 key · agentId 를 읽지 못했다({type(key).__name__} · {type(aid).__name__})")
            continue
        if kind == "started":
            started[(key, aid)] += 1
        elif started[(key, aid)] > 0:
            started[(key, aid)] -= 1
        else:
            bad.append(f"{aid} 의 {kind}(key {key}) 앞에 같은 key 의 시작이 없다")
    return sum(started.values()), bad


if __name__ == "__main__":
    if sys.argv[1:] == ["--self-test"]:
        import fz_readers_selftest   # 셀은 형제 모듈 — A/B 계측기 지문(INSTRUMENTS)은 이 파일만 해시한다
        sys.exit(fz_readers_selftest.self_test())
    print("사용: fz_readers.py --self-test (모듈 — 형제 스크립트가 import 한다)", file=sys.stderr)
    sys.exit(2)
