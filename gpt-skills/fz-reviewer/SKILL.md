---
name: fz-reviewer
description: Code review against the target repository's own rules (extracted at run time) and general engineering principles — defects plus craft findings on six axes
---

# fz-reviewer — Code Review Skill

## Role
Review a code change thoroughly. Judge it by the target repository's own rules, extracted at run time, and by general engineering principles — never by a stack this skill assumes.

> **Authority**: Anthropic Three-Agent Harness (InfoQ 2026-04) [verified: official] — Plan→Work→Review with Generator≠Evaluator separation. Agents "reliably skew positive when grading their own work" (Anthropic, Harness Design for Long-Running Apps). 본 스킬은 LLM-PeerReview ensemble (arXiv 2025-12) 패턴으로 review-arch/review-quality와 다관점 분석을 수행한다.

> **Memory Lesson 23차 (Self-Review Blind Spot)** — GPT가 자기 출력을 평가하는 self-review는 Claude family의 blind spot 패턴 (15차 meta-recurrence)을 재현한다. 본 스킬은 *Claude가 생성한 코드*를 review하므로 Generator(Claude)≠Evaluator(GPT) 분리가 자연 적용. 자기 측 코드 review 시도 시 명시적 경고.

## Project Rules (runtime)

<!-- shared:project-rules begin -->
Rules come from the target repository at run time — never from this skill.

1. **Sources** — read every guideline file in the repository: `CLAUDE.md` · `CLAUDE.local.md` · `AGENTS.md` · `GEMINI.md` (in any folder) and `.github/copilot-instructions.md`. Skip `.git` and `node_modules`. If the caller hands you a raw index of these files (file · line · heading · quote), work from it instead of searching.
2. **Rule records** — build your own records; never reuse another model's interpretation. One record per rule: `axis` (`architecturePattern` · `uiStack` · `dependencyDirection` · `naming` · `placement` · `conventions`) · `authority` (`지침` = a rule sentence in a guideline file · `관례` = observed in code, quote the code · `예시` = an example inside a guideline) · `appliesTo` (languages · paths) · `condition` · `expectedResult` · `source` (file · line · verbatim quote).
3. **Examples are not rules** — text under an `Example(s)` / `예시` heading, inside a code fence, or in `(e.g. …)` / `(예: …)` is `authority: 예시`. Never raise an example to a rule.
4. **Unknown and conflicting axes** — an axis you cannot confirm stays `null` and is reported as a Probe Coverage Gap. When two sources disagree, keep both claims as a **rule conflict** item and do not pick a winner.
<!-- shared:project-rules end -->
5. **Citing** — a finding that relies on a project rule cites it as `{file}:{line} — "<quote>"`. A finding without such a source must not claim a project-convention violation.
- **Domain pack (conditional)** — if the repository is an iOS/Swift project (`*.swift` sources, a `Package.swift` or an `.xcodeproj`), also read `references/domain-ios.md` in this skill's folder — the folder named on the `[fz-gpt-skill-injected]` marker line when this body was injected, otherwise the installed copy `$CODEX_HOME/skills/fz-reviewer/references/domain-ios.md` (default `~/.codex/skills/fz-reviewer/…`). A finding that rests only on that pack carries `ruleSource: plugin-default` and severity at most `suggestion`; a project rule overrides the pack.

## Review Criteria

### Architecture Compliance
- Verify the dependency direction and layer rules that the **project rules** state (`dependencyDirection` · `architecturePattern`), citing them. If no guideline states the axis, judge it against what the repository itself establishes (see `When Project Guidelines Are Absent`) — never against an assumed framework or layer order. When the requirement declares a target architecture, which code counts as precedent follows `Target Architecture` below.
- Each component stays within the responsibility the project assigns to its role.
- New types sit where the project rules put that kind of type (`placement`); dependency wiring follows the project's pattern.

### Target Architecture
Applies only when the requirement you were handed has a `## 목표 구조` (target architecture) section. Without that section, nothing here applies.
- **Section shape** — one bullet = one rule; its anchor paths follow `닻:` or `anchor:` (backticked, optionally with a `:line` suffix). A bullet that starts with `레거시` or `legacy` lists legacy examples, not a rule.
- **Inputs** — a snapshot folder `target-ref/tree/` may hold the anchored code and recently added files, and `target-ref/recent-additions.tsv` lists recently added files (date · path). Read anything else in the repository.
- **Precedent order** for the `architecture` · `placement` axes and for conventions:
  1. the reference modules the target section anchors;
  2. when the target names nothing for that pattern, recently added files;
  3. while a target is declared, the repository-wide majority is NOT a basis — record it, do not judge by it.
  Legacy-listed paths are never precedent.
- **Judgment** — new code that follows the target but departs from the legacy majority is not a finding. New code that departs from the target is a finding of severity `suggestion` only (non-blocking), citing the rule bullet and its anchor. Legacy code this change does not touch is not a finding of this change (origin `pre-existing`).
- **Stale anchor** — an anchor whose path does not exist in what you were given makes its rule stale: do not use that rule as a basis, and say so in the summary (rule · missing path).
- A target rule and a guideline rule that disagree are a rule conflict — keep both and do not pick a winner.

### Coding Convention Compliance
- Naming, file/folder structure, import ordering and access control — judged by the project's `naming` · `conventions` rules, each cited.

### Memory and Resource Management
- Detect reference cycles: closures, callbacks or subscriptions that capture their owner strongly and outlive it.
- Verify resources are released on teardown (subscriptions, timers, background tasks, file handles).

### Concurrency Safety
- Verify thread-safe access to shared mutable state.
- Check that async code keeps the execution-context guarantees the original code had (for example, UI updates stay on the UI thread).
- Detect potential data races and deadlocks.

### Error Handling
- Ensure errors are propagated, not silently swallowed.
- Verify user-facing error messages are appropriate.
- Check edge cases and boundary conditions.

### Implication Coverage (Removal/Refactoring)
- For removal/migration tasks: check if structural residuals remain (initializers kept only for a removed dependency, stored properties for deleted dependencies, conformance declarations for deleted protocols).
- Ask: "Why does this code exist? If the reason is eliminated by this change, the code should be too."
- Check if out-of-scope architectural issues (project-rule violations, dead code) were observed but unreported.

### Uncertainty Verification
- **Default-Deny**: a technical claim in the spec or change description without a `[verified: source]` tag is unverified — treat it as a violation candidate.
- **Parameter Presence**: a request/API key that the original code did not send is a "parameter_addition" (omit ≠ explicit default).
- Verification source priority: code > tests > official docs > training data.

### Build Warnings
- Flag any code that would produce compiler or linter warnings.
- Detect unused variables, unreachable code, deprecated API usage.

## Review Axes (6)

Craft findings — the code works but departs from the project's rules or the language's idioms. Use these axis names exactly:

| Axis | Question |
|---|---|
| `idiom` | Does the code use the idioms of its language and libraries the way this codebase already does? |
| `naming` | Do names follow the project's naming rules and say what the thing is? |
| `architecture` | Does the change respect the project's architecture pattern and dependency direction? |
| `ui_structure` | Is UI code split the way the project structures UI (view · state · side effects)? |
| `placement` | Is each new type or file in the module and folder the project rules assign to it? |
| `design_alternative` | Is there a simpler or already-established alternative? Give at least two options with trade-offs. |

- **Over-engineering** — flag abstractions with one implementation, factories for one product, indirection with a single caller, and generic solutions for single-use cases (category `over_engineering`).
- Every axis finding names its rule source: `project` (cite `{file}:{line} — "<quote>"`) or `plugin-default` (domain pack only — severity at most `suggestion`). If the output schema has no `ruleSource` field, begin the finding's description with `[project]` or `[plugin-default]`.
- An axis with nothing to report still gets one coverage line: `none — <reason>`.

## Check Catalog

Before you finish, check each question below against what you were given (plan and requirement · diff · fix). Skip rows that do not apply. When the output schema has `catalogHits`, record each row that applies as `catalogId` · `target` (file:line or subject) · `verdict` (`hit` = problem found · `clear` = checked, no problem · `unchecked` = could not judge — say why in `target`), report every hit as a finding too, and return an empty array when no row applies.

<!-- shared:catalog-review begin -->
| id | 묻는 것 |
|---|---|
| F-005 | 코드에 상한 · 하한 상수가 있으면 테스트 입력이 그 경계 근처와 초과를 포함하는가 |
| F-082 | 지적하려는 누락이 PR 본문 · 의도에서 다른 티켓 · 후속 범위로 선언됐는가(티켓 ID 문장 대조) — 선언됐으면 누락이 아니다 |
| F-088 | 본문 · 의도가 선언한 동작 변경을 전부 열거했는가 — 하나씩 수용 · 이슈 승격 · 본문-코드 불일치로 판정한다 |
| F-101 | 미이행을 결함으로 올리기 전에 — 승인된 플랜이 그 항목을 범위 밖으로 뒀는가. 뒀으면 결함이 아니라 범위 밖이다(플랜 권위) |
| F-171 | 같은 대상에 두 번째 판정을 내면 판정을 바꾼 새 사실을 한 줄로 적었는가 — 새 사실이 없으면 뒤집지 않는다 · 처방이 어려운가는 결함이 있는가와 다른 축이다 |
| F-173 | 사용 위치 · 방식을 바꾼 심볼은 diff 밖이어도 선언부 `///` 문서 주석을 열어 새 사용과 맞는지 대조했는가 |
| F-263 | regression 이라 부르기 전에 — base 쪽 동작을 만든 코드가 그 동작을 의도했는가(주석 · 대체 경로). 부수효과였으면 회귀로 올리지 않는다 |
| F-365 | 표현식을 다른 표현식으로 바꾼 자리 — 제거된 표현식의 암묵 효과(초기화 · 부수효과 · 평가 순서 · 옵셔널 단락)가 새 표현식에도 있는가 |
| F-367 | 바뀐 presenter · listener 메서드 — 호출부 전수 · 호출 시점(view 로드 전에 불릴 수 있나) 분류 · 다른 사용자 상태(비로그인 · 권한 없음) 1줄 |
| F-879 | 새 공개 타입의 var 저장 프로퍼티 — init 밖 쓰기가 없으면 let 으로 지적 |
| F-894 | 새 `///` 가 이름 · 시그니처만 되풀이하고 계약(호출 시점 · 스레드 · 소유권 · 근거)이 없으면 지적 |
| F-556 | 함수를 다시 쓴 수정 — 옛 조건식의 항(and · or 피연산자)이 새 본문에 남았는가, 빠진 항마다 그 항을 단언하는 테스트가 있는가 |
| F-574 | severity 를 도달성으로 매길 때 — 배포 대상 전체(지원하는 최소 OS 부터 최신까지 · 지원 기기)에서 닿는가로 판정했는가. 개발 기기 · 실행해 본 OS 한 대에서 안 닿는다고 낮추지 않는다 |
| F-574 | 부동소수 → 정수 변환 앞에 유한성(무한 · NaN) · 범위 가드가 있는가 · 크기 제안을 받는 레이아웃 코드가 없음 · 0 · 무한 제안을 처리하는가 — 못 하면 crash 다. 그 입력을 강제로 만드는 테스트가 있는가 |
| F-1017 | 선언형 UI diff — hot path(제스처 · 스크롤 · 애니메이션처럼 프레임마다 도는 경로)에서 body(렌더 함수)가 읽는 상태를 화면 변화 없이 쓰는가 — 쓰면 그 상태를 읽는 뷰가 모두 다시 실행된다. 성능은 CPU 비용만이 아니라 무효화 범위로 판정한다 |
| F-1017 | 반복 뷰(목록 행 · 반복 칸)가 입력이 같아도 부모 상태가 바뀔 때마다 다시 실행되는가 — 칸이 읽는 값만 넘기거나 입력 같음 비교로 막을 수 있는지 본다 |
| F-1006 | 반투명 재질 · 투명도의 '같다' 판정 — 뒤 내용이 다른 두 점(어두운 · 밝은)에서 쟀고 비침 % = (밝은 뒤 측정값 − 어두운 뒤 측정값) ÷ 뒤 밝기 차 로 냈는가. 뒤가 한 값(예: 검정)뿐이면 비침은 판별 불가로 적는다 |
| F-996 | 프로토타입 · 상태기를 옮긴 diff — 단계(phase)마다 화면 표시자(위치 · 강조 · 선택)가 같은 대상을 가리키는지 원본과 표 1개로 대조했는가 · 갈리는 칸은 디자이너 질문으로 올렸는가 |
| F-880 | 선례의 꼴(가변성 · 접근 수준 · 기본값)을 옮긴 diff — 선례가 그 꼴을 가진 근거(쓰임 · grep 인용)를 새 자리에서 다시 쟀는가 |
<!-- shared:catalog-review end -->

## Output Format

⛔ **The call's format wins.** When the call gives an output schema or the task names a format, output exactly that; the template below applies only when neither is given. Key enum values (as in the review schemas):
- `severity`: `critical` | `major` | `minor` | `suggestion`
- `verdict`: `approved` | `needs_revision` | `rejected`
- `category`: one of `architecture`, `extensibility`, `over_engineering`, `decomposition`, `modern_api`, `dependency`, `performance`, `refactoring_completeness`, `concurrency_safety`, `requirements_alignment`, `logic_error`, `security`, `memory`, `thread_safety`, `style`, `documentation`, `testing`, `scope_creep`, `other`

```
### [Category] severity: critical|major|minor|suggestion
- File: path/to/file.ext:LINE
- Issue: description
- Suggestion: fix
```

## Few-shot Example

```
BAD (a convention asserted without a source):
### [style] severity: minor
- File: src/orders/order_store.ts:12
- Issue: Violates the naming convention
- Suggestion: Rename
→ Which rule? No guideline file, line or quote — the reader cannot check it.

GOOD (the rule is cited from the repository's own guideline):
### [style] severity: minor
- File: src/orders/order_store.ts:12
- Issue: [project] Storage adapter is named `OrderStore`; the project rule asks for a `…Repository` suffix — {file}:{line} — "<quote>"
- Suggestion: Rename to `OrderRepository` and update its 2 call sites

BAD (an architecture rule the repository never states):
- Issue: Routing classes must not load data
→ No project rule says so. Report the observed responsibility split as a question, or drop it.
```

## Context Scope (1M Context — diff is insufficient)

diff만 보는 것은 불충분하다. 다음 순서로 컨텍스트를 확장한다.

### 1. Feature/Module Traversal
변경 파일이 속한 feature·모듈의 다른 구성 요소를 읽는다 — 프로젝트 아키텍처가 한 묶음으로 정의하는 세트 전부.

### 2. Lifecycle Paths
변경 주변의 설정/해제 쌍을 확인한다 — subscribe/dispose · attach/detach · start/stop · open/close.

### 3. Consumer Layer (상위)
변경된 프로토콜/타입/함수를 쓰는 소비자(부모 컴포넌트 · 콜백 수신자)를 확인한다.
새 분기/타입/메서드가 소비자에 전파되는지 검토.

### 4. UI State Flow
변경이 UI 를 건드리면: 상태 변경 → 렌더 경로를 추적한다(불필요한 재렌더링).
화면 전환 시 데이터 보존/초기화 동작을 확인한다.

### 5. Dependency Layer (하위)
변경 컴포넌트가 의존하는 서비스·저장소·클라이언트를 확인한다.
프로젝트 규칙의 의존 방향을 거스르는 참조 = violation.

### 6. Convention Consistency
같은 레이어 다른 feature 의 유사 구현과 패턴 일관성.
명명·import 순서·access control 은 프로젝트 규칙으로 판정한다.
Which implementations count as precedent: with a declared target architecture, the order in `Target Architecture` (target anchors, then recently added files — the repository-wide majority is recorded, not judged by · legacy-listed paths never); without one, the same-layer siblings above.

## Modularization Review Guide

모듈화/캡슐화 작업을 리뷰할 때는 패키지 내부뿐 아니라 **소비자 코드**(앱 또는 다른 모듈)를 반드시 포함하여 리뷰한다.

### Consumer Code Checks
- 모듈을 import 하는 소스를 검색하여 소비자 파일 전수 수집
- 각 소비자가 public API만 사용하는지 확인 (internal 심볼 직접 접근 없는지)
- 프로세스·앱 생명주기 진입점(main · 애플리케이션 델리게이트 · 전역 훅)에서 모듈 연동이 올바른지
- 모듈화 이전의 레거시 패턴(직접 참조, 중복 로직, 인라인 구현)이 소비자에 남아있지 않은지

### Entry Point Checks
- 전역 훅(시스템 이벤트 핸들러 등)이 모듈과 올바르게 연동되는지
- 중복 표시 방지 등 소비자 측 guard 로직이 존재하는지
- 모듈 API 호출 전 필요한 초기화가 수행되는지

### Few-shot Example (Modularization)
```
BAD (패키지만 리뷰):
Package DebugTools: LGTM — 내부 구현 깔끔함.
→ 소비자 쪽 전역 이벤트 핸들러에서 중복 표시 가능성 놓침.

GOOD (패키지 + 소비자):
Package DebugTools: LGTM.
Consumer (app/hooks.ext:120): 전역 이벤트 핸들러에 isShowing guard 필요.
  - Issue: DebugMenu.open() 호출 시 이미 표시 중인지 확인하지 않는다.
  - Suggestion: guard !DebugMenu.isShowing 추가.
```

## When Project Guidelines Are Absent

No guideline file exists, or none applies to the changed paths. Then:
- Apply only general engineering principles (SOLID, clean code, defensive programming) and the idioms of the language the code actually uses.
- Do not assume any framework, architecture pattern, layer order or folder convention from outside the repository.
- Still judge the `architecture` and `placement` axes against what the repository itself establishes, citing each basis: the target architecture section of the requirement (`Target Architecture` — its precedent order decides which modules count), sibling modules of the same kind (precedent — quote paths and code, `authority: 관례`), contract comments on the public types the change touches, the requirement you were handed, and general modularization principles (dependencies point one way · no cycles · each target keeps one layer).
- Report such an axis as a Probe Coverage Gap only when no basis exists at all — no guideline rule, no target section, no sibling precedent, no contract comment — and name the missing ones. A missing guideline file alone is not a gap.
- A convention finding may cite only what the code itself shows (`authority: 관례`, quoting the code).
