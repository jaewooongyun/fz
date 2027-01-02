---
name: fz
description: >-
  유니버셜 오케스트레이터. 자연어 → 스킬 파이프라인 자동 구성 + 검증 게이트 삽입 + 확인 뒤 실행.
  Use for ANY complex multi-step task that requires combining multiple skills,
  or when unsure which specific skill to use.
  Examples: "계획부터 PR까지", "버그 찾아서 고쳐줘", "리뷰하고 커밋해줘".
  Do NOT use for single-skill tasks — invoke the specific fz-* skill directly.
user-invocable: true
argument-hint: >-
  [자연어 요청] [--deep]
  예: "버그 찾아줘", "구현하고 리뷰", "PR 리뷰" --deep
allowed-tools: >-
  Bash(grep *), Bash(bash ${CLAUDE_PLUGIN_ROOT}/scripts/gpt-choice.sh*), Bash(python3 ${CLAUDE_PLUGIN_ROOT}/scripts/*), Read, Grep, Glob
metadata:
  provides: []
  needs: []
  intent-triggers: []
---

# /fz - 유니버셜 오케스트레이터

> **행동 원칙**: 자연어 요청에 맞는 스킬 파이프라인과 검증 게이트를 정해 보여 주고, 사용자 승인 후 실행한다.

## 개요

> Phase 0 (Session) → Phase 1 (Intent) → Phase 3 (Pipeline) → Phase 4 (Confirm) → Phase 5 (Execute)

- **사전 정의 파이프라인**: 자주 쓰는 조합을 즉시 매칭 (빠른 경로)
- **동적 파이프라인**: `provides`/`needs` 그래프 기반 자동 구성 (폴백)
- **방식은 하나다**: 어느 스킬이든 Lead 가 끝까지 만들고, 만들지 않은 쪽이 한 번 본다(정본 `modules/mode-gate.md`). 여러 에이전트를 돌리는 깊은 실행은 사용자가 `--deep` 을 말한 discover · peer-review · search 에서만 한다
- **다른 눈**: GPT 를 켠 세션이면 GPT, 끈 세션 · CLI 없음이면 새 컨텍스트 Claude 다(`modules/gpt-strategy.md` § 단계 실행 판정)
- **교차 검증 자동 삽입**: 코드/계획 생산 파이프라인에 검증 게이트 주입

## 실행 중 규칙

승인 뒤 단계를 돌리는 동안의 규칙이다.

### 단계 실행

```
각 단계:
1. Skill 도구로 `fz:{스킬}` 을 단계마다 한 번 부른다 — Skill 목록에 없는 스킬만 `skills/{스킬}/SKILL.md` 를 Read 한다
2. 그 지침대로 실행 — 직접 호출과 `/fz` 경유가 같은 절차다. 사용자가 `--deep` 을 말했으면 그 스킬에 인자로 넘긴다
3. 대화 컨텍스트에 산출물 축적 → 다음 단계가 자연 참조
4. Gate 체크 → 통과 시 다음 단계, 실패 시 § Gate 실패 처리
```

**단계 사이에서 멈출지**는 `modules/fz-pipeline-proposal.md` § 적극적 확인 원칙의 '승인 뒤' 로 정한다 — 셋에도, 각 스킬이 정한 승인 게이트 · '묻는다' 자리 · Gate 실패에도 들지 않으면 묻지 않고 다음 단계로 간다.

**컨텍스트 패싱**: 대화 기반. 4스텝+ 시 /compact 안내 (작업은 중단 없이 계속 — 티켓 폴더로 복원 가능).

### Gate 실패 처리

```
Gate 실패 시:
├─ 기본 → 래더 한도까지 고친다(modules/execution-modes.md). 그래도 실패면 미해결로 보고하고 계속할지 묻는다
└─ 깊은 실행(Workflow) → `modules/workflow-contract.md` 실패 복구 사다리(L1~L4)
```

### Essential Context 업데이트 (각 스킬 실행 후)

각 스킬 완료 후 /fz가 중앙 관리:
- **티켓 폴더(WORK_DIR) 활성**: `index.md`의 `## Essential Context` 섹션 **덮어쓰기** (Active Phase + Key Decisions + Constraints + Pending)
- **mid-pipeline /fz-discover 호출 시**: index.md Active Phase를 discover에 전달 → Phase-Tagged 저장 지원

---

## 사용 시점

> 요청 예시 → 파이프라인: `references/details.md` § 사용 시점 예시

### 옵션

| 옵션 | 설명 |
|------|------|
| `--deep` | 깊은 실행 — discover · peer-review · search 만 있다. 다른 스킬에서는 같은 방식으로 진행하고 알린다(`modules/mode-gate.md` § 깊은 실행) |

표에 없는 옵션을 받으면 그런 옵션이 없다고 알리고 보통 순서로 진행한다.

---

## Prerequisites

- 깊은 실행은 네이티브 **Workflow 도구** 가 있어야 한다 (없으면 깊은 실행 없이 진행하고 알린다). (⛔ **도구 부재** — 실행 중 실패와 다른 축이다. 실행 중 실패는 `modules/workflow-contract.md` 판별 표)

## 모듈 참조

> 모듈 카탈로그(모듈 → 용도 · 로드 지시 아님): `references/details.md` § 모듈 참조

---

## Phase 0: Session Bootstrap

파이프라인 시작 전 세션 컨텍스트를 준비합니다. **파이프라인당 1회만 실행.**

### 절차

첫 동작은 이 명령 한 줄이다(`FZ_PLUGIN_ROOT` = 아래 0 의 플러그인 루트). 걸린 라벨과 체인 · GPT 선택 · 행동 표 · 승인 형식을 함께 읽는다.

`python3 "${FZ_PLUGIN_ROOT}/scripts/intent_route_probe.py" --chains --sentence '<시키는 문장>'; bash "${FZ_PLUGIN_ROOT}/scripts/gpt-choice.sh" get --peek; echo "get rc=$?"; cat "${FZ_PLUGIN_ROOT}/modules/lead-action-default.md" "${FZ_PLUGIN_ROOT}/modules/fz-pipeline-proposal.md"`

- 시키는 문장은 한 줄로 넣고 작은따옴표와 줄바꿈은 뺀다 — 셸이 문장을 명령으로 읽지 않게 한다
- 라벨은 Phase 1 의 트리거 대조에, 표 행은 3.1 에 쓴다. GPT 선택은 `get rc=` 줄의 값으로 가른다(뜻 = `modules/gpt-strategy.md` 의 `get` 결과 표). 전체 종료 코드는 마지막 `cat` 의 것이라 판정에 쓰지 않는다
- 명령이 막히면 같은 문서를 Read 로 연다

0. ⛔ **선택 도구 상태**: 화면 한 줄로만 알린다 — 승인(Phase 4) 전에 쓸 수 있는 것은 WORK_DIR 폴더와 그 `index.md` 뿐이고 그 밖은 가드가 막는다 · 도구 상태 파일은 승인 뒤에 쓴다(가드 = fz-guard 를 설치한 머신 · 없어도 규칙은 같다 · 발견 등재 · 자율 모드 등 예외: `modules/fz-pipeline-proposal.md` 의 기계 강제 줄). 형식 `modules/tool-status.md`. 그 아래 `[플러그인 루트] <경로>` 한 줄 — 경로 = 스킬 주입 헤더 `Base directory for this skill:` 의 `../..`. 이 파이프라인의 스크립트 · 모듈은 이 루트로 부른다(⛔ 설치 캐시 글롭으로 정하지 않는다 — 옛 판일 수 있다 · F-855)
1. **이전 세션 복원** (새 세션일 때만):
   - 티켓 폴더가 있으면 `index.md` 의 `## Essential Context` 를 Read 해 Active Phase · Pending 을 이어받는다 — 복원 원천은 티켓 폴더 산출물이다("Starting fresh + filesystem discovery" 패턴 · 폴더 찾기는 `modules/context-artifacts.md` § Compact Recovery Protocol 1단계)

2. **행동 표 대조**: `modules/lead-action-default.md` § Trigger Matrix 에 이 요청과 맞는 행이 있으면 그대로 행동한다 — 대조한 과정은 출력하지 않는다. 산출물이 전수 · 카운트 주장이면 `modules/cross-validation.md` § Coverage Gate 를, 부정 주장이면 § Negative-Result Gate 도 읽고 적용한다(짧은 요청이어도 같다)

### Gate 0: Session Ready
- [ ] 새 세션이고 티켓 폴더가 있으면 `index.md` Essential Context 를 읽었는가?
- [ ] (§ 3.4 에서 판정) 탐색 파이프라인이면 인덱스 확인?
- [ ] (§ 3.4 에서 판정) 6+ 스텝 또는 context-heavy이면 티켓 폴더 초기화?
- [ ] (§ 3.4 에서 판정) 6+ 스텝이면 핵심 모듈 선로드?
- [ ] 행동 표에 맞는 행을 따랐는가? 전수 · 부정 주장이 나올 일이면 두 Gate 를 읽었는가?

> **토큰 비용**: ~3,000-5,000 (세션당 1회). 개별 스킬마다 실행하지 않음.

---

## Phase 1: Intent Analysis

사용자 자연어에서 의도를 추출하고, 후보 스킬을 선별합니다.

### 절차

1. **키워드 추출**: 자연어에서 핵심 키워드 + 추가 신호 분리
2. **트리거 매칭**: `modules/intent-registry.md` 의 트리거 표와 대조한다(스킬 YAML `intent-triggers` 는 스킬 자체 문서 — 아래 참조)

3. **후보 스킬 목록 생성**: 매칭된 스킬 + 매칭 꼴(High · Medium · Low)
4. **추가 신호 추출**: 언급된 대상 수(범위 확인) · 옵션 · 신호어(`modules/lead-action-default.md` § 신호어) · 여러 관심사가 교차하는지(파이프라인을 나눌지)

> ⛔ **Phase 1 이 읽는 트리거 소스는 `modules/intent-registry.md` 다** — 스킬 YAML `intent-triggers` 는 `fz-skill` eval 용 문서이므로 **스킬을 추가·수정할 때 registry 도 함께 고친다**(YAML 갈래가 registry 에 없으면 `lint_contracts.py` #4 가 잡는다 · 근거: `references/rationale.md` § 트리거 소스).

### Gate 1: Intent Resolved
- [ ] 1개 이상의 스킬이 매칭되었는가? — **0개면 Phase 3.1 을 resolver-only 로 호출했는가?**
      (⛔ `guides/skill-authoring.md` § 파이프라인 매칭 흐름이 규정한 3단 폴백이다.
       Gate 1 에서 바로 질문으로 빠지면 `pipelines.md` 가 잡을 요청까지 막힌다 —
       실측 예 `처음부터 끝까지 해줘` 는 full-cycle 트리거에 있으나 스킬 매칭은 0이다 — `scripts/intent_route_probe.py --check-skill-example skills/fz/SKILL.md` 가 이 문장이 지금도 참인지 잰다)
- [ ] 두 해석이 실질적으로 다른 작업이 될 때와 대상이 없어 시작할 수 없을 때만 AskUserQuestion 으로 물었는가? (한 스킬 · 파이프라인으로 모이면 묻지 않고 진행)
- [ ] 둘 이상 걸렸으면 한 체인으로 이어지는지 먼저 보고, 서로 다른 작업일 때만 물었는가?
- [ ] 매칭된 스킬 간 의존성이 파악되었는가?
- [ ] 추가 신호가 추출되었는가?

---

## Phase 3: Pipeline Resolution

작업 크기로 에이전트 수를 늘리지 않는다 — 크면 Step 을 나눈다.

### 3.1 파이프라인 해결

> 참조: `modules/pipelines.md` — 사전 정의 파이프라인 (트리거 패턴 + 체인 + 게이트)

의도 키워드와 사전 정의 파이프라인의 트리거를 대조하여 최적 매칭합니다.
매칭되지 않으면 3.2 동적 파이프라인으로 폴백 — 스킬 매칭도 0 이면 아래 total-miss 다(3.2 로 가지 않는다).

#### resolver-only 호출 (Phase 1 매칭 0개일 때)

Gate 1 에서 스킬 매칭이 0이면 3.1 을 **먼저** 호출한다. 두 갈래로 끝난다.

```
Phase 1 매칭 0  →  3.1 트리거 대조
                   ├─ pipeline-hit : 체인의 스킬을 Phase 1 결과로 채우고 **3.3 으로 간다**
                   └─ total-miss   : ⛔ AskUserQuestion(스킬을 직접 고르게 한다). 3.2 를 실행하지 않는다 —
                                     3.2 는 "최종 목표 스킬"을 입력으로 요구하는데 그것이 없다
```

⛔ **total-miss 에서 3.2 로 내려가지 않는다.**

### 3.2 동적 파이프라인 구성 (폴백)

스킬은 매칭됐는데 맞는 사전 정의 파이프라인이 없으면 `metadata.provides`/`metadata.needs` 그래프로 자동 구성합니다. 절차와 이미 있는 산출물을 보는 법은 `modules/pipelines.md` § 동적 파이프라인 구성이다.

### 3.3 교차 검증 게이트 주입

> 참조: `modules/cross-validation.md`

단계마다 넣는 게이트와 순서는 그 모듈 § 검증 게이트 자동 삽입 규칙이다. 다른 눈의 검토는 산출물마다 한 번이고, fz-code 뒤에 fz-review 가 이어지면 fz-review 에서 한 번만 한다. fz-commit · fz-pr 에는 GPT 를 자동으로 넣지 않는다.

### 3.4 작업 폴더

파이프라인과 스텝 수가 정해진 이 자리에서 Gate 0 의 조건부 칸 셋을 판정한다.

- 6+ 스텝이거나 discover · search --deep · peer-review 가 들면 `modules/context-artifacts.md` 를 읽고(artifact 로드 총합 원칙 + 산출물 프로토콜) 그 문서 § Work Dir Resolution 대로 폴더와 `index.md` 를 만든다. 이 선로드까지 하면 세션당 비용이 ~10K 토큰까지 오른다
- 탐색 파이프라인(explore · explore-plan · bug-hunt)이면 `PROJECT_INDEX.md` 가 있을 때 읽는다(3K 토큰)

### Gate 3: Pipeline Resolved
- [ ] Override 플래그 처리 완료?
- [ ] 파이프라인 확정?
- [ ] 검증 게이트 삽입 완료?

---

## Phase 4: User Confirmation

결정된 파이프라인과 검증 게이트를 보여 주고 사용자 승인을 받습니다.

> 시각화 형식·AskUserQuestion 선택지·적극적 확인 원칙: `modules/fz-pipeline-proposal.md` 참조. ⛔ **세션 모드를 먼저 판정한다** — 무엇을 자동 진행하고 무엇을 묻고 무엇을 막는지는 `modules/governance.md` § 자율 모드가 정본이고 판정은 `scripts/autonomy_decide.py` 가 한다(승인 없는 commit · push 는 모드와 무관하게 막는다). **GPT 모델·effort**: 확정 파이프라인에 GPT 를 부를 수 있는 스킬이 있으면(모르면 묻는다) Phase 0 의 `gpt-choice.sh get --peek` 결과(rc)대로 한다 — 정본 `modules/gpt-strategy.md` § 모델·effort 선택

### Gate 4: Pipeline Approved
- [ ] 파이프라인 시각화 출력 완료?
- [ ] 사용자가 승인했는가?
- [ ] 의도는 Gate 1 의 두 경우에만 따로 물었는가?
- [ ] GPT 모델·effort 질문을 정본 `get` 결과 표대로 처리했는가? (GPT 를 부를 수 있는 파이프라인이면 Phase 0 의 `gpt-choice.sh get --peek` 결과를 썼는가 — 저장은 승인 뒤의 `set` · `decide` 가 한다)
- [ ] 승인 질문의 header 가 `Phase 4` 인가? 승인 = 제시한 선택지 중 커스텀이 아닌 것이다. 커스텀 · 자유 입력으로 답하면 변경안을 반영해 다시 Phase 4 질문으로 묻는다 — 기계 강제 = fz-guard(설치한 머신 · `modules/fz-pipeline-proposal.md` § AskUserQuestion 선택지)

---

## Phase 5: Orchestrated Execution

승인된 파이프라인을 차례대로 실행합니다. 단계 실행 · Gate 실패 처리 · Essential Context 업데이트의 규칙은 위 § 실행 중 규칙에 있다.

### 깊은 실행의 실패

깊은 실행의 호출 절차(준비 · args · 반환 처리)는 그 스킬 SKILL.md 가 갖는다. 실패하면 `modules/workflow-contract.md` 실패 복구 사다리(L1~L4 — 정본)로 간다. ⛔ 승인 없이 Lead 단독 수행으로 바꾸지 않는다(L4).

> 워커 프롬프트(OVERRIDE)에 이미 든 검증 규약 · 스킬별 Workflow 스크립트 목록: `references/details.md` § Verification Discipline Brief · § 스킬별 통신 패턴 — T6/T7 트리거 실측(`git show` · `Read` · `grep`)은 워커 프롬프트에 없어 Lead 가 한다

### 단계 완료 보고 (각 단계)

> 각 단계가 끝나면 이 보고를 한다 — 형식: `references/details.md` § 단계 완료 보고

⛔ **단계 연결 — 새 세션 인계**: `FZ_STAGE_HANDOFF=fresh` 일 때만 한다. 그 밖에는 이 줄을 건너뛴다. 승인된 체인에서 fz-plan → fz-code · fz-code → fz-review 로 넘어가기 직전, WORK_DIR 이 있으면 `python3 "${FZ_PLUGIN_ROOT}/scripts/run_metrics.py" handoff --from <앞 스킬> --work-dir "<WORK_DIR>" --next <다음 스킬>` 을 부른다. stdout 에 `HANDOFF` 줄이 보이면 `modules/stage-handoff.md` 대로 Essential Context 를 확정하고 다음 명령을 인쇄한 뒤 이 세션의 루프를 멈춘다 — 다음 단계를 이 세션에서 시작하지 않는다. 줄이 없으면 그대로 이어 간다

### 파이프라인 완료 보고

> 파이프라인이 끝나면 이 보고를 한다 — 형식: `references/details.md` § 파이프라인 완료 보고

---

> 테스트 케이스 · 시나리오: `references/test-spec.md`

## Boundaries

사용자 승인 없이 파이프라인을 실행하지 않는다 (Phase 4 필수 — 예외는 `modules/governance.md` § 자율 모드뿐).

**Will Not**:
- 스킬 자체 로직 수행 (스킬 SKILL.md 지침에 위임)
- 사용자 승인 없이 실행 (Phase 4 필수 — 예외는 `modules/governance.md` § 자율 모드뿐)
- 코드를 직접 수정 (각 스킬에 위임)
- opus 과다 사용 (동시 opus ≤3 · fable ≤1 · 총 ≤4 — 모두 Lead 를 뺀 수이고 총은 sonnet 도 센다. 전 워커 effort 명시 의무(값 = Lead 세션 effort). 비용 envelope ≈ Lead(fable) + opus 3 — governance.md 상한 행 정합)
- haiku 모델 사용

## 에러 대응

| 에러 | 대응 | 폴백 |
|------|------|------|
| 스킬 SKILL.md 누락 | 해당 단계 스킵 제안 | 남은 파이프라인 계속 |
| Gate 실패 | 래더 한도까지 고친다 | 미해결로 보고하고 계속할지 묻는다 |
| 에이전트 스폰 실패 | `modules/workflow-contract.md` 판별 표 **상태 5** → L3(일시 장애 의심) 우선 | 미해소 시 L4 사용자 에스컬레이션 (⛔ Lead 단독 전환은 승인 후) |
| provides/needs 체인 끊김 | 중간 스킬 자동 제안 | AskUserQuestion |
| 파이프라인 10스텝+ | Artifact | compact 대비 기록 확인(작업은 계속 — 아티팩트로 복원 가능) |

## Completion → Next

파이프라인 완료 후:

0. **L1 저장 판단** (필수):
   - L1: 새 교훈 발생 여부 판단 → 있으면 topic file 에 description 한 줄과 색인 줄을 함께 적어 저장(태그는 선택)
   - 저장할 곳 · 남길 값인지의 기준은 `modules/memory-guide.md` 다

1. **세션 저장** (모든 파이프라인):
   - 티켓 폴더가 있으면 `index.md` Essential Context 를 갱신한다 — 다음 세션은 이것으로 복원한다

⛔ 완료 보고 전에 Workflow 여부와 무관하게 `python3 "${FZ_PLUGIN_ROOT}/scripts/findings_candidates.py" friction --session "$CLAUDE_CODE_SESSION_ID" --since-phase4 [--wf <runId>…]`(지금 세션 · 이 시도 — 마지막 Phase 4 승인과 마지막 `/fz` 프롬프트 중 늦은 것 — 뒤 · 이 파이프라인이 띄운 run 마다 `--wf`)로 하네스 비용 후보(T11 · T12 · T14)와 기록 신호 대조(`RECORD_GAP` — 플러그인 검사기 `UNRUN` 줄 · GPT `issues>0` 줄 · 사용자의 비용 불평이 있는데 레지스트리 새 엔트리 0)를 본다 — 읽기 전용이다. `기록 처분 필요` 줄이 나오면 적을지 그 턴에 정하고 완료 보고에 처분 한 줄을 적는다(F-1275). 사용자가 비용 · 필요성을 불평한 턴에도 다시 돌린다. 엔트리는 C1 · C2 를 채울 수 있을 때만 쓴다(레지스트리 README §3 · 보고 칸: `references/details.md` § 파이프라인 완료 보고)

2. **상황별 안내**:
   - 코드 변경 있음 → `/fz-commit` 제안
   - 화면이 바뀐 변경 → `/fz-screen-compare` 제안(고치기 전 사진이 있으면 전후, 없으면 시안과 견준다)
   - 리뷰 완료 → `/fz-commit` → `/fz-pr` 제안
   - 탐색만 완료 → `/fz-fix` 또는 `/fz-plan` 제안
   - 풍경 탐색 완료 → `/fz-plan` 제안 (landscape-map + trade-off table 기반)
   - 스킬 생성/수정 완료 → `/fz-skill eval` + `/fz-skill optimize` 제안
   - 생태계 점검 필요 → `/fz-manage benchmark` 제안. ⛔ **모델 세대가 바뀐 뒤 첫 Workflow 실행이면** `scripts/fz_wf_metrics.py --sweep-row --wf {runId}` 로 sweep 행을 만든다 — 손으로 옮기지 않는다(기록 위치 · 근거: `references/details.md` § 세대 교체 sweep 행). 이어서 `python3 "${FZ_PLUGIN_ROOT}/scripts/findings_candidates.py" sweep --ledger <규칙 원장> --current-gen <모델 id> --rules-file <규칙 파일>` 로 규칙 제거 시험 후보를, `python3 "${FZ_PLUGIN_ROOT}/scripts/report_stale_findings.py" --root <레지스트리 루트> --current-model <공급자>/<모델 id>` 로 기준 세대가 다른 엔트리(재측정 검토)를 본다 — 둘 다 읽기 전용
   - 전체 사이클 완료 → 완료 보고서 출력
> 모듈 참조: `references/details.md` § 모듈 참조
