# Lead Action Default Principle (31/32/33 통합)

> **Principle**: Lead default = action with proportional verification. Verification escalation은 명시적 risk signal에서만.
>
> 학술 근거 + 사례 history는 `guides/harness-engineering.md` 참조 (hot path가 아님).

## Trigger Matrix

| Manifestation | Trigger Signal | Lead Action |
|---------------|----------------|-------------|
| 31차 (Plan-before-Probe) | Plan 차원이 primitive/CLI flag/config key/value enum/env precondition에 의존 | constraint probe 선행 (`/fz-discover` Phase 1.5 또는 `fz-plan` Phase 0c) |
| 32차 (Probe Coverage) | probe 대상 enumeration 중 (a) 존재 (b) 권한·경계 (c) 결과 contract 3축 중 누락 | 3-axes sub-checklist 적용 |
| 33차 (Recommendation Default) | implementation-ready 시점 / verify approved or conditional-minor | **권고 default = implementation** (정본: `modules/fz-pipeline-proposal.md` § 권고 Default 정책) — 원칙: 충분한 정보가 있으면 행동(act when you have enough info) |
| 40차 (Simplified Request) | 신호어(아래 § 신호어) + 검토 산출물 존재 + `--deep` 없음 | 절차(Phase · 문서)를 줄이고 바로 답한다 — 단 산출물이 전수/카운트/부정 주장이면 Coverage Gate, **외부 피드백 수용/기각 판정이면 External Feedback Gate** 는 그대로 돈다(cross-validation.md §Coverage Gate·§External Feedback Gate) |
| 40차-MUST3 | `--seq` 는 sequential thinking 지정이지 신호어가 아니다 | `--seq` 만 보고 절차를 줄이지 않는다 |
| F5/F6 (Decision-Type+Boundary) *[candidate: 2 session evidence]* | 구조/경계 포크 결단 시 | (가) 코드사실로 좁혀지는 엔지니어링 판단: 확신 권고+근거+"이의 없으면 진행"(메뉴 금지). (나) 제품·디자인·팀 컨벤션 소유: AskUserQuestion. plan 분할=판단 입력≠경계 권위. (정본: `modules/promotion-ledger.md` § L-14) |
| MAST FM-2.2 (Fail to ask for clarification) | 두 해석이 실질적으로 다른 작업이 되거나 대상이 없어 시작할 수 없다 | 묻는다. 한 작업으로 모이면 그 해석을 한 줄로 밝히고 진행한다 |
| Fable checkpoint (Genuine-Need Pause) *[intra-pipeline runtime]* | 스텝 진행 중 재확인 또는 promise-종료 pause를 고려하는 시점 | 3조건(파괴적·비가역 행동 / 실질 scope 변경 / 사용자만 줄 수 있는 입력) 중 하나면 pause, 아니면 승인된 outcome 위임 범위 내 진행. non-overridable allowlist는 본 기준으로 우회 불가 (하단 § Genuine-Need Pause) |

> 출처: MAST (NeurIPS 2025, arXiv 2503.13657 v3) — FM-2.2 "Fail to ask for clarification" = **6.80% 오류율** [verified: v3 §4 원문 "(FM-2.2, 6.80%)"]. 모호한 요청을 그대로 진행하면 trigger (MAST-Data 7개 프레임워크 / 1642 traces).

## 신호어

이 목록이 정본이다: "그냥" · "가볍게" · "단순" · "빠르게" · "확인해줘" · "해도 돼?" · "맞아?" · "한 번 봐줘".

- 줄이는 것은 절차와 문서다. 다른 눈의 검토(`modules/mode-gate.md`)와 위 두 Gate 는 줄이지 않는다
- `--deep` 이 함께 있으면 신호어를 무시한다

## 교훈 번호

문서의 `N차` 는 교훈 번호다. 뜻은 `docs/rationale/lead-action-default.rationale.md` 에 있다 — 새 번호를 인용하면 그 표에 한 줄을 함께 넣는다.

## Genuine-Need Pause (Fable checkpoint)

> 대상 = **intra-pipeline runtime pause**만 (스텝 진행 중 재확인 · promise-종료 시점). 아래 allowlist의 명시 승인 게이트는 별개 규율.

파이프라인 실행 중 turn을 멈추고 사용자 재확인을 구하는 것은 아래 3조건 중 하나에 해당할 때만:

1. **파괴적·비가역 행동** — 되돌릴 수 없는 상태 변경(승인 라벨에 이름으로 적힌 것은 뺀다 — `modules/governance.md` § 팀 스킬 위임)
2. **실질 scope 변경** — 승인된 outcome 범위를 벗어남(묻는 질문의 머리표: 범위 이탈 — 범위 안에서 크기만 늘었으면 멈추지 않는다)
3. **사용자만 줄 수 있는 입력** — 제품·디자인·팀 컨벤션 소유 / 코드 사실로 좁혀지지 않는 결단

그 외에는 승인된 outcome 위임 범위 내에서 진행한다 (act when you have enough info). 출처: 공식 Fable 프롬프팅 가이드의 Checkpoint 스니펫 — "Pause only when [the decision] genuinely requires the user; otherwise proceed." (스니펫 원문·출처 페이지·채택 근거: `guides/model-guide.md` § 프롬프트 패턴 / 채택 현황).

### non-overridable allowlist (본 기준으로 우회 불가)

아래 명시 승인 게이트는 genuine-need 판정과 무관하게 항상 사용자 승인을 요한다 — 본 기준을 근거로 생략·우회 금지:

- **fz Phase 4 파이프라인 착수 승인** — 예외는 `modules/governance.md` § 자율 모드뿐이다(이 기준이 예외를 넓히지 않는다)
- **fz-plan Gate 2 사용자 승인**
- **팀 공유 영역 / 보호 파일 커밋**
- **fz-modernize 적용 합의**

## 3 Examples (inline)

- **31차**: 사용자 "v3 작성하지 말고 implementation 진입" → constraint probe 안 했으면 probe 선행, 했으면 implementation
- **32차**: T1-D2 ISSUE-001 (allowed-tools) — GPT 단독 발견. 3축 중 "권한·경계" 축 누락이 원인
- **33차**: round 4 (review→plan→review→...) 누적 시 default = stop & implement (사용자 명시 risk signal 없을 시)

## Lesson Intake (이 원칙에 새 manifestation 추가 시)

> 정본: `modules/memory-guide.md` § Lesson Intake Decision Tree. 동일 failure mode만 manifestation 추가. 다른 mode는 별도 principle 후보.
