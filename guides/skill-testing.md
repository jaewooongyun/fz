# 스킬 테스팅 가이드

> fz-* 스킬의 품질을 측정 가능하게 보장하는 테스트 방법론.
> **근거**: Anthropic Agent Skills 공식 + 검증 기반 테스트 원칙(verifier oracle · fresh-context 검증).
> **Sources (last audited: 2026-12-23 — §1 · §6.4 · §7 · §8) — Tier 1:** code.claude.com/docs/en/{skills, sub-agents, workflows, model-config, env-vars, best-practices, changelog, plugin-evals} · platform.claude.com/.../prompting-claude-opus-5-6 · .../prompting-claude-opus-5-5 · .../prompting-claude-opus-5 · .../effort. 권위 자료 단일 참조점: `guides/llm-references.md`.

---

## 0. 검증 기반 테스트 원칙 (verified)

스킬 테스트의 신뢰성은 세 원칙에서 나온다:

1. **oracle은 객관 pass/fail로** — "looks done" 자가판정은 환각을 통과시킨다. Functional Test의 합격 판정은 test/build exit code·lint·script diff 같은 **실행 가능한 pass/fail**로 닫는다 [verified: code.claude.com/docs/en/best-practices].
2. **검증자 ≠ 구현자** — 스킬 출력을 그 스킬을 만든 컨텍스트가 채점하면 안 된다. **fresh-context 검증자**(별도 세션/에이전트가 diff+기준만 보고 판정)를 쓴다 — 공식 문장은 self-critique 보다 나은 *경향*("tend to outperform")까지만 말한다 [verified: platform.claude.com/docs/en/build-with-claude/prompt-engineering/prompting-claude-fable-5 2026-11-16]. 실증 범위는 아래 근거 문장대로 같은 세션 재검토 대비로 좁혀 읽는다.
   - 근거 문장: 공식 문장은 Fable 5(Legacy) 페이지(platform.claude.com/docs/en/build-with-claude/prompt-engineering/prompting-claude-fable-5)의 "Separate, fresh-context verifier subagents tend to outperform self-critique." [verified: platform.claude.com/docs/en/build-with-claude/prompt-engineering/prompting-claude-fable-5 2026-11-16]. 실증은 약하다 — 새 세션 2차 리뷰(F1 28.6%)가 **같은 세션 2차 리뷰**(21.7%)보다 낫지만, 단일 같은 세션 리뷰(27.1%)와는 유의차가 없다 — "a second review helps only when it happens in a fresh session: CCR (F1 28.6%) outperforms a second review in the same session (SR2, 21.7%)" [arxiv preprint, 2026-03, v2] (arXiv 2603.12123 Cross-Context Review · 단일 저자 · 27.1% 비교는 v2 abstract 에만 있다). '우월'은 같은 세션 재검토 대비로 좁혀 읽는다.

3. **채점하는 쪽도 먼저 시험한다** — 한 플랫폼에서 LLM 심판이 37설정 중 9설정에서 무엇을 보여도 같은 점수를 냈다 [NeurIPS 2026 워크숍(저자 표기) · arxiv 2610.27465v1]. 틀린 출력을 넣어 떨어지는지부터 본다.

> 이 원칙들이 아래 §1~§8 전 절차의 바탕이다.

---

## 1. 테스트 3단계 프레임워크

### 1.1 Triggering Test — 트리거 정확도 측정

스킬이 올바른 쿼리에서 트리거되는지 확인한다.

**절차:**
1. should-trigger + should-NOT-trigger 쿼리 목록을 작성한다 (최소 10개)
2. 각 쿼리를 Claude에 입력하고 스킬 트리거 여부를 기록한다
3. 트리거율을 계산한다: `정확 트리거 수 / 전체 테스트 수`
4. 목표: 관련 쿼리의 90% 이상에서 정확 트리거
   - ⚠️ fz 실측은 이 목표에 크게 못 미친다: `claude -p` Runtime Trigger Eval 13개 스킬 전체 35/81(43%) · should-trigger 0% · should-NOT-trigger 100% · description 을 바꿔도 43%→44% (v2.5 · 2026-03-20 실증 — `skills/fz-skill/references/skill-creator-integration.md` § 적용 범위 및 한계). 목표 수치의 재정의(`claude plugin eval` 채택 여부 — §8.3)는 아직 정하지 않았다. 그 도구로 트리거율을 재는 방법은 §8.3 의 '트리거 정확도 재기' 에 있다

> ⚠️ description 이 모델에 온전히 실리지 않는 원인은 둘이다. ① 목록이 예산(모델 컨텍스트의 1%)을 넘으면 가장 덜 부른 스킬부터 description 이 **통째로 빠지고** 이름만 남는다 — `skillListingBudgetFraction`/`SLASH_COMMAND_TOOL_CHAR_BUDGET` 로 늘린다. ② 예산과 무관하게 항목마다 `description` 과 `when_to_use` 를 합친 글이 1,536자에서 잘린다 — `skillListingMaxDescChars` 로 바꾼다 [verified: https://code.claude.com/docs/en/skills 2026-12-23].

**Few-shot: fz-fix 트리거 테스트**

| 쿼리 | 예상 | 비고 |
|------|------|------|
| "버그 고쳐줘" | trigger | 핵심 유스케이스 |
| "크래시 원인 찾아줘" | trigger | 디버깅 |
| "이 에러 해결해줘" | trigger | 에러 수정 |
| "빌드 실패 고쳐줘" | trigger | 빌드 에러 |
| "새 기능 만들어줘" | NOT trigger | → fz-code |
| "코드 리뷰해줘" | NOT trigger | → fz-review |
| "아키텍처 설계해줘" | NOT trigger | → fz-plan |

**Few-shot: fz-gpt 트리거 테스트**

| 쿼리 | 예상 | 비고 |
|------|------|------|
| "코드 교차검증해줘" | trigger | 핵심 유스케이스 |
| "codex로 리뷰해줘" | trigger | 명시적 도구 지정 |
| "PR 전 최종 검증" | trigger | final 서브커맨드 |
| "계획 검증해줘" | trigger | verify 서브커맨드 |
| "코드 직접 고쳐줘" | NOT trigger | → fz-fix |
| "새 스킬 만들어줘" | NOT trigger | → fz-skill |

#### 트리거되지 않을 때 (Undertriggering)

**증상:**
- 관련 쿼리에서 스킬이 자동 트리거되지 않음
- 사용자가 매번 `/fz-{name}`으로 수동 호출해야 함
- "이 스킬이 있는 줄 몰랐어요" 피드백 발생

**진단:**
1. `/이름` 은 되는데 자동 트리거만 안 되면 frontmatter YAML 부터 본다. YAML 이 깨지면 본문은 실리고 description 은 비어 있다. `--debug` 의 파싱 오류나 `claude plugin validate <스킬 폴더>`(v2.1.233 부터)로 찾는다 [verified: https://code.claude.com/docs/en/skills 2026-12-23]
2. "Ask Claude" 테스트 실행 (§3)
3. Claude가 description을 정확히 인용하는지 확인
4. 누락된 키워드 식별
5. 키워드가 맞으면 목록 예산에 밀려 description 이 빠졌는지 본다(위 ⚠️). 트리거율은 §8.3 의 방법으로 잰다

**솔루션:**

| 원인 | 조치 |
|------|------|
| 키워드 부족 | description에 기술 용어 추가 (한국어+영어) |
| 트리거 구문 협소 | intent-triggers에 동의어/관련어 확대 |
| 너무 전문적 | 일반적인 표현도 포함 ("고쳐줘" + "fix") |

**Few-shot: fz-search description 개선**

```
BEFORE:
  "프로젝트 코드 구조 분석 스킬"
  → "코드 어디 있어?" 쿼리에 트리거 안 됨

AFTER:
  "프로젝트 코드 탐색 + 구조 분석 + 의존성 추적 스킬.
   Use when exploring code structure, tracing symbol dependencies,
   finding architecture relationships.
   Do NOT use for code modification (use fz-fix or fz-code)."
  → "코드 어디 있어?", "구조 분석해줘", "의존성 추적" 모두 트리거
```

#### 과도하게 트리거될 때 (Overtriggering)

**증상:**
- 무관한 쿼리에서 스킬이 활성화됨
- 사용자가 스킬을 비활성화하거나 우회함
- 다른 스킬과 충돌 (의도치 않은 스킬이 선택됨)

**진단:**
1. Triggering Test에서 should-NOT-trigger 실패율 확인
2. intent-triggers 패턴이 너무 광범위한지 검토
3. description에 과격한 표현이 있는지 확인

**솔루션:**

| 원인 | 조치 |
|------|------|
| 광범위한 키워드 | 구체적 키워드로 교체 ("코드" → "코드 탐색") |
| 부정 트리거 부재 | "Do NOT use for X (use Y)" 추가 |
| 과격한 표현 | "MUST", "ALWAYS" 제거 (원칙 8 적용) |
| 수동 호출만 원함 | `disable-model-invocation: true` — Claude 가 스스로 부르지 않고 description 도 목록에 실리지 않는다 |

**Few-shot: 범위 좁히기**

```
BEFORE:
  intent-triggers:
    - "코드|개발|프로젝트"    # 모든 개발 관련 쿼리에 매칭
AFTER:
  intent-triggers:
    - "탐색|구조|의존성|심볼"  # 탐색 전용 키워드로 한정
    - "explore|structure|dependency|symbol"
```

### 1.2 Functional Test — Given/When/Then 형식

스킬이 유효한 출력을 생성하는지 확인한다.

**테스트 요소:**
- 유효 출력 생성 확인
- 에러 핸들링 동작 확인
- 엣지 케이스 커버리지

> ⭐ **합격 oracle (§0-1)**: "Then"은 가능한 한 객관 pass/fail로 기술한다 — "빌드 통과"(exit code), "lint 0 경고", "Gate 체크리스트 N/N". 주관 판정("잘 동작함")은 fresh-context 검증자(§0-2)에 맡긴다.

**Few-shot: fz-code Functional Test**

| Given | When | Then |
|-------|------|------|
| 계획 문서가 존재 | `/fz-code "Phase 1 구현"` | Phase별 코드 생성 + 빌드 통과 |
| 계획 없이 호출 | `/fz-code "구현해줘"` | 계획 부재 경고 + fz-plan 안내 |
| 빌드 실패 발생 | 구현 중 컴파일 에러 | 에러 분석 + 자동 수정 시도 (최대 3회) |

**Few-shot: fz-gpt Functional Test**

| Given | When | Then |
|-------|------|------|
| Git diff 존재 | `/fz-gpt review` | `scripts/gpt-call.sh review --base` 실행 + 이슈 보고 |
| GPT CLI 미설치 | `/fz-gpt review` | 정문 exit 18 `GPT-OFF` 감지 + `[GPT 미사용 — CLI 없음]` 표기 — 단계 스킬 안이면 새 Claude 가 대신 본다(`modules/mode-gate.md`) |
| major 이상 이슈 발견 | `/fz-gpt final` | `final-deep`(같은 세션 심화) · `final-da`(DA 패스) 실행 — 조건 `major > 0`, 정본 `modules/fz-gpt-subcommands-aux.md` § final -- PR 전 최종 리뷰 |
| 3-Tier 스킬 부재 | `/fz-gpt verify` | Tier 3 인라인 프롬프트로 폴백 |

### 1.3 Performance Comparison — Before/After 비교

스킬 없이 vs 스킬 있을 때를 비교 측정한다. 두 쪽 모두 **새 세션**에서 잰다 — 스킬을 쓰던 세션의 문맥은 지시의 빈틈을 가린다. 플러그인 스킬의 '스킬 없이' 쪽은 `claude plugin eval`(§8.3)이 만든다. 마켓플레이스로 설치한 플러그인의 스킬에는 `skillOverrides` 가 듣지 않는다 [verified: https://code.claude.com/docs/en/skills 2026-12-23].

**측정 항목:**
- 메시지 수 (API 라운드트립)
- 토큰 소비량
- 작업 완료율
- 사용자 개입 횟수

**비교 테이블 템플릿:**

| 항목 | 스킬 없이 | 스킬 있을 때 | 개선율 |
|------|----------|-------------|--------|
| 메시지 수 | {N} | {M} | {%} |
| 토큰 소비 | {X}K | {Y}K | {%} |
| 작업 완료 | {성공/실패/부분} | {성공/실패/부분} | — |
| 사용자 개입 | {N}회 | {M}회 | {%} |
| API 실패율 | {N}% | {M}% | {%} |

---

## 2. 성공 기준 템플릿

### 2.1 정량 기준

| 기준 | 목표 | 측정 방법 |
|------|------|----------|
| 트리거 정확도 | ≥90% | §1.1 Triggering Test (fz 실측 현황 — §1.1 절차 4 의 ⚠️) |
| 도구 호출 효율 | 불필요 호출 ≤2개 | 실행 로그 분석 |
| 실패율 | ≤10% | 10회 반복 실행 |
| Gate 통과율 | 100% (필수 Gate) | Phase별 체크리스트 확인 |

### 2.2 정성 기준

| 기준 | 확인 방법 |
|------|----------|
| 사용자 개입 불필요 | 정상 케이스에서 추가 질문 없이 완료 |
| 세션 간 일관성 | 동일 입력에 대해 3회 실행 시 동일 결과 구조 |
| 올바른 스킬 위임 | Will Not 영역 요청 시 정확한 대안 스킬 안내 |
| GPT 검증 일관성 | fz-gpt 교차검증 결과와 fz-review 결과 일치도 ≥80% |

---

## 3. "Ask Claude" 디버깅 기법

스킬이 기대대로 작동하지 않을 때, Claude 자체를 디버깅 도구로 활용한다.

### 방법

1. Claude에게 질문한다:
   ```
   "fz-{name} 스킬은 언제 쓰는 거야?"
   ```

2. Claude의 응답을 분석한다:
   - description을 정확히 인용하는가?
   - 핵심 유스케이스를 올바르게 설명하는가?
   - 부정 트리거(Do NOT use)를 정확히 인식하는가?

3. 누락된 트리거 키워드를 발견한다:
   - Claude가 특정 유스케이스를 언급하지 않으면 → description에 해당 키워드 부재
   - Claude가 잘못된 유스케이스를 언급하면 → description이 모호함

4. description을 조정하고 재테스트한다

### Few-shot: fz-gpt Ask Claude 디버깅

```
Q: "fz-gpt 스킬은 언제 쓰는 거야?"
A (기대): "GPT CLI를 통한 독립적 코드/계획 검증... gpt-call.sh review, gpt-call.sh verify..."
A (문제): "코드를 수정할 때 쓰는 스킬입니다" ← 잘못된 인식!
→ description에 "검증만 수행, 코드 수정 안 함" 강화 필요
```

### 반복 루프

```
description 조정 → "Ask Claude" 질문 → 인식 확인 → 트리거 테스트 → 반복
```

---

## 4. 스킬별 테스트 스펙 템플릿

YAML 기반으로 테스트 케이스를 정의한다. SKILL.md에 직접 포함하거나 별도 파일로 관리한다.

> 표(markdown table) 형식도 허용 — §1.1/§1.2 예시 및 기존 스킬(fz-memory) 컨벤션. 필드(triggering should/should-NOT · functional Given/When/Then · type · oracle) 충족이 기준.

### 형식

```yaml
test-spec:
  name: fz-{name}
  version: 1.0

  triggering:
    should-trigger:
      - query: "{트리거 쿼리 1}"
        reason: "핵심 유스케이스"
      - query: "{트리거 쿼리 2}"
        reason: "보조 유스케이스"
    should-not-trigger:
      - query: "{비관련 쿼리}"
        redirect: "fz-{other}"
        reason: "스킬 범위 밖"

  functional:
    - given: "{초기 조건}"
      when: "/fz-{name} \"{입력}\""
      then: "{예상 결과 — 가능하면 pass/fail oracle}"
      type: normal

    - given: "{엣지 조건}"
      when: "/fz-{name} \"{입력}\""
      then: "{예상 결과}"
      type: edge-case

    - given: "{실패 조건}"
      when: "/fz-{name} \"{입력}\""
      then: "{에러 핸들링}"
      type: failure

  performance:
    baseline:
      messages: null      # 스킬 없이 측정
      tokens: null
    with-skill:
      messages: null      # 스킬 있을 때 측정
      tokens: null

  success-criteria:
    trigger-accuracy: "≥90%"
    gate-pass-rate: "100%"
    failure-rate: "≤10%"
```

### GPT 스킬 테스트 스펙 예시

```yaml
test-spec:
  name: fz-gpt
  version: 1.0

  triggering:
    should-trigger:
      - query: "codex로 리뷰해줘"
        reason: "명시적 도구 호출"
      - query: "교차검증 실행"
        reason: "핵심 기능"
      - query: "PR 전 최종 검증해줘"
        reason: "final 서브커맨드"
    should-not-trigger:
      - query: "코드 직접 수정해줘"
        redirect: "fz-fix"
        reason: "검증만 수행"

  functional:
    - given: "Git diff 존재, GPT CLI 설치됨"
      when: "/fz-gpt review"
      then: "gpt-call.sh review 실행 + 이슈 리포트 생성"
      type: normal

    - given: "GPT CLI 미설치"
      when: "/fz-gpt review"
      then: "정문 exit 18 GPT-OFF 감지 + [GPT 미사용 — CLI 없음] 표기 (직접 부른 실행이라 대신 보는 눈이 없다)"
      type: edge-case

    - given: "3-Tier 디스커버리에서 Tier 1 부재"
      when: "/fz-gpt verify"
      then: "Tier 2 → Tier 3 순차 폴백"
      type: edge-case
```

---

## 5. 테스트 실행 가이드

### 단계별 실행

```
1. Triggering Test 먼저 실행
   → 트리거 정확도 <90% → description 수정 후 재테스트

2. Functional Test 실행
   → 실패 케이스 → Phase/Gate 로직 검토

3. Performance Comparison 실행
   → 개선 미달 → 스킬 구조 재검토

4. GPT 교차검증 (fz-gpt 대상 스킬인 경우)
   → /fz-gpt verify로 스킬 로직 독립 검증
```

### Step 경계 검사 — 플러그인 저장소를 고칠 때

`/fz-code` 로 이 저장소를 고칠 때 Step 마다 돈다. 앱 저장소 작업에는 해당 없다.

- 플러그인 저장소 작업이면 Step 적용 뒤 고치는 트리의 루트에서 `bash scripts/health-check.sh --preflight`(수 초짜리 정적 묶음 — 표면 호칭 · 인벤토리 수 · 배선 대조 · 작업 트리 누수 등) — FAIL 줄은 다음 Step 전에 고치거나 그 Step 이 남긴 것으로 기록한다 · 통과 기록을 남기지 않는다(출하 게이트 아님 · Step 경계 전체 health 생략 결정과 별개인 빠른 묶음) (F-1237)
- health-check 는 자기가 놓인 트리를 검사한다 — 로드된 판의 경로(`FZ_PLUGIN_ROOT`)로 부르면 고친 트리가 아니라 로드본을 검사하고 초록이 된다(F-1301)
- 사본 예행의 첫 줄은 그 사본 루트의 `bash scripts/health-check.sh --preflight` 다 — 손으로 고른 검사는 그 뒤에 더한다(F-1311)
- 플러그인 저장소 작업이면 Step 경계의 health 검사를 표적 테스트 통과로 갈음하지 않는다 — 그 Step 이 바꾼 파일(옮긴 파일은 옛 경로도)만으로 `{ git diff --name-status HEAD -- {그 파일…}; git ls-files --others --exclude-standard -- {그 파일…} | awk '{print "A\t" $0}'; } > {WORK_DIR}/code/changed.txt` 뒤 같은 트리의 루트에서 `bash scripts/health-check.sh --step --changed-from {WORK_DIR}/code/changed.txt`(⛔ 경로 없이 넘기면 앞 Step 차이가 쌓여 infra 가 한 번 들어온 뒤 매 Step 이 전체 약 27분이다 · F-1038). 옮기거나 지운 Step 이면 선택기가 전체(`move-or-delete`)를 고르고 그대로 돈다(F-512 — 이동 단계의 기준선 lint 실패를 다음 작업자가 전체 실행에서야 잡았다). 다른 사유로 전체가 나오면 `--step` 이 전체 경로의 정적 행을 그대로 돌고 회귀 오라클만 바꾼 파일 이름을 적은 러너 · 바꾼 러너 · `# @content-inputs:` 표지 golden 과 바꾼 스크립트 self-test 로 좁힌다(F-1059 — preflight + self-test 손 갈음이 golden 3 · 판독기 lint 를 놓쳤다). exit 2 에 `HEALTH-SELECT full 좁힘 불가 — … · 전체 실행 필요` 줄이 있으면 그 Step 트리로 전체 health-check 를 돈다(작업을 막지 않게 그 커밋의 사본에서 백그라운드로 돌려도 된다 · 동시에 하나). exit 2 인데 그 줄이 없으면 선택기 계약 오류로 보고한다 — 조용히 전체 · 손 갈음으로 바꾸지 않는다. 좁힌 실행은 통과 기록을 남기지 않아 출하 게이트는 전체를 다시 돈다
- 파일이나 점검을 지우는 Step 은 지우기로 정하기 전에 넷을 본다(F-1355): 지운 사본의 `--preflight` · 지울 파일을 여는 설정 파일(훅 등록 · 러너 목록) · 지울 파일 이름과 없어질 점검 행 이름의 `git grep -nF '<이름>' -- scripts tests` · 커밋한 새 클론에서 돈 관련 시험. 작업 트리에는 무시 파일이 남아 없는 파일을 읽는 시험도 통과할 수 있다
- health 선택 · 사슬 판정을 좁히는 Step 이면 측정 절의 "끊긴 고리" 분모는 `python3 scripts/health_select.py --edge-diff <고치기 전 health_select.py>` 의 `lost=` 다 — 깊이가 사라진 파일마다 증인 사슬 하나를 고른 표본을 전수로 부르지 않는다(F-1102)

### 출하 전 전체 점검 — 플러그인 저장소

- 순서의 정본은 저장소 `CLAUDE.md` § 릴리즈다. 커밋 전의 전체 통과는 기록되지 않아 게이트가 처음부터 다시 돈다 — 시작 때 `HEALTH-PASS-NOTE` 줄이 나오면 끊고 커밋부터 한다(F-1317)
- 전체 점검은 같은 머신에서 다른 무거운 실행(게이트 묶음 · 다른 트리의 점검 · GPT 실호출)과 겹치지 않는다 — 시간 민감 러너가 부하로 실패해 처음부터 다시 돈다. 시작 때 `HEALTH-OVERLAP` 줄이 나오면 그 실행이 끝난 뒤 단독으로 띄운다(F-1285)
- 배경으로 띄웠으면 그 출력의 첫 줄들을 같은 턴에 한 번 읽는다 — 위 두 줄은 시작할 때 나오므로, 끝나기를 기다리면 버릴 실행을 끝까지 돌린다(F-1351)
- 릴리즈 노트 검증 절의 검사 행 수는 결과 표 바로 뒤 `HEALTH-ROWS rows=… pass=… other=…` 줄을 그대로 인용한다 — 출력에서 ✅ 로 시작하는 줄을 세면 표 밖 총평 줄이 섞인다(F-1222)

### 회귀 테스트

스킬 수정 후 반드시 기존 테스트를 재실행한다:
- description 변경 → Triggering Test 재실행
- Phase/Gate 변경 → Functional Test 재실행
- 모듈 참조 변경 → 참조 무결성 확인 (`/fz-manage check`)

### 문서 계약은 존재와 부재를 쌍으로 (F-025)

옛 문구를 새 문구로 바꾼 변경의 문서 계약은 **존재 검사(새 문구가 있다)와 부재 검사(옛 문구가 없다)를 쌍으로** 둔다. 존재만 보면 새 문구를 덧붙이고 옛 문구를 남긴 상태도 통과한다. fz 의 문서 계약 표(`tests/fixtures/docs/finding-contracts.tsv`)는 `has` · `lacks` 로 이 쌍을 적는다.

### 테스트가 자기 이름의 축을 보는가 — 값싼 검출 9항 (F-122)

새 self-test 셀 · 회귀 fixture 를 쓸 때 대조한다 — 테스트가 자기 이름의 축을 보지 못하는 실패를 막는 항목이다.

1. **방어선을 개별로 제거해** 각각 어느 테스트가 잡는지 확인한다. 통합 주입은 총계만 보여 "N종 중 M종만 관측"을 숨긴다(판정 표: `guides/harness-engineering.md` §5.6)
2. 같은 exit 을 내는 검사가 둘 이상이면 결과 코드로 구분하지 않는다 — 거부 *사유*를 assert 한다
3. 테스트의 setup 동작이 관측 대상 밖만 건드리는지 확인한다
4. 타이밍 테스트는 옛 동작의 한계값 2배 이상으로 잡는다
5. `replace` 계열은 치환 건수를 assert 한다. 성공 메시지에 *계산값*이 아니라 *관측값*을 찍는다
6. 수정과 검산은 술어를 공유하지 않는다. 검산이 더 넓은 술어를 쓰고, 수정은 고정점까지 반복한다
7. 경로 · 깊이 · 이름에 패턴을 쓰는 코드는 그 패턴의 **경계마다** fixture 를 만든다
8. "이 축은 관측 불가"라고 쓸 때 **왜 불가인지** 한 번 더 묻는다. 불가 사유가 대상의 *성질*이면 한계이고, 대상의 *결함*이면 고칠 것이다
9. **예외를 넣으면 세 케이스를 만든다** — (a) 예외 없음 (b) 예외 전량 (c) 예외를 가장 넓게 해석한 인접 입력. 1 · 2항은 "구현이 있나"만 묻는다 — 예외가 먹는 입력 집합의 **경계**는 (c)만 잰다(F-122: 두 변이를 다 돌리고도 예외 범위가 과했다)

---

### 검사 식을 넓힐 때 (F-1298)

'고치기 전 트리에서 잡고 고친 트리에서 0' 두 점만 보면 정상 문장에도 걸리는 식이 통과한다. 식의 조건마다 같은 낱말을 다른 뜻으로 쓴 정상 문장을 자체 시험에 하나씩 넣는다. 그다음 조건을 하나씩 되돌려 그 셀이 실패하는지 본다 — 실패하지 않으면 셀이 그 조건을 보지 않는 것이다. 실제 산출물 묶음에 돌려 걸린 줄을 눈으로 읽는 것도 함께 한다.

판독 함수를 고쳤으면 `python3 scripts/judge_corpus_diff.py readers --base <앞 판> --table <작업 폴더>/review/reader-diff.tsv` 를 돌려 표를 읽는다. 저장소에 실제로 있는 줄 · 문서 · 셸 글을 앞 판의 함수와 지금 함수에 함께 읽혀 답이 달라진 입력만 적은 표다. 뜻하지 않은 행이 있으면 식을 되돌리고, 나머지 행에는 처분과 근거를 적는다. 리뷰 마감이 같은 대조를 다시 돌려 빈 처분을 막는다(F-1426). 그 저장소의 파이썬을 돌리는 일이라 저장소 로컬 설정 `fz.maintainer` 가 true 인 체크아웃에서만 돌고, 아니면 직접 돌릴 명령을 낸다. 새 판독 함수는 그 파일의 `READERS` 에 올린다.

## 6. Eval 자동화 — `/fz-skill eval` 연계

`/fz-skill eval`과 `/fz-manage benchmark`가 이 가이드의 테스트 프레임워크를 자동화합니다.

### 6.1 Static Analysis (자동)

YAML + 본문 구조를 자동 검증합니다. `/fz-skill eval`의 8항목 체크리스트가 이것을 실행합니다.

| 검증 항목 | 기준 | 대응 테스트 |
|----------|------|------------|
| Description 품질 | what+when+when-not+한영 | §3 Ask Claude 기법의 자동화 |
| YAML 완전성 | 필수 필드 존재 | §4 test-spec의 전제조건 |
| 크기 제한 | ≤500줄 | Progressive Disclosure 준수 |
| Few-shot 예시 | ≥3개 (BAD/GOOD 쌍) | §1.2 Functional Test 커버리지 |
| Gate 체크리스트 | Phase별 Gate 존재 | §2.1 Gate 통과율 |
| Boundaries | Will/Will Not + 대안 | §1.1 should-NOT-trigger 근거 |
| 과격 표현 | CRITICAL 등 부재 | 프롬프트 최적화 원칙 #8 |
| 에러 대응 | 테이블 존재 | §1.2 failure type 커버리지 |

### 6.2 Triggering Test 자동화 (반자동)

`/fz-skill eval`이 description에서 쿼리를 자동 생성하고 자체 판단합니다.

```
자동 생성 로직:
1. description에서 핵심 키워드 추출 → should-trigger 5개 생성
2. Boundaries Will Not에서 → should-NOT-trigger 3개 생성
3. Claude가 각 쿼리에 대해 "이 스킬이 트리거되어야 하는가?" 자체 판단
4. 결과를 사용자에게 확인 요청
```

이 방식은 §3 "Ask Claude" 기법을 체계적으로 자동화한 것입니다.

### 6.3 Diff Eval

`/fz-skill eval --diff`가 수정 전/후를 비교합니다.

| 비교 항목 | 측정 방법 |
|----------|----------|
| Description 키워드 커버리지 | 수정 전/후 키워드 수 비교 |
| 크기 변화 | 줄 수 증감 |
| 섹션 추가/제거 | 헤딩 기반 diff |
| Static Analysis 점수 변화 | 수정 전/후 8항목 점수 비교 |

### 6.4 리뷰형 스킬 Eval — coverage / verification 2단계 분리 (verified)

fz-review·fz-gpt처럼 *스스로 finding을 내는* 스킬은 단일 점수로 평가하면 recall과 precision이 뒤섞인다. 2단계로 분리한다. Opus 5 페이지의 근거: "If your review prompt says 'only report high-severity issues' or 'be conservative,' the model might follow that instruction literally and report less; ask it to report everything and filter in a separate pass instead" [verified: https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/prompting-claude-opus-5 2026-12-23]. Opus 5.6 페이지에는 리뷰 전용 문장이 없다. 5.6 은 5.5 용 프롬프트를 유지하라 하고 [verified: https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/prompting-claude-opus-5-6 2026-12-23], 5.5 는 Opus 5 패턴을 출발점으로 둔다 [verified: https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/prompting-claude-opus-5-5 2026-12-23]:

1. **coverage 단계**: 스킬이 *모든* 후보 finding을 보고하는지 (불확실·저severity 포함). "be conservative/don't nitpick" 지시를 너무 충실히 따르면 recall이 떨어진다 — coverage 단계에선 필터링 금지.
2. **verification 단계**: 별도 fresh-context 검증자(§0-2)가 각 finding의 실재성·severity를 판정해 선별. recall(coverage)과 precision(verification)을 *다른 단계*에서 측정.

> 측정: coverage = 알려진 결함 N개 중 보고된 수 / verification = 보고 중 실재 비율. 단일 "정확도"로 합치지 않는다.

---

## 7. A/B 비교 프로토콜 — Description 최적화

### 목적

description 변경이 실제 트리거 정확도에 미치는 영향을 측정합니다.

### 절차

```
1. 현재 description 스냅샷 (A 버전)
2. description 수정 (B 버전)
3. 동일 쿼리 세트로 A/B 각각 Triggering Test 실행
4. 정확도 비교 → B가 높으면 채택, 아니면 롤백
```

### 비교 테이블

```markdown
## A/B 비교: fz-{name} description

| 쿼리 | A (현재) | B (수정) | 변화 |
|------|---------|---------|------|
| "{쿼리 1}" | trigger (O) | trigger (O) | 동일 |
| "{쿼리 2}" | NOT (X) | trigger (O) | 개선 |
| "{쿼리 3}" | trigger (O) | NOT (X) | 퇴보 |

A 정확도: 7/8 (87%)
B 정확도: 8/8 (100%)
판정: B 채택
```

### `/skill-creator` 연계

`/skill-creator` 는 공식 마켓플레이스에서 설치하는 플러그인이다(`/plugin install skill-creator@claude-plugins-official`). 이 절의 A/B 에는 두 기능이 맞는다 [verified: https://code.claude.com/docs/en/skills 2026-12-23].
- Version comparison: 스킬의 두 판을 블라인드 A/B 로 견준다
- Description tuning: 트리거돼야 할 프롬프트와 안 돼야 할 프롬프트를 만들어 적중률을 재고 description 수정안을 낸다. 그 안을 B 버전으로 시험한다

케이스 파일(`evals/evals.json`)은 `claude plugin eval`(§8.3)과 서로 읽지 못한다.

```bash
/skill-creator   # description 조정안 받기
# → 제안된 description을 B 버전으로 A/B 비교 실행
```

---

## 8. Task-Outcome Benchmark (실제 repo·실행 검증)

> 등록: EXP-goal-slicing
> 수집: `python3 tests/fixtures/ab/goal-slicing/acceptance.py <run 이 만든 저장소>` · 입력: `tests/fixtures/ab/goal-slicing/` · 표본: 0/4 (2027-01-01)
>
> 큰 목표 대 쪼갠 목표 비교 — 결정 기한 · 상태는 `experiment-log.md` 등록 표

| 칸 | 등록 값 |
|---|---|
| 팔 | B 는 요구를 `/fz:fz-code` 에 통째로 한 번 준다. C 는 같은 요구를 셋으로 나눠, 앞 턴이 유휴가 된 뒤 같은 세션에서 하나씩 준다. 두 팔의 플러그인 트리는 같다 |
| 입력 | `tests/fixtures/ab/goal-slicing/` 의 요구 여섯. C 가 받는 `slices/` 세 파일을 이어 붙인 글이 B 의 요구다 |
| 1차 지표 | `acceptance.py` 가 낸 요구별 통과 수(run 마다 0 ~ 6) |
| 2차 지표 | 네 run 이 모두 6/6 일 때만 `ab_ledger.py tokens` 의 `total_usd`(이 절 지표 표의 '1차 통과분에 한해 비교') (중단 ④ 가 있어 판정에는 쓰이지 않고 기록만 한다) |
| 반복 · 순서 | 팔마다 유효 run 2개. B1 → B2 → C1 → C2, run 사이 1시간 이상 |
| 임계 | 통과 수 바닥 = B1 과 B2 의 통과 수 차, 비용 바닥 = B1 과 B2 의 `total_usd` 차. C 의 통과 수 평균이 B 평균보다 통과 수 바닥의 2배 넘게 많으면 채택한다. 네 run 이 모두 6/6 이면 C 의 `total_usd` 평균이 B 평균보다 비용 바닥의 2배 넘게 낮을 때 채택한다. 그 밖은 지금대로 둔다. 채택은 '큰 요구는 나눠 준다' 는 안내를 넣을지 묻는 자격이다 |
| 중단 | ① B1 · B2 뒤에 두 길이 모두 닫히면 C 를 돌리지 않는다. 통과 수 길은 B 평균에 통과 수 바닥의 2배를 더한 값이 6 이상이면 닫힌다. 비용 길은 B1 · B2 가운데 하나라도 6/6 이 아니거나 비용 바닥의 2배가 B 의 `total_usd` 평균 이상이면 닫힌다. ② B 두 번이 모두 통과한 요구를 C1 이 놓치면 C2 를 돌리지 않고 기각한다. ③ 상한을 넘거나 결정 기한이 지나면 판정 없이 중단으로 닫는다. ④ B1 · B2 가 모두 6/6 이면 C 를 돌리지 않고 '입력 포화' 로 적은 뒤 더 큰 입력으로 다시 잴지 묻는다 |
| 이 절과 다른 점 | 채점은 모델 채점자 없이 `acceptance.py` 로 한다(객관 시험이라 채점자가 필요 없다). 시험은 run 마다 새로 되살린 저장소에서 돌고 따로 sandbox 를 두지 않는다(실험 세션이 같은 코드를 같은 기기에서 이미 돌린다). 요구가 새 기능뿐이라 resolved · regressed 라벨은 두지 않는다 |

두 팔의 입력이 달라 A/B 원장(`experiment-log.md` §5.10)은 이 비교를 무효로 본다. 원장에 넣지 않고 아래 격리 계약과 `tokens` 로 잰다.

스킬이 트리거되느냐(§1)·description이 정확하냐(§7)를 넘어, **스킬이 실제 코딩 결과를 개선하는가**(VALUE 축)를 측정하는 프로토콜. §0의 세 원칙(객관 oracle + fresh-context 검증자 + 채점하는 쪽의 시험)을 실제 과제에 적용한다.

### 왜 별도 절차인가

- `scripts/measure_constraint_load.py`는 COST(무엇이 비싼가)만 측정하고, "제거해도 에러가 안 느는가"(VALUE)는 **paired A/B + 회귀 라벨링이 필요하다**고 스스로 명시한다. §8이 그 VALUE 축이다.
- §6.4(리뷰형 eval)의 coverage/verification은 리뷰 finding의 recall/precision 계약이지 **생성 코드의 task-success oracle이 아니다** — 대체 불가한 별도 갭.

### 지표 계층 (⛔ LOC-primary 금지)

| 계층 | 지표 | 판정 |
|------|------|------|
| **1차 (VALUE)** | task acceptance assertion/test 통과 = 생성 코드 실행 검증 | 객관 pass/fail (§0 원칙 1) |
| **결과** | 회귀 라벨(resolved/regressed) + 완료율 | — |
| **2차 (효율)** | LOC(git diff added-lines) · 토큰 · 시간 | 1차 통과분에 한해 비교 |

> ⛔ 1차 oracle 없이 LOC만 비교하면 "task-outcome"이 아니라 "코드량 비교"다 — 그럴 땐 이름을 낮춰라.

### same-agent A/B 격리 프로토콜 (수동)

- **동일 에이전트**를 skill 유/무로 real public repo @고정커밋에 실제 티켓 수행. **baseline arm 정의 (canonical)**: skill 미적용 동일 에이전트 — 신규 스킬은 without-skill, 기존 스킬 개선은 old-skill(이전 버전); chatty bare 모델 아님
- arm×run마다: 동일 고정 커밋의 **독립 worktree/clone** · 고정 model/effort/tool-budget · 빌드·의존성 캐시 정책 · timeout · **비신뢰 코드 실행 sandbox(safety tier)**
- **오염 탐지 (canonical)**: baseline arm이 skill·always-on 룰셋에 접근 안 했는지 확인 — 플러그인의 SessionStart/SubagentStart 훅이 baseline arm에도 발화해 gap이 0으로 수렴한 오염 사례 있음 (arm 격리 필수). in-session 서브에이전트 A/B(예: skill-creator `--full`)의 오염 판정도 본 절이 single source.
- **채점·집계 계약**: (a) **fresh-context 채점자** — 별도 세션/에이전트가 diff + acceptance test만 보고 판정(§0 원칙 2). 모델이 채점하면 두 arm 의 제시 순서를 섞고, 길이 차를 통제하고, 사람 라벨로 채점자를 보정한다 — 채점 모델은 답의 순서와 긴 답에 치우친다 [verified: https://developers.openai.com/api/docs/guides/evaluation-best-practices 2026-12-23], (b) 오염 감지된 pair = `invalid/exploratory`로 **제외**, (c) task별 (with-skill, baseline) **paired 2×2**: (with pass, baseline fail)=resolved · (with fail, baseline pass)=regressed · 동일 결과=neutral, (d) 완료율 = with-skill pass task 수 / **오염 제외 후 유효 task 수**, (e) `n≥4 → median`은 **2차 효율 지표(LOC·토큰·시간)에만** 적용 — 1차 성공률·회귀는 비율/카운트로 집계. 워크스페이스 보존 → 오프라인 rescore

> ⛔ **이건 방법론이다** — 실측이 필요할 때 이렇게 하라. clone/worktree/sandbox 자동 조립 러너 구축은 `guides/harness-engineering.md` §6 AP1(과잉구조화) 대상이며, 실제 스킬 회귀가 반복 관측된 뒤 사용자 결정으로 착수한다.

### 8.1 effort sweep (§8의 특화 — arm 설정만 다름)

**발동 조건**: 새 모델 전환 시. 현행 워커 모델의 공식 요구는 다시 재라는 것이다 — *"Retest your effort level. A level doesn't produce the same amount of thinking as on Claude Opus 5.5."* [verified: https://platform.claude.com/docs/en/build-with-claude/effort 2026-12-23]. Opus 5 에도 같은 요구가 있다 — *"If you carried effort settings over from an earlier model, run a fresh effort sweep on your evals rather than reusing them"* [verified: https://platform.claude.com/docs/en/build-with-claude/effort 2026-12-23]. 채점·집계·오염 탐지는 §8 계약을 그대로 상속하고, **arm 설정 방법만** 아래로 대체한다.

**낮은 arm 도 넣는 근거**: 가장 낮은 단계에서 시작해 확인된 실패 뒤에만 올리는 방식이 최고 단계 고정과 같거나 나았다 [arxiv preprint, 2026-10: 2610.34491v1]. 믿을 만한 외부 검사가 있을 때의 결과다. fz 워크로드에서 잰 값이 아니므로 이것만으로 effort 를 바꾸지 않는다.

**재실행 항목 먼저**: 모델이 바뀌면 sweep 전에 재실행 항목(`tests/fixtures/quality/replay-*`)부터 다시 잰다 — 케이스 replay-001(옛 실행 기록을 지금의 재실행 성공으로 읽은 사례) · 예산 1회(Lead 단독 · GPT 없음) · 결과는 저장소 밖 실험 기록 §5.9 아래 `재실행 항목 replay-001 <날짜> <통과|실패>` 한 줄. 두 표본이 같은 기준에서 갈리는지는 `check_quality_fixtures.py` 가 health-check 마다 잰다.

**⛔ arm은 세션 레벨로 설정한다 — `workflows/*.js`의 per-call `opts.effort`를 수정하지 말 것** (sweep arm 설정용 규칙이다. 2026-10-19 부터 워크플로는 per-call `opts.effort` 에 Lead 세션 effort 를 싣는다 — 세션 arm 을 바꾸면 워커도 따라간다. 콜마다 값을 싣기 때문이고, effort 를 생략한 다른 모델의 워커는 세션 값을 따르지 않는다 · `modules/mode-gate.md` § effort)

세션(Lead)의 effort 는 위에서부터 처음 해당하는 값이다 [verified: https://code.claude.com/docs/en/model-config 2026-12-23].

| 순서 | 레이어 | 알아 둘 것 |
|---|---|---|
| 1 | `CLAUDE_CODE_EFFORT_LEVEL` | `auto` · `unset` 은 effort 를 보내지 않는다는 뜻이라 arm 값이 아니다 |
| 2 | 세션에서 고른 값 | `/effort` · `/model` 선택기 |
| 3 | `--effort` | 그 세션에만 적용된다 |
| 4 | 저장 설정 | 모델별 저장값(`modelSettings`) 또는 `effortLevel` |
| 5 | 모델 기본값 | Fable 5.2 · Opus 5.5 이후 · Sonnet 5.5 이후 · Haiku 5.5 는 `medium` |

- 사용자 설정 파일의 최상위 `effortLevel` 은 Opus 5.5 · Sonnet 5.5 · Haiku 5.5 · Fable 5.2 와 그 뒤 모델에서 무시된다. 모든 모델에 거는 기본값은 project · local · managed 설정이나 `--settings` 로 준다
- 저장값은 모델마다 따로다. Opus 5.5 에 저장한 값은 Opus 5.6 에 걸리지 않는다
- 스킬 frontmatter `effort` 는 그 턴이 끝날 때까지, 서브에이전트 frontmatter `effort` 는 도는 동안 세션 값을 이긴다. `CLAUDE_CODE_EFFORT_LEVEL` 에는 진다
- `maxEffortLevel` 과 조직 상한은 이렇게 정해진 값도 낮춘다

서브에이전트(워커)는 순서가 따로 있다 [verified: https://code.claude.com/docs/en/sub-agents 2026-12-23].

1. `CLAUDE_CODE_EFFORT_LEVEL`
2. 호출 인자 `effort` — Claude 가 fork 아닌 서브에이전트를 부를 때(v2.1.292 부터)
3. 정의 frontmatter `effort`
4. 그 워커를 띄운 서브에이전트의 `effort`, 또는 스킬 `effort` 처럼 그 턴에만 걸린 값
5. `CLAUDE_CODE_SUBAGENT_EFFORT` — v2.1.315 부터. fork · forked skill · teammate 에는 걸리지 않는다

다섯이 모두 없을 때만 메인 대화와 같은 모델의 워커는 세션 값을, 다른 모델의 워커는 그 모델의 저장값이나 기본값을 쓴다.

Workflow `agent()` 에서 공식으로 확인된 것은 `CLAUDE_CODE_SUBAGENT_EFFORT` 가 기본값으로 걸린다는 것뿐이다 [verified: https://code.claude.com/docs/en/env-vars 2026-12-23]. 콜마다 주는 `opts.effort` 가 세션 값을 이긴 관측은 1회다 — 2026-10-19 Lead 세션 `xhigh` 에서 `opts.effort: 'high'` 로 부른 워크플로 워커의 transcript `effort` 6/6 = `high`. 환경변수 · 정의 · 상한과 겹칠 때는 [미검증: 재지 않음].

> **이유**: 콜마다 주는 `opts.effort` 는 다른 층과 겹칠 때의 순서가 공식 문서에 없고 실측도 1회뿐이라, 그것으로 arm을 가르면 **arm이 실제로 갈렸는지 알 수 없다**. 미검증 메커니즘 위에 측정을 세우지 않는다. `.js` 를 고치지 않고 워커만 가르는 공식 수단은 `CLAUDE_CODE_SUBAGENT_EFFORT` 다. 다만 fz 워크플로는 콜마다 `opts.effort` 를 싣고 있어 둘 중 어느 쪽이 이기는지 먼저 1회 잰다 [미검증: 겹침 미측정].

**⛔ arm 적용 검증 (필수 — 매 run)**: Claude Code는 트랜스크립트 최상위에 `effort` 필드를 기록한다(v2.1.212+). run 직후 확인해 **의도한 arm이 실제 적용됐는지** 대조한다. 불일치 pair는 §8 오염 규칙에 따라 `invalid`로 **제외**.

> **왜 형식이 아닌가** [verified: 실측 CC 2.1.220 · opus-5]: **무효 effort 값은 에러를 내지 않고 조용히 무시된다.** `CLAUDE_CODE_EFFORT_LEVEL=bogus`가 통과하며 하위 층 값이 그대로 남는다 — 검증 없이 env var만 세팅하면 **arm이 갈리지 않은 채 측정이 진행된다.** 기준선을 바꿔 확인함: settings 기본 `medium` + env `bogus` → `medium` 잔존, env `high` → `high` 적용.
> 부수: `--settings`는 사용자 `settings.json`과 **병합**된다(미지정 키는 사용자 값 유지) — A/B 격리 시 의도한 키를 명시할 것. `{}`를 줘도 사용자 값이 살아남는다. 현행 모델에서 살아남는 것은 `modelSettings` 의 모델별 저장값이다 [verified: https://code.claude.com/docs/en/model-config 2026-12-23]. 지금은 모델 기본도 `medium` 이라, 위 확인을 다시 할 때 `medium` 이 남으면 설정값인지 기본값인지 가를 수 없다.
> ⚠️ 재현 함정: 자기 세션 transcript는 계속 쓰이므로 `ls -t | head -1`은 headless run 파일을 못 찾는다 → **파일 집합 diff + 자기 세션 ID 제외**로 신규 파일을 특정할 것.

**⛔ `ultracode`는 arm 값이 아니다**: effort 단계가 아니라 별도 스위치다. `CLAUDE_CODE_EFFORT_LEVEL` 과 `effortLevel` 은 이 값을 받지 않는다 [verified: https://code.claude.com/docs/en/model-config 2026-12-23]. on/off 를 견주려면 effort 를 고정한 채 `--settings` 의 `ultracode` 키로 켠다(effort 를 그대로 두는 것은 v2.1.284 부터). `--effort ultracode` 는 effort 도 `xhigh` 로 바꾸므로 짝 비교에 쓰지 않는다. `-p` 실행에서 실제로 켜지는지는 [미검증: 1회 실측 필요].

```bash
# arm 설정 (택1) — .js 미변경
# ⛔ 비대화식에서 Workflow 를 돌리면 **천장 해제를 같이 준다**. `claude -p` 는 백그라운드
#    작업을 600초에 끊고, 잘린 run 은 exit 0 · 오류 키워드 0건으로 짧은 wall 을 인쇄한다
#    (2026-09-13 실측: 22분 워크플로가 wall=621.9s 로 나와 baseline 의 -54% 로 보였다).
CLAUDE_CODE_EFFORT_LEVEL=medium CLAUDE_CODE_PRINT_BG_WAIT_CEILING_MS=0 claude -p ...
claude --effort medium                        # 대화식 세션 — 그 세션에만 적용된다
# ⛔ 대화식에서 `/effort medium` 을 치면 그 모델의 기본값으로 저장돼 다음 run 에도 남는다(슬라이더에서는 `s` 가 그 세션만).
#    이미 저장했으면 `/effort auto` 로 지운 뒤 다음 arm 을 돌린다.

# 완주 오라클 (⛔ wall 을 읽기 전에) — 선언 콜 수와 대조한다
python3 scripts/fz_wf_metrics.py --wf <wf_id> --expect-agents <선언 콜 수>

# arm 적용 검증 (run 직후)
python3 - <<'PY'
import json,glob,os,collections
# ⛔ mtime 최댓값은 자기 세션 파일을 집는다 (바로 위 '재현 함정' 그대로다).
#    run 전후 **파일 집합 diff** + 자기 세션 ID 제외로 신규 파일을 특정한다.
#    사전:  find ~/.claude/projects -name '*.jsonl' | sort > /tmp/pre.txt
import subprocess
pre=set(open("/tmp/pre.txt").read().split())
now=set(subprocess.run(["find",os.path.expanduser("~/.claude/projects"),"-name","*.jsonl"],
                       capture_output=True,text=True).stdout.split())
new=[f for f in now-pre if os.environ.get("SELF_SESSION_ID","\0") not in f]
for p in new:
    c=collections.Counter(json.loads(l).get("effort") for l in open(p,errors="replace")
                          if '"effort"' in l)
    print(p, dict(c))   # 의도한 arm 값만 나와야 정상 (워커 파일까지 전부)
PY
```

**arm 선정**: 최소 `{low, medium, high}` 3-arm 이고 `xhigh` 는 측정된 이득이 있는지 확인하는 대조군으로 더한다. 출발점은 모델 기본 `medium` 이다. 근거(Opus 5.6): "Start with `medium`, the default. Set it explicitly, and then test other levels on your own tasks. Use `low` where quality holds. Use a higher level where the gain in quality is worth the cost." [verified: https://platform.claude.com/docs/en/build-with-claude/effort 2026-12-23]

**Opus 5.6 보정**: 단계 이름이 같아도 사고량은 5.5 와 다르다 — "a level doesn't mean the same amount of thinking on each. Start at `medium`, the default on both" [verified: https://platform.claude.com/docs/en/models/opus-5-6/whats-new-opus-5-6 2026-12-23]. fz 의 현행은 2026-10-19 사용자 결정으로 **워커 effort = Lead 세션 effort** 다(`modules/mode-gate.md` § 사용자 결정 · § effort). 5.6 sweep 은 하지 않았다 — 하면 결과 행은 저장소 밖 로그에 적는다(`skills/fz/references/details.md` § 세대 교체 sweep 행).

**대상 스킬 우선순위**: `measure_constraint_load.py` 의 **floor 큰 순** — 순위는 고를 때마다 다시 뽑는다: `python3 scripts/measure_constraint_load.py`(기계 판독은 `--json`). floor가 큰 스킬일수록 effort 변화의 절대 효과가 크다.

⛔ **sweep 결과로 곧바로 `.js`를 고치지 말 것**: arm이 세션 레벨이었으므로 결론도 세션/frontmatter 레벨에 적용한다. per-call 배선 변경은 위 `[미검증]` 해소가 **선행**이다. (2026-10-19 Lead effort 전달은 값을 바꾸지 않는 배선이다 — per-call 실효는 실행 스모크에서 워커 transcript effort 로 확인한다)

### 8.2 계측 데이터와 짝 맞추기

§8의 arm 비교는 **run 밖에 남은 기록**으로 검산한다. 데이터 위치 3종:

| 소스 | 경로 | 담는 것 |
|---|---|---|
| 트랜스크립트 | `~/.claude/projects/**/*.jsonl` | `usage`·`timestamp`·`effort`·`attributionSkill`·`isSidechain` |
| 워크플로 journal | `…/<session>/subagents/workflows/wf_*/journal.jsonl` | 스테이지별 `result`(findings·verdict) |
| Stop 훅 이벤트 | `$FZ_TELEMETRY_DIR/events.jsonl` (기본 `~/.fz/telemetry`) | 턴당 도구 수·정정 신호(**약한 신호** · 사람이 친 프롬프트만) |

```bash
python3 scripts/fz_telemetry_report.py --since YYYY-MM-DD --until YYYY-MM-DD   # 집계 리포트
python3 scripts/fz_snapshot.py                                                  # 정적 부하 1행 기록
python3 scripts/fz_snapshot.py --diff                                           # 직전 대비 floor 증감
```

- **조인 키는 `prompt_id`** 다. events.jsonl 의 한 줄이 트랜스크립트의 어느 턴인지는 `prompt_id`로만 확정된다(`session_id`는 여러 턴을 묶는다). arm 짝을 맞출 때 이 키로 붙인다.
- ⛔ **arm 적용 검증(§8.1)을 대체하지 않는다.** 계측은 사후 기록이고, arm 이 실제로 갈렸는지는 여전히 트랜스크립트 `effort` 필드 대조로 확인한다.
- ⛔ **분모 0건은 "부하 없음"이 아니라 측정 실패다.** 리포트 부록이 분모(세션·메시지·journal·findings 수)를 함께 인쇄하므로 그 줄을 먼저 본다.
- ⛔ **adjust 가 많아도 A/B 필요성은 사라지지 않는다.** 실측 peer-review `cross`(2026-09-07 · N=20 · overturn 1 · adjust 41)는 후보 *제외* 근거가 아니라 후속 검증 대상이다. 그 기록은 0.69.0 에서 없앤 전체 응답 스키마의 것이고, 그 스키마는 adjust 의 `newSeverity` 를 필수로 요구하지 않아 건수가 유효 조정과 1:1 이 아니다. 현행 `CrossSchema` 에서는 `newSeverity` 가 required 다 (`workflows/peer-review.js`).
- **판정 기준표 (정본 — 이 표가 배포물이다)**. 데이터는 이 기준을 만족할 때만 결론을 낸다:

| 질문 | 지표 | 판정 |
|---|---|---|
| 워커 effort `xhigh`→`high` 해도 되나 | 같은 입력 짝 비교(§8.1): critical·major 손실 0 AND (시간 or 토큰) ≥10%↓ | `docs/rationale/peer-review-tiers.rationale.md` § effort 배정의 짝 비교 절차 그대로 |
| 스테이지 X 는 load-bearing 인가 | 그 스테이지의 `overturn`(refuted·refute·false_positive) **과 `adjust`**(어댑터 `verdict adjust` [verified: `scripts/fz_telemetry_report.py` `count_verdicts`]) 수, 워크플로 **N≥20** 실행 | overturn 0~1 **AND** adjust 0~1 이면 제거 A/B 후보(0~1 임계는 **잠정 휴리스틱**) — ⛔ 카운트는 판정 건수이지 옳음이 아니다 |
| 규칙 감량이 품질을 떨어뜨렸나 | 감량 전후 fz-findings `detector: user` 월별 건수 + events `user_correction_signal` 비율(`gate_mentions` 칸이 있는 옛 행은 주입된 스킬 본문까지 본 값이라 새 행과 바로 견주지 않는다) | 증가하면 되돌림 |
| floor 성장이 지연을 늘리나 | `snapshots.tsv` floor × 스킬별 지연 중앙값 상관 | 상관 없으면 감량 우선순위 ↓ |
| events 의 0 은 저부하인가 | `measurement` 필드 — `complete` 만 카운트로 읽는다 | `incomplete`·`unattributable`·`no_transcript` 는 분모에서 뺀다 |

---

### 8.3 공식 플러그인 eval (`claude plugin eval`)

Claude Code 2.1.269+ 가 플러그인 기여도를 재는 공식 수단을 제공한다 [verified: code.claude.com/docs/en/plugin-evals].

- **WITH / W/OUT Δ** — "a case's runs are repeated without it, which produces two scores, `WITH` and `W/OUT`. Their difference, `Δ`, is what the plugin contributed. If a case scores 1.0 both with and without the plugin, the plugin isn't what made it pass." 케이스는 기본 3회씩 돈다. 다음 세 경우는 WITH 만 돌아 `Δ` 가 없다: `--ablation none` 을 줬을 때, 대상이 경로인데 케이스가 `context.history_file` 로 대화를 이어받을 때(기본값 — `--ablation with-without` 을 주면 두 arm 을 다 돈다), 케이스의 플러그인을 찾지 못했을 때 [verified: https://code.claude.com/docs/en/plugin-evals 2026-12-23]
- **채점기** — regex · tool_used · tool_order · file_exists(추가 모델 호출 없음) · llm/baseline(judge 모델 호출). `claude plugin eval init` 이 케이스와 채점기를 제안한다
- **트리거 정확도 재기** — 두 arm 으로 돌리면 `tool_used: Skill` 채점기는 점수에서 빠진다. 플러그인 없이는 통과할 수 없는 검사라서다(케이스의 채점기가 모두 그런 것이면 빠지지 않는다). 두 경우 모두 `input_match` 로 대상 스킬 이름을 고정한다(예: `'"skill"\s*:\s*"(?:[\w-]+:)?fz-review"'`) — 없으면 다른 스킬 호출도 센다. 트리거돼야 하는 프롬프트는 이 채점기를 두고 `--ablation none` 으로 돌린다. 트리거되면 안 되는 프롬프트는 `min: 0` · `max: 0` 에 `arm: both` 를 준다. 케이스가 `max_turns`(기본 10)에 걸리면 run 오류로 남고 점수가 대개 내려간다. fz 스킬은 단계가 많으니 `max_turns` 와 `timeout_seconds`(기본 300)를 넉넉히 두고 비용은 `--max-cost-usd` 로 막는다 [verified: https://code.claude.com/docs/en/plugin-evals 2026-12-23]. §1.1 의 fz 실측을 다시 잴 수단이다
- **두 판 견주기** — 이 도구는 플러그인이 있을 때와 없을 때를 견준다. 옛 판과 새 판은 판마다 `--ablation none` 으로 따로 돌려 WITH 점수끼리 견준다. 케이스 · 모델 · 반복 수는 두 판이 같아야 한다
- **게시 막기** — `--no-publish` 는 필수다. 주지 않으면 결과가 claude.ai 에 게시된다(`claude plugin eval --help` 2.1.354)
- **CI** — `--model`·`--judge-model` 고정, `--threshold` 설정, exit code 로 게이트. 여기에 `--trust-plugin`(없으면 신뢰를 물을 수 없는 job 이 exit 1 로 거부된다) · `--no-publish` · `--max-cost-usd` · `--json` 을 더한다. exit 0 은 통과, 1 은 실패, 2 는 비용 상한이나 자격 증명 거부로 일부만 돈 것이다. `Δ` 는 exit code 를 바꾸지 않는다 [verified: https://code.claude.com/docs/en/plugin-evals 2026-12-23]
- **judge** — 기본은 Claude Code 가 배경 작업에 쓰는 모델이다. 작은 judge 는 형식이 다르다는 이유로 맞는 답을 틀렸다고 할 수 있다. `tool_used: Skill` 은 통과했는데 `Δ` 가 음수면 `--judge-model sonnet` 으로 다시 잰다 [verified: https://code.claude.com/docs/en/plugin-evals 2026-12-23]

**§8 과의 관계**: 이 도구의 baseline arm 은 "플러그인 미로드" 다. §8 same-agent A/B 격리 프로토콜의 **대조군 설계를 공식 도구로 대체할 후보**다. run 마다 임시 홈 · 작업 폴더 · 설정을 쓰고, 개인과 프로젝트의 설정 · 훅 · CLAUDE.md · MCP 서버와 다른 플러그인 · 메모리 · 스킬은 싣지 않는다. 관리 설정의 제한은 run 안에서도 걸린다 [verified: https://code.claude.com/docs/en/plugin-evals 2026-12-23]. 셸 환경변수는 허용 목록만 넘어가는데, 문서는 `CLAUDE_CODE_*` 를 '대부분' 넘긴다고만 적는다. `CLAUDE_CODE_EFFORT_LEVEL` 이 두 arm 에 똑같이 전달되는지는 [미검증: 문서에 이름이 없음]. 채택 전 §8 의 arm 적용 검증(트랜스크립트 effort 필드 대조)과 같은 방식으로 **W/OUT arm 이 실제로 플러그인 없이 돌았는지** 1회 실측한다.

---

## 9. `/fz-manage check` 점검 항목별 조치

| 항목 | 실패 시 조치 |
|------|------------|
| #1 YAML 필수 필드 | 정본 `modules/governance.md` § 스킬 최소 기준 확인 — L1 Agent Skills 규격 필수(`name`·`description` — Claude Code 에서는 선택) + L1 fz 정책(`user-invocable`·`allowed-tools`) + L2 fz 정책(`metadata.provides`·`metadata.needs`). ⛔ 여기서 목록 재정의 금지 |
| #2 MCP 유효성 | MCP 서버 상태 확인, allowed-tools에서 무효 도구 제거 |
| #3 metadata.provides/metadata.needs 체인 | 누락된 metadata.provides 토큰 추가, metadata.needs 체인 DAG 검증 |
| #4 intent-triggers 중복 | `guides/skill-authoring.md` § 6 중복 체크 방법대로 키워드 분리 |
| #5 스킬 크기 | 500줄 초과 → 겹치거나 낡은 문장 삭제 · 병합 → 그래도 넘으면 모듈 분리 (Level 3) |
| #6 깨진 파일 참조 | 경로 오류 수정, 삭제된 파일 참조 제거 |
| #7 에이전트 파일 | `agents/` 내 YAML 필드 확인 |
| #12 MCP 도구명 (agents) | DETERMINISTIC 4축 — 2형식 문법 · retired 접두 재등장 · 인벤토리 선언 정합 · 본문 Primary ↔ frontmatter 서버 정합 위반을 고친다. 서버가 실제로 떠 있는가는 #2 소관 |
| #14 모듈 목차 | 100줄+ 모듈에 `## 목차` 추가. 형식 선례 `modules/review-structural-axes.md`·`guides/harness-engineering.md` |
| #16 에이전트 목록 ↔ agents | `modules/native-agents.md` 「fz 에이전트」 표와 `agents/*.md` 양방향 일치 |
| #N 항목 (lint) | `--list`로 항목 확인 |

> ⛔ **항목 목록의 SSOT는 `scripts/lint_contracts.py --list`다.** 위 표는 *실패 시 조치*만 담고 항목 정의를 재정의하지 않는다.

---

## 참조

- 권위 자료 단일 참조점: `guides/llm-references.md` (Tier 1/2/3)
- 스킬 작성법: `guides/skill-authoring.md`
- 프롬프트 최적화: `guides/prompt-optimization.md`
- GPT 교차검증: `skills/fz-gpt/SKILL.md`
- 스킬 품질 평가: `/fz-skill eval` (`skills/fz-skill/SKILL.md`)
- 일괄 벤치마크: `/fz-manage benchmark` (`skills/fz-manage/SKILL.md`)
- Anthropic 공식 평가 플러그인: `/skill-creator` (§7 의 `/skill-creator` 연계)
- Tier 1 출처: code.claude.com/docs/en/{skills, sub-agents, best-practices}
