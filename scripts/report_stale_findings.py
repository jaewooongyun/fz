#!/usr/bin/env python3
# lint:no-root-anchor — 루트를 `--root` 인자로만 받는다(자기 위치에서 해석하지 않는다).
#   레지스트리는 플러그인 트리 밖에 있어 고정할 앵커가 없다.
"""레지스트리의 stale 엔트리를 **판정**한다 (S16).

정책 — 세 가지를 분리해서 정의한다. 섞으면 같은 엔트리가 날마다 다르게 판정된다.

  ① 시계의 기준  : `last_observed:` 가 있으면 그것, 없으면 `date:` (등록일).
                    ⛔ 등록일과 마지막 관측일은 다르다 — 관측이 쌓인 엔트리는 늙지 않는다.
  ② 시계 갱신    : **명시 필드로만** 갱신된다. 본문에 관측을 덧붙였다고 자동 갱신되지 않는다.
                    ⛔ 본문에서 관측일을 추론하지 않는다 — 형식이 자유라 추론은 오판을 만든다.
  ③ 임계         : 기본 **90일**. `--days` 로 바꾼다. 3개월(월 경계)이 아니라 일수다 —
                    월 경계는 달마다 임계가 달라져 재현되지 않는다.
  ④ 기한         : frontmatter `deadline:` 이 있으면 그 날짜가 기한이다(시계 + 임계보다 우선 — 연장 기록).
                    없으면 `exit_condition:` 문장의 `YYYY-MM-DD 까지`(여럿이면 가장 이른 날 · 달력에 없는 날은 없는 것으로 본다 · F-1454),
                    그것도 없으면 기한 = 시계 + 임계. 지남 = 기준일이 기한을 **넘은** 날(기한 당일은 지나지 않음).
                    ⛔ 기한 계산은 `deadline_of` 한 곳이다 — 위생 검사(`check_findings_hygiene.py`)가 이 함수를
                    빌려 '기한 지남' · '기한 계산 불가(출구 없음)' 를 낸다. 두 CLI 가 같은 엔트리에 다른 기한을 내지 않는다.
  ⑤ 세대 시계    : `deadline:` 이 없고 class `obsolescence` 에 `recheck_on: model-generation/<공급자>/<기준>` 이 있으면
                    90일 시계 **대신** 세대 sweep 이 출구다 — 기한 = 끝 날짜(시계로는 지나지 않는다 · 출처 "recheck-on").
                    ⛔ 형식이 틀리거나 class 가 obsolescence 가 아닌 recheck_on 은 기한 계산 불가(출처 "recheck-invalid" · 출구 없음) —
                    시계로 물러나지 않는다. 기본 출력 `recheck-on N` 이 시계를 끈 엔트리 수를 늘 낸다.
                    `--current-model <공급자>/<모델 id>` 를 주면 같은 공급자에서 기준이 현재 id 와 다른 엔트리를
                    '기준과 다름 — 재측정 검토' 로 낸다(세대 순서는 모른다 — 이전 세대라고 쓰지 않는다 · 다른 공급자는 건너뛴다).

⛔ **이 스크립트는 파일을 옮기지 않는다.** 이동은 `entries/` 집합을 바꿔
   `check_findings_hygiene.py` 의 「INDEX 고아 행」 불변식을 깨뜨리고, 목적지 의미가
   `.archive/`(= 릴리즈가 닫은 배출)와 섞인다. 이동 정책은 같은 시계를 정의하는
   **D4(candidate 만료)** 와 `fz-findings/` 쓰기 소유자에게 속한다.
   여기서는 **무엇이 대상인가**만 기계로 답한다.

exit: 0=stale 0건 · 1=stale 또는 재측정 검토(--current-model) 있음(--strict 일 때만) · 2=측정 실패 · 입력 오류(⛔ 통과 아님)
"""
from __future__ import annotations

import argparse
import datetime
import pathlib
import re
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import fz_readers  # noqa: E402 — 형제 모듈(frontmatter 값 판독의 한 곳 — 주석 · 따옴표 · 빈 값 규칙)

OK, FOUND, UNRUN = 0, 1, 2
DEFAULT_DAYS = 90
# 출구 문언의 관찰 창(`30일 안 같은 꼴이 …`) — `deadline:` 이 없으면 시계 + 창이 기한이다(시계 + 90일보다 앞선다 · 레지스트리 README §4)
WINDOW = re.compile(r"(\d+)일 안")
EXIT_DAY = re.compile(r"(?<!\d)(\d{4}-\d{2}-\d{2})\s*까지(?!의)")   # `까지` 가 붙지 않은 날짜나 `까지의 기록` 은 기한이 아니다(결정한 날 · 관측한 날)
ISO_DAY = re.compile(r"\d{4}-\d{2}-\d{2}")
# 세대 시계(정책 ⑤) — recheck_on 은 obsolescence 의 출구 시계다(레지스트리 README §4). 공급자 · 기준(모델 id)은 --current-model 과 같은 문자 집합
RECHECK_VALUE = re.compile(r"^model-generation/([a-z0-9-]+)/([A-Za-z0-9._:@\[\]-]+)$")   # 모델 id 문자 = run_metrics.MODEL_CHARS 에서 `/` 만 뺀다(마디 구분자)
CURRENT_MODEL = re.compile(r"^([a-z0-9-]+)/([A-Za-z0-9._:@\[\]-]+)$")


def _day(v: str):
    """값이 달력에 있는 `YYYY-MM-DD` 면 date, 아니면 None.
    값은 공용 판독(`fz_readers.field_value`)이 YAML 주석 · 감싼 따옴표를 걷은 것이다 — 날짜 뒤에 다른 글이 남으면 날짜가 아니다."""
    if not ISO_DAY.fullmatch(v):
        return None
    try:
        return datetime.date.fromisoformat(v)
    except ValueError:      # 달력에 없는 날(`2026-02-30`)
        return None


def list_entries(d: pathlib.Path):
    """⛔ `glob` 을 쓰지 않는다 — 권한 오류를 예외 없이 빈 목록으로 돌려준다(F-271).
    `iterdir` 은 PermissionError 를 던지므로 측정 실패를 부재와 구별할 수 있다."""
    if not d.is_dir():
        raise FileNotFoundError(f"entries 디렉토리가 없다: {d}")
    return sorted(q for q in d.iterdir() if q.suffix == ".md" and q.name.startswith("F-"))


def clock_of(fm: dict):
    """(기준일, 출처) — `last_observed:` 가 `date:` 를 이긴다. 둘 다 없으면 (None, None).
    ⛔ 적었는데 날짜가 아니면(달력에 없는 날 · 날짜 뒤에 남은 글) (None, "clock-invalid") — `date:` 로 물러나지 않는다.
       물러나면 재관측을 적은 엔트리가 등록일 기준으로 늙어 정기 처분에 일찍 올라온다(틀린 명시값을 조용히 덮지 않는다 · deadline 과 같다)."""
    for key in ("last_observed", "date"):   # 같은 키가 두 줄이면 첫 값(fz_readers.frontmatter)
        if key in fm:
            d = _day(fm[key])
            return (d, key) if d else (None, "clock-invalid")
    return None, None


def recheck_of(fm: dict):
    """frontmatter 의 `recheck_on:`(정책 ⑤) — (출처, 공급자, 기준).

    줄이 없으면 (None, None, None). class `obsolescence` 이고 값이 `model-generation/<공급자>/<기준>` 이면
    ("recheck-on", 공급자, 기준). 그 밖(형식 틀림 · 빈 값 · 다른 class · class 없음)은 ("recheck-invalid", None, None).
    ⛔ 다른 class 에 적은 recheck_on 은 시계를 끄지 않는다 — 아무 엔트리나 기한을 피하는 길이 된다.
    """
    if "recheck_on" not in fm:
        return None, None, None
    v = RECHECK_VALUE.match(fm["recheck_on"])
    if fm.get("class") == "obsolescence" and v:   # 주석 · 따옴표는 공용 판독이 걷었다(F-847 ④ ⑥)
        return "recheck-on", v.group(1), v.group(2)
    return "recheck-invalid", None, None


def deadline_of(text: str, days: int = DEFAULT_DAYS):
    """(기한, 출처) — 기한 계산의 한 곳(정책 ④ · ⑤). 위생 검사도 이 함수를 쓴다.

    frontmatter `deadline:` 이 있으면 그 날짜 · 출처 "deadline" — 시계보다 우선한다(recheck_on 보다도).
    ⛔ `deadline:` 값이 날짜가 아니면 (None, "deadline-invalid") — 시계로 물러나지 않는다(틀린 명시값을 조용히 덮지 않는다).
    `deadline:` 이 없고 `recheck_on:` 이 있으면(`recheck_of`) 유효할 때 (끝 날짜, "recheck-on") — 90일 시계 대신 세대 sweep 이
    출구다(넘침 경로와 같은 값 · 소비처는 `today > 기한` 비교만 한다). 유효하지 않으면 (None, "recheck-invalid") — 시계로 물러나지 않는다.
    없으면 출구 문장의 `YYYY-MM-DD 까지` · 출처 "exit-date"(F-1454 — 문장에 날짜를 적은 22건이 90일 시계로 계산됐다).
    없으면 시계(`clock_of`) + days · 출처 = 시계 필드 이름. 둘 다 없으면 (None, None) · 시계가 날짜가 아니면 (None, "clock-invalid").
    기한이 날짜 표현 범위를 넘으면(`date: 9999-12-31` · 큰 days) 끝 날짜 — 넘지 않는 먼 날짜와 같이 지나지 않는다.
    """
    front = fz_readers.frontmatter(text) or {}     # 기한 · 시계는 frontmatter 만 본다 — 본문 예시의 `date:` 줄은 시계가 아니다
    dl = front.get("deadline")
    if dl is not None:
        d = _day(dl)
        return (d, "deadline") if d else (None, "deadline-invalid")
    rsrc, _, _ = recheck_of(front)
    if rsrc == "recheck-on":
        return datetime.date.max, rsrc
    if rsrc is not None:
        return None, rsrc
    said = [d for d in map(_day, EXIT_DAY.findall(front.get("exit_condition") or "")) if d]
    if said:
        return min(said), "exit-date"
    when, src = clock_of(front)
    if when is None:
        return None, src
    w = WINDOW.search(front.get("exit_condition") or "")
    if w:
        days = int(w.group(1))
    try:
        return when + datetime.timedelta(days=days), src
    except OverflowError:
        return (datetime.date.max if days > 0 else datetime.date.min), src


INVALID_NOTE = {"deadline-invalid": " (deadline 형식 틀림)", "clock-invalid": " (date · last_observed 형식 틀림)",
                "recheck-invalid": " (recheck_on 은 class obsolescence 전용 · 꼴 model-generation/<공급자>/<기준>)"}


def audit(root: pathlib.Path, days: int, today: datetime.date) -> dict:
    """반환의 `recheck` — 세대 시계를 쓰는 엔트리(출처 "recheck-on") [{file, provider, base}]. 이 엔트리는 신선에도 센다(기한이 끝 날짜)."""
    entries = list_entries(root / "entries")
    stale, fresh, undated, recheck = [], 0, [], []
    for p in entries:
        text = p.read_text(encoding="utf-8", errors="replace")
        due, src = deadline_of(text, days)
        if due is None:
            # ⛔ 날짜 없음 · 형식 틀림은 "신선" 이 아니다 — 판정 불가로 따로 센다
            undated.append(p.name + INVALID_NOTE.get(src, ""))
            continue
        if src == "recheck-on":
            _, prov, base = recheck_of(fz_readers.frontmatter(text))
            recheck.append({"file": p.name, "provider": prov, "base": base})
        if today > due:
            stale.append({"file": p.name, "over": (today - due).days, "due": due, "clock": src,
                          "status": (fz_readers.frontmatter(text) or {}).get("status") or "(없음)"})
        else:
            fresh += 1
    stale.sort(key=lambda r: -r["over"])
    return {"total": len(entries), "stale": stale, "fresh": fresh, "undated": undated, "days": days, "recheck": recheck}


def main() -> int:
    ap = argparse.ArgumentParser(description="레지스트리 stale 엔트리 판정 (읽기 전용)")
    ap.add_argument("--root", type=pathlib.Path, help="레지스트리 루트 (entries/ 보유)")
    ap.add_argument("--days", type=int, default=DEFAULT_DAYS, help=f"임계 일수 (기본 {DEFAULT_DAYS})")
    ap.add_argument("--today", help="기준일 YYYY-MM-DD (시험용 — 없으면 오늘)")
    ap.add_argument("--strict", action="store_true", help="stale 이나 재측정 검토(--current-model)가 있으면 exit 1")
    ap.add_argument("--current-model", help="현재 모델 <공급자>/<모델 id> — 같은 공급자에서 recheck_on 기준이 이 id 와 다른 "
                                            "엔트리를 '기준과 다름 — 재측정 검토' 로 낸다(세대 sweep · 다른 공급자는 건너뛴다)")
    ap.add_argument("--self-test", action="store_true")
    args = ap.parse_args()

    if args.self_test:
        return self_test()
    if args.root is None:
        print("❌ --root 가 필요하다 (측정 실패)", file=sys.stderr)
        return UNRUN
    try:
        today = (datetime.date.fromisoformat(args.today) if args.today
                 else datetime.date.today())
    except ValueError:
        print(f"❌ --today 형식 오류: {args.today}", file=sys.stderr)
        return UNRUN
    cur = None
    if args.current_model is not None:
        cur = CURRENT_MODEL.match(args.current_model)
        if cur is None:
            print(f"❌ --current-model 형식 오류: {args.current_model} (꼴 <공급자>/<모델 id>)", file=sys.stderr)
            return UNRUN
    try:
        r = audit(args.root, args.days, today)
    except (OSError, FileNotFoundError) as e:
        # ⛔ 열거 실패를 "stale 0건" 으로 인쇄하지 않는다
        print(f"UNRUN: 레지스트리를 읽지 못했다 — {type(e).__name__}: {e} (⛔ 통과 아님)")
        return UNRUN

    print(f"기준일 {today} · 임계 {r['days']}일 · 엔트리 {r['total']}건")
    print(f"  신선 {r['fresh']} · stale {len(r['stale'])} · 날짜없음 {len(r['undated'])}")
    for row in r["stale"]:
        print(f"    {row['file']} — 기한 {row['due']} 지남 {row['over']}일 (기준: {row['clock']} · status: {row['status']})")
    if r["undated"]:
        # ⛔ 판정 불가를 신선으로 세지 않는다 — 셋을 함께 인쇄해야 분모가 맞는다
        print(f"  ⚠️ 날짜 없어 판정 불가 {len(r['undated'])}건: {', '.join(r['undated'][:5])}"
              + (" …" if len(r["undated"]) > 5 else ""))
    # ⛔ 0 이어도 낸다 — 시계를 끈 엔트리는 stale 목록에 다시 뜨지 않는다. 이 줄과 세대 sweep(--current-model)이 그것을 꺼낸다
    print(f"  recheck-on {len(r['recheck'])} (90일 시계 대신 세대 sweep · 신선에 포함 — --current-model <공급자>/<모델 id> 로 꺼낸다)")
    review = []
    if cur is not None:
        review = [x for x in r["recheck"] if x["provider"] == cur.group(1) and x["base"] != cur.group(2)]
        other = sum(1 for x in r["recheck"] if x["provider"] != cur.group(1))
        print(f"  기준과 다름 — 재측정 검토 {len(review)}건 (현재 {args.current_model} · 다른 공급자 건너뜀 {other})")
        for x in review:
            print(f"    {x['file']} — 기준 {x['provider']}/{x['base']}")
    if not r["stale"] and not review:
        if r["undated"] and args.strict:
            # ⛔ 판정 불가가 남았는데 '0건' 으로 끝내지 않는다 — --strict 는 판정을 요구한 모드다
            print(f"UNRUN: 판정 불가 {len(r['undated'])}건 — stale 0건이 아니다 (⛔ 통과 아님)")
            return UNRUN
        print("STALE_NONE (임계 초과 0건)")
        return OK
    if r["stale"]:
        print(f"STALE_FOUND {len(r['stale'])}건 — ⛔ 이동은 이 스크립트가 하지 않는다 "
              "(D4 · fz-findings 쓰기 소유자 소관)")
    if review:
        print(f"RECHECK_FOUND {len(review)}건 — 기준과 다름 · 재측정 검토 (⛔ 측정 · 기록은 이 스크립트가 하지 않는다)")
    return FOUND if args.strict else OK


# ── self-test ───────────────────────────────────────────────────────────────
def self_test() -> int:
    import shutil
    import tempfile
    passed, fails = 0, []

    def mk(rows):
        d = pathlib.Path(tempfile.mkdtemp(prefix="fz-stale-"))
        (d / "entries").mkdir()
        for name, front in rows:
            (d / "entries" / name).write_text("---\n" + front + "---\n\n# x\n", encoding="utf-8")
        return d

    def case(name, rows, days, today, want_stale, want_undated=0, want_exit=OK, strict=False,
             want_note=None, want_recheck=None, cli=None, want_lines=()):
        """cli 를 주면(빈 목록 포함) 같은 fixture 에 실제 CLI 를 돌려 exit(want_exit · strict) · 출력 줄(want_lines 정규식)도 본다."""
        nonlocal passed
        d = mk(rows)
        try:
            r = audit(d, days, datetime.date.fromisoformat(today))
            why = []
            if len(r["stale"]) != want_stale:
                why.append(f"stale {len(r['stale'])} (기대 {want_stale})")
            if len(r["undated"]) != want_undated:
                why.append(f"undated {len(r['undated'])} (기대 {want_undated})")
            if want_note is not None and not all(want_note in u for u in r["undated"]):
                why.append(f"undated 사유 {r['undated']} (기대 {want_note!r} 포함)")
            if want_recheck is not None and len(r["recheck"]) != want_recheck:
                why.append(f"recheck-on {len(r['recheck'])} (기대 {want_recheck})")
            if cli is not None:
                import subprocess
                p = subprocess.run([sys.executable, "-B", str(pathlib.Path(__file__).resolve()), "--root", str(d), "--today", today,
                                    "--days", str(days), *(["--strict"] if strict else []), *cli],
                                   capture_output=True, text=True, stdin=subprocess.DEVNULL)
                if p.returncode != want_exit:
                    why.append(f"rc {p.returncode} (기대 {want_exit})")
                why += [f"출력에 {pat!r} 없음 — {p.stdout.strip()[-300:]}" for pat in want_lines if not re.search(pat, p.stdout, re.M)]
            if why:
                fails.append(f"{name}: " + " · ".join(why))
            else:
                passed += 1
        except Exception as e:      # noqa: BLE001 — 크래시를 FAIL 로 보고한다(요약 줄 보존)
            fails.append(f"{name}: 예외 {type(e).__name__}: {e}")
        finally:
            shutil.rmtree(d, ignore_errors=True)

    T = "2026-09-22"
    # ① 임계 이내 → stale 0
    case("fresh", [("F-001-a.md", "id: F-001\ndate: 2026-09-01\nstatus: open\n")], 90, T, 0)
    # ② 임계 초과 → stale 1
    case("aged", [("F-002-b.md", "id: F-002\ndate: 2026-01-01\nstatus: open\n")], 90, T, 1)
    # ②' 출구가 관찰 창(`30일 안`)을 적으면 시계 + 창이 기한 — 90일 시계로는 신선한 날짜(52일 전)가 30일 창으로는 지났다
    case("window-in-exit", [("F-002-w.md", "id: F-002\ndate: 2026-08-01\nexit_condition: 30일 안 같은 꼴이 다시 없으면 expired\nstatus: open\n")], 90, T, 1)
    # F-1454 — 출구 문장의 `YYYY-MM-DD 까지`. 순서는 deadline · recheck_on · 문장 속 날짜 · 관찰 창 · 시계다(등록일 2026-09-01 · 기준일 2026-09-22)
    for tag, front, want in (("read", "exit_condition: 2026-09-21 까지 다시 나오는지 본다", 1), ("today", "exit_condition: 2026-09-22까지 본다", 0),
                             ("deadline-wins", "deadline: 2026-12-01\nexit_condition: 2026-09-21 까지 본다", 0), ("earliest", "exit_condition: 2026-12-01 까지 재고 2026-09-21 까지 본다", 1),
                             ("recheck-wins", "class: obsolescence\nrecheck_on: model-generation/anthropic/opus-5\nexit_condition: 2026-09-21 까지", 0),
                             ("not-on-calendar", "exit_condition: 2026-09-31 까지 · 20일 안에 다시 나오면", 1), ("before-window", "exit_condition: 2026-12-01 까지 · 20일 안에 다시 나오면", 0),
                             ("range", "exit_condition: 2026-09-10 까지의 기록으로 정한다", 0),
                             ("other-date", "exit_condition: 2026-09-10 사용자 결정대로 고친다", 0)):
        case(f"f1454-exit-date-{tag}", [("F-002-x.md", f"id: F-002\ndate: 2026-09-01\n{front}\nstatus: open\n")], 90, T, want)
    # ③ ⛔ last_observed 가 date 를 이긴다 — 관측이 쌓인 엔트리는 늙지 않는다
    case("observed-resets", [("F-003-c.md",
         "id: F-003\ndate: 2026-01-01\nlast_observed: 2026-09-10\nstatus: open\n")], 90, T, 0)
    # ④ ⛔ last_observed 도 낡으면 stale — 필드 존재만으로 면제되지 않는다
    case("observed-also-aged", [("F-004-d.md",
         "id: F-004\ndate: 2026-08-01\nlast_observed: 2026-02-01\nstatus: open\n")], 90, T, 1)
    # ⑤ ⛔ 날짜 없음은 신선이 아니라 **판정 불가**
    case("undated", [("F-005-e.md", "id: F-005\nstatus: open\n")], 90, T, 0, want_undated=1)
    # ⑥ 임계는 인자로 움직인다 (하드코딩이 아님)
    case("threshold-moves", [("F-006-f.md", "id: F-006\ndate: 2026-08-01\nstatus: open\n")], 30, T, 1)
    # ⑧ ⛔ deadline 이 시계 + 임계를 이긴다 — 등록일이 오래됐어도 연장 기한 안이면 지나지 않았다 · 그 반대도
    case("deadline-beats-clock", [("F-007-g.md", "id: F-007\ndate: 2026-01-01\ndeadline: 2026-12-31\nstatus: open\n")], 90, T, 0)
    case("deadline-earlier-than-clock", [("F-008-h.md", "id: F-008\ndate: 2026-09-20\ndeadline: 2026-09-21\nstatus: open\n")], 90, T, 1)
    # ⑨ 경계 — 지남 = 기준일이 기한을 넘은 날. 어제 기한은 지남 · 오늘 · 내일은 아님
    for tag, due, want in (("yesterday", "2026-09-21", 1), ("today", "2026-09-22", 0), ("tomorrow", "2026-09-23", 0)):
        case(f"deadline-{tag}", [("F-009-i.md", f"id: F-009\ndate: 2026-09-01\ndeadline: {due}\nstatus: open\n")], 90, T, want)
    # ⑩ 시계 경계 — 기한 = 시계 + 임계 당일은 아직 아니다(옛 `age > days` 와 같다)
    case("clock-boundary", [("F-010-j.md", "id: F-010\ndate: 2026-06-24\nstatus: open\n")], 90, T, 0)
    case("clock-boundary-plus1", [("F-011-k.md", "id: F-011\ndate: 2026-06-23\nstatus: open\n")], 90, T, 1)
    # ⑪ ⛔ deadline 형식 틀림은 시계로 물러나지 않는다 — 판정 불가
    for tag, bad in (("word", "soon"), ("empty", ""), ("no-day", "2026-13-40"), ("compact", "20261001")):
        case(f"deadline-invalid-{tag}", [("F-012-l.md", f"id: F-012\ndate: 2026-01-01\ndeadline: {bad}\nstatus: open\n")],
             90, T, 0, want_undated=1)
    # ⑬ 달력에 없는 date 는 예외가 아니라 판정 불가
    case("clock-invalid-day", [("F-014-n.md", "id: F-014\ndate: 2026-02-30\nstatus: open\n")], 90, T, 0, want_undated=1)
    # ⑭ 본문의 date 줄은 시계가 아니다 — frontmatter 에 시계가 없으면 판정 불가
    d = pathlib.Path(tempfile.mkdtemp(prefix="fz-stale-bodyclock-"))
    try:
        (d / "entries").mkdir()
        (d / "entries" / "F-015-o.md").write_text("---\nid: F-015\nstatus: open\n---\n\n```\ndate: 2026-09-01\n```\n", encoding="utf-8")
        r = audit(d, 90, datetime.date.fromisoformat(T))
        if len(r["undated"]) == 1 and not r["stale"]:
            passed += 1
        else:
            fails.append(f"body-clock-ignored: undated {len(r['undated'])} · stale {len(r['stale'])} (기대 1 · 0)")
    finally:
        shutil.rmtree(d, ignore_errors=True)
    # ⑫ 본문의 deadline 줄은 기한이 아니다 — frontmatter 만 본다
    d = pathlib.Path(tempfile.mkdtemp(prefix="fz-stale-body-"))
    try:
        (d / "entries").mkdir()
        (d / "entries" / "F-013-m.md").write_text("---\nid: F-013\ndate: 2026-01-01\nstatus: open\n---\n\ndeadline: 2026-12-31\n",
                                                  encoding="utf-8")
        r = audit(d, 90, datetime.date.fromisoformat(T))
        if len(r["stale"]) == 1:
            passed += 1
        else:
            fails.append(f"body-deadline-ignored: stale {len(r['stale'])} (기대 1)")
    finally:
        shutil.rmtree(d, ignore_errors=True)
    # ⑮ ⛔ 적었는데 날짜가 아닌 last_observed 는 date 로 물러나지 않는다 — 판정 불가(달력 밖 · 날짜 뒤에 남은 글)
    for tag, bad in (("no-day", "2026-11-31"), ("trailing-text", "2026-09-10 재관측")):
        case(f"observed-invalid-{tag}", [("F-016-p.md", f"id: F-016\ndate: 2026-01-01\nlast_observed: {bad}\nstatus: open\n")],
             90, T, 0, want_undated=1)
    # ⑮-b 줄 끝 `# 주석` 은 YAML 주석이다(F-847 ④) — 날짜는 유효 · date 로 물러나지 않고 재관측 시계를 쓴다(옛 판독은 판정 불가로 셌다)
    case("observed-comment-is-yaml-comment", [("F-016-p.md", "id: F-016\ndate: 2026-01-01\nlast_observed: 2026-09-10  # 재관측\nstatus: open\n")],
         90, T, 0)
    # ⑯ frontmatter 가 4000자보다 길어도 시계를 읽는다
    case("long-frontmatter", [("F-017-q.md", "id: F-017\ndate: 2026-01-01\nnote: " + "x" * 4100 + "\nstatus: open\n")],
         90, T, 1)
    # ⑰ 기한이 날짜 표현 범위를 넘어도 죽지 않는다 — 지나지 않는다
    case("clock-overflow", [("F-018-r.md", "id: F-018\ndate: 9999-12-31\nstatus: open\n")], 90, T, 0)
    # ⑱ ⛔ --strict 에서 판정 불가만 남으면 '0건' 이 아니라 UNRUN — stale 이 있으면 stale 이 이긴다
    import subprocess
    undated_row, aged_row = ("F-019-s.md", "id: F-019\nstatus: open\n"), ("F-020-t.md", "id: F-020\ndate: 2026-01-01\nstatus: open\n")
    for tag, rows, want in (("undated-only-unrun", [undated_row], UNRUN), ("stale-wins", [undated_row, aged_row], FOUND),
                            ("all-judged-ok", [("F-021-u.md", "id: F-021\ndate: 2026-09-01\nstatus: open\n")], OK)):
        d = mk(rows)
        try:
            rc = subprocess.run([sys.executable, "-B", str(pathlib.Path(__file__).resolve()), "--root", str(d), "--today", T, "--strict"],
                                capture_output=True, text=True, stdin=subprocess.DEVNULL).returncode
            if rc == want:
                passed += 1
            else:
                fails.append(f"strict-{tag}: rc {rc} (기대 {want})")
        finally:
            shutil.rmtree(d, ignore_errors=True)
    # ⑲ 세대 시계(정책 ⑤) — obsolescence 의 유효 recheck_on 은 90일 시계 대신 세대 sweep 이 출구다. 등록일은 모두 임계(90일)보다 오래됐다
    OBS = "class: obsolescence\nrecheck_on: model-generation/acme/model-a\n"
    RECHECK_NOTE = "recheck_on 은 class obsolescence 전용"
    # deadline 이 recheck_on 을 이긴다 — 연장 기록이 지났으면 stale (세대 시계로 숨지 않는다)
    case("recheck-deadline-wins", [("F-030-a.md", "id: F-030\ndate: 2026-01-01\ndeadline: 2026-09-21\n" + OBS + "status: open\n")],
         90, T, 1, want_recheck=0)
    # ⛔ 시계를 대신한다 — 오래된 등록일이어도 stale 도 undated 도 아니다
    case("recheck-clock-replaced", [("F-031-b.md", "id: F-031\ndate: 2026-01-01\n" + OBS + "status: open\n")], 90, T, 0, want_recheck=1)
    # ⛔ 형식 틀림 · 다른 class 는 시계로 물러나지 않는다 — 판정 불가(출구 없음) + 사유 문구
    case("recheck-invalid-format", [("F-032-c.md", "id: F-032\ndate: 2026-01-01\nclass: obsolescence\nrecheck_on: acme/model-a\nstatus: open\n")],
         90, T, 0, want_undated=1, want_note=RECHECK_NOTE, want_recheck=0)
    for tag, bad in (("empty", ""), ("upper-provider", "model-generation/Acme/model-a"),
                     ("extra-segment", "model-generation/acme/model-a/x"), ("trailing-text", "model-generation/acme/model-a 메모")):
        case(f"recheck-invalid-format-{tag}", [("F-033-d.md", f"id: F-033\ndate: 2026-01-01\nclass: obsolescence\nrecheck_on: {bad}\nstatus: open\n")],
             90, T, 0, want_undated=1, want_note=RECHECK_NOTE)
    # 줄 끝 `# 주석` 은 YAML 주석이다(F-847 ④) — 세대 시계는 유효하다(옛 판독은 형식 틀림으로 셌다)
    case("recheck-comment-is-yaml-comment", [("F-033-d.md", "id: F-033\ndate: 2026-01-01\nclass: obsolescence\n"
                                             "recheck_on: model-generation/acme/model-a  # 주석\nstatus: open\n")], 90, T, 0, want_recheck=1)
    case("recheck-invalid-class", [("F-034-e.md", "id: F-034\ndate: 2026-01-01\nclass: hole\nrecheck_on: model-generation/acme/model-a\nstatus: open\n")],
         90, T, 0, want_undated=1, want_note=RECHECK_NOTE, want_recheck=0)
    case("recheck-invalid-class-absent", [("F-035-f.md", "id: F-035\ndate: 2026-01-01\nrecheck_on: model-generation/acme/model-a\nstatus: open\n")],
         90, T, 0, want_undated=1, want_note=RECHECK_NOTE)
    # --current-model — 같은 공급자 · 기준 ≠ 현재만 '재측정 검토'. 다른 공급자는 건너뛴다
    obs_row = [("F-036-g.md", "id: F-036\ndate: 2026-01-01\n" + OBS + "status: open\n")]
    case("recheck-current-model-same", obs_row, 90, T, 0, want_recheck=1, cli=["--current-model", "acme/model-a"],
         want_lines=(r"^  기준과 다름 — 재측정 검토 0건 \(현재 acme/model-a · 다른 공급자 건너뜀 0\)$",))
    case("recheck-current-model-differs", obs_row, 90, T, 0, want_recheck=1, cli=["--current-model", "acme/model-b"],
         want_lines=(r"^  기준과 다름 — 재측정 검토 1건 ", r"^    F-036-g\.md — 기준 acme/model-a$", r"^RECHECK_FOUND 1건"))
    case("recheck-other-provider-skipped", obs_row, 90, T, 0, want_recheck=1, cli=["--current-model", "other/model-b"],
         want_lines=(r"^  기준과 다름 — 재측정 검토 0건 \(현재 other/model-b · 다른 공급자 건너뜀 1\)$", r"^STALE_NONE"))
    case("recheck-class-comment", [("F-038-i.md", "id: F-038\ndate: 2026-01-01\nclass: obsolescence  # 메모\n"
                                    "recheck_on: model-generation/acme/model-a\nstatus: open\n")], 90, T, 0, want_recheck=1)
    case("recheck-class-quoted", [("F-039-j.md", 'id: F-039\ndate: 2026-01-01\nclass: "obsolescence"\n'
                                   "recheck_on: model-generation/acme/model-a\nstatus: open\n")], 90, T, 0, want_recheck=1)
    colon_row = [("F-037-h.md", "id: F-037\ndate: 2026-01-01\nclass: obsolescence\nrecheck_on: model-generation/acme/model-a:1@v2\nstatus: open\n")]
    case("recheck-current-model-colon-id", colon_row, 90, T, 0, want_recheck=1, cli=["--current-model", "acme/model-a:1@v2"],
         want_lines=(r"^  기준과 다름 — 재측정 검토 0건 \(현재 acme/model-a:1@v2 · 다른 공급자 건너뜀 0\)$",))
    case("recheck-strict-found", obs_row, 90, T, 0, want_exit=FOUND, strict=True, cli=["--current-model", "acme/model-b"],
         want_lines=(r"^RECHECK_FOUND 1건",))
    case("recheck-strict-same-ok", obs_row, 90, T, 0, want_exit=OK, strict=True, cli=["--current-model", "acme/model-a"],
         want_lines=(r"^STALE_NONE",))
    case("recheck-current-model-invalid", obs_row, 90, T, 0, want_exit=UNRUN, cli=["--current-model", "model-a"])
    # 기본 출력 `recheck-on N` — 0 이어도 낸다(무효 recheck_on 은 세지 않는다)
    for n, undated, rows in ((0, 1, [("F-037-h.md", "id: F-037\ndate: 2026-09-01\nstatus: open\n"),
                                     ("F-038-i.md", "id: F-038\ndate: 2026-09-01\nclass: hole\nrecheck_on: model-generation/acme/model-a\nstatus: open\n")]),
                             (2, 0, [("F-037-h.md", "id: F-037\ndate: 2026-01-01\n" + OBS + "status: open\n"),
                                     ("F-038-i.md", "id: F-038\ndate: 2026-02-01\nclass: obsolescence\nrecheck_on: model-generation/other/model-x\nstatus: open\n")])):
        case("recheck-count-line", rows, 90, T, 0, want_undated=undated, want_recheck=n, cli=[],
             want_lines=(rf"^  recheck-on {n} \(",))
    # ⑦ ⛔ 열거 실패를 0건으로 인쇄하지 않는다
    d = pathlib.Path(tempfile.mkdtemp(prefix="fz-stale-noent-"))
    try:
        try:
            audit(d, 90, datetime.date.fromisoformat(T))
            fails.append("missing-entries: 예외가 나지 않았다 — 부재를 0건으로 읽는다")
        except FileNotFoundError:
            passed += 1
    finally:
        shutil.rmtree(d, ignore_errors=True)

    for f in fails:
        print(f"  FAIL {f}")
    total = passed + len(fails)
    print(f"self-test {passed}/{total} passed")
    return 0 if not fails else 1


if __name__ == "__main__":
    sys.exit(main())
