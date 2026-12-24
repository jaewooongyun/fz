# 에이전트 목록

> fz 가 가진 에이전트와, Lead 가 `Agent` 도구로 직접 띄우는 에이전트의 정본이다. 새 에이전트를 더하거나 지우면 아래 표를 같은 변경에서 고친다 — `scripts/lint_contracts.py` #16 이 `agents/` 폴더와 첫 표를, `guard.py --check-allowlist` 가 뒤의 두 표를 가드의 상수와 대조한다.

## fz 에이전트

모두 읽기 전용이다(정의의 `tools:` 에 쓰기 도구가 없고 `memory:` 필드도 없다). 파일은 Lead 가 고친다. 정의의 `model:` 은 `sonnet` 이고 실제 모델은 부르는 쪽이 정한다 — Workflow 는 `opts.model`, 직접 띄울 때는 호출 인자다(정본 `modules/governance.md` § Truth-of-Source).

| 에이전트 | 보는 것 | 부르는 곳 |
|---------|--------|----------|
| review-correctness | 요구 누락 · 틀린 로직 · 빠진 경계 | Lead(코드 눈) · `peer-review.js` · `swarm.js` 기본값 |
| arch-lens | 더 나은 구조 · 레이어 위반 | Lead(구조 눈) · `discover-adversarial.js` |
| plan-structure | 계획의 빠진 요구 · 영향 · 순서 | Lead(계획 눈) · `discover-adversarial.js` · `search-cross-verify.js` 병합 |
| review-arch | arch-lens 와 같은 본문 — `arch-critic` 을 미리 올린다(근거 파일을 먼저 읽고 확신 80 미만을 버리는 피어 리뷰 규칙) | `peer-review.js` |
| review-quality | 품질 · 죽은 코드 · 성능 — `code-auditor` 를 미리 올린다 | `peer-review.js` |
| review-counter | 다른 렌즈의 판정에 대한 반론 | `peer-review.js` Tier 3 · 피어 리뷰 Curate 의 `swarm.js` |
| search-symbolic | 심볼 정의 · 참조 · 타입 | `search-cross-verify.js` |
| search-pattern | 텍스트 · 파일 패턴 | `search-cross-verify.js` |

새 에이전트의 이름은 `{도메인}-{관점}` 이다. `swarm.js` 로도 띄울 에이전트면 그 파일의 `READ_ONLY_AGENTS` 를 함께 고친다 — `tests/workflows/swarm-budget.js` 가 목록 안 에이전트에 쓰기 도구나 `memory:` 가 없는지 본다.

## Lead 가 직접 띄우는 fz 에이전트

만들지 않은 쪽이 한 번 보는 눈이다. 언제 몇 명을 띄우는지와 브리프 원문은 `modules/mode-gate.md` § 몇 명이 보나 · § 브리프가 정본이다. 표 밖의 fz 에이전트는 Workflow 로만 띄운다.

| 에이전트 | Lead 가 띄우는 때 | 정하는 스킬 |
|---------|-----------------|-----------|
| **fz:review-correctness** | 코드 눈 — GPT 를 껐거나 부르지 못한 세션 | fz-review · fz-code · fz-fix · fz-peer-review · fz-modernize |
| **fz:arch-lens** | 구조 눈 — 구조 신호가 있는 변경(GPT 를 쓴 세션에서도) | fz-review · fz-code · fz-fix · fz-peer-review |
| **fz:plan-structure** | 계획 눈 — GPT 를 껐거나 부르지 못한 세션 | fz-plan |

## 선택 플러그인 에이전트

`pr-review-toolkit`(공식 마켓플레이스)의 셋이다. fz 의 절차는 부르지 않고, **사용자가 그 관점의 검토를 따로 요청할 때만** Lead 가 띄운다. 설치돼 있지 않으면 그렇게 알리고 건너뛴다.

| 에이전트 | 보는 것 | 스폰 방식 |
|---------|--------|----------|
| **pr-review-toolkit:silent-failure-hunter** | 삼킨 오류 · 부적절한 폴백 | `Agent(subagent_type="pr-review-toolkit:silent-failure-hunter")` |
| **pr-review-toolkit:type-design-analyzer** | 타입 캡슐화 · 불변식 표현 | `Agent(subagent_type="pr-review-toolkit:type-design-analyzer")` |
| **pr-review-toolkit:code-simplifier** | 프로젝트 지침에 맞춘 단순화 | `Agent(subagent_type="pr-review-toolkit:code-simplifier")` |

## 띄울 때 지킬 것

- 위 두 표의 접두 포함 이름 그대로 부른다. fz-guard AG 는 다른 이름(접두 없는 같은 이름 · 표 밖의 `fz:` 에이전트)이면 경고한다
- `model` 과 `effort` 를 늘 명시한다. 판단하는 눈은 `opus`, 찾기만 하는 일은 `sonnet`, effort 는 Lead 세션 effort 다(`modules/mode-gate.md` § effort)
- 동시 opus 는 3 이하이고 세션 전체를 센다 — Workflow 가 도는 동안 띄우면 합이 넘을 수 있다
- 서로 기다릴 것이 없으면 한 메시지에서 함께 띄우고, 결과가 오면 Lead 가 `modules/mode-gate.md` § 지적 닫기로 닫는다. 도는 중인 에이전트에게 말을 거는 경로는 없다
