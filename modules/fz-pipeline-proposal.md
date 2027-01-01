# fz Pipeline Proposal — 사용자 확인 시각화

> **Scope of Applicability**: `/fz` 오케스트레이터 Phase 4 (User Confirmation) 전용. 다른 스킬에서 유사한 확인 단계가 필요하면 표 컬럼(# · 스킬 · 역할 · 예상)이 해당 스킬에 맞는지 먼저 검토.
>
> **Purpose**: 결정된 파이프라인을 사용자에게 제시하고 승인을 받기 위한 표준 시각화 형식.

---

## 목차

- [시각화 형식](#시각화-형식)
- [AskUserQuestion 선택지](#askuserquestion-선택지)
- [적극적 확인 원칙 (Step 8)](#적극적-확인-원칙-step-8)
- [권고 Default 정책 (Lead Action Default 적용)](#권고-default-정책-lead-action-default-적용)
- [관련 모듈](#관련-모듈)

---

## 시각화 형식

```markdown
## 파이프라인 제안

**요청**: "{사용자 원문}"
**의도**: {분석된 의도 요약}
**파이프라인**: `{파이프라인 이름}`

| # | 스킬 | 역할 | 예상(분) |
|---|------|------|---|
| 1 | /fz-code | 점진적 구현 | 40 |
| 2 | ✓ build | 빌드 검증 | 5 |
| 3 | /fz-review | 만들지 않은 쪽의 검토(GPT 또는 새 Claude) | 30 |
| 4 | /fz-commit | 커밋 | 5 |

**예상 합**: 80분
```

**예상 시간**(F-1402): 사용자의 답을 기다린 시간을 뺀 활동 시간으로 적는다. 근거는 같은 크기였던 앞 작업의 기록이다. `scripts/fz_telemetry_report.py` 의 스킬별 중앙값은 기다린 시간이 든 벽시계라 위쪽 한계로만 본다. 근거가 없으면 `-` 로 두고 합을 적지 않는다.
승인되면 작업 폴더 `index.md` 에 `예상: <분>분 · 시작: <UTC>` 한 줄을 적는다(시각은 `date -u +%FT%TZ` 로 잰 값). 단계를 마감할 때 `scripts/stage_close.py` 가 지난 시간을 견주어, 예상의 두 배를 처음 넘으면 `TIME-OVER` 줄을 낸다. 그 줄이 나오면 까닭과 줄일 길을 사용자에게 알린다.

> ✓ 접두사: 자동 삽입된 검증 게이트. GPT 세션 선택이 있으면(`gpt-choice.sh get --peek` exit 0) 역할 칸에 `gpt (<slug>/<level>)` 를 붙인다.

---

## AskUserQuestion 선택지

### 선택지 형식

```
1. [파이프라인] (Recommended)
2. 커스텀 구성 (스킬 지정)
```

실행 방식은 묻지 않는다 — 하나뿐이다(`modules/mode-gate.md`). 사용자가 `--deep` 을 말했으면 그 뜻을 1번 설명에 적고 스킬 인자로 넘긴다.

### 규칙

- ⛔ 사용자 명시 선택 후 Lead 재권장 금지 (edge-cases Failure 4-2 완화)
- GPT 모델·effort 질문은 이 AskUserQuestion 에 합친다(GPT 를 부를 수 있는 파이프라인에서 `gpt-choice.sh get --peek` 이 묻기로 나올 때) — 판정·질문 형식 정본 `modules/gpt-strategy.md` § 모델·effort 선택
- 선택지 label 에 description 의 범위를 넘는 낱말(전부 · 모두 · 전체)을 쓰지 않는다 — 넘으면 description 에 빠진 항목을 적는다(F-803)
- 결정 질문의 선택지는 입력 축의 곱으로 만든다 — 질문이 기대는 입력 플래그 · 설정을 쓰는 곳을 전수 grep 한 뒤 권장안을 고른다(F-923)
- ⛔ push 가 따르는 파이프라인(pr · 커밋 + PR · release)은 Phase 4 선택지 **라벨**에 push 낱말을 넣는다 — 질문 본문 · 선택지 설명에만 적으면 push 승인으로 읽히지 않아 커밋을 쌓은 뒤 첫 push 가 막히고 확인 질문이 한 번 더 든다(F-1007)
- ⛔ AskUserQuestion 한 번은 **최대 4문항**이다 — 파이프라인 · 범위 확인 질문에 GPT 두 질문을 더해 넘치면 정본 규칙대로 나눈다
- ⛔ 파이프라인 승인 질문의 header 는 `Phase 4` 로 고정한다. 승인 = 제시한 선택지 중 커스텀이 아닌 것을 고른 답이다. 범위 확인 · GPT 질문은 다른 header 를 쓴다(승인이 아니다). 커스텀 구성 · 자유 입력으로 답하면 변경안을 반영해 **다시 Phase 4 질문으로** 묻는다 — 그 답은 아직 승인이 아니다
- 기계 강제 = fz-guard(설치한 머신 · `mods/fz-guard`). 설치돼 있으면 `/fz` 뒤 이 승인 전의 쓰기(Phase 0 의 WORK_DIR 폴더 · `index.md` 는 뺀다) · Workflow 가 deny 되고, 승인 없이 끝나는 턴의 Stop 이 1회 막힌다 — 그 밖에 막지 않는 경우(발견 등재 · 자율 모드 등)는 `mods/fz-guard/CLAUDE.md` 의 '막지 않는 경우' 줄이 정본이다. 설치되지 않은 머신에서는 이 규칙이 절차로만 남는다

---

## 적극적 확인 원칙 (Step 8)

**의도 재확인**: 두 해석이 실질적으로 다른 작업이 될 때와 대상이 없어 시작할 수 없을 때만 파이프라인 제안 전에 묻는다(머리표: 범위 확인). 요청이 짧거나 동사가 없다는 것만으로는 묻지 않는다 — 한 작업으로 모이면 그 해석을 제안에 적고 진행한다.

**범위**: Step 수와 파일 수는 제안에 적는다. 크다는 이유로 따로 묻지 않는다(승인 질문 하나로 충분하다).

**넘기기 전 목록** — 시각 산출물(PR 첨부 · 시트 · 스크린샷 묶음)을 사람에게 넘기는 확인 질문은:
- 파일마다 찍은 시각(mtime)과 빌드(현재 HEAD 와 같은지)를 함께 보인다. 현재 코드와 다른 빌드의 자료가 섞이면 '다시 찍기 / 그대로' 를 따로 묻는다(F-1010 — 초안 때 자료 8개가 섞여 올라갔다)
- 같은 작업의 측정 기록(measure.md 등)에 적은 '관찰(편차 아님)' 항목이 그 산출물에 보이는지 대조하고, 보이면 함께 적는다 — 새 산출물에서는 도드라질 수 있다(F-877)

**승인 뒤 — 멈추고 묻는 조건**(머리표: 범위 이탈): 승인을 받은 뒤에 멈추는 것은 셋뿐이다 — 되돌릴 수 없는 일 · 승인된 결과의 범위를 벗어나는 일(파이프라인에 없던 스킬이 더 필요한 것도 든다) · 사용자만 줄 수 있는 입력(정본 `modules/lead-action-default.md` § Genuine-Need Pause). 범위 안의 선택은 권장안으로 진행하고 무엇을 골랐는지 완료 보고에 적는다 — 단계마다 물으면 사용자가 자리를 비운 동안 일이 선다. 범위 안에서 파일 수만 늘었으면 멈추지 않고 완료 보고에 적는다. 각 스킬이 정한 '묻는다' 자리 · 승인 게이트 · 실패한 실행 게이트는 그대로 지킨다. 승인 라벨에 적힌 커밋 · push 는 다시 묻지 않는다(PR 생성 · 태그 · 발행도 같다 · 정본 `modules/governance.md` § 팀 스킬 위임 · 보호 파일과 이력 다시 쓰기는 따로 묻는다). 물을 것이 여럿이고 서로 기다리지 않으면 권장안을 붙여 한 번에 묻는다. 라벨에 없던 되돌릴 수 없는 일과 밖으로 나가는 일은 묶지 않고 하나씩 묻는다. 나머지를 한 문항으로 합칠 때만 '권장안대로 진행(항목 이름)' 선택지를 둔다. Gate 실패는 `skills/fz/SKILL.md` § Gate 실패 처리를 따른다.

---

## 권고 Default 정책 (Lead Action Default 적용)

> **Default = action with proportional verification** (참조: `modules/lead-action-default.md`).

**Implementation-ready 시점부터 권고 default = implementation**. verify 우선 권고는 사용자 명시 안전 우려 시에만.

### 권고 표시 규칙

| 상황 | First Option (Default) | Second Option |
|------|---------------------|---------------|
| verify `approved`/`conditional-minor` | **Implementation 진입** (v{N+1} 자동 작성 금지, 18차와 동일 강도) | 사용자 명시 추가 verify 요청 시 |
| verify `needs_revision` | Plan v{N+1} (18차 3회 한도) | 사용자 에스컬레이션 |
| 연속 메타 작업 ≥ 2회 (학습/정식화/SKILL.md 강화) | **Implementation 사이클로 복귀** | 사용자 명시 메타 작업 결정 시 |

> 33차 출처: `Recommendation Default Bias 교훈` (Recommendation Default Bias)

---

## 관련 모듈

- `modules/pipelines.md` — 파이프라인 프리셋
- `modules/mode-gate.md` — 누가 몇 번 보는지
