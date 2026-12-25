#!/usr/bin/env python3
"""릴리즈 노트의 `Closes:` 를 읽어 fz-findings 엔트리를 배출한다.

릴리즈가 finding 을 닫아도 레지스트리로 돌아오는 길이 없었다 — `docs/releases/` 네 문서에
`F-` 번호 인용이 0건이었고, 그것이 배출률 5.8%(15/258)의 직접 원인이다.

배출 = `entries/{slug}.md` → `.archive/{slug}.md` 이동 + `APPLIED.md` 1행 추가 + `INDEX.md` 대기열 행 제거.
⛔ 삭제하지 않는다. 이동과 기록만 하며, 무엇을 닫았는지는 릴리즈 저자가 `Closes:` 로 적는다.
⛔ 셋은 한 번에 원자적으로 바뀌지 않는다 — 이동·대장은 manifest 선기록으로, INDEX 행은 실행 끝의
   재계산(`index_sync`)으로 같은 노트 재실행(또는 `--prune-index`)이 맞춘다. 남은 어긋남은 `--audit` 이 보여 준다.

exit 0  배출 성공 (또는 --audit 대조 일치 · 위생 검사 기본 모드 통과)
exit 1  거부 — 모호한 ID · 없는 엔트리 · 대장 불일치 · INDEX 정리 실패(읽은 뒤 바뀜 · 쓰기 실패 · 교체 뒤 대조 불일치) · --audit 의 위생 위반
exit 2  UNRUN — 레지스트리·릴리즈 노트 부재 · 레지스트리 잠금 대기 상한 초과 등 판정 불가. ⛔ 통과로 읽지 않는다
"""
# lint:no-root-anchor — 대상 레지스트리를 --root 인자로 받는 외부 검사기다
from __future__ import annotations

import argparse
import collections
import contextlib
import fcntl
import functools
import hashlib
import json
import math
import os
import pathlib
import re
import shlex
import shutil
import subprocess
import sys
import time

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import fz_readers  # noqa: E402 — 형제 모듈(frontmatter · 울타리 판독의 한 곳)

OK, REJECT, UNRUN = 0, 1, 2
# ⛔ `\s*` 는 개행을 먹는다 — `Closes:` 다음 줄의 제목이 토큰으로 읽혔다(exit 1).
#    수평 공백만 허용해 **빈 선언**이 빈 선언으로 남게 한다 [외부: fz-gpt review #8].
CLOSES = re.compile(r"^Closes:[^\S\n]*(.*)$", re.M)
ID = re.compile(r"^F-\d{3,}[a-z]?$")
SLUG = re.compile(r"^(F-\d{3,}[a-z]?)-[a-z0-9-]+$")


def log(*a):
    print(*a, file=sys.stderr)


def _load(name: str):
    """같은 scripts/ 의 판정 모듈 — 판독 · 판정은 그 모듈 한 곳에 둔다(F-606 · F-741)."""
    import importlib.util
    spec = importlib.util.spec_from_file_location(f"fz_{name}", pathlib.Path(__file__).resolve().parent / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def parse_closes(note: pathlib.Path):
    """릴리즈 노트에서 Closes: 토큰을 뽑는다. 여러 줄·쉼표 구분 허용 · 코드 울타리 안 줄은 선언이 아니다(F-606)."""
    if not note.is_file():
        return None, f"릴리즈 노트 없음: {note}"
    toks = []
    for m in CLOSES.finditer(fz_readers.outside_fences(note.read_text(encoding="utf-8"))):   # F-606 — 울타리 안 예시 Closes 는 배출 선언이 아니다
        for t in re.split(r"[,\s]+", m.group(1).strip()):
            if t:
                toks.append(t)
    return toks, None


def index_entries(entries: pathlib.Path):
    """slug -> path, id -> [slug...] 두 색인. id 가 여럿이면 모호하다."""
    by_slug, by_id = {}, {}
    for p in sorted(q for q in entries.iterdir() if q.suffix == ".md"):   # ⛔ glob 금지 — 권한 오류를 빈 목록으로 돌려준다(F-271)
        stem = p.stem
        m = SLUG.match(stem)
        if not m:
            continue
        by_slug[stem] = p
        by_id.setdefault(m.group(1), []).append(stem)
    return by_slug, by_id


# resolve 실패 종류 — ⛔ AMBIGUOUS 는 "이미 배출됨" 으로 skip 할 수 없다.
# 모호한 ID 는 어느 파일을 가리키는지 모르므로 대장에 같은 번호가 있어도 안전하지 않다.
NOT_FOUND, AMBIGUOUS, MALFORMED = "not_found", "ambiguous", "malformed"


def resolve(tok, by_slug, by_id):
    """토큰 하나를 slug 로 확정한다. 반환 (slug, kind, message)."""
    if tok in by_slug:
        return tok, None, None
    # ⛔ slug 형식인데 entries 에 없다 = 이미 배출됐을 수 있다(NOT_FOUND).
    # 이 분기가 없으면 full slug 로 적은 Closes: 가 재실행에서 MALFORMED 로 떨어져 거부된다.
    if SLUG.match(tok):
        return None, NOT_FOUND, f"{tok}: 엔트리 없음 (이미 배출됐거나 오타)"
    if ID.match(tok):
        cands = by_id.get(tok, [])
        if len(cands) == 1:
            return cands[0], None, None
        if not cands:
            return None, NOT_FOUND, f"{tok}: 엔트리 없음 (이미 배출됐거나 오타)"
        return None, AMBIGUOUS, f"{tok}: ID 가 {len(cands)}개 파일에 걸려 모호하다 — full slug 로 적어라: {', '.join(cands)}"
    return None, MALFORMED, f"{tok}: slug 도 ID 도 아니다"


# 대장 표 행: `| <무엇> | F-xxx | ...` 또는 `| F-xxx | ...` — ⛔ 산문 속 언급은 제외한다.
# APPLIED.md 본문에는 "F-032 이 지적한 홀" 같은 설명 문장이 있고, 그것을 배출 기록으로
# 읽으면 아직 큐에 있는 엔트리가 "이미 배출됨" 으로 조용히 skip 된다 (실측 오탐 1건).
ROW_ID = re.compile(r"^\|[^|\n]*\|\s*\*{0,2}(F-\d{3,}[a-z]?)\*{0,2}[^|\n]*\|", re.M)
ROW_ID_FIRST = re.compile(r"^\|\s*\*{0,2}(F-\d{3,}[a-z]?)\*{0,2}[^|\n]*\|", re.M)


ROW_SLUG = re.compile(r"^\|[^|\n]*\|\s*\*{0,2}(F-\d{3,}[a-z]?-[a-z0-9-]+)\*{0,2}[^|\n]*\|", re.M)
ROW_SLUG_FIRST = re.compile(r"^\|\s*\*{0,2}(F-\d{3,}[a-z]?-[a-z0-9-]+)\*{0,2}[^|\n]*\|", re.M)


def applied_records(applied: pathlib.Path):
    """APPLIED.md 대장의 **표 행**에서 (full slug 집합, **번호만 적힌** 행의 번호 집합) 을 읽는다.

    ⛔ 번호 집합은 slug 행에서 파생시키지 않는다 — `F-032-one` 행의 번호 `F-032` 를 번호 집합에
    넣으면 그것이 **레거시 번호 행처럼 보여서** `F-032-two` 까지 배출된 것으로 읽힌다
    (2차 검증에서 audit 이 실제로 통과시켰다). 행 단위로 갈라야 한다(규약 8).

    산문 언급은 제외한다 — APPLIED 본문의 "F-032 이 지적한 홀" 같은 문장을 배출 기록으로
    읽으면 아직 큐에 있는 엔트리가 조용히 skip 된다 (실측 오탐 1건).
    """
    if not applied.is_file():
        return set(), set()
    slugs, nums_only = set(), set()
    for line in applied.read_text(encoding="utf-8").splitlines():
        if not line.startswith("|"):
            continue
        row = line + "\n"
        got_slug = set(ROW_SLUG.findall(row)) | set(ROW_SLUG_FIRST.findall(row))
        if got_slug:
            slugs |= got_slug
            continue                      # 이 행은 slug 를 밝혔다 — 번호 집합에 넣지 않는다
        nums_only |= set(ROW_ID.findall(row)) | set(ROW_ID_FIRST.findall(row))
    return slugs, nums_only


def archive_slugs(archive: pathlib.Path):
    """archive 에 실재하는 엔트리 slug 집합.

    ⛔ `glob` 은 권한 없는 디렉토리에서 **예외 없이 빈 목록**을 낸다(실측 Python 3.9.6).
    빈 archive 와 못 읽는 archive 를 구별하지 못하면 "배출 안 됐다" 로 오판한다.
    """
    if not archive.is_dir():
        return set()
    return {q.stem for q in archive.iterdir() if q.suffix == ".md"}


def ejected_slug(tok, ap_slugs, ap_nums, arc):
    """토큰이 **이미 배출됐다면** 그 full slug, 아니면 None.

    ⛔ 판정은 **번호별**로 한다. 전역 플래그(`archive 디렉토리가 있는가`)로 레거시 여부를
    정하면 두 방향으로 다 틀린다 — 빈 디렉토리가 생기면 멀쩡한 레거시 기록이 거부되고,
    배출 후 archive 를 비우면 거꾸로 레거시로 오인된다(둘 다 실측)
    [외부: fz-gpt validate r3·r4].

    ⛔ full slug 경로와 번호 경로는 **같은 답**을 내야 한다. 갈리면 같은 배출을 한쪽은 skip,
    한쪽은 거부한다.

    번호 `N` 에 대한 archive 후보 수로 갈린다.
    - 후보 **1개** : 그 slug 가 배출분이다 (두 경로 모두 그것을 돌려준다)
    - 후보 **0개** : archive 도입 이전에 삭제된 레거시다 — 대장 기록만으로 인정
    - 후보 **2개+**: 어느 것인지 모른다 — 배출됨으로 치지 않는다(거부 경로로)
    """
    m = SLUG.match(tok)
    num = m.group(1) if m else (tok if ID.match(tok) else None)
    if num is None:
        return None
    cands = sorted(x for x in arc if x.startswith(num + "-"))
    if len(cands) > 1:
        return None                       # 같은 번호의 archive 파일이 여럿 — 판정 불가
    if m:                                 # full slug 토큰
        if tok in ap_slugs:
            # 후보가 있으면 그것과 일치해야 한다. 없으면 레거시 삭제로 본다.
            return tok if (not cands or cands[0] == tok) else None
        if num in ap_nums:                # 번호만 적힌 레거시 행
            return tok if (not cands or cands[0] == tok) else None
        return None
    # 번호 토큰
    same = sorted(x for x in ap_slugs if x.startswith(num + "-"))
    if len(same) > 1:
        return None                       # 대장에 같은 번호 full slug 가 여럿 — 모호
    if len(same) == 1:
        return same[0] if (not cands or cands[0] == same[0]) else None
    if num in ap_nums:
        return cands[0] if cands else num
    return None


MANI_NAME = ".eject-manifest.json"


def write_manifest(mani: pathlib.Path, hist):
    """⛔ **원자 교체**로 쓴다. 직접 쓰면 중간에 끊겼을 때 *기존 이력까지* 손상된다
    (2차 검증에서 잘림 주입으로 재현됐다) [외부: fz-gpt validate r2 #1].
    """
    tmp = mani.with_name(mani.name + ".tmp")
    try:
        tmp.write_text(json.dumps(hist, ensure_ascii=False, indent=1), encoding="utf-8")
        os.replace(tmp, mani)
    except BaseException:
        # ⛔ 실패하면 잘린 .tmp 를 남기지 않는다 — 남으면 다음 사람이 그것을 원장으로 착각한다
        tmp.unlink(missing_ok=True)
        raise


LOCK_NAME = ".fz-registry.lock"
LOCK_WAIT_ENV = "FZ_REGISTRY_LOCK_WAIT"
LOCK_WAIT_DEFAULT = 30.0


LOCK_FD_ENV = "FZ_REGISTRY_LOCK_FD"      # `--with-lock` 이 자식에게 넘긴 잠금 fd(pass_fds)
LOCKED_ENV = "FZ_REGISTRY_LOCKED"


def _inherited_lock(root: pathlib.Path):
    """`--with-lock` 의 자식이면 넘겨받은 fd 를 돌려준다 — 같은 잠금 파일이고 실제로 잠겼을 때만.

    ⛔ flock 은 열린 파일 기술 단위다. 자식이 파일을 새로 열어 잡으면 부모가 쥔 잠금과 부딪혀 상한까지 기다린 뒤
       UNRUN 이 된다(교착). 그래서 부모의 fd 를 이어 쓴다. ⛔ 환경변수만 믿지 않는다 — inode 대조 · 비차단 재잠금.
    """
    raw = os.environ.get(LOCK_FD_ENV, "")
    if not raw.isdigit():
        return None
    fd = int(raw)
    try:
        a, b = os.fstat(fd), os.stat(root / LOCK_NAME)
        if (a.st_dev, a.st_ino) != (b.st_dev, b.st_ino):
            return None
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)   # 같은 기술이면 이미 쥔 잠금 — 바로 성공한다
    except OSError:
        return None
    return fd


@contextlib.contextmanager
def registry_lock(root: pathlib.Path, want_fd: bool = False):
    """협조 writer 끼리의 배타 구간 — `{root}/.fz-registry.lock` 에 `fcntl.flock(LOCK_EX)` 를 상한 안에서 재시도한다.

    ⛔ 잠금은 **프로세스가 쥔다** — 프로세스가 끝나면(SIGKILL 포함) 커널이 푼다. 그래서 이 파일은 지우지
       않고, 파일이 있다는 것을 잠김으로 읽지 않는다. 존재로 판정하는 잠금 파일은 보유자가 강제 종료되면
       그대로 남아 다음 writer 를 영영 막는다.
    ⛔ 같은 규칙을 따르는 writer(이 스크립트 · 이 파일에 flock 을 잡는 도구)끼리만 막는다. 에디터 Edit ·
       `cat >` 처럼 잠금을 모르는 쓰기는 막지 못한다 — INDEX 는 교체 직전 재확인만 한다(`index_sync`).

    yield: 잡았으면 True. 상한(`FZ_REGISTRY_LOCK_WAIT` 초, 기본 30)을 넘기거나 파일을 못 열면 False.
           want_fd 면 (잡았는지, fd) — `--with-lock` 이 자식에게 넘긴다.
    """
    ifd = _inherited_lock(root)
    if ifd is not None:
        yield (True, ifd) if want_fd else True
        return
    raw = os.environ.get(LOCK_WAIT_ENV, "")
    try:
        wait = float(raw) if raw else LOCK_WAIT_DEFAULT
    except ValueError:
        wait = None
    # ⛔ float() 는 'nan' · 'inf' 를 받아들인다 — 그러면 마감이 영영 오지 않아 '상한 안 재시도' 가 무한 대기가 된다
    if wait is None or not math.isfinite(wait) or wait < 0:
        log(f"UNRUN: {LOCK_WAIT_ENV}={raw!r} 는 0 이상의 유한한 초가 아니다 — 아무것도 바꾸지 않았다")
        yield (False, None) if want_fd else False
        return
    path = root / LOCK_NAME
    try:
        fd = os.open(str(path), os.O_RDWR | os.O_CREAT, 0o644)
    except OSError as e:
        log(f"UNRUN: 레지스트리 잠금 파일을 열 수 없다 — {path}: {e} (아무것도 바꾸지 않았다)")
        yield (False, None) if want_fd else False
        return
    try:
        deadline = time.monotonic() + wait
        got = False
        while True:
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                got = True
                break
            except BlockingIOError:
                if time.monotonic() >= deadline:
                    break
            time.sleep(0.1)
        if not got:
            log(f"UNRUN: 레지스트리 잠금을 {wait:g}초 안에 얻지 못했다 — 다른 협조 writer 가 쓰는 중이다 ({path}). "
                "아무것도 바꾸지 않았다. ⛔ 잠금 파일을 지우지 마라 — 파일이 있는 것은 잠김이 아니고, "
                "보유자가 끝나면 커널이 푼다")
        yield (got, fd) if want_fd else got
    finally:
        os.close(fd)                      # 닫으면 flock 이 풀린다 — 파일은 남긴다


INDEX_NAME = "INDEX.md"
# INDEX 행이 가리키는 엔트리 — `](entries/<slug>.md)` 와 `](./entries/<slug>.md)` 는 같은 파일이다.
INDEX_LINK = re.compile(r"\]\((\./)?entries/([^)\s/]+)\.md\)")
TEST_HOOK_ENV = "FZ_REGISTRY_TEST_HOOK"


@functools.lru_cache(maxsize=None)
def _hygiene_module():
    """`check_findings_hygiene.py` 를 importlib 로 읽는다 — 행 규칙(`IDX_ROW`)과 `--audit` 의 위생 검사(`check`)가 쓴다.

    ⛔ 모듈 최상위에서 import 하지 않는다 — 위생 검사도 이 파일을 importlib 로 읽어서(`applied_records`) 양쪽이
       최상위에서 서로를 부르면 순환이 된다. 쓰는 순간에만 올린다.
    """
    import importlib.util
    path = pathlib.Path(__file__).resolve().parent / "check_findings_hygiene.py"
    spec = importlib.util.spec_from_file_location("fz_findings_hygiene", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@functools.lru_cache(maxsize=None)
def _queue_row():
    """INDEX 대기열 행 판정 정규식 — `check_findings_hygiene.py` 의 `IDX_ROW` 를 그대로 빌린다.

    ⛔ 행 규칙을 여기서 다시 짜지 않는다. 위생 검사가 '등재' 로 세는 행과 배출이 지우는 행이 갈리면
       한쪽이 지운 행을 다른 쪽이 고아로 세거나, 지우지 않은 행을 등재로 센다.
    ⛔ 절을 가리지 않고 문서 전체에 쓴다 — 위생 검사의 등재(`queue_rows`, `## 대기열` 절만)보다 넓은 것이
       의도다. 절 밖에 잘못 붙은 행(위생 검사의 `대기열 밖` 위반)도 배출되면 고아이고, 좁히면 `--prune-index` 가 못 지운다.
    """
    return _hygiene_module().IDX_ROW


def _test_hook(point: str, idx: pathlib.Path):
    """⛔ 시험 전용 틈 — `FZ_REGISTRY_TEST_HOOK` 이 비어 있으면 아무것도 하지 않는다(운영 경로 무동작).

    값은 명령(shlex 분할)이고 `<지점> <INDEX 경로>` 를 덧붙여 실행한다. 지점:
      read     — 처음 읽은 뒤 · 교체 직전 재확인 전 (읽기~교체 사이 변경 재현)
      replace  — 재확인 뒤 · os.replace 직전, 잠금을 쥔 채 (협조 writer 가 기다리는지 재현)
      replaced — 교체 뒤 · 비대상 행 대조 전 (대조 실패와 백업 경로 재현)
      new-entry-number — `--new-entry` 가 번호를 잰 뒤 · 파일을 만들기 전 (잠금 밖 writer 가 같은 번호를 쓰는 경합 재현 · F-1035)
      index-add — `--new-entry` 가 엔트리를 쓴 뒤 · INDEX 두 표에 행을 넣기 전 (INDEX 쓰기 실패 → 엔트리 되돌림 재현)
    소비자: tests/fixtures/registry/eject-index/run.sh
    """
    cmd = os.environ.get(TEST_HOOK_ENV, "")
    if cmd:
        # ⛔ env 가 셸에 남아 있으면 운영 경로에서도 돈다 — 돌 때마다 알린다(조용히 임의 명령을 실행하지 않는다)
        log(f"WARN: {TEST_HOOK_ENV} 활성 — 시험 전용 훅을 '{point}' 지점에서 실행한다")
        subprocess.run(shlex.split(cmd) + [point, str(idx)], check=False)


def _row_counter(text: str):
    """표 행(`|` 로 시작하는 줄)의 다중집합."""
    return collections.Counter(line.rstrip("\r") for line in text.split("\n") if line.startswith("|"))


def _index_plan(text: str, targets: set, live_ids: set):
    """INDEX 본문을 (남길 본문, 지울 행 [(slug, 줄)], WARN 목록) 으로 가른다.

    지울 행 = 대기열 행(위생 검사 `IDX_ROW`)이면서 **full slug 링크**가 targets 의 slug 를 가리키고
    그 slug 의 번호가 행 ID 와 같은 것.
    ⛔ ID 만으로 지우지 않는다 — 같은 번호를 다른 slug 가 쓰고 있을 수 있다(현재 수는 위생 검사의 `중복 ID` 줄).
    ⛔ 못 지운 의심 행을 말없이 넘기지 않는다 — archive slug 를 가리키는데 행 ID 가 다르거나, 행 ID 가
       live 에는 없고 archive 에만 있는데 링크가 다른 slug(옛 이름 · 오타)면 WARN 으로 남긴다.
    """
    row_re = _queue_row()
    tids = {SLUG.match(s).group(1) for s in targets}
    keep, removed, warns = [], [], []
    for line in text.splitlines(keepends=True):
        m = row_re.match(line)
        if not m:
            keep.append(line)
            continue
        rid = m.group(1)
        links = INDEX_LINK.findall(line)
        hit = [s for _, s in links if s in targets and SLUG.match(s).group(1) == rid]
        if hit:
            removed.append((hit[0], line.rstrip("\r\n")))
            if any(dot for dot, s in links if s == hit[0]):
                warns.append(f"{rid}: `./entries/` 형태 링크 — 같은 파일로 보고 지웠다 ({hit[0]})")
            continue
        keep.append(line)
        stale = sorted({s for _, s in links if s in targets})
        if stale or (rid not in live_ids and rid in tids):
            arc_same = sorted(s for s in targets if s.startswith(rid + "-")) or stale
            got = ", ".join(s for _, s in links) or "링크 없음"
            warns.append(f"{rid}: slug 변형 의심 — 지우지 않았다 (행 링크 {got} · archive {', '.join(arc_same)})")
    return "".join(keep), removed, warns


def _live(root: pathlib.Path):
    """entries 의 (slug 집합, 번호 집합)."""
    ent = root / "entries"
    slugs = {q.stem for q in ent.iterdir() if q.suffix == ".md" and SLUG.match(q.stem)} if ent.is_dir() else set()
    return slugs, {SLUG.match(s).group(1) for s in slugs}


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _prune_class_table(text: str, gone: set):
    """유형 표 대기 엔트리 칸에서 떠난 ID(gone — archive 에만 있는 번호)를 뺀 본문과 바뀐 행 [(옛 줄, 새 줄 | None)] — 칸이 비면 행을 지운다.
    항목은 괄호 밖 ` · ` 로 나누고 항목 머리 ID 로 판정한다(주석 안 ID 는 보지 않는다 · F-1035)."""
    lines = text.split("\n")
    span = _table_span(lines, CLASS_HEAD)
    if not span or not gone:
        return text, []
    out, changed = [], []
    for k, ln in enumerate(lines):
        cells = _row_cells(ln) if span[0] + 2 <= k < span[1] else []
        if len(cells) >= 2:
            items = _split_entries_cell(cells[1].strip())
            keep = [x for x in items if not (HEAD_ID.match(x) and HEAD_ID.match(x).group(0) in gone)]
            if len(keep) != len(items):
                if not keep:
                    changed.append((ln, None))
                    continue
                cells[1] = f" {' · '.join(keep)} "
                new = "|" + "|".join(cells) + "|"
                changed.append((ln, new))
                out.append(new)
                continue
        out.append(ln)
    return "\n".join(out), changed


def index_sync(root: pathlib.Path, slugs, gone_ids=None) -> int:
    """INDEX.md 에서 **archive 에 있는 slug** 의 대기열 행을 0 으로 다시 계산한다 — 배출·복구·정리의 공통 끝 단계.

    호출자(잠금을 쥔 채): eject(이번 실행이 옮긴 것 · 이미 배출돼 skip 한 것 · reconcile 이 복구한 것) ·
    `--resolve-pending`(확정한 레코드의 archive 분) · `--prune-index`(archive 전부 − keep).
    ⛔ 대상은 넘겨받은 slug 중 **실제로 archive 에 있고 entries 에 없는 것**뿐이다 — 넘겨받았다는 것만으로
       지우지 않는다. 이동이 실패한 slug 의 행을 지우면 live 엔트리가 색인에서 사라진다.
    ⛔ 원자적 비교-교체가 아니다. 순서: 읽기·해시 → 새 본문을 `.tmp` 에 → **교체 직전 재읽기** 해시가 다르면
       교체하지 않고 거부 → `os.replace` → 다시 읽어 비대상 행 다중집합 대조. 재확인과 교체 사이에 잠금
       없는 쓰기(에디터 Edit 등)가 끼면 그 쓰기는 잃는다 — 보장 밖이다. 교체 뒤 대조는 경합 탐지가 아니라
       이 변환이 비대상 행을 건드리지 않았는지의 검산이다(다르면 원본을 백업하고 경로를 알린다).
    ⛔ 지울 행이 0 이면 파일을 다시 쓰지 않는다 — 재실행은 바이트·mtime 을 바꾸지 않는다.
    ⛔ INDEX 가 없으면 배출을 막지 않고 NOTE 만 남긴다 — 잘못된 루트를 조용히 넘기지 않도록 경로를 찍는다.
    """
    idx = root / INDEX_NAME
    if not idx.is_file():
        print(f"NOTE: {INDEX_NAME} 없음 — 대기열 행 정리를 건너뛴다 ({idx}) · ⛔ 레지스트리 루트가 맞는지 확인하라")
        return OK
    try:
        raw0 = idx.read_bytes()
        text0 = raw0.decode("utf-8")
        arc = archive_slugs(root / ".archive")
        live, live_ids = _live(root)
        targets = {s for s in set(slugs) & arc if SLUG.match(s)} - live
        new_text, removed, warns = _index_plan(text0, targets, live_ids)
        new_text, changed = _prune_class_table(new_text, set(gone_ids or ()) - live_ids)   # --prune-index 만 넘긴다(F-1035)
    except (OSError, UnicodeDecodeError, AttributeError) as e:
        log(f"UNRUN: {INDEX_NAME} 대기열 행을 판정하지 못했다 — {type(e).__name__}: {e} (INDEX 는 그대로다)")
        return UNRUN
    for w in warns:
        print(f"  WARN   {w}")
    _test_hook("read", idx)
    if not removed and not changed:
        print(f"{INDEX_NAME} -0행 (archive slug 의 대기열 행 재계산 — 지울 행 없음)")
        return OK
    tmp = idx.with_name(idx.name + ".tmp")
    try:
        with open(tmp, "w", encoding="utf-8", newline="") as f:
            f.write(new_text)
        shutil.copymode(idx, tmp)
    except OSError as e:
        if tmp.is_file():
            tmp.unlink()
        log(f"REJECT: {INDEX_NAME} 정리 실패 — {type(e).__name__}: {e} (원본 그대로 · 이동·대장 기록은 남았다 — "
            f"다시 실행하거나 `--prune-index {root}` 로 맞춘다)")
        return REJECT
    if _sha(idx.read_bytes()) != _sha(raw0):
        tmp.unlink()
        log(f"REJECT: {INDEX_NAME} 가 읽은 뒤 바뀌었다 — 교체하지 않았다 (잠금 밖 writer). "
            "다시 실행하면 바뀐 내용 기준으로 다시 계산한다")
        return REJECT
    _test_hook("replace", idx)
    try:
        os.replace(tmp, idx)
    except OSError as e:
        tmp.unlink(missing_ok=True)
        log(f"REJECT: {INDEX_NAME} 교체 실패 — {type(e).__name__}: {e} (원본 그대로)")
        return REJECT
    _test_hook("replaced", idx)
    after = idx.read_bytes().decode("utf-8", errors="replace")
    want = (_row_counter(text0) - collections.Counter(line for _, line in removed) - collections.Counter(o for o, _ in changed)
            + collections.Counter(n for _, n in changed if n is not None))
    if _row_counter(after) != want:
        bak = root / f"{INDEX_NAME}.bak-{time.strftime('%Y%m%d-%H%M%S')}-{os.getpid()}"
        try:
            bak.write_bytes(raw0)
            where = f"원본 백업: {bak}"
        except OSError as e:
            where = f"⛔ 원본 백업도 실패했다 — {e}"
        log(f"REJECT: 교체 뒤 {INDEX_NAME} 의 비대상 행이 지운 행만큼만 달라지지 않았다 — {where}")
        return REJECT
    print(f"{INDEX_NAME} -{len(removed)}행 (archive slug 의 대기열 행 재계산)"
          + (f" · 유형 표 {len(changed)}행(떠난 ID 뺌 · 빈 행 {sum(n is None for _, n in changed)} 지움)" if changed else ""))
    for slug, _ in removed:
        print(f"  INDEX  -  {slug}")
    print("NOTE: 잠금은 협조 writer 끼리만 막는다 — 잠금 없이 INDEX 를 고친 쓰기(에디터 Edit 등)는 교체 직전 "
          "재확인 뒤로는 보장되지 않는다. 레지스트리 정리 중에는 다른 세션이 쓰지 않는다(README §1)")
    return OK


def reconcile(root: pathlib.Path, hist, applied: pathlib.Path, mani: pathlib.Path, landed_out: set | None = None):
    """중단된 배출(`state: pending`)을 재실행에서 **복구**한다.

    ⛔ 이동은 됐는데 대장·manifest 기록 전에 끊기면, 이전 판은 그 상태를 영영 복구하지 못했다 —
    재실행은 "엔트리 없음" 으로 거부하고 audit 은 manifest 에 기록이 없어 0 을 냈다
    [외부: fz-gpt validate r2 #1]. 그래서 **이동 전에 계획을 먼저 적는다**(선기록).

    복구 규칙: pending 레코드의 계획 slug 중 archive 에 실재하고 대장에 없는 것을 대장에 적고,
    레코드를 done 으로 확정한다. 이미 적힌 것은 건드리지 않는다(멱등).
    landed_out: archive 에 도착한 slug 를 모은다 — 호출자(eject)가 마지막 `index_sync` 에 넘겨
    INDEX 대기열 행을 지운다(대장만 복구하고 INDEX 행을 남기면 고아가 된다).
    """
    pend = [r for r in hist if r.get("state") == "pending"]
    if not pend:
        return hist, 0, []
    arc = archive_slugs(root / ".archive")
    ap_slugs, _ = applied_records(applied)
    ent_have = {q.stem for q in (root / "entries").iterdir() if q.suffix == ".md"} \
        if (root / "entries").is_dir() else set()
    fixed, unresolved = 0, []
    for rec in pend:
        planned = rec.get("planned", [])
        landed = [x for x in planned if x in arc]
        if landed_out is not None:
            landed_out.update(landed)
        add = [x for x in landed if x not in ap_slugs]
        if add:
            rows = [f"| {rec.get('version', '?')} | {x} | `{rec.get('note', '?')}` | 중단 복구 |" for x in add]
            with applied.open("a", encoding="utf-8") as f:
                f.write("\n" + "\n".join(rows) + "\n")
            print(f"  복구   중단된 배출 {len(add)}건을 대장에 기록: {', '.join(add)}")
            fixed += len(add)
            # ⛔ 루프 안에서 갱신한다 — 안 하면 같은 slug 를 담은 pending 이 둘일 때 **두 번 적힌다**
            ap_slugs = ap_slugs | set(add)
        # ⛔ **확인된 것만 확정한다.** planned 중 archive 에도 entries 에도 없는 것이 있으면
        #    이 배출은 아직 설명되지 않았다 — done 으로 덮으면 증거가 사라져 영영 복구 못 한다
        #    (실측: archive 열거가 비면 ejected=[] 인 채 done 이 됐다) [외부: fz-gpt validate r3].
        missing = [x for x in planned if x not in arc and x not in ent_have]
        if missing:
            unresolved.append(f"{rec.get('version', '?')}: {', '.join(missing)}")
            continue                      # pending 유지
        rec["state"] = "done"
        rec["ejected"] = landed
    write_manifest(mani, hist)
    if unresolved:
        log("REJECT: 중단된 배출을 설명하지 못했다 — archive 에도 entries 에도 없다: "
            + " · ".join(unresolved) + " (pending 유지)")
        log("   ⛔ 이 상태에서는 새 배출도 막힌다. 파일이 실제로 유실됐다면 "
            "`--resolve-pending` 으로 **사람이 명시적으로** 손실을 확정하라 (자동 무시하지 않는다)")
    return hist, fixed, unresolved


def resolve_pending(root: pathlib.Path):
    """⛔ 설명되지 않은 중단을 **사람의 판정으로** 닫는다 — 잠금을 쥐고 본체(`_resolve_pending`)를 돌린 뒤
    확정한 레코드의 archive 분 INDEX 대기열 행을 지운다(`index_sync`)."""
    # ⛔ 잠금 파일은 manifest 가 있는 레지스트리 루트에만 만든다 — 잘못된 루트에 흔적을 남기지 않는다
    if not (root / MANI_NAME).is_file():
        return _resolve_pending(root, set())
    landed: set = set()
    with registry_lock(root) as held:
        if not held:
            return UNRUN
        rc = _resolve_pending(root, landed)
        if rc != OK:
            return rc
        return index_sync(root, landed)


def _resolve_pending(root: pathlib.Path, landed_out: set):
    """⛔ 설명되지 않은 중단을 **사람의 판정으로** 닫는다.

    보수적 reconcile 은 planned 를 설명하지 못하면 pending 을 유지하고 모든 배출을 막는다 —
    그것이 안전하지만, 파일이 실제로 유실됐다면 **영구 교착**이 된다(실측 확인).
    자동으로 풀지 않는 이유: 유실 판정은 사람만 할 수 있고, 조용히 넘기면 증거가 사라진다.
    닫을 때도 지우지 않고 `lost` 로 **남긴다**.
    """
    mani = root / MANI_NAME
    if not mani.is_file():
        log(f"UNRUN: manifest 없음 — {mani}")
        return UNRUN
    try:
        hist = json.loads(mani.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError) as e:
        log(f"UNRUN: manifest 를 읽을 수 없다 — {e}")
        return UNRUN
    arc = archive_slugs(root / ".archive")
    ent = {q.stem for q in (root / "entries").iterdir() if q.suffix == ".md"} \
        if (root / "entries").is_dir() else set()
    applied = root / "APPLIED.md"
    ap_slugs, _ = applied_records(applied)
    closed, recovered = 0, 0
    for rec in hist:
        if rec.get("state") != "pending":
            continue
        planned = rec.get("planned", [])
        landed = [x for x in planned if x in arc]
        # ⛔ 확정 **전에** 대장을 복구한다. 안 하면 파일은 archive 에 있고 대장엔 없는 채로
        #    done 이 찍혀 reconcile 이 다시 볼 일이 없어진다 — 고아가 영구화된다
        #    [외부: fz-gpt validate r4 major].
        add = [x for x in landed if x not in ap_slugs]
        if add:
            rows = [f"| {rec.get('version', '?')} | {x} | `{rec.get('note', '?')}` | 수동 확정 복구 |" for x in add]
            with applied.open("a", encoding="utf-8") as f:
                f.write("\n" + "\n".join(rows) + "\n")
            ap_slugs = ap_slugs | set(add)
            recovered += len(add)
            print(f"  복구   대장 기록 {len(add)}건: {', '.join(add)}")
        landed_out.update(landed)
        rec["ejected"] = landed
        rec["lost"] = [x for x in planned if x not in arc and x not in ent]
        rec["state"] = "done"
        closed += 1
        print(f"  확정   {rec.get('version', '?')}: 배출 {rec['ejected']} · 유실 {rec['lost']}")
    if not closed:
        print("pending 레코드가 없다 — 할 일 없음")
        return OK
    write_manifest(mani, hist)
    print(f"pending {closed}건을 done 으로 확정했다 · 대장 복구 {recovered}건 (유실분은 `lost` 로 남는다)")
    return OK


def eject(root: pathlib.Path, note: pathlib.Path, version: str, dry: bool):
    """잠금을 쥐고 배출(`_eject`)한 뒤, 이번 실행이 건드린 slug 의 INDEX 대기열 행을 지운다(`index_sync`).

    ⛔ INDEX 정리는 **이번 실행분**(옮긴 것 · 이미 배출돼 skip 한 것 · reconcile 이 복구한 것)만이다.
       예전 배출분이 남긴 행은 `--prune-index` 가 맡는다 — 배출 하나가 무관한 행을 한꺼번에 지우지 않는다.
    ⛔ dry-run 은 읽기만 하므로 잠금도 INDEX 정리도 하지 않는다.
    """
    # ⛔ 잠금 파일은 레지스트리로 확인된 루트에만 만든다 — 잘못된 --root 에 흔적을 남기지 않는다
    if dry or not (root / "entries").is_dir():
        return _eject(root, note, version, dry, set())
    touched: set = set()
    with registry_lock(root) as held:
        if not held:
            return UNRUN
        rc = _eject(root, note, version, dry, touched)
        if rc == UNRUN or (rc == REJECT and not touched):
            return rc                     # 노트 부재 · 이동 전 거부 — 아무것도 바꾸지 않았다(INDEX 포함)
        rc_idx = index_sync(root, touched)
    return rc if rc != OK else rc_idx


def _eject(root: pathlib.Path, note: pathlib.Path, version: str, dry: bool, touched: set):
    entries, archive, applied = root / "entries", root / ".archive", root / "APPLIED.md"
    if not entries.is_dir():
        log(f"UNRUN: entries 디렉토리 없음 — {entries}")
        return UNRUN
    toks, err = parse_closes(note)
    if err:
        log(f"UNRUN: {err}")
        return UNRUN
    if not toks:
        log(f"UNRUN: `Closes:` 줄이 없다 — {note} (배출 대상 미지정)")
        return UNRUN

    # ⛔ 중단 복구를 **계획보다 먼저** 한다 — 복구가 대장을 바꾸므로 skip 판정의 입력이 달라진다.
    mani = root / MANI_NAME
    try:
        hist = json.loads(mani.read_text(encoding="utf-8")) if mani.is_file() else []
    except (json.JSONDecodeError, OSError) as e:
        log(f"REJECT: 기존 manifest 를 읽을 수 없다 — {e} (하나도 이동하지 않았다)")
        return REJECT
    if not isinstance(hist, list):
        log(f"REJECT: manifest 최상위가 배열이 아니다 — {mani} (하나도 이동하지 않았다)")
        return REJECT
    if not dry:
        hist, _, unresolved = reconcile(root, hist, applied, mani, landed_out=touched)
        if unresolved:
            touched.clear()      # ⛔ 거부는 전무 — INDEX 도 건드리지 않는다(README 규칙 2)
            return REJECT        # ⛔ 설명 안 된 중단 위에 새 배출을 얹지 않는다

    by_slug, by_id = index_entries(entries)
    ap_slugs, ap_nums = applied_records(applied)
    arc_have = archive_slugs(archive)
    mani_ejected = {x for r in hist for x in r.get("ejected", [])}
    plan, rejects, skipped, seen_tok = [], [], [], set()
    for t in toks:
        if t in seen_tok:            # ⛔ 같은 토큰 반복은 조용히 넘긴다 (중복 이동 방지)
            continue
        seen_tok.add(t)
        slug, kind, e = resolve(t, by_slug, by_id)
        if e:
            # ⛔ 모호·형식오류는 skip 하지 않는다 — 어느 파일인지 모르는 채 통과시키면 안 된다.
            if kind == NOT_FOUND:
                done = ejected_slug(t, ap_slugs, ap_nums, arc_have)
                if done:
                    note_ = ""
                    if done in mani_ejected and done not in arc_have:
                        # ⛔ 대장은 배출됐다고 하는데 archive 에 파일이 없다 — 상태 불일치다.
                        #    멱등을 위해 skip 하되 **말없이 넘기지 않는다**. 차단은 audit 소관.
                        # ⛔ manifest 가 배출했다고 기록한 것이 archive 에 없다 — 사람이 지웠거나 옮겼다
                        note_ = " ⚠️ manifest 는 배출됐다는데 archive 에 파일이 없다 — `--audit` 으로 확인하라"
                    skipped.append(f"{t}: 이미 배출됨 (대장 {done}){note_}")
                    if SLUG.match(done):
                        touched.add(done)      # 행이 남았으면 이번 실행 끝에 지운다(중단 뒤 재실행 복구)
                    continue
            rejects.append(e)
            continue
        if slug not in plan:
            plan.append(slug)
    # ⛔ 부분 반영은 Closes 로 배출하지 않는다(F-142) — 하나라도 있으면 아래 거부 경로로 전무 처리한다.
    #    applied 필드가 없는 엔트리는 종전대로 배출한다(필드는 선택이다).
    for slug in plan:
        v = _applied_value(by_slug[slug])
        if v == "partial":
            rejects.append(f"{slug}: applied: partial — 남은 축이 있다. 새 엔트리로 쪼갠 뒤 full 만 Closes 에 적는다")
        elif v is not None and v not in fz_readers.APPLIED_VALUES:   # ⛔ 오타 · 따옴표 · 빈 값을 full 로 읽어 배출하지 않는다
            rejects.append(f"{slug}: applied 값 {v!r} 를 모른다(full · partial 만) — 값을 고친 뒤 배출한다")

    print(f"대상 {len(toks)} · 배출 {len(plan)} · skip {len(skipped)} · 거부 {len(rejects)}")
    for s in skipped:
        print(f"  skip   {s}")
    for r in rejects:
        print(f"  거부   {r}")
    if rejects:
        log("REJECT: 모호하거나 없는 토큰 · 부분 반영 엔트리가 있다 — 하나도 이동하지 않았다")
        touched.clear()
        return REJECT
    if dry:
        for s in plan:
            print(f"  (dry)  {s}")
        return OK

    if not plan:
        return OK            # ⛔ 옮길 게 없으면 archive 디렉토리조차 만들지 않는다 (위 arc_known 참조)
    archive.mkdir(exist_ok=True)
    # ⛔ **이동 전에 전건 검증한다** — 중간에 거부하면 앞선 파일은 이미 이동했는데 대장·manifest
    #    기록은 없어서 재실행도 "엔트리 없음" 으로 거부된다(원자성 파괴) [외부: fz-gpt review #1].
    conflicts = [s for s in plan if (archive / f"{s}.md").exists()]
    if conflicts:
        log(f"REJECT: archive 에 같은 이름이 이미 있다 — {', '.join(conflicts)} (하나도 이동하지 않았다)")
        touched.clear()
        return REJECT
    # ⛔ **선기록**: 옮기기 전에 계획을 manifest 에 pending 으로 적는다. 이동 뒤 기록 전에
    #    끊겨도 다음 실행의 reconcile() 이 이 레코드를 보고 복구한다 [외부: fz-gpt validate r2 #1].
    rec = {"version": version, "note": note.name, "planned": list(plan), "state": "pending", "ejected": []}
    hist.append(rec)
    write_manifest(mani, hist)
    moved, move_err = [], None
    for slug in plan:
        src, dst = by_slug[slug], archive / f"{slug}.md"
        try:
            shutil.move(str(src), str(dst))
        except OSError as e:
            # ⛔ 여기서 멈추고 **성공을 반환하지 않는다**. 이전 판은 break 후 OK 를 냈고,
            #    그래서 "절반만 배출" 이 조용히 통과했다 — 게다가 이 삼킴이 중복 이동 오류까지
            #    가려서 duplicate-token fixture 를 헛돌게 만들었다 [외부: fz-gpt validate #1].
            move_err = f"{slug}: {e}"
            log(f"⛔ 이동 실패 {move_err} — 이미 이동한 {len(moved)}건은 기록에 남긴다")
            break
        moved.append(slug)
        print(f"  이동   {slug}")
    touched.update(moved)

    # ⛔ full slug 로 적는다 — 번호만 적으면 같은 번호의 다른 slug 와 구분되지 않는다(#3)
    rows = [f"| {version} | {s} | `{note.name}` | 릴리즈 `Closes:` 로 배출 |" for s in moved]
    if rows:
        with applied.open("a", encoding="utf-8") as f:
            f.write("\n" + "\n".join(rows) + "\n")
        print(f"APPLIED.md +{len(rows)}행")
    # ⛔ 선기록한 레코드를 **확정**한다 (append 가 아니다 — append 하면 pending 이 영원히 남는다)
    rec["state"] = "done"
    rec["ejected"] = moved
    write_manifest(mani, hist)
    if move_err:
        # ⛔ 기록은 남겼다(복구 가능). 그러나 계획한 전부를 옮기지 못했으므로 **성공이 아니다**.
        log(f"REJECT: 이동 중단 — 계획 {len(plan)} 중 {len(moved)}건만 배출됐다 ({move_err}). "
            f"`--audit {root}` 로 대장·archive 정합을 확인하라")
        return REJECT
    return OK




def _applied_value(path: pathlib.Path):
    """엔트리 frontmatter 의 `applied` 값(없으면 None). 못 읽으면 None — 배출 판정은 기존 경로가 맡는다."""
    try:
        fm = fz_readers.frontmatter(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError):
        return None
    return (fm or {}).get("applied")


# APPLIED 넷째 칸 머리어 = telemetry OUTFLOW_KIND 어휘 · expired = 기한 출구(README §1 정기 처분) · applied-outside = 플러그인 밖에서 반영
DISPOSE_KINDS = ("works", "subsumed", "rejected", "expired", "applied-outside")


class _InjectedCrash(Exception):
    """self-test 전용 — 처분 단계 사이에서 끊긴 상황을 만든다."""


def _warn_absence(text: str, where: str) -> None:
    """F-741 — 대조값 없는 부재 주장('0건 · 없다 · 미발견')을 경고한다 · 막지 않는다. 판정은 plan_integrity_check.absence_without_control 한 곳이다."""
    try:
        hits = _load("plan_integrity_check").absence_without_control(text)
    except Exception as e:  # noqa: BLE001 — 경고 판정기의 적재 실패는 처분을 막지 않는다 · 판정하지 못했음을 알린다
        log(f"NOTE: {where}의 부재 주장 경고를 판정하지 못했다({type(e).__name__})")
        return
    if hits:
        log(f"WARN: {where}에 대조값 없는 부재 주장 — `{hits[0][1][:80]}` · 같은 줄에 [대조: 같은 도구로 찾은 양성 대조 · 저장소 전체 수]를 단다(F-741)")


def dispose(root: pathlib.Path, kind: str, fid: str, reason: str, _crash_at: str | None = None) -> int:
    """`--dispose` — README §1 수동 처분(works · subsumed · rejected · expired · applied-outside)을 잠금 아래 한 번에 한다.

    순서: archive 로 복사 → 내용 대조 → 원본 삭제 → APPLIED 1행 → INDEX 대기열 행 제거.
    ⛔ 각 단계는 앞 단계의 흔적을 보고 이어 간다 — 어디서 끊겨도 같은 명령을 다시 돌리면 중복 없이 수렴한다.
    ⛔ 잠금을 못 잡으면 아무것도 바꾸지 않고 UNRUN.
    """
    reason = " ".join(str(reason).split()).replace("|", "/")
    if kind not in DISPOSE_KINDS or not ID.match(fid or "") or not reason:
        log(f"REJECT: --dispose {'|'.join(DISPOSE_KINDS)} --id F-NNN --reason '…' 가 필요하다 (받음: {kind!r} {fid!r})")
        return REJECT
    entries, archive, applied = root / "entries", root / ".archive", root / "APPLIED.md"
    if not entries.is_dir():
        log(f"UNRUN: entries 디렉토리 없음 — {entries}")
        return UNRUN
    _warn_absence(reason, "처분 사유")

    def crash(point):
        if _crash_at == point:
            raise _InjectedCrash(point)

    with registry_lock(root) as held:
        if not held:
            return UNRUN
        _, by_id = index_entries(entries)
        live = by_id.get(fid, [])
        arc = sorted(s for s in archive_slugs(archive) if SLUG.match(s) and SLUG.match(s).group(1) == fid)
        if len(live) > 1 or (not live and len(arc) > 1):
            log(f"REJECT: {fid} 가 여러 파일에 걸려 모호하다 — {', '.join(live or arc)} (아무것도 바꾸지 않았다)")
            return REJECT
        if not live and not arc:
            log(f"REJECT: {fid} 엔트리가 entries · .archive 어디에도 없다")
            return REJECT
        slug = live[0] if live else arc[0]          # entries 에 없으면 앞 실행이 삭제까지 했다 — 이어 간다
        if not live:
            # ⛔ 이어 가는 것은 **이 처분**이 끊긴 경우뿐이다 — APPLIED 행이 다른 경로(릴리스 Closes · 다른 kind)면
            #    이미 닫힌 ID 다. 그 위에 처분을 다시 얹으면 OK 와 성공 줄이 사실과 반대를 말한다(F-561)
            prior = _applied_row(applied, slug)
            if prior is not None and not prior.split("|")[4].strip().startswith(f"{kind} — 수동 처분(--dispose)"):
                log(f"REJECT: {slug} 는 이미 처분됐다 — APPLIED `{prior.strip()}` (--dispose {kind} 를 적용하지 않았다)")
                return REJECT
        src, dst = entries / f"{slug}.md", archive / f"{slug}.md"
        if src.exists():
            archive.mkdir(exist_ok=True)
            if not dst.exists():
                tmp = archive / f".{slug}.md.tmp"
                shutil.copyfile(src, tmp)
                os.replace(tmp, dst)                # 반쯤 쓴 파일이 archive 이름으로 남지 않는다
                crash("copied")
            if src.read_bytes() != dst.read_bytes():
                log(f"REJECT: archive 에 같은 이름의 다른 내용이 있다 — {dst} (원본을 지우지 않았다)")
                return REJECT
            src.unlink()
            crash("deleted")
        ap_slugs, _ = applied_records(applied)
        if slug not in ap_slugs:
            day = time.strftime("%Y-%m-%d")
            # 줄바꿈은 끝 줄이 열려 있을 때만 앞에 붙인다 — 늘 붙이면 행 사이 빈 줄이 대장 표를 끊는다(릴리스 Closes 행과 같은 꼴)
            lead = "\n" if applied.is_file() and not applied.read_bytes().endswith(b"\n") and applied.stat().st_size else ""
            with applied.open("a", encoding="utf-8") as f:
                f.write(f"{lead}| {day} | {slug} | {reason} | {kind} — 수동 처분(--dispose) |\n")
            crash("applied")
        rc = index_sync(root, {slug})
    if rc != OK:
        # ⛔ 성공 줄을 찍지 않는다 — INDEX 정리가 거부 · 판정 불가면 처분은 끝나지 않았다(F-561)
        log(f"{'REJECT' if rc == REJECT else 'UNRUN'}: 처분 {kind}: {slug} — archive 이동 · APPLIED 행까지 했고 INDEX 행 정리가 끝나지 않았다"
            " · 같은 명령을 다시 돌리면 이어 간다")
        return rc
    print(f"처분 {kind}: {slug} → .archive/ · APPLIED 1행 · INDEX 행 정리")
    return rc


def _applied_row(applied: pathlib.Path, slug: str):
    """APPLIED.md 표에서 slug 를 둘째 칸에 둔 첫 행(없으면 None)."""
    if not applied.is_file():
        return None
    for ln in applied.read_text(encoding="utf-8").splitlines():
        cells = ln.split("|")
        if len(cells) >= 6 and cells[2].strip().strip("*") == slug:
            return ln
    return None


NEW_SLUG = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
NUM_OF = re.compile(r"^F-(\d{3,})[a-z]?-")
# F-834 — `--new-entry` 가 배정 ID 로 바꾸는 자리표시. `F-000` 은 옛 템플릿의 자리표시다
ID_PLACEHOLDERS = ("F-NNN", "F-000")
H1_LINE = re.compile(r"^ {0,3}#(?:[ \t]|$)")
H1_HEAD = re.compile(rf"^ {{0,3}}#[ \t]+({'|'.join(map(re.escape, ID_PLACEHOLDERS))})(?![A-Za-z0-9_-])")
UNREAD = "미상"
# observed_with 판독 기본값(⑥) — env None = os.environ · projects 루트 None = run_metrics.DEFAULT_PROJECTS(같은 기본값을 다시 적지 않는다).
# ⛔ self-test 는 시작할 때 셋을 가짜로 바꾸고 끝나면 되돌린다 — 인자 없이 `new_entry` 를 부르는 셀도 실제 `claude` · 실제 대화록에 닿지 않는다
OBSERVED_ENV = None
OBSERVED_PROJECTS = None
OBSERVED_CLAUDE = "claude"
CC_VERSION_TIMEOUT = 5.0
# F-1035 — `--new-entry` 가 INDEX 두 표(대기열 · 유형)에 행을 넣고 유형 표와 겹치면 `--recur F-x` · `--new-class` 를 요구한다.
#   유형 대조 낱말 = failure_class 를 `-` 로 나눈 것 + 제목의 영문 낱말(3자 이상) — 흔한 낱말은 뺀다 · 2개 이상 겹치거나 class 가 같으면 후보
QUEUE_HEAD, CLASS_HEAD = "## 대기열", "## failure_class 목록"
CLASS_WORD = re.compile(r"[a-z][a-z0-9]{2,}")
COMMON_WORDS = frozenset("the and not but for with from into when that this its are was has had only via per".split())
HEAD_ID = re.compile(r"F-\d{3,}[a-z]?")


def _id_slots(body: str):
    """`--new-entry` 가 배정 ID 로 바꿀 자리 — ([(시작, 끝)…], 거부 사유 | None) (F-834).

    바꾸는 자리는 둘뿐이다: frontmatter `id:` 값 · frontmatter 뒤 코드 울타리 밖 **첫** H1 의 머리 토막(`# F-NNN`).
    ⛔ 본문의 다른 `F-NNN`(설명 낱말 · 울타리 안 예시 · `recurs_of: F-NNN` 안내)은 그대로 둔다 — 본문 전체 치환이 그것까지 번호로 바꿨다.
    `id:` 줄이 없거나 값이 자리표시가 아니면(이미 번호 포함) 거부 사유. H1 이 없거나 머리가 자리표시가 아니면 id 만 바꾼다.
    """
    got = fz_readers.split_frontmatter(body)
    ids = [(v, n) for k, v, n in got[0] if k == "id"] if got else []
    if not ids:
        return [], "frontmatter 에 `id:` 줄이 없다 — 자리표시 `id: F-NNN` 을 둔다"
    if len(ids) > 1:   # 첫 줄만 바꾸면 뒤 자리표시가 남고, 마지막 값을 읽는 판독기는 F-NNN 을 id 로 읽는다
        return [], f"frontmatter 에 `id:` 줄이 {len(ids)}개다 — 하나만 둔다"
    val, n = ids[0]   # 값 전체(주석 · 감싼 따옴표를 걷은 것) — 첫 토막만 보면 `F-NNN 꼬리` 가 자리표시로 읽힌다
    if val not in ID_PLACEHOLDERS:
        what = "이미 번호다" if ID.match(val) else "자리표시가 아니다"
        return [], f"frontmatter `id: {val}` 가 {what} — 번호는 생성기가 잠금 아래 배정한다(`id: F-NNN` 으로 둔다)"
    lines = body.split("\n")
    line_at = sum(len(ln) + 1 for ln in lines[:n - 1])
    col = lines[n - 1].index(val, lines[n - 1].index(":") + 1)   # 값은 `:` 뒤 줄 원문에 그대로 있다(따옴표 안 · 주석 앞)
    slots = [(line_at + col, line_at + col + len(val))]
    at = fz_readers.frontmatter_close(body)[1]
    rest = body[at:]
    for raw, seen in zip(rest.split("\n"), fz_readers.outside_fences(rest).split("\n")):   # 울타리 안 줄은 빈 줄로 읽힌다 — 예시 `# …` 는 H1 이 아니다
        if H1_LINE.match(seen):
            head = H1_HEAD.match(raw)
            if head:
                slots.append((at + head.start(1), at + head.end(1)))
            break
        at += len(raw) + 1
    return slots, None


def _observed_with(env=None, projects_root=None, claude=None, timeout=None) -> str:
    """`observed_with:` 값 `<모델> · cc <판> · fz <판>` — 못 읽은 칸은 `미상`(추측하지 않는다 · 생성을 막지 않는다).

    모델 = run_metrics.model_and_effort(세션 대화록 최신 assistant model) · cc = `<claude> --version` stdout 첫 토막(timeout 초 상한 ·
    없음 · 시간 초과 · 비0 · 빈 출력은 미상) · fz = 이 스크립트가 든 플러그인의 `.claude-plugin/plugin.json` version.
    """
    env = env if env is not None else (OBSERVED_ENV if OBSERVED_ENV is not None else os.environ)
    claude = claude or OBSERVED_CLAUDE
    timeout = CC_VERSION_TIMEOUT if timeout is None else timeout
    model = cc = fz = UNREAD
    try:
        sys.dont_write_bytecode = True        # 형제 모듈 적재가 플러그인 트리에 __pycache__ 를 남기지 않는다
        rm = _load("run_metrics")
        got, _ = rm.model_and_effort(env, rm.session_of(env), str(projects_root or OBSERVED_PROJECTS or rm.DEFAULT_PROJECTS))
        if got and got != rm.UNKNOWN:
            model = got
    except Exception as e:  # noqa: BLE001 — 모델 판독 실패는 미상이다 · 생성을 막지 않는다
        log(f"NOTE: observed_with 모델을 읽지 못했다 — {type(e).__name__}: {e} (미상으로 적는다)")
    try:
        p = subprocess.run([str(claude), "--version"], capture_output=True, text=True, timeout=timeout, stdin=subprocess.DEVNULL)
        head = p.stdout.split()[:1] if p.returncode == 0 else []
        if head:
            cc = head[0]
    except (OSError, subprocess.SubprocessError, ValueError):
        pass
    try:
        v = json.loads((pathlib.Path(__file__).resolve().parent.parent / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8")).get("version")
        if isinstance(v, str) and v.strip():
            fz = v.strip()
    except (OSError, ValueError, AttributeError):
        pass
    return f"{model} · cc {cc} · fz {fz}"


def _with_observed(body: str, env=None, projects_root=None, claude=None, timeout=None) -> str:
    """frontmatter 에 `observed_with:` 키가 없을 때만 닫는 `---` 바로 앞에 한 줄을 넣는다 — 있으면 본문 그대로(⑥)."""
    got = fz_readers.split_frontmatter(body)
    if not got or any(k == "observed_with" for k, _, _ in got[0]):
        return body
    cut = fz_readers.frontmatter_close(body)[0]   # 닫는 `---` 줄 머리
    return f"{body[:cut]}observed_with: {_observed_with(env, projects_root, claude, timeout)}\n{body[cut:]}"


def _class_words(*texts) -> set:
    return {w for t in texts for w in CLASS_WORD.findall((t or "").lower().replace("-", " ")) if w not in COMMON_WORDS}


def _table_span(lines: list, head: str):
    """`head` 절의 첫 표 (머리 줄 번호, 끝 줄 번호 + 1) — 머리 · 구분 줄 포함 · 다음 `## ` 절 전에 표가 없으면 None."""
    try:
        i = next(k for k, ln in enumerate(lines) if ln.strip() == head)
    except StopIteration:
        return None
    j = i + 1
    while j < len(lines) and not lines[j].startswith("|"):
        if lines[j].startswith("## "):
            return None
        j += 1
    k = j
    while k < len(lines) and lines[k].startswith("|"):
        k += 1
    return (j, k) if k - j >= 2 else None


def _row_cells(line: str) -> list:
    """표 행의 칸(앞뒤 공백 그대로) — `| a | b |` → [' a ', ' b ']."""
    return line.strip().strip("|").split("|")


def _split_entries_cell(cell: str) -> list:
    """유형 표 대기 엔트리 칸을 괄호 밖 ` · ` 로 나눈다 — 주석 `(앞선 F-y · .archive)` 은 항목 안에 남는다."""
    out, depth, cur, i = [], 0, "", 0
    while i < len(cell):
        ch = cell[i]
        depth += (ch == "(") - (ch == ")" and depth > 0)
        if depth == 0 and cell.startswith(" · ", i):
            out.append(cur.strip())
            cur, i = "", i + 3
            continue
        cur += ch
        i += 1
    return out + ([cur.strip()] if cur.strip() else [])


def _class_rows(lines: list, span) -> list:
    """유형 표 본문 행 [(줄 번호, class)] — 머리 · 구분 줄은 뺀다."""
    return [(n, _row_cells(lines[n])[0].strip().strip("`")) for n in range(span[0] + 2, span[1]) if len(_row_cells(lines[n])) >= 2]


def _failure_class_of(root: pathlib.Path, fid: str):
    """F-x 의 failure_class — entries 먼저, 없으면 .archive. 파일이 없으면 None."""
    for d in (root / "entries", root / ".archive"):
        for q in (sorted(d.iterdir()) if d.is_dir() else ()):
            if q.suffix == ".md" and q.stem.startswith(fid + "-"):
                return (fz_readers.frontmatter(q.read_text(encoding="utf-8")) or {}).get("failure_class") or ""
    return None


def _archived_classes(root: pathlib.Path) -> dict:
    """`.archive` 엔트리의 failure_class → [ID] — `--prune-index` 가 유형 표에서 지운(배출만 남은) 유형도 대조 풀에 남긴다.
    ⛔ 고친 줄 알았던 실패의 재발이 유형 표의 존재 이유다 — 표만 보면 정리 뒤 그 신호가 사라진다(F-1035)."""
    out, d = {}, root / ".archive"
    for q in (sorted(d.iterdir()) if d.is_dir() else ()):
        m = SLUG.match(q.stem)
        if q.suffix == ".md" and m:
            fc = ((fz_readers.frontmatter(q.read_text(encoding="utf-8")) or {}).get("failure_class") or "").strip()
            if fc:
                out.setdefault(fc, []).append(m.group(1))
    return out


def _index_check(root: pathlib.Path, idx: pathlib.Path, fm: dict, recur, new_class: bool):
    """INDEX 두 표에 넣기 전 판정 — (행을 쓸 INDEX 가 있음, 거부 사유 | None, 행을 안 쓰는 사유 | None).
    겹치는 유형 후보는 여기서 찍는다(F-1035). INDEX 가 없거나 두 표 중 하나가 없으면 엔트리만 쓴다 — 미등재는 위생 검사 --strict 가 센다.
    ⛔ `--recur` 대조(있는 ID · 같은 유형 · frontmatter recurs_of 첫 ID)는 INDEX 상태와 무관하게 먼저 한다 — INDEX 가 없을 때
       건너뛰면 틀린 recurs_of 가 그대로 써진다(F-1055)."""
    fclass = (fm.get("failure_class") or "").strip()
    if recur:
        theirs = _failure_class_of(root, recur) if ID.match(recur) else None
        if theirs is None:
            return idx.is_file(), f"--recur {recur} — entries · .archive 어디에도 없다", None
        if theirs != fclass:
            return idx.is_file(), f"--recur {recur} 의 failure_class `{theirs}` ≠ 새 엔트리 `{fclass}` — 같은 유형으로 맞추거나 --new-class", None
        # 첫 ID 를 위생 검사와 같은 규칙으로 읽어 같은가를 본다 — 접두 비교면 4자리 ID(F-1047)가 3자리 --recur(F-104)에 붙는다
        if fm.get("recurs_of") and _hygiene_module()._recurs({"recurs_of": str(fm["recurs_of"])}) != recur:
            return idx.is_file(), f"frontmatter recurs_of `{fm['recurs_of']}` ≠ --recur {recur}", None
    if not idx.is_file():
        return False, None, f"{INDEX_NAME} 없음"
    lines = idx.read_text(encoding="utf-8").split("\n")
    q, c = _table_span(lines, QUEUE_HEAD), _table_span(lines, CLASS_HEAD)
    if not q or not c:
        return False, None, f"{INDEX_NAME} 에 `{QUEUE_HEAD}` · `{CLASS_HEAD}` 표가 다 있지 않다"
    if not fclass:
        return True, "frontmatter `failure_class:` 가 없다 — 유형 표에 넣을 class 가 없다", None
    rows = _class_rows(lines, c)
    if recur:
        return True, None, None
    table, arc = {cls for _, cls in rows}, _archived_classes(root)
    if new_class:
        if fclass in table or fclass in arc:
            return True, f"`{fclass}` 가 이미 있다(유형 표 · 배출된 엔트리) — --recur 로 붙인다", None
        return True, None, None
    mine = _class_words(fclass, fm.get("title") or "")
    pool = ([(cls, _row_cells(lines[n])[1].strip()) for n, cls in rows]
            + [(cls, " · ".join(ids) + " (배출됨)") for cls, ids in sorted(arc.items()) if cls not in table])
    cands = [(cls, ids) for cls, ids in pool if cls == fclass or len(mine & _class_words(cls)) >= 2]
    if cands:
        print(f"겹치는 유형 {len(cands)}개 — 붙이려면 --recur F-x, 새 유형이면 --new-class:")
        for cls, ids in cands[:10]:
            print(f"  {cls}  ←  {ids}")
        return True, f"유형 표 · 배출된 유형과 겹친다(후보 {len(cands)}개) — --recur F-x 또는 --new-class 를 준다", None
    return True, None, None


def _one_line(fm: dict) -> str:
    title = (fm.get("title") or "").strip()
    return (title.split(" — ", 1)[0] if " — " in title else title)[:100].replace("|", "/")


def _index_with_rows(text: str, fid: str, fm: dict, line, dst_name: str, class_note, recur=None) -> str:
    """INDEX 본문에 대기열 행 · 유형 표 행(있는 class 면 대기 엔트리 끝에 붙이고 세션 수 +1 · 없으면 새 행 — --recur 면 세션 수 2)을
    넣은 본문 — 표가 없으면 ValueError."""
    lines = text.split("\n")
    q, c = _table_span(lines, QUEUE_HEAD), _table_span(lines, CLASS_HEAD)
    if not q or not c:
        raise ValueError(f"`{QUEUE_HEAD}` · `{CLASS_HEAD}` 표를 찾지 못했다")
    fclass = (fm.get("failure_class") or "").strip()
    one = (line or _one_line(fm)).replace("|", "/")
    qrow = (f"| {fid} | {fm.get('date') or ''} | `{fm.get('class') or ''}` | {fclass} | {one} | "
            f"{fm.get('detector') or ''} | {fm.get('status') or ''} | [{fid}](entries/{dst_name}) |")
    hit = [n for n, cls in _class_rows(lines, c) if cls == fclass]
    ops = []                                   # (줄 번호, 바꿀 줄 | None, 넣을 줄 | None)
    if hit:
        cells = _row_cells(lines[hit[0]])
        cells[1] = f" {cells[1].strip()} · {fid} " if cells[1].strip() else f" {fid} "
        if len(cells) > 2 and cells[2].strip().isdigit():
            cells[2] = f" {int(cells[2]) + 1} "
        ops.append((hit[0], "|" + "|".join(cells) + "|", None))
    else:
        ops.append((c[1], None, f"| `{fclass}` | {fid} | {2 if recur else 1} | {(class_note or one).replace('|', '/')} |"))
    ops.append((q[1], None, qrow))
    for n, repl, ins in sorted(ops, key=lambda o: -o[0]):   # 뒤 자리부터 — 앞 자리 삽입이 뒤 번호를 밀지 않는다
        if repl is not None:
            lines[n] = repl
        else:
            lines.insert(n, ins)
    return "\n".join(lines)


def _with_key(body: str, key: str, value: str) -> str:
    """frontmatter 닫는 `---` 앞에 `key: value` 한 줄(키가 없을 때) · 있으면 첫 키 줄 값을 바꾼다 — 키 줄 위치는 공용 판독기가 읽는다."""
    lines = body.split("\n")
    hit = [n for k, _, n in fz_readers.frontmatter_pairs(body) if k == key]
    if hit:
        lines[hit[0] - 1] = f"{key}: {value}"
        return "\n".join(lines)
    cut = fz_readers.frontmatter_close(body)[0]
    return f"{body[:cut]}{key}: {value}\n{body[cut:]}"


def new_entry(root: pathlib.Path, slug: str, src: pathlib.Path, env=None, projects_root=None, claude=None, timeout=None,
              recur=None, new_class=False, line=None, class_note=None) -> int:
    """`--new-entry ROOT --slug S --from FILE` — 잠금 아래에서 다음 ID 를 재고 그 ID 로 엔트리를 쓴다(F-398).

    다음 ID = entries · .archive 의 F-NNN 최대 + 1(`INDEX.md` § 다음 ID 의 측정과 같다). frontmatter `id:` 와 첫 H1 머리의
    자리표시(`F-NNN` · 옛 `F-000`)만 그 ID 로 바꾼다(F-834 · `_id_slots`). frontmatter 에 `observed_with:` 가 없으면 한 줄을 채운다
    (⑥ · env · projects_root · claude · timeout 은 그 판독의 인자 — None 이면 모듈 기본값 OBSERVED_* · CC_VERSION_TIMEOUT).
    ⛔ 정리 도구가 잠금을 쥐고 있으면(`--with-lock` 아래 정리) 상한까지 기다린 뒤 **아무것도 쓰지 않고** UNRUN — 정리 중 기록이
       그 단계 차이에 섞이지 않는다. 잴 때와 쓸 때 사이에 다른 협조 writer 가 끼지 않는다.
    ⛔ 번호(F-1035): 잰 번호를 잠금 밖 writer 가 다른 slug 로 이미 썼으면 다음 번호로 넘어간다 · 파일은 `os.link`(있으면 실패 = O_EXCL)로
       만든다 — 기존 파일 바이트는 건드리지 않는다.
    ⛔ INDEX 두 표(F-1035): 같은 잠금 안에서 `## 대기열` 행과 `## failure_class 목록` 행을 넣는다. 유형 표와 겹치면(`_index_check`)
       `--recur F-x`(같은 유형에 붙임 · recurs_of 를 채운다) · `--new-class`(새 행) 중 하나가 없으면 REJECT. INDEX 쓰기가 실패하면
       방금 쓴 엔트리를 지운다 — 재실행이 같은 번호를 쓴다. INDEX.md 가 없으면 엔트리만 쓰고 그 사실을 찍는다.
    """
    if not NEW_SLUG.match(slug or ""):
        log(f"REJECT: --slug 는 소문자 · 숫자 · '-' 의 kebab 이다 (받음: {slug!r})")
        return REJECT
    try:
        body = src.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as e:
        log(f"UNRUN: --from 파일을 읽지 못했다 — {src}: {e}")
        return UNRUN
    entries, archive = root / "entries", root / ".archive"
    if not entries.is_dir():
        log(f"UNRUN: entries 디렉토리 없음 — {entries}")
        return UNRUN
    # 유입 제어(README §0 · §4) — 출구(조건 · 기한 · 소유자)가 없는 본문은 쓰지 않는다. 출구 정의는 위생 검사 한 곳(`exit_gaps`)
    try:        # 적재 · 계약 확인만 — 판정 계산은 이 경계 밖이다(계산 결함은 트레이스백으로 드러난다)
        hyg = _hygiene_module()
        st = hyg._stale_module()
        days = st.DEFAULT_DAYS
        if not (isinstance(days, int) and callable(getattr(hyg, "exit_gaps", None)) and callable(getattr(st, "deadline_of", None))):
            raise AttributeError("정수 DEFAULT_DAYS · exit_gaps · deadline_of 가 없다")
    except Exception as e:  # noqa: BLE001 — 판정기 두 모듈의 적재 · 계약 실패(환경)는 판정 불가다 — 판정 없이 쓰지 않는다
        log(f"UNRUN: 출구 판정기를 읽지 못했다 — {type(e).__name__}: {e} (아무것도 쓰지 않았다)")
        return UNRUN
    gaps, _, _ = hyg.exit_gaps(body, st, days)
    if gaps:
        log(f"REJECT: 출구 정의(README §0)를 어긴 본문 — 빠진 요소: {' · '.join(gaps)} (아무것도 쓰지 않았다 · README §4 exit_condition)")
        return REJECT
    ex = (fz_readers.frontmatter(body) or {}).get("exit_condition") or ""
    if not (hyg.REPAIR_EXIT.match(ex) or hyg.JUDGE_EXIT.match(ex) or hyg.OBSERVE_EXIT.match(ex)):
        log("REJECT: 출구 종류가 없다 — exit_condition 을 `반영:`(수리) · `판별 …`(바꾸지 않는다) · `관측:`(관찰 창) 중 하나로 시작한다(README §4 · 아무것도 쓰지 않았다)")
        return REJECT
    _, why = _id_slots(body)
    if why:
        log(f"REJECT: ID 자리표시(F-834) — {why} (아무것도 쓰지 않았다)")
        return REJECT
    own = (fz_readers.frontmatter(body) or {}).get("owner")
    if own is not None and not hyg.owner_ok(own):
        log(f"REJECT: owner `{own}` 는 표 밖 값이다 — {hyg.OWNER_HELP} (아무것도 쓰지 않았다 · S3)")
        return REJECT
    ax = (fz_readers.frontmatter(body) or {}).get("axis")
    if ax and ax not in hyg.AXES:             # 쓴 뒤에 재면 한 건이 남아 다음 엔트리와 출하 대조까지 --strict 위반을 물려받는다(F-1315)
        log(f"REJECT: axis `{ax}` 는 정규 목록 밖이다 — {' · '.join(sorted(hyg.AXES))} 중 하나 (아무것도 쓰지 않았다)")
        return REJECT
    body = _with_observed(body, env, projects_root, claude, timeout)   # 검증 뒤 · 잠금 전 — `claude --version` 상한을 잠금 안에서 기다리지 않는다
    slots, _ = _id_slots(body)                # observed_with 줄이 frontmatter 끝에 들어가 H1 자리가 밀렸다 — 다시 잰다
    idx = root / INDEX_NAME
    with registry_lock(root) as held:
        if not held:
            return UNRUN
        fm = fz_readers.frontmatter(body) or {}
        has_idx, why, skip = _index_check(root, idx, fm, recur, new_class)
        if why:
            log(f"REJECT: {why} (아무것도 쓰지 않았다 · F-1035)")
            return REJECT
        if recur and not fm.get("recurs_of"):
            body = _with_key(body, "recurs_of", recur)
            slots, _ = _id_slots(body)        # recurs_of 줄이 frontmatter 끝에 들어가 H1 자리가 밀렸다
        taken = {int(m.group(1)) for d in (entries, archive) if d.is_dir()
                 for q in d.iterdir() if q.suffix == ".md" for m in [NUM_OF.match(q.name)] if m}
        n, dst = max(taken, default=0) + 1, None
        for _ in range(64):
            while n in taken:
                n += 1
            fid = f"F-{n:03d}"
            _test_hook("new-entry-number", idx)
            if any(q.name.startswith(fid + "-") for d in (entries, archive) if d.is_dir() for q in d.iterdir()):
                taken.add(n)                  # 잠금 밖 writer 가 이 번호를 다른 slug 로 썼다 — 다음 번호
                continue
            cand, tmp = entries / f"{fid}-{slug}.md", entries / f".{fid}-{slug}.md.tmp"
            text = body
            for a, b in reversed(slots):      # 뒤 자리부터 — 앞 자리 길이가 바뀌어도 뒤 자리 위치가 밀리지 않는다
                text = text[:a] + fid + text[b:]
            tmp.write_text(text, encoding="utf-8")
            try:
                os.link(tmp, cand)            # 있으면 실패(O_EXCL) — 덮지 않는다
                dst = cand
            except FileExistsError:
                taken.add(n)
                continue
            finally:
                tmp.unlink()
            break
        if dst is None:
            log("UNRUN: 번호 64개를 시도했는데 모두 이미 있다 — 아무것도 쓰지 않았다")
            return UNRUN
        if has_idx:
            itmp = idx.with_name(idx.name + ".tmp")
            try:
                _test_hook("index-add", idx)
                new_text = _index_with_rows(idx.read_text(encoding="utf-8"), fid, fm, line, dst.name, class_note, recur)
                with open(itmp, "w", encoding="utf-8", newline="") as f:
                    f.write(new_text)
                shutil.copymode(idx, itmp)
                os.replace(itmp, idx)
            except (OSError, ValueError, UnicodeDecodeError) as e:
                with contextlib.suppress(OSError):
                    itmp.unlink(missing_ok=True)
                dst.unlink()
                log(f"UNRUN: {INDEX_NAME} 행을 쓰지 못했다 — {type(e).__name__}: {e} · 방금 쓴 {dst.name} 을 지웠다(재실행이 같은 번호를 쓴다)")
                return UNRUN
    if has_idx:
        print(f"새 엔트리 {fid}: entries/{dst.name} · {INDEX_NAME} 대기열 +1행 · 유형 표 {('붙임 ' + recur) if recur else '새 행'}")
    else:
        print(f"새 엔트리 {fid}: entries/{dst.name} — NOTE: {skip} · 대기열 · 유형 표 행을 쓰지 않았다(README §4 · 위생 검사 --strict 가 미등재로 센다)")
    return OK


def reobserve(root: pathlib.Path, fid: str, src: pathlib.Path, today=None) -> int:
    """`--reobserve F-x --root ROOT --from FILE` — 엔트리 끝에 `## 재관측 <k> — <날짜>` 절(k = 기존 재관측 절 수 + 1)과 FILE 내용을 붙이고
    frontmatter `last_observed:` 를 그 날짜로 쓴다(F-1035). 잠금 안 · `.tmp` → replace. 배출된 ID 는 REJECT(새 엔트리 + --recur)."""
    if not ID.match(fid or ""):
        log(f"REJECT: --reobserve 는 F-NNN 이다 (받음: {fid!r})")
        return REJECT
    try:
        add = src.read_text(encoding="utf-8").strip()
    except (OSError, UnicodeDecodeError) as e:
        log(f"UNRUN: --from 파일을 읽지 못했다 — {src}: {e}")
        return UNRUN
    entries = root / "entries"
    if not entries.is_dir():
        log(f"UNRUN: entries 디렉토리 없음 — {entries}")
        return UNRUN
    day = today or time.strftime("%Y-%m-%d")
    with registry_lock(root) as held:
        if not held:
            return UNRUN
        hits = [q for q in sorted(entries.iterdir()) if q.suffix == ".md" and q.stem.startswith(fid + "-")]
        if len(hits) != 1:
            log(f"REJECT: entries 에 {fid} 가 {len(hits)}개다 — 배출됐으면 새 엔트리 + --recur {fid} (아무것도 쓰지 않았다)")
            return REJECT
        p = hits[0]
        text = p.read_text(encoding="utf-8")
        if not fz_readers.split_frontmatter(text):
            log(f"REJECT: {p.name} 에 frontmatter 가 없다 — last_observed 를 쓸 자리가 없다")
            return REJECT
        k = len(re.findall(r"^#{2,3}\s*재관측\b", text, re.M)) + 1
        text = _with_key(text, "last_observed", day).rstrip("\n") + f"\n\n## 재관측 {k} — {day}\n\n{add}\n"
        tmp = p.with_name(f".{p.name}.tmp")
        tmp.write_text(text, encoding="utf-8")
        os.replace(tmp, p)
    print(f"재관측 {fid}: §재관측 {k} · last_observed {day} — entries/{p.name}")
    return OK


def with_lock(root: pathlib.Path, cmd: list) -> int:
    """`--with-lock ROOT -- 명령…` — 레지스트리 잠금을 쥔 채 명령을 돌리고 그 exit 를 돌려준다.

    자식은 `FZ_REGISTRY_LOCKED=1` 과 잠금 fd(`FZ_REGISTRY_LOCK_FD` · pass_fds)를 받는다 — 자식이 이 스크립트의
    쓰기(배출 · 처분)를 부르면 같은 잠금을 이어 쓴다. ⛔ 잠금을 못 잡으면 명령을 돌리지 않고 UNRUN.
    """
    if not cmd:
        log("UNRUN: --with-lock ROOT -- 명령 … 의 명령이 없다")
        return UNRUN
    if not (root / "entries").is_dir():
        log(f"UNRUN: entries 디렉토리 없음 — {root / 'entries'} (명령을 돌리지 않았다)")
        return UNRUN
    with registry_lock(root, want_fd=True) as (held, fd):
        if not held:
            return UNRUN
        env = dict(os.environ, **{LOCKED_ENV: "1", LOCK_FD_ENV: str(fd)})
        try:
            return subprocess.run(cmd, env=env, pass_fds=(fd,)).returncode
        except OSError as e:
            log(f"UNRUN: 명령을 실행하지 못했다 — {e}")
            return UNRUN


def prune_index(root: pathlib.Path, keep=frozenset()):
    """`--prune-index ROOT` — archive 에 있는 slug **전부**의 INDEX 대기열 행을 0 으로 다시 계산한다(일괄 정리).

    맡는 것: INDEX 를 지우기 전의 배출분 · 중단된 정리. 수동 기각·흡수는 `entries/` 에서 지우므로(archive 없음)
    대상이 아니다 — 그 행은 손으로 지운다(레지스트리 README §1).
    keep: 지우지 않을 ID 또는 full slug(결정 대기 엔트리처럼 행을 남겨야 하는 것).
    ⛔ INDEX.md 만 바꾼다 — manifest·APPLIED·엔트리는 건드리지 않는다.
    ⛔ 이 명령의 일이 INDEX 뿐이라 INDEX 가 없으면 UNRUN 이다(배출의 NOTE 와 다르다 — 잘못된 루트 의심).
    """
    if not (root / "entries").is_dir():
        log(f"UNRUN: entries 디렉토리 없음 — {root / 'entries'} (레지스트리 루트가 아니다)")
        return UNRUN
    if not (root / INDEX_NAME).is_file():
        log(f"UNRUN: {INDEX_NAME} 없음 — {root / INDEX_NAME} (정리할 대상이 없다 · 루트 확인)")
        return UNRUN
    with registry_lock(root) as held:
        if not held:
            return UNRUN
        arc = archive_slugs(root / ".archive")
        kept = sorted(s for s in arc if s in keep or (SLUG.match(s) and SLUG.match(s).group(1) in keep))
        # ⛔ archive 와 하나도 맞지 않는 keep 토큰(오타 · 형식 틀림)은 남기려던 행을 지운다 — 바꾸기 전에 멈춘다
        hit = set(kept) | {SLUG.match(s).group(1) for s in kept if SLUG.match(s)}
        miss = sorted(k for k in keep if k not in hit)
        if miss:
            log(f"UNRUN: --keep 토큰이 archive 의 어느 엔트리와도 맞지 않는다 — {', '.join(miss)} "
                "(ID F-NNN 또는 full slug · 아무것도 바꾸지 않았다)")
            return UNRUN
        for s in kept:
            print(f"  keep   {s} (지우지 않는다)")
        gone = {SLUG.match(s).group(1) for s in arc - set(kept) if SLUG.match(s)}
        return index_sync(root, arc - set(kept), gone_ids=gone)


def index_residual(root: pathlib.Path, slugs):
    """읽기 전용 — slugs 중 entries 에 없는 것의 INDEX 대기열 행이 남았는가. 반환 (잔존 [(slug, 줄)], WARN, 대조 불가 사유)."""
    idx = root / INDEX_NAME
    if not idx.is_file():
        return [], [], f"{INDEX_NAME} 없음 ({idx})"
    try:
        live, live_ids = _live(root)
        targets = {s for s in slugs if SLUG.match(s)} - live
        _, residual, warns = _index_plan(idx.read_text(encoding="utf-8"), targets, live_ids)
    except (OSError, UnicodeDecodeError, AttributeError) as e:
        return [], [], f"{INDEX_NAME} 대기열 행을 판정하지 못했다 — {type(e).__name__}: {e}"
    return residual, warns, None


def audit(root: pathlib.Path, mani_path: pathlib.Path):
    """A3 verify — manifest 의 배출 ID 집합이 APPLIED 에 전건 있는지 대조 + 배출분·archive 의 INDEX 대기열 잔존 대조.

    ⛔ INDEX 잔존은 **보고만** 하고 exit 를 바꾸지 않는다 — INDEX 를 지우기 전의 배출분(레거시)이 남아
       있어서 여기서 거부하면 일괄 정리(`--prune-index`) 전의 레지스트리가 감사를 통과하지 못한다.
       고아 행을 위반으로 세는 것은 위생 검사 쪽이다.
    """
    if not mani_path.is_file():
        log(f"UNRUN: manifest 없음 — {mani_path}")
        return UNRUN
    try:
        hist = json.loads(mani_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        log(f"UNRUN: manifest 파싱 실패 — {e}")
        return UNRUN
    # ⛔ pending 레코드는 **중단 증거**다 — 빼고 세면 WAL 에 흔적이 있는데도 감사가 통과한다
    #    [외부: fz-gpt validate r3].
    pending = [r for r in hist if r.get("state") == "pending"]
    want = {s for rec in hist for s in rec.get("ejected", [])}
    want |= {s for rec in pending for s in rec.get("planned", [])}
    if not want:
        log("UNRUN: manifest 에 배출 기록이 0건 — 측정 실패를 먼저 의심한다")
        return UNRUN
    # ⛔ eject 와 **같은 식별 규칙**을 쓴다. 이전 판은 여기서 full slug 를 번호로 축약해
    #    APPLIED=F-032-one · manifest=F-032-two 가 누락 0 으로 통과했다 [외부: fz-gpt validate #3].
    ap_slugs, ap_nums = applied_records(root / "APPLIED.md")
    arc = archive_slugs(root / ".archive")
    missing = [s for s in sorted(want) if ejected_slug(s, ap_slugs, ap_nums, arc) != s]
    arch_missing = [s for s in sorted(want) if not (root / ".archive" / f"{s}.md").is_file()]
    print(f"manifest 배출 {len(want)} · APPLIED 누락 {len(missing)} · archive 누락 {len(arch_missing)}"
          + (f" · ⛔ 미완료(pending) 레코드 {len(pending)}건" if pending else ""))
    for s in missing:
        print(f"  APPLIED 누락  {s}")
    for s in arch_missing:
        print(f"  archive 누락  {s}")
    for r in pending:
        print(f"  미완료 레코드  {r.get('version', '?')} planned={r.get('planned', [])}")
    residual, warns, why = index_residual(root, want | arc)
    if why:
        print(f"NOTE: INDEX 잔존 대조 생략 — {why}")
    else:
        print(f"INDEX 잔존 {len(residual)} (배출분·archive slug 의 대기열 행)")
        for slug, _ in residual:
            print(f"  INDEX 잔존  {slug}")
        for w in warns:
            print(f"  WARN   {w}")
        if residual:
            print(f"    → `--prune-index {root}` 가 지운다 (⛔ 잔존은 대장 대조의 exit 를 바꾸지 않는다 — 고아 판정은 `--audit` 의 위생 검사)")
    return REJECT if (missing or arch_missing or pending) else OK


def audit_cli(root: pathlib.Path, mani_path: pathlib.Path):
    """`--audit ROOT` — 대장 대조(`audit`) 뒤 같은 ROOT 에 위생 검사 기본 모드(`check_findings_hygiene.check`)를 돌린다.

    실 레지스트리 소비자(SC-3 · G27): 릴리스마다 배출 뒤 이 진입점을 부른다. `audit()` 의 대조 규칙·self-test 는 그대로다.
    판정(위반 우선): 대조 거부 또는 위생 위반이 하나라도 있으면 1 · 아니고 어느 쪽이 UNRUN 이면 2 · 둘 다 통과면 0.
    ⛔ 위생 검사기를 읽지 못하거나 검사 중 예외가 나면 UNRUN 이다 — 통과로 읽지 않고, traceback 으로 죽지도 않는다.
       모듈은 대장 대조보다 **먼저** 읽는다 — 대조의 INDEX 잔존 판정도 같은 모듈(`_queue_row`)을 쓰므로, 뒤에서 읽으면
       적재 실패가 대조 단계의 traceback 으로 새어 나간다.
    """
    try:
        hmod = _hygiene_module()
    except Exception as e:      # noqa: BLE001 — 적재 실패 = 판정 불가 — 대장 대조도 이 모듈에 기대므로 돌리지 않는다
        print(f"UNRUN: 위생 검사기를 읽지 못했다 — {type(e).__name__}: {e} (대장 대조도 돌리지 않았다)")
        print(f"AUDIT: 대장 대조 미실행 · 위생 검사 미실행 → exit {UNRUN}")
        return UNRUN
    rc = audit(root, mani_path)
    print("── 위생 검사 (check_findings_hygiene.py 기본 모드 · 같은 ROOT) ──")
    try:
        hy = hmod.check(root, False)
    except Exception as e:      # noqa: BLE001 — 모듈 고장·예상 밖 예외 = 판정 불가
        print(f"UNRUN: 위생 검사를 돌리지 못했다 — {type(e).__name__}: {e}")
        hy = UNRUN
    final = REJECT if REJECT in (rc, hy) else (UNRUN if UNRUN in (rc, hy) else OK)
    print(f"AUDIT: 대장 대조 exit {rc} · 위생 검사 exit {hy} → exit {final}")
    return final


def _fake_observed(base: pathlib.Path, model: str, version: str) -> dict:
    """self-test 가짜 — projects 루트(세션 대화록 1개 · assistant model) · `claude`(부른 argv 를 log 에 적고 판을 찍는다) · 세션 env."""
    sid = "selftest-session-0001"
    projects = base / "projects"
    (projects / "-selftest").mkdir(parents=True)
    (projects / "-selftest" / f"{sid}.jsonl").write_text(json.dumps({"type": "assistant", "message": {"model": model}}) + "\n",
                                                          encoding="utf-8")
    calls = base / "claude-calls.log"
    claude = base / "claude"
    claude.write_text(f'#!/bin/sh\necho "$0 $*" >> {shlex.quote(str(calls))}\necho "{version} (Claude Code)"\n', encoding="utf-8")
    claude.chmod(0o755)
    return {"env": {"CLAUDE_CODE_SESSION_ID": sid}, "projects": projects, "claude": claude, "calls": calls,
            "model": model, "version": version}


def self_test():
    """self-test 진입 — observed_with 판독 기본값(OBSERVED_*)을 가짜로 바꾸고 셀을 돌린 뒤 되돌린다(⑥).

    ⛔ 인자 없이 `new_entry` 를 부르는 셀도 `claude --version` 과 projects 루트를 읽는다 — 가짜가 기본이라야 실제 실행 파일 ·
       실제 대화록에 닿는 셀이 0 이다.
    """
    import tempfile
    g = globals()
    saved = {k: g[k] for k in ("OBSERVED_ENV", "OBSERVED_PROJECTS", "OBSERVED_CLAUDE")}
    with tempfile.TemporaryDirectory() as tmp:
        fake = _fake_observed(pathlib.Path(tmp), "selftest-default-model", "0.0.0-selftest-default")
        g.update(OBSERVED_ENV=fake["env"], OBSERVED_PROJECTS=str(fake["projects"]), OBSERVED_CLAUDE=str(fake["claude"]))
        try:
            return _self_test_cases(fake)
        finally:
            g.update(saved)


def _self_test_cases(fake: dict):
    """fixture — 정상·없는ID·이미배출·ID충돌거부·중단후재실행·산문언급·모호비skip
    + 중복토큰·충돌시전무이동·같은번호다른slug·빈Closes (뒤 4종 = fz-gpt review #1/#3/#8 회귀)
    + INDEX 대기열 행 정리·잠금·감사 잔존(index-* · prune-index-keep · lock-busy-unrun · audit-reports-index-residual)."""
    import tempfile

    passed, failed, cases = [], [], 0

    def mk(tmp, entries, applied_rows=""):
        root = pathlib.Path(tmp) / "reg"
        (root / "entries").mkdir(parents=True)
        for slug in entries:
            (root / "entries" / f"{slug}.md").write_text(f"# {slug}\n", encoding="utf-8")
        (root / "APPLIED.md").write_text("# APPLIED\n\n| 날짜 | ID | 노트 | 처리 |\n|---|---|---|---|\n" + applied_rows, encoding="utf-8")
        note = pathlib.Path(tmp) / "v9.9.9.md"
        return root, note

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

    def c_normal(tmp):
        root, note = mk(tmp, ["F-001-alpha", "F-002-beta"])
        note.write_text("# v9.9.9\n\nCloses: F-001-alpha, F-002-beta\n", encoding="utf-8")
        assert eject(root, note, "9.9.9", False) == OK, "정상 배출이 OK 가 아니다"
        assert (root / ".archive" / "F-001-alpha.md").is_file(), "archive 로 이동되지 않았다"
        assert not (root / "entries" / "F-001-alpha.md").exists(), "entries 에 남아 있다"
        assert "F-001" in (root / "APPLIED.md").read_text(encoding="utf-8"), "APPLIED 행이 없다"

    def c_absent(tmp):
        root, note = mk(tmp, ["F-001-alpha"])
        note.write_text("Closes: F-999\n", encoding="utf-8")
        assert eject(root, note, "9.9.9", False) == REJECT, "없는 ID 가 거부되지 않았다"
        assert (root / "entries" / "F-001-alpha.md").is_file(), "거부인데 다른 엔트리가 움직였다"

    def c_already(tmp):
        root, note = mk(tmp, ["F-001-alpha"], "| 2026-01-01 | F-002 | x | applied |\n")
        note.write_text("Closes: F-002, F-001-alpha\n", encoding="utf-8")
        assert eject(root, note, "9.9.9", False) == OK, "이미 배출분 skip 이 OK 가 아니다"
        assert (root / ".archive" / "F-001-alpha.md").is_file(), "나머지가 배출되지 않았다"

    def c_ambiguous(tmp):
        root, note = mk(tmp, ["F-032-one", "F-032-two"])
        note.write_text("Closes: F-032\n", encoding="utf-8")
        assert eject(root, note, "9.9.9", False) == REJECT, "모호한 ID 가 거부되지 않았다"
        assert (root / "entries" / "F-032-one.md").is_file(), "거부인데 이동됐다"

    def c_rerun(tmp):
        root, note = mk(tmp, ["F-001-alpha"])
        note.write_text("Closes: F-001-alpha\n", encoding="utf-8")
        assert eject(root, note, "9.9.9", False) == OK, "1회차가 실패했다"
        assert eject(root, note, "9.9.9", False) == OK, "재실행이 실패했다 (멱등이어야 한다)"
        assert len(list((root / ".archive").glob("*.md"))) == 1, "재실행이 중복 이동했다"
        assert audit(root, root / MANI_NAME) == OK, "audit 이 통과하지 않았다"
        # ⛔ 무변화 재실행이 manifest 를 불리면 안 된다
        hist = json.loads((root / MANI_NAME).read_text(encoding="utf-8"))
        assert len(hist) == 1, f"⛔ 재실행이 빈 레코드를 쌓았다 ({len(hist)}개)"
        assert (root / "APPLIED.md").read_text(encoding="utf-8").count("F-001-alpha") == 1, \
            "재실행이 대장에 중복 기록했다"

    def c_prose_not_row(tmp):
        """⛔ 회귀: APPLIED **산문** 속 ID 언급은 배출 기록이 아니다 (실측 오탐).

        ⛔ 대상을 entries 에 두면 resolve 가 성공해 skip 분기에 닿지 않는다 — 이전 판이 그래서
        헛돌았다. 분기를 타려면 대상이 **없어야** 하고, 그때 산문 언급만으로 skip 되면 안 된다
        (없는 ID 를 '이미 배출됨' 으로 통과시키는 것이므로 거부가 맞다).
        """
        root, note = mk(tmp, ["F-900-unrelated"])
        ap = root / "APPLIED.md"
        ap.write_text(ap.read_text(encoding="utf-8") + "\n- 주의: F-077 이 지적한 홀이 재발했다 (산문 언급)\n", encoding="utf-8")
        note.write_text("Closes: F-077\n", encoding="utf-8")
        rc = eject(root, note, "9.9.9", False)
        assert rc == REJECT, f"⛔ 산문 언급을 배출 기록으로 읽어 skip 했다 (rc={rc})"

    def c_ambiguous_not_skipped(tmp):
        """⛔ 회귀: 모호한 ID 는 대장에 같은 번호가 있어도 거부해야 한다."""
        root, note = mk(tmp, ["F-032-one", "F-032-two"],
                        "| 2026-01-01 | F-032 | x | applied |\n")
        note.write_text("Closes: F-032\n", encoding="utf-8")
        assert eject(root, note, "9.9.9", False) == REJECT, "모호한 ID 가 skip 으로 통과했다"
        assert (root / "entries" / "F-032-one.md").is_file(), "거부인데 이동됐다"

    def c_duplicate_token(tmp):
        """⛔ 회귀: 같은 엔트리를 두 토큰으로 가리켜도 한 번만 이동해야 한다 [외부: fz-gpt review #1]."""
        root, note = mk(tmp, ["F-050-dup"])
        note.write_text("Closes: F-050-dup, F-050-dup, F-050\n", encoding="utf-8")
        rc = eject(root, note, "9.9.9", False)
        # ⛔ 반환 코드를 본다 — 중복 제거가 없으면 두 번째 이동이 OSError 로 터져 REJECT 가 된다.
        #    파일·행 상태만 보던 이전 판은 그 오류가 OK 로 삼켜져 헛돌았다 [외부: fz-gpt validate #1].
        assert rc == OK, f"중복 토큰 처리가 실패했다 (rc={rc})"
        assert (root / ".archive" / "F-050-dup.md").is_file(), "이동되지 않았다"
        rows = [l for l in (root / "APPLIED.md").read_text(encoding="utf-8").splitlines()
                if "F-050-dup" in l]
        assert len(rows) == 1, f"대장에 중복 행이 {len(rows)}개 쌓였다"

    def c_conflict_no_partial_move(tmp):
        """⛔ 회귀: 뒤쪽 토큰이 충돌하면 **앞쪽도 이동하지 않아야** 한다 (원자성) [외부: fz-gpt review #1]."""
        root, note = mk(tmp, ["F-060-first", "F-061-second"])
        (root / ".archive").mkdir()
        (root / ".archive" / "F-061-second.md").write_text("선점\n", encoding="utf-8")
        note.write_text("Closes: F-060-first, F-061-second\n", encoding="utf-8")
        assert eject(root, note, "9.9.9", False) == REJECT, "충돌인데 거부하지 않았다"
        assert (root / "entries" / "F-060-first.md").is_file(), \
            "⛔ 앞 파일이 이미 이동했다 — 대장 기록 없이 절반만 배출된 상태"

    def c_same_number_other_slug(tmp):
        """⛔ 회귀: 대장에 F-070-one 이 있어도 F-070-two 는 skip 되면 안 된다 [외부: fz-gpt review #3].

        ⛔ 이전 판은 `F-070-two` 를 **entries 에 둬서** resolve 가 성공했고, 그래서 NOT_FOUND
        skip 분기에 애초에 들어가지 않았다 — 구판 로직을 복원해도 통과하는 헛돌이였다
        [외부: fz-gpt validate #3]. 분기에 닿으려면 대상이 entries 에 **없어야** 한다.
        """
        root, note = mk(tmp, ["F-900-unrelated"], "| 2026-01-01 | F-070-one | x | applied |\n")
        note.write_text("Closes: F-070-two\n", encoding="utf-8")
        rc = eject(root, note, "9.9.9", False)
        assert rc == REJECT, \
            f"⛔ 같은 번호의 다른 slug 를 '이미 배출됨' 으로 착각해 skip 했다 (rc={rc}, REJECT 여야 한다)"

    def c_closes_newline_not_eaten(tmp):
        """⛔ 회귀: 빈 `Closes:` 다음 줄의 제목을 토큰으로 읽으면 안 된다 [외부: fz-gpt review #8]."""
        root, note = mk(tmp, ["F-080-x"])
        note.write_text("Closes:\n\n## 변경 요약\n", encoding="utf-8")
        rc = eject(root, note, "9.9.9", False)
        assert rc == UNRUN, f"빈 선언인데 rc={rc} (UNRUN 이어야 한다)"
        assert (root / "entries" / "F-080-x.md").is_file(), "빈 선언인데 엔트리가 움직였다"

    def c_bold_id_in_ledger(tmp):
        """⛔ 회귀: 대장 ID 가 `**F-002**` 로 굵게 적힌 행도 배출 기록으로 읽어야 한다 (실재 1건).

        ⛔ 판정 조건에 주의 — 대장 기록은 **엔트리가 이미 없을 때만** skip 근거다. 파일이 살아 있으면
        같은 번호를 재사용한 새 발견이므로 배출이 맞다(번호 재사용은 위생 검사의 축이다).
        따라서 굵은 ID 파싱은 이 NOT_FOUND 경로에서만 관측된다.
        """
        root, note = mk(tmp, ["F-900-other"], "| 2026-08-24 | **F-002** | `x` | 설명 | `applied` | 비고 |\n")
        note.write_text("Closes: F-002\n", encoding="utf-8")
        rc = eject(root, note, "9.9.9", False)
        assert rc == OK, f"⛔ 굵은 ID 를 못 읽어 '없는 ID' 로 거부했다 (rc={rc})"
        assert (root / "entries" / "F-900-other.md").is_file(), "무관한 엔트리가 움직였다"

    def c_note_cell_mention_not_record(tmp):
        """⛔ 회귀: **비고 칸**에 언급된 ID 는 배출 기록이 아니다 (실재 3행이 이 형태)."""
        root, note = mk(tmp, ["F-900-unrelated"],
                        "| 2026-08-24 | F-002 | `x` | 설명 | `applied` | 참고: F-300 도 같은 축이다 |\n")
        note.write_text("Closes: F-300\n", encoding="utf-8")
        rc = eject(root, note, "9.9.9", False)
        # ⛔ 대상을 entries 에 두면 skip 분기에 닿지 않는다(이전 판 헛돌이). 없는 상태로 둬야
        #    "비고 칸 언급을 배출 기록으로 읽는가" 를 실제로 잰다 [외부: fz-gpt validate].
        assert rc == REJECT, f"⛔ 비고 칸 언급을 배출 기록으로 읽어 skip 했다 (rc={rc})"

    def c_partial_move_not_ok(tmp):
        """⛔ 회귀: 이동 도중 실패하면 **성공을 반환하지 않는다** [외부: fz-gpt validate #1]."""
        root, note = mk(tmp, ["F-410-first", "F-411-second"])
        note.write_text("Closes: F-410-first, F-411-second\n", encoding="utf-8")
        real_move, calls = shutil.move, {"n": 0}

        def flaky(src, dst):
            calls["n"] += 1
            if calls["n"] == 2:
                raise OSError("주입된 이동 실패")
            return real_move(src, dst)

        shutil.move = flaky
        try:
            rc = eject(root, note, "9.9.9", False)
        finally:
            shutil.move = real_move
        assert calls["n"] == 2, f"이동이 2회 시도되지 않았다 ({calls['n']}회)"
        assert rc == REJECT, f"⛔ 절반만 배출했는데 rc={rc} — 성공으로 삼켰다"
        assert "F-410-first" in (root / "APPLIED.md").read_text(encoding="utf-8"), \
            "이동한 건이 대장에 없다 — 복구 불가 상태"

    def c_corrupt_manifest_rejects_before_move(tmp):
        """⛔ 회귀: 손상된 manifest 는 **이동 전에** 걸러야 한다 [외부: fz-gpt validate #1]."""
        root, note = mk(tmp, ["F-420-x"])
        (root / ".eject-manifest.json").write_text("{ 이건 JSON 이 아니다", encoding="utf-8")
        note.write_text("Closes: F-420-x\n", encoding="utf-8")
        rc = eject(root, note, "9.9.9", False)
        assert rc == REJECT, f"손상 manifest 인데 rc={rc}"
        assert (root / "entries" / "F-420-x.md").is_file(), \
            "⛔ manifest 를 이동 뒤에 읽어서 기록 없는 배출이 남았다"

    def c_audit_detects_slug_mismatch(tmp):
        """⛔ 회귀: audit 이 full slug 를 번호로 축약하면 안 된다 [외부: fz-gpt validate #3]."""
        root, _ = mk(tmp, [], "| 2026-01-01 | F-032-one | x | applied |\n")
        (root / ".archive").mkdir()
        (root / ".archive" / "F-032-two.md").write_text("x\n", encoding="utf-8")
        mani = root / ".eject-manifest.json"
        mani.write_text(json.dumps([{"version": "1", "ejected": ["F-032-two"]}]), encoding="utf-8")
        rc = audit(root, mani)
        assert rc == REJECT, \
            f"⛔ APPLIED=F-032-one 인데 manifest=F-032-two 를 누락 0 으로 통과시켰다 (rc={rc})"

    def c_malformed_token_rejected(tmp):
        """⛔ 회귀: slug 도 ID 도 아닌 토큰은 거부한다 — 조용히 넘기면 오타가 무시된다."""
        root, note = mk(tmp, ["F-430-x"])
        note.write_text("Closes: F-430-x, 오타난토큰\n", encoding="utf-8")
        rc = eject(root, note, "9.9.9", False)
        assert rc == REJECT, f"형식 오류 토큰인데 rc={rc}"
        assert (root / "entries" / "F-430-x.md").is_file(), "거부인데 정상 토큰이 이동했다"

    def c_recover_applied_write_failure(tmp):
        """⛔ 회귀: 이동은 됐는데 **대장 기록 전에** 끊겨도 재실행이 복구한다 [외부: fz-gpt validate r2 #1]."""
        root, note = mk(tmp, ["F-500-a", "F-501-b"])
        note.write_text("Closes: F-500-a, F-501-b\n", encoding="utf-8")
        real_open = pathlib.Path.open

        def boom(self, *a, **k):
            if self.name == "APPLIED.md" and "a" in (a[0] if a else k.get("mode", "r")):
                raise OSError("주입: 대장 기록 실패")
            return real_open(self, *a, **k)

        pathlib.Path.open = boom
        try:
            try:
                eject(root, note, "9.9.9", False)
            except OSError:
                pass                      # 기록 단계에서 터진 상태를 만든다
        finally:
            pathlib.Path.open = real_open
        assert (root / ".archive" / "F-500-a.md").is_file(), "이동 자체가 안 됐다 — 전제 불성립"
        ap_before = (root / "APPLIED.md").read_text(encoding="utf-8")
        assert "F-500-a" not in ap_before, "대장에 이미 적혔다 — 전제 불성립"

        rc = eject(root, note, "9.9.9", False)      # 재실행 = 복구
        ap = (root / "APPLIED.md").read_text(encoding="utf-8")
        assert "F-500-a" in ap and "F-501-b" in ap, \
            "⛔ 중단된 배출이 대장에 복구되지 않았다 (파일만 archive 에 남는 고아 상태)"
        assert rc == OK, f"복구 후 재실행이 실패했다 (rc={rc})"
        assert audit(root, root / MANI_NAME) == OK, "복구 후 audit 이 통과하지 않았다"

    def c_manifest_atomic_no_truncation(tmp):
        """⛔ 회귀: manifest 쓰기가 **중간에 잘려도** 기존 이력이 손상되지 않는다 (원자 교체).

        ⛔ `os.replace` 실패를 주입하던 이전 판은 헛돌았다 — 직접 쓰기 판에는 `os.replace` 가
        아예 없어 주입이 발동하지 않는다. **잘림 자체**를 주입해야 두 판이 갈린다.
        """
        root, note = mk(tmp, ["F-510-a"])
        note.write_text("Closes: F-510-a\n", encoding="utf-8")
        mani = root / MANI_NAME
        mani.write_text(json.dumps([{"version": "old", "note": "n", "ejected": ["F-000-x"], "state": "done"}]),
                        encoding="utf-8")
        real_write = pathlib.Path.write_text

        def half(self, data, *a, **k):
            if MANI_NAME in self.name:            # manifest 본체와 .tmp 모두
                real_write(self, data[: len(data) // 2], *a, **k)
                raise OSError("주입: 쓰기 중 끊김")
            return real_write(self, data, *a, **k)

        pathlib.Path.write_text = half
        try:
            try:
                eject(root, note, "9.9.9", False)
            except OSError:
                pass
        finally:
            pathlib.Path.write_text = real_write
        # ⛔ 원자 교체면 잘린 내용은 .tmp 에만 남고 본체는 그대로다
        try:
            hist = json.loads(mani.read_text(encoding="utf-8"))
        except json.JSONDecodeError as e:
            raise AssertionError(f"⛔ 쓰기 중단이 기존 manifest 를 손상시켰다 — {e}")
        assert isinstance(hist, list) and hist and hist[0].get("version") == "old", \
            f"⛔ 기존 이력이 사라졌다 — {hist}"

    def c_pending_record_written_before_move(tmp):
        """⛔ 회귀: 계획은 **이동 전에** 적혀야 복구가 가능하다 (선기록)."""
        root, note = mk(tmp, ["F-520-a"])
        note.write_text("Closes: F-520-a\n", encoding="utf-8")
        real_move, seen = shutil.move, {}

        def spy(src, dst):
            hist = json.loads((root / MANI_NAME).read_text(encoding="utf-8"))
            seen["pending"] = [r for r in hist if r.get("state") == "pending"]
            return real_move(src, dst)

        shutil.move = spy
        try:
            eject(root, note, "9.9.9", False)
        finally:
            shutil.move = real_move
        assert seen.get("pending"), "⛔ 이동 시점에 pending 레코드가 없다 — 중단되면 복구 불가"
        assert "F-520-a" in seen["pending"][0]["planned"], "계획이 기록되지 않았다"
        hist = json.loads((root / MANI_NAME).read_text(encoding="utf-8"))
        assert all(r.get("state") == "done" for r in hist), "완료 후에도 pending 이 남았다"

    def c_ejected_slug_boundaries(tmp):
        """⛔ 회귀: 식별 경계 — **번호 경로와 full slug 경로가 같은 답**을 내야 한다.

        판정은 번호별 archive 후보 수로 갈린다(0=레거시 · 1=그것 · 2+=판정 불가).
        전역 플래그로 하면 빈 디렉토리·비워진 archive 양쪽으로 다 틀린다
        [외부: fz-gpt validate r3·r4].
        """
        A, N = {"F-001-a", "F-001-b"}, {"F-001"}
        cases = [
            # (토큰, ap_slugs, ap_nums, arc, 기대)
            # 레거시 번호 행 + archive 후보 다건 → 두 경로 모두 판정 불가
            ("F-001",     set(), N,     A,            None),
            ("F-001-a",   set(), N,     A,            None),
            # 레거시 번호 행 + 후보 유일 → 두 경로 모두 그 slug
            ("F-001",     set(), N,     {"F-001-a"},  "F-001-a"),
            ("F-001-a",   set(), N,     {"F-001-a"},  "F-001-a"),
            # 레거시 번호 행 + 후보 0 (archive 이전 삭제) → 두 경로 모두 인정
            ("F-001",     set(), N,     set(),        "F-001"),
            ("F-001-a",   set(), N,     set(),        "F-001-a"),
            # 명시 full slug 행 + 후보 0 (배출 후 사람이 archive 를 비움) → 대장 기록을 존중
            ("F-002-x",   {"F-002-x"}, set(), set(),  "F-002-x"),
            # 명시 full slug 행인데 archive 후보가 **다른** slug → 불일치
            ("F-002-x",   {"F-002-x"}, set(), {"F-002-y"}, None),
            # 대장에 같은 번호 full slug 가 둘 → 모호
            ("F-032",     {"F-032-one", "F-032-two"}, set(), set(), None),
            # 대장에 없는 slug 는 배출 아님
            ("F-032-two", {"F-032-one"}, set(), {"F-032-two"}, None),
            ("오타",       {"F-001-a"},   set(), set(), None),
        ]
        bad = []
        for tok, aps, apn, arc, want in cases:
            got = ejected_slug(tok, aps, apn, arc)
            if got != want:
                bad.append(f"{tok} arc={sorted(arc)} → {got!r} 기대 {want!r}")
        assert not bad, "⛔ 식별 경계 불일치: " + " · ".join(bad)

    def c_legacy_skip_idempotent_across_runs(tmp):
        """⛔ 회귀: 레거시 번호 행 skip 이 **2회차에도** 같은 답이어야 한다.

        1회차가 빈 `.archive/` 를 만들면 `arc_known` 이 뒤집혀 같은 입력이 거부됐다
        (실측 rc 0 → 1, 멱등 파괴) [외부: fz-gpt validate r3].
        """
        root, note = mk(tmp, ["F-900-other"], "| 2026-01-01 | F-001 | x | applied |\n")
        note.write_text("Closes: F-001\n", encoding="utf-8")
        rc1 = eject(root, note, "9.9.9", False)
        rc2 = eject(root, note, "9.9.9", False)
        assert rc1 == OK and rc2 == OK, f"⛔ 같은 입력인데 1회차={rc1} 2회차={rc2} (멱등 파괴)"

    def c_reconcile_keeps_pending_when_unexplained(tmp):
        """⛔ 회귀: 복구를 **확인하지 못하면** pending 을 done 으로 덮지 않는다.

        덮으면 증거가 사라져 오류가 걷힌 뒤에도 영영 복구하지 못한다 [외부: fz-gpt validate r3].
        """
        root, note = mk(tmp, ["F-950-z"])
        (root / ".archive").mkdir()
        mani = root / MANI_NAME
        mani.write_text(json.dumps([{"version": "1", "note": "n",
                                     "planned": ["F-001-a"], "state": "pending", "ejected": []}]),
                        encoding="utf-8")
        note.write_text("Closes: F-950-z\n", encoding="utf-8")
        rc = eject(root, note, "9.9.9", False)
        hist = json.loads(mani.read_text(encoding="utf-8"))
        assert hist[0]["state"] == "pending", \
            "⛔ 설명하지 못한 중단을 done 으로 확정했다 — 복구 경로가 사라졌다"
        assert rc == REJECT, f"설명 안 된 중단 위에 새 배출을 얹었다 (rc={rc})"
        assert (root / "entries" / "F-950-z.md").is_file(), "거부인데 새 배출이 진행됐다"

    def c_reconcile_no_duplicate_across_pendings(tmp):
        """⛔ 회귀: 같은 slug 를 담은 pending 이 둘이면 대장에 **한 번만** 적는다."""
        root, note = mk(tmp, ["F-960-y"])
        (root / ".archive").mkdir()
        (root / ".archive" / "F-001-a.md").write_text("x\n", encoding="utf-8")
        mani = root / MANI_NAME
        rec = {"note": "n", "planned": ["F-001-a"], "state": "pending", "ejected": []}
        mani.write_text(json.dumps([dict(rec, version="1"), dict(rec, version="2")]), encoding="utf-8")
        note.write_text("Closes: F-960-y\n", encoding="utf-8")
        eject(root, note, "9.9.9", False)
        cnt = (root / "APPLIED.md").read_text(encoding="utf-8").count("F-001-a")
        assert cnt == 1, f"⛔ 대장에 {cnt}회 적혔다 (pending 간 중복)"

    def c_audit_pending_missing_ledger(tmp):
        """⛔ 회귀 축1: pending 의 planned 를 **분모에 넣어야** 대장 누락이 잡힌다.

        ⛔ 이전 판은 두 보호(분모 포함 · 최종 pending 거부)를 한 fixture 로 묶어서, 하나만
        제거해도 통과했다 — 축을 갈라야 각각이 고정된다 [외부: fz-gpt validate r4 minor].
        """
        root, _ = mk(tmp, [], "| 2026-01-01 | F-000-old | x | applied |\n")
        (root / ".archive").mkdir()
        for f in ("F-000-old", "F-001-a"):
            (root / ".archive" / f"{f}.md").write_text("x\n", encoding="utf-8")
        mani = root / MANI_NAME
        mani.write_text(json.dumps([
            {"version": "1", "note": "n", "planned": ["F-000-old"], "state": "done", "ejected": ["F-000-old"]},
            # F-001-a 는 archive 에 있으나 **대장에 없다** — 분모에 넣어야 '누락' 으로 잡힌다
            {"version": "2", "note": "n", "planned": ["F-001-a"], "state": "pending", "ejected": []},
        ]), encoding="utf-8")
        # ⛔ 반환 코드만 보면 '최종 pending 거부' 가 대신 걸려서 이 축이 격리되지 않는다.
        #    **누락으로 지목했는가**를 출력으로 확인한다 [외부: fz-gpt validate r4 minor].
        import io, contextlib
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = audit(root, mani)
        out = buf.getvalue()
        assert rc == REJECT, f"rc={rc}"
        assert "APPLIED 누락  F-001-a" in out, \
            f"⛔ pending 의 planned 가 분모에서 빠져 대장 누락으로 지목되지 않았다 — {out!r}"

    def c_audit_pending_complete_but_unfinalized(tmp):
        """⛔ 회귀 축2: 파일·대장이 다 갖춰졌어도 **확정 전 pending** 은 거부한다.

        이 입력에서는 '분모 포함' 만으로는 못 잡는다 — 누락이 0이기 때문이다.
        최종 pending 거부 조건이 있어야 걸린다.
        """
        root, _ = mk(tmp, [], "| 2026-01-01 | F-001-a | x | applied |\n")
        (root / ".archive").mkdir()
        (root / ".archive" / "F-001-a.md").write_text("x\n", encoding="utf-8")
        mani = root / MANI_NAME
        mani.write_text(json.dumps([
            {"version": "1", "note": "n", "planned": ["F-001-a"], "state": "pending", "ejected": []},
        ]), encoding="utf-8")
        assert audit(root, mani) == REJECT, \
            "⛔ 대장·archive 는 갖춰졌지만 확정되지 않은 pending 을 통과시켰다"

    def c_resolve_pending_recovers_ledger(tmp):
        """⛔ 회귀: `--resolve-pending` 도 **확정 전에 대장을 복구**해야 한다.

        안 하면 파일은 archive 에 있고 대장엔 없는 채로 done 이 찍혀, reconcile 이 다시 볼
        일이 없어진다 — 고아가 영구화된다 [외부: fz-gpt validate r4 major].
        """
        root, _ = mk(tmp, [])
        (root / ".archive").mkdir()
        (root / ".archive" / "F-001-a.md").write_text("x\n", encoding="utf-8")
        mani = root / MANI_NAME
        mani.write_text(json.dumps([{"version": "1", "note": "n",
                                     "planned": ["F-001-a"], "state": "pending", "ejected": []}]),
                        encoding="utf-8")
        assert resolve_pending(root) == OK
        ap = (root / "APPLIED.md").read_text(encoding="utf-8")
        assert "F-001-a" in ap, "⛔ 확정했는데 대장이 비어 있다 — 고아 영구화"
        assert audit(root, mani) == OK, "확정 후 audit 이 통과하지 않는다"

    def c_empty_archive_is_not_evidence(tmp):
        """⛔ 회귀: **빈** `.archive/` 는 "배출 이력 있음" 이 아니다.

        디렉토리 유무로 판정하면, 어쩌다 빈 디렉토리가 생긴 것만으로 레거시 대장 기록이
        전부 거부된다. 기준은 **실제 배출물이 있는가** 다 [외부: fz-gpt validate r3].
        """
        root, note = mk(tmp, ["F-900-other"], "| 2026-01-01 | F-001 | x | applied |\n")
        (root / ".archive").mkdir()          # 비어 있는 채로 존재
        note.write_text("Closes: F-001\n", encoding="utf-8")
        rc = eject(root, note, "9.9.9", False)
        assert rc == OK, f"⛔ 빈 archive 디렉토리 때문에 레거시 기록이 거부됐다 (rc={rc})"

    def c_archive_enumeration_failure_not_silent(tmp):
        """⛔ 회귀: archive 를 **못 세는 것**을 "비어 있음" 으로 읽으면 안 된다.

        `glob` 은 권한 오류에서 예외 없이 빈 목록을 낸다(실측 Python 3.9.6) — 그러면
        "아직 배출 안 됨" 으로 오판해 이미 배출된 것을 다시 옮기려 든다. `iterdir` 은 던진다.
        """
        root, note = mk(tmp, ["F-970-w"])
        (root / ".archive").mkdir()
        (root / ".archive" / "F-001-a.md").write_text("x\n", encoding="utf-8")
        note.write_text("Closes: F-970-w\n", encoding="utf-8")
        real = pathlib.Path.iterdir
        arc_dir = (root / ".archive").resolve()
        seen = {"raised": False}

        def boom(self):
            if self.resolve() == arc_dir:
                seen["raised"] = True
                raise PermissionError("주입된 열거 실패")
            return real(self)

        pathlib.Path.iterdir = boom
        try:
            try:
                eject(root, note, "9.9.9", False)
                silent = True
            except PermissionError:
                silent = False
        finally:
            pathlib.Path.iterdir = real
        assert seen["raised"], "주입이 열거 경로에 닿지 않았다 — fixture 전제 불성립"
        assert not silent, "⛔ 열거 실패를 빈 archive 로 읽고 그대로 진행했다"

    def c_resolve_pending_breaks_deadlock(tmp):
        """⛔ 회귀: 설명 안 된 중단이 **영구 교착**이 되지 않아야 한다 (탈출구 실재).

        보수적 reconcile 은 안전하지만, planned 파일이 실제로 유실되면 무관한 새 배출까지
        영원히 막힌다(실측 3회 연속 REJECT). 자동으로 풀면 안 되고 — 유실 판정은 사람 몫이다 —
        **명시적 명령**이 있어야 한다. 그리고 닫을 때도 지우지 않고 `lost` 로 남긴다.
        """
        root, note = mk(tmp, ["F-990-new"])
        (root / ".archive").mkdir()
        mani = root / MANI_NAME
        mani.write_text(json.dumps([{"version": "1", "note": "n",
                                     "planned": ["F-001-lost"], "state": "pending", "ejected": []}]),
                        encoding="utf-8")
        note.write_text("Closes: F-990-new\n", encoding="utf-8")
        assert eject(root, note, "9.9.9", False) == REJECT, "교착 전제가 성립하지 않는다"
        assert resolve_pending(root) == OK, "탈출구가 동작하지 않는다"
        rec = json.loads(mani.read_text(encoding="utf-8"))[0]
        assert rec["state"] == "done" and rec["lost"] == ["F-001-lost"], \
            f"⛔ 유실 증거가 기록에 남지 않았다 — {rec}"
        rc = eject(root, note, "9.9.9", False)
        assert rc == OK, f"⛔ 확정 후에도 새 배출이 막힌다 (rc={rc})"
        assert (root / ".archive" / "F-990-new.md").is_file(), "새 배출이 진행되지 않았다"

    def row(slug):
        fid = re.match(r"F-\d{3,}", slug).group(0)   # F-1001 — 앞 다섯 글자로 자르면 `F-1000` 이 `F-100` 이 된다
        return f"| {fid} | x | [{fid}](entries/{slug}.md) |\n"

    def ix(root, slugs, extra=""):
        """INDEX.md — `## 대기열` 아래 표에 slug 마다 한 행 + 다른 절의 산문 링크(행이 아니다)."""
        text = ("# INDEX\n\n> 반영되면 행을 지운다\n\n## 대기열\n\n| ID | 한 줄 | 문서 |\n|---|---|---|\n"
                + "".join(row(s) for s in slugs) + extra
                + "\n## 다음 ID\n\n산문 속 링크 [F-001](entries/F-001-alpha.md) 는 대기열 행이 아니다\n")
        (root / "INDEX.md").write_text(text, encoding="utf-8")
        return text

    def c_index_row_pruned_on_eject(tmp):
        """⛔ 회귀: 배출은 그 slug 의 INDEX 대기열 행을 지운다 — 이동·대장만 하고 행을 남기면 고아가 된다."""
        root, note = mk(tmp, ["F-001-alpha", "F-002-beta"])
        before = ix(root, ["F-001-alpha", "F-002-beta"])
        note.write_text("Closes: F-001-alpha\n", encoding="utf-8")
        assert eject(root, note, "9.9.9", False) == OK, "배출이 OK 가 아니다"
        after = (root / "INDEX.md").read_text(encoding="utf-8")
        assert row("F-001-alpha") not in after, "⛔ 배출한 slug 의 대기열 행이 남았다"
        assert after == before.replace(row("F-001-alpha"), ""), "⛔ 대상 행 밖의 줄이 바뀌었다"
        assert eject(root, note, "9.9.9", False) == OK, "재실행이 실패했다"
        assert (root / "INDEX.md").read_text(encoding="utf-8") == after, "⛔ 재실행이 INDEX 를 바꿨다"
        assert (root / LOCK_NAME).is_file(), "잠금 파일이 없다 — 잠금을 잡지 않았다"

    def c_index_same_number_other_slug(tmp):
        """⛔ 회귀: 같은 번호의 다른 slug 행은 지우지 않는다 — 행 식별은 ID 가 아니라 full slug 링크다.

        배출은 이번 실행분만 지우고, 예전 배출분은 `--prune-index` 가 지운다.
        """
        root, note = mk(tmp, ["F-070-two", "F-071-x"])
        (root / ".archive").mkdir()
        (root / ".archive" / "F-070-one.md").write_text("x\n", encoding="utf-8")
        ix(root, ["F-070-one", "F-070-two", "F-071-x"])
        note.write_text("Closes: F-071-x\n", encoding="utf-8")
        assert eject(root, note, "9.9.9", False) == OK, "배출이 OK 가 아니다"
        t = (root / "INDEX.md").read_text(encoding="utf-8")
        assert row("F-071-x") not in t, "배출 행이 남았다"
        assert row("F-070-two") in t, "⛔ 같은 번호의 live 행을 지웠다"
        assert row("F-070-one") in t, "⛔ 이번 배출과 무관한 예전 배출 행까지 지웠다"
        assert prune_index(root) == OK, "--prune-index 실패"
        t = (root / "INDEX.md").read_text(encoding="utf-8")
        assert row("F-070-one") not in t and row("F-070-two") in t, "⛔ --prune-index 가 slug 로 가르지 못했다"

    def c_index_absent_note(tmp):
        """⛔ 회귀: INDEX 가 없어도 배출은 성공하되 **말없이 넘기지 않는다**(NOTE). `--prune-index` 는 UNRUN."""
        import io
        root, note = mk(tmp, ["F-001-alpha"])
        note.write_text("Closes: F-001-alpha\n", encoding="utf-8")
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = eject(root, note, "9.9.9", False)
        assert rc == OK, f"INDEX 부재가 배출을 막았다 (rc={rc})"
        assert "NOTE: INDEX.md 없음" in buf.getvalue(), "⛔ INDEX 부재를 조용히 넘겼다"
        assert not (root / "INDEX.md").exists(), "없던 INDEX 를 만들었다"
        assert prune_index(root) == UNRUN, "⛔ --prune-index 가 INDEX 없이 통과했다"

    def c_index_reconcile_prunes(tmp):
        """⛔ 회귀: 중단 복구(reconcile)도 INDEX 대기열 행을 지운다 — 대장만 복구하면 고아가 남는다."""
        root, note = mk(tmp, ["F-960-y"])
        (root / ".archive").mkdir()
        (root / ".archive" / "F-001-a.md").write_text("x\n", encoding="utf-8")
        (root / MANI_NAME).write_text(json.dumps([{"version": "1", "note": "n", "planned": ["F-001-a"],
                                                  "state": "pending", "ejected": []}]), encoding="utf-8")
        ix(root, ["F-001-a", "F-960-y"])
        note.write_text("Closes: F-960-y\n", encoding="utf-8")
        assert eject(root, note, "9.9.9", False) == OK, "복구 뒤 배출이 OK 가 아니다"
        t = (root / "INDEX.md").read_text(encoding="utf-8")
        assert row("F-001-a") not in t, "⛔ reconcile 이 복구한 slug 의 행이 남았다"
        assert row("F-960-y") not in t, "배출 행이 남았다"

    def c_index_resolve_pending_prunes(tmp):
        """⛔ 회귀: `--resolve-pending` 도 확정한 레코드의 archive 분 행을 지운다."""
        root, _ = mk(tmp, [])
        (root / ".archive").mkdir()
        (root / ".archive" / "F-001-a.md").write_text("x\n", encoding="utf-8")
        (root / MANI_NAME).write_text(json.dumps([{"version": "1", "note": "n", "planned": ["F-001-a", "F-002-lost"],
                                                  "state": "pending", "ejected": []}]), encoding="utf-8")
        ix(root, ["F-001-a"])
        assert resolve_pending(root) == OK, "확정이 OK 가 아니다"
        assert row("F-001-a") not in (root / "INDEX.md").read_text(encoding="utf-8"), "⛔ 확정 뒤에도 행이 남았다"

    def c_index_changed_after_read_rejects(tmp):
        """⛔ 회귀: 처음 읽은 뒤 INDEX 가 바뀌면 교체하지 않고 거부한다 — 덮으면 남의 행을 잃는다."""
        root, note = mk(tmp, ["F-001-alpha"])
        ix(root, ["F-001-alpha"])
        note.write_text("Closes: F-001-alpha\n", encoding="utf-8")
        foreign = "| F-990 | 다른 세션 | [F-990](entries/F-990-foreign.md) |\n"

        def fake(point, idx):
            if point == "read":
                with open(idx, "a", encoding="utf-8") as f:
                    f.write(foreign)

        g = globals()
        real = g["_test_hook"]
        g["_test_hook"] = fake
        try:
            rc = eject(root, note, "9.9.9", False)
        finally:
            g["_test_hook"] = real
        t = (root / "INDEX.md").read_text(encoding="utf-8")
        assert rc == REJECT, f"⛔ 읽은 뒤 바뀐 INDEX 를 그대로 덮었다 (rc={rc})"
        assert foreign in t, "⛔ 다른 writer 의 행을 잃었다"
        assert row("F-001-alpha") in t, "거부인데 교체했다"
        assert not (root / "INDEX.md.tmp").exists(), ".tmp 를 남겼다"
        assert eject(root, note, "9.9.9", False) == OK, "재실행이 맞추지 못했다"
        t = (root / "INDEX.md").read_text(encoding="utf-8")
        assert foreign in t and row("F-001-alpha") not in t, "재실행 결과가 틀렸다"

    def c_index_write_failure_rejects(tmp):
        """⛔ 회귀: INDEX 쓰기가 실패하면 성공을 반환하지 않고 원본을 그대로 둔다(배출 기록은 남는다)."""
        root, note = mk(tmp, ["F-001-alpha"])
        before = ix(root, ["F-001-alpha"])
        (root / "INDEX.md.tmp").mkdir()        # .tmp 자리를 디렉토리로 막아 쓰기를 실패시킨다
        note.write_text("Closes: F-001-alpha\n", encoding="utf-8")
        rc = eject(root, note, "9.9.9", False)
        assert rc == REJECT, f"⛔ INDEX 쓰기 실패인데 rc={rc}"
        assert (root / "INDEX.md").read_text(encoding="utf-8") == before, "⛔ 실패했는데 원본이 바뀌었다"
        assert (root / ".archive" / "F-001-alpha.md").is_file(), "배출 자체가 안 됐다 — 전제 불성립"
        assert "F-001-alpha" in (root / "APPLIED.md").read_text(encoding="utf-8"), "대장 기록이 없다"
        (root / "INDEX.md.tmp").rmdir()
        assert eject(root, note, "9.9.9", False) == OK, "막힘이 풀린 뒤 재실행이 맞추지 못했다"
        assert row("F-001-alpha") not in (root / "INDEX.md").read_text(encoding="utf-8"), "재실행 뒤에도 행이 남았다"

    def c_index_link_variants(tmp):
        """⛔ 회귀: `./entries/` 링크도 같은 파일로 지우고, 다른 slug 링크(옛 이름)는 지우지 않되 WARN 한다."""
        import io
        root, _ = mk(tmp, [])
        (root / ".archive").mkdir()
        for s in ("F-001-a", "F-002-b"):
            (root / ".archive" / f"{s}.md").write_text("x\n", encoding="utf-8")
        dot = "| F-001 | x | [F-001](./entries/F-001-a.md) |\n"
        old = "| F-002 | x | [F-002](entries/F-002-old-name.md) |\n"
        ix(root, [], dot + old)
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = prune_index(root)
        t = (root / "INDEX.md").read_text(encoding="utf-8")
        out = buf.getvalue()
        assert rc == OK, f"rc={rc}"
        assert dot not in t, "⛔ `./entries/` 링크 행을 놓쳤다 (0건을 지우고 OK)"
        assert old in t, "⛔ slug 가 다른 행을 번호만 보고 지웠다"
        assert "slug 변형" in out and "./entries/" in out, f"⛔ 변형을 말없이 넘겼다 — {out!r}"

    def c_prune_index_keep(tmp):
        """`--prune-index` 의 keep 은 결정 대기 엔트리의 행을 남긴다(ID 또는 full slug)."""
        root, _ = mk(tmp, [])
        (root / ".archive").mkdir()
        for s in ("F-001-a", "F-002-b", "F-003-c"):
            (root / ".archive" / f"{s}.md").write_text("x\n", encoding="utf-8")
        ix(root, ["F-001-a", "F-002-b", "F-003-c"])
        assert prune_index(root, frozenset({"F-002", "F-003-c"})) == OK, "--prune-index 실패"
        t = (root / "INDEX.md").read_text(encoding="utf-8")
        assert row("F-001-a") not in t, "keep 밖 행이 남았다"
        assert row("F-002-b") in t and row("F-003-c") in t, "⛔ keep 한 행을 지웠다"

    def c_lock_busy_unrun(tmp):
        """⛔ 회귀: 다른 협조 writer 가 잠금을 쥐고 있으면 상한까지 기다린 뒤 아무것도 바꾸지 않고 UNRUN.

        ⛔ 판정은 잠금 파일의 존재가 아니라 flock 보유다 — 보유자가 놓으면 파일이 남아 있어도 바로 잡힌다.
        """
        root, note = mk(tmp, ["F-001-alpha"])
        before = ix(root, ["F-001-alpha"])
        note.write_text("Closes: F-001-alpha\n", encoding="utf-8")
        old = os.environ.get(LOCK_WAIT_ENV)
        os.environ[LOCK_WAIT_ENV] = "0.3"
        fd = os.open(str(root / LOCK_NAME), os.O_RDWR | os.O_CREAT, 0o644)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX)
            t0 = time.monotonic()
            rc = eject(root, note, "9.9.9", False)
            waited = time.monotonic() - t0
        finally:
            os.close(fd)
            if old is None:
                os.environ.pop(LOCK_WAIT_ENV, None)
            else:
                os.environ[LOCK_WAIT_ENV] = old
        assert rc == UNRUN, f"⛔ 잠금이 잡혀 있는데 rc={rc}"
        assert waited >= 0.25, f"⛔ 상한까지 기다리지 않았다 ({waited:.2f}s)"
        assert (root / "entries" / "F-001-alpha.md").is_file(), "⛔ 잠금 없이 이동했다"
        assert (root / "INDEX.md").read_text(encoding="utf-8") == before, "⛔ 잠금 없이 INDEX 를 바꿨다"
        assert (root / LOCK_NAME).is_file(), "⛔ 잠금 파일을 지웠다"

    def c_reject_leaves_index(tmp):
        """⛔ 회귀: 거부(모호·없는 토큰)는 전무다 — 이미 배출된 slug 가 섞여 있어도 INDEX 를 바꾸지 않는다."""
        root, note = mk(tmp, [], "| 9.9.8 | F-001-a | `old.md` | 릴리즈 `Closes:` 로 배출 |\n")
        (root / ".archive").mkdir()
        (root / ".archive" / "F-001-a.md").write_text("x\n", encoding="utf-8")
        before = ix(root, ["F-001-a"])
        note.write_text("Closes: F-001-a, F-009-typo\n", encoding="utf-8")
        assert eject(root, note, "9.9.9", False) == REJECT, "없는 토큰인데 거부하지 않았다"
        assert (root / "INDEX.md").read_text(encoding="utf-8") == before, "⛔ 거부한 실행이 INDEX 를 바꿨다"

    def c_prune_index_keep_miss(tmp):
        """⛔ 회귀: archive 와 맞지 않는 keep 토큰(오타)은 바꾸기 전에 UNRUN — 남기려던 행을 지우지 않는다."""
        root, _ = mk(tmp, [])
        (root / ".archive").mkdir()
        (root / ".archive" / "F-348-a.md").write_text("x\n", encoding="utf-8")
        before = ix(root, ["F-348-a"])
        assert prune_index(root, frozenset({"F348"})) == UNRUN, "오타 keep 을 받아들였다"
        assert (root / "INDEX.md").read_text(encoding="utf-8") == before, "⛔ 오타 keep 으로 행을 지웠다"

    def c_lock_wait_nonfinite_unrun(tmp):
        """⛔ 회귀: 잠금 대기 상한이 nan · inf · 음수면 기다리지 않고 UNRUN — float() 가 받아들여 무한 대기가 되던 경로."""
        root, note = mk(tmp, ["F-001-alpha"])
        note.write_text("Closes: F-001-alpha\n", encoding="utf-8")
        old = os.environ.get(LOCK_WAIT_ENV)
        try:
            for v in ("nan", "inf", "-1"):
                os.environ[LOCK_WAIT_ENV] = v
                t0 = time.monotonic()
                rc = eject(root, note, "9.9.9", False)
                assert rc == UNRUN and time.monotonic() - t0 < 1.0, f"⛔ {v}: rc={rc}"
        finally:
            if old is None:
                os.environ.pop(LOCK_WAIT_ENV, None)
            else:
                os.environ[LOCK_WAIT_ENV] = old
        assert (root / "entries" / "F-001-alpha.md").is_file(), "⛔ 상한이 틀렸는데 이동했다"
        assert eject(root, note, "9.9.9", False) == OK, "⛔ 보유자가 놓았는데 파일이 남았다는 이유로 막혔다"

    def c_audit_reports_index_residual(tmp):
        """⛔ 회귀: --audit 은 배출분의 INDEX 잔존 행을 보여 준다 — INDEX 를 안 보면 고아가 감사를 그대로 통과한다."""
        import io
        root, _ = mk(tmp, [], "| 9.9.9 | F-001-a | `n` | 릴리즈 `Closes:` 로 배출 |\n")
        (root / ".archive").mkdir()
        (root / ".archive" / "F-001-a.md").write_text("x\n", encoding="utf-8")
        mani = root / MANI_NAME
        mani.write_text(json.dumps([{"version": "9.9.9", "note": "n", "planned": ["F-001-a"],
                                     "state": "done", "ejected": ["F-001-a"]}]), encoding="utf-8")
        ix(root, ["F-001-a"])
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            audit(root, mani)
        assert "INDEX 잔존  F-001-a" in buf.getvalue(), f"⛔ 잔존 행을 보고하지 않았다 — {buf.getvalue()!r}"

    # ── 부분 반영 거부 · 수동 처분(--dispose) · --with-lock (findings-drain S3) ──
    def snap(root):
        return {str(p.relative_to(root)): p.read_bytes() for p in sorted(root.rglob("*")) if p.is_file()}

    def partial_root(tmp, value="partial"):
        root, note = mk(tmp, ["F-002-beta"])
        (root / "entries" / "F-001-alpha.md").write_text(f"---\nstatus: proposed\napplied: {value}\napplied_ref: pending\n---\n# F-001\n",
                                                         encoding="utf-8")
        ix(root, ["F-001-alpha", "F-002-beta"])
        note.write_text("Closes: F-001-alpha, F-002-beta\n", encoding="utf-8")
        return root, note

    def c_closes_partial_rejected(tmp):
        root, note = partial_root(tmp)
        assert eject(root, note, "9.9.9", False) == REJECT, "⛔ applied: partial 이 Closes 에 있는데 거부하지 않았다"
        assert eject(root, note, "9.9.9", True) == REJECT, "⛔ dry-run 이 부분 반영을 배출 계획으로 냈다"

    def c_closes_partial_no_write(tmp):
        root, note = partial_root(tmp)
        before = snap(root)
        eject(root, note, "9.9.9", False)
        after = {k: v for k, v in snap(root).items() if k != LOCK_NAME}
        assert after == before, f"⛔ 거부인데 레지스트리가 바뀌었다 — {sorted(set(after) ^ set(before)) or '내용'}"

    def c_closes_fenced_example_ignored(tmp):
        """F-606 — 코드 울타리 안 예시 `Closes:` 줄은 배출 선언이 아니다 · 밖의 줄만 읽는다."""
        root, note = mk(tmp, ["F-001-alpha", "F-002-beta"])
        note.write_text("Closes: F-001-alpha\n\n```\nCloses: F-002-beta\n```\n", encoding="utf-8")
        toks, err = parse_closes(note)
        assert err is None and toks == ["F-001-alpha"], f"⛔ 울타리 안 예시를 읽었다: {toks}"

    def c_closes_legacy_no_applied(tmp):
        root, note = mk(tmp, ["F-001-alpha"])
        note.write_text("Closes: F-001-alpha\n", encoding="utf-8")
        assert eject(root, note, "9.9.9", False) == OK and (root / ".archive" / "F-001-alpha.md").is_file(), "⛔ applied 없는 엔트리 배출이 깨졌다"

    def disposed(root, kind, slug="F-001-alpha"):
        ap = (root / "APPLIED.md").read_text(encoding="utf-8")
        rows = [ln for ln in ap.splitlines() if f"| {slug} |" in ln]
        idx = (root / "INDEX.md").read_text(encoding="utf-8")
        return ((root / ".archive" / f"{slug}.md").is_file(), (root / "entries" / f"{slug}.md").exists(),
                len(rows), bool(rows) and rows[0].split("|")[4].strip().startswith(kind), f"entries/{slug}.md)" in idx.split("## 다음 ID")[0])

    def dispose_case(kind):
        def fn(tmp):
            root, _ = mk(tmp, ["F-001-alpha", "F-002-beta"])
            ix(root, ["F-001-alpha", "F-002-beta"])
            assert dispose(root, kind, "F-001", "stub 조건 그대로") == OK, f"⛔ --dispose {kind} 가 OK 가 아니다"
            assert disposed(root, kind) == (True, False, 1, True, False), f"⛔ 처분 상태 {disposed(root, kind)}"
        return fn

    def c_dispose_absence_warn(tmp):
        """F-741 — 처분 사유의 대조값 없는 부재 주장은 경고한다(처분은 그대로) · 대조값이 있으면 조용하다."""
        import contextlib, io
        root, _ = mk(tmp, ["F-001-alpha", "F-002-beta"])
        ix(root, ["F-001-alpha", "F-002-beta"])
        outs = []
        for fid, why in (("F-001", "재관측 0건이라 닫는다"), ("F-002", "재관측 0건 [대조: 같은 검색이 다른 꼴 3건]")):
            buf = io.StringIO()
            with contextlib.redirect_stderr(buf):
                rc = dispose(root, "expired", fid, why)
            outs.append((rc, buf.getvalue()))
        assert outs[0][0] == OK and "대조값 없는 부재 주장" in outs[0][1], f"⛔ 대조값 없는 부재 사유를 경고하지 않았다 {outs[0]}"
        assert outs[1][0] == OK and "부재 주장" not in outs[1][1], f"⛔ 대조값이 있는 사유를 경고했다 {outs[1]}"

    def c_four_digit_ids(tmp):
        """F-1001 — 최대 번호가 네 자리면 다음 번호는 그 +1 · 네 자리 ID 를 처분하고 배출한다(INDEX 행도 지운다).
        F-100 과 F-1000 을 함께 둔다 — 앞 세 자리만 읽는 판독은 둘을 한 ID 로 접거나 네 자리를 못 본다."""
        root, note = mk(tmp, ["F-100-alpha", "F-1000-beta", "F-1001-gamma"])
        ix(root, ["F-100-alpha", "F-1000-beta", "F-1001-gamma"])
        rc, _o, err = run_out(lambda: new_entry(root, "fresh-hole", entry_src(tmp)))
        assert rc == OK and (root / "entries" / "F-1002-fresh-hole.md").is_file(), \
            f"⛔ 다음 번호가 F-1002 가 아니다 rc={rc} — {sorted(q.name for q in (root / 'entries').iterdir())} {err!r}"
        rc, _o, err = run_out(lambda: dispose(root, "rejected", "F-1001", "x"))
        assert rc == OK and (root / ".archive" / "F-1001-gamma.md").is_file(), f"⛔ 네 자리 ID 를 처분하지 못했다 rc={rc} — {err!r}"
        note.write_text("Closes: F-1000-beta\n", encoding="utf-8")
        assert eject(root, note, "9.9.9", False) == OK and (root / ".archive" / "F-1000-beta.md").is_file(), "⛔ 네 자리 slug 를 배출하지 못했다"
        queue = (root / "INDEX.md").read_text(encoding="utf-8").split("## 다음 ID")[0]
        assert row("F-100-alpha") in queue and "F-1000" not in queue and "F-1001" not in queue, f"⛔ 네 자리 행을 남기거나 세 자리 행을 지웠다\n{queue}"

    def c_dispose_rows_contiguous(tmp):
        """처분 행은 대장 표에 빈 줄 없이 붙는다 · 끝 줄바꿈이 없는 대장이면 줄을 열고 붙인다(행이 앞 줄에 붙지 않는다)."""
        root, _ = mk(tmp, ["F-001-alpha", "F-002-beta", "F-003-gamma"])
        ix(root, ["F-001-alpha", "F-002-beta", "F-003-gamma"])
        ap = root / "APPLIED.md"
        assert dispose(root, "rejected", "F-001", "x") == OK and dispose(root, "expired", "F-002", "y") == OK, "⛔ 처분 실패"
        tail = ap.read_text(encoding="utf-8").rstrip("\n").split("\n")[-2:]
        assert all(t.startswith("| ") and "수동 처분(--dispose)" in t for t in tail), f"⛔ 처분 행 사이에 빈 줄 · 다른 줄: {tail!r}"
        ap.write_text(ap.read_text(encoding="utf-8").rstrip("\n"), encoding="utf-8")
        assert dispose(root, "works", "F-003", "z") == OK, "⛔ 처분 실패(끝 줄바꿈 없음)"
        lines = ap.read_text(encoding="utf-8").split("\n")
        assert lines[-2].startswith("| ") and "F-003-gamma" in lines[-2] and "F-002-beta" in lines[-3] and lines[-1] == "", \
            f"⛔ 끝 줄바꿈 없는 대장에 행이 붙지 않았다: {lines[-4:]!r}"

    def c_dispose_lock_held(tmp):
        root, _ = mk(tmp, ["F-001-alpha"])
        ix(root, ["F-001-alpha"])
        before = snap(root)
        old = os.environ.get(LOCK_WAIT_ENV)
        os.environ[LOCK_WAIT_ENV] = "0.2"
        fd = os.open(str(root / LOCK_NAME), os.O_RDWR | os.O_CREAT, 0o644)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX)
            rc = dispose(root, "rejected", "F-001", "x")
        finally:
            os.close(fd)
            os.environ.pop(LOCK_WAIT_ENV, None) if old is None else os.environ.__setitem__(LOCK_WAIT_ENV, old)
        after = {k: v for k, v in snap(root).items() if k != LOCK_NAME}
        assert rc == UNRUN and after == {k: v for k, v in before.items() if k != LOCK_NAME}, f"⛔ 잠금 점유인데 rc={rc} 또는 바뀜"

    def c_dispose_interrupted(tmp):
        for point in ("copied", "deleted", "applied"):
            root, _ = mk(pathlib.Path(tmp) / point, ["F-001-alpha", "F-002-beta"])
            ix(root, ["F-001-alpha", "F-002-beta"])
            try:
                dispose(root, "rejected", "F-001", "x", _crash_at=point)
                raise AssertionError(f"주입한 끊김({point})이 일어나지 않았다")
            except _InjectedCrash:
                pass
            assert dispose(root, "rejected", "F-001", "x") == OK, f"⛔ {point} 뒤 재실행이 OK 가 아니다"
            assert dispose(root, "rejected", "F-001", "x") == OK, f"⛔ {point} 뒤 세 번째 실행이 OK 가 아니다"
            assert disposed(root, "rejected") == (True, False, 1, True, False), f"⛔ {point} 뒤 수렴 실패 {disposed(root, 'rejected')}"
            assert not list((root / ".archive").glob(".*.tmp")), f"⛔ {point} 뒤 임시 파일이 남았다"

    def c_dispose_unrelated(tmp):
        root, _ = mk(tmp, ["F-001-alpha", "F-002-beta"], "| 2026-01-01 | F-090-old | 옛 사유 | works |\n")
        ix(root, ["F-001-alpha", "F-002-beta"])
        ap0, idx0 = (root / "APPLIED.md").read_text(encoding="utf-8"), (root / "INDEX.md").read_text(encoding="utf-8")
        assert dispose(root, "works", "F-001", "y") == OK
        ap1, idx1 = (root / "APPLIED.md").read_text(encoding="utf-8"), (root / "INDEX.md").read_text(encoding="utf-8")
        assert ap1.startswith(ap0), "⛔ 기존 APPLIED 행이 바뀌었다"
        assert row("F-002-beta") in idx1 and idx1 == idx0.replace(row("F-001-alpha"), "", 1), "⛔ 무관한 INDEX 행이 바뀌었다"
        assert (root / "entries" / "F-002-beta.md").read_text(encoding="utf-8") == "# F-002-beta\n", "⛔ 무관한 엔트리가 바뀌었다"

    def c_with_lock_runs(tmp):
        root, _ = mk(tmp, ["F-001-alpha"])
        ix(root, ["F-001-alpha"])
        out = pathlib.Path(tmp) / "child.txt"
        prog = f"import os,sys; open({str(out)!r},'w').write(os.environ.get({LOCKED_ENV!r},'')); sys.exit(7)"
        assert with_lock(root, [sys.executable, "-c", prog]) == 7, "⛔ 명령 exit 를 돌려주지 않았다"
        assert out.read_text() == "1", "⛔ 자식에 FZ_REGISTRY_LOCKED=1 이 없다"
        old = os.environ.get(LOCK_WAIT_ENV)
        os.environ[LOCK_WAIT_ENV] = "0.5"
        try:   # 자식이 같은 잠금을 이어 써야 한다 — 새로 잡으려 하면 부모와 부딪혀 UNRUN 이 된다
            rc = with_lock(root, [sys.executable, str(pathlib.Path(__file__).resolve()), "--dispose", "rejected",
                                  "--id", "F-001", "--reason", "nested", "--root", str(root)])
        finally:
            os.environ.pop(LOCK_WAIT_ENV, None) if old is None else os.environ.__setitem__(LOCK_WAIT_ENV, old)
        assert rc == OK and disposed(root, "rejected")[0], f"⛔ 잠금 아래 자식 처분이 실패했다 rc={rc}"

    def c_dispose_dry_run_refused(tmp):
        root, _ = mk(tmp, ["F-001-alpha"])
        ix(root, ["F-001-alpha"])
        before = sorted(str(q.relative_to(root)) for q in root.rglob("*") if q.is_file())
        r = subprocess.run([sys.executable, str(pathlib.Path(__file__).resolve()), "--dispose", "rejected", "--id", "F-001",
                            "--reason", "preview", "--root", str(root), "--dry-run"], capture_output=True, text=True)
        after = sorted(str(q.relative_to(root)) for q in root.rglob("*") if q.is_file())
        assert r.returncode == 2 and "--dry-run 은 Closes 배출" in r.stderr, f"⛔ --dispose --dry-run 을 거부하지 않았다 rc={r.returncode}"
        assert before == after and not disposed(root, "rejected")[0], "⛔ 거부했는데 레지스트리가 바뀌었다"

    def c_with_lock_busy(tmp):
        root, _ = mk(tmp, ["F-001-alpha"])
        out = pathlib.Path(tmp) / "ran.txt"
        old = os.environ.get(LOCK_WAIT_ENV)
        os.environ[LOCK_WAIT_ENV] = "0.2"
        fd = os.open(str(root / LOCK_NAME), os.O_RDWR | os.O_CREAT, 0o644)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX)
            rc = with_lock(root, [sys.executable, "-c", f"open({str(out)!r},'w').write('x')"])
        finally:
            os.close(fd)
            os.environ.pop(LOCK_WAIT_ENV, None) if old is None else os.environ.__setitem__(LOCK_WAIT_ENV, old)
        assert rc == UNRUN and not out.exists(), f"⛔ 잠금 점유인데 명령을 돌렸다 rc={rc}"

    def c_entries_perm_error_unrun(tmp):
        """F-271 — entries 를 못 세면(권한) 빈 목록이 아니라 UNRUN(exit 2). 실제 chmod 로 잰다 — 주입 지점 = 실제 오류 지점."""
        root, note = mk(tmp, ["F-001-alpha"])
        note.write_text("Closes: F-001-alpha\n", encoding="utf-8")
        ent = root / "entries"
        os.chmod(ent, 0)
        try:
            try:
                os.listdir(ent)
                raise AssertionError("chmod 000 이 열거를 막지 않는다(권한 없는 계정이 아니다) — fixture 전제 불성립")
            except PermissionError:
                pass
            r = subprocess.run([sys.executable, str(pathlib.Path(__file__).resolve()), "--root", str(root), "--note", str(note)],
                               capture_output=True, text=True)
        finally:
            os.chmod(ent, 0o755)
        assert r.returncode == UNRUN and "UNRUN" in r.stderr, f"⛔ 열거 권한 오류가 exit {r.returncode} — {r.stderr[-200:]!r}"

    def run_out(fn):
        import io
        so, se = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(so), contextlib.redirect_stderr(se):
            rc = fn()
        return rc, so.getvalue(), se.getvalue()

    def c_dispose_line_matches_result(tmp):
        """F-561 — INDEX 정리가 거부되면 '처분 …' 성공 줄이 없다."""
        root, _ = mk(tmp, ["F-001-alpha", "F-002-beta"])
        ix(root, ["F-001-alpha", "F-002-beta"])

        def fake(point, idx):
            if point == "read":
                with open(idx, "a", encoding="utf-8") as f:
                    f.write("| F-990 | 다른 세션 | [F-990](entries/F-990-foreign.md) |\n")

        g = globals()
        real = g["_test_hook"]
        g["_test_hook"] = fake
        try:
            rc, out, err = run_out(lambda: dispose(root, "rejected", "F-001", "x"))
        finally:
            g["_test_hook"] = real
        assert rc == REJECT, f"⛔ INDEX 정리 거부인데 rc={rc}"
        assert not [ln for ln in out.splitlines() if ln.startswith("처분 ")], f"⛔ 거부인데 성공 줄을 찍었다 — {out!r}"

    def c_dispose_closed_id_rejected(tmp):
        """F-561 짝 — 릴리스 Closes 로 이미 배출된 ID 에 --dispose 를 돌리면 이어 가지 않는다(이미 처분됨 · 비0)."""
        root, note = mk(tmp, ["F-001-alpha", "F-002-beta"])
        ix(root, ["F-001-alpha", "F-002-beta"])
        note.write_text("Closes: F-001-alpha\n", encoding="utf-8")
        assert eject(root, note, "9.9.9", False) == OK
        ap0 = (root / "APPLIED.md").read_text(encoding="utf-8")
        rc, out, err = run_out(lambda: dispose(root, "rejected", "F-001", "x"))
        assert rc == REJECT and "이미 처분됐다" in err, f"⛔ 닫힌 ID 처분 rc={rc} — {err!r}"
        assert not [ln for ln in out.splitlines() if ln.startswith("처분 ")] and (root / "APPLIED.md").read_text(encoding="utf-8") == ap0, \
            "⛔ 거부인데 성공 줄을 찍었거나 APPLIED 를 바꿨다"

    def entry_src(tmp):
        s = pathlib.Path(tmp) / "draft.md"
        s.write_text("---\nid: F-NNN\ndate: 2026-11-25\nstatus: open\nexit_condition: 반영: 시험 조건\n---\n# F-NNN — 새 결함\n", encoding="utf-8")
        return s

    def new_entry_gap(old, new, why):
        """유입 제어 — 출구 요소가 빠진 본문은 REJECT · 사유에 그 요소 · 아무것도 쓰지 않는다(G2 거부 사유 assert)."""
        def fn(tmp):
            root, _ = mk(tmp, ["F-001-alpha"])
            s = entry_src(tmp)
            s.write_text(s.read_text(encoding="utf-8").replace(old, new, 1), encoding="utf-8")
            rc, _o, err = run_out(lambda: new_entry(root, "fresh", s))
            assert rc == REJECT and why in err and "아무것도 쓰지 않았다" in err, f"⛔ 출구 없는 본문 rc={rc} · 사유 {err!r}"
            assert sorted(q.name for q in (root / "entries").iterdir()) == ["F-001-alpha.md"], "⛔ 거부인데 썼다"
        return fn

    def c_new_entry_exit_kind(tmp):
        """2026-12-10 — 출구 종류(`반영:` · `판별` · `관측`)가 없는 본문은 REJECT · 무기록. 셋은 통과한다(접두 없는 수리 출구 32건이 --drain 밖이었다)."""
        new_entry_gap("exit_condition: 반영: 시험 조건", "exit_condition: 검사기가 꼴을 잡으면 나간다", "출구 종류가 없다")(tmp)
        for i, ex in enumerate(("판별 fz 를 바꾸지 않는다 — 정기 처분에서 rejected", "관측: 30일 안 같은 꼴이 다시 없으면 expired")):
            sub = pathlib.Path(tmp) / f"k{i}"
            sub.mkdir()
            root, _ = mk(sub, ["F-001-alpha"])
            s = entry_src(sub)
            s.write_text(s.read_text(encoding="utf-8").replace("반영: 시험 조건", ex, 1), encoding="utf-8")
            rc, _o, err = run_out(lambda: new_entry(root, f"kind{i}", s))
            assert rc == OK, f"⛔ 종류가 있는 출구({ex[:6]})를 거부했다 rc={rc} — {err!r}"

    def c_new_entry_judge_api_missing(tmp):
        """⛔ 판정기 모듈에 공개 함수가 없으면(deadline_of=None) 판정 불가 · 무기록 — 트레이스백(rc 1 = REJECT)이 아니다."""
        import types
        g = globals()
        real = g["_hygiene_module"]
        root, _ = mk(tmp, ["F-001-alpha"])
        ok_dl = lambda *a: (None, None)   # noqa: E731
        for tag, stale in (("deadline_of=None", types.SimpleNamespace(DEFAULT_DAYS=90, deadline_of=None)),
                           ("DEFAULT_DAYS=None", types.SimpleNamespace(DEFAULT_DAYS=None, deadline_of=ok_dl)),
                           ("DEFAULT_DAYS='90'", types.SimpleNamespace(DEFAULT_DAYS="90", deadline_of=ok_dl))):
            g["_hygiene_module"] = lambda st=stale: types.SimpleNamespace(_stale_module=lambda: st, exit_gaps=lambda *a: ([], None, None))
            try:
                rc, _o, err = run_out(lambda: new_entry(root, "fresh", entry_src(tmp)))
            finally:
                g["_hygiene_module"] = real
            assert rc == UNRUN and "출구 판정기를 읽지 못했다" in err and "아무것도 쓰지 않았다" in err, f"⛔ 판정기 계약 결손({tag}) rc={rc} · {err!r}"
            assert sorted(q.name for q in (root / "entries").iterdir()) == ["F-001-alpha.md"], f"⛔ 판정 불가({tag})인데 썼다"

    def c_new_entry_deadline_only_ok(tmp):
        root, _ = mk(tmp, ["F-001-alpha"])
        s = entry_src(tmp)
        s.write_text(s.read_text(encoding="utf-8").replace("date: 2026-11-25\n", "deadline: 2027-02-01\n"), encoding="utf-8")
        rc, _o, _e = run_out(lambda: new_entry(root, "fresh", s))
        assert rc == OK and (root / "entries" / "F-002-fresh.md").is_file(), f"⛔ deadline 만 있는 본문을 거부했다 rc={rc}"

    def c_new_entry_locked_id(tmp):
        """F-398 — 다음 ID = entries ∪ .archive 최대 + 1 · 자리표시를 그 ID 로 바꿔 쓴다."""
        root, _ = mk(tmp, ["F-001-alpha", "F-002-beta"])
        (root / ".archive").mkdir()
        (root / ".archive" / "F-007-gone.md").write_text("x\n", encoding="utf-8")
        rc, out, _err = run_out(lambda: new_entry(root, "fresh-hole", entry_src(tmp)))
        dst = root / "entries" / "F-008-fresh-hole.md"
        assert rc == OK and dst.is_file(), f"⛔ 새 엔트리를 쓰지 않았다 rc={rc} — {sorted(q.name for q in (root / 'entries').iterdir())}"
        assert dst.read_text(encoding="utf-8").startswith("---\nid: F-008\n") and "F-NNN" not in dst.read_text(encoding="utf-8"), "⛔ 자리표시를 바꾸지 않았다"
        assert not list((root / "entries").glob(".*.tmp")), "⛔ 임시 파일이 남았다"

    def c_new_entry_lock_busy(tmp):
        """F-398 짝 — 정리가 잠금을 쥐면 아무것도 쓰지 않고 UNRUN."""
        root, _ = mk(tmp, ["F-001-alpha"])
        before = sorted(q.name for q in (root / "entries").iterdir())
        old = os.environ.get(LOCK_WAIT_ENV)
        os.environ[LOCK_WAIT_ENV] = "0.2"
        fd = os.open(str(root / LOCK_NAME), os.O_RDWR | os.O_CREAT, 0o644)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX)
            rc, _o, _e = run_out(lambda: new_entry(root, "fresh", entry_src(tmp)))
        finally:
            os.close(fd)
            os.environ.pop(LOCK_WAIT_ENV, None) if old is None else os.environ.__setitem__(LOCK_WAIT_ENV, old)
        assert rc == UNRUN and sorted(q.name for q in (root / "entries").iterdir()) == before, f"⛔ 잠금 점유인데 rc={rc} 또는 썼다"

    def c_new_entry_bad_slug(tmp):
        root, _ = mk(tmp, ["F-001-alpha"])
        rc, _o, _e = run_out(lambda: new_entry(root, "Bad Slug", entry_src(tmp)))
        assert rc == REJECT and sorted(q.name for q in (root / "entries").iterdir()) == ["F-001-alpha.md"], f"⛔ 잘못된 slug rc={rc}"

    for n, f in [("f271-perm-error-not-empty", c_entries_perm_error_unrun),
                 ("f561-dispose-line-matches-result", c_dispose_line_matches_result),
                 ("f561-closed-id-dispose-rejected", c_dispose_closed_id_rejected),
                 ("f1001-four-digit-ids", c_four_digit_ids),
                 ("f398-new-entry-locked-id", c_new_entry_locked_id), ("f398-new-entry-lock-busy-unrun", c_new_entry_lock_busy),
                 ("f398-new-entry-bad-slug-rejected", c_new_entry_bad_slug),
                 ("new-entry-no-exit-condition-rejected", new_entry_gap("exit_condition: 반영: 시험 조건\n", "", "조건(exit_condition)")),
                 ("new-entry-blank-exit-condition-rejected", new_entry_gap("exit_condition: 반영: 시험 조건\n", "exit_condition:  \n", "조건(exit_condition)")),
                 ("new-entry-no-clock-rejected", new_entry_gap("date: 2026-11-25\n", "", "기한(date · last_observed · deadline 없음)")),
                 ("new-entry-bad-deadline-rejected", new_entry_gap("date: 2026-11-25\n", "date: 2026-11-25\ndeadline: 다음 달\n", "기한(deadline 형식 틀림)")),
                 ("new-entry-empty-owner-rejected", new_entry_gap("status: open\n", "status: open\nowner:\n", "소유자(owner: 빈 값)")),
                 ("new-entry-deadline-only-ok", c_new_entry_deadline_only_ok),
                 ("new-entry-judge-api-missing-unrun", c_new_entry_judge_api_missing),
                 ("new-entry-exit-kind", c_new_entry_exit_kind)]:
        cases += 1
        case(n, f)

    for n, f in [("closes-partial-rejected", c_closes_partial_rejected), ("closes-partial-no-write", c_closes_partial_no_write),
                 ("closes-legacy-no-applied-ok", c_closes_legacy_no_applied), ("closes-fenced-example-ignored", c_closes_fenced_example_ignored),
                 ("dispose-rejected-moves", dispose_case("rejected")), ("dispose-works-moves", dispose_case("works")),
                 ("dispose-subsumed-moves", dispose_case("subsumed")), ("dispose-expired-moves", dispose_case("expired")),
                 ("dispose-rows-contiguous", c_dispose_rows_contiguous), ("dispose-absence-warn", c_dispose_absence_warn),
                 ("dispose-lock-held-exit2", c_dispose_lock_held),
                 ("dispose-interrupted-rerun-converges", c_dispose_interrupted), ("dispose-unrelated-rows-unchanged", c_dispose_unrelated),
                 ("with-lock-runs-command", c_with_lock_runs), ("with-lock-busy-exit2-no-run", c_with_lock_busy),
                 ("dispose-dry-run-refused-no-write", c_dispose_dry_run_refused)]:
        cases += 1
        case(n, f)

    for n, f in [("normal", c_normal), ("absent-id", c_absent), ("already-ejected", c_already),
                 ("ambiguous-id-reject", c_ambiguous), ("rerun-idempotent", c_rerun),
                 ("prose-mention-not-row", c_prose_not_row),
                 ("ambiguous-not-skipped", c_ambiguous_not_skipped),
                 ("duplicate-token", c_duplicate_token),
                 ("conflict-no-partial-move", c_conflict_no_partial_move),
                 ("same-number-other-slug", c_same_number_other_slug),
                 ("closes-newline-not-eaten", c_closes_newline_not_eaten),
                 ("bold-id-in-ledger", c_bold_id_in_ledger),
                 ("note-cell-mention-not-record", c_note_cell_mention_not_record),
                 ("partial-move-not-ok", c_partial_move_not_ok),
                 ("corrupt-manifest-before-move", c_corrupt_manifest_rejects_before_move),
                 ("audit-slug-mismatch", c_audit_detects_slug_mismatch),
                 ("malformed-token-rejected", c_malformed_token_rejected),
                 ("recover-applied-write-failure", c_recover_applied_write_failure),
                 ("manifest-atomic-no-truncation", c_manifest_atomic_no_truncation),
                 ("pending-record-before-move", c_pending_record_written_before_move),
                 ("ejected-slug-boundaries", c_ejected_slug_boundaries),
                 ("legacy-skip-idempotent", c_legacy_skip_idempotent_across_runs),
                 ("empty-archive-not-evidence", c_empty_archive_is_not_evidence),
                 ("archive-enum-failure-not-silent", c_archive_enumeration_failure_not_silent),
                 ("reconcile-keeps-unexplained-pending", c_reconcile_keeps_pending_when_unexplained),
                 ("reconcile-no-duplicate-pendings", c_reconcile_no_duplicate_across_pendings),
                 ("audit-pending-missing-ledger", c_audit_pending_missing_ledger),
                 ("audit-pending-unfinalized", c_audit_pending_complete_but_unfinalized),
                 ("resolve-pending-recovers-ledger", c_resolve_pending_recovers_ledger),
                 ("resolve-pending-breaks-deadlock", c_resolve_pending_breaks_deadlock),
                 ("index-row-pruned-on-eject", c_index_row_pruned_on_eject),
                 ("index-same-number-other-slug", c_index_same_number_other_slug),
                 ("index-absent-note", c_index_absent_note),
                 ("index-reconcile-prunes", c_index_reconcile_prunes),
                 ("index-resolve-pending-prunes", c_index_resolve_pending_prunes),
                 ("index-changed-after-read-rejects", c_index_changed_after_read_rejects),
                 ("index-write-failure-rejects", c_index_write_failure_rejects),
                 ("index-link-variants", c_index_link_variants),
                 ("prune-index-keep", c_prune_index_keep),
                 ("lock-busy-unrun", c_lock_busy_unrun),
                 ("reject-leaves-index", c_reject_leaves_index),
                 ("prune-index-keep-miss", c_prune_index_keep_miss),
                 ("lock-wait-nonfinite-unrun", c_lock_wait_nonfinite_unrun),
                 ("audit-reports-index-residual", c_audit_reports_index_residual)]:
        cases += 1
        case(n, f)

    # ── F-834 자리표시 좁히기 · ⑥ observed_with · ④ applied-outside 처분 ──
    head = "---\nid: F-NNN\ndate: 2026-11-25\nstatus: open\nexit_condition: 반영: 시험 조건\n---\n"

    def draft(tmp, text):
        s = pathlib.Path(tmp) / "draft.md"
        s.write_text(text, encoding="utf-8")
        return s

    def saved(root, name="F-002-fresh.md"):
        return (root / "entries" / name).read_text(encoding="utf-8")

    def without_observed(text):
        return "".join(ln for ln in text.splitlines(keepends=True) if not ln.startswith("observed_with:"))

    def fz_version():
        """셀이 직접 읽은 이 플러그인의 판 — 판 리터럴을 셀에 적지 않는다."""
        return json.loads((pathlib.Path(__file__).resolve().parent.parent / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))["version"]

    def observed_line(text):
        fm = text[:fz_readers.frontmatter_close(text)[0]].split("\n")[1:-1]   # 여는 줄 · 닫는 줄 사이
        got = [ln for ln in fm if ln.startswith("observed_with:")]
        assert len(got) == 1 and fm[-1] == got[0], f"⛔ observed_with 줄이 닫는 --- 바로 앞 한 줄이 아니다 — {fm!r}"
        return got[0]

    def c_body_placeholder(tmp):
        root, _ = mk(tmp, ["F-001-alpha"])
        body = "# F-NNN — 새 결함\n\n재발이면 recurs_of: F-NNN 을 단다 — 설명 낱말 F-NNN 은 그대로 둔다.\n"
        rc, _o, err = run_out(lambda: new_entry(root, "fresh", draft(tmp, head + body)))
        text = saved(root)
        assert rc == OK, f"⛔ rc={rc} — {err!r}"
        assert without_observed(text) == head.replace("id: F-NNN", "id: F-002") + body.replace("# F-NNN —", "# F-002 —", 1), \
            f"⛔ id 줄 · H1 머리 밖의 F-NNN 이 바뀌었거나 둘이 안 바뀌었다 — {text!r}"

    def c_quoted_commented_id(tmp):
        # F-847 ④ ⑥ — 따옴표 · 주석이 달린 자리표시도 자리표시다(공용 판독) · 바꾸는 것은 따옴표 안 값뿐이다
        root, _ = mk(tmp, ["F-001-alpha"])
        src = head.replace("id: F-NNN", 'id: "F-NNN"  # 자리표시')
        rc, _o, err = run_out(lambda: new_entry(root, "fresh", draft(tmp, src + "# F-NNN — 새 결함\n")))
        text = saved(root)
        assert rc == OK and without_observed(text).startswith('---\nid: "F-002"  # 자리표시\n'), f"⛔ rc={rc} — {err!r} {text!r}"

    def c_inline_tick_h1(tmp):
        # F-847 ③ — 인라인 ```코드``` 줄은 울타리를 열지 않는다 · 그 뒤 첫 H1 자리표시도 바꾼다
        root, _ = mk(tmp, ["F-001-alpha"])
        rc, _o, err = run_out(lambda: new_entry(root, "fresh", draft(tmp, head + "```cfg``` 는 인라인 코드다 — 울타리가 아니다\n\n# F-NNN — 새 결함\n")))
        text = saved(root)
        assert rc == OK and "\n# F-002 — 새 결함\n" in text, f"⛔ rc={rc} — {err!r} {text!r}"

    def c_fenced_example(tmp):
        root, _ = mk(tmp, ["F-001-alpha"])
        fence = "예시:\n\n```yaml\nid: F-NNN\n```\n\n```\n# F-NNN 예시 제목\n```\n\n"
        rc, _o, err = run_out(lambda: new_entry(root, "fresh", draft(tmp, head + fence + "# F-NNN — 진짜 제목\n")))
        text = without_observed(saved(root))
        assert rc == OK, f"⛔ rc={rc} — {err!r}"
        assert text == head.replace("id: F-NNN", "id: F-002") + fence + "# F-002 — 진짜 제목\n", f"⛔ 울타리 안 예시가 바뀌었거나 H1 이 안 바뀌었다 — {text!r}"

    def c_legacy_f000(tmp):
        root, _ = mk(tmp, ["F-001-alpha"])
        rc, _o, err = run_out(lambda: new_entry(root, "fresh", draft(tmp, head.replace("F-NNN", "F-000") + "# F-000 — 옛 자리표시\n")))
        assert rc == OK, f"⛔ 옛 자리표시 F-000 을 거부했다 rc={rc} — {err!r}"
        text = without_observed(saved(root))
        assert text == head.replace("id: F-NNN", "id: F-002") + "# F-002 — 옛 자리표시\n", f"⛔ F-000 이 배정 번호로 안 바뀌었다 — {text!r}"

    def c_h1_missing(tmp):
        root, _ = mk(tmp, ["F-001-alpha"])
        body = "## F-NNN 아래 절\n\n본문의 F-NNN 낱말\n"
        rc, _o, err = run_out(lambda: new_entry(root, "fresh", draft(tmp, head + body)))
        assert rc == OK, f"⛔ H1 없는 초안을 거부했다 rc={rc} — {err!r}"
        text = without_observed(saved(root))
        assert text == head.replace("id: F-NNN", "id: F-002") + body, f"⛔ id 밖이 바뀌었다 — {text!r}"

    def rejects_id(old, new, why):
        """id 줄이 없거나 이미 번호 → REJECT · 사유 · 무기록(entries · INDEX · 다음 ID 그대로)."""
        def fn(tmp):
            root, _ = mk(tmp, ["F-001-alpha"])
            ix(root, ["F-001-alpha"])
            before = snap(root)
            rc, _o, err = run_out(lambda: new_entry(root, "fresh", draft(tmp, head.replace(old, new) + "# F-NNN — 새 결함\n")))
            after = {k: v for k, v in snap(root).items() if k != LOCK_NAME}
            assert rc == REJECT and why in err and "아무것도 쓰지 않았다" in err, f"⛔ rc={rc} · 사유 {err!r}"
            assert after == {k: v for k, v in before.items() if k != LOCK_NAME}, f"⛔ 거부인데 레지스트리가 바뀌었다 — {sorted(after)}"
            assert run_out(lambda: new_entry(root, "next", entry_src(tmp)))[0] == OK and (root / "entries" / "F-002-next.md").is_file(), \
                "⛔ 거부 뒤 다음 ID 가 F-002 가 아니다"
        return fn

    def fake_claude(tmp, script):
        p = pathlib.Path(tmp) / "fake-claude"
        p.write_text(script, encoding="utf-8")
        p.chmod(0o755)
        return str(p)

    def c_observed_filled(tmp):
        mine = _fake_observed(pathlib.Path(tmp) / "obs", "fake-model-filled", "9.8.7-fake")
        root, _ = mk(tmp, ["F-001-alpha"])
        rc, _o, err = run_out(lambda: new_entry(root, "fresh", entry_src(tmp), env=mine["env"], projects_root=str(mine["projects"]),
                                                claude=str(mine["claude"]), timeout=5))
        assert rc == OK, f"⛔ rc={rc} — {err!r}"
        want = f"observed_with: fake-model-filled · cc 9.8.7-fake · fz {fz_version()}"
        assert observed_line(saved(root)) == want, f"⛔ {observed_line(saved(root))!r} ≠ {want!r}"

    def c_observed_kept(tmp):
        root, _ = mk(tmp, ["F-001-alpha"])
        mine = "observed_with: 손으로 적은 모델 · cc 1.0.0 · fz 0.1.0"
        s = draft(tmp, head.replace("status: open\n", f"status: open\n{mine}\n") + "# F-NNN — 새 결함\n")
        rc, _o, err = run_out(lambda: new_entry(root, "fresh", s, env=fake["env"], projects_root=str(fake["projects"]), claude=str(fake["claude"])))
        assert rc == OK, f"⛔ rc={rc} — {err!r}"
        text = saved(root)
        assert text.encode("utf-8") == s.read_text(encoding="utf-8").replace("F-NNN", "F-002").encode("utf-8"), \
            f"⛔ 있는 observed_with 를 건드렸다 — {text!r}"
        assert [ln for ln in text.splitlines() if ln.startswith("observed_with:")] == [mine], "⛔ observed_with 줄이 하나가 아니다"

    def c_observed_no_claude(tmp):
        root, _ = mk(tmp, ["F-001-alpha"])
        rc, _o, err = run_out(lambda: new_entry(root, "fresh", entry_src(tmp), env=fake["env"], projects_root=str(fake["projects"]),
                                                claude=str(pathlib.Path(tmp) / "no-such-claude")))
        assert rc == OK, f"⛔ 실행 파일 없음이 생성을 막았다 rc={rc} — {err!r}"
        want = f"observed_with: {fake['model']} · cc 미상 · fz {fz_version()}"
        assert observed_line(saved(root)) == want, f"⛔ {observed_line(saved(root))!r} ≠ {want!r}"

    def c_observed_timeout(tmp):
        root, _ = mk(tmp, ["F-001-alpha"])
        late = fake_claude(tmp, f"#!/bin/sh\nexec {shlex.quote(sys.executable)} -c \"import time; time.sleep(3); print('7.7.7-late')\"\n")
        t0 = time.monotonic()
        rc, _o, err = run_out(lambda: new_entry(root, "fresh", entry_src(tmp), env=fake["env"], projects_root=str(fake["projects"]),
                                                claude=late, timeout=0.3))
        took = time.monotonic() - t0
        assert rc == OK, f"⛔ 시간 초과가 생성을 막았다 rc={rc} — {err!r}"
        want = f"observed_with: {fake['model']} · cc 미상 · fz {fz_version()}"
        assert observed_line(saved(root)) == want and took < 2.5, f"⛔ {observed_line(saved(root))!r} ≠ {want!r} · {took:.1f}초"

    def c_observed_no_session(tmp):
        root, _ = mk(tmp, ["F-001-alpha"])
        rc, _o, err = run_out(lambda: new_entry(root, "fresh", entry_src(tmp), env={}, projects_root=str(fake["projects"]),
                                                claude=str(fake["claude"])))
        assert rc == OK, f"⛔ 세션 id 없음이 생성을 막았다 rc={rc} — {err!r}"
        want = f"observed_with: 미상 · cc {fake['version']} · fz {fz_version()}"
        assert observed_line(saved(root)) == want, f"⛔ {observed_line(saved(root))!r} ≠ {want!r}"

    def c_observed_isolated(tmp):
        """인자 없이 부른 `new_entry` 가 부른 실행 파일 · 읽은 projects 루트가 가짜뿐이다 — 가짜 밖은 실행 · 열거하지 않고 기록만 한다."""
        root, _ = mk(tmp, ["F-001-alpha"])
        runs, roots = [], []
        real_run, real_glob = subprocess.run, pathlib.Path.glob
        fake_root = fake["projects"].resolve()

        def spy_run(argv, *a, **kw):
            runs.append([str(x) for x in argv])
            if str(argv[0]) != str(fake["claude"]):
                raise OSError("self-test: 가짜 밖 실행 파일은 돌리지 않는다")
            return real_run(argv, *a, **kw)

        def spy_glob(self, pattern):
            if pattern.endswith(".jsonl"):
                roots.append(self.resolve())
                if self.resolve() != fake_root and fake_root not in self.resolve().parents:
                    return iter(())
            return real_glob(self, pattern)

        n0 = len(fake["calls"].read_text(encoding="utf-8").splitlines()) if fake["calls"].exists() else 0
        subprocess.run, pathlib.Path.glob = spy_run, spy_glob
        try:
            rc, _o, err = run_out(lambda: new_entry(root, "fresh", entry_src(tmp)))
        finally:
            subprocess.run, pathlib.Path.glob = real_run, real_glob
        assert rc == OK, f"⛔ rc={rc} — {err!r}"
        assert runs == [[str(fake["claude"]), "--version"]], f"⛔ 가짜 밖 실행 파일을 불렀다 — {runs!r}"
        assert roots and all(r == fake_root or fake_root in r.parents for r in roots), f"⛔ 가짜 밖 projects 루트를 읽었다 — {roots!r}"
        assert len(fake["calls"].read_text(encoding="utf-8").splitlines()) == n0 + 1, "⛔ 가짜 claude 가 한 번 불리지 않았다"
        want = f"observed_with: {fake['model']} · cc {fake['version']} · fz {fz_version()}"
        assert observed_line(saved(root)) == want, f"⛔ {observed_line(saved(root))!r} ≠ {want!r}"

    def c_dispose_applied_outside(tmp):
        """④ — 실제 CLI `--dispose applied-outside` → archive 이동 · APPLIED 넷째 칸 `applied-outside — 수동 처분(--dispose)` · INDEX 행 정리."""
        root, _ = mk(tmp, ["F-001-alpha", "F-002-beta"])
        ix(root, ["F-001-alpha", "F-002-beta"])
        r = subprocess.run([sys.executable, "-B", str(pathlib.Path(__file__).resolve()), "--root", str(root), "--dispose", "applied-outside",
                            "--id", "F-001", "--reason", "플러그인 밖에서 반영"], capture_output=True, text=True,
                           env=dict(os.environ, **{TEST_HOOK_ENV: ""}))
        assert r.returncode == OK, f"⛔ --dispose applied-outside rc={r.returncode} — {r.stderr[-300:]!r}"
        assert disposed(root, "applied-outside") == (True, False, 1, True, False), f"⛔ 처분 상태 {disposed(root, 'applied-outside')}"
        rows = [ln for ln in (root / "APPLIED.md").read_text(encoding="utf-8").splitlines() if "| F-001-alpha |" in ln]
        assert rows[0].split("|")[4].strip() == "applied-outside — 수동 처분(--dispose)", f"⛔ 넷째 칸 {rows[0]!r}"
        assert row("F-002-beta") in (root / "INDEX.md").read_text(encoding="utf-8"), "⛔ 무관한 INDEX 행이 지워졌다"

    def c_dispose_applied_outside_twice(tmp):
        """④ — 같은 처분 재실행은 기존 이어 가기 경로(무변경 수렴) · 다른 처분은 기존 거부 경로 · 어느 쪽이든 APPLIED 의 그 ID 행은 1개."""
        root, _ = mk(tmp, ["F-001-alpha", "F-002-beta"])
        ix(root, ["F-001-alpha", "F-002-beta"])
        assert dispose(root, "applied-outside", "F-001", "x") == OK, "⛔ 첫 처분 실패"
        ap1 = (root / "APPLIED.md").read_text(encoding="utf-8")
        rc2, _o, err2 = run_out(lambda: dispose(root, "applied-outside", "F-001", "x"))
        assert rc2 == OK and (root / "APPLIED.md").read_text(encoding="utf-8") == ap1, f"⛔ 같은 처분 재실행 rc={rc2} 또는 APPLIED 가 바뀌었다 — {err2!r}"
        rc3, _o, err3 = run_out(lambda: dispose(root, "rejected", "F-001", "y"))
        assert rc3 == REJECT and "이미 처분됐다" in err3 and (root / "APPLIED.md").read_text(encoding="utf-8") == ap1, f"⛔ 다른 처분 rc={rc3} — {err3!r}"
        assert disposed(root, "applied-outside") == (True, False, 1, True, False), f"⛔ 처분 상태 {disposed(root, 'applied-outside')}"
        assert dispose(root, "rejected", "F-002", "z") == OK, "⛔ F-002 처분 실패"
        rc4, _o, err4 = run_out(lambda: dispose(root, "applied-outside", "F-002", "w"))
        assert rc4 == REJECT and "이미 처분됐다" in err4 and disposed(root, "rejected", "F-002-beta")[2] == 1, \
            f"⛔ rejected 뒤 applied-outside rc={rc4} — {err4!r}"

    # ── F-1035 — 엔트리 도구가 번호 · INDEX 두 표 · 유형 대조 · 재관측 · 유형 표 정리를 맡는다
    def reg2(tmp, classes=(), queue=(), arc=(), live=("F-001-alpha",)):
        root = pathlib.Path(tmp) / "reg2"
        (root / "entries").mkdir(parents=True)
        for sl in live:
            (root / "entries" / f"{sl}.md").write_text(f"---\nid: {sl[:5]}\nfailure_class: base-class\n---\n# {sl}\n", encoding="utf-8")
        if arc:
            (root / ".archive").mkdir()
            for sl in arc:
                (root / ".archive" / f"{sl}.md").write_text(f"---\nid: {sl[:5]}\nfailure_class: base-class\n---\n", encoding="utf-8")
        (root / "APPLIED.md").write_text("# APPLIED\n\n| 날짜 | ID | 노트 | 처리 |\n|---|---|---|---|\n", encoding="utf-8")
        (root / "INDEX.md").write_text(
            "# INDEX\n\n## 대기열\n\n| ID | 날짜 | class | failure_class | 한 줄 | 탐지자 | status | 문서 |\n|----|---|---|---|---|---|---|---|\n"
            + "".join(f"{r}\n" for r in queue) + "\n---\n## 다음 ID\n\n쓰기 직전에 잰다\n\n## failure_class 목록\n\n"
            "| failure_class | 대기 엔트리 | 세션 수 | 비고 |\n|---|---|:---:|---|\n" + "".join(f"{r}\n" for r in classes), encoding="utf-8")
        return root

    def draft2(tmp, fclass, title="새 결함 — 꼬리", extra=""):
        s = pathlib.Path(tmp) / f"d-{fclass}.md"
        s.write_text(f"---\nid: F-NNN\ntitle: \"{title}\"\ndate: 2026-11-25\nclass: hole\nfailure_class: {fclass}\nstatus: open\n"
                     f"detector: lead\nexit_condition: 반영: 시험 조건\nobserved_with: m · cc x · fz y\n{extra}---\n# F-NNN — {title}\n",
                     encoding="utf-8")
        return s

    def section(text, head):
        return text.split(head, 1)[1].split("\n## ", 1)[0]

    def c_f1035_excl_next_id(tmp):
        """잰 번호를 잠금 밖 writer 가 다른 slug 로 쓰면 다음 번호 · 그 파일 바이트는 그대로 · 같은 번호 두 파일이 생기지 않는다."""
        root = reg2(tmp, classes=["| `base-class` | F-001 | 1 | x |"])
        g, real, fired = globals(), globals()["_test_hook"], []

        def fake(point, idx):
            if point == "new-entry-number" and not fired:
                fired.append(1)
                (idx.parent / "entries" / "F-002-foreign.md").write_bytes(b"foreign bytes\n")
        g["_test_hook"] = fake
        try:
            rc, out, err = run_out(lambda: new_entry(root, "fresh", draft2(tmp, "zzz-unique-shape"), new_class=True))
        finally:
            g["_test_hook"] = real
        names = sorted(q.name for q in (root / "entries").iterdir())
        assert rc == OK and names == ["F-001-alpha.md", "F-002-foreign.md", "F-003-fresh.md"], f"⛔ rc={rc} · {names} · {err!r}"
        assert (root / "entries" / "F-002-foreign.md").read_bytes() == b"foreign bytes\n", "⛔ 남의 파일 바이트를 바꿨다"

    def c_f1035_link_exists(tmp):
        """wave2 S17 — 디렉터리 재조회를 지난 뒤 `os.link` 직전에 같은 번호 · 같은 slug 파일이 생기면(FileExistsError) 다음 번호 ·
        그 파일 바이트 그대로 · INDEX 두 표에는 마지막 번호만 · 임시 파일 0. 위 셀은 다른 slug 를 심어 재조회에서 걸린다(이 갈래를 안 지난다)."""
        root = reg2(tmp, classes=["| `base-class` | F-001 | 1 | x |"])
        real, fired = os.link, []

        def racing(src, dst, *a, **k):
            if not fired:
                fired.append(str(dst))
                pathlib.Path(dst).write_bytes(b"foreign same-slug bytes\n")
            return real(src, dst, *a, **k)
        os.link = racing
        try:
            rc, out, err = run_out(lambda: new_entry(root, "fresh", draft2(tmp, "zzz-link-race-shape"), new_class=True))
        finally:
            os.link = real
        names = sorted(q.name for q in (root / "entries").iterdir())
        t = (root / "INDEX.md").read_text(encoding="utf-8")
        q, c = section(t, "## 대기열"), section(t, "## failure_class 목록")
        assert rc == OK and fired and names == ["F-001-alpha.md", "F-002-fresh.md", "F-003-fresh.md"], f"⛔ rc={rc} · {fired} · {names} · {err!r}"
        assert (root / "entries" / "F-002-fresh.md").read_bytes() == b"foreign same-slug bytes\n", "⛔ 경합한 남의 파일 바이트를 바꿨다"
        assert "| F-003 |" in q and "| F-002 |" not in q and "F-003" in c and "F-002" not in c, f"⛔ INDEX 번호: {q!r} · {c!r}"

    def c_f1035_concurrent_four(tmp):
        """wave2 S17 — `--new-entry` 프로세스 넷: A 를 번호 지점(훅 new-entry-number)에 붙잡아 둔 동안 B · C · D 는 그 지점에 오지 못한다
        (잠금이 번호 재기부터 두 표 쓰기까지를 묶는다) · A 를 풀면 서로 다른 번호 넷 · 대기열 +4 · 유형 표 +4.
        운에 맡긴 동시 실행은 잠금을 빼도 자주 통과한다 — 붙잡기로 경합 창을 연다. new_finding.py 를 쓰지 않는다 — 그 뒤 --strict 위생이
        이 가짜 레지스트리의 짧은 frontmatter 를 거부해 rc 가 쓰기 결과를 말하지 않는다."""
        root = reg2(tmp, classes=["| `base-class` | F-001 | 1 | x |"],
                    queue=["| F-001 | 2026-11-01 | `hole` | base-class | 옛 | lead | open | [F-001](entries/F-001-alpha.md) |"])
        sync = pathlib.Path(tmp) / "f1035-sync"
        sync.mkdir()
        hook = pathlib.Path(tmp) / "f1035-hook.py"
        hook.write_text("import os, pathlib, sys, time\n"
                        "d = pathlib.Path(os.environ['F1035_SYNC'])\n"
                        "if sys.argv[1] == 'new-entry-number':\n"
                        "    (d / (os.environ['F1035_WHO'] + '-at-number')).touch()\n"
                        "    while os.environ['F1035_WHO'] == 'A' and not (d / 'release').exists():\n"
                        "        time.sleep(0.05)\n", encoding="utf-8")
        me = os.path.abspath(__file__)

        def start(i, who):
            env = dict(os.environ, F1035_SYNC=str(sync), F1035_WHO=who, **{TEST_HOOK_ENV: f"{sys.executable} -B {hook}"})
            return subprocess.Popen([sys.executable, "-B", me, "--new-entry", str(root), "--slug", f"par-{i}",
                                     "--from", str(draft2(tmp, f"zzz-par-shape-{i}")), "--new-class"],
                                    stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=env)
        ps = [start(0, "A")]
        for _ in range(200):
            if (sync / "A-at-number").exists():
                break
            time.sleep(0.05)
        held = (sync / "A-at-number").exists()
        ps += [start(i, w) for i, w in ((1, "B"), (2, "C"), (3, "D"))]
        time.sleep(1.0)
        leaked = sorted(q.name for q in sync.iterdir() if q.name != "A-at-number")
        (sync / "release").touch()
        outs = [p.communicate(timeout=120)[0].decode("utf-8", "replace") for p in ps]
        ids = sorted(q.name[:5] for q in (root / "entries").iterdir())
        t = (root / "INDEX.md").read_text(encoding="utf-8")
        qr = sorted(ln.split("|")[1].strip() for ln in section(t, "## 대기열").splitlines() if ln.startswith("| F-"))
        cr = [ln for ln in section(t, "## failure_class 목록").splitlines() if ln.startswith("| `zzz-par-shape-")]
        assert held and not leaked, f"⛔ A 가 번호 지점에 있는 동안 다른 프로세스가 번호를 쟀다(잠금 밖): held={held} · {leaked}"
        assert [p.returncode for p in ps] == [0] * 4 and ids == ["F-001", "F-002", "F-003", "F-004", "F-005"], \
            f"⛔ rc={[p.returncode for p in ps]} · {ids} · {[o.strip().splitlines()[-1:] for o in outs]}"
        assert qr == ids and len(cr) == 4, f"⛔ 대기열 {qr} · 유형 행 {len(cr)}"

    def c_f1035_class_overlap(tmp):
        """유형 표와 낱말 2개 이상 겹치면 --recur · --new-class 없이는 REJECT · 후보를 찍고 아무것도 쓰지 않는다 · --new-class 면 쓴다."""
        root = reg2(tmp, classes=["| `runner-copy-tree-race` | F-001 | 1 | x |"])
        idx0 = (root / "INDEX.md").read_bytes()
        rc, out, err = run_out(lambda: new_entry(root, "fresh", draft2(tmp, "runner-tree-copy-conflict")))
        assert rc == REJECT and "runner-copy-tree-race" in out and "--recur" in err, f"⛔ 겹침 rc={rc} · {out!r} · {err!r}"
        assert sorted(q.name for q in (root / "entries").iterdir()) == ["F-001-alpha.md"] and (root / "INDEX.md").read_bytes() == idx0, "⛔ 거부인데 썼다"
        rc2, _o, err2 = run_out(lambda: new_entry(root, "fresh", draft2(tmp, "runner-tree-copy-conflict"), new_class=True))
        assert rc2 == OK and (root / "entries" / "F-002-fresh.md").is_file(), f"⛔ --new-class rc={rc2} · {err2!r}"
        rc3, _o, _e = run_out(lambda: new_entry(root, "other", draft2(tmp, "wholly-distinct-shape")))
        assert rc3 == OK, "⛔ 겹침 없는 유형을 플래그 없이 거부했다"

    def c_f1035_archived_class(tmp):
        """--prune-index 로 유형 표에서 빠진(배출만 남은) 유형도 대조한다 — 겹치면 후보 '(배출됨)' · 같은 이름 --new-class 거부 ·
        --recur 는 표에 새 행(세션 수 2)."""
        root = reg2(tmp, classes=["| `base-class` | F-001 | 1 | x |"], arc=("F-002-old",))
        (root / ".archive" / "F-002-old.md").write_text("---\nid: F-002\nfailure_class: runner-copy-tree-race\n---\n", encoding="utf-8")
        rc, out, err = run_out(lambda: new_entry(root, "fresh", draft2(tmp, "runner-tree-copy-conflict")))
        assert rc == REJECT and "runner-copy-tree-race  ←  F-002 (배출됨)" in out, f"⛔ 배출된 유형을 대조하지 않았다 rc={rc} · {out!r} · {err!r}"
        rc, _o, err = run_out(lambda: new_entry(root, "same", draft2(tmp, "runner-copy-tree-race"), new_class=True))
        assert rc == REJECT and "이미 있다" in err, f"⛔ 배출된 유형 이름으로 --new-class 를 받았다 rc={rc} · {err!r}"
        rc, _o, err = run_out(lambda: new_entry(root, "again", draft2(tmp, "runner-copy-tree-race"), recur="F-002"))
        t = (root / "INDEX.md").read_text(encoding="utf-8")
        assert rc == OK and "| `runner-copy-tree-race` | F-003 | 2 | 새 결함 |" in t, f"⛔ 배출된 유형 --recur rc={rc} · {t!r} · {err!r}"

    def c_f1035_recur_vs_new_class(tmp):
        """--recur = 그 유형 행 대기 엔트리 끝에 붙이고 세션 수 +1 · recurs_of 채움 / --new-class = 새 행 / 유형이 다르면 --recur 거부."""
        a = reg2(pathlib.Path(tmp) / "a", classes=["| `base-class` | F-001 | 1 | 비고 |"])
        rc, _o, err = run_out(lambda: new_entry(a, "again", draft2(tmp, "base-class"), recur="F-001"))
        t = (a / "INDEX.md").read_text(encoding="utf-8")
        body = (a / "entries" / "F-002-again.md").read_text(encoding="utf-8")
        assert rc == OK and "| `base-class` | F-001 · F-002 | 2 | 비고 |" in t and "recurs_of: F-001" in body, f"⛔ --recur rc={rc} · {t!r} · {err!r}"
        b = reg2(pathlib.Path(tmp) / "b", classes=["| `base-class` | F-001 | 1 | 비고 |"])
        rc, _o, err = run_out(lambda: new_entry(b, "new", draft2(tmp, "brand-new-shape"), new_class=True, class_note="새 비고"))
        t = (b / "INDEX.md").read_text(encoding="utf-8")
        assert rc == OK and "| `brand-new-shape` | F-002 | 1 | 새 비고 |" in t and "| `base-class` | F-001 | 1 | 비고 |" in t, f"⛔ --new-class rc={rc} · {t!r}"
        rc, _o, err = run_out(lambda: new_entry(b, "mis", draft2(tmp, "brand-new-shape"), recur="F-001"))
        assert rc == REJECT and "≠" in err, f"⛔ 유형 다른 --recur rc={rc} · {err!r}"
        rc, _o, err = run_out(lambda: new_entry(b, "dup", draft2(tmp, "base-class"), new_class=True))
        assert rc == REJECT and "이미 있다" in err, f"⛔ 있는 유형에 --new-class rc={rc} · {err!r}"

    def c_f1035_recur_id_exact(tmp):
        """frontmatter recurs_of 첫 ID 가 --recur 와 같아야 쓴다 — 접두만 같은 ID(F-0012 대 --recur F-001)는 거부 · 같은 ID 는 통과."""
        a = reg2(pathlib.Path(tmp) / "a", classes=["| `base-class` | F-001 | 1 | 비고 |"])
        rc, _o, err = run_out(lambda: new_entry(a, "pre", draft2(tmp, "base-class", extra="recurs_of: F-0012\n"), recur="F-001"))
        assert rc == REJECT and "≠ --recur F-001" in err and not (a / "entries" / "F-002-pre.md").exists(), f"⛔ 접두 recurs_of rc={rc} · {err!r}"
        rc, _o, err = run_out(lambda: new_entry(a, "same", draft2(tmp, "base-class", extra="recurs_of: [F-001]\n"), recur="F-001"))
        assert rc == OK, f"⛔ 같은 recurs_of rc={rc} · {err!r}"

    def recur_first_id(with_index):
        def c(tmp):
            """frontmatter recurs_of 첫 ID 가 --recur 와 다르면 INDEX 가 있든 없든 쓰기 전에 거부한다 — 본문 · INDEX 무변경(F-1055)."""
            a = reg2(pathlib.Path(tmp) / "a", classes=["| `base-class` | F-001 | 1 | 비고 |"])
            if not with_index:
                (a / "INDEX.md").unlink()
            idx0 = (a / "INDEX.md").read_bytes() if with_index else None
            rc, _o, err = run_out(lambda: new_entry(a, "pre", draft2(tmp, "base-class", extra="recurs_of: F-0012\n"), recur="F-001"))
            names = sorted(q.name for q in (a / "entries").iterdir())
            idx1 = (a / "INDEX.md").read_bytes() if (a / "INDEX.md").exists() else None
            assert rc == REJECT and "≠ --recur F-001" in err and names == ["F-001-alpha.md"] and idx1 == idx0, \
                f"⛔ INDEX {'있음' if with_index else '없음'} rc={rc} · {names} · INDEX 바뀜 {idx1 != idx0} · {err!r}"
            rc, _o, err = run_out(lambda: new_entry(a, "ghost", draft2(tmp, "base-class"), recur="F-099"))
            assert rc == REJECT and "어디에도 없다" in err and not (a / "entries" / "F-002-ghost.md").exists(), f"⛔ 없는 --recur rc={rc} · {err!r}"
            rc, _o, err = run_out(lambda: new_entry(a, "same", draft2(tmp, "base-class", extra="recurs_of: [F-001]\n"), recur="F-001"))
            assert rc == OK, f"⛔ 같은 recurs_of 를 거부했다 rc={rc} · {err!r}"
        return c

    def c_f1035_index_both_tables(tmp):
        """대기열 표 끝에 8열 행 · 유형 표에 행 — 다른 절에 넣지 않는다 · 한 줄 기본값 = 제목의 ` — ` 앞."""
        root = reg2(tmp, classes=["| `base-class` | F-001 | 1 | x |"],
                    queue=["| F-001 | 2026-11-01 | `hole` | base-class | 옛 | lead | open | [F-001](entries/F-001-alpha.md) |"])
        rc, _o, err = run_out(lambda: new_entry(root, "fresh", draft2(tmp, "solo-shape-here"), new_class=True))
        t = (root / "INDEX.md").read_text(encoding="utf-8")
        q = [ln for ln in section(t, "## 대기열").split("\n") if ln.startswith("|")]
        want = "| F-002 | 2026-11-25 | `hole` | solo-shape-here | 새 결함 | lead | open | [F-002](entries/F-002-fresh.md) |"
        assert rc == OK and q[-1] == want and len(q) == 4 and want not in section(t, "## failure_class 목록"), f"⛔ 대기열 행 rc={rc} · {q!r} · {err!r}"
        assert "| `solo-shape-here` | F-002 | 1 | 새 결함 |" in section(t, "## failure_class 목록"), f"⛔ 유형 표 행: {t!r}"

    def c_f1035_index_fail_rollback(tmp):
        """INDEX 쓰기가 실패하면 방금 쓴 엔트리를 지운다(UNRUN) · INDEX 그대로 · 재실행이 같은 번호를 쓴다."""
        root = reg2(tmp, classes=["| `base-class` | F-001 | 1 | x |"])
        idx0 = (root / "INDEX.md").read_bytes()
        g, real = globals(), globals()["_test_hook"]

        def fake(point, idx):
            if point == "index-add":
                raise OSError("시험 — INDEX 쓰기 실패")
        g["_test_hook"] = fake
        try:
            rc, _o, err = run_out(lambda: new_entry(root, "fresh", draft2(tmp, "solo-shape-here"), new_class=True))
        finally:
            g["_test_hook"] = real
        assert rc == UNRUN and "지웠다" in err and sorted(q.name for q in (root / "entries").iterdir()) == ["F-001-alpha.md"], \
            f"⛔ 실패 뒤 엔트리가 남았다 rc={rc} · {err!r}"
        assert (root / "INDEX.md").read_bytes() == idx0, "⛔ 실패인데 INDEX 가 바뀌었다"
        rc2, _o, _e = run_out(lambda: new_entry(root, "fresh", draft2(tmp, "solo-shape-here"), new_class=True))
        assert rc2 == OK and (root / "entries" / "F-002-fresh.md").is_file(), "⛔ 재실행이 같은 번호를 쓰지 않았다"

    def c_f1035_reobserve(tmp):
        """--reobserve = `## 재관측 <k>` 절(k = 기존 수 + 1) + last_observed 갱신(없으면 넣는다) · 배출된 ID 는 거부."""
        root = reg2(tmp, live=("F-001-alpha", "F-002-beta"))
        a = root / "entries" / "F-001-alpha.md"
        a.write_text("---\nid: F-001\nlast_observed: 2026-01-01\n---\n# F-001\n\n## 재관측 1 — 2026-01-01\n\n옛 관측\n", encoding="utf-8")
        s = pathlib.Path(tmp) / "obs.md"
        s.write_text("새 관측 한 줄\n", encoding="utf-8")
        rc, _o, err = run_out(lambda: reobserve(root, "F-001", s, today="2026-12-15"))
        t = a.read_text(encoding="utf-8")
        assert rc == OK and "last_observed: 2026-12-15" in t and "2026-01-01\n---" not in t and t.rstrip().endswith("## 재관측 2 — 2026-12-15\n\n새 관측 한 줄"), \
            f"⛔ 재관측 rc={rc} · {t!r} · {err!r}"
        rc, _o, _e = run_out(lambda: reobserve(root, "F-002", s, today="2026-12-15"))
        t2 = (root / "entries" / "F-002-beta.md").read_text(encoding="utf-8")
        assert rc == OK and "last_observed: 2026-12-15\n---" in t2 and "## 재관측 1 — 2026-12-15" in t2, f"⛔ 첫 재관측: {t2!r}"
        rc, _o, err = run_out(lambda: reobserve(root, "F-009", s))
        assert rc == REJECT and "--recur" in err, f"⛔ 없는 ID rc={rc}"

    def c_f1035_prune_type_table(tmp):
        """--prune-index 가 유형 표 칸에서 떠난 ID 를 빼고 빈 행을 지운다 · 주석 안 ID · live ID 는 남긴다 · 재실행 무변경."""
        root = reg2(tmp, live=("F-003-c", "F-004-d"), arc=("F-001-a", "F-002-b"),
                    classes=["| `a` | F-001 · F-003 | 2 | x |", "| `b` | F-002 | 1 | y |", "| `c` | F-004 (앞선 F-002 · .archive) | 1 | z |"])
        rc, out, err = run_out(lambda: prune_index(root))
        t = (root / "INDEX.md").read_text(encoding="utf-8")
        assert rc == OK and "| `a` | F-003 | 2 | x |" in t and "| `b` |" not in t and "| `c` | F-004 (앞선 F-002 · .archive) | 1 | z |" in t, \
            f"⛔ 유형 표 rc={rc} · {t!r} · {out!r} · {err!r}"
        b = (root / "INDEX.md").read_bytes()
        rc2, out2, _e = run_out(lambda: prune_index(root))
        assert rc2 == OK and (root / "INDEX.md").read_bytes() == b and "-0행" in out2, f"⛔ 재실행이 바꿨다: {out2!r}"

    def c_s3_new_entry_owner(tmp):
        """S3 — --new-entry 는 owner 표 밖 값을 거부하고(아무것도 쓰지 않는다) 표 안 값 · `project-claude-md:<이름>` 은 받는다."""
        root = reg2(tmp, classes=["| `base-class` | F-001 | 1 | x |"])
        idx0 = (root / "INDEX.md").read_bytes()
        rc, _o, err = run_out(lambda: new_entry(root, "bad", draft2(tmp, "owner-probe-one", extra="owner: self\n"), new_class=True))
        assert rc == REJECT and "owner" in err and (root / "INDEX.md").read_bytes() == idx0 and not (root / "entries" / "F-002-bad.md").exists(), \
            f"⛔ 표 밖 owner rc={rc} · {err!r}"
        rc, _o, err = run_out(lambda: new_entry(root, "ok", draft2(tmp, "owner-probe-two", extra="owner: project-claude-md:demo\n"), new_class=True))
        assert rc == OK and (root / "entries" / "F-002-ok.md").is_file(), f"⛔ 표 안 owner 를 거부했다 rc={rc} · {err!r}"

    for n, f in [("s3-new-entry-owner-vocab", c_s3_new_entry_owner),
                 ("f1035-excl-next-id", c_f1035_excl_next_id), ("f1035-link-exists-next-id", c_f1035_link_exists),
                 ("f1035-concurrent-four", c_f1035_concurrent_four), ("f1035-class-overlap-needs-choice", c_f1035_class_overlap),
                 ("f1035-recur-vs-new-class", c_f1035_recur_vs_new_class), ("f1035-recur-id-exact", c_f1035_recur_id_exact), ("f1035-index-both-tables", c_f1035_index_both_tables),
                 ("f1055-recur-first-id-index-missing", recur_first_id(False)), ("f1055-recur-first-id-index-present", recur_first_id(True)),
                 ("f1035-overlap-sees-archived-class", c_f1035_archived_class),
                 ("f1035-index-fail-rollback", c_f1035_index_fail_rollback), ("f1035-reobserve-section-and-date", c_f1035_reobserve),
                 ("f1035-prune-type-table", c_f1035_prune_type_table)]:
        cases += 1
        case(n, f)

    for n, f in [("new-entry-keeps-body-placeholder", c_body_placeholder), ("new-entry-quoted-commented-id", c_quoted_commented_id),
                 ("new-entry-inline-tick-h1", c_inline_tick_h1),
                 ("new-entry-keeps-fenced-example", c_fenced_example),
                 ("new-entry-legacy-f000", c_legacy_f000), ("new-entry-h1-missing-ok", c_h1_missing),
                 ("new-entry-rejects-missing-id", rejects_id("id: F-NNN\n", "", "`id:` 줄이 없다")),
                 ("new-entry-rejects-numbered-id", rejects_id("id: F-NNN\n", "id: F-123\n", "이미 번호다")),
                 ("new-entry-rejects-id-tail", rejects_id("id: F-NNN\n", "id: F-NNN extra\n", "자리표시가 아니다")),
                 ("new-entry-rejects-duplicate-id", rejects_id("id: F-NNN\n", "id: F-NNN\nid: F-NNN\n", "줄이 2개다")),
                 ("observed-with-filled", c_observed_filled), ("observed-with-kept", c_observed_kept),
                 ("observed-with-no-claude", c_observed_no_claude), ("observed-with-timeout", c_observed_timeout),
                 ("observed-with-no-session", c_observed_no_session), ("observed-with-selftest-isolated", c_observed_isolated),
                 ("dispose-applied-outside", c_dispose_applied_outside), ("dispose-applied-outside-twice", c_dispose_applied_outside_twice)]:
        cases += 1
        case(n, f)

    # ⛔ 분모를 세어서 인쇄한다 — 상수로 적으면 케이스를 늘렸을 때 문구가 거짓이 된다
    print(f"self-test {len(passed)}/{cases} 통과")
    for p in passed:
        print(f"  ok   {p}")
    for f in failed:
        print(f"  FAIL {f}")
    return OK if not failed else REJECT


def build_parser() -> argparse.ArgumentParser:
    """CLI 인자 정의 — new_finding.py 가 같은 정의로 새 엔트리 루트를 읽는다(쓰는 루트와 감사하는 루트가 한 정의 · F-1055)."""
    ap = argparse.ArgumentParser(description="릴리즈 Closes: → fz-findings 배출")
    ap.add_argument("--root", type=pathlib.Path, help="레지스트리 루트 (entries/·APPLIED.md 보유)")
    ap.add_argument("--note", type=pathlib.Path, help="릴리즈 노트 경로")
    ap.add_argument("--version", default="", help="APPLIED 행에 적을 버전/날짜")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--audit", type=pathlib.Path, metavar="ROOT", help="manifest ↔ APPLIED 대조 + 위생 검사 기본 모드")
    ap.add_argument("--resolve-pending", type=pathlib.Path, metavar="ROOT",
                    help="⛔ 설명되지 않은 중단(pending)을 사람 판정으로 확정한다 — 유실분은 `lost` 로 남긴다")
    ap.add_argument("--prune-index", type=pathlib.Path, metavar="ROOT",
                    help="archive 에 있는 slug 의 INDEX 대기열 행을 전부 지운다 (일괄 정리 — INDEX.md 만 바꾼다)")
    ap.add_argument("--keep", default="", metavar="ID,...",
                    help="--prune-index 에서 지우지 않을 ID 또는 full slug (쉼표 구분)")
    ap.add_argument("--manifest", type=pathlib.Path)
    ap.add_argument("--dispose", choices=DISPOSE_KINDS, help="README §1 수동 처분 — --root · --id · --reason 과 함께")
    ap.add_argument("--id", default="", metavar="F-NNN")
    ap.add_argument("--reason", default="")
    ap.add_argument("--new-entry", type=pathlib.Path, metavar="ROOT",
                    help="잠금 아래 다음 ID 로 새 엔트리를 쓴다 — --slug · --from 과 함께 (F-398)")
    ap.add_argument("--slug", default="")
    ap.add_argument("--from", dest="src", type=pathlib.Path, metavar="FILE",
                    help="--new-entry 본문 — frontmatter `id:` · 첫 H1 머리의 `F-NNN`(옛 `F-000`) 자리표시만 배정 ID 로 바꾼다 · "
                         "`observed_with:` 가 없으면 채운다 · --reobserve 는 붙일 관측 글")
    ap.add_argument("--recur", default=None, metavar="F-NNN", help="--new-entry — 그 엔트리의 유형에 붙인다(recurs_of 를 채운다 · F-1035)")
    ap.add_argument("--new-class", action="store_true", help="--new-entry — 유형 표에 새 행(겹치는 유형이 있어도 새 유형으로)")
    ap.add_argument("--line", default=None, help="--new-entry — INDEX 대기열 '한 줄' (없으면 제목의 ` — ` 앞)")
    ap.add_argument("--class-note", default=None, help="--new-entry --new-class — 유형 표 비고(없으면 한 줄)")
    ap.add_argument("--reobserve", default=None, metavar="F-NNN", help="--root · --from 과 함께 — 재관측 절 + last_observed (F-1035)")
    ap.add_argument("--self-test", action="store_true")
    return ap


def main():
    ap = build_parser()
    argv = sys.argv[1:]
    if argv[:1] == ["--with-lock"]:          # `--with-lock ROOT -- 명령…` — 명령 인자를 argparse 가 먹지 않게 먼저 가른다
        if len(argv) < 3 or argv[2] != "--":
            log("UNRUN: 사용법 --with-lock ROOT -- 명령 …")
            return UNRUN
        return with_lock(pathlib.Path(argv[1]), argv[3:])
    a = ap.parse_args(argv)
    try:
        return _run(a, ap)
    except OSError as e:
        # ⛔ 열거 · 읽기 실패를 빈 목록이나 거부로 읽지 않는다 — 판정 불가다(F-271)
        log(f"UNRUN: 레지스트리를 읽지 못했다 — {e} (⛔ 통과도 거부도 아니다)")
        return UNRUN


def _run(a, ap):
    writes = [f for f, v in (("--dispose", a.dispose), ("--new-entry", a.new_entry), ("--prune-index", a.prune_index),
                             ("--resolve-pending", a.resolve_pending), ("--reobserve", a.reobserve)) if v]
    if a.dry_run and writes:
        # ⛔ 이 경로들에는 dry-run 이 없다 — 플래그를 조용히 무시하면 '미리 보기' 로 부른 호출이 레지스트리를 쓴다
        ap.error(f"--dry-run 은 Closes 배출(--note)에만 있다 — {writes[0]} 는 바로 쓴다. 미리 보려면 --dry-run 없이 대상 엔트리를 먼저 읽는다")
    if a.new_entry:
        if not a.slug or not a.src:
            ap.error("--new-entry 는 --slug 와 --from 이 필요하다")
        if a.recur and a.new_class:
            ap.error("--recur 와 --new-class 는 함께 쓰지 않는다")
        return new_entry(a.new_entry, a.slug, a.src, recur=a.recur, new_class=a.new_class, line=a.line, class_note=a.class_note)
    if a.reobserve:
        if not a.root or not a.src:
            ap.error("--reobserve 는 --root 와 --from 이 필요하다")
        return reobserve(a.root, a.reobserve, a.src)
    if a.dispose:
        if not a.root:
            ap.error("--dispose 는 --root 가 필요하다")
        return dispose(a.root, a.dispose, a.id, a.reason)
    if a.keep and not a.prune_index:
        ap.error("--keep 은 --prune-index 와 함께만 쓴다")
    if a.self_test:
        return self_test()
    if a.audit:
        mani = a.manifest or (a.audit / ".eject-manifest.json")
        return audit_cli(a.audit, mani)
    if a.resolve_pending:
        return resolve_pending(a.resolve_pending)
    if a.prune_index:
        return prune_index(a.prune_index, frozenset(t for t in re.split(r"[,\s]+", a.keep) if t))
    if not a.root or not a.note:
        ap.error("--root 와 --note 가 필요하다 (또는 --self-test / --audit)")
    return eject(a.root, a.note, a.version or "unversioned", a.dry_run)


if __name__ == "__main__":
    sys.exit(main())
