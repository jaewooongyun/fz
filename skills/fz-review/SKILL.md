---
name: fz-review
description: >-
  자기 코드 3중 검증(Claude+GPT+셋째 검증) + 역방향 검증.
  예: 리뷰해줘, 검증해줘, 품질 확인, 괜찮아?, 내 코드 봐줘 (비사용: 팀원 PR → 사용자가 /fz-peer-review 로 직접 실행, 직접 수정 →fz-fix)
user-invocable: true
argument-hint: "[리뷰 대상 설명] [light|full] [--render] [--gpt-independent]"
allowed-tools: >-
  mcp__plugin_fz_serena__activate_project,
  mcp__plugin_fz_serena__find_symbol,
  mcp__plugin_fz_serena__find_implementations,
  mcp__plugin_fz_serena__find_referencing_symbols,
  mcp__plugin_fz_serena__get_symbols_overview,
  mcp__sequential-thinking__sequentialthinking,
  mcp__plugin_fz_serena__get_diagnostics_for_file,
  LSP,
  Bash(grep *), Bash(cp *), Bash(cmp *), Bash(*/scripts/gpt-call.sh*), Bash(*/scripts/gpt_independent.sh*), Bash(*/scripts/gpt-exec.sh*), Bash(*/scripts/gpt-choice.sh*), Bash(python3 */scripts/*), Read, Grep, Glob, Workflow
metadata:
  provides: [review-results]
  needs: [code-changes]
  intent-triggers:
    - "리뷰|검증|품질|검토"
    - "review|validate|quality|check"
---

# /fz-review - 리뷰 + 품질 보증 스킬

> **Sources (last audited: 2026-09-21 — **인용 정합 축**(arxiv ID 형식 56종 이상 0 · 교차 파일 주장 일치 · 레지스트리 등재)):** arxiv 2512.20845(MAR) · `code.claude.com/docs/en/{best-practices, sub-agents}`. ⚠️ 이 감사에서 **레지스트리 미등재 4종** 발견 — `2510.05381` · `2510.07777` · `2512.20845` · `2601.15300` (`guides/llm-references.md` · `guides/harness-engineering.md` §참고문헌 둘 다에 없다). ⛔ **원문 재조회는 포함하지 않았다** — 외부 페이지가 바뀌었는지는 이 감사의 범위 밖이다.

> **행동 원칙**: 3중 검증(Claude+GPT+셋째 검증)으로 코드 품질을 확보하고, GPT 역방향 검증으로 피드백 반영을 정량화한다. 검증 결과가 기준 미달이면 반복 개선한다.
>
> **자산 추가/수정 시 가이드 명시 참조 의무**: 본 스킬 또는 메모리에 새 항목을 추가/수정 시 `guides/skill-authoring.md` + `modules/memory-guide.md` 사전 참조. **Decision Tree (evidence ≥ 3 sessions) + 태깅 (`[skill:][status:][priority:]`) + MEMORY.md 200줄 한도** 모두 검증. 사후 catch 방지 (Layer 1+2+3 systematic weakness 차단).

## 개요

> ⛔ Phase 0 (Work Dir Pre-flight) → Phase 5 (3중 검증: Serena // /fz-gpt review // 셋째 검증(sc-analyze · 없으면 새 컨텍스트 에이전트)) → Phase 5.5 (/fz-gpt validate) → Rate gating(**N≥10 시**) → Phase 7 완료 | Phase 6 (개선) → 반복
> 루프 프리미티브: Evaluator-Optimizer + Multi-Attempt Retry (H6, Inside the Scaffold)

3중 검증(Claude+GPT+셋째 검증(sc-analyze · 없으면 새 컨텍스트 에이전트)) + 역방향 검증 + Reflection Rate 정량화.
⛔ **threshold gating은 `N≥10`에서만** — `N<10`은 `preliminary`(measurement only, verdict 보류)다. **정본 = `modules/cross-validation.md §Reflection Rate threshold`** (`:203` `N<10 → verdict 보류` · `:212` `N≥10에서만 ≥80% gating, N=0이면 vacuous pass`). 본 스킬은 정본을 인용하며 자체 임계를 정의하지 않는다.

> 이론 근거: MAR — Multi-Agent Reflexion (arxiv 2512.20845) — **acting/diagnosing/critiquing/aggregating 역할 분리**가 단일 에이전트 self-review보다 정확도 높음. fz의 Claude(acting) + GPT(critiquing/diagnosing) + Lead(aggregating) 역할 분리와 구조적 정합.
> 보강 근거: OpenCodeReview (arxiv 2608.09290 [arxiv preprint, 2026-08]) — 리뷰 에이전트의 약점은 *"non-determinism--unbounded tool use makes review outcomes unstable"* 이고, 결정론 쪽으로 옮긴 구성이 SEM-F1 최대 2.17x · 토큰 5-15x 절감 → fz 리뷰 루프가 판정을 스크립트 oracle(게이트)에 두는 근거.

```bash
/fz-review "구현한 코드 리뷰해줘"     /fz-review "현재 Reflection Rate 얼마야?"
/fz-review "GPT 피드백 반영, 재검증" /fz-review "Gate 5 통과 확인해줘"
```

## light 모드 (기본 경로 — 모드 게이트 `modules/mode-gate.md`)

진입: 실행 절차 1.5 에서 light 를 고르거나 명시 인자 `light` · 신호어(정본 `modules/mode-gate.md` § 신호어).
- review-live 를 띄우지 않고 Phase 5 Lead 3중 검증 · Phase 5.5 역방향 검증 · Reflection Rate 를 그대로 한다 — GPT 단계는 full 과 같다(끈 세션이면 `[GPT 미사용]`) · 산출물도 full 과 같다
- ⊕ `--gpt-independent` 면 실행 절차 2.5 를 Workflow 없이 그대로 background 로 띄운다(`locatedFindings` 는 없다). 4.5 병합의 `--claude` 는 Lead 발견을 `{WORK_DIR}/review/lead-findings.json` 으로 쓴 파일이다(형식 · `line_range` · evidence 인용 규칙 `modules/fz-gpt-subcommands-aux.md` § review — Lead 순서 4) · 작업 폴더가 없으면 이 파일 · 런처 `--out-dir` · `--deny` 셋 다 실행 절차 1 의 임시 폴더를 쓴다(그 폴더를 deny 해 런처가 Lead 발견을 읽지 못하게 한다) · 검증 2 기본 GPT review 는 부르지 않는다(병합이 대신한다)
- 셋째 검증(검증 3)도 full 과 같다 — 경로 판정 · 두 표지 · sc 가 없을 때의 새 컨텍스트 에이전트가 그대로다(sc 가 없다고 건너뛰지 않는다)
- ⛔ **구조 축은 Lead가 직접 적용** — Workflow 의 `args.structuralContext` 경로가 없다 (`modules/review-structural-axes.md` §3+§4 Read). craft 를 쓰기로 했을 때만(R-B 기본 off) §6(F~J)과 규칙 레코드 · axisCoverage 표를 더한다
- 점검 카탈로그: `templates/check-catalog-review.md` 를 Read 해 리뷰 산출물에 대 본다(Workflow 워커 · GPT 역할 스킬과 같은 정본 — 공용 블록). `catalogHits` 인자를 주면 리뷰 산출물에 `## 점검 카탈로그 판정` 표(id · target · verdict — verdict 는 hit · clear · unchecked 중 하나 · 해당 없는 항목은 표에서 빼고 한 줄로 적는다)를 남기고 `python3 "${FZ_PLUGIN_ROOT}/scripts/check_catalog_hits.py" <review 산출물> --catalog "${FZ_PLUGIN_ROOT}/templates/check-catalog-review.md"` 로 잰다
- 단 산출물이 전수/카운트/부정 주장 포함 시 Coverage Gate(cross-validation.md §Coverage Gate) 적용 — light에서도 생략 불가 (검증 경계) ⛔ **그중 부정 주장(0건·부재·"~뿐")은 §Negative-Result Gate 도 함께 적용**(positive control + exit code) — Coverage Gate 는 *범위*(N 중 M)를 보고 Negative-Result Gate 가 *도구 유효성*을 본다. **N 자체가 오측정이면 0/0 으로 통과한다**(`skills/fz-peer-review/SKILL.md` Synthesize 인용)
- compact 뒤 절차가 보이지 않으면 이 SKILL.md 를 다시 Read 한다

## Prerequisites

- 팀 에이전트 모드(Workflow pilot)는 네이티브 Workflow 도구 가용 환경 필요 — 미가용 시 SOLO 3중 검증 폴백 (⛔ **도구 부재** — 실행 중 실패와 다른 축이다. 실행 중 실패는 `guides/skill-authoring.md` §12 판별 표)
- ⛔ **GPT 단계마다 직전**(2.5 독립 첫 패스 · Phase 5 검증 2 · 5.5 validate · verify-gates · probe): `gpt-choice.sh decide` 한 줄로 분기한다(`modules/gpt-strategy.md` § 단계 실행 판정) — `ask` 면 § 모델·effort 선택의 `options` → `set` 후 다시 decide · `skip` 이면 그 자리에 `[GPT 미사용 — 사유]`. 호출에 모델·effort 를 적지 않는다 · 정문 exit 19(`GPT-ROUNDS:` 재검증 라운드 거부)면 다시 부르지 않는다 — `same-input` 은 stderr 가 가리킨 직전 판정 파일을 쓰고, 그 밖(`budget-exhausted` · `recall-used`)은 그 키를 미해결로 보고한다(`python3 "${FZ_PLUGIN_ROOT}/scripts/gpt_rounds.py" status --work-dir {WORK_DIR}` — 통과 아님 · 정본 `modules/cross-validation.md` § 재검증 라운드 상한)

## 모듈 참조

| 모듈 | 용도 |
|------|------|
| modules/session.md | 세션 감지, Issue Tracker 연동 |
| modules/build.md | 빌드 검증 |
| modules/execution-modes.md | LOOP + SIMPLIFY 실행 모드 |
| modules/plugin-refs.md | Swift 플러그인 참조 (SwiftUI/Concurrency) |
| modules/rtm.md | RTM 검증 — Phase 4.5에서 Req-ID 상태 확인 |
| modules/native-agents.md | L3 에이전트 스폰 — Phase 5 병렬 검증 |
| modules/safety-audit.md | 검증 4-J Concurrency Safety Audit — 역방향 안전성 감사 |
| modules/uncertainty-verification.md | 4-K enforcement — [verified] 없는 주장 violation 판정 |
| modules/cross-validation.md | 검증 게이트 + 외부 피드백 검증 + 런타임 주장 검증 + Coverage Gate + Reflection Rate 정본 |
| modules/review-structural-axes.md | 구조 판정 5축 (fz-peer-review 공유). ⛔ Phase 5 전 **Read 후** §3+§4를 `args.structuralContext`로 전달 — arch 렌즈에만 주입 |

## 스택 스킬 (있으면 쓴다 · 없어도 진행)
> 상태 줄의 `스택 스킬` 에 이름이 있거나 Swift 파일을 다루는 경우에만 `modules/stack-skill.md` 를 따른다(부르기 · 읽을 참조 · `## 스택 스킬 판정` 칸 — light 포함).
> 워커에는 Skill 도구가 없다 — full 모드에서는 부른 뒤 `스택 스킬 요구 사항`(그 스킬이 이 변경에 요구하는 것 몇 줄 · 출처 스킬 이름과 함께)을 워커에게 가는 기존 통로에 싣는다: 의도 맥락(`intentContext`)의 참조 가이드 칸 — 출처가 있는 바깥 요구만 싣는다(실행 절차 2 의 '자기 설계 판단은 넣지 않는다' 그대로).

## 팀 에이전트 모드 (Review Squad)

> 팀 모드 규칙 정본: `guides/skill-authoring.md` §12 (Workflow 규약 + 실패 복구 사다리 L1~L4)

> Live Review 패턴은 `workflows/review-live.js` 가 평탄화 구현한다.
> 스크립트: `workflows/review-live.js` (플러그인 루트 상대) — agents/의 review-arch·review-quality·review-counter 정의를 agentType(`fz:`)으로 재사용. 규약: `guides/skill-authoring.md` §12.

### 실행 절차 (Lead)

> ⛔ **Workflow 먼저 기동** — Workflow 는 백그라운드로 돈다. args(1 · 2)가 확정되면 곧바로 띄우고, 입력이 아닌 일(외부 자문 · 참조 무결성 확인 · L3 에이전트)은 Workflow 가 도는 동안 한다 — 방향이 아직 정해지지 않았을 때만 자문을 먼저 한다. GPT 독립 첫 패스(2.5)는 백그라운드 한 줄이라 그대로 직전에 둔다(S22). 실측(R-C 18 run): 기동 앞 자문이 16 run 에서 102~283s 를 Workflow 앞에 붙였다
1. **리뷰 대상 기록**: diff를 `{WORK_DIR}/review/diff.patch`로 기록 (untracked 신규 파일은 `git diff --no-index /dev/null {file}` append). 작업 폴더가 없으면 diff 는 임시 폴더(`mktemp -d`)의 `diff.patch` 에 쓰고, 그 절대 경로를 이 단계 · 1.5 · 검증 3 브리프의 diff 경로로 그대로 쓴다. **대형 diff는 args가 아닌 파일 경로 전달** (§12) · ⛔ 기록 뒤 `python3 "${FZ_PLUGIN_ROOT}/scripts/check_review_diff.py" --diff {WORK_DIR}/review/diff.patch --repo {GIT_ROOT} --work-dir {WORK_DIR}` — exit 1 이면 `MISSING` 신규 파일을 덧붙이고 다시 돈다(F-270: 신규 파일을 빠뜨려 변경의 60% 가 리뷰 밖에 있었다) · `MISSING-DELETED` 면 diff 를 `git diff HEAD` 로 다시 뜬다(`git add -N . ; git diff` 꼴은 지운 파일을 잃는다 · F-724) · exit 2 는 대조 불가(통과 아님)
1.2. **이동 후보 표시**: `python3 "${FZ_PLUGIN_ROOT}/scripts/check_moved_code.py" {BASE} WORKTREE --repo {GIT_ROOT}`(리뷰 대상이 커밋 범위면 `WORKTREE` 대신 그 끝 커밋) — `MOVE-CANDIDATE` 파일은 신규 코드로 읽기 전에 BASE 의 출처를 본다(F-078 · 신규성 판정은 사람) · `DUP-ADDED`(같은 변경이 만든 헬퍼를 쓰지 않고 본문을 다시 적은 꼴 · F-172) · `COPY-BLOCK`(새 파일이 선례를 값만 바꿔 복사한 꼴 · F-706)은 리뷰 지적 후보다
1.5. **모드 게이트** (`modules/mode-gate.md` — 명시 인자 · 신호어 · `/fz` 에서 명시로 고른 모드면 재지 않는다): `python3 "${FZ_PLUGIN_ROOT}/scripts/mode_gate.py" review --diff {WORK_DIR}/review/diff.patch --estimate review-live` 로 잰다 — 추천 full 일 때만 묻는다(그 밖은 묻지 않고 light + 통보 — `modules/mode-gate.md` § 언제 묻나 5 · 6). **light** 면 2~4.5 를 건너뛰고(⊕ `--gpt-independent` 면 2.5 는 그대로 띄우고 4.5 는 Lead 발견 JSON 으로 병합한다) Phase 5 Lead 3중 검증으로 간다(위 light 모드) · **full** 이면 이어간다 · 모드가 정해지면(묻지 않은 경로 포함) 기록 `run_metrics.py start`(`modules/mode-gate.md` § 기록)
   - ⊕ (`snapshotDir` · 기본 off) `bash "${FZ_PLUGIN_ROOT}"/scripts/review_snapshot.sh --repo {GIT_ROOT} --out {WORK_DIR}/review/snapshot-{run} [--base {ref}] [--rules {projectRulesPath}]` 폴더를 args `snapshotDir` 로 넘긴다 — 같은 base/ · head/ 를 독립 첫 패스 `--base` · `--head` 에 주면 두 패스가 같은 입력을 본다
2. **args 조립**: `diffPath`=diff 파일 절대 경로 / `intentContext`=변경 의도 + 대체 대상 + 참조 가이드(스택 스킬을 불렀으면 그 요구 사항 — 위 `## 스택 스킬`) (기존 Intent Context 계약 승계 — ⛔ `plan-final.md` 등에서 온 자기 설계 판단 · 위험 추정은 넣지 않는다: 렌즈가 내 판단을 확인만 하게 된다 · F-042) / `structuralContext`=`modules/review-structural-axes.md` Read 후 §3 축 + §4 경계 문구 (미전달 시 구조 축 미적용) / `effort`=1.5 `mode_gate.py` 결과 `effort.value`(lead-effort — null 이면 넣지 않는다 · `modules/mode-gate.md` § effort)
   - ⊕ (`judgmentSlots` · 기본 off — 이 워크플로의 옵션 묶음은 S25 판정 전까지 off) `judgmentSlots: true` 면 렌즈가 재지 않은 전제 · 한정 문구 · 동적 축 질문 답을 낸다 — 반환 `unverifiedPremises` 를 Phase 5 판정 입력으로 읽고, finding `limits` 가 있으면 그 지적은 suggestion 까지다(peer-review 병합기와 같은 규칙 · F-448 · F-178)
2.5. **(`--gpt-independent` · 기본 off) GPT 독립 첫 패스 — Workflow 직전 background 기동**(직전 `gpt-choice.sh decide` — `skip` 이면 띄우지 않고 병합은 `--gpt-unavailable`): `"${FZ_PLUGIN_ROOT}"/scripts/gpt-call.sh independent-review --diff {diff.patch} --deny {WORK_DIR} --arm gpt --run-id review --out-dir {WORK_DIR}/gpt-independent [--rules-index {원문 색인}] …` — 켜면 Workflow args 에 `locatedFindings: true` 를 함께 준다(위치 필드가 없는 발견은 병합에서 GPT 의 같은 지적과 묶이지 않는다). ⛔ 규칙 레코드(`projectRulesPath`)는 런처에 넘기지 않는다(exit 11). 경로는 **플러그인 루트 기준**. 순서 · 거부 규칙 정본: `modules/fz-gpt-subcommands-aux.md` § review — Lead 순서
2.8. **준비** (`guides/skill-authoring.md` §12 0단계 — 매 호출 · 경로 판정과 self-contained 확인 포함): `cp {플러그인 루트}/workflows/review-live.js {WORK_DIR}/review-live.js && cmp -s {플러그인 루트}/workflows/review-live.js {WORK_DIR}/review-live.js` 가 exit 0 일 때만 아래를 부른다 — 비0 이면 L4(⛔ 원본 직접 호출·SOLO 아님)
3. **Workflow 호출**: `Workflow({ scriptPath: '{WORK_DIR}/review-live.js', args })` — ⛔ 거부 시 SOLO 폴백 아님: `guides/skill-authoring.md` §12 우회 계약. 복사본은 2.8 준비가 매 호출 만든다(fz-plan 절차 2.5 와 같은 규칙)
   - Stage 1 독립 병렬(review-arch opus + review-quality opus — 동시 opus 2, Lead 세션 fable 별도) → Stage 2 id-기반 교차 severity 조정(opus) → Stage 3 review-counter DA(opus; okAreas 도전 포함, 항상 실행 — UC-14 승계) → 병합은 스크립트 binary 규칙. 총 5-call
3.5. **기본 GPT review 동시 기동**(F-473): Workflow 를 띄운 직후 Phase 5 검증 2 의 GPT review 를 background 로 함께 띄운다 — 입력이 diff 범위라 Workflow 반환을 기다릴 이유가 없다. 직전 `gpt-choice.sh decide` 가 `run` · `config` 면 `"${FZ_PLUGIN_ROOT}/scripts/gpt-call.sh" review --cd {GIT_ROOT} --out {WORK_DIR}/review/gpt-review.md --base {BASE}`(`modules/fz-gpt-subcommands-core.md` § review) · `skip` 이면 `[GPT 미사용 — 사유]`. 2.5 독립 첫 패스를 띄운 run 에는 이 단계가 없다(4.5 가 대신)
4. **반환 처리**: `mode:'workflow'` → findings(finalSeverity/crossVerdict/counterVerdict)를 Phase 5 결과로 통합. **false_positive/refute 플래그의 최종 기각은 Lead 판정** (live-review Lead 역할 보존) / `mode:'fallback'` → ⛔ **SOLO 직행 아님** — `guides/skill-authoring.md` §12 판별 표로 분기. SOLO 3중 검증은 **L4 사용자 승인 후**. 사유는 저장소 밖 로그 `${FZ_RUN_STATE:-~/.fz/runs}/experiment-log.md` 기록(규약: `experiment-log.md` 머리 문단) · (선택) 서로 독립인 조각 검사(조각마다 한 SHA 의 고정 트리로 판정 가능)를 따로 돌릴 때는 이 반환 **뒤에** `workflows/swarm.js` 를 부른다 — 준비 · 고정 트리 · 호출은 `guides/skill-authoring.md` §12 공용 읽기 전용 swarm 절 그대로다
   - ⛔ **심볼 도구 점검** (`mode:'workflow'` 반환 뒤 · swarm 을 따로 돌렸으면 그 runId 에도): `python3 "${FZ_PLUGIN_ROOT}/scripts/fz_wf_metrics.py" --mcp-audit --wf {runId 폴더명} --tools-md {WORK_DIR}/evidence/tools.md`(작업 폴더가 없으면 세션의 상태를 상태 기록 꼴 한 줄로 임시 파일에 적어 넘긴다 — `modules/symbol-tools-audit.md` § exit 2 일 때 볼 것) — exit 1 · 2 는 통과가 아니다 · 낱말마다 할 일은 `modules/symbol-tools-audit.md`
4.5. **(`--gpt-independent`) 병합**: 두 패스가 끝난 뒤 `python3 "${FZ_PLUGIN_ROOT}/scripts/review_merge.py" --claude {Workflow 반환} --gpt {독립 첫 패스 .json} --diff {같은 diff.patch}` — 런처 옆 파일로 오염 · 실패 · stale 을 거부한다. 결과가 Phase 5 [병렬 2] GPT 리뷰를 대신한다(두 번 부르지 않는다)
5. **Workflow 외부 Lead 책임 (이관 아님 — 회귀 확인 의무)**: L3 에이전트 통합(Phase 5 병렬 4/5) + review-correctness 검증(Phase 4.5, RTM/plan 존재 시) + GPT validate(Phase 5.5) + memory-curator recall은 기존 Phase 절차대로 Lead가 수행 — Workflow는 Phase 5의 [병렬 1] Claude 검증 부분만 대체
6. **지표 기록**: `return.metrics` + wall-clock(Lead 측정) → `${FZ_RUN_STATE:-~/.fz/runs}/experiment-log.md` §5.7 fz-review 테이블. iOS 코드 세션이면 §5.6 Plugin Trigger 행도 append
### 티켓 폴더 컨텍스트 로딩 (티켓 폴더(WORK_DIR) 활성 시):
- `{WORK_DIR}/plan/plan-final.md` 읽기 → 승인된 계획 복원
- `{WORK_DIR}/code/progress.md` 읽기 → 구현 진행 상태 복원
- `{WORK_DIR}/code/step-*.md` 읽기 → 전체 구현 Step 상세 (1M context 활용)
- `{WORK_DIR}/discover/discover-review.md` 읽기 → mid-pipeline discover 결과 (있으면)

### ⛔ 모듈화 리뷰 원칙 (Modularization Review Scope)

> **원칙**: 리뷰 범위 = 패키지 코드 + 앱 측 소비자 코드 + 진입점. 경계 양쪽을 모두 검증.

Lead가 리뷰 대상 구성 시 필수 포함:
1. **패키지 내부 코드**
2. **앱 측 소비자 코드**: `Grep("import {모듈명}")` → 소비자 파일 목록. 사용 패턴이 설계 의도와 일치하는지
3. **진입점 코드**: AppDelegate, SceneDelegate, UIWindow extension 등 (글로벌 hook 포함)

TEAM 모드 Intent Context 추가: `[소비자 코드]: {파일 목록}` + `[진입점]: {AppDelegate 등}`

---

## ⛔ Phase 0: Work Dir Pre-flight (반성 4차)
> 참조: `modules/context-artifacts.md` → "Work Dir Resolution" 섹션. **Phase 1 전에 반드시 실행.**

1. 인자에서 `[A-Z]{2,6}-\d{2,5}` 패턴 추출
2. 패턴 있으면 → `{CWD}/{TICKET}/` 폴더 + index.md 생성 (없으면) + WORK_DIR 설정
3. 패턴 없으면 → 브랜치명 확인 → 없으면 기본 저장 — 날짜 폴더 `{CWD}/NOTASK-{YYYYMMDD}/` 를 선점하고 한 줄로 알린다(같은 날 겹침 · 저장하지 말라는 답 · 쓰기 불가 처리는 정본 `modules/context-artifacts.md` § Work Dir Resolution)
4. ⛔ **Serena 활성 기록 (첫 단계 — fz-fix 와 같은 기록)**: 같은 작업 폴더에 앞 단계(plan · fix 등)가 남긴 `{WORK_DIR}/evidence/tools.md` 의 트리 · `@sha` 가 지금 대상(작업할 git root · HEAD)과 같으면 기록을 다시 쓰지 않는다 — ⛔ 기록이 있다고 활성화를 건너뛰지 않는다: 활성 프로젝트는 세션(MCP 프로세스)마다 따로라 이 세션에서 그 트리로 `activate_project` 를 아직 부르지 않았으면 부르고(실패하거나 언어 목록이 비면 기록을 `[Serena 미사용 — <사유>]` 로 다시 적는다) 검사한다 · 꼬리가 옛 형식이면(검사 exit 1) 재사용하지 않고 다시 적는다. 그 밖에는 순서 = 세션 대상 트리(작업할 git root) 확인 → `mcp__plugin_fz_serena__activate_project(<대상 git root>)` → 기록 → 검사. 기록은 `{WORK_DIR}/evidence/tools.md` 첫 줄 — 성공이면 `Serena: active <git root> @<HEAD sha> (languages: <목록>)`, 못 쓰면 `[Serena 미사용 — <사유>]` · 대상은 `{WORK_DIR}/target.json` = `{"root": "<git root>", "sha": "<HEAD sha>"}`. 검사 = `python3 "${FZ_PLUGIN_ROOT}/scripts/check_evidence_slots.py" --profile review {WORK_DIR}` — exit 1(기록 없음 · 다른 트리 활성 · 빈 언어 목록 · 옛 꼬리)이면 기록을 고친다. WORK_DIR 이 없는 세션(저장 없이 진행)은 기록 · 검사를 건너뛰고 그 사실을 보고한다. 이유: 이 기록이 없으면 워커 심볼 도구 점검이 '도구가 없는 환경' 과 '배선 고장' 을 가르지 못한다
5. ⛔ **선택 도구 상태**: 위 tools.md 첫 줄 끝에 같은 줄로 붙인다(빠지면 검사 exit 1) — 형식 `modules/tool-status.md`(작업 폴더가 없으면 그 모듈의 화면 한 줄 · 목록✓ 는 연결됨이 아니다)

### Gate 0: Work Dir Ready
- [ ] ⛔ 작업 폴더가 정해졌는가? (티켓 · 브랜치 · 기본 저장 날짜 폴더 — 정본 § Work Dir Resolution)
- [ ] WORK_DIR 결정됨? (티켓 폴더 경로 / NOTASK 경로 / 저장 없이 진행)
- [ ] index.md 존재 확인 완료? (없으면 생성)
- [ ] ⛔ Serena 활성 기록 + `check_evidence_slots.py --profile review` exit 0? (위 4 · WORK_DIR 없는 세션은 건너뜀을 보고)

## Phase 4.5: Requirements Alignment (요구사항 부합)
### 절차

```
1. ⛔ RTM 기반 기계적 확인 (참조: modules/rtm.md):
   - plan-final.md 에서 RTM 로드
   - 모든 Req-ID가 implemented 상태인지 확인
   - pending 잔존 → requirements_gap 이슈
2. 요구사항 목록화 → 체크리스트 — 요구가 대상을 갈래(표 · 목록)로 나눴으면 갈래 수 N 과 구현 메커니즘 수 M 을 대조한다(N≠M 이면 requirements_gap) · 사용자 발언을 원칙으로 인용하면 그 발언이 속한 갈래를 함께 적는다(F-113)
   - 세션 내 task/plan에서 구현 대상 추출
   - 커밋 메시지에서 의도 추출
3. diff에서 각 요구사항 구현 여부 확인
   - Serena find_symbol → 신규 심볼이 요구사항에 매핑되는지
4. 미구현/부분구현 → 이슈 (category: requirements_gap)
5. 범위 외 변경 → 이슈 (category: scope_creep). **⛔ plan-final.md §Y Write Scope 존재 시 diff 파일 ⊆ §Y 검증 필수** (없으면 plan 기반 소프트 판정)
```

### 체크리스트

- [ ] 세션 task/plan의 모든 요구사항이 구현되었는가?
- [ ] 커밋 메시지에 명시된 변경이 실제 diff에 반영되었는가?
- [ ] 범위 외 변경 (scope creep)이 포함되어 있지 않은가? (§Y Write Scope 정의 시 diff ⊆ §Y 검증)

### ⛔ B3: Follow-up 아티팩트 재검증 + Phase A 효과 측정 (v3.2.2)

**Follow-up 재검증** (follow-up-tasks.md / codex-review*.md / plan-v*.md 인용 시):
- [ ] 판단 날짜 + 근거 유형(실측/추정/외부 리뷰) 분류
- [ ] 추정/외부 리뷰 기반 → 현재 시점 재실측 (`git show`/`Read`/`grep`)
- [ ] 재실측 결과 ≠ 아티팩트 → 업데이트 이슈 생성 (category: artifact_stale)
- [ ] 참조: `${CLAUDE_PROJECT_DIR}/memory/<교훈>.md`, `cross-validation.md § Follow-up Re-audit Gate` (Phase B1/B2 후 활성)

**Phase A 효과 측정** (B1/B2 진입 조건 5개 지표 1:1 매핑):
- [ ] 지표①: T6/T7 발동 건수 + Speculation-to-Fact Fallacy 차단 사례 (세션당)
- [ ] 지표②: 실제 사전 차단 사례 (발동 후 실측으로 뒤집기 방지된 실증)
- [ ] 지표③: `[verified]` / `[미검증]` 태그 빈도 + 무태그 과거 주장("원본/기존/이전/D{N} 이전") 위반 건수
- [ ] 지표④: 세션 reversal 횟수 (사용자 판정 뒤집기 — 기준선 4회)
- [ ] 지표⑤: A5 micro-eval 호출 건수 N + confirmed C + false positive F → precision = C/N
- [ ] 최종 보고 "## Phase A Metrics" 섹션 포함
- [ ] **canonical sink**: 세션 결과는 완료 직전 `run_metrics.py end` 의 `--gate-issues` · `--findings` 로 실행 기록에 남긴다 — B1/B2 진입 판정(Gate 10회부터 neutral-candidate · load-bearing)은 `fz_telemetry_report.py` 의 harness 절이 낸다. 다른 sink는 backlink만 허용 (3중화 금지).

## Phase 5: Cross-Review (3중 검증)
> **프로젝트 규칙**: CLAUDE.md `## Code Conventions` 섹션을 따른다.

### 병렬 검증 전략

```
Phase 5: Cross-Review (5+2 검증)
├─ [병렬 1] Claude + Serena: 참조 무결성 검증
├─ [병렬 2] → /fz-gpt review: GPT 코드 리뷰
├─ [병렬 3] 셋째 검증: /sc:sc-analyze 정적 분석 · 없으면 새 컨텍스트 에이전트 (검증 3)
├─ [병렬 4] L3 pr-review-toolkit:silent-failure-hunter: 에러 처리 스캔 (조건부 · 미설치면 생략·고지 — modules/native-agents.md)
└─ [병렬 5] L3 pr-review-toolkit:type-design-analyzer: 타입 설계 평가 (조건부 · 미설치면 생략·고지 — modules/native-agents.md)

    ↓ 모든 결과 수집

Results Merge & Dedup → Issue Tracker 통합
```

### 검증 1: Claude + Serena (참조 무결성)

```
mcp__plugin_fz_serena__find_referencing_symbols → 변경된 심볼의 모든 참조 확인
Grep → 변경 후 패턴 일관성
mcp__sequential-thinking__sequentialthinking → diff↔요구사항 매핑 분석 (요구사항별 충족 여부 단계별 검증) (seq 목록✗ 이면 같은 분해를 표로 직접 쓴다)
```

⛔ 소비자를 정본에 맞춘 변경이면 정본 안에서 같은 대상을 말하는 진술끼리 먼저 대조한다 — 정본이 두 말을 하면 정합 작업이 그 모호함을 소비자로 복제한다 (F-121)

### ⛔ 검증 2: GPT 코드 리뷰 (필수 — 생략 금지)

```bash
# 독립 스킬로 위임
/fz-gpt review "코드 리뷰"
```
> ⊕ `--gpt-independent` 면 이 검증을 실행 절차 2.5 · 4.5 가 대신한다 — GPT 가 Claude 산출을 보기 전에 따로 리뷰한 결과를 `review_merge.py` 가 합친다 · full 이면 실행 절차 3.5 가 Workflow 와 함께 띄운 결과를 읽는다(다시 부르지 않는다)
> ⊘ 직전 `gpt-choice.sh decide`(`modules/gpt-strategy.md` § 단계 실행 판정 — 켬이면 필수)가 `skip` 이거나 정문이 exit 18 `GPT-OFF`(사용자 선택 · CLI 없음)면 light · full 모두 이 검증을 `[GPT 미사용 — 사유]` 표기로 대신한다 — 실행 실패(아래 불능 분기)와 다르다 · 정본 `modules/gpt-strategy.md` § GPT 미사용

fz-gpt가 수행하는 작업:
- GPT CLI에 변경 심볼 + diff 전송
- JSON 응답 파싱 → Issue Tracker 자동 기록
- 이슈 요약 반환

> **GPT 불능 분기** (통신 실패 재시도 1회 후, 또는 장기 불능 기간(quota/spend cap 등) — 에러 대응 표 참조): Agent tool 가용 시 **fresh-context Agent 1-spawn**(agentType `fz:review-correctness` — review-correctness 관점, `model` **명시** — 기본 `opus`(검증 깊이 우선), 소규모 diff(<100 LOC·5파일 미만)는 `sonnet`. 미지정 시 부모 세션 모델(현행 Lead=`fable` alias) 상속 — 소규모 diff에 과투자)으로 검증 2를 대체한다. 결과 인용 태그는 `[외부: GPT]` 대신 `[fresh-context: claude]` — **이종 안전망 상실 명시** (동종 Claude 검증, 15/23차). Workflow 가용 여부와 무관한 직교 조건 (Workflow 폴백 ≠ GPT 폴백). Agent 도 띄우지 못하면 `[검증 불능 — 사유]` 로 적고 사용자에게 알린다(대체 경로 없음 — 검증 2 를 마친 것으로 적지 않는다). 근거: "Separate, fresh-context verifier subagents tend to outperform self-critique" [verified: platform.claude.com/docs/en/build-with-claude/prompt-engineering/prompting-claude-fable-5 2026-11-16]
>
> **review-correctness 점검**: Phase 4.5 나 이 분기에서 `fz:review-correctness` 를 띄웠으면 끝난 뒤 `python3 "${FZ_PLUGIN_ROOT}/scripts/fz_wf_metrics.py" --mcp-audit --direct --only-agent fz:review-correctness --session '{세션 id 앞 8자}*' --tools-md {WORK_DIR}/evidence/tools.md`(작업 폴더가 없으면 세션의 상태를 상태 기록 꼴 한 줄로 임시 파일에 적어 넘긴다 — `modules/symbol-tools-audit.md` § exit 2 일 때 볼 것) — 낱말마다 할 일은 `modules/symbol-tools-audit.md`
>
> **⛔ 폴백 검증자도 읽기 전용**: 프롬프트에 "파일 수정 금지 — 발견만 보고" 를 명시하고, 쓰기 도구가 없는 agentType 을 우선 고른다. GPT CLI 의 `--sandbox read-only` 는 CLI 실행 성질이지 검증 계약이 아니어서 대체 경로(fresh-context Agent)로 **상속되지 않는다**.
> **검증 전후 `git diff --shortstat` 대조**: `modules/fz-gpt-bash-hygiene.md` §8 게이트 4 의 근거는 남겨진 산출물(추가) 이고, 되돌림·삭제 규모는 그 근거 밖이다.
> **⛔ retain cycle 점검 (rank3b, 2026-06-18 · 원장 `promotion-ledger.md` **P2-C** candidate `active=false`)**: fresh-context 검증자는 retain cycle 검사 시 `gpt-skills/fz-reviewer/SKILL.md` Memory and Resource Management(소유자를 강하게 잡는 closure·콜백·구독)와, Swift 저장소면 `references/domain-ios.md` 의 `[weak self]` 항목을 명시 적용한다 — GPT 부재 시 이종 parity 복원. 저장 프로퍼티 보유 closure·completion handler·Rx subscription 포함 (View 파일 한정 아님).
> **보조 이종 소스 (rank6)**: PR이 열려 있으면 `/fz` pr-comment-review로 CodeRabbit 코멘트를 보조 이종 소스로 활용 가능 (강제 아닌 Lead 판단).

### 검증 3: 셋째 검증 (sc-analyze · 없으면 새 컨텍스트 에이전트)

경로는 함수 하나가 정한다 — Lead 의 스킬 목록에서 `sc:` 로 시작하는 이름들을 넘긴다(하나도 없으면 빈 값 `""`): `python3 "${FZ_PLUGIN_ROOT}/scripts/check_evidence_slots.py" --third-path --skills "<sc: 이름, …>"`. 판정 기준은 `modules/tool-status.md` 의 `sc 목록✓` 와 같다. 작업 폴더 기록을 읽지 않으므로 상태를 화면에만 알린 실행도 같은 판정이다. `undetermined`(exit 3)는 목록을 넘기지 않은 것이다 — 목록을 넣어 다시 부른다.

- `sc-analyze` → `/sc:sc-analyze` 로 코드 품질, 보안, 성능, 아키텍처를 종합 분석한다. 결과에 `[셋째 검증: sc-analyze]`
- `fresh-context` → 읽기 전용 새 컨텍스트 에이전트 1회로 대신한다: `Agent(subagent_type="fz:search-pattern", model="opus")` — 그 정의의 기본 모델은 sonnet 이라 모델을 적는다. 브리프에 보안 · 성능 · 자원 점검표(입력 검증 · 비밀 노출 · 권한 경계 / 반복 안의 비싼 호출 · 불필요한 복사 / 닫지 않은 자원 · 해제 누락 · 끝나지 않는 대기)와 변경 파일 목록 · diff 파일 경로(실행 절차 1 의 `{WORK_DIR}/review/diff.patch` — 작업 폴더가 없으면 실행 절차 1 의 임시 경로)를 싣는다 — 그 정의에는 Bash 가 없다. "파일 수정 금지 — 발견만 보고" 를 적고, 앞 검증(1 · 2)의 결과는 주지 않는다. 결과에 `[셋째 검증: fresh-context]` — 같은 모델 계열이라 독립 검증이 아니라 각도를 더한 것이다. GPT 불능 분기의 `fz:review-correctness` 와 다른 정의라 GPT 도 sc 도 없을 때 같은 정의가 두 번 돌지 않는다
- 에이전트도 띄우지 못하면 `[검증 불능 — 사유]` 로 적고 사용자에게 알린다(셋째 검증을 마친 것으로 적지 않는다)
- GPT 를 끈 세션(`[GPT 미사용]` — 실행 실패와 다른 길)에서도 이 검증은 돈다

### 검증 4: Refactoring Completeness (리팩토링 완성도)

> 3중 리뷰가 모두 diff 기반이므로 "안 바뀐 dead code"를 놓침. 이 검증이 유일하게 diff **밖**을 봄.

```
절차: 새 심볼 식별→대체 의도 추론→대상 사용처 역추적(find_referencing_symbols)→deprecated 검색→사용처 0이면 "삭제 권고"

체크리스트:
- [ ] 이전 심볼 사용처 0 → 삭제 대상?
- [ ] deprecated 코드 중 사용처 0?
- [ ] 삭제 대상의 의존 코드도 정리?

⛔ 「사용처 0」은 부재 주장이고 이 절차의 결론은 **삭제 권고**다. 한 도구의 0건으로 내지 않는다 —
   `find_referencing_symbols` 는 실측 recall 36.9% · **0건 반환 19%** 다(프로토콜 선언과 conformance
   구현은 서로 다른 선언이라 참조 관계가 아니다). `find_implementations` 또는 `Grep` 전수와 교차하고,
   교차 결과를 근거에 함께 적는다. 미교차 0건은 「삭제 권고」가 아니라 「확인 필요」로 낸다.
   정본: `modules/cross-validation.md` § Negative-Result Gate
```

### 검증 4-D~4-H: 조건부 정밀 검증 → `modules/review-checks.md`

> 모듈화/리팩토링/마이그레이션 시 실행. 상세 절차+체크리스트는 `modules/review-checks.md` 참조.
> 4-D Constraint Matrix · 4-E Module Boundary+Consumer · 4-F Anti-Pattern Enforcement · 4-G Protocol Conformance · 4-H Source Fidelity

### 검증 4-I: Implication Coverage (함의 커버리지) — `modules/lead-reasoning.md` 참조. 제거/리팩토링 시 실행. 검증 4는 diff 안(judge), 4-I는 지시→diff 밖(auditor). 완료 보고에 "관찰 사항" 추가(§5).

### 검증 4-J: Concurrency Safety Audit (역방향 — 항상 실행) — `modules/safety-audit.md` 참조. diff에 동시성 키워드가 없어도 실행. 싱글톤 가변 상태 동기화+비대칭 동기화(L1 필수) + 콜백 스레드/@Published/기본값/SDK 래퍼/Task 프로퍼티 쓰기/check-then-act(L2 권장) 검사.

### 검증 4-N/4-O/4-P: candidate self-check → `modules/review-checks.md`

> ⚠️ candidate (evidence 1 session, 활성 강제 X — 5 sessions 후 결정). 상세 절차+체크리스트는 `modules/review-checks.md` 참조.
> 4-N Swift Naming Compliance · 4-O Session-added Assets Application · **4-P Post-State Consistency**(편집 라인이 놓인 *자리*의 일관성 — **(diff 안 스코프 × 일관성 질문)** 셀. `guides/harness-engineering.md` §12 **R8-A**, candidate)

### 검증 4-K: Transformation Equivalence (코드 변환 동등성 — Plan에 Transformation Spec 있을 때)

Plan에 Transformation Spec이 포함된 경우, diff가 Spec 요구사항을 준수하는지 검증. 참조: `modules/code-transform-validation.md`

```
1. Plan Transformation Spec 로드
2. diff 변환 ↔ Spec 대조:
   - 스레드: Spec "@MainActor 필수" → diff에 @MainActor 존재?
   - 에러: Spec "분기 N개" → diff catch 분기 = N?
   - 추상화: Spec "protocol extension" → diff에 extension?
   - 인스턴스: Spec "stored property" → diff에 선언?
   - ⛔ Zero-Exception Thread: diff에서 Transformation Spec "실행 스레드"가 main queue인 변환이 @MainActor 없이 구현되었으면 → "thread_violation" (Critical)
   - ⛔ Wrapper Scope Minimality: @MainActor 블록 내 각 문장이 MainActor 컨텍스트를 필요로 하는지 확인. 불필요 문장 포함 → "wrapper_overscope" (Major) [ablation: scope-min-v1] · ⛔ **이동 래퍼에만 적용**한다(`Task { @MainActor }` · `MainActor.run` — 문장을 다른 격리로 옮긴다). `MainActor.assumeIsolated` 같은 단언은 대상이 아니다 — 오라클: "이 클로저를 지우면 런타임 동작이 바뀌는가?" 바뀌면 이동, 컴파일만 통과하면 단언 (F-237)
   - ⛔ Parameter Presence: 원본 대비 키 추가 → "parameter_addition" (Major)
   - ⛔ Default-Deny enforcement: Spec의 기술적 주장에 [verified] 태그 없음 → violation
3. 불일치 → "transformation_deviation" (severity: Major)
```

### 검증 5: UI/UX Refactoring Safety

발동 = diff 추가 줄의 View 준수 · `body` · `@State` · `@Binding` 토큰(파일 이름 아님 · F-1017) — 리뷰 산출물에 `검증 5` 제목 절을 두고 그 절 울타리 밖에 항목마다 판정 문장을 적는다. 제목 · 소개 줄(`…:`) · 빈 체크 칸 · 머리 행만 있는 표 · 울타리 속 예시는 판정이 아니다(Phase 7 검사기 · F-1055):

```
검증 항목:
- SwiftUI View body 구조 변경 → 레이아웃 영향
- @State/@Binding 변경 → 데이터 흐름 무결성
- Listener/Delegate 변경 → 메모리 누수 패턴 (CLAUDE.md 금지 패턴)
- **완료기준 (UI/제스처/애니메이션 동작 변경 시)**: 빌드 통과 ≠ 완료. visual oracle(launch_app_sim + screenshot · 실기기 시각 확인) 미충족 시 "완료" 선언 지양 — fz는 런타임 동작을 정적으로 못 봄(자동 실행 불가 = 사람 영역, 🔒 강제 게이트 불가). 기존 'screenshot 권고'를 evidence 3 sessions(38차 OBS-07 · OBS-10 · OBS-16) 기반으로 강화.
```

### Gate 4: Review Passed
- [ ] ⛔ Gate 0 (Work Dir Pre-flight) 통과했는가?
- [ ] 참조 무결성 확인? (Serena)
- [ ] ⛔ GPT 리뷰 통과? (**Critical 0건 + Major는 결함(회귀·버그·영향범위)에 한해 차단** — ⛔ 구조 개선 제안은 major여도 **non-blocking**. `ReviewFindingsSchema`에 `origin`이 없어 기계 판별이 불가하므로 **Lead가 결함/개선을 판정**한다. 이 구분이 없으면 "제안"이 강제 수정이 된다. GPT 실행 자체는 필수)
- [ ] 셋째 검증 통과? (`[셋째 검증: sc-analyze]` 또는 `[셋째 검증: fresh-context]` · 심각한 문제 없음 · `[검증 불능 — 사유]` 면 사용자에게 알렸는가)
- [ ] Constraint Matrix Compliance 통과? (제약 매트릭스 부합, /fz-discover 산출물 있을 때)
- [ ] Refactoring Completeness 통과? (deprecated dead code 없음)
- [ ] Module Boundary 통과? (access control이 의도와 일치)
- [ ] ⛔ 타입 소속 검증 통과? (각 public type의 관심사가 모듈 책임에 부합)
- [ ] Anti-Pattern Enforcement 통과? (금지 패턴 0건, Plan에 Constraints 있을 때)
- [ ] UI/UX Safety 통과? (UI/제스처/애니메이션 변경 시 visual oracle 권장 — 빌드통과≠완료, fz 자동 불가=사람 영역. evidence 3 sessions 강화)
- [ ] Protocol Conformance 통과? (시그니처 변경 시, 프로토콜 선언부 동기화 확인)
- [ ] Source Fidelity 통과? (리팩토링 시, 원본 대비 추가된 파라미터/로직 없음)
- [ ] Transformation Equivalence 통과? (Spec 있을 때, 스레드/에러/추상화 요구사항 준수)
- [ ] Concurrency Safety Audit 통과? (싱글톤 가변 상태 동기화, 콜백 스레드, @Published 스레드 — modules/safety-audit.md)
- [ ] ⛔ Concurrency Safety Audit **실행 여부** 확인? (diff에 class/struct 타입 변경이 포함되면 safety-audit.md 절차 실행 필수 — "해당 없음" 판정에도 판정 근거 명시)
- [ ] ⛔ Zero-Exception Thread Rule 통과? (main queue 변환에 @MainActor 누락 없음)
- [ ] ⛔ Wrapper Scope Minimality 통과? (이동 래퍼 블록 내 불필요 문장 없음 — 단언 API 제외 · F-237) [ablation: scope-min-v1]
- [ ] ⛔ 요청 파라미터 키 동등성 통과? (원본 대비 추가/삭제 키 없음)
- [ ] ⛔ Default-Deny 통과? (Spec 기술적 주장에 [verified] 태그 존재)
- [ ] ⚠️ Swift Naming Compliance 권장 통과? (검증 4-N **candidate** — 활성 강제 X, 5 sessions 관측 후 결정)
- [ ] ⚠️ Session-added Assets Application 권장 통과? (검증 4-O **candidate** — 활성 강제 X, 5 sessions 관측 후 결정)
- [ ] ⛔ 형제 관례 판정이 **양방향**인가? (관례 존중 + 선례 이전 가능성 — `modules/review-structural-axes.md` §E. light 는 Workflow 미호출이라 Lead 가 직접 적용)
- [ ] ⚠️ Post-State Consistency 권장 통과? (검증 4-P **candidate** — 활성 강제 X. **형제 균일성 게이트 통과 시에만** 발화, 접근수준·소유권 축 제외)

## Phase 5.5: Feedback Verification (역방향 검증)

> **Default = action with proportional verification** (참조: `modules/lead-action-default.md`). 추가 verify round는 명시적 critical 발견 시에만.
>
> 상세 절차·Gate 4.5·판정 기준: `modules/feedback-verification.md` 참조
>
> 요약: 직전 `gpt-choice.sh decide`(`skip` 이면 `[GPT 미사용 — 사유]` · Reflection Rate N/A) → `/fz-gpt validate "피드백 반영 검증"` 실행(`ARTIFACT=code` · `WORK_DIR={WORK_DIR}` · 작업 폴더가 없으면 `WORK_DIR=` 빈 값 — `modules/fz-gpt-subcommands-core.md` § validate 호출자) → Reflection Rate 계산(`scripts/reflection_rate.py` — GPT 가 적은 숫자 대신 상태 칸을 다시 센다 · 고치지 않기로 한 GPT 지적은 `{WORK_DIR}/review/rejections.json` 에 `path:line` 근거와 함께 써서 validate 에 싣는다 — GPT 가 거두면 분모에서 빠진다 · `modules/cross-validation.md` § Reflection Rate 분모 한정 2) → N≥10에서만 threshold gating (참조: `modules/cross-validation.md` § Reflection Rate threshold).
>
> **validate 생략 (지적 0 · 적용 수정 0)** — 다섯이 모두 확인될 때만 validate 를 부르지 않는다: ① 직전 GPT 리뷰(Phase 5 검증 2 · 2.5 를 띄운 run 은 4.5 가 병합한 독립 첫 패스)가 exit 0 으로 끝났고 ② 그 산출이 유효하며(출력 파일이 비어 있지 않고 지적 · 판정을 읽을 수 있다 · 2.5 경로는 `review_merge.py` 가 받아들였다) ③ 그 리뷰의 지적이 0 이고 ④ 그 뒤 적용한 수정이 0 이며 ⑤ 리뷰가 본 입력이 그대로다 — 실행 절차 1 의 diff 를 같은 방법으로 다시 뜨되 기록한 `diff.patch` 옆의 `diff.recheck.patch` 에 쓰고(기록한 파일은 덮어쓰지 않는다) 둘을 `cmp -s` 로 대조한다. 그러면 그 자리에 `[validate 생략 — 지적 0 · 적용 수정 0]` 과 Reflection Rate N/A(`modules/cross-validation.md` § Reflection Rate — N=0)를 적는다. 하나라도 확인하지 못하면(기록한 diff 가 없거나 대조가 실패하면 포함) validate 를 부른다. 원장 재검증(`--reverify`)과 `verify-gates` 는 이 생략과 상관없이 그대로 돈다. 근거: 지적 0 · 수정 0 이면 validate 는 Phase 5 가 본 같은 입력을 다시 묻는 호출이다.

### 게이트 재검증 (원장이 있을 때 — `modules/gates.md` 배선 3)

Lead가 Workflow 반환을 통합할 때 **워커 자기보고 대신 게이트를 재실행**한다.

```bash
python3 "${FZ_PLUGIN_ROOT}/scripts/gate_check.py" --reverify {WORK_DIR}/gates/plan.md
```
⛔ `FZ_PLUGIN_ROOT`는 `scripts/resolve-plugin-root.sh`로 해석한다 — 상대 경로는 대상 레포에서 exit 2로 조용히 통과한다.

- `--reverify`는 이미 `- [x]`인 게이트도 실행하고, 통과 못 하면 `- [ ]` + `EVIDENCE: pending`(재실행 전 진행 기록이 있던 게이트는 `pending; demoted`)으로 **강등**한다
- ⛔ `--status`는 재검증이 아니다 — 파싱만 하고 과거 증거를 그대로 읽는다
- `/fz-gpt validate`(fz-guardian)의 `resolved/partially_resolved/unresolved/**regressed**` 4축에서 `regressed`가 0이 아니면 통합 차단 — 기존 `gpt_verification_schema` 유지
- 원장이 있으면 **`verify-gates`를 추가 호출**해(같은 decide 판정 — `skip` 이면 부르지 않고 `[GPT 미사용 — 사유]`) 게이트별 판정을 받는다 — 대상은 **확정 원장** `{WORK_DIR}/gates/plan.md` 에서 아래 검증 범위가 고른 게이트만 담은 부분 원장이다(draft는 Phase 2 산출물이다). 절차: `modules/fz-gpt-subcommands-core.md` § verify-gates(`ARTIFACT=code` · `WORK_DIR={WORK_DIR}` · `LEDGER="$P"` · `VERIFIED={WORK_DIR}/gates/verified.json` — validate 와 같은 라운드의 게이트 슬롯)
- ⛔ **검증 범위(F-826)** — 수정 반영이 끝난 트리에서 바뀐 파일 목록을 리뷰 diff 기준으로 다시 얻고(`--name-status` · 미추적 포함 · 이름이 바뀐 줄은 두 경로) `--verify-scope` 로 다시 실을 게이트만 고른다:
  ```bash
  G="${FZ_PLUGIN_ROOT}/scripts/gate_check.py"; C={WORK_DIR}/review/changed-files.txt; P={WORK_DIR}/review/verify-scope.md
  if D=$(git -C "$GIT_ROOT" -c core.quotePath=false diff --name-status {리뷰 diff 기준}) && U=$(git -C "$GIT_ROOT" -c core.quotePath=false ls-files --others --exclude-standard); then printf '%s\n%s\n' "$D" "$U" | cut -f2- | tr '\t' '\n' > "$C"; else rm -f "$C"; fi
  python3 "$G" --verify-scope {WORK_DIR}/gates/plan.md --steps {WORK_DIR}/plan/steps.json --changed-files "$C" --verified {WORK_DIR}/gates/verified.json --out "$P"
  ```
  고름 = 검증 기록(fz-plan 사후 대조 · 앞 리뷰의 `--record`) 없음 · 기록 ≠ 지금 · PIN 내용 변화 · 자기 Step 밖 바뀐 파일이 CHECK · CRITERION · PIN 에 닿음 — 생략 게이트마다 `VERIFY_SKIP <id>` 사유 줄이 나온다. 앞 revise 의 계약 · 자기 Step 파일 지문이 그대로면 `VERIFY_KEEP <id>` — 싣지 않고 앞 revise 처분을 처분 표에 그대로 옮기며 충족으로 세지 않는다(KEEP 이 있으면 `VERIFY_SKIP: none` 도 전부 통과가 아니다). `VERIFY_SKIP: none` 이면 verify-gates 를 부르지 않는다(고른 게이트 0). 아니면 프롬프트 · 사후 대조 · 1회 재호출 · 마지막 `--record --prompt-file` 까지 같은 `$P` 로 한다. 목록 수집이 실패하면(목록 파일 없음) 전부 고른다 — `--changed-files` 없이 부른 것과 같은 전체 verify-gates다. exit 2 · 3 이면 `$P` 대신 `{WORK_DIR}/gates/plan.md` 전체를 싣는다
- **validate ∥ verify-gates** — 두 호출은 서로의 산출을 읽지 않는다(validate = 원본 이슈 + 적용 수정 · verify-gates = 확정 원장에서 고른 부분 원장). validate 는 수정이 끝나면 바로 background 로 띄우고, verify-gates 는 위 `--reverify` 가 원장을 고쳐 쓴 뒤에 띄운다(먼저 띄우면 옛 원장을 판정한다). 출력 파일을 따로 두고 둘 다 끝난 뒤 판정한다 — `skills/fz-plan/SKILL.md` Phase 2 병렬 실행 계약과 같다. 직전 decide 판정 하나가 두 호출을 덮는다 · validate 를 생략한 run(위 생략 문단)은 verify-gates 만 돈다
- ⛔ 응답은 `--verdict-check {응답.json} "$P" --record {WORK_DIR}/gates/verified.json --prompt-file {verify-gates 프롬프트}` 로 전수 판정을 확인하고 accept · revise 판정을 계약과 함께 기록한다(다음 `--verify-scope` 가 그대로인 accept 는 빼고 revise 는 KEEP 으로 둔다). exit 1이면 재호출 1회(`FZ_GPT_RECALL=post-check` — 그 라운드를 잇고 라운드를 쓰지 않는다 · `modules/fz-gpt-subcommands-core.md` § 사후 검증 블록) 후 **미판정으로 기록**
- ⛔ validate를 대체하지 않는다 — 4축 역검증과 게이트 판정은 관심사가 다르다
- 전 게이트 충족 시 `--set-state closed` (전진은 조건부 — 미충족이면 거부된다)

## Phase 6: Iterative Improvement
### 반복 조건

```
reflection_rate.py 첫 줄의 gate= 칸 (regressed 가 있으면 Gate 5 차단이 먼저 — 미룸도 적용되지 않는다)
├─ vacuous · preliminary → Rate는 measurement only, verdict 보류 → Gate 5의 Rate 항목 N/A 처리
├─ pass     → Gate 5 통과 (완료)
├─ deferred → 통과 아님(F-977) — 미룸 목록(계산기가 인정한 행마다 낸 `DEFER: <issue_id> <F-ID>` 줄)을 싣고 사용자에게 묻는다.
│             받아들이면 그 목록을 완료 보고에 싣고 Phase 7 · 아니면 미룬 지적을 아래 절차로 고친다
└─ fail     → 에스컬레이션 래더 적용 (참조: modules/execution-modes.md · Workflow 반환 실패는 guides/skill-authoring.md §12)
```
> 정본: `modules/cross-validation.md §Reflection Rate threshold`. ⛔ N<10에서 Rate 미달을 이유로 반복 루프를 돌리지 않는다 (통계적 소음).

### 절차

1. **미해결 이슈 로드**: Issue Tracker에서 미해결 이슈 추출
2. **이슈 수정** (Lead 직접 — `review-live.js`는 수정 에이전트를 스폰하지 않는다): `mcp__plugin_fz_serena__replace_symbol_body` → 심볼 단위 수정
3. **빌드 재검증**: 참조 `modules/build.md` — 빌드 검증 절차
4. **Issue Tracker 상태 업데이트**: addressed로 변경
5. **Phase 5.5로 돌아가 재검증**: `/fz-gpt validate`

### 사용자 에스컬레이션
반복 한도 도달 시: 상태 보고(총/해결/미해결/Rate) + 선택지(DEFERRED / 추가 반복 / 수동 해결 / 중단)

### Gate 5: Final Quality
- [ ] 모든 Critical 이슈 수정 완료?
- [ ] 최종 빌드 성공? (modules/build.md 절차)
- [ ] Reflection Rate — `gate=` 칸: pass · vacuous · preliminary(N/A 기록)는 통과 · `deferred` 는 사용자가 미룸을 받아들였을 때만 · fail 은 미통과 (정본: `cross-validation.md §Reflection Rate threshold`)
- [ ] 최대 반복 횟수 미초과?
- [ ] ⛔ 아티팩트 기록 완료? (티켓 폴더: 파일, 저장 없이 진행: 건너뜀)
- [ ] ⛔ `[미측정: 자동화 불가]` 시나리오마다 수동 이관 줄(`수동 이관: 요청 · 결과 · 거절`)이 있는가? — `python3 "${FZ_PLUGIN_ROOT}/scripts/check_unmeasured_handoff.py" {리뷰 보고}` exit 0 (F-524: 측정 못 한 구역을 넘기지 않아 그 구역의 결함이 리뷰 뒤에 발견됐다)

## Phase 7: Completion (완료 처리)

Gate 5 통과 후(`gate=deferred` 면 사용자가 미룸을 받아들인 뒤 — 미룸 목록을 완료 보고에 싣는다):
1. **잔여 작업 확인**: sequential-thinking → 완료 체크리스트 (Gate 통과, 미해결 이슈, 범위 외 변경) (seq 목록✗ 이면 같은 분해를 표로 직접 쓴다)
2. **최종 이슈 보고 정리**: Issue Tracker 이슈를 상태별로 묶는다(상태 정의 `modules/session.md` § 이슈 상태 머신) — 보고 형식은 3번 아티팩트(`self-review.md` · `--render` 면 `review.json`)다(F-474)
3. **아티팩트 기록** (티켓 폴더(WORK_DIR) 활성 시): `{WORK_DIR}/review/self-review.md` + `index.md` 업데이트
   - ⛔ 쓴 직후 `python3 "${FZ_PLUGIN_ROOT}/scripts/check_evidence_slots.py" {WORK_DIR} --review-artifact {WORK_DIR}/review/self-review.md` — exit 1 = 빠진 `검증 5` 절 · `## 스택 스킬 판정` 칸을 채우고 다시(아래 `## Lead 처분` 표가 빠지거나 어긋나도 exit 1) · 2 판정 불가(통과 아님) · 작업 폴더가 없으면 건너뜀을 보고(F-1018)
   - ⛔ `self-review.md` 의 `## Lead 처분` 표 — 머리 `| id | 심각도 | 처분 | 재현 |`, Lead 지적마다 한 행(지적이 없으면 본문 `없음` 한 줄). 심각도가 정확성(거짓 통과 · 데이터)이고 처분이 그대로 · 관찰 · 다음 관측이면 같은 행 재현 칸에 백틱 명령과 결과(`rc N` · `exit N` · `출력: …`) 또는 `재현 불가: <사유>` 를 적는다 — 위 검사기가 잰다(F-1050 — 낮춘 정확성 지적이 재현 없이 남았다)
   - ⊕ `--render`(기본 off)면 이슈 목록을 손으로 다시 쓰지 않는다 — 판정·문장만 `{WORK_DIR}/review/review.json` 에 쓰고 `python3 "${FZ_PLUGIN_ROOT}/scripts/render_review.py" --review {WORK_DIR}/review/review.json --diff {WORK_DIR}/review/diff.patch --out-dir {WORK_DIR}/review --no-tier "fz-review — Tier 없음"` 가 `review-report.md` 를 만든다(`--no-tier` = Tier 의무가 없는 리뷰의 명시 면제 — 빠지면 exit 2)(PR 이 없으면 payload 는 만들지 않는다). review.json 형식은 `render_review.py --example` 이 내는 최소 예시를 따른다 — 렌더러 코드를 다시 읽지 않는다. 미지정이면 위 절차 그대로다
4. **Git 연계** (사용자 확인 후): `/fz-commit` → `/fz-pr`

완료 보고(직전에 기록 `run_metrics.py end --skill fz-review --work-dir {WORK_DIR} --status completed --gate-issues "<Gate>=<N>" … --findings gpt=…,claude=…,convergent=…` — `--gate-issues` 를 빼면 `{WORK_DIR}/review/self-review.md` 의 Harness Metrics 표를 읽는다 · 돌지 않은 Gate 는 `-` · `modules/mode-gate.md` § 기록): 총이슈→해결/보류, 반복횟수, 변경파일, 다음단계 — 세션 식별자 · 반영률 수치는 `{WORK_DIR}/review/self-review.md` 에 남기고 사용자 보고에는 적지 않는다(F-744)

### Harness Metrics (v3.8+)

> **Canonical sink**: 누적은 실행 기록이다 — 이 표의 Gate 별 이슈 수와 cross-model 발견 수를 `run_metrics.py end --gate-issues … --findings …` 로 넘기면 `fz_telemetry_report.py` 가 Gate 를 판정한다(B1/B2 진입 판정용 · `modules/mode-gate.md` § 기록). 본 섹션은 세션 보고 형식만 정의한다. experiment-log 의 옛 누적 표는 이력이다.

리뷰 완료 보고에 Gate별 이슈 수를 기록한다:

```markdown
## Harness Metrics
| Gate | 이슈 발견 | 상세 |
|------|:---------:|------|
| 4-K Transformation | {N} | {요약} |
| Zero-Exception Thread | {N} | {요약} |
| Parameter Presence | {N} | {요약} |
| Wrapper Scope Minimality | {N} | {요약} |
| Default-Deny violation | {N} | {요약} |
| Confident Error (cross-model 불일치) | {N} | Claude {판정} vs GPT {판정} |
```

---

## Few-shot 예시

```
예시 1 — 리뷰 완료 보고:
  BAD:  "리뷰 완료. 문제 없음." → 근거 없음, Rate 없음
  GOOD: 이슈 N개(해결 · 보류) + GPT 교차 검증 결과 — 반영률 수치는 self-review.md 에

예시 2 — Anti-Pattern 잔존 검증 (검증 4-F → 절차: modules/review-checks.md):
  BAD:  diff 삭제 라인만 확인 → "패턴 제거" 판정 (다른 파일에 잔존)
  GOOD: Plan의 Anti-Pattern Constraints Grep 패턴으로 변경 파일 + 관련 모듈 전수 검색 → 매칭 0 확인

예시 3 — Source Fidelity (검증 4-H → 절차: modules/review-checks.md, 리팩토링/마이그레이션):
  BAD:  컴파일+테스트 통과 → "동작 유지" 판정 (`.done` main queue → 일반 Task 미감지)
  GOOD: Transformation Spec의 실행 스레드/에러 경로/파라미터 키 3축 모두 일치 확인
```

## Boundaries

**Will**: 3중 검증(Claude+GPT+셋째 검증), 역방향 검증, Reflection Rate 정량화, 반복 개선, 완료 처리
**Will Not**: 대규모 구현 (→ /fz-code), GPT 직접 호출 (→ /fz-gpt), 계획 수립 (→ /fz-plan)

## 에러 대응

| 에러 | 대응 | 폴백 |
|------|------|------|
| fz-gpt 통신 실패 | 재시도 1회 → 실패 사실 기록 후 검증 2 불능 분기(Phase 5 — fresh-context Agent · `[fresh-context: claude]`, Agent 도 못 띄우면 `[검증 불능 — 사유]` + 사용자 고지) | fresh-context Claude 검증자 |
| fz-gpt 불능 (probe 실패) | ⛔ **날짜·기록 기반 선제 생략 금지** — 호출 직전 probe 1회로 판별한다(직전 `gpt-choice.sh decide` 가 `skip` 이면 probe 도 부르지 않고 `[GPT 미사용 — 사유]`). probe 성립 = kind `availability-probe`(`gpt-call.sh availability-probe` — 역할 없음 · ephemeral) 가 **non-empty 산출 + exit 0**(`--version` 성공은 quota를 증명하지 않는다). probe 실패 시에만 검증 2 불능 분기(Phase 5) 직행 | fresh-context Claude 검증자 |
| Rate < 60% 3회 | 사용자 에스컬레이션 | DEFERRED 마킹 |
| Issue Tracker 손상 | 새 세션 시작 | 수동 관리 |
| pr-review-toolkit 에이전트 없음 (Agent 도구의 agentType 목록에 접두 포함 이름이 없다) | 그 다리(Phase 5 병렬 4 · 5)를 생략하고 보고에 `[L3 생략 — pr-review-toolkit 없음]` 한 줄 (`modules/native-agents.md` 스폰 규칙 6) | 병렬 1~3 과 GPT 검증으로 진행 |
| Workflow 준비 실패 · scriptPath 거부 | `guides/skill-authoring.md` §12 우회 계약 — 0단계 준비(경로 판정 · self-contained · cp · `cmp -s`)가 비0 이면 부르지 않는다. 준비한 복사본까지 거부되면 원본 경로로 낮추지 않는다 | 사용자 에스컬레이션(L4) — ⛔ **SOLO 폴백 아님** |

## Completion → Next
Gate 5 통과 후: `/fz-commit` → `/fz-pr`
