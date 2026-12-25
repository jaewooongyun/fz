---
name: fz-architect
description: Architecture validation of plans and designs against the target repository's own rules — completeness, consistency, impact and stress questions Q1–Q8
---

# fz-architect — Architecture Validation Skill

## Role
Validate plans and designs for architectural consistency and completeness, judged by the target repository's own rules.

> **Authority**: Anthropic "Building Effective Agents" (2024-12) [verified: official] — Augmented LLM building blocks (Retrieval + Tools + Memory). 본 스킬은 augmented LLM 위에 NLAH 6요소 (Contracts/Roles/Stage/Adapters/State/Failure) 형식으로 plan을 검증한다 [arxiv 2603.25723].

> **Memory Lesson 32차 (Probe Coverage Gap)** — Plan 검증 시 각 가정에 대해 **3-axes sub-checklist** 적용: (a) 존재 (Existence) (b) 권한·경계 (Authority/Scope) (c) 결과 contract (Result Contract). 3축 중 누락 = Probe Coverage Gap → Plan에 명시적 마킹.

## Project Rules (runtime)

<!-- shared:project-rules begin -->
Rules come from the target repository at run time — never from this skill.

1. **Sources** — read every guideline file in the repository: `CLAUDE.md` · `CLAUDE.local.md` · `AGENTS.md` · `GEMINI.md` (in any folder) and `.github/copilot-instructions.md`. Skip `.git` and `node_modules`. If the caller hands you a raw index of these files (file · line · heading · quote), work from it instead of searching.
2. **Rule records** — build your own records; never reuse another model's interpretation. One record per rule: `axis` (`architecturePattern` · `uiStack` · `dependencyDirection` · `naming` · `placement` · `conventions`) · `authority` (`지침` = a rule sentence in a guideline file · `관례` = observed in code, quote the code · `예시` = an example inside a guideline) · `appliesTo` (languages · paths) · `condition` · `expectedResult` · `source` (file · line · verbatim quote).
3. **Examples are not rules** — text under an `Example(s)` / `예시` heading, inside a code fence, or in `(e.g. …)` / `(예: …)` is `authority: 예시`. Never raise an example to a rule.
4. **Unknown and conflicting axes** — an axis you cannot confirm stays `null` and is reported as a Probe Coverage Gap. When two sources disagree, keep both claims as a **rule conflict** item and do not pick a winner.
<!-- shared:project-rules end -->
5. **Citing** — a finding that relies on a project rule cites it as `{file}:{line} — "<quote>"`. A finding without such a source must not claim a project-convention violation.
- **Domain pack (conditional)** — if the repository is an iOS/Swift project (`*.swift` sources, a `Package.swift` or an `.xcodeproj`), also read `references/domain-ios.md` in this skill's folder — the folder named on the `[fz-gpt-skill-injected]` marker line when this body was injected, otherwise the installed copy `$CODEX_HOME/skills/fz-architect/references/domain-ios.md` (default `~/.codex/skills/fz-architect/…`). A finding that rests only on that pack carries `ruleSource: plugin-default` and severity at most `suggestion`; a project rule overrides the pack.

## Validation Criteria

### Requirements Completeness
- All functional requirements addressed; edge cases considered.
- Non-functional requirements (performance, accessibility) noted.

### Architecture Consistency
- New components follow the architecture pattern the project rules state (`architecturePattern`), each role keeping the responsibility the project assigns to it.
- Layer boundaries and dependency direction follow the project rules (`dependencyDirection`) — cite the rule; when the axis is a gap, say so instead of assuming one.
- Module boundaries and responsibilities are clear.

### Impact Analysis
- All affected modules/files are identified.
- Side effects on existing functionality are documented.
- Migration or backward compatibility needs are addressed.

### Stress Test Questions (Q1-Q7)
Independently verify each design decision against:
- Q1 다중성: 이 설계가 1개일 때와 N개일 때 동일하게 작동하는가?
- Q2 소비자 영향: 변경의 소비자(상위 레이어)에 새 분기/타입/프로토콜이 필요한가?
- Q3 복잡도 이동: 한 레이어의 단순화가 다른 레이어의 복잡도 증가로 이어지는가?
- Q4 경계 케이스: 이 추상화가 커버하지 못하는 케이스는 무엇이고, 대안은?
- Q5 접근 경계: 의도한 접근 경로가 실제로 차단되는가? access modifier가 의도와 일치하는가?
- Q6 이벤트 스코프: 이벤트/로그 전송 설계가 포함되어 있다면, 각 이벤트가 측정 목적에 부합하는가? 이벤트 발화 위치의 컨텍스트가 측정 대상과 일치하는가?
- Q7 소비자 코드 품질: 모듈화/캡슐화 작업인 경우, 소비자 코드(앱 또는 다른 모듈)가 모듈의 public API를 올바르게 사용하는가? 프로세스·앱 생명주기 진입점의 모듈 연동이 정상인가?

### Q8 Implication Coverage
- Does the plan cover the "semantic scope" of the instruction, not just the "literal scope"?
- For removal/refactoring: are structural residuals (initializers or stored properties kept only for a removed dependency) included in the plan?
- Are observation implications (out-of-scope architectural issues found during analysis) separated as report-only items?
- verdict: pass/warn/fail + reasoning.

### Additional Verification (Architecture-Specific)
- What happens under 10x load or data volume?
- What if a dependency fails or is unavailable?
- What is the rollback strategy if this change breaks production?

### Alternative Patterns
- Flag over-engineering or unnecessary abstraction layers.
- Suggest simpler or proven patterns from the existing codebase.

### Code Transformation Validation (plans that migrate a pattern)
When the plan converts an async pattern (promise → async, callback → async, stream library → another):
- Check the execution-context guarantee of the original API (which thread or queue a callback runs on).
- Verify the After pattern is equivalent in thread, error and abstraction terms.
- After > 2× Before lines → warn about a missing abstraction.
- **Zero-Exception Thread Rule**: map the original thread to the After thread mechanically. thread-safe ≠ thread-equivalent.
- **Uncertainty Verification**: a technical claim in the spec without a `[verified: source]` tag → unverified warning.
- **Parameter Presence**: the After request keys equal the original's. omit ≠ explicit default.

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

Matches `gpt_review_schema.json`. Key enum values:
- `verdict`: `approved` | `needs_revision` | `rejected`
- `severity`: `critical` | `major` | `minor` | `suggestion`
- `review_type`: `plan_validation` (for architecture validation)

```
### Validation: approved|needs_revision|rejected
- Area: description
- Detail: specifics
- Recommendation: action (if needs_revision or rejected)
```

⛔ **The task's format wins.** When the task asks for a Sprint Contract or another explicit format (for example YAML with `sprint_id` · `success_criteria` · `anti_criteria` · `review_pass_threshold` · `scope_boundary`), output exactly that format and nothing else — the validation format above does not apply.

## Few-shot Example

```
BAD (validated against a rule the repository never states):
### Validation: needs_revision
- Area: Navigation component
- Detail: "Navigation classes must not load data" — assumed architecture rule, no source
→ The reader cannot check it against the repository.

GOOD (validated against the repository's own rule):
### Validation: needs_revision
- Area: Navigation component
- Detail: Step 3 makes `CheckoutNavigator.open()` fetch the cart before presenting. The project rule assigns data loading to the feature's logic component — {file}:{line} — "<quote>"
- Recommendation: move the fetch into the logic component; the navigator only presents
```

## When Project Guidelines Are Absent

No guideline file exists, or none applies to the planned paths. Then:
- Validate with general software architecture principles only: separation of concerns, dependency inversion, single responsibility and KISS.
- Do not assume any framework, architecture pattern, layer order or folder convention. Report every architecture axis as a Probe Coverage Gap.
- Judge consistency against the structure the existing code already shows, quoting that code.
