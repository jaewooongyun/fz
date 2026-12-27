#!/usr/bin/env python3
"""fz-findings 레지스트리 불변식 검사.

README §0 이 불변식을 이 폴더의 존재 이유로 못 박는다 — *"entries/ 에 있는 것 = 아직 반영되지
않은 것. 예외 없음"*. 그런데 실측(2026-09-17)에서 넷이 깨져 있었다:
`status: resolved` 3건 잔존 · 중복 ID 11쌍 · archive 번호 재사용 3건 · 등재율 33%.

⛔ 읽기 실패와 빈 분모를 **거부**한다 — 디렉토리 누락이 "위반 0건" 으로 위장되면 이 검사기가
스스로 fail-open 이 된다(F-216 계통).

기본 모드가 F-373 축까지 본다(E1-7 승격 — 전에는 `--strict` 전용) — 고아 행 · 등재율 100% · status 줄 · 대기열 절 밖 행 ·
링크 없는 대기열 행(F-771) · APPLIED/live 번호 충돌 · title·H1·본문 중복 · 펜스 밖 INDEX 덤프. 축 정의는 `_strict_axes`. `--strict` 는 같은 판정에 id ↔ 파일 이름 번호 어긋남(live · .archive) 하나만 위반으로 더한다(기본 모드는 보고 줄만).
배출 감사 `eject_findings.py --audit ROOT` 가 같은 ROOT 에 이 기본 모드를 부른다(실 레지스트리 소비자).

exit 0  불변식 충족
exit 1  위반 — 건수는 출력 참조
exit 2  UNRUN — 레지스트리 부재·빈 분모 등 판정 불가. ⛔ 통과로 읽지 않는다
"""
# lint:no-root-anchor — 대상 레지스트리를 --root 인자로 받는 외부 검사기다
from __future__ import annotations

import argparse
import datetime
import pathlib
import re
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import fz_readers  # noqa: E402 — 형제 모듈(frontmatter · 울타리 · 사람 글 판독의 한 곳)

OK, VIOLATION, UNRUN = 0, 1, 2
# ⛔ 캡처에 접미 문자를 포함한다 — `F-123a` 를 `F-123` 으로 접으면 서로 다른 발견이 중복으로
#    보이고, INDEX 대조에서도 키가 어긋난다(이전 판은 `i[:5]` 로 잘라 맞추고 있었다).
SLUG = re.compile(r"^(F-\d{3,}[a-z]?)-[a-z0-9-]+$")
# INDEX 등재 판정 단위 = 표 행(규약 8). 산문 언급은 등재가 아니다.
# ⛔ 이름·뜻(문서 어디서든 첫 칸이 ID 인 표 행)을 바꾸지 않는다 — `eject_findings.py` 가 importlib 로 빌려
#    문서 전체에서 배출분 행을 지운다. 절 구분은 `index_rows` · `queue_rows` 가 이 위에 얹는다.
IDX_ROW = re.compile(r"^\|\s*\*{0,2}(F-\d{3,}[a-z]?)\*{0,2}\s*\|", re.M)
# F-771 — 대기열 행의 엔트리 링크(`[F-NNN](entries/F-NNN-<slug>.md)` · `./entries/` 허용). 링크가 없는 행은 배출 · prune 이
#   slug 로 짝짓지 못해 배출 뒤 고아로 남는다 — 쓰는 시점(기본 모드)에 위반으로 센다
ROW_ENTRY_LINK = re.compile(r"\]\((?:\./)?entries/((F-\d{3,}[a-z]?)-[^)\s/]+)\.md\)")   # (slug, ID) — slug 문자 집합은 배출 INDEX_LINK 와 같다
QUEUE_HEAD = re.compile(r"^##\s+대기열(\s|$)")
SECTION_HEAD = re.compile(r"^#{1,2}\s")       # 대기열 절은 다음 `#`·`##` 제목에서 끝난다(`###` 는 안쪽)
DUMP_LINE = re.compile(r"^(=== |\d+:\| F-\d{3,})")
H1_ID = re.compile(r"^F-\d{3,}[a-z]?\s*[—·:\-]*\s*")
SHINGLE_MIN, CONTAIN_MIN = 40, 0.8            # 본문 근접 중복: 4-gram ≥40 개 · 포함도 ≥0.8 (M1 실측 오탐 0)
CANON_STATUS = {"open", "proposed"}
# ⛔ `p_id` 는 **선택** 필드다(A5 계약) — 없는 것은 위반이 아니라 *미분류* 다.
#    형식은 실측 규약 `P{tier}-{letter}` 를 따른다(`P1-B`·`P2-A` — slug 가 아니다).
P_ID_OK = re.compile(r"^P[0-9]-[A-Z]$")
# 측정 필드(README §4 — 2026-10-29). 셋 다 선택 필드다 — 없는 것은 위반이 아니다.
AXES = {"tool", "measure", "review", "reasoning", "false-green", "plan", "not-fired", "doc", "registry", "works"}
RECURS_ID = re.compile(r"\[?\s*(F-\d{3,}[a-z]?)")   # `recurs_of:` 값(`F-NNN` · `[F-NNN, …]`)의 첫 ID
# S3 — owner 어휘(레지스트리 README §4 표 정본). 없음 = 플러그인. 표 밖 값(self · plugin · fz-plugin …)은 보고 줄을 늘 내고
#   `--strict` 에서만 위반이다(id 어긋남과 같은 처리 — 다른 설치자 레지스트리 갱신 경로). `--new-entry` 는 표 밖 값을 거부한다
OWNER_VOCAB = frozenset({"wave-kit", "local-hooks", "user-claude-md", "memory", "cc"})
OWNER_PREFIX = "project-claude-md:"
OWNER_HELP = "README §4 표: (없음 = 플러그인) · wave-kit · local-hooks · user-claude-md · project-claude-md:<프로젝트> · memory · cc"


def owner_ok(value) -> bool:
    v = str(value or "").strip()
    return v in OWNER_VOCAB or (v.startswith(OWNER_PREFIX) and len(v) > len(OWNER_PREFIX))
# INDEX 한 줄이 자기 title 보다 남의 title 에 가까운가(F-449). 2026-10-29 실 레지스트리 교정 전 7행 · 뒤 0행에서 정한 값.
ONELINER_OTHER_MIN, ONELINER_MARGIN, ONELINER_HEAD = 0.6, 0.15, 120
# 배출 축(README §4 applied · applied_ref · distinct_cause). 셋 다 선택 필드다.
# ⛔ 이 축들은 [WARN] · [INFO] 표지 줄만 낸다 — 위반 계수와 exit 를 바꾸지 않는다(기존 레지스트리 일괄 위반 방지).
ISO_DAY_HEAD = re.compile(r"\d{4}-\d{2}-\d{2}")   # `date:` 값 앞머리의 날짜 — 클래스 불일치 계수의 기준일
# 재발 사슬 관측이 이만큼 쌓이고 live 가 남았으면 apply-now 후보로 낸다(F-071 — 관측 3개든 1개든 대기열의 같은 줄에 있었다)
APPLY_NOW_MIN = 3
RECURS_ALIGN_FROM = "2026-11-08"   # 이날부터 쓴 엔트리만 클래스 불일치를 WARN 으로 센다 — 그 전은 INFO
PROMOTED_MARK = "✅ **승격 완료"
OBS_ID = re.compile(r"\bF-\d{3,}[a-z]?\b")
# 재관측 모순 · 일괄 판정 문구(S9) — 표지 줄만 낸다. 열어 둠 처분 줄은 `## 다음 판 판정` 절의 `- 열어 둠: 사유` 꼴이다
REOBS_HEAD = re.compile(r"^#{2,3}\s*재관측\b", re.M)
OPEN_DISP = re.compile(r"^- 열어 둠:\s*(.+?)\s*$", re.M)
NO_OBS = re.compile(r"관측이 없다|관측 없음|관측이 없었다")
BOILER_MIN = 5   # 같은 열어 둠 사유가 이만큼이면 엔트리마다 판정하지 않고 일괄로 적은 흔적이다(round 2: 28건이 한 문구)
# 출구 축(README §0 — live 엔트리마다 조건 · 기한 · 소유자). 기한 계산은 `report_stale_findings.deadline_of` 한 곳이다
# frontmatter id ↔ 파일 이름 번호(`SLUG` 의 ID · 접미 포함) — 어긋남은 `--strict` 에서만 위반이다(기본 모드는 보고 줄만)
# gap_type 값 표 — 정본은 레지스트리 README §4 표이고 이것은 그 사본이다(동기화 검사 없음 · README 표를 바꾸면 여기도 고친다).
# 표 밖 값은 [INFO] 로만 센다 — 위반 아님 · exit 무관
GAP_TYPES = {"absent", "scope-gap", "not-fired", "tradeoff", "overcost", "low-yield", "false-block", "conflict", "misplaced",
             "serial", "undiscoverable", "stale-premise"}



class Unreadable(Exception):
    """파일을 읽지 못했다 — **없는 것과 다른 축**이므로 UNRUN 으로 올린다."""


def read_or_raise(path: pathlib.Path) -> str:
    """⛔ `OSError` 만 잡으면 안 된다 — 깨진 바이트는 `UnicodeDecodeError`(ValueError 계열)로
    나오고 그대로 전파돼 UNRUN 조차 내지 못한다 [외부: fz-gpt validate r2 #4].
    """
    try:
        return path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as e:
        raise Unreadable(f"{path.name}: {type(e).__name__}: {e}") from e


def list_md(d: pathlib.Path):
    """디렉토리의 `*.md` 목록. ⛔ 열거 실패를 **빈 목록과 구분**한다 — 못 세는 것과
    셀 게 없는 것은 다르다. 구분하지 않으면 권한 오류가 '위반 0건' 으로 둔갑한다
    [외부: fz-gpt validate r2 새 이슈 major].
    """
    if not d.is_dir():
        return []
    try:
        # ⛔ `glob` 을 쓰지 않는다 — 실측: 권한 없는 디렉토리에서 **예외 없이 빈 목록**을 낸다
        #    (Python 3.9.6 확인). `iterdir`·`listdir`·`scandir` 는 PermissionError 를 던진다.
        #    glob 로 열거하면 이 함수의 try/except 는 영원히 발동하지 않는다
        #    [외부: fz-gpt validate r3 — 내 fixture 가 glob 을 갈아끼워 없는 경로를 검사했다].
        return sorted(q for q in d.iterdir() if q.suffix == ".md")
    except OSError as e:
        raise Unreadable(f"{d.name}/ 열거 실패: {type(e).__name__}: {e}") from e


def index_rows(text: str):
    """INDEX 의 표 행(`IDX_ROW`) — 펜스 밖 줄만. 반환 [(줄 번호, ID, 속한 절 제목 | None, 대기열 절 안인가)].

    ⛔ 펜스 안 줄은 제목도 행도 아니다 — `## 다음 ID` 의 bash 예시처럼 코드 블록 속 `#`·`|` 를 읽으면 절이 갈린다.
    """
    out, sec, inq = [], None, False
    for n, line in fz_readers.unfenced_lines(text):   # 여닫는 줄 · 안쪽 줄은 빠진다(CommonMark — 같은 글자 · 같거나 긴 닫는 줄)
        if SECTION_HEAD.match(line):
            sec, inq = line.strip(), bool(QUEUE_HEAD.match(line))
            continue
        m = IDX_ROW.match(line)
        if m:
            out.append((n, m.group(1), sec, inq))
    return out


def queue_rows(text: str):
    """`## 대기열` 절 안 표 행의 ID 목록(문서 순서) — 등재 판정 단위."""
    return [i for _, i, _, q in index_rows(text) if q]


def _eject_module():
    """`eject_findings.py` 를 importlib 로 읽는다 — APPLIED 대장 행 규칙(`applied_records`)을 여기서 다시 짜지 않는다.

    ⛔ 모듈 최상위에서 import 하지 않는다 — 배출도 이 파일을 importlib 로 읽어서 양쪽이 최상위에서 부르면 순환이다.
    ⛔ INDEX 용 `IDX_ROW`(첫 칸 ID)로 APPLIED 를 읽으면 배출 4열 행(버전이 먼저)과 레거시 행(날짜가 먼저)이
       모두 0건이 되어 '충돌 0' 거짓 음성이 난다(EC-14).
    """
    import importlib.util
    path = pathlib.Path(__file__).resolve().parent / "eject_findings.py"
    spec = importlib.util.spec_from_file_location("fz_findings_eject", path)
    if spec is None or spec.loader is None:
        raise ImportError(f"모듈 명세를 만들지 못했다 ({path})")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _stale_module():
    """`report_stale_findings.py` 를 importlib 로 읽는다 — 기한 계산(`deadline_of` · `DEFAULT_DAYS`)을 여기서 다시 짜지 않는다.

    ⛔ 두 CLI 가 같은 엔트리에 다른 기한을 내면 '기한 지남' 과 stale 목록이 갈린다 — 계산은 저쪽 한 곳이다(`_eject_module` 과 같은 꼴).
    """
    import importlib.util
    path = pathlib.Path(__file__).resolve().parent / "report_stale_findings.py"
    spec = importlib.util.spec_from_file_location("fz_findings_stale", path)
    if spec is None or spec.loader is None:
        raise ImportError(f"모듈 명세를 만들지 못했다 ({path})")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def exit_gaps(text: str, st, days: int):
    """출구 정의(README §0) 한 곳 — (어긴 요소 목록, 기한, 기한 출처). 빈 목록이면 출구 있음.

    ① frontmatter `exit_condition:` 이 비지 않았다 ② 기한을 계산할 수 있다(`st.deadline_of` — st 는 report_stale_findings 모듈)
    ③ `owner:` 가 없으면 플러그인 소유 · 있으면 비지 않은 값. 위생 출구 축과 배출 `--new-entry` 가 같이 쓴다.
    """
    fm = fz_readers.frontmatter(text) or {}   # 값 = 주석 · 따옴표를 걷은 것 — 공백 · `""` · `# TODO` 만 있으면 빈 값
    why = []
    if fz_readers.value_blank(fm.get("exit_condition")):   # 따옴표 안 공백만도 빈 값
        why.append("조건(exit_condition)")
    due, src = st.deadline_of(text, days)
    if due is None:
        why.append({"deadline-invalid": "기한(deadline 형식 틀림)", "clock-invalid": "기한(date · last_observed 형식 틀림)",
                    "recheck-invalid": "기한(recheck_on 은 class obsolescence 전용 · 꼴 model-generation/<공급자>/<기준>)"}
                   .get(src, "기한(date · last_observed · deadline 없음)"))
    if "owner" in fm and fz_readers.value_blank(fm["owner"]):
        why.append("소유자(owner: 빈 값)")
    return why, due, src


def _exit_axis(texts: dict, days, today: datetime.date):
    """출구 축 — live 엔트리마다 ① `exit_condition:` 이 비지 않았다 ② 기한을 계산할 수 있다(`deadline:` 이 날짜이거나 시계가 있다)
    ③ 소유자가 정해진다(`owner:` 없음 = 플러그인 · 있으면 비지 않은 값). 하나라도 어기면 출구 없음.

    반환 (출구 없음 수 | None, 미판정 사유 목록). None = 기한 계산기를 읽지 못해 축을 판정하지 못했다(위반 0 으로 읽지 않는다).
    기한 지남은 [INFO] 표지 줄이다 — 판정(exit)은 정기 처분(README §1)이 사람에게 묻는 일이라 위반으로 세지 않는다.
    """
    try:
        st = _stale_module()
        days = st.DEFAULT_DAYS if days is None else days
        if not (isinstance(days, int) and callable(getattr(st, "deadline_of", None))):    # 계약이 빠진 모듈도 읽지 못한 것이다 — 판정 중 트레이스백(rc 1 = 위반)이 되지 않게
            raise AttributeError("정수 DEFAULT_DAYS · deadline_of 가 없다")
    except Exception as e:      # 모듈 고장은 축 미판정이다
        print(f"  [--strict] 출구 없는 엔트리: 미판정 (report_stale_findings.py 를 읽지 못했다 — {type(e).__name__}: {e})")
        return None, [f"기한 계산기(report_stale_findings.deadline_of)를 읽지 못했다 — {type(e).__name__}: {e}"]
    missing, over = [], []
    lack = {"조건": 0, "기한": 0, "소유자": 0}
    for d in sorted(texts):
        why, due, src = exit_gaps(texts[d], st, days)
        for w in why:
            lack[w.split("(", 1)[0]] += 1
        if due is not None and today > due:
            over.append(f"{d}: 기한 {due} ({src}) · 지남 {(today - due).days}일")
        if why:
            missing.append(f"{d}: {' · '.join(why)}")
    print(f"  [--strict] 출구 없는 엔트리: {len(missing)}")
    for x in missing[:10]:
        print(f"      {x}")
    if len(missing) > 10:
        print(f"      … 외 {len(missing) - 10}건")
    print(f"  [INFO] 출구 없음 내역: 조건 {lack['조건']} · 기한 {lack['기한']} · 소유자 {lack['소유자']}")
    print(f"  [INFO] 기한 지남: {len(over)} (기한 = deadline: 또는 시계+{days}일 · 기준일 {today})")
    for x in over[:10]:
        print(f"      [INFO] {x}")
    if len(over) > 10:
        print(f"      [INFO] … 외 {len(over) - 10}건")
    return len(missing), []


# 엔트리 본문에 남은 작성 명령(F-456) — heredoc 으로 엔트리를 쓴 셸 명령의 꼬리(`EOF` · `echo "기록 …"` · `wc -l "$F"`)가 본문이 됐다
# 종결자 없이 본문 중간에 낀 쓰기 명령도 같다 — 펜스 밖 줄이 셸 쓰기 명령으로 시작하면 잔재다. 이 서명은 정리 전 레지스트리에서
# 118줄(92 파일)을 잡고 정리 뒤에는 0 이다(정상 산문을 잡지 않는다 — 2026-11-01 실측)
WRITER_LINE = re.compile(r"""^(?:echo "(?:기록|✅|F-\d)|wc -l |cat >>? |python3? - <<|python3? -c |(?:mv|cp) "?\$|ls (?:-\S+ )?["$/].*\||"""
                         r"""cd (?:/|~|\$)|[A-Z]{1,3}=(?:/|~|\$)|tail -[nc]? ?\d+ |sed -i |printf '.*' >)""")
# heredoc 종결자(`EOF` · `MD` · `PY` · `ENTRY` · `F91_EOF` …) 바로 다음 줄이 셸 명령이면 잔재다 — 확인 출력(echo · wc · tail ·
# ls · grep)뿐 아니라 이어진 쓰기 스크립트(INDEX 를 고치는 `python3 - <<'PY'` · 다음 엔트리를 쓰는 `cat > …` · `mv` · `cd … &&`)도
# 같다. 첫 판은 종결자 `EOF` · 다음 줄 앞의 셋만 봐서 46곳을 놓쳤다(리뷰 R1)
HEREDOC_END = re.compile(r"^[A-Z][A-Z0-9_]{1,15}$")
WRITER_AFTER_EOF = re.compile(r"^(?:(?:echo|wc -l|tail|ls|cd|mv|grep)\b|cat >|python3? -(?:\s|$))")


def _writer_leak(text: str):
    """펜스 밖 첫 작성 명령 잔재 (줄 번호, 줄) — 없으면 None.

    종결자 줄은 ① 빈 줄만 사이에 두고(펜스를 건너뛰지 않는 연속 줄) 셸 명령(`WRITER_AFTER_EOF`)이 이어지거나 ② 본문 끝에 홀로
    남았을 때 잔재다 — `EOF` · 빈 줄 · `cat > "$FD/F-077-…"`(다음 엔트리) 와 본문 끝의 `EOF` 가 실제 레지스트리 꼴이다(리뷰 R1).
    """
    raw = text.splitlines()
    free = list(fz_readers.unfenced_lines(text))
    for k, (n, line) in enumerate(free):
        if WRITER_LINE.match(line):
            return n, line
        if not HEREDOC_END.match(line):
            continue
        if not any(x.strip() for x in raw[n:]):       # 본문 끝은 원문 기준 — 뒤에 펜스 블록만 있는 줄은 끝이 아니다
            return n, line
        j = next((j for j in range(k + 1, len(free)) if free[j][1].strip()), None)
        if j is not None and free[j][0] == n + (j - k) and WRITER_AFTER_EOF.match(free[j][1]):
            return n, line
    return None


def _recurs(fm: dict):
    """frontmatter 사전의 `recurs_of:` 첫 ID — 없거나 ID 가 아니면 None."""
    m = RECURS_ID.match(fm.get("recurs_of") or "")
    return m.group(1) if m else None


def _doc_keys(text: str):
    """엔트리 한 편의 (frontmatter title, 정규화 H1, 본문 4-gram 집합)."""
    fm = fz_readers.frontmatter(text)
    title = (fm or {}).get("title") or ""
    body = text if fm is None else fz_readers.frontmatter_body(text)
    h1 = next((H1_ID.sub("", line[2:].strip()).strip() for _, line in fz_readers.unfenced_lines(body) if line.startswith("# ")), "")
    b2 = re.sub(r"<!--.*?-->", "", body, flags=re.S)
    b2 = re.sub(r"^# F-\d{3,}[a-z]?", "#", b2, flags=re.M)
    w = re.findall(r"\w+", b2)
    return title, h1, {tuple(w[i:i + 4]) for i in range(max(len(w) - 3, 0))}


def _same_key_pairs(keys):
    """{문서: 값} → 같은 값(빈 값 제외)을 가진 문서 쌍 목록."""
    groups = {}
    for d, k in keys.items():
        if k:
            groups.setdefault(k, []).append(d)
    return [(a, b) for v in groups.values() for i, a in enumerate(sorted(v)) for b in sorted(v)[i + 1:]]


def _strict_axes(root: pathlib.Path, texts: dict, live_slugs: set, live_ids: set, idx_rows_all, idx_text):
    """F-373 축(E1-4 에서 --strict 로 들어와 E1-7 에서 기본으로 승격). 반환 (위반 수 {축: N}, 미판정 사유 목록). 출력은 여기서 찍는다.

    ⛔ 출력의 `[--strict]` · `--strict` 표지는 이 축 묶음의 이름으로 남긴다 — 기본 모드도 같은 줄을 낸다.
       fixture(`tests/fixtures/registry/hygiene-cells/run.sh`)가 이 문자열을 고정한다.

      · 대기열 밖 — 등재는 `## 대기열` 절 안 표 행만 센다(호출자). 그 밖(다른 절 · 대기열 제목 없음)의 표 행은 위반
        (고아는 호출자가 펜스 밖 모든 표 행으로 센다 — 배출 정리 `eject_findings.py` 의 문서 전체 범위와 같다)
      · APPLIED/live 번호 충돌 — 대장 행 판정은 `eject_findings.applied_records` 를 빌린다(배출 4열 행 · 레거시
        날짜 우선 행을 둘 다 읽는다). 번호 행 ∩ live 번호 · slug 행의 번호 ∩ live 번호. APPLIED.md 부재 = 미판정
      · entries+.archive 의 frontmatter title · 번호 접두를 뗀 H1 · 본문 4-gram 포함도 중복
      · entries+.archive 의 frontmatter id ↔ 파일 이름 번호 — 키 "id 어긋남" 은 호출자가 `--strict` 일 때만 위반으로 남긴다
      · 펜스 밖 INDEX 덤프 잔재(`^=== ` · `^NN:| F-NNN`) — entries · .archive · APPLIED.md · INDEX.md
    호출자 판정: 위반이 하나라도 있으면 exit 1, 없고 미판정 축이 있으면 exit 2(줄 맨 앞 `UNRUN:`).
    texts: {"entries/<slug>": 본문} — 이미 읽은 live 엔트리. archive 본문은 여기서 읽는다.
    ⛔ 이 축들의 읽기 실패(archive 본문 · APPLIED.md)는 예외로 올리지 않고 미판정 사유로 돌려준다 — 올리면 이미 찾은
       기본 위반까지 UNRUN 으로 덮여 '가장 엄격한 모드가 가장 약한 결과' 가 된다(위반 우선).
    """
    counts, unjudged = {}, []

    def show(label, items, fmt=str, limit=10):
        print(f"  [--strict] {label}: {len(items)}")
        for x in items[:limit]:
            print(f"      {fmt(x)}")
        if len(items) > limit:
            print(f"      … 외 {len(items) - limit}건")

    # 대기열 밖 표 행
    if idx_rows_all is None:
        print("  [--strict] INDEX 대기열 밖 행: 미판정 (INDEX.md 없음)")
    else:
        outside = [r for r in idx_rows_all if not r[3]]
        if not any(QUEUE_HEAD.match(line) for _, line in fz_readers.unfenced_lines(idx_text)):
            print("  [--strict] ⛔ INDEX 에 `## 대기열` 절이 없다 — 모든 표 행이 대기열 밖이다")
        show("INDEX 대기열 밖 행(## 대기열 절 밖 표 행)", outside, lambda r: f"{r[1]} (INDEX.md:{r[0]} · 절 {r[2] or '없음'})")
        counts["대기열 밖"] = len(outside)
        lines = idx_text.splitlines()
        # ⛔ 링크의 ID 접두만 보지 않는다 — 옛 이름(slug)을 가리키는 링크도 배출이 '변형 의심' 으로 남긴다(셋째 검증 #6)
        nolink = [r for r in idx_rows_all if r[3] and r[1] in live_ids
                  and not any(sl in live_slugs and i == r[1] for sl, i in ROW_ENTRY_LINK.findall(lines[r[0] - 1]))]
        show("INDEX 링크 없는 대기열 행(live 엔트리 파일을 가리키는 `[F-NNN](entries/F-NNN-<slug>.md)` 없음 — 배출이 지우지 못한다 · F-771)", nolink,
             lambda r: f"{r[1]} (INDEX.md:{r[0]})")
        counts["링크 없는 행"] = len(nolink)

    # APPLIED/live 번호 충돌
    ap = root / "APPLIED.md"
    ej = ap_nums = None
    if not ap.is_file():
        print(f"  [--strict] APPLIED/live 번호 충돌: 미판정 (APPLIED.md 없음 — {ap})")
        unjudged.append(f"--strict 인데 APPLIED.md 가 없다 — APPLIED/live 번호 충돌 판정 불가 ({ap})")
    else:
        try:
            ej = _eject_module()
        except Exception as e:      # 모듈 고장은 축 미판정이다 — 위반 0 으로 읽지 않는다
            print(f"  [--strict] APPLIED/live 번호 충돌: 미판정 (eject_findings.py 를 읽지 못했다 — {type(e).__name__}: {e})")
            unjudged.append(f"APPLIED 대장 판정기(eject_findings.applied_records)를 읽지 못했다 — {type(e).__name__}: {e}")
        else:
            try:
                ap_slugs, ap_nums = ej.applied_records(ap)
            except (OSError, UnicodeDecodeError) as e:
                print(f"  [--strict] APPLIED/live 번호 충돌: 미판정 (APPLIED.md 를 읽지 못했다 — {type(e).__name__})")
                unjudged.append(f"APPLIED.md 를 읽지 못했다 — {type(e).__name__}: {e}")
                ap_slugs = ap_nums = None
        if ej is not None and ap_nums is not None:
            hits = sorted({f"{i}: APPLIED 번호 행(레거시) · live {i}" for i in ap_nums & live_ids}
                          | {f"{SLUG.match(s).group(1)}: APPLIED slug 행 {s} · "
                             + ("live 에 같은 slug 가 남아 있다" if s in live_slugs else "live 에 같은 번호 다른 엔트리")
                             for s in ap_slugs if SLUG.match(s) and SLUG.match(s).group(1) in live_ids})
            show("APPLIED/live 번호 충돌", hits)
            counts["APPLIED 충돌"] = len(hits)

    # title · H1 · 본문 중복 (entries + .archive)
    docs = dict(texts)
    arc = root / ".archive"
    try:
        arc_files = list_md(arc)
    except Unreadable as e:
        print(f"  [--strict] 중복 · 덤프 판정에서 .archive/ 를 뺐다 (열거 실패)")
        unjudged.append(f"archive 를 열거하지 못했다 — {e}")
        arc_files = []
    for p in arc_files:
        if SLUG.match(p.stem):
            try:
                docs[f".archive/{p.stem}"] = read_or_raise(p)
            except Unreadable as e:     # 그 문서만 빼고 나머지는 판정한다 — 빠진 문서는 미판정으로 남긴다
                print(f"  [--strict] 중복 · 덤프 판정에서 뺀 문서: .archive/{p.name} (읽지 못함)")
                unjudged.append(f"archive 본문을 읽지 못했다 — {e}")
    keys = {d: _doc_keys(t) for d, t in docs.items()}
    pair = lambda ab: f"{ab[0]} ⇄ {ab[1]}"
    t_pairs = _same_key_pairs({d: k[0] for d, k in keys.items()})
    h_pairs = _same_key_pairs({d: k[1] for d, k in keys.items()})
    b_pairs, names = [], sorted(keys)
    for i, a in enumerate(names):
        A = keys[a][2]
        if len(A) < SHINGLE_MIN:
            continue
        for b in names[i + 1:]:
            Bs = keys[b][2]
            if len(Bs) < SHINGLE_MIN:
                continue
            common = len(A & Bs)
            if common and common / min(len(A), len(Bs)) >= CONTAIN_MIN:
                b_pairs.append((a, b))
    show("title 중복(frontmatter)", t_pairs, pair)
    show("H1 중복(번호 접두 제거)", h_pairs, pair)
    show(f"본문 근접 중복(4-gram 포함도 ≥{CONTAIN_MIN})", b_pairs, pair)
    counts.update({"title 중복": len(t_pairs), "H1 중복": len(h_pairs), "본문 중복": len(b_pairs)})

    # frontmatter id ↔ 파일 이름 번호 — entries + .archive. id 줄이 없는 문서는 대조하지 않는다.
    # ⛔ 키 "id 어긋남" 은 호출자가 `--strict` 일 때만 위반으로 남긴다 — 기본 모드는 이 보고 줄만(다른 설치자 레지스트리 갱신 경로)
    id_bad = []
    for d in sorted(docs):
        im = (fz_readers.frontmatter(docs[d]) or {}).get("id")
        fid = SLUG.match(d.split("/", 1)[1]).group(1)
        if im is not None and im != fid:
            id_bad.append(f"{d}: id={im or '(빈 값)'} · 파일 이름 {fid}")
    show("id ↔ 파일 이름 번호 어긋남(live · .archive — --strict 에서만 위반)", id_bad)
    counts["id 어긋남"] = len(id_bad)

    # 측정 필드 — live 엔트리만 본다(archive 는 배출 당시 규약)
    known = {SLUG.match(d.split("/", 1)[1]).group(1) for d in docs if SLUG.match(d.split("/", 1)[1])}
    bad_axis, bad_rec, bad_canon = [], [], []
    for d in sorted(texts):
        fm = fz_readers.frontmatter(texts[d]) or {}
        a = fm.get("axis")
        if a and a not in AXES:
            bad_axis.append(f"{d}: axis={a}")
        r = _recurs(fm)
        if r and r not in known:
            bad_rec.append(f"{d}: recurs_of={r} — entries · .archive 어디에도 없다")
        c = fm.get("canonical")
        if c:
            p = c.strip("`'\"")
            if p.startswith(("/", "~")):
                bad_canon.append(f"{d}: canonical={p} — 레지스트리 밖이다(작업 폴더 정리로 함께 사라진다 · F-450)")
            elif not (root / p).exists():
                bad_canon.append(f"{d}: canonical={p} — 없다")
    show(f"axis 값 비정규({'|'.join(sorted(AXES))} 외)", bad_axis)
    show("recurs_of 대상 부재", bad_rec)
    show("canonical 정본 경로(레지스트리 밖 · 부재)", bad_canon)
    counts.update({"axis": len(bad_axis), "recurs_of": len(bad_rec), "canonical": len(bad_canon)})

    # INDEX 한 줄이 남의 엔트리를 설명한다(F-449) — 중복만 세면 혼자 틀린 행은 안 보인다
    if idx_rows_all is not None:
        import difflib
        title_of = {}
        for d in texts:
            m = SLUG.match(d.split("/", 1)[1])
            if m:
                title_of[m.group(1)] = (keys[d][0] or keys[d][1])[:ONELINER_HEAD]
        lines = idx_text.splitlines()
        wrong = []
        for n, i, _, inq in idx_rows_all:
            cells = lines[n - 1].split("|")
            if not inq or i not in title_of or len(cells) != 10:     # 한 줄 칸 안에 `|` 가 있으면 칸을 믿지 않는다
                continue
            one = cells[5].strip()[:ONELINER_HEAD]
            sm = difflib.SequenceMatcher(None, one, title_of[i])
            own = sm.ratio()
            best, best_id = 0.0, None
            for j, t in title_of.items():
                if j == i:
                    continue
                sm = difflib.SequenceMatcher(None, one, t)
                if sm.real_quick_ratio() <= ONELINER_OTHER_MIN or sm.quick_ratio() <= ONELINER_OTHER_MIN:
                    continue
                v = sm.ratio()
                if v > best:
                    best, best_id = v, j
            if best > ONELINER_OTHER_MIN and best - own > ONELINER_MARGIN:
                wrong.append(f"{i}: INDEX.md:{n} 한 줄이 {best_id} 의 title 에 가깝다({best:.2f} · 자기 {own:.2f})")
        show("INDEX 한 줄 ↔ 남의 title(F-449)", wrong)
        counts["INDEX 한 줄"] = len(wrong)

    # 펜스 밖 INDEX 덤프 잔재
    targets = dict(docs)
    if ap.is_file():
        try:
            targets["APPLIED.md"] = read_or_raise(ap)
        except Unreadable as e:
            unjudged.append(f"APPLIED.md 덤프 판정 불가 — {e}")
    if idx_text is not None:
        targets["INDEX.md"] = idx_text
    dumps = []
    for d in sorted(targets):
        lines = [(n, line) for n, line in fz_readers.unfenced_lines(targets[d]) if DUMP_LINE.match(line)]
        if lines:
            dumps.append(f"{d}: {len(lines)}줄 · 첫 줄 :{lines[0][0]} `{lines[0][1][:60]}`")
    show("펜스 밖 INDEX 덤프(^=== · ^NN:| F-NNN)", dumps)
    counts["INDEX 덤프"] = len(dumps)
    # 엔트리 본문의 작성 명령 잔재(F-456) — entries · .archive. 펜스 안 인용은 보지 않는다
    leaks = []
    for d in sorted(docs):
        hit = _writer_leak(docs[d])
        if hit:
            leaks.append(f"{d}:{hit[0]} `{hit[1][:60]}`")
    show("엔트리 본문의 작성 명령 잔재(EOF→셸 명령 · echo \"기록 · wc -l \"$F\" — F-456)", leaks)
    counts["작성 명령"] = len(leaks)
    return counts, unjudged


def promoted_evidence_ids(ledger_text: str) -> set:
    """원장 `### ` 절 가운데 승격 완료 줄이 있는 절의 `관측 #` 줄 F-ID — 승격이 끝났는데 근거가 남는 축(D-2)."""
    ids = set()
    for sec in re.split(r"^### ", ledger_text, flags=re.M)[1:]:
        if PROMOTED_MARK not in sec:
            continue
        for line in sec.splitlines():
            if line.lstrip("- ").startswith("관측 #"):
                ids.update(OBS_ID.findall(line))
    return ids


def _drain_axes(arc: pathlib.Path, texts: dict, ledger_text: str | None):
    """배출 축 넷 — applied 값 · applied_ref 누락 · 승격 완료 근거 잔존 · recurs_of 클래스 정렬.

    ⛔ 전부 표지 줄이다. 판정(exit)은 호출부의 기존 축이 정한다 — S0 동결 사본 대조가 표지 줄을 뺀 출력 불변을 잰다.
    """
    fm_of, applied_of, fclass_of = {}, {}, {}
    for d, t in texts.items():
        fm_of[d] = fz_readers.frontmatter(t) or {}
        sid = SLUG.match(d.split("/", 1)[1]).group(1)
        applied_of[sid] = fm_of[d].get("applied")
        fclass_of[sid] = fm_of[d].get("failure_class") or None
    arc_paths = {}
    if arc.is_dir():
        for p in list_md(arc):
            m = SLUG.match(p.stem)
            if m:
                arc_paths.setdefault(m.group(1), p)

    def fclass(tid):
        if tid in fclass_of:
            return fclass_of[tid]
        p = arc_paths.get(tid)
        if p is None:
            return None
        try:
            return (fz_readers.frontmatter(read_or_raise(p)) or {}).get("failure_class") or None
        except Unreadable:
            return None

    bad_val, no_ref, mismatch, legacy = [], [], [], []
    for d in sorted(fm_of):
        fm = fm_of[d]
        sid = SLUG.match(d.split("/", 1)[1]).group(1)
        val = applied_of[sid]
        if "applied" in fm and val not in fz_readers.APPLIED_VALUES:
            bad_val.append(f"{d}: applied={val or '(빈 값)'}")
        if val in fz_readers.APPLIED_VALUES and not fm.get("applied_ref"):
            no_ref.append(f"{d}: applied={val} 인데 applied_ref 가 없다")
        rec = _recurs(fm)
        if not rec or fm.get("distinct_cause"):
            continue
        mine, theirs = fclass_of[sid], fclass(rec)
        if mine and theirs and mine != theirs:
            dt = ISO_DAY_HEAD.match(fm.get("date") or "")
            row = f"{d}: recurs_of={rec} · {mine} ≠ {theirs}"
            (mismatch if dt and dt.group(0) >= RECURS_ALIGN_FROM else legacy).append(row)

    def show(label, items):
        print(f"  [WARN] {label}: {len(items)}")
        for x in items[:5]:
            print(f"      [WARN] {x}")
        if len(items) > 5:
            print(f"      [WARN] … 외 {len(items) - 5}건")

    show("applied 값 위반", bad_val)
    show("applied_ref 누락", no_ref)
    if ledger_text is None:
        print("  [WARN] 승격 완료 근거 잔존: 미판정(--ledger 없음)")
    else:
        live = set(applied_of)
        show("승격 완료 근거 잔존", sorted(i for i in promoted_evidence_ids(ledger_text) if i in live and applied_of[i] != "full"))
    show("recurs_of 클래스 불일치", mismatch)
    n_mismatch = len(mismatch)
    if legacy:
        print(f"  [INFO] recurs_of 클래스 불일치({RECURS_ALIGN_FROM} 이전 · 계수 밖): {len(legacy)}")

    # apply-now 후보 — recurs_of 를 끝까지 따라간 사슬 하나 = 같은 실패의 관측들. archive 를 지난 사슬도 센다(재관측 절은 live 본문만)
    rec_of = {}
    for d, fm in fm_of.items():
        rec = _recurs(fm)
        if rec:
            rec_of[SLUG.match(d.split("/", 1)[1]).group(1)] = rec
    for aid, ap in arc_paths.items():
        if aid in applied_of:
            continue
        try:
            rec = _recurs(fz_readers.frontmatter(read_or_raise(ap)) or {})
        except Unreadable:
            continue
        if rec:
            rec_of[aid] = rec

    def chain_root(x):
        seen = set()
        while x in rec_of and x not in seen:
            seen.add(x)
            x = rec_of[x]
        return x

    # 관측 = 사슬의 서로 다른 ID 수 + live 엔트리 본문의 `## 재관측` 절 수 — 재관측을 새 ID 대신 절로 적어도(README §4 작성 규칙)
    # 후보 계수가 굶지 않는다. 사슬 3 ID 와 엔트리 1 + 재관측 절 2 는 같은 관측 3 이다
    reobs = {}
    for d, t in texts.items():
        k = len(REOBS_HEAD.findall("\n".join(ln for _, ln in fz_readers.unfenced_lines(t))))
        if k:
            reobs[SLUG.match(d.split("/", 1)[1]).group(1)] = k
    groups = {}
    for x in set(rec_of) | set(rec_of.values()) | set(reobs):
        groups.setdefault(chain_root(x), set()).add(x)

    def observed(m):
        return len(m) + sum(reobs.get(i, 0) for i in m)

    cands = sorted(f"{r} 관측 {observed(m)} — live {', '.join(sorted(i for i in m if i in applied_of))}"
                   for r, m in groups.items() if observed(m) >= APPLY_NOW_MIN and any(i in applied_of for i in m))
    print(f"  [INFO] apply-now 후보(recurs_of 사슬 ID + 재관측 절 ≥{APPLY_NOW_MIN} · live 포함): {len(cands)}")
    for x in cands[:10]:
        print(f"      [INFO] {x}")

    # 재관측 모순 — 재관측 절이나 recurs_of 유입이 있는데 가장 최근 열어 둠 처분이 '관측 없음' 류다(round 2 OPEN 판정 누락).
    # ⛔ 위치를 보지 않는다 — 본문 전체를 본다. F-171 은 재관측 절(65행)이 '이번 판에는 관측이 없다' 판정(71행)보다 앞이었다
    inbound = {}
    for src, dst in rec_of.items():
        inbound.setdefault(dst, set()).add(src)
    contra, reasons = [], {}
    for d in sorted(texts):
        sid = SLUG.match(d.split("/", 1)[1]).group(1)
        text = "\n".join(ln for _, ln in fz_readers.unfenced_lines(texts[d]))
        disp = OPEN_DISP.findall(text)
        if not disp:
            continue
        reasons.setdefault(disp[-1], []).append(sid)
        if not NO_OBS.search(disp[-1]):
            continue
        why = (["재관측 절"] if REOBS_HEAD.search(text) else []) + \
              ([f"recurs_of 유입 {', '.join(sorted(inbound[sid]))}"] if inbound.get(sid) else [])
        if why:
            contra.append(f"{d}: {' · '.join(why)} — 최근 처분 '{disp[-1][:48]}'")
    show("재관측 · 관측 없음 처분 모순", contra)
    show(f"같은 열어 둠 사유 ≥{BOILER_MIN}",
         sorted(f"{len(v)}건 '{k[:48]}' — {', '.join(sorted(v)[:6])}" for k, v in reasons.items() if len(v) >= BOILER_MIN))
    return n_mismatch


def _gap_type_info(texts: dict):
    """gap_type 값이 값 표(`GAP_TYPES`) 밖인 live 엔트리 수 — [INFO] 한 줄(값별 수). 위반 아님 · exit 무관.

    빈칸(`gap_type:` 뒤 값 없음 · 주석만)과 `-` 는 표 밖으로 세지 않고 따로 센다. gap_type 줄이 없는 엔트리는 세지 않는다.
    """
    outside, blank, dash = {}, 0, 0
    for d in sorted(texts):
        v = (fz_readers.frontmatter(texts[d]) or {}).get("gap_type")   # 값 전체(주석 앞까지) — 첫 낱말만 보면 `serial retry` 가 정규값이 된다
        if v is None:
            continue
        if not v:
            blank += 1
        elif v == "-":
            dash += 1
        elif v not in GAP_TYPES:
            outside[v] = outside.get(v, 0) + 1
    vals = " · ".join(f"{k} {n}" for k, n in sorted(outside.items(), key=lambda kv: (-kv[1], kv[0])))
    print(f"  [INFO] gap_type 값 표 밖(live · 값 표 {len(GAP_TYPES)}개 외): {sum(outside.values())}"
          + (f" — {vals}" if vals else "") + f" · 따로: 빈칸 {blank} · '-' {dash}")


def check(root: pathlib.Path, strict: bool, ledger: pathlib.Path | None = None,
          deadline_days: int | None = None, today: datetime.date | None = None):
    """`strict` 는 id ↔ 파일 이름 번호 어긋남 축 하나만 위반으로 더한다 — 나머지 판정은 같다(E1-7 — 기본 모드 = 옛 `--strict`).
    두 모드의 출력은 그 축의 판정 줄 말고는 같다(보고 줄은 두 모드 다 낸다).
    deadline_days · today — 출구 축의 기한 계산(None 이면 `report_stale_findings.DEFAULT_DAYS` · 오늘)."""
    try:
        return _check(root, strict, ledger, deadline_days, today or datetime.date.today())
    except Unreadable as e:
        print(f"UNRUN: 읽기/열거 실패 — {e} (⛔ 통과가 아니다)")
        return UNRUN


def _check(root: pathlib.Path, strict: bool, ledger: pathlib.Path | None = None,
           deadline_days: int | None = None, today: datetime.date | None = None):
    ent, arc, idx = root / "entries", root / ".archive", root / "INDEX.md"
    if not ent.is_dir():
        print(f"UNRUN: entries 디렉토리 없음 — {ent}")
        return UNRUN
    try:
        files = [p for p in list_md(ent) if SLUG.match(p.stem)]   # ⛔ glob 금지 — 권한 오류를 빈 목록으로 돌려준다(F-271)
    except Unreadable as e:
        print(f"UNRUN: {e}")
        return UNRUN
    if not files:
        print(f"UNRUN: entries 에 F-NNN 엔트리가 0건 — 측정 실패를 먼저 의심한다 ({ent})")
        return UNRUN

    resolved, unread, by_id = [], [], {}
    p_ids, bad_pid = {}, []
    no_status = []
    texts = {}                            # --strict 중복·덤프 축이 다시 읽지 않게 둔다
    for p in files:
        try:
            t = read_or_raise(p)          # ⛔ 디코딩 실패도 포함 (INDEX 와 같은 규칙)
        except Unreadable as e:
            unread.append(str(e))
            continue
        texts[f"entries/{p.stem}"] = t
        fm = fz_readers.frontmatter(t)
        if fm is not None:
            if "status" in fm:
                val = fm["status"]
                if val not in CANON_STATUS:
                    resolved.append(f"{p.name}: status={val}")
            else:
                # ⛔ frontmatter 는 있는데 status 줄이 없다 — 이전 판은 여기서 조용히 빠져나갔고,
                #    "status 비정규 4건" 이라는 인쇄가 **나머지는 정상**이라는 거짓 함의를 줬다.
                no_status.append(f"{p.name}: frontmatter 에 status 줄 없음")
        else:
            no_status.append(f"{p.name}: frontmatter 블록 자체가 없음")
        if fm is not None and "p_id" in fm:
            v = fm["p_id"]
            if P_ID_OK.match(v):
                p_ids.setdefault(v, []).append(p.name)
            else:
                bad_pid.append(f"{p.name}: p_id={v} (형식 `P{{tier}}-{{letter}}` 아님)")
        by_id.setdefault(SLUG.match(p.stem).group(1), []).append(p.name)

    if unread:
        print(f"UNRUN: 읽기 실패 {len(unread)}건 — 판정 불가")
        for u in unread:
            print(f"  {u}")
        return UNRUN

    dups = {k: v for k, v in by_id.items() if len(v) > 1}
    # archive 번호 재사용: 살아 있는 엔트리와 같은 번호가 .archive 에도 있다
    reuse = []
    if arc.is_dir():
        arc_ids = {}
        for p in list_md(arc):
            m = SLUG.match(p.stem)
            if m:
                arc_ids.setdefault(m.group(1), []).append(p.name)
        for i in sorted(set(arc_ids) & set(by_id)):
            reuse.append(f"{i}: entries={by_id[i]} archive={arc_ids[i]}")
    arc_state = "없음" if not arc.is_dir() else f"{len(list_md(arc))}건"

    # 등재율
    # ⛔ 양방향으로 센다 — 교집합만 보면 "INDEX 에는 있는데 엔트리가 사라진" 행(고아)이
    #    등재율에 전혀 나타나지 않는다. 두 방향은 다른 고장이다 [외부: fz-gpt review #7].
    orphans, unlisted = [], []
    idx_text, rows_all = None, None
    if idx.is_file():
        # ⛔ 읽기 실패는 "INDEX 없음" 과 다르다 — 있는데 못 읽은 것이므로 판정 불가다.
        idx_text = read_or_raise(idx)
        # ⛔ 등재는 `## 대기열` 절 안 행만 — 절 밖에 붙은 행도 등재로 세면 '엉뚱한 곳' 을 못 본다(F-373 b).
        #    고아는 펜스 밖 모든 행 기준 — 어느 절에 있든 live 가 없는 행은 고아다.
        rows_all = index_rows(idx_text)
        idx_ids = {r[1] for r in rows_all if r[3]}
        row_ids = {r[1] for r in rows_all}
        live = set(by_id)
        listed = len(live & idx_ids)
        rate = 100 * listed // max(len(live), 1)
        # ⛔ archive 로 배출된 ID 의 INDEX 행은 **면제 대상이 아니다**. `INDEX.md:3` 이
        #    "반영·기각되면 행을 지우고 APPLIED.md 로 옮긴다" 라고 못박는다 — 남아 있으면
        #    계약 위반이다. 이전 판은 이것을 오탐 방어라고 잘못 읽었다 [외부: fz-gpt validate #7].
        orphans = sorted(row_ids - live)
        unlisted = sorted(live - idx_ids)
        idx_state = f"{listed}/{len(live)} = {rate}% (## 대기열 절 행 기준)"
    else:
        idx_ids, rate, idx_state = set(), None, "INDEX.md 없음"

    # ⛔ 규약에 안 맞는 파일명은 **조용히 제외되지 않는다** — 실측에서 slug 에 대문자가 하나 섞인
    #    엔트리가 세 도구 모두에게 보이지 않은 채 남아 있었다. 안 보이는 것은 관리되지 않는다.
    malformed = sorted(q.name for q in list_md(ent)
                       if not q.name.startswith("_") and not SLUG.match(q.stem))

    print(f"분모: entries {len(files)}건 · 고유 ID {len(by_id)} · archive {arc_state}")
    print(f"  status 비정규({'|'.join(sorted(CANON_STATUS))} 외) : {len(resolved)}")
    for r in resolved:
        print(f"      {r}")
    print(f"  중복 ID                            : {len(dups)}")
    for k in sorted(dups):
        print(f"      {k}: {', '.join(dups[k])}")
    print(f"  archive 번호 재사용                 : {len(reuse)}")
    for r in reuse:
        print(f"      {r}")
    print(f"  INDEX 등재율                        : {idx_state}")
    print(f"  status 줄 부재(판정 자체가 불가)     : {len(no_status)}")
    for n in no_status[:5]:
        print(f"      {n}")
    if len(no_status) > 5:
        print(f"      … 외 {len(no_status) - 5}건")
    print(f"  파일명 규약 불일치(도구 사각지대)    : {len(malformed)}")
    for m in malformed:
        print(f"      {m}")
    print(f"  INDEX 고아 행(live 엔트리 없음)      : {len(orphans)}")
    for o in orphans:
        print(f"      {o}")
    print(f"  INDEX 미등재 엔트리                 : {len(unlisted)}")
    for u in unlisted[:5]:
        print(f"      {u}")
    if len(unlisted) > 5:
        print(f"      … 외 {len(unlisted) - 5}건")

    print(f"  p_id 형식 위반                      : {len(bad_pid)}")
    for b in bad_pid:
        print(f"      {b}")
    lt = None
    if ledger is None:
        # ⛔ 원장을 안 받았으면 **소속 검사는 미판정**이다 — 통과로 세지 않는다.
        print(f"  p_id 소속(원장 대조)                 : 미판정 (--ledger 미지정) · 부여 {sum(len(v) for v in p_ids.values())}건/{len(p_ids)}종")
    else:
        try:
            lt = read_or_raise(ledger)
        except Unreadable as e:
            print(f"UNRUN: 원장을 읽지 못했다 — {e}")
            return UNRUN
        known = set(re.findall(r"`(P[0-9]-[A-Z])`", lt)) | set(re.findall(r"^###\s*(P[0-9]-[A-Z])\b", lt, re.M))
        unknown = sorted(k for k in p_ids if k not in known)
        print(f"  p_id 소속(원장 미등재)               : {len(unknown)}")
        for u in unknown:
            print(f"      {u}: {fz_readers.first_n(p_ids[u], 3)}")
        bad_pid += [f"원장 미등재 p_id {u}" for u in unknown]
    n_mismatch = _drain_axes(arc, texts, lt)
    _gap_type_info(texts)
    bad_owner = sorted(f"{d}: owner={fm['owner']}" for d, fm in ((d, fz_readers.frontmatter(t) or {}) for d, t in texts.items())
                       if fm.get("owner") is not None and not fz_readers.value_blank(fm["owner"]) and not owner_ok(fm["owner"]))
    print(f"  owner 표 밖 값(--strict 에서만 위반 · {OWNER_HELP}): {len(bad_owner)}")
    for b in bad_owner[:5]:
        print(f"      {b}")

    sx, unjudged = _strict_axes(root, texts, {p.stem for p in files}, set(by_id), rows_all, idx_text)
    id_mismatch = sx.pop("id 어긋남", 0)     # ⛔ 기본 모드 위반에 넣지 않는다 — `--strict` 에서만(다른 설치자 레지스트리 갱신 경로)
    if strict and id_mismatch:
        sx["id 어긋남"] = id_mismatch
    if strict and bad_owner:
        sx["owner 표 밖"] = len(bad_owner)
    if strict and n_mismatch:
        sx["유형 불일치"] = n_mismatch
    nx, ux = _exit_axis(texts, deadline_days, today or datetime.date.today())
    if nx is None:
        unjudged += ux
    else:
        sx["출구 없음"] = nx

    violations = len(resolved) + len(dups) + len(reuse) + len(malformed) + len(bad_pid)
    if violations:
        print(f"VIOLATION: 불변식 위반 {violations}건 (status {len(resolved)} · 중복 {len(dups)} · 재사용 {len(reuse)} · 파일명 {len(malformed)} · p_id {len(bad_pid)})")
        return VIOLATION
    # ⛔ 위반이 하나라도 있으면 위반이다(exit 1) — 미판정 축이 있어도 이미 본 위반은 사실이다.
    #    위반 0 일 때만 미판정이 판정을 정한다: INDEX·APPLIED 부재는 UNRUN 이다(통과 아님).
    extra = " · ".join(f"{k} {v}" for k, v in sx.items() if v)
    if (rate is not None and (rate < 100 or orphans)) or no_status or extra:
        rs = "판정 불가" if rate is None else f"{rate}%"
        print(f"VIOLATION: --strict — 등재율 {rs} · 고아 행 {len(orphans)}건 · status 부재 {len(no_status)}건"
              + (f" · {extra}" if extra else ""))
        return VIOLATION
    # ⛔ INDEX 가 없으면 **판정 불가**다 — 이전 판은 rate=None 을 조용히 통과시켜
    #    "가장 엄격한 모드가 가장 약한 결과"를 냈다(fail-open) [외부: fz-gpt review #4].
    if rate is None:
        unjudged.insert(0, f"--strict 인데 INDEX.md 가 없다 — 등재율 판정 불가 ({idx})")
    if unjudged:
        for u in unjudged:
            print(f"UNRUN: {u}")
        return UNRUN
    print("OK: 불변식 충족")
    return OK


REPAIR_EXIT = re.compile(r"^(반영:|apply-now)")   # `반영 완료 주장…` 같은 관측형 문장은 수리 출구가 아니다
# 출구 종류(README §4) — 수리 `반영:` · `apply-now` / 판별 `판별 …`(작성 규칙 ② — 다음 세션에서 처분) / 관찰 `관측…` · `트랙 D:`.
# 셋 다 아닌 문장은 종류를 모른다 — 수리인지 관찰인지 기계가 가리지 못하니 배출 미완으로 센다(2026-12-10 실측: 접두 없는 수리 출구 32건이 --drain 밖이었다)
JUDGE_EXIT = re.compile(r"^판별")
OBSERVE_EXIT = re.compile(r"^(관측|트랙 D:)")
# F-933 — 미수리 엔트리의 대체 처분(수리 말고 나가는 길)은 출구 원문에서 그대로 인용한다. 정규식 표지 · 잘린 제목으로 처분 묶음을 정하면
#   관찰 창 문구가 없는 엔트리를 '관찰에 맡김' 으로 권한다. 갈래는 '또는' · '아니면' 으로 나누고, 처분 낱말(ALT_DISP)이 든 갈래만 대체 처분이다 —
#   처분 낱말 없는 '또는'(다른 수리 경로)은 대체 처분이 아니다. '처분' 은 둘째 갈래부터만 센다(수리 문장의 '처분 대조' 같은 낱말 오탐).
#   종류: 시간 창(ALT_TIME) · 측정('측정' · '시험') · 결정(그 밖 — 판별 · retire(…))
ALT_SPLIT = re.compile(r"\s*(?:[·,;—]\s*)?(?:또는|아니면)\s+")
ALT_DISP = re.compile(r"retired?|expired|rejected|(?<![A-Za-z])works(?![A-Za-z])|관측 없음으로 닫는다")
ALT_TIME = re.compile(r"\d+\s*일|기한 도래|다음 판")


def alt_disposition(exit_text: str):
    """→ (종류, 인용). 종류 = 없음 · 시간 창 · 결정 · 측정. 인용은 출구 원문의 부분 문자열 그대로(없음이면 빈 값) — 갈래 끝까지다(`retire(…)` 의 괄호 포함)."""
    text = " ".join(str(exit_text or "").split())
    segs = ALT_SPLIT.split(text)
    hits = [(i, seg, m) for i, seg in enumerate(segs) for m in [ALT_DISP.search(seg)] if m] or \
        [(i, seg, m) for i, seg in enumerate(segs) if i for m in [re.search(r"처분", seg)] if m]   # 처분 낱말이 어디에도 없을 때만 '처분'
    for i, seg, m in hits[:1]:
        head = seg[:m.end()]
        t = ALT_TIME.search(head)
        if t:
            return "시간 창", seg[t.start():].strip()
        start = 0
        if i == 0:   # 첫 갈래(수리 문장과 같은 갈래) — 처분 낱말 앞의 마지막 문장 경계부터 인용한다
            cut = max(head.rfind(". "), head.rfind(" · "), head.rfind("→ "))
            start = cut + 2 if cut >= 0 else 0
        quote = seg[start:].strip()
        return ("측정" if "측정" in quote or "시험" in quote else "결정"), quote   # 측정 조건은 처분 낱말 뒤 괄호에도 온다(`retire(… 측정이 나오면)`)
    return "없음", ""


def reflection_facts(text: str, fm: dict) -> str:
    """F-968 — 미수리 엔트리의 반영 상태 사실(판단 없음): applied · applied_ref(있음 · pending · 없음) · 본문 `## 반영` 절 수 ·
    마지막 `## ` 절 제목. 울타리 안 줄은 세지 않는다. '이미 반영 · 관측만 남음' 판단은 내지 않는다 — 본문을 읽고 Lead 가 가른다."""
    heads = [ln[3:].strip() for _, ln in fz_readers.unfenced_lines(fz_readers.frontmatter_body(text)) if ln.startswith("## ")]
    ref = fm.get("applied_ref")
    ref = "없음" if not ref else ("pending" if ref == "pending" else "있음")
    last = f"「{heads[-1][:40]}」" if heads else "없음"
    return f"applied {fm.get('applied') or '없음'} · applied_ref {ref} · 반영 절 {sum(h.startswith('반영') for h in heads)} · 마지막 절 {last}"


def drain(root: pathlib.Path) -> int:
    """배출 작업의 완료 판정(F-761) — `applied: full` 이 아닌 live 엔트리 가운데 관찰 출구(`관측` · `트랙 D:` · recheck_on) 밖을
    센다: 수리 출구 미수리 · 판별 출구(처분 대기) · 종류 없는 출구. 0 이 아니면 VIOLATION — 출구를 단 것만으로는 배출이 아니다.

    `applied: full` 이지만 `applied_ref: pending` 인 엔트리는 수리됨으로 세고 '커밋 대기' 로 따로 인쇄한다.
    미수리 줄마다 반영 상태 사실 꼬리(reflection_facts)를 붙인다 — 판정 · exit 와 다른 줄은 바꾸지 않는다.
    """
    d = root / "entries"
    files = sorted(f for f in list_md(d) if SLUG.match(f.stem)) if d.is_dir() else []   # _TEMPLATE 은 엔트리가 아니다
    if not files:
        print(f"UNRUN: 읽을 엔트리가 없다 — {d}")
        return UNRUN
    todo, pending, observe, kinds = [], [], 0, {}
    for p in files:
        fid = SLUG.match(p.stem).group(1)   # F-1001 — `p.stem[:5]` 는 `F-1000` 을 `F-100` 으로 잘랐다
        text = read_or_raise(p)
        fm = fz_readers.frontmatter(text) or {}
        c = fm.get("exit_condition") or ""
        if OBSERVE_EXIT.match(c) or fm.get("recheck_on"):    # recheck_on = 세대 교체 sweep 에서 다시 잰다 — 지금 배출할 일이 아니다
            observe += 1
            continue
        a = fm.get("applied")
        if a == "full":      # 고쳐졌으면 출구 종류와 무관하게 수리됨 — 접두 없는 출구도 고친 뒤 '종류 없음' 으로 남지 않는다
            if fm.get("applied_ref") == "pending":
                pending.append(fid)
        else:
            if not REPAIR_EXIT.match(c):
                kind = "처분 대기 — 판별" if JUDGE_EXIT.match(c) else "종류 없음 — 수리면 `반영:` · 관찰이면 `관측:` 을 앞에"
                line = f"{fid} ({kind}) — {c[:60]}"
            else:
                line = f"{fid} ({'applied 없음' if a is None else a}) — {c[:60]}"
            alt, quote = alt_disposition(c)
            kinds[alt] = kinds.get(alt, 0) + 1
            todo.append(line + "\n      대체 처분: " + (f"{alt} — 「{quote}」" if quote else "없음 — 출구 원문에 시간 창 · 결정 · 측정 처분 구절이 없다(수리만)")
                        + "\n      반영 상태: " + reflection_facts(text, fm))
    for t in todo:
        print(f"  미수리 {t}")
    if todo:
        print("[INFO] 미수리 대체 처분 종류(출구 원문 인용 · F-933): " + " · ".join(f"{k} {kinds.get(k, 0)}" for k in ("없음", "시간 창", "결정", "측정")))
    print(f"[INFO] 수리됨 · 커밋 대기(applied_ref: pending): {len(pending)}" + (f" — {' '.join(pending)}" if pending else ""))
    print(f"[INFO] 관찰 대기(관측 · 트랙 D: · recheck_on — 배출 작업 밖): {observe}")
    print(f"{'DRAIN_OK' if not todo else 'DRAIN_UNFIXED'}: 관찰 출구 밖 미처리 {len(todo)}건 — 미수리 · 판별 처분 대기 · 종류 없음 (읽은 엔트리 {len(files)})")
    return OK if not todo else VIOLATION


def self_test():
    """fixture — 정상·resolved잔존·중복ID·archive재사용·빈분모UNRUN
    + strict무INDEX·INDEX고아·배출건오탐방어 (뒤 3종 = fz-gpt review #4/#7 회귀)."""
    import tempfile

    passed, failed, cases = [], [], 0

    def num_id(s):   # F-1001 — 앞 다섯 글자로 자르면 `F-1000` 이 `F-100` 이 된다 · 접미 글자는 예전처럼 떼고 숫자 끝까지 읽는다
        return re.match(r"F-\d{3,}", s).group(0)

    def mk(tmp, entries, arc=(), idx_rows="", idx=True, link=True):
        root = pathlib.Path(tmp) / "reg"
        if link:   # F-771 — 대기열 행은 엔트리 링크를 든다(기본 모드 위반 축). 링크 없는 행은 그 축의 셀만 link=False 로 만든다
            by = {num_id(sl): sl for sl, _ in entries}
            rows = []
            for ln in idx_rows.splitlines():
                m = re.match(r"^\| (F-\d{3,}) \|", ln)
                rows.append(f"{ln} [{m.group(1)}](entries/{by[m.group(1)]}.md) |\n"
                            if m and m.group(1) in by and "entries/" not in ln else ln + "\n")
            idx_rows = "".join(rows)
        (root / "entries").mkdir(parents=True)
        for slug, status in entries:
            # 출구 축(조건 · 기한 · 소유자)을 채운 정상 엔트리 — 출구 셀은 아래 `c_exit_*` 가 이 줄을 지우거나 바꾼다
            body = (f"---\nid: {num_id(slug)}\ndate: 2026-11-01\nexit_condition: 시험 조건\nstatus: {status}\n---\n\n# {slug}\n"
                    if status else f"# {slug}\n")
            (root / "entries" / f"{slug}.md").write_text(body, encoding="utf-8")
        if arc:
            (root / ".archive").mkdir()
            for slug in arc:
                (root / ".archive" / f"{slug}.md").write_text("x\n", encoding="utf-8")
        if idx:
            # `## 대기열` 제목 — 이 절 안 행만 등재로 센다(없으면 모든 행이 대기열 밖 위반)
            (root / "INDEX.md").write_text("# INDEX\n\n## 대기열\n\n| ID | x |\n|---|---|\n" + idx_rows, encoding="utf-8")
        # 머리 표만 있는 APPLIED — 부재는 APPLIED/live 충돌 축 미판정(UNRUN)이라 기본 모드 정상 대조가 OK 가 되려면 있어야 한다
        (root / "APPLIED.md").write_text("# APPLIED\n\n| 날짜 | ID | 한 줄 | 처리 |\n|---|---|---|---|\n", encoding="utf-8")
        return root

    def case(name, fn):
        with tempfile.TemporaryDirectory() as tmp:
            try:
                fn(tmp)
                passed.append(name)
            except AssertionError as e:
                failed.append(f"{name}: {e}")
            except Exception as e:
                # ⛔ AssertionError 만 잡으면 fixture 하나가 터질 때 **뒤의 전부가 안 돈다** —
                #    그리고 self-test 는 "N/N 통과" 를 인쇄하지 못한 채 죽어서, 통과도 실패도
                #    아닌 침묵이 된다(실측: ablation 이 이것을 '헛돌이' 로 오독했다).
                failed.append(f"{name}: ⛔ 예외 {type(e).__name__}: {e}")

    def c_ok(tmp):
        r = mk(tmp, [("F-001-a", "open"), ("F-002-b", "proposed")], idx_rows="| F-001 | x |\n| F-002 | x |\n")
        assert check(r, False) == OK, "정상인데 OK 가 아니다"

    def c_row_without_link(tmp):
        """F-771 — live 엔트리의 대기열 행에 엔트리 링크가 없으면 기본 모드 위반(배출이 그 행을 지우지 못한다) · 링크가 있으면 정상."""
        import io
        r = mk(tmp, [("F-001-a", "open"), ("F-002-b", "open")], idx_rows="| F-001 | x |\n| F-002 | x |\n", link=False)
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = check(r, False)
        out = buf.getvalue()
        assert rc == VIOLATION and "링크 없는 대기열 행" in out and "링크 없는 행 2" in out, f"⛔ 링크 없는 행을 놓쳤다 rc={rc}\n{out}"
        r2 = mk(pathlib.Path(tmp) / "linked", [("F-001-a", "open")], idx_rows="| F-001 | x | [F-001](./entries/F-001-a.md) |\n", link=False)
        assert check(r2, False) == OK, "⛔ `./entries/` 링크 행을 링크 없음으로 셌다"
        r3 = mk(pathlib.Path(tmp) / "stale", [("F-002-b", "open")], idx_rows="| F-002 | x | [F-002](entries/F-002-old-name.md) |\n", link=False)
        with contextlib.redirect_stdout(io.StringIO()):
            rc3 = check(r3, False)
        assert rc3 == VIOLATION, "⛔ 옛 이름(slug)을 가리키는 링크를 live 링크로 셌다 — 배출은 이 행을 지우지 못한다"

    def c_resolved(tmp):
        # ⛔ 등재 행을 넣어 등재율 100% — 없으면 기본 모드의 등재율 위반이 단언을 대신 통과시킨다(E1-7 리뷰)
        r = mk(tmp, [("F-001-a", "resolved")], idx_rows="| F-001 | x |\n")
        assert check(r, False) == VIOLATION, "resolved 잔존이 잡히지 않았다"

    def c_dup(tmp):
        r = mk(tmp, [("F-032-one", "open"), ("F-032-two", "open")], idx_rows="| F-032 | x |\n")
        assert check(r, False) == VIOLATION, "중복 ID 가 잡히지 않았다"

    def c_reuse(tmp):
        r = mk(tmp, [("F-127-live", "open")], arc=("F-127-archived",), idx_rows="| F-127 | x |\n")
        assert check(r, False) == VIOLATION, "archive 번호 재사용이 잡히지 않았다"

    def c_unrun(tmp):
        root = pathlib.Path(tmp) / "reg"
        (root / "entries").mkdir(parents=True)
        assert check(root, False) == UNRUN, "빈 분모가 UNRUN 이 아니다 (fail-open)"

    def c_strict_no_index(tmp):
        """⛔ 회귀: INDEX 부재 시 --strict 가 조용히 통과하면 안 된다 [외부: fz-gpt review #4]."""
        r = mk(tmp, [("F-001-a", "open")], idx=False)
        assert check(r, False) == UNRUN, "⛔ 기본 모드가 INDEX 없이 통과시켰다(E1-7 승격 — 부재는 판정 불가)"
        rc = check(r, True)
        assert rc == UNRUN, f"⛔ --strict 인데 rc={rc} — INDEX 없이 통과시켰다(fail-open)"

    def c_index_orphan(tmp):
        """⛔ 회귀: INDEX 에만 있고 엔트리·archive 어디에도 없는 행을 잡아야 한다 [외부: fz-gpt review #7]."""
        r = mk(tmp, [("F-001-a", "open")], idx_rows="| F-001 | x |\n| F-777 | 사라진 엔트리 |\n")
        assert check(r, False) == VIOLATION, "⛔ 기본 모드가 고아 행을 놓쳤다(E1-7 승격)"
        assert check(r, True) == VIOLATION, "⛔ 등재율 100% 라서 고아 행을 놓쳤다"

    def c_archived_row_is_stale(tmp):
        """⛔ 회귀: 배출된 ID 의 INDEX 행은 **지워져야 한다** — 면제가 아니다.

        근거는 레지스트리 자신의 계약이다 — `INDEX.md:3`
        "반영·기각되면 행을 지우고 APPLIED.md 로 옮긴다".
        이전 판은 이 행을 '오탐 방어' 로 면제했는데, 그것이 계약 위반을 고정하고 있었다
        [외부: fz-gpt validate #7].
        """
        r = mk(tmp, [("F-001-a", "open")], arc=("F-300-done",),
               idx_rows="| F-001 | x |\n| F-300 | 배출됐는데 행이 남음 |\n")
        assert check(r, False) == VIOLATION, "⛔ 기본 모드가 배출된 ID 의 잔존 INDEX 행을 놓쳤다(E1-7 승격)"
        assert check(r, True) == VIOLATION, \
            "⛔ 배출된 ID 의 잔존 INDEX 행을 면제했다 (INDEX.md:3 계약 위반)"

    def c_index_unreadable_unrun(tmp):
        """⛔ 회귀: INDEX 가 있는데 못 읽으면 UNRUN 이다 (없는 것과 다른 축).

        ⛔ 이전 판은 `chmod 000` 을 썼는데, **root 에서는 권한이 무시돼** 분기에 닿지 못한 채
        통과로 집계됐다 — 그 환경에선 ablation 도 무효였다 [외부: fz-gpt validate r2 minor].
        환경에 기대지 않도록 **오류를 직접 주입**한다.
        """
        r = mk(tmp, [("F-001-a", "open")], idx_rows="| F-001 | x |\n")
        real = pathlib.Path.read_text
        target = (r / "INDEX.md").resolve()

        def boom(self, *a, **k):
            if self.resolve() == target:
                raise PermissionError("주입된 읽기 실패")
            return real(self, *a, **k)

        pathlib.Path.read_text = boom
        try:
            rc = check(r, False)
        finally:
            pathlib.Path.read_text = real
        assert rc == UNRUN, f"⛔ 읽기 실패인데 rc={rc} (UNRUN 이어야 한다)"

    def c_index_bad_utf8_unrun(tmp):
        """⛔ 회귀: 깨진 바이트는 `UnicodeDecodeError` 로 나온다 — OSError 만 잡으면 샌다
        [외부: fz-gpt validate r2 #4]."""
        r = mk(tmp, [("F-001-a", "open")], idx_rows="| F-001 | x |\n")
        (r / "INDEX.md").write_bytes(b"# I\n\n| ID |\n|---|\n| F-001 | \xff\xfe |\n")
        rc = check(r, False)
        assert rc == UNRUN, f"⛔ 디코딩 실패인데 rc={rc}"

    def c_archive_enumeration_failure_unrun(tmp):
        """⛔ 회귀: archive 를 **못 세는 것**과 **셀 게 없는 것**은 다르다.

        구분하지 않으면 권한 오류가 '재사용 0건' 으로 둔갑해 위반이 정상으로 바뀐다
        [외부: fz-gpt validate r2 새 이슈 major].
        """
        r = mk(tmp, [("F-001-a", "open")], arc=("F-001-old",), idx_rows="| F-001 | x |\n")
        assert check(r, False) == VIOLATION, "정상 열거면 번호 재사용 위반이어야 한다"
        # ⛔ **실제 호출 경로**에 주입한다. 이전 판은 `glob` 을 갈아끼웠는데 코드가 `glob` 을
        #    쓰던 시절에도 진짜 권한 오류는 glob 이 삼켜서, 그 fixture 는 실재하지 않는 경로를
        #    검사하고 있었다 [외부: fz-gpt validate r3].
        real = pathlib.Path.iterdir
        arc_dir = (r / ".archive").resolve()

        def boom(self):
            if self.resolve() == arc_dir:
                raise PermissionError("주입된 열거 실패")
            return real(self)

        pathlib.Path.iterdir = boom
        try:
            rc = check(r, True)
        finally:
            pathlib.Path.iterdir = real
        assert rc == UNRUN, f"⛔ 열거 실패인데 rc={rc} — 위반이 정상으로 바뀌었다"

    def c_malformed_filename(tmp):
        """⛔ 회귀: 규약에 안 맞는 파일명(대문자 등)을 조용히 제외하면 안 된다 (실측 1건)."""
        r = mk(tmp, [("F-001-a", "open")], idx_rows="| F-001 | x |\n")
        (r / "entries" / "F-077-zsh-colon-A-modifier.md").write_text("---\nstatus: open\n---\n", encoding="utf-8")
        assert check(r, False) == VIOLATION, "⛔ 대문자 섞인 파일명이 침묵 제외됐다"

    def c_underscore_not_flagged(tmp):
        """⛔ 오탐 방어: `_TEMPLATE.md` 같은 밑줄 파일은 엔트리가 아니다."""
        r = mk(tmp, [("F-001-a", "open")], idx_rows="| F-001 | x |\n")
        (r / "entries" / "_TEMPLATE.md").write_text("템플릿\n", encoding="utf-8")
        assert check(r, False) == OK, "템플릿을 불일치로 오탐했다"

    def c_missing_status(tmp):
        """⛔ 회귀: status 줄이 없는 엔트리를 조용히 건너뛰면 안 된다 (실측 96건).

        판정 축이 다르다 — 비정규 값은 *틀린 답*이고, 줄 부재는 *답이 없는 것*이다.
        후자를 안 세면 "비정규 N건" 이 나머지는 정상이라는 거짓 함의를 준다.
        """
        r = mk(tmp, [("F-001-a", "open"), ("F-002-b", None)], idx_rows="| F-001 | x |\n| F-002 | x |\n")
        assert check(r, False) == VIOLATION, "⛔ 기본 모드가 status 부재를 놓쳤다(E1-7 승격)"
        assert check(r, True) == VIOLATION, "⛔ --strict 인데 status 부재를 놓쳤다"

    def c_entry_bad_utf8_unrun(tmp):
        """⛔ 회귀: 엔트리 파일의 디코딩 실패도 UNRUN 이다 (INDEX 와 같은 규칙) [외부: fz-gpt validate r3]."""
        r = mk(tmp, [("F-001-a", "open")], idx_rows="| F-001 | x |\n")
        (r / "entries" / "F-001-a.md").write_bytes(b"---\nstatus: open\n---\n\xff\xfe")
        assert check(r, True) == UNRUN, "⛔ 엔트리 디코딩 실패가 UNRUN 이 아니다"

    # ── F-373 축 (E1-4 에서 --strict 로 · E1-7 에서 기본으로) — 아래 strict() 가 두 모드를 함께 돌려 같은지 본다 ──
    import contextlib
    import io

    def body(tag, n=30):
        """4-gram 이 40 개를 넘고 다른 엔트리와 겹치지 않는 본문."""
        return "".join(f"- 관측 {k}: {tag} 고유{tag}가{k} 근거{tag}나{k} 끝\n" for k in range(n))

    def entry_text(slug, title, h1, text):
        return (f"---\nid: {slug[:5]}\ntitle: {title}\ndate: 2026-11-01\nexit_condition: 시험 조건\nstatus: open\n---\n\n"
                f"# {slug[:5]} — {h1}\n\n{text}")

    LIVE = ["F-001-alpha", "F-002-beta", "F-003-gamma"]

    def full(tmp, applied=True):
        """정상 대조 — 대기열 절 · 다른 절의 백틱 표 · 펜스 안 덤프·행 · 배출 4열 행 · 레거시 날짜 우선 행 · archive 1건."""
        root = pathlib.Path(tmp) / "reg"
        (root / "entries").mkdir(parents=True)
        (root / ".archive").mkdir()
        for s in LIVE:
            (root / "entries" / f"{s}.md").write_text(entry_text(s, f"제목 {s}", f"머리 {s}", body(s)), encoding="utf-8")
        (root / "entries" / "F-001-alpha.md").write_text(
            entry_text("F-001-alpha", "제목 F-001-alpha", "머리 F-001-alpha",
                       body("F-001-alpha") + "\n```\n=== INDEX 구조 ===\n12:| F-003 | x |\n```\n"), encoding="utf-8")
        (root / ".archive" / "F-090-gone.md").write_text(entry_text("F-090-gone", "제목 배출", "머리 배출", body("F-090-gone")),
                                                         encoding="utf-8")
        rows = "".join(f"| {s[:5]} | x | [{s[:5]}](entries/{s}.md) |\n" for s in LIVE)
        (root / "INDEX.md").write_text(
            "# INDEX\n\n## 대기열\n\n| ID | x | 문서 |\n|---|---|---|\n" + rows
            + "\n## 재번호 이력\n\n| 옛 번호 | 유지 |\n|---|---|\n| `F-032` | F-032-x |\n"
            + "\n## 다음 ID\n\n```bash\n# 주석\n| F-001 | 펜스 안 |\n=== 펜스 안 ===\n```\n", encoding="utf-8")
        if applied:
            (root / "APPLIED.md").write_text(
                "# APPLIED\n\nF-001 이 지적한 홀 같은 산문은 기록이 아니다.\n\n| 날짜 | ID | 한 줄 | 처리 |\n|---|---|---|---|\n"
                "| 2026-08-24 | F-080 | 레거시 날짜 우선 행 | `applied` |\n"
                "| 9.9.9 | F-090-gone | `v9.9.9.md` | 릴리즈 `Closes:` 로 배출 |\n", encoding="utf-8")
        return root

    def strict(root):
        """기본 모드와 --strict 를 둘 다 돌린다 — 판정·출력이 같아야 한다(E1-7: --strict 는 별칭)."""
        got = []
        for s in (False, True):
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                rc = check(root, s)
            got.append((rc, buf.getvalue()))
        assert got[0] == got[1], f"⛔ 기본 모드와 --strict 가 갈렸다 rc={got[0][0]}/{got[1][0]}\n{got[0][1]}"
        return got[1]

    def edit(p, old, new):
        t = p.read_text(encoding="utf-8")
        assert old in t, f"fixture 편집 대상 없음: {old!r}"
        p.write_text(t.replace(old, new, 1), encoding="utf-8")

    def c_strict_clean(tmp):
        rc, out = strict(full(tmp))
        assert rc == OK, f"⛔ 정상 대조가 --strict 에서 rc={rc} — 펜스 안 덤프·백틱 표·산문 언급을 오탐했다\n{out}"

    def c_strict_out_of_queue(tmp):
        """⛔ 회귀(F-373 b): 대기열 절 밖에 붙은 행은 등재가 아니다 — 문서 전체를 훑으면 '엉뚱한 곳' 을 못 본다."""
        r = full(tmp)
        row = "| F-003 | x | [F-003](entries/F-003-gamma.md) |\n"
        edit(r / "INDEX.md", row, "")
        edit(r / "INDEX.md", "\n## 다음 ID", "\n" + row + "\n## 다음 ID")
        rc, out = strict(r)
        assert rc == VIOLATION and "대기열 밖 행(## 대기열 절 밖 표 행): 1" in out, f"⛔ 대기열 밖 행을 놓쳤다 rc={rc}\n{out}"
        assert "INDEX 미등재 엔트리                 : 1" in out, f"⛔ 절 밖에만 행이 있는 엔트리를 등재로 셌다\n{out}"

    def c_strict_queue_heading_missing(tmp):
        """⛔ 회귀(M1 exp-b1): `## 대기열` 제목이 바뀌면 모든 행이 대기열 밖이다 — 통과시키면 안 된다."""
        r = full(tmp)
        edit(r / "INDEX.md", "## 대기열", "## 아무거나")
        rc, out = strict(r)
        assert rc == VIOLATION and "대기열 밖 행(## 대기열 절 밖 표 행): 3" in out, f"⛔ 제목 없는 대기열을 통과시켰다 rc={rc}\n{out}"

    def c_strict_orphan_outside_queue(tmp):
        """⛔ 고아는 어느 절에 있든 고아다 — 배출 정리(문서 전체)와 같은 범위."""
        r = full(tmp)
        edit(r / "INDEX.md", "\n## 다음 ID", "\n| F-777 | 사라진 엔트리 | [F-777](entries/F-777-gone.md) |\n\n## 다음 ID")
        rc, out = strict(r)
        assert rc == VIOLATION and "INDEX 고아 행(live 엔트리 없음)      : 1" in out, f"⛔ 대기열 밖 고아를 놓쳤다 rc={rc}\n{out}"

    def c_strict_applied_legacy(tmp):
        """⛔ 회귀(EC-14): 레거시 날짜 우선 번호 행(F-050 형)과 같은 번호의 live 엔트리 = 충돌."""
        r = full(tmp)
        edit(r / "APPLIED.md", "| 2026-08-24 | F-080 |", "| 2026-08-24 | F-002 |")
        rc, out = strict(r)
        assert rc == VIOLATION and "F-002: APPLIED 번호 행(레거시)" in out, f"⛔ 레거시 번호 충돌을 놓쳤다 rc={rc}\n{out}"

    def c_strict_applied_eject_row(tmp):
        """⛔ 회귀(EC-14): 배출 4열 행(버전이 먼저)의 slug 가 아직 entries 에 있다 = 충돌."""
        r = full(tmp)
        edit(r / "APPLIED.md", "| 9.9.9 | F-090-gone |", "| 9.9.9 | F-003-gamma |")
        rc, out = strict(r)
        assert rc == VIOLATION and "F-003: APPLIED slug 행 F-003-gamma" in out, f"⛔ 배출 4열 행 충돌을 놓쳤다 rc={rc}\n{out}"

    def c_strict_applied_absent_unrun(tmp):
        """⛔ APPLIED.md 부재는 '충돌 0' 이 아니라 미판정이다 — 위반이 없으면 UNRUN."""
        rc, out = strict(full(tmp, applied=False))
        assert rc == UNRUN and any(x.startswith("UNRUN:") for x in out.splitlines()), f"⛔ APPLIED 부재인데 rc={rc}\n{out}"

    def c_strict_eject_module_unrun(tmp):
        """⛔ 대장 판정기를 못 읽으면 그 축은 미판정이다 — 위반 0 으로 읽지 않는다."""
        g = globals()
        real = g["_eject_module"]

        def boom():
            raise ImportError("주입된 모듈 고장")

        g["_eject_module"] = boom
        try:
            rc, out = strict(full(tmp))
        finally:
            g["_eject_module"] = real
        assert rc == UNRUN and "UNRUN: APPLIED 대장 판정기" in out, f"⛔ 판정기 고장인데 rc={rc}\n{out}"

    def c_strict_dup_title(tmp):
        r = full(tmp)
        edit(r / "entries" / "F-003-gamma.md", "title: 제목 F-003-gamma", "title: 제목 F-001-alpha")
        rc, out = strict(r)
        assert rc == VIOLATION and "title 중복(frontmatter): 1" in out, f"⛔ title 중복을 놓쳤다 rc={rc}\n{out}"

    def c_strict_dup_h1(tmp):
        r = full(tmp)
        edit(r / "entries" / "F-003-gamma.md", "# F-003 — 머리 F-003-gamma", "# F-003 · 머리 F-002-beta")
        rc, out = strict(r)
        assert rc == VIOLATION and "H1 중복(번호 접두 제거): 1" in out, f"⛔ H1 중복을 놓쳤다 rc={rc}\n{out}"

    def c_strict_dup_body(tmp):
        """⛔ 본문 밀림(제목·H1 은 다르고 본문이 남의 것) — archive 짝도 본다."""
        r = full(tmp)
        (r / "entries" / "F-003-gamma.md").write_text(
            entry_text("F-003-gamma", "제목 F-003-gamma", "머리 F-003-gamma", body("F-090-gone")), encoding="utf-8")
        rc, out = strict(r)
        assert rc == VIOLATION and "본문 근접 중복(4-gram 포함도 ≥0.8): 1" in out, f"⛔ 본문 중복을 놓쳤다 rc={rc}\n{out}"

    def c_strict_dump(tmp):
        """⛔ 회귀(F-022 형): 펜스 밖 INDEX 덤프 잔재 — 펜스 안 같은 줄은 정상 대조가 통과시킨다."""
        r = full(tmp)
        edit(r / "entries" / "F-002-beta.md", "끝\n", "끝\n=== INDEX 구조 ===\n12:| F-003 | x |\n")
        rc, out = strict(r)
        assert rc == VIOLATION and "펜스 밖 INDEX 덤프(^=== · ^NN:| F-NNN): 1" in out, f"⛔ 덤프 잔재를 놓쳤다 rc={rc}\n{out}"

    def c_strict_archive_bad_utf8_unrun(tmp):
        """⛔ --strict 가 읽는 archive 본문의 디코딩 실패도 UNRUN 이다 (엔트리·INDEX 와 같은 규칙)."""
        r = full(tmp)
        (r / ".archive" / "F-090-gone.md").write_bytes(b"---\nstatus: open\n---\n\xff\xfe")
        rc, out = strict(r)
        assert rc == UNRUN, f"⛔ archive 디코딩 실패인데 rc={rc}\n{out}"

    def c_strict_violation_dominates(tmp):
        """⛔ 미판정 축이 있어도 이미 본 위반은 위반이다 — UNRUN 으로 낮추지 않는다."""
        r = full(tmp, applied=False)
        edit(r / "entries" / "F-003-gamma.md", "title: 제목 F-003-gamma", "title: 제목 F-001-alpha")
        rc, out = strict(r)
        assert rc == VIOLATION, f"⛔ 위반이 있는데 rc={rc}\n{out}"

    def c_strict_violation_beats_unreadable(tmp):
        """⛔ 회귀: strict 축의 읽기 실패(archive 본문 디코딩)가 이미 본 기본 위반을 UNRUN 으로 덮지 않는다."""
        r = full(tmp)
        edit(r / "entries" / "F-003-gamma.md", "status: open", "status: resolved")
        (r / ".archive").mkdir(exist_ok=True)
        (r / ".archive" / "F-090-gone.md").write_bytes(b"---\nstatus: open\n---\n\xff\xfe")
        rc, out = strict(r)
        assert rc == VIOLATION, f"⛔ 기본 위반 + archive 디코딩 실패인데 rc={rc}\n{out}"
        assert "UNRUN" not in out.splitlines()[-1], f"⛔ 마지막 판정 줄이 UNRUN 이다\n{out}"

    def c_queue_rows_contract(tmp):
        """⛔ 계약: `IDX_ROW` 는 문서 전체 표 행(배출이 빌려 쓴다) · `queue_rows` 는 대기열 절 · 펜스 밖만."""
        t = ("# I\n\n## 대기열\n\n| F-001 | a |\n### 하위\n| F-002 | b |\n\n## 재번호 이력\n\n| F-003 | c |\n"
             "\n## 다음 ID\n\n```\n## 대기열\n| F-004 | 펜스 |\n```\n")
        assert IDX_ROW.findall(t) == ["F-001", "F-002", "F-003", "F-004"], f"IDX_ROW 뜻이 바뀌었다 {IDX_ROW.findall(t)}"
        assert queue_rows(t) == ["F-001", "F-002"], f"queue_rows={queue_rows(t)}"

    def c_measure_fields_bad(tmp):
        """F-450 · README §4 측정 필드 — 비정규 axis · 없는 recurs_of · 레지스트리 밖 canonical 은 각각 위반."""
        r = full(tmp)
        edit(r / "entries" / "F-002-beta.md", "status: open\n",
             "status: open\naxis: bogus\nrecurs_of: F-777\ncanonical: ~/dev/gone/REPORT.md\n")
        rc, out = strict(r)
        for line in ("axis 값 비정규(", "recurs_of 대상 부재: 1", "canonical 정본 경로(레지스트리 밖 · 부재): 1"):
            assert rc == VIOLATION and line in out, f"⛔ 측정 필드 위반 {line!r} 를 놓쳤다 rc={rc}\n{out}"

    def c_measure_fields_ok(tmp):
        """정상 측정 필드는 통과 — archive 번호를 가리키는 recurs_of · 레지스트리 안 canonical."""
        r = full(tmp)
        (r / "_salvage-external").mkdir()
        (r / "_salvage-external" / "r.md").write_text("x", encoding="utf-8")
        edit(r / "entries" / "F-002-beta.md", "status: open\n",
             "status: open\naxis: review\nrecurs_of: F-090\ncanonical: _salvage-external/r.md\n")
        rc, out = strict(r)
        assert rc == OK, f"⛔ 정상 측정 필드를 위반으로 셌다 rc={rc}\n{out}"

    def _queue8(r, one_liners):
        rows = "".join(f"| {s[:5]} | 2026-10-29 | `hole` | x-{s[6:]} | {one_liners[s]} | self | open | [{s[:5]}](entries/{s}.md) |\n"
                       for s in LIVE)
        t = (r / "INDEX.md").read_text(encoding="utf-8")
        head, rest = t.split("## 대기열", 1)
        tail = rest.split("\n## ", 1)[1]
        hdr = "| ID | 날짜 | class | failure_class | 한 줄 | 탐지자 | status | 문서 |\n|---|---|---|---|---|---|---|---|\n"
        (r / "INDEX.md").write_text(head + "## 대기열\n\n" + hdr + rows + "\n## " + tail, encoding="utf-8")

    def c_oneliner_other_title(tmp):
        """⛔ 회귀(F-449): 한 줄이 남의 title 을 달고 있으면 위반 — 중복이 아니어도(혼자 틀린 행) 잡는다."""
        r = full(tmp)
        _queue8(r, {s: f"제목 {s}" for s in LIVE} | {"F-001-alpha": "제목 F-003-gamma"})
        rc, out = strict(r)
        assert rc == VIOLATION and "INDEX 한 줄 ↔ 남의 title(F-449): 1" in out and "F-001: INDEX.md:" in out, \
            f"⛔ 남의 title 을 단 INDEX 한 줄을 놓쳤다 rc={rc}\n{out}"

    def c_oneliner_own_title_ok(tmp):
        r = full(tmp)
        _queue8(r, {s: f"제목 {s}" for s in LIVE})
        rc, out = strict(r)
        assert rc == OK and "INDEX 한 줄 ↔ 남의 title(F-449): 0" in out, f"⛔ 자기 title 한 줄을 위반으로 셌다 rc={rc}\n{out}"

    # ── S3 · F-1035 — owner 어휘 · 중복 ID · 미등재 · 유형 불일치가 --strict 비0
    def quiet_check(r, strict):
        import io
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = check(r, strict)
        return rc, buf.getvalue()

    def with_fm(r, slug, extra):
        p = r / "entries" / f"{slug}.md"
        p.write_text(p.read_text(encoding="utf-8").replace("status: ", extra + "status: ", 1), encoding="utf-8")

    def c_s3_owner_violation(tmp):
        r = mk(tmp, [("F-001-a", "open")], idx_rows="| F-001 | x |\n")
        with_fm(r, "F-001-a", "owner: self\n")
        rc, out = quiet_check(r, False)
        assert rc == OK and "owner 표 밖 값" in out and "owner=self" in out, f"⛔ 기본 모드는 보고 줄 · 통과여야 한다 rc={rc}\n{out}"
        rc, out = quiet_check(r, True)
        assert rc == VIOLATION and "owner 표 밖 1" in out, f"⛔ --strict 가 표 밖 owner 를 놓쳤다 rc={rc}\n{out}"

    def c_s3_owner_ok(tmp):
        ents = [(f"F-00{i}-a{i}", "open") for i in range(1, 7)]
        r = mk(tmp, ents, idx_rows="".join(f"| F-00{i} | x |\n" for i in range(1, 7)))
        for (sl, _), v in zip(ents, ("wave-kit", "local-hooks", "user-claude-md", "project-claude-md:demo", "memory", "cc")):
            with_fm(r, sl, f"owner: {v}\n")
        rc, out = quiet_check(r, True)
        assert rc == OK and "owner 표 밖 값" in out and ": 0" in out.split("owner 표 밖 값", 1)[1].split("\n", 1)[0], f"⛔ 표 안 값을 위반으로 셌다 rc={rc}\n{out}"

    def c_hyg_dup_strict(tmp):
        r = mk(tmp, [("F-032-one", "open"), ("F-032-two", "open")], idx_rows="| F-032 | x |\n")
        rc, out = quiet_check(r, True)
        assert rc == VIOLATION and "중복 ID" in out, f"⛔ --strict 중복 ID rc={rc}"

    def c_hyg_unlisted_strict(tmp):
        r = mk(tmp, [("F-001-a", "open"), ("F-002-b", "open")], idx_rows="| F-001 | x |\n")
        rc, out = quiet_check(r, True)
        assert rc == VIOLATION and "INDEX 미등재 엔트리                 : 1" in out, f"⛔ --strict 미등재 rc={rc}\n{out}"

    def c_hyg_class_mismatch_strict(tmp):
        r = mk(tmp, [("F-001-a", "open"), ("F-002-b", "open")], idx_rows="| F-001 | x |\n| F-002 | x |\n")
        with_fm(r, "F-001-a", "failure_class: one-shape\n")
        with_fm(r, "F-002-b", "failure_class: other-shape\nrecurs_of: F-001\n")
        p = r / "entries" / "F-002-b.md"
        p.write_text(p.read_text(encoding="utf-8").replace("date: 2026-11-01", "date: 2026-12-15", 1), encoding="utf-8")
        rc, out = quiet_check(r, False)
        assert rc == OK and "recurs_of 클래스 불일치: 1" in out, f"⛔ 기본 모드는 WARN 줄 · 통과 rc={rc}\n{out}"
        rc, out = quiet_check(r, True)
        assert rc == VIOLATION and "유형 불일치 1" in out, f"⛔ --strict 가 유형 불일치를 놓쳤다 rc={rc}\n{out}"

    for n, f in [("s3-owner-vocab-violation", c_s3_owner_violation), ("s3-owner-vocab-ok", c_s3_owner_ok),
                 ("hyg-dup-id-strict", c_hyg_dup_strict), ("hyg-unlisted-strict", c_hyg_unlisted_strict),
                 ("hyg-class-mismatch-strict", c_hyg_class_mismatch_strict)]:
        cases += 1
        case(n, f)

    for n, f in [("ok", c_ok), ("row-without-link", c_row_without_link), ("resolved-remains", c_resolved), ("dup-id", c_dup),
                 ("archive-id-reuse", c_reuse), ("empty-denominator-unrun", c_unrun),
                 ("strict-no-index-unrun", c_strict_no_index),
                 ("index-orphan-row", c_index_orphan),
                 ("archived-row-is-stale", c_archived_row_is_stale),
                 ("index-unreadable-unrun", c_index_unreadable_unrun),
                 ("index-bad-utf8-unrun", c_index_bad_utf8_unrun),
                 ("archive-enumeration-failure-unrun", c_archive_enumeration_failure_unrun),
                 ("entry-bad-utf8-unrun", c_entry_bad_utf8_unrun),
                 ("malformed-filename", c_malformed_filename),
                 ("underscore-not-entry", c_underscore_not_flagged),
                 ("missing-status-line", c_missing_status)]:
        cases += 1
        case(n, f)

    def both(root, ledger=None):
        """기본 모드와 --strict 가 같은 판정 · 출력을 내는지 원장 인자까지 같이 본다."""
        got = []
        for s in (False, True):
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                rc = check(root, s, ledger=ledger)
            got.append((rc, buf.getvalue()))
        assert got[0] == got[1], f"⛔ 기본 모드와 --strict 가 갈렸다\n{got[0][1]}"
        return got[1]

    def fm_add(root, slug, extra):
        # extra 가 date 를 주면 fixture 의 기본 date 줄을 바꾼다 — 두 줄이면 앞의 기본값이 이긴다(첫 date 줄을 읽는다)
        m = re.match(r"date: (\S+)\n", extra)
        if m:
            edit(root / "entries" / f"{slug}.md", "date: 2026-11-01\n", f"date: {m.group(1)}\n")
            extra = extra[m.end():]
        edit(root / "entries" / f"{slug}.md", "status: open\n", "status: open\n" + extra)

    def promoted_ledger(tmp, ids):
        p = pathlib.Path(tmp) / "ledger.md"
        obs = "".join(f"- 관측 #{k + 1}: **{i}** — 같은 기전\n" for k, i in enumerate(ids))
        p.write_text(f"# 원장\n\n### D-9: probe (트랙 D 관측 #1)\n\n{obs}- ✅ **승격 완료 (2026-01-01)**: 반영처 = x\n\n### D-10: 대기\n\n- 관측 #1: **F-003**\n",
                     encoding="utf-8")
        return p

    def c_applied_value_invalid(tmp):
        r = full(tmp)
        fm_add(r, "F-002-beta", "applied: bogus\n")
        rc, out = both(r)
        assert rc == OK and "[WARN] applied 값 위반: 1" in out, f"⛔ 비정규 applied 를 놓쳤거나 exit 가 바뀌었다 rc={rc}\n{out}"

    def c_f1223_applied_none(tmp):   # 값 문법은 fz_readers.APPLIED_VALUES 한 곳이다 — `none` 은 규약 밖(출하 대조 · 배출과 같은 판정)
        r = full(tmp)
        fm_add(r, "F-002-beta", "applied: none\n")
        rc, out = both(r)
        assert rc == OK and "[WARN] applied 값 위반: 1" in out, f"⛔ applied: none 을 정규 값으로 읽었다 rc={rc}\n{out}"

    def c_applied_ref_missing(tmp):
        r = full(tmp)
        fm_add(r, "F-002-beta", "applied: full\n")
        rc, out = both(r)
        assert rc == OK and "[WARN] applied_ref 누락: 1" in out, f"⛔ ref 없는 full 을 놓쳤다 rc={rc}\n{out}"

    def c_applied_ref_pending(tmp):
        r = full(tmp)
        fm_add(r, "F-002-beta", "applied: partial\napplied_ref: pending\n")
        rc, out = both(r)
        assert rc == OK and "[WARN] applied_ref 누락: 0" in out and "[WARN] applied 값 위반: 0" in out, f"⛔ pending 을 위반으로 셌다\n{out}"

    def c_fm_value_rule(tmp):
        # F-847 ④ ⑥ — 빈 `axis:` 는 다음 줄을 값으로 읽지 않는다 · 따옴표 · 주석은 값이 아니다(공용 판독 fz_readers)
        r = full(tmp)
        fm_add(r, "F-002-beta", 'axis:\napplied: "full"  # 메모\napplied_ref: abc1234\n')
        rc, out = both(r)
        axis = next((ln for ln in out.splitlines() if "axis 값 비정규" in ln), "")
        assert rc == OK and "[WARN] applied 값 위반: 0" in out and "[WARN] applied_ref 누락: 0" in out and axis.endswith(": 0"), \
            f"⛔ 따옴표 · 주석 applied 나 빈 axis 다음 줄을 값으로 읽었다 rc={rc}\n{out}"

    def c_index_inline_backticks(tmp):
        # F-847 ③ — INDEX 의 인라인 ```코드``` 줄은 울타리를 열지 않는다(옛 토글 판독은 뒤 표 행을 전부 숨겨 미등재로 셌다)
        r = full(tmp)
        idx = r / "INDEX.md"
        idx.write_text(idx.read_text(encoding="utf-8").replace("\n", "\n```cfg``` 는 인라인 코드다 — 울타리가 아니다\n", 1), encoding="utf-8")
        rc, out = both(r)
        assert rc == OK, f"⛔ 인라인 백틱 줄 뒤 INDEX 행을 못 읽었다 rc={rc}\n{out}"

    def c_reflect_heading_only(tmp):
        r = full(tmp)
        p = r / "entries" / "F-002-beta.md"
        p.write_text(p.read_text(encoding="utf-8") + "\n## 반영 (probe · 2026-11-08)\n\n- 일부만 고쳤다\n", encoding="utf-8")
        rc, out = both(r)
        for line in ("[WARN] applied 값 위반: 0", "[WARN] applied_ref 누락: 0", "[WARN] recurs_of 클래스 불일치: 0"):
            assert rc == OK and line in out, f"⛔ 반영 머리만 있는 엔트리가 축에 걸렸다 {line!r}\n{out}"

    def c_promoted_live(tmp):
        r = full(tmp)
        rc, out = both(r, promoted_ledger(tmp, ["F-002"]))
        assert rc == OK and "[WARN] 승격 완료 근거 잔존: 1" in out and "F-002" in out, f"⛔ 승격 완료 근거 잔존을 놓쳤다 rc={rc}\n{out}"
        assert "F-003" not in out.split("승격 완료 근거 잔존")[1].split("\n  ")[0], "⛔ 승격 안 된 절의 관측을 셌다"

    def c_promoted_applied_ok(tmp):
        r = full(tmp)
        fm_add(r, "F-002-beta", "applied: full\napplied_ref: abc1234\n")
        rc, out = both(r, promoted_ledger(tmp, ["F-002"]))
        assert rc == OK and "[WARN] 승격 완료 근거 잔존: 0" in out, f"⛔ applied: full 근거를 잔존으로 셌다\n{out}"

    def c_promoted_no_ledger(tmp):
        rc, out = both(full(tmp))
        assert rc == OK and "[WARN] 승격 완료 근거 잔존: 미판정(--ledger 없음)" in out, f"⛔ 원장 없이 0 으로 위장했다\n{out}"

    def modes(root, ledger=None):
        """(기본, --strict) 각각 (rc, 출력) — 유형 불일치(S3 · F-1035)는 --strict 에서만 판정을 바꾼다. 판정 줄(끝 줄) 앞 출력은 같아야 한다."""
        got = []
        for s in (False, True):
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                rc = check(root, s, ledger=ledger)
            got.append((rc, buf.getvalue()))
        assert got[0][1].splitlines()[:-1] == got[1][1].splitlines()[:-1], f"⛔ 판정 줄 밖 출력이 갈렸다\n{got[0][1]}\n---\n{got[1][1]}"
        return got

    def c_recurs_mismatch_new(tmp):
        r = full(tmp)
        fm_add(r, "F-003-gamma", "failure_class: other-class\n")
        fm_add(r, "F-002-beta", "date: 2026-11-09\nfailure_class: my-class\nrecurs_of: F-003\n")
        (rc, out), (rc_s, out_s) = modes(r)
        assert rc == OK and "[WARN] recurs_of 클래스 불일치: 1" in out, f"⛔ 새 엔트리의 클래스 불일치를 놓쳤다 rc={rc}\n{out}"
        assert rc_s == VIOLATION and "유형 불일치 1" in out_s.splitlines()[-1], f"⛔ --strict 가 유형 불일치를 위반으로 세지 않았다 rc={rc_s}\n{out_s}"

    def c_recurs_mismatch_legacy(tmp):
        r = full(tmp)
        fm_add(r, "F-003-gamma", "failure_class: other-class\n")
        fm_add(r, "F-002-beta", "date: 2026-10-01\nfailure_class: my-class\nrecurs_of: F-003\n")
        rc, out = both(r)
        assert rc == OK and "[WARN] recurs_of 클래스 불일치: 0" in out and "[INFO] recurs_of 클래스 불일치(" in out, f"⛔ 옛 엔트리를 WARN 으로 셌다\n{out}"

    def c_recurs_distinct_ok(tmp):
        r = full(tmp)
        fm_add(r, "F-003-gamma", "failure_class: other-class\n")
        fm_add(r, "F-002-beta", "date: 2026-11-09\nfailure_class: my-class\nrecurs_of: F-003\ndistinct_cause: 다른 기전\n")
        rc, out = both(r)
        assert rc == OK and "[WARN] recurs_of 클래스 불일치: 0" in out and "[INFO] recurs_of" not in out, f"⛔ distinct_cause 를 무시했다\n{out}"

    def c_new_axes_strict_same(tmp):
        r = full(tmp)
        fm_add(r, "F-003-gamma", "failure_class: other-class\napplied: bogus\n")
        fm_add(r, "F-002-beta", "date: 2026-11-09\nfailure_class: my-class\nrecurs_of: F-003\napplied: full\n")
        (rc, out), (rc_s, out_s) = modes(r, promoted_ledger(tmp, ["F-003"]))   # F-003 은 applied: bogus — 넷 축이 모두 1건씩 난다
        # 넷 축 중 recurs_of 클래스 불일치만 --strict 판정을 바꾼다(S3 · F-1035) — 판정 줄 앞 출력은 modes 가 같다고 본다
        assert rc_s == VIOLATION and out_s.splitlines()[-1].endswith("유형 불일치 1"), f"⛔ --strict 판정 줄\n{out_s}"
        marked = [ln for ln in out.splitlines() if "[WARN]" in ln or "[INFO]" in ln]
        assert rc == OK and len(marked) >= 8, f"⛔ 새 축 출력이 모자라다 rc={rc}\n{out}"
        rest = "\n".join(ln for ln in out.splitlines() if "[WARN]" not in ln and "[INFO]" not in ln)
        _, clean = both(full(pathlib.Path(tmp) / "clean"), promoted_ledger(pathlib.Path(tmp) / "clean", []))
        clean_rest = "\n".join(ln for ln in clean.splitlines() if "[WARN]" not in ln and "[INFO]" not in ln)
        assert rest.replace(str(r), "R") == clean_rest.replace(str(pathlib.Path(tmp) / "clean" / "reg"), "R"), \
            f"⛔ 표지 줄 밖 출력이 바뀌었다\n{rest}\n---\n{clean_rest}"

    def c_apply_now_listed(tmp):
        """F-071 — recurs_of 사슬 관측 3(live 포함)이면 apply-now 후보로 낸다 · 판정(exit)은 그대로."""
        r = full(tmp)
        fm_add(r, "F-002-beta", "recurs_of: F-001\n")
        fm_add(r, "F-003-gamma", "recurs_of: F-002\n")
        rc, out = both(r)
        assert rc == OK and "[INFO] apply-now 후보(recurs_of 사슬 ID + 재관측 절 ≥3 · live 포함): 1" in out \
            and "[INFO] F-001 관측 3 — live F-001, F-002, F-003" in out, f"⛔ 관측 3 사슬을 후보로 내지 않았다 rc={rc}\n{out}"

    def c_apply_now_two_not_listed(tmp):
        r = full(tmp)
        fm_add(r, "F-002-beta", "recurs_of: F-001\n")
        rc, out = both(r)
        assert rc == OK and "[INFO] apply-now 후보(recurs_of 사슬 ID + 재관측 절 ≥3 · live 포함): 0" in out, f"⛔ 관측 2 를 후보로 냈다\n{out}"

    def c_apply_now_through_archive(tmp):
        """사슬이 archive 를 지나도 센다 — 뿌리가 배출됐어도 live 재발이 남으면 후보다."""
        r = full(tmp)
        fm_add(r, "F-002-beta", "recurs_of: F-090\n")
        fm_add(r, "F-003-gamma", "recurs_of: F-002\n")
        rc, out = both(r)
        assert rc == OK and "[INFO] F-090 관측 3 — live F-002, F-003" in out, f"⛔ archive 뿌리 사슬을 놓쳤다\n{out}"

    DISP = ("\n## 다음 판 판정 (2026-11-09 round 2)\n\n"
            "- 열어 둠: 데이터 — 엔트리 처방이 두 번째 관측 또는 측정을 조건으로 건다. 이번 판에는 관측이 없다\n")
    REOBS = "\n## 재관측 2026-11-10 — 같은 기제\n\n두 번째 관측 본문\n"

    def append(root, slug, extra):
        p = root / "entries" / f"{slug}.md"
        p.write_text(p.read_text(encoding="utf-8") + extra, encoding="utf-8")

    def c_r3_reobs_after(tmp):
        """재관측 절이 열어 둠('관측 없음') 처분 뒤에 붙었다 — 대기 사유가 풀린 후보. 펜스 안 인용 절은 세지 않는다."""
        r = full(tmp)
        append(r, "F-002-beta", DISP + REOBS)
        append(r, "F-003-gamma", DISP + "\n```\n## 재관측 2026-11-10 — 인용\n```\n")
        rc, out = both(r)
        assert rc == OK and "[WARN] 재관측 · 관측 없음 처분 모순: 1" in out and "entries/F-002-beta: 재관측 절" in out, \
            f"⛔ 처분 뒤 재관측을 놓쳤거나 펜스 안 인용을 셌다 rc={rc}\n{out}"

    def c_r3_reobs_before(tmp):
        """F-171 꼴 — 재관측 절이 '관측이 없다' 판정보다 앞에 있다. 판정 뒤만 보는 검사는 놓친다."""
        r = full(tmp)
        append(r, "F-002-beta", REOBS + DISP)
        rc, out = both(r)
        assert rc == OK and "[WARN] 재관측 · 관측 없음 처분 모순: 1" in out and "entries/F-002-beta: 재관측 절" in out, \
            f"⛔ 판정보다 앞의 재관측 절을 놓쳤다 rc={rc}\n{out}"

    def c_r3_recurs_inbound(tmp):
        """다른 엔트리가 recurs_of 로 가리키는데(재발 유입) 처분은 '관측 없음' 이다."""
        r = full(tmp)
        fm_add(r, "F-003-gamma", "recurs_of: F-002\n")
        append(r, "F-002-beta", DISP)
        rc, out = both(r)
        assert rc == OK and "[WARN] 재관측 · 관측 없음 처분 모순: 1" in out and "entries/F-002-beta: recurs_of 유입 F-003" in out, \
            f"⛔ recurs_of 유입을 놓쳤다 rc={rc}\n{out}"

    def c_r3_boilerplate(tmp):
        """같은 열어 둠 사유가 BOILER_MIN 건이면 WARN · 하나 모자라면 0."""
        r = full(tmp)
        extra = [("F-004-delta", "| F-004 | x | [F-004](entries/F-004-delta.md) |\n"),
                 ("F-005-epsilon", "| F-005 | x | [F-005](entries/F-005-epsilon.md) |\n")]
        for s in LIVE:
            append(r, s, DISP)
        for s, row in extra:
            (r / "entries" / f"{s}.md").write_text(entry_text(s, f"제목 {s}", f"머리 {s}", body(s)), encoding="utf-8")
            edit(r / "INDEX.md", "| F-003 | x | [F-003](entries/F-003-gamma.md) |\n",
                 "| F-003 | x | [F-003](entries/F-003-gamma.md) |\n" + row)
        append(r, "F-004-delta", DISP)
        rc4, out4 = both(r)
        append(r, "F-005-epsilon", DISP)
        rc5, out5 = both(r)
        want = f"[WARN] 같은 열어 둠 사유 ≥{BOILER_MIN}"
        assert rc4 == rc5 == OK and f"{want}: 0" in out4 and f"{want}: 1" in out5 and "5건 '데이터 — " in out5, \
            f"⛔ 일괄 사유 문턱이 어긋났다 rc={rc4}/{rc5}\n{out5}"

    for n, f in [("r3-reobserve-contradicts-latest-open", c_r3_reobs_after),
                 ("r3-reobserve-before-open-still-caught", c_r3_reobs_before),
                 ("r3-recurs-inbound-contradicts-open", c_r3_recurs_inbound),
                 ("r3-boilerplate-open-reason-warn", c_r3_boilerplate)]:
        cases += 1
        case(n, f)

    for n, f in [("f071-apply-now-listed", c_apply_now_listed), ("f071-two-observations-not-listed", c_apply_now_two_not_listed),
                 ("f071-chain-through-archive", c_apply_now_through_archive)]:
        cases += 1
        case(n, f)

    for n, f in [("applied-value-invalid-warn", c_applied_value_invalid), ("f1223-applied-none-outside-grammar", c_f1223_applied_none),
                 ("applied-ref-missing-warn", c_applied_ref_missing),
                 ("applied-ref-pending-ok", c_applied_ref_pending), ("fm-value-rule-quoted-comment-empty", c_fm_value_rule),
                 ("index-inline-backticks-not-fence", c_index_inline_backticks),
                 ("reflect-heading-only-no-warn", c_reflect_heading_only),
                 ("promoted-evidence-live", c_promoted_live), ("promoted-evidence-applied-ok", c_promoted_applied_ok),
                 ("promoted-evidence-no-ledger-unjudged", c_promoted_no_ledger), ("recurs-class-mismatch-new", c_recurs_mismatch_new),
                 ("recurs-class-mismatch-legacy-info", c_recurs_mismatch_legacy), ("recurs-distinct-cause-ok", c_recurs_distinct_ok),
                 ("new-axes-strict-same-output", c_new_axes_strict_same)]:
        cases += 1
        case(n, f)

    for n, f in [("strict-clean-ok", c_strict_clean), ("strict-out-of-queue-row", c_strict_out_of_queue),
                 ("strict-queue-heading-missing", c_strict_queue_heading_missing),
                 ("strict-orphan-outside-queue", c_strict_orphan_outside_queue),
                 ("strict-applied-legacy-conflict", c_strict_applied_legacy),
                 ("strict-applied-eject-row-conflict", c_strict_applied_eject_row),
                 ("strict-applied-absent-unrun", c_strict_applied_absent_unrun),
                 ("strict-eject-module-unrun", c_strict_eject_module_unrun),
                 ("strict-dup-title", c_strict_dup_title), ("strict-dup-h1", c_strict_dup_h1),
                 ("strict-dup-body", c_strict_dup_body), ("strict-dump-outside-fence", c_strict_dump),
                 ("strict-archive-bad-utf8-unrun", c_strict_archive_bad_utf8_unrun),
                 ("strict-violation-dominates-unjudged", c_strict_violation_dominates),
                 ("strict-violation-beats-unreadable", c_strict_violation_beats_unreadable),
                 ("queue-rows-contract", c_queue_rows_contract),
                 ("measure-fields-bad", c_measure_fields_bad), ("measure-fields-ok", c_measure_fields_ok),
                 ("oneliner-other-title", c_oneliner_other_title), ("oneliner-own-title-ok", c_oneliner_own_title_ok)]:
        cases += 1
        case(n, f)

    # ── 출구 축(README §0 — 조건 · 기한 · 소유자) · 기한 지남 · apply-now 재관측 절 ──
    EXIT_AX = "[--strict] 출구 없는 엔트리: "

    def run_exit(root, days=None, today="2026-12-15"):
        """출구 축은 기준일 · 임계를 받는다 — 기본 모드와 --strict 가 같은 판정 · 출력인지 함께 본다."""
        got = []
        for s_ in (False, True):
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                rc = check(root, s_, deadline_days=days, today=datetime.date.fromisoformat(today))
            got.append((rc, buf.getvalue()))
        assert got[0] == got[1], f"⛔ 기본 모드와 --strict 가 갈렸다\n{got[0][1]}"
        return got[1]

    def c_exit_clean(tmp):
        rc, out = run_exit(full(tmp))
        assert rc == OK and f"{EXIT_AX}0\n" in out and "[INFO] 출구 없음 내역: 조건 0 · 기한 0 · 소유자 0" in out, \
            f"⛔ 출구를 다 가진 정상 대조를 위반으로 셌다 rc={rc}\n{out}"

    def exit_bad(old, new, why):
        def fn(tmp):
            r = full(tmp)
            edit(r / "entries" / "F-002-beta.md", old, new)
            rc, out = run_exit(r)
            assert rc == VIOLATION and f"{EXIT_AX}1\n" in out and f"entries/F-002-beta: {why}" in out \
                and "출구 없음 1" in out and "VIOLATION:" in out, f"⛔ 출구 없음({why})을 놓쳤다 rc={rc}\n{out}"
        return fn

    def exit_ok(edits, what):
        def fn(tmp):
            r = full(tmp)
            for slug, old, new in edits:
                edit(r / "entries" / f"{slug}.md", old, new)
            rc, out = run_exit(r)
            assert rc == OK and f"{EXIT_AX}0\n" in out, f"⛔ {what} 을 출구 없음으로 셌다 rc={rc}\n{out}"
        return fn

    def c_exit_body_only(tmp):
        """가장 넓게 해석한 인접 입력 — 조건 줄이 본문에만 있으면 frontmatter 조건이 아니다."""
        r = full(tmp)
        p = r / "entries" / "F-002-beta.md"
        edit(p, "exit_condition: 시험 조건\n", "")
        p.write_text(p.read_text(encoding="utf-8") + "\nexit_condition: 본문에 적은 조건\n", encoding="utf-8")
        rc, out = run_exit(r)
        assert rc == VIOLATION and f"{EXIT_AX}1\n" in out, f"⛔ 본문 조건 줄을 frontmatter 조건으로 읽었다 rc={rc}\n{out}"

    def overdue_at(due, want):
        def fn(tmp):
            r = full(tmp)
            edit(r / "entries" / "F-002-beta.md", "date: 2026-11-01\n", f"date: 2026-11-01\ndeadline: {due}\n")
            rc, out = run_exit(r, today="2026-12-15")
            assert rc == OK and f"[INFO] 기한 지남: {want} (" in out, f"⛔ deadline {due} · 기준일 2026-12-15 에서 지남 {want} 이 아니다\n{out}"
        return fn

    def c_deadline_days_moves(tmp):
        """--deadline-days 를 기본과 다른 값으로 주면 결과가 바뀐다(하드코딩 아님)."""
        r = full(tmp)
        _, a = run_exit(r, days=None)
        _, b = run_exit(r, days=30)
        assert "[INFO] 기한 지남: 0 (" in a and "[INFO] 기한 지남: 3 (" in b and "시계+30일" in b, \
            f"⛔ 임계가 움직이지 않는다\n{a}\n---\n{b}"

    def c_two_cli_agree(tmp):
        """두 CLI 일치 — 같은 입력 · 기준일 · 임계에서 위생 '기한 지남' 수 = stale 수(기한 계산은 한 곳)."""
        r = full(tmp)
        edit(r / "entries" / "F-002-beta.md", "date: 2026-11-01\n", "date: 2026-11-01\ndeadline: 2026-12-14\n")
        fm_add(r, "F-003-gamma", "last_observed: 2026-12-10\n")
        st = _stale_module()
        for days, want in ((30, 2), (90, 1)):
            _, out = run_exit(r, days=days)
            n = len(st.audit(r, days, datetime.date(2026, 12, 15))["stale"])
            assert n == want and f"[INFO] 기한 지남: {n} (" in out, f"⛔ days={days}: stale {n} · 위생 출력 불일치(기대 {want})\n{out}"

    def c_exit_stale_module_unrun(tmp):
        """⛔ 기한 계산기를 못 읽으면 출구 축은 미판정이다 — 위반 0 으로 읽지 않는다."""
        g = globals()
        real = g["_stale_module"]

        def boom():
            raise ImportError("주입된 모듈 고장")

        import types
        r = full(tmp)
        for fake in (boom, lambda: types.SimpleNamespace(DEFAULT_DAYS=90),      # 로딩 실패 · 이름 빠진 모듈 · 정수 아닌 기본 일수
                     lambda: types.SimpleNamespace(DEFAULT_DAYS="90", deadline_of=lambda *a: (None, None))):
            g["_stale_module"] = fake
            try:
                rc, out = run_exit(r)
            finally:
                g["_stale_module"] = real
            assert rc == UNRUN and "UNRUN: 기한 계산기" in out, f"⛔ 기한 계산기 고장인데 rc={rc}\n{out}"

    REOBS2 = "\n## 재관측 2026-11-10\n\n- 다시 봤다\n\n## 재관측 2026-11-20\n\n- 또 봤다\n"

    def reobs_case(tail, want, what):
        def fn(tmp):
            r = full(tmp)
            p = r / "entries" / "F-001-alpha.md"
            p.write_text(p.read_text(encoding="utf-8") + tail, encoding="utf-8")
            rc, out = run_exit(r)
            assert rc == OK and f"[INFO] apply-now 후보(recurs_of 사슬 ID + 재관측 절 ≥3 · live 포함): {want}" in out, \
                f"⛔ {what}\n{out}"
            if want:
                assert "[INFO] F-001 관측 3 — live F-001" in out, f"⛔ 엔트리 1 + 재관측 절 2 = 관측 3 이 아니다\n{out}"
        return fn

    def c_drain(tmp):
        """F-761 — 수리를 적은 출구가 미수리면 DRAIN_UNFIXED(exit 1) · applied: full 이면 DRAIN_OK · 관찰 출구(`관측`)는 세지 않는다.
        2026-12-10 — 판별 출구는 처분 대기 · 종류 없는 출구는 종류 없음으로 센다(접두 없는 수리 출구 32건이 밖에 있었다)."""
        r = mk(tmp, [("F-001-a", "open"), ("F-002-b", "open"), ("F-003-c", "open"), ("F-004-d", "open"), ("F-005-e", "open")])
        edit(r / "entries" / "F-001-a.md", "exit_condition: 시험 조건\n", "exit_condition: 반영: 검사 수리 → applied: full\n")
        edit(r / "entries" / "F-002-b.md", "exit_condition: 시험 조건\n", "exit_condition: apply-now(재발 ≥3): 수리\napplied: partial\n")
        edit(r / "entries" / "F-003-c.md", "exit_condition: 시험 조건\n", "exit_condition: 관측: 반영 완료 주장마다 재실행을 확보한다\n")
        edit(r / "entries" / "F-004-d.md", "exit_condition: 시험 조건\n", "exit_condition: 검사기가 꼴을 잡으면 나간다\n")
        edit(r / "entries" / "F-005-e.md", "exit_condition: 시험 조건\n", "exit_condition: 판별 fz 를 바꾸지 않는다 — 정기 처분에서 rejected\n")
        (r / "entries" / "_TEMPLATE.md").write_text("---\nexit_condition: 반영: <고칠 곳>\n---\n", encoding="utf-8")
        (r / "entries" / "F-006-f.md").write_text("---\nid: F-006\nstatus: open\nrecheck_on: model-generation/acme/m1\n"
                                                  "exit_condition: 반영: 세대 교체 sweep 에서 제거 시험\n---\n", encoding="utf-8")

        def run():
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                rc = drain(r)
            return rc, buf.getvalue()
        rc, out = run()
        assert rc == VIOLATION and "미수리 F-001" in out and "미수리 F-002" in out and "F-003" not in out and "_TEMP" not in out, \
            f"⛔ 미수리 둘(반영 · apply-now partial)을 잡고 관측형은 빼야 한다\n{out}"
        assert "미수리 F-004 (종류 없음" in out and "미수리 F-005 (처분 대기" in out and "관찰 대기(관측 · 트랙 D: · recheck_on — 배출 작업 밖): 2" in out and "F-006" not in out, \
            f"⛔ 종류 없는 출구 · 판별 출구를 배출 미완으로 세고 관찰 2건(관측 · recheck_on)을 따로 내야 한다\n{out}"
        edit(r / "entries" / "F-004-d.md", "status: open\n", "status: open\napplied: full\napplied_ref: abc1234\n")   # 접두 없는 출구도 고치면 수리됨
        (r / "entries" / "F-005-e.md").unlink()
        for f in ("F-001-a", "F-002-b"):
            edit(r / "entries" / f"{f}.md", "status: open\n", "status: open\napplied: full\napplied_ref: pending\n")
        edit(r / "entries" / "F-002-b.md", "applied: partial\n", "")
        rc, out = run()
        assert rc == OK and "DRAIN_OK" in out and "커밋 대기(applied_ref: pending): 2" in out, f"⛔ 둘 다 full 인데 OK 가 아니다\n{out}"
        (r / "entries" / "F-001-a.md").unlink(); (r / "entries" / "F-002-b.md").unlink(); (r / "entries" / "F-003-c.md").unlink(); (r / "entries" / "F-004-d.md").unlink(); (r / "entries" / "F-006-f.md").unlink()
        (r / "entries" / "_TEMPLATE.md").unlink()
        rc, out = run()
        assert rc == UNRUN, f"⛔ 엔트리 0 을 판정했다\n{out}"

    def c_drain_alt(tmp):
        """F-933 — 미수리 엔트리마다 대체 처분 종류(없음 · 시간 창 · 결정 · 측정)와 출구 원문 인용을 낸다. 처분 낱말 없는 '또는'(다른 수리 경로)은 없음."""
        exits = {"F-011-a": "반영: 검사기에 셀을 더한다 → applied: full",
                 "F-012-b": "반영: 경고 한 줄 → applied. 30일 안 재관측이 없으면 rejected",
                 "F-013-c": "PR 감시 진입 규칙이 생기면 반영, 아니면 기한 도래 때 expired",
                 "F-014-d": "반영: 규칙 한 줄 → applied · 또는 판별 fz 를 바꾸지 않는다 — rejected",
                 "F-015-e": "반영: 표 갱신 → applied: full · 또는 재실행 측정이 나오면 retire",
                 "F-016-f": "도구에 허용 인자를 둔다. 또는 정본에 절차를 적는다",
                 "F-017-g": "판별 fz 를 바꾸지 않는다 — 정기 처분에서 rejected",
                 "F-018-h": "반영: 규칙 한 줄 → applied: full · 또는 retire(정본이 다른 경로로 덮으면)",
                 "F-019-i": "반영: 표 한 줄 → applied: full · 또는 retire(실행에서 드물다는 측정이 나오면)",
                 "F-020-j": "반영: 버전을 고른다 → applied: full · 또는 재관측 없이 90일 뒤 처분",
                 "F-021-k": "반영: 처분 · 대조용 꼴이면 경고 → applied: full",
                 "F-022-l": "반영: 규칙 한 줄(또는 Lead 처분) · 표기 → applied · 또는 retire(드물다는 측정이 나오면)"}
        r = mk(tmp, [(k, "open") for k in exits])
        for k, v in exits.items():
            edit(r / "entries" / f"{k}.md", "exit_condition: 시험 조건\n", f"exit_condition: {v}\n")
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = drain(r)
        out = buf.getvalue()
        want = {"F-011": "대체 처분: 없음 — ", "F-012": "대체 처분: 시간 창 — 「30일 안 재관측이 없으면 rejected」",
                "F-013": "대체 처분: 시간 창 — 「기한 도래 때 expired」", "F-014": "대체 처분: 결정 — 「판별 fz 를 바꾸지 않는다 — rejected」",
                "F-015": "대체 처분: 측정 — 「재실행 측정이 나오면 retire」", "F-016": "대체 처분: 없음 — ",
                "F-017": "대체 처분: 결정 — 「판별 fz 를 바꾸지 않는다 — 정기 처분에서 rejected」",
                "F-018": "대체 처분: 결정 — 「retire(정본이 다른 경로로 덮으면)」",
                "F-019": "대체 처분: 측정 — 「retire(실행에서 드물다는 측정이 나오면)」",
                "F-020": "대체 처분: 시간 창 — 「90일 뒤 처분」", "F-021": "대체 처분: 없음 — ",
                "F-022": "대체 처분: 측정 — 「retire(드물다는 측정이 나오면)」"}
        blocks = {b.split()[0]: b for b in out.split("  미수리 ")[1:]}
        bad = [k for k, w in want.items() if w not in blocks.get(k, "")]
        assert rc == VIOLATION and not bad and "미수리 대체 처분 종류(출구 원문 인용 · F-933): 없음 3 · 시간 창 3 · 결정 3 · 측정 3" in out, \
            f"⛔ 대체 처분 종류 · 인용이 어긋난 엔트리 {bad}\n{out}"
        for k, v in exits.items():   # 인용은 출구 원문의 부분 문자열이다
            q = re.search(r"「(.*)」", blocks.get(k[:5], ""))
            assert q is None or q.group(1) in v, f"⛔ {k} 인용이 원문에 없다: {q.group(1)!r}"

    DRAIN_FIX = {   # F-968 — 동결 입력: 반영 절 둘(울타리 안 하나는 세지 않음) · 반영 없음 · applied_ref pending · 관찰 출구
        "F-031-a": ("---\nid: F-031\ndate: 2026-11-01\nstatus: open\napplied: partial\napplied_ref: abc1234\n"
                    "exit_condition: 반영: 검사기에 셀을 더한다 → applied: full\n---\n\n# F-031\n\n## 재현\n\n- x\n\n"
                    "## 반영\n\n- a\n\n```\n## 반영 (코드 안 — 세지 않는다)\n```\n\n## 반영 (2026-12-01)\n\n- b\n\n## 재관측 1 — 같은 꼴 없음\n\n- c\n"),
        "F-032-b": ("---\nid: F-032\ndate: 2026-11-01\nstatus: open\n"
                    "exit_condition: 판별 fz 를 바꾸지 않는다 — 정기 처분에서 rejected\n---\n\n# F-032\n"),
        "F-033-c": ("---\nid: F-033\ndate: 2026-11-01\nstatus: open\napplied: partial\napplied_ref: pending\n"
                    "exit_condition: 반영: 표 갱신 → applied: full · 또는 재실행 측정이 나오면 retire\n---\n\n# F-033\n\n## 반영\n\n- x\n"),
        "F-034-d": ("---\nid: F-034\ndate: 2026-11-01\nstatus: open\n"
                    "exit_condition: 관측: 같은 꼴이 다시 나오면 연다\n---\n\n# F-034\n\n## 반영\n\n- y\n"),
    }
    # 꼬리를 더하기 전 drain 이 같은 동결 입력에 낸 출력(그대로 옮김) — 꼬리 줄을 빼면 이것과 같아야 한다
    DRAIN_BEFORE_TAIL = (
        "  미수리 F-031 (partial) — 반영: 검사기에 셀을 더한다 → applied: full\n"
        "      대체 처분: 없음 — 출구 원문에 시간 창 · 결정 · 측정 처분 구절이 없다(수리만)\n"
        "  미수리 F-032 (처분 대기 — 판별) — 판별 fz 를 바꾸지 않는다 — 정기 처분에서 rejected\n"
        "      대체 처분: 결정 — 「판별 fz 를 바꾸지 않는다 — 정기 처분에서 rejected」\n"
        "  미수리 F-033 (partial) — 반영: 표 갱신 → applied: full · 또는 재실행 측정이 나오면 retire\n"
        "      대체 처분: 측정 — 「재실행 측정이 나오면 retire」\n"
        "[INFO] 미수리 대체 처분 종류(출구 원문 인용 · F-933): 없음 1 · 시간 창 0 · 결정 1 · 측정 1\n"
        "[INFO] 수리됨 · 커밋 대기(applied_ref: pending): 0\n"
        "[INFO] 관찰 대기(관측 · 트랙 D: · recheck_on — 배출 작업 밖): 1\n"
        "DRAIN_UNFIXED: 관찰 출구 밖 미처리 3건 — 미수리 · 판별 처분 대기 · 종류 없음 (읽은 엔트리 4)\n")

    def drain_fixed(tmp):
        r = pathlib.Path(tmp) / "reg"
        (r / "entries").mkdir(parents=True)
        for slug, text in DRAIN_FIX.items():
            (r / "entries" / f"{slug}.md").write_text(text, encoding="utf-8")
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = drain(r)
        return r, rc, buf.getvalue()

    def c_drain_reflection(tmp):
        """F-968 — 미수리 줄마다 반영 상태 사실 꼬리(applied · applied_ref · 반영 절 수 · 마지막 절 제목). 판단 낱말은 내지 않는다."""
        _, rc, out = drain_fixed(tmp)
        tails = [ln for ln in out.splitlines() if ln.startswith("      반영 상태: ")]
        want = ["      반영 상태: applied partial · applied_ref 있음 · 반영 절 2 · 마지막 절 「재관측 1 — 같은 꼴 없음」",
                "      반영 상태: applied 없음 · applied_ref 없음 · 반영 절 0 · 마지막 절 없음",
                "      반영 상태: applied partial · applied_ref pending · 반영 절 1 · 마지막 절 「반영」"]
        assert rc == VIOLATION and tails == want and "관측만" not in out, f"⛔ 반영 상태 꼬리가 어긋났다 {tails}\n{out}"

    def c_drain_tail_only(tmp):
        """F-968 — 꼬리 줄을 빼면 출력이 꼬리 전과 같고 exit 도 같다. 입력 파일은 바뀌지 않는다."""
        import hashlib
        r = pathlib.Path(tmp) / "reg"
        _, rc, out = drain_fixed(tmp)
        digest = lambda: {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted((r / "entries").iterdir())}
        before = digest()
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc2 = drain(r)
        rest = "".join(ln for ln in buf.getvalue().splitlines(keepends=True) if not ln.startswith("      반영 상태: "))
        assert rc == rc2 == VIOLATION and out == buf.getvalue() and rest == DRAIN_BEFORE_TAIL and digest() == before, \
            f"⛔ 꼬리 밖 출력 · exit · 입력이 바뀌었다\n{rest}"

    def c_drain_hash_before_first(tmp):
        """F-980 · F-968 — fixture 를 만든 직후(첫 drain 전) 레지스트리의 파일 집합 · 바이트 해시가 첫 호출 뒤와 같다."""
        import hashlib
        r = pathlib.Path(tmp) / "reg"
        (r / "entries").mkdir(parents=True)
        for slug, text in DRAIN_FIX.items():
            (r / "entries" / f"{slug}.md").write_text(text, encoding="utf-8")
        digest = lambda: {str(q.relative_to(r)): hashlib.sha256(q.read_bytes()).hexdigest() if q.is_file() else "dir"
                          for q in sorted(r.rglob("*"))}
        before = digest()
        with contextlib.redirect_stdout(io.StringIO()):
            rc = drain(r)
        after = digest()
        assert rc == VIOLATION and after == before, f"⛔ 첫 drain 이 레지스트리를 바꿨다 {sorted(set(after) ^ set(before))}"

    def c_drain_facts_per_block(tmp):
        """F-980 · F-968 — 미수리 블록마다(머리 줄부터 다음 머리 · INFO 줄 전까지) 그 ID 의 반영 상태 꼬리가 한 줄이다."""
        _, rc, out = drain_fixed(tmp)
        blocks, cur = {}, None
        for ln in out.splitlines():
            if ln.startswith("  미수리 "):
                cur = ln.split()[1]
                blocks[cur] = []
            elif ln.startswith("      ") and cur:
                blocks[cur].append(ln)
            else:
                cur = None
        tails = {k: [x for x in v if x.startswith("      반영 상태: ")] for k, v in blocks.items()}
        want = {"F-031": ["      반영 상태: applied partial · applied_ref 있음 · 반영 절 2 · 마지막 절 「재관측 1 — 같은 꼴 없음」"],
                "F-032": ["      반영 상태: applied 없음 · applied_ref 없음 · 반영 절 0 · 마지막 절 없음"],
                "F-033": ["      반영 상태: applied partial · applied_ref pending · 반영 절 1 · 마지막 절 「반영」"]}
        assert rc == VIOLATION and tails == want, f"⛔ 블록별 반영 상태 꼬리가 어긋났다 {tails}\n{out}"

    def c_four_digit_ids(tmp):
        """F-1001 — 번호가 네 자리가 돼도 세 자리와 같은 엔트리로 읽는다(파일명 · 등재 · H1 · 중복 ID · --drain 읽은 수와 표시 ID).
        F-100 과 F-1000 을 함께 둔다 — 앞 세 자리만 읽는 판독은 둘을 한 ID 로 접는다."""
        r = mk(tmp, [("F-100-a", "open"), ("F-1000-b", "open"), ("F-1001-c", "open")],
               idx_rows="| F-100 | x |\n| F-1000 | x |\n| F-1001 | x |\n")
        edit(r / "entries" / "F-1001-c.md", "# F-1001-c\n", "# F-1001 — 네 자리 제목\n")

        def run(fn):
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                rc = fn()
            return rc, buf.getvalue()
        rc, out = run(lambda: check(r, False))
        assert rc == OK and "파일명 규약 불일치(도구 사각지대)    : 0" in out and "중복 ID                            : 0" in out, \
            f"⛔ 네 자리 ID 엔트리를 규약 밖 · 중복으로 셌다 rc={rc}\n{out}"
        h1 = _doc_keys((r / "entries" / "F-1001-c.md").read_text(encoding="utf-8"))[1]
        assert h1 == "네 자리 제목", f"⛔ H1 에서 ID 를 다 떼지 못했다: {h1!r}"
        got = (_recurs({"recurs_of": "F-1000"}), _recurs({"recurs_of": "[F-1001, F-100]"}))
        assert got == ("F-1000", "F-1001"), f"⛔ recurs_of 의 네 자리 ID 를 잘랐다: {got}"
        (r / "entries" / "F-1000-dup.md").write_text("---\nid: F-1000\nstatus: open\n---\n", encoding="utf-8")
        rc, out = run(lambda: check(r, False))
        assert rc == VIOLATION and "중복 ID                            : 1" in out, f"⛔ 같은 네 자리 번호 두 파일을 중복으로 세지 않았다\n{out}"
        (r / "entries" / "F-1000-dup.md").unlink()
        for f in ("F-100-a", "F-1000-b", "F-1001-c"):
            edit(r / "entries" / f"{f}.md", "exit_condition: 시험 조건\n", "exit_condition: 반영: 고친다 → applied: full\n")
        rc, out = run(lambda: drain(r))
        assert rc == VIOLATION and "(읽은 엔트리 3)" in out and "미수리 F-100 (" in out and "미수리 F-1000 (" in out \
            and "미수리 F-1001 (" in out, f"⛔ --drain 이 네 자리 엔트리를 빼거나 ID 를 잘라 냈다\n{out}"

    for n, f in [("drain-unfixed-repair-entries", c_drain),
                 ("four-digit-ids", c_four_digit_ids),
                 ("drain-alt-disposition-quote", c_drain_alt),
                 ("drain-reflection-facts", c_drain_reflection),
                 ("drain-tail-only-change", c_drain_tail_only),
                 ("drain-tail-hash-before-first", c_drain_hash_before_first),
                 ("drain-facts-per-block", c_drain_facts_per_block),
                 ("exit-clean-ok", c_exit_clean),
                 ("exit-missing", exit_bad("exit_condition: 시험 조건\n", "", "조건(exit_condition)")),
                 ("exit-empty", exit_bad("exit_condition: 시험 조건\n", "exit_condition:\n", "조건(exit_condition)")),
                 ("exit-spaces-only", exit_bad("exit_condition: 시험 조건\n", "exit_condition:    \n", "조건(exit_condition)")),
                 ("exit-quotes-only", exit_bad("exit_condition: 시험 조건\n", 'exit_condition: ""\n', "조건(exit_condition)")),
                 ("exit-comment-only", exit_bad("exit_condition: 시험 조건\n", "exit_condition: # TODO\n", "조건(exit_condition)")),
                 ("exit-comment-no-space", exit_bad("exit_condition: 시험 조건\n", "exit_condition: #TODO\n", "조건(exit_condition)")),
                 ("exit-owner-comment-only", exit_bad("status: open\n", "status: open\nowner: # 나중에\n", "소유자(owner: 빈 값)")),
                 ("exit-invalid-date-no-crash", exit_bad("date: 2026-11-01\n", "date: 2026-02-30\n", "기한(date · last_observed 형식 틀림)")),
                 ("exit-observed-invalid-no-fallback", exit_bad("date: 2026-11-01\n", "date: 2026-11-01\nlast_observed: 2026-11-20 재관측\n",
                                                               "기한(date · last_observed 형식 틀림)")),
                 ("exit-body-only", c_exit_body_only),
                 ("exit-no-clock", exit_bad("date: 2026-11-01\n", "", "기한(date · last_observed · deadline 없음)")),
                 ("exit-deadline-invalid", exit_bad("date: 2026-11-01\n", "date: 2026-11-01\ndeadline: soon\n", "기한(deadline 형식 틀림)")),
                 ("exit-owner-empty", exit_bad("status: open\n", "status: open\nowner:\n", "소유자(owner: 빈 값)")),
                 ("exit-quoted-blank", exit_bad("exit_condition: 시험 조건\n", 'exit_condition: "   "\n', "조건(exit_condition)")),
                 ("exit-owner-quoted-blank", exit_bad("status: open\n", 'status: open\nowner: " "\n', "소유자(owner: 빈 값)")),
                 ("exit-deadline-only-ok", exit_ok([("F-002-beta", "date: 2026-11-01\n", "deadline: 2027-01-01\n")], "deadline 만 있는 엔트리")),
                 ("exit-owner-all-wave-kit-ok", exit_ok([(x, "status: open\n", "status: open\nowner: wave-kit\n") for x in LIVE],
                                                         "전부 owner: wave-kit")),
                 ("deadline-yesterday-overdue", overdue_at("2026-12-14", 1)), ("deadline-today-not-overdue", overdue_at("2026-12-15", 0)),
                 ("deadline-tomorrow-not-overdue", overdue_at("2026-12-16", 0)),
                 ("deadline-days-moves", c_deadline_days_moves), ("deadline-two-cli-agree", c_two_cli_agree),
                 ("exit-stale-module-unrun", c_exit_stale_module_unrun),
                 ("apply-now-reobs-two-equals-chain-three", reobs_case(REOBS2, 1, "엔트리 1 + 재관측 절 2 를 후보로 내지 않았다")),
                 ("apply-now-reobs-one-not-listed", reobs_case("\n## 재관측 2026-11-10\n\n- 한 번\n", 0, "관측 2 를 후보로 냈다")),
                 ("apply-now-reobs-fenced-not-counted",
                  reobs_case("\n## 재관측 2026-11-10\n\n- 한 번\n\n```\n## 재관측 2026-11-20\n```\n", 0, "펜스 안 재관측 절을 셌다"))]:
        cases += 1
        case(n, f)

    # ── 세대 시계(recheck_on — 기한 계산은 report_stale_findings.deadline_of) · id ↔ 파일 이름(--strict 축) · gap_type 값 표 밖([INFO]) ──
    RECHECK_WHY = "기한(recheck_on 은 class obsolescence 전용 · 꼴 model-generation/<공급자>/<기준>)"

    def c_exit_recheck_on_ok(tmp):
        """obsolescence 의 유효 recheck_on — 등록일이 90일보다 오래돼도 출구 있음 · '기한 지남' 에 오르지 않는다(세대 sweep 이 출구)."""
        r = full(tmp)
        fm_add(r, "F-002-beta", "date: 2026-01-01\nclass: obsolescence\nrecheck_on: model-generation/acme/model-a\n")
        rc, out = run_exit(r, today="2026-12-15")
        assert rc == OK and f"{EXIT_AX}0\n" in out and "[INFO] 기한 지남: 0 (" in out, f"⛔ 세대 시계 엔트리를 기한 지남 · 출구 없음으로 셌다 rc={rc}\n{out}"

    def c_exit_recheck_invalid(tmp):
        """다른 class · 형식 틀림의 recheck_on 은 출구 없음 — 사유는 recheck_on 문구(기본 '기한 없음' 문구가 아니다)."""
        for sub, extra in (("class", "class: hole\nrecheck_on: model-generation/acme/model-a\n"),
                           ("format", "class: obsolescence\nrecheck_on: acme/model-a\n")):
            exit_bad("status: open\n", "status: open\n" + extra, RECHECK_WHY)(pathlib.Path(tmp) / sub)

    ID_AX = "[--strict] id ↔ 파일 이름 번호 어긋남(live · .archive — --strict 에서만 위반): "

    def modes(root):
        """기본 · --strict 를 따로 돌린다 — id 어긋남은 두 모드의 판정이 갈리는 유일한 축이다."""
        got = []
        for s_ in (False, True):
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                rc = check(root, s_)
            got.append((rc, buf.getvalue()))
        return got

    def c_id_mismatch_live(tmp):
        r = mk(tmp, [("F-001-a", "open"), ("F-002-b", "open")], idx_rows="| F-001 | x |\n| F-002 | x |\n")
        edit(r / "entries" / "F-002-b.md", "id: F-002\n", "id: F-020\n")
        (rc0, out0), (rc1, out1) = modes(r)
        assert rc0 == OK and f"{ID_AX}1\n" in out0, f"⛔ 기본 모드가 live 어긋남을 위반으로 셌거나 보고 줄이 없다 rc={rc0}\n{out0}"
        assert rc1 == VIOLATION and f"{ID_AX}1\n" in out1 and "entries/F-002-b: id=F-020 · 파일 이름 F-002" in out1 \
            and "id 어긋남 1" in out1, f"⛔ --strict 가 live 어긋남을 놓쳤다 rc={rc1}\n{out1}"

    def c_id_mismatch_archive(tmp):
        r = mk(tmp, [("F-001-a", "open")], arc=("F-090-gone",), idx_rows="| F-001 | x |\n")
        (r / ".archive" / "F-090-gone.md").write_text("---\nid: F-091\nstatus: open\n---\n\n# F-090 — 배출\n", encoding="utf-8")
        (rc0, out0), (rc1, out1) = modes(r)
        assert rc0 == OK and f"{ID_AX}1\n" in out0, f"⛔ 기본 모드가 archive 어긋남을 위반으로 셌거나 보고 줄이 없다 rc={rc0}\n{out0}"
        assert rc1 == VIOLATION and ".archive/F-090-gone: id=F-091 · 파일 이름 F-090" in out1 and "id 어긋남 1" in out1, \
            f"⛔ --strict 가 archive 어긋남을 놓쳤다 rc={rc1}\n{out1}"

    def c_id_mismatch_default_unaffected(tmp):
        """어긋남만 있는 레지스트리(live · archive) — 기본 모드 출력이 그 축 줄 말고는 어긋남 없는 같은 레지스트리와 같다(위반 합 · 판정 불변)."""
        def build(sub, bad):
            r = mk(pathlib.Path(tmp) / sub, [("F-001-a", "open"), ("F-002-b", "open")], arc=("F-090-gone",),
                   idx_rows="| F-001 | x |\n| F-002 | x |\n")
            (r / ".archive" / "F-090-gone.md").write_text(f"---\nid: {'F-091' if bad else 'F-090'}\nstatus: open\n---\n\n# F-090 — 배출\n",
                                                          encoding="utf-8")
            if bad:
                edit(r / "entries" / "F-002-b.md", "id: F-002\n", "id: F-020\n")
            return r

        def rest(out, root):
            lines, skip = [], False
            for ln in out.replace(str(root), "R").splitlines():
                if ln.startswith("  " + ID_AX):
                    skip = True
                    continue
                if skip and ln.startswith("      "):
                    continue
                skip = False
                lines.append(ln)
            return lines
        clean, bad = build("clean", False), build("bad", True)
        (rc_c, out_c), _ = modes(clean)
        (rc_b, out_b), _ = modes(bad)
        assert rc_c == rc_b == OK and f"{ID_AX}2\n" in out_b, f"⛔ 기본 모드 판정이 어긋남으로 바뀌었다 rc={rc_c}/{rc_b}\n{out_b}"
        assert rest(out_b, bad) == rest(out_c, clean), f"⛔ 기본 모드 출력이 id 축 밖에서 바뀌었다\n{out_b}\n---\n{out_c}"

    GAP_INFO = "[INFO] gap_type 값 표 밖(live · 값 표 12개 외): "

    def c_gap_type_outside(tmp):
        """표 밖 값만 값별로 센다 — 정규값 · `-` · 빈칸(값 없음 · 주석만)은 표 밖으로 세지 않는다(빈칸 · `-` 는 따로)."""
        vals = {"F-001-a": "bogus", "F-002-b": "bogus", "F-003-c": "old-x", "F-004-d": "scope-gap", "F-005-e": "stale-premise",
                "F-006-f": "-", "F-007-g": "", "F-008-h": "# 나중에", "F-009-i": "serial retry"}
        r = mk(tmp, [(s, "open") for s in vals], idx_rows="".join(f"| {s[:5]} | x |\n" for s in vals))
        for s, v in vals.items():
            edit(r / "entries" / f"{s}.md", "status: open\n", f"status: open\ngap_type: {v}\n")
        (rc0, out0), (rc1, out1) = modes(r)
        want = f"{GAP_INFO}4 — bogus 2 · old-x 1 · serial retry 1 · 따로: 빈칸 2 · '-' 1\n"
        assert rc0 == rc1 == OK and want in out0 and want in out1, f"⛔ gap_type 표 밖 계수가 어긋났다 rc={rc0}/{rc1}\n{out0}"

    def c_gap_type_exit0(tmp):
        """표 밖 값만 있는 레지스트리 — [INFO] 줄은 나지만 기본 · --strict 둘 다 exit 0."""
        r = mk(tmp, [("F-001-a", "open"), ("F-002-b", "open")], idx_rows="| F-001 | x |\n| F-002 | x |\n")
        for s in ("F-001-a", "F-002-b"):
            edit(r / "entries" / f"{s}.md", "status: open\n", "status: open\ngap_type: bogus\n")
        (rc0, out0), (rc1, out1) = modes(r)
        assert rc0 == OK and rc1 == OK and f"{GAP_INFO}2 — bogus 2 · " in out1 and "OK: 불변식 충족" in out1, \
            f"⛔ 표 밖 gap_type 이 판정을 바꿨거나 INFO 줄이 없다 rc={rc0}/{rc1}\n{out1}"

    for n, f in [("exit-recheck-on-ok", c_exit_recheck_on_ok), ("exit-recheck-invalid", c_exit_recheck_invalid),
                 ("strict-id-mismatch-live", c_id_mismatch_live), ("strict-id-mismatch-archive", c_id_mismatch_archive),
                 ("id-mismatch-default-unaffected", c_id_mismatch_default_unaffected),
                 ("gap-type-info-outside-table", c_gap_type_outside), ("gap-type-info-exit0", c_gap_type_exit0)]:
        cases += 1
        case(n, f)

    # ⛔ 분모는 세어서 인쇄한다 (상수로 적으면 케이스 증설 시 거짓이 된다)
    print(f"self-test {len(passed)}/{cases} 통과")
    for p in passed:
        print(f"  ok   {p}")
    for f in failed:
        print(f"  FAIL {f}")
    return OK if not failed else VIOLATION


def main():
    ap = argparse.ArgumentParser(description="fz-findings 불변식 검사")
    ap.add_argument("--root", type=pathlib.Path)
    ap.add_argument("--strict", action="store_true",
                    help="frontmatter id ↔ 파일 이름 번호 어긋남(live · .archive)도 위반으로 본다 — 나머지 축은 기본 모드와 같다(등재율 100%% 미달 등)")   # %% — 단독 % 는 Python 3.14 argparse 가 거부한다(F-343)
    ap.add_argument("--ledger", type=pathlib.Path,
                    help="promotion-ledger.md — p_id 소속 대조 (미지정 시 그 축은 **미판정**)")
    ap.add_argument("--deadline-days", type=int, default=None,
                    help="출구 축 기한 = 시계 + N일 (deadline: 이 없을 때 · 기본 report_stale_findings.DEFAULT_DAYS)")
    ap.add_argument("--today", help="기준일 YYYY-MM-DD (시험용 — 없으면 오늘)")
    ap.add_argument("--drain", action="store_true",
                    help="배출 완료 판정 — applied: full 아닌 엔트리 가운데 관찰 출구(관측 · 트랙 D: · recheck_on) 밖이 있으면 exit 1 (F-761)")
    ap.add_argument("--self-test", action="store_true")
    a = ap.parse_args()
    if a.self_test:
        return self_test()
    if not a.root:
        ap.error("--root 가 필요하다 (또는 --self-test)")
    if a.drain:
        return drain(a.root)
    if a.deadline_days is not None and a.deadline_days < 0:
        print(f"UNRUN: --deadline-days 는 0 이상이어야 한다 (받음 {a.deadline_days})")
        return UNRUN
    try:
        today = datetime.date.fromisoformat(a.today) if a.today else None
    except ValueError:
        print(f"UNRUN: --today 형식 오류 — {a.today}")
        return UNRUN
    return check(a.root, a.strict, ledger=a.ledger, deadline_days=a.deadline_days, today=today)


if __name__ == "__main__":
    sys.exit(main())
