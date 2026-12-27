#!/usr/bin/env python3
# lint:no-root-anchor — 플러그인 루트를 참조하지 않는다. 작업 폴더(--work-dir)와 합산 루트(--root)를 인자로만 받는다
"""adoption_record.py — 채택 기록: 자료가 부족한 검증 층의 처분 한 건을 작업 폴더 adoption.jsonl 의 한 행으로 쓰고 층마다 합친다.

층(--layer)과 그 층의 stage — 그 밖은 거부한다:
  independent-plan     stage plan     fz-plan 1b — GPT 독립 플랜 차이표의 결정 항목을 처분한 뒤
  structure-eye        stage review   fz-review 검증 3 — 구조 눈 지적의 처분. `stage_close.py review` 가 `## Lead 처분` 표의 S 행을 세어 부른다
  third-verification   stage review   쓰지 않는다 — 옛 작업 폴더의 행을 읽으려고 남긴 이름이다(그 자리는 structure-eye 가 맡는다)
  review-verify-gates  stage review   fz-review Phase 5.5 게이트 재검증 — 리뷰 단계 verify-gates 판정을 처분한 뒤
  호출 줄은 skills/fz-plan/SKILL.md Phase 1b 와 modules/feedback-verification.md § 채택 기록에 있다

행 = {"schema": 1, "stage", "layer", "raised", "adopted", "partial", "rejected", "source", "round"}
  raised = 그 층이 낸 지적 수 · adopted + partial + rejected = raised(아니면 거부) · stage = 위 표에서 층이 정한 값(--stage 를 빼면 그 값 · 주었는데 다르면 거부)
  source = 처분을 적은 산출물의 작업 폴더 상대 경로 — add 가 os.path.normpath 로 ./ · 겹 / 를 접어 쓴다(절대 경로 · .. · . 는 거부)
  round = --round(기본 1 — 같은 층을 다시 돈 회차 · next = 이 작업 폴더에서 그 층의 가장 큰 round + 1, 첫 기록은 1)
  key = (작업 폴더 · stage · layer · source · round) — summary 는 같은 key 의 마지막 행만 센다. 복원 · 재실행으로 같은 처분을 다시 쓰거나
  처분을 바꿔 다시 써도 두 번 세지 않고 뒤 처분이 남는다.
  ⛔ key 에 작업 폴더가 든다 — 다른 폴더에 같은 상대 source 로 쓴 처분은 따로 센다(한 건으로 접으면 두 작업의 반영률이 섞인다)
  ⛔ 건너뛴 검증(검증 불능 · GPT 미사용 · 독립 플랜 없음 · 미판정)은 처분이 아니다 — add 를 부르지 않는다. 지적 0 으로 돈 검증은 0 으로 쓴다

사용:
  python3 adoption_record.py add --work-dir <작업 폴더> --layer review-verify-gates [--stage review]
                                 --raised 3 --adopted 1 --partial 1 --rejected 1 --source gates/plan.md [--round 1|next]
  python3 adoption_record.py summary --root <폴더>   # 깊이 3 이하(<루트>/a/b/c/adoption.jsonl 까지)의 adoption.jsonl 합
  python3 adoption_record.py --self-test
summary stdout: 첫 줄 `adoption-summary: files=<n> records=<n> bad=<n> unreadable=<n>` · 이어 층마다
  `adoption: <layer> raised=<n> adopted=<n> partial=<n> rejected=<n> records=<n>`(records = key 로 접은 처분 수)
  bad = 세지 않은 손상 행(JSON 아님 · UTF-8 아님 · 칸 · 값 · 합 불일치 · 모르는 schema) · unreadable = 읽지 못한 하위 폴더 수
  ⛔ 층 합 줄은 전부 읽었을 때만 낸다 — unreadable > 0 이면 첫 줄만 내고 exit 2(부분 합을 전체 합으로 읽지 않게)
exit: add — 0 기록 · 1 REJECT(층 · stage · source · 값 · 합이 계약 밖 — 쓰지 않는다) · 2 UNRUN(작업 폴더 없음 · 쓰기 실패)
      summary — 0 합계 · 2 UNRUN(파일 0 · 유효 행 0 · 읽지 못한 폴더 · 루트 · 파일을 읽지 못함 — ⛔ 합 0 을 통과로 읽지 않는다)
쓰기: 파일 flock 아래에서 끝 줄을 보고 O_APPEND write 1회 + fsync — run_metrics.append_row 와 같은 꼴(짧게 쓰이면 UNRUN)
Python 3.9 stdlib 전용.
"""
from __future__ import annotations

import argparse
import contextlib
import fcntl
import io
import json
import os
import re
import subprocess
import sys
import tempfile

OK, REJECT, UNRUN = 0, 1, 2
SCHEMA = 1
LAYERS = {"independent-plan": "plan", "structure-eye": "review", "third-verification": "review", "review-verify-gates": "review"}   # 층 → 그 층의 stage(다르면 거부)
COUNTS = ("raised", "adopted", "partial", "rejected")
FILE_NAME = "adoption.jsonl"
MAX_DEPTH = 3   # summary 가 내려가는 깊이 — 루트 바로 아래 파일이 0 · <루트>/a/b/c/ 아래 파일이 3


class Reject(Exception):
    """행이 계약 밖이다(층 · stage · source · 값 · 합) — 쓰지 않는다 · exit 1."""


class Unrun(Exception):
    """기록 · 합산을 하지 못했다(작업 폴더 · 루트 · 파일 0 · 유효 행 0 · 읽지 못한 폴더 · 쓰기 실패) — exit 2."""


def _int(v) -> bool:
    return isinstance(v, int) and not isinstance(v, bool)


def row_problem(row) -> str | None:
    """행 하나의 결함(없으면 None) — add 는 쓰기 전에, summary 는 손상 행을 가를 때 같은 함수를 쓴다."""
    if not isinstance(row, dict):
        return "JSON 객체가 아니다"
    if not (_int(row.get("schema")) and row["schema"] == SCHEMA):
        return f"schema {row.get('schema')!r} — {SCHEMA} 만 읽는다"
    layer = row.get("layer")
    if not isinstance(layer, str) or layer not in LAYERS:   # 문자열 먼저 — JSON 목록 · 객체는 dict 키 조회에서 TypeError 를 낸다
        return f"layer {layer!r} — {' · '.join(LAYERS)} 밖이다"
    if row.get("stage") != LAYERS[layer]:
        return f"stage {row.get('stage')!r} — layer {layer} 의 stage 는 {LAYERS[layer]} 다"
    src = row.get("source")
    if not isinstance(src, str) or not src.strip():
        return "source 가 비었다"
    if os.path.isabs(src) or src != os.path.normpath(src) or src == "." or src.split("/")[0] == "..":
        return f"source {src!r} — 작업 폴더 안의 정규 상대 경로여야 한다(절대 · .. · . · ./ · 겹 / 아님)"
    if not (_int(row.get("round")) and row["round"] >= 1):
        return f"round {row.get('round')!r} — 1 이상 정수여야 한다"
    neg = [k for k in COUNTS if not (_int(row.get(k)) and row[k] >= 0)]
    if neg:
        return f"{' · '.join(neg)} — 0 이상 정수여야 한다"
    got = row["adopted"] + row["partial"] + row["rejected"]
    if got != row["raised"]:
        return f"adopted + partial + rejected = {got} ≠ raised {row['raised']}"
    return None


def add(a) -> int:
    source = os.path.normpath(a.source) if a.source.strip() else a.source   # ./x · x//y · x/ 를 한 꼴로 — 같은 처분이 다른 key 가 되지 않는다
    nxt = a.round == "next"
    if not nxt and not re.fullmatch(r"-?[0-9]+", a.round):
        raise Reject(f"--round {a.round!r} — 정수나 next 다")
    row = {"schema": SCHEMA, "stage": LAYERS.get(a.layer) if a.stage is None else a.stage, "layer": a.layer, "raised": a.raised, "adopted": a.adopted,
           "partial": a.partial, "rejected": a.rejected, "source": source, "round": 1 if nxt else int(a.round)}
    why = row_problem(row)
    if why:
        raise Reject(f"행을 쓰지 않았다 — {why}")
    if not os.path.isdir(a.work_dir):
        raise Unrun(f"작업 폴더가 없다 — {a.work_dir}")
    path = os.path.join(a.work_dir, FILE_NAME)
    try:
        fd = os.open(path, os.O_RDWR | os.O_APPEND | os.O_CREAT, 0o644)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX)   # 끝 줄 확인과 쓰기 사이에 다른 add 가 끼지 않는다 — 닫으면 풀린다
            size = os.fstat(fd).st_size
            if nxt:   # 같은 flock 아래에서 회차를 센다 — Lead 가 파일을 읽어 더하지 않는다 · 깨진 줄은 건너뛴다
                rounds = []
                for chunk in os.pread(fd, size, 0).split(b"\n"):   # summary 와 같은 줄 경계 — splitlines 는 값 안의 U+2028 도 자른다
                    try:
                        old = json.loads(chunk.decode("utf-8"))
                    except ValueError:   # 빈 줄 · JSON 아님 · UTF-8 아님
                        continue
                    if row_problem(old) is None and old["layer"] == row["layer"]:
                        rounds.append(old["round"])
                row["round"] = max(rounds, default=0) + 1
            data = (json.dumps(row, ensure_ascii=False) + "\n").encode("utf-8")
            if size and os.pread(fd, 1, size - 1) != b"\n":
                data = b"\n" + data   # 줄바꿈 없이 끊긴 끝 행에 붙이지 않는다 — 그 행만 summary 의 bad 로 남는다
            written = os.write(fd, data)   # O_APPEND write 1회 — 파일 끝에 붙인다
            if written != len(data):
                raise OSError(f"short write {written}/{len(data)}")
            os.fsync(fd)
        finally:
            os.close(fd)
    except OSError as e:
        raise Unrun(f"{path} 에 쓰지 못했다 — {e}") from e
    print(f"adoption-add: {row['layer']} raised={row['raised']} adopted={row['adopted']} partial={row['partial']} "
          f"rejected={row['rejected']} round={row['round']} → {path}")
    return OK


def find_files(root: str):
    """깊이 MAX_DEPTH 이하의 adoption.jsonl → (경로 목록, 읽지 못한 하위 폴더 수). 순회는 os.scandir — 루트를 못 읽으면 Unrun."""
    if not os.path.isdir(root):
        raise Unrun(f"루트가 폴더가 아니다 — {root}")
    found, unreadable, stack = [], 0, [(root, 0)]
    while stack:
        d, depth = stack.pop()
        try:
            with os.scandir(d) as it:
                entries = list(it)
        except OSError as e:
            if depth == 0:
                raise Unrun(f"루트를 읽지 못했다 — {e}") from e
            unreadable += 1
            continue
        for ent in entries:
            if ent.name == FILE_NAME and ent.is_file():
                found.append(ent.path)
            elif depth < MAX_DEPTH and ent.is_dir(follow_symlinks=False):
                stack.append((ent.path, depth + 1))
    return sorted(found), unreadable


def summarize(root: str):
    """→ (파일 수, 손상 행 수, 읽지 못한 폴더 수, {층: 합}, {층: 처분 수}). key 마다 마지막 행만 남긴다."""
    files, unreadable = find_files(root)
    last, bad = {}, 0
    for path in files:
        try:
            with open(path, "rb") as f:
                raw = f.read()
        except OSError as e:
            raise Unrun(f"{path} 를 읽지 못했다 — {e}") from e
        folder = os.path.dirname(os.path.abspath(path))
        for chunk in raw.split(b"\n"):   # 줄 경계는 \n 하나 — str.splitlines 는 값 안의 U+2028 도 줄로 자른다
            if not chunk.strip():
                continue
            try:
                row = json.loads(chunk.decode("utf-8"))
            except ValueError:   # JSON 아님 · UTF-8 아님(UnicodeDecodeError 도 ValueError 다)
                bad += 1
                continue
            if row_problem(row):
                bad += 1
                continue
            last[(folder, row["stage"], row["layer"], row["source"], row["round"])] = row   # 같은 key 는 뒤 행이 앞 행을 덮는다
    totals = {layer: dict.fromkeys(COUNTS, 0) for layer in LAYERS}
    records = dict.fromkeys(LAYERS, 0)
    for row in last.values():
        records[row["layer"]] += 1
        for k in COUNTS:
            totals[row["layer"]][k] += row[k]
    return len(files), bad, unreadable, totals, records


def summary(a) -> int:
    nfiles, bad, unreadable, totals, records = summarize(a.root)
    if not nfiles:
        raise Unrun(f"{FILE_NAME} 0개 — {a.root} 아래 깊이 {MAX_DEPTH} 까지" + (f" · 읽지 못한 폴더 {unreadable}개" if unreadable else ""))
    n = sum(records.values())
    print(f"adoption-summary: files={nfiles} records={n} bad={bad} unreadable={unreadable}")
    if unreadable:
        raise Unrun(f"읽지 못한 폴더 {unreadable}개 — 그 아래 기록을 세지 못해 부분 합이다(층 합 줄을 내지 않는다)")
    if not n:
        raise Unrun(f"유효 행 0 — 손상 행 {bad}개뿐이다")
    for layer in LAYERS:
        t = totals[layer]
        print(f"adoption: {layer} raised={t['raised']} adopted={t['adopted']} partial={t['partial']} rejected={t['rejected']} "
              f"records={records[layer]}")
    return OK


def self_test() -> int:
    cases = []

    # 기대값 출처: 손 판정 — 셀마다 합성 행을 넣고 이 파일 docstring 과 modules/feedback-verification.md § 채택 기록의 계약대로 손으로 센 값이다
    #   (구현 출력을 굳히지 않았다)
    def case(name, ok, got=""):
        cases.append(bool(ok))
        print(f"{'PASS' if ok else 'FAIL'}  {name}" + ("" if ok else f" — {got}"))

    errs = []   # 호출마다 stderr — UNRUN 셀이 사유를 assert 한다(같은 exit 2 의 사유가 여럿 · guides/skill-testing.md § 테스트가 자기 이름의 축을 보는가 2항)

    def run(*argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                rc = main(list(argv))
            except SystemExit as e:   # argparse 거부
                rc = e.code
        errs.append(err.getvalue())
        return rc, out.getvalue()

    def put(wd, layer="third-verification", n=(3, 1, 1, 1), source="review/self-review.md", stage=None, rnd=None):
        argv = ["add", "--work-dir", wd, "--stage", LAYERS.get(layer, "review") if stage is None else stage, "--layer", layer,
                "--source", source]
        argv += [x for k, v in zip(COUNTS, n) for x in (f"--{k}", str(v))]
        return run(*(argv + (["--round", str(rnd)] if rnd is not None else [])))[0]

    def layer_line(out, layer):
        return next((ln for ln in out.splitlines() if ln.startswith(f"adoption: {layer} ")), "")

    def last_row(wd):
        with open(os.path.join(wd, FILE_NAME), encoding="utf-8") as f:
            return json.loads(f.read().rstrip("\n").split("\n")[-1])

    tv = "adoption: third-verification raised=3 adopted=2 partial=0 rejected=1 records=1"
    with tempfile.TemporaryDirectory() as t:
        w1, w2 = os.path.join(t, "w1"), os.path.join(t, "w2")
        os.makedirs(w1)
        os.makedirs(w2)
        first = put(w1)
        row = last_row(w1)
        case("row-fields — 행 칸은 schema · stage · layer · raised · adopted · partial · rejected · source · round(기본 1)",
             first == OK and list(row) == ["schema", "stage", "layer", "raised", "adopted", "partial", "rejected", "source", "round"]
             and row["schema"] == SCHEMA and row["round"] == 1, (first, row))
        changed = put(w1, n=(3, 2, 0, 1))
        rc, out = run("summary", "--root", t)
        case("same-key-changed-disposition — 같은 key 에 처분을 바꿔 다시 쓰면 마지막 행만 센다(합 두 배 아님 · 뒤 처분이 남는다)",
             (changed, rc) == (OK, OK) and layer_line(out, "third-verification") == tv, (changed, rc, out))
        again = put(w1, n=(3, 2, 0, 1))
        rc, out = run("summary", "--root", t)
        case("same-row-twice — 같은 행을 두 번 add 해도(복원 · 재실행) 합이 그대로다",
             (again, rc) == (OK, OK) and layer_line(out, "third-verification") == tv, out)
        loose = put(w1, n=(3, 2, 0, 1), source="./review//self-review.md")
        rc, out = run("summary", "--root", t)
        case("normalized-source — ./ · 겹 / 를 붙인 같은 source 는 같은 key 로 접는다(합 그대로 · 쓴 행의 source 는 정규형)",
             (loose, rc) == (OK, OK) and layer_line(out, "third-verification") == tv and last_row(w1)["source"] == "review/self-review.md",
             (loose, out, last_row(w1)))
        put(w2, n=(3, 2, 0, 1))
        rc, out = run("summary", "--root", t)
        case("other-work-dir — 다른 작업 폴더에 같은 상대 source 로 쓴 처분은 따로 센다(raised=6)",
             rc == OK and layer_line(out, "third-verification") == "adoption: third-verification raised=6 adopted=4 partial=0 rejected=2 records=2",
             out)
        put(w2, n=(2, 2, 0, 0), rnd=2)
        rc, out = run("summary", "--root", t)
        case("other-round — 같은 폴더 · 같은 source 라도 round 가 다르면 따로 센다",
             rc == OK and layer_line(out, "third-verification") == "adoption: third-verification raised=8 adopted=6 partial=0 rejected=2 records=3",
             out)
        with open(os.path.join(w2, FILE_NAME), "ab") as f:
            f.write(b"{not json}\n")
        rc, out = run("summary", "--root", t)
        case("bad-row — 손상 행은 세지 않고 bad=1 로 보인다",
             rc == OK and out.startswith("adoption-summary: files=2 records=3 bad=1 unreadable=0\n")
             and "raised=8 " in layer_line(out, "third-verification"), out)
        with open(os.path.join(w1, FILE_NAME), "ab") as f:
            f.write(b'{"schema": 1, "stage": "rev')   # 줄바꿈 없이 끊긴 끝 행
        torn = put(w1, layer="review-verify-gates", n=(1, 1, 0, 0), source="gates/plan.md")
        rc, out = run("summary", "--root", t)
        case("torn-tail — 줄바꿈 없이 끊긴 끝 행 뒤의 add 는 새 줄에 쓴다(새 행은 센다 · 끊긴 행만 bad)",
             (torn, rc) == (OK, OK) and out.startswith("adoption-summary: files=2 records=4 bad=2 unreadable=0\n")
             and layer_line(out, "review-verify-gates") == "adoption: review-verify-gates raised=1 adopted=1 partial=0 rejected=0 records=1",
             out)
        log = os.path.join(w1, FILE_NAME)
        with open(log, "rb") as f:
            before = f.read()
        refused = [put(w1, layer="no-such-layer"), put(w1, n=(3, 1, 1, 0)), put(w1, n=(1, 2, -1, 0)), put(w1, stage="plan"),
                   put(w1, stage="Review"), put(w1, rnd=0), put(w1, source="../review/self-review.md"),
                   put(w1, source=os.path.join(t, "abs.md")), put(w1, source=".")]
        missing = put(os.path.join(t, "absent"))
        with open(log, "rb") as f:
            after = f.read()
        case("add-rejects — 세 층 밖 layer · 합 불일치 · 음수 · 층과 다른 stage(대소문자 포함) · round 0 · 작업 폴더 밖 source(.. · 절대 · .)는 "
             "exit 1 · 없는 작업 폴더는 exit 2 · 어느 쪽도 쓰지 않는다",
             refused == [REJECT] * 9 and missing == UNRUN and before == after and not os.path.exists(os.path.join(t, "absent")),
             (refused, missing))

        def bare(wd, rnd):   # --stage 없이 · --round 문자열 그대로
            argv = ["add", "--work-dir", wd, "--layer", "third-verification", "--source", "review/self-review.md", "--round", rnd]
            return run(*(argv + [x for k, v in zip(COUNTS, (1, 1, 0, 0)) for x in (f"--{k}", str(v))]))[0]
        w3 = os.path.join(t, "w3")
        os.makedirs(w3)
        put(w3, layer="independent-plan", source="plan/gpt.json", rnd=4)   # 다른 층의 큰 회차는 세지 않는다
        got = []
        for _ in range(2):
            got.append((bare(w3, "next"), last_row(w3)["stage"], last_row(w3)["round"]))
        bad_round = bare(w3, "two")
        put(w3, source="review/u\u2028v.md", rnd=7)   # GPT validate ISSUE-010 — 값 안의 U+2028 은 줄 경계가 아니다
        got.append((bare(w3, "next"), last_row(w3)["stage"], last_row(w3)["round"]))
        empty_stage = put(w3, stage="")   # ISSUE-011 — 준 빈 stage 는 생략이 아니다
        case("stage-derived-round-next — --stage 를 빼면 층이 정한 stage · --round next 는 이 폴더에서 그 층의 가장 큰 round + 1"
             "(다른 층은 보지 않는다 · source 에 U+2028 이 든 행도 센다) · 정수도 next 도 아니면 exit 1 · 빈 --stage 는 exit 1",
             got == [(OK, "review", 1), (OK, "review", 2), (OK, "review", 8)] and bad_round == REJECT and empty_stage == REJECT,
             (got, bad_round, empty_stage))
    with tempfile.TemporaryDirectory() as t:
        d3 = os.path.join(t, "a", "b", "c")
        d4 = os.path.join(d3, "d")
        os.makedirs(d4)
        src = "plan/gpt-independent/gpt-r1.json"
        put(d3, layer="independent-plan", n=(2, 1, 1, 0), source=src)
        put(d4, layer="independent-plan", n=(5, 5, 0, 0), source=src)
        rc, out = run("summary", "--root", t)
        case("depth-3 — <루트>/a/b/c 의 기록은 세고 한 층 아래(깊이 4)는 세지 않는다",
             rc == OK and layer_line(out, "independent-plan") == "adoption: independent-plan raised=2 adopted=1 partial=1 rejected=0 records=1",
             out)
    with tempfile.TemporaryDirectory() as t:
        zero = put(t, layer="review-verify-gates", n=(0, 0, 0, 0), source="gates/plan.md")
        rc, out = run("summary", "--root", t)
        case("zero-raised-measured — 지적 0 으로 돈 처분은 records=1 · raised=0 으로 센다(건너뜀은 행이 없다 · 루트 바로 아래 파일도 센다)",
             (zero, rc) == (OK, OK)
             and layer_line(out, "review-verify-gates") == "adoption: review-verify-gates raised=0 adopted=0 partial=0 rejected=0 records=1"
             and layer_line(out, "third-verification").endswith(" records=0"), out)
    with tempfile.TemporaryDirectory() as t:
        w, locked = os.path.join(t, "w"), os.path.join(t, "locked")
        os.makedirs(w)
        os.makedirs(locked)
        put(w)
        if os.geteuid() == 0:   # root 는 잠긴 폴더도 읽는다 — 이 경우를 만들 수 없다
            print("SKIP  unreadable — root 는 잠긴 폴더도 읽어 이 경우를 만들 수 없다")
        else:
            os.chmod(locked, 0)
            try:
                rc, out = run("summary", "--root", t)
            finally:
                os.chmod(locked, 0o755)
            case("unreadable — 읽지 못한 하위 폴더가 있으면 첫 줄에 unreadable=1 · 층 합 줄 없이 exit 2(부분 합을 전체 합으로 내지 않는다)",
                 rc == UNRUN and out == "adoption-summary: files=1 records=1 bad=0 unreadable=1\n", (rc, out))
    with tempfile.TemporaryDirectory() as t:
        empty = os.path.join(t, "empty")
        os.makedirs(empty)
        rc_empty, out_empty = run("summary", "--root", empty)
        e_empty = errs[-1]
        os.makedirs(os.path.join(t, "w"))
        with open(os.path.join(t, "w", FILE_NAME), "w", encoding="utf-8") as f:
            f.write("not json\n" + json.dumps({"schema": 2, "stage": "review", "layer": "third-verification", "raised": 0, "adopted": 0,
                                               "partial": 0, "rejected": 0, "source": "x", "round": 1}) + "\n")
        rc_bad, out_bad = run("summary", "--root", os.path.join(t, "w"))
        e_bad = errs[-1]
        rc_absent, _ = run("summary", "--root", os.path.join(t, "absent"))
        e_absent = errs[-1]
        cli = subprocess.run([sys.executable, os.path.abspath(__file__), "summary", "--root", empty], capture_output=True, text=True)
        case("unrun — 파일 0 · 유효 행 0(bad 만) · 없는 루트는 exit 2 · 층 합 줄을 내지 않는다(진입점 exit 도 2)",
             (rc_empty, rc_bad, rc_absent, cli.returncode) == (UNRUN,) * 4 and out_empty == ""
             and out_bad == "adoption-summary: files=1 records=0 bad=2 unreadable=0\n"
             and f"{FILE_NAME} 0개" in e_empty and "유효 행 0" in e_bad and "루트가 폴더가 아니다" in e_absent and cli.stderr.startswith("UNRUN:"),
             (rc_empty, rc_bad, rc_absent, cli.returncode, out_empty, out_bad, e_empty, e_bad, e_absent))
    print(f"self-test {sum(cases)}/{len(cases)} passed")
    return OK if all(cases) else 1


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    ap.add_argument("--self-test", action="store_true")
    sub = ap.add_subparsers(dest="cmd")
    p = sub.add_parser("add", help="처분 한 건을 작업 폴더 adoption.jsonl 에 한 행으로 쓴다")
    p.add_argument("--work-dir", required=True)
    p.add_argument("--stage", help="생략하면 층이 정한 값(주면 대조) — " + " · ".join(f"{k}={v}" for k, v in LAYERS.items()))
    p.add_argument("--layer", required=True, help=" · ".join(LAYERS))
    for k in COUNTS:
        p.add_argument(f"--{k}", type=int, required=True)
    p.add_argument("--source", required=True, help="처분을 적은 산출물의 작업 폴더 상대 경로")
    p.add_argument("--round", default="1", help="회차 정수 · next = 이 작업 폴더에서 그 층의 가장 큰 round + 1(첫 기록은 1)")
    s = sub.add_parser("summary", help=f"깊이 {MAX_DEPTH} 이하의 adoption.jsonl 을 층마다 합친다")
    s.add_argument("--root", required=True)
    a = ap.parse_args(argv)
    if a.self_test:
        return self_test()
    if a.cmd is None:
        ap.print_usage(sys.stderr)
        return UNRUN
    try:
        return add(a) if a.cmd == "add" else summary(a)
    except Reject as e:
        print(f"REJECT: {e} (⛔ 기록하지 않았다)", file=sys.stderr)
        return REJECT
    except Unrun as e:
        print(f"UNRUN: {e} (⛔ 통과 아님)", file=sys.stderr)
        return UNRUN


if __name__ == "__main__":
    sys.exit(main())
