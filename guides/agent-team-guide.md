# Agent & Team Configuration Guide

> **Sources (last audited: 2026-12-23)**: Claude Code 공식 문서(sub-agents · workflows · worktrees · agent-teams)와 Claude 프롬프팅 페이지. 논문과 그 밖의 인용은 개별 `[verified:]` 태그를 따른다. 모델 사실의 정본은 `guides/llm-references.md` §1 이다.
>
> 에이전트 작성과 멀티에이전트 구성을 위한 가이드.
> 에이전트는 `agents/*.md`에 위치한다. 목록과 부르는 곳의 정본은 `modules/native-agents.md` 다.
>
> 기본은 Lead 가 만들고 만들지 않은 눈이 한 번 보는 것이다(`modules/mode-gate.md`). 여러 워커를 쓰는 자리는 `workflows/*.js` 결정적 Workflow 다 — 워커끼리 직접 대화하지 않고 스크립트가 단계 결과를 다음 단계 입력으로 넘긴다. 규약과 실패 복구 사다리 L1~L4: `modules/workflow-contract.md`.

---

## 1. 에이전트 작성법

### 역할 선언 패턴

1줄로 시작한다: `"You are a {role} for {domain/project}."`

구체적 역할 + 도메인을 명시해야 한다.

```
BAD:  "You are a helpful assistant."
GOOD: "You are an architecture critic for a RIBs + Clean Architecture iOS project."
```

- 역할이 모호하면 에이전트가 범용 응답을 생성한다.
- 도메인을 명시하면 MCP 도구 선택과 분석 깊이가 달라진다.

### MCP 도구 계층화

에이전트가 사용하는 도구는 4-tier로 계층화한다.

| Tier | 용도 | 예시 |
|------|------|------|
| Primary (항상 사용) | 핵심 분석 도구 | Lead 가 넘긴 참조 근거 파일 + serena find_symbol, get_symbols_overview — 구현(conformance) 탐색은 Lead 의 serena find_implementations |
| Secondary (필요 시) | 보조 도구 | context7 query-docs |
| Fallback | 위 도구가 없거나 실패할 때(심볼 도구는 아래 공통 블록이 먼저다) | Read, Grep, Glob |
| Unavailable (Workflow `tools:` allowlist 에 없음) | Lead 전용 | Atlassian, XcodeBuild, LSP (일부) |

> 심볼 도구(Serena `find_symbol` · `find_referencing_symbols` · `get_symbols_overview` · `find_implementations` · `find_declaration`)의 사용 · 폴백 · 보고는 등급 줄이 아니라 본문의 공통 블록 `## Symbol tools — use them whenever they are in your tool list` 가 정한다. 그 도구를 `tools:` 에 가진 에이전트는 이 블록을 글자 그대로 싣는다(원문: `templates/agent-template.md`). 끔 신호 줄은 `modules/tool-status.md` § 워커 심볼 도구, 점검 낱말마다 할 일은 `modules/symbol-tools-audit.md` 에 있다.

> 스킬의 코드 탐색 폴백은 Serena MCP → LSP 도구(스킬 `allowed-tools` 에 있을 때) → Grep/Glob → Read 순이다. Context7 은 코드 탐색 폴백이 아니다 — 외부 라이브러리·API 의 버전별 문서를 가져오는 도구다: "Context7 pulls up-to-date, version-specific documentation and code examples straight from the source" [verified: https://github.com/upstash/context7]. 라이브러리·플랫폼 API 시그니처를 확인할 때 쓰고, 프로젝트 코드 위치를 찾는 데는 쓰지 않는다. 스킬별 실제 폴백은 그 스킬의 에러 표를 따른다(예: `skills/fz-search/SKILL.md` — Serena 연결 실패 → Grep + Glob).

에이전트 파일의 도구 전략 절에는 등급 줄(Primary · Secondary · Fallback · Unavailable)을 선언한다 — 심볼 도구 규칙은 등급 줄이 아니라 위 공통 블록이다:

```markdown
## Tools Strategy
- **Primary**: Lead 가 넘긴 참조 근거 + serena find_symbol, serena get_symbols_overview
- **Secondary**: context7 query-docs (외부 문서 참조 시)
- **Fallback**: Read, Grep, Glob
- **Unavailable**: 빌드 MCP 도구, Atlassian (Lead에게 요청)
```

### 중요: 워커 도구 제약

fz 워커는 에이전트 파일의 `tools:` 허용 목록에 적힌 도구만 부른다. 아래 도구는 그 목록에 넣지 않았다(플랫폼 제약이 아니라 fz 의 배정이다):

- **Atlassian (JIRA)** -- Lead에게 요청하여 이슈 조회/생성
- **빌드 MCP 도구** -- Lead에게 요청하여 빌드/테스트 실행
- **일부 LSP 도구** -- Lead가 빌드 검증 후 결과 공유

에이전트가 이 도구들이 필요하면 **호출한 워크플로의 반환 스키마에 있는 칸**에 적고 Lead가 수행한다(예: `peer-review.js` 의 `unverifiedPremises`). 직접 띄운 눈은 반환 산문의 '확인하지 못한 것' 줄에 적는다.

> Workflow 경로에는 P2P 채널이 없고
> (`guides/skill-authoring.md` §12 의 OVERRIDE 블록이 명시 금지), 반환값이 유일한 출력 채널이다.

### 모델 선택 기준

| 역할 | 모델 |
|------|------|
| Lead 세션 · Workflow 병합 판단 | fable |
| 판단하는 눈 · 리뷰 렌즈 | opus |
| 찾기만 하는 일 · 넓게 훑기 | sonnet |

에이전트 파일 `model:` 은 표기용 기본값(`sonnet`)을 유지하고, 실제 배정은 부르는 쪽이 호출마다 명시한다:

```js
// workflows/{skill}-{pattern}.js — ⛔ Workflow 안에서는 이것이 모델 배정의 정본이다
await agent(prompt, { agentType: 'fz:review-arch', model: 'opus', effort: EFFORT, schema: … })
```

Lead 가 직접 띄울 때는 `Agent` 호출 인자의 `model` · `effort` 다(`modules/native-agents.md` § 띄울 때 지킬 것).

### Same-model Cross-Verify Reflection Rate 정책 (UC-5, v4.8.0)

> **동종 모델 맹점** (3/3 동일 모델이 동일 이슈 미탐지): 같은 모델은 같은 지식 갭 공유 → GPT 를 켠 세션이면 GPT(이종 모델) cross-validation 필수. "diff에 부재가 나타나지 않는" 패턴(상속 체인, optional DI, willSet 연쇄)에서 발생. 대상 앱 PR 교훈 참조
> 본 §은 Reflection Rate 측정에서 무엇을 빼는지만 정한다.

**Canonical Rule (exclusion)**:
- **동종 모델 cross-verify** (search-symbolic ↔ search-pattern 양쪽 sonnet, review-arch ↔ review-quality 양쪽 opus 등):
  - **Headline Reflection Rate에서 제외**
  - 이유: 같은 모델은 같은 지식 갭 공유 → false high reflection rate 방지
- **이종 모델 cross-verify** (Claude ↔ GPT, sonnet ↔ opus):
  - Headline Reflection Rate에 포함 (full credit, weight 1.0)

### 모델 배정

⛔ **실제 모델은 `workflows/*.js`의 `opts.model`, 직접 띄울 때는 호출 인자가 결정한다** (정본: `modules/governance.md` § Truth-of-Source). 에이전트 파일의 `model:` 은 **기본값 표기**이며 부르는 쪽이 override한다 — `modules/peer-review-tiers.md`가 이 override를 이미 문서화한다

예외가 셋 있다 [verified: https://code.claude.com/docs/en/sub-agents 2026-12-23]. 실제로 돈 모델은 `/tasks` 의 서브에이전트 행에서 확인한다.

- `CLAUDE_CODE_SUBAGENT_MODEL_FORCE` 를 켜면 정의와 호출의 모델 지정을 무시한다. 워크플로 에이전트에도 걸린다
- 메인 대화와 같은 계열의 별칭은 메인 대화의 판으로 돈다. 예: 메인 대화가 Opus 옛 판이면 `opus` 워커도 그 판이다
- 조직의 `availableModels` 허용 목록이 막은 모델은 다른 모델로 바뀐다

동시 실행 상한의 정본은 `guides/model-guide.md` §5 이고 요약은 아래 §4 에 있다.

### Agent 파일 체크리스트

- [ ] name: `{domain}-{specialty}` (예: `plan-structure`, `review-arch`)
- [ ] description: 반환물 한 줄 + 호출 계약 한 줄 (워크플로 내부 워커는 '직접 쓰지 않는다' · Lead 가 직접 부르는 에이전트는 그 호출처 — `templates/agent-template.md`)
- [ ] model: 기본 sonnet — ⛔ 실제 배정은 `workflows/*.js` `opts.model`이 정본
- [ ] tools: 최소 필요 도구만 (4-tier 전략 포함)
- [ ] 출력 채널 규칙 포함 (⛔ P2P SendMessage 아님 — Workflow OVERRIDE 블록이 P2P를 금지한다)
- [ ] MCP 도구 4-tier 전략 포함
- [ ] 결과 보고 형식 명시 (Markdown 구조)

Agent 템플릿: `templates/agent-template.md`를 기반으로 작성한다.

---

## 2. 멀티에이전트 설계법


### Task Brief 5요소 (에이전트에게 작업 배정 시 필수)

```
[Role] 당신의 역할은 {역할}입니다
[Context] {작업 배경 + 이전 단계 결과}
[Goal] {구체적 목표 + 측정 가능한 완료 조건}
[Constraints] {건드리지 말 것 + 규칙}
[Deliverable] {기대 산출물 형식}
```

### Lead의 역할

1. **호출**: 스킬의 Workflow 를 부르고 워커에 줄 컨텍스트를 args 로 넘긴다
2. **게이트 실행**: 빌드 검증, GPT 검증 등 Lead-only 작업
3. **통합과 최종 판정**: 반환을 합치고 엇갈린 판정을 정한다
4. **사용자 소통**: 결과 보고, 승인 요청

### 채널 우선순위 원칙 (브리프 > 에이전트 기본 지시)

에이전트 정의의 기본 통신/출력 지시보다 **스폰 브리프가 명시한 채널이 항상 우선**한다. 브리프가 출력 채널(파일 Write / 구조화 반환 / final message)을 지정하면, 에이전트 정의의 기본 지시는 그 브리프 범위에서 무효화된다.

- 근거: 스폰 컨텍스트(백그라운드 subagent, Workflow agentType, native Agent())에 따라 기본 채널 도구가 없을 수 있다. 에이전트가 정의의 기본 채널을 브리프보다 우선하면 그 호출이 실패한다.
- 이중 강제: (1) 에이전트 작성 시 본 원칙 준수 (2) Workflow는 OVERRIDE 블록으로 런타임 재강제 (`guides/skill-authoring.md` §12).
- ⛔ native Agent()/L3 경로에도 똑같이 적용한다 — 근본 원인은 특정 도구가 아니라 "기본 지시가 브리프를 override"하는 우선순위다.

### 실패 분류 원칙 (기존 실패 주장 = 기준 트리 실행 동반)

하위 에이전트가 시험 실패를 '원래 있던 문제(pre-existing)' 로 보고하려면 같은 명령을 기준 트리(출하 태그 · main)에서 돌린 결과를 함께 낸다. 기준 트리에서 통과하면 그 실패는 이번 변경의 회귀다. 마지막 통과 기록이 오래됐다는 것만으로는 분류하지 않는다. 브리프에 이 규칙을 싣고, Lead 는 근거 없는 '원래 있던 문제' 보고를 회귀 후보로 받는다(F-1267).

### 변이 요구 원칙 (판정 코드를 맡길 때)

판정 · 탐지 코드를 하위 에이전트에 맡기는 브리프는 변이 시험을 검사를 지우는 삭제 변이로만 요구하지 않는다. 기준문의 성질마다 그보다 약한 그럴듯한 오구현 변이(일부 꼴만 거부 · 첫 후보만 고름 · 언급을 실행으로 셈 등)를 1개 이상 요구하고, 각 성질이 셀 하나에 대응하게 한다. 삭제 변이 표는 기준문보다 약한 구현을 가르지 못한다(F-1269).

---

## 3. Workflow 넷

> 상세 구현은 각 `workflows/*.js`가 정본이다. 아래는 빠른 매핑만. 규약: `modules/workflow-contract.md`.

| 스크립트 | 스킬 | 하는 일 (스크립트가 단계 결과를 다음 단계 입력으로 넘긴다 — 에이전트 간 직접 대화 없음) |
|------|------|------------------------------|
| `workflows/discover-adversarial.js` | fz-discover `--deep` | plan-structure 가 경로를 만들고 조건에 도전하면 arch-lens 가 비용 · 위험을 매긴다 |
| `workflows/peer-review.js` | fz-peer-review `--deep` | 세 렌즈가 따로 보고 서로의 결과를 교차 확인한 뒤 review-counter 가 반론한다 |
| `workflows/search-cross-verify.js` | fz-search `--deep` · fz-pr-digest | search-symbolic(심볼) ∥ search-pattern(텍스트) → 교차 확인 → 병합 |
| `workflows/swarm.js` | 여러 스킬 공용 | 서로 독립인 조각을 조각당 워커 하나로 판정한다 |

병합은 워크플로마다 다르다 — 스크립트 안의 통합 단계(예: search-cross-verify)가 하거나, 반환 뒤 Lead 가 한다. 최종 판정은 Lead 가 한다.

---

## 4. 모델 전략

### 3-Tier 원칙

| Tier | 모델 | 역할 | 비용 |
|------|------|------|------|
| Tier 1 (판단) | fable | Lead 세션 + Workflow 병합 판단 1곳(search-cross-verify) | 최상 |
| Tier 2 (눈) | opus | 만들지 않은 쪽에서 보는 눈 · 피어 리뷰 렌즈 · discover 경로 생성 | 높음 |
| Tier 3 (단순) | sonnet | retrieval·breadth 성격 (search 탐색, discover lens fan-out) | 중간 |

- **haiku**: 이 프로젝트에서 미사용. 고성능 추론이 목표이므로 품질 저하 불가. Haiku 5.5 를 retrieval 층에서 sonnet 과 비교한 적은 없다 — 비교 측정 후보다 `[미검증: 측정 없음]`.
- **동시 opus ≤3 원칙**: 팀이 아니라 **세션 전역** 상한이다 — fable · 총합 상한까지 정본은 `guides/model-guide.md` §5 '동시 실행 상한' 이다.
  - **순차 승격** 허용: 병렬 opus 스폰은 순차 승격으로도 상한(≤3)을 넘지 않도록 유지한다.
- **sonnet 상한**: 모델별 상한은 없고 총 상한에 든다(Lead 제외 · 모델 무관) — 띄우기 전에 함께 잰다(`--add` 에 줄 수: `modules/workflow-contract.md` 0단계).
- **Lead 모델 — `fable` alias**(가리키는 모델은 `guides/llm-references.md` 머리): 판단 tier 모델. Lead는 세션 모델(`/model fable`)로 Fable이고, Workflow 판단 지점은 서브에이전트도 `model: "fable"` 지정 [verified: 환경 실측 2026-06-12, Agent tool model enum]. 승격 기준·옵션 비교는 `guides/model-guide.md` §5. 가격 정본은 `guides/llm-references.md` § 1.2 모델 프롬프팅의 about-claude/pricing 행 [verified: https://platform.claude.com/docs/en/about-claude/pricing].

### 자리별 모델

| 자리 | opus | sonnet | fable |
|-----------|----------------|------------------|----|
| 직접 띄우는 눈 | review-correctness · arch-lens · plan-structure | -- | -- |
| `peer-review.js` | review-arch · review-quality · review-correctness · review-counter | -- | -- |
| `discover-adversarial.js` | plan-structure | plan-structure(lens fan-out) · arch-lens(cost) | -- |
| `search-cross-verify.js` | -- | search-symbolic · search-pattern | plan-structure(병합) |
| `swarm.js` | 기본 워커 review-correctness | -- | -- |

호출마다의 값은 `tests/fixtures/model-effort-baseline.json` 이 label 별로 고정하고 `scripts/lint-model-explicit.sh --baseline` 이 대조한다.

---

## 5. GPT 통합

### cross-model 상호검증 원칙

- GPT 호출은 스킬·단계별 kind 로 배선된다 — 정본 `scripts/gpt-kinds.json` · 생성 표 `skills/fz-gpt/SKILL.md` § 서브커맨드.
- **Lead가 직접** `/fz-gpt`를 실행한다 (에이전트가 GPT를 직접 호출하지 않음).
- Claude (opus/sonnet) + GPT (다른 모델)의 교차 검증으로 blind spot을 보완한다.
- ⊕ **독립 첫 패스**(fz-peer-review · fz-plan · fz-modernize 기본 · fz-review 는 opt-in `--gpt-independent`): GPT 가 Claude 산출을 보기 **전에** 같은 입력으로 따로 리뷰 · 플랜한다(`scripts/gpt_independent.sh` — 강제 격리). 합치는 것은 스크립트다(`review_merge.py` · `plan_divergence.py`) — 교차 검증은 그 뒤의 일이다. 규약 `modules/cross-validation.md` § 독립 첫 패스

### 검증 게이트 삽입 위치

> 정본은 `scripts/gpt-kinds.json` 이고 kind·호출자 전체 표는 `skills/fz-gpt/SKILL.md` § 서브커맨드의 생성 표(gpt-kinds:kinds)다. 아래는 주요 게이트만 적는다.

| 시점 | GPT 명령 | 대상 |
|------|-----------|------|
| plan 완료 후 (/fz-plan Phase 2) | `/fz-gpt verify` (+ `verify-gates`) | 설계 검증: 제약 위반, 누락 확인 |
| 코드 리뷰 (/fz-review Phase 5) | `/fz-gpt review` | 코드 리뷰 (주력) |
| 수정 뒤 (/fz-fix Step 4 · 단독으로 끝나는 /fz-code) | `/fz-gpt check` | 빠른 검증 (verdict contract) |
| 사용자가 부를 때 | `/fz-gpt final` (major 가 있으면 `final-deep` · `final-da`) | PR 전 최종 리뷰 — 자동으로 부르지 않는다 |

### GPT 결과 처리 흐름

```
Lead --> /fz-gpt verify --> GPT 결과 수신
  결과가 PASS --> 다음 단계 진행
  계획 검증이 needs_revision --> fz-plan Phase 3 에서 계획에 반영
  코드 검증이 FAIL --> Lead가 고친다
    --> 수정 후 재검증(라운드 상한: `modules/cross-validation.md`)
```

GPT 결과와 Claude 에이전트 결과가 충돌하면 Lead가 판단하고 사용자에게 보고한다.

---

## 6. Anti-Patterns

| Anti-Pattern | 이유 | 대안 |
|-------------|------|------|
| 단순 작업에 서브에이전트 과다 | 조율 비용이 이득보다 크다. Opus 는 위임을 쉽게 하므로 비용이 중요하면 위임에 상한을 두라는 것이 공식 처방이다 [verified: https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/prompting-claude-opus-5 2026-12-23] | Lead 가 직접 한다 + **명시 캡**. 방어선은 fz 상한(**opus 동시 ≤3 · 총 ≤4** — 정본 `guides/model-guide.md` §5)이다. 플랫폼 상한은 훨씬 느슨하다. Agent 도구 풀: **기본 동시 64**(메모리 4GB 이하 32 · v2.1.349 부터 · `CLAUDE_CODE_MAX_CONCURRENT_SUBAGENTS`), **depth 3**(`CLAUDE_CODE_MAX_SUBAGENT_SPAWN_DEPTH`) [verified: https://code.claude.com/docs/en/sub-agents 2026-12-23]. Workflow 에이전트는 이 풀에 들지 않는다: **기본 동시 16**(CPU 가 적으면 더 적다 · `CLAUDE_CODE_WORKFLOW_MAX_CONCURRENT_AGENTS` 로 1~256), **실행당 1,000** [verified: https://code.claude.com/docs/en/workflows 2026-12-23]. 세션 누적 스폰 상한은 없다 |
| ↳ Fable 5.2 (Lead) | 위임을 권하는 하네스에서는 쉽게 위임하고, `xhigh` 이상에서는 자기 작업을 검토시키려고 서브에이전트를 쓴다. 서브에이전트가 세션 비용의 큰 몫이 될 수 있다. 최소한의 서브에이전트 도구만 둔 짧은 과제에서는 거의 쓰지 않았다 [verified: https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/prompting-claude-fable-5-2 2026-12-23] | 과하면 위임을 권하는 지시문(시스템 프롬프트 · 스킬 · 에이전트 파일)부터 고친다. 서브에이전트가 쓰는 모델도 확인한다 |
| ↳ Opus 5.6 (현행 워커) | 5.6 과 5.5 프롬프팅 페이지에는 subagent 캡 절이 없다. 5.6 은 5.5 용 프롬프트를 유지하라 하고 [verified: https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/prompting-claude-opus-5-6 2026-12-23], 5.5 는 Opus 5 패턴을 출발점으로 둔다 → **캡 절 부재는 캡 폐기 근거가 아니다**. 다중 에이전트 하네스에는 시간 예산 신호를 권한다 — *"give the model a time budget. Have your harness add a short line at the end of each message it sends back to the model, giving the elapsed time against that budget in seconds"* [verified: https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/prompting-claude-opus-5-5 2026-12-23] | 위 명시 캡 유지 + 시간 예산. 모델이 예산보다 훨씬 일찍 끝낼 수 있어 원하는 시간보다 조금 넉넉히 잡는다 |
| coupled 작업 fan-out | tightly-coupled 구현/리팩토링은 병렬 분해 시 MAST 실패(inter-agent misalignment·task verification 범주) [verified: https://arxiv.org/abs/2503.13657v3 "Why Do Multi-Agent LLM Systems Fail?" — 14 modes / 3 범주, Cemri Berkeley, v3, NeurIPS 2025]. 추론 토큰을 같게 두면 단일 에이전트가 멀티에이전트와 같거나 낫다는 결과는 다중 홉 추론 과제에서 나왔다 [verified: https://arxiv.org/abs/2604.02460v2 2026-12-23 — 초록 · 다중 홉 추론, 코딩 과제 아님]. | single-thread 구성 + fan-out 시 prior-agent trace 공유 (task blurb 아님) |
| 단독 `Agent` 호출로 여러 단계 처리 | 단계 결과를 다음 단계로 넘기고 합칠 스크립트가 없다 | Workflow `agent()` 사용 (`modules/workflow-contract.md`) |
| 만든 쪽이 자기 결과를 승인 | 자기 산출의 빈틈은 스스로 보기 어렵다 | 만들지 않은 눈이 한 번 본다(`modules/mode-gate.md`) |
| 모든 에이전트 opus | 비용 초과, 불필요한 자원 사용 | 3-Tier (병합 판단=fable · 눈=opus 동시 ≤3 · retrieval·breadth=sonnet) |
| 에이전트 간 Lead 중계 | 지연 + 컨텍스트 손실 | 스크립트가 단계 결과를 넘기도록 스테이지를 나눈다 |
| MCP 도구 무분별 사용 | 실패 시 복구 불가 | 4-tier 도구 전략 |
| 모델 미명시 | 부르는 자리마다 모델이 달라 혼란 | 호출마다 명시 (⛔ 에이전트 파일 주석 아님) |

---

## 7. 새 에이전트 추가 체크리스트

새 에이전트를 추가할 때 다음을 확인한다:

- [ ] `templates/agent-template.md` 기반으로 작성했는가?
- [ ] 기존 에이전트와 역할 중복이 없는가? (`modules/native-agents.md` § fz 에이전트 표의 '보는 것' 열과 대조)
- [ ] MCP 도구 4-tier 전략을 명시했는가?
- [ ] 출력 채널 규칙을 포함했는가? (⛔ P2P SendMessage 아님 — `guides/skill-authoring.md` §12 OVERRIDE)
- [ ] 모델 배정을 **부르는 쪽(`workflows/*.js` `opts.model` · `Agent` 호출 인자)에 명시**했는가? (⛔ 에이전트 주석 아님 — `scripts/lint-model-explicit.sh`가 검출)
- [ ] `/fz-manage check` 통과 (에이전트 건강 체크 #7)?
- [ ] `guides/prompt-optimization.md` 10대 원칙을 준수하는가?

### 추가 시 업데이트 필요 항목

1. `modules/native-agents.md` § fz 에이전트 표에 1줄 추가
2. 관련 `workflows/*.js` 스크립트의 `agent()` 구성 업데이트
3. 해당 `workflows/*.js` 스테이지의 입출력 계약(schema) 업데이트 (⛔ P2P 규칙 아님)
4. 그 콜의 `opts.model` 지정 + § 4 자리별 모델 표와 `tests/fixtures/model-effort-baseline.json` 갱신

에이전트 목록은 `modules/native-agents.md` 한 곳에만 적는다(`scripts/lint_contracts.py` #16 이 `agents/` 폴더와 대조한다).

---

## 8. Agent Frontmatter 고급 기능 (v2.1+)

> Source: Claude Code 공식 Sub-agents/Agent Teams 문서 (2026-03, v2.1.32+). 기존 fz 에이전트에 점진적으로 적용 — 단 `hooks`(§8.3) · `mcpServers` · `permissionMode`(§8.5)는 플러그인 에이전트에서 무시되므로 적용 대상이 아니다.
> Agent teams 는 실험 기능이고 기본 비활성(`CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS=1` 로 켠다)이다. 켜면 이름 붙인 서브에이전트가 팀원이 될 수 있다 — fz 는 켜지 않는다 [verified: https://code.claude.com/docs/en/agent-teams, 2026-11-01]

### 8.1 Persistent Memory (`memory` 필드)

에이전트가 세션 간 학습 내용을 영속 저장한다. `~/.claude/agent-memory/{name}/` (user) · `.claude/agent-memory/{name}/` (project) · `.claude/agent-memory-local/{name}/` (local — 버전 관리에 넣지 않을 것).

```yaml
---
name: example-agent
memory: project
---
```

- 시스템 프롬프트에 `MEMORY.md` 의 첫 200줄 또는 25KB(먼저 닿는 쪽)가 실린다. 넘으면 에이전트가 정리하라는 지시를 받는다 [verified: https://code.claude.com/docs/en/sub-agents 2026-12-23]
- ⛔ **fz 에이전트에는 쓰지 않는다** (2026-09-26, A2-01). 두 가지가 충돌한다:
  1. `memory` 필드는 **Read/Write/Edit 도구를 자동 부여**한다(Claude Code sub-agents 문서 · 2026-09-25 감사에서 로더 코드로 확인 · 런타임 에이전트 목록에서도 `memory` 필드가 있는 5개만 Write·Edit 를 가졌다). 이 도구들은 메모리 폴더 밖에서도 동작한다 [verified: https://code.claude.com/docs/en/sub-agents 2026-12-23]. fz 에이전트는 디스크를 쓰지 않는 계약이다(파일은 Lead 가 고친다). 필드 하나가 스키마로 막은 쓰기 권한을 되살린다
  2. 한 run 이 쓴 에이전트 메모리를 다음 run 이 읽는다(실측: 실험 run 의 메모리를 이후 run 이 25회 읽었다) — 같은 입력의 반복 측정(A/B)이 서로 다른 입력이 된다
- 재유입 방지: `scripts/lint_contracts.py` #N13 이 `agents/`·`templates/` 의 `memory:` 를 막는다. 위 예시 블록은 기능 설명이라 검사 범위 밖이다

### 8.2 Skills Preloading (`skills` 필드)

에이전트 context에 스킬 내용을 사전 주입한다. Read(SKILL.md) 턴이 불필요해진다.

```yaml
---
name: review-arch
skills:
  - arch-critic
---
```

- 스킬 전체 내용이 시스템 프롬프트에 포함됨 — 2026-11-01 재대조: 전체 내용 주입·`skills:` 의 처음 32개까지 [verified: https://code.claude.com/docs/en/sub-agents]
- 부모 대화에서 부른 스킬을 이어받지 않는다. 선언은 본문을 **미리 싣는** 데만 필요하다 — `Skill` 도구가 있는 에이전트는 선언하지 않은 스킬도 부를 수 있다. fz 에이전트의 `tools:` 에는 `Skill` 이 없어 선언이 유일한 길이다. 원문: *"It doesn't see your conversation history, the skills you've already invoked, or the files Claude has already read."* [verified: https://code.claude.com/docs/en/sub-agents 2026-12-23]
- **주의**: 스킬 내용이 context를 소비하므로 필요한 스킬만 선별

### 8.3 Per-Agent Hooks (`hooks` 필드)

⛔ **fz 에이전트에는 적지 않는다 — 플러그인 에이전트는 이 필드를 지원하지 않는다**: 플러그인에서 불러올 때 `hooks` · `mcpServers` · `permissionMode` 가 무시된다 [verified: code.claude.com/docs/en/sub-agents, 2026-11-16]. `agents/*.md` 는 셋 다 쓰지 않는다. 아래 예시와 표는 **플러그인 밖에서 정의한 에이전트**에만 해당한다. fz 본체가 스스로 등록하는 훅은 Stop 항목 하나다(루트 `hooks/hooks.json` → `gate_stop_hook.py --audit-only` — 워커 심볼 도구 사용을 세고 · 기록하고 · 알릴 뿐 막지 않는다 · `.claude-plugin/plugin.json` 에는 `hooks` 키가 없다). 막는 훅은 여전히 선택 설치다 — 완료 게이트 차단 항목(`examples/hooks.json.example` 을 설정에 옮긴다)과 선택형 하위 플러그인 `mods/fz-guard/hooks/hooks.json` 이 맡는다.

플러그인 밖에서 정의한 에이전트는 에이전트별 라이프사이클 훅으로 자동 품질 게이트를 구현할 수 있다.

```yaml
---
name: {쓰기 도구를 가진 에이전트}
hooks:
  PostToolUse:
    - matcher: "Edit|Write"
      hooks:
        - type: command
          command: "./scripts/lint-check.sh"
---
```

⛔ 쓰기 도구를 실제로 가진 에이전트에만 적용되는 패턴이다 — fz 에이전트처럼 읽기만 하고 고치는 것은 Lead 가 하는 에이전트에서는 `Edit`/`Write` PostToolUse 훅이 **영원히 발화하지 않는다**.

| 이벤트 | 용도 | 예시 |
|--------|------|------|
| PreToolUse | 도구 사용 전 검증 | Bash 명령 화이트리스트 |
| PostToolUse | 도구 사용 후 검증 | 편집 후 린트 실행 |
| Stop | 에이전트 완료 시 | 최종 출력 형식 검증 |

- **팀 훅**: `TeammateIdle` (exit 2=계속 작업), `TaskCompleted` (exit 2=완료 차단)은 settings.json에서 정의

### 8.4 Worktree Isolation (`isolation` 필드)

에이전트가 격리된 git worktree에서 실행된다. 파일 충돌 방지.

```yaml
---
name: {디스크를 수정하는 에이전트}
isolation: worktree
---
```

- 변경 파일 · 미추적 파일 · 새 커밋이 하나도 없으면 worktree 를 바로 정리할 수 있다. 하나라도 있으면 남는다
- ⛔ 갈라지는 자리는 지금 `HEAD` 가 아니라 **저장소의 기본 브랜치**다. 기능 브랜치에서 병렬로 고치면 그 브랜치의 커밋이 빠진 트리에서 시작한다. 지금 `HEAD` 에서 시작하려면 `worktree.baseRef` 를 `"head"` 로 둔다 [verified: https://code.claude.com/docs/en/worktrees 2026-12-23]
- **적용**: 디스크를 **직접 수정하는** 에이전트의 병렬 실행 시 충돌 방지
- fz 에이전트는 `tools:`에 **쓰기 도구가 없다** — 디스크를 수정하지 않으므로 worktree 격리가 **불필요**하다. 근거: `guides/harness-engineering.md` "capability ≠ authorization" + 스키마 수준 필터링

### 8.5 기타 유용한 필드

| 필드 | 용도 | fz 활용 |
|------|------|---------|
| `effort` | 에이전트별 effort. 세션 값을 이기고 `CLAUDE_CODE_EFFORT_LEVEL` 에는 진다 | 정의에 적지 않고 호출마다 `opts.effort` 로 넘긴다(순서의 정본: `modules/mode-gate.md` § effort) |
| CLAUDE.md 생략 필드(이름은 공식 sub-agents 페이지) | 사용자 · 프로젝트 · 로컬 CLAUDE.md 를 싣지 않고 시작(v2.1.271 부터 · 관리 정책 파일은 실린다) | 미사용. 필요한 규칙을 브리프로 다 받는 에이전트에서만 후보다 |
| `maxTurns` | 에이전트 턴 수 제한 | 과도한 분석 방지 |
| `disallowedTools` | 도구 차단 (denylist) | `tools` allowlist의 보완 |
| `permissionMode` | 에이전트별 권한 | ⛔ **fz 에이전트에는 적지 않는다 — 플러그인 에이전트는 이 필드를 지원하지 않는다**: 플러그인에서 불러올 때 `permissionMode` 가 무시된다 [verified: code.claude.com/docs/en/sub-agents, 2026-11-16]. fz 워커의 권한 방어는 **스키마 수준 `tools:` 허용 목록**이다(어느 에이전트에도 쓰기 도구를 주지 않는다). 플러그인 밖에서 정의한 에이전트라면 **세션 모드가 먼저다** — 메인 대화가 `bypassPermissions` · `acceptEdits` · auto 모드면 서브에이전트도 그 모드로 돌고 이 필드는 무시된다. `default` · `dontAsk` 면 이 필드에 적은 모드로 돈다. 워크플로 서브에이전트도 같은 규칙으로 정해진다 [verified: code.claude.com/docs/en/sub-agents#permission-modes · code.claude.com/docs/en/workflows, 2026-11-16] |
| `mcpServers` | 에이전트별 MCP | ⛔ **fz 에이전트에는 적지 않는다** — 플러그인에서 불러올 때 이 필드는 무시된다(§8.3 · [verified: code.claude.com/docs/en/sub-agents, 2026-11-16]). fz 에이전트는 이 필드를 쓰지 않고 `tools:` 에 MCP 도구를 직접 나열한다 — review-arch = serena `find_symbol`·`find_referencing_symbols`·`get_symbols_overview` + context7 `query-docs`, review-quality = 같은 구성에서 `get_symbols_overview` 제외 |
| `background: true` | 항상 백그라운드 | 탐색/캐싱 에이전트에 적합 |

필드 이름은 표와 글자까지 같아야 한다. Claude Code 는 모르는 필드를 오류 없이 무시한다. 오타는 `claude --debug` 로그에서 `does not recognize or apply` 를 찾아 확인한다(v2.1.296 부터) [verified: https://code.claude.com/docs/en/sub-agents 2026-12-23].

---

## Quick Reference

```
에이전트 작성:
  1. agent-template.md 복사
  2. 역할 1줄 선언
  3. 도구 4-tier 명시
  4. 출력 채널 규칙 추가
  5. 체크리스트 확인
  6. native-agents.md 표에 등록

멀티에이전트 구성:
  1. 기본은 Lead 가 만들고 만들지 않은 눈이 한 번 본다 (mode-gate.md)
  2. 여러 워커가 필요한 스킬만 workflows/*.js 를 부른다 (규약: workflow-contract.md)
  3. 눈(opus, 동시 ≤3) · 단순 워커(sonnet) · Lead = 호출/게이트/통합

통신:
  에이전트 --> 구조화 반환(schema) --> Lead가 통합

고급 (§8):
  memory: project → 세션 간 학습 (⛔ fz 에이전트 금지 — §8.1)
  skills: [arch-critic] → 스킬 사전 주입
  hooks: PostToolUse → 자동 품질 게이트 (⛔ 플러그인 밖 에이전트 전용 — fz 에이전트에서는 무시된다 · §8.3)
  isolation: worktree → 코드 수정 격리
```
