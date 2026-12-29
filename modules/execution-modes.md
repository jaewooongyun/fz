# 실행 모드 확장 (Execution Modes)

> **Sources (last audited: 2026-12-23 — `/simplify` · `/goal` · 자율 반복 문안만 각 줄의 공식 페이지와 대조):**

> /simplify 와 게이트 반복의 통합 정책. 스킬에서 참조.

## 목차

- [게이트 반복](#게이트-반복)
- [SIMPLIFY](#simplify)

---

## 게이트 반복

- 반복 주체는 Lead 다 — 아래 스킬별 표의 상한(max-iterations)까지 같은 세션에서 Gate 를 다시 돈다(설치형 반복 플러그인은 쓰지 않는다). Workflow 반환이 fallback · split_required 면 `modules/workflow-contract.md` 실패 복구 사다리(L1~L4)
- 내장 `/goal`(턴이 끝날 때마다 모델이 조건을 판정) · `/loop`(시간 간격)도 세션을 이어 돌린다 [verified: https://code.claude.com/docs/en/goal 2026-12-23]. fz 는 스킬별 완주 신호와 상한이 필요해 아래 표를 쓴다
- 에스컬레이션 래더 (각 반복마다 전략 상승):

### 에스컬레이션 래더 (스킬별 구체화)

| 스킬 | Gate | 1회 실패 | 2회 실패 | 3회 실패 |
|------|------|---------|---------|---------|
| fz-code | build | 에러 직접 수정 | 프로젝트 빌드 명령으로 원인 진단(`modules/build.md`) | AskUser |
| fz-fix | build | 에러 직접 수정 | 프로젝트 빌드 명령으로 원인 진단(`modules/build.md`) | /fz-gpt check 보조 진단 1회 → AskUser |
| fz-review | 지적 닫기 | 고친 줄 재확인(`modules/mode-gate.md` § 흐름 5) | 새 Claude 면 미해결로 보고 · GPT 면 라운드 상한까지(정본: `modules/cross-validation.md` § 재검증 라운드 상한) | 미해결로 보고 |
| fz-plan | Stress Test | 계획 수정 | 계획 재작성 | AskUser |

> GPT 칸(fz-fix 3회 실패의 `/fz-gpt check` 보조 진단)은 직전 `gpt-choice.sh decide` 가 `run` · `config` 일 때만 부른다 — `skip` 이면 그 칸의 GPT 호출만 빼고 `[GPT 미사용 — 사유]` 를 남긴다(바로 AskUser · `modules/gpt-strategy.md` § 단계 실행 판정).

### 스킬별 반복 한도

| 스킬 | 완주 신호 | max-iterations | 대상 Gate |
|------|-------------------|----------------|----------|
| fz-plan | STRESS_TEST_PASS | 2 | 설계 스트레스 테스트 (Critical < 2) |
| fz-code | BUILD_SUCCESS | 3 | 빌드 검증 |
| fz-fix | FIX_VERIFIED | 3 | 빌드 검증 |
| fz-review | FINDINGS_CLOSED | 3 | 재확인 뒤 남은 지적 0 (정본: `modules/cross-validation.md` § Reflection Rate) |

### autonomous-reminder (래더로 다시 도는 동안만)

자율 반복 실행 중에는 turn을 **텍스트 의도 선언만으로** 종료하지 않는다: 마지막 문단이 계획·의도·다음 단계 선언이면 해당 tool call을 실제로 실행하고, 종료는 작업 완료 또는 사용자만 줄 수 있는 입력 대기 시에만 한다. [verified: https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/prompting-claude-fable-5-1 2026-12-23] 5.2 용 문안과 비용: `guides/model-guide.md` 의 Fable 5.2 이행 점검.

- **우선 조항 (필수)**: 완주 신호(위 표) 충족 또는 max-iterations 도달 시 → 즉시 중단·보고가 본 리마인더보다 **우선**한다 (loop contract override 금지). "계속 진행"이 완주 계약을 덮지 않는다.
- **적용 범위**: 본 리마인더는 래더로 다시 도는 동안만 적용 — 상시 세션에는 미적용 (하네스 중복 회피).

## SIMPLIFY

`/simplify` 는 리뷰 에이전트 4개를 병렬로 띄워 정리할 곳을 찾아 고친다. 버그는 찾지 않는다 — *"The review doesn't look for correctness bugs. Use `/code-review` to find bugs."* [verified: https://code.claude.com/docs/en/commands 2026-12-23]

- fz 는 스스로 부르지 않는다. 과한 추상화와 중복은 구조 눈(`modules/mode-gate.md`)이 본다. 사용자가 부르면 쓴다
- 부르기 전 `git diff` 와 미추적 파일을 `{WORK_DIR}/code/` 에 남긴다(Step 편집과 섞인다)
- 지킬 설계 결정(Plan의 핵심 결정 · Anti-Pattern Constraints)을 `/simplify` 가 지킨다는 보장이 없다. 끝난 뒤 diff 와 대조해 어긋난 변경은 되돌리고 빌드 Gate 를 다시 본다
