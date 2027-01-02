---
name: fz-review
description: >-
  자기 코드 검증 — 만들지 않은 쪽이 한 번 보고, 지적을 하나씩 닫고, 고친 줄을 다시 확인한다.
  예: 리뷰해줘, 검증해줘, 품질 확인, 괜찮아?, 내 코드 봐줘 (비사용: 팀원 PR → 사용자가 /fz-peer-review 로 직접 실행, 직접 수정 →fz-fix)
user-invocable: true
argument-hint: "[리뷰 대상 설명] [--render] [--gpt-independent]"
allowed-tools: >-
  mcp__plugin_fz_serena__activate_project,
  mcp__plugin_fz_serena__find_symbol,
  mcp__plugin_fz_serena__find_implementations,
  mcp__plugin_fz_serena__find_referencing_symbols,
  mcp__plugin_fz_serena__get_symbols_overview,
  mcp__plugin_fz_serena__get_diagnostics_for_file,
  LSP,
  Bash(grep *), Bash(${CLAUDE_PLUGIN_ROOT}/scripts/gpt-call.sh*), Bash(bash ${CLAUDE_PLUGIN_ROOT}/scripts/gpt-call.sh*), Bash(${CLAUDE_PLUGIN_ROOT}/scripts/gpt_independent.sh*), Bash(${CLAUDE_PLUGIN_ROOT}/scripts/gpt-exec.sh*), Bash(bash ${CLAUDE_PLUGIN_ROOT}/scripts/gpt-choice.sh*), Bash(python3 ${CLAUDE_PLUGIN_ROOT}/scripts/*), Read, Grep, Glob
metadata:
  provides: [review-results]
  needs: [code-changes]
  intent-triggers:
    - "리뷰|검증|품질|검토"
    - "review|validate|quality"
---

# /fz-review — 만들지 않은 쪽이 한 번 본다

> **Sources (last audited: 2026-12-23):** code.claude.com/docs/en/best-practices · platform.claude.com/docs/en/build-with-claude/prompt-engineering/claude-prompting-best-practices(새 컨텍스트 검증자가 자기 비평보다 낫다)

> **행동 원칙**: 만든 사람은 자기가 못 본 것을 다시 읽어도 못 본다. 그래서 만들지 않은 쪽이 diff 를 보고, Lead 는 diff 밖(호출자 · 요구 · 안 바뀐 옛 코드)을 본다. 지적은 고치거나, 틀렸다는 근거로 닫거나, 사용자에게 묻는다.

## 개요

1. **준비** — 작업 폴더 · 도구 기록 · 실행 기록 (Phase 0)
2. **대상** — diff 를 뜨고 몇 명이 볼지 잰다 (Phase 1)
3. **검토** — 코드 눈(필요하면 구조 눈까지)을 배경으로 먼저 띄우고, 도는 동안 Lead 가 요구 부합과 diff 밖을 본다 (Phase 4.5 · 5)
4. **닫기와 재확인** — 지적마다 닫고, 고친 줄만 한 번 더 본다 (Phase 5.5 · 6)
5. **마감** — 산출물을 쓰고 검사를 한 번에 돌린다 (Phase 7)

누가 몇 번 보는지 · 브리프 · 닫는 규칙의 정본은 `modules/mode-gate.md` 다. 크기에 따라 방식을 바꾸지 않는다.

```bash
/fz-review "구현한 코드 리뷰해줘"     /fz-review "고친 뒤 남은 지적 있어?"
/fz-review "GPT 피드백 반영, 재검증" /fz-review "Gate 5 통과 확인해줘"
```

**GPT 를 부르는 자리마다**(검증 2 · Phase 5.5 의 validate 와 verify-gates) 직전에 `gpt-choice.sh decide` 한 줄로 가른다. 갈래마다 할 일은 `modules/mode-gate.md` § 누가 보나다 — 못 쓰면 `[GPT 미사용 — 사유]` 를 적고 새 Claude 가 대신한다.

필요할 때 읽는 모듈: `modules/build.md`(빌드) · `modules/rtm.md`(요구 추적) · `modules/stack-skill.md`(언어 팩 · 스택 스킬) · `modules/uncertainty-verification.md`(`[verified]` 태그) · `modules/execution-modes.md`(반복 한도).

## 스택 스킬 (있으면 쓴다 · 없어도 진행)
> 상태 줄의 `스택 스킬` 에 이름이 있거나 언어 팩이 맡는 파일을 다루는 경우에만 `modules/stack-skill.md` 를 따른다(부르기 · 읽을 참조 · `## 스택 스킬 판정` 칸). 보는 쪽에는 Skill 도구가 없으므로 그 스킬이 이 변경에 요구하는 것 몇 줄을 `스택 스킬 요구 사항` 으로, 팩의 리뷰 문서 경로를 `언어 팩` 으로 브리프에 싣는다.

> `[언어 팩]` 표지가 붙은 항목은 바뀐 파일의 언어를 맡는 팩이 있을 때만, 그 팩의 리뷰 점검 문서(`modules/stack-skill.md` § 언어 팩)에 적힌 꼴로 본다.

## ⛔ Phase 0: Work Dir Pre-flight
> 정본: `modules/context-artifacts.md` § Work Dir Resolution

1. 인자의 티켓 번호(`[A-Z]{2,6}-\d{2,5}`) → 브랜치 이름 → 기본 저장(`{CWD}/NOTASK-{YYYYMMDD}/`) 순서로 작업 폴더를 정한다. 기본 저장이면 한 줄로 알린다
2. `index.md` 가 없으면 만든다
3. 앞 단계 산출물이 있으면 읽는다: `plan/plan-final.md`(승인된 계획) · `code/progress.md` 와 `code/step-*.md`(구현) · `discover/discover-review.md`
4. ⛔ **심볼 도구 활성 기록 · 선택 도구 상태**: `modules/tool-status.md` § 심볼 도구 활성 기록대로 한다 — 앞 단계 기록을 이어 쓰는 조건도 거기 있다. 검사는 `python3 "${FZ_PLUGIN_ROOT}/scripts/check_evidence_slots.py" --profile review {WORK_DIR}` — exit 1 이면 기록을 고친다
5. 실행 기록을 시작한다: `python3 "${FZ_PLUGIN_ROOT}/scripts/run_metrics.py" start --skill fz-review --work-dir {WORK_DIR}`

저장 없이 진행하는 세션은 4 의 기록 · 검사를 건너뛰고(도구 상태는 화면 한 줄) 그 사실을 보고한다. 아래의 `{WORK_DIR}/review` 자리에는 임시 폴더(`mktemp -d`)를 쓴다.

### Gate 0: Work Dir Ready
- [ ] ⛔ 작업 폴더가 정해졌는가? (티켓 · 브랜치 · 기본 저장 날짜 폴더 · 저장 없이 진행 — 정본 § Work Dir Resolution)
- [ ] index.md 존재 확인 완료? (없으면 생성)
- [ ] ⛔ 심볼 도구 활성 기록 + `check_evidence_slots.py --profile review` exit 0? (위 4 · WORK_DIR 없는 세션은 건너뜀을 보고)

## Phase 1: 대상 — diff 와 눈의 수

```bash
S="${FZ_PLUGIN_ROOT}/scripts"
python3 "$S/check_review_diff.py" --write --repo {GIT_ROOT} --base {BASE} --out {WORK_DIR}/review --work-dir {WORK_DIR}   # diff.patch · 커밋 범위면 --end {끝 커밋}
python3 "$S/check_moved_code.py" {BASE} WORKTREE --repo {GIT_ROOT}                               # 커밋 범위면 WORKTREE 대신 끝 커밋
python3 "$S/mode_gate.py" eyes --diff {WORK_DIR}/review/diff.patch
```

- 첫 줄이 추적하지 않는 새 파일 · 지운 파일까지 담는다. 손으로 이어 붙이지 않는다(F-270 · F-724). exit 2 면 리뷰를 시작하지 않는다
- `MOVE-CANDIDATE` 파일은 새 코드로 읽기 전에 BASE 의 출처를 본다(F-078). `DUP-ADDED`(같은 변경이 만든 헬퍼를 쓰지 않고 본문을 다시 적음 · F-172)와 `COPY-BLOCK`(선례를 값만 바꿔 복사 · F-706)은 지적 후보다
- 모듈화 변경이면 대상은 패키지 코드 · 앱 쪽 소비자(`Grep("import {모듈명}")`) · 진입점(앱 생명주기 진입점과 전역 hook) 셋이다. 소비자와 진입점 파일 목록을 브리프에 함께 준다

## Phase 4.5: Requirements Alignment (요구사항 부합)

눈을 띄운 뒤(Phase 5 첫 단락) Lead 가 직접 한다.

1. ⛔ `plan-final.md` 에 RTM 이 있으면(`modules/rtm.md`) Req-ID 가 모두 implemented 인지 센다 — pending 이 남으면 `requirements_gap`
2. 요구를 목록으로 적는다(세션 요청 · 계획 · 커밋 메시지). `self-review.md` 의 `## 요구 부합` 표 `| 요구 | 구현 | 확인 |` 다. 요구가 대상을 갈래로 나눴으면 갈래 수 N 과 구현 메커니즘 수 M 을 대조한다(N≠M 이면 `requirements_gap`). 확인 칸에 시험 이름을 적으면 그 시험의 인자 · 고정값을 열어 갈래마다 `<갈래> = <시험 이름 | 화면 | 안 봄>` 으로 적는다 — 한 축을 고정한 시험은 그 축을 덮지 않는다(F-1297). 사용자 발언을 원칙으로 인용하면 그 발언이 속한 갈래를 함께 적는다(F-113)
3. 요구마다 diff 에서 구현한 자리를 찾는다. 빠졌거나 일부면 `requirements_gap`
4. 요구 밖 변경은 `scope_creep`. ⛔ `plan/write-scope.txt` 가 있으면(없으면 `plan-final.md` 의 §Y) 그 목록 밖 diff 파일마다 `code/scope-additions.txt` 의 까닭에 잇거나 `scope_creep` 으로 적는다. Phase 1 의 `--write` 가 낸 `WRITE-SCOPE` 줄이 그 파일들이다(10개까지 보이고 나머지는 수로 낸다 — 생략이 있으면 목록과 diff 를 직접 대 본다)

### 체크리스트

- [ ] 세션 task/plan의 모든 요구사항이 구현되었는가?
- [ ] 커밋 메시지에 명시된 변경이 실제 diff에 반영되었는가?
- [ ] 범위 외 변경 (scope creep)이 포함되어 있지 않은가? (승인한 쓰기 범위 밖 파일마다 까닭이 있거나 `scope_creep` 으로 적혔는가)

### ⛔ B3: 과거 판단 재검증 — `follow-up-tasks.md` · `codex-review*.md` · `plan-v*.md` 를 인용할 때

- [ ] 판단 날짜 + 근거 유형(실측/추정/외부 리뷰) 분류
- [ ] 추정/외부 리뷰 기반 → 현재 시점 재실측 (`git show`/`Read`/`grep`)
- [ ] 재실측 결과 ≠ 아티팩트 → 업데이트 이슈 생성 (category: artifact_stale)
- [ ] 참조: `~/.claude/projects/{project}/memory/<교훈>.md`, `cross-validation.md § Follow-up Re-audit Gate`

## Phase 5: Cross-Review

**검증 2 · 3 을 배경으로 먼저 띄우고**, 도는 동안 Phase 4.5 와 검증 1 · 4 · 5 를 한다. Lead 의 발견은 두 눈의 결과를 열기 전에 적어 둔다 — 먼저 읽으면 같은 것만 보인다. 프로젝트 규칙은 CLAUDE.md `## Code Conventions` 를 따른다.

브리프에는 diff 경로 · 저장소 · 요구 원문 · 스택 스킬 요구 사항 · 언어 팩 문서 경로만 싣는다. ⛔ `plan-final.md` 등에서 온 자기 설계 판단 · 위험 추정은 넣지 않는다 — 보는 쪽이 내 판단을 확인만 하게 된다(F-042).

전수 · 개수 · 부정 주장("0건" · "~뿐")이 든 결론에는 `modules/cross-validation.md` § Coverage Gate 를, 부정 주장에는 § Negative-Result Gate 도 적용한다. 앞의 것은 범위를, 뒤의 것은 도구가 찾을 수 있었는지를 본다.

### 검증 1: 참조 무결성 (Lead)

바뀐 심볼의 참조를 참조 조회와 이름 `Grep` 으로 모두 보고, 바뀐 뒤의 표기가 한결같은지도 `Grep` 으로 본다. 소비자를 정본에 맞춘 변경이면 정본 안에서 같은 대상을 말하는 진술끼리 먼저 대조한다 — 정본이 두 말을 하면 정합 작업이 그 모호함을 소비자로 복제한다(F-121).

### ⛔ 검증 2: 코드 눈

- **GPT 를 켠 세션**: `/fz-gpt review "코드 리뷰"` 를 배경으로 부른다(`--base {BASE}` · 출력 `{WORK_DIR}/review/gpt-review.md` — `modules/fz-gpt-subcommands-core.md` § review)
- **못 쓰는 세션**: `fz:review-correctness` 를 `modules/mode-gate.md` § 브리프의 코드 눈으로 띄우고 결과에 `[fresh-context: claude]` 를 적는다. 장기 불능인지는 기억이 아니라 직전 probe 1회로 가른다 — `"${FZ_PLUGIN_ROOT}"/scripts/gpt-call.sh availability-probe --cd "{GIT_ROOT}"`(exit 0 이면 산 것 · 실패 로그를 남기려면 `--out <파일>` · `--version` 성공은 한도를 증명하지 않는다)
- ⊕ `--gpt-independent`(기본 off): GPT 가 격리된 폴더에서 따로 본다. `"${FZ_PLUGIN_ROOT}"/scripts/gpt-call.sh independent-review --diff {diff.patch} --deny {WORK_DIR} --arm gpt --run-id review --out-dir {WORK_DIR}/gpt-independent [--rules-index {원문 색인}]` 를 위 GPT 리뷰 대신 띄우고, Lead 발견을 `{WORK_DIR}/review/lead-findings.json` 으로 쓴 뒤 `python3 "${FZ_PLUGIN_ROOT}/scripts/review_merge.py" --claude {lead-findings.json} --gpt {독립 첫 패스 .json} --diff {diff.patch}` 로 합친다. 순서 · 파일 형식 · 거부 규칙은 `modules/fz-gpt-subcommands-aux.md` § review — Lead 순서

점검 카탈로그(`templates/check-catalog-review.md`)는 코드 눈의 역할 스킬에 같은 블록으로 들어 있다.

### 검증 3: 구조 눈 (`eyes` 2 일 때)

`fz:arch-lens` 를 `modules/mode-gate.md` § 브리프의 구조 눈으로 검증 2 와 동시에 띄운다. GPT 를 켠 세션에서도 새 Claude 다. `eyes` 1 이면 띄우지 않고, Lead 가 `modules/review-structural-axes.md` § 3 · § 4 · § 6 을 읽어 직접 본다.

### 검증 4: Refactoring Completeness (리팩토링 완성도)

두 눈은 diff 에서 출발한다. 안 바뀐 dead code 는 이 검증만 본다.

```
절차: 새 심볼 식별→대체 의도 추론→대상 사용처 역추적(참조 조회 + 이름 `Grep`)→deprecated 검색→사용처 0이면 "삭제 권고"

체크리스트:
- [ ] 이전 심볼 사용처 0 → 삭제 대상?
- [ ] deprecated 코드 중 사용처 0?
- [ ] 삭제 대상의 의존 코드도 정리?

⛔ 「사용처 0」은 부재 주장이고 이 절차의 결론은 **삭제 권고**다. 한 도구의 0건으로 내지 않는다 —
   참조 조회는 LSP `references` 로 잰 recall 36.9% · **0건 반환 19%** 다(프로토콜 선언과 conformance
   구현은 서로 다른 선언이라 참조 관계가 아니다). 구현 조회 또는 `Grep` 전수와 교차하고,
   교차 결과를 근거에 함께 적는다. 미교차 0건은 「삭제 권고」가 아니라 「확인 필요」로 낸다.
   정본: `modules/cross-validation.md` § Negative-Result Gate
```

### 검증 4-D~4-H: 조건부 정밀 검증 → `modules/review-checks.md`

모듈화 · 리팩토링 · 마이그레이션 · 메서드 시그니처 변경이면 해당 절을 읽고 한다: 4-D Constraint Matrix · 4-E Module Boundary+Consumer · 4-F Anti-Pattern Enforcement · 4-G Protocol Conformance · 4-H Source Fidelity. 같은 문서의 4-N Naming · 4-O Session-added Assets · 4-P Post-State Consistency(`guides/harness-engineering.md` §12 R8-A)는 후보라 강제하지 않는다.

### 검증 4-I: Implication Coverage — 제거 · 리팩토링이면 `modules/lead-reasoning.md` 로 지시가 함의한 diff 밖 변경을 찾고, 완료 보고에 "관찰 사항" 을 더한다(§5)

### 검증 4-J: Concurrency Safety Audit

[언어 팩] diff 에 동시성 낱말이 없어도 `modules/safety-audit.md` 를 실행한다. 싱글톤 가변 상태 동기화 · 비대칭 동기화(L1 필수), 콜백 스레드 · 화면에 알리는 상태 · 기본값 · SDK 래퍼 · 비동기 블록 안 쓰기 · check-then-act(L2 권장)

맡는 팩이 없는 언어에서는 비대칭 동기화 · 확인과 사용 사이의 경합 · 공유 가변 상태의 보호 셋만 그 언어의 동기화 수단으로 본다.

### 검증 4-K: Transformation Equivalence (코드 변환 동등성 — Plan에 Transformation Spec 있을 때)

Plan에 Transformation Spec이 포함된 경우에만 diff가 Spec 요구사항을 준수하는지 검증. 참조: `modules/code-transform-validation.md`. 아래에서 실행 문맥을 대조하는 세 줄의 언어별 꼴은 언어 팩의 코드 변환 문서에 있다

```
1. Plan Transformation Spec 로드
2. diff 변환 ↔ Spec 대조:
   - 스레드: Spec 이 정한 실행 문맥 → diff 가 보장하는가?(그 문장만 감싼 꼴도 같다)
   - 에러: Spec "분기 N개" → diff catch 분기 = N?
   - 추상화: Spec 이 정한 추상화(인터페이스 · 확장) → diff에 그 선언?
   - 인스턴스: Spec "stored property" → diff에 선언?
   - ⛔ Zero-Exception Thread: diff에서 Transformation Spec "실행 스레드"가 주 스레드인 변환이 그 보장 없이 구현되었으면 → "thread_violation" (Critical)
   - ⛔ Wrapper Scope Minimality: 실행 문맥을 옮기는 블록 내 각 문장이 그 컨텍스트를 필요로 하는지 확인. 불필요 문장 포함 → "wrapper_overscope" (Major) [ablation: scope-min-v1] · ⛔ **이동 래퍼에만 적용**한다(문장을 다른 격리로 옮기는 블록). 지금 격리를 단언만 하는 API 는 대상이 아니다 — 오라클: "이 클로저를 지우면 런타임 동작이 바뀌는가?" 바뀌면 이동, 컴파일만 통과하면 단언 (F-237)
   - ⛔ Parameter Presence: 원본 대비 키 추가 → "parameter_addition" (Major)
   - ⛔ Default-Deny enforcement: Spec의 기술적 주장에 [verified] 태그 없음 → violation
3. 불일치 → "transformation_deviation" (severity: Major)
```

### 검증 5: UI/UX Refactoring Safety

발동 = diff 추가 줄의 화면 코드 토큰(파일 이름 아님 · F-1017 — 토큰은 언어 팩이 정하고, 팩이 없으면 화면을 그리는 코드를 고쳤는지로 본다) — 리뷰 산출물에 `검증 5` 제목 절을 두고 그 절 울타리 밖에 항목마다 판정 문장을 적는다. 제목 · 소개 줄(`…:`) · 빈 체크 칸 · 머리 행만 있는 표 · 울타리 속 예시는 판정이 아니다(Phase 7 검사기 · F-1055). 볼 것:

```
검증 항목:
- 화면을 그리는 함수의 구조 변경 → 레이아웃 영향
- 화면 상태 · 바인딩 변경 → 데이터 흐름 무결성
- Listener/Delegate 변경 → 메모리 누수 패턴 (CLAUDE.md 금지 패턴)
- **완료기준 (UI/제스처/애니메이션 동작 변경 시)**: 빌드 통과 ≠ 완료. visual oracle(launch_app_sim + screenshot · 실기기 시각 확인)은 필수다 — 보지 못했으면 **미충족**으로 보고하고 "완료" 로 적지 않는다. 자동으로 볼 수 없는 환경이면 `[미측정: 자동화 불가]` 로 적어 Gate 5 의 수동 이관 줄로 넘긴다(fz-code 와 같은 규칙 · 범위는 `modules/build.md` Gate 체크리스트).
```

### Gate 4: Review Passed
- [ ] ⛔ Gate 0 (Work Dir Pre-flight) 통과했는가?
- [ ] 참조 무결성 확인? (참조 조회 + `Grep`)
- [ ] ⛔ 코드 눈 통과? (Critical 0건 · Major 는 결함(회귀 · 버그 · 영향 범위)만 차단한다. 구조 개선 제안은 Major 여도 막지 않는다 — 결함인지 개선인지는 Lead 가 정한다. 띄우지 못했으면 미충족이다)
- [ ] ⛔ 구조 눈 통과? (`eyes` 2 일 때 — 지적마다 고침 · 닫음 · 물음 가운데 하나로 닫혔는가. 띄우지 못했으면 `[검증 불능 — 사유]` 를 사용자에게 알렸는가)
- [ ] Constraint Matrix Compliance 통과? (제약 매트릭스 부합, /fz-discover 산출물 있을 때)
- [ ] Refactoring Completeness 통과? (deprecated dead code 없음)
- [ ] Module Boundary 통과? (access control이 의도와 일치)
- [ ] ⛔ 타입 소속 검증 통과? (각 public type의 관심사가 모듈 책임에 부합)
- [ ] Anti-Pattern Enforcement 통과? (금지 패턴 0건, Plan에 Constraints 있을 때)
- [ ] UI/UX Safety 통과? (UI/제스처/애니메이션 변경 시 visual oracle 필수 — 빌드 통과≠완료 · 보지 못했으면 미충족 · 자동으로 볼 수 없으면 `[미측정: 자동화 불가]` 로 적어 Gate 5 로 넘긴다)
- [ ] Protocol Conformance 통과? (시그니처 변경 시, 프로토콜 선언부 동기화 확인)
- [ ] Source Fidelity 통과? (리팩토링 시, 원본 대비 추가된 파라미터/로직 없음)
- [ ] Transformation Equivalence 통과? (Spec 있을 때, 스레드/에러/추상화 요구사항 준수)
- [ ] ⛔ Concurrency Safety Audit 을 **실행했고** 통과했는가? ([언어 팩] 싱글톤 가변 상태 동기화 · 콜백 스레드 · 화면에 알리는 상태의 스레드 — modules/safety-audit.md · 팩이 없는 언어: 검증 4-J 의 셋 · "해당 없음" 이면 판정 근거를 적는다)
- [ ] ⛔ Zero-Exception Thread Rule 통과? (주 스레드에서 돌던 변환에 그 보장이 빠진 자리 없음)
- [ ] ⛔ Wrapper Scope Minimality 통과? (이동 래퍼 블록 내 불필요 문장 없음 — 단언 API 제외 · F-237) [ablation: scope-min-v1]
- [ ] ⛔ 요청 파라미터 키 동등성 통과? (원본 대비 추가/삭제 키 없음)
- [ ] ⛔ Default-Deny 통과? (Spec 기술적 주장에 [verified] 태그 존재)
- [ ] ⚠️ Naming Compliance 권장 통과? (검증 4-N **candidate** — 활성 강제 X)
- [ ] ⚠️ Session-added Assets Application 권장 통과? (검증 4-O **candidate** — 활성 강제 X)
- [ ] ⛔ 형제 관례 판정이 **양방향**인가? (관례 존중 + 선례 이전 가능성 — `modules/review-structural-axes.md` §E)
- [ ] ⚠️ Post-State Consistency 권장 통과? (검증 4-P **candidate** — 활성 강제 X. **형제 균일성 게이트 통과 시에만** 발화, 접근수준·소유권 축 제외)

## Phase 5.5: Feedback Verification (지적 닫기 · 고친 줄 재확인)

> 상세 절차 · Gate 4.5: `modules/feedback-verification.md` · 판정 기준: `modules/cross-validation.md` § Reflection Rate

1. **닫기** — 두 눈과 Lead 의 지적마다 고침 · 닫음 · 물음 가운데 하나로 정한다(`modules/mode-gate.md` § 지적 닫기). 고치는 것은 Lead 가 직접 한다. 지적은 결함의 종류로 읽어 같은 꼴을 한 번에 고친다. 고친 뒤 빌드(`modules/build.md`)와 시험을 돌린다
   - GPT 지적 가운데 닫은 것은 `{WORK_DIR}/review/rejections.json` 에 `path:line` 근거와 함께 써서 validate 에 싣는다(판정에 `remaining_work` 가 있으면 `simpler` 답도 — F-1313). GPT 가 거두면 분모에서 빠진다(`modules/cross-validation.md` § Reflection Rate 분모 한정 2)
2. **고친 줄을 뜬다** — `check_review_diff.py --write-fix --repo {GIT_ROOT} --out {WORK_DIR}/review --work-dir {WORK_DIR}` 뒤 `mode_gate.py eyes --diff {WORK_DIR}/review/fix.patch --recheck`
   - 고치며 더한 줄도 `code/step-*.md` 의 되돌림 표에 적는다. 구현 기록이 없는 단독 리뷰면 `review/self-review.md` 에 `## 되돌리면 실패하는 시험` 표(`| 더한 줄 | 시험 | 본 결과 |` · 더한 줄 칸은 `파일 — <그 줄의 글>`)를 둔다. 마감은 `diff.patch` 와 `fix.patch` 를 따로 재므로 리뷰가 더한 분기 · 가드가 시험 없이 닫히지 않는다(F-1394)
   - `files=0`(고친 것이 없다)이거나 `eyes` 0(시험 · 문서만 바뀌었다)이면 재확인을 부르지 않는다. 그 자리에 `[재확인 생략 — 사유]` 를 적는다. 원장 재검증은 생략과 상관없이 돈다
3. **재확인** — GPT 를 켠 세션이면 `/fz-gpt validate "피드백 반영 검증"`(`ARTIFACT=code` · `WORK_DIR={WORK_DIR}` · 저장 없는 세션은 빈 값), 아니면 코드 눈을 `fix.patch` 와 닫은 지적 목록만 주고 한 번 더 띄운다. validate 결과는 `scripts/reflection_rate.py` 가 상태 칸을 다시 세어 판정한다 — GPT 가 적은 숫자를 쓰지 않는다. GPT 가 판정을 내지 못해 새 Claude 가 대신 봤으면 `self-review.md` 에 `[재확인 대체 — 순번 <N> · 새 Claude · 남음 <수> — <사유> · 다시 본 것 <앞에서 남은 번호들>]` 를 적는다(순번은 `reflection_rate.py --close {WORK_DIR}` 가 댄다). 새 Claude 재확인은 닫은 지적마다 해결 여부를 답하게 한다. 어느 쪽이든 새로 낸 지적은 1 로 돌아가 닫는다

### 게이트 재검증 (원장이 있을 때 — `modules/gates.md` 배선 3)

보는 쪽의 "통과했다" 대신 게이트를 다시 실행한다. `FZ_PLUGIN_ROOT` 는 `scripts/resolve-plugin-root.sh` 로 푼다 — 상대 경로는 대상 레포에서 exit 2 로 조용히 지나간다.

```bash
python3 "${FZ_PLUGIN_ROOT}/scripts/gate_check.py" --reverify {WORK_DIR}/gates/plan.md
```

- 촬영 · 렌더처럼 비싼 시각 증거 게이트는 지적이 모두 닫힌 뒤 한 번만 다시 돌린다. 그 뒤 바뀐 파일이 그 화면을 그리지 않으면 재사용하고 이유를 적는다(F-1191)
- `--reverify` 는 이미 `- [x]` 인 게이트도 실행하고, 통과 못 하면 `- [ ]` + `EVIDENCE: pending` 으로 **강등**한다. `--status` 는 파싱만 하므로 재검증이 아니다
- GPT 를 켠 세션이면 **`verify-gates` 를 더 부른다** — 확정 원장에서 아래가 고른 게이트만 담은 부분 원장이다. 절차: `modules/fz-gpt-subcommands-core.md` § verify-gates(`ARTIFACT=code` · `WORK_DIR={WORK_DIR}` · `LEDGER="$P"` · `VERIFIED={WORK_DIR}/gates/verified.json`). `skip` 이면 부르지 않는다 — 위 `--reverify` 는 그대로 돈다
- ⛔ **검증 범위(F-826)** — 수정 반영이 끝난 트리에서 바뀐 파일 목록을 리뷰 diff 기준으로 다시 얻고(`--name-status` · 미추적 포함 · 이름이 바뀐 줄은 두 경로) `--verify-scope` 로 다시 실을 게이트만 고른다:
  ```bash
  G="${FZ_PLUGIN_ROOT}/scripts/gate_check.py"; C={WORK_DIR}/review/changed-files.txt; P={WORK_DIR}/review/verify-scope.md
  if D=$(git -C "$GIT_ROOT" -c core.quotePath=false diff --name-status {리뷰 diff 기준}) && U=$(git -C "$GIT_ROOT" -c core.quotePath=false ls-files --others --exclude-standard); then printf '%s\n%s\n' "$D" "$U" | cut -f2- | tr '\t' '\n' > "$C"; else rm -f "$C"; fi
  python3 "$G" --verify-scope {WORK_DIR}/gates/plan.md --steps {WORK_DIR}/plan/steps.json --changed-files "$C" --verified {WORK_DIR}/gates/verified.json --out "$P"
  ```
  고름 = 검증 기록(fz-plan 사후 대조 · 앞 리뷰의 `--record`) 없음 · 기록 ≠ 지금 · PIN 내용 변화 · 자기 Step 밖 바뀐 파일이 CHECK · CRITERION · PIN 에 닿음 — 생략 게이트마다 `VERIFY_SKIP <id>` 사유 줄이 나온다. 앞 revise 의 계약 · 자기 Step 파일 지문이 그대로면 `VERIFY_KEEP <id>` — 싣지 않고 앞 revise 처분을 처분 표에 그대로 옮기며 충족으로 세지 않는다(KEEP 이 있으면 `VERIFY_SKIP: none` 도 전부 통과가 아니다). `VERIFY_SKIP: none` 이면 verify-gates 를 부르지 않는다(고른 게이트 0). 아니면 프롬프트 · 사후 대조 · 1회 재호출 · 마지막 `--record --prompt-file` 까지 같은 `$P` 로 한다. 목록 수집이 실패하면(목록 파일 없음) 전부 고른다 — `--changed-files` 없이 부른 것과 같은 전체 verify-gates다. exit 2 · 3 이면 `$P` 대신 `{WORK_DIR}/gates/plan.md` 전체를 싣는다
- 차례는 짧은 게이트(`modules/gates.md` § 3. fz-review) → validate → 더 고칠 것이 없으면 `--reverify` 한 번 → verify-gates 다(F-1363). validate 판정에 `regressed` 가 하나라도 있으면 통합을 막는다
- ⛔ 응답은 `--verdict-check {응답.json} "$P" --record {WORK_DIR}/gates/verified.json --prompt-file {verify-gates 프롬프트}` 로 전수 판정을 확인하고 기록한다. exit 1 이면 재호출 1회(`--recall post-check` — `modules/fz-gpt-subcommands-core.md` § 사후 검증 블록) 뒤 미판정으로 기록한다
- 전 게이트를 충족하고 재확인에 남은 지적이 없거나 사용자가 답한 뒤에만 `--set-state closed`(미충족이면 거부된다). MANUAL 만 남았으면 전이하지 않고 PR 마감의 확인으로 넘긴다

## Phase 6: Iterative Improvement

```
reflection_rate.py 첫 줄의 gate= 칸 (regressed 는 미룰 수 없다 — 남아 있으면 fail)
├─ pass → 남은 지적 0 — Gate 5 로
├─ deferred → 통과 아님(F-977) — 미룸 목록(계산기가 인정한 행마다 낸 `DEFER: <issue_id> <F-ID>` 줄)을 싣고 사용자에게 묻는다.
│             받아들이면 `review/deferrals.json` 의 `answer` 에 답을 적고 그 목록을 완료 보고에 싣고 Phase 7 · 아니면 미룬 지적을 고친다
└─ fail     → 남은 지적(`OPEN:` 줄)을 고치고 Phase 5.5 로. 사용자가 그대로 두기로 답한 것은 같은 `answer` 에 적는다 (한도: modules/execution-modes.md · modules/cross-validation.md § 재검증 라운드 상한)
```

통과 조건의 정본은 `modules/cross-validation.md` § Reflection Rate 다 — 남은 지적이 0 이어야 하고 비율은 기록이다. 새 Claude 의 재확인은 한 번뿐이다: 그래도 남은 지적은 미해결로 보고한다.

재확인은 `fix.patch` 와 그 영향만 본다. 이미 낸 지적을 새 지적으로 다시 올리지 않는다. 한도에 닿으면 상태(총 · 해결 · 미해결)와 선택지(접근을 바꿔 반복 · 미룸 · 수동 해결 · 중단)를 사용자에게 묻는다.

### Gate 5: Final Quality
- [ ] 모든 Critical 이슈 수정 완료?
- [ ] 최종 빌드 성공? (modules/build.md 절차)
- [ ] 남은 지적 0 — GPT 재확인이면 `gate=` 칸이 pass(`deferred` 는 사용자가 미룸을 받아들였을 때만), 새 Claude 재확인이면 해결 안 됨 · 일부 해결 · 다시 생김이 0. 그래도 남은 것은 사용자가 `물음` 에 그대로 두기로 답한 지적뿐이고 그 목록을 싣는다 (정본: `modules/cross-validation.md` § Reflection Rate)
- [ ] 최대 반복 횟수 미초과?
- [ ] ⛔ 아티팩트 기록 완료? (티켓 폴더: 파일, 저장 없이 진행: 건너뜀)
- [ ] ⛔ `[미측정: 자동화 불가]` 시나리오마다 수동 이관 줄(`수동 이관: 요청 · 결과 · 거절`)이 있는가? — `python3 "${FZ_PLUGIN_ROOT}/scripts/check_unmeasured_handoff.py" {리뷰 보고}` exit 0 (F-524: 측정 못 한 구역을 넘기지 않아 그 구역의 결함이 리뷰 뒤에 발견됐다)

## Phase 7: Completion (완료 처리)

Gate 5 통과 후(`gate=deferred` 면 사용자가 미룸을 받아들인 뒤 — 미룸 목록을 완료 보고에 싣는다):

1. **산출물** — `{WORK_DIR}/review/self-review.md` 를 쓰고 `index.md` 를 갱신한다. 담는 것:
   - `눈: {eyes} — {reasons}` 줄과 눈마다 한 줄 · 발동했으면 `검증 5` 절 · `## 스택 스킬 판정` 칸
   - ⛔ `## Lead 처분` 표 `| id | 심각도 | 처분 | 재현 |` — 지적마다 한 행(없으면 `없음` 한 줄). id 머리글자는 본 쪽이다: 코드 눈 `C1` · 구조 눈 `S1` · Lead `L1`. 정확성 지적을 닫으면 재현 칸에 백틱 명령과 결과(`rc N` · `exit N` · `출력: …`)를 적는다. `재현 불가: <사유>` 도 시도한 명령과 결과가 있어야 한다(F-1050 · F-1113)
   - `## 같은 기제 · 다른 입력 꼴` — 고친 지적마다 한 줄(`modules/mode-gate.md` § 지적 닫기 · F-1114)
   - `## 문서 주석 대조` 표 `| 줄 | 출처 | 판정 |` — 추가한 문서 주석이 위아래 · 앞뒤 · 순서 · 호출 시점을 말하면 API 문서 원문이나 코드 자리와 대조해 `맞음` · `고침` 을 적는다. 대조할 줄은 마감 검사가 `대조 필요` 로 뽑는다(F-1245)
   - `## Harness Metrics` 표(아래)
   - ⊕ `--render`(기본 off)면 목록을 손으로 다시 쓰지 않는다 — 판정과 문장만 `{WORK_DIR}/review/review.json` 에 쓰고 `python3 "${FZ_PLUGIN_ROOT}/scripts/render_review.py" --review {WORK_DIR}/review/review.json --diff {WORK_DIR}/review/diff.patch --out-dir {WORK_DIR}/review --no-tier "fz-review — Tier 없음"` 이 `review-report.md` 를 만든다. 형식은 `render_review.py --example` 을 따른다
2. ⛔ **마감 검사는 명령 하나다** — `python3 "${FZ_PLUGIN_ROOT}/scripts/stage_close.py" review --work-dir {WORK_DIR} --root {GIT_ROOT}`. 도구 기록 · 산출물 칸(`check_evidence_slots.py {WORK_DIR} --review-artifact {WORK_DIR}/review/self-review.md` — exit 1 = 빠진 `검증 5` 절 · `## 스택 스킬 판정` 칸을 채우고 다시) · 수동 이관 · 재확인 판정 · 새 Claude 의 심볼 도구 · 원장을 한 번에 재고, 모두 통과하면 실행 기록을 닫는다. exit 1 · 2 는 통과가 아니다 — `CLOSE` 줄이 가리킨 칸을 고쳐 다시 부른다. `SKIP` 줄은 완료 보고에 옮긴다. 저장 없는 세션은 건너뜀을 보고한다
3. **완료 보고** — 총 이슈 → 고침 · 닫음 · 물음, 바뀐 파일, 다음 단계(`/fz-commit` → `/fz-pr`). 세션 식별자와 반영률 수치는 `self-review.md` 에만 둔다(F-744)

### Harness Metrics

Gate 별 이슈 수다. 실행 기록을 닫을 때(`run_metrics.py end`) 이 표를 읽고 `fz_telemetry_report.py` 가 Gate 를 판정한다. 돌지 않은 Gate 는 `-` 다(0 이 아니다). 이름은 아래 표의 것을 그대로 쓴다(게이트 이름 목록 — `run_metrics.py` 의 `GATE_NAMES` 와 같다). 목록 밖 이름은 따로 쌓여 판정에 닿지 못한다.

```markdown
## Harness Metrics
| Gate | 이슈 발견 | 상세 |
|------|:---------:|------|
| 4-K Transformation | {N} | {요약} |
| Zero-Exception Thread | {N} | {요약} |
| Parameter Presence | {N} | {요약} |
| Wrapper Scope Minimality | {N} | {요약} |
| Default-Deny violation | {N} | {요약} |
| Confident Error (cross-model 불일치) | {N} | Claude {판정} vs GPT {판정} |
```

## Few-shot 예시

```
예시 1 — 리뷰 완료 보고:
  BAD:  "리뷰 완료. 문제 없음." → 근거 없음, 지적 처분 없음
  GOOD: 이슈 N개(고침 · 닫음 · 물음) + 코드 눈과 구조 눈의 결과 — 반영률 수치는 self-review.md 에

예시 2 — Anti-Pattern 잔존 검증 (검증 4-F → 절차: modules/review-checks.md):
  BAD:  diff 삭제 라인만 확인 → "패턴 제거" 판정 (다른 파일에 잔존)
  GOOD: Plan의 Anti-Pattern Constraints Grep 패턴으로 변경 파일 + 관련 모듈 전수 검색 → 매칭 0 확인

예시 3 — Source Fidelity (검증 4-H → 절차: modules/review-checks.md, 리팩토링/마이그레이션):
  BAD:  컴파일+테스트 통과 → "동작 유지" 판정 (주 스레드 콜백 → 스레드를 정하지 않은 비동기 작업으로 바뀐 것을 못 봄)
  GOOD: Transformation Spec의 실행 스레드/에러 경로/파라미터 키 3축 모두 일치 확인
```

## Boundaries

**Will**: 만들지 않은 쪽의 검토 1회, 지적 닫기, 고친 줄 재확인, 완료 처리
**Will Not**: 대규모 구현 (→ /fz-code), 정문(`scripts/gpt-call.sh`) 밖의 GPT CLI 직접 호출, 계획 수립 (→ /fz-plan)

## 에러 대응

| 에러 | 대응 |
|------|------|
| GPT 실패 · 불능 · 에이전트를 띄우지 못함 | `modules/mode-gate.md` § 누가 보나 |
| 재확인 뒤에도 남은 지적(`gate=fail`)이 한도까지 이어짐 | 사용자에게 묻는다(Phase 6) |
| `check_review_diff.py --write` exit 2 | 저장소 · 기준 커밋을 고쳐 다시. 손으로 만든 diff 로 대신하지 않는다 |

## Completion → Next
Gate 5 통과 후: `/fz-commit` → `/fz-pr`
