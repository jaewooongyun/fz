#!/usr/bin/env python3
# diff-parse: hunk-state — 추가 줄은 diff_anchors · risk_scan 이 hunk 를 따라 센다. 이 파일은 `@@` 가 하나도 없는 글에서만 `+++` 머리를 본다
r"""check_evidence_slots.py — 피어 리뷰 근거 슬롯이 깊이가 요구하는 만큼 찼는가 (Gather 5.5 뒤 · Analyze 앞).

왜: 저장된 피어 리뷰 33회 중 18회가 Tier 의 상시(✓) 근거를 하나 이상 빠뜨렸다(2026-11-05 실측 — Tier 1 의
`old-new-pairs` · `base-patterns` 가 각 10회). 워커 tools 에서 외부 참조 그래프 도구를 걷어내는 결정(F-536)은 "Lead 가 슬롯
파일로 근거를 넘긴다" 가 조건이다 — 그 조건을 문서가 아니라 이 검사가 지킨다.

판정 (`<WORK_DIR>` 하나):
  ① Tier = `--tier N`(우선 — 재개 실행의 옛 tier.txt 를 믿지 않는다) · 없으면 `tier.txt` 를 읽는다(실측 6형식, 아래 TIER_FORMS).
     둘 다 없거나 tier.txt 안에서 값이 엇갈리면 판정 불가.
  ② 요구 슬롯 = `modules/peer-review-tiers.md` § 근거 표에서 그 깊이의 열이 ✓ 인 ID — 표를 파싱한다(목록을 여기 베끼지 않는다).
     열은 tier 2 이상 = `깊은 실행` · 그 밖 = `기본` 이다. 새 실행은 1 과 3 만 쓴다 — 0(Lead 단독) · 2(세 렌즈만)는 옛 폴더의 값이다.
     각 ID 는 `<id>.md`(루트) 또는 `evidence/<id>.md` 가 있거나, `evidence/skipped.md` 에 `- <id>: <사유>` 줄이 있어야 한다.
  ③ `evidence/tools.md` 첫 줄 = `Serena: active <path> @<sha> (languages: <목록>)` 또는 `[Serena 미사용 — <사유>]`.
     active 면 언어 목록이 비지 않아야 하고(빈 목록 = 언어 서버 미활성) `@sha` 가 `target.json` 의 `sha` 와 같은 커밋이어야 한다
     (앞부분 일치 · 7자 이상) — 작업 트리가 리뷰 대상이 아니면 Serena 결과는 근거가 아니다.
     같은 줄 끝에 선택 도구 꼬리 ` · context7 목록✓|목록✗ · sc 목록✓|목록✗ · seq 목록✓|목록✗ · 스택 스킬 <이름, …>|없음`
     가 있어야 하고(옛 기록의 ` · pr-review 목록✓` 칸은 읽고 지나간다), context7 · sc 가운데 ✗ 가 하나라도 있으면 ` — 빠지는 단계: <단계>` 를 붙인다(둘이 ✓ 뿐이면 부르지 않는 도구의 `<칸> 안 씀` 만 붙일 수 있다 —
     seq ✗ 는 표로 대신하므로 넣지 않는다 · `스택 스킬 없음` 은 ✗ 가 아니다). 목록✓ = 도구 목록에 이름이 있다 — 연결됐다는 뜻이 아니다.
     꼬리 없는 첫 줄 · 다른 표기 · 옛 꼬리(context7 · sc 뿐) · 빈 스택 스킬 · 둘째 줄에 적은 상태는 위반이다(첫 줄만 읽는다 — 정본은 modules/tool-status.md).
     상태 줄에 없는 도구가 있으면 깔았을 때 나아지는 것을 한 줄로 찍는다(판정에는 넣지 않는다 · 그 줄이 tools.md 에 이미 있으면 찍지 않는다 — scripts/tool_roles.py).
  ④ `evidence/caller-analysis.md` 가 있으면 `## 호출` · `## 구현` 두 절이 다 있고, 각 절은 내용 또는 `해당 없음 — <사유>` 다.
     `TODO` 자리표시는 거부한다(개인 도구가 `## 구현` 을 TODO 로 남겨 Lead 가 채우게 한다).
  ⑤ `evidence/error-paths.md` 가 있으면 에러 전파 주장(`## 주장: …`)마다 체인의 층(`- 층 N <심볼>: <파일>:<줄> \`코드\``)이
     전부 코드 인용을 갖는다. `catch` 층은 catch 본문까지 인용한다 — 중간 층을 읽지 않고 '전파 확정' 을 적으면 catch 의 부수효과
     (nil 반환 · 다른 에러로 정규화)가 결론을 뒤집는다(F-009 · 승격 원장 D-1).
  ⑦ (profile plan) `evidence/impact-scan.md` 가 있으면 영향 스캔 대조 표의 꼴만 본다 — 머리 `| 심볼 | 글자 검색 | 심볼 도구 | 글자 검색에만 | 심볼 도구에만 |`,
     행마다 다섯 칸 · 숫자 칸은 음이 아닌 정수 · 한쪽에만 있는 자리 수는 그쪽 건수를 넘지 않는다. 심볼 도구로 못 쟀으면 뒤 세 칸이 모두 `-` 이고
     표 밖에 `심볼 도구 대체: <사유>` 줄이 있다. 두 결과가 다른지는 판정하지 않는다(다름이 자료다).
     파일이 없으면 통과하고 한 줄로 알린다(fz-plan Gate 1 의 Grep 대 참조 조회 증거 줄을 산문에서 파일로 옮긴 자리).
  ⑥ 브리프 결속 — `review_brief.brief_status(WORK_DIR, Tier)` 가 ok 가 아니면 위반(C-4 · F-768). `review-perspective.md` 에 `## 목표 구조` 절이
     있거나 Tier ≥ 2 면 `evidence/brief-check.json`(review_brief.py check — verdict ok · 지금 관점 · 의도 글 해시)이 있어야 하고, Tier ≥ 2 는
     `intent-context.md` 도 있어야 한다. 목표 절 없는 Tier 0 · 1 은 브리프 파일 없이 지금처럼 통과한다. GPT 정문이 GPT 전에 이 검사를 돌리므로
     거부 = GPT 호출 0. ⛔ Workflow 반환 대조(intent_echo_ok)는 여기서 하지 않는다 — 이 시점엔 Workflow 가 아직 돌지 않았다(Curate 검사기 · render 몫).

PR 테스트 기록(`--test-run` · Deliver 앞 — F-580): Tier ≥ 1 이고 `risk.json` 의 `pr_tests`(diff 가 더하거나 고친 테스트 파일)가 비지 않으면
  `review.json` 의 `testRun`(실행 결과 · 실패 · 미실행 사유 한 줄)이 있거나 `evidence/skipped.md` 에 `- test-run: <사유>` 가 있어야 한다.
  ⛔ 기본 검사(①~⑤ · Gather 5.5 · GPT 정문 사전 검사)는 이것을 보지 않는다 — 그 시점에는 review.json 이 없다. 실행 기록도 남기지 않는다.
  risk.json 이 없거나 판독 불가 · `pr_tests` 키가 없으면 판정 불가(2) — 테스트 0개로 읽지 않는다.

profile(`--profile`): peer-review(기본 — ①~⑤) · plan · discover · fix · code · review(③ · ⑤ — 참조 탐색을 하는 스킬의 첫 단계 활성 기록 · F-534).
  code · review 는 plan 과 같은 검사다(구현 · 리뷰 스킬의 첫 단계 기록 — 워커 심볼 도구 점검이 이 기록으로 미사용 환경과 배선 고장을 가른다).
  plan · discover · fix · code · review 의 ③ 대상 = `target.json` 의 `root`(세션 대상 트리 — 같은 경로여야 한다) · `sha`(있으면 앞부분 일치).
  `[Serena 미사용 — 사유]`(+ 꼬리)는 통과 · 기록 없음 · 다른 트리 활성 · 빈 언어 목록 · 꼬리 없음은 위반이다.

언어 덮임(`--lang-cover` · fz-plan 이 범위 파일을 쓴 직후와 Gate 1 에 부른다): `evidence/tools.md` 첫 줄의 켜진 언어와 계획의 범위를 대조한다.
  범위 = `plan/read-scope.txt` ∪ `plan/write-scope.txt`(한 줄 1경로 · 줄 뒤 설명 `— …` · `(…)` 와 `:줄` 은 뗀다) — 읽기만 하는 코드 파일도 든다.
  경로의 언어는 워커 점검(fz_wf_metrics.py)의 확장자 표 `LANG_EXTS` · 대상 판정 `target_side` 로 정한다(표를 여기 베끼지 않는다) — 표에 없는
  확장자 · 문서 · 자료 파일은 보지 않는다. 표의 언어인데 켜진 언어 목록에 없으면 위반이다. 푸는 길은 둘 — 언어를 켜고 첫 줄을 다시 적거나,
  둘째 줄 이후에 따로 `[Serena 미덮임 <언어, …> — <사유>]` 한 줄(UNCOVERED_MARK · fz-plan Gate 1). ⛔ 첫 줄의 꼴은 그대로다(워커 점검 · 종료 훅이 읽는다).
  첫 줄을 못 읽으면 판정 불가(2) · 범위 파일이 없거나 경로가 한 줄도 없으면 미판정(3 — 통과 아님) · 범위가 있고 `[Serena 미사용 — 사유]` 면 통과(이미 사유를 적었다).
  실행 기록을 남기지 않는다.

실행 기록(profile peer-review 이고 판정이 PASS 일 때만 — 명령줄 실행만 · check() 를 직접 부르는 self-test 셀은 쓰지 않는다):
  `run_metrics.py start --skill fz-peer-review --work-dir <WORK_DIR> --reuse-open` 을 부른다. Tier 2·3 이면 `--deep` 을
  붙인다(modules/mode-gate.md § 기록). 같은 WORK_DIR 의 열린 시도가 있으면
  그대로 쓴다 — 근거를 보완한 재검사가 새 실행으로 세어지지 않는다(같은 세션이 같은 폴더에서 리뷰를 처음부터 다시 시작해도 end 전이면 한 실행이다).
  다른 세션이 열었거나 RUN_OPEN_STALE_HOURS 넘게 열린 시도는 이어 쓰지 않는다 — 기록기가 interrupted 로 닫고 새 시도를 연다(조건은 run_metrics.py start).
  종료는 스킬이 Deliver 끝에 같은 `--work-dir` 로 `stage_close.py peer` 를 불러 남긴다(pipeline 이 WORK_DIR 로 정해진다).
  저장은 `${FZ_RUN_STATE:-~/.fz/runs}` — ⛔ 시험에서 이 명령을 부를 때는 FZ_RUN_STATE 를 임시 폴더로 준다(없으면 사용자 기록에 쓴다).
  기록기의 출력 · 실패는 stderr 로만 간다 — exit code 와 stdout 줄은 기록이 바꾸지 않는다.

리뷰 산출물 칸(`--review-artifact <파일>` · fz-review 완료 절이 self-review.md 를 쓴 직후 — F-1016 · F-1017 · F-1018): diff(`--diff` · 기본
  `<WORK_DIR>/review/diff.patch`)의 추가 줄을 `scripts/risk_scan.py` 의 hunk 판독으로 읽는다(자기 위치 기준 적재 — cwd 무관).
  두 조건은 따로다. ① 추가 줄에 화면 토큰(그 파일의 언어 팩이 `is_view` 로 정한다 — 뷰 타입 선언 · body · 상태 래퍼)이 있으면
  `검증 5` 제목 절에 울타리 밖 판정 문장이 있어야 한다 — 제목 · 콜론으로 끝나는 소개 줄 ·
  빈 체크 칸(`- [ ]`) · 표 구분 줄 · 울타리 속 예시는 판정이 아니다(F-1055). 파일 이름은 보지 않는다. ② 감지 표(`plugin_refs` —
  modules/domains/*/plugin-refs.md § 자동 감지 트리거)가 맞고 `evidence/tools.md` 첫 줄의 스택 스킬이 `없음` 이 아니면 `스택 스킬 판정` 제목 절에
  `| 참조 | 항목 | hit|clear |` 행이 있어야 하고, 상태 줄에 이름이 있는 스킬(그 문서 각 절의 `**호출**`)이 맡는 참조 항목이 행에서 빠지면
  안 된다(꼴 정본 modules/stack-skill.md). 삭제만 있는 diff · 비UI diff 는 조건 불성립이다. diff 를 못 읽거나 파일 머리 · hunk 가 없으면 ·
  감지 표가 없으면 · ② 의 토큰이 맞았는데 상태 줄을 못 읽으면 판정 불가(2). 작업 폴더 인자가 없으면 `SKIP` 줄을 찍고 3 — 저장 없이 진행한
  리뷰다(통과 아님 · 완료 보고에 건너뜀을 적는다). 실행 기록을 남기지 않는다.
  ③ diff 와 무관하게 `## Lead 처분` 절이 있어야 한다 — `| id | 심각도 | 처분 | 재현 |` 표, 지적이 없으면 본문 `없음` 한 줄. 처분은
  `고침` · `닫음` · `물음` 중 하나로 시작한다(정본 modules/mode-gate.md § 지적 닫기). `닫음` 은 틀렸다는 근거(`파일:줄` 또는 재현)를 대고, 범위 ·
  공개 표면 · 변경 크기는 닫는 근거가 아니다(넘긴 티켓이 적혀 있으면 된다). `물음` 은 피한 변경의 크기를 적는다. `물음` 과 도달('드물다' ·
  '부르는 곳이 없다')을 든 `닫음` 은 재현 칸에 ``형제 경로: `명령` → 결과`` 도 적는다(F-1436 — 비용 어림이 떠올린 해법 하나만 셌다). 심각도가 정확성(`정확성` ·
  `거짓 통과` · `데이터`)인 `닫음` 은 같은 행 재현 칸에 백틱 명령과 결과(`rc N` · `exit N` · `출력: …`) 또는 `재현 불가: <사유>` 가 있어야 한다(F-1050).
  ④ `눈: N — <사유>` 줄과 본 눈마다 `- 코드 눈: …` · `- 구조 눈: …` 줄이 있어야 한다 — N 은 같은 diff 를 `mode_gate.py eyes` 로 다시 잰 값이다.

Step 산출물 칸(`--step-artifact <step-N.md>` · fz-code 6.5 가 저장 직후 — F-1051): `## 같은 판정에 닿는 다른 입력 꼴` 절이 있어야 하고 울타리 밖에
  목록 항목 하나 이상이거나 `없음 — <사유>` 여야 한다. 울타리 밖 `경계:` 줄도 있어야 한다 — 값은 `--step rc=<N>` · `전체 <커밋>`(그 커밋
  트리의 전체 health-check 로 넘김) · `해당 없음 — <사유>` 중 하나(F-1075 — 한 Step 의 좁힘 불가를 뒤 Step 에 넘겨 짚고 경계 검사를 생략했다).
  마지막 Step 을 볼 때(`--need-eye`)는 Step 기록 셋 이상이 1분 안에 저장됐는지도 본다 — 끝에 한꺼번에 만든 기록에는 재지 않은 값이 섞인다(F-1342).
  사본 폴더는 시각이 뭉개지므로 계획 파일이 10분 넘게 앞선 폴더만 판정한다. 정말 한꺼번에 썼으면 `기록 시점: 한꺼번에 — <잰 기록의 자리>` 를 적는다.
  `--need-eye` 를 더하면 울타리 밖 `눈: fz-review 로 넘김` 또는 ④ 와 같은 눈 줄을 요구한다 — `--diff` 를 주면 수도 그 diff 로 다시 잰다.
  작업 폴더 인자는 쓰지 않는다 · 파일이 없으면 판정 불가(2).
  더 보는 줄 둘 — ① 측정 · 렌더 · 파서 도구(시험 helper 포함)를 새로 더한 Step 은 `메모리 검색: <낱말> → <파일 | 0건>` 줄(F-1242 — 이미 만든 도구와
  알려진 함정을 다시 겪었다). 산출물 글과, `--diff` 가 그 Step 의 diff 면 그 추가 줄에서 찾는다. `--need-eye` 의 `--diff` 는 작업 전체라 어느 Step 이
  더했는지 모른다 — 그 대조는 아래 되돌림 표 검사가 한다. ② 계획 기대값을 구현하지 않았다고 적은 줄은 같은
  줄에 `파일:줄` 이나 `실행: <명령 · 결과>` 를 댄다(F-1167 — '신호가 없다' 를 재지 않고 적었다). 취소선 속 글은 보지 않는다.
되돌림 표(`<WORK_DIR> --revert-table [--diff <patch>]` · 마감이 diff 가 있을 때): diff 의 시험 · 문서 · 데이터 밖 추가 줄 묶음마다 `code/step-*.md` 의
  `## 되돌리면 실패하는 시험` 표 `| 더한 줄 | 시험 | 본 결과 |` 에 덮는 행이 있어야 한다. 더한 줄 = `파일:줄` · `파일:줄-줄`(새 파일은 이름만) ·
  뒤 Step 이 줄을 밀었으면 `파일 — <그 줄의 글>`. `--diff` 가 `fix.patch`(리뷰 뒤에 고친 줄)면 번호가 처음 diff 의 것과 섞이므로 그 글을 적은 행과
  새 파일의 이름만 받는다(F-1394). 이름이 같은 파일이 둘이면 경로로 적는다. 본 결과 = 그 줄을 되돌려 돌렸을 때 실패한 기록 —
  `실패하지 않음` · `실패 0` 은 실패가 아니다. 같은 파일에서 지운 줄의 낱말을 빼기만 한 묶음은 묻지 않는다 — 조건 낱말(`not` · `if` · `return` · `!` · `>` 류 · 목록은 COND_WORD)을
  뺀 줄, 낱말은 그대로고 자리나 들여쓰기만 바뀐 줄은 묻는다(F-1364). 파이썬 스크립트 안 자체 시험(`self_test` 함수 · 0열 `…CASES` · `…CELLS` 표 · 이 플러그인이 자체 시험을 따로 뺀 파일)에
  더한 줄도 묻지 않는다. 시험이 지키지 못하는 줄은 시험 칸에 `못 지킴 — <사유>`. 표 밖 `없음 — <사유>` 는 사유가 이름을 댄 파일만
  면제한다. 전체 시험 통과는 새 시험이 새 줄을 본다는 뜻이 아니다(F-1302). 같은 diff 로 측정 도구를 더한 파일마다, 그 파일을 적은 Step(없으면 아무
  Step)에 `메모리 검색:` 줄이 있는지도 본다(F-1242).
계획 눈(`--plan-eye <verify-result.md>`): `- 계획 눈: …` 줄이 있어야 한다. 값의 문법은 눈 줄 모두 같다 — `GPT` · `새 Claude — 사유` · `[검증 불능 — 사유]`.

exit code:
  0  PASS
  1  VIOLATION — 빠진 슬롯 · 형식 위반 · 대상 불일치 · 범위 언어 미덮임(`--lang-cover`) · 리뷰 산출물 칸 없음(`--review-artifact`) · Step 칸 없음(`--step-artifact`)
  2  UNRUN — WORK_DIR 부재 · Tier 미상 · 표 파싱 실패 · 인자 오류 · diff 판독 실패. ⛔ 통과로 읽지 않는다
  3  UNDETERMINED — `--lang-cover` 에 범위가 아직 없다
     · `--review-artifact` 에 작업 폴더가 없다(건너뜀)

Python 3.9 stdlib 전용.
"""
from __future__ import annotations

import argparse
import ast
import contextlib
import glob
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from collections import Counter
from unittest import mock

OK, VIOLATION, UNRUN, UNDETERMINED = 0, 1, 2, 3
# ⛔ N6 루트 앵커 — lint_contracts ANCHOR_LINES 허용 형태와 정확히 일치
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
TIERS_DOC = os.path.join(SCRIPT_DIR, "..", "modules", "peer-review-tiers.md")
RUN_METRICS = os.path.join(SCRIPT_DIR, "run_metrics.py")
if SCRIPT_DIR not in sys.path:   # gpt_kinds 가 이 파일을 경로로 불러온다(spec) — 형제 모듈은 자기 위치에서 찾는다
    sys.path.insert(0, SCRIPT_DIR)
import fz_readers  # noqa: E402 — 울타리 판독 · 비용 사유 판정의 한 곳
import lang_packs  # noqa: E402 — 언어 전용 판정(화면 토큰 · 색인 밖)은 팩이 준다. 팩이 없으면 그 판정은 없다
import mode_gate  # noqa: E402 — 눈의 수는 같은 함수로 다시 잰다
import tool_roles  # noqa: E402 — 없는 도구를 알리는 한 줄
import review_brief  # noqa: E402 — 브리프 결속을 세 소비자(이 정문 슬롯 · Curate 검사기 · render)가 같은 함수로 잰다(C-4)

# tier.txt 실측 6형식(2026-11-05 저장본 38개): `TIER=2 (…)` · `tier=0 (auto) · …` · `Tier 0 (user: …)` · 첫 줄 숫자만(`2` + rationale 줄)
# · 둘째 줄 `tier=1` · 한 줄 `tier=1 mode=light …`. `tier_delta=1` 같은 이웃 키는 `\btier` 뒤 `_` 때문에 걸리지 않는다
TIER_KEY = re.compile(r"(?i)\btier\s*[=:]?\s*([0-3])\b")
TIER_BARE = re.compile(r"^\s*([0-3])\s*$")
PROFILES = ("peer-review", "plan", "discover", "fix", "code", "review")
CLAIM_HEAD = re.compile(r"^##\s+주장:\s*(\S.*)$")
LAYER = re.compile(r"^-\s*층\s*(\d+)\b([^:]*):\s*(.*)$")
CITE = re.compile(r"\S+:\d+\s+`([^`]+)`")
CATCH_BODY = re.compile(r"\bcatch\b[^{}]*\{\s*[^}\s]")   # catch 뒤 블록의 본문 — 앞 do 블록의 본문은 catch 본문이 아니다(r3 8.5 2차)
SKIP_LINE = re.compile(r"^\s*-\s*([a-z-]+)\s*:\s*(\S.*)$")
WRITE_SCOPE = os.path.join("plan", "write-scope.txt")   # 승인한 쓰기 범위(한 줄 1경로)
SCOPE_FILES = (os.path.join("plan", "read-scope.txt"), WRITE_SCOPE)   # 계획의 읽는 범위 · 쓰는 범위
UNCOVERED_MARK = re.compile(r"^\[Serena 미덮임 (\w+(?:, \w+)*) — ([^\s\]][^\]]*)\]\s*$")   # 미덮임 표지 — 한 줄 전체(첫 줄은 상태 줄이라 걸리지 않는다)
# 리뷰 산출물 칸(--review-artifact · F-1016 · F-1017 · F-1018) — diff 판독은 피어 리뷰와 같은 risk_scan.py(hunk 상태 · 감지 표)를 자기 위치 기준으로 싣는다
RISK_SCAN = os.path.join(SCRIPT_DIR, "risk_scan.py")
VERIFY5_HEAD = re.compile(r"검증\s*5(?!\d)")
STACK_SLOT_HEAD = re.compile(r"스택 스킬 판정")
# 판정 문장이 아닌 줄(F-1055) — 제목 · 콜론으로 끝나는 소개 줄(`예시:`) · 빈 체크 칸 예시 · 표 구분 줄과 그 바로 위 머리 행
NOT_VERDICT = re.compile(r"^\s*(?:#|[-*+]\s+\[ \])|[:：]\s*$")
# Lead 처분 표(F-1050) · Step 산출물 입력 꼴 칸(F-1051)
LEAD_HEAD, LEAD_COLS = re.compile(r"Lead 처분"), ["id", "심각도", "처분", "재현"]
CORRECTNESS, CLOSED = re.compile(r"정확성|거짓 통과|데이터"), re.compile(r"^닫음")
REPRO_CMD, REPRO_RESULT = re.compile(r"`[^`]+`"), re.compile(r"\b(?:rc|exit)\s*[=:]?\s*-?\d+\b|출력\s*[:：]\s*\S")
UNREPRO = re.compile(r"재현 불가")
DISPOSITION, CODE_REF, ASK_SIZE = re.compile(r"^(?:고침|닫음|물음)(?!\w)"), re.compile(r"[\w./+-]+\.\w+:\d+"), re.compile(r"\d+\s*(?:줄|파일|곳|개)|파일\s*\d+")
REACH = re.compile(r"도달(?!하면)|드물(?!지 않)|한두 프레임(?!을)|(?:(?:부르는|호출하는)\s?(?:곳|쪽|자리|코드)[이가은는]?|호출(?:부|처|자)?[이가은는]?|제품에[는서]?)\s?없(?!다는 지적)")   # 도달을 근거로 든 말
SIBLING, SIBLING_NONE = re.compile(r"형제 경로\s*:\s*`[^`]+`\s*→\s*[^\s|]"), re.compile(r"형제 경로\s*:\s*해당 없음\s*[—–-]\s*정할 것\s*:\s*[^\s|]")
EYES_LINE = re.compile(r"^\s*(?:[-*]\s*)?눈\s*[:：]\s*(\d)\b", re.M)
# 눈마다 한 줄의 문법 — `GPT` · `새 Claude`(뒤에 ` — 사유`) · `[검증 불능 — 사유]`. stage_close.py 도 eye_rows() 로 읽는다
EYE_ROW = re.compile(r"^[ \t]*[-*][ \t]*(코드 눈|구조 눈|계획 눈)[ \t]*[:：][ \t]*(?:(GPT|새 Claude)(?=[ \t]*(?:$|[—–(·\[-]))|\[검증 불능[ \t]*[—–-][ \t]*[^\]\s][^\]\n]*\])", re.M)
STEP_SHAPES_HEAD = re.compile(r"같은 판정에 닿는 다른 입력 꼴")
STEP_ITEM, NONE_REASON = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s+\S"), re.compile(r"^\s*없음\s*[—–-]\s*\S")
STEP_BOUNDARY = re.compile(r"^\s*(?:[-*+]\s+)?경계:\s*(?:--step rc=\d+|전체 [0-9a-f]{7,40}\b|해당 없음\s*[—–-]\s*\S)")
STRUCK = re.compile(r"~~[^~]*~~")
MEASURE_NAME = r"(?:func|def)\s+_?(?:measure(?!d)|probe)\w*\s*[(<]"   # 측정 코드의 꼴 — 언어마다의 측정 API 는 팩이 더한다(MEASURE_CODE)
HELPER_CODE = re.compile(r"(?:func|def)\s+_?(?:render(?!er)|snapshot|parse(?!_?args\b|Args\b))\w*\s*[(<]")   # 제품 코드에도 흔한 이름 — 시험 파일에서만 도구로 본다
MEASURE_WORDS = re.compile(r"(?:측정|렌더|계측|파서|판독)\s*(?:도구|하니스|헬퍼|helper|스크립트|함수)\S*[^.\n]{0,40}(?:새로|더했|더함|만들|추가|썼)"
                           r"|(?:새로|새)\s*(?:만든\s*)?(?:측정|렌더|계측)\s*(?:도구|하니스|헬퍼|helper|스크립트)")
MEMORY_LINE = re.compile(r"^[ \t]*(?:[-*+][ \t]+)?메모리 검색[ \t]*[:：][ \t]*\S.*→[ \t]*\S", re.M)
# 계획이 정한 대로 뺀 것 · 계획 밖은 버린 기대값이 아니다. 마침표는 문장 끝(뒤가 빈칸)만 끊는다 — `§3.2` 는 문장 끝이 아니다
PLAN_DROPPED = re.compile(r"계획(?! 밖|대로| 눈|이 정한 대로)(?![^\n]*(?:결정으로|만 정했))(?:[^.\n]|\.(?!\s|$))*(?:구현하지 않|넣지 않|구현에서 (?:뺐|뺀|제외)|미구현|생략(?:했|함|한다)|제외(?:했|함))")
RAN = re.compile(r"실행\s*[:：]\s*\S")
REVERT_HEAD = re.compile(r"되돌리면 실패하는 시험")
LINE_WORDS = re.compile(r"\w+|[<>=!&|?+*/%^~-]+|\S")   # 이어 쓴 연산자는 낱말 하나다 — `>=` 를 `>` 로 바꾼 것은 뺀 것이 아니다
COND_WORD = re.compile(r"(?i)(?:not|and|or|is|in|if|elif|else|guard|while|for|case|switch|return|raise|throws?|try|catch|except|finally|break|continue|assert)|.*[!&|?].*|(?:[<>]=?|={2,3})[-+~]?")   # 끝의 부호 = 붙여 쓴 `>-1`
# `실패` 가 실패를 보았다는 말이 아닌 꼴 — 부정 · 0 · 예상
NOT_FAILED = re.compile(r"실패한?(?:\s*(?:시험|테스트|건수?|횟수|수|확인))?[은는이가도를]?\s*[:=]?\s*(?:하지|되지|없|안(?:\s*[함했남났]|(?![가-힣]))|못|예상|여부|할\s*것|0(?![\d.]|\s*(?:!=|≠|==))"
                        r"|(?:나|보이|보|생기|잡히|일어나|(?:재현|관측|확인)[하되])지\s*(?:않|못))|(?<!\d)0\s*[개건]?\s*실패|안\s*실패")
STEP_AT_ONCE = re.compile(r"^[ \t]*(?:[-*+][ \t]+)?기록 시점[ \t]*[:：][ \t]*한꺼번에[ \t]*[—–-][ \t]*\S.{7,}", re.M)
STEP_HANDED = re.compile(r"^[ \t]*(?:[-*+][ \t]+)?눈[ \t]*[:：][ \t]*fz-review 로 넘김", re.M)
TABLE_SEP = re.compile(r"^\s*\|?\s*:?-+:?\s*(?:\|\s*:?-+:?\s*)*\|?\s*$")
CALL_LINE = re.compile(r"\*\*호출\*\*:\s*`/?([^`\s]+)`")
VERDICTS = ("hit", "clear")
# 수리마다 같은 기제를 다른 입력으로 찔러 본 칸(F-1114) · 요구 표의 갈래별 확인(F-1297) · 스택 스킬 호출 줄(F-1324) · API 동작을 말하는 문서 주석(F-1245)
FIX_SHAPES_HEAD = re.compile(r"같은 기제\s*·\s*다른 입력 꼴")
REQ_HEAD, REQ_COLS = re.compile(r"요구\s*부합"), ["요구", "구현", "확인"]
TEST_REF = re.compile(r"`[^`]*(?:[a-z0-9][A-Z]|[Tt]est|_)[^`]*`|시험|테스트")   # 백틱 낙타 표기 · test 가 든 이름
# 갈래를 말하는 요구 — `·` 나열은 축(방향 · 기기 · 외관 · 켜짐)을 댈 때만 갈래다(`아이콘 · 이름표 크기` 는 한 요구의 대상 나열)
MANY_BRANCHES = re.compile(r"조합|갈래|각각|모든|모두|\b(?:LTR|RTL)\b|^(?=.*\s·\s).*(?:가로|세로|왼쪽|오른쪽|iPhone|iPad|다크|라이트|펼침|접힘|켜짐|꺼짐)")
BRANCH_CHECK = re.compile(r"(?:^|·)\s*(?![^=·|]*\d\s*/\s*\d)([^=·|]+?)\s*=\s*([^·|(]+)")   # `11/11 = 통과` 는 갈래가 아니라 시험 수다
SKILL_CALLED = re.compile(r"^[ \t]*(?:[-*][ \t]*)?호출[ \t]*[:：][ \t]*(?!(?:해당\s*)?없음|안\s*(?:함|했|부)|못\s|미호출|생략|건너|부르지|.*\s[—–-]\s*(?:안\s*(?:함|했|부)|못\s|미호출|생략|건너|부르지))(\S.*)$", re.M)
DOC_COMMENT, STAR_LINE = re.compile(r"^\s*(?:///|/\*\*|\*(?!/))"), re.compile(r"^\s*\*")
BLOCK_COMMENT_EXT = (".swift", ".kt", ".java", ".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs", ".c", ".h", ".m", ".mm", ".cc", ".cpp", ".hpp", ".cs", ".go", ".rs")   # `*` 로 시작하는 줄이 주석일 수 있는 언어 — 셸 `*)` 갈래는 주석이 아니다
API_ORDER = re.compile(r"위에|아래에|앞에|뒤에|먼저|순서|겹쳐|겹치|얹|깔[고아린]|직전|직후|즉시|불린다|불리[는고며]|호출된|호출되|"
                       r"\b(?:before|after|above|below|behind|on top of|in front of|immediately|called (?:when|once|on))\b", re.I)
DOC_HEAD, DOC_SOURCE = re.compile(r"문서 주석 대조"), re.compile(r"https?://\S|[\w./+-]+\.\w+:\d+|`[^`]+`")


def log(*a):
    print(*a, file=sys.stderr)


def tier_from_text(text: str):
    """tier.txt 본문 → 0~3. 못 읽거나 값이 엇갈리면 None."""
    lines = text.splitlines()
    found = {int(m.group(1)) for ln in lines for m in TIER_KEY.finditer(ln)}
    if lines and TIER_BARE.match(lines[0]):
        found.add(int(lines[0].strip()))
    return found.pop() if len(found) == 1 else None


def tier_file(work: str):
    tp = os.path.join(work, "tier.txt")
    return tier_from_text(open(tp, encoding="utf-8", errors="replace").read()) if os.path.isfile(tp) else None


def record_start(work: str, tier: int) -> None:
    """근거 슬롯 검사를 통과한 피어 리뷰 실행의 시작을 실행 기록에 남긴다 — `run_metrics.py start --reuse-open`.

    Tier 2·3 이면 `--deep`(modules/mode-gate.md § 기록). 같은 WORK_DIR 의 열린 시도가 있으면 그대로 쓴다 — 근거를 보완한 재검사는
    새 실행이 아니다(다른 세션이 열었거나 오래 열린 시도는 기록기가 닫고 새로 연다). 기록기의 출력 · 실패는 stderr 로만 보낸다 — 검사기의 exit code 와 stdout 줄은 기록과 무관하다.
    """
    cmd = [sys.executable, "-B", RUN_METRICS, "start", "--skill", "fz-peer-review", "--work-dir", work, "--reuse-open"]
    if review_brief.is_deep(tier):
        cmd.append("--deep")
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=60, stdin=subprocess.DEVNULL)
        out = (r.stdout + r.stderr).strip()
    except (OSError, subprocess.SubprocessError) as e:
        out = f"RUN_METRICS_UNAVAILABLE {type(e).__name__}: {e}"
    if out:
        log(out)


def required_slots(doc_path: str, tier: int):
    """§ 근거 표의 첫 표에서 그 깊이(tier 2 이상 = 깊은 실행 · 그 밖 = 기본) 열이 ✓ 인 ID 목록. 표를 못 찾으면 None."""
    try:
        text = open(doc_path, encoding="utf-8").read()
    except OSError:
        return None
    start = text.find("## 근거 표")
    if start < 0:
        return None
    header, out = None, []
    for ln in text[start:].splitlines()[1:]:
        if ln.startswith("## "):
            break
        if not ln.startswith("|"):
            if header and out:
                break   # 첫 표만 — 요구 슬롯 표다(절 안에 표가 더 생겨도 읽지 않는다)
            continue
        cells = fz_readers.md_cells(ln)
        if header is None:
            if cells and cells[0] == "ID":
                header = cells
            continue
        if set("".join(cells)) <= set("-: "):
            continue
        col = "깊은 실행" if review_brief.is_deep(tier) else "기본"
        if col not in header:
            return None
        out.append((cells[0].strip("`"), cells[header.index(col)]))
    ids = [i for i, mark in out if mark == "✓"]
    return ids if out else None


def skipped_ids(work: str):
    p = os.path.join(work, "evidence", "skipped.md")
    if not os.path.isfile(p):
        return {}
    return {m.group(1): m.group(2) for m in (SKIP_LINE.match(ln) for ln in open(p, encoding="utf-8")) if m}


def sections(text: str):
    """`## 제목` → 본문(다음 `## ` 전)."""
    out, cur = {}, None
    for ln in text.splitlines():
        if ln.startswith("## "):
            cur = ln[3:].strip()
            out[cur] = []
        elif cur is not None:
            out[cur].append(ln)
    return {k: "\n".join(v).strip() for k, v in out.items()}


def target_of(work: str) -> dict:
    """target.json — 없거나 못 읽으면 빈 dict."""
    try:
        with open(os.path.join(work, "target.json"), encoding="utf-8") as f:
            tgt = json.load(f)
    except (OSError, ValueError):
        return {}
    return tgt if isinstance(tgt, dict) else {}


def tools_problems(work: str, profile: str) -> list:
    """③ Serena 활성 기록 — 첫 줄 형식 · 언어 · 대상 일치 + 선택 도구 꼬리. peer-review 는 target.json sha, 나머지는 root(+sha)."""
    tools = os.path.join(work, "evidence", "tools.md")
    first = open(tools, encoding="utf-8").readline().rstrip("\n") if os.path.isfile(tools) else None
    if first is None:
        return ["evidence/tools.md 없음 — 첫 줄에 Serena 상태와 선택 도구 상태를 적는다"]
    st = fz_readers.read_state(first)
    bad = [] if st["whole"] else [f"tools.md 첫 줄에 선택 도구 상태가 없거나 형식 밖(옛 꼬리 포함) — 상태 줄을 새 꼬리로 다시 적는다: 끝에 "
                                  f"` · context7 목록✓|목록✗ · sc 목록✓|목록✗ · seq 목록✓|목록✗ · 스택 스킬 <이름, …>|없음`"
                                  f"(context7 · sc 에 ✗ 가 있으면 ` — 빠지는 단계: …`) · {first[:80]!r}"]
    gone = [k for k in ("context7", "sc") if st["whole"] and st["marks"][k] == "✗"]
    if st["whole"] and (st["steps"] and not gone or not st["steps"] and set(gone) - st["unused"]):   # `안 씀` 은 빠지는 단계가 아니다 — 있는 도구에도 적는다
        bad.append("tools.md: context7 · sc 에 ✗ 가 있으면 ` — 빠지는 단계: …` 를 붙이고 둘이 ✓ 뿐이면 `<칸> 안 씀` 만 붙일 수 있다"
                   "(seq ✗ 는 표로 대신한다)")
    act = st["serena"] or {}
    if not act.get("sha"):
        return bad if act.get("reason") else bad + [f"tools.md 첫 줄 형식 밖 — {first[:80]!r}"]
    if not act["langs"].strip():
        bad.append("tools.md: languages 가 비었다 — 언어 서버가 안 떴다(미활성)")
    tgt = target_of(work)
    sha, at = str(tgt.get("sha") or "").lower(), act["sha"]
    if profile != "peer-review":
        root = str(tgt.get("root") or "")
        if not root:
            bad.append("tools.md 가 Serena active 인데 target.json 의 root(세션 대상 트리)가 없다 — 대상 일치를 판정할 수 없다")
        elif os.path.realpath(act["root"].strip()) != os.path.realpath(root):
            bad.append(f"tools.md: Serena 활성 트리 {act['root'].strip()} ≠ 대상 트리 {root} — 대상 트리에서 다시 켠다")
        if sha and not (sha.startswith(at) or at.startswith(sha)):
            bad.append(f"tools.md: Serena 트리 @{at} ≠ 대상 {sha[:12]}")
        return bad
    if not sha or len(sha) < 7:
        bad.append("tools.md 가 Serena active 인데 target.json 의 sha 를 못 읽었다 — 대상 일치를 판정할 수 없다")
    elif not (sha.startswith(at) or at.startswith(sha)):
        bad.append(f"tools.md: Serena 트리 @{at} ≠ 리뷰 대상 {sha[:12]} — 대상 트리에서 다시 켜거나 `[Serena 미사용 — 작업 트리 ≠ 대상]`(+ 선택 도구 꼬리)")
    return bad


def tell_absent(work: str, profile: str) -> None:
    """없는 도구가 있으면 깔았을 때 나아지는 것을 한 줄로 찍는다 — 판정은 바꾸지 않는다. 코드 호스트는 PR 을 보는 리뷰만 부른다 — gather 가 적은 대상으로 안다(브랜치로 받아 둔 PR 은 `pr` 칸)."""
    p = os.path.join(work, "evidence", "tools.md")
    first, _, rest = (open(p, encoding="utf-8").read() if os.path.isfile(p) else "").partition("\n")
    tgt = target_of(work)
    host = profile == "peer-review" and (tgt.get("kind") == "pr" or tgt.get("pr"))
    ln = tool_roles.notice(first, ("gh", "gpt") if host else ("gpt",), rest)
    if ln:
        print(f"  알림 — 다음 줄을 사용자에게 보이고 evidence/tools.md 끝에 붙인다\n{ln}")


def scope_paths(work: str, files=SCOPE_FILES):
    """계획의 범위(기본은 읽기 ∪ 쓰기 · `files` 로 고른다) 경로 목록 — 범위 파일이 하나도 없으면 None. 줄 뒤 설명(`— …` · `(…)`) · `:줄` · 백틱을 뗀다."""
    out, seen = [], False
    for rel in files:
        p = os.path.join(work, rel)
        if not os.path.isfile(p):
            continue
        seen = True
        for ln in open(p, encoding="utf-8", errors="replace"):
            t = re.split(r"\s+[—–-]\s+|\s+\(", ln.strip())[0].strip().strip("`")
            t = re.sub(r":\d+(?:[-–]\d+)?$", "", t)
            if t:
                out.append(t)
    return out if seen else None


INDEX_OUT_MARK = re.compile(r"^\[색인 밖 (\d+) — grep 대조\]\s*$")   # 색인 밖 표지 — 한 줄 전체(F-854)
def lang_cover_check(work: str) -> int:
    """계획 범위의 코드 언어가 상태 기록 첫 줄의 켜진 언어 목록에 드는가 — fz-plan 이 범위 파일을 쓴 직후와 Gate 1 에 부른다.

    - Important: 확장자 → 언어는 워커 점검의 `LANG_EXTS` · `target_side` 를 그대로 쓴다(표가 둘이 되면 두 판정이 어긋난다).
      첫 줄도 워커 점검의 판독기(`read_tools_md`)로 읽는다 — 미덮임 표지는 첫 줄 밖 한 줄로만 받는다(첫 줄의 꼴을 바꾸지 않는다).
    - Returns: OK · VIOLATION(미덮임 언어가 남았다) · UNRUN(첫 줄을 못 읽었다 — 폴더 · 파일 없음 포함) · UNDETERMINED(범위가 아직 없다 — 통과 아님).
    """
    import fz_wf_metrics as wfm   # 여기서만 싣는다 — 이 파일을 import 하는 소비자(정문 · render)에 계측기를 들이지 않는다
    tools = os.path.join(work, "evidence", "tools.md")
    state = wfm.read_tools_md(tools)
    if state is None:
        log(f"UNRUN: {tools} 첫 줄을 못 읽었다(폴더 · 파일 없음 · 두 꼴 밖) — `--profile plan` 검사부터 통과시킨다")
        return UNRUN
    paths = scope_paths(work)
    if not paths:
        print("언어 덮임 검사 — 미판정: 범위가 아직 없다 — plan/read-scope.txt · plan/write-scope.txt(한 줄 1경로)를 쓴 뒤 다시 부른다 (⛔ 통과 아님)")
        return UNDETERMINED
    if state["state"] == "unused":
        print(f"언어 덮임 검사 — Serena 미사용 기록(사유: {state['reason']}) · 대조할 켜진 언어가 없다")
        return OK
    exts = {e for x in state["langs"] if x in wfm.LANG_EXTS for e in wfm.LANG_EXTS[x]}
    miss = {}
    for p in paths:
        if wfm.target_side(p, exts) == "uncovered":
            ext = os.path.splitext(p)[1].lower()
            miss.setdefault(next(x for x, es in wfm.LANG_EXTS.items() if ext in es), []).append(p)
    marked = set()
    for ln in open(tools, encoding="utf-8", errors="replace").read().splitlines():
        m = UNCOVERED_MARK.match(ln)
        if m:
            marked |= {x.lower() for x in m.group(1).split(", ")}
    left = {x: ps for x, ps in miss.items() if x not in marked}
    print(f"언어 덮임 검사 — 켜진 언어 {', '.join(state['langs']) or '없음'} · 범위 {len(paths)}줄 · 미덮임 {len(miss)}종(표지 {len(miss) - len(left)})")
    for x, ps in sorted(left.items()):
        print(f"  ✗ {x} 파일이 범위에 있는데 켜진 언어 목록에 없다({fz_readers.first_n(ps, 3)}) — 그 언어를 켜고 첫 줄을 다시 적거나 "
              f"첫 줄은 그대로 두고 둘째 줄 이후에 `[Serena 미덮임 {x} — <사유>]` 한 줄")
    if left:
        print(f"    켜는 법: 대상 트리의 `.serena/project.yml`(`project.local.yml` 이 언어를 정했으면 그 파일) 의 `language_servers` 에 {', '.join(sorted(left))} 를 더하고(옛 칸 `language` · `languages` 뿐이면 그 언어도 함께 옮긴다), 심볼 서버를 다시 연결하고(`/mcp`), "
              "활성화를 다시 부르고(그 도구가 없으면 서버가 이미 켠 것이다), 켜진 언어로 첫 줄을 다시 적는다 — 다시 연결하지 않으면 이미 켠 트리의 언어는 그대로다")
    bad_index = False
    packs = [p for p in lang_packs.packs() if p.language in state["langs"] and lang_packs.hook("index_outside", [p])]   # 색인이 언어의 일부 파일만 덮는 팩만 이 판정을 준다
    if packs:
        try:
            root = json.load(open(os.path.join(work, "target.json"), encoding="utf-8")).get("root")
        except (OSError, ValueError, AttributeError):
            root = None
        n = sum(f(root if isinstance(root, str) else None, paths) for f in lang_packs.hook("index_outside", packs))
        names = ", ".join(p.language for p in packs)
        marks = [int(m.group(1)) for m in map(INDEX_OUT_MARK.match, open(tools, encoding="utf-8", errors="replace").read().splitlines()) if m]
        if n or marks:
            print(f"색인 밖 검사 — 범위의 {names} 파일 중 언어 서버의 색인 안이라고 확인되지 않은 파일 {n}개 · 표지 {marks or '없음'}")
        if (n and marks != [n]) or (not n and marks):
            bad_index = True
            print(f"  ✗ 언어 서버가 색인하지 않았을 수 있는 파일이 {n}개다 — 그 파일은 심볼 도구 대신 grep 으로 대조하고 첫 줄 밖에 "
                  f"`[색인 밖 {n} — grep 대조]` 한 줄을 적는다(수가 다르면 다시 센다 · F-854)" if n else
                  f"  ✗ 범위에 색인 밖 {names} 파일이 없다 — 남은 `[색인 밖 …]` 표지 줄을 지운다(F-854)")
    return VIOLATION if left or bad_index else OK


def error_path_problems(work: str) -> list:
    """⑤ 에러 전파 주장 — 층마다 코드 인용 · catch 층은 본문까지(F-009). 파일이 없으면 주장이 없는 것이다."""
    p = os.path.join(work, "evidence", "error-paths.md")
    if not os.path.isfile(p):
        return []
    bad, claim, layers = [], None, []

    def close():
        if claim is None:
            return
        if not layers:
            bad.append(f"error-paths: 주장 '{claim[:40]}' 에 층이 없다 — 체인의 층을 적는다")
        cited = 0
        for n, label, rest in layers:
            m = CITE.search(rest)
            if not m:
                bad.append(f"error-paths: '{claim[:40]}' 층 {n}{label} 인용 없음 — 파일:줄 과 코드를 적는다(읽지 않은 층은 확정 근거가 아니다)")
            elif "catch" in m.group(1) and not CATCH_BODY.search(m.group(1)):
                bad.append(f"error-paths: '{claim[:40]}' 층 {n}{label} catch 본문 미인용 — catch 의 부수효과가 결론을 뒤집을 수 있다")
            else:
                cited += 1
        print(f"  에러 전파 주장 '{claim[:40]}': 인용 {cited}/{len(layers)} 층")
    for ln in open(p, encoding="utf-8").read().split("\n"):
        h = CLAIM_HEAD.match(ln)
        if h:
            close()
            claim, layers = h.group(1), []
            continue
        m = LAYER.match(ln.strip())
        if m and claim is not None:
            layers.append((m.group(1), m.group(2).rstrip(), m.group(3)))
    close()
    return bad


SYMBOL_TOOL_OUT = re.compile(r"^[-*\s]*심볼 도구 (?:대체|실패)[ \t]*[:：—–-][ \t]*\S", re.M)   # 사유는 같은 줄에 있다 — `\s` 는 줄바꿈도 삼켜 다음 줄의 제목을 사유로 읽는다
IMPACT_HEAD = ("심볼", "글자 검색", "심볼 도구", "글자 검색에만", "심볼 도구에만")
UNMEASURED = ["-"] * 3   # 심볼 도구로 못 잰 행의 뒤 세 칸 — 0(없음)과 다르다


def impact_scan_rows(text: str):
    """영향 스캔 문서 → (본문 행의 칸, 문제 한 줄 또는 None). 마감 검사와 집계(`fz_telemetry_report.py`)가 함께 쓴다.

    표 하나와 사유 줄만 받는다 — 보기인지 나뉜 행인지 글로 가르지 않는다. 어느 쪽이든 조용히 빼거나 세면 못 잰 행이 숨는다.
    """
    lines = text.splitlines()
    at = [i for i, ln in enumerate(lines) if ln.lstrip().startswith("|")]
    if any(fz_readers.fence_mask(lines)) or at and at[-1] - at[0] >= len(at):
        return [], "impact-scan: 표 하나와 사유 줄만 둔다 — 나뉜 행은 표에 붙이고 보기와 코드 블록은 지운다"
    rows = [fz_readers.md_cells(lines[i]) for i in at]
    if len(rows) < 2 or tuple(rows[0]) != IMPACT_HEAD or not all(set(c) <= set("-: ") for c in rows[1]):
        return [], "impact-scan: 머리가 `| " + " | ".join(IMPACT_HEAD) + " |` 와 그 아래 구분선이 아니다"
    return rows[2:], None if rows[2:] else "impact-scan: 행이 없다 — 심볼마다 한 행을 적거나 파일을 지운다"


def impact_scan_problems(work: str) -> list:
    """⑦ 영향 스캔 대조 표(evidence/impact-scan.md)의 꼴 — 칸 수 · 숫자(또는 못 잰 행) · 한쪽에만 ≤ 그쪽 건수. 파일이 없으면 [] 와 알림 한 줄."""
    p = os.path.join(work, "evidence", "impact-scan.md")
    if not os.path.isfile(p):
        print("  영향 스캔 표(evidence/impact-scan.md) 없음 — 꼴 검사를 건너뛴다(통과)")
        return []
    text = open(p, encoding="utf-8").read()
    body, problem = impact_scan_rows(text)
    if problem:
        return [problem]
    bad = []
    nums = [r for r in body if len(r) == len(IMPACT_HEAD) and all(re.fullmatch(r"\d+", c) for c in r[1:3])]
    unmeasured = [r[0] for r in body if len(r) == len(IMPACT_HEAD) and r[2:] == UNMEASURED]
    reason = SYMBOL_TOOL_OUT.search(text)
    if unmeasured and not reason:
        bad.append(f"impact-scan: 못 잰 행이 {len(unmeasured)}개({fz_readers.first_n(unmeasured, 3)})인데 까닭이 없다 — 표 밖에 `심볼 도구 대체: <사유>` 한 줄을 적는다")
    # 못 잰 행이 있으면 사유 줄은 그 행의 것이다 — 함께 적은 숫자 행의 0 은 양성 대조가 있어야 한다
    if not any(int(r[1]) and int(r[2]) for r in nums) and (any(not int(r[2]) for r in nums) if unmeasured else not reason):
        bad.append("impact-scan: 글자 검색과 심볼 도구가 함께 1건 이상 찾은 행이 없다 — 양성 대조가 없으면 심볼 도구의 0 은 '참조 없음' 이 아니라 빈 답일 수 있다. "
                   "찾은 심볼 하나를 대조 행으로 더하거나, 도구로 못 쟀으면 뒤 세 칸을 `-` 로 적고 표 밖에 `심볼 도구 대체: <사유>` 한 줄을 적는다(F-1116)")
    for r in body:
        name = r[0] if r else "?"
        if len(r) != len(IMPACT_HEAD) or not name:
            bad.append(f"impact-scan: '{name}' 행의 칸이 {len(r)}개다(5개 · 심볼 이름 필요)")
            continue
        if re.fullmatch(r"\d+", r[1]) and r[2:] == UNMEASURED:
            continue
        if not all(re.fullmatch(r"\d+", c) for c in r[1:]):
            bad.append(f"impact-scan: '{name}' 행의 건수 칸이 음이 아닌 정수가 아니다 — {r[1:]} (심볼 도구로 못 쟀으면 글자 검색 건수는 적고 뒤 세 칸을 모두 `-` 로)")
            continue
        grep_n, sym_n, grep_only, sym_only = (int(c) for c in r[1:])
        if grep_only > grep_n or sym_only > sym_n:
            bad.append(f"impact-scan: '{name}' 행의 한쪽에만 있는 수가 그쪽 건수보다 크다 — 칸 순서를 확인한다")
        elif grep_n - grep_only != sym_n - sym_only:
            bad.append(f"impact-scan: '{name}' 행의 두 쪽이 가리키는 공통 자리 수가 다르다({grep_n - grep_only} ≠ {sym_n - sym_only}) — 두 집합의 수가 아니다")
    print(f"  영향 스캔 표: {len(body)}행")
    return bad


def test_run_check(work: str, tier_arg) -> int:
    """F-580 — PR 이 더한 테스트를 돌린 기록. Deliver 앞에 부른다(review.json 이 생긴 뒤)."""
    if not os.path.isdir(work):
        log(f"UNRUN: WORK_DIR 없음 — {work}")
        return UNRUN
    tier = tier_arg if tier_arg is not None else tier_file(work)
    if tier is None:
        log("UNRUN: Tier 미상 — --tier 가 없고 tier.txt 를 읽지 못했다")
        return UNRUN
    if tier == 0:
        print("PR 테스트 기록 검사 — Tier 0 · 대상 아님(Tier 1 이상)")
        return OK
    if "test-run" in skipped_ids(work):   # 사유를 적은 미실행은 risk.json 판독과 무관하게 통과 — risk_scan 이 결정적으로 실패한 diff 의 탈출구
        print(f"PR 테스트 기록 검사 — Tier {tier} · skipped test-run(사유 있음)")
        return OK
    try:
        risk = json.load(open(os.path.join(work, "risk.json"), encoding="utf-8"))
    except (OSError, ValueError) as e:
        log(f"UNRUN: risk.json 판독 불가 — {type(e).__name__} · pr_tests 를 모르면 0개로 읽지 않는다(gather 재수집)")
        return UNRUN
    tests = risk.get("pr_tests") if isinstance(risk, dict) else None
    if not isinstance(tests, list):
        log("UNRUN: risk.json 에 pr_tests 가 없다 — risk_scan.py 가 이 판보다 낡았거나 실패했다(gather 재수집)")
        return UNRUN
    print(f"PR 테스트 기록 검사 — Tier {tier} · pr_tests {len(tests)}개")
    if not tests:
        return OK
    try:
        review = json.load(open(os.path.join(work, "review.json"), encoding="utf-8"))
    except (OSError, ValueError):
        review = None
    run = review.get("testRun") if isinstance(review, dict) else None
    if (isinstance(run, str) and run.strip()) or "test-run" in skipped_ids(work):
        return OK
    print(f"  ✗ pr_tests {len(tests)}개({', '.join(str(t.get('path')) for t in tests[:3] if isinstance(t, dict))}) 를 돌린 기록이 없다 — "
          "review.json `testRun` 에 결과 한 줄(통과 · 실패 건수 · 미실행 사유) 또는 evidence/skipped.md 에 `- test-run: <사유>`")
    return VIOLATION


def _risk_scan(path=None):
    """피어 리뷰의 hunk 판독 · 감지 표(risk_scan.py)를 자기 위치 기준 경로로 싣는다 — cwd · sys.path 와 무관(F-1018). path = 시험용 대체 경로."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("fz_risk_scan", path or RISK_SCAN)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def stack_calls() -> dict:
    """언어 팩의 플러그인 참조 문서에서 `## <플러그인>` 절 → 그 절 `**호출**:` 의 스킬 이름 — 감지 표의 플러그인 칸을 상태 줄의 스택 스킬 이름과 잇는다."""
    out = {}
    for doc in _risk_scan().pack_docs():
        cur = None
        for ln in doc:
            if ln.startswith("## "):
                cur = ln[3:].strip()
            elif cur and (m := CALL_LINE.search(ln)):
                out.setdefault(cur, m.group(1).lstrip("/"))
    return out


def md_section(text: str, head):
    """`head` 가 맞는 첫 제목 줄의 절 본문(같은 수준 이하의 다음 제목 전까지) — 그런 제목이 없으면 None."""
    lines = text.splitlines()
    for i, ln in enumerate(lines):
        m = re.match(r"(#{1,6})\s", ln)
        if not (m and head.search(ln)):
            continue
        body = []
        for nxt in lines[i + 1:]:
            m2 = re.match(r"(#{1,6})\s", nxt)
            if m2 and len(m2.group(1)) <= len(m.group(1)):
                break
            body.append(nxt)
        return "\n".join(body)
    return None


def table_rows(sec) -> list:
    """절 속 표의 칸 목록(머리 행 포함 · 구분 줄 제외)."""
    return [fz_readers.md_cells(ln) for ln in (sec or "").splitlines() if ln.lstrip().startswith("|") and not TABLE_SEP.match(ln)]


def dispositions(text) -> list:
    """처분 표의 행 → [(처분 앞의 칸들, 고침 · 닫음 · 물음)]. `Lead 처분` 절이 있는 글은 그 절만 읽는다.
    머리가 있는 표는 `처분` 칸만 본다 — 그 칸이 없으면 처분 표가 아니고, 비어 있으면 처분하지 않은 행이다. 머리에 `id` 칸(`지적 ID` 도)이 있으면 앞 칸은 그것 하나다.
    머리가 없으면 처분 낱말로 시작하는 첫 칸이 그 행의 처분이다. 뒤 칸에 나오는 `고침` 은 설명이다."""
    sec = md_section(text or "", LEAD_HEAD)
    out, at, key, lines = [], None, None, (text or "" if sec is None else sec).splitlines()   # at = 처분 칸 자리(None = 머리 없음 · -1 = 머리에 없음)
    for ln, below in zip(lines, [*lines[1:], ""]):
        c = fz_readers.md_cells(ln) if ln.lstrip().startswith("|") else None
        if c is None or TABLE_SEP.match(ln):
            at, key = (at, key) if c else (None, None)
        elif TABLE_SEP.match(below):
            head = [x.strip("`* ").lower() for x in c]
            at = next((n for hit in (str.__eq__, str.endswith, str.startswith) for n, x in enumerate(head) if hit(x, "처분")), -1)
            key = next((n for n, x in enumerate(head) if x.split()[-1:] == ["id"]), None)
        else:
            got = [(n, m.group()) for n, x in enumerate(c) for m in [re.match(r"(?:고침|닫음|물음)(?![가-힣])", x)] if n and m and at in (None, n)]
            out += [(c[:got[0][0]] if key is None else c[key:key + 1], got[0][1])] if got else []
    return out


def fix_shape_problems(art: str) -> list:
    """F-1114 — `고침` 행마다 같은 기제를 다른 입력으로 찔러 본 줄이 있는가. 지적된 꼴 하나만 막은 수리가 옆 꼴에서 두 번 더 샜다."""
    fixed = [c[0] for c, said in dispositions(md_section(art, LEAD_HEAD)) if said == "고침"]
    items = [ln for ln in (md_section(art, FIX_SHAPES_HEAD) or "").splitlines() if STEP_ITEM.match(ln) and ("→" in ln or re.search(r"없음\s*[—–-]\s*\S", ln))]
    miss = [i for i in fixed if not any(re.search(rf"(?<![\w-]){re.escape(i)}(?![\w-])", ln) for ln in items)]
    return [f"`## 같은 기제 · 다른 입력 꼴` 절에 {', '.join(miss)} 의 줄이 없다 — 고친 지적마다 `- <id>: <다른 입력 꼴> → <시도 결과>`, "
            "다른 꼴이 없으면 `- <id>: 없음 — <사유>`(F-1114)"] if miss else []


def branch_states(cell: str) -> list:
    """확인 칸의 `갈래 = 확인` → [(갈래, 돈다 · 화면으로만 봄 · 안 봄)]. 시험 이름이 화면보다 먼저다."""
    return [(name.strip(), "돈다" if TEST_REF.search(how) else "화면으로만 봄" if "화면" in how else "안 봄") for name, how in BRANCH_CHECK.findall(cell)]


def requirement_problems(art: str) -> tuple:
    """F-1297 — 요구 부합 표에서 갈래가 여럿인 요구를 시험 이름 하나로 덮은 행. (위반, 갈래별 상태 줄) · 표가 없으면 볼 것이 없다."""
    bad, seen = [], []
    for r in table_rows(md_section(art, REQ_HEAD)):
        if len(r) < 3 or r[:3] == REQ_COLS:
            continue
        got, many = branch_states(r[2]), MANY_BRANCHES.search(r[0])
        seen += [f"{r[0][:40]} — {name}: {state}" for name, state in got if many]
        if not got and TEST_REF.search(r[2]) and many:
            bad.append(f"요구 '{r[0][:40]}' 는 갈래가 여럿인데 확인 칸이 시험 이름뿐이다 — 그 시험의 인자 · 고정값을 열어 갈래마다 "
                       "`<갈래> = <시험 이름 | 화면 | 안 봄>` 으로 적는다(F-1297)")
    return bad, seen


def doc_comment_problems(art: str, by_file: dict) -> tuple:
    """F-1245 — 추가된 문서 주석 가운데 API 동작(위아래 · 앞뒤 · 순서 · 호출 시점)을 말하는 줄은 출처와 대조한다. (위반, 대조할 줄)"""
    lines = [f"{p}: {ln.strip()[:110]}" for p, added in by_file.items() for ln in added
             if DOC_COMMENT.match(ln) and API_ORDER.search(ln) and (p.lower().endswith(BLOCK_COMMENT_EXT) or not STAR_LINE.match(ln))]
    rows = [r for r in table_rows(md_section(art, DOC_HEAD))[1:] if len(r) >= 3 and r[0] and DOC_SOURCE.search(r[1]) and re.match(r"맞음|고침", r[2])]
    return ([f"`## 문서 주석 대조` 표에 줄마다 한 행이 없다(대조할 줄 {len(lines)} · 채운 행 {len(rows)}) — `| 줄 | 출처 | 판정 |` 에 "
             "API 문서 원문이나 코드 자리를 대고 `맞음` · `고침` 을 적는다(F-1245)"] if len(rows) < len(lines) else []), lines


def lead_table_problems(art: str) -> list:
    """F-1050 — `## Lead 처분` 표의 위반 문장들(울타리 밖 글 `art`). 정확성 지적을 닫은 행은 같은 행에 재현 명령과 결과 —
    `재현 불가` 도 같다: 시도한 명령과 그 결과가 없으면 한 길만 막은 사유가 사실로 퍼진다(F-1113)."""
    sec = md_section(art, LEAD_HEAD)
    if sec is None:
        return ["`## Lead 처분` 절이 없다 — `| id | 심각도 | 처분 | 재현 |` 표 · Lead 지적이 없으면 본문 `없음` 한 줄(F-1050)"]
    lines = [ln.strip() for ln in sec.splitlines() if ln.strip()]
    if lines == ["없음"]:
        return []
    rows = table_rows(sec)
    if not rows or [c.lower() for c in rows[0]] != LEAD_COLS or len(rows) == 1:
        return ["`## Lead 처분` 표가 `| id | 심각도 | 처분 | 재현 |` 머리와 행 하나 이상이 아니다 · 지적이 없으면 본문 `없음` 한 줄(F-1050)"]
    bad = []
    for r in rows[1:]:
        if len(r) != 4:
            bad.append(f"Lead 처분 행 칸이 넷이 아니다 — {' | '.join(r)[:80]!r}")
            continue
        why, repro = f"{r[2]} {r[3]}", bool(REPRO_CMD.search(r[3]) and REPRO_RESULT.search(r[3]))
        excuse = fz_readers.cost_excuse(why)
        if not DISPOSITION.match(r[2]):
            bad.append(f"Lead 처분 {r[0]}: 처분 '{r[2][:40]}' 가 고침 · 닫음 · 물음 중 하나로 시작하지 않는다(modules/mode-gate.md § 지적 닫기)")
        elif CLOSED.match(r[2]) and excuse:
            bad.append(f"Lead 처분 {r[0]}: '{excuse}' 는 닫는 근거가 아니다 — 피한 변경의 크기를 적어 `물음` 으로 돌리거나 넘긴 티켓을 적는다")
        elif r[2].startswith("물음") and not ASK_SIZE.search(why):
            bad.append(f"Lead 처분 {r[0]}: `물음` 에 피한 변경의 크기(파일 수 · 줄 수)가 없다")
        elif CLOSED.match(r[2]) and not repro and (CORRECTNESS.search(r[1]) or UNREPRO.search(r[3])):
            bad.append(f"Lead 처분 {r[0]}: '{r[2]}' 인데 같은 행에 재현 명령(백틱)과 결과(rc · exit · 출력:)가 없다 — 재현하지 못했으면 "
                       "`재현 불가: <사유>` 뒤에 시도한 명령과 그 결과를 적는다(F-1050 · F-1113)")
        elif CLOSED.match(r[2]) and not (CODE_REF.search(why) or repro):
            bad.append(f"Lead 처분 {r[0]}: `닫음` 에 지적이 틀렸다는 근거(`파일:줄` 또는 재현 명령과 결과)가 없다")
        ask, said = r[2].startswith("물음"), f"{r[2]} {r[3].split('형제 경로')[0]}"   # `해당 없음` 의 사유에 든 말은 넘긴 까닭이 아니다
        free = ask and not any(p.search(said) for p in (fz_readers.COST_EXCUSE, REACH))   # 티켓이 적혀 있어도 비용을 든 물음이다
        if (ask or CLOSED.match(r[2]) and REACH.search(why)) and not (SIBLING.search(r[3]) or free and SIBLING_NONE.search(r[3])):
            bad.append(f"Lead 처분 {r[0]}: 비용이나 도달로 넘기는 행이다 — 같은 입력을 이미 다루는 옆 경로를 찾아 재현 칸에 ``형제 경로: `명령` → 결과`` 를 적는다"
                       + (" · 비용이나 도달과 상관없는 물음이면 `형제 경로: 해당 없음 — 정할 것: <사용자가 고를 것>`" if free else "") + "(F-1436)")
    return bad


def eye_rows(text: str) -> dict:
    """눈 이름 → `GPT` · `새 Claude` · `불능`(띄우지 못했다). 문법 밖 줄은 없는 줄이다 — `안 봤다` 를 본 것으로 읽지 않는다."""
    return {m.group(1): m.group(2) or "불능" for m in EYE_ROW.finditer(text)}


def eyes_problems(art: str, diff) -> list:
    """산출물이 적은 눈의 수와 줄이 같은 diff 로 다시 잰 값과 맞는가 — 본 것만 적는다. diff 가 None 이면 수는 적힌 대로 두고 줄만 본다."""
    m = EYES_LINE.search(art)
    want = (int(m.group(1)) if m else 1) if diff is None else mode_gate.evaluate(["eyes", "--diff", diff])[1].get("eyes") or 2   # 못 쟀으면 많은 쪽
    if not m or int(m.group(1)) != want:
        return [f"`눈: {want} — <사유>` 줄이 없거나 값이 다르다(적힌 값 {m.group(1) if m else '없음'} · modules/mode-gate.md § 몇 명이 보나)"]
    rows = eye_rows(art)
    return [f"`- {name}: …` 줄이 없거나 값이 `GPT` · `새 Claude — 사유` · `[검증 불능 — 사유]` 가 아니다" for name in ("코드 눈", "구조 눈")[:want] if name not in rows]


def plan_eye_check(path: str) -> int:
    """계획을 만들지 않은 쪽이 봤는가 — fz-plan 이 `plan/verify-result.md` 에 적는 `- 계획 눈: …` 줄. 파일이 없으면 판정 불가(2)."""
    if not os.path.isfile(path):
        log(f"UNRUN: 검증 결과 파일 없음 — {path} (누가 계획을 봤는지 알 수 없다 · 통과 아님)")
        return UNRUN
    ok = "계획 눈" in eye_rows(fz_readers.outside_fences(open(path, encoding="utf-8", errors="replace").read()))
    print(f"계획 눈 검사 — {os.path.basename(path)}")
    if not ok:
        print("  ✗ `- 계획 눈: GPT` · `- 계획 눈: 새 Claude — 사유` · `- 계획 눈: [검증 불능 — 사유]` 줄이 없다(fz-plan 2.2 · 2.3)")
    return OK if ok else VIOLATION


def written_at_once(path: str) -> int:
    """F-1342 — 같은 폴더의 Step 기록이 한꺼번에 저장됐으면 그 수, 아니거나 시각을 믿을 수 없으면(계획 파일이 앞서지 않은 사본) 0."""
    code = os.path.dirname(os.path.abspath(path))
    at = lambda pat: [os.path.getmtime(p) for p in glob.glob(pat) if os.path.isfile(p)]   # noqa: E731
    steps = at(os.path.join(glob.escape(code), "step-*.md"))
    plan = at(os.path.join(glob.escape(os.path.dirname(code)), "plan", "*"))
    return len(steps) if len(steps) > 2 and max(steps) - min(steps) <= 60 and plan and min(steps) - min(plan) > 600 else 0


def step_artifact_check(path: str, need_eye: bool = False, diff=None) -> int:
    """F-1051 — Step 산출물의 `## 같은 판정에 닿는 다른 입력 꼴` 칸(울타리 밖 목록 · 사유 있는 없음) · F-1075 — `경계:` 줄."""
    if not os.path.isfile(path):
        log(f"UNRUN: Step 산출물 없음 — {path} (경로를 확인한다 · 통과 아님)")
        return UNRUN
    # 울타리 밖만 본다 — 인용한 예시 속 목록은 칸이 아니다
    text = fz_readers.outside_fences(open(path, encoding="utf-8", errors="replace").read())
    sec, bad = md_section(text, STEP_SHAPES_HEAD), []
    shapes_hint = "새 판정 · 분기마다 인자 꼴 · 울타리 · ID 자릿수 · 병렬 · 상태 조합 중 해당하는 꼴을 적는다(F-1051)"
    if sec is None:
        bad.append(("`## 같은 판정에 닿는 다른 입력 꼴` 절이 없다", shapes_hint))
    elif not any(STEP_ITEM.match(ln) or NONE_REASON.match(ln) for ln in sec.splitlines()):
        bad.append(("`## 같은 판정에 닿는 다른 입력 꼴` 절에 울타리 밖 목록 항목도 `없음 — <사유>` 도 없다", shapes_hint))
    if not any(STEP_BOUNDARY.match(ln) for ln in text.splitlines()):
        bad.append(("울타리 밖 `경계:` 줄이 없거나 값이 틀렸다",
                    "`경계: --step rc=<N>` · `경계: 전체 <커밋>` · `경계: 해당 없음 — <사유>` 중 하나로 그 Step 경계 검사를 적는다(F-1075)"))
    live = STRUCK.sub("", text)
    try:
        own = {} if need_eye or not diff else measure_tools(open(diff, encoding="utf-8", errors="replace").read())   # need_eye 의 diff 는 작업 전체다 — 그 대조는 revert_table_check 가 한다
    except OSError as e:
        log(f"UNRUN: diff 판독 불가 — {diff}: {type(e).__name__} (판정 불가 · 통과 아님)")
        return UNRUN
    tool = next((m.group(0) for m in (measure_code().search(live), MEASURE_WORDS.search(live)) if m), None) or next(iter(own.values()), None)
    if tool and not MEMORY_LINE.search(live):
        bad.append((f"측정 · 렌더 · 파서 도구를 더했는데(`{tool[:50]}`) `메모리 검색:` 줄이 없다", MEMORY_HINT))
    for ln in live.splitlines():
        if PLAN_DROPPED.search(ln) and not CODE_REF.search(ln) and not RAN.search(ln):
            bad.append((f"구현하지 않은 계획 기대값에 실측 근거가 없다: {ln.strip()[:90]}",
                        "그 시점을 알리는 호출을 찾아 읽은 `파일:줄` 이나 `실행: <명령 · 결과>` 를 같은 줄에 적는다(F-1167)"))
    at_once = written_at_once(path) if need_eye and not STEP_AT_ONCE.search(text) else 0
    if at_once:
        bad.append((f"Step 기록 {at_once}장이 1분 안에 저장됐다", "재지 않은 값을 지운다. 잰 기록이 따로 있으면 마지막 Step 에 `기록 시점: 한꺼번에 — <그 기록의 자리>` 를 적고, "
                    "없으면 마감하지 않은 것으로 보고한다(F-1342)"))
    if need_eye and not STEP_HANDED.search(text):
        bad += [(b, "만들지 않은 쪽이 봤으면 `눈: <수> — <사유>` 와 눈마다 한 줄, 바로 이어지는 리뷰가 보면 `눈: fz-review 로 넘김`(fz-code 8.5)") for b in eyes_problems(text, diff)]
    print(f"Step 산출물 칸 검사 — {os.path.basename(path)}")
    for b, hint in bad:
        print(f"  ✗ {b} — {hint}")
    return VIOLATION if bad else OK


MEMORY_HINT = "쓰기 전에 메모리 · 조사 도구 인덱스를 그 도구 낱말로 찾고 `메모리 검색: <낱말> → <파일 | 0건>` 을 적는다(F-1242)"


def measure_code():
    """측정 코드를 찾는 식 — 이름 꼴과 언어 팩마다의 측정 API."""
    return re.compile("|".join([MEASURE_NAME, *(x for xs in lang_packs.hook("MEASURE_CODE") for x in xs)]))


def measure_tools(diff_text: str) -> dict:
    """측정 도구를 더한 파일 → 걸린 글(파일마다 하나)."""
    rs, out, code = _risk_scan(), {}, measure_code()
    for path, lines in rs.added_lines_by_file(diff_text)[0].items():
        m = next(filter(None, (code.search(ln) or rs.TEST_PATH.search(path) and HELPER_CODE.search(ln) for ln in lines)), None)
        if m and mode_gate.kind_of(path, rs) in ("code", "test"):
            out[path] = m.group(0)
    return out


def shrinks_to(old: list, new: list) -> bool:
    """지운 줄의 낱말에서 조건 아닌 낱말만 빼면 더한 줄의 낱말이 되는가."""
    rest, lost = iter(old), Counter(old) - Counter(new)
    return bool(lost) and all(w in rest for w in new) and not any(COND_WORD.fullmatch(w) for w in lost)   # 차례를 지킨 부분 나열


def only_shrunk(lines: list, gone: list) -> list:
    """더한 줄마다 지운 줄(낱말 목록) 하나를 줄인 것인가(F-1364) → 참 · 거짓 목록. 빈 줄은 참이다. 지운 줄 하나는 더한 줄 하나와만 짝짓는다 — 한 줄을
    둘로 늘린 자리의 둘째 줄은 새 동작이다. 짝이 겹치면 앞의 짝을 옮겨 자리를 낸다 — 더한 줄의 순서로 결과가 갈리지 않는다."""
    new = [tuple(LINE_WORDS.findall(ln)) for ln in lines]
    fits = {n: [j for j, old in enumerate(gone) if shrinks_to(old, n)] for n in set(new) if n}
    owner, mine, full = {}, {}, set()   # 지운 줄 → 더한 줄 · 그 반대 · 더는 자리가 없는 꼴(같은 꼴의 다음 줄도 없다)
    for i, n in enumerate(new):
        via, queue, free = {}, [i] if n and n not in full else [], None
        for k in queue:   # 훑는 동안 늘어난다
            free = next((j for j in fits[new[k]] if j not in owner), None)
            if free is not None:
                via[free] = k
                break
            for j in fits[new[k]]:
                if j not in via:
                    via[j] = k
                    queue.append(owner[j])
        if free is None:
            full.add(n)
        while free is not None:   # 온 길을 되짚어 짝을 하나씩 옮긴다
            k = via[free]
            owner[free] = k
            mine[k], free = free, mine.get(k)
    return [not n or i in mine for i, n in enumerate(new)]


# 파이썬 스크립트 안 자체 시험의 이름 — 닫힌 목록이다. `self_test_total`(남의 시험 수를 읽는 함수) · `_row_cells`(표를 읽는 함수)처럼 비슷한 이름의 제품 코드가 있어 넓히지 않는다
SELF_TEST_HEAD = re.compile(r"(?:async\s+)?def\s+_?self_?test(?:_cases|_cells)?\s*\(|(?:[A-Z]\w*_)?(?:CASES|CELLS)\s*[:=]")


def self_test_spans(src: str):
    """파이썬 소스의 0열 자체 시험(함수 · 칸 목록)이 차지한 줄 번호. 구문을 읽지 못하면 None."""
    try:
        tree = ast.parse(src)
    except (SyntaxError, ValueError):
        return None
    out = set()
    for n in tree.body:
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
            heads = [f"def {n.name}("]
        elif isinstance(n, (ast.Assign, ast.AnnAssign)):
            heads = [f"{t.id} =" for t in (n.targets if isinstance(n, ast.Assign) else [n.target]) if isinstance(t, ast.Name)]
        else:
            continue
        if any(SELF_TEST_HEAD.match(h) for h in heads):
            out.update(range(min([n.lineno] + [d.lineno for d in getattr(n, "decorator_list", [])]), n.end_lineno + 1))
    return out


def self_test_lines(path: str, hunks: list, new: dict, sources=()) -> set:
    """diff 의 새 쪽 줄 가운데 파이썬 자체 시험 안에 있는 줄 번호 — 시험을 지키는 시험은 묻지 않는다(F-1364).

    `sources`(경로 → 글)가 준 글이 diff 의 새 쪽과 같으면 구문으로 읽는다. 아래는 맞는 글이 없을 때의 길이다.
    자리는 hunk 머리에 git 이 적은 이름에서 시작해 0열 문장을 만날 때마다 바꾼다. 이름을 모르는 자리는 시험이 아니다(묻는 쪽이 안전하다).
    그 이름은 옛 파일의 것이지만, 새 파일에서 그 자리를 감싼 선언이 달라졌으면 달라진 선언 줄이 같은 diff 의 앞 hunk 에 있다 — 앞 hunk 가 그 이름 줄을 담았거나 같은 이름 아래였으면 앞 hunk 끝의 판정을 잇는다(시험 함수의 이름을 바꾸거나 둘로 나눈 diff).
    ⛔ diff 만 볼 때의 한계: 여러 줄 문자열의 0열 글도 문장으로 읽는다 — 제품 함수의 문자열 안에 `def self_test(` 가 0열로 있으면 그 hunk 의 뒤 줄을 묻지 않는다."""
    if not path.endswith(".py"):
        return set()
    for source in sources:
        src = source(path)
        rows = src.split("\n")
        if src and all(n <= len(rows) and rows[n - 1] == ln for n, ln in new.items()):
            spans = self_test_spans(src)
            if spans is not None:
                return spans & set(new)
    out, inside, was, before = set(), False, "", []
    for h in hunks:
        start, size, name = re.match(r"@@ -\S+ \+(\d+)(?:,(\d+))? @@ ?(.*)", h["text"][0]).groups()
        name = name.strip()
        if not name or name != was and not any(x.startswith(name) for x in before):
            inside = bool(SELF_TEST_HEAD.match(name))
        was, before = name, h["text"][1:]
        for n in range(int(start), int(start) + int(size or 1)):
            if re.match(r"[^\s#)\]}]", new.get(n, "")):
                inside = bool(SELF_TEST_HEAD.match(new[n]))
            if inside:
                out.add(n)
    return out


def diff_sources(root, diff_text: str) -> list:
    """diff 의 새 쪽 글을 찾을 자리 — diff 머리의 `index <옛>..<새>` 가 가리키는 git 객체, 그다음 저장소의 지금 파일. 저장소를 모르면 없다.
    객체는 그 diff 가 뜬 바로 그 글이라 커밋 범위의 diff 도, 뜬 뒤 파일을 더 고친 때도 어긋나지 않는다."""
    if not root:
        return []
    from diff_anchors import NEW_HDR_RE, strip_prefix, unquote_path
    blobs, new = {}, ""
    for ln in diff_text.splitlines():
        m, h = re.match(r"index [0-9a-f]+\.\.([0-9a-f]+)", ln), NEW_HDR_RE.match(ln)
        if m:
            new = m[1]
        elif h and new:   # 머리의 첫 `+++` 만 이름이다 — 그 뒤는 본문이다
            blobs[strip_prefix(unquote_path(h[1]))], new = new, ""

    def reviewed(path):
        try:
            r = subprocess.run(["git", "-C", root, "cat-file", "blob", blobs[path]], capture_output=True, timeout=60) if path in blobs else None
            return r.stdout.decode("utf-8", "replace") if r and r.returncode == 0 else ""
        except (OSError, subprocess.SubprocessError):
            return ""

    def current(path):
        try:
            return open(os.path.join(root, path), encoding="utf-8").read()
        except (OSError, UnicodeDecodeError):
            return ""
    return [reviewed, current]


def added_runs(diff_text: str, sources=()) -> dict:
    """시험 · 문서 · 데이터 밖 추가 줄의 이어진 묶음 — {경로: ([(첫 줄, 끝 줄, 첫 코드 글, 묶음 전체 글)], 새 파일인가)}. 빈 줄 · 주석 · import · 닫는 괄호뿐인 묶음과
    같은 파일에서 지운 줄의 낱말을 빼기만 한 묶음, 파이썬 자체 시험 안의 줄(`self_test_lines`)은 뺀다."""
    rs, out = _risk_scan(), {}
    from diff_anchors import line_texts   # risk_scan 이 그 폴더를 sys.path 에 넣었다
    hunks = rs.added_lines_by_file(diff_text)[2]
    fresh = {h["path"] for h in hunks if h["text"][0].startswith("@@ -0,0 ")}
    for path, t in line_texts(diff_text).items():
        if not t["added"] or mode_gate.kind_of(path, rs) != "code":
            continue
        runs = []
        for n in sorted(t["added"] - self_test_lines(path, [h for h in hunks if h["path"] == path], t["new"], sources)):
            ln = t["new"][n]
            if not (runs and runs[-1][1] == n - 1):
                runs.append([n, n, "", ""])
            runs[-1][1], runs[-1][3] = n, runs[-1][3] + ln + "\n"
            if not runs[-1][2] and not re.match(r"\s*(?:$|//|/?\*|#|@?import\b|from \S+ import\b|[)}\]]+[,;]?\s*$)", ln):
                runs[-1][2] = ln.strip()
        if any(r[2] for r in runs):
            context = Counter(ln for n, ln in t["new"].items() if n not in t["added"])
            gone = [LINE_WORDS.findall(ln) for ln in (Counter(t["old"].values()) - context).elements()]
            asked = [(tuple(r), r[3].splitlines()) for r in runs if r[2]]
            shrunk = iter(only_shrunk([ln for _, xs in asked for ln in xs], gone))
            out[path] = ([r for r, xs in asked if not all([next(shrunk) for _ in xs])], path in fresh)
    return out


def revert_table_check(work: str, diff=None, root=None) -> int:
    """F-1302 — 더한 줄 묶음마다 되돌리면 실패하는 시험이 적혔는가(모듈 docstring '되돌림 표')."""
    diff = diff or os.path.join(work, "review", "diff.patch")
    try:
        text = open(diff, encoding="utf-8", errors="replace").read()
    except OSError as e:
        log(f"UNRUN: diff 판독 불가 — {diff}: {type(e).__name__} (판정 불가 · 통과 아님)")
        return UNRUN
    if not re.search(r"^@@ ", text, re.M) and (re.search(r"^\+\+\+ ", text, re.M) or not re.search(r"^diff --git ", text, re.M)):   # 이름 바꿈 · 그림뿐인 diff 는 hunk 가 없는 것이 맞다
        log(f"UNRUN: diff 에 hunk 가 없다 — {diff} (판독 실패 · 통과 아님)")
        return UNRUN
    steps, rows, waived, blank = {}, [], [], []
    later = os.path.basename(diff) == "fix.patch"   # 표의 줄 번호는 처음 diff 의 것이다 — 고친 줄의 번호와 우연히 맞아도 덮은 것이 아니다
    own = os.path.join(work, "review", "self-review.md")   # 구현 기록이 없는 단독 리뷰는 고친 줄의 표를 리뷰 기록에 적는다
    for f in sorted(glob.glob(os.path.join(glob.escape(work), "code", "step-*.md"))) + ([own] if later and os.path.isfile(own) else []):
        steps[os.path.basename(f)] = body = fz_readers.outside_fences(open(f, encoding="utf-8", errors="replace").read())
        sec = md_section(body, REVERT_HEAD)
        rows += [r for r in table_rows(sec) if len(r) >= 2 and r[0] != "더한 줄"]
        waived += [ln.strip() for ln in (sec or "").splitlines() if NONE_REASON.match(ln)]
    proven = [r[0].replace("`", "") for r in rows
              if re.match(r"못 지킴\s*[—–-]\s*\S", r[1]) or (r[1].strip("—-– ") and len(r) > 2 and "실패" in NOT_FAILED.sub("", r[2]))]
    added = added_runs(text, diff_sources(root, text))
    from diff_anchors import resolve_path

    def covers(cell, path, a, b, code, fresh):
        name, at, said = re.match(r"([^:—–]*)(?::([^—–]*))?(?:[—–]\s*(.*))?", cell).groups()
        if resolve_path(name.strip(), added)[0] != path:   # 이름이 같은 파일이 둘이면 어느 것도 덮지 않는다
            return False
        spans = [(int(x), int(y or x)) for x, y in re.findall(r"(\d+)(?:\s*[-–~]\s*(\d+))?", at or "")]
        return not later and any(x <= b and a <= y for x, y in spans) or len((said or "").strip()) > 3 and said.strip() in code or not spans and fresh
    named = lambda path, line: any(resolve_path(w, added)[0] == path for w in re.findall(r"[\w./+@-]+\.\w+", line))   # noqa: E731 — 사유가 이름을 댄 파일만 면제한다
    total = 0
    for path, (runs, fresh) in sorted(added.items()):
        for a, b, first, code in runs:
            total += 1
            if not any(covers(c, path, a, b, code, fresh) for c in proven) and not any(named(path, w) for w in waived):
                blank.append(f"{path}:{a}" + (f"-{b}" if b != a else "") + f" — {first[:80]}")
    print(f"되돌림 표 검사 — 더한 줄 묶음 {total} · 표 {len(rows)}행 · 빈칸 {len(blank)}")
    if waived:
        print("  INFO 표 대신 사유: " + " / ".join(waived))
    for x in blank:
        print(f"  ✗ 빈칸 {x}")
    if blank:
        print("    그 줄을 되돌린 사본에서 새 시험을 돌려 실패를 보고 `| 더한 줄 | 시험 | 본 결과 |` 행을 적는다. 지킬 수 없으면 시험 칸에 `못 지킴 — <사유>`, "
              "뒤 Step 이 줄을 밀었거나 리뷰 뒤에 고친 줄이면 `파일 — <그 줄의 글>`, 표 대신이면 `없음 — <파일 이름과 사유>`(F-1302)")
    tools = []
    for path, got in measure_tools(text).items():
        owners = {n: s for n, s in steps.items() if os.path.basename(path) in s} or steps
        if not any(MEMORY_LINE.search(STRUCK.sub("", s)) for s in owners.values()):
            tools.append(path)
            print(f"  ✗ {path} 에 측정 · 렌더 · 파서 도구를 더했는데(`{got[:50]}`) {' · '.join(sorted(owners)) or 'step-*.md'} 에 `메모리 검색:` 줄이 없다 — {MEMORY_HINT}")
    return VIOLATION if blank or tools else OK


def review_artifact_check(work: str, artifact: str, diff=None, scanner=None) -> int:
    """F-1016 · F-1017 · F-1018 — 리뷰 산출물의 `검증 5` 절과 `스택 스킬 판정` 칸. 두 조건은 따로 잰다(모듈 docstring) · scanner = 시험용 risk_scan.py 경로."""
    if not os.path.isdir(work):
        log(f"UNRUN: WORK_DIR 없음 — {work}")
        return UNRUN
    if not os.path.isfile(artifact):
        log(f"UNRUN: 리뷰 산출물 없음 — {artifact} (경로를 확인한다 · 통과 아님)")
        return UNRUN
    diff = diff or os.path.join(work, "review", "diff.patch")
    try:
        text = open(diff, encoding="utf-8", errors="replace").read()
    except OSError as e:
        log(f"UNRUN: diff 판독 불가 — {diff}: {type(e).__name__} (판정 불가 · 통과 아님)")
        return UNRUN
    if not re.search(r"^(?:diff --git |@@)", text, re.M):
        log(f"UNRUN: diff 에 파일 머리 · hunk 가 없다 — {diff} (판독 실패 · 통과 아님)")
        return UNRUN
    try:
        rs = _risk_scan(scanner)
        by_file = rs.added_lines_by_file(text)[0]
        fix = os.path.join(work, "review", "fix.patch")   # 지적을 고친 줄도 같은 판독으로 잰다 — 반영하며 새로 들어온 주제를 놓치지 않는다(F-1324)
        for p, added in (rs.added_lines_by_file(open(fix, encoding="utf-8", errors="replace").read())[0] if os.path.isfile(fix) else {}).items():
            by_file[p] = [*by_file.get(p, []), *added]
        refs = rs.plugin_refs(by_file)
    except Exception as e:  # noqa: BLE001 — 판독기 적재 · 실행 예외는 환경 실패다 — 조건 불성립(통과)으로 읽지 않고 판정 불가로 낸다
        log(f"UNRUN: risk_scan.py hunk 판독 실패 — {type(e).__name__}: {e}")
        return UNRUN
    if refs is None:
        log("UNRUN: modules/domains/*/plugin-refs.md § 자동 감지 트리거 표를 못 읽었다")
        return UNRUN
    views = sorted(p for p, lines in by_file.items() if any(f(x) for f in lang_packs.hook("is_view", lang_packs.of(p)) for x in lines))
    # 산출물이 인용한 예시(``` 울타리) 속 제목 · 표는 판정 칸이 아니다
    art = fz_readers.outside_fences(open(artifact, encoding="utf-8", errors="replace").read())
    bad = []
    body = (md_section(art, VERIFY5_HEAD) or "").splitlines()
    v5 = [ln for i, ln in enumerate(body) if ln.strip() and not NOT_VERDICT.search(ln) and not TABLE_SEP.match(ln)
          and not (i + 1 < len(body) and TABLE_SEP.match(body[i + 1]))]
    if views and not v5:
        bad.append(f"`검증 5` 절이 없거나 판정 문장이 없다 — diff 추가 줄에 화면 토큰이 있다({fz_readers.first_n(views, 3)}) · 제목 줄 `## 검증 5 …` "
                   "아래 울타리 밖에 항목마다 판정을 적는다(소개 줄 · 빈 체크 칸 · 울타리 속 예시는 판정이 아니다 · F-1055)")
    stack = None
    if refs:
        tools = os.path.join(work, "evidence", "tools.md")
        st = fz_readers.read_state(open(tools, encoding="utf-8").readline() if os.path.isfile(tools) else "")
        if not st["whole"]:
            log("UNRUN: 감지 표 토큰이 맞았는데 evidence/tools.md 첫 줄의 스택 스킬을 못 읽었다 — 칸 요구를 정할 수 없다(통과 아님)")
            return UNRUN
        stack = st["stack"]
    need_slot = bool(refs) and stack != "없음"
    if need_slot:
        listed = {s.strip().lstrip("/") for s in stack.split(",")}
        calls = stack_calls()
        need = sorted({r for plug, rr in refs.items() if calls.get(plug) in listed for r in rr})
        called = " ".join(SKILL_CALLED.findall(md_section(art, STACK_SLOT_HEAD) or ""))
        uncalled = sorted({calls[plug] for plug in refs if calls.get(plug) in listed and calls[plug] not in called})
        if uncalled:
            bad.append(f"`## 스택 스킬 판정` 절에 호출 줄이 없다 — `- 호출: {', '.join(uncalled)}`(부른 뒤 적는다 · 지적을 고치며 새로 걸린 스킬도 부른다 · F-1324)")
        body = md_section(art, STACK_SLOT_HEAD) or ""
        rows = [c for c in ([x.strip("`").strip() for x in r] for r in table_rows(body)) if not c[0].startswith("참조")]
        if not rows:
            bad.append("`## 스택 스킬 판정` 칸이 없거나 행이 없다 — `| 참조 | 항목 | hit|clear |`(modules/stack-skill.md)")
        for c in rows:
            if len(c) < 3 or not c[0] or not c[1] or (c[2].split() or [""])[0].lower() not in VERDICTS:
                bad.append(f"스택 스킬 판정 행 형식 밖 — 참조 · 항목 · hit|clear · {' | '.join(c)[:80]!r}")
        miss = [r for r in need if not any(r in c[0] for c in rows)]
        if rows and miss:
            bad.append(f"스택 스킬 판정에 감지 표가 고른 참조가 빠졌다 — {', '.join(miss)}")
    req_bad, branches = requirement_problems(art)
    doc_bad, doc_lines = doc_comment_problems(art, by_file)
    bad += lead_table_problems(art) + fix_shape_problems(art) + req_bad + doc_bad + eyes_problems(art, diff)
    print(f"리뷰 산출물 칸 검사 — 검증 5 {'요구' if views else '불요'} · 스택 스킬 판정 {'요구' if need_slot else '불요'} · Lead 처분 · 눈 요구"
          f" (감지 표 {', '.join(refs) or '없음'} · 스택 스킬 {stack or '-'})")
    for x in branches:
        print(f"  갈래 {x}")
    for x in doc_lines:
        print(f"  대조 필요 {x}")
    for b in bad:
        print(f"  ✗ {b}")
    return VIOLATION if bad else OK


def check(work: str, tier_arg, doc_path: str = TIERS_DOC, profile: str = "peer-review"):
    if not os.path.isdir(work):
        log(f"UNRUN: WORK_DIR 없음 — {work}")
        return UNRUN
    if profile != "peer-review":
        bad = tools_problems(work, profile) + error_path_problems(work) + (impact_scan_problems(work) if profile == "plan" else [])
        print(f"근거 검사 — profile {profile}")
        for b in bad:
            print(f"  ✗ {b}")
        tell_absent(work, profile)
        return VIOLATION if bad else OK
    file_tier = tier_file(work)
    tier = tier_arg if tier_arg is not None else file_tier
    if tier is None:
        log("UNRUN: Tier 미상 — --tier 가 없고 tier.txt 를 읽지 못했다(없음 · 형식 밖 · 값이 엇갈림)")
        return UNRUN
    if tier_arg is not None and file_tier is not None and file_tier != tier_arg:
        print(f"  참고: tier.txt={file_tier} 와 --tier={tier_arg} 가 다르다 — --tier 를 쓴다")
    req = required_slots(doc_path, tier)
    if req is None:
        log(f"UNRUN: {doc_path} 의 § 근거 표를 파싱하지 못했다")
        return UNRUN

    bad = []
    skip = skipped_ids(work)
    for i in req:
        if any(os.path.isfile(os.path.join(work, p)) for p in (f"{i}.md", os.path.join("evidence", f"{i}.md"))):
            continue
        if i not in skip:
            bad.append(f"슬롯 `{i}` 없음 — 파일을 채우거나 evidence/skipped.md 에 `- {i}: <사유>`")

    bad += tools_problems(work, "peer-review")

    ca = os.path.join(work, "evidence", "caller-analysis.md")
    if os.path.isfile(ca):
        secs = sections(open(ca, encoding="utf-8").read())
        for name in ("호출", "구현"):
            body = secs.get(name)
            if body is None:
                bad.append(f"caller-analysis.md: `## {name}` 절 없음")
            elif not body or re.fullmatch(r"해당 없음\s*", body):
                bad.append(f"caller-analysis.md: `## {name}` 이 비었다 — 내용 또는 `해당 없음 — <사유>`")
            elif "TODO" in body:
                bad.append(f"caller-analysis.md: `## {name}` 에 TODO 자리표시 — Lead 가 채운다")
    bad += error_path_problems(work)
    _, brief_ok, why = review_brief.brief_status(work, tier)   # ⑥ — tier 는 int 그대로(문자열 · bool 은 TypeError)
    bad += [] if brief_ok else [f"브리프 결속 — {w}" for w in why]

    print(f"근거 슬롯 검사 — Tier {tier} · 요구 {len(req)}종 · skipped {len(skip)}")
    for b in bad:
        print(f"  ✗ {b}")
    tell_absent(work, profile)
    return VIOLATION if bad else OK


def self_test() -> int:
    passed = total = 0

    def case(name, ok, detail=""):
        nonlocal passed, total
        total += 1
        passed += bool(ok)
        print(f"{name}: {'PASS' if ok else 'FAIL'}" + ("" if ok else f" — {detail}"))

    forms = {"TIER=2 (auto, SIGNIFICANT_LINES=251)": 2, "tier=0 (auto) · risk=0 · gpt=none (Tier 0, no --gpt)": 0,
             "Tier 0 (user: 경량)": 0, "2\nrationale: risk=1 (public_api, tier_delta=1)": 2,
             "mode=light (사용자 선택)\ntier=1\ngpt=x": 1, "tier=1 mode=light source=arg": 1}
    got = {k: tier_from_text(k) for k in forms}
    case("tier-forms-6", got == forms, got)
    case("tier-conflict-unrun", tier_from_text("tier=1\nTIER=2") is None)

    basic = ["requirements", "old-new-pairs", "base-behavior", "base-patterns"]
    deep = basic + ["producer-consumer", "convention-samples", "caller-analysis", "semantic-mapping", "deletion-verification", "open-observations"]
    real = [required_slots(TIERS_DOC, k) for k in range(4)]
    case("table-basic", real[:2] == [basic, basic], real)
    case("table-deep", real[2:] == [deep, deep], real)

    tail = " · context7 목록✓ · sc 목록✓ · seq 목록✓ · 스택 스킬 없음"   # 선택 도구 꼬리 — Serena 부분만 보는 셀은 정상 꼬리를 붙여 Serena 판정만 남긴다
    with tempfile.TemporaryDirectory() as t:
        def mk(name, tools="Serena: active /x @abc1234def (languages: swift)" + tail + "\n"):
            d = os.path.join(t, name)
            os.makedirs(os.path.join(d, "evidence"))
            for p in ("tier.txt", "requirements.md", "base-behavior.md", "evidence/old-new-pairs.md", "evidence/base-patterns.md"):
                open(os.path.join(d, p), "w").write("tier=1\n" if p == "tier.txt" else "")
            json.dump({"kind": "pr", "ref": "pr-1", "sha": "abc1234def0"}, open(os.path.join(d, "target.json"), "w"))
            open(os.path.join(d, "evidence", "tools.md"), "w").write(tools)
            return d

        def w(d, rel, body):
            open(os.path.join(d, rel), "w").write(body)

        case("complete", check(mk("ok"), None) == OK)
        # ⑦ 영향 스캔 대조 표 — 꼴만 본다(plan 프로필)
        ihead = "| 심볼 | 글자 검색 | 심볼 도구 | 글자 검색에만 | 심볼 도구에만 |\n|---|---|---|---|---|\n"
        d = mk("impact")
        json.dump({"root": "/x", "sha": "abc1234def0"}, open(os.path.join(d, "target.json"), "w"))   # plan · code 프로필의 대상 = root — 표 없을 때 OK 가 기준
        quiet = lambda: check(d, None, profile="plan")
        with contextlib.redirect_stdout(io.StringIO()):
            pairs = [quiet()]
            w(d, "evidence/impact-scan.md", ihead + "| `Foo.bar` | 12 | 9 | 3 | 0 |\n| `Baz` | 0 | 4 | 0 | 4 |\n")
            pairs.append(quiet())
            w(d, "evidence/impact-scan.md", ihead + "| `Foo.bar` | 12 | 9 |\n")
            pairs.append(quiet())
            w(d, "evidence/impact-scan.md", ihead + "| `Foo.bar` | 12 | 아홉 | 3 | 0 |\n")
            pairs.append(quiet())
            w(d, "evidence/impact-scan.md", ihead)
            pairs.append(quiet())
        case("impact-scan-pairs", pairs == [OK, OK, VIOLATION, VIOLATION, VIOLATION], pairs)
        with contextlib.redirect_stdout(io.StringIO()):
            sd = []
            w(d, "evidence/impact-scan.md", "| 심볼 | 글자 검색 | 심볼 도구 |\n|---|---|---|\n| `Foo.bar` | 12 | 9 |\n")
            sd.append(quiet())
            w(d, "evidence/impact-scan.md", ihead + "| `Foo.bar` | 12 | 9 | 13 | 0 |\n")
            sd.append(quiet())
            w(d, "evidence/impact-scan.md", ihead + "| `Foo.bar` | 12 | 12 | 2 | 2 |\n")   # 건수는 같아도 자리가 다르다 — 통과(판정하지 않는다)
            sd.append(quiet())
            w(d, "evidence/impact-scan.md", ihead + "| `Foo.bar` | 12 | 9 | 0 | 0 |\n")   # 공통 자리 12 ≠ 9 — 두 집합이 될 수 없다
            sd.append(quiet())
            sd.append(check(d, None, profile="code"))                                       # plan 밖 프로필은 표를 보지 않는다
            # F-1116 — 양성 대조 행이 하나도 없으면(심볼 도구가 조용히 빈 답) 대체 표지 한 줄이 있어야 한다
            pos = []
            for text in ("| `Foo` | 7 | 0 | 7 | 0 |\n| `Bar` | 3 | 0 | 3 | 0 |\n", "| `Foo` | 7 | 0 | 7 | 0 |\n| `Bar` | 3 | 3 | 0 | 0 |\n",
                         "| `Foo` | 7 | 0 | 7 | 0 |\n\n심볼 도구 대체: 색인이 없는 작업 트리라 빈 답을 준다\n", "| `Foo` | 7 | 0 | 7 | 0 |\n\n심볼 도구 대체:\n"):
                w(d, "evidence/impact-scan.md", ihead + text)
                pos.append(quiet())
        case("impact-scan-f1116-positive-control", pos == [VIOLATION, OK, OK, VIOLATION], pos)
        # 못 잰 행 — 뒤 세 칸이 모두 `-` 이고 사유 줄이 있을 때만 받는다. 섞인 꼴 · 글자 검색의 `-` 는 거부한다
        both, out, why = "| `Bar` | 3 | 3 | 0 | 0 |\n", "| `Foo` | 7 | - | - | - |\n", "\n심볼 도구 대체: 켜지 않은 언어의 파일이다\n"
        zero = "| `Baz` | 3 | 0 | 3 | 0 |\n"
        want = {"with-control": (both + out + why, OK), "no-reason": (both + out, VIOLATION), "all-unmeasured": (out + why, OK), "all-no-reason": (out, VIOLATION),
                "mixed-cells": (both + "| `Foo` | 7 | - | 7 | 0 |\n" + why, VIOLATION), "grep-dash": (both + "| `Foo` | - | - | - | - |\n" + why, VIOLATION),
                "four-cells": (both + "| `Foo` | 7 | - | - |\n" + why, VIOLATION), "zero-beside": (zero + out + why, VIOLATION), "found-beside": ("| `New` | 0 | 2 | 0 | 2 |\n" + out + why, OK), "piped-name": (both + "| `a|b` | 7 | - | - | - |\n" + why, OK)}
        reasons = {"next-heading": (out + "\n심볼 도구 대체:\n\n## 다음 절\n", VIOLATION), "in-fence": (out + "\n```\n심볼 도구 대체: 보기\n```\n", VIOLATION),
                   "failed-bullet": (out + "\n- 심볼 도구 실패: 서버 오류\n", OK), "old-form-next-heading": (zero + "\n심볼 도구 대체:\n\n## 다음 절\n", VIOLATION)}
        for name, table in (("impact-scan-unmeasured", want), ("impact-scan-reason-line", reasons)):
            got = {}
            for k, (text, _) in table.items():
                w(d, "evidence/impact-scan.md", ihead + text)
                with contextlib.redirect_stdout(io.StringIO()):
                    got[k] = quiet()
            case(name, all(got[k] == v for k, (_, v) in table.items()), {k: v for k, v in got.items() if v != table[k][1]})
        # 표 하나와 사유 줄만 — 나뉜 행 · 보기 · 코드 블록이 있으면 어느 행도 읽지 않고 거부한다
        got = {k: impact_scan_rows(text) for k, text in {
            "fenced-table": "```\n" + ihead + both + "```\n", "fenced-row": ihead + both + "\n```\n" + out + "```\n", "open-fence": "- 보기\n  ```\n  글\n\n" + ihead + both,
            "tilde": ihead + both + "\n~~~\n글\n~~~\n", "split-row": ihead + both + "\n" + out, "no-separator": ihead.split("|---")[0] + both + zero, "other-head": ihead.replace("심볼 도구 |", "도구 |") + both, "one-table": ihead + both + why}.items()}
        case("impact-scan-one-table", [k for k, (rows, bad) in got.items() if rows and not bad] == ["one-table"], got)
        case("impact-scan-setdiff", sd == [VIOLATION, VIOLATION, OK, VIOLATION, OK], sd)
        d = mk("miss")
        os.remove(os.path.join(d, "evidence", "base-patterns.md"))
        case("always-slot-missing", check(d, None) == VIOLATION)
        w(d, "evidence/skipped.md", "- base-patterns: 형제 패턴 없음(신규 파일만)\n")
        case("skip-with-reason", check(d, None) == OK)
        w(d, "evidence/skipped.md", "- base-patterns:\n")
        case("skip-without-reason", check(d, None) == VIOLATION)
        d = mk("notier")
        os.remove(os.path.join(d, "tier.txt"))
        case("tier-unknown-unrun", check(d, None) == UNRUN)
        case("tier-arg-wins", check(d, 0) == OK)
        d = mk("tier2")
        case("tier2-needs-more", check(d, 2) == VIOLATION)
        d = mk("todo")
        w(d, "evidence/caller-analysis.md", "## 호출\n- a\n## 구현\nTODO(Lead: Serena find_implementations)\n")
        case("impl-todo-rejected", check(d, None) == VIOLATION)
        w(d, "evidence/caller-analysis.md", "## 호출\n- a\n## 구현\n해당 없음 — 프로토콜 변경 없음\n")
        case("impl-not-applicable-ok", check(d, None) == OK)
        w(d, "evidence/caller-analysis.md", "## 호출\n- a\n")
        case("impl-section-missing", check(d, None) == VIOLATION)
        case("serena-sha-mismatch", check(mk("sha", "Serena: active /x @fff0000 (languages: swift)" + tail + "\n"), None) == VIOLATION)
        case("serena-no-languages", check(mk("lang", "Serena: active /x @abc1234 (languages: )" + tail + "\n"), None) == VIOLATION)
        case("serena-unused-ok", check(mk("unused", "[Serena 미사용 — 작업 트리 ≠ 대상]" + tail + "\n"), None) == OK)
        case("tools-free-text", check(mk("free", "Serena 썼음\n"), None) == VIOLATION)
        case("tools-free-text-with-tail", check(mk("freetail", "Serena 썼음" + tail + "\n"), None) == VIOLATION)
        case("tools-no-tail-peer-review", check(mk("notail", "Serena: active /x @abc1234def (languages: swift)\n"), None) == VIOLATION)
        d = mk("notools")
        os.remove(os.path.join(d, "evidence", "tools.md"))
        case("tools-missing", check(d, None) == VIOLATION)
        case("table-missing-unrun", check(mk("nodoc"), None, os.path.join(t, "absent.md")) == UNRUN)
        case("workdir-missing-unrun", check(os.path.join(t, "absent"), 1) == UNRUN)

        # F-534 — plan · discover · fix 첫 단계 활성 기록: 없음 · 다른 트리 · 빈 언어 = 위반 · 명시적 미사용 · 대상 트리 활성 = 통과
        def prof(name, tools, root):
            d = os.path.join(t, name)
            os.makedirs(os.path.join(d, "evidence"))
            json.dump({"root": root, "sha": "abc1234def0"}, open(os.path.join(d, "target.json"), "w"))
            if tools is not None:
                open(os.path.join(d, "evidence", "tools.md"), "w").write(tools)
            return d
        tree, other = os.path.join(t, "tree"), os.path.join(t, "other")
        os.makedirs(tree)
        os.makedirs(other)
        got = {}
        for pf in ("plan", "discover", "fix"):
            got[pf] = (check(prof(f"{pf}-none", None, tree), None, profile=pf),
                       check(prof(f"{pf}-other", f"Serena: active {other} @abc1234 (languages: swift){tail}\n", tree), None, profile=pf),
                       check(prof(f"{pf}-nolang", f"Serena: active {tree} @abc1234 (languages: ){tail}\n", tree), None, profile=pf),
                       check(prof(f"{pf}-unused", f"[Serena 미사용 — 비 git 작업 폴더 · 대상 트리 없음]{tail}\n", tree), None, profile=pf),
                       check(prof(f"{pf}-ok", f"Serena: active {tree} @abc1234 (languages: swift, python){tail}\n", tree), None, profile=pf))
        case("r3-f534-activate-record-three-profiles",
             all(v == (VIOLATION, VIOLATION, VIOLATION, OK, OK) for v in got.values()), got)
        # 구현 · 리뷰 스킬의 첫 단계 기록 — 명령줄의 프로파일 이름으로 받아 plan 과 같은 판정(심볼 도구 점검이 '없는 환경' 과 '배선 고장' 을 가르는 기록)
        cli = {}
        for pf in ("code", "review"):
            cli[pf] = tuple(subprocess.run([sys.executable, os.path.abspath(__file__), "--profile", pf, os.path.join(t, f"plan-{k}")],
                                           capture_output=True, text=True).returncode for k in ("none", "other", "nolang", "unused", "ok"))
        bare = "[Serena 미사용 — 도구 없음] · context7 목록✗ · sc 목록✓ · seq 목록✓ · 스택 스킬 없음 — 빠지는 단계: 문서 조회\n"
        told = []
        for more in ("", None):
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                code = check(prof(f"absent-{len(told)}", bare + (more if more is not None else told[0][1]), tree), None, profile="plan")
            told.append((code, "".join(ln + "\n" for ln in out.getvalue().splitlines() if ln.startswith(tool_roles.NOTICE))))
        case("absent-tools-told-once", told[0][0] == OK and told[0][1].count("\n") == 1 and "Serena(" in told[0][1] and "Context7(" in told[0][1] and told[1] == (OK, ""), told)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = check(mk("absent-peer", bare), None)
        case("absent-tools-told-peer-review", (code, out.getvalue().count(tool_roles.NOTICE)) == (OK, 1), (code, out.getvalue()))
        asked, real = {}, tool_roles.notice
        for ref, more in (("7", {"kind": "pr"}), ("받아 둔 7", {"kind": "branch", "ref": "pr-7", "pr": 7}), ("pr-7", {"kind": "branch"})):   # 이름만 PR 같은 로컬 브랜치는 코드 호스트를 부르지 않는다
            w = mk(f"absent-host-{len(asked)}", bare)
            now = json.dumps(dict(target_of(w), **{"ref": ref, **more}))
            open(os.path.join(w, "target.json"), "w").write(now)
            tool_roles.notice = lambda state, need, told, ref=ref: asked.update({ref: need}) or ""
            try:
                tell_absent(w, "peer-review")
            finally:
                tool_roles.notice = real
        case("absent-tools-asked-by-this-review", asked == {"7": ("gh", "gpt"), "받아 둔 7": ("gh", "gpt"), "pr-7": ("gpt",)}, asked)
        case("profile-code-review-cli", all(v == (VIOLATION, VIOLATION, VIOLATION, OK, OK) for v in cli.values()), cli)

        # 선택 도구 꼬리 — 목록✓|목록✗ 두 표기 · ✗ 가 있으면 빠지는 단계 · 상태 없음 · 다른 표기 · 둘째 줄의 상태는 위반
        # 셀마다 한 곳만 바꾼다 — rest = context7 · sc 뒤의 정상 토큰(seq · pr-review · 스택 스킬)
        u = "[Serena 미사용 — 비 git 작업 폴더]"
        rest = " · seq 목록✓ · pr-review 목록✓ · 스택 스킬 없음"
        grammar = {
            "ext": (u + " · context7 목록✗ · sc 목록✓" + rest + " — 빠지는 단계: 라이브러리 문서 조회", OK),
            "allok": (u + tail, OK),
            "both-missing": (u + " · context7 목록✗ · sc 목록✗" + rest + " — 빠지는 단계: 문서 조회 · 정적 분석", OK),
            "active": (f"Serena: active {tree} @abc1234 (languages: swift) · context7 목록✓ · sc 목록✗{rest} — 빠지는 단계: 정적 분석", OK),
            "nostate": (u, VIOLATION),
            "badmark": (u + " · context7 있음 · sc 목록✓" + rest, VIOLATION),
            "noskip": (u + " · context7 목록✗ · sc 목록✓" + rest, VIOLATION),
            "skip-without-missing": (u + tail + " — 빠지는 단계: 없음", VIOLATION),
            "idle-only": (u + " · context7 목록✓ · sc 목록✓ · seq 목록✗ · 스택 스킬 없음 — 빠지는 단계: serena 안 씀 · seq 안 씀", OK),
            "idle-is-the-missing-one": (u + " · context7 목록✓ · sc 목록✗" + rest + " — 빠지는 단계: sc 안 씀", OK),
            "idle-is-another-one": (u + " · context7 목록✗ · sc 목록✓" + rest + " — 빠지는 단계: seq 안 씀", VIOLATION),
            "idle-and-step": (u + tail + " — 빠지는 단계: 문서 조회 · seq 안 씀", VIOLATION),
            "gap-before-tail": (u + " 덧붙인 글" + tail, VIOLATION),
            "emptyskip": (u + " · context7 목록✗ · sc 목록✓" + rest + " — 빠지는 단계: ", VIOLATION),
            "nosc": (u + " · context7 목록✓" + rest, VIOLATION),
            "order": (u + " · sc 목록✓ · context7 목록✓" + rest, VIOLATION),
            "second-line": (u + "\ncontext7 목록✗ · sc 목록✓" + rest + " — 빠지는 단계: 문서 조회", VIOLATION),
            "inside-bracket": ("[Serena 미사용 — 비 git 작업 폴더" + tail + "]", VIOLATION),
            "old-format": (u + " · context7 목록✗ · sc 목록✓ — 빠지는 단계: 라이브러리 문서 조회", VIOLATION),
            "seq-table": (u + " · context7 목록✓ · sc 목록✓ · seq 목록✗ · pr-review 목록✓ · 스택 스킬 없음", OK),
            "seq-skip": (u + " · context7 목록✓ · sc 목록✓ · seq 목록✗ · pr-review 목록✓ · 스택 스킬 없음 — 빠지는 단계: 단계별 분해",
                         VIOLATION),
            "pr-skip": (u + " · context7 목록✓ · sc 목록✓ · seq 목록✓ · pr-review 목록✗ · 스택 스킬 없음 — 빠지는 단계: 리뷰 병렬 4·5", VIOLATION),
            "old-pr-column": (u + " · context7 목록✓ · sc 목록✓ · seq 목록✓ · pr-review 목록✗ · 스택 스킬 없음", OK),
            "stack-names": (u + " · context7 목록✓ · sc 목록✓ · seq 목록✓ · pr-review 목록✓ · 스택 스킬 lang-kit:lang-kit-guide, web-kit:web-kit-review",
                            OK),
            "stack-empty": (u + " · context7 목록✓ · sc 목록✓ · seq 목록✓ · pr-review 목록✓ · 스택 스킬 ", VIOLATION),
            "without-seq": (u + " · context7 목록✓ · sc 목록✓ · pr-review 목록✓ · 스택 스킬 없음", VIOLATION),
            "without-pr": (u + " · context7 목록✓ · sc 목록✓ · seq 목록✓ · 스택 스킬 없음", OK),
            "without-stack": (u + " · context7 목록✓ · sc 목록✓ · seq 목록✓ · pr-review 목록✓", VIOLATION),
            # 스킬이 부르지 않는 도구 · 대체 경로로 도는 도구의 ✗ — 빠지는 단계 자리에 '없음 — 사유' 또는 '→ 대체 경로'
            "unused-tool": (u + " · context7 목록✓ · sc 목록✗" + rest + " — 빠지는 단계: 없음 — 이 스킬은 sc 를 부르지 않는다", OK),
            "substitute-path": (u + " · context7 목록✓ · sc 목록✗" + rest + " — 빠지는 단계: → 새 컨텍스트 에이전트", OK),
        }
        got = {k: check(prof(f"tail-{k}", line + "\n", tree), None, profile="discover") for k, (line, _) in grammar.items()}
        case("toolstate-tail-grammar", all(got[k] == want for k, (_, want) in grammar.items()),
             {k: v for k, v in got.items() if v != grammar[k][1]})

        # 언어 덮임(--lang-cover) — 범위(읽기 ∪ 쓰기)의 코드 언어가 켜진 언어에 없으면 거부 · 첫 줄 밖 표지 한 줄로 풀린다 · 범위가 없으면 미판정
        import fz_wf_metrics as wfm
        bash1 = f"Serena: active {tree} @abc1234 (languages: bash){tail}\n"
        mark = "[Serena 미덮임 python — 이 계획은 Python 을 글자 검색으로 본다]\n"

        def lc(name, tools=bash1, read=None, write=None):
            d = prof(f"lc-{name}", tools, tree)
            os.makedirs(os.path.join(d, "plan"))
            for rel, body in ((SCOPE_FILES[0], read), (SCOPE_FILES[1], write)):
                if body is not None:
                    open(os.path.join(d, rel), "w", encoding="utf-8").write(body)
            return d

        def lc_cli(d):
            return subprocess.run([sys.executable, "-B", os.path.abspath(__file__), "--lang-cover", d], capture_output=True, text=True).returncode

        d = lc("miss", read="scripts/a.py\n")
        got = {"plain": lang_cover_check(d), "cli": lc_cli(d),
               "described": lang_cover_check(lc("described", read="`scripts/a.py:12` — 진입점\n")),
               "described-paren": lang_cover_check(lc("described-paren", read="scripts/a.py (진입점)\n")),
               "unlisted-name": lang_cover_check(lc("unlisted", tools=f"Serena: active {tree} @abc1234 (languages: bash, markdown){tail}\n", read="scripts/a.py\n")),
               "covered": lang_cover_check(lc("covered", tools=f"Serena: active {tree} @abc1234 (languages: bash, python){tail}\n", read="scripts/a.py\n")),
               "docs-data": lang_cover_check(lc("docs", read="docs/a.md\nREADME\ndata/x.json\nscripts/\n")),
               "unused": lang_cover_check(lc("unused", tools=f"[Serena 미사용 — 비 git 작업 폴더]{tail}\n", read="scripts/a.py\n"))}
        want = {"plain": VIOLATION, "cli": VIOLATION, "described": VIOLATION, "described-paren": VIOLATION, "unlisted-name": VIOLATION,
                "covered": OK, "docs-data": OK, "unused": OK}
        case("lang-cover-miss", got == want, {k: v for k, v in got.items() if v != want[k]})
        two = "scripts/a.py\nweb/b.ts\n"
        got = {"tagged": lang_cover_check(lc("tagged", tools=bash1 + mark, read="scripts/a.py\n")),
               "upper-name": lang_cover_check(lc("upper", tools=bash1 + mark.replace("python —", "Python —"), read="scripts/a.py\n")),
               "no-reason": lang_cover_check(lc("noreason", tools=bash1 + "[Serena 미덮임 python — ]\n", read="scripts/a.py\n")),
               "other-lang": lang_cover_check(lc("otherlang", tools=bash1 + "[Serena 미덮임 go — 이 계획은 Go 를 글자 검색으로 본다]\n", read="scripts/a.py\n")),
               "partial": lang_cover_check(lc("partial", tools=bash1 + mark, read=two)),
               "both": lang_cover_check(lc("both", tools=bash1 + "[Serena 미덮임 python, typescript — 언어 서버를 켜지 않는다]\n", read=two))}
        want = {"tagged": OK, "upper-name": OK, "no-reason": VIOLATION, "other-lang": VIOLATION, "partial": VIOLATION, "both": OK}
        case("lang-cover-tagged", got == want, {k: v for k, v in got.items() if v != want[k]})
        d = lc("noscope")
        got = {"none": lang_cover_check(d), "cli": lc_cli(d), "blank": lang_cover_check(lc("blank", read="\n  \n", write="")),
               "unused-none": lang_cover_check(lc("unused-none", tools=f"[Serena 미사용 — 비 git 작업 폴더]{tail}\n"))}
        want = {"none": UNDETERMINED, "cli": UNDETERMINED, "blank": UNDETERMINED, "unused-none": UNDETERMINED}
        case("lang-cover-no-scope", got == want, {k: v for k, v in got.items() if v != want[k]})
        # 색인 밖(F-854) — 언어의 일부 파일만 색인하는 언어면 팩이 센 수와 표지 수가 같아야 한다. 세는 규칙 자체는 그 팩의 자체 시험이 잰다
        sample = lang_packs.SimpleNamespace(language="python", extensions=[".py"], folder=lang_packs.Path(t), mod=lang_packs.SimpleNamespace(
            index_outside=lambda root, paths: (root == "/repo") + sum(p.startswith("out/") for p in paths)))

        def ix(name, extra="", read="a.py\nout/b.py\n", langs="python", root="/repo"):
            d = lc(f"ix-{name}", tools=f"Serena: active {tree} @abc1234 (languages: {langs}){tail}\n{extra}", read=read)
            json.dump({"root": root}, open(os.path.join(d, "target.json"), "w"))
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf), mock.patch.object(lang_packs, "packs", lambda root=None: (sample,)):
                return lang_cover_check(d), "표지 줄을 지운다" in buf.getvalue()
        got = {"unmarked": ix("unmarked"), "marked": ix("marked", "[색인 밖 2 — grep 대조]\n"), "wrong-n": ix("wrong", "[색인 밖 1 — grep 대조]\n"),
               "root-unread": ix("noroot", "[색인 밖 1 — grep 대조]\n", root=None), "stale-mark": ix("stale", "[색인 밖 1 — grep 대조]\n", read="a.py\n", root=None),
               "none-outside": ix("inside", read="a.py\n", root=None), "lang-off": ix("off", "[Serena 미덮임 python — 글자 검색]\n", langs="bash")}
        want = {"unmarked": (VIOLATION, False), "marked": (OK, False), "wrong-n": (VIOLATION, False), "root-unread": (OK, False), "stale-mark": (VIOLATION, True),
                "none-outside": (OK, False), "lang-off": (OK, False)}
        case("index-outside", got == want, {k: v for k, v in got.items() if v != want[k]})
        # 거부할 때만 켜는 법 한 줄 — 남은 언어를 모아 적고, 덮였거나 표지로 푼 언어 · 색인 밖 문제에는 적지 않는다

        def howto(d, packs=()):
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf), mock.patch.object(lang_packs, "packs", lambda root=None: packs):
                rc = lang_cover_check(d)
            said = [ln for ln in buf.getvalue().splitlines() if "켜는 법" in ln]
            full = all(k in ln for ln in said for k in (".serena/project.yml", "project.local.yml", "`language_servers`", "다시 연결", "첫 줄을 다시"))
            return rc, len(said), full and [x for x in ("python", "typescript") if any(x in ln for ln in said)]
        out_d = lc("howto-out", tools=f"Serena: active {tree} @abc1234 (languages: python){tail}\n", read="a.py\nout/b.py\n")
        got = {"one": howto(lc("howto-one", read="scripts/a.py\n")), "two": howto(lc("howto-two", read=two)),
               "one-tagged": howto(lc("howto-part", tools=bash1 + mark, read=two)), "tagged": howto(lc("howto-tag", tools=bash1 + mark, read="scripts/a.py\n")),
               "covered": howto(lc("howto-cov", read="x.sh\n")), "outside-only": howto(out_d, (sample,))}
        want = {"one": (VIOLATION, 1, ["python"]), "two": (VIOLATION, 1, ["python", "typescript"]), "one-tagged": (VIOLATION, 1, ["typescript"]),
                "tagged": (OK, 0, []), "covered": (OK, 0, []), "outside-only": (VIOLATION, 0, [])}
        case("lang-cover-howto", got == want, {k: v for k, v in got.items() if v != want[k]})
        got = {"read-code-write-docs": lang_cover_check(lc("rcode", read="scripts/a.py\ndocs/x.md\n", write="docs/x.md\n")),
               "write-code-read-docs": lang_cover_check(lc("wcode", read="docs/x.md\n", write="scripts/a.py\n"))}
        case("lang-cover-read-only-code", got == {"read-code-write-docs": VIOLATION, "write-code-read-docs": VIOLATION}, got)
        # 표지는 첫 줄 밖 한 줄 — 첫 줄은 그대로라 근거 검사(--profile plan) · 워커 점검 판독이 같다. 첫 줄에 붙이거나 첫 줄 자리에 쓰면 풀리지 않는다
        sep, one = lc("sep", tools=bash1 + mark, read="scripts/a.py\n"), lc("one", read="scripts/a.py\n")
        same, top = lc("same", tools=bash1.rstrip("\n") + " " + mark, read="scripts/a.py\n"), lc("top", tools=mark + bash1, read="scripts/a.py\n")
        got = {"separate-line": (lang_cover_check(sep), check(sep, None, profile="plan"),
                                 wfm.read_tools_md(os.path.join(sep, "evidence", "tools.md")) == wfm.read_tools_md(os.path.join(one, "evidence", "tools.md"))),
               "same-line": (lang_cover_check(same), check(same, None, profile="plan")),
               "marker-first": (lang_cover_check(top), check(top, None, profile="plan"))}
        want = {"separate-line": (OK, OK, True), "same-line": (VIOLATION, VIOLATION), "marker-first": (UNRUN, VIOLATION)}
        case("lang-cover-first-line-unchanged", got == want, {k: v for k, v in got.items() if v != want[k]})

    # 실행 기록 — 명령줄 검사가 통과하면(profile peer-review) 시작을 남기고, 다시 불러도 열린 시도를 그대로 쓴다.
    # 셀마다 자기 임시 FZ_RUN_STATE(⛔ 없으면 통과한 실행이 사용자의 ~/.fz/runs 에 표지를 쓴다) · 세션 id 는 sid 를 준 호출만 넘긴다
    with tempfile.TemporaryDirectory() as t:
        env0 = {k: v for k, v in os.environ.items() if k not in ("FZ_RUN_STATE", "CLAUDE_CODE_SESSION_ID")}
        # ⑥ 브리프 — 실제 review_brief.py check 를 swarm-tree-<40hex> 폴더로 돌려 만든다(해시가 그 폴더의 관점 · 의도 글 바이트에 결속된다)
        swt = os.path.join(t, "swarm-tree-" + "7" * 40)
        os.makedirs(os.path.join(swt, "src"))
        open(os.path.join(swt, "src", "a.ts"), "w").write("export const a = 1\n")
        pers0, tgt = "## 요청 원문\nfixture 요청\n", "\n## 목표 구조\n- 새 모듈은 한 폴더에 모은다 — 닻: `src/a.ts`\n"

        def brief(d, pers=pers0, intent="fixture 의도 글\n", run_check=True):
            open(os.path.join(d, "review-perspective.md"), "w", encoding="utf-8").write(pers)
            json.dump({"root": "/r", "sha": "7" * 40}, open(os.path.join(d, "target.json"), "w"))   # gather 산출물 — 브리프 필수면 대상 sha 대조(F-780 M5)
            argv = [sys.executable, "-B", os.path.join(SCRIPT_DIR, "review_brief.py"), "check", "--perspective", os.path.join(d, "review-perspective.md"),
                    "--tree", swt, "--out", os.path.join(d, "evidence", "brief-check.json")]
            if intent is not None:
                open(os.path.join(d, "intent-context.md"), "w", encoding="utf-8").write(intent)
                argv += ["--intent", os.path.join(d, "intent-context.md")]
            if run_check:
                subprocess.run(argv, capture_output=True, stdin=subprocess.DEVNULL)
            return d

        def slots(name, tier=0, tools="[Serena 미사용 — 시험]" + tail + "\n", with_brief=None):   # with_brief 기본 = Tier ≥ 2(⑥ 의무)
            d = os.path.join(t, name)
            os.makedirs(os.path.join(d, "evidence"))
            for i in required_slots(TIERS_DOC, tier) or []:
                open(os.path.join(d, "evidence", f"{i}.md"), "w").write("## 호출\nx\n\n## 구현\nx\n" if i == "caller-analysis" else "x\n")
            open(os.path.join(d, "evidence", "tools.md"), "w").write(tools)
            if with_brief or (with_brief is None and tier >= 2):
                brief(d)
            return d

        def run(state, *args, sid=None):   # sid = 이 호출의 CLAUDE_CODE_SESSION_ID · None 이면 세션을 넘기지 않는다
            env = dict(env0, FZ_RUN_STATE=state)
            if sid:
                env["CLAUDE_CODE_SESSION_ID"] = sid
            r = subprocess.run([sys.executable, "-B", os.path.abspath(__file__), *args], capture_output=True, text=True,
                               env=env, stdin=subprocess.DEVNULL)
            return r.returncode, r.stdout, r.stderr

        def metrics(state, *args):
            return subprocess.run([sys.executable, "-B", RUN_METRICS, *args, "--projects-root", os.path.join(t, "projects"), "--strict"],
                                  capture_output=True, text=True, env=dict(env0, FZ_RUN_STATE=state), stdin=subprocess.DEVNULL).returncode

        def runs(state):
            """(열린 표지 목록, 끝난 행 목록)."""
            marks, rows = [], []
            for dp, _, fs in os.walk(state):
                for f in fs:
                    p = os.path.join(dp, f)
                    if os.path.basename(dp) == "open" and f.endswith(".json"):
                        marks.append(json.load(open(p, encoding="utf-8")))
                    elif f == "runs.jsonl":
                        rows += [json.loads(ln) for ln in open(p, encoding="utf-8") if ln.strip()]
            return marks, rows

        st, d = os.path.join(t, "s-reuse"), slots("reuse")
        rcs = [run(st, d, "--tier", "0")[0] for _ in range(2)]
        marks, rows = runs(st)
        case("record-reuse-open", rcs == [OK, OK] and len(marks) == 1 and marks[0].get("attempt") == 1 and not rows,
             (rcs, [m.get("attempt") for m in marks], [r.get("status") for r in rows]))
        st, d = os.path.join(t, "s-other-session"), slots("other-session")   # 같은 WORK_DIR 을 다른 세션이 다시 검사한다 — 앞 세션의 열린 시도를 이어 쓰지 않는다
        rcs = [run(st, d, "--tier", "0", sid=s)[0] for s in ("selftest-session-0001", "selftest-session-0002")]
        marks, rows = runs(st)
        got = ([m.get("attempt") for m in marks], [(r.get("attempt"), r.get("status")) for r in rows])
        case("record-other-session-reopens", rcs == [OK, OK] and got == ([2], [(1, "interrupted")]), (rcs, got))
        st, d = os.path.join(t, "s-retry"), slots("retry")
        miss = os.path.join(d, "evidence", required_slots(TIERS_DOC, 0)[0] + ".md")
        os.remove(miss)
        first = (run(st, d, "--tier", "0")[0], runs(st))
        open(miss, "w").write("x\n")
        second = run(st, d, "--tier", "0")[0]
        marks, rows = runs(st)
        case("record-fail-then-pass", first == (VIOLATION, ([], [])) and second == OK and len(marks) == 1 and not rows,
             (first[0], len(first[1][0]), second, len(marks), len(rows)))
        st, d = os.path.join(t, "s-profile"), slots("profile")
        case("record-other-profile", run(st, d, "--profile", "plan")[0] == OK and runs(st) == ([], []), runs(st))
        st = os.path.join(t, "s-notok")
        rcs = (run(st, slots("notok", tools="Serena 썼음\n"), "--tier", "0")[0], run(st, slots("notier"))[0])
        case("record-not-ok", rcs == (VIOLATION, UNRUN) and runs(st) == ([], []), (rcs, runs(st)))
        st, d = os.path.join(t, "s-hand"), slots("hand")   # 앞 문구로 손으로 연 시도 — 검사기가 닫지 않고 그대로 쓴다
        hand = metrics(st, "start", "--skill", "fz-peer-review", "--deep", "--work-dir", d)
        rc = run(st, d, "--tier", "0")[0]
        marks, rows = runs(st)
        case("record-hand-start", (hand, rc) == (0, OK) and [m.get("mode") for m in marks] == ["deep"] and not rows,
             (hand, rc, [m.get("mode") for m in marks], len(rows)))
        st, d = os.path.join(t, "s-end"), slots("end")
        rc = run(st, d, "--tier", "0")[0]
        end = metrics(st, "end", "--skill", "fz-peer-review", "--work-dir", d, "--status", "completed")
        marks, rows = runs(st)
        case("record-end-same-workdir", (rc, end) == (OK, 0) and not marks and [r.get("status") for r in rows] == ["completed"],
             (rc, end, len(marks), [r.get("status") for r in rows]))
        st, d2, d0 = os.path.join(t, "s-args"), slots("args2", tier=2), slots("args0")
        rcs = (run(st, d2, "--tier", "2")[0], run(st, d0, "--tier", "0")[0])
        got = {m.get("work_dir"): m.get("mode") for m in runs(st)[0]}
        want = {os.path.realpath(d2): "deep", os.path.realpath(d0): "base"}
        case("record-mode-args", rcs == (OK, OK) and got == want, (rcs, got))
        d, blocker = slots("quiet"), os.path.join(t, "blocker")
        open(blocker, "w").write("x")
        ok_run, bad_run = run(os.path.join(t, "s-quiet"), d, "--tier", "0"), run(os.path.join(blocker, "runs"), d, "--tier", "0")
        case("record-quiet-stdout-exit", ok_run[0] == bad_run[0] == OK and ok_run[1] == bad_run[1] and "RUN" not in ok_run[1]
             and "RUN_METRICS_UNAVAILABLE" in bad_run[2], (ok_run[0], bad_run[0], ok_run[1][-80:], bad_run[2][-120:]))

        # F-105 — Lead 미판정 관찰 슬롯: 표의 깊은 실행 ✓ 가 실제 요구 슬롯이 된다(기본은 ⊕ — 요구하지 않는다)
        d = slots("oo-miss", tier=2)
        oo = os.path.join(d, "evidence", "open-observations.md")
        if os.path.exists(oo):   # 표가 깊은 실행에 ✓ 를 두지 않으면 slots() 가 만들지 않는다 — 그때 셀은 예외가 아니라 FAIL 로 끝난다
            os.remove(oo)
        got = {"req": tuple("open-observations" in (required_slots(TIERS_DOC, k) or []) for k in range(4)), "miss": check(d, 2)}
        open(os.path.join(d, "evidence", "skipped.md"), "w").write("- open-observations: 미판정 관찰 없음\n")
        got["skip"] = check(d, 2)
        os.remove(os.path.join(d, "evidence", "skipped.md"))
        open(os.path.join(d, "evidence", "open-observations.md"), "w").write("- `src/A.swift:12` `suspend()` 는 pauseAd · pause 둘 다 · `resume()` 은 resumeAd 만\n")
        got["file"] = check(d, 2)
        case("f105-open-observations-slot-enforced",
             got == {"req": (False, False, True, True), "miss": VIOLATION, "skip": OK, "file": OK}, got)

        # ⑥ 브리프 결속(C-4 · F-768) — 목표 절이 있거나 Tier ≥ 2 면 brief-check.json 필수 · 목표 절 없는 Tier 0 · 1 은 지금과 같다
        d = slots("brief-target", tier=1)
        open(os.path.join(d, "review-perspective.md"), "w", encoding="utf-8").write(pers0 + tgt)
        got = {"none": check(d, 1)}
        brief(d, pers=pers0 + tgt, intent=None)
        got["ok"] = check(d, 1)
        open(os.path.join(d, "review-perspective.md"), "a", encoding="utf-8").write("- 검사 뒤 덧붙인 규칙 — 닻: `src/a.ts`\n")
        got["stale"] = check(d, 1)
        case("slots-brief-required — 목표 절이 있는 관점이면 Tier 1 에도 brief-check.json 필수 · 검사 뒤 관점이 바뀌면(해시) 위반",
             got == {"none": VIOLATION, "ok": OK, "stale": VIOLATION}, got)
        got = {"t0": check(slots("brief-t0", tier=0), 0), "t1": check(slots("brief-t1", tier=1), 1),
               "t1-perspective-no-target": check(brief(slots("brief-t1p", tier=1), intent=None, run_check=False), 1),
               "t1-left-intent": check(brief(slots("brief-t1i", tier=1), run_check=False), 1)}
        case("slots-brief-tier01-no-target-regression — 목표 절 없는 Tier 0 · 1 은 brief-check.json 없이 지금처럼 통과(남은 관점 · 의도 글 파일도 보지 않는다)",
             got == {"t0": OK, "t1": OK, "t1-perspective-no-target": OK, "t1-left-intent": OK}, got)
        st = os.path.join(t, "s-brief2")
        bare, full = slots("brief-t2-bare", tier=2, with_brief=False), slots("brief-t2-full", tier=2)
        no_intent = slots("brief-t2-nointent", tier=2)
        os.remove(os.path.join(no_intent, "intent-context.md"))
        got = {"bare": check(bare, 2), "full": check(full, 2), "no-intent": check(no_intent, 2), "cli-bare": run(st, bare, "--tier", "2")[0]}
        case("slots-brief-tier2-missing-reject — Tier 2 는 브리프 파일(brief-check.json · intent-context.md)이 없으면 거부(정문 CLI 도 · 실행 기록 없음) · 있으면 통과",
             got == {"bare": VIOLATION, "full": OK, "no-intent": VIOLATION, "cli-bare": VIOLATION} and runs(st) == ([], []), (got, runs(st)))

        # F-580 — PR 테스트 기록: 기본 검사(Gather 5.5 · GPT 정문)는 보지 않고 --test-run(Deliver 앞)만 본다 · 판정 불가는 2
        def tr(name, tier=1, tests=({"path": "Tests/ATests.swift", "suites": ["ATests"]},), review=None, skip=None, risk=True):
            d = slots(name, tier=tier)
            if risk is True:
                json.dump({"risk": 0, "pr_tests": list(tests)}, open(os.path.join(d, "risk.json"), "w"))
            elif risk is not None:
                open(os.path.join(d, "risk.json"), "w").write(risk)
            if review is not None:
                json.dump(review, open(os.path.join(d, "review.json"), "w"))
            if skip:
                open(os.path.join(d, "evidence", "skipped.md"), "w").write(skip)
            return d
        got = {"default-gather": check(tr("tr-gather"), 1),
               "no-review": test_run_check(tr("tr-none"), 1),
               "no-key": test_run_check(tr("tr-nokey", review={"verdict": "v", "issues": []}), 1),
               "empty": test_run_check(tr("tr-empty", review={"verdict": "v", "issues": [], "testRun": " "}), 1),
               "ran": test_run_check(tr("tr-ran", review={"verdict": "v", "issues": [], "testRun": "PR 테스트 — 17건 중 1 실패 · ATests"}), 1),
               "skipped": test_run_check(tr("tr-skip", skip="- test-run: 앱 타깃 — 어떤 스킴에서도 돌지 않는다\n"), 1),
               "no-tests": test_run_check(tr("tr-zero", tests=()), 1),
               "tier0": test_run_check(tr("tr-t0", tier=0), 0),
               "tier2": test_run_check(tr("tr-t2", tier=2), 2),
               "risk-missing": test_run_check(tr("tr-norisk", risk=None), 1),
               "risk-old": test_run_check(tr("tr-oldrisk", risk='{"risk": null, "note": "risk_scan 실패"}'), 1),
               "risk-old-skipped": test_run_check(tr("tr-oldrisk-skip", risk='{"risk": null, "note": "risk_scan 실패"}',
                                                     skip="- test-run: risk_scan 이 이 diff 에서 실패 — 테스트 목록을 모른다\n"), 1)}
        want = {"default-gather": OK, "no-review": VIOLATION, "no-key": VIOLATION, "empty": VIOLATION, "ran": OK, "skipped": OK,
                "no-tests": OK, "tier0": OK, "tier2": VIOLATION, "risk-missing": UNRUN, "risk-old": UNRUN, "risk-old-skipped": OK}
        case("f580-test-run-deliver-only", got == want, {k: v for k, v in got.items() if v != want[k]})
        st = os.path.join(t, "s-testrun")
        rcs = (run(st, tr("tr-cli-miss"), "--test-run", "--tier", "1")[0],
               run(st, tr("tr-cli-ok", review={"verdict": "v", "issues": [], "testRun": "PR 테스트 — 통과 3/3"}), "--test-run", "--tier", "1")[0])
        case("f580-test-run-cli-no-record", rcs == (VIOLATION, OK) and runs(st) == ([], []), (rcs, runs(st)))

    # F-1016 · F-1017 · F-1018 — 리뷰 산출물 칸(--review-artifact): 검증 5 와 스택 스킬 판정은 따로 · 판독 실패는 2 · CLI 는 임의 cwd
    def dg(path, added=(), removed=(), new=False):
        """합성 diff 한 파일(hunk 하나) — 추가 · 삭제 줄."""
        return "\n".join([f"diff --git a/{path} b/{path}", "--- /dev/null" if new else f"--- a/{path}", f"+++ b/{path}",
                          f"@@ -1,{len(removed)} +1,{len(added)} @@"] + ["-" + x for x in removed] + ["+" + x for x in added]) + "\n"
    view = dg("Sources/App/PanelContent.swift", ("struct PanelContent: View {", "    var body: some View {", '        Text("title")', "    }", "}"), new=True)
    conc = dg("Sources/App/Loader.swift", ("    let value = await fetch()", "    Task { await refresh() }"))
    body_plain = dg("Sources/App/PanelContent.swift", ("    var body: some View {",))       # 이름에 View 없음 · body 토큰
    view_named = dg("Sources/App/CounterView.swift", ("    let spacing = 8",))            # 옛 이름 패턴 · 토큰 없음
    deleted = dg("Sources/App/CounterView.swift", removed=("struct CounterView: View {", "    var body: some View { EmptyView() }", "}"))
    non_ui = dg("tools/render.py", ("def render(view, body):", "    return view")) + dg("docs/guide.md", ("# View body",))
    ui_skill, conc_skill = "screen-kit:screen-kit-guide", "task-kit:task-kit-guide"

    def sample_pack(folder):
        """대역 언어 팩 — 어느 팩이 실려 있든 화면 · 스택 칸의 이어짐만 잰다. 무엇이 화면 줄인지는 그 언어 팩의 자체 시험이 잰다."""
        os.makedirs(folder)
        open(os.path.join(folder, "plugin-refs.md"), "w").write(
            "## 자동 감지 트리거\n| 패턴 | 플러그인 | 참조 항목 |\n|---|---|---|\n| `some View` | Screen Kit | view-structure, performance-patterns |\n"
            f"| `await`, `Task {{` | Task Kit | async-await-basics, tasks |\n\n## Screen Kit\n**호출**: `{ui_skill}`\n\n## Task Kit\n**호출**: `{conc_skill}`\n")
        return lang_packs.SimpleNamespace(folder=lang_packs.Path(folder), language="swift", extensions=[".swift"],
                                          mod=lang_packs.SimpleNamespace(is_view=lambda ln: "some View" in ln))
    v5 = "## 검증 5: UI/UX\n- body 구조 변경 — 레이아웃 영향 clear\n"
    rs = _risk_scan()

    def refs_of(diff):
        return sorted({r for rr in (rs.plugin_refs(rs.added_lines_by_file(diff)[0]) or {}).values() for r in rr})

    def slot(diff, drop=(), verdict="clear", called=(ui_skill, conc_skill)):
        return "## 스택 스킬 판정\n" + "".join(f"- 호출: {s}\n" for s in called) + "\n| 참조 | 항목 | 판정 |\n|---|---|---|\n" + "".join(
            f"| {r} | 합성 항목 | {verdict} |\n" for r in refs_of(diff) if r not in drop)

    with tempfile.TemporaryDirectory() as t2, mock.patch.object(lang_packs, "packs", lambda root=None, got=(sample_pack(os.path.join(t2, "pack")),): got):
        seq = iter(range(10 ** 6))

        def rv(diff, stack, art, tools=True, lead=True, eyes=None):
            """작업 폴더 하나 — review/diff.patch(None 이면 없음) · review/self-review.md · evidence/tools.md(스택 스킬 값).
            lead = 산출물 끝에 `## Lead 처분` · `없음` 을 붙인다(F-1050 — 다른 칸을 재는 셀이 그 칸 하나로 떨어지지 않게)."""
            d = os.path.join(t2, f"r{next(seq)}")
            os.makedirs(os.path.join(d, "review"))
            os.makedirs(os.path.join(d, "evidence"))
            if diff is not None:
                open(os.path.join(d, "review", "diff.patch"), "w").write(diff)
            if art is not None:
                n = 0 if eyes is not None or not diff else mode_gate.evaluate(["eyes", "--diff", os.path.join(d, "review", "diff.patch")])[1]["eyes"]
                eyes = eyes if eyes is not None else f"눈: {n} — 시험\n- 코드 눈: GPT\n- 구조 눈: 새 Claude\n"   # 다른 칸을 재는 셀이 이 칸으로 떨어지지 않게
                open(os.path.join(d, "review", "self-review.md"), "w").write(art + "\n## 눈\n" + eyes + ("\n## Lead 처분\n없음\n" if lead else ""))
            if tools:
                open(os.path.join(d, "evidence", "tools.md"), "w").write(
                    f"[Serena 미사용 — 시험] · context7 목록✓ · sc 목록✓ · seq 목록✓ · 스택 스킬 {stack}\n")
            return d, os.path.join(d, "review", "self-review.md")

        def ra(diff, stack, art, tools=True, scanner=None, lead=True, eyes=None):
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                return review_artifact_check(*rv(diff, stack, art, tools, lead, eyes), scanner=scanner)

        got = {"no-slot": ra(conc, conc_skill, ""), "slot": ra(conc, conc_skill, slot(conc)), "head-only": ra(conc, conc_skill, "## 스택 스킬 판정\n")}
        case("f1018-stack-token-needs-stack-slot", got == {"no-slot": VIOLATION, "slot": OK, "head-only": VIOLATION}, got)
        got = {"slot-only": ra(view, ui_skill, slot(view)), "v5-only": ra(view, ui_skill, v5), "both": ra(view, ui_skill, v5 + slot(view)),
               "prose-only": ra(view, ui_skill, slot(view) + "\n검증 5 는 해당 없음\n"), "v5-empty": ra(view, ui_skill, "## 검증 5\n" + slot(view))}
        case("f1018-view-diff-needs-verify5",
             got == {"slot-only": VIOLATION, "v5-only": VIOLATION, "both": OK, "prose-only": VIOLATION, "v5-empty": VIOLATION}, got)
        got = {"v5": ra(view, "없음", v5), "none": ra(view, "없음", "")}
        case("f1018-view-only-no-stack-slot", got == {"v5": OK, "none": VIOLATION}, got)
        got = {"none": ra(conc, "없음", ""), "ui-listed": ra(conc, ui_skill, slot(conc))}
        case("f1018-stack-none-installed-pass", got == {"none": OK, "ui-listed": OK} and refs_of(conc), (got, refs_of(conc)))
        got = ra(non_ui, ui_skill, "")   # 그 언어의 파일이 아니면 같은 낱말이 있어도 묻지 않는다
        case("f1018-no-trigger-pass", got == OK, got)
        d_missing = rv(None, ui_skill, "")
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            got = {"missing": review_artifact_check(*d_missing), "garbage": ra("not a diff\n", ui_skill, ""), "empty": ra("", ui_skill, ""),
                   "tools-unreadable": ra(conc, ui_skill, "", tools=False), "no-artifact": review_artifact_check(rv(view, ui_skill, None)[0], "/nonexistent/x.md")}
        blank = os.path.join(t2, "blank-pack")   # 플러그인 참조 문서에 감지 표가 없는 팩
        os.makedirs(blank)
        open(os.path.join(blank, "plugin-refs.md"), "w").write("# 표가 없는 문서\n")
        pack = lang_packs.SimpleNamespace(folder=lang_packs.Path(blank), language="swift", extensions=[".swift"], mod=None)
        with mock.patch.object(lang_packs, "packs", lambda root=None: (pack,)):
            got["table-missing"] = ra(view, ui_skill, "")
        got["loader-broken"] = ra(view, ui_skill, "", scanner=os.path.join(t2, "absent", "risk_scan.py"))
        case("f1018-diff-unreadable-exit2", set(got.values()) == {UNRUN}, got)
        with mock.patch.object(lang_packs, "packs", lambda root=None: ()):
            got = {"view": ra(view, ui_skill, ""), "conc": ra(conc, conc_skill, ""), "no-lead": ra(view, ui_skill, "", lead=False)}
        case("no-pack-still-runs — 언어 팩이 없으면 화면 · 스택 칸은 묻지 않고 나머지 칸은 그대로 잰다", got == {"view": OK, "conc": OK, "no-lead": VIOLATION}, got)
        got = {"deleted": ra(deleted, ui_skill, ""), "deleted-none": ra(deleted, "없음", "")}
        case("f1018-delete-only-pass", got == {"deleted": OK, "deleted-none": OK}, got)
        got = {"full": ra(view, ui_skill, v5 + slot(view)), "miss-perf": ra(view, ui_skill, v5 + slot(view, drop=("performance-patterns",))),
               "bad-verdict": ra(view, ui_skill, v5 + slot(view, verdict="maybe")), "unmapped-one-row": ra(view, "other:ui-skill", v5 + "## 스택 스킬 판정\n| view-structure | 합성 | hit |\n"),
               "unmapped-empty": ra(view, "other:ui-skill", v5)}
        case("f1016-slot-present-pass", "performance-patterns" in refs_of(view) and got == {
            "full": OK, "miss-perf": VIOLATION, "bad-verdict": VIOLATION, "unmapped-one-row": OK, "unmapped-empty": VIOLATION}, (got, refs_of(view)))
        fence = lambda s: "예시:\n```markdown\n" + s + "```\n"   # noqa: E731 — 셀 안 한 줄 감싸개
        got = {"fenced-both": ra(view, ui_skill, fence(v5 + slot(view))), "fenced-v5": ra(view, ui_skill, fence(v5) + slot(view)),
               "fenced-slot": ra(view, ui_skill, v5 + fence(slot(view))), "outside": ra(view, ui_skill, v5 + slot(view) + fence("## 검증 5\n| a | b | hit |\n"))}
        case("f1016-fenced-example-not-slot", got == {"fenced-both": VIOLATION, "fenced-v5": VIOLATION, "fenced-slot": VIOLATION, "outside": OK}, got)
        # 목록 항목 안 울타리(다섯 칸) — 속 예시는 0칸에 적었다: 목록 칸을 모르는 판독은 여는 줄을 들여쓴 코드로 읽어 예시를 칸으로 센다
        lst = "1. 예시:\n\n     ```\n## 검증 5\n- body 구조 변경 — clear\n" + slot(view) + "     ```\n"
        got = {"indented-then-v5": ra(view, "없음", "인용한 출력:\n\n    ```\n    한 줄\n\n" + v5),
               "indented-then-both": ra(view, ui_skill, "    ```\n" + v5 + slot(view))}
        case("f1054-indented-code-then-verify5-ok", got == {"indented-then-v5": OK, "indented-then-both": OK}, got)
        got = {"list-example": ra(view, ui_skill, lst), "list-example-then-real": ra(view, ui_skill, lst + v5 + slot(view))}
        case("f1054-list-fence-example-not-slot", got == {"list-example": VIOLATION, "list-example-then-real": OK}, got)
        got = {"intro-fence": ra(view, "없음", "## 검증 5\n예시:\n```markdown\n- body 구조 변경 — clear\n```\n"),
               "head-fence": ra(view, "없음", "## 검증 5\n```\n- body 구조 변경 — clear\n```\n")}
        case("f1055-verify5-needs-sentence", set(got.values()) == {VIOLATION}, got)
        got = {"boxes": ra(view, "없음", "## 검증 5\n```\n- [ ] body 구조\n```\n- [ ] @State 흐름\n* [ ] 리스너 해제\n"),
               "table-head": ra(view, "없음", "## 검증 5\n| 항목 | 판정 |\n|---|---|\n"), "sub-head": ra(view, "없음", "## 검증 5\n### 세부\n")}
        case("f1055-verify5-example-only-violation", set(got.values()) == {VIOLATION}, got)
        got = {"sibling": ra(view, "없음", "## 검증 5\n\n## 판정\n- body 구조 변경 — clear\n"),
               "child": ra(view, "없음", "## 검증 5\n\n### 세부\n- body 구조 변경 — clear\n")}
        case("f1055-verify5-next-section-only-violation", got == {"sibling": VIOLATION, "child": OK}, got)
        got = {"mixed": ra(view, "없음", "## 검증 5\n예시:\n```\n- [ ] x\n```\n- body 구조 변경 — 레이아웃 영향 clear\n"),
               "checked": ra(view, "없음", "## 검증 5\n- [x] @State 흐름 확인 — 바인딩 한 곳\n"), "plain": ra(view, "없음", v5),
               "table-row": ra(view, "없음", "## 검증 5\n| 항목 | 판정 |\n|---|---|\n| body 구조 | clear |\n")}
        case("f1055-verify5-sentence-ok", set(got.values()) == {OK}, got)
        # F-1050 — Lead 처분 표: 정확성 지적을 낮춘 행은 같은 행에 재현 명령과 결과(또는 재현 불가 사유) · 조건과 무관한 diff(비UI)로 그 칸만 잰다
        head = "## Lead 처분\n| id | 심각도 | 처분 | 재현 |\n|---|---|---|---|\n"
        shapes = "\n## 같은 기제 · 다른 입력 꼴\n- L1 · L2 · L3 · L4: 없음 — 시험 입력\n"   # 고침 행의 칸을 채워 둔다 — 다른 칸을 재는 셀이 이 칸으로 떨어지지 않게
        lt = lambda *rows, tail=shapes: ra(non_ui, "없음", head + "".join(f"| {' | '.join(r)} |\n" for r in rows) + tail, lead=False)   # noqa: E731
        case("f1050-correctness-keep-no-repro", lt(("L1", "정확성(거짓 통과)", "닫음", "-")) == VIOLATION, lt(("L1", "정확성(거짓 통과)", "닫음", "-")))
        case("f1050-observe-no-repro-violation", lt(("L1", "데이터 손실", "닫음", "도달 미검증")) == VIOLATION, None)
        case("f1050-next-observe-no-repro-violation", lt(("L1", "거짓 통과", "닫음 — F-957 다음 관측", "")) == VIOLATION, None)
        case("f1050-command-only-violation", lt(("L1", "정확성", "닫음", "`python3 probe.py`")) == VIOLATION, None)
        case("f1050-result-only-violation", lt(("L1", "정확성", "닫음", "rc 0 · status killed-after-verdict")) == VIOLATION, None)
        got = {"rc": lt(("L1", "정확성", "닫음", "`python3 probe.py` → rc 0")), "exit": lt(("L1", "정확성", "닫음", "`bash run.sh` exit 1")),
               "out": lt(("L1", "거짓 통과", "닫음", "`grep -c x f` 출력: 3"))}
        case("f1050-repro-same-row-ok", set(got.values()) == {OK}, got)
        tried = "재현 불가: 실제 러너의 묶음 사이 무출력 길이가 필요 — `python3 probe.py --gap 30` → rc 0"
        case("f1050-unreproducible-reason-ok", lt(("L1", "정확성", "닫음", tried)) == OK, None)
        got = {"reason-only": lt(("L1", "정확성", "닫음", "재현 불가: 파일 시스템이 그런 이름을 못 만든다")),
               "command-only": lt(("L1", "정확성", "닫음", "재현 불가: 그런 이름을 못 만든다 — `touch x`")),
               "structure-row": lt(("L1", "구조", "닫음 — a.py:3", "재현 불가: 환경이 없다")), "tried": lt(("L1", "구조", "닫음", tried))}
        case("f1113-unreproducible-needs-tried-command", got == {"reason-only": VIOLATION, "command-only": VIOLATION, "structure-row": VIOLATION, "tried": OK}, got)
        fixed, none_ = ("C1", "정확성", "고침", "a.py:3"), "\n## 같은 기제 · 다른 입력 꼴\n"
        got = {"no-section": lt(fixed, tail=""), "empty-list": lt(fixed, tail=none_), "no-result": lt(fixed, tail=none_ + "- C1: 링크 워크트리\n"),
               "other-id": lt(fixed, tail=none_ + "- C10: 폴더 .git → 복제본 최상위가 복제 폴더\n"),
               "tried": lt(fixed, tail=none_ + "- C1: 폴더 .git → 복제본 최상위가 복제 폴더\n"), "none-reason": lt(fixed, tail=none_ + "- C1: 없음 — 문구만 고쳤다\n"),
               "bare-none": lt(fixed, tail=none_ + "- C1: 없음\n"), "closed-row": lt(("C1", "구조", "닫음", "a.py:3"), tail="")}
        case("f1114-fix-shapes-empty-list-reject", got == dict(dict.fromkeys(("no-section", "empty-list", "no-result", "other-id", "bare-none"), VIOLATION),
                                                               **{"tried": OK, "none-reason": OK, "closed-row": OK}), got)
        got = {"bare": lt(("L1", "정확성", "닫음", "재현 불가")), "colon": lt(("L1", "정확성", "닫음", "재현 불가:"))}
        case("f1050-unreproducible-no-reason-violation", set(got.values()) == {VIOLATION}, got)
        case("f1050-repro-other-row", lt(("L1", "정확성", "닫음", "-"), ("L2", "구조", "고침", "`python3 probe.py` → rc 0")) == VIOLATION, None)
        got = {"structure-keep": lt(("L3", "구조", "닫음", "a/b.py:3")), "correctness-fixed": lt(("L4", "정확성", "고침 S3", "-"))}
        case("f1050-other-severity-ok", set(got.values()) == {OK}, got)
        got = lt(("L1", "정확성", "닫음", "`grep -c x f \\| wc -l` → rc 0"))
        case("gr2-13-escaped-pipe-in-repro-ok", got == OK, got)   # 표 칸 안 파이프는 `\|` 로 쓴다 — 칸 나눔이 아니다
        got = {"missing": ra(non_ui, "없음", "", lead=False), "none": ra(non_ui, "없음", "## Lead 처분\n없음\n", lead=False),
               "bad-head": ra(non_ui, "없음", "## Lead 처분\n| 번호 | 등급 | 결정 | 근거 |\n|---|---|---|---|\n| L1 | 구조 | 고침 | - |\n", lead=False),
               "head-only": ra(non_ui, "없음", head, lead=False), "fenced": ra(non_ui, "없음", "```\n" + head + "| L1 | 구조 | 고침 | - |\n```\n", lead=False)}
        case("f1050-table-missing", got == {"missing": VIOLATION, "none": OK, "bad-head": VIOLATION, "head-only": VIOLATION, "fenced": VIOLATION}, got)
        # 사건 줄(lead-review L2 — 'killed-after-verdict rc 0 … 그대로 · F-957 다음 관측에서 본다')을 표 꼴로 옮겼다
        case("f1050-incident-replay", lt(("L2", "정확성(거짓 통과 — 묶음 통과 줄 뒤 무출력 30초면 killed-after-verdict rc 0)",
                                          "닫음 — F-957 다음 관측에서 본다", "도달 미검증")) == VIOLATION, None)
        # 닫기 규칙 — 처분 세 낱말 · 비용은 닫는 근거가 아니다 · 물음은 크기를 적는다
        got = {"word": lt(("L1", "구조", "그대로", "a.py:3")), "scope": lt(("L1", "구조", "닫음 — 이번 범위 밖", "a.py:3")),
               "surface": lt(("L1", "구조", "닫음", "공개 API 라서 바꾸지 않는다 a.py:3")), "big": lt(("L1", "구조", "닫음 — 변경이 커진다", "a.py:3")),
               "own-id": lt(("L1", "구조", "닫음 — 범위 밖, GPT-012 와 같다", "a.py:3")), "std-id": lt(("L1", "구조", "닫음 — 범위 밖(UTF-16)", "a.py:3")), "no-ref": lt(("L1", "구조", "닫음 — 문제 없다", "-")), "ask-no-size": lt(("L1", "구조", "물음 — 공개 표면을 바꿔야 한다", "-"))}
        got.update({w: lt(("L1", "구조", f"닫음 — 변경이 {w}", "a.py:3")) for w in ("커질 수 있다", "커집니다", "커졌다", "큽니다", "크지만 맞다")})
        case("closing-cost-excuse-violation", set(got.values()) == {VIOLATION}, got)
        got = {"ref": lt(("L1", "구조", "닫음 — 이미 그 줄이 막는다", "a.py:3")), "ticket": lt(("L1", "구조", "닫음 — 범위 밖, TICKET-0123 으로 넘김", "a.py:3")),
               "ask": lt(("L1", "구조", "물음 — 공개 표면을 바꿔야 한다", "호출자 4파일 · 60줄 · 형제 경로: `rg open src/` → 0곳")), "api-fact": lt(("L1", "구조", "닫음 — 공개 API 는 그대로다", "a.py:3")),
               "commit": lt(("L1", "구조", "닫음 — 앞 수정 커밋에서 이미 막았다", "a.py:3")), "size-word": lt(("L1", "구조", "닫음 — 변경 크기는 그대로다", "a.py:3")), "fixed": lt(("L1", "구조", "고침", "-"))}
        case("closing-allowed", set(got.values()) == {OK}, got)
        # F-1436 — 비용이나 도달로 넘기는 행은 옆 경로를 찾은 명령과 결과를 같은 행에 적는다
        sib = "형제 경로: `rg stopScroll src/` → 1곳(src/bar.py:62)"
        got = {"no-command": lt(("L1", "구조", "물음", "7파일 · 형제 경로: 찾아봤다 → 없음")), "no-result": lt(("L1", "구조", "물음", "7파일 · 형제 경로: `rg stopScroll src/` → ")),
               "neighbor-row": lt(("L1", "구조", "물음", "7파일"), ("L2", "구조", "고침", sib)), "wrong-cell": lt(("L1", "구조", f"물음 — {sib}", "7파일")), "none-no-reason": lt(("L1", "구조", "물음", "3줄 · 형제 경로: 해당 없음")),
               "reach": lt(("L1", "구조", "닫음 — 드물다", "a.py:3")), "reach-in-repro": lt(("L1", "구조", "닫음", "a.py:3 에 도달하지 않는다")), "no-caller": lt(("L1", "구조", "닫음 — 부르는 곳이 없다", "a.py:3")),
               "reach-none": lt(("L1", "구조", "닫음 — 드물다", "a.py:3 · 형제 경로: 해당 없음 — 드물다")), "ask-cost-none": lt(("L1", "구조", "물음 — 변경이 커져서 이번에 하지 않는다", "12파일 · 형제 경로: 해당 없음 — 정할 것: 이름")),
               "ask-ticket-none": lt(("L1", "구조", "물음 — 변경이 커져서 TICKET-0123 에서 한다", "12파일 · 형제 경로: 해당 없음 — 정할 것: 이름")), "ask-reach-none": lt(("L1", "구조", "물음", "3파일 · 드물다 · 형제 경로: 해당 없음 — 정할 것: 이름")),
               **{s: lt(("L1", "구조", f"물음 — {s} 미룬다", f"12파일 · 형제 경로: 해당 없음 — {why}")) for s, why in (("12개 파일이라", "찾지 않았다"), ("수정 범위가 너무 커서", "찾지 않았다"), ("비용이 많이 들어서", "사용자가 정할 것이다"), ("바꿀 파일이 많으니까", "정할 것:"))}}   # 사용자가 고를 것을 칸으로 적지 않았다
        ok = {"ask": lt(("L1", "구조", "물음", f"7파일 · {sib}")), "ask-none": lt(("L1", "구조", "물음", "3줄 · 형제 경로: 해당 없음 — 정할 것: 이름")),
              "ask-none-size": lt(("L1", "구조", "물음 — 이름을 바꾸면 파일 12개를 고쳐야 한다. 어느 이름으로 할까", "형제 경로: 해당 없음 — 정할 것: 이름")),   # 크기는 적기만 했다
              "ask-none-word": lt(("L1", "구조", "물음", "3줄 · 형제 경로: 해당 없음 — 정할 것: 도달하지 않는 분기의 이름")),
              "reach": lt(("L1", "구조", "닫음 — 드물다", f"a.py:3 · {sib}")), "plain": lt(("L1", "구조", "닫음 — 이미 그 줄이 막는다", "a.py:3")), "fixed": lt(("L1", "구조", "고침 — 드물지만 막았다", "-"))}
        ok.update({s: lt(("L1", "구조", f"닫음 — {s}", "a.py:3")) for s in ("상한에 도달하면 멈추는 줄이 이미 있다", "드물지 않은 입력이라 이미 막는다", "한두 프레임을 건너뛰는 처리가 이미 있다", "부르는 곳이 없다는 지적은 틀렸다")})   # 같은 낱말 · 다른 뜻
        case("f1436-sibling-path", (set(got.values()), set(ok.values())) == ({VIOLATION}, {OK}), (got, ok))
        # F-1297 — 요구 표의 확인 칸: 갈래가 여럿인 요구를 시험 이름 하나로 덮지 않는다(원래 행 꼴 · 고친 행 꼴)
        rq = lambda req, chk: ra(non_ui, "없음", f"## 요구 부합(Phase 4.5)\n| 요구 | 구현 | 확인 |\n|---|---|---|\n| {req} | x | {chk} |\n")   # noqa: E731
        got = {"count-is-not-a-branch": rq("배선 · RTL", "`bandFollowsEdge` · 11/11 = 통과"), "device-axis": rq("iPhone · iPad 배선", "`bandFollowsEdge`"), "object-list": rq("아이콘 · 이름표 크기", "`bandFollowsEdge`")}
        case("f1297-count-and-object-list", got == {"count-is-not-a-branch": VIOLATION, "device-axis": VIOLATION, "object-list": OK}, got)
        got = {"axis-pinned": rq("배선 · RTL", "`bandFollowsEdge` · 앱 시험 11/11"), "four-sets": rq("좌우 네 조합", "시험 11/11"),
               "split": rq("배선 · RTL", "LTR 두 조합 = `bandFollowsEdge` · RTL 두 조합 = 확인용 화면만(시험은 LTR 로 고정)"),
               "one-branch": rq("여백 22", "`bandFollowsEdge`"), "no-test": rq("배선 · RTL", "diff 9파일 = Write Scope 안")}
        case("f1297-branch-row-needs-branch-check", got == {"axis-pinned": VIOLATION, "four-sets": VIOLATION, "split": OK, "one-branch": OK, "no-test": OK}, got)
        got = branch_states("LTR 두 조합 = `bandFollowsEdge` · RTL 두 조합 = 확인용 화면만(처음에는 시험이 덮는다고 적음) · iPad = 안 봄")
        case("f1297-branch-states", got == [("LTR 두 조합", "돈다"), ("RTL 두 조합", "화면으로만 봄"), ("iPad", "안 봄")], got)
        # F-1324 — 지적을 고친 diff(review/fix.patch)에 새 감지 표가 걸리면 그 스킬을 부른 기록까지 본다
        both = f"{ui_skill}, {conc_skill}"

        def rf(art, stack=both, fix=conc):
            d, a = rv(view, stack, v5 + art)
            open(os.path.join(d, "review", "fix.patch"), "w").write(fix)
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                return review_artifact_check(d, a)
        rows_all = slot(view + conc, called=())
        call = lambda *s: rows_all.replace("## 스택 스킬 판정\n", "## 스택 스킬 판정\n" + "".join(f"- 호출: {x}\n" for x in s))   # noqa: E731
        got = {"ui-only-called": rf(call(ui_skill)), "both-called": rf(call(ui_skill, conc_skill)), "none-called": rf(rows_all),
               "ui-refs-only": rf(slot(view)), "not-installed": rf(slot(view), stack=ui_skill), "empty-fix": rf(slot(view), fix="")}
        case("f1324-fix-diff-new-stack-needs-call", got == {"ui-only-called": VIOLATION, "both-called": OK, "none-called": VIOLATION,
                                                            "ui-refs-only": VIOLATION, "not-installed": OK, "empty-fix": OK}, got)
        got = {v: rf(rows_all.replace("## 스택 스킬 판정\n", f"## 스택 스킬 판정\n- 호출: {ui_skill}\n- 호출: {v}\n")) for v in (f"안 함 — {conc_skill}", f"없음 — {conc_skill}", f"해당 없음 — {conc_skill}", f"생략 — {conc_skill}", f"{conc_skill} — 안 함", conc_skill, f"{conc_skill} — 지적 2건")}
        case("f1324-not-called-line-is-not-a-call", list(got.values()) == [VIOLATION] * 5 + [OK, OK], got)
        # F-1245 — 문서 주석이 API 동작(위아래 · 순서 · 호출 시점)을 말하면 출처와 대조한다(사건의 주석 꼴)
        dc = dg("Sources/App/Material.swift", ("    /// 채움은 검정 위에 시스템 글래스를 얹고 외관을 고정해 같은 색으로 그린다.", "    /// 바의 폭."))
        dh = "## 문서 주석 대조\n| 줄 | 출처 | 판정 |\n|---|---|---|\n"
        two_doc = dg("Sources/App/Material.swift", ("    /// 글래스는 뷰 뒤에 그려진다.", "    /// Called once before layout."))
        got = {"none": ra(dc, "없음", ""), "no-source": ra(dc, "없음", dh + "| Material:1 | 기억 | 맞음 |\n"), "no-verdict": ra(dc, "없음", dh + "| Material:1 | `glassEffect(_:in:)` | 봤다 |\n"),
               "row": ra(dc, "없음", dh + "| Material:1 | `glassEffect(_:in:)` \"anchored behind a view\" | 고침 — 유리가 뒤다 |\n"),
               "one-of-two": ra(two_doc, "없음", dh + "| Material:1 | `glassEffect(_:in:)` | 맞음 |\n"),
               "plain-doc": ra(dg("Sources/App/Material.swift", ("    /// 바의 폭.", "    // 순서를 지킨다")), "없음", "")}
        star = [ra(dg(p, (ln,)), "없음", "") for p, ln in (("Scripts/run.sh", '  *) echo "먼저 인자를 준다" >&2; exit 2 ;;'), ("Sources/App/a.kt", " * 먼저 부른다"))]
        case("f1245-shell-case-arm-is-not-a-comment", star == [OK, VIOLATION], star)
        case("f1245-api-doc-comment-needs-source", got == {"none": VIOLATION, "no-source": VIOLATION, "no-verdict": VIOLATION, "row": OK, "one-of-two": VIOLATION, "plain-doc": OK}, got)
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(io.StringIO()):
            review_artifact_check(*rv(dc, "없음", ""))
        case("f1245-incident-comment-listed", "대조 필요 Sources/App/Material.swift: /// 채움은 검정 위에 시스템 글래스를 얹고" in buf.getvalue() and "바의 폭" not in buf.getvalue(), buf.getvalue()[:300])
        two = view   # 새 타입이 있어 눈 둘
        rowc, rowa = "- 코드 눈: GPT\n", "- 구조 눈: 새 Claude\n"
        got = {"none": ra(two, "없음", v5, eyes=""), "wrong": ra(two, "없음", v5, eyes="눈: 1 — x\n" + rowc), "one-row": ra(two, "없음", v5, eyes="눈: 2 — x\n" + rowc),
               "both": ra(two, "없음", v5, eyes="눈: 2 — x\n" + rowc + rowa), "unable": ra(two, "없음", v5, eyes="눈: 2 — x\n" + rowc + "- 구조 눈: [검증 불능 — 한도]\n"),
               "single": ra(body_plain, "없음", v5, eyes="눈: 1 — x\n" + rowc)}
        case("eyes-line-matches-diff", got == {"none": VIOLATION, "wrong": VIOLATION, "one-row": VIOLATION, "both": OK, "unable": OK, "single": OK}, got)
        got = {v: ra(body_plain, "없음", v5, eyes=f"눈: 1 — x\n- 코드 눈: {v}\n") for v in ("안 봤다", "없음", "GPT 미사용 — 끔", "**새 Claude**", "[검증 불능]", "fz:review-correctness")}
        case("eye-row-says-not-seen-violation", set(got.values()) == {VIOLATION}, got)
        got = {v: ra(body_plain, "없음", v5, eyes=f"눈: 1 — x\n- 코드 눈: {v}\n") for v in ("GPT — check", "새 Claude — GPT 끔", "새 Claude(opus)", "새 Claude [fresh-context: claude]")}
        case("eye-row-with-reason-ok", set(got.values()) == {OK}, got)
        got = {}
        for k, body in {"claude": "눈: 1 — plan\n- 계획 눈: 새 Claude — GPT 끔\n", "none": "verdict: approved\n", "fenced": "```\n- 계획 눈: GPT\n```\n", "code-eye": "- 코드 눈: GPT\n"}.items():
            f = os.path.join(t2, f"verify-{k}.md")
            open(f, "w").write(body)
            with contextlib.redirect_stdout(io.StringIO()):
                got[k] = plan_eye_check(f)
        with contextlib.redirect_stderr(io.StringIO()):
            got["missing"] = plan_eye_check(os.path.join(t2, "verify-nofile.md"))
        case("plan-eye-row", got == {"claude": OK, "none": VIOLATION, "fenced": VIOLATION, "code-eye": VIOLATION, "missing": UNRUN}, got)
        # F-1051 — Step 산출물 '같은 판정에 닿는 다른 입력 꼴' 칸(--step-artifact)
        bline = "\n## 원장 · 경계\n- 경계: 해당 없음 — 시험 입력\n"

        def sa(text, boundary=bline, need_eye=False, diff=None):
            f = os.path.join(t2, f"step-{next(seq)}.md")
            open(f, "w").write(text + boundary)
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                return step_artifact_check(f, need_eye, diff)
        sh = "## 같은 판정에 닿는 다른 입력 꼴\n"
        case("f1051-step-section-missing", sa("# S1\n## 기각한 위험\n없음\n") == VIOLATION, None)
        got = {"blank": sa(sh + "\n"), "empty-item": sa(sh + "- \n"), "bare-none": sa(sh + "없음\n")}
        case("f1051-step-empty-list", set(got.values()) == {VIOLATION}, got)
        case("f1051-step-fenced-list", sa(sh + "```\n- 인자 꼴: 반복 플래그\n```\n") == VIOLATION, None)
        got = {"dash": sa(sh + "- 인자 꼴: `--x` 반복 → 마지막 값\n"), "num": sa(sh + "1. 울타리: 목록 안 울타리\n"),
               "then-next": sa(sh + "- 병렬: 두 실행이 같은 캐시\n## 다음\n")}
        case("f1051-step-list-ok", set(got.values()) == {OK}, got)
        got = {"dash": sa(sh + "없음 — 새 판정 · 분기가 없다(문서만 바꿨다)\n"), "hyphen": sa(sh + "없음 - 셀 이름만 바꿨다\n")}
        case("f1051-step-none-reason-ok", set(got.values()) == {OK}, got)
        lst = sh + "- 인자 꼴: `--x` 반복 → 마지막 값\n"
        case("f1075-boundary-missing", sa(lst, "") == VIOLATION and sa(lst, "\n## 원장 · 경계\n- 원장 PASS\n") == VIOLATION, None)
        got = {k: sa(lst, f"\n## 원장 · 경계\n{v}\n") for k, v in {
            "step-rc0": "- 경계: --step rc=0", "step-rc2-then-full": "- 경계: --step rc=2 좁힘 불가 → 전체 4b21a8b",
            "full-sha": "경계: 전체 4b21a8b", "na-reason": "- 경계: 해당 없음 — 앱 저장소(플러그인 저장소 아님)"}.items()}
        case("f1075-boundary-forms-ok", set(got.values()) == {OK}, got)
        got = {k: sa(lst, f"\n## 원장 · 경계\n{v}\n") for k, v in {
            "bare-narrow": "- 경계: 좁힘 불가", "na-no-reason": "- 경계: 해당 없음", "full-no-sha": "- 경계: 전체",
            "empty": "- 경계:", "full-ref": "- 경계: 전체 HEAD", "step-no-rc": "- 경계: --step 돌림"}.items()}
        case("f1075-boundary-bad-values", set(got.values()) == {VIOLATION}, got)
        # F-1342 — 끝에 한꺼번에 만든 Step 기록
        def batch(n, gap=0, plan_ago=3600, line=""):
            w = os.path.join(t2, f"batch-{next(seq)}")
            os.makedirs(os.path.join(w, "code")), os.makedirs(os.path.join(w, "plan"))
            body, now = lst + bline + "\n눈: fz-review 로 넘김\n", 1_700_000_000
            for rel, text, at in [("plan/plan-final.md", "x", now - plan_ago)] + [(f"code/step-{i}.md", body + (line if i == n else ""), now + gap * i) for i in range(1, n + 1)]:
                f = os.path.join(w, rel)
                open(f, "w").write(text), os.utime(f, (at, at))
            with contextlib.redirect_stdout(io.StringIO()):
                return step_artifact_check(f, True)
        got = {"batch": batch(3), "bare": batch(3, line="기록 시점: 한꺼번에\n"), "told": batch(3, line="- 기록 시점: 한꺼번에 — measure/cells.out 에 잰 값\n"),
               "spaced": batch(3, gap=300), "two": batch(2), "copied": batch(3, plan_ago=0)}
        case("f1342-records-written-at-once", got == {"batch": VIOLATION, "bare": VIOLATION, "told": OK, "spaced": OK, "two": OK, "copied": OK}, got)
        # F-1242 · F-1167 — 측정 도구를 더한 Step 의 메모리 검색 줄 · 구현하지 않은 계획 기대값의 근거
        dp = os.path.join(t2, "helper.patch")
        gauge = (lang_packs.SimpleNamespace(language="zz", extensions=[".zz"], mod=lang_packs.SimpleNamespace(MEASURE_CODE=(r"\bgrabPixels\b",))),)   # 대역 팩 — 어느 API 가 재는 코드인지는 그 언어 팩의 시험이 잰다
        open(dp, "w").write("diff --git a/Tests/BarTests.swift b/Tests/BarTests.swift\n--- a/Tests/BarTests.swift\n+++ b/Tests/BarTests.swift\n@@ -1,0 +2 @@\n+    func renderBar(_ v: Panel) -> Picture { v.grab(in: v.bounds) }\n")
        mem, api = lst + "\n메모리 검색: `grabPixels` → 0건\n", lst + "\n시험 helper 는 `grabPixels` 로 썼다\n"
        ap = os.path.join(t2, "api.patch")
        open(ap, "w").write("diff --git a/Src/Bar.zz b/Src/Bar.zz\n--- a/Src/Bar.zz\n+++ b/Src/Bar.zz\n@@ -1,0 +2 @@\n+    let p = v.grabPixels()\n")
        got = []
        for some in (gauge, ()):
            with mock.patch.object(lang_packs, "packs", lambda: some):
                got.append((sa(api), measure_tools(open(ap).read())))
        case("f1242-measure-api-comes-from-the-pack", got == [(VIOLATION, {"Src/Bar.zz": "grabPixels"}), (OK, {})], got)
        got = {"text": sa(lst + "\n시험 helper 는 `func measureBar(` 로 썼다\n"), "words": sa(lst + "\n렌더 하니스를 새로 만들었다\n"), "diff": sa(lst, diff=dp), "empty": sa(mem.replace("0건", ""), diff=dp),
               "ok": sa(mem, diff=dp), "plain": sa(lst + "\n기존 렌더 하니스로 다시 쟀다\n"), "unread": sa(lst, diff=dp + ".none")}
        case("f1242-measure-helper-needs-memory-line", list(got.values()) == [VIOLATION] * 4 + [OK, OK, UNRUN], got)
        ap_ = os.path.join(t2, "plain.patch")   # 이름만 비슷한 제품 코드 — 도구가 아니다
        open(ap_, "w").write("".join(f"diff --git a/{p} b/{p}\n--- a/{p}\n+++ b/{p}\n@@ -1,0 +2 @@\n+{ln}\n" for p, ln in (
            ("Src/List.swift", "    func applySnapshot(animating: Bool) {}"), ("tool.py", "def parse_args(argv):"), ("Src/Bar.swift", "    func render(_ m: Model) {}"), ("tests/test_a.py", "def parse_args(argv):"))))
        hp = os.path.join(t2, "named.patch")
        open(hp, "w").write("diff --git a/Src/Bar.swift b/Src/Bar.swift\n--- a/Src/Bar.swift\n+++ b/Src/Bar.swift\n@@ -1,0 +2 @@\n+    func measureBarHeight() {}\n")
        got = [sa(lst, diff=ap_), sa(lst, diff=hp)]
        case("f1242-product-names-are-not-tools", got == [OK, VIOLATION], got)
        drop = "- 계획 §3 의 '0개 = 0' 은 신호가 없어 구현하지 않음"
        got = [sa(lst + "\n" + x + "\n") for x in ("- 계획 §3.2 의 기대값은 구현하지 않음", "- 계획 기대값 둘은 미구현", "- 계획 기대값 하나는 생략했다", "- 계획을 고쳤다. 새 가드는 넣지 않는다")]
        case("f1167-dot-in-section-number-and-other-words", got == [VIOLATION] * 3 + [OK], got)
        got = [sa(lst + "\n" + x + "\n") for x in (drop + "(기록 있음)", drop + " — `Router.swift:41` 등록이 비동기다", drop + " — 실행: 콜드 실행 3회 0건", f"- ~~{drop[2:]}~~ 정정함", "- F-1 경고 — 계획 밖이라 넣지 않음", "- 계획 결정으로 가드는 넣지 않는다",
                                                     "- 계획대로 로그 추가는 생략했다", "- 계획 눈은 생략했다 — GPT 한도")]
        case("f1167-dropped-expectation-needs-evidence", got == [VIOLATION] + [OK] * 7, got)
        # F-1302 — 더한 줄 묶음마다 되돌리면 실패하는 시험
        rw = os.path.join(t2, "revert")
        os.makedirs(os.path.join(rw, "code"))
        rp = os.path.join(rw, "d.patch")
        open(rp, "w").write("".join(f"diff --git a/{p} b/{p}\n--- {o}\n+++ b/{p}\n{h}" for p, o, h in (
            ("Src/HomeFeed.swift", "a/Src/HomeFeed.swift", "@@ -10,2 +10,4 @@\n a\n+    notify(view)\n+    // 까닭\n b\n@@ -30,1 +32,2 @@\n c\n+    if changed { redraw() }\n@@ -50,1 +53,2 @@\n d\n+    }\n"),
            ("Src/New.swift", "/dev/null", "@@ -0,0 +1,2 @@\n+import UIKit\n+struct New {}\n"), ("Tests/ATests.swift", "a/Tests/ATests.swift", "@@ -1,0 +2 @@\n+func t() {}\n"))))

        def rt(*body, patch=rp, root=None):
            open(os.path.join(rw, "code", "step-1.md"), "w").write("## 되돌리면 실패하는 시험\n" + "\n".join(body) + "\n")
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(io.StringIO()):
                return revert_table_check(rw, patch, root), buf.getvalue()
        hd, ok_ = ("| 더한 줄 | 시험 | 본 결과 |", "|---|---|---|"), ("| `HomeFeed.swift:11` | `asksOnce` | 되돌리니 실패(0 != 1) |", "| New.swift | 못 지킴 — 모양만 있다 |")
        some = rt(*hd, *ok_, "| HomeFeed.swift:33 | redrawOnce | 통과 |")
        full = rt(*hd, *ok_, "| HomeFeed.swift:33 | redrawOnce | 되돌리니 실패 |")
        case("f1302-added-line-needs-failing-test", some[0] == VIOLATION and some[1].count("빈칸 Src/") == 1 and "HomeFeed.swift:33 — if changed" in some[1] and full[0] == OK, (some, full))
        got = [rt(), rt(*hd, "| HomeFeed.swift | asksOnce | 실패 |", ok_[1]), rt(patch=rp + ".none")]
        case("f1302-empty-table-and-bare-name", [x[0] for x in got] == [VIOLATION, VIOLATION, UNRUN] and got[0][1].count("빈칸 Src/") == 3 and got[1][1].count("빈칸 Src/") == 2, got)
        # F-1364 — 지운 줄의 낱말을 빼기만 한 줄은 묻지 않는다
        sp = os.path.join(rw, "shrink.patch")

        def asked(old, new):
            open(sp, "w").write(f"diff --git a/src/a.py b/src/a.py\n--- a/src/a.py\n+++ b/src/a.py\n@@ -1,9 +1,9 @@\n a = 1\n" + "".join(f"{t}{x}\n" for t, xs in (("-", old), ("+", new)) for x in xs) + " b = 2\n")
            return int(re.search(r"더한 줄 묶음 (\d+)", rt(patch=sp)[1]).group(1))
        call = "    result = compute(alpha, beta, verbose)"
        got = [asked([call], ["    result = compute(alpha, beta)"]), asked(["if go(a, b):", "", "    return log(a, b)"], ["if go(a):", "", "    return log(a)"])]   # 남은 조건 낱말은 뺀 것이 아니다
        case("revert-word-removal-only-exempt", got == [0, 0], got)
        got = [asked([call], [x]) for x in ("    result = compute(alpha, beta, verbose, extra)", "    result = compute(alpha, extra)", "    result = compute(beta, alpha)")]
        case("revert-one-removed-line-exempts-one", [asked([call] * n, ["    result = compute(alpha, beta)"] * 2) for n in (1, 2)] == [1, 0], got)   # 지운 한 줄이 두 줄로 늘면 둘째 호출은 새 동작이다
        pair = ["    emit(event)", "    emit(event, trace)"]   # 첫 줄이 어느 지운 줄과 짝지어도 둘 다 줄인 것이다
        two = [asked(["    emit(event, verbose, trace)", "    emit(event, verbose)"], xs) for xs in (pair, pair[::-1], pair + pair[:1])]
        case("revert-pairing-ignores-line-order", two == [0, 0, 1], two)
        got += [asked([call], ["    result = compute(alpha)", "    notify(result)"]), asked([call], [call.strip()]), asked([], ["b"])]   # 끝 둘: 들여쓰기만 바뀐 줄 · 문맥 줄 `b = 2` 의 일부
        case("revert-one-word-added-asked", got == [1] * 6, got)
        got = {o: asked([o], [n]) for o, n in (("ready = loaded and not busy", "ready = loaded"), ("let ok = !flag", "let ok = flag"), ("let ok = a && b", "let ok = a"), ("let ok = a || b", "let ok = a"),
                                               ("let x = a ? b : c", "let x = b"), ("wait = n >= 3", "wait = n > 3"),
                                               ("wait = n >= 3", "wait = n"), ("busy(n > 0)", "busy(n)"), ("let ok = a == b", "let ok = a"),
                                               ("ok = n >-1", "ok = n"), ("ok = x is None", "ok = x"), ("ok = k in seen", "ok = k"),
                                               *((f"{w} go(a)", "go(a)") for w in "or if elif else guard while for case switch return raise throw throws try catch except finally break continue assert".split()))}
        case("revert-condition-removed-asked", set(got.values()) == {1}, got)
        # F-1364 — 저장소의 파일이 diff 와 같으면 구문으로 가른다: 제품 함수의 문자열 안 `def self_test(` 는 시험이 아니다
        def rooted(src, at, stale=False, blob=""):
            open(os.path.join(rw, "m.py"), "w").write(("x = 0\n" if stale else "") + src)
            ls = src.split("\n")
            open(sp, "w").write(f"diff --git a/m.py b/m.py\n{blob}--- a/m.py\n+++ b/m.py\n@@ -{at - 1},2 +{at - 1},3 @@ def f():\n {ls[at - 2]}\n+{ls[at - 1]}\n {ls[at]}\n")
            return int(re.search(r"더한 줄 묶음 (\d+)", rt(patch=sp, root=rw)[1]).group(1))
        quoted = 'def f():\n    s = """\ndef self_test():\n"""\n    go(s)\n    return s\n'
        real = "def f():\n    pass\n\n\n@cache\ndef _self_test(\n        a):\n    go(a)\n    return a\n"
        got = dispositions("| 1 | C1 | 고침 | s2 |\n| C2 | 닫음 — C1 고침으로 해결 |\n| C3 | 물음 3줄 | 고침을 되돌리니 실패 |\n| 고침 | 고친 자리 |\n")
        case("disposition-is-the-first-cell-that-says-one", got == [(["1", "C1"], "고침"), (["C2"], "닫음"), (["C3"], "물음")], got)
        got = dispositions("| id | 처분 | 재현 |\n|---|---|---|\n| C1 | 닫음 | 고침 전에도 같다 |\n| C2 | | 고침 전에 재현 |\n\n글\n\n| C3 | s1 | 고침 |\n")
        case("disposition-column-is-the-one-the-head-names", got == [(["C1"], "닫음"), (["C3", "s1"], "고침")], got)
        got = [rooted(quoted, 5), rooted(real, 8), rooted("CELLS = [\n    1,\n    go(2),\n]\n", 3), rooted(quoted, 5, stale=True)]
        case("f1364-self-test-by-syntax-when-source-matches", got == [1, 0, 0, 1], got)
        # 리뷰 diff 뒤에 파일을 고쳤어도 diff 머리가 가리키는 객체의 글로 가른다. 객체가 없으면 diff 만 읽는다
        gitr = lambda *a: subprocess.run(["git", "-C", rw, "-c", "core.hooksPath=/dev/null", *a], capture_output=True, text=True).stdout.strip()   # noqa: E731
        late = quoted + "\n\ndef self_test():\n    a()\n    b()\n    c()\n"
        rooted(late, 11), gitr("init", "-q")
        head = f"index 0000000..{gitr('hash-object', '-w', 'm.py')[:12]} 100644\n"
        got = [rooted(late, 11, stale=True, blob=head), rooted(late, 5, stale=True, blob=head), rooted(late, 11, stale=True, blob="index 0000000..1234567 100644\n")]
        case("f1364-reviewed-blob-read-after-later-edits", got == [0, 1, 1], got)
        # F-1394 — 고친 줄의 패치에서는 처음 diff 의 줄 번호가 덮지 못한다 · 글을 적은 행은 덮는다
        fp = os.path.join(rw, "fix.patch")
        shutil.copyfile(rp, fp)
        got = [rt(*hd, ok_[0], "| HomeFeed.swift:33 | redrawOnce | 되돌리니 실패 |", ok_[1], patch=fp)[0],
               rt(*hd, "| HomeFeed.swift — notify(view) | asksOnce | 되돌리니 실패 |", "| HomeFeed.swift — if changed { redraw() } | redrawOnce | 되돌리니 실패 |", ok_[1], patch=fp)[0]]
        case("f1394-fix-patch-rows-need-the-text", got == [VIOLATION, OK], got)
        os.makedirs(os.path.join(rw, "review"))   # 구현 기록이 없는 단독 리뷰 — 고친 줄의 표는 리뷰 기록에 있고, 처음 diff 의 표로는 쓰지 않는다
        with open(os.path.join(rw, "review", "self-review.md"), "w") as fh:
            fh.write("## 되돌리면 실패하는 시험\n" + "\n".join((*hd, "| HomeFeed.swift — notify(view) | asksOnce | 실패 |", "| HomeFeed.swift — if changed { redraw() } | redrawOnce | 실패 |", ok_[1])) + "\n")
        got = [rt(patch=fp)[0], rt()[0]]
        shutil.rmtree(os.path.join(rw, "review"))
        case("f1394-standalone-review-keeps-the-table-in-its-record", got == [OK, VIOLATION], got)
        # F-1364 — 파이썬 자체 시험 안의 줄은 묻지 않는다. 이름이 비슷한 제품 함수 · 이름 모를 자리 · 시험 뒤에 새로 시작한 함수 · 다른 언어는 묻는다
        def inside(head, *lines, path="src/a.py"):
            open(sp, "w").write(f"diff --git a/{path} b/{path}\n--- a/{path}\n+++ b/{path}\n@@ -9,2 +9,{2 + len(lines)} @@ {head}\n     a = 1\n" + "".join(f"+{x}\n" for x in lines) + "     b = 2\n")
            return int(re.search(r"더한 줄 묶음 (\d+)", rt(patch=sp)[1]).group(1))
        x = "    go()"
        got = [inside("def self_test() -> int:", x), inside("def _self_test_cases(t):", x), inside("CELLS = (", x), inside("SWEEP_CELLS: list = [", x), inside("def main():", "def selftest():", x), inside("def main():", x, path="scripts/fz_readers_selftest.py")]
        case("revert-self-test-lines-exempt", got == [0] * 6, got)
        got = [inside("", x), inside("def self_test_total(out):", x), inside("def _row_cells(r):", x), inside("def self_test():", x, "def go():", x), inside("def self_test():", x, "X = 1"), inside("def self_test() {", x, path="src/a.swift"), inside("def main():", x, path="src/device_selftest.py")]
        case("revert-self-test-lookalikes-asked", got == [1] * 7, got)

        def two(first):   # 첫 hunk 뒤에 옛 이름을 머리에 단 둘째 hunk 가 온다
            open(sp, "w").write("diff --git a/src/a.py b/src/a.py\n--- a/src/a.py\n+++ b/src/a.py\n" + first + "@@ -20,2 +20,3 @@ def self_test():\n     d = 1\n+    go()\n     e = 1\n")
            return int(re.search(r"더한 줄 묶음 (\d+)", rt(patch=sp)[1]).group(1))
        got = [two("@@ -1,3 +1,3 @@\n-def self_test():\n+def serve():\n     a = 1\n     b = 1\n"), two("@@ -5,2 +5,3 @@ def self_test():\n     a = 1\n+def serve():\n     b = 1\n"),
               two("@@ -1,3 +1,3 @@\n def self_test():\n-    a = 1\n+    a = 2\n     b = 1\n"), two("@@ -1,2 +1,3 @@ def serve():\n     a = 1\n+    a = 2\n     b = 1\n")]
        case("revert-self-test-renamed-or-split-asked", got == [2, 2, 0, 1], got)
        got = {v: rt(*hd, *ok_, f"| HomeFeed.swift:33 | redrawOnce | {v} |")[0] for v in ("되돌려도 실패하지 않음", "되돌려도 실패가 나지 않음", "실패가 보이지 않았다", "실패 수 0", "실패 안함", "실패를 재현하지 못함", "실패 0", "통과 9 · 실패: 0", "실패한 시험 없음", "0건 실패", "실패할 것으로 예상")}
        case("f1302-not-failed-is-not-proof", set(got.values()) == {VIOLATION}, got)
        got = {v: rt(*hd, *ok_, f"| HomeFeed.swift:33 | redrawOnce | {v} |")[0] for v in ("실패 1건", "실패 0.2초", "실패(0 != 1)", "되돌리니 실패: 0 != 1", "실패 0 ≠ 1", "실패하지 않던 시험이 실패", "10개 실패")}
        case("f1302-seen-failure-ok", set(got.values()) == {OK}, got)
        got = [rt("없음 — 문서만 바꿨다")[1].count("빈칸 Src/"), rt("없음 — HomeFeed.swift 는 변이 표가 잰다")[1].count("빈칸 Src/"), rt("없음 — `Src/HomeFeed.swift` · New.swift 는 변이 표가 잰다")[0]]
        case("f1302-waiver-covers-only-named-files", got == [3, 1, OK], got)   # 한 Step 의 '없음' 이 다른 Step 의 코드까지 면제하지 않는다
        got = [rt(*hd, *ok_, f"| HomeFeed.swift{x} | redrawOnce | 실패 |")[0] for x in (":29", ":29 — `if changed { redraw() }`", " — if changed { redraw() }", " — 다른 글이다")]
        case("f1302-moved-line-matched-by-its-text", got == [VIOLATION, OK, OK, VIOLATION], got)
        tp = os.path.join(rw, "twins.patch")
        open(tp, "w").write("".join(f"diff --git a/{p} b/{p}\n--- a/{p}\n+++ b/{p}\n@@ -1,1 +1,2 @@\n a\n+    go()\n" for p in ("A/Foo.swift", "B/Foo.swift")))
        got = [rt(*hd, f"| {x}Foo.swift:2 | t | 실패 |", f"| {y}Foo.swift:2 | t | 실패 |", patch=tp) for x, y in (("", ""), ("A/", ""), ("A/", "B/"))]
        case("f1302-same-name-files-need-a-path", [(x[0], x[1].count("✗ 빈칸")) for x in got] == [(VIOLATION, 2), (VIOLATION, 1), (OK, 0)], got)
        mv = os.path.join(rw, "move.patch")
        open(mv, "w").write("diff --git a/A.swift b/B.swift\nsimilarity index 100%\nrename from A.swift\nrename to B.swift\n")
        cut = os.path.join(rw, "cut.patch")
        open(cut, "w").write("diff --git a/A.swift b/A.swift\n--- a/A.swift\n+++ b/A.swift\n")
        got = [rt("없음 — 이름만 바꿨다", patch=mv)[0], rt("없음 — 이름만 바꿨다", patch=cut)[0]]
        case("f1302-rename-only-diff-has-no-lines", got == [OK, UNRUN], got)
        # F-1242 — 작업 전체 diff 가 더한 측정 도구: 그 파일을 적은 Step 에, 아무도 적지 않았으면 어느 Step 에든 메모리 검색 줄(step-1 은 되돌림 사유가 이름을 댄다)
        two_ = os.path.join(rw, "code", "step-2.md")
        waive, memo = "없음 — Bar.swift 는 화면으로 본다", "메모리 검색: `measureBarHeight` → 0건"

        def tool(first, second):
            open(two_, "w").write(second + "\n")
            return rt(waive, first, patch=hp)[0]
        got = [tool("", ""), tool(memo, ""), tool("", memo), tool("", "Bar.swift 를 고쳤다\n" + memo)]
        case("f1242-whole-diff-tool-needs-memory-line", got == [VIOLATION, OK, VIOLATION, OK], got)
        open(two_, "w").write(memo + "\n")
        got = ["메모리 검색:` 줄이 없다" in rt("표 없음", patch=hp)[1]]   # 어느 Step 도 그 파일을 적지 않았다 — 줄이 어디든 있으면 된다
        os.unlink(two_)
        got.append("step-1.md 에 `메모리 검색:` 줄이 없다" in rt("표 없음", patch=hp)[1])
        case("f1242-whole-diff-tool-unnamed-file", got == [False, True], got)
        me_ = [sa(lst, f"\n경계: --step rc=0\n{x}\n", True) for x in ("눈: 1 — small\n- 코드 눈: GPT", "- 눈: fz-review 로 넘김", "", "눈:", "```\n눈: 1 — x\n```", "눈: 1 — small", "눈: 없음", "눈: 2 — x\n- 코드 눈: GPT")]
        case("step-need-eye", me_ == [OK, OK] + [VIOLATION] * 6, me_)
        two_diff = os.path.join(rv(view, "없음", None)[0], "review", "diff.patch")
        me_ = [sa(lst, f"\n경계: --step rc=0\n{x}\n", True, two_diff) for x in ("눈: 1 — x\n- 코드 눈: GPT", "눈: 2 — x\n- 코드 눈: GPT\n- 구조 눈: 새 Claude", "눈: fz-review 로 넘김")]
        case("step-eye-count-remeasured", me_ == [VIOLATION, OK, OK], me_)
        case("f1075-boundary-fenced", sa(lst, "\n## 원장 · 경계\n```\n- 경계: --step rc=0\n```\n") == VIOLATION, None)
        got = {"body": ra(body_plain, "없음", ""), "body-v5": ra(body_plain, "없음", v5), "view-name-no-token": ra(view_named, "없음", "")}
        case("f1017-trigger-by-body-token", got == {"body": VIOLATION, "body-v5": OK, "view-name-no-token": OK}, got)
        # wave2 S17 — 문언이 있는지만 보면 자리를 옮겨도 통과한다: 실제 fz-review SKILL.md 에서 자리를 잰다
        rl = open(os.path.join(os.path.dirname(SCRIPT_DIR), "skills", "fz-review", "SKILL.md"), encoding="utf-8").read().splitlines()
        h5 = [i for i, x in enumerate(rl) if x.startswith("### 검증 5")]
        first5 = next((x for x in rl[h5[0] + 1:] if x.strip()), "") if len(h5) == 1 else ""
        p7 = [i for i, x in enumerate(rl) if x.startswith("## Phase 7")]
        close7 = next((x for x in rl[p7[0]:] if x.startswith("2. ") and "마감 검사는 명령 하나다" in x), "") if len(p7) == 1 else ""
        case("f1017-doc-trigger-wording — fz-review 검증 5 머리 아래 첫 줄이 토큰 발동(`파일 이름 아님`) · Phase 7 2번이 `stage_close.py review` 와 그 안의 `--review-artifact` 검사",
             first5.startswith("발동 = diff 추가 줄의") and "파일 이름 아님" in first5 and all(x in close7 for x in ('stage_close.py" review --work-dir', "--review-artifact {WORK_DIR}/review/self-review.md")), (first5[:60], close7[:60]))
        env = {k: v for k, v in os.environ.items() if k != "PYTHONPATH"}
        me = os.path.join(SCRIPT_DIR, "check_evidence_slots.py")

        def cli(*args):
            r = subprocess.run([sys.executable, "-B", me, *args], capture_output=True, text=True, env=env, cwd=t2, stdin=subprocess.DEVNULL)
            return r.returncode, r.stdout
        w5, a5 = rv(dc, "없음", dh + "| Material:1 | `glassEffect(_:in:)` | 맞음 |\n")   # 팩과 무관하게 diff 를 읽어야 아는 칸
        ok = cli(w5, "--review-artifact", a5)
        w0, a0 = rv(dc, "없음", "")
        miss = cli(w0, "--review-artifact", a0)
        case("f1018-hunk-reader-any-cwd", miss[0] == VIOLATION and "문서 주석 대조" in miss[1] and ok[0] == OK, (miss, ok))
        skip = cli("--review-artifact", a0)
        gone = cli(os.path.join(t2, "no-such-dir"), "--review-artifact", a0)
        # F-1016 · F-1018 을 partial 로 남긴 산출물 꼴 재생 — 앞 판은 둘 다 exit 0(거짓 통과)이었다
        def told(work, art):
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                return review_artifact_check(work, art), buf.getvalue()
        w16, a16 = rv(view, ui_skill, v5 + "예시:\n```markdown\n    ```\n" + slot(view) + "```\n")   # 열린 울타리 안 네 칸 백틱 뒤 예시 표
        r16 = told(w16, a16)
        case("f1016-review-artifact-incident-shape", r16[0] == VIOLATION and "스택 스킬 판정" in r16[1], r16)
        w18, a18 = rv(view, "없음", "## 검증 5: UI/UX\n예시:\n```markdown\n- body 구조 변경 — 레이아웃 영향 clear\n```\n")   # 소개 줄 + 울타리 예시뿐
        r18 = told(w18, a18)
        case("f1018-review-artifact-incident-shape", r18[0] == VIOLATION and "판정 문장" in r18[1], r18)
        full = ("# S3 — 같은 러너 한 번만\n\n## 바꾼 것\n- run_runners.py --once\n\n## 기각한 위험\n- `R-1` — 캐시 경쟁 · 근거: 게이트마다 새 폴더 · 재현: 셀\n\n"
                "## 원장 · 경계\n- 경계: --step rc=0\n\n"
                "## 같은 판정에 닿는 다른 입력 꼴\n- 인자 꼴: 같은 러너를 다른 인자로 → 열쇠가 다르다\n- 병렬: 두 게이트가 같은 캐시 → 게이트마다 폴더\n")
        fs, fv = os.path.join(t2, "step-full.md"), os.path.join(t2, "step-cut.md")
        open(fs, "w").write(full)
        open(fv, "w").write(full.split("## 같은 판정에 닿는 다른 입력 꼴")[0])
        ok_s, bad_s = cli("--step-artifact", fs), cli("--step-artifact", fv)
        case("f1051-cli-step-artifact-ok", ok_s[0] == OK, ok_s)
        case("f1051-cli-step-artifact-violation", bad_s[0] == VIOLATION and "같은 판정에 닿는 다른 입력 꼴" in bad_s[1], bad_s)
        case("f1018-no-workdir-skip-reported", skip[0] == UNDETERMINED and skip[1].startswith("SKIP") and gone[0] == UNRUN, (skip, gone))
    print(f"self-test {passed}/{total} passed")
    return OK if passed == total else 1


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    ap.add_argument("work_dir", nargs="?")
    ap.add_argument("--tier", type=int, choices=(0, 1, 2, 3))
    ap.add_argument("--profile", choices=PROFILES, default="peer-review",
                    help="plan · discover · fix · code · review = 첫 단계 활성 기록 · 에러 전파 인용만(Tier 슬롯 없음 · F-534)")
    ap.add_argument("--self-test", action="store_true")
    ap.add_argument("--test-run", action="store_true",
                    help="Deliver 앞 PR 테스트 기록만 본다 — risk.json pr_tests ↔ review.json testRun · skipped test-run(F-580 · 실행 기록 없음)")
    ap.add_argument("--lang-cover", action="store_true",
                    help="계획 범위(plan/read-scope.txt ∪ plan/write-scope.txt)의 코드 언어 ↔ tools.md 첫 줄의 켜진 언어 · 미덮임 표지(실행 기록 없음)")
    ap.add_argument("--review-artifact", metavar="FILE",
                    help="리뷰 산출물(self-review.md)의 `검증 5` 절 · `스택 스킬 판정` 칸 — diff 토큰으로 요구를 정한다(F-1016 · F-1017 · F-1018 · 실행 기록 없음)")
    ap.add_argument("--diff", help="--review-artifact(기본 <WORK_DIR>/review/diff.patch) · --step-artifact 의 diff — 그 Step 의 것이면 더한 측정 도구를, --need-eye 와 함께면 작업 전체의 것으로 눈의 수를 본다")
    ap.add_argument("--step-artifact", help="Step 산출물(step-N.md)의 '같은 판정에 닿는 다른 입력 꼴' 칸만 본다 — 작업 폴더 인자 불요(F-1051)")
    ap.add_argument("--need-eye", action="store_true", help="--step-artifact 와 함께 — 마지막 Step 산출물에 `눈:` 줄도 있어야 한다(fz-code 8.5)")
    ap.add_argument("--revert-table", action="store_true", help="더한 줄 묶음마다 `## 되돌리면 실패하는 시험` 행이 있는가 — WORK_DIR 의 code/step-*.md ↔ diff(F-1302)")
    ap.add_argument("--root", metavar="DIR", help="--revert-table 의 대상 저장소 — 리뷰 때의 글이나 지금 파일이 diff 와 같으면 파이썬 자체 시험을 구문으로 가른다(없으면 diff 만 읽는다)")
    ap.add_argument("--plan-eye", metavar="FILE", help="계획 검증 결과(plan/verify-result.md)에 누가 계획을 봤는지 적혔는가 — 작업 폴더 인자 불요")
    a = ap.parse_args()
    if a.self_test:
        return self_test()
    if a.step_artifact is not None:
        return step_artifact_check(a.step_artifact, a.need_eye, a.diff)
    if a.plan_eye is not None:
        return plan_eye_check(a.plan_eye)
    if a.review_artifact is not None and not a.work_dir:
        print("SKIP: 작업 폴더 없음 — 리뷰 산출물 칸 검사를 건너뛴다(저장 없이 진행한 리뷰 · 통과 아님 — 완료 보고에 건너뜀을 적는다)")
        return UNDETERMINED
    if not a.work_dir:
        log("UNRUN: WORK_DIR 인자가 필요하다")
        return UNRUN
    if a.revert_table:
        return revert_table_check(a.work_dir, a.diff, a.root)
    if a.review_artifact is not None:
        return review_artifact_check(a.work_dir, a.review_artifact, a.diff)
    if a.test_run:
        return test_run_check(a.work_dir, a.tier)   # Deliver 검사 — 실행 기록을 열지 않는다(시작은 5.5 검사가 이미 남겼다)
    if a.lang_cover:
        return lang_cover_check(a.work_dir)
    rc = check(a.work_dir, a.tier, profile=a.profile)
    if rc == OK and a.profile == "peer-review":
        record_start(a.work_dir, a.tier if a.tier is not None else tier_file(a.work_dir))
    return rc


if __name__ == "__main__":
    sys.exit(main())
