# 스킬 작성 실전 가이드

> **Sources (last audited: 2026-12-23 — 공식 Skills · Workflows · Sub-agents · 스킬 모범 사례 대조. fz 실측은 다시 재지 않았다):** 모델 사실의 정본은 `guides/llm-references.md` §1 이다.
>
> fz-* 스킬 생태계에서 새 스킬을 설계하고 작성하기 위한 실무 가이드.
> 이론이 아닌 실행 중심. 모든 예시는 기존 17+ 스킬 생태계 기반.

---

## 1. 스킬 라이프사이클

```
설계 → 평가 시나리오 → 기준선 → 최소 작성 → eval → 배포 → 진화
  ↑                                                        |
  └───────────────────── 피드백 ──────────────────────────┘
```

### 설계

- 2-3개 유스케이스를 먼저 식별한다
- 유스케이스 없이 스킬부터 만들면 범위가 흐려진다
- 기존 스킬과 겹치는지 확인: `/fz-manage check` 실행

#### Single Task First 워크플로우 (공식 권고)

스킬을 작성하기 전에, 스킬 없이 단일 도전적 작업을 반복한다.
성공할 때까지 반복한 후, 성공 패턴을 스킬로 추출한다.

1. 스킬 없이 실제 작업 수행
2. 실패/비효율 지점 기록
3. 성공할 때까지 반복 (Claude의 in-context learning 활용)
4. ⛔ **문서보다 평가를 먼저 만든다** — 그 실패를 재는 시나리오 3개와 스킬 없이 잰 기준선 [verified: https://platform.claude.com/docs/en/agents-and-tools/agent-skills/best-practices 2026-12-23]
5. 시나리오를 통과할 만큼만 SKILL.md 로 추출하고, 기준선과 비교하며 고친다

### 작성

- `templates/skill-template.md` 기반으로 시작한다
- 템플릿의 모든 필드를 채운 후 불필요한 부분을 제거한다
- 빈 필드를 남기지 않는다 — 명시적으로 `none`을 적는다

### 테스트

- 3개 평가 시나리오를 정의한다 (정상, 경계, 실패)
- 직접 호출로 결과를 확인한다: `/fz-{name} {시나리오}`
- 파이프라인 내에서도 테스트한다: `/fz` 경유 호출
- 상세 테스트 방법론: `guides/skill-testing.md` 참조
- Ask Claude 디버깅: `guides/skill-testing.md` §3 참조

### Eval (품질 평가)

- `/fz-skill eval fz-{name}` → Static Analysis(8항목, 자동) + Runtime Trigger Eval(skill-creator `run_eval.py` 로 `claude -p` 실측 — 기본 포함, 미설치 시 SKIP) + Triggering Test(반자동 — Runtime 미실행 시 폴백) + 리뷰형 스킬 2단계 eval(리뷰·검증형 스킬만) 실행. 구성 정본은 `skills/fz-skill/SKILL.md` § eval — 스킬 품질 평가
- 공식 `claude plugin eval` 은 플러그인 유무를 비교한다 — `guides/skill-testing.md` § 8.3
- 목표: FAIL 0개, WARN ≤2개
- `/skill-creator` Eval 모드로 보완적 평가 (다른 관점의 독립 측정)
- A/B 비교: description 변경 시 `skill-testing.md` §7 프로토콜 적용

### 배포

- `skills/{name}/SKILL.md`에 배치한다
- `/fz-manage check`로 건강 체크 — 전체 통과 필수

### 진화

- ACE 패턴을 따른다:
  - **A**nalyze: 실패 기록을 수집하고 패턴을 찾는다
  - **C**orrect: 점진적으로 편집한다 (대규모 재작성 금지)
  - **E**liminate: 주기적으로 사용하지 않는 지침을 가지치기한다. 후보 찾기: `/doctor prompt-audit <플러그인 경로>`(`guides/model-guide.md` § 점검 항목)
- 500줄 이하를 유지한다 — 넘으면 삭제 · 병합을 먼저 하고, 그래도 넘으면 모듈로 분리한다
- **⛔ 트리밍 비저하 원칙**: 줄 수 축소가 실행 품질 저하를 일으키면 트리밍 의미가 없다. §3의 "트리밍 비저하 원칙" 참조
- **⛔ DELETE/MERGE-default (편집 operating rule)**: 스킬/가이드/모듈을 *편집*할 때 DELETE 또는 MERGE를 기본값으로 먼저 검토한다. 순수 additive 변경(기존 삭제·병합 없이 추가만)은 삭제/병합 counterpart를 동반하거나 명시적 정당화가 있어야 한다. 이유: 규칙 누적은 adherence tax(IFScale 500규칙→68%)이고, 옛 모델용 지시 일부는 비용이나 부작용만 낸다 [verified: https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/prompting-claude-fable-5-2 2026-12-23] — 추가 충동마다 "무엇을 지울 수 있나"를 먼저 묻는 것이 self-correcting 하네스의 조건. (memory 18차 rule(3)의 skill-body 강제)
  - **지운 만큼 싸진다는 측정**: "verify twice" 를 지우자 건당 비용이 3분의 1 줄었다(고객지원 티켓 44건 · Opus 5) [verified: https://platform.claude.com/docs/en/about-claude/models/optimizing-for-cost-and-intelligence 2026-12-23]. ⚠️ 삭제 대상은 **모델에게 자기재확인을 시키는 문구**뿐이다. 외부 verifier · 교차검증은 별개다(`guides/llm-references.md` §4-2).
- **⚠️ Sibling-Convention Check (편집 operating rule, candidate)**: fz 자산에 candidate·검증·관측 항목을 *추가*할 때, 기존 동류 항목(예: fz-review 검증 4-N/4-O, promotion-ledger L-series)의 표기 템플릿을 먼저 grep해 일치시킨다 — `⚠️` 마커 · 「활성 강제 X」 · 「N sessions 후 결정」 등. 이유: 동류 컨벤션을 안 보고 새 표기를 즉흥 생성하면 일관성 붕괴 + 강제성 오인(candidate가 ⛔/blocking으로 오동작). 결정론 grep이라 즉시 가능. evidence: OBS-16 환류 세션 ①(fz-review 검증5/Gate) candidate 표기 불일치 catch — 자기 참조 맹점 교훈 발현1(활용 갭). ⚠️ candidate(1 session) — 활성 강제 X, 5 sessions 후 active(⛔) 재판정.

---

## 2. Description 작성법 (가장 중요)

Claude 가 스킬을 고르는 근거 = **`name` + `description`** [verified: https://platform.claude.com/docs/en/agents-and-tools/agent-skills/best-practices 2026-12-23]. Claude Code 는 `when_to_use` 도 뒤에 붙인다.

### 필수 포함 요소

| 요소 | 설명 | 예시 |
|------|------|------|
| **무엇** | 핵심 기능 1줄 | "코드 구현 + 빌드 검증 스킬" |
| **언제** | 사용 조건 | "Use when implementing new features" |
| **언제 아닌지** | 부정 트리거 + 대안 스킬 | "Do NOT use for bug fixes (use fz-fix)" |
| **키워드** | 한국어 + 영어 혼용 | "구현, 코드, implement, code" |

### 작성 규칙

1. **3인칭 서술**: "I can help you" (X) → "Processes files" (O)
2. **한국어 설명 + 영어 트리거 혼용**: 매칭률 극대화
3. **구체적 키워드**: 일반적인 단어보다 도메인 특화 키워드 사용
4. **1024자 이하**: Agent Skills 스펙의 `description` 필드 상한(이식용 저자 규칙) [verified: https://agentskills.io/specification]. Claude Code 리스팅은 이와 별개로 `description`+`when_to_use` 합계를 1,536자에서 자르므로 핵심 용도를 앞에 둔다 [verified: https://code.claude.com/docs/en/skills]
5. **글자 규칙**: `name` 은 64자 이하 · 소문자 · 숫자 · 하이픈, 예약어 `anthropic` · `claude` 금지. 두 필드 모두 XML 태그 금지 [verified: https://platform.claude.com/docs/en/agents-and-tools/agent-skills/best-practices 2026-12-23]

### Few-shot 예시

```
BAD:  "Helps with code"
      → 너무 모호. 모든 코딩 스킬과 충돌.

BAD:  "I help developers write better code and find bugs"
      → 1인칭 사용. 기능 범위 불명확. 부정 트리거 없음.

GOOD: "버그 수정 경량 스킬. 원인 분석 → 수정 → 빌드 검증의 빠른 사이클.
       Use when fixing bugs, resolving crashes, correcting errors.
       Do NOT use for new feature implementation (use fz-code)."
      → 핵심 기능 명확. 긍정/부정 트리거 모두 포함. 대안 스킬 명시.
```

---

## 3. Progressive Disclosure 실전 가이드

스킬 정보를 3단계로 나눠 필요한 시점에만 로드한다.

### Level 1: YAML Frontmatter (항상 로드)

- 시스템 프롬프트에 포함된다 → 스킬 발견 용도
- 최소화: `name` + `description`만으로 Claude가 선택할 수 있어야 한다
- description 1024자 이하 엄수 — 1024자는 Agent Skills 스펙 필드 상한이고 [verified: https://agentskills.io/specification], Claude Code 리스팅 절단은 `description`+`when_to_use` 합계 1,536자다 [verified: https://code.claude.com/docs/en/skills] (두 수치는 다른 규칙 — §2 작성 규칙 4)
- 여기서 정보가 과하면 모든 요청에 불필요한 토큰이 소비된다
- 스킬 多 시 description이 listing budget에 맞춰 자동 축약 — `skillListingBudgetFraction` / `SLASH_COMMAND_TOOL_CHAR_BUDGET`로 조정 [verified: code.claude.com/docs/en/skills]
  - 예산은 모델 컨텍스트 윈도우의 1%이고, 넘치면 **가장 덜 호출한 스킬의 description 부터** 뺀다 — "The budget scales at 1% of the model's context window. When the listing overflows, Claude Code drops descriptions starting with the skills you invoke least" [verified: https://code.claude.com/docs/en/skills]. ⚠️ **마켓플레이스에서 설치한** 플러그인 스킬은 `skillOverrides` 대상이 아니다 — `/plugin` 으로 관리한다 [verified: https://code.claude.com/docs/en/skills 2026-12-23]
  - 스킬별 컨텍스트 비용·호출 빈도는 `/skill-doctor` 로 본다 — "Run `/skill-doctor` to see what each of your skills costs and how often it gets used, so you can decide which ones to turn off" [verified: https://code.claude.com/docs/en/skills].
- `disable-model-invocation: true` → Claude 가 스스로 부르지 못하고 description 도 목록에 없다. 메시지에 `/name` 을 따로 떨어진 낱말로 쓰면 그 메시지에서만 부를 수 있다
- 깨진 YAML 을 찾는 법: `guides/skill-testing.md` § 1.1

#### frontmatter 필드 — 이름이 틀리면 조용히 무시된다

Claude Code 가 읽는 필드는 20개다. 전부 선택이고 `description` 만 권장이다. ⛔ 표에 없는 이름은 오류 없이 무시되므로 오타를 잡아 주지 않는다 — "Claude Code ignores a field it doesn't recognize without reporting an error" [verified: https://code.claude.com/docs/en/skills 2026-12-23].

| 쓰임 | 필드 |
|------|------|
| 발견 | `name` `description` `when_to_use` `paths` |
| 호출 | `argument-hint` `arguments` `disable-model-invocation` `user-invocable` |
| 권한 | `allowed-tools` `disallowed-tools` |
| 실행 | `model` `effort` `context` `agent` `background` `hooks` `shell` |
| 기록 | `metadata` `license` `compatibility` |

- `description` 의 꺾쇠는 화면에 `&lt;` · `&gt;` 로 보인다. 자리표시는 대괄호로 쓴다. 항목별 상한 1,536자는 `skillListingMaxDescChars` 로 바꾼다 [verified: https://code.claude.com/docs/en/skills 2026-12-23]
- `disable-model-invocation: true` 는 서브에이전트 미리 올리기와 예약 작업 실행도 막는다 [verified: https://code.claude.com/docs/en/skills 2026-12-23]. 다른 스킬이 이어 부르는 스킬에 넣으면 그 연결이 끊긴다
- 프로젝트나 플러그인의 스킬 · 명령 · 에이전트는 frontmatter 가 64KB 를 넘으면 로드되지 않는다(v2.1.340 · `/status` 가 파일 이름을 보인다) [verified: https://code.claude.com/docs/en/changelog 2026-12-23]
- `metadata` 는 자유 칸이다. Agent Skills 규격은 값을 문자열로 정의하므로 [verified: https://agentskills.io/specification 2026-12-23] fz 의 목록 값(`intent-triggers` 등)은 다른 클라이언트로 옮길 때 문제가 될 수 있다
- fz 가 스킬에 요구하는 최소 필드의 정본은 `modules/governance.md` 다

### Level 2: SKILL.md 본문 (관련 시 로드)

- 실행 지침을 담는다 → **500줄 이하** 유지 — 공식 권고: *"Keep `SKILL.md` under 500 lines. Move detailed reference material to separate files."* [verified: https://code.claude.com/docs/en/skills 2026-11-16]
- 핵심만 포함한다: Phase, Gate, Boundaries
- 부수적 내용은 경로만 명시한다:
  ```
  빌드 검증 세부 절차는 `modules/build.md` 참조.
  ```
- 공식 모범 사례는 같은 상한을 성능 이유로 든다 — *"Keep the `SKILL.md` body under 500 lines for optimal performance."* [verified: https://platform.claude.com/docs/en/agents-and-tools/agent-skills/best-practices 2026-11-16]. 규격은 5,000 토큰 미만도 권한다 [verified: https://agentskills.io/specification 2026-12-23]
- ⛔ **압축 뒤에는 본문의 앞 5,000 토큰만 남는다**(최근에 부른 스킬부터 합계 25,000 — 오래된 스킬은 통째로 빠질 수 있다) [verified: https://code.claude.com/docs/en/skills 2026-12-23] — Gate · Boundaries 를 앞쪽에 둔다. 다시 부르면 전체가 돌아온다
- 실행 중 컨텍스트 윈도우가 소진돼 후반부 지시를 무시하면: 불필요한 모듈 참조 제거
- 지시가 너무 장황해 Claude가 SKILL.md의 일부 지시를 무시하거나 순서를 건너뛰면:
  - 산문 → 불릿 포인트로 전환
  - 핵심 지시만 남기고 세부는 Level 3 참조로 분리

```
BAD:  "코드를 분석할 때는 먼저 파일 구조를 파악하고, 그 다음에 핵심 함수를
       찾아서 의존성을 추적하는데, 이때 Serena의 find_symbol을 사용하면
       효과적입니다. 그런 다음..."

GOOD: 1. 파일 구조 파악 (Glob)
      2. 핵심 함수 찾기 (심볼 조회)
      3. 의존성 추적 (참조 조회)
```

절차에는 도구 이름 대신 하는 일의 이름을 적는다. 이름 · 없을 때의 차례 · 표지는 `modules/tool-roles.md` 표 한 곳에 두고, 새 도구를 쓰면 그 표에 줄을 더한다 — 이름을 절차에 적으면 그 도구가 없는 세션에서 할 일이 비고, 도구를 바꿀 때 문서 전부를 고쳐야 한다(검사 `scripts/check_core_neutral.py`).

#### ⛔ 트리밍 비저하 원칙

> ⛔ **Single source**: `guides/prompt-optimization.md` §1 보충 3a (UC-7, v4.7.0).
> 본 위치는 reference + 핵심 3 bullet만 유지. 삭제 금지/압축 허용 전체 정의는 single source를 따른다.

**삭제 금지 핵심 3개** (single source 참조):
- Gate 체크리스트 항목 — 삭제하면 검증 단계 스킵
- Few-shot BAD/GOOD 예시 — 삭제하면 행동 정확도 하락
- 절차적 Step (순서 중요한 다단계) — 삭제하면 Step 누락

**500줄 초과 시 우선순위**: 겹치거나 낡은 문장의 **삭제 · 병합**을 먼저 하고, 그래도 넘으면 **모듈 분리**(`modules/`)를 한다. 위 3개는 보충 3a 의 예외 셋에 들 때만 줄인다.

> **모델 전이 강건성** (2026-07 추가 — 위 삭제 금지 3개의 외부 수렴 근거): 절차적 규칙(체크리스트·Gate·Step)이 서술적 prose 조언보다 모델 교체에 강건하다 — "'factual 구조는 전이되나 prose 전략은 전이 안 됨'(2604.25850), AdaCoM의 '유사 능력 에이전트 간 전이가 최선'이 시사하듯, 하네스가 모델·태스크·도메인을 넘어 얼마나 이식되는지가 미해결." [외부: harness-paper §6 미해결과제4 — 원 논문 미대조] → 2026-11-01 원문 대조(2604.25850 부분만): 문장은 실재한다 — "Ablations localize the gain to tools, middleware, and long-term memory rather than the system prompt, suggesting factual harness structure transfers while prose-level strategy does not." [arxiv preprint, 2026-04, v4]. 단 논문의 '구조'는 도구·미들웨어·장기 메모리이고 시스템 프롬프트가 아니다 — 스킬 본문 안의 체크리스트 > prose 로 옮기는 아래 함의는 **fz 의 추론**이다. AdaCoM 은 arXiv ID 가 없어 [미검증: 원문 미취득]. 함의(추론): 스킬 작성 시 절차적 체크리스트 > prose 조언, 모델 교체·재배선(예: Fable 5) 시 스킬 회귀 점검 축으로 활용. ⚠️ 근거 등급 낮음 — 2604.25850은 배경 논문(서베이 CONFIRMED 86편 밖). 기존 원칙 보강이지 신규 규칙 아님.

### Level 3: References (필요 시 Read)

- `modules/*.md`, `guides/*.md` 등 공유 파일
- Claude가 Read 도구로 직접 읽는다 (자동 로딩 아님)
- **1단계 깊이만**: SKILL.md → ref.md (O), ref.md → detail.md (X)
- 100줄 이상 파일에는 목차를 포함한다
- **플러그인 루트 상대 경로**: `modules/build.md` (not `../../modules/build.md`)

### 디렉토리 구조 예시

```
skills/fz-code/
├── SKILL.md          ← Level 2 (500줄 이하)
└── (단순 스킬은 하위 디렉토리 없음)

modules/      ← Level 3 (공유 모듈)
├── gates.md
├── cross-validation.md
├── mode-gate.md
└── ...

guides/       ← Level 3 (공유 가이드)
├── prompt-optimization.md
├── agent-team-guide.md
└── ...
```

---

## 4. 프롬프트 작성 최적화 원칙

§2(Description), §3(Progressive Disclosure)에서 다루지 않은 핵심 원칙.
상세 Before/After 예시와 이론: `guides/prompt-optimization.md` 참조.

### 원칙 1: Claude가 모르는 것만 추가

일반 지식을 반복하면 토큰만 소비하고 Context Rot을 가속한다.
프로젝트 고유 정보(네이밍 규칙, 아키텍처 결정, 내부 API 사용법)만 포함한다.

```
BAD:  "Swift의 struct는 값 타입이고 class는 참조 타입입니다..."
GOOD: "이 프로젝트에서 ViewModel은 class (RIBs Interactor 내장), View 데이터 모델은 struct"
```

### 원칙 4: 자유도를 작업 위험도에 맞춰라

| 위험도 | 자유도 | 지시 방식 |
|--------|--------|-----------|
| 높음 (DB, API breaking) | 낮음 | 정확한 스크립트, 명령어 그대로 실행 |
| 중간 (기능 구현) | 중간 | 패턴 제시 + 변형 허용 |
| 낮음 (탐색, 문서화) | 높음 | 가이드라인만 제시, 판단 위임 |

### 원칙 4a: 원칙+이유로 프레이밍

"X이면 Y를 하라" 대신 "Z를 추구하라. 이유: W"로 작성한다.
이유는 **한 절로 짧게** 쓴다. 경위와 실측 이력은 본문에 싣지 않는다 — "State what to do rather than narrating how or why" [verified: https://code.claude.com/docs/en/skills 2026-12-23].
Claude는 이유에서 유사 상황으로 일반화한다. 체크리스트 행 추가 충동이 들면, 원칙 하나로 대체한다.

```
BAD:  "continuation bridge가 있고 native async가 있으면 → bridge를 제거하라"
GOOD: "동일 동작을 가장 적은 코드로 표현하는 것이 진짜 최소 변경이다."
```

### 원칙 5: Few-shot 예시 > 장문 설명

3줄의 BAD/GOOD 대비 예시가 30줄의 설명보다 효과적이다.

- `## Few-shot 예시` 섹션에 BAD/GOOD 대비 쌍 ≥3개 포함
- BAD: 잘못된 접근 + 왜 나쁜지 (→ 주석)
- GOOD: 올바른 접근 + 왜 좋은지 (→ 주석)
- 엣지 케이스 최소 1개 포함
- `<example>` 태그 또는 코드 블록으로 구분

```
BAD (구조 분해 부족):
Step 1: OrderDetailRIB 만들기
→ 영향 분석 없음, Step이 막연

GOOD:
Step 1: OrderDetailBuilder 생성 (DI: OrderRepository, ReceiptCacheUseCase)
→ 의존성 명시, 생성 대상 구체적
```

### 원칙 6: 피드백 루프 내장

생성만 하고 검증하지 않으면 오류가 누적된다.

- Gate 조건을 체크리스트 형태로 명시한다
- 실패 시 구체적 행동을 명시한다 (재시도/스킵/에스컬레이션)
- "validate → fix → repeat" 패턴을 적용한다
- 최대 반복 횟수를 설정한다 (무한 루프 방지)
- **Gate는 절차적 강제**: 스킵 불가. 실패 시 해당 단계를 "완료"로 표시할 수 없다 (`modules/cross-validation.md` 참조)
- **Evaluator-Optimizer 패턴**: stress-test 등에서 Critical 2개+ 발견 시 자동 재작성 (최대 2회). 초과 시 사용자 에스컬레이션
- **모호한 언어** — Claude가 지시를 임의로 해석하여 일관성 없는 결과를 낸다: 모호한 표현 → 구체적 동사 + 검증 가능한 조건

```
BAD:  "코드 품질을 확인하라"
GOOD: "빌드 성공 여부를 xcodebuild로 검증하라. 실패 시 에러 메시지를 분석하고 수정하라."

BAD:  "적절히 처리하라"
GOOD: "에러 시 테이블의 폴백 전략을 순서대로 실행하라."

BAD:  "테스트를 돌려라"
GOOD: "편집할 때마다 테스트를 돌려라"
```

마지막 예는 한 번 하는 일과 매번 하는 일의 구별이다. 스킬 본문은 부를 때 한 번 실리고 다시 읽히지 않으므로, 과제 내내 지킬 지침은 전체에 걸리는 문장으로 쓴다 [verified: https://code.claude.com/docs/en/skills 2026-12-23].

### 원칙 8: 과격 표현 제거 (instruction-following 일관성)

절대 규칙은 그대로 적용되므로 **적용 범위와 이유**로 바꿔 쓴다.

- **Fable 5.2 (Lead)**: "never" 를 예외 없는 금지로 읽는다. 판단을 맡길 일은 조건과 승인으로 쓴다 [verified: https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/prompting-claude-fable-5-2 2026-12-23]
- **Opus 5.6 (워커)**: 다른 에이전트의 경고를 규칙으로 여기고 일을 덜 끝낼 수 있다 [verified: https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/prompting-claude-opus-5-6 2026-12-23]. 앞 워커의 경고는 확인할 것으로 적어 넘긴다
- 좁은 과제에는 범위를 명시로 제약한다 [verified: https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/prompting-claude-opus-5 2026-12-23]

```
BAD:  "CRITICAL: You MUST ALWAYS use this tool"
GOOD: "Use this tool when reading or modifying files"
```

- "CRITICAL", "MUST ALWAYS", "NEVER EVER" → 자연스러운 표현으로 대체
- Anti-laziness가 필요하면 SKILL.md가 아닌 user prompt 쪽에 배치
- Gate 체크를 건너뛰거나 검증 없이 완료를 보고하면:
  - 매번 지켜야 하는 규칙은 hook 으로 옮긴다. hook 은 Claude 가 스킬을 따르고 있는지와 무관하게 이벤트마다 돈다 [verified: https://code.claude.com/docs/en/skills 2026-12-23]
  - GPT-6 Astra 글(현행 Sol 적용은 [미검증])은 강한 경계 문구 대신 완료 기준을 먼저 정하라고 한다 — "This is where it helps to define completion before starting." [verified: https://developers.openai.com/blog/rethinking-skills-and-prompts-for-gpt-6-astra]
- 참조: `guides/prompt-optimization.md` 동일 원칙 8 (instruction-following 일관성 상세)

### 원칙 9: 추론 과정을 응답에 쓰라고 하지 않는다

"사고 과정을 보여라" 류 지시는 거절(`reasoning_extraction`)을 부를 수 있으니 지운다 [verified: https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/prompting-claude-fable-5-2 2026-12-23]. 결론의 근거(파일:줄 · 실행 결과)를 요구하는 것은 다르다(fz 해석).

---

## 5. provides/needs 체인 설계

`/fz` 오케스트레이터가 provides/needs로 동적 파이프라인을 구성한다.

### 기존 토큰 레지스트리

전체 목록은 `templates/skill-template.md`의 레지스트리 섹션 참조.

### 설계 규칙

| 규칙 | 설명 | 예시 |
|------|------|------|
| `needs: [none]` | 진입점 스킬 | fz-plan, fz-search, fz-fix |
| `needs: [planning]` | 선행 스킬 필요 | fz-code (fz-plan 이후) |
| 새 토큰 추가 시 | 레지스트리에도 반드시 추가 | `templates/skill-template.md` |
| 순환 금지 | A→B→A 형태 불가 | provides/needs 그래프 DAG 유지 |

### 파이프라인 매칭 흐름

```
사용자 요청
  → /fz intent 분석
  → registry 매칭 (modules/intent-registry.md)
  → 사전 정의 파이프라인 (modules/pipelines.md) 매칭
  → 미매칭 시 provides/needs 그래프로 동적 구성
```

---

## 6. intent-triggers 작성법

### 규칙

1. 한국어 + 영어 각각 1줄 이상 작성한다
2. 정규식 패턴을 사용한다 (`|` 구분)
3. 다른 스킬과 중복을 최소화한다
4. 구체적 키워드를 우선한다 (일반적인 단어는 충돌 위험)

### 예시

```yaml
metadata:
  intent-triggers:
    - "계획|설계|아키텍처|요구사항"     # 한국어
    - "plan|design|architect"            # 영어
```

### 나쁜 예시

```yaml
metadata:
  intent-triggers:
    - "코드|개발"        # 너무 광범위 — fz-code, fz-fix, fz-review 모두 해당
    - "help|do"          # 의미 없음 — 모든 요청에 매칭
```

### 중복 체크 방법

```bash
/fz-manage check   # intent-triggers 중복 검증 (항목 #4)
```

**해결 절차:**
1. 중복 키워드 식별 (예: "코드"가 fz-code, fz-fix, fz-search에 동시 존재)
2. 각 스킬의 핵심 키워드와 공유 키워드를 분리
3. 공유 키워드를 더 구체적인 표현으로 교체
4. description의 부정 트리거로 상호 경계 명시

> 비슷한 스킬이 함께 깔리면 5회 중 1회는 다른 스킬이 대신 돌았다 [arxiv preprint, 2026-10: 2610.11647v2]

---

## 7. 에이전트 배치 설계

### 언제 에이전트를 띄우는가?

만드는 일은 Lead 가 끝까지 한다. 에이전트는 세 자리에만 둔다.

| 자리 | 누가 | 정본 |
|------|------|------|
| 만들지 않은 쪽의 검토 | GPT, 못 쓰면 새 Claude. 구조 신호면 구조 눈 하나 더 | `modules/mode-gate.md` |
| 깊은 실행 | 사용자가 `--deep` 을 말했을 때 Workflow 스크립트 | `modules/mode-gate.md` § 깊은 실행 |
| 긴 자료 읽기와 정해진 조작 | Sonnet, 동시에 넷까지. 사실만 돌려받고 판단은 Lead | `modules/source-reading.md` § 맡길 때 |

### Workflow 안의 에이전트

⛔ **스킬 YAML 에 `team-agents` 를 적지 않는다** — Workflow 를 쓸 때의 구성은 **스크립트가 소유**한다 (정본: `modules/governance.md` § Truth-of-Source):

```js
// workflows/{skill}-{pattern}.js
await agent(prompt, { label: 'stage1-arch', agentType: 'fz:review-arch',
                      model: 'opus', effort: EFFORT, schema: ArchSchema })
```

- 에이전트 파일은 `agents/`에 존재해야 한다
- 에이전트 목록 · 스크립트 목록: `modules/native-agents.md` · `guides/agent-team-guide.md` § 3

---

## 8. 모델 전략

| 역할 | 모델 | 근거 |
|------|------|------|
| Lead (오케스트레이터) | fable | 최종 판단, 게이트 실행 |
| Workflow 병합 판단 | fable | capability-sensitive 단일 호출 (정적 1곳, lint `EXPECTED_FABLE=1`) |
| 판단하는 눈 · 리뷰 렌즈 | opus | 계획·코드·구조 검토 품질 |
| 단순 (retrieval·breadth) 워커 | sonnet | 비용 효율, 충분한 품질 |
| haiku | **미사용** | 프로젝트 정책 |

### 배정 규칙

- 만드는 일은 Lead(세션 모델)가 한다
- 에이전트 모델은 **작업 실질 기준** 배정: 판단하는 검토·비평 = opus / 단순 retrieval·breadth = sonnet
- 병합 판단(search-cross-verify)만 fable (정적 1곳 고정, lint `EXPECTED_FABLE=1`)
- 상세·근거: `guides/model-guide.md` § 5 (fz 생태계 적용 전략)
- 모델 세대를 옮길 때의 순서: `guides/model-migration.md`

---

## 9. fz 생태계 통합 체크리스트

새 스킬을 추가할 때 아래 항목을 모두 확인한다.

### 필수 항목

- [ ] `templates/skill-template.md` 기반으로 작성했는가?
- [ ] description에 무엇/언제/언제 아닌지/키워드가 모두 포함되었는가?
- [ ] provides/needs가 기존 체인과 정합하는가?
- [ ] intent-triggers가 기존 스킬과 중복이 없는가?
- [ ] `/fz-manage check` 전체 통과하는가?
- [ ] ⛔ **작성자 환경에만 있는 것을 넣지 않았는가?** (아래 § 이식성)

### 이식성 — 플러그인은 배포물이다

읽는 사람은 작성자의 디렉터리도, 메모리 파일도, 어떤 저장소를 다뤘는지도 모른다. 그 사람에게 의미가 닿지 않는 것은 넣지 않는다.

| ⛔ 넣지 않는다 | ✅ 넣어도 된다 |
|---|---|
| 작성자 홈·작업 폴더 절대경로 | 플러그인 루트 기준 상대경로, `{WORK_DIR}` 같은 플레이스홀더 |
| 개인 메모리 파일의 *내용* | 메모리 *체계*를 설명하는 서술 |
| 특정 저장소의 코드·경로·티켓 고유 데이터 | **상황 예시** — 무슨 일이 일어나는지 보여주는 정도 |
| 실행 산출물 원본 | 판정 필드만 남기고 식별자를 치환한 fixture |

경계는 **"작성자 환경을 몰라도 이해되는가"** 하나다. `Interactor`가 `actor`의 부분 문자열이라 grep이 오탐한다는 설명은 프레임워크 표준 용어라 통하고, 그 오탐이 어느 PR에서 났는지는 통하지 않는다.

```bash
git grep -n "$HOME" -- 'skills/*' 'modules/*' 'guides/*'   # 0건이어야 한다 (셸이 확장하므로 실경로만 잡힌다)
```

⚠️ 작업 로그(`experiment-log.md` — 프로토콜만 싣는다 · 측정 기록은 저장소 밖 `${FZ_RUN_STATE:-~/.fz/runs}/experiment-log.md`)와 승격 원장도 예외가 아니다. 관측 사례는 예약 번호 자리표시자(0 으로 시작하는 3~5자리)나 합성 이름으로 가리키고 티켓·PR 식별자와 경로를 쓰지 않는다 — 커밋 훅이 모든 파일의 추가 줄에서 이 꼴을 막는다.

### 품질 평가 항목

- [ ] `/fz-skill eval fz-{name}` Static Analysis FAIL 0개인가?
- [ ] Triggering Test 정확도 ≥90%인가? (fz 실측 현황은 이 목표에 못 미친다 — `guides/skill-testing.md` § 1.1 Triggering Test — 트리거 정확도 측정)
- [ ] `/skill-creator` Eval로 보완 평가를 수행했는가? (권장)

### Utility 스킬 예외

면제 항목과 필수 항목의 정본은 `modules/governance.md` § Utility 스킬 예외다.

### 상황별 항목

- [ ] 파이프라인에 포함되는 스킬이면 `modules/pipelines.md`에 추가했는가?
- [ ] 에이전트를 부르면 `agents/`에 에이전트 파일이 존재하는가? 같은 문안을 셋 이상의 받는 쪽(에이전트 · 스킬 · 워크플로)에 넣으면 받는 쪽마다 가진 도구 · 출력 틀 · 보는 트리 · 지켜졌는지 재는 자리를 먼저 대조하고, 시험 표본은 그 칸 값이 다른 쪽에서 고른다(F-657)
- [ ] 새 provides 토큰을 정의했으면 `templates/skill-template.md` 레지스트리에 추가했는가?
- [ ] 500줄을 초과하면 겹치거나 낡은 문장부터 지우고, 그래도 넘을 때 공유 모듈(`modules/`)로 분리했는가?
- [ ] ⛔ Phase 0 Work Dir Pre-flight가 포함되어 있는가? (`modules/context-artifacts.md` → Work Dir Resolution)
- [ ] 티켓 폴더 컨텍스트 로딩 목록이 SKILL.md 안에 있는가(정본)?

### 프롬프트 최적화 (§4 기반)

- [ ] Claude가 이미 아는 일반 지식을 설명하고 있지 않은가? (원칙 1)
- [ ] 위험도에 맞는 자유도를 설정했는가? (원칙 4)
- [ ] 행동 가이드가 "원칙+이유" 형태인가? if-then 테이블이 아닌가? (원칙 4a)
- [ ] Few-shot BAD/GOOD 대비 쌍이 3개 이상 포함되어 있는가? (원칙 5)
- [ ] 에러 대응 테이블이 포함되어 있는가?
- [ ] 검증 Gate가 내장되어 있는가? (원칙 6)
- [ ] 과격한 표현("CRITICAL", "MUST ALWAYS")을 자연어로 대체했는가? (원칙 8)
- [ ] 추론 과정을 응답에 쓰라는 지시가 없는가? (원칙 9)

### 문서 구조

- [ ] SKILL.md 본문이 500줄 이하인가?
- [ ] Level 3 참조가 1단계 깊이를 넘지 않는가?
- [ ] 모든 파일 참조 경로가 플러그인 루트 상대 경로인가? (`.claude/` prefix 금지)
- [ ] 이 저장소의 파일을 줄 번호로 인용하지 않았는가? § 제목이나 찾을 문구로 적는다(계약 lint #N3)

> 상세 Before/After 예시와 이론: `guides/prompt-optimization.md` 참조.

---

## 10. 스킬 설계 패턴 5가지

스킬이 **무엇을** 하는가의 아키타입. §7의 에이전트 배치(**누가** 맡는가), 교차모델 검증(독립 모델이 **어떻게** 상호검증하는가)과 구별된다. [미검증: 공식 출처를 찾지 못했다]

| 패턴 | 적용 시점 | fz 적용 예시 |
|------|----------|-------------|
| Sequential Workflow | 순서 중요한 다단계 | fz-code (Phase별 순차 구현) |
| Multi-MCP Coordination | 여러 MCP 서비스 조율 | fz-plan (심볼 도구 + 문서 조회 + 단계 분해) |
| Iterative Refinement | 품질 개선 반복 | fz-review (고친 줄 재확인) |
| Context-Aware Tool Selection | 상황별 도구 선택 | fz-search (symbolic vs pattern 자동 선택) |
| Domain-Specific Intelligence | 도메인 지식 임베딩 | fz-peer-review (리뷰 가이드라인 임베딩) |

### Cross-Model Verification (fz 확장 패턴)

기존 5패턴에 추가되는 fz 고유 패턴:

| 패턴 | 적용 시점 | fz 적용 예시 |
|------|----------|-------------|
| Cross-Model Verification | 독립 모델 교차검증 | fz-gpt (GPT CLI로 독립 검증) |

fz-gpt는 GPT CLI의 네이티브 기능(review 모드·exec 의 schema 출력 — 호출은 정문 `scripts/gpt-call.sh <kind>` — 모드 · 스키마는 kind 가 정한다)과
3-Tier 디스커버리 스킬 체인(역할 스킬 6종 — fz-reviewer, fz-architect, fz-guardian, fz-challenger, fz-drift, fz-planner · 정본은 `gpt-skills/` 디렉터리와 `scripts/gpt_kinds.py` 생성 표)을
결합하여 Main Agent와 독립된 교차검증을 수행한다. 역할 스킬은 이름을 밝혀 부른다 — GPT CLI 0.176.0 부터 처음 싣는 스킬 목록에 설명이 없다 [verified: https://learn.chatgpt.com/docs/build-skills 2026-12-23].

---

## 11. Deterministic Script 활용

> "Prefer scripts for deterministic operations" [verified: https://platform.claude.com/docs/en/agents-and-tools/agent-skills/best-practices 2026-12-23]

검증이 중요한 스킬에서는 언어 지시 대신 스크립트를 번들한다.

| 사용 시점 | 예시 |
|----------|------|
| 데이터 형식 검증 | `scripts/validate.py --input {file}` |
| 빌드 결과 파싱 | `scripts/parse_build_log.sh` |
| 패턴 검증 (Anti-Pattern Constraints) | `scripts/check_patterns.sh` |
| GPT 응답 스키마 검증 | `schemas/gpt_review_schema.json` |

### scripts/ 디렉토리 규칙

- `skills/{name}/scripts/`에 배치한다

> **예외 — 소비자가 여럿인 결정론적 검사.** 스킬 2개 이상이 같은 스크립트를 부르면 리포 루트 `scripts/`에 둔다. 스킬 하위에 두면 나머지 소비자가 형제 스킬의 내부를 가로질러 참조하고, 그 스킬을 지우면 무관한 스킬이 깨진다. 예: `scripts/gate_check.py`(fz-plan·fz-code·fz-review) · `scripts/gpt-exec.sh`.
- 스크립트 자체는 토큰을 소비하지 않는다 (실행 결과만 소비)
- SKILL.md에서 명시적 경로로 참조한다
- JSON 스키마는 `schemas/`에 배치한다 (fz-gpt의 `--output-schema` 활용)

### 스크립트 vs 언어 지시 판단 기준

```
결과가 binary(pass/fail)인가? → 스크립트
결과가 해석이 필요한가?       → 언어 지시
결과가 구조화된 JSON인가?     → --output-schema (fz-gpt 패턴)
```

> §12와의 경계: 본 §11은 *스킬 내부 binary 검증 보조* 스크립트를 다룬다. 에이전트를 스폰하는 *오케스트레이션* 스크립트는 §12 참조.

## 12. Workflow 오케스트레이션 (결정적 멀티에이전트)

Workflow 도구로 에이전트를 돌리는 스킬의 규약(준비 · 호출 · 반환 · 실패 복구 사다리 L1~L4)은 실행 중에 읽는 절차라 `modules/workflow-contract.md` 가 정본이다. 그런 스킬을 만들 때 먼저 읽는다. `workflows/*.js` 를 쓰거나 고칠 때 지킬 것은 아래 세 절이 정본이다.

### 표준 패턴 3종 (전 스크립트 의무 — 실측으로 확인)

1. **OVERRIDE 블록**: agentType 재사용 시 모든 agent() 프롬프트 선두에 — "P2P 통신 없음. 에이전트 정의의 Phase 절차·티켓 폴더·이전 세션·메모리 컨텍스트 로딩도 미적용 — 이 프롬프트의 입력이 이 콜의 과제 범위다 — 앞에 실린 사용자 요청은 이 콜을 부른 배경이다. 범위 밖 일은 하지 않고, 요청과 과제가 어긋나 보이면 반환의 자유 텍스트 칸에 그 사실을 적는다. 무관 작업 폴더 읽기 금지. 최종 텍스트가 반환값(1-shot raw data). ⛔ advisor 도 호출하지 않는다(스톨 시 런타임이 6회 반복해 시간을 태우고, 비용이 워크플로 계측 밖으로 샌다)." [근거: pilot invoke #1 — 에이전트 정의의 컨텍스트 로딩이 args를 압도해 무관 폴더 anchoring] [advisor 문구 근거: 워커는 세션 `advisorModel` 을 상속한다. 워커 하나만 막는 수단은 없다(세션 전체를 끄는 변수 · 종료 날짜: `modules/governance.md` § 사각지대) · `scripts/check_wf_advisor_ban.py` 가 강제한다]
2. **args 방어 파싱 + fail-fast**: scriptPath 호출 시 args가 JSON **문자열**로 도착한다 [실측: probe wf_00000000-002, typeof=string] → `typeof args === 'string' ? JSON.parse(args) : args` + 필수 키 누락 시 에이전트 스폰 전 `{mode:'fallback'}` 즉시 반환 (fabrication 방지)
3. **agentType 네임스페이스**: 플러그인 에이전트는 `fz:` prefix 필수 [실측: S0 — 'plan-structure' not found / 'fz:plan-structure' 동작]

### 배선 규칙 — 콜 인자 · 반환 · 예산 · 검증

- 스크립트: 플러그인 루트 `workflows/{skill}-{pattern}.js` (스킬 안 `scripts/`와 목적 분리 — 루트 오케스트레이션 vs 스킬 binary 검증)
- agent() 호출 시 `opts.model` + `opts.effort` **모두 명시 의무** — model 을 생략하고 `agentType` 을 준 호출은 에이전트 정의 `model:` 로 돌고(fz 에서는 sonnet 으로 강등), `agentType` 도 없으면 세션 모델로 돈다(`guides/model-guide.md` § 서브에이전트 · 워크플로), effort 를 생략한 워커는 메인과 같은 모델일 때만 세션 값을 따른다 [verified: https://code.claude.com/docs/en/sub-agents 2026-12-23]. 전체 순서는 `modules/mode-gate.md` § effort. 특정 콜이 effort를 거부하면 그 콜만 effort 제거(model 유지) — 폴백 계약. 제거한 콜은 모델 기본 effort 로 돈다는 점을 결과 보고에 적는다. `scripts/lint-model-explicit.sh`가 model·effort 둘 다 기계 검증 — ⛔ **차단이 아니라 "요청 시 검출"이다.** `/fz-manage check`가 호출할 때만 돌고, 실제 차단은 훅 설치 시에만 성립한다(훅은 `settings.json` = 사용자 소관, 정본: `modules/governance.md` § Hook 최소 강제 권고)
- **effort 값 선택**: 현행 워크플로는 전 호출 `effort: EFFORT` — 값은 args.effort 로 받은 **Lead 세션 effort**(미지정 `'xhigh'` · 2026-10-19 사용자 결정 — `modules/mode-gate.md` § effort). 공식 기본값은 이와 다르다(`guides/llm-references.md` §1).
  - ⚠️ **Lead 를 Opus 5.6 · Sonnet 5.6 으로 바꾸면 `/effort` 로 다시 정한다** — 5.5 에 저장한 값은 넘어오지 않고 [verified: https://code.claude.com/docs/en/changelog 2026-12-23], 워커 전부가 Lead 값을 따른다
  - ⛔ **상수 일괄 교체 금지**: 이전 모델의 값은 옮기지 않고 다시 잰다 [verified: https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/prompting-claude-fable-5-2 2026-12-23] `experiment-log.md` §5.8 ⑥ 의 sweep 실험은 2026-12-24 에 중단됐다(재던 워크플로가 없어졌다). 그 절의 임계와 arm 은 새 실험을 등록할 때 참고로 읽는다. 세대가 바뀔 때 만드는 sweep 행과 남기는 자리는 `skills/fz/references/details.md` § 세대 교체 sweep 행이 정한다(①(frontmatter)은 대상이 아니다). 측정 주체는 `scripts/fz_wf_metrics.py`(stage별 wall·out_tok·thinking·advisor·so_retries) + `scripts/fz_telemetry_report.py --plan-segments`(Lead·GPT 층 분리)다. **워크로드별 sweep 후** 스테이지 성격(생산/판정/탐색)에 맞춰 차등 배정. 미측정 상태의 기본값 = **현행 유지**(2026-10-19 부터 워커 값은 Lead 세션 effort 이므로 이 규칙은 Lead 세션 effort 를 바꿀 때 적용된다).
  - ⚠️ **세션 레벨과 한 세트**: per-call `opts.effort` 를 바꿀 때는 `CLAUDE_CODE_EFFORT_LEVEL` 과 Lead 세션 값을 정하는 `modelSettings` 를 함께 본다. 사용자 설정의 최상위 `effortLevel` 은 현행 모델에서 무시된다 [verified: https://code.claude.com/docs/en/model-config 2026-12-23]. [실측 2026-10-19 1회: per-call `opts.effort` 가 세션 값을 이긴다 — Lead `xhigh` 세션에서 `'high'` 로 부른 워커 transcript effort 6/6 = `high`. env · frontmatter 대비는 미측정이다. 결정 순서의 정본은 `modules/mode-gate.md` § effort]
  - ⛔ **effort로 응답 길이를 줄이려 하지 말 것** — Opus 5에서 effort는 사고량을 조절할 뿐 가시 응답 길이를 신뢰성 있게 줄이지 못한다. 길이는 프롬프트로. [verified: 동 effort 문서]
- ⛔ **`schema` 는 설명을 뺀 4,096자 이하** — 2027-02-16 부터 auto mode 에서 넘으면 그 콜이 `null` 이 된다. 모순인 스키마는 시작 전에 실패하고, 다섯 번 시도해도 맞지 않으면 그 콜이 실패한다(횟수는 `MAX_STRUCTURED_OUTPUT_RETRIES`) [verified: https://code.claude.com/docs/en/workflows 2026-12-23]. 지금 최대는 2,626자다 [fz 실측 2026-12-23]
- ⛔ **반환 배열 최소 길이는 스크립트가 잰다**(F-146) — StructuredOutput 스키마는 항목 수를 재지 못해 출력 상한에 걸린 부분 제출(항목 3/19)이 통과한다. 요구 수를 아는 호출은 args 로 넘기고스크립트가 반환 직후 `length < 요구 수` 면 `{mode:'fallback', reason:'partial-submit: …'}` 로 돌려준다 — 받은 쪽은 분할(L1 — 판별 표 2행) 뒤 다시 부른다
- 반환: `{ mode: 'workflow'|'fallback', ..., metrics: { agentCalls, nullCount, fallbackCount, 완주지표 } }` — 완주지표는 구조에 맞는 명칭(`roundsCompleted` 라운드형 / `stagesCompleted` 스테이지형 = **완전 완주 stage 수**), experiment-log §5.7 해당 스킬 칼럼명과 일치 의무
  - ⛔ `nullCount` 는 **잔존 null** 이다 — 성공한 재시도는 앞 시도의 null 을 세지 않고(재시도도 실패하면 1), `agentCalls` 는 실제 호출 수다(재시도 래퍼 peer-review · swarm 공통)
- budget 가드는 prose 금지·코드 배선 (`budget.total && budget.remaining() < ...`) — **가변 fan-out 스크립트 의무**, 고정-call 스크립트는 '해당 없음' 헤더 명시로 갈음
- 해석 작업(병합·동일성 판정)은 **agent 언어 지시**, binary 규칙(등급 부여·집계)은 **스크립트 코드** — 이 기준을 단계별로 적용
- 검증 oracle: `node scripts/check_wf_syntax.js --root {플러그인 루트}`(AsyncFunction 컴파일 + `export const meta` 첫 문장 + agentType 리터럴의 이름 규칙(`[a-z0-9-]+`)과 `agents/<이름>.md` 실재 — health-check 가 같은 검사를 돈다. ⛔ 직접 `node --check` 는 판별력 0 이고, 함수로 감싼 파싱은 본문이 `})` 로 탈출하면 통과할 수 있어 판정에 쓰지 않는다) + **실 invoke ≥1**

### 추론 품질 3원칙 보존 매핑 (prompt-optimization §다양성)

| 원칙 | Workflow 보존 |
|------|--------------|
| Round 1 독립성 | 초기 생성 호출에 피어 데이터 미주입 (구조적 보장) |
| Task Brief 5요소 | [역할][문제/컨텍스트][목표] + schema(=Deliverable) + OVERRIDE(=Constraints) |
| 합의/불합의 명시 | schema 필드로 표현 (예: mutability/severity + evidence) |

---

## 13. 언어 팩을 더할 때

언어에 매인 지식은 `modules/domains/<언어>/` 폴더와 `modules/domains/README.md` 의 팩 목록에만 넣는다. 있던 스킬 · 모듈 · 에이전트 · 스크립트를 고쳐야 한다면 그 자리에 다른 언어가 남아 있다는 뜻이라 거기부터 중립으로 고친다. 차례는 아래와 같다.

1. `modules/domains/<언어>/pack.json` 을 만든다. 칸 다섯의 뜻은 `scripts/lang_packs.py` 머리에 있다. `words` 에는 코어 문서에 나오면 안 되는 그 언어의 낱말을 적는다
2. 역할 문서는 필요한 것만 만든다. 역할마다의 파일 이름은 `modules/stack-skill.md` § 언어 팩의 표를 따른다. 없는 역할은 건너뛴다
3. 팩 목록에 행 하나를 더한다. `scripts/check_core_neutral.py` 가 폴더와 행을 맞춰 본다
4. 전용 판정이 있으면 `scripts/pack_<언어>.py` 를 만들고 그 언어의 시험은 같은 파일의 `self_test()` 에 둔다(`lang_packs.py --self-test` 가 팩마다 돌린다). 스크립트 수를 적은 문서도 함께 고친다
5. GPT 눈에도 실으려면 `gpt-skills/<역할>/references/domain-<이름>.md` 를 만든다. 첫머리에 적용 조건(`> Read only when …`)과 등급 상한(`ruleSource=plugin-default` · suggestion)을 적는다. 꼴은 `scripts/check_gpt_skill_portability.py` 가 본다

뺄 때는 폴더와 판정 스크립트를 지우고 팩 목록과 `tests/fixtures/docs/` 의 표 셋(`finding-contracts.tsv` · `neutral-allow.tsv` · `layer-allow.tsv`)에서 그 언어의 행을 함께 지운다. 코어의 자체 시험은 팩이 하나도 없어도 돈다.
