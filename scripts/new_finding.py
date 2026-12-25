#!/usr/bin/env python3
"""fz-findings 새 엔트리 진입점 — `eject_findings.py --new-entry` · `--reobserve` 로 인자를 넘기고, 새 엔트리를 쓴 뒤 위생 검사를 돌린다(F-1035).

구현은 잠금 · 번호 · INDEX 두 표 · 유형 대조를 가진 `eject_findings.py` 한 곳이다 — 같은 일을 두 벌로 두지 않는다.

  python3 scripts/new_finding.py ROOT --slug S --from FILE [--line 한줄] [--recur F-x | --new-class [--class-note 비고]]
  python3 scripts/new_finding.py --reobserve F-x --root ROOT --from FILE

새 엔트리를 쓴 뒤: `check_findings_hygiene.py --root ROOT --strict` 의 세 축(중복 ID · INDEX 미등재 · recurs_of 유형 불일치)을 본다.
  ⛔ 하나라도 0 이 아니면 exit 1 — 엔트리는 이미 썼다(되돌리지 않는다). 세 줄 중 하나라도 못 읽으면 exit 2(판정 불가).
  ⛔ 세 축이 0 이어도 --strict 가 다른 축(canonical 경로 등)으로 실패하면(exit 1) 그 VIOLATION 줄과 exit 1 · --strict 가 판정하지 못하면(UNRUN) exit 2 —
     출력 일부만 읽고 exit 를 버리면 세 축 밖 위반이 지나간다(F-1048).
초안의 `axis` 가 정규 목록 밖이면 쓰는 쪽이 쓰기 전에 거부한다(entries/ · INDEX 그대로 · F-1315).
exit = 쓰기 실패면 eject_findings.py 의 exit 그대로 (1 거부 · 2 판정 불가) · 쓴 뒤에는 위 대조
"""
# diff-parse: not-a-diff — `startswith("-")` 는 첫 argv 가 옵션인지(루트 위치 인자인지) 가르는 판별이다.
from __future__ import annotations

import pathlib
import re
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
EJECT = HERE / "eject_findings.py"
HYGIENE = HERE / "check_findings_hygiene.py"
AXES = (("중복 ID", re.compile(r"^\s*중복 ID\s*:\s*(\d+)\s*$", re.M)),
        ("INDEX 미등재", re.compile(r"^\s*INDEX 미등재 엔트리\s*:\s*(\d+)\s*$", re.M)),
        ("유형 불일치", re.compile(r"^\s*\[WARN\] recurs_of 클래스 불일치:\s*(\d+)\s*$", re.M)))


def forward(args: list) -> list:
    """넘길 명령 — 첫 인자가 옵션이 아니면 `--new-entry ROOT` 로 읽는다."""
    if args and not args[0].startswith("-"):
        args = ["--new-entry", args[0]] + args[1:]
    return [sys.executable, str(EJECT)] + args


def entry_root(cmd: list):
    """새 엔트리 ROOT — 쓰는 쪽(eject_findings)과 같은 argparse 정의로 읽는다. 반복은 마지막 값 · 빈 `=` 는 '.' · 줄임 ·
    위치 인자 뒤 `--new-entry=` 꼴까지 쓰는 루트와 같다. 재관측 · 그 밖 호출이면 None. 따로 파싱하면 쓰기는 되고 사후 대조가
    다른 루트를 보거나 빠진다(F-1048 · F-1055). 인자 오류는 쓰는 쪽이 먼저 거부한다(이 함수는 쓰기가 성공한 뒤에만 부른다).
    `--with-lock ROOT -- 명령…` 은 쓰는 쪽도 argparse 앞에서 가른다 — 같은 자리에서 None(새 엔트리 아님)."""
    if cmd[2:3] == ["--with-lock"]:
        return None
    sys.path.insert(0, str(HERE))
    import eject_findings
    root = eject_findings.build_parser().parse_args(cmd[2:]).new_entry
    return None if root is None else str(root)


def after_check(root: str) -> int:
    """새 엔트리를 쓴 뒤 위생 검사 세 축 + --strict exit — 0 · 1(축 비0 · --strict 위반) · 2(줄을 못 읽음 · --strict UNRUN)."""
    p = subprocess.run([sys.executable, str(HYGIENE), "--root", root, "--strict"], capture_output=True, text=True, timeout=300)
    got = {}
    for name, rx in AXES:
        m = rx.search(p.stdout)
        if not m:
            print(f"UNRUN: 위생 검사 출력에 '{name}' 줄이 없다 (exit {p.returncode}) — 엔트리는 썼다 · 대조는 판정 불가", file=sys.stderr)
            return 2
        got[name] = int(m.group(1))
    print("위생 대조(새 엔트리 뒤): " + " · ".join(f"{k} {v}" for k, v in got.items()))
    if any(got.values()):
        print("⛔ 엔트리는 썼다 — 위 축을 고친다(중복 번호 · 대기열 행 · recurs_of 유형). "
              f"python3 {HYGIENE.name} --root {root} --strict 로 대상 줄을 본다", file=sys.stderr)
        return 1
    lines = (p.stdout + "\n" + p.stderr).splitlines()
    if p.returncode == 1:
        viol = [ln for ln in lines if ln.startswith("VIOLATION")]
        print(f"⛔ 엔트리는 썼다 — 위생 검사 --strict 가 세 축 밖에서 실패했다: "
              f"{viol[-1] if viol else '(VIOLATION 줄 없음)'} — python3 {HYGIENE.name} --root {root} --strict 로 대상 줄을 본다(F-1048)",
              file=sys.stderr)
        return 1
    if p.returncode != 0:
        unrun = [ln for ln in lines if ln.startswith("UNRUN")]
        print(f"UNRUN: 위생 검사 --strict 가 판정하지 못했다(exit {p.returncode}) — "
              f"{unrun[-1] if unrun else '(UNRUN 줄 없음)'} · 엔트리는 썼다 · 대조는 판정 불가(F-1048)", file=sys.stderr)
        return 2
    return 0


def self_test() -> int:
    """가짜 레지스트리에 실제로 넘긴다(실제 실행 · 가짜 루트) — new-finding-forwards · new-finding-hygiene-after."""
    head = ("# INDEX\n\n## 대기열\n\n| ID | 날짜 | class | failure_class | 한 줄 | 탐지자 | status | 문서 |\n|---|---|---|---|---|---|---|---|\n"
            "\n## failure_class 목록\n\n| failure_class | 대기 엔트리 | 세션 수 | 비고 |\n|---|---|---|---|\n")
    draft = ("---\nid: F-NNN\ntitle: \"진입점 시험\"\ndate: 2026-12-15\nclass: hole\nfailure_class: {fc}\n"
             "status: open\ndetector: lead\nexit_condition: 반영: 시험 조건\nobserved_with: m · cc x · fz y\n---\n# F-NNN — 진입점 시험\n")
    applied = "# APPLIED\n"   # --strict 의 번호 충돌 판정 재료 — 없으면 --strict 가 UNRUN(exit 2)이다(F-1048)
    results = []
    with tempfile.TemporaryDirectory() as tmp:
        root = pathlib.Path(tmp) / "reg"
        (root / "entries").mkdir(parents=True)
        (root / "INDEX.md").write_text(head, encoding="utf-8")
        (root / "APPLIED.md").write_text(applied, encoding="utf-8")
        src = pathlib.Path(tmp) / "draft.md"
        src.write_text(draft.format(fc="entry-point-forward-probe"), encoding="utf-8")
        p = subprocess.run([sys.executable, __file__, str(root), "--slug", "probe", "--from", str(src), "--new-class"],
                           capture_output=True, text=True, timeout=120)
        idx = (root / "INDEX.md").read_text(encoding="utf-8")
        good = (p.returncode == 0 and (root / "entries" / "F-001-probe.md").is_file() and "| F-001 | 2026-12-15 |" in idx
                and "| `entry-point-forward-probe` | F-001 | 1 |" in idx and "위생 대조(새 엔트리 뒤): 중복 ID 0 · INDEX 미등재 0 · 유형 불일치 0" in p.stdout)
        results.append(("new-finding-forwards", good, f"rc={p.returncode} · {p.stdout[-200:]!r} · {p.stderr[-300:]!r}"))
    with tempfile.TemporaryDirectory() as tmp:
        root = pathlib.Path(tmp) / "reg"
        (root / "entries").mkdir(parents=True)
        (root / "INDEX.md").write_text(head + "| `dup-shape` | F-001 · F-001 | 1 | x |\n", encoding="utf-8")
        (root / "APPLIED.md").write_text(applied, encoding="utf-8")
        for sl in ("F-001-one", "F-001-two"):   # 손으로 쓴 같은 번호 둘 — 새 엔트리는 써지고 대조가 비0
            (root / "entries" / f"{sl}.md").write_text(draft.format(fc="dup-shape").replace("F-NNN", "F-001"), encoding="utf-8")
        src = pathlib.Path(tmp) / "draft.md"
        src.write_text(draft.format(fc="entry-point-forward-probe"), encoding="utf-8")
        p = subprocess.run([sys.executable, __file__, str(root), "--slug", "probe", "--from", str(src), "--new-class"],
                           capture_output=True, text=True, timeout=120)
        good = p.returncode == 1 and (root / "entries" / "F-002-probe.md").is_file() and "중복 ID 1" in p.stdout and "엔트리는 썼다" in p.stderr
        results.append(("new-finding-hygiene-after", good, f"rc={p.returncode} · {p.stdout[-300:]!r} · {p.stderr[-300:]!r}"))
    other = ("세 축 밖에서 실패", "VIOLATION: --strict", "canonical 1")
    for name, extra_line, with_applied, want_rc, want_err, form in (
            # 세 축은 0 · --strict 는 canonical 경로로 위반 — exit 를 버리면 0 으로 지나간다(F-1048)
            ("new-finding-strict-other-axis", "canonical: /nowhere/x.md\n", True, 1, other, "pos"),
            # APPLIED.md 가 없으면 --strict 가 판정하지 못한다 — 0(통과)도 1(위반)도 아니라 2(판정 불가)
            ("new-finding-strict-unrun", "", False, 2, ("UNRUN: 위생 검사 --strict 가 판정하지 못했다", "APPLIED.md"), "pos"),
            # eject 가 받는 다른 인자 꼴도 사후 대조가 붙는다 — `=` · 줄임
            ("new-finding-eq-form-audits", "canonical: /nowhere/x.md\n", True, 1, other, "eq"),
            ("new-finding-abbrev-form-audits", "canonical: /nowhere/x.md\n", True, 1, other, "abbr")):
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp) / "reg"
            (root / "entries").mkdir(parents=True)
            (root / "INDEX.md").write_text(head, encoding="utf-8")
            if with_applied:
                (root / "APPLIED.md").write_text(applied, encoding="utf-8")
            src = pathlib.Path(tmp) / "draft.md"
            src.write_text(draft.format(fc="entry-point-forward-probe").replace("status: open\n", "status: open\n" + extra_line), encoding="utf-8")
            lead = {"pos": [str(root)], "eq": [f"--new-entry={root}"], "abbr": ["--new-e", str(root)]}[form]
            p = subprocess.run([sys.executable, __file__, *lead, "--slug", "probe", "--from", str(src), "--new-class"],
                               capture_output=True, text=True, timeout=120)
            good = (p.returncode == want_rc and (root / "entries" / "F-001-probe.md").is_file()
                    and "중복 ID 0 · INDEX 미등재 0 · 유형 불일치 0" in p.stdout and all(w in p.stderr for w in want_err))
            results.append((name, good, f"rc={p.returncode} · {p.stdout[-300:]!r} · {p.stderr[-300:]!r}"))
    for name, axis, want_rc in (("f1315-axis-outside-list-not-written", "harness", 1), ("f1315-axis-in-list-written", "tool", 0)):
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp) / "reg"
            (root / "entries").mkdir(parents=True)
            (root / "INDEX.md").write_text(head, encoding="utf-8")
            (root / "APPLIED.md").write_text(applied, encoding="utf-8")
            src = pathlib.Path(tmp) / "draft.md"
            src.write_text(draft.format(fc="entry-point-forward-probe").replace("status: open\n", f"status: open\naxis: {axis}\n"), encoding="utf-8")
            p = subprocess.run([sys.executable, __file__, str(root), "--slug", "probe", "--from", str(src), "--new-class"],
                               capture_output=True, text=True, timeout=120)
            wrote = [q.name for q in (root / "entries").iterdir()]
            untouched = (root / "INDEX.md").read_text(encoding="utf-8") == head
            good = p.returncode == want_rc and (wrote == [] and untouched and "정규 목록 밖" in p.stderr if want_rc else wrote == ["F-001-probe.md"])
            results.append((name, good, f"rc={p.returncode} · entries {wrote} · {p.stderr[-300:]!r}"))
    # 쓰는 루트와 감사하는 루트가 같다 — 감사 루트(깨끗)와 쓰는 루트(세 축 밖 위반)를 갈라, 다른 루트를 보면 rc 0 으로 지나간다(F-1055 · F-1048)
    for name, lead_of, cwd_is_dirty in (
            ("f1055-new-entry-repeat-last-wins", lambda clean, dirty: ["--new-entry", str(clean), "--new-entry", str(dirty)], False),
            ("f1055-new-entry-empty-eq-dot", lambda clean, dirty: ["--new-entry", str(clean), "--new-entry="], True),
            ("f1048-positional-then-eq-audits-writer-root", lambda clean, dirty: [str(clean), f"--new-entry={dirty}"], False)):
        with tempfile.TemporaryDirectory() as tmp:
            regs = {}
            for k in ("clean", "dirty"):
                r = pathlib.Path(tmp) / k
                (r / "entries").mkdir(parents=True)
                (r / "INDEX.md").write_text(head, encoding="utf-8")
                (r / "APPLIED.md").write_text(applied, encoding="utf-8")
                regs[k] = r
            src = pathlib.Path(tmp) / "draft.md"
            src.write_text(draft.format(fc="entry-point-forward-probe").replace("status: open\n", "status: open\ncanonical: /nowhere/x.md\n"), encoding="utf-8")
            p = subprocess.run([sys.executable, __file__, *lead_of(regs["clean"], regs["dirty"]), "--slug", "probe", "--from", str(src), "--new-class"],
                               capture_output=True, text=True, timeout=120, cwd=regs["dirty"] if cwd_is_dirty else tmp)
            wrote = [k for k, r in regs.items() if (r / "entries" / "F-001-probe.md").is_file()]
            good = p.returncode == 1 and wrote == ["dirty"] and all(w in p.stderr for w in other)
            results.append((name, good, f"rc={p.returncode} · 쓴 루트 {wrote} · {p.stdout[-200:]!r} · {p.stderr[-300:]!r}"))
    with tempfile.TemporaryDirectory() as tmp:   # `--with-lock` 은 쓰는 쪽 argparse 밖 경로다 — 명령 rc 를 그대로 낸다(사후 대조 없음)
        root = pathlib.Path(tmp) / "reg"
        (root / "entries").mkdir(parents=True)
        rcs = [subprocess.run([sys.executable, __file__, "--with-lock", str(root), "--", sys.executable, "-c", f"raise SystemExit({c})"],
                              capture_output=True, text=True, timeout=120).returncode for c in (0, 3)]
        results.append(("new-finding-with-lock-passthrough", rcs == [0, 3], f"rc {rcs} (기대 [0, 3])"))
    for name, good, why in results:
        print(f"  {'ok  ' if good else 'FAIL'} {name}" + ("" if good else f" — {why}"))
    ok = sum(g for _, g, _ in results)
    print(f"self-test {ok}/{len(results)} 통과")
    return 0 if ok == len(results) else 1


def main() -> int:
    if sys.argv[1:] == ["--self-test"]:
        return self_test()
    if len(sys.argv) < 2:
        print(__doc__, file=sys.stderr)
        return 2
    cmd = forward(sys.argv[1:])
    rc = subprocess.run(cmd).returncode
    root = entry_root(cmd)
    return after_check(root) if rc == 0 and root else rc


if __name__ == "__main__":
    sys.exit(main())
