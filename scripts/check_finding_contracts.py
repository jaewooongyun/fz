#!/usr/bin/env python3
r"""check_finding_contracts.py — 문서로 고친 finding 의 계약(문구 있음 · 없음 · 정확한 횟수)을 표로 대조한다.

왜: 문서 결함을 고쳐도 그 문장이 다음 편집에서 조용히 사라지거나 옛 문구가 함께 남으면 아무 검사도 말하지 않았다
(F-025 — 새 문구 존재만 재고 옛 문구 잔존을 놓쳤다). 고친 자리마다 되돌리면 실패하는 셀이 있어야 한다.

표: tests/fixtures/docs/finding-contracts.tsv — 열 `id  path  kind  text` (탭 구분 · `#` 줄은 주석)
  kind = has      — path 에 text 가 1번 이상 있다
         has:replace — has 와 같다 + 대체 변경 표지: 같은 ID · 같은 path 에 옛 문구 lacks 짝이 있어야 한다(--audit-pairs 가 잰다)
         lacks    — path 에 text 가 없다(대체 변경의 옛 문구)
         count=N  — path 에 text 가 정확히 N번 있다(사본 수 고정)
  path 는 플러그인 루트 기준 상대 경로

본문을 고칠 때 — 줄이거나 옮기는 변경은 아래를 같은 Step 에서 한다(T=표)
  1. 묶인 행을 찾는다: `awk -F'\t' '$2=="<고칠 파일>"{print NR": "$0}' "$T"` · 옮기거나 지우는 이름은 `index($4,"<이름>")` 로 한 번 더. 0행이면 행이 있는 파일로 같은 명령이 도는지 본다
  2. 그 행의 문구가 있는 줄을 찾는다: `LC_ALL=C grep -nF -- "<문구>" <고칠 파일>` — 고칠 줄과 겹치지 않으면 행을 그대로 둔다
  3. 겹치면 행도 고친다 — 파일을 옮김: path 칸을 새 경로로(lacks 행도) · 글만 줄임: 고정한 조각이 새 글에 남게 쓴다 · 문구를 바꿈: 새 문구 has:replace 와 옛 문구 lacks 를 같은 ID · 같은 path 짝으로 · 규칙을 지움: 승인된 삭제이거나 트리밍 규칙이 허용한 예외일 때만 행을 지우고 ID 와 사유를 남긴다
  4. 그 ID 만 먼저 돌린다: `--ids <F-ID>:<남길 행 수>` · 이어서 `--audit-pairs` 로 짝을 본다
  5. 원장 CHECK 의 `--ids F-NNN:k` 에는 이동과 삭제가 끝난 뒤의 행 수를 적는다

사용:
  check_finding_contracts.py [--root DIR] [--table TSV] [--ids F-NNN[:k],…]
    --ids 를 주면 그 ID 들만 본다. ID 마다 행이 k 개(기본 1) 이상이고 전부 충족해야 통과다.
    --ids 가 없으면 표의 모든 행을 본다.
  check_finding_contracts.py --audit-pairs [--root DIR] [--table TSV]
    대체 표지 has:replace 마다 같은 ID · 같은 path 의 lacks 짝이 있는가(없으면 1) + 표 전수 감사 줄(has 중 짝 있는 행 ·
    존재만 보는 행 · 그 ID 들). F-025: 새 문구 존재만 재는 계약은 옛 문구가 함께 남아도 통과한다 — 대체 변경이면 짝을 단다
  check_finding_contracts.py --self-test

exit: 0 충족 · 1 위반(문구 부재 · 잔존 · 횟수 · 행 부족 · 모르는 ID) · 2 UNRUN(표 · 대상 파일 부재 · 형식 오류 · 머리줄만 있는 빈 표 ·
      UTF-8 로 읽지 못한 표 — ⛔ 통과 아님). 대상 파일이 없는 행이 있어도 나머지 행은 끝까지 판정한다 — 위반이 함께 있어도 2 다
출력: ID 마다 `ok F-NNN rows=k` 또는 `FAIL F-NNN: <사유>` · 없는 파일마다 `UNRUN: 대상 파일이 없다: <경로> (행 N개)` · self-test 는 케이스마다 `PASS <셀>`
Python 3.9 stdlib 전용.
"""
from __future__ import annotations

import argparse
import os
import re
import sys
import tempfile
from pathlib import Path

OK, VIOLATION, UNRUN = 0, 1, 2
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
DEFAULT_TABLE = "tests/fixtures/docs/finding-contracts.tsv"
ID_RE = re.compile(r"F-\d{3,}[a-z]?\Z")
KIND_RE = re.compile(r"(has(?::replace)?|lacks|count=(\d+))\Z")


class Unrun(Exception):
    pass


def load(table: Path):
    if not table.is_file():
        raise Unrun(f"표가 없다: {table}")
    try:
        text = table.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as e:
        raise Unrun(f"표를 읽지 못했다: {table.name} — {e.__class__.__name__}")
    rows = []
    for n, line in enumerate(text.split("\n"), 1):
        if not line.strip() or line.startswith("#") or line.startswith("id\t"):
            continue
        cells = line.split("\t")
        if len(cells) != 4:
            raise Unrun(f"{table.name}:{n} 열이 4개가 아니다({len(cells)})")
        fid, path, kind, text = cells
        if not ID_RE.match(fid) or not KIND_RE.match(kind) or not path or not text:
            raise Unrun(f"{table.name}:{n} 형식 오류 — id={fid!r} kind={kind!r}")
        rows.append((n, fid, path, kind, text))
    if not rows:
        raise Unrun(f"{table.name} 에 계약 행이 없다 — 머리줄만 있는 표는 통과가 아니다")
    return rows


def check_row(root: Path, path: str, kind: str, text: str):
    n = (root / path).read_text(encoding="utf-8").count(text)
    if kind in ("has", "has:replace"):
        return None if n >= 1 else f"{path}: 문구 없음 — {text[:60]!r}"
    if kind == "lacks":
        return None if n == 0 else f"{path}: 옛 문구 {n}회 남음 — {text[:60]!r}"
    want = int(KIND_RE.match(kind).group(2))
    return None if n == want else f"{path}: {n}회(기대 {want}) — {text[:60]!r}"


def run(root: Path, table: Path, ids_spec: str | None) -> int:
    try:
        rows = load(table)
        want = {}
        if ids_spec:
            for tok in ids_spec.split(","):
                tok = tok.strip()
                if not tok:
                    continue
                fid, _, k = tok.partition(":")
                if not ID_RE.match(fid) or (k and not k.isdigit()):
                    raise Unrun(f"--ids 형식 오류: {tok!r}")
                want[fid] = int(k or 1)
        else:
            for _, fid, *_ in rows:
                want.setdefault(fid, 1)
        bad, gone = 0, {}
        for fid, k in want.items():
            mine = [r for r in rows if r[1] == fid]
            why = []
            if len(mine) < k:
                why.append(f"행 {len(mine)}개 < 요구 {k}개" if mine else "표에 행이 없다(모르는 ID)")
            for _, _, path, kind, text in mine:
                if not (root / path).is_file():
                    gone[path] = gone.get(path, 0) + 1
                    continue
                w = check_row(root, path, kind, text)
                if w:
                    why.append(w)
            if why:
                bad += 1
                print(f"FAIL {fid}: " + " · ".join(why))
            elif not any(r[2] in gone for r in mine):
                print(f"ok {fid} rows={len(mine)}")
    except Unrun as e:
        print(f"UNRUN: {e}")
        return UNRUN
    for path, n in gone.items():
        print(f"UNRUN: 대상 파일이 없다: {path} (행 {n}개)")
    return UNRUN if gone else VIOLATION if bad else OK


def audit_pairs(table: Path) -> int:
    try:
        rows = load(table)
    except Unrun as e:
        print(f"UNRUN: {e}")
        return UNRUN
    lacks = {(fid, path) for _, fid, path, kind, _ in rows if kind == "lacks"}
    has = [(n, fid, path, kind) for n, fid, path, kind, _ in rows if kind.startswith("has")]
    unpaired = [(n, fid, path) for n, fid, path, kind in has if kind == "has:replace" and (fid, path) not in lacks]
    for n, fid, path in unpaired:
        print(f"FAIL {fid}: {table.name}:{n} 대체 표지 has:replace 인데 같은 경로({path}) lacks 짝이 없다 — 옛 문구가 남아도 통과한다(F-025)")
    only = sorted({fid for _, fid, path, _ in has if (fid, path) not in lacks})
    paired = sum(1 for _, fid, path, _ in has if (fid, path) in lacks)
    print(f"AUDIT has {len(has)} — 같은 경로 lacks 짝 {paired} · 대체 표지 {sum(1 for h in has if h[3] == 'has:replace')} · "
          f"짝 없는 대체 표지 {len(unpaired)} · 존재만 보는 행 {len(has) - paired}(ID {len(only)}개 — 대체 변경이었다면 lacks 짝을 단다)")
    print("AUDIT 존재만 보는 ID: " + " ".join(only))
    return VIOLATION if unpaired else OK


def self_test() -> int:
    cases = []

    def case(name, files, table, ids, want_rc, want_out=None):
        cases.append((name, files, table, ids, want_rc, want_out))

    doc = {"docs/a.md": "새 규칙 한 줄\n사본 X\n사본 X\n"}
    case("fc-has-pass", doc, "F-001\tdocs/a.md\thas\t새 규칙", "F-001", OK, "ok F-001 rows=1")
    case("fc-has-missing-fails", doc, "F-001\tdocs/a.md\thas\t없는 문구", "F-001", VIOLATION, "FAIL F-001")
    case("fc-lacks-present-fails", doc, "F-002\tdocs/a.md\tlacks\t새 규칙", "F-002", VIOLATION, "옛 문구 1회")
    case("fc-count-mismatch-fails", doc, "F-003\tdocs/a.md\tcount=3\t사본 X", "F-003", VIOLATION, "2회(기대 3)")
    case("fc-missing-file-unrun", doc, "F-004\tdocs/none.md\thas\tx", "F-004", UNRUN, "UNRUN")
    case("fc-missing-files-listed", doc,   # 없는 파일 뒤의 행도 판정한다 · 못 본 행이 섞인 ID(F-001)는 ok 가 아니다
         "F-002\tdocs/gone.md\thas\tx\nF-002\tdocs/gone.md\tlacks\ty\nF-003\tdocs/a.md\tlacks\t새 규칙\nF-004\tdocs/a.md\thas\t새 규칙\n"
         "F-001\tdocs/a.md\thas\t새 규칙\nF-001\tdocs/none.md\thas\tx", None, UNRUN,
         "FAIL F-003: docs/a.md: 옛 문구 1회 남음 — '새 규칙'\nok F-004 rows=1\n"
         "UNRUN: 대상 파일이 없다: docs/gone.md (행 2개)\nUNRUN: 대상 파일이 없다: docs/none.md (행 1개)\n")
    case("fc-bad-row-unrun", doc, "F-005\tdocs/a.md\tmaybe\tx", "F-005", UNRUN, "형식 오류")
    case("fc-unknown-id-fails", doc, "F-001\tdocs/a.md\thas\t새 규칙", "F-009", VIOLATION, "모르는 ID")
    case("fc-min-rows-short-fails", doc, "F-001\tdocs/a.md\thas\t새 규칙", "F-001:2", VIOLATION, "행 1개 < 요구 2개")
    case("fc-all-rows-default", doc, "F-001\tdocs/a.md\thas\t새 규칙\nF-003\tdocs/a.md\tcount=2\t사본 X", None, OK, "ok F-003 rows=1")

    import contextlib
    import io
    passed, failed = 0, []
    with tempfile.TemporaryDirectory() as d:   # r3 F-025 — 대체 표지 has 의 lacks 짝 감사
        t = Path(d) / "c.tsv"
        res = {}
        for name, body in (("paired", "F-001\td.md\thas:replace\t새\nF-001\td.md\tlacks\t옛\nF-002\td.md\thas\tx"),
                           ("unpaired", "F-001\td.md\thas:replace\t새\nF-001\te.md\tlacks\t옛"),
                           ("plain-has", "F-002\td.md\thas\tx")):
            t.write_text("id\tpath\tkind\ttext\n" + body + "\n", encoding="utf-8")
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                res[name] = (audit_pairs(t), buf.getvalue())
        ok = (res["paired"][0] == OK and res["unpaired"][0] == VIOLATION and "lacks 짝이 없다" in res["unpaired"][1]
              and res["plain-has"][0] == OK and "존재만 보는 행 1" in res["paired"][1] and "AUDIT 존재만 보는 ID: F-002" in res["paired"][1])
        print(("PASS " if ok else "  FAIL ") + "r3-f025-audit-pairs" + ("" if ok else f" — {res}"))
        passed += ok
        if not ok:
            failed.append("r3-f025-audit-pairs")
    for name, files, table, ids, want_rc, want_out in cases:
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            for rel, txt in files.items():
                (root / rel).parent.mkdir(parents=True, exist_ok=True)
                (root / rel).write_text(txt, encoding="utf-8")
            t = root / "contracts.tsv"
            t.write_text("id\tpath\tkind\ttext\n" + table + "\n", encoding="utf-8")
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                rc = run(root, t, ids)
            out = buf.getvalue()
            if rc == want_rc and (want_out is None or want_out in out):
                passed += 1
                print(f"PASS {name}")
            else:
                failed.append(f"{name}: rc={rc}(기대 {want_rc}) 출력={out.strip()[:120]!r}")
    with tempfile.TemporaryDirectory() as d:   # 빈 표 · 못 읽는 표는 통과가 아니라 미판정이다
        t = Path(d) / "c.tsv"
        for name, data in (("fc-empty-table-unrun", "id\tpath\tkind\ttext\n# 주석만\n".encode("utf-8")),
                           ("fc-unreadable-table-unrun", b"id\tpath\tkind\ttext\nF-001\td.md\thas\tcaf\xe9\n")):
            t.write_bytes(data)
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                rc = run(Path(d), t, None)
            if rc == UNRUN and "UNRUN" in buf.getvalue():
                passed += 1
                print(f"PASS {name}")
            else:
                failed.append(f"{name}: rc={rc}(기대 {UNRUN}) 출력={buf.getvalue().strip()[:120]!r}")
    for f in failed:
        print(f"  FAIL {f}")
    print(f"self-test {passed}/{len(cases) + 3} passed")
    return OK if not failed else VIOLATION


def main() -> int:
    ap = argparse.ArgumentParser(description="finding 문서 계약 대조")
    ap.add_argument("--root", default=os.path.dirname(SCRIPT_DIR))
    ap.add_argument("--table", default=None)
    ap.add_argument("--ids", default=None, metavar="F-NNN[:k],…")
    ap.add_argument("--self-test", action="store_true")
    ap.add_argument("--audit-pairs", action="store_true")
    a = ap.parse_args()
    if a.self_test:
        return self_test()
    root = Path(a.root)
    if a.audit_pairs:
        return audit_pairs(Path(a.table) if a.table else root / DEFAULT_TABLE)
    return run(root, Path(a.table) if a.table else root / DEFAULT_TABLE, a.ids)


if __name__ == "__main__":
    sys.exit(main())
