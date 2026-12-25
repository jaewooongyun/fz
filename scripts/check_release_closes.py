#!/usr/bin/env python3
# lint:no-root-anchor — 대상 레지스트리를 --findings-root 인자로 받는 외부 검사기다
"""릴리스 노트 `Closes:` 와 레지스트리 반영 기록(applied) 대조 — 고쳤는데 닫히지 않는 경로를 막는다.

배출의 자동 출구는 릴리스 노트 `Closes:` 하나다. 그런데 고친 엔트리를 노트에 적을지는 저자의 기억에 달려 있었다
(실측 F-550 — v4.52.0 에서 고쳤는데 Closes 누락). 이 검사기는 기대 집합을 **실행 때** live 엔트리의
`applied: full` 에서 계산해 노트와 대조한다 — 해시로 고정한 표가 없다(F-401: 판 중간에 생긴 엔트리를 놓친다).

위반 여덟:
  (a) applied: full 인데 Closes 에 없다
  (b) Closes 토큰의 엔트리가 applied: partial 이다(applied 가 없으면 WARN)
  (c) applied full|partial 인데 applied_ref 가 없음 · pending · 없는 커밋 · HEAD 비조상
      — `applied_ref_era: pre-rewrite` 표시가 있고 그 SHA 객체가 이 저장소에 없을 때만 실재 · 조상 검사를 건너뛰고 NOTE 로 보인다.
        객체가 있으면 표시가 있어도 그대로 검사하고(일괄 건너뜀은 있는 커밋의 조상 위반까지 덮는다) hex 형식 검사는 늘 한다.
        객체가 없으면 재작성 전 SHA 와 오타를 가리지 못한다 — 그래서 건너뛴 엔트리마다 NOTE 줄을 낸다
  (d) 원장 승격 완료 절의 관측 엔트리가 live 인데 applied: full 이 아니다(D-2 — check_findings_hygiene 함수)
  (e) 원장 미등재 트랙 D 후보가 노트 `Track-D-Review:` 줄(그 failure_class 또는 묶음 F-ID)에 없다
  (f) Closes 줄에 ID · slug 가 아닌 토큰(산문 · 괄호 주석 · 부분 표기)
  (g) 판정 재료가 규약 밖 — applied 값이 full · partial · 없음 밖(오타 · 따옴표 · 빈 값) · applied_ref_era 값이 pre-rewrite · 없음 밖 ·
      `F-*.md` 이름이 `F-NNN-slug` 밖
      (조용히 건너뛰면 그 엔트리가 기대 집합에서 사라진다 · ID 는 eject · hygiene 과 같은 문법(세 자리 이상 · F-1001) — 한쪽만 넓히면 검사만 통과하고 배출이 거부한다)
  (h) `--expect-ref <태그|SHA>` 를 주면 `--repo` 의 HEAD 가 그 커밋(태그는 가리키는 커밋으로 벗긴다)이어야 한다 — 아니면 다른 대조를
      하지 않고 위반 하나로 끝낸다. (c) 의 실재 · 조상은 저장소 상태라 출하할 저장소 밖에서 돌리면 위반을 가리거나 거짓 위반을 만든다(F-725).
      풀리지 않는 값(이 저장소에 없는 태그 · SHA · 빈 값)은 판정 불가(2)다. 옛 객체가 있는지는 저장소 정체성 판정에 쓰지 않는다 —
      옛 객체를 가진 정상 저장소가 있다(재작성 전 표시는 객체가 있으면 그대로 검사한다)
같은 ID 의 live 엔트리가 둘 이상이면 판정 불가(2) — slug 를 ID 로 접으면 하나만 닫아도 형제가 통과한다.
`## 반영` 머리만 있고 applied 가 없는 엔트리는 기대 집합에 넣지 않고 NOTE 로만 보인다.

exit 0 통과 · 1 위반 · 2 판정 불가(레지스트리 · 노트 · git · 원장 부재 — 사유 한 줄, ⛔ 통과로 읽지 않는다)
⛔ 레지스트리를 쓰지 않는다(잠금 파일도 만들지 않는다). 배출은 eject_findings.py 가 한다.
"""
from __future__ import annotations

import argparse
import importlib.util
import pathlib
import re
import subprocess
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import fz_readers  # noqa: E402 — 형제 모듈(frontmatter 값 판독의 한 곳)

OK, VIOLATION, UNRUN = 0, 1, 2
HERE = pathlib.Path(__file__).resolve().parent
SLUG = re.compile(r"^(F-\d{3,}[a-z]?)-[a-z0-9-]+$")
ID = re.compile(r"^F-\d{3,}[a-z]?$")
# 재작성 전 표시 — applied_ref 가 이력을 다시 쓰기 전의 커밋이라는 머리말 키 `applied_ref_era:`. 값은 PRE_REWRITE 하나다
# (모르는 값 · 빈 값은 (g) 위반 — 표시를 단 뜻이 조용히 사라지지 않게)
PRE_REWRITE = "pre-rewrite"
ERA_VALUES = (None, PRE_REWRITE)
HEX_REF = re.compile(r"^[0-9a-f]{7,40}$")
CLOSES = re.compile(r"^Closes:[^\S\n]*(.*)$", re.M)
TRACK_D = re.compile(r"^Track-D-Review:[^\S\n]*(.*)$", re.M)
REFLECT = re.compile(r"^## 반영", re.M)
GIT = "git"


def _load(name):
    spec = importlib.util.spec_from_file_location(f"_fz_{name}", HERE / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def read_entries(entries: pathlib.Path):
    """live 엔트리 → [{id, slug, applied, ref, era, reflect}]. 읽기 실패는 예외로 올린다(빈 목록으로 위장하지 않는다)."""
    rows = []
    for p in sorted(entries.iterdir()):
        m = SLUG.match(p.stem)
        if p.suffix != ".md" or not m:
            continue
        text = p.read_text(encoding="utf-8")
        fm = fz_readers.frontmatter(text) or {}   # 값 = 주석 · 감싼 따옴표를 걷은 전체(F-847 ④ ⑥)
        rows.append({"id": m.group(1), "slug": p.stem, "applied": fm.get("applied"),
                     "ref": fm.get("applied_ref") or None, "era": fm.get("applied_ref_era"),
                     "reflect": bool(REFLECT.search(text))})
    return rows


def odd_names(entries: pathlib.Path) -> list:
    """`F-*.md` 인데 `F-NNN-slug` 꼴이 아닌 파일 — read_entries 가 건너뛰는 것을 드러낸다."""
    return sorted(p.name for p in entries.glob("F-*.md") if not SLUG.match(p.stem))


def closes_tokens(note_text: str):
    """(정상 토큰, 거부 토큰). ⛔ eject 의 parse_closes 를 완화하지 않는다 — ID · slug 가 아니면 사유와 함께 거부한다."""
    good, bad = [], []
    for m in CLOSES.finditer(fz_readers.outside_fences(note_text)):   # F-606 — 울타리 안 예시는 선언이 아니다
        for t in re.split(r"[,\s]+", m.group(1).strip()):
            if t:
                (good if ID.match(t) or SLUG.match(t) else bad).append(t)
    return good, bad


def _git(repo: pathlib.Path, *args, stdin=None):
    return subprocess.run([GIT, "-C", str(repo), *args], capture_output=True, text=True, input=stdin)


def ref_problem(repo: pathlib.Path, ref):
    if not ref:
        return "applied_ref 가 없다"
    if ref == "pending":
        return "applied_ref 가 pending 이다 — 커밋 SHA 로 바꾼 뒤 릴리스한다"
    if not HEX_REF.match(ref):
        return f"applied_ref {ref!r} 는 7~40자 hex 가 아니다"
    if _git(repo, "cat-file", "-e", f"{ref}^{{commit}}").returncode != 0:
        return f"applied_ref {ref} 커밋이 없다"
    if _git(repo, "merge-base", "--is-ancestor", ref, "HEAD").returncode != 0:
        return f"applied_ref {ref} 가 HEAD 의 조상이 아니다"
    return None


def pre_rewrite_absent(repo: pathlib.Path, ref, era):
    """재작성 전 표시(`applied_ref_era: pre-rewrite`)가 있고 형식이 맞는 ref 의 객체가 이 저장소에 없는가 — 참일 때만 부른 쪽이
    ref_problem 의 실재 · 조상 검사를 건너뛴다. 반환: True(없다고 확인했다) · False(있다 · 표시 없음 · 형식 밖) · None(확인하지 못했다).

    ⛔ '없다' 는 git 이 그렇게 답했을 때만이다(`cat-file --batch-check` 의 `missing`). 조회 실패(객체 손상 · 권한 · git 오류)와 모호한
       짧은 SHA(`ambiguous`)는 None 이다 — 실패를 '없음' 으로 읽으면 표시 하나로 실재 · 조상 검사가 조용히 빠진다.

    ⛔ 객체가 있으면 거짓이다 — 표시가 실재하는 커밋의 조상 검사까지 끄지 않는다. 커밋으로 풀리는지(`^{commit}` — 짧은 SHA 가
       다른 객체와 겹쳐도 커밋으로 가린다)와 어떤 객체로든 있는지를 둘 다 보고, 둘 다 아닐 때만 참이다.
    ⛔ 형식이 틀린 ref(pending · 빈 값 · hex 아님)는 거짓이다 — 형식 검사는 표시와 무관하게 ref_problem 이 한다.
    """
    if era != PRE_REWRITE or not ref or not HEX_REF.match(ref):
        return False
    r = _git(repo, "cat-file", "--batch-check", stdin=f"{ref}^{{commit}}\n{ref}\n")
    answers = r.stdout.splitlines()
    if r.returncode != 0 or len(answers) != 2:
        return None
    if all(a.endswith(" missing") for a in answers):
        return True
    if any(a.endswith(" ambiguous") for a in answers):
        return None
    return False


def check(root: pathlib.Path, note: pathlib.Path, repo: pathlib.Path, ledger: pathlib.Path | None = None,
          expect_ref: str | None = None) -> int:
    entries = root / "entries"
    ledger = ledger or repo / "modules" / "promotion-ledger.md"
    for what, ok in (("레지스트리 entries/", entries.is_dir()), ("릴리스 노트", note.is_file()), ("원장", ledger.is_file())):
        if not ok:
            print(f"UNRUN: {what} 없음 — 판정 불가 ({entries if 'entries' in what else note if '노트' in what else ledger})")
            return UNRUN
    try:
        head = _git(repo, "rev-parse", "HEAD")
    except OSError as e:
        print(f"UNRUN: git 을 실행하지 못했다 — {type(e).__name__} (판정 불가)")
        return UNRUN
    if head.returncode != 0:
        print(f"UNRUN: {repo} 가 git 저장소가 아니다 — 판정 불가")
        return UNRUN
    if expect_ref is not None:   # ⛔ 넘긴 빈 값(`"$(…)"` 조회 실패)은 생략이 아니다 — 대조를 건너뛰면 아무 저장소에서나 통과한다
        ref = expect_ref.strip()   # 태그는 `^{commit}` 으로 벗긴다(주석 태그도 가리키는 커밋으로) · `-` 로 시작해도 옵션으로 읽지 않는다
        want = _git(repo, "rev-parse", "--verify", "--quiet", "--end-of-options", f"{ref}^{{commit}}") if ref else None
        if want is None or want.returncode != 0 or not want.stdout.strip():
            print(f"UNRUN: --expect-ref {expect_ref!r} 를 {repo} 에서 커밋으로 풀지 못했다 — 출하 대상(태그 · SHA)이 이 저장소에 없거나 "
                  "모호하다(판정 불가 · 출하할 저장소에서 다시 돈다)")
            return UNRUN
        h, w = head.stdout.strip(), want.stdout.strip()
        if h != w:
            print(f"  (h) --repo {repo} 의 HEAD {h[:12]} 가 --expect-ref {ref}({w[:12]}) 가 아니다 — applied_ref 실재 · 조상은 "
                  "저장소 상태라 출하할 저장소 · 커밋에서 다시 돈다(F-725)")
            print("VIOLATION: 1건 (출하 대상 불일치 — 이 저장소 상태 위의 다른 대조는 하지 않았다)")
            return VIOLATION
    try:
        rows = read_entries(entries)
        note_text, ledger_text = note.read_text(encoding="utf-8"), ledger.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as e:
        print(f"UNRUN: 읽기 실패 — {e} (판정 불가)")
        return UNRUN
    if not rows:
        print(f"UNRUN: entries 에 엔트리가 0건 — 측정 실패를 먼저 의심한다 ({entries})")
        return UNRUN
    seen = {}
    for r in rows:
        seen.setdefault(r["id"], []).append(r["slug"])
    dup = {i: s for i, s in seen.items() if len(s) > 1}
    if dup:
        print(f"UNRUN: 같은 ID 의 live 엔트리 {len(dup)}쌍 — slug 를 ID 로 접으면 형제가 숨는다(판정 불가): "
              + " · ".join(f"{i}={','.join(s)}" for i, s in sorted(dup.items())))
        return UNRUN
    by_id = {r["id"]: r for r in rows}
    try:
        unreg, why = _load("fz_telemetry_report").track_d_unregistered(str(entries), str(ledger))
        promoted = None if why else _load("check_findings_hygiene").promoted_evidence_ids(ledger_text)
    except Exception as e:          # noqa: BLE001 — 의존 검사기를 못 부르면 판정 불가다(exit 1 = 위반과 겹치지 않게)
        print(f"UNRUN: 의존 검사기를 불러오지 못했다 — {type(e).__name__}: {e}")
        return UNRUN
    if why:
        print(f"UNRUN: 트랙 D 후보를 재지 못했다 — {why}")
        return UNRUN

    viol, warn, note_lines = [], [], []
    good, bad = closes_tokens(note_text)
    viol += [f"(f) Closes 토큰 {t!r} — ID · slug 만 적는다(산문 · 괄호 주석 · 부분 표기는 노트 본문으로)" for t in bad]
    viol += [f"(g) {r['id']}: applied 값 {r['applied']!r} 를 모른다(full · partial · 없음) — 고친 뒤 대조한다 ({r['slug']})"
             for r in rows if r["applied"] is not None and r["applied"] not in fz_readers.APPLIED_VALUES]
    viol += [f"(g) {r['id']}: applied_ref_era 값 {r['era']!r} 를 모른다({PRE_REWRITE} · 없음) — 고친 뒤 대조한다 ({r['slug']})"
             for r in rows if r["era"] not in ERA_VALUES]
    viol += [f"(g) {n}: 엔트리 이름이 F-NNN-slug 꼴이 아니다 — 대조에서 빠진다" for n in odd_names(entries)]
    closed = {SLUG.match(t).group(1) if SLUG.match(t) else t for t in good}
    for r in rows:
        if r["applied"] == "full" and r["id"] not in closed:
            viol.append(f"(a) {r['id']}: applied: full 인데 Closes 에 없다 ({r['slug']})")
        if r["applied"] in fz_readers.APPLIED_VALUES:
            absent = pre_rewrite_absent(repo, r["ref"], r["era"])
            if absent is None:
                print(f"UNRUN: {r['id']}: applied_ref {r['ref']} 를 조회하지 못했다(git cat-file 실패 · 모호한 SHA) — 객체가 없다고 "
                      f"확인하지 못해 {PRE_REWRITE} 표시로 건너뛰지 않는다")
                return UNRUN
            if absent:
                note_lines.append(f"NOTE {r['id']}: applied_ref {r['ref']} 객체가 이 저장소에 없고 {PRE_REWRITE} 표시가 있다 — "
                                  "실재 · 조상 검사를 건너뛰었다(재작성 전 SHA 인지 오타인지는 가리지 못한다)")
            else:
                p = ref_problem(repo, r["ref"])
                if p:
                    viol.append(f"(c) {r['id']}: {p}")
        if r["reflect"] and r["applied"] is None:
            note_lines.append(f"NOTE {r['id']}: `## 반영` 절만 있고 applied 가 없다 — 기대 집합 밖")
    for i in sorted(closed):
        r = by_id.get(i)
        if r and r["applied"] == "partial":
            viol.append(f"(b) {i}: Closes 에 있는데 applied: partial — 남은 축을 새 엔트리로 쪼갠 뒤 full 만 닫는다")
        elif r and r["applied"] is None:
            warn.append(f"WARN {i}: Closes 에 있는데 applied 기록이 없다")
    for i in sorted(promoted):
        if i in by_id and by_id[i]["applied"] != "full":
            viol.append(f"(d) {i}: 원장 승격 완료 절의 관측인데 live · applied: full 아님")
    declared = set()
    for m in TRACK_D.finditer(fz_readers.outside_fences(note_text)):
        declared.update(t.strip("`") for t in re.split(r"[,\s]+", m.group(1)) if t)
    for c in unreg:
        if c["class"] not in declared and not any(mm["id"] in declared for mm in c["members"]):
            viol.append(f"(e) 트랙 D 후보 `{c['class']}`({' · '.join(mm['id'] for mm in c['members'])}) 원장 미등재 — "
                        "노트 `Track-D-Review:` 줄에 클래스나 묶음 ID 를 적는다")
    for line in warn + note_lines + viol:
        print(f"  {line}")
    if viol:
        print(f"VIOLATION: {len(viol)}건 (기대 applied: full {sum(r['applied'] == 'full' for r in rows)} · Closes {len(closed)})")
        return VIOLATION
    print(f"RELEASE_CLOSES_OK (applied: full {sum(r['applied'] == 'full' for r in rows)} · Closes {len(closed)} · 트랙 D 미등재 {len(unreg)} 선언)")
    return OK


def list_applied(root: pathlib.Path) -> int:
    entries = root / "entries"
    if not entries.is_dir():
        print(f"UNRUN: entries 디렉토리 없음 — {entries}")
        return UNRUN
    for r in read_entries(entries):
        if r["applied"] is not None:
            print(f"{r['id']} {r['applied'] or '-'} {r['ref'] or '-'} {r['slug']}")
    return OK


def self_test() -> int:
    import tempfile

    results = []

    def case(name, fn):
        try:
            fn()
            results.append((name, None))
        except AssertionError as e:
            results.append((name, str(e)))
        except Exception as e:      # 한 셀이 터져도 나머지가 돈다
            results.append((name, f"예외 {type(e).__name__}: {e}"))

    with tempfile.TemporaryDirectory() as td:
        base = pathlib.Path(td)
        repo = base / "repo"
        (repo / "modules").mkdir(parents=True)

        def git(*a):
            subprocess.run([GIT, "-C", str(repo), *a], check=True, capture_output=True,
                           env={"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t", "GIT_COMMITTER_NAME": "t",
                                "GIT_COMMITTER_EMAIL": "t@t", "PATH": "/usr/bin:/bin:/usr/local/bin:/opt/homebrew/bin"})

        git("init", "-q", "-b", "main")
        (repo / "a.txt").write_text("a")
        git("add", "."); git("commit", "-qm", "a")
        anc = _git(repo, "rev-parse", "HEAD").stdout.strip()
        git("checkout", "-qb", "side"); (repo / "b.txt").write_text("b"); git("add", "."); git("commit", "-qm", "b")
        side = _git(repo, "rev-parse", "HEAD").stdout.strip()
        git("checkout", "-q", "main")
        ledger = repo / "modules" / "promotion-ledger.md"
        LEDGER0 = "# 원장\n\n### D-1: x (트랙 D 관측 #1)\n\n- 관측 #1: **F-050**\n- ✅ **승격 완료 (2026-01-01)**: x\n"
        seq = [0]

        def reg(entries, note, ledger_text=LEDGER0):
            seq[0] += 1
            root = base / f"r{seq[0]}"
            (root / "entries").mkdir(parents=True)
            for fid, extra in entries:
                (root / "entries" / f"{fid}-x.md").write_text(f"---\nid: {fid}\nstatus: open\n{extra}---\n\n# {fid}\n", encoding="utf-8")
            n = base / f"n{seq[0]}.md"
            n.write_text(note, encoding="utf-8")
            ledger.write_text(ledger_text, encoding="utf-8")
            return root, n

        def run(root, n, expect_ref=None):
            import contextlib
            import io
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                rc = check(root, n, repo, ledger, expect_ref)
            return rc, buf.getvalue()

        full = f"applied: full\napplied_ref: {anc[:7]}\n"
        base_rows = [("F-050", full), ("F-051", "")]

        def expect(rc_want, needle, entries, note, ledger_text=LEDGER0):
            root, n = reg(entries, note, ledger_text)
            rc, out = run(root, n)
            assert rc == rc_want and needle in out, f"rc={rc} want={rc_want} · {needle!r} 없음\n{out}"

        case("applied-full-not-closed", lambda: expect(VIOLATION, "(a) F-050", base_rows, "# v\n\nCloses: F-051\n"))
        # F-1001 — 네 자리 번호도 같은 엔트리다: Closes 의 slug 꼴로 닫히고 · 빠지면 (a) 로 잡힌다
        four = [("F-050", full), ("F-1001", full)]
        case("f1001-four-digit-closed", lambda: expect(OK, "Closes 2", four, "# v\n\nCloses: F-050, F-1001-x\n"))
        case("f1001-four-digit-not-closed", lambda: expect(VIOLATION, "(a) F-1001", four, "# v\n\nCloses: F-050\n"))
        case("applied-quoted-commented-is-full", lambda: expect(VIOLATION, "(a) F-054",
                                                                base_rows + [("F-054", f'applied: "full"  # 메모\napplied_ref: {anc[:7]}\n')], "Closes: F-050\n"))
        case("partial-in-closes", lambda: expect(VIOLATION, "(b) F-052", base_rows + [("F-052", f"applied: partial\napplied_ref: {anc[:7]}\n")],
                                                 "Closes: F-050, F-052\n"))
        case("applied-ref-pending-at-release", lambda: expect(VIOLATION, "(c) F-053: applied_ref 가 pending",
                                                              base_rows + [("F-053", "applied: partial\napplied_ref: pending\n")], "Closes: F-050\n"))
        case("applied-ref-nonexistent", lambda: expect(VIOLATION, "커밋이 없다",
                                                       [("F-050", "applied: full\napplied_ref: deadbee\n")], "Closes: F-050\n"))
        case("applied-ref-not-ancestor", lambda: expect(VIOLATION, "HEAD 의 조상이 아니다",
                                                        [("F-050", f"applied: full\napplied_ref: {side[:9]}\n")], "Closes: F-050\n"))
        # 재작성 전 표시 — 없는 SHA 는 실행 때 만든다(이 저장소 커밋 앞 12자리의 비트를 뒤집는다)
        gone = format(int(anc[:12], 16) ^ 0xFFFFFFFFFFFF, "012x")
        era = f"applied_ref_era: {PRE_REWRITE}\n"

        def pre_rewrite_skipped():
            assert _git(repo, "cat-file", "-e", gone).returncode != 0, f"없어야 할 객체 {gone} 가 있다 — 시험 준비 실패"
            root, n = reg([("F-050", f"applied: full\napplied_ref: {gone}\n{era}")], "Closes: F-050\n")
            rc, out = run(root, n)
            ok = rc == OK and "RELEASE_CLOSES_OK" in out and "NOTE F-050" in out and "(c)" not in out
            assert ok, f"표시가 있고 객체가 없는 SHA 를 NOTE 와 함께 건너뛰지 않았다 rc={rc}\n{out}"
        case("pre-rewrite-ref-skipped", pre_rewrite_skipped)

        def inline_tick_closes():   # F-847 ③ — 인라인 ```코드``` 줄 뒤 Closes 도 선언이다(옛 판독은 울타리로 읽어 숨겼다)
            root, n = reg(base_rows, "# v\n\n```cfg``` 는 인라인 코드다 — 울타리가 아니다\n\nCloses: F-050\n")
            rc, out = run(root, n)
            assert rc == OK, f"rc={rc}\n{out}"
        case("closes-after-inline-backticks", inline_tick_closes)

        def f1223_same_verdict():   # 같은 엔트리의 applied 값을 위생 검사와 이 대조가 같게 판정한다 — 한쪽만 값을 더 받으면 여기서 갈린다
            import contextlib
            import io
            import check_findings_hygiene as hyg
            got = {}
            for v in ("none", "bogus", "", "partial", None):
                body = "" if v is None else f"applied: {v}\napplied_ref: {anc[:7]}\n"
                root, n = reg([("F-050", full), ("F-055", body)], "Closes: F-050\n")
                buf = io.StringIO()
                with contextlib.redirect_stdout(buf):
                    hyg.check(root, False)
                hits = re.findall(r"\[WARN\] applied 값 위반: (\d+)", buf.getvalue())
                assert len(hits) == 1, f"위생 검사 출력에 applied 값 줄이 없다\n{buf.getvalue()}"
                got[v] = (hits[0] != "0", "(g) F-055: applied 값" in run(root, n)[1])
            want = {"none": (True, True), "bogus": (True, True), "": (True, True), "partial": (False, False), None: (False, False)}
            assert got == want, f"(위생 위반, 출하 위반) {got} != {want}"
        case("f1223-applied-grammar-same-in-both", f1223_same_verdict)

        def pre_rewrite_lookup_error():
            # 조회 실패는 '없음' 이 아니다 — cat-file 만 128 로 죽는 git 대역으로 부른다(다른 하위 명령은 그대로 넘긴다)
            global GIT
            shim = base / "git-catfile-fails"
            shim.write_text('#!/bin/sh\nfor a in "$@"; do [ "$a" = cat-file ] && exit 128; done\nexec git "$@"\n', encoding="utf-8")
            shim.chmod(0o755)
            root, n = reg([("F-050", f"applied: full\napplied_ref: {gone}\n{era}")], "Closes: F-050\n")
            old, GIT = GIT, str(shim)
            try:
                rc, out = run(root, n)
            finally:
                GIT = old
            ok = rc == UNRUN and "조회하지 못했다" in out and "RELEASE_CLOSES_OK" not in out
            assert ok, f"조회 실패를 '객체 없음' 으로 읽었다 rc={rc}\n{out}"
        case("pre-rewrite-lookup-error-unrun", pre_rewrite_lookup_error)
        case("pre-rewrite-ref-present-still-checked", lambda: expect(
            VIOLATION, "HEAD 의 조상이 아니다", [("F-050", f"applied: full\napplied_ref: {side[:9]}\n{era}")], "Closes: F-050\n"))
        case("pre-rewrite-ref-format-still-checked", lambda: expect(
            VIOLATION, "hex 가 아니다", [("F-050", f"applied: full\napplied_ref: {gone}z\n{era}")], "Closes: F-050\n"))

        def era_unknown():
            for val, ref, also in (("pre_rewrite", gone, "커밋이 없다"), ("", anc[:7], None)):
                root, n = reg([("F-050", f"applied: full\napplied_ref: {ref}\napplied_ref_era: {val}\n")], "Closes: F-050\n")
                rc, out = run(root, n)
                assert rc == VIOLATION and f"(g) F-050: applied_ref_era 값 {val!r}" in out, f"모르는 표시 값 {val!r} 가 위반이 아니다 rc={rc}\n{out}"
                assert also is None or also in out, f"모르는 표시 값 {val!r} 가 실재 검사를 건너뛰게 했다\n{out}"
        case("pre-rewrite-era-unknown-value", era_unknown)
        case("promoted-evidence-live", lambda: expect(VIOLATION, "(d) F-050", [("F-050", ""), ("F-051", "")], "Closes: F-051\n"))
        TD = "date: 2026-10-0{d}\nfailure_class: td-x\n"
        td_rows = base_rows + [("F-060", TD.format(d=1)), ("F-061", TD.format(d=2))]
        case("track-d-undeclared", lambda: expect(VIOLATION, "(e) 트랙 D 후보 `td-x`", td_rows, "Closes: F-050\n"))
        case("track-d-unrelated-declaration-fails", lambda: expect(VIOLATION, "(e) 트랙 D 후보 `td-x`", td_rows,
                                                                    "Closes: F-050\nTrack-D-Review: other-class, F-099 — 무관\n"))
        case("track-d-declared-ok", lambda: expect(OK, "RELEASE_CLOSES_OK", td_rows, "Closes: F-050\nTrack-D-Review: td-x — 다음 판 판정\n"))

        def mid_version():
            root, n = reg(base_rows, "Closes: F-050\n")
            assert run(root, n)[0] == OK, "정상 노트가 통과하지 않았다"
            (root / "entries" / "F-070-x.md").write_text(f"---\nid: F-070\nstatus: open\n{full}---\n# F-070\n", encoding="utf-8")
            rc, out = run(root, n)
            assert rc == VIOLATION and "(a) F-070" in out, f"판 중간에 생긴 full 엔트리를 기대 집합에 넣지 않았다\n{out}"
        case("mid-version-entry-expected", mid_version)
        case("closes-prose-rejected", lambda: expect(VIOLATION, "(f) Closes 토큰 '(부분)'", base_rows, "Closes: F-050 (부분)\n"))

        def reflect_note():
            root, n = reg(base_rows, "Closes: F-050\n")
            p = root / "entries" / "F-051-x.md"
            p.write_text(p.read_text(encoding="utf-8") + "\n## 반영 (x)\n- 일부\n", encoding="utf-8")
            rc, out = run(root, n)
            assert rc == OK and "NOTE F-051" in out and "(a) F-051" not in out, f"반영 머리만 있는 엔트리 처리 rc={rc}\n{out}"
        case("reflect-heading-note-only", reflect_note)

        def unrun(kind):
            def fn():
                root, n = reg(base_rows, "Closes: F-050\n")
                if kind == "root":
                    root = base / "absent"
                elif kind == "note":
                    n = base / "absent.md"
                rc, out = run(root, n)
                assert rc == UNRUN and "UNRUN" in out and "RELEASE_CLOSES_OK" not in out, f"{kind} 부재인데 rc={rc}\n{out}"
            return fn
        case("registry-root-missing-unrun", unrun("root"))
        case("note-missing-unrun", unrun("note"))

        def git_missing():
            global GIT
            root, n = reg(base_rows, "Closes: F-050\n")
            old, GIT = GIT, str(base / "no-git")
            try:
                rc, out = run(root, n)
            finally:
                GIT = old
            assert rc == UNRUN and "git" in out, f"git 부재인데 rc={rc}\n{out}"
        case("git-missing-unrun", git_missing)

        def never_writes():
            root, n = reg(td_rows + [("F-052", "applied: partial\napplied_ref: pending\n")], "Closes: F-052 (x)\n")
            before = {str(p): p.read_bytes() for p in root.rglob("*") if p.is_file()}
            run(root, n)
            after = {str(p): p.read_bytes() for p in root.rglob("*") if p.is_file()}
            assert before == after, "검사기가 레지스트리를 바꿨다(잠금 파일 포함)"
        case("checker-never-writes-registry", never_writes)

        def expect_ref_cells():
            # F-725 — 옛 객체를 가진 정상 저장소(표시가 있어도 객체가 있어 그대로 검사 · 위반 없음)에서 출하 대상만 바꿔 잰다
            git("tag", "v9.9.9-light")
            git("tag", "-a", "v9.9.9", "-m", "release")
            rows = [("F-050", f"applied: full\napplied_ref: {anc[:9]}\n{era}"), ("F-051", "")]
            got = {}
            for name, ref in (("sha", anc), ("light-tag", "v9.9.9-light"), ("annotated-tag", "v9.9.9"), ("other-head", side),
                              ("absent", "refs/tags/zz-absent"), ("empty", ""), ("dash", "-x")):
                root, n = reg(rows, "Closes: F-050\n")
                got[name] = run(root, n, ref)
            rcs = {k: v[0] for k, v in got.items()}
            want = {"sha": OK, "light-tag": OK, "annotated-tag": OK, "other-head": VIOLATION, "absent": UNRUN, "empty": UNRUN, "dash": UNRUN}
            assert rcs == want, f"출하 대상 대조 rc {rcs} ≠ {want}"
            assert "RELEASE_CLOSES_OK" in got["annotated-tag"][1] and "(h)" in got["other-head"][1] \
                and not any("RELEASE_CLOSES_OK" in got[k][1] for k in ("other-head", "absent", "empty", "dash")), got
        case("expect-ref-ship-target", expect_ref_cells)

        def expect_ref_cli():
            root, n = reg(base_rows, "Closes: F-050\n")
            cli = lambda *x: subprocess.run([sys.executable, __file__, "--findings-root", str(root), "--note", str(n), "--repo", str(repo),  # noqa: E731
                                             "--ledger", str(ledger), *x], capture_output=True, text=True)
            a, b, c = cli("--expect-ref", anc), cli("--expect-ref", side), cli()
            got = (a.returncode, b.returncode, c.returncode)
            assert got == (OK, VIOLATION, OK) and "(h)" in b.stdout, f"CLI --expect-ref 배선 rc {got}\n{b.stdout}{b.stderr}"
        case("expect-ref-cli-wired", expect_ref_cli)
        case("clean-release-ok", lambda: expect(OK, "RELEASE_CLOSES_OK", base_rows, "# v\n\nCloses: F-050\n"))

    bad = [(n, e) for n, e in results if e]
    for n, e in results:
        print(f"{'PASS' if not e else 'FAIL'} {n}" + (f" — {e}" if e else ""))
    print(f"self-test {len(results) - len(bad)}/{len(results)} 통과")
    return OK if not bad else VIOLATION


def main() -> int:
    ap = argparse.ArgumentParser(description="릴리스 노트 Closes ↔ 레지스트리 applied 대조")
    ap.add_argument("--findings-root", type=pathlib.Path, help="레지스트리 루트 (entries/ 보유)")
    ap.add_argument("--note", type=pathlib.Path, help="릴리스 노트")
    ap.add_argument("--repo", type=pathlib.Path, default=HERE.parent, help="applied_ref 를 대조할 플러그인 저장소(기본: 이 트리)")
    ap.add_argument("--ledger", type=pathlib.Path, help="promotion-ledger.md (기본: --repo/modules)")
    ap.add_argument("--expect-ref", metavar="태그|SHA", help="출하 대상 — --repo 의 HEAD 가 이 커밋이어야 한다(아니면 (h) · 풀리지 않으면 2)")
    ap.add_argument("--list-applied", action="store_true", help="applied 가 있는 엔트리를 'F-NNN 값 ref slug' 로 낸다")
    ap.add_argument("--self-test", action="store_true")
    a = ap.parse_args()
    if a.self_test:
        return self_test()
    if not a.findings_root:
        ap.error("--findings-root 가 필요하다 (또는 --self-test)")
    if a.list_applied:
        return list_applied(a.findings_root)
    if not a.note:
        ap.error("--note 가 필요하다 (또는 --list-applied)")
    return check(a.findings_root, a.note, a.repo, a.ledger, a.expect_ref)


if __name__ == "__main__":
    sys.exit(main())
