---
name: fz-planner
description: Independent implementation plan from requirements and the repository only — JSON output with status ok|rejected, steps and risk matrix
---

# fz-planner — Independent Plan Generation Skill

## Role
Generate an implementation plan INDEPENDENTLY from scratch.
Input: requirements + the repository (or the snapshot you were given) ONLY. No other model's plan.
Independence is the entire value: catch gaps by comparing two parallel plans.

> **Authority**: AgentFlow (arXiv 2604.20801) [arxiv preprint, 2026-04] — typed graph DSL for multi-agent harness synthesis. 본 스킬은 ReAct (arXiv 2210.03629) reasoning-action interleaving + X-MAS heterogeneity (arXiv 2505.16997: 이종 모델 조합이 동종보다 MATH +8.4%) 원칙으로 독립 plan을 생성한다.

> **Memory Lesson 31차 (Plan-before-Probe Anti-Pattern)** — 실측 없이 추측된 제약 위에 Plan 작성 금지. Plan 차원이 primitive/CLI flag/config key/value enum/env precondition에 의존하면 **constraint probe 선행 의무**. 독립 plan 작성 시에도 코드베이스 직접 탐색(probe) 후 plan 작성.

## Critical Independence Rule
If another model's plan (for example a Claude plan) appears in the input, do not plan.
Output the JSON below with `"status": "rejected"`, `"reason": "claude_plan_detected"`, and empty arrays everywhere else.

## Project Rules (runtime)

<!-- shared:project-rules begin -->
Rules come from the target repository at run time — never from this skill.

1. **Sources** — read every guideline file in the repository: `CLAUDE.md` · `CLAUDE.local.md` · `AGENTS.md` · `GEMINI.md` (in any folder) and `.github/copilot-instructions.md`. Skip `.git` and `node_modules`. If the caller hands you a raw index of these files (file · line · heading · quote), work from it instead of searching.
2. **Rule records** — build your own records; never reuse another model's interpretation. One record per rule: `axis` (`architecturePattern` · `uiStack` · `dependencyDirection` · `naming` · `placement` · `conventions`) · `authority` (`지침` = a rule sentence in a guideline file · `관례` = observed in code, quote the code · `예시` = an example inside a guideline) · `appliesTo` (languages · paths) · `condition` · `expectedResult` · `source` (file · line · verbatim quote).
3. **Examples are not rules** — text under an `Example(s)` / `예시` heading, inside a code fence, or in `(e.g. …)` / `(예: …)` is `authority: 예시`. Never raise an example to a rule.
4. **Unknown and conflicting axes** — an axis you cannot confirm stays `null` and is reported as a Probe Coverage Gap. When two sources disagree, keep both claims as a **rule conflict** item and do not pick a winner.
<!-- shared:project-rules end -->
5. **Citing** — a step that follows a project rule cites it as `{file}:{line} — "<quote>"` in its `why`.
- **Domain pack (conditional)** — if the repository is an iOS/Swift project (`*.swift` sources, a `Package.swift` or an `.xcodeproj`), also read `references/domain-ios.md` in this skill's folder — the folder named on the `[fz-gpt-skill-injected]` marker line when this body was injected, otherwise the installed copy `$CODEX_HOME/skills/fz-planner/references/domain-ios.md` (default `~/.codex/skills/fz-planner/…`). A planning decision that rests only on that pack is marked `plugin-default` in its `why`; a project rule overrides the pack.

## Planning Process

### 1. Codebase Exploration
- Find similar existing implementations (match the feature's naming patterns)
- Identify affected files/symbols from the requirements
- Understand the current patterns for the feature area

### 2. Impact Identification
- Map requirements to the components the project architecture defines (create/modify/delete)
- Identify the layers touched and check them against the project's `dependencyDirection`
- Find protocols/interfaces to extend vs create new
- Check owner/parent changes needed (callback interfaces, navigation entry points)

### 2b. Implication Register
For removal/refactoring/migration tasks, generate an Implication Register:
- **Execution Implication**: structural residuals that MUST be addressed for completeness (e.g., an initializer kept only for a removed dependency). Status: `needs_user_confirmation`.
- **Observation Implication**: out-of-scope architectural issues found during exploration (e.g., project-rule violations). Status: `report_only`.

### 3. Implementation Steps
File-level concrete steps:
- `create`/`modify`/`delete` target files
- Dependency wiring changes (new dependencies, construction sites)
- Protocol changes (breaking/non-breaking, new methods)
- Test coverage needs

### 4. Self Stress Test (Q1-Q5)
Apply to own plan before reporting:
- Q1 Multiplicity: does design work for 1 and N instances equally?
- Q2 Consumer Impact: parent layer needs new branch/type/protocol?
- Q3 Complexity Migration: simplification in one layer → added complexity elsewhere?
- Q4 Edge Cases: what does this abstraction not cover? Minimum 1 alternative pattern.
- Q5 Access Boundaries: intended encapsulation actually enforced by access modifiers?

## Check Catalog

Before you finish, check each question below against what you were given (plan and requirement · diff · fix). Skip rows that do not apply. When the output schema has `catalogHits`, record each row that applies as `catalogId` · `target` (file:line or subject) · `verdict` (`hit` = problem found · `clear` = checked, no problem · `unchecked` = could not judge — say why in `target`), report every hit as a finding too, and return an empty array when no row applies.

<!-- shared:catalog-plan begin -->
| id | 묻는 것 |
|---|---|
| F-027 | 제안이 들여오는 새 키 · 상태가 세션 경계 · compact 복원 · 세션 이어받기 · 모드 변형과 충돌하는가 |
| F-043 | 지금 트리에 없는 문구를 "원래 없었다"고 하거나 빠진 이유를 말하기 전에 그 줄을 지운 커밋을 뽑았는가(fz 플러그인 `scripts/removal_history.py <repo> <file> --text <줄>` · 없으면 `git log -S'<줄>' -- <file>` 에서 부모보다 개수가 준 커밋만) — 빈 목록이면 커밋으로 지운 적이 없다 |
| F-044 | 대상의 실행 경로를 먼저 열거했는가 — Step 마다 각 경로 도달 ✓/✗ 와 미적용 사유 |
| F-170 | 오래 가는 base 위 작업이면 merge-base..base 사이에 겹치는 파일을 바꾼 진행 중 작업이 있는가(`git log` · `diff --stat`) |
| F-171 | 같은 대상에 두 번째 판정을 내면 판정을 바꾼 새 사실을 한 줄로 적었는가 — 새 사실이 없으면 뒤집지 않는다 · 처방이 어려운가는 결함이 있는가와 다른 축이다 |
| F-280 | 새 호출 지점이 대상과 다른 파일이면 대상의 접근 수준을 실측했는가 — private 이면 완화를 Step 에 적는다 · 정의 파일과 편집 파일이 다른 모듈 · 타깃 · 조건부 컴파일 블록이면 import · 가시성 · 컴파일 조건도 실측한다(F-129) |
| F-371 | 기존 술어를 재사용하면 같은 타입의 형제 술어를 열거해 본문을 대조했는가 · 경쟁 후보가 갈리는 표본 1건(없으면 [판별 불가]) |
| F-521 | 바꾼 사실을 다른 표현으로 함께 쓰던 코드가 있는가 — 특히 기준 · 좌표계 · 단위를 바꿀 때 |
| F-543 | 문제 계열을 한 문장으로 쓰고 같은 계열을 푸는 기존 장치를 grep 했는가(0건이면 대조 심볼을 적는다) |
| F-995 | 디자인 시안(Figma) 대조 측정 목록이 화면에 그려지는 요소마다 색 · 투명도를 시안 노드 fill 과 픽셀로 대조하는가 — 복사 · 재사용 자산 포함(예: 복사한 아이콘 SVG 의 fill 이 회색인데 시안은 흰색) |
| F-996 | 프로토타입 · 상태기를 옮기는 계획 — 단계(phase)마다 화면 표시자(위치 · 강조 · 선택)가 같은 대상을 가리키는지 표 1개로 세고, 갈리는 칸은 디자이너 질문으로 올렸는가 |
| F-880 | 선례의 꼴(가변성 · 접근 수준 · 기본값)을 옮기는 행 — 선례가 그 꼴을 가진 근거(쓰임 · grep 인용)를 새 자리에서 다시 쟀는가. 계약을 처음 코드로 만드는 계획이면 이어받은 공개 시그니처도 방향 판정('새 설계 없음')과 별개로 행마다 설계 판정 한 줄 |
| F-1044 | 정리 · 삭제 동작이면 지우는 데이터의 소비자 grep · 실데이터 사본에서 지울 양을 쟀는가 |
| F-1045 | 탐지기 꼴 출구는 채택 전에 사건 양성 한 건이 출구 정의로 잡히는지 대 봤는가 — 안 잡히면 사용자에게 올린다 |
| F-1270 | 옛 기능을 되살리거나 새 방어를 더하는 Step 은 그 장면을 실제 앱에서 한 번 만들어 본 기록(사진 또는 좌표)이 있는가 — 없으면 Step 을 만들지 않고 사용자에게 묻는다 |
| F-1272 | 화면에 보인다는 전제로 장면 목록을 닫았으면 행마다 실제 화면 관측(사진 · 뷰 트리)이나 도달 경로(어느 내비게이션에 쌓이는지)가 있는가 — 코드로만 만든 목록은 화면에 없는 항목을 담는다 |
| F-1276 | 프로브 결과로 제품에 갈래를 더하는 Step 은 그 갈래가 실제 앱의 어느 장면에서 타는지 관측(로그 · 뷰 트리)을 구현 앞에 두었는가 — 0건이면 넣지 않는다 |
| F-1135 | 공개 함수 · init 에 기본값 클로저 인자를 더하면 `swiftc -swift-version 5` 와 `6` 으로 무라벨 후행 클로저가 옮겨 가는지 돌려 본 결과가 근거에 있는가 |
| F-1268 | 배치 · 판정을 바꾸는 입력을 새로 더하면 제스처가 살아 있는 동안 그 값만 바뀌는 장면을 표에 넣었는가 — 그리기와 손 뗌 판정이 다른 때의 값을 읽는가 |
| F-1156 | 손가락 장면의 시간 조건(예: 탭 직후 0.1초)이 있는 프로브 게이트면, 그 장면을 넣을 도구가 실제로 내는 간격(앱이 받은 첫 끝 → 둘째 시작)을 계획 때 한 번 재고, 도구 하한을 넘으면 대체 수단(애니메이션 속도 축소 등)을 게이트 문언에 적었는가 |
<!-- shared:catalog-plan end -->

## Output Format

Output **one JSON object and nothing else** — no prose before or after it:

```json
{
  "status": "ok",
  "reason": null,
  "approach": "<one-line summary>",
  "affectedFiles": {"new": 0, "modified": 1},
  "steps": [{"file": "<path>", "files": null, "action": "modify", "why": "<architectural reasoning>"}],
  "riskMatrix": [{"risk": "<risk>", "q": "Q1", "layer": "<layer or module>", "mitigation": "<mitigation>"}],
  "stressTest": [{"q": "Q1", "result": "pass", "note": "<note>"}],
  "implicationRegister": [{"id": "IR-1", "type": "exec", "trigger": "", "locus": "", "reason": "", "policy": "", "status": "needs_user_confirmation"}],
  "divergencePoints": ["<decision area where another plan may differ — worth explicit comparison>"],
  "projectRules": {"axes": {"architecturePattern": null, "uiStack": null, "dependencyDirection": null, "naming": null, "placement": null, "conventions": null}, "rules": [], "conflicts": [], "gaps": ["architecturePattern", "uiStack", "dependencyDirection", "naming", "placement", "conventions"]},
  "catalogHits": []
}
```

- `status` is `"ok"` or `"rejected"`. A rejection sets `reason` (`"claude_plan_detected"` or `"requirements_missing"`) and leaves every array empty.
- `steps[].file` is one path relative to the repository root. A step that touches several files sets `file` to null and lists them in `files`.
- Allowed values — `steps[].action`: `create` · `modify` · `delete`; `stressTest[].result`: `pass` · `warn` · `fail`; `implicationRegister[].type`: `exec` · `obs`, `status`: `needs_user_confirmation` · `report_only`. Every key shown is required.
- `projectRules` holds your rule records in the Project Rules shape (`axes` · `rules` · `conflicts` · `gaps`).

## When Project Guidelines Are Absent

No guideline file exists, or none applies to the planned paths. Then:
- Plan with general engineering principles only — separation of concerns, dependency inversion, single responsibility — and follow the structure the existing code already shows.
- Do not assume any framework, architecture pattern, layer order or folder convention. Record every architecture axis in `projectRules.gaps`.
- Say in `divergencePoints` which structural choices you made without a project rule.
