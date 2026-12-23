# Model Guide — Fable 5.2 (Lead · `fable` alias) · Opus 5.6 (worker)

> ✅ **운용 상태**: 이 블록은 **fz 운용 선택**(배선 · effort 결정 — 바꾸는 것은 별도 회귀 · sweep 뒤다)이고, alias 가 어느 판을 가리키는지와 그 예외(제공자 · 요금제 · fast mode)는 `llm-references.md` 머리에 적는다. Lead = 사용자 `/model fable` 세션(`fable` alias · effort **xhigh**), 실질 생산 워커 = `opus` alias, 단순(retrieval·breadth) 워커 = `sonnet` alias. 판단 지점 3곳(정적) explicit `'fable'` 배선 유지 — `search-cross-verify.js::stage3-merge` + `plan-collaborative.js::stage0-direction`/`::stage0-final` (`파일::label` 좌표 — `tests/fixtures/model-effort-baseline.json` 과 같은 형식 · §재배선 확정 배선), `scripts/lint-model-explicit.sh` 기계 감시. 단 기본 실행 경로에서 도는 fable 은 0 이다 — merge 는 `fz-search --deep` opt-in, direction ×2 는 롤백 경로(`plan-collaborative.js`)에만 있다 (§5 4-axes C)
>
> Lead 와 워커 모델의 사양 · API 동작 차이 · Claude Code 통합 · fz 생태계 적용 전략의 단일 참조.
> 모델 무관 프롬프팅 원칙은 `prompt-optimization.md`, 하네스 설계는 `harness-engineering.md`, 모델을 옮기는 순서는 `model-migration.md` 참조.
>
> **Sources (last audited: 2026-12-23 — 모델 사실 · effort · 폴백 · 서브에이전트 순서 · 프롬프팅 인용 · 이행 점검 절. fz 실측 수치는 다시 재지 않았다) — Tier 1 only:**
>
> - **What's new in Claude Fable 5.2 · Fable 5.2 overview** (Anthropic, live) — platform.claude.com/docs/en/models/fable-5-2/whats-new-fable-5-2 · platform.claude.com/docs/en/models/fable-5-2/overview *(2026-11-16 추가)*
> - **Prompting Claude Fable 5.2** (Anthropic, live) — platform.claude.com/docs/en/build-with-claude/prompt-engineering/prompting-claude-fable-5-2 *(2026-11-16 추가 — 이행 점검 절)*
> - **Opus 5.6 — What's new · Overview · Prompting** — platform.claude.com/docs/en/models/opus-5-6/whats-new-opus-5-6 · …/models/opus-5-6/overview · …/prompt-engineering/prompting-claude-opus-5-6
> - **Prompting Claude Sonnet 5.6** — platform.claude.com/docs/en/build-with-claude/prompt-engineering/prompting-claude-sonnet-5-6
> - **Prompting Claude Fable 5.1** (Anthropic, live) — platform.claude.com/docs/en/build-with-claude/prompt-engineering/prompting-claude-fable-5-1
> - **Prompting Claude Opus 5** (Anthropic, live) — platform.claude.com/docs/en/build-with-claude/prompt-engineering/prompting-claude-opus-5
> - **Prompting Claude Opus 5.5** (Anthropic, live) — platform.claude.com/docs/en/build-with-claude/prompt-engineering/prompting-claude-opus-5-5 *(Opus 5 패턴을 상속한다고 명시 — 위 Opus 5 인용의 존치 근거)*
> - **Prompting Claude Fable 5** (Anthropic, live) — platform.claude.com/docs/en/build-with-claude/prompt-engineering/prompting-claude-fable-5
> - **Pricing** (Anthropic, live) — platform.claude.com/docs/en/about-claude/pricing
> - **Models overview** (Anthropic, live) — platform.claude.com/docs/en/models/overview
> - **Effort** (Anthropic, live) — platform.claude.com/docs/en/build-with-claude/effort *(2026-11-01 추가 — 모델별 thinking 끄기 · per-message effort beta 재확인)*
> - **Claude Code: advisor** (Anthropic, live) — code.claude.com/docs/en/advisor
> - **Claude Code: Model configuration** (Anthropic, live) — code.claude.com/docs/en/model-config
> - **Claude Code: Sub-agents · Workflows · CHANGELOG** (Anthropic, live) — code.claude.com/docs/en/sub-agents · code.claude.com/docs/en/workflows · github.com/anthropics/claude-code/blob/main/CHANGELOG.md *(2026-11-01 추가 — 서브에이전트 모델 결정 순서 · alias 해석 버전)*
> - **Claude Code: Env vars · Memory · Changelog** (Anthropic, live) — code.claude.com/docs/en/env-vars · code.claude.com/docs/en/memory · code.claude.com/docs/en/changelog
> - **Claude Code: Best practices** (Anthropic, live) — code.claude.com/docs/en/best-practices
> - **claude.com/blog/claude-model-and-effort-level-in-claude-code** (Anthropic, live)
> - **fz 실측 2026-09-06** — 트랜스크립트 usage 집계(`scripts/fz_telemetry_report.py --since 2026-07-24 --until 2026-09-06` 로 재현 가능). 원 감사 보고서는 작성자 개인 영역(배포물 아님)
> - **환경 실측** (Claude Code v2.1.170+, 2026-06-12) — Agent tool model enum, /model · /effort 동작

---

## Opus 5.6 운용 (워커 기본 모델, 2026-12-21~)

fz의 실질 생산 워커 모델. 상세 프롬프팅·anti-패턴·deprecated는 `guides/llm-references.md` §1.2·§4·§5 + `prompt-optimization.md` 참조 (중복 회피).

ℹ️ **프롬프트 상속**: 5.6 페이지는 5.5 에서 쓰던 프롬프트를 유지하라고 한다 — "Keep the prompts you run on Claude Opus 5.5, and change them only where you see a behavior that this guide describes." [verified: https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/prompting-claude-opus-5-6 2026-12-23]. 5.5 페이지는 Opus 5 패턴을 출발점으로 둔다 — "Existing Claude Opus 5 prompts should perform well without changes, and the patterns in Prompting Claude Opus 5 remain a reasonable starting point." [verified: https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/prompting-claude-opus-5-5 2026-12-23]. 그래서 5.6 페이지에 없는 행은 그 두 페이지를 출처로 남겼다. `claude-opus-5` 는 **Active**(퇴역 예정일 not sooner than 2027-07-24)이며 현행 워커 자리에서 교체됐을 뿐이다 [미검증: 2026-12-23 에 저장한 공식 원문에서 퇴역일을 찾지 못했다].

⛔ **5.6 페이지의 문구를 워커 입력에 일괄로 넣지 않는다** — 그 페이지는 API 를 직접 부르는 앱용이다: "Claude Code builds its own requests and prompts, so you don't need to add this page's prompts to Claude Code itself." [verified: https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/prompting-claude-opus-5-6 2026-12-23]. 아래 표에는 행동 사실만 적는다.

| 항목 | 값 |
|------|-----|
| Model ID / Context | `claude-opus-5-6`(2026-12-21 출시) · 1M tokens (**기본값이자 최대값**) · 128K 출력 · 퇴역은 2027-12-21 이후 [verified: https://platform.claude.com/docs/en/models/opus-5-6/overview 2026-12-23]. 단가는 `llm-references.md` §1.2 pricing 행 |
| Thinking | **상시 ON — 끄기 불가**(400). 덜 생각하게 하려면 effort 를 낮춘다 [verified: https://platform.claude.com/docs/en/build-with-claude/effort 2026-12-23]. ⚠️ `max_tokens`는 **thinking+응답 합산** 하드캡 — "Thinking counts toward this limit even when it isn't returned to you, so a lower limit can cut off a long turn." [verified: https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/prompting-claude-opus-5-6 2026-12-23] |
| effort | **기본 `medium`**. ⛔ 이전 모델 값을 옮기지 말고 다시 잰다 — "A level doesn't produce the same amount of thinking as it does on Claude Opus 5.5, so test several on your own tasks, including `low`." [verified: https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/prompting-claude-opus-5-6 2026-12-23]. |
| thinking 끄기 — 현행 4종 | **Fable 5.2 · Opus 5.6 불가**(`disabled` → 400) · **Sonnet 5.6 불가**(`disabled` · `between_tools` 모두 400) · **Haiku 5.5** 는 `high` 이하에서만 — "You can also send `thinking: {"type": "disabled"}` at `high` effort or below. At `xhigh` or `max`, it returns a 400 error" [verified: https://platform.claude.com/docs/en/build-with-claude/effort 2026-12-23] |
| 자기검증 | "Claude Opus 5 verifies its own work without being told to. If your prompt contains explicit verification instructions … remove them" + "do not use subagents to verify or double-check your own work" [verified: https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/prompting-claude-opus-5 2026-12-23]. ⛔ 단, **fresh-context 이종 검증자**는 이 권고의 대상이 아니다 (§5 T2 참조) |
| forced tool use | `tool_choice` `{"type":"any"}`·`{"type":"tool",…}` → **400**. Opus 5.5 에서 바뀐 것은 없다 — "It accepts the same thinking, effort, and tool choice settings as Claude Opus 5.5." [verified: https://platform.claude.com/docs/en/models/opus-5-6/whats-new-opus-5-6 2026-12-23]. 대체는 `auto` + strict tool use 또는 structured outputs |
| 도구 호출 사이 텍스트 | 계획과 짧은 갱신은 `text` 블록, 긴 갱신만 빈 `thinking` 블록 — "The plan and most short updates arrive as `text` blocks. Updates longer than a sentence or two arrive as progress-update `thinking` blocks, which are empty by default." [verified: https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/prompting-claude-opus-5-6 2026-12-23]. Fable 5.2(Lead)는 다르다 — 도구 사이 갱신이 `thinking` 블록으로 온다 [verified: https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/prompting-claude-fable-5-2 2026-12-23] |
| 5.5 프롬프팅 추가 패턴 | elapsed 시간 신호 — "give the model a time budget. Have your harness add a short line at the end of each message it sends back to the model, giving the elapsed time against that budget in seconds" · text-only 턴 종료는 보고로 — "Treat a text-only end of turn as a report rather than as proof the task is done" · continuation 상한 — "stop after two or three automatic continuations on the same task" [verified: https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/prompting-claude-opus-5-5 2026-12-23] |
| 5.6 새 행동 — 다른 에이전트의 경고 | 규칙으로 받아 일을 멈출 수 있다 — "It might also treat another agent's warning as a rule and leave the work unfinished." [verified: https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/prompting-claude-opus-5-6 2026-12-23]. → 앞 워커의 경고를 다음 워커 입력에 실을 때 '확인할 것' 으로 적는다 |
| 5.6 새 행동 — 읽는 양 | 검색 · 문서 도구가 있으면 5.5 보다 많이 읽을 수 있다. 읽기를 줄이는 공식 문구는 코딩에는 권하지 않는다 — "The text isn't recommended for coding." [verified: https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/prompting-claude-opus-5-6 2026-12-23] |
| 5.6 새 행동 — 글 길이 | 5.5 보다 짧게 쓴다. 드물게 상세가 필요한 글에서 너무 짧다 [verified: https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/prompting-claude-opus-5-6 2026-12-23]. |
| 5.6 새 행동 — 숫자만 답할 때 | `low` · `medium` 에서 가끔 계산 단계를 건너뛰어 틀린다 [verified: https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/prompting-claude-opus-5-6 2026-12-23]. |
| 5.6 새 행동 — 시간 추정 | 대체로 모델이 일한다고 보고 어림값을 답한다 [verified: https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/prompting-claude-opus-5-6 2026-12-23]. |
| 거절 범주 | `frontier_llm`(사전학습 연구 등) · `cryptanalysis` 가 5.5 보다 넓게 걸린다 [verified: https://platform.claude.com/docs/en/models/opus-5-6/whats-new-opus-5-6 2026-12-23]. Claude Code 의 폴백 대상은 §3 |
| advisor | 폐기 예정이다. 종료 날짜 · 유지 변수 · 운용 규칙의 정본은 `modules/governance.md` § 사각지대다. 끝날 때까지 Fable 5.2 메인은 **Fable 5.2** advisor 만 받는다 [verified: https://code.claude.com/docs/en/advisor 2026-12-23]. 워커는 advisor 를 상속한다(같은 절 운용 규칙 5) |
| 구버전 제거 (`llm-references.md` §5 정책) | manual `budget_tokens`(400)·prefill(미지원)·sampling 파라미터(400)·`interleaved-thinking-2025-05-14`(ignored) + **검증 지시**(over-verification)·**"생각하지 마라" 규칙**·**carried-over effort**. 상세 `llm-references.md` §5 |
| API 직접 호출 시 새 실패 조건 | ① 30일 데이터 보존이 필요하다(ZDR 자격 조직 예외) ② 스키마에 맞추지 못하면 `schema_enforcement_failed` 로 끝난다 ③ `nullable` 처럼 JSON Schema 에 없는 키워드는 대부분 400 ④ 앞 turn 편집은 기본 400 [verified: https://platform.claude.com/docs/en/models/opus-5-6/whats-new-opus-5-6 2026-12-23]. Workflow 의 schema 출력에 ② · ③ 이 그대로 걸리는지는 원문에서 확인하지 못했다 |

---

# Fable 상세 (Lead — `fable` alias · Fable 5.2)

> 이 절의 모델 사실은 Fable 5.2(`claude-fable-5-2`) 원문과 2026-12-23 에 대조했다. Fable 5 · 5.1 페이지의 문장은 5.2 페이지에 대응 문장이 없을 때만 남기고 그 자리에 어느 모델 페이지인지 적었다.
> 이전 Lead 모델은 Fable 5.1(`claude-fable-5-1`)이다 — 사양은 그 모델의 공식 페이지를 본다 [verified: https://platform.claude.com/docs/en/models/fable-5-1/overview 2026-12-23].

## 1. 모델 사양

### Fable 5.2 — 현행 Lead 모델

| 항목 | 값 |
|------|-----|
| Model ID | `claude-fable-5-2` — "**Latest.** Released November 9, 2026." · 퇴역은 2027-11-09 이후 [verified: https://platform.claude.com/docs/en/models/fable-5-2/overview 2026-12-23] |
| Claude Code alias | `fable` — "Uses the Fable model for your provider for your hardest and longest-running tasks" [verified: https://code.claude.com/docs/en/model-config 2026-12-23]. 판 해석과 예외는 `llm-references.md` 머리 |
| 포지션 | "For demanding reasoning and long-horizon agentic work" [verified: https://platform.claude.com/docs/en/models/fable-5-2/whats-new-fable-5-2 2026-12-23]. 기본 출발점은 아니다 — "If you're unsure which model to use, start with Claude Opus 5.6 for most workloads." [verified: https://platform.claude.com/docs/en/models/overview 2026-12-23] |
| 컨텍스트 · 출력 | "a 1M token context window (default and maximum) and 128k max output tokens" [verified: https://platform.claude.com/docs/en/models/fable-5-2/whats-new-fable-5-2 2026-12-23] |
| Thinking | "adaptive thinking is always on" — 끄기 불가, 깊이는 effort 로 정한다 [verified: https://platform.claude.com/docs/en/models/fable-5-2/whats-new-fable-5-2 2026-12-23] |
| Tokenizer | Opus 4.7 에서 도입한 것과 같다 [verified: https://platform.claude.com/docs/en/models/fable-5-2/whats-new-fable-5-2 2026-12-23] |
| 데이터 보존 | 30일 보존이 필요하다. Legacy ZDR 에서는 Anthropic 이 따로 허가하지 않으면 쓸 수 없다 [verified: https://platform.claude.com/docs/en/models/fable-5-2/whats-new-fable-5-2 2026-12-23] |
| effort 기본값 | Claude Code 모델 기본 **`medium`** [verified: https://code.claude.com/docs/en/model-config 2026-12-23] · API 기본 **`high`** — "The API default is `high`. Start there, because most of the gain in capability is already present at `high`." [verified: https://platform.claude.com/docs/en/models/fable-5-2/whats-new-fable-5-2 2026-12-23] |
| 5.1 에서 옮길 때 깨지는 것 | ① 앞 turn 편집이 400 ② 대부분의 모델이 5.2 의 thinking 블록을 읽지 못한다 ③ `computer_20251124` 가 400(Bedrock 제외) ④ API advisor tool 에서 5.2 실행자는 5.2 advisor 만 받는다 [verified: https://platform.claude.com/docs/en/models/fable-5-2/whats-new-fable-5-2 2026-12-23] |

### 가격 비교

단가 표의 정본은 `llm-references.md` §1.2 pricing 행이다. legacy 모델 단가는 공식 pricing 페이지를 본다. 여기에는 배정에 쓰는 비율만 적는다 [verified: https://platform.claude.com/docs/en/about-claude/pricing 2026-12-23].

- Fable 5.2 는 Opus 5.6 대비 입력 · 출력 · 캐시 쓰기 단가가 **2배**, 캐시 읽기는 **같다**
- 위는 단가 비율이다. 현행 두 모델 사이의 비용과 지연은 재지 않았다 [미검증: Fable 5.2 · Opus 5.6 실측 없음]
- 캐시 읽기 배율은 모델마다 다르다 — Fable 5.2 는 입력 단가의 0.025배, Opus 5.6 · Sonnet 5.6 은 0.05배, Haiku 5.5 는 0.1배
- Haiku 5.5 만 프롬프트 길이에 따라 단가가 바뀐다(100,000 토큰 초과 요청이 비싸다)

## 2. API 동작 차이 (Fable 5.2 · Opus 5.6)

✅ **fz 에 닿는 결론**: 아래 이력 편집 규칙은 요청을 직접 만드는 코드의 일이다 — "Nothing changes for you if Claude Code, claude.ai, Claude Managed Agents, or the Claude Agent SDK builds your requests." [verified: https://platform.claude.com/docs/en/models/fable-5-2/whats-new-fable-5-2 2026-12-23]

| 항목 | 동작 | 위반 시 |
|------|---------------|--------|
| **Forced tool use** | `tool_choice`의 `{"type":"any"}` / `{"type":"tool","name":"..."}` 미지원 — 두 모델 모두 [verified: https://platform.claude.com/docs/en/models/fable-5-2/whats-new-fable-5-2 2026-12-23] | **400 `invalid_request_error`** |
| **Thinking** | adaptive **상시 활성 — 끄기 불가**. 두 모델 모두 [verified: https://platform.claude.com/docs/en/models/fable-5-2/whats-new-fable-5-2 2026-12-23] | 400 |
| **앞 turn 편집** | thinking 블록 앞의 `system` · `tools` · 메시지가 바뀌면 요청이 거절된다. 두 모델 모두 기본이 400 이다 [verified: https://platform.claude.com/docs/en/models/fable-5-2/whats-new-fable-5-2 · https://platform.claude.com/docs/en/models/opus-5-6/whats-new-opus-5-6 2026-12-23] | 400(기본) · 블록 드롭(beta) |
| **Thinking 블록 이동** | Fable 5.2 의 블록은 같은 계정(연결 계정 포함)의 Opus 5.6 과 Mythos 5.2 만 읽는다. Opus 5.6 의 블록은 다른 모델로 넘어가지 않는다. 요청은 성공하고 API 가 블록만 버린다. [verified: https://platform.claude.com/docs/en/models/fable-5-2/whats-new-fable-5-2 · https://platform.claude.com/docs/en/models/opus-5-6/whats-new-opus-5-6 2026-12-23] | 추론 상태가 이어지지 않음 · 블록 드롭 (`input_transformations` 로 보고, beta) |
| **per-message effort** (beta) | 대화 중간에 effort 를 바꿔도 프롬프트 캐시가 유지된다. 헤더 `mid-conversation-output-config-2026-07-01` [verified: https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/prompting-claude-fable-5-2 2026-12-23]. 지원 모델 · 플랫폼은 전용 페이지(build-with-claude/effort-per-message) | — |
| **turn-scoped system messages** (beta) | 헤더 `mid-conversation-system-clear-at-2026-08-21`, `clear_at: "next_user_message"` [verified: https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/prompting-claude-fable-5-2 2026-12-23] | — |
| **progress updates** (beta) | 도구 호출 사이 읽을 수 있는 진행 표시 — `display: "updates"` [verified: https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/prompting-claude-fable-5-2 2026-12-23] | — |
| Refusal | 안전 분류기가 HTTP 200 + `stop_reason: "refusal"` 반환 가능 [verified: https://platform.claude.com/docs/en/models/fable-5-2/whats-new-fable-5-2 2026-12-23]. 5.1은 오탐이 줄었다 — "Claude Fable 5.1's safety classifiers produce fewer false positives than Claude Fable 5's did at launch, and finding vulnerabilities in source code is permitted." | — |
| **Fallback** (API) | Opus 5.6 의 허용 대상은 Opus 5.5 · Opus 5 · Opus 4.8 이다 [verified: https://platform.claude.com/docs/en/models/opus-5-6/migration-guide 2026-12-23]. Fable 5.2 의 허용 목록은 공식 fallback-models 페이지에 있고 이번에 대조하지 않았다 [미검증: 그 페이지를 읽지 않음]. "fallback credit refunds the prompt-cache cost of switching models." Claude Code 의 자동 폴백은 범주별로 다르다(§3) | — |
| Turn 길이 | "Individual requests on hard tasks can run for many minutes at higher effort settings … and autonomous runs can extend for hours." — 타임아웃·진행 표시 설계 필요. Fable 5 페이지의 문장이다 [verified: https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/prompting-claude-fable-5 2026-12-23] | — |

> 모델과 무관하게 퇴역한 API 는 `llm-references.md` §5 목록을 본다.

## 3. Claude Code 통합

### 선택과 기본값

- **어떤 계정 유형에서도 default 모델이 아님** — `/model fable`로 명시 선택 (선택 시 user settings에 기본값으로 저장됨). `best` alias = "Uses the same model as `opus`" [verified: https://code.claude.com/docs/en/model-config 2026-12-23]
- **필요 버전**: Fable 5.2 는 Claude Code v2.1.321 이상, Opus 5.6 · Sonnet 5.6 은 v2.1.354 이상 [verified: https://code.claude.com/docs/en/model-config 2026-12-23]
- **ZDR 조직**: Fable 을 쓸 수 없으면 `/model` 선택기에 회색 행과 사유가 나온다 [verified: https://code.claude.com/docs/en/model-config 2026-12-23]. Opus 5.6 도 30일 보존이 필요하다(자격이 확인된 ZDR 조직은 예외). 요건을 못 채운 요청은 Claude API 에서 400 이다. `opus` 를 5.5 에 두려면 `ANTHROPIC_DEFAULT_OPUS_MODEL` 을 직접 지정한다 [verified: https://code.claude.com/docs/en/changelog · https://platform.claude.com/docs/en/models/opus-5-6/whats-new-opus-5-6 2026-12-23]
- alias 3종: `fable` 은 §1 표 / `opus`: "Uses Opus, the recommended starting point for most coding and other complex, multi-step work" / `sonnet`: "Uses Sonnet, which suits lighter, well-scoped tasks" [verified: https://code.claude.com/docs/en/model-config 2026-12-23]. 생산 워커 = opus · 단순 워커 = sonnet 이라는 fz 배선과 같은 방향이다
- ⚠️ **Fast mode(`/fast`)를 켜면 `opus` 워커의 판이 달라질 수 있다**: Opus 5.6 의 fast mode 는 Google Cloud 두 경로에만 있다 [verified: https://platform.claude.com/docs/en/models/opus-5-6/migration-guide 2026-12-23]. 터미널과 VS Code 는 fast mode 를 켠 새 세션을 5.6 이 빠르게 돌 수 없는 곳에서 Opus 5.5 에 둔다 [verified: https://code.claude.com/docs/en/changelog 2026-12-23]. 단가는 `llm-references.md` §1.2, 지원 플랫폼은 공식 fast mode 페이지

### Effort

| 레벨 | 용도 (공식) |
|------|------------|
| `high` | **API 기본값** — Fable 5.2: "The API default is `high`. Start there, because most of the gain in capability is already present at `high`." [verified: platform.claude.com/docs/en/models/fable-5-2/whats-new-fable-5-2]. Claude Code 의 모델 기본은 `medium` 이다(아래 우선순위 5). |
| `xhigh` | capability-sensitive 워크로드. ⚠️ 단 "At `xhigh` and especially `max` effort, Claude Fable 5.1 can think for longer before it starts writing its reply … The simplest approach is to run requests like these at `high`, the recommended starting point, and move to `xhigh` or `max` only where you've measured a quality gain"(한 요청이 긴 산출물을 청할 때의 권고) [verified: https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/prompting-claude-fable-5-1 2026-12-23] · "It raised scores slightly on Anthropic's internal coding evaluations and used many more tokens." [verified: https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/prompting-claude-fable-5-2 2026-12-23] |
| `max` | 가장 깊은 추론, 토큰 무제약 — overthinking·장문 출력 지연 주의 |
| `medium`/`low` | "The step from `medium` to `high` raised scores on most of the coding and knowledge-work evaluations that Anthropic tracks. That step also uses more tokens and more time, so move down to `medium` wherever your evals hold." 에이전트 작업을 `low` · `medium` 으로 돌릴 때는 'Finish the whole task' 문안을 넣는다 — "The model is more likely to stop early at lower effort levels." [verified: https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/prompting-claude-fable-5-2 2026-12-23] |

⛔ **이전 모델 effort 값 재사용 금지**: "rerun your effort sweep rather than carrying over a setting you tuned on Claude Fable 5.1 or Claude Opus 5.5." [verified: https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/prompting-claude-fable-5-2 2026-12-23]

**세션(Lead) 우선순위** — 위에서부터 처음 해당하는 값을 쓴다("taking the first that applies") [verified: https://code.claude.com/docs/en/model-config 2026-12-23]:

1. `CLAUDE_CODE_EFFORT_LEVEL` 환경변수
2. 세션에서 고른 값 — `/effort` · `/model` 선택기 · `applyFlagSettings()`
3. `--effort` 로 실행
4. 저장 설정 — 모델별 저장값(`modelSettings`) 또는 `effortLevel` 키(둘 사이 · settings 파일 사이 우선순위는 `modelSettings` 항목에 적혀 있다)
   - 저장값은 모델마다 따로다. Opus 5.5 · Sonnet 5.5 에 저장한 effort 는 5.6 으로 넘어오지 않아 `medium` 에서 시작한다 [verified: https://code.claude.com/docs/en/changelog 2026-12-23]
   - 사용자 설정 파일의 최상위 `effortLevel` 은 Opus 5.5 · Sonnet 5.5 · Haiku 5.5 · Fable 5.2 와 그 뒤 모델에서 무시된다 [verified: https://code.claude.com/docs/en/model-config 2026-12-23]
   - fz 워크플로는 콜마다 Lead 세션의 effort 를 싣는다. 그래서 모델을 바꿔 Lead 의 값이 `medium` 으로 돌아가면 워커도 따라 내려간다 — 모델을 옮긴 뒤 Lead 세션의 effort 부터 다시 정한다
5. 모델 기본 effort — `medium`: Fable 5.2 · Opus 5.5 이후 · Sonnet 5.5 이후 · Haiku 5.5 / `xhigh`: Opus 4.7 / `high`: 나머지

- 설정 경로: `/effort` 슬라이더 · `--effort` 플래그 · `CLAUDE_CODE_EFFORT_LEVEL` · settings `effortLevel` · **스킬/서브에이전트 frontmatter `effort` 필드** (해당 스킬/에이전트 실행 동안만 override). `max` 는 환경변수로 준 때를 빼고 그 세션에만 걸린다
- 대화 중간에 effort 를 바꾸면서 캐시를 지키려면 메시지별 effort 를 쓴다. 요청 최상위 값을 바꾸면 캐시가 깨질 수 있다 [verified: https://platform.claude.com/docs/en/build-with-claude/effort 2026-12-23] (§2 per-message effort).

### 현행 운용 (2026-09-06)

- **세션 effort = `xhigh`** (사용자 `/model` 실측). 스킬 frontmatter 에는 `effort` 를 적지 않는다 (§ effort frontmatter 배선).
- **워크플로 43콜 = `effort: EFFORT` 명시** — 값은 args.effort 로 받은 Lead 세션 effort(미지정 `'xhigh'` · 2026-10-19 사용자 결정 — `modules/mode-gate.md` § effort). 생략하면 Lead 와 모델이 다른 워커는 세션 값을 받지 않고 그 모델의 저장값이나 기본값으로 돈다(2026-09-25 실측 · 규칙은 아래 § 서브에이전트 · 워크플로) — 그래서 명시한다. 공식 기본값은 Claude Code 모델 기본 `medium`(Fable 5.2 · Opus 5.6 — 위 우선순위 5)이고 Fable 5.2 의 API 기본은 `high` 이며, 변경 여부는 **fresh sweep 후 결정**한다 (이전: 사용자 결정 2026-09-25 `xhigh` 유지·하향 sweep 종결 · 재개 시 판정 절차: `modules/peer-review-tiers.md` § effort 배정 — 같은 입력에 `xhigh`/`high` 각 1회, 검증된 critical·major 손실 0이 통과 기준).
- **`ultracode` 는 effort 단계가 아니다** — effort 를 그대로 두고 워크플로 자동 편성만 켜는 별도 스위치다 — 사용 가이드·배선 모두 대상 아님. 예외로 `--effort ultracode` 는 `xhigh` 도 함께 켠다. sweep 에서 다루는 법: `skill-testing.md` §8.1
- **`ultrathink` 는 그 턴의 effort 를 `xhigh` 로 올린다** — 터미널(v2.1.311+) · VS Code · 데스크톱 Code 탭의 로컬 세션(v2.1.316+)에 직접 쳤을 때다. 따옴표 · 경로 안이나 `/` 로 시작하는 입력에서는 듣지 않고, `CLAUDE_CODE_EFFORT_LEVEL` 이나 effort 상한이 더 낮으면 오르지 않는다. 세션 설정은 바뀌지 않는다. 대상은 Opus 5.5+ · Sonnet 5.5+ · Haiku 5.5 · Fable 5.1+, 끄기는 `CLAUDE_CODE_DISABLE_ULTRATHINK=1` 이다. "think hard" 류는 키워드가 아니다 [verified: https://code.claude.com/docs/en/model-config 2026-12-23]

> **T1 긴장 (공식 default vs fz 세션 운용)**: 공식 문서는 `high`를 출발점으로 두고(Opus 5.6 은 `medium`) `xhigh`/`max`는 "measured a quality gain" 이후로 미룬다. fz 세션·워크플로의 `xhigh` 상시 운용은 이 기본에서의 **의식적 이탈**로, 다중 파이프라인 오케스트레이션 난이도에 대한 사용자 결정이다 (공식 default를 몰라서가 아님). 재판정은 위 짝 비교로만 한다.

### 안전 분류기 자동 폴백 (Claude Code 고유)

- 분류기가 요청을 flag하면 → **해당 요청을 폴백 모델로 자동 재실행** + transcript에 notice → 세션이 폴백 모델로 계속됨. 복귀는 `/model fable` 재실행. 폴백 시 프롬프트 캐시 전환 비용을 fallback credit으로 환급한다. 폴백 뒤에도 effort 는 걸린 요청의 값을 유지한다. 대상은 모델과 범주마다 다르다(Anthropic API 기준).

| 내 모델 | 사이버 | 생물 | 암호 해독 | LLM 연구 |
|---|---|---|---|---|
| Fable 5.2 | Opus 4.8 | Opus 5 | Fable 5.1 | Opus 5 |
| Opus 5.6 | Opus 4.8 | Opus 5 | Opus 5.5 | Opus 5.5 |
| Sonnet 5.6 | Sonnet 5 | Sonnet 5.5 | Sonnet 5.5 | Sonnet 5 |

- 암호 해독(`cryptanalysis`) 폴백은 v2.1.345 이상에서 된다
- **첫 요청부터 발생 가능**: 워크스페이스 컨텍스트(CLAUDE.md, git status)만으로 트리거될 수 있음 → 진단: `claude --safe-mode`
- `/config` 의 **Switch models when a message is flagged** 에서 **Ask each time** 을 고르면(설정 키 `switchModelsOnFlag: false`) flag 시마다 전환/프롬프트 수정 선택지 표시
- ⛔ **Ask each time 이면 서브에이전트는 묻지 않고 실패한다** — Agent 도구로 띄운 서브에이전트는 `Agent terminated early due to an API error` 로 끝난다. 워커가 폴백으로 이어서 돌게 하려면 **Switch automatically** 여야 한다. Workflow `agent()` 도 같은지는 원문이 말하지 않는다 [미검증: 원문은 Agent 도구만 말한다]
- ℹ️ 5.1 페이지는 오탐이 줄었고 소스코드 취약점 탐색이 허용된다고 적는다(§2 Refusal). 5.2 페이지에는 대응 문장이 없다 → 폴백 빈도 재관측 대상

[verified: https://code.claude.com/docs/en/model-config 2026-12-23]

### 서브에이전트 · 워크플로

- Agent tool `model` 파라미터 enum: `sonnet` / `opus` / `haiku` / **`fable`** [verified: 환경 실측 2026-06-12 — Claude Code v2.1.170+ Agent tool 스키마]. "On an Agent tool call, the parameter takes a model alias, not a full model ID or `inherit`." [verified: https://code.claude.com/docs/en/sub-agents 2026-12-23]
- **서브에이전트 모델 결정 순서 (2026-11-01 — 공식 순서 전체)**: ① 호출별 `model`(Agent 도구 파라미터 · Workflow 스크립트가 stage 에 준 `model`) → ② 에이전트 정의 frontmatter `model:`(`inherit` = 메인 대화 모델 · 중첩이면 띄운 서브에이전트의 모델) → ③ `CLAUDE_CODE_SUBAGENT_MODEL`(설정했을 때) → ④ 메인 대화(세션) 모델 — 중첩이면 띄운 서브에이전트의 모델. frontmatter 를 생략하면 ③ → ④ 로 내려간다 [verified: https://code.claude.com/docs/en/sub-agents 2026-12-23]. Workflow 도 같은 순서다 — "Claude Code picks each workflow agent's model in the same order it uses for subagents. A model the script names for a stage counts as the per-invocation model in that order. When nothing else assigns one, the agent runs on your session's model." [verified: https://code.claude.com/docs/en/workflows 2026-12-23]
  - ⚠️ **같은 계열이면 alias 가 부모의 판을 따른다**: 메인이 `claude-opus-5-5` 로 고정돼 있으면 `model: 'opus'` 워커도 5.5 로 돈다. Fable Lead 에서는 alias 가 가리키는 판으로 돈다 [verified: https://code.claude.com/docs/en/sub-agents 2026-12-23]
  - 실제로 도는 모델은 `/tasks` 의 서브에이전트 행에서 본다(v2.1.242 이상). effort 는 그 서브에이전트에 따로 정한 값이 있을 때만 함께 나온다 [verified: https://code.claude.com/docs/en/sub-agents 2026-12-23]
  - 예외: `CLAUDE_CODE_SUBAGENT_MODEL_FORCE=1`(2.1.257+)은 ①·② 를 무시하고 전부에 적용 — "apply `CLAUDE_CODE_SUBAGENT_MODEL` (or the main model) to every subagent, ignoring per-spawn and agent-definition model overrides" [verified: github.com/anthropics/claude-code/blob/main/CHANGELOG.md 2.1.257]. fork 와 `model: inherit` 인 스킬 서브에이전트는 그래도 부모 모델로 돈다 [verified: https://code.claude.com/docs/en/sub-agents 2026-12-23]. `CLAUDE_CODE_WORKFLOW_SUBAGENT_MODEL`(2.1.296 도입)은 현행 환경변수 문서에 없다 — 기대지 않는다 [verified: https://code.claude.com/docs/en/env-vars 2026-12-23]
  - **effort 는 순서가 따로다** — 정본 `modules/mode-gate.md` § effort · 설명 `skill-testing.md` §8.1. 알아 둘 것은 둘이다. 직접 띄운 서브에이전트에서는 `CLAUDE_CODE_EFFORT_LEVEL` 이 호출별 effort 보다 위다(Workflow `opts.effort` 와 겹칠 때는 재지 않았다). effort 를 주지 않은 워커는 메인과 같은 모델일 때만 세션 값을 따른다
  - **fz 현행 결과** (env 변수 미설정 전제): 정적 43콜 전부 `model` 을 명시한다(`scripts/lint-model-explicit.sh` PASS 43 · fable=3 [fz 실측 2026-11-02]) → 모두 ① 에서 결정(opus 34 · sonnet 6 · fable 3). `agentType` 만 주고 `model` 을 빼면 ② 가 이긴다 — fz `agents/*.md` 15개는 전부 `model: sonnet` 이므로 실제 위험은 **sonnet 강등**이다(`workflows/search-cross-verify.js` · `workflows/plan-collaborative.js` 주석과 같은 결론). `agentType` 도 없으면 ④ 세션 모델(Fable 세션이면 Fable)
- Workflow `agent()` `opts.model`: 생략 시 **메인 루프 모델 상속** — 세션이 Fable이면 model 미지정 워크플로 에이전트도 Fable로 실행됨. `agentType` 없는 호출에만 맞다 — 위 결정 순서 참조. model 명시 의무는 그대로다(단가 비율은 §1 가격 비교)
- `CLAUDE_CODE_SUBAGENT_MODEL`: 기본값이다 — 호출별 `model` 파라미터·frontmatter 보다 **아래**다. "Changed `CLAUDE_CODE_SUBAGENT_MODEL` to set the default subagent model rather than override everything: an agent definition's `model:` and an explicit per-spawn model now take precedence over it" [verified: github.com/anthropics/claude-code/blob/main/CHANGELOG.md 2.1.251]. 이것만 두면 내장 Explore · Plan 의 모델은 바뀌지 않는다 [verified: https://code.claude.com/docs/en/sub-agents 2026-12-23]
- `ANTHROPIC_DEFAULT_FABLE_MODEL`: `fable` alias 해석 대상 지정 (서드파티 프로바이더 폴백 식별에도 사용)
- `DISABLE_PROMPT_CACHING_FABLE=1`: Fable 모델만 프롬프트 캐싱 비활성 — ⚠️ Fable 5.2 의 캐시 읽기는 입력 단가의 0.025배이므로 이 플래그의 비용 효과가 역전된다(끄면 비싸진다)

## 4. 최고 효율 사용 원칙 (공식 권고 요약)

> 원칙마다 근거 페이지를 적었다. Fable 5 · 5.1 · Opus 5 페이지의 문장은 그 모델을 두고 한 말이다.

### 무엇을 맡길까

1. **결과를 기술하고 경로는 위임**: 목표를 `/goal` 로 걸어 둔다 — "To keep Fable working toward an outcome, set a goal." [verified: https://code.claude.com/docs/en/model-config 2026-12-23]
2. **모호한 문제**: root-cause 조사, 장애 디버깅, 아키텍처 결정 — "performs well when given complex, multithreaded requests and asked to determine next steps" (Fable 5 페이지) [verified: https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/prompting-claude-fable-5 2026-12-23]
3. **단일 세션보다 큰 작업**: "suited to tasks larger than a single sitting" [verified: https://code.claude.com/docs/en/model-config 2026-12-23]
4. **계획과 조율**: "Early testers had good results with Claude Fable 5.2 as the planner and orchestrator for other models." [verified: https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/prompting-claude-fable-5-2 2026-12-23] — Lead = Fable · 워커 = Opus 배선의 근거다
5. **long-horizon 자율 실행**: "Claude Fable 5.1 can run very long tasks without much guidance on methodology, especially when the goal is clear." [verified: https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/prompting-claude-fable-5-1 2026-12-23]. 이어서 하라고 할 때는 무엇을 원하는지 적는다 — "say exactly what you want rather than sending a simple "continue."" [verified: https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/prompting-claude-fable-5-2 2026-12-23]
6. ⛔ **공격적 사이버보안·생물학은 비대상 도메인** — "Claude Fable 5 is not intended for offensive cybersecurity or biology and life sciences work; requests in those domains can return `stop_reason: "refusal"`." [verified: platform.claude.com/docs/en/build-with-claude/prompt-engineering/prompting-claude-fable-5]. 단 오탐은 줄었다: "Claude Fable 5.1's safety classifiers produce fewer false positives than Claude Fable 5's did at launch, and finding vulnerabilities in source code is permitted." [verified: https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/prompting-claude-fable-5-1 2026-12-23]

### Fable 5.2 행동 — Lead 로 쓸 때 볼 것

| 행동 | 공식 진술 | fz 함의 |
|------|----------|--------|
| 스스로 서브에이전트 검토 | "At higher effort levels such as `xhigh` and `max`, Anthropic saw Claude Fable 5.2 use subagents in an agentic coding product to review its own work" [verified: https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/prompting-claude-fable-5-2 2026-12-23] | Lead 는 `xhigh` 라 바로 해당한다. 추가 스폰도 §5 동시 상한에 넣어 센다 |
| 진행 보고 감소 | "Sometimes Claude Fable 5.2 writes little user-facing text during long runs of tool calls." [verified: https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/prompting-claude-fable-5-2 2026-12-23] | ⛔ "hold all findings for the final response" 류 억제 문장은 지운다(Fable 5.1 페이지 권고) [verified: https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/prompting-claude-fable-5-1 2026-12-23] |
| 코드 소유 문장 | 코드가 모델의 것이라고 적으면 중복을 합치지만 요청하지 않은 변경이 는다. 범위 제한 규칙을 함께 두어도 절반 넘게 합쳤다 [verified: https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/prompting-claude-fable-5-2 2026-12-23] | ⛔ fz 프롬프트에 넣지 않는다 — Scope Minimality 와 부딪친다 |
| Lead 비차단 위임 | "letting the lead continue while subagents run lowers average time to completion at similar quality, token usage, and cost" (Fable 5.1 페이지) [verified: https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/prompting-claude-fable-5-1 2026-12-23] | §5 T2 긴장(one-shot Workflow 전환)의 재검토 입력 |

⛔ **코딩 루프 배칭 문구는 fz 에 추가하지 않는다** — Claude Code 가 이미 주입한다(아래 채택 현황 표).

### 프롬프트 패턴 (공식 스니펫 17종)

> 출처: Prompting Claude Fable 5 13종 [verified: https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/prompting-claude-fable-5 2026-12-23] + Fable 5.1 4종(표의 `(5.1)` 행) [verified: https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/prompting-claude-fable-5-1 2026-12-23] — Fable 5.2 페이지와는 대조하지 않았다. Fable 5.2 페이지에 같은 주제가 있으면 그쪽을 먼저 본다(위 행동 표 · §5 이행 점검).

| 패턴 | 트리거 상황 | 핵심 문구 (요지) |
|------|-----------|----------------|
| Anti-overplanning | 모호한 작업에서 과잉 계획 | "When you have enough information to act, act." |
| No-tidying | 높은 effort에서 무요청 리팩토링 | "Don't add features, refactor, or introduce abstractions beyond what the task requires." |
| Grounded progress | 장기 자율 런의 상태 보고 | "Before reporting progress, audit each claim against a tool result from this session." (조작된 상태 보고 거의 제거 — Anthropic 실측) |
| Boundaries | 무요청 인접 행동 | "When the user is describing a problem... the deliverable is your assessment. Report your findings and stop." |
| Async subagents | 병렬 위임 | "Delegate independent subtasks to subagents and keep working while they run." |
| Memory | 세션 간 학습 | "Store one lesson per file with a one-line summary at the top." |
| Readability | 장기 에이전틱 세션의 최종 요약 | "drop the working shorthand. Write complete sentences... If you have to choose between short and clear, choose clear." |
| Brevity | 최종 응답의 장황함 | "Lead with the outcome" — 결론을 먼저, 근거는 뒤에 |
| Checkpoint | 자율 런 중 확인 요청 빈도 | "Pause for the user only when the work genuinely requires them: a destructive or irreversible action, a real scope change, or input that only they can provide." |
| Memory bootstrap | 과거 세션을 훑어 메모리 저장소를 처음 채울 때 | "Reflect on the previous sessions we've had together. Use subagents to identify core themes and lessons, and store them in [X]." |
| Autonomous reminder | 장기 자율 실행 프레이밍 | "You are operating autonomously" — 완료까지 계속 진행 |
| Context reassurance | 컨텍스트 소진 불안으로 조기 압축/종료 | "You have ample context remaining" — 조기 요약·보존 불요 |
| Intent context | 요청에 이유(why)가 빠짐 | "Give the reason, not only the request" — why를 주면 how를 위임 가능 |
| **Batching nudge** (5.1) | 코딩 루프에서 독립 도구 호출이 turn당 1개로 쪼개짐 | "First privately list what you need next; then request every item that doesn't depend on another's result in this one response." |
| **Finish the whole task** (5.1) | 복잡한 비동기 워크로드에서 조기 turn 종료 | "On complex asynchronous workloads, though, nudge it not to end its turn before the work is done." |
| **Compaction preserve** (5.1) | 비용 절감 목적의 조기 압축 | "Compacting early to save cost can be the wrong trade-off between cost and intelligence, so experiment with later compaction points." |
| **Keep changes to the task** (5.1) | 요청 범위 밖 수정·테스트 파일 과다 커밋 | "When asked to implement an open-ended feature, Claude Fable 5.1 delivers what's asked for and sometimes more: it might fix nearby code, extend behavior the task didn't mention, or commit more test files than the change warrants. It responds well to explicit instructions about what to leave out." |

### Scaffolding 변경 권고 (이전 모델 대비)

- **De-prescribe**: "Skills developed for prior models are often too prescriptive for Claude Fable 5 and can degrade output quality. Review and consider removing older instructions if default performance is better." — Fable 5 페이지 문구이고 5.1 이 철회하지 않았다 [verified: https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/prompting-claude-fable-5 2026-12-23]
- **검증 리마인더 축소**: 명시적 검증 지시를 빼라는 권고는 Opus 5 페이지에 있다(위 Opus 표 자기검증 행). Fable 5.2 페이지에는 없다 [verified: https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/prompting-claude-fable-5-2 2026-12-23]
- **자기검증은 fresh-context 검증자로**: "Separate, fresh-context verifier subagents tend to outperform self-critique" (Fable 5 페이지) [verified: https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/prompting-claude-fable-5 2026-12-23] — 제거 대상은 *자기재확인 지시*, 존치 대상은 *이종·fresh-context 검증자*
- ⛔ **reasoning 재현 지시 금지**: 내부 추론을 응답 텍스트로 echo/transcribe하라는 지시는 `reasoning_extraction` refusal 을 부른다. 폴백 모델을 적어 두어도 이 거절은 남는다 [verified: https://platform.claude.com/docs/en/models/opus-5-6/migration-guide 2026-12-23]. 기존 스킬의 "사고 과정을 보여라" 류 지시 감사 필요 (fz 전수 grep 실측 0건 — §점검 항목). 현행 두 모델 모두 같다 — "If your prompts, skills, or tool descriptions ask the model to write out its reasoning in the response, remove those instructions." [verified: https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/prompting-claude-fable-5-2 2026-12-23] · "A prompt that asks the model to write its reasoning in the response can be refused." [verified: https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/prompting-claude-opus-5-6 2026-12-23]
- **send_to_user 도구**: "When running long, asynchronous agents, give the agent a way to surface a message the user must see exactly as written, without ending its turn" — 도구 정의만으로 부족: "Defining the tool is not sufficient on its own; without an instruction in the system prompt, Claude Fable 5 rarely calls it." [verified: platform.claude.com/docs/en/build-with-claude/prompt-engineering/prompting-claude-fable-5 "Create a send-to-user tool" — 5.1이 철회하지 않은 진술]

## 5. fz 생태계 적용 전략

> ⛔ 이 섹션은 **권고**다. `workflows/*.js` `opts.model` 변경 등 동작 변경은 비용·지연 영향이 있으므로 별도 합의 후 적용한다.
> ⛔ **본 §5가 opus 동시 상한의 정본이다** (`modules/governance.md` § Truth-of-Source 지정). 모델 배정 정본은 `workflows/*.js` `opts.model` — 스킬 YAML 에 `model-strategy` 를 적지 않는다(런타임 효과 0).

### 모델 전략 옵션 (4-axes)

| 옵션 | 품질 | 비용·시간 | 변경 범위 | 판정 |
|------|------|----------|----------|------|
| A. 재배선 이전 baseline (Lead=세션 모델, 워커 전반 sonnet) | 기준 | 기준 | 0 | 현행 아님 (재배선 확정으로 대체) |
| **B. Lead만 Fable** (사용자가 `/model fable` — 설정 변경 불요) | Lead 추론·오케스트레이션 ↑ | Lead 호출만 Fable 단가(비율은 §1 가격 비교) | 0 (이미 가능) | **가동 중** |
| C. Primary 선택 승격 (capability-sensitive 단일 호출만 `model: 'fable'`) | 병목 단계 ↑ | 해당 호출만 Fable 단가 | 워크플로/스킬 일부 | **정적 3 · 기본 경로 실행 0** (판단 3지점 fable 고정: merge + direction ×2, lint `EXPECTED_FABLE=3`). 기본 fz-plan 은 `plan-lean2.js`(fable 0)이고 direction ×2 는 롤백 경로 `plan-collaborative.js` 에만, merge 는 `fz-search --deep` opt-in 에만 있다 [fz 실측 2026-11-01 — `skills/fz-plan/SKILL.md` § 팀 에이전트 모드 · `modules/mode-gate.md` § 참조 스킬]. 추가 fable 승격(②③)은 측정 후 deferred |
| D. 전면 Fable | 최대 | 전 호출이 Fable 단가 — 입력·출력·캐시쓰기 2배 | 전체 | ⛔ 비권장 — 공식 출발점이 "start with Claude Opus 5.6 for most workloads"이고(§1 포지션 행), 단가 2배를 넘는 이득을 잰 적이 없다 |

- **B가 공식 포지셔닝과 정합**: Fable의 강점(long-horizon 자율성, 모호성 처리, 위임 관리)은 Lead 역할 그 자체 — Fable 5.2: "For demanding reasoning and long-horizon agentic work" [verified: platform.claude.com/docs/en/models/fable-5-2/whats-new-fable-5-2]. 워커 중 단순(retrieval·breadth) lens 작업은 `sonnet` alias로 충분하고, 실질 분석·생산은 `opus` 가 담당
- **C (판단 3지점 확정 · ②③ deferred)**: ① 워크플로 merge/synthesis 단계 — **적용됨** (search-cross-verify stage3-merge; plan-collaborative 통합/integrate 단계는 생산 스테이지라 opus 유지 — AC-1) ② fz-review Primary — **Deferred** (AC-5) ③ fz-discover landscape 합성 — **Deferred** (AC-5). 도입 방법(②③): Workflow `agent()` `opts.model: 'fable'` 또는 Agent tool `model: "fable"` [verified: 환경 실측]
- ⛔ **동시 실행 상한 (불변)**: opus 동시 ≤3 · fable 에이전트 **동시 1개**(Lead 세션 제외) · 총 ≤4. 이 상한은 **세션 전역**이다 — Workflow · 백그라운드 Agent 를 띄우기 전에 지금 돌고 있는 것의 동시 수를 더하고, 합이 넘으면 앞 것이 끝난 뒤 띄운다(F-720). 상한 값은 fz 운용 선택이다. 지금 확인된 근거는 단가 비율(Fable 5.2 = Opus 5.6 의 2배)뿐이고 현행 모델의 지연은 재지 않았다. 판정: `scripts/agent_concurrency.py` — 백그라운드 Agent 를 띄울 때도 같다
- ⚠️ **Workflow model 생략 함정**: `opts.model` 을 생략하고 `agentType` 을 준 호출은 에이전트 정의 `model:` 이 이겨 fz 에서는 sonnet 으로 강등되고, `agentType` 도 없을 때만 세션 모델을 따른다 — §3 서브에이전트 · 워크플로의 결정 순서. fz workflows는 현재 전 호출에 model + `effort: EFFORT`(Lead 세션 effort · 미지정 `'xhigh'`) 명시(opus/sonnet + 판단 3지점 fable)되어 있어 안전 (workflows/*.js 8파일 전수 명시). `scripts/lint-model-explicit.sh`가 기계 검증 (전 호출 model + effort 명시 + fable=3 고정)

### 재배선 확정 배선 (정적 43콜) — 현행

판단 3지점 fable 배선에 이어 비-Lead 워커의 opus/sonnet 분할이 확정됐다. 정적 콜사이트 43개(opus 34 · sonnet 6 · fable 3) 기준이 현행이다 (`scripts/lint-model-explicit.sh` PASS 43 · 기준선 `tests/fixtures/model-effort-baseline.json` 46 label 은 퇴역 워크플로 fixture `tests/fixtures/workflows/plan-lean.js` 3콜을 포함 [fz 실측 2026-11-02]):

- **판단 = fable 3** (불변, `fable` alias) — search-cross-verify merge + plan-collaborative direction ×2. lint `EXPECTED_FABLE=3` 고정. 정적 3 · 기본 경로 실행 0 (위 4-axes C)
- **실질 분석·생산 워커 = opus 34** (`opus` alias) — plan/peer-review/review-live/code-pair의 impact·edge·arch·quality·correctness·cross-critique(CC)·counter·recheck·review 등 capability-sensitive 스테이지 (4-axes A의 "워커 전반 sonnet" baseline을 대체)
- **fz-plan 기본 워크플로 = `plan-lean2.js`**(2단계 4콜). 롤백은 `skills/fz-plan/SKILL.md` 절차 2.5·3 의 스크립트명을 `plan-collaborative.js` 로 되돌리는 것이다. 전환 근거는 N=1 이다 — 실사용 3회 후 재평가한다(`experiment-log.md` §5.9)
- **단순(retrieval·breadth) = sonnet 6** (`sonnet` alias) — search stage1·2 + discover lens fan-out·cost-lens. Sonnet 5.6 의 두 특성이 이 여섯에 바로 닿는다:
  - "sometimes leaves out important details when it reports on its work" [verified: https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/prompting-claude-sonnet-5-6 2026-12-23] → 반환 스키마에 필수 칸을 둔다
  - "On long research tasks, mostly at `max` effort, it can keep searching until the request ends with a context overflow error" [verified: https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/prompting-claude-sonnet-5-6 2026-12-23] → 탐색 워커를 `max` 로 돌리지 않는다
- 전 43콜 `effort: EFFORT` 명시(값 = Lead 세션 effort · 미지정 `'xhigh'` — 2026-10-19) — 이유는 §3 현행 운용. ⛔ 값 변동은 `scripts/lint-model-explicit.sh --baseline tests/fixtures/model-effort-baseline.json` 이 **label 별로** 대조한다(줄 수 세기는 콜별 변경을 못 잡는다). sweep 결과는 `experiment-log.md` §5.8 ⑥ · 구조 ablation 은 §5.9. 변경 여부는 fresh sweep 후 결정한다(사용자 결정 2026-09-25: `xhigh` 유지·sweep 종결) (짝 비교 절차: `modules/peer-review-tiers.md` § effort 배정 — 같은 입력에 `xhigh`/`high` 각 1회, 검증된 critical·major 손실 0). ⛔ 이 문서는 하향을 권고하지 않는다 — 워커 effort 는 Lead 세션 effort 를 따른다(2026-10-19 사용자 결정 — `modules/mode-gate.md` § effort)
- opus 동시 실행 ≤3 (Lead=fable 제외, 총 ≤4)
- **runtime fan-out**: discover lens 등 정적 1콜이 런타임 N인스턴스로 전개 — 동시성·비용은 런타임 기준 별도 계산

> **T2 긴장 (long-lived subagents vs one-shot Workflow)**: 공식 §4 "Async subagents" 권고는 long-lived subagent가 read를 캐시해 토큰을 절감한다고 본다. fz의 one-shot Workflow `agent()` 전환은 그 캐시 절감을 **결정성**(재현 가능한 model·effort·스폰 순서)과 TEAM 스톨 회피(실측)와 맞바꾼 의식적 이탈이다. 상실한 캐시 절감분은 `experiment-log.md` 관측 컬럼(정적 콜 비용·캐시 히트)에서 상쇄 가설로 추적한다. ℹ️ 5.1은 여기에 **시간 축 근거**를 추가했다 — "letting the lead continue while subagents run lowers average time to completion at similar quality, token usage, and cost" — Lead 비차단 위임은 재검토 입력이다.

### 운용 패턴 (Lead=`fable` alias 세션 — 2026-09-06)

> B안 가동 상태에서 fable 강점을 실제로 끌어내는 3패턴. 새 주장 없이 §4 공식 권고를 fz 운용에 대응시킨 것.

- **ⓐ 에스컬레이션 종점**: Gate 반복 실패·디버깅 막다른 길(워커 2사이클 루프)에서만 fable 단발 root-cause 에이전트를 스폰 — 동시 1 상한(위 4-axes C) 내 단발로만, 상시 승격 아님. 공식 "when your evals on Claude Opus 5.6 at higher effort still fall short"에 정합 [verified: https://platform.claude.com/docs/en/models/overview 2026-12-23].
- **ⓑ long-horizon 세션**: 평소 쪼개던 다중 파이프라인을 한 세션에서 처리 — §4 원칙 3 + 1M 컨텍스트 + 티켓 폴더 아티팩트 누적의 시너지. 단, 단일 요청이 수 분 소요(§2 Turn 길이)이므로 진행 표시·타임아웃 설계 병행. ℹ️ Fable 5.2 는 긴 도구 호출 중 말이 적다(§4 행동 표) — 진행 표시 설계는 도구·훅 층으로 옮기는 편이 안전하다.
- **ⓒ outcome-delegation**: 승인 후 실행 경로는 Lead 재량에 위임 — §4 원칙 1. 승인 게이트 이후 step 단위 지시 대신 성공 기준만 전달.

### effort frontmatter 배선 — 쓰지 않는다

스킬/서브에이전트 frontmatter `effort` 필드로 실행 중 override 할 수 있다 [verified: https://code.claude.com/docs/en/model-config 2026-12-23]. fz 스킬 frontmatter 에는 `effort` 를 적지 않는다(2026-06-14 결정) — 실행 effort 는 세션 effort 가 정한다. 경량 스킬만 낮추는 것도 **측정 없이 선제 강등하지 않는다**(31차 Plan-before-Probe / 35차 Calibrate-from-Real).

### De-prescription 긴장 — fz Gate 체계와의 관계

공식 권고("too prescriptive → degrade output quality")와 fz의 **트리밍 비저하 원칙**(Gate 체크리스트·Few-shot·절차적 Step 삭제 금지)은 표면 충돌하나:

1. `skill-authoring.md`의 **DELETE/MERGE-default 규칙이 이미 같은 방향** — 추가 충동마다 "무엇을 지울 수 있나" 선검토
2. Gate 체크리스트는 *행동 가드레일*(사고 방지)이고, 공식 권고의 대상은 *절차 밀도*(step-by-step 지시) — 재평가 대상은 후자
3. 적용 절차: 개별 스킬에서 절차 지시 제거 A/B → 품질 비저하 확인 후 반영 (Phase 5 실험 프레임 `experiment-log.md` 활용). **일괄 트리밍 금지**

ℹ️ 5.1은 이 긴장을 바꾸지 않는다 — "Your existing Claude Fable 5 prompts should perform well on Claude Fable 5.1 without changes". 다만 §4 행동 표 중 "진행 보고 감소"는 **삭제 방향의 신규 대상**을 하나 지정한다("hold all findings for the final response" 류 억제 문장).

### 프롬프팅 스니펫 채택 현황 (실측 이력 — Fable 5 13종 2026-06-12 · Fable 5.1 4종 2026-09-06)

> ⛔ 일괄 주입 금지 (DELETE/MERGE-default) — 기존 규약 중복을 실측한 후 빈 곳만 채택. 비채택 근거를 남겨 재논의 시 추적 가능하게.

| 공식 스니펫 | 판정 | 근거 |
|------------|------|------|
| Grounded progress | **채택** | 기존 진행 보고 grounding 0건 [verified: rg 무매치 2026-06-12] → fz SKILL VD Brief 4번 + team-core 트리거 주입 + workflows 5파일 OVERRIDE 배선. 16/18차(태그≠검증)·Workflow [verified] 오측의 직접 방어 |
| Anti-overplanning | **보강** | lead-action-default 33차 row가 동등 기능 기존재 — Fable 공식 출처 1구만 추가 |
| Boundaries | 비채택 | lead-action-default 40차 row + MAST FM-2.2(AskUserQuestion 의무) 기존재 |
| No-tidying | 비채택 | fz-code "관찰 보고 의무"(범위 외 발견 → 기록만, 실행 금지) + Scope Minimality 기존재 |
| Memory | 비채택 | memory-curator + L1 topic file 체계 기존재 |
| Readability | 비채택 | Claude Code 하네스 시스템 프롬프트 내장 영역 — 플러그인 중복 주입 회피 |
| Async subagents | 비채택(이관) | 구조 트랙(오케스트레이션 레이어 background 위임) — 별도 사이클. 5.1 "lead 비차단" 진술로 재검토 입력 추가(T2) |
| Brevity | 비채택 | Claude Code 하네스 output style 내장 영역 — 플러그인 중복 주입 회피 (Readability와 동일 근거) |
| Checkpoint | **채택** | lead-action-default genuine-need Gate가 동등 판단 기준 — "genuinely requires"를 승인 게이트 판정선으로 성문화. 단 Phase 4 최상위 승인 등 non-overridable 게이트는 제외 |
| Memory bootstrap | 비채택 | memory-curator + L1 topic file 회상 체계 기존재 |
| Autonomous reminder | **채택** | execution-modes LOOP 모드 한정 배선 — 자율 반복 실행 프레이밍(상시 주입 아님) |
| Context reassurance | **채택** | fz SKILL `/compact` 안내 문구를 "충분한 컨텍스트 잔량" 프레이밍으로 재구성 반영 — 조기 압축·종료 방어 |
| Intent context | **채택** | skill-authoring §12 규약 성문화(agent 스폰 시 intentContext 3요소) + plan CTX 목적 축 |
| **Batching nudge** (5.1) | ⛔ **비채택 — fz 추가 금지** | Claude Code가 이 문장을 **turn-scoped 시스템 메시지로 이미 주입**한다 [fz 실측 2026-09-06]. fz가 다시 넣으면 중복 주입 |
| **Finish the whole task** (5.1) | 비채택(기존재) | `modules/execution-modes.md` § autonomous-reminder(LOOP 한정)가 동등 — "마지막 문단이 계획·의도·다음 단계 선언이면 해당 tool call을 실제로 실행하고, 종료는 작업 완료 또는 사용자만 줄 수 있는 입력 대기 시에만" [verified: 코드 실측 2026-09-06] |
| **Compaction preserve** (5.1) | **미판정 (보강 후보)** | 접점은 Context reassurance 채택 행과 `skills/fz/SKILL.md` § 5.1 SOLO Execution "4스텝+ 시 /compact 안내". 그 트리거는 **스텝 수 기반**이지 비용 기반이 아니므로 5.1의 "later compaction points"와 직접 충돌하지는 않는다. 4스텝+ 임계가 여전히 적정인지는 **미측정** → P1 sweep 항목 |
| **Keep changes to the task** (5.1) | 비채택(기존재) | No-tidying 행과 동일 근거 — `skills/fz-code/SKILL.md` 마찰 신호 표의 '관찰 보고 의무' 행("실행 금지, 범위 외 정리 금지") + `modules/code-transform-validation.md` Scope Minimality [verified: 코드 실측 2026-09-06] |

### Fable 5.2 이행 점검

> Lead 의 `fable` alias 가 Fable 5.2 를 가리키게 되면서(Claude Code v2.1.321+) 다시 볼 일곱 자리다. 공식 이행 지침(Review prompts and harnesses designed for earlier models)이 꼽은 항목에 조기 턴 종료를 더했다. 아래 인용은 모두 그 페이지다 [verified: https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/prompting-claude-fable-5-2 2026-12-23].
> ⛔ 이 절은 **점검 목록**이다 — Gate 체크리스트 · Few-shot · 절차 Step 을 줄이라는 권고가 아니다(위 De-prescription 긴장의 **일괄 트리밍 금지**). 고칠지는 자리마다 근거를 보고 정하고, 묶어서 줄이는 일은 측정 뒤에만 한다. grep 은 후보를 모으는 시작점이며 0건이 통과를 뜻하지 않는다.

1. **위임 지시 줄** — "Lines that tell the model to delegate can sit in system prompts, skills, and agent files." → 볼 곳: `skills/` · `agents/` · `modules/` 의 위임 지시 줄(`grep -rnE "위임|delegate|subagent" skills agents modules`). 워크플로 배선(`workflows/*.js` 의 model · effort)은 이 점검으로 바꾸지 않는다.
2. **절대 규칙의 범위와 이유** — "Before you migrate, delete cautions whose reason no longer holds, and rewrite absolute rules with their scope and reason." · "The model treats an instruction that contains "never" as absolute." 승인이 필요 없는 일은 단계 이름으로 적어 준다 — "list the routine steps that it can take on its own" → 볼 곳: `⛔` · `금지` · `never` 줄 가운데 같은 줄에 적용 범위나 이유가 없는 것(`grep -rnE "⛔|금지|never" skills modules agents` 결과를 줄 단위로 읽는다).
3. **생각 줄이기 지시** — "Claude Fable 5.1 usually followed a line such as “answer directly without deliberating.” On Claude Fable 5.2, this addition doesn’t stop the model from thinking at `medium` and above. Remove such lines and lower the effort level" → 볼 곳: "생각하지 말고" · "바로 답하라" · "answer directly" · "without deliberating" 류 지시(`grep -rniE "생각하지 말|바로 답|answer directly|without deliberat" skills modules agents`). 인용이 말하는 effort 낮추기는 fz 에서는 운용 선택이라(§3 현행 운용) 이 점검으로 바꾸지 않는다.
4. **`low`/`medium` 의 조기 턴 종료 — Finish the whole task** — "On long, multistep tasks, Claude Fable 5.2 sometimes ends a turn before the work is done. It might end the turn by listing what’s left to be done, offering to continue, or stopping at an ordinary obstacle such as a timeout. This happens more often at `low` and `medium` effort." → 볼 곳: 위 채택 현황 표의 Finish the whole task 행(비채택(기존재) — LOOP 한정 `modules/execution-modes.md` § autonomous-reminder). `medium` 재생 시험에서 이 페이지의 "일을 끝까지 마쳐라" 문안을 넣자, 이어 갈 수 있는데 끝낸 세션이 약 절반으로 줄었고 출력 토큰은 약 30% 늘었다 [verified: https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/prompting-claude-fable-5-2 2026-12-23]. 판정은 바꾸지 않았다 — Lead 세션이나 fable 배선이 `low`/`medium` 으로 돌게 되면 이 행을 다시 본다.
5. **글쓰기 스타일 규칙** — "Claude Fable 5.2 follows them closely, so a hard limit such as “one instruction per sentence, in 20 words or fewer” can make its prose choppy." → 볼 곳: 보고 · 문서 출력의 문장 길이 · 형식 하드 리밋(`grep -rnE "단어 이하|자 이하|문장당|words or fewer" skills modules agents`).
6. **남은 토큰을 보여 주는 줄** — "The size of that budget changes how much Claude Fable 5.2 spends. In Anthropic's testing on coding tasks at `high` and `xhigh` effort, removing a large budget lowered cost, with equivalent performance." → 볼 곳: 워커 · Lead 입력에 토큰 예산이나 잔량을 적는 줄(`grep -rnE "budget\.|remaining|토큰 (예산|잔량)" workflows skills modules`). 코드가 재서 멈추는 가드는 대상이 아니다 — 모델에게 보이는 글만 본다.
7. **'앞 답은 끝난 것으로 봐라' 류 줄** — "The model also became far less likely to point out mistakes in its earlier answers." → 볼 곳: 앞 판정을 다시 보지 말라는 지시(`grep -rnE "재론|다시 (보지|묻지)|이미 (끝난|확정)" skills modules agents`).

해당 없음: 앞 turn 을 고치는 하네스 코드 — Claude Code 가 요청을 만든다(§2).

자동 감사 도구 `/doctor prompt-audit` 는 아래 점검 항목에 있다 — 위 손 grep 을 대신하지 않는다.

### 점검 항목 (후속 작업 후보)

- [x] fz 스킬/모듈 중 "사고 과정·추론을 출력하라" 류 지시 전수 grep → `reasoning_extraction` refusal 위험 평가 — **실측 0건** (2026-06-12, skills/·modules/·agents/·workflows/ 전수. `reasoning`/`사고` 매치는 전부 추론 품질·모듈명 등 정상 용법). **2026-11-01 재실행 0건** — 같은 4개 디렉터리에 지시형 패턴(`사고 과정`·`추론 과정`·`show your reasoning`·`think step by step`·`chain of thought` 등) grep, 양성 대조 1문장 적중 확인. 일반어 `reasoning`/`사고` 60건은 모듈명·추론 품질·GPT 출력 필드 등 정상 용법 [fz 실측 2026-11-01]. 위험 범위는 프롬프트만이 아니라 스킬·도구 설명까지다 — "Prompts, skills, and tool descriptions that ask the model to write its thinking or reasoning might be declined with the `reasoning_extraction` category." [verified: platform.claude.com/docs/en/build-with-claude/prompt-engineering/prompting-claude-fable-5-1] (§4 Scaffolding 변경 권고의 reasoning 재현 지시 금지 항목과 같은 규칙)
- [ ] **`/doctor prompt-audit`** (Claude Code 2.1.283+) — "Added `/doctor prompt-audit` (also `/checkup prompt-audit`) to audit your CLAUDE.md files, skills, agents and commands for prompting patterns written for older models" [verified: code.claude.com/docs/en/changelog 2.1.283]. 기본 범위는 CLAUDE.md · AGENTS.md 와 `.claude/` · `~/.claude/` 아래라 플러그인 폴더는 들어 있지 않다. fz 는 경로를 넘겨 돌린다(예: `/doctor prompt-audit skills/fz`). 번들 `/claude-api` 스킬을 꺼 두면 쓸 수 없다 [verified: https://code.claude.com/docs/en/memory 2026-12-23]. 슬래시 명령이다 — 스킬 안에서 Lead 가 부를 수 있는지는 확인하지 않았다(필요하면 사용자에게 실행을 부탁한다). 결과는 위 이행 점검 절의 후보로만 쓰고, 바로 위 `reasoning_extraction` 손 grep 항목을 대신하지 않는다.
- [ ] **`/claude-api harness-audit`** (Claude Code 2.1.335+) — 옛 모델용 하네스 코드(반복 상한 · 서브에이전트 · 컨텍스트 관리)를 찾아 diff 로 제안한다 [verified: https://code.claude.com/docs/en/skills 2026-12-23]. fz 에서는 `workflows/*.js` 가 볼 대상이다. 결과는 후보로만 쓴다.
- [ ] Fable 세션에서 fz-review self-review 품질 재측정 → GPT cross-model 의존도 재조정 (단, 이종 blind-spot 안전망 자체는 유지 — 15차/23차). **→ 본 감사의 P1 sweep에 연결**: 짝 비교 절차는 `modules/peer-review-tiers.md` § effort 배정
- [ ] **P1 effort sweep (신설)** — Lead 세션 effort `xhigh` ↔ `high` 짝 비교(워크플로 43콜은 Lead 값을 따른다 — arm 은 세션 레벨). 공식 근거는 §3 '이전 모델 effort 값 재사용 금지'. ⛔ 결과 전까지 하향 금지
- [ ] **Compaction 임계 재측정 (신설)** — `skills/fz/SKILL.md` § 5.1 SOLO Execution 4스텝+ `/compact` 안내가 적정한지. Claude Code 가 네이티브 1M 모델에서 이미 약 367K 토큰에 자동 압축하므로(`auto` 창 400K) 두 규칙이 겹치는지부터 본다 [verified: https://code.claude.com/docs/en/model-config 2026-12-23]. 5.5 에 저장한 자동 압축 창은 5.6 으로 넘어오지 않는다 [verified: https://code.claude.com/docs/en/changelog 2026-12-23]
- [x] `/model` effort 세션 지속성 실측 — **해소** (2026-07-05 `/model` 피커 stdout 실측). ⚠️ 현행 값은 `xhigh` (2026-09-06)
- [x] async subagent 권고 반영 — one-shot Workflow `agent()` 전환으로 대체 결정 (T2 긴장 참조).

## 설계 원칙

- Progressive Disclosure: 이 가이드는 **모델 운용 결정 시에만** 로드
- Tier 1 인용 원칙 (`prompt-optimization.md` 출처 표기 규약 준수)
  - ⛔ **줄 수 제한 없음** — 500줄 한도(실패)는 SKILL.md 본문 전용이다. 가이드는 대상 아님 · 모듈은 500줄 초과면 분리 검토 경고(`modules/governance.md` § 모듈 분리 기준)
    (정본: `prompt-optimization.md` §2 Scope Clarification · `harness-engineering.md` §설계 원칙)
