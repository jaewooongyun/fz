#!/usr/bin/env python3
# diff-parse: not-a-diff — `startswith("+")` 는 기준선 추적 재실행의 셸 xtrace 줄(PS4 `+ `) 판별이다(F-773). diff 를 파싱하지 않는다
"""fz 완료 게이트 판정기 — 완료를 선언이 아니라 프로세스 결과로 증명한다.

⛔ 본 스크립트가 **실행 문법·exit·한계값의 SSOT**다. `modules/gates.md`는 수명주기·배선을
   담고 문법은 요약만 둔다 (권위는 여기). 이유: 같은 사실을 두 곳에 쓰면 드리프트한다
   (플러그인 자체 감사 F-025 — 정적 계약이 존재만 검사해 모순을 통과시킨 사례).

판정 계약 (⛔ 둘 다여야 통과):
  1. 프로세스가 exit 0 으로 끝난다
  2. EXPECT: 가 stdout+stderr 결합 출력에 **부분 문자열로** 포함된다
  exit 0 만 보면 "실행됐다"만 증명하고, EXPECT 만 보면 실패한 프로세스가 에러 텍스트에
  성공 토큰을 담았을 때 통과한다.

exit code 4분 (⛔ 판정의 fail-open 금지 / 인프라 부재의 fail-open 허용):
  0 = satisfied         전 게이트 충족
  1 = unmet             판정 결과. timeout·출력초과·EXPECT불일치·exit≠0 포함
  3 = invalid-ledger    fz 가 만든 원장의 계약 위반. 평가 불가는 통과가 아니다 → 차단
  2 = infrastructure    사용법 오류·파일 부재. 세션 감금이 게이트 누락보다 나쁘다 → 통과

⛔ 2 와 3 의 구분: 원장 *내용*의 위반은 3, 원장에 도달하지 못한 환경 문제는 2.
   `lint_contracts.py` 의 "2 = configuration/parse error" 3분 구조를 확장한 것.

STATE planned(승인·미착수 — F-190): `--status` 만 no-op(exit 0)이고 실행·`--only`·`--confirm` 은 3 이다.
   착수는 `--set-state active`. 전이 간선과 전제는 `TRANSITIONS` 가 정본이다.

정규식 미지원 — Python `re` 에 타임아웃이 없어 파멸적 백트래킹을 막을 수 없다. 원장을 fz 가
생성하므로 정규식이 필요 없고, 지원하지 않으면 그 실패 유형이 통째로 사라진다.

Python 3.9+ (macOS 시스템 python3 기준). 표준 라이브러리 전용.
루트는 자기 위치에서 해석한다(CWD 비의존).
"""
from __future__ import annotations
# fz-readers: waived fence=1,shell=1 — 러너 본문의 if · fi 짝을 세려고 heredoc 본문만 뺀다(짝이 안 맞으면 판정하지 않는다) · 계획 문서(plan.md)의 게이트 블록을 울타리 밖에서 읽는다(모든 계획의 완료 판정기 — 규칙 변경은 별도 범위 · 레지스트리 · 릴리즈 노트 밖 문서)
import argparse
import builtins
import concurrent.futures
import contextlib
import functools
import glob
import hashlib
import io
import json
import os
import re
import shlex
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import types
import time
import uuid
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import shell_tokens  # noqa: E402 — 형제 모듈(셸 토크나이저 — 표준 라이브러리만 쓴다)
from tree_key import (_CLI_CACHE, GATE_TIMEOUT_ENV, HASH_LEN, RUNNER_CACHE_ENV, RUNNER_FRESH_ENV, RUNNER_NOTICE_ENV,   # noqa: E402 — 통과 기록의 지문은 잎 모듈에 있다
                      cli_version, env_fingerprint, item_digest, path_fingerprint, sha, tree_fingerprint)

try:
    import fcntl
except ImportError:      # POSIX 밖 — 사건 기록은 잠금 없이 O_APPEND 한 번 쓰기만 남는다
    fcntl = None

ROOT = Path(__file__).resolve().parent.parent  # scripts/ → 플러그인 루트

# ── 한계값 (⛔ single source — 문서가 아니라 여기가 정답) ────────────────────
DEFAULT_TIMEOUT_S = 120        # 게이트 1개 기본 상한
MIN_PER_CHECK_S = 2            # 총예산 배분 시 하한
MAX_OUTPUT_BYTES = 1024 * 1024  # 앞부분 보존 상한 — 넘으면 그 뒤는 꼬리만 남긴다(F-1136)
TAIL_BYTES = 256 * 1024         # 상한을 넘은 출력의 꼬리 — 성공 토큰은 끝에 온다
HARD_OUTPUT_BYTES = 64 * MAX_OUTPUT_BYTES   # 폭주 상한 — 넘으면 죽이고 미판정
DRAIN_GRACE_S = 1.0            # killpg 후 파이프 강제 종료까지의 유예

STATES = ("active", "ready_for_review", "closed")
# ⛔ `planned`(승인·미착수 — F-190)는 위 튜플에 넣지 않는다. STATES 는 **완료 주장의 순서**다 — 넣으면 순서
#    산술이 `active → planned` 를 '역행(자유)' 으로 읽어 진행 기록이 있는 원장도 착수 전으로 되돌릴 수 있고,
#    전제가 간선이 아니라 튜플 위치에서 우연히 나온다. 그래서 STATE 전이는 아래 표가 **간선마다 전제를** 적는다.
PLANNED = "planned"
STATE_VALUES = (PLANNED,) + STATES      # 파서가 받는 값 — 순서 산술에는 쓰지 않는다
# `released <tag>`(F-344) — 릴리스 시점 사실을 박은 원장. 실행 · `--reverify` 는 CHECK 를 다시 돌리지 않고 기록으로 판정한다
#    (그 시점 SHA · 버전을 박은 CHECK 는 이후 어떤 트리에서도 재통과할 수 없다 — 다시 돌리면 FAIL 강등만 남는다)
RELEASED = "released"
RELEASED_RE = re.compile(r"released[ \t]+(\S+)\Z")
# 진입 경로는 한 곳에서 정한다: 원장 생성(`render_ledger` · 손으로 쓴 draft)은 INITIAL_STATE, `--finalize` 는 STATE 를
# **쓰지 않는다**(확정은 승인이지 착수 판정이 아니다 — 진행 기록이 있는 원장을 다시 확정해도 planned 가 되지 않는다),
# planned 는 `--set-state planned` 한 경로(아래 간선과 그 전제)로만 들어간다.
INITIAL_STATE = "active"
# (현재, 목표) → (전제, 화살표). 표에 없는 간선은 거부한다. 전제: None = 증명 불요(역행 · 착수)
TRANSITIONS = {
    ("active", "ready_for_review"): ("all-met", "→"),                 # /fz-code — 전 Step 충족
    ("ready_for_review", "closed"): ("all-met-none-deferred", "→"),   # /fz-review — 재검증 통과 · 미룸 0
    ("ready_for_review", "active"): (None, "←"),                      # 역행 — 재작업을 막지 않는다
    ("closed", "ready_for_review"): (None, "←"),
    ("closed", "active"): (None, "←"),
    ("active", PLANNED): ("approved-no-work", "←"),                   # /fz-plan 4.5 — 승인 · 진행 기록 0
    (PLANNED, "active"): (None, "→"),                                 # /fz-code Phase 0.4 — 착수는 완료 주장이 아니다
    ("closed", RELEASED): ("all-met-none-deferred", "→"),             # 릴리스 뒤 시점 고정(F-344)
    (RELEASED, "closed"): (None, "←"),
    (RELEASED, "active"): (None, "←"),
}
# 진행 기록이 있던 게이트가 재실행에서 떨어졌다는 기록(reverify 이력). `pending` 으로 되돌리면 미착수와 구별되지 않는다
DEMOTED_EVIDENCE = "pending; demoted"

EXIT_OK, EXIT_UNMET, EXIT_INFRA, EXIT_INVALID = 0, 1, 2, 3


def _path_contains(root_real: str, child_real: str) -> bool:
    """ROOT 가 child 를 소유하는가. 문자열 비교로 시작하되 실패하면 **inode 로 확인**한다.

    ⛔ 문자열 비교만 하면 대소문자 비구분 파일시스템(macOS APFS 기본)에서 거짓 위반이 난다 —
    실측: cwd 가 `dev/Work`, 헤더 ROOT 가 `dev/WORK` 인 원장 7건이 전부 "ROOT 하위에 없다"로
    차단됐다. `os.path.samefile` 은 True 였다(같은 inode, 다른 철자).
    `realpath` 는 심볼릭만 풀고 **철자는 보존**하므로 정규화로는 해결되지 않는다.

    보안 성질은 약해지지 않는다 — 양쪽이 이미 realpath 로 심볼릭이 풀린 뒤라
    `samefile` 은 문자열 조작으로 속일 수 없는 실제 동일성 판정이다.
    """
    try:
        if os.path.commonpath([root_real, child_real]) == root_real:
            return True
    except ValueError:          # 드라이브가 다르면 commonpath 가 던진다
        return False
    p = Path(child_real).parent
    while True:
        try:
            if p.is_dir() and os.path.samefile(str(p), root_real):
                return True
        except OSError:
            return False
        if p.parent == p:
            return False
        p = p.parent


class LedgerError(Exception):
    """원장 계약 위반 → exit 3."""


class InfraError(Exception):
    """원장에 도달하지 못한 환경 문제 → exit 2."""


def first_n(items, n: int, sep: str = ", ") -> str:
    """fz_readers.first_n 과 같은 답(fz_readers 자체 시험이 대조한다) — 훅 · 시험이 이 파일 하나만 적재해 형제 모듈을 부르지 않는다."""
    items = list(items)
    return sep.join(items[:n]) + (f" …외 {len(items) - n}건" if len(items) > n else "")


# ── 파서 ────────────────────────────────────────────────────────────────
GATE_RE = re.compile(r"^- \[( |x)\] ([A-Za-z0-9_.-]+): (.+)$")
ATTR_RE = re.compile(r"^  ([A-Z_]+): ?(.*)$")
HEADER_RE = re.compile(r"^([A-Z][A-Za-z_]*): ?(.*)$")
ABANDON_RE = re.compile(r"^ABANDON: ([A-Za-z0-9_.-]+)[ \t]*(.*)$")
# ⛔ `DEFER: <게이트> <릴리즈> <이유>` — 포기가 아니라 **예정**이다(F-328). 여러 릴리즈로 나눈 원장에서
#    뒤 릴리즈 게이트를 ABANDON 으로 적으면 수용 기준이 사라졌다는 거짓 기록이 된다.
#    `CURRENT_RELEASE:` 헤더와 다른 릴리즈의 DEFER 게이트는 판정·차단 대상이 아니다.
DEFER_RE = re.compile(r"^DEFER: ([A-Za-z0-9_.-]+) ([A-Za-z0-9_.-]+)[ \t]*(.*)$")
RELEASE_RE = re.compile(r"[A-Za-z0-9_.-]+\Z")

KNOWN_ATTRS = {
    "CHECK", "EXPECT", "CWD", "TIMEOUT", "MANUAL", "CRITERION",
    "CRITERION_HASH", "CONFIRMED", "APPROVED_ORACLE_HASH", "EVIDENCE",
    # ⛔ `TOOLS:` — 이 CHECK 가 필요로 하는 외부 명령 (쉼표 구분). 부재면 **미판정**이다 (S20).
    #    `shell=True` 라 도구가 없으면 셸이 exit 127 을 내는데, 그것을 **일반 실패로 기록하면
    #    "게이트가 깨졌다" 고 오귀속**한다 — 실제로는 판정 자체가 불가능했던 것이다.
    #    같은 오귀속이 `fz-findings F-288`(도구 부재를 문법 오류로 인쇄)에 기록돼 있다.
    "TOOLS",
    # ⛔ `ENV:` — 이 CHECK 가 요구하는 환경 변수 (쉼표 구분). 없거나 비면 **미판정**이다(F-342) — `TOOLS:` 와 같은 자리 · 같은 처리.
    #    `${NAME:?}` 로 막아 둔 CHECK 를 변수 없이 다시 돌리면 셸이 exit 127(dash 2)을 내고 그것을 FAIL 로 기록해
    #    통과 증거를 강등했다. CHECK 본문에서 추론하지 않는다(빈 값 · 대입 순서 · 리터럴이 추론을 틀리게 한다).
    #    선언(이름 목록)은 승인 해시 안이다(TOOLS 와 다르다 — `oracle_hash`). 하향 설치 전 이 줄을 지우면 재확정한다(modules/gates.md)
    "ENV",
    # ⛔ `SIDE_EFFECTS: none|tmp|writes — <사유>` — `--baseline-probe` 가 무변경 트리에서 이 CHECK 를 돌려도 되는가(F-455).
    #    none · tmp 만 돌리고 writes 는 제외 · 미선언은 UNRUN 이다(안전 기본). 선언하면 승인 해시 안이다(ENV 선례)
    "SIDE_EFFECTS",
    # ⛔ `PIN: <경로>[, …]` — 판정이 기대는 입력 파일(기대 표 · fixture)을 승인에 묶는다(F-408 → F-525 · opt-in). 경로는 ROOT 기준 ·
    #    절대 · `${ENV 선언 변수}/…` 셋뿐이고 CHECK 에서 추론하지 않는다. `PIN_DIGEST:` 는 `--finalize` 가 쓰는 그 내용 다이제스트다
    "PIN", "PIN_DIGEST",
    # ⛔ `ONCE: <사유>` — 1회성 게이트(동결 기준선 쓰기 등). 충족 뒤 `--reverify` 가 다시 돌리지 않는다(F-235 — 다시 돌려
    #    동결 기준선을 덮어쓰고 그 오염이 다른 게이트 판정을 느슨하게 했다). `--only` 로 이름을 대면 돈다. 선언은 승인 해시 안이다
    "ONCE",
    # ⛔ `INSTRUMENT_REVIEW: <검토 산출 파일> before <첫 측정 산출 glob>` — 이 CHECK 가 결론을 내는 측정 도구(A/B 계측 등)는 측정 전에
    #    이종 모델 적대 검토를 받았는가(F-779 · harness-engineering §5.6). 검토 파일 시각이 glob 에 맞는 가장 이른 측정 산출보다 앞서야
    #    CHECK 를 돈다 — 없거나 늦으면 FAIL. 경로는 게이트 CWD 기준. 선언은 승인 해시 안이다(ENV 선례)
    "INSTRUMENT_REVIEW",
}
ENV_NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_]*\Z")
PIN_VAR_RE = re.compile(r"\$\{([A-Za-z_][A-Za-z0-9_]*)\}/(.+)\Z")
DIGEST_RE = re.compile(r"[0-9a-f]{12}\Z")
SIDE_EFFECTS_RE = re.compile(r"(none|tmp)\Z|writes[ \t]*[—-][ \t]*\S")
INSTRUMENT_RE = re.compile(r"(\S+)[ \t]+before[ \t]+(\S+)\Z")
# ponytail: 측정 원장 판별은 `A/B` 낱말 하나다 — 다른 낱말로 적은 측정 원장은 --finalize 가 못 잡는다(선언은 저자 몫 · 낱말 목록을 넓히면 오탐)
#   · 반대로 측정이 아닌 게이트가 기능 이름으로 A/B 를 적으면 걸린다(2026-11-27 이 규칙을 시험하는 게이트 제목) — 낱말을 바꾼다 · 면제 칸은 두지 않는다
AB_WORD_RE = re.compile(r"(?<![\w/])A/B(?![\w/])")
BASELINE_HEADER = "BASELINE"
BASELINE_REQUIRED = "required"
BASELINE_SKIPPED = "skipped"


class Gate:
    def __init__(self, gid: str, title: str, checked: bool, line: int):
        self.id = gid
        self.title = title
        self.checked = checked
        self.line = line
        self.attrs = {}
        self.abandoned_reason = None
        self.deferred = None          # (릴리즈, 이유) — `DEFER:` 줄
        self.impl_root = ""           # 원장 헤더 IMPL_ROOT — 승인 도장이 묶는다(F-347)
        # ⛔ 이 게이트가 차지하는 원장 라인 번호(1-기반). **파서가 SSOT다.**
        #    별도 스캐너를 쓰면 파서와 문법이 갈린다 — 펜스 안의 예시가
        #    `- [ ] G1:` 모양이면 파서는 무시하는데 스캐너는 게이트로 읽어
        #    문서 예시가 `- [x]` 로 고쳐지고 증거까지 박혔다 (2026-08-25 실측).
        self.span = [line]
        self.attr_lines = {}          # 속성명 → 라인 번호

    @property
    def is_runnable(self) -> bool:
        return "CHECK" in self.attrs

    @property
    def is_manual(self) -> bool:
        return "MANUAL" in self.attrs

    def validate(self) -> None:
        has_check = "CHECK" in self.attrs
        has_expect = "EXPECT" in self.attrs
        if has_check != has_expect:
            missing = "EXPECT" if has_check else "CHECK"
            raise LedgerError(f"{self.id}: 실행 게이트에 {missing} 누락 — 둘 다 있어야 한다")
        if not has_check and not self.is_manual:
            raise LedgerError(f"{self.id}: CHECK/EXPECT 도 MANUAL 도 없다")
        if has_check and self.is_manual:
            raise LedgerError(f"{self.id}: CHECK 와 MANUAL 을 함께 쓸 수 없다")
        for key in ("CHECK", "EXPECT", "MANUAL", "TOOLS", "ENV", "ONCE"):
            if key in self.attrs and not self.attrs[key].strip():
                raise LedgerError(f"{self.id}: {key} 값이 비었다")
        # ⛔ **선언인데 발화하지 않는 형태를 막는다.** 수동 게이트는 셸 명령을 돌리지
        #    않으므로 `TOOLS:` 가 아무 일도 하지 않는다 — 사람 눈에는 전제가 선언된
        #    것처럼 보이는데 실제로는 no-op 이다. 이 플러그인이 반복해서 겪은 부류다
        #    (검사 코드가 있어도 발급처가 없어 한 번도 발화하지 않은 `CRITERION`).
        if "TOOLS" in self.attrs and not has_check:
            raise LedgerError(f"{self.id}: TOOLS 는 CHECK 가 있어야 의미가 있다 — 수동 게이트는 명령을 돌리지 않는다")
        if "ENV" in self.attrs:
            if not has_check:
                raise LedgerError(f"{self.id}: ENV 는 CHECK 가 있어야 의미가 있다 — 수동 게이트는 명령을 돌리지 않는다")
            bad = [t for t in (x.strip() for x in self.attrs["ENV"].split(",")) if not ENV_NAME.match(t)]
            if bad:
                raise LedgerError(f"{self.id}: ENV 항목이 환경 변수 이름이 아니다 — {bad[0]!r}")
        if "SIDE_EFFECTS" in self.attrs:
            if not has_check:
                raise LedgerError(f"{self.id}: SIDE_EFFECTS 는 CHECK 가 있어야 의미가 있다 — 수동 게이트는 명령을 돌리지 않는다")
            if not SIDE_EFFECTS_RE.match(self.attrs["SIDE_EFFECTS"].strip()):
                raise LedgerError(f"{self.id}: SIDE_EFFECTS 는 none · tmp · 'writes — <사유>' 중 하나 — "
                                  f"{self.attrs['SIDE_EFFECTS']!r}")
        if "INSTRUMENT_REVIEW" in self.attrs:
            if not has_check:
                raise LedgerError(f"{self.id}: INSTRUMENT_REVIEW 는 CHECK 가 있어야 의미가 있다 — 수동 게이트는 명령을 돌리지 않는다")
            if not INSTRUMENT_RE.match(self.attrs["INSTRUMENT_REVIEW"].strip()):
                raise LedgerError(f"{self.id}: INSTRUMENT_REVIEW 는 '<검토 산출 파일> before <첫 측정 산출 glob>' 꼴이다 — "
                                  f"{self.attrs['INSTRUMENT_REVIEW']!r}")
        if "PIN" in self.attrs:
            if not has_check:
                raise LedgerError(f"{self.id}: PIN 은 CHECK 가 있어야 의미가 있다 — 수동 게이트는 명령을 돌리지 않는다")
            envs = {t.strip() for t in self.attrs.get("ENV", "").split(",") if t.strip()}
            for item in pin_items(self):
                m = PIN_VAR_RE.match(item)
                rest = m.group(2) if m else item
                if m and m.group(1) not in envs:
                    raise LedgerError(f"{self.id}: PIN 루트 변수 {m.group(1)} 이 ENV 선언에 없다 — {item!r}")
                if "$" in rest or ".." in Path(rest).parts:
                    raise LedgerError(f"{self.id}: PIN 경로는 ROOT 기준 · 절대 · '${{ENV 변수}}/…' 만 — {item!r}")
            if not pin_items(self):
                raise LedgerError(f"{self.id}: PIN 값이 비었다")
        if "PIN_DIGEST" in self.attrs:
            if "PIN" not in self.attrs:
                raise LedgerError(f"{self.id}: PIN_DIGEST 는 PIN 선언과 함께만 — --finalize 가 쓴다")
            if not DIGEST_RE.match(self.attrs["PIN_DIGEST"].strip()):
                raise LedgerError(f"{self.id}: PIN_DIGEST 형식 오류 — {self.attrs['PIN_DIGEST']!r}")
        expect = self.attrs.get("EXPECT", "")
        # EXPECT 는 부분 문자열 매칭이다 (Python re 에 타임아웃이 없어 백트래킹을 막을 수 없다).
        # 저자가 정규식으로 착각하면 게이트가 영영 매칭되지 않으므로 알려야 한다.
        # ⛔ 단 `startswith("/")` 로 판정하면 `/tmp/result` 같은 **경로 리터럴**까지 거부한다.
        #    두 실패의 방향이 다르다 — 정규식을 리터럴로 취급하면 게이트가 빨갛게 실패해
        #    저자가 알아채지만, 경로를 정규식으로 오인해 거부하면 정당한 게이트가 원장
        #    검증 단계에서 통째로 막힌다. 애매하면 **드러나는 실패** 쪽으로 기운다.
        if expect.startswith("/") and len(expect) > 1:
            body, sep, tail = expect[1:].rpartition("/")
            if sep and body:
                # ⛔ 알려진 오거부: `/tmp/i` 처럼 마지막 구성요소가 플래그 문자만인
                #    **정당한 경로**는 거부된다. 해결책은 CWD 를 쓰거나 EXPECT 를 더
                #    긴 문맥으로 잡는 것이다. 완전한 경로/정규식 판별자는 존재하지 않는다.
                if tail and all(c in "imsxaLu" for c in tail):
                    # `/…/i` — 플래그 문자만 뒤따르는 형태. 정규식 의도가 분명하다.
                    raise LedgerError(
                        f"{self.id}: EXPECT 가 정규식 문법({expect!r}) — 부분 문자열만 지원한다."
                        " 경로 리터럴이면 뒤의 플래그 문자를 지우거나 CWD 를 쓴다")
                if not tail:
                    # `/var/log/` — 디렉토리 경로와 무플래그 정규식이 같은 모양이다.
                    #  판정 근거가 없으므로 리터럴로 두고 경고만 남긴다.
                    print(f"⚠️  {self.id}: EXPECT {expect!r} 는 정규식으로도 읽히는 모양이다."
                          " 부분 문자열로 취급한다", file=sys.stderr)
                elif any(c in body for c in "^$*+?[]()|\\"):
                    # `/foo/g`(JS 플래그)·`/^ok$/` 처럼 Python 플래그가 아닌 꼬리를
                    # 달았거나 본문에 메타문자가 있으면 정규식 의도가 강하다.
                    # ⛔ 거부하지 않는다 — `/tmp/[cache]` 같은 경로도 이 모양이다.
                    print(f"⚠️  {self.id}: EXPECT {expect!r} 에 정규식 메타문자가 있다."
                          " 부분 문자열로 취급한다 — 정규식은 지원하지 않는다", file=sys.stderr)
        cwd = self.attrs.get("CWD")
        if cwd is not None:
            if not cwd.startswith("/"):
                raise LedgerError(f"{self.id}: CWD 는 절대경로만 허용 — {cwd!r}")
            if ".." in Path(cwd).parts:
                raise LedgerError(f"{self.id}: CWD 에 traversal(..) 금지 — {cwd!r}")
        if "TIMEOUT" in self.attrs:
            try:
                v = int(self.attrs["TIMEOUT"])
            except ValueError:
                raise LedgerError(f"{self.id}: TIMEOUT 이 정수가 아니다")
            if not (1 <= v <= 86400):
                raise LedgerError(f"{self.id}: TIMEOUT 범위 1..86400 — {v}")


class Ledger:
    def __init__(self, path: Path, text: str, allow_unstamped: bool = False):
        self.path = path
        self.text = text
        # ⛔ `--finalize --only` 만 켠다 — 확정 원장에 새 게이트를 더한 직후의 도장 없는 상태를 읽어야
        #    그 게이트에 도장을 찍을 수 있다(F-334: 검증이 확정보다 먼저 돌아 정정 경로가 자기 거부에 걸렸다)
        self.allow_unstamped = allow_unstamped
        self.newline = "\r\n" if "\r\n" in text else "\n"
        self.headers = {}
        self.root = None          # _validate 가 정규화해 채운다
        self.release_tag = ""     # STATE: released <tag> 의 태그(F-344)
        self.gates = []
        self._parse()
        self._validate()

    def _parse(self) -> None:
        lines = self.text.replace("\r\n", "\n").split("\n")
        current = None
        in_fence = False
        for i, raw in enumerate(lines, start=1):
            if raw.lstrip().startswith("```"):
                in_fence = not in_fence
                continue
            if in_fence:
                continue

            m = GATE_RE.match(raw)
            if m:
                gate = Gate(m.group(2), m.group(3), m.group(1) == "x", i)
                if any(g.id == gate.id for g in self.gates):
                    raise LedgerError(f"중복 게이트 id: {gate.id} (line {i})")
                self.gates.append(gate)
                current = gate
                continue

            m = ATTR_RE.match(raw)
            if m is not None and current is None:
                # ⛔ 어느 게이트에도 속하지 않는 들여쓰기 속성은 **조용히 무시하지 않는다.**
                #    오타로 게이트 줄이 빠지면 그 게이트의 CHECK 가 통째로 사라지는데
                #    파서는 아무 말도 하지 않았다 (fail-closed 위반).
                raise LedgerError(
                    f"게이트에 속하지 않은 속성 {m.group(1)} (line {i}) — "
                    "게이트 줄이 빠졌거나 빈 줄로 블록이 끊겼다")
            if m and current is not None:
                key, val = m.group(1), m.group(2)
                if key not in KNOWN_ATTRS:
                    raise LedgerError(f"{current.id}: 미지 속성 {key} (line {i})")
                if key in current.attrs:
                    raise LedgerError(f"{current.id}: 속성 {key} 중복 (line {i})")
                current.attrs[key] = val
                current.span.append(i)
                current.attr_lines[key] = i
                continue

            m = ABANDON_RE.match(raw)
            if m:
                gid, reason = m.group(1), m.group(2).strip()
                if not reason:
                    raise LedgerError(f"ABANDON: {gid} 에 이유가 없다 (line {i})")
                target = next((g for g in self.gates if g.id == gid), None)
                if target is None:
                    raise LedgerError(f"ABANDON 대상 {gid} 이 원장에 없다 (line {i})")
                if target.deferred is not None:
                    raise LedgerError(f"{gid}: DEFER 와 ABANDON 을 함께 쓸 수 없다 (line {i}) — 예정과 포기는 다르다")
                target.abandoned_reason = reason
                target.span.append(i)
                current = None
                continue

            if raw.startswith("DEFER:"):
                # ⛔ 형식이 틀린 DEFER 를 조용히 흘리지 않는다 — 산문으로 떨어지면 미룸이 없던 일이 된다
                m = DEFER_RE.match(raw)
                if m is None or not m.group(3).strip():
                    raise LedgerError(f"DEFER 형식은 `DEFER: <게이트> <릴리즈> <이유>` 다 (line {i})")
                gid, rel, reason = m.group(1), m.group(2), m.group(3).strip()
                target = next((g for g in self.gates if g.id == gid), None)
                if target is None:
                    raise LedgerError(f"DEFER 대상 {gid} 이 원장에 없다 (line {i})")
                if target.deferred is not None:
                    raise LedgerError(f"{gid}: DEFER 중복 (line {i})")
                if target.abandoned_reason:
                    raise LedgerError(f"{gid}: ABANDON 과 DEFER 를 함께 쓸 수 없다 (line {i}) — 포기와 예정은 다르다")
                target.deferred = (rel, reason)
                target.span.append(i)
                current = None
                continue

            m = HEADER_RE.match(raw)
            if m and not self.gates:
                key = m.group(1)
                # ⛔ 중복 선언 거부. 마지막이 이기는 규칙이면 `STATE: closed` 를 한 줄
                #    append 해서 원장 전체를 no-op 으로 만들 수 있다 — `ABANDON:` 처럼
                #    흔적이 남는 이탈로가 아니라 **조용한 무력화**다. ROOT 중복도 같은 축으로
                #    실행 디렉토리를 바꾼다 (2026-08-25 실측: 둘 다 통과했다).
                if key in self.headers:
                    raise LedgerError(
                        f"헤더 {key} 중복 선언 (line {i}) — 마지막이 이기면 한 줄 append 로 "
                        "원장을 무력화할 수 있다")
                self.headers[key] = m.group(2).strip()
                continue

            if raw.strip() == "":
                current = None

    def _validate(self) -> None:
        if not self.gates:
            raise LedgerError("게이트가 0개 — ALL MET 이 아니라 오류다")
        root = self.headers.get("ROOT", "").strip()
        if not root:
            raise LedgerError("ROOT 헤더 부재 또는 빈 값 — 이 원장이 어느 WORK_DIR 것인지 확인 불가")
        # ⛔ modules/gates.md 가 "realpath 절대경로"를 선언하는데 코드가 존재만 봤다.
        #    상대경로·심볼릭·비정규 경로가 통과하면 ROOT 불일치 no-op 규칙이 성립하지 않는다.
        if not os.path.isabs(root):
            raise LedgerError(f"ROOT 는 절대경로여야 한다 — {root!r}")
        # ⛔ realpath **일치**를 요구하지 않는다. macOS 의 /var → /private/var 처럼
        #    정상 경로도 심볼릭을 거친다 (2026-08-24 실측: fixture 21건이 이것으로 깨졌다).
        #    필요한 것은 정규형 강요가 아니라 **소유 판정**이므로 양쪽을 realpath 로 정규화해 비교한다.
        real = os.path.realpath(root)
        if ".." in Path(root).parts:
            raise LedgerError(f"ROOT 에 traversal(..) 금지 — {root!r}")
        if not Path(real).is_dir():
            raise LedgerError(f"ROOT 디렉토리가 존재하지 않는다 — {root!r}")
        # 원장 파일이 그 ROOT 하위여야 한다 (소유 일치)
        ledger_real = os.path.realpath(str(self.path))
        if not _path_contains(real, ledger_real):
            raise LedgerError(
                f"원장이 ROOT 하위에 없다 — ROOT={real} / 원장={ledger_real}")
        # ⛔ 검증한 **정규** 경로를 저장하고 이후 전부 이것을 쓴다.
        #    검증은 realpath 로 하고 실행은 헤더 원문으로 하면 그 사이에 심볼릭을
        #    다른 디렉토리로 돌려 CHECK 를 딴 곳에서 돌릴 수 있다(TOCTOU). 증거 서명은
        #    바뀌지 않은 *표기*에만 묶이므로 나중 --status 는 met 으로 읽는다.
        self.root = real
        impl = self.headers.get("IMPL_ROOT")
        if impl is not None and not os.path.isabs(impl.strip()):
            raise LedgerError(f"IMPL_ROOT 는 절대경로여야 한다 — {impl!r} (F-347)")
        for g in self.gates:
            g.impl_root = (impl or "").strip()
        # ⛔ 확정본이면 실행 게이트 **전부** 도장이 있어야 한다. 일부만 찍히면
        #    안 찍힌 게이트는 CHECK 를 바꿔도 통과하므로, 부분 도장은 무도장보다 위험하다
        #    (도장이 있으니 보호받는다고 읽힌다).
        if self.headers.get("APPROVED", "").strip().lower() == "yes" and not self.allow_unstamped:
            naked = [g.id for g in self.gates
                     if g.is_runnable and "APPROVED_ORACLE_HASH" not in g.attrs]
            if naked:
                raise LedgerError(
                    f"확정 원장인데 승인 도장 없는 실행 게이트: {naked} — 그 게이트만 도장: "
                    f"`--finalize --only {','.join(naked)}` (다른 게이트의 계약이 바뀌었으면 거부된다)")
        state = self.headers.get("STATE")
        rel = RELEASED_RE.match(state or "")
        self.release_tag = rel.group(1) if rel else ""
        if state not in STATE_VALUES and not rel:
            raise LedgerError(f"STATE 는 {'/'.join(STATE_VALUES)} · released <tag> 중 하나 — 받은 값 {state!r}")
        cur = self.headers.get("CURRENT_RELEASE", "").strip()
        if cur and not RELEASE_RE.match(cur):
            raise LedgerError(f"CURRENT_RELEASE 형식 오류 — {cur!r}")
        if not cur and any(g.deferred for g in self.gates):
            raise LedgerError("DEFER 가 있는데 CURRENT_RELEASE 헤더가 없다 — 지금이 어느 릴리즈인지 모르면 미룸을 판정할 수 없다")
        # ⛔ 오타 난 BASELINE 헤더를 종전 원장으로 흘리지 않는다 — 그러면 기준선 요구가 소리 없이 꺼진다
        bl = self.headers.get(BASELINE_HEADER)
        if bl is not None and bl != BASELINE_REQUIRED and not re.match(BASELINE_SKIPPED + r"[ \t]*[—-][ \t]*\S", bl):
            raise LedgerError(f"BASELINE 헤더는 'required' 또는 'skipped — <사유>' — 받은 값 {bl!r}")
        for g in self.gates:
            g.validate()

    @property
    def state(self) -> str:
        return RELEASED if self.release_tag else self.headers["STATE"]


def load(path: Path, allow_unstamped: bool = False) -> Ledger:
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        raise InfraError(f"원장 파일 없음: {path}")
    except OSError as e:
        raise InfraError(f"원장 읽기 실패: {e}")
    return Ledger(path, text, allow_unstamped)


# ── 원장 발견 (Stop hook · health-check 공용) ─────────────────────────────
# ⛔ 깊이를 하나로 고정하지 않는다. `*/gates/plan.md`(깊이 2)만 보면
#    `{CWD}/gates/plan.md`(깊이 1)·`{CWD}/a/b/gates/plan.md`(깊이 3)를 놓치고
#    **조용히 통과**한다 (2026-08-25 실측: 4종 중 1종만 발견). 걷기(`walk_named`)가 깊이 0~3 을
#    모두 보고 상한을 분명히 둔다 — `rglob` 은 큰 트리에서 hook 을 늘어지게 만든다.
# ⛔ `tests` 를 넣는 이유 — fixture 원장은 **테스트 자산**이고 작업 원장이 아니다.
#    플러그인 루트에서 `--discover` 를 돌리면 `tests/fixtures/gates/` 가 "확정 원장 없는
#    gates 디렉토리"로 잡혀 진단이 매번 뜬다(2026-08-25 실측 — 위반은 아니지만 노이즈).
SKIP_DIRS = {".git", "node_modules", ".venv", "venv", "__pycache__", ".build", "tests"}
# ⛔ cwd **밖** 원장용 탈출로. hook 은 `cwd` 만 받으므로 워크트리에서 작업하고
#    원장이 리포 루트에 있으면 어떤 glob 으로도 못 찾는다 — 설계 한계다.
LEDGER_ENV = "FZ_GATES_LEDGER"
# ⛔ 발견 수에 상한을 두지 않는다(F-378). 8개에서 자르던 구판은 사전순 뒤(대개 최신 티켓)의 원장을 **말없이** 빼서, 그 원장이
#    이 세션의 미충족 원장이어도 Stop hook 이 통과했고 `--discover` 는 '원장 8건' 만 냈다. 걷기는 상한과 무관하게 전부 돈다 —
#    비용은 판정 쪽이므로 상한은 소비자가 정한다(hook 은 남의 원장 판정에만 상한 · `--discover` 는 파싱만이라 전부 본다).


def walk_named(root, tail: str, max_depth: int = 3, deadline=None, dirs: bool = False):
    """`root` 아래 깊이 0~`max_depth` 폴더 중 `tail`(`gates/plan.md` · `evidence/tools.md` · `gates`)을 가진 경로 — 얕은 깊이부터, 같은 깊이는 이름순.

    원장 찾기(`find_ledgers`)와 종료 훅의 상태 기록 찾기가 함께 쓰는 가지치기 걷기다. `SKIP_DIRS` 이름의 폴더에는 들어가지 않는다(그 아래를
    열거하지 않는다). 숨김 폴더(`.claude` 등)는 들어가고, 폴더 링크는 따라가되 깊이로 묶는다(순환 링크도 끝난다). `dirs` 면 `tail` 이 폴더인
    경로, 아니면 파일인 경로다. 경로는 `root` 에 이어 붙인 그대로다(resolve 는 부르는 쪽이 한다). 못 읽는 폴더 · 경로는 건너뛴다.

    - Parameters: deadline — `time.monotonic()` 값이면 폴더 하나를 보기 전마다 확인한다.
    - Returns: 경로 목록 · 마감을 넘겼으면 None(끝내지 못함 — '없음' 인 빈 목록과 다르다).
    - Note: 폴더 하나의 열거(`os.scandir` 한 번)는 끊을 수 없다 — 마감은 그 사이에서만 본다.
    """
    level, out = [Path(root)], []
    for depth in range(max_depth + 1):
        deeper = []
        for folder in level:
            if deadline is not None and time.monotonic() >= deadline:
                return None
            hit = folder / tail
            try:
                if hit.is_dir() if dirs else hit.is_file():
                    out.append(hit)
            except OSError:
                pass
            if depth == max_depth:
                continue
            try:
                with os.scandir(folder) as entries:
                    for e in entries:
                        try:
                            if e.name not in SKIP_DIRS and e.is_dir():
                                deeper.append(folder / e.name)
                        except OSError:
                            continue
            except OSError:
                continue
        level = sorted(deeper)
    return out


def ledger_name_warning(path: Path) -> str:
    """`gates/` 아래 원장 이름이 발견 규약(`plan.md` · `plan.draft.md`) 밖이면 경고 문장(F-384) — 아니면 빈 문자열.

    Stop 훅 · `--discover` 는 `walk_named(…, "gates/plan.md")` 로만 찾는다. 다른 이름의 원장은 미충족이 남아도
    세션 종료 판정에서 조용히 빠진다 — `FZ_GATES_LEDGER` 로 지정했으면 경고하지 않는다.
    """
    p = path.resolve()
    if p.parent.name != "gates" or p.name in ("plan.md", "plan.draft.md"):
        return ""
    listed = {str(Path(c.strip()).resolve()) for c in os.environ.get(LEDGER_ENV, "").split(os.pathsep) if c.strip()}
    if str(p) in listed:
        return ""
    return (f"WARN 원장 이름 {p.name}: Stop 훅 · --discover 는 gates/plan.md 만 찾는다 — 이 원장의 미충족은 "
            f"세션 종료 판정에서 빠진다(F-384) · plan.md 로 두거나 {LEDGER_ENV} 로 지정한다")


def find_ledgers(cwd, env_raw: str = "") -> tuple:
    """확정 원장 목록과 진단.

    ⛔ `plan.draft.md` 는 제외 — 확정 전이라 대상이 아니다.

    반환 `(원장들, 진단)`. 진단이 필요한 이유 — **게이트 미사용 세션과 "찾지 못함"이
    구분되지 않으면** 놓친 원장이 조용한 통과로 보인다. `gates/` 디렉토리가 아예 없으면
    게이트를 안 쓰는 세션이므로 조용히 통과하고, `gates/` 는 있는데 `plan.md` 가 없거나
    깊이 밖이면 그 사실을 남긴다.
    """
    cwd = Path(cwd)
    env_raw = (env_raw or "").strip()
    if env_raw:
        picked, missing = [], []
        for chunk in env_raw.split(os.pathsep):
            chunk = chunk.strip()
            if not chunk:
                continue
            cand = Path(chunk)
            if cand.is_file():
                picked.append(cand)
            else:
                missing.append(chunk)
        note = f"{LEDGER_ENV} 의 경로 {missing} 를 찾을 수 없다" if missing else ""
        return picked, note

    found = walk_named(cwd, "gates/plan.md")
    uniq = sorted({p.resolve() for p in found})
    if uniq:
        return uniq, ""

    # 원장은 없다 — `gates/` 자체가 없으면 게이트 미사용 세션이다(조용히 통과).
    for g in walk_named(cwd, "gates", dirs=True)[:1]:
        return [], (f"`{g}` 가 있는데 확정 원장(plan.md)이 없다 — "
                    f"draft 단계이거나 확정(`--finalize`)이 빠졌다")
    return [], ""


# ── oracle 무결성 ────────────────────────────────────────────────────────


# F-1056 — `--reverify` 재사용 판정. CHECK 가 맨 앞에서 구현 루트로 옮기면 원장 cwd 는 입력이 아니다(지문은 구현 루트만 잰다)
CD_IMPL_RE = re.compile(r'^\s*(?:set\s+-[a-z]+\s*;\s*)?(?:export\s+\w+=[^\s;]*\s*;\s*)*cd\s+"?\$\{?FZ_IMPL_ROOT\}?"?\s*(?:\|\|\s*exit\s+\d+\s*)?;')
_ABS_PATH_RE = re.compile(r"""(?:^|[\s"'=(:<>|;`])(/[^\s"';|&)`]*)""")
_HOME_RE = re.compile(r"""(?:^|[\s"'=(:])~""")
_PARENT_RE = re.compile(r"""(?:^|[\s"'=(:<>|;`/])\.\.(?:/|$|[\s"';|&)`])""")
_BRACE_DOT_RE = re.compile(r"\{[^{}\s]*(?:,|\.\.)[^{}\s]*\}\.*/|\.\{[^{}\s]*,[^{}\s]*\}|\{[^{}\s]*\.[^{}\s]*,[^{}\s]*\}|\{[^{}\s]*,[^{}\s]*\.[^{}\s]*\}")
_BRACE_RE = re.compile(r"\{[^{}\s]*\}")
_VAR_REF_RE = re.compile(r"\$\{?([A-Za-z_]\w*)")
_VAR_DEF_RES = (re.compile(r"(?:^|[\s;&|({])(?:export\s+|local\s+|readonly\s+)?([A-Za-z_]\w*)="),
                re.compile(r"\bfor\s+([A-Za-z_]\w*)\s+in\b"), re.compile(r"\bread\s+(?:-\w+\s+)*([A-Za-z_]\w*)"))
REUSE_SIDE_EFFECTS = ("none", "tmp")
BARE_RUNNER_RE = re.compile(r"""\bbash\s+["']?([^\s"';|&)]*run\.sh)""")


def check_external_inputs(check: str) -> list:
    """CHECK 글자로 보이는 트리 밖 입력 — 절대 경로(`/dev/null` 제외) · `~` · CHECK 안에서 정하지 않은 변수(`FZ_IMPL_ROOT` 만 허용).

    ⛔ 글자로만 잰다 — 스크립트 안에서 읽는 트리 밖 입력(HOME 설정 등)은 보이지 않는다(남는 틈 · modules/gates.md).
    """
    out = [p for p in _ABS_PATH_RE.findall(check) if p not in ("/dev/null", "/dev/stderr", "/dev/stdout")]
    if _HOME_RE.search(check):
        out.append("~")
    # 셸이 역슬래시 · 따옴표를 벗기고 중괄호를 펴면 `..` 이 되는 꼴도 센다(`\\../x` · `.{.,x}/y` — F-1104). 겹친 중괄호는 안쪽부터 접으며 본다
    text, folded = "", check
    while text != folded and not _BRACE_DOT_RE.search(folded):
        text, folded = folded, _BRACE_RE.sub("x", folded)
    if _PARENT_RE.search(check) or _PARENT_RE.search(re.sub(r"""[\\"']""", "", check)) or text != folded:
        out.append("..")   # 트리 밖 형제 파일을 상대 경로로 읽는다 — 지문이 덮지 않는다(GR2-03)
    defined = {n for rx in _VAR_DEF_RES for n in rx.findall(check)} | {"FZ_IMPL_ROOT"}
    out += sorted({"$" + n for n in _VAR_REF_RE.findall(check)} - {"$" + n for n in defined})
    return out


def reuse_tree(gate, cwd: str, env, deadline=None) -> str | None:
    """재사용 키의 트리 칸 — 구현 루트(있으면) · cwd(CHECK 가 먼저 구현 루트로 옮기지 않으면) 각각의 정규 경로와 트리 지문. 못 재면 None."""
    impl = ((env if env is not None else os.environ).get("FZ_IMPL_ROOT") or "").strip()
    roots = [impl] if impl and CD_IMPL_RE.match(gate.attrs.get("CHECK", "")) else [cwd] + ([impl] if impl else [])
    parts = []
    for r in dict.fromkeys(os.path.realpath(x) for x in roots):
        fp = tree_fingerprint(r, deadline)
        if fp is None:
            return None
        parts.append(f"{r}={fp}")
    return sha("|".join(parts))


def reuse_pass(gate, ledger, cwd: str, env, tree) -> bool:
    """`--reverify` 가 이 met 게이트를 다시 돌리지 않아도 되는가(F-1056) — 다섯 조건이 모두 참일 때만.

    1. SIDE_EFFECTS none · tmp  2. 승인 도장이 있고 마지막 check 사건이 PASS · 그 계약이 지금 도장과 같음
    3. CHECK 글자에 트리 밖 입력이 없음  4. EVIDENCE 의 트리 지문 · cwd · 환경 지문(SHELL · PATH · CLI 판)이 지금과 같음
    하나라도 어긋나거나 잴 수 없으면 False(다시 돈다).
    """
    if gate.attrs.get("SIDE_EFFECTS", "").strip() not in REUSE_SIDE_EFFECTS:
        return False
    stamp = gate.attrs.get("APPROVED_ORACLE_HASH")
    last = next((e for e in reversed(list(_ledger_events(ledger.path))) if e.get("type") == "check" and e.get("gate") == gate.id), None)
    if not stamp or last is None or last.get("result") != "PASS" or last.get("contract") != stamp:
        return False
    if check_external_inputs(gate.attrs.get("CHECK", "")):
        return False
    ev = parse_evidence(gate.attrs.get("EVIDENCE", ""))
    if not ev.get("tree") or ev.get("cwd") != ev_enc(cwd) or ev.get("env") != env_fingerprint():
        return False
    return ev["tree"] == tree   # tree = 호출자가 실행 직전에 잰 reuse_tree(못 재면 None — 다시 돈다)


def tail(text: str, limit: int = 240) -> str:
    flat = " ".join(text.split())
    return flat if len(flat) <= limit else flat[:limit] + "…"


def fail_excerpt(text: str, head: int = 80, end: int = 240) -> str:
    """FAIL 콘솔 표시 — 앞 head 자와 끝 end 자. `&&` 로 이은 CHECK 는 실패한 뒷단계가 출력 끝에 있다(F-887 — 앞만 남기면 통과한 앞단계만 보였다).
    ⛔ 증거 서명(evidence_signature · gate_state)은 tail() 그대로다 — 바꾸면 기록된 PASS 증거의 서명이 어긋나 unmet 으로 읽힌다."""
    flat = " ".join(text.split())
    return flat if len(flat) <= head + end + 3 else f"{flat[:head].rstrip()} … {flat[-end:].lstrip()}"


# ── --confirm (MANUAL 사용자 확인) ──────────────────────────────────────


def oracle_hash(gate: Gate, cwd: str) -> str:
    return sha(json.dumps(_contract_fields(gate, cwd), sort_keys=True, ensure_ascii=False))


def verify_hash(gate: Gate, cwd: str) -> str:
    """verify-gates 가 판정한 계약의 해시(F-826) — 승인 도장 원료에서 확정이 넣는 `PIN_DIGEST` 를 빼고(초안 판정이 같은 PIN 의
    확정본으로 이어진다 · 핀 내용은 검증 기록이 따로 잰다) `TOOLS` 선언을 더한다(도장에는 없지만 판정 대상이다)."""
    fields = _contract_fields(gate, cwd)
    fields.pop("pin_digest", None)
    tools = ",".join(t.strip() for t in gate.attrs.get("TOOLS", "").split(",") if t.strip())
    if tools:
        fields["tools"] = tools
    return sha(json.dumps(fields, sort_keys=True, ensure_ascii=False))


def _contract_fields(gate: Gate, cwd: str) -> dict:
    """승인 계약의 원료 — `oracle_hash`(도장) · `verify_hash`(검증 기록)가 함께 쓴다."""
    fields = {
        "schema": 1,
        "check": gate.attrs.get("CHECK", ""),
        "expect": gate.attrs.get("EXPECT", ""),
        "manual": gate.attrs.get("MANUAL", ""),
        # ⛔ criterion(사람이 읽는 합격 조건)을 해시에 넣는다. VerifySpec 이 요구하는
        #    필드인데 원장에 남기지 않으면, 승인받은 "무엇을 재는가"가 사라지고
        #    CHECK 만 남는다 — 그러면 CHECK 를 쉬운 것으로 바꿔도 대조 대상이 없다.
        "criterion": gate.attrs.get("CRITERION", ""),
        "title": gate.title,
        "cwd": cwd,
        "timeout": gate.attrs.get("TIMEOUT", str(DEFAULT_TIMEOUT_S)),
        # ⛔ **환경(SHELL·PATH)은 넣지 않는다.** 이 해시는 승인 도장의 비교 대상이고,
        #    승인 대상은 "무엇을 어떻게 재는가"다 — PATH 는 사람이 승인한 것이 아니다.
        #    넣으면 cross-session 에서 정상 파이프라인이 멈춘다: fz-plan 이 세션 A 에서
        #    도장을 찍고 fz-code 가 세션 B 에서 실행하면 PATH 가 달라 exit 3(차단) 이 되고,
        #    메시지는 "승인 후 oracle 이 바뀌었다"라며 원인을 잘못 지목한다.
        #    실측(2026-08-25): PATH 만 바꿔도, SHELL 만 바꿔도 각각 exit 3.
        #    fz-plan → fz-code 가 별 세션인 것은 예외가 아니라 설계된 흐름이다
        #    (compact · 다음 날 · 다른 터미널 · direnv/nvm shim).
        #    환경은 **증거 서명**이 묶는다 — 그쪽이 provenance 축이다.
    }
    # ⛔ `ENV:` 선언(이름 목록)은 넣는다 — 값이 아니라 '이 CHECK 는 이 변수 없이 돌리지 않는다' 가 승인 대상이다.
    #    빼면 승인 뒤 met 게이트에 `ENV: 없는변수` 를 더해 `--reverify` 를 영구 UNRUN(강등 없음)으로 만들고 `--status` 는
    #    met 으로 읽는다(드리프트는 ENV 를 보지 않는다 — Stop 훅은 세션 export 를 못 물려받는다). 선언이 없으면 키를
    #    넣지 않는다 — ENV 없는 원장의 도장은 종전 그대로다
    env_decl = ",".join(t.strip() for t in gate.attrs.get("ENV", "").split(",") if t.strip())
    if env_decl:
        fields["env"] = env_decl
    # 같은 축 — 기준선 실행 여부가 승인 대상이다. 선언이 없으면 키를 넣지 않아 종전 도장이 그대로다(legacy-ledger-hash-golden)
    if "SIDE_EFFECTS" in gate.attrs:
        fields["side_effects"] = gate.attrs["SIDE_EFFECTS"].strip()
    # ⛔ 핀은 **기록된** 다이제스트(`PIN_DIGEST:`)를 넣는다 — 지금 파일을 읽어 넣으면 세션 env 가 없는 Stop 훅이
    #    `${변수}/…` 핀의 도장을 다시 계산하지 못한다(AE-20). 지금 내용과의 대조는 `pin_changed` 가 따로 한다
    # 같은 축 — CHECK 가 어느 구현 트리에서 도는지가 승인 대상이다(F-347). 헤더가 없으면 키를 넣지 않아 종전 도장이 그대로다
    #    (실행 때 환경의 FZ_IMPL_ROOT 가 이기는 것은 PATH 처럼 운영자의 명시 행위다 — 도장이 아니라 증거 쪽 축)
    if gate.impl_root:
        fields["impl_root"] = gate.impl_root
    # 같은 축 — `--reverify` 를 건너뛰는 선언(F-235)이다. 승인 뒤 더하면 재검증에서 빠져나간다
    if "ONCE" in gate.attrs:
        fields["once"] = gate.attrs["ONCE"].strip()
    # 같은 축 — 측정 전 검토 선언(F-779)이다. 승인 뒤 지우면 검토 없는 측정이 통과한다 · 선언이 없으면 키가 없어 종전 도장 그대로
    if "INSTRUMENT_REVIEW" in gate.attrs:
        fields["instrument_review"] = gate.attrs["INSTRUMENT_REVIEW"].strip()
    if "PIN" in gate.attrs or "PIN_DIGEST" in gate.attrs:
        fields["pin"] = ",".join(pin_items(gate))
        fields["pin_digest"] = gate.attrs.get("PIN_DIGEST", "").strip()
    return fields


def pin_items(gate: Gate) -> list:
    return [t.strip() for t in gate.attrs.get("PIN", "").split(",") if t.strip()]


def pin_digest(gate: Gate, root: str):
    """선언한 핀 파일 내용의 다이제스트(부재 = absent). `${변수}` 가 지금 환경에 없으면 None — 계산할 수 없다."""
    got = pin_parts(gate, root)
    return None if got is None else sha("|".join(f"{k}={v}" for k, v in got))


def pin_parts(gate: Gate, root: str):
    """핀 파일마다 (선언한 경로, 내용 지문) — `pin_digest` 의 재료 · 재도장 거부 줄의 전후 값(F-1105)."""
    parts = []
    for item in pin_items(gate):
        m = PIN_VAR_RE.match(item)
        if m:
            base = os.environ.get(m.group(1), "")
            if not base:
                return None
            path = Path(base) / m.group(2)
        else:
            path = Path(item) if item.startswith("/") else Path(root) / item
        if path.is_dir():
            raise LedgerError(f"{gate.id}: PIN 은 파일만 — 디렉토리 {item!r}")
        try:
            d = hashlib.sha256(path.read_bytes()).hexdigest()
        except FileNotFoundError:
            d = "absent"
            # F-566 — 부재도 승인 기록값이지만(나중에 생길 표), 오타면 핀이 '없음' 을 승인한다. 조용히 넘기지 않는다
            print(f"WARN {gate.id}: PIN 경로 {item} 가 없다 — 오타라면 핀이 '없음' 을 승인한다(F-566)", file=sys.stderr)
        except OSError as e:
            raise InfraError(f"{gate.id}: PIN 파일 읽기 실패 — {item}: {e}")
        parts.append((item, d))
    return parts


def pin_changed(gate: Gate, ledger) -> bool:
    """승인 때 기록한 핀 다이제스트와 지금 내용이 다른가. 계산할 수 없으면(Stop 훅 — 세션 env 없음) 기록된 판정을 따른다 — ENV 선례."""
    if "PIN" not in gate.attrs:
        return False
    now = pin_digest(gate, ledger.root)
    return now is not None and now != gate.attrs.get("PIN_DIGEST", "").strip()


def ev_enc(s: str) -> str:
    """증거 레코드에 넣을 값 인코딩 — `;` 와 `%` 를 escape 한다.

    ⛔ 증거는 `sig=…; exit=…; cwd=…; output=…` 형태이고 `parse_evidence` 는 `;` 로
       쪼갠다. 정상 출력에 `;` 가 들어 있으면(예: `echo "done; cleanup=ok"`) 파싱이
       잘려 재계산 서명이 어긋나고, 통과한 게이트가 나중에 unmet 으로 읽힌다
       (2026-08-25 실측 — fail-red). `ev_dec` 와 정확한 역함수 쌍이다.
    """
    return s.replace("%", "%25").replace(";", "%3B")


def ev_dec(s: str) -> str:
    """`ev_enc` 의 역함수 — 순서가 중요하다(`;` 먼저, `%` 나중)."""
    return s.replace("%3B", ";").replace("%25", "%")


def evidence_signature(gate: Gate, cwd: str, exit_code, output: str, env: str) -> str:
    """증거를 자기 oracle 에 묶는 서명.

    ⛔ **암호학적 위조 방지가 아니다.** 원장은 평문이고 이 알고리즘은 공개돼 있어,
       작정하면 재계산할 수 있다. 이것이 막는 것은 *우연한* false-green 이다 —
       모델이 CHECK 를 실행하지 않고 "통과했다"는 텍스트만 쓰는 경로.
       위조하려면 oracle 을 정확히 재계산해야 하고, 그건 게이트를 의도적으로
       무력화하는 행위이지 실수로 되지 않는다.
    ⛔ 이 서명이 없으면 `gate_state()` 가 EVIDENCE 문자열의 *존재*만 보고 met 을 준다
       (2026-08-24 실측: `CHECK: false` + `EVIDENCE: forged` → ALL MET + 전진 성공).
    """
    # ⛔ `env` 는 **기록된** 지문이다(현재 환경이 아니다). 재계산이 증거의 `env=` 필드를
    #    쓰므로 cross-session 에서도 일치한다 — 현재 환경을 쓰면 통과한 게이트가 다른
    #    세션에서 unmet 으로 읽힌다 (2026-08-25 실측: PATH 만 바꿔 `--status` 가 UNMET).
    #    부수 이득 — 이제 `env=` 필드가 서명에 묶여 위조 불가다. 이전엔 기록만 되고
    #    서명 밖이라 provenance 가 실제로 보호되지 않았다.
    return sha(f"{oracle_hash(gate, cwd)}|{env}|{exit_code}|{ev_enc(tail(output, 240))}")


# ── 실행기 ──────────────────────────────────────────────────────────────
class Result:
    def __init__(self, ok, exit_code, output, error=None, killed=False, measured=True, timed_out=False):
        self.ok = ok
        self.exit_code = exit_code
        self.output = output
        self.error = error
        # ⛔ 판정을 냈는가 — 실행 실패 · 출력 초과 · timeout 은 exit+EXPECT 를 재지 못했다. 기준선은 이것을 FAIL 이 아니라
        #    UNRUN 으로 적는다('변경 전 실패' 와 '못 잼' 이 같은 FAIL 이면 판정 불가가 정상으로 읽힌다)
        self.measured = measured
        # 시한에 닿아 답을 얻지 못했는가(F-1430) — 코드가 틀린 것과 고칠 곳이 다르다. 출력 초과 · 실행 실패는 아니다.
        #    measured 와 함께 참일 수 있다: 명령은 끝나 종료 값을 쟀고, 출력을 쥔 자식을 시한까지 기다렸다
        self.timed_out = timed_out
        # ⛔ 손자를 강제 종료했는지. 판정을 뒤집지는 않지만(CHECK 계약은 exit+EXPECT 다)
        #    증거에 남겨야 한다 — 프로세스를 새는 CHECK 를 저자가 알아챌 수 있어야 한다.
        self.killed = killed


class Capture:
    """한 스트림의 출력 — 앞부분(head)과 넘친 뒤의 꼬리(tail). `lost` = 둘 사이에서 버린 바이트 수(0 이면 둘은 이어져 있다)."""

    def __init__(self) -> None:
        self.head, self.tail, self.lost = bytearray(), bytearray(), 0

    def add(self, chunk: bytes, room: int) -> None:
        room = max(room, 0)
        self.head.extend(chunk[:room])
        self.tail.extend(chunk[room:])
        if len(self.tail) > 2 * TAIL_BYTES:
            self.lost += len(self.tail) - TAIL_BYTES
            del self.tail[:-TAIL_BYTES]

    def contains(self, needle: bytes) -> bool:
        """⛔ decode 하지 않는다 — 1MiB 를 50ms 마다 디코딩하면 120초 대기에서 누적 2.4GiB 이고 그 동안 drain lock 을 잡는다. UTF-8 은
        자기 동기화하므로 bytes 부분 문자열 검색이 문자 경계를 깨지 않는다. `bytearray.find` 는 복사 없이 찾는다."""
        return self.head.find(needle) >= 0 or self.tail.find(needle) >= 0

    def text(self) -> str:
        if not self.lost:
            return (self.head + self.tail).decode("utf-8", "replace")
        return (self.head.decode("utf-8", "replace") + f"\n…({self.lost} 바이트 버림 · 뒤는 꼬리만)…\n" + self.tail.decode("utf-8", "replace"))


def _drain(stream, sink: Capture, lock: threading.Lock, state: dict) -> None:
    """실행 중 streaming capture — 앞부분을 보존하고, 넘친 뒤는 꼬리만 남긴다 · 폭주 상한을 넘으면 플래그(F-1136 — 콜드 빌드 로그).

    ⛔ `read(n)` 이 아니라 `read1(n)` 이다. `BufferedReader.read(8192)` 는 **8192바이트가
       모이거나 EOF 가 될 때까지 블록**한다. 그래서 `read` 를 쓰면 "실행 중 capture"가
       사실이 아니었다 — 짧은 출력은 프로세스가 끝날 때 한꺼번에 도착했고,
       EXPECT 조기 매칭도 출력 상한 감지도 실행 중에는 발화하지 못했다
       (2026-08-25 음성 대조에서 드러남: 경계 fixture 가 주입 전후 3.1초로 동일했다).
       `read1` 은 지금 있는 만큼만 돌려준다.
    """
    try:
        while True:
            chunk = stream.read1(8192)
            if not chunk:
                break
            with lock:
                sink.add(chunk, MAX_OUTPUT_BYTES - state["bytes"])
                state["bytes"] += len(chunk)
                if state["bytes"] > HARD_OUTPUT_BYTES:
                    state["overflow"] = True
    except (OSError, ValueError):
        pass



def missing_env(gate, env=None) -> list:
    """`ENV:` 로 선언된 환경 변수 중 없거나 빈 것(F-342). 선언이 없으면 빈 목록 — 선언한 게이트에만 발화한다.
    `env` 는 CHECK 에 실제로 넘길 환경(impl_env) — 원장이 넣어 주는 값도 있는 것으로 센다."""
    decl = gate.attrs.get("ENV", "").strip()
    if not decl:
        return []
    src = os.environ if env is None else env
    return [t for t in (x.strip() for x in decl.split(",")) if t and not src.get(t)]


def impl_env(ledger):
    """원장 `IMPL_ROOT` 를 CHECK 의 `FZ_IMPL_ROOT` 로 넣는 환경(F-347) — 환경에 비지 않은 값이 이미 있으면 그대로 둔다(None).

    ⛔ 원장 ROOT 는 WORK_DIR 이고 코드는 형제 워크트리일 때, 넣는 곳이 없으면 구현된 Step 이 UNRUN 으로 나온다.
    """
    impl = (ledger.headers.get("IMPL_ROOT") or "").strip() if ledger is not None else ""
    if not impl or os.environ.get("FZ_IMPL_ROOT"):
        return None
    return dict(os.environ, FZ_IMPL_ROOT=impl)


def impl_root(ledger) -> str:
    """이 원장이 재는 구현 트리 — 환경 `FZ_IMPL_ROOT` · `IMPL_ROOT` 헤더 · 원장 ROOT 순서다. 모형을 재는 자리는 모두 이것을 부른다."""
    return os.path.realpath(os.environ.get("FZ_IMPL_ROOT") or (ledger.headers.get("IMPL_ROOT") or "").strip() or ledger.root)


def tool_drift(gate, ledger, state=None) -> list:
    """기록 판정은 met 인데 선언 도구가 지금 없는 것 — '환경 드리프트'(F-291). `--status` · `--discover` 가 같은 함수를 쓴다.

    ⛔ 원장은 쓰지 않는다 — 강등하면 로컬 셸의 판정 한 번이 다른 환경(CI)에서 얻은 증거를 지운다(F-291 '범위').
    ⛔ `ENV:` 는 보지 않는다 — Stop 훅은 세션 안 `export` 를 물려받지 않아 상시 드리프트가 된다.
    """
    if not gate.is_runnable or not gate.attrs.get("TOOLS", "").strip():
        return []
    if (state if state is not None else gate_state(gate, ledger)) != "met":
        return []
    return missing_tools(gate)


def missing_tools(gate) -> list:
    """`TOOLS:` 로 선언된 명령 중 PATH 에 없는 것.

    ⛔ 선언이 없으면 빈 목록이다 — 이 검사는 **선언한 게이트에만** 발화한다.
       미선언 게이트까지 추론으로 훑으면 CHECK 문자열 파싱이 되고, 그것은 오탐을 낳는다
       (실측: 문서 코드블록 첫 토큰 15종 중 3종이 언어 키워드였다 — `check_external_commands.py`).
    """
    decl = gate.attrs.get("TOOLS", "").strip()
    if not decl:
        return []
    want = [t.strip() for t in decl.replace(";", ",").split(",") if t.strip()]
    return [t for t in want if shutil.which(t) is None]


def default_budget(ledger, only=None) -> float:
    """`--budget` 미지정 값 = max(이번 실행 대상 실행 게이트 TIMEOUT 합, 960).

    ⛔ 960 고정이면 TIMEOUT 이 그보다 큰 게이트가 `min(TIMEOUT, budget)` 에서 소리 없이 잘린다(F-446 — 도움말은
       'TIMEOUT 합' 이라 적고 코드는 960 이었다). 합은 run 이 건너뛸 충족 게이트까지 넣은 상한이다.
    """
    return max(timeout_total(ledger, only), float(DEFAULT_TIMEOUT_S * 8))


def timeout_total(ledger, only=None) -> float:
    """이번 실행 대상 실행 게이트의 TIMEOUT 합 — 실제로 걸릴 수 있는 시간의 상한."""
    wanted = {s.strip() for s in only.split(",") if s.strip()} if only else None
    return sum(float(g.attrs.get("TIMEOUT", DEFAULT_TIMEOUT_S)) for g in ledger.gates
               if g.is_runnable and (wanted is None or g.id in wanted))


SHELL_ERR_RE = re.compile(r"^[^\n]*: [Ii]s a directory[ \t]*$", re.M)
CMD_MISSING_RE = re.compile(r"^[^\n]*: (?:command )?not found[ \t]*$", re.M)


# F-656 — 기준선(RED)에서 '명령이 깨진 실패' 로 칠 수 있는 꼴은 셸이 직접 낸 두 오류와 grep 사용법 오류(F-848 · 아래)뿐이다. 경로 없는 이름의 명령 부재(설치 · 오타)와
#    변수 미설정(`${X:?}` · set -u). 경로를 가진 대상의 부재(`bash scripts/new.sh` · `./new_tool` — 아직 만들지 않은 산출물)는 의도한 RED 이고,
#    CHECK 가 스스로 찍은 `…: not found` 줄은 셸 접두가 없어 걸리지 않는다
_SH_PREFIX = r"(?:/(?:usr/)?bin/)?(?:ba|da|z|k)?sh:(?:[ \t]*\d+:)?[ \t]*(?:line \d+:[ \t]*)?"
BROKEN_CMD_RE = re.compile(rf"^{_SH_PREFIX}(?:([^\s/:]+): (?:command )?not found|command not found: ([^\s/]+))[ \t]*$", re.M)
PARAM_UNSET_RE = re.compile(rf"^{_SH_PREFIX}([A-Za-z_][A-Za-z0-9_]*): (?:parameter (?:null or )?not set|unbound variable)[ \t]*$", re.M)
# F-848 — grep 의 사용법 오류(exit 2) — '-' 로 시작한 패턴이 옵션으로 읽혔다(`grep -q "--ids"`). 문구는 BSD · GNU 둘 다 본다.
#    ⛔ CHECK 의 exit 로 가르지 않는다 — `! … | grep -q "--ids"` 는 `!` 가 2 를 0 으로 뒤집어 사슬이 계속 돈다. 출력(stderr 포함)의 줄로 본다.
#    ⛔ grep 계열의 사용법 줄만 본다 — `grep: <파일>: No such file or directory`(아직 만들지 않은 산출물)와 시험 대상 도구가 아직 없는
#       플래그를 거부하는 것(`usage: newtool …` · `unrecognized arguments`)은 의도한 RED 다
# r3 — 셸이 CHECK 를 파싱하지 못했다(`/bin/sh: -c: line 0: syntax error …` · dash `Syntax error` · zsh `parse error`) — 어느 명령도
#    돌지 않은 FAIL 이라 구현 뒤에도 영영 통과하지 못한다
SH_SYNTAX_RE = re.compile(r"^(?:/(?:usr/)?bin/)?(?:ba|da|z|k)?sh:[ \t]*(?:-c:[ \t]*)?(?:\d+:[ \t]*)?(?:line \d+:[ \t]*)?(?:[Ss]yntax error|parse error)", re.M)
# F-1200 — 플래그는 알아봤는데 값이 빠졌다(argparse) — 구현 뒤에도 같은 exit 2 다. 아직 없는 플래그(`unrecognized arguments`)는 의도한 RED 다.
#    CHECK 가 스스로 `UNRUN` 줄 + exit 2 로 '못 쟀다' 고 말한 실패도 변경 전 상태를 가른 증거가 아니다
ARGPARSE_VALUE_RE = re.compile(r"^\S[^\n]*?: error: argument (\S+?):? expected (?:one|\d+|at least one) arguments?", re.M)
GREP_USAGE_RE = re.compile(r"^(?:(?:\S*/)?[ef]?grep: (?:unrecognized option|invalid option|illegal option|option requires an argument"
                           r"|invalid argument|unknown --[\w-]+ option)|[Uu]sage: (?:\S*/)?[ef]?grep )", re.M)


# F-1386 — 정하지 않은 변수로 시작한 경로(`"$X/checks/a.py"` → `/checks/a.py`)를 못 연 실패. 셸은 말없이 빈 값을 펴므로 `PARAM_UNSET_RE` 가 못 본다
#    오류가 그 경로를 가리킬 때만 센다 — `<경로>: No such file` · `can't open file '<경로>'` · `[Errno 2] …: '<경로>'`. 같은 줄의 다른 파일 오류나
#    '기대한 글을 못 찾았다' 는 단언의 실패는 못 연 것이 아니다
_NO_OPEN = r"(?:no such file(?: or directory)?|permission denied|(?:can't|cannot|can not|could not|failed to|unable to) (?:(?:open|access|stat|read|load)(?: (?:input|file|module|script))*|find(?: (?:input|file|module|script))+))"
_NO_OPEN_HEAD = rf"(?i:{_NO_OPEN}|command not found|없다|없음|못했다)(?:, \w+)?[ \t]*[:—-]?[ \t]*['\"`(]?"   # `, open '<경로>'` 는 node 의 ENOENT 꼴이다 · 파일이 없는 `node --test` 는 `Could not find '<경로>'` 한 줄만 낸다(아래 함수의 셋째 갈래)
_NO_OPEN_TAIL = (rf"['\"`)]?[ \t]*(?:[:—-][ \t]*)?(?:\[Errno \d+\][ \t]*|stat: )?(?:(?:을|를|이|가|은|는)[ \t]*)?"
                 rf"(?i:{_NO_OPEN}|(?<=: )not found[ \t]*$|does not exist[ \t]*$|(?:열|읽|찾)지 못|못 (?:연|열|읽|찾)|없다|없음)")
_VAR_PATH_RE = re.compile(r"""\$(?:\{([A-Za-z_]\w*)\}|([A-Za-z_]\w*))(/[^\s"';|&)}`$]+)""")


def unset_path_var(check: str, env, out: str) -> str:
    """CHECK 가 `$이름/나머지` 를 쓰고, 이름이 CHECK 안에도 넘긴 환경에도 없고, 출력에 `/나머지` 를 뿌리 경로로 열지 못했다는 줄이 있으면 그 이름.
    ⛔ 셋을 다 본다 — awk 의 `$NF/2` 나 정해진 변수로 부른 '아직 만들지 않은 파일' 의 실패는 의도한 RED 다. 경로를 알리기만 한 줄도 실패의 증거가 아니다."""
    env = os.environ if env is None else env
    defined = {n for rx in _VAR_DEF_RES for n in rx.findall(check)}
    return next((n for n, rest in ((a or b, r) for a, b, r in _VAR_PATH_RE.findall(check)) if n not in defined and not env.get(n)
                 for p in [re.escape(rest) + r"(?![\w./-])"]
                 if re.search(rf"{_NO_OPEN_HEAD}{p}(?=['\"`)\]]*[ \t]*(?:$|[:,;.(—]))|(?:^|[\s\"'(:=`]){p}{_NO_OPEN_TAIL}|^Could not find '{p}'$", out, re.M)), "")


def broken_command(result, check: str, env) -> str:
    """기준선 FAIL 이 RED 증명이 아니라 명령이 깨져서 난 것인가 — 사유 한 줄, 아니면 빈 문자열(F-656 · F-848 · F-1386).
    출력 글을 읽어 가른다 — 명령이 없는 것도 시험이 떨어진 것도 셸이 글과 종료 값으로만 말해, 값으로 받을 자리가 없다."""
    out = result.output or ""
    m = BROKEN_CMD_RE.search(out)
    if m:
        return "command-not-found:" + (m.group(1) or m.group(2))
    m = PARAM_UNSET_RE.search(out)
    if m:
        return "param-unset:" + m.group(1)
    name = unset_path_var(check, env, out)
    if name:
        return "param-unset:" + name
    if SH_SYNTAX_RE.search(out):
        return "shell-syntax"
    m = ARGPARSE_VALUE_RE.search(out)
    if m:
        return "usage-error:argparse " + m.group(1)
    if result.exit_code == 2 and _last_line(out).startswith("UNRUN"):
        return "check-unrun"
    return "usage-error:grep" if GREP_USAGE_RE.search(out) else ""


BASELINE_TRACE_MAX_S = 30.0   # F-773 — 기준선 FAIL 을 추적으로 다시 돌리는 상한(첫 실행 소요) — 긴 게이트는 두 번 돌리지 않는다


def _last_line(text: str) -> str:
    return next((ln.strip() for ln in reversed((text or "").splitlines()) if ln.strip() and not ln.startswith("+")), "")[:100]


def fail_reason(result) -> str:
    """F-773 — 기준선 FAIL 의 사유 앞부분: exit · 출력 끝 줄. 빈 사유는 '구현 전 실패' 와 '명령이 깨짐' 을 가르지 못한다.
    exit 0 이면 끝까지 돌고 EXPECT 만 어긋난 것이다. exit ≠ 0 이면 baseline_probe 가 모든 게이트를 잰 뒤 trace_stop 으로 멈춘 명령을 덧붙인다."""
    if result.exit_code == 0:
        return f"exit=0 · EXPECT 불일치 · 출력 끝 줄: {_last_line(result.output) or '없음'}"
    return f"exit={result.exit_code} · 출력 끝 줄: {_last_line(result.output) or '없음'}"


def trace_stop(gate, cwd: str, result, elapsed: float, remaining: float, env=None) -> str:
    """F-773 — exit ≠ 0 인 기준선 FAIL 을 셸 추적(`set -x`)으로 한 번 더 돌려 마지막으로 실행된 명령을 적는다 —
    `&&` 사슬이 앞 조각에서 멈추면 뒤 조각(깨진 명령일 수 있다)은 기준선이 재지 않았다는 뜻이다.
    ⛔ 다시 돌리는 것은 기준선이 이미 돌린 게이트(SIDE_EFFECTS none · tmp)뿐이다 · 첫 실행이 BASELINE_TRACE_MAX_S 를 넘으면 돌리지 않는다.
    ⛔ 호출자는 모든 게이트를 잰 뒤 남은 예산으로 부른다 — 추적이 뒤 게이트의 예산을 먹어 UNRUN 을 만들지 않는다(셋째 검증 #2).
       재실행 상한은 max(2 × 첫 실행 소요 + MIN_PER_CHECK_S, 5초)다.
    ⛔ 추적 실행의 exit 가 첫 실행과 다르면 다른 실행을 묘사한 것이라 적지 않는다(셋째 검증 #3 — 멱등이 아닌 CHECK · 불안정 게이트).
    ⛔ 추적 줄은 펼친 값을 담는다(`test "$TOKEN" = x` → 토큰 원문) — 명령 이름과 추적 순번만 적고 인자 · 대입 값은 적지 않는다(GPT review P1).
       이름은 CHECK 원문에 글자 그대로 있을 때만 적는다 — 원장에 이미 있는 낱말이라 펼친 값(공백이 든 대입값의 조각 · 여러 줄 값의
       `+` 줄 · `$CMD` 꼴 명령 자리)이 나갈 길이 없다(GPT validate — P1 부분 해결 지적). xtrace 꼴은 셸마다 달라(bash 는 따옴표 · dash 는
       맨 글자) 줄을 셸 낱말로 해석하지 않는다.
    ponytail: 순번은 xtrace 줄 순서다 — 사슬 모양을 파싱하지 않는다(파이프 · 복합 명령이면 조각 번호와 어긋난다)."""
    if elapsed > BASELINE_TRACE_MAX_S:
        return f"멈춘 명령 미측정(첫 실행 {elapsed:.0f}초 > {BASELINE_TRACE_MAX_S:g}초 — 두 번 돌리지 않는다)"
    cap = max(2 * elapsed + MIN_PER_CHECK_S, 5.0)
    if remaining < cap:
        return f"멈춘 명령 미측정(남은 예산 {max(remaining, 0):.0f}초 < 추적 상한 {cap:.0f}초)"
    traced = run_check(types.SimpleNamespace(attrs=dict(gate.attrs, CHECK="set -x\n" + gate.attrs["CHECK"], EXPECT="FZ-TRACE-NO-EXPECT-7f3a",
                                                        TIMEOUT=f"{cap:g}")), cwd, remaining, env)
    if traced.exit_code != result.exit_code:
        return f"멈춘 명령 미측정(추적 실행 exit {traced.exit_code} ≠ 첫 실행 {result.exit_code} — 다른 실행을 묘사한다)"
    trace = [ln for ln in (traced.output or "").splitlines() if ln.startswith("+")]
    words = trace[-1].lstrip("+").split() if trace else []
    if not words:
        return "멈춘 명령 미측정(추적 줄 없음)"
    name = next((w for w in words if not re.match(r"[A-Za-z_][A-Za-z0-9_]*=", w)), None)
    if name is None:
        return f"멈춘 명령: 대입(추적 {len(trace)}번째 · 값 생략)"
    base = os.path.basename(name)
    if not re.fullmatch(r"[A-Za-z0-9_.+:\[-]{1,40}", base) or base not in gate.attrs["CHECK"]:
        return "멈춘 명령 미측정(이름이 CHECK 원문에 없다 — 펼친 값일 수 있어 적지 않는다)"
    return f"멈춘 명령: {base}(추적 {len(trace)}번째 · 인자 생략)"


# F-958 — 통과 줄 grep 꼴 대 러너 출력 꼴. `VAR=$(러너)` 로 잡은 출력을 `"$VAR" | grep … '<통과 줄>'` 로 재는 CHECK 만 본다
CAPTURE_RE = re.compile(r"(?<![\w$])([A-Za-z_][A-Za-z0-9_]*)=(\"?)\$\(")
FED_GREP_RE = r'"\$\{?%s\}?"\s*\|\s*grep((?:\s+-[A-Za-z]+)*)\s+(?:\'([^\']*)\'|"([^"]*)")'
SHAPE_VAR_RE = re.compile(r"\$\{?[A-Za-z_][A-Za-z0-9_]*\}?")
SHAPE_TOKEN_RE = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_.-]*")


def _capture_runners(check: str) -> dict:
    """`VAR=$(…)` · `VAR="$(…)"` 대입마다 {VAR: (캡처 본문, 대입이 끝나는 자리)}. ponytail: 따옴표 안 괄호만 건너뛴다 — 따옴표 속
    `$(` 중첩 · `case` 패턴 괄호는 보지 않는다(어긋나면 잘린 본문이 완결된 명령이 아니라 shape_check 가 '꼴 미대조' 로 낸다)."""
    out = {}
    for m in CAPTURE_RE.finditer(check):
        depth, quote, j = 1, None, m.end()
        while j < len(check) and depth:
            ch = check[j]
            if quote:
                quote = None if ch == quote else quote
            elif ch in "'\"":
                quote = ch
            elif ch in "()":
                depth += 1 if ch == "(" else -1
            j += 1
        if depth == 0:
            out.setdefault(m.group(1), (check[m.end():j - 1], j + (1 if m.group(2) and check[j:j + 1] == '"' else 0)))
    return out


def pass_line_shape(pattern: str, fixed: bool):
    """통과 줄 grep 패턴 → 셀 자리를 `\\S+` 로 바꾼 정규식 · 리터럴 낱말이 없으면 None.
    셀 자리 = 변수(`"PASS $c"`)가 있으면 변수, 없으면 소문자가 든 가장 긴 낱말(`addendum: PASS` 의 addendum)."""
    esc = re.escape if fixed else (lambda t: t)
    parts = SHAPE_VAR_RE.split(pattern)
    if len(parts) > 1:
        return r"\S+".join(esc(t) for t in parts) if any(SHAPE_TOKEN_RE.search(t) for t in parts) else None
    toks = list(SHAPE_TOKEN_RE.finditer(pattern))
    if not toks:
        return None
    t = max(toks, key=lambda m: (any(c.islower() for c in m.group(0)), len(m.group(0))))
    return esc(pattern[:t.start()]) + r"\S+" + esc(pattern[t.end():])


# 캡처와 grep 사이에 올 수 있는 것 — 연결자 · 셀 이름 루프 머리(`for c in 낱말…; do` — 낱말에 치환 · 재지정이 없고 루프 변수가 캡처
#    변수가 아닐 때) · 공급자(`printf '%s\n'` · `echo`)뿐 · `!` 는 부정 grep(통과 줄이 아니다 — 재지 않는다)
FEED_RE = re.compile(r"(?:\s|&&|;)*(?:for\s+(\w+)\s+in\s+[^;&|$`()<>]*;\s*do\s+)?(!\s+)?(?:printf\s+(?:'%s(?:\\n)?'|\"%s(?:\\n)?\")|echo)\s+")
SHAPE_TAIL_RE = re.compile(r"[ \t]*(?:&&|\|\||;|\)|\n|$)")   # grep 패턴 뒤 — 둘째 -e · 파일 피연산자 · 입력 재지정 · 파이프는 밖
SHAPE_FLAGS = set("FExqse")   # 꼴 대조가 뜻을 바꾸지 않는 grep 옵션 — 그 밖(-i · -v · -c · -w · -o …)은 미대조


def shape_check(gate, cwd: str, elapsed: float, remaining: float, env=None) -> list:
    """F-958 — 기준선 FAIL 게이트에서 '셀이 아직 없다' 와 '통과 줄 꼴이 러너와 영영 안 맞는다'(`PASS <셀>` 대 `<셀>: PASS` ·
    목록 env · 필수 인자 누락)를 가른다. CHECK 를 캡처 대입까지 한 번 더 돌려(앞선 대입 · cd · 조건이 그대로다 — 러너만 떼면 맥락을
    잃는다) 패턴의 셀 자리를 `\\S+` 로 바꾼 꼴이 캡처 값 어느 줄과 맞는지 본다.
    ⛔ 허용 목록이다(F-961) — 아래를 모두 채운 꼴만 재고 하나라도 벗어나면 '꼴 미대조' 한 줄이다. 벗어난 꼴을 하나씩 막으면 다음
    리뷰에서 이웃 꼴(방언 · 옵션 · 재대입 · here-string · case 괄호)이 다시 나온다:
    ① 그 변수 대입이 CHECK 에 한 번 ② 캡처 본문과 캡처까지의 앞부분이 각각 `sh -n` 을 통과 ③ `"$VAR" | grep [옵션] '패턴'` 꼴
    ④ 캡처와 grep 사이가 연결자 · 공급자뿐(FEED_RE — 사이의 `read` · 함수 · 재지정이 값을 바꿀 수 있다) ⑤ 패턴 뒤가 연결자 · 끝뿐
    (SHAPE_TAIL_RE — 둘째 `-e` · 파일 피연산자면 grep 이 받는 입력 · 패턴이 다르다) ⑥ 옵션 ⊆ SHAPE_FLAGS
    ⑦ 패턴 글자가 두 방언에서 뜻이 같다(-F 면 무엇이든 · -E 면 `\\ [ ]` 없음 · 기본이면 `( ) { } | + ?` 도 없음).
    ⛔ 러너 출력은 적지 않는다(펼친 값 — trace_stop 과 같은 이유) · 패턴은 CHECK 원문이라 적는다.
    ⛔ 다시 돌리는 상한 · 예산은 trace_stop 과 같다(첫 실행이 BASELINE_TRACE_MAX_S 를 넘으면 돌리지 않는다)."""
    check = gate.attrs["CHECK"]
    lines, jobs = [], []
    miss = lambda why: lines.append(f"  SHAPE {gate.id}: 꼴 미대조 — {why}(F-958)")
    for var, (body, end) in _capture_runners(check).items():
        v = re.escape(var)
        greps = list(re.finditer(FED_GREP_RE % v, check))
        if not greps:
            if re.search(r"\$\{?%s(?!\w)" % v, check[end:]) and re.search(r"\bgrep\b", check[end:]):
                miss(f"${var} 를 `\"${var}\" | grep '…'` 꼴(따옴표 리터럴 패턴)로 재지 않는다")
            continue
        if len(re.findall(r"(?<![\w$])%s=" % v, check)) != 1:
            miss(f"${var} 대입이 여럿이라 grep 이 받는 값을 정하지 못한다")
            continue
        # 본문을 따로 본다 — bash 3.2 의 -n 은 `$( )` 안을 끝까지 파싱하지 않아 앞부분 검사만으로는 잘린 case 를 통과시킨다
        if any(subprocess.run(["/bin/sh", "-n", "-c", t], capture_output=True).returncode for t in (body, check[:end])):
            miss(f"${var} 캡처 경계를 셸 문법으로 확정하지 못했다")
            continue
        ok, pos = [], end
        for g in greps:
            feed = FEED_RE.fullmatch(check, pos, g.start())
            if not feed or feed.group(1) == var:
                miss(f"${var} 캡처와 grep 사이에 다른 명령이 있어 grep 이 받는 값을 정하지 못한다")
                break
            pos = g.end()
            if not SHAPE_TAIL_RE.match(check, pos):
                miss(f"${var} grep 패턴 뒤에 다른 패턴 · 피연산자 · 재지정 · 파이프가 있어 받는 입력 · 패턴을 정하지 못한다")
                break
            if feed.group(2):
                continue
            flags, pat = g.group(1), g.group(2) if g.group(2) is not None else g.group(3)
            if set(re.sub(r"[\s-]", "", flags)) - SHAPE_FLAGS:
                miss(f"grep 옵션 {flags.strip()} 은 꼴 대조가 뜻을 지키지 못한다")
                continue
            bad = "" if "F" in flags else "\\[]" + ("" if "E" in flags else "(){}|+?")
            if any(c in bad for c in pat):
                miss(f"패턴 {pat!r} 은 grep 방언과 파이썬 정규식의 뜻이 갈릴 수 있어 옮기지 않는다")
                continue
            ok.append((flags, pat))
        if ok:
            jobs.append((var, end, ok))
    if not jobs:
        return lines
    if elapsed > BASELINE_TRACE_MAX_S:
        return lines + [f"  SHAPE {gate.id}: 꼴 미대조 — 첫 실행 {elapsed:.0f}초 > {BASELINE_TRACE_MAX_S:g}초 · 러너를 두 번 돌리지 않는다(F-958)"]
    cap = max(2 * elapsed + MIN_PER_CHECK_S, 5.0)
    if remaining < cap * len(jobs):
        return lines + [f"  SHAPE {gate.id}: 꼴 미대조 — 남은 예산 {max(remaining, 0):.0f}초 < {cap * len(jobs):.0f}초(F-958)"]
    for var, end, greps in jobs:
        with tempfile.TemporaryDirectory(prefix="fz-shape-") as td:
            got = os.path.join(td, "capture")
            # 물려받은 같은 이름 env 가 '캡처에 닿았다' 로 읽히지 않게 먼저 지운다
            script = (f"unset {var}\n" + check[:end] + f'\n__fz_rc=$?\n[ "${{{var}+set}}" = set ] || exit 97\n'
                      f'printf \'%s\' "${{{var}}}" > "$FZ_SHAPE_OUT"\nexit $__fz_rc\n')
            r = run_check(types.SimpleNamespace(attrs=dict(gate.attrs, CHECK=script, EXPECT="FZ-SHAPE-NO-EXPECT-5c1e",
                                                           TIMEOUT=f"{cap:g}")), cwd, remaining,
                          dict(env if env is not None else os.environ, FZ_SHAPE_OUT=got))
            captured = open(got, encoding="utf-8", errors="replace").read() if os.path.isfile(got) else None
        if captured is None:
            miss(f"CHECK 가 ${var} 캡처에 닿지 않았거나(앞 조건) 캡처가 복합 명령 안이다")
            continue
        if r.exit_code != 0:
            lines.append(f"  WARN {gate.id}: 러너(${var}) exit {r.exit_code} — 셀이 없어서가 아니라 호출(필수 인자 · 목록 env)이 "
                         "깨졌을 수 있다(F-958)")
            continue
        out, hit = captured.splitlines(), 0
        for flags, pat in greps:
            shape = pass_line_shape(pat, "F" in flags)
            if shape is None:
                miss(f"패턴 {pat!r} 에 리터럴 낱말이 없다")
                continue
            try:
                rx = re.compile(shape)
            except re.error:
                miss(f"패턴 {pat!r} 을 파이썬 정규식으로 옮기지 못했다")
                continue
            if any(rx.fullmatch(ln) if "x" in flags else rx.search(ln) for ln in out):
                hit += 1
            else:
                lines.append(f"  WARN {gate.id}: 통과 줄 꼴 {pat!r} 이 러너(${var}) 출력 어느 줄과도 맞지 않는다 — "
                             "셀 자리를 \\S+ 로 바꿔 대조(F-958)")
        if hit:
            lines.append(f"  SHAPE {gate.id}: ${var} 꼴 일치 {hit}/{len(greps)}")
    return lines


def shell_trace(result) -> str:
    """판정을 믿을 수 없는 CHECK 출력 — UNRUN 사유 한 줄, 없으면 빈 문자열.

    F-229: 통과했는데 `…: Is a directory` — 이스케이프 안 된 백틱 · 잘못 푼 경로가 다른 것을 재고도 EXPECT 를 낸다.
    F-409: `…: command not found` 또는 exit 127 — TOOLS 를 선언하지 않은 도구가 없어 카운터 0 으로 거짓 PASS
           (또는 실패를 '게이트가 깨졌다' 로 오귀속)한다. 선언 여부와 무관하게 본다.
    """
    out = result.output or ""
    m = SHELL_ERR_RE.search(out) if result.ok else None
    if m:
        return m.group(0).strip()[:120]
    m = CMD_MISSING_RE.search(out)
    if m:
        return m.group(0).strip()[:120]
    return "exit 127" if result.exit_code == 127 else ""


def instrument_review_problem(gate: Gate, cwd: str):
    """F-779 — INSTRUMENT_REVIEW 선언이 있으면 검토 산출 파일이 첫 측정 산출보다 먼저 있어야 한다. 문제 문구 | None(선언 없음 · 충족).
    시각은 파일 mtime 이다 — 덮어쓴 산출은 마지막 쓰기 시각이라 '결론에 쓰는 지금 산출이 검토 뒤에 만들어졌는가' 를 본다.
    ponytail: 복사 · 체크아웃이 시각을 바꾸면 순서가 흐려진다(측정 산출을 옮기지 않고 그 자리에서 쓴다)"""
    raw = gate.attrs.get("INSTRUMENT_REVIEW")
    if raw is None:
        return None
    review, pattern = INSTRUMENT_RE.match(raw.strip()).groups()
    try:
        reviewed = os.stat(os.path.join(cwd, os.path.expanduser(review))).st_mtime
    except OSError:
        return f"측정 도구 검토 산출 {review} 이 없다 — 측정 전에 이종 모델 적대 검토를 받는다(F-779)"
    runs = [p for p in glob.glob(os.path.join(cwd, os.path.expanduser(pattern))) if os.path.isfile(p)]
    if not runs:
        return f"첫 측정 산출 {pattern} 에 맞는 파일이 없다 — 측정 결과 없이 이 게이트의 결론을 낼 수 없다"
    first = min(runs, key=lambda p: os.stat(p).st_mtime)
    if reviewed >= os.stat(first).st_mtime:
        return f"측정 도구 검토({review})가 첫 측정 산출({os.path.relpath(first, cwd)})보다 늦다 — 검토를 먼저 받고 다시 잰다(F-779)"
    return None


def run_check(gate: Gate, cwd: str, budget_s: float, env=None) -> Result:
    timeout = min(float(gate.attrs.get("TIMEOUT", DEFAULT_TIMEOUT_S)), budget_s)
    out, err = Capture(), Capture()   # 스트림마다 따로 — 섞으면 경계에서 EXPECT 가 합성된다
    lock = threading.Lock()
    state = {"bytes": 0, "overflow": False}

    try:
        proc = subprocess.Popen(
            gate.attrs["CHECK"], shell=True, cwd=cwd, env=env,
            # ⛔ stdin 을 명시적으로 닫는다. 미지정이면 터미널·상위 파이프를 **상속**해
            #    CHECK 가 입력을 기다리면 게이트 TIMEOUT(기본 120초)을 통째로 잡아먹는다(총 예산 기본 = max(TIMEOUT 합, 960)).
            #    unlazy 는 `stdio:['ignore', ...]` 로 같은 것을 한다.
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            start_new_session=True,  # 프로세스 그룹 분리 — 손자까지 죽이기 위함
        )
    except OSError as e:
        return Result(False, None, "", f"실행 실패: {e}", measured=False)

    try:
        pgid = os.getpgid(proc.pid)   # 살아 있을 때 확보 — 종료 후엔 조회 불가
    except OSError:
        pgid = None

    threads = [
        threading.Thread(target=_drain, args=(proc.stdout, out, lock, state), daemon=True),
        threading.Thread(target=_drain, args=(proc.stderr, err, lock, state), daemon=True),
    ]
    for t in threads:
        t.start()

    timed_out = False
    deadline = time.monotonic() + timeout
    while True:
        if proc.poll() is not None:
            break
        if state["overflow"] or time.monotonic() >= deadline:
            timed_out = not state["overflow"]
            _kill_group(proc, pgid)
            proc.wait()
            break
        time.sleep(0.02)

    # ⛔ 셸이 exit 해도 손자가 상속받은 파이프를 붙잡으면 read 가 안 끝난다.
    #    (`(cmd &)` 로 떠난 손자도 같은 pgid 라 killpg 가 닿는다 — 실측 확인)
    #
    #    얼마나 기다릴지가 문제였다. 고정 grace(1초)로 자르면 **정상적인 지연 출력**을
    #    잃고, 무한정 기다리면 orphan daemon 에 걸려 TIMEOUT 만큼 매달린다.
    #    두 경우는 밖에서 구분되지 않는다 — 손자가 곧 쓸 것인지, 영영 안 쓸 것인지.
    #
    #    구분 기준은 하나다: **더 기다려서 판정이 바뀔 수 있는가.**
    #    EXPECT 가 이미 매칭됐으면 기다릴 이유가 없고, 아직 아니면 저자가 선언한
    #    TIMEOUT 까지는 기다려 주는 것이 맞다 (그것이 저자가 준 예산이다).
    needle_b = gate.attrs["EXPECT"].encode("utf-8")

    def _matched() -> bool:
        """⛔ 두 스트림을 **이어 붙이지 않는다.**

        `EXPECT:` 는 원장 한 줄이라 개행을 담을 수 없다(`ATTR_RE` 가 줄 단위로 매칭하고
        `render_ledger` 가 개행을 거부한다). 최종 판정은 `stdout + "\n" + stderr` 에서
        찾으므로, 개행 없는 needle 은 **한 스트림 안에서만** 매칭된다. 따라서
        스트림별로 보는 것이 최종 판정과 정확히 같은 의미다.

        개행 없이 이어 붙이면 경계에서 needle 을 **합성**한다 — stdout=`he`,
        stderr=`llo` 가 EXPECT=`hello` 에 걸려 조기 kill 을 유발하고, 최종 매칭은
        실패해 불필요한 FAIL 이 된다 (2026-08-25 실측).
        """
        with lock:
            return out.contains(needle_b) or err.contains(needle_b)

    forced_kill = waited_out = False
    for t in threads:
        t.join(timeout=0.05)
    seen_bytes = -1
    while any(t.is_alive() for t in threads):
        if time.monotonic() >= deadline or state["overflow"]:
            waited_out = True   # 명령은 끝났는데 출력을 쥔 자식을 시한까지 기다렸다
            break
        with lock:
            now_bytes = state["bytes"]
        # 새 바이트가 없으면 매칭 결과도 같다 — 재검색을 건너뛴다
        if now_bytes != seen_bytes:
            seen_bytes = now_bytes
            if _matched():
                break
        time.sleep(0.05)
        for t in threads:
            t.join(timeout=0)
    if any(t.is_alive() for t in threads):
        forced_kill = True
        _kill_group(proc, pgid)
        for t in threads:
            t.join(timeout=DRAIN_GRACE_S)
    if any(t.is_alive() for t in threads):
        for stream in (proc.stdout, proc.stderr):
            try:
                stream.close()
            except OSError:
                pass
        for t in threads:
            t.join(timeout=DRAIN_GRACE_S)

    if pgid is not None and not forced_kill:   # F-1398 — 출력을 돌린 채 남은 자식은 파이프를 쥐지 않아 위에서 안 걸린다. 판정이 끝난 CHECK 는 아무것도 남기지 않는다
        try:
            os.killpg(pgid, signal.SIGKILL)
        except OSError:   # 남은 자식이 없다
            pass

    stdout, stderr = out.text(), err.text()
    combined = stdout + ("\n" if stdout and stderr else "") + stderr

    if state["overflow"]:
        return Result(False, proc.returncode, combined,
                      f"출력이 {HARD_OUTPUT_BYTES} 바이트를 초과", killed=forced_kill, measured=False)
    if timed_out:
        return Result(False, proc.returncode, combined,
                      f"{timeout:.0f}초 timeout", killed=forced_kill, measured=False, timed_out=True)

    # EXPECT 는 원장 한 줄이라 개행을 담을 수 없다(ATTR_RE 가 줄 단위로 매칭하고
    # render_ledger 가 개행을 거부한다). 그래서 stdout+stderr 를 이어 붙일 때
    # 경계에서 EXPECT 가 합성되거나 잘릴 수 없다 — 사이에 개행이 들어가고
    # 한 줄 needle 은 한 스트림 안에서만 매칭된다.
    matched = gate.attrs["EXPECT"] in combined
    ok = proc.returncode == 0 and matched
    error = None
    if not matched and proc.returncode == 0 and (out.lost or err.lost):   # 가운데를 버렸다 — 없다고 단정하지 않는다
        return Result(False, 0, combined, f"출력 {state['bytes']} 바이트 — 앞 {MAX_OUTPUT_BYTES} · 끝 {TAIL_BYTES} 에 EXPECT 가 없다(가운데는 재지 않았다)",
                      killed=forced_kill, measured=False)
    if not ok:
        error = ("EXPECT 불일치" if proc.returncode == 0
                 else f"exit={proc.returncode}" + ("" if matched else " + EXPECT 불일치"))
    return Result(ok, proc.returncode, combined, error, killed=forced_kill, timed_out=waited_out and proc.returncode == 0 and not matched)


def _kill_group(proc, pgid=None) -> None:
    """⛔ pgid 는 **스폰 직후에 확보**해 둔 값을 넘긴다.

    셸이 먼저 종료하면 `os.getpgid(proc.pid)` 가 ProcessLookupError 를 던져
    그룹을 못 죽이고, 상속된 파이프를 붙잡은 손자를 그대로 남긴다.
    (`(cmd &) ; echo` 형태에서 실측 — 손자 sleep 30 을 30초 그대로 기다렸다)
    """
    if pgid is None:
        try:
            pgid = os.getpgid(proc.pid)
        except OSError:
            pgid = None
    if pgid is not None:
        try:
            os.killpg(pgid, signal.SIGKILL)
            return
        except OSError:
            pass
    try:
        proc.kill()
    except OSError:
        pass


# ── writeback (CAS + atomic) ────────────────────────────────────────────
def write_atomic(path: Path, text: str) -> None:
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), prefix=".gate-", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as f:
            f.write(text)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def ledger_lines(ledger) -> list:
    """원장을 파서와 **같은 방식**으로 줄 분해한다 (CRLF 정규화 포함)."""
    return ledger.text.replace("\r\n", "\n").split("\n")


def gate_block_hash(ledger, gate_id: str) -> str:
    """대상 게이트 블록의 해시 — writeback CAS 의 비교 범위.

    ⛔ **전체 파일 해시를 쓰지 않는다.** CHECK 는 최대 `TIMEOUT` 초(기본 120) 도는데,
    그 사이 사용자가 **무관한 형제 게이트**를 편집하면 전체 파일 해시가 바뀌어
    writeback 이 exit 3 으로 죽었다. 실행 결과를 잃는 것은 게이트가 만들려던 것과
    반대다 — 판정을 지키려고 판정을 버린다.

    ⛔ **범위는 파서가 정한다.** 이전 구현은 자체 스캐너로 블록을 다시 찾았고,
    그래서 파서와 문법이 갈렸다 — 파서는 펜스(```)를 건너뛰지만 스캐너는 몰랐다.

    범위에 넣는 것과 이유:

    | 포함 | 이유 |
    |------|------|
    | `- [ ] id: 제목` 줄 | ⛔ 제목이 바뀌면 **같은 증거가 다른 주장에 붙는다**. 제목은 승인 도장(`oracle_hash`)에도 들어간다 — 범위 정본은 `modules/gates.md` § 승인 계약 |
    | 그 게이트의 속성 줄 전부 | CHECK·EXPECT·CWD·TIMEOUT·MANUAL — oracle 자체 |
    | 그 게이트를 지목한 `ABANDON:` | 도는 중에 포기됐으면 met/unmet 기록이 포기와 모순된다 |

    범위에서 빼는 것 — 다른 게이트 블록, 헤더(`ROOT`/`STATE`), 빈 줄, 산문, 펜스 내부.
    헤더 변경은 `evaluate()` 진입부 가드가 본다(실행 **전** 판정이므로 여기서 중복 확인하지 않는다).

    ⛔ 겹친 쓰기는 이 해시로 보이지 않는다 — `_ledger_lock` 이 막는다(`modules/gates.md` § writeback CAS 범위).
    """
    gate = next((g for g in ledger.gates if g.id == gate_id), None)
    if gate is None:
        raise LedgerError(f"{gate_id}: 게이트가 원장에 없다 — CAS 기준을 세울 수 없다")
    lines = ledger_lines(ledger)
    return sha("\n".join(lines[n - 1] for n in sorted(set(gate.span))))


def apply_result(path: Path, baseline_hash: str, gate_id: str,
                 checked: bool, evidence: str) -> None:
    """대상 게이트의 체크박스와 EVIDENCE 만 고친다.

    ⛔ 편집 위치를 **파서 스팬**으로 잡는다. 자체 스캐너로 라인을 다시 찾으면
       파서가 무시하는 펜스 내부의 `- [ ] id:` 예시까지 고쳐 문서를 오염시킨다
       (2026-08-25 실측 — 예시가 `- [x]` 가 되고 증거까지 박혔다).
    """
    with _ledger_lock(path):
        _apply_result(path, baseline_hash, gate_id, checked, evidence)


@contextlib.contextmanager
def _ledger_lock(path: Path):
    """읽고 고쳐 쓰는 구간의 잠금(F-1463) — 같은 원장의 서로 다른 게이트를 두 실행이 함께 재면 나중 쓰기가 앞 결과를 지웠다.
    원장은 os.replace 로 바뀌므로 옆의 고정 파일을 잠근다. ponytail: 확정 · 상태 전환과는 잠그지 않는다 — 재는 도중에 함께 부르게 되면 그 명령도 여기로 온다"""
    if fcntl is None:
        yield
        return
    fd = os.open(path.with_name(path.name + ".lock"), os.O_CREAT | os.O_RDWR, 0o644)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        yield
    finally:
        os.close(fd)        # 닫으면 잠금도 풀린다


def _apply_result(path: Path, baseline_hash: str, gate_id: str, checked: bool, evidence: str) -> None:
    fresh = load(path)                     # 파서 재실행 — 스팬의 SSOT
    if gate_block_hash(fresh, gate_id) != baseline_hash:
        raise LedgerError(
            f"{gate_id}: 실행 중 이 게이트가 변경됨 — stale 덮어쓰기를 거부한다 (CAS 충돌)")
    gate = next((g for g in fresh.gates if g.id == gate_id), None)
    if gate is None:
        raise LedgerError(f"{gate_id}: writeback 대상을 찾지 못했다")

    lines = ledger_lines(fresh)
    box = lines[gate.line - 1]
    m = GATE_RE.match(box)
    if m is None:
        raise LedgerError(f"{gate_id}: 스팬이 게이트 줄을 가리키지 않는다 (line {gate.line})")
    lines[gate.line - 1] = f"- [{'x' if checked else ' '}] {gate_id}: {m.group(3)}"

    ev_line = gate.attr_lines.get("EVIDENCE")
    if ev_line is not None:
        lines[ev_line - 1] = f"  EVIDENCE: {evidence}"
    else:
        # EVIDENCE 부재 시 마지막 속성 뒤에 만든다.
        # ⛔ 없으면 체크박스만 [x] 가 되고 gate_state 는 "증거 없음"으로 unmet 을 반환한다 —
        #    PASS 를 출력하고도 --status 가 UNMET 이 되어 전진이 영구 차단된다 (2026-08-24 실측).
        attr_nums = [n for k, n in gate.attr_lines.items()]
        if not attr_nums:
            raise LedgerError(f"{gate_id}: EVIDENCE 를 기록할 위치를 찾지 못했다")
        lines.insert(max(attr_nums), f"  EVIDENCE: {evidence}")
    write_atomic(path, "\n".join(lines))


# ── 실행 사건 (원장 옆 덧붙이기) ─────────────────────────────────────────
EVENTS_NAME = "gate-events.jsonl"
EVENTS_SCHEMA = 1
SESSION_ENV = "CLAUDE_CODE_SESSION_ID"


def events_path(ledger_path: Path) -> Path:
    return ledger_path.with_name(EVENTS_NAME)


def event_fields(gate: Gate, kind: str) -> dict:
    """게이트 사건의 공통 칸 — 게이트 id · 실행 종류 · 승인 계약 해시(도장이 있을 때만 · 실행 전 대조를 마친 값)."""
    out = {"gate": gate.id, "kind": kind}
    if "APPROVED_ORACLE_HASH" in gate.attrs:
        out["contract"] = gate.attrs["APPROVED_ORACLE_HASH"]
    return out


LAST_RUNS_S = 3   # 종료 훅은 판정기를 20초에 끊는다


def ran_for(event):
    """그 실행이 검사를 돌린 초 — 결과를 받아 쓴 실행(`reused`) · 미판정 · 시작하지 못한 실행과, 초가 없거나 깨진 줄은 None 이다."""
    took = event.get("seconds")
    idle = event.get("reused") or event.get("result") == "UNRUN" or event.get("exit") is None
    return None if idle or isinstance(took, bool) or not isinstance(took, (int, float)) or not 0 <= took < 1e9 else took


def run_note(event) -> str:
    """줄 끝에 붙는 `(마지막 실행 <초>초 · <까닭>)`(F-1430) — 초를 모르면 빈 문자열. 검사를 돌리지 않은 실행은 그 앞에 실제로 돈 초(`ran`)를 따로 적는다."""
    if not event:
        return ""
    took, before, code = ran_for(event), event.get("ran"), event.get("exit")
    why = ("실행하지 못함" if code is None else "미판정" if event.get("result") == "UNRUN" else "결과를 다시 씀" if event.get("reused")
           else "시간 제한" if event.get("timed_out") else f"exit {code}")
    if took is not None:
        return f" (마지막 실행 {took:.1f}초 · {why})"
    return f" (마지막 실행 {why} · 그 앞에 돈 시간 {before:.1f}초)" if before is not None else f" (마지막 실행 {why})" if "seconds" in event else ""


def last_runs(ledger) -> dict:
    """게이트 id → 지금 승인 계약으로 잰 마지막 check 사건 + `ran`(그때까지 마지막으로 실제로 돈 초 · 모르면 None). 다시 확정한 게이트는 아직 잰 적이 없는 것이고,
    도장이 없는 게이트는 무엇을 쟀는지 몰라 뺀다. 읽는 데 `LAST_RUNS_S` 를 넘기면 빈 표다 — 초는 덧붙이는 말이라 판정이 기다리지 않는다."""
    stamps, out, key = {g.id: g.attrs.get("APPROVED_ORACLE_HASH") for g in ledger.gates}, {}, sha(str(ledger.path))
    for e in _event_rows(ledger.path, time.monotonic() + LAST_RUNS_S):
        if e is None:
            return {}
        gid = e.get("gate")
        if e["ledger"] == key and e.get("type") == "check" and isinstance(gid, str) and stamps.get(gid) and e.get("contract") == stamps[gid]:
            took, ran = ran_for(e), out.get(gid, {}).get("ran")
            if took is not None and e.get("timed_out"):   # 끊긴 실행의 초는 적어도 그만큼이라는 뜻이다 — 그것뿐이면 길이를 모른다
                took = None if ran is None else max(took, ran)
            out[gid] = dict(e, ran=ran if took is None else took)
    return out


def append_events(ledger_path: Path, rows: list) -> None:
    """`rows`(종류 · 칸 쌍)를 원장 옆 사건 파일에 한 번의 쓰기로 덧붙인다 — 원장 본문은 건드리지 않는다.

    ⛔ **읽고 고쳐 쓰지 않는다.** 같은 폴더의 원장 여럿 · 판정기 여럿이 함께 쓴다 — 읽고 다시 쓰면 나중 쓰기가 앞 줄을
       지운다. `O_APPEND` 로 열고 `flock` 안에서 쓴다. 원장처럼 `os.replace` 로 바꾸지 않으므로 잠금이 파일에 남는다.
    ⛔ **경로 원문을 담지 않는다.** 원장은 정규 경로의 해시로만 가리키고 cwd · CHECK 출력은 싣지 않는다.
    - Warning: 기록 실패는 판정을 바꾸지 않는다 — 경고 한 줄만 낸다. 관측 장치가 판정 · 종료 코드를 바꾸면 안 된다.
    """
    try:
        stamp = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        sid = os.environ.get(SESSION_ENV, "").strip()
        lines = []
        for kind, fields in rows:
            rec = {"schema": EVENTS_SCHEMA, "id": uuid.uuid4().hex, "type": kind, "ledger": sha(str(ledger_path))}
            rec.update(fields)
            rec["at"] = stamp
            if sid:
                rec["session"] = sid
            lines.append(json.dumps(rec, ensure_ascii=False) + "\n")
        data = "".join(lines).encode("utf-8")
        fd = os.open(str(events_path(ledger_path)), os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o644)
        try:
            if fcntl is not None:
                fcntl.flock(fd, fcntl.LOCK_EX)
            while data:
                data = data[os.write(fd, data):]
        finally:
            os.close(fd)        # 닫으면 잠금도 풀린다
    except Exception as e:      # noqa: BLE001 — 기록 실패가 판정 · 종료 코드를 바꾸지 않는다
        print(f"⚠️  사건 기록 실패 — 판정 · 종료 코드는 그대로다 ({type(e).__name__}: {getattr(e, 'strerror', None) or e})",
              file=sys.stderr)


def confirm_token(gate_id: str, criterion_hash: str, stamp: str) -> str:
    """MANUAL 확인 토큰 — `--confirm` 이 발급하고 `gate_state` 가 재계산해 대조한다."""
    return sha(f"{gate_id}|{criterion_hash}|{stamp}")[:8]


def parse_evidence(evidence: str) -> dict:
    """`sig=…; exit=…; cwd=…` 형태를 키-값으로 푼다."""
    out = {}
    for part in evidence.split(";"):
        if "=" in part:
            k, _, v = part.partition("=")
            out[k.strip()] = v.strip()
    return out


def gate_state(gate: Gate, ledger=None) -> str:
    """met / unmet / abandoned / deferred — 체크박스가 아니라 **인증된** 증거가 판정한다.

    ⛔ `ledger` 없이 호출하면 서명 검증을 건너뛴다. 호출부는 반드시 넘긴다 —
       인자를 optional 로 둔 것은 기존 호출부 호환이 아니라 **순환 참조 회피**용이고,
       실제 판정 경로(evaluate·set_state)는 모두 전달한다.
    """
    if gate.abandoned_reason:
        return "abandoned"
    # ⛔ 지금 릴리즈가 아닌 DEFER 는 판정하지 않는다 — 원장을 모르면 지금을 몰라 미룸을 인정하지 않는다
    if gate.deferred and ledger is not None and gate.deferred[0] != ledger.headers.get("CURRENT_RELEASE", "").strip():
        return "deferred"
    if not gate.checked:
        return "unmet"
    evidence = gate.attrs.get("EVIDENCE", "").strip()
    if not evidence or evidence == "pending":
        return "unmet"

    if gate.is_runnable:
        # ⛔ 증거가 자기 oracle 에 묶여 있는지 본다. 손으로 쓴 텍스트는 여기서 떨어진다.
        if ledger is None:
            return "unmet"
        fields = parse_evidence(evidence)
        declared_sig = fields.get("sig", "")
        if not declared_sig:
            return "unmet"
        cwd = resolve_cwd(gate, ledger)
        try:
            exit_code = int(fields.get("exit", ""))
        except ValueError:
            return "unmet"
        output = ev_dec(fields.get("output", ""))
        recorded_env = fields.get("env", "")
        if declared_sig != evidence_signature(gate, cwd, exit_code, output, recorded_env):
            return "unmet"
        if exit_code != 0:
            return "unmet"   # 증거가 진짜여도 실패한 실행이면 미충족
        # 승인된 oracle 이 선언돼 있으면 현재 oracle 과 일치해야 한다
        approved = gate.attrs.get("APPROVED_ORACLE_HASH")
        if approved and approved != oracle_hash(gate, cwd):
            return "unmet"
        if pin_changed(gate, ledger):
            return "unmet"   # 승인 뒤 핀 파일이 바뀌었다 — 그 증거는 지금 입력을 재지 않았다

    if gate.is_manual:
        # ⛔ CRITERION_HASH 가 MANUAL 문구에서 실제로 유도되는지 먼저 본다.
        #    이 검사가 없으면 조건 문구만 바꾸고 hash 를 그대로 둬서 통과시킬 수 있다.
        if gate.attrs.get("CRITERION_HASH", "") != sha(gate.attrs.get("MANUAL", "")):
            return "unmet"
        confirmed = gate.attrs.get("CONFIRMED", "").split()
        if len(confirmed) < 3:
            return "unmet"
        stamp, chash, token = confirmed[0], confirmed[1], confirmed[2]
        if chash != gate.attrs.get("CRITERION_HASH", ""):
            return "unmet"  # 확인 조건이 바뀌면 이전 확인은 무효
        # ⛔ 토큰을 재계산해 대조한다. 이 검사가 없으면 `CONFIRMED: fake <공개hash> fake`
        #    로 met 을 만들 수 있다 (2026-08-24 실측 — hash 는 원장에 적혀 있어 공개값이다).
        if token != confirm_token(gate.id, chash, stamp):
            return "unmet"
    return "met"


def work_records(ledger: Ledger) -> list:
    """진행 기록이 있는 게이트 id — PASS 증거 · 강등 기록(reverify 이력) · `--confirm` 기록.

    ⛔ **진위가 아니라 흔적을 본다.** `- [x]` · 빈 값/`pending` 이 아닌 `EVIDENCE:` · `CONFIRMED:` 가 하나라도
       있으면 기록이다 — 서명이 깨진 증거·손으로 쓴 증거도 센다. 기록 판정이 증거 진위에 기대면 증거를 위조한
       원장이 '기록 없음' 으로 읽혀 착수 전(planned)으로 되돌아간다. 애매하면 거부 쪽으로 기운다.
    ⛔ **잡지 못하는 것**: 한 번도 통과하지 못한 실행(첫 실행 FAIL 은 `pending` 으로 남는다)과 게이트를 아예
       돌리지 않은 작업 — 흔적이 0 이라 `active → planned` 가 허용된다(잔존 위험 — `modules/gates.md` STATE 절).
    """
    return [g.id for g in ledger.gates if has_work_record(g)]


def has_work_record(gate: Gate) -> bool:
    """게이트 하나의 진행 기록 흔적 — `work_records` 와 강등 표지(`evaluate`)가 같은 술어를 쓴다."""
    ev = gate.attrs.get("EVIDENCE", "").strip()
    return gate.checked or ev not in ("", "pending") or "CONFIRMED" in gate.attrs


def planned_refusal(ledger: Ledger):
    """`planned`(승인·미착수)의 전제를 못 갖추면 `(거부 토큰, 이유)`, 갖추면 None.

    `active → planned` 전이와 `planned` 원장의 `--status` no-op 이 **같은 정의**를 쓴다 — 손으로 `STATE: planned`
    를 쓴 원장이 전이 전제를 건너뛰어도 no-op 이 되지 않는다.
    """
    if ledger.headers.get("APPROVED", "").strip().lower() != "yes":
        return "not-approved", "확정(`--finalize`) 전 원장이다 — 승인·미착수가 아니라 draft"
    recorded = work_records(ledger)
    if recorded:
        return "work-recorded", f"진행 기록이 있는 게이트 {len(recorded)}개 — {', '.join(recorded)}"
    return None


def resolve_cwd(gate: Gate, ledger: Ledger) -> str:
    return gate.attrs.get("CWD") or ledger.root      # 검증된 정규 경로 (헤더 원문 아님)


@contextlib.contextmanager
def _running_mark(path: Path):
    """F-1421 — 재는 동안 `<원장>.running.<프로세스 번호>` 를 잠근 채 둔다(글 = 세션). 종료 훅이 그 잠금을 보고 이 세션이 재는 중인 원장을 막지 않는다.
    잠금이 말하므로 강제로 죽어 파일만 남으면 재는 중이 아니다 — 남은 것은 다음 실행이 치운다. 만들지 못해도 판정은 그대로다."""
    mine, fd = path.with_name(f"{path.name}.running.{os.getpid()}"), None
    if fcntl is not None:
        with contextlib.suppress(OSError):
            for old in glob.glob(glob.escape(f"{path}.running.") + "*"):
                with contextlib.suppress(OSError, ValueError):   # 잠겼는지로 가르지 않는다 — 막 만들고 아직 잠그지 않은 남의 표지를 지운다
                    try:
                        os.kill(int(old.rpartition(".")[2]), 0)
                    except ProcessLookupError:
                        os.unlink(old)
            fd = os.open(mine, os.O_CREAT | os.O_RDWR | os.O_TRUNC, 0o644)
            fcntl.flock(fd, fcntl.LOCK_EX)
            os.write(fd, os.environ.get(SESSION_ENV, "").strip().encode())
    try:
        yield
    finally:
        if fd is not None:
            with contextlib.suppress(OSError):
                os.unlink(mine)
            os.close(fd)


def evaluate(ledger: Ledger, mode: str, budget_s: float, only=None) -> int:
    """mode: status(미실행) | run(미충족만 — `only` 로 이름을 댄 게이트는 충족이어도 재실행) | reverify(전부 재실행).

    ⛔ 수명주기 가드가 **여기** 있어야 한다. 문서(modules/gates.md)가 선언한
       `STATE: closed` no-op · `FZ_GATES_OFF` kill-switch · `ROOT` 불일치 no-op 를
       실행체가 전혀 보지 않던 결함이 있었다 (2026-08-24 실측: closed 원장이 실행되고
       `FZ_GATES_OFF=1` 이 무시됐다 — 문서가 유일한 세션 kill-switch 라 부른 것).
    """
    if ledger.headers.get("APPROVED", "").strip().lower() != "yes":
        runnable = [g for g in ledger.gates if g.is_runnable]
        if runnable and not any("APPROVED_ORACLE_HASH" in g.attrs for g in runnable):
            print(f"⚠️  {ledger.path.name}: 미확정 원장 (draft) — 승인 도장이 없어 "
                  "CHECK 교체를 막지 못한다. 확정은 `--finalize`", file=sys.stderr)
    if os.environ.get("FZ_GATES_OFF") == "1":
        print("FZ_GATES_OFF=1 — 게이트 판정을 건너뛴다 (원장 STATE 는 불변)")
        return EXIT_OK
    if ledger.state == "closed":
        if mode != "status":   # F-1241 — 재라고 부른 호출에 0 을 내면 재측정 PASS 로 읽힌다(planned 와 같은 3)
            raise LedgerError(f"{ledger.path.name}: STATE closed — 닫힌 원장이라 재지 않았다. 기록 판정은 `--status`")
        print(f"{ledger.path.name}: STATE closed — no-op")
        return EXIT_OK
    if ledger.state == RELEASED and mode != "status":
        # F-344 — 시점 고정 CHECK 를 다시 돌려 FAIL · 강등으로 쓰지 않는다. 판정은 `--status` 와 같다(기록 증거)
        print(f"{ledger.path.name}: STATE released {ledger.release_tag} — 시점 고정 원장: CHECK 를 다시 돌리지 않고 "
              "기록으로 판정한다(F-344)")
        mode = "status"
    if ledger.state == PLANNED:
        # ⛔ planned 는 **판정(`--status`, Stop hook 경로)에서만** no-op 이다. 실행은 착수다 — 착수 전 원장에
        #    증거를 쓰면 '착수 전' 이 거짓이 된다. 그래서 실행·`--only` 는 막고 `--set-state active` 를 요구한다.
        if mode != "status":
            raise LedgerError(f"{ledger.path.name}: STATE planned(승인·미착수) 원장은 실행하지 않는다 — "
                              "착수는 `--set-state active` 뒤에 (fz-code Phase 0.4)")
        refusal = planned_refusal(ledger)
        if refusal is None:
            waiting = sum(1 for g in ledger.gates if gate_state(g, ledger) == "unmet")
            print(f"{ledger.path.name}: STATE planned — 착수 전. 미충족 {waiting}건은 구현 게이트라 "
                  "막지 않는다 (착수: --set-state active)")
            return EXIT_OK
        # ⛔ 전제가 깨진 planned(손편집 · 기록 뒤 STATE 만 바꿈)는 no-op 이 아니다 — active 로 판정한다
        print(f"⚠️  {ledger.path.name}: STATE planned 인데 {refusal[1]} — 착수 전으로 볼 수 없어 active 로 판정한다",
              file=sys.stderr)

    if mode != "status":
        print(f"예산 {budget_s:g}초")
        # F-562 — 기본 예산 바닥이 960 이라 `budget_s > 600` 은 늘 참이었다(10초 원장에도 NOTE). 실제로 걸릴 수 있는 시간으로 판정한다
        if min(budget_s, timeout_total(ledger, only)) > 600:
            print(f"NOTE 예산 {budget_s:g}초 > 600 — 도구 전경 실행 상한을 넘을 수 있다. "
                  "--only 로 나누거나 백그라운드로 돌린다")
    unmet, met, abandoned, deferred, ran, stamp_only = [], [], [], [], 0, 0
    runner_cache = None   # F-1056 — 이 실행의 러너 결과 폴더(부작용 없는 게이트가 처음 돌 때 만든다 · 끝에 지운다)
    # 사건의 실행 종류 — 호출자가 넘기는 표지가 아니라 이 판정기의 실행 모드다(재검증 · 그 밖의 운영 판정은 단계 판정)
    kind = "reverify" if mode == "reverify" else "step"
    last, started = last_runs(ledger), time.monotonic()   # 곁 기록을 읽는 시간은 게이트의 예산이 아니다

    # ⛔ fz-code 는 "해당 Step 게이트"만 돌려야 한다. 선택자가 없으면 미래 Step 게이트가
    #    함께 실행돼 실패하고, 첫 Step 에서 영구 정지한다 (2026-08-24 리뷰 지적).
    targets = ledger.gates
    if only:
        wanted = {s.strip() for s in only.split(",") if s.strip()}
        missing = wanted - {g.id for g in ledger.gates}
        if missing:
            raise InfraError(f"--only 에 없는 게이트 id: {', '.join(sorted(missing))}")
        targets = [g for g in ledger.gates if g.id in wanted]
        # F-747 — `--only` 는 지목한 게이트의 도장만 본다. 확정 뒤 다른 게이트의 문구를 고쳐 도장이 어긋나도
        #    단계 게이트만 돌리는 흐름에서는 출하 직전 상태 전이까지 드러나지 않았다 — 막지 않고 순서 전체를 알린다
        for g in ledger.gates:
            declared = g.attrs.get("APPROVED_ORACLE_HASH")
            if g.id in wanted or not g.is_runnable or declared is None:
                continue
            if declared != oracle_hash(g, resolve_cwd(g, ledger)):
                print(f"  ⚠️  {g.id}: --only 밖 게이트의 APPROVED_ORACLE_HASH 불일치 — 승인 뒤 계약 문구가 바뀌었다. "
                      f"재승인 `--finalize --only {g.id}` 뒤 `--only {g.id}` 재실행(F-747)")

    for gate in targets:
        state = gate_state(gate, ledger)
        if state == "abandoned":
            abandoned.append(gate)
            print(f"  ABANDON {gate.id}: {gate.abandoned_reason}")
            continue
        if state == "deferred":
            deferred.append(gate)
            print(f"  DEFER {gate.id}: {gate.deferred[0]} — {gate.deferred[1]}")
            continue

        if mode == "status" or not gate.is_runnable:
            drift = tool_drift(gate, ledger, state) if mode == "status" else []
            if drift:
                unmet.append(gate)
                print(f"  DRIFT {gate.id}: 도구 부재 — {', '.join(drift)} (환경 드리프트 · 기록 판정은 met · 원장 무변경)")
                continue
            (met if state == "met" else unmet).append(gate)
            if state != "met":
                print(f"  UNMET {gate.id}: {gate.title}{run_note(last.get(gate.id))}")
            elif ledger.state == RELEASED:
                print(f"  RELEASED {gate.id}: {ledger.release_tag} 기록 판정 — 다시 돌리지 않았다")
            continue

        # ⛔ `--only` 로 이름을 댄 게이트는 충족이어도 다시 돈다(F-330) — 고친 뒤 그 게이트를 지목한 호출이 옛 도장만
        #    읽고 통과하면 '재실행 PASS' 로 오독한다. 떨어지면 아래 FAIL 경로가 강등 기록을 남긴다
        if mode == "reverify" and state == "met" and "ONCE" in gate.attrs and not only:
            met.append(gate)
            stamp_only += 1
            print(f"  ONCE  {gate.id}: 1회성 게이트 — --reverify 가 다시 돌리지 않는다(기록 판정 · {gate.attrs['ONCE']} · F-235)")
            continue
        if mode == "run" and state == "met" and not only:
            met.append(gate)
            # ⛔ 조용히 건너뛰지 않는다 — "ALL MET" 을 재실행으로 읽는 오독(F-330)을 막는다
            stamp_only += 1
            print(f"  MET   {gate.id}: 기록된 증거 — 다시 돌리지 않았다(재실행은 --reverify · --only <id>)")
            continue

        cwd = resolve_cwd(gate, ledger)
        declared = gate.attrs.get("APPROVED_ORACLE_HASH")
        if declared is not None:
            actual = oracle_hash(gate, cwd)
            if declared != actual:
                raise LedgerError(
                    f"{gate.id}: APPROVED_ORACLE_HASH 불일치 (선언 {declared} / 실측 {actual})"
                    " — 승인 후 oracle 이 바뀌었다. 재승인이 필요하다")
        if pin_changed(gate, ledger):
            raise LedgerError(f"{gate.id}: PIN 파일이 승인 뒤 바뀌었다 — 재승인: --finalize --only {gate.id}")

        if not Path(cwd).is_dir():
            raise LedgerError(f"{gate.id}: CWD 가 디렉토리가 아니다 — {cwd}")

        # ⛔ **도구 부재는 실패가 아니라 미판정이다** (S20). CHECK 를 돌리기 전에 막는다 —
        #    `shell=True` 라 도구가 없으면 셸이 **exit 127** 을 내고, 그것을 FAIL 로 기록하면
        #    "게이트가 깨졌다"고 오귀속한다. 사람이 할 일이 다르다(도구를 깔아라 vs 코드를 고쳐라).
        #    같은 오귀속의 실측 사례가 `fz-findings` F-288 이다.
        #    ⛔ **원장은 건드리지 않는다** — BUDGET 과 같다. 판정을 못 했을 뿐이므로
        #       과거 증거를 pending 으로 지우지 않는다. 대신 unmet 이라 통과도 아니다.
        gone = missing_tools(gate)
        if gone:
            unmet.append(gate)
            print(f"  UNRUN {gate.id}: 필요 도구 부재 — {', '.join(gone)} (⛔ 실패 아님, 미판정)")
            continue
        # 환경 변수 부재도 같은 자리 · 같은 처리다(F-342) — CHECK 를 돌리지 않고 원장을 건드리지 않는다
        run_env = impl_env(ledger)
        gone = missing_env(gate, run_env)
        if gone:
            unmet.append(gate)
            print(f"  UNRUN {gate.id}: 필요 환경 변수 부재 — {', '.join(gone)} (⛔ 실패 아님, 미판정)")
            continue

        baseline = gate_block_hash(load(ledger.path), gate.id)
        why = instrument_review_problem(gate, cwd)   # 측정 전 검토가 없으면 CHECK 를 돌리지 않고 FAIL(F-779)
        reusable = gate.attrs.get("SIDE_EFFECTS", "").strip() in REUSE_SIDE_EFFECTS
        tree = reuse_tree(gate, cwd, run_env, started + budget_s) if reusable else None   # CHECK 가 읽을 트리 — 실행 전에 잰다(F-1056 재사용 키 · 재사용 못 하는 게이트는 재지 않는다)
        # F-1056 — 같은 계약 · 같은 트리 지문 위 마지막 PASS 는 다시 돌리지 않는다. `--only` 로 이름을 댄 게이트는 늘 돈다.
        #   ⛔ 도장 대조 · PIN · 도구 · 환경 변수 · 측정 전 검토를 다 통과한 뒤에만 — 앞에 두면 도구를 지워도 REUSE 였다(GR2-02)
        #   ⛔ 지문을 재다 예산을 넘겼으면 재사용하지 않는다 — 측정 전 검토 실패는 예산과 무관하게 FAIL 로 남긴다(F-1104)
        remaining = budget_s - (time.monotonic() - started)
        if remaining > MIN_PER_CHECK_S and not why and mode == "reverify" and state == "met" and not only and reuse_pass(gate, ledger, cwd, run_env, tree):
            met.append(gate)
            stamp_only += 1
            print(f"  REUSE {gate.id}: 같은 계약 · 같은 트리 지문 위 마지막 PASS — 다시 돌리지 않았다(F-1056 · 재실행은 --reverify --only {gate.id})")
            continue
        if remaining <= MIN_PER_CHECK_S and not why:
            unmet.append(gate)
            print(f"  BUDGET {gate.id}: 예산 소진 — 미판정은 통과가 아니다")
            continue

        # F-1056 — `run_runners.py --once` 가 보는 두 변수. 결과 나눔은 부작용 없는 게이트끼리 · 이 실행 안에서만(새 폴더)
        gate_env = dict(run_env if run_env is not None else os.environ)
        gate_env[GATE_TIMEOUT_ENV] = f"{min(float(gate.attrs.get('TIMEOUT', DEFAULT_TIMEOUT_S)), remaining):g}"
        for k in (RUNNER_CACHE_ENV, RUNNER_NOTICE_ENV):
            gate_env.pop(k, None)
        if only:   # 이름을 대고 다시 재는 길 — 하루 안 통과 기록(run_runners.py · F-1101)을 읽지 않고 실제로 돈다(통과는 적는다)
            gate_env[RUNNER_FRESH_ENV] = "1"
        if reusable:
            if runner_cache is None:
                runner_cache = tempfile.mkdtemp(prefix="fz-runner-cache-")
            notice = Path(runner_cache, f"notice-{gate.id}")
            gate_env.update({RUNNER_CACHE_ENV: runner_cache, RUNNER_NOTICE_ENV: str(notice)})
        t0 = time.monotonic()
        result = Result(False, None, "", f"INSTRUMENT_REVIEW — {why}") if why else run_check(gate, cwd, remaining, gate_env)
        took = round(time.monotonic() - t0, 1)
        if reusable and notice.is_file():
            try:
                told = notice.read_text(encoding="utf-8", errors="replace").splitlines()
            except OSError as e:   # 알림은 보조다 — 못 읽어도 판정은 그대로다
                told = [f"알림 파일을 읽지 못했다({type(e).__name__})"]
            for ln in told:
                print(f"  REUSED {gate.id}: {ln}")
        ran += 1

        env_digest = env_fingerprint()
        signature = evidence_signature(gate, cwd, result.exit_code, result.output, env_digest)
        killed_field = "; killed=descendant" if result.killed else ""
        tree_field = f"; tree={tree}" if tree else ""
        evidence = (f"sig={signature}; exit={result.exit_code}; cwd={ev_enc(cwd)}; "
                    f"env={env_digest}{killed_field}{tree_field}; "
                    f"output={ev_enc(tail(result.output))}")
        if result.killed:
            # 판정은 안 뒤집지만 흔적을 남긴다 — CHECK 가 프로세스를 새고 있다.
            print(f"  KILL  {gate.id}: 잔존 손자를 강제 종료했다 — CHECK 가 프로세스를 남긴다")
        trace = shell_trace(result)
        # ⛔ 사건은 CHECK 를 실제로 돌린 판정만 남긴다 — 위에서 건너뛴 게이트 · 도장 판정 · 기준선 · 진단 추적은 이 자리에 오지 않는다
        fields = dict(event_fields(gate, kind), seconds=took, exit=result.exit_code, timed_out=result.timed_out, **({"reused": True} if reusable and notice.is_file() else {}))
        if trace:
            # 판정을 믿을 수 없는 출력 — 도구 부재와 같은 자리 · 같은 처리(원장 무변경 · 통과 아님)
            unmet.append(gate)
            print(f"  UNRUN {gate.id}: CHECK 출력에 셸 오류 흔적 — {trace} (⛔ 통과 아님, 미판정)")
            append_events(ledger.path, [("check", dict(fields, result="UNRUN"))])
            continue
        if result.ok:
            apply_result(ledger.path, baseline, gate.id, True, evidence)
            # ⛔ 쓴 것을 디스크에서 다시 읽어 판정한다. writeback 이 잘못 써도
            #    메모리 상태로 met 을 세면 `ALL MET` 을 출력하고 `--status` 는
            #    UNMET 이 되는 불일치가 생긴다 (EVIDENCE 미삽입 결함의 재발 경로).
            recheck = load(ledger.path)
            rg = next((g for g in recheck.gates if g.id == gate.id), None)
            if rg is None or gate_state(rg, recheck) != "met":
                print(f"  FAIL  {gate.id}: 통과했으나 원장에 met 으로 기록되지 않았다")
                unmet.append(gate)
                append_events(ledger.path, [("check", dict(fields, result="FAIL"))])
                continue
            print(f"  PASS  {gate.id}: {gate.title}")
            met.append(gate)
            append_events(ledger.path, [("check", dict(fields, result="PASS"))])
        else:
            print(f"  FAIL  {gate.id}: {gate.title}{'' if why else run_note(fields)}")
            print(f"        {result.error}; output={fail_excerpt(result.output)}")
            # ⛔ 진행 기록이 있던 게이트(이번 판정 전 met · `- [x]` · 증거 흔적 — 재승인으로 unmet 이 된 PASS 와 위조
            #    증거 포함)가 떨어지면 `pending` 이 아니라 강등 기록을 남긴다 — `pending` 이면 미착수와 구별되지 않아 진행
            #    기록이 사라진 원장이 `--set-state planned` 로 착수 전이 된다. 술어는 `work_records` 와 같다(흔적이지 진위가
            #    아니다). 이미 강등된 게이트가 다시 떨어져도 기록을 지우지 않는다. 첫 실행 FAIL 은 `pending` 그대로.
            demoted = state == "met" or has_work_record(gate)
            apply_result(ledger.path, baseline, gate.id, False, DEMOTED_EVIDENCE if demoted else "pending")
            unmet.append(gate)
            if not why:
                # 측정 전 검토가 없어 CHECK 를 돌리지 않은 FAIL 은 사건이 아니다. 강등 줄은 충족 → 미충족으로 떨어진 때만이다
                #    (이미 미충족인 흔적 게이트가 다시 떨어진 것은 상태 변화가 아니다) — 두 줄을 한 번에 쓴다
                append_events(ledger.path, [("check", dict(fields, result="FAIL"))]
                              + ([("demote", event_fields(gate, kind))] if state == "met" else []))

    if runner_cache is not None:
        shutil.rmtree(runner_cache, ignore_errors=True)   # ponytail: 루프 안 예외로 끝나면 임시 폴더가 남는다 — 판정에는 쓰이지 않는다(실행마다 새 폴더)
    total = len(targets)
    counts = f"abandoned: {len(abandoned)}, deferred: {len(deferred)}"
    # ⛔ 재실행 수는 0 이어도 적는다 — 빠지면 "재실행 0" 과 "표시 안 함" 이 같아 보인다(F-330)
    suffix = "" if mode == "status" else f", reran: {ran}, stamp-only: {stamp_only}"
    if unmet:
        print(f"{ledger.path.name}: {total} gates")
        print(f"UNMET: {len(unmet)} (met: {len(met)}, {counts}{suffix})")
        for g in unmet:
            print(f"  {g.id}")
        return EXIT_UNMET
    print(f"{ledger.path.name}: {total} gates")
    print(f"ALL MET ({len(met)} met, {counts}{suffix})")
    return EXIT_OK


def confirm(ledger: Ledger, gate_id: str) -> int:
    if ledger.state == PLANNED:
        # 확인 기록은 진행 기록이다 — 착수 전 원장에 쓰면 planned 의 전제가 깨진다
        raise LedgerError(f"{ledger.path.name}: STATE planned(승인·미착수) 원장에는 확인을 기록하지 않는다 — "
                          "착수는 `--set-state active` 뒤에")
    gate = next((g for g in ledger.gates if g.id == gate_id), None)
    if gate is None:
        raise InfraError(f"게이트 {gate_id} 이 원장에 없다")
    if not gate.is_manual:
        raise InfraError(f"{gate_id} 은 MANUAL 게이트가 아니다")

    criterion = gate.attrs.get("MANUAL", "")
    expected_hash = sha(criterion)
    declared = gate.attrs.get("CRITERION_HASH", "")
    # ⛔ 확인을 기록할 자리를 **묻기 전에** 본다(F-440). 이전 판은 EVIDENCE 를 만나면 블록 처리를 끝내서,
    #    EVIDENCE 가 CRITERION_HASH 보다 앞이거나 줄이 없으면 `[x]` 만 찍고 CONFIRMED 없이 '기록됨' 이라 했다.
    # ⛔ 자리는 파서가 정한다(gate.line · attr_lines — 펜스 · 블록 경계 문법이 한 벌). 자체 스캐너를 두면 펜스 안 예시 줄을
    #    속성으로 세어 정상 원장을 거부한다(gate_block_hash 와 같은 교훈). 속성 중복은 파서가 이미 거부한다
    lines = ledger.text.replace("\r\n", "\n").split("\n")
    bad = [k for k in ("CRITERION_HASH", "EVIDENCE") if k not in gate.attr_lines]
    head = GATE_RE.match(lines[gate.line - 1])
    if bad or not head or head.group(2) != gate_id:
        raise LedgerError(f"{gate_id}: MANUAL 블록에 {' · '.join(bad) or '머리 줄'} 줄이 없다 — "
                          "확인을 기록할 자리가 없다(원장 무변경). 블록을 고친 뒤 다시 실행한다")
    print(f"확인 조건: {criterion}")
    if declared and declared != expected_hash:
        print(f"⛔ CRITERION_HASH 가 조건과 어긋난다 (선언 {declared} / 실측 {expected_hash})")

    if not sys.stdin.isatty():
        # ⛔ 모델·hook·워커는 비대화형이라 여기서 멈춘다. 이것이 MANUAL 의 무결성이다.
        print("⛔ 비대화형 환경 — 사용자가 직접 터미널에서 실행해야 한다", file=sys.stderr)
        return EXIT_INFRA

    answer = input("이 조건을 직접 확인했습니까? (y/N) ").strip().lower()
    if answer != "y":
        print("확인 취소 — 게이트는 미충족으로 남는다")
        return EXIT_UNMET

    stamp = time.strftime("%Y-%m-%dT%H:%M:%S%z")
    token = confirm_token(gate_id, expected_hash, stamp)
    baseline = sha(ledger.text)                 # ⛔ 파싱한 원문 기준 CAS — 파싱 뒤 · 쓰기 전 변경을 모두 잡는다
    start = gate.line - 1
    hline, eline = gate.attr_lines["CRITERION_HASH"] - 1, gate.attr_lines["EVIDENCE"] - 1
    drop = {gate.attr_lines["CONFIRMED"] - 1} if "CONFIRMED" in gate.attr_lines else set()   # 기존 확인 줄은 새 것으로 대체
    out = []
    for i, raw in enumerate(lines):
        if i in drop:
            continue
        if i == start:
            raw = f"- [x] {gate_id}: {head.group(3)}"
        elif i == hline:
            raw = f"  CRITERION_HASH: {expected_hash}"
        elif i == eline:
            raw = "  EVIDENCE: 사용자 직접 확인"
        out.append(raw)
        if i == hline:
            out.append(f"  CONFIRMED: {stamp} {expected_hash} {token}")
    if sha(ledger.path.read_text(encoding="utf-8")) != baseline:
        raise LedgerError(f"{gate_id}: 확인 중 원장이 변경됨 (CAS 충돌)")
    write_atomic(ledger.path, ledger.newline.join(out))
    # ⛔ 쓴 것을 다시 읽어 판정한다 — '기록됨' 출력은 met 의 증거가 아니다
    try:
        fresh = load(ledger.path)
        again = next((g for g in fresh.gates if g.id == gate_id), None)
        state = gate_state(again, fresh) if again else "없음"
    except (LedgerError, InfraError) as e:
        state = f"재파싱 실패 {e}"
    if state != "met":
        print(f"⛔ 확인을 썼지만 다시 읽은 판정이 {state} — CRITERION_HASH · CONFIRMED · EVIDENCE 줄을 확인한다", file=sys.stderr)
        return EXIT_UNMET
    print(f"확인 기록됨 — token {token} · 다시 읽은 판정 met")
    return EXIT_OK


# ── self-test (매니페스트 기반) ─────────────────────────────────────────
FIXTURES = ROOT / "tests" / "fixtures" / "gates"
# manifest 의 경로 인자는 플러그인 루트 기준으로 적는다 — 사람이 루트에서 그대로 복사해 돌릴 수 있게.
FIXTURES_REL = "tests/fixtures/gates/"


def sandbox_args(args, sandbox: Path) -> list:
    """manifest 의 루트 기준 fixture 경로 인자를 sandbox 사본 경로로 옮긴다.

    ⛔ 그대로 두면 호출자 cwd 기준으로 풀린다 — 루트 밖에서 돌리면 verdict-* 11개가
       파일을 못 찾아 exit 2 로 FAIL 했다(F-338). 원장이 sandbox 사본을 쓰는 것과도 맞춘다.
    """
    return [str(sandbox / a[len(FIXTURES_REL):]) if isinstance(a, str) and a.startswith(FIXTURES_REL) else a
            for a in args]


def _run_pty(argv, typed: str):
    """대화형 확인을 진짜 터미널(pty)로 돌린다 — CLI 에 비대화형 확인 경로를 두지 않고 `--confirm` 쓰기 경로를 잰다."""
    import pty
    master, slave = pty.openpty()
    try:
        p = subprocess.Popen([sys.executable, str(Path(__file__).resolve()), *argv], stdin=slave,
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    finally:
        os.close(slave)
    try:
        os.write(master, typed.encode())
        out, err = p.communicate(timeout=60)
    except subprocess.TimeoutExpired:
        p.kill()
        out, err = p.communicate()
        err += "\n⛔ pty 응답 대기 초과"
    finally:
        os.close(master)
    return p.returncode, out, err


def _sidecar_reasons(ledger_path: Path, want: dict) -> list:
    """기준선 옆 파일 대조 — 게이트별 결과와, 실행 게이트의 oracle_hash 가 지금 원장의 계약과 같은지. 예약 키 `allow_pass` 는 기록의 목록을 대조한다."""
    try:
        doc = json.loads(baseline_path(ledger_path).read_text(encoding="utf-8"))
        rows = doc["gates"]
        led = load(ledger_path)
    except (OSError, ValueError, KeyError, LedgerError, InfraError) as e:
        return [f"기준선 옆 파일을 읽지 못했다 — {e}"]
    out = []
    for gid, result in want.items():
        if gid == "allow_pass":   # 예약 키 — 기록의 allow_pass 목록(--only 병합: 앞 기록 ∪ 이번 인자)
            if sorted(doc.get("allow_pass") or []) != sorted(result):
                out.append(f"기준선 allow_pass {sorted(doc.get('allow_pass') or [])} (기대 {sorted(result)})")
            continue
        r, g = rows.get(gid) or {}, next((x for x in led.gates if x.id == gid), None)
        if r.get("result") != result:
            out.append(f"기준선 {gid} 결과 {r.get('result')!r} (기대 {result!r})")
        if g is not None and g.is_runnable and r.get("oracle_hash") != oracle_hash(g, resolve_cwd(g, led)):
            out.append(f"기준선 {gid} oracle_hash 가 지금 계약과 다르다")
    return out


def _sh_herestring() -> bool:
    """CHECK 를 돌리는 셸(`shell=True` — /bin/sh)이 here-string 을 파싱하는가. dash 면 그 CHECK 는 구문 오류 UNRUN 이 맞다."""
    return subprocess.run("cat <<< x", shell=True, capture_output=True).returncode == 0


def want_exit(case: dict) -> int:
    """케이스가 기대하는 exit code. 산출물 재파싱 가드가 `want` 정의 전에 필요하다."""
    return case["expect"]["exit"]


def _fill_round_digests(sandbox: Path):
    """self-test — 샌드박스 라운드 원장의 `{DIGEST:<fixture 상대 경로>}` 를 그 파일의 지금 바이트 지문으로 채운다(F-971).
    프롬프트 .md 는 샌드박스 경로 치환으로 바이트가 바뀌므로 지문을 fixture 에 미리 박을 수 없다. 반환: 실패 사유 · 없으면 None."""
    p = sandbox / ROUNDS_LEDGER
    if not p.is_file():
        return None
    try:
        text = p.read_text(encoding="utf-8")
        p.write_text(re.sub(r"\{DIGEST:([^}]+)\}", lambda m: "file:" + hashlib.sha256((sandbox / m.group(1)).read_bytes()).hexdigest(), text),
                     encoding="utf-8")
    except OSError as e:
        return f"라운드 원장 지문을 채우지 못했다 — {e}"
    return None


def _write_cell_prompt(sandbox: Path, spec: dict) -> None:
    """self-test — 측정 지문이 셀 안에서 정해지는 원장의 기록 단계 프롬프트를 쓰고, 그 응답 · 프롬프트 짝의 완료 슬롯을 라운드 원장에 더한다."""
    body = (sandbox / spec["ledger"]).read_text(encoding="utf-8")
    extra = "".join(f"\n[{rel}]\n" + (sandbox / rel).read_text(encoding="utf-8") for rel in spec.get("bodies") or [])
    (sandbox / spec["to"]).write_text(f"[원장 경로] {sandbox / spec['ledger']}\n[원장 내용]\n{body}{extra}\n각 게이트마다 판정 1행.\n", encoding="utf-8")
    p = sandbox / ROUNDS_LEDGER
    data = json.loads(p.read_text(encoding="utf-8"))
    slots = next(iter(data["keys"].values()))["slots"]
    slots.append({**slots[-1], "id": f"cell{len(slots)}", **{k: "file:" + hashlib.sha256((sandbox / spec[n]).read_bytes()).hexdigest()
                                                           for k, n in (("out_digest", "resp"), ("prompt_digest", "to"))}})
    p.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")


def _rounds_call(sandbox: Path, spec: dict):
    """self-test — 정문처럼 gpt_rounds reserve → finish(rc 0)를 실제로 돌려 verify-gates 완료 슬롯을 만든다(F-971). 반환: 실패 사유 · 없으면 None."""
    script = str(Path(__file__).resolve().parent / "gpt_rounds.py")
    env = {k: v for k, v in os.environ.items() if k not in ("FZ_GPT_RECALL", "FZ_GPT_ARTIFACT_VERSION")}
    env.update(FZ_WORK_DIR=str(sandbox), FZ_RUN_STATE=str(sandbox.parent / "runs"), FZ_GPT_ARTIFACT="code", PYTHONDONTWRITEBYTECODE="1")
    call = ["verify-gates", "--cd", str(sandbox), "--out", str(sandbox / spec["out"]), "--prompt-file", str(sandbox / spec["prompt"])]

    def run(*args):
        return subprocess.run([sys.executable, "-B", script, *args], env=env, capture_output=True, text=True, timeout=120,
                              stdin=subprocess.DEVNULL)
    r = run("reserve", "--owner-pid", str(os.getpid()), "--", *call)
    got = dict(line.split("=", 1) for line in r.stdout.splitlines() if "=" in line)
    if r.returncode != 0 or not got.get("ROUND-SLOT"):
        return f"gpt_rounds reserve exit {r.returncode} — {r.stderr.strip()[-160:]}"
    f = run("finish", "--ledger", got.get("ROUND-LEDGER", ""), "--slot", got["ROUND-SLOT"], "--rc", "0")
    return None if f.returncode == 0 else f"gpt_rounds finish exit {f.returncode} — {f.stderr.strip()[-160:]}"


@contextlib.contextmanager
def _count_opens(sandbox: Path, counts: dict):
    """self-test — 본 실행 동안 counts 의 파일(fixture 상대 경로)을 연 횟수를 센다. pathlib 은 io.open 을 부르므로 둘 다 바꿔 끼운다."""
    if not counts:
        yield
        return
    real_io, real_b = io.open, builtins.open
    want = {os.path.realpath(sandbox / rel): rel for rel in counts}

    def counting(file, *a, **kw):
        if isinstance(file, (str, bytes, os.PathLike)):
            rel = want.get(os.path.realpath(file))
            if rel is not None:
                counts[rel] += 1
        return real_io(file, *a, **kw)
    io.open = builtins.open = counting
    try:
        yield
    finally:
        io.open, builtins.open = real_io, real_b


def _write_selftest_transcript(sandbox: Path, spec: dict, label) -> None:
    """self-test 대화록 — `{sandbox}/projects/p/<sid>.jsonl` 에 AskUserQuestion 호출과 답 한 쌍을 덧붙인다(F-1058).

    spec = {"sid", "id", "answer", "options", "at"?} · `{LABEL}` 은 앞 거부 줄의 승인 라벨 · at 은 "now"(기본) 또는 ISO 시각.
    """
    sub = (lambda v: (label or "") if v == "{LABEL}" else v)
    at = spec.get("at", "now")
    if at == "now":
        at = time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.gmtime())
    use = {"type": "assistant", "timestamp": at, "message": {"role": "assistant", "content": [
        {"type": "tool_use", "id": spec["id"], "name": "AskUserQuestion",
         "input": {"questions": [{"question": "재도장할까?", "header": "Phase 4", "multiSelect": False,
                                  "options": [{"label": sub(o), "description": ""} for o in spec["options"]]}]}}]}}
    res = {"type": "user", "timestamp": at, "toolUseResult": {"answers": {"재도장할까?": sub(spec["answer"])}},
           "message": {"role": "user", "content": [{"type": "tool_result", "tool_use_id": spec["id"], "content": "ok"}]}}
    path = sandbox / "projects" / "p" / f"{spec['sid']}.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(use, ensure_ascii=False) + "\n" + json.dumps(res, ensure_ascii=False) + "\n")


SELFTEST_SHARDS = 6


def _merge_shards(ids, outs) -> tuple:
    """묶음 출력 [(종료 코드, 글)] → (통과한 사례, 실패 줄) — 둘 다 `ids` 순서다. 어느 묶음도 답하지 않은 사례는 실패다(빠진 것이 통과로 읽히지 않게)."""
    said, failed = {}, []
    for n, (rc, out) in enumerate(outs, 1):
        got = re.findall(r"^  (ok|FAIL) +([^\s:]+)(?:: (.*))?$", out, re.M)
        said.update({i: (kind, why) for kind, i, why in got})
        if rc != (EXIT_UNMET if any(kind == "FAIL" for kind, _, _ in got) else EXIT_OK):
            failed.append(f"묶음 {n}: 종료 값 {rc} 이 사례 결과와 다르다 — {(out.strip().splitlines() or ['출력 없음'])[-1][:200]}")
    passed = [i for i in ids if said.get(i, ("",))[0] == "ok"]
    return passed, [f"{i}: {said[i][1] if i in said else '어느 묶음도 결과를 내지 않았다'}" for i in ids if i not in passed] + failed


def _sharded_self_test(cases) -> int:
    """사례를 나눠 같은 명령(`--self-test <id,…>`)을 하위 프로세스로 함께 돈다 — 사례가 환경 변수와 표준 출력을 바꾸므로 스레드로 나누지 않는다.
    시간을 재는 사례(`"serial": true`)는 묶음이 끝난 뒤 혼자 돈다."""
    def shard(part):
        p = subprocess.run([sys.executable, "-B", str(Path(__file__).resolve()), "--self-test", ",".join(c["id"] for c in part)],
                           stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env={**os.environ, "FZ_SELFTEST_LIST": "1"})
        return p.returncode, p.stdout.decode("utf-8", "replace")
    free, alone = [c for c in cases if not c.get("serial")], [c for c in cases if c.get("serial")]
    parts = [x for x in (free[i::SELFTEST_SHARDS] for i in range(SELFTEST_SHARDS)) if x]
    with concurrent.futures.ThreadPoolExecutor(SELFTEST_SHARDS) as ex:
        outs = list(ex.map(shard, parts))
    outs += [shard(alone)] if alone else []
    passed, failed = _merge_shards([c["id"] for c in cases], outs)
    lost = _merge_shards(["a", "b", "c"], [(0, "  ok   c\n  ok   a\n"), (2, "Traceback\n")])
    cell = lost == (["a", "c"], ["b: 어느 묶음도 결과를 내지 않았다", "묶음 2: 종료 값 2 이 사례 결과와 다르다 — Traceback"])
    if os.environ.get("FZ_SELFTEST_LIST"):
        for i in passed + (["selftest-shards-complete"] if cell else []):
            print(f"  ok   {i}")
    for line in failed + ([] if cell else [f"selftest-shards-complete: 빠진 사례를 세지 못했다 — {lost}"]):
        print(f"  FAIL {line}")
    print(f"self-test {len(passed)}/{len(cases)} passed")
    return EXIT_OK if cell and not failed else EXIT_UNMET


def self_test(only: str = "") -> int:
    """⛔ 케이스 목록은 manifest.json 이 SSOT — 여기에 하드코딩하지 않는다.

    `only` = 쉼표로 이은 사례 이름 — 그 사례만 이 프로세스에서 돌고 끝 줄에 `부분 <수>/<전체>` 를 단다. 비면 나눠서 전부 돈다.

    fixture 를 임시 디렉토리로 복사해 돌린다. 원장은 실행 중 mutate 되므로
    원본을 그대로 쓰면 self-test 가 자기 입력을 오염시킨다.
    """
    manifest_path = FIXTURES / "manifest.json"
    if not manifest_path.exists():
        print(f"⛔ 매니페스트 없음: {manifest_path}", file=sys.stderr)
        return EXIT_INFRA
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    import lang_packs
    have = {"", *(p.language for p in lang_packs.packs())}
    cases = [c for c in manifest["cases"] if c.get("pack", "") in have]   # `pack` = 그 언어 팩이 내는 경고 — 팩을 뺀 트리에서는 묻지 않는다

    if not only:
        return _sharded_self_test(cases)
    names, total = only.split(","), len(cases)
    unknown = sorted(set(names) - {c["id"] for c in cases})
    if unknown:
        print(f"⛔ 매니페스트에 없는 사례: {', '.join(unknown)}", file=sys.stderr)
        return EXIT_INFRA
    cases = [c for c in cases if c["id"] in names]

    passed, failed = 0, []
    for case in cases:
        with tempfile.TemporaryDirectory(prefix="fz-gate-selftest-") as tmp:
            sandbox = Path(tmp) / "gates"
            shutil.copytree(FIXTURES, sandbox)
            # fixture 원장의 ROOT/CWD 는 절대 경로이므로 sandbox 로 재작성한다.
            #
            # ⛔ `replace(str(FIXTURES), …)` 만으로는 부족하다. fixture 파일에 박힌
            #    경로는 **커밋한 사람의 클론 위치**이고, 플러그인 캐시나 다른 클론에서
            #    돌리면 `FIXTURES` 와 달라 매칭이 0건이 된다. 그러면 ROOT 가 남의
            #    경로를 가리켜 소유 검사에서 전부 exit 3 이 된다
            #    (2026-08-25 실측: 캐시에서 self-test 19/66).
            #
            #    그래서 **경로 모양**으로 재작성한다 — `…/tests/fixtures/gates` 로
            #    끝나는 절대 경로를 sandbox 로 바꾼다. 어느 클론에서 커밋했든 동작한다.
            marker = "/tests/fixtures/gates"
            pat = re.compile(r"(/[^\s:]*" + re.escape(marker) + r")")
            for md in sandbox.rglob("*.md"):
                body = md.read_text(encoding="utf-8")
                body = pat.sub(str(sandbox), body)
                body = body.replace(str(FIXTURES), str(sandbox))
                md.write_text(body, encoding="utf-8")
            fill_reason = _fill_round_digests(sandbox)   # 치환 뒤 — 프롬프트 .md 의 바이트가 바뀐 다음에 지문을 낸다(F-971)

            ledger_path = sandbox / case["ledger"]
            if case.get("symlink_root"):
                # 자기 심볼릭 — TMPDIR 이 /var 같은 심볼릭 아래가 아니어도 '헤더 원문 ≠ 정규 경로' 를 만든다(F-395).
                # ⛔ 못 만들면 그 케이스의 FAIL 이다 — self-test 전체를 exit 2 로 끝내지 않는다.
                link = Path(tmp) / "link"
                try:
                    os.symlink(sandbox, link)
                    ledger_path.write_text(ledger_path.read_text(encoding="utf-8").replace(str(sandbox), str(link)),
                                           encoding="utf-8")
                except OSError as e:
                    failed.append(f"{case['id']}: 심볼릭 루트를 만들지 못했다 — {e}")
                    continue
            # ⛔ `pre`(사전 명령)·`edits`(원장 편집) — 도장·증거는 cwd 에 묶여 fixture 에 미리 박을 수 없다.
            #    확정 뒤 게이트 추가(F-334)·기록된 증거로 판정(--status) 같은 여러 단계 사례를 여기서 만든다.
            pre_reason = fill_reason
            # `remove_files` · `rounds_call` — 라운드 원장 없음 · 정문 reserve/finish 왕복(F-971)
            for rel in (case.get("remove_files") or []) if pre_reason is None else []:
                (sandbox / rel).unlink(missing_ok=True)
            if case.get("rounds_call") and pre_reason is None:
                pre_reason = _rounds_call(sandbox, case["rounds_call"])
            # `env` — 케이스 동안만 두는 환경 변수(`{SANDBOX}` · `{PLUGIN_ROOT}` 치환). 끝나면 아래 finally 가 되돌린다
            #   `{PLUGIN_ROOT}` = 이 판정기의 플러그인 루트 — fixture 가 진짜 스킬 문서의 줄을 읽어 돌릴 때(F-980)
            case_env = {k: v.replace("{SANDBOX}", str(sandbox)).replace("{PLUGIN_ROOT}", str(ROOT)) for k, v in (case.get("env") or {}).items()}
            saved_env = {k: os.environ.get(k) for k in case_env}
            for step in case.get("pre") or []:   # `setenv` 사전 단계가 바꿀 변수도 끝나면 되돌린다
                for k in (step.get("setenv") or {}) if isinstance(step, dict) else []:
                    saved_env.setdefault(k, os.environ.get(k))
            os.environ.update(case_env)
            # ⛔ git 저장소는 사전 단계 **전에** 만든다 — 사전 실행이 그 트리의 지문을 증거에 남긴다(F-1056)
            if case.get("git_repo"):
                # F-637 — 구현 트리를 git 저장소로 만들고 커밋한 뒤 `dirty` 파일을 고친다(사용자 훅이 끼지 않게 hooksPath 를 끈다)
                repo = sandbox / case["git_repo"]
                git = ["git", "-C", str(repo), "-c", "core.hooksPath=/dev/null", "-c", "user.name=t", "-c", "user.email=t@example.invalid"]
                for cmd in (["init", "-q"], ["add", "-A"], ["commit", "-qm", "base"]):
                    subprocess.run(git + cmd, check=True, capture_output=True, stdin=subprocess.DEVNULL, timeout=30)
                for rel in case.get("dirty") or []:
                    with open(repo / rel, "a", encoding="utf-8") as fh:
                        fh.write("# changed\n")
            last_label = None
            for step in (case.get("pre") or []) if pre_reason is None else []:
                # 순서 있는 편집 `{"replace": [old, new], "file"|"ledger"?}` — 실행 · 편집 · 거부 · 답을 차례로 재현한다(F-1058)
                if isinstance(step, dict) and "replace" in step:
                    target = sandbox / (step.get("file") or step.get("ledger")) if (step.get("file") or step.get("ledger")) else ledger_path
                    body = target.read_text(encoding="utf-8")
                    old, new = step["replace"]
                    if body.count(old) != 1:
                        pre_reason = f"사전 편집 대상 {old!r} 이 {body.count(old)}회"
                        break
                    target.write_text(body.replace(old, new), encoding="utf-8")
                    continue
                # `{"sub": [정규식, 바꿀 글], "ledger"?}` — 값이 샌드박스마다 다른 줄(도장)을 지울 때 · 정확히 1회 맞아야 한다
                if isinstance(step, dict) and "sub" in step:
                    target = sandbox / step["ledger"] if step.get("ledger") else ledger_path
                    body, n = re.subn(step["sub"][0], step["sub"][1], target.read_text(encoding="utf-8"), flags=re.M)
                    if n != 1:
                        pre_reason = f"사전 치환 {step['sub'][0]!r} 이 {n}회"
                        break
                    target.write_text(body, encoding="utf-8")
                    continue
                if isinstance(step, dict) and "remove" in step:   # `{"remove": 상대 경로}` — 앞 단계가 만든 파일을 지운다
                    (sandbox / step["remove"]).unlink(missing_ok=True)
                    continue
                if isinstance(step, dict) and "git" in step:      # `{"git": [인자…]}` — 셀 저장소에서 git 명령(스테이징 등 · GR2-04)
                    subprocess.run(["git", "-C", str(sandbox / case["git_repo"]), *step["git"]], check=True, capture_output=True)
                    continue
                if isinstance(step, dict) and "chmod" in step:    # `{"chmod": [상대 경로, "755"]}` — 실행 비트만 바꾼다(F-1056)
                    os.chmod(sandbox / step["chmod"][0], int(step["chmod"][1], 8))
                    continue
                if isinstance(step, dict) and "symlink" in step:  # `{"symlink": [상대 경로, 대상]}` — 그 자리를 링크로 바꾼다(F-1053)
                    (sandbox / step["symlink"][0]).unlink(missing_ok=True)
                    os.symlink(step["symlink"][1], sandbox / step["symlink"][0])
                    continue
                if isinstance(step, dict) and "setenv" in step:   # `{"setenv": {...}}` — 다음 단계 · 본 실행의 환경(F-1056)
                    os.environ.update({k: v.replace("{SANDBOX}", str(sandbox)) for k, v in step["setenv"].items()})
                    continue
                if isinstance(step, dict) and "event" in step:    # `{"event": {칸}}` — 그 게이트의 check 사건 한 줄(지금 도장을 계약 칸으로)
                    lg = load(ledger_path.resolve())   # CLI 와 같은 정규 경로 — 사건의 원장 칸은 그 경로의 해시다
                    g = next(x for x in lg.gates if x.id == step["event"]["gate"])
                    append_events(lg.path, [("check", dict(event_fields(g, "step"), **step["event"]))])
                    continue
                # 대화록 `{"transcript": {...}}` — 사용자가 거부 줄의 라벨을 고른 AskUserQuestion 한 쌍(`{LABEL}` = 앞 거부 줄 라벨)
                if isinstance(step, dict) and "transcript" in step:
                    _write_selftest_transcript(sandbox, step["transcript"], last_label)
                    continue
                # `{"prompt": {"ledger", "to", "resp", "bodies"?}}` — 셀 안에서 만든 원장을 그대로 실은 프롬프트 · 그 짝의 라운드 완료 슬롯(F-1103)
                if isinstance(step, dict) and "prompt" in step:
                    _write_cell_prompt(sandbox, step["prompt"])
                    continue
                # `{"args": [...], "exit": N}` — 비0 이 정상인 사전 단계(허용 밖 PASS 기준선처럼 기록은 남기고 exit 1)
                step_args, step_exit = (step["args"], step["exit"]) if isinstance(step, dict) else (step, EXIT_OK)
                step_ledger = sandbox / step["ledger"] if isinstance(step, dict) and step.get("ledger") else ledger_path
                o_buf, e_buf = io.StringIO(), io.StringIO()
                so, se = sys.stdout, sys.stderr
                sys.stdout, sys.stderr = o_buf, e_buf
                try:
                    pc = _dispatch(sandbox_args(step_args, sandbox) + [str(step_ledger)], quiet=False)
                finally:
                    sys.stdout, sys.stderr = so, se
                hit = re.search(r"승인 라벨: (.+)", o_buf.getvalue())
                last_label = hit.group(1).strip() if hit else last_label
                if pc != step_exit:
                    pre_reason = f"사전 단계 {step_args} exit {pc} (기대 {step_exit}) — {e_buf.getvalue().strip()[-160:]}"
                    break
            for ed in (case.get("edits") or []) if pre_reason is None else []:
                target = sandbox / ed["file"] if ed.get("file") else ledger_path   # `file` — 원장 밖 파일(검증 기록 등)
                body = target.read_text(encoding="utf-8")
                if "replace" in ed:
                    old, new = ed["replace"]
                    if body.count(old) != 1:
                        pre_reason = f"편집 대상 {old!r} 이 {body.count(old)}회"
                        break
                    body = body.replace(old, new)
                if "append" in ed:
                    body = body.rstrip("\n") + "\n\n" + ed["append"].rstrip("\n") + "\n"
                target.write_text(body, encoding="utf-8")
            # `write_files` — 사전 단계 뒤 원장 밖 파일을 쓴다(핀 대상 기대 표의 변경 · 생성)
            for rel, text in (case.get("write_files") or {}).items() if pre_reason is None else []:
                (sandbox / rel).parent.mkdir(parents=True, exist_ok=True)
                (sandbox / rel).write_text(text, encoding="utf-8")
            if case.get("write_files") and pre_reason is None:
                pre_reason = _fill_round_digests(sandbox)   # 케이스가 쓴 라운드 원장의 지문 자리
            # `mtimes` — 그 파일들의 시각(epoch 초) — 체크아웃 시각에 기대지 않고 순서를 정한다(INSTRUMENT_REVIEW · F-779)
            for rel, t in (case.get("mtimes") or {}).items() if pre_reason is None else []:
                os.utime(sandbox / rel, (t, t))
            before = ledger_path.read_text(encoding="utf-8") if ledger_path.exists() else None
            # `expect_unchanged` — 본 실행 전후 바이트가 같아야 할 파일(기록하지 않음 · 쓰기 전 거부 · F-971)
            unchanged = {rel: ((sandbox / rel).read_bytes() if (sandbox / rel).exists() else None)
                         for rel in (case["expect"].get("expect_unchanged") or [])}
            opens = dict.fromkeys(case["expect"].get("expect_opens") or {}, 0)

            if case.get("mode") == "from-plan":
                # 변환 케이스 — 입력은 plan JSON 이고 산출물은 새 원장이다.
                out = sandbox / "fromplan" / "generated.md"
                argv = ["--from-plan", str(ledger_path), "--root", str(sandbox), "--out", str(out)] + \
                    sandbox_args(case.get("args", []), sandbox)
            elif case.get("mode") == "finalize":
                # 확정 경로 — 입력 원장이 그대로 산출물이다(제자리 도장).
                argv = ["--finalize"] + sandbox_args(case.get("args", []), sandbox)
            elif case.get("mode") == "oracle-fields":
                argv = ["--oracle-fields"]
            elif case.get("mode") == "cross-session":
                argv = ["--cross-session"]
            elif case.get("mode") == "discover":
                argv = None          # 디렉토리를 받는다 — 아래 실행부가 분기
            else:
                argv = sandbox_args(case.get("args", ["--reverify"]), sandbox)
            started = time.monotonic()
            captured, captured_err = io.StringIO(), io.StringIO()
            saved_out, saved_err = sys.stdout, sys.stderr
            sys.stdout, sys.stderr = captured, captured_err
            try:
                if argv is None:
                    code = _dispatch(["--discover", str(sandbox / case.get("discover_dir", "discover"))],
                                     quiet=False)
                elif case.get("pty_input") is not None:
                    code, o_s, e_s = _run_pty(argv + [str(ledger_path)], case["pty_input"])
                    captured.write(o_s)
                    captured_err.write(e_s)
                elif case.get("cli"):
                    # 실제 CLI(하위 프로세스) — 인자 파싱 · 분기 · 종료 코드를 사용자가 부르는 꼴 그대로 잰다
                    # `cli_env: "hook"` — Stop 훅처럼 세션 export 없이(PATH · HOME 만) 돈다(AE-20)
                    env = ({"PATH": "/usr/bin:/bin", "HOME": os.environ.get("HOME", "/")} if case.get("cli_env") == "hook"
                           else None)
                    p = subprocess.run([sys.executable, "-B", str(Path(__file__).resolve()), *argv, str(ledger_path)],
                                       stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=120, env=env)
                    code = p.returncode
                    captured.write(p.stdout)
                    captured_err.write(p.stderr)
                else:
                    with _count_opens(sandbox, opens):   # `expect_opens` — 본 실행이 그 파일을 연 횟수(F-971)
                        code = _dispatch(argv + [str(ledger_path)], quiet=False)
            except Exception as e:      # noqa: BLE001 — 케이스 하나의 예외가 나머지 픽스처 측정을 끊지 않게 그 케이스의 FAIL 로 남긴다
                code = None
                pre_reason = (pre_reason + ", " if pre_reason else "") + f"처리 안 된 예외 {type(e).__name__}: {e}"
            finally:
                sys.stdout, sys.stderr = saved_out, saved_err
                for k, v in saved_env.items():
                    if v is None:
                        os.environ.pop(k, None)
                    else:
                        os.environ[k] = v
            elapsed = time.monotonic() - started
            stdout_text = captured.getvalue()
            stderr_text = captured_err.getvalue()

            parse_reason = None
            if case.get("mode") == "from-plan":
                generated = sandbox / "fromplan" / "generated.md"
                mutated = generated.exists()
                # ⛔ 산출물이 자기 계약을 만족하는지 파서가 판정한다 —
                #    단 **성공을 기대하는 케이스에만** 건다. finalize 가 같은 이유로
                #    같은 가드를 갖고 있다. 거부를 기대하는 케이스는 깨진 산출물이
                #    남는 것이 정상인데, 그것을 파싱하면 예외가 self_test 를 통째로
                #    중단시켜 **나머지 픽스처가 측정되지 않는다**. 실측(2026-09-21):
                #    어블레이션이 요약 줄조차 못 찍어 헛돌이와 구별되지 않았다.
                if mutated and want_exit(case) == EXIT_OK:
                    try:
                        load(generated)
                    except (LedgerError, InfraError) as e:
                        parse_reason = f"산출물이 파서를 통과하지 못했다 — {e}"
            else:
                after = ledger_path.read_text(encoding="utf-8") if ledger_path.exists() else None
                mutated = (before != after)

            want = case["expect"]
            reasons = []
            if pre_reason:
                reasons.append(pre_reason)
            if parse_reason:
                reasons.append(parse_reason)
            if code != want["exit"]:
                reasons.append(f"exit {code} (기대 {want['exit']})")
            if mutated != want["mutates"]:
                reasons.append(f"mutates {mutated} (기대 {want['mutates']})")
            # ⛔ 시간 예산 — exit code 만 보면 hang 을 놓친다. 실측으로 확인된 결함:
            #    `(cmd &)` 손자가 파이프를 붙잡아 30초 대기했는데 exit 는 1로 정상이었다.
            budget = want.get("max_seconds")
            if budget is not None and elapsed > budget:
                reasons.append(f"{elapsed:.1f}초 (한도 {budget}초)")
            # ⛔ 산출물 **내용** 축 — exit/mutates 만으로는 "썼는데 잘못 썼다"를 못 본다.
            #    실측 근거: EVIDENCE 라인 미삽입 결함이 exit 1 + mutates True 를 그대로 만족했다.
            for needle in (want.get("expect_stdout") or []):
                if needle not in stdout_text:
                    reasons.append(f"stdout 에 {needle!r} 없음")
            # 오탐 축 — 경고가 **나지 않아야** 하는 입력(가드된 for 루프 · 사유 있는 MANUAL)
            # 셸별 기대 — CHECK 를 돌리는 셸(shell=True)이 here-string 을 파싱하는지로 고른다(dash 머신 · F-958)
            for needle in (want.get("expect_stdout_sh") or {}).get("herestring" if _sh_herestring() else "posix", []):
                if needle not in stdout_text:
                    reasons.append(f"stdout 에 {needle!r} 없음(셸별 기대)")
            for needle in (want.get("expect_stdout_absent") or []):
                if needle in stdout_text:
                    reasons.append(f"stdout 에 {needle!r} 가 있다 (부재 기대)")
            # ⛔ stderr 축 — 거부 **사유**는 stderr 로 나간다. exit 3 을 내는 파서 검사가
            #    여럿이라 exit 만으로는 어느 방어선이 발화했는지 구분되지 않는다.
            #    실측(2026-08-25): 절대경로 검사를 제거해도 뒤의 is_dir 검사가 같은 exit 3 을
            #    내서 fixture 가 통과했다 — 회귀가 관측되지 않았다.
            for needle in (want.get("expect_stderr") or []):
                if needle not in stderr_text:
                    reasons.append(f"stderr 에 {needle!r} 없음")
            for needle, count in (want.get("expect_contains") or {}).items():
                needle = needle.replace("{REAL_SANDBOX}", os.path.realpath(sandbox))
                target = (sandbox / "fromplan" / "generated.md") if case.get("mode") == "from-plan" else ledger_path
                got = target.read_text(encoding="utf-8").count(needle) if target.exists() else 0
                if got != count:
                    reasons.append(f"{needle!r} {got}회 (기대 {count}회)")
            for rel, needles in (want.get("expect_file_contains") or {}).items():   # 원장 밖 산출 내용 축 — 검증 기록 행(F-826 · F-980)
                body = (sandbox / rel).read_text(encoding="utf-8") if (sandbox / rel).is_file() else ""
                for needle, count in needles.items():
                    if body.count(needle) != count:
                        reasons.append(f"{rel} 에 {needle!r} {body.count(needle)}회 (기대 {count}회)")
            for needle, count in (want.get("expect_stdout_count") or {}).items():   # 줄 수 축 — 경고가 ID 마다 한 줄인지(F-980)
                if stdout_text.count(needle) != count:
                    reasons.append(f"stdout 에 {needle!r} {stdout_text.count(needle)}회 (기대 {count}회)")
            if want.get("expect_generated"):
                # 생성 원장 전체 축(F-980) — 샌드박스 경로를 {SANDBOX} 로 바꾼 뒤 기대 파일과 글자 그대로 대조한다.
                #   기대 파일은 .md 가 아니다 — 위 경로 재작성이 기대값까지 바꾸지 않게
                target = (sandbox / "fromplan" / "generated.md") if case.get("mode") == "from-plan" else ledger_path
                got = target.read_text(encoding="utf-8") if target.exists() else None
                if got is not None:
                    got = got.replace(os.path.realpath(sandbox), "{SANDBOX}").replace(str(sandbox), "{SANDBOX}")
                if got != (sandbox / want["expect_generated"]).read_text(encoding="utf-8"):
                    reasons.append(f"생성 원장이 기대 {want['expect_generated']} 와 다르다")
            # ⛔ 부작용 축 — 돌리지 않았다는 주장은 출력이 아니라 sentinel 파일의 부재로 잰다
            for rel in (want.get("expect_absent") or []):
                if (sandbox / rel.replace("{PID}", str(os.getpid()))).exists():
                    reasons.append(f"{rel} 가 생겼다 (부재 기대)")
            for rel in (want.get("expect_files") or []):
                if not (sandbox / rel).exists():
                    reasons.append(f"{rel} 가 없다 (존재 기대)")
            for rel, old in unchanged.items():
                if ((sandbox / rel).read_bytes() if (sandbox / rel).exists() else None) != old:
                    reasons.append(f"{rel} 바이트가 바뀌었다 (그대로 기대)")
            for rel, n in (want.get("expect_opens") or {}).items():
                if opens.get(rel) != n:
                    reasons.append(f"{rel} 를 {opens.get(rel)}번 열었다 (기대 {n}번)")
            if want.get("expect_sidecar") is not None:
                reasons.extend(_sidecar_reasons(ledger_path, want["expect_sidecar"]))
            for needle in (want.get("expect_sidecar_absent") or []):   # 기준선 옆 파일 원문에 없어야 할 낱말(펼친 비밀 등 · F-773)
                side = baseline_path(ledger_path)
                if not side.is_file():
                    reasons.append(f"기준선 옆 파일이 없다 — {needle!r} 부재를 잴 수 없다")
                elif needle in side.read_text(encoding="utf-8"):
                    reasons.append(f"기준선 옆 파일에 {needle!r} 가 있다 (부재 기대)")
            # ⛔ finalize 는 **도장이 자기 게이트 블록 안에** 박혔는지가 판별 축이다.
            #    개수만 세면 밀린 도장도 통과한다 — 삽입 한 줄마다 뒤쪽 스팬이 밀리는
            #    결함은 블록이 그 폭을 흡수하는 동안 exit·건수 어느 축에도 나타나지
            #    않았고, 폭을 넘어선 뒤에야 exit 3 으로 드러났다 (2026-09-02 실측).
            #    재파싱한 확정본에서 각 도장이 **자기 oracle 값**인지 대조한다.
            # ⛔ **성공을 기대하는 케이스에만** 건다 — from-plan 이 산출물 존재로 가드하는
            #    것과 같은 축이다. 무조건 재파싱하면 거부(exit 3)를 기대하는 케이스는
            #    확정본이 없는 것이 정상인데도 사유가 붙어 통과할 수 없다.
            if case.get("mode") == "finalize" and want["exit"] == EXIT_OK:
                try:
                    final_ledger = load(ledger_path)
                except (LedgerError, InfraError) as e:
                    reasons.append(f"확정본 재파싱 실패 — {e}")
                else:
                    for g in final_ledger.gates:
                        got_stamp = g.attrs.get("APPROVED_ORACLE_HASH")
                        if not g.is_runnable:
                            # ⛔ 미관측 방어선 — manifest `_notes.finalize-manual-stamp-unobserved`
                            if got_stamp is not None:
                                reasons.append(f"{g.id}: manual 인데 도장이 박혔다")
                            continue
                        want_stamp = oracle_hash(g, resolve_cwd(g, final_ledger))
                        if got_stamp is None:
                            reasons.append(f"{g.id}: 자기 블록에 도장이 없다")
                        elif got_stamp != want_stamp:
                            reasons.append(
                                f"{g.id}: 도장이 자기 oracle 과 다르다 ({got_stamp} != {want_stamp})")
            if not reasons:
                passed += 1
                # 케이스 이름 출력 — 게이트 CHECK 가 셀 하나하나를 통과 줄로 센다(요약 줄만으로는 어느 셀이 돌았는지 모른다)
                if os.environ.get("FZ_SELFTEST_LIST"):
                    print(f"  ok   {case['id']}")
            else:
                failed.append(f"{case['id']}: " + ", ".join(reasons))

    for line in failed:
        print("  FAIL " + " ⏎ ".join(line.splitlines()))   # 한 사례 = 한 줄 — 나눠 돈 부모가 줄 단위로 읽는다
    print(f"self-test {passed}/{len(cases)} passed · 부분 {len(cases)}/{total}")
    return EXIT_OK if not failed else EXIT_UNMET


# ── --from-plan (plan steps → 원장 생성) ────────────────────────────────
TOOL_NAME = re.compile(r"[A-Za-z0-9._+-]+\Z")


def env_of(verify: dict, gid: str) -> list:
    """VerifySpec 의 `env` 를 정규화한다 — 리스트 또는 쉼표 구분 문자열 · 환경 변수 이름 화이트리스트(tools_of 와 같은 이유)."""
    raw = verify.get("env")
    if raw in (None, "", []):
        return []
    items = raw if isinstance(raw, list) else str(raw).split(",")
    out = []
    for it in items:
        tok = str(it).strip()
        if not tok:
            continue
        if not ENV_NAME.match(tok):
            raise InfraError(f"{gid}: verify.env 항목이 환경 변수 이름이 아니다 — {tok!r}")
        out.append(tok)
    return out


def tools_of(verify: dict, gid: str) -> list:
    """VerifySpec 의 `tools` 를 정규화한다 — 리스트 또는 쉼표 구분 문자열.

    ⛔ **화이트리스트로 판정한다.** plan 은 모델이 쓰므로 개행 블랙리스트로는 부족하다.
       명령 이름에 실제로 쓰이는 문자만 허용하면 `x\n  EXPECT: never` 류가 통째로 막힌다
       (같은 계열의 인젝션이 2026-08-24 에 실측됐다 — 원장이 ABANDON 으로 파싱됐다).
    """
    raw = verify.get("tools")
    if raw in (None, "", []):
        return []
    items = raw if isinstance(raw, list) else str(raw).split(",")
    out = []
    for it in items:
        tok = str(it).strip()
        if not tok:
            continue
        if not TOOL_NAME.match(tok):
            raise InfraError(f"{gid}: verify.tools 항목이 명령 이름이 아니다 — {tok!r}")
        if tok not in out:
            out.append(tok)
    return out


def pin_of(verify: dict, gid: str, envs: list) -> list:
    """VerifySpec 의 `pin`(문자열 배열)을 원장 `PIN:` 항목으로 — 계획에서 만든 원장도 위임 표 · fixture 를 승인에 묶는다(F-622).

    ⛔ 원장에 쓰기 **전에** 거른다 — from_plan 은 쓴 뒤에야 load() 로 파싱한다. 경로 규칙은 Gate.validate 와 같다
       (ROOT 기준 · 절대 · `${ENV 선언 변수}/…` · `..` 금지). 쉼표 · 개행이 든 항목은 거부한다 — 원장 PIN 은 쉼표로 나눠
       읽어 한 항목이 여럿으로 쪼개지고, 개행은 원장 구조를 깬다(tools_of 와 같은 인젝션 축).
    """
    raw = verify.get("pin")
    if raw in (None, []):
        return []
    if not isinstance(raw, list):
        raise InfraError(f"{gid}: verify.pin 은 경로 문자열 배열이다 — 받은 값 {raw!r}")
    out = []
    for it in raw:
        if not isinstance(it, str) or not it.strip() or any(c in it for c in ",\n\r"):
            raise InfraError(f"{gid}: verify.pin 항목은 비지 않은 경로 하나다(쉼표 · 개행 금지) — {it!r}")
        tok = it.strip()
        m = PIN_VAR_RE.match(tok)
        rest = m.group(2) if m else tok
        if (m and m.group(1) not in envs) or "$" in rest or ".." in Path(rest).parts:
            raise InfraError(f"{gid}: verify.pin 경로는 ROOT 기준 · 절대 · '${{verify.env 변수}}/…' 만 — {tok!r}")
        if tok not in out:
            out.append(tok)
    return out


VERIFY_KEYS = frozenset(("kind", "criterion", "command", "expect", "cwd", "tools", "env", "timeout", "side_effects", "pin", "instrument_review", "covers", "counter"))


def render_ledger(steps, root: str, scope: str, title: str, impl_root: str = "", release_procedure: str = "") -> str:
    """plan 의 steps[] 를 원장 Markdown 으로 변환한다.

    ⛔ 산문 절차가 아니라 스크립트인 이유: 변환이 결정론적이고, 산문으로 두면
       형식이 스킬마다 드리프트한다 (`guides/skill-authoring.md` §11).
    ⛔ 문자열 verify(구 계약)는 **manual 로 강등**한다. 자연어에서 명령을 지어내면
       제목과 무관한 oracle 이 생긴다 — 이 도구가 막으려는 실패 그 자체다.
    """
    # ⛔ 새 원장은 승인 전 기준선을 요구한다(F-245 · F-455) — `--finalize` 가 `--baseline-probe` 기록을 대조한다
    lines = [f"# Gates: {title}", f"ROOT: {root}", f"STATE: {INITIAL_STATE}", f"{BASELINE_HEADER}: {BASELINE_REQUIRED}"]
    # ⛔ 코드가 형제 워크트리에 있으면 CHECK 가 그 경로를 알아야 한다(F-347) — 실행 때 FZ_IMPL_ROOT 로 들어간다(impl_env)
    if impl_root:
        lines.insert(2, f"IMPL_ROOT: {impl_root}")
    if scope:
        lines.append(f"Scope: {scope}")
    # F-760 — 판 끝 절차(배출 · 이동 · 버전 올림)가 CHECK 대상을 바꾸면 verify-gates 가 post_procedure 를 판정하게 머리로 남긴다
    if release_procedure:
        lines.append(f"RELEASE_PROCEDURE: {release_procedure}")
    lines.append("")

    demoted = []
    for step in steps:
        if not isinstance(step, dict):
            raise InfraError(f"steps[] 원소가 객체가 아니다 — {type(step).__name__} (F-346)")
        gid = str(step.get("id", "")).strip()
        if not gid:
            raise InfraError("step 에 id 가 없다")
        stitle = str(step.get("title", "")).strip() or gid
        verify = step.get("verify")

        if isinstance(verify, str):
            demoted.append(gid)
            verify = {"kind": "manual", "criterion": verify}
        if not isinstance(verify, dict):
            raise InfraError(f"{gid}: verify 가 VerifySpec 도 문자열도 아니다")

        criterion = str(verify.get("criterion", "")).strip()
        if not criterion:
            raise InfraError(f"{gid}: verify.criterion 이 비었다")

        # ⛔ 개행 인젝션 차단 — plan 은 모델이 쓴다. command 에 `\n  EXPECT: never\nABANDON: G1 …`
        #    을 넣으면 원장이 "포기된 게이트"로 파싱돼 ALL MET 이 된다 (2026-08-24 실측).
        for field in ("criterion", "command", "expect", "cwd"):
            val = verify.get(field)
            if isinstance(val, str) and ("\n" in val or "\r" in val):
                raise InfraError(f"{gid}: verify.{field} 에 개행 금지 — 원장 구조를 깨뜨린다")
        if "\n" in gid or "\r" in gid or "\n" in stitle or "\r" in stitle:
            raise InfraError(f"{gid}: id/title 에 개행 금지")
        kind = verify.get("kind")
        if kind not in ("command", "manual"):
            raise InfraError(f"{gid}: verify.kind 는 command|manual — 받은 값 {kind!r}")
        extra = sorted(set(verify) - VERIFY_KEYS)
        if extra:   # F-579 — 모르는 칸을 조용히 버리지 않는다(원장에 옮겨지지 않는다는 사실을 남긴다)
            print(f"⚠️ {gid}: verify 의 모르는 칸 {extra} — 원장에 옮기지 않는다(VerifySpec 칸: {', '.join(sorted(VERIFY_KEYS))})",
                  file=sys.stderr)

        lines.append(f"- [ ] {gid}: {stitle}")
        if kind == "command":
            command = str(verify.get("command", "")).strip()
            expect = str(verify.get("expect", "")).strip()
            if not command or not expect:
                raise InfraError(f"{gid}: kind=command 인데 command/expect 가 비었다")
            # ⛔ criterion 을 버리지 않는다. VerifySpec 이 요구하는 필드인데
            #    원장에 안 남기면 승인받은 "무엇을 재는가"가 사라지고 CHECK 만 남는다.
            #    그러면 CHECK 를 쉬운 것으로 바꿔도 대조할 원본이 없다 (2026-08-25 실측:
            #    lint 실행 → `echo 위반 0건` 으로 교체해도 PASS 였다).
            lines.append(f"  CRITERION: {criterion}")
            lines.append(f"  CHECK: {command}")
            lines.append(f"  EXPECT: {expect}")
            cwd = str(verify.get("cwd", "")).strip()
            if cwd:
                lines.append(f"  CWD: {cwd}")
            # ⛔ **발급처가 없으면 계약은 죽는다.** CRITERION 이 검사 3곳을 갖고도 한 번도
            #    발화하지 않았던 것과 같은 실패다 — 원장에 넣는 곳이 없으면 `TOOLS:` 는
            #    문서에만 존재한다. VerifySpec 의 `tools` 를 여기서 원장으로 옮긴다.
            decl = tools_of(verify, gid)
            if decl:
                lines.append(f"  TOOLS: {', '.join(decl)}")
            envs = env_of(verify, gid)
            if envs:
                lines.append(f"  ENV: {', '.join(envs)}")
            # F-579 — 플랜이 적은 시간 한도 · 부작용 선언을 버리지 않는다(버리면 TIMEOUT 은 기본 120초가 되고 기준선 프로브는 UNRUN 이다)
            to = verify.get("timeout")
            if to is not None:
                if type(to) is not int or not (1 <= to <= 86400):
                    raise InfraError(f"{gid}: verify.timeout 은 1..86400 정수 초다 — 받은 값 {to!r}")
                lines.append(f"  TIMEOUT: {to}")
            se = verify.get("side_effects")
            if se is not None:
                if not isinstance(se, str) or "\n" in se or "\r" in se or not SIDE_EFFECTS_RE.match(se.strip()):
                    raise InfraError(f"{gid}: verify.side_effects 는 none · tmp · 'writes — <사유>' 중 하나 — 받은 값 {se!r}")
                lines.append(f"  SIDE_EFFECTS: {se.strip()}")
            pins = pin_of(verify, gid, envs)
            if pins:
                lines.append(f"  PIN: {', '.join(pins)}")
            ir = verify.get("instrument_review")   # F-779 — 플랜이 적은 측정 전 검토 선언을 버리지 않는다
            if ir is not None:
                if not isinstance(ir, str) or "\n" in ir or "\r" in ir or not INSTRUMENT_RE.match(ir.strip()):
                    raise InfraError(f"{gid}: verify.instrument_review 는 '<검토 산출 파일> before <첫 측정 산출 glob>' 꼴이다 — 받은 값 {ir!r}")
                lines.append(f"  INSTRUMENT_REVIEW: {ir.strip()}")
        else:
            if verify.get("pin") not in (None, []):
                raise InfraError(f"{gid}: verify.pin 은 kind=command 에서만 — 수동 게이트는 명령을 돌리지 않는다")
            lines.append(f"  MANUAL: {criterion}")
            lines.append(f"  CRITERION_HASH: {sha(criterion)}")
        lines.append("  EVIDENCE: pending")
        lines.append("")

    if demoted:
        print(f"⚠️ 문자열 verify {len(demoted)}건을 manual 로 강등: {', '.join(demoted)}",
              file=sys.stderr)
    return "\n".join(lines)


MANUAL_REASONS = ("자기 승인 금지", "사용자 결정", "기계화 불가", "self-approval", "user decision", "not mechanizable")
SYMBOL_TOKEN = re.compile(r"[A-Za-z_]\w*(?:\.[A-Za-z_]\w*)*(?:\(\))?\Z")
WORKDIR_READ = re.compile(r"(?:\$\{FZ_WORK_DIR\}|\$FZ_WORK_DIR|\{FZ_WORK_DIR\})/([^\s\"'`;|&)]+)")
ABSENCE_GREP = re.compile(r"!\s*grep\b[^;&|]*[\"']?\$\{?(?:R|FZ_IMPL_ROOT)\}?/")
CHAIN_HEAD = re.compile(r"(?:^|[\s;&|(])(?:for|while|until|if|elif|case)\s")
CHAIN_BODY = re.compile(r"\s*(?:do|then|else)\b\s*")
CHAIN_END = re.compile(r"\s*(?:done|fi|esac)\b")
CHAIN_GUARD = re.compile(r"\|\|\s*(?:exit|return|false)\b")
CHAIN_SAFE = re.compile(r"\s*(?:\w+=|set\b|trap\b|export\b|local\b|:\s*$|true\s*$)")


def _segments(cmd: str) -> list:
    """`;` 로 끊은 최상위 조각 — 따옴표 · 괄호 · 중괄호 안의 `;` 와 `;;` 는 끊지 않는다."""
    segs, buf, depth, quote, i = [], [], 0, None, 0
    while i < len(cmd):
        ch = cmd[i]
        if ch == "\\" and quote != "'" and i + 1 < len(cmd):
            buf.append(cmd[i:i + 2])
            i += 2
            continue
        if quote:
            if ch == quote:
                quote = None
        elif ch in "'\"":
            quote = ch
        elif ch in "({":
            depth += 1
        elif ch in ")}":
            depth = max(0, depth - 1)
        elif ch == ";" and depth == 0:
            if cmd[i + 1:i + 2] == ";":
                buf.append(";;")
                i += 2
                continue
            segs.append("".join(buf))
            buf = []
            i += 1
            continue
        buf.append(ch)
        i += 1
    segs.append("".join(buf))
    return segs


def _unguarded(cmd: str) -> list:
    """`;` 로 이은 앞 명령 중 실패해도 뒤가 도는 것(F-295) — 루프 · 조건 머리 · 대입 · `set -e` 아래는 뺀다."""
    if re.search(r"(?:^|[\s;&])set\s+-[a-z]*e", cmd):
        return []
    out = []
    for seg in _segments(cmd)[:-1]:
        s = seg.strip()
        m = CHAIN_BODY.match(s)
        if m:
            s = s[m.end():]
        if not s or CHAIN_HEAD.search(" " + s) or CHAIN_END.match(s) or CHAIN_SAFE.match(s) or CHAIN_GUARD.search(s):
            continue
        out.append(s)
    return out


def _negated_inert(cmd: str) -> list:
    """`set -e` 아래 마지막이 아닌 조각의 부정 명령(`! cmd`) — errexit 는 부정한 파이프라인의 실패를 무시하므로
    단언처럼 보여도 거짓이면 그냥 다음으로 간다(F-731). 마지막 조각은 셸의 종료 코드가 되므로 뺀다."""
    if not re.search(r"(?:^|[\s;&])set\s+-[a-z]*e", cmd):
        return []
    out = []
    for seg in _segments(cmd)[:-1]:
        s = seg.strip()
        m = CHAIN_BODY.match(s)
        if m:
            s = s[m.end():]
        if re.match(r"!\s", s) or re.search(r"(?:&&|\|\|)\s*!\s", s):
            out.append(s)
    return out


def _bare_backtick(cmd: str) -> bool:
    """작은따옴표 밖의 이스케이프 안 된 백틱이 있는가(F-229) — 셸이 명령 치환으로 돌린다."""
    quote, i = None, 0
    while i < len(cmd):
        ch = cmd[i]
        if ch == "\\" and quote != "'":
            i += 2
            continue
        if quote == "'":
            if ch == "'":
                quote = None
        elif ch == "'" and quote is None:
            quote = "'"
        elif ch == '"':
            quote = None if quote == '"' else '"'
        elif ch == "`":
            return True
        i += 1
    return False


# F-848 — grep 의 옵션 해석. 뒤 낱말을 인자로 먹는 옵션(짧은 묶음의 마지막 글자 · '=' 없는 긴 옵션)은 그 인자를 패턴 · 파일로 세지 않는다
GREP_NAMES = {"grep", "egrep", "fgrep"}
GREP_ARG_SHORT = set("ABCDdefm")
GREP_ARG_LONG = {"--regexp", "--file", "--max-count", "--after-context", "--before-context", "--context", "--include",
                 "--exclude", "--exclude-dir", "--exclude-from", "--label", "--binary-files", "--devices", "--directories"}


def _shell_words(cmd: str) -> list:
    """따옴표를 지킨 셸 낱말 — (원문, 첫 글자가 따옴표 · 역슬래시로 감싸였나). 따옴표 밖 `| & ; ( )` · 개행은 낱말을 끊고
    (원문, None) 인 연산자 낱말이 된다. 리다이렉트의 `>&` · `<&` 는 끊지 않는다."""
    words, buf, lead, quote, i = [], [], None, None, 0

    def flush():
        nonlocal buf, lead
        if buf:
            words.append(("".join(buf), bool(lead)))
        buf, lead = [], None

    while i < len(cmd):
        ch = cmd[i]
        if quote:
            buf.append(ch)
            if ch == "\\" and quote == '"' and i + 1 < len(cmd):
                buf.append(cmd[i + 1])
                i += 2
                continue
            if ch == quote:
                quote = None
        elif ch == "\\" and i + 1 < len(cmd):
            lead = True if lead is None else lead
            buf.append(cmd[i:i + 2])
            i += 2
            continue
        elif ch in "'\"":
            lead = True if lead is None else lead
            quote = ch
            buf.append(ch)
        elif ch in " \t":
            flush()
        elif ch in "|;()\n" or (ch == "&" and not (buf and buf[-1] in "<>")):
            flush()
            words.append((ch, None))
        else:
            lead = False if lead is None else lead
            buf.append(ch)
        i += 1
    flush()
    return words


def _grep_dash_args(cmd: str) -> list:
    """F-848 — grep 호출에서 따옴표로 감싼 '-' 시작 인자(`grep -q "--ids"`) — 따옴표는 셸이 벗기므로 grep 은 옵션으로 읽고
    exit 2(사용법 오류)를 낸다. 앞에 `!` 면 늘 통과 · 아니면 늘 실패다. `-e` · `--regexp` · `--` 뒤의 인자는 세지 않는다.
    ⛔ 따옴표 없는 `-…` 는 정말 옵션과 가르지 못해 보지 않는다 · 변수로 든 패턴(`"$P"`)은 정적으로 모른다 — 둘 다 기준선 몫이다."""
    words, hits = _shell_words(cmd), []
    for n, (raw, lead) in enumerate(words):
        if lead is None or os.path.basename(raw) not in GREP_NAMES:
            continue
        skip = False
        for arg, quoted in words[n + 1:]:
            if quoted is None:
                break
            if skip:
                skip = False
                continue
            val = re.sub(r"\\(.)|[\"']", r"\1", arg)
            if not quoted and val == "--":
                break
            if quoted and val.startswith("-") and val != "-":   # 홀로 선 `-` 는 옵션이 아니라 피연산자다
                hits.append(arg)
            elif not quoted and val.startswith("--"):
                skip = val in GREP_ARG_LONG
            elif not quoted and val.startswith("-"):
                k = next((j for j, c in enumerate(val[1:], 1) if c in GREP_ARG_SHORT), None)
                skip = k == len(val) - 1
    return hits


def _norm_file(f) -> str:
    f = re.sub(r"\s*\(.*\)\s*$", "", str(f)).strip()
    f = re.sub(r"^(?:\{(?:FZ_)?WORK_DIR\}|\$\{?(?:FZ_)?WORK_DIR\}?)/", "", f)
    return f.rstrip("/")


def _old_checks(text: str) -> dict:
    """옛 원장의 게이트별 CHECK — 파서를 거치지 않는다(draft · 깨진 원장도 대조 대상이다)."""
    out, cur = {}, None
    for line in text.replace("\r\n", "\n").split("\n"):
        m = GATE_RE.match(line)
        if m:
            cur = m.group(2)
        elif cur and line.startswith("  CHECK: "):
            out[cur] = line[len("  CHECK: "):]
        elif not line.strip():
            cur = None
    return out


# F-1227 — 러너 호출 · 셀 확인 · 러너 플래그 조건 블록 꼴(허용 목록 — 이 꼴로 확인되지 않는 러너 · 블록은 판정하지 않는다 · F-961)
RUNNER_CALL_RE = re.compile(r"(?:run_runners\.py\s+--once|(?<![\w./-])bash)\s+([^\s;|&<>()]+)")
RUNNER_ROOT_PREFIX = re.compile(r"^\$(?:R|FZ_IMPL_ROOT|\{R\}|\{FZ_IMPL_ROOT(?::[?-][^}]*)?\})/")
CELL_CHECK_RES = (re.compile(r"CELL[ \t]+([A-Za-z0-9][A-Za-z0-9_.-]*)[ \t]+PASS"),
                  re.compile(r"PASS[ \t]+\\?\[([A-Za-z0-9][A-Za-z0-9_.-]*)\\?\]"),
                  re.compile(r"PASS[ \t]+([A-Za-z0-9][A-Za-z0-9_.-]*)"))
FLAG_IF_RE = re.compile(r"""\s*\[\[?\s+-n\s+"?\$\{?([A-Za-z_]\w*)(?::?-[^}"\s]*)?\}?"?\s+\]\]?(?=\s*(?:;|then\b|&&|$))""")
SH_KEYWORD_RE = re.compile(r"(?:^|(?<=[\s;&|(]))(if|elif|else|fi)(?=[\s;)]|$)")
SH_HEREDOC_RE = re.compile(r"(?<!<)<<(-?)\s*(['\"]?)([A-Za-z_]\w*)\2")
CASE_OPT_RE = re.compile(r"^\s*(--?[A-Za-z0-9][\w-]*(?:\s*\|\s*--?[A-Za-z0-9][\w-]*)*)\)(.*)$")
# F-1229 — criterion 산문의 단언 낱말 · 핵심 낱말(영문 · 숫자 토큰 · 따옴표 토큰)
ASSERT_WORDS = ("양성", "음성", "쥔", "단언")
SENTENCE_END = re.compile(r"(?<=[.!?。])\s+|\n+|;\s*")
KEY_LATIN = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:/+-]*")
KEY_QUOTED = re.compile(r"'([^'\n]+)'|\"([^\"\n]+)\"|‘([^’\n]+)’|“([^”\n]+)”|`([^`\n]+)`")
# F-1228 — 손으로 쓴 수 쌍 비교(수 캡처 둘 + 비교) · 셀 id 목록 인자(하이픈 id 낱말)
NUM_CAPTURE = re.compile(r"\(\\d\+\)|\(\[0-9\]\+\)")
COMPARE_OP = re.compile(r"==|!=|<=|>=|(?<![\w-])-(?:eq|ne|lt|gt|le|ge)(?![\w-])|\bassert\b")
CELL_ID_WORD = re.compile(r"[A-Za-z][A-Za-z0-9]*(?:-[A-Za-z0-9]+)+\Z")


def _checked_cells(cmd: str) -> list:
    """F-1227 — command 문자열이 확인하는 셀 이름(`CELL id PASS` · `PASS  [id]` · `PASS  id` 꼴) — 나온 순서 · 중복 없음."""
    seen = []
    for rx in CELL_CHECK_RES:
        for c in rx.findall(cmd):
            c = c.rstrip(".-")
            if c and c not in seen:
                seen.append(c)
    return seen


def _runner_file(raw: str, impl_root: str):
    """F-1227 — command 의 러너 인자 → 읽을 파일 경로 | None. `$R/` · `$FZ_IMPL_ROOT/` 머리는 구현 트리 기준이고, 그 밖 변수가 든 경로 ·
    구현 트리를 모르는 상대 경로는 None 이다(읽지 않는다)."""
    p = raw.replace('"', "").replace("'", "")
    if not p or p.startswith("-"):
        return None
    m = RUNNER_ROOT_PREFIX.match(p)
    if m:
        p = p[m.end():]
    if "$" in p or "`" in p:
        return None
    if os.path.isabs(p):
        return p
    return os.path.join(impl_root, p) if impl_root else None


def _sh_code_lines(text: str) -> list:
    """F-1227 — 러너 본문의 셸 줄 — 주석 줄과 heredoc 본문(다른 인터프리터의 `if` · case 꼴)은 뺀다."""
    out, delim = [], None
    for ln in text.splitlines():
        if delim is not None:
            if ln.strip() == delim:
                delim = None
            continue
        if ln.lstrip().startswith("#"):
            continue
        out.append(ln)
        m = SH_HEREDOC_RE.search(ln)
        if m:
            delim = m.group(3)
    return out


def _cell_frames(lines: list, cells: list):
    """F-1227 — 셀 이름이 나오는 자리마다 그 자리를 감싼 플래그 조건 변수(`if [ -n "$VAR" ]` 블록 — else · elif 갈래는 그 조건 밖) →
    {셀: [(VAR, …), …]}. if · fi 짝이 맞지 않으면 None — 읽지 못한 꼴은 판정하지 않는다(F-961)."""
    stack, found = [], {c: [] for c in cells}
    pats = {c: re.compile(r"(?<![A-Za-z0-9_.-])" + re.escape(c) + r"(?![A-Za-z0-9_-])") for c in cells}
    for ln in lines:
        bare = re.sub(r"'[^']*'|\"[^\"]*\"", lambda q: " " * len(q.group(0)), ln)
        events = [(m.start(1), "kw", m.group(1)) for m in SH_KEYWORD_RE.finditer(bare)]
        events += [(m.start(), "cell", c) for c, rx in pats.items() for m in rx.finditer(ln)]
        for pos, kind, val in sorted(events, key=lambda e: e[0]):
            if kind == "cell":
                found[val].append(tuple(v for v in stack if v))
            elif val == "if":
                m = FLAG_IF_RE.match(ln, pos + 2)
                stack.append(m.group(1) if m else None)
            elif not stack:
                return None
            elif val == "elif":
                m = FLAG_IF_RE.match(ln, pos + 4)
                stack[-1] = m.group(1) if m else None
            elif val == "else":
                stack[-1] = None
            else:
                stack.pop()
    return None if stack else found


def _flag_options(lines: list) -> dict:
    """F-1227 — 러너 case 줄 `--opt) … VAR=값` → {VAR: {옵션…}} — 같은 줄 본문(`;;` 앞)에서 빈 값이 아닌 값을 넣는 변수만 본다."""
    out = {}
    for ln in lines:
        m = CASE_OPT_RE.match(ln)
        if not m:
            continue
        for var in re.findall(r"(?<![\w$])([A-Za-z_]\w*)=(?![\"']{2}|\s|;|$)", m.group(2).split(";;")[0]):
            out.setdefault(var, set()).update(o.strip() for o in m.group(1).split("|"))
    return out


def _flag_cell_warns(gid, cmd: str, impl_root: str, texts: dict) -> list:
    """F-1227 — command 가 확인하는 셀이 그 command 가 부르는 러너의 플래그 조건 블록 안에서만 나오는데 그 플래그를 켜는 러너 인자가
    command 에 없다. 러너를 못 읽거나 · 셀이 러너에 글자로 없거나 · 블록 밖에도 나오거나 · 변수를 켜는 case 줄이 없으면 판정하지 않는다."""
    cells = _checked_cells(cmd)
    if not cells:
        return []
    warns = []
    for raw in RUNNER_CALL_RE.findall(cmd):
        path = _runner_file(raw, impl_root)
        if path is None:
            continue
        if path not in texts:
            try:
                texts[path] = _sh_code_lines(Path(path).read_text(encoding="utf-8"))
            except (OSError, UnicodeDecodeError):
                texts[path] = None
        lines = texts[path]
        frames = _cell_frames(lines, cells) if lines is not None else None
        if frames is None:
            continue
        opts = _flag_options(lines)
        for cell in cells:
            occ = frames[cell]
            if not occ or any(not f for f in occ) or any(v not in opts for f in occ for v in f):
                continue
            on = {v: any(re.search(r"(?<![\w-])" + re.escape(o) + r"(?![\w-])", cmd) for o in opts[v]) for f in occ for v in f}
            if any(all(on[v] for v in f) for f in occ):
                continue
            off = sorted(v for v in on if not on[v])
            need = sorted({o for v in off for o in opts[v]})
            blocks = " · ".join(f'if [ -n "${v}" ]' for v in off)
            warns.append(f"⚠️  {gid}: command 가 확인하는 셀 {cell} 이 러너 {raw.replace(chr(34), '')} 의 플래그 조건 블록({blocks}) 안에서만 "
                         f"나온다 — 켜는 인자 {' · '.join(need)} 가 command 에 없어 그 셀이 돌지 않는다(F-1227)")
    return warns


def _prose_unbacked(crit: str, cmd: str) -> list:
    """F-1229 — criterion 문장 중 백틱 밖에 단언 낱말(양성 · 음성 · 쥔 · 단언)이 든 문장인데 그 문장의 핵심 낱말(영문 · 숫자 토큰 ·
    따옴표 · 백틱 토큰)이 command 에 하나도 없는 문장. 두 글자 미만 토큰은 세지 않는다 — `0` · `1` 은 아무 command 에나 든다."""
    out = []
    for sent in SENTENCE_END.split(crit):
        prose = re.sub(r"`[^`]*`", " ", sent)
        if not any(w in prose for w in ASSERT_WORDS):
            continue
        keys = [t.rstrip(".:/+-") for t in KEY_LATIN.findall(prose)]
        keys += [next(g for g in m.groups() if g) for m in KEY_QUOTED.finditer(sent)]
        if not any(k.strip() in cmd for k in keys if len(k.strip()) >= 2):
            out.append(sent.strip())
    return out


def _count_only(cmd: str) -> list:
    """F-1228 — command 가 읽는 WORK_DIR md 경로 — 수 캡처 둘 이상 + 비교로 손으로 쓴 수 쌍만 재고 셀 id 목록 인자(하이픈 id 낱말 ·
    셀 확인 꼴)가 없을 때만. 아니면 []."""
    mds = [p for p in WORKDIR_READ.findall(cmd) if p.endswith(".md")]
    if not mds or len(NUM_CAPTURE.findall(cmd)) < 2 or not COMPARE_OP.search(cmd):
        return []
    words = [re.sub(r"[\"']", "", raw) for raw, lead in _shell_words(cmd) if lead is not None]
    if any(CELL_ID_WORD.match(w) for w in words) or _checked_cells(cmd):
        return []
    return mds


# 파이프로 이으면 `!` 가 뒤집는 것은 뒤 명령의 종료값이라 세지 않는다 — 따옴표 안 `|` 와 `2>&1` 은 명령의 일부다
NEG_GREP_RE = re.compile(r"""(?:^|&&|\|\||[;({]|\bthen\b|\bdo\b|\b(?P<cond>if|elif)\b)\s*!\s+(?P<cmd>(?:\w+=\S*\s+)*(?:git\s+(?:-C\s+\S+\s+)?grep|(?:/[\w./-]*/)?(?:[efz]?grep|rg))\b"""
                         r"""(?:'[^']*'|"(?:\\.|[^"\\])*"|\\.|[<>]&|&>|[^|;&'"\\])*)(?=$|;|&&|\|\||&\s|["']\s*(?:$|[;&]))""")
FAILS_RE = re.compile(r"\bexit\s+(?:[1-9]|\$)|\breturn\s+[1-9]|\bfalse\b")


def _neg_greps(cmd: str) -> list:
    """F-1117 — 검색 오류(exit 2)도 성공이 되는 `! grep …` 들. `if ! grep …; then <실패>` 는 오류도 실패로 가므로 세지 않는다."""
    return [m.group("cmd").strip() for m in NEG_GREP_RE.finditer(cmd)
            if not (m.group("cond") and FAILS_RE.search(re.split(r"\b(?:else|elif|fi)\b", cmd[m.end():])[0]))]


SRC_GREP_RE = re.compile(r"""\bgrep\s+((?:-[\w-]+(?:=\S+)?\s+)*)(?:-e\s+)?('[^']+'|"[^"]+")\s+((?:"[^"]*"|'[^']*'|[^\s;&|)])+)""")
SRC_EXT_RE = re.compile(r"\.(?:swift|kt|java|m|mm|h|c|cc|cpp|ts|tsx|js|jsx|go|rs|rb)[\"']?$")
CODE_LIT_RE = re.compile(r"[A-Za-z_]\w*\s*(?:[=(:]|\.\w)|[a-z][A-Z]|\b(?:func|class|struct|enum|deinit|init|let|var|private|import|return|override|isolated)\b")
SELF_CHECK_RE = re.compile(r"self[-_]?test|positive|양성", re.I)
GLOB_ALL_RE = re.compile(r"\ball\((?:[^()]|\([^()]*\))*\bin\s+(?:sorted\()?([\w.]+)")
RUNS_FILE_RE = re.compile(r"\.(?:py|sh)$")


INTERPRETER_RE = re.compile(r"^(?:\S*/)?(?:python[\d.]*|bash|zsh|sh|source|\.)$")
ROOT_VAR_RE = re.compile(r"^\$(?:(FZ_WORK_DIR|FZ_IMPL_ROOT)|\{(FZ_WORK_DIR|FZ_IMPL_ROOT)(?::\?[^}]*)?\})(?=/|$)")


def _repo_top(path: str) -> str:
    """path 를 담은 git 저장소의 뿌리 | ''."""
    return next((str(d) for d in (Path(path), *Path(path).parents) if path and (d / ".git").exists()), "")


def _outside_files(cmd: str, root: str, impl_root: str, cwd: str = "", pins=()) -> list:
    """CHECK 가 부르는 스크립트와 PIN 파일 가운데 저장소 밖의 것 — [(적힌 경로, 본문 | None)]. None = 있어야 할 자리에서 못 읽었다.
    저장소 = 구현 트리(없으면 root 를 담은 git 저장소). 상대 경로는 CHECK 가 도는 폴더(cwd · 앞선 `cd`) · PIN 은 root 에서 푼다. 그 밖 변수가 든 경로는 모른다."""
    roots = {"FZ_WORK_DIR": root, "FZ_IMPL_ROOT": impl_root}

    def solve(p, base):
        m = ROOT_VAR_RE.match(p)
        p = (roots[m.group(1) or m.group(2)] or "$") + p[m.end():] if m else p
        return None if "$" in p or re.search(r"[*?\[\]=<>`]", p) else p if os.path.isabs(p) else base and os.path.join(base, p)

    here, before, named = cwd or root, "", []
    for raw, lead in _shell_words(cmd):
        word = "" if lead is None else re.sub(r"[\"']", "", raw)
        if before == "cd":
            here = solve(word, here)
        elif RUNS_FILE_RE.search(word) and not word.startswith("-"):
            named.append((word, solve(word, here), bool(INTERPRETER_RE.match(before)) or before == ""))
        if not (word.startswith("-") and INTERPRETER_RE.match(before)):   # `python3 -B x.py` — 옵션은 건너뛴다
            before = word
    named += [(p, solve(p, root), True) for p in pins]
    out, seen, inside = [], set(), os.path.realpath(impl_root or _repo_top(root) or os.devnull) + os.sep
    for shown, path, needed in named:
        real = path and os.path.realpath(path)
        if not real or real in seen or real.startswith(inside):
            continue
        seen.add(real)
        try:
            out.append((shown, Path(real).read_text(encoding="utf-8", errors="replace")))
        except OSError:
            if needed:   # 부르는 자리(인터프리터 뒤 · 명령 자리)나 PIN 이 아닌 낱말은 파일 이름이 아닐 수 있다
                out.append((shown, None))
    return out


_WORD = r"""("[^"]*"|'[^']*'|[^\s;|&)]+)"""
IMPL_ALIAS_RE = re.compile(r"""\b(\w+)=(["']?)\$(?:FZ_IMPL_ROOT\b|\{FZ_IMPL_ROOT\})\2(?=[\s;&]|$)""", re.M)
FILE_TEST_RE = re.compile(r"(?:\btest|(?<!\S)\[\[?)\s+(?:!\s+)?-[defs]\s+" + _WORD)
TABLE_HEAD_RE = re.compile(r"""\bgrep\b(?:\s+-\S+)*\s+(["'])(\^?\\?\|(?:(?!\1).)*\|(?:(?!\1).)*)\1\s+""" + _WORD)
SAME_BYTES_RE = re.compile(r"\b(?:cmp(?:\s+-\S+)*|diff\s+(?:-\S+\s+)*-\w*q\w*(?:\s+-\S+)*)\s+" + _WORD + r"\s+" + _WORD)


def _structure_pinned(text: str) -> list:
    """구현 트리의 꼴을 합격 조건으로 박은 자리(F-1192) — 파일이 있는지 · 표 머리가 무엇인지 · 두 파일이 같은지. 작업 폴더와 임시 폴더를 보는 것은 산출물을 재는 것이라 뺀다.
    ponytail: 파이썬은 `filecmp.cmp` 만 본다 — `os.path.exists` 는 준비 확인과 가를 수 없다"""
    names = {"FZ_IMPL_ROOT", *(m[1] for m in IMPL_ALIAS_RE.finditer(text))}
    root = r"""["']?\$(?:\{)?(?:%s)\b\}?""" % "|".join(sorted(names))
    inside = bool(re.search(r"\bcd\s+" + root + r"""["']?(?=[\s;&)]|$)""", text, re.M))

    def impl(word):
        return bool(re.match(root, word)) or inside and not word.strip("\"'").startswith(("/", "$", "~", "-"))
    out = [f"파일이 있는지 {m[0]}" for m in FILE_TEST_RE.finditer(text) if impl(m[1])]
    out += [f"표 머리 {m[0]}" for m in TABLE_HEAD_RE.finditer(text) if impl(m[3])]
    out += [f"두 파일이 같은지 {m[0]}" for m in SAME_BYTES_RE.finditer(text) if impl(m[1]) and impl(m[2])]
    return out + (["두 파일이 같은지 filecmp.cmp"] if "filecmp.cmp(" in text and "FZ_IMPL_ROOT" in text else [])


def _empty_all(text: str) -> str:
    """F-1329 — 글롭 결과를 그대로 `all(…)` 에 넣고 개수를 보지 않는 이름 | ''. 빈 글롭이면 all([]) 이 참이다."""
    for m in GLOB_ALL_RE.finditer(text):
        name = m.group(1)
        if "glob" in m.group(0):
            return m.group(0)[:48]
        if re.search(rf"^\s*{re.escape(name)}\s*=.*\b(?:glob|rglob|iglob)\(", text, re.M) and not re.search(
                rf"len\({re.escape(name)}\)|(?:if|assert)\s+(?:not\s+)?{re.escape(name)}\b", text):
            return name
    return ""


def check_lints(gid, cmd: str, tools: list) -> list:
    """CHECK 한 줄과 그것이 부르는 저장소 밖 스크립트(`tools` = `_outside_files` 의 답 · 이미 알린 것은 부르는 쪽이 뺀다)만 보고 내는 경고 — 원장 생성과 확정이 함께 부른다. 막지 않는다."""
    warns = []
    for neg in _neg_greps(cmd):
        warns.append(f"⚠️  {gid}: `! {neg[:48]}` — 검색 오류(경로 오타 · 저장소 아님 · exit 2)도 성공이 된다. "
                     "`{ cmd; test $? -eq 1; }` 꼴로 쓴다(F-1117)")
    lits = sorted({q[1:-1] for _o, q, f in SRC_GREP_RE.findall(cmd) if SRC_EXT_RE.search(f) and CODE_LIT_RE.search(q[1:-1])})
    if lits:
        warns.append(f"⚠️  {gid}: 소스 파일에서 구현 문자열을 찾는다({first_n(['`' + x[:32] + '`' for x in lits], 3, ' · ')}) — 구현 꼴만 바뀌어도 깨지고 동작 회귀는 못 잡는다. "
                     "같은 계약을 동작 시험이나 변이로 잰다(F-1192)")
    import lang_packs   # 원장을 만들 때만 쓴다 — 정지 훅이 이 파일을 불러올 때는 팩을 읽지 않는다
    warns += [f"⚠️  {gid}: {note}" for notes in lang_packs.hook("command_notes") for note in notes(cmd)]
    for shown, text in tools:
        if text is None:
            warns.append(f"⚠️  {gid}: 저장소 밖 판정 스크립트 {shown} 의 본문을 못 읽었다 — 양성 대조가 있는지 보지 못했다. 경로를 확인하고, 아직 안 만든 것이면 만든 뒤 다시 본다(F-1186)")
        elif not SELF_CHECK_RE.search(text):
            warns.append(f"⚠️  {gid}: 저장소 밖 판정 스크립트 {os.path.basename(shown)} 에 양성 대조가 없다 — 기준선 FAIL 이 '아직 구현 전' 인지 판정기 결함인지 못 가른다. "
                         "통과해야 할 입력으로 PASS 를 한 번 보이는 --self-test 를 넣는다(F-1186)")
    for where, text in [("CHECK", cmd)] + [(os.path.basename(p), t) for p, t in tools if t is not None]:
        pinned = _structure_pinned(text)
        if pinned:
            warns.append(f"⚠️  {gid}: {where} 가 구조를 합격 조건으로 박았다({first_n(['`' + x[:60] + '`' for x in pinned], 3, ' · ')}) — 기능이 그대로여도 구조만 바뀌면 떨어진다. "
                         "같은 계약을 동작으로 잰다(F-1192)")
        hit = _empty_all(text)
        if hit:
            warns.append(f"⚠️  {gid}: {where} 가 글롭 결과를 개수 확인 없이 all() 로 판정한다(`{hit}`) — 0 개면 참이다. 모은 개수를 찍고 0 이면 실패시킨다(F-1329)")
    return warns


ITEM_SPLIT_RE = re.compile(r"\s+·\s+|;\s*|,\s+|(?<=고)\s+")


RUN_NAME_RE = re.compile(r"[\w.-]*(?:test|build)")
RUN_ARG_RE = re.compile(r":?(?:[\w.-]+:)*(?:(?:py|unit|vs)?tests?|build)(?:[A-Z:_-]\w*)*")   # `test` · `:app:testDebug` · `test:unit` · `-m pytest`
NOT_RUNNERS = {"test", "[", "[[", "grep", "rg", "echo", "printf", "cat", "ls", "find", "cd", "head", "tail", "sed", "awk", "wc", "diff", "cmp", "git",
               "rm", "mkdir", "cp", "mv", "ln", "touch"}


def _runs_build_or_test(cmd: str) -> bool:
    """빌드나 시험을 돌리는 명령인가 — 도구 이름이나 인자가 test · build 다. 조건식 `test -f x` 와 글을 찾고 찍는 명령은 세지 않는다.
    명령 자리와 인자는 공용 토크나이저가 정한다 — 따옴표 안의 글은 한 인자고, `bash -c` 의 본문은 다시 읽는다. 못 읽는 꼴(`case` 등)이 있으면 그 앞까지만 본다."""
    toks = shell_tokens.lex(cmd)
    while shell_tokens.is_unknown(toks):
        cmd = cmd[:toks.pos].rpartition(" ")[0]
        toks = shell_tokens.lex(cmd)
    named = [(os.path.basename(c.name.text), [a.text for a in c.args]) for c in shell_tokens.commands(toks) if c.name is not None]
    inline = [a for n, args in named if n in ("bash", "sh", "zsh") and any(re.fullmatch(r"-\w*c", x) for x in args) for a in args if " " in a]
    return any(n not in NOT_RUNNERS and (RUN_NAME_RE.fullmatch(n) or any(map(RUN_ARG_RE.fullmatch, args))) for n, args in named) or any(map(_runs_build_or_test, inline))


def _uncovered(crit: str, cmd: str, covers, tools: list) -> str:
    """F-1197 — criterion 의 재는 항목마다 판정 단언이 짝지어졌는가 — 문제 한 줄 | ''. `covers` = {항목: 단언 글자} · 단언 글자는 command 나 그것이 부르는 스크립트에 있어야 한다."""
    if covers is not None:
        if not isinstance(covers, dict) or not covers:
            return "verify.covers 는 {항목: 단언 글자} 객체다"
        hay, blind = "\n".join([cmd] + [t for _p, t in tools if t is not None]), any(t is None for _p, t in tools)   # 못 읽은 스크립트가 있으면 없다고 말하지 않는다
        gone = [k for k, v in covers.items() if not str(v).strip() or (str(v) not in hay and not blind)]
        lost = [k for k in covers if str(k) not in crit]
        return " · ".join(([f"단언이 command · 스크립트에 없다: {first_n(gone, 4)}"] if gone else []) + ([f"criterion 에 없는 항목: {first_n(lost, 4)}"] if lost else []))
    items = [x for x in ITEM_SPLIT_RE.split(crit) if len(x.strip()) >= 2]
    if len(items) < 3 or not (any(t is not None for _p, t in tools) or _runs_build_or_test(cmd)):
        return ""
    return f"기준 항목이 {len(items)}개인데 어느 단언이 재는지 짝이 없다 — verify.covers 에 {{항목: 단언 글자}} 를 적는다"


INVENTORY_DIRS = re.compile(r"^(?:(?:scripts|modules|agents|workflows|guides)/[^/]+|skills/[^/]+/SKILL\.md)$")
INVENTORY_DOCS = ("CLAUDE.md", "docs/architecture.md")


def _inventory_gap(steps, impl_root: str) -> list:
    """F-1199 — 새 파일(트리에 없는 scripts/ · modules/ 등)을 만드는데 개수를 적은 인벤토리 문서가 쓰기 범위에 없으면 그 새 파일들."""
    if not impl_root or not os.path.isfile(os.path.join(impl_root, "scripts/lint_contracts.py")):
        return []
    files = {_norm_file(f) for s in steps if isinstance(s, dict) for f in s.get("files") or []}
    new = sorted(f for f in files if f and INVENTORY_DIRS.match(f) and not os.path.exists(os.path.join(impl_root, f)))
    return new if new and not set(INVENTORY_DOCS) <= files else []


def _counter_gap(counter, cmd: str) -> str:
    """F-980 — 제목을 어기는 구현을 먼저 생각한 기록(verify.counter)에서 모자란 것. 없으면 빈 글. 글 한 줄로 적은 것은 broken 으로 읽는다."""
    if counter is None:
        return "칸이 없다"
    both = counter if isinstance(counter, dict) else {"broken": counter}
    words = lambda t: set(re.findall(r"[\w./-]+", t))   # noqa: E731
    named = {n for w in words(cmd) for n in (w, w.rsplit("/", 1)[-1])}
    fails = both["fails"] if isinstance(both.get("fails"), list) else []
    lost = [str(f) for f in fails if str(f) not in named]
    return " · ".join(filter(None, [
        "" if words(str(both.get("broken") or "")) - named else "broken 이 비었거나 command 에 나오는 이름뿐이다",
        "" if fails else "fails 가 비었다",
        f"fails 의 {first_n(lost, 3, ' · ')} 이 command 에 없다" if lost else ""]))


def plan_lints(steps, rtm, old_checks: dict, release_procedure: str = "", impl_root: str = "", root: str = "") -> list:
    """원장 생성 때의 경고 — 차단하지 않는다. 사람이 읽는 제목 · 기준과 기계가 도는 command 의 어긋남을 드러낸다.

    ⛔ 경고만 하는 이유: 토큰이 command 밖에서 재지는 정당한 경우(fixture 안 단언)를 가를 수 없다.
    impl_root — command 가 부르는 러너를 읽는 뿌리(F-1227 · `--impl-root` · 없으면 환경 FZ_IMPL_ROOT). 비면 상대 경로 러너는 읽지 않는다.
    """
    warns, runner_texts, told = [], {}, set()
    ids = [str(s.get("id", "")) for s in steps]
    for i, s in enumerate(steps):
        gid, v = s.get("id"), s.get("verify")
        if isinstance(v, str):
            v = {"kind": "manual", "criterion": v}
        if not isinstance(v, dict):
            continue
        title, crit = str(s.get("title", "")), str(v.get("criterion", ""))
        if v.get("kind") == "manual":
            # F-417 — 사유 없는 MANUAL 은 기계화할 수 있는 점검까지 사람에게 넘긴다
            if not any(r in crit for r in MANUAL_REASONS):
                warns.append(f"⚠️  {gid}: MANUAL 사유가 없다 — criterion 에 {' · '.join(MANUAL_REASONS[:3])} 중 하나를 적는다"
                             "(기계화할 수 있으면 command 로 · F-417)")
            continue
        # F-970 — 실행 게이트의 부작용 선언이 없으면 기준선 프로브가 그 게이트를 UNRUN 으로 둔다
        if v.get("side_effects") is None:
            warns.append(f"⚠️  {gid}: verify.side_effects 선언이 없다 — 기준선 프로브가 이 게이트를 재지 않는다(UNRUN) · "
                         "none · tmp · 'writes — <사유>' 중 하나를 적는다(F-970)")
        if v.get("kind") != "command":
            continue
        cmd, expect = str(v.get("command", "")), str(v.get("expect", ""))
        gap = _counter_gap(v.get("counter"), cmd)
        if gap:
            warns.append(f"⚠️  {gid}: verify.counter: {gap} — 제목을 어기는 구현(broken)과 그때 떨어질 단언(fails)을 보내기 전에 적는다(F-980)")
        # F-245 · F-294 — 제목이 약속한 백틱 토큰이 command 에 없다
        missing = [t for t in re.findall(r"`([^`]+)`", title) if t not in cmd]
        if missing:
            warns.append(f"⚠️  {gid}: 제목 토큰 {' · '.join('`' + t + '`' for t in missing)} 이 command 에 없다 — "
                         "제목 · criterion 에만 있으면 기계가 재지 않는다(F-245 · F-294)")
        # F-294 · F-245 — criterion 이 지목한 토큰 · 심볼이 command 에 없다
        for t in re.findall(r"`([^`]+)`", crit):
            base = t[:-2] if t.endswith("()") else t
            if base in cmd:
                continue
            if SYMBOL_TOKEN.match(t) and re.search(r"[_.(]|[a-z][A-Z]", t):
                warns.append(f"⚠️  {gid}: 지목 심볼 `{t}` 를 command 가 부르지 않는다 — 그 심볼에 결함을 넣어도 통과한다(F-245)")
            else:
                warns.append(f"⚠️  {gid}: 기준 토큰 `{t}` 이 command 에 없다 — criterion 에만 있으면 기계가 재지 않는다(F-294)")
        # F-294 역방향 — 개정이 CHECK 에서 뺀 토큰이 제목 · 기준에 남았다
        old = old_checks.get(str(gid), "")
        if old:
            stale = sorted({t for t in re.findall(r"`([^`]+)`", title + " " + crit) if t in old and t not in cmd})
            if stale:
                warns.append(f"⚠️  {gid}: 역방향 — 옛 CHECK 가 재던 {' · '.join('`' + t + '`' for t in stale)} 을 "
                             "새 command 가 재지 않는데 제목 · 기준에 남았다(F-294)")
        # F-1229 — criterion 산문의 단언 문장이 command 에 대응 조각 없이 남았다
        for sent in _prose_unbacked(crit, cmd):
            warns.append(f"⚠️  {gid}: criterion 단언 문장 「{sent[:80]}」 의 핵심 낱말(영문 · 숫자 · 따옴표 토큰)이 command 에 하나도 없다 — "
                         "산문 단언은 기계가 재지 않는다(F-1229)")
        # F-1227 — 확인하는 셀이 러너의 플래그 조건 블록 안에서만 돈다
        warns.extend(_flag_cell_warns(gid, cmd, impl_root, runner_texts))
        # F-1228 — WORK_DIR md 의 손으로 쓴 수 쌍만 비교한다
        mds = _count_only(cmd)
        if mds:
            warns.append(f"⚠️  {gid}: command 가 {' · '.join('$FZ_WORK_DIR/' + m for m in mds)} 의 손으로 쓴 수 쌍만 비교한다(수 캡처 둘 + 비교) — "
                         "셀 id 목록 인자가 없어 수가 맞아도 같은 셀인지 재지 않는다(F-1228)")
        # F-295 — 성공 토큰 echo 가 여럿이면 앞 체인이 실패해도 뒤 echo 가 EXPECT 를 낸다
        if expect:
            n = len(re.findall(r"\becho\s+[\"']?" + re.escape(expect), cmd))
            if n >= 2:
                warns.append(f"⚠️  {gid}: 성공 토큰 echo 가 {n}개 — 앞 체인이 실패해도 뒤 echo 가 EXPECT 를 낸다(F-295)")
        if _bare_backtick(cmd):
            warns.append(f"⚠️  {gid}: command 에 이스케이프 안 된 백틱 — 셸이 명령 치환으로 돌려 다른 것을 잰다"
                         "(정규식이면 \\` 또는 작은따옴표 · F-229)")
        for arg in _grep_dash_args(cmd):
            warns.append(f"⚠️  {gid}: grep 인자 {arg[:48]} 가 '-' 로 시작한다 — 따옴표를 벗긴 뒤 옵션으로 읽혀 exit 2 다"
                         f"(앞에 ! 면 늘 통과 · 아니면 늘 실패). -e {arg[:48]} 또는 -- {arg[:48]} 로 쓴다(F-848)")
        tools = _outside_files(cmd, root, impl_root, str(v.get("cwd") or ""))
        warns.extend(check_lints(gid, cmd, [t for t in tools if t[0] not in told]))   # 여러 게이트가 같은 판정기를 불러도 한 번만 알린다
        told |= {p for p, _t in tools}
        gap = _uncovered(crit, cmd, v.get("covers"), tools)
        if gap:
            warns.append(f"⚠️  {gid}: {gap}(F-1197)")
        for seg in _negated_inert(cmd):
            warns.append(f"⚠️  {gid}: set -e 아래 `{seg[:48]}` 는 실패해도 멈추지 않는다 — errexit 는 부정 명령을 보지 않는다"
                         "(`! cmd || exit 1` 또는 `if cmd; then exit 1; fi` · F-731)")
        for seg in _unguarded(cmd):
            warns.append(f"⚠️  {gid}: ; 로 이은 앞 명령 `{seg[:48]}` 에 || exit 가 없다 — 실패해도 다음 명령이 돈다(F-295)")
        # F-296 — 읽는 WORK_DIR 산출물을 만드는 Step 이 앞에 없다
        made = [_norm_file(f) for p in steps[:i + 1] for f in (p.get("files") or []) if isinstance(p, dict)]
        for raw in WORKDIR_READ.findall(cmd):
            path = re.split(r"[*?\[]", raw)[0].rstrip("/")
            if path and not any(n and (path == n or path.startswith(n + "/") or n.startswith(path + "/")) for n in made):
                warns.append(f"⚠️  {gid}: command 가 읽는 $FZ_WORK_DIR/{path} 를 만드는 Step 이 없다 — "
                             "앞선 Step 의 files 에 없다(F-296)")
        # F-341 — [기본 off] Step 의 CHECK 가 작업 트리 부재를 단언한다
        if "기본 off" in title + crit and ABSENCE_GREP.search(cmd):
            warns.append(f"⚠️  {gid}: [기본 off] 인데 command 가 작업 트리 부재를 단언한다(! grep … \"$R/…\") — "
                         "기본 off 는 트리 상태가 아니라 설정 기본값으로 잰다(F-341)")
    new = _inventory_gap(steps, impl_root)
    if new:
        warns.append(f"⚠️  원장: 새 파일({first_n(new, 4, ' · ')})을 만드는데 개수를 적은 인벤토리 문서({' · '.join(INVENTORY_DOCS)})가 files 에 없다(F-1199)")
    # F-760 — 계획이 레지스트리 · 판 상태를 바꾸는데 판 끝 절차 머리가 없으면 절대값 · 스냅숏 CHECK 가 계획 자신의 처분 뒤 깨진다
    if not release_procedure:
        hits = sorted({m.group(0) for s in steps if isinstance(s, dict)
                       for m in STATE_MUTATING.finditer(json.dumps(s, ensure_ascii=False))})
        if hits:
            warns.append(f"⚠️  원장: 계획이 상태를 바꾼다({first_n(hits, 4, ' · ')}) 그런데 releaseProcedure 가 없다 — "
                         "verify-gates 의 post_procedure 축이 전부 n/a 로 지나간다. steps.json 에 releaseProcedure 한 줄(F-760)")
    # F-238 — RTM 요구가 어느 Step 에도 매핑되지 않았다
    if isinstance(rtm, list):
        mapped = {}
        for n, row in enumerate(rtm, 1):
            if not isinstance(row, dict):
                continue
            req = str(row.get("reqId") or "").strip()
            if not req:
                # F-576 — 조용히 건너뛰면 매핑 검사가 한 번도 돌지 않았는데 통과처럼 보인다
                warns.append(f"⚠️  RTM: {n}번째 행에 reqId 가 없다 — 매핑을 검사하지 못했다(정본 꼴 reqId · stepId · F-576)")
                continue
            sid = row.get("stepId")
            parts = sid if isinstance(sid, list) else RTM_STEP_SPLIT.split(str(sid or ""))
            hit = any(str(x).strip() in ids for x in parts if str(x).strip())
            mapped[req] = mapped.get(req, False) or hit
        for req, hit in mapped.items():
            if not hit:
                warns.append(f"⚠️  RTM: 요구 {req} 가 어느 Step 에도 매핑되지 않았다 — stepId 가 steps[] 밖이다(F-238)")
    # F-1056 — 같은 러너를 맨 꼴(`bash <러너>`)로 부르는 게이트가 둘 이상이면 한 실행 안에서도 러너가 게이트마다 다시 돈다
    shared: dict = {}
    for s in steps:
        v = s.get("verify")
        if isinstance(v, dict) and v.get("kind") == "command":
            for r in set(BARE_RUNNER_RE.findall(str(v.get("command", "")))):
                shared.setdefault(os.path.normpath(r), []).append(str(s.get("id", "")))
    for r, gids in sorted(shared.items()):
        if len(gids) > 1:
            warns.append(f"⚠️  {' · '.join(gids)}: 같은 러너 {r} 를 맨 꼴(bash <러너>)로 부른다 — 한 실행에서 한 번만 돌게 "
                         f"`python3 -B scripts/run_runners.py --once {r}` 로 부른다(F-1056)")
    return warns


# F-760 — 레지스트리 처분 · 배출 · 판 올림처럼 CHECK 가 재는 대상을 계획 스스로 바꾸는 표지
STATE_MUTATING = re.compile(r"--dispose\b|--new-entry\b|--eject\b|\.archive/|APPLIED\.md|plugin\.json|marketplace\.json")


# F-576 — stepId 문자열("S1,S2")을 형제 도구와 같은 구분자로 나눈다(plan_divergence.STEP_SPLIT · plan_integrity_check 와 같은 표기)
RTM_STEP_SPLIT = re.compile(r"[,·/]| and ")


# ── --scenario-check (CRITERION 시나리오 manifest ↔ 검사기 관측 · F-526) ──────────────────────
SCENARIO_LINE = re.compile(r"^SCENARIO\s+(\S+)\s+(\S+)\s*$")


def scenario_check(manifest: Path, observed: str, want_sha: str) -> int:
    """시나리오 manifest(기대 ID — 지시서를 쓰기 전에 확정 · 승인 CHECK 가 sha 를 인자로 고정) ↔ 검사기 관측 줄 `SCENARIO <id> <산출 파일>`.

    미충족: 기대 ≠ 관측 집합(누락 · 유령) · 중복 ID · 빈 산출물 연결(없음 · 0 바이트) · producer 형식 불일치 · 승인 뒤 manifest 변경.
    F-526: 계획 → CRITERION → 지시서 → 검사기로 시나리오 목록을 손으로 옮기다 push → fold → pop 이 조용히 빠졌다 —
    지시서와 검사기를 같은 사람이 같은 턴에 써서 서로를 검증하지 못했다. 규약은 modules/gates.md § 시나리오 ID 규약.
    """
    if not want_sha:
        print("INFRA: --scenario-check 는 --manifest-sha(승인 때 적은 manifest sha256 앞 12자)가 필요하다", file=sys.stderr)
        return EXIT_INFRA
    try:
        raw = manifest.read_bytes()
        doc = json.loads(raw.decode("utf-8"))
        obs_text = Path(observed).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError, ValueError) as e:
        print(f"INFRA: 시나리오 대조 입력을 읽지 못했다 — {e}", file=sys.stderr)
        return EXIT_INFRA
    scen = doc.get("scenarios") if isinstance(doc, dict) else None
    ids = [str(x.get("id") or "").strip() for x in scen if isinstance(x, dict)] if isinstance(scen, list) else []
    if not ids or not all(ids) or len(ids) != len(scen):
        print("INFRA: manifest 의 scenarios[] 가 비었거나 id 없는 항목이 있다 — 대조할 기대가 없다", file=sys.stderr)
        return EXIT_INFRA
    problems = []
    got_sha = hashlib.sha256(raw).hexdigest()[:12]
    if got_sha != want_sha:
        problems.append(f"MANIFEST-CHANGED 승인 sha {want_sha} ≠ 지금 {got_sha} — 승인 뒤 기대 시나리오가 바뀌었다")
    problems += [f"MANIFEST-DUP {d}" for d in sorted({x for x in ids if ids.count(x) > 1})]
    seen, base = [], Path(observed).resolve().parent
    for n, line in enumerate(obs_text.splitlines(), 1):
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        m = SCENARIO_LINE.match(line)
        if not m:
            problems.append(f"PRODUCER-FORMAT {n}행 {line.strip()[:60]!r} — `SCENARIO <id> <산출 파일>` 꼴이 아니다")
            continue
        sid, art = m.groups()
        seen.append(sid)
        f = Path(art) if os.path.isabs(art) else base / art
        if not f.is_file() or f.stat().st_size == 0:
            problems.append(f"SCENARIO-EMPTY {sid} — 산출 파일 {art} 이 없거나 비었다")
    problems += [f"SCENARIO-DUP {d}" for d in sorted({x for x in seen if seen.count(x) > 1})]
    problems += [f"SCENARIO-MISSING {x} — 기대 시나리오를 검사기가 관측하지 않았다" for x in ids if x not in seen]
    problems += [f"SCENARIO-GHOST {x} — manifest 에 없는 시나리오" for x in sorted(set(seen) - set(ids))]
    for x in problems:
        print(x)
    print(f"scenario-check: 기대 {len(ids)} · 관측 {len(seen)} · 문제 {len(problems)}")
    return EXIT_UNMET if problems else EXIT_OK


def affected_by(ledger: Ledger, spec: str) -> int:
    """바뀐 파일이 근거인 **충족** 게이트 id — fz-code 6.4 가 Step 게이트와 함께 `--only` 에 더한다(읽기 전용).

    F-349: 뒤 Step 이 앞 Step 게이트의 근거 코드를 옮겨도 그 게이트는 다시 돌지 않았다.
    F-552: 공유 스크립트는 다른 소비자 게이트가 경로 대신 이름(`"$S/x.sh"`)으로 부른다 — basename 으로도 대조한다.
    마지막 실행이 짧은 것부터 낸다 — 오래 걸리는 것을 먼저 돌려 늦게 아는 일이 없게. 잰 적 없는 것은 원장 순서로 뒤에 둔다(F-1420).
    F-1214: 파이썬 모듈은 `python3 -c 'from x import …'` 처럼 확장자 없이 부른다 — `.py` 는 import · -m 의 모듈 이름(점 이름의 조각이 경로 꼬리와 같을 때)으로도 대조한다.
    """
    files = [f.strip() for f in spec.split(",") if f.strip()]
    if not files:
        raise InfraError("--affected-by 에 경로가 없다 — 쉼표로 구분한 파일 경로")
    hits, last = [], last_runs(ledger)
    for g in ledger.gates:
        if gate_state(g, ledger) != "met":
            continue
        why = _touching(g, files)
        if why:
            hits.append((g.id, why, last.get(g.id)))
    hits.sort(key=lambda h: float("inf") if (h[2] or {}).get("ran") is None else h[2]["ran"])
    for gid, why, event in hits:
        print(f"  AFFECTED {gid}: {' · '.join(why)}{run_note(event)}")
    print(f"AFFECTED: {','.join(h[0] for h in hits)}")
    return EXIT_OK


def _seg_in(name: str, text: str) -> bool:
    """name 이 text 안에 경로 칸 하나로 있나 — 앞뒤 글자가 경로 글자([\\w.-])가 아니어야 한다(`alpha` 는 `alpha-extra` 에 닿지 않는다 · F-973)."""
    return bool(name) and re.search(rf"(?<![\w.-]){re.escape(name)}(?![\w.-])", text) is not None


_FROM_IMPORT = re.compile(r"\bfrom\s+([A-Za-z_][\w.]*)\s+import\s+\(?[ \t]*([\w \t,]+)")
_IMPORT = re.compile(r"\bimport\s+([A-Za-z_][\w.]*(?:[ \t]*,[ \t]*[A-Za-z_][\w.]*)*)")
_RUN_MODULE = re.compile(r"(?<![\w-])-m\s+([A-Za-z_][\w.]*)")


@functools.lru_cache(maxsize=None)
def _module_refs(hay: str) -> frozenset:
    """글 안의 파이썬 모듈 참조(점 이름) — `from a.b import c` 는 a.b 와 a.b.c(하위 모듈일 수 있다), `import a.b` · `-m a.b` 는 a.b (F-1214)."""
    refs = set()
    for mod, names in _FROM_IMPORT.findall(hay):
        refs.add(mod)
        refs.update(f"{mod}.{n.split()[0]}" for n in names.split(",") if n.split())
    rest = _FROM_IMPORT.sub(" ", hay)   # from 절의 import 뒤 이름을 모듈로 다시 읽지 않는다
    for group in _IMPORT.findall(rest):
        refs.update(x.strip() for x in group.split(","))
    refs.update(_RUN_MODULE.findall(rest))
    return frozenset(refs)


def _imported(f: str, hay: str):
    """`hay` 가 이 파이썬 파일을 확장자 없이 부르면 `import <이름>` · 아니면 None — 모듈 이름의 점 조각이 경로 꼬리와 같으면 닿는다(pkg/baz.py ← baz · pkg.baz)."""
    parts, pool = f.rstrip("/")[:-3].split("/"), _module_refs(hay)
    if parts[-1] == "__init__":     # 하위 모듈을 부르면 상위 패키지의 __init__ 도 실행된다
        parts, pool = parts[:-1], pool | {r.rsplit(".", k)[0] for r in pool for k in range(1, r.count(".") + 1)}
    elif parts[-1] == "__main__":   # `-m 패키지` 만 __main__ 을 실행한다
        parts, pool = parts[:-1], set(_RUN_MODULE.findall(hay))
    hit = sorted((r for r in pool if r.split(".") == parts[-len(r.split(".")):]), key=lambda r: (-len(r), r))   # 긴 이름 먼저 · 같으면 글자 순(출력이 실행마다 같다)
    return f"import {hit[0]}" if hit else None


def _touching(gate: Gate, files, need_parent: bool = False) -> list:
    """바뀐 파일 가운데 이 게이트의 CHECK · CRITERION · PIN 에 경로나 basename 으로 닿은 것 — `파일(닿은 글자)` 목록(F-349 · F-552).

    `need_parent` 면 basename 은 바로 위 폴더 이름도 경로 칸으로 함께 있을 때만 닿았다고 본다(F-973 — `--verify-scope`). fixture 러너가 모두
    `run.sh` 라 이름만으로는 어느 러너인지 가리지 못한다 — `"$S/x.sh"`(S=…/scripts) 꼴은 폴더 이름이 남아 계속 잡힌다.
    """
    hay = " ".join(gate.attrs.get(k, "") for k in ("CHECK", "CRITERION", "PIN"))
    where = hay + " " + gate.attrs.get("CWD", "")   # `CWD:` 로 폴더를 정한 게이트는 CWD 가 부모 폴더 이름을 준다
    why = []
    for f in files:
        toks = [f]
        base = os.path.basename(f.rstrip("/"))
        if base and base != f and (not need_parent or _seg_in(os.path.basename(os.path.dirname(f.rstrip("/"))), where)):
            toks.append(base)
        m = next((t for t in toks if t in hay), None)
        if not m and not need_parent and base.endswith(".py"):
            m = _imported(f, hay)
        if m:
            why.append(f"{f}({m})")
    return why


VERIFIED_SCHEMA = 2   # 2 = 응답 · 프롬프트 짝 대조를 거친 기록(F-971) — 1 은 '기록 꼴이 아니다'로 읽혀 전부 다시 고른다
ROUNDS_LEDGER = "gpt-rounds.json"   # scripts/gpt_rounds.py LEDGER_FILE — 원장 머리 ROOT(= WORK_DIR) 아래


def _rp_digest(ledger: Ledger) -> str:
    return sha(ledger.headers.get("RELEASE_PROCEDURE", "").strip())


def _gate_contract(gate: Gate, ledger: Ledger) -> dict:
    """검증 기록 한 행 — 판정 본 계약(`verify_hash`) · 그때의 PIN 내용 · 판 끝 절차(F-826)."""
    return {"hash": verify_hash(gate, resolve_cwd(gate, ledger)),
            "pin": pin_digest(gate, ledger.root) if "PIN" in gate.attrs else None,
            "release_procedure": _rp_digest(ledger)}


MEASURE_HEADER = "MEASURE_DIGEST"   # --verify-scope 가 부분 원장 머리에 쓰고 --record 가 revise 행에 옮긴다(F-826)


MEASURE_VERSION = "m2"   # 측정 지문 정의 판 — 이 접두가 없는 기록(내용만 잰 옛 지문)은 한 번 다시 싣는다(F-1053)


def _own_base(ledger: Ledger, rel: str) -> str:
    """자기 Step 파일의 뿌리 — 원장 `IMPL_ROOT` 에 있으면 그것, 없고 ROOT 에 있으면 ROOT. 둘 다 없으면 앞 것(지문은 absent)."""
    bases = [b for b in ((ledger.headers.get("IMPL_ROOT") or "").strip(), ledger.root) if b]
    return next((b for b in bases if os.path.lexists(os.path.join(b, rel))), bases[0])


def _measure_digest(ledger: Ledger, own):
    """자기 Step 파일(steps 의 files · 디렉토리는 아래 항목 전부)의 지문 — revise 기록이 판정 때 값과 대조한다(F-826).
    항목마다 `item_digest`(유형 · 실행 비트 · 링크 대상 · 내용)를 잰다 — 내용만 재면 chmod · 파일↔링크 · 링크 대상 바꿈을 못 본다(F-1053).
    뿌리는 원장 `IMPL_ROOT` · 거기 없는 항목은 ROOT 다(F-1148 — 작업 폴더 쪽 파일 · 환경 FZ_IMPL_ROOT 는 보지 않는다 — 셸마다 지문이 갈리지 않게).
    항목이 폴더 링크면 아래 항목에 더해 링크 자신도 잰다(F-1103). 항목이 하나도 없으면
    None — 지문 없음은 '바뀌지 않았다' 의 근거가 아니다. 값은 `MEASURE_VERSION:` 접두를 단다."""
    files = []
    for rel in sorted(own or ()):
        base = _own_base(ledger, rel)
        p = os.path.join(base, rel)
        if os.path.isdir(p):
            if os.path.islink(p):
                files.append((rel, p))
            for d, dirs, names in os.walk(p):
                dirs.sort()
                links = [n for n in dirs if os.path.islink(os.path.join(d, n))]   # 폴더 링크는 따라 내려가지 않고 항목으로 잰다
                files += [(os.path.relpath(os.path.join(d, n), base), os.path.join(d, n)) for n in sorted(names + links)]
        else:
            files.append((rel, p))
    h, seen = hashlib.sha256(), 0
    for rel, p in files:
        got = item_digest(p)
        seen += got not in ("absent", None)
        h.update(f"{rel}\t{got or '-'}\n".encode("utf-8", "surrogateescape"))
    return f"{MEASURE_VERSION}:{h.hexdigest()[:16]}" if seen else None


def _measure_header(ledger: Ledger) -> dict:
    """부분 원장 머리 `MEASURE_DIGEST: <id>=<지문> …` → {id: 지문}. 머리가 없으면(전체 원장 · 계획 단계) 빈 dict."""
    return dict(p.split("=", 1) for p in ledger.headers.get(MEASURE_HEADER, "").split() if "=" in p)


def _read_verified(path):
    """검증 기록 → (id → 행, 사유). 파일이 없으면 빈 기록 · 읽지 못하거나 꼴이 아니면 (None, 사유) — 깨진 기록은 전부 고른다."""
    p = Path(path)
    if not p.exists():
        return {}, "기록 없음"
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        return None, f"읽지 못했다 — {e}"
    rows = data.get("gates") if isinstance(data, dict) else None
    if not isinstance(data, dict) or data.get("schema") != VERIFIED_SCHEMA or not isinstance(rows, dict) \
            or not all(isinstance(v, dict) for v in rows.values()):
        return None, "기록 꼴이 아니다"
    return rows, ""


def _refuse_same_path(flag: str, target: str, inputs) -> None:
    if os.path.realpath(target) in {os.path.realpath(p) for p in inputs if p}:
        raise InfraError(f"{flag} 가 입력 파일과 같은 실제 경로다 — 쓰기 전에 거부한다(F-826)")


def _rounds_pair(rounds: Path, out_digest: str, prompt_digest: str):
    """라운드 원장에 이 응답 · 프롬프트 지문을 함께 가진 verify-gates 완료 슬롯이 있는가 → (짝 있음, 없을 때 사유)(F-971).
    짝은 경로가 아니라 내용 지문으로 대조한다 — 같은 --out 을 나눠 쓴 호출 · fixture 사본에서도 같다. 두 지문은 한 슬롯에서 함께 맞아야 한다."""
    try:
        data = json.loads(rounds.read_bytes())
    except FileNotFoundError:
        return False, "라운드 원장 없음"
    except (OSError, ValueError) as e:
        return False, f"라운드 원장 판독 불가 — {e}"
    keys = data.get("keys") if isinstance(data, dict) else None
    if not isinstance(keys, dict):
        return False, "라운드 원장 판독 불가 — keys 가 없다"
    slots = [s for k in keys.values() if isinstance(k, dict) and isinstance(k.get("slots"), list) for s in k["slots"] if isinstance(s, dict)]
    done = [s for s in slots if s.get("kind") == "verify-gates" and s.get("state") == "completed" and s.get("out_digest") == out_digest]
    if any(s.get("prompt_digest") == prompt_digest for s in done):
        return True, ""
    if done and not any(s.get("prompt_digest") for s in done):
        return False, "슬롯에 prompt_digest 없음(옛 정문이 예약)"
    return False, "짝 슬롯 없음"


def verdict_record(ledger: Ledger, response_path: str, record_path: str, prompt_path: str) -> int:
    """`--verdict-check … --record` — 통과한 응답이고 원장 본문이 프롬프트에 글자 그대로 있고 라운드 원장에 그 응답 · 프롬프트가
    한 verify-gates 호출의 짝으로 남아 있을 때만 accept · revise 게이트의 판정을 계약과 함께 검증 기록에 병합한다(F-826 · F-971). revise 행은
    원장 머리 `MEASURE_DIGEST`(`--verify-scope` 가 부분 원장에 쓴 자기 Step 파일 지문)를 함께 남긴다 — 머리가 없으면(전체 원장) 지문 없음.
    demote_to_manual 은 그 id 의 앞 기록을 지운다. 거부 · stale 이면 기록을 열지 않는다(앞 기록 그대로). 짝이 없으면 판정 exit 은 그대로 두고 기록하지 않는다.
    응답 · 프롬프트는 한 번씩 읽어 판정 · 본문 대조 · 지문을 같은 바이트로 낸다.

    - Important: 예약 뒤 어댑터가 읽기 전에 같은 프롬프트 파일을 다른 내용으로 바꾸면 대조하지 못한다(알려진 한계 · F-971).
    """
    rounds = Path(os.path.realpath(ledger.root)) / ROUNDS_LEDGER
    _refuse_same_path("--record", record_path, [ledger.path, response_path, prompt_path, str(rounds)])
    try:
        raw = Path(response_path).read_bytes()
    except OSError as e:
        raise InfraError(f"응답을 읽을 수 없다: {e}")
    code = verdict_check(ledger, response_path, raw)
    if code != EXIT_OK:
        print("RECORD: 거부된 응답 — 기록하지 않는다(앞 기록 그대로)")
        return code
    try:
        prompt_raw = Path(prompt_path).read_bytes()
        prompt = prompt_raw.decode("utf-8").replace("\r\n", "\n")
    except (OSError, UnicodeDecodeError) as e:
        raise InfraError(f"--prompt-file 을 읽지 못했다 — {e}")
    body = ledger.text.replace("\r\n", "\n").strip("\n")
    if f"\n{body}\n" not in f"\n{prompt}\n":
        print("REJECT: 원장 본문이 프롬프트에 글자 그대로 없다 — 프롬프트를 만든 뒤 원장이 바뀌었다(stale 판정) · "
              "기록하지 않는다(앞 기록 그대로)")
        return EXIT_UNMET
    unseen, unread = _tools_not_in(prompt, ledger)
    if unread:
        print(f"⚠️  CHECK · PIN 이 쓰는 저장소 밖 파일의 본문을 못 읽었다: {first_n(unread, 6, ' · ')} — 프롬프트에 실렸는지 보지 못했다. 경로를 확인한다(F-1289)")
    if unseen:
        print(f"⚠️  CHECK · PIN 이 쓰는 저장소 밖 파일의 본문이 프롬프트에 없다: {first_n(unseen, 6, ' · ')} — 평가자가 도구를 못 봐 '볼 수 없다' 로 revise 한다. 본문을 싣고 다시 부른다(F-1289)")
    paired, why = _rounds_pair(rounds, "file:" + hashlib.sha256(raw).hexdigest(), "file:" + hashlib.sha256(prompt_raw).hexdigest())
    if not paired:
        print(f"RECORD: 짝 없음 — {why} · 기록하지 않는다(앞 기록 그대로 · 판정 exit 그대로)")
        return EXIT_OK
    rows, why = _read_verified(record_path)
    if rows is None:
        print(f"WARN 검증 기록이 깨졌다({why}) — 이번 판정으로 새로 쓴다", file=sys.stderr)
        rows = {}
    by_id = {g.id: g for g in ledger.gates}
    measure = _measure_header(ledger)
    kept = revised = dropped = 0
    for g in json.loads(raw)["gates"]:
        if g["verdict"] == "accept":
            rows[g["id"]] = dict(_gate_contract(by_id[g["id"]], ledger), verdict="accept")
            kept += 1
        elif g["verdict"] == "revise":   # 기록에서 지우면 다음 범위 선택이 '기록 없음' 으로 같은 판정을 다시 싣는다
            rows[g["id"]] = dict(_gate_contract(by_id[g["id"]], ledger), verdict="revise", measure=measure.get(g["id"]))
            revised += 1
        elif rows.pop(g["id"], None) is not None:
            dropped += 1
    write_atomic(Path(record_path), json.dumps({"schema": VERIFIED_SCHEMA, "gates": rows}, indent=2, ensure_ascii=False,
                                               sort_keys=True) + "\n")
    print(f"RECORD: accept {kept} 기록 · revise {revised} 기록(계약 · 측정 파일 지문) · 앞 기록 {dropped} 지움(demote_to_manual)")
    return EXIT_OK


def _tools_not_in(prompt: str, ledger: Ledger) -> tuple:
    """F-1289 — CHECK · PIN 의 저장소 밖 파일 가운데 (본문이 프롬프트에 실리지 않은 것, 못 읽은 것). 실렸다 = 12자 이상인 줄의 절반 이상이 보인다(그런 줄이 없으면 본문 전체)."""
    impl, unseen, unread = (ledger.headers.get("IMPL_ROOT") or "").strip(), {}, {}
    for g in ledger.gates:
        for p, text in _outside_files(g.attrs.get("CHECK", ""), ledger.root, impl, resolve_cwd(g, ledger), pin_items(g)) if g.is_runnable else []:
            if text is None:
                unread[p] = 1
                continue
            rows = [ln.strip() for ln in text.splitlines() if len(ln.strip()) >= 12] or [x for x in [text.strip()] if x]
            if sum(r in prompt for r in rows) * 2 < len(rows):
                unseen[os.path.basename(p)] = 1
    return list(unseen), list(unread)


def verify_scope(ledger: Ledger, steps_path, changed_path, verified_path, out_path: str) -> int:
    """F-826 — verify-gates 에 다시 실을 게이트만 고르고 그 블록만 담은 부분 원장을 `--out` 에 쓴다(원장 무변경).

    고름 = 검증 기록 없음(깨짐 포함) ∪ 기록한 계약 ≠ 지금(제목 · CHECK · TOOLS · RELEASE_PROCEDURE …) ∪ PIN 내용이 기록과
    다르거나 계산할 수 없음 ∪ 자기 Step(steps 의 같은 id)의 files 밖 바뀐 파일이 CHECK · CRITERION · PIN 에 닿음(충족 여부와
    무관 · 경로 전체 또는 basename + 바로 위 폴더 이름 — F-973). files 의 디렉토리 항목은 경로 마디 경계로 대조한다(`a/gates` 는 `a/gates-lock/…` 을 덮지 않는다). 두 Step 에 다 있는
    파일은 자기 파일이다. steps 가 없으면 바뀐 파일 전부가 자기 Step 밖이고, 바뀐 파일 목록을 읽지 못하면 전부 고른다.

    ⛔ 고르기 전에 앞 실행의 `--out` 을 지운다 — 고른 게이트 0(`VERIFY_SKIP: none`)이나 실패(exit 2 · 3) 뒤에 낡은 부분 원장이
       남으면 호출자가 그것을 판정에 싣는다.

    앞 revise 기록은 생략 근거가 아니다 — 계약 · PIN 이 같고 자기 Step 밖 닿음이 없으면 기록한 측정 파일 지문(판정 때 자기 Step 파일)과
    지금 지문을 대조해, 같으면 `VERIFY_KEEP`(앞 revise 그대로 · 싣지 않고 완료로 세지 않는다) · 다르거나 어느 쪽이든 없으면 고른다.
    고른 게이트의 지금 지문은 부분 원장 머리 `MEASURE_DIGEST` 로 싣는다 — `--record` 가 revise 행에 옮긴다.

    - Important: 자기 Step 파일을 빼는 것은 사용자 결정의 잔여 위험이다 — 자기 Step 이 고친 파일이 자기 CHECK 를 약하게 만든
      경우는 이 고르기가 싣지 않는다(accept 기록만 — revise 기록은 자기 Step 파일 지문으로 다시 싣는다).
    """
    _refuse_same_path("--out", out_path, [ledger.path, steps_path, changed_path, verified_path])
    root = os.path.realpath(ledger.root)
    if not os.path.realpath(out_path).startswith(root.rstrip(os.sep) + os.sep):
        raise InfraError("--out 이 원장 ROOT 밖이다 — 부분 원장은 ROOT 아래에 둔다(파서가 ROOT 밖 원장을 거부한다)")
    out = Path(out_path)
    if out.exists() or out.is_symlink():
        out.unlink()
    own_by_id = None
    if steps_path and Path(steps_path).exists():
        try:
            data = json.loads(Path(steps_path).read_text(encoding="utf-8"))
            steps = data.get("steps") if isinstance(data, dict) else data
            own_by_id = {str(st["id"]): {f for f in (_norm_file(x) for x in st.get("files") or []) if f} for st in steps}
        except (OSError, ValueError, TypeError, KeyError, AttributeError) as e:
            raise InfraError(f"--steps 를 읽지 못했다 — {e} · 전체 verify-gates 로 간다")
    else:
        print("  NOTE steps 없음 — 바뀐 파일 전부를 자기 Step 밖으로 본다")
    changed = None
    if changed_path:
        try:
            changed = [f for f in (_norm_file(x) for x in Path(changed_path).read_text(encoding="utf-8").splitlines()) if f]
        except (OSError, UnicodeDecodeError):
            changed = None
    if changed is None:
        print("  NOTE 바뀐 파일 목록을 읽지 못했다 — 전부 고른다")
    rows, why_rec = _read_verified(verified_path) if verified_path else ({}, "기록 없음")
    rp = _rp_digest(ledger)
    picked, kept, measures = [], [], {}
    for g in ledger.gates:
        why = []
        rec = rows.get(g.id) if rows is not None else None
        own = (own_by_id or {}).get(g.id, set())
        now_m = _measure_digest(ledger, own) if own else None
        lost = sorted(f for f in own if not os.path.lexists(os.path.join(_own_base(ledger, f), f)))
        if lost or (own_by_id is not None and not own):
            print(f"  ⚠️  {g.id}: 자기 Step 파일 없음 — " + (f"IMPL_ROOT · ROOT 어디에도 없다: {first_n(lost, 4, ' · ')}" if lost else "steps 의 files 가 비었다")
                  + " · 측정 지문을 낼 수 없으면 revise 뒤 늘 다시 싣는다(F-1148)")
        if rows is None:
            why.append(f"검증 기록이 깨졌다({why_rec})")
        elif rec is None:
            why.append("검증 기록 없음")
        elif rec.get("hash") != verify_hash(g, resolve_cwd(g, ledger)):
            why.append("계약이 검증 뒤 바뀌었다")
        elif rec.get("release_procedure") != rp:
            why.append("RELEASE_PROCEDURE 가 검증 뒤 바뀌었다")
        if "PIN" in g.attrs:
            now = pin_digest(g, ledger.root)
            if now is None:
                why.append("PIN 내용을 계산할 수 없다")
            elif rec is not None and rec.get("pin") != now:
                why.append("PIN 내용이 검증 뒤 바뀌었다")
        if changed is None:
            why.append("바뀐 파일 목록 없음")
        else:
            hit = _touching(g, [f for f in changed if not any(f == d or f.startswith(d + "/") for d in own)], need_parent=True)
            if hit:
                why.append("자기 Step 밖 바뀐 파일이 닿았다 " + " · ".join(hit))
        if not why and rec.get("verdict") == "revise":
            if rec.get("measure") is None or now_m is None:
                why.append("앞 revise — 측정 파일 지문이 없다(판정 때 · 지금)")
            elif not str(rec["measure"]).startswith(MEASURE_VERSION + ":"):
                why.append("앞 revise — 측정 지문 정의가 바뀐 옛 기록이다(한 번 다시 싣는다 · F-1053)")
            elif rec.get("measure") != now_m:
                why.append("앞 revise 뒤 측정 파일(자기 Step 파일)이 바뀌었다")
            else:
                kept.append(g)
                print(f"VERIFY_KEEP {g.id}: 앞 revise 그대로 — 계약 · 측정 파일이 판정 뒤 같다(싣지 않고 완료로 세지 않는다)")
                continue
        if why:
            picked.append(g)
            if now_m:
                measures[g.id] = now_m
            print(f"  VERIFY_SCOPE {g.id}: {' · '.join(why)}")
        else:
            print(f"VERIFY_SKIP {g.id}: 검증 기록과 계약 · PIN 이 같고 자기 Step 밖 바뀐 파일이 닿지 않았다")
    if kept:
        print(f"VERIFY_KEEP: {','.join(g.id for g in kept)} ({len(kept)}/{len(ledger.gates)}) — 앞 revise 그대로 · 처분 표에 싣는다(완료 집계 밖)")
    if not picked:
        print("VERIFY_SKIP: none — 고른 게이트 0 · 부분 원장을 쓰지 않는다(verify-gates 를 부르지 않는다)")
        return EXIT_OK
    lines = ledger_lines(ledger)
    head = [ln for ln in lines[:min(g.line for g in ledger.gates) - 1] if not ln.startswith(MEASURE_HEADER + ":")]
    while head and not head[-1].strip():
        head.pop()
    if measures:
        head.append(f"{MEASURE_HEADER}: " + " ".join(f"{gid}={m}" for gid, m in measures.items()))
    blocks = ["\n".join(lines[n - 1] for n in sorted(set(g.span))) for g in picked]
    write_atomic(out, "\n".join(head) + "\n\n" + "\n\n".join(blocks) + "\n")
    print(f"VERIFY_SCOPE: {','.join(g.id for g in picked)} ({len(picked)}/{len(ledger.gates)}) → 부분 원장")
    return EXIT_OK


def criterion_drift(ledger: Ledger, phrases_path: str) -> int:
    """리뷰가 틀렸다고 고친 옛 오라클 문구가 승인 원장의 CRITERION 에 남은 게이트 — 재도장 후보(F-568 · 읽기 전용).

    문구 파일은 한 줄에 하나(빈 줄 · `#` 줄 무시). 후보가 있으면 exit 1 · 없으면 0.
    """
    try:
        lines = Path(phrases_path).read_text(encoding="utf-8").split("\n")
    except OSError as e:
        raise InfraError(f"--criterion-drift 문구 파일을 읽지 못했다 — {e}")
    phrases = [x.strip() for x in lines if x.strip() and not x.lstrip().startswith("#")]
    if not phrases:
        raise InfraError("--criterion-drift 문구 파일이 비었다")
    hits = []
    for g in ledger.gates:
        text = g.attrs.get("CRITERION", "") + " " + g.attrs.get("MANUAL", "")
        found = [ph for ph in phrases if ph in text]
        if found:
            hits.append(g.id)
            print(f"  DRIFT {g.id}: CRITERION 에 옛 문구 {found[0]!r} — 재도장 후보(--finalize --only {g.id})")
    print(f"CRITERION_DRIFT: {','.join(hits) if hits else 'none'}")
    return EXIT_UNMET if hits else EXIT_OK


WORK_DIR_PREFIX = re.compile(r"^(?:\{(?:FZ_)?WORK_DIR\}|\$\{?(?:FZ_)?WORK_DIR\}?)/")


def _scope_split(steps, repo: str):
    """F-818 — writeScope 를 (구현 트리 안 상대 경로, 트리 밖으로 뺀 경로) 로 나눈다. `{WORK_DIR}/` 산출물과 realpath 가 repo 밖인
    경로는 git 에 넘기지 않는다 — 하나만 섞여도 `git status` 가 fatal 로 끝나 전체가 미판정이 됐다."""
    inside, outside = set(), set()
    for st in steps:
        for raw in (st.get("files") or []) if isinstance(st, dict) else []:
            f = _norm_file(raw)
            if not f:
                continue
            if WORK_DIR_PREFIX.match(str(raw).strip()):
                outside.add(str(raw).strip())
                continue
            real = os.path.realpath(os.path.join(repo, f))
            if real == repo or real.startswith(repo.rstrip(os.sep) + os.sep):
                inside.add(os.path.relpath(real, repo))
            else:
                outside.add(f)
    return sorted(inside), sorted(outside)


def _dirty_scope(steps, repo: str):
    """F-637 — 계획 writeScope(steps[].files) 가운데 구현 트리에서 이미 바뀐(커밋 안 된) 파일 목록 · 트리 밖으로 뺀 경로(F-818).
    git 상태를 못 읽으면 (None, 뺀 경로)."""
    files, outside = _scope_split(steps, repo)
    if not files:
        return [], outside
    try:
        r = subprocess.run(["git", "-C", repo, "status", "--porcelain", "--untracked-files=no", "--", *files],
                           capture_output=True, text=True, timeout=15, stdin=subprocess.DEVNULL)
    except (OSError, subprocess.TimeoutExpired):
        return None, outside
    if r.returncode != 0:
        return None, outside
    return [ln[3:] for ln in r.stdout.splitlines() if ln.strip()], outside


def from_plan(plan_path: Path, root: str, out: Path, impl_root: str = "") -> int:
    try:
        data = json.loads(plan_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise InfraError(f"plan 읽기/파싱 실패: {e}")
    # F-346 — steps 배열만 넘겨도 받는다 · 다른 최상위 모양은 traceback(exit 1 = 미충족과 같은 코드)이 아니라 exit 2
    if isinstance(data, list):
        data = {"steps": data}
    elif not isinstance(data, dict):
        raise InfraError(f"plan 최상위는 {{steps:[…]}} 객체 또는 steps 배열이다 — 받은 모양 {type(data).__name__} (F-346)")
    steps = data.get("steps")
    if not isinstance(steps, list) or not steps:
        raise InfraError("plan.steps 가 비었다 — 게이트 0개 원장은 만들지 않는다")

    root_real = os.path.realpath(root)
    if not Path(root_real).is_dir():
        raise InfraError(f"--root 가 디렉토리가 아니다: {root_real}")
    impl_real = os.path.realpath(impl_root) if impl_root else ""
    if impl_real and not Path(impl_real).is_dir():
        raise InfraError(f"--impl-root 가 디렉토리가 아니다: {impl_real}")

    text = render_ledger(steps, root_real,
                         str(data.get("scope", "")).strip(),
                         str(data.get("title", "")).strip() or out.stem, impl_real,
                         str(data.get("releaseProcedure", "")).strip())
    try:
        old_text = out.read_text(encoding="utf-8") if out.is_file() else ""
    except OSError:
        old_text = ""
    out.parent.mkdir(parents=True, exist_ok=True)
    write_atomic(out, text)

    # ⛔ 생성 직후 자기 산출물을 파싱한다 — 원장이 자기 계약을 만족하는지는
    #    "만들었다"가 아니라 파서가 판정한다.
    load(out)
    print(f"원장 생성: {out} (게이트 {len(steps)}개)")
    for w in plan_lints(steps, data.get("rtm"), _old_checks(old_text), str(data.get("releaseProcedure", "")).strip(),
                        impl_real or os.environ.get("FZ_IMPL_ROOT", "").strip(), root_real):
        print(w)
    if impl_real:
        dirty, outside = _dirty_scope(steps, impl_real)
        if outside:
            print(f"  NOTE: writeScope 의 트리 밖 {len(outside)}개 제외({' · '.join(outside[:4])}) — --impl-root 밖 · {{WORK_DIR}}/ 산출물은 "
                  "git 에 넘기지 않고 나머지만 잰다(F-818)")
        if dirty is None:
            print("  NOTE: writeScope 의 변경 여부를 재지 못했다 — --impl-root 의 git 상태를 읽지 못함(F-637 · 통과 아님)")
        elif dirty:
            print(f"⚠️  원장: writeScope 파일 {len(dirty)}개가 이미 바뀌었다({' · '.join(dirty[:4])}) — 이 트리의 기준선은 구현 전이 아니다. "
                  "편집은 별도 patch 로 미루거나 편집 전 트리에서 --baseline-probe 를 먼저 찍는다(F-637)")
    return EXIT_OK


# ── --baseline-probe (승인 전 기준선 — F-245 무변경 축 · F-455 · F-546) ─────────────────────
def baseline_path(ledger_path: Path) -> Path:
    return ledger_path.with_name(ledger_path.name + ".baseline.json")


def baseline_lock_path(ledger_path: Path) -> Path:
    """기준선 기록 잠금 — 원장 정규 경로(링크를 푼 경로) 옆 고정 파일. 기록은 os.replace 로 바뀌므로 기록 파일 자체를 잠그지 않는다."""
    real = Path(os.path.realpath(ledger_path))
    return real.with_name(real.name + ".baseline.lock")


def baseline_merge_write(out: Path, lock: Path, rows: dict, allowed=None, ledger_ids=None) -> None:
    """앞 기록 재읽기 · 병합 · 원자 교체를 잠금 안에서 한 번에(F-964). 이번에 잰 행과 allowed 가 이기고, 재지 않은 행은 앞 기록 그대로다.
    재지 않은 행의 허용은 잠금 안에서 다시 읽은 값이다 — 시작 때 읽은 앞 허용을 여기서 다시 넣지 않는다(F-976 · 그 사이 다른 실행이
    철회했을 수 있다). ledger_ids 를 주면(전체 탐침) 그 밖 id 의 허용은 버리고 결과 행은 남긴다. allowed 가 None 이면 허용이 없는 기록(모형)이라 그 칸을 쓰지 않는다. 잠금 · 앞 기록 읽기 실패면 쓰지 않는다
    (InfraError → exit 2 · 원본 보존)."""
    if fcntl is None:
        raise InfraError("기준선 기록을 잠그지 못한다(fcntl 없음) — 덮지 않는다")
    try:
        fd = os.open(lock, os.O_CREAT | os.O_RDWR, 0o644)
    except OSError as e:
        raise InfraError(f"기준선 기록 잠금 파일을 열지 못했다({type(e).__name__}) — 덮지 않는다") from e
    try:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX)
        except OSError as e:
            raise InfraError(f"기준선 기록을 잠그지 못했다({type(e).__name__}) — 덮지 않는다") from e
        try:
            prev = json.loads(out.read_text(encoding="utf-8"))
            keep, prev_allow = dict(prev["gates"]), set(prev.get("allow_pass") or [])
        except FileNotFoundError:
            keep, prev_allow = {}, set()
        except (OSError, ValueError, KeyError, TypeError, AttributeError) as e:   # 덮으면 다른 행을 잃는다
            raise InfraError(f"앞 기준선 기록을 읽지 못했다({type(e).__name__}) — 덮지 않는다 · 기록을 고치거나 지운 뒤 다시") from e
        kept = prev_allow - set(rows)
        if ledger_ids is not None:
            kept &= set(ledger_ids)
        allow = {} if allowed is None else {"allow_pass": sorted(kept | set(allowed))}
        write_atomic(out, json.dumps({"schema": 1, **allow, "gates": {**keep, **rows}},
                                     ensure_ascii=False, indent=1) + "\n")
    finally:
        os.close(fd)


def skip_reason(gate: Gate, cwd: str, env, left: float) -> tuple:
    """측정(기준선 · 모형)이 이 CHECK 를 돌리지 않는 까닭 → (결과, 까닭) · 돌려도 되면 ('', ''). 두 측정이 같은 것을 본다."""
    se = gate.attrs.get("SIDE_EFFECTS", "").strip()
    if not se:
        return "UNRUN", "side-effects-undeclared"
    if se.startswith("writes"):
        return "EXCLUDED", se
    if missing_tools(gate):
        return "UNRUN", "tools-missing:" + ",".join(missing_tools(gate))
    if missing_env(gate, env):
        return "UNRUN", "env-missing:" + ",".join(missing_env(gate, env))
    if not Path(cwd).is_dir():
        return "UNRUN", "cwd-missing"
    review = instrument_review_problem(gate, cwd)
    if review:   # 검토 전 측정을 이 측정이 먼저 돌리지 않는다(GPT check P2 · F-779)
        return "UNRUN", "instrument-review:" + review
    return ("UNRUN", "budget") if left <= MIN_PER_CHECK_S else ("", "")


def baseline_probe(ledger: Ledger, allow_pass, budget_s: float, only=None) -> int:
    """실행 게이트 CHECK 를 **무변경 트리**에서 1회 돌려 `<원장>.baseline.json` 에 남긴다 — 원장은 쓰지 않는다.

    ⛔ 구현 전에 이미 PASS 인 게이트는 변경을 재지 않는다(F-245). `--allow-pass` 밖 PASS 는 exit 1 이다.
    ⛔ 돌리는 것은 `SIDE_EFFECTS: none|tmp` 뿐이다 — writes · MANUAL 은 EXCLUDED, 미선언은 UNRUN(구현 전 트리에 부작용을
       남기지 않는다 · AE-16). 게이트별 oracle_hash 를 함께 적어 `--finalize` 가 지금 계약과 대조한다.
    `--only <id,…>` 는 그 게이트만 돌리고 기록의 다른 행은 앞 기록 그대로 둔다 — 확정 뒤 더한 게이트의 구현 전 기준선을
       `FZ_IMPL_ROOT=<기준 트리>` 로 잰다(F-964 — 손으로 CHECK 를 뽑아 돌리지 않는다 · 도장은 환경의 FZ_IMPL_ROOT 를 묶지 않는다).
       앞 기록을 읽지 못하면 exit 2(덮지 않는다).
    기록 쓰기는 전체 · `--only` 모두 baseline_merge_write 하나를 지난다 — 측정은 잠금 밖, 앞 기록 재읽기 · 병합 · 원자 교체는 원장 정규 경로
       옆 고정 잠금(`<원장>.baseline.lock`) 안이다(F-964). 같은 원장에 겹쳐 돌려도 자기가 잰 행은 이번 결과가 이기고 재지 않은 행과 그 허용은
       남는다. PASS 판정의 허용 — 전체 탐침은 이번 `--allow-pass` 만(철회하면 PASS 는 다시 PASS-ON-UNCHANGED) · `--only` 는 앞 허용 ∪ 이번 인자.
       기록하는 허용 — 이번 인자 ∪ (물려받은 앞 허용 ∩ 이번에 잰 행)(F-976) · 재지 않은 행은 잠금 안 재읽기 값 · 전체 탐침은 원장 밖 id 의 허용을 버린다.
    """
    allowed = {x.strip() for x in (allow_pass or "").split(",") if x.strip()}
    explicit = set(allowed)
    want = {x.strip() for x in (only or "").split(",") if x.strip()}
    if only is not None and not want:   # 빈 목록을 '전체' 로 읽으면 전체 탐침이 앞 기록을 덮는다
        raise InfraError("--only 에 게이트 id 가 없다 — 쉼표 · 공백만 넘겼다")
    unknown = (allowed | want) - {g.id for g in ledger.gates}
    if unknown:
        raise InfraError(f"--allow-pass · --only 에 없는 게이트 id: {', '.join(sorted(unknown))}")
    out = baseline_path(ledger.path)
    if want:   # 앞 허용을 **먼저** 읽는다 — PASS 판정 전에 합친다. 다른 게이트의 행은 쓰기 때 잠금 안에서 다시 읽어 남긴다
        try:
            prev = json.loads(out.read_text(encoding="utf-8"))
            dict(prev["gates"])
            allowed = allowed | set(prev.get("allow_pass") or [])
        except FileNotFoundError:
            pass
        except (OSError, ValueError, KeyError, TypeError, AttributeError) as e:   # 덮으면 다른 행을 잃는다 — 판정 불가로 멈춘다
            raise InfraError(f"앞 기준선 기록을 읽지 못했다({type(e).__name__}) — 덮지 않는다 · 기록을 고치거나 지운 뒤 다시") from e
    started = time.monotonic()
    rows, counts, bad_pass, traces, shapes = {}, {}, [], [], []
    for gate in ledger.gates:
        if (want and gate.id not in want) or gate_state(gate, ledger) in ("abandoned", "deferred"):
            continue
        timeout = float(gate.attrs.get("TIMEOUT", DEFAULT_TIMEOUT_S))
        res, reason, elapsed, h = "UNRUN", "", 0.0, None
        if not gate.is_runnable:
            res, reason = "EXCLUDED", "manual"
        else:
            cwd = resolve_cwd(gate, ledger)
            h = oracle_hash(gate, cwd)
            remaining = budget_s - (time.monotonic() - started)
            res, reason = skip_reason(gate, cwd, impl_env(ledger), remaining)
            if not res:
                t0 = time.monotonic()
                result = run_check(gate, cwd, remaining, impl_env(ledger))
                elapsed = time.monotonic() - t0
                res = "PASS" if result.ok else ("FAIL" if result.measured else "UNRUN")
                broken = broken_command(result, gate.attrs["CHECK"], impl_env(ledger)) if res == "FAIL" else ""
                if res == "UNRUN":
                    reason = "error:" + (result.error or "판정 불가")
                elif broken:
                    # F-656 — 셸이 낸 명령 부재(경로 없는 이름) · 변수 미설정(F-1386) · grep 사용법 오류(F-848)의 실패는 RED 증명이 아니다
                    res, reason = "UNRUN", "broken:" + broken
                elif res == "FAIL":   # F-773 — 멈춘 자리를 남긴다(사슬 앞에서 멈췄으면 뒤 조각은 재지 않았다) · 추적은 모든 게이트 뒤
                    reason = fail_reason(result)
                    shapes.append((gate, cwd, elapsed))
                    if result.exit_code != 0:
                        traces.append((gate, cwd, result, elapsed))
        counts[res] = counts.get(res, 0) + 1
        rows[gate.id] = {"result": res, "oracle_hash": h, "elapsed_s": round(elapsed, 3),
                         "timeout_s": timeout, "reason": reason}
        print(f"BASELINE {gate.id} {res} elapsed={elapsed:.1f}s timeout={timeout:g}" + (f" reason={reason}" if reason else ""))
        if res == "UNRUN":
            print(f"  WARN {gate.id}: 기준선 미실행 — {reason} · " + ("측정 전 검토 대기라 --finalize 는 받는다(F-1231)"
                  if reason.startswith("instrument-review:") else "BASELINE: required 원장의 --finalize 가 거부한다"))
        if elapsed > timeout / 2:
            print(f"  WARN {gate.id}: 기준선 소요 {elapsed:.1f}s > TIMEOUT 절반 {timeout / 2:g}s — TIMEOUT 을 실측 소요로 다시 정한다(F-546)")
        if gate.is_runnable and "TIMEOUT" not in gate.attrs and res in ("EXCLUDED", "FAIL"):
            # F-579 — 기준선이 재지 않은(EXCLUDED) · 빨리 실패한(FAIL) 게이트는 통과 경로 소요를 모른다 — 선언이 없으면 기본값이 그대로 한도다
            print(f"  WARN {gate.id}: 통과 경로 소요 미측정({res}) · TIMEOUT 미선언이라 기본 {DEFAULT_TIMEOUT_S:g}초 — "
                  "통과 경로를 한 번 재어 TIMEOUT 을 적는다(F-579)")
        if res == "PASS" and gate.id not in allowed:
            bad_pass.append(gate.id)
            print(f"  PASS-ON-UNCHANGED {gate.id}: 구현 전 트리에서 이미 통과 — 변경을 재지 않는다(F-245). 의도면 --allow-pass {gate.id}")
    for gate, cwd, result, elapsed in traces:   # F-773 — 남은 예산으로만(뒤 게이트의 예산을 먹지 않는다)
        seg = trace_stop(gate, cwd, result, elapsed, budget_s - (time.monotonic() - started), impl_env(ledger))
        rows[gate.id]["reason"] += " · " + seg
        print(f"  TRACE {gate.id}: {seg}")
    for gate, cwd, elapsed in shapes:   # F-958 — 추적 뒤 남은 예산으로만
        try:
            got = shape_check(gate, cwd, elapsed, budget_s - (time.monotonic() - started), impl_env(ledger))
        except Exception as e:   # 진단은 보조다 — 임시 폴더 · 캡처 I/O 실패가 기준선 저장을 막지 않는다
            got = [f"  SHAPE {gate.id}: 꼴 미대조 — 진단이 {type(e).__name__} 로 멈췄다(F-958)"]
        for line in got:
            print(line)
    record_allow = explicit | (allowed & set(rows))   # F-976 — 물려받은 허용은 이번에 잰 행에만
    baseline_merge_write(out, baseline_lock_path(ledger.path), rows, record_allow, None if want else {g.id for g in ledger.gates})
    print("기준선: " + " · ".join(f"{k} {counts.get(k, 0)}" for k in ("PASS", "FAIL", "UNRUN", "EXCLUDED")) + f" → {out}")
    return EXIT_UNMET if bad_pass else EXIT_OK


MODEL_SCRIPT_RE = re.compile(r"\.(?:py|sh|bash|zsh|js|mjs|cjs|rb|pl)$")


def model_path(ledger_path: Path) -> Path:
    return Path(str(ledger_path) + ".model.json")


def model_gates(ledger: Ledger) -> list:
    """손으로 쓴 판정 스크립트를 PIN 에 가진 실행 게이트 — 고친 모형에서 통과를 본 기록을 묻는 대상이다(F-1393)."""
    return [g for g in ledger.gates if g.is_runnable and gate_state(g, ledger) not in ("abandoned", "deferred")
            and any(MODEL_SCRIPT_RE.search(p) for p in pin_items(g))]


def model_rows(ledger: Ledger) -> dict:
    """모형 기록 → id 별 행. 파일이 없으면 빈 dict · 꼴이 아니면 InfraError(덮지 않는다)."""
    p = model_path(ledger.path)
    try:
        rows = json.loads(p.read_text(encoding="utf-8"))["gates"]
        return {k: dict(v) for k, v in rows.items()}
    except FileNotFoundError:
        return {}
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as e:
        raise InfraError(f"모형 기록을 읽지 못했다({type(e).__name__}) — 고치거나 지운 뒤 다시: {p}") from e


def model_cwd(g: Gate, ledger: Ledger, tree: str):
    """이 게이트가 모형을 재는 실행 폴더 — CHECK · CWD 헤더 · PIN 스크립트가 구현 트리를 가리키지 않으면 None 이다.

    구현 트리 안의 CWD 는 모형의 같은 자리로 옮긴다. `FZ_IMPL_ROOT` 를 읽는 게이트는 환경 값으로 모형을 보므로 CWD 를 그대로 둔다.
    둘 다 아니면 원래 트리를 다시 잰 것이라 통과해도 모형을 봤다는 근거가 없다."""
    cwd = resolve_cwd(g, ledger)
    impl = impl_root(ledger)
    here = os.path.realpath(cwd)
    if (here == impl or here.startswith(impl + os.sep)) and os.path.isdir(os.path.join(tree, os.path.relpath(here, impl))):
        return os.path.join(tree, os.path.relpath(here, impl))
    said = [g.attrs.get("CHECK", "")]
    said += [p.read_text(encoding="utf-8", errors="replace") for _, p in pin_script_paths(g, ledger) if p.is_file()]
    return cwd if any("FZ_IMPL_ROOT" in s for s in said) else None


def pin_script_paths(g: Gate, ledger: Ledger) -> list:
    """이 게이트가 PIN 에 가진 판정 스크립트마다 (선언한 글, 경로) — 절대 경로 PIN 은 왼쪽을 덮는다."""
    out = []
    for item in pin_items(g):
        m = PIN_VAR_RE.match(item)
        if MODEL_SCRIPT_RE.search(item):
            out.append((item, Path(os.environ.get(m.group(1), "")) / m.group(2) if m else Path(ledger.root) / item))
    return out


OPENS_SCRIPT_RE = re.compile(r"python[\d.]*|node|perl|ruby|\.|source|eval")


def _unread_script(check: str, opened) -> bool:
    """CHECK 가 돌리는 스크립트의 자리를 풀지 못했나 — 명령 자리와 인터프리터의 첫 인자를 본다. 읽지 못한 명령도 풀지 못한 것이다. `opened` = 낱말 → 경로(못 풀면 None)."""
    cmds = shell_tokens.commands(shell_tokens.lex(check), shells=True)
    if shell_tokens.is_unknown(cmds) or any(c.unsure for c in cmds):
        return True
    ran = [next((a for a in c.args if a.text[:1] != "-"), None) if OPENS_SCRIPT_RE.fullmatch(os.path.basename(c.name.text)) else c.name for c in cmds if c.name is not None]
    return any(w is not None and opened(w.text) is None for w in ran)


def model_judge_gap(g: Gate, ledger: Ledger, cwd: str, env: dict) -> str:
    """CHECK 가 부르는 판정 스크립트가 모형에서는 모형의 사본일 수 있다(상대 경로 · `$FZ_IMPL_ROOT/…`) — PIN 이 찍는 원본과 내용이 다르면 그 이름, 아니면 ''.
    CHECK 의 낱말마다 원래 환경과 모형 환경에서 열리는 파일을 풀어 견준다. CHECK 에 나오지 않는 PIN(판정기가 부르는 도우미)은 모형의 같은 자리에 있는 사본과 견준다.
    이름은 나오는데 여는 자리를 풀지 못하거나(모르는 변수 · 앞선 cd), 어느 PIN 도 여는 자리를 찾지 못했고 돌리는 스크립트의 이름도 풀지 못하면(`bash "$j.sh"`) 그것도 다른 것으로 본다."""
    def opened(word, at, given):
        w = re.sub(r"\$(?:\{(\w+)(?::?-[^}]*)?\}|(\w+))", lambda m: given.get(m[1] or m[2]) or m[0], word)
        return None if "$" in w or not w else Path(os.path.realpath(os.path.join(at, w)))
    check, was, home = g.attrs.get("CHECK", ""), impl_env(ledger) or os.environ, resolve_cwd(g, ledger)
    words = set(re.split(r"[\s;|&()<>=]+", re.sub(r"[\"'\\]", "", check)))
    places = [(os.path.realpath(a), b) for a, b in ((home, cwd), (impl_root(ledger), env.get("FZ_IMPL_ROOT"))) if a and b]
    pins, found = pin_script_paths(g, ledger), False
    for item, p in pins:
        real = os.path.realpath(p)
        twins = [opened(w, cwd, env) for w in words if opened(w, home, was) == Path(real)]
        found = found or bool(twins)
        if not twins and any(os.path.basename(w) == p.name for w in words):
            return item
        twins = twins or [c for a, b in places if real.startswith(a + os.sep) for c in [Path(b) / os.path.relpath(real, a)] if c.is_file()]
        if any(not (t and t.is_file() and p.is_file() and t.read_bytes() == p.read_bytes()) for t in twins):
            return item
    return pins[0][0] if pins and not found and _unread_script(check, lambda w: opened(w, home, was)) else ""


def model_probe(ledger: Ledger, tree, unseen, only, budget_s: float) -> int:
    """F-1393 — 고친 모형 트리에서 CHECK 가 통과하는 것을 확정 전에 본다. 결과를 게이트 계약 · PIN 내용과 함께 `<원장>.model.json` 에 남긴다.

    기준선(바꾸기 전 = 실패)만으로는 '옳은 구현도 막는 검사' 를 못 거른다 — 그런 검사는 확정 뒤 재도장으로 이어진다.
    `unseen`(--model-unseen <사유>)은 모형을 만들 수 없는 게이트의 사유를 대신 남긴다. 원장은 쓰지 않는다. 하나라도 통과하지 못하면 exit 1.
    게이트를 다 잰 뒤 모형에서 바뀐 파일을 부르는 러너도 돌린다(`model_runners`).
    """
    want = {x.strip() for x in (only or "").split(",") if x.strip()}
    targets = [g for g in (ledger.gates if want else model_gates(ledger)) if not want or g.id in want]
    lost = want - {g.id for g in targets if g.is_runnable}
    if only is not None and not want:   # 쉼표나 공백뿐인 --only 를 '전부' 로 읽지 않는다
        raise InfraError("--only 에 id 가 없다")
    if lost or (unseen is not None and (not want or not unseen.strip() or "\n" in unseen)):
        raise InfraError(f"--only 에 없거나 실행 게이트가 아닌 id: {', '.join(sorted(lost))}" if lost else "--model-unseen 은 한 줄 사유와 --only <id,…> 가 함께 필요하다")
    if unseen is None and not Path(tree).is_dir():
        raise InfraError(f"모형 트리가 폴더가 아니다: {tree}")
    model_rows(ledger)   # 앞 기록이 깨졌으면 재기 전에 멈춘다
    rows, bad, started = {}, 0, time.monotonic()
    env = dict(impl_env(ledger) or os.environ, **({} if unseen is not None else {"FZ_IMPL_ROOT": os.path.realpath(tree)}))
    for g in targets:
        cwd = model_cwd(g, ledger, os.path.realpath(tree)) if unseen is None else None
        if unseen is not None:
            res, why = "UNSEEN", unseen.strip()
        elif cwd is None:
            res, why = "UNRUN", "CHECK · CWD · PIN 스크립트가 모형을 가리키지 않는다(FZ_IMPL_ROOT 가 없다)"
        elif gap := model_judge_gap(g, ledger, cwd, env):
            res, why = "UNRUN", f"모형 안의 {gap} 이 PIN 의 원본과 다르다(또는 CHECK 가 여는 자리를 풀지 못했다) — 확정할 판정 스크립트로 잰 것이 아니다"
        else:
            res, why = skip_reason(g, cwd, env, budget_s - (time.monotonic() - started))
        if not res:
            r = run_check(g, cwd, budget_s - (time.monotonic() - started), env)
            res, why = ("PASS", "") if r.ok else ("FAIL" if r.measured else "UNRUN", f"{r.error} · {_last_line(r.output)}")
        bad += res not in ("PASS", "UNSEEN")
        rows[g.id] = {"result": res, "why": why, "oracle_hash": oracle_hash(g, resolve_cwd(g, ledger)), "pin": pin_digest(g, ledger.root)}
        print(f"MODEL {g.id} {res}" + (f" — {why}" if why else ""))
    baseline_merge_write(model_path(ledger.path), baseline_lock_path(ledger.path), rows)   # 재지 않은 행은 잠금 안에서 앞 기록을 그대로 둔다
    if unseen is None:
        bad += model_runners(os.path.realpath(tree), impl_root(ledger), budget_s - (time.monotonic() - started))
    return EXIT_UNMET if bad else EXIT_OK


MODEL_RUNNER_S, MODEL_RUNNERS_S = 120, 600
MODEL_RUNNER_RE = re.compile(r"tests/(?:.+/)?run\.sh|tests/workflows/[^/]+\.js|tests/lib/[^/]+\.test\.js")
SLOW_MARK_RE = re.compile(r"^(?:#|//) @slow: \S", re.M)   # health-check 의 `러너 시간` 행과 같은 꼴


def model_runners(tree: str, base_tree: str, budget_s: float) -> int:
    """F-1405 — 모형에서 바뀐 코드 파일을 이름이나 import 로 부르는 러너와, 자기나 제 폴더의 자료가 바뀐 러너를 모형에서 돈다. 떨어진 수를 돌려준다.

    게이트는 새로 만든 것만 재므로, 고침이 깨뜨린 기존 시험은 구현을 옮긴 뒤에야 드러났다. 느린 러너(`# @slow:`)와 시간을 넘긴 것은 돌지 않은 이름으로 낸다 —
    통과로 읽히지 않게 안 돈 이름을 모두 적는다. 시험 자료 안에 든 표본 저장소의 러너(경로에 `tests` 가 또 있다)는 이 저장소의 러너가 아니다."""
    until = time.monotonic() + min(MODEL_RUNNERS_S, budget_s)   # 고르는 시간도 예산이다

    def left():
        return until - time.monotonic()

    def git(where, *args):
        limit = min(60, left())
        if limit <= 0:
            return None
        try:
            p = subprocess.run(["git", "-C", where, *args], capture_output=True, stdin=subprocess.DEVNULL, timeout=limit)
        except (OSError, subprocess.SubprocessError):
            return None
        return p.stdout.decode("utf-8", "surrogateescape") if p.returncode == 0 else None
    base = (git(base_tree or tree, "rev-parse", "HEAD") or "").strip()
    diff = base and git(tree, "diff", "--name-only", "--no-renames", "-z", "--relative", base)   # 이름을 바꾸면 옛 이름을 부르는 러너가 깨진다 — 두 이름을 다 본다
    fresh = git(tree, "ls-files", "-z", "--others", "--exclude-standard")
    files = git(tree, "ls-files", "-z", "--cached", "--others", "tests")
    found = sorted({k for k in (files or "").split("\0") if MODEL_RUNNER_RE.fullmatch(k) and k.split("/").count("tests") == 1})
    if not base or None in (diff, fresh, files) or not found:
        print("MODEL-RUNNERS none — " + ("tests 아래에 러너가 없다" if base and None not in (diff, fresh, files) else "예산이 끝나 돌릴 러너를 찾지 못했다" if left() <= 0
                                         else "모형이 구현 트리의 커밋에서 갈라진 git 트리가 아니라 바뀐 파일을 모른다"))
        return 0
    changed = {x for x in (diff + fresh).split("\0") if x}
    code = [x for x in changed if x.endswith((".py", ".sh", ".js", ".mjs"))]
    names = [re.escape("/".join(x.split("/")[-2:]) if x.endswith("/run.sh") else os.path.basename(x)) for x in code]   # 러너는 모두 `run.sh` 라 폴더까지 본다
    named = re.compile(r"(?<![\w.-])(?:%s)(?![\w-])" % "|".join(names)) if names else None
    todo, skip = [], {"느림": [], "시간": [], "node 없음": [], "부르지 않음": []}
    for k in found:
        short = k[:-len("/run.sh")] if k.endswith("/run.sh") else k
        if left() <= 0:
            skip["시간"].append(short)
            continue
        try:
            text = Path(tree, k).read_text(encoding="utf-8", errors="replace")
        except FileNotFoundError:   # 모형에서 지운 러너
            continue
        body = "\n".join(ln for ln in text.splitlines() if not ln.lstrip().startswith(("#", "//")))
        own = any(x.startswith(k.removesuffix("run.sh")) for x in changed)   # run.sh 는 제 폴더까지 · .js 는 자기만
        if not (own or named and named.search(body) or any(_imported(x, body) for x in code if x.endswith(".py"))):
            skip["부르지 않음"].append(short)
        elif SLOW_MARK_RE.search("\n".join(text.splitlines()[:40])):
            skip["느림"].append(short)
        elif k.endswith(".js") and not shutil.which("node"):
            skip["node 없음"].append(short)
        else:
            todo.append((short, k))
    env = {k: v for k, v in os.environ.items() if k not in ("FZ_IMPL_ROOT", "FZ_WORK_DIR", RUNNER_CACHE_ENV, RUNNER_NOTICE_ENV)}   # 러너는 자기 트리를 잰다

    def run(item):
        if left() <= MIN_PER_CHECK_S:
            return None
        g = Gate(item[0], item[0], False, 0)
        g.attrs = {"CHECK": f"{'node' if item[1].endswith('.js') else 'bash'} {shlex.quote(item[1])} && echo MODEL-RUNNER-OK", "EXPECT": "MODEL-RUNNER-OK", "TIMEOUT": str(MODEL_RUNNER_S)}
        return run_check(g, tree, left(), env)
    bad = done = 0
    with concurrent.futures.ThreadPoolExecutor(4) as ex:
        for (short, _), r in zip(todo, ex.map(run, todo)):
            if r is None or r.timed_out:
                skip["시간"].append(short)
                continue
            done += 1
            if not r.ok:
                bad += 1
                print(f"MODEL-RUNNER {short} FAIL — {_last_line(r.output) or r.error}")
    rest = " · ".join(f"{why}: {' '.join(x)}" for why, x in skip.items() if x)
    print(f"MODEL-RUNNERS {done} · 실패 {bad}" + (f" · 안 돎 — {rest}" if rest else ""))
    return bad


def contract_moved(row: dict, g: Gate, ledger: Ledger, pin=False) -> bool:
    """기록(기준선 · 모형)을 남긴 뒤 이 게이트의 계약이 바뀌었나 — `pin` 이면 기록에 적힌 PIN 파일 내용까지 본다."""
    return row.get("oracle_hash") != oracle_hash(g, resolve_cwd(g, ledger)) or pin and row.get("pin") != pin_digest(g, ledger.root)


def model_gap(g: Gate, ledger: Ledger, rows: dict) -> str:
    """이 게이트가 고친 모형에서 통과한 기록을 지금 계약으로 가졌는가 — 아니면 까닭 한 마디."""
    r = rows.get(g.id)
    if not r:
        return "기록이 없다"
    if contract_moved(r, g, ledger, pin=True):
        return "기록 뒤에 계약이나 PIN 파일이 바뀌었다"
    return "" if r.get("result") in ("PASS", "UNSEEN") else f"모형에서 {r.get('result')} 였다"


def baseline_problems(ledger: Ledger) -> list:
    """`BASELINE: required` 원장의 확정 전제 — 기록 부재 · 낡음(oracle 불일치) · 허용 밖 PASS · UNRUN 을 모은다."""
    p = baseline_path(ledger.path)
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return [f"기준선 기록 없음 — 먼저 `--baseline-probe {ledger.path}` (측정할 수 없으면 `--no-baseline <사유>`)"]
    except (OSError, ValueError) as e:
        return [f"기준선 기록을 읽지 못했다 — {e}"]
    rows = data.get("gates") if isinstance(data, dict) else None
    if not isinstance(rows, dict):
        return ["기준선 기록 형식 오류 — gates 가 없다"]
    allowed = set(data.get("allow_pass") or [])
    out = []
    for g in ledger.gates:
        if not g.is_runnable or gate_state(g, ledger) in ("abandoned", "deferred"):
            continue
        r = rows.get(g.id)
        if not isinstance(r, dict):
            out.append(f"{g.id}: 기준선에 없다")
        elif contract_moved(r, g, ledger):
            out.append(f"{g.id}: 기준선이 낡았다 — 측정 뒤 계약이 바뀌었다")
        elif r.get("result") == "PASS" and g.id not in allowed:
            out.append(f"{g.id}: 무변경 트리에서 PASS — --allow-pass 밖")
        elif r.get("result") == "UNRUN":
            # F-1231 — INSTRUMENT_REVIEW 게이트의 측정 전 검토 대기(instrument-review:)는 구현 전 트리에서 정상이다 — 확정을 막지 않는다
            if not (str(r.get("reason") or "").startswith("instrument-review:") and "INSTRUMENT_REVIEW" in g.attrs):
                out.append(f"{g.id}: 기준선 UNRUN — {r.get('reason')}")
        elif r.get("result") not in ("PASS", "FAIL", "EXCLUDED"):
            out.append(f"{g.id}: 기준선 결과 미상 {r.get('result')!r}")
    return out


APPROVED_SIDECAR_SUFFIX = ".approved.json"   # 확정이 계약 해시별 문언 사본을 남긴다 — 재도장 거부 줄의 '바뀌기 전' 원천(F-1058)
PROJECTS_ENV = "FZ_PROJECTS_ROOT"            # 대화록 루트(기본 ~/.claude/projects) — run_metrics.transcript_of 와 같은 글롭
RESTAMP_FIELDS = (("TITLE", "title"), ("CHECK", "check"), ("CRITERION", "criterion"), ("EXPECT", "expect"), ("TIMEOUT", "timeout"))


def _event_rows(ledger_path: Path, until=float("inf")):
    """원장 옆 사건 파일의 사건을 한 줄씩 낸다 — 파일은 폴더가 사는 동안 쌓이므로 통째로 담지 않는다.
    깨진 줄과 꼴이 다른 줄은 건너뛴다: 곁 기록이 원장 판정을 멈추지 않게 한다. 시각이 `until` 을 넘으면 None 을 내고 그친다."""
    try:
        with open(events_path(ledger_path), encoding="utf-8", errors="replace") as fh:
            for raw in fh:
                if time.monotonic() > until:
                    yield None
                    return
                if "\ufffd" in raw:   # 글자가 깨진 줄
                    continue
                try:
                    rec = json.loads(raw)
                except (ValueError, RecursionError):   # 쓰다 끊긴 줄 · 끝없이 겹친 줄
                    continue
                if isinstance(rec, dict) and isinstance(rec.get("ledger"), str) and isinstance(rec.get("contract", ""), str):
                    yield rec
    except OSError:
        return


def _ledger_events(ledger_path: Path):
    """이 원장의 사건만 — 사건 파일은 폴더 단위라 같은 폴더 다른 원장의 사건이 섞인다(`ledger` 칸 = 정규 경로 해시)."""
    key = sha(str(ledger_path))
    return (rec for rec in _event_rows(ledger_path) if rec["ledger"] == key)


def _foreign_checks(ledger_path: Path) -> bool:
    """같은 사건 파일에 이 폴더에 없는 원장(정규 경로 해시)의 check 사건이 있는가 — 폴더째 복사했거나 원장 이름을 바꿨다(F-1221). 해시만 남아 둘은 못 가른다."""
    here = {sha(str(p.resolve())) for p in ledger_path.parent.glob("*.md")} | {sha(str(ledger_path))}
    return any(rec.get("type") == "check" and rec["ledger"] not in here for rec in _event_rows(ledger_path))


TRAP_RE = re.compile(r"""\btrap\s+(?:--\s+)?('[^']*'|"(?:\\.|[^"\\])*"|[A-Za-z_]\w*)\s+(?:[A-Z][A-Z0-9]+|\d+)\b""")
SH_FUNC_RE = re.compile(r"(?<![\w$])([A-Za-z_]\w*)\s*\(\s*\)\s*\{(.*?)[;\n]\s*\}", re.S)   # ponytail: 본문 속 `; }` 에서 끊긴다 — 겹친 중괄호 함수가 나오면 짝을 센다
TRAP_ENV = frozenset(("FZ_IMPL_ROOT", "FZ_WORK_DIR", "HOME", "TMPDIR", "PWD")) | frozenset(   # 부르는 쪽 · 셸이 정하는 값 — 뒤에서야 정하는 이름이 아니다
    "PATH USER LOGNAME SHELL OLDPWD IFS PPID UID EUID RANDOM SECONDS LINENO HOSTNAME OSTYPE PIPESTATUS FUNCNAME EPOCHSECONDS EPOCHREALTIME "
    "BASH BASHPID BASH_COMMAND BASH_LINENO BASH_REMATCH BASH_SOURCE BASH_SUBSHELL BASH_VERSION ZSH_VERSION".split())


def _trap_unset(check: str, env=()) -> list:
    """F-1220 — trap 본문(부르는 함수의 본문까지)이 쓰는데 trap 앞에서도 본문 안에서도 정하지 않은 변수 이름. `env` = 원장이 `ENV:` 로 선언한 이름."""
    out = []
    for m in TRAP_RE.finditer(check):
        funcs, parts = dict(SH_FUNC_RE.findall(check)), [m.group(1).strip("'\"")]
        for part in parts:                         # 부르는 함수가 또 부르는 함수까지 — 한 번 편 함수는 빼서 끝난다
            parts += [funcs.pop(w) for w in re.findall(r"[A-Za-z_]\w*", part) if w in funcs]
        body = "\n".join(parts)
        known = {n for rx in _VAR_DEF_RES for part in (check[:m.start()], body) for n in rx.findall(part)} | TRAP_ENV | set(env)
        out += [n for n in _VAR_REF_RE.findall(body) if n not in known and n not in out]
    return out


def _restamp_label(ledger: Ledger, gid: str, contract: str) -> str:
    return f"재도장 승인 {ledger.path.name}@{sha(str(ledger.path))[:8]} {gid} {contract}"   # 같은 이름 원장 둘을 가른다(F-1105)


def _approved_labels(ids: list) -> tuple:
    """`--approved-by` id 들에서 (승인 라벨 → 답 시각) · 판정 불가 사유. 답이 그 AskUserQuestion 선택지에 있던 값일 때만 센다.

    ⛔ 대조는 `toolUseResult.answers` 의 **값**으로 한다 — 키(질문 문장)는 240자에서 잘린다(F-1063).
    """
    if not ids:
        return {}, None
    sid = os.environ.get(SESSION_ENV, "").strip()
    if not sid:
        return {}, f"세션 id({SESSION_ENV})가 없어 대화록을 찾지 못했다"
    root = Path(os.path.expanduser(os.environ.get(PROJECTS_ENV, "~/.claude/projects")))
    path = next(iter(sorted(root.glob(f"*/{sid}.jsonl"))), None)
    if path is None:
        return {}, "세션 대화록이 없다"
    wanted, options, answered = set(ids), {}, {}
    try:
        with path.open(encoding="utf-8") as fh:
            for raw in fh:
                if "AskUserQuestion" not in raw and "toolUseResult" not in raw:
                    continue
                try:
                    rec = json.loads(raw)
                except ValueError:
                    continue
                msg = rec.get("message") if isinstance(rec, dict) else None
                content = msg.get("content") if isinstance(msg, dict) else None
                for item in content if isinstance(content, list) else []:
                    if not isinstance(item, dict):
                        continue
                    if item.get("type") == "tool_use" and item.get("id") in wanted and item.get("name") == "AskUserQuestion":
                        qs = (item.get("input") or {}).get("questions") or []
                        options[item["id"]] = {o.get("label") for q in qs if isinstance(q, dict)
                                               for o in (q.get("options") or []) if isinstance(o, dict)}
                    elif item.get("type") == "tool_result" and item.get("tool_use_id") in wanted:
                        res = rec.get("toolUseResult")
                        answers = res.get("answers") if isinstance(res, dict) else None
                        if isinstance(answers, dict):
                            answered[item["tool_use_id"]] = (list(answers.values()), str(rec.get("timestamp", "")))
    except OSError as e:
        return {}, f"대화록 읽기 실패 — {e.strerror or e}"
    labels = {}
    for i in ids:
        if i in options and i in answered:
            values, at = answered[i]
            for v in values:
                if isinstance(v, str) and v in options[i]:
                    labels[v] = max(labels.get(v, ""), at)
    return labels, None


def _contract_to_stamp(g: Gate, ledger: Ledger) -> str:
    """이번 확정이 찍을 계약 — PIN 이 있으면 지금 다이제스트를 넣은 사본으로 잰다(PIN 만 바뀌어도 계약이 바뀐다)."""
    if "PIN" in g.attrs:
        d = pin_digest(g, ledger.root)
        if d is None:
            raise LedgerError(f"{g.id}: PIN 루트 변수가 지금 환경에 없어 다이제스트를 계산할 수 없다 — export 뒤 다시 확정")
        t = Gate(g.id, g.title, g.checked, g.line)
        t.attrs, t.impl_root = dict(g.attrs, PIN_DIGEST=d), g.impl_root
        g = t
    return oracle_hash(g, resolve_cwd(g, ledger))


def _sidecar_path(ledger_path: Path) -> Path:
    return ledger_path.with_name(ledger_path.name + APPROVED_SIDECAR_SUFFIX)


def _read_sidecar(ledger_path: Path) -> dict:
    try:
        data = json.loads(_sidecar_path(ledger_path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _field(g: Gate, attr: str) -> str:
    return g.title if attr == "TITLE" else g.attrs.get(attr, "")


def restamp_refusals(ledger: Ledger, wanted, approved_by) -> list:
    """확정이 찍을 계약 ≠ 계약을 단 마지막 실행(FAIL)의 계약인 게이트 중 사용자 표지가 없는 것의 거부 줄(F-1058).

    술어: 이 원장의 사건 중 계약을 단 PASS · FAIL 만 센다(도장 전 실행 · UNRUN 은 빼고 FAIL 뒤 같은 계약 PASS 는 FAIL 을 지운다).
    사건이 없으면 EVIDENCE 강등 표지(`pending; demoted`)와 도장으로 보충한다 — 첫 FAIL 의 `pending` 은 미실행과 구별되지 않는다.
    표지: `--approved-by` 의 AskUserQuestion 답이 거부 줄 라벨(원장 이름 · 게이트 id · 찍을 계약)과 같고 그 선택지에 있었고 FAIL 뒤다.
    - Important: 첫 쓰기(PIN 기록) **전**에 부른다 — 하나라도 남으면 원장 · 사이드카를 쓰지 않는다.
    - Note: 대화록 위조는 막지 않는다 — 모델 착오(자기 재도장)를 막는 장치다.
    """
    events = list(_ledger_events(ledger.path))
    hits = []
    for g in ledger.gates:
        if not g.is_runnable or (wanted is not None and g.id not in wanted):
            continue
        new = _contract_to_stamp(g, ledger)
        last = None
        for rec in events:
            if (rec.get("type") == "check" and rec.get("gate") == g.id and rec.get("contract")
                    and rec.get("result") in ("PASS", "FAIL")):
                last = rec
        if last is not None:
            if last["result"] != "FAIL" or last["contract"] == new:
                continue
            hits.append((g, last["contract"], new, str(last.get("at", ""))))
        elif (g.attrs.get("EVIDENCE", "").strip() == DEMOTED_EVIDENCE and g.attrs.get("APPROVED_ORACLE_HASH")
              and g.attrs["APPROVED_ORACLE_HASH"] != new):
            hits.append((g, g.attrs["APPROVED_ORACLE_HASH"], new, ""))
    if not hits:
        return []
    labels, why = _approved_labels(approved_by or [])
    sidecar = _read_sidecar(ledger.path)
    out = []
    for g, old, new, fail_at in hits:
        label = _restamp_label(ledger, g.id, new)
        at = labels.get(label)
        # 사건 시각은 초 단위라 답 시각도 초까지만 견준다 — 같은 초는 FAIL 뒤로 본다
        if at is not None and at[:19] >= fail_at[:19]:
            continue
        rows = [f"  {g.id}: 계약을 단 마지막 실행이 FAIL 이다(계약 {old}) — 찍을 계약 {new} 가 다르다"]
        before = sidecar.get(old)
        if not isinstance(before, dict):
            rows.append("    바뀌기 전 문언 기록 없음(계약 해시만)")
        else:
            for attr, key in RESTAMP_FIELDS:
                if before.get(key, "") != _field(g, attr):
                    rows += [f"    {attr} 전: {before.get(key, '')}", f"    {attr} 후: {_field(g, attr)}"]
            pins, now = before.get("pins"), dict(pin_parts(g, ledger.root) or [])
            if pins is None and now:
                rows.append("    PIN 의 앞 지문 기록 없음(그 기록이 없던 판이 찍은 도장이다) — PIN 이 바뀌었는지는 모른다")
            for k in sorted(set(pins) | set(now)) if pins is not None else []:
                if pins.get(k) != now.get(k):
                    rows.append(f"    PIN {k}: 전 {str(pins.get(k, '없음'))[:12]} · 후 {str(now.get(k, '없음'))[:12]}")
        if why:
            rows.append(f"    표지 판정 불가 — {why}")
        rows.append(f"    승인 라벨: {label}")
        out.append("\n".join(rows))
    return out


def _write_sidecar(ledger: Ledger, gids) -> None:
    """도장 찍은 게이트의 문언 사본(계약 해시 → 필드)을 덧붙인다 — 다음 재도장 거부 줄이 '바뀌기 전' 으로 읽는다.

    - Warning: 기록 실패는 확정을 되돌리지 않는다 — 경고 한 줄만 낸다(거부 줄이 '기록 없음' 으로 내려갈 뿐이다).
    """
    try:
        data = _read_sidecar(ledger.path)
        for g in ledger.gates:
            h = g.attrs.get("APPROVED_ORACLE_HASH")
            if g.id in gids and h:
                data[h] = {"gate": g.id, **{key: _field(g, attr) for attr, key in RESTAMP_FIELDS}}
                if "PIN" in g.attrs:
                    data[h]["pins"] = dict(pin_parts(g, ledger.root) or [])
        write_atomic(_sidecar_path(ledger.path), json.dumps(data, ensure_ascii=False, indent=1, sort_keys=True) + "\n")
    except (OSError, InfraError) as e:
        print(f"⚠️  확정 문언 사본 기록 실패 — 확정은 그대로다 ({e})", file=sys.stderr)


def _open_review_items(ledger: Ledger) -> list:
    """F-1323 — 계획 검토 결과(`plan/verify-result.md`)가 '미확인 … 실행 필요' 로 남겼는데 이 원장의 게이트 id 도 스크린샷 행도 가리키지 않는 줄."""
    try:
        text = Path(ledger.root, "plan", "verify-result.md").read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return []
    ids = {g.id for g in ledger.gates}
    return [ln.strip()[:160] for ln in text.splitlines() if "미확인" in ln and "실행" in ln and "필요" in ln
            and "스크린샷" not in ln and not ids & set(re.findall(r"[A-Za-z][\w-]*", ln, re.A))]   # re.A — 조사(`G1에서`)는 id 가 아니다


def finalize(ledger: Ledger, only=None, no_baseline=None, approved_by=None) -> int:
    """draft 를 확정 원장으로 만든다 — 실행 게이트마다 `APPROVED_ORACLE_HASH` 를 찍는다.

    ⛔ **이것이 없으면 승인 계약이 존재하지 않았다.** `gate_state` 와 `evaluate` 는
       `APPROVED_ORACLE_HASH` 가 **있을 때만** 대조한다. 발급하는 곳이 없었으므로
       검사 코드는 3곳에 있는데 한 번도 발화하지 않았다 — 011 과 같은 부류다.
       실측(2026-08-25): 승인된 CHECK 를 `echo <기대문자열>` 로 바꿔도 PASS 였다.

    ⛔ 도장은 `verify-gates` 판정을 **반영한 뒤** 찍는다. 찍고 나면 CHECK·EXPECT·CWD·
       TIMEOUT·CRITERION·제목 중 하나라도 바뀌면 실행이 거부된다(재승인 필요).

    ⛔ 삽입 위치는 **매 반복 재로드본에서 다시 찾는다.** 도장 한 줄이 들어갈 때마다
       뒤쪽 게이트의 스팬이 1씩 밀리는데, 루프가 시작 시점의 `Gate` 객체를 계속 내면
       n번째 도장이 (n−1)줄 앞에 박힌다. 벗어나는 조건은 **n > 그 게이트의 속성 수 + 1**
       이고, 그 전까지는 자기 블록 안에 떨어져 조용히 통과한다 — 넘어서는 순간 도장이
       게이트 줄 앞으로 나가 확정본이 자기 파서에 거부된다 (2026-09-02 실측: 실행
       게이트 10개 원장에서 `게이트에 속하지 않은 속성 APPROVED_ORACLE_HASH (line 69)`
       — exit 3).

    헤더 `APPROVED:` 는 "이 원장은 확정본"이라는 표식이다. 없으면 draft 로 보고
    경고만 낸다 — draft 단계에서 도장을 요구하면 순서가 뒤집힌다(Phase 2 평가자가
    볼 CHECK 가 도장보다 먼저 있어야 한다).

    ⛔ `only`(= `--finalize --only <id,…>`)는 **확정 원장 보강**이다(F-334). 사용자 결정으로 확정 뒤 게이트를
       더하거나 고치면 도장 없는 게이트가 생기는데, 헤더를 지우고 전체를 다시 찍는 우회는 **다른 게이트의 변경까지
       재승인**한다. 그래서 지정한 게이트에만 찍고, 나머지 실행 게이트는 도장이 현재 계약과 같을 때만 통과시킨다.

    ⛔ **STATE 는 쓰지 않는다**(`TRANSITIONS` 위 진입 경로). 확정이 planned 를 쓰면 진행 기록이 있는 active 원장을
       다시 확정하는 것만으로 착수 전이 된다 — `active → planned` 의 전제를 우회하는 길이다.
    """
    wanted = None
    if only is not None:
        wanted = {x.strip() for x in only.split(",") if x.strip()}
        if ledger.headers.get("APPROVED", "").strip().lower() != "yes":
            raise LedgerError("`--finalize --only` 는 확정 원장을 보강할 때만 쓴다 — draft 는 `--finalize` 로 전부 도장한다")
        missing = wanted - {g.id for g in ledger.gates}
        if missing:
            raise InfraError(f"--only 에 없는 게이트 id: {', '.join(sorted(missing))}")
        manual = sorted(g.id for g in ledger.gates if g.id in wanted and not g.is_runnable)
        if manual:
            raise LedgerError(f"도장은 실행 게이트에만 찍는다 — manual: {manual}")
        naked = sorted(g.id for g in ledger.gates
                       if g.is_runnable and g.id not in wanted and "APPROVED_ORACLE_HASH" not in g.attrs)
        changed = sorted(g.id for g in ledger.gates
                         if g.is_runnable and g.id not in wanted and "APPROVED_ORACLE_HASH" in g.attrs
                         and g.attrs["APPROVED_ORACLE_HASH"] != oracle_hash(g, resolve_cwd(g, ledger)))
        if naked or changed:
            raise LedgerError(
                f"확정 보강 거부 — --only 밖에 도장 없는 게이트 {naked} · 계약이 바뀐 게이트 {changed}. "
                "바꾼 게이트를 재승인하려면 --only 에 명시한다(다른 게이트를 몰래 재승인하지 않는다)")
    trap = {g.id: v for g in ledger.gates if g.is_runnable and (wanted is None or g.id in wanted) 
            for v in [_trap_unset(g.attrs.get("CHECK", ""), [t.strip() for t in g.attrs.get("ENV", "").split(",")])] if v}
    if trap:
        raise LedgerError("확정 거부 — trap 본문이 트랩 앞에서 정하지 않은 변수를 쓴다: " + " · ".join(f"{k}({', '.join('$' + n for n in v)})" for k, v in trap.items())
                          + " — 대입 전에 사슬이 끊기면 바깥에서 물려받은 같은 이름의 경로를 지운다. 대입을 trap 앞으로 옮기거나, 바깥에서 받는 값이면 `ENV:` 에 적는다(F-1220)")
    if not any(_ledger_events(ledger.path)) and _foreign_checks(ledger.path):
        print("⚠️  이 원장의 사건 0 — 같은 사건 파일에 다른 원장의 실행 기록이 있다(폴더째 복사했거나 원장 이름을 바꿨다). 마지막 실행이 FAIL 인 게이트의 "
              "재도장 라벨을 여기서는 못 볼 수 있다 — 라벨은 진짜 원장(이름을 바꿨으면 앞 이름)에서 승인 없이 불러 본다(F-1221)")
    told, impl = set(), (ledger.headers.get("IMPL_ROOT") or "").strip()
    for g in ledger.gates:
        if g.is_runnable and (wanted is None or g.id in wanted):
            tools = _outside_files(g.attrs.get("CHECK", ""), ledger.root, impl, resolve_cwd(g, ledger))
            for w in check_lints(g.id, g.attrs.get("CHECK", ""), [t for t in tools if t[0] not in told]):
                print(w)
            told |= {p for p, _t in tools}
    try:
        rows, broken = model_rows(ledger), ""
    except InfraError as e:
        rows, broken = {}, str(e)
    for g in model_gates(ledger):
        gap = (broken or model_gap(g, ledger, rows)) if wanted is None or g.id in wanted else ""
        if gap:
            print(f"⚠️  {g.id}: 고친 모형에서 통과를 본 기록이 없다 — {gap}. `--model-probe <고친 모형 트리>` 로 재고, 만들 수 없으면 "
                  f"`--model-unseen <사유> --only {g.id}` 를 남긴다(F-1393)")
    for ln in _open_review_items(ledger):
        print(f"⚠️  계획 검토가 실행해야 안다고 남긴 항목에 게이트도 스크린샷 행도 없다: {ln} — 게이트를 더하고 그 줄에 id 를 적는다(F-1323)")
    # F-779 — A/B 측정으로 결론을 내는 게이트는 승인 때 측정 전 검토(INSTRUMENT_REVIEW)를 선언한다 — 문서 규칙(§5.6)만으로는 순서가 뒤집혔다
    ab = sorted(g.id for g in ledger.gates if g.is_runnable and (wanted is None or g.id in wanted) and "INSTRUMENT_REVIEW" not in g.attrs
                and AB_WORD_RE.search(" ".join((g.title, g.attrs.get("CRITERION", ""), g.attrs.get("CHECK", "")))))
    if ab:
        raise LedgerError(f"확정 거부 — A/B 측정 게이트 {ab} 에 INSTRUMENT_REVIEW 가 없다: 측정 도구의 이종 모델 검토 산출과 첫 측정 산출 glob 을 "
                          "'<검토 파일> before <glob>' 으로 적는다(F-779)")
    # ⛔ 기준선은 전체 확정의 전제다. `--only` 보강은 착수 뒤라 무변경 트리가 없다 — 대조하지 않는다
    required = ledger.headers.get(BASELINE_HEADER) == BASELINE_REQUIRED
    if no_baseline is not None:
        if wanted is not None or not required:
            raise LedgerError("--no-baseline 은 'BASELINE: required' 원장의 전체 확정에만 쓴다")
        if not no_baseline.strip() or "\n" in no_baseline or "\r" in no_baseline:
            raise InfraError("--no-baseline 사유가 비었거나 개행이 있다")
    elif required and wanted is None:
        problems = baseline_problems(ledger)
        if problems:
            raise LedgerError("BASELINE: required 원장 확정 거부 — " + " · ".join(problems))
        print("기준선 대조 일치")
    # F-1058 — FAIL 을 본 게이트의 계약을 바꿔 다시 찍는 것은 사용자 결정이다. 첫 쓰기 전에 대상 전부를 본다
    refused = restamp_refusals(ledger, wanted, approved_by)
    if refused:
        print("⛔ 재도장 거부(F-1058) — 계약을 단 마지막 실행이 FAIL 인 게이트의 계약이 바뀌었다. 바뀐 내용을 사용자에게 보이고 "
              "아래 라벨을 선택지로 묻는다 — 사용자가 그 라벨을 고른 AskUserQuestion 의 tool_use id 를 --approved-by 로 넘긴다 "
              "(원장 · 사이드카 무변경)")
        for block in refused:
            print(block)
        return EXIT_UNMET
    # 핀 다이제스트를 먼저 기록한다 — 도장이 그 기록값을 묶는다(oracle_hash). CAS 는 아래 도장 삽입과 같은 규율
    for gid in [g.id for g in ledger.gates if g.is_runnable and "PIN" in g.attrs and (wanted is None or g.id in wanted)]:
        gate = next(g for g in ledger.gates if g.id == gid)
        d = pin_digest(gate, ledger.root)
        if d is None:
            raise LedgerError(f"{gid}: PIN 루트 변수가 지금 환경에 없어 다이제스트를 계산할 수 없다 — export 뒤 다시 확정")
        rows = ledger_lines(ledger)
        at = gate.attr_lines.get("PIN_DIGEST")
        if at is not None:
            rows[at - 1] = f"  PIN_DIGEST: {d}"
        else:
            rows.insert(max(gate.attr_lines.values()), f"  PIN_DIGEST: {d}")
        if gate_block_hash(load(ledger.path, allow_unstamped=True), gid) != gate_block_hash(ledger, gid):
            raise LedgerError(f"{gid}: 확정 중 이 게이트가 변경됨 — stale 핀 기록을 거부한다 (CAS 충돌)")
        write_atomic(ledger.path, "\n".join(rows))
        ledger = load(ledger.path, allow_unstamped=True)
    lines = ledger_lines(ledger)
    gate_ids = [g.id for g in ledger.gates]
    stamped, skipped, kept = 0, 0, 0
    for gid in gate_ids:
        # ⛔ 재로드본에서 id 로 다시 찾는다 — 옛 `Gate` 객체의 `attr_lines` 는 앞선
        #    삽입만큼 낡아 있어 도장이 남의 줄에 박힌다.
        gate = next((g for g in ledger.gates if g.id == gid), None)
        if gate is None:
            raise LedgerError(f"{gid}: 확정 중 게이트가 사라졌다 — 도장 위치를 정할 수 없다")
        if not gate.is_runnable:
            skipped += 1
            continue
        if wanted is not None and gid not in wanted:
            kept += 1                 # 도장 대조는 위에서 끝났다 — 건드리지 않는다
            continue
        cwd = resolve_cwd(gate, ledger)
        h = oracle_hash(gate, cwd)
        existing = gate.attr_lines.get("APPROVED_ORACLE_HASH")
        if existing is not None:
            lines[existing - 1] = f"  APPROVED_ORACLE_HASH: {h}"
        else:
            # ⛔ CAS — 다른 쓰기 경로는 전부 블록 해시를 대조하는데 여기만 밖에 있었다.
            #    단일 writer 가정으로 덮이지만 "가정으로 보호된다"와 "규율 밖에 있다"는 다르다.
            baseline = gate_block_hash(ledger, gate.id)
            anchor = max(gate.attr_lines.values())
            lines.insert(anchor, f"  APPROVED_ORACLE_HASH: {h}")
            # 삽입으로 뒤쪽 게이트의 스팬이 밀리므로 매 게이트마다 재파싱한다.
            fresh = load(ledger.path, allow_unstamped=True)   # 보강 중엔 아직 안 찍은 지정 게이트가 남는다
            if gate_block_hash(fresh, gate.id) != baseline:
                raise LedgerError(
                    f"{gate.id}: 확정 중 이 게이트가 변경됨 — stale 도장을 거부한다 (CAS 충돌)")
            write_atomic(ledger.path, "\n".join(lines))
            ledger = load(ledger.path, allow_unstamped=True)
            lines = ledger_lines(ledger)
        stamped += 1

    text = "\n".join(lines)
    if "\nAPPROVED:" not in text and not text.startswith("APPROVED:"):
        out, done = [], False
        for raw in text.split("\n"):
            out.append(raw)
            if not done and raw.startswith("STATE:"):
                out.append("APPROVED: yes")
                done = True
        if not done:
            raise LedgerError("STATE 헤더를 찾지 못해 APPROVED 를 넣을 수 없다")
        text = "\n".join(out)
    if no_baseline is not None:
        rows = text.split("\n")
        # ⛔ 헤더는 파서와 같은 규칙(HEADER_RE + strip)으로 찾는다 — 좁은 정규식은 `BASELINE:  required` 를 놓쳐 StopIteration(exit 1)
        hit = next((i for i, raw in enumerate(rows) for m in [HEADER_RE.match(raw)]
                    if m and m.group(1) == BASELINE_HEADER and m.group(2).strip() == BASELINE_REQUIRED), None)
        if hit is None:
            raise LedgerError(f"{BASELINE_HEADER}: {BASELINE_REQUIRED} 헤더 줄을 찾지 못했다 — 기준선 생략을 기록할 수 없다")
        rows[hit] = f"{BASELINE_HEADER}: {BASELINE_SKIPPED} — {no_baseline.strip()}"
        text = "\n".join(rows)
        print(f"기준선 생략 기록: {no_baseline.strip()}")
    write_atomic(ledger.path, text)
    fresh = load(ledger.path)  # 확정본이 자기 계약을 만족하는지 파서가 판정한다
    _write_sidecar(fresh, {g.id for g in fresh.gates if g.is_runnable and (wanted is None or g.id in wanted)})
    # F-1046 — [x] · 통과 증거(exit 0)가 있는데 지금 계약으로 서명이 맞지 않는 게이트는 계약을 고친 뒤 재도장한 것이다 — 증거가 지금
    #    계약을 재지 않았다. '승인 도장 N개' 로만 끝내면 Step 경계 검사(--only)에서 보이지 않는다 — 다시 돌릴 id 를 함께 낸다
    rerun = [g.id for g in fresh.gates if g.is_runnable and (wanted is None or g.id in wanted) and g.checked
             and parse_evidence(g.attrs.get("EVIDENCE", "")).get("exit") == "0" and gate_state(g, fresh) != "met"]
    # 확정도 원장을 바꾼다 — 세션 표지(session)를 남겨 종료 훅이 이 세션이 이어 쓴 원장을 남의 원장으로 빼지 않게 한다(F-890).
    #    통계(첫 시도 · 강등)는 check · demote 만 센다 — finalize 줄은 표지일 뿐이다
    append_events(ledger.path, [("finalize", {})])
    if wanted is not None:
        print(f"확정 보강: 게이트 {stamped}개({', '.join(sorted(wanted))})에 승인 도장 · "
              f"나머지 실행 게이트 {kept}개는 도장 대조 일치")
    else:
        print(f"확정: 실행 게이트 {stamped}개에 승인 도장, manual {skipped}개 제외")
    if rerun:
        print(f"⚠️  재실행 필요 — 통과 증거가 지금 계약에 서명돼 있지 않다(계약을 고친 뒤 재도장): {' · '.join(rerun)} "
              f"→ `--only {','.join(rerun)}` (F-1046)")
    return EXIT_OK


# ── --set-state (STATE 전이) ────────────────────────────────────────────
def set_state(ledger: Ledger, target: str) -> int:
    """STATE 를 전이한다 — `TRANSITIONS` 의 간선과 그 전제로만.

    ⛔ **전진은 조건부, 역행은 자유.** 전진(active → ready_for_review → closed)은
       "이만큼 끝났다"는 주장이므로 증명이 필요하고, 역행은 "다시 열겠다"라 증명이 없어도 된다.
       역행을 막으면 재작업이 막힌다.

    ⛔ **planned(승인·미착수)는 역행의 예외다.** `active → planned` 는 '다시 열겠다' 가 아니라 '아직 시작하지
       않았다' 는 주장이고, 그 상태는 Stop hook 판정(`--status`)에서 no-op 이다 — 증명 없이 허용하면 진행 기록이
       있는 원장을 미착수로 되돌려 차단을 피한다. 그래서 전제(승인 · 진행 기록 0)를 둔다. `planned → active`
       (착수)는 완료 주장이 아니라 증명이 필요 없다.

    ⛔ 전진 판정은 **기록된 증거**로 한다(CHECK 미실행). 전이마다 전체 재실행은 비싸고,
       fz-code 가 Step 마다 게이트를 돌렸으므로 증거가 최신이다. 증거가 낡았다고 의심되면
       `--reverify` 를 먼저 돌리는 것이 호출자 책임이다.
    """
    rel = RELEASED_RE.match(target)
    if target not in STATE_VALUES and not rel:
        raise InfraError(f"STATE 는 {'/'.join(STATE_VALUES)} · 'released <tag>' 중 하나 — 받은 값 {target!r}")
    line_value, target = target, (RELEASED if rel else target)

    # ⛔ 판정은 **디스크 최신본**으로 한다. 인자로 받은 ledger 는 호출 전 파스라
    #    그 사이 편집된 내용을 반영하지 못한다 (2026-08-24 실측: 파스 후 게이트를 unmet 으로
    #    바꿔도 set_state 가 0 을 반환하고 ready_for_review 를 썼다).
    fresh = load(ledger.path)
    current = fresh.state
    if current == target:
        print(f"STATE 이미 {target}")
        return EXIT_OK

    edge = TRANSITIONS.get((current, target))
    if edge is None:
        if current in STATES and target in STATES and STATES.index(target) > STATES.index(current):
            # ⛔ 인접 단계만 전진한다. active → closed 직행은 fz-review 재검증을 통째로 건너뛴다.
            print(f"⛔ {current} → {target} 거부: 인접 단계만 전진 가능 "
                  f"(다음 단계는 {STATES[STATES.index(current) + 1]})", file=sys.stderr)
            print("REJECT: non-adjacent-transition")   # self-test 관측용 — 축 구분
        else:
            reachable = sorted(t for (c, t) in TRANSITIONS if c == current)
            print(f"⛔ {current} → {target} 거부: 전이표에 없는 간선 ({current} 에서 갈 수 있는 곳: "
                  f"{', '.join(reachable)})", file=sys.stderr)
            print("REJECT: no-edge")                   # self-test 관측용 — 축 구분
        return EXIT_UNMET
    premise, arrow = edge

    if premise in ("all-met", "all-met-none-deferred"):
        unmet = [g.id for g in fresh.gates if gate_state(g, fresh) == "unmet"]
        if unmet:
            print(f"⛔ {current} → {target} 거부: 미충족 게이트 {len(unmet)}개 — {', '.join(unmet)}",
                  file=sys.stderr)
            print("REJECT: unmet-gates")               # self-test 관측용 — 축 구분
            print("   (증거가 낡았으면 --reverify 후 재시도)", file=sys.stderr)
            return EXIT_UNMET
    if premise == "all-met-none-deferred":
        waiting = [g.id for g in fresh.gates if gate_state(g, fresh) == "deferred"]
        if waiting:
            # ⛔ 미룸은 예정이다 — 닫으면 뒤 릴리즈의 수용 기준이 기록 없이 사라진다
            print(f"⛔ {current} → {target} 거부: 미룬 게이트 {len(waiting)}개 — {', '.join(waiting)} "
                  "(그 릴리즈를 마치거나 ABANDON 한다)", file=sys.stderr)
            print("REJECT: deferred-gates")             # self-test 관측용 — 축 구분
            return EXIT_UNMET
    if premise == "approved-no-work":
        refusal = planned_refusal(fresh)
        if refusal is not None:
            print(f"⛔ {current} → {target} 거부: {refusal[1]} — 착수 전으로 되돌릴 수 없다", file=sys.stderr)
            print(f"REJECT: {refusal[0]}")              # self-test 관측용 — 축 구분
            return EXIT_UNMET

    text = fresh.path.read_text(encoding="utf-8")
    baseline = sha(text)
    lines, out, done = text.split("\n"), [], False
    for raw in lines:
        if not done and raw.startswith("STATE:"):
            out.append(f"STATE: {line_value}")
            done = True
            continue
        out.append(raw)
    if not done:
        raise LedgerError("STATE 헤더를 찾지 못했다")
    if sha(ledger.path.read_text(encoding="utf-8")) != baseline:
        raise LedgerError("전이 중 원장이 변경됨 (CAS 충돌)")
    write_atomic(ledger.path, "\n".join(out))
    print(f"STATE: {current} {arrow} {target}")
    append_events(ledger.path, [("state", {"from": current, "to": target})])   # 원장 STATE 줄에는 시각이 없다
    return EXIT_OK


# ── CLI ─────────────────────────────────────────────────────────────────
def _dispatch(argv, quiet: bool = False) -> int:
    parser = argparse.ArgumentParser(
        prog="gate_check.py",
        description="fz 완료 게이트 판정기 (exit 0=충족 1=미충족 2=인프라 3=원장오류)")
    parser.add_argument("ledger", nargs="?", help="원장 경로")
    parser.add_argument("--status", action="store_true", help="파싱만 — CHECK 미실행")
    parser.add_argument("--reverify", action="store_true",
                        help="이미 충족된 게이트까지 재실행 (강등 가능)")
    parser.add_argument("--confirm", metavar="GATE_ID", help="MANUAL 게이트 사용자 확인")
    parser.add_argument("--set-state", metavar="STATE",
                        help="STATE 전이 (planned|active|ready_for_review|closed). 전진은 전 게이트 충족 시만 · "
                             "active→planned 는 승인 + 진행 기록 0 일 때만 · planned→active 는 증명 불요")
    parser.add_argument("--self-test", nargs="?", const="", metavar="ID,…", help="매니페스트 fixture 실행 — 이름을 대면 그 사례만")
    parser.add_argument("--from-plan", metavar="PLAN_JSON",
                        help="plan steps[] 를 원장으로 변환 (--root, --out 필수)")
    parser.add_argument("--root", metavar="DIR", help="--from-plan 의 WORK_DIR (realpath 로 정규화)")
    parser.add_argument("--out", metavar="FILE", help="--from-plan 의 출력 원장 경로 · --verify-scope 의 부분 원장 경로")
    parser.add_argument("--impl-root", metavar="DIR",
                        help="--from-plan 의 구현 트리 — 원장 헤더 IMPL_ROOT 로 남기고 CHECK 실행 때 FZ_IMPL_ROOT 로 넣는다"
                             "(환경에 이미 있으면 환경 우선 · F-347)")
    parser.add_argument("--discover", metavar="DIR",
                        help="DIR 하위 확정 원장을 찾아 상태 요약 (health-check 용). 미충족은 exit 0 + 건수 · 계약 위반만 exit 3)")
    parser.add_argument("--cross-session", action="store_true",
                        help="승인 도장·증거 서명의 환경 안정성 검사 (self-test 용)")
    parser.add_argument("--oracle-fields", action="store_true",
                        help="oracle_hash 가 승인 계약 필드 전부에 민감한지 검사 (self-test 용)")
    parser.add_argument("--finalize", action="store_true",
                        help="draft 확정 — 실행 게이트마다 APPROVED_ORACLE_HASH 도장 + APPROVED 헤더")
    parser.add_argument("--approved-by", metavar="TOOL_USE_ID", action="append",
                        help="--finalize 재도장 표지 — 사용자가 거부 줄의 승인 라벨을 고른 AskUserQuestion 의 tool_use id (반복 가능 · F-1058)")
    parser.add_argument("--verdict-check", metavar="RESPONSE_JSON",
                        help="verify-gates 응답이 원장을 전수 판정했는지 대조 (게이트 수·id 집합·summary 합계)")
    parser.add_argument("--affected-by", metavar="FILES",
                        help="쉼표로 구분한 바뀐 파일 — 그 경로 · basename(.py 는 import 모듈 이름도) 을 CHECK · CRITERION · PIN 에 담은 충족 게이트 id (읽기 전용 · F-349 · F-552)")
    parser.add_argument("--record", metavar="RECORD_JSON",
                        help="--verdict-check 통과 응답의 accept 게이트 계약을 검증 기록에 병합한다 — --prompt-file 에 원장 본문이 "
                             "글자 그대로 있을 때만(F-826)")
    parser.add_argument("--prompt-file", metavar="PROMPT", help="--record 의 verify-gates 프롬프트 파일")
    parser.add_argument("--verify-scope", action="store_true",
                        help="verify-gates 에 다시 실을 게이트만 골라 부분 원장(--out)을 쓴다 — 검증 기록 없음 · 기록 ≠ 지금 · "
                             "PIN 내용 변화 · 자기 Step 밖 바뀐 파일이 닿은 게이트 (원장 무변경 · F-826)")
    parser.add_argument("--steps", metavar="STEPS_JSON", help="--verify-scope 의 계획 steps — 게이트와 같은 id 의 files 가 자기 Step 파일이다")
    parser.add_argument("--changed-files", metavar="LIST",
                        help="--verify-scope 의 바뀐 파일 목록(한 줄에 구현 트리 기준 경로 하나) — 읽지 못하면 전부 고른다")
    parser.add_argument("--verified", metavar="RECORD_JSON", help="--verify-scope 가 읽는 검증 기록(--verdict-check --record 가 쓴다)")
    parser.add_argument("--criterion-drift", metavar="PHRASES_FILE",
                        help="옛 오라클 문구 파일(한 줄 하나) — CRITERION 에 남은 게이트를 재도장 후보로 낸다 (읽기 전용 · F-568)")
    parser.add_argument("--scenario-check", metavar="OBSERVED",
                        help="위치 인자의 시나리오 manifest(JSON) ↔ 검사기 관측 파일(`SCENARIO <id> <산출 파일>` 줄) 대조(F-526)")
    parser.add_argument("--manifest-sha", metavar="SHA", help="--scenario-check 의 승인 manifest sha256 앞 12자")
    parser.add_argument("--only", metavar="IDS",
                        help="쉼표로 구분한 게이트 id 만 판정 (fz-code 의 Step 단위 실행)")
    parser.add_argument("--budget", type=float, default=None,
                        help="총 실행 예산(초). 미지정 시 max(이번 실행 대상 게이트 TIMEOUT 합, 960)")
    parser.add_argument("--baseline-probe", action="store_true",
                        help="승인 전 기준선 — SIDE_EFFECTS none|tmp 게이트를 무변경 트리에서 1회 돌려 <원장>.baseline.json 에 남긴다 "
                             "(원장 무변경 · 허용 밖 PASS = exit 1)")
    parser.add_argument("--model-probe", metavar="DIR",
                        help="확정 전 — PIN 에 판정 스크립트를 가진 게이트(--only 면 그 id)를 고친 모형 트리에서 돌려 <원장>.model.json 에 남긴다 (F-1393)")
    parser.add_argument("--model-unseen", metavar="REASON", help="모형을 만들 수 없는 게이트의 사유를 <원장>.model.json 에 남긴다 (--only 필수)")
    parser.add_argument("--allow-pass", metavar="IDS", help="--baseline-probe 에서 무변경 PASS 를 허용할 게이트 id (쉼표)")
    parser.add_argument("--no-baseline", metavar="REASON",
                        help="--finalize 에서 기준선을 잴 수 없을 때 사유 — 'BASELINE: skipped — 사유' 를 남긴다")

    try:
        opt = parser.parse_args(argv)
    except SystemExit as e:
        # ⛔ argparse 는 --help 에서도 SystemExit 를 던진다(코드 0). 이걸 INFRA 로 뭉개면
        #    `--help` 가 exit 2 가 되어 문서가 가리키는 "문법 SSOT" 진입로가 실패로 보인다.
        return EXIT_OK if e.code == 0 else EXIT_INFRA

    # ⛔ 어느 모드보다 먼저 본다 — 원장을 쓰는 모드(--from-plan · --finalize …)가 먼저 돌고 모형 옵션이 말없이 버려지지 않는다
    if (opt.model_probe, opt.model_unseen) != (None, None):
        extra = [k for k, v in vars(opt).items() if v not in (None, False) and k not in ("ledger", "only", "budget", "model_probe")]
        if extra != ([] if opt.model_unseen is None else ["model_unseen"]) or None not in (opt.model_probe, opt.model_unseen):
            print("⛔ --model-probe 와 --model-unseen 은 각각 단독 모드다", file=sys.stderr)
            return EXIT_INFRA
    if opt.self_test is not None:
        return self_test(opt.self_test)
    # ⛔ ledger 위치 인자 요구보다 **먼저** — discover 는 디렉토리를 받는다
    if opt.discover:
        return discover(opt.discover)
    if opt.scenario_check:
        if not opt.ledger:
            print("⛔ --scenario-check 는 위치 인자로 시나리오 manifest 를 받는다", file=sys.stderr)
            return EXIT_INFRA
        return scenario_check(Path(opt.ledger), opt.scenario_check, opt.manifest_sha or "")
    if opt.from_plan:
        if not opt.root or not opt.out:
            print("⛔ --from-plan 은 --root 와 --out 이 필요하다", file=sys.stderr)
            return EXIT_INFRA
        saved = sys.stdout
        if quiet:
            sys.stdout = open(os.devnull, "w")
        try:
            return from_plan(Path(opt.from_plan), opt.root, Path(opt.out), opt.impl_root or "")
        except LedgerError as e:
            print(f"INVALID LEDGER: {e}", file=sys.stderr)
            return EXIT_INVALID
        except InfraError as e:
            print(f"INFRA: {e}", file=sys.stderr)
            return EXIT_INFRA
        except OSError as e:
            print(f"INFRA: 파일시스템 오류 — {e}", file=sys.stderr)
            return EXIT_INFRA
        finally:
            if quiet:
                sys.stdout.close()
                sys.stdout = saved
    if opt.status and opt.reverify:
        print("⛔ --status 와 --reverify 는 함께 쓸 수 없다", file=sys.stderr)
        return EXIT_INFRA
    if not opt.ledger:
        print("⛔ 원장 경로가 필요하다", file=sys.stderr)
        return EXIT_INFRA
    # ⛔ 짝 없는 옵션을 조용히 무시하지 않는다 — 무시하면 사용자는 적용됐다고 읽는다
    if opt.baseline_probe and (opt.finalize or opt.reverify or opt.status or opt.confirm or opt.set_state):
        print("⛔ --baseline-probe 는 단독 모드다 — 다른 판정 · 쓰기 옵션과 함께 쓸 수 없다", file=sys.stderr)
        return EXIT_INFRA
    if opt.allow_pass is not None and not opt.baseline_probe:
        print("⛔ --allow-pass 는 --baseline-probe 와 함께만 쓴다", file=sys.stderr)
        return EXIT_INFRA
    if opt.no_baseline is not None and not opt.finalize:
        print("⛔ --no-baseline 은 --finalize 와 함께만 쓴다", file=sys.stderr)
        return EXIT_INFRA
    if opt.impl_root is not None:
        print("⛔ --impl-root 는 --from-plan 과 함께만 쓴다 — 실행 원장은 헤더 IMPL_ROOT 를 읽는다", file=sys.stderr)
        return EXIT_INFRA
    if (opt.record is None) != (opt.prompt_file is None) or (opt.record is not None and not opt.verdict_check):
        print("⛔ --record 와 --prompt-file 은 --verdict-check 와 함께 둘 다 쓴다(F-826)", file=sys.stderr)
        return EXIT_INFRA
    if (opt.steps or opt.changed_files or opt.verified) and not opt.verify_scope:
        print("⛔ --steps · --changed-files · --verified 는 --verify-scope 와 함께만 쓴다", file=sys.stderr)
        return EXIT_INFRA
    if opt.verify_scope and (not opt.out or opt.finalize or opt.reverify or opt.status or opt.confirm or opt.set_state
                             or opt.verdict_check or opt.only or opt.baseline_probe):
        print("⛔ --verify-scope 는 --out(부분 원장)이 필요한 단독 모드다 — 판정 · 쓰기 옵션과 함께 쓸 수 없다", file=sys.stderr)
        return EXIT_INFRA
    name_warn = ledger_name_warning(Path(opt.ledger))
    if name_warn:
        print(name_warn, file=sys.stderr)

    stdout = sys.stdout
    if quiet:
        sys.stdout = open(os.devnull, "w")
    try:
        ledger = load(Path(opt.ledger).resolve(), allow_unstamped=bool(opt.finalize and opt.only))
        if opt.cross_session:
            return cross_session(ledger)
        if opt.oracle_fields:
            return oracle_fields(ledger)
        if opt.baseline_probe:
            return baseline_probe(ledger, opt.allow_pass,
                                  opt.budget if opt.budget is not None else default_budget(ledger), opt.only)
        if opt.model_probe is not None or opt.model_unseen is not None:
            return model_probe(ledger, opt.model_probe, opt.model_unseen, opt.only, opt.budget if opt.budget is not None else default_budget(ledger, opt.only))
        if opt.verify_scope:
            return verify_scope(ledger, opt.steps, opt.changed_files, opt.verified, opt.out)
        if opt.finalize:
            return finalize(ledger, opt.only, opt.no_baseline, opt.approved_by)
        if opt.verdict_check:
            if opt.record:
                return verdict_record(ledger, opt.verdict_check, opt.record, opt.prompt_file)
            return verdict_check(ledger, opt.verdict_check)
        if opt.affected_by:
            return affected_by(ledger, opt.affected_by)
        if opt.criterion_drift:
            return criterion_drift(ledger, opt.criterion_drift)
        if opt.confirm:
            return confirm(ledger, opt.confirm)
        if opt.set_state:
            return set_state(ledger, opt.set_state)
        mode = "status" if opt.status else ("reverify" if opt.reverify else "run")
        budget = opt.budget if opt.budget is not None else default_budget(ledger, opt.only)
        with _running_mark(ledger.path) if mode != "status" else contextlib.nullcontext():
            return evaluate(ledger, mode, budget, opt.only)
    except LedgerError as e:
        print(f"INVALID LEDGER: {e}", file=sys.stderr)
        return EXIT_INVALID
    except InfraError as e:
        print(f"INFRA: {e}", file=sys.stderr)
        return EXIT_INFRA
    except OSError as e:
        # ⛔ mkstemp·fsync·replace·재읽기의 OSError 가 traceback 으로 새면 exit 1 이 되어
        #    "미충족(차단)"으로 오독된다. 읽기전용·디스크풀은 판정 실패가 아니라 인프라다.
        print(f"INFRA: 파일시스템 오류 — {e}", file=sys.stderr)
        return EXIT_INFRA
    finally:
        if quiet:
            sys.stdout.close()
            sys.stdout = stdout


VERDICT_VALUES = ("accept", "revise", "demote_to_manual")
VERDICT_FIELDS = ("id", "title", "kind", "measurement_fit", "noninteractive",
                  "rerunnable", "determinism", "side_effects", "verdict", "reason")
POST_PROCEDURE_VALUES = ("holds", "breaks", "unknown")   # 원장 머리 RELEASE_PROCEDURE 가 있을 때 요구한다(F-390) — n/a 는 그때 거부


ORACLE_FIELD_PROBES = (
    ("CHECK", "echo tampered"),
    ("EXPECT", "tampered"),
    ("CRITERION", "완전히 다른 합격 조건"),
    ("TIMEOUT", "999"),
    ("SIDE_EFFECTS", "writes — 승인 뒤 바꾼 선언"),
    ("PIN", "probe/other-table.txt"),
    ("PIN_DIGEST", "000000000000"),
    ("ONCE", "승인 뒤 더한 1회성 선언"),
    ("INSTRUMENT_REVIEW", "probe/review.md before probe/runs/*"),
)


def cross_session(ledger: Ledger) -> int:
    """승인 도장과 증거 서명이 **환경 변화에 안정한지** 검사한다.

    ⛔ 이 축은 원장 fixture 로 볼 수 없다 — 한 프로세스 안에서 환경을 바꿔야 한다.

    ⛔ **왜 필요한가.** `oracle_hash` 에 `SHELL`·`PATH` 가 들어 있으면 fz-plan 이 세션 A 에서
       도장을 찍고 fz-code 가 세션 B 에서 실행할 때 exit 3(차단)이 된다. 메시지는
       "승인 후 oracle 이 바뀌었다"라며 원인을 잘못 지목한다. 별 세션인 것은 예외가 아니라
       설계된 흐름이다(compact · 다음 날 · 다른 터미널 · direnv/nvm shim).
       증거 서명도 같은 병을 앓아 통과한 게이트가 unmet 으로 읽혔다.
    """
    gate = ledger.gates[0]
    cwd = resolve_cwd(gate, ledger)
    saved = {k: os.environ.get(k) for k in ("PATH", "SHELL")}
    try:
        base_oracle = oracle_hash(gate, cwd)
        base_env = env_fingerprint()
        os.environ["PATH"] = "/usr/bin:/bin"
        os.environ["SHELL"] = "/bin/bash"
        moved_oracle = oracle_hash(gate, cwd)
        moved_env = env_fingerprint()
    finally:
        for k, v in saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v

    bad = []
    if base_oracle != moved_oracle:
        bad.append("oracle_hash 가 환경에 흔들린다 — 승인 도장이 cross-session 에서 깨진다")
    if base_env == moved_env:
        bad.append("env_fingerprint 가 환경을 반영하지 않는다 — provenance 축이 죽었다")
    # F-629 — 같은 PATH 에서 claude CLI 판만 바뀌어도 증거 지문이 바뀌어야 한다(가짜 claude 두 판)
    saved_path = os.environ.get("PATH", "")
    with tempfile.TemporaryDirectory() as td:
        fake = os.path.join(td, "claude")
        os.environ["PATH"] = td + os.pathsep + saved_path
        try:
            fps = []
            for ver in ("1.0.0 (Claude Code)", "2.0.0 (Claude Code)"):
                with open(fake, "w") as fh:
                    fh.write(f"#!/bin/sh\necho '{ver}'\n")
                os.chmod(fake, 0o755)
                _CLI_CACHE.clear()
                fps.append(env_fingerprint())
        finally:
            os.environ["PATH"] = saved_path
            _CLI_CACHE.clear()
    if fps[0] == fps[1]:
        bad.append("env_fingerprint 가 claude CLI 판을 반영하지 않는다 — CLI 로 재는 게이트의 결과 변화를 트리 탓으로 읽는다(F-629)")
    print("CROSS_SESSION:" + ("OK" if not bad else ";".join(bad)))
    return EXIT_UNMET if bad else EXIT_OK


def oracle_fields(ledger: Ledger) -> int:
    """`oracle_hash` 가 승인 계약에 필요한 필드 전부에 민감한지 검사한다.

    ⛔ **fixture 로는 이 축을 관측할 수 없다.** `oracle_hash` 는 `path_fingerprint()` 와
       `SHELL` 을 포함하므로 머신마다 값이 달라, 정적 원장에 유효한
       `APPROVED_ORACLE_HASH` 를 넣어 둘 수 없다. 그래서 순수 함수 대조로 본다.

    한 필드라도 무감각하면 그 필드는 승인 후 자유롭게 바꿀 수 있다 —
    `CRITERION` 이 빠져 있었다면 "무엇을 재는가"를 바꿔도 도장이 유효하다.
    """
    gate = ledger.gates[0]
    cwd = resolve_cwd(gate, ledger)
    base = oracle_hash(gate, cwd)
    numb = []
    for field, newval in ORACLE_FIELD_PROBES:
        saved = gate.attrs.get(field)
        gate.attrs[field] = newval
        if oracle_hash(gate, cwd) == base:
            numb.append(field)
        if saved is None:
            gate.attrs.pop(field, None)
        else:
            gate.attrs[field] = saved
    saved_title = gate.title
    gate.title = "완전히 다른 제목"
    if oracle_hash(gate, cwd) == base:
        numb.append("title")
    gate.title = saved_title

    print("ORACLE_INSENSITIVE:" + (",".join(numb) if numb else "none"))
    return EXIT_UNMET if numb else EXIT_OK


def discover(root_dir: str) -> int:
    """`root_dir` 하위 확정 원장을 찾아 상태를 요약한다 — health-check 용.

    ⛔ **미충족은 실패가 아니다.** 작업 중 원장이 미충족인 것은 정상 상태이고,
       exit 에 반영하면 원장 있는 모든 세션에서 `/fz-manage check` 가 빨개져 사람이
       health-check 를 안 돌리게 된다. `lint_doc_freshness` 선례와 같다 —
       findings 가 있어도 exit 0 이고 **건수만** 보고한다.

    ⛔ **원장 계약 위반(exit 3)은 실패다.** fz 가 만든 원장이 자기 계약을 어긴 것은
       plugin 자산 결함이고, 그것이 health-check 의 관심사다.

    이것이 차단 항목이 없는 머신의 유일한 노출 경로다 — 배선 1~3 은 SKILL.md 산문이라
    건너뛰어도 신호가 없고, `FZ_GATES_TRACE` 는 환경변수 opt-in 이다.

    ⛔ 발견한 원장을 **자르지 않고** 전부 파싱한다(F-378 — CHECK 를 돌리지 않아 수가 많아도 싸다). 읽지 못한 원장은
       요약의 `미판정 N` 으로 센다 — 종료 코드는 그대로다(미판정도 미충족처럼 실패가 아니다. hook 의 exit 2 는 차단이고
       health-check 는 exit 2 를 '탐색 실행 불가' 로 센다).

    ⛔ **탐색 루트가 디렉터리가 아니면 exit 2(INFRA)다** — 탐색을 못 한 것을 '원장 0건 (게이트 미사용)' 으로 보고하지 않는다.
       원장을 환경 변수로 지정했으면 루트를 쓰지 않으므로 확인하지 않는다. 확인은 여기 둔다 — `find_ledgers` 는 Stop 훅도 쓴다.
    """
    env_ledgers = os.environ.get(LEDGER_ENV, "")
    if not env_ledgers and not Path(root_dir).is_dir():
        print(f"INFRA: 탐색 루트 없음 — {root_dir} (디렉터리가 아니다 · ⛔ 게이트 미사용 아님)", file=sys.stderr)
        return EXIT_INFRA
    ledgers, note = find_ledgers(root_dir, env_ledgers)
    if not ledgers:
        print(note or "원장 0건 (게이트 미사용)")
        return EXIT_OK

    met_n, planned_n, unmet_n, invalid, undecided = 0, 0, 0, [], 0
    for path in ledgers:
        try:
            led = load(path)
        except LedgerError as e:
            invalid.append(f"{path}: {e}")
            continue
        except InfraError as e:
            # ⛔ 읽지 못한 원장도 요약 수에 든다 — 빠지면 '원장 N건' 과 내역 합이 어긋난 채 말이 없다(F-378 과 같은 축)
            undecided += 1
            print(f"⚠️  {path}: {e}", file=sys.stderr)
            continue
        if led.state == "closed":
            met_n += 1
            continue
        # ⛔ 착수 전 원장은 미충족으로 세지 않되 **숨기지도 않는다** — 자기 선언 상태라 수를 늘 보인다.
        #    전제가 깨진 planned(planned_refusal)는 아래에서 active 처럼 센다(evaluate 와 같은 규칙)
        if led.state == PLANNED and planned_refusal(led) is None:
            planned_n += 1
            print(f"  착수 전 {path}")
            continue
        bad, drifted = [], []
        for g in led.gates:
            st = gate_state(g, led)
            if st == "unmet":
                bad.append(g.id)
            elif tool_drift(g, led, st):
                bad.append(g.id)
                drifted.append(g.id)                # 기록은 met 인데 선언 도구가 없다(F-291) — --status 와 같은 판정
        if drifted:
            print(f"  드리프트 {path} — {drifted}")
        if bad:
            unmet_n += 1
            print(f"  미충족 {path} — {bad}")
        else:
            met_n += 1

    for line in invalid:
        print(f"⛔ 계약 위반 {line}", file=sys.stderr)
    summary = (f"원장 {len(ledgers)}건 (충족·closed {met_n} · 착수 전 {planned_n} · 미충족 {unmet_n} · "
               f"계약위반 {len(invalid)} · 미판정 {undecided})")
    if note:
        summary += f" · {note}"
    print(summary)
    return EXIT_INVALID if invalid else EXIT_OK


def verdict_check(ledger: Ledger, response_path: str, raw: bytes = None) -> int:
    """`verify-gates` 응답이 **현재** 원장을 전수 판정했는지 대조한다.

    ⛔ **스키마만으로는 보장되지 않는다.** `gpt_gate_verdict_schema` 는
    `gates: []`(빈 배열)·중복 id·원장에 없는 id·거짓 `summary` 합계를 전부 통과시킨다.
    누락은 미판정이며 통과가 아니므로 호출자가 대조해야 한다.

    ⛔ 이 대조를 산문 지시로 두지 않는 이유 — 이 계층이 없애려는 것이 바로
    "문서에 적힌 대조"다. 눈으로 하는 확인은 건너뛰어도 신호가 없다.

    ⛔ **id 집합만 보면 stale 응답이 통과한다.** 원장의 제목·kind 가 바뀌어도 id 는
    그대로이므로, 옛 oracle 을 보고 낸 판정이 새 oracle 에 붙는다. `(id, title, kind)`
    삼중으로 묶는다 — 응답이 그 두 필드를 required 로 담으므로 추가 비용이 없다.

    ⛔ **summary 는 배열에서 재계산해 비교한다.** 응답이 스스로 신고한 수치를 믿으면
    보고가 거짓이 될 수 있고, 음수끼리 상쇄해 합계만 맞추는 것도 가능하다.
    """
    try:   # raw = 호출자가 이미 읽은 바이트(--record 가 같은 바이트로 지문을 낸다 · F-971)
        data = json.loads(Path(response_path).read_text(encoding="utf-8") if raw is None else raw.decode("utf-8"))
    except (OSError, ValueError) as e:
        raise InfraError(f"응답을 읽을 수 없다: {e}")
    if not isinstance(data, dict):
        print("REJECT: 응답이 객체가 아니다")
        return EXIT_UNMET

    gates = data.get("gates")
    if not isinstance(gates, list):
        print("REJECT: gates 가 배열이 아니다 — 미판정")
        return EXIT_UNMET

    reasons = []
    if not str(data.get("schemaVersion") or "").strip():
        reasons.append("schemaVersion 부재")

    # 각 항목의 필수 필드·enum
    for n, g in enumerate(gates):
        if not isinstance(g, dict):
            reasons.append(f"gates[{n}] 이 객체가 아니다")
            continue
        missing = [f for f in VERDICT_FIELDS if not str(g.get(f) or "").strip()
                   and not isinstance(g.get(f), bool)]
        if missing:
            reasons.append(f"gates[{n}]({g.get('id')}) 필드 누락 {missing}")
        if g.get("verdict") not in VERDICT_VALUES:
            reasons.append(f"gates[{n}]({g.get('id')}) verdict 값 이상: {g.get('verdict')!r}")

    # 판 끝 절차 뒤 시점(F-390) — 원장 머리 RELEASE_PROCEDURE 가 있을 때만 축 값을 요구한다(없으면 옛 응답 그대로 통과)
    if ledger.headers.get("RELEASE_PROCEDURE"):
        for n, g in enumerate(gates):
            if not isinstance(g, dict):
                continue
            pp = g.get("post_procedure")
            if pp not in POST_PROCEDURE_VALUES:
                reasons.append(f"gates[{n}]({g.get('id')}) post_procedure {pp!r} — 원장에 RELEASE_PROCEDURE 가 있다: "
                               f"판 끝 절차 뒤에도 참인가({' · '.join(POST_PROCEDURE_VALUES)})")
            elif pp == "breaks" and g.get("verdict") == "accept":
                reasons.append(f"gates[{n}]({g.get('id')}) 판 끝 절차 뒤 깨지는 CHECK 를 accept 했다 — revise 여야 한다")

    ledger_map = {g.id: (g.title, "manual" if g.is_manual else "command")
                  for g in ledger.gates}
    ids = [g.get("id") for g in gates if isinstance(g, dict)]
    if len(gates) != len(ledger_map):
        reasons.append(f"게이트 수 {len(gates)} != 원장 {len(ledger_map)}")
    if len(set(ids)) != len(ids):
        reasons.append(f"중복 id {sorted({i for i in ids if ids.count(i) > 1})}")
    missing = sorted(set(ledger_map) - set(ids))
    extra = sorted(set(ids) - set(ledger_map))
    if missing:
        reasons.append(f"미판정 {missing}")
    if extra:
        reasons.append(f"원장에 없는 id {extra}")

    # stale 응답 차단 — 제목·kind 가 현재 원장과 일치해야 한다
    for g in gates:
        if not isinstance(g, dict) or g.get("id") not in ledger_map:
            continue
        want_title, want_kind = ledger_map[g["id"]]
        got_title = str(g.get("title", "")).strip()
        if got_title != want_title:
            # ⛔ 옮겨 적기 이스케이프(F-393) — 응답이 따옴표 · 백틱 앞에 역슬래시만 더했으면 stale 이 아니다. 거부는 같다(재판정)
            if re.sub(r"\\([\"`'\\])", r"\1", got_title) == want_title:
                reasons.append(f"{g['id']}: 제목 옮겨 적기 이스케이프 차이(stale 아님 — 응답이 따옴표 앞에 역슬래시를 더했다) "
                               f"(응답 {g.get('title')!r})")
            else:
                reasons.append(f"{g['id']}: 제목이 원장과 다르다 — stale 응답 (응답 {g.get('title')!r})")
        if str(g.get("kind", "")).strip() != want_kind:
            reasons.append(f"{g['id']}: kind 가 원장과 다르다 (응답 {g.get('kind')!r} / 원장 {want_kind})")

    # summary 는 신고값을 믿지 않고 배열에서 재계산한다
    summary = data.get("summary") or {}
    if not isinstance(summary, dict):
        reasons.append("summary 가 객체가 아니다")
    else:
        derived = {k: sum(1 for g in gates
                          if isinstance(g, dict) and g.get("verdict") == k)
                   for k in VERDICT_VALUES}
        for k, want in derived.items():
            got = summary.get(k)
            if not isinstance(got, int) or isinstance(got, bool):
                reasons.append(f"summary.{k} 가 정수가 아니다: {got!r}")
            elif got < 0:
                reasons.append(f"summary.{k} 가 음수: {got}")
            elif got != want:
                reasons.append(f"summary.{k} {got} != 실측 {want}")
        total = summary.get("total")
        if not isinstance(total, int) or isinstance(total, bool) or total < 0:
            reasons.append(f"summary.total 이 음이 아닌 정수가 아니다: {total!r}")
        elif total != len(gates):
            reasons.append(f"summary.total {total} != 판정 수 {len(gates)}")

    if reasons:
        for r in reasons:
            print(f"REJECT: {r}")
        if extra:
            print("  계획에서 뺀 Step 이면 steps.json 에서 지우지 말고(지웠으면 되살려 원장을 다시 만들고) "
                  "원장에 `ABANDON: <id> <이유>` 를 남긴다 — 판정 응답은 고치지 않는다(F-960)")
        return EXIT_UNMET
    print(f"VERDICT OK ({len(gates)}/{len(ledger_map)} 판정, 제목·kind 일치)")
    return EXIT_OK


def _trace(argv, code: int) -> None:
    """호출 사실을 append-only 로 남긴다 — `FZ_GATES_TRACE` 가 가리키는 파일에.

    ⛔ **왜 플래그가 아니라 환경변수인가.** 이 기록의 목적은 "스킬이 이 판정기를
    실제로 부르는가"를 관측하는 것이다. 플래그로 만들면 SKILL.md 의 호출 줄을
    고쳐야 하고, 그러면 관측이 관측 대상(배선)에 의존해 순환한다. 환경변수는
    호출부를 한 글자도 건드리지 않는다.

    ⛔ 실패해도 판정에 영향을 주지 않는다. 관측 장치가 판정을 바꾸면 안 된다.
    """
    path = os.environ.get("FZ_GATES_TRACE")
    if not path:
        return
    try:
        record = {"argv": list(argv), "cwd": os.getcwd(), "exit": code,
                  "stamp": time.strftime("%Y-%m-%dT%H:%M:%S")}
        with open(path, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(record, ensure_ascii=False) + "\n")
    except OSError:
        pass


def main() -> int:
    argv = sys.argv[1:]
    with contextlib.suppress(AttributeError, ValueError):
        sys.stdout.reconfigure(line_buffering=True)   # 파일로 받아도 게이트가 끝날 때마다 보인다 — 첫 실패를 다 끝난 뒤에야 알지 않게
    code = _dispatch(argv)
    _trace(argv, code)
    return code


if __name__ == "__main__":
    sys.exit(main())
