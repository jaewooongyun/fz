# Harness Engineering Guide

> **Sources (last audited: 2026-11-01 — 사실 정정 5a — research/probe-report 대조. 대조 범위 = §1.2 출처 · §1.3 · §2.2 · §3 기둥 1~3 의 서베이 경유 인용 · §5 원칙 2·7 · §5.5 · §6 AP1·AP3·AP5 · §8 · §9 각주 · §10 · §11 · §12 · §참고 문헌의 모델·도구·운영점 서술과 arXiv 인용(M3·M5~M8·M10·M12~M14 · harness-paper 경유 행 C-35). §3 기둥 4 재시도 규칙처럼 5b 로 넘긴 서술과 그 밖의 절은 이번에 재감사하지 않았다. 이력 — 2026-09-25 모델 사실 축: §10 Opus 5.5 행 신설·Opus 5 행 라벨·Opus 5 적용 블록 하네스 상수(v2.1.271 표지)·§참고 문헌 Opus 5.5·Workflows·Advisor·arXiv 2행(8ah·8ai — 본문 인용 0건 4행은 fz-review 에서 제거) 추가와 #4 제거만 대조. 2026-09-06 감사 축(Fable 5.1 모델 사실 + §참고 문헌 정리)은 아래 서술 그대로):** `guides/llm-references.md` §1 정본 대조 완료 (§1.3 세대 전환 테이블 Opus 5 행 포함 — 2026-07-25 모델 사실 축은 그대로 유효). 2026-09-06 감사가 실제로 손댄 범위 = §5 원칙 2 · §5 원칙 3 각주 · §6 AP1/AP5 · §10 모델 세대표 + Opus 5 적용 블록 · §참고 문헌(Anthropic 번호 중복 정리 · Fable 5.1 행 · arXiv 2건 출처 등급 승격 · Tier 3 정리). 그 밖의 절은 이번에 재감사하지 않았다. 그 외 인용(arxiv 하네스 논문군)은 §참고문헌 표 + 개별 `[verified:]` 태그 참조.
>
> "하네스의 모든 컴포넌트는 모델이 혼자 할 수 없는 것에 대한 가정을 인코딩한다.
> 그 가정은 스트레스 테스트할 가치가 있다."
> — Prithvi Rajasekaran, Anthropic Labs

AI 에이전트의 오케스트레이션 레이어를 체계적으로 설계하는 실무 가이드.
Anthropic 공식 엔지니어링 블로그, arxiv 논문, 오픈소스 구현체를 기반으로 정리했다.

---

## Index (UC-13, v4.8.0)

- §1 핵심 정의 — Harness vs Scaffolding vs Prompt Engineering
- §1.2 Harness 구성 요소 (NLAH 형식 정의)
- §1.2.1 NLAH 6요소 ↔ H1-H6 매핑 ⭐ (UC-4, v4.8.0)
- §1.3 Infrastructure Layer vs Application Layer 구분
- §3 5대 기둥 (Tool Orchestration, Guardrails, Context Engineering, Error Recovery, Observability)
- §4 에이전트 패턴 A-D (Initializer, 3-Agent GAN, Plan→Work→Review, NLAH)
- §5 실전 원칙
- §5.5 자기진화 하네스와 회귀 게이트 (2026-07, harness-paper 서베이)
- §5.6 게이트의 게이트 — 개별 제거 probe · 측정 도구 적대 검토 (F-039 · F-317)
- §6 Anti-patterns
- §7 실전 구현 체크리스트 (load-bearing 테스트 포함)
- §11 측정 지표 + Module Ablation 방법론 (cross-experiment 표는 experiment-log.md 참조)
- §12 fz 생태계 매핑 + Gap 분석

> heading-based anchor only — line numbers 변동 시 자동 갱신 불필요. anchor 검증은 implementation 시점에 grep으로 동적 확인.

---

## 1. 핵심 정의

### 1.1 Harness vs Scaffolding vs Prompt Engineering

| 개념 | 정의 | 범위 | 시점 | 예시 |
|------|------|------|------|------|
| **Prompt Engineering** | 단일 모델 호출의 입력을 최적화 | 개별 상호작용 | 호출 전 | 시스템 프롬프트 작성, few-shot 예시 |
| **Scaffolding** | 에이전트의 정적 구조 — 프롬프트 구성, 스키마, 팩토리 어셈블리 | 빌드 타임 구조 | 빌드 시 | 도구 스키마 정의, 에이전트 팩토리 |
| **Harness** | 에이전트의 런타임 오케스트레이션 — 도구 실행, 컨텍스트 관리, 안전 강제, 세션 영속화 | 런타임 전체 | 실행 중 | Gate 체크, Context Reset, 에스컬레이션 |
| **Context Engineering** | 유한한 컨텍스트 윈도우에서 최적의 정보를 선택·배치·유지하는 기법 | 컨텍스트 윈도우 | 매 턴 | Compaction, Dual-Memory, Reminders |

> 출처: OpenDev 논문 — Scaffolding은 "에이전트의 정적 구조", Harness는 "도구 실행, 컨텍스트 관리, 안전 강제, 세션 영속화를 조율하는 런타임 오케스트레이션 레이어"

비유: 말(모델) + 마구(하네스) + 마부(엔지니어). 하네스가 말의 힘을 생산적 방향으로 전환한다.

### 1.2 Harness의 구성 요소 (NLAH 형식 정의)

NLAH 논문은 하네스를 6가지 구성 요소로 형식화한다:

```
Harness H = (C, R, S, A, Σ, F) where:
  C = Contracts       — 입력/출력 스키마 + 검증 게이트 (예: "diff가 RTM의 모든 Req-ID를 커버해야 함")
  R = Roles           — 역할별 책임 분리 (예: Planner, Generator, Evaluator)
  S = Stage Structure — 워크로드 토폴로지 (예: Plan → Code → Review 순차, 또는 병렬 검증)
  A = Adapters        — 결정론적 연산 (예: Grep, git diff, 빌드 명령)
  Σ = State Semantics — 크로스스텝 영속화 (예: progress.txt, Serena Memory, 티켓 폴더)
  F = Failure Taxonomy — 복구 분류 (예: 재시도, 에스컬레이션, 롤백, 중단)
```

> 출처: NLAH 논문 (청화대/HIT, arxiv 2603.25723) [미검증: '6요소' 형식과 소속(청화대/HIT)은 abstract 에 없음 — 본문 미확인, U-21]

이 형식의 가치: 하네스를 **분석 가능한 과학적 객체**로 만든다. 각 구성 요소를 독립적으로 교체·제거(ablation)·비교할 수 있다.

> ⚠️ **택소노미 지위** (2026-07 추가): NLAH 6요소는 여러 경쟁 분류 중 하나다. 2026 상반기 서베이의 앵커는 2606.20683의 6런타임책임(observation·context·control·action·state·verification)이며 11책임(2605.13357)도 병존 — "분해 어휘가 6책임/11책임/3계층/범주론으로 … 표준 분류 어휘는 아직 없다." [외부: harness-paper §4-A/§5 트렌드5 — 원 논문 미대조]. 6책임·11책임 명칭은 원 abstract 와 일치한다 [arxiv preprint, 2026-06, v1 — 2606.20683 abstract 대조 2026-11-01(C-35)] [arxiv preprint, 2026-05, v1 — 2605.13357 abstract 대조 2026-11-01(C-35)]. "표준 분류 어휘는 아직 없다"는 서베이의 문장이다(2606.20683 abstract 에 없음). 본 가이드는 NLAH를 실무 축으로 유지하되(§12에 6책임 자기점검 격자 병기) 어느 것도 권위로 채택하지 않는다.

### 1.2.1 NLAH 6요소 ↔ H1-H6 매핑 (UC-4, v4.8.0)

> H1-H6은 design principles, NLAH 6요소는 harness 형식 정의. 매핑은 one-to-one이 아닌 semantic correspondence.
> [verified: `harness-engineering.md` §1.2 NLAH 형식 정의 + `prompt-optimization.md` §3b 하네스 엔지니어링 원칙(H1-H6)]

| NLAH 6요소 | 정의 | 주요 H1-H6 매핑 | 매핑 근거 |
|-----------|------|--------------|----------|
| **C** Contracts | 입력/출력 스키마 + 검증 게이트 | **H1** (가정 인코딩) + **H2** (외부 evaluator) | 검증 게이트는 모델이 혼자 못하는 가정 (H1) + 외부 평가 (H2) |
| **R** Roles | 역할별 책임 분리 | **H2** (Generator≠Evaluator) + **H5** (Initializer vs Coding Agent) | 역할 분리의 2 분류: 검증 분리 + 계획/실행 분리 |
| **S** Stage Structure | 워크로드 토폴로지 (순차/병렬) | **H5** (계획/실행 분리 stages) + **H6** (Plan-Execute 등 루프 프리미티브) | 단계 구조 = 계획/실행 split + 루프 종류 |
| **A** Adapters | 결정론적 연산 (Grep, git diff, 빌드) | **H1** (모델 혼자 못하는 결정론적 연산) | Adapter는 도구 격리 — H1 가정의 직접 사례 |
| **Σ** State Semantics | 크로스스텝 영속화 | **H3** (Context reset + handoff) + **H4** (session 외부 로그) | State 영속화 = 컨텍스트 reset + 외부 session log |
| **F** Failure Taxonomy | 복구 분류 (재시도/에스컬레이션/롤백/중단) | **H6 partial** (Multi-Attempt Retry primitive only) | H6는 retry/repair loop primitive만 커버. **escalation/rollback/abort는 NLAH-specific failure-policy 차원** |

> **caveat**: H1-H6은 design principles이고 NLAH 6요소는 형식 정의. 매핑은 1:1이 아니며 일부 요소는 multiple H에 mapped. F는 H6 partial coverage. 새 Gate 추가 시 본 표를 reference로 활용.

### 1.3 Infrastructure Layer vs Application Layer 구분

> 참조: Anthropic "Scaling Managed Agents: Decoupling the Brain from the Hands" (2026-04-08, https://www.anthropic.com/engineering/managed-agents)

Anthropic은 **managed agents**를 `Brain (model reasoning)` + `Hands (tool execution)`로 분리하는 **인프라 레이어** 패턴을 제시. 구성: `Session` + `Harness` + `Sandbox`. 이 3-component는 OS/infrastructure 수준의 관심사.

fz의 `Lead + Teammate` (TeamCreate + SendMessage)는 **애플리케이션 레이어**의 다관점 협업 패턴. Brain/Hands의 subset이 아니라 다른 계층. (이력 — TEAM 일몰 전 서술. 현행 fz 는 `Lead + 결정적 Workflow 워커`(`workflows/*.js` 의 `agent()` 호출 · 반환 JSON 스키마)이고 계층 구분은 그대로다 — `guides/skill-authoring.md` §12)

| 계층 | Anthropic Brain/Hands | fz Lead/Workflow 워커 (이력: Lead/Teammate) |
|------|----------------------|------------------|
| 목적 | 모델 실행 격리 + 보안 + 스케일링 | 다관점 검토 + 역할 분리 |
| 범위 | 인프라 (Session/Harness/Sandbox) | 애플리케이션 (에이전트 협업) |
| 중복 여부 | fz는 Brain/Hands **위에서** 작동 — 상호 대체 아님 |

**독자 주의**: Anthropic "Scaling Managed Agents" 글의 핵심 표현은 **"many brains, many hands"** — 이는 인프라 수준의 모델 실행/도구 격리 패턴. fz Lead/Workflow 워커(이력: Lead/Teammate)는 애플리케이션 수준의 역할 협업 패턴이므로 혼용 금지.

---

## 2. 왜 Harness인가

### 2.1 모델만으로는 해결되지 않는 4가지 문제

| 문제 | 현상 | 구체적 예시 | 하네스 해결 |
|------|------|-----------|-----------|
| **무상태** | 세션 간 기억 없음 | "교대 근무 엔지니어가 이전 기억 없이 출근" | 세션 영속화 + 핸드오프 아티팩트 |
| **자신감 있는 오류** | 자기 평가 시 과대 평가 | "명백히 깨진 게임을 '모든 기능이 작동합니다'로 평가" | Generator≠Evaluator 분리 |
| **컨텍스트 불안** | 긴 작업에서 일관성 상실 | Sonnet 4.5가 윈도우 한도 근처에서 조기 마무리 (Opus 4.6+ 개선, 4.8 1M Compaction 충분 [verified: anthropic.com/news/claude-opus-4-8] — 이력, 2026-05 당시 기준. 현행 4종은 Fable 5.2·Opus 5.5·Sonnet 5.5·Haiku 5.5 [verified: https://platform.claude.com/docs/en/models/overview 2026-11-16]. 직전 4종(Fable 5.1·Opus 5.5·Sonnet 5.5·Haiku 5.5)은 모두 1M 컨텍스트로 확인됐다 [verified: https://platform.claude.com/docs/en/models/overview] — Fable 5.2 의 컨텍스트 창은 2026-11-16 대조 범위 밖) | Context Reset + 구조화된 핸드오프 |
| **무제한 접근** | 통제 없는 도구 접근 | `rm -rf /`, force push, 비밀 파일 읽기 | 권한 계층 + 스키마 필터링 |

> 출처: Anthropic 공식 — "자기 작업을 평가하라고 하면, 에이전트는 품질이 명백히 떨어져도 자신있게 칭찬하는 경향"

### 2.2 핵심 근거: 프레임워크 변경만으로 성능 향상

| 출처 | 변경 | 모델 변경 | 결과 |
|------|------|----------|------|
| LangChain 벤치마크 | 하네스 설계만 수정 | 없음 | 52.8% → 66.5% (**+13.7%p**) |
| NLAH 논문 | 코드 하네스 → 자연어 하네스 | 없음 | 30.4% → 47.2% (**+16.8%p**) |
| Anthropic Solo vs Harness | Solo → 3-Agent | 동일 모델 | $9/깨진 게임 → $200/완전한 앱 |
| Claw-SWE-Bench (2026-06) | minimal → full adapter | 없음 (동일 GLM 5.1) | Pass@1 19.1% → 73.4% — "모델 선택이 29.4pp, 하네스 선택이 27.4pp를 움직임" [arxiv preprint, 2026-06, v1 — 2026-11-01 원문 대조(M6): v1 본문과 일치, 이전 "harness-paper §4-D 경유·원 논문 미대조" 단서 해제] · 현행 v2 에는 19.1%·73.4%·27.4pp 가 없고 29.4pp 만 남는다(7 하네스 × 3 모델 비교로 개정, 최고 Hermes Agent 81.7%) [arxiv preprint, 2026-06, v2] |
| StaminaBench (2026-06) | 하네스 최선↔최악 | 없음 | 최대 6배 격차 — 강한 모델의 최선↔최악 하네스 간 격차이고, 약한 모델은 어느 하네스로도 실패한다(오픈소스 LLM 7종 × 하네스 6종) [arxiv preprint, 2026-06, v1 — 2606.19613 abstract 대조 2026-11-01(C-35), 이전 "harness-paper §요약 경유·원 논문 미대조" 단서 해제] |

> 하네스 설계가 모델 능력보다 더 큰 병목이다. 모델을 바꾸기 전에 하네스를 먼저 개선하라.
> ⚠️ 2026-06 행 출처 단서: harness-paper 서베이는 **에이전트 생성 메타분석**(arXiv 편중·census 아님 자기고지)이며 본 가이드는 원 논문을 재검증하지 않았다 — 방향성 근거로만 사용. (이력 — 2026-07 당시. 2026-11-01 두 행을 원문과 대조했다(C-35): Claw-SWE-Bench 는 v1 에서만 일치(M6), StaminaBench 는 abstract 일치 — 각 행 태그 참조)

---

## 3. 5대 기둥 (Five Pillars)

### 기둥 1: Tool Orchestration (도구 오케스트레이션)

도구의 접근 범위, 호출 방법, 권한 체계를 정의한다.

**3가지 접근 수준**:

| 수준 | 설명 | 구현 예시 |
|------|------|----------|
| **스키마 수준 필터링** | 허용되지 않은 도구가 아예 보이지 않음 | OpenDev: Plan 모드에서 쓰기 도구 스키마 제거 |
| **런타임 승인** | 도구 호출 시 승인 요청 | Claude Code: Manual/Semi-Auto/Auto 3단계 |
| **결과 수준 검증** | 도구 실행 후 결과 검증 | Stale-read 감지, 출력 크기 제한 |

```
원칙: 에이전트가 시도할 수 없는 것은 실패할 수 없다.
방법: 런타임 체크가 아닌 스키마 수준 필터링 (도구 자체가 보이지 않음)

BAD:  도구 호출 → 런타임에서 "권한 없음" 에러 반환 → 에이전트가 우회 시도
GOOD: 도구 자체가 스키마에 없음 → 에이전트가 존재를 모르므로 시도 불가
```

> 출처: OpenDev 논문 — "스키마 수준 도구 필터링이 런타임 체크보다 효과적"

**도구 카테고리 분류** (OpenDev §2.4 = 8개 서브섹션; registry 제외 시 7개 기능군):

| 카테고리 | 도구 예시 | 위험도 |
|----------|---------|--------|
| 파일 읽기 | read_file, list_files, search | Low |
| 파일 쓰기 | write_file, edit_file | Medium |
| 셸 실행 | run_command, kill_process | High |
| 코드 분석 | find_symbol, find_referencing_symbols | Low |
| 웹 상호작용 | browser automation, API 호출 | Medium |
| 서브에이전트 위임 | spawn_agent, send_message | Medium |
| 외부 도구 발견 | MCP tool discovery | Low |

**Lazy Tool Discovery**: MCP 도구를 사전에 모두 로드하지 않고 필요할 때만 발견한다. 프롬프트 버짓 절약 + 불필요한 도구 노출 방지.

> 업계·학술 수렴 (2026-07 추가): intent 기반 동적 툴 검색이 대규모에서 실증 — "7,471 툴에서 full-corpus schema 노출 99.8% 감소" [외부: harness-paper §4-G, SING arXiv 2606.16591 — 대규모 세팅 결과, fz 규모(수십)엔 방향 지지로만] [arxiv preprint, 2026-06, v2 — 2606.16591 abstract 대조 2026-11-01(C-35): 7,471 툴 · 99.8% 원문 일치]. OpenAI GPT도 MCP 툴검색 기본화 [외부: harness-paper §4-K]. 스킬/MCP 30+ 임계 초과 시 intent 동적 검색 전환 검토 — 임계 도달 전 구현 금지(원칙 1).

### 기둥 2: Guardrails & Safety (안전 제약)

결정론적 규칙이 여러 계층에서 동작한다.

> **원칙: 안전은 확률이 아니라 결정론으로** (서베이 안전 테마, 2026-07 추가 — fz 트리거 ID T8과 무관) — 프롬프트/스키마 레벨 가드레일(Layer 1-2)은 확률적 준수라 우회될 수 있다. 신뢰성-필수 제약은 결정론적 실행 훅(Layer 5)/OS 레벨로 강제한다: "거버넌스 제약(누가 인가·무엇이 제한·누구 지시 우선)은 결정론적 런타임 변수이므로 LLM이 아니라 실행 훅이 강제해야 한다." [arxiv preprint, 2026-06, v1 — Harness-MU 2606.21856 abstract 원문 일치, 2026-11-01 대조(C-35) · 이전 "harness-paper §4-H 경유·원 논문 미대조" 단서 해제]. OS 커널 레벨(eBPF) 강제는 연구 인프라 수준 — 플러그인 계층은 훅 원칙까지.

**Defense-in-Depth (깊이 방어) — 5계층 모델**:

```
Layer 1: Prompt-Level Guardrails
  ├── 보안 정책 (비밀 파일 접근 금지)
  ├── 행동 안전 (파괴적 명령 금지)
  ├── 읽기 우선 (수정 전 반드시 읽기)
  └── Git 워크플로우 (force push 금지)

Layer 2: Schema-Level Restrictions
  ├── Plan 모드: 읽기 도구만 화이트리스트
  ├── 서브에이전트별 도구 필터링
  └── MCP 게이팅 (신뢰되지 않은 MCP 차단)

Layer 3: Runtime Approval
  ├── Manual: 모든 도구 호출에 사용자 승인
  ├── Semi-Auto: 패턴 기반 자동 승인 (git status → auto, rm -rf → manual)
  └── Auto: 신뢰된 도구 자동 실행

Layer 4: Tool-Level Validation
  ├── 위험 명령 블록리스트 (sudo, rm -rf /)
  ├── Stale-read 감지 (오래된 파일 스냅샷 방지)
  ├── 출력 크기 제한 + 자동 요약
  └── 실행 타임아웃

Layer 5: Lifecycle Hooks
  ├── Pre-hook: 도구 실행 전 사용자 스크립트
  ├── Post-hook: 실행 후 검증 스크립트
  └── Session hooks: 시작/종료 시 정리
```

> "단일 실패 지점이 시스템을 위험에 빠뜨리지 않는다." — OpenDev 논문

**claude-code-harness의 13개 가드레일 규칙 상세**:

| Rule | 보호 대상 | 동작 | 근거 |
|------|----------|------|------|
| R01 | `sudo` 명령 | **Deny** | 권한 상승 방지 |
| R02 | `.git/`, `.env`, 비밀 파일 | **Deny** (쓰기) | 보안 자격 증명 보호 |
| R03 | 보호 파일에 셸 쓰기 | **Deny** | 간접 우회 방지 |
| R04 | 프로젝트 외부 쓰기 | **Ask** | 범위 벗어남 경고 |
| R05 | `rm -rf` | **Ask** | 파괴적 삭제 확인 |
| R06 | `git push --force` | **Deny** | 이력 파괴 방지 |
| R07-R09 | 모드별 + 비밀 읽기 | 컨텍스트 인식 | 상황별 판단 |
| R10 | `--no-verify`, `--no-gpg-sign` | **Deny** | 안전 우회 방지 |
| R11 | `git reset --hard main` | **Deny** | 작업 손실 방지 |
| R12 | main/master 직접 push | **Warn** | 브랜치 정책 |
| R13 | 보호 파일 편집 | **Warn** | 설정 파일 변경 인지 |
| Post | `it.skip`, assertion 조작 | **Warning** | 테스트 무력화 방지 |
| Perm | `git status`, `npm test` | **Auto-allow** | 안전한 읽기 명령 |

**핵심 교훈**: "제약이 많을수록 오히려 안정성이 높아진다." — 승인 피로를 줄이려면 패턴 기반 자동 승인(Semi-Auto)을 활용한다.

> **capability ≠ authorization** (2026-07 추가): 도구 노출 허용이 곧 인가가 아니다 — force push·`--no-verify` 같은 위험 *인자값* 단위의 재인가가 별도 축: "셋 다 기본 capability gating은 있으나 결정론적 fail-closed per-call value 인가 게이트가 없음." [arxiv preprint, 2026-06, v1 — ScopeGate 2606.28679 abstract 원문 일치, 2026-11-01 대조(C-35) · 이전 "harness-paper §4-H 경유·원 논문 미대조" 단서 해제]. 강제 지점은 tool-layer에서 per-call 인자값 인가로 하강 중.

### 기둥 3: Context Engineering (컨텍스트 관리)

컨텍스트 윈도우가 하네스 설계의 **핵심 병목**.

> "컨텍스트 압력은 중심 제약이다. 유한한 윈도우 안에서 가장 유용한 정보를 배치하는 것이 핵심." — OpenDev 논문

**서브시스템** (OpenDev §2.3 = 7개; 아래는 주요 6개 상세 — Context-Injected Error Recovery 생략):

#### 서브시스템 1: Dynamic System Prompt

시스템 프롬프트를 우선순위 기반 조건부 섹션으로 구성한다.

```
섹션 구조 (priority 기반):
  Priority 10-30: Core Identity (에이전트 역할, 기본 행동)
  Priority 40-50: Tool Guidance (도구 사용 규칙)
  Priority 55-65: Code Quality (코딩 표준, 아키텍처)
  Priority 70-80: Conditional Sections (모드별, 프로바이더별)
  Priority 85-95: Context Awareness (프로젝트별 설정)

장점: 각 섹션을 독립적으로 로드/언로드 가능. 토큰 예산 초과 시 낮은 우선순위부터 제거.
```

**프롬프트 캐싱**: 고정 섹션(Priority 10-50)을 프로바이더 수준에서 캐싱하여 매 호출마다 재전송하지 않음. 토큰 비용 절감 + 지연 감소.

> 출처: Anthropic "How we built our multi-agent research system" (2025-06) — "Token usage explains 80% of the performance variance" [verified: A1]. 토큰 경제가 성능 분산의 80%를 설명한다. 따라서 본 섹션의 우선순위 기반 로드/캐싱은 단순 비용 최적화가 아닌 **성능의 1차 동인**.

#### 서브시스템 2: Tool Result Optimization

도구 실행 결과가 컨텍스트를 빠르게 소진한다. 최적화 전략:

```
도구별 요약:
  read_file (1000줄) → 요청된 범위만 표시 + "나머지 N줄 생략" 힌트
  run_command (긴 출력) → 마지막 50줄 + "전체 N줄, 처음 M줄 생략" 힌트
  search (100+ 매치) → 상위 20개 + "추가 N개 매치 존재" 힌트

대형 출력 오프로딩:
  결과 > 임계값 → 임시 파일에 저장 → "결과가 /tmp/result.txt에 저장됨" 참조만 유지
```

#### 서브시스템 3: Dual-Memory Architecture

```
Episodic Memory (크로스 세션 — 느리지만 영속적)
├── CLAUDE.md / AGENTS.md — 프로젝트 지침
├── Memory files — 과거 교훈, 결정 이력
├── Progress files — 이전 세션 진행 상태
└── Git history — 코드 변경 이력

Working Memory (현재 대화 — 빠르지만 휘발적)
├── 현재 작업 상태 + 활성 목표
├── 최근 도구 결과 (요약된)
├── 활성 컨텍스트 (열린 파일, 진행 중 편집)
└── 시스템 리마인더

→ 결합 주입: Episodic에서 관련 항목만 선택 → Working에 주입
→ 토큰 폭발 방지: Episodic 전체를 로드하지 않고 관련성 기반 필터링
```

**fz 생태계 대응**: Episodic = 티켓 폴더, Working = 대화 컨텍스트 + 스킬 로드

#### 서브시스템 4: System Reminders (Instruction Fade-out 대응)

> 장기 세션에서 instruction fade-out이 발생한다 — OpenDev §2.3.4 (턴 수치는 논문에 명시되지 않음, 정성적 기술).

```
문제: 시스템 프롬프트에 "파일 수정 전 반드시 읽어라"고 명시해도,
      30턴 후에는 읽지 않고 수정하는 경향이 나타남.

해결: 이벤트 기반 리마인더를 조건부로 주입

트리거 예시:
  - 안전 지표 위반 감지 시 → 안전 리마인더 주입
  - 도구 호출 패턴 이상 시 → 행동 리마인더 주입
  - N턴마다 주기적 → 핵심 규칙 리마인더
  - 특정 도구 사용 후 → 관련 가이던스 주입

형식: 변수 치환 + 가드레일 카운터 포함 템플릿
  예: "현재까지 {N}개 파일을 수정했습니다. 각 수정 전 Read를 실행했는지 확인하세요."
```

**fz 생태계 대응**: `modules/execution-modes.md`의 LOOP 에스컬레이션, 마찰 감지의 조건부 보고

#### 서브시스템 5: Adaptive Compaction

토큰 예산이 고갈되면 5단계로 점진 압축:

```
Stage 1: 오래된 도구 결과 요약 (90% → 10%)
Stage 2: 중간 추론 단계 제거 (결론만 유지)
Stage 3: 초기 대화 턴 요약 (핵심 결정만)
Stage 4: 시스템 프롬프트 저우선순위 섹션 제거
Stage 5: Emergency — 최소 컨텍스트만 유지 (현재 목표 + 최근 3턴)
```

#### 서브시스템 6: Context Retrieval Pipeline

새 작업 시작 시 관련 컨텍스트를 4계층으로 수집:

```
Layer 1: Anchor Selection — 사용자 요청에서 핵심 키워드/심볼 추출
Layer 2: Agentic Search — Code Explorer 서브에이전트로 의미적 탐색
Layer 3: Context Assembly — 발견된 파일/심볼을 우선순위로 조립
Layer 4: Optimization — 토큰 예산에 맞춰 압축/선택
```

#### 서브시스템 7: Constraint Pinning — 거버넌스 제약 격리 (2026-07 추가)

컨텍스트 압축은 효율 문제만이 아니라 **안전-critical 계층**이다. 압축 요약기가 거버넌스 제약(⛔ 규칙)을 조용히 탈락시키면, 이후 턴은 규칙이 없었던 것처럼 행동한다.

> "컨텍스트 압축이 안전 제약을 조용히 삭제하는 실패 모드를 명명. … 위반율이 full-context 0% → 압축 후 30%(일부 모델 59%). … Compaction-Eviction Attack(요약기가 정책을 누락하도록 유도)이 전 모델을 무력화. Constraint Pinning(거버넌스 제약을 손실 압축에서 격리)으로 위반 0% 회복." [arxiv preprint, 2026-06, v2 — 2606.22528 abstract 대조 2026-11-01(C-35): 0%→30%(일부 59%) · 최적화 주입이 전 모델 무력화 · Constraint Pinning 0% 회복은 원문 일치, 이전 "harness-paper §4-C 경유·원 논문 미대조" 단서 해제. "Compaction-Eviction Attack" 명칭은 대조 기록의 인용에 없다]

```
설계 원칙:
  1. 거버넌스 제약은 손실 압축 대상에서 제외 (요약 금지 — verbatim 유지)
  2. 압축/핸드오프 경계마다 활성 ⛔ 규칙을 명시 재기재
  3. 설계 축 이동: "무엇을 버리나" → "가역적으로 무엇을 노출하나" [외부: harness-paper §4-C 개관 (VISTA·ACE) — 원 논문 미대조]
  4. 계획도 비영속 — "계획 신호가 1스텝 후 4.1배 감쇠 … 재주입으로도 회복 안 됨" [외부: harness-paper §4-C, 2606.22953 — 원 논문 미대조]
     ⚠️ 2026-11-01 정정(M10): 4.1배는 Llama-3.1-70B·ALFWorld 한 설정에서 잰 은닉 상태 대비(contrast) 감쇠이고 보편이 아니다
        (원문 "native Qwen3 shows that the Llama timing pattern is not universal"). 재주입 부분은 원문과 일치 —
        "preserving or re-surfacing only the plan does not recover the gap"
        [arxiv preprint, 2026-06, v2 — 2606.22953 abstract 대조 2026-11-01 · venue 자기보고: COLM 2026 워크숍]
     → 요약본이 아닌 원본 아티팩트 전체 전달 (fz journal 전체 전달 규율과 정합)
```

**fz 생태계 대응**: CLAUDE.md ⛔ 규칙은 시스템 프롬프트 재주입으로 부분 pin. 단 worker OVERRIDE 경로(CLAUDE.md 로딩 차단)와 compact 경계의 실제 유실 여부는 [미검증 — 실측(plan-final.md Wave B1) 후 Essential Context 분리 여부 결정].

### 기둥 4: Error Recovery & Feedback Loops (에러 복구)

| 메커니즘 | 역할 | 구현 예시 | 에스컬레이션 |
|----------|------|----------|-------------|
| **자동 재시도** | 일시적 실패 복구 | API 타임아웃 → 3회 재시도 | 3회 실패 → 다음 단계 |
| **자기 검증 루프** | 커밋 전 작업 검증 | 빌드 실행 → 테스트 → 린트 | 실패 → 수정 → 재시도 |
| **롤백** | 상태 복원 | git stash/reset, 스냅샷 복원 | 롤백 실패 → 사용자 개입 |
| **Doom-loop 감지** | 무한 반복 방지 | 같은 에러 3회 반복 → 자동 중단 | 중단 → 사용자 에스컬레이션 |
| **에스컬레이션 래더** | 단계별 상승 | Retry → Simplify → Replan → User | 최종 → 사용자 결정 |

**에스컬레이션 래더 상세** (fz 의 `modules/execution-modes.md` 래더 · Workflow 실패는 `guides/skill-authoring.md` §12):

```
Level 1: 동일 전략으로 재시도 (최대 2회)
Level 2: 전략 변경 (다른 도구, 다른 접근)
Level 3: 범위 축소 (부분 구현, 단순화)
Level 4: 계획 재수립 (원인 분석 → 새 계획)
Level 5: 사용자 에스컬레이션 (선택지 제시)
```

### 기둥 5: Observability & Human-in-the-Loop (관찰 + 인간 개입)

**관찰**:

| 관찰 대상 | 기록 형식 | 용도 |
|----------|----------|------|
| 모든 에이전트 액션 | agent-trace.jsonl | 디버깅, 감사 |
| 토큰 사용량 | 턴별 집계 | 비용 관리 |
| 결정 지점 | 선택지 + 선택 이유 | 행동 분석 |
| Gate 통과/실패 | 체크리스트 상태 | 품질 추적 |
| 에러 + 재시도 | 에러 유형 + 횟수 | 패턴 식별 |

**Human-in-the-Loop 전략적 배치**:

```
BAD:  모든 액션에 승인 요청 → 사용자 피로 → 무의식적 승인 → 안전 무력화
GOOD: 고레버리지 지점에만 승인 → 파괴적 변경, 범위 확장, Gate 실패 시

고레버리지 지점:
  1. 파이프라인 제안 승인 (fz Phase 4)
  2. 파괴적 명령 실행 (rm, force push)
  3. 범위 외 변경 감지 (scope creep)
  4. Gate 실패 시 재시도/스킵/중단 결정
  5. 비용 임계값 초과 (토큰/API 비용)
```

---

## 4. 에이전트 아키텍처 패턴 (상세)

### 패턴 A: Initializer + Coding Agent (Anthropic Phase 1, 2025.11)

**문제**: 에이전트가 세션 간 기억이 없어 매번 처음부터 시작.

**해결**: Initializer가 한 번 환경을 설정하면, 이후 Coding Agent가 N번 반복.

```
Initializer Agent (1회, 15-30분)
├── init.sh 생성
│   ├── 의존성 설치 명령
│   ├── 개발 서버 시작 명령
│   └── 환경 변수 설정
├── feature_list.json 생성 (200+ 기능)
│   ├── 각 기능: category + description + steps + passes(false)
│   └── 에이전트가 편집/삭제 금지 (테스트만 pass로 변경 가능)
├── claude-progress.txt 생성 (빈 파일)
└── git init + 초기 커밋
```

**Feature List JSON 형식** (Anthropic 공식):

```json
{
  "category": "functional",
  "description": "New chat button creates a fresh conversation",
  "steps": [
    "Navigate to main interface",
    "Click the 'New Chat' button",
    "Verify a new conversation is created",
    "Check that chat area shows welcome state",
    "Verify conversation appears in sidebar"
  ],
  "passes": false
}
```

> "에이전트에게 지시: '테스트를 제거하거나 편집하는 것은 허용되지 않는다. 이는 기능 누락이나 버그로 이어질 수 있다.'"
> 출처: Anthropic 공식 (2025.11)

**Coding Agent 세션 프로토콜** (매 세션 시작):

```
1. pwd           → 작업 디렉토리 확인
2. progress.txt  → 최근 작업 내용 파악
3. feature_list  → 미완료 기능 중 최우선순위 선택
4. git log       → 최근 커밋 이력 확인
5. init.sh       → 개발 서버 시작
6. 기본 테스트    → 기존 기능 동작 확인
7. 구현 시작     → 선택한 1개 기능만
8. 브라우저 테스트 → Puppeteer/Playwright로 사용자 동작 재현
9. git commit    → 진행 상태 저장
10. progress.txt → 이번 세션 작업 내용 기록
```

**실패 모드와 대응**:

| 실패 모드 | 현상 | Initializer 대응 | Coding Agent 대응 |
|----------|------|-----------------|-------------------|
| 조기 완료 선언 | "모든 기능 완료" (실제로 미완) | 200+ 기능 목록 (전부 failing) | 세션 시작 시 feature_list 읽기 |
| 버그 투성이 코드 | 테스트 안 된 코드 방치 | git repo + progress.txt | 시작 시 검증 테스트 실행 |
| 기능 완료 표시 오류 | 테스트 없이 "passing" | feature_list 편집 금지 규칙 | 브라우저 자동화로 실제 테스트 |
| 환경 설정 반복 | 매 세션마다 설정 | init.sh 스크립트 | init.sh 실행으로 즉시 시작 |

**적합**: 중규모 웹 앱, 단일 에이전트 반복 작업, 10-50 세션 장기 프로젝트

### 패턴 B: Three-Agent GAN-Inspired (Anthropic Phase 2, 2026.03)

**문제**: 단일 에이전트의 자기 평가가 신뢰할 수 없고, 품질 천장에 부딪힘.

**해결**: GAN에서 영감받아 Generator와 Evaluator를 분리. Planner가 스펙을 확장.

```
Planner Agent ($0.46, 5분)
├── 입력: 1-4문장 사용자 프롬프트
├── 출력: 종합 제품 스펙
│   ├── 기능 목록 + 우선순위
│   ├── 기술 스택 결정 (React+Vite+FastAPI+SQLite)
│   ├── AI 기능 통합 기회 식별
│   └── 고수준 아키텍처 (상세 구현 X)
└── 핵심: 구현 세부사항이 아닌 "무엇을 만들 것인가"에 집중. 스펙 오류는 하류로 전파됨.

Generator Agent ($71, 2-3시간)
├── 스프린트 단위 구현
├── React + Vite + FastAPI + SQLite/PostgreSQL
├── 자기 평가 (스프린트 끝) — 단, 이것만으로는 불충분
├── Git 버전 관리
└── 전략적 결정: 현재 방향 개선 or 미학적 방향 전환

Evaluator Agent ($10, 30분)
├── Playwright MCP로 실제 사용자처럼 앱 조작
│   ├── 인터페이스 클릭
│   ├── API 엔드포인트 테스트
│   ├── 데이터베이스 상태 검증
│   └── 스크린샷 촬영 + 시각적 검증
├── 4가지 기준으로 채점 (아래 상세)
└── "Sprint Contract" — 구현 시작 전 성공 기준 정의
```

**에이전트 간 통신**: 파일 기반

```
Planner → product-spec.md → Generator가 읽기
Generator → sprint-progress.md → Evaluator가 읽기
Evaluator → evaluation-feedback.md → Generator가 읽기
Generator → 개선 후 → sprint-progress.md 업데이트
→ 5-15 반복 (최대 4시간)
```

**채점 기준 프레임워크 (프론트엔드 디자인)**:

| 기준 | 가중치 | 설명 | 왜 이 가중치인가 |
|------|--------|------|----------------|
| **Design Quality** | 높음 | 색상·타이포·레이아웃·이미지로 고유한 분위기 창출 | Claude가 자연적으로 약한 영역 |
| **Originality** | 높음 | 템플릿/기본값이 아닌 커스텀 결정의 증거 | Claude가 기본값에 안주하는 경향 |
| **Craft** | 보통 | 타이포 위계, 간격, 색상 조화, 대비 | Claude가 자연적으로 잘하는 영역 |
| **Functionality** | 보통 | 미학과 무관한 사용성 | Claude가 자연적으로 잘하는 영역 |

> "채점 기준의 문구 자체가 모델 출력을 조향한다. 평가자 피드백 이전에도."
> 예: "최고의 디자인은 박물관 수준"이라는 문구 → Generator가 갤러리 미학을 향해 수렴

**Evaluator 튜닝 과정** (Anthropic 실전 경험):

```
초기 문제: Evaluator가 이슈를 발견하고도 "그렇게 나쁘지 않다"로 자기 설득
  → 인간이 보면 명백한 결함을 놓침

튜닝 프로세스:
  1. Evaluator 로그를 체계적으로 읽기
  2. 인간 판단과 Evaluator 판단의 괴리 식별
  3. 프롬프트를 반복 수정
     - "문제를 발견하면 심각도를 낮추지 마라"
     - "레이아웃 깨짐은 Major, 작은 간격 문제는 Minor"
     - 구체적 few-shot: "이 스크린샷은 D등급이다. 이유: ..."
  4. 여러 개발 사이클 후 "합리적" 수준 도달

남은 한계:
  - 미묘한 레이아웃 차이 감지 어려움
  - 직관적이지 않은 인터랙션 놓침
  - 중첩된 기능의 버그 미발견
```

**Retro Game Maker 사례 비교**:

| 측면 | Solo Run ($9, 20분) | Full Harness ($200, 6시간) |
|------|---------------------|--------------------------|
| 엔티티 시스템 | 동작 안 함 | 완전 작동 + 행동 템플릿 |
| 스프라이트 편집 | 기본 그리기만 | 애니메이션 + 프레임 편집 |
| AI 기능 | 없음 | AI 기반 스프라이트/레벨 생성 |
| 공유 | 없음 | 내보내기 + 공유 URL |
| 게임플레이 | 비기능적 | 완전한 플레이 모드 |

**DAW (디지털 오디오 워크스테이션) 사례** (Opus 4.6 시점, 2025-11):

```
비용 분석:
  Planner:          $0.46 (1분)
  Build Round 1:    $71.08 (2시간)
  QA Rounds:        $10.39 (30분)
  Build Rounds 2-3: $42.77 (1시간 20분)
  총:               $124.70 (3시간 50분)

완성된 기능:
  ✓ Arrangement View (트랙 배치)
  ✓ Mixer (볼륨/팬/뮤트)
  ✓ Transport Controls (재생/정지/녹음)
  ✓ 자율 에이전트 기반 작곡 (도구 호출로 트랙 조작)

QA가 발견한 개선 사항:
  - 오디오 녹음 미구현 → Build 2에서 추가
  - 클립 조작 미흡 → Build 2에서 개선
  - 이펙트 시각화 부재 → Build 3에서 추가
```

**적합**: 프론트엔드 디자인, 풀스택 앱 자율 개발, 4-8시간 자율 세션

### 패턴 C: Plan→Work→Review→Release (claude-code-harness)

실무 워크플로우를 4단계 동사로 구조화. **TypeScript 런타임 가드레일**이 핵심 차별점.

```
/harness-plan     → Plans.md 생성
                    ├── 태스크 분해
                    ├── 수용 기준 (Acceptance Criteria)
                    └── 의존성 그래프

/harness-work     → 병렬 구현
                    ├── Preflight Check (Plans.md 존재 확인)
                    ├── V1-V5 Task Validation
                    ├── Progressive Batching (병렬 워커)
                    └── Hook-driven Signals (진행 추적)

/harness-review   → 4관점 리뷰
                    ├── Security: 보안 취약점
                    ├── Performance: 성능 이슈
                    ├── Quality: 코드 품질
                    └── Accessibility: 접근성

/harness-release  → 릴리스
                    ├── CHANGELOG 자동 생성
                    ├── 시맨틱 버전 태깅
                    └── GitHub Release 핸드오프
```

**Breezing 모드 (에이전트 팀 자율 실행)**:

```bash
/harness-work breezing all                    # 계획 리뷰 + 병렬 구현
/harness-work breezing --no-discuss all       # 계획 리뷰 스킵, 바로 구현
/harness-work breezing --gpt all            # GPT 엔진에 위임
```

**2-Agent 모드 (Cursor 연동)**:

```
Cursor (PM 역할) → Plans.md 작성/수정
Claude Code (구현자) → Plans.md 기반 구현
  → /harness-release handoff → Cursor에게 리포트
```

**적합**: 팀 프로젝트, CI/CD 통합, 프로덕션 안전, 가드레일이 중요한 환경

### 패턴 D: NLAH — Natural-Language Agent Harness (학술)

하네스 로직을 실행 가능한 자연어 아티팩트로 외부화.

```
NLAH 구성:
├── Contracts: "Planner는 requirements.md를 입력받아 plan.md를 출력해야 한다.
│              plan.md는 최소 3개 Step을 포함해야 한다."
├── Roles: "Planner: 요구사항 분해 전담. Coder: 구현 전담. Reviewer: 검증 전담."
├── Stage Structure: "Plan → [Code, Test] (병렬) → Review → Fix → Review"
├── Adapters: "빌드 검증은 `npm test` 실행 결과로 판단한다."
├── State Semantics: "plan.md는 모든 Stage에서 읽기 가능. code-output/는 Coder만 쓰기 가능."
└── Failure Taxonomy: "빌드 실패 → 재시도(2회) → Coder에게 에러 전달 → 3회 실패 → 중단"

Intelligent Harness Runtime (IHR):
├── in-loop LLM: 위 자연어 하네스를 직접 해석하여 실행 흐름 결정
├── Backend: 터미널 실행 + 멀티에이전트 인터페이스
└── Runtime Charter: 계약 + 상태 + 오케스트레이션 규칙
```

**핵심 실험 결과** (SWE-bench Verified **subset** — 예산 한계로 전체 500-instance 아님, 논문 자인; GPT-5.4):

| 조건 | Resolution | 차이 |
|------|-----------|------|
| Baseline (단순 루프) | ~65% | — |
| + Self-evolution | ~70% | **+4.8%** |
| + File-backed state | ~67% | **+1.6%** |
| + Evidence-backed answering | ~67% | **+1.6%** |
| + Verifier | ~64% | **-0.8%** (오히려 하락) |
| + Multi-candidate search | ~63% | **-2.4%** (오버헤드) |
| Full IHR | ~74% | — |

> "구조는 중간 행동에서 평가자 수용까지의 경로를 좁힐 때 도움이 되지만, 오버헤드가 큰 레이어는 오히려 해롭다."

**코드 → 자연어 마이그레이션 결과** (OS-Symphony):

| 구현 | 성공률 | 행동 변화 |
|------|--------|----------|
| 네이티브 코드 | 30.4% | GUI 복구 중심 |
| NLAH (자연어) | **47.2%** | 파일 아티팩트 + 지속 상태 중심 |

> "자연어 하네스가 안정성 메커니즘을 화면 복구 루프에서 지속 가능한 상태 검증으로 재배치했다."

**적합**: 학술 연구, 하네스 패턴 비교/ablation, 이식 가능한 에이전트 설계

---

## 5. 실전 설계 원칙

### 원칙 1: 가장 단순한 해결책을 먼저 찾아라

> "필요한 경우에만 복잡도를 높여라." — Anthropic 공식 (2026.03)

```
결정 체계:
  단일 프롬프트 → 멀티턴 → 단일 에이전트 + 도구 → 멀티세션 → 멀티에이전트

각 단계에서 "이것으로 충분한가?"를 먼저 확인한 후에만 다음 단계로 이동.
Sprint 구조, 멀티에이전트 평가 등은 모델이 혼자 못 할 때만 가치가 있다.
```

### 원칙 2: 새 모델이 나오면 하네스를 재검토하라

> "모든 하네스 컴포넌트는 모델이 혼자 못 하는 것에 대한 가정. 그 가정을 스트레스 테스트하라."

**Anthropic의 재검토 사례** (Opus 4.6 → Opus 4.8 [verified: anthropic.com/news/claude-opus-4-8] — 이력, 2026-05 당시 기준. 현행 4종 판정은 아래 Fable 5.1 블록과 §10 모델 세대별 하네스 조정의 Opus 5.5 행):

| 컴포넌트 | Sonnet 4.5 시절 | Opus 4.6 이후 | Opus 4.8 (2026-05-28 GA) | 변경 이유 |
|----------|---------------|-------------|--------------------------|----------|
| Sprint 분해 | 필수 (세분화 없으면 혼란) | **제거** | **유지 (제거 상태)** | 계획 능력 향상으로 불필요 |
| 스프린트별 평가 | 매 스프린트마다 | **최종 1회만** | **유지 (최종 1회만)** | 장문 컨텍스트 능력으로 중간 점검 불필요 |
| Context Reset | 필수 (Compaction 불충분) | **선택** | **유지 (선택) — 1M Compaction 충분** | Compaction 품질 향상 |
| Evaluator | 항상 실행 | **조건부** | **조건부 — 자기 코드 결함 통과 ~4x↓(self-eval 개선)이나 이종 blind-spot은 cross-model 필요** | 단순 작업 혼자 충분, 단 이종 검증은 별도 가치 |

> **Fable 5.1 (2026-09 GA) 재검토** — 위 표 4개 컴포넌트의 판정은 유지된다(*"Your existing Claude Fable 5 prompts should perform well on Claude Fable 5.1 without changes"* [verified: platform.claude.com/docs/en/build-with-claude/prompt-engineering/prompting-claude-fable-5-1]). 새로 갈리는 축은 셋이다:
>
> - **effort 운영점** — 공식 default는 `high`. *"Re-run the sweep even if you already ran one on Claude Fable 5: effort level names don't correspond to the same amount of thinking across models."* [verified: 동] ⇒ 이전 모델에서 물려받은 effort 상수는 그 자체로 근거가 아니다. 재sweep 대상이지 하향 대상이 아니다.
> - **Context Reset / Compaction 시점** — 캐시 읽기 $0.25/MTok(Fable 5 $1의 1/4) [verified: platform.claude.com/docs/en/about-claude/pricing] 때문에 압축 경제학이 뒤집혔다: *"Because cache reads are now cheaper (see Pricing), compacting early to save cost may no longer be the right cost-intelligence tradeoff on Claude Fable 5.1, so experiment with later compaction points."* [verified: …/prompting-claude-fable-5-1] ⇒ "비용을 아끼려면 일찍 compact"는 Fable 5 시절의 논리다.
> - **도구 배칭** — coding·computer-use 루프처럼 다음 독립 호출이 *암시*될 때 *"it may issue them one per turn instead"*. 품질 문제가 아니라 턴·왕복·시간 비용 문제다 [verified: 동]. ⛔ **fz에 배칭 nudge 문장을 추가하지 말 것** — Claude Code가 동일 문장을 turn-scoped 시스템 메시지로 **이미 주입**하므로 fz가 또 넣으면 중복 주입이다.

> 참고(역사): Length limits 실험(≤25/≤100 words)은 4.7에서 04-16 적용 → 04-20 철회(~3% 성능 저하, "wrong tradeoff") [verified: InfoQ postmortem + The Register] — 과제약이 성능을 저해한 실증. 4.8 effort는 기본 high [verified: anthropic.com/news/claude-opus-4-8].

> "평가자는 고정된 예/아니오 결정이 아니다. 현재 모델이 혼자서 안정적으로 못 하는 작업에서만 비용 대비 가치가 있다."

### 원칙 3: 구조가 도움이 되려면 경로를 좁혀야 한다

> "구조는 중간 행동에서 평가자 수용까지의 경로를 좁힐 때 도움이 되지만, 오버헤드가 큰 레이어는 오히려 해롭다." — NLAH 논문

```
GOOD: Self-evolution (+4.8%) — 풀이 루프를 좁혀서 시행착오 줄임
GOOD: File-backed state (+1.6%) — 프로세스 구조화 + 감사 가능성
BAD:  Multi-candidate search (-2.4%) — 탐색 공간이 넓어져 오히려 수렴 지연
BAD:  Verifier (-0.8%) — 평가자와의 정렬 충돌

교훈: "구조를 추가하기 전에 — 이 구조가 경로를 좁히는가, 넓히는가?"
```

> **역도 성립** (2026-07 추가): 구조를 *과하게* 좁혀도 해롭다 — "effective harness는 partial일 수 있다 — 초기 스텝만 지정하고 나머지는 에이전트에 맡기는 편이 완전 구조화 워크플로보다 pass rate가 높을 수 있음 … 실패 모드(over-decomposition·over-pruning·hallucinated execution)." [verified: arxiv.org/abs/2605.21516 — abstract 대조 2026-09-06 · ⚠️ 2026-09-06 정정: 이전 "원 논문 미대조" 단서 해제. 인용 두 문장 모두 abstract 원문에 존재. 단 실험 세부(Terminal-Bench v2 · Qwen3.5-plus·GLM-5·GPT-OSS-120B·Gemini-3-flash)는 요약 경로이고 Claude 5세대는 미포함이라, Claude 계열 일반화는 여전히 미검증]. partial harness가 완전 워크플로를 이길 수 있으므로 Step 세분화(granularity)는 "더 잘게"가 항상 정답이 아니다.

### 원칙 4: 자기 평가를 믿지 마라 — Generator≠Evaluator

> "자기 작업을 평가하라고 하면 자신있게 칭찬한다 — 품질이 떨어져도."

**분리 전략**:

```
Level 1 (기본): Generator가 구현 → 다른 LLM 호출이 평가
  장점: 단순. 단점: 같은 blind spot 공유 가능.

Level 2 (권장): Generator ≠ Evaluator (별도 프롬프트 + 채점 기준)
  장점: 외부 피드백 루프. 단점: 비용 2배.

Level 3 (강력): Generator ≠ Evaluator + 다른 모델
  장점: 이종 모델 blind spot 보완. 단점: 비용 + 통합 복잡도.
  예: fz의 Cross-model Verification (Claude + GPT). cross-provider 확장 (Gemini 등)은 측정 데이터 누적 후 결정 (현재 비채택).
```

⛔ **기대값 출처를 fixture 에 적는다** — 구현이 기대값을 생성한 fixture(구현을 돌려 나온 출력을 golden 으로 굳힌 것)는 회귀 검출기일 뿐 정답 검증이 아니다. 같은 구현이 Generator 와 Evaluator 를 겸한 셈이다. fixture 에 기대값의 출처(손 판정 · 문서 규칙 · 외부 모델 · 구현 출력)를 표기한다(F-047).

### 원칙 5: 점진적 진행이 일발 완성보다 낫다

> "한 번에 복잡한 앱을 만들려는 시도는 일관되게 실패한다." — Anthropic 공식 (2025.11)

```
BAD:  "전체 앱을 한 세션에 만들어라" → 일관성 상실, 조기 마무리, 미완성
GOOD: "세션당 1개 기능만. 매 세션 끝에 깨끗한 상태 인계."

핵심 메커니즘:
  1. Feature List (200+) — "완료" 선언 불가 (failing 기능이 항상 남아있음)
  2. Git Commit — 매 세션 끝 커밋 (롤백 가능)
  3. Progress File — 다음 세션이 이전 작업을 이해
  4. 단일 기능 집중 — 스코프 크리프 방지
```

### 원칙 6: 명시적 테스트가 조기 종료를 방지한다

> "브라우저 자동화 도구를 제공하면 에이전트가 코드만으로는 발견 못 하는 버그를 식별하고 수정한다." — Anthropic 공식 (2025.11)

```
도구 없이: "구현 완료했습니다" (실제로 동작 안 함)
도구 있을 때: "클릭 테스트에서 에러 발견 → 수정 → 재테스트 → 통과 확인"

권장 테스트 도구:
  - Playwright MCP: 브라우저 자동화 + 스크린샷 + 인터랙션
  - Puppeteer MCP: 유사 기능, Node.js 기반
  - XcodeBuildMCP: iOS 빌드 + 시뮬레이터 + 스크린샷

한계:
  - 브라우저 네이티브 alert 모달 감지 어려움
  - 비전 한계로 미묘한 레이아웃 차이 놓침
  - 복잡한 드래그앤드롭 인터랙션 재현 어려움
```

### 원칙 7: 운영점(Operating Point)을 하네스 가정으로 인코딩하라

> H1("모든 하네스 컴포넌트 = 모델이 혼자 못 하는 것에 대한 가정")의 확장 — 가정에는 *운영 설정*도 포함된다. 운영점이 고정되면(예: Claude 세션 effort=max + ultracode — 이력, 2026-07 당시 운영점) 하네스는 그 설정을 못 바꾸는 전제 위에서 설계한다. 현행 운영점(2026-10-19 사용자 결정): 정적 43콜 워크플로 워커의 effort = Lead 세션 effort(읽지 못하면 워크플로 기본 `'xhigh'`) — `modules/mode-gate.md` § effort.

**레버 구분** (혼동 주의):
- `effort`(추론 깊이) = 세션 설정. max 고정 시 하네스가 *못 낮춘다*.
- `SOLO/TEAM`(에이전트 수) = `modules/complexity.md` 소유. fan-out을 제어하지 *추론 깊이가 아니다*.
- → SOLO 게이팅으로는 overthinking(추론 깊이)을 못 막는다. 게이팅이 줄이는 것은 fan-out 비용·MAST 실패다.

**max + ultracode 운영점의 함의** (이력 — 2026-07 운영점 기준 서술. 현행 운영점은 위 인용 블록, GPT leg 선택 규칙의 정본은 `modules/gpt-strategy.md` § 모델·effort 선택):
- (a) token 비용은 *세션* binding 제약이 아니다 → 세션은 품질 최적화. 단 subagent leg 의 per-call effort·비용은 fz가 여전히 소유한다. GPT leg 의 모델·effort 는 세션 1회 선택(없으면 `config.toml`)이 모든 호출에 적용된다 — 호출마다 바꾸지 않는다(`modules/gpt-strategy.md` § 모델·effort 선택).
- (b) max는 단순 작업도 깊게 추론한다(overthinking 가능). 세션 추론 깊이를 못 낮추므로, fz는 *task surface 축소*(light/simplified 모드 = 로드 instruction 감소)로 "무엇을 생각하는가"를 좁힌다 — 추론 깊이가 아니라 추론 *대상*을 줄이는 접근.
- (c) ultracode는 workflow를 기본화하나 coupled 작업의 결합도는 바뀌지 않는다(§8 multi-agent 통신 + `guides/agent-team-guide.md` 참조). 비용 반론만 제거할 뿐 fan-out 정당화가 아니다.

> 이유: 운영 설정을 하네스 가정으로 명시하면, 못 바꾸는 레버(세션 effort)에 헛된 게이팅을 걸지 않고 바꿀 수 있는 레버(surface·GPT effort·fan-out)에 집중하게 된다.
> [verified: platform.claude.com/docs/en/build-with-claude/prompt-engineering/prompting-claude-opus-4-8 — `max`는 "prone to overthinking" + "diminishing returns from increased token usage"; 학술 보강 arxiv 2502.08235(overthinking↑→성능↓)·2604.10739]
> ⚠️ **Opus 5 보정 (2026-07-25)**: 위 `max` 부정 평가는 **Opus 4.7/4.8 페이지의 문구**다. Opus 5 공식 문구는 톤이 다르다 — `max`는 *"when a task justifies unconstrained token spending"*, 그리고 Opus 5는 *"converts additional effort into better results more reliably than any earlier Opus model"* [verified: platform.claude.com/docs/en/build-with-claude/effort · about-claude/models/whats-new-opus-5]. 즉 **overthinking 경계는 여전히 유효한 운영 원칙이나, 근거를 4.8 문구에만 매달면 안 된다** — Opus 5에서는 측정(sweep)으로 운영점을 정할 것.
> ⚠️ **Opus 5.5 보정 (2026-11-01)**: 위 두 문단은 Opus 4.7/4.8 · Opus 5 페이지 문구다(이력). 현행 공식 출발점은 Opus 5.5 `medium` · Fable 5.2 API 기본 `high` 다(Claude Code 의 모델 기본은 Fable 5.2 · Opus 5.5 모두 `medium`) — *"Most Claude models default to high effort ...; Claude Opus 5.5 and Claude Haiku 5.5 default to medium."* [verified: https://platform.claude.com/docs/en/build-with-claude/effort] · Fable 5.2 *"The API default is `high`. Start there, because most of the gain in capability is already present at `high`."* [verified: https://platform.claude.com/docs/en/models/fable-5-2/whats-new-fable-5-2] · *"Fable 5.2, Opus 5.5, Sonnet 5.5, and Haiku 5.5 default to `medium`"* [verified: https://code.claude.com/docs/en/model-config]. *"Claude Opus 5.5 at `medium` matches or exceeds Claude Opus 5 at `high` on coding and knowledge-work evaluations"* · *"Reserve `xhigh` and `max` for work where you've measured a quality gain."* [verified: https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/prompting-claude-opus-5-5#calibrate-effort]. `xhigh` 의 전형 용도는 *"Long-running agentic and coding tasks (over 30 minutes) with token budgets in the millions"*, `max` 는 *"Absolute maximum capability with no constraints on token spending."* [verified: https://platform.claude.com/docs/en/build-with-claude/effort]. ⇒ fz 현행 운영점(워커 effort = Lead 세션 effort, 기본 `xhigh`)은 Opus 5.5 워커 기준 공식 출발점(`medium`)보다 두 단계 위다. 이 문서는 하향을 권고하지 않는다 — 값은 2026-10-19 사용자 결정이다(`modules/mode-gate.md` § effort).

---

## 5.5 자기진화 하네스와 회귀 게이트 (2026-07 추가)

> 2026 상반기 서베이 최대 클러스터(T2). "하네스를 손으로 만드는 정적 산출물이 아니라, 실행 트레이스로부터 스스로 진단·수정·진화하는 대상으로 보는 계열." [외부: harness-paper §4-B, arXiv 2606.09498 외 — 원 논문 미대조]

**계보**: Self-Harness(인간 개입 없는 자기 하네스 개선 baseline) → APEX(하네스+행동원칙+워크플로 토폴로지 3층 공진화) → HarnessX(조립 가능한 하네스 파운드리). 진화 신호원이 프롬프트 단일축에서 하네스·원칙·토폴로지·가중치의 다축으로 확장 중.

**핵심 규율 3개** (fz는 이미 fz-skill/fz-memory/Lesson Intake로 부분 자기수정 수행 — 수동 검토 기반이라 아래 가드레일과 이미 정합):

1. **회귀 게이트 / falsification 통과분만 수용**: 자기수정 제안은 회귀 테스트·반증 게이트를 통과한 것만 채택 — "3단계 루프: Weakness Mining → Harness Proposal(다양하되 최소의 수정 생성) → Proposal Validation(회귀 테스트 통과분만 수용)." [arxiv preprint, 2026-06, v3 — Self-Harness 2606.09498 abstract 원문 일치, 2026-11-01 대조(C-35) · 이전 "harness-paper §4-B 경유·원 논문 미대조" 단서 해제] / "자기진화가 요행·거짓 설명을 정책으로 굳히지 않도록 held-out acceptance gate·variance-aware credit·insight falsification·structural dedup을 도입." [arxiv preprint, 2026-06, v1 — QueenBee 2606.27492 abstract 원문 일치, 2026-11-01 대조(C-35) · 이전 "harness-paper §4-B 경유·원 논문 미대조" 단서 해제]
2. **self-preference 단독 채택 금지**: 검증셋 없는 self-preference/self-consistency 신호만으로 스킬·메모리 변경을 확정하지 않는다 — 외부 채점(fz-gpt 교차검증)을 병행.
3. **잦은 갱신 균형추 (SEAGym)**: "잦은 업데이트가 held-out 개선에 실패하거나 유용한 중간 스냅샷이 나중에 붕괴할 수 있음." [arxiv preprint, 2026-06, v1 — SEAGym 2606.17546 abstract 원문 일치, 2026-11-01 대조(C-35) · 이전 "harness-paper §4-B 경유·원 논문 미대조" 단서 해제] → fz의 candidate 유지 규율(즉시 active 승격 안 함)·Lesson Intake evidence 카운팅·메모리 GC가 이미 이 붕괴 방어와 정합 — **현행 유지가 정답**(재설계 유발 금지).

> **경계**: 본 절은 "프레임+가드레일" 서술이지 완전자동 self-evolution 이식 제안이 아니다(fz는 "임의 판단 금지·AskUserQuestion" 규율 유지). falsification의 일반 이론은 서베이가 미해결로 남긴 과제 — "'요행을 정책으로 굳히지 않는' falsification 게이트의 일반 이론이 필요." [외부: harness-paper §6 미해결과제3 — 원 논문 미대조]. fz의 부분 자기수정을 "이 문제 해결"로 격상 금지.

---

## 5.6 게이트의 게이트 — 새 결정론 검사를 믿기 전에 (F-039 · F-317)

새 결정론 검사(lint · self-test 셀 · 원장 CHECK)는 통과하는 순간 신뢰를 얻는다. 그 신뢰가 맞는지는 따로 재야 한다.

**개별 제거 probe** — 검사를 추가할 때 회귀 fixture 와 함께 방어선을 **하나씩** 지운 결과를 남긴다. 형식은 "N종 추가 · N종 개별 관측"이다. 통합 주입은 총계만 보여 "N종 중 M종만 관측된다"를 숨긴다. 비용은 방어선 수 × self-test 1회다. 판정은 아래 표대로 한다.

| 방어선 하나를 지운 결과 | 판정 |
|---|---|
| 예측한 fixture 가 FAIL | 유효 검출 |
| **다른** fixture 가 FAIL | 유효 검출 — 예측이 빗나간 것이지 미검출이 아니다 |
| self-test 가 완주하지 못함(크래시) | 유효 검출. 단 assert 로 바꾸는 편이 낫다 |
| 전부 통과 + 요약 줄 정상 인쇄 | **헛돌이** — 그 fixture 는 아무것도 고정하지 않는다 |

⛔ "FAIL 문자열 유무"만으로 판정하면 크래시를 헛돌이로 오독한다.

**측정 도구는 긴 측정 전에 이종 모델 적대 검토를 1회 받는다** — A/B 판정기 · 수집기처럼 몇 시간짜리 측정의 결론을 내는 도구는 self-test 가 green 이어도 fail-open 을 품는다(F-317: self-test 16/16 · 통합 9/9 green 인 판정기에서 GPT 적대 검토가 fail-open 21건을 잡았다). 검토 지적은 **문장 단위가 아니라 불변식 단위**로 반영한다 — 불변식(예: "진성 = 코드로 확인된 결함")을 먼저 쓰고 그 우회로를 다 막는다. 불변식마다 **증거 부재 = 위반**을 같이 쓴다 — "증거가 있으면 대조"는 증거를 안 주면 검사가 빠지는 fail-open 이다.

이 순서는 원장 칸 `INSTRUMENT_REVIEW: <검토 파일> before <첫 측정 산출 glob>` 이 기계로 지킨다 — 검토가 첫 측정보다 늦거나 없으면 그 게이트는 FAIL 이고, `A/B` 게이트는 이 칸 없이 확정되지 않는다(F-779 · `modules/gates.md`).

**계약이 오라클보다 넓으면 라운드는 수렴하지 않는다** — 보편 계약을 fixture 로 재는 적대 라운드는 띄우기 **전에** 경계 표를 계약 항목과 나란히 대조한다: `python3 scripts/check_adversarial_record.py --boundary <경계 TSV> --contract <프롬프트> --run-id <ID> --pre <JSONL> [--root · --cell-out · --removal]`. 통과해야 띄우고, 라운드 기록의 `runId` 에 같은 값을 적는다 — `--policy dispositioned` 판정이 같은 실행 ID · 같은 계약의 사전 출력이 라운드 출력보다 앞인지 본다 (F-582)

값싼 검출 9항(테스트가 자기 이름의 축을 보는가)은 `guides/skill-testing.md` § 5 에 있다.

---

## 6. Anti-Patterns (하지 말아야 할 것)

### Anti-Pattern 1: 과도한 구조화 (Over-Engineering)

```
증상: 모든 작업에 3-Agent + Sprint + Evaluator 적용
결과: Multi-candidate search처럼 오버헤드가 성능 저하 (-2.4%)
대응: 원칙 1 — 단순한 것부터. 모델이 혼자 못 할 때만 구조 추가

진단 질문: "이 컴포넌트를 제거하면 성능이 떨어지는가?"
  → YES → 유지 (load-bearing)
  → NO → 제거
```

> **비단조성 보강** (2026-07 추가 · ⚠️ 2026-09-06 정정 — 출처 등급): "어설픈 하네스는 오히려 해롭다"는 실증도 있다 — *"A non-monotonic phenomenon - minimal-shell TSR < model-only TSR - is observed in two models."*(어설픈 하네스가 model-only보다 낮다) [verified: arxiv.org/abs/2605.12129 — abstract 대조 2026-09-06, 이전 "harness-paper 서베이 경유·원 논문 미대조" 단서 해제]. 단 2-3B 소형모델(Gemma4 E2B·Qwen3.5:2B·LLaMA 3.2 3B, 24 tasks) 실증이라 Claude(sonnet/opus) 계열 일반화는 [미검증: 모델 스케일 차이] — 반증 가능 가설로만.

> **반대 방향 병기** (2026-09-06 추가): 같은 축을 프론티어 백엔드에서 잰 결과는 "하네스가 해로워진다"가 아니라 "하네스에 덜 민감해진다"다 — Harness-Bench(8 백엔드 × 6 하네스 × 106 tasks × 5,194 trajectories): *"stronger model backends tend to achieve higher mean scores while exhibiting lower cross-harness variance. This pattern suggests that stronger models may be more tolerant of differences in prompting, tool interfaces, state management, and recovery behavior."* [arxiv preprint, 2026-05, v1 본문 §4.2 — 2026-11-01 재대조]. 같은 논문이 하네스 간 **23.8pt 격차**(NanoBot 76.2 ↔ OpenClaw 52.4, 동일 태스크·백엔드 풀)도 보고하므로 **하네스 무용론의 근거가 아니다**. ⇒ AP1의 진단 질문("이 컴포넌트를 제거하면 성능이 떨어지는가")은 그대로 유효하고, 강한 백엔드에서 답이 NO 쪽으로 기울 뿐이다 — 질문을 없애라는 뜻이 아니라 **더 자주 물으라는 뜻**이다. ⚠️ 2026-11-01 정정(M5): 위 인용과 23.8pt 격차는 abstract 가 아니라 **v1 본문 §4.2** 에만 있다(이전 태그의 "abstract 대조 2026-09-06" 은 사실과 달랐다). 현행 v2 에는 "52.4"·"more tolerant" 가 없고 표가 바뀌었다 — v2 가 같은 결론을 다른 말로 내는지는 [미검증: 원문 재대조 필요 — U-20].

### Anti-Pattern 2: 자기 평가 의존

```
증상: Generator에게 "잘했는지 자체 평가해봐" 요청
결과: "모든 기능이 완벽하게 작동합니다" (실제로 깨져있음)
대응: 원칙 4 — Generator≠Evaluator 분리

예외: 자기 검증이 유효한 경우
  - 빌드 성공/실패 (객관적 판단)
  - 테스트 통과/실패 (도구 기반)
  - 린트 경고 존재 (자동 검출)
  → 주관적 판단(디자인 품질, 코드 품질)에서만 분리 필수
```

### Anti-Pattern 3: Compaction만으로 장기 세션 운영

```
증상: 50+ 턴을 Compaction만으로 유지
결과: 초기 결정의 근거 손실, 컨텍스트 불안, 조기 마무리
대응: Context Reset + 핸드오프 아티팩트

예외: Opus 4.6+ 1M context는 Compaction 충분 [verified: Anthropic 2026.03 재검토 포스트]. Opus 4.8 동등 [verified: anthropic.com/news/claude-opus-4-8].
     (이력 — 2026-05 당시 기준. 현행 4종은 모두 1M 컨텍스트 [verified: https://platform.claude.com/docs/en/models/overview].
     "Compaction 충분" 판정은 현행 모델로 다시 확인하지 않았다 — Fable 5.1 의 늦은 compaction 실험은 §5 원칙 2 블록)
     tokenizer 1.00-1.35x 증가 [미검증: Korean tokenizer 실측 부재] — L1/L2 크기 영향 자체 측정 필요.

⚠️ 예외의 범위 (2026-07 추가): 위 "충분"은 *작업 일관성* 축에 한정. 압축이 *거버넌스 제약*(⛔ 규칙)을
     조용히 삭제하는 별도 실패축(Governance Decay)은 윈도우 크기와 무관하다 — §3 기둥3 서브시스템 7 참조.
     [arxiv preprint, 2026-06, v2 — 2606.22528 abstract 원문 일치, 2026-11-01 대조(C-35) · 이전 "harness-paper §4-C 경유·원 논문 미대조" 단서 해제]
```

### Anti-Pattern 4: 모든 액션에 승인 요청

```
증상: read_file, git status에도 승인 요청
결과: 사용자 피로 → 무의식적 "승인" 클릭 → 위험한 명령도 그냥 통과
대응: Semi-Auto 승인 (안전한 패턴 자동 허용) + 고레버리지 지점에만 수동

규칙: "승인 피로는 안전의 적이다. 적게 물을수록 진지하게 답한다."
```

### Anti-Pattern 5: 하네스 고정 (Model-Agnostic Harness)

```
증상: 모델이 바뀌어도 동일 하네스 유지
결과: 새 모델 능력 활용 못함, 불필요한 오버헤드 유지
대응: 원칙 2 — 새 모델마다 하네스 재검토

Anthropic 실제 사례:
  Sonnet 4.5: Sprint 분해 필수 → Opus 4.6: Sprint 제거 (2025-11)
  Opus 4.8 (2026-05-28 GA): effort 기본 high + 자기 코드 결함 ~4x↓ + tool-calling 효율↑ [verified: anthropic.com/news/claude-opus-4-8]
  Fable 5 (2026-06-09 GA): 이전 모델용 절차 지시가 품질 저하 요인으로 공식화 ("often too prescriptive... can degrade output quality") + 검증 리마인더 축소 권고 [verified: platform.claude.com/docs/en/build-with-claude/prompt-engineering/prompting-claude-fable-5]
  Fable 5.1 (2026-09 GA): Fable 5 프롬프트 무변경 호환("should perform well on Claude Fable 5.1 without changes")이나 effort는 재sweep 대상("effort level names don't correspond to the same amount of thinking across models") + 캐시 읽기 $0.25/MTok(1/4)로 "일찍 compact" 전제가 뒤집힘 + 진행보고 억제 문구("hold all findings for the final response")는 제거 대상 [verified: platform.claude.com/docs/en/models/fable-5-1/whats-new-fable-5-1 + platform.claude.com/docs/en/build-with-claude/prompt-engineering/prompting-claude-fable-5-1]
  Opus 5.5 (현행 worker default): effort 기본 `medium` — "Claude Opus 5.5 at `medium` matches or exceeds Claude Opus 5 at `high`" + xhigh·max 는 측정된 이득이 있을 때만("Reserve `xhigh` and `max` for work where you've measured a quality gain.") [verified: https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/prompting-claude-opus-5-5#calibrate-effort]
  이렇게 제거/추가된 컴포넌트가 "모델이 성장한 증거"
```

### Anti-Pattern 6: 채점 기준 없는 평가

```
증상: Evaluator에게 "이 코드가 좋은지 평가해" (기준 없음)
결과: 매번 다른 기준으로 평가 → 일관성 없음
대응: 명시적 채점 기준 + 가중치 + few-shot 예시

BAD:  "이 디자인을 평가하세요"
GOOD: "Design Quality(40%), Originality(30%), Craft(20%), Functionality(10%)로 평가하세요.
       A: 박물관 수준, B: 전문 에이전시, C: 보통, D: 초보, F: 미완성"
```

---

## 7. 실전 구현 체크리스트

### 처음 하네스를 만들 때 (6단계)

```
Step 1: 범위 정의
  □ 에이전트가 할 수 있는 것 / 할 수 없는 것 명시
  □ 접근 가능한 도구 목록
  □ 금지 행동 목록

Step 2: 설정 파일 생성
  □ CLAUDE.md / AGENTS.md 작성 (프로젝트 규칙)
  □ 아키텍처 패턴 + 코딩 컨벤션 문서화
  □ 디렉토리 구조 가이드

Step 3: 피드백 루프 수립
  □ 최소 루프: 구현 → 빌드/테스트 → 수정
  □ 중급 루프: 구현 → 빌드 → 리뷰 → 수정
  □ 고급 루프: 계획 → 구현 → 빌드 → 리뷰 → 검증 → 수정

Step 4: 가드레일 추가
  □ 파괴적 명령 차단 (rm -rf, force push)
  □ 보호 파일 경고 (.env, credentials)
  □ 범위 외 변경 감지
  □ 린트/타입 체크 강제
  □ 자기수정(스킬/메모리) 반영 전 회귀 게이트 통과 확인 (§5.5)

Step 5: 관찰 장치 설치
  □ 에이전트 액션 로깅
  □ 토큰 사용 추적
  □ Gate 통과/실패 기록

Step 6: 인간 개입 지점 설계
  □ 파이프라인 승인 (시작 전)
  □ 파괴적 변경 승인
  □ Gate 실패 시 결정
  □ 비용 임계값 경고
```

### 하네스 스트레스 테스트 질문

```
Q1: 이 컴포넌트를 제거하면 성능이 떨어지는가? (load-bearing 테스트)
Q2: 현재 모델이 혼자서 이 작업을 안정적으로 할 수 있는가? (모델 의존성)
Q3: 이 구조가 경로를 좁히는가, 넓히는가? (효율성)
Q4: 사용자 승인 지점이 너무 많지 않은가? (승인 피로)
Q5: 장기 세션(50+ 턴)에서도 컨텍스트가 유지되는가? (내구성)
Q6: 에이전트가 실패했을 때 복구 경로가 있는가? (회복력)
```

---

## 8. Multi-Agent 통신 패턴 (상세)

### 패턴 비교표

| 측면 | 파일 기반 (Anthropic) | P2P SendMessage (fz 이력 — TEAM 일몰, 아래 사료 절) | Contract 기반 (NLAH) |
|------|---------------------|---------------------|---------------------|
| **지연** | 높음 (파일 I/O) | 낮음 (메모리) | 중간 |
| **실시간 대화** | 불가 | 가능 | 불가 |
| **디버깅** | 쉬움 (파일 검사) | 어려움 (로그 필요) | 쉬움 (계약 검증) |
| **이식성** | 높음 (파일 시스템) | 낮음 (프레임워크 종속) | 높음 (자연어) |
| **형식 검증** | 없음 | 없음 | 있음 (계약 충족) |
| **적합한 경우** | 비동기 장기 작업 | 실시간 협업 | 학술/이식 |

> fz 현행 = 결정적 Workflow 스크립트(`workflows/*.js`)가 `agent()` 반환 JSON(스키마)으로 단계 사이를 잇는다. 위 표의 P2P 열은 비교용 이력이다 — `guides/skill-authoring.md` §12.

### 파일 기반 통신의 구체적 구현 (Anthropic)

```
통신 프로토콜:
  1. 에이전트 A가 output.md 작성
  2. 오케스트레이터가 에이전트 B 시작 시 output.md 경로 전달
  3. 에이전트 B가 output.md 읽기 → 작업 → response.md 작성
  4. 오케스트레이터가 에이전트 A에게 response.md 전달

장점:
  - 에이전트 간 직접 의존성 없음 (느슨한 결합)
  - 각 에이전트를 독립적으로 교체/업그레이드 가능
  - 통신 내용이 파일로 남아 감사 가능

단점:
  - 실시간 질문/답변 불가 ("이 방향 맞나요?" → 대기 → 응답 → 대기)
  - 파일 형식 규약이 암묵적 (스키마 없음)
```

### P2P SendMessage의 구체적 구현 (fz 생태계 — ⛔ 2026-07 이전 사료)

⛔ **지금 이렇게 하지 않는다.** Wave 1~4 에서 이 메커니즘은 결정적 Workflow 스크립트
(`workflows/*.js`)로 전부 대체됐고 P2P `SendMessage` 배선은 남아 있지 않다. 아래는 위의
파일 기반 구현과 **나란히 비교하기 위한 설계 기록**이지 실행 절차가 아니다 — 현행 절차는
`guides/skill-authoring.md` §12 다.

```
통신 프로토콜(당시):
  1. TeamCreate("code-feature") → 에이전트 N명 스폰
  2. 각 에이전트에게 피어 목록 + 통신 규칙 전달
  3. impl-correctness: "UseCase에서 두 Repo 조합, Workflow로 빼야 할까요?"
     → SendMessage(review-arch, 질문)
  4. review-arch: "네, Workflow 맞습니다. 기존 패턴: {참고}"
     → SendMessage(impl-correctness, 답변)
  5. 합의 → 양쪽 SendMessage(team-lead, "Step N 완료")

장점:
  - 구현 중간에 아키텍처 질문 즉시 해결
  - "다 만들고 뒤집기"가 아닌 "만들면서 확인"

단점:
  - idle 종료 위험 (에이전트가 오래 대기하면 종료됨)
  - Lead가 중계해야 하는 경우 병목
```

### 멀티에이전트의 근본 한계 (2026-07 추가)

에이전트/통신을 늘리는 것이 항상 이득은 아니다 — 두 근본 병목:

- **정보병목 (C_min)**: "정보이론적 상한: 제약 그래프 분할로 생기는 정보 병목(minimum cut cost C_min)에 따라 MAS 성공확률이 지수적으로 감쇠. C_min이 높으면 에이전트/통신을 늘리지 말고 태스크를 재구조화하라." [arxiv preprint, 2026-06, v1 — 2606.13733 abstract 원문 일치, 2026-11-01 대조(C-35) · 이전 "harness-paper §4-F 경유·원 논문 미대조" 단서 해제]
- **권한 병목**: "관리 병목은 지각이 아니라 권한 부여(어떤 모델도 workspace-permission precision 50% 미달), 비용과 관리 품질 decoupled(API 비용 100배 차이인데 점수는 4배 미만)." [arxiv preprint, 2026-06, v2 — ClawArena-Team 2606.31174 abstract 원문 일치, 2026-11-01 대조(C-35) · 이전 "harness-paper §4-F 경유·원 논문 미대조" 단서 해제]

→ fz 함의: 워커 수를 늘리기 전에 "정보병목이 큰가"를 먼저 본다(§10 역방향 게이트). C_min 정량 계산은 실무 불가 → `modules/complexity.md`의 coupling modifier로 정성 근사.

---

## 9. 비용-품질 트레이드오프

### Anthropic 실측 데이터

| 프로젝트 | Solo | Full Harness | 비용 배수 | 품질 차이 |
|----------|------|-------------|----------|----------|
| Retro Game Maker | $9 (20분) | $200 (6시간) | 22x | 동작 안 함 → 완전한 앱 |
| Browser DAW | — | $124.70 (3h50m) | — | 실제 작동하는 DAW |

**비용 구조 분석** (DAW 사례):

```
Planner:    $0.46 (0.4%)  — 스펙 확장은 저렴
Build R1:   $71.08 (57%)  — 초기 구현이 가장 비쌈
QA:         $10.39 (8%)   — 평가는 상대적으로 저렴
Build R2-3: $42.77 (34%)  — 피드백 반영은 초기 구현의 60%
```

> Evaluator 비용은 전체의 8%에 불과하지만 품질 향상 효과는 압도적.

### 비용 최적화 전략

| 전략 | 설명 | 예상 절감 |
|------|------|----------|
| **모델 라우팅** | 주요 추론은 Opus, 경량 작업은 Sonnet | 30-50% |
| **조건부 컴포넌트** | Evaluator는 모델이 혼자 못 할 때만 | 20-40% |
| **프롬프트 캐싱** | 시스템 프롬프트 고정 부분 캐싱 | 10-20% |
| **적응형 깊이** | 단순 작업 → SOLO, 복잡 → TEAM | 작업별 |
| **Early Exit** | 품질 충분 시 추가 반복 중단 | 10-30% |

> **비용↑ ≠ 관리품질↑** (2026-07 추가): 강한 모델(opus) 승격이 관리 품질을 자동 보장하지 않는다 — "비용과 관리 품질 decoupled(API 비용 100배 차이인데 점수는 4배 미만)." [arxiv preprint, 2026-06, v2 — ClawArena-Team 2606.31174 abstract 원문 일치, 2026-11-01 대조(C-35) · 이전 "harness-paper §4-F 경유·원 논문 미대조" 단서 해제]. 모델 라우팅으로 비용을 올려도 오케스트레이션(위임·권한부여) 설계가 병목이면 품질은 따라오지 않는다.

### ROI 판단 기준

```
하네스 비용이 정당화되는 경우:
  - Solo로 할 수 없는 작업 (multi-feature 앱)
  - 품질이 비즈니스 가치에 직접 영향 (고객 대면 앱)
  - 에이전트 실수 비용이 높은 환경 (프로덕션 배포)

하네스 비용이 과도한 경우:
  - 단순 수정 (한 파일 변경)
  - 탐색/분석 (코드 변경 없음)
  - 잘 알려진 패턴의 반복 작업
```

---

## 10. 적용 결정 프레임워크

### 결정 트리

```
단일 프롬프트로 해결?          → YES → 하네스 불필요
  ↓ NO
멀티턴 대화로 해결?            → YES → 기본 도구 루프 충분
  ↓ NO
세션 간 연속성 필요?            → YES → Initializer 패턴 (A)
  ↓
품질 검증 필요?                → YES → Generator≠Evaluator (B)
  ↓
실시간 에이전트 협업 필요?      → YES → P2P 통신 (이력 — fz 는 TEAM 일몰 뒤 쓰지 않는다. fz 현행 다단계 협업 = 결정적 Workflow, `guides/skill-authoring.md` §12)
  ↓
프로덕션 안전 필요?            → YES → TypeScript 가드레일 (C)
  ↓
학술/이식 필요?                → YES → NLAH (D)
```

### 역방향 게이트 — 에이전트를 늘리면 안 되는 조건 (2026-07 추가)

위 결정 트리는 복잡도가 오르면 멀티에이전트로 상승하는 단조 흐름이다. 역방향 게이트를 함께 본다:

- **정보병목 크면 재구조화 우선**: "C_min이 높으면 에이전트/통신을 늘리지 말고 태스크를 재구조화하라." [arxiv preprint, 2026-06, v1 — 2606.13733 abstract 원문 일치, 2026-11-01 대조(C-35) · 이전 "harness-paper §4-F 경유·원 논문 미대조" 단서 해제] (§8 근본 한계 참조).
- **오케스트레이션 프롬프팅 과신 금지**: "멀티에이전트 오케스트레이션 프롬프팅은 별개의 과소평가된 능력 … 평균 pass rate 14.9%." [외부: harness-paper §4-F, PerspectiveGap arXiv 2606.08878 — 원 논문 미대조]. 강한 코딩 모델이라도 "무엇을 워커에게 전달하는가"는 별도 취약점 — 워커 추가가 자동으로 품질을 올리지 않는다. ⚠️ 2026-11-01 정정(M7): 14.9% 는 v1 abstract 수치다(이력) [arxiv preprint, 2026-06, v1]. 현행 v2 abstract 는 *"average combined pass rate of only 17.2% (GPT-5.5 62.0%)"* 이고 *"Opus 4.8 shows a notable weakness in orchestration prompting despite its strong coding performance"* 를 덧붙인다 [arxiv preprint, 2026-06, v2]. 이전 "원 논문 미대조" 단서는 이 대조로 해소됐다.
- **C_min 정량 계산은 실무 불가** → `modules/complexity.md` coupling modifier로 정성 근사(교체 아님, 기존 MAST 기반 fan-out 억제의 이론적 뒷받침).

### 모델 세대별 하네스 조정

| 모델 세대 | 필요한 하네스 | 불필요해진 하네스 |
|-----------|-------------|-----------------|
| Sonnet 4.5 | Context Reset 필수, Sprint 분해 필수, Evaluator 필수 | — |
| Opus 4.6 | Context Reset 선택, Compaction 충분, Evaluator 조건부 | Sprint 분해, 스프린트별 평가 |
| **Opus 4.8 (2026-05-28 GA — 이력, 현재 legacy)** | effort 기본 **high** (xhigh/max는 더 어려운 작업용), 1M Compaction 충분, tool-calling 효율↑(fewer steps·required-call skip↓), 단일 세션 수백 parallel subagents 지원 [verified: anthropic.com/news/claude-opus-4-8] | Evaluator 조건부 — 자기 코드 결함 통과 ~4x↓(self-eval 개선)이나 *이종 blind-spot*은 여전히 cross-model 필요 [verified: 동] |
| **Fable 5 (2026-06-09 GA, 옵트인 최상위 — 이력, 현재 legacy)** | effort 기본 **high** (xhigh=capability-sensitive, low도 이전 모델 xhigh 상회 가능), thinking 상시 활성(끄기 불가), async parallel subagents 공식 권장, fresh-context verifier > self-critique, 단일 turn 수 분·자율 런 수 시간 전제의 타임아웃/진행표시 설계 [verified: platform.claude.com/docs/en/build-with-claude/prompt-engineering/prompting-claude-fable-5 + code.claude.com/docs/en/model-config] | step-by-step 절차 지시("often too prescriptive... can degrade output quality" — 단 Gate 가드레일 제거는 A/B 후 결정), 검증 리마인더("verifies its own work with less prompting"). 안전 분류기 refusal 시 Opus 자동 폴백 주의. 상세: `guides/model-guide.md` |
| **Opus 5 (2026-07-24 GA — 2026-09-22 까지 worker default — 지침은 5.5 가 상속 · 현재 legacy)** | **위임 캡**(모델이 subagent를 과다 스폰 — 하네스측 `MAX_CONCURRENT_SUBAGENTS`=20·`MAX_SUBAGENT_SPAWN_DEPTH`=3 + 프롬프트측 제약 병행. ⛔ 세션 생애 `MAX_SUBAGENTS_PER_SESSION`=200은 **v2.1.224에서 제거**), **길이 통제 프롬프트**(응답·산출물 장문화, effort로는 안 줄어듦), **스코프 제약**(요청 외 단계 추가 경향), `max_tokens` 재점검(thinking 기본 ON → thinking+응답 합산 하드캡) [verified: platform.claude.com/docs/en/build-with-claude/prompt-engineering/prompting-claude-opus-5 + code.claude.com/docs/en/changelog v2.1.219] · ⚠️ 2026-11-01 보강: 20·3 은 **Agent 도구 서브에이전트 풀** 상한이고(세션 총량 무제한) *"Agents that other features run, such as workflow agents and agent team teammates, follow their own limits instead."* [verified: https://code.claude.com/docs/en/sub-agents] — Workflow 에이전트 풀은 따로 동시 16(env 로 1~256) · 실행당 1,000 · `parallel()` 4,096 항목 [verified: https://code.claude.com/docs/en/workflows] | **검증 지시·검증 스캐폴딩** — 자체검증 내장, *"removing them reduces wasted tokens with no loss in quality"*. 하네스도 같은 방향으로 이동(v2.1.215 `/verify`·`/code-review` 자동 실행 중단). ⚠️ *외부 oracle·이종 교차검증은 존치* — 제거 대상은 **자기재확인 지시**뿐 |
| **Opus 5.5 (2026-09-22 GA — 현행 worker default(생산). 단순 작업은 Sonnet 5.5 — `sonnet` alias. 2026-09-25 당시 표기 "Sonnet 5" 는 이력)** | **effort 기본 `medium`**(Opus 5 는 `high`) + 같은 effort 에서 사고량 증가 → 공식은 fresh sweep 권고 · fz 는 `xhigh` 유지(사용자 결정 2026-09-25 — 이력. 2026-10-19 부터 워커 effort = Lead 세션 effort, `modules/mode-gate.md` § effort) [verified: whats-new-opus-5-5] · **thinking 끄기 불가**(`disabled`·manual budget → 400) · **forced `tool_choice` 400**(`auto` + strict tool use 로 대체) · 도구 호출 사이 진행 텍스트가 **progress-update `thinking` 블록**(기본 `display: "omitted"` 에서 스트림이 조용해짐) [verified: whats-new-opus-5-5] · **premature stopping** — 자동 continuation 은 같은 작업에 2~3회 상한 · **elapsed 시간 신호**(매 메시지 끝 경과 시간 1줄) [verified: prompting-claude-opus-5-5]. Opus 5 행의 지침(위임 캡 등)은 *"the patterns in Prompting Claude Opus 5 remain a reasonable starting point"* 로 상속 · 현행 4종 = Fable 5.2 · Opus 5.5 · Sonnet 5.5 · Haiku 5.5 [verified: https://platform.claude.com/docs/en/models/overview 2026-11-16] (Sonnet 5 · Opus 5 · Fable 5 · Opus 4.8 은 legacy, 여전히 사용 가능 — 2026-11-01 대조) [verified: https://platform.claude.com/docs/en/models/overview] · fz 단순 워커의 `sonnet` alias 는 Claude Code 2.1.284 부터 Sonnet 5.5 로 해석된다(Anthropic API 공급자 기준 — *"now the default Sonnet model on the Anthropic API"*) [verified: https://github.com/anthropics/claude-code/blob/main/CHANGELOG.md] |
| **Fable 5.2 (2026-11-09 출시 — 현행 Lead. fz 는 `fable` alias 로 쓴다 — Claude Code v2.1.321 부터 Fable 5.2 로 해석, Claude apps gateway 세션 제외)** | **effort** — API 기본 `high`(*"Start there, because most of the gain in capability is already present at `high`."*) · Claude Code 모델 기본 `medium`. fz Lead 세션 `xhigh` 는 운용 선택이다 [verified: platform.claude.com/docs/en/models/fable-5-2/whats-new-fable-5-2 + code.claude.com/docs/en/model-config] · **조기 턴 종료 대비** — *"This happens more often at `low` and `medium` effort."* · **이행 점검 다섯 자리**(위임 지시 줄 · 절대 규칙의 범위와 이유 · 생각 줄이기 지시 · `low`/`medium` 의 조기 턴 종료 · 글쓰기 스타일 규칙 — 지울지는 자리마다 측정 뒤, `guides/model-guide.md` § Fable 5.2 이행 점검) [verified: platform.claude.com/docs/en/build-with-claude/prompt-engineering/prompting-claude-fable-5-2] | **생각 줄이기 지시** — *"On Claude Fable 5.2, this addition doesn’t stop the model from thinking at `medium` and above. Remove such lines and lower the effort level"* [verified: platform.claude.com/docs/en/build-with-claude/prompt-engineering/prompting-claude-fable-5-2] |
| **Fable 5.1 (2026-09 GA — 이전 Lead)** | **effort 재sweep**(공식 default `high`. *"Re-run the sweep even if you already ran one on Claude Fable 5: effort level names don't correspond to the same amount of thinking across models"*), **늦은 compaction 실험**(캐시 읽기 $0.25/MTok = Fable 5 $1의 1/4 → *"compacting early to save cost may no longer be the right cost-intelligence tradeoff on Claude Fable 5.1, so experiment with later compaction points"*), **비차단 Lead**(*"letting the lead continue while subagents run lowers average time to completion at similar quality, token usage, and cost"* — 단 *"The model still often chooses to wait"*), **폴백 대상 확인**(허용 대상 = Opus 4.8 · Opus 5 — 2026-11-01 재확인: *"The permitted fallback targets for Claude Fable 5.1 are Claude Opus 4.8 and Claude Opus 5."*), **breaking 3 대비**(forced tool use `tool_choice` 400 · 이전 모델은 5.1 thinking block 못 읽음 · thinking block 앞 턴 편집 시 무효화 — Claude Code는 prefix를 보존해 줌) [verified: platform.claude.com/docs/en/models/fable-5-1/whats-new-fable-5-1 + platform.claude.com/docs/en/build-with-claude/prompt-engineering/prompting-claude-fable-5-1 + platform.claude.com/docs/en/about-claude/pricing] | **진행보고 억제 문구** — *"system prompt lines such as 'hold all findings for the final response'. Remove lines like that before adding anything"*(5.1은 기본적으로 중간 업데이트를 덜 쓴다). **배칭 nudge 추가** — ⛔ Claude Code가 turn-scoped 시스템 메시지로 **이미 주입**하므로 fz가 또 넣으면 중복 주입, **추가 금지**. ⚠️ **2026-09-06 정정**: "fable 1 ≈ opus 2 비용"은 **캐시 읽기에서 성립하지 않는다** — 2배인 것은 **출력·캐시 쓰기 단가**이고($50/$20 vs $25/$10), 캐시 읽기가 지배하는 실사용 세션을 재가격하면 **+9%**에 그친다(fz 실측 2026-09-06). 동시 상한의 실제 근거는 비용이 아니라 **호출당 지연 +49%**(중앙값 10.5s → 15.6s, fz 실측 2026-09-06)와 출력 단가다. (이력 — 위 단가 비교는 Opus 5 기준이다. 현행 Opus 5.5($4/$20, 캐시 읽기 $0.20) 기준이면 Fable 5.1 은 입력·출력 2.5배, 캐시 읽기 1.25배다 [verified: https://platform.claude.com/docs/en/about-claude/pricing]. +9%·+49% 는 Opus 5.5 로 재측정하지 않았다) |
| 미래 모델 | ? | Evaluator? 컨텍스트 관리? |

> **4.8 새 기능 → fz 적용** [verified: anthropic.com/news/claude-opus-4-8] (이력 — Opus 4.8 당시 적용 기록, 현재 Opus 4.8 은 legacy):
> - **effort 기본 high** (xhigh/max는 더 어려운 작업). fz는 못 낮추는 *세션* effort에 게이팅 걸지 않음 (§5 원칙 7 운영점).
> - **자기 코드 결함 통과 ~4x↓** → fz-review: self-eval 개선분 인정, cross-model(GPT)은 *이종 blind-spot* 보완으로 재포지션 (과대확신 방어가 주목적 아님).
> - **tool-calling 효율↑ (fewer steps·required-call skip↓)** → 강제 tool 호출 게이트 완화 가능. 단 breadth fan-out엔 명시 기준 유지.
> - **단일 세션 수백 parallel subagents 지원** → breadth/read-heavy 작업의 대규모 fan-out 공식 지지 (`modules/complexity.md` parallelizable modifier 정합).

> **Opus 5 (2026-07-24) → fz 적용** [verified: prompting-claude-opus-5 · whats-new-opus-5 · effort · code.claude.com/docs/en/changelog]:
> - ⛔ **검증 스캐폴딩 제거 방향** — 모델이 시키지 않아도 자기 작업을 검증한다. "final verification step 넣어라"/"subagent로 검증해라" 류 **프롬프트 지시**는 over-verification을 유발하므로 제거 대상. 하네스도 같은 판단(v2.1.215 `/verify`·`/code-review` 자동 실행 중단). **⚠️ 단 fz의 교차검증 스테이지**(plan `stage5-recheck`, review `stage3-counter`, peer-review `stage2` 교차)는 *다른 관점의 검증*이지 *자기재확인*이 아니다 — **일괄 제거 금지, 개별 판단**.
> - ⚠️ **위임 방향 역전** — 4.8은 subagent를 *덜* 쓰려 해서 유도가 필요했으나, Opus 5는 *과다* 위임한다. 4.8용으로 넣은 "더 위임하라" 문구가 있으면 **제거**하고 캡으로 대체. fz는 Workflow 스크립트가 fan-out을 결정적으로 제어하므로 영향이 제한적이나, `agent()` **내부**에서 Task/Agent 도구를 쓰는 경로가 있으면 캡 필요.
> - **effort 운용 전환** — 출발점 `xhigh`→**`high`(기본)**, `low`/`medium`이 비용·지연의 **1차 레버**. ⛔ 이전 모델 effort 값 재사용 금지 → **fresh sweep** 후 결정 (§5 원칙 7 운영점과 정합: 운영점은 측정으로 정한다). **⚠️ 2026-09-06 보강 (Fable 5.1)** — *"Re-run the sweep even if you already ran one on Claude Fable 5: effort level names don't correspond to the same amount of thinking across models."* [verified: platform.claude.com/docs/en/build-with-claude/prompt-engineering/prompting-claude-fable-5-1] ⇒ 모델을 넘길 때 effort 상수를 그대로 옮기는 것은 근거가 아니다. 현재 fz 워크플로 워커 36콜은 전부 `xhigh`이고(fz 실측 2026-09-06 — 이력), 이는 **사용자가 유지를 택한 결정된 값**이다 — 공식 default가 `high`라는 사실은 하향 권고가 아니라 **fresh sweep의 출발점**이고, 변경 여부는 `modules/peer-review-tiers.md` § effort 배정 — 전 스테이지에 같은 effort (Lead 세션 effort) 이 규정한 짝 비교(`xhigh`/`high` 각 1회, critical·major 손실 0)로 측정한 뒤 사용자가 결정한다. **현행(2026-10-19 사용자 결정)**: 정적 43콜(2026-11-02 grep — `workflows/*.js` 8개의 `effort: EFFORT` 43건) 전부 워커 effort = Lead 세션 effort(읽지 못하면 워크플로 기본 `'xhigh'`) — `modules/mode-gate.md` § effort. 이 값은 위 "이전 모델 effort 값 재사용 금지 → fresh sweep" 규칙의 **사용자 결정 예외**다.
> - **`max_tokens` 재점검** — thinking 기본 ON이라 `max_tokens`가 thinking+응답 **합산** 하드캡. 4.8 기준으로 타이트하게 잡은 경로는 응답 절단 위험. `xhigh`/`max` 운용 시 64k 출발.
> - **길이는 프롬프트로** — 응답·산출물이 길어졌고 **effort로는 줄지 않는다**. 산출물 길이 계약이 필요한 스킬은 프롬프트에 명시.
> - **하네스 상수 변경** — nested subagent depth **1→3**, **동시** 스폰 캡 20, dynamic workflow 기본 medium(<15 agents — **v2.1.271 에서 <10 으로 하향**: *"lowered the medium size guideline from 15 to 10 agents"* [verified: code.claude.com/docs/en/changelog]). fz governance 상한(opus 동시 ≤3 — 정본 `guides/model-guide.md` §5)은 **동시 20보다 훨씬 보수적**이므로 상충 없음 — 단 문서상 두 층위를 구분해 기술할 것.
>   - ⛔ **v2.1.224(2026-08-07) 갱신**: **세션 생애 200 스폰 캡은 제거**됐다 — *"Removed the 200-subagent-per-session spawn cap; long-running sessions no longer refuse new agents (**concurrency and depth limits still apply**)"*. 즉 남은 하네스 상한은 **동시 20 + depth 3**뿐이다(Agent 도구 풀 기준 — Workflow 에이전트는 별도 풀, 위 표 Opus 5 행의 2026-11-01 보강). fz는 동시 ≤3(opus)이라 여전히 훨씬 보수적이므로 **거버넌스 재설계는 불필요**하고, 장기 세션에서 누적 스폰이 거부되던 제약만 사라졌다.

> "하네스 설계자의 일은 '다음 신기한 조합을 계속 찾는 것'이다." — Anthropic

---

## 11. 측정 지표 (Metrics)

### 하네스 효과 측정

신호마다 출처와 그 신호를 쓰는 결정이 있어야 한다. 쓰는 결정이 없는 신호는 이 표에 두지 않는다. 기준선이 '첫 리포트' 인 행은 계측을 막 이었다는 뜻이다 — 재검토일에 그 수치로 유지 · 수정 · 제거를 정한다.

| 신호 | 출처 | 쓰는 결정 | 기준선 | 재검토 |
|---|---|---|---|---|
| 질문 유형별 수와 대기 | 세션 기록의 질문 호출과 답(`fz_telemetry_report.py`) | 저장 질문 정책 · 모드 질문 규칙의 준수 | 질문 대기는 활성 시간의 1.6%(2026-12 감사) | 2027-01-31 |
| 일의 크기(단계 수 · 승인 파일 수) | 실행 기록 `plan_steps` · `plan_files`(`run_metrics.py`) | 모드 게이트 임계 | 첫 리포트 | 2027-01-31 |
| 첫 시도 통과율 | 원장 옆 게이트 사건 기록(`gate_check.py`) | 정지 규칙 전환의 사후 판정 | 첫 리포트 | 2027-01-31 |
| 강등 수 · 포기 수 | 원장 옆 사건 기록 · 원장의 `ABANDON:` | 같음 | 첫 리포트 | 2027-01-31 |
| 후속 수정 근사 | 실행 기록(같은 작업 폴더에서 완료 뒤 14일 안의 수정 · 구현 실행) | 같음 | 첫 리포트 · 되돌림은 재지 않는다 | 2027-01-31 |
| 게이트 기록 덮임 | 실행 기록 `gate_issues` | 게이트 유지와 중립 판정(10회 기준) | 리뷰 계열 76행 중 18행(2026-12 감사) | 2027-01-31 |
| 심볼 도구 호출과 차이율 | 세션 기록 · 종료 훅 훑기 기록 · 영향 스캔 대조 표 | 스킬의 심볼 도구 우선 지시문 유지 · 언어별 축소 · 제거 | 훑기 판정 14건 중 사용 확인 2건(2026-12 감사) | 2027-01-31 |
| 정지 질문 발동 | 세션 기록의 정지 질문 머리표 | 축소 규칙의 유지 · 정지 규칙 전환 | 첫 리포트 | 2027-01-31 |
| 모델 행동 층 점수 | 플러그인 유무 대조 eval · 실패 과제 재실행 항목 | 절차를 덜어낼 스킬 선정 · 세대 교체 때 재측정 | 측정 전 | 2027-01-31 |
| 비용(공식 단가 × usage) | `fz_telemetry_report.py` 의 비용 추정 | 모델 · effort 배정 | 리포트마다 | 세대 교체 때 |
| GPT 교차 검증의 단독 발견 대 공통 발견 | 실행 기록 `findings` | GPT 단계 유지 | 단독 352 대 공통 37(2026-12 감사) | 2027-01-31 |
| 변경 묶음 줄 상한(600줄) | `workflows/code-pair.js` `SPLIT_THRESHOLD` 와 그 실측 근거 | 상한 유지 · 조정 | 한 세대 전 실측 | 세대 교체 때 |

> 2026-12-09: 계측이 배선되지 않은 옛 지표 일곱(Task Completion · Iteration Count · Cost per Feature · Evaluator Agreement · Gate Pass · Recovery · Context Utilization)을 이 표로 바꿨다. 그 가운데 지금 재는 것은 비용 한 줄이고 첫 시도 Gate 통과는 원장 사건 기록으로 새로 잰다. 나머지는 쓰는 판정이 없어 뺐다. fz 가 실제로 재는 지표는 세 스크립트에서 나온다 — `scripts/fz_wf_metrics.py`(Workflow 실행 1건의 stage별 소요 · wall · 크리티컬 패스 · 완결 턴 토큰 · advisor 호출/스톨), `scripts/fz_telemetry_report.py`(하네스 부하 · 비용 추정 · 응답 지연 · 위 표의 신호), `scripts/fz_stop_telemetry.py`(Stop 훅 — 턴 1건당 이벤트 1줄, 사용자가 `examples/hooks.json.example` 을 등록할 때만 기록). 실험별 임계는 `experiment-log.md` 에 사전등록한다.

### NLAH의 Module Ablation 방법론

```
방법: 하네스 모듈을 하나씩 제거하고 성능 변화를 측정

1. Full harness 기준선 측정 (N=125)
2. 모듈 A 제거 → 성능 측정 → 차이 = 모듈 A의 기여도
3. 모듈 B 제거 → 성능 측정 → 차이 = 모듈 B의 기여도
4. 기여도가 음수인 모듈 → 제거 후보

주의: 모듈 간 상호작용이 있어 개별 제거로는 결합 효과를 파악 못함
→ 보완: 2개씩 조합 제거하여 상호작용 효과 측정
```

---

## 12. fz 생태계와의 매핑

| 하네스 패턴 | fz 대응 | 상세 |
|-----------|---------|------|
| Initializer 패턴 | 티켓 폴더 + index.md | 세션 간 상태 영속화 |
| Three-Agent | /fz-plan → /fz-code → /fz-review | 파이프라인 체인 |
| Generator≠Evaluator | impl-correctness(생산) ↔ review-arch(평가 · full 모드는 impl-quality 병렬) | `workflows/code-pair.js` Workflow — stage1 impl → stage2 review (이력: TEAM Pair Programming) |
| 파일 기반 핸드오프 | context-artifacts.md + plan-final.md | 티켓 폴더 산출물 프로토콜 |
| Context Reset | compact 후 티켓 폴더 Read로 복원 | Essential Context 패턴 |
| Guardrail Rules | Gate 체크리스트 + cross-validation.md + 마찰 감지 | Gate 절차적 강제 |
| Feature List | RTM (Requirements Traceability Matrix) | Req-ID 추적 |
| Sprint Contract | Plan의 Anti-Pattern Constraints | 금지 패턴 + Grep 자동 검증 |
| Evaluator Tuning | 반성 기록 (1-10차) + 교훈 topic file | 실패에서 학습 |
| Implication Reasoning | lead-reasoning.md (2026.04 추가) | 표면→의미론 추론 |
| Cross-model Verification | fz-gpt (Claude + GPT; cross-provider 확장 비채택) | 이종 family blind spot 보완 |
| Lazy Tool Discovery | modules/ Progressive Disclosure Level 3 | 필요 시에만 로드 |
| System Reminders | modules/execution-modes.md + 마찰 감지 | Instruction fade-out 대응 |
| Defense-in-Depth | 4계층 활성: SKILL Gate + cross-validation + Workflow 교차 스테이지(이력: Team — TEAM 일몰) + GPT. **차단 Hook은 opt-in** — 플러그인이 스스로 등록하는 hook 은 `hooks/hooks.json` 의 Stop 항목 하나다(`gate_stop_hook.py --audit-only` — 워커 심볼 도구 사용을 세고 · 기록하고 · 알릴 뿐 막지 않는다 · `plugin.json`에 `hooks` 키 없음 — 기본 위치). 막는 실행체는 같은 `scripts/gate_stop_hook.py`(게이트 2차 계층, 계약 self-test 100케이스가 health-check 2.6에 배선), 템플릿은 `examples/hooks.json.example`, **차단 등록은 사용자가 `.claude/settings.json`으로 복사**한다(두 항목이 함께 있어도 훑기는 실행마다 한 번). `.githooks` commit-msg는 dev-time | 다중 검증 레이어 |

### Gap 분석 (NLAH 기반, 2026-04-14)

위 매핑에서 커버되지 않는 하네스 구성요소:

| NLAH 차원 | Gap ID | 내용 | 대응 |
|----------|--------|------|------|
| R (Roles) | G-R1 | SOLO에서 Generator≠Evaluator 무효화 | SOLO 결정론적 검증 삽입 (cross-validation.md § SOLO 모드) |
| S (Stage) | G-S1 | 외부 이벤트(PR 코멘트) 진입점 없음 | pr-comment-review 파이프라인 (pipelines.md #19) |
| F (Failure) | G-F1 | 추론 실패 자동 감지/복구 없음 | Runtime Claim Gate [관찰 모드] (cross-validation.md) |
| Σ (State) | G-Σ1 | 컨텍스트 비용 높음 (스킬 1회 ~5K 토큰) | 인프라 제약 — 현재 전략(모듈 분리 + 500줄 제한) 유지 |

### 6런타임책임 자기점검 격자 (2026-07 추가 — 참고 축, 권위 아님)

> 서베이 앵커는 2606.20683의 6런타임책임(observation·context·control·action·state·verification)이나 "표준 분류 어휘는 아직 없다"([외부: harness-paper §4-A/§5 트렌드5 — 원 논문 미대조]) — NLAH(§1.2) 교체가 아닌 병기, 자기점검용 참고 축. 6책임 명칭은 원 abstract 와 일치한다 [arxiv preprint, 2026-06, v1 — 2606.20683 abstract 대조 2026-11-01(C-35)]. "표준 분류 어휘 없음"은 서베이 문장이다.

| 6런타임책임 (2606.20683) | fz 컴포넌트 | 상대 강도 |
|------|-----------|----------|
| observation (관찰) | discover/search 스킬 · workflow metrics · `scripts/fz_wf_metrics.py` · `scripts/fz_telemetry_report.py` · `scripts/fz_stop_telemetry.py` | 약 — 트레이스 관측성 명시적 책임 부재(이력 — 2026-07 판정) → 2026-11-01 재평가 **중**: 계측 스크립트 3개(Workflow stage 집계 · 하네스 부하 리포트 · Stop 훅 턴 이벤트)가 있다. 턴 이벤트 Stop 훅(`fz_stop_telemetry.py`)과 완료 게이트 차단은 사용자 등록(opt-in)일 때만 돈다 · 워커 심볼 도구 훑기(`gate_stop_hook.py --audit-only`)는 플러그인이 스스로 등록해 설치한 머신마다 기록한다(`${FZ_RUN_STATE:-~/.fz/runs}/mcp-sweep.jsonl`) |
| context (컨텍스트) | fz-memory · context-artifacts | 중~강 |
| control (제어) | orchestrator 위임 로직 | 강 |
| action (행동) | code/fix 스킬 · Adapters(Grep/git/빌드) | 강 |
| state (상태) | 세션/워크트리 관리 · 티켓 폴더 | 중~강 |
| verification (검증) | review/fz-gpt 게이트 | 강 |

> 용도: fz의 상대적 약한 책임(observation 관측성)이 격자로 드러남(이력 — 2026-07 판정, 2026-11-01 재평가는 위 표 observation 행). 서베이 스스로 표준 없음을 인정하므로 권위 채택 금지 — 참고 축으로만. [외부: harness-paper §4-A, arXiv 2606.20683 — 원 논문 미대조]

### 하네스 홀 candidate ↔ 외부 수렴 근거 (2026-07 추가)

> fz 하네스 홀 candidate(H1~H5/F5/F6 — F5·F6 는 `modules/promotion-ledger.md` **L-14** 로 통합, H1~H5 는 작성자 로컬 관측)에 대한 서베이 교차검증. **외부 정황 근거이지 evidence 카운터 증가·candidate→active 승격이 아니다** — 승격 규칙(독립세션 카운팅)은 `modules/promotion-ledger.md`가 canonical. 서베이는 census 아닌 arXiv 편중 에이전트 생성물([외부: harness-paper §요약]).

| 홀 | 서베이 판정 | 근거 arXiv | 매핑 강도 |
|----|-----------|-----------|----------|
| H1 challenge-the-negative | 지지(테마)+보완 | 2606.08960 · 2606.27492 | 중 (thematic) |
| H2 분류 완전성 | 지지(테마)+보완 | 2606.11686 · 2606.29914 | 중 |
| H3 site 단위 분류 | 지지+보완(거의 1:1) | 2606.11686 | 강 |
| H4 review-counter diff-scope | **보류를 지지** (비단조성·partial harness가 over-structuring 경계) | 2605.12129 · 2605.21516 | 약~중 (보류 유지) |
| H5 changeset 크기 무가드 | 강한 지지 (scaffold collapse 강한 유사 구조[유비]) + 해법(retry budget·C_min 재구조화) | 2605.12129 · 2605.21516 · 2606.13733 | 강 |
| F5 Decision-Type | 지지+보완 (L1-L4 risk-tier — ⚠️ 2026-11-01 정정(M8): L1–L4 는 위험 등급이 아니라 과제 **능력 수준**(L1 atomic structural tuning → L4 open-ended architecture innovation) [arxiv preprint, 2026-06, v3]. '지지' 판정은 [미검증: F5 매핑 재판정 전 — M8]) | 2606.27243 · 2606.31174 | 중~강 |
| F6 Boundary-Sizing | 지지+보완 (over-decomposition 동일 어휘) | 2605.21516 · 2606.13733 | 중~강 |
| **R8-A post-state 일관성** (2026-08-10) | **미대조** — 자체 세션 관측 1건 | — | — (외부 근거 없음) |

> **과잉야심 방지**: H1/H5/F6은 서베이 미해결과제(falsification 일반이론·C_min 방법론)의 **국소 휴리스틱**이지 해결·일반화가 아니다 — "해결/일반화" 표현 금지. [외부: harness-paper §6 — 원 논문 미대조]

#### R8-A: post-state 일관성 (peer slot 비대칭) — 내부 관측, 권위 아님

> ⚠️ **candidate (evidence 1 session)** — 이 절은 §5 "실전 설계 원칙"(외부 권위 기반)이 **아니라** 본 표(내부 홀 candidate)에 속한다. 문서 정책(*"공식/학술/고품질 출처만 인용"*)상 자체 관측은 원칙 번호를 부여받지 않는다. 5 sessions + 외부 채점 + 회귀 fixture 충족 시 승격 재판정. 관측 기록: `modules/promotion-ledger.md` **L-13** · 집행 절차: `modules/review-checks.md` **검증 4-P**.

**관찰**: 검증 게이트가 **"바꾼 것이 맞는가"(delta)** 는 묻지만 **"바꾸고 난 뒤 그 자리가 일관적인가"(post-state)** 를 묻는 입도가 없다. 사례 — 같은 `switch`에서 형제 절은 상수 참조인데 한 절만 리터럴로 되돌아감. 빌드 통과 + 값 동일 + 테스트 0건이라 **현행 게이트가 전부 침묵**했고 사람이 육안 발견.

**스코프 × 질문 격자** (초판의 "세 축" 프레이밍은 범주 오류 — 스코프와 질문 유형은 직교하지 않는다):

| | 질문: **옳은가** | 질문: **일관적인가** |
|---|---|---|
| **diff 안** | 3중 리뷰 (`fz-review` 검증 1·2·3) | ⭐ **입도 부족** — 광역 렌즈는 있으나 *같은 블록 형제* 단위 없음 |
| **diff 밖** | — | 검증 4 · 4-I |

⛔ **진단 정정 — "축 부재"는 오진이었다**: 형제 렌즈가 실재한다 — `skill-authoring.md` §1 **Sibling-Convention Check**(*동류 항목 표기 grep*, **동일 실패 모드**) · `fz-review` §검증 1(*"Grep → 변경 후 패턴 일관성"*) · `agents/impl-quality.md`(*"Codebase Pattern Consistency"* 전담 소유자) 외 3건.
**정확한 진단** = **(a) 입도 부족** + **(b) 소유자 미배선**(`workflows/code-pair.js`가 `impl-quality`를 스폰하지 않았음).
⇒ **처방은 신설이 아니라 배선 복구가 먼저였다** — 2026-08-10 `code-pair.js` Stage 2를 arch+quality 병렬 2렌즈로 복구(대안 A 채택).

⛔ **실효성 실측**: peer slot 11곳 적용 → emit 9곳 중 진짜 결함 1곳. *"in-block 비용 0"* 주장 **철회**(접근수준·소유권은 소비처 결정 → 타 파일 Read·리포 grep 필요). diff 앵커링을 상속해 **기존 비대칭은 불가시**. ⇒ 4-P에 형제 균일성 게이트·의미 비대칭 면제 반영. (표본 소 — 일반화 금지)

⛔ **자기 적용 실패**: 이 오진 자체가 본 관찰이 겨냥한 실패 모드다 — 기존 렌즈를 3개로 **스스로 한정해 조사**하고 커버리지 실측 없이 홀을 선언했다.

> **파생 규율 — 피드백 provenance 랭킹**: 외부 지적 수용 시 근거 종류를 먼저 분류한다. (i) 코드/런타임 사실 · (ii) 사용자·팀 승인 제품 결정(권한) → **최우선** / (iii) **에이전트 자신이 작성한 계획/문서** → 코드 근거와 충돌하면 **문서를 고친다**(자작 문서가 코드를 판정하면 순환) / (iv) 일반론·선호 → 기존 컨벤션 종속.
> ⚠️ **(ii)/(iii) 판별자 = 승인 여부**: `plan-final.md`(사용자 승인본)는 (ii)로 승격되며 **재승인 없이 Lead가 갱신 금지**. 초안(`plan-v{N}`)만 (iii)다. `promotion-ledger` **L-11 관측 #3**과 동축(발동 지점: 검증자 프롬프트 vs Lead의 피드백 수용).

---

## 참고 문헌 (공식/학술/고품질만)

### Anthropic 공식

| # | 제목 | 저자 | 날짜 | URL |
|---|------|------|------|-----|
| 1 | Effective Harnesses for Long-Running Agents | Justin Young | 2025.11.26 | https://www.anthropic.com/engineering/effective-harnesses-for-long-running-agents |
| 2 | Harness Design for Long-Running Application Development | Prithvi Rajasekaran | 2026.03.24 | https://www.anthropic.com/engineering/harness-design-long-running-apps |
| 3 | Building Effective Agents | Anthropic | 2024 | https://www.anthropic.com/research/building-effective-agents |
| 5 | How Claude Code Works | Anthropic | 2026 | https://code.claude.com/docs/en/how-claude-code-works |
| 6a | Effective Context Engineering for AI Agents | Anthropic | 2026 | https://www.anthropic.com/engineering/effective-context-engineering-for-ai-agents |
| 6b | Tool Use Context Engineering Cookbook | Anthropic | 2026 | https://platform.claude.com/cookbook/tool-use-context-engineering-context-engineering-tools |
| 6c | Best Practices for Claude Code | Anthropic | 2026 | https://www.anthropic.com/engineering/claude-code-best-practices |
| 6d | Introducing Claude Opus 4.8 | Anthropic | 2026-05-28 | https://www.anthropic.com/news/claude-opus-4-8 |
| 6e | Introducing Claude Opus 5 | Anthropic | 2026-07-24 | https://www.anthropic.com/news/claude-opus-5 |
| 6f | What's new in Claude Opus 5 | Anthropic | 2026-07-24 | https://platform.claude.com/docs/en/about-claude/models/whats-new-opus-5 |
| 6g | Prompting Claude Opus 5 | Anthropic | live | https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/prompting-claude-opus-5 |
| 6h | Effort (per-model 권장) | Anthropic | live | https://platform.claude.com/docs/en/build-with-claude/effort |
| 6i | Claude Code changelog (v2.1.219 하네스 변경 — 이력. 2026-11-01 대조 기준 = 설치본 v2.1.312, `/doctor prompt-audit`(2.1.283+ — CLAUDE.md·스킬·에이전트·명령의 구모델용 프롬프트 패턴 감사) 포함) | Anthropic | 2026-07-24 · 2026-11-01 재대조 | https://code.claude.com/docs/en/changelog |
| 6j | Scaling Managed Agents | Anthropic | 2026-04-08 | https://www.anthropic.com/engineering/managed-agents |
| 6k | Introducing Claude Fable 5 and Claude Mythos 5 | Anthropic | 2026-06-09 | https://platform.claude.com/docs/en/about-claude/models/introducing-claude-fable-5 |
| 6l | Prompting Claude Fable 5 | Anthropic | 2026 (live) | https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/prompting-claude-fable-5 |
| 6m | Claude Code: Model configuration | Anthropic | 2026 (live) | https://code.claude.com/docs/en/model-config |
| 6n | What's new in Claude Fable 5.1 | Anthropic | 2026-09 | https://platform.claude.com/docs/en/models/fable-5-1/whats-new-fable-5-1 |
| 6o | Prompting Claude Fable 5.1 | Anthropic | live | https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/prompting-claude-fable-5-1 |
| 6p | Pricing (모델별 입력·캐시 쓰기/읽기·출력 단가) | Anthropic | live | https://platform.claude.com/docs/en/about-claude/pricing |
| 6q | Claude model and effort level in Claude Code | Anthropic | 2026 | https://claude.com/blog/claude-model-and-effort-level-in-claude-code |
| 6r | Claude Opus 5.5 (출시 페이지) | Anthropic | 2026-09-22 | https://www.anthropic.com/claude-opus-5-5 |
| 6s | What's new in Claude Opus 5.5 | Anthropic | 2026-09-22 | https://platform.claude.com/docs/en/models/opus-5-5/whats-new-opus-5-5 |
| 6t | Prompting Claude Opus 5.5 | Anthropic | live | https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/prompting-claude-opus-5-5 |
| 6u | Claude Code: Workflows | Anthropic | live | https://code.claude.com/docs/en/workflows |
| 6v | Claude Code: Advisor | Anthropic | live | https://code.claude.com/docs/en/advisor |

> ⚠️ 2026-09-25: `4`(Claude Agent SDK) 행은 URL 404 이고 본문 참조 0건(grep)이라 제거했다. `6r`~`6v` 는 Opus 5.5 감사에서 신규 등재.
> ⚠️ 2026-09-06 정정: 위 표에 `6e`~`6h`가 두 벌 존재했다. 뒤 세트를 `6j`~`6m`으로 재번호했고, `6n`~`6q`는 이번 감사에서 신규 등재했다. 인용 시 `6p`(Pricing)와 `6q`(effort 블로그)는 **단가·운영점 주장에만** 쓴다.

### 학술 논문

| # | 제목 | 저자 | 출처 / Status | URL |
|---|------|------|------|-----|
| 6 | Natural-Language Agent Harnesses | Pan et al. (Tsinghua/HIT [미검증: 소속은 abstract 에 없음 — U-21]) | arxiv 2603.25723 [arxiv preprint] | https://arxiv.org/html/2603.25723v1 |
| 7 | Building Effective AI Coding Agents for the Terminal: Scaffolding, Harness, Context Engineering, and Lessons Learned (M14 — 2026-11-01 v3 제목으로 정정. 이전 표기: Building AI Coding Agents for the Terminal) | Bui (OpenDev) | arxiv 2603.05344 [arxiv preprint, 2026-03, v3 — 최초 제출 2026-03-05 · v3 2026-03-13 · 단일 저자 "Work in progress"] | https://arxiv.org/abs/2603.05344v3 |
| 8a | Meta-Harness: End-to-End Optimization of Model Harnesses | Lee/Nair/Zhang/Khattab/Finn (Stanford NLP [미검증: 소속 — U-21]) | arxiv 2603.28052 [arxiv preprint, 2026-03] — "harness design matters as much as model weights, 6x performance gap" (⚠️ 2026-11-01 정정(M3): 6× 는 이 논문 서론이 다른 논문 [47] 을 인용한 수치다 — *"can produce a 6× performance gap on the same benchmark [47]… often matters as much as the model itself"*. 자체 결과는 +7.7pt(컨텍스트 토큰 4배 적게) · IMO급 200문제 +4.7pt [arxiv preprint, 2026-03, v1]) | https://arxiv.org/abs/2603.28052 |
| 8b | The Last Harness You'll Ever Build | Seong/Yin/Zhang (Sylph.AI [미검증: 소속은 abstract 에 없음 — U-21]) | arxiv 2604.21003 [arxiv preprint, 2026-04] — Two-level Harness Evolution + Meta-Evolution | https://arxiv.org/abs/2604.21003 |
| 8c | HARBOR: Automated Harness Optimization | — | arxiv 2604.20938 [arxiv preprint, 2026-04] — Constrained-Noisy-BO production case | https://arxiv.org/abs/2604.20938 |
| 8d | Agentic Harness Engineering | — | arxiv 2604.25850 [arxiv preprint, 2026-04] — observability-driven auto-evolution | https://arxiv.org/abs/2604.25850 |
| 8e | Externalization in LLM Agents | — | arxiv 2604.08224 [arxiv preprint, 2026-04] — Memory/Skills/Protocols/Harness 통합 review | https://arxiv.org/abs/2604.08224 |
| 8f | DSPy: Programming, not Prompting | Khattab et al. (Stanford NLP) | dspy.ai [official framework] — BootstrapFewShot/MIPROv2/GEPA optimizers | https://dspy.ai/ |
| 8g | GEPA: Reflective Prompt Evolution Can Outperform Reinforcement Learning | Agrawal/Tan/Soylu/...(Khattab 공저자) (Stanford+UCB) | arxiv 2507.19457 [ICLR 2026 Oral / peer-reviewed] (venue 자기보고 — 저자 코멘트 "Accepted to ICLR 2026 (Oral)", 교차확인 안 됨, v2) — MIPROv2 대비 10% 이상(예: AIME-2025 +12%) — *"outperforms… MIPROv2, by over 10% (e.g., +12% accuracy on AIME-2025)"* (M12 — 이전 표기 "MIPROv2 +10% AIME-2025"), GRPO 35x fewer rollouts | https://arxiv.org/abs/2507.19457 |
| 8h | Synthesizing Multi-Agent Harnesses for Vulnerability Discovery | Liu et al. | arxiv 2604.20801 [arxiv preprint, 2026-04] — 멀티에이전트 하네스 합성 (취약점 발견) | https://arxiv.org/abs/2604.20801 |
| 8i | AI Harness Engineering: A Runtime Substrate for Foundation-Model Software Agents | Zhong et al. | arxiv 2605.13357 [arxiv preprint, 2026-05] — 하네스 런타임 substrate | https://arxiv.org/abs/2605.13357 |
| 8j | Affordance Agent Harness: Verification-Gated Skill Orchestration | Huang et al. | arxiv 2605.00663 [arxiv preprint, 2026-05] — verification-gated skill orchestration (⚠️ 2026-11-01 주석(M13): 분야는 시각 affordance grounding — *"identifying where and how an agent should interact in open-world scenes"*. 코딩·LLM 오케스트레이션 논문이 아니라 관련성 약함) | https://arxiv.org/abs/2605.00663 |
| 8ah | Verify, Repair, Repeat, or Stop? Robust Stopping for Noisy Verify-Repair Loops in LLM Agents | Wu et al. (5인) | arxiv 2607.17641 [arxiv preprint, 2026-07] — 노이즈 verifier·repairer 에서 고정 5라운드 대비 true validity +60.6pp(평균 0.72 라운드 · GSM8K 스트레스 설정 — 2026-11-01 abstract 재확인, v1, 저자 코멘트 "Under review") — 검증-수정 루프 **정지 규칙** | https://arxiv.org/abs/2607.17641 |
| 8ai | When Do Agent Loops Mistake Stagnation for Progress? | Park et al. (2인) | arxiv 2607.25152 [arxiv preprint, 2026-07] — 자기 판정 54 사이클 전부 개선 주장, 56% 실측 delta ≤0 — **외부 oracle** 근거 (2026-11-01 abstract 재확인, v2 · 저자 코멘트 "Preregistered pilot") | https://arxiv.org/abs/2607.25152 |

### 학술 논문 — 2026-06 wave (harness-paper 서베이 경유)

> 아래는 본 가이드 본문이 실제 인용한 2026-05~06 논문만. **8z·8aa·8af·8ag를 제외한** 전 항목은 **harness-paper 서베이 경유**이며 원 arXiv 논문을 재검증하지 않았다. ⚠️ 2026-09-06 정정: 8z(2605.21516)·8aa(2605.12129)는 원 abstract를 `curl` raw로 대조 완료해 승격했고, 8af(2605.27922)·8ag(2604.07236)는 서베이를 거치지 않은 직접 대조분이다. ⚠️ 2026-11-01 정정(C-35 — 원 abstract·본문 재대조): 서베이 경유 행 중 15행(8k·8l·8m·8n·8o·8p·8q·8r·8t·8v·8w·8x·8y·8ab·8ae)은 원 abstract 와 일치해 "미검증" 단서를 행별로 해제했다(8q 는 6책임 명칭만). 4행은 정정했다 — 8s(M7, v2 17.2%) · 8u(M6, v1 에서만 일치) · 8ac(M8, risk-tier 아님) · 8ad(M10, 제목·측정). 8af 는 "abstract 대조"가 아니라 v1 본문 대조다(M5). 8z·8aa·8ag 는 재확인. 각 행의 버전(vN)은 2026-11-01 arXiv 최신판 기준이다.

| # | arXiv | 주제 | 본문 인용 위치 |
|---|-------|------|--------------|
| 8k | 2606.22528 | Governance Decay (압축→안전제약 삭제) | §3 기둥3 서브시스템7 — abstract 대조 2026-11-01(C-35, v2) |
| 8l | 2606.21856 | Harness-MU (결정론적 안전 강제) | §3 기둥2 원칙 + modules/governance.md — abstract 대조 2026-11-01(C-35, v1) |
| 8m | 2606.28679 | ScopeGate (capability≠authorization) | §3 기둥2 — abstract 대조 2026-11-01(C-35, v1) |
| 8n | 2606.09498 | Self-Harness (자기 하네스 개선 baseline) | §5.5 — abstract 대조 2026-11-01(C-35, v3) |
| 8o | 2606.27492 | QueenBee (insight falsification 게이트) | §5.5 — abstract 대조 2026-11-01(C-35, v1) |
| 8p | 2606.17546 | SEAGym (잦은 갱신 붕괴 경고) | §5.5 — abstract 대조 2026-11-01(C-35, v1) |
| 8q | 2606.20683 | QA→Task 6런타임책임 | §1.2 택소노미 + §12 격자 — abstract 대조 2026-11-01(C-35, v1) · 6책임 명칭만. "표준 분류 어휘 없음"은 서베이 문장 |
| 8r | 2606.13733 | Task Structure C_min (정보병목 상한) | §8 근본한계 · §10 역방향게이트 · §12 홀표 — abstract 대조 2026-11-01(C-35, v1) |
| 8s | 2606.08878 | PerspectiveGap (오케스트레이션 프롬프팅 14.9% — v1 수치, 이력. 현행 v2 17.2%, M7) | §10 역방향게이트 |
| 8t | 2606.31174 | ClawArena-Team (관리 병목=권한, 비용 decoupled) | §8 근본한계 · §9 각주 · §12 홀표 — abstract 대조 2026-11-01(C-35, v2) |
| 8u | 2606.12344 | Claw-SWE-Bench (19.1%→73.4% — v1 에서만 일치, 현행 v2 에 없음, M6) | §2.2 |
| 8v | 2606.19613 | StaminaBench (최선/최악 6배 — 강한 모델 기준, 오픈소스 LLM 7종) | §2.2 — abstract 대조 2026-11-01(C-35, v1) |
| 8w | 2606.11686 | Layer-Isolated (집계가 가리는 slice 회귀) | §12 홀표 (H2/H3) — abstract 대조 2026-11-01(C-35, v1) |
| 8x | 2606.17799 | Position: Coding Benchmarks Misaligned (모델/하네스/환경 분리) | §2.2 평가분리 명제 배경 (Position paper — 개별 각주 아님) — abstract 대조 2026-11-01(C-35, v2) |
| 8y | 2606.16591 | SING (intent 동적 툴 검색) | §3 기둥1 Lazy Tool Discovery — abstract 대조 2026-11-01(C-35, v2) |
| 8z | 2605.21516 | Inference-Time Alignment (partial harness·over-decomposition·over-pruning·hallucinated execution) | §5 원칙3 각주 · §12 홀표 — **abstract 대조 완료(2026-09-06)**. 실험 세부(Terminal-Bench v2 / Qwen3.5-plus·GLM-5·GPT-OSS-120B·Gemini-3-flash)는 요약 경로, **Claude 5세대 미포함** — 2026-11-01 재확인(C-35, v1) |
| 8aa | 2605.12129 | It's Not the Size (비단조성·scaffold collapse) | §6 AP1 각주 · §12 홀표 — **abstract 대조 완료(2026-09-06)**. 실증 범위 = SLM 2-3B(Gemma4 E2B·Qwen3.5:2B·LLaMA 3.2 3B) 24 tasks — 2026-11-01 재확인(C-35, v1) |
| 8ab | 2606.08960 | Hardening Agent Benchmarks (hacker-fixer) | §12 홀표 (H1) — abstract 대조 2026-11-01(C-35, v1 · 주제 수준 일치) |
| 8ac | 2606.27243 | NOVA (L1-L4 risk-tier — ⚠️ M8: 위험 등급이 아니라 과제 능력 수준, v3) | §12 홀표 (F5) |
| 8ad | 2606.22953 | Plans Fade Fast: Why Context Management Is Load-Bearing for LLM Agents (계획 신호 감쇠 — M10: 이전 표기 "Plans Don't Persist" 는 제목 오기. 4.1× 는 Llama-3.1-70B·ALFWorld 은닉 상태 측정, 보편 아님. v2 · venue 자기보고: COLM 2026 워크숍) | §3 기둥3 서브시스템7 |
| 8ae | 2606.29914 | MemDelta (통제 A/B 프로토콜) | §12 홀표 (H2) — abstract 대조 2026-11-01(C-35, v1) |
| 8af | 2605.27922 | Harness-Bench (8 백엔드 × 6 하네스 × 106 tasks × 5,194 trajectories; 하네스 간 23.8pt 격차, 강한 백엔드일수록 cross-harness variance 낮음, no systematic harness penalty) | §6 AP1 각주 — **abstract 대조 완료(2026-09-06)**(이력 — 2026-11-01 정정(M5): 인용 문장·수치는 abstract 가 아니라 v1 본문 §4.2 에만 있다 [arxiv preprint, 2026-05, v1 본문 §4.2]. 현행 v2 는 표가 바뀌었다. "no systematic harness penalty" 는 [미검증: 원문 재대조 필요 — U-20]), 서베이 미경유 |
| 8ag | 2604.07236 | How Much Heavy Lifting Can an Agent Harness Do? (결정론적 declarative planning이 belief-only 대비 +24.1pp, LLM 호출 0) | — (2026-09-06 신규 등재, 본문 인용 아직 없음) — **abstract 대조 완료(2026-09-06)**, 서베이 미경유 — 2026-11-01 재확인(C-35, v4) |
| 8survey | harness-paper 서베이 본체 | Harness Engineering 2026 (revfactory) | https://revfactory.github.io/harness-paper |

> 단서: harness-paper는 **에이전트 생성 메타분석**이며 서베이 스스로 "완전한 census 아님·arXiv 편중·WebSearch 비활성·Meta/FAIR 부재"를 고지한다. 위 수치·주장은 서베이가 인용 논문에 대해 주장한 내용이고 **원 논문은 미재검증**이다 — 방향성 근거로만 사용, 사실 승격 금지. (이력 — 2026-07 당시. 2026-11-01 원 abstract 대조 결과는 위 표의 행별 표기와 본문 태그를 따른다(C-35). 서베이 자체 서술 — 트렌드 · 미해결과제 · "표준 분류 어휘 없음" · §4-K 등 — 은 여전히 방향성 근거다)

### OpenAI / GPT 공식

| # | 제목 | 저자 | 날짜 | URL |
|---|------|------|------|-----|
| 9a | Introducing GPT-5.5 (이력 — GPT-5.5 는 2026-10-14 ChatGPT 로그인 GPT CLI 에서 은퇴, API 키 세션은 영향 없음. 현행 근거는 9f·9g) | OpenAI | 2026-04-23 | https://openai.com/index/introducing-gpt-5-5/ |
| 9b | GPT-5.5 System Card (이력 — 9a 와 같음) | OpenAI | 2026-04-23 | https://openai.com/index/gpt-5-5-system-card/ |
| 9c | GPT CLI Changelog | OpenAI | 상시 갱신 | https://learn.chatgpt.com/docs/changelog |
| 9d | GPT-5 Prompting Guide (Cookbook) (이력 — 보관 처리: "This recipe is archived and may reference outdated models or APIs." 현행 지침은 9f) | OpenAI | 2026 | https://cookbook.openai.com/examples/gpt-5/gpt-5_prompting_guide |
| 9e | GPT CLI (fz cross-model verification 도구 — 모델·effort 는 세션 선택 > `config.toml`(정본 `modules/gpt-strategy.md` § 모델·effort 선택). CLI 버전 플로어는 호환 사실로 별도 유지) | OpenAI | live | https://developers.openai.com/codex/cli |
| 9f | Using GPT-6 (latest-model 가이드 — GPT-6 계열 4종 Astra · GPT-6.1 Sol · GPT-6.1 Terra · Luna, 프롬프팅 best practices. 프롬프트 예시는 Astra 관찰 기반이라 쓰는 모델로 평가하라고 명시) | OpenAI | live (2026-11-01 대조) | https://developers.openai.com/api/docs/guides/latest-model |
| 9g | GPT CLI 모델 문서 (GPT-6.1 Sol 의 GPT CLI 기본 컨텍스트 500K · GPT-5.5 은퇴 공지) | OpenAI | live (2026-11-01 대조) | https://learn.chatgpt.com/docs/models |


### 오픈소스 구현체

| # | 프로젝트 | 설명 | URL |
|---|---------|------|-----|
| 10 | claude-code-harness | Plan→Work→Review→Release + 13 Guardrail Rules | https://github.com/Chachamaru127/claude-code-harness |


---

## 설계 원칙

- Level 3 참조 문서 (필요 시에만 Read로 로드)
- 공식/학술/고품질 출처만 인용 (블로그 의견, 비공식 해석 제외)
- fz 생태계와의 매핑으로 실무 적용 연결
- 가이드 문서이므로 줄 수 제한 없음 (자세함이 우선)
