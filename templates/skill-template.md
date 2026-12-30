# Skill Template

> Template for authoring Claude Code skills (`skills/fz-*.md`).
> Each SKILL.md should stay under **500 lines** — official guidance: *"Keep the `SKILL.md` body under 500 lines for optimal performance."* (https://platform.claude.com/docs/en/agents-and-tools/agent-skills/best-practices)
> **Sources (last audited: 2026-11-16 — 위 500줄 인용 한 줄만 공식 페이지와 대조)**

---

## YAML Frontmatter

Every skill file begins with YAML frontmatter. All 10 fields are listed below.

```yaml
---
name: fz-{name}                          # lowercase+hyphen, 64자 이하 · 공식은 선택 · required (L1 fz 정책)
description: >-                           # 공식은 권장 · required (L1 fz 정책) — the most important field
  {What it does} + {When to use} + {When NOT to use}.
  Bilingual keywords for matching.
user-invocable: true|false               # 공식은 선택 · required (L1 fz 정책)
argument-hint: "[target] [--options]"     # optional
allowed-tools: >-                         # 공식은 선택 · required (L1 fz 정책) — 부른 턴에만 유효한 사전 승인, comma-separated
  mcp__plugin_fz_serena__find_symbol,
  Edit, Read, Grep, Glob, Bash(pattern)
metadata:                                 # required (L2 fz 정책) — fz 자작 키 3종은 이 맵 하위
  provides: [capability-tokens]           # /fz 동적 파이프라인이 소비
  needs: [capability-tokens|none]         # 자기완결이면 [none]
  intent-triggers:                        # for /fz orchestrator routing
    - "한국어|패턴"
    - "english|pattern"
compatibility: >-                         # optional, 1-500 chars
  Node 20+, Python 3.11+                # 필요한 OS · 언어 · 도구의 판
disable-model-invocation: false          # true: 사용자 명시 호출만 허용
---
```

> ⛔ **필수 필드 정본은 `modules/governance.md` § 스킬 최소 기준**이다 — L1(fz 정책 4) + L2(fz 정책 2). Claude Code 공식 사양에서는 모두 선택이고 `description` 만 권장이다. 이 템플릿은 그 정본을 반영하며 재정의하지 않는다.
> ⛔ **제거된 필드 3종** (2026-08-09): `team-agents` · `composable` · `model-strategy` — 전부 fz 자작 필드로 **런타임 효과가 없었다**. 실효 결정자는 팀 구성·모델 = `workflows/*.js`, 파이프라인 = `provides`/`needs`.

---

## Field Guide

| Field | Req? | Purpose | Tips |
|-------|------|---------|------|
| `name` | required | Unique skill identifier | `fz-` prefix, lowercase+hyphen only |
| `description` | required | LLM selection signal | **The most critical field.** Claude picks skills by reasoning over this text — there is no algorithmic router *for Claude's own skill selection*. ⛔ `/fz` is different: it **does** route algorithmically, by matching `modules/intent-registry.md` patterns in Phase 1. Both paths matter — `description` drives Claude, registry patterns drive `/fz`. Write in 3rd person ("Processes files" not "I can help you"). Include what + when + when-not + bilingual keywords. |
| `user-invocable` | required | Whether users can call directly | `false` for sub-skills called only by orchestrators |
| `argument-hint` | optional | Usage hint shown to user | Keep concise: `"[file] [--strict]"` |
| `allowed-tools` | **required (L1 fz 정책)** · 공식은 선택 | Tools Claude may use without asking permission during the turn that invokes this skill — 사전 승인이지 제한이 아니다 | List only what must run without a prompt. 승인은 사용자의 다음 메시지에서 풀린다. 목록 밖 도구도 그대로 호출할 수 있다 — 막을 도구는 `disallowed-tools` 에 둔다. Bash 승인은 패턴으로 좁힌다: `Bash(npm test *)`, `Bash(git diff *)`. 쓰기 꼴은 로컬(add · commit · rebase)도 원격(push · PR 생성 · `gh api`)도 사전 승인하지 않는다 — 임의 인자로 쓰기가 되는 꼴(`gh api *` 등)은 조회처럼 보여도 넣지 않는다. 예외로 `modules/workflow-contract.md` 가 요구하는 Workflow 준비 꼴(`Bash(grep *)` · `Bash(cp *)` · `Bash(cmp *)`)은 다른 인자에도 맞지만 둔다 — 보호가 아니라 Workflow 를 위한 편의다 · 패턴은 보안 경계가 아니다 — `*` 는 공백을 넘어 맞아서 부명령 앞 와일드카드(`git -C * status *`)는 인자에 그 낱말이 든 다른 부명령도 사전 승인하고, 끝 와일드카드는 옵션(`--output` 등)을 막지 못한다. 부명령 앞 와일드카드는 꼭 필요한 꼴에만 쓴다 |
| `provides` | **required (L2 fz)** | Capability tokens this skill outputs | See registry below. `/fz` §3.2 동적 파이프라인이 실제 소비한다 |
| `needs` | **required (L2 fz)** | Capability tokens required as input | Use `[none]` if self-contained |
| `intent-triggers` | **required if `user-invocable: true`** (except `fz` itself) | Patterns for `/fz` orchestrator | Korean and English trigger phrases. ⛔ **`/fz` Phase 1 reads `modules/intent-registry.md`, not this field** — add a row for this skill there with the same patterns, or `/fz` will never route to it. `python3 scripts/lint_contracts.py --only 4` fails when the row or a pattern from this field is missing there. This field documents the skill and feeds `fz-skill eval`. |
| `disable-model-invocation` | optional | Claude의 자동 스킬 호출 방지 | `true` 설정 시 사용자 명시 호출만 허용 |
| `compatibility` | optional | 환경 요구사항 | OS, 패키지, 네트워크 접근 등 |

---

## Capability Token Registry

Tokens used in `provides` / `needs` fields across existing skills:

| Token | Meaning |
|-------|---------|
| `planning` | Structured plan output |
| `architecture-analysis` | Codebase structure understanding |
| `code-changes` | Modified source files |
| `search-results` | Code search / exploration output |
| `review-results` | Code review findings |
| `verification` | Build / test / lint pass confirmation |
| `commit` | Git commit created |
| `pr` | Pull request created |
| `peer-review` | Cross-agent review |
| `file-header` | Standardized file headers |
| `code-quality-analysis` | Quality metrics and findings |
| `documentation` | Generated docs |
| `skill-management` | Skill CRUD operations |
| `pr-digest` | PR summary digest |
| `code-understanding` | Deep code comprehension |
| `structure-explanation` | Feature-level structure walkthrough with 1:1 behavior-to-code mapping |
| `refined-requirements` | Clarified requirements |
| `constraint-matrix` | Constraint analysis output |
| `landscape-map` | Candidate approaches mapped against constraints |
| `trade-off-table` | Side-by-side comparison of candidate approaches |
| `open-questions` | Questions left for planning to resolve |
| `doc-modernization` | Guides and docs refreshed against current external sources |
| `memory-management` | Memory lifecycle operations (audit, gc, organize) |
| `memory-recall` | Context-aware learning retrieval from topic files |
| `screen-shots` | App screen captures with device, font size, and steps recorded |
| `screen-comparison` | Annotated comparison image and a numbered list of differences |
| `team-message` | Draft message or thread digest, shown before anything is posted |
| `weekly-report` | Weekly summary text ready to paste into the meeting page |

---

## SKILL.md Body Structure

Below is the markdown body that follows the YAML frontmatter.

````markdown
# /fz-{name} — {one-line role}

> **행동 원칙**: {1-2 sentences on how this skill behaves}

## 개요

```
Input → Phase 1 → Phase 2 → ... → Output
```

- Feature 1
- Feature 2
- Feature 3

## 사용 시점

```bash
/fz-{name} "example 1"    # explanation
/fz-{name} "example 2"    # explanation
/fz-{name} "example 3"    # explanation
```

## 모듈 참조

> 본문이 이름을 대지 않는 모듈만 적는다 — 단계가 이미 가리키는 모듈은 다시 적지 않는다.

| 모듈 | 용도 |
|------|------|
| `modules/{name}.md` | {언제 왜 읽나} |
| `modules/workflow-contract.md` | Workflow 규약 + 실패 복구 사다리 L1~L4(스킬이 Workflow 를 부를 때만) |

## Workflow (이 스킬이 부를 때만 둔다)

- **Workflow**: `workflows/{skill}-{pattern}.js` 결정적 스크립트가 fan-out/수렴 소유 (`modules/workflow-contract.md`)
- **Agents**: agentType(`fz:`)으로 재사용 — 구조화 출력 반환, Lead 통합
- **Communication**: P2P SendMessage 없음 — 스크립트가 라운드 구현

---

## Phase 1: {Name}

### 절차
1. Step one
2. Step two

### Gate 1: {Condition}
- [ ] Check 1 passes
- [ ] Check 2 passes

---

## Phase 2: {Name}

### 절차
1. Step one
2. Step two

### Gate 2: {Condition}
- [ ] Check 1 passes
- [ ] Check 2 passes

---

## 테스트 케이스 (선택)

### Triggering

| 쿼리 | 예상 | 비고 |
|------|------|------|
| "{트리거 쿼리 1}" | trigger | 일반 케이스 |
| "{트리거 쿼리 2}" | trigger | 보조 케이스 |
| "{비관련 쿼리}" | NOT trigger | → fz-{other} |

### Functional

| Given | When | Then |
|-------|------|------|
| {초기 조건} | /fz-{name} "{입력}" | {예상 결과} |
| {엣지 조건} | /fz-{name} "{입력}" | {예상 결과} |
| {실패 조건} | /fz-{name} "{입력}" | {에러 핸들링} |

상세: `guides/skill-testing.md`

## Boundaries

**Will**:
- Thing this skill does
- Another thing it does

**Will Not**:
- Out-of-scope task -> use `fz-other`
- Another out-of-scope task -> use `fz-another`

## 에러 대응

| 에러 | 대응 | 폴백 |
|------|------|------|
| Build failure | Retry with clean | Report to user |
| File not found | Search alternatives | Ask user for path |

## Completion -> Next

- On success: proceed to `fz-next-skill` or report results
- On partial: list remaining items, suggest retry
- On failure: rollback changes, report root cause
````

---

## Few-shot Examples for `description`

The `description` field determines whether Claude selects this skill. Quality matters.

```
BAD:  "Helps with documents"
       (too vague, no when/when-not, no keywords)

BAD:  "I can help you search code"
       (1st person, no scope boundaries)

GOOD: "프로젝트 코드 탐색 + 구조 분석 + 의존성 추적 스킬. 병렬 교차 검증으로 정확도 확보.
       Use when exploring code structure, tracing symbol dependencies.
       Do NOT use for code modification (use fz-fix or fz-code)."

GOOD: "버그 수정 경량 스킬. 원인 분석 → 수정 → 빌드 검증의 빠른 사이클.
       Use when fixing bugs, resolving crashes, correcting errors.
       Do NOT use for new feature implementation (use fz-code)."
```

---

## Pre-completion Checklist

Before finalizing a new skill, verify:

- [ ] `description` includes what + when + when-not?
- [ ] `description` has bilingual keywords?
- [ ] SKILL.md body under 500 lines?
- [ ] Boundaries section has Will and Will Not (with alternatives)?
- [ ] At least 3 usage examples?
- [ ] Gate conditions are checklistable?
- [ ] Error handling table present?
- [ ] Completion -> Next section present?
- [ ] No aggressive language (avoid CRITICAL, MUST ALWAYS, etc.)?
- [ ] References use explicit paths (`modules/X.md` not just `X.md`)?
- [ ] Triggering test cases 최소 3개 (should + should-NOT)?
- [ ] compatibility 필드 작성? (환경 의존성 있을 때)

---

## Design Principles

| Principle | Application |
|-----------|-------------|
| Action > Role | "Analyze code structure" not "You are an analyzer" |
| Structure > Length | Tables, checklists over prose paragraphs |
| Few-shot > Explanation | 1 example outweighs 50 lines of explanation |
| Will/Won't boundaries | Prevent scope creep with redirect alternatives |
| Gate checklists | Verifiable completion conditions at each phase |
| < 500 lines | Progressive Disclosure — YAML always loaded, body on relevance, refs on demand |
| Explicit paths | `templates/X.md` not just `templates/X.md` |
| Natural language | "Use when..." not "CRITICAL: You MUST..." |

---

## Verification

모든 스킬은 다음 Verification Discipline 규약을 따른다:

- 사실 주장 전 `[verified: source]` 또는 `[미검증: 이유]` 태그 필수
- 외부 모델/도구 판정 인용 시 원문 + `[외부: name]` 태그 (재포장·재수치화 금지)

관련 modules: `modules/uncertainty-verification.md` (Default-Deny), `modules/lead-reasoning.md §1.5` (Speculation-to-Fact Fallacy).

---

## If Workflow is used (조건부 필수)

Workflow(멀티에이전트 오케스트레이션)를 호출하는 스킬이면 다음 필수 (`modules/workflow-contract.md`):

- [ ] frontmatter `allowed-tools`에 `Workflow` 추가 (누락 시 호출마다 권한 질문 · `-p` 실행 · `dontAsk` 모드에서는 거부)
- [ ] 표준 3종 (OVERRIDE 블록 / args 방어 파싱+fail-fast / agentType `fz:` — `guides/skill-authoring.md` § 12)
- [ ] 반환 `{mode, metrics{...}}` 계약 + 검증 oracle (`node scripts/check_wf_syntax.js --root` — 문법 · meta · agentType 의 이름 규칙과 에이전트 파일 실재 + 실 invoke ≥1 — `guides/skill-authoring.md` § 12)
