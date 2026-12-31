#!/usr/bin/env python3
# fz-readers: waived fence=7,human=7 — 리뷰 코멘트 본문의 코드 펜스 본문 추출(게시 대안 해시 · suggestion) · `origin` 은 리뷰 이슈의 출처 칸(regression · pre-existing)이다 — 대화록의 사람 글 판별이 아니다
"""check_comment_worthy.py — 큐레이션한 리뷰(review.json 에 `excluded` 키)의 코멘트 가치 계약 검사 (Curate · D1~D4).

왜: 피어 리뷰가 후보를 거의 다 코멘트로 올렸다 — 도달 경로 없는 추론 · SDK 내부 가정 · 이미 달린 스레드 중복 · 원래 있던 문제까지.
Curate 는 후보마다 "코멘트 | 제외(E1~E8)" 를 고르게 하고, 이 검사기가 그 결과를 기계로 본다(문서 규칙만으로는 발화하지 않았다 — F-285).

issue(코멘트할 것) 필수:
  kind             bug | structure | quality | intent-question
  evidence[]       하나 이상이 `path:line[-line]@sha` — sha 는 review.json `target.sha`(gather 의 target.json · PR 이면 headRefOid)의 접두
                   (`pr.headSha` 는 게시 메타일 뿐이다 — 브랜치 대상은 pr 이 없다)
  bug              repro{status: reproduced | code-determined, how} · symptom_screen · symptom_reach
  structure|quality measure(관례 표본 N:M 필수 — 이번 형태 N : 다른 형태 M 을 센 수 · 중복 줄 수 · 결함 위험은 덧붙인다 ·
                   측정값 없는 구조 제안은 E3 · N:M 이 없으면 위반 — 어느 쪽이 관례인지 세지 않은 비대칭 지적이다(F-053) ·
                   '나머지' · '하나씩 분류하지는 않았다' 같은 미계수 표지가 있으면 위반 · 센 방법(백틱 명령 · 경로 · 전수)이 없으면 WARN(F-1003))
  axis             있으면 render_review.AXES 중 하나 — 렌더러가 같은 집합으로 거부한다(F-1004)
  major 이상       chain[{step, grade: code | comment | inference}] — 인과 체인을 단계로 쪼개 근거 종류를 단다. 주석 · 추론 단계가
                   하나라도 있으면 major 이상 불가(F-116 — 주석 인용 단계 위에 선 major 가 회수됐다)
                   severity_basis{kind: output-change | path-only | zero-cases, note} — 무게의 근거. path-only(경로만) ·
                   zero-cases(사례 0) 면 major 이상 불가(F-090 — 사실 게이트는 9개인데 무게 게이트가 0개였다)
  제안 식별자      suggestion · comment 의 백틱 · 코드 펜스 안 식별자가 review.json 폴더 head/ · base/ · diff.patch 어디에도 없으면
                   위반 — 새로 만드는 심볼이면 symbol_notes{이름: new}, SDK 심볼이면 {이름: sdk}(F-063 — 없는 메서드를 부르는
                   제안이 나갔다). head/ 가 없으면 대조하지 않고 info 줄에 적는다
  origin           regression · improvement 중 하나(pre-existing 은 E4 로 제외 · 리포트 ④ · 그 밖 표기는 위반 — F-037 우회 차단)
  base_evidence    origin=regression 이면 `path:line@sha` — sha 는 review.json meta.base_sha 이고, meta.base_sha 는 review.json 폴더의
                   base-sha.txt(gather 가 base/ 를 뜬 커밋)와 같다. 그 파일이 없으면 판정 불가(exit 2) · head · 로컬 develop sha 는 위반(F-037)
  base_quote       origin=regression 이면 base 원문 인용(그 줄의 코드) — 위치만으로는 base 를 열어 봤다는 증거가 아니다(F-037).
                   review.json 폴더에 base/<path> 가 있으면 base_evidence 줄 ±2 안에 그 인용이 있어야 한다(공백 정규화)
  suggestion       있다(조치 없는 지적은 E6) — intent-question 은 질문이 조치라 면제
  refute           재검증 기록(반박 시도와 결과)
  comment          코드 펜스 밖 산문 ≤ 4줄 · 마무리 어조(…부탁드립니다 · …여쭙습니다 · ?)가 없으면 WARN(차단 아님)
  duplicateOf      있으면 위반 — 중복은 E5 로 제외한다
  기존 스레드      curate/existing-threads.json(없으면 옛 자리 — 작업 폴더 바로 아래 · status ok)에 같은 path ±3줄 스레드가 있으면 duplicateOf(→ 제외) 또는 distinctFrom[{thread, why}]
  premiseCheck     id · covers 가 후보 원본(candidates[].limits)에 premise-island(확인 안 한 전제) · weak-evidence(근거 약함) 한정이
                   붙은 후보면 premiseCheck{how: measured, note}(전제 · 근거를 잰 기록) 필수 — 없거나 measured 가 아니면 위반 · 재지 못했으면
                   E1 로 제외한다. final-state-ok 는 대상이 아니다. 한정은 review.json 이 아니라 원본에서 읽는다(F-644 — 병합기의 한정은
                   severity 만 깎고 Curate 에 닿지 않았다)
  후보가 둘 이상 한정을 지면 premiseCheck.of 에 그 후보 id 를 모두 적는다(owner 의 전제를 잰 것이 covers 의 전제를 잰 것이 아니다 · F-1164)
  judgedBy         GPT 만 찾은 후보의 severity · origin 을 그대로 옮긴 카드는 judgedBy{how: legacy | head-code | sibling | reach, note} — 레거시 대조 ·
                   head 코드 결정 · 형제 N:M · 기존 코드면 도달. ⛔ reach 는 regression 의 근거가 아니다 — 지금 쓰는 곳이 0 이어도 새 코드의 흠은 흠이다(F-1164)
  valueSources     what · comment 의 수치(두 자리 이상 · 소수)마다 [{token, kind: measured | fixture | diff, file}] — 그 값이 출처 파일(diff 는 diff.patch)에
                   없거나 출처 칸이 없으면 WARN(F-1243)
  주장 범위 WARN   refute · what · comment 가 '그 소비자는 해당 없음' 인데 measure 에 호출처 N:M(전수 : 추적한 수)이 없다(F-1125) · measure · conventionBasis 의
                   base 항을 `base/` 사본으로만 셌다 — 바뀐 파일만 든 부분 사본이다(F-1166) · what · comment 의 화면 이름이 evidence/caller-analysis.md
                   `## 호출` 의 그 함수 행에 없다(F-1184)
excluded[]       {id, what, code E1~E8, reason} · E5 = duplicateOf(+선택 reply 답글 초안) · E8 = refute
                 E1 = 코드로 판정하지 못했다. cannotJudge(코드로 정하지 못한 까닭)가 있어야 하는 때: 사유가 도달 · 생산 · 노출 · 호출 없음을 말한다(F-1165) ·
                 후보 원본이 origin regression 이다(F-1252) · 후보 줄이 이 PR 이 더한 줄이다(F-1256). cannotJudge 자신이 '호출처 0' 꼴이어도 위반이다 —
                 코드로 판정했으면 코멘트로 올려 도달을 severity 에만 반영하거나 E3 · E8 로 둔다
                 E8 의 근거가 프로브 · 시뮬레이터 실측이면 scope{claimed, measured, covers: true}(review_merge.probe_gap) — 덮지 못하면 E1 · E2 다(F-1090)
                 E1 · E8 이 '경로 0 · 호출 없음' 을 근거로 들면 scope{forms: [검색한 꼴], overloads: 그 API 의 같은 이름 형제 수(API 가 아니면 0)} — forms 가 overloads 보다 적으면
                 위반이다(F-1162). 병합본 관찰 후보가 이미 든 scope 는 그대로 읽는다
                 cites{"<카드 id>": 그 카드 comment 의 sha256 앞 12자} — reason(premiseChecks 는 note)이 include 카드를 부르면 적는다. 없으면 WARN ·
                 카드 문안이 바뀌어 값이 다르면 위반 — 부른 문장을 다시 읽고 맞춘다(F-1161)
                 E5 duplicateOf 는 스레드(답글 포함) id 나 리뷰 본문 · 대화 댓글의 id(F-1442)다 — 스레드 목록이 있으면 render_review.tid 로 접어 대조하고
                 맞는 id 가 없으면 위반(자유 글 · F-1000 — 렌더러의 독립 발견 표가 짝을 못 찾아 '근접만' 으로 조용히 내렸다). 본문 · 대화에는 답글 자리가
                 없어 그 id 에 reply 를 함께 적으면 위반이다
                 disposition — gpt-crossmodel-result.json 이 그 후보에 challenge · reverse 를 남겼으면 필수다(F-1438 — Tier 와 상관없이 본다)
산문 인용        issue comment · excluded reason · reply 의 `path:line[-line]` 을 review.json 폴더 head/<path> 원문과 대조한다 — 그 줄이 없거나
                 구간이 전부 빈 줄 · 주석 표지만 있는 줄(`///` · `//` · `#` 뒤에 아무것도 없다 — 빈 doc 줄)이면 위반 ·
                 그 항목에 citeExpect{"path:line": "토큰"} 을 적었으면 그 줄(구간)에 토큰이 있어야 하고 산문에 없는 키도 위반이다. 다른 커밋
                 @sha 를 붙인 인용은 대조하지 않고, head/<path> 가 없으면 대상 sha 트리(repo-root.txt 의 저장소 · 폴더의 swarm-tree-<sha>)에서
                 읽어 같은 대조를 한다(F-900 — head/ 는 바뀐 파일뿐이다) · 거기서도 못 읽으면 WARN(미검증)이다(F-645 — 눈으로 센 줄 번호가 어긋난 채 통과했다)
strengths        string[] 그대로 · 원소마다 strengthGaps[{claim(= 그 강점), uncovered(그 강점이 못 막는 시나리오 — 비지 않음)}](F-117 · F-517)
  E1 코드로 판정하지 못함                   E2 SDK · 바이너리 내부 동작 가정       E3 결함 없는 설계 선호(측정값 없음)
  E4 원래 있던 문제 — 리포트 ④ 참고          E5 기존 스레드와 중복(스레드 id)        E6 작성자가 할 조치가 없음
  E7 작업 트리에서 읽은 사실(대상 SHA 아님)   E8 재검증에서 반박됨(반박 근거 인용)
risk.json 슬롯   review.json 폴더 risk.json(gather)의 plugin_refs 가 비지 않으면 pluginRefsRead[{plugin, refs, skipped{참조: 사유}}] 가 플러그인마다(F-520) — 참조 이름은
                 하나씩 refs(읽음) 또는 skipped(안 읽은 사유)에 있어야 한다(F-1306) ·
                 runtime_axes 가 비지 않으면 runtimeAxes[{axis, how: probe | gpt | none, note}] 가 축마다(none 은 note 사유 · F-258).
                 risk.json 이 없거나 판독 불가면 대조하지 않는다(info)
커버리지         candidates(review.json `candidates` 가 가리키는 merged.json `candidates[].id` ∪ synthesized `issues[].id`)
                 ⊆ issues ∪ excluded ∪ covers. covers: 대상 id 는 candidates 에 실재 · 한 후보는 소유자 하나 · 소유자 id 는 covers 대상이 아니다.
                 excluded 의 covers 는 묶음 제외다(대상 id 를 모두 적는다)
GPT 패스         review.json 옆 `gpt-independent/` 가 있는데(GPT 독립 패스가 돌았다) merged.json 이 candidates 에 없으면 판정 불가 —
                 review.json `gptPass` 가 있으면 폴더보다 선언이 먼저다 — `independent` 면 merged.json 필수 · `none` 이면 묻지 않는다
교차 판정        Tier(review.json 폴더 tier.txt) ≥ 1 이고 gptPass=independent 면 GPT 가 찾지 않은 이슈마다 crossModel{verdict: agree | challenge |
                 supplement | reverse | abstain | unavailable, note, disposition, source{file, targetId}}(F-764 · T1 — GPT 가 찾은 것만 Claude 가
                 검증하고 Claude 가 찾은 것은 GPT 가 보지 않았다). GPT 발견 = 병합본 귀속 — 이슈 id · covers 가 병합본의 source gpt 후보이거나
                 gpt 후보가 든 그룹(groups[].members)의 멤버다. ⛔ issue.foundBy 만으로는 면제하지 않는다(Lead 가 적는 칸이다).
                 note 는 비지 않는다 · challenge · reverse · abstain 은 disposition(Lead 처분)도 · unavailable 밖은 source 필수 — file 은
                 `gpt-crossmodel-result.json`(Curate peer-da) · `gpt-da-result.json`(Tier 3 DA) 둘 중 하나(WORK_DIR 상대 — 다른 이름 · 절대 경로 ·
                 `..` 은 위반)이고 그 파일 challenges[] 에 target_issue_id == targetId · action == verdict 가 있어야 하며 targetId ∈ {이슈 id} ∪ covers
                 (다른 카드의 판정 인용 거부 · REV2-005 — 그중 접두 `claude:` · `gpt:` 가 붙은 것은 뗀 id 도 받는다 · 뗀 id 가 다른 카드의 id · covers
                 와 겹치거나 두 카드가 다투면 받지 않는다 · F-796 · F-1448). unavailable 은 note 에 `GPT-DECIDE skip …` · `GPT-OFF: …` 원문 줄(줄 머리)이나 기록과 맞는 실패 줄이 있어야 한다 — 교차 판정 실패는
                 `gpt-crossmodel.wrapper.log`, 독립 패스 실패는 병합본 gptUnavailable + gpt-independent/ 산출과 대조한다(F-1244).
                 Tier 0 · none 경로는 묻지 않는다 · tier.txt 가 없거나 못 읽으면 판정 불가(exit 2 — 의무를 건너뛰고 통과하지 않는다) ·
                 gptPass 선언이 없고 gpt-independent/ 가 있으면 independent 로 본다(병합본 요구와 같은 규칙)
목표 구조        review-perspective.md 에 `## 목표 구조` 절이 있으면(review_brief.parse_target — 낡을 수 있는 brief-check.json 의 targetDeclared 가 아니다)
                 structure · quality 이슈마다 targetFit(follows | deviates |
                 n/a) — follows · deviates 는 conventionBasis{basis: target | recent, target: "N:M", recent: "N:M", legacy: "N:M"}(목표 · 최근 추가 ·
                 레거시 표본을 따로 센 수 — 레거시 다수는 기준이 아니다 · G3)도. n/a(관례 · 선례에 기대지 않는 지적 — 죽은 코드 · 결함 위험)는
                 conventionBasis 없이 통과. 최근 창을 못 재면(review_brief recent 판정 불가) basis target 일 때만 recent "unavailable" + note 에
                 그 도구 줄 원문. follows = 위반(목표를 따른 새 코드는 지적하지 않는다 — E3 · G4) · deviates 는 severity suggestion 만.
                 선언이 없으면 새 칸을 묻지 않는다(지금과 같다) · measure N:M(F-053)은 선언과 무관하게 그대로
렌즈 전제        병합본(candidates 중 `groups` 키가 있는 JSON — review_brief.limits_preserved 와 같은 해석)에 unverifiedPremises 가 있으면
                 review.json premiseChecks[{lens, claim, how: measured | swarm | unmeasured, note}] 가 그 (lens, claim) 전부를 덮는다 · note 빈 값 위반 ·
                 unmeasured 행은 disposition(question = card 에 질문 카드 id · local = why 에 로컬에만 두는 사유)도(F-1123)
                 (F-763 — 이슈별 premiseCheck(F-644)와 다른 칸 · 서로 대신하지 않는다)
swarm 커버리지   Tier ≥ 2 면 include 이슈마다 review.json curate.swarmFiles(이번 실행 swarm 반환 — WORK_DIR 상대 경로 목록)의 파일 table[] 행 중
                 sha 가 review target.sha 인 행의 findings[].title 머리 `<이슈 id>: upheld` 가 있어야 한다. 목록 밖 파일(옛 실행) · sha 가 없거나 다른
                 행은 세지 않는다(mtime 은 보지 않는다). 같은 id 에 upheld 와 refuted · blocked 가 함께면 상충 위반 · refuted · blocked 뿐이면
                 include 금지(질문 · E1 · E8 로 — F-764 · REV2-006)
대안 판정        Tier ≥ 2 · Tier 1 독립 패스면 게시 대안(suggestion · comment 코드 펜스 본문 · alternatives[].description)이 있는 include 이슈마다
                 suggestionVerdict{verdict: ok | trap | unverifiable, by: swarm | gpt | lead, note, suggestionSha} — trap 은 위반(대안을 고치거나 뺀다).
                 suggestionSha = 위 순서(suggestion → 펜스 차례 → alternatives 차례)로 조각마다 앞뒤 공백을 지우고 빈 조각은 빼고 `\n---\n` 로 이은
                 UTF-8 sha256 앞 12자 — 지금 값과 다르면 낡은 판정 위반(F-767 — 식별자는 실재해도 대안의 동작이 틀렸다). GPT 가 찾은 카드(병합본 귀속)의
                 게시 대안 조각이 GPT 원문(병합본 source gpt 후보의 suggestion)에 없으면(Lead 가 더하거나 바꿈) by: lead 는 위반 — by: gpt · swarm 이거나
                 crossModel 이 위 결과 파일 판정과 결속돼야 한다(F-899 · challenge · reverse · abstain 이면 disposition 도 · 원문 칸이 없는 옛 병합본은 WARN). Tier 0 · Tier 1
                 none 경로는 묻지 않는다
                 아래 둘은 Lead 가 스스로 적는 기록이라 깊이 · GPT 와 무관하게 묻는다 — by: lead(칸이 없어도 Lead 로 본다)이고 대안에 코드 판정을 주는 언어 팩의 코드가 있으면
                 typecheck{cmd, rc: 0}(타입 검사 명령과 종료 코드 · 못 돌리면 verdict unverifiable · F-1124) · 주석 · 문서 문구를 바꾸는 대안이면
                 docRule{rule, reason, stillValid: "path:line"} — 바꾸기 전 문장의 규칙과 이유를 나누고, 규칙이 아직 유효함을 보이는 head 코드 줄(F-1304) ·
                 그 문장에 규칙이 없으면 docRule{na: 사유}(WARN 으로 드러난다). 지운 주석을 되살리는 대안은 stillValid 에 외부 문서 URL 도 받고 na 는 받지 않는다(F-1253)
스레드 시점      PR 대상이고 merged-prethread.json 에 pinnedAt 이 있으면 existing-threads.json fetchedAt 이 그 뒤여야 한다 — Curate 를 시작하며
                 `gather.sh --threads-only` 로 다시 받은 기록이다(F-1243) · 받으려다 실패한 기록(curate/threads-refetch-failed.json)이 그 뒤에 있으면 막지 않고 WARN 이다. 그 파일의 headRefOid 가 target.sha 와 다르면 위반(F-1257).
                 pinnedAt 이 없는 옛 병합본은 묻지 않는다
처분 없는 파일   diff.patch 에서 UNDISPOSED_MIN 줄 이상 더한 파일이 후보 · 카드 · 제외 사유 어디에도 없고 review.json fileDispositions[{path,
                 status: seen | generated | skipped, note}]에도 없으면 WARN 과 리포트 절 '판정 안 한 파일'(F-1258)
브리프 결속      review_brief.brief_status(폴더, Tier) 가 ok 가 아니면 위반 — 목표 절이 있거나 Tier ≥ 2 면 brief-check.json(verdict ok · 지금 관점 ·
                 의도 글 해시) 필수 · Tier ≥ 2 면 intent_echo_ok(Workflow 가 받은 intentContext == intent-context.md 바이트)도(C-4 · REV2-002).
                 tier.txt 가 없거나 못 읽으면 위 Tier 의무 전체가 판정 불가(exit 2 · 하위 폴더 사본(vN · post-N)에서 다시 돌리면 작업 폴더의 tier.txt 를 함께 복사한다)
                 '브리프 결속 미검증'(입력이 하나도 없는 폴더는 WARN 없이 지금과 같다)
판정 한계 보존   review.json 에 axisCoverage · unverifiedPremises 키가 있으면 병합본 행 전부(review_brief.limits_preserved — 빈 배열 · 일부 누락 위반 · C-7)

사용: check_comment_worthy.py REVIEW_JSON   (렌더러 render_review.py 가 `check_review()` 를 import 한다)
exit: 0 PASS · 1 VIOLATION · 2 UNRUN(파일 · target · 후보 원본 부재 — ⛔ 통과 아님)
Python 3.9 stdlib 전용.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import pathlib
import re
import subprocess
import sys
import tempfile
from unittest import mock

OK, VIOLATION, UNRUN = 0, 1, 2
# ⛔ N6 루트 앵커 — lint_contracts ANCHOR_LINES 허용 형태와 정확히 일치
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, SCRIPT_DIR)
from check_synthesized import normalize  # noqa: E402 — 두 생산자 모양을 같은 규칙으로 읽는다(F-530)
from check_evidence_slots import tier_file  # noqa: E402 — tier.txt 실측 형식을 한 파서로 읽는다(F-764)
import lang_packs  # noqa: E402 — 대안이 그 언어의 코드인지는 팩의 is_code 가 판정한다
from fz_readers import first_n  # noqa: E402 — 목록을 줄여 적을 때 뺀 수를 함께 적는다
import review_merge  # noqa: E402 — 실행 근거 꼴(PROBE_RE) · 범위 칸(probe_gap)을 관찰 병합과 함께 쓴다(F-1090)
import review_brief  # noqa: E402 — 브리프 결속 · 판정 한계 보존을 세 소비자(정문 슬롯 · 이 검사기 · render)가 같은 함수로 잰다(C-4 · C-7)
import render_review  # noqa: E402 — 스레드 id 접기(tid) · 축 이름(AXES)은 렌더러 한 곳에서 읽는다(F-1000 · F-1004)
try:                                                       # 공용 토크나이저(F-458) — JS 템플릿 보간식 경계를 정한다
    import shell_tokens  # noqa: E402
except Exception:                                          # noqa: BLE001 — 권한 · 구문 오류도 같다
    shell_tokens = None

KINDS = ("bug", "structure", "quality", "intent-question")
ORIGINS = ("regression", "pre-existing", "improvement")    # workflows/peer-review.js finding 스키마 origin enum 과 같다
CODES = tuple(f"E{n}" for n in range(1, 9))
REPRO = ("reproduced", "code-determined")
EVIDENCE_RE = re.compile(r"(?s)^(?P<path>.+):(?P<a>\d+)(?:-(?P<b>\d+))?@(?P<sha>[0-9a-f]{7,40})$")   # 경로는 공백 · @ · : 를 가질 수 있다 — 끝의 :줄@sha 만 떼어 낸다
CLOSING_RE = re.compile(r"(?:(?:부탁드립니다|여쭙습니다)[.!]?|\?)\s*$")
PREMISE_ISLAND = "premise-island"   # review_merge.py LIMIT_KINDS 의 한정 — 확인하지 않은 전제에 기댄 후보(F-644)
# premiseCheck 를 요구하는 한정(review_merge.py LIMIT_KINDS 중 final-state-ok 를 뺀 둘) — 값은 위반 문구의 뜻풀이(F-644)
PREMISE_KINDS = {PREMISE_ISLAND: "확인하지 않은 전제", "weak-evidence": "근거 약함"}
# 산문 속 줄 인용 `path:line[-line][@sha]` — 경로는 확장자가 있는 파일 꼴이라 '4:1' · '10:30' 같은 비율 · 시각은 잡지 않는다(F-645).
# 경로 글자에 `+` 를 넣는다(ObjC 카테고리 `UIView+Layout.swift` — 빼면 `Layout.swift` 만 잡혀 대조가 빗나간다). 공백 · 괄호가 든 경로는 잡지 않는다
CITE_RE = re.compile(r"(?<![\w./+-])(?P<path>[\w./+-]*\w\.[A-Za-z]\w*):(?P<a>\d+)(?:-(?P<b>\d+))?(?:@(?P<sha>[0-9a-f]{7,40}))?")
# 인용이 가리킬 내용이 없는 줄 — 빈 줄 · 주석 표지(`///` · `//` · `#`)만 있는 줄(빈 doc 줄 · F-645 :397). 표지 뒤에 글이 있는 주석
# (`/// 문장` — F-645 에서 바르게 고친 인용 :398)과 `#if` · `#selector` 같은 지시어는 내용이 있는 줄이다
EMPTY_CITE_LINE = re.compile(r"(?://+|#+)?")
NEAR = 3
# E1 사유가 도달 · 생산 · 노출 · 호출 없음을 말하는 꼴(F-1165). '호출 순서를 정할 수 없다' 처럼 '…할 수 없다' 는 판정 불가의 말이라 뺀다 — '호출할 수 없다' ·
#   '부르는 곳을 찾을 수 없다' 는 도달을 말하므로 남긴다
REACH_RE = re.compile(r"(?:도달|생산(?:자|처)?|노출|소비(?:자|처)|호출(?:처|자|부)?|(?:쓰는|읽는|부르는|만드는) (?:곳|화면|뷰))"
                      r"(?:(?!판정|실측|재지|측정|(?<![가-힣])(?!(?:할|될|찾을|부를|닿을|쓸)\s*수\s*없)[가-힣]+\s*수\s*없)[^.;·\n]){0,16}?(?:(?<![\d.])0(?![\d.])|없|미확인|미확정|못 찾|찾지 못|확인되지 않)")
ABSENT_RE = re.compile(r"(?:경로|호출(?:처|부)?)[가은는이]?\s*(?:0(?![\d.])|없(?:다|음|고|습니다|어(?!도)))")
CONSUMER_NA_RE = re.compile(r"(?:소비|호출|경로|쓰는|부르)[^.\n]{0,40}(?:해당 없|해당하지 않|같은 문제(?:가|는|도)? 없|영향(?:이|은)? 없)")
BASE_COPY_RE = re.compile(r"(?<![\w./-])base/")
TREE_COUNT_RE = re.compile(r"\bgit\b[^`\n]*\b(?:grep|show|ls-tree)\b")
# 화면 이름 → 호출처 경로에 나오는 낱말(소문자). 앱마다 다른 이름은 넣지 않는다 — 표에 없는 화면은 묻지 않는다. 동작 이름으로도 쓰는 낱말은 '화면' 까지 본다
SCREENS = {"홈": ("home",), "검색": ("search",), "상세": ("detail",), "설정 화면": ("setting",), "로그인 화면": ("login", "signin"),
           "결제 화면": ("purchase", "payment", "checkout"), "플레이어 화면": ("player",), "다운로드 화면": ("download",), "프로필 화면": ("profile",)}
NUMBER_RE = re.compile(r"(?<![\w.:/@#-])(\d{2,}(?:\.\d+)?|\d\.\d+)(?:pt|px|dp|ms|s|x)?(?![A-Za-z0-9_:/-]|\.\d)")   # 단위가 붙은 값(48pt)도 값이다 — 숫자만 잡는다
NOT_VALUE_RE = re.compile(r"```.*?```|`[^`\n]*`|[\w./+-]+\.[A-Za-z]\w*:\d+(?:-\d+)?(?:@\w+)?|\b(?:iOS|iPadOS|macOS|watchOS|tvOS|visionOS|Xcode|Swift|Android|API)\s*\d[\d.]*(?:\s*[·~,/–-]\s*\d[\d.]*)*", re.S)
VALUE_KINDS = ("measured", "fixture", "diff")
JUDGE_HOW = ("legacy", "head-code", "sibling", "reach")
DOC_EDIT_RE = re.compile(r"(?:주석(?!\s*처리)|문서(?!대로|에 따라|에 맞)|docstring)[^.\n]{0,30}(?:고[치쳐친칩]|바[꾸꿔꾼꿉꿈]|수정|정정|갱신|지[우워운웁]|[빼뺀뺍]|줄[이여인입])")
DOC_RESTORE_RE = re.compile(r"(?:주석|문서|docstring)[^.\n]{0,30}(?:복원|되살|되돌)")
COMMENT_LINE_RE = re.compile(r"\s*(?://|/\*|\*|#(?!if|else|end|selector|available))")
PIN_AT_RE = re.compile(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ")
UNDISPOSED_MIN = 40        # 이만큼 더한 파일이면 '봤음' 한 줄이라도 있어야 한다 — 옛 리뷰 한 건이 더한 78줄짜리 화면을 아무도 보지 않고 넘겼다(F-1258)
FILE_STATUS = ("seen", "generated", "skipped")
GENERATED_RE = re.compile(r"\.(?:pbxproj|xcstrings|strings|stringsdict|lock|resolved|snap|svg|png|jpe?g|gif|pdf|ttf|otf|json|xib|storyboard)$|(?:^|/)(?:Generated|generated|__Snapshots__)/")
SHA_RE = re.compile(r"[0-9a-f]{7,40}\Z")
MAJOR_UP = ("critical", "major")
CHAIN_GRADES = ("code", "comment", "inference")
BASIS_KINDS = ("output-change", "path-only", "zero-cases")
NM_RE = re.compile(r"\d+\s*:\s*\d+")
UNCOUNTED_RE = re.compile(r"하나씩\s*(?:분류|세)(?:하)?지(?:는|도)?\s*않|세지(?:는|도)?\s*않|나머지")   # 세지 않은 값을 센 것처럼 적은 표지(F-1003)
METHOD_RE = re.compile(r"`[^`\n]+`|[\w.-]+/[\w./-]+|\b\w+\.[A-Za-z]{1,5}\b|\b(?:grep|rg|find|git|wc)\b|전수")   # 센 방법 — 명령 · 파일 · 집합(F-1003)
IDENT_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
# 제안 코드 식별자 대조에서 빼는 말 — 언어 키워드 · 흔한 표준 타입(트리에 없어도 실재한다). 그 밖 SDK 심볼은 symbol_notes 로 선언한다
CODE_WORDS = frozenset(
    "let var guard else return self Self func nil true false if for in case switch default weak unowned lazy private fileprivate "
    "internal public open static final class struct enum protocol extension import init deinit some any where throws rethrows try "
    "catch do defer while repeat break continue inout override mutating typealias associatedtype get set willSet didSet super is as "
    "await async actor Task MainActor escaping autoclosure discardableResult objc String Int Bool Double Float Array Dictionary Set "
    "Optional Void Any AnyObject Error Result print "
    # 다른 지원 언어(Kotlin · Java · JS/TS · Python · ObjC)의 키워드 · 리터럴 — 트리에 없어도 문법이다
    "new throw function const def val fun null undefined this from export interface implements extends package void "
    "int long char boolean None True False pass lambda yield raise except finally with not and elif then of typeof "
    "instanceof delete object when sealed companion suspend "
    # Java · Kotlin · TS · Python 수식어 · 선언어 · 기본 타입(F-063 리뷰 — 제안 코드의 문법 낱말을 없는 심볼로 요구했다)
    "protected abstract synchronized volatile transient native strictfp assert byte short float double goto "
    "data inline reified lateinit vararg tailrec operator infix crossinline noinline annotation Unit Nothing "
    "readonly declare namespace module type keyof infer unknown never global nonlocal del cls string number bigint symbol constructor".split())
# 제안 코드의 문자열 · 주석은 식별자가 아니다 — 한 번에 훑어 먼저 시작한 쪽을 지운다(문자열 속 `//` 를 주석으로 보지 않는다).
# 문자열: 큰 · 작은따옴표와 JS 템플릿(백틱). 주석: `//` · `/* */` · 뒤에 공백이 오는 `#`(Python · 셸) — `#if` · `#selector` 는 Swift 지시어라 남긴다
_LEX_S = r'(?P<s>"(?:\\.|[^"\\\n])*"|\'(?:\\.|[^\'\\\n])*\'|`(?:\\.|[^`\\])*`)'
CODE_LEXEME = re.compile(_LEX_S + r'|(?P<c>//[^\n\r\u2028\u2029]*|/\*.*?\*/|(?<![\w#])#(?=[ \t]|$)[^\n]*)', re.S | re.M)   # JS 줄 주석은 CR · U+2028 · U+2029 에서도 끝난다
# 펜스 언어가 `#` 주석 언어면 `#` 은 붙어 있어도 주석이다(`#Connection refused`)
CODE_LEXEME_HASH = re.compile(_LEX_S + r'|(?P<c>//[^\n\r\u2028\u2029]*|/\*.*?\*/|#[^\n]*)', re.S | re.M)
HASH_LANGS = {"python", "py", "sh", "bash", "zsh", "shell", "console", "ruby", "rb", "yaml", "yml", "toml", "perl", "r"}


UNLEXED = "__fz_unlexed_template__"   # 못 읽은 템플릿 자리 — 트리에 없는 이름이라 미지 심볼로 걸린다(fail-open 아님)
REGEX_PREFIX_WORDS = frozenset(("typeof", "instanceof", "in", "of", "new", "delete", "void", "return", "throw", "case", "do", "else", "yield", "await"))
# 정규식 리터럴(`/…/`)을 따지는 펜스 언어 — 언어 표시 없는 펜스 · 인라인 코드 · 산문 꼴 펜스의 `/`(경로 · `A/B`)까지 정규식 위험으로 보면
# 코드 펜스의 4분의 1이 못 읽음이 됐다(실사용 대조 — scripts/judge_corpus_diff.py fence). 그 밖 언어의 `//` 든 정규식 뒤 심볼은 주석으로 읽혀
# 빠질 수 있다 — 과잉 거부 쪽 대가가 커서 받아들인 한계다
REGEX_LANGS = frozenset(("js", "javascript", "ts", "typescript", "jsx", "tsx", "mjs", "cjs"))
REGEX_PAREN_WORDS = frozenset(("if", "while", "for", "with"))   # 이 낱말의 조건 괄호 뒤 `/` 는 정규식 리터럴이다(`if (x) /re/`)


def _division(prev: str) -> bool:
    """`prev` 바로 뒤의 `/` 가 나눗셈인가 — 피연산자(식별자 · 숫자 · `]` · 문자열 끝 · 짝이 조건 괄호가 아닌 `)`) 뒤다."""
    if prev[-1:] in ("]", '"', "'", "`"):
        return True
    word = re.search(r"[A-Za-z0-9_$]+$", prev)
    if word is not None:
        return word.group(0) not in REGEX_PREFIX_WORDS
    if prev[-1:] != ")":
        return False
    depth = 0
    for i in range(len(prev) - 1, -1, -1):
        depth += {")": 1, "(": -1}.get(prev[i], 0)
        if depth == 0:
            kw = re.search(r"(?:\bfor\s+await|([A-Za-z_$][A-Za-z0-9_$]*))\s*$", prev[:i])   # `for await (…)` 도 조건 괄호다
            return not (kw and (kw.group(1) is None or kw.group(1) in REGEX_PAREN_WORDS))
    return False                                          # 짝 `(` 를 못 찾았다 — 정규식일 수 있다(보수)


def _regex_start(prev: str) -> bool:
    """`prev` 바로 뒤의 `/` 가 확실히 정규식 리터럴의 시작인가 — 본문을 지워도 되는 자리만 본다. `_division` 의 False 는 '정규식일 수
    있다' 는 보수 답이라(`}` · `++` 뒤도 False) 지우는 근거가 못 된다 — 지우면 나눗셈 사이 식별자가 사라진다(fail-open)."""
    p = prev.rstrip()
    word = re.search(r"[A-Za-z0-9_$]+$", p)
    if word is not None and p[:word.start()].rstrip().endswith("."):
        return False                                      # `obj.return / x /` — 속성 이름은 키워드가 아니다(피연산자 뒤 나눗셈)
    return not p or p[-1] in "=(,:[!?;&|{" or (word is not None and word.group(0) in REGEX_PREFIX_WORDS)


def _regex_risk(before: str, gap: str, tail: bool = False, spans=None) -> bool:
    r"""바깥 JS 코드의 홀로 선 `/` 가 렉심 경계를 넘는 정규식 리터럴일 수 있는가 — 그 안의 `//` · `/*` · 따옴표를 주석 · 문자열로 읽으면
    뒤 템플릿의 보간식이 통째로 사라진다(`/[//]/` · r3 4차 ISSUE-005). 나눗셈 자리(`_division`)는 보지 않는다. 정규식으로 읽어도 몸이
    `gap` 안 같은 줄에서 닫히면 그 몸에는 주석 · 문자열 시작이 없다(있었다면 `gap` 이 거기서 끊겼다) — 줄이 먼저 끝나면 정규식이 아니다.
    몸이 `gap` 끝(다음 렉심)까지 이어질 때만 위험이다 — 코드 끝(`tail`)이면 가릴 것이 없다. 닫힌 몸의 닫는 `/` 는 다시 여는 `/` 로
    보지 않는다(`/\d+/` 의 닫는 `/` 앞 `+` 가 정규식 시작 자리로 읽히던 과잉 거부 · r3 8.5 2차)."""
    k = gap.find("/")
    while k >= 0:
        if _division((before + gap[:k]).rstrip()):
            k = gap.find("/", k + 1)
            continue
        j, cls = k + 1, False
        while j < len(gap) and gap[j] not in "\n\r  ":
            c = gap[j]
            if c == "\\":
                j += 2
                continue
            if cls:
                cls = c != "]"
            elif c == "[":
                cls = True
            elif c == "/":
                break
            j += 1
        if j >= len(gap) and not tail:
            return True
        if spans is not None and j < len(gap) and gap[j] == "/" and _regex_start(before + gap[:k]):
            e = re.match(r"[a-z]*", gap[j + 1:]).end()
            spans.append((k, j + 1 + e))                  # 닫힌 정규식 리터럴(플래그 포함) — 본문은 패턴 글자다(식별자가 아니다)
        k = gap.find("/", j + 1)
    return False


def _strip_lexemes(code: str, hash_comments: bool, regex: bool = False) -> str:
    """문자열 · 주석을 지운다 — JS 템플릿은 정적 글자만 지우고 실행되는 `${…}` 는 남긴다(보간식의 미지 함수도 대조한다).

    템플릿의 끝과 보간식 경계는 공용 토크나이저가 정한다(F-458) — 중첩 중괄호(`${wrap({}) + missingHelper()}`) · 보간식 안
    문자열 · 템플릿을 따라간다. 보간식은 같은 규칙으로 다시 벗긴다 — 그 안의 문자열(`${"Connection refused"}`)은 심볼이 아니다.
    ⛔ 못 읽으면(닫히지 않은 보간식 · 토크나이저 없음) `UNLEXED` 를 남긴다 — 정규식 추출로 돌아가 미지 함수를 흘리지 않는다."""
    rx, out, i = CODE_LEXEME_HASH if hash_comments else CODE_LEXEME, [], 0

    def gap(text, tail=False):                           # 정규식 리터럴은 JS 계열 펜스만 따진다(REGEX_LANGS)
        spans = []
        risky = regex and not hash_comments and _regex_risk("".join(out), text, tail, spans)
        for a, b in reversed(spans):
            text = text[:a] + '""' + text[b:]
        out.append(text + (" " + UNLEXED + " " if risky else ""))
    while True:
        m = rx.search(code, i)
        if not m:
            gap(code[i:], tail=True)
            return "".join(out)
        gap(code[i:m.start()])
        s = m.group("s")
        if not s:
            out.append(" ")
            i = m.end()
        elif not s.startswith("`"):
            out.append('""')
            i = m.end()
        else:
            r = shell_tokens.js_template(code, m.start()) if shell_tokens is not None else None
            if r is None or shell_tokens.is_unknown(r):
                out.append('"" ' + UNLEXED + " ")
                i = m.end()
            else:
                out.append('""' + "".join(" " + _strip_lexemes(e, hash_comments, regex) for e in r[1]))
                i = r[0]


REPO_ROOT_FILE = "repo-root.txt"   # gather.sh 가 적은 저장소 루트 — head/ · base/ 는 바뀐 파일만이라 그 밖 식별자는 대상 sha 전체에서 찾는다
BASE_SHA_FILE = "base-sha.txt"   # gather.sh 가 base/ 를 실제로 떠 온 커밋 — review.json 폴더(target.json 과 같은 자리)


def _same_sha(a: str, b: str) -> bool:
    return bool(a) and bool(b) and (a.startswith(b) or b.startswith(a))


def _txt(v) -> str:
    return v.strip() if isinstance(v, str) else ""


def prose_lines(comment: str) -> list:
    out, fence = [], False
    for ln in comment.splitlines():
        if ln.strip().startswith("```"):
            fence = not fence
            continue
        if not fence and ln.strip():
            out.append(ln.strip())
    return out


def load_candidates(review: dict, base: pathlib.Path):
    """([(출처, 원본 항목)], UNRUN 사유 | None) — 처분할 후보 전부. normalize 가 옮기지 않는 칸(limits · source)도 읽게 원본 항목 그대로 준다."""
    srcs = review.get("candidates")
    if not isinstance(srcs, list) or not srcs or not all(isinstance(s, str) and s for s in srcs):
        return None, "candidates(후보 원본 파일 목록 — merged.json · synthesized-issues.json)가 없다"
    out = []
    for rel in srcs:
        p = base / rel
        if not p.is_file():
            return None, f"후보 원본 {rel} 이 없다 — 어떤 후보가 처분됐는지 판정할 수 없다"
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
        except (OSError, ValueError) as e:
            return None, f"후보 원본 {rel} 을 읽지 못했다 — {type(e).__name__}"
        shape, items, problems = normalize(data)
        if shape is None:
            return None, f"후보 원본 {rel} 의 모양을 모른다(issues[] · candidates[] 없음)"
        if problems:   # 깨진 후보를 버리고 남은 것만 세면 커버리지가 그 후보를 놓친다
            return None, f"후보 원본 {rel} 에 판정할 수 없는 항목 — {problems[0]}"
        # problems 가 없으면 원본 항목은 전부 id 가 있는 객체다 — normalize 와 같은 목록을 읽는다
        out += [(rel, it) for it in (data if isinstance(data, list) else data["issues"] if shape == "lead" else data["candidates"])]
    if gpt_pass(review, base) == "independent" and not any(pathlib.PurePath(r).name == "merged.json" for r in srcs):
        return None, "GPT 독립 첫 패스가 돌았는데(gptPass · gpt-independent/) merged.json 이 후보 원본에 없다 — GPT 전용 후보의 처분을 볼 수 없다"
    return out, None


def threads_file(base: pathlib.Path) -> pathlib.Path:
    """gather 가 쓴 스레드 파일 — `curate/existing-threads.json`(F-999), 없으면 옛 자리(작업 폴더 바로 아래 — 옛 판 gather 의 작업 폴더)."""
    p = base / "curate" / "existing-threads.json"
    return p if p.is_file() else base / "existing-threads.json"


def threads_of(base: pathlib.Path):
    """(스레드 목록 | None, 대조 줄)."""
    p = threads_file(base)
    if not p.is_file():
        return None, "기존 스레드 대조 불가 — existing-threads.json 없음"
    try:
        d = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        return None, f"기존 스레드 대조 불가 — existing-threads.json 읽기 실패({type(e).__name__})"
    st = d.get("status")
    if st != "ok":
        return None, f"기존 스레드 대조 불가 — status {st}" + (f" · {d.get('reason')}" if d.get("reason") else "")
    cs = [c for c in d.get("comments") or [] if isinstance(c, dict)]
    return cs, f"기존 스레드 {len(cs)}개와 대조"


def note_ids(base: pathlib.Path) -> set:
    """리뷰 본문 · 대화 댓글의 id — diff 밖 지적은 스레드 없이 여기에만 있다(F-1442). id 를 담지 않은 옛 스레드 파일이면 빈 집합."""
    d = review_brief.load_json(str(threads_file(base)))
    rows = [x for k in ("reviews", "conversation") for x in (d.get(k) or [])] if isinstance(d, dict) else []
    return {render_review.tid(x["id"]) for x in rows if isinstance(x, dict) and x.get("id") is not None}


def bots_line(base: pathlib.Path) -> str:
    """gather 가 봇 요약 표지에서 읽은 진행 중 봇(botRunning) — 있으면 리포트 줄 · 없으면 빈 문자열(F-910). 게시 body 에는 렌더가 싣지 않는다."""
    try:
        d = json.loads(threads_file(base).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return ""
    bots = [f"{b.get('author')} {b.get('state')}" for b in (d.get("botRunning") or []) if isinstance(b, dict)] if isinstance(d, dict) else []
    return f"⚠️ 봇 리뷰 진행 중 — 스레드 대조 불완전({' · '.join(bots)} · `gather.sh --threads-only` 로 다시 받는다)" if bots else ""


def _norm(s: str) -> str:
    return " ".join(s.split())


def base_quote_misses(base: pathlib.Path, ms: list, quote: str) -> list:
    """base/<path> 가 있으면 base_evidence 줄 ±2 안에 인용이 있어야 한다. 파일이 없으면 대조하지 않는다(gather 는 바뀐 파일만 뜬다)."""
    out = []
    for m in ms:
        f = base / "base" / m["path"]
        if not f.is_file():
            continue
        lines = f.read_text(encoding="utf-8", errors="replace").splitlines()
        a = int(m["a"])
        b = int(m["b"] or m["a"])
        window = _norm(" ".join(lines[max(0, a - 3):b + 2]))
        if _norm(quote) not in window:
            out.append(f"base_quote 가 base/{m['path']}:{a}-{b}(±2) 원문에 없다 — 열어 본 줄을 그대로 인용한다(F-037)")
    return out


def sha_tree(base: pathlib.Path, sha: str):
    """head/ 밖 파일을 읽을 대상 sha 전체 트리 — repo-root.txt 의 저장소 · 없거나 못 열면 폴더의 swarm-tree-<sha>(F-785 고정 트리) · 둘 다 못 열면 None(F-900)."""
    try:
        tries = [{"repo": (base / REPO_ROOT_FILE).read_text(encoding="utf-8").strip(), "sha": sha}]
    except OSError:
        tries = []
    tries += [{"tree": str(p)} for p in sorted(base.glob("swarm-tree-*")) if _same_sha(p.name[len("swarm-tree-"):], sha)]
    for kw in tries:
        try:
            return review_brief.open_tree(**kw)
        except review_brief.Unrun:
            continue
    return None


def cite_problems(base: pathlib.Path, sha: str, x: dict, fields, tree_of=None) -> tuple:
    """(위반, 대조 못 한 인용) — x 의 산문 칸(fields)에 적은 `path:line[-line]` 을 head/<path> 원문과 대조한다(F-645).
    범위는 셋뿐이다: 그 줄이 있는가 · 구간이 전부 빈 줄 · 주석 표지만 있는 줄은 아닌가 · citeExpect{인용: 토큰} 을 적었으면 그 토큰이
    그 줄(구간)에 있는가. head/ 는 바뀐 파일뿐이라 없는 파일은 tree_of()(대상 sha 전체 트리 · sha_tree)에서 읽어 같은 대조를 한다(F-900).
    다른 커밋 @sha 를 붙인 인용(base 근거 등)과 트리에도 없는 파일은 대조하지 않는다 — 부른 쪽이 미검증으로 드러낸다."""
    raw = x.get("citeExpect")
    exp = raw if isinstance(raw, dict) else {}
    bad = [] if raw is None or isinstance(raw, dict) else ['citeExpect 는 {"path:line": "그 줄에 있어야 할 토큰"} 객체다']
    seen, cited, unv = set(), set(), []
    for f in fields:
        for m in CITE_RE.finditer(_txt(x.get(f))):
            cite = f"{m['path']}:{m['a']}" + (f"-{m['b']}" if m["b"] else "")
            key = (cite, (m["sha"] or "").lower())      # 다른 커밋 인용과 head 인용은 다른 인용이다(base 인용이 head 대조를 가리면 안 된다)
            if key in seen:
                continue
            seen.add(key)
            cited.add(cite)
            if m["sha"] and not _same_sha(m["sha"].lower(), sha):
                continue
            rel = pathlib.PurePosixPath(m["path"])
            p = base / "head" / rel
            if rel.is_absolute() or ".." in rel.parts:   # head/ · 트리 밖을 읽지 않는다
                unv.append(cite)
                continue
            src, text = f"head/{m['path']}", p.read_text(encoding="utf-8", errors="replace") if p.is_file() else None
            if text is None and tree_of is not None and (t := tree_of()) is not None:   # 바뀌지 않은 이웃 파일 — 대상 sha 트리(F-900)
                try:
                    src, text = f"{t.sha[:12] if t.sha else sha[:12]}:{m['path']}", t.read_text(str(rel))
                except review_brief.Unrun:
                    text = None
            if text is None:
                unv.append(cite)
                continue
            lines = text.splitlines()
            a, b = int(m["a"]), int(m["b"] or m["a"])
            if not 1 <= a <= b <= len(lines):
                bad.append(f"산문 인용 `{cite}` — {src} 는 {len(lines)}줄이라 그 줄이 없다(번호는 번호가 붙은 출력에서 옮긴다 · F-645)")
                continue
            if all(EMPTY_CITE_LINE.fullmatch(ln.strip()) for ln in lines[a - 1:b]):
                bad.append(f"산문 인용 `{cite}` — 구간이 전부 빈 줄 · 주석 표지만 있는 줄이다(지금 그 줄: {lines[a - 1].strip()[:60]!r}) — "
                           "문장을 받치는 줄을 번호가 붙은 출력에서 옮긴다(F-645)")
                continue
            if cite in exp:
                tok = exp[cite]
                if not isinstance(tok, str) or not tok.strip():
                    bad.append(f"citeExpect `{cite}` 값은 그 줄에 있어야 할 토큰(비지 않은 문자열)이다")
                elif not any(tok.strip() in ln for ln in lines[a - 1:b]):
                    bad.append(f"산문 인용 `{cite}` 에 citeExpect {tok.strip()[:40]!r} 가 없다 — 지금 그 줄: {lines[a - 1].strip()[:60]!r}(F-645)")
    bad += [f"citeExpect 키 `{k}` 가 산문 인용에 없다 — 인용과 같은 `path:line` 으로 적는다" for k in exp if k not in cited]
    return bad, unv


def code_idents(text: str) -> set:
    """백틱 · 코드 펜스 안의 식별자(3글자 이상 · 키워드 · 흔한 표준 타입 제외)."""
    fences = [(m.group(1).lower(), m.group(2)) for m in re.finditer(r"```(\w*)(.*?)```", text, re.S)]
    ticks = [("", s) for s in re.findall(r"`([^`\n]+)`", re.sub(r"```.*?```", " ", text, flags=re.S))]
    ids = {x for lang, s in fences + ticks for x in IDENT_RE.findall(_strip_lexemes(s, lang in HASH_LANGS, lang in REGEX_LANGS))}
    return {x for x in ids if len(x) > 2 and x not in CODE_WORDS}


def tree_idents(base: pathlib.Path):
    """head/ · base/ · diff.patch 의 식별자 집합. head/ 가 없으면 None — 대조하지 않는다."""
    if not (base / "head").is_dir():
        return None
    out = set()
    for root in ("head", "base"):
        for f in sorted((base / root).rglob("*")) if (base / root).is_dir() else []:
            if f.is_file():
                out |= set(IDENT_RE.findall(f.read_text(encoding="utf-8", errors="replace")))
    if (base / "diff.patch").is_file():
        out |= set(IDENT_RE.findall((base / "diff.patch").read_text(encoding="utf-8", errors="replace")))
    return out


def repo_has(base: pathlib.Path, sha: str, names) -> set | None:
    """스냅샷에 없는 식별자를 대상 sha 의 전체 트리에서 찾는다 — 찾은 이름 집합. 저장소 · sha 를 못 쓰면 None(미검증)."""
    try:
        root = (base / REPO_ROOT_FILE).read_text(encoding="utf-8").strip()
    except OSError:
        return None
    found = set()
    for n in names:
        p = subprocess.run(["git", "-C", root, "grep", "-q", "-w", "-F", "-e", n, sha, "--"], capture_output=True)
        if p.returncode == 0:
            found.add(n)
        elif p.returncode != 1:            # 1 = 없음 · 그 밖(128 등) = 저장소 · sha 를 못 씀
            return None
    return found


RUNTIME_HOW = ("probe", "gpt", "none")


def risk_slots(review: dict, base: pathlib.Path, info: dict) -> list:
    """gather risk.json 의 표지(plugin_refs · runtime_axes)마다 review.json 에 처리 기록이 있는가(F-520 · F-258)."""
    try:
        risk = json.loads((base / "risk.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        info.setdefault("risk_slots", "risk.json 없음 · 판독 불가 — 표지 슬롯을 대조하지 않았다")
        return []
    out = []
    refs = risk.get("plugin_refs") if isinstance(risk.get("plugin_refs"), dict) else {}
    read = {str(x.get("plugin")) for x in review.get("pluginRefsRead") or [] if isinstance(x, dict) and (x.get("refs") or x.get("skipped"))}
    miss = sorted(set(refs) - read)
    if miss:
        out.append(f"risk.json plugin_refs {', '.join(miss)} 를 읽은 기록이 없다 — pluginRefsRead[{{plugin, refs}}](F-520)")
    for plugin in sorted(set(refs) & read):   # 플러그인 하나를 읽었다는 말이 참조 여럿을 덮지 않는다(F-1306)
        rec = [x for x in review.get("pluginRefsRead") or [] if isinstance(x, dict) and str(x.get("plugin")) == plugin]
        done = {str(r) for x in rec for r in (x["refs"] if isinstance(x.get("refs"), list) else [x.get("refs")])} \
            | {str(k) for x in rec if isinstance(x.get("skipped"), dict) for k, why in x["skipped"].items() if _txt(why)}
        left = [r for r in refs[plugin] or [] if str(r) not in done]
        if left:
            out.append(f"risk.json plugin_refs {plugin} 의 참조 {', '.join(map(str, left))} 가 빠졌다 — pluginRefsRead 의 refs(읽음) 또는 "
                       "skipped{참조: 안 읽은 사유} 에 하나씩 적는다(F-1306)")
    axes = risk.get("runtime_axes") if isinstance(risk.get("runtime_axes"), list) else []
    done = {str(x.get("axis")) for x in review.get("runtimeAxes") or []
            if isinstance(x, dict) and x.get("how") in RUNTIME_HOW and (x.get("how") != "none" or _txt(x.get("note")))}
    miss = sorted(set(map(str, axes)) - done)
    if miss:
        out.append(f"risk.json runtime_axes {', '.join(miss)} 의 처리 기록이 없다 — runtimeAxes[{{axis, how: {' | '.join(RUNTIME_HOW)}, note}}](none 은 사유 · F-258)")
    return out


CROSS_VERDICTS = ("agree", "challenge", "supplement", "reverse", "abstain", "unavailable")
CROSS_DISPOSE = ("challenge", "reverse", "abstain")                     # Lead 처분(disposition)이 필요한 판정
CROSS_SOURCES = ("gpt-crossmodel-result.json", "gpt-da-result.json")    # Curate peer-da · Tier 3 DA 결과(WORK_DIR 바로 아래 · C-11)
RECENT_OFF_LINE = re.compile(r"(?m)^[ \t]*review_brief: 판정 불가 — \S")   # recent 창을 못 쟀을 때(얕은 이력 · git 실패) 도구가 찍은 줄 그대로
CROSS_OFF_LINE = re.compile(r"(?m)^[ \t]*(?:GPT-DECIDE skip\b|GPT-OFF:[ \t]*\S)")   # GPT 를 못 돌린 사유 — 도구가 찍은 줄 그대로
CROSS_LOG = "gpt-crossmodel.wrapper.log"    # 교차 판정 호출의 래퍼 출력(modules/peer-review-curate.md § 2)
TARGET_FITS = ("follows", "deviates", "n/a")
BASIS_SOURCES = ("target", "recent")
PREMISE_HOW = ("measured", "swarm", "unmeasured")
SWARM_MARKS = ("upheld", "refuted", "blocked")
SUGGEST_VERDICTS = ("ok", "trap", "unverifiable")
SUGGEST_BY = ("swarm", "gpt", "lead")
FENCE_BODY = re.compile(r"```(?:[^\n`]*\n)?(.*?)```", re.S)            # 코드 펜스 본문 — 여는 줄의 언어 표시는 뺀다


def merged_docs(review: dict, base: pathlib.Path) -> list:
    """[(rel, 병합본)] — review `candidates` 중 `groups` 키가 있는 JSON 객체(review_brief.limits_preserved · render 와 같은 해석 · C-9)."""
    out = []
    for rel in review.get("candidates") or []:
        doc = review_brief.load_json(str(base / rel)) if isinstance(rel, str) and rel else None
        if isinstance(doc, dict) and "groups" in doc:
            out.append((rel, doc))
    return out


def gpt_found(merged: list) -> set:
    """병합본 귀속으로 GPT 가 찾은 후보 id — source gpt 후보와, gpt 후보가 든 그룹의 멤버 전부(F-764)."""
    ids = set()
    for _, doc in merged:
        gpt = {str(c.get("id")) for c in doc.get("candidates") or [] if isinstance(c, dict) and c.get("source") == "gpt"}
        ids |= gpt
        for g in doc.get("groups") or []:
            mem = {str(m) for m in g.get("members") or []} if isinstance(g, dict) and isinstance(g.get("members"), list) else set()
            if mem & gpt:
                ids |= mem
    return ids


def gpt_pass(review: dict, base: pathlib.Path):
    """이번 실행의 GPT 경로 — review.json gptPass 선언이 먼저다(none 이면 앞 실행이 남긴 gpt-independent/ 를 보지 않는다). 밝히지 않았거나 모르는
    값이면 gpt-independent/ 가 안전망이다 — 선언을 빼서 병합본 · 교차 판정 · 게시 대안 의무를 끄지 못한다."""
    gp = review.get("gptPass")
    if gp in ("none", "independent"):
        return gp
    return "independent" if (base / "gpt-independent").is_dir() else gp


def own_ids(x: dict) -> list:
    return list(dict.fromkeys([str(x.get("id"))] + [str(c) for c in x.get("covers") or []]))


def bare_ids(x: dict) -> list:
    """카드의 id · covers 에서 병합기가 붙인 접두(`claude:` · `gpt:`)를 뗀 id — 프롬프트에 첫 패스의 id 를 그대로 적으면 이 꼴로 돌아온다."""
    return [c.split(":", 1)[1] for c in own_ids(x) if c.startswith(("claude:", "gpt:"))]


def card_owners(review: dict, issues: list) -> dict:
    """{id · covers 항목 · 접두를 뗀 id: 그 카드 id} — issues · excluded 전부(먼저 적은 카드). 뗀 id 를 두 카드가 다투면 None 이다(F-1448)."""
    cards = [x for x in issues + (review["excluded"] if isinstance(review.get("excluded"), list) else []) if isinstance(x, dict)]
    taken, bare = {}, {}
    for x in cards:
        for t in own_ids(x):
            taken.setdefault(t, str(x.get("id")))
        for t in bare_ids(x):
            bare[t] = str(x.get("id")) if bare.get(t, str(x.get("id"))) == str(x.get("id")) else None
    return {**bare, **taken}


def target_ids(i: dict, taken: dict) -> list:
    """crossModel.source.targetId 로 받는 id — 이슈 id · covers 와, 거기서 접두를 뗀 id(F-796 · F-1448). 뗀 id 가 다른 카드의 id · covers 와 겹치거나
    두 카드가 다투면(taken: {id: 소유 카드 | None}) 받지 않는다(REV2-005)."""
    return list(dict.fromkeys(own_ids(i) + [t for t in bare_ids(i) if taken.get(t, str(i.get("id"))) == str(i.get("id"))]))


def gpt_failed(note: str, base: pathlib.Path, merged: list) -> bool:
    """note 의 실패 줄이 도구가 남긴 기록과 맞는가(F-1244) — note 글만 믿지 않는다. 교차 판정 실패는 CROSS_LOG 에 그 줄이 있어야 한다.
    독립 패스 실패는 병합본이 GPT 를 못 쓴 것으로 적었을 때만(inputs.gptUnavailable — 앞 실행의 실패 기록이 이번 성공을 덮지 않게) 받고,
    GATE-FAIL 줄은 gpt-independent/*.wrapper.log 에 그대로, 런처 INDEPENDENT FAIL(N) 은 감사(*.audit.json)의 exit 나 병합본 사유의 번호가 N 이어야 한다."""
    def lines_of(paths):
        return {ln.strip() for p in paths if p.is_file() for ln in p.read_text(encoding="utf-8", errors="replace").splitlines()}
    said, d = [(m.group(1).strip(), int(m.group(2))) for m in render_review.GPT_FAIL_LINE.finditer(note)], base / "gpt-independent"
    logged, exits = lines_of([base / CROSS_LOG]), set()
    down = " ".join(str((doc.get("inputs") or {}).get("gptUnavailable") or "") for _, doc in merged).strip()
    if down:
        logged |= lines_of(sorted(d.glob("*.wrapper.log")))
        exits = {(review_brief.load_json(str(p)) or {}).get("exit") for p in sorted(d.glob("*.audit.json"))} | {int(x) for x in re.findall(r"(?<![\d.:/-])1[0-7](?![\d.:/-])", down)}   # 날짜 · 시각 속 숫자는 종료 코드가 아니다
    return any(ln in logged or (ln.startswith("INDEPENDENT") and code in exits) for ln, code in said)


def cross_model_slots(review: dict, base: pathlib.Path, issues: list, warn: list, tier, merged: list) -> list:
    """Tier ≥ 1 + GPT 독립 패스 — GPT 가 찾지 않은 이슈(병합본 귀속)마다 교차 모델 판정 칸과 그 원본 결속(F-764 · T1 · REV2-005)."""
    if gpt_pass(review, base) != "independent":
        return []
    if tier is None or tier < 1:
        return []
    found, results, out, taken = gpt_found(merged), {}, [], card_owners(review, issues)   # 앞 실행의 결과 파일은 gather 가 치운다(재사용 작업 폴더 · GPT check P2)

    def challenges(f):
        if f not in results:
            doc = review_brief.load_json(str(base / f))
            results[f] = doc.get("challenges") if isinstance(doc, dict) and isinstance(doc.get("challenges"), list) else None
        return results[f]

    def acts_in(f, ids):
        return {str(c.get("action")) for c in challenges(f) or [] if isinstance(c, dict) and str(c.get("target_issue_id")) in ids}
    for i in issues:
        iid = str(i.get("id"))
        own = list(dict.fromkeys([iid] + [str(c) for c in i.get("covers") or []]))
        if found & set(own):
            continue
        tids = target_ids(i, taken)
        cm = i.get("crossModel") if isinstance(i.get("crossModel"), dict) else {}
        v = cm.get("verdict")
        if v not in CROSS_VERDICTS or not _txt(cm.get("note")):
            out.append(f"{iid}: Tier {tier} 에서 GPT 가 찾지 않은 이슈(병합본 귀속 — foundBy 아님)는 crossModel{{verdict: {' | '.join(CROSS_VERDICTS)}, "
                       "note}} 가 필요하다(note 는 비지 않는다) — Curate 의 peer-da 교차 판정(F-764)")
            continue
        if v == "unavailable":
            if not CROSS_OFF_LINE.search(cm["note"]) and not gpt_failed(cm["note"], base, merged):
                out.append(f"{iid}: crossModel unavailable 의 note 에 `GPT-DECIDE skip …` · `GPT-OFF: …` 원문 줄도, 기록({CROSS_LOG} · 독립 패스는 병합본 "
                           "gptUnavailable + gpt-independent/)과 맞는 실패 줄(`GATE-FAIL(N): …` · `INDEPENDENT FAIL(N) …`)도 없다 — GPT 를 못 돌린 사유를 도구가 찍은 줄 그대로 옮긴다(F-764 · F-1244)")
            judged = [f for f in CROSS_SOURCES if acts_in(f, set(tids))]
            if judged:   # 판정 원본이 있는데 '못 돌렸다' — note 를 믿지 않고 원본과 대조한다(F-780 M3 · Tier 3 DA 원본 포함)
                out.append(f"{iid}: crossModel unavailable 인데 {' · '.join(judged)} 에 이 이슈({', '.join(own)}) 판정이 있다 — 결과 파일의 판정을 옮긴다(F-780)")
            continue
        if v in CROSS_DISPOSE and not _txt(cm.get("disposition")):
            out.append(f"{iid}: crossModel {v} 는 disposition(Lead 가 코드 근거로 처분한 결과)이 필요하다(F-764)")
        src = cm.get("source") if isinstance(cm.get("source"), dict) else {}
        f, tid = src.get("file"), _txt(str(src["targetId"]) if isinstance(src.get("targetId"), (str, int)) else None)
        if f not in CROSS_SOURCES or not tid:
            out.append(f"{iid}: crossModel {v} 는 source{{file: {' | '.join(CROSS_SOURCES)}, targetId}} 가 필요하다 — WORK_DIR 의 GPT 결과 파일과 "
                       f"그 안의 판정 대상(지금 file {f!r} · targetId {tid!r} · F-764)")
            continue
        if tid not in tids:
            out.append(f"{iid}: crossModel.source.targetId {tid} 는 이 이슈의 id · covers({', '.join(tids)}) 밖이다 — 다른 카드의 판정을 인용하지 않는다(REV2-005)")
            continue
        if challenges(f) is None:
            out.append(f"{iid}: crossModel.source {f} 가 없거나 challenges[] 를 못 읽었다 — 판정 원본과 대조할 수 없다(F-764)")
            continue
        acts = sorted({str(c.get("action")) for c in results[f] if isinstance(c, dict) and str(c.get("target_issue_id")) == tid})
        if not acts:
            out.append(f"{iid}: {f} challenges[] 에 target_issue_id {tid} 가 없다 — 그 파일이 판정하지 않은 대상이다(F-764)")
        elif v not in acts:
            out.append(f"{iid}: crossModel verdict {v} ≠ {f} 의 {tid} 판정 {' · '.join(acts)} — 결과 파일의 action 을 그대로 옮긴다(F-764)")
        else:
            every = set().union(*(acts_in(s, set(tids)) for s in CROSS_SOURCES))
            if "agree" in every and every & set(CROSS_DISPOSE) and not _txt(cm.get("disposition")):
                out.append(f"{iid}: 같은 이슈에 판정이 엇갈린다({' · '.join(sorted(every))} — 두 원본 포함) — 고른 쪽과 상관없이 disposition 에 "
                           "어느 판정을 왜 따랐는지 적는다(F-780 m3)")
    return out


def excluded_objections(review: dict, base: pathlib.Path, issues: list) -> list:
    """제외한 후보를 겨눈 이의(challenge · reverse)마다 그 행의 disposition 을 요구한다(F-1438) — 이의에 답하지 않은 제외가 통과했다. Tier 는 보지 않는다.
    이의가 둘 이상이면 매긴 번호 `[1]` · `[2]` 마다 답이 있어야 한다 — 글 하나로는 어느 이의에 답했는지 알 수 없다. 글자가 없는 답은 답이 아니다."""
    said = {}   # {겨눈 id: ['파일 의 판정', …]} — 두 파일이 같은 후보를 겨누면 둘 다 남긴다
    for f in CROSS_SOURCES if gpt_pass(review, base) != "none" else ():
        doc = review_brief.load_json(str(base / f))
        rows = doc.get("challenges") if isinstance(doc, dict) and isinstance(doc.get("challenges"), list) else []
        for c in rows:
            if isinstance(c, dict) and c.get("action") in ("challenge", "reverse"):
                said.setdefault(str(c.get("target_issue_id")), []).append(f"{f} 의 {c['action']}")
    out, taken = [], card_owners(review, issues)
    for x in review["excluded"] if isinstance(review.get("excluded"), list) else []:
        if not isinstance(x, dict):
            continue
        out += [f"excluded {x.get('id')}: {' · '.join(said[t])} 가 겨눈 {t} 를 두 카드가 다툰다 — 어느 후보의 이의인지 확인해 그 줄의 target_issue_id 를 "
                "접두 붙인 id 로 고친다(F-1448)" for t in bare_ids(x) if t in said and t in taken and taken[t] is None]
        hit, text = [f"{s} → {t}" for t in target_ids(x, taken) for s in said.get(t, ())], _txt(x.get("disposition"))
        parts, word = re.split(r"\[(\d+)\]", text), re.compile(r"[^\W_]").search   # 번호 뒤부터 다음 번호 앞까지가 그 번호의 답이다
        said_to = {int(n) for n, part in zip(parts[1::2], parts[2::2]) if word(part)}
        left = [f"[{n}] {h}" for n, h in enumerate(hit, 1) if n not in said_to] if len(hit) > 1 else [h for h in hit if not word("".join(parts[::2]))]
        if left:
            out.append(f"excluded {x.get('id')}: GPT 가 이 후보에 남긴 이의에 답이 없다({' · '.join(left)}) — disposition 에 "
                       + ("그 번호를 앞에 붙여 " if len(hit) > 1 else "") + "그 주장마다의 답을 적는다(F-1438)")
    return out


def target_fit_problems(i: dict) -> list:
    """목표 구조가 선언된 리뷰의 structure · quality 이슈 — targetFit · conventionBasis(G3) · 판정 규칙(G4)."""
    iid, fit = i.get("id"), i.get("targetFit")
    if fit not in TARGET_FITS:
        return [f"{iid}: 목표 구조가 선언된 리뷰의 {i.get('kind')} 이슈는 targetFit({' | '.join(TARGET_FITS)})이 필요하다 — 목표 참조와 대조한 결과(G4) · "
                f"지금 {fit!r}"]
    out = []
    if fit != "n/a":
        cb = i.get("conventionBasis") if isinstance(i.get("conventionBasis"), dict) else {}
        rec_off = cb.get("recent") == "unavailable" and cb.get("basis") != "recent"   # 기준이 아닌 최근 칸만 — 못 잰 값을 기준으로 삼지 않는다
        need = ("target", "legacy") if rec_off else ("target", "recent", "legacy")
        if cb.get("basis") not in BASIS_SOURCES or not all(NM_RE.fullmatch(_txt(cb.get(k))) for k in need) \
                or sum(map(int, re.findall(r"\d+", _txt(cb.get(cb.get("basis")))))) == 0:   # 기준 칸 표본 0:0 은 근거가 아니다(F-780 m7)
            out.append(f"{iid}: targetFit {fit} 은 conventionBasis{{basis: target | recent, target: \"N:M\", recent: \"N:M\", legacy: \"N:M\"}} 가 필요하다 — "
                       "목표 · 최근 추가 · 레거시 표본을 따로 센다(레거시 다수는 기준이 아니다 · G3) · 최근 창을 못 재면 basis target 일 때만 "
                       "recent: \"unavailable\" + note 에 `review_brief: 판정 불가 — …` 줄")
        elif rec_off and not RECENT_OFF_LINE.search(_txt(cb.get("note"))):
            out.append(f"{iid}: conventionBasis recent unavailable 의 note 에 `review_brief: 판정 불가 — …` 원문 줄이 없다 — "
                       "최근 창을 못 잰 사유를 도구가 찍은 줄 그대로 옮긴다(숫자를 지어내지 않는다 · G3)")
    if fit == "follows":
        out.append(f"{iid}: targetFit follows — 목표 구조를 따른 새 코드는 지적하지 않는다(E3 로 제외 · G4)")
    elif fit == "deviates" and i.get("severity") != "suggestion":
        out.append(f"{iid}: targetFit deviates 는 severity suggestion 만이다 — 지금 {i.get('severity')!r}(G4)")
    return out


def unmeasured_gap(p: dict, question_ids) -> str | None:
    """재지 못한 전제의 처분 — question 은 실제 카드 id · local 은 사유(F-1123). 빠진 것 문구 | None."""
    d = p.get("disposition")
    if d == "question":
        return None if str(p.get("card")) in question_ids else f"disposition question 의 card {p.get('card')!r} 가 질문 카드(kind intent-question)가 아니다"
    if d == "local":
        return None if _txt(p.get("why")) else "disposition local 에 why(로컬에만 두는 사유)가 없다"
    return "재지 못한 전제에 처분이 없다 — disposition: question(+card 질문 카드 id) | local(+why)"


def premise_check_slots(review: dict, merged: list) -> list:
    """병합본 unverifiedPremises 의 (lens, claim) 전부를 review.json premiseChecks 가 덮는가(F-763)."""
    key = lambda r: json.dumps(render_review.premise_key(r), ensure_ascii=False)   # noqa: E731 — 렌더러가 잇는 열쇠와 같다
    want = []
    for _, doc in merged:
        rows = doc.get("unverifiedPremises")
        for r in rows if isinstance(rows, list) else []:
            if isinstance(r, dict) and key(r) not in want:
                want.append(key(r))
    if not want:
        return []
    pcs = review.get("premiseChecks")
    if not isinstance(pcs, list):
        return [f"병합본 렌즈 전제 {len(want)}건 — review.json premiseChecks[{{lens, claim, how: {' | '.join(PREMISE_HOW)}, note}}] 가 없다"
                "(F-763 · 이슈별 premiseCheck 와 다른 칸)"]
    done, out = set(), []
    for p in pcs:
        if not isinstance(p, dict):
            out.append("premiseChecks 항목이 객체가 아니다")
        elif p.get("how") not in PREMISE_HOW:
            out.append(f"premiseChecks {str(p.get('claim'))[:40]!r}: how 는 {' · '.join(PREMISE_HOW)} 중 하나다 — {p.get('how')!r}(F-763)")
        elif not _txt(p.get("note")):
            out.append(f"premiseChecks {str(p.get('claim'))[:40]!r}: note 가 비었다 — 잰 결과 · 못 잰 사유를 적는다(F-763)")
        elif p["how"] == "unmeasured" and (gap := unmeasured_gap(p, {str(i.get("id")) for i in review.get("issues") or []
                                                                    if isinstance(i, dict) and i.get("kind") == "intent-question"})):
            out.append(f"premiseChecks {str(p.get('claim'))[:40]!r}: {gap}(F-1123)")
            done.add(key(p))
        else:
            done.add(key(p))
    miss = [k for k in want if k not in done]
    if miss:
        out.append(f"병합본 렌즈 전제 {len(want)}건 중 {len(miss)}건이 premiseChecks 에 없다 — 예: {miss[0][:120]} · (lens, claim) 마다 판정 기록(F-763)")
    return out


def swarm_slots(review: dict, base: pathlib.Path, issues: list, tier, sha: str) -> list:
    """Tier ≥ 2 — include 이슈마다 이번 실행 swarm(curate.swarmFiles 목록 파일만)의 upheld · 상충 · 반박만 있는 이슈(F-764 · REV2-006).
    include 이슈가 없으면(전부 제외) 셀 것이 없다 — swarmFiles 도 묻지 않는다. 질문(kind intent-question)은 upheld 를 묻지 않고 blocked 뿐도
    받는다 — SKILL Curate 가 누락 · BLOCKED 카드를 질문으로 보낸다. refuted(반례)는 질문으로 돌려도 위반이다(상충 · refuted 뿐).
    판정은 이슈 id 와 covers 의 카드 id(후보 id) 어느 쪽 머리로 와도 그 이슈에 센다."""
    issues = list(issues or [])
    if not review_brief.is_deep(tier) or not issues:
        return []
    cur = review.get("curate")
    files = cur.get("swarmFiles") if isinstance(cur, dict) else None
    out, marks = [], {}
    if not isinstance(files, list) or not all(isinstance(x, str) and x.strip() for x in files):
        out.append(f"Tier {tier} 인데 curate.swarmFiles(이번 실행 swarm 반환 — WORK_DIR 상대 경로 목록)가 없거나 문자열 배열이 아니다 — 커버리지를 셀 수 없다(F-764)")
        files = []
    for rel in files:
        rp = pathlib.PurePosixPath(rel)
        if rp.is_absolute() or ".." in rp.parts:
            out.append(f"curate.swarmFiles {rel} — WORK_DIR 상대 경로가 아니다")
            continue
        doc = review_brief.load_json(str(base / rel))
        table = doc.get("table") if isinstance(doc, dict) else None
        if not isinstance(table, list):
            out.append(f"curate.swarmFiles {rel} 가 없거나 table[] 을 못 읽었다 — 그 swarm 판정을 셀 수 없다(F-764)")
            continue
        for row in table:
            rs = row.get("sha") if isinstance(row, dict) else None
            if not (isinstance(rs, str) and SHA_RE.match(rs.strip().lower()) and _same_sha(rs.strip().lower(), sha)):
                continue                                   # 다른 커밋 · sha 없는 행은 세지 않는다
            for fd in row.get("findings") or []:
                title = _txt(fd.get("title")) if isinstance(fd, dict) else ""
                for i in issues:
                    iid = str(i.get("id"))
                    for cid in dict.fromkeys([iid] + [str(c) for c in i.get("covers") or []]):
                        m = re.match(re.escape(cid) + r": (" + "|".join(SWARM_MARKS) + r")\b", title)
                        if m:
                            marks.setdefault(iid, set()).add(m.group(1))
    for i in issues:
        iid = str(i.get("id"))
        got = marks.get(iid, set())
        neg = sorted(got - {"upheld"})
        question = i.get("kind") == "intent-question"
        if "upheld" in got and neg:
            out.append(f"{iid}: swarm 판정 상충 — upheld 와 {' · '.join(neg)} 가 함께 있다 · 반례를 처분하고 다시 판정한다(F-764)")
        elif "refuted" in got:
            out.append(f"{iid}: swarm 판정이 {' · '.join(neg)} 뿐이다 — include 금지(반례가 있다 · E1 · E8 로 — 질문으로 돌리지 않는다 · F-764)")
        elif neg and not question:
            out.append(f"{iid}: swarm 판정이 {' · '.join(neg)} 뿐이다 — include 금지(질문 · E1 로 · F-764)")
        elif "upheld" not in got and not question:
            out.append(f"{iid}: Tier {tier} include 이슈인데 이번 실행 swarm(curate.swarmFiles · 대상 sha 행)에 `{iid}: upheld` 가 없다 — swarm 커버리지(F-764)")
    return out


def suggestion_sha(i: dict) -> str | None:
    """게시 대안 결합 해시 — suggestion → comment 코드 펜스 본문 차례 → alternatives[].description 차례. 조각마다 앞뒤 공백을 지우고
    빈 조각은 뺀 뒤 `\\n---\\n` 로 이어 UTF-8 sha256 앞 12자. 대안이 없으면 None(F-767 · 세 표면 중 하나만 바뀌어도 낡은 판정이다)."""
    parts = posted_parts(i)
    return hashlib.sha256("\n---\n".join(parts).encode("utf-8")).hexdigest()[:12] if parts else None


def posted_parts(i: dict) -> list:
    """게시 대안 조각 — suggestion → comment 코드 펜스 본문 차례 → alternatives[].description 차례(앞뒤 공백 제거 · 빈 조각 제외)."""
    alts = i.get("alternatives")
    parts = [_txt(i.get("suggestion"))] + [m.group(1).strip() for m in FENCE_BODY.finditer(_txt(i.get("comment")))] \
        + [_txt(a.get("description")) for a in (alts if isinstance(alts, list) else []) if isinstance(a, dict)]
    return [p for p in parts if p]


def gpt_originals(i: dict, merged: list):
    """GPT 가 찾은 카드(이슈 id · covers 가 source gpt 후보이거나 그 그룹 멤버)의 GPT 원문 대안 — None = GPT 발견 카드 아님 ·
    False = 원문 칸(suggestion)이 없는 옛 병합본 · 목록 = 공백을 접은 원문(F-899 — review_merge 가 GPT 후보에 싣는다)."""
    own = {str(i.get("id"))} | {str(c) for c in i.get("covers") or []}
    gpts = []
    for _, doc in merged:
        cands = {str(c.get("id")): c for c in doc.get("candidates") or [] if isinstance(c, dict)}
        ids = set(own)
        for g in doc.get("groups") or []:
            mem = {str(m) for m in g.get("members") or []} if isinstance(g, dict) and isinstance(g.get("members"), list) else set()
            ids |= mem if mem & own else set()
        gpts += [cands[k] for k in sorted(ids) if k in cands and cands[k].get("source") == "gpt"]
    if not gpts:
        return None
    return [" ".join(str(c.get("suggestion")).split()) for c in gpts if isinstance(c.get("suggestion"), str)] or False


def cross_bound(base: pathlib.Path, cm, tids: list) -> bool:
    """crossModel 이 GPT 결과 파일(peer-da · Tier 3 DA)의 판정과 결속됐나 — verdict(unavailable 밖) == 그 파일 target_issue_id == targetId 의 action ·
    처분이 필요한 판정(challenge · reverse · abstain)은 disposition 이 있어야 한다(다른 모델이 반박한 채 Lead 대안을 통과시키지 않는다)."""
    src = cm.get("source") if isinstance(cm, dict) and isinstance(cm.get("source"), dict) else {}
    f, tid = src.get("file"), _txt(str(src["targetId"]) if isinstance(src.get("targetId"), (str, int)) else None)
    if not isinstance(cm, dict) or cm.get("verdict") in (None, "unavailable") or f not in CROSS_SOURCES or tid not in tids:
        return False
    if cm["verdict"] in CROSS_DISPOSE and not _txt(cm.get("disposition")):
        return False
    doc = review_brief.load_json(str(base / f))
    rows = doc.get("challenges") if isinstance(doc, dict) and isinstance(doc.get("challenges"), list) else []
    return any(isinstance(c, dict) and str(c.get("target_issue_id")) == tid and str(c.get("action")) == cm["verdict"] for c in rows)


def _pack_code(i: dict) -> str | None:
    """게시 대안에 든 코드의 언어 — 코드 판정(is_code)을 주는 팩만 본다. 그 언어 이름의 펜스 · 그 언어 파일 카드의 언어 표시가 없거나 suggestion · diff 인 펜스와 suggestion 백틱 중 선언 · 제어 · 대입이 든 것(이름만 적은 백틱 ·
    다른 언어 펜스는 아니다)."""
    sug = _txt(i.get("suggestion"))
    fences = [(m.group(1).lower(), m.group(2)) for m in re.finditer(r"```(\w*)(.*?)```", "\n".join([sug, _txt(i.get("comment")), *posted_parts(i)]), re.S)]
    paths = [str(x.get("path")) for x in i.get("sites") or [] if isinstance(x, dict)] + [m["path"] for m in map(EVIDENCE_RE.match, map(str, i.get("evidence") or [])) if m]
    code = [body for lang, body in fences if lang in ("", "suggestion", "diff")]
    code += [c for c in re.findall(r"`([^`\n]+)`", re.sub(r"```.*?```", " ", sug, flags=re.S)) if re.search(r"[\s=({]", c)]   # 한 낱말(`guard` · `@MainActor`)은 이름이다
    for pack in lang_packs.packs():
        for is_code in lang_packs.hook("is_code", [pack]):
            if any(lang == pack.language for lang, _ in fences) or any(p.endswith(tuple(pack.extensions)) for p in paths) and any(map(is_code, code)):
                return pack.language
    return None


def typecheck_gap(i: dict, sv: dict) -> str | None:
    """Lead 가 스스로 확인한 코드 대안은 타입 검사 기록이 있어야 한다 — 이름이 실재해도 꼴이 틀리면 컴파일되지 않는다(F-1124)."""
    lang = _pack_code(i) if sv.get("by", "lead") == "lead" and sv.get("verdict", "ok") == "ok" else None
    if lang is None:
        return None
    tc = sv.get("typecheck") if isinstance(sv.get("typecheck"), dict) else {}
    if not _txt(tc.get("cmd")) or isinstance(tc.get("rc"), bool) or not isinstance(tc.get("rc"), int):
        return f"Lead 가 확인한 {lang} 대안에 suggestionVerdict.typecheck{{cmd, rc}}(타입 검사 명령 · 종료 코드)가 없다 — 못 돌리면 verdict unverifiable 이다(F-1124)"
    return None if tc["rc"] == 0 else f"typecheck rc {tc['rc']} — 컴파일되지 않는 대안이다 · 대안을 고치거나 뺀다(F-1124)"


def doc_rule_gap(i: dict, sv: dict, base, sha: str, warn=None) -> str | None:
    """주석 · 문서 문구를 바꾸는 대안 — 바꾸기 전 문장의 규칙과 이유를 나누고 규칙이 아직 유효한지 코드 줄로 본다(F-1304 · 복원은 F-1253)."""
    sug = _txt(i.get("suggestion"))
    bodies = [[ln for ln in m.group(1).splitlines() if ln.strip()] for f in ("suggestion", "comment") for m in FENCE_BODY.finditer(_txt(i.get(f)))]
    restore = DOC_RESTORE_RE.search(sug)
    if not (restore or DOC_EDIT_RE.search(sug) or any(b and not b[0].lstrip().startswith("* ") and all(COMMENT_LINE_RE.match(ln) for ln in b) for b in bodies)):
        return None
    dr = sv.get("docRule") if isinstance(sv.get("docRule"), dict) else {}
    if not restore and _txt(dr.get("na")):   # 새 주석 · 주석을 인용만 한 대안 — 바꾸기 전 문장이 없다. 막지 않되 드러낸다
        if warn is not None:
            warn.append(f"{i.get('id')}: docRule.na — 바꾸는 문장이 없다고 적었다: {_txt(dr['na'])[:60]}(F-1304)")
        return None
    still = _txt(dr.get("stillValid"))
    if restore and not still:
        return "지운 주석을 되살리는 대안인데 docRule.stillValid(그 주석의 주장을 지금 코드 줄 `path:line` · 외부 문서 URL 로 다시 확인한 곳)가 없다(F-1253)"
    if not (_txt(dr.get("rule")) and _txt(dr.get("reason")) and still):
        return "주석 · 문서 문구를 바꾸는 대안은 docRule{rule, reason, stillValid: \"path:line\"} 가 필요하다 — 바꾸기 전 문장의 규칙과 이유를 나누고 규칙이 아직 유효함을 보이는 코드 줄(F-1304)"
    if restore and re.match(r"https?://\S", still):
        return None
    if not CITE_RE.search(still):
        return f"docRule.stillValid {still[:40]!r} 가 `path:line` 이 아니다(F-1304)"
    probs, unread = cite_problems(base, sha, {"stillValid": still}, ("stillValid",), lambda: sha_tree(base, sha)) if base is not None else ([], [])
    if unread and warn is not None:
        warn.append(f"{i.get('id')}: docRule.stillValid {first_n(unread, 2)} 를 head/ · 대상 sha 트리에서 못 읽었다(미검증 · F-1304)")
    return f"docRule.stillValid — {probs[0]}(F-1304)" if probs else None


def alt_record_slots(issues: list, base, sha: str, warn=None) -> list:
    """게시 대안에 대한 Lead 의 자기 기록 — 다른 모델이 필요 없으므로 깊이 · GPT 와 무관하게 묻는다(F-1124 · F-1304)."""
    out = []
    for i in issues:
        if suggestion_sha(i) is None:
            continue
        sv = i.get("suggestionVerdict") if isinstance(i.get("suggestionVerdict"), dict) else {}
        out += [f"{i.get('id')}: {gap}" for gap in (typecheck_gap(i, sv), doc_rule_gap(i, sv, base, sha, warn)) if gap]
    return out


def suggestion_slots(issues: list, tier, gpt_pass=None, merged=(), base=None, taken=None, warn=None) -> list:
    """Tier ≥ 2 · Tier 1 independent — 게시 대안이 있는 include 이슈마다 suggestionVerdict(대안의 동작 판정 · F-767).
    Tier 1 none 과 Tier 0 은 묻지 않는다 — F-767 의 요구(swarm · 교차 판정 경로)가 닿지 않는다.
    GPT 가 찾은 카드의 게시 대안이 GPT 원문(병합본 후보 suggestion)과 다르면(Lead 가 더하거나 바꿈) by: lead 자기 확인을 받지 않는다 —
    by: gpt · swarm 이거나 crossModel 이 GPT 결과 파일 판정과 결속돼야 한다(F-899). 원문 칸이 없는 옛 병합본은 대조하지 않고 WARN."""
    if tier is None or tier < 1 or (not review_brief.is_deep(tier) and gpt_pass != "independent"):
        return []
    out = []
    for i in issues:
        want = suggestion_sha(i)
        if want is None:
            continue
        iid, sv = i.get("id"), i.get("suggestionVerdict") if isinstance(i.get("suggestionVerdict"), dict) else {}
        if sv.get("verdict") not in SUGGEST_VERDICTS or sv.get("by") not in SUGGEST_BY or not _txt(sv.get("note")):
            out.append(f"{iid}: 게시 대안이 있는 이슈는 suggestionVerdict{{verdict: {' | '.join(SUGGEST_VERDICTS)}, by: {' | '.join(SUGGEST_BY)}, note, "
                       f"suggestionSha: {want}}} 가 필요하다 — 대안이 바꾸지 않아야 할 동작을 지키는지 판정한다(F-767)")
        elif _txt(sv.get("suggestionSha")) != want:
            out.append(f"{iid}: suggestionVerdict 가 낡았다 — suggestionSha {_txt(sv.get('suggestionSha'))!r} ≠ 지금 대안 {want} "
                       "(suggestion · 코드 펜스 · alternatives 가 판정 뒤 바뀌었다 — 다시 판정한다 · F-767)")
        elif sv["verdict"] == "trap":
            out.append(f"{iid}: suggestionVerdict trap — 대안이 동작을 깨뜨린다 · 대안을 고치거나 뺀다(F-767)")
        elif sv["by"] == "lead" and (orig := gpt_originals(i, merged)) is not None:
            if orig is False:
                if warn is not None:
                    warn.append(f"{iid}: GPT 가 찾은 카드인데 병합본 후보에 GPT 원문 대안(suggestion)이 없다(옛 병합본) — Lead 대안과 대조 못 함(미검증 · F-899)")
            elif any(not any(" ".join(p.split()) in o for o in orig) for p in posted_parts(i)) \
                    and not (base is not None and cross_bound(base, i.get("crossModel"), target_ids(i, taken or {}))):
                out.append(f"{iid}: GPT 가 찾은 카드의 게시 대안이 GPT 원문과 다르다(Lead 가 더하거나 바꿨다) — suggestionVerdict by: lead 자기 확인으로 "
                           "통과하지 않는다 · by: gpt · swarm 또는 crossModel(peer-da 결과 파일 판정과 결속)으로 다른 모델 판정을 받는다(F-899)")
    return out


def diff_lines(base: pathlib.Path) -> dict:
    """diff.patch 의 {새 경로: {이 PR 이 더한 줄 번호}} — diff 가 없으면 {}(그 표지로는 묻지 않는다)."""
    try:
        got = render_review.anchors_module().line_texts((base / "diff.patch").read_text(encoding="utf-8", errors="replace"))
    except (OSError, render_review.InputError):
        return {}
    return {p: v["added"] for p, v in got.items()}


def new_code(row: dict, added: dict) -> bool:
    """후보 줄이 이 PR 이 더한 줄인가 — 새 파일은 모든 줄이 그렇다."""
    lines = added.get(str(row.get("file") or ""), ())
    return any(a <= n <= b for a, b in review_merge.spans(row.get("line_range")) for n in lines)


def excluded_scope(x: dict, rows: dict, added: dict, warn=None) -> list:
    """제외 사유의 주장과 근거 — E1 은 코드로 판정하지 못한 것뿐이고, 잰 범위가 주장을 덮어야 한다."""
    out, code, own = [], x.get("code"), [str(x.get("id"))] + [str(c) for c in x.get("covers") or []]
    raws = [rows[c] for c in own if c in rows]
    reason, refute, why = _txt(x.get("reason")), _txt(x.get("refute")), _txt(x.get("cannotJudge"))
    if code == "E1":
        asked = [n for n, hit in (("사유가 도달 · 생산 · 노출 · 호출 없음이다(F-1165)", REACH_RE.search(reason)),
                                  ("후보가 regression 이다(F-1252)", any(r.get("origin") == "regression" for r in raws)),
                                  ("이 PR 이 더한 줄 위의 후보다(F-1256)", any(new_code(r, added) for r in raws))) if hit]
        if asked and not why:
            out.append(f"E1 인데 {' · '.join(asked)} — cannotJudge(코드로 판정하지 못한 까닭)를 적는다. 코드로 판정했으면 코멘트로 올려 도달을 severity 에만 "
                       "반영하거나 E3 · E8 로 둔다")
        elif why and REACH_RE.search(why):
            out.append(f"cannotJudge 가 도달만 말한다({REACH_RE.search(why).group(0)!r}) — 지금 쓰는 곳이 없다는 것은 코드로 판정하지 못한 까닭이 아니다(F-1165)")
    elif code == "E3" and warn is not None and REACH_RE.search(reason) and not NM_RE.search(reason) and not CITE_RE.search(reason):
        warn.append(f"excluded {x.get('id')}: E3 사유가 도달 · 호출 없음뿐이다 — 결함이 아니라는 판정은 형제 N:M · 코드 줄로 적는다(F-1165)")
    scope = x.get("scope") if isinstance(x.get("scope"), dict) else next((r["scope"] for r in raws if isinstance(r.get("scope"), dict)), {})
    if code == "E8" and review_merge.PROBE_RE.search(f"{reason}\n{refute}") and (gap := review_merge.probe_gap(scope)):
        out.append(f"E8 근거가 실행 실측인데 {gap} — 덮지 못하면 E1 · E2 로 내린다(F-1090)")
    if code in ("E1", "E8") and (m := ABSENT_RE.search(f"{reason}\n{refute}")):
        forms, sib = {_txt(f) for f in scope["forms"]} - {""} if isinstance(scope.get("forms"), list) else set(), scope.get("overloads")
        if not (forms and isinstance(sib, int) and not isinstance(sib, bool)):
            out.append(f"없음을 근거로 드는데({m.group(0)!r}) scope{{forms: [검색한 꼴], overloads: 그 API 의 같은 이름 형제 수}} 가 없다(F-1162)")
        elif len(forms) < sib:
            out.append(f"검색한 꼴 {len(forms)}개 < 같은 이름 형제 {sib}개 — 세지 않은 형제 꼴이 남았다. 마저 세고 사유를 맞춘다(F-1162)")
    return out


def comment_sha(i: dict) -> str:
    return hashlib.sha256(_txt(i.get("comment")).encode("utf-8")).hexdigest()[:12]


def cite_card_slots(review: dict, issues: list, excluded: list, warn: list) -> list:
    """제외 사유 · 전제 장부가 부른 include 카드 — 카드 문안이 바뀌면 부른 문장을 다시 읽게 한다(F-1161)."""
    out, cards = [], {str(i.get("id")): comment_sha(i) for i in issues}
    rows = [(f"excluded {x.get('id')}", x, "reason") for x in excluded if isinstance(x, dict)] \
        + [(f"premiseChecks {str(p.get('claim'))[:30]!r}", p, "note") for p in review.get("premiseChecks") or [] if isinstance(p, dict)]
    for name, x, field in rows:
        cites = x.get("cites") if isinstance(x.get("cites"), dict) else {}
        for cid, want in cards.items():
            if not re.search(rf"(?<![A-Za-z0-9_:-]){re.escape(cid)}(?![A-Za-z0-9_-])", _txt(x.get(field))):
                continue
            if cid not in cites:
                warn.append(f"{name}: {field} 가 카드 {cid} 를 부른다 — 지금 카드 문안과 맞는지 읽고 cites{{{cid}: {want}}} 를 적는다(F-1161)")
            elif cites[cid] != want:
                out.append(f"{name}: 카드 {cid} 의 comment 가 바뀌었는데(cites {cites[cid]} ≠ 지금 {want}) {field} 는 옛 문안을 부른다 — "
                           "그 문장을 다시 읽고 맞춘 뒤 cites 를 고친다(F-1161)")
    return out


REFETCH_FAILED = "curate/threads-refetch-failed.json"   # gather.sh --threads-only 가 실패했을 때 남기는 {at, reason} — 스레드 파일은 그대로 둔다


def thread_slots(review: dict, base: pathlib.Path, sha: str, warn: list) -> list:
    """Curate 를 시작하며 스레드를 다시 받았나 — 파일 시각이 아니라 산출물 안 시각으로 본다(사본 폴더에서도 같다). 받으려다 실패한 기록이
    있으면 막지 않고 드러낸다 — 받지 못한 것을 받은 것으로 읽지도, 풀 수 없는 거부로 두지도 않는다. PR 머리 대조는 시각과 따로 한다."""
    pre = review_brief.load_json(str(base / render_review.PRETHREAD))
    at = (pre.get("prethread") or {}).get("pinnedAt") if isinstance(pre, dict) and isinstance(pre.get("prethread"), dict) else None
    doc, fail = (d if isinstance(d, dict) else {} for d in (review_brief.load_json(str(threads_file(base))), review_brief.load_json(str(base / REFETCH_FAILED))))
    out, after = [], lambda t: bool(PIN_AT_RE.fullmatch(str(t))) and str(t) >= str(at)
    if review["target"].get("kind") == "pr" and PIN_AT_RE.fullmatch(str(at)) and not (doc.get("status") == "ok" and after(doc.get("fetchedAt"))):
        if after(fail.get("at")) or (doc.get("status") == "unavailable" and after(doc.get("fetchedAt"))):
            warn.append(f"기존 스레드를 다시 받지 못했다 — {_txt(fail.get('reason')) or _txt(doc.get('reason')) or '사유 없음'} · 새 스레드와 대조하지 않은 판정이다(F-1243)")
        else:
            out.append(f"기존 스레드를 받은 시각 {doc.get('fetchedAt')} 이 첫 병합 {at} 보다 앞이거나 없다 — Curate 를 시작하며 `gather.sh --threads-only` 로 다시 받는다(F-1243)")
    head = _txt(doc.get("headRefOid")).lower()
    if head and not _same_sha(head, sha):
        out.append(f"PR 머리가 {head[:12]} 로 옮겨졌다(리뷰 대상 {sha[:12]}) — `retarget_review.py` 로 대상을 옮기거나 새 커밋을 다시 리뷰한다(F-1257)")
    elif "headRefOid" in doc and not head:
        warn.append("기존 스레드 파일의 headRefOid 가 비었다 — PR 머리가 옮겨졌는지 대조하지 못했다(미검증 · F-1257)")
    return out


def gpt_card_slots(issues: list, rows: dict, added: dict) -> list:
    """GPT 만 찾은 후보의 severity · origin 을 그대로 옮긴 카드 — Lead 가 무엇으로 판정했는지 적는다(F-1164)."""
    out = []
    for i in issues:
        raws = [rows[c] for c in [str(i.get("id"))] + [str(c) for c in i.get("covers") or []] if c in rows and rows[c].get("source")]   # 종합본 행은 귀속이 없다
        if not raws or any(r["source"] != "gpt" for r in raws) or not any(i.get(k) and i.get(k) == r.get(k) for r in raws for k in ("severity", "origin")):
            continue
        j = i.get("judgedBy") if isinstance(i.get("judgedBy"), dict) else {}
        if j.get("how") not in JUDGE_HOW or not _txt(j.get("note")):
            out.append(f"{i.get('id')}: GPT 만 찾은 후보의 severity · origin 을 그대로 옮겼다 — judgedBy{{how: {' | '.join(JUDGE_HOW)}, note}}(레거시 대조 · head 코드 결정 · "
                       "형제 N:M · 기존 코드면 도달)를 적는다(F-1164)")
        elif j["how"] == "reach" and (i.get("origin") == "regression" or any(new_code(r, added) for r in raws)):
            out.append(f"{i.get('id')}: judgedBy reach 는 기존 코드의 근거다 — 이 PR 이 더한 코드는 지금 쓰는 곳 수로 판정하지 않는다(F-1164)")
    return out


def caller_rows(base: pathlib.Path) -> list:
    """evidence/caller-analysis.md `## 호출` 표의 [(선언 칸, 호출 칸)] — 파일이나 절이 없으면 []."""
    try:
        text = (base / "evidence" / "caller-analysis.md").read_text(encoding="utf-8", errors="replace")
    except OSError:
        return []
    m = re.search(r"(?ms)^## 호출[^\n]*\n(.*?)(?=^## |\Z)", text)
    cells = [[c.strip() for c in ln.strip().strip("|").split("|")] for ln in (m.group(1).splitlines() if m else []) if ln.strip().startswith("|")]
    return [(c[0], c[1]) for c in cells if len(c) > 1 and not re.fullmatch(r"[-: ]*", c[0]) and not c[0].startswith("Declaration")]


def claim_warns(i: dict, base: pathlib.Path, callers: list) -> list:
    """카드 문장의 주장 범위와 잰 범위 — 걸려도 막지 않는다(낱말로 가르는 판정이라 WARN 이다)."""
    out, iid, measure = [], i.get("id"), _txt(i.get("measure"))
    said = "\n".join(_txt(i.get(k)) for k in ("refute", "what", "comment"))
    if (m := CONSUMER_NA_RE.search(said)) and not NM_RE.search(measure):
        out.append(f"{iid}: '{m.group(0)[-24:]}' 라고 적었는데 measure 에 호출처 N:M(전수 : 추적한 수)이 없다 — 정의(함수 · modifier)의 호출처를 모두 센다(F-1125)")
    counted = measure + "\n" + json.dumps(i.get("conventionBasis") or "", ensure_ascii=False)
    if any(BASE_COPY_RE.search(c) and not TREE_COUNT_RE.search(c) for c in re.split(r"\s·\s|[;\n]", counted)):   # 절마다 — head 항을 git 으로 센 것이 base 항을 덮지 않는다
        out.append(f"{iid}: base 항을 `base/` 사본으로 셌다 — 바뀐 파일만 든 폴더다 · `git grep <base sha> -- <범위>` 로 다시 센다(F-1166)")
    text = _txt(i.get("what")) + "\n" + _txt(i.get("comment"))
    sites = [str(s["path"]) for s in i.get("sites") or [] if isinstance(s, dict) and s.get("path")]
    mine = [(d, c) for d, c in callers if any(pathlib.PurePath(p).stem in d for p in sites)]
    named = [(d, c) for d, c in mine if any(n in said for n in re.findall(r"\w+", d) if len(n) > 5 and n not in {pathlib.PurePath(p).stem for p in sites})]
    if callers:
        seen = " ".join([f"{d} {c}" for d, c in named or mine] + sites).lower()
        lost = [k for k, words in SCREENS.items() if re.search(rf"(?<![가-힣]){k}(?![어하한해했])", text) and not any(w in seen for w in words)]
        if lost:
            out.append(f"{iid}: 화면 {' · '.join(lost)} 이 caller-analysis.md `## 호출` 의 그 함수 행에 없다{'' if mine else '(이 카드 파일의 호출 행이 하나도 없다)'} — 호출처로 확인한 화면만 적는다(F-1184)")
    return out


def value_warns(i: dict, base: pathlib.Path) -> list:
    """카드 수치의 출처 — 적은 값이 그 값을 잰 파일에 실제로 있는가(F-1243)."""
    text = NOT_VALUE_RE.sub(" ", _txt(i.get("what")) + "\n" + _txt(i.get("comment")))
    src = {str(v.get("token")): v for v in i.get("valueSources") or [] if isinstance(v, dict)}
    none, lost = [], []
    for t in dict.fromkeys(NUMBER_RE.findall(text)):
        v = src.get(t)
        if v is None or v.get("kind") not in VALUE_KINDS:
            none.append(t)
            continue
        rel = pathlib.PurePosixPath("diff.patch" if v["kind"] == "diff" else str(v.get("file")))
        try:   # 리뷰 문서 자신은 출처가 아니다
            body = "" if rel.is_absolute() or ".." in rel.parts or rel.name == "review.json" else (base / rel).read_text(encoding="utf-8", errors="replace")
        except OSError:
            body = ""
        if not re.search(rf"(?<![\d.]){re.escape(t)}(?![\d]|\.\d)", body):
            lost.append(f"{t}({rel})")
    return ([f"{i.get('id')}: 수치 {first_n(none, 4)} 의 출처 칸이 없다 — valueSources[{{token, kind: {' | '.join(VALUE_KINDS)}, file}}](F-1243)"] if none else []) \
        + ([f"{i.get('id')}: 수치 {first_n(lost, 4)} 가 적은 출처 파일에 없다 — 잰 출력에서 옮긴다(F-1243)"] if lost else [])


def undisposed_files(review: dict, rows: dict, added: dict) -> tuple:
    """(처분 없는 실질 변경 파일 [(경로, 더한 줄 수)], fileDispositions 형식 위반) — 카드도 관찰도 '봤음' 도 없는 파일(F-1258)."""
    bad, told = [], set()
    for d in review.get("fileDispositions") or []:
        if not isinstance(d, dict) or not _txt(d.get("path")) or d.get("status") not in FILE_STATUS or not _txt(d.get("note")):
            bad.append(f"fileDispositions {str(d)[:60]} — {{path, status: {' | '.join(FILE_STATUS)}, note}} 다(F-1258)")
        else:
            told.add(d["path"])
    told |= {str(r.get("file")) for r in rows.values() if r.get("file")}
    prose = []
    for x in (review.get("issues") or []) + (review.get("excluded") or []):
        if isinstance(x, dict):
            told |= {str(s.get("path")) for s in x.get("sites") or [] if isinstance(s, dict)}
            prose += [_txt(x.get(k)) for k in ("reason", "refute", "comment", "what", "measure")] + [str(e) for e in x.get("evidence") or []]
    told |= {m["path"] for t in prose for m in CITE_RE.finditer(t)}
    hit = lambda p: any(p == t or p.endswith("/" + t) for t in told)   # noqa: E731 — 산문은 이름만 적기도 한다
    return sorted(((p, len(n)) for p, n in added.items() if len(n) >= UNDISPOSED_MIN and not GENERATED_RE.search(p) and not hit(p)),
                  key=lambda r: (-r[1], r[0])), bad


def brief_slots(review: dict, base: pathlib.Path, tier, warn: list) -> list:
    """브리프 결속(brief_status · Tier ≥ 2 는 intent_echo_ok)과 판정 한계 보존(limits_preserved) — review_brief 의 공용 판정(C-4 · C-7)."""
    _, ok, reasons = review_brief.brief_status(base, tier)
    out = [] if ok else [f"브리프 결속 — {r}" for r in reasons]
    if review_brief.is_deep(tier):
        eok, er = review_brief.intent_echo_ok(base)
        out += [] if eok else [f"의도 글 결속 — {r}" for r in er]
    out += [f"판정 한계 보존 — {m}" for m in review_brief.limits_preserved(review, base)]
    return out


def check_review(review: dict, base: pathlib.Path):
    """(code, 위반 목록, WARN 목록, 정보 {thread_line, candidates})."""
    bad, warn = [], []
    info = {"thread_line": "", "candidates": 0}
    if review.get("gptPass") not in (None, "none", "independent"):   # 모르는 값을 두면 교차 판정 의무가 말없이 꺼진다
        bad.append(f"gptPass={review['gptPass']!r} — independent · none 만 받는다(GPT 가 돌지 않았으면 none)")
    tgt = review.get("target")
    sha = _txt(tgt.get("sha")).lower() if isinstance(tgt, dict) else ""
    if len(sha) < 7:
        return UNRUN, ["target.sha 가 없다 — evidence 의 @sha 를 대조할 기준이 없다(gather 의 target.json 을 review.json target 으로)"], warn, info
    rows, why = load_candidates(review, base)
    premise, origs = {}, {}   # 후보 id → (한정이 붙은 첫 원본의 출처, 한정 kind 들) · 후보 id → 첫 원본 항목
    for rel, it in rows or []:
        origs.setdefault(str(it["id"]), it)
        kinds = [k for k in PREMISE_KINDS if any(isinstance(x, dict) and x.get("kind") == k for x in (it["limits"] if isinstance(it.get("limits"), list) else []))]
        if kinds:
            premise.setdefault(str(it["id"]), (rel, kinds))
    cands = set(origs)
    if why:
        return UNRUN, [why], warn, info
    info["candidates"] = len(cands)
    threads, info["thread_line"] = threads_of(base)
    info["bot_line"] = bots_line(base)
    tree = tree_idents(base)
    bad.extend(risk_slots(review, base, info))
    issues = [i for i in review.get("issues") or [] if isinstance(i, dict)]
    added, callers = diff_lines(base), caller_rows(base)
    bad.extend(thread_slots(review, base, sha, warn))
    bad.extend(gpt_card_slots(issues, origs, added))
    try:
        tier = tier_file(str(base))
    except OSError as e:
        return UNRUN, [f"tier.txt 를 읽지 못했다 — {e} · Tier 의무를 대조할 수 없다(F-764)"], warn, info
    merged = merged_docs(review, base)
    for rel, doc in merged:   # 병합기가 대조한 head 트리가 리뷰 대상인가(F-780 M7 — --tree 폴더 이름의 sha 는 기록만 됐다)
        hs = _txt(((doc.get("inputs") or {}).get("headTree") or {}).get("sha")).lower()
        if hs and sha and not (hs.startswith(sha) or sha.startswith(hs)):
            bad.append(f"{rel}: 병합기가 근거를 대조한 트리 {hs[:12]} ≠ 리뷰 대상 {sha[:12]} — 대상 SHA 의 트리로 다시 병합한다(F-780)")
    if tier is None:
        return UNRUN, ["tier.txt 가 없거나 Tier 를 읽지 못했다(형식 밖 · 값이 엇갈림) — Tier 의무(교차 판정 · swarm · 게시 대안 · 브리프)를 대조할 수 없다 "
                       "(check_evidence_slots 와 같은 규칙 · 하위 폴더 사본(vN · post-N)에서 다시 돌리면 작업 폴더의 tier.txt 를 함께 복사한다 · F-764)"], warn, info
    try:
        bad.extend(brief_slots(review, base, tier, warn))
    except review_brief.Unrun as e:   # 못 읽음은 판정 불가(F-780 m10 — 렌더러와 같은 분류)
        return UNRUN, [f"판정 한계 보존 — {e}"], warn, info
    bad.extend(premise_check_slots(review, merged))
    bad.extend(cross_model_slots(review, base, issues, warn, tier, merged))
    bad.extend(excluded_objections(review, base, issues))
    bad.extend(swarm_slots(review, base, issues, tier, sha))
    bad.extend(suggestion_slots(issues, tier, gpt_pass(review, base), merged, base, card_owners(review, issues), warn))
    bad.extend(alt_record_slots(issues, base, sha, warn))
    # 목표 구조 선언은 지금 관점 파일에서 읽는다 — 재사용 폴더에 남은 brief-check.json 의 targetDeclared 는 낡을 수 있다(GPT check P2 ·
    # 선언이 있으면 brief_slots 가 그 brief 의 결속을 이미 요구한다 · 없으면 새 칸을 묻지 않는다 — G3 · G4)
    try:
        declared = review_brief.parse_target((base / review_brief.PERSPECTIVE).read_text(encoding="utf-8", errors="replace"))["declared"]
    except OSError:
        declared = False
    excluded = review.get("excluded")
    if not isinstance(excluded, list):
        return VIOLATION, ["excluded 가 배열이 아니다"], warn, info
    info["undisposed"], fbad = undisposed_files(review, origs, added)
    bad.extend(fbad)
    if info["undisposed"]:
        warn.append(f"판정 안 한 파일 {len(info['undisposed'])}개 — {', '.join(f'{p}(+{n})' for p, n in info['undisposed'][:4])} · 카드도 관찰도 없다. 열어 보고 "
                    "fileDispositions[{path, status, note}] 를 적는다(F-1258)")
    bad.extend(cite_card_slots(review, issues, excluded, warn))
    # ⛔ regression 은 base 커밋에서 보인 근거가 필요하다(F-037) — evidence(@head)만으로는 '원래 없었다' 를 증명하지 못하고,
    #    base 를 낡은 로컬 develop 으로 읽으면 틀린 근거로 충족된다(F-240). 기준은 gather 가 base/ 를 뜬 커밋 하나다
    regress = [i for i in issues if i.get("origin") == "regression"]
    if regress:
        try:
            base_sha = (base / BASE_SHA_FILE).read_text(encoding="utf-8").strip().lower()
        except OSError:
            return UNRUN, [f"regression 이슈 {len(regress)}건인데 {BASE_SHA_FILE} 가 없다 — base 근거를 대조할 기준이 없다(gather 산출물)"], warn, info
        if not SHA_RE.match(base_sha):
            return UNRUN, [f"{BASE_SHA_FILE} 가 커밋 sha 꼴이 아니다 — {base_sha[:20]!r}"], warn, info
        meta = review.get("meta") if isinstance(review.get("meta"), dict) else {}
        msha = _txt(meta.get("base_sha")).lower()
        if not SHA_RE.match(msha):
            bad.append("meta.base_sha 가 없거나 커밋 sha 꼴이 아니다 — regression 근거의 기준 커밋")
        elif not _same_sha(msha, base_sha):
            bad.append(f"meta.base_sha {msha[:12]} ≠ {BASE_SHA_FILE} {base_sha[:12]} — gather 가 base/ 를 뜬 커밋이 아니다(F-037)")
        for i in regress:
            be = i.get("base_evidence")
            bes = [be] if isinstance(be, str) else ([x for x in be if isinstance(x, str)] if isinstance(be, list) else [])
            ms = [m for m in (EVIDENCE_RE.match(x.strip()) for x in bes) if m]
            if not ms:
                bad.append(f"{i.get('id')}: regression 은 base_evidence(`path:line@base-sha`)가 필요하다 — base 커밋에서 없던 것을 보인다(F-037)")
            elif not any(_same_sha(m["sha"].lower(), base_sha) for m in ms):
                bad.append(f"{i.get('id')}: base_evidence @sha 가 base {base_sha[:12]} 가 아니다 — head · 로컬 develop 근거는 regression 을 증명하지 못한다")
            q = _txt(i.get("base_quote"))
            if not q:
                bad.append(f"{i.get('id')}: regression 은 base_quote(base 원문 인용 — 그 줄의 코드)가 필요하다 — 위치만으로는 base 를 열어 봤다는 증거가 아니다(F-037)")
            elif ms:
                bad.extend(f"{i.get('id')}: {w}" for w in base_quote_misses(base, ms, q))
    # 강점은 string[] 그대로 · 원소마다 그 강점이 못 막는 시나리오(strengthGaps)를 둔다(F-117 · F-517)
    if "strengths" in review:
        st = review.get("strengths")
        if not isinstance(st, list) or not all(isinstance(s, str) for s in st):
            bad.append("strengths 는 string[] 이다 — 못 막는 시나리오는 strengthGaps[{claim, uncovered}] 에 둔다")
        else:
            gaps_raw = review.get("strengthGaps")
            if gaps_raw is not None and not isinstance(gaps_raw, list):
                bad.append("strengthGaps 가 배열이 아니다")
            gaps = {g["claim"].strip(): _txt(g.get("uncovered")) for g in (gaps_raw if isinstance(gaps_raw, list) else [])
                    if isinstance(g, dict) and isinstance(g.get("claim"), str)}
            for s in st:
                if s.strip() not in gaps:
                    bad.append(f"강점 {s.strip()[:30]!r} 에 strengthGaps 항목이 없다 — 이 강점이 못 막는 시나리오(uncovered)를 적는다")
                elif not gaps[s.strip()]:
                    bad.append(f"강점 {s.strip()[:30]!r} 의 strengthGaps.uncovered 가 비었다")
    owners = {}
    for kind, rows in (("issue", issues), ("excluded", excluded)):
        for x in rows:
            if not isinstance(x, dict):
                bad.append(f"{kind} 항목이 객체가 아니다")
                continue
            xid = str(x.get("id"))
            for t in [xid] + [str(c) for c in x.get("covers") or []]:
                if t == xid and t not in cands:
                    continue   # 새로 만든 id(묶음 · 질문)는 후보에 없어도 된다
                if t in owners and owners[t] != xid:   # 같은 항목이 자기 id 를 covers 에도 적은 것은 이중 소유가 아니다
                    bad.append(f"covers 이중 소유 — 후보 {t} 를 {owners[t]} 와 {xid} 가 함께 가진다")
                owners[t] = xid
            for c in x.get("covers") or []:
                if str(c) not in cands:
                    bad.append(f"{xid}.covers — {c} 는 후보에 없다(댕글링)")
    covered_by = {(str(c), str(x.get("id"))) for rows in (issues, excluded) for x in rows if isinstance(x, dict) for c in x.get("covers") or []}
    for rows in (issues, excluded):
        for x in rows:
            xid = str(x.get("id")) if isinstance(x, dict) else None
            if xid and any(t == xid and o != xid for t, o in covered_by):
                bad.append(f"{xid} — 소유자 id 가 다른 항목의 covers 대상이다(순환)")
    lost = sorted(cands - set(owners))
    if lost:
        bad.append(f"조용히 사라진 후보 {len(lost)}건 — {', '.join(lost[:6])} · issues · excluded · covers 어디에도 없다")
    for i in issues:
        iid = i.get("id")
        k = i.get("kind")
        if k not in KINDS:
            bad.append(f"{iid}: kind 는 {' · '.join(KINDS)} 중 하나다 — {k!r}")
        if "axis" in i and i["axis"] not in render_review.AXES:
            bad.append(f"{iid}: axis 는 {' · '.join(render_review.AXES)} 중 하나다 — {i['axis']!r}(렌더러가 같은 집합으로 거부한다 · F-1004)")
        ev = [e for e in i.get("evidence") or [] if isinstance(e, str)]
        pinned = [m for m in (EVIDENCE_RE.match(e.strip()) for e in ev) if m]
        if not pinned:
            bad.append(f"{iid}: evidence 에 `path:line@sha` 가 없다")
        elif not any(sha.startswith(m["sha"]) or m["sha"].startswith(sha) for m in pinned):
            bad.append(f"{iid}: evidence @sha 가 리뷰 대상 {sha[:12]} 와 다르다 — 작업 트리에서 읽은 사실이면 E7")
        if k == "bug":
            r = i.get("repro") if isinstance(i.get("repro"), dict) else {}
            if r.get("status") not in REPRO or not _txt(r.get("how")):
                bad.append(f"{iid}: bug 는 repro{{status: {' | '.join(REPRO)}, how}} 가 필요하다 — 미재현이면 질문으로 내리거나 E1")
            if not (_txt(i.get("symptom_screen")) and _txt(i.get("symptom_reach"))):
                bad.append(f"{iid}: bug 는 symptom_screen · symptom_reach 가 필요하다(Gate 4.7-S)")
        if k in ("structure", "quality") and not _txt(i.get("measure")):
            bad.append(f"{iid}: {k} 제안은 measure(관례 표본 N:M · 중복 줄 수 · 결함 위험)가 필요하다 — 없으면 E3")
        elif k in ("structure", "quality") and not NM_RE.search(_txt(i.get("measure"))):
            bad.append(f"{iid}: measure 에 관례 표본 N:M 이 없다 — 이번 형태와 다른 형태를 센 수(N : M)를 적는다. 어느 쪽이 관례인지 세지 않은 비대칭 지적이다(F-053)")
        elif k in ("structure", "quality") and UNCOUNTED_RE.search(_txt(i.get("measure"))):
            bad.append(f"{iid}: measure 에 세지 않은 값의 표지({UNCOUNTED_RE.search(_txt(i.get('measure'))).group(0)!r})가 있다 — N:M 양쪽을 "
                       "센 수로 적거나, 세지 못했으면 E3 로 제외한다(F-1003)")
        elif k in ("structure", "quality") and not METHOD_RE.search(_txt(i.get("measure"))):
            warn.append(f"{iid}: measure N:M 옆에 센 방법(백틱 명령 · 파일 경로 · 전수 집합)이 없다(F-1003)")
        warn.extend(claim_warns(i, base, callers) + value_warns(i, base))
        if declared and k in ("structure", "quality"):
            bad.extend(target_fit_problems(i))
            cb = i.get("conventionBasis") if isinstance(i.get("conventionBasis"), dict) else {}
            if cb.get("recent") == "unavailable":   # note 를 믿지 않고 recent 가 남긴 판정 불가 줄과 대조한다(F-780 M3)
                up = base / (review_brief.RECENT_TSV + review_brief.UNRUN_SUFFIX)
                try:
                    line = up.read_text(encoding="utf-8").strip().splitlines()[0]
                except (OSError, IndexError):
                    line = None
                if not line:
                    bad.append(f"{iid}: conventionBasis recent unavailable 인데 {review_brief.RECENT_TSV}{review_brief.UNRUN_SUFFIX}(review_brief recent 실패 표지)가 없다 — "
                               "recent 를 돌려 실패를 기록하거나 재서 숫자를 적는다(F-780)")
                elif line not in _txt(cb.get("note")):
                    bad.append(f"{iid}: conventionBasis recent unavailable 의 note 가 recent 실패 표지 줄과 다르다 — 그 파일의 줄을 그대로 옮긴다(F-780)")
        if i.get("severity") in MAJOR_UP:
            chain = i.get("chain")
            steps = [c for c in chain if isinstance(c, dict)] if isinstance(chain, list) else []
            if not steps or len(steps) != len(chain) or any(c.get("grade") not in CHAIN_GRADES or not _txt(c.get("step")) for c in steps):
                bad.append(f"{iid}: major 이상은 chain[{{step, grade: {' | '.join(CHAIN_GRADES)}}}] 이 필요하다 — 인과 체인을 단계로 쪼개 근거 종류를 단다(F-116)")
            elif any(c["grade"] != "code" for c in steps):
                soft = [f"{c['step'][:20]}({c['grade']})" for c in steps if c["grade"] != "code"]
                bad.append(f"{iid}: major 이상인데 인과 체인에 주석 · 추론 단계가 있다 — {', '.join(soft)} · 그 단계를 코드로 재거나 minor 로 내린다(F-116)")
            sb = i.get("severity_basis") if isinstance(i.get("severity_basis"), dict) else {}
            if sb.get("kind") not in BASIS_KINDS or not _txt(sb.get("note")):
                bad.append(f"{iid}: major 이상은 severity_basis{{kind: {' | '.join(BASIS_KINDS)}, note}} 가 필요하다 — 무게의 근거(F-090)")
            elif sb["kind"] != "output-change":
                bad.append(f"{iid}: severity_basis {sb['kind']} — 출력 변화를 보이지 못한 판정은 minor 까지다(F-090)")
        notes = i.get("symbol_notes") if isinstance(i.get("symbol_notes"), dict) else {}
        if any(v not in ("new", "sdk") for v in notes.values()):
            bad.append(f"{iid}: symbol_notes 값은 new · sdk 다 — {notes}")
        idents = code_idents(" ".join(_txt(i.get(f)) for f in ("suggestion", "comment")))
        if idents and tree is not None:
            missing = sorted(idents - tree - set(notes))
            got = repo_has(base, sha, missing) if missing else set()
            if got is None:                # 바뀐 파일 스냅샷에 없다는 것만으로 '없는 심볼' 이 아니다 — 대조 못 하면 미검증
                note = f"제안 식별자 {first_n(missing, 3)} 를 스냅샷 밖에서 대조 못 함 — {REPO_ROOT_FILE} 없음 · git 실패(미검증)"
                info.setdefault("symbol_check", note)
                warn.append(f"{iid}: {note}")   # 출력 · 렌더 리포트에 남긴다 — info 에만 두면 '검증 통과' 와 구별되지 않는다
                missing = []
            missing = [m for m in missing if m not in (got or set())]
            if missing:
                bad.append(f"{iid}: 제안 코드 식별자 {first_n(missing, 5)} 가 head/ · base/ · diff · 대상 sha 트리 어디에도 없다 — 새 심볼이면 symbol_notes 에 new, SDK 면 sdk(F-063)")
        elif idents and tree is None:
            info.setdefault("symbol_check", "제안 식별자 대조 못 함 — head/ 스냅샷 없음(미검증)")
            warn.append(f"{iid}: 제안 식별자 대조 못 함 — head/ 스냅샷 없음(미검증)")
        if i.get("origin") not in ORIGINS:
            # ⛔ 어휘를 닫는다 — 'Regression' · 'new-code' 처럼 적으면 regression 의 base 근거 검사(F-037)를 통째로 건너뛴다
            bad.append(f"{iid}: origin {i.get('origin')!r} 은 정본 어휘({' · '.join(ORIGINS)}) 밖이다")
        elif i.get("origin") == "pre-existing":
            bad.append(f"{iid}: origin 이 pre-existing — 원래 있던 문제는 E4 로 제외한다(리포트 ④)")
        if k != "intent-question" and not _txt(i.get("suggestion")):
            bad.append(f"{iid}: suggestion 이 없다 — 작성자가 할 조치가 없으면 E6")
        if not _txt(i.get("refute")):
            bad.append(f"{iid}: refute(재검증 기록 — 반박 시도와 결과)가 없다")
        pl = prose_lines(_txt(i.get("comment")))
        if not pl:
            bad.append(f"{iid}: comment 가 없다")
        elif len(pl) > 4:
            bad.append(f"{iid}: comment 산문 {len(pl)}줄 > 4 — 근거는 evidence 로 옮긴다")
        elif not CLOSING_RE.search(pl[-1]):
            warn.append(f"{iid}: comment 마무리 어조(…부탁드립니다 · …여쭙습니다 · 질문)가 없다")
        if i.get("duplicateOf"):
            bad.append(f"{iid}: duplicateOf 가 있는 항목은 코멘트가 아니다 — E5 로 제외한다")
        # ⛔ 병합기의 premise-island · weak-evidence 한정은 severity 만 깎았다 — 그 후보를 코멘트로 올리려면 전제 · 근거를 잰 기록이 있어야 한다(F-644)
        lim = [t for t in dict.fromkeys([str(iid)] + [str(c) for c in i.get("covers") or []]) if t in premise]
        pc = i.get("premiseCheck") if isinstance(i.get("premiseCheck"), dict) else {}
        if lim and not (pc.get("how") == "measured" and _txt(pc.get("note"))):
            kinds = [k for k in PREMISE_KINDS if any(k in premise[t][1] for t in lim)]
            bad.append(f"{iid}: 후보 {', '.join(lim)} 는 원본 {premise[lim[0]][0]} 에 "
                       f"{' · '.join(f'{k} 한정({PREMISE_KINDS[k]})' for k in kinds)}이 있다 — "
                       "전제 · 근거를 잰 기록 premiseCheck{how: measured, note} 없이는 코멘트가 아니다 · 재지 못했으면 E1 로 제외한다(F-644)")
        elif len(lim) > 1 and not set(lim) <= {str(x) for x in pc.get("of") or []}:
            bad.append(f"{iid}: 한정이 붙은 후보 {', '.join(lim)} 를 묶었는데 premiseCheck.of 가 그 전부를 적지 않았다 — 후보마다 전제가 다르다. 재지 못한 후보는 "
                       "묶지 말고 따로 E1 로 둔다(F-1164)")
        if threads:
            ds = {str(d.get("thread")) for d in i.get("distinctFrom") or [] if isinstance(d, dict) and _txt(d.get("why"))}
            for s in i.get("sites") or []:
                if not isinstance(s, dict):
                    continue
                for t in threads:
                    ln = t.get("line") or t.get("original_line")
                    a = s.get("start")
                    b = s.get("end") if isinstance(s.get("end"), int) else a
                    if t.get("path") == s.get("path") and isinstance(ln, int) and isinstance(a, int) \
                            and a - NEAR <= ln <= b + NEAR and str(t.get("id")) not in ds:
                        bad.append(f"{iid}: 기존 스레드 {t.get('id')}({t.get('path')}:{ln}) 근처다 — E5(duplicateOf) 로 빼거나 distinctFrom[{{thread, why}}]")
    for x in excluded:
        if not isinstance(x, dict):
            continue
        xid = x.get("id")
        if x.get("code") not in CODES:
            bad.append(f"excluded {xid}: code 는 E1~E8 이다 — {x.get('code')!r}")
        if not _txt(x.get("reason")):
            bad.append(f"excluded {xid}: reason 이 없다")
        if x.get("code") == "E5" and not x.get("duplicateOf"):
            bad.append(f"excluded {xid}: E5 는 duplicateOf(스레드 id)가 필요하다")
        elif x.get("code") == "E5" and threads is not None \
                and render_review.tid(x["duplicateOf"]) not in {render_review.tid(c["id"]) for c in threads if c.get("id") is not None}:
            if render_review.tid(x["duplicateOf"]) not in note_ids(base):
                bad.append(f"excluded {xid}: E5 duplicateOf {x['duplicateOf']!r} 가 기존 스레드(답글 포함)나 리뷰 본문 · 대화 댓글의 id 가 아니다 — 맨 id 만 "
                           "적는다. 자유 글이면 렌더러의 독립 발견 표가 짝을 못 찾는다(F-1000 · F-1442)")
            elif _txt(x.get("reply")):
                bad.append(f"excluded {xid}: {x['duplicateOf']} 는 리뷰 본문 · 대화 댓글이라 답글을 달 스레드가 없다 — reply 를 지운다(F-1442)")
        if x.get("code") == "E8" and not _txt(x.get("refute")):
            bad.append(f"excluded {xid}: E8 은 refute(반박 근거)가 필요하다")
        bad.extend(f"excluded {xid}: {w}" for w in excluded_scope(x, origs, added, warn))
    # 산문 속 줄 인용(F-645) — issue comment · excluded reason · reply 의 `path:line` 을 head/ 원문(없으면 대상 sha 트리 · F-900)과 대조한다
    held = []

    def tree_of():   # 인용이 head/ 밖 파일을 가리킬 때만 한 번 연다
        if not held:
            held.append(sha_tree(base, sha))
        return held[0]
    for rows, fields, tag in ((issues, ("comment",), ""), (excluded, ("reason", "reply"), "excluded ")):
        for x in rows:
            if not isinstance(x, dict):
                continue
            cb, unv = cite_problems(base, sha, x, fields, tree_of)
            bad.extend(f"{tag}{x.get('id')}: {w}" for w in cb)
            if unv:
                warn.append(f"{tag}{x.get('id')}: 산문 인용 {first_n(unv, 3)} 를 head/ 원문과 대조 못 함 — head/<path> 없음 · 대상 sha 트리(repo-root.txt · swarm-tree-<sha>)에서도 못 읽음(미검증)")
    return (VIOLATION if bad else OK), bad, warn, info


def self_test() -> int:
    passed = total = 0

    def case(name, ok, detail=""):
        nonlocal passed, total
        total += 1
        passed += bool(ok)
        print(f"{name}: {'PASS' if ok else 'FAIL'}" + ("" if ok else f" — {detail}"))

    SHA = "abc1234def5678"
    BSHA = "0123456789abcdef0123456789abcdef01234567"   # base-sha.txt — gather 가 base/ 를 뜬 커밋
    MERGED = {"inputs": {"claude": 2, "gpt": 1, "gptUnavailable": None, "evidenceChecked": True},
              "candidates": [{"id": "claude:C1", "source": "claude", "severity": "major"},
                             {"id": "claude:C2", "source": "claude", "severity": "minor", "origin": "pre-existing"},
                             {"id": "gpt:G1", "source": "gpt", "severity": "minor"}],
              "summary": {"candidatesIn": 3, "candidatesOut": 3}}
    ISSUE = {"id": "A1", "kind": "bug", "severity": "major", "origin": "regression", "covers": ["claude:C1"],
             "evidence": [f"src/a.swift:11-12@{SHA[:7]}"], "base_evidence": f"src/a.swift:11@{BSHA[:7]}", "repro": {"status": "code-determined", "how": "nil 경로"},
             "symptom_screen": "목록", "symptom_reach": "탭 → 목록", "suggestion": "guard 추가", "refute": "반박 실패 — 호출 1곳",
             "base_quote": "let items = load()", "chain": [{"step": "nil 이 넘어온다", "grade": "code"}, {"step": "guard 가 빈 배열을 돌려준다", "grade": "code"}],
             "severity_basis": {"kind": "output-change", "note": "목록이 빈다"},
             "comment": "nil 이면 목록이 비어 보입니다.\nguard 를 두면 좋겠습니다. 확인 부탁드립니다.",
             "sites": [{"path": "src/a.swift", "start": 11, "end": 12}]}
    BASE = {"verdict": "v", "target": {"kind": "pr", "ref": "pr-1", "sha": SHA}, "meta": {"base_sha": BSHA}, "candidates": ["merged.json"],
            "issues": [ISSUE],
            "excluded": [{"id": "claude:C2", "what": "원래 있던 문제", "code": "E4", "reason": "base 에도 같다"},
                         {"id": "gpt:G1", "what": "SDK 가정", "code": "E2", "reason": "SDK 내부 동작 가정"}]}
    with tempfile.TemporaryDirectory() as t:
        seq = [0]

        def run(review, merged=MERGED, threads=None, gpt_dir=False, extra=None, base_sha=BSHA, cli=False, trees=None, no_tier=False):
            seq[0] += 1
            d = pathlib.Path(t) / f"c{seq[0]}"
            d.mkdir()
            for rel, text in (trees or {}).items():   # {"head/src/a.swift": "…"} — gather 스냅샷 모양
                (d / rel).parent.mkdir(parents=True, exist_ok=True)
                (d / rel).write_text(text, encoding="utf-8")
            if not no_tier and not (d / "tier.txt").exists():   # 기본 Tier 0 — 새 Tier 의무가 켜지지 않는다 · tier 없음은 no_tier=True 로만
                (d / "tier.txt").write_text("TIER=0 (fixture)\n", encoding="utf-8")
            if base_sha is not None:
                (d / BASE_SHA_FILE).write_text(base_sha + "\n", encoding="utf-8")
            for name, obj in (extra or {}).items():
                (d / name).write_text(json.dumps(obj), encoding="utf-8")
            if merged is not None:
                (d / "merged.json").write_text(json.dumps(merged), encoding="utf-8")
            if threads is not None:
                (d / "existing-threads.json").write_text(json.dumps(threads), encoding="utf-8")
            if gpt_dir:
                (d / "gpt-independent").mkdir()
            if cli:   # 실제 CLI — 기본 경로(플래그 없이 review.json 폴더의 base-sha.txt)를 사용자가 부르는 꼴로 잰다
                (d / "review.json").write_text(json.dumps(review), encoding="utf-8")
                return subprocess.run([sys.executable, os.path.abspath(__file__), str(d / "review.json")],
                                      capture_output=True, text=True).returncode, [], [], {}
            return check_review(json.loads(json.dumps(review)), d)

        def mod(**kw):
            r = json.loads(json.dumps(BASE))
            for k, v in kw.items():
                r[k] = v
            return r

        def mi(**kw):
            i = json.loads(json.dumps(ISSUE))
            for k, v in kw.items():
                if v is None:
                    i.pop(k, None)
                else:
                    i[k] = v
            return mod(issues=[i])

        case("curated-ok", run(BASE)[0] == OK, run(BASE)[1])
        case("candidate-lost", run(mod(excluded=BASE["excluded"][:1]))[0] == VIOLATION)
        case("covers-dangling", run(mi(covers=["claude:C1", "claude:NOPE"]))[0] == VIOLATION)
        case("covers-double-owner", run(mod(excluded=BASE["excluded"] + [{"id": "B1", "what": "w", "code": "E3", "reason": "취향", "covers": ["claude:C1"]}]))[0] == VIOLATION)
        case("self-cover-not-double", run(mod(excluded=[{"id": "claude:C2", "what": "w", "code": "E4", "reason": "r", "covers": ["claude:C2"]},
                                                        BASE["excluded"][1]]))[0] == OK)
        case("covers-cycle", run(mod(excluded=[{"id": "claude:C2", "what": "w", "code": "E4", "reason": "r", "covers": ["gpt:G1"]},
                                               {"id": "B2", "what": "w", "code": "E3", "reason": "r", "covers": ["claude:C2"]}]))[0] == VIOLATION)
        case("evidence-missing", run(mi(evidence=None))[0] == VIOLATION)
        case("evidence-path-with-space", run(mi(evidence=["Sources/My View.swift:11@abc1234"]))[0] == OK)
        case("malformed-candidate-unrun", run(BASE, merged={"candidates": [{"id": "claude:C1", "severity": "major"}, None]})[0] == UNRUN)
        case("site-end-null-near-thread", run(mi(sites=[{"path": "src/a.swift", "start": 11, "end": None}]),
                                              threads={"status": "ok", "comments": [{"id": 77, "path": "src/a.swift", "line": 13}]})[0] == VIOLATION)
        case("evidence-sha-mismatch", run(mi(evidence=["src/a.swift:11@fff0000"]))[0] == VIOLATION)
        case("bug-needs-repro", run(mi(repro={"status": "not-reproduced", "how": "x"}))[0] == VIOLATION)
        case("bug-needs-symptom", run(mi(symptom_reach=None))[0] == VIOLATION)
        case("structure-needs-measure", run(mi(kind="structure", repro=None))[0] == VIOLATION)
        case("structure-with-measure-ok", run(mi(kind="structure", repro=None, measure="관례 4:1"))[0] == OK)
        # round 2 S10 — 판정 층 계약(F-053 · F-116 · F-090 · F-063 · F-037)
        case("f053-nm-missing", run(mi(kind="structure", repro=None, measure="형제와 다르다 — 중복 12줄"))[0] == VIOLATION)
        case("f116-chain-grade-caps-major", run(mi(chain=[{"step": ".startCheckout 재발화", "grade": "comment"}, {"step": "재호출", "grade": "code"}]))[0] == VIOLATION
             and run(mi(chain=None))[0] == VIOLATION and run(mi(severity="minor", chain=[{"step": "주석 근거", "grade": "comment"}]))[0] == OK)
        case("f090-severity-basis-missing", run(mi(severity_basis=None))[0] == VIOLATION)
        case("f090-path-only-not-major", run(mi(severity_basis={"kind": "path-only", "note": "경로만 있다"}))[0] == VIOLATION
             and run(mi(severity="minor", severity_basis={"kind": "path-only", "note": "경로만"}))[0] == OK)
        head = {"head/src/a.swift": "func rollStep() {}\nlet items = load()\n"}
        # 대상 저장소 — head/ 는 바뀐 파일(a.swift)만이고 sharedHelper 는 바뀌지 않은 util.swift 에 있다
        rd = tempfile.mkdtemp(prefix="ccw-repo-", dir=t)   # 바깥 임시 폴더와 함께 지워진다
        gx = lambda *a: subprocess.run(["git", "-C", rd, "-c", "user.email=t@t", "-c", "user.name=fixture-user", *a], capture_output=True, text=True)
        gx("init", "-q")
        os.makedirs(os.path.join(rd, "src"))
        for rel, body in (("src/a.swift", "func rollStep() {}\n"), ("src/util.swift", "func sharedHelper() {}\n")):
            with open(os.path.join(rd, rel), "w", encoding="utf-8") as fh:
                fh.write(body)
        gx("add", "-A")
        gx("commit", "-qm", "c")
        real = gx("rev-parse", "HEAD").stdout.strip()
        at = lambda r: json.loads(json.dumps(r).replace(SHA, real).replace("abc1234", real[:7]))   # 리뷰 대상 sha = 픽스처 커밋
        heads = dict(head, **{REPO_ROOT_FILE: rd + "\n"})
        case("f063-suggestion-symbol-missing", run(at(mi(suggestion="`rollOneStep()` 을 부른다")), trees=heads)[0] == VIOLATION)
        six = run(at(mi(suggestion=" ".join(f"`goneHelper{n}()`" for n in range(1, 7)))), trees=heads)
        case("absent-idents-over-five-count", six[0] == VIOLATION and any("goneHelper5 …외 1건 가 head/" in b for b in six[1]), six)
        case("f063-unchanged-file-helper-ok — 바뀌지 않은 파일의 도우미는 대상 sha 트리에서 찾는다",
             run(at(mi(suggestion="`sharedHelper()` 를 재사용한다")), trees=heads)[0] == OK)
        # 목록을 줄여 적는 자리마다 뺀 수가 남는다 — 앞부분만 보이면 고칠 사람이 나머지를 모른다(F-1383)
        void = pathlib.Path(tempfile.mkdtemp(prefix="ccw-void-", dir=t))
        said, nums = [], [str(n) for n in range(41, 47)]
        said += value_warns({"id": "1", "comment": " ".join(f"{n}pt" for n in nums)}, void)
        said += value_warns({"id": "1", "comment": " ".join(f"{n}pt" for n in nums), "valueSources": [{"token": n, "kind": "measured", "file": "none.log"} for n in nums]}, void)
        doc_rule_gap({"id": "1", "suggestion": "주석 문구를 바꾼다"}, {"docRule": {"rule": "r", "reason": "s", "stillValid": "src/A.swift:1 src/B.swift:1 src/C.swift:1 src/D.swift:1"}}, void, SHA, said)
        said += run(mi(suggestion=" ".join(f"`goneHelper{n}()`" for n in range(1, 6))), trees=head)[2]
        said += run(mi(comment="근거는 " + " · ".join(f"`src/N{n}.swift:3`" for n in range(1, 6)) + " 입니다. 확인 부탁드립니다."), trees=head)[2]
        want = ("44 …외 2건 의 출처 칸", "44(none.log) …외 2건 가 적은", "…외 2건 를 head/ · 대상", "goneHelper3 …외 2건 를 스냅샷", "…외 2건 를 head/ 원문")
        case("shortened-lists-say-how-many-left", all(any(w_ in x for x in said) for w_ in want), said)
        nr = run(mi(suggestion="`sharedHelper()` 를 재사용한다"), trees=head)
        case("f063-no-repo-unverified-not-violation — 저장소를 못 쓰면 위반이 아니라 미검증(경고로 드러낸다)",
             nr[0] == OK and "symbol_check" in nr[3] and any("미검증" in w for w in nr[2]), nr)
        case("f063-known-or-declared-ok", run(mi(suggestion="`rollStep()` 을 부른다"), trees=head)[0] == OK
             and run(mi(suggestion="`rollOneStep()` 을 새로 만든다", symbol_notes={"rollOneStep": "new"}), trees=head)[0] == OK)
        # 저장소를 갖춘 형태로 잰다 — 저장소가 없으면 없는 이름이 미검증으로 빠져 이 셀이 늘 통과한다
        lit = lambda s: run(at(mi(suggestion=s, suggestionVerdict={"by": "lead", "verdict": "unverifiable"})), trees=heads)[0]   # 타입 검사는 따로 잰다
        case("f063-literals-keywords-not-symbols — 문자열 · 주석 · 템플릿 · 지원 언어 키워드는 심볼이 아니다(Swift 지시어는 남긴다)",
             all(lit(s) == OK for s in ('```\nthrow new Error("Connection refused") // retry later\n```',
                                         '```\nif ok:\n    pass  # Connection refused\n```',
                                         '```\nconst m = `Connection ${id} refused`; rollStep()\n```',
                                         '```\nprotected abstract synchronized void rollStep();\n```',
                                         '```python\nok = True  #Connection refused\n```',
                                         '```ts\nconst s: string = ""; rollStep()\n```',
                                         '```kotlin\nclass A constructor() { fun go() = rollStep() }\n```',
                                         '```js\nrollStep(`${rollStep()} done`)\n```'))
             and lit('```\nthrow new Error("x"); rollOneStep()\n```') == VIOLATION
             and lit('```\n#selector(rollOneStep)\n```') == VIOLATION
             and lit('```js\nrollStep(`${missingHelper()}`)\n```') == VIOLATION)   # 템플릿 보간식은 실행되는 코드다
        nested = [lit('```js\nrollStep(`${rollStep({}) + missingHelper()}`)\n```'),
                  lit('```js\nrollStep(`${1 // c\r + missingHelper()\n}`)\n```'),        # 줄 주석은 CR 에서 끝난다(r3 ISSUE-005)
                  lit('```js\nrollStep() // c\rmissingHelper()\n```')]
        # 보간식 안 중첩 중괄호 뒤의 미지 함수도 대조한다(ISSUE-202622)
        case("r3-f063-template-nested-brace", nested == [VIOLATION] * 3, nested)
        strs = [lit('```js\nrollStep(`${"Connection refused"}`)\n```'), lit('```js\nrollStep(`${rollStep("a}b")} ok`)\n```')]
        # 보간식 안 문자열은 심볼이 아니다 · 그 안의 } 는 보간식을 닫지 않는다(ISSUE-202607)
        case("r3-f063-template-string-literal",
             strs == [OK, OK], strs)
        unread = [lit('```js\nrollStep(`${rollStep()`)\n```'),
                  lit('```js\nrollStep(`${/[}]/.test("}") ? missingHelper() : 0}`)\n```'),   # 정규식 리터럴(r3 ISSUE-004)
                  lit('```js\nrollStep(`${typeof /[}]/ + missingHelper()}`)\n```'),          # 키워드 뒤 정규식(r3 2차 ISSUE-003)
                  lit('```js\nconst re = /[//]/; rollStep(`${missingHelper()}`)\n```')]        # 바깥 정규식 리터럴 안 //(r3 4차 ISSUE-005)
        # 못 읽은 보간식은 미지 심볼이다(fail-open 아님)
        case("r3-unknown-final-comment-worthy",
             unread == [VIOLATION] * 4 and UNLEXED in code_idents('```js\nrollStep(`${rollStep()`)\n```')
             and UNLEXED in code_idents('```js\nconst re = /[//]/; const t = `${missingHelper()}`;\n```'), unread)
        # 흔한 나눗셈 · 경로 꼴은 못 읽음이 아니다 — 조건 괄호가 아닌 `)` 뒤 `/` 는 나눗셈 · 정규식은 JS 계열 펜스만 · 몸이 같은 줄에서
        # 닫히는 정규식은 렉심을 가리지 않는다(실사용 대조에서 펜스의 4분의 1이 못 읽음이던 회귀). 조건 괄호 뒤 정규식은 그대로 못 읽음
        divs = [lit('```swift\nlet w = (rollStep() - 1) / 2\n```'), lit('```kotlin\nval r = rollStep(rollStep) / 2\n```'),
                lit('```js\nconst h = (rollStep() - 1) / 2 // half\n```'), lit('```\n~/rollStep "rollStep"\n```'),
                lit('`~/rollStep "x"`'), lit('```ts\nconst m = /^a(?:b)?$/i; rollStep("x")\n```'),
                lit('```js\nconst re = /\\d+/; rollStep("x")\n```'), lit('```js\nconst re = /x*/g; rollStep("x")\n```')]   # 닫는 / 앞 연산자(r3 8.5 2차)
        case("r3-s1-division-and-paths-lexed",
             divs == [OK] * 8 and UNLEXED in code_idents('```js\nif (x) /[//]/.test(s); const t = `${missingHelper()}`;\n```'), divs)
        # 수정 전 트리(002df3b)의 옛 추출이 찾던 식별자 — 새 추출도 전부 찾는다(보간식 안 문자열을 심볼에서 뺀 고침은 위 셀이 잰다)
        before = {"```js\nrollStep(`${missingHelper()}`)\n```": {"missingHelper", "rollStep"},
                  "```\nconst m = `Connection ${id} refused`; rollStep()\n```": {"rollStep"},
                  "```js\nrollStep(`${rollStep()} done`)\n```": {"rollStep"},
                  "```js\nrollStep(`${wrap({}) + missingHelper()}`)\n```": {"rollStep", "wrap"}}
        lost = {k: sorted(v - code_idents(k)) for k, v in before.items() if not v <= code_idents(k)}
        case("r3-replaced-path-parity-comment-worthy", not lost, lost)
        js = lambda s: code_idents("```js\n" + s + "\n```")   # noqa: E731
        got = js('async function scan() { for await (const item of ["/"]) /[//]/.test(item) && missingHelper(item); } scan();')
        case("r3-s1-r6-012-for-await-paren", UNLEXED in got, sorted(got))   # `for await (…)` 뒤 / 는 정규식 — 그 안 // 를 주석으로 읽지 않는다
        got = [js("const pattern = /neverInRepo/; pattern.test(value);"), js("const pat = /abcdefXyz/gimsu; pat.test(value);"),
               js("const r = x++ / missingHelper() / 2;"), js("const r = total / count / scale;")]
        case("r3-s1-r6-014-regex-body-stripped",   # 확실한 정규식 시작 자리의 닫힌 본문 · 플래그는 식별자가 아니다 · 나눗셈 사이 식별자는 남는다
             got == [{"pattern", "test", "value"}, {"pat", "test", "value"}, {"missingHelper"}, {"total", "count", "scale"}], [sorted(x) for x in got])
        got = [js("const result = obj.return / missingHelper() / 2;"), js("const r = a?.typeof / missingHelper() / 2;")]
        case("r3-s1-r7-property-keyword-division",   # `.` 뒤 키워드 철자는 속성 이름 — 그 뒤 / 는 나눗셈이라 지우지 않는다(GPT check r7 P2)
             all("missingHelper" in x for x in got), [sorted(x) for x in got])
        case("f063-no-head-not-checked", run(mi(suggestion="`rollOneStep()` 을 부른다"))[0] == OK)
        case("f037-regression-without-base-quote", run(mi(base_quote=None))[0] == VIOLATION)
        rk = {"risk.json": {"risk": 0, "plugin_refs": {"SwiftUI Expert": ["state-management"]}, "runtime_axes": ["gesture"]}}
        case("f520-read-slot-required", run(BASE, extra=rk)[0] == VIOLATION
             and run(mod(pluginRefsRead=[{"plugin": "SwiftUI Expert", "refs": ["state-management"]}],
                         runtimeAxes=[{"axis": "gesture", "how": "probe", "note": "시뮬 드래그"}]), extra=rk)[0] == OK)
        case("f258-runtime-axes-decided", run(mod(pluginRefsRead=[{"plugin": "SwiftUI Expert", "refs": ["s"]}],
                                                  runtimeAxes=[{"axis": "gesture", "how": "none"}]), extra=rk)[0] == VIOLATION)
        based = {"head/src/a.swift": "x\n", "base/src/a.swift": "a\nb\nc\nd\ne\nf\ng\nh\ni\nj\nlet items = load()\n"}
        case("f037-base-quote-matches-base", run(BASE, trees=based)[0] == OK and run(mi(base_quote="let items = fetch()"), trees=based)[0] == VIOLATION)
        case("preexisting-not-comment", run(mi(origin="pre-existing"))[0] == VIOLATION)
        case("question-no-suggestion-ok", run(mi(kind="intent-question", repro=None, suggestion=None, comment="의도가 X 인지 여쭙습니다"))[0] == OK)
        case("needs-refute", run(mi(refute=None))[0] == VIOLATION)
        case("comment-too-long", run(mi(comment="1\n2\n3\n4\n5"))[0] == VIOLATION)
        case("comment-fence-not-counted", run(mi(comment="a\n```\nx\ny\nz\nw\n```\n부탁드립니다"))[0] == OK)
        r = run(mi(comment="첫 줄\n둘째 줄"))
        case("closing-tone-warn", r[0] == OK and len(r[2]) == 1, r)
        case("duplicate-is-not-comment", run(mi(duplicateOf="T9"))[0] == VIOLATION)
        th = {"status": "ok", "comments": [{"id": 77, "path": "src/a.swift", "line": 13}]}
        case("near-thread-needs-disposition", run(BASE, threads=th)[0] == VIOLATION)
        case("near-thread-distinct-ok", run(mi(distinctFrom=[{"thread": 77, "why": "다른 줄 다른 결함"}]), threads=th)[0] == OK)
        case("threads-unavailable-line", "status unavailable" in run(BASE, threads={"status": "unavailable", "reason": "gh 실패"})[3]["thread_line"])
        case("f910-bot-running-line", "봇 리뷰 진행 중 — 스레드 대조 불완전" in run(BASE, threads={"status": "ok", "comments": [], "botRunning": [
            {"author": "review-bot", "state": "code_review status=running"}]})[3]["bot_line"]
             and run(BASE, threads={"status": "ok", "comments": [], "botRunning": []})[3]["bot_line"] == "")
        case("e5-needs-duplicate-of", run(mod(excluded=[{"id": "claude:C2", "what": "w", "code": "E5", "reason": "r"}, BASE["excluded"][1]]))[0] == VIOLATION)
        case("e8-needs-refute", run(mod(excluded=[{"id": "claude:C2", "what": "w", "code": "E8", "reason": "r"}, BASE["excluded"][1]]))[0] == VIOLATION)
        case("bad-code", run(mod(excluded=[{"id": "claude:C2", "what": "w", "code": "E9", "reason": "r"}, BASE["excluded"][1]]))[0] == VIOLATION)
        case("no-target-unrun", run(mod(target=None))[0] == UNRUN)
        case("merged-missing-unrun", run(BASE, merged=None)[0] == UNRUN)
        case("evidence-path-with-newline", run(mi(evidence=["Sources/a\nb.swift:11@abc1234"]))[0] == OK)
        case("stale-gpt-dir-none-ok", run(mod(candidates=["syn.json"], gptPass="none"), merged=None, gpt_dir=True, extra={"syn.json": MERGED})[0] == OK)
        case("stale-gpt-dir-unknown-pass-unrun — 모르는 gptPass 는 밝히지 않은 것과 같다",
             run(mod(candidates=["syn.json"], gptPass="nope"), merged=None, gpt_dir=True, extra={"syn.json": MERGED})[0] == UNRUN)
        case("unknown-gpt-pass-refused — 폴더가 없어도 모르는 gptPass 는 거부한다(교차 판정 의무가 말없이 꺼지지 않는다)",
             run(mod(gptPass="nope"))[0] == VIOLATION and run(mod(gptPass="none"))[0] == OK)
        case("declared-independent-without-merged-unrun", run(mod(candidates=["syn.json"], gptPass="independent"), merged=None, extra={"syn.json": MERGED})[0] == UNRUN)
        case("stale-gpt-dir-undeclared-unrun", run(mod(candidates=["syn.json"]), merged=None, gpt_dir=True, extra={"syn.json": MERGED})[0] == UNRUN)
        case("gpt-ran-without-merged-unrun", run(mod(candidates=["syn.json"]), merged=None, gpt_dir=True)[0] == UNRUN)
        # F-764 · T1 · F-763 · F-767 · G3 · G4 · C-4 — 교차 판정 · swarm 커버리지 · 대안 판정 · 렌즈 전제 · 목표 구조 · 브리프 결속.
        # 완전한 Tier N 리뷰(ctx)를 양성 대조로 두고 셀마다 칸 하나만 바꿔 그 위반 문구를 본다(다른 위반 덕에 통과하지 않게)
        T2 = {"tier.txt": "TIER=2 (full)\n"}

        def xm(**kw):
            return dict(mi(**kw), gptPass="independent")

        r = run(xm(), trees=T2)
        case("f764-claude-only-needs-cross-model", r[0] == VIOLATION and any("crossModel" in b for b in r[1]), r[1])
        # 브리프 — 실제 review_brief.py check 를 swarm-tree-<40hex> 폴더로 돌려 만든다(해시가 관점 · 의도 글 바이트에 결속된다)
        swt = pathlib.Path(t) / ("swarm-tree-" + "5" * 40)
        (swt / "src").mkdir(parents=True)
        (swt / "src" / "a.swift").write_text("func rollStep() {}\n", encoding="utf-8")
        PERS = "## 요청 원문\nfixture 요청\n"
        TGT = "## 목표 구조\n- 새 화면 상태는 단일 저장소로 모은다 — 닻: `src/a.swift`\n"
        INTENT = "fixture 의도 글\n"

        def brief(pers, intent=None):
            """{상대 경로: 글} — 관점 · 의도 글 · 그 둘로 돌린 brief-check.json · 의도 글이 있으면 Workflow 반환의 inputEcho 도."""
            g = pathlib.Path(tempfile.mkdtemp(prefix="ccw-brief-", dir=t))
            (g / "p.md").write_text(pers, encoding="utf-8")
            argv = [sys.executable, os.path.join(SCRIPT_DIR, "review_brief.py"), "check", "--perspective", str(g / "p.md"),
                    "--tree", str(swt), "--out", str(g / "b.json")]
            if intent is not None:
                (g / "i.md").write_text(intent, encoding="utf-8")
                argv += ["--intent", str(g / "i.md")]
            subprocess.run(argv, capture_output=True)
            out = {"review-perspective.md": pers, review_brief.BRIEF_CHECK: (g / "b.json").read_text(encoding="utf-8") if (g / "b.json").is_file() else "",
                   "target.json": json.dumps({"root": "/r", "sha": "5" * 40})}   # gather 산출물 — 브리프가 필수면 대상 sha 대조가 필요하다(F-780 M5)
            if intent is not None:
                out.update({"intent-context.md": intent, "workflow-result.json": json.dumps({"inputEcho": {"intentContext": intent}}, ensure_ascii=False)})
            return out
        B2, BD, BN = brief(PERS, INTENT), brief(PERS + "\n" + TGT), brief(PERS)
        BR = brief(PERS + "\n" + TGT, TGT + "\n참고 노트: ~/notes/private.md\n")   # 의도 글에 저장소 밖 경로 → verdict reject(F-768)
        MG = dict(MERGED, groups=[{"group": n, "members": [c["id"]], "attribution": c["source"] + "_only"} for n, c in enumerate(MERGED["candidates"], 1)])
        MGG = dict(MERGED, groups=[{"group": 1, "members": ["claude:C1", "gpt:G1"], "attribution": "both"},
                                   {"group": 2, "members": ["claude:C2"], "attribution": "claude_only"}])   # claude:C1 이 GPT 후보와 한 그룹
        CM = {"verdict": "agree", "note": "반박 실패 — 호출 1곳", "source": {"file": "gpt-crossmodel-result.json", "targetId": "A1"}}
        SV = {"verdict": "ok", "by": "swarm", "note": "대안이 바꾸지 않아야 할 동작을 지킨다", "suggestionSha": suggestion_sha(ISSUE)}

        def xres(*pairs):   # peer-da 결과 — gpt_peer_review_schema challenges[]
            return json.dumps({"challenges": [{"target_issue_id": a, "action": b, "reason": "r", "compiler_verifiable": None, "ruleSource": None}
                                              for a, b in pairs]})

        def swarm(*titles, sha=SHA):   # Curate swarm 반환 — table[] 행 findings 제목 머리가 `<이슈 id>: upheld | refuted | blocked`
            return json.dumps({"mode": "verify", "table": [{"id": "S1", "status": "done", "sha": sha, "method": "read",
                                                              "findings": [{"title": x, "file": "src/a.swift", "severity": "minor", "detail": "d"} for x in titles]}],
                               "metrics": {}}, ensure_ascii=False)

        def patch(obj, kw):   # None 값은 칸을 지운다
            for k, v in (kw or {}).items():
                if v is None:
                    obj.pop(k, None)
                else:
                    obj[k] = v
            return obj

        def ctx(tier=2, gpt="independent", issue=None, review=None, files=None, drop=(), merged=MG):
            """완전한 Tier N 리뷰 — run(**ctx()) 는 위반 0. issue · review = 덮을 칸 · files = 덧붙이거나 덮을 파일 · drop = 뺄 파일."""
            rv = patch(dict(json.loads(json.dumps(BASE)), issues=[patch(dict(ISSUE, crossModel=CM, suggestionVerdict=SV), issue)], gptPass=gpt,
                            **({"curate": {"swarmFiles": ["curate/swarm-1.json"]}} if tier >= 2 else {})), review)
            trees = {"tier.txt": f"TIER={tier} (fixture)\n", "gpt-crossmodel-result.json": xres(("A1", "agree"))}
            if tier >= 2:
                trees.update(B2)
                trees["curate/swarm-1.json"] = swarm("A1: upheld — 반박 실패")
            trees.update(files or {})
            for k in drop:
                trees.pop(k, None)
            return {"review": rv, "trees": trees, "merged": merged}

        full = [run(**ctx(k)) for k in (1, 2, 3)]
        # 전부 제외한 Tier 2 리뷰 — include 이슈가 없으면 swarm 커버리지 · curate.swarmFiles 를 묻지 않는다
        full.append(run(**ctx(2, review={"issues": [], "curate": None, "excluded": BASE["excluded"] + [
            {"id": "claude:C1", "what": "도달 경로 미확인", "code": "E1", "reason": "호출 경로를 재지 못했다"}]})))
        case("cross-tier-complete-fixture-ok — Tier 1 · 2 · 3 의 완전한 리뷰(교차 판정 원본 · 대안 판정 · Tier ≥ 2 브리프 · echo · swarm)와 "
             "전부 제외한 Tier 2 리뷰(swarmFiles 없음)는 위반 0",
             all(x[0] == OK and not x[1] for x in full), [x[1] for x in full])
        r = run(**ctx())
        case("f764-agree-ok", r[0] == OK, r[1])
        r = run(**ctx(issue={"crossModel": None, "foundBy": ["claude", "gpt"]}, merged=MGG))
        case("f764-gpt-found-exempt", r[0] == OK, r[1])
        chal, cfile = dict(CM, verdict="challenge", note="과장"), {"gpt-crossmodel-result.json": xres(("A1", "challenge"))}
        r = run(**ctx(issue={"crossModel": chal}, files=cfile))
        ok_ = run(**ctx(issue={"crossModel": dict(chal, disposition="범위 축소")}, files=cfile))
        case("f764-challenge-needs-disposition", r[0] == VIOLATION and r[1] and all("disposition" in b for b in r[1]) and ok_[0] == OK, (r[1], ok_[1]))
        r = run(**ctx(issue={"crossModel": dict(CM, verdict="maybe")}))
        case("f764-unknown-verdict", r[0] == VIOLATION and r[1] and all("crossModel" in b for b in r[1]), r[1])
        got = [run(**ctx(issue={"crossModel": {"verdict": "unavailable", "note": n}}, drop=("gpt-crossmodel-result.json",)))
               for n in ("GPT-DECIDE skip reason=off-user", "사유:\nGPT-OFF: 인증 없음 — 격리 폴더를 만들지 않았다")]
        case("f764-unavailable-with-reason-ok", all(x[0] == OK for x in got), [x[1] for x in got])
        UN = {"crossModel": {"verdict": "unavailable", "note": "GPT-DECIDE skip reason=off-user"}}
        got = [run(**ctx(issue=UN)),
               run(**ctx(3, issue=UN, drop=("gpt-crossmodel-result.json",), files={"gpt-da-result.json": xres(("claude:C1", "reverse"))}))]
        case("f780-unavailable-but-judged — 결과 원본(peer-da · Tier 3 DA 둘 다)에 그 이슈 판정이 있는데 crossModel unavailable 이면 위반(F-780 M3)",
             all(x[0] == VIOLATION and any("unavailable 인데" in b for b in x[1]) for x in got), [x[1] for x in got])
        gf = "GATE-FAIL(12): GPT CLI 비정상 종료 — log: x"
        fl = {"gpt-independent/gpt-peer.wrapper.log": f"GPT-CHOICE model=m (config)\n{gf}\n", "gpt-independent/gpt-peer.audit.json": '{"exit": 12}'}
        down = dict(MG, inputs=dict(MG.get("inputs") or {}, gptUnavailable="exit 12 — 크레딧 소진"))
        pl, cf = {CROSS_LOG: gf + "\n"}, "GPT-CALL-FAIL(11): 등록되지 않은 종류"
        dated = dict(MG, inputs=dict(MG.get("inputs") or {}, gptUnavailable="2026-12-13 크레딧 소진"))
        got = [run(**ctx(issue={"crossModel": {"verdict": "unavailable", "note": n}}, drop=("gpt-crossmodel-result.json",), files=f, merged=m)) for n, f, m in
               ((gf, fl, down), ("INDEPENDENT FAIL(12) mode=review", fl, down), ("INDEPENDENT-FAIL(12): 격리 준비 실패", {}, down), (gf, pl, MG),
                (cf, {CROSS_LOG: cf + "\n"}, MG),
                (gf, {}, down), ("INDEPENDENT FAIL(16) mode=review", fl, down), ("GATE-FAIL(12): 지어낸 줄", fl, down), (gf, fl, MG), ("INDEPENDENT FAIL(12) mode=review", {}, dated))]
        case("f1244-gpt-failure-line-ok — 독립 패스 실패는 병합본이 GPT 불가로 적었을 때 래퍼 로그 줄 · 감사 exit · 병합본 사유 번호와 맞으면 받는다 · 교차 판정 실패는 그 호출의 "
             "래퍼 · 정문 로그 줄로 받는다 · 산출이 없거나 다른 줄 · 다른 exit · 앞 실행의 실패 기록(병합본은 GPT 성공) · 사유 속 날짜의 숫자는 위반",
             [x[0] for x in got] == [OK] * 5 + [VIOLATION] * 5, [x[1] for x in got])
        mixed = {"gpt-crossmodel-result.json": xres(("A1", "agree"), ("A1", "reverse"))}
        cross_da = {"gpt-da-result.json": xres(("A1", "challenge"))}
        got = [run(**ctx(files=mixed)), run(**ctx(files=cross_da)),
               run(**ctx(files=mixed, issue={"crossModel": dict(CM, disposition="reverse 근거 줄이 head 에 없어 agree 를 따랐다")}))]
        case("f780-conflicting-verdicts-need-disposition — 같은 이슈에 agree 와 reverse · challenge 가 함께면(한 원본 · 두 원본) 고른 쪽과 상관없이 "
             "disposition 필수 · 적으면 통과(F-780 m3)",
             got[0][0] == VIOLATION and got[1][0] == VIOLATION and all(any("엇갈린다" in b for b in x[1]) for x in got[:2]) and got[2][0] == OK,
             [x[:2] for x in got])
        other = dict(MG, inputs={"headTree": {"sha": "f" * 40}})
        r, ok_ = run(**ctx(merged=other)), run(**ctx(merged=dict(MG, inputs={"headTree": {"sha": SHA}})))
        case("f780-merged-head-tree-sha — 병합본이 대조한 head 트리 sha 가 리뷰 대상과 다르면 위반 · 같으면 통과(F-780 M7)",
             r[0] == VIOLATION and any("다시 병합" in b for b in r[1]) and ok_[0] == OK, (r[:2], ok_[:2]))
        r = run(**ctx(gpt="none", issue={"crossModel": None}))
        case("f764-none-path-exempt", r[0] == OK, r[1])
        r, t2 = run(xm(), no_tier=True), run(**ctx(issue={"crossModel": CM}))
        case("f764-no-tier-unrun — tier.txt 가 없으면 교차 판정 의무를 건너뛰고 통과하지 않는다(판정 불가 · abstain 구멍) · Tier 가 있으면 그대로 판정",
             r[0] == UNRUN and any("tier.txt" in b for b in r[1]) and t2[0] == OK, (r[:2], t2[:2]))
        # T1 — Tier 1 independent 도 GPT 가 찾지 않은 이슈는 교차 판정(peer-da)을 받는다
        r = run(**ctx(1, issue={"crossModel": None}))
        case("t1-tier1-crossmodel — Tier 1 independent 에서 교차 판정 없는 Claude 단독 이슈는 위반 · 판정이 있으면 통과",
             r[0] == VIOLATION and r[1] and all("crossModel" in b for b in r[1]) and run(**ctx(1))[0] == OK, r[1])
        np = run(**ctx(1, gpt="none", issue={"crossModel": None}))
        case("f764-none-path-tier1 — GPT 없이 돈 리뷰는 교차 판정을 묻지 않는다(같은 리뷰를 independent 로 밝히면 위반)",
             np[0] == OK and r[0] == VIOLATION, (np[1], r[1]))
        r = run(xm(), merged=MG, trees={"tier.txt": "TIER=0 (auto)\n"})
        r1 = run(xm(), merged=MG, trees={"tier.txt": "TIER=1 (light)\n"})
        case("tier0-unchanged — Tier 0 independent 리뷰는 crossModel · suggestionVerdict · swarm · 브리프 없이 지금처럼 통과(같은 리뷰가 Tier 1 이면 위반)",
             r[0] == OK and not r[1] and not r[2] and r1[0] == VIOLATION and any("crossModel" in b for b in r1[1])
             and any("suggestionVerdict" in b for b in r1[1]), (r, r1[1]))
        # 교차 판정의 원본 결속(F-764 · REV2-005)
        other = run(**ctx(files={"gpt-crossmodel-result.json": xres(("A1", "challenge"))}))
        gone = run(**ctx(drop=("gpt-crossmodel-result.json",)))
        absent = run(**ctx(files={"gpt-crossmodel-result.json": xres(("B9", "agree"))}))
        case("f764-result-file-mismatch — crossModel verdict 가 결과 파일 action 과 다르면 · 파일이 없으면 · 그 대상 판정이 없으면 위반",
             other[0] == VIOLATION and any("≠" in b and "challenge" in b for b in other[1]) and gone[0] == VIOLATION
             and any("challenges" in b for b in gone[1]) and absent[0] == VIOLATION and any("target_issue_id A1" in b for b in absent[1]),
             (other[1], gone[1], absent[1]))
        ab, afile = dict(CM, verdict="abstain", note="근거가 모자라 판정 보류"), {"gpt-crossmodel-result.json": xres(("A1", "abstain"))}
        r = run(**ctx(issue={"crossModel": dict(ab, disposition="질문으로 내린다")}, files=afile))
        nd = run(**ctx(issue={"crossModel": ab}, files=afile))
        case("f764-abstain-disposition — abstain 은 정본 판정이고 disposition 이 있으면 통과 · 없으면 위반",
             r[0] == OK and nd[0] == VIOLATION and any("abstain" in b and "disposition" in b for b in nd[1]), (r[1], nd[1]))
        r = run(**ctx(issue={"crossModel": None, "foundBy": ["claude", "gpt"]}))
        case("f764-foundby-forged — foundBy 에 gpt 를 적어도 병합본 귀속이 Claude 단독이면 교차 판정이 필요하다(병합본 귀속이 gpt 면 면제)",
             r[0] == VIOLATION and r[1] and all("crossModel" in b for b in r[1]) and run(**ctx(issue={"crossModel": None}, merged=MGG))[0] == OK, r[1])
        got = [run(**ctx(issue={"crossModel": dict(CM, note=" ")})), run(**ctx(issue={"crossModel": {"verdict": "unavailable", "note": ""}})),
               run(**ctx(issue={"crossModel": {"verdict": "unavailable", "note": "decide skip — 한도"}}))]
        case("f764-empty-note-violation — 빈 note · unavailable 의 빈 note · 도구 줄 없는 unavailable 사유는 위반",
             all(x[0] == VIOLATION for x in got) and any("note" in b for b in got[0][1]) and any("GPT-DECIDE" in b for b in got[2][1]), [x[1] for x in got])
        got = [run(**ctx(issue={"crossModel": dict(CM, source=s)})) for s in
               (None, {"file": "/tmp/gpt-crossmodel-result.json", "targetId": "A1"}, {"file": "../gpt-crossmodel-result.json", "targetId": "A1"},
                {"file": "gpt-crossmodel-result.json"})]
        case("f764-source-required — unavailable 밖 판정은 source{file(두 결과 파일 중 하나 · WORK_DIR 상대), targetId} 필수(없음 · 절대 · `..` · targetId 없음 위반)",
             all(x[0] == VIOLATION and any("source{file" in b for b in x[1]) for x in got), [x[1] for x in got])
        da = dict(CM, source={"file": "gpt-da-result.json", "targetId": "A1"})
        r = run(**ctx(3, issue={"crossModel": da}, files={"gpt-da-result.json": xres(("A1", "agree"))}, drop=("gpt-crossmodel-result.json",)))
        miss = run(**ctx(3, issue={"crossModel": da}))
        case("f764-source-batch-da — Tier 3 Challenge DA 결과(gpt-da-result.json)를 원본으로 가리켜도 된다(그 파일이 없으면 위반)",
             r[0] == OK and miss[0] == VIOLATION and any("gpt-da-result.json" in b for b in miss[1]), (r[1], miss[1]))
        r = run(**ctx(issue={"crossModel": dict(CM, source={"file": "gpt-crossmodel-result.json", "targetId": "B9"})},
                      files={"gpt-crossmodel-result.json": xres(("B9", "agree"), ("A1", "challenge"))}))
        case("crossmodel-other-card-reject — 결과 파일에 있어도 이 이슈 id · covers 밖 대상(다른 카드)의 판정 인용은 위반",
             r[0] == VIOLATION and any("B9" in b and "밖" in b for b in r[1]), r[1])

        def cov(tid):
            return run(**ctx(issue={"crossModel": dict(CM, source={"file": "gpt-crossmodel-result.json", "targetId": tid})},
                             files={"gpt-crossmodel-result.json": xres((tid, "agree"))}))
        r, no = cov("claude:C1"), cov("claude:C2")
        case("crossmodel-covers-ok — targetId 가 이 이슈의 covers 후보면 통과(covers 밖 후보면 위반)",
             r[0] == OK and no[0] == VIOLATION and any("claude:C2" in b for b in no[1]), (r[1], no[1]))
        # F-763 — 렌즈 전제 장부 · 판정 한계 보존(C-7)
        MP = dict(MG, unverifiedPremises=[{"lens": "arch", "claim": "호출 순서가 고정이다", "howToMeasure": "로그", "why": "w", "affects": ["A1"]},
                                          {"lens": "concurrency", "claim": "메인 스레드에서만 부른다", "howToMeasure": "단언", "why": "w", "affects": []}])
        P1 = {"lens": "arch", "claim": "호출 순서가 고정이다", "how": "measured", "note": "순서 로그로 쟀다"}
        P2 = {"lens": "concurrency", "claim": "메인 스레드에서만 부른다", "how": "unmeasured", "note": "재현 환경 없음",
              "disposition": "local", "why": "결론에 쓰지 않았다"}
        got = [run(BASE, merged=MP)[0], run(mod(premiseChecks=[P1]), merged=MP)[0], run(mod(premiseChecks=[P1, dict(P2, note=" ")]), merged=MP)[0],
               run(mod(premiseChecks=[P1, dict(P2, how="guessed")]), merged=MP)[0], run(mod(premiseChecks=[P1, dict(P2, lens="arch")]), merged=MP)[0],
               run(mod(premiseChecks=[P1, P2]), merged=MP)[0], run(BASE, merged=MG)[0]]
        case("f763-premise-checks-required — 병합본 렌즈 전제(lens, claim)마다 premiseChecks{how, note} — 없음 · 일부 · 빈 note · 모르는 how · 다른 렌즈는 위반",
             got == [VIOLATION] * 5 + [OK, OK], got)
        MA = dict(MG, axisCoverage=[{"axis": "naming", "status": "gap", "claude": [], "gpt": []}, {"axis": "placement", "status": "found", "claude": ["C1"], "gpt": []}])
        r = run(mod(axisCoverage=[]), merged=MA)
        got = [run(mod(axisCoverage=[{"axis": "naming", "status": "gap"}]), merged=MA)[0],
               run(mod(axisCoverage=[{"axis": "naming", "status": "gap"}, {"axis": "placement", "status": "found"}]), merged=MA)[0], run(BASE, merged=MA)[0]]
        case("f763-axis-rows-dropped-violation — review.json axisCoverage 가 병합본 행을 빼면(빈 배열 · 일부) 위반 · 전부 · 키 없음(render 가 병합본에서 읽는다)은 통과",
             r[0] == VIOLATION and any("axisCoverage" in b for b in r[1]) and got == [VIOLATION, OK, OK], (r[1], got))
        MG2 = dict(MG, axisCoverage=[{"axis": "placement", "status": "finding", "claude": [{"status": "finding"}], "gpt": [{"status": "gap"}]}])
        erased = run(mod(axisCoverage=[{"axis": "placement", "status": "finding"}]), merged=MG2)
        kept = run(mod(axisCoverage=MG2["axisCoverage"]), merged=MG2)
        case("f763-axis-gap-not-erased — 병합본에서 한 모델이 gap 인 축을 review.json 이 모델별 행 없이 판정한 축으로 줄이면 위반 · 그대로 두면 통과",
             erased[0] == VIOLATION and any("판정 안 한 축" in b for b in erased[1]) and kept[0] == OK, (erased[1], kept[1]))
        # F-764 · REV2-006 — swarm 커버리지(curate.swarmFiles 목록 파일 · 대상 sha 행만)

        def sw(*titles, sha=SHA, more=None, listed=None):
            files = dict({"curate/swarm-1.json": swarm(*titles, sha=sha)}, **(more or {}))
            return run(**ctx(files=files, review={"curate": {"swarmFiles": listed}} if listed is not None else None))
        r, none_ = sw("B9: upheld — 다른 카드"), run(**ctx(review={"curate": None}))
        case("f764-swarm-coverage — Tier 2 include 이슈에 이번 실행 swarm 의 `<id>: upheld` 가 없으면 위반(swarmFiles 없음도)",
             r[0] == VIOLATION and any("A1" in b and "upheld" in b for b in r[1]) and none_[0] == VIOLATION and any("swarmFiles" in b for b in none_[1]),
             (r[1], none_[1]))
        r = sw("A1: blocked — 재현 환경 없음")
        case("f764-swarm-blocked-not-included — swarm 판정이 blocked 뿐인 이슈는 include 금지", r[0] == VIOLATION and any("include 금지" in b for b in r[1]), r[1])
        r, nosha = sw("A1: upheld — 반박 실패", sha="fff0000aaaa1111"), sw("A1: upheld — 반박 실패", sha=None)
        case("f764-swarm-sha-mismatch — 대상 sha 가 아니거나 sha 없는 행의 upheld 는 세지 않는다(커버리지 위반)",
             all(x[0] == VIOLATION and any("A1" in b and "upheld" in b for b in x[1]) for x in (r, nosha)), (r[1], nosha[1]))
        r = sw("A1: upheld — 반박 실패", more={"curate/swarm-0.json": swarm("A1: refuted — 옛 실행의 반례")})
        stale = sw("B9: upheld — 다른 카드", more={"curate/swarm-0.json": swarm("A1: upheld — 옛 실행")})
        case("swarm-unlisted-old-ignored — curate.swarmFiles 밖 파일(옛 실행)은 세지 않는다 — 옛 refuted 는 상충이 아니고 옛 upheld 는 커버리지가 아니다",
             r[0] == OK and stale[0] == VIOLATION and any("A1" in b and "upheld" in b for b in stale[1]), (r[1], stale[1]))
        r, cov, conflict = sw("claude:C1: upheld — 반박 실패"), None, sw("A1: upheld — 반박 실패", "claude:C1: refuted — 반례")
        case("swarm-verdict-via-covers — 카드 id(covers 의 후보 id) 머리 판정도 그 이슈에 센다 · 이슈 id 판정과 섞이면 상충",
             r[0] == OK and conflict[0] == VIOLATION and any("상충" in b for b in conflict[1]), (r[1], conflict[1]))
        QI = {"kind": "intent-question", "suggestion": None, "comment": "의도가 X 인지 여쭙습니다"}
        q = run(**ctx(issue=QI, files={"curate/swarm-1.json": swarm("A1: blocked — 재현 환경 없음")}))
        qn = run(**ctx(issue=QI, files={"curate/swarm-1.json": swarm("B9: upheld — 다른 카드")}))
        qr = run(**ctx(issue=QI, files={"curate/swarm-1.json": swarm("A1: refuted — 반례 있음")}))
        case("swarm-question-scope — 질문(intent-question)은 upheld 를 묻지 않고 blocked 뿐도 받는다(SKILL Curate — 누락 · BLOCKED 카드 → 질문) · "
             "refuted 카드는 질문으로 돌려도 위반",
             not any("swarm" in b for b in q[1] + qn[1]) and any("refuted" in b and "include 금지" in b for b in qr[1]), (q[1], qn[1], qr[1]))
        g = run(**ctx(files={"tier.txt": "garbage\n"}))
        nt = run(**ctx(drop=("tier.txt",)), no_tier=True)
        case("tier-unreadable-unrun — tier.txt 가 없거나 못 읽으면 판정 불가(Tier 2 리뷰의 의무를 건너뛰고 통과하지 않는다 — abstain 구멍 · F-764)",
             g[0] == UNRUN and nt[0] == UNRUN and any("tier.txt" in b for b in nt[1]), (g[:2], nt[:2]))
        kw = ctx(tier=1, gpt=None, issue={"crossModel": None})
        imp, plain = run(**kw, gpt_dir=True), run(**kw)
        case("gptpass-implicit-independent — gptPass 선언이 없어도 gpt-independent/ 가 있으면 independent — 교차 판정 의무가 꺼지지 않는다",
             imp[0] == VIOLATION and any("crossModel" in b for b in imp[1]) and not any("crossModel" in b for b in plain[1]), (imp[1], plain[1]))
        orig_tf = tier_file

        def denied(_):
            raise PermissionError("denied")
        globals()["tier_file"] = denied
        try:
            pe = run(**ctx())
        finally:
            globals()["tier_file"] = orig_tf
        case("tier-read-error-unrun — tier.txt 를 읽다 OSError 면 판정 불가(exit 2 — traceback · exit 1 위반과 섞지 않는다)", pe[0] == UNRUN, pe[:2])
        r = sw("A1: refuted — 반례 있음")
        case("swarm-refuted-only-not-included — swarm 판정이 refuted 뿐인 이슈는 include 금지",
             r[0] == VIOLATION and any("refuted" in b and "include 금지" in b for b in r[1]), r[1])
        r = sw("A1: upheld — 반박 실패", "A1: refuted — 반례 있음")
        two = sw("A1: upheld — 반박 실패", more={"curate/swarm-2.json": swarm("A1: blocked — 못 읽음")}, listed=["curate/swarm-1.json", "curate/swarm-2.json"])
        case("swarm-conflict-violation — 같은 id 에 upheld 와 refuted · blocked 가 함께면(한 파일 · 두 목록 파일) 상충 위반",
             all(x[0] == VIOLATION and any("상충" in b for b in x[1]) for x in (r, two)), (r[1], two[1]))
        # F-767 — 게시 대안의 동작 판정(Tier ≥ 1)

        def sv(**kw):
            return run(**ctx(1, issue=kw))
        r, bad_by = sv(suggestionVerdict=None), sv(suggestionVerdict=dict(SV, by="someone"))
        case("f767-suggestion-verdict-required — Tier ≥ 1 에서 게시 대안이 있는 이슈는 suggestionVerdict{verdict, by, note, suggestionSha} 필수(모르는 by 위반)",
             r[0] == VIOLATION and any("suggestionVerdict" in b for b in r[1]) and bad_by[0] == VIOLATION and run(**ctx(1))[0] == OK, (r[1], bad_by[1]))
        r1c = run(**ctx(1, gpt="none", issue={"suggestionVerdict": None, "crossModel": None}))
        r2c = run(**ctx(2, gpt="none", issue={"suggestionVerdict": None}))
        case("f767-none-path — Tier 1 none 은 suggestionVerdict 를 묻지 않는다 · Tier 2 는 none 이어도 묻는다",
             not any("suggestionVerdict" in b for b in r1c[1]) and any("suggestionVerdict" in b for b in r2c[1]), (r1c[1], r2c[1]))
        chal = pathlib.Path(SCRIPT_DIR).parent / "gpt-skills" / "fz-challenger" / "SKILL.md"
        enum_line = next((ln for ln in (chal.read_text(encoding="utf-8").splitlines() if chal.is_file() else []) if "`action` (challenge verdict)" in ln), "")
        produced = set(re.findall(r"`(\w+)`", enum_line.split(":", 1)[-1]))
        case("cross-verdicts-cover-challenger-enum — challenger 역할 스킬이 내는 action 열거 ⊆ CROSS_VERDICTS(생산자 · 소비자 따로 적은 목록의 어긋남 · F-774)",
             len(produced) >= 5 and produced <= set(CROSS_VERDICTS), (sorted(produced), CROSS_VERDICTS, str(chal)))
        r = sv(suggestionVerdict=dict(SV, verdict="trap", note="주입 없는 호스트에서 크래시"))
        case("f767-trap-violation — trap 판정 대안은 위반(고치거나 뺀다)", r[0] == VIOLATION and any("trap" in b for b in r[1]), r[1])
        new = dict(ISSUE, suggestion="guard 와 빈 상태 표시를 추가")
        r = sv(suggestion=new["suggestion"])
        ok_ = sv(suggestion=new["suggestion"], suggestionVerdict=dict(SV, suggestionSha=suggestion_sha(new)))
        case("f767-sha-stale — 판정 뒤 suggestion 이 바뀌면 낡은 판정 위반(지금 sha 를 문구에 싣는다 · 다시 판정하면 통과)",
             r[0] == VIOLATION and any("낡았다" in b and suggestion_sha(new) in b for b in r[1]) and ok_[0] == OK, (r[1], ok_[1]))

        def fence(body):
            return f"nil 이면 목록이 비어 보입니다.\n```swift\n{body}\n```\n확인 부탁드립니다."
        f1 = dict(ISSUE, comment=fence("guard let items else { return }"))
        r = sv(comment=fence("guard let items else { return [] }"), suggestionVerdict=dict(SV, suggestionSha=suggestion_sha(f1)))
        ok_ = sv(comment=f1["comment"], suggestionVerdict=dict(SV, suggestionSha=suggestion_sha(f1)))
        case("f767-fence-change-stale — comment 코드 펜스 본문만 바뀌어도 낡은 판정 위반",
             r[0] == VIOLATION and any("낡았다" in b for b in r[1]) and ok_[0] == OK and suggestion_sha(f1) != suggestion_sha(ISSUE), (r[1], ok_[1]))
        a1 = dict(ISSUE, alternatives=[{"description": "캐시를 먼저 비운다"}])
        r = sv(alternatives=[{"description": "캐시를 나중에 비운다"}], suggestionVerdict=dict(SV, suggestionSha=suggestion_sha(a1)))
        ok_ = sv(alternatives=a1["alternatives"], suggestionVerdict=dict(SV, suggestionSha=suggestion_sha(a1)))
        case("f767-alternatives-change-stale — alternatives[].description 만 바뀌어도 낡은 판정 위반",
             r[0] == VIOLATION and any("낡았다" in b for b in r[1]) and ok_[0] == OK, (r[1], ok_[1]))
        # G3 · G4 — 목표 구조 선언(brief-check targetDeclared)일 때 structure · quality 이슈의 targetFit · conventionBasis
        TD = dict(BD, **{"tier.txt": "TIER=0 (auto)\n"})
        CB = {"basis": "target", "target": "3:0", "recent": "2:1", "legacy": "1:9"}

        def st(**kw):
            return run(mi(**dict({"kind": "structure", "repro": None, "measure": "관례 4:1", "severity": "suggestion"}, **kw)), trees=TD)
        r, ok_ = st(targetFit="follows", conventionBasis=CB), st(targetFit="deviates", conventionBasis=CB)
        case("g4-follows-violation — 목표 구조가 선언된 리뷰에서 목표를 따른 새 코드(targetFit follows)를 지적하면 위반(E3)",
             r[0] == VIOLATION and any("follows" in b for b in r[1]) and ok_[0] == OK, (r[1], ok_[1]))
        got = [st(targetFit="deviates", conventionBasis=CB, severity=s) for s in ("major", "minor")]
        case("g4-deviates-major-violation — 목표 이탈(deviates)은 severity suggestion 만(major · minor 위반)",
             all(x[0] == VIOLATION and any("deviates" in b and "suggestion" in b for b in x[1]) for x in got), [x[1] for x in got])
        nofit, bare_ = st(conventionBasis=CB), st()
        case("g4-deviates-suggestion-ok — deviates + suggestion + conventionBasis 는 통과(같은 이슈에 targetFit 이 없으면 위반)",
             ok_[0] == OK and nofit[0] == VIOLATION and any("targetFit(" in b for b in nofit[1]), (ok_[1], nofit[1]))
        got = [st(targetFit="deviates"), st(targetFit="deviates", conventionBasis=dict(CB, basis="legacy")),
               st(targetFit="deviates", conventionBasis=dict(CB, legacy="다수"))]
        case("g3-basis-required — 목표 선언 시 follows · deviates 는 conventionBasis{basis: target | recent, 목표 · 최근 · 레거시 N:M} 필수(없음 · 레거시 기준 · N:M 아님 위반)",
             all(x[0] == VIOLATION and any("conventionBasis" in b for b in x[1]) for x in got), [x[1] for x in got])
        off = dict(CB, recent="unavailable", note="review_brief: 판정 불가 — 얕은 이력(shallow) 저장소다 — 창 안 추가 파일을 다 볼 수 없다")
        TD[review_brief.RECENT_TSV + review_brief.UNRUN_SUFFIX] = off["note"] + "\n"   # recent 실패 표지(F-780 M3)
        got = [st(targetFit="deviates", conventionBasis=dict(CB, target="0:0")),
               st(targetFit="deviates", conventionBasis=dict(CB, basis="recent", target="0:0", recent="2:1"))]
        case("f780-basis-zero-sample — 기준 칸 표본이 0:0 이면 위반 · 기준이 아닌 칸의 0:0 은 사실 기록이라 통과(F-780 m7)",
             got[0][0] == VIOLATION and any("conventionBasis" in b for b in got[0][1]) and got[1][0] == OK, [x[:2] for x in got])
        r = st(targetFit="deviates", conventionBasis=off)
        case("g3-recent-unavailable-tool-line-ok — 최근 창을 못 재면(review_brief recent 판정 불가) basis target 일 때 recent unavailable + note 에 도구 줄 원문이면 통과",
             r[0] == OK, r[1])
        got = [st(targetFit="deviates", conventionBasis=dict(off, note="이력이 없어 못 셈")),
               st(targetFit="deviates", conventionBasis=dict(off, basis="recent")),
               st(targetFit="deviates", conventionBasis=dict(off, target="unavailable"))]
        case("g3-recent-unavailable-needs-line — recent unavailable 은 도구 줄 원문 없으면 · basis recent 면 · 목표 · 레거시 칸이면 위반",
             all(x[0] == VIOLATION and any("conventionBasis" in b for b in x[1]) for x in got), [x[1] for x in got])
        forged = st(targetFit="deviates", conventionBasis=dict(off, note="review_brief: 판정 불가 — 지어낸 사유"))
        del TD[review_brief.RECENT_TSV + review_brief.UNRUN_SUFFIX]
        nomark = st(targetFit="deviates", conventionBasis=off)
        case("f780-recent-unavailable-bound-to-marker — recent unavailable note 는 recent 실패 표지(.unrun) 줄과 같아야 한다 · 다른 줄 · 표지 없음은 위반(F-780 M3)",
             forged[0] == VIOLATION and any("표지 줄과 다르다" in b for b in forged[1]) and nomark[0] == VIOLATION and any("실패 표지)가 없다" in b for b in nomark[1]),
             (forged[1], nomark[1]))
        r = st(targetFit="n/a")
        case("g3-na-without-basis-ok — targetFit n/a(관례 · 선례에 기대지 않는 지적)는 conventionBasis 없이 통과(targetFit 이 없으면 위반)",
             r[0] == OK and bare_[0] == VIOLATION, (r[1], bare_[1]))
        plain = mi(kind="structure", repro=None, measure="관례 4:1")
        got = [run(plain)[0], run(plain, trees=dict(BN, **{"tier.txt": "TIER=0 (auto)\n"}))[0], run(plain, trees=TD)[0]]
        case("no-target-unchanged — 목표 구조 선언이 없으면(brief-check 없음 · targetDeclared false) structure 이슈는 새 칸 없이 지금처럼 통과(선언하면 위반)",
             got == [OK, OK, VIOLATION], got)
        stale = dict(TD, **{"review-perspective.md": BN["review-perspective.md"]})   # 재사용 폴더 — 옛 brief 는 선언 · 지금 관점 파일은 목표 절 없음
        r = run(plain, trees=stale)
        case("target-declared-from-current-perspective — 낡은 brief-check(targetDeclared true)가 남아도 지금 관점 파일에 목표 절이 없으면 새 칸을 묻지 않는다(GPT check P2)",
             r[0] == OK, r[:2])
        # C-4 · REV2-002 — 브리프 결속(brief_status · Tier ≥ 2 intent_echo_ok)
        r = run(BASE, trees=dict(BR, **{"tier.txt": "TIER=0 (auto)\n"}))
        ok_ = run(BASE, trees=dict(BD, **{"tier.txt": "TIER=0 (auto)\n"}))
        case("f768-brief-reject — brief-check verdict reject(의도 글에 저장소 밖 경로)인 목표 선언 리뷰는 위반 · ok 브리프는 통과",
             r[0] == VIOLATION and any("브리프 결속" in b and "reject" in b for b in r[1]) and ok_[0] == OK, (r[1], ok_[1]))
        got = [run(**ctx(files={"workflow-result.json": json.dumps({"inputEcho": {"intentContext": "다른 의도 글\n"}})})),
               run(**ctx(drop=("workflow-result.json",))), run(**ctx(drop=(review_brief.BRIEF_CHECK,)))]
        case("brief-tier2-intent-echo-violation — Tier 2 는 Workflow 가 받은 intentContext 가 intent-context.md 와 바이트로 같아야 한다(다름 · 반환 없음 위반) · "
             "brief-check 없음도 위반",
             all(x[0] == VIOLATION for x in got) and any("의도 글 결속" in b for b in got[0][1]) and any("의도 글 결속" in b for b in got[1][1])
             and any("브리프 결속" in b for b in got[2][1]), [x[1] for x in got])
        r = run(BASE, trees={"review-perspective.md": PERS}, no_tier=True)
        t0 = run(BASE, trees={"review-perspective.md": PERS, "tier.txt": "TIER=0 (auto)\n"})
        case("brief-tier-absent-unrun(원장 A5 고정 이름 brief-tier-unknown-warn — 2026-11-26 사용자 결정으로 WARN 에서 판정 불가로 바뀜) — tier.txt 가 없고 브리프 입력이 있으면 판정 불가(WARN 으로 통과하지 않는다) · Tier 0 을 읽으면 그대로 판정",
             r[0] == UNRUN and any("tier.txt" in b for b in r[1]) and t0[0] == OK, (r[:2], t0[:2]))
        # F-037 — regression 의 base 근거
        case("regression-without-base-evidence", run(mi(base_evidence=None))[0] == VIOLATION)
        case("regression-base-evidence-head-sha-rejected", run(mi(base_evidence=f"src/a.swift:11@{SHA[:7]}"))[0] == VIOLATION)
        case("regression-base-evidence-local-develop-rejected", run(mi(base_evidence="src/a.swift:11@feedfacecafe"))[0] == VIOLATION)
        r = run(BASE)
        case("regression-base-evidence-ok", r[0] == OK and not r[1], r[1])
        case("base-sha-default-review-dir", run(BASE, cli=True)[0] == OK and run(BASE, base_sha="feedfacecafe00", cli=True)[0] == VIOLATION)
        case("base-sha-missing-unrun", run(BASE, base_sha=None)[0] == UNRUN and run(mi(origin="improvement"), base_sha=None)[0] == OK)
        case("origin-outside-vocabulary-rejected", run(mi(origin="Regression"))[0] == VIOLATION and run(mi(origin="new-code"))[0] == VIOLATION)
        wrong = mi(base_evidence="src/a.swift:11@2222222")
        wrong["meta"] = {"base_sha": "2222222222222222"}
        case("meta-and-evidence-both-wrong-rejected", run(wrong)[0] == VIOLATION and run(wrong, cli=True)[0] == VIOLATION)
        # F-117 · F-517 — 강점이 못 막는 시나리오
        case("strength-gap-missing", run(mod(strengths=["범위가 맞다"]))[0] == VIOLATION)
        case("strength-gap-empty-uncovered", run(mod(strengths=["범위가 맞다"], strengthGaps=[{"claim": "범위가 맞다", "uncovered": " "}]))[0] == VIOLATION)
        r = run(mod(strengths=["범위가 맞다"], strengthGaps=[{"claim": "범위가 맞다", "uncovered": "동시 호출 경로는 이 PR 이 막지 않는다"}]))
        case("strength-gap-ok", r[0] == OK, r[1])
        case("strengths-string-array-kept", run(mod(strengths=[{"claim": "범위가 맞다"}], strengthGaps=[{"claim": "범위가 맞다", "uncovered": "u"}]))[0] == VIOLATION
             and r[0] == OK)
        # F-644 — 후보 원본의 premise-island 한정(review.json 에는 limits 가 없다)
        lim = json.loads(json.dumps(MERGED))
        lim["candidates"][0].update(effectiveSeverity="suggestion", severityCap="limits:premise-island",
                                    limits=[{"kind": "premise-island", "note": "런타임 순서를 재지 않았다"}])
        r = run(BASE, merged=lim)
        own = mod(issues=[{k: v for k, v in dict(ISSUE, id="claude:C1").items() if k != "covers"}])   # issue id 가 곧 후보 id
        ro = run(own, merged=lim)
        case("f644-premise-island-covered-rejected — 원본 limits 에 premise-island 가 붙은 후보를 covers · id 로 코멘트에 올리면 위반(issue id 지목)",
             r[0] == VIOLATION and any("A1" in b and "premise-island" in b for b in r[1]) and run(own)[0] == OK
             and ro[0] == VIOLATION and any("premise-island" in b for b in ro[1]) and run(BASE, merged=lim, cli=True)[0] == VIOLATION, (r[1], ro[1]))
        got = [run(mi(premiseCheck={"how": "measured", "note": "시뮬에서 순서 로그로 쟀다"}), merged=lim)[0],
               run(mi(premiseCheck={"how": "reasoned", "note": "코드로 추론"}), merged=lim)[0],
               run(mi(premiseCheck={"how": "measured", "note": " "}), merged=lim)[0],
               run(mod(issues=[], excluded=BASE["excluded"] + [{"id": "claude:C1", "what": "전제 미확인", "code": "E1", "reason": "도달 순서 미실측"}]),
                   merged=lim)[0],
               run(BASE)[0]]
        case("f644-premise-measured-or-excluded-ok — premiseCheck{how: measured, note} · E1 제외 · 한정 없는 후보는 통과(reasoned · 빈 note 는 위반)",
             got == [OK, VIOLATION, VIOLATION, OK, OK], got)
        # F-644 남은 축 — weak-evidence 한정도 같은 대상이다 · final-state-ok 한정은 대상이 아니다(음성 대조)
        wk = json.loads(json.dumps(MERGED))
        wk["candidates"][0].update(limits=[{"kind": "weak-evidence", "note": "한 줄 인용뿐"}])
        fs = json.loads(json.dumps(MERGED))
        fs["candidates"][0].update(limits=[{"kind": "final-state-ok", "note": "사용자가 보는 최종 화면은 같다"}])
        rw = run(BASE, merged=wk)
        got = [rw[0], run(own, merged=wk)[0],
               run(mi(premiseCheck={"how": "measured", "note": "근거 줄을 head 에서 다시 읽었다"}), merged=wk)[0],
               run(mi(premiseCheck={"how": "reasoned", "note": "코드로 추론"}), merged=wk)[0],
               run(mod(issues=[], excluded=BASE["excluded"] + [{"id": "claude:C1", "what": "근거 약함", "code": "E1", "reason": "근거 미확인"}]),
                   merged=wk)[0],
               run(BASE, merged=fs)[0]]
        case("f644-weak-evidence-needs-premise-check — weak-evidence 한정 후보도 covers · id 로 올리면 premiseCheck{how: measured} 없이는 위반"
             "(issue id · kind 지목) · measured · E1 제외는 통과 · final-state-ok 한정은 대상이 아니다",
             got == [VIOLATION, VIOLATION, OK, VIOLATION, OK, OK] and any("A1" in b and "weak-evidence" in b for b in rw[1]), (got, rw[1]))
        # F-645 — 산문 속 `path:line` 인용을 head/ 원문과 대조(그 줄이 있는가 · citeExpect 토큰이 그 줄에 있는가)
        hd = {"head/src/a.swift": "func rollStep() {}\nlet items = load()\n"}
        cm = lambda c, ce=None: mi(comment=c + " 확인 부탁드립니다.", **({"citeExpect": ce} if ce is not None else {}))   # noqa: E731
        r = run(cm("src/a.swift:9 의 nil 경로"), trees=hd)
        case("f645-cite-beyond-eof — 파일 길이를 넘는 줄 인용은 위반(그 path:line 을 적는다)",
             r[0] == VIOLATION and any("src/a.swift:9" in b for b in r[1]), r[1])
        r = run(cm("src/a.swift:1 `load()` 가 nil 이면", {"src/a.swift:1": "load()"}), trees=hd)
        case("f645-cite-expect-off-line — citeExpect 토큰이 그 줄에 없으면 위반(인용은 :2 에 있다)",
             r[0] == VIOLATION and any("src/a.swift:1" in b and "load()" in b for b in r[1]), r[1])
        e5 = lambda reply, reason="같은 스레드 — 비율 4:1 · 10:30 기록": mod(excluded=[   # noqa: E731
            {"id": "claude:C2", "what": "w", "code": "E5", "reason": reason, "duplicateOf": 77, "reply": reply}, BASE["excluded"][1]])
        r = run(e5("src/a.swift:12 에서 이미 다뤘습니다."), trees=hd)
        got = [run(cm("src/a.swift:2 `load()` 가 nil 이면", {"src/a.swift:2": "load()"}), trees=hd)[0],
               run(cm("src/a.swift:1-2 구간의 `load()`", {"src/a.swift:1-2": "load()"}), trees=hd)[0],
               run(e5("src/a.swift:2 에서 이미 다뤘습니다."), trees=hd)[0],
               run(cm("src/a.swift:2 인용", {"a.swift:2": "load()"}), trees=hd)[0],
               run(mod(excluded=[dict(BASE["excluded"][0], reason="base src/a.swift:40 에도 같다"), BASE["excluded"][1]]), trees=hd)[0],
               run(mod(excluded=[dict(BASE["excluded"][0], reason=f"base src/a.swift:40@{BSHA[:7]} 에도 같다"), BASE["excluded"][1]]), trees=hd)[0]]
        miss = run(cm("src/other.swift:40 의 호출부"), trees=hd)
        # 차례: 바른 줄 · 구간 · 비율 4:1 · 시각 10:30 이 든 reason 과 바른 reply · 산문에 없는 citeExpect 키 · @sha 없는 reason 인용(head 기준) ·
        #       다른 커밋 @sha 인용(대조하지 않는다)
        case("f645-cite-reply-reason-and-ok-cites — E5 reply · reason 인용도 대조 · 바른 인용 · 구간 · 비율 · 시각 · 다른 커밋 @sha 는 통과 · 산문에 없는 citeExpect 키는 위반",
             r[0] == VIOLATION and any("excluded claude:C2" in b and "src/a.swift:12" in b for b in r[1])
             and got == [OK, OK, OK, VIOLATION, VIOLATION, OK], (r[1], got))
        r = run(cm(f"base src/a.swift:40@{BSHA[:7]} 과 head src/a.swift:40 의 호출부"), trees=hd)
        case("f645-cite-base-then-head-same-line — 다른 커밋 인용 뒤 같은 path:line 의 head 인용도 대조한다(GPT check 8.5 P2)",
             r[0] == VIOLATION and any("src/a.swift:40" in b for b in r[1]), r[1])
        case("f645-cite-unverifiable-warn — head/ 에 없는 파일 인용은 위반이 아니라 미검증 경고",
             miss[0] == OK and any("src/other.swift:40" in w and "미검증" in w for w in miss[2]), miss)
        hp = {"head/Sources/UIView+Layout.swift": "import UIKit\nlet items = load()\n"}
        r = run(cm("Sources/UIView+Layout.swift:42 의 호출부"), trees=hp)
        ok_ = run(cm("Sources/UIView+Layout.swift:2 의 호출부", {"Sources/UIView+Layout.swift:2": "load()"}), trees=hp)
        case("f645-cite-plus-path — `+` 가 든 경로(ObjC 카테고리 꼴)를 통째로 잡는다(뒷조각만 잡아 미검증으로 빠지지 않는다)",
             r[0] == VIOLATION and any("Sources/UIView+Layout.swift:42" in b for b in r[1]) and ok_[0] == OK and not ok_[2], (r[1], ok_))
        # F-645 남은 축 — 구간이 전부 빈 줄 · 주석 표지만 있는 줄이면 위반(엔트리 :397 빈 doc 줄을 E5 reply 로 인용한 꼴).
        # 줄: 1 import · 2 `///` · 3 `/// 문장`(엔트리가 바르게 고친 :398 꼴) · 4 빈 줄 · 5 `//` · 6 `#if DEBUG` · 7 `# ` · 8 코드
        hc = {"head/src/b.swift": "import UIKit\n///\n/// 펼친 전체화면은 패널을 옆에 붙이지 않는다\n\n//\n#if DEBUG\n# \nlet x = 1\n"}
        e5b = lambda reply: mod(excluded=[   # noqa: E731
            {"id": "claude:C2", "what": "w", "code": "E5", "reason": "같은 스레드", "duplicateOf": 77, "reply": reply}, BASE["excluded"][1]])
        rb = run(e5b("src/b.swift:2 에서 이미 다뤘습니다."), trees=hc)
        got = [run(e5b("src/b.swift:3 에서 이미 다뤘습니다."), trees=hc)[0],
               run(cm("src/b.swift:4-5 구간"), trees=hc)[0],
               run(cm("src/b.swift:7 인용"), trees=hc)[0],
               run(cm("src/b.swift:6 의 분기"), trees=hc)[0],
               run(cm("src/b.swift:4-8 구간"), trees=hc)[0],
               run(cm("src/b.swift:2 의 표지", {"src/b.swift:2": "///"}), trees=hc)[0]]
        # 차례: 글이 있는 doc 줄 · 빈 줄 + `//` · `# ` 만 · `#if` 지시어 · 코드에 닿는 구간 · citeExpect 토큰이 맞아도 표지뿐인 줄은 위반
        case("f645-cite-empty-or-marker-only-line — 구간이 전부 빈 줄 · 주석 표지만(`///` `//` `#`) 있는 줄이면 위반(E5 reply :397 꼴) · "
             "글이 있는 doc 줄 · `#if` · 코드에 닿는 구간은 통과",
             rb[0] == VIOLATION and any("excluded claude:C2" in b and "src/b.swift:2" in b and "빈 줄" in b for b in rb[1])
             and got == [OK, VIOLATION, VIOLATION, OK, OK, VIOLATION], (rb[1], got))
        # F-900 — head/ 는 바뀐 파일뿐이다 · 이웃 파일 인용은 대상 sha 트리(repo-root.txt · swarm-tree-<sha>)에서 읽어 줄 · citeExpect 를 판정한다
        nb = lambda c, ce=None, tr=heads: run(at(cm(c, ce)), trees=tr)   # noqa: E731
        got = [nb("src/util.swift:1 의 공용 도우미", {"src/util.swift:1": "sharedHelper"}), nb("src/util.swift:1 의 공용 도우미", {"src/util.swift:1": "missingHelper"}),
               nb("src/util.swift:5 의 공용 도우미"), nb("src/util.swift:5 의 공용 도우미", tr=head),
               nb("src/util.swift:5 의 공용 도우미", tr=dict(head, **{f"swarm-tree-{real}/src/util.swift": "func sharedHelper() {}\n"}))]
        case("f900-neighbor-cite-from-sha-tree — head/ 에 없는 이웃 파일 인용은 대상 sha 트리(repo-root.txt 저장소 · swarm-tree-<sha>)에서 줄 · citeExpect 를 "
             "판정한다(맞으면 통과 · 토큰 없음 · 줄 없음은 위반) · 트리가 없으면 예전처럼 미검증 경고",
             [g[0] for g in got] == [OK, VIOLATION, VIOLATION, OK, VIOLATION] and not any("미검증" in w for w in got[0][2])
             and any("src/util.swift:5" in w and "미검증" in w for w in got[3][2]), [(g[0], g[1][:1], g[2][:1]) for g in got])
        # F-796 — peer-da 프롬프트에 Lead 발견 id(C1)를 적어 돌아온 판정 — covers 의 claude 후보(claude:C1)에서 접두를 뗀 id 로 받는다
        al = dict(CM, source={"file": "gpt-crossmodel-result.json", "targetId": "C1"})
        xc = {"gpt-crossmodel-result.json": xres(("C1", "agree"))}
        got = [run(**ctx(1, issue={"crossModel": al}, files=xc)),
               run(**ctx(1, issue={"crossModel": al}, files=xc, review={"excluded": BASE["excluded"] + [{"id": "C1", "what": "w", "code": "E3", "reason": "취향"}]})),
               run(**ctx(1, issue={"crossModel": {"verdict": "unavailable", "note": "GPT-DECIDE skip reason=off-user"}}, files=xc))]
        case("f796-crossmodel-prefixless-target — targetId 가 covers claude 후보의 접두 뗀 id 면 통과 · 그 id 가 다른 카드 id 면 위반(REV2-005) · "
             "뗀 id 로 판정이 있는데 unavailable 이면 위반(F-780)",
             [g[0] for g in got] == [OK, VIOLATION, VIOLATION] and any("targetId C1" in b for b in got[1][1]) and any("unavailable" in b for b in got[2][1]),
             [g[1] for g in got])
        # F-1448 — GPT 카드도 접두를 뗀 id 로 결속한다. 두 카드가 다투는 id 는 어느 쪽도 받지 않는다
        gl = lambda tid_, ex: run(**ctx(1, issue={"id": "gpt:G1", "covers": ["claude:C1"], "crossModel": dict(CM, source={"file": "gpt-crossmodel-result.json", "targetId": tid_}),   # noqa: E731
                                              "suggestionVerdict": dict(SV, by="lead")}, files={"gpt-crossmodel-result.json": xres((tid_, "agree"))}, review={"excluded": BASE["excluded"][:1] + ex},
                                        merged=dict(MERGED, groups=[], candidates=[dict(c, suggestion="hide the ad view") if c["id"] == "gpt:G1" else c for c in MERGED["candidates"]])))
        got = [gl("G1", []), gl("gpt:G1", []), gl("G1", [{"id": "G1", "what": "w", "code": "E3", "reason": "취향"}]), gl("G9", [])]
        case("f1448-gpt-alias — GPT 가 찾은 카드의 고친 대안이 접두를 뗀 id 의 판정과 묶인다 · 그 id 를 다른 카드가 쓰면 묶이지 않는다",
             [g[0] for g in got] == [OK, OK, VIOLATION, VIOLATION], [g[1] for g in got])
        own = lambda *cards: [target_ids(c, card_owners({"excluded": list(cards[1:])}, [cards[0]])) for c in cards]   # noqa: E731
        got = [own({"id": "claude:7"}, {"id": "gpt:7"}), own({"id": "claude:7"}, {"id": "gpt:7"}, {"id": "X", "covers": ["claude:7"]}), own({"id": "A", "covers": ["claude:7", "gpt:7"]}), own({"id": "claude:7"}, {"id": "7"})]
        case("f1448-alias-contested — 두 카드가 같은 뗀 id 를 다투면 어느 쪽도 받지 않는다 · 한 카드가 둘 다 묶었으면 받는다 · 글자 그대로의 주인이 먼저다",
             got == [[["claude:7"], ["gpt:7"]], [["claude:7"], ["gpt:7"], ["X", "claude:7"]], [["A", "claude:7", "gpt:7", "7"]], [["claude:7"], ["7"]]], got)
        # F-1438 — 제외한 후보를 겨눈 이의
        def exo(target, act, tier=1, gpt="independent", rows=None, deep=False, also=(), **row):
            both = {"gpt-crossmodel-result.json": xres(("A1", "agree"), *also), "gpt-da-result.json": xres((target, act))}
            return run(**ctx(tier, gpt, files=both if deep else {"gpt-crossmodel-result.json": xres(("A1", "agree"), (target, act))},
                             review={"excluded": rows or [dict(BASE["excluded"][0], **row), BASE["excluded"][1]]}))
        two = [dict(BASE["excluded"][0], id="claude:7", covers=["claude:C2"]), dict(BASE["excluded"][1], id="gpt:7", covers=["gpt:G1"])]
        got = [exo("claude:C2", "challenge"), exo("C2", "reverse"), exo("C2", "challenge", tier=0), exo("C2", "challenge", disposition="주장 1 틀림 — 코드 근거"), exo("C2", "supplement"),
               exo("C2", "challenge", gpt="none"), exo("7", "challenge", rows=two), exo("claude:7", "challenge", rows=two), exo("claude:7", "challenge", rows=[dict(two[0], disposition="답"), two[1]]),
               exo("C2", "challenge", deep=True), exo("C2", "challenge", deep=True, disposition="주장 1 맞음"),
               exo("C2", "reverse", deep=True, also=[("C2", "challenge")])]
        got += [exo("C2", "reverse", deep=True, also=[("C2", "challenge")], disposition=d) for d in ("주장 1 맞음", "[2] 못 쟀다", "[1] · [2] 틀리다", "[1] 맞다 · [2] 틀리다", "[2] 틀리다. [1] 맞다", "[1] ___ [2] 틀리다")]
        got += [exo("C2", "challenge", disposition=d) for d in ("---", "[1]", "[1] 맞다")]
        case("f1438-excluded-dispose — 제외한 후보에 challenge · reverse 가 있으면 Tier 와 상관없이 disposition 이 있어야 한다 · 다투는 id 를 겨눈 이의는 id 부터 고친다 · GPT 를 쓰지 않은 리뷰는 묻지 않는다 · 깊은 실행의 결과 파일도 본다 · 두 파일이 같은 후보를 겨누면 번호마다 답이 있어야 한다 · 부호만 적은 답은 답이 아니다",
             [g[0] for g in got] == [VIOLATION, VIOLATION, VIOLATION, OK, OK, OK, VIOLATION, VIOLATION, OK, VIOLATION, OK, VIOLATION, *[VIOLATION] * 3, OK, OK, *[VIOLATION] * 3, OK]
             and "gpt-da-result.json" in got[9][1][0] and "[1] gpt-crossmodel-result.json 의 challenge → C2 · [2] gpt-da-result.json 의 reverse → C2" in got[11][1][0] and "[1]" in got[13][1][0] and "[2] gpt-da" not in got[13][1][0] and all("F-1438" in b for g in (got[0], got[1], got[2], got[7]) for b in g[1]) and all("target_issue_id" in b and "gpt-crossmodel-result.json 의 challenge" in b for b in got[6][1]), [g[:2] for g in got])
        # F-899 — GPT 가 찾은 카드(claude:C1 이 gpt:G1 과 한 그룹)의 게시 대안이 GPT 원문과 다르면 by: lead 자기 확인을 받지 않는다
        gs = lambda s: dict(MGG, candidates=[dict(c, **({"suggestion": s} if c["id"] == "gpt:G1" and s is not None else {})) for c in MERGED["candidates"]])   # noqa: E731
        lead = dict(SV, by="lead")
        ch, chf = dict(CM, verdict="challenge", note="과장"), {"gpt-crossmodel-result.json": xres(("A1", "challenge"))}
        got = [run(**ctx(1, issue={"crossModel": None, "suggestionVerdict": lead}, merged=gs("guard 추가 — nil 이면 빈 배열"))),
               run(**ctx(1, issue={"crossModel": None, "suggestionVerdict": lead}, merged=gs("hide the ad view"))),
               run(**ctx(1, issue={"crossModel": None}, merged=gs("hide the ad view"))),
               run(**ctx(1, issue={"suggestionVerdict": lead}, merged=gs("hide the ad view"))),
               run(**ctx(1, issue={"crossModel": None, "suggestionVerdict": lead}, merged=gs(None))),
               run(**ctx(1, issue={"crossModel": ch, "suggestionVerdict": lead}, files=chf, merged=gs("hide the ad view"))),
               run(**ctx(1, issue={"crossModel": dict(ch, disposition="반박 근거를 실측해 대안을 고쳤다"), "suggestionVerdict": lead}, files=chf,
                         merged=gs("hide the ad view")))]
        case("f899-gpt-card-lead-alternative — GPT 발견 카드의 게시 대안이 GPT 원문 조각이면 by: lead 통과 · 다르면 위반 · by: swarm · "
             "crossModel(peer-da 결과 결속 · challenge 는 disposition 도)이면 통과 · 원문 칸 없는 옛 병합본은 WARN",
             [g[0] for g in got] == [OK, VIOLATION, OK, OK, OK, VIOLATION, OK] and any("GPT 원문" in b for b in got[1][1])
             and any("옛 병합본" in w for w in got[4][2]) and any("GPT 원문" in b for b in got[5][1]),
             [(g[0], g[1][:1], g[2][:1]) for g in got])
        # F-1000 — E5 duplicateOf 는 렌더러와 같은 tid 로 접어 스레드(답글 포함) id 와 대조한다
        TH = {"status": "ok", "comments": [{"id": 4886195088, "path": "src/z.swift", "line": 5}, {"id": 77, "path": "src/z.swift", "line": 40},
                                           {"id": 78, "in_reply_to_id": 77, "path": "src/z.swift", "line": 40}]}
        dup = lambda v: mod(excluded=[{"id": "claude:C2", "what": "w", "code": "E5", "reason": "같은 스레드", "duplicateOf": v},   # noqa: E731
                                      BASE["excluded"][1]])
        r = run(dup("coderabbitai inline 4886195088 (같은 지적)"), threads=TH)
        case("f1000-e5-free-text-violation", r[0] == VIOLATION and any("F-1000" in b for b in r[1]), r[1])
        r = run(dup(4886195088), threads=TH)
        case("f1000-e5-bare-id-pass", r[0] == OK, r[1])
        r = run(dup(99), threads=TH)
        case("f1000-e5-unknown-id-violation", r[0] == VIOLATION and any("F-1000" in b for b in r[1]), r[1])
        got = [run(dup(v), threads=TH)[:2] for v in ("#0077", 78, "77", 77.0)]   # '#' · 앞 0 · 답글 id · 문자열 · 실수
        case("f1000-e5-normalized-id-pass", all(g[0] == OK for g in got), got)
        # 렌더러 tid 는 모듈 수준 하나 — prethread_info 가 지역 정의 없이 그 이름을 부르고, 검사기도 같은 함수를 부른다
        co = render_review.prethread_info.__code__
        nested = [c.co_name for c in co.co_consts if hasattr(c, "co_name")]
        saved = render_review.tid
        try:
            render_review.tid = lambda v: "same"   # 모든 표기를 한 값으로 — 검사기가 이 함수를 부르면 99 도 통과한다
            r = run(dup(99), threads=TH)
        finally:
            render_review.tid = saved
        case("f1000-tid-shared-module-level", "tid" not in nested and "tid" in co.co_names and r[0] == OK, (nested, r[1]))
        # F-1442 — 리뷰 본문 · 대화 댓글에만 있는 지적도 중복으로 적는다. id 꼴은 공개 저장소 응답에서 옮기고 값은 지어냈다
        TB = {**TH, "reviews": [{"id": "PRR_fixtureA", "author": "bot", "body": "Outside diff"}], "conversation": [{"id": "IC_fixtureB", "author": "bot"}]}
        got = [run(dup(v), threads=x)[:2] for v, x in (("PRR_fixtureA", TB), ("IC_fixtureB", TB), ("PRR_none", TB), ("PRR_fixtureA", TH), (77, TH))]
        d = dup("PRR_fixtureA")
        d["excluded"][0]["reply"] = "이미 다룬 내용입니다."
        got.append(run(d, threads=TB)[:2])
        case("f1442-body-id — 본문 · 대화 댓글의 id 를 받는다 · 없는 id 와 id 없는 옛 파일은 위반 · 본문 id 에 reply 를 붙이면 위반",
             [g[0] for g in got] == [OK, OK, VIOLATION, VIOLATION, OK, VIOLATION] and "reply" in got[5][1][0], got)
        # F-1003 — measure N:M 의 센 방법 · 미계수 표지
        sq = lambda m: mi(kind="structure", repro=None, measure=m)   # noqa: E731
        r = run(sq("관례 3:8"))
        case("f1003-nm-no-method-warn", r[0] == OK and any("F-1003" in w for w in r[2]), r[2])
        got = [run(sq(m))[:3] for m in ("관례 3:8 — `rg -c 'Font.custom' Sources/` 로 셈", "관례 3:8 — Sources/Views/ 전수")]
        case("f1003-nm-with-method-pass", all(g[0] == OK and not any("F-1003" in w for w in g[2]) for g in got), got)
        got = [run(sq(m))[:2] for m in ("관례 3:8 — 8 은 나머지(`rg` 결과)", "관례 3:8 — 하나씩 분류하지는 않았다 · `rg`")]
        case("f1003-uncounted-marker-violation", all(g[0] == VIOLATION and any("F-1003" in b for b in g[1]) for g in got), got)
        # F-1004 — axis 는 렌더러의 AXES 한 곳에서 읽는다(복제한 배열이면 원본을 바꿔도 판정이 안 따라온다)
        r = run(mi(axis="idiom"))
        case("f1004-craft-axis-violation", r[0] == VIOLATION and any("F-1004" in b for b in r[1]), r[1])
        r = run(mi(axis="structure"))
        case("f1004-enum-axis-pass", r[0] == OK, r[1])
        saved = render_review.AXES
        try:
            render_review.AXES = saved + ("idiom",)
            r = run(mi(axis="idiom"))
        finally:
            render_review.AXES = saved
        case("f1004-axes-follow-source", r[0] == OK, r[1])

        # 제외 사유 · 주장 범위 · 스레드 시점 · 대안 문구 — 번호마다 걸려야 하는 견본과 조용해야 하는 견본을 한 칸에 둔다
        ex = lambda **kw: dict({"id": "claude:C1", "what": "w"}, **kw)   # noqa: E731
        PATCH = ("diff --git a/src/a.swift b/src/a.swift\n--- a/src/a.swift\n+++ b/src/a.swift\n@@ -10,2 +10,3 @@\n let items = load()\n+func fresh() {}\n tail\n"
                 "diff --git a/src/New.swift b/src/New.swift\nnew file mode 100644\n--- /dev/null\n+++ b/src/New.swift\n@@ -0,0 +1,2 @@\n+struct New {\n+}\n")

        def exc(x, cand=None, trees=None, tag="", warn=False):   # 제외 하나(claude:C1)만 바꾼 리뷰 — 그 번호의 위반(WARN)이 있나
            m = dict(MERGED, candidates=[dict(c, **(cand or {})) if c["id"] == "claude:C1" else c for c in MERGED["candidates"]])
            r = run(mod(issues=[], excluded=BASE["excluded"] + [x]), merged=m, trees=trees)
            return any(tag in b for b in r[2 if warn else 1])
        CJ = "구독 순서가 서버 응답 시각에 달렸다"
        got = [exc(ex(code="E1", reason=x), tag="F-1165") for x in ("지금 생산 0 — 매퍼가 만들지 않는다", "호출처 0 이다", "기기 도달 0", "도달 장면을 찾지 못했다",
                                                                       "소비자 미확정", "값을 쓰는 곳이 없다", "도달할 수 없다", "부르는 곳을 찾을 수 없다")]
        got += [exc(ex(code="E1", reason="호출처 0", cannotJudge="지금 호출처 0 이라서"), tag="F-1165")]
        calm = [exc(x, tag="F-1165") for x in (ex(code="E1", reason="생산 0", cannotJudge=CJ), ex(code="E1", reason="도달 순서를 코드로 판정할 수 없다", cannotJudge=CJ),
                                              ex(code="E1", reason="생산 0", cannotJudge="호출 순서를 코드로 정할 수 없다"),
                                              ex(code="E1", reason="생산 0", cannotJudge="소비자 앱의 설정값을 알 수 없다"),
                                              ex(code="E1", reason="생산 0", cannotJudge="호출 순서를 코드로 판단할 수 없다"), ex(code="E1", reason="생산 0", cannotJudge="호출 시점을 확인할 수 없다"),
                                              ex(code="E3", reason="형제 4:1 로 같은 형태 — 쓰는 곳 0"), ex(code="E8", reason="head 가 이미 막는다 — 생산 0", refute="src/a.swift:11 의 guard"))]
        e3 = [exc(ex(code="E3", reason=x), tag="F-1165", warn=True) for x in ("쓰는 곳 0", "형제 4:1 로 같은 형태 — 쓰는 곳 0", "src/a.swift:11 이 막는다 — 호출 없음")]
        case("f1165-reach-only-e3-warns — 도달만 든 E3 은 WARN 이다 · 형제 수나 코드 줄이 있으면 조용하다", e3 == [True, False, False], e3)
        case("f1165-reach-only-e1 — 도달 · 생산 · 노출 · 호출 없음만 든 E1 은 위반(그 말을 cannotJudge 에 옮겨도) · 코드로 판정 못 한 까닭이 있거나 코드 판정을 쓴 "
             "E3 · E8 은 묻지 않는다", all(got) and not any(calm), (got, calm))
        plain = {"code": "E1", "reason": "동시 탭 순서"}
        far = {"file": "src/Far.swift", "line_range": "3"}
        got = [exc(ex(**plain), {"origin": "regression", **far}, tag="F-1252"), exc(ex(**plain, cannotJudge=CJ), {"origin": "regression", **far}, tag="F-1252"),
               exc(ex(**plain), {"origin": "pre-existing", **far}, tag="F-1252"), exc(ex(code="E3", reason="r"), {"origin": "regression", **far}, tag="F-1252")]
        case("f1252-regression-e1-needs-reason — 후보 원본이 regression 이면 E1 은 cannotJudge 가 있어야 한다 · 기존 코드 후보 · 다른 코드는 묻지 않는다",
             got == [True, False, False, False], got)
        dp = {"diff.patch": PATCH}
        got = [exc(ex(**plain), {"file": f, "line_range": n}, dp, "F-1256") for f, n in (("src/New.swift", "1-2"), ("src/a.swift", "11"), ("src/a.swift", "10"), ("src/Far.swift", "1"))]
        got.append(exc(ex(**plain, cannotJudge=CJ), {"file": "src/New.swift", "line_range": "1"}, dp, "F-1256"))
        case("f1256-added-line-e1-needs-reason — 새 파일 · 더한 줄 위 후보의 E1 은 cannotJudge 가 있어야 한다 · 문맥 줄 · diff 밖 후보는 묻지 않는다",
             got == [True, True, False, False, False], got)
        sc = {"claimed": "iOS 17 앱 경로", "measured": "iOS 26.4 시뮬레이터 프로브"}
        e8 = lambda **kw: ex(code="E8", reason="동작이 같다", **kw)   # noqa: E731
        got = [exc(x, tag="F-1090") for x in (e8(refute="프로브 로그에서 차이 없음"), e8(refute="프로브 로그", scope=sc), e8(refute="프로브 로그", scope=dict(sc, covers=False)),
                                             e8(refute="프로브 로그", scope=dict(sc, measured="앱을 iOS 17 에서 돌림", covers=True)), e8(refute="src/a.swift:11 이 먼저 돈다"), e8(refute="프로브가 아니라 코드로 확인했다"),
                                             ex(code="E1", reason="프로브로만 봤다"))]
        case("f1090-e8-runtime-scope — 실행 실측으로 반박한 E8 은 주장 범위와 잰 범위를 나란히 적고 덮어야 한다(덮지 못하면 E1 · E2) · 코드 반박은 묻지 않는다",
             got == [True, True, True, False, False, False, False], got)
        ab = {"code": "E8", "reason": "끝에서 멈추는 이동 경로 0", "refute": "scrollTo(offset:) 호출이 모두 .zero"}
        got = [exc(ex(**ab, **kw), tag="F-1162") for kw in ({}, {"scope": {"forms": ["scrollTo(offset:"]}}, {"scope": {"forms": ["scrollTo(offset:"], "overloads": 2}},
                                                           {"scope": {"forms": ["scrollTo(offset:", "scrollTo(id:"], "overloads": 2}},
                                                           {"scope": {"forms": ["scrollTo(offset:", " "], "overloads": 2}}, {"scope": {"forms": [{"a": 1}], "overloads": 1}})]
        got.insert(0, exc(ex(code="E8", reason="동작이 같다", refute="호출처가 없습니다"), tag="F-1162"))
        got += [exc(ex(code="E8", reason="동작이 같다", refute="호출 없어도 초기값이 같다"), tag="F-1162"), exc(ex(code="E3", reason="호출 0"), tag="F-1162"), exc(ex(code="E8", reason="앞에서 막는다", refute="guard 가 있다"), tag="F-1162"),
                exc(ex(**ab), {"scope": {"forms": ["scrollTo("], "overloads": 1}}, tag="F-1162")]
        case("f1162-absence-forms-cover-overloads — 없음을 근거로 든 E1 · E8 은 검색한 꼴과 같은 이름 형제 수를 적고 꼴이 형제보다 적으면 위반 · 다른 근거 · 원본 "
             "관찰이 든 scope 는 통과 · 빈 꼴은 세지 않고 '없어도' 는 부재 주장이 아니다", got == [True] * 4 + [False, True, True] + [False] * 4, got)
        # 카드 쪽 — 범위 WARN
        w = lambda tag, trees=None, **kw: any(tag in x for x in run(mi(**kw), trees=trees)[2])   # noqa: E731
        got = [w("F-1125", refute="그 소비자는 UIKit 으로 떼는 경로라 해당 없음"), w("F-1125", refute="그 소비자는 UIKit 으로 떼는 경로라 해당 없음", measure="소비자 3:3 — `git grep .skeleton(`"),
               w("F-1125", refute="반박 실패 — 호출 1곳")]
        case("f1125-consumer-premise-count — '그 소비자는 해당 없음' 전제에 호출처 N:M(전수 : 추적)이 없으면 WARN · 세었거나 그 전제가 없으면 조용하다",
             got == [True, False, False], got)
        st = {"kind": "structure", "repro": None}
        got = [w("F-1166", **st, measure="폭 0 시작 0 : 3 — base/Packages/Band 를 grep"), w("F-1166", **st, measure="폭 0 시작 1 : 4 — `git grep '= 0' 0123456 -- Packages/Band`"),
               w("F-1166", **st, measure="4 : 1 — head/ 전수"), w("F-1166", **st, measure="1:4 전수", conventionBasis={"note": "base/src 에 0파일"}),
               w("F-1166", **st, measure="1 : 4 — head `git grep x` · base/ 에 0파일")]
        case("f1166-base-count-on-partial-copy — base 항을 바뀐 파일만 든 base/ 사본으로 세면 WARN(measure · conventionBasis) · base 커밋을 git grep 으로 세면 조용하다(head 항만 센 것은 아니다)",
             got == [True, False, False, True, True], got)
        table = ("# 호출\n\n## 호출\n\n| Declaration (file:line) | Caller (file:line) | Layer |\n|---|---|---|\n"
                 "| `Mapper.pickItems(_:)` (src/Mapper.swift:3) | src/ItemDetail/DetailInteractor.swift:10 | App |\n"
                 "| `Mapper.basicItem(_:)` (src/Mapper.swift:9) | src/Search/CallerScreen.swift:7 | App |\n\n## 구현\n\n| `Mapper` | src/Home/HomeMapper.swift |\n")
        ca = {"evidence/caller-analysis.md": table}
        site = {"sites": [{"path": "src/Mapper.swift", "start": 3, "end": 3}]}
        got = [w("F-1184", ca, **site, what="pickItems 규칙이 상세 · 검색의 목록에서 바뀐다"), w("F-1184", ca, **site, what="pickItems 규칙이 상세의 목록에서 바뀐다"),
               w("F-1184", ca, **site, what="basicItem 이 검색 결과에서 바뀐다"), w("F-1184", ca, **site, what="매퍼 전체가 홈에서 바뀐다"),
               w("F-1184", None, **site, what="pickItems 이 검색에서 바뀐다"), w("F-1184", ca, **site, what="검색해 보니 값이 다르다"),
               w("F-1184", ca, sites=[{"path": "src/Other.swift", "start": 1, "end": 1}], what="규칙이 검색에서 바뀐다")]
        case("f1184-screen-named-without-caller — 카드의 화면 이름이 그 함수의 `## 호출` 행에 없으면 WARN(다른 절 · 다른 함수의 행으로 채우지 않는다) · 행이 있는 화면 · "
             "표 없음 · 동사는 조용하다 · 표에 그 파일의 행이 하나도 없으면 WARN", got == [True, False, False, True, False, False, True], got)
        vf = {"evidence/probe.log": "height=132.5\ncount 48\n", "diff.patch": PATCH + "+let gap = 77\n"}
        val = "높이가 132.5 에서 48 로 줄고 여백은 77 입니다. 확인 부탁드립니다."
        vs = [{"token": "132.5", "kind": "measured", "file": "evidence/probe.log"}, {"token": "48", "kind": "measured", "file": "evidence/probe.log"}, {"token": "77", "kind": "diff"}]
        got = [w("F-1243", vf, comment=val), w("F-1243", vf, comment=val, valueSources=vs), w("F-1243", vf, comment=val.replace("48", "84"), valueSources=[*vs, dict(vs[1], token="84")]),
               w("F-1243", vf, comment=val, valueSources=vs[:2] + [{"token": "77", "kind": "measured", "file": "evidence/none.log"}]),
               w("F-1243", vf, comment="iOS 26.4 · 27.2 의 `src/a.swift:120` 에서 3곳이 바뀝니다. 확인 부탁드립니다."),
               w("F-1243", vf, comment="높이가 48pt 로 줄어듭니다. 확인 부탁드립니다."), w("F-1243", vf, comment="높이가 48pt 로 줄어듭니다. 확인 부탁드립니다.", valueSources=vs[1:2]),
               w("F-1243", vf, comment="높이가 48pt 로 줄어듭니다. 확인 부탁드립니다.", valueSources=[dict(vs[1], file="review.json")])]
        case("f1243-card-values-traced — 카드 수치는 출처 칸이 있고 그 파일에 실제로 있어야 한다(없으면 WARN) · 버전 · 줄 인용 · 한 자리 수는 묻지 않는다 · 단위가 붙어도 값이고 리뷰 문서 자신은 출처가 아니다",
             got == [True, False, True, True, False, True, False, True], got)
        # 스레드 시점 — 파일 시각이 아니라 산출물 안 시각
        pin = {render_review.PRETHREAD: {"prethread": {"pinnedAt": "2026-01-01T10:00:00Z"}}}

        def thr(tag, pre=pin, review=BASE, fail=None, warn=False, **doc):
            r = run(review, extra=pre, threads=dict({"status": "ok", "comments": []}, **doc), trees={REFETCH_FAILED: json.dumps(fail)} if fail else None)
            return any(tag in b for b in r[2 if warn else 1])
        got = [thr("F-1243", fetchedAt="2026-01-01T09:59:59Z"), thr("F-1243"), any("F-1243" in b for b in run(BASE, extra=pin)[1]), thr("F-1243", fetchedAt="2026-01-01T10:20:00Z"),
               thr("F-1243", pre={render_review.PRETHREAD: {"prethread": {}}}), thr("F-1243", review=mod(target={"kind": "branch", "ref": "x", "sha": SHA}))]
        case("f1243-threads-refetched-after-pin — 첫 병합 뒤에 다시 받은 스레드가 아니면 위반(시각 없음 · 파일 없음도) · 시각 없는 옛 병합본 · 브랜치 대상은 묻지 않는다",
             got == [True, True, True, False, False, False], got)
        late = {"fetchedAt": "2026-01-01T10:20:00Z"}
        old_, tried = {"fetchedAt": "2026-01-01T09:00:00Z"}, {"at": "2026-01-01T10:20:00Z", "reason": "gh 인증 없음"}
        got = [(thr("F-1243", **kw), thr("F-1243", warn=True, **kw)) for kw in (dict(old_, fail=tried), dict(late, status="unavailable", reason="gh 실패"),
                                                                                dict(old_, status="unavailable"), dict(old_, fail=dict(tried, at="2026-01-01T09:30:00Z")))]
        case("f1243-refetch-failure-recorded — 첫 병합 뒤에 다시 받으려다 실패한 기록이 있으면 막지 않고 WARN 이다 · 받지 못한 파일의 새 시각을 받은 것으로 읽지 않는다 · 옛 실패 기록은 "
             "근거가 아니다", got == [(False, True), (False, True), (True, False), (True, False)], got)
        got = [thr("F-1257", **late, headRefOid="f" * 40), thr("F-1257", **late, headRefOid=SHA + "0" * 26), thr("F-1257", **late),
               thr("F-1257", pre=None, review=mod(target={"ref": "pr-1", "sha": SHA}), headRefOid="f" * 40), thr("F-1257", warn=True, **late, headRefOid=None)]
        case("f1257-head-moved — 다시 받은 스레드의 PR 머리가 리뷰 대상과 다르면 위반(첫 병합 시각 · kind 가 없어도) · 같거나 머리 칸이 없으면 조용하고 빈 머리는 WARN",
             got == [True, False, False, True, True], got)
        # 카드를 부른 문장 · 전제 처분 · 참조 · 판정 근거
        cid = "A1"
        old = comment_sha({"comment": "옛 문안입니다. 확인 부탁드립니다."})
        nowsha = comment_sha(ISSUE)

        def cite(reason, cites=None, **kw):
            r = run(mod(excluded=[BASE["excluded"][0], dict(BASE["excluded"][1], reason=reason, **({"cites": cites} if cites else {}))], **kw))
            return any("F-1161" in b for b in r[1]), any("F-1161" in x for x in r[2])
        got = [cite("SDK 가정 — A1 이 이 부분을 묻는다", {cid: old}), cite("SDK 가정 — A1 이 이 부분을 묻는다"), cite("SDK 가정 — A1 이 이 부분을 묻는다", {cid: nowsha}),
               cite("SDK 가정 — BA1 · A11 은 다른 말"), cite("SDK 가정"),
               cite("SDK 가정 — A1이 이 부분을 묻는다")]
        case("f1161-cited-card-changed — 카드를 부른 제외 사유는 그 카드 문안 해시를 적고, 문안이 바뀌면 위반 · 해시가 없으면 WARN · 부르지 않으면 조용하다",
             got == [(True, False), (False, True)] + [(False, False)] * 3 + [(False, True)], got)
        ask = {"id": "Q9", "kind": "intent-question", "comment": "의도가 X 인지 여쭙습니다"}
        pmc = lambda **kw: any("F-1123" in b for b in run(mod(issues=[ISSUE, ask], premiseChecks=[P1, dict({k: v for k, v in P2.items() if k not in ("disposition", "why")}, **kw)]), merged=MP)[1])   # noqa: E731
        got = [pmc(), pmc(disposition="question"), pmc(disposition="question", card="A9"), pmc(disposition="local"), pmc(disposition="question", card="A1"), pmc(disposition="question", card="Q9"),
               pmc(disposition="local", why="결론에 쓰지 않았다"), pmc(how="measured")]
        case("f1123-unmeasured-premise-disposed — 재지 못한 전제는 질문 카드(결함 카드는 아니다) 또는 로컬에만 두는 사유로 처분해야 한다 · 잰 전제는 묻지 않는다",
             got == [True] * 5 + [False] * 3, got)
        spaced = run(mod(premiseChecks=[dict(P1, claim=P1["claim"] + " "), P2]), merged=MP)
        case("f1085-premise-key-shared — 주장 끝 공백은 짝을 가르지 않는다(렌더러와 같은 열쇠)", not any("F-763" in b for b in spaced[1]), spaced[1])
        rk2 = {"risk.json": {"risk": 0, "plugin_refs": {"UI Guide": ["layout", "state"]}}}
        rd_ = lambda **kw: any("F-1306" in b or "F-520" in b for b in run(mod(pluginRefsRead=[dict({"plugin": "UI Guide"}, **kw)]), extra=rk2)[1])   # noqa: E731
        got = [rd_(refs=["layout"]), rd_(refs=["layout"], skipped={"state": " "}), rd_(refs=["layout"], skipped={"state": "상태 줄은 이름만 바뀌었다"}), rd_(refs=["layout", "state"]),
               rd_(refs=[], skipped={"layout": "배치 변경 없음", "state": "상태 줄은 이름만 바뀌었다"})]
        case("f1306-each-plugin-ref-read-or-skipped — 플러그인의 참조 이름마다 읽음 또는 안 읽은 사유가 있어야 한다(전부 건너뛰어도 사유가 있으면 된다)", got == [True, True, False, False, False], got)
        gm = dict(MERGED, candidates=[dict(c, origin="regression") if c["id"] == "gpt:G1" else c for c in MERGED["candidates"]])

        def card(merged=gm, trees=None, cands=("merged.json",), **kw):
            base_ = dict(ISSUE, id="G1", covers=["gpt:G1"], severity="minor")
            rv = mod(issues=[ISSUE, patch(base_, kw)], excluded=BASE["excluded"][:1], candidates=list(cands))
            return any("F-1164" in b for b in run(rv, merged=merged, trees=trees)[1])
        syn = {"synthesized-issues.json": json.dumps({"issues": [{"id": "G1", "severity": "minor"}]})}
        onadd = dict(gm, candidates=[dict(c, file="src/New.swift", line_range="1") if c["id"] == "gpt:G1" else c for c in gm["candidates"]])
        reach = {"how": "reach", "note": "지금 쓰는 곳 0"}
        got = [card(), card(judgedBy={"how": "legacy"}), card(judgedBy={"how": "reach", "note": "지금 쓰는 곳 0"}), card(judgedBy={"how": "legacy", "note": "옛 화면은 비우지 않았다"}),
               card(severity="suggestion", origin="improvement"), any("F-1164" in b for b in run(mi(covers=["claude:C1", "gpt:G1"]), merged=gm)[1]),
               card(cands=("merged.json", "synthesized-issues.json"), trees=syn), card(merged=onadd, trees=dp, origin="improvement", judgedBy=reach),
               card(merged=onadd, origin="improvement", judgedBy=reach)]
        case("f1164-gpt-severity-carried — GPT 만 찾은 후보의 severity · origin 을 그대로 옮기면 판정 근거가 있어야 하고 regression 의 근거로 도달은 못 쓴다 · Lead 가 "
             "다시 매긴 카드 · 둘 다 찾은 카드는 묻지 않는다 · 종합본 행이 섞여도 묻고, 더한 줄 위 카드도 도달을 못 쓴다", got == [True, True, True, False, False, False, True, True, False], got)
        two = dict(MERGED, candidates=[dict(c, limits=[{"kind": "premise-island", "note": c["id"]}]) if c["id"] != "claude:C2" else c for c in MERGED["candidates"]])
        pcs = {"how": "measured", "note": "순서 로그로 쟀다"}
        grp = lambda **pc: run(patch(mi(covers=["claude:C1", "gpt:G1"], premiseCheck=dict(pcs, **pc)), {"excluded": BASE["excluded"][:1]}), merged=two)   # noqa: E731
        got = [any("F-1164" in b for b in grp(**kw)[1]) for kw in ({}, {"of": ["claude:C1"]}, {"of": ["claude:C1", "gpt:G1"]})]
        case("f1164-covers-premise-differs — 전제가 다른 후보를 covers 로 묶으면 premiseCheck.of 가 한정 후보를 모두 적어야 한다(owner 전제만 잰 기록은 아니다)",
             got == [True, True, False], got)
        # 처분 없는 파일
        body = lambda f, n: f"diff --git a/{f} b/{f}\nnew file mode 100644\n--- /dev/null\n+++ b/{f}\n@@ -0,0 +1,{n} @@\n" + "+x\n" * n   # noqa: E731
        big = {"diff.patch": body("src/Footer.swift", 78) + body("src/Small.swift", 5) + body("src/a.swift", 60) + body("App.xcodeproj/project.pbxproj", 90)}
        fd = {"path": "src/Footer.swift", "status": "seen", "note": "봤음 · 발견 없음"}
        rs = [run(BASE, trees=big), run(mod(fileDispositions=[fd]), trees=big), run(mod(fileDispositions=[dict(fd, note="")]), trees=big)]
        got = [r[3].get("undisposed") for r in rs]
        case("f1258-undisposed-file — 40줄 넘게 더했는데 카드 · 관찰 · 처분이 없는 파일을 짚는다(작은 파일 · 생성 파일 · 카드가 있는 파일은 아니다) · 처분 한 줄이면 조용하고 "
             "사유 없는 처분은 위반", got[0] == [("src/Footer.swift", 78)] and any("F-1258" in x for x in rs[0][2]) and got[1] == [] and rs[1][0] == OK
             and any("F-1258" in b for b in rs[2][1]), (got, rs[2][1]))
        # 대안 문구
        def sug(tag, text, files=None, at=(2, "independent"), warn=False, **kw):
            i = {"suggestion": text}
            r = run(**ctx(*at, issue=dict(i, suggestionVerdict={**SV, "by": "lead", "suggestionSha": suggestion_sha(dict(ISSUE, **i)), **kw}), files=files))
            return any(tag in b for b in r[2 if warn else 1])
        solo = (1, "none")   # 다른 모델이 없는 기본 실행 — Lead 의 자기 기록은 그래도 묻는다
        code = "곡선 값은 `static let curve = 1` 로 한 번만 만든다"
        # 무엇이 코드인지는 그 언어 팩의 자체 시험이 잰다 — 여기서는 대역 팩으로 묻는 자리만 본다
        pack = lang_packs.SimpleNamespace(language="swift", extensions=[".swift"], mod=lang_packs.SimpleNamespace(is_code=lambda s: "let " in s))
        with mock.patch.object(lang_packs, "packs", lambda root=None: (pack,)):
            got = [sug("F-1124", code), sug("F-1124", code, typecheck={"cmd": "swiftc -typecheck x.swift", "rc": 1}), sug("F-1124", code, typecheck={"cmd": "swiftc -typecheck x.swift"}),
                   sug("F-1124", code, typecheck={"cmd": "swiftc -typecheck x.swift", "rc": 0}), sug("F-1124", code, by="swarm"), sug("F-1124", code, verdict="unverifiable"),
                   sug("F-1124", "`rollStep` 을 한 번만 부른다"), sug("F-1124", code, at=solo), sug("F-1124", "`a.b == c` 를 본다"), sug("F-1124", "```suggestion\nlet a = 1\n```"),
                   sug("F-1124", "```json\nlet a = 1\n```"), sug("F-1124", "`let` 으로 바꾼다")]
        case("f1124-lead-swift-alternative-typechecked — Lead 가 확인한 Swift 대안은 타입 검사 rc 0 이 있어야 한다 · 다른 판정자 · 못 돌림 · 이름만 적은 제안은 묻지 않는다",
             got == [True, True, True, False, False, False, False, True, False, True, False, False], got)
        hd = {"head/src/a.swift": "func rollStep() {}\nlet items = load()\n"}
        dr = {"rule": "로드는 한 번만 부른다", "reason": "두 번이면 목록이 깜빡인다", "stillValid": "src/a.swift:2"}
        got = [sug("F-1304", "주석 문구를 '한 번만 부른다' 로 바꾼다", files=hd), sug("F-1304", "주석 문구를 바꾼다", files=hd, docRule=dict(dr, reason="")),
               sug("F-1304", "주석 문구를 바꾼다", files=hd, docRule=dict(dr, stillValid="지금도 맞다")), sug("F-1304", "주석 문구를 바꾼다", files=hd, docRule=dict(dr, stillValid="src/a.swift:90")),
               sug("F-1304", "설명을 줄인다\n```\n/// 목록을 읽는다\n```", files=hd),
               sug("F-1304", "주석 문구를 바꾼다", files=hd, at=solo),
               sug("F-1304", "주석 문구를 바꾼다", files=hd, docRule=dr), sug("F-1304", "guard 를 앞에 둔다", files=hd),
               sug("F-1304", "주석 처리된 옛 코드를 지운다", files=hd), sug("F-1304", "서버 문서대로 키를 바꾼다", files=hd),
               sug("F-1304", "설명을 붙인다\n```\n/// 목록을 읽는다\n```", files=hd, docRule={"na": "새 주석이라 바꾸기 전 문장이 없다"})]
        case("f1304-doc-wording-rule-and-reason — 주석 문구를 바꾸는 대안은 규칙 · 이유 · 규칙이 아직 유효한 코드 줄(실재하는 줄)을 적는다 · 코드 대안 · 바꿀 문장이 "
             "없다고 적은 대안은 묻지 않는다", got == [True] * 6 + [False] * 5, got)
        got = [sug("F-1304", "주석 문구를 바꾼다", files=hd, warn=True, docRule=d) for d in (dict(dr, stillValid="src/None.swift:1"), {"na": "새 주석이다"}, dr)]
        case("f1304-unread-line-warns — 읽지 못한 stillValid 줄과 na 선언은 WARN 으로 드러난다", got == [True, True, False], got)
        got = [sug("F-1253", "지운 주석을 되살린다", files=hd), sug("F-1253", "지운 주석을 되살린다", files=hd, docRule=dict(dr, stillValid="https://example.com/doc")),
               sug("F-1253", "지운 주석을 되살린다", files=hd, docRule=dr), sug("F-1253", "주석을 새로 적는다", files=hd)]
        case("f1253-restored-comment-rechecked — 지운 주석을 되살리는 대안은 그 주장을 지금 코드 줄 · 외부 문서로 다시 확인한 곳을 적는다", got == [True, False, False, False], got)
    print(f"self-test {passed}/{total} passed")
    return OK if passed == total else 1


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    ap.add_argument("review", nargs="?")
    ap.add_argument("--self-test", action="store_true")
    a = ap.parse_args()
    if a.self_test:
        return self_test()
    if not a.review:
        print("UNRUN: REVIEW_JSON 이 필요하다", file=sys.stderr)
        return UNRUN
    p = pathlib.Path(a.review)
    try:
        review = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        print(f"UNRUN: 읽기 실패 — {type(e).__name__}: {e}", file=sys.stderr)
        return UNRUN
    if not isinstance(review, dict) or "excluded" not in review:
        print("UNRUN: excluded 키가 없다 — 큐레이션하지 않은 리뷰다", file=sys.stderr)
        return UNRUN
    code, bad, warn, info = check_review(review, p.parent)
    print(f"코멘트 가치 — issues {len(review.get('issues') or [])} · excluded {len(review.get('excluded') or [])} · 후보 {info['candidates']} · {info['thread_line']}")
    for b in bad:
        print(f"  ✗ {b}")
    for w in warn:
        print(f"  WARN {w}")
    return code


if __name__ == "__main__":
    sys.exit(main())
