---
name: fz-plan
description: >-
  계획 수립 + 영향 범위 분석 + 설계. 요구사항 분해와 코드베이스 영향 탐색.
  예: 계획 세워줘, 설계해줘, 아키텍처 잡아줘, 요구사항 분석 (비사용: 접근 불명확 시 →fz-discover, 구현 →fz-code)
user-invocable: true
argument-hint: "[기능/요구사항 설명] [light|full] [--no-gpt-independent]"
allowed-tools: >-
  mcp__plugin_fz_serena__find_symbol,
  mcp__plugin_fz_serena__get_symbols_overview,
  mcp__plugin_fz_serena__find_referencing_symbols,
  mcp__plugin_fz_serena__find_implementations,
  mcp__plugin_fz_serena__activate_project,
  mcp__context7__resolve-library-id, mcp__plugin_context7_context7__resolve-library-id,
  mcp__context7__query-docs, mcp__plugin_context7_context7__query-docs,
  mcp__sequential-thinking__sequentialthinking,
  Bash(grep *), Bash(cp *), Bash(cmp *), Bash(*/scripts/gpt-call.sh*), Bash(*/scripts/gpt_independent.sh*), Bash(*/scripts/gpt-exec.sh*), Bash(*/scripts/gpt-choice.sh*), Bash(python3 */scripts/*), Read, Grep, Glob, Workflow
metadata:
  provides: [planning, architecture-analysis]
  needs: [none]
  intent-triggers:
    - "계획|설계|아키텍처|요구사항"
    - "plan|design|architect|requirement"
    - "리팩토링|치환|흡수|이전|migration|refactor"
---

# /fz-plan - 계획 + 설계 스킬

> **행동 원칙**: 요구사항을 구조적으로 분해하고, 코드베이스 영향 분석을 통해 정확한 구현 계획을 수립한다.

## 개요

> ⛔ Phase 0 (Work Dir Pre-flight) → Phase 0b (Context) → Phase 0c (Constraint Probe Pre-flight) → Phase 0.5 (Direction Challenge) → Phase 1 (Deep Planning) → Phase 0.7 (Sprint Contract — full · 발동 시 · 잠정 플랜 뒤) → Phase 2 (Validation) ↔ Phase 3 (Feedback) → Gate 2 → /fz-code

요구사항 구조 분해 + 영향 범위 분석. Serena 심볼 도구 기반 정밀 탐색.

```bash
/fz-plan "새 기능 계획해줘"        /fz-plan "피드백 반영해서 수정해줘"
/fz-plan "아키텍처를 더 상세하게"   /fz-plan "Gate 2 통과 확인해줘"
```

## light 모드 (기본 경로 — 모드 게이트 `modules/mode-gate.md`)

진입: 실행 절차 1.2 에서 light 를 고르거나 명시 인자 `light` · 신호어(정본 `modules/mode-gate.md` § 신호어).
- steps.json 의 Step 마다 `complexity`(1-5)를 Lead 가 채운다 — fz-code 모드 게이트가 읽는다(없으면 그 구현은 light · 3.1 과 같은 계약)
- ⛔ 착수 전 `extract_project_rules.py` 원문 색인 1회 — 실행 절차 1.5 와 같은 계약이다(`check_project_rules.py --check` 통과본의 `conflicts[]` 가 비지 않으면 사용자 1회 보고). light 라고 지침 사이 모순(예: Claude · GPT 지침의 의존 방향이 반대)을 건너뛰지 않는다
- plan-lean2 를 띄우지 않고 Phase 1 (Deep Planning)을 Lead 가 수행한다 — Phase 0.5 · 스트레스 테스트 Q1-Q6 · RTM 은 그대로(발동 조건대로) · Phase 0.7 Sprint Contract 는 열리지 않는다(발동 조건이 full — `modules/sprint-contract.md`) · ⛔ 2.7 GPT 독립 플랜은 full 과 같이 기본으로 띄운다 — Lead 가 Phase 1 을 시작할 때 백그라운드로(끄기 `--no-gpt-independent` · 두 모드 공통). 4.5 합치기는 `plan_divergence.py --claude {WORK_DIR}/plan/steps.json`(Lead 가 쓴 steps.json 에 `riskMatrix` 를 함께 적는다 — 없으면 위험 대조가 판정 불가다)로 차이표만 붙이고(`plan_apply_delta` 는 Workflow 반환이 없어 건너뛴다) 그 차이표를 Phase 2 resume 교차(`verify-cross`) 입력에 싣는다 · 결정 항목 처분 뒤 채택 기록 add 는 실행 절차 4.5 와 같다 · 끈 run 은 기본 `verify`. 1.2 는 readScope 가 크고 복잡할 때(모듈이 많거나 새 아키텍처 결정)만 full 을 추천한다
- Phase 2 (GPT verify ∥ verify-gates) · Phase 3 · 원장(3.1 · 4.5) · `plan-final.md` 는 full 과 같다 — GPT 단계도 같다(끈 세션이면 `[GPT 미사용]` · 원장 판정은 Gate 2 확인으로)
- 점검 카탈로그: `templates/check-catalog-plan.md` 를 Read 해 플랜에 대 본다(Workflow 워커 · GPT 역할 스킬과 같은 정본 — 공용 블록). `catalogHits` 인자를 주면 플랜에 `## 점검 카탈로그 판정` 표(id · target · verdict — verdict 는 hit · clear · unchecked 중 하나 · 해당 없는 항목은 표에서 빼고 한 줄로 적는다)를 남기고 `python3 "${FZ_PLUGIN_ROOT}/scripts/check_catalog_hits.py" <plan-v{N}.md> --catalog "${FZ_PLUGIN_ROOT}/templates/check-catalog-plan.md"` 로 잰다
- 단 산출물이 전수/카운트/부정 주장 포함 시 Coverage Gate(cross-validation.md §Coverage Gate) 적용 — light에서도 생략 불가 (검증 경계) ⛔ **그중 부정 주장(0건·부재·"~뿐")은 §Negative-Result Gate 도 함께 적용**(positive control + exit code) — Coverage Gate 는 *범위*(N 중 M)를 보고 Negative-Result Gate 가 *도구 유효성*을 본다. **N 자체가 오측정이면 0/0 으로 통과한다**(`skills/fz-peer-review/SKILL.md` Synthesize 인용)
- compact 뒤 절차가 보이지 않으면 이 SKILL.md 를 다시 Read 한다

## Prerequisites

- 팀 에이전트 모드(Workflow pilot)는 네이티브 Workflow 도구 가용 환경 필요 — 미가용 시 SOLO 계획 수립 폴백 (⛔ **도구 부재** — 실행 중 실패와 다른 축이다. 실행 중 실패는 `guides/skill-authoring.md` §12 판별 표)
- ⛔ **GPT 단계마다 직전**(실행 순서 — 2.7 독립 플랜(light · full 기본 · 계획 단계의 첫 GPT 호출) · 5.5 Sprint Contract(발동 시) · Phase 2 verify ∥ verify-gates): `gpt-choice.sh decide` 한 줄로 분기한다(`modules/gpt-strategy.md` § 단계 실행 판정) — `ask` 면 § 모델·effort 선택의 `options` → `set` 후 다시 decide · `skip` 이면 그 자리에 `[GPT 미사용 — 사유]`. 호출에 모델·effort 를 적지 않는다 · 정문 exit 19(`GPT-ROUNDS:` 재검증 라운드 거부)면 다시 부르지 않는다 — `same-input` 은 stderr 가 가리킨 직전 판정 파일을 쓰고, 그 밖(`budget-exhausted` · `recall-used`)은 그 키를 미해결로 보고한다(`python3 "${FZ_PLUGIN_ROOT}/scripts/gpt_rounds.py" status --work-dir {WORK_DIR}` — 통과 아님 · 2.7 독립 플랜은 2.7 대로 건너뛴다 · 정본 `modules/cross-validation.md` § 재검증 라운드 상한)

## 모듈 참조

| 모듈 | 용도 |
|------|------|
| modules/session.md | 세션 감지, Issue Tracker 연동 |
| modules/context-artifacts.md | 티켓 폴더 기반 compact recovery |
| modules/rtm.md | Requirements Traceability Matrix — plan이 생성, code가 갱신, review가 검증 |
| modules/code-transform-validation.md | 코드 변환 동등성 — Transformation Spec + 검증 체크리스트 (패턴 변환 시) |
| modules/uncertainty-verification.md | 기술적 주장 → Default-Deny 검증 (하네스 원칙, Transformation Spec Pilot) |
| modules/scope-challenge.md | Phase 3 GPT 이슈 scope_disposition 분류 + Lead 독립 판정 (additive 자동 번역 차단) |
| modules/promotion-ledger.md | P1/P2 조치 eligible session 관측 기록 (학습 승격 금지) |
| modules/plan-direction-preflight.md | Phase 0c·0.5 절차 본문 (Phase 0c·0.5 진입 시 Read — 조건부) |

## 스택 스킬 (있으면 쓴다 · 없어도 진행)
> 상태 줄의 `스택 스킬` 에 이름이 있거나 Swift 파일을 다루는 경우에만 `modules/stack-skill.md` 를 따른다(부르기 · 읽을 참조 · `## 스택 스킬 판정` 칸 — light 포함).
> 워커에는 Skill 도구가 없다 — full 모드에서는 부른 뒤 `스택 스킬 요구 사항`(그 스킬이 이 변경에 요구하는 것 몇 줄 · 출처 스킬 이름과 함께)을 워커에게 가는 기존 통로에 싣는다: 알려진 제약 인자(`constraintsKnown` — 실행 절차 2 의 args 에 한 항목).

## 팀 에이전트 모드

> 팀 모드 규칙 정본: `guides/skill-authoring.md` §12 (Workflow 규약 + 실패 복구 사다리 L1~L4)

> **스크립트: `workflows/plan-lean2.js`** (플러그인 루트 상대) — **4콜 2단계**: 전체 플랜 ∥ edge 적대 ∥ impact+arch(동시 3) → 델타 병합.
> agents/의 plan-structure·plan-edge-case·plan-impact·plan-merge 정의를 agentType(`fz:`)으로 재사용. 규약: `guides/skill-authoring.md` §12.
> 동시 opus ≤3(Lead 세션 fable은 별도)는 Stage 1 의 3-병렬이 상한을 **정확히** 채워 구조적으로 보장한다. rate-limit 시 순차화 폴백(governance.md).
> **배선 전환 롤백**: 아래 절차 2.5·3 의 스크립트명을 `plan-collaborative.js` 로 되돌리면 끝이다(파일은 남겨 둔다) — 전환 근거(2026-09-12 · N=1): `experiment-log.md` §5.9 · 롤백 재평가(날짜 · 근거 수치 · 결정 · 다음 재평가일): 저장소 밖 실험 기록 `${FZ_RUN_STATE:-~/.fz/runs}/experiment-log.md` §5.9

### 실행 절차 (Lead)

> ⛔ **Workflow 먼저 기동** — Workflow 는 백그라운드로 돈다. args(1 ~ 2.5)가 확정되면 곧바로 띄우고, 입력이 아닌 일(외부 자문 · 추가 탐색 · 문서 조회)은 Workflow 가 도는 동안 한다 — 방향이 아직 정해지지 않았을 때만 자문을 먼저 한다. GPT 독립 플랜(2.7)은 백그라운드 한 줄이라 그대로 직전에 둔다(S23). Sprint Contract 는 Workflow 입력이 아니다(plan-lean2 args 에 자리가 없다) — Phase 1 을 마친 잠정 플랜 뒤에 돈다. 실측(R-C 18 run): 기동 앞 자문이 16 run 에서 102~283s 를 Workflow 앞에 붙였다. **full 순서**: ① 2.7 ∥ 3 → ② 4 잠정 플랜 · 방향 정지 → ③ 4.5 합치기 → 5 · Gate 1 · 1.5(Lead 의 Phase 1 몫) → ④ 5.5 Sprint Contract → ⑤ 5.7 재생성 → ⑥ Phase 2 verify ∥ verify-gates
1. **codeContext 선행 기록**: 심볼 탐색 산출 요약을 `{WORK_DIR}/plan/code-context.md`로 기록 (대형 입력은 파일 경로 전달 — §12)
1.2. **모드 게이트** (`modules/mode-gate.md` — 명시 인자 · 신호어 · `/fz` 에서 명시로 고른 모드면 재지 않는다): readScope 를 `{WORK_DIR}/plan/read-scope.txt`(한 줄 1경로)로 쓰고 `python3 "${FZ_PLUGIN_ROOT}/scripts/mode_gate.py" plan --read-scope {그 파일} --new-arch yes|no --estimate plan-lean2` 로 잰다 — 추천 full 일 때만 묻는다(그 밖은 묻지 않고 light + 통보 — `modules/mode-gate.md` § 언제 묻나 5 · 6). **light** 면 2~4.5 를 건너뛰고 Phase 1 을 Lead 가 수행한 뒤 Phase 2·3·원장으로 간다(위 light 모드) · **full** 이면 이어간다 · 모드가 정해지면(묻지 않은 경로 포함) 기록 `run_metrics.py start`(`modules/mode-gate.md` § 기록)
   - ⛔ **언어 덮임** (범위 파일을 쓴 직후 · Workflow 기동 전): `python3 "${FZ_PLUGIN_ROOT}/scripts/check_evidence_slots.py" --lang-cover {WORK_DIR}` — exit 1(범위의 코드 언어가 상태 기록 첫 줄의 켜진 언어 목록에 없다)이면 그 언어를 켜고 첫 줄을 다시 적거나, 첫 줄은 그대로 두고 둘째 줄 이후에 미덮임 표지 `[Serena 미덮임 <언어, …> — <사유>]` 한 줄을 적은 뒤 다시 부른다 · 3 = 미판정(범위 없음 — 통과 아님). 모드 게이트를 건너뛴 경로는 Gate 1 이 잰다 · WORK_DIR 이 없는 세션은 건너뛰고 그 사실을 보고한다
1.5. **아키텍처 제약 추출** (아키텍처 민감 과제 해당 시 — args 조립보다 **먼저**) — ⛔ 정본은 `modules/project-rules.md` 다(절차 · 레코드 형식 · 검증기):
   원문 색인(`extract_project_rules.py`) → 규칙 레코드(모델이 각자) → `check_project_rules.py --check` 통과본만 쓴다. `archConstraints` 는 그 **호환 투영**이다(`--project-arch` — 4축 `architecturePattern` / `uiStack` / `dependencyDirection` / `naming` + 그 축의 `conflicts`).
   - 미확정 축 → `null` + `gaps`(Probe Coverage Gap). 코드 실측(grep) 1회로 보완을 시도하고(`authority: 관례` — 코드를 인용), 실패하면 **null 유지 + 그 축 제약 미적용** (중단·재질문 아님)
   - ⛔ **소스 간 모순 축은 자동 승자를 선정하지 않는다** — 축을 `null`로 두고 `conflicts[{axis, sources, claim_a, claim_b}]`에 보존 + 사용자 **1회** 보고. 이유: 현재 런타임(Claude Code / GPT)을 판별할 결정론적 입력이 없어 peer 지침 간 precedence를 세울 근거가 없다
2. **args 조립**: `requirement`(필수)=요구사항 원문 / `codeContextPath`(필수)=요약 파일 절대 경로 / `constraintsKnown`=수집 제약(스택 스킬을 불렀으면 그 요구 사항 한 항목 포함 — 위 `## 스택 스킬`) / `archConstraints`=절차 1.5 산출(있으면 — 미전달 시 워커 프롬프트 무변화) / `discoverJournalPath`=discover 산출물 경로(있으면 — 전제 아닌 참고) / `edgeAxes`=적대 렌즈 필수 축(⛔ 비UI 과제 — 스크립트 · 문서 · 플러그인 인프라 — 면 과제 · 프로젝트 규칙에서 축을 유도해 넘긴다. 미지정이면 UI 화면 과제용 기본 축이 들어간다 · F-383) / `minSteps`=요구 분해로 아는 최소 Step 수(있으면 — 부분 제출을 fallback 으로 받는다 · F-146) / `stepComplexity`=`true`(Step 마다 complexity 1-5 를 받는다 — fz-code 모드 게이트 입력 · 반환에 없으면 3.1 에서 Lead 가 채운다 · F-587) / `symbolToolsOff`=`true`(이 작업 `{WORK_DIR}/evidence/tools.md` 첫 줄이 `[Serena 미사용 — <사유>]` 꼴일 때만 — 활성 · 기록 없음 · 다른 작업의 기록이면 넣지 않는다 · F-1198) / `effort`=1.2 `mode_gate.py` 결과 `effort.value`(lead-effort — null 이면 넣지 않는다 · `modules/mode-gate.md` § effort)
2.5. **준비** (⛔ 매 호출 사전 복사 — 거부 왕복을 없앤다):
   매 호출 `guides/skill-authoring.md` §12 우회 계약의 **0단계 준비**를 **선행**한다 — 경로 판정(실제 경로 · 세그먼트 경계) · self-contained 확인 · cp 덮어쓰기 · `cmp -s`:
   `grep -c '^import\|require(' {플러그인 루트}/workflows/plan-lean2.js` 가 `0` 임을 확인(⛔ 무출력은 0이 아니라 경로 오류) → 복사 → 바이트 일치 → 그 경로로 **1회** 호출:
   ```bash
   cp {플러그인 루트}/workflows/plan-lean2.js {WORK_DIR}/plan-lean2.js && cmp -s {플러그인 루트}/workflows/plan-lean2.js {WORK_DIR}/plan-lean2.js
   ```
   ⛔ 0단계가 비0 이면(경로 판정 불확정 포함) 복사본을 부르지 않는다 — **L4**(원본 경로 직접 호출·SOLO 로 낮추지 않는다). ⛔ 복사본은 산출물이 아니다 — 매 호출 덮어써서 stale 이 남지 않는다(§12).
2.7. **GPT 독립 플랜 (light · full 기본 — 끄기 `--no-gpt-independent` · 두 모드 공통 · 요구가 승인된 상위 계획의 범위 자르기(파생 계획)면 띄우지 않고 `[독립 플랜 없음 — 파생 계획]` 을 남기며 Phase 2 는 기본 verify · F-815) — Workflow 와 함께 띄운다(light 는 Lead Phase 1 과 함께 · 계획 단계의 첫 GPT 호출)**: `FZ_GPT_ARTIFACT=plan FZ_WORK_DIR={WORK_DIR} "${FZ_PLUGIN_ROOT}"/scripts/gpt-call.sh independent-plan --requirement {요구 원문 파일} [--rules-index {원문 색인}] --repo {대상 레포} --deny {WORK_DIR} --keep-iso --arm gpt --run-id {run} --out-dir {WORK_DIR}/plan/gpt-independent` 를 background 로 띄운다(`--keep-iso` — Phase 2 resume 교차가 그 세션을 잇는다). 두 팔은 입력이 다르고(GPT = 요구 원문 · 지침 원문 색인 · 대상 레포 / Claude = 2 의 args) 서로의 플랜을 보지 않는다 — Sprint Contract(5.5)는 이 뒤라 넘기지 않는다. `--no-gpt-independent` 면 2.7 · 4.5 를 건너뛰고 Phase 2 는 기본 `verify` 다(롤백 한 플래그 · 옛 켜기 플래그를 줘도 기본과 같다). 정문 exit 19(`GPT-ROUNDS:`)면 다시 띄우지 않는다 — `same-input` 이면 stderr 가 가리킨 직전 독립 플랜으로 4.5 를 합치고, 그 밖(`budget-exhausted` — 독립 계열은 티켓 원장에 1회)이면 `[독립 플랜 없음 — GPT-ROUNDS: <사유>]` 를 남기고 2.7 · 4.5 를 건너뛴다(검증 미해결로 세지 않는다). 19 면 Phase 2 는 기본 `verify` 다 — 근거 `references/rationale.md` § 독립 플랜 기본 on. 런처 exit 16(시간 초과)이면 다시 띄우지 않는다 — `[독립 플랜 없음 — 시간 초과]` 를 남기고 2.7 · 4.5 를 건너뛰며(검증 미해결로 세지 않는다) Phase 2 는 곧바로 기본 `verify` 다(감사에 세션 파일이 없어 `verify-cross` 를 부르지 않는다). 요구 문서가 커서 기본 상한(1800초)이 빠듯하면 처음 띄울 때 `--timeout <초> --experimental` 을 준다(정문은 `--timeout` 을 `--experimental` 과 함께만 받는다). 경로는 **플러그인 루트 기준**(`scripts/resolve-plugin-root.sh`)
3. **Workflow 호출**: `Workflow({ scriptPath: '{2.5에서 정한 경로}', args })` — ⛔ 거부 시 SOLO 폴백 아님: `guides/skill-authoring.md` §12 우회 계약
   - **Stage 1 (동시 3, opus)**: 전체 플랜(방향 판정·readScope/writeScope·steps·rtm·antiPattern 포함) ∥ edge 적대 렌즈 ∥ impact+arch 렌즈
     → **Stage 2 (opus)**: 델타 병합(탐색 도구 없는 `fz:plan-merge` — 입력 JSON 만 접는다) — ⛔ 병합 콜의 schema 는 **델타 전용**(`stepAmendments`·`addedEdgeCases`·`addedImpact`)이라 본문을 다시 쓸 수 없다. **4 call**
   - ⛔ 반환의 `delta` 는 plan 에 **자동 병합되지 않는다** — Lead 가 적용 판정을 한다(병합 콜이 본문을 못 쓰게 한 것과 같은 이유)
4. **반환 처리** — 잠정 플랜: Workflow 결과는 잠정 플랜과 방향 · 완주 판정이다. `degraded`(아래 완주 보류 — L3 재개 → L4) 이거나 `directionEscalation`(RECONSIDER · REDIRECT — 아래 사용자 확인)이면 그 항목 절차대로 처리하고, 풀리기 전에는 4.5 · 5 로 넘어가지 않는다:
   - `mode:'workflow'` → plan(§X readScope/§Y writeScope/§Z acceptanceCriteria + RTM 5필드 + implicationRegister + unresolvedPeerIssues[archVerdict])을 Phase 1 산출물로 통합 → plan-v{N}.md 기록 + top-level `directionAlternatives`(plan 객체 밖 — PlanSchema에 없음)를 plan 문서 '구조 결정 옵션 테이블' 섹션으로 **별도 병합** (병합 누락 시 옵션이 사용자에게 미도달)
   - ⛔ **`degraded: true` 면 완주가 아니다** (A3-01) — `missingLenses` 에 적힌 렌즈(edge·impactArch·merge)가 빠진 결과이고 `metrics.stagesCompleted` 도 그만큼 낮다. 이 반환으로 plan-v{N} 을 확정하거나 Gate 1 로 넘기지 않는다(**완주 보류**).
     → `guides/skill-authoring.md` §12 사다리 **L3** — `Workflow({ scriptPath, resumeFromRunId })` 로 재개한다(CC 를 종료했으면 `claude --resume` 뒤). 재개 뒤에도 `degraded` 면(죽은 렌즈의 null 이 캐시로 재생되면 같은 결과가 온다) **L4** — 빠진 렌즈 이름과 선택지(새 호출 재실행·범위 축소·중단)를 사용자에게 보고한다. ⛔ 빠진 렌즈를 Lead 가 SOLO 로 채우지 않는다(L4 승인 후에만)
   - ⛔ `delta`(있으면) 처리: `stepAmendments` 를 해당 Step 에 반영하고 `addedEdgeCases`·`addedImpact` 를 plan 에 편입한다 — 편입은 내용을 옮기는 것이다. id 만 나열하지 않고 `case`·`failureScenario` 를 그 Step 의 경계 항목으로 적는다(R-C: id 만 나열한 run 이 시간대 경계를 잃었다). `unresolved` 는 사용자 보고 대상 — 조용히 버리지 않는다
   - ⛔ **반환 전체를 `{WORK_DIR}/plan/workflow-result.json` 으로 먼저 기록한다** — 아래 resolve 스크립트와 `plan_integrity_check.py` 가 그 파일을 읽는다. 기록하지 않으면 두 스크립트가 읽을 입력이 없어 계약이 no-op 이 된다(읽는 곳 3 · 쓰는 지시 0 이었다).
   - ⛔ `impactRequests` 가 비어 있지 않으면 **Lead 가 resolve 한다** — impact 렌즈는 Bash 가 없어 base 원본·이전 호출자 수를 직접 못 얻는다(`agents/plan-impact.md`). 요청을 무시하면 영향 분석이 그만큼 비어 있는 채로 plan 에 들어간다
     ```bash
     python3 "${FZ_PLUGIN_ROOT}/scripts/plan_resolve_impact_requests.py" {WORK_DIR}/plan/workflow-result.json --repo {대상 레포}
     ```
     심볼 census 는 자동으로 붙는다(요청당 상위 3개 · positive control 동반). `RESOLVED` 는 질문형으로 판별되지 않은 요청이다 — 판별은 어휘 규칙이라 내포 질문(…인지 확인 필요 · …여부)도 `RESOLVED` 로 남을 수 있으니 Lead 는 `RESOLVED` 도 요청 문장과 census 가 맞는지 훑는다. 질문형(…가 해석되는가 · 분포·비율·수를 묻는 꼴)은 census 를 붙인 채 `UNRESOLVED`(단어 census, 질문 미답)로 남는다. `UNRESOLVED` 항목은 Lead 가 직접 재거나 판단한다. ⛔ 미해소 항목은 plan 에 **그 사실을 적는다** — 조용히 비워두지 않는다
   - ⛔ `directionEscalation` 이 **null 이 아니면** → 대안 비교표 제시 + 사용자 확인 (Phase 0.5 RECONSIDER/REDIRECT 절차 준용).
     `{ verdict, alternatives }` 형태이며 `directionVerdict` 가 `RECONSIDER`·`REDIRECT` 일 때만 실린다.
     (롤백해 `plan-collaborative.js` 를 쓰면 그쪽은 `mode:'direction_escalation'` 으로 온다 — 두 형태를 모두 받는다.)
   - `mode:'fallback'` (두 배선 공통) → ⛔ **SOLO 직행 아님**. 스크립트는 `args invalid`·`agent null`·`partial-submit`(minSteps — 판별 표 2행 L1) 에만 이 값을 돌려준다 —
     도구 부재와 다른 축이다. `guides/skill-authoring.md` §12 판별 표로 분기하고, SOLO 계획 수립은 **L4 승인 후**. 사유는 저장소 밖 로그 `${FZ_RUN_STATE:-~/.fz/runs}/experiment-log.md` 기록(규약: `experiment-log.md` 머리 문단)
4.5. **(2.7 을 띄웠을 때) 합치기**: 두 패스가 끝나면 `python3 "${FZ_PLUGIN_ROOT}/scripts/plan_apply_delta.py" --result {WORK_DIR}/plan/workflow-result.json` 로 `delta` 를 반영하고 `python3 "${FZ_PLUGIN_ROOT}/scripts/plan_divergence.py" --claude {WORK_DIR}/plan/workflow-result.json --gpt {out-dir}/gpt-{run}.json` 차이표를 붙인다 — 런처 옆 파일이 오염 · 실패(planner 거부 포함)를 말하면 exit 1 로 거부한다. 차이표의 결정 항목은 사용자 보고 대상이다(판정은 Lead) · 결정 항목을 모두 처분한 뒤(light · full 공통 — 2.7 을 건너뛴 run 은 쓰지 않는다 · 작업 폴더가 없는 세션은 쓰지 않고 건너뜀을 보고한다) 채택 기록 한 줄: `python3 "${FZ_PLUGIN_ROOT}/scripts/adoption_record.py" add --work-dir {WORK_DIR} --layer independent-plan --raised {결정 항목 수} --adopted {반영} --partial {일부 반영} --rejected {반영 안 함} --source plan/gpt-independent/gpt-{run}.json` — 다시 처분하면 같은 줄을 다시 쓴다(마지막 행만 센다)
5. **Workflow 외부 Lead 책임 (이관 아님 — 회귀 확인 의무, 15차)**: 설계 스트레스 테스트 Q1-Q6 + RTM 검증 + Sprint Contract(5.5 · 5.7 — 발동 시) + GPT verify(Phase 2) + memory-curator recall + plan 파일 기록은 기존 Phase 절차대로 Lead가 **반환 후 실수행** — Workflow는 Phase 1의 협업 분석 부분만 대체
5.5. **Sprint Contract (Phase 0.7 · 발동 시)**: 4.5 합치기(켰을 때)와 Lead 의 Phase 1 몫(5 의 스트레스 테스트 · RTM · Gate 1 · 1.5)을 마친 잠정 플랜이 발동 조건(`modules/sprint-contract.md` § 발동 조건)을 채우면 `gpt-choice.sh decide` 를 부른다 — `run`·`config` 면 GPT(kind `sprint-contract` · 정문 `FZ_GPT_ARTIFACT=plan FZ_WORK_DIR={WORK_DIR}` — 계약 계열)가 잠정 플랜 + `directionVerdict` + 요구 원문(+ discover 산출물)으로 초안을 쓰고 Lead 가 agree · modify(GPT 재확인 1회) · reject(거부 사유를 들고 4 의 사용자 확인으로) 중 하나로 답한다 · `skip` 이면 `[GPT 미사용 — 사유]` 를 남기고 Phase 2 로 · `ask` 면 질문 → `set` → 다시 decide. 미발동이면 그대로 Phase 2 — 절차 정본 `modules/sprint-contract.md` ④
5.7. **반영 · 재생성 (5.5 합의 뒤)**: `modules/sprint-contract.md` ⑤(재생성 규칙 정본 — 언제 다시 만드는지 포함)대로 합의본을 반영한다. 다시 만들 때 draft 원장은 Phase 2 3.1 명령(`gate_check.py --from-plan`)을 고친 `steps.json` 으로 여기서 돌리고, 3.1 은 그 원장을 덮어쓰지 않는다. Phase 2 verify ∥ verify-gates 는 이 스냅샷을 읽는다 · 5.5 가 돌지 않았으면 5.7 도 없다
6. **지표 기록**: `return.metrics` + **자동 계측** → `${FZ_RUN_STATE:-~/.fz/runs}/experiment-log.md` §5.7 fz-plan 테이블
   ```bash
   python3 "${FZ_PLUGIN_ROOT}/scripts/fz_wf_metrics.py" --wf {runId 폴더명} --row      # §5.7 행 형식
   python3 "${FZ_PLUGIN_ROOT}/scripts/fz_wf_metrics.py" --wf {runId 폴더명}            # stage 상세(advisor·so_retries·cache)
   python3 "${FZ_PLUGIN_ROOT}/scripts/fz_telemetry_report.py" --plan-segments {세션 id 앞 8자}   # Lead·GPT 층 분리
   ```
   ⛔ wall-clock 을 손으로 적지 않는다 — `§5.8` 사전등록 표가 두 달간 비어 있던 이유가 **재는 주체 부재**였다. 값을 못 얻으면 `unavailable` 로 적고 0 으로 쓰지 않는다. ⛔ 같은 runId 에 심볼 도구 점검 `python3 "${FZ_PLUGIN_ROOT}/scripts/fz_wf_metrics.py" --mcp-audit --wf {runId 폴더명} --tools-md {WORK_DIR}/evidence/tools.md` 도 돌린다(작업 폴더가 없으면 세션의 상태를 상태 기록 꼴 한 줄로 임시 파일에 적어 넘긴다 — `modules/symbol-tools-audit.md` § exit 2 일 때 볼 것) — 배선이 죽으면 MCP 호출이 0이 되는데 산출물에는 표시가 없다(exit 1=배선 의심 · 2=미판정, **둘 다 통과 아님** · 낱말마다 할 일은 `modules/symbol-tools-audit.md`)

> 렌즈 설계(Stage 1 = 전체 플랜 ∥ edge 적대 ∥ impact+arch · Phase 2 = Lead 의 GPT verify — 같은 질문 금지): `references/rationale.md` § 차별화된 렌즈

---

## ⛔ Phase 0: Work Dir Pre-flight
> 참조: `modules/context-artifacts.md` → "Work Dir Resolution" 섹션. **Phase 0b 전에 반드시 실행.**

1. 인자에서 `[A-Z]{2,6}-\d{2,5}` 패턴 추출
2. 패턴 있으면 → `{CWD}/{TICKET}/` 폴더 + index.md 생성 (없으면) + WORK_DIR 설정
3. 패턴 없으면 → 브랜치명 확인 → 없으면 기본 저장 — 날짜 폴더 `{CWD}/NOTASK-{YYYYMMDD}/` 를 선점하고 한 줄로 알린다(같은 날 겹침 · 저장하지 말라는 답 · 쓰기 불가 처리는 정본 `modules/context-artifacts.md` § Work Dir Resolution)

### Gate 0: Work Dir Ready
- [ ] ⛔ 작업 폴더가 정해졌는가? (티켓 · 브랜치 · 기본 저장 날짜 폴더 — 정본 § Work Dir Resolution)
- [ ] WORK_DIR 결정됨? (티켓 폴더 경로 / NOTASK 경로 / 저장 없이 진행)
- [ ] index.md 존재 확인 완료? (없으면 생성)

---

## Phase 0b: Context Loading
### 절차

1. **세션 감지**: 참조 `modules/session.md`
2. **이전 세션 복원**: WORK_DIR 이 있으면 `index.md` 의 `## Essential Context` 를 읽어 결정사항 · 잔여 이슈를 이어받는다
3. **프로젝트 활성화**:
   - `mcp__plugin_fz_serena__activate_project` → LSP 서버 활성화
   - ⛔ **Serena 활성 기록 (F-534 — 첫 단계)**: 순서 · 기록 꼴 · 에러 전파 인용 · 이유는 `modules/tool-status.md` § Serena 활성 기록 — 이 스킬의 검사는 `python3 "${FZ_PLUGIN_ROOT}/scripts/check_evidence_slots.py" --profile plan {WORK_DIR}` exit 0 이다(WORK_DIR 이 없는 세션은 건너뛰고 그 사실을 보고한다)
   - ⛔ **선택 도구 상태**: 위 tools.md 첫 줄 끝에 같은 줄로 붙인다(빠지면 검사 exit 1) — 형식 `modules/tool-status.md`(작업 폴더가 없으면 그 모듈의 화면 한 줄)
4. **대상 모듈 심볼 파악**:
   - `mcp__plugin_fz_serena__get_symbols_overview` → 작업 대상 파일 심볼 구조
   - `mcp__plugin_fz_serena__find_symbol` → 컴포넌트 탐색
   - `mcp__plugin_fz_serena__find_implementations` → 프로토콜 메서드 · 오버라이드의 구현 — `find_referencing_symbols` 는 호출 지점만 준다(F-535)

5. **이전 Discover 결과 로드** (티켓 폴더(WORK_DIR) 활성 시):
   - `{WORK_DIR}/discover/discover-journal.md` 읽기 → Landscape Map + Trade-off Table + Open Questions 복원
   - `{WORK_DIR}/discover/discover-plan.md` 읽기 → mid-pipeline discover 결과 (있으면)
   - **⛔ discover 결과는 "전제"가 아닌 "참고"**: plan은 discover의 경로 중 하나를 선택하거나, 새 경로를 설계할 수 있음
   - 🔒불변 조건만 plan의 제약으로 채택. 🔓가변 조건은 비용 비교 대상으로만 활용
   - Open Questions는 plan Phase 1에서 추가 탐색 대상
   - ⛔ **Scope Expansion**: discover 변경 대상의 상위 모듈/프로토콜에서 `get_symbols_overview` → 놓친 형제 타입/간접 소비자를 탐색 범위에 추가

### Gate 0b: Context Ready
- [ ] 프로젝트 활성화 완료?
- [ ] ⛔ Serena 활성 기록 + `check_evidence_slots.py --profile plan` exit 0? (WORK_DIR 없는 세션은 건너뜀을 보고)
- [ ] 대상 심볼 구조 파악?
- [ ] 이전 컨텍스트 로드 + 아키텍처 제약 추출·conflict 상태 확인? (각각 해당 시)

---

## Phase 0c: Constraint Probe Pre-flight (31차 방어)

> Plan 핵심 차원이 primitive(CLI flag / config key / value enum / env precondition)에 의존하면 추측 위에 작성하지 않는다. 실측으로 가정 검증 후 차원 포함. 참조: `Plan-before-Probe 교훈`.

발동: 외부 primitive 의존 시 필수. 코드베이스 내부 패턴만 의존하면 스킵.

> **절차 본문**: `modules/plan-direction-preflight.md` Phase 0c 절 참조 (Level 3) — 3 절차(가정 추출 3 axes · 검증 분류 · probe 결과 통합). Phase 0c 발동 시 Read.

### Gate 0c: Constraints Verified for Plan
- [ ] primitive 의존 가정 모두 식별?
- [ ] 각 가정의 **3 axes** (존재 / 권한·경계 / 결과 contract) 모두 분류 완료? (32차 방어)
- [ ] 미검증 axis는 Plan 차원에서 제외 또는 explicit assumption tag?
- [ ] probe 필요 시 `/fz-discover` 선행 완료?
- 미통과 시 → ⛔ Plan 작성 차단

---

## Phase 0.5: Direction Challenge

> **Default = action with proportional verification** (참조: `modules/lead-action-default.md`). verification escalation은 명시적 risk signal 발생 시에만.

발동: Workflow 모드는 plan-lean2.js 전체 플랜 콜이 방향 판정(롤백 collaborative 는 Stage 0) / SOLO + 새 아키텍처 결정 시 필수 / discover 방향 명확 시 스킵 가능 / 단순 수정 스킵 (⛔ 미러링으로 신규 화면·컴포넌트 생성은 스킵 불가 — 45차).

> **절차 본문**: `modules/plan-direction-preflight.md` Phase 0.5 절 참조 (Level 3) — 발동 조건표 4행 + 4 절차(아키텍처 대조 · 6관점 검토 · 방향 판정 · 판정 기록). Phase 0.5 발동 시 Read.

### Gate 0.5: Direction Validated
- [ ] 6개 관점 검토 완료?
- [ ] 대안 최소 2개 제시?
- [ ] 구조 결정별 대안 ≥2 + trade-off 기록? (SOLO 조기 체크 — Workflow 모드의 병합 확인은 Gate 1 담당. 답습/미러링이면 3축 — 45차)
- [ ] 방향 판정 (PROCEED/RECONSIDER/REDIRECT)?
- [ ] RECONSIDER/REDIRECT 시 사용자 확인?
- [ ] 구조/경계 포크 결단 시 유형 분류 — (가) 코드 read/grep으로 정답이 1개로 좁혀지는 엔지니어링 판단 → 확신 권고+근거+"이의 없으면 진행"(옵션 메뉴화 금지) / (나) 제품·디자인·팀 컨벤션 소유 → AskUserQuestion. ⛔ 경계(PR/커밋): plan 분할 제안=판단 입력≠경계 권위 (1커밋=1관심사+컴파일+1결정 trace). *[candidate: 2 session evidence]* (`modules/promotion-ledger.md` **L-14**, active:5세션(트랙 A — 원장이 canonical). 경계 애매(엔지니어링+제품 혼합) 구간 참고 어휘: 위험도 티어 L1-L4 [외부: harness-paper, NOVA 2606.27243 — 참고 축, 게이트화 금지] — ⚠️ 2026-11-01 정정(M8): NOVA 의 L1–L4 는 위험 등급이 아니라 과제 능력 수준이다(L1 atomic structural tuning → L4 open-ended architecture innovation) [arxiv preprint, 2026-06, v3])

---

## Phase 1: Deep Planning

> **프로젝트 규칙**: CLAUDE.md `## Architecture` 섹션을 따른다.
> **본문**: `modules/plan-deep-planning.md` 참조 (Level 3) — 10 절차(5a · 5b 포함) (요구사항 분해, Exhaustive Impact Scan a-f, API 확인, Clean Architecture, 외부 기술 조사, 설계 스트레스 테스트 Q1-Q6, RTM, 계획 출력, Transformation Spec, 계획 파일 기록).

### 절차 요약

1. 요구사항 구조 분해 (discover 산출물 활용)
2. 코드베이스 영향 분석 + ⛔ Exhaustive Impact Scan a-f (텍스트 검색/런타임 도달성/사이드이펙트/Dead code/소비자 스캔/Symbol Inventory)
3. API/라이브러리 문서 확인 (Context7)
4. Clean Architecture 원칙 확인
5a. 외부 기술 조사 (필요 시)
5b. 설계 스트레스 테스트 Q1-Q6 (Evaluator-Optimizer 패턴, max 2회 반복)
6. ⛔ RTM 작성
7. 구조화된 계획 출력 (리스크 매트릭스 + Anti-Pattern Constraints + Implication Register)
8. ⛔ Transformation Spec 작성 (패턴 변환 Step 시)
9. ⛔ 계획 파일 기록 (compact recovery)

### Gate 1: Plan Ready
> **Why (H1)**: 영향 범위가 불완전하면 구현 시 예상 외 파일을 건드리게 되고, 리뷰에서도 범위 밖 변경을 놓친다.
- [ ] ⛔ Gate 0 (Work Dir Pre-flight) 통과했는가?
- [ ] 영향 범위 분석 완료?
- [ ] ⛔ 범위의 코드 언어를 심볼 도구가 덮는가? — 최종 readScope · writeScope 를 `{WORK_DIR}/plan/read-scope.txt` · `{WORK_DIR}/plan/write-scope.txt`(한 줄 1경로)로 다시 쓴 뒤 잰다(모드를 명시해 1.2 를 건너뛴 경로도 여기서 걸린다 · WORK_DIR 없는 세션은 건너뜀을 보고)
      Evidence: `python3 "${FZ_PLUGIN_ROOT}/scripts/check_evidence_slots.py" --lang-cover {WORK_DIR}` → exit 0 (1 = 언어를 켜거나 미덮임 표지 · 3 = 미판정, 통과 아님)
- [ ] ⛔ Exhaustive Impact Scan 4단계 수행 완료? (반성 5차)
  - [ ] 텍스트 전수 검색(Grep)으로 심볼 기반 결과와 대조했는가?
        Evidence: `{WORK_DIR}/evidence/impact-scan.md` 표에 심볼마다 한 행 — `| 심볼 | 글자 검색 | 심볼 도구 | 글자 검색에만 | 심볼 도구에만 |`(Grep 건수 · find_referencing_symbols ∪ find_implementations 건수 · 한쪽에서만 찾은 자리 수). 표를 쓴 뒤 `python3 "${FZ_PLUGIN_ROOT}/scripts/check_evidence_slots.py" --profile plan {WORK_DIR}` → exit 0 (꼴 위반이면 1)
  - [ ] 각 진입점의 런타임 도달성을 검증했는가? (latent 표기 포함)
  - [ ] 기존 액션 패턴의 사이드이펙트/순서 의존성을 분석했는가?
  - [ ] 관련 파일의 dead code를 감지했는가?
  - [ ] ⛔ 모듈화 작업이면 소비자 코드 품질 스캔(e단계)을 수행했는가?
  - [ ] ⛔ import 제거 작업이면 Symbol Inventory(f단계)를 수행했는가?
- [ ] API 문서 확인 완료? (새 API 사용 시)
- [ ] 기존 패턴과 일관성 확인?
- [ ] 구현 단계가 명확하게 정의?
- [ ] 설계 스트레스 테스트(Q1-Q6) 수행 완료?
- [ ] 소비자 영향이 식별되었으면 계획에 반영?
- [ ] 대안 패턴 최소 1개 제시?
- [ ] 리팩토링 작업이면 Anti-Pattern Constraints 작성?
- [ ] ⛔ 새 SPM 패키지 생성이면 Chore Step 포함? (.gitignore .build, Package.resolved, pbxproj 등록)
- [ ] ⛔ 모듈화 작업이면 Concern Classification 수행? (각 public type의 관심사가 모듈 책임에 부합)
- [ ] ⛔ 패턴 변환 Step에 Transformation Spec 작성? (원본 스레드/에러/추상화/언어 제약 확인)
- [ ] ⛔ Transformation Spec의 기술적 주장에 [verified: source] 태그가 있는가? (Default-Deny)
- [ ] ⛔ "실행 스레드"가 Zero-Exception 규칙을 준수하는가?
- [ ] ⛔ 요청 파라미터 키 목록이 원본과 일치하는가?
- [ ] 구조 결정 옵션 테이블 포함 + 사용자 보고 제시? (Workflow 모드면 `directionAlternatives` 병합 확인. 답습/미러링이면 3축 필수 — 45차)
- [ ] ⛔ 계획 기록 완료? (티켓 폴더: 파일, 저장 없이 진행: 건너뜀)
- [ ] 플랜 산문의 수치 · 건수 · `경로:줄` 주장에 출처를 달았는가? (F-185 — WARN 은 차단이 아니다. 줄마다 `[verified: 출처]` 나 code-context 행 참조를 달거나 주장을 고친다)
      Evidence: `python3 "${FZ_PLUGIN_ROOT}/scripts/plan_integrity_check.py" --plan-doc {WORK_DIR}/plan/plan-v{N}.md` → WARN 미검증 주장 {N}건 · WARN 대조값 없는 부재 주장 {M}건(같은 줄에 `[대조: …]` — 근거 `modules/cross-validation.md` § Negative-Result Gate)

> **Gate 증거 첨부** (H2 원칙 — self-check 보완): 결정론적 도구 출력이 있는 Gate 항목은
> `Evidence:` 행에 도구 결과 요약을 기록한다. self-check "완료?"보다 도구 출력이 신뢰할 수 있다.

---

## Phase 1.5: Swift Anti-Pattern Pre-block (Swift/iOS 프로젝트 한정)

> 발동: CLAUDE.md `## Architecture`가 Swift/iOS 지정 + Plan에 SwiftUI/Concurrency/패턴 변환 포함 시 필수. 비Swift/iOS는 스킵.
> 본문: `modules/swift-anti-pattern-preblock.md` 참조 (Level 3) — 3 원칙(P1 SwiftUI 결정 / P2 Concurrency isolation / P3 패턴 변환 보존) + 각 원칙 token + Few-shot.

### Gate 1.5: Swift Anti-Pattern Pre-block 통과
- [ ] Swift/iOS 프로젝트 + SwiftUI/Concurrency/패턴 변환 plan? (해당 시 `modules/swift-anti-pattern-preblock.md` Read 후 진입)
- [ ] P1 SwiftUI 결정 명시? (owner / availability / View 책임)
- [ ] P2 Concurrency isolation 범위 결정? (scope / 병렬화 / continuation 정당화)
- [ ] P3 패턴 변환 시 원본 동작 보존? (스레드 / defer-await / enum catch)
- 1건 미해결 → ⛔ Phase 2 차단

> 발동 시 행동: `modules/swift-anti-pattern-preblock.md` Read + `modules/plugin-refs.md` 역방향 트리거 섹션 강제 참조 + 3 원칙 점검표 통과 후 Phase 2 진입.

---

## Phase 0.7: Sprint Contract (T2-B · 실행 절차 5.5 · 5.7)

> 발동: `modules/sprint-contract.md` § 발동 조건(정본 — full 에서 Phase 1 을 마친 잠정 플랜으로 판정한다). 미발동(light 포함)이면 이 Phase 와 Gate 0.7 은 해당 없음 · 발동해도 직전 decide 가 `skip` 이면 `[GPT 미사용 — 사유]` 로 대신하고 Phase 2 로 간다.

Phase 번호(0.7)는 이력상 이름이다 — 실행은 Phase 1 · 1.5 뒤 · Phase 2 앞이다(실행 절차 5.5 · 5.7). Gate 1 · 1.5 는 잠정 플랜(plan-v{N})을, Phase 2 는 합의본을 반영한 plan(다시 만들었으면 plan-v{N+1})을 판정한다. GPT 가 잠정 플랜 + `directionVerdict` 로 "성공 기준" Sprint Contract 작성 → Claude 동의/수정 → 합의본 반영 · 재생성(5.7) → Phase 2. 구현 전 기준 합의라 사후 수정 비용이 준다.

- 절차: `modules/sprint-contract.md` §절차 (④ · ⑤)
- Schema: `modules/sprint-contract.md` §Schema (yaml: success_criteria + anti_criteria + scope_boundary)
- Lead Decision: **agree** → 5.7 / **modify** → GPT re-verify 1회 (한도) → 5.7 / **reject** → 실행 절차 4 의 사용자 확인으로 (거부 사유를 싣는다)

### Gate 0.7: Sprint Contract Agreed

- [ ] GPT Sprint Contract 작성 완료? (`sprint-contract-gpt.md`)
- [ ] 모든 SC가 measurable + binary 판정 가능?
- [ ] anti_criteria 명시? (제거/리팩토링 작업 시)
- [ ] Lead 동의 (agree) 또는 modify 후 합의?
- 미통과 시 → ⛔ 5.7 재생성 · Phase 2 진입 차단

> Phase 0.7 출처: Anthropic Harness Engineering 패턴 B (2026-03) + Plan v3.1.3 §T2-B. 학술 근거: `modules/cross-validation.md` §이론 근거 (Generator≠Evaluator + MoA collaborativeness).

---

## Phase 2: Plan Validation

> **병렬 실행 계약** (⛔ `verify` 와 `verify-gates` 는 서로를 기다리지 않는다 — 실측: 순차 호출 시 고 tier 8~10분/회가 직렬로 누적된다):
> 1. **불변 입력** — 두 호출은 같은 plan·같은 원장 스냅샷을 읽고 서로의 산출을 입력으로 쓰지 않는다. 입력이 바뀌면 병렬 전제가 깨지므로 호출 전에 파일을 확정한다.
> 2. **별도 출력** — `plan/gpt-verify.json` · `plan/gpt-verify-gates.json` 으로 파일을 분리한다(같은 파일에 쓰면 뒤 호출이 앞을 덮는다).
> 3. **양쪽 완료 대기** — 두 로그에 종료 표시가 모두 나온 뒤 판정한다. 한쪽만 보고 진행하면 나머지가 조용히 버려진다.
> 4. **schema 검증 후 사용** — 각 응답을 `--output-schema` 계약으로 받고, `verify-gates` 는 `gate_check.py --verdict-check` 사후 대조까지 통과해야 판정으로 인정한다(⛔ 게이트 수 ≠ 판정 수이면 미판정).
> ⛔ 버전 불일치(호출 사이에 plan 이 수정됨) 시 **재검증**한다 — 옛 plan 에 대한 판정을 새 plan 의 승인 근거로 쓰지 않는다.
> ⊕ 2.7 독립 플랜을 띄웠으면(light · full 기본) `verify` 자리를 **resume 교차**가 맡는다 — 4.5 차이표(`plan_divergence.py --out`)를 P_VERIFY 의 플랜 본문 뒤에 붙여 함께 넘긴다 — kind `verify-cross`(`FZ_GPT_ARTIFACT=plan FZ_WORK_DIR={WORK_DIR} gpt-call.sh verify-cross --audit {감사}`)가 독립 플래너 세션을 `resume --session-file {감사 sessionFile}` 로 이어 같은 Q1–Q8 · `gpt_review_schema` 로 검증한다(`modules/fz-gpt-subcommands-core.md` § resume 교차). 위 네 계약은 그대로이고 `verify-gates` 와 동시에 돈다. 세션 파일이 없으면 기본 `verify` 다.

### 절차

```bash
bash "${FZ_PLUGIN_ROOT}/scripts/gpt-choice.sh" decide   # 직전 판정(modules/gpt-strategy.md § 단계 실행 판정 — 켬이면 필수): run·config → 아래 verify ∥ verify-gates · skip → [GPT 미사용 — 사유] + 원장 판정은 gpt-strategy.md § fz-plan 원장 · ask → 질문 → set → 다시 decide
검증 도구로 계획 검증 위임   # core § verify ∥ § verify-gates 를 ARTIFACT=plan · WORK_DIR={WORK_DIR}(작업 폴더가 없으면 빈 값 — 세션 원장) 로 — modules/fz-gpt-subcommands-core.md 호출자 표
```

3.1. **⛔ draft 원장 생성** (WORK_DIR 존재 — light · full 모두 — `modules/gates.md` 배선 1):
   Phase 1 반환의 `steps[]`를 JSON으로 임시 기록한 뒤 변환한다 — 실행 절차 5.7 이 원장을 이미 다시 만들었으면 그 원장을 그대로 쓴다(반환 `steps[]` 로 덮어쓰지 않는다 — Phase 2 는 합의본 스냅샷을 읽는다). ⛔ **이 단계가 없으면 원장이 생기지 않아 배선 2·3이 전부 no-op이다.**
   Step 마다 `complexity`(1-5 · `modules/complexity.md`)를 싣는다 — Workflow 반환에 없으면 Lead 가 채운다. fz-code 모드 게이트가 이 값으로 full 여부를 재고, 없으면 그 구현은 light 다(F-587). `verify` 는 명령으로 판정하면 `{kind:'command', criterion, command, expect}`, 사람 확인만 되면 `{kind:'manual', criterion}` 이다 — 명령 판정이 기대 표 · fixture 파일에 기대면 `pin: [경로]` 를 함께 싣는다(원장 `PIN:` · 승인 뒤 그 파일이 바뀌면 거부)(칸 정의 `workflows/plan-lean2.js` VerifySpec · 원장으로 옮기는 규칙은 위 배선 1).
   ```bash
   python3 "${FZ_PLUGIN_ROOT}/scripts/gate_check.py" \
     --from-plan {WORK_DIR}/plan/steps.json --root {WORK_DIR} --out {WORK_DIR}/gates/plan.draft.md \
     [--impl-root {구현 트리}]
   ```
   입력 파일은 `{steps:[…], rtm:[…]}` 객체 또는 steps 배열이다 — 다른 최상위 모양은 exit 2 다(F-346). 코드가 WORK_DIR 밖 형제 워크트리에 있으면 `--impl-root` 를 붙인다 — CHECK 는 `FZ_IMPL_ROOT` 로 그 트리를 받는다(F-347). 생성 뒤 나오는 `⚠️` 경고(제목 · 기준 토큰 · 체인 · 산출물 · RTM · MANUAL 사유)는 `modules/gates.md` 배선 1 이 정본이다 — 경고를 읽고 steps 를 고친 뒤 다시 만든다
   `FZ_PLUGIN_ROOT`는 `scripts/resolve-plugin-root.sh`로 해석한다 — ⛔ 상대 경로(`scripts/…`)는 대상 레포에 그 파일이 없어 exit 2(인프라 통과)로 **조용히 강제력이 사라진다**.

3.2. **⛔ 게이트 판정** (draft 원장이 있을 때 — `modules/gates.md` 배선 1):
   Phase 1에서 만든 `{WORK_DIR}/gates/plan.draft.md`를 검증 입력에 **포함**한다. 원장이 Phase 3에서 만들어지면 Phase 2 평가자가 볼 `CHECK:`가 없다 — draft가 먼저인 이유다.
   **기존 계획 검증(`verify`)을 대체하지 않는다** — `verify-gates`를 **추가 호출**한다. gate_verdict 스키마엔 `issues`·`verdict`가 없어 교체하면 Issue Tracker·scope challenge·Gate 2 입력이 사라진다. 절차: `modules/fz-gpt-subcommands-core.md` § verify-gates(`ARTIFACT=plan` · `WORK_DIR={WORK_DIR}` · `LEDGER={WORK_DIR}/gates/plan.draft.md`)
   - 요구: 게이트마다 판정 1행. ⛔ **통과한 게이트도 표현**해야 N/N 대조가 성립한다
   - ⛔ **사후 대조 의무** — 눈으로 하지 않는다: `python3 "${FZ_PLUGIN_ROOT}/scripts/gate_check.py" --verdict-check {응답.json} {WORK_DIR}/gates/plan.draft.md --record {WORK_DIR}/gates/verified.json --prompt-file {verify-gates 프롬프트}`
     게이트 수·id 집합·중복·summary 합계를 판정한다. exit 1이면 재호출 1회(core § verify-gates 의 사후 검증 블록 — `FZ_GPT_RECALL=post-check` 는 그 라운드를 잇고 라운드를 쓰지 않는다) 후 **미판정으로 기록** — 조용히 통과시키지 않는다
   - `--record` 는 통과한 응답이고 원장 본문이 프롬프트에 글자 그대로 있을 때만 accept 게이트의 계약(검증 해시 · PIN 내용 · RELEASE_PROCEDURE)을 기록한다 — revise 도 계약과 함께 기록하고(전체 원장이라 지문이 없어 fz-review 5.5 가 다시 싣는다) demote_to_manual 은 그 id 의 앞 기록을 지운다. 기록은 계약 해시로 대조하므로 같은 PIN 의 확정본으로 이어지고, fz-review 5.5 `--verify-scope` 가 이 기록으로 바뀌지 않은 게이트를 뺀다(F-826)
   - 판정 축: measurement_fit(제목이 말하는 걸 측정하나) · noninteractive · rerunnable · determinism · side_effects
   - `verdict: revise`는 CHECK/EXPECT 수정, `demote_to_manual`은 명령 판정 불가 — 억지 command보다 정직하다
   - 게이트 수 ≠ 판정 수이면 **미판정**이며 통과가 아니다

3.5. **⛔ 검증 결과 기록** (항상):
   - 티켓 폴더(WORK_DIR) 활성: `{WORK_DIR}/plan/verify-result.md`에 verdict + 이슈 요약 기록

### Gate 2 전제조건
- 검증 verdict가 `approved` 또는 사용자 승인

---

## Phase 3: Feedback Integration
### 절차

1. **피드백 심화 분석**:
   - `mcp__sequential-thinking__sequentialthinking` → 이슈별 심각도 분류 (seq 목록✗ 이면 같은 분해를 표로 직접 쓴다)
     - **Critical**: 즉시 수정 필수
     - **Major**: 수정 권장
     - **Minor**: 선택적 수정

1b. **⛔ Scope Challenge (이슈당 필수)**: 각 GPT 이슈를 플랜에 반영 전 `modules/scope-challenge.md` Q-S1~S4 실행 → `scope_disposition` 분류. Lead는 GPT 결과를 **읽기 전** 독립 판정 후 비교 (Generator≠Evaluator).

2. **요구사항 일치 검증** — 항목마다 요구 원문(사용자가 고른 구성 포함)과 계획이 정한 하위 선택을 나란히 놓는다. 다르면 요구대로 바꾸거나 3 의 질문에 올리고, '고침' 표기는 요구 문장대로일 때만 쓴다 · 요구가 이름으로 든 파일이 어느 Step 파일 목록에도 없으면 같은 처분이다(F-651):
   - `mcp__sequential-thinking__sequentialthinking` → 수정 전후 요구사항 부합도 단계별 비교 (seq 목록✗ 이면 같은 분해를 표로 직접 쓴다)

3. **사용자 의사결정** (AskUserQuestion) — ⛔ 질문문에는 결정마다 무엇이 사라지는가(기능 · 검증 단계 · 폴백) · 그 손실을 쟀는가(재지 않았으면 그렇다고 · 근거가 쓰임 수치뿐이면 '못 씀' 과 '안 시킴' 을 가르는 값싼 측정을 먼저) · 대안을 싣는다 — 결정의 이름 · 번호만 싣지 않는다. 답을 받은 뒤 찾은 손실과 계획의 '남는 틈 · 닫지 않았다' 가운데 사용자가 고를 것(완전성을 요구받은 과제면 남긴 틈 전부)도 이 질문에 다시 올린다(F-648). '닫지 않았다' 를 적기 전에 같은 문제를 푸는 기존 2차 계층(훅 · 강제 장치)을 저장소에서 한 번 찾는다(F-658). 선택지:
   - 수정 후 Phase 2 재검증
   - 현재 계획으로 구현 진행
   - 추가 논의
   ⛔ Gate 2 절 WARN 줄은 질문 전에 재측정(F-1230) — `plan_integrity_check.py --plan-doc` 이 그 절의 미검증 주장 수를 따로 낸다.

4. **⛔ 계획 기록** (항상 — compact recovery 필수 + `/fz-code` Phase 0.4 핸드오프 소스인 `{WORK_DIR}/plan/` 파일):
   ⛔ **이슈 0건 승인이어도 이 기록은 발화한다.** `### Gate 2 전제조건`이 본 Phase보다 앞에 있어, 피드백이 없으면 본 Phase를 건너뛰어 `plan-final`이 생성되지 않는 경로가 생긴다.
   - **WORK_DIR 존재(티켓 폴더 또는 NOTASK)**: `plan-v{N+1}.md` 생성 + 최종 승인 시 `plan-final.md` + `index.md` 업데이트
     ⛔ **`plan-v{N}` 은 변경 이력이고 `plan-final.md` 는 승인본이다 — 승인 시 `plan-final.md`·`plan/steps.json`·`gates/plan.md` 를 같은 버전으로 완전 재생성한다**(해당 구역만 고쳐 쓰는 것도 허용 — 요구는 *결과가 단일 최신 상태*라는 것).

4.5. **⛔ 원장 확정** (draft 원장이 있을 때): Phase 2 판정(3.2)을 반영해 `gates/plan.draft.md` → `gates/plan.md` 로 복사하고, 실행 게이트마다 `SIDE_EFFECTS: none|tmp|writes — <사유>` 를 원장에 선언한 뒤 무변경 트리 기준선을 먼저 잰다 — `python3 "${FZ_PLUGIN_ROOT}/scripts/gate_check.py" --baseline-probe {WORK_DIR}/gates/plan.md`(none · tmp 만 돈다 · 허용 밖 PASS = exit 1 → 그 게이트를 고치거나 의도면 `--allow-pass <id>` · WARN 의 TIMEOUT 은 실측 소요로 다시 정한다 · 잴 수 없으면 확정에 `--no-baseline <사유>`). 기준선 소요(실측)는 일정과 구현 진입 목록에 싣는다 — 늦게 재면 착수가 그만큼 밀린다(F-666). 이어 `python3 "${FZ_PLUGIN_ROOT}/scripts/gate_check.py" --finalize {WORK_DIR}/gates/plan.md` 를 돌린다 — 실행 게이트마다 `APPROVED_ORACLE_HASH` 도장을 찍고 `APPROVED: yes` 를 남긴다. ⛔ 도장이 없으면 승인 계약이 존재하지 않는다(검사는 있으나 발급이 없어 한 번도 발화하지 않았다). `revise`는 CHECK/EXPECT 수정, `demote_to_manual`은 `MANUAL:`로 전환. 이어 `python3 "${FZ_PLUGIN_ROOT}/scripts/gate_check.py" --set-state planned {WORK_DIR}/gates/plan.md` — 승인·미착수라 Stop hook 이 ABANDON 없이 통과시킨다(진행 기록이 있으면 거부 · `/fz-code` Phase 0.4 가 `active` 로 연다). 확정 후 `python3 "${FZ_PLUGIN_ROOT}/scripts/gate_check.py" --status {WORK_DIR}/gates/plan.md`.
   exit별 행동 — `0` 진행 · `1` 미충족 보고 후 진행(작업 중 정상 상태) · `2` **인프라 경고 후 진행**(경로·인터프리터 문제이지 원장 결함이 아니다) · `3` **미통과 차단**(확정 원장이 계약을 위반하면 안 된다).
   ⛔ 상대 경로 금지 — 설치된 플러그인에서 대상 레포에 파일이 없어 exit 2로 떨어지고, exit 3만 차단하는 규칙 하에서 **invalid ledger 검증이 fail-open** 된다. 절차 정본: `modules/gates.md`

5. **Refactoring Mode 감지 (P0-light)**: intent-triggers에 리팩토링/치환/흡수/migration 매칭 시 AskUserQuestion 1회 — "이 작업은 리팩토링 감지. refactoring-aware 분류(Q-S5 Appendix 활성)를 적용할까요?" 사용자 예 시 Q-S5 활성, 아니오 시 기존 flow.

### Gate 2: Validation Passed
- [ ] Critical 이슈 모두 해결?
- [ ] 사용자 승인 완료? — 질문문은 Phase 3 의 3 꼴(F-648)
- [ ] 수정된 계획이 요구사항과 일치?

---

## Few-shot 예시

```
BAD (구조 분해 부족):
## 계획: 새 OrderDetail 화면 추가
Step 1: OrderDetailRIB 만들기
Step 2: API 연동
Step 3: UI 구현
→ 영향 분석 없음, Step이 막연

GOOD:
## 계획: 새 OrderDetail 화면 추가
### 영향 분석
- 변경: HomeInteractor (라우팅), HomeRouter (child 추가)
- 생성: OrderDetail{Builder,Router,Interactor,ViewController}
- 참조: OrderRepository (기존), OrderUseCase (기존)
### Steps
Step 1: OrderDetailBuilder 생성 (DI: OrderRepository, ReceiptCacheUseCase)
Step 2: HomeRouter에 OrderDetail attach/detach 추가
Step 3: OrderDetailInteractor → OrderUseCase → OrderDetailPresenter 데이터 흐름
Step 4: OrderDetailViewController SwiftUI 기반 UI
### 리스크 매트릭스
| Q1 다중성 | OrderDetail이 여러 진입점(Home/Search/MyPage)에서 호출 | listener 프로토콜 통일 필요 |
```

```
BAD (실측 없는 제약 가정):
CLI flag 존재를 가정하고 Plan 차원에 포함 → probe마다 Plan 무력화·재작성 사이클.

GOOD:
Phase 0c에서 3 axes(존재 / 권한·경계 / 결과 contract) 분류 → 미검증은 /fz-discover 선행 후 차원 포함.
```

```
BAD (변환 스레드 미명시):
PromiseKit .done → async Task 변환에 스레드 명시 없음 → 원본 main queue 유실, UI regression.

GOOD:
Transformation Spec "실행 스레드: main(@MainActor)" + [verified] 태그 → 구현이 @MainActor 보장.
```

> 테스트 케이스 · 시나리오: `references/test-spec.md` (§ SKILL.md 에서 옮긴 테스트 케이스)

## Boundaries

**Will**: 요구사항 분해, 영향 분석, Serena 탐색, 구현 계획 출력, 계획 검증
**Will Not**: 코드 수정 (→ /fz-code), 빌드 실행 (→ /fz-code)

## 에러 대응

| 에러 | 대응 | 폴백 |
|------|------|------|
| Serena 연결 실패 | Grep + Glob 폴백 | 수동 탐색 |
| Context7 실패 | WebSearch 폴백 | 문서 직접 검색 |
| 검증 실패 (GPT verify) | 새 컨텍스트 에이전트 1회(`fz:review-correctness` · 읽기 전용 · 모델 명시)에게 GPT 에 보내려던 검증 프롬프트(`$P_VERIFY` — 계획 본문 + Q1–Q8 · `modules/fz-gpt-subcommands-core.md` § verify)를 브리프로 넘겨 같은 질문으로 계획을 검증한다(구현 대조가 아니다) · 결과 표지 `[fresh-context: claude]`(동종 검증) | 에이전트도 못 띄우면 `[검증 불능 — 사유]` + 사용자 고지 |
| Workflow 준비 실패 · scriptPath 거부 | `guides/skill-authoring.md` §12 우회 계약 — 0단계 준비(경로 판정 · self-contained · cp · `cmp -s`)가 비0 이면 부르지 않는다. 준비한 복사본까지 거부되면 원본 경로로 낮추지 않는다 | 사용자 에스컬레이션(L4) — ⛔ **SOLO 폴백 아님** |
| **advisor 스톨** (워커가 advisor 호출 → 응답 없이 런타임이 6회 시도 · 관측: 첫 시도 37.5분, 재시도마다 15~17분) | ⛔ **결정론 차단 불가** — `agent()` 에 도구 제외·타임아웃 옵션이 없고 `agentType` 의 `tools:` 도 advisor 를 막지 못한다 [verified: 프로브 `wf_00000000-008`]. OVERRIDE 문구가 유일한 완화이고 **잔여 위험을 수용한 상태다**(실측 최악 117분). 판정 데이터(F-161·F-191): 문구 없음 13 run/78 agent 에서 advisor 66회, 문구 있음 65 run/318 agent 에서 0회 — 관측 연관이다. 두 구간은 advisor 모델과 워커 세대도 함께 다르다(교란). 같은 조건 대조군이 없어 인과는 미확정이다. 삭제 조건은 '문구 든 실행에서 호출이 줄지 않음' 이고, 결론은 **삭제 조건 미충족 = 유지**다. 측정 수단은 `fz_wf_metrics.py --wf` 의 `advisor_stalled`(결과 없는 호출 수)다 — `advisor` 열은 결과 블록만 세어 스톨 run 을 0 으로 읽는다 | 세션 `advisorModel` 해제 — ⛔ Lead 의 advisor 도 함께 사라진다 |

## Completion → Next

Gate 2 통과 후(완료 보고 직전 기록 `run_metrics.py end` — `modules/mode-gate.md` § 기록):
```bash
/fz-code "검증된 계획대로 구현해줘"
```
