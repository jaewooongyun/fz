#!/usr/bin/env python3
# lint:no-root-anchor — 순수 판정 함수 + 원장 경로를 인자로 받는다(루트 해석 없음).
"""candidate 만료 판정 (D4 / SG5 · S14 흡수).

⛔ **공통 만료로 바꾸지 않는다.** 원장은 트랙·상태별로 자격과 임계가 다르다 —
   `eligible session 없이 **3개월** 경과 시 재평가` · `DEFERRED 는 **6개월** 후 재평가`.
   19건(실측)을 한 임계로 묶으면 의미가 달라진다.

입력 5축 · 출력 3값 — 섞으면 "판정 불가"가 "유지"로 새어 나간다.

| 입력 | 뜻 |
|---|---|
| `track` | A(신호 활성 · 5세션) · B(메모리 · 비권장) · C(외부 catch · A 준용) |
| `state` | `candidate` · `DEFERRED` · `implemented` · `REMOVED` |
| `base_date` | 등록일 |
| `last_eligible` | **마지막 유효 세션 관측일**(없으면 None) |
| `now` | 현재 시각(고정 주입 가능 — 시험은 고정 시각으로 한다) |

출력: `재평가필요` · `유지` · `판정불가`

규칙 (위에서부터):
  ⓪ `state == REMOVED` → **유지**(폐기 완료 — 재평가 대상이 아니다 · 날짜가 없어도 된다)
  ⓪' 처분 줄의 새 기한(`due`)이 있으면 그 날짜가 시계다 — 지나면 재평가필요 · 아니면 유지
  ① `base_date` 없음 → **판정불가**. ⛔ 날짜 부재는 *유지* 가 아니다 — 시계가 없으면 셀 수 없다.
  ③ `state == implemented` → **재평가필요**. ⛔ 실측 선례(2026-08-24): 5건 중 **3건이 이미 구현돼**
     있었고 원장이 현실을 반영하지 못했다. 처분(종결)은 사용자 결정이다.
  ④ `state == DEFERRED` → 기준일 + **6개월** 경과 시 재평가필요
  ⑤ 그 외 → 기준일 + **3개월** 경과 시 재평가필요

⛔ **시계는 `max(base_date, last_eligible)`** 다. 정책이 *"eligible session **없이** 3개월"* 이라
   했으므로 유효 관측이 시계를 **갱신**한다. ⛔ 같은 세션의 중복 관측은 1회로 센다(원장 규약) —
   호출부가 session id 로 중복을 제거해 `last_eligible` 을 넘긴다.

⛔ **3개월은 90일이 아니다.** 월 연산으로 더한다(월말은 그 달의 마지막 날로 clamp).
   S16(레지스트리 stale)은 **일수** 를 쓰는데 대상이 다르다 — 저쪽은 *엔트리 신선도*, 이쪽은
   *승격 시계* 다. 단위를 통일하지 않고 각 대상의 정책 문구를 따른다.

원장 모드 `--ledger FILE` 은 승격 원장(modules/promotion-ledger.md)의 `### L-N:` · `### P2-C:` 꼴 항목을 전부 판정해 보고한다
  (`### ~~P…~~` 로 줄 그은 항목은 이미 닫힌 것이라 읽지 않는다).
  기준일 = 가장 이른 관측일 · 마지막 유효 관측일 = 카운트 보류 · 제외 · 관측 후보가 아닌 관측 중 가장 늦은 날.
  ⛔ 같은 OBS 세션은 1회로 센다 — 나중에 다시 적어도 그 세션의 첫 날짜만 쓴다(재기록이 시계를 되돌리지 않는다).
  ⛔ 보고만 한다 — 원장을 쓰거나 지우지 않는다. 처분(종결 · 연장)은 사용자 결정이다.
  `--dispositions` 를 더하면 재평가필요 · 판정불가 항목마다 기본 처분 제안을 한 줄 더 낸다 — 관측 0회는 제거,
  관측이 있으면 보류와 새 기한. 새 기한은 원장의 정책 줄 `기본 처분 새 기한: YYYY-MM-DD` 에서 읽는다(값의 정본은 원장 한 곳).
  그 줄이 없으면 기한을 지어내지 않고 '새 기한 미정' 으로 낸다. 제안일 뿐 원장은 쓰지 않고 종료 코드도 바꾸지 않는다.
  사람이 적은 처분은 항목 안의 `- **처분 (YYYY-MM-DD)**: 제거 …` · `… 보류 · 새 기한 YYYY-MM-DD …` 줄로 읽는다 —
  제거는 REMOVED · 보류는 DEFERRED 이고 그 새 기한이 시계다(6개월 계산을 덮는다).

exit: 0=재평가 0건 · 1=재평가 필요 있음 · 2=판정 불가 있음(⛔ 통과 아님)
"""
from __future__ import annotations

import argparse
import calendar
import contextlib
import datetime
import io
import os
import re
import sys
import tempfile

RE_EVAL, KEEP, UNDECIDABLE = "재평가필요", "유지", "판정불가"
EXIT = {RE_EVAL: 1, KEEP: 0, UNDECIDABLE: 2}
MONTHS = {"DEFERRED": 6}
DEFAULT_MONTHS = 3
KNOWN_STATES = ("candidate", "DEFERRED", "implemented", "REMOVED")


def add_months(d: datetime.date, n: int) -> datetime.date:
    """월 연산. ⛔ 월말은 clamp — 11/30 + 3개월 = 2/28(윤년 2/29). 90일 더하기와 다르다."""
    y, m = divmod(d.month - 1 + n, 12)
    y, m = d.year + y, m + 1
    return datetime.date(y, m, min(d.day, calendar.monthrange(y, m)[1]))


def decide(track, state, base_date, last_eligible, now, due=None) -> tuple:
    """(판정, 사유). ⛔ 순서를 바꾸면 날짜 부재가 유지로 새어 나간다 — 폐기와 사람이 적은 새 기한만 날짜 검사보다 앞이다."""
    if state not in KNOWN_STATES:
        return UNDECIDABLE, f"상태 `{state}` 를 모른다 (아는 값: {'·'.join(KNOWN_STATES)})"
    if state == "REMOVED":
        return KEEP, "폐기 완료 — 재평가 대상이 아니다"
    if due is not None:
        if now >= due:
            return RE_EVAL, f"처분 줄의 새 기한 {due} 경과 (now {now})"
        return KEEP, f"처분 줄의 새 기한 {due} 미도달 (now {now})"
    if base_date is None:
        return UNDECIDABLE, "기준일이 없다 — 시계가 없으면 셀 수 없다(⛔ 유지 아님)"
    if state == "implemented":
        return RE_EVAL, "이미 구현됨 — 원장이 현실과 어긋난다(처분은 사용자 결정)"
    clock = max(d for d in (base_date, last_eligible) if d is not None)
    months = MONTHS.get(state, DEFAULT_MONTHS)
    due = add_months(clock, months)
    if now >= due:
        src = "마지막 유효 관측일" if last_eligible and last_eligible > base_date else "등록일"
        return RE_EVAL, f"{src} {clock} + {months}개월 = {due} 경과 (now {now})"
    return KEEP, f"시계 {clock} + {months}개월 = {due} 미도달 (now {now})"


ENTRY_RE = re.compile(r"^### (L-\d+|P\d-[A-Z]):")
OBS_HEAD_RE = re.compile(r"^### (L-\d+|P\d-[A-Z]) 관측")
OBS_LINE_RE = re.compile(r"^\s*-\s*\**관측 #\d")         # 관측 기록 줄 — 문장 속에서 관측 번호를 언급한 줄(조치 · 앞으로 올 관측)은 기록이 아니다
DATE_LINE_RE = re.compile(r"^\s*-\s*Date:")              # 원장 형식(§ 관측 기록 형식)의 날짜 줄 — 관측 번호는 머리에 있다
DATE_RE = re.compile(r"(?:Date:\s*|,\s*)(\d{4}-\d{2}-\d{2})")
NOT_COUNTED = ("카운트 보류", "카운트 제외", "카운트 미반영", "관측 후보")
DISP_RE = re.compile(r"^\s*-\s*\**처분[^:：\n]*[:：]\s*\**\s*(보류|제거)[^\n]*", re.M)   # 사람이 적은 처분 줄
DUE_RE = re.compile(r"새 기한\s*(\d{4}-\d{2}-\d{2})")
NEW_DUE_RE = re.compile(r"기본 처분 새 기한\s*[:：]\s*(\d{4}-\d{2}-\d{2})")   # 원장 정책 줄 — 처분 제안의 새 기한
NOTE_RE = re.compile(r"^\s*-\s")                      # 관측 아래 하위 글머리 — 날짜 없는 제외 표지가 앞 관측을 세지 않게 한다
STATE_RE = re.compile(r"^\s*-\s*\**상태\**\s*[:：]\s*\**DEFERRED", re.M)   # 항목 상태 줄만 — 하위 조치 문장의 DEFERRED 는 상태가 아니다


def parse_ledger(text):
    """-> [{id, track, state, base, last, n_obs, n_counted}] — `### L-N:` · `### P2-C:` 꼴 항목 + `### <항목 id> 관측 …` 보강 절."""
    entries, order, cur, cur_counted, last, undated = {}, [], None, True, None, ""
    for line in text.splitlines():
        m, mo = ENTRY_RE.match(line), OBS_HEAD_RE.match(line)
        if line.startswith(("## ", "### ")) and not m and not mo:
            cur, last = None, None                       # REJECTED · 다른 절 — 항목 밖
            continue
        if m or mo:
            cur = (m or mo).group(1)
            if cur not in entries:
                entries[cur] = {"id": cur, "text": [], "recs": [], "noted": 0}
                order.append(cur)
            head = bool(mo) or "관측 #" in line            # 관측 절 머리 · `### <id>: <조치> — 관측 #N` 머리
            entries[cur]["noted"] += head                    # 날짜가 없어도 관측 기록이다
            cur_counted = not (head and any(k in line for k in NOT_COUNTED))
            last = _add_obs(entries[cur], line, cur_counted) if head else None
            undated = line if head and last is None else ""  # 날짜는 아래 `- Date:` 줄이 준다 — 머리의 OBS 번호를 그 날짜에 붙인다
            entries[cur]["text"].append(line)
            continue
        if cur is None:
            continue
        entries[cur]["text"].append(line)
        is_obs = bool(OBS_LINE_RE.match(line))
        entries[cur]["noted"] += is_obs                      # 관측 줄 — 날짜가 없어 시계에 못 들어가도 기록은 있다
        dated = DATE_RE.search(line)
        if undated and DATE_LINE_RE.match(line):
            last, undated = _add_obs(entries[cur], line + " " + undated, cur_counted), ""
        elif is_obs and dated:
            last = _add_obs(entries[cur], line, cur_counted and not any(k in line for k in NOT_COUNTED))
        elif dated:
            last = None                                  # 날짜 있는 다른 기록(관측 후보 등) — 아래 표지는 그 기록 몫이다
        elif last and NOTE_RE.match(line) and any(k in line for k in NOT_COUNTED):
            last[2] = False                              # 아래 줄의 '카운트 미반영' · '카운트 보류' — 그 기록 한 줄만
    out = []
    for k in order:
        e, body = entries[k], "\n".join(entries[k]["text"])
        e["obs"] = _merge(e["recs"])
        dates = [d for d, _ in e["obs"].values()]
        counted = [d for d, c in e["obs"].values() if c]
        tm = re.search(r"트랙 ([A-D])", body)
        state = ("REMOVED" if re.search(r"^### ~~", body, re.M) or "폐기" in body.splitlines()[0]
                 else "implemented" if "구현됨" in body
                 else "DEFERRED" if STATE_RE.search(body) else "candidate")
        due, disp = None, DISP_RE.findall(body)
        if disp:                                         # 사람이 적은 처분이 상태를 정한다(마지막 처분 줄)
            line = [m.group(0) for m in DISP_RE.finditer(body)][-1]
            if disp[-1] == "제거":
                state = "REMOVED"
            else:
                state = "DEFERRED"
                dm = DUE_RE.search(line)
                try:
                    due = datetime.date.fromisoformat(dm.group(1)) if dm else None
                except ValueError:  # 달력에 없는 새 기한 — 미지 상태라 판정불가로 나오고 행에 state=BAD-DUE 가 고칠 자리를 가리킨다
                    state, due = "BAD-DUE", None
        out.append({"id": k, "track": tm.group(1) if tm else "A", "state": state,
                    "base": min(dates) if dates else None, "last": max(counted) if counted else None,
                    "n_obs": len(e["obs"]), "n_counted": len(counted), "n_noted": e["noted"], "due": due})
    return out


def _add_obs(entry, line, counted):
    """-> 관측 기록 [키, 날짜, 셈](날짜 없으면 None). 셈은 아래 표지가 바꿀 수 있어 OBS 병합은 끝에서 한다(_merge)."""
    dm = DATE_RE.search(line)
    if not dm:
        return None
    sm = re.search(r"OBS-\d+", line)
    try:
        when = datetime.date.fromisoformat(dm.group(1))
    except ValueError:      # 달력에 없는 날짜(2026-02-30) — 날짜 없는 관측으로 둔다(보고 전체를 멈추지 않는다)
        return None
    rec = [sm.group(0) if sm else f"line:{len(entry['recs'])}", when, counted]
    entry["recs"].append(rec)
    return rec


def _merge(recs):
    """-> {키: (첫 날짜, 셈)} — 같은 OBS 재기록은 한 관측이다. 한 기록이라도 세면 센다(재기록의 '미반영'이 원 관측을 지우지 않는다)."""
    obs = {}
    for key, d, counted in recs:
        first, was = obs.get(key, (d, False))
        obs[key] = (min(first, d), was or counted)
    return obs


def disposition(row, new_due):
    """재평가필요 · 판정불가 항목의 기본 처분 제안 — 관측 0회는 제거 · 관측이 있으면 보류와 새 기한(원장 정책 줄의 값)."""
    noted = row.get("n_noted", 0)
    if row["n_obs"] == 0 and noted == 0:
        return "제거 · 관측 0회"
    due = new_due.isoformat() if new_due else "미정(원장에 '기본 처분 새 기한' 줄 없음)"
    undated = f" · 날짜 없는 관측 기록 {noted}줄" if row["n_obs"] == 0 else ""
    return f"보류 · 새 기한 {due} · 관측 {row['n_obs']}회{undated}"


def report_ledger(path, now, dispositions=False):
    try:
        text = open(path, encoding="utf-8").read()
    except OSError as e:
        print(f"❌ 원장을 읽지 못했다: {e}", file=sys.stderr)
        return 2
    rows = parse_ledger(text)
    if not rows:
        print("❌ 원장에 `### L-N:` · `### P2-C:` 꼴 항목이 없다 — 판정 불가", file=sys.stderr)
        return 2
    n = dict.fromkeys(EXIT, 0)
    dm = NEW_DUE_RE.search(text)
    try:
        new_due = datetime.date.fromisoformat(dm.group(1)) if dm else None
    except ValueError:
        print(f"⚠️ 정책 줄 '기본 처분 새 기한: {dm.group(1)}' 이 달력에 없는 날짜다 — 정책 줄을 고친다(새 기한 미정으로 본다)", file=sys.stderr)
        new_due = None
    for r in rows:
        verdict, why = decide(r["track"], r["state"], r["base"], r["last"], now, r.get("due"))
        n[verdict] += 1
        print(f"{r['id']}\ttrack={r['track']}\tstate={r['state']}\tbase={r['base']}\tlast={r['last']}\t"
              f"obs={r['n_obs']}(counted {r['n_counted']})\t→ {verdict} · {why}")
        if dispositions and verdict != KEEP:
            print(f"{r['id']}\t기본 처분 제안: {disposition(r, new_due)}")
    print(f"ledger: {len(rows)} entries · {RE_EVAL} {n[RE_EVAL]} · {UNDECIDABLE} {n[UNDECIDABLE]} · {KEEP} {n[KEEP]} (보고만 — 원장은 바꾸지 않는다)")
    return 2 if n[UNDECIDABLE] else 1 if n[RE_EVAL] else 0


def main() -> int:
    ap = argparse.ArgumentParser(description="candidate 만료 판정")
    ap.add_argument("--track", default="A")
    ap.add_argument("--state", default="candidate")
    ap.add_argument("--base-date")
    ap.add_argument("--last-eligible")
    ap.add_argument("--now", help="고정 시각 YYYY-MM-DD (미지정 시 오늘)")
    ap.add_argument("--ledger", help="승격 원장 파일 — 항목 전부를 판정해 보고(쓰지 않는다)")
    ap.add_argument("--dispositions", action="store_true",
                    help="--ledger 와 함께 — 재평가필요 · 판정불가 항목마다 기본 처분 제안 한 줄(제안만 · 원장 무변경 · exit 불변)")
    ap.add_argument("--self-test", action="store_true")
    args = ap.parse_args()
    if args.self_test:
        return self_test()

    def pd(v):
        if not v:
            return None
        try:
            return datetime.date.fromisoformat(v)
        except ValueError:
            print(f"❌ 날짜 형식 오류: {v}", file=sys.stderr)
            raise SystemExit(2)

    now = pd(args.now) or datetime.date.today()
    if args.ledger:
        return report_ledger(args.ledger, now, args.dispositions)
    verdict, why = decide(args.track, args.state, pd(args.base_date), pd(args.last_eligible), now)
    print(f"track={args.track} state={args.state} → {verdict}")
    print(f"  {why}")
    return EXIT[verdict]


# ── self-test — 계획이 요구한 5종 + 경계 ────────────────────────────────────
def self_test() -> int:
    D = datetime.date.fromisoformat
    passed, fails, done = 0, [], []

    def case(name, want, track="A", state="candidate", base=None, last=None, now="2026-09-22", needle=None):
        nonlocal passed
        got, why = decide(track, state, D(base) if base else None,
                          D(last) if last else None, D(now))
        if got != want:
            fails.append(f"{name}: {got} (기대 {want}) · {why}")
        elif needle and needle not in why:
            fails.append(f"{name}: 사유에 {needle!r} 없음 — {why}")
        else:
            passed += 1
            done.append(name)

    # ① 경계 날짜 — 3개월 되는 날은 **경과**로 본다(>=)
    case("boundary-exact", RE_EVAL, base="2026-06-22", now="2026-09-22")
    case("boundary-minus1", KEEP, base="2026-06-22", now="2026-09-21")
    # ⛔ 월말 clamp — 90일 더하기와 다르다
    case("month-end-clamp", RE_EVAL, base="2025-11-30", now="2026-02-28")
    case("month-end-clamp-minus1", KEEP, base="2025-11-30", now="2026-02-27")
    # ② 날짜 누락 → 판정불가 (⛔ 유지 아님)
    case("no-base-date", UNDECIDABLE, base=None, needle="시계가 없으면")
    # ③ 같은 세션 중복 관측 — 호출부가 dedup 하므로 last_eligible 이 같으면 시계도 같다
    case("eligible-resets-clock", KEEP, base="2026-01-01", last="2026-09-01")
    case("duplicate-same-day-no-double-reset", KEEP, base="2026-01-01", last="2026-09-01",
         needle="2026-09-01")
    # ④ DEFERRED → 6개월
    case("deferred-3mo-keeps", KEEP, state="DEFERRED", base="2026-06-22", now="2026-09-22")
    case("deferred-6mo-reeval", RE_EVAL, state="DEFERRED", base="2026-03-22", now="2026-09-22",
         needle="6개월")
    # ⑤ 이미 구현된 항목 → 날짜와 무관하게 재평가
    case("implemented-reeval", RE_EVAL, state="implemented", base="2026-09-21",
         needle="원장이 현실과 어긋난다")
    # 보강 — REMOVED 는 유지 · 미지 상태는 판정불가
    case("removed-keeps", KEEP, state="REMOVED", base="2020-01-01")
    case("unknown-state", UNDECIDABLE, state="보류", base="2026-01-01", needle="모른다")

    # ⑥ 기본 처분 제안(--dispositions) — 재평가 · 판정불가 항목마다 한 줄 · 옵션 없으면 0줄 · exit 불변
    ledger = ("# 원장\n\n기본 처분 새 기한: 2027-03-31\n\n"
              "### L-1: 관측 1회 · 기한 지남\n- 관측 #1 OBS-1 Date: 2026-01-10\n\n"
              "### L-2: 관측 0회 · 날짜 없음\n- 설명만 있다\n\n"
              "### L-3: 최근 관측 · 유지\n- **관측 #1** OBS-3 Date: 2026-09-01\n")

    def run_ledger(text, disp):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "ledger.md")
            open(p, "w", encoding="utf-8").write(text)
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                rc = report_ledger(p, D("2026-09-22"), disp)
        return rc, [l for l in out.getvalue().splitlines() if "기본 처분 제안" in l]

    def cell(name, ok, why):
        nonlocal passed
        if ok:
            passed += 1
            done.append(name)
        else:
            fails.append(f"{name}: {why}")

    rc_on, on = run_ledger(ledger, True)
    rc_off, off = run_ledger(ledger, False)
    want = ["L-1\t기본 처분 제안: 보류 · 새 기한 2027-03-31 · 관측 1회", "L-2\t기본 처분 제안: 제거 · 관측 0회"]
    cell("disp-overdue-each-line", on == want, f"got {on}")
    cell("disp-off-no-output", off == [], f"got {off}")
    cell("disp-exit-code", rc_on == rc_off == 2, f"rc on={rc_on} off={rc_off}")
    _, nodue = run_ledger(ledger.replace("기본 처분 새 기한: 2027-03-31\n", ""), True)
    _, und = run_ledger(ledger + "\n### L-4: 날짜 없는 관측만\n- 관측 #1: OBS-9 (설명만)\n", True)
    cell("disp-undated-observation-holds", any(l.startswith("L-4\t") and "보류" in l and "날짜 없는 관측 기록 1줄" in l for l in und), f"got {und}")
    pid = "### P2-C: 외부 catch — 트랙 C\n- 관측 #0: OBS-9 (설명만)\n\n## 다른 절 (관측 #1)\n\n### ~~P1-B: 닫힌 항목~~ — 종결 (2026-08-24)\n- 관측 #1: OBS-8\n"
    _, pon = run_ledger(ledger + "\n" + pid, True)
    cell("p-id-entry-judged-closed-skipped", [l.split("\t")[0] for l in pon if l.startswith("P")] == ["P2-C"]
         and any("날짜 없는 관측 기록 1줄" in l for l in pon if l.startswith("P2-C\t")), f"got {pon}")
    cell("p-id-observation-heading-counted", [r["n_obs"] for r in parse_ledger("### P2-C: 외부 catch — 트랙 C\n\n### P2-C 관측 #1 (OBS-9, 2026-09-01)\n")] == [1], "관측 절을 세지 않았다")
    form = "### P1-E: 조치 이름 — 관측 #1\n- Session: T-1\n- Date: 2026-09-01\n- 관측 내용: 발동\n"
    cell("ledger-form-date-line-counted", [(r["n_obs"], str(r["base"])) for r in parse_ledger(form)] == [(1, "2026-09-01")], f"got {parse_ledger(form)}")
    twice = "### P2-C: 조치 — 트랙 C\n- 관측 #1: OBS-42 | Date: 2026-09-01\n\n### P2-C: 조치 — 관측 #1 (OBS-42)\n- Date: 2026-09-03\n"
    cell("same-obs-in-two-forms-counted-once", [(r["n_obs"], str(r["base"])) for r in parse_ledger(twice)] == [(1, "2026-09-01")], f"got {parse_ledger(twice)}")
    talk = "### P2-C: 외부 catch — 트랙 C\n- 관측 #0: OBS-9 (설명만)\n- 앵커 배선 (2026-08-31): 관측 #1 이 발생해도 올릴 지점이 없다\n"
    cell("mention-is-not-observation", [(r["n_noted"], r["n_obs"]) for r in parse_ledger(talk)] == [(1, 0)], f"got {parse_ledger(talk)}")
    cell("disp-no-policy-line-undecided", any("새 기한 미정" in l for l in nodue) and not any("2027" in l for l in nodue), f"got {nodue}")

    # ⑦ 사람이 적은 처분 줄 — 제거는 날짜가 없어도 유지 · 보류의 새 기한이 시계
    D2 = D("2026-12-31")
    cell("removed-without-date-keeps", decide("A", "REMOVED", None, None, D2)[0] == KEEP, "폐기 항목이 날짜 검사에 걸렸다")
    cell("due-before-keeps", decide("A", "DEFERRED", D("2026-01-01"), None, D2, D("2027-03-31"))[0] == KEEP, "새 기한 전인데 재평가")
    cell("due-passed-reeval", decide("A", "DEFERRED", D("2026-01-01"), None, D("2027-04-01"), D("2027-03-31"))[0] == RE_EVAL, "새 기한이 지났는데 유지")
    disposed = ("### L-1: 관측 1회\n- **처분 (2026-12-09)**: 보류 · 새 기한 2027-03-31 — 기본 처분(관측 1회)\n- 관측 #1 OBS-1 Date: 2026-01-10\n\n"
                "### L-2: 관측 0회\n- **처분 (2026-12-09)**: 제거 — 기본 처분(관측 0회)\n")
    with tempfile.TemporaryDirectory() as d:
        p = os.path.join(d, "ledger.md")
        open(p, "w", encoding="utf-8").write(disposed)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            rc = report_ledger(p, D2)
    rows = {l.split("\t")[0]: l for l in out.getvalue().splitlines() if l.startswith("L-")}
    bad = disposed.replace("새 기한 2027-03-31", "새 기한 2027-02-30") + "- 관측 #2 OBS-2 Date: 2026-02-30\n"
    try:
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "ledger.md")
            open(p, "w", encoding="utf-8").write(bad + "\n기본 처분 새 기한: 2027-02-31\n")
            out = io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
                report_ledger(p, D2, True)
        bad_lines = [l for l in out.getvalue().splitlines() if l.startswith("L-1\t")]
        bad_ok = any("state=BAD-DUE" in l and UNDECIDABLE in l for l in bad_lines)
    except ValueError as e:
        bad_ok, bad_lines = False, [f"ValueError {e}"]
    cell("bad-dates-undecidable-not-abort", bad_ok, f"got {bad_lines}")
    cell("ledger-disposition-parsed", rc == 0 and "state=DEFERRED" in rows.get("L-1", "") and "새 기한 2027-03-31 미도달" in rows.get("L-1", "")
         and "state=REMOVED" in rows.get("L-2", ""), f"rc={rc} rows={rows}")

    if os.environ.get("FZ_SELFTEST_LIST"):
        for name in done:
            print(f"PASS  {name}")
    for f in fails:
        print(f"  FAIL {f}")
    total = passed + len(fails)
    print(f"self-test {passed}/{total} passed")
    return 0 if not fails else 1


if __name__ == "__main__":
    sys.exit(main())
